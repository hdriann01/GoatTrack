import '../utils/app_time.dart';
import '../theme/app_theme.dart';
import 'package:flutter/material.dart';
import '../config/api_config.dart';
import '../services/api_service.dart';
import '../widgets/api_notice.dart';
import '../widgets/goat_avatar.dart';
import '../widgets/read_only_banner.dart';

class CatatPenggunaanCollarPage extends StatefulWidget {
  const CatatPenggunaanCollarPage({super.key, this.deviceId});
  final String? deviceId;
  @override
  State<CatatPenggunaanCollarPage> createState() =>
      _CatatPenggunaanCollarPageState();
}

class _CatatPenggunaanCollarPageState extends State<CatatPenggunaanCollarPage> {
  List<Map<String, String>> _goats = [];
  List<Map<String, dynamic>> _devices = [];
  String? _goatId, _deviceId;
  bool _loading = true, _saving = false;
  String? _error;
  DateTime? _start;
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        ApiService.goats(),
        ApiService.all('/api/v1/devices'),
      ]);
      final goats = (results[0] as List).cast<Map<String, String>>();
      final devices = (results[1] as List)
          .cast<Map<String, dynamic>>()
          .where((d) => d['status'] == 'Active' && d['active_session'] == null)
          .toList();
      if (mounted) {
        setState(() {
          _goats = goats;
          _devices = devices;
          _goatId = goats.firstOrNull?['id'];
          _deviceId =
              devices
                      .where((d) => d['id'] == widget.deviceId)
                      .firstOrNull?['id']
                  as String? ??
              devices.firstOrNull?['id'] as String?;
        });
      }
    } catch (e) {
      if (mounted) setState(() => _error = '$e');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _pickStart() async {
    final initial = _start ?? AppTime.now();
    final date = await showDatePicker(
      context: context,
      initialDate: initial,
      firstDate: DateTime(2020),
      lastDate: DateTime(2100, 12, 31),
    );
    if (date == null || !mounted) return;
    final time = await showTimePicker(
      context: context,
      initialTime: TimeOfDay.fromDateTime(initial),
    );
    if (time == null || !mounted) return;
    final now = AppTime.now();
    final sameMinute =
        AppTime.date(date) == AppTime.date(now) &&
        time == TimeOfDay.fromDateTime(now);
    final value = sameMinute
        ? now
        : DateTime.utc(date.year, date.month, date.day, time.hour, time.minute);
    setState(() => _start = value);
  }

  Future<void> _save() async {
    if (ApiConfig.expoReadOnly ||
        _goatId == null ||
        _deviceId == null ||
        _saving) {
      return;
    }
    final start = _start ?? AppTime.now();
    setState(() => _saving = true);
    try {
      final row = await ApiService.request(
        'POST',
        '/api/v1/sessions',
        body: {
          'goat_id': int.parse(_goatId!),
          'device_id': _deviceId,
          'start_time': AppTime.toUtc(
            start,
            start.hour,
            start.minute,
            second: start.second,
            millisecond: start.millisecond,
          ),
        },
      );
      if (mounted) Navigator.pop(context, row);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text('$e')));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final start = _start ?? AppTime.now();
    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(title: const Text('Pasang Collar')),
      body: ListView(
        padding: const EdgeInsets.all(18),
        children: [
          if (_loading) const LinearProgressIndicator(),
          const ReadOnlyBanner(),
          if (_error != null) ApiNotice(message: _error!, onRetry: _load),
          if (!_loading && _goats.isEmpty)
            const ApiNotice(
              message:
                  'Tambahkan kambing melalui menu Kambing terlebih dahulu.',
            ),
          if (!_loading && _devices.isEmpty)
            const ApiNotice(
              message:
                  'Belum ada collar aktif yang tersedia. Hubungi tim jika collar belum terdaftar, atau selesaikan penggunaan collar yang masih dipakai.',
            ),
          const Text(
            'Kambing pemakai collar',
            style: TextStyle(fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 8),
          DropdownButtonFormField<String>(
            initialValue: _goatId,
            isExpanded: true,
            borderRadius: AppTheme.menuRadius,
            key: ValueKey('goat_$_goatId'),
            decoration: const InputDecoration(border: OutlineInputBorder()),
            items: _goats
                .map(
                  (g) => DropdownMenuItem(
                    value: g['id'],
                    child: Row(
                      children: [
                        GoatAvatar(
                          goatId: g['id'],
                          photoVersion: g['photo_version'],
                          width: 30,
                          height: 30,
                          circular: true,
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            '${g['nama']} (ID ${g['id']})',
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                      ],
                    ),
                  ),
                )
                .toList(),
            onChanged: ApiConfig.expoReadOnly || _saving
                ? null
                : (v) => setState(() => _goatId = v),
          ),
          const SizedBox(height: 18),
          const Text(
            'Pilih collar',
            style: TextStyle(fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 8),
          DropdownButtonFormField<String>(
            initialValue: _deviceId,
            borderRadius: AppTheme.menuRadius,
            key: ValueKey('device_$_deviceId'),
            decoration: const InputDecoration(border: OutlineInputBorder()),
            items: _devices
                .map(
                  (d) => DropdownMenuItem<String>(
                    value: d['id'] as String,
                    child: Text(d['id'] as String),
                  ),
                )
                .toList(),
            onChanged: ApiConfig.expoReadOnly || _saving
                ? null
                : (v) => setState(() => _deviceId = v),
          ),
          const SizedBox(height: 18),
          Card(
            child: ListTile(
              title: const Text('Waktu pemasangan (WITA)'),
              subtitle: Text('${AppTime.date(start)} ${AppTime.clock(start)}'),
              trailing: const Icon(Icons.edit_calendar),
              onTap: ApiConfig.expoReadOnly || _saving ? null : _pickStart,
            ),
          ),
          const SizedBox(height: 18),
          FilledButton.icon(
            onPressed:
                ApiConfig.expoReadOnly ||
                    _loading ||
                    _saving ||
                    _goatId == null ||
                    _deviceId == null
                ? null
                : _save,
            icon: const Icon(Icons.save_outlined),
            label: Text(_saving ? 'Menyimpan...' : 'Simpan pemasangan'),
            style: FilledButton.styleFrom(
              backgroundColor: AppColors.primary,
              padding: const EdgeInsets.all(16),
            ),
          ),
          const SizedBox(height: 14),
          const Text(
            'Sesuaikan dengan waktu collar benar-benar dipasang. Catatan ini tidak menyalakan atau mematikan perangkat.',
            style: TextStyle(color: AppColors.muted),
          ),
        ],
      ),
    );
  }
}
