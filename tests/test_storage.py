import io
import json
import os

import pytest

from workhub import create_app
from workhub.db import init_db, insert, q1
from workhub.security import hash_password
from tests.conftest import Client


def _up(c, data):
    r = c.c.post('/api/unggah', data=data, headers={'X-CSRF-Token': c.csrf}, content_type='multipart/form-data')
    return r.status_code, json.loads(r.get_data(as_text=True))


def _folder(c, fitur, nama, jumlah):
    r = c.c.post('/api/unggah/folder', data={'fitur': fitur, 'nama': nama, 'jumlah': jumlah}, headers={'X-CSRF-Token': c.csrf})
    return json.loads(r.get_data(as_text=True))


def test_lokal_folder_per_fitur_dan_impor(login, app):
    s1 = login('staf1')
    code, r = _up(s1, {'file': (io.BytesIO(b'a'), 'Notulen rapat.pdf'), 'fitur': 'rekom'})
    assert code == 200 and r['fitur'] == 'Tindak Lanjut' and '/Tindak%20Lanjut/' in r['url']
    assert s1.get(r['url']).status_code == 200
    b = _folder(s1, 'kajian', 'Kajian Vendor 2026', 3)
    assert b['ok'] and b['url'].startswith('/files/folder/Kajian%20Risiko/')
    for rel in ['Kajian Vendor 2026/opini.pdf', 'Kajian Vendor 2026/Lampiran/data.xlsx', 'Kajian Vendor 2026/Lampiran/Foto/a.jpg']:
        code, r = _up(s1, {'file': (io.BytesIO(b'x'), rel.split('/')[-1]), 'batch': b['batch'], 'path': rel})
        assert code == 200, r
    base = os.path.join(app.config['UPLOAD_FOLDER'], 'Workhub MR - Dokumen', 'Kajian Risiko', 'Kajian Vendor 2026')
    assert os.path.isfile(os.path.join(base, 'Lampiran', 'Foto', 'a.jpg'))
    page = s1.get(b['url']).get_data(as_text=True)
    assert 'opini.pdf' in page and 'Lampiran' in page
    # impor kedua dengan nama sama tidak menimpa
    assert _folder(s1, 'kajian', 'Kajian Vendor 2026', 1)['name'] == 'Kajian Vendor 2026 (2)'
    # path traversal & batch milik orang lain ditolak
    code, r = _up(s1, {'file': (io.BytesIO(b'x'), 'x.pdf'), 'batch': b['batch'], 'path': '../../../evil.pdf'})
    assert not os.path.exists(os.path.join(app.config['UPLOAD_FOLDER'], 'evil.pdf'))
    s2 = login('staf2')
    code, r = _up(s2, {'file': (io.BytesIO(b'x'), 'x.pdf'), 'batch': b['batch'], 'path': 'K/x.pdf'})
    assert code == 502 and not r['ok']
    assert s1.get('/files/folder/..%2F..').status_code == 404
    # superadmin & direksi tidak bisa unggah
    assert _folder(login('admin'), 'kajian', 'x', 1)['ok'] is False


def test_unggah_dokumen_nama_panjang(login, app):
    staf = login('staf1')
    name = 'Laporan Monitoring dan Evaluasi Manajemen Risiko Desember 2026.pdf'
    code, uploaded = _up(staf, {'file': (io.BytesIO(b'dokumen'), name), 'fitur': 'docs'})
    assert code == 200, uploaded
    assert staf.get(uploaded['url']).data == b'dokumen'
    with app.app_context():
        event = q1("SELECT * FROM audit WHERE action = 'unggah' ORDER BY id DESC LIMIT 1")
        assert len(event['entity_id']) <= 40
        assert json.loads(event['changes'])['nama'] == uploaded['name']


class FakeDrive:
    store = {}

    def __init__(self):
        self.s = FakeDrive.store

    def find_folder(self, name, parent):
        for k, v in self.s.items():
            if v['folder'] and v['name'] == name and v['parent'] == parent:
                return k
        return None

    def exists(self, fid):
        return fid in self.s

    def create_folder(self, name, parent):
        fid = 'F%d' % (len(self.s) + 1)
        self.s[fid] = dict(name=name, parent=parent, folder=True)
        return fid

    def upload(self, stream, name, mime, parent, description=''):
        fid = 'D%d' % (len(self.s) + 1)
        self.s[fid] = dict(name=name, parent=parent, folder=False, data=stream.read())
        return fid, 'https://drive.google.com/file/d/%s/view' % fid

    def get(self, fid):
        if fid not in self.s:
            raise KeyError(fid)
        v = self.s[fid]
        return {'id': fid, 'name': v['name'], 'parents': [v['parent']] if v['parent'] else [],
                'mimeType': 'application/vnd.google-apps.folder' if v['folder'] else 'application/pdf',
                'size': str(len(v.get('data', b''))), 'modifiedTime': '2026-11-30T07:00:00Z', 'webViewLink': 'https://drive.google.com/file/d/%s/view' % fid}

    def children(self, fid, limit=500):
        return [self.get(k) for k, v in self.s.items() if v['parent'] == fid]

    def download(self, fid, mime):
        return self.s[fid]['data']


@pytest.fixture()
def drive_app(tmp_path):
    FakeDrive.store = {}
    app = create_app({'TESTING': True, 'SECRET_KEY': 'uji', 'DATABASE': str(tmp_path / 'd.sqlite3'), 'UPLOAD_FOLDER': str(tmp_path / 'up'),
                      'DRIVE_MODE': 'oauth', 'DRIVE_API_FACTORY': FakeDrive})
    with app.app_context():
        init_db()
        insert('users', dict(username='staf1', full_name='Staf', role='staf', password_hash=hash_password('Rahasia123'), must_change=0, is_active=1), None)
    return app


def _path(fid):
    s, out = FakeDrive.store, []
    while fid:
        out.append(s[fid]['name']); fid = s[fid]['parent']
    return '/'.join(reversed(out))


def test_drive_folder_per_fitur(drive_app):
    c = Client(drive_app.test_client()); c.login('staf1'); c.get('/dashboard')
    code, r = _up(c, {'file': (io.BytesIO(b'a'), 'bukti.pdf'), 'fitur': 'aoi'})
    assert code == 200 and r['url'].startswith('https://drive.google.com/file/d/')
    fid = r['url'].split('/d/')[1].split('/')[0]
    assert _path(fid).startswith('Workhub MR - Dokumen/AOI RMI/') and _path(fid).endswith(' bukti.pdf')
    b = _folder(c, 'kajian', 'Kajian Kredit', 2)
    assert b['url'].startswith('https://drive.google.com/drive/folders/')
    for rel in ['Kajian Kredit/a.pdf', 'Kajian Kredit/Sub/b.docx']:
        _up(c, {'file': (io.BytesIO(b'x'), rel.split('/')[-1]), 'batch': b['batch'], 'path': rel})
    paths = sorted(_path(k) for k, v in FakeDrive.store.items() if not v['folder'])
    assert 'Workhub MR - Dokumen/Kajian Risiko/Kajian Kredit/Sub/b.docx' in paths
    assert 'Workhub MR - Dokumen/Kajian Risiko/Kajian Kredit/a.pdf' in paths
    roots = [k for k, v in FakeDrive.store.items() if v['folder'] and v['parent'] is None]
    assert len(roots) == 1  # folder utama tidak dobel
    with drive_app.app_context():
        from workhub.storage import get_store
        get_store().setup()
    names = {v['name'] for v in FakeDrive.store.values() if v['folder'] and v['parent'] == roots[0]}
    assert names == {'Pekerjaan', 'Kajian Risiko', 'Tindak Lanjut', 'AOI RMI', 'Dokumen'}


def test_berkas_lokal_dan_kajian_api(login, app):
    m = login('mgr')
    b = _folder(m, 'kajian', 'El Nino', 2)
    for rel in ['El Nino/opini.pdf', 'El Nino/Lampiran/data.xlsx']:
        _up(m, {'file': (io.BytesIO(b'isi-' + rel.encode()), rel.split('/')[-1]), 'batch': b['batch'], 'path': rel})
    r = m.c.post('/api/kajian', data={'judul': 'Kajian El Nino', 'status': 'Final', 'kesimpulan': 'Layak', 'pic': 'mgr', 'drive_url': b['url']},
                 headers={'X-CSRF-Token': m.csrf})
    kid = json.loads(r.get_data(as_text=True))['id']
    s1 = login('staf1')
    r = s1.c.post('/api/kajian', data={'judul': 'X', 'status': 'Final'}, headers={'X-CSRF-Token': s1.csrf})
    assert r.status_code == 400  # staf tidak bisa langsung Final
    page = m.get('/kajian').get_data(as_text=True)
    assert 'data-berkas="/api/berkas/kajian/%d"' % kid in page and 'Unggah folder' in page
    assert m.get('/kajian/unggah').status_code == 200 and s1.get('/kajian/unggah').status_code == 200
    v = login('vp1')
    j = json.loads(v.get('/api/berkas/kajian/%d' % kid).get_data(as_text=True))
    assert [f['name'] for f in j['folders']] == ['Lampiran'] and [f['name'] for f in j['files']] == ['opini.pdf']
    j2 = json.loads(v.get('/api/berkas/kajian/%d?f=Lampiran' % kid).get_data(as_text=True))
    assert j2['path'][0]['name'] == 'Lampiran' and j2['files'][0]['name'] == 'data.xlsx'
    d = v.get(j2['files'][0]['download'])
    assert d.status_code == 200 and d.data == b'isi-El Nino/Lampiran/data.xlsx' and 'attachment' in d.headers['Content-Disposition']
    assert v.get('/api/berkas/kajian/%d/unduh?f=../../../etc/passwd' % kid).status_code == 404
    assert v.get('/api/berkas/kajian/%d?f=../..' % kid).status_code in (200, 404)
    with app.app_context():
        from workhub.db import update
        update('kajian', kid, {'drive_url': 'https://contoh.com/x'}, None, False)
    assert json.loads(v.get('/api/berkas/kajian/%d' % kid).get_data(as_text=True))['outside'] is True


def test_berkas_drive(drive_app):
    c = Client(drive_app.test_client()); c.login('staf1'); c.get('/dashboard')
    b = _folder(c, 'kajian', 'Kredit', 2)
    for rel in ['Kredit/a.pdf', 'Kredit/Sub/b.pdf']:
        _up(c, {'file': (io.BytesIO(b'z' + rel.encode()), rel.split('/')[-1]), 'batch': b['batch'], 'path': rel})
    with drive_app.app_context():
        from workhub.db import insert as ins
        kid = ins('kajian', {'judul': 'K', 'drive_url': b['url']}, None)['id']
        luar = FakeDrive().create_folder('Rahasia', None)
        rf = FakeDrive().upload(io.BytesIO(b's'), 'gaji.pdf', 'x', luar)[0]
    j = json.loads(c.get('/api/berkas/kajian/%d' % kid).get_data(as_text=True))
    assert [x['name'] for x in j['folders']] == ['Sub'] and j['files'][0]['name'] == 'a.pdf'
    sub = j['folders'][0]['id']
    j2 = json.loads(c.get('/api/berkas/kajian/%d?f=%s' % (kid, sub)).get_data(as_text=True))
    assert j2['files'][0]['name'] == 'b.pdf'
    assert c.get(j2['files'][0]['download']).data == b'zKredit/Sub/b.pdf'
    assert c.get('/api/berkas/kajian/%d?f=%s' % (kid, luar)).status_code == 404
    assert c.get('/api/berkas/kajian/%d/unduh?f=%s' % (kid, rf)).status_code == 404


def test_drive_memakai_folder_modul_dan_folder_pekerjaan(drive_app):
    from workhub.storage import FITUR, WORKHUB_DRIVE_FOLDERS, WORKHUB_DRIVE_ROOT, get_store

    drive_app.config['DRIVE_ROOT_ID'] = WORKHUB_DRIVE_ROOT
    FakeDrive.store[WORKHUB_DRIVE_ROOT] = dict(name='Workhub MR - Dokumen', folder=True, parent=None)
    for fitur, fid in WORKHUB_DRIVE_FOLDERS.items():
        FakeDrive.store[fid] = dict(name=FITUR[fitur], folder=True, parent=WORKHUB_DRIVE_ROOT)
    with drive_app.app_context():
        assert get_store().setup().endswith(WORKHUB_DRIVE_ROOT)
        own = insert('work', dict(title='Pekerjaan staf', category='Lainnya', pic='staf1'))
        other = insert('work', dict(title='Pekerjaan lain', category='Lainnya', pic='staf2'))
    c = Client(drive_app.test_client())
    assert c.login('staf1').status_code == 302
    c.get('/dashboard')
    folder_urls = []
    for name in ('uji.pdf', 'lampiran.pdf'):
        code, result = _up(c, {'file': (io.BytesIO(b'a'), name), 'fitur': 'pekerjaan', 'work_id': str(own['id'])})
        assert code == 200, result
        folder_urls.append(result['url'])
    assert folder_urls[0] == folder_urls[1]
    folder_id = folder_urls[0].rsplit('/', 1)[-1]
    assert _path(folder_id) == f"Workhub MR - Dokumen/Pekerjaan/Pekerjaan #{own['id']}"
    assert len([file for file in FakeDrive.store.values() if file['parent'] == folder_id]) == 2
    for work_id, expected in (('', 400), (str(other['id']), 403)):
        code, result = _up(c, {'file': (io.BytesIO(b'a'), 'uji.pdf'), 'fitur': 'pekerjaan', 'work_id': work_id})
        assert code == expected, result
