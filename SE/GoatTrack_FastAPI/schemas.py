"""Bentuk data yang dikirim API ke aplikasi."""

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class UTCResponse(BaseModel):
    @field_validator("*", mode="after")
    @classmethod
    def normalize_datetime(cls, value):
        # DATETIME MariaDB dikembalikan tanpa zona; konvensi penyimpanannya UTC.
        if isinstance(value, datetime):
            if value.tzinfo is None:
                return value.replace(tzinfo=timezone.utc)
            return value.astimezone(timezone.utc)
        return value


class DatabaseHealth(UTCResponse):
    status: Literal["connected"]
    database: str
    server_version: str
    checked_at: datetime


class GoatRead(UTCResponse):
    goat_id: int = Field(ge=1)
    name_or_tag: str
    age_months: int | None = Field(default=None, ge=0)
    gender: Literal["Jantan", "Betina"]
    physical_traits: str | None
    created_at: datetime
    updated_at: datetime


class GoatList(BaseModel):
    items: list[GoatRead]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)


class UserRead(BaseModel):
    id: int = Field(ge=1)
    name: str
    email: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int | None = Field(default=None, gt=0)
    user: UserRead

SensorProcessingStatus = Literal["Pending", "Processing", "Processed", "Failed"]


class SensorFileIdentity(UTCResponse):
    sensor_file_id: int = Field(ge=1)
    device_id: str
    boot_id: str
    file_sequence: int = Field(ge=1)
    file_sha256: str | None
    processing_status: SensorProcessingStatus


class SensorUploadReceipt(SensorFileIdentity):
    file_sha256: str
    stored: Literal[True]
    duplicate: bool
    status_url: str


class SensorFileStatus(SensorFileIdentity):
    session_id: int | None
    received_at: datetime
    recording_start_at: datetime | None
    recording_end_at: datetime | None
    processing_started_at: datetime | None
    model_version: str | None
    reason_code: str | None
    reason_detail: str | None
    accepted_windows: int | None
    skipped_windows: int | None
