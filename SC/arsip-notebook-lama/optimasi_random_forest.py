"""Optimasi Random Forest dengan audit asal anotasi dan validasi berbasis waktu."""

import argparse
import json
import platform
from dataclasses import asdict, dataclass
from itertools import product
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import scipy
import sklearn
from sklearn.base import clone
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedGroupKFold

from latih_rf_dataset_eksternal import (
    ANNOTATIONS, AXES, BASE_DIR, FEATURE_COLUMNS, ORIGINAL, PREPARATION, VALID_LABELS,
    digest, evaluate, local_features, read_json, window_features, write_json,
)
from rf_motion_features import MOTION_COLUMNS, motion_values


SENSOR = BASE_DIR / 'data/gabungan/GT00022_GT00006/GT_00022_GT_00006_GABUNGAN.csv'
HISTORY = ANNOTATIONS.with_name('riwayat_pemeriksaan.json')
TIME_BLOCK_SECONDS = 1800
TIME_PURGE_SECONDS = 60
INACTIVE = 'Tidak Aktif'
METRICS = ('accuracy', 'macro_f1', 'balanced_accuracy')
PROFILES = {
    'dasar': FEATURE_COLUMNS,
    'gerak': MOTION_COLUMNS,
    'dasar_dan_gerak': FEATURE_COLUMNS + MOTION_COLUMNS,
}


@dataclass(frozen=True)
class Candidate:
    profile: str
    leaf: int
    proposal_weight: float
    class_balance: float


def source_annotations(frame, history):
    original_pattern = np.zeros(len(frame), dtype=bool)
    for segment in history['anotasi_perkiraan_pola.json']['ranges']:
        original_pattern |= frame.window_start_s.between(
            segment['start_s'], segment['end_s'], inclusive='left',
        ).to_numpy()
    specific = {
        *[v['window_id'] for v in history['konfirmasi_dua_kelas.json']['confirmations']],
        *history['konfirmasi_tujuh_window_berkelahi.json']['confirmed_window_ids'],
        *history['konfirmasi_tujuh_window_berlari.json']['confirmed_window_ids'],
    }
    source = pd.Series('lainnya', index=frame.index, name='asal_anotasi')
    source.loc[original_pattern] = 'perkiraan_pola_b01'
    source.loc[frame.asal_usulan] = 'usulan_pola_gabungan'
    source.loc[source.index.isin(specific) & ~frame.asal_usulan] = 'konfirmasi_klip_spesifik'
    return source


def apply_video_review(train, corrections_path):
    """Gunakan hasil audit pada salinan data train dan periksa identitas setiap window."""
    review = read_json(corrections_path)
    video = (BASE_DIR / review['video']).resolve()
    if not video.is_relative_to(BASE_DIR) or video.stat().st_size != review['video_size_bytes']:
        raise ValueError('Sumber video audit tidak cocok.')
    data = train.copy()
    seen = set()
    for item in review['koreksi']:
        ident = item['window_id']
        if ident in seen or ident not in data.index:
            raise ValueError(f'Window audit ganda atau di luar bagian train: {ident}.')
        seen.add(ident)
        row = data.loc[ident]
        if ((row.session_id, row.label, row.window_start_s, row.window_end_s)
                != (review['session_id'], item['label_awal'], item['awal_s'], item['akhir_s'])):
            raise ValueError(f'Sesi, label, atau interval audit tidak cocok: {ident}.')
        label = item['label_audit']
        if label == 'AMBIGU/DROP':
            data = data.drop(ident)
        elif label in VALID_LABELS:
            data.loc[ident, ['label', 'asal_anotasi']] = [label, 'audit_video_spesifik']
        else:
            raise ValueError(f'Label audit tidak dikenal: {label}.')
    return data


def make_temporal_folds(train):
    groups = (train.window_start_s // TIME_BLOCK_SECONDS).astype(int)
    episode = pd.read_csv(ORIGINAL / 'pembagian_window.csv').set_index('window_id')['group_id']
    groups = groups.reindex(train.index)
    splitter = StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=42)
    parts = []
    for ix, jx in splitter.split(train, train.label, groups):
        fit, val = train.iloc[ix], train.iloc[jx]
        assert set(groups.loc[fit.index]).isdisjoint(groups.loc[val.index])
        fit = fit.loc[~episode.loc[fit.index].isin(episode.loc[val.index])]
        fit_blocks = (fit.window_start_s // TIME_BLOCK_SECONDS).astype(int)
        val_blocks = groups.loc[val.index].unique()
        starts = fit.window_start_s
        purge = ((fit_blocks - 1).isin(val_blocks) & (starts % TIME_BLOCK_SECONDS < TIME_PURGE_SECONDS)
                 | (fit_blocks + 1).isin(val_blocks)
                 & (fit.window_end_s - fit_blocks * TIME_BLOCK_SECONDS >= TIME_BLOCK_SECONDS - TIME_PURGE_SECONDS))
        fit = fit.loc[~purge]
        if set(fit.label) != set(VALID_LABELS):
            raise ValueError('Kelas tidak lengkap setelah blok waktu dan episode dipisah.')
        parts.append((fit.index, val.index))
    return parts


def motion_frame(frame):
    sensor = pd.read_csv(SENSOR)
    sample_ids = sensor['sample_index'].to_numpy()
    if not (np.diff(sample_ids) > 0).all():
        raise ValueError('Nomor sampel sumber gabungan tidak terurut.')
    starts = np.searchsorted(sample_ids, frame.first_sample_index)
    offsets = starts[:, None] + np.arange(125)
    if (offsets.max() >= len(sensor) or not np.array_equal(sample_ids[starts], frame.first_sample_index)
            or not np.array_equal(sample_ids[offsets[:, -1]], frame.last_sample_index)):
        raise ValueError('Rentang sampel tidak cocok dengan ekspor Notebook 1.')
    axes = sensor.loc[:, AXES].to_numpy()
    matrices = []
    for start in range(0, len(frame), 256):
        end = start + 256
        values = axes[offsets[start:end]]
        np.testing.assert_allclose(window_features(values), frame.iloc[start:end][FEATURE_COLUMNS],
                                   rtol=1e-9, atol=1e-10)
        matrices.append(motion_values(values))
    motion = np.concatenate(matrices)
    if not np.isfinite(motion).all():
        raise ValueError('Ada fitur gerak yang tidak terhingga.')
    print(f'40 fitur semula cocok pada {len(frame)} window. {len(MOTION_COLUMNS)} fitur gerak siap.', flush=True)
    return pd.DataFrame(motion, index=frame.index, columns=MOTION_COLUMNS)


def fit_candidate(frame, settings, trees, jobs):
    weights = pd.Series(1.0, index=frame.index)
    weights.loc[frame.asal_anotasi.isin(['perkiraan_pola_b01', 'usulan_pola_gabungan'])] = settings.proposal_weight
    effective_count = weights.groupby(frame.label).sum()
    weights *= (effective_count.median() / frame.label.map(effective_count)).pow(settings.class_balance).clip(.1, 10)
    model = RandomForestClassifier(n_estimators=trees, min_samples_leaf=settings.leaf,
                                   random_state=42, n_jobs=jobs)
    return model.fit(frame[PROFILES[settings.profile]], frame.label, sample_weight=weights)


def cross_validate(frame, folds, fit_model):
    predictions = []
    for ix, jx in folds:
        model = fit_model(frame.loc[ix])
        val = frame.loc[jx]
        predictions.append(pd.Series(model.predict(val[list(model.feature_names_in_)]), index=val.index))
    pred = pd.concat(predictions, verify_integrity=True).reindex(frame.index)
    if pred.isna().any():
        raise ValueError('Ada window train yang belum mendapat prediksi validasi.')
    overall = evaluate(frame.label, pred)
    reviewed = ~frame.asal_anotasi.isin(['perkiraan_pola_b01', 'usulan_pola_gabungan'])
    principal = frame.label[reviewed].isin(VALID_LABELS[:3])
    idx = principal.index[principal]
    overall['macro_f1_tiga_kelas_di_luar_usulan_pola'] = f1_score(
        frame.loc[idx, 'label'], pred.loc[idx], labels=VALID_LABELS[:3], average='macro', zero_division=0,
    )
    return overall


def score(metrics):
    return (0.6 * metrics['macro_f1'] + 0.2 * metrics['balanced_accuracy']
            + 0.2 * metrics['macro_f1_tiga_kelas_di_luar_usulan_pola'])


def confidence_interval(holdout, old, new, draws=1000):
    blocks = (holdout.window_start_s // TIME_BLOCK_SECONDS).to_numpy()
    labels = holdout.label.to_numpy()
    indices = [np.flatnonzero(blocks == group) for group in np.unique(blocks)]
    rng = np.random.default_rng(42)
    differences = []
    for _ in range(draws):
        idx = np.concatenate([indices[i] for i in rng.integers(len(indices), size=len(indices))])
        if set(labels[idx]) != set(VALID_LABELS):
            continue
        differences.append([
            (new[idx] == labels[idx]).mean() - (old[idx] == labels[idx]).mean(),
            f1_score(labels[idx], new[idx], labels=VALID_LABELS, average='macro', zero_division=0)
            - f1_score(labels[idx], old[idx], labels=VALID_LABELS, average='macro', zero_division=0),
        ])
    if len(differences) < draws * .9:
        raise ValueError('Sampel bootstrap yang memuat lima kelas terlalu sedikit.')
    return {
        name: limits.tolist() for name, limits in zip(
            ('accuracy', 'macro_f1'), np.quantile(differences, [.025, .975], axis=0).T,
        )
    }


def run(output, jobs, corrections=None):
    local, holdout, original_folds = local_features()
    source = pd.concat([local, holdout], verify_integrity=True)
    history = read_json(HISTORY)['source_records']
    source['asal_anotasi'] = source_annotations(source, history)
    features = source.join(motion_frame(source), validate='one_to_one')
    local, holdout = features.loc[local.index], features.loc[holdout.index]
    if corrections is not None:
        local = apply_video_review(local, corrections)
    episode = [(a.index.intersection(local.index), b.index.intersection(local.index))
               for a, b in original_folds]
    temporal = make_temporal_folds(local)
    path = ORIGINAL / 'random_forest.joblib'
    released_manifest = read_json(ORIGINAL / 'pilihan_model.json')
    expected = released_manifest['models']['random_forest']['sha256']
    if digest(path) != expected:
        raise ValueError('Fingerprint model awal berbeda dari manifest.')
    original = joblib.load(path)['estimator']

    def refit_original(train):
        return clone(original).set_params(n_jobs=jobs).fit(train[FEATURE_COLUMNS], train.label)

    reference = {
        'episode': cross_validate(local, episode, refit_original),
        'blok_waktu': cross_validate(local, temporal, refit_original),
    }
    screen = []
    for profile, (leaf, proposal_weight, class_balance) in product(PROFILES, (
        (2, 1.0, 0.0), (2, 1.0, .5), (5, .25, .5), (5, .10, 1.0),
        (10, .25, .5), (15, 1.0, 1.0),
    )):
        candidate = Candidate(profile, leaf, proposal_weight, class_balance)
        metrics = cross_validate(local, temporal, lambda f: fit_candidate(f, candidate, 96, jobs))
        screen.append((candidate, metrics))
        print(candidate, f'validasi waktu F1 {metrics["macro_f1"]:.4f}', flush=True)

    finalists = sorted(screen, key=lambda row: score(row[1]), reverse=True)[:6]
    validated = []
    for candidate, _ in finalists:
        fit = lambda frame: fit_candidate(frame, candidate, 240, jobs)
        metrics = {'episode': cross_validate(local, episode, fit), 'blok_waktu': cross_validate(local, temporal, fit)}
        validated.append((candidate, metrics))
        print(candidate, f'finalis F1 episode/waktu {metrics["episode"]["macro_f1"]:.4f}'
              f'/{metrics["blok_waktu"]["macro_f1"]:.4f}', flush=True)

    eligible = [(c, m) for c, m in validated
                if all(m[k]['macro_f1'] >= reference[k]['macro_f1'] for k in reference)]
    best, validation = max(eligible or validated, key=lambda row: sum(map(score, row[1].values())))
    model = fit_candidate(local, best, 240, jobs)
    version = {
        'python': platform.python_version(), 'numpy': np.__version__, 'pandas': pd.__version__,
        'scipy': scipy.__version__, 'sklearn': sklearn.__version__, 'joblib': joblib.__version__,
    }
    artifact = output / 'random_forest.joblib'
    joblib.dump({'estimator': model, 'metadata': {
        'selected_by_validation': bool(eligible), 'feature_columns': list(model.feature_names_in_),
        'versions': version,
    }}, artifact, compress=3)
    write_json(output / 'pilihan_kandidat.json', {
        'frozen_before_test': True, 'candidate': asdict(best), 'validation_passed': bool(eligible),
        'sha256': digest(artifact), 'baseline_sha256': expected, 'features': list(model.feature_names_in_),
        'versions': version,
    })

    old = original.predict(holdout[FEATURE_COLUMNS])
    new = model.predict(holdout[list(model.feature_names_in_)])
    tested = {'awal': evaluate(holdout.label, old), 'kandidat': evaluate(holdout.label, new)}
    ci = confidence_interval(holdout, old, new)
    diff = {m: tested['kandidat'][m] - tested['awal'][m] for m in METRICS}
    inactive_diff = tested['kandidat']['recall'][INACTIVE] - tested['awal']['recall'][INACTIVE]
    checks = {
        'macro_f1_validasi_episode_dan_waktu': bool(eligible),
        'akurasi_test_membaik': diff['accuracy'] > 0,
        'macro_f1_test_naik_minimum_1_poin': diff['macro_f1'] >= .01,
        'balanced_accuracy_test_membaik': diff['balanced_accuracy'] > 0,
        'recall_tidak_aktif_test_minimal_sama': inactive_diff >= 0,
        'batas_bawah_bootstrap_macro_f1_positif': ci['macro_f1'][0] > 0,
    }
    report = {
        'label_order': VALID_LABELS, 'validation_baseline': reference,
        'block_seconds': TIME_BLOCK_SECONDS, 'purge_seconds': TIME_PURGE_SECONDS,
        'source_files_sha256': {'sensor': digest(SENSOR), 'riwayat': digest(HISTORY),
                                'usulan': digest(ANNOTATIONS), 'pembagian': digest(ORIGINAL / 'pembagian_window.csv'),
                                'fold': digest(ORIGINAL / 'pembagian_validasi.csv'),
                                'fitur': digest(PREPARATION / 'fitur_window.csv')},
        'koreksi_video_sha256': digest(corrections) if corrections is not None else None,
        'source_annotations': {
            split: pd.crosstab(frame.asal_anotasi, frame.label).to_dict(orient='index')
            for split, frame in [('train', local), ('test', holdout)]
        },
        'screening': [{'candidate': asdict(c), 'validasi_waktu': m} for c, m in screen],
        'finalists': [{'candidate': asdict(c), 'validation': m} for c, m in validated],
        'selected_candidate': asdict(best), 'selected_validation': validation,
        'test_internal': tested, 'test_delta': diff, 'test_recall_tidak_aktif_delta': inactive_diff,
        'test_delta_ci95_bootstrap_blok_waktu': ci,
        'deployment_checks': checks, 'deployment_passed': all(checks.values()),
    }
    write_json(output / 'evaluasi_optimasi_rf.json', report)
    print(json.dumps({'kandidat': asdict(best), 'test_delta': diff, 'cek': checks}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--jobs', type=int, default=6)
    parser.add_argument('--koreksi', type=Path, help='Hasil audit video yang diterapkan pada bagian train.')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    run(args.output, args.jobs, args.koreksi)
