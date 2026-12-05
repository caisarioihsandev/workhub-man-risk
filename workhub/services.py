"""Logika bisnis bersama: kepemilikan pekerjaan, alur review, tugas berulang, review umum."""
import re

from .constants import REVIEWER_ROLES
from .db import audit, find, get_db, insert, now, q, q1, today, update
from .helpers import add_days, add_months, user_name, users_map
from .notify import notify
from .security import can

SUBMITTABLE = ['Belum Dimulai', 'Dalam Proses', 'Revisi']
HOLDABLE = SUBMITTABLE   # status yang boleh ditahan; yang sedang direview dikembalikan ke PIC dulu
ULANG_BULAN = {'Bulanan': 1, 'Triwulanan': 3, 'Semesteran': 6, 'Tahunan': 12}


def team_of(w):
    return [x.strip() for x in str(w.get('assignees') or '').split(',') if x.strip()]


def is_work_owner(u, w):
    me = u['username']
    return me in (w.get('pic'), w.get('pelaksana'), w.get('created_by')) or me in team_of(w)


def can_edit_work(u, w):
    if not can(u, 'edit'):
        return False
    if can(u, 'manage'):
        return True
    return is_work_owner(u, w) and not (w['status'] == 'Menunggu Review' and w['pic'] != u['username'])


def can_decide_work(u, w):
    if not can(u, 'review') or w['status'] != 'Menunggu Review':
        return False
    if can(u, 'override') and w.get('pelaksana') != u['username']:
        return True
    if not w.get('pelaksana'):
        return True
    return w['pic'] == u['username']


def is_reviewer(username):
    x = users_map().get(username)
    return bool(x and x['is_active'] and x['role'] in REVIEWER_ROLES)


def alur(work_id, aksi, dari, ke, catatan, u):
    get_db().execute('INSERT INTO alur (work_id, aksi, dari, ke, catatan, created_by, created_at) VALUES (?,?,?,?,?,?,?)',
                     (work_id, aksi, dari or '', ke or '', (catatan or '')[:1000], u['username'] if u else 'sistem', now()))
    get_db().commit()


def work_open(wid):
    w = find('work', wid)
    if not w or w['deleted']:
        raise LookupError('Pekerjaan tidak ditemukan.')
    return w


def guard_work_edit(u, before, data):
    """Staf hanya boleh mengubah pekerjaan miliknya; PIC & pemberi tugas hanya dialihkan VP/Manager."""
    if can(u, 'manage'):
        return
    if not is_work_owner(u, before):
        raise PermissionError('Anda hanya dapat mengubah pekerjaan milik Anda sendiri.')
    if before['status'] == 'Menunggu Review' and before['pic'] != u['username']:
        raise PermissionError(f'Pekerjaan sedang direview {user_name(before["pic"])}. Tunggu keputusan reviewer.')
    for k, label in (('pic', 'PIC'), ('pemberi_tugas', 'Pemberi tugas')):
        if k in data and (data[k] or '') != (before.get(k) or ''):
            raise PermissionError(f'{label} hanya dapat diubah oleh VP atau Manager.')


def close_guard(u, before, status, closed, nama):
    from .db import setting
    if status == closed and setting('WAJIB_REVIEW') == 'YA' and not can(u, 'review') and (not before or before.get('status') != closed):
        raise PermissionError(f'Status "{closed}" ditetapkan lewat review VP/Manager. Ajukan review agar {nama} ini diperiksa.')


def save_work(u, data, before=None):
    """Simpan pekerjaan baru/ubahan dengan semua aturan bisnis. Mengembalikan record."""
    if not can(u, 'edit'):
        raise PermissionError('Anda tidak memiliki hak untuk mengubah data.')
    if before:
        guard_work_edit(u, before, data)
    status = data.get('status', before['status'] if before else 'Belum Dimulai')
    if before and before['status'] == 'Ditahan' and status != 'Ditahan':
        raise ValueError('Pekerjaan sedang ditahan. Gunakan tombol Lanjutkan agar tenggat ikut digeser.')
    if status == 'Ditahan' and (not before or before['status'] != 'Ditahan'):
        raise ValueError('Gunakan tombol Tahan untuk menahan pekerjaan beserta alasannya.')
    if before and before['status'] == 'Ditahan' and 'deadline' in data and (data['deadline'] or '') != (before['deadline'] or ''):
        raise ValueError('Tenggat tidak dapat diubah selama pekerjaan ditahan. Tenggat otomatis digeser saat dilanjutkan.')
    close_guard(u, before, status, 'Selesai', 'pekerjaan')
    if 'progress' in data and data['progress'] not in (None, ''):
        data['progress'] = max(0, min(100, int(round(float(data['progress'])))))
    if status == 'Selesai':
        data['progress'] = 100
        if not before or not before.get('completed_at'):
            data['completed_at'] = today()
    elif before and before['status'] == 'Selesai':
        data['completed_at'] = ''
    if before:
        rec = update('work', before['id'], data, u)
        if 'pic' in data and (data['pic'] or '') != (before['pic'] or ''):
            alur(rec['id'], 'Dialihkan', before['pic'], rec['pic'], '', u)
    else:
        data.setdefault('pemberi_tugas', u['username'])
        rec = insert('work', data, u)
        alur(rec['id'], 'Ditugaskan', u['username'], rec['pic'], '', u)
    baru = [x for x in [rec['pic']] + team_of(rec) if x not in ([before['pic']] + team_of(before) if before else [])]
    if baru:
        notify(baru, u, 'tugas', 'Pekerjaan untuk Anda: ' + rec['title'],
               f'Ditugaskan oleh {u["full_name"]}' + (f' · tenggat {rec["deadline"]}' if rec['deadline'] else ''), 'work', rec['id'])
    if rec['status'] == 'Selesai' and (not before or before['status'] != 'Selesai'):
        recur(rec, u)
    return rec


def submit_work(u, w, reviewer, progress, catatan):
    if not can(u, 'edit'):
        raise PermissionError('Anda tidak memiliki hak untuk mengajukan review.')
    if w['status'] not in SUBMITTABLE:
        raise ValueError(f'Pekerjaan berstatus "{w["status"]}" tidak bisa diajukan.')
    if w['pic'] != u['username'] and u['username'] not in team_of(w) and not can(u, 'manage'):
        raise PermissionError('Hanya PIC atau anggota tim pekerjaan ini yang dapat mengajukan review.')
    if not is_reviewer(reviewer):
        raise ValueError('Pilih atasan yang berwenang mereview (Manager atau VP).')
    pelaksana = w['pic'] or u['username']
    if reviewer == pelaksana:
        raise ValueError('Reviewer tidak boleh sama dengan pelaksana pekerjaan.')
    try:
        prog = max(int(w['progress'] or 0), min(100, max(0, int(float(progress or 90)))))
    except ValueError:
        prog = max(int(w['progress'] or 0), 90)
    rec = update('work', w['id'], {'status': 'Menunggu Review', 'progress': prog, 'pelaksana': pelaksana, 'pic': reviewer}, u)
    alur(w['id'], 'Diajukan untuk review', pelaksana, reviewer, catatan, u)
    notify([reviewer], u, 'review', 'Perlu review Anda: ' + w['title'],
           f'Diajukan oleh {u["full_name"]}' + (f': {catatan[:200]}' if catatan else ''), 'work', w['id'])
    return rec


def forward_work(u, w, to, catatan):
    if w['status'] != 'Menunggu Review':
        raise ValueError('Hanya pekerjaan yang menunggu review yang dapat diteruskan.')
    if not can_decide_work(u, w):
        raise PermissionError(f'Pekerjaan ini sedang berada di {user_name(w["pic"])}.')
    if not is_reviewer(to):
        raise ValueError('Pilih atasan yang berwenang mereview.')
    if to == w['pic']:
        raise ValueError('Pekerjaan sudah berada di pengguna tersebut.')
    if w.get('pelaksana') and to == w['pelaksana']:
        raise ValueError('Untuk mengembalikan ke pelaksana, gunakan "Kembalikan untuk revisi".')
    patch = {'pic': to}
    if not w.get('pelaksana'):
        patch['pelaksana'] = w['pic']
    rec = update('work', w['id'], patch, u)
    alur(w['id'], 'Diteruskan untuk review', u['username'], to, catatan, u)
    notify([to], u, 'review', 'Perlu review Anda: ' + w['title'],
           f'Diteruskan oleh {u["full_name"]}' + (f': {catatan[:200]}' if catatan else ''), 'work', w['id'])
    return rec


REVIEWABLE = {'work': ('Selesai', 'Revisi'), 'kajian': ('Final', 'Revisi'), 'aoi': ('Selesai', 'Revisi')}


def review(u, entity, rid, decision, comment):
    if entity not in REVIEWABLE:
        raise ValueError('Data ini tidak memiliki alur review.')
    if not can(u, 'review'):
        raise PermissionError('Anda tidak memiliki hak untuk mereview.')
    rec = find(entity, rid)
    if not rec or rec['deleted']:
        raise LookupError('Data tidak ditemukan.')
    if rec['status'] != 'Menunggu Review':
        raise ValueError(f'Status saat ini "{rec["status"]}" belum bisa direview.')
    decision = 'Disetujui' if decision == 'Disetujui' else 'Revisi'
    comment = (comment or '').strip()[:3000]
    if decision == 'Revisi' and not comment:
        raise ValueError('Tuliskan catatan revisi.')
    ok, rev = REVIEWABLE[entity]
    patch = {'status': ok if decision == 'Disetujui' else rev}
    if entity == 'work':
        if not can_decide_work(u, rec):
            raise PermissionError(f'Pekerjaan ini sedang berada di {user_name(rec["pic"])}. Hanya pemegang saat ini yang dapat memutuskan.')
        if decision == 'Disetujui':
            patch.update(progress=100, completed_at=today())
        if rec.get('pelaksana'):
            patch['pic'] = rec['pelaksana']
    else:
        maker = rec.get('pic') or rec.get('created_by')
        if maker == u['username'] and not can(u, 'override'):
            raise PermissionError('Anda tidak dapat menyetujui hasil kerja Anda sendiri.')
    after = update(entity, rid, patch, u)
    insert('reviews', dict(entity=entity, entity_id=rid, decision=decision, comment=comment, reviewer=u['username'], created_at=now()), u, log=False)
    audit(u, 'review_' + decision.lower(), entity, rid, comment[:300])
    if entity == 'work':
        alur(rid, 'Disetujui' if decision == 'Disetujui' else 'Dikembalikan untuk revisi', u['username'], after['pic'], comment, u)
        if decision == 'Disetujui':
            recur(after, u)
    to = [after.get('pic')] + (team_of(after) if entity == 'work' else [])
    notify(to, u, 'disetujui' if decision == 'Disetujui' else 'revisi',
           ('Disetujui: ' if decision == 'Disetujui' else 'Perlu revisi: ') + str(rec.get('title') or rec.get('judul') or rec.get('aoi'))[:120],
           comment[:300] or f'Direview oleh {u["full_name"]}', entity, rid)
    return after


def next_date(d, ulang):
    if not d:
        return ''
    if ulang == 'Mingguan':
        return add_days(d, 7)
    return add_months(d, ULANG_BULAN[ulang]) if ulang in ULANG_BULAN else ''


def recur(w, u):
    """Saat pekerjaan berulang selesai, buat periode berikutnya (sekali saja)."""
    if not w or not w.get('ulang') or w['ulang'] == 'Tidak' or w.get('ulang_next'):
        return None
    owner = w.get('pelaksana') or w['pic']
    rec = insert('work', dict(title=w['title'], category=w['category'], pic=owner, assignees=w['assignees'], priority=w['priority'],
                              status='Belum Dimulai', progress=0, start_date=next_date(w['start_date'], w['ulang']) if w['start_date'] else '',
                              deadline=next_date(w['deadline'] or today(), w['ulang']), notes=w['notes'], radar_ref=w['radar_ref'],
                              pemberi_tugas=w['pemberi_tugas'], ulang=w['ulang'], ulang_dari=w['id']), u)
    update('work', w['id'], {'ulang_next': rec['id']}, u, log=False)
    for s in q('SELECT title FROM subtasks WHERE work_id = ? AND deleted = 0 ORDER BY id', (w['id'],)):
        insert('subtasks', dict(work_id=rec['id'], title=s['title']), u, log=False)
    alur(rec['id'], f'Dibuat otomatis ({w["ulang"].lower()})', u['username'], owner, f'Lanjutan dari pekerjaan #{w["id"]}', u)
    notify([owner], u, 'tugas', 'Pekerjaan berulang: ' + w['title'], f'Periode berikutnya dibuat otomatis · tenggat {rec["deadline"] or "-"}', 'work', rec['id'])
    return rec


def sync_progress_from_subtasks(u, w):
    subs = q('SELECT done FROM subtasks WHERE work_id = ? AND deleted = 0', (w['id'],))
    if subs and w['status'] in SUBMITTABLE:
        pct = round(sum(1 for s in subs if s['done']) / len(subs) * 100)
        patch = {'progress': pct}
        if w['status'] == 'Belum Dimulai' and pct > 0:
            patch['status'] = 'Dalam Proses'
        update('work', w['id'], patch, u, log=False)


def add_comment(u, w, body):
    if not can(u, 'edit'):
        raise PermissionError('Anda tidak memiliki hak untuk menulis komentar.')
    body = (body or '').replace('\r\n', '\n').strip()
    if not body:
        raise ValueError('Komentar masih kosong.')
    if len(body) > 3000:
        raise ValueError('Komentar maksimal 3000 karakter.')
    aktif = {k for k, v in users_map().items() if v['is_active']}
    mentions = []
    for m in re.findall(r'@([a-z0-9._-]{3,30})', body, flags=re.I):
        un = m.lower()
        if un in aktif and un not in mentions and un != u['username']:
            mentions.append(un)
    insert('comments', dict(work_id=w['id'], body=body, mentions=','.join(mentions)), u, log=False)
    ringkas = body if len(body) <= 160 else body[:160] + '...'
    if mentions:
        notify(mentions, u, 'mention', f'{u["full_name"]} menyebut Anda di: {w["title"]}', ringkas, 'work', w['id'])
    terkait = [x for x in [w['pic'], w.get('pelaksana'), w.get('pemberi_tugas')] + team_of(w) if x and x not in mentions]
    notify(terkait, u, 'komentar', 'Komentar baru: ' + w['title'], f'{u["full_name"]}: {ringkas}', 'work', w['id'])


def review_pending(u):
    """Tugas review yang menunggu keputusan pengguna (tampil di lonceng sampai diputuskan)."""
    if not can(u, 'review'):
        return []
    out = []
    for w in q("SELECT id, title, pic, pelaksana, created_by, updated_at FROM work WHERE deleted = 0 AND status = 'Menunggu Review'"):
        if w['pic'] == u['username'] or not w['pelaksana']:
            out.append(dict(entity='work', url=f'/pekerjaan/{w["id"]}', title=w['title'], dari=w['pelaksana'] or w['pic'],
                            at=w['updated_at'], langsung=bool(w['pelaksana']) and w['pic'] == u['username']))
    for t, key, url in (('kajian', 'judul', '/kajian/{}'), ('aoi', 'aoi', '/aoi/{}/ubah')):
        for r in q(f"SELECT id, {key} AS title, pic, created_by, updated_at FROM {t} WHERE deleted = 0 AND status = 'Menunggu Review'"):
            out.append(dict(entity=t, url=url.format(r['id']), title=r['title'], dari=r['pic'] or r['created_by'], at=r['updated_at'], langsung=False))
    out.sort(key=lambda x: (not x['langsung'], str(x['at'])))
    return out[:30]


# ------------------------------------------------------------------ tahan / lanjutkan pekerjaan
def is_late(w, t=None):
    """Terlambat = belum selesai, tidak sedang ditahan, dan tenggat sudah lewat."""
    t = t or today()
    return w['status'] not in ('Selesai', 'Ditahan') and bool(w.get('deadline')) and w['deadline'] < t


def _hold_notify(w, u, title, body):
    to = [x for x in dict.fromkeys([w['pic'], w.get('pelaksana'), w.get('pemberi_tugas')] + team_of(w)) if x and x != u['username']]
    if to:
        notify(to, u, 'tugas', title, body, 'work', w['id'])


def hold_work(u, w, alasan):
    """Tahan pekerjaan: hitungan terlambat berhenti sampai dilanjutkan."""
    from .helpers import days_to
    if not can(u, 'edit'):
        raise PermissionError('Anda tidak memiliki hak untuk menahan pekerjaan.')
    guard_work_edit(u, w, {})
    if w['status'] not in HOLDABLE:
        raise ValueError(f'Pekerjaan berstatus "{w["status"]}" tidak bisa ditahan.'
                         + (' Kembalikan dulu ke PIC lewat keputusan review.' if w['status'] == 'Menunggu Review' else ''))
    alasan = (alasan or '').strip()[:500]
    if len(alasan) < 5:
        raise ValueError('Tuliskan alasan penahanan (minimal 5 karakter).')
    hari = today()
    rec = update('work', w['id'], {'status': 'Ditahan', 'hold_since': hari, 'hold_reason': alasan, 'hold_prev': w['status']}, u)
    sisa = days_to(w['deadline']) if w['deadline'] else None
    ket = '' if sisa is None else (f' (saat ditahan sudah terlambat {-sisa} hari)' if sisa < 0 else f' (sisa {sisa} hari saat ditahan)')
    alur(w['id'], 'Ditahan', w['pic'], w['pic'], alasan + ket, u)
    _hold_notify(w, u, 'Pekerjaan ditahan: ' + w['title'], f'Oleh {u["full_name"]}: {alasan[:200]}')
    return rec


def resume_work(u, w, catatan=''):
    """Lanjutkan pekerjaan: tenggat digeser sebanyak hari penahanan sehingga sisa waktunya tetap."""
    from datetime import date
    if not can(u, 'edit'):
        raise PermissionError('Anda tidak memiliki hak untuk melanjutkan pekerjaan.')
    guard_work_edit(u, w, {})
    if w['status'] != 'Ditahan':
        raise ValueError('Pekerjaan ini tidak sedang ditahan.')
    hari = today()
    try:
        lama = max(0, (date.fromisoformat(hari) - date.fromisoformat(str(w['hold_since'])[:10])).days) if w.get('hold_since') else 0
    except ValueError:
        lama = 0
    patch = {'status': w['hold_prev'] if w.get('hold_prev') in HOLDABLE else 'Dalam Proses',
             'hold_since': '', 'hold_reason': '', 'hold_prev': '', 'hold_days': int(w.get('hold_days') or 0) + lama}
    if w['deadline'] and lama > 0:
        if not w.get('deadline_awal'):
            patch['deadline_awal'] = w['deadline']
        patch['deadline'] = add_days(w['deadline'], lama)
    rec = update('work', w['id'], patch, u)
    catatan = (catatan or '').strip()[:300]
    ket = f'Ditahan {lama} hari' + (f', tenggat digeser dari {w["deadline"]} ke {patch["deadline"]}' if 'deadline' in patch else '') + (f'. {catatan}' if catatan else '')
    alur(w['id'], 'Dilanjutkan', w['pic'], w['pic'], ket, u)
    _hold_notify(w, u, 'Pekerjaan dilanjutkan: ' + w['title'], ket)
    return rec
