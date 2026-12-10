# Struktur database untuk laptop lain

`dbgoattrack.sql` berasal dari SHOW CREATE TABLE dan trigger database aktual,
bukan potongan tampilan phpMyAdmin. Delapan tabel dan empat trigger diuji
berhasil dibuat pada schema sementara MariaDB 10.11.16; semua tabel kosong.

Jalankan seluruh isi berkas di tab SQL phpMyAdmin; database dibuat/dipilih
otomatis. Gunakan database baru/kosong. Tidak ada DROP DATABASE,
DROP TABLE, INSERT akun, atau penghapusan constraint waktu dalam file ini.
Tidak boleh mengimpor lagi ke database berisi tabel lama.

MariaDB 10.4 bawaan sebagian XAMPP tidak mendukung WITHOUT OVERLAPS.
Periksa SELECT VERSION(); gunakan MariaDB kompatibel, disarankan 10.11 seperti
lingkungan yang diuji. Skrip tidak mengubah layanan database laptop tujuan.

Setelah impor, isi pengaturan backend lalu buat akun sendiri dengan
.venv\Scripts\python.exe -B buat_pengguna.py. Akun asli laptop Riann tidak
ikut file SQL struktur ini. Panduan lengkap ada di ../Dokumentasi.
