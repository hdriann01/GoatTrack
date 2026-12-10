#pragma once

// Isi salinan lokal ini sebelum upload ke ESP32-C3.
constexpr char GT_WIFI_SSID[] = "NAMA_WIFI";
constexpr char GT_WIFI_PASSWORD[] = "PASSWORD_WIFI";
constexpr char GT_API_HOST[] = "192.168.1.100";    // IPv4 asus-server di Wi-Fi/LAN, tanpa http://.
constexpr uint16_t GT_API_PORT = 8000;
constexpr char GT_DEVICE_TOKEN[] = "TOKEN_DARI_BACKEND"; // DEVICE_TOKEN milik collar GT-NODE-01.

// Mode uji ini langsung mengirim antrean lama dari microSD.
constexpr bool GT_UPLOAD_ONLY = false;