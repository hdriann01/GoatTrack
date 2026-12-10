"""Pendaftaran collar oleh tim melalui server, terpisah dari API peternak."""

import hashlib
import secrets

from sqlalchemy import Connection, text

from feature_schemas import DeviceCreated, DeviceWrite


def register_device(connection: Connection, body: DeviceWrite) -> DeviceCreated:
    """Panggil dalam transaksi; ID/MAC harus berasal dari perangkat sebenarnya.

    Pemanggil melakukan commit sebelum memperlihatkan kode akses kepada tim.
    Hanya hash kode acak yang disimpan; kode tidak bisa dibaca ulang dari GET.
    """
    credential = secrets.token_urlsafe(32)
    mac_address = body.mac_address.upper()
    connection.execute(
        text(
            "INSERT INTO devices (id,mac_address,credential_hash,status) "
            "VALUES (:id,:mac_address,:credential_hash,:status)"
        ),
        {
            "id": body.id,
            "mac_address": mac_address,
            "credential_hash": hashlib.sha256(credential.encode()).hexdigest(),
            "status": body.status,
        },
    )
    return DeviceCreated(
        id=body.id,
        mac_address=mac_address,
        status=body.status,
        last_sync_at=None,
        credential=credential,
    )
