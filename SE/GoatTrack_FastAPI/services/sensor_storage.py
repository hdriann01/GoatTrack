"""Validasi dan simpan satu unggahan CSV collar."""

import json
import os
from datetime import datetime
from hashlib import file_digest, sha256
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from typing import BinaryIO, Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import Connection, text

from services.sensor_csv import MAX_INT64, SensorCsvError, parse_sensor_csv
from settings import BASE_DIR

STORAGE_DIR = Path("private_storage/sensor_csv")
# Sisakan sedikit ruang untuk menutup berkas dan memulai sampel pertama.
MAX_UPLOAD_PAUSE_MS = 16 * 60 * 1000


class TimeReference(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    anchor_timestamp_ms: int = Field(ge=0, le=MAX_INT64)
    anchor_utc: str = Field(
        pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?Z$"
    )
    source: Literal["sntp", "manual_verified"]
    uncertainty_ms: int = Field(ge=0, le=MAX_INT64)

    @field_validator("anchor_utc")
    @classmethod
    def validate_utc(cls, value: str) -> str:
        datetime.fromisoformat(value)
        return value


class UploadPause(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    start_ms: int = Field(ge=0, le=MAX_INT64)
    end_ms: int = Field(ge=1, le=MAX_INT64)

    @model_validator(mode="after")
    def validate_range(self):
        if not 0 < self.end_ms - self.start_ms <= MAX_UPLOAD_PAUSE_MS:
            raise ValueError("Rentang jeda pengiriman tidak valid.")
        return self


class UploadMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_min_length=1)

    schema_version: Literal["goattrack.sensor-upload.v1"]
    device_id: str = Field(max_length=32)
    boot_id: str = Field(max_length=64)
    file_sequence: int = Field(ge=1, le=4_294_967_295)
    firmware_version: str
    file_sha256: str = Field(pattern=r"^[0-9A-Fa-f]{64}$")
    time_reference: TimeReference | None
    upload_pause: UploadPause | None = None

    @field_validator("file_sha256")
    @classmethod
    def normalize_sha256(cls, value: str) -> str:
        return value.lower()


def _write_csv(source: BinaryIO, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with NamedTemporaryFile(
            mode="wb", dir=destination.parent, suffix=".part", delete=False
        ) as temporary:
            temp_path = Path(temporary.name)
            source.seek(0)
            copyfileobj(source, temporary, length=128 * 1024)
            temporary.flush()
            os.fsync(temporary.fileno())

        os.replace(temp_path, destination)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def store_sensor_csv(
    db: Connection,
    device_id: str,
    metadata: UploadMetadata,
    source: BinaryIO,
    filename: str | None,
) -> dict:
    if metadata.device_id != device_id:
        raise HTTPException(403, "ID perangkat pada metadata berbeda dari header.")

    source.seek(0)
    sha = file_digest(source, "sha256").hexdigest()
    if sha != metadata.file_sha256:
        raise HTTPException(422, "SHA-256 isi CSV berbeda dari metadata.")

    source.seek(0)
    try:
        _, summary = parse_sensor_csv(source)
    except SensorCsvError as error:
        status = 413 if error.code == "file_too_large" else 422
        raise HTTPException(
            status, {"code": error.code, "message": str(error)}
        ) from None

    pause = metadata.upload_pause
    if pause is not None and (
        metadata.file_sequence < 2 or pause.end_ms != summary["sensor_start_ms"]
    ):
        raise HTTPException(422, "Jeda harus berakhir pada sampel pertama CSV berikutnya.")

    identity = {
        "device_id": device_id,
        "boot_id": metadata.boot_id,
        "file_sequence": metadata.file_sequence,
    }
    key_bytes = json.dumps(list(identity.values())).encode("utf-8")
    relative_path = STORAGE_DIR / f"{sha256(key_bytes).hexdigest()}.csv"
    destination = BASE_DIR / relative_path
    upload_metadata = metadata.model_dump(mode="json")
    if pause is None:
        upload_metadata.pop("upload_pause")  # Identitas metadata firmware lama.

    # Urutkan penyimpanan dari collar yang sama sampai transaksi selesai.
    device_status = db.execute(
        text("SELECT status FROM devices WHERE id = :device_id FOR UPDATE"),
        {"device_id": device_id},
    ).scalar_one_or_none()
    if device_status != "Active":
        raise HTTPException(403, "Perangkat tidak aktif.")

    existing = db.execute(
        text("""
            SELECT id, file_path, file_sha256, file_size_bytes,
                   upload_metadata, processing_status
            FROM sensor_files
            WHERE device_id = :device_id AND boot_id = :boot_id
              AND file_sequence = :file_sequence
            FOR UPDATE
        """),
        identity,
    ).mappings().one_or_none()

    if existing is not None:
        if (
            existing["file_sha256"] != sha
            or not existing["upload_metadata"]
            or json.loads(existing["upload_metadata"]) != upload_metadata
        ):
            raise HTTPException(
                409, "Identitas berkas sudah dipakai untuk unggahan berbeda."
            )

        if (
            existing["file_path"] != relative_path.as_posix()
            or existing["file_size_bytes"] != summary["file_size_bytes"]
            or not destination.is_file()
            or destination.stat().st_size != summary["file_size_bytes"]
        ):
            raise HTTPException(
                503, "Berkas yang tercatat perlu diperiksa di penyimpanan."
            )

        with destination.open("rb") as saved:
            if file_digest(saved, "sha256").hexdigest() != sha:
                raise HTTPException(503, "Keutuhan berkas tersimpan perlu diperiksa.")

        file_id = existing["id"]
        processing_status = existing["processing_status"]
    else:
        basename = (filename or "").replace("\\", "/").rsplit("/", 1)[-1]
        basename = "".join(char for char in basename if char.isprintable())[:255]
        result = db.execute(
            text("""
                INSERT INTO sensor_files (
                    device_id, boot_id, file_sequence, file_name, file_path,
                    sample_count, first_sample_index, last_sample_index,
                    sensor_start_ms, sensor_end_ms, file_sha256, file_size_bytes,
                    upload_metadata, processing_status, processing_reason_code
                ) VALUES (
                    :device_id, :boot_id, :file_sequence, :file_name, :file_path,
                    :sample_count, :first_sample_index, :last_sample_index,
                    :sensor_start_ms, :sensor_end_ms, :file_sha256, :file_size_bytes,
                    :upload_metadata, 'Pending', :reason
                )
            """),
            {
                **identity,
                **summary,
                "file_name": basename or "sensor.csv",
                "file_path": relative_path.as_posix(),
                "file_sha256": sha,
                "upload_metadata": json.dumps(upload_metadata),
                "reason": "waiting_for_time" if metadata.time_reference is None else None,
            },
        )
        _write_csv(source, destination)
        file_id = result.lastrowid
        processing_status = "Pending"

    # Bila commit gagal, percobaan ulang memakai jalur identitas yang sama.
    db.commit()
    return {
        "sensor_file_id": file_id,
        **identity,
        "file_sha256": sha,
        "stored": True,
        "duplicate": existing is not None,
        "processing_status": processing_status,
        "status_url": f"/api/v1/sensor-files/{file_id}",
    }
