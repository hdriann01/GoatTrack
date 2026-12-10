import '../widgets/app_header.dart';
import '../theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter/semantics.dart';
import 'profil_kambing_page.dart';
import 'edit_profil_kambing_page.dart';
import '../config/api_config.dart';
import '../services/api_service.dart';
import '../widgets/api_notice.dart';
import '../widgets/goat_avatar.dart';
import '../widgets/read_only_banner.dart';

class DaftarKambingPage extends StatefulWidget {
  const DaftarKambingPage({super.key});

  @override
  State<DaftarKambingPage> createState() => _DaftarKambingPageState();
}

class _DaftarKambingPageState extends State<DaftarKambingPage> {
  final TextEditingController searchController = TextEditingController();

  static const Color primaryColor = AppColors.primary;
  static const Color textDark = AppColors.text;
  static const Color backgroundColor = AppColors.background;

  List<Map<String, String>> kambingList = [];
  bool _loading = true;
  String? _error;
  String? _revealedGoatId;
  bool _deleting = false;
  int _loadId = 0;

  @override
  void initState() {
    super.initState();
    _loadData();
  }

  Future<void> _loadData() async {
    if (!mounted) return;
    final loadId = ++_loadId;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final rows = await ApiService.goats();
      if (mounted && loadId == _loadId) setState(() => kambingList = rows);
    } catch (e) {
      if (mounted && loadId == _loadId) {
        setState(() {
          _error = '$e';
          kambingList = [];
        });
      }
    } finally {
      if (mounted && loadId == _loadId) setState(() => _loading = false);
    }
  }

  Future<void> _addGoat() async {
    if (ApiConfig.expoReadOnly) return;
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => const EditProfilKambingPage(kambing: {}, isNew: true),
      ),
    );
    await _loadData();
  }

  // FILTER PENCARIAN
  List<Map<String, String>> get filteredKambing {
    return kambingList.where((kambing) {
      return kambing['nama']!.toLowerCase().contains(
        searchController.text.toLowerCase(),
      );
    }).toList();
  }

  @override
  void dispose() {
    searchController.dispose();
    super.dispose();
  }

  // MEMBUKA PROFIL KAMBING
  Future<void> bukaProfil(Map<String, String> kambing) async {
    setState(() => _revealedGoatId = null);
    await Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => ProfilKambingPage(kambing: kambing)),
    );
    await _loadData();
  }

  Future<void> _hapusKambing(Map<String, String> kambing) async {
    if (ApiConfig.expoReadOnly || _deleting) return;
    _deleting = true;
    try {
      final confirmed = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('Hapus kambing?'),
          content: Text(
            'Hapus ${kambing['nama']} dari daftar kambing? '
            'Riwayat rekaman dan catatan tetap tersimpan.',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Batal'),
            ),
            TextButton(
              onPressed: () => Navigator.pop(context, true),
              style: TextButton.styleFrom(foregroundColor: AppColors.red),
              child: const Text('Hapus'),
            ),
          ],
        ),
      );
      if (!mounted || confirmed != true) return;
      await ApiService.deleteGoat(int.parse(kambing['id']!));
      if (!mounted) return;
      setState(() {
        kambingList = kambingList
            .where((g) => g['id'] != kambing['id'])
            .toList();
        _revealedGoatId = null;
      });
      _showMessage('${kambing['nama']} dihapus dari daftar.');
      await _loadData();
    } catch (error) {
      if (mounted) _showMessage('$error');
    } finally {
      _deleting = false;
    }
  }

  void _showMessage(String message) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(
        SnackBar(content: Text(message), duration: const Duration(seconds: 2)),
      );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: backgroundColor,

      // HEADER
      appBar: const AppHeader(title: 'Daftar Kambing'),

      floatingActionButton: ApiConfig.expoReadOnly
          ? null
          : FloatingActionButton.extended(
              onPressed: _addGoat,
              backgroundColor: primaryColor,
              icon: const Icon(Icons.add, color: Colors.white),
              label: const Text(
                'Tambah kambing',
                style: TextStyle(color: Colors.white),
              ),
            ),
      // BODY
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: _loadData,
          child: SingleChildScrollView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: EdgeInsets.fromLTRB(
              16,
              12,
              16,
              ApiConfig.expoReadOnly ? 24 : 88,
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (_loading) const LinearProgressIndicator(),
                const ReadOnlyBanner(),
                if (_error != null)
                  ApiNotice(message: _error!, onRetry: _loadData),
                // SEARCH BAR
                TextField(
                  controller: searchController,
                  onChanged: (value) {
                    setState(() => _revealedGoatId = null);
                  },
                  decoration: InputDecoration(
                    hintText: 'Cari nama kambing',
                    hintStyle: const TextStyle(
                      fontSize: AppType.label,
                      color: AppColors.muted,
                    ),
                    prefixIcon: const Icon(
                      Icons.search,
                      size: 19,
                      color: AppColors.muted,
                    ),
                    filled: true,
                    fillColor: Colors.white,
                    contentPadding: const EdgeInsets.symmetric(vertical: 13),
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(11),
                      borderSide: BorderSide.none,
                    ),
                    enabledBorder: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(11),
                      borderSide: const BorderSide(color: AppColors.border),
                    ),
                    focusedBorder: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(11),
                      borderSide: const BorderSide(color: primaryColor),
                    ),
                  ),
                ),

                const SizedBox(height: 10),
                Text(
                  '${kambingList.length} kambing',
                  style: const TextStyle(
                    fontSize: AppType.label,
                    color: AppColors.muted,
                  ),
                ),
                const SizedBox(height: 10),

                // DAFTAR KARTU KAMBING
                if (!_loading && _error == null && filteredKambing.isEmpty)
                  Center(
                    child: Padding(
                      padding: const EdgeInsets.all(35),
                      child: Column(
                        children: [
                          const Icon(
                            Icons.search_off,
                            size: 42,
                            color: AppColors.muted,
                          ),
                          const SizedBox(height: 10),
                          Text(
                            ApiConfig.expoReadOnly
                                ? 'Belum ada kambing yang cocok.'
                                : 'Belum ada kambing yang cocok. Gunakan tombol tambah.',
                            style: const TextStyle(
                              color: AppColors.muted,
                              fontSize: AppType.label,
                            ),
                          ),
                        ],
                      ),
                    ),
                  )
                else
                  ...filteredKambing.map((kambing) => _buildGoatCard(kambing)),
              ],
            ),
          ),
        ),
      ),
    );
  }

  // KARTU KAMBING
  Widget _buildGoatCard(Map<String, String> kambing) {
    final id = kambing['id']!;
    final hasCollar = kambing['status'] == 'Terpasang collar';

    return _SwipeGoatCard(
      key: ValueKey(id),
      readOnly: ApiConfig.expoReadOnly,
      revealed: !ApiConfig.expoReadOnly && _revealedGoatId == id,
      onReveal: (revealed) => setState(() {
        _revealedGoatId = revealed ? id : null;
      }),
      onOpen: () => bukaProfil(kambing),
      onDelete: () => _hapusKambing(kambing),
      child: Row(
        children: [
          GoatAvatar(goatId: id, photoVersion: kambing['photo_version']),

          const SizedBox(width: 12),

          // INFORMASI KAMBING
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  kambing['nama']!,
                  style: const TextStyle(
                    fontSize: AppType.body,
                    fontWeight: FontWeight.bold,
                    color: textDark,
                  ),
                ),

                const SizedBox(height: 5),

                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 7,
                    vertical: 3,
                  ),
                  decoration: BoxDecoration(
                    color: hasCollar ? AppColors.primarySoft : AppColors.track,
                    borderRadius: BorderRadius.circular(5),
                  ),
                  child: Text(
                    kambing['status']!,
                    style: TextStyle(
                      fontSize: AppType.caption,
                      fontWeight: FontWeight.w500,
                      color: hasCollar ? primaryColor : AppColors.muted,
                    ),
                  ),
                ),

                const SizedBox(height: 6),

                Text(
                  'Rekaman: ${kambing['tanggal']}',
                  style: const TextStyle(
                    fontSize: AppType.caption,
                    color: AppColors.muted,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(width: 6),
          const Icon(Icons.chevron_right_rounded, color: AppColors.muted),
        ],
      ),
    );
  }
}

class _SwipeGoatCard extends StatefulWidget {
  const _SwipeGoatCard({
    super.key,
    required this.readOnly,
    required this.revealed,
    required this.onReveal,
    required this.onOpen,
    required this.onDelete,
    required this.child,
  });

  final bool readOnly;
  final bool revealed;
  final ValueChanged<bool> onReveal;
  final VoidCallback onOpen;
  final VoidCallback onDelete;
  final Widget child;

  @override
  State<_SwipeGoatCard> createState() => _SwipeGoatCardState();
}

class _SwipeGoatCardState extends State<_SwipeGoatCard> {
  static const _actionWidth = 92.0;
  double? _dragOffset;

  @override
  Widget build(BuildContext context) {
    final offset = widget.readOnly
        ? 0.0
        : (_dragOffset ?? (widget.revealed ? _actionWidth : 0.0));
    const radius = BorderRadius.all(Radius.circular(14));
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: GestureDetector(
        onHorizontalDragStart: widget.readOnly
            ? null
            : (_) => _dragOffset = offset,
        onHorizontalDragUpdate: widget.readOnly
            ? null
            : (details) {
                final delta = details.primaryDelta ?? 0;
                setState(() {
                  _dragOffset = ((_dragOffset ?? offset) - delta).clamp(
                    0.0,
                    _actionWidth,
                  );
                });
              },
        onHorizontalDragEnd: widget.readOnly
            ? null
            : (details) {
                final speed = details.primaryVelocity ?? 0;
                final reveal = speed.abs() > 300
                    ? speed < 0
                    : (_dragOffset ?? offset) >= _actionWidth / 2;
                setState(() => _dragOffset = null);
                widget.onReveal(reveal);
              },
        onHorizontalDragCancel: widget.readOnly
            ? null
            : () => setState(() => _dragOffset = null),
        child: ClipRRect(
          borderRadius: radius,
          child: LayoutBuilder(
            builder: (context, constraints) => Stack(
              children: [
                if (!widget.readOnly && (widget.revealed || offset > 0))
                  Positioned(
                    right: 0,
                    top: 0,
                    bottom: 0,
                    width: _actionWidth,
                    child: Material(
                      color: AppColors.redSoft,
                      child: InkWell(
                        onTap: widget.revealed ? widget.onDelete : null,
                        child: const Column(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            Icon(
                              Icons.delete_outline_rounded,
                              color: AppColors.red,
                            ),
                            Text(
                              'Hapus',
                              style: TextStyle(color: AppColors.red),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                AnimatedSlide(
                  offset: Offset(-offset / constraints.maxWidth, 0),
                  duration: _dragOffset == null
                      ? const Duration(milliseconds: 180)
                      : Duration.zero,
                  curve: Curves.easeOutCubic,
                  child: Material(
                    color: AppColors.surface,
                    shape: const RoundedRectangleBorder(
                      borderRadius: radius,
                      side: BorderSide(color: AppColors.border),
                    ),
                    child: Semantics(
                      customSemanticsActions: widget.readOnly
                          ? null
                          : {
                              const CustomSemanticsAction(
                                label: 'Hapus kambing',
                              ): widget.onDelete,
                            },
                      child: InkWell(
                        onTap: widget.onOpen,
                        borderRadius: radius,
                        child: Padding(
                          padding: const EdgeInsets.all(10),
                          child: widget.child,
                        ),
                      ),
                    ),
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
