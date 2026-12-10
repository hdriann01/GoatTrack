import '../widgets/app_header.dart';
import '../utils/app_time.dart';
import '../theme/app_theme.dart';
import 'package:flutter/material.dart';
import '../config/api_config.dart';
import '../services/api_service.dart';
import '../widgets/api_notice.dart';
import '../widgets/goat_avatar.dart';
import '../widgets/read_only_banner.dart';
import 'catat_penggunaan_collar_page.dart';
import 'profil_kambing_page.dart';
import 'riwayat_penggunaan_page.dart';

class InformasiSmartCollarPage extends StatefulWidget {
  const InformasiSmartCollarPage({super.key});
  @override
  State<InformasiSmartCollarPage> createState() =>
      _InformasiSmartCollarPageState();
}

class _InformasiSmartCollarPageState extends State<InformasiSmartCollarPage> {
  List<Map<String, dynamic>> _devices = [];
  String? _selectedId, _error;
  bool _loading = true;
  Map<String, dynamic>? get _device =>
      _devices.where((d) => d['id'] == _selectedId).firstOrNull;
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    if (!mounted) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final rows = await ApiService.all('/api/v1/devices');
      if (mounted) {
        setState(() {
          _devices = rows;
          if (!rows.any((d) => d['id'] == _selectedId)) {
            _selectedId = rows.firstOrNull?['id'] as String?;
          }
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _error = '$e';
          _devices = [];
        });
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _record() async {
    if (ApiConfig.expoReadOnly) return;
    final result = await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => CatatPenggunaanCollarPage(deviceId: _selectedId),
      ),
    );
    if (result != null) await _load();
  }

  Future<void> _profile(int id) async {
    try {
      final goat = await ApiService.goat(id);
      if (!mounted) return;
      await Navigator.push(
        context,
        MaterialPageRoute(builder: (_) => ProfilKambingPage(kambing: goat)),
      );
      await _load();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text('$e')));
      }
    }
  }

  Widget _card(List<Widget> children) => Card(
    color: AppColors.surface,
    margin: const EdgeInsets.only(bottom: 16),
    child: Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: children,
      ),
    ),
  );

  Widget _deviceCard(Map<String, dynamic> device) {
    final (status, color, background) = switch (device['status']) {
      'Active' => ('Aktif', AppColors.green, AppColors.greenSoft),
      'Maintenance' => (
        'Dalam perawatan',
        AppColors.primary,
        AppColors.primarySoft,
      ),
      _ => ('Nonaktif', AppColors.muted, AppColors.track),
    };
    return _card([
      DropdownButtonFormField<String>(
        key: ValueKey(_selectedId),
        initialValue: _selectedId,
        isExpanded: true,
        borderRadius: AppTheme.menuRadius,
        icon: const Icon(Icons.keyboard_arrow_down_rounded),
        decoration: const InputDecoration(
          labelText: 'Pilih collar',
          prefixIcon: Icon(Icons.sensors_rounded, color: AppColors.primary),
        ),
        items: [
          for (final row in _devices)
            DropdownMenuItem<String>(
              value: row['id'] as String,
              child: Text(
                row['id'] as String,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(fontWeight: FontWeight.w600),
              ),
            ),
        ],
        onChanged: (value) => setState(() => _selectedId = value),
      ),
      const SizedBox(height: 14),
      Wrap(
        spacing: 8,
        runSpacing: 4,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          const Text(
            'Status collar',
            style: TextStyle(fontSize: AppType.caption, color: AppColors.muted),
          ),
          _StatusPill(label: status, color: color, background: background),
        ],
      ),
      if (device['status'] != 'Active')
        const Padding(
          padding: EdgeInsets.only(top: 12),
          child: Text(
            'Collar ini belum dapat dipasang. Hubungi tim GoatTrack.',
            style: TextStyle(color: AppColors.muted, fontSize: AppType.label),
          ),
        ),
    ]);
  }

  Future<void> _history() async {
    final deviceId = _selectedId;
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => RiwayatPenggunaanPage(deviceId: deviceId),
      ),
    );
    await _load();
  }

  Widget _usageCard(Map<String, dynamic>? session, {required bool canAttach}) {
    return _card([
      Wrap(
        spacing: 10,
        runSpacing: 6,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          const Text(
            'Penggunaan collar',
            style: TextStyle(
              fontSize: AppType.heading,
              fontWeight: FontWeight.w700,
            ),
          ),
          if (session == null)
            const _StatusPill(
              label: 'Belum dipasang',
              color: AppColors.muted,
              background: AppColors.track,
            )
          else
            const _StatusPill(
              label: 'Terpasang',
              color: AppColors.green,
              background: AppColors.greenSoft,
            ),
        ],
      ),
      const SizedBox(height: 14),
      if (session == null) ...[
        if (!ApiConfig.expoReadOnly)
          SizedBox(
            width: double.infinity,
            child: FilledButton.icon(
              onPressed: canAttach ? _record : null,
              icon: const Icon(Icons.link_rounded),
              label: const Text('Pasangkan ke kambing'),
            ),
          ),
      ] else ...[
        Material(
          color: AppColors.surfaceSubtle,
          borderRadius: BorderRadius.circular(12),
          child: ListTile(
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(12),
            ),
            contentPadding: const EdgeInsets.symmetric(
              horizontal: 10,
              vertical: 4,
            ),
            leading: SizedBox(
              width: 42,
              height: 46,
              child: GoatAvatar(
                goatId: '${session['goat_id']}',
                photoVersion: session['photo_version'] as String?,
              ),
            ),
            title: Text(
              session['goat_name'] as String,
              style: const TextStyle(fontWeight: FontWeight.w700),
            ),
            subtitle: Text(
              'Dipasang ${AppTime.stamp(session['start_time'])}',
              style: const TextStyle(
                color: AppColors.muted,
                fontSize: AppType.caption,
              ),
            ),
            trailing: const Icon(
              Icons.chevron_right_rounded,
              color: AppColors.muted,
            ),
            onTap: () => _profile(session['goat_id'] as int),
          ),
        ),
        if (!ApiConfig.expoReadOnly) ...[
          const SizedBox(height: 12),
          SizedBox(
            width: double.infinity,
            child: OutlinedButton.icon(
              onPressed: () async {
                if (await closeCollarSession(context, session) && mounted) {
                  await _load();
                }
              },
              icon: const Icon(Icons.link_off_rounded),
              label: const Text('Selesaikan penggunaan'),
            ),
          ),
        ],
      ],
      const SizedBox(height: 8),
      SizedBox(
        width: double.infinity,
        child: TextButton.icon(
          onPressed: _history,
          icon: const Icon(Icons.history_rounded),
          label: const Text('Lihat riwayat penggunaan'),
        ),
      ),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final device = _device;
    final session = device?['active_session'] as Map<String, dynamic>?;
    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: const AppHeader(title: 'Informasi Smart Collar'),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 600),
          child: RefreshIndicator(
            onRefresh: _load,
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.all(16),
              children: [
                if (_loading) const LinearProgressIndicator(),
                const ReadOnlyBanner(),
                if (_error != null) ApiNotice(message: _error!, onRetry: _load),
                if (!_loading && _error == null && device == null)
                  const ApiNotice(
                    message:
                        'Belum ada collar terdaftar. Hubungi tim GoatTrack untuk menyiapkan collar, lalu perbarui daftar ini.',
                  ),
                if (device != null) ...[
                  _deviceCard(device),
                  _usageCard(session, canAttach: device['status'] == 'Active'),
                  _card([
                    Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Padding(
                          padding: EdgeInsets.only(top: 2),
                          child: Icon(
                            Icons.schedule_rounded,
                            color: AppColors.muted,
                            size: 22,
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text(
                                'Data terakhir diterima',
                                style: TextStyle(fontWeight: FontWeight.w700),
                              ),
                              const SizedBox(height: 4),
                              Text(
                                AppTime.stamp(
                                  device['last_received_at'] as String?,
                                ),
                                style: const TextStyle(color: AppColors.muted),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ]),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _StatusPill extends StatelessWidget {
  const _StatusPill({
    required this.label,
    required this.color,
    required this.background,
  });

  final String label;
  final Color color;
  final Color background;

  @override
  Widget build(BuildContext context) => DecoratedBox(
    decoration: BoxDecoration(
      color: background,
      borderRadius: BorderRadius.circular(16),
    ),
    child: Padding(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
      child: Text(
        label,
        style: TextStyle(
          color: color,
          fontSize: AppType.caption,
          fontWeight: FontWeight.w600,
        ),
      ),
    ),
  );
}
