#include <Arduino.h>
#include <Preferences.h>
#include <atomic>
#include <esp_timer.h>
#include <stdarg.h>
#include <sys/time.h>

#include "LoggerDiagnostics.h"

namespace {
constexpr char DIAGNOSTIC_NAMESPACE[] = "gtdiag";
std::atomic<bool> clockSynced{false};
}

void recordDiagnostic(const char *key, const char *boot, const char *format, ...) {
  const auto uptimeMs = static_cast<unsigned long long>(esp_timer_get_time()) / 1000ULL;
  unsigned long long utcMs = 0;
  timeval utc{};
  if (clockSynced.load() && gettimeofday(&utc, nullptr) == 0) {
    utcMs = static_cast<unsigned long long>(utc.tv_sec) * 1000ULL + utc.tv_usec / 1000;
  }

  char detail[192];
  va_list args;
  va_start(args, format);
  vsnprintf(detail, sizeof(detail), format, args);
  va_end(args);

  char record[360];
  snprintf(record, sizeof(record), "boot=%s uptime_ms=%llu utc_ms=%llu %s",
           boot[0] ? boot : "-", uptimeMs, utcMs, detail);
  Preferences prefs;
  const bool opened = prefs.begin(DIAGNOSTIC_NAMESPACE, false);
  if ((!opened || prefs.putString(key, record) == 0) && Serial) {
    Serial.printf("[DIAG] Gagal menyimpan %s ke memori internal.\n", key);
  }
}

void preserveCaptureCheckpoint() {
  Preferences prefs;
  if (!prefs.begin(DIAGNOSTIC_NAMESPACE, false)) return;
  for (const char *key : {"capture", "endurance"}) {
    if (!prefs.isKey(key)) continue;
    const String checkpoint = prefs.getString(key);
    const String previousKey = String("prev_") + key;
    if (!checkpoint.isEmpty() && prefs.putString(previousKey.c_str(), checkpoint) == 0 && Serial) {
      Serial.printf("[DIAG] Gagal menyimpan catatan %s sebelumnya.\n", key);
    }
  }
}

void markDiagnosticClockSynced() {
  clockSynced.store(true);
}

void printDiagnostics() {
  Preferences prefs;
  if (!prefs.begin(DIAGNOSTIC_NAMESPACE, true)) {
    Serial.println("[DIAG] Catatan memori internal tidak dapat dibaca.");
    return;
  }
  for (const char *key : {"boot", "capture", "prev_capture", "fault", "startup_fault", "pause",
                          "net_ok", "net_fault", "net_clock", "net_tx", "endurance", "prev_endurance"}) {
    if (prefs.isKey(key)) Serial.printf("[DIAG %s] %s\n", key, prefs.getString(key).c_str());
  }
  Serial.println("[DIAG] Selesai.");
}
