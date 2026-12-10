import '../utils/app_time.dart';
import '../theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'edit_profil_kambing_page.dart';
import '../config/api_config.dart';
import '../services/api_service.dart';
import '../widgets/api_notice.dart';
import '../widgets/goat_avatar.dart';
import '../widgets/app_header.dart';
import '../widgets/read_only_banner.dart';
import 'home_page.dart';
import 'riwayat_penggunaan_page.dart';
import 'daftar_catatan_page.dart';
import 'tambah_catatan_page.dart';

class ProfilKambingPage extends StatefulWidget {
  final Map<String, String> kambing;

  const ProfilKambingPage({super.key, required this.kambing});

  @override
  State<ProfilKambingPage> createState() => _ProfilKambingPageState();
}

class _ProfilKambingPageState extends State<ProfilKambingPage> {
  late Map<String, String> kambing;
  List<Map<String, dynamic>> _notes = [];
  String? _error;

  @override
  void initState() {
    super.initState();
    kambing = Map<String, String>.from(widget.kambing);
    _load();
  }

  Future<void> _load() async {
    try {
      final goat = await ApiService.goat(int.parse(widget.kambing['id']!));
      final notes = await ApiService.all(
        '/api/v1/care-logs',
        query: {'goat_id': widget.kambing['id']},
      );
      if (mounted) {
        setState(() {
          kambing = goat;
          _notes = notes;
          _error = null;
        });
      }
    } catch (e) {
      if (mounted) setState(() => _error = '$e');
    }
  }

  Future<void> _addNote() async {
    if (ApiConfig.expoReadOnly) return;
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) =>
            TambahCatatanPage(initialGoatId: int.parse(kambing['id']!)),
      ),
    );
    await _load();
  }

  Future<void> bukaEditProfil() async {
    if (ApiConfig.expoReadOnly) return;
    final hasil = await Navigator.push<Map<String, String>>(
      context,
      MaterialPageRoute(
        builder: (_) => EditProfilKambingPage(kambing: kambing),
      ),
    );

    if (hasil != null && mounted) {
      setState(() {
        kambing = hasil;
      });

      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Profil kambing berhasil diperbarui')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final id = kambing['id'] ?? '-';
    final goatId = int.parse(widget.kambing['id']!);

    return Scaffold(
      appBar: AppHeader(
        title: 'Profil Kambing',
        onBack: () => Navigator.maybePop(context),
        actions: ApiConfig.expoReadOnly
            ? const []
            : [TextButton(onPressed: bukaEditProfil, child: const Text('Edit'))],
      ),
      body: SafeArea(
        top: false,
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 600),
            child: RefreshIndicator(
              onRefresh: _load,
              child: ListView(
                physics: const AlwaysScrollableScrollPhysics(),
                padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
                children: [
                  const ReadOnlyBanner(),
                  if (_error != null)
                    ApiNotice(message: _error!, onRetry: _load),
                  _identityCard(id),
                  const SizedBox(height: 12),
                  FilledButton.icon(
                    onPressed: () => Navigator.push(
                      context,
                      MaterialPageRoute(
                        builder: (_) => ActivityPage(goatId: goatId),
                      ),
                    ),
                    icon: const Icon(Icons.bar_chart_rounded, size: 20),
                    label: const Text('Lihat aktivitas'),
                  ),
                  const SizedBox(height: 16),
                  _collarCard(goatId),
                  const SizedBox(height: 16),
                  _notesCard(goatId),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _identityCard(String id) {
    final usia = kambing['usia'] ?? '';
    final ciri = kambing['ciri_fisik'] ?? '';

    return _card([
      Row(
        children: [
          GoatAvatar(goatId: id, photoVersion: kambing['photo_version']),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  kambing['nama'] ?? 'Kambing',
                  style: const TextStyle(
                    fontSize: AppType.heading,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 4),
                Text('ID kambing: $id', style: _muted),
              ],
            ),
          ),
        ],
      ),
      const Divider(height: 26, color: AppColors.border),
      Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: _InfoItem(
              label: 'Usia',
              value: usia.isEmpty ? 'Belum diketahui' : usia,
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: _InfoItem(
              label: 'Jenis kelamin',
              value: kambing['jenis_kelamin'] ?? 'Belum diisi',
            ),
          ),
        ],
      ),
      const SizedBox(height: 14),
      _InfoItem(
        label: 'Ciri fisik',
        value: ciri.isEmpty ? 'Belum diisi' : ciri,
      ),
    ]);
  }

  Widget _collarCard(int goatId) {
    final attached = (kambing['session_id'] ?? '').isNotEmpty;
    return _card([
      Wrap(
        spacing: 10,
        runSpacing: 6,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          const Text('Penggunaan collar', style: _sectionHeading),
          _ProfileBadge(
            label: kambing['status'] ?? 'Belum diketahui',
            foreground: attached ? AppColors.green : AppColors.muted,
            fill: attached ? AppColors.greenSoft : AppColors.track,
          ),
        ],
      ),
      if (attached) ...[
        const SizedBox(height: 12),
        Row(
          children: [
            const Icon(Icons.sensors_rounded, size: 20, color: AppColors.muted),
            const SizedBox(width: 10),
            Expanded(
              child: _InfoItem(
                label: 'Perangkat',
                value: kambing['perangkat'] ?? 'Belum diketahui',
              ),
            ),
          ],
        ),
      ],
      const SizedBox(height: 6),
      Align(
        alignment: Alignment.centerLeft,
        child: TextButton.icon(
          onPressed: () async {
            await Navigator.push(
              context,
              MaterialPageRoute(
                builder: (_) => RiwayatPenggunaanPage(goatId: goatId),
              ),
            );
            if (mounted) await _load();
          },
          icon: const Icon(Icons.history_rounded, size: 18),
          label: const Text('Lihat riwayat penggunaan'),
        ),
      ),
    ]);
  }

  Widget _notesCard(int goatId) {
    final recent = _notes.firstOrNull;
    return _card([
      const Text('Catatan peternak', style: _sectionHeading),
      const SizedBox(height: 10),
      if (recent == null)
        const Text('Belum ada catatan.', style: _muted)
      else
        Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            color: AppColors.surfaceSubtle,
            borderRadius: BorderRadius.circular(12),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                recent['title'] as String,
                style: const TextStyle(fontWeight: FontWeight.w600),
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                runSpacing: 6,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  _ProfileBadge(
                    label: recent['record_type'] as String,
                    foreground: recent['record_type'] == 'Kondisi'
                        ? AppColors.primary
                        : AppColors.blue,
                    fill: recent['record_type'] == 'Kondisi'
                        ? AppColors.primarySoft
                        : AppColors.blueSoft,
                  ),
                  Text(
                    AppTime.stamp(recent['event_time'] as String?),
                    style: _muted,
                  ),
                ],
              ),
            ],
          ),
        ),
      const SizedBox(height: 12),
      if (!ApiConfig.expoReadOnly)
        OutlinedButton.icon(
          onPressed: _addNote,
          icon: const Icon(Icons.add_rounded, size: 20),
          label: const Text('Tambah catatan'),
        ),
      TextButton.icon(
        onPressed: () async {
          await Navigator.push(
            context,
            MaterialPageRoute(
              builder: (_) => DaftarCatatanPage(initialGoatId: goatId),
            ),
          );
          if (mounted) await _load();
        },
        icon: const Icon(Icons.notes_rounded, size: 18),
        label: const Text('Lihat semua catatan'),
      ),
    ]);
  }

  static const _sectionHeading = TextStyle(
    fontSize: AppType.heading,
    fontWeight: FontWeight.w700,
  );
  static const _muted = TextStyle(
    fontSize: AppType.caption,
    color: AppColors.muted,
  );

  Widget _card(List<Widget> children) => Card(
    margin: EdgeInsets.zero,
    child: Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: children,
      ),
    ),
  );
}

class _ProfileBadge extends StatelessWidget {
  const _ProfileBadge({
    required this.label,
    required this.foreground,
    required this.fill,
  });

  final String label;
  final Color foreground;
  final Color fill;

  @override
  Widget build(BuildContext context) => DecoratedBox(
    decoration: BoxDecoration(
      color: fill,
      borderRadius: BorderRadius.circular(16),
    ),
    child: Padding(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
      child: Text(
        label,
        style: TextStyle(
          fontSize: AppType.caption,
          fontWeight: FontWeight.w600,
          color: foreground,
        ),
      ),
    ),
  );
}

class _InfoItem extends StatelessWidget {
  const _InfoItem({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Text(
        label,
        style: const TextStyle(
          fontSize: AppType.caption,
          color: AppColors.muted,
        ),
      ),
      const SizedBox(height: 4),
      Text(
        value,
        style: const TextStyle(
          fontSize: AppType.label,
          fontWeight: FontWeight.w600,
        ),
      ),
    ],
  );
}
