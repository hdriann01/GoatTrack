/*
  GoatTrack Logger per Jam WiFi v4 — ESP32-C3 + MPU6050_light + SPI microSD.
  CSV dan metadata siap dibaca setelah pasangan .csv dan .json tersedia.
*/
#include <Arduino.h>
#include <atomic>
#include <freertos/queue.h>
#include <freertos/task.h>
#include <Wire.h>
#include <MPU6050_light.h>
#include <FS.h>
#include <SD.h>
#include <SPI.h>
#include <Preferences.h>
#include <esp_system.h>
#include <esp_timer.h>
#include <esp_random.h>
#include <mbedtls/sha256.h>
#include <math.h>
#include <errno.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#include "LoggerDiagnostics.h"
#include "SdAccess.h"
#include "SensorUploader.h"
#include "UploadConfig.h"

constexpr char DEVICE_ID[] = "GT-NODE-01";
constexpr bool UPLOAD_ENABLED = true;  // Gunakan false untuk uji pembanding.
constexpr size_t SAMPLE_QUEUE_LENGTH = 200;
// C3 memakai satu inti. Pembacaan singkat sensor diberi prioritas di atas task Wi-Fi.
constexpr UBaseType_t CAPTURE_TASK_PRIORITY = configMAX_PRIORITIES - 1;
#ifndef GOATTRACK_SEGMENT_SECONDS
#define GOATTRACK_SEGMENT_SECONDS 3600UL
#endif
constexpr uint64_t SEGMENT_US = GOATTRACK_SEGMENT_SECONDS * 1000000ULL;
static_assert(GOATTRACK_SEGMENT_SECONDS > 0, "Durasi segmen harus positif");
#ifndef GOATTRACK_RECORDING_SECONDS
// Nol mengulang segmen sampai perekaman dihentikan atau daya terputus.
#define GOATTRACK_RECORDING_SECONDS 0UL
#endif
constexpr bool ENDURANCE_TEST = GOATTRACK_RECORDING_SECONDS == 0;
constexpr const char *FIRMWARE_VERSION = ENDURANCE_TEST
    ? "GoatTrack_Logger_BatteryEndurance_v2"
    : "GoatTrack_Logger_PerJamWiFi_v5_diag";
constexpr uint64_t RECORDING_US = GOATTRACK_RECORDING_SECONDS * 1000000ULL;
constexpr uint32_t SAMPLE_INTERVAL_US = 40000UL;
constexpr uint32_t START_DELAY_MS = 30000UL;
constexpr uint32_t FLUSH_INTERVAL_MS = 1000UL;
constexpr uint32_t CHECKPOINT_INTERVAL_MS = 120000UL;
constexpr uint32_t ENDURANCE_CHECKPOINT_INTERVAL_MS = 30000UL;
constexpr size_t MAX_CSV_BYTES = 16UL * 1024UL * 1024UL;

constexpr int SDA_PIN = 8;
constexpr int SCL_PIN = 9;
constexpr int SD_SCK_PIN = 4;
constexpr int SD_MISO_PIN = 5;
constexpr int SD_MOSI_PIN = 6;
constexpr int SD_CS_PIN = 7;
constexpr uint32_t SD_SPI_HZ = 1000000UL;
constexpr char SD_MOUNT_POINT[] = "/sd";
constexpr char ROOT_DIR[] = "/GTLOG";
constexpr char CSV_HEADER[] = "sample_index,timestamp_ms,ax,ay,az,gx,gy,gz\n";

MPU6050 mpu(Wire);
FILE *csvFile = nullptr;
float sensorOffsets[6] = {};
mbedtls_sha256_context csvHash;

char bootId[65] = "";
char bootDir[80] = "";
char csvPath[96] = "", jsonPath[96] = "";
char csvPart[104] = "", jsonPart[104] = "";
char writeBuffer[8192];

enum class SampleEvent : uint8_t { Data, Stopped, Finished, SensorError };

struct Sample {
  uint64_t timestampUs = 0;
  uint32_t index = 0;          // Nomor slot 40 ms. Lompatan menandakan kehilangan.
  float axes[6] = {};
  SampleEvent event = SampleEvent::Data;
  uint32_t missedSlots = 0;    // Total slot terlewat, dikirim bersama kejadian akhir.
  uint32_t queueDrops = 0;
  int sensorStatus = 0;
};

bool finishRecording(const char *reason, const Sample &event);
bool appendSample(const Sample &sample);
int readSensor(Sample &sample);
void completeSegment(const Sample &event);

SemaphoreHandle_t sdMutex = nullptr;
QueueHandle_t sampleQueue = nullptr;
std::atomic<bool> stopRequested{false};

size_t bufferUsed = 0;
size_t bytesWritten = 0;
uint32_t fileSequence = 0, fileSamples = 0;
uint32_t firstFileIndex = 0, lastFileIndex = 0;
uint32_t lastFlushedIndex = 0;
uint64_t firstFileMs = 0, lastFileMs = 0;
uint64_t recordingStartUs = 0;
uint64_t captureDurationUs = 0, completedCaptureUs = 0;
uint64_t uploadPauseStartMs = 0;
uint64_t lastFlushMs = 0;
uint64_t lastCheckpointMs = 0;
uint64_t enduranceStartMs = 0;
uint64_t lastEnduranceCheckpointMs = 0;
bool recording = false;
bool manualUploadRequested = false;
const char *captureError = nullptr;
long errorExpected = 0, errorObserved = 0;

uint64_t uptimeUs() {
  return static_cast<uint64_t>(esp_timer_get_time());
}

void debugPrintf(const char *format, ...) {
  if (!Serial) return;
  char message[240];
  va_list args;
  va_start(args, format);
  const int length = vsnprintf(message, sizeof(message), format, args);
  va_end(args);
  if (length <= 0 || length >= static_cast<int>(sizeof(message))) return;
  const uint64_t start = uptimeUs();
  while (Serial && Serial.availableForWrite() < length) {
    if (recording || uptimeUs() - start > 150000ULL) return;
    delay(1);
  }
  if (Serial) Serial.write(reinterpret_cast<const uint8_t *>(message), length);
}

bool captureFailure(const char *reason, long expected = 0, long observed = 0);
bool captureFailure(const char *reason, long expected, long observed) {
  captureError = reason;
  errorExpected = expected;
  errorObserved = observed;
  return false;
}

void captureCheckpoint(const char *event, uint32_t missingSlots, long queueDrops) {
  recordDiagnostic("capture", bootId,
                   "event=%s file=%lu buffered_sample=%lu flushed_sample=%lu sample_ms=%llu"
                   " file_bytes=%lu missing_slots=%lu queue_drops=%ld",
                   event, static_cast<unsigned long>(fileSequence),
                   static_cast<unsigned long>(lastFileIndex),
                   static_cast<unsigned long>(lastFlushedIndex),
                   static_cast<unsigned long long>(lastFileMs),
                   static_cast<unsigned long>(bytesWritten),
                   static_cast<unsigned long>(missingSlots), queueDrops);
  lastCheckpointMs = uptimeUs() / 1000ULL;
}

void enduranceCheckpoint(const char *phase, bool force = false) {
  if (!ENDURANCE_TEST || enduranceStartMs == 0) return;
  const uint64_t nowMs = uptimeUs() / 1000ULL;
  if (!force && nowMs - lastEnduranceCheckpointMs < ENDURANCE_CHECKPOINT_INTERVAL_MS) return;
  recordDiagnostic("endurance", bootId,
                   "phase=%s start_ms=%llu elapsed_ms=%llu complete_s=%llu"
                   " file=%lu flushed_sample=%lu last_sample_ms=%llu",
                   phase, static_cast<unsigned long long>(enduranceStartMs),
                   static_cast<unsigned long long>(nowMs - enduranceStartMs),
                   static_cast<unsigned long long>(completedCaptureUs / 1000000ULL),
                   static_cast<unsigned long>(fileSequence),
                   static_cast<unsigned long>(lastFlushedIndex),
                   static_cast<unsigned long long>(lastFileMs));
  lastEnduranceCheckpointMs = nowMs;
}

void logCaptureFault(const char *reason) {
  recordDiagnostic(recordingStartUs ? "fault" : "startup_fault", bootId,
                   "event=%s file=%lu buffered_sample=%lu flushed_sample=%lu sample_ms=%llu"
                   " expected=%ld observed=%ld",
                   reason, static_cast<unsigned long>(fileSequence),
                   static_cast<unsigned long>(lastFileIndex),
                   static_cast<unsigned long>(lastFlushedIndex),
                   static_cast<unsigned long long>(lastFileMs),
                   errorExpected, errorObserved);
}

bool createBootDirectory() {
  if (!SD.exists(ROOT_DIR) && !SD.mkdir(ROOT_DIR)) return false;

  Preferences prefs;
  if (!prefs.begin("gtlog16", false)) return false;
  const uint64_t previous = prefs.getULong64("boots", 0);
  const uint64_t bootNumber = previous + 1;
  const bool saved = bootNumber != 0 &&
                     prefs.putULong64("boots", bootNumber) == sizeof(bootNumber);
  prefs.end();
  if (!saved) return false;

  const uint32_t nonce = esp_random();
  snprintf(bootId, sizeof(bootId), "%012llx-%016llx-%08lx",
           static_cast<unsigned long long>(ESP.getEfuseMac()),
           static_cast<unsigned long long>(bootNumber),
           static_cast<unsigned long>(nonce));
  snprintf(bootDir, sizeof(bootDir), "%s/%s", ROOT_DIR, bootId);
  return !SD.exists(bootDir) && SD.mkdir(bootDir);
}

bool writeCsvBytes(const char *data, size_t count) {
  if (count > MAX_CSV_BYTES - bytesWritten) {
    return captureFailure("csv_size_limit", MAX_CSV_BYTES, bytesWritten + count);
  }
  const auto *bytes = reinterpret_cast<const uint8_t *>(data);
  const size_t written = fwrite(bytes, 1, count, csvFile);
  if (written != count) return captureFailure("csv_write_short", count, written);
  if (mbedtls_sha256_update(&csvHash, bytes, count) != 0) {
    return captureFailure("csv_hash_update_failed");
  }
  bytesWritten += count;
  return true;
}

bool syncStorageFile(FILE *file, const char *reason) {
  if (fflush(file) != 0 || ferror(file) || fsync(fileno(file)) != 0) {
    return captureFailure(reason, 0, errno);
  }
  return true;
}

FILE *openPartialFile(const char *path) {
  char mountedPath[sizeof(SD_MOUNT_POINT) + sizeof(csvPart)];
  const int length = snprintf(mountedPath, sizeof(mountedPath), "%s%s", SD_MOUNT_POINT, path);
  if (length < 0 || static_cast<size_t>(length) >= sizeof(mountedPath)) return nullptr;
  return fopen(mountedPath, "wb");
}

bool flushCsv() {
  if (bufferUsed == 0) return true;
  {
    SdLock lock;
    if (!writeCsvBytes(writeBuffer, bufferUsed)) return false;
    if (!syncStorageFile(csvFile, "csv_sync_failed")) return false;
  }
  lastFlushedIndex = lastFileIndex;
  bufferUsed = 0;
  lastFlushMs = uptimeUs() / 1000ULL;
  return true;
}

bool openSegment() {
  ++fileSequence;
  fileSamples = 0;
  lastFileIndex = lastFlushedIndex = 0;
  lastFileMs = 0;
  bufferUsed = 0;
  bytesWritten = 0;

  snprintf(csvPath, sizeof(csvPath), "%s/%05lu.csv", bootDir,
           static_cast<unsigned long>(fileSequence));
  snprintf(jsonPath, sizeof(jsonPath), "%s/%05lu.json", bootDir,
           static_cast<unsigned long>(fileSequence));
  snprintf(csvPart, sizeof(csvPart), "%s.part", csvPath);
  snprintf(jsonPart, sizeof(jsonPart), "%s.part", jsonPath);

  SdLock lock;
  if (SD.exists(csvPart) || SD.exists(csvPath) ||
      SD.exists(jsonPart) || SD.exists(jsonPath)) return captureFailure("segment_already_exists");
  csvFile = openPartialFile(csvPart);
  if (!csvFile) return captureFailure("csv_open_failed");
  if (mbedtls_sha256_starts(&csvHash, 0) != 0) return captureFailure("csv_hash_start_failed");
  lastFlushMs = uptimeUs() / 1000ULL;
  return writeCsvBytes(CSV_HEADER, sizeof(CSV_HEADER) - 1);
}

bool finalizeSegment() {
  SdLock lock;
  if (!flushCsv()) return false;
  const int closed = fclose(csvFile);
  csvFile = nullptr;
  if (closed != 0) return captureFailure("csv_close_failed", 0, errno);

  File stored = SD.open(csvPart, FILE_READ);
  if (!stored) return captureFailure("csv_verify_open_failed");
  const size_t storedSize = stored.size();
  stored.close();
  if (storedSize != bytesWritten) return captureFailure("csv_size_mismatch", bytesWritten, storedSize);
  if (fileSamples == 0) return captureFailure("segment_empty");

  uint8_t digest[32];
  if (mbedtls_sha256_finish(&csvHash, digest) != 0) return captureFailure("csv_hash_finish_failed");
  char sha256[65];
  for (size_t i = 0; i < sizeof(digest); ++i) {
    snprintf(sha256 + 2 * i, 3, "%02x", static_cast<unsigned>(digest[i]));
  }

  char pauseJson[104] = "";
  if (uploadPauseStartMs && firstFileMs > uploadPauseStartMs) {
    snprintf(pauseJson, sizeof(pauseJson),
             ",\n  \"upload_pause\": {\"start_ms\": %llu, \"end_ms\": %llu}",
             static_cast<unsigned long long>(uploadPauseStartMs),
             static_cast<unsigned long long>(firstFileMs));
  }
  char metadata[640];
  const int length = snprintf(
      metadata, sizeof(metadata),
      "{\n"
      "  \"schema_version\": \"goattrack.sensor-upload.v1\",\n"
      "  \"device_id\": \"%s\",\n"
      "  \"boot_id\": \"%s\",\n"
      "  \"file_sequence\": %lu,\n"
      "  \"firmware_version\": \"%s\",\n"
      "  \"file_sha256\": \"%s\",\n"
      "  \"time_reference\": null%s\n"
      "}\n",
      DEVICE_ID, bootId, static_cast<unsigned long>(fileSequence),
      FIRMWARE_VERSION, sha256, pauseJson);
  if (length <= 0 || length >= static_cast<int>(sizeof(metadata))) {
    return captureFailure("metadata_format_failed");
  }

  FILE *sidecar = openPartialFile(jsonPart);
  if (!sidecar) return captureFailure("metadata_open_failed");
  const auto *bytes = reinterpret_cast<const uint8_t *>(metadata);
  const size_t expected = static_cast<size_t>(length);
  const size_t written = fwrite(bytes, 1, expected, sidecar);
  const bool synced = written == expected && syncStorageFile(sidecar, "metadata_sync_failed");
  const int sidecarClosed = fclose(sidecar);
  if (written != expected) return captureFailure("metadata_write_short", expected, written);
  if (!synced) return false;
  if (sidecarClosed != 0) return captureFailure("metadata_close_failed", 0, errno);

  // Tanda siap dipublikasikan setelah CSV selesai dan sudah ditutup.
  if (!SD.rename(csvPart, csvPath)) return captureFailure("csv_publish_failed");
  if (!SD.rename(jsonPart, jsonPath)) return captureFailure("metadata_publish_failed");

  return true;
}

bool closeSegment(const char *reason) {
  if (!csvFile) return true;
  if (!finalizeSegment()) return false;
  const uint32_t missingInSegment = lastFileIndex - firstFileIndex + 1 - fileSamples;
  debugPrintf("[CSV siap] %05lu | %lu sampel | ms %llu..%llu | slot bolong %lu | %s\n",
              static_cast<unsigned long>(fileSequence),
              static_cast<unsigned long>(fileSamples),
              static_cast<unsigned long long>(firstFileMs),
              static_cast<unsigned long long>(lastFileMs),
              static_cast<unsigned long>(missingInSegment),
              reason);
  return true;
}

void stopWithError(const char *reason) {
  recording = false;
  stopRequested.store(true);
  logCaptureFault(captureError ? captureError : reason);
  enduranceCheckpoint("fault", true);
  enduranceStartMs = 0;
  if (csvFile) {
    SdLock lock;
    fclose(csvFile);
    csvFile = nullptr;
  }
  mbedtls_sha256_free(&csvHash);
  debugPrintf("[GAGAL] %s. Periksa microSD/sensor sebelum RESET.\n", reason);
}

bool finishRecording(const char *reason, const Sample &event) {
  recording = false;
  if (!closeSegment(reason)) {
    stopWithError("Finalisasi segmen tidak lengkap");
    return false;
  }
  mbedtls_sha256_free(&csvHash);
  if (event.event == SampleEvent::SensorError) {
    captureFailure(event.sensorStatus == -1 ? "sensor_nonfinite" : "sensor_i2c_failed",
                   0, event.sensorStatus);
    logCaptureFault(captureError);
  }
  captureCheckpoint(reason, event.missedSlots, event.queueDrops);
  return true;
}

bool appendSample(const Sample &sample) {
  if (!csvFile && !openSegment()) return false;

  const uint64_t atMs = sample.timestampUs / 1000ULL;
  char row[240];
  const int length = snprintf(row, sizeof(row),
                              "%lu,%llu,%.5f,%.5f,%.5f,%.5f,%.5f,%.5f\n",
                              static_cast<unsigned long>(sample.index),
                              static_cast<unsigned long long>(atMs),
                              sample.axes[0], sample.axes[1], sample.axes[2],
                              sample.axes[3], sample.axes[4], sample.axes[5]);
  if (length <= 0 || length >= static_cast<int>(sizeof(row))) {
    return captureFailure("csv_row_format_failed");
  }
  const size_t count = static_cast<size_t>(length);
  if (bufferUsed + count > sizeof(writeBuffer) && !flushCsv()) return false;

  memcpy(writeBuffer + bufferUsed, row, count);
  bufferUsed += count;
  if (fileSamples == 0) {
    firstFileMs = atMs;
    firstFileIndex = sample.index;
  }
  lastFileMs = atMs;
  lastFileIndex = sample.index;
  ++fileSamples;
  return true;
}

int readSensor(Sample &sample) {
  const uint8_t address = mpu.getAddress();
  Wire.beginTransmission(address);
  Wire.write(MPU6050_ACCEL_OUT_REGISTER);
  const int status = Wire.endTransmission(false);
  if (status != 0) return status;
  constexpr size_t packetSize = 14;
  if (Wire.requestFrom(address, packetSize, true) != packetSize) return -2;
  int16_t raw[7];  // ax, ay, az, temperatur, gx, gy, gz.
  for (int16_t &value : raw) {
    const int high = Wire.read();
    const int low = Wire.read();
    if (high < 0 || low < 0) return -2;
    value = static_cast<int16_t>((high << 8) | low);
  }
  sample.timestampUs = uptimeUs();
  // Skala MPU6050 tetap ±2 g dan ±500 derajat/detik.
  for (size_t axis = 0; axis < 3; ++axis) {
    sample.axes[axis] = raw[axis] / 16384.0f - sensorOffsets[axis];
    sample.axes[axis + 3] = raw[axis + 4] / 65.5f - sensorOffsets[axis + 3];
  }
  for (const float value : sample.axes) {
    if (!isfinite(value)) return -1;
  }
  return 0;
}

bool calibrateSensor() {
  float sum[6] = {};
  for (int i = 0; i < CALIB_OFFSET_NB_MES; ++i) {
    Sample sample;
    const int status = readSensor(sample);
    if (status != 0) return captureFailure("sensor_calibration_read_failed", 0, status);
    for (size_t axis = 0; axis < 6; ++axis) {
      sum[axis] += sample.axes[axis] - (axis == 2 ? 1.0f : 0.0f);
    }
    delay(1);
  }
  for (size_t axis = 0; axis < 6; ++axis) {
    sensorOffsets[axis] = sum[axis] / CALIB_OFFSET_NB_MES;
  }
  return true;
}

void captureTask(void *) {
  Sample finalEvent;
  finalEvent.event = SampleEvent::Stopped;
  uint64_t nextSampleUs = recordingStartUs;
  uint32_t lastIndex = 0;
  const uint32_t indexOffset = completedCaptureUs / SAMPLE_INTERVAL_US;

  while (!stopRequested.load()) {
    const uint64_t now = uptimeUs();
    if (now - recordingStartUs >= captureDurationUs) {
      finalEvent.event = SampleEvent::Finished;
      break;
    }
    if (now < nextSampleUs) {
      const TickType_t ticks = pdMS_TO_TICKS((nextSampleUs - now) / 1000);
      vTaskDelay(ticks ? ticks : 1);
      continue;
    }
    Sample sample;
    const int status = readSensor(sample);
    if (status != 0) {
      finalEvent.event = SampleEvent::SensorError;
      finalEvent.sensorStatus = status;
      break;
    }
    const uint64_t elapsed = sample.timestampUs - recordingStartUs;
    if (elapsed >= captureDurationUs) {
      finalEvent.event = SampleEvent::Finished;
      break;
    }
    const uint32_t slotIndex = elapsed / SAMPLE_INTERVAL_US + 1;
    sample.index = indexOffset + slotIndex;
    finalEvent.missedSlots += slotIndex - lastIndex - 1;
    lastIndex = slotIndex;
    nextSampleUs = recordingStartUs +
                   static_cast<uint64_t>(slotIndex) * SAMPLE_INTERVAL_US;

    // Perekaman tidak menunggu penulis microSD. Antrean penuh dihitung sebagai kehilangan.
    if (xQueueSend(sampleQueue, &sample, 0) != pdTRUE) ++finalEvent.queueDrops;
  }

  if (finalEvent.event == SampleEvent::Finished) {
    finalEvent.missedSlots += static_cast<uint32_t>(captureDurationUs / SAMPLE_INTERVAL_US) - lastIndex;
  }
  xQueueSend(sampleQueue, &finalEvent, portMAX_DELAY);
  vTaskDelete(nullptr);
}

void handleSerialCommand() {
  if (!Serial || !Serial.available()) return;
  const int command = Serial.read();
  if (command == 's' || command == 'S') stopRequested.store(true);
  if (command == 'u' || command == 'U') manualUploadRequested = true;
  if ((command == 'd' || command == 'D') && !recording) printDiagnostics();
  if ((command == 'l' || command == 'L') && !recording && sdMutex) {
    printSensorInventory(ROOT_DIR);
  }
}

bool uploadCancelled() {
  handleSerialCommand();
  enduranceCheckpoint("upload");
  return stopRequested.load();
}

void beginCapture() {
  captureDurationUs = ENDURANCE_TEST ? SEGMENT_US : min(SEGMENT_US, RECORDING_US - completedCaptureUs);
  fileSamples = firstFileIndex = lastFileIndex = lastFlushedIndex = 0;
  firstFileMs = lastFileMs = bytesWritten = 0;
  mbedtls_sha256_init(&csvHash);

  const uint64_t startMs = uptimeUs() / 1000ULL;
  if (uploadPauseStartMs) {
    recordDiagnostic("pause", bootId, "event=recording_resumed start_ms=%llu end_ms=%llu",
                     static_cast<unsigned long long>(uploadPauseStartMs),
                     static_cast<unsigned long long>(startMs));
    debugPrintf("[JEDA] Rekam kembali setelah %llu ms.\n",
                static_cast<unsigned long long>(startMs - uploadPauseStartMs));
  }
  captureCheckpoint("capture_started", 0, 0);
  debugPrintf("[REKAM] Segmen %lu selama %llu detik.\n",
              static_cast<unsigned long>(fileSequence + 1),
              static_cast<unsigned long long>(captureDurationUs / 1000000ULL));
  recordingStartUs = uptimeUs();
  if (ENDURANCE_TEST && enduranceStartMs == 0) enduranceStartMs = recordingStartUs / 1000ULL;
  recording = true;
  if (xTaskCreate(captureTask, "gt-capture", 4096, nullptr,
                  CAPTURE_TASK_PRIORITY, nullptr) != pdPASS) {
    stopWithError("Gagal memulai task sensor");
    return;
  }
  enduranceCheckpoint("recording", true);
}

void completeSegment(const Sample &event) {
  const bool completed = event.event == SampleEvent::Finished;
  const bool continueRun = completed && !stopRequested.load();
  const char *reason = completed ? "interval selesai" : "berhenti lewat Serial";
  if (event.event == SampleEvent::SensorError) reason = "pembacaan sensor gagal";
  const uint64_t pauseStart = completed
      ? (recordingStartUs + captureDurationUs) / 1000ULL
      : uptimeUs() / 1000ULL;
  if (!finishRecording(reason, event)) return;

  if (completed) completedCaptureUs += captureDurationUs;
  if (!continueRun) {
    enduranceCheckpoint(event.event == SampleEvent::SensorError ? "sensor_fault" : "stopped", true);
    enduranceStartMs = 0;
  }
  if (UPLOAD_ENABLED && fileSamples && (continueRun || !completed)) {
    if (continueRun) enduranceCheckpoint("upload", true);
    stopRequested.store(false);
    manualUploadRequested = false;
    debugPrintf("[JEDA] Perekaman berhenti sementara untuk pengiriman.\n");
    runUploadWindow(ROOT_DIR, DEVICE_ID, bootId,
                    static_cast<uint32_t>(pauseStart) + UPLOAD_WINDOW_MS, uploadCancelled);
  }
  if (continueRun && (ENDURANCE_TEST || completedCaptureUs < RECORDING_US) && !stopRequested.load()) {
    uploadPauseStartMs = UPLOAD_ENABLED ? pauseStart : 0;
    beginCapture();
  } else {
    enduranceCheckpoint("stopped", true);
    enduranceStartMs = 0;
    debugPrintf("[SELESAI] Semua segmen uji sudah ditutup.\n");
  }
}

void setup() {
  Serial.begin(115200);
#if ARDUINO_USB_CDC_ON_BOOT && SOC_USB_SERIAL_JTAG_SUPPORTED
  Serial.setTxTimeoutMs(0);
#endif
  delay(1000);
  mbedtls_sha256_init(&csvHash);
  const int resetReason = static_cast<int>(esp_reset_reason());

  SPI.begin(SD_SCK_PIN, SD_MISO_PIN, SD_MOSI_PIN, SD_CS_PIN);
  bool mounted = false;
  for (int attempt = 0; attempt < 3 && !mounted; ++attempt) {
    mounted = SD.begin(SD_CS_PIN, SPI, SD_SPI_HZ, SD_MOUNT_POINT) &&
              SD.cardType() != CARD_NONE;
    if (!mounted) {
      SD.end();
      if (attempt < 2) delay(350);
    }
  }
  if (!mounted) {
    recordDiagnostic("boot", bootId, "reset=%d stage=sd_init", resetReason);
    stopWithError("microSD tidak terdeteksi");
    return;
  }
  debugPrintf("[SD OK] microSD terdeteksi.\n");
  sdMutex = xSemaphoreCreateRecursiveMutex();
  if (!sdMutex) {
    recordDiagnostic("boot", bootId, "reset=%d stage=sd_mutex", resetReason);
    stopWithError("Gagal membuat pengunci microSD");
    return;
  }
  if (GT_UPLOAD_ONLY) {
    debugPrintf("[KIRIM] Mode uji antrean microSD. Tekan U bila perlu mencoba lagi.\n");
    manualUploadRequested = true;
    return;
  }
  if (!createBootDirectory()) {
    recordDiagnostic("boot", bootId, "reset=%d stage=boot_directory", resetReason);
    stopWithError("Identitas boot atau folder baru gagal dibuat");
    return;
  }
  recordDiagnostic("boot", bootId, "reset=%d duration_s=%lu segment_s=%lu", resetReason,
                   static_cast<unsigned long>(GOATTRACK_RECORDING_SECONDS),
                   static_cast<unsigned long>(SEGMENT_US / 1000000ULL));

  Wire.begin(SDA_PIN, SCL_PIN);
  Wire.setTimeOut(50);
  const int sensorStatus = mpu.begin(1, 0);
  if (sensorStatus != 0) {
    captureFailure("sensor_init_failed", 0, sensorStatus);
    stopWithError("MPU6050 tidak terdeteksi");
    return;
  }
  debugPrintf("Kalibrasi: letakkan sensor datar dan diam, sumbu Z ke atas.\n");
  delay(2000);
  if (!calibrateSensor()) {
    stopWithError("Kalibrasi MPU6050 tidak lengkap");
    return;
  }
  debugPrintf("[SENSOR OK] Kalibrasi selesai.\n");
  if (ENDURANCE_TEST) {
    debugPrintf("[DIAG] Uji daya tahan tanpa batas waktu | target: 25 Hz. Tekan D untuk catatan.\n");
  } else {
    debugPrintf("[DIAG] Durasi perekaman: %lu detik | target: 25 Hz. Tekan D untuk catatan.\n",
                static_cast<unsigned long>(GOATTRACK_RECORDING_SECONDS));
  }
  debugPrintf("Mulai dalam 30 detik. Boot: %s | interval berkas: %llu detik\n",
              bootId, static_cast<unsigned long long>(SEGMENT_US / 1000000ULL));
  const uint32_t countdownStarted = millis();
  while (millis() - countdownStarted < START_DELAY_MS) {
    handleSerialCommand();
    if (stopRequested.load()) {
      mbedtls_sha256_free(&csvHash);
      debugPrintf("[SELESAI] Perekaman dibatalkan sebelum mulai.\n");
      return;
    }
    delay(20);
  }

  sampleQueue = xQueueCreate(SAMPLE_QUEUE_LENGTH, sizeof(Sample));
  if (!sampleQueue) {
    stopWithError("Gagal membuat antrean sampel");
    return;
  }
  // Sensor didahulukan saat segmen berjalan. Pengiriman terjadi setelah task selesai.
  vTaskPrioritySet(nullptr, 2);
  preserveCaptureCheckpoint();
  beginCapture();
}

void loop() {
  handleSerialCommand();
  if (recording) enduranceCheckpoint("recording");
  if (!recording && manualUploadRequested && sdMutex && UPLOAD_ENABLED) {
    manualUploadRequested = false;
    stopRequested.store(false);
    runUploadWindow(ROOT_DIR, DEVICE_ID, bootId, millis() + UPLOAD_WINDOW_MS, uploadCancelled);
  }

  Sample sample;
  if (!sampleQueue || xQueueReceive(sampleQueue, &sample, pdMS_TO_TICKS(10)) != pdTRUE) {
    if (recording && bufferUsed != 0 &&
        uptimeUs() / 1000ULL - lastFlushMs >= FLUSH_INTERVAL_MS) {
      if (!flushCsv()) stopWithError("Penulisan microSD tidak lengkap");
    }
    delay(1);
    return;
  }

  if (sample.event == SampleEvent::Data) {
    if (recording && (!appendSample(sample) ||
        (uptimeUs() / 1000ULL - lastFlushMs >= FLUSH_INTERVAL_MS && !flushCsv()))) {
      stopWithError("Penulisan segmen tidak lengkap");
    }
    if (recording && lastFlushedIndex != 0 && lastFlushMs >= lastCheckpointMs &&
        lastFlushMs - lastCheckpointMs >= CHECKPOINT_INTERVAL_MS) {
      captureCheckpoint("recording", lastFileIndex - firstFileIndex + 1 - fileSamples, -1);
    }
    delay(1);
    return;
  }

  debugPrintf("[QC] slot terlewat: %lu | sampel antrean penuh: %lu\n",
              static_cast<unsigned long>(sample.missedSlots),
              static_cast<unsigned long>(sample.queueDrops));
  if (recording) completeSegment(sample);
}

SET_LOOP_TASK_STACK_SIZE(12 * 1024);
