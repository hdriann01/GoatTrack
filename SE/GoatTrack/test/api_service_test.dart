import 'package:kambingku/utils/app_time.dart';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kambingku/services/api_service.dart';

void main() {
  tearDown(() {
    ApiService.client.close();
    ApiService.client = http.Client();
    ApiService.onSessionExpired = null;
  });

  test('Waktu masukan WITA diubah ke UTC tanpa bergantung zona HP', () {
    expect(
      AppTime.toUtc(DateTime(2026, 11, 14), 0, 0),
      '2026-11-13T16:00:00.000Z',
    );
    final display = AppTime.wita('2026-11-13T16:00:00Z');
    expect(AppTime.date(display), '2026-11-14');
    expect(AppTime.clock(display), '00:00');
  });

  test('Semua halaman daftar dibaca dan ID API tetap dipertahankan', () async {
    final offsets = <String>[];
    ApiService.client = MockClient((request) async {
      final offset = request.url.queryParameters['offset']!;
      offsets.add(offset);
      return http.Response(
        jsonEncode({
          'items': [
            {'id': offset == '0' ? 41 : 72},
          ],
          'total': 2,
          'limit': 100,
          'offset': int.parse(offset),
        }),
        200,
      );
    });
    final rows = await ApiService.all('/api/v1/care-logs');
    expect(rows.map((r) => r['id']), [41, 72]);
    expect(offsets, ['0', '1']);
  });

  test('Penyimpanan mengirim data yang dipilih pengguna', () async {
    ApiService.client = MockClient((request) async {
      expect(request.method, 'POST');
      expect(request.url.path, '/api/v1/goats');
      expect(jsonDecode(request.body)['name_or_tag'], 'Kambing terdaftar');
      return http.Response('{"goat_id":42}', 201);
    });
    final data = await ApiService.request(
      'POST',
      '/api/v1/goats',
      body: {'name_or_tag': 'Kambing terdaftar', 'gender': 'Betina'},
    );
    expect(data['goat_id'], 42);
  });

  test(
    'Kegagalan server tidak diubah menjadi respons sukses atau contoh',
    () async {
      ApiService.client = MockClient(
        (_) async =>
            http.Response('{"detail":"Database belum tersedia."}', 503),
      );
      await expectLater(
        ApiService.request('GET', '/api/v1/goats'),
        throwsA(isA<ApiException>().having((e) => e.statusCode, 'status', 503)),
      );
    },
  );
}
