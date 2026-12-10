import 'dart:typed_data';

import 'package:flutter/material.dart';

import '../config/api_config.dart';
import '../services/auth_service.dart';
import '../theme/app_theme.dart';

class GoatAvatar extends StatelessWidget {
  const GoatAvatar({
    super.key,
    this.goatId,
    this.photoVersion,
    this.preview,
    this.width = 76,
    this.height = 84,
    this.circular = false,
  });

  final String? goatId;
  final String? photoVersion;
  final Uint8List? preview;
  final double width;
  final double height;
  final bool circular;

  @override
  Widget build(BuildContext context) {
    final fallback = Center(
      child: Icon(
        Icons.image_outlined,
        color: AppColors.muted,
        size: width * .43,
      ),
    );
    final Widget content;
    if (preview != null) {
      content = Image.memory(
        preview!,
        fit: BoxFit.cover,
        excludeFromSemantics: true,
        errorBuilder: (_, _, _) => fallback,
      );
    } else if (goatId != null && photoVersion != null) {
      content = Image.network(
        '${ApiConfig.baseUrl}/api/v1/goats/$goatId/photo/$photoVersion',
        headers: AuthService.authorizationHeaders,
        fit: BoxFit.cover,
        excludeFromSemantics: true,
        errorBuilder: (_, _, _) => fallback,
        frameBuilder: (_, child, frame, synchronous) =>
            synchronous || frame != null ? child : fallback,
      );
    } else {
      content = fallback;
    }

    return SizedBox(
      width: width,
      height: height,
      child: ClipRRect(
        borderRadius: BorderRadius.circular(circular ? width / 2 : 10),
        child: ColoredBox(color: AppColors.surfaceSubtle, child: content),
      ),
    );
  }
}
