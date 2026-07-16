// Benchmark page — results first, reports on demand. LokaWorld (live
// multi-agent simulation) vs raw frontier models on real historical cases,
// scored against what actually happened.
//
// Three levels of depth, each a click away:
//   1. the page      — leaderboard + per-case RESULTS (who called it, how close)
//   2. the report    — click a competitor row → full professional report (modal)
//   3. the process   — inside the modal, "Simulation process" replays how the
//                      departments reached the answer (LokaWorld only).
//
// Styled to the MAIN app's light Notion system (warm white, Inter, brown-black
// text), unified on the deep-blue accent #2547f4 — the shared .lwr report cards
// flip light via the CSS variables they already read.
//
// createBenchmark({ onHome, onStart })

import { COMPETITORS, BENCHMARK, LEADERBOARD, SCORECARD_COVERAGE } from '../data/benchmark.js';
import { fullReportHTML, processReplayHTML, verdictChip, fmtVal, fmtCI, dimLabel } from './report-view.js';
import { renderInlineChart, hasChartData } from '../components/inline-charts.js';

const winnerId = (LEADERBOARD[0] || {}).id;

const esc = (s) => String(s == null ? '' : s)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

const isFailed = (entry) => {
  const r = entry.report || {};
  return (!r.angles || !r.angles.length) && /^\(failed/.test(r.summary || '');
};

// Colour per competitor for the chart/legend — LokaWorld the brand blue, the
// frontier models secondary hues (light-theme palette).
function compColor(m) {
  if (m.kind === 'agent') return '#2547f4';
  if (/claude/i.test(m.id)) return '#8b5cf6';
  if (/gpt/i.test(m.id)) return '#0d9488';
  return '#9B9A97';
}

// Line chart — each competitor's composite score across the cases, so LokaWorld's
// line visibly rides above the frontier models. Hand-built SVG (no dep). The
// agent's line carries a gradient area fill for emphasis.
function arenaChartSVG() {
  const W = 960, H = 224, padL = 14, padR = 14, padT = 24, padB = 26;
  const cases = BENCHMARK;
  const series = COMPETITORS.map((m) => ({ m, pts: cases.map((c) => (c.entries[m.id] ? c.entries[m.id].composite : null)) }));
  const vals = series.flatMap((s) => s.pts).filter((v) => v != null);
  if (!vals.length) return '';
  const lo = Math.max(0, Math.min(...vals) - 8);
  const hi = Math.min(100, Math.max(...vals) + 9);
  const plotW = W - padL - padR, plotH = H - padT - padB;
  const baseY = padT + plotH;
  const X = (i) => padL + (cases.length === 1 ? plotW / 2 : (i / (cases.length - 1)) * plotW);
  const Y = (v) => padT + (1 - (v - lo) / (hi - lo || 1)) * plotH;
  // Straight-line path through the points.
  const pathD = (pts) => 'M ' + pts.map((p) => `${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' L ');
  const ticks = [lo, (lo + hi) / 2, hi].map((v) => Math.round(v));
  const grid = ticks.map((v) => `
    <line x1="${padL}" y1="${Y(v).toFixed(1)}" x2="${W - padR}" y2="${Y(v).toFixed(1)}" stroke="rgba(0,0,0,0.05)" stroke-width="1"/>
    <text x="${padL}" y="${(Y(v) - 4).toFixed(1)}" fill="#c7c4bd" font-size="9" font-family="'JetBrains Mono',monospace">${v}</text>`).join('');
  const drawSeries = (s) => {
    const win = s.m.kind === 'agent';
    const col = compColor(s.m);
    const pts = s.pts.map((v, i) => (v == null ? null : { x: X(i), y: Y(v), v })).filter(Boolean);
    if (!pts.length) return '';
    const d = pathD(pts);
    const area = win ? `<path d="${d} L ${pts[pts.length - 1].x.toFixed(1)} ${baseY.toFixed(1)} L ${pts[0].x.toFixed(1)} ${baseY.toFixed(1)} Z" fill="url(#bmFill)"/>` : '';
    const line = `<path d="${d}" fill="none" stroke="${col}" stroke-width="${win ? 2.4 : 1.5}" stroke-linecap="round" stroke-linejoin="round"${win ? '' : ' opacity="0.6"'}/>`;
    const dots = pts.map((p) => `<circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="${win ? 3.6 : 2.4}" fill="${win ? '#fff' : col}" stroke="${col}" stroke-width="${win ? 2 : 1.3}"/>`).join('');
    // Value labels only on the hero (agent) line, so the chart stays clean.
    const labels = win ? pts.map((p) => `<text x="${p.x.toFixed(1)}" y="${(p.y - 9).toFixed(1)}" fill="${col}" font-size="10" font-weight="700" text-anchor="middle" font-family="'JetBrains Mono',monospace">${p.v}</text>`).join('') : '';
    return area + line + dots + labels;
  };
  // Draw models first, hero (agent) last so it sits on top.
  const body = [...series.filter((s) => s.m.kind !== 'agent'), ...series.filter((s) => s.m.kind === 'agent')].map(drawSeries).join('');
  const xlabels = cases.map((c, i) => {
    let lbl = String(c.entity).split(/[·(]/)[0].trim();
    if (lbl.length > 11) lbl = lbl.split(' ')[0];
    const first = i === 0, last = i === cases.length - 1;
    const anchor = first ? 'start' : last ? 'end' : 'middle';
    const xx = first ? padL : last ? W - padR : X(i);
    return `<text x="${xx.toFixed(1)}" y="${H - 9}" fill="#9B9A97" font-size="10" text-anchor="${anchor}" font-family="'JetBrains Mono',monospace">${esc(lbl)}</text>`;
  }).join('');
  return `<svg viewBox="0 0 ${W} ${H}" class="bm-arena-svg" preserveAspectRatio="xMidYMid meet">
    <defs><linearGradient id="bmFill" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#2547f4" stop-opacity="0.13"/>
      <stop offset="1" stop-color="#2547f4" stop-opacity="0"/>
    </linearGradient></defs>
    ${grid}${body}${xlabels}</svg>`;
}

// Prominent, centred score comparison — the headline "67 vs 58 vs 54" with
// LokaWorld's composite blown up and accented. The leaderboard below carries the
// per-dimension breakdown.
function scoreCompareHTML() {
  const items = LEADERBOARD.map((m, i) => {
    const win = m.kind === 'agent';
    return `
      <div class="bm-score${win ? ' bm-score--win' : ''}">
        <span class="bm-score-rank">#${i + 1}</span>
        <span class="bm-score-name">${esc(m.name)}${win ? '<em class="bm-badge">Agent</em>' : '<em class="bm-kind">model</em>'}</span>
        <div class="bm-score-n">${m.composite ?? '—'}<i>/100</i></div>
      </div>`;
  }).join('<span class="bm-score-vs">vs</span>');
  return `<div class="bm-scores">${items}</div>`;
}

// Light comparison chart — each competitor's composite score across the cases
// (a trajectory view, distinct from the leaderboard's aggregate numbers).
function chartBlockHTML() {
  const legend = COMPETITORS.map((m) =>
    `<span class="bm-ch-leg${m.kind === 'agent' ? ' is-win' : ''}"><i style="background:${compColor(m)}"></i>${esc(m.name)}</span>`).join('');
  return `
    <section class="bm-chart">
      <div class="bm-chart-hd">
        <div><span class="bm-mono">Head to head</span><h3 class="bm-chart-t">Composite score across cases</h3></div>
        <div class="bm-ch-legend">${legend}</div>
      </div>
      ${arenaChartSVG()}
    </section>`;
}

// Compact per-case card — the outcome + each competitor's call at a glance;
// clicking a competitor (or the card) opens the full report modal.
function caseCardHTML(c) {
  const comps = COMPETITORS.filter((x) => c.entries[x.id]);
  const rows = comps.map((x) => {
    const e = c.entries[x.id];
    const failed = isFailed(e);
    const pick = c.type === 'match' ? (e.choice || '—') : fmtVal(e.pred, c.unit);
    const ok = failed ? null : e.correct;
    const vcls = ok === null ? 'na' : ok ? 'hit' : 'miss';
    const vico = ok === null ? '–' : ok ? '✓' : '✗';
    return `
      <div class="bm-cc-row${x.kind === 'agent' ? ' is-agent' : ''}" data-open="report" data-comp="${x.id}" role="button" tabindex="0">
        <span class="bm-cc-name">${esc(x.name)}${x.kind === 'agent' ? '<span class="bm-badge">Agent</span>' : ''}</span>
        <span class="bm-cc-pick">${failed ? '—' : esc(pick)}</span>
        <span class="bm-cc-v bm-cc-v--${vcls}">${vico}</span>
      </div>`;
  }).join('');
  return `
    <article class="bm-cc" data-case="${c.id}" data-open="case" role="button" tabindex="0">
      <div class="bm-cc-top">
        <span class="bm-eyebrow">${esc(c.tag)}${c.anonymized ? ' <span class="bm-anon" title="Competitors received an anonymized prompt: identifying names scrubbed, numbers and constraints preserved.">🛡 anon</span>' : ''}</span>
        <span class="bm-when">as of ${esc(c.asOf)} · ${esc(c.horizon)}</span>
      </div>
      <h3 class="bm-cc-title">${esc(c.entity)}</h3>
      <p class="bm-cc-q">${esc(c.question)}</p>
      <div class="bm-cc-actual">
        <span class="bm-cc-lbl">What actually happened</span>
        <p>${esc(c.actual.headline)}</p>
      </div>
      <div class="bm-cc-cmp">${rows}</div>
      <div class="bm-cc-foot"><span class="bm-cc-go">Open case detail →</span></div>
    </article>`;
}

// Case-detail overview — the question, what actually happened, the outcome
// scorecard, and all three models' answers side by side (forecast, verdict,
// confidence, reasoning), each with a link into that model's full report.
function caseOverviewHTML(c) {
  const reality = `
    <div class="bm-reality">
      <span class="bm-reality-lbl">What actually happened</span>
      <p class="bm-reality-h">${esc(c.actual.headline)}</p>
      ${c.actual.detail ? `<p class="bm-reality-detail">${esc(c.actual.detail)}</p>` : ''}
      ${c.actual.source ? `<span class="bm-reality-src">${esc(c.actual.source)}</span>` : ''}
    </div>`;
  const scorecard = (c.dimensions && c.dimensions.length) ? `
    <div class="bm-scorecard">
      <span class="bm-reality-lbl">Outcome scorecard · ${c.dimensions.length} dimensions</span>
      ${c.dimensions.map((d) => `
        <div class="bm-sc-row">
          <span class="bm-sc-dim bm-sc-dim--${d.dim}">${esc(dimLabel(d.dim))}${d.weight > 1 ? ' ×1.5' : ''}</span>
          <span class="bm-sc-q">${esc(d.q)}</span>
          <span class="bm-sc-actual">${esc(d.actual.value)}</span>
          ${d.actual.url ? `<a class="bm-sc-src" href="${esc(d.actual.url)}" target="_blank" rel="noopener" title="${esc(d.actual.source || '')}">↗</a>` : '<span></span>'}
        </div>`).join('')}
    </div>` : '';
  const answers = COMPETITORS.filter((x) => c.entries[x.id]).map((x) => {
    const e = c.entries[x.id];
    const failed = isFailed(e);
    const pick = c.type === 'match' ? (e.choice || '—') : fmtVal(e.pred, c.unit);
    const ci = c.type === 'match' ? '' : fmtCI(e.ci, c.unit);
    const conf = e.confidence != null ? `${Math.round(e.confidence * 100)}% confidence` : '';
    const why = (e.report && e.report.summary && !/^\(failed/.test(e.report.summary)) ? e.report.summary : (e.thesis || '');
    const badge = x.kind === 'agent' ? '<span class="bm-badge">Agent</span>' : '<span class="bm-kind">model</span>';
    return `
      <div class="bm-ans${x.kind === 'agent' ? ' is-agent' : ''}">
        <div class="bm-ans-top">
          <span class="bm-ans-name">${esc(x.name)}${badge}</span>
          <span class="bm-ans-verd">${verdictChip(e, c)}</span>
        </div>
        <div class="bm-ans-fc"><b>${failed ? '—' : esc(pick)}</b>${ci ? `<span class="bm-ans-ci">${esc(ci)}</span>` : ''}${conf ? `<span class="bm-ans-conf">${conf}</span>` : ''}</div>
        ${why ? `<p class="bm-ans-why">${esc(why)}</p>` : (failed ? '<p class="bm-ans-why bm-ans-why--fail">Did not complete.</p>' : '')}
        ${failed ? '' : `<button class="bm-ans-more" data-tab="${x.id}">Read ${esc(x.name)}'s full report →</button>`}
      </div>`;
  }).join('');
  return `
    <div class="bm-ov">
      <p class="bm-ov-q">${esc(c.question)}</p>
      ${reality}
      ${scorecard}
      <div class="bm-ov-sec">How each model answered</div>
      <div class="bm-ov-answers">${answers}</div>
    </div>`;
}

function leaderboardHTML() {
  // Once a run has scored the four-dimension rubric (composite present), show
  // it — that's the philosophy-aligned view where single-shot models can't win
  // by recall (Fidelity is ~0 for them). Before that, fall back to the
  // memorization-adjusted view so the page still works pre-rerun.
  const hasRubric = LEADERBOARD.some(m => m.composite != null);
  if (hasRubric) {
    const cell = (v, suffix = '') => v == null ? '—' : v + suffix;
    const rows = LEADERBOARD.map((m, i) => `
      <div class="bm-lb-row${m.id === winnerId ? ' is-win' : ''}">
        <span class="bm-lb-rank">${String(i + 1).padStart(2, '0')}</span>
        <span class="bm-lb-name">${m.name}${m.kind === 'agent'
          ? '<span class="bm-badge">Agent</span>'
          : '<span class="bm-kind">model</span>'}</span>
        <span class="bm-lb-score" title="Weighted total = Simulation fidelity 40% + Prediction 30% + Reasoning 20% + Explainability 10%">
          <b>${cell(m.composite)}</b>
          <i class="bm-lb-bar"><em style="width:${Math.max(0, Math.min(100, m.composite || 0))}%"></em></i>
        </span>
        <span class="bm-lb-cell bm-lb-cov" title="Simulation fidelity: stakeholder coverage, role diversity, core↔ecosystem interaction, opinion evolution. Single-shot models don't simulate → near 0, the 40 points they structurally can't reach.">${cell(m.fidelity)}</span>
        <span class="bm-lb-cell" title="Prediction accuracy: numeric error + direction">${cell(m.prediction)}</span>
        <span class="bm-lb-cell" title="Reasoning quality: evidence / causal chain / consistency (judged)">${cell(m.reasoning)}</span>
        <span class="bm-lb-cell" title="Explainability: can the conclusion be traced to specific roles / interactions / events (judged)">${cell(m.explainability)}</span>
      </div>`).join('');
    return `
      <section class="bm-lb bm-lb--rubric">
        <div class="bm-lb-row bm-lb-row--head">
          <span class="bm-lb-rank">#</span>
          <span class="bm-lb-name">Competitor</span>
          <span class="bm-lb-score">Score</span>
          <span class="bm-lb-cell">Fidelity·40</span>
          <span class="bm-lb-cell">Prediction·30</span>
          <span class="bm-lb-cell">Reasoning·20</span>
          <span class="bm-lb-cell">Explain·10</span>
        </div>
        ${rows}
      </section>`;
  }
  const rows = LEADERBOARD.map((m, i) => `
    <div class="bm-lb-row${m.id === winnerId ? ' is-win' : ''}">
      <span class="bm-lb-rank">${String(i + 1).padStart(2, '0')}</span>
      <span class="bm-lb-name">${m.name}${m.kind === 'agent'
        ? '<span class="bm-badge">Agent</span>'
        : '<span class="bm-kind">model</span>'}</span>
      <span class="bm-lb-score" title="Memorization-adjusted score = accuracy discounted by the memorization gap. Being right only because you recognized the real event doesn't count.">${m.genScore == null ? '—' : m.genScore}</span>
      <span class="bm-lb-acc">${m.accuracy}<i>%</i><span class="bm-lb-frac">${m.correct}/${m.n}</span></span>
      <span class="bm-lb-cell">${m.medianErr === null ? '—' : m.medianErr + '%'}</span>
      <span class="bm-lb-cell">${m.ciPct === null ? '—' : m.ciPct + '%'}</span>
      <span class="bm-lb-cell" title="Avg memorization gap vs anonymized twins — near 0 = genuine reasoning, high = reciting training data">${m.memGap == null ? '—' : m.memGap}</span>
      <span class="bm-lb-cell bm-lb-cov" title="每个案例的结果计分卡里，该竞争者真正答对的维度占比(加权)。模型只答对头条数字，模拟能覆盖二阶与分布式效应。">${m.coverage == null ? '—' : m.coverage + '%'}</span>
    </div>`).join('');
  return `
    <section class="bm-lb">
      <div class="bm-lb-row bm-lb-row--head">
        <span class="bm-lb-rank">#</span>
        <span class="bm-lb-name">Competitor</span>
        <span class="bm-lb-score">Score</span>
        <span class="bm-lb-acc">Accuracy</span>
        <span class="bm-lb-cell">Median error</span>
        <span class="bm-lb-cell">Within 80% CI</span>
        <span class="bm-lb-cell">Mem. gap</span>
        <span class="bm-lb-cell">Coverage</span>
      </div>
      ${rows}
    </section>`;
}

function resultRowHTML(comp, entry, c) {
  if (isFailed(entry)) {
    const why = (entry.report.summary || '').replace(/^\(failed:\s*/, '').replace(/\)$/, '');
    return `
      <div class="bm-res-row is-failed">
        <span class="bm-res-name">${esc(comp.name)}<span class="bm-kind">model</span></span>
        <span class="bm-res-fc">—</span>
        <span class="bm-res-conf">—</span>
        <span class="lwr-verdict is-miss"><i>–</i>Did not complete</span>
        <span class="bm-res-why" title="${esc(why)}">endpoint error</span>
      </div>`;
  }
  let fc;
  if (c.type === 'match') {
    const opt = entry.choice
      ? (c.options || []).find(o => String(o).toLowerCase().includes(String(entry.choice).toLowerCase()))
      : null;
    fc = `<b>${esc(opt || entry.choice || '—')}</b><span class="bm-res-ci">options: ${(c.options || []).map(esc).join(' / ')}</span>`;
  } else {
    fc = `<b>${fmtVal(entry.pred, c.unit)}</b><span class="bm-res-ci">${fmtCI(entry.ci, c.unit)}</span>`;
  }
  const badge = comp.kind === 'agent'
    ? '<span class="bm-badge">Agent</span>'
    : '<span class="bm-kind">model</span>';
  const proc = comp.kind === 'agent' && (entry.report?.angles?.length || 0) > 0
    ? `<button class="bm-res-btn bm-res-btn--proc" data-open="process" data-comp="${comp.id}">⦿ Process</button>` : '';
  return `
    <div class="bm-res-row${comp.kind === 'agent' ? ' is-agent' : ''}" data-open="report" data-comp="${comp.id}" role="button" tabindex="0">
      <span class="bm-res-name">${esc(comp.name)}${badge}</span>
      <span class="bm-res-fc">${fc}</span>
      <span class="bm-res-conf" title="${entry.calConf != null ? `它自报的把握 ${Math.round(entry.confidence * 100)}%；这一把握档位历史上真正命中 ${Math.round(entry.calConf * 100)}%` : '它自报的把握'}">${entry.confidence != null ? Math.round(entry.confidence * 100) + '%' : '—'}</span>
      <span class="bm-verd">${verdictChip(entry, c)}${entry.gapLevel ? `<i class="bm-gap bm-gap--${entry.gapLevel}" title="Memorization check: same question with names scrubbed. gap ${entry.memGap} — low = genuine reasoning, high = likely recall of the real event.">mem·${entry.gapLevel}</i>` : ''}${(c.type === 'range' && entry.errPct === 0) ? `<i class="bm-gap bm-gap--high" title="This forecast matches the RECORDED outcome exactly (0% error). On a world-famous historical event this pattern is consistent with training-data recall rather than forward reasoning — even under an anonymized prompt, famous events remain identifiable from their constraints. Flag applies to every competitor equally.">⚠ exact-recall pattern</i>` : ''}${(() => { const cov = (SCORECARD_COVERAGE[c.id] || {})[comp.id]; return (cov && c.dimensions && c.dimensions.length) ? `<i class="bm-cov bm-cov--${comp.kind === 'agent' ? 'hi' : 'lo'}" title="在这道题的结果计分卡上，只答对了 ${cov.coveredDims.length}/${c.dimensions.length} 个维度（加权 ${cov.coverage}%）。">覆盖 ${cov.coveredDims.length}/${c.dimensions.length}</i>` : ''; })()}</span>
      <span class="bm-res-acts">
        ${proc}
        <button class="bm-res-btn" data-open="report" data-comp="${comp.id}">Report →</button>
      </span>
    </div>`;
}

function caseHTML(c) {
  const rows = COMPETITORS.filter(x => c.entries[x.id])
    .map(x => resultRowHTML(x, c.entries[x.id], c)).join('');
  return `
    <article class="bm-case" data-case="${c.id}">
      <div class="bm-case-top">
        <span class="bm-eyebrow">${c.tag}${c.anonymized ? ' <span class="bm-anon" title="Competitors received an anonymized prompt: identifying names scrubbed, every number and constraint preserved — so a memorized outcome cannot simply be recited.">🛡 anonymized prompt</span>' : ''}</span>
        <span class="bm-when">as of ${c.asOf} · horizon ${c.horizon}</span>
      </div>
      <h3 class="bm-case-title">${c.entity}</h3>
      <p class="bm-case-q">${esc(c.question)}</p>

      <div class="bm-reality">
        <span class="bm-reality-lbl">What actually happened</span>
        <p class="bm-reality-h">${esc(c.actual.headline)}</p>
        <p class="bm-reality-detail">${esc(c.actual.detail)}</p>
        <span class="bm-reality-src">${esc(c.actual.source)}</span>
      </div>
      ${(c.dimensions && c.dimensions.length) ? `
      <div class="bm-scorecard">
        <span class="bm-reality-lbl">完整结果计分卡 · ${c.dimensions.length} 个维度（不止一个数字）</span>
        ${c.dimensions.map(d => `
          <div class="bm-sc-row">
            <span class="bm-sc-dim bm-sc-dim--${d.dim}" title="${d.weight > 1 ? '衍生/分布影响 · 记分权重 ×1.5（这是单看头条数字答不出、要靠系统推演的部分）' : '直接影响'}">${esc(dimLabel(d.dim))}${d.weight > 1 ? ' ×1.5' : ''}</span>
            <span class="bm-sc-q">${esc(d.q)}</span>
            <span class="bm-sc-actual">${esc(d.actual.value)}<i class="bm-sc-conf bm-sc-conf--${d.actual.confidence}" title="来源置信度：${d.actual.confidence}"></i></span>
            <a class="bm-sc-src" href="${esc(d.actual.url)}" target="_blank" rel="noopener" title="${esc(d.actual.source)}${d.actual.note ? ' — ' + esc(d.actual.note) : ''}">↗</a>
          </div>`).join('')}
      </div>` : ''}

      <div class="bm-res">
        <div class="bm-res-row bm-res-row--head">
          <span>Competitor</span><span>Forecast${c.type === 'match' ? ' · pick one' : c.unit === 'k' ? ' · thousands' : c.unit ? ` · ${c.unit} change` : ''}</span><span>把握</span><span>Verdict</span><span></span>
        </div>
        ${rows}
      </div>
    </article>`;
}

export function createBenchmark({ onHome, onStart } = {}) {
  const el = document.createElement('div');
  el.className = 'screen bm-screen';
  el.id = 'screen-benchmark';
  el.innerHTML = `
    <style>
      .bm-screen {
        background: var(--bg-primary, #FFFFFF); color: var(--text-primary, #37352F);
        min-height: 100vh; font-family: 'Inter', 'Inter Tight', system-ui, sans-serif;
      }
      .bm-mono { font-family: 'JetBrains Mono', monospace; font-size: 0.68rem; letter-spacing: 0.07em; text-transform: uppercase; color: #787774; }
      .bm-page { padding: 80px 0 96px; }
      .bm-narrow { max-width: 1340px; margin: 0 auto; padding: 0 clamp(20px, 3vw, 48px); }

      /* top bar — matches the main app's light flow nav */
      .bm-nav {
        position: sticky; top: 0; z-index: 50; display: flex; align-items: center;
        justify-content: space-between; padding: 14px clamp(20px, 3vw, 48px);
        background: rgba(255,255,255,0.92); backdrop-filter: blur(8px);
        border-bottom: 1px solid rgba(0,0,0,0.06);
      }
      .bm-logo { font-weight: 700; font-size: 15px; color: #37352F; background: none; border: none; cursor: pointer; font-family: inherit; }
      .bm-nav-right { display: flex; gap: 10px; align-items: center; }
      .bm-link { background: none; border: none; color: #787774; font-size: 13px; cursor: pointer; font-family: inherit; }
      .bm-link:hover { color: #37352F; }
      .bm-cta {
        background: linear-gradient(135deg, #2547f4, #1e3fd0); color: #fff; border: none;
        padding: 8px 16px; border-radius: 999px; font-size: 13px; font-weight: 600;
        cursor: pointer; font-family: inherit;
      }
      .bm-cta:hover { filter: brightness(1.05); }

      /* hero */
      .bm-hero { max-width: 860px; margin: 24px auto 0; text-align: center; }
      .bm-hero .bm-mono { display: block; margin-bottom: 14px; }
      .bm-title { font-family: 'Source Serif 4', Georgia, serif; font-size: clamp(2.6rem, 6vw, 4.2rem); line-height: 1.08; margin: 0 0 16px; color: #37352F; letter-spacing: -0.01em; }
      .bm-title em { font-style: italic; color: #2547f4; }
      .bm-sub { color: #787774; font-size: 0.95rem; line-height: 1.7; max-width: 640px; margin: 0 auto; }

      /* prominent centred score comparison */
      .bm-scores { display: flex; align-items: center; justify-content: center; gap: clamp(1.2rem, 4vw, 3.4rem); flex-wrap: wrap; margin: 40px auto 8px; }
      .bm-score { display: flex; flex-direction: column; align-items: center; gap: 8px; }
      .bm-score-flag { font-family: 'JetBrains Mono', monospace; font-size: 0.58rem; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; color: #fff; background: #2547f4; padding: 3px 11px; border-radius: 999px; }
      .bm-score-rank { font-family: 'JetBrains Mono', monospace; font-size: 0.72rem; color: #c7c4bd; }
      .bm-score-name { display: flex; align-items: center; gap: 0.45rem; font-size: 0.92rem; font-weight: 600; color: #787774; }
      .bm-score--win .bm-score-name { color: #37352F; }
      .bm-score-name em { font-style: normal; }
      .bm-score-n { font-family: 'Source Serif 4', Georgia, serif; font-weight: 700; font-size: clamp(2.6rem, 5vw, 3.8rem); line-height: 0.92; letter-spacing: -0.02em; color: #9B9A97; font-feature-settings: 'tnum' 1; }
      .bm-score--win .bm-score-n { color: #2547f4; font-size: clamp(3.6rem, 7vw, 5.4rem); }
      .bm-score-n i { font-style: normal; font-size: 0.26em; font-weight: 500; color: #c7c4bd; margin-left: 2px; }
      .bm-score-vs { font-family: 'JetBrains Mono', monospace; font-size: 0.8rem; letter-spacing: 0.12em; text-transform: uppercase; color: #c7c4bd; align-self: center; }
      .bm-note {
        margin-top: 18px; padding: 10px 14px; border-left: 3px solid #E9B44C;
        background: #FDF6E3; color: #8a6d1a; font-size: 0.78rem; line-height: 1.55;
        border-radius: 0 6px 6px 0; max-width: 680px;
      }

      /* leaderboard */
      .bm-lb { margin: 56px 0 0; border-top: 1px solid rgba(0,0,0,0.08); }
      .bm-lb-row {
        display: grid; grid-template-columns: 3rem 1fr 5rem 6rem 6rem 6rem 6rem 6rem; align-items: baseline;
        gap: 1rem; padding: 18px 8px; border-bottom: 1px solid rgba(0,0,0,0.06);
      }
      .bm-lb--rubric .bm-lb-row {
        grid-template-columns: 3rem 1fr 8rem 6rem 6rem 6rem 6rem; align-items: center;
      }
      .bm-lb-row--head { padding: 12px 8px; align-items: baseline; }
      .bm-lb-row--head span { font-family: 'JetBrains Mono', monospace; font-size: 0.64rem; text-transform: uppercase; letter-spacing: 0.08em; color: #9B9A97; }
      .bm-lb-row.is-win { background: linear-gradient(90deg, rgba(37, 71, 244,0.10), rgba(37, 71, 244,0.02) 65%); border-radius: 10px; box-shadow: inset 3px 0 0 #2547f4; }
      .bm-lb-rank { font-family: 'JetBrains Mono', monospace; font-size: 0.82rem; color: #9B9A97; }
      .bm-lb-row.is-win .bm-lb-rank { color: #2547f4; font-weight: 700; }
      .bm-lb-name { font-size: 1.02rem; font-weight: 600; display: flex; align-items: center; gap: 0.6rem; }
      .bm-badge { font-family: 'JetBrains Mono', monospace; font-size: 0.56rem; font-weight: 700; letter-spacing: 0.1em; text-transform: uppercase; color: #fff; background: #2547f4; padding: 2px 6px; border-radius: 3px; }
      .bm-kind { font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; text-transform: uppercase; letter-spacing: 0.06em; color: #9B9A97; }
      /* Score = the headline metric, with a composite bar beneath. */
      .bm-lb-score { font-size: clamp(1.4rem, 2.6vw, 1.9rem); font-weight: 700; letter-spacing: -0.02em; color: #37352F; font-feature-settings: 'tnum' 1; }
      .bm-lb--rubric .bm-lb-score { display: flex; flex-direction: column; align-items: flex-start; gap: 6px; }
      .bm-lb--rubric .bm-lb-score b { font-size: clamp(1.7rem, 3vw, 2.4rem); font-weight: 700; line-height: 1; }
      .bm-lb-bar { width: 100%; max-width: 92px; height: 5px; border-radius: 99px; background: rgba(0,0,0,0.08); overflow: hidden; }
      .bm-lb-bar em { display: block; height: 100%; border-radius: 99px; background: #c7c4bd; }
      .bm-lb-row.is-win .bm-lb-bar em { background: linear-gradient(90deg, #2547f4, #6bb0f5); }
      .bm-lb-row.is-win .bm-lb-score b { color: #2547f4; }
      /* Accuracy demoted to a secondary read now that Score leads. */
      .bm-lb-acc { font-size: 1.05rem; font-weight: 600; letter-spacing: -0.01em; display: flex; align-items: baseline; gap: 0.4rem; font-feature-settings: 'tnum' 1; color: #57534E; }
      .bm-lb-row.is-win .bm-lb-acc { color: #37352F; }
      .bm-lb-acc i { font-style: normal; font-size: 0.85rem; font-weight: 500; color: #9B9A97; }
      .bm-lb-frac { font-family: 'JetBrains Mono', monospace; font-size: 0.7rem; color: #9B9A97; }
      .bm-lb-cell { font-size: 0.9rem; color: #57534E; font-feature-settings: 'tnum' 1; }

      /* light comparison chart card */
      .bm-chart { margin: 40px 0 0; border: 1px solid rgba(0,0,0,0.08); border-radius: 16px; padding: 22px 24px 12px; background: #fff; box-shadow: 0 4px 20px rgba(15,23,42,0.04); }
      .bm-chart-hd { display: flex; align-items: flex-end; justify-content: space-between; gap: 1rem; flex-wrap: wrap; margin-bottom: 4px; }
      .bm-chart-hd .bm-mono { display: block; }
      .bm-chart-t { font-family: 'Source Serif 4', Georgia, serif; font-size: 1.3rem; margin: 4px 0 0; color: #37352F; }
      .bm-ch-legend { display: flex; gap: 16px; flex-wrap: wrap; }
      .bm-ch-leg { display: inline-flex; align-items: center; gap: 7px; font-size: 0.78rem; color: #57534E; }
      .bm-ch-leg.is-win { color: #1e3fd0; font-weight: 600; }
      .bm-ch-leg i { width: 11px; height: 11px; border-radius: 3px; display: inline-block; }
      .bm-arena-svg { width: 100%; height: auto; display: block; margin-top: 6px; }
      .bm-note--wide { max-width: none; margin-top: 26px; }

      /* case cards — one per case, key result + click-through to the report */
      .bm-cases-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(430px, 1fr)); gap: 18px; margin-top: 22px; }
      .bm-cc { border: 1px solid rgba(0,0,0,0.09); border-radius: 16px; padding: 22px 22px 10px; background: #fff; display: flex; flex-direction: column; transition: box-shadow 0.15s, transform 0.15s, border-color 0.15s; }
      .bm-cc:hover { border-color: rgba(0,0,0,0.18); box-shadow: 0 12px 34px rgba(15,23,42,0.08); transform: translateY(-2px); }
      .bm-cc-top { display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; flex-wrap: wrap; }
      .bm-cc-title { font-family: 'Source Serif 4', Georgia, serif; font-size: 1.28rem; margin: 9px 0 0; }
      .bm-cc-q { color: #57534E; font-size: 0.84rem; line-height: 1.55; font-style: italic; margin: 9px 0 0; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
      .bm-cc-actual { margin: 15px 0 4px; padding: 12px 15px; border-left: 3px solid #2547f4; background: #F3F9FE; border-radius: 0 8px 8px 0; }
      .bm-cc-lbl { display: block; font-family: 'JetBrains Mono', monospace; font-size: 0.58rem; text-transform: uppercase; letter-spacing: 0.07em; color: #2547f4; margin-bottom: 4px; }
      .bm-cc-actual p { font-family: 'Source Serif 4', Georgia, serif; font-size: 1.04rem; margin: 0; color: #37352F; }
      .bm-cc-cmp { margin-top: 16px; border-top: 1px solid rgba(0,0,0,0.06); }
      .bm-cc-row { display: grid; grid-template-columns: 1fr auto 1.4rem; gap: 10px; align-items: center; padding: 10px 4px; border-bottom: 1px solid rgba(0,0,0,0.05); cursor: pointer; transition: background 0.12s; }
      .bm-cc-row:last-child { border-bottom: none; }
      .bm-cc-row:hover { background: #FAF9F7; }
      .bm-cc-row.is-agent { box-shadow: inset 3px 0 0 #2547f4; background: linear-gradient(90deg, rgba(37, 71, 244,0.05), transparent 60%); padding-left: 9px; }
      .bm-cc-name { font-size: 0.86rem; font-weight: 600; display: flex; align-items: center; gap: 0.45rem; }
      .bm-cc-pick { font-family: 'JetBrains Mono', monospace; font-size: 0.78rem; color: #1e3fd0; font-weight: 600; text-align: right; white-space: nowrap; }
      .bm-cc-v { font-size: 0.92rem; text-align: center; font-weight: 700; }
      .bm-cc-v--hit { color: #0F7B6C; }
      .bm-cc-v--miss { color: #DC2626; }
      .bm-cc-v--na { color: #c7c4bd; }
      .bm-cc-foot { padding: 12px 2px 6px; }
      .bm-cc-go { font-family: 'JetBrains Mono', monospace; font-size: 0.62rem; letter-spacing: 0.05em; text-transform: uppercase; color: #9B9A97; }
      .bm-cc:hover .bm-cc-go { color: #2547f4; }

      /* cases */
      .bm-sec { margin: 72px 0 0; }
      .bm-sec h2 { font-family: 'Source Serif 4', Georgia, serif; font-size: clamp(1.5rem, 3vw, 2.1rem); margin: 8px 0 0; }
      .bm-sec p { color: #787774; font-size: 0.9rem; margin: 8px 0 0; max-width: 560px; }

      .bm-case { padding: 48px 0; border-bottom: 1px solid rgba(0,0,0,0.07); }
      .bm-case-top { display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; flex-wrap: wrap; }
      .bm-eyebrow { font-family: 'JetBrains Mono', monospace; font-size: 0.64rem; text-transform: uppercase; letter-spacing: 0.08em; color: #2547f4; }
      .bm-when { font-family: 'JetBrains Mono', monospace; font-size: 0.64rem; text-transform: uppercase; letter-spacing: 0.05em; color: #9B9A97; }
      .bm-anon {
        font-family: 'JetBrains Mono', monospace; font-size: 0.58rem; letter-spacing: 0.05em;
        text-transform: uppercase; color: #0F7B6C; background: rgba(15,123,108,0.10);
        padding: 2px 7px; border-radius: 4px; margin-left: 8px; cursor: help;
      }
      .bm-case-title { font-family: 'Source Serif 4', Georgia, serif; font-size: clamp(1.4rem, 2.8vw, 2rem); margin: 8px 0 0; }
      .bm-case-q { color: #57534E; font-size: 0.98rem; line-height: 1.65; font-style: italic; max-width: 740px; margin: 10px 0 0; }

      .bm-reality { margin: 24px 0; padding: 14px 18px; border-left: 3px solid #2547f4; background: #F3F9FE; border-radius: 0 8px 8px 0; }
      .bm-reality-lbl { display: block; font-family: 'JetBrains Mono', monospace; font-size: 0.62rem; text-transform: uppercase; letter-spacing: 0.08em; color: #2547f4; margin-bottom: 6px; }
      .bm-reality-h { font-family: 'Source Serif 4', Georgia, serif; font-size: 1.25rem; margin: 0; }
      .bm-reality-detail { color: #57534E; font-size: 0.88rem; line-height: 1.6; margin: 6px 0 4px; max-width: 700px; }
      .bm-reality-src { font-family: 'JetBrains Mono', monospace; font-size: 0.62rem; text-transform: uppercase; letter-spacing: 0.05em; color: #9B9A97; }

      /* multi-dimensional outcome scorecard */
      .bm-scorecard { margin: 14px 0 4px; padding: 12px 16px; border: 1px solid rgba(0,0,0,0.08); border-radius: 10px; background: #fff; }
      .bm-scorecard .bm-reality-lbl { color: #7a5f28; }
      .bm-sc-row { display: grid; grid-template-columns: 8.5rem 1fr auto 1.4rem; align-items: baseline; gap: 10px; padding: 6px 0; border-top: 1px solid rgba(0,0,0,0.05); }
      .bm-sc-row:first-of-type { border-top: none; }
      .bm-sc-dim { font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; text-transform: uppercase; letter-spacing: 0.04em; color: #57534E; background: #f4f1ea; border-radius: 4px; padding: 2px 6px; white-space: nowrap; align-self: center; }
      .bm-sc-dim--second_order, .bm-sc-dim--distributional { color: #b45309; background: rgba(180,83,9,0.10); font-weight: 600; }
      .bm-sc-q { font-size: 0.86rem; color: #37352F; line-height: 1.5; }
      .bm-sc-actual { font-family: 'Source Serif 4', Georgia, serif; font-size: 0.95rem; font-weight: 600; color: #0f172a; white-space: nowrap; }
      .bm-sc-conf { display: inline-block; width: 7px; height: 7px; border-radius: 50%; margin-left: 6px; vertical-align: middle; }
      .bm-sc-conf--high { background: #16a34a; }
      .bm-sc-conf--medium { background: #d4b872; }
      .bm-sc-conf--low { background: #cbd5e1; }
      .bm-sc-src { text-decoration: none; color: #2547f4; font-size: 0.9rem; }
      .bm-sc-src:hover { color: #1e3fd0; }

      /* per-competitor scorecard coverage chip */
      .bm-cov { font-style: normal; font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; padding: 1px 6px; border-radius: 99px; margin-left: 6px; white-space: nowrap; }
      .bm-cov--hi { color: #0F7B6C; background: rgba(15,123,108,0.12); font-weight: 600; }
      .bm-cov--lo { color: #b45309; background: rgba(180,83,9,0.10); }
      .bm-lb-cov { color: #0F7B6C; font-weight: 600; }

      /* results table (level 1) */
      .bm-res { margin-top: 18px; border: 1px solid rgba(0,0,0,0.08); border-radius: 10px; overflow: hidden; background: #fff; }
      .bm-res-row {
        display: grid; grid-template-columns: minmax(10rem, 1.2fr) minmax(9rem, 1fr) 4.5rem minmax(9rem, 1fr) auto;
        gap: 1rem; align-items: center; padding: 13px 16px;
        border-bottom: 1px solid rgba(0,0,0,0.06);
      }
      .bm-res-row:last-child { border-bottom: none; }
      .bm-res-row[data-open] { cursor: pointer; transition: background 0.15s ease-out; }
      .bm-res-row[data-open]:hover { background: #FAF9F7; }
      .bm-res-row.is-agent { background: linear-gradient(90deg, rgba(37, 71, 244,0.05), transparent 55%); box-shadow: inset 3px 0 0 #2547f4; }
      .bm-res-row.is-agent:hover { background: linear-gradient(90deg, rgba(37, 71, 244,0.09), transparent 55%); }
      .bm-res-row.is-failed { opacity: 0.45; }
      .bm-res-row--head { padding: 9px 16px; cursor: default; background: #F7F6F3; }
      .bm-res-row--head span { font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; text-transform: uppercase; letter-spacing: 0.08em; color: #9B9A97; }
      .bm-res-name { font-size: 0.92rem; font-weight: 600; display: flex; align-items: baseline; gap: 0.5rem; }
      .bm-res-fc { font-feature-settings: 'tnum' 1; }
      .bm-res-fc b { font-size: 1.05rem; font-weight: 700; color: #1e3fd0; }
      .bm-res-ci { display: block; font-family: 'JetBrains Mono', monospace; font-size: 0.62rem; color: #9B9A97; margin-top: 2px; }
      .bm-res-conf { font-family: 'JetBrains Mono', monospace; font-size: 0.76rem; color: #57534E; font-feature-settings: 'tnum' 1; }
      .bm-res-cal { font-style: normal; font-size: 0.62rem; color: #2547f4; margin-left: 3px; }
      .bm-res-why { font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; color: #9B9A97; }
      .bm-verd { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
      .bm-gap {
        font-style: normal; font-family: 'JetBrains Mono', monospace; font-size: 0.56rem;
        letter-spacing: 0.05em; text-transform: uppercase; padding: 2px 6px; border-radius: 4px;
      }
      .bm-gap--low { color: #0F7B6C; background: rgba(15,123,108,0.10); }
      .bm-gap--medium { color: #B45309; background: rgba(180,83,9,0.10); }
      .bm-gap--high { color: #DC2626; background: rgba(220,38,38,0.10); }
      .bm-res-acts { display: flex; gap: 6px; justify-content: flex-end; }
      .bm-res-btn {
        font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; letter-spacing: 0.05em; text-transform: uppercase;
        color: #57534E; background: #fff; border: 1px solid rgba(0,0,0,0.14);
        padding: 6px 11px; border-radius: 6px; cursor: pointer; transition: all 0.15s ease-out; white-space: nowrap;
      }
      .bm-res-btn:hover { border-color: rgba(0,0,0,0.3); color: #37352F; }
      .bm-res-btn--proc { color: #2547f4; border-color: rgba(37, 71, 244,0.4); }
      .bm-res-btn--proc:hover { border-color: #2547f4; background: rgba(37, 71, 244,0.06); }

      /* case-detail — a full sub-page that replaces the list */
      .bm-detail { position: fixed; inset: 0; z-index: 300; display: none; background: var(--bg-primary, #FFFFFF); overflow-y: auto; }
      .bm-detail.is-open { display: block; animation: bmDetailIn 0.3s cubic-bezier(0.16, 1, 0.3, 1); }
      @keyframes bmDetailIn { from { opacity: 0; transform: translateY(12px); } to { opacity: 1; transform: none; } }
      .bm-detail-bar {
        position: sticky; top: 0; z-index: 5; display: flex; align-items: center; gap: 1.2rem;
        padding: 13px clamp(20px, 3vw, 48px); background: rgba(255,255,255,0.92); backdrop-filter: blur(8px);
        border-bottom: 1px solid rgba(0,0,0,0.06);
      }
      .bm-detail-back {
        background: #fff; border: 1px solid rgba(0,0,0,0.14); color: #37352F; font-family: inherit;
        font-size: 13px; font-weight: 500; padding: 7px 15px; border-radius: 999px; cursor: pointer;
        white-space: nowrap; transition: border-color 0.15s, color 0.15s;
      }
      .bm-detail-back:hover { border-color: #2547f4; color: #2547f4; }
      .bm-detail .bm-narrow { max-width: 1040px; padding-bottom: 96px; }
      .bm-modal-case { font-family: 'JetBrains Mono', monospace; font-size: 0.66rem; text-transform: uppercase; letter-spacing: 0.05em;
        color: #787774; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .bm-modal-case b { color: #37352F; font-weight: 700; }
      .bm-modal-tabs { display: flex; gap: 0; flex-wrap: wrap; margin: 30px 0 0; border-bottom: 1px solid rgba(0,0,0,0.08); }
      .bm-modal-tab {
        font-family: 'JetBrains Mono', monospace; font-size: 0.66rem; letter-spacing: 0.06em; text-transform: uppercase;
        color: #9B9A97; background: none; border: none; border-bottom: 2px solid transparent;
        padding: 13px 0; margin-right: 30px; cursor: pointer; transition: color 0.12s;
      }
      .bm-modal-tab:hover { color: #37352F; }
      .bm-modal-tab.is-on { color: #37352F; border-bottom-color: #2547f4; }
      .bm-modal-body { padding: 28px 0 0; }

      /* case-detail overview */
      .bm-ov-q { font-size: 1.02rem; line-height: 1.6; color: #37352F; font-style: italic; margin: 0 0 4px; }
      .bm-ov-sec { font-family: 'JetBrains Mono', monospace; font-size: 0.64rem; text-transform: uppercase; letter-spacing: 0.08em; color: #9B9A97; margin: 26px 0 12px; }
      .bm-ov-answers { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 14px; }
      .bm-ans { border: 1px solid rgba(0,0,0,0.09); border-radius: 12px; padding: 16px 16px 14px; background: #fff; display: flex; flex-direction: column; }
      .bm-ans.is-agent { border-color: rgba(37, 71, 244, 0.32); background: linear-gradient(180deg, rgba(37,71,244,0.05), #fff 60%); }
      .bm-ans-top { display: flex; flex-direction: column; align-items: flex-start; gap: 7px; }
      .bm-ans-name { display: flex; align-items: center; gap: 0.4rem; font-size: 0.95rem; font-weight: 700; color: #37352F; }
      .bm-ans-verd .lwr-verdict, .bm-ans-verd { white-space: normal; font-size: 0.72rem; line-height: 1.4; }
      .bm-ans-fc { margin-top: 10px; display: flex; align-items: baseline; gap: 0.5rem; flex-wrap: wrap; }
      .bm-ans-fc b { font-size: 1.4rem; font-weight: 700; color: #1e3fd0; font-feature-settings: 'tnum' 1; letter-spacing: -0.01em; }
      .bm-ans.is-agent .bm-ans-fc b { color: #2547f4; }
      .bm-ans-ci { font-family: 'JetBrains Mono', monospace; font-size: 0.66rem; color: #9B9A97; }
      .bm-ans-conf { font-family: 'JetBrains Mono', monospace; font-size: 0.66rem; color: #57534E; margin-left: auto; }
      .bm-ans-why { font-size: 0.82rem; line-height: 1.55; color: #57534E; margin: 10px 0 0; display: -webkit-box; -webkit-line-clamp: 7; -webkit-box-orient: vertical; overflow: hidden; }
      .bm-ans-why--fail { color: #B45309; }
      .bm-ans-more { margin-top: 12px; align-self: flex-start; font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; letter-spacing: 0.05em; text-transform: uppercase; color: #2547f4; background: none; border: none; padding: 0; cursor: pointer; }
      .bm-ans-more:hover { text-decoration: underline; }

      /* flip the shared .lwr report cards + process replay to LIGHT via the
         CSS variables report.css already reads, plus its hardcoded greys */
      .bm-modal-body, .bm-screen .lwr-card {
        --bg-surface: #ffffff; --border-light: rgba(0,0,0,0.08); --border-med: rgba(0,0,0,0.16);
        --text-main: #37352F; --text-muted: #787774;
        --font-sans: 'Inter', system-ui, sans-serif; --font-mono: 'JetBrains Mono', monospace;
      }
      .bm-screen .lwr-card { --lwr-accent: #2547f4; --lwr-accent-lt: #1e3fd0; }
      .bm-modal-body .lwr-angle-body p { color: #44403C; }
      .bm-modal-body .lwr-subhead { color: #37352F !important; }
      .bm-modal-body .lwr-angle p, .bm-modal-body .lwr-impacts li,
      .bm-modal-body .lwr-proc-b p { color: #57534E; }
      .bm-modal-body .lwr-assess, .bm-modal-body .lwr-kf li { color: #44403C; }
      .bm-modal-body .lwr-persp { color: #78716C !important; }
      .bm-modal-body .lwr-summary, .bm-modal-body .lwr-exec p { color: #37352F; }
      .bm-modal-body .lwr-angle-name { color: #1e3fd0; }
      .bm-modal-body .lwr-mag { color: #9B9A97; }
      .bm-modal-body .lwr-risk { color: #B45309; }
      .bm-modal-body .lwr-cross { border-left-color: #2547f4; }
      .bm-modal-body .lwr-cross p { color: #1e3fd0; }
      .bm-modal-body .lwr-forecast-v b { color: #1e3fd0; }
      .bm-modal-body .lwr-facts pre, .bm-modal-body .lwr-facts-pre {
        background: #F7F6F3; color: #57534E; border-color: rgba(0,0,0,0.08);
      }
      .bm-screen .lwr-verdict.is-hit { color: #0F7B6C; }
      .bm-screen .lwr-verdict.is-miss { color: #DC2626; }
      .bm-modal-body .lwr-tag--agent { color: #2547f4; }
      .bm-modal-body .lwr-rank { background: #2547f4; }
      .bm-modal-body .lwr-proc-t { color: #37352F; }

      .bm-foot { text-align: center; padding: 72px 0 0; }
      .bm-foot h2 { font-family: 'Source Serif 4', Georgia, serif; font-size: clamp(1.6rem, 3.5vw, 2.4rem); margin: 0 0 18px; }

      @media (max-width: 760px) {
        .bm-chart { padding: 18px 16px 10px; }
        .bm-cases-grid { grid-template-columns: 1fr; }
        .bm-lb-row { grid-template-columns: 2rem 1fr 5rem; }
        .bm-lb-row .bm-lb-cell, .bm-lb-row .bm-lb-acc { display: none; }
        .bm-res-row { grid-template-columns: 1fr auto; row-gap: 6px; }
        .bm-res-row--head, .bm-res-conf { display: none; }
        .bm-detail-bar .bm-modal-case { display: none; }
      }
    </style>

    <nav class="bm-nav">
      <button class="bm-logo" data-go="home">LokaWorld</button>
      <div class="bm-nav-right">
        <button class="bm-link" data-section="uc">Use Cases</button>
        <button class="bm-cta" data-act="start">Start simulation →</button>
      </div>
    </nav>

    <main class="bm-page">
      <div class="bm-narrow">
        <header class="bm-hero">
          <span class="bm-mono">Benchmark · predicted before, proven after</span>
          <h1 class="bm-title">LokaWorld <em>vs.</em> frontier models</h1>
          <p class="bm-sub">Real historical questions asked <em>before the outcome was known</em>. LokaWorld runs a live multi-agent simulation; the raw models answer in a single shot. Every forecast is laid beside reality and scored on a four-dimension rubric.</p>
        </header>

        ${scoreCompareHTML()}

        ${chartBlockHTML()}

        <div class="bm-note bm-note--wide"><b>Anonymized prompts.</b> Every competitor answers a de-identified version of each question — names that would let a model recite the known outcome are scrubbed, while numbers and constraints are preserved. The rubric weights <b>Simulation fidelity 40 · Prediction 30 · Reasoning 20 · Explainability 10</b>, so single-shot models can't win on recall alone.</div>

        <div class="bm-sec">
          <span class="bm-mono">Case results · ${BENCHMARK.length} cases</span>
          <h2>Every case, scored against reality.</h2>
          <p>One card per case — the outcome and each competitor's call. Open a card (or a competitor) for the full report, and for LokaWorld the simulation replay.</p>
        </div>

        <div class="bm-cases-grid">${BENCHMARK.map(caseCardHTML).join('')}</div>

        <div class="bm-foot">
          <h2>Run your own scenario.</h2>
          <button class="bm-cta" data-act="start">Start simulation →</button>
        </div>
      </div>
    </main>

    <div class="bm-detail" role="region" aria-label="Case detail">
      <div class="bm-detail-bar">
        <button class="bm-detail-back" data-close>← Back to benchmark</button>
        <span class="bm-modal-case"></span>
      </div>
      <div class="bm-narrow">
        <div class="bm-modal-tabs"></div>
        <div class="bm-modal-body"></div>
      </div>
    </div>
  `;

  // ── case-detail sub-page wiring ─────────────────────────────────────────
  const modal = el.querySelector('.bm-detail');
  const mCase = modal.querySelector('.bm-modal-case');
  const mTabs = modal.querySelector('.bm-modal-tabs');
  const mBody = modal.querySelector('.bm-modal-body');
  let curCase = null;

  // tabKey: 'overview' | '<compId>' | 'process:<compId>'
  const renderCaseTab = (tabKey) => {
    const c = curCase;
    if (!c) return;
    mTabs.querySelectorAll('.bm-modal-tab').forEach(t =>
      t.classList.toggle('is-on', t.dataset.tab === tabKey));
    if (tabKey === 'overview') {
      mBody.innerHTML = caseOverviewHTML(c);
      modal.scrollTop = 0;
      return;
    }
    const proc = tabKey.startsWith('process:');
    const compId = proc ? tabKey.slice('process:'.length) : tabKey;
    const comp = COMPETITORS.find(x => x.id === compId);
    const entry = comp ? c.entries[comp.id] : null;
    if (!comp || !entry) { mBody.innerHTML = caseOverviewHTML(c); return; }
    const covered = ((SCORECARD_COVERAGE[c.id] || {})[comp.id] || {}).coveredDims || entry.coveredDims || [];
    mBody.innerHTML = proc
      ? processReplayHTML({ c, comp, entry })
      : fullReportHTML({ c, comp, entry, win: comp.id === winnerId, covered });
    modal.scrollTop = 0;
    if (!proc) {
      const analytics = entry.report?.sim?.analytics;
      if (analytics) {
        mBody.querySelectorAll('.inline-chart[data-chart]').forEach((host) => {
          const chartId = host.getAttribute('data-chart');
          if (!chartId || !hasChartData(chartId, analytics)) { host.style.display = 'none'; return; }
          host.innerHTML = '<canvas class="inline-chart__canvas"></canvas>';
          const canvas = host.querySelector('canvas');
          requestAnimationFrame(() => {
            try { renderInlineChart(chartId, canvas, analytics); }
            catch (e) { console.warn('benchmark chart render failed', chartId, e); }
          });
        });
      }
    }
  };

  const openCaseModal = (caseId, initialTab) => {
    const c = BENCHMARK.find(x => x.id === caseId);
    if (!c) return;
    curCase = c;
    mCase.innerHTML = `<b>${esc(c.entity)}</b> · as of ${esc(c.asOf)} · horizon ${esc(c.horizon)}`;
    const comps = COMPETITORS.filter(x => c.entries[x.id] && !isFailed(c.entries[x.id]));
    const loka = comps.find(x => x.kind === 'agent' && (c.entries[x.id].report?.angles?.length || 0) > 0);
    mTabs.innerHTML = `<button class="bm-modal-tab" data-tab="overview">Overview</button>`
      + comps.map(x => `<button class="bm-modal-tab" data-tab="${x.id}">${esc(x.name)}</button>`).join('')
      + (loka ? `<button class="bm-modal-tab" data-tab="process:${loka.id}">Simulation process</button>` : '');
    const valid = new Set(['overview', ...comps.map(x => x.id)]);
    renderCaseTab(valid.has(initialTab) ? initialTab : 'overview');
    modal.classList.add('is-open');
    document.documentElement.style.overflow = 'hidden';
  };

  const closeModal = () => {
    modal.classList.remove('is-open');
    document.documentElement.style.overflow = '';
    curCase = null;
  };

  modal.querySelectorAll('[data-close]').forEach(b => b.addEventListener('click', closeModal));
  const onKey = (e) => { if (e.key === 'Escape' && modal.classList.contains('is-open')) closeModal(); };
  // Tab row + in-body "read full report" links both drive the case tabs.
  modal.addEventListener('click', (e) => {
    const t = e.target.closest('[data-tab]');
    if (t && modal.contains(t)) { e.stopPropagation(); renderCaseTab(t.dataset.tab); }
  });

  const triggerOpen = (trigger) => {
    const art = trigger.closest('[data-case]');
    if (!art) return;
    openCaseModal(art.dataset.case, trigger.dataset.comp || 'overview');
  };
  el.addEventListener('click', (e) => {
    const trigger = e.target.closest('[data-open]');
    if (!trigger || !el.contains(trigger)) return;
    e.stopPropagation();
    triggerOpen(trigger);
  });
  el.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const trigger = e.target.closest('[data-open]');
    if (!trigger || !el.contains(trigger)) return;
    e.preventDefault();
    triggerOpen(trigger);
  });

  el.querySelectorAll('[data-go="home"]').forEach(b => b.addEventListener('click', () => onHome && onHome()));
  el.querySelectorAll('[data-act="start"]').forEach(b => b.addEventListener('click', () => onStart && onStart()));
  el.querySelectorAll('[data-section]').forEach(b => b.addEventListener('click', () => window.dispatchEvent(new CustomEvent('loka:go-section', { detail: { section: b.dataset.section } }))));

  el._onActivate = () => {
    window.scrollTo(0, 0);
    document.addEventListener('keydown', onKey);
  };
  el._onDeactivate = () => {
    document.removeEventListener('keydown', onKey);
    closeModal();
  };

  return el;
}
