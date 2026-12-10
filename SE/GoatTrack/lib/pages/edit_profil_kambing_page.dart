import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../config/api_config.dart';
import '../theme/app_theme.dart';
import '../widgets/app_header.dart';
import '../widgets/goat_avatar.dart';
import '../widgets/read_only_banner.dart';
import '../services/api_service.dart';

class EditProfilKambingPage extends StatefulWidget {
  final Map<String, String> kambing;
  final bool isNew;

  const EditProfilKambingPage({
    super.key,
    required this.kambing,
    this.isNew = false,
  });

  @override
  State<EditProfilKambingPage> createState() => _EditProfilKambingPageState();
}

class _EditProfilKambingPageState extends State<EditProfilKambingPage> {
  final _formKey = GlobalKey<FormState>();

  late final TextEditingController namaController;
  late final TextEditingController usiaController;
  late final TextEditingController ciriController;

  late String jenisKelamin;
  bool _saving = false;
  bool _choosingPhoto = false;
  bool _photoChanged = false;
  Uint8List? _photoPreview;

  String? get _savedPhoto =>
      _photoChanged ? null : widget.kambing['photo_version'];

  @override
  void initState() {
    super.initState();

    namaController = TextEditingController(text: widget.kambing['nama'] ?? '');

    usiaController = TextEditingController(
      text: (widget.kambing['usia'] ?? '').replaceAll(' bulan', ''),
    );

    ciriController = TextEditingController(
      text: widget.kambing['ciri_fisik'] ?? '',
    );

    jenisKelamin = widget.kambing['jenis_kelamin'] ?? 'Jantan';
  }

  @override
  void dispose() {
    namaController.dispose();
    usiaController.dispose();
    ciriController.dispose();
    super.dispose();
  }

  Future<void> _choosePhoto() async {
    if (ApiConfig.expoReadOnly) return;
    setState(() => _choosingPhoto = true);
    try {
      final photo = await ImagePicker().pickImage(
        source: ImageSource.gallery,
        maxWidth: 1280,
        maxHeight: 1280,
        imageQuality: 85,
      );
      if (photo == null || !mounted) return;
      if (await photo.length() > 2 * 1024 * 1024) {
        throw const ApiException('Ukuran foto maksimal 2 MB.');
      }
      final bytes = await photo.readAsBytes();
      if (!mounted) return;
      setState(() {
        _photoPreview = bytes;
        _photoChanged = true;
      });
    } catch (error) {
      if (mounted) {
        final message = error is ApiException
            ? error.message
            : 'Foto tidak dapat dibuka. Coba pilih foto lain.';
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text(message)));
      }
    } finally {
      if (mounted) setState(() => _choosingPhoto = false);
    }
  }

  Future<void> simpanPerubahan() async {
    if (ApiConfig.expoReadOnly ||
        _saving ||
        _choosingPhoto ||
        !_formKey.currentState!.validate()) {
      return;
    }
    setState(() => _saving = true);
    try {
      final result = await ApiService.request(
        widget.isNew ? 'POST' : 'PUT',
        widget.isNew
            ? '/api/v1/goats'
            : "/api/v1/goats/${widget.kambing['id']}",
        body: {
          'name_or_tag': namaController.text.trim(),
          'age_months': int.tryParse(usiaController.text.trim()),
          'gender': jenisKelamin,
          'physical_traits': ciriController.text.trim().isEmpty
              ? null
              : ciriController.text.trim(),
          if (_photoChanged)
            'photo_base64': _photoPreview == null
                ? null
                : base64Encode(_photoPreview!),
        },
      );
      if (mounted) Navigator.pop(context, ApiService.goatView(result));
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text('$e')));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppHeader(
        title: widget.isNew ? 'Tambah Kambing' : 'Edit Profil Kambing',
        onBack: () => Navigator.maybePop(context),
      ),
      body: SafeArea(
        bottom: false,
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 600),
            child: SingleChildScrollView(
              keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
              padding: const EdgeInsets.all(16),
              child: Form(
                key: _formKey,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    const ReadOnlyBanner(),
                    _photoField(),
                    const SizedBox(height: 16),
                    Card(
                      margin: EdgeInsets.zero,
                      child: Padding(
                        padding: const EdgeInsets.all(16),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            _label('Nama kambing', note: 'Wajib diisi'),
                            TextFormField(
                              controller: namaController,
                              readOnly: ApiConfig.expoReadOnly,
                              textInputAction: TextInputAction.next,
                              textCapitalization: TextCapitalization.words,
                              decoration: const InputDecoration(
                                hintText: 'Contoh: Bintik',
                              ),
                              validator: (value) =>
                                  value == null || value.trim().isEmpty
                                  ? 'Nama kambing wajib diisi'
                                  : null,
                            ),
                            const SizedBox(height: 18),
                            _label('Usia (bulan)', note: 'Opsional'),
                            TextFormField(
                              controller: usiaController,
                              readOnly: ApiConfig.expoReadOnly,
                              keyboardType: TextInputType.number,
                              textInputAction: TextInputAction.next,
                              decoration: const InputDecoration(
                                hintText: 'Masukkan usia',
                              ),
                              validator: (value) {
                                final input = value?.trim() ?? '';
                                if (input.isEmpty) return null;
                                final usia = int.tryParse(input);
                                return usia == null || usia < 0
                                    ? 'Masukkan usia dalam angka'
                                    : null;
                              },
                            ),
                            const SizedBox(height: 18),
                            _label('Jenis kelamin'),
                            Row(
                              children: [
                                Expanded(
                                  child: _genderOption('Jantan', Icons.male),
                                ),
                                const SizedBox(width: 10),
                                Expanded(
                                  child: _genderOption('Betina', Icons.female),
                                ),
                              ],
                            ),
                            const SizedBox(height: 18),
                            _label('Ciri fisik', note: 'Opsional'),
                            TextFormField(
                              controller: ciriController,
                              readOnly: ApiConfig.expoReadOnly,
                              minLines: 3,
                              maxLines: 4,
                              maxLength: 150,
                              textCapitalization: TextCapitalization.sentences,
                              decoration: const InputDecoration(
                                hintText:
                                    'Contoh: Bulu putih dengan bercak cokelat',
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
      bottomNavigationBar: DecoratedBox(
        decoration: const BoxDecoration(
          color: AppColors.surface,
          border: Border(top: BorderSide(color: AppColors.border)),
        ),
        child: SafeArea(
          top: false,
          child: Align(
            alignment: Alignment.center,
            heightFactor: 1,
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 600),
              child: Padding(
                padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
                child: SizedBox(
                  width: double.infinity,
                  child: FilledButton.icon(
                    onPressed:
                        ApiConfig.expoReadOnly || _saving || _choosingPhoto
                        ? null
                        : simpanPerubahan,
                    icon: const Icon(Icons.check_rounded),
                    label: Text(_saving ? 'Menyimpan…' : 'Simpan'),
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _photoField() {
    final hasPhoto = _photoPreview != null || _savedPhoto != null;
    final canEdit = !ApiConfig.expoReadOnly && !_saving && !_choosingPhoto;
    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Row(
          children: [
            GoatAvatar(
              goatId: widget.kambing['id'],
              photoVersion: _savedPhoto,
              preview: _photoPreview,
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Foto kambing',
                    style: TextStyle(fontWeight: FontWeight.w700),
                  ),
                  Wrap(
                    children: [
                      TextButton(
                        onPressed: canEdit ? _choosePhoto : null,
                        child: Text(hasPhoto ? 'Ganti foto' : 'Pilih foto'),
                      ),
                      if (hasPhoto)
                        TextButton(
                          onPressed: canEdit
                              ? () => setState(() {
                                  _photoPreview = null;
                                  _photoChanged = true;
                                })
                              : null,
                          child: const Text('Hapus foto'),
                        ),
                    ],
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _genderOption(String title, IconData icon) {
    final selected = jenisKelamin == title;
    final color = selected ? AppColors.primary : AppColors.muted;
    final shape = RoundedRectangleBorder(
      borderRadius: BorderRadius.circular(12),
      side: BorderSide(color: selected ? color : AppColors.border),
    );

    return Semantics(
      selected: selected,
      button: true,
      child: Material(
        color: selected ? AppColors.primarySoft : AppColors.surface,
        shape: shape,
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: ApiConfig.expoReadOnly
              ? null
              : () => setState(() => jenisKelamin = title),
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: 52),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 10),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Icon(icon, color: color, size: 18),
                  const SizedBox(width: 6),
                  Flexible(
                    child: Text(
                      title,
                      style: TextStyle(
                        fontSize: AppType.label,
                        fontWeight: FontWeight.w600,
                        color: selected ? color : AppColors.text,
                      ),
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

  Widget _label(String title, {String? note}) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Row(
        children: [
          Expanded(
            child: Text(
              title,
              style: const TextStyle(
                fontSize: AppType.label,
                fontWeight: FontWeight.w700,
                color: AppColors.text,
              ),
            ),
          ),
          if (note != null)
            Text(
              note,
              style: const TextStyle(
                fontSize: AppType.caption,
                color: AppColors.muted,
              ),
            ),
        ],
      ),
    );
  }
}
