"""Uji model beku pada dataset tambahan, cuplikan lapangan dan CSV meja."""

import argparse
import os
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sqlalchemy import text

from bangun_ulang_rf import (
    AXES, BACKEND, BASE_DIR, EXTENDED_FEATURE_COLUMNS, FEATURE_COLUMNS, POLICY,
    extract_features, labeled_windows, macro_present, motion_values, predictions, rule_check,
    static_fraction,
)
from latih_rf_dataset_eksternal import ANNOTATIONS, LABEL_MAP, ORIGINAL, PREPARATION, digest, read_json, write_json
from optimasi_random_forest import SENSOR
from services.sensor_csv import parse_sensor_csv


FILES2018 = {
    'fG1': '947505f38126f26d80d5928f758acdf631797ffc',
    'fG2': '3fd2b81c68d6980f9d466d4d508bdea7b4766510',
    'fG3': 'd72c40d27d25291b2b36702de1b55ab8cdb6f92d',
    'fG4': '4739d788a68b2a56ba4c266a5a0168cd8f5a69aa',
    'fG5': '8ebae1f2e4d905515667bd616fd391d6e179875d',
}
MAP2018 = {**LABEL_MAP, 'stationary': 'Tidak Aktif', 'eating': 'Makan/Merumput'}
AUDIT = ANNOTATIONS.with_name('uji_video_rf_rebuild.json')


def kamminga2018():
    all_windows = []
    for goat, expected in FILES2018.items():
        file = BASE_DIR / f'data/eksternal/Kamminga2018/{goat[1:]}-posD.csv'
        if not file.exists():
            continue
        if digest(file, 'sha1') != expected:
            raise ValueError(f'Checksum luar berbeda: {file.name}.')
        raw = pd.read_csv(file, usecols=['animal_ID', 'label', 'segment_ID', 'timestamp_ms', *AXES],
                          dtype={'animal_ID': 'string', 'label': 'string', 'segment_ID': 'string'},
                          low_memory=False)
        for name in ('timestamp_ms', *AXES):
            raw[name] = pd.to_numeric(raw[name], errors='coerce')
        if not raw['animal_ID'].eq(goat).all():
            raise ValueError(f'Identitas kambing berbeda: {file.name}.')
        raw['label'] = raw['label'].astype('string').str.strip().str.lower()
        frame = labeled_windows(raw, group=f'2018/{goat}', label_map=MAP2018, step_ms=10)
        all_windows.append(frame)
    if not all_windows:
        raise ValueError('Dataset pengujian eksternal belum tersedia.')
    return pd.concat(all_windows, ignore_index=True)


def local_video_windows():
    audit = read_json(AUDIT)
    video = BASE_DIR / audit['video']
    if video.stat().st_size != audit['video_size_bytes']:
        raise ValueError('Video referensi B01 berubah.')
    frame = pd.read_csv(PREPARATION / 'fitur_window.csv').set_index('window_id')
    if not frame.index.is_unique:
        raise ValueError('ID window pada ekspor GoatTrack harus unik.')
    sensors = pd.read_csv(SENSOR, usecols=['sample_index', *AXES])
    parts = []
    for item in audit['intervals']:
        m = frame.window_start_s.ge(item['start_s']) & frame.window_end_s.le(item['end_s'])
        rows = frame.loc[m].copy()
        rows['label'] = item['label']
        rows['segment'] = rows['group'] = item['scene']
        parts.append(rows)
    local = pd.concat(parts, verify_integrity=True)
    # Sumber sensor diperiksa lewat nomor sampel awal dan akhir dari ekspor Notebook 1.
    ids = sensors.sample_index.to_numpy()
    starts = np.searchsorted(ids, local.first_sample_index)
    offsets = starts[:, None] + np.arange(125)
    if not (np.array_equal(ids[starts], local.first_sample_index)
            and np.array_equal(ids[offsets[:, -1]], local.last_sample_index)):
        raise ValueError('Rentang sampel pembanding B01 tidak cocok.')
    motion = motion_values(sensors.loc[:, AXES].to_numpy()[offsets])
    return local.join(pd.DataFrame(motion, columns=EXTENDED_FEATURE_COLUMNS[len(FEATURE_COLUMNS):], index=local.index))


def compare(frame, previous, current):
    result = {}
    for name, model in [('lama', previous), ('baru', current)]:
        pred = predictions(model, frame)
        table = pd.crosstab(frame.label, pred)
        result[name] = {
            'accuracy': float((pred == frame.label).mean()),
            'macro_f1_present': macro_present(frame.label, pred),
            'recall': {label: float((pred[frame.label == label] == label).mean())
                       for label in frame.label.unique()},
            'counts': table.to_dict(orient='index'),
        }
    return {'windows': len(frame), 'labels': frame.label.value_counts().to_dict(),
            'groups': list(frame.group.unique()), 'models': result}


def desk_replay(previous):
    from database import engine
    from services.classification import classify_sensor_samples

    with engine.connect() as db:
        records = db.execute(text("""SELECT id,session_id,file_path,file_sha256 FROM sensor_files
            WHERE id IN (20,21,23,24) AND device_id='GT-NODE-01' ORDER BY id""")).mappings().all()
    if [(r['id'], r['session_id']) for r in records] != [(20,10),(21,10),(23,11),(24,11)]:
        raise ValueError('Identitas rekaman meja tidak cocok.')
    comparisons = []
    for record in records:
        path = BACKEND / record['file_path']
        if digest(path) != record['file_sha256']:
            raise ValueError(f"Checksum berkas uji meja #{record['id']} berbeda.")
        with path.open('rb') as stream:
            sensor, _ = parse_sensor_csv(stream)
        original, _ = extract_features(sensor, FEATURE_COLUMNS)
        before = pd.Series(predictions(previous, original)).value_counts().to_dict()
        after, report = classify_sensor_samples(sensor)
        comparison = {'sensor_file_id': record['id'], 'session_id': record['session_id'],
                      'old_predictions': before, 'new_predicted_windows': len(after),
                      'static_fraction': static_fraction(original, POLICY), 'new_report': report}
        print(comparison, flush=True)
        comparisons.append(comparison)
    return comparisons


def run(output):
    manifest_file = output / 'pilihan_model.json'
    digest_before = digest(manifest_file)
    os.environ['MODEL_ASSETS_DIR'] = str(output.resolve())
    from services.classification import load_classification_model

    model, version, _ = load_classification_model()
    previous = joblib.load(ORIGINAL / 'random_forest.joblib')['estimator']
    external = kamminga2018()
    local = local_video_windows()
    desk = desk_replay(previous)
    assert digest(manifest_file) == digest_before
    result = {
        'model_version': version, 'run_manifest_sha256': digest_before,
        'external_2018': compare(external, previous, model),
        'external_by_goat': {goat: compare(group, previous, model) for goat, group in external.groupby('group')},
        'goattrack_video_b01': compare(local, previous, model),
        'video_audit_sha256': digest(AUDIT),
        'long_annotated_segments_signal_rule': rule_check(external),
        'desk_csv': desk,
    }
    write_json(output / 'uji_rebuild.json', result)
    print(result['external_2018'], result['goattrack_video_b01'], result['long_annotated_segments_signal_rule'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    run(parser.parse_args().output)
