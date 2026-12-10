-- Jalankan pada database GoatTrack yang sudah terpasang.
CREATE TABLE IF NOT EXISTS `login_sessions` (
  `token_hash` char(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  `user_id` bigint(20) unsigned NOT NULL,
  `created_at` datetime(3) NOT NULL DEFAULT utc_timestamp(3),
  PRIMARY KEY (`token_hash`),
  KEY `idx_gt_login_session_user` (`user_id`),
  CONSTRAINT `fk_gt_login_session_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
