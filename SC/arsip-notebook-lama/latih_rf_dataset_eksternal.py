"""Bandingkan Random Forest memakai data GoatTrack dan data publik Kamminga."""

import argparse
import hashlib
import json
import platform
import shutil
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import scipy
import sklearn
from scipy.signal import resample_poly
from sklearn.base import clone
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, recall_score

from goattrack_core import AXES, FEATURE_COLUMNS, VALID_LABELS
from goattrack_dataset import feature_values


BASE_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = BASE_DIR / 'data/eksternal/Kamminga2017'
PREPARATION = BASE_DIR / 'hasil/preparasi/dataset_LAPANGAN-GABUNGAN_20261111T202843_185161Z_c0eacc'
ORIGINAL = BASE_DIR / 'hasil/pelatihan/20261112T062507_372768Z_ecbd4d'
ANNOTATIONS = BASE_DIR / 'template/rekaman/LAPANGAN-GABUNGAN/usulan_anotasi_pola.json'
PUBLIC_DOI = 'https://doi.org/10.17026/dans-zp6-fmna'
PUBLIC_SHA1 = {
    'G1': 'f93ce1381e1dea7bca723ea03f98b048f87ef985',
    'G2': 'be7cefa1e1047809db5431bb868a3d80e87bbe18',
    'G3': '31dd7a3f1f60e8aaf934b04d01e2969259358338',
    'G4': '3731fcdf3a4e2b112e3af52d296de55333063dae',
}
LABEL_MAP = {
    'grazing': 'Makan/Merumput', 'walking': 'Berjalan',
    'lying': 'Tidak Aktif', 'standing': 'Tidak Aktif',
    'running': 'Berlari', 'fighting': 'Berkelahi',
}
GRAVITY = 9.80665
SAMPLES_PER_WINDOW = 125
CANDIDATES = {
    # (bobot sumber publik, bobot awal label usulan, minimum sampel di daun)
    'lokal': (0.0, 1.0, 2),
    'publik': (1.0, 1.0, 2),
    'gabungan': (0.5, 1.0, 2),
    'gabungan_bobot_anotasi': (0.5, 0.15, 2),
    'gabungan_prioritas_publik': (0.8, 0.15, 2),
    'publik_10_persen': (0.10, 1.0, 2),
    'publik_25_persen': (0.25, 1.0, 2),
    'publik_10_persen_daun_8': (0.10, 1.0, 8),
    'publik_25_persen_daun_8': (0.25, 1.0, 8),
}


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def digest(path, algorithm='sha256'):
    with path.open('rb') as source:
        return hashlib.file_digest(source, algorithm).hexdigest()


def window_features(raw_windows):
    magnitude = [np.linalg.norm(raw_windows[:, :, sl], axis=2, keepdims=True)
                 for sl in (slice(0, 3), slice(3, 6))]
    values = np.concatenate([raw_windows, *magnitude], axis=2)
    stats = np.stack([
        values.mean(axis=1), values.std(axis=1), values.min(axis=1), values.max(axis=1),
        np.sqrt(np.square(values).mean(axis=1)),
    ], axis=2)
    return stats.reshape(len(values), len(FEATURE_COLUMNS))


def public_features():
    tables = []
    stationary = {}
    for goat, expected_hash in PUBLIC_SHA1.items():
        path = PUBLIC_DIR / f'{goat}.csv'
        if digest(path, 'sha1') != expected_hash:
            raise ValueError(f'Checksum data publik {goat} tidak cocok.')
        data = pd.read_csv(path, usecols=['animal_ID', 'label', 'segment_ID', 'timestamp_ms', *AXES])
        if not data['animal_ID'].eq(goat).all():
            raise ValueError(f'Identitas kambing publik pada {path.name} tidak sesuai.')

        segments = data['segment_ID'].to_numpy()
        timestamp = data['timestamp_ms'].to_numpy()
        activity = data['label'].str.strip().str.lower().to_numpy()
        axes = data.loc[:, AXES].to_numpy(dtype=np.float64, copy=True)
        still = np.isin(activity, ['standing', 'lying'])
        stationary[goat] = float(np.nanmedian(np.linalg.norm(axes[still, :3], axis=1)))
        if not 8 <= stationary[goat] <= 12:
            raise ValueError(f'Skala akselerometer publik {goat} tidak sesuai satuan m/s².')
        axes[:, :3] /= GRAVITY

        # Resampling hanya dalam potongan berlabel tunggal dengan interval asli 5 ms.
        invalid = ~np.isfinite(axes).all(axis=1)
        cuts = np.flatnonzero((segments[1:] != segments[:-1]) | (activity[1:] != activity[:-1])
                              | (np.diff(timestamp) != 5) | invalid[1:] | invalid[:-1]) + 1
        boundaries = np.r_[0, cuts, len(axes)]
        goat_tables = []
        for start, stop in zip(boundaries[:-1], boundaries[1:]):
            label = LABEL_MAP.get(activity[start])
            if not label or stop - start < 8 * (SAMPLES_PER_WINDOW + 10) or invalid[start]:
                continue
            samples = resample_poly(axes[start:stop], up=1, down=8, axis=0, padtype='line')
            # Lewati 0,2 detik pada kedua tepi untuk menghindari efek filter resampling.
            samples = samples[5:-5]
            count = len(samples) // SAMPLES_PER_WINDOW
            windows = samples[:count * SAMPLES_PER_WINDOW].reshape(count, SAMPLES_PER_WINDOW, len(AXES))
            features = window_features(windows)
            reference = feature_values(pd.DataFrame(windows[0], columns=AXES))
            np.testing.assert_allclose(features[0], [reference[col] for col in FEATURE_COLUMNS],
                                       rtol=1e-12, atol=1e-12)
            result = pd.DataFrame(features, columns=FEATURE_COLUMNS)
            result['label'] = label
            result['goat_id'] = goat
            result['segment_id'] = segments[start]
            goat_tables.append(result)
        goat_features = pd.concat(goat_tables, ignore_index=True)
        print(f'Publik {goat}: {len(goat_features)} window | {goat_features.label.value_counts().to_dict()}', flush=True)
        tables.append(goat_features)
    return pd.concat(tables, ignore_index=True), stationary


def local_features():
    features = pd.read_csv(PREPARATION / 'fitur_window.csv').set_index('window_id')
    splits = pd.read_csv(ORIGINAL / 'pembagian_window.csv').set_index('window_id')
    if (not features.index.is_unique or not splits.index.is_unique
            or set(splits.index) != set(features.index)
            or not features.label.eq(splits.label.reindex(features.index)).all()):
        raise ValueError('Data dan pembagian GoatTrack tidak cocok.')
    proposed = set(read_json(ANNOTATIONS)['proposed_window_ids'])
    features['asal_usulan'] = features.index.isin(proposed)
    local = features.loc[splits.index[splits.split.eq('train')]]
    holdout = features.loc[splits.index[splits.split.eq('test')]]
    if not set(splits.loc[local.index, 'group_id']).isdisjoint(splits.loc[holdout.index, 'group_id']):
        raise ValueError('Kelompok lokal bocor dari train ke test.')
    folds = pd.read_csv(ORIGINAL / 'pembagian_validasi.csv')
    fold_parts = []
    for _, fold in folds.groupby('fold'):
        train = local.loc[fold.loc[fold.split.eq('train'), 'window_id']]
        val = local.loc[fold.loc[fold.split.eq('validation'), 'window_id']]
        if not set(splits.loc[train.index, 'group_id']).isdisjoint(splits.loc[val.index, 'group_id']):
            raise ValueError('ID kelompok lokal bocor ke fold validasi.')
        fold_parts.append((train, val))
    if set(pd.concat([v for _, v in fold_parts]).index) != set(local.index):
        raise ValueError('Cakupan validasi lokal tidak sesuai.')
    return local, holdout, fold_parts


def fit(local, public, params, jobs):
    public_fraction, proposal_weight, leaf_size = params
    frames, sample_weights = [], []
    for frame, mass in [(local, 1 - public_fraction), (public, public_fraction)]:
        if mass == 0:
            continue
        weights = np.ones(len(frame), dtype=float)
        if 'asal_usulan' in frame:
            weights[frame['asal_usulan'].to_numpy()] = proposal_weight
        # Seimbangkan bobot kelas dalam masing-masing sumber.
        sums = pd.Series(weights, index=frame.index).groupby(frame.label).sum()
        weights /= frame.label.map(sums).to_numpy()
        sample_weights.append(weights * (mass / weights.sum()))
        frames.append(frame)
    data = pd.concat(frames, ignore_index=True)
    weights = np.concatenate(sample_weights) * len(data)
    return RandomForestClassifier(n_estimators=200, min_samples_leaf=leaf_size, random_state=42,
                                  n_jobs=jobs).fit(data.loc[:, FEATURE_COLUMNS], data.label,
                                                  sample_weight=weights)


def evaluate(labels, predictions):
    recalls = recall_score(labels, predictions, labels=VALID_LABELS, average=None, zero_division=0)
    return {
        'windows': len(labels),
        'accuracy': accuracy_score(labels, predictions),
        'macro_f1': f1_score(labels, predictions, labels=VALID_LABELS, average='macro', zero_division=0),
        'balanced_accuracy': float(recalls.mean()),
        'recall': dict(zip(VALID_LABELS, recalls.tolist())),
        'confusion_matrix': confusion_matrix(labels, predictions, labels=VALID_LABELS).tolist(),
    }


def train_and_compare(output, jobs):
    public, stationary_medians = public_features()
    local, local_test, folds = local_features()
    base_manifest = read_json(ORIGINAL / 'pilihan_model.json')
    base_path = ORIGINAL / 'random_forest.joblib'
    if digest(base_path) != base_manifest['models']['random_forest']['sha256']:
        raise ValueError('SHA-256 Random Forest awal tidak sesuai.')
    original_model = joblib.load(base_path)['estimator']
    results = {}

    for name, params in CANDIDATES.items():
        local_oof = []
        for train, val in folds:
            if name == 'lokal':
                model = clone(original_model).set_params(n_jobs=jobs).fit(train.loc[:, FEATURE_COLUMNS], train.label)
            else:
                model = fit(train, public, params, jobs)
            local_oof.extend(zip(val.label, model.predict(val.loc[:, FEATURE_COLUMNS])))
        public_oof = []
        for goat, val in public.groupby('goat_id'):
            train = public.loc[public.goat_id.ne(goat)]
            model = original_model if name == 'lokal' else fit(local, train, params, jobs)
            public_oof.extend(zip(val.label, model.predict(val.loc[:, FEATURE_COLUMNS])))
        results[name] = {'validasi_lokal': evaluate(*zip(*local_oof)),
                         'validasi_publik_per_kambing': evaluate(*zip(*public_oof))}
        print(f'{name}: F1 lokal {results[name]["validasi_lokal"]["macro_f1"]:.4f} | '
              f'F1 publik {results[name]["validasi_publik_per_kambing"]["macro_f1"]:.4f}', flush=True)

    # Pilih sebelum melihat test. Lindungi performa lokal, lalu nilai kedua domain setara.
    base_local = results['lokal']['validasi_lokal']['macro_f1']
    eligible = [name for name in results if results[name]['validasi_lokal']['macro_f1'] >= base_local]
    best = max(eligible, key=lambda name: sum(result['macro_f1'] for result in results[name].values()))
    versions = {'python': platform.python_version(), 'numpy': np.__version__, 'pandas': pd.__version__,
                'scipy': scipy.__version__, 'sklearn': sklearn.__version__, 'joblib': joblib.__version__}
    model_path = output / 'random_forest.joblib'
    if best == 'lokal':
        model = original_model
        versions = base_manifest['versions']
        shutil.copyfile(base_path, model_path)
    else:
        model = fit(local, public, CANDIDATES[best], jobs)
        joblib.dump({'estimator': model, 'metadata': {
            'selected_by_validation': True, 'feature_columns': FEATURE_COLUMNS, 'versions': versions,
        }}, model_path, compress=3)
    artifact_hash = digest(model_path)
    write_json(output / 'pilihan_model.json', {
        'schema_version': 'goattrack.selection.5class.v1', 'selected_model': 'random_forest',
        'selection_basis': 'validasi episode lokal dan validasi leave-one-goat-out publik',
        'frozen_before_test': True, 'test_used_for_selection': False,
        'labels': VALID_LABELS, 'feature_columns': FEATURE_COLUMNS, 'versions': versions,
        'models': {'random_forest': {'file': model_path.name, 'sha256': artifact_hash}},
        'experiment': best, 'experiment_report': 'evaluasi_rf_eksternal.json',
    })
    comparison = {name: evaluate(local_test.label, estimator.predict(local_test.loc[:, FEATURE_COLUMNS]))
                  for name, estimator in [('awal', original_model), ('kandidat_terpilih', model)]}
    write_json(output / 'evaluasi_rf_eksternal.json', {
        'dataset_publik': {'doi': PUBLIC_DOI, 'license': 'CC0', 'sha1': PUBLIC_SHA1,
                          'label_map': LABEL_MAP, 'median_acc_stationary_ms2': stationary_medians,
                          'jumlah_window': len(public),
                          'dukungan_label': public.groupby(['goat_id', 'label']).size().unstack(fill_value=0).to_dict()},
        'dataset_lokal': {'asal_usulan_train': int(local.asal_usulan.sum()),
                          'asal_usulan_test': int(local_test.asal_usulan.sum()),
                          'jumlah_train': len(local), 'jumlah_test': len(local_test)},
        'parameter': CANDIDATES, 'urutan_label': VALID_LABELS, 'hasil_validasi': results,
        'kandidat_terpilih': best, 'test_internal_lokal': comparison,
        'sha256_artefak': artifact_hash,
        'aturan_deployment': 'Kandidat campuran harus setidaknya menyamai Macro-F1 dan balanced accuracy awal pada test internal lokal.',
        'lolos_deployment': best != 'lokal' and all(
            comparison['kandidat_terpilih'][metric] >= comparison['awal'][metric]
            for metric in ('macro_f1', 'balanced_accuracy')
        ),
    })
    print(json.dumps({'terpilih': best, 'test': comparison, 'artefak': artifact_hash}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--jobs', type=int, default=4)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    train_and_compare(args.output, args.jobs)
