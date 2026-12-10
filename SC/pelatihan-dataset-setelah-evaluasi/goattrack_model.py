"""Validasi per kambing, pelatihan Random Forest, dan evaluasi model beku."""

from dataclasses import asdict, dataclass, replace
from itertools import product
import platform
import tempfile
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import scipy
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.exceptions import InconsistentVersionWarning
from sklearn.metrics import accuracy_score, average_precision_score, confusion_matrix
from sklearn.metrics import f1_score, precision_recall_fscore_support

from goattrack_dataset import (
    CONFIG, EXTENDED_COLUMNS, FEATURE_COLUMNS, LABELS, ROOT, digest, read_json,
    verify_file, write_json,
)
from rf_motion_features import MOTION_COLUMNS


PROFILES = {
    "statistik": FEATURE_COLUMNS,
    "gerak_imu": MOTION_COLUMNS + FEATURE_COLUMNS[-10:],
    "gerak_acc": [c for c in MOTION_COLUMNS if c.startswith("acc_")] + FEATURE_COLUMNS[-10:-5],
    "gabungan": EXTENDED_COLUMNS,
}
SIGNAL_POLICY = {
    "acceleration_std_g": 0.008, "gyro_std_dps": 0.5, "minimum_static_fraction": 0.975,
    "minimum_windows": 120, "static_label": "Tidak Aktif",
}
METRIC_NAMES = ["accuracy", "balanced_accuracy", "macro_precision", "macro_recall",
                "macro_f1", "classification_mAP"]


@dataclass(frozen=True)
class Spec:
    profile: str
    max_depth: int | None
    min_leaf: int
    class_balance: float


def fit_model(train, spec, jobs):
    counts = train.groupby(["group", "label"])["label"].transform("size")
    totals = train.groupby("label")["label"].transform("size")
    weights = (counts.median() / counts).pow(0.15) * (totals.median() / totals).pow(spec.class_balance)
    x = train.loc[:, PROFILES[spec.profile]]
    return RandomForestClassifier(
        n_estimators=180, max_depth=spec.max_depth, min_samples_leaf=spec.min_leaf,
        max_features="sqrt", random_state=42, n_jobs=jobs,
    ).fit(x, train.label, sample_weight=weights.clip(0.1, 20))


def predict(model, data):
    fields = list(model.feature_names_in_)
    probabilities = pd.DataFrame(model.predict_proba(data[fields]), columns=model.classes_)
    metadata = [c for c in ("window_start_s", "asal_label") if c in data.columns]
    result = data[["window_id", "group", "label", *metadata]].reset_index(drop=True).copy()
    result["prediksi"] = probabilities.idxmax(axis=1)
    for label in LABELS:
        result[f"skor_{label}"] = probabilities[label]
    return result


def metrics(predictions):
    labels = [label for label in LABELS if predictions.label.eq(label).any()]
    precision, recall, f1, support = precision_recall_fscore_support(
        predictions.label, predictions.prediksi, labels=labels, zero_division=0)
    # AP memerlukan contoh positif dan negatif untuk menilai urutan skor.
    ap = [average_precision_score(predictions.label.eq(label), predictions[f"skor_{label}"])
          for label in labels] if len(labels) > 1 else [np.nan]
    classes = pd.DataFrame(
        {"kelas": labels, "jumlah": support, "precision": precision,
         "recall": recall, "f1": f1, "AP": ap}
    )
    total = {
        "window": len(predictions), "jumlah_kelas_acuan": len(labels),
        "accuracy": float(accuracy_score(predictions.label, predictions.prediksi)),
        "balanced_accuracy": float(recall.mean()), "macro_precision": float(precision.mean()),
        "macro_recall": float(recall.mean()), "macro_f1": float(f1.mean()),
        "classification_mAP": float(np.mean(ap)),
    }
    return total, classes


def goat_cv(data, spec, jobs):
    validation, train_f1, per_goat = [], [], []
    for goat, held_out in data.groupby("group"):
        train = data.loc[data.group.ne(goat)]
        if set(train.label) != set(LABELS):
            raise ValueError(f"Fold untuk {goat} kehilangan kelas pada data latih.")
        model = fit_model(train, spec, jobs)
        val = predict(model, held_out)
        validation.append(val)
        per_goat.append({"kambing_uji": goat, **metrics(val)[0]})
        train_f1.append(f1_score(train.label, predict(model, train).prediksi,
                                labels=LABELS, average="macro", zero_division=0))
    predictions = pd.concat(validation, ignore_index=True)
    if len(predictions) != len(data) or not predictions.window_id.is_unique:
        raise ValueError("Setiap window latih harus divalidasi tepat satu kali.")
    total, _ = metrics(predictions)
    return {**total, "mean_train_macro_f1": float(np.mean(train_f1))}, per_goat, predictions


def validate_candidates(train, jobs=4):
    settings = ((8, 8, 0.45), (12, 4, 0.45), (14, 8, 0.65))
    candidates = []
    for profile, parameters in product(PROFILES, settings):
        spec = Spec(profile, *parameters)
        summary, per_goat, predictions = goat_cv(train, spec, jobs)
        score = 0.65 * summary["macro_f1"] + 0.35 * summary["balanced_accuracy"]
        candidates.append((spec, summary, score, per_goat, predictions))
        print(f"{profile:11} kedalaman={spec.max_depth:2} daun={spec.min_leaf} "
              f"Macro-F1={summary['macro_f1']:.2%}", flush=True)
    best = max(candidates, key=lambda row: (row[2], row[1]["macro_f1"] - row[1]["mean_train_macro_f1"]))
    table = pd.DataFrame([{
        **asdict(spec), "fitur": len(PROFILES[spec.profile]), **summary, "skor_pemilihan": score,
        "terpilih": spec == best[0],
    } for spec, summary, score, _, _ in candidates]).sort_values("skor_pemilihan", ascending=False)
    return best[0], table, pd.DataFrame(best[3]), best[4]


def regularization_control(train, selected, jobs=4):
    unrestricted = replace(selected, max_depth=None, min_leaf=1)
    rows = []
    for name, spec in [("Tanpa batas kedalaman", unrestricted), ("Konfigurasi terpilih", selected)]:
        result, _, _ = goat_cv(train, spec, jobs)
        rows.append({"konfigurasi": name, "fitur": len(PROFILES[spec.profile]), **result,
                     "selisih_f1_latih_validasi": result["mean_train_macro_f1"] - result["macro_f1"]})
    return pd.DataFrame(rows).set_index("konfigurasi")


def freeze_model(train, spec, preparation_name, jobs=4):
    output_root = ROOT / "hasil/pelatihan"
    output_root.mkdir(parents=True, exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="random_forest_", dir=output_root))
    model = fit_model(train, spec, jobs)
    versions = {"python": platform.python_version(), "numpy": np.__version__,
                "pandas": pd.__version__, "scipy": scipy.__version__,
                "sklearn": sklearn.__version__, "joblib": joblib.__version__}
    model_path = output / "random_forest.joblib"
    columns = list(model.feature_names_in_)
    joblib.dump({"estimator": model, "metadata": {"feature_columns": columns,
                "versions": versions, "signal_policy": SIGNAL_POLICY,
                "selected_by_validation": True}}, model_path, compress=3)
    write_json(output / "pilihan_model.json", {
        "schema_version": "goattrack.selection.5class.v2", "selected_model": "random_forest",
        "selection_basis": "validasi leave-one-goat-out Kamminga 2017, Macro-F1 dan balanced accuracy",
        "frozen_before_test": True, "test_used_for_selection": False, "labels": LABELS,
        "feature_columns": columns, "versions": versions, "signal_policy": SIGNAL_POLICY,
        "training_csv_sha1": {goat: sha for goat, sha in read_json(CONFIG)["latih"]["berkas"].values()},
        "preparation_folder": preparation_name, "selected_configuration": asdict(spec),
        "models": {"random_forest": {"file": model_path.name, "sha256": digest(model_path)}},
    })
    return output


def load_checked_model(path, checksum):
    verify_file(path, checksum)
    with warnings.catch_warnings():
        warnings.simplefilter("error", InconsistentVersionWarning)
        model = joblib.load(path)["estimator"]
    if not isinstance(model, RandomForestClassifier) or set(model.classes_) != set(LABELS):
        raise ValueError(f"Model Random Forest lima kelas diharapkan pada {path.name}.")
    return model


def load_frozen(output):
    manifest = read_json(output / "pilihan_model.json")
    if manifest["frozen_before_test"] is not True or manifest["test_used_for_selection"] is not False:
        raise ValueError("Pemilihan harus dibekukan sebelum uji.")
    artifact = manifest["models"]["random_forest"]
    model = load_checked_model(output / artifact["file"], artifact["sha256"])
    if list(model.feature_names_in_) != manifest["feature_columns"]:
        raise ValueError("Urutan fitur model berbeda dari manifest.")
    return model


def load_previous():
    return load_checked_model(ROOT / "data/pembanding/random_forest_lama.joblib",
                              read_json(CONFIG)["sha256_model_lama"])


def evaluate_models(frame, models, output, tag):
    summary, by_class, by_group, matrices, predictions = [], [], [], {}, []
    for name, model in models.items():
        pred = predict(model, frame)
        total, classes = metrics(pred)
        summary.append({"model": name, **total})
        by_class.append(classes.assign(model=name))
        for group, rows in pred.groupby("group"):
            by_group.append({"model": name, "kelompok": group, **metrics(rows)[0]})
        matrix = pd.DataFrame(confusion_matrix(pred.label, pred.prediksi, labels=LABELS),
                              index=LABELS, columns=LABELS)
        matrix.to_csv(output / f"confusion_matrix_{tag}_{name}.csv", index_label="label_acuan")
        matrices[name] = matrix
        predictions.append(pred.assign(model=name))
    total = pd.DataFrame(summary).set_index("model")
    classes = pd.concat(by_class, ignore_index=True)
    total.to_csv(output / f"metrik_{tag}.csv")
    classes.to_csv(output / f"metrik_per_kelas_{tag}.csv", index=False)
    pd.DataFrame(by_group).to_csv(output / f"metrik_per_kelompok_{tag}.csv", index=False)
    pd.concat(predictions, ignore_index=True).to_csv(output / f"prediksi_{tag}.csv", index=False)
    return total, classes, matrices
