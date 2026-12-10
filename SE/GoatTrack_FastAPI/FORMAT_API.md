# Format data API GoatTrack

## Endpoint dasar dan autentikasi

| Metode dan alamat      | Fungsi                                                                              |
| ---------------------- | ----------------------------------------------------------------------------------- |
| `GET /`                | Memeriksa apakah proses FastAPI merespons.                                          |
| `GET /health/database` | Membaca nama database, versi server, dan waktu UTC langsung dari database.          |
| `GET /api/v1/goats`    | Membaca daftar kambing dari tabel `goats`.                                          |
| `POST /login/`         | Memeriksa akun dari tabel `users`, lalu mengembalikan profil aman dan token Bearer. |
| `GET /auth/me`         | Membaca profil pengguna yang sedang login menggunakan token Bearer.                 |

Dokumentasi interaktif tersedia pada `/docs`.

Login mengembalikan `access_token`, `token_type` bernilai `bearer`, `expires_in`
dalam detik, serta `user` berisi `id`, `name`, dan `email`. Kata sandi dan hash
tidak termasuk respons. `/auth/me` dan `/api/v1/goats` memerlukan header
`Authorization: Bearer TOKEN_DARI_LOGIN`. Token yang hilang, salah, atau
kedaluwarsa mendapat HTTP 401.

`/health/database` mengembalikan `status: "connected"` jika query database
berhasil. Jika database tidak dapat diakses, endpoint database mengembalikan
HTTP **503**, bukan pesan sukses atau angka contoh. Kata sandi dan alamat
koneksi lengkap tidak dikirim dalam respons.

## Identitas kambing

- `goat_id`: bilangan bulat positif, sesuai primary key `goats.goat_id`.
- `name_or_tag`: nama atau penanda yang tersimpan dalam database.
- `age_months`: usia dalam bulan, boleh `null` jika belum diketahui.
- `gender`: `Jantan` atau `Betina`.
- `physical_traits`: ciri fisik, boleh `null`.

Tulisan seperti `GT-GOAT-01` pada tampilan atau dataset tidak otomatis sama
dengan primary key angka. Pemetaan identitas perlu menggunakan data kambing
yang benar ketika pengisian data dan integrasi fitur dikerjakan.

Parameter daftar: `limit` antara 1–100 (bawaan 50), `offset` minimal 0.
Contoh: `/api/v1/goats?limit=20&offset=0`.

Jika tabel belum berisi kambing, respons yang benar adalah:

```json
{
  "items": [],
  "total": 0,
  "limit": 50,
  "offset": 0
}
```

Jika ada data, setiap objek dalam `items` memuat atribut kambing di atas,
beserta `created_at` dan `updated_at`.

## Tanggal dan waktu

- Database menyimpan waktu kalender dalam **UTC**, sesuai rancangan tabel.
- API mengirim tanggal/waktu ISO 8601 dengan zona UTC (`Z` atau `+00:00`).
- Flutter menampilkan waktu pengamatan dalam **WITA / Asia/Makassar (UTC+8)**.
- Nilai tanggal saja memakai `YYYY-MM-DD` dan harus jelas sebagai tanggal
  pengamatan WITA. Filter tanggal aktivitas mengubah batas
  hari WITA menjadi rentang UTC sebelum membaca database.
- `timestamp_ms` sensor adalah waktu relatif perangkat, bukan waktu kalender.
  Waktu tersebut tidak langsung diubah menjadi tanggal pengamatan tanpa acuan.

## Nama aktivitas dan satuan durasi

Nama aktivitas memakai ejaan yang sama dengan model dan enum database:

| Label          | Kolom durasi di `activity_summaries` |
| -------------- | ------------------------------------ |
| Makan/Merumput | `grazing_seconds`                    |
| Berjalan       | `walking_seconds`                    |
| Tidak Aktif    | `inactive_seconds`                   |
| Berlari        | `running_seconds`                    |
| Berkelahi      | `fighting_seconds`                   |

Durasi API dan database memakai **detik**, dapat berupa angka desimal.
`valid_duration_seconds` adalah jumlah kelima durasi, hanya untuk window valid
yang dihitung. Flutter mengubah detik menjadi menit/jam untuk tampilan.

Respons aktivitas menyertakan identitas kambing dan `model_version`.
Worker mengklasifikasikan CSV yang diterima dan mengaitkan hasilnya dengan sesi penggunaan collar.

`confidence_score`, jika tersedia, bernilai 0–1 dan belum tentu terkalibrasi.
Nilai `null` berarti skor tidak tersedia, bukan keyakinan nol persen.

## API fitur aplikasi

Semua endpoint berikut menggunakan header Bearer. Daftar mengembalikan
`items`, `total`, `limit`, `offset`; limit maksimal 100.

| Metode dan alamat                | Fungsi                                                      |
| -------------------------------- | ----------------------------------------------------------- |
| GET /api/v1/goats                | Daftar kambing, collar aktif, waktu rekaman terakhir.       |
| GET /api/v1/goats/{id}           | Profil kambing.                                             |
| POST /api/v1/goats               | Tambah identitas kambing.                                   |
| PUT /api/v1/goats/{id}           | Ubah identitas kambing.                                     |
| GET /api/v1/devices              | Daftar perangkat, pemasangan aktif, penerimaan terakhir.    |
| PATCH /api/v1/devices/{id}       | Ubah status Active/Inactive/Maintenance.                    |
| GET /api/v1/sessions             | Riwayat penggunaan, filter goat_id/device_id.               |
| POST /api/v1/sessions            | Catat pemasangan; end_time kosong berarti masih aktif.      |
| POST /api/v1/sessions/{id}/close | Selesaikan penggunaan dengan end_time.                      |
| GET /api/v1/care-logs            | Catatan, filter goat_id/record_type.                        |
| GET /api/v1/care-logs/{id}       | Detail catatan.                                             |
| POST /api/v1/care-logs           | Tambah catatan atas nama pengguna login.                    |
| PUT /api/v1/care-logs/{id}       | Ubah catatan sendiri.                                       |
| DELETE /api/v1/care-logs/{id}    | Hapus catatan sendiri setelah konfirmasi aplikasi.          |
| GET /api/v1/activity-summary     | Lima durasi, parameter goat_id/date/model_version opsional. |

Pada ringkasan, goat_id dan date wajib; model_version opsional. Jika versi tidak
ditentukan, API memakai versi dari prediksi terbaru pada hari terpilih.
Waktu window dipotong pada batas hari. `received_at` berasal dari penerimaan
berkas aktual, bukan waktu tombol refresh ditekan.
API juga mengembalikan `upload_pause_seconds`. Durasi ini berasal dari jeda
yang dilaporkan lewat CSV berikutnya dan dihitung menurut tanggal WITA serta
waktu pemasangan collar. Dashboard menampilkan durasi ini di bawah lima kartu
aktivitas. Jeda berada di luar perhitungan `valid_duration_seconds`.

Isian sesi: goat_id angka, device_id teks, start_time ISO 8601 dengan zona,
end_time opsional. Waktu yang bertumpang tindih untuk collar atau kambing yang
sama ditolak HTTP 409. Perangkat nonaktif tidak dapat dipasang.

Isian catatan: goat_id, record_type Kondisi/Pemeliharaan, title, description
opsional, event_time ISO 8601 dengan zona. user_id diambil dari token.

Pendaftaran dilakukan tim melalui `daftarkan_perangkat.py` di server.
`POST /api/v1/devices` tidak tersedia (405); aplikasi peternak hanya memilih
collar yang sudah disiapkan. Kode akses ditampilkan sekali oleh skrip dan
database menyimpan SHA-256-nya. GET tidak mengirim credential/hash.
Pengiriman perangkat memakai kode ini melalui endpoint CSV.

Kegagalan: 401 login diperlukan, 403 bukan pembuat catatan, 404 tidak ditemukan,
409 benturan data/waktu, 422 isian tidak valid, 503 database tidak tersedia.

## Kontrak pengiriman CSV collar - versi 1

Versi kontrak: goattrack.sensor-upload.v1

### 1. Alur pengiriman

1. Collar membaca sensor pada target 25 Hz dan menulis ke microSD selama satu jam. Wi-Fi mati selama rekaman.
2. Collar menutup CSV, lalu menjedakan perekaman dan menyalakan Wi-Fi.
3. Jika koneksi belum terbentuk dalam 60 detik, collar mematikan Wi-Fi dan melanjutkan ke CSV baru.
4. Setelah tersambung, collar mengirim CSV dari yang paling lama. FastAPI mengonfirmasi berkas yang sudah tersimpan.
5. Collar mematikan Wi-Fi dan lanjut merekam setelah antrean selesai, percobaan gagal, atau batas total 15 menit tercapai. Berkas tertunda masuk antrean jeda berikutnya.
6. Worker mengklasifikasikan berkas setelah penerimaan.

Konfirmasi penerimaan berkas berbeda dari konfirmasi klasifikasi selesai.
Collar tidak perlu menunggu seluruh klasifikasi selesai untuk menandai
berkas sebagai sudah diterima server.

Berkas akhir yang lebih pendek akibat penghentian dini tetap dapat dikirim.
Kualitas dan kelayakan klasifikasinya diperiksa dari data yang tersedia.

### 2. Endpoint CSV

| Metode dan alamat                         | Fungsi                                           |
| ----------------------------------------- | ------------------------------------------------ |
| POST /api/v1/sensor-files                 | Menerima satu CSV dan metadata pendamping.       |
| GET /api/v1/sensor-files/{sensor_file_id} | Membaca status penerimaan dan pemrosesan berkas. |

Endpoint perangkat menggunakan kredensial collar.
Endpoint aplikasi yang sudah tersedia tetap menggunakan token login pengguna.

### 3. Autentikasi perangkat

Header yang dikirim collar:

```http
X-Device-ID: GT-NODE-01
X-Device-Token: KODE_AKSES_PERANGKAT_ASLI
```

Ketentuan:

- X-Device-ID harus sesuai dengan perangkat yang terdaftar.
- X-Device-Token adalah kode akses perangkat yang disiapkan oleh tim.
- Backend memeriksa kode tersebut terhadap hash yang tersimpan di database.
- Kode akses tidak dikirim kembali dalam respons.
- Kata sandi akun pengguna tidak digunakan sebagai kode akses collar.
- ID perangkat pada metadata harus sama dengan X-Device-ID.
- Akses status berkas dibatasi pada perangkat pemilik berkas tersebut.

Nilai pada contoh header adalah ilustrasi, bukan kredensial siap pakai.
Kredensial asli disimpan secara privat oleh tim.

### 4. Bentuk permintaan unggahan

Permintaan memakai multipart/form-data dengan dua bagian:

| Nama bagian | Isi                                                         |
| ----------- | ----------------------------------------------------------- |
| file        | Isi biner satu berkas CSV yang sudah ditutup.               |
| metadata    | Teks JSON UTF-8 yang menjelaskan identitas dan asal berkas. |

CSV dikirim sebagai berkas, bukan sebagai teks base64 dalam JSON.
Penanda boundary multipart harus sesuai dengan isi permintaan.

Metadata versi awal:

| Field            | Tipe             | Ketentuan                                                                                                   |
| ---------------- | ---------------- | ----------------------------------------------------------------------------------------------------------- |
| schema_version   | string           | Harus goattrack.sensor-upload.v1.                                                                           |
| device_id        | string           | ID collar terdaftar; maksimal 32 karakter.                                                                  |
| boot_id          | string           | Identitas boot; maksimal 64 karakter. Tetap sama selama satu boot dan berubah ketika perangkat mulai ulang. |
| file_sequence    | integer          | Nomor berkas mulai dari 1 dalam satu boot. Bertambah ketika membuat CSV berikutnya.                         |
| firmware_version | string           | Versi firmware yang menghasilkan CSV.                                                                       |
| file_sha256      | string           | SHA-256 isi CSV, berupa 64 karakter heksadesimal.                                                           |
| `time_reference` | object atau null | Acuan waktu untuk boot dan rentang CSV ini. Bentuk dan aturan penggunaannya dijelaskan pada bagian 12.      |

Contoh struktur metadata:

```json
{
  "schema_version": "goattrack.sensor-upload.v1",
  "device_id": "GT-NODE-01",
  "boot_id": "contoh-boot-unik-001",
  "file_sequence": 1,
  "firmware_version": "GoatTrack_Logger_Upload_v1",
  "file_sha256": "<ISI_SHA256_ASLI_CSV>",
  "time_reference": null
}
```

Contoh di atas hanya menunjukkan struktur.
file_sha256 harus diganti dengan hash berkas sebenarnya.
Nama firmware dan boot_id juga harus berasal dari perangkat yang digunakan.

time_reference bernilai null berarti waktu kalender belum tersedia.
Backend menyimpan keadaan ini secara jelas dan menunda pemrosesan yang
memerlukan penempatan waktu/sesi. Waktu penerimaan tidak dijadikan
pengganti waktu perekaman.

Bentuk acuan waktu, aturan validasi, dan pemetaan sesi dijelaskan
pada bagian 12. Contoh metadata sebelumnya menampilkan kondisi
saat acuan waktu belum tersedia.

Metadata dapat menyertakan `"upload_pause": {"start_ms": 3600000, "end_ms": 3660000}`
pada CSV setelah jeda. Kedua nilai menggunakan acuan `timestamp_ms` dari boot
yang sama. `end_ms` harus cocok dengan timestamp sampel pertama CSV. Unggahan
firmware lama boleh menghilangkan kolom ini.

### 5. Format CSV

Header harus:

```csv
sample_index,timestamp_ms,ax,ay,az,gx,gy,gz
```

| Kolom        | Ketentuan                                                            |
| ------------ | -------------------------------------------------------------------- |
| sample_index | Bilangan bulat positif; berurutan untuk sampel yang dicatat.         |
| timestamp_ms | Bilangan bulat tidak negatif; waktu relatif sejak perangkat menyala. |
| ax, ay, az   | Angka akselerasi dalam g.                                            |
| gx, gy, gz   | Angka kecepatan sudut dalam derajat/detik.                           |

Ketentuan tambahan:

- CSV menggunakan UTF-8 dengan pemisah koma.
- Angka desimal menggunakan titik.
- Setiap baris data mempunyai delapan kolom.
- Nilai sensor harus berupa angka berhingga; NaN dan infinity ditolak.
- Urutan timestamp harus meningkat.
- Pergantian CSV tidak mengulang timestamp_ms dari nol.
- sample_index direncanakan berlanjut antarberkas dalam boot yang sama.
- Boot baru dibedakan melalui boot_id.
- CSV tidak memerlukan kolom label, episode_id, atau reviewed untuk inferensi.

Satu jam pada 25 Hz menargetkan sekitar 90.000 sampel.
Angka tersebut bukan alasan untuk membuat sampel buatan ketika data hilang.

Kesalahan struktur CSV dibedakan dari kegagalan kualitas window:
kesalahan struktur menyebabkan berkas tidak layak diproses, sedangkan
window yang tidak memenuhi pemeriksaan kualitas dicatat sebagai dilewati.

### 6. Batas unggahan awal

| Batas                         | Nilai                                    |
| ----------------------------- | ---------------------------------------- |
| Jumlah CSV per permintaan     | 1 berkas.                                |
| Ukuran CSV maksimum           | 16 MiB atau 16.777.216 byte.             |
| Ukuran teks metadata maksimum | 16 KiB atau 16.384 byte.                 |
| Format CSV                    | CSV UTF-8 dengan header yang ditetapkan. |

Backend memeriksa ukuran selama membaca unggahan.
Content-Length, nama berkas dan ekstensi saja tidak cukup sebagai pemeriksaan.

Nama berkas dari perangkat hanya menjadi informasi.
Lokasi penyimpanan ditentukan backend; perangkat tidak boleh menentukan
jalur penyimpanan server.

Batas ini merupakan pengaturan awal dan dievaluasi melalui pengujian.

### 7. Identitas berkas dan pengiriman ulang

Identitas berkas:

(device_id, boot_id, file_sequence)

Aturan:

- Identitas baru dan berkas valid: simpan sebagai unggahan baru.
- Identitas sama dengan isi dan metadata tetap: kembalikan catatan yang sama.
- Identitas sama tetapi isi atau metadata berubah: tolak sebagai konflik.
- Pengiriman ulang tidak membuat baris sensor_files atau prediksi ganda.
- Backend tidak menimpa berkas lama secara diam-diam.
- Hilangnya respons setelah penyimpanan dapat ditangani dengan mengirim
  ulang identitas dan isi yang sama.

Perubahan acuan waktu dilakukan melalui alur koreksi yang ditetapkan
tersendiri, bukan dengan mengubah metadata pada unggahan ulang.

### 8. Konfirmasi penerimaan

Contoh unggahan baru yang sudah tersimpan:

HTTP 202 Accepted

```json
{
  "sensor_file_id": 123,
  "device_id": "GT-NODE-01",
  "boot_id": "contoh-boot-unik-001",
  "file_sequence": 1,
  "file_sha256": "<SHA256_YANG_SUDAH_DIVERIFIKASI>",
  "stored": true,
  "duplicate": false,
  "processing_status": "Pending",
  "status_url": "/api/v1/sensor-files/123"
}
```

Nilai ID dan hash pada contoh merupakan ilustrasi.

stored=true hanya diberikan setelah berkas lengkap dan catatan
penerimaan berhasil disimpan.

Untuk pengiriman ulang yang sudah tersimpan, respons HTTP 200
mengembalikan sensor_file_id yang sama, stored=true, duplicate=true,
dan status pemrosesan saat itu.

Collar menandai berkas terkirim setelah respons valid cocok dengan
identitas dan hash berkas yang dikirim. Keberhasilan koneksi TCP atau
respons HTTP tanpa pemeriksaan isi belum cukup.

Jika respons tidak diterima, berkas tetap tersedia untuk dicoba ulang.

Logger AutoHapus memeriksa `GET /api/v1/sensor-files/{sensor_file_id}`
pada jendela unggah. Logger memerlukan konfirmasi `Processed`,
`accepted_windows` minimal satu, serta kecocokan identitas perangkat,
boot, nomor segmen, dan SHA-256. Setelah pemeriksaan lulus, logger
menghapus pasangan `.csv` dan `.json` dari microSD dan menyimpan
penanda `.sent`. Jika pemeriksaan gagal, pasangan berkas tetap tersedia.
Berkas `.csv.part` dikelola melalui pemulihan manual.

### 9. Status pemrosesan

| Status     | Arti                                                                        |
| ---------- | --------------------------------------------------------------------------- |
| Pending    | Berkas tersimpan dan menunggu pemrosesan atau kelengkapan acuan waktu/sesi. |
| Processing | Backend sedang memproses berkas.                                            |
| Processed  | Pemrosesan selesai; hasil dan laporan window sudah tersimpan.               |
| Failed     | Pemrosesan gagal dan memiliki alasan kegagalan yang dapat ditelusuri.       |

Status penerimaan dan hasil klasifikasi diperiksa terpisah.
Respons status direncanakan memuat:

- sensor_file_id;
- identitas perangkat dan berkas;
- processing_status;
- received_at;
- waktu awal/akhir rekaman jika sudah diketahui;
- model_version jika sudah ditetapkan;
- jumlah window diterima/dilewati jika sudah dihitung;
- alasan menunggu atau kegagalan jika ada.

Nilai yang belum diketahui menggunakan null, bukan angka atau waktu buatan.
Respons tidak memperlihatkan token, hash kredensial, atau jalur privat server.

### 10. Respons kegagalan

| HTTP | Penggunaan                                                                              |
| ---- | --------------------------------------------------------------------------------------- |
| 401  | Kredensial perangkat hilang atau salah.                                                 |
| 403  | Perangkat tidak diizinkan melakukan operasi tersebut.                                   |
| 404  | Berkas yang diminta tidak ditemukan.                                                    |
| 408  | Isi unggahan berhenti dikirim. Collar dapat mencoba ulang berkas yang sama.             |
| 409  | Identitas berkas sama tetapi isi/metadata berbenturan.                                  |
| 413  | Ukuran unggahan melampaui batas.                                                        |
| 422  | Metadata, versi kontrak atau format data tidak valid; termasuk hash berkas tidak cocok. |
| 503  | Database atau layanan penyimpanan belum tersedia.                                       |

Kegagalan proses setelah unggahan diterima dicatat sebagai status Failed,
bukan diubah menjadi konfirmasi klasifikasi berhasil.

Collar tidak mengulang seluruh kegagalan secara terus-menerus:
kegagalan koneksi/layanan diberi jeda sebelum dicoba ulang;
kesalahan kredensial, format, batas ukuran atau konflik perlu diperiksa tim.

### 11. Hubungan dengan klasifikasi dan Flutter

- Model: Random Forest terpilih dari validasi.
- Target pembacaan: 25 Hz.
- Window: lima detik, tanpa overlap.
- Target: 125 sampel per window.
- Fitur: 40 fitur dengan rumus dan urutan seperti pelatihan.
- Hasil: lima aktivitas yang sudah ditetapkan.
- Backend menentukan hubungan kambing melalui waktu rekaman dan sessions.
- Durasi hanya berasal dari window yang memenuhi pemeriksaan.
- Hasil tersimpan di database dan dibaca Flutter melalui API aktivitas.
- Pembuatan endpoint dan pengujian unggahan dilakukan pada tahap implementasi berikutnya.

### 12. Acuan waktu rekaman dan pemetaan sesi

#### 12.1. Bentuk time_reference

Kolom timestamp_ms pada CSV menggunakan milidetik sejak perangkat menyala.
Backend membutuhkan satu pasangan waktu untuk mengubahnya menjadi waktu UTC.
Pasangan itu harus berasal dari device_id dan boot_id yang sama dengan CSV.

Jika acuan tersedia, time_reference berbentuk:

```json
{
  "anchor_timestamp_ms": 3600000,
  "anchor_utc": "2026-11-18T01:00:00.000Z",
  "source": "sntp",
  "uncertainty_ms": 500
}
```

Nilai di atas hanya contoh format. Angka 500 bukan hasil pengukuran collar.

| Field                 | Ketentuan                                                                                                                                                                                 |
| --------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `anchor_timestamp_ms` | Bilangan bulat tidak negatif. Waktu relatif perangkat ketika pasangan acuan dicatat.                                                                                                      |
| `anchor_utc`          | Tanggal dan jam UTC dalam ISO 8601 dengan akhiran `Z`. Nilai ini merujuk pada saat yang sama dengan `anchor_timestamp_ms`.                                                                |
| `source`              | `sntp` untuk sinkronisasi waktu perangkat yang berhasil, atau `manual_verified` untuk acuan yang diverifikasi tim.                                                                        |
| `uncertainty_ms`      | Bilangan bulat tidak negatif. Batas perkiraan selisih waktu untuk seluruh rentang CSV, termasuk ketelitian acuan dan kemungkinan drift timer. Gunakan estimasi yang didukung pemeriksaan. |

Firmware v3 menyimpan satu acuan SNTP tetap di `clock.json` pada folder setiap
boot. Collar mencoba sinkronisasi saat mulai merekam dan mengulangnya jika
koneksi belum tersedia. Setelah tersimpan, acuan yang sama dipakai untuk
seluruh unggahan dan pengiriman ulang dari boot itu, termasuk setelah restart.
Acuan memuat pasangan UTC dan waktu relatif serta margin sinkronisasi dan drift.
Acuan yang dicatat setelah perekaman mulai dapat mencakup sampel sebelumnya
dalam boot yang sama.

Perekaman tetap berjalan saat SNTP belum tersedia. Berkas dari boot aktif
menunggu acuan sebelum diunggah. Berkas dari boot terdahulu tanpa acuan
diunggah dengan `time_reference: null` dan menunggu koreksi waktu yang dapat
diverifikasi. Berkas multipart yang berhenti mengirim data selama 20 detik
ditolak dengan HTTP 408 dan dapat diunggah ulang dengan identitas yang sama.

Untuk unggahan manual CSV lama, tim dapat memakai manual_verified apabila
ada bukti yang menghubungkan timestamp tertentu pada CSV dengan jam
pengamatan yang diketahui. Jam pemasangan yang dicatat di aplikasi dapat
menjadi acuan jika waktu itu benar-benar tercatat bersama timestamp sensor
pada kejadian yang sama. Jika pasangan waktu tidak dapat diverifikasi,
isi time_reference dengan null.

#### 12.2. Konversi ke waktu kalender

```text
selisih_ms = timestamp_ms - anchor_timestamp_ms
waktu_rekaman_utc = anchor_utc + selisih_ms milidetik
```

Contoh:

- anchor_timestamp_ms = 3600000
- anchor_utc = 2026-11-18T01:00:00.000Z
- timestamp_ms sampel = 1800000
- Waktu sampel = 2026-11-18T00:30:00.000Z atau 08.30 WITA.

Selisih dapat bernilai negatif jika sampel diambil sebelum acuan dicatat.
Backend menyimpan waktu kalender dalam UTC. Flutter menampilkan WITA.
received_at tetap mencatat waktu penerimaan berkas secara terpisah.

#### 12.3. Pergantian berkas dan boot baru

- Saat CSV berganti pada boot yang sama, boot_id tetap sama,
  file_sequence bertambah, dan timestamp_ms dilanjutkan.
- Saat perangkat mulai ulang, buat boot_id baru. file_sequence mulai
  lagi dari 1 dan timestamp_ms mengikuti timer boot baru.
- Simpan identitas boot dan acuan yang tersedia bersama berkas antrean,
  supaya berkas lama masih dapat dikirim dengan metadata asalnya.
- Acuan dari boot baru tidak dapat digunakan untuk mengonversi CSV dari
  boot sebelumnya. Setiap CSV mencakup data dari satu boot.

#### 12.4. Menentukan sesi penggunaan collar

Backend mencari sesi pada tabel sessions berdasarkan device_id dan
rentang UTC rekaman. Riwayat sesi yang sudah selesai juga diperiksa
karena berkas dapat diterima setelah collar dilepas.

1. Konversi waktu sampel pertama dan terakhir. Bentuk rentang nominal
   berkas dari waktu sampel pertama hingga waktu sampel terakhir + 40 ms.
   Tambahan 40 ms mewakili interval pembacaan target.
2. Perluas awal dan akhir rentang masing-masing sebesar uncertainty_ms
   untuk pemeriksaan batas sesi.
3. Modelkan sesi sebagai [start_time, end_time). Sesi dengan end_time
   null belum memiliki batas akhir yang tercatat.
4. Kaitkan berkas dengan satu session_id hanya jika satu sesi untuk
   device_id tersebut mencakup seluruh rentang yang sudah diperluas.
   Backend mengambil goat_id dari sesi itu.
5. Sebelum menyimpan hasil, periksa kembali sesi dan pastikan seluruh
   interval setiap window lima detik berada dalam cakupan sesi.
   Simpan hanya window yang lolos pemeriksaan kualitas dan rentang waktu.

Pengelompokan memakai rentang rekaman. Status Active/Completed pada saat
unggahan dan kambing yang sedang memakai collar tidak menggantikan
pemeriksaan riwayat sesi.

#### 12.5. Waktu atau sesi belum pasti

| Kondisi                                                                                             | Tindakan backend                                                                                                                 |
| --------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| `time_reference` null                                                                               | Simpan CSV, isi `session_id` dan waktu kalender dengan `null`, serta laporkan `Pending` dengan alasan `waiting_for_time`.        |
| Acuan ada tetapi ketelitiannya belum dapat dipertanggungjawabkan                                    | Simpan CSV dan laporkan `Pending` dengan alasan `time_uncertain`. Tahan hasil sampai acuan diverifikasi.                         |
| Tidak ada sesi yang mencakup rentang rekaman                                                        | Simpan CSV dan laporkan `Pending` dengan alasan `waiting_for_session`.                                                           |
| Rekaman melintasi pergantian sesi, atau batasnya tidak dapat dipastikan karena ketidakpastian waktu | Simpan CSV utuh dan laporkan `Pending` dengan alasan `session_boundary`. Versi awal menahan seluruh berkas untuk peninjauan tim. |
| Satu sesi mencakup seluruh rentang dengan acuan yang valid                                          | Kaitkan berkas dengan sesi tersebut dan masukkan ke antrean klasifikasi.                                                         |

Alasan di atas dilaporkan sebagai keterangan status Pending.
Untuk versi awal, satu sensor_file_id terhubung dengan satu session_id
saat prediksi disimpan.

Jika tim memperoleh acuan waktu atau informasi sesi yang dapat dibuktikan,
tim meninjau berkas yang sudah tersimpan dan menjalankan kembali pemeriksaan
waktu serta sesi sebelum klasifikasi. Koreksi dicatat terpisah. Identitas
dan metadata unggahan awal tetap menjadi dasar pemeriksaan pengiriman ulang.
Pengiriman ulang dengan metadata yang berubah tetap mengikuti aturan
konflik pada bagian 7.

Berkas Pending dapat memperoleh stored=true sesuai bagian 8 jika CSV
dan catatan penerimaan sudah tersimpan. Dashboard hanya menghitung
window valid yang telah diklasifikasikan dan terhubung ke sesi.

### Pemeriksaan sinyal dalam model versi 2

Aturan dari manifest model memeriksa apakah setidaknya 120 window lolos
pemeriksaan sampel dan 97,5% di antaranya memiliki variasi
percepatan paling banyak 0,008 g serta variasi giroskop paling banyak 0,5°/s.
Variasi dihitung dari norma simpangan baku ketiga sumbu per window.

Pada rilis dengan `static_label` bernilai `Tidak Aktif`, setiap window
yang memenuhi batas variasi pada berkas tersebut dicatat sebagai `Tidak Aktif`.
Window yang memiliki lebih banyak gerak tetap dinilai Random Forest. Worker
mencatat jumlah `static_inactive_windows` dan menyimpan `confidence_score`
kosong untuk label yang berasal dari aturan sinyal. Rilis sebelumnya tanpa
`static_label` mencatat `sinyal_statis_berkas` dan menahan prediksi.

CSV tetap tersimpan dan statusnya `Processed`. Ringkasan harian
menampilkan durasi yang didukung oleh versi pemrosesan terakhir setiap berkas.
Prediksi historis masih bisa diakses lewat parameter `model_version`.
