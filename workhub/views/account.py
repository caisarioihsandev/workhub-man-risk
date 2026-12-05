"""Akun Saya: profil, foto, ganti password."""
import base64
import re

from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..db import audit, update
from ..security import current_user, hash_password, login_required, login_user, validate_password, verify_password

bp = Blueprint('account', __name__, url_prefix='/akun')
PHOTO_RE = re.compile(r'^data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/=]+$')


@bp.route('/')
@login_required
def index():
    return render_template('account.html')


@bp.route('/password', methods=['POST'])
@login_required
def password():
    u = current_user()
    f = request.form
    try:
        if not verify_password(u['password_hash'], f.get('old_password')):
            raise ValueError('Password lama tidak sesuai.')
        if f.get('new_password') != f.get('new2'):
            raise ValueError('Konfirmasi password tidak sama.')
        pw = validate_password(f.get('new_password'))
        if pw == f.get('old_password'):
            raise ValueError('Password baru harus berbeda dari password lama.')
        # session_ver naik: sesi di perangkat lain terputus, perangkat ini dibuatkan sesi baru
        fresh = update('users', u['id'], dict(password_hash=hash_password(pw), must_change=0, session_ver=u['session_ver'] + 1), u, log=False)
        login_user(fresh)
        audit(u, 'ganti_password', 'users', u['id'])
        flash('Password diganti. Sesi di perangkat lain otomatis keluar.', 'ok')
        return redirect(url_for('main.home'))
    except ValueError as e:
        flash(str(e), 'error')
    return redirect(url_for('account.index'))


@bp.route('/foto', methods=['POST'])
@login_required
def photo():
    u = current_user()
    data = request.form.get('photo', '')
    if request.form.get('act') == 'delete':
        data = ''
    elif not PHOTO_RE.match(data) or len(data) > 60000:
        flash('Foto tidak valid atau terlalu besar. Pilih file JPG/PNG lain.', 'error')
        return redirect(url_for('account.index'))
    update('users', u['id'], {'photo': data}, u, log=False)
    audit(u, 'ganti_foto' if data else 'hapus_foto', 'users', u['id'])
    flash('Foto profil diperbarui.' if data else 'Foto profil dihapus.', 'ok')
    return redirect(url_for('account.index'))
