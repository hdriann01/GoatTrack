"""Endpoint notes; SQL berparameter dan autentikasi melalui helper bersama."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import text
from typing import Literal
from fastapi import Response
from feature_schemas import Page, CareRead, CareWrite
from .common import User, DB, Limit, Offset, CARE_SELECT, persist, care_row, goat_row, utc_naive

router = APIRouter()


@router.get("/care-logs", response_model=Page[CareRead], tags=["Catatan"])
def care_logs(
    user: User,
    db: DB,
    goat_id: int | None = None,
    record_type: Literal["Kondisi", "Pemeliharaan"] | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
):
    where = "WHERE 1=1"
    params = {"limit": limit, "offset": offset}
    if goat_id is not None:
        where += " AND n.goat_id=:goat_id"
        params["goat_id"] = goat_id
    if record_type is not None:
        where += " AND n.record_type=:record_type"
        params["record_type"] = record_type
    total = db.execute(text("SELECT COUNT(*) FROM care_logs n " + where), params).scalar_one()
    rows = (
        db.execute(
            text(
                CARE_SELECT
                + where
                + " ORDER BY n.event_time DESC,n.id DESC LIMIT :limit OFFSET :offset"
            ),
            params,
        )
        .mappings()
        .all()
    )
    return Page(items=[CareRead(**r) for r in rows], total=total, limit=limit, offset=offset)


@router.get("/care-logs/{note_id}", response_model=CareRead, tags=["Catatan"])
def get_care(note_id: int, user: User, db: DB):
    return care_row(db, note_id)


@router.post("/care-logs", response_model=CareRead, status_code=201, tags=["Catatan"])
def create_care(body: CareWrite, user: User, db: DB):
    with persist(db):
        goat_row(db, body.goat_id)
        result = db.execute(
            text(
                "INSERT INTO care_logs (user_id,goat_id,record_type,title,description,event_time) VALUES (:user_id,:goat_id,:record_type,:title,:description,:event_time)"
            ),
            {
                **body.model_dump(),
                "user_id": user.id,
                "event_time": utc_naive(body.event_time),
            },
        )
        result = care_row(db, result.lastrowid)
    return result


@router.put("/care-logs/{note_id}", response_model=CareRead, tags=["Catatan"])
def update_care(note_id: int, body: CareWrite, user: User, db: DB):
    with persist(db):
        old = care_row(db, note_id)
        if old.user_id != user.id:
            raise HTTPException(403, "Hanya pembuat catatan yang dapat mengubahnya.")
        goat_row(db, body.goat_id)
        db.execute(
            text(
                "UPDATE care_logs SET goat_id=:goat_id,record_type=:record_type,title=:title,description=:description,event_time=:event_time WHERE id=:id"
            ),
            {
                **body.model_dump(),
                "id": note_id,
                "event_time": utc_naive(body.event_time),
            },
        )
        result = care_row(db, note_id)
    return result


@router.delete("/care-logs/{note_id}", status_code=204, tags=["Catatan"])
def delete_care(note_id: int, user: User, db: DB):
    with persist(db):
        old = care_row(db, note_id)
        if old.user_id != user.id:
            raise HTTPException(403, "Hanya pembuat catatan yang dapat menghapusnya.")
        db.execute(text("DELETE FROM care_logs WHERE id=:id"), {"id": note_id})
    return Response(status_code=204)
