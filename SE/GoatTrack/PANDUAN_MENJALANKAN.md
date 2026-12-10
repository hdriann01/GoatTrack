# Menjalankan GoatTrack dan mengatasi kendala

Revisi 17 November 2026. Gunakan **PowerShell** pada terminal VS Code.
Panduan lengkap ada di `../Dokumentasi/Panduan_GoatTrack_di_Laptop_Lain.pdf`.

## Menjalankan dengan dua terminal

Setelah instalasi selesai, jalankan **MySQL di XAMPP**, lalu gunakan dua terminal
bersamaan. Apache dibutuhkan ketika memakai phpMyAdmin. Membuka Flutter tidak
menyalakan FastAPI secara otomatis. Tanda `(.venv)` hanya penanda lingkungan Python.

Contoh folder berikut `C:\GoatTrack\Aplikasi`; ganti jalur sesuai lokasi ekstraksi.
Salin hanya isi kotak perintah, satu baris per langkah. Jangan menyalin awalan `PS`,
`(.venv)`, `>` atau kalimat penjelasan.

### Terminal A: backend

Di VS Code pilih **Terminal > New Terminal**, kemudian jalankan:

```powershell
cd "C:\GoatTrack\Aplikasi\GoatTrack_FastAPI"
& ".\.venv\Scripts\python.exe" -B main.py
```

Tanda berhasil:

```text
Uvicorn running on http://0.0.0.0:8000
```

Biarkan terminal ini terbuka. Dari browser **laptop backend**, periksa:

- `http://127.0.0.1:8000/`: tampil `Backend FastAPI berjalan!`.
- `http://127.0.0.1:8000/health/database`: status `connected`.

### Terminal B: Flutter

Buka terminal kedua melalui tombol **+**, kemudian jalankan:

```powershell
ipconfig
```

Cari **IPv4 Address** pada adapter Wi-Fi aktif milik laptop backend. Contoh
`192.168.1.50` di bawah bukan IP tetap. Pastikan browser HP dapat membuka
`http://IP_LAPTOP:8000/` dengan angka IPv4 tersebut. HP dan laptop perlu berada
pada jaringan yang dapat saling menjangkau.

```powershell
cd "C:\GoatTrack\Aplikasi\GoatTrack"
$api = "http://192.168.1.50:8000"
flutter run --debug --dart-define="API_BASE_URL=$api"
```

Alamat menggunakan `http://`, tanpa `\` sebelum `:`. Jangan memakai
`00.00.00.00`, `0.0.0.0`, `127.0.0.1` atau jalur folder sebagai alamat backend HP.
Bila ada beberapa perangkat, pilih HP Android yang dimaksud.

Saat IP berubah, hentikan `flutter run` pada Terminal B dengan **Ctrl+C**, isi
`$api` yang baru lalu jalankan ulang; hot reload saja tidak mengganti dart-define.
Terminal A dan MySQL tetap berjalan. Aplikasi terpasang dapat dibuka langsung dari
HP selama backend aktif dan alamat server yang tersimpan masih sesuai.

## Jika terjadi kendala

| Pesan/keadaan | Tindakan |
| --- | --- |
| `No pubspec.yaml file found` | Masuk ke `GoatTrack`, lalu jalankan `Test-Path ".\pubspec.yaml"`; hasil harus `True`. Folder induk `Aplikasi` bukan folder Flutter. |
| `terdapat is not recognized` / `terdapat sercd` | Ada teks penjelasan yang ikut diketik. Tekan Ctrl+C jika ada prompt `>>`, lalu salin perintah `cd` saja. |
| `.venv\Scripts\python.exe` tidak dikenali | Di `GoatTrack_FastAPI`, periksa `Test-Path ".\main.py"` dan `Test-Path ".\.venv\Scripts\python.exe"`. Jika Python belum ada, buat ulang .venv sesuai panduan instalasi. |
| Login `Server terlalu lama merespons` | Batas tunggu login 15 detik. Periksa Terminal A, root server pada browser laptop, health database, IPv4 terbaru, lalu akses dari browser HP. |
| `This site can't be reached` | Jika localhost laptop gagal, periksa server/port. Jika laptop berhasil tetapi HP gagal, periksa IP, `API_HOST=0.0.0.0`, jaringan dan izin firewall yang sesuai. Jangan mematikan seluruh firewall. |
| `Matrix4` / `Vector3` tidak dikenali | Dependensi dapat hilang. Dari `GoatTrack`, jalankan `flutter pub get`, lalu `flutter analyze`. Jangan mengedit sumber SDK. |
| `Waiting for exclusive access ... gradle.zip` | Build lain mungkin memakai unduhan sama. Hentikan build yang menunggu dan build/sinkronisasi lain, lalu coba satu build. Jika tetap terkunci, simpan pekerjaan lalu restart laptop. Jangan hapus cache/kunci saat build berjalan. |
| `Built ... app-debug.apk`, lalu ADB gagal | Build berhasil; pemasangan gagal. Baca baris `Failure [INSTALL_FAILED_...]`. Dari `GoatTrack`, gunakan `flutter install --debug` untuk melihat hasil pemasangan APK yang sudah dibuat. |
| `INSTALL_FAILED_UPDATE_INCOMPATIBLE` / tanda tangan berbeda | Setelah penyebab terkonfirmasi, gunakan debug key sama atau hapus aplikasi lama di HP lalu pasang ulang. Penghapusan menghapus data lokal aplikasi, tetapi tidak database server. |
| Peringatan Java `restricted method` / `SDK XML version 4` | Pada log yang diterima, APK tetap berhasil dibuat. Periksa JDK/SDK lewat `flutter doctor -v` dan SDK Manager, lalu tangani alasan ADB yang sebenarnya. |
| Backend `Address already in use` | Periksa apakah Terminal A lain sudah menjalankan server pada port 8000. Jangan menyalakan server duplikat pada port yang sama. |
| 503 / database tidak tersedia | Nyalakan MySQL dan cocokkan koneksi pada `.env`; restart backend setelah perubahan konfigurasi. |

Jika `flutter pub get` gagal, tangani error pertamanya. Bila cache terbukti rusak,
`dart pub cache repair` kemudian `flutter pub get` dapat digunakan; proses ini
mengunduh ulang banyak paket. Jangan langsung mengganti versi dependensi/Gradle.
Jika meminta bantuan, salin pesan error lengkap tanpa kata sandi, token atau isi .env.

## Login dan penyiapan laptop

Login memakai akun pada tabel `users` di server yang sedang digunakan. SQL struktur
kosong tidak membawa akun dari laptop asal; buat akun melalui `buat_pengguna.py` di
backend. Kata sandi disimpan sebagai hash Argon2, bukan daftar akun di Flutter.
Token/profil tersimpan dalam memori; setelah aplikasi ditutup penuh, login kembali.

Lokasi tools di laptop asal: Flutter `E:\develop\flutter`, Android SDK `E:\Android\Sdk`.
Laptop penerima menggunakan jalur sendiri pada `android/local.properties`.
Buat ulang .venv dan konfigurasi SDK; pulihkan paket melalui `flutter pub get`.
Gunakan `flutter analyze` untuk pemeriksaan kode dan `flutter test` untuk pengujian.

HTTP lokal diizinkan pada build **debug**. Build release memerlukan penyiapan HTTPS.

## Fitur yang sudah terhubung

Semua tab menggunakan FastAPI dengan token login:

1. **Kambing:** tambah kambing nyata, baca daftar/profil, dan ubah identitas.
2. **Collar:** pilih collar yang sudah didaftarkan tim, pasangkan pada kambing,
   lihat riwayat, lalu selesaikan penggunaan. MAC tidak perlu diisi peternak.
3. **Catatan:** tambah, baca, ubah, hapus, serta filter berdasarkan kambing dan
   kategori. Hanya pembuat catatan yang dapat mengubah atau menghapusnya.
4. **Dashboard:** pilih kambing dan tanggal WITA, lalu tekan refresh untuk
   membaca lima durasi aktivitas dari hasil prediksi yang tersimpan.

Setelah menyimpan data, buka tab lain atau gunakan refresh untuk membaca
perubahan terbaru. Tidak ada pembaruan otomatis terus-menerus pada tahap ini.

Jika database belum berisi kambing, gunakan tombol **Tambah kambing** terlebih
dahulu. Pendaftaran ID/MAC asli dilakukan tim pada server melalui
`GoatTrack_FastAPI/daftarkan_perangkat.py`. Kode akses hanya diperlihatkan ke
tim saat pendaftaran; form tersebut tidak tersedia pada aplikasi peternak. Mencatat pemasangan di aplikasi tidak menyalakan perangkat.

Dashboard menampilkan **belum ada hasil klasifikasi** jika tabel prediksi belum
berisi data. Nol pada keadaan ini bukan hasil pengamatan bahwa kambing tidak
beraktivitas. Pengiriman CSV collar dan inferensi model ML belum dibuat pada
tahap integrasi halaman ini. Persentase baterai belum tersedia.

Jika server/database gagal diakses, aplikasi menampilkan pesan kegagalan dan
tombol coba lagi. Pesan berhasil muncul setelah server menyimpan perubahan.
Jika token kedaluwarsa, aplikasi kembali ke halaman login.
