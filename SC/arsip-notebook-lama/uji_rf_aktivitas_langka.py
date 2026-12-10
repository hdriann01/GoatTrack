"""Uji tambahan data publik yang berfokus pada Berlari dan Berkelahi."""

import argparse
from pathlib import Path

import joblib
import pandas as pd
from sklearn.base import clone
from sklearn.ensemble import RandomForestClassifier

from latih_rf_dataset_eksternal import (
    FEATURE_COLUMNS, ORIGINAL, evaluate, local_features, public_features, read_json, write_json,
)
from optimasi_random_forest import HISTORY, cross_validate, make_temporal_folds, source_annotations


RARE = ('Berlari', 'Berkelahi')
CONFIGS = {
    'lokal_bobot_anotasi': (0.0, 0.0),
    'tambah_kelas_langka_publik': (2.0, 0.0),
    'tambah_kelas_langka_dan_kontrol_publik': (2.0, .10),
}


def fit(local, public, rare_weight, control_weight, jobs):
    local_weights = pd.Series(1.0, index=local.index)
    local_weights.loc[local.asal_anotasi.isin(['perkiraan_pola_b01', 'usulan_pola_gabungan'])] = .25
    public_weights = pd.Series(control_weight, index=public.index)
    public_weights.loc[public.label.isin(RARE)] = rare_weight
    included = public_weights > 0
    samples = pd.concat([local, public.loc[included]], ignore_index=True)
    weights = pd.concat([local_weights, public_weights.loc[included]], ignore_index=True)
    by_class = weights.groupby(samples.label).sum()
    weights *= (by_class.median() / samples.label.map(by_class)).pow(.5).clip(.1, 10)
    return RandomForestClassifier(n_estimators=160, min_samples_leaf=5, random_state=42,
                                  n_jobs=jobs).fit(samples[FEATURE_COLUMNS], samples.label,
                                                  sample_weight=weights)


def run(output, jobs):
    train, _, episode = local_features()
    train['asal_anotasi'] = source_annotations(train, read_json(HISTORY)['source_records'])
    episode = [(a.index, b.index) for a, b in episode]
    temporal = make_temporal_folds(train)
    public, _ = public_features()
    old = joblib.load(ORIGINAL / 'random_forest.joblib')['estimator']
    def baseline(frame):
        return clone(old).set_params(n_jobs=jobs).fit(frame[FEATURE_COLUMNS], frame.label)

    results = {'awal': {
        'episode': cross_validate(train, episode, baseline),
        'blok_waktu': cross_validate(train, temporal, baseline),
        'publik_leave_one_goat_out': evaluate(public.label, old.predict(public[FEATURE_COLUMNS])),
    }}
    for name, weights in CONFIGS.items():
        def train_with_public(frame):
            return fit(frame, public, *weights, jobs)

        oof = []
        for goat, val in public.groupby('goat_id'):
            model = fit(train, public.loc[public.goat_id.ne(goat)], *weights, jobs)
            oof.append(pd.Series(model.predict(val[FEATURE_COLUMNS]), index=val.index))
        prediction = pd.concat(oof, verify_integrity=True).reindex(public.index)
        results[name] = {
            'episode': cross_validate(train, episode, train_with_public),
            'blok_waktu': cross_validate(train, temporal, train_with_public),
            'publik_leave_one_goat_out': evaluate(public.label, prediction),
        }
        print(f'{name}: ' + ', '.join(f'{group}={m["macro_f1"]:.4f}'
                                      for group, m in results[name].items()), flush=True)
    write_json(output, {'public_rare_counts': public.loc[public.label.isin(RARE)].label.value_counts().to_dict(),
                        'source_weights': CONFIGS, 'validation': results})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--jobs', type=int, default=4)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    run(args.output, args.jobs)
