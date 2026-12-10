"""QC dan sinkronisasi diadaptasi dari paket GoatTrack sebelumnya; data asli tidak diubah."""
from pathlib import Path
import csv
import hashlib
import re
import json
import numpy as np
import pandas as pd

AXES = ["ax", "ay", "az", "gx", "gy", "gz"]
REQUIRED = ["sample_index", "timestamp_ms", *AXES]
VALID_LABELS = ["Makan/Merumput", "Berjalan", "Tidak Aktif", "Berlari", "Berkelahi"]
EXCLUDED_LABEL = "AMBIGU/DROP"
FEATURE_CHANNELS = AXES + ["acc_magnitude_g", "gyro_magnitude_dps"]
FEATURE_COLUMNS = [f"{channel}_{stat}" for channel in FEATURE_CHANNELS for stat in ["mean", "std", "min", "max", "rms"]]

def fnv1a_file(path):
    value = 2166136261
    with Path(path).open("rb") as stream:
        while chunk := stream.read(65536):
            for byte in chunk:
                value = ((value ^ byte) * 16777619) & 0xFFFFFFFF
    return f"{value:08X}"


def load_sensor_csv(path, target_hz=25.0, long_gap_ms=80.0):
    """Gagal dengan penjelasan jika struktur rusak. Tidak menghapus baris diam-diam."""
    path = Path(path)
    if target_hz <= 0 or long_gap_ms <= 0:
        raise ValueError("Target Hz dan batas pemeriksaan gap harus positif.")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        header = next(reader, None)
        if not header or len(header) != len(set(header)):
            raise ValueError("Header kosong atau mempunyai nama kolom ganda.")
        bad_width = [i for i, row in enumerate(reader, 2) if len(row) != len(header)]
    if bad_width:
        raise ValueError(f"Jumlah kolom salah/baris kosong pada baris CSV: {bad_width[:10]}")
    raw = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    # Mendukung ejaan dari salah satu kode awal, tanpa mengubah file asli.
    if "timestamps_ms" in raw and "timestamp_ms" not in raw:
        raw = raw.rename(columns={"timestamps_ms": "timestamp_ms"})
    missing = sorted(set(REQUIRED) - set(raw))
    if missing:
        raise ValueError(f"Kolom wajib belum ada: {missing}")
    if len(raw) < 2:
        raise ValueError("Perlu sedikitnya dua sampel untuk memeriksa interval.")
    data = raw.copy()
    for name in ["sample_index", "timestamp_ms"]:
        valid = raw[name].str.fullmatch(r"\d+")
        if not valid.all():
            raise ValueError(f"{name} harus bilangan bulat tidak negatif, tanpa isian kosong.")
        try:
            data[name] = raw[name].astype("int64")
        except (ValueError, OverflowError) as exc:
            raise ValueError(f"Nilai {name} di luar rentang int64.") from exc
    if (data["sample_index"] < 1).any():
        raise ValueError("sample_index harus mulai dari bilangan positif.")
    for name in AXES:
        data[name] = pd.to_numeric(raw[name], errors="coerce")
    if not np.isfinite(data[AXES].to_numpy(dtype=float)).all():
        raise ValueError("Enam sumbu mengandung isian kosong, nonangka, NaN, atau infinity.")
    index_diff = np.diff(data["sample_index"].to_numpy())
    dt = np.diff(data["timestamp_ms"].to_numpy())
    if (index_diff <= 0).any():
        raise ValueError("Nomor sampel ganda/menurun. Pisahkan rekaman boot/sesi berbeda.")
    if (dt <= 0).any():
        raise ValueError("Timestamp ganda/menurun. Jangan mengurutkan ulang untuk menutup masalah ini.")
    calendar_available = "recorded_at" in data
    if calendar_available:
        if not raw["recorded_at"].str.fullmatch(
            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}\+08:00"
        ).all():
            raise ValueError("recorded_at harus ISO 8601 WITA, misalnya 2026-11-01T15:00:00.040+08:00.")
        parsed = pd.to_datetime(raw["recorded_at"], utc=True, errors="coerce")
        if parsed.isna().any():
            raise ValueError("Ada tanggal kalender recorded_at yang tidak sah.")
        # Tetapkan satuan eksplisit; resolusi datetime dapat berbeda antarversi pandas.
        calendar_ms = parsed.dt.as_unit("ms").astype("int64").to_numpy()
        if (np.diff(calendar_ms) <= 0).any():
            raise ValueError("Waktu kalender ganda atau mundur.")
        relative_error = (calendar_ms - calendar_ms[0]) - (
            data["timestamp_ms"].to_numpy() - data["timestamp_ms"].iloc[0]
        )
        if np.abs(relative_error).max() > 2:
            raise ValueError("Perubahan waktu kalender tidak sejalan dengan timestamp_ms (>2 ms). Periksa jam/firmware.")
        # Toleransi ini memeriksa konsistensi antarkolom, bukan akurasi NTP terhadap dunia nyata.
    data["sensor_time_s"] = data["timestamp_ms"] / 1000.0
    data["elapsed_s"] = data["sensor_time_s"] - data["sensor_time_s"].iloc[0]
    data["acc_magnitude_g"] = np.linalg.norm(data[["ax", "ay", "az"]], axis=1)
    data["gyro_magnitude_dps"] = np.linalg.norm(data[["gx", "gy", "gz"]], axis=1)
    span_s = float(data["elapsed_s"].iloc[-1])
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    qc = {
        "source_file": path.name, "source_sha256": digest,
        "bytes": path.stat().st_size, "rows": len(data), "structure_ok": True,
        "target_hz": target_hz, "actual_hz": (len(data) - 1) / span_s,
        "first_sample_ms": int(data["timestamp_ms"].iloc[0]),
        "last_sample_ms": int(data["timestamp_ms"].iloc[-1]),
        "sample_span_s": span_s,
        "interval_min_ms": int(dt.min()), "interval_median_ms": float(np.median(dt)),
        "interval_max_ms": int(dt.max()),
        "missing_sample_numbers": int(np.maximum(index_diff - 1, 0).sum()),
        "long_gap_threshold_ms": long_gap_ms,
        "intervals_above_threshold": int((dt > long_gap_ms).sum()),
        "calendar_column_available": calendar_available,
        "extra_columns": sorted(set(raw) - set(REQUIRED) - {"recorded_at"}),
        "note": "Hz rata-rata dan gap CSV tidak membuktikan jumlah slot terlewat pada firmware.",
    }
    gaps = pd.DataFrame({
        "sample_index": data["sample_index"].iloc[1:].to_numpy(),
        "elapsed_s": data["elapsed_s"].iloc[1:].to_numpy(), "interval_ms": dt,
    })
    gaps = gaps.loc[gaps["interval_ms"] > long_gap_ms].reset_index(drop=True)
    return data, qc, gaps


def time_seconds(value):
    """Detik numerik atau waktu video mm:ss.sss / hh:mm:ss.sss."""
    text = str(value).strip()
    if ":" not in text:
        result = float(text)
    else:
        parts = text.split(":")
        if len(parts) not in (2, 3):
            raise ValueError(f"Format waktu video tidak sah: {text}")
        nums = [float(p) for p in parts]
        if any(not np.isfinite(x) or x < 0 for x in nums) or any(x >= 60 for x in nums[1:]):
            raise ValueError(f"Format waktu video tidak sah: {text}")
        result = sum(x * 60**i for i, x in enumerate(reversed(nums)))
    if not np.isfinite(result) or result < 0:
        raise ValueError("Waktu video harus tidak negatif dan terbatas.")
    return result


def fit_sync(markers):
    """sensor_time_s = a * video_time_s + b. Baris check tidak ikut fitting."""
    required = {"marker_id", "sensor_timestamp_ms", "video_time_s", "role"}
    if not required.issubset(markers.columns):
        raise ValueError(f"Kolom penanda harus meliputi {sorted(required)}")
    table = markers.copy()
    if table.empty:
        raise ValueError("Belum ada pasangan penanda video-sensor.")
    if not table["role"].isin(["anchor", "check"]).all():
        raise ValueError("role harus anchor atau check.")
    if table["marker_id"].astype(str).str.strip().eq("").any() or table["marker_id"].duplicated().any():
        raise ValueError("marker_id harus terisi dan unik.")
    table["video_time_s"] = table["video_time_s"].map(time_seconds)
    table["sensor_time_s"] = pd.to_numeric(table["sensor_timestamp_ms"], errors="raise") / 1000.0
    if not np.isfinite(table["sensor_time_s"]).all() or (table["sensor_time_s"] < 0).any():
        raise ValueError("Waktu penanda sensor tidak sah.")
    order = table.sort_values("video_time_s")
    if order["video_time_s"].duplicated().any() or (np.diff(order["sensor_time_s"]) <= 0).any():
        raise ValueError("Penanda video dan sensor harus satu-ke-satu serta urut waktunya.")
    anchors = table.loc[table["role"] == "anchor"]
    if len(anchors) < 2 or anchors["video_time_s"].nunique() < 2:
        raise ValueError("Perlu minimal dua anchor terpisah. Gunakan penanda dekat awal dan akhir sesi.")
    x = anchors["video_time_s"].to_numpy(float)
    y = anchors["sensor_time_s"].to_numpy(float)
    a = float(np.dot(x-x.mean(), y-y.mean()) / np.dot(x-x.mean(), x-x.mean()))
    b = float(y.mean() - a*x.mean())
    if a <= 0:
        raise ValueError("Pemetaan waktu tidak masuk akal; periksa pasangan penanda.")
    table["predicted_sensor_s"] = a * table["video_time_s"] + b
    table["residual_video_s"] = (table["sensor_time_s"] - table["predicted_sensor_s"]) / a
    check = table.loc[table["role"] == "check", "residual_video_s"]
    result = {
        "a": a, "b_sensor_seconds": b,
        "drift_over_anchor_span_s": float((a-1) * np.ptp(x)),
        "anchor_video_min_s": float(x.min()), "anchor_video_max_s": float(x.max()),
        "independent_checks": len(check),
        "max_independent_residual_s": float(check.abs().max()) if len(check) else None,
        "note": "Residual fitting bukan bukti akurasi sinkronisasi. Periksa penanda independen dan ketelitian anotasi.",
    }
    return result, table


def safe_session_name(name):
    result = re.sub(r"[^A-Za-z0-9_-]", "_", str(name)).strip("_")
    if not result:
        raise ValueError("Session ID harus terisi.")
    return result
