import '../widgets/app_header.dart';
import '../widgets/goat_avatar.dart';
import '../widgets/read_only_banner.dart';
import '../models/care_note.dart';
import '../theme/app_theme.dart';
import 'package:flutter/material.dart';

class DetailCatatanPage extends StatelessWidget {
  const DetailCatatanPage({
    super.key,
    required this.catatan,
    required this.onKembali,
    this.actions = const [],
  });

  final Catatan catatan;
  final VoidCallback onKembali;
  final List<Widget> actions;

  static const Color orange = AppColors.primary;
  static const Color dark = AppColors.text;
  static const Color grey = AppColors.muted;

  String get idKambing => catatan.goatId.toString();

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

  String formatWaktu(DateTime value) {
    return '${value.hour.toString().padLeft(2, '0')}.'
        '${value.minute.toString().padLeft(2, '0')} WITA';
  }

  @override
  Widget build(BuildContext context) {
    final kondisi = catatan.kategori == 'Kondisi';

    return Column(
      children: [
        // HEADER DETAIL
        AppHeader(
          title: 'Detail Catatan',
          subtitle: 'Arsip data pemeliharaan',
          onBack: onKembali,
        ),
        if (actions.isNotEmpty)
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 14),
            child: Align(
              alignment: Alignment.centerRight,
              child: Wrap(spacing: 8, children: actions),
            ),
          ),

        Expanded(
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(14, 12, 14, 22),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const ReadOnlyBanner(margin: EdgeInsets.only(bottom: 14)),
                // BADGE KATEGORI
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 8,
                    vertical: 5,
                  ),
                  decoration: BoxDecoration(
                    color: kondisi ? AppColors.primarySoft : AppColors.blueSoft,
                    borderRadius: BorderRadius.circular(20),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(
                        kondisi ? Icons.health_and_safety : Icons.eco,
                        size: 20,
                        color: kondisi ? orange : AppColors.blue,
                      ),

                      const SizedBox(width: 4),

                      Text(
                        catatan.kategori,
                        style: TextStyle(
                          fontSize: AppType.caption,
                          fontWeight: FontWeight.w600,
                          color: kondisi ? orange : AppColors.blue,
                        ),
                      ),
                    ],
                  ),
                ),

                const SizedBox(height: 9),

                // JUDUL
                Text(
                  catatan.judul,
                  style: const TextStyle(
                    fontSize: AppType.heading,
                    fontWeight: FontWeight.bold,
                    color: dark,
                  ),
                ),

                const SizedBox(height: 17),

                _judulBagian('KAMBING'),

                const SizedBox(height: 7),

                // KARTU KAMBING
                Container(
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: AppColors.border),
                    boxShadow: [
                      BoxShadow(
                        color: Colors.black.withValues(alpha: 0.025),
                        blurRadius: 7,
                        offset: const Offset(0, 2),
                      ),
                    ],
                  ),
                  child: Row(
                    children: [
                      GoatAvatar(
                        goatId: '${catatan.goatId}',
                        photoVersion: catatan.photoVersion,
                        width: 42,
                        height: 46,
                      ),

                      const SizedBox(width: 10),

                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              catatan.kambing,
                              style: const TextStyle(
                                fontSize: AppType.label,
                                fontWeight: FontWeight.bold,
                                color: dark,
                              ),
                            ),

                            const SizedBox(height: 3),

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
                    ],
                  ),
                ),

                const SizedBox(height: 17),

                _judulBagian('WAKTU KONDISI ATAU KEGIATAN'),

                const SizedBox(height: 7),

                // TANGGAL DAN WAKTU
                Row(
                  children: [
                    Expanded(
                      child: _kartuWaktu(
                        icon: Icons.calendar_today_outlined,
                        label: 'Tanggal',
                        value: formatTanggal(catatan.tanggal),
                      ),
                    ),

                    const SizedBox(width: 8),

                    Expanded(
                      child: _kartuWaktu(
                        icon: Icons.access_time,
                        label: 'Waktu',
                        value: formatWaktu(catatan.tanggal),
                      ),
                    ),
                  ],
                ),

                const SizedBox(height: 17),

                _judulBagian('KETERANGAN'),

                const SizedBox(height: 7),

                // KETERANGAN
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: AppColors.border),
                    boxShadow: [
                      BoxShadow(
                        color: Colors.black.withValues(alpha: 0.025),
                        blurRadius: 7,
                        offset: const Offset(0, 2),
                      ),
                    ],
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Icon(
                            Icons.description_outlined,
                            size: 20,
                            color: orange,
                          ),

                          const SizedBox(width: 6),

                          Expanded(
                            child: Text(
                              catatan.deskripsi,
                              style: const TextStyle(
                                fontSize: AppType.caption,
                                height: 1.6,
                                color: dark,
                              ),
                            ),
                          ),
                        ],
                      ),

                      const SizedBox(height: 15),

                      const Row(
                        children: [
                          Icon(Icons.access_time, size: 20, color: grey),
                          SizedBox(width: 5),
                          Expanded(
                            child: Text(
                              'Dicatat melalui aplikasi GoatTrack.',
                              style: TextStyle(
                                fontSize: AppType.caption,
                                color: grey,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),

                const SizedBox(height: 17),

                // INFORMASI PENYIMPANAN
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(11),
                  decoration: BoxDecoration(
                    color: AppColors.primarySoft,
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: const Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Icon(Icons.info_outline, size: 20, color: orange),

                      SizedBox(width: 7),

                      Expanded(
                        child: Text(
                          'Catatan ini tersimpan di database GoatTrack.',
                          style: TextStyle(
                            fontSize: AppType.caption,
                            height: 1.5,
                            color: AppColors.primary,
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

  // JUDUL BAGIAN DETAIL

  Widget _judulBagian(String teks) {
    return Text(
      teks,
      style: const TextStyle(
        fontSize: AppType.caption,
        fontWeight: FontWeight.w600,
        letterSpacing: 0.3,
        color: AppColors.muted,
      ),
    );
  }

  // KARTU TANGGAL DAN WAKTU

  Widget _kartuWaktu({
    required IconData icon,
    required String label,
    required String value,
  }) {
    return Container(
      padding: const EdgeInsets.all(9),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppColors.border),
      ),
      child: Row(
        children: [
          Container(
            width: 27,
            height: 27,
            decoration: BoxDecoration(
              color: AppColors.primarySoft,
              borderRadius: BorderRadius.circular(7),
            ),
            child: Icon(icon, size: 20, color: orange),
          ),

          const SizedBox(width: 7),

          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  label,
                  style: const TextStyle(
                    fontSize: AppType.caption,
                    color: grey,
                  ),
                ),

                const SizedBox(height: 3),

                FittedBox(
                  fit: BoxFit.scaleDown,
                  alignment: Alignment.centerLeft,
                  child: Text(
                    value,
                    style: const TextStyle(
                      fontSize: AppType.caption,
                      fontWeight: FontWeight.w600,
                      color: dark,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

// KARTU CATATAN
