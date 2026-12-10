"""Memeriksa aset Random Forest yang dipilih untuk backend GoatTrack."""

import hashlib
import json
from typing import get_args

from feature_schemas import Activity
from services.feature_extraction import EXTENDED_FEATURE_COLUMNS, FEATURE_COLUMNS
from services.signal_quality import SignalPolicy
from settings import BASE_DIR, Settings


def read_model_artifact(settings: Settings):
    """Kembalikan lokasi model, versi model, dan metadata yang sudah diperiksa."""
    assets_dir = (BASE_DIR / settings.model_assets_dir).resolve()
    manifest_path = assets_dir / "pilihan_model.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    schema = manifest.get("schema_version")
    if schema not in ("goattrack.selection.5class.v1", "goattrack.selection.5class.v2"):
        raise ValueError("Versi format pilihan_model.json tidak sesuai.")
    if manifest.get("selected_model") != "random_forest":
        raise ValueError("Model terpilih harus Random Forest.")
    if (
        manifest.get("frozen_before_test") is not True
        or manifest.get("test_used_for_selection") is not False
    ):
        raise ValueError("Metadata pemilihan model tidak sesuai.")

    artifact = manifest["models"]["random_forest"]
    if artifact["file"] != "random_forest.joblib":
        raise ValueError("Nama berkas model tidak sesuai.")

    model_path = assets_dir / artifact["file"]
    with model_path.open("rb") as file:
        checksum = hashlib.file_digest(file, "sha256").hexdigest()
    if checksum != artifact["sha256"]:
        raise ValueError("SHA-256 model tidak cocok dengan pilihan_model.json.")

    features = manifest["feature_columns"]
    labels = manifest["labels"]
    if schema.endswith(".v1"):
        if features != FEATURE_COLUMNS:
            raise ValueError("Metadata versi 1 harus mengikuti urutan 40 fitur asli.")
    else:
        if (not features or len(features) != len(set(features))
                or not set(features).issubset(EXTENDED_FEATURE_COLUMNS)):
            raise ValueError("Metadata versi 2 memuat fitur yang tidak dikenal atau ganda.")
        SignalPolicy.model_validate(manifest["signal_policy"])
    if len(labels) != 5 or set(labels) != set(get_args(Activity)):
        raise ValueError("Metadata harus memuat lima label aktivitas GoatTrack.")

    model_version = f"rf-{checksum[:32]}"
    return model_path, model_version, manifest
