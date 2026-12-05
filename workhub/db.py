"""Akses database (SQLite atau MySQL/MariaDB) + helper CRUD dengan audit.

Pilih database lewat pengaturan:
  WORKHUB_DB_URL kosong          -> SQLite di WORKHUB_DB (bawaan instance/workhub.sqlite3)
  WORKHUB_DB_URL=mysql://user:password@host:3306/workhub  -> MySQL 8.0.13+ atau MariaDB 10.3+

Kode aplikasi tetap menulis SQL gaya SQLite (placeholder ?). Untuk MySQL, perintah
diterjemahkan otomatis: ? -> %s, INSERT OR IGNORE -> INSERT IGNORE, INSERT OR REPLACE
-> REPLACE, ON CONFLICT ... DO UPDATE -> ON DUPLICATE KEY UPDATE, dan kolom `key`.
"""
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from urllib.parse import parse_qs, unquote, urlparse

from flask import current_app, g, has_request_context, request


# ---------------------------------------------------------------- koneksi
def db_url():
    return (current_app.config.get('DB_URL') or '').strip()


def is_mysql():
    return db_url().lower().startswith(('mysql://', 'mysql+pymysql://', 'mariadb://'))


def mysql_params(url):
    """Ubah mysql://user:pass@host:port/db?charset=utf8mb4 menjadi argumen PyMySQL."""
    u = urlparse(url)
    if not u.path.strip('/'):
        raise RuntimeError('Nama database belum ada di WORKHUB_DB_URL, contoh: mysql://workhub:rahasia@localhost:3306/workhub')
    p = dict(host=u.hostname or 'localhost', port=u.port or 3306, user=unquote(u.username or ''),
             password=unquote(u.password or ''), database=u.path.strip('/'), charset='utf8mb4')
    qs = {k: v[-1] for k, v in parse_qs(u.query).items()}
    if qs.get('unix_socket'):
        p['unix_socket'] = qs['unix_socket']
    if qs.get('ssl', '').lower() in ('1', 'true', 'ya'):
        p['ssl'] = {'ca': qs['ssl_ca']} if qs.get('ssl_ca') else {}
    return p


class _MyCursor:
    def __init__(self, cur):
        self._c = cur

    @property
    def lastrowid(self):
        return self._c.lastrowid

    @property
    def rowcount(self):
        return self._c.rowcount

    def fetchone(self):
        return _clean_row(self._c.fetchone())

    def fetchall(self):
        return [_clean_row(r) for r in self._c.fetchall()]


class _MyConn:
    """Pembungkus PyMySQL dengan antarmuka mirip sqlite3 (execute/commit/close)."""

    def __init__(self, url):
        import pymysql
        import pymysql.cursors
        off = current_app.config.get('TIMEZONE_OFFSET_HOURS', 7)
        self._db = pymysql.connect(**mysql_params(url), cursorclass=pymysql.cursors.DictCursor, autocommit=False,
                                   init_command=f"SET time_zone = '{'+' if off >= 0 else '-'}{abs(int(off)):02d}:00'")

    def execute(self, sql, args=()):
        cur = self._db.cursor()
        cur.execute(translate(sql), tuple(args or ()))
        return _MyCursor(cur)

    def executemany(self, sql, seq):
        cur = self._db.cursor()
        cur.executemany(translate(sql), [tuple(a) for a in seq])
        return _MyCursor(cur)

    def commit(self):
        self._db.commit()

    def rollback(self):
        self._db.rollback()

    def close(self):
        try:
            self._db.close()
        except Exception:
            pass


def _clean_row(r):
    """SUM/AVG di MySQL menghasilkan Decimal; samakan dengan SQLite (int/float)."""
    if r is None:
        return None
    for k, v in r.items():
        if isinstance(v, Decimal):
            r[k] = int(v) if v == v.to_integral_value() else float(v)
        elif isinstance(v, (bytes, bytearray)):
            r[k] = v.decode('utf-8', 'replace')
    return r


_TR_CACHE = {}
_RE_CONFLICT = re.compile(r'ON\s+CONFLICT\s*\([^)]*\)\s*DO\s+UPDATE\s+SET\s+(.*)$', re.I | re.S)


def translate(sql):
    """Terjemahkan SQL gaya SQLite ke MySQL (hasilnya disimpan di cache)."""
    hit = _TR_CACHE.get(sql)
    if hit is not None:
        return hit
    s = sql
    s = re.sub(r'\bINSERT\s+OR\s+IGNORE\b', 'INSERT IGNORE', s, flags=re.I)
    s = re.sub(r'\bINSERT\s+OR\s+REPLACE\b', 'REPLACE', s, flags=re.I)
    m = _RE_CONFLICT.search(s)
    if m:
        sets = re.sub(r'\bexcluded\.(\w+)', r'VALUES(\1)', m.group(1), flags=re.I)
        s = s[:m.start()] + 'ON DUPLICATE KEY UPDATE ' + sets
    # placeholder dan nama kolom `key` (kata khusus di MySQL); teks dalam tanda kutip tidak diubah
    out, i, n = [], 0, len(s)
    while i < n:
        ch = s[i]
        if ch in ("'", '"'):
            j = i + 1
            while j < n and not (s[j] == ch and (j + 1 >= n or s[j + 1] != ch)):
                j += 2 if s[j] == ch else 1
            out.append(s[i:j + 1].replace('%', '%%'))
            i = j + 1
        elif ch == '?':
            out.append('%s')
            i += 1
        elif ch == '%':
            out.append('%%')
            i += 1
        elif ch == '`':
            j = s.index('`', i + 1)
            out.append(s[i:j + 1])
            i = j + 1
        elif s.startswith('key', i) and (i == 0 or not (s[i - 1].isalnum() or s[i - 1] in '_.')) and \
                (i + 3 >= n or not (s[i + 3].isalnum() or s[i + 3] == '_')):
            out.append('`key`')
            i += 3
        else:
            out.append(ch)
            i += 1
    res = ''.join(out)
    if len(_TR_CACHE) < 2000:
        _TR_CACHE[sql] = res
    return res


def get_db():
    if 'db' not in g:
        if is_mysql():
            g.db = _MyConn(db_url())
        else:
            g.db = sqlite3.connect(current_app.config['DATABASE'], timeout=15, detect_types=0)
            g.db.row_factory = sqlite3.Row
            g.db.execute('PRAGMA foreign_keys = ON')
            g.db.execute('PRAGMA journal_mode = WAL')
    return g.db


def close_db(_e=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def _split_sql(text):
    """Pisahkan skrip menjadi perintah (tanda ; di akhir baris), abaikan komentar --."""
    lines = [ln for ln in text.splitlines() if not ln.strip().startswith('--')]
    return [p.strip() for p in re.split(r';\s*(?:\n|$)', '\n'.join(lines)) if p.strip()]


def init_db():
    db = get_db()
    if is_mysql():
        with current_app.open_resource('schema_mysql.sql') as f:
            for stmt in _split_sql(f.read().decode('utf-8')):
                db._db.cursor().execute(stmt)   # skema ditulis langsung dalam dialek MySQL
    else:
        with current_app.open_resource('schema.sql') as f:
            db.executescript(f.read().decode('utf-8'))
    _migrate(db)
    from .constants import DEFAULT_SETTINGS
    for k, v, ket in DEFAULT_SETTINGS:
        db.execute('INSERT OR IGNORE INTO settings(key, value, keterangan) VALUES (?, ?, ?)', (k, v, ket))
    db.commit()


# kolom yang ditambahkan setelah rilis pertama (database lama ikut diperbarui saat init-db)
MIGRATIONS = [('kewajiban', 'bukti_url', "TEXT DEFAULT ''")] + [
    # fitur Tahan/Lanjutkan pekerjaan
    ('work', 'hold_since', "TEXT DEFAULT ''"), ('work', 'hold_reason', "TEXT DEFAULT ''"), ('work', 'hold_prev', "TEXT DEFAULT ''"),
    ('work', 'hold_days', 'INTEGER DEFAULT 0'), ('work', 'deadline_awal', "TEXT DEFAULT ''"),
    # prioritas tindak lanjut AOI (Area of Improvement Risk Maturity Index)
    ('aoi', 'no_ref', 'INTEGER'), ('aoi', 'jenis_tindakan', "TEXT DEFAULT ''"), ('aoi', 'bukti_rencana', "TEXT DEFAULT ''"),
    ('aoi', 'estimasi_minggu', 'REAL'), ('aoi', 'urgensi', 'REAL'), ('aoi', 'kemudahan', 'REAL'), ('aoi', 'alasan_kemudahan', "TEXT DEFAULT ''"),
    ('aoi', 'skor_prioritas', 'REAL'), ('aoi', 'urutan', 'INTEGER'), ('aoi', 'kuadran', "TEXT DEFAULT ''"), ('aoi', 'gelombang', "TEXT DEFAULT ''"),
]


def _mysql_decl(decl):
    return (decl.replace("TEXT DEFAULT ''", "TEXT DEFAULT ('')").replace('INTEGER', 'INT').replace('REAL', 'DOUBLE'))


def _migrate(db):
    _COLS.clear()
    for table, col, decl in MIGRATIONS:
        if col not in table_columns(table):
            if is_mysql():
                db.execute(f'ALTER TABLE {table} ADD COLUMN {col} {_mysql_decl(decl)}')
            else:
                db.execute(f'ALTER TABLE {table} ADD COLUMN {col} {decl}')
            _COLS.pop(table, None)


_COLS = {}
_NUMERIC = ('INT', 'DOUBLE', 'REAL', 'FLOAT', 'DECIMAL', 'TINYINT', 'BIGINT', 'SMALLINT', 'NUMERIC')


def table_columns(table):
    """{kolom: {'type', 'notnull', 'default'}} untuk SQLite maupun MySQL (disimpan di cache per proses)."""
    key = (db_url() or current_app.config.get('DATABASE'), table)
    if key in _COLS:
        return _COLS[key]
    db = get_db()
    if is_mysql():
        rows = db.execute('SELECT COLUMN_NAME c, DATA_TYPE t, IS_NULLABLE n, COLUMN_DEFAULT d FROM information_schema.COLUMNS '
                          'WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = ? ORDER BY ORDINAL_POSITION', (table,)).fetchall()
        info = {r['c']: {'type': (r['t'] or '').upper(), 'notnull': r['n'] == 'NO', 'default': r['d']} for r in rows}
    else:
        info = {r[1]: {'type': (r[2] or '').upper(), 'notnull': bool(r[3]), 'default': r[4]}
                for r in db.execute(f'PRAGMA table_info({table})').fetchall()}
    if info:
        _COLS[key] = info
    return info


def set_foreign_keys(on):
    get_db().execute(('SET FOREIGN_KEY_CHECKS = ' if is_mysql() else 'PRAGMA foreign_keys = ') + ('1' if on else '0'))


def _fix_values(table, data):
    """MySQL menolak '' untuk kolom angka; ubah menjadi NULL seperti perilaku kolom kosong di SQLite."""
    if not is_mysql():
        return data
    cols = table_columns(table)
    return {k: (None if v == '' and any(t in cols.get(k, {}).get('type', '') for t in _NUMERIC) else v) for k, v in data.items()}


# ---------- waktu (WIB) ----------
def _tz():
    return timezone(timedelta(hours=current_app.config.get('TIMEZONE_OFFSET_HOURS', 7)))


def now():
    return datetime.now(_tz()).strftime('%Y-%m-%d %H:%M:%S')


def today():
    return datetime.now(_tz()).strftime('%Y-%m-%d')


# ---------- query ----------
def q(sql, args=()):
    return [dict(r) for r in get_db().execute(sql, args).fetchall()]


def q1(sql, args=()):
    r = get_db().execute(sql, args).fetchone()
    return dict(r) if r else None


def execute(sql, args=(), commit=True):
    cur = get_db().execute(sql, args)
    if commit:
        get_db().commit()
    return cur


def _cols(table):
    return list(table_columns(table))


def insert(table, data, user=None, log=True):
    data = dict(data)
    cols = _cols(table)
    ts = now()
    if 'created_at' in cols:
        data.setdefault('created_at', ts)
    if 'updated_at' in cols:
        data.setdefault('updated_at', ts)
    if 'created_by' in cols and user is not None:
        data.setdefault('created_by', user['username'])
    keys = [k for k in data if k in cols and k != 'id']
    data = _fix_values(table, data)
    cur = get_db().execute(
        f'INSERT INTO {table} ({",".join(keys)}) VALUES ({",".join("?" * len(keys))})', [data[k] for k in keys])
    get_db().commit()
    new_id = cur.lastrowid
    if log and table not in ('audit',):
        audit(user, 'tambah', table, new_id, {k: data[k] for k in keys if k not in ('password_hash', 'photo')})
    return find(table, new_id)


def update(table, rid, patch, user=None, log=True):
    before = find(table, rid)
    if not before:
        raise ValueError('Data tidak ditemukan.')
    cols = _cols(table)
    patch = {k: v for k, v in patch.items() if k in cols and k not in ('id', 'created_at', 'created_by')}
    if 'updated_at' in cols:
        patch['updated_at'] = now()
    if not patch:
        return before
    patch = _fix_values(table, patch)
    sets = ', '.join(f'{k} = ?' for k in patch)
    get_db().execute(f'UPDATE {table} SET {sets} WHERE id = ?', list(patch.values()) + [rid])
    get_db().commit()
    after = find(table, rid)
    if log:
        diff = {k: [before.get(k), after.get(k)] for k in patch
                if k not in ('updated_at', 'password_hash', 'photo', 'session_ver') and str(before.get(k)) != str(after.get(k))}
        if diff:
            audit(user, 'ubah', table, rid, diff)
    return after


def soft_delete(table, rid, user):
    rec = update(table, rid, {'deleted': 1}, user, log=False)
    audit(user, 'hapus', table, rid, {'ringkas': label_of(table, rec)})
    return rec


def find(table, rid):
    return q1(f'SELECT * FROM {table} WHERE id = ?', (rid,))


def label_of(table, r):
    for k in ('title', 'judul', 'name', 'kewajiban', 'aoi', 'uraian', 'username'):
        if r and r.get(k):
            return str(r[k])[:120]
    return f'#{r.get("id") if r else ""}'


def audit(user, action, entity='', entity_id='', changes=''):
    if not isinstance(changes, str):
        changes = json.dumps(changes, ensure_ascii=False, default=str)
    ip = ''
    if has_request_context():
        ip = (request.headers.get('X-Forwarded-For') or request.remote_addr or '').split(',')[0].strip()
    get_db().execute(
        'INSERT INTO audit (ts, username, action, entity, entity_id, changes, ip) VALUES (?,?,?,?,?,?,?)',
        (now(), user['username'] if user else 'sistem', action, entity, str(entity_id), changes[:4000], ip))
    get_db().commit()


def setting(key, default=''):
    r = q1('SELECT value FROM settings WHERE key = ?', (key,))
    return r['value'] if r else default
