# GoatTrack - Paket persiapan dan pelatihan dataset

Revisi 12 November 2026. Alur aktif memakai satu ID **LAPANGAN-GABUNGAN** dengan target sekitar 20 jam. Dataset disusun dari dua pengambilan nyata; waktu gabungan bukan bukti alat merekam tanpa jeda.

## Mulai dari sini

1. Buka Notebook 1, Restart Kernel, dan jalankan tahap 1. Identitas, jalur, dan pengaturan dibaca dari config.
2. Tahap 2 memeriksa CSV gabungan, sumber aslinya, dan META asli. Status perangkat tidak diubah.
3. Lengkapi video acuan dan penanda pada tahap 4; anotasi tambahan dikerjakan setelah pemetaan siap.
4. Periksa anotasi, QC, review, dan fitur, lalu simpan ekspor pada tahap 8.
5. Isi EXPORT_DIR di Notebook 2 dengan ekspor gabungan terbaru. Kerjakan validasi train sebelum mengevaluasi test.

## File dan folder

| Lokasi | Kegunaan |
|---|---|
| GoatTrack_01_Persiapan_Dataset.ipynb | QC, sinkronisasi, anotasi, fitur, ekspor. |
| GoatTrack_02_Pelatihan_dan_Evaluasi.ipynb | Split, validasi, pemilihan model, test, laporan. |
| config/sesi.json | Satu identitas aktif, lokasi CSV, status review. |
| config/gabungan.json | Video acuan, offset waktu, dan pemetaan internal. |
| config/eksperimen.json | Target 20 jam, 25 Hz, window 5 detik, test_fraction 0.2, CV 3 fold, purge 5 detik. |
| config/contoh_sesi.json; contoh_gabungan.json | Contoh untuk konfigurasi baru; tidak dipakai otomatis. |
| data/rekaman/ | Sumber asli yang masih diperlukan untuk QC dan video acuan. Jangan dihapus hanya karena CSV gabungan sudah ada. |
| data/gabungan/ | CSV turunan dan laporan penggabungan; batas internal wajib dipertahankan. |
| template/rekaman/LAPANGAN-GABUNGAN/ | Satu tempat aktif untuk penanda, anotasi, interval, konteks, dan riwayat pemeriksaan. |
| hasil/verifikasi_komputer/ | Bukti QC; bukan pengganti status META perangkat. |
| hasil/preparasi/ | Ekspor baru Notebook 1 untuk Notebook 2. Hasil lama tidak menambah data independen. |
| hasil/pelatihan/ | Model dan evaluasi. Hasil sebelumnya merupakan riwayat, bukan hasil otomatis dataset gabungan. |
| panduan/ | Tiga PDF umum dan aturan pelabelan. |
| tests/ | Pemeriksaan kode dengan data contoh sementara. |
| __pycache__/ | Cache Python yang dibuat otomatis. |
| requirements.txt | Daftar pustaka Python. |

goattrack_core.py menangani CSV dan waktu; goattrack_dataset.py menangani persiapan; goattrack_combined.py menjaga gabungan dan batas internal; goattrack_split.py membagi kelompok; goattrack_model.py melatih dan mengevaluasi; goattrack_visuals.py membuat grafik. Simpan semuanya bersama notebook.

## Waktu video dan penanda

Semua baris memakai session_id yang sama. block_id B01/B02 hanya menentukan pemetaan internal, bukan sesi dataset terpisah. Notes anotasi dibiarkan kosong.

Waktu acuan tambahan dimulai pada 38095 detik (10:34:55). Tambahkan offset ini ke waktu lokal video tambahan. Timestamp sensor tambahan pada CSV gabungan sudah bergeser 38144695 ms dari sumbernya; jangan digeser dua kali. Dua anchor dan satu check nyata diperlukan per pemetaan. Jangan menghitung check dari anchor lalu menganggapnya bukti independen.

Video boleh berada di lokasi lain. Jika tidak ada di laptop, isi manual_video_reference, manual_video_duration_s, dan manual_video_reviewed dalam config/gabungan.json setelah diperiksa manusia. Program tidak menonton video tersebut.

## Anotasi dan fitur

7588 anotasi awal dibawa dengan label, waktu, episode, serta review yang sama. Window tambahan baru dibuat setelah pemetaan lengkap. Jangan hapus baris ketika membersihkan notes. Setiap baris harus tetap pada grid 5 detik. Gunakan aktivitas terlama; seri atau tidak jelas diberi AMBIGU/DROP. Jangan mengisi kelas hanya untuk memenuhi jumlah.

Satu kejadian yang berlanjut memakai episode_id sama; episode_refs memuat semua kejadian yang terlibat. ID kejadian baru tidak boleh digunakan kembali setelah batas alat dimatikan. Window tidak boleh melintasi batas tersebut.

Setiap window valid memakai 125 sampel asli dan menghasilkan 40 fitur. Tidak ada resampling atau pengisian data otomatis. Siap ekspor tidak sama dengan jumlah kejadian yang cukup untuk pengujian lima kelas.

## Pelatihan dan grafik

Target 80/20 berlaku pada kelompok kejadian; persentase window dapat berbeda dan purge mengurangi bagian train. Validasi tiga fold hanya memakai train. Scaler SVM/KNN hanya belajar dari train. Pilihan disimpan sebelum test; skor test tidak dipakai memilih ulang model.

Grafik utama menampilkan angka yang mudah dibaca. Precision, recall, mAP, variasi fold, dan waktu tetap ada di tabel. TAMPILKAN_GRAFIK_RINCI=True menampilkan grafik tambahan. Semua grafik yang ditampilkan disimpan saat ekspor/evaluasi.

Hasil tetap merupakan pengujian internal satu dataset gabungan, bukan bukti kinerja pada rekaman baru. Tidak ada klaim diagnosis penyakit.

## Eksperimen Random Forest dengan data eksternal

`latih_rf_dataset_eksternal.py` memakai empat CSV kambing G1–G4 dari
[dataset Kamminga](https://doi.org/10.17026/dans-zp6-fmna), berlisensi CC0.
Simpan CSV asli di `data/eksternal/Kamminga2017/` dengan nama `G1.csv`
sampai `G4.csv`. Skrip memeriksa checksum setiap CSV sebelum membacanya.

Rekaman publik diubah dari 200 Hz menjadi 25 Hz di dalam segmen berlabel
dan disusun menjadi window 5 detik. Empat puluh fitur memakai rumus yang
sama dengan GoatTrack. Eksperimen memakai fold episode asli untuk data
GoatTrack dan menyisihkan satu kambing per fold untuk data publik. Skrip
mencatat bobot tiap kandidat, dukungan setiap label, matriks kebingungan,
serta hasil perbandingan akhir pada test internal GoatTrack.

Jalankan dari folder `Pelatihan Dataset` memakai lingkungan Python backend
agar versi pustaka pada artefak sesuai dengan layanan klasifikasi.

```powershell
& '../Aplikasi/GoatTrack_FastAPI/.venv/Scripts/python.exe' -X utf8 -B latih_rf_dataset_eksternal.py 'hasil/pelatihan/rf_eksternal_baru'
```

Gunakan nama folder hasil baru tiap pelatihan. Periksa `evaluasi_rf_eksternal.json`
sebelum memasang kandidat di backend. Hasil pengujian internal masih
bergantung pada kualitas anotasi sesi LAPANGAN-GABUNGAN.

## Optimasi lanjutan Random Forest

`optimasi_random_forest.py` membandingkan fitur awal dengan fitur gerak yang
mencakup perubahan akselerasi dan giroskop, pola berulang, serta frekuensi.
Skor kandidat dihitung pada validasi episode dan validasi blok 30 menit.
Bagian test lama dipakai untuk membandingkan kandidat yang sudah dipilih.
`uji_rf_aktivitas_langka.py` menguji tambahan contoh Berlari dan Berkelahi
dari Kamminga tanpa memakai test GoatTrack untuk pemilihan.

Koreksi yang didukung cuplikan B01 tersimpan di
`template/rekaman/LAPANGAN-GABUNGAN/koreksi_video_rf_20261121.json`.
Skrip menerapkannya pada salinan bagian train dan memeriksa kecocokan ID,
label awal, serta waktu. Ekspor historis dan CSV sensor berfungsi sebagai
rujukan untuk mereproduksi perbandingan awal.

```powershell
& '../Aplikasi/GoatTrack_FastAPI/.venv/Scripts/python.exe' -X utf8 -B optimasi_random_forest.py 'hasil/pelatihan/rf_optimasi_baru' --koreksi 'template/rekaman/LAPANGAN-GABUNGAN/koreksi_video_rf_20261121.json'
& '../Aplikasi/GoatTrack_FastAPI/.venv/Scripts/python.exe' -X utf8 -B uji_rf_aktivitas_langka.py 'hasil/pelatihan/uji_kelas_langka_baru.json'
```

Hasil optimasi 21 November 2026 ada di `hasil/pelatihan/rf_optimasi_20261121/`.
Lihat `RINGKASAN.md` untuk hasil, keputusan penggunaan model, dan temuan video.

## Pelatihan ulang dari data berlabel video

`bangun_ulang_rf.py` memakai Kamminga 2017 dan membandingkan fitur gerak serta
batas kedalaman pohon dengan validasi per kambing. Artefak dipilih dan dibekukan
sebelum `uji_rf_rebuild.py` memeriksa rekaman Kamminga 2018, cuplikan B01 yang
ditinjau ulang, serta empat CSV uji meja. `adaptasi_rf_goattrack.py` memeriksa
apakah catatan video lokal membantu tanpa mengurangi generalisasi.

Sumber referensi, hasil setiap uji, dan alasan pemasangan model dicatat pada
`hasil/pelatihan/rf_rebuild_20261121/RINGKASAN.md`.
