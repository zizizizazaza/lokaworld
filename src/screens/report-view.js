// Shared professional-report view. ONE report format used in two places:
//   1. the Benchmark page — each competitor's report for a historical case
//   2. run simulation (#scoping) — LokaWorld's live report for a new topic
// A report = verdict (benchmark only) + method + executive summary +
// angle-by-angle analysis + a forecast strip. Text-forward, not charts.

import './report.css';

const esc = (s) => String(s == null ? '' : s)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

// ── number formatting for benchmark forecasts ──────────────────────────
function fmtVal(v, unit) {
  if (v === null || v === undefined) return '—';
  if (unit === 'k') return Math.abs(v) >= 1000 ? (v / 1000).toFixed(2) + 'M' : v + 'k';
  if (unit === '%') return (v > 0 ? '+' : '') + v + '%';
  return String(v);
}
function fmtCI(ci, unit) {
  if (!ci) return '';
  return `CI [${fmtVal(Math.min(...ci), unit)} – ${fmtVal(Math.max(...ci), unit)}]`;
}

// ── verdict chip (benchmark only) ──────────────────────────────────────
function verdictChip(entry, c) {
  if (!entry || (entry.correct === undefined)) return '';
  const hit = !!entry.correct;
  const bits = [hit ? 'Correct' : (c.type === 'match' ? 'Wrong' : 'Off band')];
  if (c.type === 'range') {
    if (entry.errPct !== null && entry.errPct !== undefined) bits.push(`${entry.errPct}% off`);
    if (entry.within) bits.push('within 80% CI');
  }
  return `<span class="lwr-verdict ${hit ? 'is-hit' : 'is-miss'}">
    <i>${hit ? '✓' : '✕'}</i>${bits.join(' · ')}</span>`;
}

// ── forecast strip ─────────────────────────────────────────────────────
function forecastStrip(entry, c) {
  if (!entry) return '';
  let v;
  if (c.type === 'match') {
    v = `<b>${esc(entry.choice)}</b>`;
  } else {
    v = `<b>${fmtVal(entry.pred, c.unit)}</b> <span class="lwr-ci">${fmtCI(entry.ci, c.unit)}</span>`;
  }
  const conf = entry.confidence != null ? `<span class="lwr-conf">confidence ${entry.confidence.toFixed(2)}</span>` : '';
  return `<div class="lwr-forecast"><span class="lwr-forecast-k">Forecast</span>
    <span class="lwr-forecast-v">${v} ${conf}</span></div>`;
}

// ── the report card ────────────────────────────────────────────────────
// model: { name, tagline, kind:'agent'|'model', win?:bool, verdictHTML?, methodTxt, summary, angles:[{name,text}], forecastHTML? }
export function reportCard(model) {
  const angles = (model.angles || []).map(a => `
    <div class="lwr-angle">
      <span class="lwr-angle-name">${esc(a.name)}</span>
      <p>${esc(a.text)}</p>
    </div>`).join('');
  const tag = model.kind === 'agent'
    ? `<span class="lwr-tag lwr-tag--agent">${esc(model.tagline || 'Agent')}</span>`
    : `<span class="lwr-tag">Frontier model · single-shot</span>`;
  return `
    <article class="lwr-card ${model.kind === 'agent' ? 'lwr-card--agent' : ''} ${model.win ? 'is-win' : ''}">
      <header class="lwr-head">
        <div class="lwr-id">
          ${model.win ? '<span class="lwr-rank">Best</span>' : ''}
          <span class="lwr-name">${esc(model.name)}</span>
          ${tag}
        </div>
        ${model.verdictHTML || ''}
      </header>
      ${model.methodTxt ? `<p class="lwr-method">${esc(model.methodTxt)}</p>` : ''}
      ${model.summary ? `<p class="lwr-summary">${esc(model.summary)}</p>` : ''}
      ${angles ? `<div class="lwr-angles">${angles}</div>` : ''}
      ${model.forecastHTML || ''}
    </article>`;
}

// Benchmark: a competitor's report for one case → card.
export function competitorCard({ comp, entry, c, win }) {
  const r = entry.report || {};
  return reportCard({
    name: comp.name, tagline: comp.tagline, kind: comp.kind, win,
    verdictHTML: verdictChip(entry, c),
    methodTxt: r.method,
    summary: r.summary,
    angles: r.angles,
    forecastHTML: forecastStrip(entry, c),
  });
}

// ── run simulation → the same report card ──────────────────────────────
const STANCE_COLOR = { '支持': '#34d399', '中立': '#94a3b8', '反对': '#f87171' };
function distText(dist) {
  if (!dist) return '';
  return ['支持', '中立', '反对'].map(k => {
    const p = Math.round((dist[k] || 0) * 100);
    return `<span style="color:${STANCE_COLOR[k]}">${k} ${p}%</span>`;
  }).join(' · ');
}

// Normalise an org-simulation (or org-panel) report into a report card model.
export function simReportCard(d, { title = 'LokaWorld' } = {}) {
  d = d || {};
  const overall = d.overall || {};
  const headline = d.headline || {};
  const depts = d.departments || [];
  const nPer = d.n_per_leaf || d.n || null;

  // reportCard escapes text; sim angles carry inline stance markup, so build
  // the angle block here directly.
  const angleHTML = depts.map(dep => {
    const name = esc(dep.name || dep.department || 'Department');
    const stance = dep.stance ? ` — <b style="color:${STANCE_COLOR[dep.stance] || '#cbd5e1'}">${esc(dep.stance)}</b>` : '';
    const body = dep.kind === 'synthesis' ? esc(dep.rationale || '') : distText(dep.distribution);
    return `<div class="lwr-angle"><span class="lwr-angle-name">${name}${stance}</span><p>${body}</p></div>`;
  }).join('');

  const forecast = overall.stance
    ? `<div class="lwr-forecast"><span class="lwr-forecast-k">Position</span>
        <span class="lwr-forecast-v"><b style="color:${STANCE_COLOR[overall.stance] || '#e5e7eb'}">${esc(overall.stance)}</b>
        ${overall.confidence != null ? `<span class="lwr-conf">confidence ${Number(overall.confidence).toFixed(2)}</span>` : ''}</span></div>`
    : '';

  const method = `Multi-agent simulation · ${depts.length} department${depts.length === 1 ? '' : 's'}`
    + (nPer ? ` × ${nPer} personas → bottom-up synthesis` : ' → synthesis');

  return `
    <article class="lwr-card lwr-card--agent">
      <header class="lwr-head">
        <div class="lwr-id">
          <span class="lwr-name">${esc(title)}</span>
          <span class="lwr-tag lwr-tag--agent">Multi-agent simulation</span>
        </div>
      </header>
      <p class="lwr-method">${esc(method)}</p>
      ${headline.summary || overall.rationale ? `<p class="lwr-summary">${esc(headline.summary || overall.rationale)}</p>` : ''}
      ${angleHTML ? `<div class="lwr-angles">${angleHTML}</div>` : ''}
      ${d.cross_cutting ? `<p class="lwr-summary" style="opacity:.85"><b>Cross-cutting:</b> ${esc(d.cross_cutting)}</p>` : ''}
      ${forecast}
    </article>`;
}
