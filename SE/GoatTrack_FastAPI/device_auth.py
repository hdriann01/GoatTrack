"""Autentikasi perangkat untuk API unggah sensor."""

from hashlib import sha256
from hmac import compare_digest
import re
from typing import Annotated

from fastapi import Depends, Header, HTTPException
from sqlalchemy import Connection, text

from database import get_connection


def authenticate_device(
    connection: Connection, device_id: str, token: str
) -> str:
    invalid = HTTPException(
        status_code=401,
        detail="Kredensial perangkat tidak valid.",
        headers={"WWW-Authenticate": 'DeviceToken realm="GoatTrack"'},
    )

    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,32}", device_id):
        raise invalid
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        raise invalid

    device = connection.execute(
        text("SELECT id, credential_hash, status FROM devices WHERE id = :device_id"),
        {"device_id": device_id},
    ).mappings().one_or_none()

    if device is None or device["id"] != device_id:
        raise invalid

    sent_hash = sha256(token.encode("ascii")).hexdigest().encode("ascii")
    stored_hash = device["credential_hash"].encode("utf-8")
    if not compare_digest(sent_hash, stored_hash):
        raise invalid

    if device["status"] != "Active":
        raise HTTPException(403, "Perangkat tidak aktif.")

    return device["id"]


def get_authenticated_device(
    connection: Annotated[Connection, Depends(get_connection)],
    device_ids: Annotated[list[str] | None, Header(alias="X-Device-ID")] = None,
    device_tokens: Annotated[list[str] | None, Header(alias="X-Device-Token")] = None,
) -> str:
    # Minta tepat satu nilai untuk setiap header kredensial.
    device_id = device_ids[0] if device_ids and len(device_ids) == 1 else ""
    token = device_tokens[0] if device_tokens and len(device_tokens) == 1 else ""
    return authenticate_device(connection, device_id, token)