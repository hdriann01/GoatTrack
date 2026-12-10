"""Sesuaikan RF publik dengan potongan GoatTrack yang punya jejak tinjauan video."""

import argparse
from dataclasses import asdict
from itertools import product
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold

from bangun_ulang_rf import PROFILES, Spec, fit_model, macro_present, predictions
from latih_rf_dataset_eksternal import VALID_LABELS, digest, evaluate, local_features, read_json, write_json
from optimasi_random_forest import HISTORY, motion_frame
from uji_rf_rebuild import AUDIT


def local_development():
    train, _, _ = local_features()
    history = read_json(HISTORY)['source_records']['anotasi_usulan_ai.json']['proposals']
    confirmed = {
        item['window_id']: item['label'] for item in history
        if item['label'] in VALID_LABELS[:3]
        and len(item.get('sampled_video_s', [])) >= 3
    }
    archived_label = train.index.to_series().map(confirmed)
    local = train.loc[train.label.eq(archived_label) & ~train.asal_usulan].copy()
    for scene in read_json(AUDIT)['intervals']:
        local = local.loc[~local.window_start_s.between(scene['start_s'] - 60, scene['end_s'] + 60)]
    local = local.loc[~local.index.isin(['W000391', 'W001107'])]
    if set(local.label) != set(VALID_LABELS[:3]):
        raise ValueError('Potongan adaptasi lokal tidak mencakup tiga kelas umum.')
    local['block'] = (local.window_start_s // 1800).astype(int)
    local['group'] = 'B01/' + local.block.astype(str)
    print('Pengembangan lokal', len(local), local.label.value_counts().to_dict(), flush=True)
    return local.join(motion_frame(local), validate='one_to_one')


def metrics(labels, pred, classes):
    from sklearn.metrics import recall_score
    return {
        'accuracy': float((labels == np.asarray(pred)).mean()),
        'macro_f1_present': macro_present(labels, pred),
        'recall': dict(zip(classes, recall_score(labels, pred, labels=classes, average=None,
                                                 zero_division=0).tolist())),
    }


def run(source, output, jobs):
    dev = local_development()
    pub = pd.read_csv(source / 'fitur_kamminga2017.csv.gz')
    manifest = read_json(source / 'pilihan_model.json')
    reference = read_json(source / 'validasi_rebuild.json')
    groups = sorted(pub.group.unique())
    folds = list(StratifiedGroupKFold(n_splits=len(groups), shuffle=True, random_state=42).split(
        dev, dev.label, groups=dev.block,
    ))
    specs = [Spec('gerak_acc', 12, 4, .45), Spec('gerak_acc', 10, 8, .45), Spec('gerak_imu', 12, 5, .45)]
    trials = []
    for spec, amount in product(specs, (0.0, .5, 1.5)):
        public_true, public_pred, local_true, local_pred = [], [], [], []
        for goat, (ix, iy) in zip(groups, folds):
            a, b = dev.iloc[ix], dev.iloc[iy]
            a = a.loc[~a.episode_id.isin(b.episode_id)]
            candidates = np.sort(b.window_start_s.to_numpy())
            times = a.window_start_s.to_numpy()
            neighbors = abs(times[:, None] - candidates).min(axis=1)
            a = a.loc[neighbors > 60]
            ext_train, ext_test = pub.loc[pub.group.ne(goat)], pub.loc[pub.group.eq(goat)]
            # Bobot domain berasal dari label dan kelompok, bukan fitur yang diberi ke model.
            mixed = pd.concat([ext_train.assign(domain_weight=1.), a.assign(domain_weight=amount)], ignore_index=True)
            model = fit_model(mixed.loc[mixed.domain_weight.gt(0)], spec, jobs)
            public_true.extend(ext_test.label)
            public_pred.extend(predictions(model, ext_test))
            local_true.extend(b.label)
            local_pred.extend(predictions(model, b))
        outside = evaluate(public_true, public_pred)
        local = metrics(np.asarray(local_true), local_pred, VALID_LABELS[:3])
        row = {'spec': asdict(spec), 'local_weight': amount, 'public': outside, 'local_dev': local}
        trials.append(row)
        print(spec, amount, 'publik/lokal', round(outside['macro_f1'], 4), round(local['macro_f1_present'], 4), flush=True)

    floor = reference['selected_scores']['validation']['macro_f1'] - .035
    eligible = [row for row in trials if row['public']['macro_f1'] >= floor]
    selected = max(eligible, key=lambda r: .50 * r['public']['macro_f1'] + .50 * r['local_dev']['macro_f1_present'])
    choice = Spec(**selected['spec'])
    combined = pd.concat([pub.assign(domain_weight=1.), dev.assign(domain_weight=selected['local_weight'])], ignore_index=True)
    model = fit_model(combined.loc[combined.domain_weight.gt(0)], choice, jobs)
    output.mkdir(exist_ok=False)
    columns = list(model.feature_names_in_)
    artifact = output / 'random_forest.joblib'
    joblib.dump({'estimator': model, 'metadata': {
        'feature_columns': columns, 'versions': manifest['versions'],
        'signal_policy': manifest['signal_policy'], 'selected_by_validation': True,
    }}, artifact, compress=3)
    manifest.update(feature_columns=columns,
        selection_basis='validasi per kambing publik dan blok waktu GoatTrack dari cuplikan B01 terkait video',
        models={'random_forest': {'file': artifact.name, 'sha256': digest(artifact)}})
    write_json(output / 'pilihan_model.json', manifest)
    write_json(output / 'validasi_adaptasi.json', {
        'training_public_windows': len(pub), 'development_local_windows': len(dev),
        'local_labels': dev.label.value_counts().to_dict(), 'trained_local_windows': len(dev) if selected['local_weight'] else 0,
        'local_source': 'catatan minimal tiga cuplikan B01 dengan label yang cocok dengan label akhir; data pengembangan dengan keterbatasan sinkronisasi',
        'local_history_sha256': digest(HISTORY), 'local_clip_holdout_sha256': digest(AUDIT),
        'trials': trials, 'selected': selected,
    })
    print('Pilihan', selected['spec'], selected['local_weight'], flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--jobs', type=int, default=8)
    args = parser.parse_args()
    run(args.source, args.output, args.jobs)
