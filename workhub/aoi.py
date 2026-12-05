"""Area of Improvement Risk Maturity Index (AOI RMI): prioritas tindak lanjut, impor Excel, dan template impor.

Aturan prioritas sama dengan template pemetaan dan versi Apps Script:
  Urgensi        = 6 - Skor Parameter
  Skor Prioritas = 0,6 x Urgensi + 0,4 x Kemudahan   (bobot dan ambang bisa diubah di Pengaturan)
  Kuadran        : urgensi dan kemudahan >= 4 -> 1, hanya urgensi -> 2, hanya kemudahan -> 3, lainnya -> 4
  Gelombang      : kuadran 1 -> 0-3 bulan, kuadran 2 dan 3 -> 3-9 bulan, kuadran 4 -> 9-12 bulan
  Urutan         : peringkat skor prioritas per tahun (seri: nomor di pemetaan, lalu id)
"""
import io
import re
from datetime import date, datetime

from .db import audit, find, insert, q, setting, update
from .forms import clean
from .helpers import add_months, users_map
from .security import can

KUADRAN = ['1. Kerjakan dulu (cepat dan penting)', '2. Proyek strategis (penting, butuh sumber daya)',
           '3. Sambil jalan (mudah, dampak lebih kecil)', '4. Jadwalkan atau pantau']
GELOMBANG = ['Gelombang 1 (0-3 bulan)', 'Gelombang 2 (3-9 bulan)', 'Gelombang 2 (3-9 bulan)', 'Gelombang 3 (9-12 bulan)']
JENIS = ['Dokumen', 'Jadwal rutin', 'Pelatihan', 'Program', 'Koordinasi', 'Struktur organisasi', 'Sistem']
IMPORT_MAX = 500

# (judul kolom template, field, lebar, jenis) jenis: in = diisi, f = rumus, opt = opsional
COLS = [
    ('No', 'no_ref', 5, 'in'), ('Tahun', 'tahun', 7, 'in'), ('Dimensi', 'dimensi', 24, 'in'), ('Parameter', 'parameter', 34, 'in'),
    ('Skor Parameter', 'skor_awal', 9, 'in'), ('Rekomendasi (dari laporan)', 'aoi', 46, 'in'), ('Paket Tindakan', 'rencana_aksi', 28, 'in'),
    ('Jenis Tindakan', 'jenis_tindakan', 14, 'in'), ('Bukti / hasil yang disiapkan', 'bukti_rencana', 34, 'in'),
    ('PIC usulan', 'unit_pj', 20, 'in'), ('Estimasi (minggu)', 'estimasi_minggu', 9, 'in'), ('Urgensi (1-5)', 'urgensi', 9, 'f'),
    ('Kemudahan (1-5)', 'kemudahan', 10, 'in'), ('Alasan penilaian kemudahan', 'alasan_kemudahan', 30, 'in'),
    ('Skor Prioritas', 'skor_prioritas', 9, 'f'), ('Urutan', 'urutan', 7, 'f'), ('Kuadran', 'kuadran', 26, 'f'),
    ('Gelombang', 'gelombang', 20, 'f'), ('Status', 'status', 10, 'in'), ('PIC tim MR', 'pic', 16, 'opt'),
    ('Target selesai', 'target_date', 12, 'opt'), ('Skor target', 'skor_target', 8, 'opt'), ('Catatan', 'catatan', 26, 'opt'),
]
ALIAS = {'rekomendasi': 'aoi', 'area of improvement': 'aoi', 'aoi': 'aoi', 'uraian aoi': 'aoi', 'rencana aksi': 'rencana_aksi',
         'unit penanggung jawab': 'unit_pj', 'unit pj': 'unit_pj', 'skor': 'skor_awal', 'skor awal': 'skor_awal', 'pic': 'pic',
         'target': 'target_date', 'tenggat': 'target_date', 'bukti': 'bukti_rencana', 'no.': 'no_ref'}


def _num(v):
    try:
        return float(str(v).replace(',', '.'))
    except (TypeError, ValueError):
        return None


def _setting_num(key, default):
    v = _num(setting(key, ''))
    return v if v and v > 0 else default


def _empty(v):
    return v is None or v == ''


def prioritize(o, before=None):
    """Lengkapi urgensi, skor prioritas, kuadran, dan gelombang bila kosong atau bila masukannya berubah (o diubah langsung)."""
    before = before or {}
    g = lambda k: o[k] if k in o else before.get(k)
    changed = lambda k: k in o and str('' if o[k] is None else o[k]) != str('' if before.get(k) is None else before.get(k))
    masukan = changed('skor_awal') or changed('urgensi') or changed('kemudahan')
    skor, urg, kem = _num(g('skor_awal')), g('urgensi'), g('kemudahan')
    if (_empty(urg) or (changed('skor_awal') and not changed('urgensi'))) and skor is not None and 1 <= skor <= 5:
        urg = 6 - skor
        o['urgensi'] = int(urg) if float(urg).is_integer() else urg
    urg, kem = _num(urg), _num(kem)
    if urg is None or kem is None:
        return o
    if not (1 <= urg <= 5 and 1 <= kem <= 5):
        raise ValueError('Urgensi dan kemudahan harus bernilai 1 sampai 5.')
    bu, bk = _setting_num('AOI_BOBOT_URGENSI', 0.6), _setting_num('AOI_BOBOT_KEMUDAHAN', 0.4)
    tu, tk = _setting_num('AOI_AMBANG_URGENSI', 4), _setting_num('AOI_AMBANG_KEMUDAHAN', 4)
    qd = 0 if urg >= tu and kem >= tk else 1 if urg >= tu else 2 if kem >= tk else 3
    if masukan or _empty(g('skor_prioritas')):
        o['skor_prioritas'] = round(bu * urg + bk * kem + 1e-9, 2)
    if masukan or not g('kuadran'):
        o['kuadran'] = KUADRAN[qd]
    if masukan or not g('gelombang'):
        o['gelombang'] = GELOMBANG[qd]
    return o


def key_of(r):
    n = lambda x: re.sub(r'\s+', ' ', str(x or '')).strip().lower()
    return f'{int(_num(r.get("tahun")) or 0)}|{n(r.get("parameter"))}|{n(r.get("aoi"))[:160]}'


def rerank(tahun, user, exclude_obj=None):
    """Hitung ulang urutan prioritas satu tahun penilaian dan simpan yang berubah."""
    rows = q('SELECT id, no_ref, skor_prioritas, urutan FROM aoi WHERE deleted = 0 AND tahun = ? AND skor_prioritas IS NOT NULL', (tahun,))
    rows.sort(key=lambda r: (-(r['skor_prioritas'] or 0), r['no_ref'] if r['no_ref'] is not None else 1e6, r['id']))
    n = 0
    for i, r in enumerate(rows, start=1):
        if r['urutan'] != i:
            update('aoi', r['id'], {'urutan': i}, user, log=False)
            n += 1
    return n


def import_rows(u, rows, mode='skip', file=''):
    """Simpan baris hasil baca Excel (dict per field). Mengembalikan ringkasan added/updated/skipped/errors."""
    from .constants import MODULES
    if not can(u, 'edit'):
        raise PermissionError('Anda tidak memiliki hak untuk menambah AOI.')
    if not rows:
        raise ValueError('Tidak ada baris untuk diimpor.')
    if len(rows) > IMPORT_MAX:
        raise ValueError(f'Maksimal {IMPORT_MAX} AOI per impor.')
    cfg = MODULES['aoi']
    fields = [f for f in cfg['fields'] if f['k'] != 'urutan']
    existing = {key_of(r): r for r in q('SELECT * FROM aoi WHERE deleted = 0')}
    um = users_map()
    added = updated = skipped = 0
    errors, seen, years = [], set(), set()
    for i, raw in enumerate(rows):
        nomor = raw.get('_row') or i + 1
        try:
            data = {k: ('' if v is None else str(v)) for k, v in raw.items() if not k.startswith('_') and k != 'urutan'}
            if not data.get('pic'):
                data['pic'] = u['username']
            p = um.get(data['pic'])
            if not p or not p['is_active']:
                raise ValueError(f'PIC tim MR "{data["pic"]}" tidak dikenal.')
            key = key_of(data)
            if key in seen:
                skipped += 1
                continue
            seen.add(key)
            before = existing.get(key)
            if before and mode != 'update':
                skipped += 1
                continue
            vals = clean(fields, data, before=before, defaults=None if before else cfg.get('defaults'))
            if vals.get('status') == 'Selesai' and not can(u, 'review') and (not before or before['status'] != 'Selesai'):
                vals['status'] = 'Menunggu Review'
            prioritize(vals, before)
            if before:
                update('aoi', before['id'], vals, u)
                updated += 1
            else:
                insert('aoi', vals, u)
                added += 1
            years.add(vals.get('tahun') or (before or {}).get('tahun'))
        except (ValueError, PermissionError) as e:
            errors.append({'row': nomor, 'error': str(e)})
    for th in years:
        if th:
            rerank(th, u)
    if added or updated:
        audit(u, 'impor', 'aoi', '', {'ditambah': added, 'diperbarui': updated, 'dilewati': skipped, 'gagal': len(errors), 'file': str(file)[:120]})
    return dict(added=added, updated=updated, skipped=skipped, errors=errors)


# ------------------------------------------------------------------ membaca file Excel
def _norm(h):
    return re.sub(r'\s+', ' ', str('' if h is None else h)).strip().lower()


def head_map(headers):
    exact = {_norm(h): f for h, f, _, _ in COLS}
    out = []
    for h in headers:
        n = _norm(h)
        if not n:
            out.append(None)
        elif n in exact:
            out.append(exact[n])
        elif n in ALIAS:
            out.append(ALIAS[n])
        else:
            hit = next((f for hh, f, _, _ in COLS if n.startswith(re.sub(r'\s*\(.*\)$', '', _norm(hh)))), None)
            out.append(hit)
    return out


def _ymd(v):
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    return v


def parse_workbook(data, opt, user, reviewer=False):
    """Baca .xlsx (bytes). opt: tahun, pic, target_dari (bool), mulai (YYYY-MM-DD).
    Mengembalikan dict(sheet, rows, year, mapped). Baris bermasalah diberi _err, catatan diberi _warn."""
    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    except Exception:
        raise ValueError('File tidak bisa dibaca. Pastikan formatnya Excel (.xlsx).')
    sheet = grid = None
    hi = -1
    for ws in wb.worksheets:
        g = [list(r) for r in ws.iter_rows(values_only=True)]
        for i, row in enumerate(g[:15]):
            m = head_map(row)
            if 'aoi' in m and ('parameter' in m or 'dimensi' in m):
                sheet, grid, hi = ws.title, g, i
                break
        if grid:
            break
    if not grid:
        raise ValueError('Judul kolom tidak ditemukan. Pastikan ada kolom "Parameter" dan "Rekomendasi (dari laporan)" seperti di template.')
    mp = head_map(grid[hi])
    title = ' '.join(' '.join(str(c) for c in r if c is not None) for r in grid[:hi])
    m = re.search(r'\b(20\d{2})\b', title)
    y_guess = int(m.group(1)) if m else None
    users = [x for x in users_map().values() if x['is_active'] and x['role'] in ('manager', 'vp', 'staf')]
    def_pic = opt.get('pic') or user['username']
    out = []
    for k, row in enumerate(grid[hi + 1:]):
        rec, anyv = {'_row': hi + k + 2}, False
        for j, f in enumerate(mp):
            if not f or j >= len(row):
                continue
            v = _ymd(row[j])
            if isinstance(v, str):
                v = v.strip()
            if isinstance(v, float) and v.is_integer():
                v = int(v)
            if v is None or v == '':
                continue
            anyv = True
            rec[f] = v
        if not anyv:
            continue
        if not rec.get('aoi'):
            rec['_err'] = 'Rekomendasi kosong'
            out.append(rec)
            continue
        warn = []
        rec['tahun'] = int(_num(rec.get('tahun')) or _num(opt.get('tahun')) or y_guess or 0) or ''
        if not rec['tahun']:
            rec['_err'] = 'Tahun kosong'
        st = _norm(rec.get('status'))
        if not st or st in ('belum', 'terbuka', 'open'):
            rec['status'] = 'Terbuka'
        elif re.search(r'proses|sedang|berjalan|on ?progress', st):
            rec['status'] = 'Dalam Proses'
        elif re.search(r'selesai|done|tuntas', st):
            if reviewer:
                rec['status'] = 'Selesai'
            else:
                rec['status'] = 'Menunggu Review'
                warn.append('Selesai diajukan sebagai Menunggu Review')
        elif 'review' in st:
            rec['status'] = 'Menunggu Review'
        elif 'revisi' in st:
            rec['status'] = 'Revisi'
        else:
            warn.append(f'status "{rec["status"]}" dianggap Terbuka')
            rec['status'] = 'Terbuka'
        if rec.get('pic'):
            p = _norm(rec['pic'])
            hit = next((x for x in users if x['username'] == p or _norm(x['full_name']) == p), None)
            if hit:
                rec['pic'] = hit['username']
            else:
                warn.append(f'PIC "{rec["pic"]}" tidak dikenal, diganti {users_map().get(def_pic, {}).get("full_name", def_pic)}')
                rec['pic'] = def_pic
        else:
            rec['pic'] = def_pic
        td = rec.get('target_date')
        if isinstance(td, (int, float)):
            rec['target_date'] = date.fromordinal(date(1899, 12, 30).toordinal() + int(td)).isoformat()   # nomor seri tanggal Excel
        if rec.get('target_date') and not re.match(r'^\d{4}-\d{2}-\d{2}$', str(rec['target_date'])):
            warn.append('format target tidak dikenali, dikosongkan')
            rec.pop('target_date')
        for f, nama in (('skor_awal', 'Skor parameter'), ('kemudahan', 'Kemudahan'), ('urgensi', 'Urgensi')):
            if f in rec:
                v = _num(rec[f])
                if v is None or not 1 <= v <= 5:
                    rec['_err'] = f'{nama} harus 1 sampai 5'
        if not rec.get('_err'):
            try:
                prioritize(rec)
            except ValueError as e:
                rec['_err'] = str(e)
        if not rec.get('target_date') and opt.get('target_dari') and rec.get('gelombang'):
            mm = re.search(r'(\d+)\s*-\s*(\d+)\s*bulan', str(rec['gelombang']), re.I)
            if mm:
                rec['target_date'] = add_months(opt.get('mulai') or date.today().isoformat(), int(mm.group(2)))
                rec['_auto'] = True
        if warn:
            rec['_warn'] = '; '.join(warn)
        out.append(rec)
    wb.close()
    return dict(sheet=sheet, rows=out, year=y_guess, mapped=sum(1 for x in mp if x))


# ------------------------------------------------------------------ template impor
def build_template(n=150):
    """Template .xlsx kosong: sheet Pemetaan (kolom rumus), Pengaturan (bobot & ambang), Petunjuk."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    navy, grey_f = '1D3A6B', 'EEF1F5'
    thin = Side(style='thin', color='C9D3E0')
    bd = Border(left=thin, right=thin, top=thin, bottom=thin)
    wb = Workbook()
    ws = wb.active
    ws.title = 'Pemetaan'
    pg = wb.create_sheet('Pengaturan')
    hp = wb.create_sheet('Petunjuk')

    pg['A1'] = 'Pengaturan perhitungan prioritas'
    pg['A1'].font = Font(bold=True, size=13, color=navy)
    for i, (k, v) in enumerate([('Bobot urgensi', 0.6), ('Bobot kemudahan', 0.4), ('Ambang urgensi tinggi (>=)', 4), ('Ambang kemudahan tinggi (>=)', 4)], start=3):
        pg.cell(i, 1, k)
        c = pg.cell(i, 2, v)
        c.fill = PatternFill('solid', fgColor='DDEBFA')
        c.border = bd
    pg['A8'], pg['B8'] = 'Kuadran', 'Gelombang'
    pg['A8'].font = pg['B8'].font = Font(bold=True)
    for i, (k, g) in enumerate(zip(KUADRAN, GELOMBANG), start=9):
        pg.cell(i, 1, k)
        pg.cell(i, 2, g)
    pg['A14'] = 'Urgensi = 6 - Skor Parameter. Skor Prioritas = bobot urgensi x Urgensi + bobot kemudahan x Kemudahan.'
    pg['A15'] = 'Kuadran: urgensi dan kemudahan tinggi = 1; hanya urgensi tinggi = 2; hanya kemudahan tinggi = 3; lainnya = 4.'
    pg.column_dimensions['A'].width = 48
    pg.column_dimensions['B'].width = 26

    ws['A1'] = 'Pemetaan tindak lanjut hasil penilaian Risk Maturity Index (template impor Workhub MR)'
    ws['A1'].font = Font(bold=True, size=14, color=navy)
    ws['A2'] = 'Isi kolom biru. Kolom abu-abu dihitung otomatis. Kolom hijau opsional. Jangan ubah judul kolom di baris 4.'
    ws['A2'].font = Font(italic=True, color='5B6B82')
    fills = {'in': PatternFill('solid', fgColor=navy), 'f': PatternFill('solid', fgColor='5B6B82'), 'opt': PatternFill('solid', fgColor='1E8E4E')}
    for j, (h, _, w, kind) in enumerate(COLS, start=1):
        c = ws.cell(4, j, h)
        c.font = Font(bold=True, color='FFFFFF')
        c.fill = fills[kind]
        c.border = bd
        c.alignment = Alignment(wrap_text=True, vertical='center', horizontal='center')
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.row_dimensions[4].height = 42
    L = {f: get_column_letter(j) for j, (_, f, _, _) in enumerate(COLS, start=1)}
    first, last = 5, 4 + n
    for rr in range(first, last + 1):
        for j, (_, f, _, kind) in enumerate(COLS, start=1):
            c = ws.cell(rr, j)
            c.border = bd
            c.alignment = Alignment(wrap_text=True, vertical='top')
            c.fill = PatternFill('solid', fgColor=grey_f if kind == 'f' else 'F7FBFF' if kind == 'in' else 'FFFFFF')
        sp, k, u, s, qd = (f'{L[x]}{rr}' for x in ('skor_awal', 'kemudahan', 'urgensi', 'skor_prioritas', 'kuadran'))
        ws[u] = f'=IF(AND({L["parameter"]}{rr}<>"",{sp}<>""),6-{sp},"")'
        ws[s] = f'=IF(AND({u}<>"",{k}<>""),ROUND(Pengaturan!$B$3*{u}+Pengaturan!$B$4*{k},2),"")'
        ws[f'{L["urutan"]}{rr}'] = (f'=IF({s}="","",RANK({s},${L["skor_prioritas"]}${first}:${L["skor_prioritas"]}${last},0)'
                                    f'+COUNTIF(${L["skor_prioritas"]}${first}:{s},{s})-1)')
        ws[qd] = (f'=IF({s}="","",IF(AND({u}>=Pengaturan!$B$5,{k}>=Pengaturan!$B$6),Pengaturan!$A$9,'
                  f'IF({u}>=Pengaturan!$B$5,Pengaturan!$A$10,IF({k}>=Pengaturan!$B$6,Pengaturan!$A$11,Pengaturan!$A$12))))')
        ws[f'{L["gelombang"]}{rr}'] = f'=IF({qd}="","",INDEX(Pengaturan!$B$9:$B$12,MATCH({qd},Pengaturan!$A$9:$A$12,0)))'
        ws[s].number_format = '0.00'
        ws[f'{L["target_date"]}{rr}'].number_format = 'yyyy-mm-dd'

    def dv(kind, col, **kw):
        v = DataValidation(type=kind, allow_blank=True, **kw)
        v.add(f'{L[col]}{first}:{L[col]}{last}')
        ws.add_data_validation(v)
    dv('whole', 'skor_awal', operator='between', formula1='1', formula2='5', showErrorMessage=True, error='Skor parameter 1 sampai 5')
    dv('whole', 'kemudahan', operator='between', formula1='1', formula2='5', showErrorMessage=True, error='Kemudahan 1 sampai 5')
    dv('list', 'status', formula1='"Belum,Proses,Selesai"', showErrorMessage=True)
    dv('list', 'jenis_tindakan', formula1='"' + ','.join(JENIS) + '"', showErrorMessage=False)
    dv('whole', 'tahun', operator='between', formula1='2000', formula2='2100', showErrorMessage=True, error='Tahun penilaian, misalnya 2025')
    dv('date', 'target_date', operator='greaterThan', formula1='36526', showErrorMessage=True, error='Isi tanggal, misalnya 2026-06-30')
    ws.freeze_panes = 'E5'
    ws.auto_filter.ref = f'A4:{get_column_letter(len(COLS))}{last}'

    hp['A1'] = 'Petunjuk impor Area of Improvement Risk Maturity Index (AOI RMI) ke Workhub MR'
    hp['A1'].font = Font(bold=True, size=13, color=navy)
    tips = [
        '1. Satu baris = satu AOI. Isi mulai baris 5 di sheet Pemetaan. Jangan ubah judul kolom di baris 4.',
        '2. Wajib diisi: Rekomendasi (dari laporan). Tahun boleh dikosongkan bila diisi di halaman impor.',
        '3. Kolom abu-abu (Urgensi, Skor Prioritas, Urutan, Kuadran, Gelombang) dihitung otomatis dari Skor Parameter dan Kemudahan.',
        '   Bobot dan ambang dapat diubah di sheet Pengaturan. Bila dikosongkan, Workhub menghitungnya sendiri dengan aturan yang sama.',
        '4. Status: Belum, Proses, atau Selesai. Belum menjadi "Terbuka". Selesai hanya langsung diterima bila pengimpor berhak mereview.',
        '5. PIC usulan = unit penanggung jawab (teks bebas). PIC tim MR = username atau nama lengkap pengguna Workhub (opsional).',
        '6. Target selesai opsional (YYYY-MM-DD). Bila kosong, Workhub dapat mengisinya dari batas atas Gelombang.',
        '7. Di Workhub: menu Area of Improvement Risk Maturity Index > Impor Excel > pilih file > periksa pratinjau > Impor.',
        '8. AOI yang sudah ada (tahun, parameter, dan rekomendasi sama) dilewati, atau diperbarui bila opsi itu dipilih.',
    ]
    for i, t in enumerate(tips, start=3):
        hp.cell(i, 1, t)
    hp.column_dimensions['A'].width = 130
    wb.active = 0
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
