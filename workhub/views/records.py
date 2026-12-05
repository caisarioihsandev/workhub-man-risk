"""Modul data umum: Kajian Risiko, Tindak Lanjut, Area of Improvement Risk Maturity Index (AOI RMI), Dokumen."""
import json

from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for

from .. import aoi as AOI
from .. import services as S
from ..constants import MODULES
from ..db import audit, find, insert, q, soft_delete, today, update
from ..forms import clean
from ..helpers import active_users, enums
from ..security import can, current_user, login_required, perm_required

bp = Blueprint('records', __name__)


def _list(mod):
    cfg = MODULES[mod]
    a = request.args
    qs, st = a.get('q', '').strip().lower(), a.get('st', '')
    rows = q(f'SELECT * FROM {mod} WHERE deleted = 0 ORDER BY id DESC')
    extra = {}
    if mod == 'aoi':
        years = sorted({r['tahun'] for r in rows if r['tahun']}, reverse=True)
        yr = a.get('yr') or (str(years[0]) if years else '')
        if yr and int(yr) not in years:
            yr = str(years[0]) if years else ''
        in_year = [r for r in rows if not yr or str(r['tahun']) == yr]
        gel = a.get('gel', '')
        rows = [r for r in in_year if not gel or str(r.get('gelombang') or '').startswith(gel)]
        rows.sort(key=lambda r: (r['urutan'] or 9999, str(r['dimensi']) + str(r['parameter'])))
        selesai = sum(1 for r in rows if r['status'] == 'Selesai')
        extra = dict(years=years, yr=yr, gel=gel, aoi_done=selesai,
                     gel_counts={g: sum(1 for r in in_year if str(r.get('gelombang') or '').startswith(g)) for g in ('Gelombang 1', 'Gelombang 2', 'Gelombang 3')})
    if qs:
        rows = [r for r in rows if qs in ' '.join(str(r.get(k) or '') for k in cfg['search']).lower()]
    allrows = rows
    if st == '_late':
        rows = [r for r in rows if r.get(cfg.get('due_key')) and r[cfg['due_key']] < today() and r.get('status') not in cfg.get('done', [])]
    elif st:
        rows = [r for r in rows if str(r.get(cfg['status_key'])) == st]
    counts = {}
    for r in allrows:
        counts[r.get(cfg['status_key'])] = counts.get(r.get(cfg['status_key']), 0) + 1
    late = sum(1 for r in allrows if cfg.get('due_key') and r.get(cfg['due_key']) and r[cfg['due_key']] < today()
               and r.get('status') not in cfg.get('done', []))
    return render_template('records/list.html', mod=mod, cfg=cfg, rows=rows, total=len(allrows), counts=counts, late=late,
                           statuses=enums()[cfg['statuses']], qs=a.get('q', ''), st=st, **extra)


@bp.route('/kajian')
@perm_required('view')
def kajian():
    return _list('kajian')


@bp.route('/tindak-lanjut')
@perm_required('view')
def rekom():
    return _list('rekom')


@bp.route('/aoi')
@perm_required('view')
def aoi():
    return _list('aoi')


@bp.route('/dokumen')
@perm_required('view')
def docs():
    return _list('docs')


LIST_EP = {'kajian': 'records.kajian', 'rekom': 'records.rekom', 'aoi': 'records.aoi', 'docs': 'records.docs'}
SLUG = {'kajian': 'kajian', 'tindak-lanjut': 'rekom', 'aoi': 'aoi', 'dokumen': 'docs'}


def _mod(slug):
    if slug not in SLUG:
        abort(404)
    return SLUG[slug]


@bp.route('/<slug>/baru', methods=['GET', 'POST'])
@bp.route('/<slug>/<int:rid>/ubah', methods=['GET', 'POST'])
@perm_required('view')
def form(slug, rid=None):
    mod = _mod(slug)
    cfg = MODULES[mod]
    u = current_user()
    rec = find(mod, rid) if rid else None
    if rid and (not rec or rec['deleted']):
        abort(404)
    readonly = not can(u, 'edit')
    data = dict(rec) if rec else dict(cfg.get('defaults', {}), **{k: v for k, v in request.args.items() if k in ('sumber', 'sumber_id')})
    if request.method == 'POST' and not readonly:
        try:
            vals = clean(cfg['fields'], request.form, before=rec, defaults=None if rec else cfg.get('defaults'))
            if cfg.get('review'):
                S.close_guard(u, rec, vals.get('status', rec['status'] if rec else ''), cfg['closed'], cfg['singular'])
            if mod == 'kajian' and vals.get('tgl_permintaan') and vals.get('tgl_opini') and vals['tgl_opini'] < vals['tgl_permintaan']:
                raise ValueError('Tanggal opini tidak boleh sebelum tanggal permintaan.')
            if mod == 'rekom':
                stt = vals.get('status', rec['status'] if rec else 'Terbuka')
                vals['closed_at'] = (rec.get('closed_at') if rec and rec.get('closed_at') else today()) if stt in ('Selesai', 'Tidak Relevan') else ''
            if mod == 'aoi':
                AOI.prioritize(vals, rec)
            saved = update(mod, rid, vals, u) if rec else insert(mod, vals, u)
            if mod == 'aoi' and not request.form.get('urutan'):
                AOI.rerank(saved['tahun'], u)
            flash(f'{cfg["singular"].capitalize()} tersimpan.', 'ok')
            nxt = request.form.get('next')
            return redirect(nxt if nxt and nxt.startswith('/') else url_for(LIST_EP[mod]))
        except (ValueError, PermissionError) as e:
            flash(str(e), 'error')
            data.update({k: request.form.get(k) for k in request.form})
    reviews = q('SELECT * FROM reviews WHERE entity = ? AND entity_id = ? ORDER BY id DESC', (mod, rid)) if rid and cfg.get('review') else []
    docs = []
    can_review = bool(rec and cfg.get('review') and rec['status'] == 'Menunggu Review' and can(u, 'review')
                      and ((rec.get('pic') or rec.get('created_by')) != u['username'] or can(u, 'override')))
    return render_template('records/form.html', mod=mod, slug=slug, cfg=cfg, rec=rec, data=data, readonly=readonly,
                           reviews=reviews, can_review=can_review, docs=docs)


@bp.route('/<slug>/<int:rid>/hapus', methods=['POST'])
@perm_required('delete')
def delete(slug, rid):
    mod = _mod(slug)
    rec = find(mod, rid)
    if rec and not rec['deleted']:
        soft_delete(mod, rid, current_user())
        flash('Data dihapus.', 'ok')
    return redirect(url_for(LIST_EP[mod]))


@bp.route('/<slug>/<int:rid>/ajukan', methods=['POST'])
@perm_required('edit')
def submit(slug, rid):
    mod = _mod(slug)
    if not MODULES[mod].get('review'):
        abort(404)
    rec = find(mod, rid)
    if rec and rec['status'] in ('Draft', 'Terbuka', 'Dalam Proses', 'Revisi'):
        update(mod, rid, {'status': 'Menunggu Review'}, current_user())
        from ..notify import notify
        from ..helpers import active_users
        notify([x['username'] for x in active_users(['manager', 'vp'])], current_user(), 'review',
               'Menunggu review: ' + str(rec.get('judul') or rec.get('aoi'))[:120], f'Diajukan oleh {current_user()["full_name"]}', mod, rid)
        flash('Diajukan untuk review.', 'ok')
    return redirect(request.form.get('next') or url_for(LIST_EP[mod]))


@bp.route('/<slug>/<int:rid>/review', methods=['POST'])
@perm_required('review')
def review(slug, rid):
    mod = _mod(slug)
    try:
        S.review(current_user(), mod, rid, request.form.get('decision'), request.form.get('comment'))
        flash('Keputusan review tersimpan.', 'ok')
    except (ValueError, PermissionError, LookupError) as e:
        flash(str(e), 'error')
    return redirect(request.form.get('next') or url_for(LIST_EP[mod]))


@bp.route('/kajian/<int:rid>')
@perm_required('view')
def kajian_detail(rid):
    k = find('kajian', rid)
    if not k or k['deleted']:
        abort(404)
    rek = q("SELECT * FROM rekom WHERE deleted = 0 AND sumber = 'Kajian Risiko' AND sumber_id = ? ORDER BY id", (rid,))
    reviews = q("SELECT * FROM reviews WHERE entity = 'kajian' AND entity_id = ? ORDER BY id DESC", (rid,))
    w = find('work', k['work_id']) if k['work_id'] else None
    u = current_user()
    can_review = k['status'] == 'Menunggu Review' and can(u, 'review') and ((k['pic'] or k['created_by']) != u['username'] or can(u, 'override'))
    return render_template('records/kajian_detail.html', k=k, rek=rek, reviews=reviews, w=w, can_review=can_review)


# ------------------------------------------------------------- impor AOI dari Excel
@bp.route('/aoi/template.xlsx')
@perm_required('view')
def aoi_template():
    return Response(AOI.build_template(), mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': 'attachment; filename=Template_Impor_AOI_RMI.xlsx'})


@bp.route('/aoi/impor', methods=['GET', 'POST'])
@perm_required('edit')
def aoi_impor():
    u = current_user()
    pics = active_users(['manager', 'vp', 'staf'])
    opt = dict(tahun=request.form.get('tahun', ''), pic=request.form.get('pic', u['username']), mode=request.form.get('mode', 'skip'),
               target_dari=request.form.get('target_dari', '1' if request.method == 'GET' else ''), mulai=request.form.get('mulai') or today())
    parsed, fname = None, ''
    if request.method == 'POST':
        f = request.files.get('file')
        if not f or not f.filename:
            flash('Pilih file Excel (.xlsx) terlebih dahulu.', 'error')
        elif not f.filename.lower().endswith(('.xlsx', '.xlsm')):
            flash('Pilih file Excel (.xlsx).', 'error')
        else:
            fname = f.filename
            try:
                parsed = AOI.parse_workbook(f.read(), opt, u, reviewer=can(u, 'review'))
            except ValueError as e:
                flash(str(e), 'error')
    payload = ''
    if parsed:
        ok = [{k: v for k, v in r.items() if k == '_row' or not k.startswith('_')} for r in parsed['rows'] if not r.get('_err')]
        payload = json.dumps(ok, ensure_ascii=False, default=str)
    return render_template('records/aoi_impor.html', opt=opt, pics=pics, parsed=parsed, fname=fname, payload=payload,
                           n_ok=sum(1 for r in (parsed or {}).get('rows', []) if not r.get('_err')))


@bp.route('/aoi/impor/simpan', methods=['POST'])
@perm_required('edit')
def aoi_impor_simpan():
    u = current_user()
    try:
        rows = json.loads(request.form.get('payload') or '[]')
        if not isinstance(rows, list):
            raise ValueError('Data impor tidak valid.')
        res = AOI.import_rows(u, rows, request.form.get('mode', 'skip'), request.form.get('file', ''))
    except (ValueError, PermissionError) as e:
        flash(str(e), 'error')
        return redirect(url_for('records.aoi_impor'))
    msg = f'Impor selesai: {res["added"]} AOI ditambahkan'
    msg += (f', {res["updated"]} diperbarui' if res['updated'] else '') + (f', {res["skipped"]} dilewati (sudah ada)' if res['skipped'] else '') + '.'
    flash(msg, 'ok')
    if res['errors']:
        flash(f'{len(res["errors"])} baris ditolak: ' + '; '.join(f'baris {x["row"]} ({x["error"]})' for x in res['errors'][:5])
              + ('; ...' if len(res['errors']) > 5 else ''), 'error')
    yr = next((r.get('tahun') for r in rows if r.get('tahun')), '')
    return redirect(url_for('records.aoi', yr=yr) if yr else url_for('records.aoi'))


# ------------------------------------------------------------- unggah folder/file menjadi kajian
@bp.route('/kajian/unggah')
@login_required
def kajian_unggah():
    u = current_user()
    if not can(u, 'edit'):
        abort(403)
    from ..helpers import enums
    e = enums()
    statuses = [x for x in e['statusKajian'] if can(u, 'review') or x != 'Final']
    return render_template('records/kajian_unggah.html', statuses=statuses, def_status='Final' if can(u, 'review') else 'Menunggu Review')


@bp.route('/api/kajian', methods=['POST'])
@login_required
def api_kajian_create():
    from flask import jsonify
    u = current_user()
    if not can(u, 'edit'):
        return jsonify(ok=False, error='Anda tidak memiliki hak untuk menambah kajian.'), 403
    cfg = MODULES['kajian']
    try:
        vals = clean(cfg['fields'], request.form, defaults=cfg.get('defaults'))
        S.close_guard(u, None, vals.get('status', ''), cfg['closed'], cfg['singular'])
        rec = insert('kajian', vals, u)
    except (ValueError, PermissionError) as e:
        return jsonify(ok=False, error=str(e)), 400
    return jsonify(ok=True, id=rec['id'] if isinstance(rec, dict) else rec)
