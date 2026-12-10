/// Konversi waktu kalender. Database memakai UTC; tampilan memakai WITA.
class AppTime {
  static DateTime now() => DateTime.now().toUtc().add(const Duration(hours: 8));
  static DateTime wita(String utc) =>
      DateTime.parse(utc).toUtc().add(const Duration(hours: 8));
  static String date(DateTime value) =>
      '${value.year.toString().padLeft(4, '0')}-${value.month.toString().padLeft(2, '0')}-${value.day.toString().padLeft(2, '0')}';
  static String clock(DateTime value) =>
      '${value.hour.toString().padLeft(2, '0')}:${value.minute.toString().padLeft(2, '0')}';
  static String stamp(String? utc) {
    if (utc == null) return 'Belum ada data';
    final t = wita(utc);
    return '${date(t)} ${clock(t)} WITA';
  }

  static String toUtc(
    DateTime day,
    int hour,
    int minute, {
    int second = 0,
    int millisecond = 0,
  }) => DateTime.utc(
    day.year,
    day.month,
    day.day,
    hour,
    minute,
    second,
    millisecond,
  ).subtract(const Duration(hours: 8)).toIso8601String();
}
