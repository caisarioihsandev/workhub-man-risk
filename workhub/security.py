"""Autentikasi, peran, CSRF, pembatasan percobaan, dan kebijakan password."""
import hmac
import re
import secrets
import time
from functools import wraps

from flask import abort, flash, g, redirect, request, session, url_for, jsonify
from werkzeug.security import check_password_hash, generate_password_hash

from .constants import ROLES
from .db import execute, q1


# ---------- peran ----------
def can(user, perm):
    r = ROLES.get((user or {}).get('role'))
    return bool(r) and perm in r['perms']


def current_user():
    return g.get('user')


def load_user():
    """Dipanggil sebelum setiap permintaan. Sesi hanya sah bila versi sesi cocok
    (versi naik saat password diganti/direset, sehingga semua sesi lama putus)."""
    g.user = None
    uid, ver = session.get('uid'), session.get('ver')
    if not uid:
        return
    u = q1('SELECT * FROM users WHERE id = ?', (uid,))
    if not u or not u['is_active'] or u['session_ver'] != ver:
        session.clear()
        return
    g.user = u
    session.permanent = True


def login_user(u):
    session.clear()
    session['uid'] = u['id']
    session['ver'] = u['session_ver']
    session['csrf'] = secrets.token_urlsafe(32)
    session.permanent = True


def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        u = current_user()
        if not u:
            if request.path.startswith('/api/'):
                return jsonify(ok=False, auth=False, error='Sesi berakhir. Silakan masuk kembali.'), 401
            return redirect(url_for('auth.login', next=request.full_path if request.method == 'GET' else None))
        if u['must_change'] and request.endpoint not in ('account.index', 'account.password', 'auth.logout', 'static'):
            flash('Silakan ganti password sementara Anda terlebih dahulu.', 'error')
            return redirect(url_for('account.index'))
        return fn(*a, **kw)
    return wrapper


def perm_required(perm):
    def deco(fn):
        @wraps(fn)
        @login_required
        def wrapper(*a, **kw):
            if not can(current_user(), perm):
                abort(403)
            return fn(*a, **kw)
        return wrapper
    return deco


def need(perm, pesan='Anda tidak memiliki hak akses untuk tindakan ini.'):
    if not can(current_user(), perm):
        raise PermissionError(pesan)


# ---------- CSRF ----------
def csrf_token():
    if 'csrf' not in session:
        session['csrf'] = secrets.token_urlsafe(32)
    return session['csrf']


def check_csrf():
    if request.method in ('GET', 'HEAD', 'OPTIONS'):
        return
    sent = request.form.get('_csrf') or request.headers.get('X-CSRF-Token') or ''
    if not sent or not hmac.compare_digest(sent, session.get('csrf', '')):
        abort(400, 'Token keamanan tidak valid. Muat ulang halaman lalu coba lagi.')


# ---------- password ----------
def hash_password(pw):
    return generate_password_hash(pw, method='scrypt')


def legacy_gas_hash(pw, salt):
    """Hash password dari Workhub versi Apps Script (300x SHA-256 berantai), untuk akun hasil impor."""
    import base64
    import hashlib
    prev = None
    for _ in range(300):
        data = (base64.b64encode(prev).decode() if prev else '') + '|' + salt + '|' + pw
        prev = hashlib.sha256(data.encode('utf-8')).digest()
    return base64.b64encode(prev).decode()


def verify_password(hashv, pw):
    try:
        if str(hashv).startswith('gas$'):
            _, salt, h = str(hashv).split('$', 2)
            import hmac
            return hmac.compare_digest(legacy_gas_hash(pw or '', salt), h)
        return check_password_hash(hashv, pw or '')
    except Exception:
        return False


def validate_password(pw):
    pw = pw or ''
    if len(pw) < 8:
        raise ValueError('Password minimal 8 karakter.')
    if not re.search(r'[A-Za-z]', pw) or not re.search(r'\d', pw):
        raise ValueError('Password harus berisi huruf dan angka.')
    return pw


def random_password(n=12):
    abc = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789'
    return ''.join(secrets.choice(abc) for _ in range(n))


# ---------- pembatasan percobaan ----------
def throttle_get(key):
    r = q1('SELECT count, expires_at FROM throttle WHERE key = ?', (key,))
    if not r or r['expires_at'] < time.time():
        return 0
    return r['count']


def throttle_hit(key, ttl):
    r = q1('SELECT count, expires_at FROM throttle WHERE key = ?', (key,))
    if not r or r['expires_at'] < time.time():
        execute('INSERT OR REPLACE INTO throttle(key, count, expires_at) VALUES (?, 1, ?)', (key, time.time() + ttl))
        return 1
    execute('UPDATE throttle SET count = count + 1 WHERE key = ?', (key,))
    return r['count'] + 1


def throttle_clear(key):
    execute('DELETE FROM throttle WHERE key = ?', (key,))
