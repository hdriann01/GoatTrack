import 'package:flutter/foundation.dart';

class ApiConfig {
  static const String baseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://192.168.1.24:8000',
  );

  static const bool expoReadOnlyDefault = bool.fromEnvironment(
    'EXPO_READ_ONLY',
    defaultValue: false,
  );

  @visibleForTesting
  static bool? expoReadOnlyOverride;

  /// True for public expo visitor builds where all write actions are disabled.
  static bool get expoReadOnly => expoReadOnlyOverride ?? expoReadOnlyDefault;

  static const String login = '$baseUrl/login/';
  static const String logout = '$baseUrl/auth/logout';
  static const String currentUser = '$baseUrl/auth/me';
}
