"""Unggah file dan impor folder. File masuk ke folder fitur masing-masing,
di Google Drive (bila WORKHUB_DRIVE diisi) atau di server ini."""
import os
from urllib.parse import quote

from flask import Blueprint, abort, current_app, jsonify, render_template, request, send_from_directory
from werkzeug.utils import secure_filename

from .. import storage as ST
from ..db import audit, find
from ..services import can_edit_work
from ..security import can, current_user, login_required

bp = Blueprint('files', __name__)
ALLOWED = {'pdf', 'doc', 'docx', 'xls', 'xlsx', 'xlsm', 'ppt', 'pptx', 'csv', 'txt', 'rtf', 'odt', 'ods', 'odp',
           'png', 'jpg', 'jpeg', 'gif', 'webp', 'zip', 'msg', 'eml'}
MAX_FILES_PER_FOLDER = 300


def _ext(name):
    return name.rsplit('.', 1)[-1].lower() if '.' in name else ''


def _can_upload(u):
    return can(u, 'edit')


@bp.route('/api/unggah/folder', methods=['POST'])
@login_required
def folder_start():
    """Langkah 1 impor folder: buat folder baru di dalam folder fitur."""
    u = current_user()
    if not _can_upload(u):
        return jsonify(ok=False, error='Anda tidak memiliki hak untuk mengunggah file.'), 403
    fitur = request.form.get('fitur', '')
    if fitur not in ST.FITUR:
        return jsonify(ok=False, error='Fitur tujuan tidak dikenal.'), 400
    try:
        jumlah = int(request.form.get('jumlah') or 0)
    except ValueError:
        jumlah = 0
    if jumlah > MAX_FILES_PER_FOLDER:
        return jsonify(ok=False, error=f'Folder berisi {jumlah} file. Maksimal {MAX_FILES_PER_FOLDER} file per impor.'), 400
    try:
        r = ST.start_batch(u, fitur, request.form.get('nama') or 'Folder')
    except ST.StorageError as e:
        return jsonify(ok=False, error=str(e)), 502
    audit(u, 'impor_folder', 'file', changes={'nama': r['name'], 'fitur': ST.FITUR[fitur], 'jumlah': jumlah})
    return jsonify(ok=True, **r)


@bp.route('/api/unggah', methods=['POST'])
@login_required
def upload():
    u = current_user()
    if not _can_upload(u):
        return jsonify(ok=False, error='Anda tidak memiliki hak untuk mengunggah file.'), 403
    f = request.files.get('file')
    if not f or not f.filename:
        return jsonify(ok=False, error='Pilih file terlebih dahulu.'), 400
    relpath = request.form.get('path') or ''
    name = os.path.basename((relpath or f.filename).replace('\\', '/'))
    if _ext(name) not in ALLOWED:
        return jsonify(ok=False, error=f'Jenis file "{name}" tidak diizinkan. Gunakan PDF, Office, gambar, CSV, TXT, email, atau ZIP.'), 400
    fitur = request.form.get('fitur') or 'pekerjaan'
    batch = request.form.get('batch') or None
    if not batch and fitur not in ST.FITUR:
        return jsonify(ok=False, error='Fitur tujuan tidak dikenal.'), 400
    work_id = None
    if not batch and fitur == 'pekerjaan' and request.form.get('work_id') is not None:
        work_id = request.form.get('work_id', type=int)
        if not work_id:
            return jsonify(ok=False, error='Simpan pekerjaan sebelum mengunggah lampiran.'), 400
        work = find('work', work_id)
        if not work or work['deleted']:
            return jsonify(ok=False, error='Pekerjaan tidak ditemukan.'), 404
        if not can_edit_work(u, work):
            return jsonify(ok=False, error='Anda tidak dapat mengunggah lampiran untuk pekerjaan ini.'), 403
    try:
        r = ST.save_upload(u, f, fitur, batch=batch, relpath=relpath or None, work_id=work_id)
    except ST.StorageError as e:
        return jsonify(ok=False, error=str(e)), 502
    except Exception as e:  # kegagalan jaringan / API Google
        current_app.logger.exception('Unggah gagal')
        return jsonify(ok=False, error='Gagal menyimpan file: ' + str(e)[:200]), 502
    if not batch:
        audit(u, 'unggah', 'file', changes={'nama': r['name'], 'folder': r['fitur']})
    return jsonify(ok=True, **{k: r[k] for k in ('url', 'name', 'fitur')})


# ------------------------------------------------------------- unduh (mode server lokal)
def _local_base():
    return os.path.realpath(current_app.config['UPLOAD_FOLDER'])


def _safe_local(rel):
    parts = [p for p in rel.split('/') if p]
    if any(p in ('.', '..') or p != ST.clean_name(p, '') for p in parts):
        abort(404)
    full = os.path.realpath(os.path.join(_local_base(), *parts)) if parts else _local_base()
    if full != _local_base() and not full.startswith(_local_base() + os.sep):
        abort(404)
    return full


@bp.route('/files/folder/', defaults={'rel': ''})
@bp.route('/files/folder/<path:rel>')
@login_required
def folder_view(rel):
    if not can(current_user(), 'view'):
        abort(403)
    root = ST.clean_name(ST.root_name())
    full = _safe_local(root + '/' + rel if rel else root)
    if not os.path.isdir(full):
        abort(404)
    items = []
    for n in sorted(os.listdir(full), key=lambda x: (not os.path.isdir(os.path.join(full, x)), x.lower())):
        p = os.path.join(full, n)
        sub = (rel + '/' if rel else '') + n
        items.append({'name': n, 'dir': os.path.isdir(p), 'size': None if os.path.isdir(p) else os.path.getsize(p),
                      'url': '/files/folder/' + quote(sub) if os.path.isdir(p) else '/files/' + quote(root + '/' + sub)})
    crumbs, acc = [], ''
    for part in [x for x in rel.split('/') if x]:
        acc = (acc + '/' if acc else '') + part
        crumbs.append((part, '/files/folder/' + quote(acc)))
    return render_template('folder.html', items=items, crumbs=crumbs, root=root)


@bp.route('/files/<path:name>')
@login_required
def download(name):
    if not can(current_user(), 'view'):
        abort(403)
    if '/' not in name:  # file lama (versi pertama, tersimpan datar)
        safe = secure_filename(name)
        if safe != name:
            abort(404)
        return send_from_directory(_local_base(), safe, as_attachment=False)
    full = _safe_local(name)
    if not os.path.isfile(full):
        abort(404)
    return send_from_directory(os.path.dirname(full), os.path.basename(full), as_attachment=False)


# ------------------------------------------------------------- jelajah berkas di baris data
BERKAS_TABLES = {'kajian': 'drive_url', 'work': 'drive_url', 'docs': 'drive_url', 'rekom': 'bukti_url', 'aoi': 'bukti_url'}


def _berkas_rec(table, rid):
    from ..db import find
    u = current_user()
    if not can(u, 'view'):
        abort(403)
    field = BERKAS_TABLES.get(table)
    rec = find(table, rid) if field else None
    if not rec or rec.get('deleted'):
        abort(404)
    return u, rec[field] or ''


@bp.route('/api/berkas/<table>/<int:rid>')
@login_required
def berkas(table, rid):
    _, url = _berkas_rec(table, rid)
    try:
        r = ST.browse(url, request.args.get('f', ''))
    except (ST.BerkasError, ST.StorageError) as e:
        return jsonify(ok=False, error=str(e)), 404
    except Exception as e:
        current_app.logger.exception('Gagal membuka berkas')
        return jsonify(ok=False, error='Gagal membuka folder: ' + str(e)[:200]), 502
    for f in r.get('files', []):
        f['download'] = f'/api/berkas/{table}/{rid}/unduh?f=' + quote(f['id'], safe='')
    return jsonify(ok=True, **r)


@bp.route('/api/berkas/<table>/<int:rid>/unduh')
@login_required
def berkas_unduh(table, rid):
    from flask import Response, send_file
    u, url = _berkas_rec(table, rid)
    try:
        name, mime, data = ST.fetch_file(url, request.args.get('f', ''))
    except (ST.BerkasError, ST.StorageError) as e:
        abort(404, str(e))
    audit(u, 'unduh', table, rid, {'nama': name})
    if isinstance(data, str):
        return send_file(data, mimetype=mime, as_attachment=True, download_name=name)
    from urllib.parse import quote as q
    return Response(data, mimetype=mime, headers={'Content-Disposition': f"attachment; filename*=UTF-8''{q(name)}"})
