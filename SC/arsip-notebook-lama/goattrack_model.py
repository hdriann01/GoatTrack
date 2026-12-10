"""Lanjutan ekspor Notebook 1: split kelompok, validasi train, lalu evaluasi test."""
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
import json
import hashlib
import platform
import uuid
from functools import partial

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.base import clone
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.tree import DecisionTreeClassifier
from sklearn.svm import SVC
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler, label_binarize
from sklearn.model_selection import StratifiedGroupKFold, GridSearchCV
from sklearn.metrics import (accuracy_score, balanced_accuracy_score, precision_score,
    recall_score, f1_score, classification_report, confusion_matrix,
    average_precision_score, make_scorer)

from goattrack_core import FEATURE_COLUMNS, VALID_LABELS
from goattrack_dataset import read_json, write_json, sha256_file
from goattrack_split import episode_components, split_prepared_dataset, validate_internal_holdout

MODEL_NAMES = {'random_forest': 'Random Forest', 'decision_tree': 'Decision Tree',
               'svm': 'SVM RBF', 'knn': 'KNN'}
IDENTITY = ['session_id', 'window_id', 'episode_id', 'episode_refs', 'label',
    'window_start_s', 'window_end_s', 'first_sample_index', 'last_sample_index',
    'window_signal_sha256']


def frame_sha256(frame):
    values = pd.util.hash_pandas_object(frame[IDENTITY + FEATURE_COLUMNS], index=False).to_numpy(dtype='<u8')
    return hashlib.sha256(values.tobytes()).hexdigest()


def load_export(folder, expected_role=None):
    folder = Path(folder).resolve()
    report = read_json(folder / 'qc_dan_metadata.json')
    if (report.get('schema_version') != 'goattrack.preparation.5class.v1'
        or report.get('role') not in ['dataset', 'train', 'test']
        or (expected_role is not None and report.get('role') != expected_role)
        or report.get('source_kind') != 'real_field'
        or report.get('ready_for_modeling') is not True):
        raise ValueError('Ekspor bukan sesi nyata lima kelas yang siap untuk peran ini.')
    if report['labels'] != VALID_LABELS or report['feature_columns'] != FEATURE_COLUMNS:
        raise ValueError('Daftar kelas atau urutan fitur tidak sesuai paket.')
    if any(report['parameters'].get(k) != v for k, v in
           {'window_seconds': 5, 'overlap_fraction': 0, 'target_hz': 25}.items()):
        raise ValueError('Paket memerlukan window 5 detik, overlap 0%, target 25 Hz.')
    if report['label_rule'] != 'durasi_terlama_per_window':
        raise ValueError('Aturan label berbeda dari kesepakatan.')
    feature_path = folder / 'fitur_window.csv'
    if sha256_file(feature_path) != report['feature_sha256']:
        raise ValueError('Fitur tidak cocok dengan hash laporan persiapan.')
    frame = pd.read_csv(feature_path, dtype={'session_id': str, 'window_id': str,
        'episode_id': str, 'episode_refs': str, 'label': str}, keep_default_na=False)
    if len(frame) != report['feature_rows'] or len(frame) == 0:
        raise ValueError('Jumlah fitur tidak cocok atau tabel kosong.')
    if not set(IDENTITY + FEATURE_COLUMNS + ['role', 'goat_id', 'device_id', 'n_samples']).issubset(frame):
        raise ValueError('Kolom fitur/identitas belum lengkap.')
    for name in ['session_id', 'role', 'goat_id', 'device_id']:
        if not frame[name].astype(str).eq(str(report[name])).all():
            raise ValueError(f'Identitas {name} tidak cocok dengan laporan.')
    numeric = FEATURE_COLUMNS + ['window_start_s', 'window_end_s', 'first_sample_index', 'last_sample_index', 'n_samples']
    for name in numeric: frame[name] = pd.to_numeric(frame[name], errors='raise')
    if not np.isfinite(frame[numeric].to_numpy(float)).all(): raise ValueError('Ada NaN/infinity di fitur.')
    if set(frame['label']) != set(VALID_LABELS): raise ValueError('Kelima kelas harus mempunyai window valid.')
    if frame['episode_id'].str.strip().eq('').any() or frame['window_id'].duplicated().any():
        raise ValueError('Episode kosong atau identitas window ganda.')
    if not frame['n_samples'].eq(125).all() or not (frame['last_sample_index'] - frame['first_sample_index']).eq(124).all():
        raise ValueError('Setiap window harus memiliki 125 sampel berurutan.')
    if report.get('capture_layout') == 'combined':
        coverage = np.zeros(len(frame), dtype=int)
        for part in report['metadata']['sources']:
            coverage += ((frame['first_sample_index'] >= part['merged_first_sample_index'])
                         & (frame['last_sample_index'] <= part['merged_last_sample_index'])).to_numpy(dtype=int)
        if not (coverage == 1).all():
            raise ValueError('Ada fitur yang melintasi batas pengambilan data gabungan.')
    if not np.allclose(frame['window_end_s'] - frame['window_start_s'], 5, rtol=0, atol=1e-7):
        raise ValueError('Durasi window harus lima detik.')
    ordered = frame.sort_values('window_start_s')
    if len(ordered) > 1 and ((ordered['window_start_s'].to_numpy()[1:] < ordered['window_end_s'].to_numpy()[:-1] - 1e-7).any()
        or (ordered['first_sample_index'].to_numpy()[1:] <= ordered['last_sample_index'].to_numpy()[:-1]).any()):
        raise ValueError('Window atau sampel saling tumpang tindih.')
    for row in frame.itertuples(index=False):
        refs = json.loads(row.episode_refs)
        if not isinstance(refs, list) or not refs or row.episode_id not in refs:
            raise ValueError('Referensi episode belum sah.')
    frame = frame.reset_index(drop=True)
    report['_loaded_frame_sha256'] = frame_sha256(frame)
    return frame, report


def episode_set(frame):
    return {value for text in frame['episode_refs'] for value in json.loads(text)}


def make_folds(frame, n_splits=3, seed=42, purge_seconds=5):
    if n_splits < 2 or purge_seconds < 0: raise ValueError('Pengaturan validasi tidak sah.')
    groups = episode_components(frame)
    groups_per_class = frame.assign(_group=groups).groupby('label')['_group'].nunique().reindex(VALID_LABELS, fill_value=0)
    if (groups_per_class < n_splits).any():
        raise ValueError('Kelompok kejadian per kelas belum cukup untuk jumlah fold ini: ' + str(groups_per_class.to_dict()))
    splitter = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    folds, manifest = [], []
    for number, (train_idx, val_idx) in enumerate(splitter.split(frame, frame['label'], groups=groups), 1):
        val = frame.iloc[val_idx]
        protected = episode_set(val)
        keep = []
        intervals = []
        for left, right in val[['window_start_s', 'window_end_s']].sort_values('window_start_s').itertuples(index=False, name=None):
            left, right = left - purge_seconds, right + purge_seconds
            if intervals and left <= intervals[-1][1]: intervals[-1][1] = max(intervals[-1][1], right)
            else: intervals.append([left, right])
        for index in train_idx:
            row = frame.iloc[index]
            overlap = any(row['window_start_s'] < right - 1e-8 and row['window_end_s'] > left + 1e-8
                          for left, right in intervals)
            if not overlap and not (set(json.loads(row['episode_refs'])) & protected): keep.append(index)
        train_idx = np.asarray(keep, dtype=int)
        if not len(train_idx) or any(set(frame.iloc[idx]['label']) != set(VALID_LABELS) for idx in [train_idx, val_idx]):
            raise ValueError(f'Fold {number} kehilangan kelas setelah pemisahan/purge. Periksa episode dan jumlah fold.')
        if episode_set(frame.iloc[train_idx]) & episode_set(val):
            raise ValueError('Episode bocor antara train dan validasi.')
        if set(frame.iloc[train_idx]['window_signal_sha256']) & set(val['window_signal_sha256']):
            raise ValueError('Ditemukan sinyal window identik di train dan validasi; periksa duplikasi sumber.')
        folds.append((train_idx, val_idx))
        for split, indices in [('train', train_idx), ('validation', val_idx)]:
            for index in indices:
                manifest.append({'fold': number, 'split': split, 'row_index': int(index),
                    'window_id': frame.iloc[index]['window_id'], 'episode_id': frame.iloc[index]['episode_id']})
    return folds, pd.DataFrame(manifest), groups_per_class


def class_scores(model, X):
    if hasattr(model, 'predict_proba'):
        scores = model.predict_proba(X)
        kind = 'probabilitas_belum_dikalibrasi'
    else:
        scores = model.decision_function(X)
        kind = 'skor_keputusan_bukan_probabilitas'
    order = [list(model.classes_).index(label) for label in VALID_LABELS]
    return np.asarray(scores)[:, order], kind


def macro_ap(model, X, y):
    scores, _ = class_scores(model, X)
    return float(average_precision_score(label_binarize(y, classes=VALID_LABELS), scores, average='macro'))


def fighting_precision(model, X, y):
    return float(precision_score(y, model.predict(X), labels=['Berkelahi'], average=None, zero_division=0)[0])


def fighting_recall(model, X, y):
    return float(recall_score(y, model.predict(X), labels=['Berkelahi'], average=None, zero_division=0)[0])


def model_specs(seed=42):
    return {
        'random_forest': (RandomForestClassifier(n_estimators=200, class_weight='balanced', random_state=seed, n_jobs=1),
                          {'max_depth': [None, 12], 'min_samples_leaf': [2, 5]}),
        'decision_tree': (DecisionTreeClassifier(class_weight='balanced', random_state=seed),
                          {'max_depth': [None, 8, 16], 'min_samples_leaf': [2, 5]}),
        'svm': (Pipeline([('scaler', StandardScaler()), ('classifier', SVC(kernel='rbf', gamma='scale', class_weight='balanced'))]),
                {'classifier__C': [0.1, 1, 10]}),
        'knn': (Pipeline([('scaler', StandardScaler()), ('classifier', KNeighborsClassifier(weights='distance', n_jobs=1))]),
                {'classifier__n_neighbors': [3, 5, 7]}),
    }


def choose_parameter_index(results, minimum_recall=None, minimum_precision=None):
    table = pd.DataFrame({
        'macro_f1': results['mean_test_macro_f1'],
        'balanced_accuracy': results['mean_test_balanced_accuracy'],
        'classification_mAP': results['mean_test_classification_mAP'],
        'fit_seconds': results['mean_fit_time'],
        'fighting_recall': results['mean_test_fighting_recall'],
        'fighting_precision': results['mean_test_fighting_precision']})
    eligible = table.copy()
    for threshold, column in [(minimum_recall, 'fighting_recall'), (minimum_precision, 'fighting_precision')]:
        if threshold is not None:
            if not isinstance(threshold, (int, float)) or isinstance(threshold, bool) or not 0 <= threshold <= 1:
                raise ValueError('Batas precision/recall Berkelahi harus 0..1 atau null.')
            eligible = eligible.loc[eligible[column] >= threshold]
    # Kandidat yang tidak lolos tetap dilaporkan, lalu disaring saat memilih model.
    selected = eligible if len(eligible) else table
    return int(selected.sort_values(['macro_f1', 'balanced_accuracy', 'classification_mAP', 'fit_seconds'],
        ascending=[False, False, False, True], kind='stable').index[0])


def search_models(frame, folds, settings, specs=None):
    scoring = {'macro_f1': make_scorer(f1_score, labels=VALID_LABELS, average='macro', zero_division=0),
        'accuracy': 'accuracy', 'balanced_accuracy': 'balanced_accuracy',
        'macro_precision': make_scorer(precision_score, labels=VALID_LABELS, average='macro', zero_division=0),
        'macro_recall': make_scorer(recall_score, labels=VALID_LABELS, average='macro', zero_division=0),
        'classification_mAP': macro_ap, 'fighting_precision': fighting_precision, 'fighting_recall': fighting_recall}
    searches, summary = {}, []
    for key, (estimator, grid) in (specs or model_specs(settings['random_state'])).items():
        refit = partial(choose_parameter_index, minimum_recall=settings.get('minimum_fighting_recall'),
                        minimum_precision=settings.get('minimum_fighting_precision'))
        search = GridSearchCV(estimator, grid, scoring=scoring, refit=refit, cv=folds,
            n_jobs=settings['cv_jobs'], error_score='raise', return_train_score=False)
        search.fit(frame[FEATURE_COLUMNS], frame['label'])
        searches[key] = search
        index = search.best_index_
        record = {'model_key': key, 'model': MODEL_NAMES[key], 'best_parameters': search.best_params_}
        for metric in scoring:
            record[metric] = float(search.cv_results_['mean_test_' + metric][index])
            record[metric + '_std'] = float(search.cv_results_['std_test_' + metric][index])
        record['cv_mean_fit_seconds'] = float(search.cv_results_['mean_fit_time'][index])
        summary.append(record)
    return searches, pd.DataFrame(summary)


def freeze_selection(root, searches, summary, frame, report, settings, fold_manifest, split_manifest=None):
    if report.get('role') != 'train' or report.get('_loaded_frame_sha256') != frame_sha256(frame):
        raise ValueError('Data train berubah setelah diperiksa atau perannya tidak sesuai.')
    if report.get('split_context'):
        if (split_manifest is None or hashlib.sha256(split_manifest.to_csv(index=False).encode()).hexdigest()
            != report['split_context']['manifest_sha256']):
            raise ValueError('Manifest pembagian internal belum tersedia atau berubah.')
    candidates = summary.copy()
    for setting, metric in [('minimum_fighting_recall', 'fighting_recall'), ('minimum_fighting_precision', 'fighting_precision')]:
        threshold = settings.get(setting)
        if threshold is not None:
            if not isinstance(threshold, (int, float)) or not 0 <= threshold <= 1: raise ValueError(setting + ' harus 0..1 atau null.')
            candidates = candidates.loc[candidates[metric] >= threshold]
    if candidates.empty:
        raise ValueError('Belum ada kandidat memenuhi batas validasi Berkelahi. Model tidak dipilih dengan melihat test.')
    ranking = candidates.sort_values(['macro_f1', 'balanced_accuracy', 'classification_mAP', 'cv_mean_fit_seconds'],
        ascending=[False, False, False, True], kind='stable')
    selected = str(ranking.iloc[0]['model_key'])
    tag = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ') + '_' + uuid.uuid4().hex[:6]
    folder = Path(root) / 'hasil' / 'pelatihan' / tag
    folder.mkdir(parents=True, exist_ok=False)
    if split_manifest is not None:
        split_manifest.to_csv(folder / 'pembagian_window.csv', index=False)
    fold_manifest.to_csv(folder / 'pembagian_validasi.csv', index=False)
    summary.to_csv(folder / 'perbandingan_validasi.csv', index=False)
    versions = {'python': platform.python_version(), 'numpy': np.__version__, 'pandas': pd.__version__,
                'scikit_learn': sklearn.__version__, 'joblib': joblib.__version__}
    metadata = {'schema_version': 'goattrack.selection.5class.v1', 'selected_model': selected,
        'selection_basis': 'macro_f1_validasi_berkelompok', 'frozen_before_test': True,
        'test_used_for_selection': False, 'train_report': report, 'settings': settings,
        'labels': VALID_LABELS, 'feature_columns': FEATURE_COLUMNS, 'versions': versions,
        'majority_train_label': str(frame['label'].value_counts().idxmax()),
        'models': {}, 'validation_metrics': json.loads(summary.to_json(orient='records'))}
    if split_manifest is not None:
        metadata['split_manifest_sha256'] = sha256_file(folder / 'pembagian_window.csv')
    metadata['evaluation_scope'] = ('Pengujian internal pada kelompok kejadian berbeda dari satu rekaman.'
        if report.get('split_context') else 'Pengujian pada sesi terpisah.')
    if report.get('capture_layout') == 'combined':
        metadata['evaluation_scope'] = 'Pengujian internal satu dataset gabungan; belum menguji generalisasi pada rekaman baru.'
    for key, search in searches.items():
        bundle = {'estimator': search.best_estimator_, 'metadata': {
            'model_name': MODEL_NAMES[key], 'labels': VALID_LABELS, 'feature_columns': FEATURE_COLUMNS,
            'window_seconds': 5, 'target_hz': 25, 'units': {'acc': 'g', 'gyro': 'deg/s'},
            'versions': versions, 'trained_on_role': 'train', 'selected_by_validation': key == selected}}
        destination = folder / (key + '.joblib')
        joblib.dump(bundle, destination)
        loaded = joblib.load(destination)
        probe = frame[FEATURE_COLUMNS].iloc[:min(100, len(frame))]
        if not np.array_equal(search.best_estimator_.predict(probe), loaded['estimator'].predict(probe)):
            raise RuntimeError('Prediksi berubah setelah model dimuat ulang.')
        metadata['models'][key] = {'file': destination.name, 'sha256': sha256_file(destination),
                                   'parameters': search.best_params_, 'reload_predictions_match': True}
        pd.DataFrame(search.cv_results_).to_csv(folder / f'cv_{key}.csv', index=False)
    write_json(folder / 'pilihan_model.json', metadata)
    return folder, metadata


def validate_holdout(train, train_report, test, test_report):
    if train_report.get('split_context') or test_report.get('split_context'):
        return validate_internal_holdout(train, train_report, test, test_report)
    if train_report['role'] != 'train' or test_report['role'] != 'test': raise ValueError('Peran kedua sesi tertukar.')
    if train_report['session_id'] == test_report['session_id'] or train_report['qc']['source_sha256'] == test_report['qc']['source_sha256']:
        raise ValueError('Train dan test berasal dari sesi/CSV yang sama.')
    if train_report['goat_id'] != test_report['goat_id']:
        raise ValueError('Rencana ini menggunakan kambing yang sama pada dua sesi berbeda.')
    for setting in ['window_seconds', 'target_hz', 'overlap_fraction', 'max_window_gap_ms']:
        if train_report['parameters'][setting] != test_report['parameters'][setting]:
            raise ValueError('Pengaturan pengolahan train/test berbeda: ' + setting)
    timings = []
    for report in [train_report, test_report]:
        timing = report.get('session_timing')
        if timing is not None and (timing.get('reviewed') is not True or timing.get('basis') == 'unavailable'):
            raise ValueError('Urutan sesi offline belum dapat diperiksa. Lengkapi catatan waktu pengamatan dan review; tidak perlu mengubah CSV.')
        if not report.get('recording_start_at') or not report.get('recording_end_at'):
            raise ValueError('Waktu pengamatan sesi belum tersedia untuk pemeriksaan train/test.')
        uncertainty = timing['uncertainty_s'] if timing else 0
        start = pd.Timestamp(report['recording_start_at']); end = pd.Timestamp(report['recording_end_at'])
        if start.tzinfo is None or end.tzinfo is None or end < start:
            raise ValueError('Waktu sesi harus memiliki zona dan urutan awal/akhir yang sah.')
        timings.append((start, end, float(uncertainty)))
    if timings[0][1] + pd.Timedelta(seconds=timings[0][2]) >= timings[1][0] - pd.Timedelta(seconds=timings[1][2]):
        raise ValueError('Waktu sesi train/test tumpang tindih atau urutannya tidak sesuai.')
    if set(train['window_signal_sha256']) & set(test['window_signal_sha256']):
        raise ValueError('Ditemukan salinan sinyal window yang sama pada kedua sesi. Periksa duplikasi data.')


def resume_selection(folder, train, train_report, settings):
    """Muat pilihan yang sudah dibekukan tanpa memilih/melatih ulang."""
    folder = Path(folder).resolve()
    selection = read_json(folder / 'pilihan_model.json')
    if (selection.get('schema_version') != 'goattrack.selection.5class.v1'
        or selection.get('frozen_before_test') is not True
        or selection.get('test_used_for_selection') is not False):
        raise ValueError('Laporan pilihan model tidak sah untuk dilanjutkan.')
    if selection['labels'] != VALID_LABELS or selection['feature_columns'] != FEATURE_COLUMNS:
        raise ValueError('Kelas/fitur pilihan lama berbeda dari paket ini.')
    if selection['settings'] != settings:
        raise ValueError('Konfigurasi berbeda dari pilihan yang dibekukan; gunakan konfigurasi asli atau buat eksperimen pengembangan baru.')
    saved_train = selection['train_report']
    if saved_train.get('split_context') != train_report.get('split_context'):
        raise ValueError('Pembagian train/test berbeda dari pilihan model yang disimpan.')
    if selection.get('split_manifest_sha256') and sha256_file(folder / 'pembagian_window.csv') != selection['split_manifest_sha256']:
        raise ValueError('Berkas pembagian train/test berubah.')
    for key in ['feature_sha256', 'session_id', 'goat_id']:
        if saved_train[key] != train_report[key]: raise ValueError('Sumber train berbeda dari pilihan yang disimpan.')
    if saved_train['_loaded_frame_sha256'] != frame_sha256(train):
        raise ValueError('Isi train berubah dari pemilihan model.')
    if set(selection['models']) != set(MODEL_NAMES): raise ValueError('Berkas empat kandidat belum lengkap.')
    for saved in selection['models'].values():
        if sha256_file(folder / saved['file']) != saved['sha256']:
            raise ValueError('Berkas model berubah setelah pilihan dibekukan.')
    return selection


def evaluate_test(folder, train, train_report, test, test_report):
    """Seluruh model sudah dibekukan; hasil test tidak mengganti selected_model."""
    folder = Path(folder)
    selection = read_json(folder / 'pilihan_model.json')
    if selection.get('frozen_before_test') is not True or selection.get('test_used_for_selection') is not False:
        raise ValueError('Pilihan model belum dibekukan sebelum test.')
    if selection['train_report']['feature_sha256'] != train_report['feature_sha256']:
        raise ValueError('Ekspor train berubah dari sumber pemilihan model.')
    if (selection['train_report']['_loaded_frame_sha256'] != frame_sha256(train)
        or selection['train_report'].get('split_context') != train_report.get('split_context')):
        raise ValueError('Train atau pembagiannya berbeda dari model tersimpan.')
    if selection.get('split_manifest_sha256') and sha256_file(folder / 'pembagian_window.csv') != selection['split_manifest_sha256']:
        raise ValueError('Berkas pembagian train/test berubah.')
    for frame, report in [(train, train_report), (test, test_report)]:
        if report.get('_loaded_frame_sha256') != frame_sha256(frame):
            raise ValueError('Fitur atau label berubah setelah ekspor dimuat; muat ulang sumber yang sah.')
    validate_holdout(train, train_report, test, test_report)
    X, y = test[FEATURE_COLUMNS], test['label']
    rows, details = [], {}
    for key, saved in selection['models'].items():
        path = folder / saved['file']
        if sha256_file(path) != saved['sha256']: raise ValueError('Berkas model berubah.')
        model = joblib.load(path)['estimator']
        started = perf_counter(); predictions = model.predict(X); elapsed = perf_counter() - started
        scores, score_kind = class_scores(model, X)
        aps = average_precision_score(label_binarize(y, classes=VALID_LABELS), scores, average=None)
        row = {'model_key': key, 'model': MODEL_NAMES[key], 'accuracy': float(accuracy_score(y, predictions)),
            'balanced_accuracy': float(balanced_accuracy_score(y, predictions)),
            'macro_precision': float(precision_score(y, predictions, labels=VALID_LABELS, average='macro', zero_division=0)),
            'macro_recall': float(recall_score(y, predictions, labels=VALID_LABELS, average='macro', zero_division=0)),
            'macro_f1': float(f1_score(y, predictions, labels=VALID_LABELS, average='macro', zero_division=0)),
            'classification_mAP': float(aps.mean()), 'prediction_ms_per_window': elapsed * 1000 / len(y)}
        rows.append(row)
        report = classification_report(y, predictions, labels=VALID_LABELS, output_dict=True, zero_division=0)
        per_class = pd.DataFrame({label: {**report[label], 'AP': float(aps[i])} for i, label in enumerate(VALID_LABELS)}).T
        cm = pd.DataFrame(confusion_matrix(y, predictions, labels=VALID_LABELS), index=VALID_LABELS, columns=VALID_LABELS)
        table = test[IDENTITY].copy(); table['label_prediksi'] = predictions
        table['jenis_skor'] = score_kind
        for index, label in enumerate(VALID_LABELS): table['score_' + label] = scores[:, index]
        details[key] = {'per_class': per_class, 'confusion_matrix': cm, 'predictions': table}
    constant = np.repeat(selection['majority_train_label'], len(y))
    rows.append({'model_key': 'baseline', 'model': 'Acuan kelas terbanyak dari train',
        'accuracy': float(accuracy_score(y, constant)), 'balanced_accuracy': float(balanced_accuracy_score(y, constant)),
        'macro_precision': float(precision_score(y, constant, labels=VALID_LABELS, average='macro', zero_division=0)),
        'macro_recall': float(recall_score(y, constant, labels=VALID_LABELS, average='macro', zero_division=0)),
        'macro_f1': float(f1_score(y, constant, labels=VALID_LABELS, average='macro', zero_division=0)),
        'classification_mAP': None, 'prediction_ms_per_window': None})
    return {'metrics': pd.DataFrame(rows), 'per_model': details, 'selected_model': selection['selected_model'],
            'test_report': test_report, 'selection_sha256': sha256_file(folder / 'pilihan_model.json')}


def save_test_evaluation(folder, evaluation, plots=None):
    folder = Path(folder)
    if sha256_file(folder / 'pilihan_model.json') != evaluation['selection_sha256']:
        raise ValueError('Pilihan model berubah selama evaluasi test.')
    destination = folder / ('evaluasi_test_' + evaluation['test_report']['feature_sha256'][:12])
    destination.mkdir(exist_ok=False)
    evaluation['metrics'].to_csv(destination / 'perbandingan_test.csv', index=False)
    for key, details in evaluation['per_model'].items():
        target = destination / key; target.mkdir()
        for field in ['per_class', 'confusion_matrix', 'predictions']:
            details[field].to_csv(target / (field + '.csv'), index=field != 'predictions')
    write_json(destination / 'laporan_test.json', {
        'selected_model_from_validation': evaluation['selected_model'], 'test_used_for_selection': False,
        'selection_sha256': evaluation['selection_sha256'], 'test_report': evaluation['test_report'],
        'metrics': json.loads(evaluation['metrics'].to_json(orient='records')),
        'scope': ('Pengujian internal satu dataset gabungan, kelompok kejadian train/test berbeda; '
                  'belum membuktikan kinerja pada rekaman baru.' if evaluation['test_report'].get('capture_layout') == 'combined' else
                 'Pengujian internal: satu rekaman, kelompok kejadian train/test berbeda. '
                  'Belum membuktikan kinerja pada sesi, hari, atau kambing baru.'
                  if evaluation['test_report'].get('split_context') else
                  'Satu kambing pada dua sesi nyata; tidak otomatis berlaku untuk kambing atau peternakan lain.')})
    for name, figure in (plots or {}).items(): figure.savefig(destination / name, dpi=120, bbox_inches='tight')
    return destination
