"""Pekerjaan: tabel, Kanban, kalender, beban kerja, detail, subtugas, komentar, alur review, disposisi."""
import csv
import io
from datetime import date
from html import escape

from flask import Blueprint, Response, flash, jsonify, redirect, render_template, request, url_for

from .. import services as S
from ..constants import WORK_FIELDS, WORK_ROLES
from ..db import audit, find, insert, q, soft_delete, today, update
from ..forms import clean
from ..helpers import active_users, add_days, enums, user_name, users_map
from ..notify import mail_layout, mail_ready, notify, send_mail
from ..security import can, current_user, login_required, perm_required

bp = Blueprint('work', __name__, url_prefix='/pekerjaan')


def _list_filters():
    a = request.args
    return dict(q=a.get('q', '').strip(), cat=a.get('cat', ''), pic=a.get('pic', ''), mine=a.get('mine', ''),
                st=a.get('st', ''), view=a.get('view', 'tabel'), ym=a.get('ym', today()[:7]))


def _meta():
    out = {}
    for r in q('SELECT work_id, COUNT(*) n, SUM(done) d FROM subtasks WHERE deleted = 0 GROUP BY work_id'):
        out.setdefault(r['work_id'], {'s': 0, 'd': 0, 'c': 0}).update(s=r['n'], d=r['d'] or 0)
    for r in q('SELECT work_id, COUNT(*) n FROM comments WHERE deleted = 0 GROUP BY work_id'):
        out.setdefault(r['work_id'], {'s': 0, 'd': 0, 'c': 0})['c'] = r['n']
    return out


@bp.route('/')
@perm_required('view')
def index():
    u = current_user()
    f = _list_filters()
    rows = q('SELECT * FROM work WHERE deleted = 0')
    me, t = u['username'], today()

    def match(r):
        if f['q'] and f['q'].lower() not in ' '.join(str(r.get(k) or '') for k in ('title', 'notes', 'radar_ref')).lower():
            return False
        if f['cat'] and r['category'] != f['cat']:
            return False
        team = S.team_of(r)
        if f['pic'] and f['pic'] not in [r['pic'], r['pelaksana']] + team:
            return False
        if f['mine'] and me not in [r['pic'], r['pelaksana']] + team:
            return False
        return True
    base = [r for r in rows if match(r)]
    STF = {
        '': lambda r: True,
        '_open': lambda r: r['status'] != 'Selesai',
        '_late': lambda r: S.is_late(r, t),
        'Ditahan': lambda r: r['status'] == 'Ditahan',
        '_meja': lambda r: r['status'] == 'Menunggu Review' and r['pic'] == me,
        'Menunggu Review': lambda r: r['status'] == 'Menunggu Review',
        'Selesai': lambda r: r['status'] == 'Selesai',
    }
    chips = [('', 'Semua', ''), ('_open', 'Belum selesai', ''), ('Menunggu Review', 'Menunggu review', 'amber')]
    if can(u, 'review'):
        chips.append(('_meja', 'Perlu review saya', 'blue'))
    chips += [('_late', 'Terlambat', 'red'), ('Ditahan', 'Ditahan', 'hold'), ('Selesai', 'Selesai', 'green')]
    stf = STF.get(f['st'], lambda r: r['status'] == f['st'])
    lst = [r for r in base if stf(r)]
    lst.sort(key=lambda r: (r['status'] == 'Selesai', r['deadline'] or '9999'))
    for r in lst:
        r['_edit'] = S.can_edit_work(u, r)
        r['_decide'] = S.can_decide_work(u, r)
        r['_owner'] = S.is_work_owner(u, r)
    ctx = dict(f=f, rows=rows, base=base, lst=lst, chips=[(k, l, c, sum(1 for r in base if STF.get(k, lambda r, k=k: r['status'] == k)(r))) for k, l, c in chips],
               meta=_meta(), members=active_users(WORK_ROLES), today=t)
    if f['view'] == 'kalender':
        ctx['cal'] = _calendar(lst, f['ym'])
    if f['view'] == 'beban':
        ctx['wl'] = _workload(rows)
    if f['view'] == 'kanban':
        cols = []
        for c in enums()['statusKerja']:
            items = [r for r in lst if r['status'] == c]
            total = len(items)
            if c == 'Selesai':
                items = sorted(items, key=lambda r: r['completed_at'] or '', reverse=True)[:8]
            cols.append((c, items, total))
        ctx['kanban'] = cols
    return render_template('work/index.html', **ctx)


def _calendar(lst, ym):
    try:
        y, m = [int(x) for x in ym.split('-')]
        first = date(y, m, 1)
    except ValueError:
        y, m = [int(x) for x in today()[:7].split('-')]
        first = date(y, m, 1)
    import calendar
    days = calendar.monthrange(y, m)[1]
    lead = first.weekday()
    by = {}
    for r in lst:
        if r['deadline'] and r['deadline'][:7] == f'{y:04d}-{m:02d}':
            by.setdefault(r['deadline'][:10], []).append(r)
    cells = [None] * lead + [(f'{y:04d}-{m:02d}-{d:02d}', d, by.get(f'{y:04d}-{m:02d}-{d:02d}', [])) for d in range(1, days + 1)]
    cells += [None] * ((7 - len(cells) % 7) % 7)
    prev = date(y - (m == 1), 12 if m == 1 else m - 1, 1).strftime('%Y-%m')
    nxt = date(y + (m == 12), 1 if m == 12 else m + 1, 1).strftime('%Y-%m')
    bulan = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember'][m - 1]
    return dict(cells=cells, label=f'{bulan} {y}', prev=prev, next=nxt, nodue=sum(1 for r in lst if not r['deadline'] and r['status'] != 'Selesai'))


def _workload(rows):
    t = today()
    t7, b30 = add_days(t, 7), add_days(t, -30)
    stats = []
    for u in active_users(WORK_ROLES):
        un = u['username']
        mine = [r for r in rows if r['pic'] == un or (r['pelaksana'] == un and r['status'] == 'Menunggu Review') or un in S.team_of(r)]
        aktif = [r for r in mine if r['status'] != 'Selesai']
        stats.append(dict(u=u, aktif=len(aktif),
                          late=sum(1 for r in aktif if S.is_late(r, t)),
                          soon=sum(1 for r in aktif if r['status'] != 'Ditahan' and r['deadline'] and t <= r['deadline'] <= t7),
                          rev=sum(1 for r in rows if r['pic'] == un and r['status'] == 'Menunggu Review' and r['pelaksana'] and r['pelaksana'] != un),
                          prio=sum(1 for r in aktif if r['priority'] in ('Tinggi', 'Kritis')),
                          done=sum(1 for r in mine if r['status'] == 'Selesai' and (r['completed_at'] or '') >= b30)))
    stats.sort(key=lambda s: -s['aktif'])
    mx = max([1] + [s['aktif'] for s in stats])
    avg = sum(s['aktif'] for s in stats) / len(stats) if stats else 0
    for s in stats:
        s['lvl'] = 'over' if s['aktif'] > avg * 1.5 and s['aktif'] >= 4 else 'free' if s['aktif'] == 0 else ''
        s['w'] = {k: s[k] / mx * 100 for k in ('late', 'soon')}
        s['w']['rest'] = max(0, s['aktif'] - s['late'] - s['soon']) / mx * 100
    return dict(stats=stats, avg=avg)


def _fields_for(u, rec):
    fields = WORK_FIELDS
    if rec and rec['status'] == 'Ditahan':   # status & tenggat dikunci selama ditahan (pakai Lanjutkan)
        fields = [f for f in fields if f['k'] not in ('status', 'deadline')]
    if rec and not can(u, 'manage'):
        return [f for f in fields if f['k'] not in ('pic', 'pemberi_tugas')]
    return fields


@bp.route('/baru', methods=['GET', 'POST'])
@bp.route('/<int:wid>/ubah', methods=['GET', 'POST'])
@perm_required('edit')
def form(wid=None):
    u = current_user()
    rec = find('work', wid) if wid else None
    if wid and (not rec or rec['deleted']):
        flash('Pekerjaan tidak ditemukan.', 'error')
        return redirect(url_for('work.index'))
    if rec and not S.can_edit_work(u, rec):
        flash('Anda hanya dapat mengubah pekerjaan milik Anda sendiri.', 'error')
        return redirect(url_for('work.detail', wid=wid))
    fields = _fields_for(u, rec)
    data = dict(rec) if rec else dict(priority='Sedang', status='Belum Dimulai', progress=0, pic=u['username'], assignees=u['username'], ulang='Tidak')
    if request.method == 'POST':
        try:
            vals = clean(fields, request.form, before=rec, defaults=None if rec else dict(status='Belum Dimulai', priority='Sedang', progress=0, ulang='Tidak'))
            saved = S.save_work(u, vals, rec)
            flash('Pekerjaan tersimpan.', 'ok')
            return redirect(request.form.get('next') or url_for('work.detail', wid=saved['id']))
        except (ValueError, PermissionError) as e:
            flash(str(e), 'error')
            data.update({k: request.form.get(k) for k in request.form})
            data['assignees'] = ','.join(request.form.getlist('assignees'))
    return render_template('work/form.html', rec=rec, data=data, fields=fields)


@bp.route('/<int:wid>')
@perm_required('view')
def detail(wid):
    u = current_user()
    try:
        w = S.work_open(wid)
    except LookupError as e:
        flash(str(e), 'error')
        return redirect(url_for('work.index'))
    subs = q('SELECT * FROM subtasks WHERE work_id = ? AND deleted = 0 ORDER BY id', (wid,))
    cmts = q('SELECT * FROM comments WHERE work_id = ? AND deleted = 0 ORDER BY id', (wid,))
    flow = q('SELECT * FROM alur WHERE work_id = ? ORDER BY id DESC', (wid,))
    revs = q("SELECT * FROM reviews WHERE entity = 'work' AND entity_id = ? ORDER BY id DESC", (wid,))
    others = [x for x in active_users(['manager', 'vp']) if x['username'] not in (w['pic'], w['pelaksana'])]
    return render_template('work/detail.html', w=w, subs=subs, cmts=cmts, flow=flow, revs=revs, others=others,
                           can_edit=S.can_edit_work(u, w), can_decide=S.can_decide_work(u, w),
                           owner=S.is_work_owner(u, w), sub_edit=can(u, 'edit') and (can(u, 'manage') or S.is_work_owner(u, w)),
                           mention_users=[x for x in active_users() if x['username'] != u['username']])


def _back(wid):
    return redirect(request.form.get('next') or url_for('work.detail', wid=wid))


def _act(fn, wid, ok_msg=None):
    try:
        res = fn()
        if ok_msg:
            flash(ok_msg if isinstance(ok_msg, str) else ok_msg(res), 'ok')
    except (ValueError, PermissionError, LookupError) as e:
        if request.headers.get('X-Requested-With') == 'fetch':
            return jsonify(ok=False, error=str(e)), 400
        flash(str(e), 'error')
    if request.headers.get('X-Requested-With') == 'fetch':
        return jsonify(ok=True)
    return _back(wid)


@bp.route('/<int:wid>/status', methods=['POST'])
@perm_required('edit')
def set_status(wid):
    u = current_user()
    st = request.form.get('status', '')

    def go():
        w = S.work_open(wid)
        if st == 'Ditahan' or w['status'] == 'Ditahan':
            raise ValueError('Gunakan tombol Tahan / Lanjutkan untuk menahan atau melanjutkan pekerjaan.')
        if st not in enums()['statusKerja'] or st == 'Menunggu Review':
            raise ValueError('Status tidak valid. Gunakan tombol Ajukan untuk meminta review.')
        if w['status'] == 'Menunggu Review':
            raise PermissionError('Pekerjaan sedang di meja reviewer. Perubahan status dilakukan lewat keputusan review.')
        if not S.can_edit_work(u, w):
            raise PermissionError('Anda hanya dapat mengubah pekerjaan milik Anda.')
        return S.save_work(u, {'status': st}, w)
    return _act(go, wid, 'Status diperbarui.')


@bp.route('/<int:wid>/ajukan', methods=['GET', 'POST'])
@perm_required('edit')
def submit(wid):
    u = current_user()
    try:
        w = S.work_open(wid)
    except LookupError:
        return redirect(url_for('work.index'))
    pelaksana = w['pic'] or u['username']
    reviewers = [x for x in active_users(['manager', 'vp']) if x['username'] != pelaksana]
    if request.method == 'POST':
        try:
            rec = S.submit_work(u, w, request.form.get('reviewer', ''), request.form.get('progress'), (request.form.get('catatan') or '').strip()[:1000])
            flash(f'Pekerjaan diserahkan ke {user_name(rec["pic"])}.', 'ok')
            return redirect(url_for('work.detail', wid=wid))
        except (ValueError, PermissionError) as e:
            flash(str(e), 'error')
    default = w['pemberi_tugas'] if any(x['username'] == w['pemberi_tugas'] for x in reviewers) else (reviewers[0]['username'] if reviewers else '')
    return render_template('work/submit.html', w=w, reviewers=reviewers, default=default, pelaksana=pelaksana)


@bp.route('/<int:wid>/review', methods=['POST'])
@perm_required('review')
def review(wid):
    u = current_user()
    d = request.form.get('decision')
    if d == 'Teruskan':
        return _act(lambda: S.forward_work(u, S.work_open(wid), request.form.get('to', ''), (request.form.get('comment') or '').strip()),
                    wid, lambda r: f'Diteruskan ke {user_name(r["pic"])}.')
    return _act(lambda: S.review(u, 'work', wid, d, request.form.get('comment')), wid,
                'Disetujui. Pekerjaan selesai.' if d == 'Disetujui' else 'Dikembalikan ke pelaksana untuk revisi.')


@bp.route('/<int:wid>/tahan', methods=['POST'])
@perm_required('edit')
def hold(wid):
    u = current_user()
    return _act(lambda: S.hold_work(u, S.work_open(wid), request.form.get('alasan')), wid,
                'Pekerjaan ditahan. Hitungan terlambat berhenti sampai dilanjutkan.')


@bp.route('/<int:wid>/lanjutkan', methods=['POST'])
@perm_required('edit')
def resume(wid):
    u = current_user()

    def msg(r):
        return f'Pekerjaan dilanjutkan. Tenggat baru {r["deadline"]}.' if r.get('deadline') else 'Pekerjaan dilanjutkan.'
    return _act(lambda: S.resume_work(u, S.work_open(wid), request.form.get('catatan')), wid, msg)


@bp.route('/<int:wid>/subtugas', methods=['POST'])
@perm_required('edit')
def subtask(wid):
    u = current_user()

    def go():
        w = S.work_open(wid)
        if not (can(u, 'manage') or S.is_work_owner(u, w)):
            raise PermissionError('Anda hanya dapat mengubah subtugas pada pekerjaan milik Anda.')
        sid, act = request.form.get('id', type=int), request.form.get('act', 'add')
        if act == 'add':
            title = (request.form.get('title') or '').strip()
            if not title:
                raise ValueError('Judul subtugas wajib diisi.')
            if q('SELECT COUNT(*) n FROM subtasks WHERE work_id = ? AND deleted = 0', (wid,))[0]['n'] >= 50:
                raise ValueError('Maksimal 50 subtugas per pekerjaan.')
            insert('subtasks', dict(work_id=wid, title=title[:200]), u, log=False)
        else:
            s = find('subtasks', sid)
            if not s or s['work_id'] != wid or s['deleted']:
                raise LookupError('Subtugas tidak ditemukan.')
            if act == 'toggle':
                done = 0 if s['done'] else 1
                update('subtasks', sid, dict(done=done, done_by=u['username'] if done else '', done_at=S.now() if done else ''), u, log=False)
            elif act == 'delete':
                update('subtasks', sid, {'deleted': 1}, u, log=False)
        S.sync_progress_from_subtasks(u, S.work_open(wid))
    return _act(go, wid)


@bp.route('/<int:wid>/komentar', methods=['POST'])
@perm_required('edit')
def comment(wid):
    u = current_user()

    def go():
        w = S.work_open(wid)
        if request.form.get('act') == 'delete':
            c = find('comments', request.form.get('id', type=int))
            if not c or c['work_id'] != wid or c['deleted']:
                raise LookupError('Komentar tidak ditemukan.')
            if c['created_by'] != u['username'] and not can(u, 'manage'):
                raise PermissionError('Hanya penulis yang dapat menghapus komentar ini.')
            update('comments', c['id'], {'deleted': 1}, u, log=False)
        else:
            S.add_comment(u, w, request.form.get('body'))
    return _act(go, wid, 'Komentar tersimpan.' if request.form.get('act') != 'delete' else 'Komentar dihapus.')


@bp.route('/<int:wid>/hapus', methods=['POST'])
@perm_required('delete')
def delete(wid):
    try:
        w = S.work_open(wid)
        soft_delete('work', wid, current_user())
        flash(f'Pekerjaan "{w["title"]}" dihapus.', 'ok')
    except LookupError as e:
        flash(str(e), 'error')
    return redirect(url_for('work.index'))


@bp.route('/<int:wid>/disposisi', methods=['GET', 'POST'])
@perm_required('edit')
def disposisi(wid):
    u = current_user()
    w = S.work_open(wid)
    if not (can(u, 'manage') or S.is_work_owner(u, w)):
        flash('Anda hanya dapat mendisposisikan pekerjaan milik Anda sendiri.', 'error')
        return redirect(url_for('work.detail', wid=wid))
    if request.method == 'POST':
        users = [x for x in request.form.getlist('users') if x in users_map() and users_map()[x]['is_active']]
        pesan = (request.form.get('pesan') or '').strip()[:3000]
        if not users:
            flash('Pilih minimal satu penerima dari daftar anggota tim.', 'error')
        else:
            emails = [users_map()[x]['email'] for x in users if users_map()[x]['email']]
            terkirim = 0
            if emails and mail_ready():
                rows = ''.join(f'<tr><td style="padding:4px 14px 4px 0;color:#64748B">{k}</td><td>{escape(str(v))}</td></tr>' for k, v in
                               (('Kategori', w['category']), ('Prioritas', w['priority']), ('Tenggat', w['deadline'] or '-'), ('PIC', user_name(w['pic']))))
                html = mail_layout('Disposisi Tugas - Workhub MR', f'<p>Mohon tindak lanjut atas pekerjaan berikut:</p><p style="font-size:16px;font-weight:bold">{escape(w["title"])}</p>'
                                   + (f'<div style="background:#EEF5FD;border-left:3px solid #1D5FB3;padding:10px 12px;white-space:pre-line">{escape(pesan)}</div>' if pesan else '')
                                   + f'<table style="font-size:13px;margin-top:10px">{rows}</table><p style="color:#64748B;font-size:12px">Dikirim oleh {escape(u["full_name"])} melalui Workhub MR.</p>')
                try:
                    send_mail(emails, 'Disposisi Tugas: ' + w['title'], html, reply_to=u['email'] or None,
                              cc=[u['email']] if request.form.get('cc_me') and u['email'] else None)
                    terkirim = len(emails)
                except Exception as e:  # pragma: no cover
                    flash(f'Email gagal dikirim: {e}. Notifikasi aplikasi tetap terkirim.', 'error')
            notify(users, u, 'disposisi', 'Disposisi: ' + w['title'], (pesan or 'Mohon tindak lanjut.')[:300], 'work', wid)
            audit(u, 'disposisi', 'work', wid, {'penerima': users, 'email': terkirim})
            flash(f'Disposisi terkirim ke {len(users)} anggota' + (f' ({terkirim} lewat email)' if terkirim else ' lewat notifikasi Workhub') + '.', 'ok')
            return redirect(url_for('work.detail', wid=wid))
    return render_template('work/disposisi.html', w=w, members=[x for x in active_users() if x['username'] != u['username']], mail=mail_ready())


@bp.route('/ekspor.csv')
@perm_required('view')
def export():
    rows = q('SELECT * FROM work WHERE deleted = 0 ORDER BY id')
    cols = ['id', 'title', 'category', 'pic', 'pelaksana', 'pemberi_tugas', 'assignees', 'priority', 'status', 'progress',
            'start_date', 'deadline', 'deadline_awal', 'hold_since', 'hold_reason', 'hold_days', 'completed_at', 'ulang', 'drive_url', 'notes',
            'radar_ref', 'created_by', 'created_at']
    buf = io.StringIO()
    wr = csv.writer(buf)
    wr.writerow(cols)
    for r in rows:
        # cegah formula injection saat dibuka di Excel
        wr.writerow([("'" + str(r[c])) if str(r[c] or '')[:1] in '=+-@' else r[c] for c in cols])
    audit(current_user(), 'ekspor', 'work', '', {'baris': len(rows)})
    return Response('﻿' + buf.getvalue(), mimetype='text/csv', headers={'Content-Disposition': 'attachment; filename=pekerjaan.csv'})
