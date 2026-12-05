(function () {
  const el = document.getElementById('dashData');
  if (!el || !window.Chart) return;
  const d = JSON.parse(el.textContent);
  const pal = ['#94A3B8', '#2AACE2', '#F5B83D', '#EF4444', '#22C55E'];
  const base = { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'bottom', labels: { boxWidth: 12 } } } };
  new Chart(document.getElementById('chStatus'), { type: 'doughnut', data: { labels: Object.keys(d.status), datasets: [{ data: Object.values(d.status), backgroundColor: pal }] }, options: base });
  new Chart(document.getElementById('chCat'), { type: 'bar', data: { labels: Object.keys(d.cat).map(s => s.replace('Laporan Monitoring', 'Monitoring')), datasets: [{ label: 'Aktif', data: Object.values(d.cat), backgroundColor: '#1D5FB3' }] },
    options: Object.assign({}, base, { indexAxis: 'y', plugins: { legend: { display: false } }, scales: { x: { ticks: { precision: 0 } } } }) });
})();
