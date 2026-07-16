// Shared professional-report view. ONE report format used in two places:
//   1. the Benchmark page — each competitor's report for a historical case
//   2. the arena pipeline — LokaWorld's live panel report per benchmark case
// A report = verdict (benchmark only) + method + executive summary +
// angle-by-angle analysis + a forecast strip. Text-forward, not charts.

import './report.css';
import { hasChartData, CHART_TITLES } from '../components/inline-charts.js';

const esc = (s) => String(s == null ? '' : s)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

// Plain-language labels for scorecard dimension types (no jargon like
// "distributional" / "second_order" leaking to the reader).
export const DIM_LABEL = {
  direct: '直接影响',
  second_order: '衍生影响',
  distributional: '分布影响',
  structural: '结构',
  timing: '时点',
  risk: '风险',
};
export const dimLabel = (d) => DIM_LABEL[d] || String(d || '').replace(/_/g, ' ');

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
  // Plain-language verdict: say how close the forecast came to what actually
  // happened, no jargon ("off band" / "within 80% CI" meant nothing to readers).
  let label;
  if (c.type === 'match') {
    label = hit ? 'Right call' : 'Wrong call';
  } else {
    const e = (entry.errPct !== null && entry.errPct !== undefined) ? entry.errPct : null;
    label = e === null
      ? (hit ? 'On target' : 'Missed')
      : e === 0 ? 'Spot on'
      : (hit ? `Within ${e}% of reality` : `Off by ${e}%`);
  }
  const extra = (c.type === 'range' && entry.within)
    ? ' · its predicted range covered the real number' : '';
  return `<span class="lwr-verdict ${hit ? 'is-hit' : 'is-miss'}" title="How close this forecast came to what actually happened.">
    <i>${hit ? '✓' : '✕'}</i>${label}${extra}</span>`;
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
  // "confidence 0.72 · calibrated 0.83" read as noise to non-experts. Show a
  // plain "72% sure"; the historical-accuracy detail moves into the tooltip.
  const conf = entry.confidence != null
    ? `<span class="lwr-conf"${entry.calConf != null
        ? ` title="How sure it was. When this competitor has said it was this sure before, it turned out right ${Math.round(entry.calConf * 100)}% of the time."`
        : ' title="How sure the competitor said it was."'}>${Math.round(entry.confidence * 100)}% sure</span>`
    : '';
  return `<div class="lwr-forecast"><span class="lwr-forecast-k">Its forecast</span>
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
    stats.push({ k: 'It picked', v: esc(opt || entry.choice || '—') });
    stats.push({ k: 'Really happened', v: esc(c.actual.headline || c.actual.value || '—') });
    stats.push({ k: 'Result', v: entry.correct ? 'Right call' : 'Wrong call',
                 tone: entry.correct ? 'ok' : 'bad' });
  } else {
    stats.push({ k: 'It predicted', v: fmtVal(entry.pred, c.unit) });
    if (c.actual.value != null) stats.push({ k: 'Really happened', v: fmtVal(c.actual.value, c.unit) });
    if (entry.errPct != null && entry.errPct !== '') {
      stats.push({ k: 'Off by', v: `${entry.errPct}%`, tone: entry.correct ? 'ok' : 'bad' });
    }
  }
  if (entry.confidence != null) {
    stats.push({ k: 'How sure it was', v: `${Math.round(entry.confidence * 100)}%` });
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

// Simulation data charts (benchmark modal): render the analytics the arena
// captured from the run (sim.analytics) — sentiment evolution, core-department
// positions, industry impact, discussion mix. Emits empty `.inline-chart`
// hosts; the benchmark screen hydrates them with real ECharts after mount
// (same pattern as the main report). Empty when there's no captured analytics
// (single-shot models, or pre-capture runs) → the block is skipped.
function chartsHTML(analytics) {
  if (!analytics) return '';
  const ids = ['deptsentiment', 'sentiment', 'industry', 'actionmix', 'flow'];
  const have = ids.filter(id => hasChartData(id, analytics));
  if (!have.length) return '';
  return `<div class="lwr-charts">
    <span class="lwr-angle-name">模拟数据图表 · 全体行动聚合</span>
    <div class="lwr-charts-grid">
      ${have.map(id => `
        <figure class="lwr-chart-card">
          <figcaption class="lwr-chart-cap">${esc(CHART_TITLES[id] || id)}</figcaption>
          <div class="inline-chart" data-chart="${id}"></div>
        </figure>`).join('')}
    </div>
  </div>`;
}

// BLUF (bottom-line-up-front): a prominent callout leading the report with the
// actual call + a one-sentence takeaway, so a reader gets the answer before any
// prose. Consulting reports open this way; walls of text do not.
function blufHTML(comp, entry, c, r) {
  if (!entry) return '';
  let call;
  if (c.type === 'match') {
    const opt = entry.choice
      ? (c.options || []).find(o => String(o).toLowerCase().includes(String(entry.choice).toLowerCase()))
      : null;
    call = esc(opt || entry.choice || '');
  } else {
    call = entry.pred != null ? `${fmtVal(entry.pred, c.unit)} <span style="font-size:0.7em;color:#78716C;font-weight:500;">${fmtCI(entry.ci, c.unit)}</span>` : '';
  }
  let takeaway = (r.headline && String(r.headline).length <= 220) ? String(r.headline) : '';
  if (!takeaway && r.summary) takeaway = String(r.summary).split(/(?<=[.。!?])\s/)[0].slice(0, 220);
  if (!call && !takeaway) return '';
  return `<div class="lwr-bluf" style="margin:14px 0 4px;padding:14px 16px;border:1px solid rgba(251,124,77,0.28);border-left:4px solid #fb7c4d;border-radius:0 10px 10px 0;background:rgba(251,124,77,0.05);">
    <span style="display:block;font-family:'JetBrains Mono',monospace;font-size:0.6rem;letter-spacing:0.08em;text-transform:uppercase;color:#c2560f;margin-bottom:6px;">Bottom line</span>
    ${call ? `<div style="font-family:'Source Serif 4',Georgia,serif;font-size:1.5rem;font-weight:700;color:#1c1a17;line-height:1.2;">${call}</div>` : ''}
    ${takeaway ? `<p style="margin:8px 0 0;font-size:0.9rem;line-height:1.55;color:#44403C;">${esc(takeaway)}</p>` : ''}
  </div>`;
}

// "Forecast vs reality" range figure: plots the point estimate + 80% CI band
// against where the real outcome landed, on a shared number line. Range cases
// only (match cases have no numeric line). Uses data already on the entry.
function forecastVizHTML(entry, c) {
  if (!c || c.type !== 'range' || !entry || entry.pred == null) return '';
  const actual = c.actual && c.actual.value;
  if (actual == null) return '';
  const ci = Array.isArray(entry.ci) && entry.ci.length === 2
    ? [Math.min(...entry.ci), Math.max(...entry.ci)] : null;
  const vals = [entry.pred, actual].concat(ci || []);
  let lo = Math.min(...vals), hi = Math.max(...vals);
  const span = (hi - lo) || Math.abs(hi) || 1;
  lo -= span * 0.2; hi += span * 0.2;
  const pos = v => Math.max(0, Math.min(100, ((v - lo) / (hi - lo)) * 100));
  const band = ci ? `<div style="position:absolute;top:50%;transform:translateY(-50%);height:8px;left:${pos(ci[0])}%;width:${Math.max(0, pos(ci[1]) - pos(ci[0]))}%;background:rgba(35,131,226,0.18);border:1px solid rgba(35,131,226,0.35);border-radius:4px;"></div>` : '';
  const covered = ci && actual >= ci[0] && actual <= ci[1];
  return `<div class="lwr-fviz" style="margin:12px 0 6px;">
    <div style="font-family:'JetBrains Mono',monospace;font-size:0.6rem;letter-spacing:0.06em;text-transform:uppercase;color:#9B9A97;margin-bottom:10px;">预测 vs 实际</div>
    <div style="position:relative;height:26px;">
      <div style="position:absolute;top:50%;left:0;right:0;height:2px;background:rgba(0,0,0,0.08);transform:translateY(-50%);"></div>
      ${band}
      <div title="预测" style="position:absolute;top:50%;left:${pos(entry.pred)}%;width:11px;height:11px;border-radius:50%;background:#2383E2;transform:translate(-50%,-50%);border:2px solid #fff;box-shadow:0 0 0 1px rgba(35,131,226,0.4);"></div>
      <div title="实际" style="position:absolute;top:0;bottom:0;left:${pos(actual)}%;width:2px;background:#0F7B6C;transform:translateX(-50%);"></div>
    </div>
    <div style="display:flex;justify-content:space-between;gap:10px;font-size:0.72rem;color:#57534E;margin-top:8px;flex-wrap:wrap;">
      <span>预测 <b style="color:#2383E2;">${fmtVal(entry.pred, c.unit)}</b>${ci ? ` · 区间 [${fmtVal(ci[0], c.unit)} – ${fmtVal(ci[1], c.unit)}]` : ''}</span>
      <span>实际 <b style="color:#0F7B6C;">${fmtVal(actual, c.unit)}</b>${ci ? (covered ? ' · 区间覆盖 ✓' : ' · 区间未覆盖') : ''}</span>
    </div>
  </div>`;
}

// Outcome scorecard (benchmark modal): the case's full multi-dimensional
// outcome, with a ✓/○ per dimension showing which ones THIS competitor's report
// actually got right (from `covered`). Empty for non-benchmark reports (no dims).
function scorecardHTML(c, covered) {
  const dims = (c && c.dimensions) || [];
  if (!dims.length) return '';
  const cov = new Set(covered || []);
  const tot = dims.reduce((a, d) => a + (d.weight || 1), 0) || 1;
  const hitW = dims.reduce((a, d) => a + (cov.has(d.id) ? (d.weight || 1) : 0), 0);
  const pct = Math.round(hitW / tot * 100);
  const pctColor = pct >= 60 ? '#0F7B6C' : pct >= 35 ? '#c2a15a' : '#dc2626';
  return `<div class="lwr-scorecard" style="margin:14px 0 6px;border:1px solid rgba(0,0,0,0.10);border-radius:10px;padding:12px 14px;background:#faf9f7;">
    <div style="display:flex;justify-content:space-between;align-items:baseline;font-family:'JetBrains Mono',monospace;font-size:0.62rem;letter-spacing:0.06em;text-transform:uppercase;color:#7a5f28;margin-bottom:8px;">
      <span>结果计分卡 · ${dims.length} 个维度</span>
      <span style="color:${pctColor};font-weight:700;">覆盖 ${cov.size}/${dims.length} · ${pct}%</span>
    </div>
    ${dims.map(d => {
      const got = cov.has(d.id);
      const heavy = (d.weight || 1) > 1;
      return `<div style="display:grid;grid-template-columns:1.2rem 7rem 1fr auto;gap:8px;align-items:baseline;padding:5px 0;border-top:1px solid rgba(0,0,0,0.05);">
        <span style="color:${got ? '#0F7B6C' : '#c0bdb8'};font-weight:700;">${got ? '✓' : '○'}</span>
        <span style="font-family:'JetBrains Mono',monospace;font-size:0.58rem;text-transform:uppercase;letter-spacing:0.03em;color:${heavy ? '#b45309' : '#78716C'};font-weight:${heavy ? 600 : 400};">${esc(dimLabel(d.dim))}${heavy ? ' ×1.5' : ''}</span>
        <span style="font-size:0.82rem;color:${got ? '#37352F' : '#9b9995'};">${esc(d.q)}</span>
        <span style="font-size:0.82rem;font-weight:600;color:#0f172a;white-space:nowrap;">${esc(d.actual?.value ?? '')}${d.actual?.url ? ` <a href="${esc(d.actual.url)}" target="_blank" rel="noopener" title="${esc(d.actual.source || '')}" style="text-decoration:none;color:#2383E2;">↗</a>` : ''}</span>
      </div>`;
    }).join('')}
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
export function fullReportHTML({ comp, entry, c, win, covered }) {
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
    ${blufHTML(comp, entry, c, r)}
    ${r.method ? `<p class="lwr-method">${esc(r.method)}</p>` : ''}
    ${benchStatBar(entry, c)}
    ${forecastVizHTML(entry, c)}
    ${scorecardHTML(c, covered)}
    ${chartsHTML(r.sim && r.sim.analytics)}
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
    const nRounds = Math.max(1, parseInt(rounds, 10) || 10);
    const meta = r.meta || {};
    const nStake = r.stakeholderCount ?? meta.stakeholder_count ?? meta.stakeholders ?? null;
    const secList = (r.angles || []).map(a => esc(String(a.name).split(':')[0])).slice(0, 6);
    const sections = (r.angles || []).length || 6;
    // Mini-visuals so a 150-agent run reads as a build, not a 6-line list.
    const _chip = (t, on) => `<span class="lwr-vz-chip${on ? ' is-accent' : ''}">${t}</span>`;
    const axisViz = `<div class="lwr-vz-chips">${['政府机构', '关键行业', '金融机构', '媒体舆论', '人群分层', '学术/智库'].map(t => _chip(t)).join('')}</div>`;
    const dotViz = `<div class="lwr-vz-dots" title="${agents} 个 agent（橙色为决策核心）">${Array.from({ length: 32 }, (_, i) => `<i class="${i < 4 ? 'is-core' : ''}"></i>`).join('')}</div>`;
    const _pts = Array.from({ length: nRounds }, (_, i) => {
      const x = (i / Math.max(1, nRounds - 1)) * 100;
      const y = 27 - (0.2 + 0.7 * (i / Math.max(1, nRounds - 1))) * 24;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(' ');
    const sparkViz = `<svg class="lwr-vz-spark" viewBox="0 0 100 30" preserveAspectRatio="none" aria-hidden="true"><polyline points="${_pts}"/></svg>`;
    const secViz = secList.length ? `<div class="lwr-vz-chips">${secList.map(s => _chip(s)).join('')}</div>` : '';
    // Five product-facing stages, each with a headline metric + a mini-visual.
    const steps = [
      { k: '1', title: 'Frame the Core · 锁定关键决策方', dot: '#fb7c4d', metric: esc(c.tag || 'framed'),
        body: `<p>读题，锁定真正左右结果的那几个组织与群体。</p>` },
      { k: '2', title: 'Map the Ecosystem · 构建完整生态', dot: '#60A5FA',
        metric: nStake != null ? `${Number(nStake).toLocaleString()} 相关方` : '数百个相关方',
        body: `<p>把关键方周围会受影响、会发声的角色全拉齐，并分门别类。</p>${axisViz}` },
      { k: '3', title: `Populate the World · 注入 ${agents} 个角色`, dot: '#34d399', metric: `${agents} agents`,
        body: `<p>每个相关方成为有人设的虚拟人物；决策核心成员高亮。</p>${dotViz}` },
      { k: '4', title: `Run the Simulation · ${rounds} 轮社会推演`, dot: '#34d399', metric: `${rounds} 轮`,
        body: `<p>角色互相发声、回应、影响，立场在来回中演化——结论是群体涌现的，不是模型直接给的。</p>${sparkViz}` },
      { k: '5', title: 'Distill the Insights · 合成报告', dot: '#e9c46a', metric: `${sections} 段`,
        body: `<p>读完整场推演，汇总成上面的报告。</p>${secViz}` },
    ];
    return `
    <p class="lwr-proc-intro">How LokaWorld reached this answer — a ${agents}-agent, ${rounds}-round simulation, step by step.</p>
    <div class="lwr-proc lwr-proc--rich">
      ${steps.map((s2, i) => `
        <div class="lwr-proc-step" style="--i:${i}">
          <span class="lwr-proc-k">STEP ${s2.k}${s2.dot ? ` <i style="background:${s2.dot}"></i>` : ''}</span>
          <div class="lwr-proc-b">
            <div class="lwr-proc-head"><span class="lwr-proc-t">${s2.title}</span>${s2.metric ? `<span class="lwr-proc-metric">${s2.metric}</span>` : ''}</div>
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
