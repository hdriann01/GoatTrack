"""Koneksi ke database yang sudah ada; tidak membuat atau mengubah tabel."""

from collections.abc import Iterator
import logging

from fastapi import HTTPException, status
from sqlalchemy import Connection, create_engine
from sqlalchemy.exc import SQLAlchemyError

from settings import get_settings

logger = logging.getLogger(__name__)

engine = create_engine(
    get_settings().database_url,
    pool_pre_ping=True,
    pool_recycle=1800,
    pool_size=5,
    max_overflow=5,
    echo=False,
    hide_parameters=True,
    connect_args={
        "connect_timeout": 5,
        "read_timeout": 10,
        "write_timeout": 10,
        "init_command": "SET time_zone = '+00:00'",
    },
)


def get_connection() -> Iterator[Connection]:
    """Pinjam satu koneksi per permintaan; kembalikan setelah selesai."""
    try:
        with engine.connect() as connection:
            yield connection
    except SQLAlchemyError as error:
        # Jenis error cukup untuk log; hindari menampilkan kredensial atau SQL.
        logger.error("Akses database gagal: %s", type(error).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Database belum dapat diakses. Periksa layanan MySQL di XAMPP "
                "dan pengaturan database pada backend."
            ),
        ) from None
