"""Endpoint activities; SQL berparameter dan autentikasi melalui helper bersama."""

from fastapi import APIRouter
from sqlalchemy import text
from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated
from fastapi import Query
from feature_schemas import ActivitySummary, ActivityDuration
from services.sensor_storage import MAX_UPLOAD_PAUSE_MS, UploadPause
from .common import User, DB, WITA, LABELS, goat_row

router = APIRouter()


def _upload_pause_seconds(db: DB, params: dict) -> float:
    start, end = params["start"], params["end"]
    rows = db.execute(
        text("""
            SELECT f.recording_start_at,
                   JSON_EXTRACT(f.upload_metadata, '$.upload_pause') AS pause,
                   s.start_time, s.end_time
            FROM sessions s JOIN sensor_files f ON f.device_id = s.device_id
            WHERE s.goat_id = :goat AND s.start_time < :end
              AND (s.end_time IS NULL OR s.end_time > :start)
              AND f.processing_status = 'Processed'
              AND f.recording_start_at >= :start AND f.recording_start_at < :latest
              AND JSON_CONTAINS_PATH(f.upload_metadata, 'one', '$.upload_pause')
        """),
        {**params, "latest": end + timedelta(milliseconds=MAX_UPLOAD_PAUSE_MS)},
    ).mappings()
    total = 0.0
    for row in rows:
        # Jeda berakhir pada sampel pertama. Gunakan waktu UTC yang dipakai worker.
        pause = UploadPause.model_validate_json(row["pause"])
        pause_end = row["recording_start_at"]
        pause_start = pause_end - timedelta(milliseconds=pause.end_ms - pause.start_ms)
        overlap_start = max(start, pause_start, row["start_time"])
        overlap_end = min(end, pause_end, row["end_time"] or end)
        total += max(0, (overlap_end - overlap_start).total_seconds())
    return total


@router.get("/activity-summary", response_model=ActivitySummary, tags=["Aktivitas"])
def activity_summary(
    goat_id: int,
    date: date,
    user: User,
    db: DB,
    model_version: Annotated[str | None, Query(max_length=50)] = None,
):
    goat = goat_row(db, goat_id)
    start = (
        datetime.combine(date, time.min, tzinfo=WITA)
        .astimezone(timezone.utc)
        .replace(tzinfo=None)
    )
    end = start + timedelta(days=1)
    params = {"goat": goat_id, "start": start, "end": end}
    where = (
        " WHERE s.goat_id=:goat "
        "AND p.window_start_time<:end AND p.window_end_time>:start "
    )
    join = " FROM predictions p JOIN sessions s ON s.id=p.session_id JOIN sensor_files f ON f.id=p.sensor_file_id "
    if model_version is None:
        # Gunakan hasil pemrosesan terbaru per berkas. Prediksi lama tetap dapat diaudit.
        where += "AND (f.processing_model_version IS NULL OR f.processing_model_version=p.model_version) "
        model_version = db.execute(
            text(
                "SELECT p.model_version"
                + join
                + where
                + "ORDER BY p.created_at DESC,p.id DESC LIMIT 1"
            ),
            params,
        ).scalar_one_or_none()
        if model_version is None:
            model_version = db.execute(
                text("""
                    SELECT f.processing_model_version
                    FROM sensor_files f JOIN sessions s ON s.id=f.session_id
                    WHERE s.goat_id=:goat AND f.processing_status='Processed'
                      AND f.processing_model_version IS NOT NULL
                      AND f.recording_start_at<:end AND f.recording_end_at>:start
                    ORDER BY f.received_at DESC,f.id DESC LIMIT 1
                """), params,
            ).scalar_one_or_none()
    rows = []
    if model_version is not None:
        params["model"] = model_version
        rows = (
            db.execute(
                text(
                    "SELECT p.predicted_activity AS label, "
                    "SUM(TIMESTAMPDIFF(MICROSECOND,GREATEST(p.window_start_time,:start),LEAST(p.window_end_time,:end)))/1000000 AS seconds, "
                    "MIN(GREATEST(p.window_start_time,:start)) AS first_at, "
                    "MAX(LEAST(p.window_end_time,:end)) AS last_at, MAX(f.received_at) AS received_at"
                    + join
                    + where
                    + "AND p.model_version=:model GROUP BY p.predicted_activity"
                ),
                params,
            )
            .mappings()
            .all()
        )
    durations = {r["label"]: float(r["seconds"]) for r in rows}
    return ActivitySummary(
        goat_id=goat_id,
        goat_name=goat.name_or_tag,
        date=date,
        model_version=model_version,
        has_data=bool(rows),
        activities=[
            ActivityDuration(label=label, duration_seconds=durations.get(label, 0))
            for label in LABELS
        ],
        valid_duration_seconds=sum(durations.values()),
        upload_pause_seconds=_upload_pause_seconds(db, params),
        first_window_at=min((r["first_at"] for r in rows), default=None),
        last_window_at=max((r["last_at"] for r in rows), default=None),
        received_at=max((r["received_at"] for r in rows), default=None),
    )
