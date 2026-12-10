import '../utils/app_time.dart';
import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:kambingku/config/api_config.dart';
import 'package:kambingku/services/auth_service.dart';

class ApiException implements Exception {
  const ApiException(this.message, [this.statusCode]);
  final String message;
  final int? statusCode;
  @override
  String toString() => message;
}

class ApiService {
  static http.Client client = http.Client();
  static void Function()? onSessionExpired;

  static Future<dynamic> request(
    String method,
    String path, {
    Map<String, dynamic>? body,
    Map<String, dynamic>? query,
  }) async {
    final normalizedMethod = method.toUpperCase();
    if (ApiConfig.expoReadOnly &&
        normalizedMethod != 'GET' &&
        normalizedMethod != 'HEAD') {
      throw const ApiException(
        'Mode pengunjung aktif: perubahan data dinonaktifkan.',
        403,
      );
    }
    final uri = Uri.parse('${ApiConfig.baseUrl}$path').replace(
      queryParameters: query == null
          ? null
          : {
              for (final e in query.entries)
                if (e.value != null) e.key: '${e.value}',
            },
    );
    final request = http.Request(method, uri)
      ..headers.addAll({
        'Content-Type': 'application/json',
        ...AuthService.authorizationHeaders,
      });
    if (body != null) request.body = jsonEncode(body);
    final http.Response response;
    try {
      response = await client
          .send(request)
          .then(http.Response.fromStream)
          .timeout(const Duration(seconds: 20));
    } on TimeoutException {
      throw const ApiException('Server terlalu lama merespons. Coba lagi.');
    } on http.ClientException {
      throw const ApiException(
        'Koneksi gagal. Periksa Wi-Fi dan backend di laptop.',
      );
    }
    if (response.statusCode == 401) {
      final authorization = request.headers['Authorization'];
      if (authorization != null &&
          authorization == AuthService.authorizationHeaders['Authorization']) {
        await AuthService.clearSession();
        onSessionExpired?.call();
      }
      throw const ApiException(
        'Sesi login berakhir. Silakan masuk kembali.',
        401,
      );
    }
    dynamic data;
    if (response.body.isNotEmpty) {
      try {
        data = jsonDecode(response.body);
      } on FormatException {
        throw const ApiException('Respons server belum sesuai. Coba lagi.');
      }
    }
    if (response.statusCode >= 200 && response.statusCode < 300) return data;
    final detail = data is Map ? data['detail'] : null;
    throw ApiException(
      detail is String
          ? detail
          : response.statusCode == 422
          ? 'Isian belum sesuai. Periksa nama, pilihan data, dan waktu.'
          : 'Data belum berhasil diproses. Coba lagi.',
      response.statusCode,
    );
  }

  static Future<List<Map<String, dynamic>>> all(
    String path, {
    Map<String, dynamic> query = const {},
  }) async {
    final items = <Map<String, dynamic>>[];
    var offset = 0;
    while (true) {
      final data = await request(
        'GET',
        path,
        query: {...query, 'limit': 100, 'offset': offset},
      );
      final page = (data['items'] as List).cast<Map<String, dynamic>>();
      items.addAll(page);
      offset += page.length;
      if (page.isEmpty || offset >= (data['total'] as num)) break;
    }
    return items;
  }

  static Future<List<Map<String, String>>> goats() async =>
      (await all('/api/v1/goats')).map(goatView).toList();

  static Future<Map<String, String>> goat(int id) async =>
      goatView(await request('GET', '/api/v1/goats/$id'));

  static Future<void> deleteGoat(int id) async {
    await request('DELETE', '/api/v1/goats/$id');
  }

  static Map<String, String> goatView(Map<String, dynamic> goat) {
    final session = goat['active_session'] as Map<String, dynamic>?;
    return {
      'id': '${goat['goat_id']}',
      if (goat['photo_version'] case final String version)
        'photo_version': version,
      'nama': goat['name_or_tag'] as String,
      'usia': goat['age_months'] == null ? '' : '${goat['age_months']} bulan',
      'jenis_kelamin': goat['gender'] as String,
      'ciri_fisik': goat['physical_traits'] as String? ?? '',
      'tanggal': AppTime.stamp(goat['last_recording_at'] as String?),
      'perangkat': session?['device_id'] as String? ?? 'Belum terpasang',
      'status': session == null ? 'Tidak memakai collar' : 'Terpasang collar',
      'session_id': session == null ? '' : '${session['id']}',
    };
  }
}
