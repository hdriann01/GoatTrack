-- GoatTrack: struktur kosong untuk database baru. Tidak memuat akun/kata sandi/data.
-- Jalankan pada tab SQL phpMyAdmin. Gunakan database baru/kosong.
-- Jika tabel lama sudah ada, CREATE TABLE akan berhenti; tidak menimpa data.
-- Target teruji: MariaDB 10.11.16. Jangan impor ke database berisi tabel lama.
CREATE DATABASE IF NOT EXISTS `dbgoattrack` CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
USE `dbgoattrack`;
SET NAMES utf8mb4;
SET time_zone = '+00:00';

CREATE TABLE `users` (
  `id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `name` varchar(100) NOT NULL,
  `email` varchar(255) NOT NULL,
  `password_hash` varchar(255) NOT NULL,
  `created_at` datetime(3) NOT NULL DEFAULT utc_timestamp(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `email` (`email`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `login_sessions` (
  `token_hash` char(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  `user_id` bigint(20) unsigned NOT NULL,
  `created_at` datetime(3) NOT NULL DEFAULT utc_timestamp(3),
  PRIMARY KEY (`token_hash`),
  KEY `idx_gt_login_session_user` (`user_id`),
  CONSTRAINT `fk_gt_login_session_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `goats` (
  `goat_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `name_or_tag` varchar(100) NOT NULL,
  `age_months` int(10) unsigned DEFAULT NULL,
  `gender` enum('Jantan','Betina') NOT NULL,
  `physical_traits` text DEFAULT NULL,
  `created_at` datetime(3) NOT NULL DEFAULT utc_timestamp(3),
  `updated_at` datetime(3) NOT NULL DEFAULT utc_timestamp(3),
  `archived_at` datetime(3) DEFAULT NULL,
  PRIMARY KEY (`goat_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `goat_photos` (
  `goat_id` bigint(20) unsigned NOT NULL,
  `photo_version` char(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  `photo` mediumblob NOT NULL,
  PRIMARY KEY (`goat_id`),
  CONSTRAINT `fk_gt_photo_goat` FOREIGN KEY (`goat_id`) REFERENCES `goats` (`goat_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `devices` (
  `id` varchar(32) NOT NULL,
  `mac_address` varchar(17) NOT NULL,
  `credential_hash` varchar(255) NOT NULL,
  `status` enum('Active','Inactive','Maintenance') NOT NULL,
  `last_sync_at` datetime(3) DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `mac_address` (`mac_address`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `sessions` (
  `id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `goat_id` bigint(20) unsigned NOT NULL,
  `device_id` varchar(32) NOT NULL,
  `created_by` bigint(20) unsigned NOT NULL,
  `start_time` datetime(3) NOT NULL,
  `end_time` datetime(3) DEFAULT NULL,
  `end_time_bound` datetime(3) NOT NULL DEFAULT '9999-12-31 23:59:59.999',
  `status` enum('Active','Completed') NOT NULL,
  `created_at` datetime(3) NOT NULL DEFAULT utc_timestamp(3),
  `updated_at` datetime(3) NOT NULL DEFAULT utc_timestamp(3),
  PERIOD FOR `collar_period` (`start_time`, `end_time_bound`),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_gt_session_device` (`id`,`device_id`),
  UNIQUE KEY `uq_gt_collar_no_overlap` (`device_id`,`collar_period` WITHOUT OVERLAPS),
  KEY `fk_gt_session_goat` (`goat_id`),
  KEY `fk_gt_session_user` (`created_by`),
  CONSTRAINT `fk_gt_session_device` FOREIGN KEY (`device_id`) REFERENCES `devices` (`id`),
  CONSTRAINT `fk_gt_session_goat` FOREIGN KEY (`goat_id`) REFERENCES `goats` (`goat_id`),
  CONSTRAINT `fk_gt_session_user` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`),
  CONSTRAINT `ck_gt_session_time` CHECK (`start_time` >= '1000-01-01 00:00:00.000' and (`end_time` is null or `end_time` > `start_time`)),
  CONSTRAINT `ck_gt_session_status` CHECK (`status` = 'Active' and `end_time` is null or `status` = 'Completed' and `end_time` is not null),
  CONSTRAINT `ck_gt_session_bound` CHECK (`end_time_bound` = coalesce(`end_time`,'9999-12-31 23:59:59.999'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `sensor_files` (
  `id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `session_id` bigint(20) unsigned DEFAULT NULL,
  `device_id` varchar(32) NOT NULL,
  `boot_id` varchar(64) NOT NULL,
  `file_sequence` int(10) unsigned NOT NULL,
  `file_name` varchar(255) NOT NULL,
  `file_path` varchar(512) NOT NULL,
  `sample_count` bigint(20) unsigned DEFAULT NULL,
  `first_sample_index` bigint(20) unsigned DEFAULT NULL,
  `last_sample_index` bigint(20) unsigned DEFAULT NULL,
  `sensor_start_ms` bigint(20) unsigned DEFAULT NULL,
  `sensor_end_ms` bigint(20) unsigned DEFAULT NULL,
  `recording_start_at` datetime(3) DEFAULT NULL,
  `recording_end_at` datetime(3) DEFAULT NULL,
  `received_at` datetime(3) NOT NULL DEFAULT utc_timestamp(3),
  `processing_status` enum('Pending','Processing','Processed','Failed') NOT NULL,
  `file_sha256` char(64) CHARACTER SET ascii COLLATE ascii_bin DEFAULT NULL,
  `file_size_bytes` int unsigned DEFAULT NULL,
  `upload_metadata` json DEFAULT NULL,
  `time_reference_correction` json DEFAULT NULL,
  `processing_model_version` varchar(50) DEFAULT NULL,
  `processing_started_at` datetime(3) DEFAULT NULL,
  `processing_reason_code` varchar(64) DEFAULT NULL,
  `processing_reason_detail` varchar(512) DEFAULT NULL,
  `processing_report` json DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `device_id` (`device_id`,`boot_id`,`file_sequence`),
  UNIQUE KEY `uq_gt_file_session` (`id`,`session_id`),
  KEY `fk_gt_file_session_device` (`session_id`,`device_id`),
  CONSTRAINT `fk_gt_file_device` FOREIGN KEY (`device_id`) REFERENCES `devices` (`id`),
  CONSTRAINT `fk_gt_file_session_device` FOREIGN KEY (`session_id`, `device_id`) REFERENCES `sessions` (`id`, `device_id`),
  CONSTRAINT `ck_gt_file_sample_range` CHECK (`first_sample_index` is null and `last_sample_index` is null or `first_sample_index` is not null and `last_sample_index` is not null and `first_sample_index` >= 1 and `last_sample_index` >= `first_sample_index`),
  CONSTRAINT `ck_gt_file_sensor_range` CHECK (`sensor_start_ms` is null and `sensor_end_ms` is null or `sensor_start_ms` is not null and `sensor_end_ms` is not null and `sensor_end_ms` >= `sensor_start_ms`),
  CONSTRAINT `ck_gt_file_recording_range` CHECK (`recording_start_at` is null and `recording_end_at` is null or `recording_start_at` is not null and `recording_end_at` is not null and `recording_end_at` >= `recording_start_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `predictions` (
  `id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `session_id` bigint(20) unsigned NOT NULL,
  `sensor_file_id` bigint(20) unsigned NOT NULL,
  `start_sample_index` bigint(20) unsigned NOT NULL,
  `end_sample_index` bigint(20) unsigned NOT NULL,
  `window_start_time` datetime(3) NOT NULL,
  `window_end_time` datetime(3) NOT NULL,
  `predicted_activity` enum('Makan/Merumput','Berjalan','Tidak Aktif','Berlari','Berkelahi') NOT NULL,
  `confidence_score` float DEFAULT NULL,
  `model_version` varchar(50) NOT NULL,
  `created_at` datetime(3) NOT NULL DEFAULT utc_timestamp(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `sensor_file_id` (`sensor_file_id`,`model_version`,`start_sample_index`,`end_sample_index`),
  KEY `fk_gt_prediction_session` (`session_id`),
  KEY `fk_gt_prediction_file_session` (`sensor_file_id`,`session_id`),
  CONSTRAINT `fk_gt_prediction_file_session` FOREIGN KEY (`sensor_file_id`, `session_id`) REFERENCES `sensor_files` (`id`, `session_id`),
  CONSTRAINT `fk_gt_prediction_session` FOREIGN KEY (`session_id`) REFERENCES `sessions` (`id`),
  CONSTRAINT `ck_gt_prediction_time` CHECK (`window_end_time` > `window_start_time`),
  CONSTRAINT `ck_gt_prediction_samples` CHECK (`start_sample_index` >= 1 and `end_sample_index` > `start_sample_index`),
  CONSTRAINT `ck_gt_prediction_confidence` CHECK (`confidence_score` is null or `confidence_score` >= 0 and `confidence_score` <= 1)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `activity_summaries` (
  `id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `session_id` bigint(20) unsigned NOT NULL,
  `model_version` varchar(50) NOT NULL,
  `grazing_seconds` decimal(12,3) NOT NULL DEFAULT 0.000,
  `walking_seconds` decimal(12,3) NOT NULL DEFAULT 0.000,
  `inactive_seconds` decimal(12,3) NOT NULL DEFAULT 0.000,
  `running_seconds` decimal(12,3) NOT NULL DEFAULT 0.000,
  `fighting_seconds` decimal(12,3) NOT NULL DEFAULT 0.000,
  `valid_duration_seconds` decimal(12,3) NOT NULL DEFAULT 0.000,
  `computed_at` datetime(3) NOT NULL DEFAULT utc_timestamp(3),
  PRIMARY KEY (`id`),
  UNIQUE KEY `session_id` (`session_id`,`model_version`),
  CONSTRAINT `fk_gt_summary_session` FOREIGN KEY (`session_id`) REFERENCES `sessions` (`id`),
  CONSTRAINT `ck_gt_summary_nonnegative` CHECK (`grazing_seconds` >= 0 and `walking_seconds` >= 0 and `inactive_seconds` >= 0 and `running_seconds` >= 0 and `fighting_seconds` >= 0 and `valid_duration_seconds` >= 0),
  CONSTRAINT `ck_gt_summary_total` CHECK (`valid_duration_seconds` = `grazing_seconds` + `walking_seconds` + `inactive_seconds` + `running_seconds` + `fighting_seconds`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `care_logs` (
  `id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `user_id` bigint(20) unsigned NOT NULL,
  `goat_id` bigint(20) unsigned NOT NULL,
  `record_type` enum('Kondisi','Pemeliharaan') NOT NULL,
  `title` varchar(100) NOT NULL,
  `description` text DEFAULT NULL,
  `event_time` datetime(3) NOT NULL,
  `created_at` datetime(3) NOT NULL DEFAULT utc_timestamp(3),
  PRIMARY KEY (`id`),
  KEY `fk_gt_care_user` (`user_id`),
  KEY `fk_gt_care_goat` (`goat_id`),
  CONSTRAINT `fk_gt_care_goat` FOREIGN KEY (`goat_id`) REFERENCES `goats` (`goat_id`),
  CONSTRAINT `fk_gt_care_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TRIGGER `gt_goats_bu` BEFORE UPDATE ON `goats` FOR EACH ROW SET NEW.updated_at = UTC_TIMESTAMP(3);

CREATE TRIGGER `gt_sessions_bi` BEFORE INSERT ON `sessions` FOR EACH ROW SET NEW.end_time_bound = COALESCE(NEW.end_time, '9999-12-31 23:59:59.999');

CREATE TRIGGER `gt_sessions_bu` BEFORE UPDATE ON `sessions` FOR EACH ROW SET NEW.end_time_bound = COALESCE(NEW.end_time, '9999-12-31 23:59:59.999'),

                 NEW.updated_at = UTC_TIMESTAMP(3);

CREATE TRIGGER `gt_summaries_bu` BEFORE UPDATE ON `activity_summaries` FOR EACH ROW SET NEW.computed_at = UTC_TIMESTAMP(3);
