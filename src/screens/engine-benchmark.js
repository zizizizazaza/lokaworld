// Engine benchmark — LokaWorld vs MiroFish on one identical task.
//
// Standalone screen, separate from the #benchmark backtest page
// (screens/benchmark.js), which is untouched. Visual language follows
// artificialanalysis.ai: tinted full-bleed hero, sticky left contents, serif
// headings with a square marker, per-metric charts, one violet subject colour
// against near-black, hairline borders, no shadows.
//
// Rendering rules enforced here rather than trusted to the data author:
//   · null renders as "not measured", never as zero
//   · a scored verdict without `evidence` is dropped rather than shown
//   · measured and scored blocks are separated and labelled
//
// createEngineBenchmark({ onHome, onStart }) → HTMLElement
// Charts initialise lazily on first paint and on resize; call el._activate()
// if the screen is shown while display:none (the router does this for us via
// the IntersectionObserver fallback below).

import '../styles/engine-benchmark.css';
import * as echarts from 'echarts/core';
import { BarChart, LineChart } from 'echarts/charts';
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import {
  TASK, ENGINES, HIGHLIGHTS, PARITY, COVERAGE, COVERAGE_NOTES,
  MEASURED, REPRODUCIBILITY, EXCERPTS, EXCERPTS_NOTE, REPORTS, REPORTS_NOTE,
  INTEGRITY, RELIABILITY, VERDICT,
} from '../data/engine_benchmark.js';
import { loadEngineReport } from '../lib/engine_report_loader.js';
import { downloadElementAsPdf } from '../lib/report_pdf.js';

echarts.use([BarChart, LineChart, GridComponent, TooltipComponent, LegendComponent, CanvasRenderer]);

const esc = (s) => String(s == null ? '' : s)
  .replace(/&(?!(?:amp|lt|gt|quot|#\d+);)/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

const C = {
  loka: '#7f4bf3', mirofish: '#1f1f1f',
  ink: '#000', mute: '#5f5f5f', faint: '#949494',
  line: '#d9d9d9', soft: '#ececec',
  hit: '#2f7d4f', partial: '#b8860b', miss: '#b03636', pend: '#cfcfcf',
  c1: '#cc785c', c2: '#ebc403', c3: '#e8833a', c4: '#34a853', c5: '#047afe', c6: '#eb3568', c7: '#736cd3',
};
const SANS = "suisseIntl, Inter, ui-sans-serif, system-ui, sans-serif";
const MONO = "ui-monospace, 'JetBrains Mono', Menlo, monospace";

const ENG_KEYS = ['loka', 'mirofish'];
// One accent per highlight card, so the four read as distinct dimensions.
const HL_COLORS = [C.loka, C.c4, C.c6, C.c3];

const SECTIONS = [
  { id: 'highlights',  label: 'Highlights' },
  { id: 'parity',      label: 'What was held equal' },
  { id: 'head-to-head',label: 'Head-to-head' },
  { id: 'coverage',    label: 'Task coverage' },
  { id: 'measured',    label: 'Measured' },
  { id: 'repro',       label: 'Reproducibility' },
  { id: 'excerpts',    label: 'Side by side' },
  { id: 'integrity',   label: 'Output integrity' },
  { id: 'reliability', label: 'Run reliability' },
  { id: 'verdict',     label: 'Verdict' },
];

// Charts are registered as {el, option} and instantiated on activate.
const charts = [];
const chart = (cls, height, option) => {
  const id = `aach${charts.length}`;
  charts.push({ id, option });
  return `<div class="${cls}" id="${id}" style="${height ? `height:${height}px` : ''}"></div>`;
};

const gridBase = { left: 4, right: 8, top: 16, bottom: 4, containLabel: true };
const axisLabel = { color: C.faint, fontSize: 10.5, fontFamily: SANS };
const splitLine = { lineStyle: { color: C.soft, type: 'dashed' } };
const tip = {
  trigger: 'axis', axisPointer: { type: 'shadow' },
  backgroundColor: '#fff', borderColor: C.line, borderWidth: 1,
  textStyle: { color: '#1a1a1a', fontSize: 12, fontFamily: SANS },
  extraCssText: 'box-shadow:none;border-radius:6px;',
};

// ── Header ────────────────────────────────────────────────────────────────
function hero() {
  const chips = [
    `<span class="aa-chip">Task · <strong>${esc(TASK.title)}</strong></span>`,
    `<span class="aa-chip">Evaluated · <strong>${esc(TASK.asOf)}</strong></span>`,
    `<span class="aa-chip">Runs · <strong>Loka 2 · MiroFish 3</strong></span>`,
    `<span class="aa-chip">Scope · <strong>single task · repeat runs</strong></span>`,
  ].join('');
  return `
    <nav class="aa-nav"><div class="aa-nav-inner">
      <button class="aa-brand" data-act="home">LokaWorld</button>
      <div class="aa-nav-links">
        <button class="aa-navlink" data-nav="uc">Use Cases</button>
        <button class="aa-navlink" data-nav="research">Research</button>
        <button class="aa-navlink is-current" data-nav="benchmark">Benchmark</button>
        <button class="aa-navcta" data-act="start">Start Simulation</button>
      </div>
    </div></nav>
    <div class="aa-hero"><div class="aa-hero-inner">
      <div class="aa-hero-cols">
        <div class="aa-hero-main">
          <div class="aa-eyebrow">${esc(TASK.eyebrow)} · ${esc(ENGINES.loka.name)} <span class="aa-vs">vs</span> ${esc(ENGINES.mirofish.name)}</div>
          <h1 class="aa-h1">${esc(TASK.question)}</h1>
          <p class="aa-lede">${esc(TASK.subtitle)}</p>
          <div class="aa-chips">${chips}</div>
          ${assessmentNote()}
          <details class="aa-details">
            <summary>The prompt, verbatim — submitted unchanged to both engines</summary>
            <p>${esc(TASK.prompt)}</p>
          </details>
        </div>
        ${downloadPanel()}
      </div>
    </div></div>`;
}

// Attribution block. Sits in the hero because who scored the page is the most
// credibility-relevant fact on it, and the commissioning relationship is worth
// conceding before a reader finds it.
function assessmentNote() {
  const a = TASK.assessment;
  if (!a) return '';
  return `
    <div class="aa-assess">
      <img class="aa-assess-ico" src="${import.meta.env.BASE_URL}claude-color.svg"
           alt="" aria-hidden="true" width="17" height="17">
      <p class="aa-assess-body">
        <span class="aa-assess-model">${esc(a.model)}</span>
        ${esc(a.line)}
        <span class="aa-assess-guard">${esc(a.guard)}</span>
      </p>
    </div>`;
}

// Two artifact cards. The face is the report's own opening text at small size,
// not a rasterised thumbnail — see the note on REPORTS in the data file.
function downloadPanel() {
  const cards = REPORTS.filter(r => r.hero).map(r => {
    const p = r.preview || {};
    const lines = (p.lines || []).map(l => `<p class="aa-dlcard-fl">${esc(l)}</p>`).join('');
    // The card itself opens the reader; the PDF link inside is a separate
    // target. A <button> cannot contain a <button>, so the card is a
    // div with a button role and its own key handling.
    return `
      <div class="aa-dlcard aa-dlcard--${r.engine}" data-report="${esc(r.id)}"
           role="button" tabindex="0" title="Read ${esc(r.label)} in the browser">
        <span class="aa-dlcard-face">
          ${p.title ? `<p class="aa-dlcard-ft">${esc(p.title)}</p>` : ''}
          <span class="aa-dlcard-rule"></span>
          ${lines}
          <span class="aa-dlcard-badge">PDF</span>
        </span>
        <span class="aa-dlcard-meta">
          <span class="aa-dlcard-eng">
            <span class="aa-sw" style="background:${r.engine === 'loka' ? C.loka : C.mirofish}"></span>
            ${esc(r.label)}
          </span>
          <span class="aa-dlcard-sub">${esc(r.sub || '')}</span>
          <span class="aa-dlcard-row">
            <span class="aa-dlcard-act">Read report →</span>
            <button type="button" class="aa-dlcard-dl" data-dl="${esc(r.id)}"
                    title="Download as PDF"><span data-dl-act>PDF ↓</span></button>
          </span>
        </span>
      </div>`;
  }).join('');

  return `
    <div class="aa-dl">
      <p class="aa-dl-h">Full reports</p>
      <div class="aa-dl-grid">${cards}</div>
      <p class="aa-dl-foot">Click a report to read it here; the PDF link exports the same document.</p>
    </div>`;
}

function toc() {
  return `
    <nav class="aa-toc">
      <p class="aa-toc-h">On this page</p>
      <ul class="aa-toc-list">
        ${SECTIONS.map(s => `<li><a href="#${s.id}" data-toc="${s.id}">${esc(s.label)}</a></li>`).join('')}
      </ul>
    </nav>`;
}

// Provenance badge, right of every section heading. The wording differs by
// section on purpose: labelling a figure read straight off a run log as a
// Claude judgement would overstate what was judged, and understating the
// scored sections would hide who did the scoring. `judged: true` marks the
// sections that are opinion.
const BY = {
  highlights:    { text: 'Summarised by Claude' },
  parity:        { text: 'Compiled by Claude' },
  'head-to-head':{ text: 'Compiled by Claude' },
  coverage:      { text: 'Scored by Claude', judged: true },
  measured:      { text: 'Run logs · compiled by Claude' },
  repro:         { text: 'Run outputs · compiled by Claude' },
  excerpts:      { text: 'Verbatim quotes · selected by Claude' },
  integrity:     { text: 'Scored by Claude', judged: true },
  reliability:   { text: 'Observed · compiled by Claude' },
  verdict:       { text: 'Written by Claude', judged: true },
};

// The official Claude mark from public/claude-color.svg. Its coral is baked
// into the file, so judged and compiled sections are separated by opacity on
// the icon plus the label's tone — not by recolouring the brand asset.
const CLAUDE_MARK =
  `<img class="aa-by-ico" src="${import.meta.env.BASE_URL}claude-color.svg" alt="" aria-hidden="true" width="14" height="14">`;

const byBadge = (id) => {
  const b = BY[id];
  if (!b) return '';
  // `judged` no longer changes the styling — the label wording carries that.
  // It still selects the hover text, which is where the distinction is spelled
  // out for anyone who wants it.
  return `<span class="aa-by"
                title="${b.judged
                  ? 'A judgement made by Claude, not a measurement. Every verdict on this page carries the evidence it rests on.'
                  : 'Assembled by Claude from run logs and output artifacts. The underlying figures are not judgements.'}">
    ${CLAUDE_MARK}<span>${esc(b.text)}</span>
  </span>`;
};

const secHead = (title, note, kind, id) => `
  <div class="aa-sec-head">
    <div class="aa-sec-top">
      <h2 class="aa-h2">${esc(title)}${kind ? `<span class="aa-kind${kind === 'scored' ? ' aa-kind--scored' : ''}">${esc(kind)}</span>` : ''}</h2>
      ${byBadge(id)}
    </div>
    ${note ? `<p class="aa-h2-note">${esc(note)}</p>` : ''}
  </div>`;

// ── Highlights ────────────────────────────────────────────────────────────
// Two card shapes. 'answer' states each engine's actual conclusion — not a
// scalar, so it is set as type rather than forced into a bar. 'stat' is a
// two-bar chart. Tooltips are off on these small charts: the value is already
// printed above each bar, so a hover panel only covers it up.

// Full-width band, not a grid cell. Putting it in the grid made one card span
// two columns of four, which pushed the last card onto its own row and left a
// three-column hole.
function answerBand(h, accent) {
  const cols = ENG_KEYS.map(k => {
    const d = h[k] || {};
    return `
      <div class="aa-ans-col">
        <div class="aa-ans-eng">
          <span class="aa-sw" style="background:${k === 'loka' ? accent : C.mirofish}"></span>
          ${esc(ENGINES[k].name)}
        </div>
        <p class="aa-ans-val${d.negative ? ' aa-ans-val--neg' : ''}">${esc(d.value)}</p>
        ${d.sub ? `<p class="aa-ans-sub">${esc(d.sub)}</p>` : ''}
        ${d.label ? `<p class="aa-ans-label">${esc(d.label)}</p>` : ''}
      </div>`;
  }).join('');

  return `
    <div class="aa-ansband">
      <div class="aa-ansband-top">
        <span class="aa-sw" style="background:${accent}"></span>
        <p class="aa-hl-title">${esc(h.title)}</p>
      </div>
      <p class="aa-ansband-note">${esc(h.note)}</p>
      <div class="aa-ans">${cols}</div>
    </div>`;
}

// Paired horizontal bars, in CSS. A two-bar echarts canvas left most of the
// card empty — the reference page's charts look full because they carry ten
// peers, context this comparison does not have.
function statCard(h, accent) {
  const vals = ENG_KEYS.map(k => (h[k] && h[k].value != null) ? h[k].value : null);
  const scale = Math.max(...ENG_KEYS.map(k => (h[k] && h[k].of) || 0), ...vals.filter(v => v != null), 1);

  const rows = ENG_KEYS.map((k, j) => {
    const d = h[k] || {};
    const v = vals[j];
    const pct = v == null ? 0 : Math.max(0, Math.min(100, (v / scale) * 100));
    const color = v == null ? C.pend : (k === 'loka' ? accent : C.mirofish);
    return `
      <div>
        <div class="aa-hb-top">
          <span class="aa-hb-eng">
            <span class="aa-sw" style="background:${color}"></span>
            ${esc(ENGINES[k].short)}${d.win ? '<span class="aa-win">leads</span>' : ''}
          </span>
          <span class="aa-hb-val${v == null ? ' aa-hb-val--pend' : ''}">${v == null ? 'not measured' : esc(v)}</span>
        </div>
        <div class="aa-hb-track"><div class="aa-hb-fill" style="width:${pct.toFixed(1)}%;background:${color}"></div></div>
        ${d.label ? `<p class="aa-hb-note">${esc(d.label)}</p>` : ''}
      </div>`;
  }).join('');

  return `
    <div class="aa-card">
      <div class="aa-hl-top">
        <span class="aa-sw" style="background:${accent}"></span>
        <p class="aa-hl-title">${esc(h.title)}</p>
      </div>
      <p class="aa-hl-note">${esc(h.note)}</p>
      <div class="aa-hb">${rows}</div>
    </div>`;
}

// Capability matrix — what the engine can do, as distinct from what this
// particular answer contained. Ticks, not bars: these are binary.
function matrixCard(h, accent) {
  const rows = (h.rows || []).map(r => `
    <div class="aa-mx-row">
      <span class="aa-mx-label">${esc(r.label)}</span>
      <span class="aa-mx-cells">
        ${ENG_KEYS.map(k => `
          <span class="aa-mx-cell ${r[k] ? 'is-yes' : 'is-no'}"
                title="${esc(ENGINES[k].name)}: ${r[k] ? 'yes' : 'no'}">${r[k] ? '✓' : '—'}</span>`).join('')}
      </span>
      ${r.note ? `<span class="aa-mx-note">${esc(r.note)}</span>` : ''}
    </div>`).join('');

  return `
    <div class="aa-card">
      <div class="aa-hl-top">
        <span class="aa-sw" style="background:${accent}"></span>
        <p class="aa-hl-title">${esc(h.title)}</p>
      </div>
      <p class="aa-hl-note">${esc(h.note)}</p>
      <div class="aa-mx">
        <div class="aa-mx-head">
          <span></span>
          <span class="aa-mx-cells">
            ${ENG_KEYS.map(k => `<span class="aa-mx-cell">${esc(ENGINES[k].short)}</span>`).join('')}
          </span>
        </div>
        ${rows}
      </div>
    </div>`;
}

function highlights() {
  const answer = HIGHLIGHTS.find(h => h.kind === 'answer');
  const stats = HIGHLIGHTS.filter(h => h.kind !== 'answer');
  const cards = stats.map((h, i) => {
    const accent = HL_COLORS[(i + 1) % HL_COLORS.length];
    return h.kind === 'matrix' ? matrixCard(h, accent) : statCard(h, accent);
  }).join('');

  return `
    <section class="aa-sec" id="highlights">
      ${secHead('Highlights', 'What each engine concluded, and three measures behind it. Every figure is sourced in the sections that follow.', null, 'highlights')}
      ${answer ? answerBand(answer, HL_COLORS[0]) : ''}
      <div class="aa-grid aa-grid--3">${cards}</div>
    </section>`;
}

// ── Parity ────────────────────────────────────────────────────────────────
function parity() {
  return `
    <section class="aa-sec" id="parity">
      ${secHead('What was held equal', 'Everything both engines received in common, and the four things that could not be made equal. Stated here rather than left for a reader to discover.', null, 'parity')}
      <div class="aa-grid aa-grid--2">
        <div class="aa-card">
          <p class="aa-parity-h">Held identical</p>
          <ul class="aa-parity-list">${PARITY.identical.map(t => `<li>${esc(t)}</li>`).join('')}</ul>
        </div>
        <div class="aa-card">
          <p class="aa-parity-h">Asymmetric — declared</p>
          ${PARITY.asymmetric.map(a => `
            <div class="aa-asym-item">
              <p class="aa-asym-axis">${esc(a.axis)}</p>
              <p class="aa-asym-detail">${esc(a.detail)}</p>
            </div>`).join('')}
        </div>
      </div>
      <div class="aa-m-notes"><p class="aa-m-note">${esc(PARITY.runsNote)}</p></div>
    </section>`;
}

// ── Head-to-head: the AA "Model Comparison" table ────────────────────────
// Rows are derived from MEASURED + HIGHLIGHTS so there is one source of truth.
function headToHead() {
  const fmt = (v, unit) => v == null ? '<span class="aa-pend">not measured</span>' : `<b>${esc(v)}</b> <span style="color:${C.faint};font-size:11.5px">${esc(unit || '')}</span>`;

  const rows = [];
  const cov = HIGHLIGHTS.find(h => h.key === 'coverage');
  if (cov) rows.push({
    metric: 'Task coverage', unit: 'of 13',
    loka: cov.loka.value, mirofish: cov.mirofish.value,
    say: 'LokaWorld satisfies more of the prompt\'s stated deliverables. Both leave real gaps — see the checklist.',
  });
  MEASURED.forEach(m => rows.push({
    metric: m.metric, unit: m.unit, loka: m.loka, mirofish: m.mirofish,
    say: m.note || (m.better === null ? 'Neither direction is better on this row.' : ''),
  }));

  const body = rows.map(r => `
    <tr>
      <td class="aa-h2h-metric">${esc(r.metric)}</td>
      <td class="aa-h2h-val">${fmt(r.loka, r.unit)}</td>
      <td class="aa-h2h-val">${fmt(r.mirofish, r.unit)}</td>
      <td class="aa-h2h-say">${esc(r.say)}</td>
    </tr>`).join('');

  return `
    <section class="aa-sec" id="head-to-head">
      ${secHead('Head-to-head', 'Every measured row on one surface, with a plain-language read of each comparison.', null, 'head-to-head')}
      <div class="aa-h2h"><div class="aa-h2h-scroll">
        <table>
          <thead><tr>
            <th class="aa-h2h-blank"></th>
            <th><div class="aa-h2h-eng aa-h2h-eng--loka">
              <span class="aa-h2h-eng-tag">Engine</span>
              <span class="aa-h2h-eng-name">${esc(ENGINES.loka.name)}</span>
            </div></th>
            <th><div class="aa-h2h-eng aa-h2h-eng--mirofish">
              <span class="aa-h2h-eng-tag">Engine</span>
              <span class="aa-h2h-eng-name">${esc(ENGINES.mirofish.name)}</span>
            </div></th>
            <th class="aa-h2h-read">How to read it</th>
          </tr></thead>
          <tbody>${body}</tbody>
        </table>
      </div></div>
    </section>`;
}

// ── Coverage: stacked composition chart + checklist ──────────────────────
const stChip = (s) => s ? `<span class="aa-st aa-st--${s}">${s}</span>` : `<span class="aa-st aa-st--none">—</span>`;
const trace = (runs) => Array.isArray(runs) && runs.length
  ? `<div class="aa-trace">${runs.map(r => `<i class="t-${r}" title="${esc(r)}"></i>`).join('')}</div>` : '';

function coverage() {
  const tally = (k) => ['hit', 'partial', 'miss'].map(s => COVERAGE.filter(r => r[k] === s).length);
  const [lh, lp, lm] = tally('loka');
  const [mh, mp, mm] = tally('mirofish');

  const mk = (name, color, data) => ({
    name, type: 'bar', stack: 'x', barWidth: 22, data,
    itemStyle: { color },
    label: { show: true, color: '#fff', fontSize: 11, fontFamily: MONO,
      formatter: (p) => p.value ? p.value : '' },
  });

  const option = {
    grid: { left: 2, right: 8, top: 6, bottom: 24, containLabel: true },
    tooltip: { ...tip, trigger: 'item', formatter: (p) => `${p.name} · ${p.seriesName}<br/><b>${p.value} of 13</b>` },
    legend: { bottom: 0, itemWidth: 9, itemHeight: 9, itemGap: 18,
      textStyle: { color: C.mute, fontSize: 11, fontFamily: SANS } },
    xAxis: { type: 'value', max: 13, show: false },
    yAxis: { type: 'category', data: [ENGINES.mirofish.short, ENGINES.loka.short],
      axisLabel: { ...axisLabel, fontSize: 12, color: C.ink },
      axisTick: { show: false }, axisLine: { show: false } },
    series: [
      mk('hit', C.hit, [mh, lh]),
      mk('partial', C.partial, [mp, lp]),
      mk('miss', C.miss, [mm, lm]),
    ],
  };

  const rows = COVERAGE.map(r => `
    <tr>
      <td class="aa-num"><span class="aa-tbl-idx">${String(r.n).padStart(2, '0')}</span></td>
      <td>${esc(r.ask)}</td>
      <td class="aa-eng">${stChip(r.loka)}</td>
      <td class="aa-eng">${stChip(r.mirofish)}${trace(r.mfRuns)}</td>
    </tr>`).join('');

  return `
    <section class="aa-sec" id="coverage">
      ${secHead('Task coverage', 'The 13 deliverables the prompt states explicitly, scored on the same ruler for both engines.', 'checklist', 'coverage')}
      ${chart('aa-cov-chart', 92, option)}
      <div class="aa-tbl-scroll">
        <table class="aa-tbl">
          <thead><tr>
            <th class="aa-num">#</th><th>Deliverable</th>
            <th class="aa-eng">${esc(ENGINES.loka.short)}</th>
            <th class="aa-eng">${esc(ENGINES.mirofish.short)}<span class="aa-repro-meta">scored on run 3 · the three cells below each verdict are attempts 1, 2, 3</span></th>
          </tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
      <p class="aa-trace-key">The three bars beneath each MiroFish result are runs 1, 2 and 3 on the same input — green hit, amber partial, red miss.</p>
      <div class="aa-note-2">
        ${ENG_KEYS.map(k => COVERAGE_NOTES[k] ? `
          <div class="aa-note">
            <p class="aa-note-eng"><span class="aa-sw" style="background:${k === 'loka' ? C.loka : C.mirofish}"></span>${esc(ENGINES[k].name)}</p>
            <p>${esc(COVERAGE_NOTES[k])}</p>
          </div>` : '').join('')}
      </div>
    </section>`;
}

// ── Measured: grouped horizontal bars, normalised per row ───────────────
function measured() {
  const rows = [...MEASURED].reverse(); // echarts category axis runs bottom-up
  const names = rows.map(m => `${m.metric}`);
  const norm = (m, k) => {
    const a = typeof m.loka === 'number' ? m.loka : null;
    const b = typeof m.mirofish === 'number' ? m.mirofish : null;
    const max = Math.max(a ?? 0, b ?? 0, 1);
    const v = m[k];
    return typeof v === 'number' ? (v / max) * 100 : 0;
  };
  const raw = (m, k) => typeof m[k] === 'number' ? m[k] : null;

  const series = ENG_KEYS.map(k => ({
    name: ENGINES[k].name, type: 'bar', barMaxWidth: 13, barGap: '18%',
    itemStyle: { color: k === 'loka' ? C.loka : C.mirofish, borderRadius: [0, 2, 2, 0] },
    data: rows.map(m => ({
      value: norm(m, k),
      itemStyle: raw(m, k) == null ? { color: '#f0f0f0' } : undefined,
      label: {
        show: true, position: 'right', distance: 6,
        color: raw(m, k) == null ? C.pend : '#2a2a2a',
        fontSize: 11, fontFamily: MONO,
        formatter: () => raw(m, k) == null ? '—' : `${raw(m, k)} ${m.unit}`,
      },
    })),
  }));

  const option = {
    grid: { left: 2, right: 96, top: 30, bottom: 4, containLabel: true },
    tooltip: { ...tip, formatter: (ps) => {
      const m = rows[ps[0].dataIndex];
      const line = (k) => `${ENGINES[k].name}: <b>${raw(m, k) == null ? 'not measured' : raw(m, k) + ' ' + m.unit}</b>`;
      return `${esc(m.metric)}<br/>${line('loka')}<br/>${line('mirofish')}`;
    } },
    legend: { top: 0, right: 0, itemWidth: 9, itemHeight: 9,
      textStyle: { color: C.mute, fontSize: 11, fontFamily: SANS } },
    xAxis: { type: 'value', max: 100, show: false },
    yAxis: {
      type: 'category', data: names,
      axisLabel: { ...axisLabel, fontSize: 12, color: '#2a2a2a', width: 168, overflow: 'break' },
      axisTick: { show: false }, axisLine: { show: false },
    },
    series,
  };

  const notes = MEASURED.filter(m => m.note).map(m =>
    `<p class="aa-m-note"><b>${esc(m.metric)}.</b> ${esc(m.note)}</p>`).join('');

  return `
    <section class="aa-sec" id="measured">
      ${secHead('Measured', 'Read off run logs and output artifacts. Bars are normalised to the larger value on each row; the printed figure is the raw one.', null, 'measured')}
      ${chart('aa-m-chart', 430, option)}
      <div class="aa-m-notes">${notes}</div>
    </section>`;
}

// Every generation behind the divergence claim, readable in place. The claim
// that one engine gave three answers is only as good as the three documents.
function runLinks(engKey) {
  const rows = REPORTS.filter(r => r.engine === engKey);
  if (rows.length < 2) return '';
  return `
    <div class="aa-runlinks">
      <p class="aa-runlinks-h">Read the generations</p>
      ${rows.map(r => `
        <button type="button" class="aa-runlink" data-report="${esc(r.id)}">
          <span class="aa-runlink-label">${esc(r.label)}</span>
          <span class="aa-runlink-sub">${esc(r.sub || '')}</span>
          <span class="aa-runlink-go">Read →</span>
        </button>`).join('')}
    </div>`;
}

// ── Reproducibility: slope chart of MiroFish coverage across 3 runs ──────
function reproBlock(engKey) {
  const d = REPRODUCIBILITY[engKey];
  const eng = ENGINES[engKey];
  if (!d || d.pending || !d.rows.length) {
    return `<div>
        <h3 class="aa-h3">${esc(eng.name)}</h3>
        <div class="aa-empty">${esc(d && d.pendingNote ? d.pendingNote : 'Not yet measured.')}</div>
      </div>`;
  }
  const head = d.runs.map(r =>
    `<th class="aa-eng">${esc(r.label)}<span class="aa-repro-meta">${esc(r.meta)}</span></th>`).join('');
  const rows = d.rows.map(r => `
    <tr><td>${esc(r.output)}</td>
      ${r.vals.map(v => `<td class="aa-rv${r.diverged ? ' diverge' : ''}">${esc(v)}</td>`).join('')}
    </tr>`).join('');

  // Slope of task-coverage hits across the three generations.
  const covRow = d.rows.find(r => /coverage/i.test(r.output) && r.vals.every(v => /\d/.test(v)));
  const hits = covRow ? covRow.vals.map(v => parseInt(String(v), 10)).filter(n => !Number.isNaN(n)) : [];
  const slope = hits.length === d.runs.length ? chart('aa-repro-chart', 260, {
    grid: { left: 2, right: 24, top: 28, bottom: 26, containLabel: true },
    tooltip: { ...tip, formatter: (ps) => `${ps[0].name}<br/>Deliverables hit: <b>${ps[0].value} of 13</b>` },
    xAxis: {
      type: 'category', data: d.runs.map(r => r.label), boundaryGap: false,
      axisLabel: { ...axisLabel, fontSize: 12, color: '#2a2a2a' },
      axisTick: { show: false }, axisLine: { lineStyle: { color: C.line } },
    },
    yAxis: {
      type: 'value', min: 0, max: 13, interval: 13,
      axisLabel: { ...axisLabel, formatter: (v) => `${v}` }, splitLine,
      name: 'deliverables hit', nameTextStyle: { color: C.faint, fontSize: 10.5, align: 'left' }, nameGap: 12,
    },
    series: [{
      type: 'line', data: hits, symbol: 'circle', symbolSize: 9, smooth: false,
      lineStyle: { color: C.c6, width: 2 }, itemStyle: { color: C.c6 },
      areaStyle: { color: 'rgba(235,53,104,0.07)' },
      label: { show: true, position: 'top', color: '#2a2a2a', fontSize: 12, fontFamily: MONO,
        formatter: (p) => `${p.value}/13` },
    }],
  }) : '';

  return `
    <div>
      <h3 class="aa-h3">${esc(eng.name)}</h3>
      ${d.keyFinding ? `<div class="aa-repro-hero"><p>${esc(d.keyFinding)}</p></div>` : ''}
      ${slope}
      ${runLinks(engKey)}
      <div class="aa-tbl-scroll">
        <table class="aa-tbl aa-repro-tbl">
          <thead><tr><th>Output</th>${head}</tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
    </div>`;
}

function reproducibility() {
  return `
    <section class="aa-sec" id="repro">
      ${secHead('Reproducibility', 'The same engine, the same prompt, the same evidence. Whether an engine returns the same answer twice is a property of the engine, not a matter of taste.', null, 'repro')}
      ${reproBlock('mirofish')}
      <div style="margin-top:34px">${reproBlock('loka')}</div>
    </section>`;
}

// ── Excerpts: aligned quotation pairs, one deliverable at a time ─────────
function exCol(engKey, d) {
  if (!d || !d.quote) {
    return `<div class="aa-ex-col aa-ex-col--${engKey}">
        <div class="aa-ex-top"><span class="aa-ex-eng">${esc(ENGINES[engKey].name)}</span></div>
        <p class="aa-ex-read aa-pend" style="border-top:0;padding-top:0">No excerpt recorded.</p>
      </div>`;
  }
  return `
    <div class="aa-ex-col aa-ex-col--${engKey}">
      <div class="aa-ex-top">
        <span class="aa-ex-eng">
          <span class="aa-sw" style="background:${engKey === 'loka' ? C.loka : C.mirofish}"></span>
          ${esc(ENGINES[engKey].name)}
        </span>
        ${d.status ? `<span class="aa-st aa-st--${d.status}">${esc(d.status)}</span>` : ''}
      </div>
      <p class="aa-ex-quote">${esc(d.quote)}</p>
      ${d.ref ? `<p class="aa-ex-ref">${esc(d.ref)}</p>` : ''}
      ${d.read ? `<p class="aa-ex-read">${esc(d.read)}</p>` : ''}
    </div>`;
}

function excerpts() {
  const items = EXCERPTS.map(x => `
    <div class="aa-ex">
      <div class="aa-ex-head">
        <span class="aa-ex-n">${String(x.n).padStart(2, '0')}</span>
        <span class="aa-ex-ask">${esc(x.ask)}</span>
      </div>
      <div class="aa-ex-cols">${ENG_KEYS.map(k => exCol(k, x[k])).join('')}</div>
    </div>`).join('');

  // The downloads live in the hero; here we only point back to them so the
  // section does not carry a second, competing copy of the same list.
  const reports = REPORTS.map(r => `
    <button type="button" class="aa-rep" data-report="${esc(r.id)}">
      <span class="aa-sw" style="background:${r.engine === 'loka' ? C.loka : C.mirofish}"></span>
      <span class="aa-rep-label">${esc(r.label)}</span>
      <span class="aa-rep-meta">${esc(r.meta)}</span>
      <span class="aa-rep-open">Read →</span>
    </button>`).join('');

  return `
    <section class="aa-sec" id="excerpts">
      ${secHead('Side by side', EXCERPTS_NOTE, 'verbatim', 'excerpts')}
      ${items}
      <p class="aa-reports-h">${esc(REPORTS_NOTE)} Both are downloadable as PDF from the top of this page.</p>
      <div class="aa-reports">${reports}</div>
    </section>`;
}

// ── Integrity: verdict tally chart + per-criterion evidence ─────────────
function intCol(engKey, d) {
  const eng = ENGINES[engKey];
  if (!d || !d.verdict || !d.evidence) {
    return `<div class="aa-int-col aa-int-col--${engKey}">
        <div class="aa-int-top"><span class="aa-int-eng">${esc(eng.name)}</span></div>
        <p class="aa-int-ev aa-pend">Not yet assessed.</p>
      </div>`;
  }
  return `
    <div class="aa-int-col aa-int-col--${engKey}">
      <div class="aa-int-top">
        <span class="aa-int-eng">${esc(eng.name)}</span>
        <span class="aa-vd aa-vd--${d.verdict}">${esc(d.verdict)}</span>
      </div>
      <p class="aa-int-ev">${esc(d.evidence)}</p>
      ${d.mechanism ? `<p class="aa-int-mech"><b>Mechanism.</b> ${esc(d.mechanism)}</p>` : ''}
    </div>`;
}

function integrity() {
  const tally = (k) => ['pass', 'partial', 'fail'].map(v =>
    INTEGRITY.filter(i => i[k] && i[k].verdict === v && i[k].evidence).length);
  const [lp, lpa, lf] = tally('loka');
  const [mp, mpa, mf] = tally('mirofish');

  const mk = (name, color, data) => ({
    name, type: 'bar', stack: 'x', barWidth: 22, data, itemStyle: { color },
    label: { show: true, color: '#fff', fontSize: 11, fontFamily: MONO, formatter: (p) => p.value || '' },
  });

  const option = {
    grid: { left: 2, right: 8, top: 6, bottom: 24, containLabel: true },
    tooltip: { ...tip, trigger: 'item', formatter: (p) => `${p.name} · ${p.seriesName}<br/><b>${p.value}</b>` },
    legend: { bottom: 0, itemWidth: 9, itemHeight: 9, itemGap: 18,
      textStyle: { color: C.mute, fontSize: 11, fontFamily: SANS } },
    xAxis: { type: 'value', show: false },
    yAxis: { type: 'category', data: [ENGINES.mirofish.short, ENGINES.loka.short],
      axisLabel: { ...axisLabel, fontSize: 12, color: C.ink },
      axisTick: { show: false }, axisLine: { show: false } },
    series: [mk('pass', C.hit, [mp, lp]), mk('partial', C.partial, [mpa, lpa]), mk('fail', C.miss, [mf, lf])],
  };

  const items = INTEGRITY.map(i => `
    <div class="aa-int">
      <h3 class="aa-h3">${esc(i.criterion)}</h3>
      <p class="aa-int-ask">${esc(i.ask)}</p>
      <div class="aa-int-cols">${ENG_KEYS.map(k => intCol(k, i[k])).join('')}</div>
    </div>`).join('');

  return `
    <section class="aa-sec" id="integrity">
      ${secHead('Output integrity', 'Judgement, not measurement. Every verdict carries the evidence it rests on; a verdict without evidence is not displayed.', null, 'integrity')}
      ${chart('aa-int-chart', 150, option)}
      ${items}
    </section>`;
}

// ── Reliability ───────────────────────────────────────────────────────────
function reliability() {
  const rank = { blocker: 0, major: 1, minor: 2 };
  const items = [...RELIABILITY]
    .sort((a, b) => (rank[a.severity] ?? 9) - (rank[b.severity] ?? 9))
    .map(r => `
      <div class="aa-rel-item aa-rel-item--${r.severity}">
        <span class="aa-sev aa-sev--${r.severity}">${esc(r.severity)}</span>
        <div>
          <p class="aa-rel-title">${esc(r.title)} <span class="aa-rel-sub">· ${esc(ENGINES[r.engine].name)}</span></p>
          <p class="aa-rel-detail">${esc(r.detail)}</p>
          ${r.cite ? `<p class="aa-rel-cite">${esc(r.cite)}</p>` : ''}
        </div>
      </div>`).join('');

  return `
    <section class="aa-sec" id="reliability">
      ${secHead('Run reliability', 'Defects encountered while producing the runs above, each with a reference that can be opened. No LokaWorld failures are listed because none were recorded — not because none occurred.', null, 'reliability')}
      <div class="aa-rel">${items}</div>
    </section>`;
}

// ── Verdict ───────────────────────────────────────────────────────────────
function verdict() {
  const paras = (VERDICT.paras || []).map(p => `
    <div class="aa-vd-para">
      <h3 class="aa-vd-h">${esc(p.h)}</h3>
      <p class="aa-vd-b">${esc(p.body)}</p>
    </div>`).join('');

  const body = VERDICT.headline
    ? `<p class="aa-vd-lead">${esc(VERDICT.headline)}</p>${paras}`
    : `<div class="aa-verdict-hold">
         <h3>No overall verdict yet</h3>
         <p>${esc(VERDICT.note)}</p>
       </div>`;
  return `
    <section class="aa-sec" id="verdict">
      ${secHead('Verdict', null, null, 'verdict')}
      ${body}
      <p class="aa-foot">
        Single-task evaluation with repeat runs per engine. Coverage and integrity are
        assessed against the 13 deliverables the prompt states explicitly. LokaWorld
        figures are drawn from its two Vancouver municipal-finance runs; MiroFish figures
        from two simulation runs and three report generations observed ${esc(TASK.asOf)}.
        Measured values come from run logs and output artifacts; scored values are
        judgements and carry their evidence inline.
      </p>
    </section>`;
}

// ── Report viewer ─────────────────────────────────────────────────────────
// One overlay, reused. Content is fetched on first open and cached by the
// loader, so re-opening is instant and nothing is bundled that isn't read.
function viewerMarkup() {
  return `
    <div class="aa-modal" id="aa-viewer" role="dialog" aria-modal="true" aria-label="Full report">
      <div class="aa-modal-box">
        <div class="aa-modal-bar">
          <span class="aa-modal-eng" id="aa-viewer-eng"></span>
          <div class="aa-modal-acts">
            <button type="button" class="aa-btn" data-viewer="pdf" id="aa-viewer-pdf">Download PDF</button>
            <button type="button" class="aa-btn" data-viewer="close">Close</button>
          </div>
        </div>
        <div class="aa-modal-body" id="aa-viewer-body"></div>
      </div>
    </div>`;
}

function docMarkup(doc) {
  const secs = (doc.sections || []).map(s => `
    <div class="aa-doc-sec">
      ${s.num ? `<span class="aa-doc-sec-n">Section ${esc(s.num)}</span>` : ''}
      <h3 class="aa-doc-sec-t">${esc(s.title || '')}</h3>
      <div class="aa-doc-b">${s.body || ''}</div>
    </div>`).join('');

  return `
    <article class="aa-doc">
      ${doc.note ? `<p class="aa-doc-note" data-noprint>${esc(doc.note)}</p>` : ''}
      <h2 class="aa-doc-title">${esc(doc.title || '')}</h2>
      ${doc.subtitle ? `<p class="aa-doc-sub">${esc(doc.subtitle)}</p>` : ''}
      ${doc.meta ? `<p class="aa-doc-meta">${esc(doc.meta)}</p>` : ''}
      ${doc.note ? `<p class="aa-doc-provenance">${esc(doc.note)}</p>` : ''}
      ${secs}
    </article>`;
}

// Download without opening the viewer: load the report, build its document
// node in a hidden stage, hand that node to the exporter, then discard it.
// The exporter mounts its own off-screen stage from whatever node it is given,
// so this never has to be on screen.
async function downloadReport(id, actEl, btnEl) {
  const entry = REPORTS.find(r => r.id === id);
  if (!entry) return;
  const prev = actEl ? actEl.textContent : null;
  if (btnEl) btnEl.disabled = true;
  if (actEl) actEl.textContent = 'Preparing…';

  let stage = null;
  try {
    const doc = await loadEngineReport(entry);
    stage = document.createElement('div');
    stage.style.cssText = 'position:fixed;left:0;top:0;width:794px;opacity:0;z-index:-1;pointer-events:none;';
    stage.innerHTML = docMarkup(doc);
    document.body.appendChild(stage);
    const node = stage.querySelector('.aa-doc');
    if (actEl) actEl.textContent = 'Generating PDF…';
    await downloadElementAsPdf({
      sourceEl: node,
      title: `${entry.label} — ${entry.sub || ''}`.trim(),
      stripSelectors: ['[data-noprint]'],
    });
  } catch (err) {
    if (actEl) actEl.textContent = 'Export failed';
    console.warn('engine-benchmark PDF export failed', err);
    // Leave the failure visible briefly rather than snapping back to idle.
    await new Promise(r => setTimeout(r, 1600));
  } finally {
    if (stage) stage.remove();
    if (actEl) actEl.textContent = prev || 'PDF ↓';
    if (btnEl) btnEl.disabled = false;
  }
}

function wireViewer(el) {
  const modal = el.querySelector('#aa-viewer');
  const body = el.querySelector('#aa-viewer-body');
  const engLbl = el.querySelector('#aa-viewer-eng');
  const pdfBtn = el.querySelector('#aa-viewer-pdf');
  if (!modal || !body) return;

  let current = null;

  const close = () => {
    modal.classList.remove('is-open');
    document.body.style.overflow = '';
  };

  const open = async (id) => {
    const entry = REPORTS.find(r => r.id === id);
    if (!entry) return;
    current = entry;
    engLbl.innerHTML =
      `<span class="aa-sw" style="background:${entry.engine === 'loka' ? C.loka : C.mirofish}"></span>${esc(ENGINES[entry.engine].name)}`;
    body.innerHTML = '<p class="aa-doc-load">Loading report…</p>';
    modal.classList.add('is-open');
    modal.scrollTop = 0;
    document.body.style.overflow = 'hidden';
    try {
      const doc = await loadEngineReport(entry);
      // A second click while this one was in flight wins.
      if (current !== entry) return;
      body.innerHTML = docMarkup(doc);
    } catch (err) {
      body.innerHTML = `<p class="aa-doc-err">Could not load this report: ${esc(err && err.message)}</p>`;
    }
  };

  el.addEventListener('click', (e) => {
    // The PDF button sits inside a card that also opens the reader — matching
    // it first is what keeps the outer handler from firing too.
    const dl = e.target.closest('[data-dl]');
    if (dl) {
      e.stopPropagation();
      downloadReport(dl.dataset.dl, dl.querySelector('[data-dl-act]'), dl);
      return;
    }
    const rep = e.target.closest('[data-report]');
    if (rep) { open(rep.dataset.report); return; }
    const act = e.target.closest('[data-viewer]');
    if (!act) return;
    if (act.dataset.viewer === 'close') { close(); return; }
    if (act.dataset.viewer === 'pdf') {
      const doc = body.querySelector('.aa-doc');
      if (!doc || !current) return;
      // Reuses the #report screen's page-sliced exporter: one html2canvas pass
      // per page, so CJK renders through the browser and long reports do not
      // blow the max-canvas limit.
      downloadElementAsPdf({
        sourceEl: doc,
        title: current.label,
        // The viewer note is our annotation, not part of the artifact.
        stripSelectors: ['[data-noprint]'],
        labelEl: pdfBtn,
        restoreLabel: 'Download PDF',
      });
    }
  });

  // The hero cards are divs with a button role, so they need their own keys.
  el.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const card = e.target.closest('.aa-dlcard[data-report]');
    if (!card) return;
    e.preventDefault();
    open(card.dataset.report);
  });

  // Backdrop click closes; clicks inside the panel must not.
  modal.addEventListener('click', (e) => { if (e.target === modal) close(); });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && modal.classList.contains('is-open')) close();
  });
}

// ── Factory ───────────────────────────────────────────────────────────────
export function createEngineBenchmark({ onHome, onStart } = {}) {
  charts.length = 0;

  const el = document.createElement('div');
  // `screen` puts it under the router's display:none/.active toggle, exactly
  // like every other screen — without it the element is never hidden and
  // stacks at the bottom of every page (e.g. under #benchmark). `aa` scopes
  // all the engine-benchmark styling. Charts still lazily init via the
  // IntersectionObserver below once .active makes the node visible.
  el.className = 'screen aa';
  const main = `
    ${highlights()}
    ${parity()}
    ${headToHead()}
    ${coverage()}
    ${measured()}
    ${reproducibility()}
    ${excerpts()}
    ${integrity()}
    ${reliability()}
    ${verdict()}`;

  el.innerHTML = `
    ${hero()}
    <div class="aa-body">
      ${toc()}
      <main>${main}</main>
    </div>
    ${viewerMarkup()}`;

  wireViewer(el);

  el.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-act]');
    if (btn) {
      if (btn.dataset.act === 'home' && typeof onHome === 'function') onHome();
      if (btn.dataset.act === 'start' && typeof onStart === 'function') onStart();
      return;
    }
    // Site nav from the page's own bar: Use Cases / Research land on the
    // landing sections; Benchmark opens the hub. Global events; main.js routes.
    const nav = e.target.closest('[data-nav]');
    if (nav) {
      const which = nav.dataset.nav;
      if (which === 'benchmark') window.dispatchEvent(new CustomEvent('loka:open-benchmark'));
      else window.dispatchEvent(new CustomEvent('loka:go-section', { detail: { section: which } }));
      return;
    }
    const link = e.target.closest('[data-toc]');
    if (link) {
      e.preventDefault();
      const t = el.querySelector(`#${link.dataset.toc}`);
      if (t) t.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  });

  // ── Charts: build on first activation, keep sized on resize ────────────
  const instances = [];
  let built = false;
  let waits = 0;
  el._activate = () => {
    if (built) return;
    // Only build once the node actually has layout — otherwise echarts
    // measures 0×0 and renders nothing. Bounded retry: if the screen is still
    // hidden after ~2s of frames, stop and wait for the next activate call
    // rather than spinning rAF forever.
    if (!el.clientWidth) {
      if (waits++ < 120) requestAnimationFrame(el._activate);
      return;
    }
    waits = 0;
    built = true;
    charts.forEach(({ id, option }) => {
      const node = el.querySelector(`#${id}`);
      if (!node) return;
      const inst = echarts.init(node, null, { renderer: 'canvas' });
      inst.setOption(option);
      instances.push(inst);
    });
  };
  el._resize = () => instances.forEach(i => i.resize());
  window.addEventListener('resize', el._resize);

  // The router toggles display, so an IntersectionObserver is the reliable
  // signal that this screen became visible.
  if (typeof IntersectionObserver === 'function') {
    const io = new IntersectionObserver((entries) => {
      if (entries.some(en => en.isIntersecting)) { el._activate(); el._resize(); }
    }, { threshold: 0.01 });
    io.observe(el);
  } else {
    requestAnimationFrame(el._activate);
  }

  // ── TOC active state ──────────────────────────────────────────────────
  const links = [...el.querySelectorAll('[data-toc]')];
  const targets = SECTIONS.map(s => el.querySelector(`#${s.id}`)).filter(Boolean);
  if (typeof IntersectionObserver === 'function' && targets.length) {
    const spy = new IntersectionObserver((entries) => {
      entries.forEach(en => {
        if (!en.isIntersecting) return;
        links.forEach(a => a.classList.toggle('is-active', a.dataset.toc === en.target.id));
      });
    }, { rootMargin: '-15% 0px -70% 0px', threshold: 0 });
    targets.forEach(t => spy.observe(t));
  }
  if (links[0]) links[0].classList.add('is-active');

  return el;
}

export default createEngineBenchmark;
