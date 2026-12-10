# Pelatihan Dataset setelah Evaluasi

Folder ini mereproduksi pelatihan ulang Random Forest setelah evaluasi GoatTrack pada 21 November 2026. Data latih berasal dari empat kambing Kamminga 2017. Data uji berasal dari empat kambing Kamminga 2018. Kedua notebook dapat dijalankan memakai data yang tersedia di folder ini, tanpa menjalankan FastAPI, database, atau membuka folder pelatihan lama.

## Menyiapkan kernel

Di VS Code, buka folder ini dan pastikan ekstensi **Python** dan **Jupyter** tersedia. Gunakan Python **3.14.6** untuk mengikuti lingkungan pelatihan yang diuji. Jika ingin membuat lingkungan khusus dari terminal PowerShell yang sudah berada di folder ini, jalankan dua baris berikut.

```powershell
py -3.14 -m venv .venv
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt
```

Pada **Select Kernel**, pilih interpreter Python dari folder **.venv**. Jika Python yang sudah terpasang memiliki paket pada `requirements.txt`, interpreter tersebut juga bisa dipilih.

## Urutan menjalankan

1. Buka **GoatTrack_01_Persiapan_Dataset.ipynb** dan pilih **Run All**. Notebook memeriksa sumber, menyelaraskan frekuensi ke 25 Hz, membentuk window lima detik, menampilkan distribusi kelas, dan menyimpan fitur latih.
2. Setelah Notebook 01 selesai, buka **GoatTrack_02_Pelatihan_dan_Evaluasi.ipynb** dan pilih **Run All**. Notebook memvalidasi 12 konfigurasi, melatih dan membekukan pilihan, lalu membaca CSV uji. Bagian akhir menampilkan metrik keseluruhan, per kelas, dan pemeriksaan lokal B01.
3. Buka folder keluaran yang tercetak pada sel terakhir. Setiap eksekusi lengkap membuat subfolder hasil baru. Jika laptop terasa berat, ubah `N_JOBS` di Notebook 02 ke 1 atau 2.

## Struktur folder

| Lokasi | Isi |
|---|---|
| `config/` | Daftar sumber, checksum, dan jumlah window acuan. |
| `data/eksternal/` | Delapan CSV Kamminga yang dipakai dan PDF keterangan sumber dari arsip. Seluruh CSV publik sekitar 2,27 GB. |
| `data/pembanding/` | Model lama, metrik uji lokal historis, serta 3.875 sampel IMU dari 31 potongan B01 dengan asal label per potongan. |
| `template/rekaman/` | Catatan audit video dan daftar konfirmasi manual tim untuk pembanding B01. |
| `panduan/` | Metode pemilihan model, definisi metrik dan batas perbandingan. |
| `hasil/preparasi/` | Fitur latih, distribusi kelas dan metadata. Notebook 02 otomatis mengikuti penunjuk `terakhir.json`. |
| `hasil/pelatihan/` | Tabel kandidat, kontrol pembatasan pohon, prediksi, confusion matrix, PNG, model dan manifest. |
| `goattrack_dataset.py`, `rf_motion_features.py` | Membaca CSV, membentuk window dan menghitung fitur dengan rumus pelatihan ulang. |
| `goattrack_model.py`, `goattrack_visuals.py` | Validasi, pelatihan, evaluasi, dan grafik. |

## Hasil acuan

| Pemeriksaan | Acuan |
|---|---|
| Kamminga 2017 | 7.102 window latih; 4 kambing untuk validasi bergiliran. |
| Model terpilih | Profil `gerak_acc`, 24 fitur, 180 pohon, kedalaman maksimum 12, minimum 4 window per daun. |
| Kamminga 2018 | 7.480 window uji yang sama untuk kedua model. Akurasi **24,20% → 82,57%** dan Macro-F1 **14,82% → 75,00%**. |
| Pemeriksaan lokal B01 | Lima kelas. Ada 16 potongan dari audit video dan 15 dari konfirmasi manual tim, yaitu 7 Berlari dan 8 Berkelahi. Semua potongan pernah masuk data latih model lama. |

Grafik dan tampilan notebook menyajikan metrik dalam persen. CSV hasil menyimpan nilai metrik pada skala 0–1 dan jumlah window sebagai hitungan. Lihat [metode evaluasi](panduan/Metode_dan_Interpretasi.md) untuk membaca hasil.
