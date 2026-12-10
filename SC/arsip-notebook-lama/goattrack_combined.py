"""One public dataset identity with internal capture boundaries and piecewise clocks."""
from pathlib import Path
import json
import numpy as np
import pandas as pd

from goattrack_core import AXES, fit_sync, time_seconds
from goattrack_dataset import (read_json, write_json, sha256_file, load_capture,
    audit_metadata, mp4_duration, annotation_grid, validate_grid, GRID_COLUMNS)


def resolve(root, value):
    path = Path(value)
    return path.resolve() if path.is_absolute() else (Path(root)/path).resolve()


def profile(root, config):
    p = read_json(resolve(root, config['combined_profile_path']))
    if p.get('session_id') != config['session_id'] or len({b['block_id'] for b in p['blocks']}) != len(p['blocks']):
        raise ValueError('Identitas gabungan atau block_id tidak sesuai.')
    manifest = read_json(resolve(root, p['manifest_path']))
    if manifest.get('schema_version') != 'goattrack.concatenated_sensor.v1':
        raise ValueError('Laporan gabungan tidak dikenal.')
    if len(p['blocks']) != len(manifest['segments']):
        raise ValueError('Jumlah bagian internal berbeda dari laporan gabungan.')
    for block, segment in zip(p['blocks'], manifest['segments']):
        block['segment'] = segment
    return p, manifest


def load_paths(root, config):
    p, _ = profile(root, config)
    csv_path = resolve(root, config['csv_path'])
    if not csv_path.is_file():
        raise FileNotFoundError(csv_path)
    return {'csv_path': csv_path, 'video_path': None, 'root': Path(root).resolve(),
            'combined_profile_path': resolve(root, config['combined_profile_path'])}


def audit_combined(root, config, data, qc, settings, destination):
    p, manifest = profile(root, config)
    if sha256_file(resolve(root, config['csv_path'])) != manifest['merged_sha256']:
        raise ValueError('CSV gabungan tidak cocok dengan laporan penggabungan.')
    cursor = 0
    checks = []
    for block in p['blocks']:
        segment = block['segment']; source = resolve(root, segment['source_csv'])
        raw, source_qc, _ = load_capture(source, settings)
        if source_qc['source_sha256'] != segment['source_sha256']:
            raise ValueError('CSV sumber berubah: '+str(source))
        n = len(raw); part = data.iloc[cursor:cursor+n]
        if (n != segment['rows'] or segment['merged_first_sample_index'] != cursor+1
            or segment['merged_last_sample_index'] != cursor+n
            or not np.array_equal(part['timestamp_ms'].to_numpy(), raw['timestamp_ms'].to_numpy()+segment['timestamp_offset_ms'])
            or not np.array_equal(part[AXES].to_numpy(), raw[AXES].to_numpy())):
            raise ValueError('Isi/batas gabungan berbeda dari sumber.')
        evidence = Path(destination).with_name(Path(destination).stem+'_'+block['block_id']+'.json')
        audit = audit_metadata(source, source_qc, evidence)
        checks.append({'block_id': block['block_id'], 'csv_path': str(source),
            'meta_path': str(source.with_name(source.stem+'_META.txt')), 'qc': source_qc, 'audit': audit,
            'merged_first_sample_index':segment['merged_first_sample_index'],
            'merged_last_sample_index':segment['merged_last_sample_index']})
        cursor += n
    if cursor != len(data) or cursor != manifest['rows']:
        raise ValueError('Jumlah gabungan berbeda dari seluruh sumber.')
    ids = {r['audit'].get('device_id_original') for r in checks}
    accepted = all(r['audit']['accepted'] for r in checks)
    result = {'schema_version': 'goattrack.combined_verification.v1', 'accepted': accepted,
        'computer_verified': all(r['audit']['computer_verified'] for r in checks),
        'device_verified': all(r['audit']['device_verified'] for r in checks),
        'device_state_original': ' / '.join(str(r['audit'].get('device_state_original')) for r in checks),
        'device_id_original': next(iter(ids)) if len(ids)==1 else None,
        'requires_interruption_review': any(r['audit'].get('requires_interruption_review') for r in checks),
        'verification_basis': 'source_metadata_and_exact_concatenation', 'sources': checks,
        'manifest_path': str(resolve(root, p['manifest_path'])),
        'manifest_sha256': sha256_file(resolve(root, p['manifest_path'])),
        'csv_sha256': qc['source_sha256'], 'continuous_capture': False}
    qc['capture_layout'] = 'combined'
    qc['source_sample_span_s'] = manifest['sum_source_sample_spans_s']
    qc['capture_boundaries_ms'] = [b['segment']['merged_first_timestamp_ms'] for b in p['blocks'][1:]]
    write_json(destination, result)
    return result


def video_signature(root, block):
    offset = block.get('video_offset_s')
    if (isinstance(offset,bool) or not isinstance(offset,(int,float))
        or not np.isfinite(offset) or offset < 0 or abs(offset/5-round(offset/5))>1e-8):
        raise ValueError('video_offset_s harus nonnegatif pada batas kelipatan 5 detik.')
    value = str(block.get('video_path', '')).strip()
    if value:
        path = resolve(root, value)
        if not path.is_file():
            raise FileNotFoundError(path)
        stat = path.stat()
        return {'block_id': block['block_id'], 'basis': 'local_file', 'path': str(path),
            'bytes': stat.st_size, 'mtime_ns': stat.st_mtime_ns, 'duration_s': mp4_duration(path),
            'video_offset_s': float(block['video_offset_s'])}
    duration = block.get('manual_video_duration_s')
    if (block.get('manual_video_reviewed') is not True or isinstance(duration, bool)
        or not isinstance(duration, (int,float)) or not np.isfinite(duration) or duration <= 0
        or not str(block.get('manual_video_reference','')).strip()):
        raise ValueError('Isi durasi, referensi video terpisah, dan konfirmasi tinjau manual untuk '+block['block_id'])
    return {'block_id': block['block_id'], 'basis': 'user_report_external_video',
        'reference': block['manual_video_reference'], 'duration_s': float(duration),
        'video_offset_s': float(block['video_offset_s']), 'inspected_by_program': False}


def load_combined_sync(root, config, data, marker_path):
    p, _ = profile(root, config)
    markers = pd.read_csv(marker_path, dtype=str, keep_default_na=False)
    if 'block_id' not in markers or not markers['session_id'].eq(config['session_id']).all():
        raise ValueError('Penanda gabungan memerlukan session_id yang sama dan kolom block_id.')
    if not set(markers['block_id']).issubset({b['block_id'] for b in p['blocks']}):
        raise ValueError('block_id penanda tidak dikenal.')
    models, tables, signatures, pending = [], [], [], []
    video_times = np.full(len(data), np.nan)
    for block in p['blocks']:
        block_id = block['block_id']; segment = block['segment']
        try:
            signature = video_signature(root, block)
            signatures.append(signature)
            selected = markers.loc[markers.block_id.eq(block_id)].copy()
            selected['role'] = selected['role'].str.strip().str.lower()
            if selected.empty or selected[['sensor_timestamp_ms','video_time_s']].eq('').any().any():
                raise ValueError('Pasangan penanda belum lengkap.')
            ms = pd.to_numeric(selected.sensor_timestamp_ms, errors='raise')
            vt = pd.to_numeric(selected.video_time_s, errors='raise')
            offset = float(block['video_offset_s'])
            if not ms.between(segment['merged_first_timestamp_ms'], segment['merged_last_timestamp_ms']).all():
                raise ValueError('Timestamp penanda di luar bagian internalnya.')
            if not vt.between(offset, offset+signature['duration_s']).all():
                raise ValueError('Waktu penanda melampaui video acuan.')
            sync, table = fit_sync(selected)
            if sync['independent_checks'] < 1:
                raise ValueError('Perlu minimal satu check terpisah untuk bagian ini.')
            first = segment['merged_first_sample_index']-1; last = segment['merged_last_sample_index']
            video_times[first:last] = (data['sensor_time_s'].iloc[first:last].to_numpy()-sync['b_sensor_seconds'])/sync['a']
            models.append({**sync, 'block_id': block_id, 'first_row': first, 'last_row': last,
                'video_offset_s': offset, 'video_limit_s': offset+signature['duration_s']})
            table['block_id'] = block_id; tables.append(table)
        except (ValueError, OSError) as error:
            pending.append({'block_id': block_id, 'reason': str(error)})
    # Global video intervals must never overlap, even if clocks were fitted separately.
    intervals = sorted((m['anchor_video_min_s'],m['anchor_video_max_s']) for m in models)
    if any(left[1] > right[0] for left,right in zip(intervals,intervals[1:])):
        raise ValueError('Cakupan waktu video antarbagian tumpang tindih.')
    video_ranges = sorted((s['video_offset_s'],s['video_offset_s']+s['duration_s']) for s in signatures)
    if any(left[1] > right[0]+1e-7 for left,right in zip(video_ranges,video_ranges[1:])):
        raise ValueError('Offset video acuan saling tumpang tindih.')
    result = data.copy(); result['video_time_s'] = video_times
    sync = {'mapping_mode':'piecewise', 'parts':models, 'pending':pending,
        'preview_only':bool(pending), 'independent_checks':sum(m['independent_checks'] for m in models),
        'anchor_video_min_s':min((m['anchor_video_min_s'] for m in models),default=0),
        'anchor_video_max_s':max((m['anchor_video_max_s'] for m in models),default=0),
        'max_independent_residual_s':max((m['max_independent_residual_s'] or 0 for m in models),default=None),
        'profile_sha256':sha256_file(resolve(root,config['combined_profile_path']))}
    signature = {'capture_layout':'combined', 'items':signatures}
    table = pd.concat(tables,ignore_index=True) if tables else pd.DataFrame(columns=['marker_id','video_time_s','residual_video_s','role','block_id'])
    return result, sync, table, signature


def combined_grid(data, sync, session_id):
    if sync.get('preview_only') or not sync.get('parts'):
        raise ValueError('Penanda/video gabungan belum lengkap; anotasi lama dipertahankan.')
    pieces = []
    for part in sync['parts']:
        frame = data.iloc[part['first_row']:part['last_row']]
        pieces.append(annotation_grid(frame, part, session_id))
    grid = pd.concat(pieces,ignore_index=True).sort_values('window_id').reset_index(drop=True)
    if grid['window_id'].duplicated().any():
        raise ValueError('Grid bagian internal tumpang tindih.')
    return grid


def extend_annotations(path, grid, context):
    path = Path(path)
    existing = pd.read_csv(path,dtype=str,keep_default_na=False)
    if existing.window_id.duplicated().any() or not set(existing.window_id).issubset(set(grid.window_id)):
        raise ValueError('Grid baru mengubah cakupan anotasi lama; label tidak ditimpa.')
    expected = grid.set_index('window_id')
    for row in existing.itertuples(index=False):
        match = expected.loc[row.window_id]
        if row.session_id != context['session_id'] or any(abs(time_seconds(getattr(row,c))-time_seconds(match[c]))>1e-7 for c in ['start_time','end_time']):
            raise ValueError('Waktu/identitas anotasi lama berubah; periksa sebelum melanjutkan.')
    ctx_path = path.with_suffix('.context.json')
    if ctx_path.exists():
        old = read_json(ctx_path)
        if old['source_csv_sha256'] != context['source_csv_sha256']:
            raise ValueError('Sumber gabungan berubah; anotasi tidak ditimpa.')
        old_sigs = {v['block_id']:v for v in old.get('video_signature',{}).get('items',[])}
        new_sigs = {v['block_id']:v for v in context['video_signature']['items']}
        if any(new_sigs.get(key)!=value for key,value in old_sigs.items()):
            raise ValueError('Video acuan/offset lama berubah; anotasi perlu ditinjau sebelum dipindahkan.')
    added = grid.loc[~grid.window_id.isin(existing.window_id)].copy()
    for column in existing.columns:
        if column not in added: added[column] = ''
    result = pd.concat([existing,added[existing.columns]],ignore_index=True).sort_values('window_id').reset_index(drop=True)
    validate_grid(result,grid)
    if len(added): result.to_csv(path,index=False)
    write_json(ctx_path,context)
    return result,False


def combined_features(data, annotations, sync, config, settings):
    from goattrack_dataset import build_features
    if sync.get('preview_only'):
        raise ValueError('Pemetaan gabungan belum lengkap.')
    pieces, rejects, assigned, episode_blocks = [], [], set(), {}
    for part in sync['parts']:
        frame = data.iloc[part['first_row']:part['last_row']]
        grid = annotation_grid(frame,part,config['session_id'])
        chosen = annotations.loc[annotations.window_id.isin(grid.window_id)]
        assigned.update(chosen.window_id)
        for row in chosen.itertuples(index=False):
            refs = json.loads(row.episode_refs) if str(row.episode_refs).strip() else [row.episode_id]
            for ref in filter(None,refs):
                if ref in episode_blocks and episode_blocks[ref] != part['block_id']:
                    raise ValueError('ID episode digunakan kembali melewati batas alat dimatikan: '+ref)
                episode_blocks[ref] = part['block_id']
        # Only this capture's samples enter each window, even at an adjacent join.
        features, rejected = build_features(frame,chosen,part,config,settings)
        pieces.append(features); rejects.append(rejected)
    outside = annotations.loc[~annotations.window_id.isin(assigned),'window_id']
    rejects.append(pd.DataFrame({'window_id':outside,'reason':'melintasi_atau_di_luar_batas_rekaman'}))
    return pd.concat(pieces,ignore_index=True), pd.concat(rejects,ignore_index=True)


def verify_export_sources(root,config,qc,audit,sync):
    p,_ = profile(root,config)
    if sha256_file(resolve(root,p['manifest_path'])) != audit['manifest_sha256']:
        raise ValueError('Laporan gabungan berubah setelah QC.')
    if sha256_file(resolve(root,config['combined_profile_path'])) != sync['profile_sha256']:
        raise ValueError('Pengaturan pemetaan berubah; jalankan ulang tahap 4-7.')
    for source in audit['sources']:
        if (sha256_file(source['csv_path']) != source['qc']['source_sha256'] or
            sha256_file(source['meta_path']) != source['audit'].get('meta_sha256')):
            raise ValueError('CSV/META sumber berubah setelah QC.')
    signatures = [video_signature(root,block) for block in p['blocks']]
    if qc.get('video_signature') != {'capture_layout':'combined','items':signatures}:
        raise ValueError('Video atau konfirmasi video terpisah berubah; jalankan ulang sinkronisasi.')
