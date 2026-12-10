"""Persiapan rekaman nyata untuk ekspor fitur; pembagian train/test di Notebook 2."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import struct
import uuid

import numpy as np
import pandas as pd

from goattrack_core import (AXES, FEATURE_CHANNELS, FEATURE_COLUMNS, VALID_LABELS,
    EXCLUDED_LABEL, load_sensor_csv, fnv1a_file, time_seconds, fit_sync, safe_session_name)

LABEL_ALIASES = {'Makan': 'Makan/Merumput', 'Merumput': 'Makan/Merumput',
    'Running': 'Berlari', 'Fighting': 'Berkelahi', 'AMBIGU': EXCLUDED_LABEL,
    'AMBIGU / DROP': EXCLUDED_LABEL, 'DROP': EXCLUDED_LABEL}
GRID_COLUMNS = ['session_id', 'window_id', 'start_time', 'end_time', 'label',
                'episode_id', 'episode_refs', 'reviewed', 'dominant_fraction']


def sha256_file(path):
    result = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            result.update(block)
    return result.hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write_json(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def clock(seconds):
    value = round(float(seconds) * 1000000)
    hours, value = divmod(value, 3600000000)
    minutes, value = divmod(value, 60000000)
    return f'{hours:02d}:{minutes:02d}:{value / 1000000:09.6f}'


def reviewed(value):
    return str(value).strip().lower() in ['true', '1', 'ya']


def canonical_label(value):
    value = str(value).strip()
    return LABEL_ALIASES.get(value, value)


def load_capture(csv_path, settings):
    if settings['window_seconds'] != 5 or settings['target_hz'] != 25 or settings['overlap_fraction'] != 0:
        raise ValueError('Paket ini mengikuti kesepakatan window 5 detik, target 25 Hz, overlap 0%.')
    data, qc, gaps = load_sensor_csv(csv_path, settings['target_hz'], settings['max_window_gap_ms'])
    qc['first_recorded_at'] = str(data['recorded_at'].iloc[0]) if qc['calendar_column_available'] else None
    qc['last_recorded_at'] = str(data['recorded_at'].iloc[-1]) if qc['calendar_column_available'] else None
    return data, qc, gaps


def mp4_duration(path):
    """Durasi header saja; bukan peninjauan visual video."""
    duration = None
    with Path(path).open('rb') as stream:
        def scan(start, end):
            nonlocal duration
            position = start
            while position + 8 <= end:
                stream.seek(position)
                length, kind = struct.unpack('>I4s', stream.read(8)); header = 8
                if length == 1: length = struct.unpack('>Q', stream.read(8))[0]; header = 16
                elif length == 0: length = end - position
                if length < header or position + length > end: raise ValueError('Header MP4 tidak sah.')
                if kind == b'moov': scan(position + header, position + length)
                elif kind == b'mvhd':
                    stream.seek(position + header); raw = stream.read(min(128, length - header))
                    if raw[0] not in [0, 1]: raise ValueError('Versi MP4 belum didukung.')
                    scale, ticks = struct.unpack_from('>II' if raw[0] == 0 else '>IQ', raw, 12 if raw[0] == 0 else 20)
                    duration = ticks / scale
                position += length
        scan(0, Path(path).stat().st_size)
    if duration is None: raise ValueError('Durasi MP4 tidak ditemukan.')
    return float(duration)


def load_session(root, role='dataset'):
    root = Path(root).resolve()
    if role not in ['dataset', 'train', 'test']:
        raise ValueError('Peran sumber tidak dikenal.')
    config_name = 'sesi.json' if role == 'dataset' else f'sesi_{role}.json'
    data_folder = 'rekaman' if role == 'dataset' else role
    config = read_json(root / 'config' / config_name)
    if config.get('role') != role or config.get('source_kind') != 'real_field':
        raise ValueError('Identitas sesi/asal data harus sesuai rekaman lapangan nyata.')
    if config.get('capture_layout') == 'combined':
        from goattrack_combined import load_paths
        return config, load_paths(root, config)
    paths = {}
    for key, pattern in [('csv_path', '*.csv'), ('video_path', '*.mp4')]:
        configured = config.get(key, '').strip()
        if configured:
            path = Path(configured)
            path = path if path.is_absolute() else root / path
        else:
            candidates = list((root / 'data' / data_folder).rglob(pattern))
            if len(candidates) != 1:
                if key == 'video_path' and not candidates:
                    paths[key] = None
                    continue
                raise ValueError(f'Letakkan tepat satu {pattern} di data/{data_folder}, atau isi {key} di config/{config_name}.')
            path = candidates[0]
        if not path.is_file():
            raise FileNotFoundError(path)
        paths[key] = path.resolve()
    return config, paths


def ensure_session_templates(root, config):
    """Penanda/anotasi dipisah per sesi; isian sesi lain tidak digunakan ulang."""
    role = config.get('role')
    if role not in ['dataset', 'train', 'test']:
        raise ValueError('Peran template tidak dikenal.')
    session = str(config.get('session_id', ''))
    if safe_session_name(session) != session:
        raise ValueError('session_id hanya boleh berisi huruf, angka, garis bawah atau tanda minus.')
    parent = Path(root).resolve() / 'template' / ('rekaman' if role == 'dataset' else role)
    folder = parent / session
    if not folder.exists():
        for name in ['penanda_sinkronisasi.csv', 'anotasi.csv', 'interval_aktivitas.csv']:
            legacy = parent / name
            if legacy.exists() and len(pd.read_csv(legacy, dtype=str, keep_default_na=False)):
                raise ValueError('Ada isian pada template lama. Pindahkan isian dan konteks anotasi ke folder sesi yang sesuai; tidak ditimpa otomatis.')
    folder.mkdir(parents=True, exist_ok=True)
    identity = folder / 'session.json'
    expected = {'session_id': session, 'role': role}
    if identity.exists() and read_json(identity) != expected:
        raise ValueError('Identitas folder template berbeda dari sesi yang dipilih.')
    if not identity.exists(): write_json(identity, expected)
    headers = {'penanda_sinkronisasi.csv': ['session_id', 'marker_id', 'sensor_timestamp_ms', 'video_time_s', 'role'],
        'anotasi.csv': GRID_COLUMNS,
        'interval_aktivitas.csv': ['session_id', 'start_time', 'end_time', 'label', 'episode_id', 'reviewed']}
    for name, columns in headers.items():
        path = folder / name
        if not path.exists(): pd.DataFrame(columns=columns).to_csv(path, index=False)
    return {'folder': folder, 'sync': folder / 'penanda_sinkronisasi.csv',
        'annotations': folder / 'anotasi.csv', 'intervals': folder / 'interval_aktivitas.csv'}


def audit_metadata(csv_path, qc, destination):
    """Periksa seluruh file atau prefix checkpoint; META asli tidak ditulis ulang."""
    csv_path = Path(csv_path)
    meta_path = csv_path.with_name(csv_path.stem + '_META.txt')
    result = {'schema_version': 'goattrack.computer_verification.v3',
              'csv_sha256': sha256_file(csv_path), 'actual_rows': qc['rows'],
              'actual_bytes': qc['bytes'], 'metadata_available': meta_path.is_file(),
              'device_verified': False, 'computer_verified': False, 'accepted': False}
    if meta_path.is_file():
        meta = dict(line.split('=', 1) for line in meta_path.read_text(encoding='utf-8-sig').splitlines() if '=' in line)
        actual_fnv = fnv1a_file(csv_path)
        def integer_matches(key, number):
            try:
                return int(meta[key]) == number
            except (KeyError, ValueError):
                return False
        reconstructed = meta.get('metadata_origin') == 'computer_reconstruction' or meta.get('state') == 'RECONSTRUCTED_PC'
        offline_clock = (not qc['calendar_column_available']
            and meta.get('firmware') in {'GoatTrack_Logger_12H_Offline_v4', 'GoatTrack_Logger_10H_Offline_v4'}
            and meta.get('time_source') == 'esp_timer_since_boot'
            and meta.get('time_valid') == 'false' and meta.get('calendar_time_available') == 'false')
        checks = {
            'expected_rows_read_match': integer_matches('samples_read', qc['rows']),
            'expected_rows_written_match': integer_matches('samples_written', qc['rows']),
            'expected_bytes_match': integer_matches('expected_bytes', qc['bytes']),
            'expected_fnv_match': meta.get('expected_fnv1a32', '').upper() == actual_fnv,
            'first_timestamp_matches': integer_matches('first_sample_ms', qc['first_sample_ms']),
            'last_timestamp_matches': integer_matches('last_sample_ms', qc['last_sample_ms']),
            'structure_valid': qc['structure_ok'] is True,
            'sample_numbers_contiguous': qc['missing_sample_numbers'] == 0,
            'write_error_false': meta.get('write_error') == 'false',
            'capture_error_false': meta.get('capture_error') == 'false',
            'metadata_error_false': meta.get('metadata_error', 'false') == 'false',
            'time_schema_valid': bool(offline_clock or (meta.get('time_valid') == 'true' and qc['calendar_column_available'])),
            'acc_units_g': meta.get('acc_units') == 'g',
            'gyro_units_deg_s': meta.get('gyro_units') == 'deg/s',
            'original_metadata': not reconstructed,
            'supported_device_state': meta.get('state') in ['COMPLETE', 'ERROR_VERIFY', 'RECORDING'],
        }
        full_match = all(checks.values())
        checkpoint = None
        if meta.get('state') == 'RECORDING' and not reconstructed:
            checkpoint = verify_checkpoint_prefix(csv_path, meta, qc)
        common_keys = ['structure_valid', 'sample_numbers_contiguous', 'write_error_false',
            'capture_error_false', 'metadata_error_false', 'time_schema_valid', 'acc_units_g', 'gyro_units_deg_s',
            'original_metadata', 'supported_device_state', 'first_timestamp_matches']
        checkpoint_ok = bool(checkpoint and checkpoint['verified'] and all(checks[k] for k in common_keys)
            and meta.get('metadata_error', 'false') == 'false')
        computer_ok = full_match or checkpoint_ok
        device_ok = (computer_ok and meta.get('state') == 'COMPLETE'
            and meta.get('storage_verified') == 'true'
            and integer_matches('reread_rows', qc['rows'])
            and integer_matches('reread_bytes', qc['bytes'])
            and meta.get('reread_fnv1a32', '').upper() == actual_fnv)
        result.update({'meta_sha256': sha256_file(meta_path), 'device_state_original': meta.get('state'),
            'device_id_original': meta.get('device_id'),
            'storage_verified_original': meta.get('storage_verified'), 'actual_fnv1a32': actual_fnv,
            'checks': checks, 'device_verified': bool(device_ok), 'computer_verified': bool(computer_ok),
            'accepted': bool(device_ok or computer_ok),
            'full_file_matches_device_expected': full_match,
            'checkpoint': checkpoint,
            'requires_interruption_review': meta.get('state') == 'RECORDING',
            'verification_basis': 'device_expected_full_file' if full_match else
                'checkpoint_prefix_and_structural_tail' if checkpoint_ok else None,
            'note': 'Status perangkat tetap asli. Jalur checkpoint membuktikan prefix; ekor hanya diperiksa struktur/waktunya, tanpa checksum expected perangkat untuk ekor.'})
    else:
        result['error'] = 'META pasangan CSV belum ditemukan.'
    write_json(destination, result)
    return result


def verify_checkpoint_prefix(csv_path, meta, qc):
    """Checksum expected hanya berlaku sampai batas byte checkpoint, bukan seluruh CSV."""
    result = {'verified': False, 'tail_verified_against_device_expected': False}
    try:
        limit = int(meta['expected_bytes']); expected_rows = int(meta['samples_written'])
        if not 0 < limit <= qc['bytes'] or expected_rows <= 0:
            raise ValueError('Batas checkpoint di luar CSV.')
        remaining = limit; value = 2166136261; newlines = 0; first = last = None; pending = b''
        with Path(csv_path).open('rb') as f:
            while remaining:
                block = f.read(min(1048576, remaining))
                if not block: raise ValueError('Prefix lebih pendek dari expected_bytes.')
                remaining -= len(block)
                for b in block: value = ((value ^ b) * 16777619) & 0xffffffff
                pieces = (pending + block).split(b'\n'); pending = pieces.pop()
                for line in pieces:
                    newlines += 1
                    if newlines > 1:
                        parts = line.rstrip(b'\r').split(b',')
                        if len(parts) != 8: raise ValueError('Kolom prefix checkpoint bukan skema offline delapan kolom.')
                        point = (int(parts[0]), int(parts[1]))
                        if first is None: first = point
                        last = point
        tail_span = int(qc['last_sample_ms']) - int(meta['last_sample_ms'])
        allowed_tail = int(meta['metadata_checkpoint_ms']) + int(meta.get('write_interval_ms', 1000))
        with Path(csv_path).open('rb') as f:
            f.seek(-1, 2)
            final_line_complete = f.read(1) == b'\n'
        checks = {'boundary_complete_row': pending == b'',
            'final_line_complete': final_line_complete,
            'rows_match': newlines - 1 == expected_rows == int(meta['samples_read']),
            'fnv_matches': f'{value:08X}' == meta['expected_fnv1a32'].upper(),
            'first_matches': first == (1, int(meta['first_sample_ms'])),
            'last_matches': last == (expected_rows, int(meta['last_sample_ms'])),
            'tail_time_valid': 0 <= tail_span <= allowed_tail,
            'tail_rows_valid': qc['rows'] >= expected_rows}
        result.update({'verified': all(checks.values()), 'checks': checks,
            'prefix_bytes': limit, 'prefix_rows': newlines-1, 'prefix_fnv1a32': f'{value:08X}',
            'tail_rows': qc['rows']-expected_rows, 'tail_bytes': qc['bytes']-limit,
            'tail_span_ms': tail_span, 'maximum_tail_span_ms': allowed_tail})
    except (ValueError, KeyError, TypeError, OSError) as error:
        result['error'] = str(error)
    return result


def session_timing(config, qc):
    """Tidak menambahkan tanggal ke raw CSV. Waktu manual harus berasal dari catatan nyata."""
    if qc.get('calendar_column_available'):
        return {'basis': 'recorded_at', 'start_at': qc['first_recorded_at'],
            'end_at': qc['last_recorded_at'], 'uncertainty_s': 0.0,
            'reviewed': True, 'note': 'Jam perangkat; nol di sini hanya terhadap waktu recorded_at, bukan jaminan akurasi NTP.'}
    start = config.get('observed_start_at', '').strip()
    if not start:
        return {'basis': 'unavailable', 'start_at': None, 'end_at': None,
            'uncertainty_s': None, 'reviewed': False, 'note': config.get('observed_time_notes', '')}
    stamp = pd.Timestamp(start)
    if pd.isna(stamp) or stamp.tzinfo is None:
        raise ValueError('observed_start_at harus waktu dengan zona, misalnya +08:00.')
    uncertainty = config.get('observed_start_uncertainty_s')
    if isinstance(uncertainty, bool) or not isinstance(uncertainty, (int, float)) or not np.isfinite(uncertainty) or uncertainty < 0:
        raise ValueError('Isi batas ketidakpastian observed_start_uncertainty_s dari pemeriksaan nyata.')
    if config.get('recording_date') and stamp.tz_convert('Asia/Makassar').strftime('%Y-%m-%d') != config['recording_date']:
        raise ValueError('Tanggal observed_start_at berbeda dari recording_date WITA.')
    return {'basis': 'manual_observation', 'start_at': stamp.isoformat(),
        'end_at': (stamp + pd.Timedelta(seconds=qc['sample_span_s'])).isoformat(),
        'uncertainty_s': float(uncertainty),
        'reviewed': config.get('observed_time_reviewed') is True and bool(config.get('observed_time_notes', '').strip()),
        'note': config.get('observed_time_notes', '')}


def load_sync(path, data, session_id, allow_anchor_only=False):
    markers = pd.read_csv(path, dtype=str, keep_default_na=False)
    if markers.empty:
        raise ValueError(f'Isi penanda nyata pada {path}. Minimal dua anchor dan satu check terpisah.')
    if 'session_id' not in markers or not markers['session_id'].eq(session_id).all():
        raise ValueError('session_id penanda tidak cocok.')
    markers['role'] = markers['role'].str.strip().str.lower()
    marker_ms = pd.to_numeric(markers['sensor_timestamp_ms'], errors='raise')
    if not marker_ms.between(data['timestamp_ms'].iloc[0], data['timestamp_ms'].iloc[-1]).all():
        raise ValueError('Ada penanda di luar rentang sensor.')
    sync, table = fit_sync(markers)
    if sync['independent_checks'] < 1 and not allow_anchor_only:
        raise ValueError('Perlu minimal satu penanda check yang tidak dipakai fitting.')
    sync['preview_only'] = sync['independent_checks'] < 1
    if sync['preview_only']:
        sync['note'] = 'PRATINJAU: belum ada check independen. Grafik ini belum membuktikan kecocokan ketukan. Anotasi dan ekspor ditahan.'
    result = data.copy()
    result['video_time_s'] = (result['sensor_time_s'] - sync['b_sensor_seconds']) / sync['a']
    return result, sync, table


def annotation_grid(data, sync, session_id):
    """Grid lima detik pada waktu video asli; semua window memakai batas yang sama."""
    if sync.get('mapping_mode') == 'piecewise':
        from goattrack_combined import combined_grid
        return combined_grid(data, sync, session_id)
    if sync.get('preview_only'):
        raise ValueError('Sinkronisasi masih pratinjau; lengkapi check independen sebelum membuat anotasi.')
    low = max(0.0, sync['anchor_video_min_s'], float(data['video_time_s'].iloc[0]))
    high = min(sync['anchor_video_max_s'], float(data['video_time_s'].iloc[-1]))
    first = int(np.ceil((low - 1e-9) / 5))
    last = int(np.floor((high + 1e-9) / 5))
    rows = [{'session_id': session_id, 'window_id': f'W{i:06d}',
             'start_time': clock(i * 5), 'end_time': clock((i + 1) * 5),
             'label': '', 'episode_id': '', 'episode_refs': '', 'reviewed': 'False',
             'dominant_fraction': ''} for i in range(first, last)]
    return pd.DataFrame(rows, columns=GRID_COLUMNS)


def ensure_annotation_file(path, grid, context):
    path = Path(path)
    if context.get('capture_layout') == 'combined':
        from goattrack_combined import extend_annotations
        return extend_annotations(path, grid, context)
    context_path = path.with_suffix('.context.json')
    existing = pd.read_csv(path, dtype=str, keep_default_na=False) if path.exists() else pd.DataFrame()
    if len(existing):
        if not context_path.is_file() or read_json(context_path) != context:
            raise ValueError('CSV/sinkronisasi berubah sejak anotasi dibuat. Anotasi tidak ditimpa; periksa sumbernya.')
        validate_grid(existing, grid)
        return existing, False
    grid.to_csv(path, index=False)
    write_json(context_path, context)
    return grid.copy(), True


def validate_grid(annotations, grid):
    if not set(GRID_COLUMNS).issubset(annotations.columns):
        raise ValueError(f'Kolom anotasi harus memuat {GRID_COLUMNS}.')
    if len(annotations) != len(grid) or annotations['window_id'].duplicated().any():
        raise ValueError('Jumlah/identitas window anotasi berbeda dari grid; jangan menambah/menghapus baris.')
    actual = annotations.set_index('window_id').loc[grid['window_id']].reset_index()
    if not actual['session_id'].eq(grid['session_id'].to_numpy()).all():
        raise ValueError('session_id berbeda dari grid.')
    for column in ['start_time', 'end_time']:
        if not np.allclose(actual[column].map(time_seconds), grid[column].map(time_seconds), rtol=0, atol=1e-7):
            raise ValueError(f'{column} berbeda dari grid lima detik.')
        actual[column] = grid[column].to_numpy()
    return actual


def intervals_to_grid(intervals, grid):
    """Label terlama (pluralitas); seri/unknown-dominan -> AMBIGU/DROP."""
    required = ['session_id', 'start_time', 'end_time', 'label', 'episode_id', 'reviewed']
    if not set(required).issubset(intervals):
        raise ValueError(f'Interval aktivitas memerlukan kolom {required}.')
    source = intervals.copy()
    source['start_s'] = source['start_time'].map(time_seconds)
    source['end_s'] = source['end_time'].map(time_seconds)
    source['label'] = source['label'].map(canonical_label)
    source['episode_id'] = source['episode_id'].str.strip()
    source = source.sort_values('start_s').reset_index(drop=True)
    if ((source['end_s'] <= source['start_s']).any()
        or not source['label'].isin(VALID_LABELS + [EXCLUDED_LABEL]).all()
        or source['episode_id'].str.strip().eq('').any()):
        raise ValueError('Interval, kelas, atau episode_id belum sah.')
    if len(source) > 1 and (source['start_s'].to_numpy()[1:] < source['end_s'].to_numpy()[:-1] - 1e-8).any():
        raise ValueError('Interval aktivitas tumpang tindih; satu waktu hanya memiliki satu kelas acuan.')
    out = grid.copy()
    for index, row in out.iterrows():
        left, right = time_seconds(row['start_time']), time_seconds(row['end_time'])
        overlaps = np.maximum(0, np.minimum(source['end_s'], right) - np.maximum(source['start_s'], left))
        relevant = source.loc[overlaps > 1e-8].copy()
        if relevant.empty:
            continue
        if not relevant['session_id'].eq(row['session_id']).all():
            raise ValueError('session_id interval tidak cocok.')
        durations = overlaps.loc[relevant.index]
        if not np.isclose(durations.sum(), 5, rtol=0, atol=1e-6):
            continue  # Bagian yang belum diamati tidak diisi dengan tebakan.
        totals = durations.groupby(relevant['label']).sum()
        top = float(totals.max())
        winners = totals.index[np.isclose(totals.to_numpy(), top, rtol=0, atol=1e-8)].tolist()
        label = winners[0] if len(winners) == 1 else EXCLUDED_LABEL
        chosen = relevant.loc[relevant['label'].eq(label)] if label in totals.index else relevant
        episode = str(durations.loc[chosen.index].sort_values(ascending=False, kind='stable').index[0])
        episode = str(source.loc[int(episode), 'episode_id'])
        out.at[index, 'label'] = label
        out.at[index, 'episode_id'] = episode
        out.at[index, 'episode_refs'] = json.dumps(sorted(relevant['episode_id'].unique().tolist()))
        out.at[index, 'reviewed'] = str(bool(relevant['reviewed'].map(reviewed).all()))
        out.at[index, 'dominant_fraction'] = f'{top / 5:.6f}'
    return out


def load_annotations(path, grid):
    table = validate_grid(pd.read_csv(path, dtype=str, keep_default_na=False), grid)
    table['label'] = table['label'].map(canonical_label)
    table['episode_id'] = table['episode_id'].str.strip()
    bad = ~table['label'].isin(VALID_LABELS + [EXCLUDED_LABEL, ''])
    if bad.any():
        raise ValueError('Label tidak dikenal: ' + ', '.join(table.loc[bad, 'label'].unique()))
    table['start_s'] = table['start_time'].map(time_seconds)
    table['end_s'] = table['end_time'].map(time_seconds)
    table['reviewed_bool'] = table['reviewed'].map(reviewed)
    return table


def preparation_reasons(config, settings, qc, audit, sync, sync_table, annotations):
    reasons = []
    if config.get('source_kind') != 'real_field': reasons.append('Data harus rekaman lapangan nyata.')
    if not str(config.get('goat_id', '')).strip(): reasons.append('Isi goat_id yang sebenarnya.')
    if not str(config.get('device_id', '')).strip(): reasons.append('Isi device_id yang sebenarnya.')
    elif config['device_id'] != audit.get('device_id_original'):
        reasons.append('device_id konfigurasi berbeda dari META perangkat.')
    if qc.get('source_sample_span_s', qc['sample_span_s']) < settings['planned_capture_hours'] * 3600 - 5:
        reasons.append(f"Durasi CSV belum mencapai rencana {settings['planned_capture_hours']:g} jam (toleransi satu window).")
    if config.get('recording_date') and qc.get('first_recorded_at'):
        first_date = pd.Timestamp(qc['first_recorded_at']).tz_convert('Asia/Makassar').strftime('%Y-%m-%d')
        if config['recording_date'] != first_date: reasons.append('Tanggal konfigurasi berbeda dari awal CSV WITA.')
    if not audit.get('accepted'): reasons.append('META/bukti pemeriksaan komputer belum memenuhi syarat.')
    if audit.get('requires_interruption_review') and (config.get('interrupted_capture_reviewed') is not True
        or not config.get('interrupted_capture_notes', '').strip()):
        reasons.append('Tinjau rekaman terputus dan ekor sesudah checkpoint; isi interrupted_capture_reviewed serta catatannya.')
    try:
        session_timing(config, qc)
    except (ValueError, TypeError) as error:
        reasons.append(str(error))
    if config.get('qc_reviewed') is not True: reasons.append('Review QC belum dikonfirmasi di konfigurasi sesi.')
    if sync is None: reasons.append('Sinkronisasi belum tersedia.')
    else:
        if sync.get('preview_only'): reasons.append('Sinkronisasi masih pratinjau; belum dapat dipakai untuk anotasi/ekspor.')
        if sync['independent_checks'] < 1: reasons.append('Belum ada penanda check independen.')
        if sync_table['residual_video_s'].abs().max() > settings['max_sync_uncertainty_s']:
            reasons.append('Residual penanda melebihi batas; periksa pemetaan waktunya.')
    if config.get('sync_reviewed') is not True: reasons.append('Review sinkronisasi belum dikonfirmasi.')
    uncertainty = config.get('sync_uncertainty_s')
    if (isinstance(uncertainty, bool) or not isinstance(uncertainty, (int, float))
        or not np.isfinite(uncertainty) or not 0 <= uncertainty <= settings['max_sync_uncertainty_s']):
        reasons.append('Ketidakpastian sinkronisasi harus diukur dan berada dalam batas yang disepakati.')
    if annotations is None or annotations.empty:
        reasons.append('Belum ada anotasi lima detik.')
    else:
        if not annotations['reviewed_bool'].all() or annotations['label'].eq('').any():
            reasons.append('Masih ada window belum ditinjau/berlabel; gunakan AMBIGU/DROP untuk bagian yang memang tidak dapat ditentukan.')
        valid = annotations.loc[annotations['label'].isin(VALID_LABELS)]
        if valid['episode_id'].str.strip().eq('').any(): reasons.append('Isi episode_id pada window yang akan dipakai.')
        if config.get('groups_reviewed') is not True: reasons.append('Review kelompok episode belum dikonfirmasi.')
        missing = sorted(set(VALID_LABELS) - set(valid['label']))
        if missing: reasons.append('Kelas belum terdapat dalam anotasi: ' + ', '.join(missing))
    return reasons


def feature_values(window):
    """Fungsi bersama untuk fitur dataset dan integrasi backend berikutnya."""
    values = window[AXES].astype(float).copy()
    values['acc_magnitude_g'] = np.linalg.norm(values[['ax', 'ay', 'az']], axis=1)
    values['gyro_magnitude_dps'] = np.linalg.norm(values[['gx', 'gy', 'gz']], axis=1)
    result = {}
    for channel in FEATURE_CHANNELS:
        x = values[channel].to_numpy()
        result.update({f'{channel}_mean': float(x.mean()), f'{channel}_std': float(x.std(ddof=0)),
            f'{channel}_min': float(x.min()), f'{channel}_max': float(x.max()),
            f'{channel}_rms': float(np.sqrt(np.mean(x*x)))})
    return result


def build_features(data, annotations, sync, config, settings):
    if sync.get('mapping_mode') == 'piecewise':
        from goattrack_combined import combined_features
        return combined_features(data, annotations, sync, config, settings)
    records, rejected = [], []
    times = data['sensor_time_s'].to_numpy()
    expected = int(settings['window_seconds'] * settings['target_hz'])
    for row in annotations.itertuples(index=False):
        if row.label not in VALID_LABELS or not row.reviewed_bool:
            rejected.append({'window_id': row.window_id, 'reason': 'ambigu_atau_belum_ditinjau'})
            continue
        left = sync['a'] * row.start_s + sync['b_sensor_seconds']
        right = sync['a'] * row.end_s + sync['b_sensor_seconds']
        lo, hi = np.searchsorted(times, [left - 1e-9, right - 1e-9], side='left')
        window = data.iloc[lo:hi]
        reason = None
        if len(window) != expected: reason = 'jumlah_sampel_tidak_sesuai'
        elif (np.diff(window['sample_index']) != 1).any(): reason = 'nomor_sampel_terputus'
        elif np.diff(window['timestamp_ms']).max() > settings['max_window_gap_ms']: reason = 'gap_melebihi_batas'
        elif times[lo] - left > .041 or right - times[hi-1] > .081: reason = 'cakupan_waktu_kurang'
        if reason:
            rejected.append({'window_id': row.window_id, 'reason': reason})
            continue
        first = int(window['sample_index'].iloc[0]); last = int(window['sample_index'].iloc[-1])
        signal = hashlib.sha256(window[AXES].to_numpy(dtype='<f8').tobytes()
            + (window['timestamp_ms'].to_numpy(dtype='<i8') - int(window['timestamp_ms'].iloc[0])).tobytes()).hexdigest()
        references = row.episode_refs.strip() or json.dumps([row.episode_id])
        parsed_refs = json.loads(references)
        if not isinstance(parsed_refs, list) or not parsed_refs or any(not isinstance(x, str) or not x.strip() for x in parsed_refs):
            raise ValueError('episode_refs harus daftar episode yang sah.')
        if row.episode_id not in parsed_refs:
            raise ValueError('episode_id utama harus termasuk episode_refs.')
        record = {'session_id': config['session_id'], 'role': config['role'], 'goat_id': config['goat_id'],
            'device_id': config['device_id'], 'window_id': row.window_id, 'episode_id': row.episode_id,
            'episode_refs': json.dumps(sorted(set(parsed_refs))), 'window_start_s': row.start_s,
            'window_end_s': row.end_s, 'window_start_sensor_s': left, 'window_end_sensor_s': right,
            'first_sample_index': first, 'last_sample_index': last, 'n_samples': len(window),
            'label': row.label, 'window_signal_sha256': signal}
        record.update(feature_values(window))
        records.append(record)
    return pd.DataFrame(records), pd.DataFrame(rejected, columns=['window_id', 'reason'])


def export_preparation(root, config, settings, paths, qc, audit, sync, sync_table,
                       annotations, features, rejected, reasons, plots=None):
    if sync.get('preview_only'):
        raise ValueError('Ekspor ditahan: sinkronisasi masih pratinjau tanpa check independen.')
    if reasons or features.empty:
        raise ValueError('Ekspor ditahan: lengkapi pemeriksaan dan fitur terlebih dahulu.')
    if sha256_file(paths['csv_path']) != qc['source_sha256']:
        raise ValueError('CSV berubah setelah QC; jalankan ulang pemeriksaan.')
    if config.get('capture_layout') == 'combined':
        from goattrack_combined import verify_export_sources
        verify_export_sources(root, config, qc, audit, sync)
    elif qc.get('video_signature'):
        signature = qc['video_signature']
        current = paths['video_path'].stat()
        if current.st_size != signature['bytes'] or current.st_mtime_ns != signature['mtime_ns']:
            raise ValueError('Video berubah setelah sinkronisasi; periksa ulang pasangan sumber.')
    meta_path = paths['csv_path'].with_name(paths['csv_path'].stem + '_META.txt')
    if config.get('capture_layout') != 'combined' and (not meta_path.exists() or sha256_file(meta_path) != audit.get('meta_sha256')):
        raise ValueError('META berubah setelah pemeriksaan; jalankan ulang QC.')
    missing = sorted(set(VALID_LABELS) - set(features['label']))
    if missing:
        raise ValueError('Setelah QC, belum ada fitur valid untuk: ' + ', '.join(missing))
    tag = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ') + '_' + uuid.uuid4().hex[:6]
    folder = Path(root) / 'hasil' / 'preparasi' / f'{config["role"]}_{safe_session_name(config["session_id"])}_{tag}'
    folder.mkdir(parents=True, exist_ok=False)
    features.to_csv(folder / 'fitur_window.csv', index=False)
    annotations.to_csv(folder / 'anotasi_5detik.csv', index=False)
    rejected.to_csv(folder / 'window_dilewati.csv', index=False)
    sync_table.to_csv(folder / 'pemeriksaan_penanda.csv', index=False)
    timing = session_timing(config, qc)
    report = {'schema_version': 'goattrack.preparation.5class.v1', 'session_id': config['session_id'],
        'role': config['role'], 'goat_id': config['goat_id'], 'device_id': config['device_id'],
        'source_kind': 'real_field', 'labels': VALID_LABELS, 'feature_columns': FEATURE_COLUMNS,
        'parameters': settings, 'label_rule': 'durasi_terlama_per_window', 'window_time_basis': 'video_asli',
        'recording_start_at': timing['start_at'], 'recording_end_at': timing['end_at'],
        'session_timing': timing,
        'qc': qc, 'metadata': audit, 'sync': sync, 'session_config': config,
        'source_csv': str(paths['csv_path']), 'video_file': str(paths['video_path']),
        'feature_rows': len(features), 'feature_sha256': sha256_file(folder / 'fitur_window.csv'),
        'annotation_sha256': sha256_file(folder / 'anotasi_5detik.csv'),
        'ready_for_modeling': True, 'valid_window_duration_s': len(features) * 5,
        'label_counts': features['label'].value_counts().to_dict(),
        'episode_count': int(features['episode_id'].nunique())}
    report['capture_layout'] = config.get('capture_layout', 'single')
    if report['capture_layout'] == 'combined':
        report['continuous_capture'] = False
        report['window_time_basis'] = 'video_reference_combined'
        report['capture_parts'] = len(audit['sources'])
        report['video_file'] = None
        report['video_references'] = qc['video_signature']['items']
        report['label_time_note'] = 'Satu identitas dataset gabungan, pemetaan waktu per bagian internal.'
    write_json(folder / 'qc_dan_metadata.json', report)
    for name, figure in (plots or {}).items(): figure.savefig(folder / name, dpi=120, bbox_inches='tight')
    return folder


def list_exports(root):
    rows = []
    for path in sorted((Path(root) / 'hasil' / 'preparasi').glob('*/qc_dan_metadata.json')):
        value = read_json(path)
        rows.append({'folder': str(path.parent.relative_to(root)), 'role': value['role'],
            'session_id': value['session_id'], 'goat_id': value['goat_id'],
            'windows': value['feature_rows'], 'episodes': value['episode_count'],
            'ready': value.get('ready_for_modeling', False)})
    return pd.DataFrame(rows)
