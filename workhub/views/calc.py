"""Kalkulator Risiko (perhitungan di browser; server menyimpan riwayat)."""
import json

from flask import Blueprint, jsonify, render_template, request

from ..db import audit, find, insert, q, update
from ..helpers import time_ago, user_name
from ..security import can, current_user, perm_required

bp = Blueprint('calc', __name__)
JENIS = ['cba', 'zscore', 'appetite', 'var', 'skor', 'lain']


@bp.route('/kalkulator')
@perm_required('view')
def index():
    return render_template('calc.html')


@bp.route('/api/kalkulasi')
@perm_required('view')
def history():
    rows = q('SELECT * FROM kalkulasi WHERE deleted = 0 ORDER BY id DESC LIMIT 200')
    u = current_user()
    return jsonify(ok=True, rows=[dict(id=r['id'], jenis=r['jenis'], judul=r['judul'], input=r['input'], ringkasan=r['ringkasan'],
                                       oleh=user_name(r['created_by']), ago=time_ago(r['created_at']),
                                       can_del=r['created_by'] == u['username'] or can(u, 'manage')) for r in rows])


@bp.route('/api/kalkulasi', methods=['POST'])
@perm_required('edit')
def save():
    u = current_user()
    d = request.get_json(silent=True) or {}
    jenis, judul = str(d.get('jenis', '')), str(d.get('judul', '')).strip()[:150]
    if jenis not in JENIS:
        return jsonify(ok=False, error='Jenis perhitungan tidak dikenal.'), 400
    if not judul:
        return jsonify(ok=False, error='Isi nama perhitungan.'), 400
    inp = json.dumps(d.get('input') or {}, ensure_ascii=False)
    if len(inp) > 40000:
        return jsonify(ok=False, error='Data input terlalu besar.'), 400
    r = insert('kalkulasi', dict(jenis=jenis, judul=judul, input=inp, ringkasan=str(d.get('ringkasan', ''))[:500]), u, log=False)
    audit(u, 'simpan_kalkulasi', 'kalkulasi', r['id'], {'jenis': jenis, 'judul': judul})
    return jsonify(ok=True, id=r['id'])


@bp.route('/api/kalkulasi/<int:rid>/hapus', methods=['POST'])
@perm_required('view')
def delete(rid):
    u = current_user()
    r = find('kalkulasi', rid)
    if not r or r['deleted']:
        return jsonify(ok=False, error='Perhitungan tidak ditemukan.'), 404
    if r['created_by'] != u['username'] and not can(u, 'manage'):
        return jsonify(ok=False, error='Hanya pembuat yang dapat menghapus perhitungan ini.'), 403
    update('kalkulasi', rid, {'deleted': 1}, u, log=False)
    return jsonify(ok=True)
