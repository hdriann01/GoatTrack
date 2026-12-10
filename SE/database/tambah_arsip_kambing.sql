-- Pilih database GoatTrack yang sudah terpasang sebelum menjalankan SQL ini.
ALTER TABLE goats ADD COLUMN IF NOT EXISTS archived_at DATETIME(3) DEFAULT NULL;
