"""Pindahkan data dari Workhub versi Google Apps Script (Google Sheet) ke database SQLite.

Cara pakai:
  1. Buka Google Sheet database Workhub, pilih File > Download > Microsoft Excel (.xlsx).
  2. Jalankan: flask --app wsgi impor-sheet "workhub.xlsx"
     Tambahkan --timpa bila database tujuan sudah berisi data dan ingin diganti.

Password pengguna ikut terbawa: pengguna masuk dengan password lama, lalu aplikasi
otomatis menggantinya ke format hash yang lebih kuat (scrypt) saat login pertama.
"""
from datetime import date, datetime, time

from .db import get_db, is_mysql, now, q1, set_foreign_keys, table_columns

# nama sheet di versi Apps Script -> tabel SQLite (urutan ini juga urutan impor)
SHEETS = [
    ('Users', 'users'), ('Pengaturan', 'settings'), ('Dokumen', 'docs'), ('Pekerjaan', 'work'),
    ('Subtugas', 'subtasks'), ('Komentar', 'comments'), ('Alur Pekerjaan', 'alur'), ('Review', 'reviews'),
    ('Kajian', 'kajian'), ('Rekomendasi', 'rekom'), ('AOI_RMI', 'aoi'), ('Kewajiban', 'kewajiban'),
    ('Task', 'tasks'), ('Obrolan', 'chat'), ('Notifikasi', 'notif'), ('Kalkulasi', 'kalkulasi'), ('AuditLog', 'audit'),
]
ROLES_OK = {'superadmin', 'manager', 'vp', 'staf', 'direksi'}


def _cell(v):
    if v is None:
        return ''
    if isinstance(v, datetime):
        return v.strftime('%Y-%m-%d') if v.time() == time(0, 0) else v.strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(v, date):
        return v.strftime('%Y-%m-%d')
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, str):
        return v.strip()
    return v


def _table_cols(db, table):
    return table_columns(table)


def import_workbook(path, overwrite=False, echo=print):
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    db = get_db()
    set_foreign_keys(False)
    found = [(s, t) for s, t in SHEETS if s in wb.sheetnames]
    if not found:
        raise ValueError('Tidak ada sheet Workhub yang dikenali di file ini. Pastikan file diunduh dari Google Sheet database Workhub.')
    if not overwrite:
        isi = [t for _, t in found if t not in ('settings',) and q1(f'SELECT COUNT(*) n FROM {t}')['n']]
        if isi:
            raise ValueError('Database tujuan sudah berisi data di tabel: ' + ', '.join(isi) + '. Jalankan ulang dengan --timpa untuk mengganti.')
    stamp = now()
    report = []
    for sheet, table in found:
        ws = wb[sheet]
        rows = ws.iter_rows(values_only=True)
        try:
            head = [str(h).strip() if h is not None else '' for h in next(rows)]
        except StopIteration:
            continue
        cols = _table_cols(db, table)
        if overwrite and table != 'settings':
            db.execute(f'DELETE FROM {table}')
        n, skip = 0, 0
        for raw in rows:
            rec = {h: _cell(v) for h, v in zip(head, raw) if h}
            if not any(str(v) for v in rec.values()):
                continue
            if table == 'users':
                if rec.get('role') not in ROLES_OK or not rec.get('username'):
                    skip += 1   # akun PIC Unit tidak dipakai di versi Flask
                    continue
                rec['username'] = str(rec['username']).lower()
                if rec.get('password_hash') and rec.get('salt'):
                    rec['password_hash'] = f"gas${rec['salt']}${rec['password_hash']}"
                else:
                    rec['password_hash'] = 'gas$-$-'   # tidak bisa login; minta admin reset password
                rec['full_name'] = rec.get('full_name') or rec['username']
            if table == 'settings':
                if not rec.get('key'):
                    continue
                db.execute('INSERT INTO settings(key, value, keterangan) VALUES (?, ?, ?) '
                           'ON CONFLICT(key) DO UPDATE SET value = excluded.value',
                           (rec['key'], str(rec.get('value', '')), str(rec.get('keterangan', ''))))
                n += 1
                continue
            data = {}
            for c, meta in cols.items():
                if c in rec and rec[c] != '':
                    data[c] = rec[c]
                elif meta['notnull'] and meta['default'] is None and c != 'id':
                    data[c] = stamp if c.endswith('_at') or c == 'ts' else ('' if any(t in meta['type'] for t in ('TEXT', 'CHAR')) else 0)
            if 'id' in data:
                try:
                    data['id'] = int(data['id'])
                except (TypeError, ValueError):
                    data.pop('id')
            if is_mysql():   # MySQL menolak '' untuk kolom angka
                data = {k: (None if v == '' and not any(t in cols[k]['type'] for t in ('TEXT', 'CHAR')) else v) for k, v in data.items()}
            keys = list(data)
            try:
                db.execute(f'INSERT OR REPLACE INTO {table} ({",".join(keys)}) VALUES ({",".join("?" * len(keys))})',
                           [data[k] for k in keys])
                n += 1
            except Exception as e:   # baris rusak dilewati, impor tetap jalan
                skip += 1
                echo(f'  ! {sheet} baris id={rec.get("id", "?")} dilewati: {e}')
        report.append((sheet, table, n, skip))
        echo(f'{sheet:<16} -> {table:<10} {n} baris' + (f', {skip} dilewati' if skip else ''))
    db.commit()
    set_foreign_keys(True)
    return report
