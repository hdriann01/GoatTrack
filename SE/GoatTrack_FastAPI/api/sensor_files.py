"""Endpoint penerimaan CSV collar."""
import asyncio
import json
import logging

from time import monotonic
from typing import Annotated

from schemas import SensorFileStatus, SensorUploadReceipt

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response
from pydantic import ValidationError
from python_multipart.multipart import parse_options_header
from sqlalchemy import Connection, text
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.requests import ClientDisconnect

from database import get_connection
from device_auth import get_authenticated_device
from services.sensor_csv import MAX_CSV_BYTES
from services.sensor_storage import UploadMetadata, store_sensor_csv

router = APIRouter(tags=["Unggahan collar"])
logger = logging.getLogger("uvicorn.error")

MAX_METADATA_BYTES = 16 * 1024
MAX_BODY_BYTES = MAX_CSV_BYTES + MAX_METADATA_BYTES + 64 * 1024
BODY_IDLE_TIMEOUT_SECONDS = 20


class UploadBodyTimeout(MultiPartException):
    """Hentikan pembacaan unggahan jika tidak ada potongan baru."""


async def limited_stream(request: Request, device_id: str):
    size = 0
    started = last_chunk = monotonic()
    content_length = request.headers.get("content-length", "")
    expected = content_length if content_length.isascii() and content_length.isdecimal() else "unknown"
    stream = request.stream()
    while True:
        try:
            async with asyncio.timeout(BODY_IDLE_TIMEOUT_SECONDS):
                chunk = await anext(stream)
        except StopAsyncIteration:
            break
        except TimeoutError:
            now = monotonic()
            logger.warning(
                "sensor_upload_idle device=%s body_bytes=%d expected_bytes=%s idle_s=%.2f elapsed_s=%.2f",
                device_id, size, expected, now - last_chunk, now - started,
            )
            raise UploadBodyTimeout("Pengiriman berhenti sebelum isi unggahan lengkap.") from None
        if chunk:
            last_chunk = monotonic()
        size += len(chunk)
        if size > MAX_BODY_BYTES:
            raise HTTPException(413, "Ukuran permintaan unggahan melebihi batas.")
        yield chunk


class SensorMultipartParser(MultiPartParser):
    complete = False

    def on_part_begin(self) -> None:
        super().on_part_begin()
        self.part_bytes = 0

    def on_part_data(self, data: bytes, start: int, end: int) -> None:
        self.part_bytes += end - start
        is_file = self._current_part.file is not None
        limit = MAX_CSV_BYTES if is_file else MAX_METADATA_BYTES
        if self.part_bytes > limit:
            name = "CSV" if is_file else "Metadata"
            raise HTTPException(413, f"{name} melebihi batas ukuran.")
        super().on_part_data(data, start, end)

    def on_part_end(self) -> None:
        if self._current_part.file is None:
            try:
                self._current_part.data.decode("utf-8")
            except UnicodeDecodeError:
                raise HTTPException(422, "Metadata harus UTF-8.") from None
        super().on_part_end()

    def on_end(self) -> None:
        self.complete = True


@router.post(
    "/sensor-files",
    status_code=202,
    response_model=SensorUploadReceipt,
    responses={
        200: {"model": SensorUploadReceipt, "description": "Unggahan ulang identik"},
        401: {"description": "Kredensial perangkat salah atau tidak ada"},
        403: {"description": "Perangkat tidak diizinkan"},
        408: {"description": "Tidak ada data unggahan dalam batas waktu"},
        409: {"description": "Identitas berkas berbenturan"},
        413: {"description": "Ukuran unggahan melebihi batas"},
        422: {"description": "Format, metadata, atau SHA-256 tidak valid"},
        503: {"description": "Database atau penyimpanan tidak tersedia"},
    },
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["file", "metadata"],
                        "properties": {
                            "file": {"type": "string", "format": "binary"},
                            "metadata": {
                                "type": "string",
                                "description": "Teks JSON UTF-8, goattrack.sensor-upload.v1.",
                            },
                        },
                    },
                },
            },
        },
    },
)
async def upload_sensor_file(
    request: Request,
    response: Response,
    device_id: Annotated[str, Depends(get_authenticated_device)],
    db: Annotated[Connection, Depends(get_connection)],
):
    media_type, params = parse_options_header(request.headers.get("content-type", ""))
    charset = params.get(b"charset", b"utf-8").lower()
    if media_type != b"multipart/form-data" or charset not in (b"utf-8", b"utf8"):
        raise HTTPException(
            422, "Gunakan multipart/form-data dengan metadata UTF-8."
        )

    try:
        parser = SensorMultipartParser(
            request.headers,
            limited_stream(request, device_id),
            max_files=1,
            max_fields=1,
            max_part_size=MAX_METADATA_BYTES,
        )
        form = await parser.parse()
        try:
            file = form.get("file")
            raw_metadata = form.get("metadata")
            if (
                not parser.complete
                or not isinstance(file, UploadFile)
                or not isinstance(raw_metadata, str)
            ):
                raise HTTPException(422, "Diperlukan satu bagian file dan satu teks metadata.")

            try:
                metadata = UploadMetadata.model_validate_json(raw_metadata)
            except ValidationError:
                raise HTTPException(422, "Metadata tidak sesuai kontrak unggahan.") from None

            result = await run_in_threadpool(
                store_sensor_csv, db, device_id, metadata, file.file, file.filename
            )
        finally:
            await form.close()
    except UploadBodyTimeout as error:
        raise HTTPException(408, error.message) from None
    except ClientDisconnect:
        logger.warning("sensor_upload_disconnected device=%s", device_id)
        raise HTTPException(408, "Koneksi unggahan terputus sebelum berkas lengkap.") from None
    except MultiPartException:
        raise HTTPException(
            422, "Isi multipart tidak valid."
        ) from None
    except OSError:
        raise HTTPException(503, "Penyimpanan berkas sensor belum tersedia.") from None

    if result["duplicate"]:
        response.status_code = 200
    return result

@router.get(
    "/sensor-files/{sensor_file_id}",
    response_model=SensorFileStatus,
    responses={
        401: {"description": "Kredensial perangkat salah atau tidak ada"},
        403: {"description": "Perangkat tidak aktif"},
        404: {"description": "Berkas tidak ditemukan untuk perangkat ini"},
        503: {"description": "Database tidak tersedia"},
    },
)
def get_sensor_file_status(
    sensor_file_id: Annotated[int, Path(ge=1, le=18_446_744_073_709_551_615)],
    device_id: Annotated[str, Depends(get_authenticated_device)],
    db: Annotated[Connection, Depends(get_connection)],
):  
    row = db.execute(
        text("""
            SELECT id AS sensor_file_id, device_id, boot_id, file_sequence,
                   file_sha256, session_id, processing_status,
                   received_at, recording_start_at, recording_end_at,
                   processing_started_at, processing_model_version AS model_version,
                   processing_reason_code AS reason_code,
                   processing_reason_detail AS reason_detail, processing_report
            FROM sensor_files
            WHERE id = :id AND device_id = :device_id
        """),
        {"id": sensor_file_id, "device_id": device_id},
    ).mappings().one_or_none()

    if row is None:
        raise HTTPException(404, "Berkas sensor tidak ditemukan.")

    result = dict(row)
    raw_report = result.pop("processing_report")
    report = json.loads(raw_report) if raw_report else {}
    result["accepted_windows"] = report.get("accepted_windows")
    result["skipped_windows"] = report.get("skipped_windows")
    return result
