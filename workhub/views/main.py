"""Dashboard."""
from datetime import datetime

from flask import Blueprint, redirect, render_template, url_for

from .. import services as S
from ..constants import WORK_ROLES
from ..db import now, q, today
from ..helpers import active_users, add_days, add_months, enums
from ..security import can, current_user, login_required

bp = Blueprint('main', __name__)


@bp.route('/')
@login_required
def home():
    return redirect(url_for('main.dashboard') if can(current_user(), 'view') else url_for('collab.tasks'))


@bp.route('/dashboard')
@login_required
def dashboard():
    u = current_user()
    t = today()
    work = q('SELECT * FROM work WHERE deleted = 0')
    open_ = [w for w in work if w['status'] != 'Selesai']
    late = [w for w in open_ if S.is_late(w, t)]   # pekerjaan Ditahan tidak dihitung terlambat
    soon = [w for w in open_ if w['status'] != 'Ditahan' and w['deadline'] and t <= w['deadline'] <= add_days(t, 7)]
    review = [w for w in open_ if w['status'] == 'Menunggu Review']
    mine = [w for w in open_ if u['username'] in (w['pic'], w['pelaksana']) or u['username'] in (w['assignees'] or '').split(',')]
    attention = sorted(late + soon, key=lambda w: w['deadline'])[:12]
    by_status = {s: sum(1 for w in work if w['status'] == s) for s in enums()['statusKerja']}
    by_cat = {c: sum(1 for w in open_ if w['category'] == c) for c in enums()['kategori']}
    team = []
    for m in active_users(WORK_ROLES):
        mw = [w for w in open_ if w['pic'] == m['username']]
        team.append(dict(u=m, aktif=len(mw), late=sum(1 for w in mw if w in late)))
    # Tindak lanjut RMI: AOI tahun penilaian terbaru
    th = q('SELECT MAX(tahun) th FROM aoi WHERE deleted = 0')[0]['th']
    aoi_rows = q('SELECT status FROM aoi WHERE deleted = 0 AND tahun = ?', (th,)) if th else []
    aoi = dict(tahun=th, total=len(aoi_rows), selesai=sum(1 for a in aoi_rows if a['status'] == 'Selesai'),
               jalan=sum(1 for a in aoi_rows if a['status'] in ('Dalam Proses', 'Menunggu Review', 'Revisi')))
    kaj = {s: q('SELECT COUNT(*) n FROM kajian WHERE deleted = 0 AND status = ?', (s,))[0]['n'] for s in enums()['statusKajian']}
    hour = int(now()[11:13])
    salam = 'Selamat pagi' if hour < 11 else 'Selamat siang' if hour < 15 else 'Selamat sore' if hour < 18 else 'Selamat malam'
    return render_template('dashboard.html', open_=open_, late=late, soon=soon, review=review, mine=mine, attention=attention,
                           done_n=len(work) - len(open_), by_status=by_status, by_cat=by_cat, team=team, aoi=aoi, kaj=kaj, salam=salam)
