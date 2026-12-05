"""Pindahkan seluruh data Workhub dari file SQLite ke MySQL/MariaDB (perintah: flask --app wsgi pindah-ke-mysql)."""
import sqlite3

from .db import get_db, q1, set_foreign_keys, table_columns

# urutan tabel: induk dulu (work sebelum subtasks/comments)
TABLES = ['users', 'settings', 'work', 'subtasks', 'comments', 'alur', 'reviews', 'kajian', 'rekom', 'aoi', 'docs',
          'kewajiban', 'tasks', 'chat', 'notif', 'kalkulasi', 'audit', 'throttle', 'reset_codes', 'presence',
          'drive_folders', 'upload_batch']
TEXTUAL = ('TEXT', 'CHAR')


def sqlite_to_mysql(path, overwrite=False, echo=print):
    src = sqlite3.connect(path)
    src.row_factory = sqlite3.Row
    have = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    if 'users' not in have:
        raise ValueError('File ini bukan database Workhub (tabel users tidak ada).')
    db = get_db()
    tables = [t for t in TABLES if t in have]
    if not overwrite:
        isi = [t for t in tables if t != 'settings' and q1(f'SELECT COUNT(*) n FROM {t}')['n']]
        if isi:
            raise ValueError('Database MySQL sudah berisi data di tabel: ' + ', '.join(isi) + '. Jalankan ulang dengan --timpa untuk mengganti.')
    set_foreign_keys(False)
    total = 0
    try:
        for t in tables:
            dst_cols = table_columns(t)
            rows = src.execute(f'SELECT * FROM {t}').fetchall()
            if overwrite or t == 'settings':
                db.execute(f'DELETE FROM {t}')
            if not rows:
                echo(f'{t:<14} 0 baris')
                continue
            cols = [c for c in rows[0].keys() if c in dst_cols]
            sql = f'INSERT INTO {t} ({",".join(cols)}) VALUES ({",".join("?" * len(cols))})'
            batch = []
            for r in rows:
                vals = []
                for c in cols:
                    v = r[c]
                    textual = any(x in dst_cols[c]['type'] for x in TEXTUAL)
                    if v == '' and not textual:
                        v = None          # kolom angka kosong
                    elif v is None and textual and dst_cols[c]['notnull']:
                        v = ''
                    elif textual and v is not None and not isinstance(v, str):
                        v = str(v)
                    vals.append(v)
                batch.append(vals)
            for i in range(0, len(batch), 500):
                db.executemany(sql, batch[i:i + 500])
            total += len(batch)
            echo(f'{t:<14} {len(batch)} baris')
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        set_foreign_keys(True)
        src.close()
    echo(f'Total {total} baris disalin.')
    return total
