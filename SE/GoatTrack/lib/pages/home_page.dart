import '../widgets/app_header.dart';
import '../utils/app_time.dart';
import '../theme/app_theme.dart';
import '../models/activity_record.dart';
import 'package:flutter/material.dart';
import 'package:flutter_svg/flutter_svg.dart';
import 'package:kambingku/config/api_config.dart';
import 'package:kambingku/services/auth_service.dart';
import '../services/api_service.dart';
import '../widgets/api_notice.dart';
import '../widgets/goat_avatar.dart';
import '../widgets/read_only_banner.dart';
import 'login_page.dart';
import 'daftar_kambing_page.dart';
import 'informasi_smart_collar_page.dart';
import 'daftar_catatan_page.dart';

// Warna

const _months = [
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

String _formatDate(DateTime d) => '${d.day} ${_months[d.month - 1]} ${d.year}';

String _formatDuration(double minutes) {
  final seconds = (minutes * 60).round();
  final hours = seconds ~/ 3600;
  final mins = (seconds % 3600) ~/ 60;
  final secs = seconds % 60;
  return [
    if (hours > 0) '$hours jam',
    if (mins > 0) '$mins menit',
    if (secs > 0 || seconds == 0) '$secs detik',
  ].join(' ');
}

// Icon kepala kambing

class GoatIcon extends StatelessWidget {
  const GoatIcon({super.key, this.size = 24, required this.color});

  final double size;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return SvgPicture.asset(
      'assets/icons/goat.svg',
      width: size,
      height: size,
      colorFilter: ColorFilter.mode(color, BlendMode.srcIn),
      errorBuilder: (context, error, stackTrace) {
        debugPrint('GoatIcon gagal dimuat: $error');
        return Icon(Icons.pets_outlined, size: size, color: color);
      },
    );
  }
}

// Halaman utama + bottom navigation

class HomePage extends StatefulWidget {
  const HomePage({super.key});

  @override
  State<HomePage> createState() => _HomePageState();
}

class _HomePageState extends State<HomePage> {
  int _tab = 0;
  final _tabVersions = [0, 0, 0, 0];
  bool _showingLogin = false;

  @override
  void initState() {
    super.initState();
    ApiService.onSessionExpired = _showLogin;
  }

  @override
  void dispose() {
    ApiService.onSessionExpired = null;
    super.dispose();
  }

  void _showLogin() {
    if (!mounted || _showingLogin) return;
    _showingLogin = true;
    Navigator.of(context).pushAndRemoveUntil(
      MaterialPageRoute(builder: (_) => const LoginPage()),
      (_) => false,
    );
  }

  static const _tabs = [
    _TabData(
      'Dashboard',
      Icons.space_dashboard_outlined,
      Icons.space_dashboard_rounded,
    ),
    _TabData('Kambing', Icons.pets_outlined, Icons.pets_outlined, isGoat: true),
    _TabData('Perangkat', Icons.sensors_rounded, Icons.sensors_rounded),
    _TabData('Catatan', Icons.edit_note_rounded, Icons.edit_note_rounded),
  ];

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.background,

      body: SafeArea(
        child: IndexedStack(
          index: _tab,
          children: [
            DashboardTab(key: ValueKey('dashboard_${_tabVersions[0]}')),

            // Menu Kambing
            DaftarKambingPage(key: ValueKey('goats_${_tabVersions[1]}')),

            // Menu Perangkat
            InformasiSmartCollarPage(
              key: ValueKey('devices_${_tabVersions[2]}'),
            ),

            // Menu Catatan
            DaftarCatatanPage(key: ValueKey('notes_${_tabVersions[3]}')),
          ],
        ),
      ),

      // NAVIGASI BAWAH
      bottomNavigationBar: DecoratedBox(
        decoration: const BoxDecoration(
          color: AppColors.surface,
          border: Border(top: BorderSide(color: AppColors.border)),
        ),
        child: SafeArea(
          top: false,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
            child: Row(
              children: [
                for (var i = 0; i < _tabs.length; i++)
                  Expanded(
                    child: _NavButton(
                      data: _tabs[i],
                      selected: i == _tab,
                      onTap: () {
                        setState(() {
                          _tab = i;
                          _tabVersions[i]++;
                        });
                      },
                    ),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

// Data navigasi

class _TabData {
  const _TabData(this.label, this.icon, this.activeIcon, {this.isGoat = false});

  final String label;
  final IconData icon;
  final IconData activeIcon;
  final bool isGoat;
}

// Tombol navigasi

class _NavButton extends StatelessWidget {
  const _NavButton({
    required this.data,
    required this.selected,
    required this.onTap,
  });

  final _TabData data;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final color = selected ? AppColors.primary : AppColors.muted;

    return Center(
      heightFactor: 1,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(12),
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 200),
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 7),
          decoration: BoxDecoration(
            color: selected ? AppColors.primarySoft : Colors.transparent,
            borderRadius: BorderRadius.circular(12),
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (data.isGoat)
                SvgPicture.asset(
                  'assets/icons/goat_nav.svg',
                  width: 24,
                  height: 24,
                  colorFilter: ColorFilter.mode(color, BlendMode.srcIn),
                )
              else
                Icon(
                  selected ? data.activeIcon : data.icon,
                  size: 22,
                  color: color,
                ),
              const SizedBox(height: 3),
              Text(
                data.label,
                maxLines: 1,
                softWrap: false,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: AppType.caption,
                  fontWeight: selected ? FontWeight.w600 : FontWeight.w500,
                  color: color,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

// Tab Dashboard: Aktivitas Kambing (Dilengkapi API)

class DashboardTab extends StatefulWidget {
  const DashboardTab({super.key, this.initialGoatId});
  final int? initialGoatId;

  @override
  State<DashboardTab> createState() => _DashboardTabState();
}

class _DashboardTabState extends State<DashboardTab> {
  int? _goatId;
  DateTime _date = AppTime.now();
  bool _loading = false;
  bool _loggingOut = false;
  String? _error;
  int _requestId = 0;
  List<Map<String, String>> _goats = [];
  ActivityRecord _record = const ActivityRecord();

  @override
  void initState() {
    super.initState();
    _goatId = widget.initialGoatId;
    _fetchData();
  }

  Future<bool> _fetchData() async {
    final requestId = ++_requestId;
    if (!mounted) return false;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final goats = await ApiService.goats();
      if (!mounted || requestId != _requestId) return false;
      final selected =
          goats.where((g) => int.parse(g['id']!) == _goatId).firstOrNull ??
          goats.firstOrNull;
      if (selected == null) {
        setState(() {
          _goats = goats;
          _goatId = null;
          _record = const ActivityRecord();
        });
        return true;
      }
      final id = int.parse(selected['id']!);
      final data = await ApiService.request(
        'GET',
        '/api/v1/activity-summary',
        query: {'goat_id': id, 'date': AppTime.date(_date)},
      );
      if (!mounted || requestId != _requestId) return false;
      setState(() {
        _goats = goats;
        _goatId = id;
        _record = ActivityRecord.fromApi(data);
      });
      return true;
    } catch (e) {
      if (mounted && requestId == _requestId) {
        setState(() {
          _error = '$e';
          _record = const ActivityRecord();
        });
      }
      return false;
    } finally {
      if (mounted && requestId == _requestId) setState(() => _loading = false);
    }
  }

  Future<void> _refresh() async {
    final ok = await _fetchData();
    if (mounted && ok) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Data berhasil diperbarui.')),
      );
    }
  }

  Future<void> _logout() async {
    if (_loggingOut) return;
    setState(() => _loggingOut = true);
    try {
      await AuthService.logout();
      ApiService.onSessionExpired?.call();
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            error is LoginException
                ? error.message
                : 'Belum berhasil keluar. Coba lagi.',
          ),
        ),
      );
    } finally {
      if (mounted) setState(() => _loggingOut = false);
    }
  }

  Future<void> _pickDate() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: _date,
      firstDate: DateTime(2020),
      lastDate: DateTime(2100),
    );
    if (picked != null && mounted) {
      setState(() => _date = picked);
      await _fetchData();
    }
  }

  Future<void> _pickGoat() async {
    final picked = await showModalBottomSheet<int>(
      context: context,
      showDragHandle: true,
      builder: (_) => SafeArea(
        child: ListView(
          shrinkWrap: true,
          children: [
            const ListTile(title: Text('Pilih kambing')),
            for (final goat in _goats)
              ListTile(
                leading: GoatAvatar(
                  goatId: goat['id'],
                  photoVersion: goat['photo_version'],
                  width: 40,
                  height: 40,
                  circular: true,
                ),
                title: Text(goat['nama']!),
                subtitle: Text('ID ${goat['id']}'),
                trailing: int.parse(goat['id']!) == _goatId
                    ? const Icon(Icons.check)
                    : null,
                onTap: () => Navigator.pop(context, int.parse(goat['id']!)),
              ),
          ],
        ),
      ),
    );
    if (picked != null && mounted) {
      setState(() => _goatId = picked);
      await _fetchData();
    }
  }

  void _showInfo() {
    showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Info rekaman'),
        content: const Text(
          'Durasi aktivitas dihitung dari data sensor kalung '
          'yang tersedia untuk tanggal dipilih. Bagian yang belum '
          'diproses tidak ikut dihitung.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Tutup'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final r = _record;

    final longest = [
      r.eating,
      r.walking,
      r.idle,
      r.running,
      r.fighting,
    ].reduce((a, b) => a > b ? a : b);

    final items = [
      _ActivityData(
        'Makan/Merumput',
        r.eating,
        'assets/icons/goat_graze.svg',
        AppColors.green,
        AppColors.greenSoft,
      ),
      _ActivityData(
        'Berjalan',
        r.walking,
        'assets/icons/goat_walk.svg',
        AppColors.blue,
        AppColors.blueSoft,
      ),
      _ActivityData(
        'Tidak Aktif',
        r.idle,
        'assets/icons/goat_sleep.svg',
        AppColors.muted,
        AppColors.track,
      ),
      _ActivityData(
        'Berlari',
        r.running,
        'assets/icons/goat_run.svg',
        AppColors.purple,
        AppColors.purpleSoft,
      ),
      _ActivityData(
        'Berkelahi',
        r.fighting,
        'assets/icons/goat_fight.svg',
        AppColors.red,
        AppColors.redSoft,
      ),
    ];

    return Column(
      children: [
        _TopBar(onLogout: _loggingOut ? null : _logout),
        Expanded(
          child: RefreshIndicator(
            color: AppColors.primary,
            onRefresh: _refresh,
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.fromLTRB(16, 18, 16, 24),
              children: [
                const Text(
                  'Aktivitas Kambing',
                  style: TextStyle(
                    fontSize: AppType.pageTitle,
                    fontWeight: FontWeight.w700,
                    color: AppColors.text,
                  ),
                ),
                const SizedBox(height: 16),
                const ReadOnlyBanner(margin: EdgeInsets.only(bottom: 14)),

                if (_error != null)
                  ApiNotice(message: _error!, onRetry: _refresh),
                if (!_loading && _error == null && !r.hasData)
                  ApiNotice(
                    message: _goatId == null
                        ? (ApiConfig.expoReadOnly
                              ? 'Belum ada data kambing yang tersedia.'
                              : 'Tambahkan kambing melalui menu Kambing untuk mulai melihat data.')
                        : 'Belum ada hasil klasifikasi untuk tanggal ini.',
                  ),
                _RecordCard(
                  goat: _goats
                      .where((g) => g['id'] == _goatId?.toString())
                      .firstOrNull,
                  date: _formatDate(_date),
                  timeRange: r.timeRange,
                  onChangeGoat: _pickGoat,
                  onChangeDate: _pickDate,
                ),

                const SizedBox(height: 22),

                const Text(
                  'Lama aktivitas',
                  style: TextStyle(
                    fontSize: AppType.body,
                    fontWeight: FontWeight.w600,
                    color: AppColors.text,
                  ),
                ),

                const SizedBox(height: 12),

                for (final item in items) ...[
                  _ActivityCard(
                    data: item,
                    progress: longest == 0 ? 0 : item.minutes / longest,
                  ),
                  const SizedBox(height: 12),
                ],

                if (r.uploadPauseSeconds > 0)
                  Padding(
                    padding: const EdgeInsets.fromLTRB(4, 0, 4, 10),
                    child: Text(
                      'Jeda perekaman untuk pengiriman data · '
                      '${_formatDuration(r.uploadPauseSeconds / 60)}',
                      style: const TextStyle(
                        fontSize: AppType.label,
                        color: AppColors.muted,
                      ),
                    ),
                  ),

                const SizedBox(height: 6),

                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 4),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Ringkasan dari ${_formatDuration(r.total)} rekaman.',
                        style: const TextStyle(
                          fontSize: AppType.label,
                          color: AppColors.muted,
                        ),
                      ),
                      const SizedBox(height: 10),

                      Row(
                        children: [
                          const Icon(
                            Icons.sync_rounded,
                            size: 20,
                            color: AppColors.muted,
                          ),
                          const SizedBox(width: 6),
                          Flexible(
                            child: Text(
                              'Data diterima ${r.receivedAt}',
                              style: const TextStyle(
                                fontSize: AppType.label,
                                color: AppColors.muted,
                              ),
                            ),
                          ),
                        ],
                      ),

                      const SizedBox(height: 6),

                      InkWell(
                        onTap: _showInfo,
                        borderRadius: BorderRadius.circular(6),
                        child: const Padding(
                          padding: EdgeInsets.symmetric(vertical: 4),
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Icon(
                                Icons.info_outline_rounded,
                                size: 20,
                                color: AppColors.primary,
                              ),
                              SizedBox(width: 6),
                              Text(
                                'Info rekaman',
                                style: TextStyle(
                                  fontSize: AppType.label,
                                  fontWeight: FontWeight.w600,
                                  color: AppColors.primary,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}

// Data aktivitas

class _ActivityData {
  const _ActivityData(
    this.label,
    this.minutes,
    this.iconAsset,
    this.color,
    this.iconBg,
  );

  final String label;
  final double minutes;
  final String iconAsset;
  final Color color;
  final Color iconBg;
}

// Top bar Dashboard

class _TopBar extends StatelessWidget {
  const _TopBar({required this.onLogout});

  final VoidCallback? onLogout;

  @override
  Widget build(BuildContext context) => AppHeader(
    title: 'GoatTrack',
    logo: SvgPicture.asset('assets/icons/goattrack_mark.svg'),
    actions: [
      IconButton(
        tooltip: 'Keluar',
        onPressed: onLogout,
        icon: const Icon(Icons.logout, color: AppColors.muted),
      ),
    ],
  );
}

// Kartu rekaman terbaru

class _RecordCard extends StatelessWidget {
  const _RecordCard({
    required this.goat,
    required this.date,
    required this.timeRange,
    required this.onChangeGoat,
    required this.onChangeDate,
  });

  final Map<String, String>? goat;
  final String date;
  final String timeRange;
  final VoidCallback onChangeGoat;
  final VoidCallback onChangeDate;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.surfaceSubtle,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.border),
      ),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Rekaman terbaru',
                  style: TextStyle(
                    fontSize: AppType.label,
                    fontWeight: FontWeight.w500,
                    color: AppColors.muted,
                  ),
                ),
                const SizedBox(height: 6),

                Wrap(
                  crossAxisAlignment: WrapCrossAlignment.center,
                  spacing: 10,
                  children: [
                    Text(
                      goat?['nama'] ?? 'Belum ada kambing',
                      style: const TextStyle(
                        fontSize: AppType.heading,
                        fontWeight: FontWeight.w700,
                        color: AppColors.text,
                      ),
                    ),
                    _TextAction(label: 'Ganti kambing', onTap: onChangeGoat),
                  ],
                ),

                const Padding(
                  padding: EdgeInsets.symmetric(vertical: 10),
                  child: Divider(height: 1, color: AppColors.border),
                ),

                Wrap(
                  crossAxisAlignment: WrapCrossAlignment.center,
                  spacing: 8,
                  children: [
                    const Icon(
                      Icons.calendar_today_outlined,
                      size: 20,
                      color: AppColors.muted,
                    ),
                    Text(
                      date,
                      style: const TextStyle(
                        fontSize: AppType.label,
                        fontWeight: FontWeight.w600,
                        color: AppColors.text,
                      ),
                    ),
                    _TextAction(label: 'Ubah tanggal', onTap: onChangeDate),
                  ],
                ),

                const SizedBox(height: 4),

                Padding(
                  padding: const EdgeInsets.only(left: 22),
                  child: Text(
                    timeRange,
                    style: const TextStyle(
                      fontSize: AppType.label,
                      color: AppColors.muted,
                    ),
                  ),
                ),
              ],
            ),
          ),

          const SizedBox(width: 8),

          GoatAvatar(
            goatId: goat?['id'],
            photoVersion: goat?['photo_version'],
            width: 60,
            height: 60,
            circular: true,
          ),
        ],
      ),
    );
  }
}

// Text action

class _TextAction extends StatelessWidget {
  const _TextAction({required this.label, required this.onTap});

  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(6),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 2),
        child: Text(
          label,
          style: const TextStyle(
            fontSize: AppType.label,
            fontWeight: FontWeight.w600,
            color: AppColors.primary,
          ),
        ),
      ),
    );
  }
}

// Kartu aktivitas

class _ActivityCard extends StatelessWidget {
  const _ActivityCard({required this.data, required this.progress});

  final _ActivityData data;
  final double progress;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(14, 14, 16, 16),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        children: [
          Row(
            children: [
              Container(
                width: 40,
                height: 40,
                decoration: BoxDecoration(
                  color: data.iconBg,
                  shape: BoxShape.circle,
                ),
                child: Center(
                  child: SvgPicture.asset(
                    data.iconAsset,
                    width: 28,
                    height: 24,
                    colorFilter: ColorFilter.mode(data.color, BlendMode.srcIn),
                  ),
                ),
              ),
              const SizedBox(width: 14),

              Expanded(
                child: Text(
                  data.label,
                  style: const TextStyle(
                    fontSize: AppType.body,
                    fontWeight: FontWeight.w600,
                    color: AppColors.text,
                  ),
                ),
              ),

              Text(
                data.minutes.toStringAsFixed(2),
                style: const TextStyle(
                  fontSize: AppType.pageTitle,
                  fontWeight: FontWeight.w700,
                  color: AppColors.text,
                ),
              ),

              const SizedBox(width: 6),

              const Text(
                'menit',
                style: TextStyle(
                  fontSize: AppType.label,
                  color: AppColors.muted,
                ),
              ),
            ],
          ),

          const SizedBox(height: 14),

          ClipRRect(
            borderRadius: BorderRadius.circular(10),
            child: TweenAnimationBuilder<double>(
              tween: Tween(begin: 0, end: progress.clamp(0.0, 1.0)),
              duration: const Duration(milliseconds: 700),
              curve: Curves.easeOutCubic,
              builder: (context, value, _) => LinearProgressIndicator(
                value: value,
                minHeight: 8,
                backgroundColor: AppColors.track,
                valueColor: AlwaysStoppedAnimation(data.color),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class ActivityPage extends StatelessWidget {
  const ActivityPage({super.key, required this.goatId});
  final int goatId;
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Aktivitas kambing')),
    body: DashboardTab(initialGoatId: goatId),
  );
}
