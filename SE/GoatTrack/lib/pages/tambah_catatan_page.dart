import '../widgets/app_header.dart';
import '../models/care_note.dart';
import '../utils/app_time.dart';
import '../theme/app_theme.dart';
import 'package:flutter/material.dart';
import '../config/api_config.dart';
import '../services/api_service.dart';
import '../widgets/api_notice.dart';
import '../widgets/goat_avatar.dart';
import '../widgets/read_only_banner.dart';

// MODEL CATATAN

class TambahCatatanPage extends StatefulWidget {
  const TambahCatatanPage({super.key, this.initialGoatId, this.initial});
  final int? initialGoatId;
  final Catatan? initial;

  @override
  State<TambahCatatanPage> createState() => _TambahCatatanPageState();
}

class _TambahCatatanPageState extends State<TambahCatatanPage> {
  static const Color orange = AppColors.primary;
  static const Color dark = AppColors.text;
  static const Color grey = AppColors.muted;
  static const Color background = AppColors.background;

  final TextEditingController judulController = TextEditingController();

  final TextEditingController keteranganController = TextEditingController();

  String kambing = 'Pilih kambing';
  String idKambing = '';
  String kategori = 'Pemeliharaan';
  DateTime tanggal = AppTime.now();
  TimeOfDay waktu = TimeOfDay.fromDateTime(AppTime.now());
  bool loading = false;
  bool _loadingGoats = true;
  String? _error;
  List<Map<String, String>> daftarKambing = [];

  @override
  void initState() {
    super.initState();
    final note = widget.initial;
    if (note != null) {
      judulController.text = note.judul;
      keteranganController.text = note.deskripsi == '-' ? '' : note.deskripsi;
      kategori = note.kategori;
      tanggal = note.tanggal;
      waktu = TimeOfDay.fromDateTime(note.tanggal);
    }
    _loadGoats();
  }

  Future<void> _loadGoats() async {
    setState(() {
      _loadingGoats = true;
      _error = null;
    });
    try {
      final rows = await ApiService.goats();
      final id = widget.initial?.goatId ?? widget.initialGoatId;
      final selected =
          rows.where((g) => int.parse(g['id']!) == id).firstOrNull ??
          rows.firstOrNull;
      if (mounted) {
        setState(() {
          daftarKambing = rows;
          kambing = selected?['nama'] ?? 'Belum ada kambing';
          idKambing = selected?['id'] ?? '';
        });
      }
    } catch (e) {
      if (mounted) setState(() => _error = '$e');
    } finally {
      if (mounted) setState(() => _loadingGoats = false);
    }
  }

  @override
  void dispose() {
    judulController.dispose();
    keteranganController.dispose();
    super.dispose();
  }

  // FORMAT TANGGAL

  String formatTanggal(DateTime value) {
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

    return '${value.day} ${bulan[value.month - 1]} ${value.year}';
  }

  // FORMAT WAKTU

  String formatWaktu(TimeOfDay value) {
    final jam = value.hour.toString().padLeft(2, '0');
    final menit = value.minute.toString().padLeft(2, '0');

    return '$jam.$menit WITA';
  }

  // PILIH KAMBING

  Future<void> pilihKambing() async {
    final selected = await showModalBottomSheet<Map<String, String>>(
      context: context,
      showDragHandle: true,
      builder: (context) {
        return SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Pilih Kambing',
                  style: TextStyle(
                    fontSize: AppType.heading,
                    fontWeight: FontWeight.bold,
                    color: dark,
                  ),
                ),

                const SizedBox(height: 15),

                Flexible(
                  child: ListView.builder(
                    primary: false,
                    shrinkWrap: true,
                    padding: EdgeInsets.zero,
                    itemCount: daftarKambing.length,
                    itemBuilder: (context, index) {
                      final item = daftarKambing[index];
                      return ListTile(
                        contentPadding: EdgeInsets.zero,
                        leading: GoatAvatar(
                          goatId: item['id'],
                          photoVersion: item['photo_version'],
                          width: 40,
                          height: 40,
                          circular: true,
                        ),
                        title: Text(
                          item['nama']!,
                          style: const TextStyle(
                            fontWeight: FontWeight.w600,
                            color: dark,
                          ),
                        ),
                        subtitle: Text(
                          'ID: ${item['id']}',
                          style: const TextStyle(
                            fontSize: AppType.label,
                            color: grey,
                          ),
                        ),
                        trailing: idKambing == item['id']
                            ? const Icon(Icons.check_circle, color: orange)
                            : null,
                        onTap: () => Navigator.pop(context, item),
                      );
                    },
                  ),
                ),
              ],
            ),
          ),
        );
      },
    );
    if (!mounted || selected == null) return;
    setState(() {
      kambing = selected['nama']!;
      idKambing = selected['id']!;
    });
  }

  // PILIH TANGGAL

  Future<void> pilihTanggal() async {
    final hasil = await showDatePicker(
      context: context,
      initialDate: tanggal,
      firstDate: DateTime(2020),
      lastDate: DateTime(2100),
    );

    if (hasil != null) {
      setState(() {
        tanggal = hasil;
      });
    }
  }

  // PILIH WAKTU

  Future<void> pilihWaktu() async {
    final hasil = await showTimePicker(context: context, initialTime: waktu);

    if (hasil != null) {
      setState(() {
        waktu = hasil;
      });
    }
  }

  // SIMPAN CATATAN

  Future<void> simpanCatatan() async {
    if (ApiConfig.expoReadOnly) return;
    if (judulController.text.trim().isEmpty || idKambing.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Isi judul dan pilih kambing yang sudah terdaftar.'),
        ),
      );
      return;
    }
    setState(() => loading = true);
    try {
      final result = await ApiService.request(
        widget.initial == null ? 'POST' : 'PUT',
        widget.initial == null
            ? '/api/v1/care-logs'
            : '/api/v1/care-logs/${widget.initial!.id}',
        body: {
          'goat_id': int.parse(idKambing),
          'record_type': kategori,
          'title': judulController.text.trim(),
          'description': keteranganController.text.trim().isEmpty
              ? null
              : keteranganController.text.trim(),
          'event_time': AppTime.toUtc(tanggal, waktu.hour, waktu.minute),
        },
      );
      if (mounted) Navigator.pop(context, Catatan.fromJson(result));
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text('$e')));
      }
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  // WIDGET LABEL

  Widget label(String teks, {String? tambahan}) {
    return SizedBox(
      width: double.infinity,
      child: Wrap(
        alignment: WrapAlignment.spaceBetween,
        crossAxisAlignment: WrapCrossAlignment.center,
        spacing: 8,
        runSpacing: 2,
        children: [
          Text(
            teks,
            style: const TextStyle(
              fontSize: AppType.label,
              fontWeight: FontWeight.w600,
              color: dark,
            ),
          ),
          if (tambahan != null)
            Text(
              tambahan,
              style: const TextStyle(fontSize: AppType.caption, color: grey),
            ),
        ],
      ),
    );
  }

  // KOTAK TANGGAL DAN WAKTU

  Widget kotakWaktu({
    required IconData icon,
    required String teks,
    required VoidCallback onTap,
  }) {
    return Expanded(
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(9),
        child: Container(
          height: 64,
          padding: const EdgeInsets.symmetric(horizontal: 9),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(9),
            border: Border.all(color: AppColors.primarySoft),
          ),
          child: Row(
            children: [
              Icon(icon, size: 20, color: AppColors.muted),

              const SizedBox(width: 6),

              Expanded(
                child: FittedBox(
                  fit: BoxFit.scaleDown,
                  alignment: Alignment.centerLeft,
                  child: Text(
                    teks,
                    style: const TextStyle(
                      fontSize: AppType.caption,
                      fontWeight: FontWeight.w500,
                      color: dark,
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  // TAMPILAN UTAMA

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: background,
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: Column(
              children: [
                if (_loadingGoats) const LinearProgressIndicator(),
                if (_error != null)
                  ApiNotice(message: _error!, onRetry: _loadGoats),
                AppHeader(
                  title: 'Catatan Kambing',
                  onBack: () => Navigator.pop(context),
                  actions: const [
                    Padding(
                      padding: EdgeInsets.symmetric(horizontal: 8),
                      child: CircleAvatar(
                        radius: 11,
                        backgroundColor: orange,
                        child: Icon(
                          Icons.person,
                          size: 20,
                          color: Colors.white,
                        ),
                      ),
                    ),
                  ],
                ),

                // FORM
                Expanded(
                  child: SingleChildScrollView(
                    padding: const EdgeInsets.fromLTRB(16, 12, 16, 18),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const ReadOnlyBanner(),
                        Text(
                          widget.initial == null
                              ? 'Tambah Catatan'
                              : 'Ubah Catatan',
                          style: TextStyle(
                            fontSize: AppType.heading,
                            fontWeight: FontWeight.bold,
                            color: dark,
                          ),
                        ),

                        const SizedBox(height: 3),

                        const Text(
                          'Catat kondisi atau pemeliharaan kambing Anda.',
                          style: TextStyle(
                            fontSize: AppType.caption,
                            color: grey,
                          ),
                        ),

                        const SizedBox(height: 16),

                        // PILIH KAMBING
                        label('Kambing'),

                        const SizedBox(height: 7),

                        Container(
                          constraints: const BoxConstraints(minHeight: 57),
                          padding: const EdgeInsets.symmetric(
                            horizontal: 10,
                            vertical: 6,
                          ),
                          decoration: BoxDecoration(
                            color: Colors.white,
                            borderRadius: BorderRadius.circular(9),
                            border: Border.all(color: AppColors.primarySoft),
                          ),
                          child: Row(
                            children: [
                              GoatAvatar(
                                goatId: idKambing,
                                photoVersion: daftarKambing
                                    .where((goat) => goat['id'] == idKambing)
                                    .firstOrNull?['photo_version'],
                                width: 40,
                                height: 40,
                              ),

                              const SizedBox(width: 9),

                              Expanded(
                                child: Column(
                                  mainAxisSize: MainAxisSize.min,
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      kambing,
                                      style: const TextStyle(
                                        fontSize: AppType.label,
                                        fontWeight: FontWeight.bold,
                                        color: dark,
                                      ),
                                    ),
                                    const SizedBox(height: 2),
                                    Text(
                                      'ID: $idKambing',
                                      style: const TextStyle(
                                        fontSize: AppType.caption,
                                        color: grey,
                                      ),
                                    ),
                                  ],
                                ),
                              ),

                              TextButton(
                                onPressed: ApiConfig.expoReadOnly
                                    ? null
                                    : pilihKambing,
                                style: TextButton.styleFrom(
                                  foregroundColor: orange,
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: 8,
                                  ),
                                ),
                                child: const Text(
                                  'Ganti',
                                  style: TextStyle(
                                    fontSize: AppType.caption,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ),

                        const SizedBox(height: 14),

                        // JENIS CATATAN
                        label('Jenis catatan'),

                        const SizedBox(height: 7),

                        Row(
                          children: [
                            Expanded(
                              child: _kategoriButton(
                                nama: 'Kondisi',
                                icon: Icons.assignment_outlined,
                              ),
                            ),

                            const SizedBox(width: 8),

                            Expanded(
                              child: _kategoriButton(
                                nama: 'Pemeliharaan',
                                icon: Icons.eco,
                              ),
                            ),
                          ],
                        ),

                        const SizedBox(height: 14),

                        // JUDUL CATATAN
                        label('Judul catatan'),

                        const SizedBox(height: 7),

                        TextField(
                          controller: judulController,
                          readOnly: ApiConfig.expoReadOnly,
                          style: const TextStyle(
                            fontSize: AppType.label,
                            color: dark,
                          ),
                          decoration: InputDecoration(
                            hintText: 'Masukkan judul catatan',
                            hintStyle: const TextStyle(
                              fontSize: AppType.caption,
                              color: AppColors.muted,
                            ),
                            filled: true,
                            fillColor: Colors.white,
                            contentPadding: const EdgeInsets.symmetric(
                              horizontal: 11,
                              vertical: 13,
                            ),
                            border: OutlineInputBorder(
                              borderRadius: BorderRadius.circular(9),
                              borderSide: const BorderSide(
                                color: AppColors.primarySoft,
                              ),
                            ),
                            enabledBorder: OutlineInputBorder(
                              borderRadius: BorderRadius.circular(9),
                              borderSide: const BorderSide(
                                color: AppColors.primarySoft,
                              ),
                            ),
                            focusedBorder: OutlineInputBorder(
                              borderRadius: BorderRadius.circular(9),
                              borderSide: const BorderSide(
                                color: orange,
                                width: 1.3,
                              ),
                            ),
                          ),
                        ),

                        const SizedBox(height: 14),

                        // TANGGAL DAN WAKTU
                        label('Waktu kondisi atau kegiatan'),

                        const SizedBox(height: 3),

                        const Text(
                          'Isi waktu kejadian, meskipun baru dicatat sekarang.',
                          style: TextStyle(
                            fontSize: AppType.caption,
                            color: grey,
                          ),
                        ),

                        const SizedBox(height: 7),

                        Row(
                          children: [
                            kotakWaktu(
                              icon: Icons.calendar_today_outlined,
                              teks: formatTanggal(tanggal),
                              onTap: ApiConfig.expoReadOnly ? () {} : pilihTanggal,
                            ),

                            const SizedBox(width: 8),

                            kotakWaktu(
                              icon: Icons.access_time,
                              teks: formatWaktu(waktu),
                              onTap: ApiConfig.expoReadOnly ? () {} : pilihWaktu,
                            ),
                          ],
                        ),

                        const SizedBox(height: 14),

                        // KETERANGAN
                        label('Keterangan', tambahan: 'Opsional'),

                        const SizedBox(height: 7),

                        TextField(
                          controller: keteranganController,
                          readOnly: ApiConfig.expoReadOnly,
                          maxLines: 4,
                          minLines: 4,
                          style: const TextStyle(
                            fontSize: AppType.caption,
                            height: 1.5,
                            color: dark,
                          ),
                          decoration: InputDecoration(
                            hintText: 'Tuliskan keterangan kegiatan...',
                            hintStyle: const TextStyle(
                              fontSize: AppType.caption,
                              color: AppColors.muted,
                            ),
                            filled: true,
                            fillColor: Colors.white,
                            contentPadding: const EdgeInsets.all(11),
                            border: OutlineInputBorder(
                              borderRadius: BorderRadius.circular(9),
                              borderSide: const BorderSide(
                                color: AppColors.primarySoft,
                              ),
                            ),
                            enabledBorder: OutlineInputBorder(
                              borderRadius: BorderRadius.circular(9),
                              borderSide: const BorderSide(
                                color: AppColors.primarySoft,
                              ),
                            ),
                            focusedBorder: OutlineInputBorder(
                              borderRadius: BorderRadius.circular(9),
                              borderSide: const BorderSide(
                                color: orange,
                                width: 1.3,
                              ),
                            ),
                          ),
                        ),

                        const SizedBox(height: 17),

                        // TOMBOL SIMPAN
                        SizedBox(
                          width: double.infinity,
                          height: 64,
                          child: FilledButton.icon(
                            onPressed:
                                ApiConfig.expoReadOnly ||
                                    loading ||
                                    _loadingGoats ||
                                    idKambing.isEmpty
                                ? null
                                : simpanCatatan,
                            icon: const Icon(
                              Icons.check_circle_outline,
                              size: 20,
                            ),
                            label: const Text(
                              'Simpan catatan',
                              style: TextStyle(
                                fontSize: AppType.label,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                            style: FilledButton.styleFrom(
                              backgroundColor: orange,
                              foregroundColor: Colors.white,
                              shape: RoundedRectangleBorder(
                                borderRadius: BorderRadius.circular(9),
                              ),
                            ),
                          ),
                        ),
                      ],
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

  // TOMBOL KATEGORI

  Widget _kategoriButton({required String nama, required IconData icon}) {
    final selected = kategori == nama;

    return InkWell(
      onTap: ApiConfig.expoReadOnly
          ? null
          : () {
              setState(() {
                kategori = nama;
              });
            },
      borderRadius: BorderRadius.circular(9),
      child: Container(
        height: 37,
        padding: const EdgeInsets.symmetric(horizontal: 7),
        decoration: BoxDecoration(
          color: selected ? AppColors.primarySoft : Colors.white,
          borderRadius: BorderRadius.circular(9),
          border: Border.all(
            color: selected ? orange : AppColors.primarySoft,
            width: selected ? 1.4 : 1,
          ),
        ),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(icon, size: 20, color: selected ? orange : AppColors.muted),

            const SizedBox(width: 5),

            Flexible(
              child: Text(
                nama,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: AppType.caption,
                  fontWeight: selected ? FontWeight.w600 : FontWeight.w500,
                  color: selected ? orange : dark,
                ),
              ),
            ),

            if (selected) ...[
              const SizedBox(width: 4),
              const Icon(Icons.circle, size: 5, color: orange),
            ],
          ],
        ),
      ),
    );
  }
}
