"""Pembacaan dan validasi struktur CSV collar versi 1."""

import csv
import math
import re
from pathlib import Path
from typing import BinaryIO

import pandas as pd

SENSOR_COLUMNS = ("sample_index", "timestamp_ms", "ax", "ay", "az", "gx", "gy", "gz")
MAX_CSV_BYTES = 16 * 1024 * 1024
MAX_INT64 = (1 << 63) - 1
LONG_GAP_MS = 80

SENSOR_NUMBER = re.compile(
    r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
)


class SensorCsvError(ValueError):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        line: int | None = None,
        column: str | None = None,
    ):
        self.code = code
        self.line = line
        self.column = column
        location = ""
        if line is not None:
            location = f"Baris {line}"
            if column is not None:
                location += f", kolom {column}"
            location += ". "
        super().__init__(location + message)


def _read_fields(raw: bytes, line: int) -> list[str]:
    encoding = "utf-8-sig" if line == 1 else "utf-8"
    try:
        row = raw.decode(encoding)
    except UnicodeDecodeError:
        raise SensorCsvError("invalid_encoding", "CSV harus UTF-8.", line=line) from None
    try:
        return next(csv.reader([row], strict=True), [])
    except csv.Error:
        raise SensorCsvError("invalid_csv", "Susunan CSV tidak valid.", line=line) from None


def _read_integer(value: str, minimum: int, line: int, column: str) -> int:
    if value:
        value = value.lstrip("0") or "0"
    if not value.isascii() or not value.isdecimal() or len(value) > 19:
        raise SensorCsvError(
            "invalid_integer", "Perlu bilangan bulat dalam rentang int64.",
            line=line, column=column,
        )
    number = int(value)
    if not minimum <= number <= MAX_INT64:
        raise SensorCsvError(
            "invalid_integer", f"Nilai harus antara {minimum} dan {MAX_INT64}.",
            line=line, column=column,
        )
    return number


def _read_sensor_number(value: str, line: int, column: str) -> float:
    if SENSOR_NUMBER.fullmatch(value):
        number = float(value)
        if math.isfinite(number):
            return number
    raise SensorCsvError(
        "invalid_sensor_value", "Perlu angka berhingga dengan titik desimal.",
        line=line, column=column,
    )


def parse_sensor_csv(stream: BinaryIO) -> tuple[pd.DataFrame, dict]:
    """Baca aliran biner dari awal dan kembalikan sampel serta ringkasan."""
    rows = []
    size = 0
    line = 0
    missing_samples = 0
    long_gaps = 0
    max_interval_ms = None

    while raw := stream.readline(MAX_CSV_BYTES - size + 1):
        line += 1
        size += len(raw)
        if size > MAX_CSV_BYTES:
            raise SensorCsvError("file_too_large", "CSV melebihi 16 MiB.", line=line)

        fields = _read_fields(raw, line)
        if line == 1:
            if tuple(fields) != SENSOR_COLUMNS:
                raise SensorCsvError(
                    "invalid_header",
                    f"Header harus: {','.join(SENSOR_COLUMNS)}.",
                    line=line,
                )
            continue

        if len(fields) != len(SENSOR_COLUMNS):
            raise SensorCsvError("invalid_column_count", "Perlu delapan kolom.", line=line)

        index = _read_integer(fields[0], 1, line, "sample_index")
        timestamp = _read_integer(fields[1], 0, line, "timestamp_ms")
        values = tuple(
            _read_sensor_number(value, line, column)
            for column, value in zip(SENSOR_COLUMNS[2:], fields[2:], strict=True)
        )

        if rows:
            previous_index, previous_time = rows[-1][:2]
            if index <= previous_index:
                raise SensorCsvError(
                    "invalid_sample_order", "Nomor sampel harus meningkat.",
                    line=line, column="sample_index",
                )
            interval = timestamp - previous_time
            if interval <= 0:
                raise SensorCsvError(
                    "invalid_timestamp_order", "Timestamp harus meningkat.",
                    line=line, column="timestamp_ms",
                )

            missing_samples += index - previous_index - 1
            long_gaps += int(interval > LONG_GAP_MS)
            max_interval_ms = max(max_interval_ms or 0, interval)

        rows.append((index, timestamp, *values))

    if not rows:
        raise SensorCsvError("empty_data", "CSV belum memiliki baris sampel.")

    first_index, start_ms = rows[0][:2]
    last_index, end_ms = rows[-1][:2]
    span_ms = end_ms - start_ms
    summary = {
        "file_size_bytes": size,
        "sample_count": len(rows),
        "first_sample_index": first_index,
        "last_sample_index": last_index,
        "sensor_start_ms": start_ms,
        "sensor_end_ms": end_ms,
        "sample_span_ms": span_ms,
        "actual_hz": (len(rows) - 1) * 1000 / span_ms if span_ms else None,
        "missing_sample_numbers": missing_samples,
        "intervals_above_80_ms": long_gaps,
        "max_interval_ms": max_interval_ms,
    }
    return pd.DataFrame.from_records(rows, columns=SENSOR_COLUMNS), summary


def read_sensor_csv(path: str | Path) -> tuple[pd.DataFrame, dict]:
    """Buka berkas lokal yang sudah selesai ditulis."""
    with Path(path).open("rb") as stream:
        return parse_sensor_csv(stream)