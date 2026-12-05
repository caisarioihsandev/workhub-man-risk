"""Penyimpanan file Workhub.

Dua mode, dipilih lewat WORKHUB_DRIVE di .env:
  (kosong)  file disimpan di folder instance/uploads di server ini
  oauth     file disimpan di Google Drive akun Google yang dihubungkan sekali lewat
            perintah `flask --app wsgi hubungkan-drive`
  service   file disimpan di Google Drive lewat service account (pakai Shared Drive)

Strukturnya sama di kedua tempat:
  Workhub MR - Dokumen/
    Pekerjaan/  Kajian Risiko/  Tindak Lanjut/  AOI RMI/  Dokumen/
Folder yang diimpor (misalnya di Kajian Risiko) dibuat sebagai subfolder di dalam folder fiturnya,
lengkap dengan susunan subfolder aslinya.
"""
import os
import re
import secrets
import threading
from urllib.parse import quote

from flask import current_app

from .db import execute, now, q1

# kunci fitur -> nama folder (sama dengan nama menu di aplikasi)
FITUR = {
    'pekerjaan': 'Pekerjaan',
    'kajian': 'Kajian Risiko',
    'rekom': 'Tindak Lanjut',
    'aoi': 'AOI RMI',
    'docs': 'Dokumen',
}   # fitur Kewajiban Regulasi sudah dihapus (folder lamanya tidak disentuh)
WORKHUB_DRIVE_ROOT = '1z7JByFZjaHomPblBQqmrz0nK4i9jlVTA'
WORKHUB_DRIVE_FOLDERS = {
    'aoi': '1n-azaR4urV2sdhFWt66dXTqt4if3ZnSz',
    'docs': '1n8uMeB53ZrS6WQCICC12xxE8H0TSZbzo',
    'kajian': '1ofa7JVar9hnYPSGUZzGqWjpsl6IJnCWp',
    'pekerjaan': '1EXFOtHZyb_ui-qt8OESsZCZppq0QtKEZ',
    'rekom': '1f_LPG1Nf0P15bGaobCXJrjtPOk3zYMGd',
}
FOLDER_MIME = 'application/vnd.google-apps.folder'
SCOPES = ['https://www.googleapis.com/auth/drive']
_FOLDER_LOCK = threading.Lock()  # cegah folder kembar saat beberapa file diunggah bersamaan
_BAD = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')


class StorageError(Exception):
    pass


def clean_name(name, fallback='file'):
    """Nama file/folder yang aman di Windows, Linux, dan Drive, tanpa membuang spasi."""
    n = _BAD.sub('_', str(name or '')).strip().strip('.').strip()
    n = re.sub(r'\s+', ' ', n)[:120].strip()
    return n if n and n not in ('.', '..') else fallback


def split_relpath(rel):
    """'Folder/Sub/file.pdf' -> (['Sub'], 'file.pdf'); bagian pertama adalah folder yang diimpor."""
    parts = [p for p in re.split(r'[\\/]+', str(rel or '')) if p not in ('', '.', '..')]
    if not parts:
        raise StorageError('Path file tidak valid.')
    return [clean_name(p, 'folder') for p in parts[1:-1]][:8], clean_name(parts[-1])


def mode():
    return (current_app.config.get('DRIVE_MODE') or '').lower()


def root_name():
    return current_app.config.get('DRIVE_ROOT_NAME') or 'Workhub MR - Dokumen'


root_name_ = root_name


# --------------------------------------------------------------------------- lokal
class LocalStore:
    kind = 'local'

    def __init__(self):
        self.base = os.path.join(current_app.config['UPLOAD_FOLDER'], clean_name(root_name()))

    def _abs(self, rel):
        p = os.path.realpath(os.path.join(self.base, rel))
        if p != os.path.realpath(self.base) and not p.startswith(os.path.realpath(self.base) + os.sep):
            raise StorageError('Path file tidak valid.')
        return p

    def feature_folder(self, fitur):
        rel = FITUR[fitur]
        os.makedirs(self._abs(rel), exist_ok=True)
        return rel

    def subfolder(self, parent, name):
        rel = parent + '/' + clean_name(name, 'folder')
        os.makedirs(self._abs(rel), exist_ok=True)
        return rel

    def new_folder(self, parent, name):
        base = clean_name(name, 'folder')
        cand, i = base, 2
        while os.path.exists(self._abs(parent + '/' + cand)):
            cand, i = f'{base} ({i})', i + 1
        rel = parent + '/' + cand
        os.makedirs(self._abs(rel))
        return rel, cand

    def save(self, fs, parent, name, unique=True):
        name = clean_name(name)
        if unique:
            stem, dot, ext = name.rpartition('.')
            stem, ext = (stem, '.' + ext) if dot else (name, '')
            cand, i = name, 2
            while os.path.exists(self._abs(parent + '/' + cand)):
                cand, i = f'{stem} ({i}){ext}', i + 1
            name = cand
        rel = parent + '/' + name
        fs.save(self._abs(rel))
        return {'url': '/files/' + quote(clean_name(root_name()) + '/' + rel), 'name': name}

    def folder_url(self, rel):
        return '/files/folder/' + quote(rel)

    def setup(self):
        for k in FITUR:
            self.feature_folder(k)
        return self.base


# --------------------------------------------------------------------------- Google Drive
class DriveAPI:
    """Pembungkus tipis Google Drive API v3. Diganti tiruan saat pengujian."""

    def __init__(self):
        try:
            from googleapiclient.discovery import build
        except ImportError as e:  # pragma: no cover
            raise StorageError('Paket Google belum terpasang. Jalankan: pip install -r requirements.txt') from e
        self.svc = build('drive', 'v3', credentials=load_credentials(), cache_discovery=False)

    def find_folder(self, name, parent):
        qn = name.replace('\\', '\\\\').replace("'", "\\'")
        qs = f"name = '{qn}' and mimeType = '{FOLDER_MIME}' and trashed = false and " + (f"'{parent}' in parents" if parent else "'root' in parents")
        r = self.svc.files().list(q=qs, fields='files(id)', pageSize=1, supportsAllDrives=True, includeItemsFromAllDrives=True).execute()
        f = r.get('files', [])
        return f[0]['id'] if f else None

    def exists(self, fid):
        try:
            r = self.svc.files().get(fileId=fid, fields='id,trashed', supportsAllDrives=True).execute()
            return not r.get('trashed')
        except Exception:
            return False

    def create_folder(self, name, parent):
        body = {'name': name, 'mimeType': FOLDER_MIME}
        if parent:
            body['parents'] = [parent]
        return self.svc.files().create(body=body, fields='id', supportsAllDrives=True).execute()['id']

    def upload(self, stream, name, mime, parent, description=''):
        from googleapiclient.http import MediaIoBaseUpload
        media = MediaIoBaseUpload(stream, mimetype=mime or 'application/octet-stream', resumable=True, chunksize=5 * 1024 * 1024)
        r = self.svc.files().create(body={'name': name, 'parents': [parent], 'description': description}, media_body=media,
                                    fields='id,webViewLink', supportsAllDrives=True).execute()
        return r['id'], r.get('webViewLink') or f'https://drive.google.com/file/d/{r["id"]}/view'


    def get(self, fid):
        return self.svc.files().get(fileId=fid, supportsAllDrives=True,
                                    fields='id,name,mimeType,parents,size,modifiedTime,webViewLink,trashed').execute()

    def children(self, fid, limit=500):
        out, token = [], None
        while len(out) < limit:
            r = self.svc.files().list(q=f"'{fid}' in parents and trashed = false", pageSize=200, pageToken=token,
                                      fields='nextPageToken,files(id,name,mimeType,size,modifiedTime,webViewLink)',
                                      supportsAllDrives=True, includeItemsFromAllDrives=True).execute()
            out += r.get('files', [])
            token = r.get('nextPageToken')
            if not token:
                break
        return out[:limit]

    def download(self, fid, mime):
        if str(mime).startswith('application/vnd.google-apps.'):
            return self.svc.files().export(fileId=fid, mimeType='application/pdf').execute()
        return self.svc.files().get_media(fileId=fid, supportsAllDrives=True).execute()


def _instance(name):
    return os.path.join(current_app.instance_path, name)


def load_credentials():
    m = mode()
    if m == 'service':
        from google.oauth2 import service_account
        path = current_app.config.get('DRIVE_SA_FILE') or _instance('google_service_account.json')
        if not os.path.exists(path):
            raise StorageError('File service account tidak ditemukan: ' + path)
        return service_account.Credentials.from_service_account_file(path, scopes=SCOPES)
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    path = _instance('google_token.json')
    if not os.path.exists(path):
        raise StorageError('Google Drive belum dihubungkan. Admin perlu menjalankan: flask --app wsgi hubungkan-drive')
    creds = Credentials.from_authorized_user_file(path, SCOPES)
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        with open(path, 'w', encoding='utf-8') as f:
            f.write(creds.to_json())
    return creds


def connect_oauth(open_browser=True, port=0):
    """Dipanggil dari CLI: login sekali dengan akun Google, token disimpan di instance/google_token.json."""
    from google_auth_oauthlib.flow import InstalledAppFlow
    client = current_app.config.get('DRIVE_CLIENT_FILE') or _instance('google_client.json')
    if not os.path.exists(client):
        raise StorageError('File OAuth client tidak ditemukan: ' + client)
    flow = InstalledAppFlow.from_client_secrets_file(client, SCOPES)
    creds = flow.run_local_server(port=port, open_browser=open_browser, prompt='consent',
                                  authorization_prompt_message='Buka tautan ini di browser untuk mengizinkan akses Google Drive:\n{url}\n')
    path = _instance('google_token.json')
    with open(path, 'w', encoding='utf-8') as f:
        f.write(creds.to_json())
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


class DriveStore:
    kind = 'drive'

    def __init__(self, api):
        self.api = api

    def _cached(self, key, make):
        row = q1('SELECT folder_id FROM drive_folders WHERE key = ?', (key,))
        if row and self.api.exists(row['folder_id']):
            return row['folder_id']
        with _FOLDER_LOCK:
            row = q1('SELECT folder_id FROM drive_folders WHERE key = ?', (key,))
            if row and self.api.exists(row['folder_id']):
                return row['folder_id']
            return self._remember(key, make())

    def _remember(self, key, fid):
        execute('INSERT INTO drive_folders(key, folder_id, updated_at) VALUES (?, ?, ?) '
                'ON CONFLICT(key) DO UPDATE SET folder_id = excluded.folder_id, updated_at = excluded.updated_at', (key, fid, now()))
        return fid

    def _find_or_create(self, name, parent):
        return self.api.find_folder(name, parent) or self.api.create_folder(name, parent)

    def root(self):
        fixed = current_app.config.get('DRIVE_ROOT_ID')
        if fixed:
            return fixed
        return self._cached('@root', lambda: self._find_or_create(root_name(), None))

    def feature_folder(self, fitur):
        root = self.root()
        if root == WORKHUB_DRIVE_ROOT:
            return WORKHUB_DRIVE_FOLDERS[fitur]
        return self._cached(root + '/' + fitur, lambda: self._find_or_create(FITUR[fitur], root))

    def subfolder(self, parent, name):
        name = clean_name(name, 'folder')
        return self._cached(parent + '/' + name, lambda: self._find_or_create(name, parent))

    def new_folder(self, parent, name):
        base = clean_name(name, 'folder')
        cand, i = base, 2
        while self.api.find_folder(cand, parent):
            cand, i = f'{base} ({i})', i + 1
        return self.api.create_folder(cand, parent), cand

    def save(self, fs, parent, name, unique=True, description=''):
        name = clean_name(name)
        fid, link = self.api.upload(fs.stream, name, fs.mimetype, parent, description)
        return {'url': link, 'name': name, 'id': fid}

    def folder_url(self, fid):
        return 'https://drive.google.com/drive/folders/' + fid

    def setup(self):
        for fitur, name in FITUR.items():
            if not self.api.exists(self.feature_folder(fitur)):
                raise StorageError(f'Folder Google Drive {name} tidak dapat diakses.')
        return self.folder_url(self.root())


def get_store():
    m = mode()
    if not m:
        return LocalStore()
    if m not in ('oauth', 'service'):
        raise StorageError('WORKHUB_DRIVE harus kosong, "oauth", atau "service".')
    factory = current_app.config.get('DRIVE_API_FACTORY') or DriveAPI
    try:
        return DriveStore(factory())
    except StorageError:
        raise
    except Exception as e:
        raise StorageError('Tidak bisa terhubung ke Google Drive: ' + str(e)) from e


def status():
    """Ringkasan untuk halaman Pengaturan."""
    m = mode()
    if not m:
        return {'mode': 'Server lokal', 'detail': 'File disimpan di folder instance/uploads/' + clean_name(root_name()) + ' di server ini.', 'ok': True}
    ok = m == 'service' or os.path.exists(_instance('google_token.json'))
    return {'mode': 'Google Drive (' + ('service account' if m == 'service' else 'akun Google') + ')', 'ok': ok,
            'detail': ('Terhubung. ' if ok else 'Belum dihubungkan. Jalankan: flask --app wsgi hubungkan-drive. ') + 'Folder utama: ' + root_name()}


# --------------------------------------------------------------------------- impor folder (batch)
def start_batch(user, fitur, folder_name):
    store = get_store()
    ref, name = store.new_folder(store.feature_folder(fitur), folder_name)
    token = secrets.token_urlsafe(18)
    execute('INSERT INTO upload_batch(token, username, fitur, folder_ref, folder_name, store, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
            (token, user['username'], fitur, ref, name, store.kind, now()))
    return {'batch': token, 'url': store.folder_url(ref), 'name': name}


def save_upload(user, fs, fitur, batch=None, relpath=None, work_id=None):
    store = get_store()
    if batch:
        b = q1('SELECT * FROM upload_batch WHERE token = ?', (batch,))
        if not b or b['username'] != user['username'] or b['store'] != store.kind:
            raise StorageError('Sesi impor folder tidak valid. Ulangi impor folder.')
        subs, name = split_relpath(relpath or fs.filename)
        parent = b['folder_ref']
        for s in subs:
            parent = store.subfolder(parent, s)
        fitur = b['fitur']
    else:
        parent = store.feature_folder(fitur)
        if work_id is not None:
            parent = store.subfolder(parent, f'Pekerjaan #{work_id}')
        name = clean_name(os.path.basename(str(fs.filename).replace('\\', '/')))
        stamp = now()[:16].replace('-', '').replace(':', '').replace(' ', '-')
        name = f'{stamp} {name}'
    desc = f'Diunggah melalui Workhub MR oleh {user["username"]} pada {now()}'
    r = store.save(fs, parent, name, unique=True, **({'description': desc} if store.kind == 'drive' else {}))
    if work_id is not None:
        r['url'] = store.folder_url(parent)
    r['fitur'] = FITUR[fitur]
    return r


# --------------------------------------------------------------------------- jelajah berkas data
def parse_link(url):
    """Kenali tautan yang tersimpan di data: folder/file lokal atau ID Google Drive."""
    from urllib.parse import unquote
    u = str(url or '').strip()
    if u.startswith('/files/folder/'):
        return 'local-folder', unquote(u[len('/files/folder/'):]).strip('/')
    if u.startswith('/files/'):
        return 'local-file', unquote(u[len('/files/'):])
    m = re.search(r'/folders/([\w-]+)', u) or re.search(r'/file/d/([\w-]+)', u) or re.search(r'[?&]id=([\w-]+)', u)
    if m and 'google.com' in u:
        return 'drive', m.group(1)
    return (None, None) if not u else ('external', u)


def _fmt_time(ts):
    from datetime import datetime, timedelta, timezone
    try:
        if isinstance(ts, (int, float)):
            d = datetime.fromtimestamp(ts, timezone.utc)
        else:
            d = datetime.fromisoformat(str(ts).replace('Z', '+00:00'))
        return (d + timedelta(hours=current_app.config.get('TIMEZONE_OFFSET_HOURS', 7))).strftime('%Y-%m-%d %H:%M')
    except Exception:
        return ''


class BerkasError(Exception):
    pass


def _local_root():
    return os.path.realpath(current_app.config['UPLOAD_FOLDER'])


def _local_abs(rel):
    base = _local_root()
    p = os.path.realpath(os.path.join(base, *[x for x in rel.split('/') if x]))
    if p != base and not p.startswith(base + os.sep):
        raise BerkasError('Path tidak valid.')
    return p


def browse(url, sub=''):
    """Isi folder (atau satu file) yang tertaut di sebuah data. `sub` = id subfolder di dalamnya."""
    kind, ref = parse_link(url)
    if not kind:
        raise BerkasError('Data ini belum memiliki tautan dokumen.')
    if kind == 'external':
        return {'outside': True, 'url': ref}
    if kind in ('local-folder', 'local-file'):
        root_name = clean_name(root_name_())
        if kind == 'local-file':
            full = _local_abs(ref)
            if not os.path.isfile(full):
                raise BerkasError('File tidak ditemukan di server.')
            st = os.stat(full)
            return {'root': {'name': os.path.basename(full), 'url': url}, 'path': [], 'folders': [],
                    'files': [{'id': '', 'name': os.path.basename(full), 'size': st.st_size, 'updated': _fmt_time(st.st_mtime), 'url': url}], 'single': True}
        base_rel = root_name + '/' + ref
        sub = '/'.join(x for x in str(sub or '').split('/') if x and x not in ('.', '..'))
        full = _local_abs(base_rel + ('/' + sub if sub else ''))
        if not os.path.isdir(full):
            raise BerkasError('Folder tidak ditemukan di server.')
        folders, files = [], []
        for n in sorted(os.listdir(full), key=str.lower)[:500]:
            p = os.path.join(full, n)
            sid = (sub + '/' if sub else '') + n
            if os.path.isdir(p):
                folders.append({'id': sid, 'name': n})
            else:
                st = os.stat(p)
                files.append({'id': sid, 'name': n, 'size': st.st_size, 'updated': _fmt_time(st.st_mtime),
                              'url': '/files/' + quote(base_rel + '/' + sid)})
        path, acc = [], ''
        for part in [x for x in sub.split('/') if x]:
            acc = (acc + '/' if acc else '') + part
            path.append({'id': acc, 'name': part})
        return {'root': {'id': '', 'name': ref.split('/')[-1], 'url': url},
                'current': {'url': '/files/folder/' + quote(ref + ('/' + sub if sub else ''))},
                'path': path, 'folders': folders, 'files': files}
    # Google Drive
    if mode() not in ('oauth', 'service'):
        return {'outside': True, 'url': url}
    store = get_store()
    api, root_id = store.api, store.root()
    try:
        item = api.get(ref)
    except Exception:
        raise BerkasError('Folder atau file di Google Drive tidak ditemukan. Mungkin sudah dihapus atau dipindahkan.')
    if not _drive_inside(api, item, root_id):
        return {'outside': True, 'url': url}
    info = lambda f: {'id': f['id'], 'name': f['name'], 'size': int(f.get('size') or 0), 'updated': _fmt_time(f.get('modifiedTime')),
                      'url': f.get('webViewLink') or f'https://drive.google.com/file/d/{f["id"]}/view'}
    if item.get('mimeType') != FOLDER_MIME:
        return {'root': {'name': item['name'], 'url': url}, 'path': [], 'folders': [], 'files': [info(item)], 'single': True}
    cur = item
    if sub and sub != item['id']:
        try:
            cur = api.get(sub)
        except Exception:
            raise BerkasError('Subfolder tidak ditemukan.')
        if cur.get('mimeType') != FOLDER_MIME or not _drive_inside(api, cur, item['id']):
            raise BerkasError('Subfolder ini bukan bagian dari folder data tersebut.')
    kids = api.children(cur['id'])
    folders = sorted([{'id': k['id'], 'name': k['name']} for k in kids if k.get('mimeType') == FOLDER_MIME], key=lambda x: x['name'].lower())
    files = sorted([info(k) for k in kids if k.get('mimeType') != FOLDER_MIME], key=lambda x: x['name'].lower())
    path, x, guard = [], cur, 0
    while x['id'] != item['id'] and guard < 15:
        path.insert(0, {'id': x['id'], 'name': x['name']})
        ps = x.get('parents') or []
        if not ps:
            break
        x, guard = api.get(ps[0]), guard + 1
    return {'root': {'id': item['id'], 'name': item['name'], 'url': url},
            'current': {'url': 'https://drive.google.com/drive/folders/' + cur['id']},
            'path': path, 'folders': folders, 'files': files, 'truncated': len(kids) >= 500}


def _drive_inside(api, item, ancestor_id, depth=15):
    if item['id'] == ancestor_id:
        return True
    level, seen = [item], set()
    for _ in range(depth):
        nxt = []
        for it in level:
            for pid in it.get('parents') or []:
                if pid == ancestor_id:
                    return True
                if pid not in seen:
                    seen.add(pid)
                    try:
                        nxt.append(api.get(pid))
                    except Exception:
                        pass
        if not nxt:
            return False
        level = nxt
    return False


def fetch_file(url, fid):
    """Ambil file di dalam folder data untuk diunduh. Mengembalikan (nama, mime, bytes atau path lokal)."""
    import mimetypes
    kind, ref = parse_link(url)
    if kind == 'local-file':
        full = _local_abs(ref)
        if not os.path.isfile(full):
            raise BerkasError('File tidak ditemukan.')
        return os.path.basename(full), mimetypes.guess_type(full)[0] or 'application/octet-stream', full
    if kind == 'local-folder':
        sub = '/'.join(x for x in str(fid or '').split('/') if x and x not in ('.', '..'))
        full = _local_abs(clean_name(root_name_()) + '/' + ref + '/' + sub)
        if not sub or not os.path.isfile(full):
            raise BerkasError('File tidak ditemukan.')
        return os.path.basename(full), mimetypes.guess_type(full)[0] or 'application/octet-stream', full
    if kind != 'drive' or mode() not in ('oauth', 'service'):
        raise BerkasError('File ini di luar penyimpanan Workhub. Buka lewat tautannya.')
    store = get_store()
    api = store.api
    item = api.get(ref)
    if not _drive_inside(api, item, store.root()):
        raise BerkasError('File ini di luar folder Workhub. Buka lewat Google Drive.')
    target = item if item.get('mimeType') != FOLDER_MIME else None
    if target is None or (fid and fid != item['id']):
        try:
            target = api.get(fid)
        except Exception:
            raise BerkasError('File tidak ditemukan.')
        if not _drive_inside(api, target, item['id']):
            raise BerkasError('File ini bukan bagian dari folder data tersebut.')
    if target.get('mimeType') == FOLDER_MIME:
        raise BerkasError('Yang dipilih adalah folder, bukan file.')
    mime, name = target.get('mimeType') or 'application/octet-stream', target['name']
    data = api.download(target['id'], mime)
    if mime.startswith('application/vnd.google-apps.'):
        mime, name = 'application/pdf', name + '.pdf'
    return name, mime, data
