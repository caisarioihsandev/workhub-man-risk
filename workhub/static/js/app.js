/* Workhub MR - perilaku halaman (tanpa framework). */
(function () {
  'use strict';
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const esc = s => String(s === undefined || s === null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const CSRF = document.body.dataset.csrf || '';
  const ME = document.body.dataset.me || '';
  const SVG = p => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${p}</svg>`;
  const IC = {
    chat: '<path d="M21 11.5a8.4 8.4 0 0 1-9 8.4 8.6 8.6 0 0 1-3.9-.9L3 21l1.9-5.1A8.4 8.4 0 1 1 21 11.5z"/><path d="M8 11.5h.01M12 11.5h.01M16 11.5h.01"/>',
    send: '<path d="m22 2-7 20-4-9-9-4z"/><path d="M22 2 11 13"/>',
    review: '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><path d="M22 4 12 14.01l-3-3"/>',
    bell: '<path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.7 21a2 2 0 0 1-3.4 0"/>'
  };

  // ---------- toast ----------
  let tt;
  function toast(msg, type) {
    const t = $('#toast'); if (!t) return;
    t.className = 'toast ' + (type || ''); t.textContent = msg;
    clearTimeout(tt); tt = setTimeout(() => t.classList.add('hidden'), type === 'error' ? 6000 : 3000);
  }
  window.WH = { toast, esc };

  async function post(url, data) {
    const body = data instanceof FormData ? data : new URLSearchParams(data || {});
    const r = await fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'X-CSRF-Token': CSRF, 'X-Requested-With': 'fetch' }, body });
    let j = {}; try { j = await r.json(); } catch (e) { j = { ok: r.ok }; }
    if (!r.ok || j.ok === false) throw new Error(j.error || 'Permintaan gagal (' + r.status + ').');
    return j;
  }
  window.WH.post = post;
  async function getJSON(url) {
    const r = await fetch(url, { credentials: 'same-origin', headers: { 'X-Requested-With': 'fetch' } });
    if (r.status === 401) { location.href = '/masuk'; throw new Error('Sesi berakhir'); }
    return r.json();
  }

  // ---------- navigasi & formulir ----------
  document.addEventListener('click', e => {
    if (e.target.closest('#btnMenu')) document.body.classList.toggle('nav-open');
    if (e.target.id === 'navBackdrop') document.body.classList.remove('nav-open');
  });
  document.addEventListener('submit', e => {
    const f = e.target.closest('form[data-confirm]');
    if (f && !window.confirm(f.dataset.confirm)) e.preventDefault();
  });
  document.addEventListener('change', e => {
    const x = e.target.closest('[data-autosubmit]');
    if (x && x.form) x.form.submit();
  });

  // ---------- tabel: saring cepat & urutkan ----------
  $$('[data-filter-table]').forEach(inp => inp.addEventListener('input', () => {
    const t = document.getElementById(inp.dataset.filterTable); if (!t) return;
    const qv = inp.value.toLowerCase();
    $$('tbody tr', t).forEach(tr => { tr.style.display = !qv || tr.textContent.toLowerCase().indexOf(qv) >= 0 ? '' : 'none'; });
  }));
  $$('table[data-sortable]').forEach(t => {
    $$('th.sortable', t).forEach((th, i) => {
      th.title = 'Urutkan';
      th.addEventListener('click', () => {
        const idx = Array.from(th.parentNode.children).indexOf(th);
        const dir = th.dataset.dir === 'asc' ? 'desc' : 'asc';
        $$('th', t).forEach(x => { delete x.dataset.dir; x.classList.remove('sorted'); });
        th.dataset.dir = dir; th.classList.add('sorted');
        const val = tr => { const c = tr.children[idx]; return c ? (c.dataset.sv !== undefined ? c.dataset.sv : c.textContent.trim().toLowerCase()) : ''; };
        const rows = $$('tbody tr', t);
        rows.sort((a, b) => { const x = val(a), y = val(b); const nx = Number(x), ny = Number(y); const c = (!isNaN(nx) && !isNaN(ny) && x !== '' && y !== '') ? nx - ny : String(x).localeCompare(String(y), 'id'); return dir === 'asc' ? c : -c; });
        rows.forEach(r => r.parentNode.appendChild(r));
      });
    });
  });

  // ---------- unggah file & impor folder ----------
  const OK_EXT = ['pdf', 'doc', 'docx', 'xls', 'xlsx', 'xlsm', 'ppt', 'pptx', 'csv', 'txt', 'rtf', 'odt', 'ods', 'odp', 'png', 'jpg', 'jpeg', 'gif', 'webp', 'zip', 'msg', 'eml'];
  const MAXB = 20 * 1024 * 1024;
  const extOf = n => (String(n).match(/\.([^.\/\\]+)$/) || ['', ''])[1].toLowerCase();
  const upCtx = b => { const form = b.closest('form'); const lab = b.closest('label'); return { form, fitur: form.dataset.fitur || 'pekerjaan', target: form.querySelector(`[name="${b.dataset.upload || b.dataset.uploadFolder}"]`), note: lab && lab.querySelector('.up-note') }; };
  const setNote = (c, t) => { if (c.note) c.note.textContent = t; };
  const lockBtns = (c, on) => c.form.querySelectorAll('[data-upload],[data-upload-folder],button[type=submit]').forEach(x => { x.disabled = on; });
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-upload]'); if (!b) return;
    e.preventDefault();
    const c = upCtx(b);
    if (c.form.dataset.workId === '') {
      const message = 'Simpan pekerjaan terlebih dahulu, lalu buka Ubah untuk mengunggah lampiran.';
      setNote(c, message);
      return toast(message, 'error');
    }
    const pick = document.createElement('input'); pick.type = 'file';
    pick.onchange = async () => {
      const f = pick.files[0]; if (!f) return;
      if (f.size > MAXB) return toast('Ukuran file maksimal 20 MB.', 'error');
      if (OK_EXT.indexOf(extOf(f.name)) < 0) return toast('Jenis file tidak diizinkan.', 'error');
      const fd = new FormData(); fd.append('file', f); fd.append('fitur', c.fitur);
      if (c.form.dataset.workId) fd.append('work_id', c.form.dataset.workId);
      setNote(c, 'Mengunggah ' + f.name + '...'); lockBtns(c, true);
      try { const r = await post('/api/unggah', fd); c.target.value = r.url; setNote(c, 'Tersimpan di folder ' + r.fitur + ': ' + r.name); toast('File terunggah ke folder ' + r.fitur + '.', 'ok'); }
      catch (er) { setNote(c, er.message); toast(er.message, 'error'); }
      finally { lockBtns(c, false); }
    };
    pick.click();
  });
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-upload-folder]'); if (!b) return;
    e.preventDefault();
    const c = upCtx(b);
    const pick = document.createElement('input'); pick.type = 'file'; pick.multiple = true;
    pick.setAttribute('webkitdirectory', ''); pick.setAttribute('directory', '');
    pick.onchange = async () => {
      const all = Array.from(pick.files || []);
      if (!all.length) return toast('Folder kosong atau tidak terbaca.', 'error');
      const rel = f => f.webkitRelativePath || f.name;
      const hidden = f => rel(f).split('/').some(p => p.charAt(0) === '.' || p === 'Thumbs.db' || p === 'desktop.ini' || p.indexOf('~$') === 0);
      const files = all.filter(f => !hidden(f) && OK_EXT.indexOf(extOf(f.name)) >= 0 && f.size <= MAXB);
      const skipped = all.filter(f => !hidden(f)).length - files.length;
      const folderName = rel(all[0]).split('/')[0] || 'Folder';
      if (!files.length) return toast('Tidak ada file yang bisa diunggah di folder ini (cek jenis dan ukuran file).', 'error');
      if (!window.confirm(`Impor folder "${folderName}": ${files.length} file akan diunggah ke folder ${c.fitur === 'kajian' ? 'Kajian Risiko' : 'fitur ini'}.` + (skipped ? `\n${skipped} file dilewati karena jenisnya tidak diizinkan atau lebih dari 20 MB.` : ''))) return;
      lockBtns(c, true);
      let start;
      try { start = await post('/api/unggah/folder', { fitur: c.fitur, nama: folderName, jumlah: files.length }); }
      catch (er) { lockBtns(c, false); setNote(c, er.message); return toast(er.message, 'error'); }
      let done = 0; const fail = [];
      setNote(c, `Mengunggah 0 dari ${files.length} file...`);
      let idx = 0;
      async function worker() {
        while (idx < files.length) {
          const f = files[idx++];
          const fd = new FormData(); fd.append('file', f); fd.append('batch', start.batch); fd.append('path', rel(f)); fd.append('fitur', c.fitur);
          try { await post('/api/unggah', fd); } catch (er) { fail.push(rel(f) + ': ' + er.message); }
          done++; setNote(c, `Mengunggah ${done} dari ${files.length} file...`);
        }
      }
      await Promise.all([worker(), worker(), worker()]);
      c.target.value = start.url;
      lockBtns(c, false);
      const ok = files.length - fail.length;
      setNote(c, `Folder "${start.name}" tersimpan: ${ok} file berhasil` + (fail.length ? `, ${fail.length} gagal (${fail.slice(0, 3).join('; ')}${fail.length > 3 ? '; ...' : ''})` : '') + (skipped ? `, ${skipped} dilewati` : '') + '. Simpan formulir agar tautan folder tercatat.');
      toast(fail.length ? `${fail.length} file gagal diunggah.` : `Folder "${start.name}" berhasil diimpor.`, fail.length ? 'error' : 'ok');
    };
    pick.click();
  });

  // ---------- berkas: jelajah folder dokumen langsung di baris tabel ----------
  const fmtSize = b => b >= 1048576 ? (b / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(b / 1024)) + ' KB';
  const kindOf = name => {
    const e = (String(name).match(/\.([^.]+)$/) || ['', ''])[1].toLowerCase();
    if (e === 'pdf') return ['pdf', 'PDF'];
    if (['xls', 'xlsx', 'xlsm', 'csv', 'ods'].indexOf(e) >= 0) return ['xls', 'XLS'];
    if (['ppt', 'pptx', 'odp'].indexOf(e) >= 0) return ['ppt', 'PPT'];
    if (['doc', 'docx', 'odt', 'rtf', 'txt'].indexOf(e) >= 0) return ['doc', 'DOC'];
    if (['png', 'jpg', 'jpeg', 'gif', 'webp'].indexOf(e) >= 0) return ['img', 'IMG'];
    if (e === 'zip') return ['zip', 'ZIP'];
    return ['etc', (e || 'FILE').toUpperCase().slice(0, 4)];
  };
  const FOLDER_SVG = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>';
  async function berkasLoad(box, api, sub) {
    box.innerHTML = '<div class="fx-load"><span class="spinner small"></span> Membuka folder...</div>';
    let r;
    try { r = await getJSON(api + '?f=' + encodeURIComponent(sub || '')); if (!r.ok) throw new Error(r.error || 'Gagal membuka folder.'); }
    catch (e) { box.innerHTML = `<div class="fx-empty">${esc(e.message)}</div>`; return; }
    if (r.outside) { box.innerHTML = `<div class="fx-empty">Tautan ini berada di luar penyimpanan Workhub, jadi isinya tidak ditampilkan di aplikasi. <a href="${esc(r.url)}" target="_blank" rel="noopener">Buka tautan</a></div>`; return; }
    const crumbs = [`<button type="button" class="fx-crumb" data-fx-dir="">${FOLDER_SVG}${esc(r.root.name)}</button>`]
      .concat(r.path.map(x => `<span>/</span><button type="button" class="fx-crumb" data-fx-dir="${esc(x.id)}">${esc(x.name)}</button>`)).join('');
    const items = r.folders.map(f => `<button type="button" class="fx-item dir" data-fx-dir="${esc(f.id)}"><span class="fx-ic dir">${FOLDER_SVG}</span><span class="fx-name"><b>${esc(f.name)}</b><small>Folder</small></span><span class="fx-go">Buka &rsaquo;</span></button>`)
      .concat(r.files.map(f => { const k = kindOf(f.name); return `<div class="fx-item"><span class="fx-ic ${k[0]}">${k[1]}</span><span class="fx-name"><b title="${esc(f.name)}">${esc(f.name)}</b><small>${fmtSize(f.size)}${f.updated ? ' · ' + esc(f.updated) : ''}</small></span>
        <span class="fx-acts"><a class="btn-sm plain" href="${esc(f.url)}" target="_blank" rel="noopener">Buka</a><a class="btn-sm plain" href="${esc(f.download)}">Unduh</a></span></div>`; }));
    const cur = (r.current || r.root).url;
    box.innerHTML = `<div class="fx-head"><div class="fx-crumbs">${crumbs}</div><span class="fx-count">${r.folders.length ? r.folders.length + ' folder · ' : ''}${r.files.length} file</span>
      <a class="btn-sm plain" href="${esc(cur)}" target="_blank" rel="noopener">${/google\.com/.test(cur) ? 'Buka di Google Drive' : 'Buka folder'}</a></div>
      <div class="fx-list">${items.join('') || '<div class="fx-empty">Folder ini kosong.</div>'}</div>${r.truncated ? '<p class="help" style="padding:8px 12px">Hanya 500 item pertama yang ditampilkan.</p>' : ''}`;
  }
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-berkas]');
    if (b) {
      e.preventDefault();
      const tr = b.closest('tr'), next = tr.nextElementSibling;
      if (next && next.classList.contains('fx-row')) { next.remove(); b.classList.remove('on'); b.setAttribute('aria-expanded', 'false'); return; }
      const row = document.createElement('tr'); row.className = 'fx-row';
      row.innerHTML = `<td colspan="${tr.children.length}"><div class="fx" data-api="${esc(b.dataset.berkas)}"></div></td>`;
      tr.after(row); b.classList.add('on'); b.setAttribute('aria-expanded', 'true');
      berkasLoad(row.querySelector('.fx'), b.dataset.berkas, '');
      return;
    }
    const d = e.target.closest('.fx [data-fx-dir]');
    if (d) { e.preventDefault(); const box = d.closest('.fx'); berkasLoad(box, box.dataset.api, d.dataset.fxDir); }
  });

  // ---------- foto profil (dipotong persegi & dikecilkan di browser) ----------
  const pickBtn = $('[data-pick-photo]');
  if (pickBtn) {
    const inp = $('#photoPick');
    pickBtn.onclick = () => inp.click();
    inp.onchange = () => {
      const file = inp.files[0]; if (!file) return;
      if (!/^image\//.test(file.type)) return toast('Pilih file gambar (JPG atau PNG).', 'error');
      const url = URL.createObjectURL(file), img = new Image();
      img.onload = () => {
        URL.revokeObjectURL(url);
        const s = Math.min(img.naturalWidth, img.naturalHeight), sx = (img.naturalWidth - s) / 2, sy = (img.naturalHeight - s) / 2;
        let size = 240, q = 0.86, out = '';
        for (let i = 0; i < 8; i++) {
          const c = document.createElement('canvas'); c.width = c.height = size;
          const g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, size, size); g.drawImage(img, sx, sy, s, s, 0, 0, size, size);
          out = c.toDataURL('image/jpeg', q);
          if (out.length <= 50000) break;
          if (q > 0.6) q -= 0.1; else size = Math.round(size * 0.85);
        }
        const f = $('#photoForm'); f.querySelector('[name=photo]').value = out; f.submit();
      };
      img.onerror = () => toast('Foto tidak bisa dibaca. Coba file JPG atau PNG.', 'error');
      img.src = url;
    };
  }

  // ---------- tautan #tahan membuka formulir tahan ----------
  if (location.hash === '#tahan') { const d = $('#tahan'); if (d) { d.open = true; const t = d.querySelector('textarea'); if (t) setTimeout(() => t.focus(), 50); } }

  // ---------- Kanban: seret kartu ----------
  const kb = $('[data-kanban]');
  if (kb) {
    let drag = null;
    kb.addEventListener('dragstart', e => { const c = e.target.closest('.kcard'); if (!c) return; drag = c; c.classList.add('dragging'); try { e.dataTransfer.setData('text/plain', c.dataset.wid); } catch (er) { } });
    kb.addEventListener('dragend', () => { if (drag) drag.classList.remove('dragging'); $$('.kdrop.over', kb).forEach(x => x.classList.remove('over')); });
    kb.addEventListener('dragover', e => { const d = e.target.closest('.kdrop'); if (!d || !drag) return; e.preventDefault(); $$('.kdrop.over', kb).forEach(x => x !== d && x.classList.remove('over')); d.classList.add('over'); });
    kb.addEventListener('drop', async e => {
      const d = e.target.closest('.kdrop'); if (!d || !drag) return;
      e.preventDefault(); d.classList.remove('over');
      const c = drag; drag = null;
      const to = d.dataset.drop, from = c.dataset.status, id = c.dataset.wid;
      if (to === from) return;
      if (to === 'Menunggu Review') { if (c.dataset.edit === '1' && ['Belum Dimulai', 'Dalam Proses', 'Revisi'].indexOf(from) >= 0) location.href = `/pekerjaan/${id}/ajukan`; else toast('Hanya pemilik pekerjaan yang dapat mengajukan review.', 'error'); return; }
      if (to === 'Ditahan') { if (c.dataset.edit === '1' && ['Belum Dimulai', 'Dalam Proses', 'Revisi'].indexOf(from) >= 0) location.href = `/pekerjaan/${id}#tahan`; else toast(from === 'Menunggu Review' ? 'Pekerjaan yang sedang direview dikembalikan ke PIC dulu sebelum ditahan.' : 'Hanya pemilik pekerjaan yang dapat menahannya.', 'error'); return; }
      if (from === 'Ditahan') { if (c.dataset.edit === '1') location.href = `/pekerjaan/${id}#lanjutkan`; else toast('Hanya pemilik pekerjaan yang dapat melanjutkannya.', 'error'); return; }
      if (from === 'Menunggu Review') { if (c.dataset.decide === '1') location.href = `/pekerjaan/${id}#review`; else toast('Pekerjaan sedang di meja reviewer. Perubahan status lewat keputusan review.', 'error'); return; }
      try { await post(`/pekerjaan/${id}/status`, { status: to }); location.reload(); } catch (er) { toast(er.message, 'error'); }
    });
  }

  // ---------- @mention ----------
  $$('textarea[data-mention]').forEach(ta => {
    let users = [], names = [];
    try { users = JSON.parse($('#mentionUsers').textContent); names = JSON.parse($('#mentionNames').textContent); } catch (e) { }
    const ml = ta.parentNode.querySelector('.mention-list');
    const tokenAt = () => { const m = ta.value.slice(0, ta.selectionStart).match(/@([a-z0-9._-]*)$/i); return m ? m[1].toLowerCase() : null; };
    ta.addEventListener('input', () => {
      const t = tokenAt();
      if (t === null) return ml.classList.add('hidden');
      const hits = users.map((u, i) => [u, names[i]]).filter(x => x[0].indexOf(t) >= 0 || String(x[1]).toLowerCase().indexOf(t) >= 0).slice(0, 6);
      if (!hits.length) return ml.classList.add('hidden');
      ml.innerHTML = hits.map(x => `<button type="button" data-mn="${esc(x[0])}"><span><b>${esc(x[1])}</b><small>@${esc(x[0])}</small></span></button>`).join('');
      ml.classList.remove('hidden');
    });
    ml.addEventListener('mousedown', e => {
      const b = e.target.closest('[data-mn]'); if (!b) return;
      e.preventDefault();
      const pos = ta.selectionStart, v = ta.value, start = v.slice(0, pos).lastIndexOf('@');
      ta.value = v.slice(0, start) + '@' + b.dataset.mn + ' ' + v.slice(pos);
      const np = start + b.dataset.mn.length + 2; ta.focus(); ta.setSelectionRange(np, np); ml.classList.add('hidden');
    });
    ta.addEventListener('keydown', e => { if (e.key === 'Escape') ml.classList.add('hidden'); if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) ta.form.submit(); });
  });

  if (!ME) return;

  // ---------- lonceng & obrolan (polling) ----------
  const ST = { unread: 0, review: 0, lastId: null, contacts: [], chatUnread: {}, chatWith: null, msgs: [], open: false, q: '', started: false };
  const bellBadge = $('#bellBadge');
  function badges() {
    const n = ST.unread + ST.review;
    if (bellBadge) { bellBadge.textContent = n > 99 ? '99+' : n; bellBadge.classList.toggle('hidden', !n); bellBadge.classList.toggle('rv', !ST.unread && ST.review > 0); }
    const c = Object.values(ST.chatUnread).reduce((a, b) => a + b, 0);
    const cb = $('#chatBadge'); if (cb) { cb.textContent = c > 99 ? '99+' : c; cb.classList.toggle('hidden', !c); }
    document.title = (c + n ? `(${c + n}) ` : '') + document.title.replace(/^\(\d+\)\s/, '');
  }
  let timer;
  async function poll() {
    clearTimeout(timer);
    try {
      const r = await getJSON('/api/poll' + (ST.chatWith ? '?with=' + encodeURIComponent(ST.chatWith) : ''));
      if (r.ok) {
        const lid = r.notif.last ? r.notif.last.id : null;
        if (ST.started && lid && lid !== ST.lastId && r.notif.unread > 0) toast(r.notif.last.title, 'ok');
        if (ST.started && r.notif.review > ST.review) toast(r.notif.review + ' tugas menunggu review Anda.', 'ok');
        ST.lastId = lid; ST.unread = r.notif.unread; ST.review = r.notif.review;
        ST.contacts = r.contacts; ST.chatUnread = r.unread || {};
        if (ST.chatWith && r.thread) { ST.msgs = r.thread; msgsRender(); peerRender(); }
        if (ST.open && !ST.chatWith) listRender();
        ST.started = true; badges();
      }
    } catch (e) { }
    timer = setTimeout(poll, ST.chatWith ? 4000 : document.hidden ? 60000 : 20000);
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });
  poll();

  // lonceng
  const panel = $('#notifPanel');
  async function bellOpen() {
    panel.classList.remove('hidden');
    const r0 = $('#btnBell').getBoundingClientRect();
    if (window.innerWidth > 960) { panel.style.top = Math.round(r0.bottom + 10) + 'px'; panel.style.right = Math.max(12, Math.round(window.innerWidth - r0.right)) + 'px'; }
    panel.innerHTML = '<div class="np-head"><b>Notifikasi</b><button class="close" data-nclose aria-label="Tutup">&times;</button></div><div class="np-list"><div class="chat-empty">Memuat...</div></div>';
    const r = await getJSON('/api/notifikasi');
    ST.unread = 0; ST.review = r.review.length; badges();
    const rv = r.review.length ? `<div class="np-sec rv"><div class="np-sec-h">${SVG(IC.review)}Menunggu review Anda <b>${r.review.length}</b></div>${r.review.map(x => `<a class="np-item rv" href="${esc(x.url)}"><span class="np-main"><b>${esc(x.title)}</b><small>${esc({ work: 'Pekerjaan', kajian: 'Kajian risiko', aoi: 'AOI RMI' }[x.entity] || '')}${x.dari ? ' · dari ' + esc(x.dari_nama) : ''}${x.langsung ? '' : ' · antrean umum'}</small><em>${esc(x.ago)}</em></span><span class="np-go">Review</span></a>`).join('')}</div>${r.items.length ? '<div class="np-sec-h plain">Pemberitahuan</div>' : ''}` : '';
    const items = r.items.map(n => `<${n.url ? 'a href="' + esc(n.url) + '"' : 'div'} class="np-item${n.read ? '' : ' unread'}"><span class="np-ic k-${esc(n.kind)}">${SVG(IC.bell)}</span><span class="np-main"><b>${esc(n.title)}</b>${n.body ? `<small>${esc(n.body)}</small>` : ''}<em>${esc(n.ago)}</em></span></${n.url ? 'a' : 'div'}>`).join('');
    $('.np-list', panel).innerHTML = rv + items || '<div class="chat-empty"><b>Belum ada notifikasi</b><br>Pemberitahuan tugas, review, dan tenggat akan muncul di sini.</div>';
  }
  document.addEventListener('click', e => {
    if (e.target.closest('#btnBell')) { panel.classList.contains('hidden') ? bellOpen() : panel.classList.add('hidden'); return; }
    if (e.target.closest('[data-nclose]') || (!panel.classList.contains('hidden') && !e.target.closest('#notifPanel'))) panel.classList.add('hidden');
  });

  // obrolan
  const P = $('#chatPanel');
  const hue = s => { let h = 0; for (const ch of String(s)) h = (h * 31 + ch.charCodeAt(0)) % 360; return h; };
  const ini = n => String(n || '?').split(/\s+/).filter(String).map(x => x[0]).slice(0, 2).join('').toUpperCase();
  const av = c => `<span class="cav${c.online ? ' on' : ''}" style="background:hsl(${hue(c.username)} 60% 92%);color:hsl(${hue(c.username)} 45% 30%)">${c.photo ? `<img src="${esc(c.photo)}" alt="">` : esc(ini(c.full_name))}<i></i></span>`;
  const lastSeen = c => c.online ? 'Online' : c.last == null ? '' : c.last < 3600 ? `aktif ${Math.max(1, Math.round(c.last / 60))} mnt lalu` : `aktif ${Math.round(c.last / 3600)} jam lalu`;
  $('#chatFab').onclick = () => { ST.open = !ST.open; P.classList.toggle('hidden', !ST.open); if (ST.open) openList(); else { ST.chatWith = null; } poll(); };
  function openList() {
    ST.chatWith = null;
    P.innerHTML = `<header class="chat-head"><span class="ch-ic">${SVG(IC.chat)}</span><div><b>Obrolan tim</b><small id="chatOnline"></small></div><button class="close" data-chat-close aria-label="Tutup">&times;</button></header><div class="chat-search"><input type="search" id="chatQ" placeholder="Cari rekan kerja..." value="${esc(ST.q)}"></div><div class="chat-list" id="chatList"></div>`;
    $('#chatQ').addEventListener('input', e => { ST.q = e.target.value; listRender(); });
    listRender();
  }
  function listRender() {
    const L = $('#chatList'); if (!L) return;
    const qv = ST.q.toLowerCase();
    const list = ST.contacts.filter(c => !qv || (c.full_name + ' ' + c.username + ' ' + c.jabatan).toLowerCase().indexOf(qv) >= 0)
      .sort((a, b) => (ST.chatUnread[b.username] || 0) - (ST.chatUnread[a.username] || 0) || (b.online - a.online) || a.full_name.localeCompare(b.full_name, 'id'));
    const o = $('#chatOnline'); if (o) o.textContent = ST.contacts.filter(c => c.online).length + ' rekan sedang online';
    L.innerHTML = list.map(c => { const n = ST.chatUnread[c.username] || 0; return `<button class="chat-row${n ? ' has-unread' : ''}" data-chat-with="${esc(c.username)}">${av(c)}<span class="cr-main"><b>${esc(c.full_name)}</b><small class="${c.online ? 'on' : ''}">${esc(c.online ? 'Online' : [c.jabatan, lastSeen(c)].filter(String).join(' · '))}</small></span>${n ? `<em class="cr-unread">${n}</em>` : ''}</button>`; }).join('') || '<div class="chat-empty">Belum ada rekan lain yang terdaftar.</div>';
  }
  function openThread(u) {
    ST.chatWith = u; ST.msgs = [];
    P.innerHTML = `<header class="chat-head"><button class="chat-back" data-chat-back aria-label="Kembali">&lsaquo;</button><span id="chatPeer"></span><button class="close" data-chat-close aria-label="Tutup">&times;</button></header><div class="chat-msgs" id="chatMsgs"><div class="chat-empty">Memuat...</div></div><form class="chat-compose" id="chatForm"><textarea id="chatText" rows="1" placeholder="Tulis pesan..." maxlength="2000"></textarea><button class="chat-send" type="submit" aria-label="Kirim">${SVG(IC.send)}</button></form>`;
    peerRender();
    const ta = $('#chatText');
    ta.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); } });
    $('#chatForm').addEventListener('submit', e => { e.preventDefault(); send(); });
    ta.focus(); poll();
  }
  function peerRender() {
    const el = $('#chatPeer'); if (!el || !ST.chatWith) return;
    const c = ST.contacts.find(x => x.username === ST.chatWith) || { username: ST.chatWith, full_name: ST.chatWith };
    el.innerHTML = av(c) + `<span class="cp"><b>${esc(c.full_name)}</b><small class="${c.online ? 'on' : ''}">${esc(lastSeen(c) || c.jabatan || 'Offline')}</small></span>`;
  }
  function msgsRender() {
    const box = $('#chatMsgs'); if (!box) return;
    const near = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
    if (!ST.msgs.length) { box.innerHTML = '<div class="chat-empty"><b>Belum ada pesan</b><br>Sapa rekan Anda lebih dulu.</div>'; return; }
    let day = '';
    box.innerHTML = ST.msgs.map(m => { const d = String(m.at).slice(0, 10); let sep = ''; if (d !== day) { day = d; sep = `<div class="chat-day"><span>${esc(d)}</span></div>`; } return sep + `<div class="msg${m.from === ME ? ' me' : ''}"><div class="bub">${esc(m.body)}</div><small>${esc(String(m.at).slice(11, 16))}${m.from === ME && m.read ? ' · dibaca' : ''}</small></div>`; }).join('');
    if (near || ST.force) { box.scrollTop = box.scrollHeight; ST.force = false; }
  }
  async function send() {
    const ta = $('#chatText'); const body = ta.value.trim(); if (!body) return;
    ta.value = '';
    try { const r = await post('/api/chat/kirim', { to: ST.chatWith, body }); ST.msgs.push(r.msg); ST.force = true; msgsRender(); }
    catch (e) { ta.value = body; toast(e.message, 'error'); }
  }
  document.addEventListener('click', e => {
    const w = e.target.closest('[data-chat-with]'); if (w) { openThread(w.dataset.chatWith); return; }
    if (e.target.closest('[data-chat-back]')) { openList(); return; }
    if (e.target.closest('[data-chat-close]')) { ST.open = false; ST.chatWith = null; P.classList.add('hidden'); }
  });
})();
