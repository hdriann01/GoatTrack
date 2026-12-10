"""Endpoint devices; SQL berparameter dan autentikasi melalui helper bersama."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import text
from feature_schemas import Page, DeviceRead, DeviceUpdate
from .common import User, DB, Limit, Offset, persist, device_row, require_row, active_session

router = APIRouter()


@router.get("/devices", response_model=Page[DeviceRead], tags=["Perangkat"])
def devices(user: User, db: DB, limit: Limit = 50, offset: Offset = 0):
    total = db.execute(text("SELECT COUNT(*) FROM devices")).scalar_one()
    ids = (
        db.execute(
            text("SELECT id FROM devices ORDER BY id LIMIT :limit OFFSET :offset"),
            {"limit": limit, "offset": offset},
        )
        .scalars()
        .all()
    )
    return Page(items=[device_row(db, i) for i in ids], total=total, limit=limit, offset=offset)


@router.patch("/devices/{device_id}", response_model=DeviceRead, tags=["Perangkat"])
def update_device(device_id: str, body: DeviceUpdate, user: User, db: DB):
    with persist(db):
        require_row(
            db,
            "SELECT id FROM devices WHERE id=:id FOR UPDATE",
            {"id": device_id},
            "Perangkat tidak ditemukan.",
        )
        if body.status != "Active" and active_session(db, "device_id", device_id):
            raise HTTPException(
                409, "Selesaikan penggunaan collar sebelum menonaktifkan perangkat."
            )
        db.execute(
            text("UPDATE devices SET status=:status WHERE id=:id"),
            {"status": body.status, "id": device_id},
        )
        result = device_row(db, device_id)
    return result
