# Metode dan interpretasi hasil

## Persiapan dan pemilihan

1. CSV Kamminga 2017 dibaca pada interval 5 ms dan CSV Kamminga 2018 pada 10 ms. Perhitungan fitur memakai sinyal yang diselaraskan ke 25 Hz. Untuk mencegah campuran label saat penyaringan, resampling hanya berjalan di dalam rangkaian dengan label asli, ID segmen, dan interval sampel yang konsisten. Setiap window terdiri dari 125 sampel.
2. Fitur kandidat mencakup statistik per sumbu dan magnitudo serta fitur gerak. Profil yang terpilih memakai 24 fitur akselerometer, antara lain magnitudo, dinamika gerak, frekuensi dan perubahan arah gravitasi. Rumus fitur gerak berasal dari modul yang juga dipakai pada backend GoatTrack.
3. Validasi menyisihkan satu kambing Kamminga 2017 per putaran. Skor pemilihan memakai 65% Macro-F1 dan 35% balanced accuracy. Kontrol pembatasan pohon memakai fitur dan pembagian kambing yang sama.
4. Setelah pemilihan, seluruh Kamminga 2017 dipakai untuk melatih model terpilih. Model, checksum, urutan fitur dan aturan sinyal backend disimpan ke manifest. Baru setelah itu CSV Kamminga 2018 dibaca untuk uji.

## Membaca tabel dan grafik

| Metrik | Makna |
|---|---|
| Akurasi | Persentase seluruh window yang prediksinya sesuai label acuan. |
| Macro-precision | Rata-rata precision per kelas. Precision menghitung seberapa banyak prediksi sebuah aktivitas yang sesuai label. |
| Macro-recall atau balanced accuracy | Rata-rata recall per kelas. Recall mengukur berapa banyak window berlabel suatu aktivitas yang dikenali. |
| Macro-F1 | Rata-rata skor F1 per kelas. F1 merangkum precision dan recall. |
| mAP | Rata-rata Average Precision per kelas. AP menggunakan skor probabilitas pada berbagai ambang dan dihitung terhadap satu kelas sekaligus. |
| Confusion matrix | Baris menunjukkan label acuan. Kolom menunjukkan prediksi. Persentase dihitung terhadap total pada setiap baris. |

Untuk ringkasan per kambing dan pemeriksaan lokal, metrik macro dihitung pada kelas dengan label acuan yang tersedia di kelompok itu. Jumlah kelas acuan dan jumlah window ikut dicatat. mAP pada kelompok dengan hanya satu label dikosongkan karena AP memerlukan contoh positif dan negatif.

## Batas perbandingan

- Uji publik Kamminga 2018 memakai rekaman posisi sensor D dari empat kambing, sesuai pengujian acuan. Tahap persiapan memakai bagian berlabel Tidak Aktif untuk memeriksa satuan akselerasi dan membentuk window di dalam rangkaian dengan satu label acuan. Hasil uji mengukur klasifikasi potongan yang sudah dibentuk dengan cara tersebut. Perekaman lapangan dapat memuat transisi aktivitas di tengah window.
- Pada uji publik, Berlari hanya berisi 45 window dan Berkelahi satu window. Skor kedua kelas itu perlu diverifikasi pada rekaman tambahan.
- Pemeriksaan B01 memakai 31 potongan IMU dari rekaman GT_00022. Sebanyak 16 berasal dari audit video B01. Untuk kelas langka, 7 potongan Berlari dan 8 Berkelahi berasal dari konfirmasi manual tim yang tercatat pada arsip. Video pembanding tim belum diperiksa ulang. Potongan W004913 dilewati karena jumlah sampelnya tidak memenuhi syarat. Kolom `asal_label` mencatat asal label pada data dan ekspor prediksi. Semua 31 potongan pernah masuk data latih model lama, sehingga hasil B01 bersifat eksploratif. Akurasi internal historis 48,56% berasal dari uji lokal model lama yang berbeda. Gunakan Kamminga 2018 untuk perbandingan utama pada uji terpisah.
- Notebook mengukur prediksi Random Forest. Aturan berkas yang hampir statis disertakan di metadata untuk kompatibilitas backend. Di FastAPI, aturan itu menandai window yang memenuhi syarat sebagai Tidak Aktif. Skor notebook dihitung sebelum aturan ini diterapkan.
- Referensi sumber untuk kedua dataset tercantum dalam `Readme.pdf` di masing-masing folder Kamminga. File sensor lokal yang disertakan berupa ekstrak sampel IMU dan catatan interval untuk reproduksi ringan. Video sumber B01 tetap berada di arsip proyek lama.
