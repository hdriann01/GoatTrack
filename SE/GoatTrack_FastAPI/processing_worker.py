"""Antrean klasifikasi CSV dengan pemulihan pekerjaan terputus."""

import json
import logging
from hashlib import file_digest
from time import sleep

from sqlalchemy import Connection, text
from sqlalchemy.exc import SQLAlchemyError

from database import engine
from services.classification import classify_sensor_samples
from services.sensor_csv import MAX_CSV_BYTES, parse_sensor_csv
from services.sensor_storage import STORAGE_DIR
from settings import BASE_DIR

logger = logging.getLogger(__name__)
LEASE_MINUTES = 15

WAIT_REASONS = {
    "waiting_for_time": "Acuan waktu rekaman belum tersedia.",
    "time_uncertain": "Ketelitian acuan waktu perlu diperiksa.",
    "waiting_for_session": "Sesi penggunaan collar belum ditemukan.",
    "session_boundary": "Rentang rekaman perlu diperiksa terhadap batas sesi.",
}


class ProcessingDeferred(Exception):
    """Tahan berkas sampai pemetaan waktu atau sesi siap."""

    def __init__(self, code):
        self.code = code
        super().__init__(WAIT_REASONS[code])


def claim_next(db: Connection):
    """Ambil satu tugas baru atau satu klaim yang sudah kedaluwarsa."""
    with db.begin():
        row = db.execute(
            text("""
                SELECT id, device_id, session_id, file_path, file_sha256,
                       file_size_bytes, sensor_start_ms, sensor_end_ms,
                       upload_metadata, time_reference_correction,
                       UTC_TIMESTAMP(3) AS claimed_at
                FROM sensor_files
                WHERE (processing_status = 'Pending'
                       AND processing_reason_code IS NULL)
                   OR (processing_status = 'Processing'
                       AND (processing_started_at IS NULL OR
                            processing_started_at <= TIMESTAMPADD(
                                MINUTE, :lease_delta, UTC_TIMESTAMP(3)
                            )))
                ORDER BY id
                LIMIT 1 FOR UPDATE SKIP LOCKED
            """),
            {"lease_delta": -LEASE_MINUTES},
        ).mappings().first()

        if row is None:
            return None

        db.execute(
            text("""
                UPDATE sensor_files
                SET processing_status = 'Processing',
                    processing_started_at = :claimed_at,
                    processing_reason_code = NULL,
                    processing_reason_detail = NULL
                WHERE id = :id
            """),
            {"id": row["id"], "claimed_at": row["claimed_at"]},
        )
        return dict(row)


def classify_stored_csv(job):
    """Periksa keutuhan CSV privat, lalu jalankan Random Forest."""
    root = (BASE_DIR / STORAGE_DIR).resolve()
    path = (BASE_DIR / job["file_path"]).resolve()
    if path.parent != root:
        raise ValueError("Lokasi CSV di luar folder penyimpanan sensor.")

    with path.open("rb") as stream:
        size = stream.seek(0, 2)
        if not 0 < size <= MAX_CSV_BYTES or size != job["file_size_bytes"]:
            raise ValueError("Ukuran CSV tersimpan berbeda dari catatan.")

        stream.seek(0)
        if file_digest(stream, "sha256").hexdigest() != job["file_sha256"]:
            raise ValueError("SHA-256 CSV tersimpan berbeda dari catatan.")

        stream.seek(0)
        sensor, _ = parse_sensor_csv(stream)

    return classify_sensor_samples(sensor)


def _finish(db, job, status, *, reason=None, detail=None, save_result=None):
    claim = {"id": job["id"], "claimed_at": job["claimed_at"]}

    with db.begin():
        owned_id = db.scalar(
            text("""
                SELECT id FROM sensor_files
                WHERE id = :id AND processing_status = 'Processing'
                  AND processing_started_at = :claimed_at
                FOR UPDATE
            """),
            claim,
        )
        if owned_id is None:
            return False

        # Hasil dan status Processed dikomit dalam transaksi yang sama.
        report = save_result(db) if save_result is not None else None
        db.execute(
            text("""
                UPDATE sensor_files
                SET processing_status = :status, processing_started_at = NULL,
                    processing_reason_code = :reason,
                    processing_reason_detail = :detail,
                    processing_model_version = :model_version,
                    processing_report = :report
                WHERE id = :id
            """),
            {
                "id": job["id"],
                "status": status,
                "reason": reason,
                "detail": detail,
                "model_version": report["model_version"] if report is not None else None,
                "report": json.dumps(report) if report is not None else None,
            },
        )
        return True


def _mark_failed(db, job, error):
    logger.error("Pemrosesan berkas %s gagal: %s", job["id"], type(error).__name__)
    _finish(
        db, job, "Failed",
        reason="processing_error",
        detail="Pemrosesan gagal. Tim dapat memeriksa log dan mencoba kembali.",
    )


def process_next(db: Connection, persist) -> bool:
    """Proses satu tugas. persist menerima db, job, predictions, dan report."""
    job = claim_next(db)
    if job is None:
        return False

    try:
        predictions, report = classify_stored_csv(job)
        _finish(
            db, job, "Processed",
            save_result=lambda tx: persist(tx, job, predictions, report),
        )
    except ProcessingDeferred as error:
        _finish(db, job, "Pending", reason=error.code, detail=str(error))
    except SQLAlchemyError as error:
        if db.invalidated or getattr(error, "connection_invalidated", False):
            # Klaim dapat dipulihkan setelah database aktif kembali.
            raise
        _mark_failed(db, job, error)
    except Exception as error:
        _mark_failed(db, job, error)

    return True


def retry_failed(db: Connection, sensor_file_id: int) -> bool:
    """Antrekan kembali satu berkas Failed setelah masalah diperbaiki."""
    with db.begin():
        result = db.execute(
            text("""
                UPDATE sensor_files
                SET processing_status = 'Pending', processing_started_at = NULL,
                    processing_reason_code = NULL, processing_reason_detail = NULL,
                    processing_model_version = NULL, processing_report = NULL
                WHERE id = :id AND processing_status = 'Failed'
            """),
            {"id": sensor_file_id},
        )
        return result.rowcount == 1


def run_worker(persist, *, poll_seconds: float = 2.0):
    """Jalankan antrean dari proses terpisah setelah persist siap."""
    while True:
        try:
            with engine.connect() as db:
                worked = process_next(db, persist)
        except SQLAlchemyError as error:
            logger.warning("Akses database worker gagal: %s", type(error).__name__)
            worked = False

        if not worked:
            sleep(poll_seconds)