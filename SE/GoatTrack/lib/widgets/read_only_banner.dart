import 'package:flutter/material.dart';

import '../config/api_config.dart';
import '../theme/app_theme.dart';

/// Displays a subtle visitor read-only indicator when `EXPO_READ_ONLY=true`.
class ReadOnlyBanner extends StatelessWidget {
  const ReadOnlyBanner({
    super.key,
    this.margin = const EdgeInsets.only(bottom: 12),
  });

  final EdgeInsetsGeometry margin;

  @override
  Widget build(BuildContext context) {
    if (!ApiConfig.expoReadOnly) return const SizedBox.shrink();
    return Padding(
      padding: margin,
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        decoration: BoxDecoration(
          color: AppColors.blueSoft,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: AppColors.blue.withValues(alpha: 0.2)),
        ),
        child: const Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(Icons.visibility_outlined, size: 18, color: AppColors.blue),
            SizedBox(width: 8),
            Expanded(
              child: Text(
                'Mode pengunjung (baca saja) — perubahan data dinonaktifkan.',
                style: TextStyle(
                  fontSize: AppType.caption,
                  fontWeight: FontWeight.w600,
                  color: AppColors.blue,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
