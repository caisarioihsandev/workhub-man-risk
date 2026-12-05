"""Task Tim, notifikasi (lonceng), status online, dan obrolan."""
import time

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for

from .. import services as S
from ..db import execute, find, get_db, insert, now, q, today, update
from ..helpers import active_users, fmt_date, time_ago, user_name, users_map
from ..notify import notify
from ..security import can, current_user, login_required

bp = Blueprint('collab', __name__)
ONLINE_SEC = 75


# ---------------- Task Tim ----------------
def _can_see(u, t):
    return not t['deleted'] and (t['created_by'] == u['username'] or t['assignee'] == u['username'] or t['visibility'] == 'tim')


@bp.route('/task', methods=['GET', 'POST'])
@login_required
def tasks():
    u = current_user()
    if request.method == 'POST':
        try:
            _task_save(u, request.form)
            flash('Task tersimpan.', 'ok')
        except (ValueError, PermissionError) as e:
            flash(str(e), 'error')
        return redirect(url_for('collab.tasks', tab=request.args.get('tab', '')))
    tab = request.args.get('tab', 'saya')
    rows = [t for t in q("SELECT * FROM tasks WHERE deleted = 0 ORDER BY done, CASE WHEN due_date = '' THEN 1 ELSE 0 END, due_date, id DESC") if _can_see(u, t)]
    if tab == 'saya':
        rows = [t for t in rows if t['created_by'] == u['username'] or t['assignee'] == u['username']]
    elif tab == 'tim':
        rows = [t for t in rows if t['visibility'] == 'tim']
    edit = find('tasks', request.args.get('edit', type=int)) if request.args.get('edit') else None
    if edit and edit['created_by'] != u['username'] and not can(u, 'manage'):
        edit = None
    return render_template('tasks.html', rows=rows, tab=tab, edit=edit, members=active_users())


def _task_save(u, f):
    title = (f.get('title') or '').strip()
    if not title or len(title) > 200:
        raise ValueError('Judul task wajib diisi (maksimal 200 karakter).')
    body = (f.get('body') or '').strip()[:5000]
    due = (f.get('due_date') or '').strip()
    assignee = (f.get('assignee') or '').strip()
    if assignee and assignee not in users_map():
        raise ValueError('Pengguna yang ditugaskan tidak ditemukan.')
    vis = 'tim' if f.get('visibility') == 'tim' else 'pribadi'
    tid = f.get('id', type=int)
    data = dict(title=title, body=body, due_date=due, assignee=assignee, visibility=vis)
    if tid:
        t = find('tasks', tid)
        if not t or t['deleted']:
            raise ValueError('Task tidak ditemukan.')
        if t['created_by'] != u['username'] and not can(u, 'manage'):
            raise PermissionError('Hanya pembuat task yang dapat mengubahnya.')
        update('tasks', tid, data, u, log=False)
        if assignee and assignee != t['assignee']:
            notify([assignee], u, 'task', 'Task untuk Anda: ' + title, f'Dari {u["full_name"]}' + (f' · tenggat {fmt_date(due)}' if due else ''), 'tasks')
    else:
        insert('tasks', data, u, log=False)
        if assignee:
            notify([assignee], u, 'task', 'Task untuk Anda: ' + title, f'Dari {u["full_name"]}' + (f' · tenggat {fmt_date(due)}' if due else ''), 'tasks')


@bp.route('/task/<int:tid>/<act>', methods=['POST'])
@login_required
def task_act(tid, act):
    u = current_user()
    t = find('tasks', tid)
    if not t or t['deleted']:
        flash('Task tidak ditemukan.', 'error')
    elif act == 'toggle':
        if t['created_by'] != u['username'] and t['assignee'] != u['username'] and not (t['visibility'] == 'tim' and can(u, 'edit')):
            flash('Anda tidak dapat mengubah status task ini.', 'error')
        else:
            done = 0 if t['done'] else 1
            update('tasks', tid, dict(done=done, done_at=now() if done else ''), u, log=False)
            if done and t['created_by'] != u['username']:
                notify([t['created_by']], u, 'task', 'Task selesai: ' + t['title'], f'Diselesaikan oleh {u["full_name"]}', 'tasks')
    elif act == 'delete':
        if t['created_by'] != u['username'] and not can(u, 'manage'):
            flash('Hanya pembuat task yang dapat menghapusnya.', 'error')
        else:
            update('tasks', tid, {'deleted': 1}, u, log=False)
            flash('Task dihapus.', 'ok')
    return redirect(url_for('collab.tasks', tab=request.args.get('tab', '')))


# ---------------- Poll: notifikasi, review, kontak online ----------------
@bp.route('/api/poll')
@login_required
def poll():
    u = current_user()
    execute('INSERT OR REPLACE INTO presence(username, seen_at) VALUES (?, ?)', (u['username'], time.time()))
    seen = {r['username']: r['seen_at'] for r in q('SELECT * FROM presence')}
    unread_chat = {r['from_user']: r['n'] for r in q("SELECT from_user, COUNT(*) n FROM chat WHERE to_user = ? AND read_at = '' GROUP BY from_user", (u['username'],))}
    contacts = []
    for x in active_users():
        if x['username'] == u['username']:
            continue
        s = seen.get(x['username'])
        contacts.append(dict(username=x['username'], full_name=x['full_name'], jabatan=x['jabatan'] or '', photo=x['photo'] or '',
                             online=bool(s and time.time() - s < ONLINE_SEC), last=int(time.time() - s) if s else None))
    n_unread = q("SELECT COUNT(*) n, MAX(id) last FROM notif WHERE username = ? AND read_at = ''", (u['username'],))[0]
    last = q('SELECT id, title FROM notif WHERE id = ?', (n_unread['last'],)) if n_unread['last'] else []
    out = dict(ok=True, notif=dict(unread=n_unread['n'], last=last[0] if last else None, review=len(S.review_pending(u))),
               contacts=contacts, unread=unread_chat)
    w = request.args.get('with')
    if w:
        out['thread'] = _thread(u, w)
    return jsonify(out)


@bp.route('/api/notifikasi')
@login_required
def notif_list():
    u = current_user()
    rows = q('SELECT * FROM notif WHERE username = ? ORDER BY id DESC LIMIT 60', (u['username'],))
    execute("UPDATE notif SET read_at = ? WHERE username = ? AND read_at = ''", (now(), u['username']))
    links = {'work': '/pekerjaan/{}', 'kajian': '/kajian/{}', 'aoi': '/aoi/{}/ubah', 'rekom': '/tindak-lanjut/{}/ubah', 'tasks': '/task'}
    items = [dict(kind=r['kind'], title=r['title'], body=r['body'], ago=time_ago(r['created_at']), read=bool(r['read_at']),
                  url=links.get(r['page'], '').format(r['ref_id']) if r['page'] in links and (r['ref_id'] or '{}' not in links[r['page']]) else '')
             for r in rows]
    rv = [dict(r, ago=time_ago(r['at']), dari_nama=user_name(r['dari'])) for r in S.review_pending(u)]
    return jsonify(ok=True, items=items, review=rv)


# ---------------- Obrolan ----------------
def _thread(u, w):
    rows = q('SELECT * FROM chat WHERE (from_user = ? AND to_user = ?) OR (from_user = ? AND to_user = ?) ORDER BY id DESC LIMIT 300',
             (u['username'], w, w, u['username']))
    execute("UPDATE chat SET read_at = ? WHERE from_user = ? AND to_user = ? AND read_at = ''", (now(), w, u['username']))
    return [dict(id=r['id'], **{'from': r['from_user']}, body=r['body'], at=r['created_at'], read=bool(r['read_at'])) for r in reversed(rows)]


@bp.route('/api/chat/kirim', methods=['POST'])
@login_required
def chat_send():
    u = current_user()
    to = (request.form.get('to') or '').strip()
    body = (request.form.get('body') or '').replace('\r\n', '\n').strip()
    if not body:
        return jsonify(ok=False, error='Pesan masih kosong.'), 400
    if len(body) > 2000:
        return jsonify(ok=False, error='Pesan maksimal 2000 karakter.'), 400
    t = users_map().get(to)
    if not t or not t['is_active'] or to == u['username']:
        return jsonify(ok=False, error='Penerima tidak ditemukan atau tidak aktif.'), 400
    cur = execute('INSERT INTO chat (from_user, to_user, body, created_at) VALUES (?,?,?,?)', (u['username'], to, body, now()))
    return jsonify(ok=True, msg=dict(id=cur.lastrowid, **{'from': u['username']}, body=body, at=now(), read=False))
