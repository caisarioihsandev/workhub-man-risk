"""Workhub Manajemen Risiko - aplikasi Flask (backend), Jinja (frontend), SQLite atau MySQL/MariaDB (database)."""
import os
import secrets

import click
from flask import Flask, g, render_template, request

from . import db as dbm
from .security import can, check_csrf, csrf_token, load_user


def _secret_key(app):
    key = app.config.get('SECRET_KEY')
    if key:
        return key
    # Tanpa SECRET_KEY di lingkungan, buat sekali lalu simpan di instance/secret_key
    path = os.path.join(app.instance_path, 'secret_key')
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            return f.read().strip()
    key = secrets.token_hex(32)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(key)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return key


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object('config.Config')
    app.config.from_pyfile('config.py', silent=True)
    if test_config:
        app.config.update(test_config)
    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    app.config['SECRET_KEY'] = _secret_key(app)
    if not app.config.get('TESTING') and app.config.get('INIT_DB_ON_STARTUP', True):
        # Buat/perbarui tabel otomatis saat aplikasi menyala (aman dijalankan berulang)
        with app.app_context():
            try:
                dbm.init_db()
            except Exception as e:  # mis. beberapa worker menyala bersamaan
                app.logger.warning('init-db otomatis dilewati: %s', e)
            finally:
                dbm.close_db()
    if app.config.get('BEHIND_PROXY'):
        # Di belakang Nginx/Cloudflare: percayai header X-Forwarded-* agar alamat IP, https, dan domain terbaca benar
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    app.teardown_appcontext(dbm.close_db)

    @app.before_request
    def _before():
        load_user()
        if request.endpoint and request.endpoint != 'static':
            check_csrf()

    @app.after_request
    def _headers(resp):
        resp.headers.setdefault('X-Content-Type-Options', 'nosniff')
        resp.headers.setdefault('X-Frame-Options', 'DENY')
        resp.headers.setdefault('Referrer-Policy', 'same-origin')
        resp.headers.setdefault('Content-Security-Policy',
                                "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                                "font-src 'self' https://fonts.gstatic.com; script-src 'self'; "
                                "connect-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'self'")
        if g.get('user') and request.endpoint != 'static':
            resp.headers.setdefault('Cache-Control', 'no-store')
        return resp

    from . import helpers
    helpers.register(app)

    from .views import auth, main, work, records, collab, calc, admin, account, files
    for bp in (auth.bp, main.bp, work.bp, records.bp, collab.bp, calc.bp, admin.bp, account.bp, files.bp):
        app.register_blueprint(bp)

    @app.context_processor
    def _ctx():
        u = g.get('user')
        return dict(user=u, can=lambda p: can(u, p), csrf_token=csrf_token)

    for code in (400, 403, 404, 413):
        app.register_error_handler(code, lambda e, c=code: (render_template('error.html', code=c, error=e), c))

    _cli(app)
    return app


def _cli(app):
    @app.cli.command('init-db')
    def init_db_cmd():
        """Membuat tabel database (aman dijalankan ulang)."""
        dbm.init_db()
        target = dbm.mysql_params(dbm.db_url()) if dbm.is_mysql() else None
        location = f"MySQL/MariaDB {target['host']}:{target['port']}/{target['database']}" if target else app.config['DATABASE']
        click.echo('Database siap: ' + location)

    @app.cli.command('buat-admin')
    @click.option('--username', default='admin')
    @click.option('--nama', default='Administrator')
    @click.option('--email', default='')
    def buat_admin(username, nama, email):
        """Membuat akun Superadmin dengan password sementara."""
        from .security import hash_password, random_password
        dbm.init_db()
        if dbm.q1('SELECT id FROM users WHERE username = ?', (username,)):
            raise click.ClickException('Username sudah ada.')
        pw = random_password()
        dbm.insert('users', dict(username=username.lower(), full_name=nama, email=email, role='superadmin',
                                 password_hash=hash_password(pw), must_change=1, is_active=1), None)
        click.echo(f'Superadmin dibuat. Username: {username} | Password sementara: {pw} (wajib diganti saat login pertama)')

    @app.cli.command('cadangkan')
    @click.option('--folder', default='', help='Folder tujuan (bawaan: instance/backup)')
    def cadangkan(folder):
        """Salin database secara aman (bisa saat aplikasi berjalan). SQLite disalin, MySQL di-dump dengan mysqldump."""
        import os
        import shutil
        import sqlite3
        import subprocess
        from datetime import datetime
        folder = folder or os.path.join(app.instance_path, 'backup')
        os.makedirs(folder, exist_ok=True)
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        if dbm.is_mysql():
            p = dbm.mysql_params(app.config['DB_URL'])
            exe = shutil.which('mysqldump') or shutil.which('mariadb-dump')
            if not exe:
                raise click.ClickException('mysqldump tidak ditemukan. Pasang paket klien MySQL/MariaDB, atau cadangkan lewat phpMyAdmin/panel hosting.')
            tujuan = os.path.join(folder, f'workhub-{stamp}.sql')
            cmd = [exe, '--single-transaction', '--routines', '--default-character-set=utf8mb4', '-h', p['host'], '-P', str(p['port']),
                   '-u', p['user'], p['database']]
            env = dict(os.environ, MYSQL_PWD=p['password'])   # password tidak tampil di daftar proses
            with open(tujuan, 'wb') as out:
                r = subprocess.run(cmd, stdout=out, stderr=subprocess.PIPE, env=env)
            if r.returncode:
                os.remove(tujuan)
                raise click.ClickException('mysqldump gagal: ' + r.stderr.decode('utf-8', 'replace')[:300])
        else:
            tujuan = os.path.join(folder, f'workhub-{stamp}.sqlite3')
            src = sqlite3.connect(app.config['DATABASE'])
            dst = sqlite3.connect(tujuan)
            with dst:
                src.backup(dst)
            dst.close()
            src.close()
        click.echo('Cadangan dibuat: ' + tujuan)

    @app.cli.command('pindah-ke-mysql')
    @click.argument('sqlite_file', type=click.Path(exists=True, dir_okay=False))
    @click.option('--timpa', is_flag=True, help='Kosongkan tabel MySQL yang sudah berisi sebelum menyalin.')
    def pindah_ke_mysql(sqlite_file, timpa):
        """Salin seluruh isi database SQLite Workhub ke MySQL yang diatur di WORKHUB_DB_URL."""
        from .migrasi import sqlite_to_mysql
        if not dbm.is_mysql():
            raise click.ClickException('Atur WORKHUB_DB_URL=mysql://user:password@host:3306/nama_db terlebih dahulu.')
        dbm.init_db()
        try:
            sqlite_to_mysql(sqlite_file, overwrite=timpa, echo=click.echo)
        except ValueError as e:
            raise click.ClickException(str(e))
        click.echo('Selesai. Jalankan aplikasi dengan WORKHUB_DB_URL yang sama.')

    @app.cli.command('hubungkan-drive')
    @click.option('--tanpa-browser', is_flag=True, help='Cetak tautan izin saja (untuk server tanpa layar).')
    @click.option('--port', default=8765, help='Port lokal untuk menerima izin dari Google.')
    def hubungkan_drive(tanpa_browser, port):
        """Login sekali dengan akun Google agar file tersimpan di Google Drive (mode oauth)."""
        from . import storage
        try:
            path = storage.connect_oauth(open_browser=not tanpa_browser, port=port)
        except storage.StorageError as e:
            raise click.ClickException(str(e))
        click.echo('Google Drive terhubung. Token disimpan di ' + path)
        click.echo('Lanjutkan dengan: flask --app wsgi siapkan-drive')

    @app.cli.command('siapkan-drive')
    def siapkan_drive():
        """Membuat folder utama dan folder tiap fitur (Pekerjaan, Kajian Risiko, dan seterusnya)."""
        from . import storage
        dbm.init_db()
        try:
            st = storage.get_store()
            lokasi = st.setup()
        except storage.StorageError as e:
            raise click.ClickException(str(e))
        click.echo('Folder siap di ' + ('Google Drive: ' if st.kind == 'drive' else 'server: ') + lokasi)
        for nama in storage.FITUR.values():
            click.echo('  - ' + nama)

    @app.cli.command('impor-sheet')
    @click.argument('berkas', type=click.Path(exists=True, dir_okay=False))
    @click.option('--timpa', is_flag=True, help='Hapus data lama di database tujuan sebelum impor.')
    def impor_sheet(berkas, timpa):
        """Pindahkan data dari Google Sheet Workhub (versi Apps Script) yang diunduh sebagai .xlsx."""
        from .impor import import_workbook
        dbm.init_db()
        try:
            import_workbook(berkas, overwrite=timpa, echo=click.echo)
        except ValueError as e:
            raise click.ClickException(str(e))
        click.echo('Selesai. Pengguna masuk dengan password lama; hash otomatis diperbarui saat login pertama.')

    @app.cli.command('kirim-pengingat')
    def kirim_pengingat():
        """Kirim email pengingat tenggat (jadwalkan harian lewat Task Scheduler/cron)."""
        from .reminders import send_daily
        click.echo(send_daily())
