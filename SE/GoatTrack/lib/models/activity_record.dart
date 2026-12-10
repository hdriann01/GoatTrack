import '../utils/app_time.dart';

class ActivityRecord {
  const ActivityRecord({
    this.eating = 0,
    this.walking = 0,
    this.idle = 0,
    this.running = 0,
    this.fighting = 0,
    this.uploadPauseSeconds = 0,
    this.timeRange = 'Belum ada rekaman',
    this.receivedAt = 'Belum ada data',
    this.hasData = false,
  });
  final double eating, walking, idle, running, fighting;
  final double uploadPauseSeconds;
  final String timeRange, receivedAt;
  final bool hasData;
  double get total => eating + walking + idle + running + fighting;

  factory ActivityRecord.fromApi(Map<String, dynamic> data) {
    final values = {
      for (final row in data['activities'] as List)
        row['label'] as String:
            (row['duration_seconds'] as num).toDouble() / 60,
    };
    final first = data['first_window_at'] as String?;
    final last = data['last_window_at'] as String?;
    return ActivityRecord(
      eating: values['Makan/Merumput'] ?? 0,
      walking: values['Berjalan'] ?? 0,
      idle: values['Tidak Aktif'] ?? 0,
      running: values['Berlari'] ?? 0,
      fighting: values['Berkelahi'] ?? 0,
      uploadPauseSeconds:
          (data['upload_pause_seconds'] as num?)?.toDouble() ?? 0,
      hasData: data['has_data'] as bool,
      timeRange: first == null || last == null
          ? 'Belum ada rekaman'
          : '${AppTime.clock(AppTime.wita(first))}–${AppTime.clock(AppTime.wita(last))} WITA',
      receivedAt: AppTime.stamp(data['received_at'] as String?),
    );
  }
}
