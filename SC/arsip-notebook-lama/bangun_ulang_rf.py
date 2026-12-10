"""Latih Random Forest dari rekaman kambing berlabel video dan pisahkan uji eksternal."""

import argparse
import platform
import sys
from dataclasses import asdict, dataclass
from itertools import product
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import scipy
import sklearn
from scipy.signal import resample_poly
from sklearn.ensemble import RandomForestClassifier

from latih_rf_dataset_eksternal import (
    BASE_DIR, GRAVITY, LABEL_MAP, ORIGINAL, PUBLIC_DIR, PUBLIC_SHA1, VALID_LABELS,
    digest, evaluate, read_json, window_features, write_json,
)

BACKEND = BASE_DIR.parent / 'Aplikasi' / 'GoatTrack_FastAPI'
sys.path.insert(0, str(BACKEND))
from services.feature_extraction import AXES, EXTENDED_FEATURE_COLUMNS, FEATURE_COLUMNS, extract_features
from services.motion_features import MOTION_COLUMNS, motion_values
from services.signal_quality import SignalPolicy, static_fraction


POLICY = SignalPolicy(acceleration_std_g=.008, gyro_std_dps=.5,
                      minimum_static_fraction=.975, minimum_windows=120)
PROFILES = {
    'statistik': FEATURE_COLUMNS,
    'gerak_imu': MOTION_COLUMNS + FEATURE_COLUMNS[-10:],
    'gerak_acc': [c for c in MOTION_COLUMNS if c.startswith('acc_')] + FEATURE_COLUMNS[-10:-5],
    'gabungan': EXTENDED_FEATURE_COLUMNS,
}


@dataclass(frozen=True)
class Spec:
    profile: str
    max_depth: int | None
    min_leaf: int
    class_balance: float


def labeled_windows(data, *, group, label_map, step_ms):
    """Pisahkan setiap rangkaian label asli sebelum filter dan resampling."""
    labels = data.label.map(label_map).fillna('').to_numpy()
    times = data.timestamp_ms.to_numpy(dtype=float)
    motion = data.loc[:, AXES].to_numpy(dtype=float, copy=True)
    still = labels == 'Tidak Aktif'
    norm = float(np.nanmedian(np.linalg.norm(motion[still, :3], axis=1)))
    if 8.0 <= norm <= 12.0:
        motion[:, :3] /= GRAVITY
    elif not .8 <= norm <= 1.2:
        raise ValueError(f'Skala akselerasi {group} belum diketahui ({norm}).')

    segments = data.segment_ID.to_numpy()
    bad = ~np.isfinite(motion).all(axis=1)
    changes = (
        (segments[1:] != segments[:-1]) | (labels[1:] != labels[:-1])
        | ~np.isclose(np.diff(times), step_ms, rtol=0, atol=.1) | bad[1:] | bad[:-1]
    )
    cuts = np.r_[0, np.flatnonzero(changes) + 1, len(data)]
    hop = int(40 / step_ms)
    tables = []
    for i, (lo, hi) in enumerate(zip(cuts[:-1], cuts[1:])):
        if not labels[lo] or bad[lo] or hi - lo < hop * 135:
            continue
        downsampled = resample_poly(motion[lo:hi], 1, hop, axis=0, padtype='line')[5:-5]
        usable = len(downsampled) // 125
        raw = downsampled[:usable * 125].reshape(usable, 125, 6)
        vectors = np.column_stack([window_features(raw), motion_values(raw)])
        if not np.isfinite(vectors).all():
            raise ValueError(f'Fitur sensor tidak terhingga pada {group} interval {i}.')
        windows = pd.DataFrame(vectors, columns=EXTENDED_FEATURE_COLUMNS)
        windows['label'], windows['group'], windows['segment'] = labels[lo], group, f'{group}/{i}'
        tables.append(windows)
    result = pd.concat(tables, ignore_index=True)
    print(group, len(result), result.label.value_counts().to_dict(), flush=True)
    return result


def kamminga2017():
    frames = []
    for goat, checksum in PUBLIC_SHA1.items():
        csv = PUBLIC_DIR / f'{goat}.csv'
        if digest(csv, 'sha1') != checksum:
            raise ValueError(f'Checksum data {goat} berbeda.')
        data = pd.read_csv(csv, usecols=['animal_ID', 'label', 'segment_ID', 'timestamp_ms', *AXES])
        if not data.animal_ID.eq(goat).all():
            raise ValueError(f'ID kambing salah pada {csv.name}.')
        frames.append(labeled_windows(data, group=goat, label_map=LABEL_MAP, step_ms=5))
    return pd.concat(frames, ignore_index=True)


def fit_model(train, spec, jobs):
    counts = train.groupby(['group', 'label'])['label'].transform('size')
    totals = train.groupby('label')['label'].transform('size')
    weights = (counts.median() / counts).pow(.15) * (totals.median() / totals).pow(spec.class_balance)
    if 'domain_weight' in train:
        weights *= train.domain_weight
    x = train.loc[:, PROFILES[spec.profile]]
    return RandomForestClassifier(
        n_estimators=180, max_depth=spec.max_depth, min_samples_leaf=spec.min_leaf,
        max_features='sqrt', random_state=42, n_jobs=jobs,
    ).fit(x, train.label, sample_weight=weights.clip(.1, 20))


def predictions(model, frame):
    return model.predict(frame[list(model.feature_names_in_)])


def goat_cv(data, spec, jobs):
    collected, train_scores, folds = [], [], {}
    for goat, val in data.groupby('group'):
        train = data.loc[data.group.ne(goat)]
        if set(train.label) != set(VALID_LABELS):
            raise ValueError('Salah satu fold tidak memiliki kelima kelas untuk melatih RF.')
        model = fit_model(train, spec, jobs)
        pred = predictions(model, val)
        collected.extend(zip(val.label, pred))
        # Gunakan hanya label yang memang muncul pada masing-masing kambing.
        result = evaluate(val.label, pred)
        result['macro_f1_labels_present'] = macro_present(val.label, pred)
        folds[goat] = result
        train_scores.append(evaluate(train.label, predictions(model, train)))
    oof = evaluate(*zip(*collected))
    return {'validation': oof, 'by_goat': folds, 'mean_train_macro_f1':
            float(np.mean([m['macro_f1'] for m in train_scores]))}


def macro_present(labels, pred):
    from sklearn.metrics import f1_score
    return float(f1_score(labels, pred, labels=sorted(set(labels)), average='macro', zero_division=0))


def rule_check(data):
    fractions = {
        segment: static_fraction(block, POLICY)
        for segment, block in data.groupby('segment') if len(block) >= POLICY.minimum_windows
    }
    return {
        'eligible_segments': len(fractions),
        'maximum_static_fraction': max(fractions.values(), default=0),
        'held_segments': [s for s, value in fractions.items() if value >= POLICY.minimum_static_fraction],
    }


def run(output, jobs):
    data = kamminga2017()
    data.to_csv(output / 'fitur_kamminga2017.csv.gz', index=False)
    original = joblib.load(ORIGINAL / 'random_forest.joblib')['estimator']
    unrestricted = Spec('statistik', None, 1, .45)
    raw_specs = product(PROFILES, ((8, 8, .45), (12, 4, .45), (14, 8, .65)))
    trials = []
    for profile, settings in raw_specs:
        spec = Spec(profile, *settings)
        result = goat_cv(data, spec, jobs)
        trials.append((spec, result))
        print(spec, 'Macro-F1 validasi', round(result['validation']['macro_f1'], 4), flush=True)

    def validation_score(row):
        m = row[1]['validation']
        return (.65 * m['macro_f1'] + .35 * m['balanced_accuracy'],
                -row[1]['mean_train_macro_f1'] + m['macro_f1'])

    best, summary = max(trials, key=validation_score)
    model = fit_model(data, best, jobs)
    versions = {'python': platform.python_version(), 'numpy': np.__version__,
                'pandas': pd.__version__, 'scipy': scipy.__version__,
                'sklearn': sklearn.__version__, 'joblib': joblib.__version__}
    columns = list(model.feature_names_in_)
    config = POLICY.model_dump()
    artifact = output / 'random_forest.joblib'
    joblib.dump({'estimator': model, 'metadata': {'feature_columns': columns,
                 'versions': versions, 'signal_policy': config, 'selected_by_validation': True}},
                artifact, compress=3)
    write_json(output / 'pilihan_model.json', {
        'schema_version': 'goattrack.selection.5class.v2', 'selected_model': 'random_forest',
        'selection_basis': 'validasi leave-one-goat-out Kamminga 2017, Macro-F1 dan balanced accuracy',
        'frozen_before_test': True, 'test_used_for_selection': False,
        'labels': VALID_LABELS, 'feature_columns': columns, 'versions': versions,
        'signal_policy': config, 'training_csv_sha1': PUBLIC_SHA1,
        'models': {'random_forest': {'file': artifact.name, 'sha256': digest(artifact)}},
    })
    unrestricted_result = goat_cv(data, unrestricted, jobs)
    write_json(output / 'validasi_rebuild.json', {
        'training_windows': len(data), 'label_support': data.label.value_counts().to_dict(),
        'label_order': VALID_LABELS, 'selected': asdict(best), 'selected_scores': summary,
        'unrestricted_scores': unrestricted_result,
        'old_model_public': evaluate(data.label, predictions(original, data)),
        'signal_rule_training': rule_check(data),
        'trials': [{'spec': asdict(s), 'scores': m} for s, m in trials],
    })
    print('Artefak dibekukan. Kandidat:', best, 'dukungan:', len(data), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--jobs', type=int, default=8)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    run(args.output, args.jobs)
