# Lingkungan backend GoatTrack

Folder ini memakai lingkungan Python sendiri bernama `.venv`.
Paket di dalamnya terpisah dari Python utama dan notebook pelatihan model.
Lingkungan ini disiapkan menggunakan Python 3.14.6 pada Windows.

## Fungsi library

| Library | Kegunaan |
| --- | --- |
| FastAPI dan Pydantic | Membuat API dan memeriksa bentuk data permintaan. |
| Uvicorn beserta dependensi standard | Menjalankan server FastAPI. |
| SQLAlchemy | Mengatur akses ke database. |
| PyMySQL | Driver untuk menghubungkan Python dengan MySQL/MariaDB. |
| python-dotenv | Membaca pengaturan lokal dari berkas `.env` pada tahap konfigurasi. |
| cryptography | Dependensi kriptografi untuk opsi RSA PyMySQL. |
| HTTPX | Membantu pengujian API di dalam proses Python. |
| pwdlib / Argon2 | Membuat dan memeriksa hash kata sandi pengguna. |
| PyJWT | Membuat dan memeriksa token sesi login. |

`requirements.txt` mencatat versi library utama, termasuk dependensi
untuk inferensi. Berkas model yang dipakai worker berada di `model_assets`.

## Memakai Python yang sudah disiapkan

Buka terminal PowerShell di folder `GoatTrack_FastAPI`, lalu gunakan:

```powershell
& '.\.venv\Scripts\python.exe' --version
& '.\.venv\Scripts\python.exe' -m pip check
```

Memanggil Python melalui jalur tersebut tidak memerlukan aktivasi `Activate.ps1`
atau perubahan pengaturan keamanan PowerShell.

Di VS Code, pilih **Python: Select Interpreter**, lalu pilih Python dalam
`GoatTrack_FastAPI\.venv\Scripts\python.exe`.

## Memasang ulang pada laptop lain

Gunakan Python 3.14 pada Windows, lalu buka terminal di folder backend:

```powershell
python -m venv .venv
& '.\.venv\Scripts\python.exe' -m pip install -r requirements.txt
& '.\.venv\Scripts\python.exe' -m pip check
```

Buat ulang `.venv` pada laptop tujuan. Tidak perlu memindahkan `.venv` dari
laptop asal. Kecocokan dengan sistem operasi atau versi Python lain perlu
diuji kembali.

## Konfigurasi backend

`settings.py` membaca `.env` dari folder backend. Pengaturan dari environment
Windows, jika ada, mengungguli nilai dengan nama yang sama dalam `.env`.
`API_HOST`, `API_PORT`, dan `API_RELOAD` mengatur cara server dijalankan.
`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, dan `DB_PASSWORD` disiapkan untuk
koneksi database. Kata sandi tidak ditulis di `main.py`.

Pada laptop lain, salin `.env.example` menjadi `.env` dan isi pengaturannya.
`.env` berisi nilai lokal dan tidak masuk Git. `JWT_SECRET` adalah kunci acak
untuk menandatangani token login; `ACCESS_TOKEN_MINUTES` mengatur masa berlakunya.
Akun pengguna tidak disimpan di `.env`, melainkan pada tabel `users`.

## Menjalankan backend lokal

Buka PowerShell di folder backend, lalu jalankan:

```powershell
& '.\.venv\Scripts\python.exe' -B main.py
```

Biarkan terminal itu tetap berjalan sebagai **Terminal A (backend)**. Di VS Code
buka terminal kedua untuk Flutter pada folder `GoatTrack`; jangan menghentikan
backend untuk menjalankan Flutter. Tanda `(.venv)` sendiri belum berarti server
aktif. Tekan **Ctrl+C** pada Terminal A jika memang ingin menghentikan server.
Di laptop, buka `http://127.0.0.1:8000/` atau `http://127.0.0.1:8000/docs`.

Untuk HP Android fisik, sambungkan HP dan laptop ke Wi-Fi yang sama, lalu buka
`http://ALAMAT_IPV4_LAPTOP:8000/` di browser HP. Lihat IPv4 pada bagian Wi-Fi
melalui `ipconfig`. Alamat tersebut dapat berubah saat berganti jaringan.
`0.0.0.0` adalah alamat bind server, bukan alamat yang diketik di browser HP.

Backend tahap ini memakai **HTTP** untuk pengujian lokal. Sertifikat lokal lama dan pembuatnya sudah dihapus karena tidak dipakai. Penyesuaian URL dan izin HTTP di Flutter dilakukan pada
tahap 6. Pengaturan HTTPS untuk penempatan di server perlu disiapkan tersendiri.

## Fitur aplikasi dan database

Jalankan layanan **MySQL** pada XAMPP. Apache diperlukan untuk phpMyAdmin;
FastAPI terhubung langsung ke MariaDB. Aplikasi tidak membuat tabel atau
menjalankan migrasi secara otomatis.

API sudah menyediakan daftar/profil/tambah/ubah kambing, daftar/status
perangkat, pemasangan dan riwayat penggunaan collar, catatan peternak, serta
ringkasan lima aktivitas menurut kambing dan tanggal WITA. Semua API fitur
memerlukan token login. Lihat `FORMAT_API.md` dan `/docs`.

Ringkasan membaca tabel `predictions`, memilih satu versi model, dan menghitung
durasi window yang berada dalam hari WITA terpilih. Tidak menjumlahkan hasil
dari beberapa versi model. Jika tidak ada prediksi, `has_data=false`.

Collar mengunggah CSV ke `POST /api/v1/sensor-files`. Worker mengambil
berkas yang sudah tersimpan, memetakan waktu rekaman ke sesi, lalu menyimpan
prediksi per window 5 detik. Dashboard membaca hasil berdasarkan kambing
dan tanggal WITA. Lama pemakaian baterai diukur dari uji fisik.

`tests/test_features.py` menguji API pada database sementara dengan struktur
hasil salinan DDL/triggers aktual. Data uji terpisah dari `dbgoattrack`; schema
sementara dihapus setelah pengujian. Ringkasan pemeriksaan ada di
`logs/verifikasi_fitur.json`.

Login menggunakan tabel `users`. Dashboard sekarang menggunakan
`/api/v1/activity-summary`; endpoint lama `/data-kambing/` tidak dipakai.
Solusi login timeout dan kendala penyiapan ada pada bagian 09A-09E di
`../Dokumentasi/Panduan_GoatTrack_di_Laptop_Lain.pdf`.

## Menjalankan alur collar

1. Jalankan MySQL di XAMPP. Jalankan FastAPI di terminal pertama, lalu
   periksa `http://127.0.0.1:8000/health/database` sampai statusnya
   `connected`. Pastikan alamat FastAPI di pengaturan collar sesuai dengan
   IPv4 laptop di jaringan Wi-Fi yang sama.
2. Di terminal kedua, jalankan worker dari folder backend.

   ```powershell
   & '.\.venv\Scripts\python.exe' -X utf8 -B -m services.processing_results
   ```

3. Pasangkan collar ke kambing melalui aplikasi sebelum menyalakan collar.
   Logger melakukan kalibrasi saat collar diam, memberi hitung mundur
   30 detik, lalu merekam pada 25 Hz. Setiap segmen normal berdurasi satu
   jam dengan target 90.000 sampel. Collar menyimpan acuan SNTP per boot
   agar waktu unggahan ulang tetap konsisten.
4. Setelah segmen ditutup, collar menjeda perekaman maksimal lima menit
   untuk mencoba unggah CSV. `HTTP 202` menandakan berkas diterima, `HTTP 200` menandakan
   pengiriman ulang identik memakai ID yang sama, dan `Processed` menandakan
   worker selesai. Verifikasi hasil di dashboard untuk kambing dan tanggal
   WITA yang sesuai dengan waktu perekaman.
5. Untuk menghentikan lebih awal saat memakai USB, kirim `S` melalui
   Serial Monitor pada 115200 baud. Tunggu `[SELESAI]` agar CSV aktif
   ditutup. Akhiri sesi pemasangan setelah data terakhir dari sesi itu
   diproses. Gunakan tombol `S` saat hitung mundur untuk membatalkan mulai.

Sketch `GoatTrack_Logger_PerJam_WiFi_AutoHapus.ino` memakai endpoint status
FastAPI yang sudah ada. Pada jendela unggah, logger baru membersihkan
`.csv` dan `.json` lokal setelah identitas dan SHA-256 cocok, status
`Processed`, dan minimal satu window valid tersimpan. Penanda `.sent`
dipertahankan. Logger memeriksa rekaman terbaru terlebih dahulu.
Jika ID lama sudah tidak ada di database, FastAPI merespons `404`
dan berkasnya tetap di kartu. Log `[BERSIH]` mengonfirmasi
penghapusan CSV dan JSON dari kartu.

| Gejala | Pemeriksaan dan tindakan |
| --- | --- |
| CSV satu jam belum tampil | Cek apakah segmen telah ditutup, Wi-Fi collar dan alamat IP laptop sesuai, serta FastAPI aktif. Sisakan waktu untuk antrean, transfer, dan pemrosesan. |
| HTTP 408 | Isi unggahan sempat berhenti. Periksa koneksi dan biarkan collar mengirim ulang CSV yang sama. |
| HTTP 409 | Identitas berkas sudah digunakan dengan isi atau metadata berbeda. Periksa ID boot, nomor urut, SHA-256, dan acuan waktu. |
| Pending dengan `waiting_for_time` atau `time_uncertain` | Periksa sinkronisasi SNTP dan bukti waktu pada boot asal. Gunakan koreksi yang dapat diverifikasi sesuai kontrak API. |
| Pending dengan `waiting_for_session` atau `session_boundary` | Cocokkan rentang perekaman beserta ketidakpastian waktunya dengan sesi pemasangan. Tinjau berkas yang melintasi batas sesi sebelum mencoba lagi. |
| CSV diterima, dashboard kosong | Periksa proses worker, status dan alasan pada berkas, serta kambing, tanggal WITA, dan hasil window yang lolos QC. |
| microSD hanya berisi `.csv.part` | Pertahankan berkas dan catat ID boot, jumlah sampel, dan timestamp terakhir. Periksa log Serial untuk kegagalan sensor atau penulisan sebelum menjalankan uji ulang. |
| `MPU6050 tidak terdeteksi` | Catat ID boot dan pesan Serial. Dengan daya collar dimatikan, periksa sambungan daya, ground, SDA (GPIO 8), dan SCL (GPIO 9). Pastikan collar menyelesaikan perekaman singkat sebelum memulai pengukuran baterai penuh. |

Setelah penyebab berkas `Failed` atau `Pending` yang ditahan diperbaiki,
tim dapat mengantrekan kembali ID berkas tersebut.

```powershell
$idBerkas = Read-Host 'Masukkan ID berkas sensor'
& '.\.venv\Scripts\python.exe' -X utf8 -B -m services.processing_results --retry $idBerkas
```

## Mengukur ketahanan baterai

Gunakan baterai penuh dan Wi-Fi yang akan dipakai collar. Pemeriksaan USB
dikerjakan sebelum pengukuran. Cabut USB dari collar, nyalakan collar
dengan baterai saja, lalu catat waktu mulai dan jaga laptop serta jaringan
tetap tersedia. Simpan jam penerimaan, status klasifikasi, ukuran CSV,
jumlah sampel, dan interval sampel untuk setiap nomor segmen dari boot
yang sama.

Pisahkan durasi perekaman dari waktu tunggu unggahan. Ukur waktu terima
isi HTTP di server dan jeda antara akhir segmen dengan penerimaan berkas.
Pada uji dengan target 10 jam, jika sepuluh segmen satu jam selesai pada
baterai saja, pengujian memberi batas bawah ketahanan 10 jam untuk kondisi
tersebut. Konfigurasi uji ketahanan terbaru mengulang segmen sampai operator
menghentikan rekaman atau daya terputus. Jika data terputus sebelum target,
catat segmen terakhir, periksa daya fisik collar, dan cocokkan berkas microSD
agar penyebab berhenti bisa ditelusuri.

Catatan hasil dan diagnosis tahap 20 diarsipkan di folder
`Dokumen Penting GoatTrack/Arsip Teknis GoatTrack` dalam proyek utama.
Nama berkasnya `Hasil_Uji_Baterai_Tahap_20.json`.

## Akun dan login dari database

Dua akun lama sudah dipindahkan ke tabel `users`, dengan kata sandi dalam
bentuk **hash Argon2**. Email/kata sandi akun tersebut tidak tersimpan di kode
Flutter, kode FastAPI, atau `.env`. Akun yang sama tetap dapat dipakai untuk
menguji login. Pengaturan `DB_USER`/`DB_PASSWORD` adalah kredensial koneksi
MariaDB, bukan akun pengguna aplikasi.

`POST /login/` menerima email dan kata sandi dari isian pengguna, membaca
`users.password_hash`, lalu memeriksa kecocokannya. Jika berhasil, respons
berisi profil aman (`id`, `name`, `email`) dan token Bearer. Kata sandi/hash
tidak dikirim kembali. Kata sandi salah mendapat HTTP 401; database tidak
tersedia mendapat HTTP 503.

`GET /auth/me` dan `GET /api/v1/goats` memerlukan header
`Authorization: Bearer TOKEN_DARI_LOGIN`. Membuka kedua alamat langsung di
browser tanpa token akan menghasilkan HTTP 401. `/health/database` tetap
dapat dipakai untuk pemeriksaan koneksi lokal.

Untuk membuat akun lain, buka terminal di folder backend:

```powershell
& '.\.venv\Scripts\python.exe' -B buat_pengguna.py
```

Ketik nama, email, dan kata sandi ketika diminta. Kata sandi tidak ditampilkan
dan tidak disimpan sebagai teks biasa. Akun dengan email yang sudah terdaftar
tidak ditimpa. Untuk sementara pengguna memiliki akses aplikasi yang sama;
belum ada pembagian peran atau kepemilikan kambing per pengguna.

Rujukan:
- https://packaging.python.org/en/latest/guides/installing-using-pip-and-virtual-environments/
- https://docs.sqlalchemy.org/en/20/dialects/mysql.html
- https://uvicorn.dev/settings/

## Struktur setelah refactoring

`main.py` mendaftarkan router dari `api/__init__.py`. Endpoint dipisahkan ke
`api/goats.py`, `devices.py`, `sessions.py`, `notes.py`, dan `activities.py`.
`api/common.py` berisi dependensi autentikasi/koneksi, transaksi, dan pembacaan
objek bersama. `feature_schemas.py` tetap menjadi kontrak isian/respons fitur.
Pemecahan modul tidak mengubah alamat endpoint atau struktur tabel database.

Berkas `features.py` lama telah diganti modul `api/`. Penjelasan alur lengkap
tersedia dalam PDF di `../Dokumentasi`.

## Menjalankan di laptop lain

Lihat `../Dokumentasi/Panduan_GoatTrack_di_Laptop_Lain.pdf` dan
`../database/dbgoattrack.sql`. SQL membuat database bila belum ada dan memuat
struktur kosong; tidak membawa akun. Pastikan database baru/kosong dan
MariaDB kompatibel. Buat ulang .venv, .env, lalu akun melalui buat_pengguna.py.
Versi teruji server lokal adalah MariaDB 10.11.16; PHP tidak menentukan
kompatibilitas sintaks database. ZIP disiapkan sendiri oleh pengguna.

Untuk memperbarui database lama agar mendukung aksi Hapus dari daftar kambing,
pilih database GoatTrack di phpMyAdmin dan jalankan
`../database/tambah_arsip_kambing.sql`, lalu mulai ulang FastAPI.

Untuk sesi login tanpa batas waktu pada database lama, jalankan
`../database/tambah_sesi_login.sql` sebelum memulai ulang FastAPI.
Login baru diterima sampai sesi diakhiri lewat `POST /auth/logout`.

## Penyiapan collar oleh tim

Pendaftaran hanya dilakukan pada laptop/server backend, bukan melalui aplikasi
peternak. Saat ID dan MAC asli sudah diketahui, jalankan:

```powershell
& '.\.venv\Scripts\python.exe' -B daftarkan_perangkat.py
```

Isi ID firmware dan MAC Wi-Fi ESP32 sebenarnya. Kode akses acak ditampilkan
sekali sesudah transaksi berhasil; database hanya menyimpan hash. ID atau MAC
duplikat ditolak dan perangkat lama tidak ditimpa. Proses ini tidak mengatur
Wi-Fi atau mengunggah firmware ke ESP32.

Peternak membuka menu Perangkat, memperbarui daftar, memilih collar, lalu
menekan Pasangkan ke kambing. Jika tidak ada collar, hubungi tim. Isian MAC,
pendaftaran, dan kode akses tidak ditampilkan pada halaman peternak. Endpoint
POST /api/v1/devices sudah dihapus; skrip memakai device_registration.py.
