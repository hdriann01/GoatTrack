#pragma once

#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>

extern SemaphoreHandle_t sdMutex;

// Satu akses microSD pada satu waktu. Lingkup penjagaan berakhir sebelum akses jaringan.
class SdLock {
 public:
  SdLock() { xSemaphoreTakeRecursive(sdMutex, portMAX_DELAY); }
  ~SdLock() { xSemaphoreGiveRecursive(sdMutex); }

  SdLock(const SdLock &) = delete;
  SdLock &operator=(const SdLock &) = delete;
};
