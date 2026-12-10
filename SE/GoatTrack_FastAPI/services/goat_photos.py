"""Validasi foto profil dan simpan bersama perubahan profil dalam satu transaksi."""

from base64 import b64decode
from binascii import Error as Base64Error
from hashlib import sha256
from io import BytesIO

from fastapi import HTTPException
from PIL import Image, ImageOps
from sqlalchemy import Connection, text

MAX_PHOTO_BYTES = 2 * 1024 * 1024
MAX_PHOTO_PIXELS = 20_000_000


def _jpeg_photo(encoded: str) -> bytes:
    if len(encoded) > 4 * ((MAX_PHOTO_BYTES + 2) // 3):
        raise HTTPException(413, "Ukuran foto maksimal 2 MB.")
    try:
        data = b64decode(encoded, validate=True)
    except (Base64Error, ValueError):
        raise HTTPException(422, "Foto tidak dapat dibaca.") from None

    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(413, "Ukuran foto maksimal 2 MB.")
    try:
        with Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > MAX_PHOTO_PIXELS:
                raise HTTPException(422, "Resolusi foto terlalu besar. Pilih foto yang lebih kecil.")
            photo = ImageOps.exif_transpose(image)
            photo.thumbnail((1024, 1024))
            output = BytesIO()
            # Simpan piksel saja supaya metadata lokasi dari galeri tidak ikut terbawa.
            photo.convert("RGB").save(output, format="JPEG", quality=84)
            return output.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(422, "Pilih foto JPG, PNG, atau WebP yang dapat dibuka.") from None


def save_photo(db: Connection, goat_id: int, encoded: str | None) -> None:
    if encoded is None:
        db.execute(text("DELETE FROM goat_photos WHERE goat_id=:id"), {"id": goat_id})
        return
    photo = _jpeg_photo(encoded)
    db.execute(
        text("""
            INSERT INTO goat_photos (goat_id, photo_version, photo)
            VALUES (:id, :version, :photo)
            ON DUPLICATE KEY UPDATE photo_version=VALUES(photo_version), photo=VALUES(photo)
        """),
        {"id": goat_id, "version": sha256(photo).hexdigest(), "photo": photo},
    )


def read_photo(db: Connection, goat_id: int, version: str) -> bytes:
    photo = db.execute(
        text("SELECT photo FROM goat_photos WHERE goat_id=:id AND photo_version=:version"),
        {"id": goat_id, "version": version},
    ).scalar_one_or_none()
    if photo is None:
        raise HTTPException(404, "Foto kambing tidak ditemukan.")
    return photo
