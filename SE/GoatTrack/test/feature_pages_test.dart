import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kambingku/pages/daftar_kambing_page.dart';
import 'package:kambingku/pages/home_page.dart';
import 'package:kambingku/pages/profil_kambing_page.dart';
import 'package:kambingku/pages/tambah_catatan_page.dart';
import 'package:kambingku/services/api_service.dart';
import 'package:kambingku/widgets/goat_avatar.dart';

Map<String, dynamic> goat(String name) => {
  'goat_id': 42,
  'name_or_tag': name,
  'age_months': null,
  'gender': 'Jantan',
  'physical_traits': null,
  'created_at': '2026-11-14T00:00:00Z',
  'updated_at': '2026-11-14T00:00:00Z',
  'active_session': null,
  'last_recording_at': null,
};

void main() {
  tearDown(() {
    ApiService.client.close();
    ApiService.client = http.Client();
  });

  testWidgets('Tambah kambing memakai ID dari server dan memuat ulang daftar', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1080, 2400);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final rows = <Map<String, dynamic>>[];
    ApiService.client = MockClient((request) async {
      if (request.method == 'POST') {
        final body = jsonDecode(request.body);
        final created = goat(body['name_or_tag']);
        rows.add(created);
        return http.Response(jsonEncode(created), 201);
      }
      return http.Response(
        jsonEncode({'items': rows, 'total': rows.length}),
        200,
      );
    });
    await tester.pumpWidget(const MaterialApp(home: DaftarKambingPage()));
    await tester.pumpAndSettle();
    expect(find.text('0 kambing'), findsOneWidget);
    expect(find.text('Kambing A'), findsNothing);
    await tester.tap(find.text('Tambah kambing'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextFormField).first, 'Kambing nyata');
    await tester.tap(find.text('Simpan'));
    await tester.pumpAndSettle();
    expect(find.text('Kambing nyata'), findsOneWidget);
    expect(find.text('1 kambing'), findsOneWidget);
    expect(tester.widget<GoatAvatar>(find.byType(GoatAvatar)).goatId, '42');
    expect(find.byTooltip('Perbarui daftar kambing'), findsNothing);
    rows.add({...goat('Kambing kedua'), 'goat_id': 43});
    await tester.drag(find.byType(SingleChildScrollView), const Offset(0, 800));
    await tester.pumpAndSettle();
    expect(find.text('Kambing kedua'), findsOneWidget);
  });

  testWidgets(
    'Pemilih kambing pada catatan dapat digulir hingga pilihan terakhir',
    (tester) async {
      tester.view.physicalSize = const Size(360, 700);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final rows = [
        for (var i = 1; i <= 14; i++) {...goat('Kambing $i'), 'goat_id': i},
      ];
      ApiService.client = MockClient(
        (_) async => http.Response(
          jsonEncode({'items': rows, 'total': rows.length}),
          200,
        ),
      );
      await tester.pumpWidget(
        MaterialApp(
          builder: (context, child) => MediaQuery(
            data: MediaQuery.of(
              context,
            ).copyWith(textScaler: const TextScaler.linear(1.3)),
            child: child!,
          ),
          home: const TambahCatatanPage(),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(TextButton, 'Ganti'));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      final menu = find.byType(BottomSheet);
      final lastGoat = find.descendant(
        of: menu,
        matching: find.text('Kambing 14'),
      );
      await tester.scrollUntilVisible(
        lastGoat,
        180,
        scrollable: find.descendant(
          of: menu,
          matching: find.byType(Scrollable),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('Pilih Kambing'), findsOneWidget);
      await tester.tap(lastGoat);
      await tester.pumpAndSettle();
      expect(menu, findsNothing);
      expect(find.text('Kambing 14'), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets(
    'Kartu membuka profil dan geser menampilkan hapus dengan konfirmasi',
    (tester) async {
      final row = goat('Kambing uji');
      var removed = false;
      var deleteAttempts = 0;
      ApiService.client = MockClient((request) async {
        if (request.method == 'DELETE') {
          expect(request.url.path, '/api/v1/goats/42');
          if (++deleteAttempts == 1) {
            return http.Response('{"detail":"Collar masih aktif."}', 409);
          }
          removed = true;
          return http.Response('', 204);
        }
        if (request.url.path.endsWith('/goats/42')) {
          return http.Response(jsonEncode(row), 200);
        }
        final items = request.url.path.endsWith('/goats') && !removed
            ? [row]
            : [];
        return http.Response(
          jsonEncode({'items': items, 'total': items.length}),
          200,
        );
      });
      await tester.pumpWidget(const MaterialApp(home: DaftarKambingPage()));
      await tester.pumpAndSettle();
      expect(find.text('Daftar Kambing'), findsOneWidget);
      expect(find.text('Profil'), findsNothing);
      expect(find.text('Hapus'), findsNothing);

      final goatName = find.text('Kambing uji');
      await tester.tap(goatName);
      await tester.pumpAndSettle();
      expect(find.byType(ProfilKambingPage), findsOneWidget);
      expect(tester.widget<GoatAvatar>(find.byType(GoatAvatar)).goatId, '42');
      await tester.tap(find.text('Edit'));
      await tester.pumpAndSettle();
      expect(find.text('Edit Profil Kambing'), findsOneWidget);
      expect(tester.widget<GoatAvatar>(find.byType(GoatAvatar)).goatId, '42');
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();

      await tester.drag(goatName, const Offset(-180, 0));
      await tester.pumpAndSettle();
      final delete = find.text('Hapus');
      expect(delete, findsOneWidget);
      expect(deleteAttempts, 0);
      await tester.tap(delete);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Batal'));
      await tester.pumpAndSettle();
      expect(deleteAttempts, 0);

      for (var i = 0; i < 2; i++) {
        await tester.tap(delete);
        await tester.pumpAndSettle();
        await tester.tap(
          find.descendant(of: find.byType(AlertDialog), matching: delete),
        );
        await tester.pumpAndSettle();
        if (i == 0) {
          expect(goatName, findsOneWidget);
          expect(find.text('Collar masih aktif.'), findsOneWidget);
        }
      }
      expect(goatName, findsNothing);
      expect(find.text('0 kambing'), findsOneWidget);
    },
  );

  testWidgets('Foto di kartu Dashboard mengikuti kambing yang dipilih', (
    tester,
  ) async {
    final rows = [
      {...goat('Bintik'), 'photo_version': 'foto-bintik'},
      {...goat('Putih'), 'goat_id': 43, 'photo_version': 'foto-putih'},
    ];
    ApiService.client = MockClient((request) async {
      final data = request.url.path.endsWith('/goats')
          ? {'items': rows, 'total': rows.length}
          : {'has_data': false, 'activities': []};
      return http.Response(jsonEncode(data), 200);
    });
    await tester.pumpWidget(
      const MaterialApp(home: Scaffold(body: DashboardTab(initialGoatId: 42))),
    );
    await tester.pumpAndSettle();
    var avatar = tester.widget<GoatAvatar>(find.byType(GoatAvatar));
    expect(avatar.goatId, '42');
    expect(avatar.photoVersion, 'foto-bintik');

    await tester.tap(find.text('Ganti kambing'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Putih'));
    await tester.pumpAndSettle();

    avatar = tester.widget<GoatAvatar>(find.byType(GoatAvatar));
    expect(avatar.goatId, '43');
    expect(avatar.photoVersion, 'foto-putih');
  });

  testWidgets(
    'Dashboard menampilkan lima kelas dan keadaan belum ada prediksi',
    (tester) async {
      tester.view.physicalSize = const Size(1080, 2400);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      var pauseSeconds = 0.0;
      ApiService.client = MockClient((request) async {
        if (request.url.path.endsWith('/goats')) {
          return http.Response(
            jsonEncode({
              'items': [goat('Kambing nyata')],
              'total': 1,
            }),
            200,
          );
        }
        expect(request.url.queryParameters['goat_id'], '42');
        return http.Response(
          jsonEncode({
            'has_data': false,
            'first_window_at': null,
            'last_window_at': null,
            'received_at': null,
            'upload_pause_seconds': pauseSeconds,
            'activities': [
              for (final label in [
                'Makan/Merumput',
                'Berjalan',
                'Tidak Aktif',
                'Berlari',
                'Berkelahi',
              ])
                {'label': label, 'duration_seconds': 0},
            ],
          }),
          200,
        );
      });
      await tester.pumpWidget(
        const MaterialApp(
          home: Scaffold(body: DashboardTab(initialGoatId: 42)),
        ),
      );
      await tester.pumpAndSettle();
      for (final label in [
        'Makan/Merumput',
        'Berjalan',
        'Tidak Aktif',
        'Berlari',
        'Berkelahi',
      ]) {
        expect(find.text(label), findsOneWidget);
      }
      expect(
        find.text('Belum ada hasil klasifikasi untuk tanggal ini.'),
        findsOneWidget,
      );
      final pauseNote = find.text(
        'Jeda perekaman untuk pengiriman data · 4 menit 20 detik',
      );
      expect(pauseNote, findsNothing);

      pauseSeconds = 260;
      expect(find.byTooltip('Perbarui aktivitas'), findsNothing);
      await tester.drag(find.byType(ListView), const Offset(0, 800));
      await tester.pumpAndSettle();
      expect(pauseNote, findsOneWidget);
      expect(
        tester.getTopLeft(pauseNote).dy,
        greaterThan(tester.getBottomLeft(find.text('Berkelahi')).dy),
      );
    },
  );
}
