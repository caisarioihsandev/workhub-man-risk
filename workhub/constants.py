"""Konstanta: peran, pilihan (enum), pengaturan bawaan, dan definisi modul data."""

# admin  = kelola pengguna, reset password, pengaturan sistem
# manage = boleh mengubah pekerjaan milik orang lain
# override = boleh memutuskan review yang sedang dipegang orang lain
ROLES = {
    'superadmin': {'label': 'Superadmin', 'perms': ['view', 'admin', 'audit']},
    'manager': {'label': 'Manager Manajemen Risiko', 'perms': ['view', 'edit', 'delete', 'review', 'admin', 'audit', 'manage', 'override']},
    'vp': {'label': 'VP Manajemen Risiko', 'perms': ['view', 'edit', 'delete', 'review', 'audit', 'manage']},
    'staf': {'label': 'Staf Manajemen Risiko', 'perms': ['view', 'edit']},
    'direksi': {'label': 'Direksi / Pimpinan (lihat saja)', 'perms': ['view']},
}
WORK_ROLES = ['manager', 'vp', 'staf']        # bisa menjadi PIC
REVIEWER_ROLES = ['manager', 'vp']           # bisa menjadi reviewer

DEFAULT_SETTINGS = [
    ('NAMA_APLIKASI', 'Workhub Manajemen Risiko', 'Judul aplikasi'),
    ('NAMA_PERUSAHAAN', 'PT Perikanan Indonesia (Persero)', 'Ditampilkan di sidebar'),
    ('WAJIB_REVIEW', 'YA', 'YA = pekerjaan/kajian/AOI hanya bisa ditutup VP atau Manager lewat review'),
    ('PENGINGAT_AKTIF', 'TIDAK', 'YA = kirim email pengingat harian (jadwalkan perintah "flask kirim-pengingat")'),
    ('HARI_PENGINGAT', '7,1,0', 'Pengingat dikirim H-berapa sebelum tenggat, pisahkan dengan koma'),
    ('JENIS_KAJIAN', 'Investasi/Proyek,Kerja Sama,Pengalihan/Kemitraan,Penghapusbukuan Aset,Produk/Bisnis Baru,Lainnya', 'Pilihan jenis kajian risiko'),
]

ENUMS = {
    'kategori': ['Laporan Monitoring Perusahaan', 'Laporan Monitoring Divisi', 'Laporan Monitoring Cabang', 'Laporan Monitoring Unit', 'Kajian Risiko', 'AOI RMI', 'Pekerjaan Lainnya'],
    'statusKerja': ['Belum Dimulai', 'Dalam Proses', 'Menunggu Review', 'Revisi', 'Ditahan', 'Selesai'],
    'prioritas': ['Rendah', 'Sedang', 'Tinggi', 'Kritis'],
    'ulang': ['Tidak', 'Mingguan', 'Bulanan', 'Triwulanan', 'Semesteran', 'Tahunan'],
    'kesimpulan': ['Belum Ada', 'Layak', 'Layak dengan Syarat', 'Tidak Layak'],
    'statusKajian': ['Draft', 'Dalam Proses', 'Menunggu Review', 'Revisi', 'Final'],
    'sumberRekom': ['Kajian Risiko', 'AOI RMI', 'Lainnya'],
    'statusRekom': ['Terbuka', 'Dalam Proses', 'Selesai', 'Tidak Relevan'],
    'statusAoi': ['Terbuka', 'Dalam Proses', 'Menunggu Review', 'Revisi', 'Selesai'],
    'jenisDok': ['Pedoman', 'SOP', 'Monitoring Risiko', 'Kajian Risiko', 'Regulasi', 'Surat', 'Formulir', 'Lainnya'],
    'statusBerlaku': ['-', 'Berlaku', 'Diganti', 'Dicabut'],
    'frekuensi': ['Sekali', 'Bulanan', 'Triwulanan', 'Semesteran', 'Tahunan'],
    'statusKewajiban': ['Aktif', 'Selesai', 'Nonaktif'],   # data lama saja; fitur Kewajiban Regulasi sudah dihapus
    'jenisTindakan': ['Dokumen', 'Jadwal rutin', 'Pelatihan', 'Program', 'Koordinasi', 'Struktur organisasi', 'Sistem'],
    'gelombang': ['Gelombang 1 (0-3 bulan)', 'Gelombang 2 (3-9 bulan)', 'Gelombang 3 (9-12 bulan)'],
}

BADGE = {
    'green': ['Selesai', 'Diterima', 'Final', 'Layak', 'Berlaku', 'Disetujui', 'Aktif'],
    'blue': ['Dalam Proses', 'Draft', 'Sedang', 'Terbuka'],
    'amber': ['Menunggu Review', 'Revisi', 'Layak dengan Syarat', 'Tinggi', 'Diganti'],
    'red': ['Tidak Layak', 'Kritis', 'Dicabut', 'Terlambat'],
    'hold': ['Ditahan'],
}
AOI_TITLE = 'Area of Improvement Risk Maturity Index'

# Field formulir: (kunci, label, tipe, opsi)
# tipe: text, textarea, select(enum), date, url, number, user (anggota tim), year
F = lambda k, l, t='text', **kw: dict(k=k, l=l, t=t, **kw)

MODULES = {
    'kajian': dict(
        title='Kajian Risiko', singular='kajian', icon='kajian', review=True, closed='Final', label_key='judul',
        fields=[F('judul', 'Judul kajian', req=True, w=True), F('nomor', 'Nomor opini/kajian'),
                F('jenis', 'Jenis kajian', 'select', e='jenisKajian'), F('unit_pemohon', 'Unit pemohon'),
                F('tgl_permintaan', 'Tanggal permintaan', 'date'), F('tgl_opini', 'Tanggal opini', 'date'),
                F('pic', 'PIC tim MR', 'user'), F('kesimpulan', 'Kesimpulan', 'select', e='kesimpulan'),
                F('status', 'Status', 'select', e='statusKajian'), F('radar_ref', 'Ref. RADAR (opsional)', help='Nomor/ID risiko di aplikasi RADAR, bila ada.'),
                F('drive_url', 'Dokumen kajian', 'url', w=True, up=True, folder=True, help='Unggah satu file, atau impor satu folder berisi seluruh berkas kajian.'), F('ringkasan', 'Ringkasan', 'textarea', w=True)],
        cols=[('judul', 'Kajian'), ('jenis', 'Jenis'), ('pic', 'PIC'), ('kesimpulan', 'Kesimpulan'), ('status', 'Status'), ('tgl_opini', 'Tgl opini'), ('drive_url', 'Dokumen')],
        defaults={'status': 'Draft', 'kesimpulan': 'Belum Ada'}, search=['judul', 'nomor', 'unit_pemohon', 'ringkasan'],
        status_key='status', statuses='statusKajian'),
    'rekom': dict(
        title='Tindak Lanjut', singular='rekomendasi', icon='rekom', label_key='uraian',
        fields=[F('uraian', 'Uraian rekomendasi', 'textarea', req=True, w=True), F('sumber', 'Sumber', 'select', e='sumberRekom', req=True),
                F('sumber_id', 'ID sumber (opsional)', 'number', help='Nomor kajian/AOI asal rekomendasi.'),
                F('unit_pj', 'Unit penanggung jawab'), F('pic', 'PIC pemantau (tim MR)', 'user'),
                F('target_date', 'Target selesai', 'date'), F('status', 'Status', 'select', e='statusRekom'),
                F('tindak_lanjut', 'Tindak lanjut', 'textarea', w=True), F('bukti_url', 'Bukti tindak lanjut', 'url', w=True, up=True)],
        cols=[('uraian', 'Rekomendasi'), ('sumber', 'Sumber'), ('unit_pj', 'Unit PJ'), ('pic', 'PIC'), ('target_date', 'Target'), ('status', 'Status'), ('bukti_url', 'Bukti')],
        defaults={'status': 'Terbuka'}, search=['uraian', 'unit_pj', 'tindak_lanjut'], status_key='status', statuses='statusRekom', due_key='target_date', done=['Selesai', 'Tidak Relevan']),
    'aoi': dict(
        title=AOI_TITLE, singular='AOI', icon='aoi', review=True, closed='Selesai', label_key='aoi',
        intro='Urgensi, skor prioritas, kuadran, dan gelombang dihitung otomatis dari skor parameter dan kemudahan bila dikosongkan.',
        fields=[F('tahun', 'Tahun penilaian', 'number', req=True), F('no_ref', 'No. di pemetaan', 'number'),
                F('dimensi', 'Dimensi', help='Isi sesuai dimensi pada kertas kerja RMI yang berlaku'), F('skor_awal', 'Skor parameter', 'number', min=1, max=5),
                F('parameter', 'Parameter / sub-parameter', w=True),
                F('aoi', 'Area of improvement (rekomendasi)', 'textarea', req=True, w=True), F('rencana_aksi', 'Rencana aksi / paket tindakan', 'textarea', w=True),
                F('jenis_tindakan', 'Jenis tindakan', 'list', e='jenisTindakan'), F('estimasi_minggu', 'Estimasi (minggu)', 'number', min=0),
                F('bukti_rencana', 'Bukti / hasil yang disiapkan', 'textarea', w=True),
                F('pic', 'PIC tim MR', 'user'), F('unit_pj', 'Unit penanggung jawab (PIC usulan)'),
                F('kemudahan', 'Kemudahan (1-5)', 'number', min=1, max=5),
                F('urgensi', 'Urgensi (1-5)', 'number', min=1, max=5, help='Kosongkan agar dihitung: 6 - skor parameter'),
                F('alasan_kemudahan', 'Alasan penilaian kemudahan', w=True),
                F('gelombang', 'Gelombang', 'list', e='gelombang', help='Kosongkan agar ditentukan dari kuadran'),
                F('urutan', 'Urutan prioritas', 'number', min=1),
                F('target_date', 'Target selesai', 'date'), F('status', 'Status', 'select', e='statusAoi'), F('skor_target', 'Skor target', 'number'),
                F('bukti_url', 'Bukti', 'url', w=True, up=True), F('catatan', 'Catatan', 'textarea', w=True)],
        cols=[('urutan', 'Prioritas'), ('aoi', 'Area of improvement'), ('dimensi', 'Dimensi / parameter'), ('rencana_aksi', 'Rencana aksi'),
              ('pic', 'PIC / Unit'), ('target_date', 'Target'), ('status', 'Status')],
        defaults={'status': 'Terbuka'}, search=['aoi', 'dimensi', 'parameter', 'rencana_aksi', 'unit_pj', 'bukti_rencana'], status_key='status', statuses='statusAoi', due_key='target_date', done=['Selesai']),
    'docs': dict(
        title='Dokumen', singular='dokumen', icon='docs', label_key='name',
        fields=[F('name', 'Nama dokumen', req=True, w=True), F('document_type', 'Jenis dokumen', 'select', e='jenisDok', req=True),
                F('nomor', 'Nomor'), F('tgl_terbit', 'Tanggal terbit', 'date'), F('status_berlaku', 'Status berlaku', 'select', e='statusBerlaku'),
                F('drive_url', 'Tautan / file', 'url', w=True, up=True, req=True), F('keterangan', 'Keterangan', 'textarea', w=True)],
        cols=[('name', 'Dokumen'), ('document_type', 'Jenis'), ('nomor', 'Nomor'), ('tgl_terbit', 'Terbit'), ('status_berlaku', 'Status'), ('drive_url', 'Tautan')],
        defaults={'status_berlaku': '-'}, search=['name', 'nomor', 'keterangan'], status_key='document_type', statuses='jenisDok'),
}

WORK_FIELDS = [
    F('title', 'Judul pekerjaan', req=True, w=True), F('category', 'Kategori', 'select', e='kategori', req=True),
    F('priority', 'Prioritas', 'select', e='prioritas'), F('pic', 'PIC (pemegang saat ini)', 'user'),
    F('pemberi_tugas', 'Pemberi tugas (atasan)', 'reviewer', help='Otomatis dipilih sebagai reviewer saat pekerjaan diajukan.'),
    F('status', 'Status', 'select', e='statusKerjaForm'), F('ulang', 'Ulangi otomatis', 'select', e='ulang', help='Saat selesai, periode berikutnya otomatis dibuat.'),
    F('assignees', 'Anggota tim', 'users', w=True), F('progress', 'Progres (%)', 'number'),
    F('start_date', 'Tanggal mulai', 'date'), F('deadline', 'Tenggat', 'date'),
    F('radar_ref', 'Ref. RADAR (opsional)'), F('drive_url', 'Dokumen / tautan', 'url', w=True, up=True),
    F('notes', 'Catatan / disposisi', 'textarea', w=True),
]
