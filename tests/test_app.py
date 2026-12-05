import json

from workhub.db import q, q1


PAGES = ['/dashboard', '/task', '/pekerjaan/', '/pekerjaan/?view=kanban', '/pekerjaan/?view=kalender', '/pekerjaan/?view=beban',
         '/kajian', '/tindak-lanjut', '/aoi', '/aoi/impor', '/dokumen', '/kalkulator', '/akun/']


def test_semua_halaman_terbuka(login):
    c = login('mgr')
    for p in PAGES + ['/admin/pengguna', '/admin/pengaturan', '/admin/audit', '/kajian/baru', '/aoi/baru', '/pekerjaan/baru']:
        r = c.get(p)
        assert r.status_code == 200, p


def test_login_salah_dan_kunci(app):
    from tests.conftest import Client
    c = Client(app.test_client())
    for _ in range(5):
        c.login('staf1', 'salah123')
    r = c.login('staf1')
    assert 'Terlalu banyak' in r.get_data(as_text=True)


def test_csrf_wajib(login):
    c = login('staf1')
    r = c.c.post('/pekerjaan/baru', data={'title': 'x', 'category': 'Kajian Risiko'})
    assert r.status_code == 400


def test_alur_pekerjaan_lengkap(login, app):
    m, s1, s2, v, a = login('mgr'), login('staf1'), login('staf2'), login('vp1'), login('admin')
    m.post('/pekerjaan/baru', {'title': 'Laporan Bulanan', 'category': 'Laporan Monitoring Perusahaan', 'pic': 'staf1',
                               'priority': 'Sedang', 'status': 'Belum Dimulai', 'ulang': 'Bulanan', 'deadline': '2026-12-10'})
    with app.app_context():
        w = q1("SELECT * FROM work WHERE title = 'Laporan Bulanan'")
    assert w['pemberi_tugas'] == 'mgr' and w['pic'] == 'staf1'
    wid = w['id']
    # superadmin tidak bisa mengubah data
    assert a.post('/pekerjaan/baru', {'title': 'x', 'category': 'Kajian Risiko'}).status_code == 403
    # staf lain tidak bisa mengubah
    s2.post(f'/pekerjaan/{wid}/ubah', {'title': 'diubah', 'category': 'Kajian Risiko'})
    with app.app_context():
        assert q1('SELECT title FROM work WHERE id = ?', (wid,))['title'] == 'Laporan Bulanan'
    # subtugas & progres otomatis
    s1.post(f'/pekerjaan/{wid}/subtugas', {'act': 'add', 'title': 'Kumpulkan data'})
    s1.post(f'/pekerjaan/{wid}/subtugas', {'act': 'add', 'title': 'Susun draft'})
    with app.app_context():
        sid = q1('SELECT id FROM subtasks WHERE work_id = ? ORDER BY id', (wid,))['id']
    s1.post(f'/pekerjaan/{wid}/subtugas', {'act': 'toggle', 'id': sid})
    with app.app_context():
        w = q1('SELECT * FROM work WHERE id = ?', (wid,))
    assert w['progress'] == 50 and w['status'] == 'Dalam Proses'
    # komentar + mention
    s1.post(f'/pekerjaan/{wid}/komentar', {'body': 'Mohon cek @vp1 ya'})
    with app.app_context():
        assert q1("SELECT * FROM notif WHERE username = 'vp1' AND kind = 'mention'")
    # ajukan ke manager -> PIC pindah
    s1.post(f'/pekerjaan/{wid}/ajukan', {'reviewer': 'mgr', 'progress': '90', 'catatan': 'siap'})
    with app.app_context():
        w = q1('SELECT * FROM work WHERE id = ?', (wid,))
    assert w['pic'] == 'mgr' and w['pelaksana'] == 'staf1' and w['status'] == 'Menunggu Review'
    # staf tidak bisa mengubah saat direview; VP belum pemegang
    s1.post(f'/pekerjaan/{wid}/status', {'status': 'Dalam Proses'})
    v.post(f'/pekerjaan/{wid}/review', {'decision': 'Disetujui'})
    with app.app_context():
        assert q1('SELECT status FROM work WHERE id = ?', (wid,))['status'] == 'Menunggu Review'
    # lonceng manager berisi review
    r = json.loads(m.get('/api/poll').get_data(as_text=True))
    assert r['notif']['review'] >= 1
    # teruskan ke VP lalu VP minta revisi, ajukan ulang, setujui
    m.post(f'/pekerjaan/{wid}/review', {'decision': 'Teruskan', 'to': 'vp1', 'comment': 'mohon VP'})
    v.post(f'/pekerjaan/{wid}/review', {'decision': 'Revisi', 'comment': 'lengkapi'})
    with app.app_context():
        w = q1('SELECT * FROM work WHERE id = ?', (wid,))
    assert w['pic'] == 'staf1' and w['status'] == 'Revisi'
    s1.post(f'/pekerjaan/{wid}/ajukan', {'reviewer': 'vp1', 'progress': '95'})
    v.post(f'/pekerjaan/{wid}/review', {'decision': 'Disetujui', 'comment': 'ok'})
    with app.app_context():
        w = q1('SELECT * FROM work WHERE id = ?', (wid,))
        nx = q1('SELECT * FROM work WHERE ulang_dari = ?', (wid,))
        subs = q('SELECT * FROM subtasks WHERE work_id = ?', (nx['id'],))
        aksi = [x['aksi'] for x in q('SELECT aksi FROM alur WHERE work_id = ? ORDER BY id', (wid,))]
    assert w['status'] == 'Selesai' and w['pic'] == 'staf1' and w['progress'] == 100
    assert nx['deadline'] == '2027-01-10' and nx['status'] == 'Belum Dimulai' and len(subs) == 2
    assert aksi == ['Ditugaskan', 'Diajukan untuk review', 'Diteruskan untuk review', 'Dikembalikan untuk revisi', 'Diajukan untuk review', 'Disetujui']
    for p in [f'/pekerjaan/{wid}', '/pekerjaan/?view=kanban', '/pekerjaan/?view=kalender&ym=2027-01', '/pekerjaan/?view=beban']:
        assert s1.get(p).status_code == 200


def test_review_kajian_tidak_boleh_sendiri(login, app):
    v = login('vp1')
    v.post('/kajian/baru', {'judul': 'Kajian A', 'pic': 'vp1', 'status': 'Draft', 'kesimpulan': 'Belum Ada'})
    with app.app_context():
        k = q1("SELECT * FROM kajian WHERE judul = 'Kajian A'")
    v.post(f'/kajian/{k["id"]}/ajukan', {})
    v.post(f'/kajian/{k["id"]}/review', {'decision': 'Disetujui'})
    with app.app_context():
        assert q1('SELECT status FROM kajian WHERE id = ?', (k['id'],))['status'] == 'Menunggu Review'
    login('mgr').post(f'/kajian/{k["id"]}/review', {'decision': 'Disetujui'})
    with app.app_context():
        assert q1('SELECT status FROM kajian WHERE id = ?', (k['id'],))['status'] == 'Final'


def test_sesi_putus_setelah_ganti_password(login, app):
    a, b = login('staf1'), login('staf1')
    a.post('/akun/password', {'old_password': 'Rahasia123', 'new_password': 'Baru12345', 'new2': 'Baru12345'})
    assert a.get('/dashboard').status_code == 200
    assert b.get('/dashboard').status_code == 302
    adm = login('admin')
    with app.app_context():
        uid = q1("SELECT id FROM users WHERE username = 'staf1'")['id']
    adm.post(f'/admin/pengguna/{uid}/reset', {})
    assert a.get('/dashboard').status_code == 302


def test_chat_dan_task(login, app):
    s1, s2 = login('staf1'), login('staf2')
    assert json.loads(s1.post('/api/chat/kirim', {'to': 'staf2', 'body': 'halo'}, headers={'X-CSRF-Token': s1.csrf}).get_data(as_text=True))['ok']
    r = json.loads(s2.get('/api/poll?with=staf1').get_data(as_text=True))
    assert r['thread'][0]['body'] == 'halo'
    s1.post('/task', {'title': 'Siapkan rapat', 'assignee': 'staf2', 'visibility': 'tim'})
    assert 'Siapkan rapat' in s2.get('/task?tab=tim').get_data(as_text=True)


def test_kalkulator_dan_unggah(login, app):
    import io
    s1 = login('staf1')
    r = s1.c.post('/api/kalkulasi', data=json.dumps({'jenis': 'cba', 'judul': 'Uji', 'input': {'invest': 1}, 'ringkasan': 'NPV'}),
                  headers={'X-CSRF-Token': s1.csrf, 'Content-Type': 'application/json'})
    assert json.loads(r.get_data(as_text=True))['ok']
    r = s1.c.post('/api/unggah', data={'file': (io.BytesIO(b'isi'), 'laporan.pdf')}, headers={'X-CSRF-Token': s1.csrf}, content_type='multipart/form-data')
    up = json.loads(r.get_data(as_text=True))
    assert up['ok'] and s1.get(up['url']).status_code == 200
    r = s1.c.post('/api/unggah', data={'file': (io.BytesIO(b'x'), 'jahat.exe')}, headers={'X-CSRF-Token': s1.csrf}, content_type='multipart/form-data')
    assert r.status_code == 400


def test_hapus_pengguna_nonaktif(login, app):
    adm = login('admin')
    with app.app_context():
        uid = q1("SELECT id FROM users WHERE username = 'staf2'")['id']
    adm.post(f'/admin/pengguna/{uid}/hapus', {})
    with app.app_context():
        assert q1('SELECT id FROM users WHERE id = ?', (uid,))
    adm.post(f'/admin/pengguna/{uid}/ubah', {'full_name': 'Nama staf2', 'role': 'staf', 'is_active': '0'})
    adm.post(f'/admin/pengguna/{uid}/hapus', {})
    with app.app_context():
        assert not q1('SELECT id FROM users WHERE id = ?', (uid,))
