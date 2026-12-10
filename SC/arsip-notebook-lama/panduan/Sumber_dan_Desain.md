# Desain aktif - 12 November 2026

Satu identitas dataset LAPANGAN-GABUNGAN, target sekitar 20 jam dari pengambilan nyata. Batas alat dimatikan disimpan internal. Waktu relatif yang disambung tidak menyatakan rekaman tanpa jeda.

Notebook 1 memeriksa sumber dan META asli, melakukan pemetaan waktu per bagian internal, mempertahankan anotasi lama dan menyiapkan anotasi tambahan. Video dapat diperiksa pengguna di perangkat lain. Notes tidak membedakan pengambilan. Seluruh penanda memakai satu session_id.

Notebook 2 memakai ekspor yang sama untuk target 80/20 kelompok kejadian, validasi train 3 fold dan purge 5 detik. Scaler hanya fit pada train. Macro-F1 menjadi dasar utama pemilihan sebelum test. mAP adalah rata-rata Average Precision klasifikasi one-vs-rest, bukan metrik deteksi objek.

Lima kelas, window 5 detik, label durasi terlama, 125 sampel asli, 40 fitur, dan tanpa resampling tetap berlaku. Pengujian internal belum membuktikan generalisasi pada rekaman baru. Batasan label dan sinkronisasi tetap perlu dilaporkan.
