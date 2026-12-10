"""Pengaturan lokal backend; modul ini tidak membuka koneksi database."""

from functools import lru_cache
import os
from pathlib import Path

from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy.engine import URL

BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    api_host: str = Field(default="0.0.0.0", min_length=1)
    api_port: int = Field(default=8000, ge=1, le=65535)
    api_reload: bool = False

    db_host: str = Field(default="127.0.0.1", min_length=1)
    db_port: int = Field(default=3306, ge=1, le=65535)
    db_name: str = Field(default="dbgoattrack", min_length=1)
    db_user: str = Field(default="root", min_length=1)
    db_password: SecretStr = SecretStr("")

    jwt_secret: SecretStr = Field(min_length=32)
    model_assets_dir: Path = BASE_DIR / "model_assets"

    @property
    def database_url(self) -> URL:
        # URL.create menangani karakter khusus dalam kata sandi.
        return URL.create(
            "mysql+pymysql",
            username=self.db_user,
            password=self.db_password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
            query={"charset": "utf8mb4"},
        )


@lru_cache
def get_settings() -> Settings:
    # Lokasi .env mengikuti berkas backend, bukan folder terminal saat dibuka.
    file_values = dotenv_values(BASE_DIR / ".env", interpolate=False)
    values = {}
    for field_name in Settings.model_fields:
        env_name = field_name.upper()
        value = os.environ.get(env_name, file_values.get(env_name))
        if value is not None:
            values[field_name] = value
    return Settings.model_validate(values)
