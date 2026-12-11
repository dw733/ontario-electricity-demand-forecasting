const $ = (selector) => document.querySelector(selector);
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const number = (value, digits = 0) => value == null ? '—' : Number(value).toLocaleString('en-CA', {maximumFractionDigits:digits});
let currentReport = null;
let chartDays = 14;

function message(text, good = false) {
  const element = $('#message');
  element.textContent = text;
  element.className = good ? 'success' : 'error';
  element.hidden = !text;
}

async function api(path, payload) {
  const response = await fetch(path, payload ? {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)} : {});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'The request could not be completed.');
  return data;
}

function showView(view) {
  document.querySelectorAll('[data-panel]').forEach((el) => el.hidden = el.dataset.panel !== view);
  document.querySelectorAll('[data-view]').forEach((el) => el.classList.toggle('active', el.dataset.view === view));
  if (view === 'overview') renderChart();
}

function renderChart() {
  const evaluation = currentReport?.evaluation;
  if (!evaluation) { $('#chart').innerHTML = '<p class="empty">Evaluation and forecasting are withheld until the data gate passes.</p>'; return; }
  const rows = evaluation.test_rows.slice(-chartDays * 24);
  const width = Math.max(280, Math.min(1000, $('#chart').clientWidth));
  const height = 265, left = 53, right = 18, top = 15, bottom = 35;
  const dateTicks = width < 500 ? 3 : 5;
  const low = Math.floor(Math.min(...rows.map((r) => r.lower_mw)) / 1000) * 1000;
  const high = Math.ceil(Math.max(...rows.map((r) => r.upper_mw)) / 1000) * 1000;
  const x = (i) => left + i / Math.max(1, rows.length - 1) * (width-left-right);
  const y = (v) => height-bottom-(v-low)/Math.max(1, high-low)*(height-top-bottom);
  const points = (key) => rows.map((r,i) => `${x(i).toFixed(1)},${y(r[key]).toFixed(1)}`).join(' ');
  const band = rows.map((r,i) => `${x(i).toFixed(1)},${y(r.upper_mw).toFixed(1)}`).concat(rows.map((r,i) => `${x(i).toFixed(1)},${y(r.lower_mw).toFixed(1)}`).reverse()).join(' ');
  let grid = '';
  for (let tick = 0; tick < 5; tick++) {
    const value = low + (high-low)*tick/4;
    grid += `<line x1="${left}" x2="${width-right}" y1="${y(value)}" y2="${y(value)}" stroke="#e7ece6"/><text x="${left-9}" y="${y(value)+4}" text-anchor="end" fill="#71837a" font-size="10">${number(value)}</text>`;
  }
  for (let tick = 0; tick < dateTicks; tick++) {
    const i = Math.round((rows.length-1)*tick/(dateTicks-1));
    grid += `<text x="${x(i)}" y="${height-9}" text-anchor="middle" fill="#71837a" font-size="10">${escapeHtml(rows[i].date.slice(5))}</text>`;
  }
  $('#chart').innerHTML = `<svg viewBox="0 0 ${width} ${height}" aria-hidden="true">${grid}<polygon points="${band}" fill="#d8e9e2" opacity=".65"/><polyline points="${points('actual_mw')}" fill="none" stroke="#173640" stroke-width="1.8"/><polyline points="${points('predicted_mw')}" fill="none" stroke="#148679" stroke-width="1.8"/></svg>`;
  $('#chartNote').textContent = `${rows.length} displayed hours · ${evaluation.selected} · ${number(evaluation.band_coverage_pct,1)}% test band coverage · MW`;
}

function render(data) {
  currentReport = data;
  const quality = data.quality, evaluation = data.evaluation;
  const selected = evaluation?.models.find((model) => model.selected);
  $('#gateBanner').className = 'gate-banner' + (quality.ready ? '' : ' blocked');
  $('#gateBanner').textContent = quality.ready
    ? `Data gate passed. Historical snapshot ends ${quality.last_hour}; all 48 recent hours are present.`
    : `Forecast withheld. ${quality.reasons.join(' ')}`;
  const cards = [
    ['Usable hourly readings', number(quality.valid_hours), `${number(quality.input_rows)} source rows inspected`],
    ['Historical coverage', number(quality.coverage_pct,2) + '%', `${quality.missing_recent} missing in latest 48 hours`],
    ['Held-out mean absolute error', selected ? number(selected.mae_mw) + ' MW' : '—', selected ? `${evaluation.selected} · 14-day test` : 'Withheld by the data gate'],
    ['Data gate', quality.ready ? 'Passed' : 'Blocked', quality.ready ? `${quality.issue_count} findings to inspect` : 'Restore complete, timely readings']
  ];
  $('#metrics').innerHTML = cards.map(([label,value,sub]) => `<section class="metric"><div class="metric-label">${escapeHtml(label)}</div><div class="metric-value">${escapeHtml(value)}</div><div class="metric-sub">${escapeHtml(sub)}</div></section>`).join('');
  $('#issues').innerHTML = quality.issues.length ? quality.issues.slice(0,50).map((issue) => `<tr><td><strong>${escapeHtml(issue.kind.replaceAll('_',' '))}</strong><br><span class="small muted">${escapeHtml(issue.level)}</span></td><td>${escapeHtml(issue.hour)}${issue.row ? `<br><span class="small muted">CSV row ${issue.row}</span>` : ''}</td><td>${escapeHtml(issue.detail)}</td></tr>`).join('') : '<tr><td colspan="3">No invalid, duplicate or missing recent readings were found.</td></tr>';
  $('#issueCount').textContent = `${quality.issue_count} findings`;
  const source = data.source;
  $('#provenance').innerHTML = `<dt>Source</dt><dd>${escapeHtml(source.name)}</dd><dt>Data period</dt><dd>${escapeHtml(quality.first_hour)}<br>${escapeHtml(quality.last_hour)}</dd><dt>Snapshot hash</dt><dd>${escapeHtml(data.snapshot_sha256.slice(0,22))}…</dd><dt>Origin</dt><dd>${source.source_url ? `<a href="${escapeHtml(source.source_url)}" target="_blank" rel="noopener">IESO public report ↗</a>` : 'User-imported file'}</dd><dt>Clock</dt><dd>Hour-ending labels as reported</dd>`;
  $('#sourceNotice').innerHTML = source.copyright_notice ? `${escapeHtml(source.copyright_notice)} <a href="https://www.ieso.ca/terms-of-use" target="_blank" rel="noopener">Terms of use ↗</a>` : '';
  $('#exportJson').href = `/api/export?scenario=${encodeURIComponent(data.scenario)}`;
  $('#exportCsv').disabled = !evaluation;
  if (evaluation) {
    const max = Math.max(...evaluation.forecast.map((r) => r.predicted_mw),1);
    $('#forecast').innerHTML = evaluation.forecast.map((row,i) => `<div class="forecast-bar" style="height:${row.predicted_mw/max*105}px" title="HE ${row.hour_ending}: ${number(row.predicted_mw)} MW">${i%4 === 0 ? `<span>${String(row.hour_ending).padStart(2,'0')}</span>` : ''}</div>`).join('');
    $('#models').innerHTML = evaluation.models.map((model) => `<tr><td><strong>${escapeHtml(model.name)}</strong>${model.selected ? '<span class="model-selected">Selected</span>' : ''}</td><td>${number(model.selection_mae_mw,2)}</td><td>${number(model.mae_mw,2)}</td><td>${number(model.rmse_mw,2)}</td><td>${number(model.bias_mw,2)}</td><td>${number(model.high_demand_mae_mw,2)}</td></tr>`).join('');
    const split = evaluation.split;
    $('#timeline').innerHTML = `<div><strong>Training</strong>${number(split.training_rows)} examples<br>Before ${split.selection_start.slice(0,10)}</div><div><strong>Selection</strong>7 days<br>${split.selection_start.slice(0,10)}</div><div><strong>Calibration</strong>7 days<br>${split.calibration_start.slice(0,10)}</div><div><strong>Final test</strong>14 days<br>${split.test_start.slice(0,10)}</div>`;
    $('#hourErrors').innerHTML = evaluation.hour_errors.map((row) => `<div><span>HE ${String(row.hour_ending).padStart(2,'0')}</span><strong>${number(row.mae_mw)}</strong></div>`).join('');
    $('#chartNote').textContent = `${split.test_rows} test hours · ${number(evaluation.band_coverage_pct,1)}% observed band coverage`;
  } else {
    $('#forecast').innerHTML = '<p class="empty">No forecast released for this snapshot.</p>';
    $('#models').innerHTML = '<tr><td colspan="6">Restore a snapshot that passes the data checks.</td></tr>';
    $('#timeline').innerHTML = '';
    $('#hourErrors').innerHTML = '<p class="empty">Evaluation withheld.</p>';
    $('#chartNote').textContent = 'Repair the feed before comparing predictions.';
  }
  renderChart();
}

async function load() {
  $('#main').setAttribute('aria-busy','true');
  try { render(await api(`/api/report?scenario=${encodeURIComponent($('#scenario').value)}`)); message(''); }
  catch (error) { message(error.message); }
  finally { $('#main').setAttribute('aria-busy','false'); }
}
document.querySelectorAll('[data-view]').forEach((button) => button.addEventListener('click',() => showView(button.dataset.view)));
$('.brand').addEventListener('click',(event) => { event.preventDefault(); showView('overview'); window.scrollTo(0,0); });
document.querySelectorAll('[data-days]').forEach((button) => button.addEventListener('click',() => { chartDays=Number(button.dataset.days); document.querySelectorAll('[data-days]').forEach((el) => el.classList.toggle('selected',el===button)); renderChart(); }));
$('#scenario').addEventListener('change',load);
$('#file').addEventListener('change',async (event) => {
  const file=event.target.files[0]; if(!file) return;
  try { render(await api('/api/import',{csv:await file.text(),name:file.name})); $('#scenario').value='clean'; message('Imported and checked '+file.name,true); }
  catch(error) { message(error.message); }
  event.target.value='';
});
$('#reset').addEventListener('click',async () => { try { render(await api('/api/reset',{})); $('#scenario').value='clean'; message('Bundled historical snapshot restored.',true); } catch(error) { message(error.message); } });
$('#exportCsv').addEventListener('click',() => { if(currentReport?.evaluation) window.location.href=`/api/export?format=csv&scenario=${encodeURIComponent(currentReport.scenario)}`; });
window.addEventListener('resize', renderChart);
load();
