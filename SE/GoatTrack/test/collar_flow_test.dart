import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kambingku/pages/informasi_smart_collar_page.dart';
import 'package:kambingku/services/api_service.dart';
import 'package:kambingku/theme/app_theme.dart';
import 'package:kambingku/utils/app_time.dart';

void main() {
  tearDown(() {
    ApiService.client.close();
    ApiService.client = http.Client();
  });

  testWidgets('Collar belum tersedia: pengguna tidak diminta mengisi MAC', (
    tester,
  ) async {
    ApiService.client = MockClient((request) async {
      expect(request.method, 'GET');
      return http.Response(jsonEncode({'items': [], 'total': 0}), 200);
    });
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: const InformasiSmartCollarPage(),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.textContaining('Hubungi tim GoatTrack'), findsOneWidget);
    expect(find.text('Tambah perangkat'), findsNothing);
    expect(find.byType(TextFormField), findsNothing);
    expect(find.textContaining('MAC'), findsNothing);
  });

  testWidgets(
    'Peternak memilih collar tim dan menyimpan pemasangan tanpa MAC',
    (tester) async {
      tester.view.physicalSize = const Size(1080, 2400);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      Map<String, dynamic>? session;
      final requests = <String>[];
      final today = AppTime.now();
      final tomorrow = today.add(const Duration(days: 1));
      ApiService.client = MockClient((request) async {
        requests.add('${request.method} ${request.url.path}');
        if (request.method == 'POST') {
          expect(request.url.path, '/api/v1/sessions');
          final body = jsonDecode(request.body) as Map<String, dynamic>;
          expect(body['device_id'], 'GT-COLLAR-UJI');
          expect(body['goat_id'], 42);
          expect(body.containsKey('mac_address'), isFalse);
          expect(body.containsKey('end_time'), isFalse);
          expect(body['start_time'], AppTime.toUtc(tomorrow, 12, 30));
          session = {
            'id': 7,
            'goat_id': 42,
            'goat_name': 'Kambing uji',
            'device_id': 'GT-COLLAR-UJI',
            'start_time': body['start_time'],
            'end_time': null,
            'status': 'Active',
          };
          return http.Response(jsonEncode(session), 201);
        }
        final devices = [
          {
            'id': 'GT-COLLAR-UJI',
            'mac_address': '02:00:00:00:00:01',
            'status': 'Active',
            'last_sync_at': null,
            'last_received_at': null,
            'active_session': session,
          },
        ];
        final goats = [
          {
            'goat_id': 42,
            'name_or_tag': 'Kambing uji',
            'age_months': null,
            'gender': 'Betina',
            'physical_traits': null,
            'active_session': null,
            'last_recording_at': null,
          },
        ];
        final items = request.url.path.endsWith('/devices') ? devices : goats;
        return http.Response(
          jsonEncode({'items': items, 'total': items.length}),
          200,
        );
      });
      await tester.pumpWidget(
        MaterialApp(
          theme: AppTheme.light,
          home: const InformasiSmartCollarPage(),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('Pilih collar'), findsOneWidget);
      expect(find.text('Tambah perangkat'), findsNothing);
      expect(find.textContaining('MAC'), findsNothing);
      expect(find.textContaining('02:00:00:00:00:01'), findsNothing);
      await tester.tap(find.text('Pasangkan ke kambing'));
      await tester.pumpAndSettle();
      expect(find.text('Pasang Collar'), findsOneWidget);
      expect(find.textContaining('MAC'), findsNothing);
      expect(find.text('Penggunaan sudah selesai'), findsNothing);
      await tester.tap(find.text('Waktu pemasangan (WITA)'));
      await tester.pumpAndSettle();
      final dateDialog = find.byType(DatePickerDialog);
      final picker = tester.widget<DatePickerDialog>(dateDialog);
      expect(AppTime.date(picker.initialDate!), AppTime.date(today));
      expect(picker.lastDate.isAfter(tomorrow), isTrue);
      Navigator.of(tester.element(dateDialog)).pop(tomorrow);
      await tester.pumpAndSettle();
      Navigator.of(
        tester.element(find.byType(TimePickerDialog)),
      ).pop(const TimeOfDay(hour: 12, minute: 30));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Simpan pemasangan'));
      await tester.pumpAndSettle();
      expect(find.text('Kambing uji'), findsOneWidget);
      expect(find.text('Selesaikan penggunaan'), findsOneWidget);
      expect(find.text('Pasangkan ke kambing'), findsNothing);
      expect(requests.where((r) => r == 'POST /api/v1/devices'), isEmpty);
      expect(tester.takeException(), isNull);
    },
  );
}
