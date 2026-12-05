import os

from openpyxl import Workbook

from workhub.db import q, q1
from workhub.security import legacy_gas_hash
from tests.conftest import Client


def _xlsx(path):
    wb = Workbook()
    ws = wb.active; ws.title = 'Users'
    ws.append(['id', 'username', 'full_name', 'jabatan', 'email', 'role', 'unit_id', 'password_hash', 'salt', 'must_change', 'is_active', 'last_login', 'created_at', 'updated_at', 'photo'])
    ws.append([1, 'Yohana', 'Yohana Carla Theresia', 'Staf MR', 'y@x.co', 'staf', '', legacy_gas_hash('Lama12345', 's1'), 's1', 0, 1, '', '2026-11-01 08:00:00', '2026-11-01 08:00:00', ''])
    ws.append([2, 'unit1', 'PIC Unit', '', '', 'pic_unit', 3, 'x', 'y', 0, 1, '', '', '', ''])
    k = wb.create_sheet('Kajian')
    k.append(['id', 'nomor', 'judul', 'jenis', 'unit_pemohon', 'tgl_permintaan', 'tgl_opini', 'pic', 'kesimpulan', 'status', 'ringkasan', 'drive_url', 'radar_ref', 'work_id', 'created_by', 'created_at', 'updated_at', 'deleted'])
    k.append([151, '', 'Kajian El Nino & La Nina', 'Lainnya', '', '', '2026-11-30', 'yohana', 'Layak', 'Final', '', 'https://drive.google.com/drive/folders/abc', '', '', 'yohana', '2026-11-30 10:00:00', '2026-11-30 10:00:00', 0])
    s = wb.create_sheet('Pengaturan'); s.append(['key', 'value', 'keterangan']); s.append(['NAMA_PERUSAHAAN', 'PT Uji', ''])
    wb.save(path)


def test_impor_sheet_dan_login_lama(app, tmp_path):
    path = str(tmp_path / 'wh.xlsx'); _xlsx(path)
    from workhub.impor import import_workbook
    with app.app_context():
        rep = import_workbook(path, overwrite=True, echo=lambda *a: None)
        assert ('Users', 'users', 1, 1) in rep
        k = q1('SELECT * FROM kajian WHERE id = 151')
        assert k['judul'] == 'Kajian El Nino & La Nina' and k['drive_url'].endswith('/abc')
        assert q1("SELECT value FROM settings WHERE key = 'NAMA_PERUSAHAAN'")['value'] == 'PT Uji'
    c = Client(app.test_client())
    assert c.login('yohana', 'salah').status_code == 200
    assert c.login('yohana', 'Lama12345').status_code == 302
    with app.app_context():
        assert q1("SELECT password_hash FROM users WHERE username = 'yohana'")['password_hash'].startswith('scrypt:')
    c2 = Client(app.test_client())
    assert c2.login('yohana', 'Lama12345').status_code == 302
