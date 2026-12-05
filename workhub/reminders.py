"""Email pengingat tenggat harian. Jalankan: flask --app wsgi kirim-pengingat (jadwalkan harian)."""
from html import escape

from .db import q, setting, today
from .helpers import days_to, fmt_date
from .notify import mail_layout, mail_ready, send_mail


def build_digests():
    hari = [int(x) for x in setting('HARI_PENGINGAT', '7,1,0').split(',') if x.strip().isdigit()]
    users = {u['username']: u for u in q('SELECT * FROM users WHERE is_active = 1')}
    items = []
    for w in q("SELECT * FROM work WHERE deleted = 0 AND status NOT IN ('Selesai','Ditahan') AND deadline <> ''"):   # Ditahan: hitungan berhenti
        items.append(('Pekerjaan', w['title'], w['deadline'], w['pic']))
    for r in q("SELECT * FROM rekom WHERE deleted = 0 AND status IN ('Terbuka','Dalam Proses') AND target_date <> ''"):
        items.append(('Tindak lanjut', r['uraian'][:120], r['target_date'], r['pic']))
    for a in q("SELECT * FROM aoi WHERE deleted = 0 AND status <> 'Selesai' AND target_date <> ''"):
        items.append((f'AOI RMI {a["tahun"]}', a['aoi'][:120], a['target_date'], a['pic']))
    out = {}
    for jenis, judul, due, pic in items:
        u = users.get(pic)
        n = days_to(due)
        if not u or not u['email'] or n is None or n > max(hari + [0]):
            continue
        d = out.setdefault(u['email'], dict(nama=u['full_name'], items=[], trigger=False))
        d['items'].append((jenis, judul, due, n))
        if n in hari:
            d['trigger'] = True
    return out


def send_daily():
    if setting('PENGINGAT_AKTIF') != 'YA':
        return 'Pengingat nonaktif (ubah PENGINGAT_AKTIF di Pengaturan).'
    if not mail_ready():
        return 'Email belum dikonfigurasi (lihat README bagian Email).'
    from datetime import date
    senin = date.fromisoformat(today()).weekday() == 0
    sent = 0
    for email, d in build_digests().items():
        if not d['trigger'] and not (senin and d['items']):
            continue
        rows = ''.join(f'<tr><td style="padding:6px;border-bottom:1px solid #eee">{escape(j)}</td><td style="padding:6px;border-bottom:1px solid #eee">{escape(t)}</td>'
                       f'<td style="padding:6px;border-bottom:1px solid #eee">{fmt_date(due)}</td><td style="padding:6px;border-bottom:1px solid #eee">'
                       f'{"<b style=color:#B33B3B>Terlambat " + str(-n) + " hari</b>" if n < 0 else "<b>Hari ini</b>" if n == 0 else "H-" + str(n)}</td></tr>'
                       for j, t, due, n in sorted(d['items'], key=lambda x: x[3]))
        html = mail_layout('Pengingat tenggat Workhub MR', f'<p>Yth. {escape(d["nama"])},</p><p>Berikut item yang mendekati atau melewati tenggat:</p>'
                           f'<table style="border-collapse:collapse;font-size:13px">{rows}</table>')
        send_mail(email, f'[Workhub MR] Pengingat tenggat ({len(d["items"])} item)', html)
        sent += 1
    return f'Pengingat terkirim ke {sent} penerima.'
