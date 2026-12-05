/* Kalkulator Risiko - semua perhitungan berjalan di browser. */
(function () {
'use strict';
const $ = (s, r) => (r || document).querySelector(s);
const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
const esc = s => String(s === undefined || s === null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// =====================================================================
// HALAMAN: KALKULATOR RISIKO (semua dihitung di browser)
// =====================================================================
const KAL = {
  tabs: [['cba', 'CBA'], ['zscore', 'Z-Score'], ['appetite', 'Kapasitas & Appetite'], ['var', 'Value at Risk'], ['skor', 'Skor Risiko'], ['lain', 'Lainnya']],
  def: {
    cba: { judul: '', invest: 10000000000, tahun: 5, diskonto: 10, manfaat: 3500000000, biaya: 800000000, tumbuh: 3, sisa: 1000000000, perTahun: '' },
    zscore: { model: 'z2em', ta: 100000000000, ca: 30000000000, cl: 20000000000, re: 15000000000, ebit: 8000000000, ekuitas: 45000000000, sales: 60000000000, tl: 55000000000 },
    appetite: { basis: 'ekuitas', ekuitas: 500000000000, ekuitasMin: 350000000000, labaRkap: 40000000000, pctLaba: 50, langsung: 100000000000, appetite: 40, toleransi: 60, eksposur: 0,
      kategori: 'Risiko Strategis;25\nRisiko Keuangan;30\nRisiko Operasional;25\nRisiko Kepatuhan;10\nRisiko Reputasi;10' },
    var: { metode: 'param', nilai: 50000000000, cl: 95, hari: 10, mu: 0.02, sigma: 1.5, data: '', jenisData: 'harga', sim: 10000 },
    skor: { lInh: 4, iInh: 4, lRes: 3, iRes: 3 },
    lain: { ead: 1000000000, pd: 5, lgd: 45, aset: 2000000000, ef: 30, aro: 0.5, prob: 20, dampak: 500000000 }
  }
};
const knum = v => { const n = Number(String(v === undefined || v === null ? '' : v).replace(',', '.')); return isFinite(n) ? n : 0; };
const kfmt = (x, d) => isFinite(x) ? Number(x).toLocaleString('id-ID', { minimumFractionDigits: d || 0, maximumFractionDigits: d || 0 }) : '-';
const krp = x => isFinite(x) ? (x < 0 ? '-Rp ' : 'Rp ') + kfmt(Math.abs(x)) : '-';
const kpct = (x, d) => isFinite(x) ? kfmt(x * 100, d === undefined ? 2 : d) + '%' : '-';
const KST = {};
function kState(t) { if (!KST[t]) KST[t] = Object.assign({}, KAL.def[t]); return KST[t]; }
// invers distribusi normal standar (pendekatan Acklam)
function normInv(p) {
  const a = [-39.69683028665376, 220.9460984245205, -275.9285104469687, 138.357751867269, -30.66479806614716, 2.506628277459239];
  const b = [-54.47609879822406, 161.5858368580409, -155.6989798598866, 66.80131188771972, -13.28068155288572];
  const c = [-0.007784894002430293, -0.3223964580411365, -2.400758277161838, -2.549732539343734, 4.374664141464968, 2.938163982698783];
  const d = [0.007784695709041462, 0.3224671290700398, 2.445134137142996, 3.754408661907416];
  const pl = 0.02425;
  let q, r;
  if (p < pl) { q = Math.sqrt(-2 * Math.log(p)); return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1); }
  if (p > 1 - pl) { q = Math.sqrt(-2 * Math.log(1 - p)); return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1); }
  q = p - 0.5; r = q * q;
  return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1);
}
const normPdf = z => Math.exp(-z * z / 2) / Math.sqrt(2 * Math.PI);
function kField(t, k, l, o) {
  o = o || {};
  const v = kState(t)[k];
  let input;
  if (o.opts) input = `<select data-kk="${k}">${o.opts.map(x => `<option value="${esc(x[0])}"${String(x[0]) === String(v) ? ' selected' : ''}>${esc(x[1])}</option>`).join('')}</select>`;
  else if (o.area) input = `<textarea data-kk="${k}" rows="${o.rows || 5}" placeholder="${esc(o.ph || '')}">${esc(v)}</textarea>`;
  else input = `<span class="kin">${o.pre ? `<i>${esc(o.pre)}</i>` : ''}<input ${o.text ? 'type="text"' : 'type="number" step="any"'} data-kk="${k}" value="${esc(v)}"${o.ph ? ` placeholder="${esc(o.ph)}"` : ''}>${o.suf ? `<em>${esc(o.suf)}</em>` : ''}</span>`;
  return `<label class="${o.w ? 'wide' : ''}"><span class="lbl">${esc(l)}</span>${input}${o.help ? `<span class="help">${esc(o.help)}</span>` : ''}${o.rp && !o.opts ? `<span class="help kfmt" data-kf="${k}">${krp(knum(v))}</span>` : ''}</label>`;
}
function kShort(val) {
  const m = String(val).match(/^(-?)Rp ([\d.]+)$/);
  if (!m || val.length <= 16) return null;
  const n = Number(m[2].replace(/\./g, ''));
  const [d, u] = n >= 1e12 ? [1e12, 'triliun'] : n >= 1e9 ? [1e9, 'miliar'] : [1e6, 'juta'];
  return `${m[1]}Rp ${kfmt(n / d, 2)} ${u}`;
}
const kRes = (label, val, cls, sub) => { const sh = kShort(val); return `<div class="kres ${cls || ''}"><small>${esc(label)}</small><b${sh ? ` title="${esc(val)}"` : ''}>${sh || val}</b>${sh ? `<em class="kfull">${esc(val)}</em>` : ''}${sub ? `<em>${sub}</em>` : ''}</div>`; };
const kVerdict = (cls, title, text) => `<div class="kverdict ${cls}"><b>${esc(title)}</b><p>${text}</p></div>`;

// ---------- 1. Cost Benefit Analysis ----------
function calcCBA(s) {
  const n = Math.max(1, Math.min(50, Math.round(knum(s.tahun)))), r = knum(s.diskonto) / 100, g = knum(s.tumbuh) / 100;
  const inv = knum(s.invest);
  let rows = [];
  const custom = String(s.perTahun || '').trim().split(/\n+/).map(l => l.split(/[;\t|]/).map(x => knum(x.trim().replace(/\./g, '').replace(',', '.')))).filter(a => a.length >= 2 && (a[0] || a[1]));
  const N = custom.length || n;
  for (let t = 1; t <= N; t++) {
    let m = custom.length ? custom[t - 1][0] : knum(s.manfaat) * Math.pow(1 + g, t - 1);
    const c = custom.length ? custom[t - 1][1] : knum(s.biaya);
    if (t === N) m += knum(s.sisa);
    rows.push({ t, m, c, net: m - c });
  }
  let cum = -inv, dcum = -inv, pvB = 0, pvC = inv, payback = null, dpayback = null;
  rows.forEach(x => {
    x.df = 1 / Math.pow(1 + r, x.t); x.pv = x.net * x.df; pvB += x.m * x.df; pvC += x.c * x.df;
    const prev = cum, dprev = dcum; cum += x.net; dcum += x.pv; x.cum = dcum;
    if (payback === null && cum >= 0 && x.net > 0) payback = x.t - 1 + (-prev) / x.net;
    if (dpayback === null && dcum >= 0 && x.pv > 0) dpayback = x.t - 1 + (-dprev) / x.pv;
  });
  const npvAt = rate => rows.reduce((a, x) => a + x.net / Math.pow(1 + rate, x.t), -inv);
  let irr = null, lo = -0.99, hi = 10;
  if (npvAt(lo) * npvAt(hi) < 0) { for (let i = 0; i < 200; i++) { const mid = (lo + hi) / 2; if (npvAt(lo) * npvAt(mid) <= 0) hi = mid; else lo = mid; } irr = (lo + hi) / 2; }
  const npv = dcum, bcr = pvC ? pvB / pvC : NaN, totalNet = rows.reduce((a, x) => a + x.net, 0), roi = inv ? (totalNet - inv) / inv : NaN;
  return { rows, npv, bcr, irr, payback, dpayback, roi, pvB, pvC, inv, r };
}
function viewCBA() {
  const s = kState('cba'), x = calcCBA(s);
  const layak = x.npv > 0 && x.bcr > 1;
  return {
    inputs: kField('cba', 'invest', 'Investasi awal (tahun 0)', { rp: 1, pre: 'Rp' }) + kField('cba', 'tahun', 'Umur proyek', { suf: 'tahun' }) +
      kField('cba', 'diskonto', 'Tingkat diskonto (WACC / hurdle rate)', { suf: '%' }) + kField('cba', 'manfaat', 'Manfaat / pendapatan per tahun', { rp: 1, pre: 'Rp' }) +
      kField('cba', 'tumbuh', 'Pertumbuhan manfaat per tahun', { suf: '%' }) + kField('cba', 'biaya', 'Biaya operasional per tahun', { rp: 1, pre: 'Rp' }) +
      kField('cba', 'sisa', 'Nilai sisa di akhir umur proyek', { rp: 1, pre: 'Rp' }) +
      kField('cba', 'perTahun', 'Arus kas per tahun (opsional)', { area: 1, w: 1, rows: 4, ph: 'Satu baris per tahun: manfaat;biaya\ncontoh:\n3500000000;800000000\n3800000000;850000000', help: 'Jika diisi, kolom manfaat, pertumbuhan, dan biaya di atas diabaikan. Nilai sisa tetap ditambahkan di tahun terakhir.' }),
    result: `<div class="kres-grid">${kRes('Net Present Value (NPV)', krp(x.npv), x.npv >= 0 ? 'good' : 'bad')}${kRes('Benefit-Cost Ratio (BCR)', kfmt(x.bcr, 2), x.bcr >= 1 ? 'good' : 'bad')}
      ${kRes('Internal Rate of Return (IRR)', x.irr === null ? 'tidak terdefinisi' : kpct(x.irr), x.irr !== null && x.irr > x.r ? 'good' : 'warn', 'dibanding diskonto ' + kpct(x.r))}${kRes('ROI sederhana', kpct(x.roi), x.roi >= 0 ? 'good' : 'bad')}
      ${kRes('Payback period', x.payback === null ? 'tidak balik modal' : kfmt(x.payback, 1) + ' tahun')}${kRes('Discounted payback', x.dpayback === null ? 'tidak balik modal' : kfmt(x.dpayback, 1) + ' tahun')}</div>
      ${kVerdict(layak ? 'good' : 'bad', layak ? 'Layak secara finansial' : 'Belum layak secara finansial', layak ? `NPV positif (${krp(x.npv)}) dan BCR ${kfmt(x.bcr, 2)} di atas 1: nilai kini manfaat lebih besar dari nilai kini biaya pada tingkat diskonto ${kpct(x.r)}.` : `NPV ${krp(x.npv)} dan BCR ${kfmt(x.bcr, 2)}. Manfaat belum menutup biaya pada tingkat diskonto ${kpct(x.r)}. Tinjau asumsi manfaat, biaya, atau struktur investasi.`)}
      <div class="table-wrap"><table class="ktable"><thead><tr><th>Tahun</th><th class="right">Manfaat</th><th class="right">Biaya</th><th class="right">Arus bersih</th><th class="right">Faktor diskonto</th><th class="right">Nilai kini</th><th class="right">Kumulatif (PV)</th></tr></thead>
      <tbody><tr><td>0</td><td class="right">-</td><td class="right">${kfmt(x.inv)}</td><td class="right">${kfmt(-x.inv)}</td><td class="right">1,0000</td><td class="right">${kfmt(-x.inv)}</td><td class="right">${kfmt(-x.inv)}</td></tr>
      ${x.rows.map(r => `<tr><td>${r.t}</td><td class="right">${kfmt(r.m)}</td><td class="right">${kfmt(r.c)}</td><td class="right">${kfmt(r.net)}</td><td class="right">${kfmt(r.df, 4)}</td><td class="right">${kfmt(r.pv)}</td><td class="right ${r.cum < 0 ? 'late' : ''}">${kfmt(r.cum)}</td></tr>`).join('')}</tbody></table></div>`,
    ringkasan: `NPV ${krp(x.npv)}; BCR ${kfmt(x.bcr, 2)}; IRR ${x.irr === null ? '-' : kpct(x.irr)}; ${layak ? 'layak' : 'belum layak'}`
  };
}

// ---------- 2. Altman Z-Score ----------
const ZMODEL = {
  z: { l: 'Z (perusahaan publik, manufaktur)', c: [1.2, 1.4, 3.3, 0.6, 1.0], k: 0, safe: 2.99, grey: 1.81, eq: 'Nilai pasar ekuitas' },
  z1: { l: "Z' (perusahaan tertutup / non-publik)", c: [0.717, 0.847, 3.107, 0.420, 0.998], k: 0, safe: 2.9, grey: 1.23, eq: 'Nilai buku ekuitas' },
  z2: { l: "Z'' (non-manufaktur / jasa)", c: [6.56, 3.26, 6.72, 1.05, 0], k: 0, safe: 2.6, grey: 1.1, eq: 'Nilai buku ekuitas' },
  z2em: { l: "Z'' pasar berkembang (non-manufaktur + konstanta 3,25)", c: [6.56, 3.26, 6.72, 1.05, 0], k: 3.25, safe: 5.85, grey: 4.15, eq: 'Nilai buku ekuitas' }
};
function viewZ() {
  const s = kState('zscore'), m = ZMODEL[s.model] || ZMODEL.z2em, ta = knum(s.ta);
  const X = [(knum(s.ca) - knum(s.cl)) / ta, knum(s.re) / ta, knum(s.ebit) / ta, knum(s.ekuitas) / knum(s.tl), knum(s.sales) / ta];
  const Z = m.k + X.reduce((a, x, i) => a + (isFinite(x) ? x : 0) * m.c[i], 0);
  const zone = Z > m.safe ? ['good', 'Zona aman', 'Kemungkinan kesulitan keuangan rendah; kapasitas menanggung risiko relatif kuat.'] : Z >= m.grey ? ['warn', 'Zona abu-abu', 'Perlu kewaspadaan; kapasitas risiko terbatas, sebaiknya selera risiko dijaga konservatif.'] : ['bad', 'Zona distress', 'Indikasi tekanan keuangan; kapasitas menanggung risiko tambahan rendah.'];
  const names = ['X1 Modal kerja / Total aset', 'X2 Laba ditahan / Total aset', 'X3 EBIT / Total aset', 'X4 Ekuitas / Total liabilitas', 'X5 Penjualan / Total aset'];
  const maxScale = Math.max(m.safe * 1.5, Z * 1.1, 1);
  return {
    inputs: kField('zscore', 'model', 'Model Z-Score', { w: 1, opts: Object.keys(ZMODEL).map(k => [k, ZMODEL[k].l]) }) +
      kField('zscore', 'ta', 'Total aset', { rp: 1, pre: 'Rp' }) + kField('zscore', 'ca', 'Aset lancar', { rp: 1, pre: 'Rp' }) + kField('zscore', 'cl', 'Liabilitas lancar', { rp: 1, pre: 'Rp' }) +
      kField('zscore', 're', 'Laba ditahan', { rp: 1, pre: 'Rp' }) + kField('zscore', 'ebit', 'EBIT (laba sebelum bunga & pajak)', { rp: 1, pre: 'Rp' }) +
      kField('zscore', 'ekuitas', m.eq, { rp: 1, pre: 'Rp' }) + kField('zscore', 'tl', 'Total liabilitas', { rp: 1, pre: 'Rp' }) +
      (m.c[4] ? kField('zscore', 'sales', 'Penjualan / pendapatan', { rp: 1, pre: 'Rp' }) : ''),
    result: `<div class="kres-grid">${kRes('Nilai Z-Score', kfmt(Z, 2), zone[0], m.l)}${kRes('Batas zona aman', '> ' + kfmt(m.safe, 2))}${kRes('Batas zona distress', '< ' + kfmt(m.grey, 2))}</div>
      <div class="kgauge"><div class="kg-bar"><span class="kg-d" style="width:${m.grey / maxScale * 100}%"></span><span class="kg-g" style="width:${(m.safe - m.grey) / maxScale * 100}%"></span><span class="kg-s"></span></div>
        <i class="kg-pin" style="left:${Math.max(0, Math.min(100, Z / maxScale * 100))}%"><b>${kfmt(Z, 2)}</b></i><div class="kg-lab"><span>Distress</span><span>Abu-abu</span><span>Aman</span></div></div>
      ${kVerdict(zone[0], zone[1], zone[2])}
      <div class="table-wrap"><table class="ktable"><thead><tr><th>Rasio</th><th class="right">Nilai</th><th class="right">Bobot</th><th class="right">Kontribusi</th></tr></thead><tbody>
      ${X.map((x, i) => m.c[i] ? `<tr><td>${names[i]}</td><td class="right">${kfmt(x, 4)}</td><td class="right">${kfmt(m.c[i], 3)}</td><td class="right">${kfmt(x * m.c[i], 3)}</td></tr>` : '').join('')}
      ${m.k ? `<tr><td>Konstanta pasar berkembang</td><td></td><td></td><td class="right">${kfmt(m.k, 2)}</td></tr>` : ''}</tbody></table></div>
      <p class="help" style="margin-top:10px">Bobot dan batas zona mengikuti model Altman yang umum dipakai. Hasil sebaiknya dibaca bersama rasio keuangan lain dan kondisi industri.</p>`,
    ringkasan: `Z ${kfmt(Z, 2)} (${zone[1]}, ${m.l})`
  };
}

// ---------- 3. Kapasitas, appetite, toleransi, limit ----------
function viewAppetite() {
  const s = kState('appetite');
  const cap = s.basis === 'ekuitas' ? knum(s.ekuitas) - knum(s.ekuitasMin) : s.basis === 'laba' ? knum(s.labaRkap) * knum(s.pctLaba) / 100 : knum(s.langsung);
  const ap = cap * knum(s.appetite) / 100, tol = cap * knum(s.toleransi) / 100;
  const cats = String(s.kategori || '').split(/\n+/).map(l => l.split(/[;\t|]/)).filter(a => a[0] && a[0].trim()).map(a => ({ n: a[0].trim(), w: knum(a[1]), e: a.length > 2 ? knum(a[2]) : null }));
  const totW = cats.reduce((a, c) => a + c.w, 0);
  const eks = knum(s.eksposur);
  const warn = [];
  if (cap <= 0) warn.push('Kapasitas risiko nol atau negatif: periksa angka ekuitas/basis.');
  if (knum(s.toleransi) < knum(s.appetite)) warn.push('Toleransi risiko sebaiknya lebih besar dari selera risiko.');
  if (knum(s.toleransi) > 100) warn.push('Toleransi risiko melebihi kapasitas risiko.');
  if (cats.length && Math.abs(totW - 100) > 0.01) warn.push(`Total bobot limit ${kfmt(totW, 1)}%, sebaiknya 100%.`);
  const st = v => v <= ap ? ['good', 'Dalam selera risiko'] : v <= tol ? ['warn', 'Dalam toleransi'] : v <= cap ? ['bad', 'Melampaui toleransi'] : ['bad', 'Melampaui kapasitas'];
  const scale = Math.max(cap, eks, 1);
  return {
    inputs: kField('appetite', 'basis', 'Dasar kapasitas risiko', { w: 1, opts: [['ekuitas', 'Ekuitas aktual dikurangi ekuitas minimum yang wajib dijaga'], ['laba', 'Persentase dari laba/EBITDA RKAP'], ['langsung', 'Isi nilai kapasitas secara langsung']] }) +
      (s.basis === 'ekuitas' ? kField('appetite', 'ekuitas', 'Ekuitas aktual', { rp: 1, pre: 'Rp' }) + kField('appetite', 'ekuitasMin', 'Ekuitas minimum yang wajib dijaga', { rp: 1, pre: 'Rp', help: 'Misalnya untuk menjaga rasio utang/covenant atau ketentuan pemegang saham.' })
        : s.basis === 'laba' ? kField('appetite', 'labaRkap', 'Laba/EBITDA RKAP', { rp: 1, pre: 'Rp' }) + kField('appetite', 'pctLaba', 'Persentase yang siap dipertaruhkan', { suf: '%' })
          : kField('appetite', 'langsung', 'Kapasitas risiko', { rp: 1, pre: 'Rp' })) +
      kField('appetite', 'appetite', 'Selera risiko (risk appetite)', { suf: '% kapasitas' }) + kField('appetite', 'toleransi', 'Toleransi risiko (risk tolerance)', { suf: '% kapasitas' }) +
      kField('appetite', 'eksposur', 'Total eksposur risiko saat ini (opsional)', { rp: 1, pre: 'Rp', help: 'Misalnya total nilai dampak risiko residual dari profil risiko.' }) +
      kField('appetite', 'kategori', 'Alokasi limit per kategori', { area: 1, w: 1, rows: 6, ph: 'kategori;bobot %;eksposur (opsional)', help: 'Satu baris per kategori: nama;bobot %;eksposur saat ini (opsional). Limit = selera risiko × bobot.' }),
    result: `<div class="kres-grid">${kRes('Kapasitas risiko (risk capacity)', krp(cap), 'navy', 'kerugian maksimum yang masih bisa ditanggung')}${kRes('Toleransi risiko (risk tolerance)', krp(tol), 'warn', kfmt(knum(s.toleransi), 1) + '% dari kapasitas')}${kRes('Selera risiko (risk appetite)', krp(ap), 'good', kfmt(knum(s.appetite), 1) + '% dari kapasitas')}</div>
      <div class="kstack"><div class="ks-row"><span>Kapasitas</span><i style="width:${cap / scale * 100}%" class="c3"></i><b>${krp(cap)}</b></div>
        <div class="ks-row"><span>Toleransi</span><i style="width:${tol / scale * 100}%" class="c2"></i><b>${krp(tol)}</b></div>
        <div class="ks-row"><span>Selera</span><i style="width:${ap / scale * 100}%" class="c1"></i><b>${krp(ap)}</b></div>
        ${eks ? `<div class="ks-row"><span>Eksposur</span><i style="width:${eks / scale * 100}%" class="c4"></i><b>${krp(eks)}</b></div>` : ''}</div>
      ${eks ? kVerdict(st(eks)[0], 'Eksposur saat ini: ' + st(eks)[1], `Eksposur ${krp(eks)} dibanding selera ${krp(ap)}, toleransi ${krp(tol)}, dan kapasitas ${krp(cap)}.`) : ''}
      ${warn.length ? `<div class="flash error" style="margin:12px 0">${warn.map(esc).join('<br>')}</div>` : ''}
      ${cats.length ? `<div class="table-wrap"><table class="ktable"><thead><tr><th>Kategori risiko</th><th class="right">Bobot</th><th class="right">Limit risiko</th><th class="right">Eksposur</th><th>Status</th></tr></thead><tbody>
        ${cats.map(c => { const lim = ap * c.w / 100; const ss = c.e === null ? null : c.e <= lim ? ['good', 'Dalam limit'] : c.e <= lim * knum(s.toleransi) / Math.max(knum(s.appetite), 0.0001) ? ['warn', 'Melewati limit'] : ['bad', 'Jauh di atas limit'];
          return `<tr><td>${esc(c.n)}</td><td class="right">${kfmt(c.w, 1)}%</td><td class="right">${krp(lim)}</td><td class="right">${c.e === null ? '-' : krp(c.e)}</td><td>${ss ? `<span class="badge ${ss[0] === 'good' ? 'green' : ss[0] === 'warn' ? 'amber' : 'red'}"><i></i>${ss[1]}</span>` : '-'}</td></tr>`; }).join('')}</tbody></table></div>` : ''}
      <p class="help" style="margin-top:10px">Persentase selera dan toleransi adalah pilihan kebijakan perusahaan (misalnya yang ditetapkan dalam Risk Appetite Statement), bukan angka baku.</p>`,
    ringkasan: `Kapasitas ${krp(cap)}; toleransi ${krp(tol)}; selera ${krp(ap)}`
  };
}

// ---------- 4. Value at Risk ----------
function parseSeries(txt) { return String(txt || '').split(/[\s;]+/).map(x => x.trim().replace('%', '')).filter(Boolean).map(x => Number(x.indexOf(',') >= 0 ? x.replace(/\./g, '').replace(',', '.') : x)).filter(isFinite); }
function viewVaR() {
  const s = kState('var'), V = knum(s.nilai), cl = Math.min(99.99, Math.max(50, knum(s.cl))) / 100, h = Math.max(1, knum(s.hari));
  let mu = knum(s.mu) / 100, sig = knum(s.sigma) / 100, varr = NaN, es = NaN, note = '', n = 0;
  const z = normInv(cl);
  if (s.metode === 'hist') {
    let d = parseSeries(s.data);
    if (s.jenisData === 'harga') d = d.slice(1).map((p, i) => p / d[i] - 1).filter(isFinite); else d = d.map(x => x / 100);
    n = d.length;
    if (n >= 10) {
      const sorted = d.slice().sort((a, b) => a - b), k = Math.max(0, Math.floor((1 - cl) * n) - 1);
      const q = sorted[k], tail = sorted.slice(0, k + 1);
      varr = -q * V * Math.sqrt(h); es = -(tail.reduce((a, x) => a + x, 0) / tail.length) * V * Math.sqrt(h);
      mu = d.reduce((a, x) => a + x, 0) / n; sig = Math.sqrt(d.reduce((a, x) => a + (x - mu) * (x - mu), 0) / (n - 1));
      note = `Dihitung dari ${n} data return historis, diskalakan ke ${h} hari dengan akar waktu.`;
    } else note = 'Masukkan minimal 10 data return (atau 11 data harga) untuk metode historis.';
  } else if (s.metode === 'mc') {
    const N = Math.max(1000, Math.min(50000, Math.round(knum(s.sim)))), sims = new Array(N);
    for (let i = 0; i < N; i++) { const u1 = Math.random() || 1e-12, u2 = Math.random(); const g = Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2); sims[i] = mu * h + sig * Math.sqrt(h) * g; }
    sims.sort((a, b) => a - b); const k = Math.max(0, Math.floor((1 - cl) * N) - 1), tail = sims.slice(0, k + 1);
    varr = -sims[k] * V; es = -(tail.reduce((a, x) => a + x, 0) / tail.length) * V; n = N;
    note = `Simulasi Monte Carlo ${kfmt(N)} skenario return berdistribusi normal. Hasil sedikit berubah setiap dihitung ulang.`;
  } else {
    varr = (z * sig * Math.sqrt(h) - mu * h) * V; es = (sig * Math.sqrt(h) * normPdf(z) / (1 - cl) - mu * h) * V;
    note = `Metode parametrik (varians-kovarians), z = ${kfmt(z, 4)} untuk tingkat keyakinan ${kfmt(cl * 100, 1)}%.`;
  }
  return {
    inputs: kField('var', 'metode', 'Metode', { w: 1, opts: [['param', 'Parametrik (varians-kovarians)'], ['hist', 'Simulasi historis (dari data)'], ['mc', 'Monte Carlo']] }) +
      kField('var', 'nilai', 'Nilai posisi / portofolio', { rp: 1, pre: 'Rp' }) + kField('var', 'cl', 'Tingkat keyakinan', { suf: '%', help: 'Umumnya 95% atau 99%.' }) + kField('var', 'hari', 'Periode kepemilikan', { suf: 'hari' }) +
      (s.metode === 'hist' ? kField('var', 'jenisData', 'Jenis data', { opts: [['harga', 'Harga / nilai (return dihitung otomatis)'], ['return', 'Return harian dalam %']] }) +
        kField('var', 'data', 'Data historis', { area: 1, w: 1, rows: 6, ph: 'Tempel data dari Excel, satu angka per baris (urut dari terlama)', help: n ? `${n} data terbaca.` : 'Bisa ditempel langsung dari kolom Excel.' })
        : kField('var', 'mu', 'Rata-rata return harian', { suf: '%' }) + kField('var', 'sigma', 'Volatilitas (deviasi standar) harian', { suf: '%' }) + (s.metode === 'mc' ? kField('var', 'sim', 'Jumlah simulasi', { suf: 'skenario' }) : '')),
    result: `<div class="kres-grid">${kRes(`Value at Risk ${kfmt(cl * 100, 1)}%, ${h} hari`, krp(varr), 'bad', isFinite(varr) && V ? kpct(varr / V) + ' dari nilai posisi' : '')}${kRes('Expected Shortfall (CVaR)', krp(es), 'warn', 'rata-rata kerugian saat melewati VaR')}${kRes('Volatilitas harian', kpct(sig, 3), '', 'rata-rata return ' + kpct(mu, 3))}</div>
      ${isFinite(varr) ? kVerdict('navy', 'Cara membaca', `Dengan keyakinan ${kfmt(cl * 100, 1)}%, kerugian dalam ${h} hari diperkirakan tidak melebihi <b>${krp(varr)}</b>. Pada ${kfmt((1 - cl) * 100, 1)}% kondisi terburuk, rata-rata kerugian sekitar <b>${krp(es)}</b>.`) : ''}
      <p class="help" style="margin-top:10px">${esc(note)} VaR mengasumsikan kondisi pasar normal; lengkapi dengan stress test untuk skenario ekstrem.</p>`,
    ringkasan: `VaR ${kfmt(cl * 100, 1)}% ${h} hari ${krp(varr)}; ES ${krp(es)}`
  };
}

// ---------- 5. Skor risiko (peta risiko 5x5 perusahaan) ----------
// Level dibaca ke samping: baris = probabilitas (1-5), kolom = dampak (1-5).
// Angka di tiap sel adalah level risiko 1-25 sesuai peta risiko perusahaan (bukan probabilitas x dampak).
const PETA = {
  5: [7, 12, 17, 22, 25],
  4: [4, 9, 14, 19, 24],
  3: [3, 8, 13, 18, 23],
  2: [2, 6, 11, 16, 21],
  1: [1, 5, 10, 15, 20]
};
const PROB_LBL = { 5: 'Hampir Selalu Terjadi', 4: 'Sering Terjadi', 3: 'Mungkin Terjadi', 2: 'Jarang Terjadi', 1: 'Hampir Tidak Pernah Terjadi' };
// [kelas warna, nama kategori, level minimum]
const KATEGORI = [['t', 'Tinggi', 20], ['mt', 'Menengah - Tinggi', 16], ['m', 'Menengah', 12], ['rm', 'Rendah - Menengah', 6], ['r', 'Rendah', 1]];
const levelRisiko = (p, d) => PETA[p][d - 1];
const LV = n => KATEGORI.find(k => n >= k[2]);
const lvCls = k => k[0] === 't' || k[0] === 'mt' ? 'bad' : k[0] === 'm' ? 'warn' : 'good';
function viewSkor() {
  const s = kState('skor'), cl = v => Math.min(5, Math.max(1, Math.round(knum(v))));
  const pi = cl(s.lInh), di = cl(s.iInh), pr = cl(s.lRes), dr = cl(s.iRes);
  const inh = levelRisiko(pi, di), res = levelRisiko(pr, dr);
  const kI = LV(inh), kR = LV(res);
  const optP = [5, 4, 3, 2, 1].map(n => [n, n + ' - ' + PROB_LBL[n]]).reverse();
  const optD = [[1, '1'], [2, '2'], [3, '3'], [4, '4'], [5, '5']];
  let cells = '';
  for (let p = 5; p >= 1; p--) {
    cells += `<div class="pg-lbl"><span>${esc(PROB_LBL[p])}</span><b>${p}</b></div>`;
    for (let d = 1; d <= 5; d++) {
      const n = levelRisiko(p, d), isI = p === pi && d === di, isR = p === pr && d === dr;
      const mk = (isI ? '<i class="mk inh" title="Level risiko inheren">I</i>' : '') + (isR ? '<i class="mk res" title="Level risiko residual">R</i>' : '');
      cells += `<div class="pg-c pr-${LV(n)[0]}${isI || isR ? ' on' : ''}" title="Probabilitas ${p}, dampak ${d}: level ${n} (${esc(LV(n)[1])})"><span>${n}</span>${mk ? `<div class="mks">${mk}</div>` : ''}</div>`;
    }
  }
  const RENTANG = { r: '1-5', rm: '6-11', m: '12-15', mt: '16-19', t: '20-25' };
  const peta = `<div class="peta"><div class="peta-grid"><div class="pg-y"><span>PROBABILITAS</span></div>${cells}
    <div class="pg-corner"></div>${[1, 2, 3, 4, 5].map(d => `<div class="pg-x">${d}</div>`).join('')}<div class="pg-xt">DAMPAK</div></div>
    <div class="peta-leg">${KATEGORI.slice().reverse().map(k => `<span><i class="sw pr-${k[0]}"></i>${esc(k[1])} <em>${RENTANG[k[0]]}</em></span>`).join('')}
      <span class="sep"><i class="mk inh">I</i>Inheren</span><span><i class="mk res">R</i>Residual</span></div></div>`;
  const turun = inh - res;
  return {
    inputs: kField('skor', 'lInh', 'Probabilitas (inheren)', { opts: optP }) + kField('skor', 'iInh', 'Dampak (inheren)', { opts: optD }) +
      kField('skor', 'lRes', 'Probabilitas (residual)', { opts: optP }) + kField('skor', 'iRes', 'Dampak (residual)', { opts: optD }) +
      '<p class="help wide">Level dibaca dari peta risiko: cari baris probabilitas, lalu geser ke samping sampai kolom dampak. Angka di sel itu adalah level risikonya.</p>',
    result: `<div class="kres-grid">${kRes('Level risiko inheren', String(inh), lvCls(kI), kI[1] + ' · P' + pi + ' x D' + di)}${kRes('Level risiko residual', String(res), lvCls(kR), kR[1] + ' · P' + pr + ' x D' + dr)}${kRes('Penurunan level', turun > 0 ? turun + ' level' : turun < 0 ? 'Naik ' + (-turun) + ' level' : 'Tetap', turun > 0 ? 'good' : turun < 0 ? 'bad' : 'navy')}</div>
      ${res > inh ? kVerdict('bad', 'Residual lebih tinggi dari inheren', 'Periksa kembali isian. Setelah kontrol, level risiko residual biasanya sama atau lebih rendah dari inheren.') : ''}
      ${peta}`,
    ringkasan: `Inheren level ${inh} (${kI[1]}, P${pi} D${di}); residual level ${res} (${kR[1]}, P${pr} D${dr})`
  };
}

// ---------- 6. Lainnya ----------
function viewLain() {
  const s = kState('lain');
  const el = knum(s.ead) * knum(s.pd) / 100 * knum(s.lgd) / 100;
  const sle = knum(s.aset) * knum(s.ef) / 100, ale = sle * knum(s.aro);
  const ev = knum(s.prob) / 100 * knum(s.dampak);
  return {
    inputs: `<h3 class="ksub">Expected Loss (risiko kredit)</h3>` + kField('lain', 'ead', 'Exposure at Default (EAD)', { rp: 1, pre: 'Rp' }) + kField('lain', 'pd', 'Probability of Default (PD)', { suf: '%' }) + kField('lain', 'lgd', 'Loss Given Default (LGD)', { suf: '%' }) +
      `<h3 class="ksub">Annualized Loss Expectancy (risiko operasional)</h3>` + kField('lain', 'aset', 'Nilai aset terdampak', { rp: 1, pre: 'Rp' }) + kField('lain', 'ef', 'Exposure factor (porsi rusak per kejadian)', { suf: '%' }) + kField('lain', 'aro', 'Frekuensi kejadian per tahun (ARO)', { suf: 'kali/tahun' }) +
      `<h3 class="ksub">Nilai harapan risiko</h3>` + kField('lain', 'prob', 'Probabilitas terjadi', { suf: '%' }) + kField('lain', 'dampak', 'Dampak finansial bila terjadi', { rp: 1, pre: 'Rp' }),
    result: `<div class="kres-grid">${kRes('Expected Loss = EAD × PD × LGD', krp(el), 'bad')}${kRes('Single Loss Expectancy', krp(sle), 'warn', 'nilai aset × exposure factor')}${kRes('Annualized Loss Expectancy', krp(ale), 'bad', 'SLE × frekuensi per tahun')}${kRes('Nilai harapan risiko', krp(ev), 'navy', 'probabilitas × dampak')}</div>
      <p class="help" style="margin-top:10px">Expected Loss dipakai untuk mencadangkan kerugian piutang/kredit. ALE membantu menilai apakah biaya kontrol per tahun sepadan dengan kerugian yang dicegah. Nilai harapan risiko berguna untuk memprioritaskan risiko di profil risiko.</p>`,
    ringkasan: `EL ${krp(el)}; ALE ${krp(ale)}; nilai harapan ${krp(ev)}`
  };
}
const KVIEW = { cba: viewCBA, zscore: viewZ, appetite: viewAppetite, var: viewVaR, skor: viewSkor, lain: viewLain };


// ---------------- halaman ----------------
const root = $('#kalRoot');
let tab = (location.hash || '#cba').slice(1);
if (!KVIEW[tab]) tab = 'cba';
let cur;
function draw(full) {
  cur = KVIEW[tab]();
  if (full) $('#kForm').innerHTML = cur.inputs;
  $('#kRes').innerHTML = cur.result;
}
function renderTabs() {
  $('#kTabs').innerHTML = KAL.tabs.map(t => `<button type="button" class="tab ${t[0] === tab ? 'active' : ''}" data-ktab="${t[0]}">${esc(t[1])}</button>`).join('');
}
function openTab(t) { tab = t; history.replaceState(null, '', '#' + t); renderTabs(); draw(true); }
const structural = ['model', 'basis', 'metode', 'pakaiEfek', 'jenisData'];
let timer;
$('#kForm').addEventListener('input', e => {
  const x = e.target.closest('[data-kk]'); if (!x) return;
  kState(tab)[x.dataset.kk] = x.value;
  const f = $(`[data-kf="${x.dataset.kk}"]`); if (f) f.textContent = krp(knum(x.value));
  clearTimeout(timer); timer = setTimeout(() => draw(false), 120);
});
$('#kForm').addEventListener('change', e => { const x = e.target.closest('[data-kk]'); if (x && structural.indexOf(x.dataset.kk) >= 0) { kState(tab)[x.dataset.kk] = x.value; draw(true); } });
$('#kTabs').addEventListener('click', e => { const b = e.target.closest('[data-ktab]'); if (b) openTab(b.dataset.ktab); });
$('#kReset').onclick = () => { KST[tab] = Object.assign({}, KAL.def[tab]); draw(true); };
$('#kPrint').onclick = () => window.print();
const api = (url, body) => fetch(url, { method: body ? 'POST' : 'GET', credentials: 'same-origin', headers: Object.assign({ 'X-CSRF-Token': document.body.dataset.csrf }, body ? { 'Content-Type': 'application/json' } : {}), body: body ? JSON.stringify(body) : undefined }).then(r => r.json());
if ($('#kSave')) $('#kSave').onclick = async () => {
  const judul = ($('#kJudul').value || '').trim();
  if (!judul) { window.WH.toast('Isi nama perhitungan terlebih dahulu.', 'error'); $('#kJudul').focus(); return; }
  const r = await api('/api/kalkulasi', { jenis: tab, judul, input: kState(tab), ringkasan: cur.ringkasan });
  if (!r.ok) return window.WH.toast(r.error || 'Gagal menyimpan.', 'error');
  $('#kJudul').value = ''; window.WH.toast('Perhitungan tersimpan.', 'ok'); loadHist();
};
const labelOf = j => (KAL.tabs.find(t => t[0] === j) || [j, j])[1];
async function loadHist() {
  const r = await api('/api/kalkulasi');
  const B = $('#kHistBody');
  if (!r.ok) { B.innerHTML = `<div class="empty">${esc(r.error || 'Gagal memuat.')}</div>`; return; }
  B.innerHTML = r.rows.length ? `<div class="table-wrap"><table><thead><tr><th style="width:40%">Perhitungan</th><th>Jenis</th><th>Oleh</th><th>Waktu</th><th></th></tr></thead><tbody>${r.rows.map(x => `<tr><td><b>${esc(x.judul)}</b><small>${esc(x.ringkasan)}</small></td><td><span class="tag">${esc(labelOf(x.jenis))}</span></td><td>${esc(x.oleh)}</td><td>${esc(x.ago)}</td><td><div class="actions"><button class="btn-sm plain" data-kload="${x.id}">Buka</button>${x.can_del ? `<button class="btn-sm plain danger" data-kdel="${x.id}">Hapus</button>` : ''}</div></td></tr>`).join('')}</tbody></table></div>` : '<div class="empty">Belum ada perhitungan yang disimpan.</div>';
  B.onclick = async e => {
    const ld = e.target.closest('[data-kload]');
    if (ld) { const x = r.rows.find(y => String(y.id) === ld.dataset.kload); try { KST[x.jenis] = Object.assign({}, KAL.def[x.jenis], JSON.parse(x.input || '{}')); } catch (er) { } openTab(x.jenis); window.scrollTo(0, 0); window.WH.toast('Perhitungan "' + x.judul + '" dibuka.', 'ok'); return; }
    const dl = e.target.closest('[data-kdel]');
    if (dl && window.confirm('Hapus perhitungan ini?')) { const res = await api('/api/kalkulasi/' + dl.dataset.kdel + '/hapus', {}); if (!res.ok) window.WH.toast(res.error, 'error'); loadHist(); }
  };
}
$('#kForm').addEventListener('submit', e => e.preventDefault());
renderTabs(); draw(true); loadHist();
})();
