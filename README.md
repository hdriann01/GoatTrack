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
- **SC** · Ikuti [panduan notebook setelah evaluasi](SC/README_ID.md) untuk menyiapkan dataset dan berkas pembanding. Lihat [hasil evaluasi](SC/hasil/pelatihan/random_forest_zpjgw8vt/) dan [catatan versi model](SC/Versi_Evaluasi.md). Versi sebelumnya tersedia di [arsip notebook lama](SC/arsip-notebook-lama/).
- **IoT** · Ikuti [panduan firmware](IoT/README.md) untuk menyiapkan konfigurasi lokal dari `UploadConfig.example.h`.

Video, APK, dataset mentah, dan berkas runtime dikelola di arsip proyek.
