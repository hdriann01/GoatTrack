import '../utils/app_time.dart';

/// Data catatan dari respons API, terpisah dari formulir tampilan.
class Catatan {
  final String id;
  final int goatId;
  final int userId;
  final String kambing;
  final String? photoVersion;
  final String kategori;
  final String judul;
  final String deskripsi;
  final DateTime tanggal;

  Catatan({
    required this.id,
    required this.goatId,
    required this.userId,
    required this.kambing,
    this.photoVersion,
    required this.kategori,
    required this.judul,
    required this.deskripsi,
    required this.tanggal,
  });
  factory Catatan.fromJson(Map<String, dynamic> data) => Catatan(
    id: '${data['id']}',
    goatId: data['goat_id'] as int,
    userId: data['user_id'] as int,
    kambing: data['goat_name'] as String,
    photoVersion: data['photo_version'] as String?,
    kategori: data['record_type'] as String,
    judul: data['title'] as String,
    deskripsi: data['description'] as String? ?? '-',
    tanggal: AppTime.wita(data['event_time'] as String),
  );
}

// TAMBAH CATATAN PAGE
