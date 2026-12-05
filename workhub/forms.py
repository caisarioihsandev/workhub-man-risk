"""Validasi formulir berbasis definisi field (constants.MODULES / WORK_FIELDS)."""
import re

from .constants import REVIEWER_ROLES, WORK_ROLES
from .helpers import enums, users_map

DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
URL_RE = re.compile(r'^(https?://|/files/)', re.I)


def clean(fields, form, before=None, defaults=None):
    """Ambil nilai dari request.form sesuai fields; lempar ValueError bila tidak valid.
    before: data lama (nilai pengguna lama tetap diterima walau perannya berubah)."""
    out = {}
    en = enums()
    um = users_map()
    for f in fields:
        k, t = f['k'], f.get('t', 'text')
        if t == 'users':
            vals = [v for v in form.getlist(k) if v]
            for v in vals:
                if v not in um:
                    raise ValueError(f'Pengguna "{v}" tidak ditemukan.')
            out[k] = ','.join(dict.fromkeys(vals))
            continue
        if k not in form:
            continue
        v = (form.get(k) or '').strip()
        if f.get('req') and not v:
            raise ValueError(f'Kolom "{f["l"]}" wajib diisi.')
        if not v:
            out[k] = None if t in ('number', 'doc') else ''
            continue
        if t == 'select' and v not in en.get(f.get('e'), []):
            raise ValueError(f'Pilihan "{v}" tidak valid untuk {f["l"]}.')
        if t == 'date' and not DATE_RE.match(v):
            raise ValueError(f'Format tanggal {f["l"]} harus YYYY-MM-DD.')
        if t == 'url' and not URL_RE.match(v):
            raise ValueError(f'{f["l"]} harus diawali http:// atau https://')
        if t in ('number', 'doc'):
            try:
                v = float(v.replace(',', '.'))
                v = int(v) if v.is_integer() else v
            except ValueError:
                raise ValueError(f'Kolom {f["l"]} harus berupa angka.')
            if ('min' in f and v < f['min']) or ('max' in f and v > f['max']):
                rng = f"{f.get('min', '')} sampai {f['max']}" if 'max' in f else f"minimal {f['min']}"
                raise ValueError(f'Kolom {f["l"]} harus bernilai {rng}.')
        if t in ('user', 'reviewer'):
            u = um.get(v)
            roles = REVIEWER_ROLES if t == 'reviewer' else WORK_ROLES
            if not u or (u['role'] not in roles and v != (before or {}).get(k)):
                raise ValueError(f'Pengguna untuk {f["l"]} tidak valid.')
        if t in ('text', 'textarea', 'list') and len(v) > (5000 if t == 'textarea' else 300):
            raise ValueError(f'{f["l"]} terlalu panjang.')
        out[k] = v
    for k, v in (defaults or {}).items():
        if out.get(k) in (None, ''):
            out[k] = v
    return out
