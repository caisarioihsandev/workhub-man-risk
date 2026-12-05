PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  full_name TEXT NOT NULL,
  jabatan TEXT DEFAULT '',
  email TEXT DEFAULT '',
  role TEXT NOT NULL,
  password_hash TEXT NOT NULL,
  session_ver INTEGER NOT NULL DEFAULT 1,
  must_change INTEGER NOT NULL DEFAULT 1,
  is_active INTEGER NOT NULL DEFAULT 1,
  photo TEXT DEFAULT '',
  last_login TEXT DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS work (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  category TEXT NOT NULL,
  pic TEXT DEFAULT '',
  assignees TEXT DEFAULT '',
  priority TEXT DEFAULT 'Sedang',
  status TEXT DEFAULT 'Belum Dimulai',
  progress INTEGER DEFAULT 0,
  start_date TEXT DEFAULT '',
  deadline TEXT DEFAULT '',
  completed_at TEXT DEFAULT '',
  drive_url TEXT DEFAULT '',
  notes TEXT DEFAULT '',
  radar_ref TEXT DEFAULT '',
  pelaksana TEXT DEFAULT '',
  pemberi_tugas TEXT DEFAULT '',
  ulang TEXT DEFAULT 'Tidak',
  ulang_dari INTEGER,
  ulang_next INTEGER,
  hold_since TEXT DEFAULT '', hold_reason TEXT DEFAULT '', hold_prev TEXT DEFAULT '', hold_days INTEGER DEFAULT 0, deadline_awal TEXT DEFAULT '',
  created_by TEXT DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  deleted INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_work_pic ON work(pic);
CREATE INDEX IF NOT EXISTS ix_work_status ON work(status);

CREATE TABLE IF NOT EXISTS subtasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  work_id INTEGER NOT NULL REFERENCES work(id),
  title TEXT NOT NULL,
  done INTEGER NOT NULL DEFAULT 0,
  done_by TEXT DEFAULT '',
  done_at TEXT DEFAULT '',
  created_by TEXT DEFAULT '',
  created_at TEXT NOT NULL,
  deleted INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_sub_work ON subtasks(work_id);

CREATE TABLE IF NOT EXISTS comments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  work_id INTEGER NOT NULL REFERENCES work(id),
  body TEXT NOT NULL,
  mentions TEXT DEFAULT '',
  created_by TEXT NOT NULL,
  created_at TEXT NOT NULL,
  deleted INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_cmt_work ON comments(work_id);

CREATE TABLE IF NOT EXISTS alur (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  work_id INTEGER NOT NULL,
  aksi TEXT NOT NULL,
  dari TEXT DEFAULT '',
  ke TEXT DEFAULT '',
  catatan TEXT DEFAULT '',
  created_by TEXT DEFAULT '',
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_alur_work ON alur(work_id);

CREATE TABLE IF NOT EXISTS reviews (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  entity TEXT NOT NULL,
  entity_id INTEGER NOT NULL,
  decision TEXT NOT NULL,
  comment TEXT DEFAULT '',
  reviewer TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS kajian (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  nomor TEXT DEFAULT '', judul TEXT NOT NULL, jenis TEXT DEFAULT '', unit_pemohon TEXT DEFAULT '',
  tgl_permintaan TEXT DEFAULT '', tgl_opini TEXT DEFAULT '', pic TEXT DEFAULT '',
  kesimpulan TEXT DEFAULT 'Belum Ada', status TEXT DEFAULT 'Draft', ringkasan TEXT DEFAULT '',
  drive_url TEXT DEFAULT '', radar_ref TEXT DEFAULT '', work_id INTEGER,
  created_by TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL, deleted INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS rekom (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sumber TEXT NOT NULL, sumber_id INTEGER, uraian TEXT NOT NULL, unit_pj TEXT DEFAULT '', pic TEXT DEFAULT '',
  target_date TEXT DEFAULT '', status TEXT DEFAULT 'Terbuka', tindak_lanjut TEXT DEFAULT '', bukti_url TEXT DEFAULT '',
  closed_at TEXT DEFAULT '',
  created_by TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL, deleted INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS aoi (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tahun INTEGER NOT NULL, dimensi TEXT DEFAULT '', parameter TEXT DEFAULT '', aoi TEXT NOT NULL, rencana_aksi TEXT DEFAULT '',
  pic TEXT DEFAULT '', unit_pj TEXT DEFAULT '', target_date TEXT DEFAULT '', skor_awal REAL, skor_target REAL,
  status TEXT DEFAULT 'Terbuka', bukti_url TEXT DEFAULT '', catatan TEXT DEFAULT '',
  no_ref INTEGER, jenis_tindakan TEXT DEFAULT '', bukti_rencana TEXT DEFAULT '', estimasi_minggu REAL, urgensi REAL, kemudahan REAL,
  alasan_kemudahan TEXT DEFAULT '', skor_prioritas REAL, urutan INTEGER, kuadran TEXT DEFAULT '', gelombang TEXT DEFAULT '',
  created_by TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL, deleted INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS docs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL, document_type TEXT NOT NULL, nomor TEXT DEFAULT '', tgl_terbit TEXT DEFAULT '',
  tgl_berlaku TEXT DEFAULT '', status_berlaku TEXT DEFAULT '-', drive_url TEXT DEFAULT '', keterangan TEXT DEFAULT '',
  created_by TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL, deleted INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS kewajiban (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  document_id INTEGER, kewajiban TEXT NOT NULL, frekuensi TEXT NOT NULL, next_due TEXT NOT NULL,
  pic TEXT DEFAULT '', status TEXT DEFAULT 'Aktif', last_done TEXT DEFAULT '', catatan TEXT DEFAULT '', bukti_url TEXT DEFAULT '',
  created_by TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL, deleted INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS tasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL, body TEXT DEFAULT '', due_date TEXT DEFAULT '', assignee TEXT DEFAULT '',
  visibility TEXT DEFAULT 'pribadi', done INTEGER NOT NULL DEFAULT 0, done_at TEXT DEFAULT '',
  created_by TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, deleted INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS chat (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  from_user TEXT NOT NULL, to_user TEXT NOT NULL, body TEXT NOT NULL,
  created_at TEXT NOT NULL, read_at TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_chat_pair ON chat(from_user, to_user);

CREATE TABLE IF NOT EXISTS notif (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL, kind TEXT DEFAULT 'info', title TEXT NOT NULL, body TEXT DEFAULT '',
  page TEXT DEFAULT '', ref_id INTEGER, created_at TEXT NOT NULL, read_at TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_notif_user ON notif(username, read_at);

CREATE TABLE IF NOT EXISTS kalkulasi (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  jenis TEXT NOT NULL, judul TEXT NOT NULL, input TEXT DEFAULT '{}', ringkasan TEXT DEFAULT '',
  created_by TEXT NOT NULL, created_at TEXT NOT NULL, deleted INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, username TEXT DEFAULT '', action TEXT NOT NULL, entity TEXT DEFAULT '',
  entity_id TEXT DEFAULT '', changes TEXT DEFAULT '', ip TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS settings (
  key TEXT PRIMARY KEY, value TEXT DEFAULT '', keterangan TEXT DEFAULT ''
);

-- penghitung untuk pembatasan percobaan (login, reset password)
CREATE TABLE IF NOT EXISTS throttle (
  key TEXT PRIMARY KEY, count INTEGER NOT NULL DEFAULT 0, expires_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS reset_codes (
  username TEXT PRIMARY KEY, code_hash TEXT NOT NULL, tries INTEGER NOT NULL DEFAULT 0, expires_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS presence (
  username TEXT PRIMARY KEY, seen_at REAL NOT NULL
);

-- Penyimpanan file (Google Drive / lokal)
CREATE TABLE IF NOT EXISTS drive_folders (
  key TEXT PRIMARY KEY, folder_id TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS upload_batch (
  token TEXT PRIMARY KEY, username TEXT NOT NULL, fitur TEXT NOT NULL, folder_ref TEXT NOT NULL,
  folder_name TEXT NOT NULL, store TEXT NOT NULL, created_at TEXT NOT NULL
);
