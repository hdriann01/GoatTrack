# GoatTrack

Smart collar berbasis IoT dan machine learning untuk klasifikasi aktivitas kambing pada peternakan terbuka. GoatTrack dikembangkan oleh **Calon Rektor Team** untuk mata kuliah Proyek Teknologi Cerdas.

Collar merekam gerakan dan mengirim berkas CSV melalui Wi-Fi. FastAPI menjalankan klasifikasi, MariaDB menyimpan hasil, dan aplikasi Flutter menampilkan ringkasan aktivitas.

## Isi repositori

| Bagian | Isi |
| --- | --- |
| [SE](SE/) | Aplikasi Flutter, FastAPI, skema MariaDB, dan SRS |
| [SC](SC/) | Notebook persiapan data, pelatihan Random Forest, dan hasil evaluasi |
| [IoT](IoT/) | Firmware logger collar, contoh konfigurasi, dan bukti pengujian |

## Panduan menjalankan proyek

[Buku Panduan Proyek GoatTrack Expo](Dokumentasi/Panduan_Proyek_GoatTrack_Expo.pdf) mencakup SE, SC, dan IoT.

- **SE** · Ikuti [panduan Flutter](SE/GoatTrack/PANDUAN_MENJALANKAN.md), [panduan FastAPI](SE/GoatTrack_FastAPI/README.md), dan [panduan MariaDB](SE/database/README.md). Salin `.env.example` menjadi `.env` di folder backend dan isi konfigurasi lokal.
- **SC** · Buka [paket awal](SC/arsip-notebook-lama/) atau [paket setelah evaluasi](SC/pelatihan-dataset-setelah-evaluasi/). [Indeks SC](SC/) memuat sumber dataset dan petunjuk Git LFS.
- **IoT** · Ikuti [panduan firmware](IoT/README.md) untuk menyiapkan konfigurasi lokal dari `UploadConfig.example.h`.

[Rekaman mentah GT_00022](https://github.com/hdriann01/GoatTrack/releases/tag/sc-rekaman-gt00022) tersedia di GitHub Releases. Video Expo, APK, dan berkas runtime dikelola di arsip proyek.
