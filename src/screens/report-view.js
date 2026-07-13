// Shared professional-report view. ONE report format used in two places:
//   1. the Benchmark page — each competitor's report for a historical case
//   2. the arena pipeline — LokaWorld's live panel report per benchmark case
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

// ── benchmark stat bar (P1-5) ──────────────────────────────────────────
// A row of 3-4 BIG numbers pulled from the forecast + verdict so a reader
// gets the whole story (predicted vs actual, how far off, how calibrated)
// before reading a word of prose. Only shown for benchmark cases — the arena
// pipeline has no ground truth to compare against, so it returns ''.
export function benchStatBar(entry, c) {
  if (!entry || !c || !c.actual || entry.correct === undefined) return '';
  const stats = [];
  if (c.type === 'match') {
    const opt = entry.choice
      ? (c.options || []).find(o => String(o).toLowerCase().includes(String(entry.choice).toLowerCase()))
      : null;
    stats.push({ k: 'Predicted', v: esc(opt || entry.choice || '—') });
    stats.push({ k: 'Actual', v: esc(c.actual.headline || c.actual.value || '—') });
    stats.push({ k: 'Verdict', v: entry.correct ? 'Correct' : 'Wrong',
                 tone: entry.correct ? 'ok' : 'bad' });
  } else {
    stats.push({ k: 'Predicted', v: fmtVal(entry.pred, c.unit) });
    if (c.actual.value != null) stats.push({ k: 'Actual', v: fmtVal(c.actual.value, c.unit) });
    if (entry.errPct != null && entry.errPct !== '') {
      stats.push({ k: 'Error', v: `${entry.errPct}%`, tone: entry.correct ? 'ok' : 'bad' });
    }
  }
  if (entry.calConf != null) {
    stats.push({ k: 'Calibrated conf.', v: Number(entry.calConf).toFixed(2) });
  } else if (entry.confidence != null) {
    stats.push({ k: 'Confidence', v: Number(entry.confidence).toFixed(2) });
  }
  const shown = stats.slice(0, 4);
  if (!shown.length) return '';
  const toneColor = (t) => t === 'ok' ? '#0F7B6C' : t === 'bad' ? '#dc2626' : '#37352F';
  return `<div class="lwr-statbar" style="display:flex;flex-wrap:wrap;gap:10px;margin:14px 0 18px;">
    ${shown.map(s => `
      <div class="lwr-stat" style="flex:1 1 120px;min-width:110px;padding:12px 14px;border:1px solid rgba(0,0,0,0.08);border-radius:10px;background:#faf9f7;">
        <div class="lwr-stat-v" style="font-family:'Inter Tight',sans-serif;font-size:1.35rem;font-weight:700;line-height:1.15;color:${toneColor(s.tone)};">${s.v}</div>
        <div class="lwr-stat-k" style="font-family:'JetBrains Mono',monospace;font-size:0.6rem;letter-spacing:0.06em;text-transform:uppercase;color:#9B9A97;margin-top:5px;">${esc(s.k)}</div>
      </div>`).join('')}
  </div>`;
}

// Collapsible section wrapper (P1-5 accordion). Default collapsed; pass
// open=true for the section that should be expanded on load (Executive
// summary). The <summary> row reuses the report's section-name styling.
function detailsBlock(title, innerHTML, open = false) {
  if (!innerHTML) return '';
  return `<details class="lwr-acc"${open ? ' open' : ''} style="margin:0 0 6px;border-top:1px solid rgba(0,0,0,0.06);padding-top:8px;">
    <summary class="lwr-angle-name" style="cursor:pointer;list-style:none;user-select:none;">${esc(title)}</summary>
    <div style="margin-top:8px;">${innerHTML}</div>
  </details>`;
}

// Scenario Analysis → three columns (P1-5). Scans an angle's text for
// bull / base / bear (or 牛市/基准/熊市, optimistic/base/pessimistic) labelled
// blocks; renders 3 cards when it finds at least two. Returns null otherwise
// so the caller falls back to the normal section body.
function scenarioCardsHTML(text) {
  const t = String(text || '');
  if (!t.trim()) return null;
  const specs = [
    { key: 'bull', color: '#0F7B6C', label: 'Bull / Optimistic',
      re: /(bull|optimistic|upside|乐观|牛市|牛|best[- ]?case)/i },
    { key: 'base', color: '#c2a15a', label: 'Base / Central',
      re: /(base|baseline|central|中性|基准|基线|基|most[- ]?likely)/i },
    { key: 'bear', color: '#dc2626', label: 'Bear / Pessimistic',
      re: /(bear|pessimistic|downside|悲观|熊市|熊|worst[- ]?case)/i },
  ];
  // Split on blank-line paragraphs, tag each to the first scenario it names.
  const blocks = t.split(/\n{2,}/).map(b => b.trim()).filter(Boolean);
  const found = { bull: [], base: [], bear: [] };
  let current = null;
  for (const b of blocks) {
    const head = b.split('\n')[0];
    const hit = specs.find(s => s.re.test(head));
    if (hit) { current = hit.key; found[hit.key].push(b); }
    else if (current) { found[current].push(b); }
  }
  const filled = specs.filter(s => found[s.key].length);
  if (filled.length < 2) return null;
  return `<div class="lwr-scenarios" style="display:grid;grid-template-columns:repeat(${filled.length},1fr);gap:12px;margin:6px 0 4px;">
    ${filled.map(s => `
      <div style="border:1px solid rgba(0,0,0,0.08);border-top:3px solid ${s.color};border-radius:10px;padding:12px 14px;background:#fff;">
        <div style="font-family:'JetBrains Mono',monospace;font-size:0.62rem;letter-spacing:0.06em;text-transform:uppercase;color:${s.color};font-weight:700;margin-bottom:8px;">${s.label}</div>
        <div style="font-size:0.86rem;line-height:1.6;color:#44403C;">${sectionBody(found[s.key].join('\n\n'))}</div>
      </div>`).join('')}
  </div>`;
}

// ── shared rich-report fragments ───────────────────────────────────────
const paragraphs = (s) => String(s || '').split(/\n{2,}/).filter(Boolean)
  .map(p => `<p>${esc(p.trim()).replace(/\n/g, '<br>')}</p>`).join('');

// Consulting-report section body: blank lines separate paragraphs, and short
// lines without terminal punctuation are sub-headings (the de-markdowned
// report loses its ### markers, but the shape survives). Without this the
// whole section renders as one unbroken wall of text.
function sectionBody(t) {
  return String(t || '').split(/\n{2,}/).filter(Boolean).map(b => {
    b = b.trim();
    const isHead = b.length < 90 && !b.includes('\n') && !/[.。;；,，]$/.test(b);
    return isHead
      ? `<p class="lwr-subhead">${esc(b)}</p>`
      : `<p>${esc(b).replace(/\n/g, '<br>')}</p>`;
  }).join('');
}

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
  // Scenario Analysis sections get the three-column bull/base/bear treatment
  // when their text splits cleanly into scenarios; otherwise normal body.
  const isScenario = /scenario|情景|情境/i.test(String(a.name || ''));
  const scenarioCards = (isScenario && a.text) ? scenarioCardsHTML(a.text) : null;
  const bodyHTML = a.text
    ? (scenarioCards || `<div class="lwr-angle-body">${sectionBody(a.text)}</div>`)
    : '';
  return `
    <div class="lwr-angle">
      <span class="lwr-angle-name">${esc(a.name)}${a.mandate ? ` <span class="lwr-mandate">· ${esc(a.mandate)}</span>` : ''}${conf}</span>
      ${a.perspective && a.perspective !== a.text ? `<p class="lwr-persp">${esc(a.perspective)}</p>` : ''}
      ${impacts ? `<ul class="lwr-impacts">${impacts}</ul>` : ''}
      ${bodyHTML}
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
    ${benchStatBar(entry, c)}
    ${forecastStrip(entry, c)}
    ${r.summary ? `<details class="lwr-acc" open style="margin:0 0 6px;"><summary class="lwr-angle-name" style="cursor:pointer;list-style:none;user-select:none;">Executive summary</summary><div style="margin-top:8px;">${paragraphs(r.summary)}</div></details>` : ''}
    ${keyFindingsHTML(r.keyFindings)}
    ${r.factSheet ? `<details class="lwr-facts"><summary class="lwr-angle-name">Shared fact base (inputs given to every department)</summary><pre>${esc(r.factSheet)}</pre></details>` : ''}
    ${(r.angles && r.angles.length) ? detailsBlock('Department-by-department analysis', `<div class="lwr-angles">${r.angles.map(richAngleHTML).join('')}</div>`) : ''}
    ${r.crossCutting ? detailsBlock('Cross-cutting assessment', `<div class="lwr-cross"><p>${esc(r.crossCutting)}</p></div>`) : ''}
    ${(r.risks && r.risks.length) ? `<p class="lwr-risk" style="margin-top:1rem">Risks to this forecast: ${r.risks.map(esc).join('; ')}</p>` : ''}
    ${r.rationale && r.rationale !== r.summary ? detailsBlock('Why this number', `<div class="lwr-exec"><p>${esc(r.rationale)}</p></div>`) : ''}`;
}

// Simulation-process replay — how LokaWorld reached the answer: each
// department analyses in parallel from its mandate, then the chief analyst
// synthesizes. Rebuilt from the captured per-department structure.
export function processReplayHTML({ comp, entry, c }) {
  const r = entry.report || {};
  // Deep OASIS entries: angles are REPORT SECTIONS, not departments — replay
  // the pipeline stages instead of mislabeling sections as analysts.
  if (/^Deep OASIS/i.test(r.method || '')) {
    const mm = (r.method || '').match(/\((\d+) agents x (\d+) rounds\)/);
    const agents = mm ? mm[1] : '150';
    const rounds = mm ? mm[2] : '10';
    const secNames = (r.angles || []).map(a => esc(String(a.name).split(':')[0])).join(' · ');
    // Per-step counts (P1-5). The arena carries these out of the run's
    // status/meta when present (stakeholder / entity-type totals); until a
    // run captures them they're absent and the steps read as before.
    const meta = r.meta || {};
    const nStake = r.stakeholderCount ?? meta.stakeholder_count ?? meta.stakeholders ?? null;
    const nEnt = r.entityTypeCount ?? meta.entity_type_count ?? meta.entity_types ?? null;
    const stakeTitle = nStake != null ? `Stakeholder map · ${Number(nStake).toLocaleString()} named` : 'Stakeholder map';
    const entTitle = nEnt != null ? `Topic-specific entity types · ${Number(nEnt).toLocaleString()}` : 'Topic-specific entity types';
    const steps = [
      { k: 'CLASSIFY', title: 'Topic framed', dot: '#60A5FA',
        body: `<p>${esc(c.tag || '')} — angle classified, expansion axes generated for this topic.</p>` },
      { k: 'EXPAND', title: stakeTitle, dot: '#60A5FA',
        body: '<p>Hundreds of named stakeholders enumerated along topic-tailored axes (government, industry, finance, media, demographics).</p>' },
      { k: 'ONTOLOGY', title: entTitle, dot: '#60A5FA',
        body: '<p>Entity types derived from the stakeholder corpus to structure the knowledge graph.</p>' },
      { k: 'AGENTS', title: `${agents} agents staffed`, dot: '#34d399',
        body: '<p>Group entities amplified into individual personas — each locked to its parent organization\'s mandate.</p>' },
      { k: 'SIMULATE', title: `${rounds} rounds of social dynamics`, dot: '#34d399',
        body: '<p>Each round samples active agents to post, comment and interact; positions evolve through the exchanges.</p>' },
      { k: 'REPORT', title: 'Consulting report synthesized', dot: '#e9c46a',
        body: `<p>${secNames}</p>` },
    ];
    return `
    <p class="lwr-proc-intro">Pipeline replay of the deep simulation that produced this report.</p>
    <div class="lwr-proc">
      ${steps.map((s2, i) => `
        <div class="lwr-proc-step" style="--i:${i}">
          <span class="lwr-proc-k">${s2.k}${s2.dot ? ` <i style="background:${s2.dot}"></i>` : ''}</span>
          <div class="lwr-proc-b">
            <span class="lwr-proc-t">${s2.title}</span>
            ${s2.body}
          </div>
        </div>`).join('')}
    </div>`;
  }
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
