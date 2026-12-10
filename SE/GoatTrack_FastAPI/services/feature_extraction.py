"""Membentuk window sensor dan menghitung fitur GoatTrack."""

from collections import Counter

import numpy as np
import pandas as pd

from services.motion_features import MOTION_COLUMNS, motion_values
from services.sensor_csv import LONG_GAP_MS, SENSOR_COLUMNS

WINDOW_MS = 5_000
EXPECTED_SAMPLES = 125
SAMPLE_PERIOD_MS = 40

AXES = list(SENSOR_COLUMNS[2:])
CHANNELS = [*AXES, "acc_magnitude_g", "gyro_magnitude_dps"]
STATS = ("mean", "std", "min", "max", "rms")
FEATURE_COLUMNS = [f"{channel}_{stat}" for channel in CHANNELS for stat in STATS]
EXTENDED_FEATURE_COLUMNS = [*FEATURE_COLUMNS, *MOTION_COLUMNS]

WINDOW_COLUMNS = [
    "window_start_ms",
    "window_end_ms",
    "first_sample_index",
    "last_sample_index",
    "n_samples",
]


def feature_values(window: pd.DataFrame) -> dict[str, float]:
    """Gunakan rumus dan urutan yang sama dengan fungsi pelatihan."""
    values = window[AXES].astype(float).copy()

    with np.errstate(over="ignore", invalid="ignore"):
        values["acc_magnitude_g"] = np.linalg.norm(values[AXES[:3]], axis=1)
        values["gyro_magnitude_dps"] = np.linalg.norm(values[AXES[3:]], axis=1)

        result = {}
        for channel in CHANNELS:
            x = values[channel].to_numpy()
            result.update({
                f"{channel}_mean": float(x.mean()),
                f"{channel}_std": float(x.std(ddof=0)),
                f"{channel}_min": float(x.min()),
                f"{channel}_max": float(x.max()),
                f"{channel}_rms": float(np.sqrt(np.mean(x * x))),
            })

    return result


def _quality_reason(
    times: np.ndarray, indexes: np.ndarray, start_ms: int, end_ms: int
) -> str | None:
    if len(times) != EXPECTED_SAMPLES:
        return "jumlah_sampel_tidak_sesuai"
    if (np.diff(indexes) != 1).any():
        return "nomor_sampel_terputus"
    if np.diff(times).max() > LONG_GAP_MS:
        return "gap_melebihi_batas"
    if int(times[0]) - start_ms > 41 or end_ms - int(times[-1]) > 81:
        return "cakupan_waktu_kurang"
    return None


def extract_features(
    data: pd.DataFrame, expected_feature_columns: list[str]
) -> tuple[pd.DataFrame, dict]:
    """Bentuk window dari satu CSV yang sudah diperiksa pada tahap 8."""
    if expected_feature_columns not in (FEATURE_COLUMNS, EXTENDED_FEATURE_COLUMNS):
        raise ValueError("Nama atau urutan fitur berbeda dari metadata model.")
    if data.empty:
        raise ValueError("Tidak ada sampel untuk membentuk window.")

    times = data["timestamp_ms"].to_numpy(dtype=np.int64)
    indexes = data["sample_index"].to_numpy(dtype=np.int64)
    file_start_ms = int(times[0])
    file_end_ms = int(times[-1]) + SAMPLE_PERIOD_MS

    # Kelompokkan sampel menurut grid 5 detik yang dimulai dari boot.
    buckets = times // WINDOW_MS
    cuts = np.flatnonzero(buckets[1:] != buckets[:-1]) + 1

    records = []
    include_motion = expected_feature_columns == EXTENDED_FEATURE_COLUMNS
    motion_input = []
    skipped = Counter()

    empty_count = int(buckets[-1]) - int(buckets[0]) - len(cuts)
    if empty_count:
        skipped["window_tanpa_sampel"] = empty_count

    lo = 0
    for hi in [*cuts.tolist(), len(data)]:
        start_ms = int(buckets[lo]) * WINDOW_MS
        end_ms = start_ms + WINDOW_MS

        if start_ms < file_start_ms or end_ms > file_end_ms:
            reason = "window_terpotong_batas_berkas"
        else:
            reason = _quality_reason(
                times[lo:hi], indexes[lo:hi], start_ms, end_ms
            )

        if reason is None:
            window = data.iloc[lo:hi]
            features = feature_values(window)
            if all(np.isfinite(value) for value in features.values()):
                if include_motion:
                    motion_input.append(window[AXES].to_numpy(dtype=float))
                records.append({
                    "window_start_ms": start_ms,
                    "window_end_ms": end_ms,
                    "first_sample_index": int(indexes[lo]),
                    "last_sample_index": int(indexes[hi - 1]),
                    "n_samples": hi - lo,
                    **features,
                })
            else:
                reason = "fitur_tidak_berhingga"

        if reason is not None:
            skipped[reason] += 1

        lo = hi

    result = pd.DataFrame.from_records(
        records, columns=WINDOW_COLUMNS + FEATURE_COLUMNS
    )
    if include_motion:
        extra = motion_values(np.stack(motion_input)) if motion_input else np.empty((0, len(MOTION_COLUMNS)))
        finite = np.isfinite(extra).all(axis=1)
        skipped["fitur_gerak_tidak_berhingga"] += int((~finite).sum())
        result = pd.concat([result, pd.DataFrame(extra, columns=MOTION_COLUMNS)], axis=1)
        result = result.loc[finite].reset_index(drop=True)
    report = {
        "accepted_windows": len(result),
        "skipped_windows": sum(skipped.values()),
        "skipped_by_reason": {reason: count for reason, count in skipped.items() if count},
    }
    return result, report
