from workhub.db import q1

PAGES = ['/dashboard', '/task', '/task?tab=tim', '/pekerjaan/', '/pekerjaan/?view=kanban', '/pekerjaan/?view=kalender', '/pekerjaan/?view=beban',
         '/pekerjaan/?st=_late', '/pekerjaan/?mine=1', '/kajian', '/tindak-lanjut', '/aoi', '/aoi/impor', '/dokumen', '/kalkulator', '/akun/',
         '/api/poll', '/api/notifikasi', '/api/kalkulasi', '/pekerjaan/ekspor.csv']


def test_halaman_per_role(login, app):
    m = login('mgr')
    m.post('/pekerjaan/baru', {'title': 'W1', 'category': 'Kajian Risiko', 'pic': 'staf1', 'deadline': '2026-01-05'})
    m.post('/kajian/baru', {'judul': 'K1', 'pic': 'vp1', 'status': 'Draft', 'kesimpulan': 'Belum Ada'})
    with app.app_context():
        wid = q1("SELECT id FROM work WHERE title='W1'")['id']
        kid = q1("SELECT id FROM kajian WHERE judul='K1'")['id']
    for un in ['admin', 'mgr', 'vp1', 'staf1', 'dirut']:
        c = login(un)
        for p in PAGES + [f'/pekerjaan/{wid}', f'/kajian/{kid}']:
            r = c.get(p)
            assert r.status_code in (200, 403), (un, p, r.status_code)
    s = login('staf1')
    assert s.get('/admin/pengguna').status_code == 403
    assert login('admin').get('/admin/pengguna').status_code == 200
