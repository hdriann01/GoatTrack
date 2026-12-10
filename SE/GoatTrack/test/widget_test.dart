import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package:kambingku/main.dart';
import 'package:kambingku/services/api_service.dart';
import 'package:kambingku/services/auth_service.dart';

void main() {
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));
  tearDown(() async {
    await AuthService.clearSession();
    AuthService.client.close();
    AuthService.client = http.Client();
    ApiService.client.close();
    ApiService.client = http.Client();
  });

  testWidgets('Login wajib diisi sebelum menghubungi backend', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(const MyApp());
    await tester.pumpAndSettle();
    expect(find.byType(TextField), findsNWidgets(2));
    await tester.tap(find.widgetWithText(FilledButton, 'Masuk'));
    await tester.pump();
    expect(find.text('Email dan kata sandi wajib diisi'), findsOneWidget);
  });

  const userJson = '{"id":1,"name":"Penguji","email":"uji@example.test"}';

  testWidgets('Buka ulang masuk ke dashboard dan Keluar menghapus sesi', (
    tester,
  ) async {
    final authPaths = <String>[];
    var logoutAttempts = 0;
    AuthService.client = MockClient((request) async {
      authPaths.add(request.url.path);
      if (request.url.path == '/login/') {
        return http.Response(
          '{"access_token":"gt_session_uji","token_type":"bearer","user":$userJson}',
          200,
        );
      }
      expect(request.headers['Authorization'], 'Bearer gt_session_uji');
      if (request.url.path == '/auth/logout') {
        expect(request.method, 'POST');
        return http.Response('', ++logoutAttempts == 1 ? 503 : 204);
      }
      return http.Response(userJson, 200);
    });
    ApiService.client = MockClient((request) async {
      expect(request.headers['Authorization'], 'Bearer gt_session_uji');
      return http.Response('{"items":[],"total":0}', 200);
    });

    await tester.pumpWidget(const MyApp());
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).first, 'uji@example.test');
    await tester.enterText(find.byType(TextField).last, 'kata-sandi-uji');
    await tester.tap(find.widgetWithText(FilledButton, 'Masuk'));
    await tester.pumpAndSettle();
    expect(find.text('Aktivitas Kambing'), findsOneWidget);

    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pumpWidget(const MyApp());
    await tester.pumpAndSettle();
    expect(authPaths, ['/login/', '/auth/me']);
    expect(find.text('Aktivitas Kambing'), findsOneWidget);

    await tester.tap(find.byTooltip('Keluar'));
    await tester.pumpAndSettle();
    expect(
      find.text('Sesi belum berhasil diakhiri. Coba lagi.'),
      findsOneWidget,
    );
    expect(find.text('Aktivitas Kambing'), findsOneWidget);
    await tester.tap(find.byTooltip('Keluar'));
    await tester.pumpAndSettle();
    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pumpWidget(const MyApp());
    await tester.pumpAndSettle();
    expect(authPaths, ['/login/', '/auth/me', '/auth/logout', '/auth/logout']);
    expect(find.byType(TextField), findsNWidgets(2));
  });

  testWidgets('Gangguan backend bisa dicoba ulang dan token 401 dihapus', (
    tester,
  ) async {
    var restoreAttempts = 0;
    AuthService.client = MockClient((request) async {
      if (request.url.path == '/login/') {
        return http.Response(
          '{"access_token":"token-uji","token_type":"bearer","user":$userJson}',
          200,
        );
      }
      expect(request.headers['Authorization'], 'Bearer token-uji');
      return http.Response('{}', ++restoreAttempts == 1 ? 503 : 401);
    });
    await AuthService.login('uji@example.test', 'kata-sandi-uji');

    await tester.pumpWidget(const MyApp());
    await tester.pumpAndSettle();
    expect(find.text('Coba lagi'), findsOneWidget);
    await tester.tap(find.text('Coba lagi'));
    await tester.pumpAndSettle();
    expect(find.byType(TextField), findsNWidgets(2));

    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pumpWidget(const MyApp());
    await tester.pumpAndSettle();
    expect(restoreAttempts, 2);
  });
}
