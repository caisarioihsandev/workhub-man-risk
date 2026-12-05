"""Konfigurasi Workhub. Nilai bisa ditimpa lewat variabel lingkungan atau file instance/config.py."""
import os
from datetime import timedelta

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    # WAJIB diganti di produksi (lihat README). Dipakai untuk menandatangani cookie sesi.
    SECRET_KEY = os.environ.get('WORKHUB_SECRET_KEY', '')
    DATABASE = os.environ.get('WORKHUB_DB', os.path.join(BASE_DIR, 'instance', 'workhub.sqlite3'))
    # Isi untuk memakai MySQL/MariaDB, contoh: mysql://workhub:password@localhost:3306/workhub
    # Kosong = SQLite (DATABASE di atas)
    DB_URL = os.environ.get('WORKHUB_DB_URL', '')
    UPLOAD_FOLDER = os.environ.get('WORKHUB_UPLOADS', os.path.join(BASE_DIR, 'instance', 'uploads'))
    MAX_CONTENT_LENGTH = 20 * 1024 * 1024  # batas unggah 20 MB

    # Sesi: berakhir setelah 8 jam tidak aktif, cookie tidak bisa dibaca JavaScript
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    BEHIND_PROXY = os.environ.get('WORKHUB_PROXY', '0') == '1'  # isi 1 bila di belakang Nginx/Cloudflare
    SESSION_COOKIE_SECURE = os.environ.get('WORKHUB_HTTPS', '0') == '1'  # set 1 bila memakai HTTPS
    SESSION_COOKIE_NAME = 'workhub_session'

    # Email (opsional) untuk lupa password, disposisi, dan pengingat harian
    # Penyimpanan file: kosong = server lokal; 'oauth' = Google Drive akun Google; 'service' = service account
    DRIVE_MODE = os.environ.get('WORKHUB_DRIVE', '')
    DRIVE_ROOT_NAME = os.environ.get('WORKHUB_DRIVE_ROOT_NAME', 'Workhub MR - Dokumen')
    DRIVE_ROOT_ID = os.environ.get('WORKHUB_DRIVE_ROOT_ID', '')
    DRIVE_CLIENT_FILE = os.environ.get('WORKHUB_DRIVE_CLIENT_FILE', '')
    DRIVE_SA_FILE = os.environ.get('WORKHUB_DRIVE_SA_FILE', '')

    MAIL_SERVER = os.environ.get('WORKHUB_MAIL_SERVER', '')
    MAIL_PORT = int(os.environ.get('WORKHUB_MAIL_PORT', '587'))
    MAIL_USERNAME = os.environ.get('WORKHUB_MAIL_USERNAME', '')
    MAIL_PASSWORD = os.environ.get('WORKHUB_MAIL_PASSWORD', '')
    MAIL_SENDER = os.environ.get('WORKHUB_MAIL_SENDER', '')
    MAIL_USE_TLS = os.environ.get('WORKHUB_MAIL_TLS', '1') == '1'
    APP_URL = os.environ.get('WORKHUB_APP_URL', 'http://localhost:8080')

    # Batas keamanan
    LOGIN_MAX_GAGAL = 5            # per username per 15 menit
    RESET_MAX_PER_HARI = 30        # email reset password per hari (seluruh aplikasi)
    RESET_MAX_PER_AKUN = 3         # permintaan kode per akun per hari
    RESET_SALAH_PER_HARI = 10      # salah tebak kode per akun per hari
    TIMEZONE_OFFSET_HOURS = 7      # WIB
