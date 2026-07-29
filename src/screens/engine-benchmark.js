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
  MEASURED, REPRODUCIBILITY, INTEGRITY, RELIABILITY, VERDICT,
} from '../data/engine_benchmark.js';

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
  { id: 'parity',      label: 'Test parity' },
  { id: 'head-to-head',label: 'Head-to-head' },
  { id: 'coverage',    label: 'Task coverage' },
  { id: 'measured',    label: 'Measured' },
  { id: 'repro',       label: 'Reproducibility' },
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
    <div class="aa-hero"><div class="aa-hero-inner">
      <div class="aa-bar">
        <button class="aa-brand" data-act="home">LokaWorld</button>
        <div class="aa-bar-actions">
          <button class="aa-btn" data-act="home">Back to home</button>
          <button class="aa-btn aa-btn--solid" data-act="start">Run your own scenario</button>
        </div>
      </div>
      <div class="aa-eyebrow">${esc(TASK.eyebrow)}</div>
      <h1 class="aa-h1">${esc(ENGINES.loka.name)} <span class="aa-vs">vs.</span> ${esc(ENGINES.mirofish.name)}</h1>
      <p class="aa-lede">${esc(TASK.subtitle)}</p>
      <div class="aa-chips">${chips}</div>
      <details class="aa-details">
        <summary>The prompt, verbatim — submitted unchanged to both engines</summary>
        <p>${esc(TASK.prompt)}</p>
      </details>
    </div></div>`;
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

const secHead = (title, note, kind) => `
  <div class="aa-sec-head">
    <h2 class="aa-h2">${esc(title)}${kind ? `<span class="aa-kind${kind === 'scored' ? ' aa-kind--scored' : ''}">${esc(kind)}</span>` : ''}</h2>
    ${note ? `<p class="aa-h2-note">${esc(note)}</p>` : ''}
  </div>`;

// ── Highlights: swatch + serif title + two-bar chart ─────────────────────
function highlights() {
  const cards = HIGHLIGHTS.map((h, i) => {
    const accent = HL_COLORS[i % HL_COLORS.length];
    const vals = ENG_KEYS.map(k => (h[k] && !h[k].pending && h[k].value != null) ? h[k].value : null);
    const of = ENG_KEYS.map(k => (h[k] && h[k].of) || 0);
    const max = Math.max(...of, ...vals.filter(v => v != null), 1);

    const bars = ENG_KEYS.map((k, j) => ({
      value: vals[j] == null ? 0 : vals[j],
      itemStyle: {
        color: vals[j] == null ? C.pend : (k === 'loka' ? accent : C.mirofish),
        borderRadius: [3, 3, 0, 0],
      },
      label: {
        show: true, position: 'top', color: vals[j] == null ? C.pend : '#1a1a1a',
        fontSize: 12, fontFamily: MONO,
        formatter: () => vals[j] == null ? '—' : String(vals[j]),
      },
    }));

    const option = {
      grid: { left: 2, right: 2, top: 24, bottom: 20, containLabel: true },
      tooltip: { ...tip, formatter: (ps) => {
        const p = ps[0];
        const v = vals[p.dataIndex];
        return `${ENGINES[ENG_KEYS[p.dataIndex]].name}<br/><b>${v == null ? 'not measured' : v + (of[p.dataIndex] ? ' / ' + of[p.dataIndex] : '')}</b>`;
      } },
      xAxis: {
        type: 'category', data: ENG_KEYS.map(k => ENGINES[k].short),
        axisLabel: { ...axisLabel, fontSize: 11, color: C.mute },
        axisTick: { show: false }, axisLine: { lineStyle: { color: C.line } },
      },
      yAxis: { type: 'value', max, show: false, splitLine },
      series: [{ type: 'bar', barWidth: '44%', data: bars, silent: false }],
    };

    const legend = ENG_KEYS.map((k, j) => `
      <span class="aa-hl-leg">
        <i style="background:${vals[j] == null ? C.pend : (k === 'loka' ? accent : C.mirofish)}"></i>
        ${esc(ENGINES[k].short)} · ${(h[k] && h[k].label) ? `<span${vals[j] == null ? ' class="aa-pend"' : ''}>${esc(h[k].label)}</span>` : ''}
      </span>`).join('');

    return `
      <div class="aa-card">
        <div class="aa-hl-top">
          <span class="aa-sw" style="background:${accent}"></span>
          <p class="aa-hl-title">${esc(h.title)}</p>
        </div>
        <p class="aa-hl-note">${esc(h.note)}</p>
        ${chart('aa-hl-chart', 132, option)}
        <div class="aa-hl-legend">${legend}</div>
      </div>`;
  }).join('');

  return `
    <section class="aa-sec" id="highlights">
      ${secHead('Highlights', 'Four summary measures. Every figure is sourced in the sections that follow.')}
      <div class="aa-grid aa-grid--4">${cards}</div>
    </section>`;
}

// ── Parity ────────────────────────────────────────────────────────────────
function parity() {
  return `
    <section class="aa-sec" id="parity">
      ${secHead('Test parity', 'What was held identical, and what could not be. The asymmetries are stated here rather than left to be discovered.')}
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
      ${secHead('Head-to-head', 'Every measured row on one surface, with a plain-language read of each comparison.')}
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
      ${secHead('Task coverage', 'The 13 deliverables the prompt states explicitly, scored on the same ruler for both engines.', 'checklist')}
      ${chart('aa-cov-chart', 92, option)}
      <div class="aa-tbl-scroll">
        <table class="aa-tbl">
          <thead><tr>
            <th class="aa-num">#</th><th>Deliverable</th>
            <th class="aa-eng">${esc(ENGINES.loka.short)}</th>
            <th class="aa-eng">${esc(ENGINES.mirofish.short)}<span class="aa-repro-meta">run 3 · trace = runs 1→3</span></th>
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
      ${secHead('Measured', 'Read off run logs and output artifacts. Bars are normalised to the larger value on each row; the printed figure is the raw one.', 'no judgement')}
      ${chart('aa-m-chart', 430, option)}
      <div class="aa-m-notes">${notes}</div>
    </section>`;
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
      ${secHead('Reproducibility', 'The same engine, the same prompt, the same evidence. Whether an engine returns the same answer twice is a property of the engine, not a matter of taste.', 'same input')}
      ${reproBlock('mirofish')}
      <div style="margin-top:34px">${reproBlock('loka')}</div>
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
      ${secHead('Output integrity', 'Judgement, not measurement. Every verdict carries the evidence it rests on; a verdict without evidence is not displayed.', 'scored')}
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
      ${secHead('Run reliability', 'Defects encountered while producing the runs above, each with a reference that can be opened. No LokaWorld failures are listed because none were recorded — not because none occurred.', 'observed')}
      <div class="aa-rel">${items}</div>
    </section>`;
}

// ── Verdict ───────────────────────────────────────────────────────────────
function verdict() {
  const body = VERDICT.headline
    ? `<p class="aa-int-ev">${esc(VERDICT.headline)}</p>`
    : `<div class="aa-verdict-hold">
         <h3>No overall verdict yet</h3>
         <p>${esc(VERDICT.note)}</p>
       </div>`;
  return `
    <section class="aa-sec" id="verdict">
      ${secHead('Verdict')}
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

// ── Factory ───────────────────────────────────────────────────────────────
export function createEngineBenchmark({ onHome, onStart } = {}) {
  charts.length = 0;

  const el = document.createElement('div');
  el.className = 'aa';
  const main = `
    ${highlights()}
    ${parity()}
    ${headToHead()}
    ${coverage()}
    ${measured()}
    ${reproducibility()}
    ${integrity()}
    ${reliability()}
    ${verdict()}`;

  el.innerHTML = `
    ${hero()}
    <div class="aa-body">
      ${toc()}
      <main>${main}</main>
    </div>`;

  el.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-act]');
    if (btn) {
      if (btn.dataset.act === 'home' && typeof onHome === 'function') onHome();
      if (btn.dataset.act === 'start' && typeof onStart === 'function') onStart();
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
