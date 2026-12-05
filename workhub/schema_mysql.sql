-- =====================================================================
-- Workhub Manajemen Risiko - PT Perikanan Indonesia (Persero)
-- Skema database MySQL / MariaDB
--   MySQL 8.0.13 ke atas, atau MariaDB 10.3 ke atas (InnoDB, utf8mb4)
--
-- Isi tabel sama dengan versi SQLite (workhub/schema.sql) dan sheet di
-- Google Sheet versi Apps Script, sehingga data bisa dipindahkan dengan
-- perintah impor-sheet atau pindah-ke-mysql.
--
-- Catatan tipe kolom:
--   * Tanggal disimpan sebagai teks 'YYYY-MM-DD' dan waktu 'YYYY-MM-DD HH:MM:SS'
--     (WIB) persis seperti versi lain, supaya perbandingan dan impor tetap sama.
--   * Kolom teks panjang memakai TEXT DEFAULT ('') agar baris baru tidak berisi NULL.
--
-- Aman dijalankan berulang (CREATE TABLE IF NOT EXISTS). Aplikasi juga
-- menjalankannya sendiri saat menyala atau lewat: flask --app wsgi init-db
-- =====================================================================

CREATE TABLE IF NOT EXISTS users (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  username VARCHAR(64) NOT NULL,
  full_name VARCHAR(300) NOT NULL,
  jabatan VARCHAR(300) NOT NULL DEFAULT '',
  email VARCHAR(254) NOT NULL DEFAULT '',
  role VARCHAR(32) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  session_ver INT NOT NULL DEFAULT 1,
  must_change TINYINT NOT NULL DEFAULT 1,
  is_active TINYINT NOT NULL DEFAULT 1,
  photo MEDIUMTEXT NULL,
  last_login VARCHAR(19) NOT NULL DEFAULT '',
  created_at VARCHAR(19) NOT NULL,
  updated_at VARCHAR(19) NOT NULL,
  UNIQUE KEY ux_users_username (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS work (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  title VARCHAR(500) NOT NULL,
  category VARCHAR(300) NOT NULL,
  pic VARCHAR(64) NOT NULL DEFAULT '',
  assignees VARCHAR(1000) NOT NULL DEFAULT '',
  priority VARCHAR(20) NOT NULL DEFAULT 'Sedang',
  status VARCHAR(40) NOT NULL DEFAULT 'Belum Dimulai',
  progress INT NOT NULL DEFAULT 0,
  start_date VARCHAR(19) NOT NULL DEFAULT '',
  deadline VARCHAR(19) NOT NULL DEFAULT '',
  completed_at VARCHAR(19) NOT NULL DEFAULT '',
  drive_url VARCHAR(1000) NOT NULL DEFAULT '',
  notes TEXT DEFAULT (''),
  radar_ref VARCHAR(300) NOT NULL DEFAULT '',
  pelaksana VARCHAR(64) NOT NULL DEFAULT '',
  pemberi_tugas VARCHAR(64) NOT NULL DEFAULT '',
  ulang VARCHAR(20) NOT NULL DEFAULT 'Tidak',
  ulang_dari INT NULL,
  ulang_next INT NULL,
  hold_since VARCHAR(19) NOT NULL DEFAULT '',
  hold_reason TEXT DEFAULT (''),
  hold_prev VARCHAR(40) NOT NULL DEFAULT '',
  hold_days INT NOT NULL DEFAULT 0,
  deadline_awal VARCHAR(19) NOT NULL DEFAULT '',
  created_by VARCHAR(64) NOT NULL DEFAULT '',
  created_at VARCHAR(19) NOT NULL,
  updated_at VARCHAR(19) NOT NULL,
  deleted TINYINT NOT NULL DEFAULT 0,
  KEY ix_work_pic (pic),
  KEY ix_work_status (status),
  KEY ix_work_deadline (deadline)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS subtasks (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  work_id INT NOT NULL,
  title VARCHAR(500) NOT NULL,
  done TINYINT NOT NULL DEFAULT 0,
  done_by VARCHAR(64) NOT NULL DEFAULT '',
  done_at VARCHAR(19) NOT NULL DEFAULT '',
  created_by VARCHAR(64) NOT NULL DEFAULT '',
  created_at VARCHAR(19) NOT NULL,
  deleted TINYINT NOT NULL DEFAULT 0,
  KEY ix_sub_work (work_id),
  CONSTRAINT fk_sub_work FOREIGN KEY (work_id) REFERENCES work (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS comments (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  work_id INT NOT NULL,
  body TEXT NOT NULL,
  mentions VARCHAR(1000) NOT NULL DEFAULT '',
  created_by VARCHAR(64) NOT NULL,
  created_at VARCHAR(19) NOT NULL,
  deleted TINYINT NOT NULL DEFAULT 0,
  KEY ix_cmt_work (work_id),
  CONSTRAINT fk_cmt_work FOREIGN KEY (work_id) REFERENCES work (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Riwayat alur pekerjaan: diajukan, disetujui, dikembalikan, ditahan, dilanjutkan
CREATE TABLE IF NOT EXISTS alur (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  work_id INT NOT NULL,
  aksi VARCHAR(300) NOT NULL,
  dari VARCHAR(64) NOT NULL DEFAULT '',
  ke VARCHAR(64) NOT NULL DEFAULT '',
  catatan TEXT DEFAULT (''),
  created_by VARCHAR(64) NOT NULL DEFAULT '',
  created_at VARCHAR(19) NOT NULL,
  KEY ix_alur_work (work_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS reviews (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  entity VARCHAR(40) NOT NULL,
  entity_id INT NOT NULL,
  decision VARCHAR(60) NOT NULL,
  comment TEXT DEFAULT (''),
  reviewer VARCHAR(64) NOT NULL,
  created_at VARCHAR(19) NOT NULL,
  KEY ix_rev_entity (entity, entity_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS kajian (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  nomor VARCHAR(300) NOT NULL DEFAULT '',
  judul VARCHAR(500) NOT NULL,
  jenis VARCHAR(300) NOT NULL DEFAULT '',
  unit_pemohon VARCHAR(300) NOT NULL DEFAULT '',
  tgl_permintaan VARCHAR(19) NOT NULL DEFAULT '',
  tgl_opini VARCHAR(19) NOT NULL DEFAULT '',
  pic VARCHAR(64) NOT NULL DEFAULT '',
  kesimpulan VARCHAR(60) NOT NULL DEFAULT 'Belum Ada',
  status VARCHAR(40) NOT NULL DEFAULT 'Draft',
  ringkasan TEXT DEFAULT (''),
  drive_url VARCHAR(1000) NOT NULL DEFAULT '',
  radar_ref VARCHAR(300) NOT NULL DEFAULT '',
  work_id INT NULL,
  created_by VARCHAR(64) NOT NULL DEFAULT '',
  created_at VARCHAR(19) NOT NULL,
  updated_at VARCHAR(19) NOT NULL,
  deleted TINYINT NOT NULL DEFAULT 0
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Tindak lanjut rekomendasi
CREATE TABLE IF NOT EXISTS rekom (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  sumber VARCHAR(300) NOT NULL,
  sumber_id INT NULL,
  uraian TEXT NOT NULL,
  unit_pj VARCHAR(300) NOT NULL DEFAULT '',
  pic VARCHAR(64) NOT NULL DEFAULT '',
  target_date VARCHAR(19) NOT NULL DEFAULT '',
  status VARCHAR(40) NOT NULL DEFAULT 'Terbuka',
  tindak_lanjut TEXT DEFAULT (''),
  bukti_url VARCHAR(1000) NOT NULL DEFAULT '',
  closed_at VARCHAR(19) NOT NULL DEFAULT '',
  created_by VARCHAR(64) NOT NULL DEFAULT '',
  created_at VARCHAR(19) NOT NULL,
  updated_at VARCHAR(19) NOT NULL,
  deleted TINYINT NOT NULL DEFAULT 0
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Area of Improvement Risk Maturity Index (AOI RMI) beserta prioritas tindak lanjut
CREATE TABLE IF NOT EXISTS aoi (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  tahun INT NOT NULL,
  dimensi VARCHAR(300) NOT NULL DEFAULT '',
  parameter VARCHAR(500) NOT NULL DEFAULT '',
  aoi TEXT NOT NULL,
  rencana_aksi TEXT DEFAULT (''),
  pic VARCHAR(64) NOT NULL DEFAULT '',
  unit_pj VARCHAR(300) NOT NULL DEFAULT '',
  target_date VARCHAR(19) NOT NULL DEFAULT '',
  skor_awal DOUBLE NULL,
  skor_target DOUBLE NULL,
  status VARCHAR(40) NOT NULL DEFAULT 'Terbuka',
  bukti_url VARCHAR(1000) NOT NULL DEFAULT '',
  catatan TEXT DEFAULT (''),
  no_ref INT NULL,
  jenis_tindakan VARCHAR(300) NOT NULL DEFAULT '',
  bukti_rencana TEXT DEFAULT (''),
  estimasi_minggu DOUBLE NULL,
  urgensi DOUBLE NULL,
  kemudahan DOUBLE NULL,
  alasan_kemudahan TEXT DEFAULT (''),
  skor_prioritas DOUBLE NULL,
  urutan INT NULL,
  kuadran VARCHAR(300) NOT NULL DEFAULT '',
  gelombang VARCHAR(300) NOT NULL DEFAULT '',
  created_by VARCHAR(64) NOT NULL DEFAULT '',
  created_at VARCHAR(19) NOT NULL,
  updated_at VARCHAR(19) NOT NULL,
  deleted TINYINT NOT NULL DEFAULT 0,
  KEY ix_aoi_tahun (tahun, urutan)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS docs (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(500) NOT NULL,
  document_type VARCHAR(300) NOT NULL,
  nomor VARCHAR(300) NOT NULL DEFAULT '',
  tgl_terbit VARCHAR(19) NOT NULL DEFAULT '',
  tgl_berlaku VARCHAR(19) NOT NULL DEFAULT '',
  status_berlaku VARCHAR(40) NOT NULL DEFAULT '-',
  drive_url VARCHAR(1000) NOT NULL DEFAULT '',
  keterangan TEXT DEFAULT (''),
  created_by VARCHAR(64) NOT NULL DEFAULT '',
  created_at VARCHAR(19) NOT NULL,
  updated_at VARCHAR(19) NOT NULL,
  deleted TINYINT NOT NULL DEFAULT 0
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Data lama fitur Kewajiban Regulasi (fiturnya sudah dihapus; tabel disimpan agar data impor tidak hilang)
CREATE TABLE IF NOT EXISTS kewajiban (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  document_id INT NULL,
  kewajiban TEXT NOT NULL,
  frekuensi VARCHAR(40) NOT NULL,
  next_due VARCHAR(19) NOT NULL,
  pic VARCHAR(64) NOT NULL DEFAULT '',
  status VARCHAR(40) NOT NULL DEFAULT 'Aktif',
  last_done VARCHAR(19) NOT NULL DEFAULT '',
  catatan TEXT DEFAULT (''),
  bukti_url VARCHAR(1000) NOT NULL DEFAULT '',
  created_by VARCHAR(64) NOT NULL DEFAULT '',
  created_at VARCHAR(19) NOT NULL,
  updated_at VARCHAR(19) NOT NULL,
  deleted TINYINT NOT NULL DEFAULT 0
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Task tim
CREATE TABLE IF NOT EXISTS tasks (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  title VARCHAR(500) NOT NULL,
  body TEXT DEFAULT (''),
  due_date VARCHAR(19) NOT NULL DEFAULT '',
  assignee VARCHAR(64) NOT NULL DEFAULT '',
  visibility VARCHAR(20) NOT NULL DEFAULT 'pribadi',
  done TINYINT NOT NULL DEFAULT 0,
  done_at VARCHAR(19) NOT NULL DEFAULT '',
  created_by VARCHAR(64) NOT NULL,
  created_at VARCHAR(19) NOT NULL,
  updated_at VARCHAR(19) NOT NULL,
  deleted TINYINT NOT NULL DEFAULT 0
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS chat (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  from_user VARCHAR(64) NOT NULL,
  to_user VARCHAR(64) NOT NULL,
  body TEXT NOT NULL,
  created_at VARCHAR(19) NOT NULL,
  read_at VARCHAR(19) NOT NULL DEFAULT '',
  KEY ix_chat_pair (from_user, to_user)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS notif (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  username VARCHAR(64) NOT NULL,
  kind VARCHAR(40) NOT NULL DEFAULT 'info',
  title VARCHAR(500) NOT NULL,
  body TEXT DEFAULT (''),
  page VARCHAR(40) NOT NULL DEFAULT '',
  ref_id INT NULL,
  created_at VARCHAR(19) NOT NULL,
  read_at VARCHAR(19) NOT NULL DEFAULT '',
  KEY ix_notif_user (username, read_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Riwayat kalkulator risiko
CREATE TABLE IF NOT EXISTS kalkulasi (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  jenis VARCHAR(60) NOT NULL,
  judul VARCHAR(500) NOT NULL,
  input MEDIUMTEXT NULL,
  ringkasan TEXT DEFAULT (''),
  created_by VARCHAR(64) NOT NULL,
  created_at VARCHAR(19) NOT NULL,
  deleted TINYINT NOT NULL DEFAULT 0
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS audit (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  ts VARCHAR(19) NOT NULL,
  username VARCHAR(64) NOT NULL DEFAULT '',
  action VARCHAR(60) NOT NULL,
  entity VARCHAR(40) NOT NULL DEFAULT '',
  entity_id VARCHAR(40) NOT NULL DEFAULT '',
  changes TEXT DEFAULT (''),
  ip VARCHAR(64) NOT NULL DEFAULT '',
  KEY ix_audit_ts (ts)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS settings (
  `key` VARCHAR(100) NOT NULL PRIMARY KEY,
  value TEXT DEFAULT (''),
  keterangan TEXT DEFAULT ('')
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Penghitung pembatasan percobaan (login, reset password)
CREATE TABLE IF NOT EXISTS throttle (
  `key` VARCHAR(191) NOT NULL PRIMARY KEY,
  count INT NOT NULL DEFAULT 0,
  expires_at DOUBLE NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS reset_codes (
  username VARCHAR(64) NOT NULL PRIMARY KEY,
  code_hash VARCHAR(255) NOT NULL,
  tries INT NOT NULL DEFAULT 0,
  expires_at DOUBLE NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS presence (
  username VARCHAR(64) NOT NULL PRIMARY KEY,
  seen_at DOUBLE NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Penyimpanan file (Google Drive / lokal)
CREATE TABLE IF NOT EXISTS drive_folders (
  `key` VARCHAR(191) NOT NULL PRIMARY KEY,
  folder_id VARCHAR(255) NOT NULL,
  updated_at VARCHAR(19) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS upload_batch (
  token VARCHAR(100) NOT NULL PRIMARY KEY,
  username VARCHAR(64) NOT NULL,
  fitur VARCHAR(60) NOT NULL,
  folder_ref VARCHAR(1000) NOT NULL,
  folder_name VARCHAR(500) NOT NULL,
  store VARCHAR(20) NOT NULL,
  created_at VARCHAR(19) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
