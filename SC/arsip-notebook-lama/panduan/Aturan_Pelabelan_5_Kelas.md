# Aturan Pelabelan Lima Kelas — versi awal yang disepakati

Sasaran pengamatan selalu kambing pemakai collar yang identitasnya diketahui. Video menjadi acuan manusia; lonjakan IMU saja tidak menentukan label.

Makan dapat dilakukan dengan kepala menunduk maupun terangkat untuk mengambil daun. Label mengikuti aktivitas mengambil/mengonsumsi pakan yang terlihat, bukan arah kepala saja. Sertakan variasi posisi yang benar-benar terlihat saat meninjau data.

## Kelas

| Label CSV | Definisi visual |
|---|---|
| Makan/Merumput | Mengambil atau mengonsumsi pakan/rumput; rumination saat istirahat mengikuti Tidak Aktif. |
| Berjalan | Berpindah dengan langkah berjalan. Pisahkan dari berlari; sepakati derap/trotting pada review video, jangan menebak dari kecepatan sinyal saja. |
| Tidak Aktif | Berdiri diam atau berbaring/istirahat tanpa berpindah dan tanpa mengambil pakan. Mengunyah biak saat istirahat masuk di sini. |
| Berlari | Berpindah dengan pola langkah berlari yang terlihat jelas. Jangan memakai besar lonjakan IMU sebagai satu-satunya penentu. |
| Berkelahi | Terlibat interaksi agonistik/berkelahi dengan kambing lain, misalnya menanduk atau saling mendorong. Menggeleng, menggaruk, atau menabrak benda saja tidak otomatis Berkelahi. |

Aturan lama yang selalu membuang kejadian diseruduk diganti: jika interaksinya jelas memenuhi definisi Berkelahi, anotasi kejadian tersebut; jika tidak jelas, AMBIGU/DROP. Kambing menerima serudukan juga perlu dicatat dengan definisi partisipasi yang konsisten, bukan menebak niat hewan.

## Aturan per lima detik

start_time/end_time pada anotasi akhir harus mengikuti grid waktu video yang dibuat notebook, selalu selisih tepat 5 detik. Tidak boleh memindah batas supaya suatu kejadian terlihat lebih panjang.

Hitung total durasi tiap aktivitas di dalam segmen. Label adalah kelas dengan durasi terbesar. Contoh:

- Berjalan 3 detik + Berkelahi 2 detik -> Berjalan.
- Berlari 2 detik + Berjalan 1,5 detik + Makan 1,5 detik -> Berlari (terlama walaupun <50%).
- Berjalan 2,5 detik + Makan 2,5 detik -> AMBIGU/DROP.
- Aktivitas tidak terlihat jelas mendominasi -> AMBIGU/DROP.
- Bagian yang belum ditonton tidak dianggap Tidak Aktif dan tidak diberi label otomatis.

Aturan ini sengaja memilih durasi terlama; tidak memberi prioritas otomatis pada Berkelahi. Catat batasan ini saat melaporkan kemampuan sistem mendeteksi kejadian singkat.

## Episode dan review

episode_id adalah kelompok kejadian yang sama, misalnya F007 untuk rangkaian interaksi berkelahi. Satu kejadian yang melintasi beberapa baris lima detik tetap memakai kelompok yang sama. Perubahan label dominan di tengah kejadian tidak berarti kejadian fisiknya otomatis independen.

Saat memakai interval_aktivitas.csv, setiap interval harus tidak tumpang tindih, mempunyai episode_id dan reviewed. Interval boleh panjang; program yang menghitung label untuk window akhir. Interval tumpang tindih harus diselesaikan dengan definisi satu aktivitas acuan per waktu. Gunakan AMBIGU/DROP untuk bagian yang benar-benar tidak dapat ditentukan.

Saat beberapa episode berkontribusi ke satu window, episode_refs menyimpan seluruh referensinya. Pemisahan validasi mempurge overlap referensi tersebut. Jangan mengganti episode_id menjadi nomor baris hanya untuk memperbanyak kelompok validasi.

## Sinkronisasi dan satuan

Pada gabungan, sensor_timestamp_ms memakai timestamp CSV gabungan dan video_time_s memakai waktu video acuan gabungan. block_id memilih pemetaan internal. Desimal memakai titik. Notes tetap boleh kosong. Dua atau lebih anchor menentukan pemetaan; check terpisah memeriksa kecocokan. Untuk rekaman panjang sediakan pemeriksaan di beberapa bagian waktu, terutama jika ada indikasi drift. Review ketelitian tetap berasal dari pemeriksaan nyata.

Sinyal akselerometer memakai g, giroskop deg/s. Giroskop mengukur laju sudut, bukan langsung sudut kemiringan. Posisi/orientasi collar dapat memengaruhi sumbu; tetap gunakan video untuk menetapkan aktivitas.


## Hubungan dengan pembagian data

Notebook 1 menyiapkan anotasi dan fitur satu identitas dataset gabungan. Satu window tidak boleh melewati batas alat dimatikan; ID episode kejadian berbeda tidak boleh dipakai ulang. Notebook 2 membagi kelompok kejadian hasil ekspor tersebut menjadi train/test internal. Episode yang terhubung lewat window campuran tetap satu kelompok. Jangan membagi satu kejadian menjadi banyak ID untuk memenuhi jumlah kelompok.
