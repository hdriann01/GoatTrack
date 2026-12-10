"""Endpoint sessions; SQL berparameter dan autentikasi melalui helper bersama."""

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from sqlalchemy import text
from feature_schemas import Page, SessionRead, SessionWrite, SessionClose
from .common import (
    User,
    DB,
    Limit,
    Offset,
    SESSION_SELECT,
    WITA,
    persist,
    require_row,
    session_row,
    utc_naive,
)

router = APIRouter()


@router.get("/sessions", response_model=Page[SessionRead], tags=["Penggunaan collar"])
def sessions(
    user: User,
    db: DB,
    goat_id: int | None = None,
    device_id: str | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
):
    where = "WHERE 1=1"
    params = {"limit": limit, "offset": offset}
    if goat_id is not None:
        where += " AND s.goat_id=:goat_id"
        params["goat_id"] = goat_id
    if device_id is not None:
        where += " AND s.device_id=:device_id"
        params["device_id"] = device_id
    total = db.execute(text("SELECT COUNT(*) FROM sessions s " + where), params).scalar_one()
    rows = (
        db.execute(
            text(
                SESSION_SELECT
                + where
                + " ORDER BY s.start_time DESC,s.id DESC LIMIT :limit OFFSET :offset"
            ),
            params,
        )
        .mappings()
        .all()
    )
    return Page(items=[SessionRead(**r) for r in rows], total=total, limit=limit, offset=offset)


@router.post(
    "/sessions", response_model=SessionRead, status_code=201, tags=["Penggunaan collar"]
)
def create_session(body: SessionWrite, user: User, db: DB):
    start = utc_naive(body.start_time)
    end = utc_naive(body.end_time) if body.end_time else None
    bound = end or datetime(9999, 12, 31, 23, 59, 59, 999000)
    with persist(db):
        device = require_row(
            db,
            "SELECT id,status FROM devices WHERE id=:id FOR UPDATE",
            {"id": body.device_id},
            "Perangkat tidak ditemukan.",
        )
        require_row(
            db,
            "SELECT goat_id FROM goats WHERE goat_id=:id AND archived_at IS NULL FOR UPDATE",
            {"id": body.goat_id},
            "Kambing tidak ditemukan.",
        )
        if device["status"] != "Active":
            raise HTTPException(409, "Perangkat belum berstatus aktif.")
        conflict = db.execute(
            text(
                "SELECT start_time, end_time FROM sessions "
                "WHERE (device_id=:device OR goat_id=:goat) "
                "AND start_time<:end AND end_time_bound>:start "
                "ORDER BY end_time IS NULL DESC, start_time DESC LIMIT 1 FOR UPDATE"
            ),
            {"device": body.device_id, "goat": body.goat_id, "start": start, "end": bound},
        ).mappings().first()
        if conflict is not None:
            if conflict["end_time"] is None:
                message = "Collar atau kambing masih tercatat dalam sesi aktif. Selesaikan sesi itu terlebih dahulu."
            else:
                start_wita = conflict["start_time"].replace(tzinfo=timezone.utc).astimezone(WITA)
                end_wita = conflict["end_time"].replace(tzinfo=timezone.utc).astimezone(WITA)
                message = (
                    f"Waktu bentrok dengan sesi yang tercatat "
                    f"({start_wita:%d/%m/%Y %H:%M:%S}–{end_wita:%d/%m/%Y %H:%M:%S} WITA). "
                    "Pilih waktu di luar rentang itu."
                )
            raise HTTPException(409, message)
        result = db.execute(
            text(
                "INSERT INTO sessions (goat_id,device_id,created_by,start_time,end_time,status) "
                "VALUES (:goat,:device,:user,:start,:end,:status)"
            ),
            {
                "goat": body.goat_id,
                "device": body.device_id,
                "user": user.id,
                "start": start,
                "end": end,
                "status": "Completed" if end else "Active",
            },
        )
        result = session_row(db, result.lastrowid)
    return result


@router.post(
    "/sessions/{session_id}/close", response_model=SessionRead, tags=["Penggunaan collar"]
)
def close_session(session_id: int, body: SessionClose, user: User, db: DB):
    with persist(db):
        row = session_row(db, session_id)
        require_row(
            db,
            "SELECT id FROM devices WHERE id=:id FOR UPDATE",
            {"id": row.device_id},
            "Perangkat tidak ditemukan.",
        )
        current = require_row(
            db,
            "SELECT id,status,start_time FROM sessions WHERE id=:id FOR UPDATE",
            {"id": session_id},
            "Penggunaan tidak ditemukan.",
        )
        end = utc_naive(body.end_time)
        if current["status"] != "Active":
            raise HTTPException(409, "Penggunaan collar sudah selesai.")
        if end <= current["start_time"]:
            raise HTTPException(422, "Waktu selesai harus setelah waktu pemasangan.")
        db.execute(
            text("UPDATE sessions SET end_time=:end,status='Completed' WHERE id=:id"),
            {"end": end, "id": session_id},
        )
        result = session_row(db, session_id)
    return result
