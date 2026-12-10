# Evaluasi optimasi Random Forest GoatTrack

Eksperimen 21 November 2026 membandingkan 18 konfigurasi fitur, ukuran daun,
bobot kelas, dan bobot anotasi. Enam finalis dinilai dengan pembagian episode
asli dan blok waktu 30 menit dengan jeda 60 detik. Tiga uji tambahan memeriksa
pengaruh data publik pada Berlari dan Berkelahi. Analisis memakai 125 sampel
per window lima detik, dan 40 fitur awal berhasil direkonstruksi pada semua
8.368 window yang masuk train atau test.

Fitur gerak tambahan mencakup perubahan antar-sampel, energi frekuensi, dan
autokorelasi. Eksperimen fitur yang tahan perubahan orientasi mengikuti ide
dari [Goats on the Move](https://www.mdpi.com/2076-2615/14/13/1977) dan
[Kamminga dkk.](https://doi.org/10.1145/3191747).

| Metrik | Random Forest aktif | Kandidat eksperimen |
| --- | ---: | ---: |
| Macro-F1 validasi episode | 25,32% | 25,41% |
| Macro-F1 validasi blok waktu | 24,82% | 23,09% |
| Akurasi test internal | 48,56% | 62,03% |
| Macro-F1 test internal | 29,34% | 29,73% |
| Balanced accuracy test internal | 29,98% | 30,11% |
| Recall Tidak Aktif di test internal | 8,91% | 0,00% |

Kandidat mengenali lebih banyak Makan/Merumput dan lebih sedikit Berjalan
serta Tidak Aktif. Selisih Macro-F1 test sebesar 0,39 poin persentase memiliki
interval bootstrap 95% dari -2,26 sampai +2,20 poin. Model aktif dipertahankan
karena kandidat gagal pada validasi blok waktu dan kehilangan kemampuan
mengenali Tidak Aktif dalam test. Tambahan kelas langka publik juga menurunkan
Macro-F1 blok waktu GoatTrack dari 24,82% menjadi 22,07% tanpa kontrol atau
22,50% dengan contoh kelas lain dari [dataset publik](https://doi.org/10.17026/dans-zp6-fmna).

## Audit sumber label

Riwayat menunjukkan 5.751 dari 6.601 potongan train dan 1.382 dari 1.767
potongan test berawal dari perkiraan atau usulan pola. Angka ini mencatat
asal label, termasuk saat riwayat memuat konfirmasi pengguna sesudahnya.
Seluruh 55 label Berlari dan 58 label Berkelahi pada test berasal dari usulan
pola. Kapasitas mengenali lima kelas pada kambing baru masih perlu diuji
dengan rekaman independen yang berlabel video.

| Window dan waktu video B01 | Temuan | Tindakan |
| --- | --- | --- |
| W000391, 00:32:35–00:32:40 | Kotak collar terlihat dipegang orang selama sebagian besar cuplikan. | Keluarkan dari salinan train yang diaudit. |
| W001107, 01:32:15–01:32:20 | Kambing yang memakai collar terlihat makan di bak pakan. | Koreksi Tidak Aktif menjadi Makan/Merumput di salinan train. |
| W006394, 08:52:50–08:52:55 | Cuplikan lokal memperlihatkan pemakai collar di bak pakan. Label lama Berlari. | Cocokkan waktu dengan video pembanding yang dipakai untuk konfirmasi lama. |
| W006444, 08:57:00–08:57:05 | Tampak pemakai collar menunduk di pakan. Label lama Berkelahi. | Cocokkan waktu dan pemakai collar sebelum mengubah label. |
| W006628, 09:12:20–09:12:25 | Sebagian besar cuplikan tertutup atau buram. Label lama Berkelahi. | Cari sudut video lain sebelum menetapkan label. |

Audit lokal mencakup 18 potongan dari tiga kelas umum dan 15 contoh kelas
langka yang punya riwayat konfirmasi spesifik. Cuplikan hanya menilai apa
yang tampak pada video B01 di laptop. Untuk label langka yang berbeda atau
kurang jelas, koreksi menunggu pencocokan dengan sudut video pembanding.

Pengujian ulang pada satu konfigurasi yang sama memakai 6.600 potongan latih
setelah audit. Macro-F1 berubah dari 25,42% menjadi 25,07% pada validasi episode
dan dari 23,10% menjadi 23,37% pada validasi blok waktu. Koreksi meningkatkan
ketepatan dua label berdasarkan bukti video. Perubahan skor tersebut masih
beragam dan kandidat tetap berstatus eksperimen.

## Berkas hasil

- `evaluasi_optimasi_rf.json` memuat perbandingan dan rincian per kelas.
- `uji_kelas_langka.json` memuat hasil penambahan data kelas langka.
- `validasi_koreksi_video.json` memuat pengujian koreksi data latih.
- `bukti_video/` memuat cuplikan visual pendukung audit.
- `random_forest.joblib` dan `pilihan_kandidat.json` menyimpan kandidat eksperimen.
