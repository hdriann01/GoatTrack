"""Persiapan data publik GoatTrack dan potongan lokal yang sudah diaudit."""

import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import resample_poly

from rf_motion_features import MOTION_COLUMNS, motion_values


ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config/sumber_data.json"
PREPARATION = ROOT / "hasil/preparasi"
AXES = ["ax", "ay", "az", "gx", "gy", "gz"]
LABELS = ["Makan/Merumput", "Berjalan", "Tidak Aktif", "Berlari", "Berkelahi"]
LABEL_MAP = {
    "grazing": LABELS[0], "walking": LABELS[1], "lying": LABELS[2],
    "standing": LABELS[2], "running": LABELS[3], "fighting": LABELS[4],
}
LABEL_MAP_TEST = {**LABEL_MAP, "eating": LABELS[0], "stationary": LABELS[2]}
WINDOW_SAMPLES = 125
SAMPLE_PERIOD_MS = 40
GRAVITY = 9.80665
CHANNELS = [*AXES, "acc_magnitude_g", "gyro_magnitude_dps"]
STATS = ("mean", "std", "min", "max", "rms")
FEATURE_COLUMNS = [f"{channel}_{stat}" for channel in CHANNELS for stat in STATS]
EXTENDED_COLUMNS = [*FEATURE_COLUMNS, *MOTION_COLUMNS]


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, content):
    path.write_text(json.dumps(content, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                    encoding="utf-8")


def digest(path, algorithm="sha256"):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def verify_file(path, expected, algorithm="sha256"):
    if not path.is_file():
        raise FileNotFoundError(f"Berkas sumber belum tersedia: {path}")
    if digest(path, algorithm) != expected:
        raise ValueError(f"Checksum {algorithm} tidak cocok: {path.name}")


def features(raw_windows):
    """Hitung statistik IMU dan fitur gerak dengan urutan pelatihan 21 November."""
    magnitudes = [np.linalg.norm(raw_windows[:, :, sl], axis=2, keepdims=True)
                  for sl in (slice(0, 3), slice(3, 6))]
    values = np.concatenate([raw_windows, *magnitudes], axis=2)
    statistics = np.stack([
        values.mean(axis=1), values.std(axis=1), values.min(axis=1),
        values.max(axis=1), np.sqrt(np.square(values).mean(axis=1)),
    ], axis=2)
    result = np.column_stack([statistics.reshape(len(values), -1), motion_values(raw_windows)])
    if not np.isfinite(result).all():
        raise ValueError("Hasil ekstraksi fitur berisi nilai yang tidak terhingga.")
    return pd.DataFrame(result, columns=EXTENDED_COLUMNS)


def labeled_windows(data, group, label_map, step_ms):
    """Pisahkan rangkaian sebelum resampling agar label tidak bercampur."""
    labels = data.label.map(label_map).fillna("").to_numpy()
    times = data.timestamp_ms.to_numpy(dtype=float)
    motion = data.loc[:, AXES].to_numpy(dtype=float, copy=True)
    still = labels == "Tidak Aktif"
    norm = float(np.nanmedian(np.linalg.norm(motion[still, :3], axis=1)))
    if 8.0 <= norm <= 12.0:
        motion[:, :3] /= GRAVITY
    elif not 0.8 <= norm <= 1.2:
        raise ValueError(f"Skala akselerometer {group} belum diketahui ({norm:.4f}).")

    segments = data.segment_ID.to_numpy()
    bad = ~np.isfinite(motion).all(axis=1)
    changes = ((segments[1:] != segments[:-1]) | (labels[1:] != labels[:-1])
               | ~np.isclose(np.diff(times), step_ms, rtol=0, atol=0.1)
               | bad[1:] | bad[:-1])
    cuts = np.r_[0, np.flatnonzero(changes) + 1, len(data)]
    hop = SAMPLE_PERIOD_MS // step_ms
    windows = []
    for index, (start, end) in enumerate(zip(cuts[:-1], cuts[1:])):
        if not labels[start] or bad[start] or end - start < hop * (WINDOW_SAMPLES + 10):
            continue
        samples = resample_poly(motion[start:end], 1, hop, axis=0, padtype="line")[5:-5]
        count = len(samples) // WINDOW_SAMPLES
        table = features(samples[:count * WINDOW_SAMPLES].reshape(count, WINDOW_SAMPLES, 6))
        table["label"] = labels[start]
        table["group"] = group
        table["segment"] = f"{group}/{index}"
        windows.append(table)
    if not windows:
        raise ValueError(f"Tidak ada window valid untuk {group}.")
    return pd.concat(windows, ignore_index=True)


def prepare_public(split):
    config = read_json(CONFIG)[split]
    directory = ROOT / "data/eksternal" / config["folder"]
    tables = []
    required = ["animal_ID", "label", "segment_ID", "timestamp_ms", *AXES]
    for filename, (goat, checksum) in config["berkas"].items():
        path = directory / filename
        verify_file(path, checksum, "sha1")
        if split == "uji":
            raw = pd.read_csv(path, usecols=required, low_memory=False,
                              dtype={name: "string" for name in required[:3]})
            for name in ("timestamp_ms", *AXES):
                raw[name] = pd.to_numeric(raw[name], errors="coerce")
            raw["label"] = raw["label"].str.strip().str.lower()
        else:
            raw = pd.read_csv(path, usecols=required)
        if not raw["animal_ID"].eq(goat).all():
            raise ValueError(f"ID kambing dalam {filename} tidak sesuai dengan konfigurasi.")
        group = goat if split == "latih" else f"2018/{goat}"
        label_map = LABEL_MAP if split == "latih" else LABEL_MAP_TEST
        windows = labeled_windows(raw, group, label_map, config["interval_ms"])
        del raw
        print(f"{group}: {len(windows):,} window valid", flush=True)
        tables.append(windows)
    result = pd.concat(tables, ignore_index=True)
    if len(result) != config["window_acuan"] or set(result.label) != set(LABELS):
        raise ValueError(f"Data {split} menghasilkan {len(result)} window atau kelas yang berbeda dari acuan.")
    result["window_id"] = [f"{split}-{i:05d}" for i in range(1, len(result) + 1)]
    return result


def save_preparation(train):
    PREPARATION.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="kamminga2017_", dir=PREPARATION))
    path = directory / "fitur_kamminga2017.csv.gz"
    train.to_csv(path, index=False)
    write_json(directory / "metadata_preparasi.json",
               {"window": len(train), "sumber_latih": read_json(CONFIG)["latih"],
                "feature_columns": EXTENDED_COLUMNS, "sha256_fitur": digest(path)})
    write_json(PREPARATION / "terakhir.json", {"folder": directory.name})
    return directory


def load_preparation(directory=None):
    if directory is None:
        latest = PREPARATION / "terakhir.json"
        if not latest.exists():
            raise FileNotFoundError("Jalankan Notebook 01 terlebih dahulu hingga selesai.")
        directory = PREPARATION / read_json(latest)["folder"]
    directory = Path(directory)
    metadata = read_json(directory / "metadata_preparasi.json")
    if metadata["sumber_latih"] != read_json(CONFIG)["latih"] or metadata["feature_columns"] != EXTENDED_COLUMNS:
        raise ValueError("Konfigurasi berubah. Jalankan ulang Notebook 01.")
    path = directory / "fitur_kamminga2017.csv.gz"
    verify_file(path, metadata["sha256_fitur"])
    table = pd.read_csv(path, float_precision="round_trip")
    if len(table) != metadata["window"] or not table.window_id.is_unique:
        raise ValueError("Ekspor data latih tidak sesuai dengan metadata.")
    return table, directory.name


def local_video_windows():
    """Hitung ulang fitur B01 dari audit video dan konfirmasi manual tim."""
    path = ROOT / "data/pembanding/imu_b01_diaudit.csv"
    config = read_json(CONFIG)
    verify_file(path, config["sha256_imu_b01"])
    raw = pd.read_csv(path, float_precision="round_trip")
    grouped = raw.groupby("window_id", sort=False)
    if (len(grouped) != config["window_imu_b01"]
            or not grouped.size().eq(WINDOW_SAMPLES).all()
            or set(raw.label) != set(LABELS)):
        raise ValueError("Jumlah potongan atau sampel B01 tidak tepat.")
    motion = [group.loc[:, AXES].to_numpy() for _, group in grouped]
    result = features(np.stack(motion))
    metadata = grouped[["label", "group", "window_start_s", "asal_label"]].first().reset_index()
    return pd.concat([result, metadata], axis=1)
