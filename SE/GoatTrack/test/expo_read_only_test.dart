import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kambingku/config/api_config.dart';
import 'package:kambingku/models/care_note.dart';
import 'package:kambingku/pages/daftar_catatan_page.dart';
import 'package:kambingku/pages/daftar_kambing_page.dart';
import 'package:kambingku/pages/home_page.dart';
import 'package:kambingku/pages/informasi_smart_collar_page.dart';
import 'package:kambingku/pages/profil_kambing_page.dart';
import 'package:kambingku/pages/riwayat_penggunaan_page.dart';
import 'package:kambingku/services/api_service.dart';
import 'package:kambingku/theme/app_theme.dart';

Map<String, dynamic> _goat({Map<String, dynamic>? activeSession}) => {
  'goat_id': 42,
  'name_or_tag': 'Bintik',
  'age_months': 14,
  'gender': 'Betina',
  'physical_traits': 'Putih bercak cokelat',
  'active_session': activeSession,
  'last_recording_at': '2026-11-21T07:50:00Z',
};

final _session = <String, dynamic>{
  'id': 7,
  'goat_id': 42,
  'goat_name': 'Bintik',
  'device_id': 'GT-COLLAR-01',
  'start_time': '2026-11-21T01:00:00Z',
  'end_time': null,
  'status': 'Active',
};

final _note = <String, dynamic>{
  'id': 10,
  'goat_id': 42,
  'user_id': 1,
  'user_name': 'Peternak Demo',
  'goat_name': 'Bintik',
  'record_type': 'Kondisi',
  'title': 'Kambing aktif merumput',
  'description': 'Nafsu makan baik.',
  'event_time': '2026-11-21T03:00:00Z',
  'created_at': '2026-11-21T03:00:00Z',
};

void main() {
  setUp(() {
    ApiConfig.expoReadOnlyOverride = true;
  });

  tearDown(() {
    ApiConfig.expoReadOnlyOverride = null;
    ApiService.client.close();
    ApiService.client = http.Client();
  });

  test('ApiConfig.expoReadOnly defaults to false without dart-define', () {
    ApiConfig.expoReadOnlyOverride = null;
    expect(
      ApiConfig.expoReadOnly,
      const bool.fromEnvironment('EXPO_READ_ONLY', defaultValue: false),
    );
  });

  test('ApiService blocks write methods in expo read-only mode', () async {
    var networkCalled = false;
    ApiService.client = MockClient((request) async {
      networkCalled = true;
      return http.Response('{"items":[],"total":0}', 200);
    });

    for (final method in ['POST', 'PUT', 'PATCH', 'DELETE']) {
      await expectLater(
        ApiService.request(method, '/api/v1/goats', body: {'name_or_tag': 'X'}),
        throwsA(isA<ApiException>().having((e) => e.statusCode, 'status', 403)),
      );
      expect(networkCalled, isFalse);
    }

    final getResult = await ApiService.request('GET', '/api/v1/goats');
    expect(networkCalled, isTrue);
    expect(getResult['total'], 0);
  });

  testWidgets('Read-only mode hides write controls across all screens', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    var collarAttached = true;
    ApiService.client = MockClient((request) async {
      final path = request.url.path;
      expect(request.method, 'GET');
      if (path.contains('/activity-summary')) {
        return http.Response(
          jsonEncode({'has_data': false, 'activities': []}),
          200,
        );
      }
      if (path.endsWith('/goats/42')) {
        return http.Response(
          jsonEncode(_goat(activeSession: _session)),
          200,
        );
      }
      if (path.endsWith('/care-logs/10')) {
        return http.Response(jsonEncode(_note), 200);
      }
      if (path.endsWith('/goats')) {
        final items = [_goat(activeSession: _session)];
        return http.Response(
          jsonEncode({'items': items, 'total': items.length}),
          200,
        );
      }
      if (path.endsWith('/devices')) {
        final items = [
          {
            'id': 'GT-COLLAR-01',
            'status': 'Active',
            'last_received_at': '2026-11-21T07:50:00Z',
            'active_session': collarAttached ? _session : null,
          },
        ];
        return http.Response(
          jsonEncode({'items': items, 'total': items.length}),
          200,
        );
      }
      if (path.endsWith('/sessions')) {
        return http.Response(
          jsonEncode({'items': [_session], 'total': 1}),
          200,
        );
      }
      if (path.endsWith('/care-logs')) {
        return http.Response(
          jsonEncode({'items': [_note], 'total': 1}),
          200,
        );
      }
      return http.Response('{}', 404);
    });

    // 1. DashboardTab shows read-only banner
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: const Scaffold(body: DashboardTab(initialGoatId: 42)),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.textContaining('Mode pengunjung (baca saja)'), findsOneWidget);

    // 2. DaftarKambingPage hides FAB and disables swipe-to-delete
    await tester.pumpWidget(
      MaterialApp(theme: AppTheme.light, home: const DaftarKambingPage()),
    );
    await tester.pumpAndSettle();
    expect(find.textContaining('Mode pengunjung (baca saja)'), findsOneWidget);
    expect(find.text('Tambah kambing'), findsNothing);
    await tester.drag(find.text('Bintik'), const Offset(-180, 0));
    await tester.pumpAndSettle();
    expect(find.text('Hapus'), findsNothing);

    // 3. ProfilKambingPage hides Edit & Tambah catatan, keeps read links
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: ProfilKambingPage(
          kambing: ApiService.goatView(_goat(activeSession: _session)),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.textContaining('Mode pengunjung (baca saja)'), findsOneWidget);
    expect(find.text('Edit'), findsNothing);
    expect(find.text('Tambah catatan'), findsNothing);
    expect(find.text('Lihat aktivitas'), findsOneWidget);
    expect(find.text('Lihat riwayat penggunaan'), findsOneWidget);
    expect(find.text('Lihat semua catatan'), findsOneWidget);

    // 4. InformasiSmartCollarPage hides Selesaikan penggunaan & Pasangkan
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: const InformasiSmartCollarPage(),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.textContaining('Mode pengunjung (baca saja)'), findsOneWidget);
    expect(find.text('Selesaikan penggunaan'), findsNothing);
    expect(find.text('Lihat riwayat penggunaan'), findsOneWidget);

    collarAttached = false;
    await tester.drag(find.byType(ListView), const Offset(0, 300));
    await tester.pumpAndSettle();
    expect(find.text('Pasangkan ke kambing'), findsNothing);

    // 5. RiwayatPenggunaanPage hides Selesaikan penggunaan
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: const RiwayatPenggunaanPage(goatId: 42),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.textContaining('Mode pengunjung (baca saja)'), findsOneWidget);
    expect(find.text('Selesaikan penggunaan'), findsNothing);

    // 6. DaftarCatatanPage hides Tambah catatan and detail Ubah/Hapus
    await tester.pumpWidget(
      MaterialApp(theme: AppTheme.light, home: const DaftarCatatanPage()),
    );
    await tester.pumpAndSettle();
    expect(find.textContaining('Mode pengunjung (baca saja)'), findsOneWidget);
    expect(find.text('Tambah catatan'), findsNothing);
    await tester.tap(find.text(Catatan.fromJson(_note).judul));
    await tester.pumpAndSettle();
    expect(find.text('Detail Catatan'), findsOneWidget);
    expect(find.text('Ubah'), findsNothing);
    expect(find.text('Hapus'), findsNothing);
    expect(tester.takeException(), isNull);
  });
}
