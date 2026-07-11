// Shared professional-report view. ONE report format used in two places:
//   1. the Benchmark page — each competitor's report for a historical case
//   2. run simulation (#scoping) — LokaWorld's live report for a new topic
// A report = verdict (benchmark only) + method + executive summary +
// angle-by-angle analysis + a forecast strip. Text-forward, not charts.

import './report.css';

const esc = (s) => String(s == null ? '' : s)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

// ── number formatting for benchmark forecasts ──────────────────────────
export function fmtVal(v, unit) {
  if (v === null || v === undefined) return '—';
  if (unit === 'k') return Math.abs(v) >= 1000 ? (v / 1000).toFixed(2) + 'M' : v + 'k';
  if (unit === '%') return (v > 0 ? '+' : '') + v + '%';
  return String(v);
}
export function fmtCI(ci, unit) {
  if (!ci) return '';
  return `CI [${fmtVal(Math.min(...ci), unit)} – ${fmtVal(Math.max(...ci), unit)}]`;
}

// ── verdict chip (benchmark only) ──────────────────────────────────────
export function verdictChip(entry, c) {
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
    // show the full option label, not the normalized token ("retreat" → "Insurers retreat");
    // a null/empty choice means "no parseable prediction" — never match an option.
    const opt = entry.choice
      ? (c.options || []).find(o => String(o).toLowerCase().includes(String(entry.choice).toLowerCase()))
      : null;
    v = `<b>${esc(opt || entry.choice || '—')}</b>`;
  } else {
    v = `<b>${fmtVal(entry.pred, c.unit)}</b> <span class="lwr-ci">${fmtCI(entry.ci, c.unit)}</span>`;
  }
  // calConf = observed hit rate of this competitor's confidence bin, fitted
  // from the arena's accumulated history — shown once enough samples exist.
  const cal = entry.calConf != null ? ` · calibrated ${Number(entry.calConf).toFixed(2)}` : '';
  const conf = entry.confidence != null ? `<span class="lwr-conf">confidence ${entry.confidence.toFixed(2)}${cal}</span>` : '';
  return `<div class="lwr-forecast"><span class="lwr-forecast-k">Forecast</span>
    <span class="lwr-forecast-v">${v} ${conf}</span></div>`;
}

// ── shared rich-report fragments ───────────────────────────────────────
const paragraphs = (s) => String(s || '').split(/\n{2,}/).filter(Boolean)
  .map(p => `<p>${esc(p.trim())}</p>`).join('');

// One angle/department section. Handles both the thin shape {name,text} and
// the rich shape {name,mandate,perspective,text,impacts,risks,confidence}.
function richAngleHTML(a) {
  const impacts = (a.impacts || []).map(im => `
    <li><span style="color:${DIR_COLOR(im.direction)};font-weight:600">[${esc(im.direction || '·')}]</span>
      ${esc(im.aspect || '')}${im.magnitude ? ` <span class="lwr-mag">(${esc(im.magnitude)})</span>` : ''}
      ${im.rationale ? ` — ${esc(im.rationale)}` : ''}</li>`).join('');
  const risks = (a.risks && a.risks.length)
    ? `<p class="lwr-risk">Risks: ${a.risks.map(esc).join('; ')}</p>` : '';
  const conf = a.confidence != null ? ` <span class="lwr-mandate">· conf ${Number(a.confidence).toFixed(2)}</span>` : '';
  return `
    <div class="lwr-angle">
      <span class="lwr-angle-name">${esc(a.name)}${a.mandate ? ` <span class="lwr-mandate">· ${esc(a.mandate)}</span>` : ''}${conf}</span>
      ${a.perspective && a.perspective !== a.text ? `<p class="lwr-persp">${esc(a.perspective)}</p>` : ''}
      ${impacts ? `<ul class="lwr-impacts">${impacts}</ul>` : ''}
      ${a.text ? `<p>${esc(a.text)}</p>` : ''}
      ${risks}
    </div>`;
}

const keyFindingsHTML = (kf) => (kf && kf.length)
  ? `<div class="lwr-kf"><span class="lwr-angle-name">Key findings</span>
      <ul>${kf.map(f => `<li>${esc(f)}</li>`).join('')}</ul></div>`
  : '';

// Full professional report — the drill-down (modal) view of one competitor's
// report for one case. Renders every field the arena captured; degrades
// gracefully on the old thin schema.
export function fullReportHTML({ comp, entry, c, win }) {
  const r = entry.report || {};
  const tag = comp.kind === 'agent'
    ? `<span class="lwr-tag lwr-tag--agent">${esc(comp.tagline || 'Multi-agent simulation')}</span>`
    : `<span class="lwr-tag">Frontier model · single-shot</span>`;
  const net = r.net ? NET[r.net] || null : null;
  return `
    <header class="lwr-head">
      <div class="lwr-id">
        ${win ? '<span class="lwr-rank">Best</span>' : ''}
        <span class="lwr-name">${esc(comp.name)}</span>${tag}
      </div>
      ${verdictChip(entry, c)}
    </header>
    ${r.method ? `<p class="lwr-method">${esc(r.method)}</p>` : ''}
    ${forecastStrip(entry, c)}
    ${r.summary ? `<div class="lwr-exec"><span class="lwr-angle-name">Executive summary</span>${paragraphs(r.summary)}</div>` : ''}
    ${keyFindingsHTML(r.keyFindings)}
    ${r.factSheet ? `<details class="lwr-facts"><summary class="lwr-angle-name">Shared fact base (inputs given to every department)</summary><pre>${esc(r.factSheet)}</pre></details>` : ''}
    ${(r.angles && r.angles.length) ? `<div class="lwr-angles">${r.angles.map(richAngleHTML).join('')}</div>` : ''}
    ${r.crossCutting ? `<div class="lwr-cross"><span class="lwr-angle-name">Cross-cutting assessment</span><p>${esc(r.crossCutting)}</p></div>` : ''}
    ${(r.risks && r.risks.length) ? `<p class="lwr-risk" style="margin-top:1rem">Risks to this forecast: ${r.risks.map(esc).join('; ')}</p>` : ''}
    ${r.rationale && r.rationale !== r.summary ? `<div class="lwr-exec" style="margin-top:1rem"><span class="lwr-angle-name">Why this number</span><p>${esc(r.rationale)}</p></div>` : ''}`;
}

// Simulation-process replay — how LokaWorld reached the answer: each
// department analyses in parallel from its mandate, then the chief analyst
// synthesizes. Rebuilt from the captured per-department structure.
export function processReplayHTML({ comp, entry, c }) {
  const r = entry.report || {};
  const angles = r.angles || [];
  const netOf = (a) => {
    let pos = 0, neg = 0;
    (a.impacts || []).forEach(im => {
      const d = String(im.direction || '').toLowerCase();
      if (d.includes('正') || d.includes('pos')) pos++;
      if (d.includes('负') || d.includes('neg')) neg++;
    });
    return pos > neg ? 'positive' : neg > pos ? 'negative' : 'mixed';
  };
  const steps = [];
  steps.push({ k: 'DISPATCH', body: `<p>Topic framed as <b>${esc(c.tag || '')}</b> — ${angles.length} departments briefed, each constrained to its own mandate. All analyse in parallel.</p>` });
  if (r.factSheet) {
    steps.push({
      k: 'FACTS',
      title: 'Shared fact base compiled — identical inputs for every department',
      body: `<pre class="lwr-facts-pre">${esc(r.factSheet)}</pre>`,
    });
  }
  angles.forEach((a, i) => {
    const net = NET[netOf(a)] || NET.mixed;
    steps.push({
      k: `ANALYST ${String(i + 1).padStart(2, '0')}`,
      title: `${esc(a.name)}${a.mandate ? ` <span class="lwr-mandate">· ${esc(a.mandate)}</span>` : ''}`,
      dot: net.color,
      body: `${a.perspective ? `<p class="lwr-persp">“${esc(a.perspective)}”</p>` : ''}
             ${a.text && a.text !== a.perspective ? `<p>${esc(a.text)}</p>` : ''}
             ${(a.risks && a.risks.length) ? `<p class="lwr-risk">flags: ${a.risks.map(esc).join('; ')}</p>` : ''}`,
    });
  });
  // cross-department hearing: departments that revised after seeing conflicting peers
  angles.filter(a => a.revised).forEach(a => steps.push({
    k: 'HEARING', dot: '#e9c46a',
    title: `${esc(a.name)} — revised after the cross-department hearing`,
    body: a.revisionNote ? `<p>${esc(a.revisionNote)}</p>` : '',
  }));
  const net = r.net ? (NET[r.net] || NET.mixed) : null;
  // old-schema runs carried only a one-line summary — use it as the headline
  const headline = r.headline || (r.summary && r.summary.length <= 220 ? r.summary : '');
  steps.push({
    k: 'SYNTHESIS', dot: net ? net.color : null,
    title: 'Chief analyst — cross-department synthesis',
    body: `${r.crossCutting ? `<p>${esc(r.crossCutting)}</p>` : ''}
           ${headline ? `<p class="lwr-persp">→ ${esc(headline)}</p>` : ''}`,
  });
  return `
    <p class="lwr-proc-intro">Replay of the live run — no script, no retries: what each department reported, in the order the synthesis received it.</p>
    <div class="lwr-proc">
      ${steps.map((s, i) => `
        <div class="lwr-proc-step" style="--i:${i}">
          <span class="lwr-proc-k">${s.k}${s.dot ? ` <i style="background:${s.dot}"></i>` : ''}</span>
          <div class="lwr-proc-b">
            ${s.title ? `<span class="lwr-proc-t">${s.title}</span>` : ''}
            ${s.body}
          </div>
        </div>`).join('')}
    </div>`;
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
  // a competitor whose live call failed (no prediction) — render a slim,
  // honest "did not complete" card instead of an empty/ugly one.
  const failed = (!r.angles || !r.angles.length) && /^\(failed/.test(r.summary || '');
  if (failed) {
    const why = (r.summary || '').replace(/^\(failed:\s*/, '').replace(/\)$/, '');
    return `<article class="lwr-card ${comp.kind === 'agent' ? 'lwr-card--agent' : ''}">
      <header class="lwr-head">
        <div class="lwr-id"><span class="lwr-name">${esc(comp.name)}</span>
          <span class="lwr-tag">Frontier model · single-shot</span></div>
        <span class="lwr-verdict is-miss"><i>–</i>Did not complete</span>
      </header>
      <p class="lwr-method" style="color:#8b6b6b">未返回预测（${esc(why)}）— 重跑可补上。</p>
    </article>`;
  }
  return reportCard({
    name: comp.name, tagline: comp.tagline, kind: comp.kind, win,
    verdictHTML: verdictChip(entry, c),
    methodTxt: r.method,
    summary: r.summary,
    angles: r.angles,
    forecastHTML: forecastStrip(entry, c),
  });
}

// ── org-panel analysis report → report card (the run-simulation output) ─
const NET = {
  positive: { label: 'Net positive', color: '#34d399' },
  negative: { label: 'Net negative', color: '#f87171' },
  mixed: { label: 'Mixed', color: '#e9c46a' },
};
const DIR_COLOR = (d) => {
  const s = String(d || '');
  if (s.includes('正') || /pos/i.test(s)) return '#34d399';
  if (s.includes('负') || /neg/i.test(s)) return '#f87171';
  return '#94a3b8';
};

// d = org-panel report: { headline:{summary,net_assessment,confidence},
//   dimensions:[{department,mandate,perspective,impacts,risks,assessment,confidence}],
//   cross_cutting, prediction:{direction,point_estimate,unit,ci_80,confidence,rationale} }
export function panelReportCard(d, { title = 'LokaWorld' } = {}) {
  d = d || {};
  const h = d.headline || {};
  const dims = d.dimensions || [];
  const pred = d.prediction || {};
  const net = NET[h.net_assessment] || NET.mixed;

  const angleHTML = dims.map(dim => {
    const impacts = (dim.impacts || []).map(im => `
      <li><span style="color:${DIR_COLOR(im.direction)};font-weight:600">[${esc(im.direction || '·')}]</span>
        ${esc(im.aspect || '')}${im.magnitude ? ` <span class="lwr-mag">(${esc(im.magnitude)})</span>` : ''}
        ${im.rationale ? ` — ${esc(im.rationale)}` : ''}</li>`).join('');
    const risks = (dim.risks && dim.risks.length)
      ? `<p class="lwr-risk">Risks: ${dim.risks.map(esc).join('; ')}</p>` : '';
    return `
      <div class="lwr-angle">
        <span class="lwr-angle-name">${esc(dim.department)}${dim.mandate ? ` <span class="lwr-mandate">· ${esc(dim.mandate)}</span>` : ''}</span>
        ${dim.perspective ? `<p>${esc(dim.perspective)}</p>` : ''}
        ${impacts ? `<ul class="lwr-impacts">${impacts}</ul>` : ''}
        ${dim.assessment ? `<p class="lwr-assess">${esc(dim.assessment)}</p>` : ''}
        ${risks}
      </div>`;
  }).join('');

  const forecast = (pred.direction || pred.point_estimate != null)
    ? `<div class="lwr-forecast"><span class="lwr-forecast-k">Forecast</span>
        <span class="lwr-forecast-v"><b>${esc(pred.direction || '')}${pred.point_estimate != null ? ' ' + esc(pred.point_estimate) + (pred.unit ? esc(pred.unit) : '') : ''}</b>
        ${Array.isArray(pred.ci_80) ? `<span class="lwr-ci">CI [${pred.ci_80.map(esc).join(' – ')}]</span>` : ''}
        ${pred.confidence != null ? `<span class="lwr-conf">confidence ${Number(pred.confidence).toFixed(2)}</span>` : ''}</span></div>`
    : '';

  return `
    <article class="lwr-card lwr-card--agent">
      <header class="lwr-head">
        <div class="lwr-id">
          <span class="lwr-name">${esc(title)}</span>
          <span class="lwr-tag lwr-tag--agent">Multi-agent simulation</span>
        </div>
        <span class="lwr-verdict" style="color:${net.color};background:${net.color}1a">
          <i>●</i>${net.label}${h.confidence != null ? ` · ${Number(h.confidence).toFixed(2)}` : ''}</span>
      </header>
      <p class="lwr-method">${esc(`${dims.length} department${dims.length === 1 ? '' : 's'} analysed from mandate → chief-analyst synthesis`)}</p>
      ${h.summary ? `<p class="lwr-summary">${esc(h.summary)}</p>` : ''}
      ${d.executive_summary ? `<div class="lwr-exec"><span class="lwr-angle-name">Executive summary</span>${paragraphs(d.executive_summary)}</div>` : ''}
      ${keyFindingsHTML(d.key_findings)}
      ${angleHTML ? `<div class="lwr-angles">${angleHTML}</div>` : ''}
      ${d.cross_cutting ? `<div class="lwr-cross"><span class="lwr-angle-name">Cross-cutting assessment</span><p>${esc(d.cross_cutting)}</p></div>` : ''}
      ${forecast}
    </article>`;
}

// ── org-simulation (stance-vote) → report card [legacy / not in the main UI] ─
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
