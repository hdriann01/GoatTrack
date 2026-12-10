"""Grafik kedua notebook. Membaca hasil yang tersedia tanpa mengubah data atau melatih model."""
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator, PercentFormatter

MODEL_COLORS = {
    'Random Forest': '#2563EB', 'Decision Tree': '#C2410C',
    'SVM RBF': '#0F766E', 'KNN': '#7C3AED',
}
TRAIN_COLOR = '#2563EB'
TEST_COLOR = '#C2410C'
PURGE_COLOR = '#CBD5E1'
METRIC_NAMES = {
    'accuracy': 'Accuracy', 'balanced_accuracy': 'Balanced accuracy',
    'macro_precision': 'Macro-precision', 'macro_recall': 'Macro-recall',
    'macro_f1': 'Macro-F1', 'classification_mAP': 'mAP klasifikasi',
    'fighting_precision': 'Precision Berkelahi', 'fighting_recall': 'Recall Berkelahi',
}


def _counts(frame, labels):
    return frame['label'].value_counts().reindex(labels, fill_value=0)


def _finish(fig, note=None):
    if note:
        fig.supxlabel(note, fontsize=9, color='#475569')
    return fig


def _count_axis(axis):
    axis.xaxis.set_major_locator(MaxNLocator(integer=True))
    axis.set_axisbelow(True)
    axis.grid(axis='x', alpha=.18)


def _horizontal_counts(axis, counts, title, color=TRAIN_COLOR):
    bars = axis.barh(counts.index.astype(str), counts.to_numpy(), color=color, height=.6)
    axis.bar_label(bars, padding=4, fmt='%d', fontsize=9)
    axis.invert_yaxis()
    axis.set(title=title, xlabel='Jumlah')
    axis.set_xlim(0, max(float(counts.max()) * 1.22, 1))
    _count_axis(axis)


def _heatmap(axis, values, rows, columns, title, *, percent=False, integer=False):
    matrix = np.asarray(values, dtype=float)
    finite = matrix[np.isfinite(matrix)]
    upper = 1 if percent else max(float(finite.max()) if len(finite) else 0, 1)
    im = axis.imshow(np.ma.masked_invalid(matrix), cmap='Blues', vmin=0, vmax=upper, aspect='auto')
    axis.set_xticks(range(len(columns)), columns, rotation=25, ha='right')
    axis.set_yticks(range(len(rows)), rows)
    axis.set_title(title, pad=12)
    for i in range(len(rows)):
        for j in range(len(columns)):
            v = matrix[i, j]
            label = '-' if not np.isfinite(v) else (f'{v:.0%}' if percent else (f'{v:.0f}' if integer else f'{v:.2f}'))
            axis.text(j, i, label, ha='center', va='center', fontsize=9,
                      color='white' if np.isfinite(v) and v > upper * .55 else '#0F172A')
    return im


def _metric_panel(axis, frame, metrics, title):
    y = np.arange(len(frame))
    palette = ['#2563EB', '#C2410C', '#0F766E']
    width = .72 / len(metrics)
    for number, metric in enumerate(metrics):
        values = pd.to_numeric(frame[metric], errors='coerce').to_numpy(float)
        positions = y + (number - (len(metrics) - 1) / 2) * width
        valid = np.isfinite(values)
        bars = axis.barh(positions[valid], values[valid], height=width * .9,
                         color=palette[number % len(palette)], label=METRIC_NAMES[metric])
        axis.bar_label(bars, labels=[f'{v:.1%}' for v in values[valid]], padding=3, fontsize=8)
        for position in positions[~valid]:
            axis.text(.02, position, 'tidak dihitung', fontsize=8, va='center', color='#64748B')
    axis.set_yticks(y, frame['model'].astype(str))
    axis.set_ylim(len(frame) - .5, -.5)  # Sisakan baris untuk metrik yang tidak tersedia.
    axis.set(title=title, xlim=(0, 1.18), xlabel='Nilai (0 sampai 1)')
    axis.set_xticks(np.linspace(0, 1, 6))  # Ruang kanan hanya untuk label, bukan skor > 1.
    axis.xaxis.set_major_formatter(PercentFormatter(1))
    axis.set_axisbelow(True)
    axis.grid(axis='x', alpha=.18)
    axis.legend(loc='upper center', bbox_to_anchor=(.5, -.22), ncol=len(metrics), fontsize=8, frameon=False)


def plot_dataset_split(train, test, manifest, labels):
    counts = pd.DataFrame({'Train': _counts(train, labels), 'Test': _counts(test, labels)})
    fig, axis = plt.subplots(figsize=(11, 5.6), constrained_layout=True)
    x = np.arange(len(labels))
    for offset, name, color in [(-.18, 'Train', TRAIN_COLOR), (.18, 'Test', TEST_COLOR)]:
        bars = axis.bar(x+offset, counts[name], width=.33, label=name, color=color)
        axis.bar_label(bars, padding=3, fmt='%d', fontsize=10)
    axis.set_xticks(x, labels, rotation=12, ha='right')
    axis.set(title='Jumlah potongan 5 detik untuk train dan test', ylabel='Jumlah potongan (window)',
             ylim=(0, max(float(counts.to_numpy().max())*1.2, 1)))
    axis.yaxis.set_major_locator(MaxNLocator(integer=True))
    axis.grid(axis='y', alpha=.15); axis.set_axisbelow(True)
    axis.legend(frameon=False, ncol=2, loc='upper right')
    purge = int(manifest['split'].eq('purged').sum())
    return _finish(fig, f'Train: {len(train):,} | Test: {len(test):,} | Dikeluarkan karena terlalu dekat (purge): {purge:,}')


def plot_validation_split(train, manifest, groups_per_class, labels):
    counts = manifest.groupby(['fold', 'split']).size().unstack(fill_value=0)
    counts = counts.reindex(columns=['train', 'validation'], fill_value=0)
    if (counts.sum(axis=1) > len(train)).any():
        raise ValueError('Jumlah window fold melebihi train.')
    fig, axis = plt.subplots(figsize=(10, 5), constrained_layout=True)
    x = np.arange(len(counts))
    for offset, column, name, color in [(-.18, 'train', 'Latihan dalam fold', TRAIN_COLOR),
                                        (.18, 'validation', 'Validasi dalam fold', TEST_COLOR)]:
        bars = axis.bar(x+offset, counts[column], width=.33, label=name, color=color)
        axis.bar_label(bars, padding=3, fmt='%d', fontsize=10)
    axis.set_xticks(x, [f'Fold {number}' for number in counts.index])
    axis.set(title='Jumlah data latihan dan validasi pada tiap fold', ylabel='Jumlah potongan 5 detik',
             ylim=(0, max(float(counts.to_numpy().max())*1.22, 1)))
    axis.yaxis.set_major_locator(MaxNLocator(integer=True))
    axis.grid(axis='y', alpha=.15); axis.set_axisbelow(True)
    axis.legend(frameon=False, ncol=2, loc='upper right')
    return _finish(fig, 'Fold dibuat hanya dari bagian train. Data test akhir tetap terpisah.')


def plot_cv_comparison(summary):
    return _grouped_scores(summary, ['accuracy', 'balanced_accuracy', 'macro_f1'],
        'Perbandingan empat model - VALIDASI',
        'Semakin tinggi semakin baik. Ini rata-rata validasi, bukan hasil test akhir.')


def plot_fighting_cv(summary, settings):
    fig, axis = plt.subplots(figsize=(10, 4.8), constrained_layout=True)
    _metric_panel(axis, summary, ['fighting_precision', 'fighting_recall'], 'Precision dan recall Berkelahi - validasi train')
    for setting, name, color in [('minimum_fighting_precision', 'Batas precision', TRAIN_COLOR),
                                  ('minimum_fighting_recall', 'Batas recall', TEST_COLOR)]:
        value = settings.get(setting)
        if value is not None:
            axis.axvline(value, color=color, linestyle='--', linewidth=1.2, label=f'{name}: {value:.0%}')
    axis.legend(loc='upper center', bbox_to_anchor=(.5, -.22), ncol=2, frameon=False, fontsize=8)
    return _finish(fig, 'Skor kelas langka mudah berubah ketika jumlah kejadian sedikit. Batas diambil dari konfigurasi sebelum eksperimen.')


def plot_tree_importance(models, feature_columns, model_names):
    available = {key: model for key, model in models.items() if hasattr(model, 'feature_importances_')}
    if not available:
        return None
    fig, axes = plt.subplots(1, len(available), figsize=(8 * len(available), 5), constrained_layout=True)
    for axis, (key, model) in zip(np.atleast_1d(axes), available.items()):
        values = pd.Series(model.feature_importances_, index=feature_columns).sort_values().tail(10)
        axis.barh(values.index, values, color=MODEL_COLORS.get(model_names[key], TRAIN_COLOR))
        axis.set(title=model_names[key] + ' - 10 fitur teratas', xlabel='Kepentingan internal model')
        axis.grid(axis='x', alpha=.18)
    fig.suptitle('Fitur penting dari model pohon yang dilatih pada train', fontsize=15, weight='bold')
    return _finish(fig, 'Input model tetap 40 fitur. Kepentingan internal bukan bukti sebab-akibat; SVM dan KNN tidak memiliki ukuran bawaan yang sama.')


def plot_test_support(test, labels):
    counts = _counts(test, labels)
    fig, axis = plt.subplots(figsize=(10, 4), constrained_layout=True)
    _horizontal_counts(axis, counts, 'Dukungan tiap kelas pada test internal',
                       [TEST_COLOR if value < 5 else TRAIN_COLOR for value in counts])
    axis.set_xlabel('Jumlah window test')
    return _finish(fig, 'Oranye = kurang dari 5 window (penanda visual, bukan aturan kelulusan). Satu kesalahan sangat memengaruhi skor kelas kecil.')


def plot_test_comparison(metrics, selected_key):
    frame = metrics.copy()
    frame['model'] = [name + (' *' if key == selected_key else '')
                      for name, key in zip(frame['model'], frame['model_key'])]
    return _grouped_scores(frame, ['accuracy', 'balanced_accuracy', 'macro_f1'],
        'Perbandingan model - TEST internal',
        '* Model yang dipilih sebelumnya melalui validasi; hasil test tidak memilih ulang model.')


def plot_confusion_matrices(per_model, labels, model_names, *, normalized=False):
    fig, axes = plt.subplots(2, 2, figsize=(15, 12), constrained_layout=True)
    for axis, (key, details) in zip(axes.flat, per_model.items()):
        matrix = details['confusion_matrix'].reindex(index=labels, columns=labels).to_numpy(float)
        if normalized:
            totals = matrix.sum(axis=1, keepdims=True)
            matrix = np.divide(matrix, totals, out=np.full_like(matrix, np.nan), where=totals != 0)
        im = _heatmap(axis, matrix, labels, labels, model_names[key], percent=normalized, integer=not normalized)
        axis.set(xlabel='Prediksi model', ylabel='Label aktual dari video')
        bar = fig.colorbar(im, ax=axis, shrink=.75)
        bar.set_label('Proporsi tiap label aktual' if normalized else 'Jumlah window')
        if normalized:
            bar.ax.yaxis.set_major_formatter(PercentFormatter(1))
    kind = 'persentase per baris' if normalized else 'jumlah window'
    fig.suptitle('Confusion matrix test internal - ' + kind, fontsize=16, weight='bold')
    return _finish(fig, 'Baris = label aktual; kolom = prediksi. Diagonal adalah jawaban benar. Persentase tidak menggantikan jumlah dukungan kelas.')


def plot_per_class_scores(per_model, labels, model_names):
    keys = list(per_model)
    counts = per_model[keys[0]]['per_class'].reindex(labels)['support']
    columns = [f'{label}\n(n={int(counts[label])})' for label in labels]
    matrix = np.array([per_model[key]['per_class'].reindex(labels)['f1-score'] for key in keys], dtype=float)
    fig, axis = plt.subplots(figsize=(11, 5), constrained_layout=True)
    im = _heatmap(axis, matrix, [model_names[key] for key in keys], columns, 'F1 setiap aktivitas pada test')
    im.set_clim(0, 1)
    fig.colorbar(im, ax=axis, label='F1 (0 sampai 1)', shrink=.8)
    return _finish(fig, 'n = jumlah potongan aktual. Warna lebih gelap menunjukkan F1 lebih tinggi.')


def plot_test_durations(per_model, labels, model_names, window_seconds, selected_key=None):
    key = selected_key if selected_key is not None else next(iter(per_model))
    predictions = per_model[key]['predictions']
    counts = pd.DataFrame({
        'Aktual video': predictions['label'].value_counts().reindex(labels, fill_value=0),
        'Prediksi model': predictions['label_prediksi'].value_counts().reindex(labels, fill_value=0)}) * window_seconds
    fig, axis = plt.subplots(figsize=(11, 5.5), constrained_layout=True)
    x = np.arange(len(labels))
    for offset, name, color in [(-.18, 'Aktual video', TRAIN_COLOR), (.18, 'Prediksi model', TEST_COLOR)]:
        bars = axis.bar(x+offset, counts[name], width=.33, label=name, color=color)
        axis.bar_label(bars, padding=3, fmt='%d', fontsize=9)
    axis.set_xticks(x, labels, rotation=12, ha='right')
    axis.set(title='Durasi aktual dan prediksi - '+model_names[key], ylabel='Detik pada window test',
             ylim=(0, max(float(counts.to_numpy().max())*1.2, 1)))
    axis.legend(frameon=False, ncol=2)
    axis.grid(axis='y', alpha=.15); axis.set_axisbelow(True)
    return _finish(fig, f'Hanya {len(predictions)*window_seconds:g} detik window test; bukan seluruh rekaman. Durasi sama belum berarti setiap prediksi benar.')


def plot_capture_qc(data, target_hz, max_gap_ms):
    intervals = np.diff(data['timestamp_ms'].to_numpy())
    target_ms = 1000 / target_hz
    fig, axes = plt.subplots(1, 2, figsize=(14, 4.6), constrained_layout=True)
    axes[0].hist(intervals, bins=np.linspace(0, max(float(intervals.max()), target_ms * 2) + 1, 65),
                 color=TRAIN_COLOR, edgecolor='white', linewidth=.4)
    axes[0].axvline(target_ms, color=TEST_COLOR, linestyle='--', label=f'Target {target_ms:g} ms')
    axes[0].axvline(max_gap_ms, color='#7C3AED', linestyle=':', label=f'Batas QC {max_gap_ms:g} ms')
    axes[0].set_yscale('log')
    axes[0].set(title='Distribusi seluruh interval sampling', xlabel='Interval antarsampel (ms)', ylabel='Jumlah interval (skala log)')
    axes[0].legend(fontsize=8, frameon=False)
    large = intervals > max_gap_ms
    hours = data['sensor_time_s'].to_numpy()[1:] / 3600
    if large.any():
        axes[1].scatter(hours[large], intervals[large], s=12, color=TEST_COLOR, alpha=.65)
    else:
        axes[1].text(.5, .5, 'Tidak ada interval di atas batas QC', transform=axes[1].transAxes, ha='center')
    axes[1].axhline(max_gap_ms, color='#64748B', linestyle='--', linewidth=1)
    axes[1].set(title=f'Lokasi {int(large.sum()):,} interval di atas batas QC',
                xlabel='Waktu sensor pada CSV (jam)', ylabel='Interval (ms)')
    fig.suptitle('Kualitas waktu sampling - seluruh sampel diperiksa', fontsize=15, weight='bold')
    return _finish(fig, 'Grafik hanya menampilkan pemeriksaan. Tidak ada sampel dihapus, diisi, atau diubah; status META asli tetap dipertahankan.')


def plot_sync_residuals(table, limit_s):
    fig, axis = plt.subplots(figsize=(12, 4), constrained_layout=True)
    values = pd.to_numeric(table['residual_video_s']).to_numpy(float)
    positions = np.arange(len(table))
    for role, color in [('anchor', TRAIN_COLOR), ('check', TEST_COLOR)]:
        mask = table['role'].str.strip().str.lower().eq(role).to_numpy()
        axis.scatter(positions[mask], values[mask], color=color, s=65, label=role, zorder=3)
    for position, value in zip(positions, values):
        axis.annotate(f'{value:.4g} s', (position, value), xytext=(5, 9), textcoords='offset points', fontsize=9)
    axis.axhline(0, color='#CBD5E1', linewidth=1)
    for sign in [-1, 1]:
        axis.axhline(sign * limit_s, color='#B91C1C', linestyle='--', linewidth=1,
                     label=f'Batas +/- {limit_s:g} s' if sign == 1 else None)
    axis.set_xticks(positions, table['marker_id'].astype(str), rotation=15, ha='right')
    extent = max(float(np.abs(values).max()), limit_s, .01) * 1.5
    axis.set_ylim(-extent, extent)
    axis.set(xlabel='Penanda pada berkas sinkronisasi', ylabel='Residual waktu video (detik)',
             title='Residual penanda terhadap pemetaan waktu')
    axis.legend(loc='upper left', bbox_to_anchor=(1.01, 1), frameon=False, fontsize=9)
    return _finish(fig, 'Anchor digunakan untuk fitting. Residual kecil dan role check belum membuktikan ketelitian atau independensi penanda; review nyata tetap diperlukan.')


def plot_annotation_summary(annotations, labels):
    categories = list(labels) + ['AMBIGU/DROP']
    values = annotations['label'].replace('', 'BELUM BERLABEL')
    if values.eq('BELUM BERLABEL').any():
        categories.append('BELUM BERLABEL')
    counts = values.value_counts().reindex(categories, fill_value=0)
    fig, axis = plt.subplots(figsize=(10, 5), constrained_layout=True)
    colors = [TRAIN_COLOR if name in labels else '#94A3B8' for name in categories]
    _horizontal_counts(axis, counts, 'Jumlah anotasi tiap aktivitas', colors)
    axis.set_xlabel('Jumlah potongan 5 detik')
    reviewed = int(annotations['reviewed_bool'].sum())
    return _finish(fig, f'Sudah ditinjau: {reviewed:,} dari {len(annotations):,} window. Jumlah ini belum melalui QC window.')


def plot_annotation_timeline(annotations, labels):
    categories = list(labels) + ['AMBIGU/DROP', 'BELUM BERLABEL']
    palette = ['#2563EB', '#0F766E', '#64748B', '#C2410C', '#7C3AED', '#CBD5E1', '#F59E0B']
    fig, axis = plt.subplots(figsize=(15, 4.8), constrained_layout=True)
    merged = []
    for row in annotations.sort_values('start_s').itertuples(index=False):
        label = row.label or 'BELUM BERLABEL'
        if merged and merged[-1][2] == label and abs(merged[-1][1] - row.start_s) < 1e-7:
            merged[-1][1] = row.end_s
        else:
            merged.append([row.start_s, row.end_s, label])
    for number, (label, color) in enumerate(zip(categories, palette)):
        spans = [(start / 3600, (end-start) / 3600) for start, end, value in merged if value == label]
        if spans:
            axis.broken_barh(spans, (number-.32, .64), facecolors=color)
    axis.set_yticks(range(len(categories)), categories)
    axis.invert_yaxis()
    axis.set(title='Sebaran label sepanjang waktu video acuan', xlabel='Waktu video acuan (jam)', ylabel='Label anotasi')
    axis.grid(axis='x', alpha=.2)
    return _finish(fig, 'Batang menunjukkan label anotasi, bukan prediksi model. Window 5 detik dapat tampak sangat tipis pada rekaman panjang.')


def plot_preparation_features(annotations, features, rejected, labels, window_seconds):
    accepted = _counts(features, labels) if len(features) else pd.Series(0, index=labels)
    reasons = rejected['reason'].value_counts() if len(rejected) else pd.Series(dtype=int)
    names = {'jumlah_sampel_tidak_sesuai': 'Jumlah sampel tidak sesuai',
             'ambigu_atau_belum_ditinjau': 'Ambigu / belum ditinjau',
             'cakupan_waktu_kurang': 'Cakupan waktu kurang',
             'gap_melebihi_batas': 'Jeda melebihi batas',
             'nomor_sampel_terputus': 'Nomor sampel terputus'}
    fig, axes = plt.subplots(1, 2, figsize=(14, 5), constrained_layout=True)
    _horizontal_counts(axes[0], accepted, 'Potongan yang diterima per aktivitas')
    axes[0].set_xlabel('Jumlah window valid')
    if len(reasons):
        reasons.index = [names.get(value, value) for value in reasons.index]
        _horizontal_counts(axes[1], reasons, 'Alasan potongan dilewati', TEST_COLOR)
        axes[1].set_xlabel('Jumlah window dilewati')
    else:
        axes[1].text(.5, .5, 'Tidak ada potongan dilewati', ha='center', transform=axes[1].transAxes)
        axes[1].set_title('Alasan potongan dilewati')
    return _finish(fig, f'Diterima: {len(features):,} | Dilewati: {len(rejected):,} | Durasi window valid: {len(features)*window_seconds:g} detik')


def _grouped_scores(frame, metrics, title, note):
    fig, axis = plt.subplots(figsize=(11, 6), constrained_layout=True)
    x = np.arange(len(frame))
    colors = [TRAIN_COLOR, '#F59E0B', '#0F766E']
    width = .23
    for number, metric in enumerate(metrics):
        values = pd.to_numeric(frame[metric], errors='coerce').to_numpy(float)
        positions = x+(number-(len(metrics)-1)/2)*width
        valid = np.isfinite(values)
        bars = axis.bar(positions[valid], values[valid], width=width*.94,
                        label=METRIC_NAMES[metric], color=colors[number])
        axis.bar_label(bars, labels=[f'{value:.1%}' for value in values[valid]], padding=3, fontsize=9)
        for position in positions[~valid]:
            axis.text(position, .03, '-', ha='center', fontsize=12)
    display_names = []
    for name in frame['model'].astype(str):
        if name.startswith('Acuan kelas'):
            name = 'Acuan kelas\nterbanyak'
        else:
            name = name.replace('Random Forest', 'Random\nForest').replace('Decision Tree', 'Decision\nTree')
        display_names.append(name)
    axis.set_xticks(x, display_names)
    axis.set(title=title, ylabel='Nilai', ylim=(0, 1.17))
    axis.set_yticks(np.linspace(0, 1, 6))
    axis.yaxis.set_major_formatter(PercentFormatter(1))
    axis.legend(loc='upper center', bbox_to_anchor=(.5, -.14), ncol=len(metrics), frameon=False, fontsize=10)
    axis.grid(axis='y', alpha=.15); axis.set_axisbelow(True)
    return _finish(fig, note)


def plot_additional_scores(frame, scope):
    return _grouped_scores(frame, ['macro_precision', 'macro_recall', 'classification_mAP'],
        'Precision, recall, dan mAP - '+scope,
        'Nilai tidak tersedia ditandai -. Angka rinci juga tersedia pada tabel.')


def plot_confusion_matrix(details, labels, name, normalized=False):
    matrix = details['confusion_matrix'].reindex(index=labels, columns=labels).to_numpy(float)
    if normalized:
        totals = matrix.sum(axis=1, keepdims=True)
        matrix = np.divide(matrix, totals, out=np.full_like(matrix, np.nan), where=totals != 0)
    fig, axis = plt.subplots(figsize=(8, 6.5), constrained_layout=True)
    im = _heatmap(axis, matrix, labels, labels, name+' - hasil test', percent=normalized, integer=not normalized)
    axis.set(xlabel='Aktivitas hasil prediksi', ylabel='Aktivitas aktual dari video')
    fig.colorbar(im, ax=axis, label='Proporsi per baris' if normalized else 'Jumlah window', shrink=.8)
    return _finish(fig, 'Baris = aktual; kolom = prediksi. Angka pada diagonal menunjukkan prediksi benar.')
