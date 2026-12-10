"""Pembagian satu ekspor fitur tanpa memecah kejadian atau memakai kinerja test."""
import hashlib
import json

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit

from goattrack_core import VALID_LABELS


def episode_components(frame):
    """Gabungkan semua episode yang terhubung melalui window campuran."""
    parent = {}
    def find(value):
        parent.setdefault(value, value)
        if parent[value] != value:
            parent[value] = find(parent[value])
        return parent[value]
    references = []
    for value in frame['episode_refs']:
        refs = json.loads(value)
        if not isinstance(refs, list) or not refs or any(not isinstance(x, str) or not x.strip() for x in refs):
            raise ValueError('Referensi episode kosong/tidak sah.')
        references.append(refs)
        first = find(refs[0])
        for ref in refs[1:]:
            other = find(ref)
            if other != first:
                parent[other] = first
    return np.asarray([find(refs[0]) for refs in references])


def purge_mask(candidates, protected, seconds):
    """Buang window train yang terlalu dekat dengan window test/validasi."""
    if protected.empty:
        return np.ones(len(candidates), dtype=bool)
    ordered = protected.sort_values('window_start_s')
    starts = ordered['window_start_s'].to_numpy(float) - seconds
    ends = np.maximum.accumulate(ordered['window_end_s'].to_numpy(float) + seconds)
    positions = np.searchsorted(starts, candidates['window_end_s'].to_numpy(float) - 1e-8, side='left') - 1
    overlaps = (positions >= 0) & (ends[np.maximum(positions, 0)] > candidates['window_start_s'].to_numpy(float) + 1e-8)
    return ~overlaps


def split_prepared_dataset(frame, report, settings):
    """Target 80/20 kelompok; pilih keseimbangan label sebelum model dilatih."""
    from goattrack_model import frame_sha256
    if report.get('_loaded_frame_sha256') != frame_sha256(frame):
        raise ValueError('Ekspor berubah sesudah dibaca.')
    fraction = settings.get('test_fraction', .2)
    if isinstance(fraction, bool) or not isinstance(fraction, (int, float)) or not 0 < fraction < 1:
        raise ValueError('test_fraction harus di antara 0 dan 1.')
    purge = settings['purge_seconds']
    if purge < 0:
        raise ValueError('purge_seconds tidak boleh negatif.')
    groups = episode_components(frame)
    counts = frame.assign(_group=groups).groupby('label')['_group'].nunique().reindex(VALID_LABELS, fill_value=0)
    if (counts < settings['cv_folds'] + 1).any():
        raise ValueError('Kejadian per kelas belum cukup untuk test dan validasi train: ' + str(counts.to_dict())
                         + '. Tinjau episode atau jumlah fold; jangan pecah satu kejadian menjadi ID buatan.')
    candidates = int(settings.get('split_candidates', 128))
    if candidates < 1:
        raise ValueError('split_candidates minimal 1.')
    splitter = GroupShuffleSplit(n_splits=candidates, test_size=fraction, random_state=settings['random_state'])
    best = None
    total_counts = frame['label'].value_counts().reindex(VALID_LABELS, fill_value=0)
    for train_ids, test_ids in splitter.split(frame, frame['label'], groups):
        kept = purge_mask(frame.iloc[train_ids], frame.iloc[test_ids], purge)
        purged_ids = train_ids[~kept]
        train_ids = train_ids[kept]
        train = frame.iloc[train_ids]; test = frame.iloc[test_ids]
        if set(train['label']) != set(VALID_LABELS) or set(test['label']) != set(VALID_LABELS):
            continue
        per_class = pd.DataFrame({'label':train['label'].to_numpy(), 'group':groups[train_ids]}).groupby('label')['group'].nunique()
        if (per_class.reindex(VALID_LABELS, fill_value=0) < settings['cv_folds']).any():
            continue
        ratios = test['label'].value_counts().reindex(VALID_LABELS, fill_value=0) / total_counts
        distance = float((ratios - fraction).abs().mean() + abs(len(test) / len(frame) - fraction))
        if best is None or distance < best[0]:
            best = (distance, train_ids.copy(), test_ids.copy(), purged_ids.copy())
    if best is None:
        raise ValueError('Belum ada pembagian yang memuat lima kelas dan cukup kelompok train setelah purge. Tinjau jumlah kejadian/aturan pembagian sebelum melatih.')
    _, train_ids, test_ids, purged_ids = best
    manifest = frame[['session_id','window_id','episode_id','episode_refs','label','window_start_s','window_end_s',
                      'first_sample_index','last_sample_index']].copy()
    manifest.insert(0, 'source_row', np.arange(len(frame)))
    manifest['group_id'] = groups
    manifest['split'] = 'purged'
    manifest['reason'] = 'terlalu_dekat_dengan_test'
    for name, ids in [('train',train_ids), ('test',test_ids)]:
        manifest.iloc[ids, manifest.columns.get_loc('split')] = name
        manifest.iloc[ids, manifest.columns.get_loc('reason')] = ''
    train = frame.iloc[np.sort(train_ids)].copy().reset_index(drop=True)
    test = frame.iloc[np.sort(test_ids)].copy().reset_index(drop=True)
    train['role'] = 'train'; test['role'] = 'test'
    context = {'schema_version':'goattrack.internal_split.v1', 'source_frame_sha256':frame_sha256(frame),
        'test_fraction_target':fraction, 'random_state':settings['random_state'], 'purge_seconds':purge,
        'split_candidates':candidates, 'selection_uses':'label_counts_only_before_training',
        'train_frame_sha256':frame_sha256(train), 'test_frame_sha256':frame_sha256(test),
        'source_windows':len(frame), 'train_windows':len(train), 'test_windows':len(test),
        'purged_windows':len(purged_ids), 'manifest_sha256':hashlib.sha256(manifest.to_csv(index=False).encode()).hexdigest()}
    context['split_id'] = hashlib.sha256(json.dumps(context, sort_keys=True).encode()).hexdigest()
    reports = []
    for role, subset in [('train',train), ('test',test)]:
        reports.append({**report, 'source_role':report['role'], 'role':role, 'split_context':context,
            'feature_rows':len(subset), '_loaded_frame_sha256':frame_sha256(subset)})
    validate_internal_holdout(train, reports[0], test, reports[1])
    return train, reports[0], test, reports[1], manifest


def validate_internal_holdout(train, train_report, test, test_report):
    from goattrack_model import frame_sha256, episode_set
    context = train_report.get('split_context')
    if (not context or context != test_report.get('split_context')
        or context.get('schema_version') != 'goattrack.internal_split.v1'
        or train_report['role'] != 'train' or test_report['role'] != 'test'):
        raise ValueError('Identitas pembagian internal tidak cocok.')
    for key in ['session_id','feature_sha256','goat_id']:
        if train_report[key] != test_report[key]:
            raise ValueError('Pembagian internal harus berasal dari ekspor yang sama.')
    if (frame_sha256(train) != context['train_frame_sha256']
        or frame_sha256(test) != context['test_frame_sha256']):
        raise ValueError('Isi train/test berbeda dari pembagian yang ditetapkan.')
    if set(train['window_id']) & set(test['window_id']) or episode_set(train) & episode_set(test):
        raise ValueError('Window atau episode bocor antara train dan test.')
    if not purge_mask(train, test, context['purge_seconds']).all():
        raise ValueError('Ada window train terlalu dekat atau tumpang tindih dengan test.')
    if set(train['window_signal_sha256']) & set(test['window_signal_sha256']):
        raise ValueError('Sinyal window identik ditemukan pada train dan test.')
