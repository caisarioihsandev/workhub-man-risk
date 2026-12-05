"""Masuk, keluar, dan lupa password."""
import hashlib
import hmac
import secrets
import time
from html import escape

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for

from ..db import audit, execute, now, q1, today, update
from ..notify import mail_layout, mail_ready, send_mail
from ..security import (current_user, hash_password, login_user, throttle_clear, throttle_get, throttle_hit,
                        validate_password, verify_password)

bp = Blueprint('auth', __name__)
DUMMY_HASH = None


def _safe_next(n):
    return n if n and n.startswith('/') and not n.startswith('//') else url_for('main.dashboard')


@bp.route('/masuk', methods=['GET', 'POST'])
def login():
    if current_user():
        return redirect(url_for('main.dashboard'))
    err = None
    if request.method == 'POST':
        username = (request.form.get('username') or '').strip().lower()
        password = request.form.get('password') or ''
        key = 'login:' + username
        if throttle_get(key) >= current_app.config['LOGIN_MAX_GAGAL']:
            err = 'Terlalu banyak percobaan gagal. Coba lagi dalam 15 menit.'
        else:
            u = q1('SELECT * FROM users WHERE username = ?', (username,))
            ok = bool(u) and u['is_active'] and verify_password(u['password_hash'], password)
            if not u:
                verify_password(_dummy(), password)   # samakan waktu respons
            if not ok:
                throttle_hit(key, 900)
                audit({'username': username or '-'}, 'login_gagal', 'users', u['id'] if u else '', '')
                err = 'Username atau password salah, atau akun tidak aktif.'
            else:
                throttle_clear(key)
                login_user(u)
                patch = {'last_login': now()}
                if str(u['password_hash']).startswith('gas$'):   # akun impor dari Apps Script: ganti ke hash scrypt
                    patch['password_hash'] = hash_password(password)
                update('users', u['id'], patch, u, log=False)
                audit(u, 'login', 'users', u['id'])
                return redirect(_safe_next(request.args.get('next')))
    return render_template('login.html', err=err, mode='login')


def _dummy():
    global DUMMY_HASH
    if DUMMY_HASH is None:
        DUMMY_HASH = hash_password(secrets.token_hex(8))
    return DUMMY_HASH


@bp.route('/keluar', methods=['POST'])
def logout():
    u = current_user()
    if u:
        execute('DELETE FROM presence WHERE username = ?', (u['username'],))
        audit(u, 'logout', 'users', u['id'])
    session.clear()
    return redirect(url_for('auth.login'))


def _find_login_user(ident):
    ident = (ident or '').strip().lower()
    if not ident:
        return None
    return q1("SELECT * FROM users WHERE is_active = 1 AND (lower(username) = ? OR (email <> '' AND lower(email) = ?))", (ident, ident))


def _code_hash(code, username):
    return hmac.new(current_app.config['SECRET_KEY'].encode(), f'{username}:{code}'.encode(), hashlib.sha256).hexdigest()


@bp.route('/lupa-password', methods=['GET', 'POST'])
def forgot():
    pesan = 'Jika akun tersebut terdaftar dan memiliki email, kode verifikasi sudah dikirim ke email itu. Kode berlaku 15 menit.'
    step, ident, msg, err = 1, '', None, None
    if request.method == 'POST':
        ident = (request.form.get('fid') or '').strip()
        if request.form.get('step') == '2':
            step = 2
            try:
                _reset(ident, request.form.get('code'), request.form.get('npw'), request.form.get('npw2'))
                flash('Password berhasil diganti. Silakan masuk dengan password baru.', 'ok')
                return redirect(url_for('auth.login'))
            except ValueError as e:
                err = str(e)
        else:
            try:
                _request_code(ident)
                step, msg = 2, pesan
            except ValueError as e:
                err = str(e)
    return render_template('login.html', mode='forgot', step=step, ident=ident, msg=msg, err=err, mail_ready=mail_ready())


def _request_code(ident):
    c = current_app.config
    if not ident:
        raise ValueError('Isi username atau email terdaftar.')
    hari = today()
    if throttle_get('rsttot:' + hari) >= c['RESET_MAX_PER_HARI']:
        raise ValueError('Layanan atur ulang password sedang dibatasi. Silakan hubungi tim Manajemen Risiko.')
    u = _find_login_user(ident)
    if not u or not u['email']:
        return
    if throttle_get('rstjeda:' + u['username']) or throttle_get(f'rstn:{hari}:{u["username"]}') >= c['RESET_MAX_PER_AKUN']:
        return
    throttle_hit('rstjeda:' + u['username'], 60)
    throttle_hit(f'rstn:{hari}:{u["username"]}', 86400)
    throttle_hit('rsttot:' + hari, 86400)
    code = f'{secrets.randbelow(900000) + 100000}'
    execute('INSERT OR REPLACE INTO reset_codes(username, code_hash, tries, expires_at) VALUES (?,?,0,?)',
            (u['username'], _code_hash(code, u['username']), time.time() + 900))
    html = mail_layout('Atur ulang password Workhub MR',
                       f'<p>Halo {escape(u["full_name"])},</p><p>Kami menerima permintaan atur ulang password untuk akun <b>{escape(u["username"])}</b>. '
                       f'Masukkan kode berikut di halaman Lupa password:</p><p style="font-size:28px;font-weight:bold;letter-spacing:6px;color:#1D5FB3">{code}</p>'
                       '<p style="color:#64748B;font-size:12.5px">Kode berlaku 15 menit. Abaikan email ini bila Anda tidak memintanya.</p>')
    try:
        send_mail(u['email'], 'Kode atur ulang password Workhub MR', html)
    except Exception as e:  # pragma: no cover - bergantung server SMTP
        current_app.logger.error('Email reset gagal: %s', e)
        raise ValueError('Email belum bisa dikirim saat ini. Silakan hubungi tim Manajemen Risiko.')
    audit(u, 'minta_reset_password', 'users', u['id'])


def _reset(ident, code, pw, pw2):
    u = _find_login_user(ident)
    r = q1('SELECT * FROM reset_codes WHERE username = ?', (u['username'],)) if u else None
    if not r or r['expires_at'] < time.time():
        raise ValueError('Kode tidak valid atau sudah kedaluwarsa. Minta kode baru.')
    kunci = f'rstx:{today()}:{u["username"]}'
    if r['tries'] >= 5 or throttle_get(kunci) >= current_app.config['RESET_SALAH_PER_HARI']:
        execute('DELETE FROM reset_codes WHERE username = ?', (u['username'],))
        raise ValueError('Terlalu banyak percobaan. Coba lagi besok atau hubungi tim Manajemen Risiko.')
    if not hmac.compare_digest(_code_hash((code or '').strip(), u['username']), r['code_hash']):
        execute('UPDATE reset_codes SET tries = tries + 1 WHERE username = ?', (u['username'],))
        throttle_hit(kunci, 86400)
        raise ValueError('Kode verifikasi salah.')
    if pw != pw2:
        raise ValueError('Konfirmasi password tidak sama.')
    validate_password(pw)
    update('users', u['id'], {'password_hash': hash_password(pw), 'must_change': 0, 'session_ver': u['session_ver'] + 1}, u, log=False)
    execute('DELETE FROM reset_codes WHERE username = ?', (u['username'],))
    throttle_clear('login:' + u['username'])
    audit(u, 'reset_password_mandiri', 'users', u['id'])
