"""Fitur yang menyusul versi Apps Script: Tahan/Lanjutkan pekerjaan dan impor Area of Improvement Risk Maturity Index."""
import io
import json
import os
import re

import pytest

from workhub.db import q, q1, today, update
from workhub.helpers import add_days

SAMPLE = os.environ.get('AOI_SAMPLE', '/mnt/user-data/uploads/99c8f056-Pemetaan_AOI_2025.xlsx')


def _wid(app, title):
    with app.app_context():
        return q1('SELECT id FROM work WHERE title = ?', (title,))['id']


def test_tahan_dan_lanjutkan(login, app):
    s = login('staf1')
    with app.app_context():
        t = today()
    s.post('/pekerjaan/baru', {'title': 'Laporan triwulan', 'category': 'Pekerjaan Lainnya', 'deadline': add_days(t, -2), 'status': 'Dalam Proses'})
    wid = _wid(app, 'Laporan triwulan')
    assert 'Laporan triwulan' in s.get('/pekerjaan/?st=_late').get_data(as_text=True)

    # alasan wajib
    s.post(f'/pekerjaan/{wid}/tahan', {'alasan': 'abc'})
    with app.app_context():
        assert q1('SELECT status FROM work WHERE id = ?', (wid,))['status'] == 'Dalam Proses'
    s.post(f'/pekerjaan/{wid}/tahan', {'alasan': 'Menunggu data dari unit'})
    with app.app_context():
        w = q1('SELECT * FROM work WHERE id = ?', (wid,))
        assert (w['status'], w['hold_prev'], w['hold_since']) == ('Ditahan', 'Dalam Proses', t)
    # tidak lagi dihitung terlambat, muncul di chip Ditahan
    assert 'Laporan triwulan' not in s.get('/pekerjaan/?st=_late').get_data(as_text=True)
    assert 'Laporan triwulan' in s.get('/pekerjaan/?st=Ditahan').get_data(as_text=True)
    assert 'Menunggu data dari unit' in s.get(f'/pekerjaan/{wid}').get_data(as_text=True)
    # status & tenggat tidak bisa diubah lewat jalur biasa selama ditahan
    s.post(f'/pekerjaan/{wid}/status', {'status': 'Dalam Proses'})
    with app.app_context():
        assert q1('SELECT status FROM work WHERE id = ?', (wid,))['status'] == 'Ditahan'

    # ditahan 3 hari: tenggat digeser 3 hari saat dilanjutkan
    with app.app_context():
        update('work', wid, {'hold_since': add_days(t, -3)}, None, log=False)
    s.post(f'/pekerjaan/{wid}/lanjutkan', {'catatan': 'Data sudah masuk'})
    with app.app_context():
        w = q1('SELECT * FROM work WHERE id = ?', (wid,))
        assert w['status'] == 'Dalam Proses'
        assert w['deadline'] == add_days(t, 1) and w['deadline_awal'] == add_days(t, -2) and w['hold_days'] == 3
        aksi = [a['aksi'] for a in q('SELECT aksi FROM alur WHERE work_id = ? ORDER BY id', (wid,))]
        assert aksi[-2:] == ['Ditahan', 'Dilanjutkan']


def test_review_tidak_bisa_ditahan_dan_orang_lain_dilarang(login, app):
    s = login('staf1')
    s.post('/pekerjaan/baru', {'title': 'W hold', 'category': 'Pekerjaan Lainnya', 'pic': 'staf1'})
    wid = _wid(app, 'W hold')
    o = login('staf2')
    o.post(f'/pekerjaan/{wid}/tahan', {'alasan': 'bukan milik saya'})
    with app.app_context():
        assert q1('SELECT status FROM work WHERE id = ?', (wid,))['status'] == 'Belum Dimulai'
    s.post(f'/pekerjaan/{wid}/ajukan', {'reviewer': 'mgr', 'progress': '90'})
    s.post(f'/pekerjaan/{wid}/tahan', {'alasan': 'coba tahan saat review'})
    with app.app_context():
        assert q1('SELECT status FROM work WHERE id = ?', (wid,))['status'] == 'Menunggu Review'


def test_dashboard_kartu_tindak_lanjut_rmi(login, app):
    m = login('mgr')
    html = m.get('/dashboard').get_data(as_text=True)
    assert 'Tindak lanjut RMI yang telah dikerjakan' in html
    assert 'Rekomendasi terbuka' not in html and 'Kewajiban regulasi' not in html
    assert 'Area of Improvement Risk Maturity Index' in html   # nama menu tidak disingkat
    assert m.get('/kewajiban').status_code == 404


def test_template_aoi_bisa_diunduh_dan_dibaca(login, app):
    from openpyxl import load_workbook
    m = login('mgr')
    r = m.get('/aoi/template.xlsx')
    assert r.status_code == 200 and r.data[:2] == b'PK'
    wb = load_workbook(io.BytesIO(r.data))
    assert wb.sheetnames == ['Pemetaan', 'Pengaturan', 'Petunjuk']
    ws = wb['Pemetaan']
    assert ws['F4'].value == 'Rekomendasi (dari laporan)' and str(ws['L5'].value).startswith('=IF(')
    # isi dua baris lalu impor (rumus tidak dihitung openpyxl, jadi Workhub yang menghitung)
    ws['A5'], ws['B5'], ws['D5'], ws['E5'], ws['F5'], ws['M5'] = 1, 2025, 'Param A', 1, 'Rek A', 5
    ws['A6'], ws['B6'], ws['D6'], ws['E6'], ws['F6'], ws['M6'] = 2, 2025, 'Param B', 4, 'Rek B', 2
    buf = io.BytesIO()
    wb.save(buf)
    r = m.post('/aoi/impor', {'file': (io.BytesIO(buf.getvalue()), 'isi.xlsx'), 'mode': 'skip', 'pic': 'mgr'}, content_type='multipart/form-data')
    html = r.get_data(as_text=True)
    assert 'Impor 2 AOI' in html
    payload = re.search(r'name="payload" value="([^"]+)"', html).group(1)
    import html as H
    rows = json.loads(H.unescape(payload))
    r = m.post('/aoi/impor/simpan', {'payload': json.dumps(rows), 'mode': 'skip', 'file': 'isi.xlsx'})
    assert r.status_code == 302
    with app.app_context():
        a = {x['parameter']: x for x in q('SELECT * FROM aoi WHERE deleted = 0')}
        assert a['Param A']['urgensi'] == 5 and a['Param A']['skor_prioritas'] == 5 and a['Param A']['urutan'] == 1
        assert a['Param A']['kuadran'].startswith('1.') and a['Param A']['gelombang'] == 'Gelombang 1 (0-3 bulan)'
        assert a['Param B']['kuadran'].startswith('4.') and a['Param B']['urutan'] == 2


@pytest.mark.skipif(not os.path.exists(SAMPLE), reason='file contoh pemetaan AOI 2025 tidak tersedia')
def test_impor_pemetaan_aoi_2025(login, app):
    from openpyxl import load_workbook
    s = login('staf1')
    data = open(SAMPLE, 'rb').read()
    r = s.post('/aoi/impor', {'file': (io.BytesIO(data), 'Pemetaan_AOI_2025.xlsx'), 'mode': 'skip', 'pic': 'staf1', 'target_dari': '1', 'mulai': '2026-01-05'},
               content_type='multipart/form-data')
    html = r.get_data(as_text=True)
    assert 'Impor 42 AOI' in html
    import html as H
    payload = H.unescape(re.search(r'name="payload" value="([^"]+)"', html).group(1))
    assert s.post('/aoi/impor/simpan', {'payload': payload, 'mode': 'skip', 'file': 'x'}).status_code == 302
    src = load_workbook(SAMPLE, data_only=True).active
    with app.app_context():
        got = {x['no_ref']: x for x in q('SELECT * FROM aoi WHERE deleted = 0')}
        assert len(got) == 42 and all(x['tahun'] == 2025 for x in got.values())
        for row in src.iter_rows(min_row=5, values_only=True):
            if not row[0]:
                continue
            x = got[int(row[0])]
            assert (x['urutan'], x['kuadran'], x['gelombang']) == (int(row[14]), row[15], row[16])
            assert abs(x['skor_prioritas'] - float(row[13])) < 1e-9
        assert got[30]['target_date'] == '2026-04-05' and got[30]['status'] == 'Terbuka'
    # impor ulang: semua dilewati
    s.post('/aoi/impor/simpan', {'payload': payload, 'mode': 'skip', 'file': 'x'})
    with app.app_context():
        assert q1('SELECT COUNT(*) n FROM aoi WHERE deleted = 0')['n'] == 42
    page = s.get('/aoi?yr=2025').get_data(as_text=True)
    assert 'Penilaian 2025: 0 dari 42 AOI selesai' in page and 'Unduh template' in page and 'Impor Excel' in page


def test_terjemahan_sql_mysql():
    from workhub.db import translate
    assert translate('SELECT value FROM settings WHERE key = ?') == 'SELECT value FROM settings WHERE `key` = %s'
    assert translate('INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)') == 'INSERT IGNORE INTO settings(`key`, value) VALUES (%s, %s)'
    assert translate('INSERT OR REPLACE INTO presence(username, seen_at) VALUES (?, ?)') == 'REPLACE INTO presence(username, seen_at) VALUES (%s, %s)'
    assert translate("INSERT INTO drive_folders(key, folder_id) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET folder_id = excluded.folder_id") == \
        'INSERT INTO drive_folders(`key`, folder_id) VALUES (%s, %s) ON DUPLICATE KEY UPDATE folder_id = VALUES(folder_id)'
    assert translate("SELECT * FROM t WHERE a LIKE ? AND b = 'x?y' AND c = '5%'") == "SELECT * FROM t WHERE a LIKE %s AND b = 'x?y' AND c = '5%%'"
    assert translate('SELECT monkey, keyword FROM t') == 'SELECT monkey, keyword FROM t'
