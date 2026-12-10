import '../theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:kambingku/services/auth_service.dart';

import 'home_page.dart';

class LoginPage extends StatefulWidget {
  const LoginPage({super.key});

  @override
  State<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends State<LoginPage> {
  final _emailC = TextEditingController();
  final _passC = TextEditingController();
  bool _hide = true;
  bool _loading = false;
  String? _error;

  @override
  void dispose() {
    _emailC.dispose();
    _passC.dispose();
    super.dispose();
  }

  Future<void> _login() async {
    if (_loading) return;
    if (_emailC.text.trim().isEmpty || _passC.text.isEmpty) {
      setState(() => _error = 'Email dan kata sandi wajib diisi');
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
    });

    try {
      await AuthService.login(_emailC.text, _passC.text);

      if (!mounted) return;

      _passC.clear();
      Navigator.of(
        context,
      ).pushReplacement(MaterialPageRoute(builder: (_) => const HomePage()));
    } on LoginException catch (error) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = error.message;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = 'Login belum berhasil. Periksa koneksi dan coba lagi.';
      });
    }
  }

  InputDecoration _decoration(String hint, IconData icon, {Widget? suffix}) {
    OutlineInputBorder border(Color c) => OutlineInputBorder(
      borderRadius: BorderRadius.circular(14),
      borderSide: BorderSide(color: c),
    );
    return InputDecoration(
      hintText: hint,
      hintStyle: const TextStyle(
        color: AppColors.muted,
        fontSize: AppType.body,
      ),
      prefixIcon: Icon(icon, size: 20, color: AppColors.muted),
      suffixIcon: suffix,
      filled: true,
      fillColor: Colors.white,
      contentPadding: const EdgeInsets.symmetric(vertical: 16),
      enabledBorder: border(AppColors.border),
      focusedBorder: border(AppColors.primary),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.background,
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const SizedBox(height: 34, child: _LoginLogo()),
                  const SizedBox(height: 26),
                  const Text(
                    'Selamat datang',
                    textAlign: TextAlign.center,
                    style: TextStyle(
                      fontSize: AppType.pageTitle,
                      fontWeight: FontWeight.w700,
                      color: AppColors.text,
                    ),
                  ),
                  const SizedBox(height: 4),
                  const Text(
                    'Masuk untuk melihat aktivitas kambing Anda.',
                    textAlign: TextAlign.center,
                    style: TextStyle(
                      fontSize: AppType.label,
                      color: AppColors.muted,
                    ),
                  ),
                  const SizedBox(height: 22),
                  const Text(
                    'Email',
                    style: TextStyle(
                      fontSize: AppType.label,
                      fontWeight: FontWeight.w600,
                      color: AppColors.text,
                    ),
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    controller: _emailC,
                    keyboardType: TextInputType.emailAddress,
                    textInputAction: TextInputAction.next,
                    decoration: _decoration(
                      'nama@contoh.com',
                      Icons.mail_outline,
                    ),
                  ),
                  const SizedBox(height: 16),
                  const Text(
                    'Kata sandi',
                    style: TextStyle(
                      fontSize: AppType.label,
                      fontWeight: FontWeight.w600,
                      color: AppColors.text,
                    ),
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    controller: _passC,
                    obscureText: _hide,
                    onSubmitted: (_) => _login(),
                    decoration: _decoration(
                      'Masukkan kata sandi',
                      Icons.lock_outline,
                      suffix: IconButton(
                        onPressed: () => setState(() => _hide = !_hide),
                        icon: Icon(
                          _hide
                              ? Icons.visibility_outlined
                              : Icons.visibility_off_outlined,
                          size: 20,
                          color: AppColors.muted,
                        ),
                      ),
                    ),
                  ),
                  if (_error != null) ...[
                    const SizedBox(height: 12),
                    Text(
                      _error!,
                      style: const TextStyle(
                        fontSize: AppType.label,
                        color: AppColors.red,
                      ),
                    ),
                  ],
                  const SizedBox(height: 20),
                  SizedBox(
                    height: 50,
                    child: FilledButton(
                      onPressed: _loading ? null : _login,
                      style: FilledButton.styleFrom(
                        backgroundColor: AppColors.primary,
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(14),
                        ),
                      ),
                      child: _loading
                          ? const SizedBox(
                              width: 20,
                              height: 20,
                              child: CircularProgressIndicator(
                                strokeWidth: 2,
                                color: Colors.white,
                              ),
                            )
                          : const Text(
                              'Masuk',
                              style: TextStyle(
                                fontSize: AppType.body,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                    ),
                  ),
                  const SizedBox(height: 16),
                  const Text(
                    'Gunakan akun yang telah disiapkan tim GoatTrack.',
                    textAlign: TextAlign.center,
                    style: TextStyle(
                      fontSize: AppType.label,
                      color: AppColors.muted,
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _LoginLogo extends StatelessWidget {
  const _LoginLogo();

  static const double _canvasSize = 6250;
  static const _logoBounds = Rect.fromLTRB(543, 2740, 5692, 3356);

  @override
  Widget build(BuildContext context) {
    // Fit the visible logo, cropping the transparent margins of its PNG.
    return FittedBox(
      fit: BoxFit.contain,
      child: SizedBox(
        width: _logoBounds.width,
        height: _logoBounds.height,
        child: Stack(
          children: [
            Positioned(
              left: -_logoBounds.left,
              top: -_logoBounds.top,
              width: _canvasSize,
              height: _canvasSize,
              child: Image.asset(
                'assets/images/logo.png',
                fit: BoxFit.contain,
                cacheWidth: 2048,
                semanticLabel: 'GoatTrack',
              ),
            ),
          ],
        ),
      ),
    );
  }
}
