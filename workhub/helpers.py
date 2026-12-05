"""Filter Jinja dan fungsi bantu umum."""
import re
from datetime import date, datetime, timedelta
from html import escape

from flask import g
from markupsafe import Markup

from .constants import BADGE, ENUMS, ROLES
from .db import q, setting, today

BULAN = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des']


def users_map():
    if 'users_map' not in g:
        g.users_map = {u['username']: u for u in q('SELECT id, username, full_name, jabatan, email, role, is_active, photo FROM users')}
    return g.users_map


def active_users(roles=None):
    return [u for u in users_map().values() if u['is_active'] and (not roles or u['role'] in roles)]


def user_name(un):
    u = users_map().get(un or '')
    return u['full_name'] if u else (un or '-')


def enums():
    e = dict(ENUMS)
    e['jenisKajian'] = [x.strip() for x in setting('JENIS_KAJIAN').split(',') if x.strip()] or ['Lainnya']
    e['statusKerjaForm'] = [x for x in e['statusKerja'] if x != 'Ditahan']   # Ditahan hanya lewat tombol Tahan/Lanjutkan
    return e


def fmt_date(d):
    if not d:
        return '-'
    try:
        y, m, dd = str(d)[:10].split('-')
        return f'{int(dd)} {BULAN[int(m) - 1]} {y}'
    except Exception:
        return str(d)


def days_to(d):
    if not d:
        return None
    try:
        return (date.fromisoformat(str(d)[:10]) - date.fromisoformat(today())).days
    except ValueError:
        return None


def badge(v):
    if v in (None, ''):
        return Markup('<span class="muted">-</span>')
    c = next((k for k, vals in BADGE.items() if v in vals), '')
    return Markup(f'<span class="badge {c}"><i></i>{escape(str(v))}</span>')


def num(v):
    """Angka tanpa .0 yang tidak perlu (4.0 -> 4, 4.4 -> 4,4)."""
    if v is None or v == '':
        return ''
    try:
        f = float(v)
    except (TypeError, ValueError):
        return v
    return str(int(f)) if f.is_integer() else str(round(f, 2)).replace('.', ',')


def hue(s):
    h = 0
    for ch in str(s):
        h = (h * 31 + ord(ch)) % 360
    return h


def initials(name):
    return ''.join(w[0] for w in str(name).split() if w)[:2].upper() or '?'


def avatar(un, extra=0, show_name=True):
    if not un:
        return Markup('<span class="muted">-</span>')
    u = users_map().get(un)
    name = u['full_name'] if u else un
    h = hue(un)
    inner = f'<img src="{escape(u["photo"])}" alt="">' if u and u.get('photo') else escape(initials(name))
    more = f'<span class="av-more">+{extra}</span>' if extra else ''
    label = f'<span class="{"" if u else "noacc"}">{escape(name)}</span>' if show_name else ''
    return Markup(f'<span class="person" data-u="{escape(un)}" title="{escape(name)}"><span class="av" '
                  f'style="background:hsl({h} 60% 93%);color:hsl({h} 45% 32%)">{inner}</span>{label}{more}</span>')


def deadline_cell(d, done=False):
    if not d:
        return Markup('<span class="muted">-</span>')
    n = days_to(d)
    note = ''
    if not done and n is not None:
        if n < 0:
            note = f'<small class="late">Terlambat {-n} hari</small>'
        elif n == 0:
            note = '<small class="late">Hari ini</small>'
        elif n <= 7:
            note = f'<small class="soon">{n} hari lagi</small>'
    return Markup(f'<span class="due" data-sv="{escape(str(d)[:10])}">{fmt_date(d)}</span>{note}')


def link(u, label='Buka'):
    if not u or not re.match(r'^(https?://|/files/)', str(u), re.I):
        return Markup('<span class="muted">-</span>')
    if label == 'Buka' and re.search(r'(/drive/folders/|^/files/folder/)', str(u)):
        label = 'Buka folder'
    return Markup(f'<a class="nowrap" href="{escape(u)}" target="_blank" rel="noopener">{escape(label)} &#8599;</a>')


def time_ago(at):
    try:
        t = datetime.strptime(str(at)[:19], '%Y-%m-%d %H:%M:%S')
    except ValueError:
        return str(at or '')
    from .db import now
    m = int((datetime.strptime(now(), '%Y-%m-%d %H:%M:%S') - t).total_seconds() // 60)
    if m < 1:
        return 'baru saja'
    if m < 60:
        return f'{m} mnt lalu'
    if m < 1440:
        return f'{m // 60} jam lalu'
    if m < 10080:
        return f'{m // 1440} hari lalu'
    return fmt_date(str(at)[:10])


def role_label(k):
    return ROLES.get(k, {}).get('label', k)


def nl2br(s):
    return Markup('<br>'.join(escape(str(s or '')).split('\n')))


def mention_html(body):
    names = set(users_map().keys())
    out = escape(str(body or ''))

    def rep(m):
        un = m.group(1).lower()
        return f'<span class="mention" title="{escape(user_name(un))}">@{m.group(1)}</span>' if un in names else m.group(0)
    return Markup(re.sub(r'@([a-z0-9._-]{3,30})', rep, str(out), flags=re.I).replace('\n', '<br>'))


def add_months(d, m):
    y, mo, dd = [int(x) for x in str(d)[:10].split('-')]
    mo0 = mo - 1 + m
    y, mo = y + mo0 // 12, mo0 % 12 + 1
    import calendar
    return date(y, mo, min(dd, calendar.monthrange(y, mo)[1])).isoformat()


def add_days(d, n):
    return (date.fromisoformat(str(d)[:10]) + timedelta(days=n)).isoformat()


NAV = [
    ('Ringkasan', None, None, None),
    (None, 'main.dashboard', 'Dashboard', 'view'),
    (None, 'collab.tasks', 'Task Tim', '*'),
    ('Pekerjaan Tim MR', None, None, None),
    (None, 'work.index', 'Pekerjaan', 'view'),
    (None, 'records.kajian', 'Kajian Risiko', 'view'),
    (None, 'records.rekom', 'Tindak Lanjut', 'view'),
    (None, 'records.aoi', 'Area of Improvement Risk Maturity Index', 'view'),
    ('Analisis Risiko', None, None, None),
    (None, 'calc.index', 'Kalkulator Risiko', 'view'),
    ('Pustaka & Kepatuhan', None, None, None),
    (None, 'records.docs', 'Dokumen', 'view'),
    ('Administrasi', None, None, None),
    (None, 'admin.users', 'Pengguna', 'admin'),
    (None, 'admin.settings', 'Pengaturan', 'admin'),
    (None, 'admin.audit', 'Audit Log', 'audit'),
    (None, 'account.index', 'Akun Saya', '*'),
]
NAV_ICON = {'main.dashboard': 'dashboard', 'collab.tasks': 'tasks', 'work.index': 'work', 'records.kajian': 'kajian',
            'records.rekom': 'rekom', 'records.aoi': 'aoi', 'calc.index': 'kalkulator', 'records.docs': 'docs',
            'admin.users': 'users', 'admin.settings': 'settings', 'admin.audit': 'audit',
            'account.index': 'akun'}


def icon(name):
    from .icons import ICONS
    p = ICONS.get(name, '')
    return Markup('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + p + '</svg>')


def nav_active(ep):
    from flask import request
    cur = request.endpoint or ''
    if cur == ep:
        return True
    bp = ep.split('.')[0]
    if bp == 'work' and cur.startswith('work.'):
        return True
    if bp == 'records' and cur.startswith('records.'):
        slug = (request.view_args or {}).get('slug')
        target = {'kajian': 'records.kajian', 'tindak-lanjut': 'records.rekom', 'aoi': 'records.aoi',
                  'dokumen': 'records.docs'}.get(slug)
        if target == ep or (cur in ('records.kajian_detail',) and ep == 'records.kajian') or (cur.startswith('records.aoi_') and ep == 'records.aoi'):
            return True
    if bp == 'admin' and cur.startswith('admin.user') and ep == 'admin.users':
        return True
    return False


def storage_note():
    from flask import current_app
    if (current_app.config.get('DRIVE_MODE') or '').strip():
        return 'File tersimpan otomatis di Google Drive, di folder fitur ini (maks. 20 MB per file).'
    return 'File tersimpan di server Workhub, di folder fitur ini (maks. 20 MB per file).'


def register(app):
    app.jinja_env.filters.update(badge=badge, fmtdate=fmt_date, avatar=avatar, deadline=deadline_cell, link=link,
                                 timeago=time_ago, uname=user_name, rolelabel=role_label, nl2br=nl2br,
                                 mention=mention_html, initials=initials, hue=hue, adddays=add_days, num=num)
    app.jinja_env.globals.update(storage_note=storage_note, nav_active=nav_active, icon=icon, NAV=NAV, NAV_ICON=NAV_ICON, enums=enums, setting=setting, today=today,
                                 users_map=users_map, active_users=active_users, days_to=days_to)
