#pragma once

// Catatan tetap dapat dibaca setelah perangkat dihidupkan ulang melalui USB.
void recordDiagnostic(const char *key, const char *boot, const char *format, ...);
void preserveCaptureCheckpoint();
void markDiagnosticClockSynced();
void printDiagnostics();
