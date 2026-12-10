-- Jalankan pada database GoatTrack yang sudah terpasang.
CREATE TABLE IF NOT EXISTS `goat_photos` (
  `goat_id` bigint(20) unsigned NOT NULL,
  `photo_version` char(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  `photo` mediumblob NOT NULL,
  PRIMARY KEY (`goat_id`),
  CONSTRAINT `fk_gt_photo_goat` FOREIGN KEY (`goat_id`) REFERENCES `goats` (`goat_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
