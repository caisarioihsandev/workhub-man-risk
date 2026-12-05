"""Jalankan Workhub Windows dengan database MySQL lokal yang sudah diimpor."""
import argparse
import os
from getpass import getpass
from urllib.parse import quote

from dotenv import load_dotenv
from pymysql import MySQLError
from waitress import serve

from workhub import create_app, storage
from workhub.db import q1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8081, choices=range(1, 65536),
                        metavar='1-65535', help='Port web lokal (bawaan 8081)')
    parser.add_argument('--user', default='root', help='Pengguna MySQL lokal')
    parser.add_argument('--hubungkan-drive', action='store_true',
                        help='Otorisasi akun Google dan siapkan folder Drive')
    args = parser.parse_args()

    load_dotenv()
    password = quote(getpass(f'Password MySQL untuk {args.user}: '), safe='')
    username = quote(args.user, safe='')
    address = f'http://localhost:{args.port}'
    app = create_app({
        'DRIVE_MODE': os.environ.get('WORKHUB_DRIVE', 'oauth'),
        'DRIVE_ROOT_ID': os.environ.get('WORKHUB_DRIVE_ROOT_ID', storage.WORKHUB_DRIVE_ROOT),
        'DB_URL': f'mysql://{username}:{password}@127.0.0.1:3306/workhub_mr',
        'APP_URL': address,
        'INIT_DB_ON_STARTUP': False,
        'SESSION_COOKIE_SECURE': False,
        'BEHIND_PROXY': False,
    })
    try:
        with app.app_context():
            result = q1('SELECT COUNT(*) AS jumlah FROM work WHERE deleted = 0')
    except MySQLError as exc:
        raise SystemExit(f'Koneksi atau pemeriksaan MySQL gagal: {exc}') from None

    print(f'MySQL terhubung ke workhub_mr. Pekerjaan aktif: {result["jumlah"]}.', flush=True)
    if args.hubungkan_drive:
        if app.config.get('DRIVE_MODE', '').strip().lower() != 'oauth':
            raise SystemExit('Atur WORKHUB_DRIVE=oauth di .env sebelum menghubungkan Drive.')
        try:
            with app.app_context():
                storage.connect_oauth(port=0)
                folder = storage.get_store().setup()
        except (storage.StorageError, MySQLError) as exc:
            raise SystemExit(f'Penyiapan Google Drive gagal: {exc}') from None
        print(f'Google Drive terhubung. Folder Workhub: {folder}')
        return

    print(f'Buka {address} setelah server siap.', flush=True)
    try:
        serve(app, host='127.0.0.1', port=args.port)
    except OSError as exc:
        raise SystemExit(
            f'Port web {args.port} gagal dibuka. Coba --port 8090. Detail: {exc}'
        ) from None


if __name__ == '__main__':
    main()
