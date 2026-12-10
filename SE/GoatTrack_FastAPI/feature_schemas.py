from datetime import date, datetime
from typing import Generic, Literal, TypeVar

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from schemas import GoatRead, UTCResponse

Gender = Literal["Jantan", "Betina"]
DeviceStatus = Literal["Active", "Inactive", "Maintenance"]
Activity = Literal["Makan/Merumput", "Berjalan", "Tidak Aktif", "Berlari", "Berkelahi"]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class GoatWrite(InputModel):
    name_or_tag: str = Field(min_length=1, max_length=100)
    age_months: int | None = Field(default=None, ge=0, le=4294967295)
    gender: Gender
    physical_traits: str | None = Field(default=None, max_length=10000)
    photo_base64: str | None = Field(default=None, repr=False)


class SessionWrite(InputModel):
    goat_id: int = Field(ge=1)
    device_id: str = Field(min_length=1, max_length=32)
    start_time: AwareDatetime
    end_time: AwareDatetime | None = None

    @model_validator(mode="after")
    def check_order(self):
        if self.end_time is not None and self.end_time <= self.start_time:
            raise ValueError("Waktu selesai harus setelah waktu mulai.")
        return self


class SessionClose(InputModel):
    end_time: AwareDatetime


class SessionRead(UTCResponse):
    id: int
    goat_id: int
    goat_name: str
    photo_version: str | None = None
    device_id: str
    start_time: datetime
    end_time: datetime | None
    status: Literal["Active", "Completed"]


class GoatDetail(GoatRead):
    photo_version: str | None = None
    active_session: SessionRead | None = None
    last_recording_at: datetime | None = None


class DeviceWrite(InputModel):
    id: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,32}$")
    mac_address: str = Field(pattern=r"^(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")
    status: DeviceStatus = "Active"


class DeviceUpdate(InputModel):
    status: DeviceStatus


class DeviceRead(UTCResponse):
    id: str
    mac_address: str
    status: DeviceStatus
    last_sync_at: datetime | None
    last_received_at: datetime | None = None
    active_session: SessionRead | None = None


class DeviceCreated(DeviceRead):
    credential: str = Field(repr=False)


class CareWrite(InputModel):
    goat_id: int = Field(ge=1)
    record_type: Literal["Kondisi", "Pemeliharaan"]
    title: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=10000)
    event_time: AwareDatetime


class CareRead(UTCResponse):
    id: int
    user_id: int
    user_name: str
    goat_id: int
    goat_name: str
    photo_version: str | None = None
    record_type: Literal["Kondisi", "Pemeliharaan"]
    title: str
    description: str | None
    event_time: datetime
    created_at: datetime


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


class ActivityDuration(BaseModel):
    label: Activity
    duration_seconds: float = Field(ge=0)


class ActivitySummary(UTCResponse):
    goat_id: int
    goat_name: str
    date: date
    display_timezone: Literal["Asia/Makassar"] = "Asia/Makassar"
    duration_unit: Literal["seconds"] = "seconds"
    model_version: str | None
    has_data: bool
    activities: list[ActivityDuration]
    valid_duration_seconds: float
    upload_pause_seconds: float = Field(default=0, ge=0)
    first_window_at: datetime | None
    last_window_at: datetime | None
    received_at: datetime | None
