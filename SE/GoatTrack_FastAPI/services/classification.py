"""Menghasilkan prediksi aktivitas dari sampel sensor GoatTrack."""

import warnings
from functools import lru_cache

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.exceptions import InconsistentVersionWarning

from model_artifact import read_model_artifact
from services.feature_extraction import EXTENDED_FEATURE_COLUMNS, WINDOW_COLUMNS, extract_features
from services.signal_quality import SignalPolicy, static_windows
from settings import get_settings


@lru_cache(maxsize=1)
def _load_model():
    """Verifikasi dan muat model terpilih sekali per proses backend."""
    model_path, model_version, manifest = read_model_artifact(get_settings())

    with warnings.catch_warnings():
        warnings.simplefilter("error", InconsistentVersionWarning)
        bundle = joblib.load(model_path)

    model = bundle["estimator"]
    metadata = bundle["metadata"]
    feature_columns = manifest["feature_columns"]

    if not isinstance(model, RandomForestClassifier):
        raise ValueError("Aset klasifikasi harus berisi Random Forest.")
    if metadata["selected_by_validation"] is not True:
        raise ValueError("Aset model tidak ditandai sebagai hasil pemilihan validasi.")
    if (
        list(model.feature_names_in_) != feature_columns
        or metadata["feature_columns"] != feature_columns
    ):
        raise ValueError("Nama atau urutan fitur tidak cocok dengan manifest model.")
    if set(model.classes_) != set(manifest["labels"]):
        raise ValueError("Label model tidak cocok dengan manifest.")
    if metadata["versions"] != manifest["versions"]:
        raise ValueError("Versi library pada aset tidak cocok dengan manifest.")

    policy = None
    if manifest["schema_version"].endswith(".v2"):
        if metadata.get("signal_policy") != manifest["signal_policy"]:
            raise ValueError("Aturan pembatasan sinyal berbeda dari artefak model.")
        policy = SignalPolicy.model_validate(manifest["signal_policy"])
    return model, model_version, feature_columns, policy


def load_classification_model() -> tuple[RandomForestClassifier, str, list[str]]:
    model, model_version, feature_columns, _ = _load_model()
    return model, model_version, feature_columns


def classify_sensor_samples(sensor: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Klasifikasikan window yang lolos QC dari sampel CSV yang sudah diperiksa."""
    model, model_version, feature_columns, policy = _load_model()
    expected = EXTENDED_FEATURE_COLUMNS if policy else feature_columns
    windows, report = extract_features(sensor, expected)
    mark_inactive = None
    if policy is not None:
        static = static_windows(windows, policy)
        fraction = float(static.mean()) if len(static) else 0.0
        report["static_window_fraction"] = fraction
        if len(windows) >= policy.minimum_windows and fraction >= policy.minimum_static_fraction:
            if policy.static_label is None:
                count = len(windows)
                report["accepted_windows"] = 0
                report["skipped_windows"] += count
                report["skipped_by_reason"]["sinyal_statis_berkas"] = count
                windows = windows.iloc[:0]
            else:
                mark_inactive = static
                report["static_inactive_windows"] = int(static.sum())
    predictions = windows.loc[:, WINDOW_COLUMNS].copy()

    if windows.empty:
        predictions["predicted_activity"] = pd.Series(dtype="string")
        predictions["confidence_score"] = pd.Series(dtype="float64")
    else:
        probabilities = model.predict_proba(windows.loc[:, feature_columns])
        winning_indices = probabilities.argmax(axis=1)

        # Urutan kolom probabilitas mengikuti classes_ dari model.
        predictions["predicted_activity"] = model.classes_[winning_indices]
        predictions["confidence_score"] = probabilities[
            np.arange(len(winning_indices)), winning_indices
        ]

    if mark_inactive is not None:
        predictions.loc[mark_inactive, "predicted_activity"] = policy.static_label
        # Label berdasarkan aturan sinyal tidak memiliki probabilitas Random Forest.
        predictions.loc[mark_inactive, "confidence_score"] = np.nan

    predictions["model_version"] = model_version
    return predictions, {**report, "model_version": model_version}
