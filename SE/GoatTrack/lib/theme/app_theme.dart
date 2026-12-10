import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

/// Satu sumber warna, ukuran teks, dan gaya kontrol untuk seluruh aplikasi.
abstract final class AppColors {
  static const primary = Color(0xFFC2410C);
  static const background = Colors.white;
  static const surface = Colors.white;
  static const surfaceSubtle = Color(0xFFF5F8FC);
  static const text = Color(0xFF263143);
  static const muted = Color(0xFF64748B);
  static const border = Color(0xFFE2E8F0);
  static const primarySoft = Color(0xFFFFF0E8);
  static const track = Color(0xFFEEF0F3);
  static const green = Color(0xFF15803D);
  static const greenSoft = Color(0xFFDCFCE7);
  static const blue = Color(0xFF1D4ED8);
  static const blueSoft = Color(0xFFE8EEFB);
  static const purple = Color(0xFF7C3AED);
  static const purpleSoft = Color(0xFFF3E8FF);
  static const red = Color(0xFFBE123C);
  static const redSoft = Color(0xFFFFE4E6);
}

abstract final class AppType {
  static const caption = 13.0;
  static const label = 14.0;
  static const body = 16.0;
  static const heading = 18.0;
  static const pageTitle = 24.0;
}

abstract final class AppTheme {
  static const headerHeight = 64.0;
  static const menuRadius = BorderRadius.all(Radius.circular(12));
  static const _panelScrim = Color(0x73263143);
  static const _panelRadius = Radius.circular(22);
  static const _panelBorder = BorderSide(color: AppColors.border);
  static const _dialogShape = RoundedRectangleBorder(
    borderRadius: BorderRadius.all(_panelRadius),
    side: _panelBorder,
  );
  static const systemUi = SystemUiOverlayStyle(
    statusBarColor: Colors.white,
    statusBarIconBrightness: Brightness.dark,
    statusBarBrightness: Brightness.light,
    systemNavigationBarColor: Colors.white,
    systemNavigationBarIconBrightness: Brightness.dark,
  );

  static ThemeData get light {
    final scheme = ColorScheme.fromSeed(seedColor: AppColors.primary).copyWith(
      primary: AppColors.primary,
      surface: AppColors.surface,
      onSurface: AppColors.text,
      error: AppColors.red,
    );
    final timeFieldFill = WidgetStateColor.resolveWith(
      (states) => states.contains(WidgetState.selected)
          ? AppColors.primarySoft
          : AppColors.surfaceSubtle,
    );
    final timeFieldText = WidgetStateColor.resolveWith(
      (states) => states.contains(WidgetState.selected)
          ? AppColors.primary
          : AppColors.text,
    );
    return ThemeData(
      useMaterial3: true,
      colorScheme: scheme,
      scaffoldBackgroundColor: AppColors.background,
      canvasColor: AppColors.surface,
      dialogTheme: const DialogThemeData(
        backgroundColor: AppColors.surface,
        surfaceTintColor: Colors.transparent,
        barrierColor: _panelScrim,
        shape: _dialogShape,
      ),
      bottomSheetTheme: const BottomSheetThemeData(
        modalBackgroundColor: AppColors.surface,
        modalBarrierColor: _panelScrim,
        surfaceTintColor: Colors.transparent,
        dragHandleColor: AppColors.muted,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(top: _panelRadius),
          side: _panelBorder,
        ),
      ),
      datePickerTheme: const DatePickerThemeData(
        backgroundColor: AppColors.surface,
        surfaceTintColor: Colors.transparent,
        headerBackgroundColor: AppColors.surface,
        headerForegroundColor: AppColors.text,
        dividerColor: AppColors.border,
        shape: _dialogShape,
      ),
      timePickerTheme: TimePickerThemeData(
        backgroundColor: AppColors.surface,
        shape: _dialogShape,
        dialBackgroundColor: AppColors.surfaceSubtle,
        dialHandColor: AppColors.primary,
        dialTextColor: WidgetStateColor.resolveWith(
          (states) => states.contains(WidgetState.selected)
              ? AppColors.surface
              : AppColors.text,
        ),
        hourMinuteColor: timeFieldFill,
        hourMinuteTextColor: timeFieldText,
        dayPeriodColor: timeFieldFill,
        dayPeriodTextColor: timeFieldText,
        dayPeriodBorderSide: _panelBorder,
      ),
      textTheme: const TextTheme(
        bodyLarge: TextStyle(fontSize: AppType.body, height: 1.45),
        bodyMedium: TextStyle(fontSize: AppType.body, height: 1.45),
        bodySmall: TextStyle(fontSize: AppType.caption, height: 1.4),
        titleLarge: TextStyle(
          fontSize: AppType.heading,
          fontWeight: FontWeight.w700,
        ),
        titleMedium: TextStyle(
          fontSize: AppType.heading,
          fontWeight: FontWeight.w600,
        ),
        labelLarge: TextStyle(
          fontSize: AppType.label,
          fontWeight: FontWeight.w600,
        ),
      ).apply(bodyColor: AppColors.text, displayColor: AppColors.text),
      appBarTheme: const AppBarTheme(
        backgroundColor: AppColors.surface,
        foregroundColor: AppColors.text,
        surfaceTintColor: Colors.transparent,
        centerTitle: false,
        elevation: 0,
        scrolledUnderElevation: 0,
        toolbarHeight: headerHeight,
        systemOverlayStyle: systemUi,
        shape: Border(bottom: BorderSide(color: AppColors.border)),
        titleTextStyle: TextStyle(
          fontSize: AppType.heading,
          color: AppColors.text,
          fontWeight: FontWeight.w700,
        ),
      ),
      iconTheme: const IconThemeData(size: 24, color: AppColors.primary),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: AppColors.surface,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 16,
          vertical: 16,
        ),
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: AppColors.border),
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          minimumSize: const Size(48, 48),
          backgroundColor: AppColors.primary,
          foregroundColor: AppColors.surface,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(12),
          ),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(minimumSize: const Size(48, 48)),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(minimumSize: const Size(48, 48)),
      ),
      cardTheme: CardThemeData(
        color: AppColors.surface,
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: const BorderSide(color: AppColors.border),
        ),
      ),
    );
  }
}
