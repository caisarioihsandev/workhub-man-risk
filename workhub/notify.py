"""Notifikasi dalam aplikasi dan pengiriman email (SMTP, opsional)."""
import smtplib
from email.message import EmailMessage
from html import escape

from flask import current_app

from .db import get_db, now, q


def notify(usernames, actor, kind, title, body='', page='', ref_id=None):
    aktif = {r['username'] for r in q('SELECT username FROM users WHERE is_active = 1')}
    seen, targets = set(), []
    for un in usernames or []:
        if un and un in aktif and un not in seen and (not actor or un != actor['username']):
            seen.add(un)
            targets.append(un)
    ts = now()
    for un in targets:
        get_db().execute('INSERT INTO notif (username, kind, title, body, page, ref_id, created_at) VALUES (?,?,?,?,?,?,?)',
                         (un, kind, title[:200], (body or '')[:500], page, ref_id, ts))
    get_db().commit()
    return len(targets)


def mail_ready():
    c = current_app.config
    return bool(c.get('MAIL_SERVER') and c.get('MAIL_SENDER'))


def send_mail(to, subject, html, reply_to=None, cc=None):
    """Kirim email lewat SMTP. Mengembalikan False bila email belum dikonfigurasi."""
    if not mail_ready():
        current_app.logger.warning('Email belum dikonfigurasi; pesan "%s" tidak dikirim.', subject)
        return False
    c = current_app.config
    msg = EmailMessage()
    msg['Subject'] = subject
    msg['From'] = c['MAIL_SENDER']
    msg['To'] = ', '.join(to) if isinstance(to, (list, tuple)) else to
    if cc:
        msg['Cc'] = ', '.join(cc)
    if reply_to:
        msg['Reply-To'] = reply_to
    msg.set_content('Buka email ini dengan aplikasi yang mendukung HTML.')
    msg.add_alternative(html, subtype='html')
    with smtplib.SMTP(c['MAIL_SERVER'], c['MAIL_PORT'], timeout=20) as s:
        if c.get('MAIL_USE_TLS'):
            s.starttls()
        if c.get('MAIL_USERNAME'):
            s.login(c['MAIL_USERNAME'], c['MAIL_PASSWORD'])
        s.send_message(msg)
    return True


def mail_layout(title, inner):
    return ('<div style="font-family:Arial,sans-serif;color:#0F1E36;font-size:14px;line-height:1.6;max-width:620px">'
            f'<div style="background:linear-gradient(120deg,#1D5FB3,#2AACE2);color:#fff;padding:14px 18px;border-radius:12px 12px 0 0;font-weight:bold">{escape(title)}</div>'
            f'<div style="border:1px solid #E3E8EF;border-top:0;padding:20px;border-radius:0 0 12px 12px">{inner}</div></div>')
