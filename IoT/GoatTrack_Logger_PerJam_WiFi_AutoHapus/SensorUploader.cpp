#include <Arduino.h>
#include <SD.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <cJSON.h>
#include <ctype.h>
#include <string.h>
#include <esp_random.h>
#include <esp_timer.h>
#include <esp_netif_sntp.h>
#include <errno.h>
#include <lwip/sockets.h>
#include <time.h>

#include "LoggerDiagnostics.h"
#include "SdAccess.h"
#include "SensorUploader.h"
#include "UploadConfig.h"

namespace {
constexpr size_t MAX_CSV_BYTES = 16UL * 1024UL * 1024UL;
constexpr size_t MAX_JSON_BYTES = 2048;
constexpr uint32_t WIFI_TIMEOUT_MS = 60000;
constexpr uint16_t HTTP_TIMEOUT_MS = 15000;
constexpr uint16_t CLEANUP_HTTP_TIMEOUT_MS = 2500;
constexpr uint32_t CLEANUP_MIN_REMAINING_MS = 10000;
constexpr uint32_t RESUME_MARGIN_MS = 1000;
constexpr size_t SD_READ_CHUNK = 1024;
constexpr uint32_t SNTP_TIMEOUT_MS = 12000;
constexpr uint64_t MAX_RECORDING_SPAN_MS = 46'000'000;
constexpr uint32_t CLOCK_DRIFT_ALLOWANCE_PPM = 300;
constexpr uint32_t CLOCK_SOURCE_ALLOWANCE_MS = 1000;

struct QueuedFile {
  String basePath;  // /GTLOG/<boot>/<sequence>, sebelum ekstensi.
  String bootId;
  String filename;
  uint32_t sequence = 0;
};

enum class Result { Stored, Held, Retry, Paused };
enum class FilePurpose { Upload, Cleanup };

struct UploadDiagnostic {
  const char *event = "wifi_not_started";
  int code = 0;
  int rssi = 0;
  size_t streamBytes = 0;
  size_t expectedBytes = 0;
};

struct UploadWindow {
  uint32_t deadline;
  bool (*cancelled)();

  uint32_t remaining() const {
    const int32_t left = static_cast<int32_t>(deadline - millis());
    return left > 0 ? static_cast<uint32_t>(left) : 0;
  }

  bool active() const { return remaining() != 0 && !cancelled(); }
};

bool configured() {
  IPAddress address;
  if (GT_WIFI_SSID[0] == '\0' || GT_API_PORT == 0 ||
      !address.fromString(GT_API_HOST) || address[0] == 0 || address[0] == 127 ||
      strlen(GT_DEVICE_TOKEN) != 43) return false;

  for (const char *ch = GT_DEVICE_TOKEN; *ch; ++ch) {
    if (!isalnum(static_cast<unsigned char>(*ch)) && *ch != '-' && *ch != '_') {
      return false;
    }
  }
  return true;
}

String sdEntryName(const char *path) {
  String name(path ? path : "");
  return name.substring(name.lastIndexOf('/') + 1);
}

bool isBootName(const String &name) {
  if (name.isEmpty() || name.length() > 64) return false;
  for (size_t i = 0; i < name.length(); ++i) {
    const unsigned char ch = name[i];
    if (!isalnum(ch) && ch != '-' && ch != '_') return false;
  }
  return true;
}

uint32_t sequenceOf(const String &name) {
  if (name.length() != 10 || !name.endsWith(".json")) return 0;
  uint32_t number = 0;
  for (size_t i = 0; i < 5; ++i) {
    const char ch = name[i];
    if (ch < '0' || ch > '9') return 0;
    number = number * 10 + ch - '0';
  }
  return number;
}

bool nextFile(const char *rootDir, QueuedFile &selected, const UploadWindow &window,
              const String &after = "", FilePurpose purpose = FilePurpose::Upload) {
  SdLock lock;
  File root = SD.open(rootDir, FILE_READ);
  if (!root || !root.isDirectory()) return false;

  bool isDirectory = false;
  for (String bootPath = root.getNextFileName(&isDirectory); !bootPath.isEmpty();
       bootPath = root.getNextFileName(&isDirectory)) {
    if (!window.active()) return false;
    const String boot = sdEntryName(bootPath.c_str());
    if (!isDirectory || !isBootName(boot)) continue;

    File directory = SD.open(bootPath, FILE_READ);
    if (!directory || !directory.isDirectory()) continue;
    // Inspect names only. An openNextFile() here would also open active .part files.
    bool entryIsDirectory = false;
    for (String entry = directory.getNextFileName(&entryIsDirectory); !entry.isEmpty();
         entry = directory.getNextFileName(&entryIsDirectory)) {
      if (!window.active()) return false;
      if (entryIsDirectory) continue;
      const String name = sdEntryName(entry.c_str());
      const uint32_t sequence = sequenceOf(name);
      if (!sequence) continue;
      const String base = bootPath + "/" + name.substring(0, 5);
      // Dahulukan unggahan lama, tetapi cek pembersihan terbaru dahulu.
      const bool newestFirst = purpose == FilePurpose::Cleanup;
      if (!after.isEmpty()) {
        const int order = base.compareTo(after);
        if (newestFirst ? order >= 0 : order <= 0) continue;
      }
      if (!selected.basePath.isEmpty()) {
        const int order = base.compareTo(selected.basePath);
        if (newestFirst ? order <= 0 : order >= 0) continue;
      }
      const bool sent = SD.exists(base + ".sent");
      const bool csvExists = SD.exists(base + ".csv");
      if (purpose == FilePurpose::Cleanup) {
        if (!sent) continue;
      } else {
        if (sent || !csvExists || SD.exists(base + ".hold")) continue;
      }
      selected = {base, boot, name.substring(0, 5) + ".csv", sequence};
    }
  }
  return !selected.basePath.isEmpty();
}

bool readMetadata(const String &path, String &value) {
  SdLock lock;
  File file = SD.open(path, FILE_READ);
  if (!file || file.isDirectory()) return false;
  const size_t bytes = file.size();
  if (bytes == 0 || bytes > MAX_JSON_BYTES) return false;

  char buffer[MAX_JSON_BYTES + 1];
  if (file.read(reinterpret_cast<uint8_t *>(buffer), bytes) != bytes) return false;
  buffer[bytes] = '\0';
  value = buffer;
  return value.length() == bytes;
}

bool validHash(const char *hash) {
  if (!hash || strlen(hash) != 64) return false;
  for (const char *ch = hash; *ch; ++ch) {
    if (!isxdigit(static_cast<unsigned char>(*ch))) return false;
  }
  return true;
}

bool matchesFile(const cJSON *root, const QueuedFile &file, const char *deviceId) {
  const cJSON *device = cJSON_GetObjectItemCaseSensitive(root, "device_id");
  const cJSON *boot = cJSON_GetObjectItemCaseSensitive(root, "boot_id");
  const cJSON *sequence = cJSON_GetObjectItemCaseSensitive(root, "file_sequence");
  return cJSON_IsString(device) && strcmp(device->valuestring, deviceId) == 0 &&
         cJSON_IsString(boot) && file.bootId == boot->valuestring &&
         cJSON_IsNumber(sequence) && sequence->valuedouble == file.sequence;
}

bool metadataHash(const String &raw, const QueuedFile &file, const char *deviceId, String &hash) {
  cJSON *root = cJSON_ParseWithOpts(raw.c_str(), nullptr, true);
  const cJSON *schema = cJSON_GetObjectItemCaseSensitive(root, "schema_version");
  const cJSON *value = cJSON_GetObjectItemCaseSensitive(root, "file_sha256");
  const bool valid = matchesFile(root, file, deviceId) && cJSON_IsString(schema) &&
                     strcmp(schema->valuestring, "goattrack.sensor-upload.v1") == 0 &&
                     cJSON_IsString(value) && validHash(value->valuestring);
  if (valid) hash = value->valuestring;
  cJSON_Delete(root);
  return valid && hash.length() == 64;
}

bool writeMarker(const String &path, const char *text, size_t length) {
  SdLock lock;
  if (SD.exists(path)) return false;
  const String part = path + ".part";
  File file = SD.open(part, FILE_WRITE);
  if (!file) return false;
  const size_t written = file.write(reinterpret_cast<const uint8_t *>(text), length);
  file.flush();
  file.close();
  if (written != length) return false;

  file = SD.open(part, FILE_READ);
  const bool complete = file && file.size() == length;
  file.close();
  return complete && SD.rename(part, path);
}

String clockPath(const String &bootDirectory) {
  return bootDirectory + "/clock.json";
}

bool fileExists(const String &path) {
  SdLock lock;
  return SD.exists(path);
}

bool syncBootTime(const String &path, const UploadWindow &window) {
  if (fileExists(path)) return true;
  if (!window.active()) return false;
  const esp_sntp_config_t config = ESP_NETIF_SNTP_DEFAULT_CONFIG_MULTIPLE(
      3, ESP_SNTP_SERVER_LIST("pool.ntp.org", "time.google.com", "time.cloudflare.com"));
  const uint64_t startedUs = esp_timer_get_time();
  if (esp_netif_sntp_init(&config) != ESP_OK) return false;

  const esp_err_t sync = esp_netif_sntp_sync_wait(
      pdMS_TO_TICKS(min(SNTP_TIMEOUT_MS, window.remaining())));
  const uint64_t beforeUs = esp_timer_get_time();
  timeval utc = {};
  const int clockStatus = gettimeofday(&utc, nullptr);
  const uint64_t afterUs = esp_timer_get_time();
  esp_netif_sntp_deinit();
  if (sync != ESP_OK || clockStatus != 0 || utc.tv_sec < 1735689600) return false;

  const uint64_t anchorMs = (beforeUs + (afterUs - beforeUs) / 2) / 1000;
  const uint64_t spanMs = max(anchorMs, MAX_RECORDING_SPAN_MS);
  const uint64_t driftMs = (spanMs * CLOCK_DRIFT_ALLOWANCE_PPM + 999999) / 1000000;
  // Include the entire observed sync wait, the time source allowance and a drift margin.
  const uint64_t uncertaintyMs = CLOCK_SOURCE_ALLOWANCE_MS + driftMs +
                                 (afterUs - startedUs + 999) / 1000;
  tm utcParts = {};
  if (!gmtime_r(&utc.tv_sec, &utcParts)) return false;
  char stamp[24];
  if (!strftime(stamp, sizeof(stamp), "%Y-%m-%dT%H:%M:%S", &utcParts)) return false;
  char json[240];
  const int length = snprintf(json, sizeof(json),
      "{\"anchor_timestamp_ms\":%llu,\"anchor_utc\":\"%s.%03ldZ\","
      "\"source\":\"sntp\",\"uncertainty_ms\":%llu}",
      static_cast<unsigned long long>(anchorMs), stamp,
      static_cast<long>(utc.tv_usec / 1000),
      static_cast<unsigned long long>(uncertaintyMs));
  if (length <= 0 || length >= static_cast<int>(sizeof(json)) ||
      !writeMarker(path, json, static_cast<size_t>(length))) return false;

  if (Serial) Serial.printf("[WAKTU] %s.%03ldZ | ms=%llu | margin=%llu ms\n",
                            stamp, static_cast<long>(utc.tv_usec / 1000),
                            static_cast<unsigned long long>(anchorMs),
                            static_cast<unsigned long long>(uncertaintyMs));
  return true;
}

// Use the immutable anchor for this file's boot, including retries after reboot.
bool addBootTimeReference(String &raw, const QueuedFile &file, const char *activeBoot) {
  const String path = clockPath(file.basePath.substring(0, file.basePath.lastIndexOf('/')));
  if (!fileExists(path)) return file.bootId != activeBoot;

  String reference;
  if (!readMetadata(path, reference)) return false;
  cJSON *metadata = cJSON_ParseWithOpts(raw.c_str(), nullptr, true);
  if (!metadata) return false;
  const cJSON *original = cJSON_GetObjectItemCaseSensitive(metadata, "time_reference");
  if (!cJSON_IsNull(original)) {
    const bool hasReference = original != nullptr;
    cJSON_Delete(metadata);
    return hasReference;
  }
  cJSON *anchor = cJSON_ParseWithOpts(reference.c_str(), nullptr, true);
  char *updated = nullptr;
  if (cJSON_IsObject(anchor) &&
      cJSON_ReplaceItemInObjectCaseSensitive(metadata, "time_reference", anchor)) {
    anchor = nullptr;
    updated = cJSON_PrintUnformatted(metadata);
  }
  if (updated) raw = updated;
  const bool ok = updated && raw.length() == strlen(updated);
  cJSON_free(updated);
  cJSON_Delete(anchor);
  cJSON_Delete(metadata);
  return ok;
}

Result hold(const QueuedFile &file, const char *reason) {
  if (Serial) Serial.printf("[KIRIM] %s ditahan: %s\n", file.filename.c_str(), reason);
  return writeMarker(file.basePath + ".hold", reason, strlen(reason))
           ? Result::Held : Result::Retry;
}

// HTTPClient membaca multipart seperti stream biasa. Isi CSV dibaca sesuai
// ukuran buffer yang diminta HTTPClient, tanpa menampung satu CSV di RAM.
class MultipartBody : public Stream {
 public:
  MultipartBody(File &file, size_t csvSize, const String &head, const String &tail,
                const UploadWindow &window)
    : file_(file), head_(head), tail_(tail), dataEnd_(head.length() + csvSize),
      length_(dataEnd_ + tail.length()), window_(window) {}

  size_t size() const { return length_; }
  size_t consumed() const { return position_; }
  bool readFailed() const { return failed_; }
  uint32_t longestReadMs() const { return longestReadMs_; }

  int available() override {
    if (failed_ || position_ >= length_ || !window_.active()) return -1;
    return static_cast<int>(length_ - position_);
  }

  int peek() override {
    if (available() < 0) return -1;
    if (position_ < head_.length()) return static_cast<uint8_t>(head_[position_]);
    if (position_ < dataEnd_) {
      SdLock lock;
      return file_.peek();
    }
    return static_cast<uint8_t>(tail_[position_ - dataEnd_]);
  }

  int read() override {
    char byte;
    return readBytes(&byte, 1) == 1 ? static_cast<uint8_t>(byte) : -1;
  }

  size_t readBytes(char *buffer, size_t limit) override {
    size_t copied = 0;
    while (copied < limit && available() > 0) {
      const size_t need = limit - copied;
      size_t count;
      if (position_ < head_.length()) {
        count = min(need, head_.length() - position_);
        memcpy(buffer + copied, head_.c_str() + position_, count);
      } else if (position_ < dataEnd_) {
        count = min(SD_READ_CHUNK, min(need, dataEnd_ - position_));
        size_t read;
        {
          SdLock lock;
          const uint32_t readStarted = millis();
          read = file_.read(reinterpret_cast<uint8_t *>(buffer + copied), count);
          longestReadMs_ = max(longestReadMs_, millis() - readStarted);
        }
        if (read != count) {
          failed_ = true;
          break;
        }
      } else {
        count = min(need, length_ - position_);
        memcpy(buffer + copied, tail_.c_str() + (position_ - dataEnd_), count);
      }
      position_ += count;
      copied += count;
    }
    return copied;
  }

  size_t write(uint8_t) override { return 0; }

 private:
  File &file_;
  const String &head_;
  const String &tail_;
  const size_t dataEnd_;
  const size_t length_;
  const UploadWindow &window_;
  size_t position_ = 0;
  bool failed_ = false;
  uint32_t longestReadMs_ = 0;
};

// NetworkClient dapat mengulang socket write selama masih ada kemajuan.
// Batasi tiap operasi dengan tenggat yang sama untuk semua CSV pada satu jeda.
class WindowClient : public WiFiClient {
 public:
  explicit WindowClient(const UploadWindow &window) : window_(window) {}

  size_t socketBytes() const { return socketBytes_; }
  uint32_t longestWriteIdleMs() const { return longestWriteIdleMs_; }
  int lastSocketError() const { return lastSocketError_; }

  int available() override { return window_.active() ? WiFiClient::available() : 0; }
  uint8_t connected() override { return window_.active() && WiFiClient::connected(); }
  int read() override {
    if (window_.active()) return WiFiClient::read();
    Stream::setTimeout(0);
    return -1;
  }
  int read(uint8_t *buffer, size_t length) override {
    return window_.active() ? WiFiClient::read(buffer, length) : -1;
  }

  size_t write(uint8_t byte) override { return write(&byte, 1); }
  size_t write(const uint8_t *buffer, size_t length) override {
    size_t written = 0;
    uint32_t lastWrite = millis();
    while (written < length && window_.active() && fd() >= 0 &&
           millis() - lastWrite < HTTP_TIMEOUT_MS) {
      const int sent = send(fd(), buffer + written, length - written, MSG_DONTWAIT);
      if (sent > 0) {
        longestWriteIdleMs_ = max(longestWriteIdleMs_, millis() - lastWrite);
        written += sent;
        lastWrite = millis();
      } else {
        if (sent < 0) {
          lastSocketError_ = errno;
          if (errno != EAGAIN && errno != EWOULDBLOCK && errno != ENOMEM) break;
        }
        delay(10);
      }
    }
    longestWriteIdleMs_ = max(longestWriteIdleMs_, millis() - lastWrite);
    socketBytes_ += written;
    return written;
  }

 private:
  const UploadWindow &window_;
  size_t socketBytes_ = 0;
  uint32_t longestWriteIdleMs_ = 0;
  int lastSocketError_ = 0;
};

class ReceiptBuffer : public Stream {
 public:
  char data[MAX_JSON_BYTES + 1] = {};
  size_t used = 0;

  int available() override { return 0; }
  int peek() override { return -1; }
  int read() override { return -1; }
  size_t write(uint8_t byte) override { return write(&byte, 1); }

  size_t write(const uint8_t *bytes, size_t count) override {
    if (count > MAX_JSON_BYTES - used) return 0;
    memcpy(data + used, bytes, count);
    used += count;
    data[used] = '\0';
    return count;
  }
};

bool validReceipt(const ReceiptBuffer &receipt, int httpCode, const QueuedFile &file,
                  const char *deviceId, const String &sha, String &statusUrl) {
  if (!receipt.used || strlen(receipt.data) != receipt.used) return false;
  cJSON *root = cJSON_ParseWithOpts(receipt.data, nullptr, true);
  const cJSON *hash = cJSON_GetObjectItemCaseSensitive(root, "file_sha256");
  const cJSON *stored = cJSON_GetObjectItemCaseSensitive(root, "stored");
  const cJSON *duplicate = cJSON_GetObjectItemCaseSensitive(root, "duplicate");
  const cJSON *id = cJSON_GetObjectItemCaseSensitive(root, "sensor_file_id");
  const cJSON *url = cJSON_GetObjectItemCaseSensitive(root, "status_url");
  const bool valid = matchesFile(root, file, deviceId) &&
                     cJSON_IsString(hash) && sha.equalsIgnoreCase(hash->valuestring) &&
                     cJSON_IsTrue(stored) && cJSON_IsBool(duplicate) &&
                     cJSON_IsTrue(duplicate) == (httpCode == 200) &&
                     cJSON_IsNumber(id) && id->valuedouble >= 1 &&
                     cJSON_IsString(url) && url->valuestring[0] == '/';
  if (valid) statusUrl = url->valuestring;
  cJSON_Delete(root);
  return valid && !statusUrl.isEmpty();
}

bool cleanupStatusPath(const QueuedFile &file, const char *deviceId, const String &sha,
                       String &path) {
  String marker;
  if (!readMetadata(file.basePath + ".sent", marker)) return false;
  cJSON *root = cJSON_ParseWithOpts(marker.c_str(), nullptr, true);
  const cJSON *hash = cJSON_GetObjectItemCaseSensitive(root, "file_sha256");
  const cJSON *stored = cJSON_GetObjectItemCaseSensitive(root, "stored");
  const cJSON *url = cJSON_GetObjectItemCaseSensitive(root, "status_url");
  const bool matches = matchesFile(root, file, deviceId) && cJSON_IsTrue(stored) &&
                       cJSON_IsString(hash) && sha.equalsIgnoreCase(hash->valuestring) &&
                       cJSON_IsString(url);
  if (matches) path = url->valuestring;
  cJSON_Delete(root);
  constexpr char prefix[] = "/api/v1/sensor-files/";
  const String id = path.substring(sizeof(prefix) - 1);
  if (!matches || !path.startsWith(prefix) || id.isEmpty() || id.length() > 20 ||
      id[0] == '0') return false;
  for (size_t i = 0; i < id.length(); ++i) {
    if (id[i] < '0' || id[i] > '9') return false;
  }
  return true;
}

bool backendProcessed(const QueuedFile &file, const char *deviceId, const String &sha,
                      const String &path, const UploadWindow &window) {
  if (!window.active() || window.remaining() < CLEANUP_MIN_REMAINING_MS) return false;
  WindowClient connection(window);
  HTTPClient http;
  const String url = String("http://") + GT_API_HOST + ":" + GT_API_PORT + path;
  if (!http.begin(connection, url)) return false;
  http.setReuse(false);
  http.setConnectTimeout(CLEANUP_HTTP_TIMEOUT_MS);
  http.setTimeout(CLEANUP_HTTP_TIMEOUT_MS);
  http.addHeader("X-Device-ID", deviceId);
  http.addHeader("X-Device-Token", GT_DEVICE_TOKEN);
  ReceiptBuffer response;
  const int code = http.GET();
  const int length = http.getSize();
  const int bytes = code == 200 && length > 0 && length <= static_cast<int>(MAX_JSON_BYTES)
      ? http.writeToStream(&response) : -1;
  http.end();
  if (bytes <= 0 || bytes != length || static_cast<size_t>(bytes) != response.used ||
      strlen(response.data) != response.used || !window.active()) return false;

  cJSON *root = cJSON_ParseWithOpts(response.data, nullptr, true);
  const cJSON *status = cJSON_GetObjectItemCaseSensitive(root, "processing_status");
  const cJSON *hash = cJSON_GetObjectItemCaseSensitive(root, "file_sha256");
  const cJSON *accepted = cJSON_GetObjectItemCaseSensitive(root, "accepted_windows");
  const bool processed = matchesFile(root, file, deviceId) && cJSON_IsString(status) &&
      strcmp(status->valuestring, "Processed") == 0 && cJSON_IsString(hash) &&
      sha.equalsIgnoreCase(hash->valuestring) && cJSON_IsNumber(accepted) &&
      accepted->valuedouble >= 1;
  cJSON_Delete(root);
  return processed;
}

void cleanupFile(const QueuedFile &file, const char *deviceId, const UploadWindow &window) {
  const String csvPath = file.basePath + ".csv";
  const String metadataPath = file.basePath + ".json";
  String raw;
  String sha;
  String path;
  if (!readMetadata(metadataPath, raw) || !metadataHash(raw, file, deviceId, sha) ||
      !cleanupStatusPath(file, deviceId, sha, path) ||
      !backendProcessed(file, deviceId, sha, path, window)) return;

  // Hapus CSV lebih dahulu. Metadata tetap bisa dipakai untuk mencoba ulang
  // bila daya terputus setelah CSV hilang dan sebelum JSON sempat dihapus.
  SdLock lock;
  if ((SD.exists(csvPath) && !SD.remove(csvPath)) || !SD.remove(metadataPath)) {
    if (Serial) Serial.printf("[BERSIH] %s/%s belum bersih.\n", file.bootId.c_str(),
                              file.filename.c_str());
    return;
  }
  if (Serial) Serial.printf("[BERSIH] %s/%s dan JSON dihapus setelah Processed.\n",
                           file.bootId.c_str(), file.filename.c_str());
}

bool connectWiFi(UploadDiagnostic &diagnostic, const UploadWindow &window) {
  const UploadWindow connectionWindow{
      millis() + min(WIFI_TIMEOUT_MS, window.remaining()), window.cancelled};
  WiFi.persistent(false);
  if (!WiFi.mode(WIFI_STA)) {
    if (Serial) Serial.println("[WIFI] Mode station gagal dimulai.");
    return false;
  }

  if (!connectionWindow.active()) return false;
  if (Serial) Serial.printf("[WIFI] Mencari dan menyambungkan ke %s.\n", GT_WIFI_SSID);
  const bool txSet = WiFi.setTxPower(WIFI_POWER_8_5dBm);
  if (Serial) Serial.printf("[WIFI] Daya pancar 8,5 dBm: %s\n", txSet ? "aktif" : "gagal disetel");
  WiFi.setAutoReconnect(false);
  WiFi.begin(GT_WIFI_SSID, GT_WIFI_PASSWORD);

  while (WiFi.status() != WL_CONNECTED && connectionWindow.active()) delay(100);

  const wl_status_t status = WiFi.status();
  diagnostic.event = "wifi_not_connected";
  diagnostic.code = static_cast<int>(status);
  if (status == WL_CONNECTED) diagnostic.rssi = WiFi.RSSI();
  if (Serial && status == WL_CONNECTED) {
    Serial.printf("[WIFI OK] IP=%s | target API=%s:%u\n",
                  WiFi.localIP().toString().c_str(), GT_API_HOST,
                  static_cast<unsigned>(GT_API_PORT));
  } else if (Serial) {
    Serial.printf("[WIFI GAGAL] 60 detik | status=%d\n", static_cast<int>(status));
  }
  return status == WL_CONNECTED;
}

Result sendFile(const QueuedFile &file, const char *deviceId, const char *activeBoot,
                UploadDiagnostic &diagnostic, const UploadWindow &window) {
  String raw;
  String sha;
  diagnostic.code = 0;
  diagnostic.event = "metadata_invalid";
  if (!readMetadata(file.basePath + ".json", raw) || !metadataHash(raw, file, deviceId, sha)) {
    return hold(file, "metadata lokal tidak valid atau identitas berbeda");
  }
  if (!addBootTimeReference(raw, file, activeBoot)) {
    diagnostic.event = "boot_time_unavailable";
    if (Serial) Serial.println("[WAKTU] Berkas menunggu acuan boot.");
    return Result::Retry;
  }

  File csv;
  size_t csvSize = 0;
  {
    SdLock lock;
    csv = SD.open(file.basePath + ".csv", FILE_READ);
    if (csv && !csv.isDirectory()) csvSize = csv.size();
    if (csvSize == 0 || csvSize > MAX_CSV_BYTES) csv.close();
  }
  if (csvSize == 0 || csvSize > MAX_CSV_BYTES) {
    diagnostic.event = "csv_unreadable";
    return hold(file, "ukuran atau file CSV lokal tidak valid");
  }

  // Batas multipart dibuat dari karakter yang tidak ada pada CSV sensor.
  char token[24];
  snprintf(token, sizeof(token), "GT17-%08lx-%08lx",
           static_cast<unsigned long>(esp_random()), static_cast<unsigned long>(esp_random()));
  const String boundary(token);
  const String head = "--" + boundary +
      "\r\nContent-Disposition: form-data; name=\"metadata\"\r\n\r\n" + raw +
      "\r\n--" + boundary + "\r\nContent-Disposition: form-data; name=\"file\"; filename=\"" +
      file.filename + "\"\r\nContent-Type: text/csv\r\n\r\n";
  const String tail = "\r\n--" + boundary + "--\r\n";

  WindowClient connection(window);
  HTTPClient http;
  const String url = String("http://") + GT_API_HOST + ":" + GT_API_PORT + "/api/v1/sensor-files";
  if (!http.begin(connection, url)) {
    diagnostic.event = "http_begin_failed";
    SdLock lock;
    csv.close();
    return Result::Retry;
  }
  http.setReuse(false);
  if (!window.active()) return Result::Retry;
  http.setConnectTimeout(min<uint32_t>(5000, window.remaining()));
  http.setTimeout(HTTP_TIMEOUT_MS);
  http.addHeader("Content-Type", "multipart/form-data; boundary=" + boundary);
  http.addHeader("X-Device-ID", deviceId);
  http.addHeader("X-Device-Token", GT_DEVICE_TOKEN);

  MultipartBody body(csv, csvSize, head, tail, window);
  const int code = http.sendRequest("POST", &body, body.size());
  diagnostic.event = body.readFailed() ? "upload_sd_read_short" : "http_result";
  diagnostic.code = code;
  diagnostic.streamBytes = body.consumed();
  diagnostic.expectedBytes = body.size();
  if (code < 0 || code == 408) {
    recordDiagnostic("net_tx", activeBoot,
                     "file_boot=%s seq=%lu http=%d socket_bytes=%lu socket_errno=%d"
                     " socket_idle_ms=%lu sd_read_max_ms=%lu",
                     file.bootId.c_str(), static_cast<unsigned long>(file.sequence), code,
                     static_cast<unsigned long>(connection.socketBytes()), connection.lastSocketError(),
                     static_cast<unsigned long>(connection.longestWriteIdleMs()),
                     static_cast<unsigned long>(body.longestReadMs()));
  }
  {
    SdLock lock;
    csv.close();
  }
  if (Serial) {
    Serial.printf("[KIRIM] %s/%s: HTTP %d\n", file.bootId.c_str(), file.filename.c_str(), code);
  }

  if (code == 200 || code == 202) {
    ReceiptBuffer receipt;
    const int bytes = http.writeToStream(&receipt);
    http.end();
    String statusUrl;
    if (bytes <= 0 || static_cast<size_t>(bytes) != receipt.used ||
        !validReceipt(receipt, code, file, deviceId, sha, statusUrl)) {
      diagnostic.event = "receipt_invalid";
      if (Serial) Serial.println("[KIRIM] Konfirmasi server belum valid.");
      return Result::Retry;
    }
    if (!writeMarker(file.basePath + ".sent", receipt.data, receipt.used)) {
      diagnostic.event = "sent_marker_write_failed";
      return Result::Retry;
    }
    diagnostic.event = "upload_stored";
    if (Serial) Serial.printf("[KIRIM] Tersimpan: %s\n", statusUrl.c_str());
    return Result::Stored;
  }

  http.end();
  if (code == 409 || code == 413 || code == 422) {
    char reason[32];
    snprintf(reason, sizeof(reason), "Ditolak server: HTTP %d", code);
    return hold(file, reason);
  }
  if (code >= 400 && code < 500 && code != 408 && code != 429) return Result::Paused;
  return Result::Retry;
}
}  // namespace

void printSensorInventory(const char *rootDir) {
  SdLock lock;
  File root = SD.open(rootDir, FILE_READ);
  if (!root || !root.isDirectory()) {
    Serial.println("[SD LIST] Folder rekaman tidak dapat dibaca.");
    return;
  }
  bool isDirectory = false;
  for (String bootPath = root.getNextFileName(&isDirectory); !bootPath.isEmpty();
       bootPath = root.getNextFileName(&isDirectory)) {
    const String boot = sdEntryName(bootPath.c_str());
    if (!isDirectory || !isBootName(boot)) continue;
    File directory = SD.open(bootPath, FILE_READ);
    if (!directory || !directory.isDirectory()) continue;

    unsigned sent = 0, queued = 0, held = 0, partial = 0, orphan = 0;
    bool entryIsDirectory = false;
    for (String entry = directory.getNextFileName(&entryIsDirectory); !entry.isEmpty();
         entry = directory.getNextFileName(&entryIsDirectory)) {
      if (entryIsDirectory) continue;
      const String name = sdEntryName(entry.c_str());
      if (name.endsWith(".csv.part") || name.endsWith(".json.part")) {
        ++partial;
      } else if (name.endsWith(".csv")) {
        const String base = bootPath + "/" + name.substring(0, name.length() - 4);
        if (!SD.exists(base + ".json")) ++orphan;
        else if (SD.exists(base + ".sent")) ++sent;
        else if (SD.exists(base + ".hold")) ++held;
        else ++queued;
      }
    }
    if (sent || queued || held || partial || orphan) {
      Serial.printf("[SD LIST] %s sent=%u queued=%u held=%u partial=%u orphan=%u\n",
                    boot.c_str(), sent, queued, held, partial, orphan);
    }
  }
  Serial.println("[SD LIST] Selesai.");
}

void runUploadWindow(const char *rootDir, const char *deviceId, const char *activeBoot,
                     uint32_t deadline, bool (*cancelled)()) {
  if (!configured()) {
    recordDiagnostic("net_fault", activeBoot, "event=upload_configuration_invalid");
    if (Serial) Serial.println("[KIRIM] Isi SSID, IPv4 backend, dan token pada UploadConfig.h.");
    return;
  }

  // Sisakan waktu untuk mematikan radio dan memulai segmen berikutnya.
  const UploadWindow window{deadline - RESUME_MARGIN_MS, cancelled};
  QueuedFile file;
  if (!window.active()) return;
  if (!nextFile(rootDir, file, window)) {
    QueuedFile cleanup;
    if (!nextFile(rootDir, cleanup, window, "", FilePurpose::Cleanup)) return;
  }

  UploadDiagnostic diagnostic;
  if (connectWiFi(diagnostic, window)) {
    if (activeBoot[0]) {
      const bool synced = syncBootTime(clockPath(String(rootDir) + "/" + activeBoot), window);
      if (synced) {
        markDiagnosticClockSynced();
      } else if (Serial) {
        Serial.println("[WAKTU] SNTP belum tersedia.");
      }
      recordDiagnostic("net_clock", activeBoot, "sntp_ready=%d rssi=%d",
                       synced, diagnostic.rssi);
    }

    const int rssi = diagnostic.rssi;
    String lastAttempted;
    while (!file.basePath.isEmpty() && window.active() && WiFi.status() == WL_CONNECTED) {
      if (Serial) {
        Serial.printf("[KIRIM MULAI] ms=%lu | %s/%s\n",
                      static_cast<unsigned long>(millis()),
                      file.bootId.c_str(), file.filename.c_str());
      }
      diagnostic = {};
      const Result result = sendFile(file, deviceId, activeBoot, diagnostic, window);
      recordDiagnostic(result == Result::Stored ? "net_ok" : "net_fault", activeBoot,
                       "event=%s file_boot=%s seq=%lu code=%d rssi=%d stream_read=%lu/%lu",
                       diagnostic.event, file.bootId.c_str(),
                       static_cast<unsigned long>(file.sequence), diagnostic.code, rssi,
                       static_cast<unsigned long>(diagnostic.streamBytes),
                       static_cast<unsigned long>(diagnostic.expectedBytes));
      // Berkas yang gagal tetap di antrean. Beri berkas berikutnya kesempatan
      // dalam jeda ini, dan coba lagi berkas gagal pada jeda berikutnya.
      if (result == Result::Paused) break;

      lastAttempted = file.basePath;
      file = {};
      if (!nextFile(rootDir, file, window, lastAttempted)) break;
    }
    String lastCleanup;
    while (window.remaining() >= CLEANUP_MIN_REMAINING_MS && window.active() &&
           WiFi.status() == WL_CONNECTED) {
      QueuedFile cleanup;
      if (!nextFile(rootDir, cleanup, window, lastCleanup, FilePurpose::Cleanup)) break;
      lastCleanup = cleanup.basePath;
      cleanupFile(cleanup, deviceId, window);
    }
  } else {
    recordDiagnostic("net_fault", activeBoot, "event=%s code=%d rssi=%d",
                     diagnostic.event, diagnostic.code, diagnostic.rssi);
  }
  WiFi.setAutoReconnect(false);
  WiFi.disconnect(false, false);
  WiFi.mode(WIFI_OFF);
}
