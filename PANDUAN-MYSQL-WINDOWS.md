# Workhub dengan MySQL Windows

Paket ini memakai database `workhub_mr` yang sudah ada di MySQL Windows pada
`127.0.0.1:3306`. Launcher memeriksa koneksi dan menghitung pekerjaan aktif.
Database dan akun Workhub hasil impor dipakai langsung. Untuk paket ini,
jalankan Python di Windows dan biarkan MySQL Windows tetap berjalan.

1. Ekstrak ZIP ke folder baru, lalu buka Git Bash di folder `workhub-flask`.
2. Siapkan Python 3.10 atau lebih baru dan jalankan:

   ```bash
   py -3 -m venv .venv
   source .venv/Scripts/activate
   python -m pip install -r requirements.txt
   python jalankan_mysql_lokal.py
   ```

3. Ketik password MySQL yang sama seperti di Workbench, termasuk karakter
   khusus seperti `#`. Terminal menyembunyikan input. Launcher melakukan
   pengodean URL secara otomatis.
4. Setelah terminal menampilkan jumlah pekerjaan aktif, buka
   [http://localhost:8081](http://localhost:8081) dan gunakan akun Workhub hasil
   impor. Password untuk masuk ke Workhub mengikuti akun aplikasi yang sudah ada.
   Tekan Ctrl+C di Git Bash untuk menghentikan server web.

Bila port 8081 sedang dipakai, jalankan `python jalankan_mysql_lokal.py --port 8090`
dan buka [http://localhost:8090](http://localhost:8090). Untuk akun MySQL selain
root, gunakan `--user NAMA_PENGGUNA`.

Untuk konfigurasi manual melalui `.env`, bentuk URL-nya adalah
`mysql://root:PASSWORD_TERENKODE@127.0.0.1:3306/workhub_mr`.
Di dalam URL, karakter `#` harus ditulis sebagai `%23`. Launcher di atas
meminta password asli, tanpa pengodean manual.

## Memperbarui instalasi sebelumnya

Hentikan server dengan Ctrl+C. Dari ZIP ini, salin dan timpa
`workhub/views/files.py` di folder Workhub yang sedang Anda gunakan.
Jalankan kembali `python jalankan_mysql_lokal.py` dari folder tersebut.
Folder `instance/uploads` menyimpan dokumen lokal yang sudah diunggah.
Perbaikan ini dapat dipasang langsung pada database yang sudah digunakan.

## Menghubungkan kembali Google Drive

1. Hentikan Workhub dengan Ctrl+C. Jika memperbarui instalasi yang sudah
   memakai perbaikan unggah, salin `jalankan_mysql_lokal.py` dari paket ini
   ke folder Workhub yang sedang Anda gunakan.
2. Gunakan kembali JSON OAuth jenis Desktop app dari konfigurasi Workhub
   lama. Simpan sebagai `instance/google_client.json`. Jika belum ada,
   ikuti bagian akun Google di README. Gunakan project dengan Google Drive
   API aktif.
3. Tambahkan atau ubah baris berikut di `.env` pada folder Workhub:

   ```dotenv
   WORKHUB_DRIVE=oauth
   WORKHUB_DRIVE_ROOT_ID=ID_FOLDER_DRIVE_WORKHUB_LAMA
   ```

   Ganti nilai ID dengan bagian setelah `/folders/` dari URL folder Drive
   Workhub, tanpa parameter setelah tanda tanya. Jika ingin Workhub mencari
   atau membuat folder bernama `Workhub MR - Dokumen`, kosongkan nilai
   `WORKHUB_DRIVE_ROOT_ID`. Akun Google yang dipilih harus punya izin
   menambah file ke folder tersebut.
4. Di Git Bash dengan virtual environment aktif, jalankan:

   ```bash
   python jalankan_mysql_lokal.py --hubungkan-drive
   ```

   Masukkan password MySQL. Di browser, pilih akun Google Workhub, tinjau
   izin Google Drive, lalu setujui. Launcher menyimpan token di
   `instance/google_token.json`, menyiapkan folder modul, dan menampilkan
   URL folder Drive. Simpan JSON OAuth dan token di komputer instalasi.
5. Jalankan `python jalankan_mysql_lokal.py` dan coba unggah satu file.
   Periksa file tersebut di subfolder modul yang sesuai di Drive.

Unggahan lokal lama tetap dapat dibuka dari instalasi yang sama. Jika ingin
kembali menyimpan unggahan baru di komputer, kosongkan `WORKHUB_DRIVE` di
`.env`, lalu restart Workhub.

## Pembaruan unggahan Google Drive per pekerjaan

Hentikan server. Salin `jalankan_mysql_lokal.py` dan folder `workhub` dari
ZIP ke instalasi yang sedang digunakan, lalu jalankan kembali Workhub.
Folder `instance` di instalasi berisi token, konfigurasi, dan file lokal.

Launcher memakai mode OAuth dan folder Workhub yang telah diverifikasi jika
kedua pengaturan Drive belum ada. Jika `.env` sudah berisi nilai lain, ubah
menjadi:

```dotenv
WORKHUB_DRIVE=oauth
WORKHUB_DRIVE_ROOT_ID=1z7JByFZjaHomPblBQqmrz0nK4i9jlVTA
```

Jika belum memiliki token Google aktif, jalankan
`python jalankan_mysql_lokal.py --hubungkan-drive` sesuai petunjuk di atas.

Simpan pekerjaan baru terlebih dahulu. Setelah itu, buka **Ubah → Unggah
file → Simpan**. Unggahan ditempatkan di **Workhub MR - Dokumen →
Pekerjaan → Pekerjaan #ID**. Setiap pekerjaan memakai folder berdasarkan ID
yang sama meskipun judulnya berubah. Kolom Dokumen / tautan akan mengarah ke
folder lampiran tersebut setelah formulir disimpan. Berkas lama tetap
berada di lokasi asal dan dapat ditambahkan ke folder pekerjaan secara
manual bila ingin menyatukannya. Modul lain menggunakan subfolder Drive
masing-masing. Pembaruan tidak membutuhkan migrasi database.
