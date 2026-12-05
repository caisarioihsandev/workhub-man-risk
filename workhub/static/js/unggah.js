/* Unggah folder/file menjadi kajian: satu folder = satu kajian, satu file lepas = satu kajian. */
(function () {
  'use strict';
  const root = document.getElementById('upRoot'); if (!root) return;
  const $ = (s, r) => (r || document).querySelector(s);
  const { toast, esc, post } = window.WH;
  const OK_EXT = ['pdf', 'doc', 'docx', 'xls', 'xlsx', 'xlsm', 'ppt', 'pptx', 'csv', 'txt', 'rtf', 'odt', 'ods', 'odp', 'png', 'jpg', 'jpeg', 'gif', 'webp', 'zip', 'msg', 'eml'];
  const MAXB = 20 * 1024 * 1024;
  const ext = n => (String(n).match(/\.([^.\/\\]+)$/) || ['', ''])[1].toLowerCase();
  const hidden = p => p.split('/').some(x => x.charAt(0) === '.' || x === 'Thumbs.db' || x === 'desktop.ini' || x.indexOf('~$') === 0);
  const mb = b => (b / 1048576).toFixed(1) + ' MB';
  const pad = n => String(n).padStart(2, '0');
  const dOf = t => { const d = new Date(t); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`; };
  const today = dOf(Date.now());
  const guessDate = (n, t) => { let m = String(n).match(/(20\d{2})[-_.](\d{2})[-_.](\d{2})/); if (m) return `${m[1]}-${m[2]}-${m[3]}`; m = String(n).match(/(\d{2})[-_.](\d{2})[-_.](20\d{2})/); if (m) return `${m[3]}-${m[2]}-${m[1]}`; return t ? dOf(t) : today; };
  const cleanTitle = n => String(n).replace(/\.[^.]+$/, '').replace(/^\d{8}-\d{4}\s+/, '').replace(/(20\d{2})[-_.](\d{2})[-_.](\d{2})|(\d{2})[-_.](\d{2})[-_.](20\d{2})/g, ' ').replace(/[_]+/g, ' ').replace(/\s*-\s*$/, '').replace(/\s{2,}/g, ' ').trim();
  const rows = [];
  const list = $('#upList'), go = $('#upGo');

  function draw() {
    const todo = rows.filter(r => r.state !== 'ok');
    go.disabled = !todo.length || rows.some(r => r.state === 'run');
    go.textContent = todo.length ? `Unggah & simpan ${todo.length} kajian` : 'Unggah & simpan';
    list.innerHTML = rows.length ? `<div class="bk-rows">${rows.map((r, i) => {
      const subs = r.kind === 'folder' ? new Set(r.files.map(x => x.path.split('/').slice(1, -1).join('/')).filter(String)).size : 0;
      const info = r.kind === 'folder' ? `Folder · ${r.files.length} file · ${mb(r.size)}${subs ? ' · ' + subs + ' subfolder' : ''}${r.skipped ? ' · ' + r.skipped + ' dilewati' : ''}` : `File · ${mb(r.size)}`;
      const lock = r.state === 'ok' || r.state === 'run' ? ' disabled' : '';
      const pct = r.kind === 'folder' ? Math.round(r.files.filter(x => x.ok).length / Math.max(1, r.files.length) * 100) : 0;
      return `<div class="bk-row st-${r.state}">
        <span class="bk-state">${r.state === 'ok' ? '&#10003;' : r.state === 'run' ? '<span class="spinner small"></span>' : r.state === 'err' ? '!' : i + 1}</span>
        <div class="bk-main"><input data-i="${i}" data-k="judul" value="${esc(r.judul)}" placeholder="Judul kajian"${lock}>
          <small>${esc(r.name)} · ${esc(info)}${r.msg ? ' · ' + esc(r.msg) : ''}</small>${r.state === 'run' && r.kind === 'folder' ? `<div class="bar" style="margin-top:6px"><i style="width:${pct}%"></i></div>` : ''}</div>
        <input data-i="${i}" data-k="nomor" value="${esc(r.nomor)}" placeholder="Nomor (opsional)"${lock}>
        <input type="date" data-i="${i}" data-k="tgl_opini" value="${esc(r.tgl_opini)}" title="Tanggal opini"${lock}>
        ${lock ? '<span></span>' : `<button type="button" class="btn-sm icon danger" data-rm="${i}" title="Hapus dari daftar">&times;</button>`}
      </div>`; }).join('')}</div>` : '';
  }

  function addItems(items) {
    const byTop = {};
    items.forEach(it => {
      const path = String(it.path || it.file.name).replace(/^\/+/, '');
      if (hidden(path)) return;
      if (!path.includes('/')) {   // file lepas
        if (it.file.size > MAXB) return toast(`${it.file.name} lebih dari 20 MB, dilewati.`, 'error');
        if (OK_EXT.indexOf(ext(it.file.name)) < 0) return toast(`${it.file.name}: jenis file tidak diizinkan.`, 'error');
        if (rows.some(r => r.kind === 'file' && r.name === it.file.name && r.size === it.file.size)) return;
        rows.push({ kind: 'file', name: it.file.name, file: it.file, judul: cleanTitle(it.file.name), nomor: '', tgl_opini: guessDate(it.file.name, it.file.lastModified), size: it.file.size, state: 'wait', msg: '' });
        return;
      }
      const top = path.split('/')[0];
      (byTop[top] = byTop[top] || []).push({ file: it.file, path });
    });
    Object.keys(byTop).forEach(top => {
      const all = byTop[top];
      const ok = all.filter(x => OK_EXT.indexOf(ext(x.file.name)) >= 0 && x.file.size <= MAXB);
      if (!ok.length) return toast(`Folder "${top}" tidak berisi file yang bisa diunggah.`, 'error');
      if (ok.length > 300) return toast(`Folder "${top}" berisi ${ok.length} file. Maksimal 300 file per folder.`, 'error');
      if (rows.some(r => r.kind === 'folder' && r.name === top && r.state !== 'ok')) return toast(`Folder "${top}" sudah ada di daftar.`, 'error');
      rows.push({ kind: 'folder', name: top, judul: top.replace(/[_]+/g, ' ').trim(), nomor: '', tgl_opini: today,
        files: ok.map(x => Object.assign(x, { ok: false })), skipped: all.length - ok.length, size: ok.reduce((a, x) => a + x.file.size, 0), state: 'wait', msg: '' });
    });
    draw();
  }

  const picker = folder => {
    const pk = document.createElement('input'); pk.type = 'file'; pk.multiple = true;
    if (folder) { pk.setAttribute('webkitdirectory', ''); pk.setAttribute('directory', ''); }
    pk.onchange = () => addItems(Array.from(pk.files || []).map(f => ({ file: f, path: folder ? (f.webkitRelativePath || f.name) : f.name })));
    pk.click();
  };
  $('#pickFolder').addEventListener('click', e => { e.preventDefault(); picker(true); });
  $('#pickFiles').addEventListener('click', e => { e.preventDefault(); picker(false); });

  const readEntry = (entry, prefix) => new Promise(res => {
    if (entry.isFile) entry.file(f => res([{ file: f, path: prefix + f.name }]), () => res([]));
    else if (entry.isDirectory) {
      const rd = entry.createReader(), acc = [];
      const next = () => rd.readEntries(async ents => {
        if (!ents.length) { const parts = await Promise.all(acc.map(en => readEntry(en, prefix + entry.name + '/'))); res([].concat(...parts)); return; }
        acc.push(...ents); next();
      }, () => res([]));
      next();
    } else res([]);
  });
  const drop = $('#upDrop');
  ['dragenter', 'dragover'].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.add('over'); }));
  ['dragleave', 'drop'].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.remove('over'); }));
  drop.addEventListener('drop', async e => {
    const items = Array.from((e.dataTransfer && e.dataTransfer.items) || []);
    const ents = items.map(it => it.webkitGetAsEntry && it.webkitGetAsEntry()).filter(Boolean);
    if (!ents.length) return addItems(Array.from(e.dataTransfer.files || []).map(f => ({ file: f, path: f.name })));
    const b = drop.querySelector('b'); b.textContent = 'Membaca isi folder...';
    const parts = await Promise.all(ents.map(en => readEntry(en, '')));
    b.textContent = 'Tarik folder atau file ke sini';
    addItems([].concat(...parts));
  });
  list.addEventListener('input', e => { const x = e.target.closest('[data-i]'); if (x) rows[Number(x.dataset.i)][x.dataset.k] = x.value; });
  list.addEventListener('click', e => { const r = e.target.closest('[data-rm]'); if (r) { rows.splice(Number(r.dataset.rm), 1); draw(); } });

  go.addEventListener('click', async () => {
    const err = $('#upErr'); err.classList.add('hidden');
    const todo = rows.filter(r => r.state !== 'ok');
    if (todo.some(r => !String(r.judul).trim())) { err.textContent = 'Judul kajian tidak boleh kosong.'; err.classList.remove('hidden'); return; }
    const base = { status: $('#upStatus').value, jenis: $('#upJenis').value, kesimpulan: $('#upKes').value, pic: $('#upPic').value };
    let ok = 0;
    for (const r of todo) {
      r.state = 'run'; r.msg = 'mengunggah...'; draw();
      try {
        if (r.kind === 'folder') {
          if (!r.batch) { const st = await post('/api/unggah/folder', { fitur: 'kajian', nama: r.name, jumlah: r.files.length }); r.batch = st.batch; r.url = st.url; r.store = st.name; }
          const pending = r.files.filter(x => !x.ok); let idx = 0; const gagal = [];
          const worker = async () => {
            while (idx < pending.length) {
              const x = pending[idx++];
              const fd = new FormData(); fd.append('file', x.file); fd.append('batch', r.batch); fd.append('path', x.path); fd.append('fitur', 'kajian');
              try { await post('/api/unggah', fd); x.ok = true; } catch (e2) { gagal.push(x.path + ': ' + e2.message); }
              r.msg = `mengunggah ${r.files.filter(y => y.ok).length} dari ${r.files.length} file...`; draw();
            }
          };
          await Promise.all([worker(), worker(), worker()]);
          if (gagal.length) throw new Error(`${gagal.length} file gagal (${gagal.slice(0, 2).join('; ')}). Klik simpan lagi untuk mengulang file yang gagal saja.`);
        } else if (!r.url) {
          const fd = new FormData(); fd.append('file', r.file); fd.append('fitur', 'kajian');
          r.url = (await post('/api/unggah', fd)).url;
        }
        r.msg = 'menyimpan kajian...'; draw();
        await post('/api/kajian', Object.assign({}, base, { judul: r.judul.trim(), nomor: r.nomor.trim(), tgl_opini: r.tgl_opini, drive_url: r.url }));
        r.state = 'ok'; r.msg = 'tersimpan'; ok++;
      } catch (e) { r.state = 'err'; r.msg = e.message; }
      draw();
    }
    const gagalN = rows.filter(r => r.state === 'err').length;
    if (!gagalN) { toast(`${ok} kajian berhasil diunggah dan disimpan.`, 'ok'); setTimeout(() => { location.href = '/kajian'; }, 900); }
    else { err.textContent = `${ok} kajian tersimpan, ${gagalN} belum. Periksa baris bertanda !, lalu klik simpan lagi.`; err.classList.remove('hidden'); }
  });
  draw();
})();
