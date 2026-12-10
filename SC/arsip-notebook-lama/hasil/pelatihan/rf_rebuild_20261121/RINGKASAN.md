# Pelatihan ulang Random Forest GoatTrack

Model yang dipilih `rf-4f71f38115c40fbf3809db77809a5c59` memakai 180 pohon,
kedalaman maksimum 12, minimum empat window per daun, dan 24 fitur
akselerometer yang tahan rotasi. Model menghasilkan lima label GoatTrack.

## Dasar metode

- Data latih mencakup 7.102 potongan dari empat kambing Kamminga 2017.
  Label berasal dari video yang diselaraskan dengan IMU. Resampling 200 Hz
  ke 25 Hz dilakukan dalam setiap rangkaian label asli. Lima detik per
  window dipertahankan. [Dataset Kamminga 2017](https://doi.org/10.17026/dans-zp6-fmna)
- Studi sensor leher mendukung uji fitur gerak yang tahan rotasi. Studi pada
  19 kambing dengan IMU 25 Hz juga menunjukkan bahwa pemisahan per kambing
  memberikan penilaian yang lebih ketat. Karena itu, pemilihan model memakai
  validasi satu kambing disisihkan per putaran. [Kamminga dkk.](https://doi.org/10.1145/3191747) · [Jin dkk.](https://doi.org/10.3390/s26206424)
- Video YouTube bermanfaat sebagai contoh visual untuk meninjau definisi
  perilaku. Pelatihan memerlukan pasangan potongan IMU dengan label pada
  waktu yang sama. Data publik yang digunakan memenuhi hubungan itu.
- Sebanyak 262 potongan lokal dengan riwayat tinjauan cuplikan juga diuji
  sebagai data adaptasi. Pemberian bobot lokal 0,5 dan 1,5 meningkatkan
  sebagian skor lokal, sementara Macro-F1 lintas kambing untuk spesifikasi
  terpilih turun dari 87,23% menjadi 79,67% dan 79,00%. Model final memakai
  data publik berlabel video untuk melatih lima aktivitas.

## Pengujian

| Evaluasi | Random Forest sebelumnya | Random Forest baru |
| --- | ---: | ---: |
| Akurasi uji publik terpisah, 7.480 window | 24,20% | 82,57% |
| Macro-F1 uji publik terpisah | 14,82% | 75,00% |
| Recall Tidak Aktif pada uji publik | 1,64% | 87,30% |
| Recall Berjalan pada uji publik | 7,92% | 97,87% |
| Recall Makan/Merumput pada uji publik | 57,07% | 69,62% |

Uji publik memakai posisi sensor D untuk empat kambing Kamminga 2018.
Sumber uji dipisahkan dari pelatihan, dan hanya satu posisi digunakan per
hewan agar rangkaian yang direkam bersamaan tidak berulang dalam evaluasi.
Set ini memiliki 45 potongan Berlari dan satu potongan Berkelahi. Bukti
untuk Berkelahi pada sumber terpisah masih sangat terbatas.
[Dataset Kamminga 2018](https://doi.org/10.17026/dans-xhn-bsfb) · [Artikel peneliti](https://doi.org/10.1145/3191747)

Pada ablation dengan 24 fitur dan data yang sama, pembatasan pohon menaikkan
Macro-F1 validasi per kambing dari 86,37% ke 87,23%. Selisih Macro-F1 data
latih dan validasi turun dari 13,55 ke 11,45 poin persentase.

Pada pemeriksaan video GoatTrack B01, model baru benar pada 10 dari 16
potongan (62,50%). Model lama benar pada 13 dari 16 potongan yang semuanya
pernah menjadi bagian data latihnya. Evaluasi B01 mencakup tiga kelas,
dengan hanya dua potongan Tidak Aktif dan satu Berjalan. Nilai ini masih
terlalu kecil untuk memperkirakan kinerja lima kelas pada kambing GoatTrack.

## Rekaman meja dan FastAPI

Empat CSV meja (#20, #21, #23, #24) diverifikasi dengan SHA-256. Model lama
menghasilkan 2.876 prediksi Makan/Merumput pada berkas itu. Aturan pemeriksaan
sinyal baru menahan hasil aktivitas ketika sedikitnya 120 window tersedia
dan minimal 97,5% berada di bawah batas variasi percepatan 0,008 g dan giroskop
0,5°/s. Empat berkas tersebut menghasilkan nol prediksi setelah pemutaran ulang.

CSV yang sinyalnya ditahan tetap tersimpan, dengan alasan `sinyal_statis_berkas`
pada laporan pemrosesan. Aturan ini mengukur bukti gerak dan status pemasangan
collar tidak diukur langsung. Ketiga segmen publik panjang pada data pengembangan
tetap diklasifikasikan. Data uji publik terpisah belum menyediakan segmen berlabel
kontinu yang mencapai 120 window untuk menguji aturan berkas panjang itu.

Folder rilis FastAPI `model_assets_rf_rebuild_20261121` berisi manifest dan
artefak yang sudah diperiksa checksum-nya. Pengaturan `MODEL_ASSETS_DIR`
memilih folder tersebut. Folder `model_assets` tetap tersedia sebagai rilis
sebelumnya untuk perbandingan atau pemulihan.

Worker aktif telah memproses ulang keempat CSV meja. Ringkasan harian terbaru
pada dua profil uji menampilkan nol detik aktivitas. Pemeriksaan versi historis
masih menemukan 2.876 prediksi lama dan kedua durasi historis 7.190 detik.

## Berkas reproduksi

- `bangun_ulang_rf.py` membangun fitur dan memilih konfigurasi dari validasi per kambing.
- `uji_rf_rebuild.py` menguji data publik terpisah, cuplikan lokal, dan putar ulang CSV meja.
- `adaptasi_rf_goattrack.py` mencatat percobaan adaptasi dengan label lokal dari riwayat peninjauan.
- `validasi_rebuild.json`, `kontrol_regularisasi.json`, dan `uji_rebuild.json` memuat hasil numerik dan matriks kebingungan.
