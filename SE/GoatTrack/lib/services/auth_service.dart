import 'dart:async';
import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;
import 'package:kambingku/config/api_config.dart';
import 'package:kambingku/models/user.dart';

class LoginException implements Exception {
  const LoginException(this.message);
  final String message;
}

class AuthService {
  static const _storage = FlutterSecureStorage();
  static const _tokenKey = 'goattrack.access_token:${ApiConfig.baseUrl}';
  static http.Client client = http.Client();
  static String? _accessToken;
  static User? _currentUser;

  static User? get currentUser => _currentUser;

  static Map<String, String> get authorizationHeaders => {
    if (_accessToken != null) 'Authorization': 'Bearer $_accessToken',
  };

  static Future<void> clearSession() async {
    _accessToken = null;
    _currentUser = null;
    await _storage.delete(key: _tokenKey);
  }

  static Future<void> logout() async {
    final token = _accessToken;
    if (token != null && token.startsWith('gt_session_')) {
      final response = await _send(
        () => client.post(
          Uri.parse(ApiConfig.logout),
          headers: {'Authorization': 'Bearer $token'},
        ),
      );
      if (response.statusCode != 204 && response.statusCode != 401) {
        throw const LoginException('Sesi belum berhasil diakhiri. Coba lagi.');
      }
    }
    await clearSession();
  }

  static Future<http.Response> _send(
    Future<http.Response> Function() request,
  ) async {
    try {
      return await request().timeout(const Duration(seconds: 15));
    } on TimeoutException {
      throw const LoginException('Server terlalu lama merespons. Coba lagi.');
    } on http.ClientException {
      throw const LoginException(
        'Koneksi ke server gagal. Periksa Wi-Fi dan backend.',
      );
    }
  }

  static Future<User?> restoreSession() async {
    final token = await _storage.read(key: _tokenKey);
    if (token == null || token.isEmpty) return null;

    final response = await _send(
      () => client.get(
        Uri.parse(ApiConfig.currentUser),
        headers: {'Authorization': 'Bearer $token'},
      ),
    );
    if (response.statusCode == 401) {
      await clearSession();
      return null;
    }
    if (response.statusCode != 200) {
      throw const LoginException('Sesi belum bisa diperiksa. Coba lagi.');
    }
    final user = User.fromJson(
      jsonDecode(response.body) as Map<String, dynamic>,
    );
    _accessToken = token;
    _currentUser = user;
    return user;
  }

  static Future<User> login(String email, String password) async {
    final response = await _send(
      () => client.post(
        Uri.parse(ApiConfig.login),
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode({'email': email.trim(), 'password': password}),
      ),
    );

    if (response.statusCode == 401) {
      throw const LoginException('Email atau kata sandi salah.');
    }
    if (response.statusCode == 503) {
      throw const LoginException(
        'Database belum tersedia. Periksa layanan MySQL di laptop.',
      );
    }
    if (response.statusCode != 200) {
      throw const LoginException('Login belum berhasil. Coba lagi.');
    }

    try {
      final data = jsonDecode(response.body) as Map<String, dynamic>;
      final token = data['access_token'] as String;
      if (token.isEmpty || data['token_type'] != 'bearer') {
        throw const FormatException('Token login tidak valid.');
      }
      final user = User.fromJson(data['user'] as Map<String, dynamic>);
      await _storage.write(key: _tokenKey, value: token);
      _accessToken = token;
      _currentUser = user;
      return user;
    } on FormatException {
      throw const LoginException('Respons login dari server tidak sesuai.');
    } on TypeError {
      throw const LoginException('Respons login dari server tidak sesuai.');
    }
  }
}
