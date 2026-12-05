"""Administrasi: pengguna, pengaturan, audit log."""
import re

from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..constants import ROLES
from ..db import audit, execute, find, insert, q, update
from ..security import current_user, hash_password, perm_required, random_password, validate_password

bp = Blueprint('admin', __name__, url_prefix='/admin')
EMAIL_RE = re.compile(r'^[^\s@]+@[^\s@]+\.[^\s@]+$')


def _active_superadmins():
    return q("SELECT id FROM users WHERE role = 'superadmin' AND is_active = 1")


@bp.route('/pengguna')
@perm_required('admin')
def users():
    return render_template('admin/users.html', rows=q('SELECT * FROM users ORDER BY is_active DESC, full_name'), roles=ROLES)


@bp.route('/pengguna/baru', methods=['GET', 'POST'])
@bp.route('/pengguna/<int:uid>/ubah', methods=['GET', 'POST'])
@perm_required('admin')
def user_form(uid=None):
    me = current_user()
    rec = find('users', uid) if uid else None
    data = dict(rec) if rec else dict(role='staf', is_active=1)
    if request.method == 'POST':
        f = request.form
        try:
            o = dict(full_name=(f.get('full_name') or '').strip(), jabatan=(f.get('jabatan') or '').strip()[:100],
                     email=(f.get('email') or '').strip(), role=f.get('role', ''), is_active=0 if f.get('is_active') == '0' else 1)
            if not o['full_name']:
                raise ValueError('Nama lengkap wajib diisi.')
            if o['email'] and not EMAIL_RE.match(o['email']):
                raise ValueError('Format email tidak valid.')
            if o['role'] not in ROLES:
                raise ValueError('Role tidak valid.')
            if rec and rec['role'] == 'superadmin' and rec['is_active'] and (o['role'] != 'superadmin' or not o['is_active']) and len(_active_superadmins()) <= 1:
                raise ValueError('Harus ada minimal satu Superadmin aktif.')
            if rec and rec['id'] == me['id'] and (not o['is_active'] or o['role'] != rec['role']):
                raise ValueError('Anda tidak dapat menonaktifkan atau mengubah peran akun sendiri.')
            if rec:
                update('users', uid, o, me)
                flash('Pengguna tersimpan.', 'ok')
                return redirect(url_for('admin.users'))
            username = (f.get('username') or '').strip().lower()
            if not re.match(r'^[a-z0-9._-]{3,30}$', username):
                raise ValueError('Username 3-30 karakter: huruf kecil, angka, titik, minus, garis bawah.')
            if q('SELECT id FROM users WHERE username = ?', (username,)):
                raise ValueError('Username sudah dipakai.')
            manual = bool(f.get('password'))
            pw = validate_password(f.get('password')) if manual else random_password()
            insert('users', dict(o, username=username, password_hash=hash_password(pw), must_change=1), me)
            return render_template('admin/temp_password.html', username=username, pw=pw, manual=manual, judul='Pengguna dibuat')
        except ValueError as e:
            flash(str(e), 'error')
            data.update({k: f.get(k) for k in f})
    return render_template('admin/user_form.html', rec=rec, data=data, roles=ROLES)


@bp.route('/pengguna/<int:uid>/reset', methods=['POST'])
@perm_required('admin')
def user_reset(uid):
    me = current_user()
    rec = find('users', uid)
    if not rec:
        flash('Pengguna tidak ditemukan.', 'error')
        return redirect(url_for('admin.users'))
    if rec['id'] == me['id']:
        flash('Untuk akun sendiri, ganti password lewat menu Akun Saya.', 'error')
        return redirect(url_for('admin.users'))
    try:
        manual = bool(request.form.get('password'))
        pw = validate_password(request.form.get('password')) if manual else random_password()
    except ValueError as e:
        flash(str(e), 'error')
        return redirect(url_for('admin.users'))
    # session_ver dinaikkan: semua sesi lama pengguna ini otomatis terputus
    update('users', uid, dict(password_hash=hash_password(pw), must_change=1, session_ver=rec['session_ver'] + 1), me, log=False)
    execute('DELETE FROM throttle WHERE key = ?', ('login:' + rec['username'],))
    audit(me, 'reset_password', 'users', uid, {'username': rec['username'], 'manual': manual})
    return render_template('admin/temp_password.html', username=rec['username'], pw=pw, manual=manual, judul='Password direset')


@bp.route('/pengguna/<int:uid>/hapus', methods=['POST'])
@perm_required('admin')
def user_delete(uid):
    me = current_user()
    rec = find('users', uid)
    if not rec:
        flash('Pengguna tidak ditemukan.', 'error')
    elif rec['id'] == me['id']:
        flash('Anda tidak dapat menghapus akun sendiri.', 'error')
    elif rec['is_active']:
        flash('Nonaktifkan akun ini terlebih dahulu sebelum menghapusnya.', 'error')
    else:
        execute('DELETE FROM users WHERE id = ?', (uid,))
        audit(me, 'hapus_akun', 'users', uid, {'username': rec['username'], 'nama': rec['full_name']})
        flash(f'Akun {rec["username"]} dihapus.', 'ok')
    return redirect(url_for('admin.users'))


@bp.route('/pengaturan', methods=['GET', 'POST'])
@perm_required('admin')
def settings():
    from ..constants import DEFAULT_SETTINGS
    urut = {k: i for i, (k, _, _) in enumerate(DEFAULT_SETTINGS)}   # urutan sama di SQLite dan MySQL
    rows = sorted(q('SELECT * FROM settings'), key=lambda r: (urut.get(r['key'], 999), r['key']))
    if request.method == 'POST':
        try:
            for r in rows:
                v = (request.form.get(r['key']) or '').strip()
                if r['key'] in ('WAJIB_REVIEW', 'PENGINGAT_AKTIF') and v not in ('YA', 'TIDAK'):
                    raise ValueError(f'{r["key"]} harus YA atau TIDAK.')
                if r['key'] == 'HARI_PENGINGAT' and not re.match(r'^\d+(\s*,\s*\d+)*$', v):
                    raise ValueError('HARI_PENGINGAT berisi angka dipisah koma, contoh 7,1,0')
                if r['key'] == 'JENIS_KAJIAN' and not v:
                    raise ValueError('JENIS_KAJIAN tidak boleh kosong.')
            for r in rows:
                v = (request.form.get(r['key']) or '').strip()
                if v != r['value']:
                    execute('UPDATE settings SET value = ? WHERE key = ?', (v, r['key']))
                    audit(current_user(), 'ubah', 'settings', r['key'], {'value': [r['value'], v]})
            flash('Pengaturan disimpan.', 'ok')
            return redirect(url_for('admin.settings'))
        except ValueError as e:
            flash(str(e), 'error')
    from ..storage import FITUR, status
    return render_template('admin/settings.html', rows=rows, drive=status(), fitur=list(FITUR.values()))


@bp.route('/audit', endpoint='audit')
@perm_required('audit')
def audit_log():
    qs = (request.args.get('q') or '').strip().lower()
    rows = q('SELECT * FROM audit ORDER BY id DESC LIMIT 3000')
    if qs:
        rows = [r for r in rows if qs in ' '.join(str(r[k]) for k in ('username', 'action', 'entity', 'entity_id', 'changes')).lower()]
    return render_template('admin/audit.html', rows=rows[:400], qs=request.args.get('q', ''))

