"""Endpoint goats; SQL berparameter dan autentikasi melalui helper bersama."""

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import text
from feature_schemas import Page, GoatDetail, GoatWrite
from services.goat_photos import read_photo, save_photo
from .common import User, DB, Limit, Offset, persist, goat_row, require_row

router = APIRouter()


@router.get("/goats", response_model=Page[GoatDetail], tags=["Kambing"])
def goats(user: User, db: DB, limit: Limit = 50, offset: Offset = 0):
    total = db.execute(text("SELECT COUNT(*) FROM goats WHERE archived_at IS NULL")).scalar_one()
    ids = (
        db.execute(
            text(
                "SELECT goat_id FROM goats WHERE archived_at IS NULL "
                "ORDER BY goat_id LIMIT :limit OFFSET :offset"
            ),
            {"limit": limit, "offset": offset},
        )
        .scalars()
        .all()
    )
    return Page(items=[goat_row(db, i) for i in ids], total=total, limit=limit, offset=offset)


@router.get("/goats/{goat_id}", response_model=GoatDetail, tags=["Kambing"])
def get_goat(goat_id: int, user: User, db: DB):
    return goat_row(db, goat_id)


@router.get("/goats/{goat_id}/photo/{version}", tags=["Kambing"], response_class=Response)
def get_goat_photo(goat_id: int, version: str, user: User, db: DB):
    return Response(
        read_photo(db, goat_id, version),
        media_type="image/jpeg",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/goats", response_model=GoatDetail, status_code=201, tags=["Kambing"])
def create_goat(body: GoatWrite, user: User, db: DB):
    with persist(db):
        result = db.execute(
            text(
                "INSERT INTO goats (name_or_tag,age_months,gender,physical_traits) VALUES (:name_or_tag,:age_months,:gender,:physical_traits)"
            ),
            body.model_dump(exclude={"photo_base64"}),
        )
        if body.photo_base64 is not None:
            save_photo(db, result.lastrowid, body.photo_base64)
        result = goat_row(db, result.lastrowid)
    return result


@router.put("/goats/{goat_id}", response_model=GoatDetail, tags=["Kambing"])
def update_goat(goat_id: int, body: GoatWrite, user: User, db: DB):
    with persist(db):
        goat_row(db, goat_id)
        db.execute(
            text(
                "UPDATE goats SET name_or_tag=:name_or_tag,age_months=:age_months,gender=:gender,physical_traits=:physical_traits WHERE goat_id=:id"
            ),
            {**body.model_dump(exclude={"photo_base64"}), "id": goat_id},
        )
        if "photo_base64" in body.model_fields_set:
            save_photo(db, goat_id, body.photo_base64)
        result = goat_row(db, goat_id)
    return result


@router.delete("/goats/{goat_id}", status_code=204, tags=["Kambing"])
def delete_goat(goat_id: int, user: User, db: DB):
    params = {"id": goat_id}
    with persist(db):
        goat = require_row(
            db,
            "SELECT archived_at FROM goats WHERE goat_id=:id FOR UPDATE",
            params,
            "Kambing tidak ditemukan.",
        )
        if goat["archived_at"] is None:
            active = db.execute(
                text(
                    "SELECT id FROM sessions WHERE goat_id=:id AND status='Active' "
                    "LIMIT 1 FOR UPDATE"
                ),
                params,
            ).first()
            if active:
                raise HTTPException(
                    409, "Selesaikan penggunaan collar sebelum menghapus kambing."
                )
            # Riwayat tetap menunjuk ke profil yang sama setelah keluar dari daftar.
            db.execute(
                text("UPDATE goats SET archived_at=UTC_TIMESTAMP(3) WHERE goat_id=:id"),
                params,
            )
    return Response(status_code=204)
