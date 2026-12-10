import '../widgets/app_header.dart';
import '../widgets/goat_avatar.dart';
import '../models/care_note.dart';
import '../theme/app_theme.dart';
import 'detail_catatan_page.dart';
import 'package:flutter/material.dart';
import 'tambah_catatan_page.dart';
import '../config/api_config.dart';
import '../services/api_service.dart';
import '../services/auth_service.dart';
import '../widgets/api_notice.dart';
import '../widgets/read_only_banner.dart';

// DAFTAR CATATAN PAGE

class DaftarCatatanPage extends StatefulWidget {
  const DaftarCatatanPage({super.key, this.initialGoatId});
  final int? initialGoatId;

  @override
  State<DaftarCatatanPage> createState() => _DaftarCatatanPageState();
}

class _DaftarCatatanPageState extends State<DaftarCatatanPage> {
  static const Color orange = AppColors.primary;
  static const Color grey = AppColors.muted;

  List<Map<String, String>> daftarKambing = [
    {'id': 'all', 'nama': 'Semua kambing'},
  ];
  String kambingFilter = 'all';
  String kategoriFilter = 'Semua';
  List<Catatan> catatan = [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    kambingFilter = widget.initialGoatId?.toString() ?? 'all';
    _load();
  }

  Future<void> _load() async {
    if (!mounted) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        ApiService.goats(),
        ApiService.all('/api/v1/care-logs'),
      ]);
      final goats = (results[0] as List).cast<Map<String, String>>();
      final notes = (results[1] as List).cast<Map<String, dynamic>>();
      if (mounted) {
        setState(() {
          daftarKambing = [
            {'id': 'all', 'nama': 'Semua kambing'},
            ...goats,
          ];
          if (!daftarKambing.any((g) => g['id'] == kambingFilter)) {
            kambingFilter = 'all';
          }
          catatan = notes.map(Catatan.fromJson).toList();
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _error = '$e';
          catatan = [];
        });
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  // Catatan yang sedang dibuka detailnya.
  Catatan? catatanTerpilih;

  // FILTER CATATAN

  List<Catatan> get catatanTersaring {
    return catatan.where((item) {
      final cocokKambing =
          kambingFilter == 'all' || item.goatId.toString() == kambingFilter;

      final cocokKategori =
          kategoriFilter == 'Semua' || item.kategori == kategoriFilter;

      return cocokKambing && cocokKategori;
    }).toList()..sort((a, b) => b.tanggal.compareTo(a.tanggal));
  }

  // FORMAT TANGGAL

  String formatTanggal(DateTime tanggal) {
    const bulan = [
      'Jan',
      'Feb',
      'Mar',
      'Apr',
      'Mei',
      'Jun',
      'Jul',
      'Agu',
      'Sep',
      'Okt',
      'Nov',
      'Des',
    ];

    return '${tanggal.day} ${bulan[tanggal.month - 1]} '
        '${tanggal.year}, '
        '${tanggal.hour.toString().padLeft(2, '0')}.'
        '${tanggal.minute.toString().padLeft(2, '0')} WITA';
  }

  // TAMBAH CATATAN

  Future<void> bukaFormTambahCatatan() async {
    if (ApiConfig.expoReadOnly) return;
    final hasil = await Navigator.push<Catatan>(
      context,
      MaterialPageRoute(
        builder: (context) =>
            TambahCatatanPage(initialGoatId: int.tryParse(kambingFilter)),
      ),
    );

    if (!mounted || hasil == null) return;

    await _load();
    if (!mounted) return;

    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(
        const SnackBar(
          content: Text('Catatan berhasil ditambahkan.'),
          backgroundColor: AppColors.green,
        ),
      );
  }

  // BUKA DETAIL CATATAN

  Future<void> bukaDetailCatatan(Catatan item) async {
    try {
      final data = await ApiService.request(
        'GET',
        '/api/v1/care-logs/${item.id}',
      );
      if (mounted) setState(() => catatanTerpilih = Catatan.fromJson(data));
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text('$e')));
      }
    }
  }

  Future<void> _editNote() async {
    if (ApiConfig.expoReadOnly) return;
    final result = await Navigator.push<Catatan>(
      context,
      MaterialPageRoute(
        builder: (_) => TambahCatatanPage(initial: catatanTerpilih),
      ),
    );
    if (result != null && mounted) {
      setState(() => catatanTerpilih = result);
      await _load();
    }
  }

  Future<void> _deleteNote() async {
    if (ApiConfig.expoReadOnly) return;
    final ok = await showDialog<bool>(
      context: context,
      builder: (_) => AlertDialog(
        title: const Text('Hapus catatan ini?'),
        content: const Text('Catatan yang dihapus tidak tampil lagi.'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Batal'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Hapus'),
          ),
        ],
      ),
    );
    if (ok != true) return;
    try {
      await ApiService.request(
        'DELETE',
        '/api/v1/care-logs/${catatanTerpilih!.id}',
      );
      if (mounted) setState(() => catatanTerpilih = null);
      await _load();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text('$e')));
      }
    }
  }

  Widget _detailWithActions(Catatan selected) => DetailCatatanPage(
    catatan: selected,
    onKembali: kembaliKeDaftar,
    actions: [
      if (!ApiConfig.expoReadOnly &&
          selected.userId == AuthService.currentUser?.id) ...[
        TextButton.icon(
          onPressed: _editNote,
          icon: const Icon(Icons.edit),
          label: const Text('Ubah'),
        ),
        TextButton.icon(
          onPressed: _deleteNote,
          icon: const Icon(Icons.delete_outline),
          label: const Text('Hapus'),
        ),
      ],
    ],
  );

  // KEMBALI KE DAFTAR CATATAN

  void kembaliKeDaftar() {
    setState(() {
      catatanTerpilih = null;
    });
  }

  @override
  Widget build(BuildContext context) {
    final selected = catatanTerpilih;
    return Scaffold(
      appBar: selected == null
          ? AppHeader(
              title: 'Catatan Kambing',
              onBack: widget.initialGoatId == null
                  ? null
                  : () => Navigator.maybePop(context),
            )
          : null,
      body: SafeArea(
        top: selected != null,
        child: selected == null
            ? _halamanDaftar()
            : _detailWithActions(selected),
      ),
    );
  }

  Widget _halamanDaftar() {
    final hasil = catatanTersaring;

    return Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 600),
        child: RefreshIndicator(
          onRefresh: _load,
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
            children: [
              if (_loading) const LinearProgressIndicator(),
              const ReadOnlyBanner(),
              if (_error != null) ApiNotice(message: _error!, onRetry: _load),
              if (!ApiConfig.expoReadOnly) ...[
                FilledButton.icon(
                  onPressed: bukaFormTambahCatatan,
                  icon: const Icon(Icons.add_rounded, size: 20),
                  label: const Text('Tambah catatan'),
                ),
                const SizedBox(height: 16),
              ],
              _panelFilter(),
              const SizedBox(height: 16),
              if (!_loading && _error == null && hasil.isEmpty)
                _emptyState()
              else if (hasil.isNotEmpty) ...[
                Text(
                  '${hasil.length} catatan',
                  style: const TextStyle(
                    fontSize: AppType.caption,
                    color: grey,
                  ),
                ),
                const SizedBox(height: 8),
                for (final item in hasil)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: _CatatanCard(
                      item: item,
                      tanggal: formatTanggal(item.tanggal),
                      onTap: () => bukaDetailCatatan(item),
                    ),
                  ),
              ],
            ],
          ),
        ),
      ),
    );
  }

  Widget _panelFilter() {
    final selectedGoat = daftarKambing.any((g) => g['id'] == kambingFilter)
        ? kambingFilter
        : 'all';
    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            DropdownButtonFormField<String>(
              key: ValueKey(selectedGoat),
              initialValue: selectedGoat,
              borderRadius: AppTheme.menuRadius,
              isExpanded: true,
              icon: const Icon(Icons.keyboard_arrow_down_rounded, color: grey),
              decoration: const InputDecoration(
                labelText: 'Kambing',
                contentPadding: EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 12,
                ),
              ),
              items: [
                for (final goat in daftarKambing)
                  DropdownMenuItem(
                    value: goat['id'],
                    child: Text(
                      goat['nama']!,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
              ],
              onChanged: _loading
                  ? null
                  : (value) {
                      if (value != null) setState(() => kambingFilter = value);
                    },
            ),
            const SizedBox(height: 12),
            const Text(
              'Kategori',
              style: TextStyle(
                fontSize: AppType.label,
                fontWeight: FontWeight.w600,
              ),
            ),
            const SizedBox(height: 4),
            Wrap(
              spacing: 8,
              runSpacing: 2,
              children: [
                for (final kategori in ['Semua', 'Kondisi', 'Pemeliharaan'])
                  ChoiceChip(
                    label: Text(kategori),
                    selected: kategoriFilter == kategori,
                    showCheckmark: false,
                    selectedColor: AppColors.primarySoft,
                    backgroundColor: AppColors.surface,
                    side: BorderSide(
                      color: kategoriFilter == kategori
                          ? AppColors.primarySoft
                          : AppColors.border,
                    ),
                    shape: const StadiumBorder(),
                    labelStyle: TextStyle(
                      color: kategoriFilter == kategori ? orange : grey,
                      fontWeight: FontWeight.w600,
                      fontSize: AppType.caption,
                    ),
                    onSelected: (_) =>
                        setState(() => kategoriFilter = kategori),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _emptyState() {
    final filtered = kambingFilter != 'all' || kategoriFilter != 'Semua';
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 24),
      child: Column(
        children: [
          const Icon(Icons.note_alt_outlined, size: 32, color: grey),
          const SizedBox(height: 8),
          Text(
            filtered
                ? 'Tidak ada catatan untuk filter ini'
                : 'Belum ada catatan',
            textAlign: TextAlign.center,
            style: const TextStyle(
              fontSize: AppType.label,
              fontWeight: FontWeight.w700,
            ),
          ),
          const SizedBox(height: 4),
          Text(
            filtered
                ? 'Ubah pilihan kambing atau kategori.'
                : (ApiConfig.expoReadOnly
                      ? 'Belum ada catatan pemeliharaan atau kondisi.'
                      : 'Gunakan Tambah catatan untuk mencatat kondisi atau pemeliharaan.'),
            textAlign: TextAlign.center,
            style: const TextStyle(fontSize: AppType.caption, color: grey),
          ),
        ],
      ),
    );
  }
}

class _CatatanCard extends StatelessWidget {
  const _CatatanCard({
    required this.item,
    required this.tanggal,
    required this.onTap,
  });

  final Catatan item;
  final String tanggal;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final kondisi = item.kategori == 'Kondisi';
    final description = item.deskripsi.trim();
    return Card(
      margin: EdgeInsets.zero,
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      item.judul,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        fontWeight: FontWeight.w700,
                        fontSize: AppType.body,
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  const Icon(
                    Icons.chevron_right_rounded,
                    color: AppColors.muted,
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                runSpacing: 6,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  DecoratedBox(
                    decoration: BoxDecoration(
                      color: kondisi
                          ? AppColors.primarySoft
                          : AppColors.blueSoft,
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 8,
                        vertical: 3,
                      ),
                      child: Text(
                        item.kategori,
                        style: TextStyle(
                          fontSize: AppType.caption,
                          fontWeight: FontWeight.w600,
                          color: kondisi ? AppColors.primary : AppColors.blue,
                        ),
                      ),
                    ),
                  ),
                  GoatAvatar(
                    goatId: '${item.goatId}',
                    photoVersion: item.photoVersion,
                    width: 24,
                    height: 24,
                    circular: true,
                  ),
                  Text(
                    item.kambing,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      fontSize: AppType.caption,
                      color: AppColors.muted,
                    ),
                  ),
                ],
              ),
              if (description.isNotEmpty && description != '-') ...[
                const SizedBox(height: 8),
                Text(
                  description,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: AppType.label,
                    color: AppColors.muted,
                  ),
                ),
              ],
              const SizedBox(height: 10),
              Row(
                children: [
                  const Icon(
                    Icons.schedule_rounded,
                    size: 16,
                    color: AppColors.muted,
                  ),
                  const SizedBox(width: 6),
                  Flexible(
                    child: Text(
                      tanggal,
                      style: const TextStyle(
                        fontSize: AppType.caption,
                        color: AppColors.muted,
                      ),
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
