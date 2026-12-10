import '../utils/app_time.dart';
import '../theme/app_theme.dart';
import 'package:flutter/material.dart';
import '../config/api_config.dart';
import '../services/api_service.dart';
import '../widgets/api_notice.dart';
import '../widgets/goat_avatar.dart';
import '../widgets/read_only_banner.dart';

Future<bool> closeCollarSession(
  BuildContext context,
  Map<String, dynamic> session,
) async {
  if (ApiConfig.expoReadOnly) return false;
  final now = AppTime.now();
  final day = await showDatePicker(
    context: context,
    initialDate: now,
    firstDate: DateTime(2020),
    lastDate: DateTime(2100, 12, 31),
    helpText: 'Tanggal collar dilepas (WITA)',
  );
  if (day == null || !context.mounted) return false;
  final clock = await showTimePicker(
    context: context,
    initialTime: TimeOfDay.fromDateTime(now),
    helpText: 'Jam collar dilepas (WITA)',
  );
  if (clock == null || !context.mounted) return false;
  final pickedAt = AppTime.now();
  final sameMinute =
      AppTime.date(day) == AppTime.date(pickedAt) &&
      clock == TimeOfDay.fromDateTime(pickedAt);
  final end = AppTime.toUtc(
    day,
    clock.hour,
    clock.minute,
    second: sameMinute ? pickedAt.second : 0,
    millisecond: sameMinute ? pickedAt.millisecond : 0,
  );
  final ok = await showDialog<bool>(
    context: context,
    builder: (_) => AlertDialog(
      title: const Text('Selesaikan penggunaan collar?'),
      content: Text(
        'Kambing: ${session['goat_name']}\nWaktu pelepasan: ${AppTime.stamp(end)}',
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context, false),
          child: const Text('Batal'),
        ),
        FilledButton(
          onPressed: () => Navigator.pop(context, true),
          child: const Text('Selesaikan'),
        ),
      ],
    ),
  );
  if (ok != true) return false;
  try {
    await ApiService.request(
      'POST',
      '/api/v1/sessions/${session['id']}/close',
      body: {'end_time': end},
    );
    return true;
  } catch (e) {
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
    }
    return false;
  }
}

class RiwayatPenggunaanPage extends StatefulWidget {
  const RiwayatPenggunaanPage({super.key, this.goatId, this.deviceId});
  final int? goatId;
  final String? deviceId;
  @override
  State<RiwayatPenggunaanPage> createState() => _RiwayatPenggunaanPageState();
}

class _RiwayatPenggunaanPageState extends State<RiwayatPenggunaanPage> {
  List<Map<String, dynamic>> _rows = [];
  bool _loading = true;
  String? _error;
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
      final rows = await ApiService.all(
        '/api/v1/sessions',
        query: {'goat_id': widget.goatId, 'device_id': widget.deviceId},
      );
      if (mounted) setState(() => _rows = rows);
    } catch (e) {
      if (mounted) {
        setState(() {
          _error = '$e';
          _rows = [];
        });
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: AppColors.background,
    appBar: AppBar(
      title: const Text('Riwayat penggunaan collar'),
      actions: [
        IconButton(onPressed: _load, icon: const Icon(Icons.refresh_rounded)),
      ],
    ),
    body: ListView(
      padding: const EdgeInsets.all(16),
      children: [
        if (_loading) const LinearProgressIndicator(),
        const ReadOnlyBanner(),
        if (_error != null) ApiNotice(message: _error!, onRetry: _load),
        if (!_loading && _error == null && _rows.isEmpty)
          const ApiNotice(message: 'Belum ada catatan penggunaan collar.'),
        for (final row in _rows)
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      GoatAvatar(
                        goatId: '${row['goat_id']}',
                        photoVersion: row['photo_version'] as String?,
                        width: 34,
                        height: 34,
                        circular: true,
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          '${row['goat_name']} · ${row['device_id']}',
                          style: const TextStyle(fontWeight: FontWeight.bold),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Text('Dipasang: ${AppTime.stamp(row['start_time'])}'),
                  Text(
                    'Dilepas: ${row['end_time'] == null ? 'Masih digunakan' : AppTime.stamp(row['end_time'])}',
                  ),
                  if (!ApiConfig.expoReadOnly && row['status'] == 'Active')
                    TextButton(
                      onPressed: () async {
                        if (await closeCollarSession(context, row) && mounted) {
                          await _load();
                        }
                      },
                      child: const Text('Selesaikan penggunaan'),
                    ),
                ],
              ),
            ),
          ),
      ],
    ),
  );
}
