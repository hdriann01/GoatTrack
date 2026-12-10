import 'package:flutter/material.dart';

import '../theme/app_theme.dart';

/// Bilah atas bersama agar tinggi, jarak judul, dan posisi aksi selalu sama.
/// Logo hanya diberikan oleh Dashboard; halaman lain menggunakan judul teks.
class AppHeader extends StatelessWidget implements PreferredSizeWidget {
  const AppHeader({
    super.key,
    required this.title,
    this.subtitle,
    this.logo,
    this.onBack,
    this.actions = const [],
  });

  final String title;
  final String? subtitle;
  final Widget? logo;
  final VoidCallback? onBack;
  final List<Widget> actions;

  @override
  Size get preferredSize => const Size.fromHeight(AppTheme.headerHeight);

  @override
  Widget build(BuildContext context) => AppBar(
    toolbarHeight: AppTheme.headerHeight,
    automaticallyImplyLeading: false,
    centerTitle: false,
    titleSpacing: 16,
    leading: onBack == null
        ? null
        : IconButton(
            tooltip: 'Kembali',
            onPressed: onBack,
            icon: const Icon(Icons.arrow_back),
          ),
    title: Row(
      children: [
        if (logo != null) ...[
          SizedBox(width: 40, height: 40, child: logo),
          const SizedBox(width: 10),
        ],
        Expanded(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                title,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  fontSize: AppType.heading,
                  fontWeight: FontWeight.w700,
                  color: AppColors.text,
                ),
              ),
              if (subtitle != null)
                Text(
                  subtitle!,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: AppType.caption,
                    color: AppColors.muted,
                  ),
                ),
            ],
          ),
        ),
      ],
    ),
    actions: [...actions, const SizedBox(width: 8)],
  );
}
