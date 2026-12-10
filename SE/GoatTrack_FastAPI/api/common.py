"""Fitur aplikasi memakai tabel yang ada; tidak mengisi data contoh."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Annotated
from fastapi import Depends, HTTPException, Query
from sqlalchemy import Connection, text
from sqlalchemy.exc import IntegrityError
from auth import get_current_user
from database import get_connection
from feature_schemas import GoatDetail, DeviceRead, CareRead, SessionRead
from schemas import UserRead

DB = Annotated[Connection, Depends(get_connection)]
User = Annotated[UserRead, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]
WITA = timezone(timedelta(hours=8))
LABELS = ("Makan/Merumput", "Berjalan", "Tidak Aktif", "Berlari", "Berkelahi")
SESSION_SELECT = (
    "SELECT s.id, s.goat_id, g.name_or_tag AS goat_name, s.device_id, "
    "s.start_time, s.end_time, s.status, p.photo_version FROM sessions s "
    "JOIN goats g ON g.goat_id=s.goat_id "
    "LEFT JOIN goat_photos p ON p.goat_id=g.goat_id "
)
CARE_SELECT = (
    "SELECT n.id,n.user_id,u.name AS user_name,n.goat_id,g.name_or_tag AS goat_name,"
    "n.record_type,n.title,n.description,n.event_time,n.created_at,p.photo_version "
    "FROM care_logs n JOIN users u ON u.id=n.user_id "
    "JOIN goats g ON g.goat_id=n.goat_id "
    "LEFT JOIN goat_photos p ON p.goat_id=g.goat_id "
)


def utc_naive(value: datetime) -> datetime:
    return value.astimezone(timezone.utc).replace(tzinfo=None)


@contextmanager
def persist(db: Connection):
    # Authentikasi dapat sudah memulai transaksi baca pada koneksi yang sama.
    # Commit dilakukan sebelum respons sukses dikirim ke aplikasi.
    try:
        yield
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            409,
            "Data berbenturan dengan data yang sudah tersimpan. Periksa identitas dan waktu penggunaan collar.",
        ) from None
    except Exception:
        db.rollback()
        raise


def require_row(db, sql, params, message):
    row = db.execute(text(sql), params).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, message)
    return row


def session_row(db, session_id):
    row = require_row(
        db,
        SESSION_SELECT + "WHERE s.id=:id",
        {"id": session_id},
        "Catatan penggunaan collar tidak ditemukan.",
    )
    return SessionRead(**row)


def active_session(db, column, value):
    # column hanya dipilih dari konstanta internal, bukan isian pengguna.
    assert column in ("goat_id", "device_id")
    row = (
        db.execute(
            text(
                SESSION_SELECT
                + f"WHERE s.{column}=:value AND s.status='Active' ORDER BY s.id DESC LIMIT 1"
            ),
            {"value": value},
        )
        .mappings()
        .one_or_none()
    )
    return SessionRead(**row) if row else None


def goat_row(db, goat_id):
    row = require_row(
        db,
        "SELECT g.*, p.photo_version FROM goats g "
        "LEFT JOIN goat_photos p ON p.goat_id=g.goat_id WHERE g.goat_id=:id",
        {"id": goat_id},
        "Kambing tidak ditemukan.",
    )
    last = db.execute(
        text(
            "SELECT MAX(f.recording_end_at) FROM sensor_files f "
            "JOIN sessions s ON s.id=f.session_id WHERE s.goat_id=:id"
        ),
        {"id": goat_id},
    ).scalar_one()
    return GoatDetail(
        **row, active_session=active_session(db, "goat_id", goat_id), last_recording_at=last
    )


def device_row(db, device_id):
    row = require_row(
        db,
        "SELECT id,mac_address,status,last_sync_at FROM devices WHERE id=:id",
        {"id": device_id},
        "Perangkat tidak ditemukan.",
    )
    last = db.execute(
        text("SELECT MAX(received_at) FROM sensor_files WHERE device_id=:id"), {"id": device_id}
    ).scalar_one()
    return DeviceRead(
        **row, active_session=active_session(db, "device_id", device_id), last_received_at=last
    )


def care_row(db, note_id):
    return CareRead(
        **require_row(
            db, CARE_SELECT + "WHERE n.id=:id", {"id": note_id}, "Catatan tidak ditemukan."
        )
    )
