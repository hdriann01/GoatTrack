"""Kaitkan hasil klasifikasi dengan sesi dan simpan ringkasan aktivitas."""

import argparse
import json
import logging
from datetime import datetime, timedelta
from math import isnan

from sqlalchemy import Connection, text

from database import engine
from processing_worker import ProcessingDeferred, retry_failed, run_worker
from services.feature_extraction import SAMPLE_PERIOD_MS
from services.sensor_storage import TimeReference

DURATION_COLUMNS = {
    "Makan/Merumput": "grazing_seconds",
    "Berjalan": "walking_seconds",
    "Tidak Aktif": "inactive_seconds",
    "Berlari": "running_seconds",
    "Berkelahi": "fighting_seconds",
}


def _read_time_reference(job):
    try:
        correction = job["time_reference_correction"]
        if correction is None:
            metadata = json.loads(job["upload_metadata"] or "{}")
            raw = metadata.get("time_reference")
        else:
            raw = json.loads(correction)

        if raw is None:
            raise ProcessingDeferred("waiting_for_time")

        return TimeReference.model_validate(raw)
    except (ValueError, AttributeError) as error:
        raise ProcessingDeferred("time_uncertain") from error


def _find_session(db, device_id, earliest, latest):
    sessions = db.execute(
        text("""
            SELECT id, start_time, end_time
            FROM sessions
            WHERE device_id = :device_id AND start_time < :latest
              AND (end_time IS NULL OR end_time > :earliest)
            FOR UPDATE
        """),
        {"device_id": device_id, "earliest": earliest, "latest": latest},
    ).mappings().all()

    if not sessions:
        raise ProcessingDeferred("waiting_for_session")

    session = sessions[0]
    if (
        len(sessions) != 1
        or session["start_time"] > earliest
        or (session["end_time"] is not None and session["end_time"] < latest)
    ):
        raise ProcessingDeferred("session_boundary")

    return session


def _refresh_summary(db, session_id, model_version):
    key = {"session_id": session_id, "model_version": model_version}
    durations = dict(db.execute(
        text("""
            SELECT predicted_activity,
                   SUM(TIMESTAMPDIFF(MICROSECOND, window_start_time, window_end_time))
                       / 1000000.0 AS seconds
            FROM predictions
            WHERE session_id = :session_id AND model_version = :model_version
            GROUP BY predicted_activity
        """),
        key,
    ).all())
    totals = {
        column: durations.get(label, 0)
        for label, column in DURATION_COLUMNS.items()
    }

    db.execute(
        text("""
            INSERT INTO activity_summaries (
                session_id, model_version, grazing_seconds, walking_seconds,
                inactive_seconds, running_seconds, fighting_seconds, valid_duration_seconds
            ) VALUES (
                :session_id, :model_version, :grazing_seconds, :walking_seconds,
                :inactive_seconds, :running_seconds, :fighting_seconds, :valid_duration_seconds
            )
            ON DUPLICATE KEY UPDATE
                grazing_seconds = VALUES(grazing_seconds),
                walking_seconds = VALUES(walking_seconds),
                inactive_seconds = VALUES(inactive_seconds),
                running_seconds = VALUES(running_seconds),
                fighting_seconds = VALUES(fighting_seconds),
                valid_duration_seconds = VALUES(valid_duration_seconds),
                computed_at = UTC_TIMESTAMP(3)
        """),
        {**key, **totals, "valid_duration_seconds": sum(totals.values())},
    )


def persist_classification(db: Connection, job, predictions, report):
    """Simpan hasil melalui transaksi yang dibuka oleh worker."""
    reference = _read_time_reference(job)
    anchor_utc = datetime.fromisoformat(reference.anchor_utc).replace(tzinfo=None)

    def to_utc(timestamp_ms):
        delta_ms = int(timestamp_ms) - reference.anchor_timestamp_ms
        return anchor_utc + timedelta(milliseconds=delta_ms)

    try:
        uncertainty = timedelta(milliseconds=reference.uncertainty_ms)
        recording_start = to_utc(job["sensor_start_ms"])
        recording_end = to_utc(job["sensor_end_ms"] + SAMPLE_PERIOD_MS)
        earliest = recording_start - uncertainty
        latest = recording_end + uncertainty
        if earliest.year < 1000 or recording_start >= recording_end:
            raise ValueError("Rentang rekaman berada di luar batas.")
        if latest > datetime(9999, 12, 31, 23, 59, 59, 999000):
            raise ValueError("Rentang rekaman melampaui batas MariaDB.")
    except (OverflowError, TypeError, ValueError) as error:
        raise ProcessingDeferred("time_uncertain") from error

    # Kunci sesi sampai prediksi dan ringkasan selesai ditulis.
    session = _find_session(db, job["device_id"], earliest, latest)
    if job["session_id"] is not None and job["session_id"] != session["id"]:
        raise ProcessingDeferred("session_boundary")

    model_version = report["model_version"]
    file_key = {"file_id": job["id"], "model_version": model_version}
    rows = []

    for window in predictions.itertuples(index=False):
        start = to_utc(window.window_start_ms)
        end = to_utc(window.window_end_ms)
        if start < recording_start or end > recording_end or end <= start:
            continue

        score = float(window.confidence_score)
        rows.append({
            "session_id": session["id"],
            **file_key,
            "start_sample": int(window.first_sample_index),
            "end_sample": int(window.last_sample_index),
            "window_start": start,
            "window_end": end,
            "label": window.predicted_activity,
            "score": None if isnan(score) else score,
        })

    db.execute(
        text("""
            UPDATE sensor_files
            SET session_id = :session_id, recording_start_at = :start,
                recording_end_at = :end
            WHERE id = :file_id
        """),
        {
            "session_id": session["id"],
            "start": recording_start,
            "end": recording_end,
            "file_id": job["id"],
        },
    )

    # Ganti hasil versi ini untuk satu berkas, lalu hitung ulang durasi sesi.
    db.execute(
        text("""
            DELETE FROM predictions
            WHERE sensor_file_id = :file_id AND model_version = :model_version
        """),
        file_key,
    )
    if rows:
        db.execute(
            text("""
                INSERT INTO predictions (
                    session_id, sensor_file_id, start_sample_index, end_sample_index,
                    window_start_time, window_end_time, predicted_activity,
                    confidence_score, model_version
                ) VALUES (
                    :session_id, :file_id, :start_sample, :end_sample,
                    :window_start, :window_end, :label, :score, :model_version
                )
            """),
            rows,
        )

    _refresh_summary(db, session["id"], model_version)

    filtered = len(predictions) - len(rows)
    skipped_by_reason = dict(report["skipped_by_reason"])
    if filtered:
        skipped_by_reason["window_di_luar_rentang"] = filtered

    return {
        **report,
        "session_id": session["id"],
        "accepted_windows": len(rows),
        "skipped_windows": report["skipped_windows"] + filtered,
        "skipped_by_reason": skipped_by_reason,
        "valid_duration_seconds": sum(
            (row["window_end"] - row["window_start"]).total_seconds()
            for row in rows
        ),
    }


def requeue_file(db: Connection, file_id: int) -> bool:
    """Antrekan kembali berkas gagal atau tertahan setelah penyebabnya diperbaiki."""
    if retry_failed(db, file_id):
        return True

    with db.begin():
        result = db.execute(
            text("""
                UPDATE sensor_files
                SET processing_reason_code = NULL, processing_reason_detail = NULL
                WHERE id = :id AND processing_status = 'Pending'
                  AND processing_reason_code IS NOT NULL
            """),
            {"id": file_id},
        )
        return result.rowcount == 1


def main():
    parser = argparse.ArgumentParser(description="Worker hasil klasifikasi GoatTrack")
    parser.add_argument(
        "--retry", type=int, metavar="FILE_ID",
        help="Antrekan kembali berkas gagal atau tertahan.",
    )
    options = parser.parse_args()

    if options.retry is not None:
        if not 1 <= options.retry <= 2**64 - 1:
            parser.error("FILE_ID harus bernilai positif dan berada dalam rentang BIGINT.")

        with engine.connect() as db:
            queued = requeue_file(db, options.retry)

        if queued:
            print("Berkas diantrekan kembali.")
        else:
            print("Tidak ada berkas gagal atau tertahan dengan ID itu.")
        return

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    print("Worker GoatTrack aktif. Tekan Ctrl+C untuk berhenti.", flush=True)
    try:
        run_worker(persist_classification)
    except KeyboardInterrupt:
        print("Worker GoatTrack dihentikan.")


if __name__ == "__main__":
    main()
