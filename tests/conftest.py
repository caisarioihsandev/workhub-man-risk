import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from workhub import create_app  # noqa: E402
from workhub.db import init_db, insert  # noqa: E402
from workhub.security import hash_password  # noqa: E402


# Uji juga bisa dijalankan pada MySQL/MariaDB:
#   WORKHUB_TEST_DB_URL=mysql://user:password@localhost:3306/workhub_test python -m pytest -q
# Database tersebut DIHAPUS dan dibuat ulang untuk setiap uji, jadi jangan pakai database produksi.
TEST_DB_URL = os.environ.get('WORKHUB_TEST_DB_URL', '')


def _fresh_mysql(url):
    import pymysql
    from workhub.db import mysql_params
    p = mysql_params(url)
    name = p.pop('database')
    assert 'test' in name or 'uji' in name, 'Nama database uji harus mengandung "test" atau "uji".'
    con = pymysql.connect(**p)
    with con.cursor() as c:
        c.execute(f'DROP DATABASE IF EXISTS `{name}`')
        c.execute(f'CREATE DATABASE `{name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
    con.close()


@pytest.fixture()
def app(tmp_path):
    cfg = {'TESTING': True, 'SECRET_KEY': 'uji', 'DATABASE': str(tmp_path / 'uji.sqlite3'), 'UPLOAD_FOLDER': str(tmp_path / 'up')}
    if TEST_DB_URL:
        _fresh_mysql(TEST_DB_URL)
        cfg['DB_URL'] = TEST_DB_URL
    app = create_app(cfg)
    with app.app_context():
        init_db()
        for un, role in [('admin', 'superadmin'), ('mgr', 'manager'), ('vp1', 'vp'), ('staf1', 'staf'), ('staf2', 'staf'), ('dirut', 'direksi')]:
            insert('users', dict(username=un, full_name='Nama ' + un, role=role, email=un + '@contoh.co',
                                 password_hash=hash_password('Rahasia123'), must_change=0, is_active=1), None)
    yield app


class Client:
    def __init__(self, c):
        self.c = c
        self.csrf = None

    def token(self, html):
        m = re.search(r'name="_csrf" value="([^"]+)"', html) or re.search(r'data-csrf="([^"]+)"', html)
        if m:
            self.csrf = m.group(1)

    def get(self, url, **kw):
        r = self.c.get(url, **kw)
        if r.mimetype == 'text/html':
            self.token(r.get_data(as_text=True))
        return r

    def post(self, url, data=None, **kw):
        data = dict(data or {})
        data.setdefault('_csrf', self.csrf)
        return self.c.post(url, data=data, **kw)

    def login(self, un, pw='Rahasia123'):
        self.get('/masuk')
        return self.post('/masuk', {'username': un, 'password': pw})


@pytest.fixture()
def login(app):
    def _l(un):
        c = Client(app.test_client())
        r = c.login(un)
        assert r.status_code == 302, r.get_data(as_text=True)[:300]
        c.get('/dashboard')
        return c
    return _l
