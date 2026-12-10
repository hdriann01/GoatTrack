#pragma once

#include <stdint.h>

constexpr uint32_t UPLOAD_WINDOW_MS = 5UL * 60UL * 1000UL;

void printSensorInventory(const char *rootDir);

void runUploadWindow(const char *rootDir, const char *deviceId, const char *activeBoot,
                     uint32_t deadline, bool (*cancelled)());
