# GoatTrack Flutter

Aplikasi Android yang membaca dan menyimpan data melalui FastAPI. Database
MySQL/MariaDB hanya diakses backend, bukan langsung oleh Flutter.

- `lib/theme`: aturan warna, tipografi, dan kontrol bersama.
- `lib/pages`: halaman dan interaksi pengguna.
- `lib/models`: bentuk data pengguna, catatan, dan ringkasan aktivitas.
- `lib/services`: permintaan API, token sesi, penanganan respons.
- `lib/utils`: konversi UTC/WITA.
- `lib/config`: alamat server.
- `test`: pengujian API client, interaksi, dan tata letak.

Cara menjalankan ada di `PANDUAN_MENJALANKAN.md`. Penjelasan menyeluruh ada
pada PDF di folder `../Dokumentasi`.

`dart format lib test`, `flutter analyze`, dan `flutter test` dipakai untuk
pemeriksaan. Uji tata letak memakai font Windows dari WINDIR dan font ikon dari aset
proyek; tidak lagi memakai jalur Flutter drive E: laptop asal.
Pengambilan gambar review bersifat opsional dengan
`flutter test test/layout_test.dart --dart-define=CAPTURE_UI=true --update-goldens`.

Token disimpan dalam memori. Pengiriman CSV dan inferensi ML belum terhubung.

Untuk laptop lain baca `../Dokumentasi/Panduan_GoatTrack_di_Laptop_Lain.pdf`.
Struktur database kosong disertakan di `../database/dbgoattrack.sql`.
