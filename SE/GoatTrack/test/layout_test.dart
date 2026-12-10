import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kambingku/theme/app_theme.dart';
import 'package:kambingku/services/api_service.dart';
import 'package:kambingku/widgets/app_header.dart';
import 'package:kambingku/models/care_note.dart';
import 'package:kambingku/pages/login_page.dart';
import 'package:kambingku/pages/home_page.dart';
import 'package:kambingku/pages/daftar_kambing_page.dart';
import 'package:kambingku/pages/profil_kambing_page.dart';
import 'package:kambingku/pages/edit_profil_kambing_page.dart';
import 'package:kambingku/pages/informasi_smart_collar_page.dart';
import 'package:kambingku/pages/catat_penggunaan_collar_page.dart';
import 'package:kambingku/pages/riwayat_penggunaan_page.dart';
import 'package:kambingku/pages/daftar_catatan_page.dart';
import 'package:kambingku/pages/detail_catatan_page.dart';
import 'package:kambingku/pages/tambah_catatan_page.dart';

// Fixture hanya berada dalam pengujian; tidak pernah dikirim ke database.
final goat = <String, dynamic>{
  'goat_id': 42,
  'name_or_tag': 'Kambing uji',
  'age_months': 12,
  'gender': 'Betina',
  'physical_traits': 'Badan putih dan kepala cokelat',
  'active_session': session,
  'last_recording_at': null,
};
final session = <String, dynamic>{
  'id': 3,
  'goat_id': 42,
  'goat_name': 'Kambing uji',
  'device_id': 'UJI-NODE-01',
  'start_time': '2026-11-14T00:00:00Z',
  'end_time': null,
  'status': 'Active',
};
final note = <String, dynamic>{
  'id': 1,
  'goat_id': 42,
  'user_id': 1,
  'user_name': 'Penguji',
  'goat_name': 'Kambing uji',
  'record_type': 'Kondisi',
  'title': 'Pemeriksaan rutin',
  'description': 'Kambing terlihat aktif saat pengamatan.',
  'event_time': '2026-11-14T00:00:00Z',
  'created_at': '2026-11-14T00:00:00Z',
};

void main() {
  setUpAll(() async {
    final loader = FontLoader('Review');
    final windowsDirectory = Platform.environment['WINDIR'] ?? r'C:\Windows';
    loader.addFont(
      Future.value(
        ByteData.sublistView(
          File('$windowsDirectory/Fonts/segoeui.ttf').readAsBytesSync(),
        ),
      ),
    );
    await loader.load();
    final icons = FontLoader('MaterialIcons');
    // Aset proyek mengikuti SDK aktif; tidak bergantung pada drive laptop asal.
    icons.addFont(rootBundle.load('fonts/MaterialIcons-Regular.otf'));
    await icons.load();
  });
  tearDown(() {
    ApiService.client.close();
    ApiService.client = http.Client();
  });

  for (final scale in [1.0, 1.3]) {
    testWidgets('Seluruh halaman pada lebar HP, skala $scale', (tester) async {
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      var collarAttached = true;
      ApiService.client = MockClient((request) async {
        final path = request.url.path;
        dynamic data;
        if (path.contains('activity-summary')) {
          data = {
            'has_data': true,
            'first_window_at': '2026-11-14T00:00:00Z',
            'last_window_at': '2026-11-14T00:05:00Z',
            'received_at': null,
            'activities': [
              for (final label in [
                'Makan/Merumput',
                'Berjalan',
                'Tidak Aktif',
                'Berlari',
                'Berkelahi',
              ])
                {'label': label, 'duration_seconds': 60},
            ],
          };
        } else if (path.endsWith('/goats/42')) {
          data = goat;
        } else if (path.endsWith('/care-logs/1')) {
          data = note;
        } else if (path.endsWith('/goats')) {
          final items = [
            goat,
            for (final (index, name) in [
              'Kapur',
              'Bintik',
              'Moka',
              'Kelabu',
            ].indexed)
              {
                ...goat,
                'goat_id': 43 + index,
                'name_or_tag': name,
                'active_session': null,
              },
          ];
          data = {'items': items, 'total': items.length};
        } else {
          final items = path.contains('/devices')
              ? [
                  {
                    'id': 'UJI-NODE-01',
                    'mac_address': '02:00:00:00:00:01',
                    'status': 'Active',
                    'last_sync_at': null,
                    'last_received_at': '2026-11-21T07:50:00Z',
                    'active_session': collarAttached ? session : null,
                  },
                ]
              : path.contains('/sessions')
              ? [session]
              : path.contains('/care-logs')
              ? [
                  note,
                  {
                    ...note,
                    'id': 2,
                    'goat_id': 43,
                    'goat_name': 'Kapur',
                    'record_type': 'Pemeliharaan',
                    'title': 'Bersihkan kandang',
                    'description': 'Alas kandang diganti pagi ini.',
                  },
                ]
              : [goat];
          data = {'items': items, 'total': items.length};
        }
        return http.Response(jsonEncode(data), 200);
      });
      final pages = <String, Widget>{
        'login': const LoginPage(),
        'dashboard': const HomePage(),
        'kambing': const DaftarKambingPage(),
        'profil': ProfilKambingPage(kambing: ApiService.goatView(goat)),
        'edit_profil': EditProfilKambingPage(
          kambing: ApiService.goatView(goat),
        ),
        'tambah_kambing': const EditProfilKambingPage(kambing: {}, isNew: true),
        'perangkat': const InformasiSmartCollarPage(),
        'pemasangan': const CatatPenggunaanCollarPage(deviceId: 'UJI-NODE-01'),
        'riwayat': const RiwayatPenggunaanPage(goatId: 42),
        'catatan': const DaftarCatatanPage(),
        'detail_catatan': Scaffold(
          body: DetailCatatanPage(
            catatan: Catatan.fromJson(note),
            onKembali: () {},
          ),
        ),
        'form_catatan': const TambahCatatanPage(initialGoatId: 42),
      };
      for (final entry in pages.entries) {
        debugPrint("Memeriksa ${entry.key}, skala $scale");
        final key = GlobalKey();
        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.light.copyWith(
              textTheme: AppTheme.light.textTheme.apply(fontFamily: 'Review'),
              appBarTheme: AppTheme.light.appBarTheme.copyWith(
                titleTextStyle: const TextStyle(
                  fontSize: AppType.heading,
                  color: AppColors.text,
                  fontFamily: 'Review',
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
            builder: (context, child) => MediaQuery(
              data: MediaQuery.of(
                context,
              ).copyWith(textScaler: TextScaler.linear(scale)),
              child: child!,
            ),
            home: RepaintBoundary(key: key, child: entry.value),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull, reason: '${entry.key} awal');
        // Regresi: header yang dahulu berbeda-beda harus setinggi 64.
        for (final match in find.byType(AppHeader).evaluate()) {
          final header = match.widget as AppHeader;
          expect(
            tester.getSize(find.byWidget(header)).height,
            AppTheme.headerHeight,
            reason: 'Tinggi header ${entry.key}',
          );
          expect(
            header.logo != null,
            entry.key == 'dashboard',
            reason: 'Logo kiri hanya ada pada Dashboard',
          );
        }
        for (final match in find.byType(Scaffold).evaluate()) {
          final scaffold = match.widget as Scaffold;
          expect(
            scaffold.backgroundColor ?? Theme.of(match).scaffoldBackgroundColor,
            Colors.white,
            reason: 'Latar ${entry.key} harus putih',
          );
        }
        if (scale == 1 && const bool.fromEnvironment('CAPTURE_UI')) {
          await expectLater(
            find.byKey(key),
            matchesGoldenFile('../build/ui_review/${entry.key}.png'),
          );
        }
        if (entry.key == 'perangkat') {
          expect(find.text('Terpasang'), findsOneWidget);
          expect(find.text('Selesaikan penggunaan'), findsOneWidget);
          expect(find.text('Baterai'), findsNothing);
          expect(find.byTooltip('Perbarui perangkat'), findsNothing);

          await tester.tap(find.text('Selesaikan penggunaan'));
          await tester.pumpAndSettle();
          final calendar = find.byType(DatePickerDialog);
          expect(
            DatePickerTheme.of(tester.element(calendar)).backgroundColor,
            Colors.white,
          );
          if (scale == 1 && const bool.fromEnvironment('CAPTURE_UI')) {
            await expectLater(
              calendar,
              matchesGoldenFile('../build/ui_review/tanggal_lepas_collar.png'),
            );
          }
          await tester.tap(find.widgetWithText(TextButton, 'OK'));
          await tester.pumpAndSettle();
          final clock = find.byType(TimePickerDialog);
          expect(
            TimePickerTheme.of(tester.element(clock)).backgroundColor,
            Colors.white,
          );
          if (scale == 1 && const bool.fromEnvironment('CAPTURE_UI')) {
            await expectLater(
              clock,
              matchesGoldenFile('../build/ui_review/jam_lepas_collar.png'),
            );
          }
          await tester.tap(find.widgetWithText(TextButton, 'OK'));
          await tester.pumpAndSettle();
          final confirmation = find.byType(AlertDialog);
          expect(
            DialogTheme.of(tester.element(confirmation)).backgroundColor,
            Colors.white,
          );
          expect(
            tester.takeException(),
            isNull,
            reason: 'Dialog selesai penggunaan',
          );
          await tester.tap(find.widgetWithText(TextButton, 'Batal'));
          await tester.pumpAndSettle();
          expect(find.text('Terpasang'), findsOneWidget);

          collarAttached = false;
          await tester.drag(find.byType(ListView), const Offset(0, 300));
          await tester.pumpAndSettle();
          expect(find.text('Belum dipasang'), findsOneWidget);
          expect(find.text('Pasangkan ke kambing'), findsOneWidget);
          expect(find.text('Lihat riwayat penggunaan'), findsOneWidget);
          expect(
            tester.takeException(),
            isNull,
            reason: 'Collar belum dipasang',
          );
          if (scale == 1 && const bool.fromEnvironment('CAPTURE_UI')) {
            await expectLater(
              find.byKey(key),
              matchesGoldenFile(
                '../build/ui_review/perangkat_belum_dipasang.png',
              ),
            );
          }
        }
        if (entry.key == 'tambah_kambing') {
          expect(find.byIcon(Icons.account_circle), findsNothing);
          expect(find.widgetWithText(FilledButton, 'Simpan'), findsOneWidget);
        }
        if (entry.key == 'profil') {
          expect(find.text('Profil Kambing'), findsOneWidget);
          expect(find.text('Lihat aktivitas'), findsOneWidget);
          expect(find.text('Terpasang collar'), findsOneWidget);
          final history = find.text('Lihat riwayat penggunaan');
          await tester.ensureVisible(history);
          await tester.tap(history);
          await tester.pumpAndSettle();
          expect(
            tester
                .widget<RiwayatPenggunaanPage>(
                  find.byType(RiwayatPenggunaanPage),
                )
                .goatId,
            42,
          );
          await tester.binding.handlePopRoute();
          await tester.pumpAndSettle();
          expect(find.text('Profil Kambing'), findsOneWidget);
          expect(tester.takeException(), isNull, reason: 'Riwayat dari profil');
        }
        if (entry.key == 'catatan') {
          expect(find.text('Catatan Kambing'), findsOneWidget);
          expect(find.text('Kondisi dan pemeliharaan'), findsNothing);
          expect(find.byTooltip('Notifikasi'), findsNothing);
          expect(find.byIcon(Icons.person), findsNothing);

          await tester.tap(find.widgetWithText(ChoiceChip, 'Kondisi'));
          await tester.pumpAndSettle();
          expect(find.text('Pemeriksaan rutin'), findsOneWidget);
          expect(find.text('Bersihkan kandang'), findsNothing);

          await tester.tap(find.widgetWithText(ChoiceChip, 'Semua'));
          await tester.pumpAndSettle();
          await tester.tap(find.text('Semua kambing'));
          await tester.pumpAndSettle();
          await tester.tap(find.text('Kapur').last);
          await tester.pumpAndSettle();
          expect(find.text('Bersihkan kandang'), findsOneWidget);
          expect(find.text('Pemeriksaan rutin'), findsNothing);

          await tester.tap(find.byType(DropdownButtonFormField<String>));
          await tester.pumpAndSettle();
          await tester.tap(find.text('Semua kambing').last);
          await tester.pumpAndSettle();
          await tester.tap(find.text('Pemeriksaan rutin'));
          await tester.pumpAndSettle();
          expect(find.text('Detail Catatan'), findsOneWidget);
          await tester.tap(find.byTooltip('Kembali'));
          await tester.pumpAndSettle();
          expect(find.text('Catatan Kambing'), findsOneWidget);
        }
        if (entry.key == 'dashboard') {
          await tester.tap(find.text('Ganti kambing'));
          await tester.pumpAndSettle();
          final goatPicker = find.byType(BottomSheet);
          expect(
            Theme.of(
              tester.element(goatPicker),
            ).bottomSheetTheme.modalBackgroundColor,
            Colors.white,
          );
          expect(tester.takeException(), isNull, reason: 'Panel Ganti kambing');
          if (scale == 1 && const bool.fromEnvironment('CAPTURE_UI')) {
            await expectLater(
              goatPicker,
              matchesGoldenFile('../build/ui_review/ganti_kambing.png'),
            );
          }
          await tester.tap(find.widgetWithText(ListTile, 'Kambing uji'));
          await tester.pumpAndSettle();
          expect(goatPicker, findsNothing);

          await tester.tap(find.text('Ubah tanggal'));
          await tester.pumpAndSettle();
          final datePicker = find.byType(DatePickerDialog);
          final dateTheme = DatePickerTheme.of(tester.element(datePicker));
          expect(dateTheme.backgroundColor, Colors.white);
          expect(dateTheme.headerBackgroundColor, Colors.white);
          expect(tester.takeException(), isNull, reason: 'Dialog Ubah tanggal');
          if (scale == 1 && const bool.fromEnvironment('CAPTURE_UI')) {
            await expectLater(
              datePicker,
              matchesGoldenFile('../build/ui_review/ubah_tanggal.png'),
            );
          }
          await tester.binding.handlePopRoute();
          await tester.pumpAndSettle();
          expect(datePicker, findsNothing);
        }
        final scrolls = find.byType(Scrollable);
        if (scrolls.evaluate().isNotEmpty) {
          for (var i = 0; i < 4; i++) {
            await tester.drag(scrolls.first, const Offset(0, -450));
            await tester.pumpAndSettle();
            expect(
              tester.takeException(),
              isNull,
              reason: '${entry.key} gulir $i',
            );
          }
        }
        if (entry.key == 'dashboard') {
          final info = find.text('Info rekaman');
          await tester.ensureVisible(info);
          await tester.tap(info);
          await tester.pumpAndSettle();

          final dialog = find.byType(AlertDialog);
          expect(
            DialogTheme.of(tester.element(dialog)).backgroundColor,
            Colors.white,
          );
          expect(tester.takeException(), isNull, reason: 'Dialog Info rekaman');
          if (scale == 1 && const bool.fromEnvironment('CAPTURE_UI')) {
            await expectLater(
              dialog,
              matchesGoldenFile('../build/ui_review/info_rekaman.png'),
            );
          }

          await tester.tap(find.widgetWithText(TextButton, 'Tutup'));
          await tester.pumpAndSettle();
          expect(dialog, findsNothing);
        }
        await tester.pumpWidget(const SizedBox.shrink());
        await tester.pumpAndSettle();
      }
    });
  }
}
