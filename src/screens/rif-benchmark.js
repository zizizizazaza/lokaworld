// Benchmark 02 — federal workforce reductions. Three predictors against a
// reference column.
//
// A separate screen rather than a mode of engine-benchmark.js: that file
// hardcodes two engines throughout, and generalising it would put the working
// Vancouver page at risk for no gain. Both share styles/engine-benchmark.css,
// so the two read as one family.
//
// The one structural difference worth stating: `Actual` is drawn as a baseline
// (echarts markLine), never as a fourth bar. Four bars read as four entrants;
// a line reads as a ruler, and the distance from it is the finding. The
// reference page this visual language comes from has no equivalent, because a
// model-intelligence index has no external truth to plot against.
//
// createRifBenchmark({ onHome, onStart }) → HTMLElement

import '../styles/engine-benchmark.css';
import '../styles/rif-benchmark.css';
import * as echarts from 'echarts/core';
import { BarChart, LineChart } from 'echarts/charts';
import {
  GridComponent, TooltipComponent, MarkLineComponent, MarkAreaComponent, LegendComponent,
} from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import {
  TASK, COLUMNS, HEADLINES, MEASURED, INTEGRITY, RELIABILITY,
  VERDICT, SOURCES, ARTIFACTS, ARTIFACTS_NOTE, PRIMER, METHODS,
  ASYMMETRIES, NULLS, TRAJECTORY,
} from '../data/rif_benchmark.js';

echarts.use([
  BarChart, LineChart, GridComponent, TooltipComponent,
  MarkLineComponent, MarkAreaComponent, LegendComponent, CanvasRenderer,
]);

const esc = (s) => String(s == null ? '' : s)
  .replace(/&(?!(?:amp|lt|gt|quot|#\d+);)/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

const C = {
  loka: '#7f4bf3', mirofish: '#1f1f1f', remi: '#cc785c', actual: '#2f7d4f',
  mute: '#5f5f5f', faint: '#949494', line: '#d9d9d9', soft: '#ececec',
  pass: '#2f7d4f', partial: '#b8860b', fail: '#b03636', pend: '#c4c4c4',
};
const SANS = "suisseIntl, Inter, ui-sans-serif, system-ui, sans-serif";
const MONO = "ui-monospace, 'JetBrains Mono', Menlo, monospace";

const ENGINES = COLUMNS.filter(c => c.kind === 'engine');
const ENG_KEYS = ENGINES.map(c => c.key);
const REF = COLUMNS.find(c => c.kind === 'reference');
const col = (k) => COLUMNS.find(c => c.key === k) || {};

const SECTIONS = [
  { id: 'primer',      label: 'How to read this' },
  { id: 'headlines',   label: 'The numbers' },
  { id: 'trajectory',  label: 'The ratio over time' },
  { id: 'nulls',       label: 'Better than a guess?' },
  { id: 'methods',     label: 'Two ways to model it' },
  { id: 'measured',    label: 'Measured' },
  { id: 'integrity',   label: 'Output integrity' },
  { id: 'reliability', label: 'Run reliability' },
  { id: 'sources',     label: 'Reference sources' },
  { id: 'verdict',     label: 'Verdict' },
];

const BY = {
  primer:        { text: 'Written by Claude · not a finding' },
  headlines:     { text: 'Compiled by Claude' },
  trajectory:    { text: 'Observed data · compiled by Claude' },
  nulls:         { text: 'Constructed by Claude · not forecasts' },
  methods:       { text: 'Compiled by Claude' },
  measured:      { text: 'Run logs · compiled by Claude' },
  integrity:     { text: 'Scored by Claude', judged: true },
  reliability:   { text: 'Observed · compiled by Claude' },
  sources:       { text: 'Public data · not scored' },
  verdict:       { text: 'Written by Claude', judged: true },
};

const CLAUDE_MARK =
  `<img class="aa-by-ico" src="${import.meta.env.BASE_URL}claude-color.svg" alt="" aria-hidden="true" width="14" height="14">`;

const byBadge = (id) => {
  const b = BY[id];
  if (!b) return '';
  return `<span class="aa-by" title="${b.judged
    ? 'A judgement made by Claude, not a measurement. Every verdict carries the evidence it rests on.'
    : 'Assembled by Claude from run logs, published output and public data.'}">${CLAUDE_MARK}<span>${esc(b.text)}</span></span>`;
};

const secHead = (title, note, id) => `
  <div class="aa-sec-head">
    <div class="aa-sec-top">
      <h2 class="aa-h2">${esc(title)}</h2>
      ${byBadge(id)}
    </div>
    ${note ? `<p class="aa-h2-note">${esc(note)}</p>` : ''}
  </div>`;

// Charts register here and instantiate on activate — the screen may be built
// while display:none, where echarts measures zero width.
const charts = [];
const chart = (cls, height, option) => {
  const id = `rifch${charts.length}`;
  charts.push({ id, option });
  return `<div class="${cls}" id="${id}" style="height:${height}px"></div>`;
};

// ── Hero ──────────────────────────────────────────────────────────────────
function hero() {
  const chips = [
    `<span class="aa-chip">Forecast date · <strong>${esc(TASK.forecastDate)}</strong></span>`,
    `<span class="aa-chip">Checked · <strong>${esc(TASK.asOf)}</strong></span>`,
    `<span class="aa-chip">Predictors · <strong>${ENGINES.length}</strong></span>`,
    `<span class="aa-chip">Reference · <strong>observed data</strong></span>`,
  ].join('');

  const a = TASK.assessment;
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
          <div class="aa-eyebrow">${esc(TASK.eyebrow)}</div>
          <h1 class="aa-h1">${esc(TASK.question)}</h1>
          <p class="aa-lede">${esc(TASK.subtitle)}</p>
          <div class="aa-chips">${chips}</div>
          ${a ? `
          <div class="aa-assess">
            <img class="aa-assess-ico" src="${import.meta.env.BASE_URL}claude-color.svg" alt="" aria-hidden="true" width="17" height="17">
            <p class="aa-assess-body">
              <span class="aa-assess-model">${esc(a.model)}</span>${esc(a.line)}
              <span class="aa-assess-guard">${esc(a.guard)}</span>
            </p>
          </div>` : ''}
          <details class="aa-details">
            <summary>The prompt, verbatim — submitted unchanged to both engines</summary>
            <p>${esc(TASK.prompt)}</p>
          </details>
        </div>
        ${artifactRow()}
      </div>
    </div></div>`;
}

// The three documents, in the hero's right rail — the same slot the Vancouver
// page uses. An earlier version put them in a row underneath, which left the
// space beside a five-line H1 empty and pushed the hero taller. Stacked one per
// row here rather than two-up: three cards need the full rail width for their
// preview text to be legible.
function artifactRow() {
  const base = import.meta.env.BASE_URL;
  // One anchor per card, and the action is a span inside it. An earlier version
  // nested an <a> for the action inside the card's own <a>; nested anchors are
  // invalid, so the browser hoisted the inner one out of the card and the links
  // scattered across the hero.
  const cards = ARTIFACTS.map(a => {
    const p = a.preview || {};
    const lines = (p.lines || []).map(l => `<p class="aa-dlcard-fl">${esc(l)}</p>`).join('');
    return `
      <a class="aa-dlcard rif-art rif-art--${a.engine}"
         href="${base}${esc(a.path)}" target="_blank" rel="noopener"
         title="Open ${esc(a.label)} — ${esc(a.sub)}">
        <span class="aa-dlcard-face">
          ${p.title ? `<p class="aa-dlcard-ft">${esc(p.title)}</p>` : ''}
          <span class="aa-dlcard-rule"></span>
          ${lines}
          <span class="aa-dlcard-badge">PDF</span>
        </span>
        <span class="aa-dlcard-meta">
          <span class="aa-dlcard-eng">
            <span class="aa-sw" style="background:${C[col(a.engine).colour]}"></span>
            ${esc(a.label)}
          </span>
          <span class="aa-dlcard-sub">${esc(a.sub)}</span>
          <span class="rif-art-act">Open PDF ↗</span>
        </span>
      </a>`;
  }).join('');

  return `
    <div class="aa-dl rif-artifacts">
      <p class="aa-dl-h">The three documents</p>
      <div class="rif-art-grid">${cards}</div>
      <p class="aa-dl-foot">${esc(ARTIFACTS_NOTE)}</p>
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

// ── Primer ────────────────────────────────────────────────────────────────
// Before any figure. The page previously assumed a reader already knew what a
// spillover ratio was, which meant only the people who built it could read it.
function primer() {
  const terms = PRIMER.terms.map(t => `
    <div class="rif-term">
      <p class="rif-term-h">${esc(t.term)}</p>
      <p class="rif-term-b">${esc(t.body)}</p>
    </div>`).join('');

  const metrics = PRIMER.metrics.map(m => `
    <div class="rif-metric-card">
      <p class="rif-metric-h">${esc(m.metric)}</p>
      <p class="rif-metric-plain">${esc(m.plain)}</p>
      <p class="rif-metric-eg"><span>Worked example</span>${esc(m.example)}</p>
      ${m.why ? `<p class="rif-metric-why"><span>Why it is defined this way</span>${esc(m.why)}</p>` : ''}
    </div>`).join('');

  return `
    <section class="aa-sec" id="primer">
      ${secHead('How to read this', 'Vocabulary only. Skip it if the terms are familiar.', 'primer')}
      <div class="rif-terms">${terms}</div>
      <div class="rif-metrics">${metrics}</div>
    </section>`;
}

// ── Method comparison ─────────────────────────────────────────────────────
// Not which forecast won, but why two methods disagree by a factor of four.
function methods() {
  const rows = METHODS.rows.map(r => `
    <div class="rif-mth">
      <p class="rif-mth-axis">${esc(r.axis)}</p>
      <div class="rif-mth-cols">
        <div class="rif-mth-col">
          <p class="rif-mth-eng"><span class="aa-sw" style="background:${C.remi}"></span>REMI</p>
          <p class="rif-mth-b">${esc(r.remi)}</p>
        </div>
        <div class="rif-mth-col">
          <p class="rif-mth-eng"><span class="aa-sw" style="background:${C.loka}"></span>LokaWorld</p>
          <p class="rif-mth-b">${esc(r.loka)}</p>
        </div>
      </div>
      <p class="rif-mth-read">${esc(r.read)}</p>
    </div>`).join('');

  return `
    <section class="aa-sec" id="methods">
      ${secHead('Two ways to model the same shock', METHODS.note, 'methods')}
      ${rows}
    </section>`;
}

// ── The four headline numbers ─────────────────────────────────────────────
function headlineCard(h) {
  // Every predictor is plotted, and a declined answer plots as 0 — a product
  // decision, taken knowingly: it keeps all three columns present in every
  // chart. The note under each chart still records that the engine gave no
  // figure, so the 0 is not the only account a reader gets.
  const vals = ENG_KEYS.map(k => (h[k] && h[k].value != null) ? h[k].value : 0);
  const ref = h.actual && h.actual.value != null ? h.actual.value : null;
  const scale = Math.max(...vals, ref == null ? 0 : ref, 0.001) * 1.2;

  // Bars: the predictors, then the reference last if observation settles the
  // row. The dashed markLine it replaces was rotated into the plot area by
  // echarts and sat on top of the bars. As a bar it reads cleanly; its role
  // stays clear from the axis label, the strip above and the hero legend.
  // `comparable: false` means the engine answered, but answered a narrower or
  // differently-scoped quantity than the reference measures. It plots in the
  // engine's own colour like any other answer — the scope is stated in the
  // card's closing line and in the tooltip, not carried by the bar's styling,
  // which was reading as a downgrade rather than as a note.
  const series = ENG_KEYS.map((k, i) => ({
    key: k, value: vals[i],
    band: (h[k] && h[k].value != null) ? h[k].band : '0',
    colour: C[col(k).colour], name: col(k).short, isRef: false,
    declined: !(h[k] && h[k].value != null),
    basis: !!(h[k] && h[k].value != null && h[k].comparable === false),
  }));
  if (ref != null) {
    series.push({
      key: 'actual', value: ref, band: h.actual.band, colour: C.actual,
      name: REF.name, isRef: true,
    });
  }

  // Largest value on top, declined/0 at the bottom, so the bars descend cleanly
  // instead of alternating long/short. Declined engines sort by their real 0
  // (not the display stub), so they always sink to the bottom.
  series.sort((a, b) => (b.value || 0) - (a.value || 0));

  const bars = series.map(s => ({
    // A declined engine plots a thin stub (not literal 0) so it stays visibly
    // present as a bar; the label still reads "0 · no answer given".
    value: s.declined ? scale * 0.02 : s.value,
    itemStyle: {
      // Fade the BAR via an rgba fill, not itemStyle.opacity — opacity dims the
      // data label too (that's why "0.84" and the "0" label looked washed out).
      // Reference = faint green fill + solid green edge; declined = faint ink.
      color: s.isRef ? 'rgba(47,125,79,0.16)' : (s.declined ? 'rgba(31,31,31,0.40)' : s.colour),
      borderRadius: [0, 3, 3, 0],
      borderColor: s.isRef ? C.actual : 'transparent',
      borderWidth: s.isRef ? 1.5 : 0,
    },
    label: {
      show: true, position: 'right', distance: 8,
      color: '#1a1a1a', opacity: 1,
      fontWeight: s.isRef ? 600 : 400,
      fontSize: 12, fontFamily: MONO,
      // A 0 that came from a refusal says so, so the bar and the label do not
      // together imply a forecast of zero.
      formatter: () => (s.declined ? '0  · no answer given' : (s.band || String(s.value))),
    },
  }));

  const axisNames = series.map(s => s.name);

  const option = {
    grid: { left: 4, right: 92, top: 12, bottom: 6, containLabel: true },
    tooltip: {
      trigger: 'item', backgroundColor: '#fff', borderColor: C.line, borderWidth: 1,
      textStyle: { color: '#1a1a1a', fontSize: 12, fontFamily: SANS },
      extraCssText: 'box-shadow:none;border-radius:6px;max-width:280px;white-space:normal;',
      formatter: (p) => {
        const s = series[p.dataIndex];
        const d = s.isRef ? (h.actual || {}) : (h[s.key] || {});
        const tag = s.isRef ? ' <span style="color:#2f7d4f">observed</span>' : '';
        if (s.declined) {
          return `<b>${esc(col(s.key).name)}</b> · plotted at 0<br/>`
            + `<span style="color:#777">${esc(d.note || 'gave no figure for this row')}</span>`;
        }
        return `<b>${esc(col(s.key).name || s.name)}</b>${tag} · ${esc(d.band || s.value)}`
          + (s.basis ? `<br/><span style="color:#7f4bf3">${esc(d.scope || 'a differently-scoped quantity')}</span>` : '')
          + (d.derivation ? `<br/><span style="color:#777">${esc(d.derivation)}</span>` : '');
      },
    },
    xAxis: {
      type: 'value', max: scale, splitLine: { lineStyle: { color: C.soft, type: 'dashed' } },
      axisLabel: { color: C.faint, fontSize: 10, fontFamily: SANS },
    },
    yAxis: {
      type: 'category', data: axisNames, inverse: true,
      axisLabel: {
        fontSize: 12, fontFamily: SANS,
        color: (v) => (v === REF.name ? C.actual : '#33332f'),
        fontWeight: (v) => (v === REF.name ? 600 : 400),
      },
      axisTick: { show: false }, axisLine: { lineStyle: { color: C.line } },
    },
    series: [{ type: 'bar', barWidth: 15, data: bars }],
  };

  // Height follows the number of bars rather than a fixed 118px. At the old
  // fixed height four bars shared a ~17px category band against a 15px bar,
  // so they nearly touched; 32px a row leaves a bar-width of air between them.
  // Rows observation cannot settle carry three bars and stay correspondingly
  // shorter — the card's "read" footer is what lines up across the grid, not
  // the plot.
  const chartH = series.length * 32 + 40;

  // Full-width strip under the heading rather than a chip beside it — the
  // labels are sentences, and a fixed-width chip overflowed the card.
  const settled = h.settled === true
    ? `<p class="rif-settle is-yes"><b>Observation settles this row.</b> The Actual bar below is what happened.</p>`
    : h.settled === 'pending'
    ? `<p class="rif-settle is-pend"><b>Observation will settle this row — the figure is not published yet.</b> ${esc(h.settledNote || '')}</p>`
    : `<p class="rif-settle is-no"><b>No observation can settle this row.</b> ${esc(h.settledNote || '')}</p>`;

  // How the reference figure was arrived at, and the link that settles it.
  // The value itself is in the chart now, so this strip carries provenance
  // rather than repeating the number.
  const refStrip = (() => {
    const a = h.actual || {};
    const src = a.href
      ? `<a class="rif-ref-src" href="${esc(a.href)}" target="_blank" rel="noopener">${esc(a.org || 'source')} ↗</a>`
      : '';
    if (a.value != null) {
      return `<div class="rif-ref">
        <span class="rif-ref-name">Observed</span>
        ${a.asOf ? `<span class="rif-ref-as">${esc(a.asOf)}</span>` : ''}
        ${src}
        ${a.derivation ? `<span class="rif-ref-der">${esc(a.derivation)}</span>` : ''}
      </div>`;
    }
    return `<div class="rif-ref rif-ref--pend">
      <span class="rif-ref-name">Observed</span>
      ${src}
      <span class="rif-ref-der">${esc(a.note || 'pending')}</span>
    </div>`;
  })();

  // Any predictor that gave no figure gets a stated reason on the card. Left
  // to a tooltip, an empty row reads as missing data rather than as a refusal
  // — which is the finding.
  const noAnswers = ENG_KEYS
    .filter((k, i) => vals[i] == null)
    .map(k => {
      const d = h[k] || {};
      const said = d.band ? ` It said only "${d.band}".` : '';
      return `<li><b>${esc(col(k).name)}</b> gave no figure. ${esc(d.note || '')}${said}</li>`;
    }).join('');

  return `
    <div class="rif-card">
      <p class="rif-card-label">${esc(h.label)}</p>
      <p class="rif-card-sub">${esc(h.sub)}</p>
      ${settled}
      ${refStrip}
      ${chart('rif-chart', chartH, option)}
      ${noAnswers ? `<ul class="rif-card-none">${noAnswers}</ul>` : ''}
      ${h.read ? `<p class="rif-card-read">${esc(h.read)}</p>` : ''}
    </div>`;
}

// Stated above the first figure, not in a footnote. Both of these argue against
// the page's own result, which is why they go first rather than last.
function asymmetries() {
  return `
    <div class="rif-asym">
      <p class="rif-asym-h">Two things that could not be made equal</p>
      ${ASYMMETRIES.map(a => `
        <div class="rif-asym-item">
          <p class="rif-asym-axis">${esc(a.axis)}</p>
          <p class="rif-asym-detail">${esc(a.detail)}</p>
        </div>`).join('')}
    </div>`;
}

function headlines() {
  return `
    <section class="aa-sec" id="headlines">
      ${secHead('The numbers', 'Four figures asked for, two that observation can settle. The faint green bar is what happened.', 'headlines')}
      ${asymmetries()}
      <div class="rif-cards">${HEADLINES.map(headlineCard).join('')}</div>
    </section>`;
}

// ── Null baselines ────────────────────────────────────────────────────────
// Every predictor against the cheapest possible answers, as a column chart in
// the reference page's idiom: one bar per entrant, best on the left, the value
// printed above the bar and no y-axis. Bar height is absolute error, so short
// is good — which is why the subtitle says so, and why the nulls are grey. If a
// grey bar is shorter than a coloured one, the coloured one bought nothing.
function nullBaselines() {
  const fmt = (v, unit) => (unit === '%' ? `${v}%` : String(v));

  const cards = NULLS.rows.map(r => {
    const h = HEADLINES.find(x => x.key === r.key) || {};
    const obs = (h.actual && h.actual.value != null) ? h.actual.value : r.observed;

    const preds = scoreable(h).map(k => ({
      name: col(k).name, full: col(k).name, colour: C[col(k).colour],
      value: h[k].value, shown: h[k].band || String(h[k].value), isNull: false,
    }));
    const ns = r.nulls.map(n => ({
      name: n.label, full: n.label, colour: C.pend,
      value: n.value, shown: fmt(n.value, r.unit), isNull: true, why: n.why,
    }));

    const all = [...preds, ...ns]
      .map(e => ({ ...e, err: +Math.abs(e.value - obs).toFixed(3) }))
      .sort((a, b) => a.err - b.err);
    // Only 6% of headroom: the tallest bar's two-line label lives in the grid's
    // top margin, not inside the plot, so the bars can fill the box the way the
    // reference page's do. Scaling the axis to make room instead left a third of
    // every card empty.
    const max = Math.max(...all.map(e => e.err), 0.001) * 1.06;

    const option = {
      grid: { left: 2, right: 2, top: 36, bottom: 2, containLabel: true },
      tooltip: {
        trigger: 'item', backgroundColor: '#fff', borderColor: C.line, borderWidth: 1,
        textStyle: { color: '#1a1a1a', fontSize: 12, fontFamily: SANS },
        extraCssText: 'box-shadow:none;border-radius:6px;max-width:250px;white-space:normal;',
        formatter: (p) => {
          const e = all[p.dataIndex];
          return `<b>${esc(e.full)}</b>${e.isNull ? ' <span style="color:#949494">· null</span>' : ''}`
            + `<br/>said ${esc(e.shown)} · observed ${esc(fmt(obs, r.unit))}`
            + (e.why ? `<br/><span style="color:#777">${esc(e.why)}</span>` : '');
        },
      },
      xAxis: {
        type: 'category', data: all.map(e => e.name),
        axisLabel: {
          interval: 0, rotate: 34, align: 'right', margin: 9,
          fontSize: 10.5, fontFamily: SANS,
          color: (v) => (all.find(e => e.name === v) || {}).isNull ? C.faint : '#33332f',
        },
        axisTick: { show: false }, axisLine: { lineStyle: { color: C.line } },
      },
      yAxis: {
        // No y-axis labels: the number is printed above each bar, exactly as on
        // the reference page. Dashed gridlines keep the heights comparable.
        type: 'value', max,
        axisLabel: { show: false }, axisLine: { show: false }, axisTick: { show: false },
        splitLine: { lineStyle: { color: C.soft, type: 'dashed' } },
      },
      series: [{
        type: 'bar', barWidth: '48%',
        data: all.map(e => ({
          value: e.err,
          itemStyle: { color: e.colour, borderRadius: [3, 3, 0, 0] },
          label: {
            show: true, position: 'top', distance: 5,
            formatter: `{v|${e.err}}\n{f|${e.shown}}`,
            rich: {
              v: { fontSize: 12, fontFamily: MONO, color: '#1a1a1a', fontWeight: 600, lineHeight: 15 },
              f: { fontSize: 9.5, fontFamily: MONO, color: C.faint, lineHeight: 12 },
            },
          },
        })),
      }],
    };

    const declined = ENG_KEYS.filter(k => !h[k] || h[k].value == null)
      .map(k => esc(col(k).name)).join(', ');

    return `
      <div class="rif-null-card">
        <div class="rif-null-top">
          <span class="aa-sw" style="background:${C.actual}"></span>
          <p class="rif-null-title">${esc(r.label)}</p>
        </div>
        <p class="rif-null-note">Distance from the observed ${esc(fmt(obs, r.unit))} · shorter is better · grey is a null</p>
        ${chart('rif-null-chart', 250, option)}
        ${declined ? `<p class="rif-null-key">${declined} gave no figure and cannot be ranked.</p>` : ''}
      </div>`;
  }).join('');

  return `
    <section class="aa-sec" id="nulls">
      ${secHead('Better than a guess?', NULLS.note, 'nulls')}
      <div class="rif-null-grid">${cards}</div>
      <div class="aa-m-notes">
        ${NULLS.reads.map(t => `<p class="aa-m-note">${esc(t)}</p>`).join('')}
      </div>
    </section>`;
}

const scoreable = (h) => ENG_KEYS.filter(k => h[k] && h[k].value != null && h[k].comparable !== false);

// The "How far off" section is gone. It divided each forecast by the observed
// value and plotted the multiple, which produced a 25x on the twelve-month share
// purely because that row's denominator is 4% — a figure no forecast could have
// been more than 25x away from, so the number measured the denominator rather
// than the forecast. Absolute error against a null does the same job without the
// artefact, and "Better than a guess?" below does it properly. Everything the
// section's notes carried is stated on the cards or in the Verdict.

// ── The ratio over time ───────────────────────────────────────────────────
// Two observed readings exist and they differ by a factor of twenty-three. Until
// this chart, a reader met 0.037, 0.84, 0.48–0.55 and 2.0 in four separate
// places and had to assemble the timeline themselves — which is why the page
// read as though its own numbers contradicted each other.
function trajectory() {
  const T = TRAJECTORY;

  const option = {
    grid: { left: 6, right: 116, top: 30, bottom: 6, containLabel: true },
    tooltip: {
      trigger: 'axis', backgroundColor: '#fff', borderColor: C.line, borderWidth: 1,
      textStyle: { color: '#1a1a1a', fontSize: 12, fontFamily: SANS },
      extraCssText: 'box-shadow:none;border-radius:6px;max-width:280px;white-space:normal;',
      formatter: (ps) => {
        const p = T.points[(ps[0] || {}).dataIndex] || {};
        return `<b>${esc(p.at)}</b>${p.value != null ? ` · ${p.value}` : ''}`
          + `<br/><span style="color:#777">${esc(p.detail || '')}</span>`;
      },
    },
    xAxis: {
      type: 'category', data: T.points.map(p => p.at), boundaryGap: false,
      axisLabel: { fontSize: 10.5, fontFamily: SANS, color: C.mute },
      axisTick: { show: false }, axisLine: { lineStyle: { color: C.line } },
    },
    yAxis: {
      type: 'value', min: 0, max: T.max,
      name: 'additional non-federal jobs per federal job',
      nameLocation: 'end', nameGap: 12,
      nameTextStyle: { fontSize: 9.5, color: C.faint, fontFamily: SANS, align: 'left' },
      axisLabel: { fontSize: 10, fontFamily: SANS, color: C.faint },
      splitLine: { lineStyle: { color: C.soft, type: 'dashed' } },
    },
    series: [{
      type: 'line', data: T.points.map(p => p.value), connectNulls: false,
      symbol: 'circle', symbolSize: 8, z: 5,
      itemStyle: { color: C.actual },
      // Dashed: there is no monthly series, so the segment between the two
      // readings is interpolation and must not look like measurement.
      lineStyle: { color: C.actual, width: 2, type: 'dashed' },
      label: {
        show: true, position: 'top', distance: 9,
        fontSize: 12.5, fontFamily: MONO, fontWeight: 600, color: '#1a1a1a',
        formatter: (p) => (T.points[p.dataIndex].value == null ? '' : T.points[p.dataIndex].label),
      },
      // LokaWorld's forecast is a band, so it is drawn as one. Observation
      // crossing it is the whole point of the chart.
      markArea: {
        silent: true,
        data: T.bands.map(b => ([
          {
            yAxis: b.lo,
            // Edged as well as filled: 0.48–0.55 is 3% of the axis, and a bare
            // tint that thin disappears against the dashed gridlines.
            itemStyle: {
              color: 'rgba(127,75,243,0.10)',
              borderColor: 'rgba(127,75,243,0.38)', borderWidth: 1,
            },
            label: {
              show: true, position: 'insideTopLeft', distance: 5,
              formatter: b.label, color: C.loka,
              fontSize: 10.5, fontFamily: SANS, fontWeight: 600,
            },
          },
          { yAxis: b.hi },
        ])),
      },
      markLine: {
        silent: true, symbol: 'none',
        data: T.lines.map(l => ({
          yAxis: l.value,
          lineStyle: { color: C.remi, type: 'dashed', width: 1.5 },
          label: {
            show: true, position: 'end', distance: 7,
            formatter: l.label, color: C.remi,
            fontSize: 10.5, fontFamily: SANS, fontWeight: 600,
          },
        })),
      },
    }],
  };

  return `
    <section class="aa-sec" id="trajectory">
      ${secHead('The ratio over time', T.note, 'trajectory')}
      ${chart('rif-traj-chart', 320, option)}
      <div class="aa-m-notes">
        ${T.reads.map(t => `<p class="aa-m-note">${esc(t)}</p>`).join('')}
      </div>
    </section>`;
}

// The "What was held equal" section was removed from this page, and its PARITY
// data with it. The two asymmetries that argue against this page's own result
// live in ASYMMETRIES, stated above the first figure; the rest were repetition
// of Two ways to model it, Measured and the integrity rows.

// ── Measured ──────────────────────────────────────────────────────────────
// Comparison table in the reference page's idiom: header cells carrying each
// subject's accent, a leading metric column, values centred, and a closing
// plain-language column so the reader never has to decode a score.
function measured() {
  const rows = MEASURED.map(m => {
    // Best value on the row gets marked, but only where "better" is defined —
    // rounds and chapter counts have no winner.
    const nums = ENG_KEYS.map(k => (typeof m[k] === 'number' ? m[k] : null));
    const best = m.better === 'high' ? Math.max(...nums.filter(v => v != null))
               : m.better === 'low'  ? Math.min(...nums.filter(v => v != null))
               : null;

    const cells = ENG_KEYS.map((k, i) => {
      const v = m[k];
      if (v == null) return `<td class="rif-v rif-v--na">n/a</td>`;
      const win = best != null && nums[i] === best;
      return `<td class="rif-v${win ? ` is-win is-win--${col(k).colour}` : ''}">
        <span class="rif-num">${esc(v)}</span>${m.unit ? `<em>${esc(m.unit)}</em>` : ''}
      </td>`;
    }).join('');

    return `
      <tr>
        <td class="rif-metric">${esc(m.metric)}</td>
        ${cells}
        <td class="rif-read">${esc(m.note || '')}</td>
      </tr>`;
  }).join('');

  return `
    <section class="aa-sec" id="measured">
      ${secHead('Measured', 'Read off run logs and published output — no judgement. "n/a" means the row does not apply.', 'measured')}
      <div class="rif-tablewrap">
        <table class="rif-table">
          <thead>
            <tr>
              <td class="rif-metric"></td>
              ${ENGINES.map(c => `
                <th class="rif-head rif-head--${c.colour}">
                  <span class="rif-head-tag">${c.key === 'remi' ? 'Comparator' : 'Engine'}</span>
                  ${esc(c.name)}
                </th>`).join('')}
              <th class="rif-read rif-read--head">How to read it</th>
            </tr>
          </thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
    </section>`;
}

// ── Integrity ─────────────────────────────────────────────────────────────
function integrity() {
  const items = INTEGRITY.map(row => {
    const cells = ENG_KEYS.map(k => {
      const d = row[k];
      // A verdict without evidence is not shown — the data file's rule,
      // enforced here rather than trusted.
      if (!d || !d.verdict || !d.evidence) {
        return `
          <div class="rif-int-col">
            <p class="rif-int-eng"><span class="aa-sw" style="background:${C[col(k).colour]}"></span>${esc(col(k).name)}</p>
            <span class="rif-verdict is-pend">not assessed</span>
            ${d && d.note ? `<p class="rif-int-ev">${esc(d.note)}</p>` : ''}
          </div>`;
      }
      return `
        <div class="rif-int-col">
          <p class="rif-int-eng"><span class="aa-sw" style="background:${C[col(k).colour]}"></span>${esc(col(k).name)}</p>
          <span class="rif-verdict is-${esc(d.verdict)}">${esc(d.verdict)}</span>
          <p class="rif-int-ev">${esc(d.evidence)}</p>
        </div>`;
    }).join('');

    return `
      <div class="rif-int">
        <div class="rif-int-head">
          <p class="rif-int-crit">${esc(row.criterion)}</p>
          <p class="rif-int-ask">${esc(row.ask)}</p>
        </div>
        <div class="rif-int-cols">${cells}</div>
      </div>`;
  }).join('');

  // Tally chart above the evidence, so the shape is visible before the reading.
  const TALLY = [
    { k: 'pass',    label: 'pass',    colour: C.pass },
    { k: 'partial', label: 'partial', colour: C.partial },
    { k: 'fail',    label: 'fail',    colour: C.fail },
  ];
  const counts = ENG_KEYS.map(k => {
    const c = { pass: 0, partial: 0, fail: 0 };
    INTEGRITY.forEach(r => {
      const d = r[k];
      if (d && d.verdict && d.evidence && c[d.verdict] != null) c[d.verdict] += 1;
    });
    return c;
  });

  const tallyOption = {
    grid: { left: 6, right: 16, top: 30, bottom: 4, containLabel: true },
    tooltip: {
      trigger: 'axis', axisPointer: { type: 'shadow' },
      backgroundColor: '#fff', borderColor: C.line, borderWidth: 1,
      textStyle: { color: '#1a1a1a', fontSize: 12, fontFamily: SANS },
      extraCssText: 'box-shadow:none;border-radius:6px;',
    },
    legend: {
      top: 0, left: 0, itemWidth: 10, itemHeight: 10, itemGap: 16,
      textStyle: { fontSize: 11.5, color: C.mute, fontFamily: SANS },
    },
    xAxis: {
      type: 'value', max: INTEGRITY.length,
      axisLabel: { color: C.faint, fontSize: 10, fontFamily: SANS },
      splitLine: { lineStyle: { color: C.soft, type: 'dashed' } },
    },
    yAxis: {
      type: 'category', data: ENGINES.map(c => c.short), inverse: true,
      axisLabel: { color: '#33332f', fontSize: 12, fontFamily: SANS },
      axisTick: { show: false }, axisLine: { lineStyle: { color: C.line } },
    },
    series: TALLY.map((t, ti) => ({
      name: t.label, type: 'bar', stack: 'v', barWidth: 20,
      itemStyle: { color: t.colour, borderRadius: ti === 2 ? [0, 3, 3, 0] : 0 },
      label: {
        show: true, color: '#fff', fontSize: 11, fontFamily: MONO,
        formatter: (p) => (p.value ? p.value : ''),
      },
      data: counts.map(c => c[t.k]),
    })),
  };

  return `
    <section class="aa-sec" id="integrity">
      ${secHead(`Output integrity`, `Judgement, not measurement — and REMI leads on two of the six.`, 'integrity')}
      ${chart('rif-tally', 180, tallyOption)}
      ${items}
    </section>`;
}

// ── Reliability ───────────────────────────────────────────────────────────
function reliability() {
  const items = RELIABILITY.map(r => `
    <div class="rif-def rif-def--${esc(r.severity)}">
      <div class="rif-def-top">
        <span class="aa-sw" style="background:${C[col(r.engine).colour] || C.mute}"></span>
        <span class="rif-def-eng">${esc(col(r.engine).name || r.engine)}</span>
        <span class="rif-def-sev">${esc(r.severity)}</span>
      </div>
      <p class="rif-def-title">${esc(r.title)}</p>
      <p class="rif-def-detail">${esc(r.detail)}</p>
      <p class="rif-def-cite">${esc(r.cite)}</p>
    </div>`).join('');

  // Defect counts by severity — REMI is excluded: it was not run, so it has no
  // run to fail. Leaving it at zero would read as a clean bill of health.
  const SEV = [
    { k: 'blocker', colour: C.fail },
    { k: 'major',   colour: C.partial },
    { k: 'minor',   colour: C.pend },
  ];
  const runKeys = ENG_KEYS.filter(k => k !== 'remi');
  const sevOption = {
    grid: { left: 6, right: 16, top: 30, bottom: 4, containLabel: true },
    tooltip: {
      trigger: 'axis', axisPointer: { type: 'shadow' },
      backgroundColor: '#fff', borderColor: C.line, borderWidth: 1,
      textStyle: { color: '#1a1a1a', fontSize: 12, fontFamily: SANS },
      extraCssText: 'box-shadow:none;border-radius:6px;',
    },
    legend: {
      top: 0, left: 0, itemWidth: 10, itemHeight: 10, itemGap: 16,
      textStyle: { fontSize: 11.5, color: C.mute, fontFamily: SANS },
    },
    xAxis: {
      type: 'value', minInterval: 1,
      axisLabel: { color: C.faint, fontSize: 10, fontFamily: SANS },
      splitLine: { lineStyle: { color: C.soft, type: 'dashed' } },
    },
    yAxis: {
      type: 'category', data: runKeys.map(k => col(k).short), inverse: true,
      axisLabel: { color: '#33332f', fontSize: 12, fontFamily: SANS },
      axisTick: { show: false }, axisLine: { lineStyle: { color: C.line } },
    },
    series: SEV.map((s, si) => ({
      name: s.k, type: 'bar', stack: 'v', barWidth: 20,
      itemStyle: { color: s.colour, borderRadius: si === 2 ? [0, 3, 3, 0] : 0 },
      label: { show: true, color: '#fff', fontSize: 11, fontFamily: MONO, formatter: (p) => (p.value ? p.value : '') },
      data: runKeys.map(k => RELIABILITY.filter(r => r.engine === k && r.severity === s.k).length),
    })),
  };

  return `
    <section class="aa-sec" id="reliability">
      ${secHead('Run reliability', 'Defects hit while producing the runs above. REMI is not charted — it was not run, and a zero would read as a clean bill of health.', 'reliability')}
      ${chart('rif-sev', 150, sevOption)}
      <div class="rif-defs">${items}</div>
    </section>`;
}

// ── Reference sources ─────────────────────────────────────────────────────
function sources() {
  return `
    <section class="aa-sec" id="sources">
      ${secHead('Reference sources', 'Every Actual figure with the link that settles it — all published after the forecast date.', 'sources')}
      <div class="rif-srcs">
        ${SOURCES.map(s => `
          <a class="rif-src" href="${esc(s.href)}" target="_blank" rel="noopener">
            <span class="rif-src-org">${esc(s.org)}</span>
            <span class="rif-src-label">${esc(s.label)}</span>
            <span class="rif-src-go">→</span>
          </a>`).join('')}
      </div>
    </section>`;
}

// ── Verdict ───────────────────────────────────────────────────────────────
function verdict() {
  const paras = (VERDICT.paras || []).map(p => `
    <div class="aa-vd-para">
      <h3 class="aa-vd-h">${esc(p.h)}</h3>
      <p class="aa-vd-b">${esc(p.body)}</p>
    </div>`).join('');
  return `
    <section class="aa-sec" id="verdict">
      ${secHead('Verdict', null, 'verdict')}
      <p class="aa-vd-lead">${esc(VERDICT.headline)}</p>
      ${paras}
    </section>`;
}

// ── Factory ───────────────────────────────────────────────────────────────
export function createRifBenchmark({ onHome, onStart } = {}) {
  const el = document.createElement('div');
  el.className = 'screen aa';

  charts.length = 0;
  const main = [
    primer(), headlines(), trajectory(), nullBaselines(), methods(), measured(), integrity(), reliability(), sources(), verdict(),
  ].join('');

  el.innerHTML = `
    ${hero()}
    <div class="aa-body">
      ${toc()}
      <main>${main}</main>
    </div>
`;

  el.addEventListener('click', (e) => {
    const act = e.target.closest('[data-act]');
    if (act) {
      if (act.dataset.act === 'home') onHome && onHome();
      if (act.dataset.act === 'start') onStart && onStart();
      return;
    }
    const nav = e.target.closest('[data-nav]');
    if (nav) {
      const to = nav.dataset.nav;
      if (to === 'benchmark') { window.dispatchEvent(new CustomEvent('loka:open-benchmark')); return; }
      window.dispatchEvent(new CustomEvent('loka:go-section', { detail: { section: to } }));
      return;
    }
    const toc = e.target.closest('[data-toc]');
    if (toc) {
      e.preventDefault();
      const t = el.querySelector(`#${toc.dataset.toc}`);
      if (t) t.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  });

  // Instantiate on first paint; echarts measures zero width under display:none.
  const instances = [];
  let built = false;
  const build = () => {
    if (built) return;
    const anyVisible = el.querySelector('.rif-chart, .rif-traj-chart, .rif-null-chart');
    if (!anyVisible || !anyVisible.clientWidth) return;
    built = true;
    charts.forEach(({ id, option }) => {
      const node = el.querySelector(`#${id}`);
      if (!node) return;
      const inst = echarts.init(node, null, { renderer: 'canvas' });
      inst.setOption(option);
      instances.push(inst);
    });
  };

  el._activate = () => { requestAnimationFrame(build); };
  el._onActivate = () => { window.scrollTo(0, 0); requestAnimationFrame(build); };

  // Highlight the table-of-contents entry for whatever section is in view.
  const links = [...el.querySelectorAll('[data-toc]')];
  const io = new IntersectionObserver((entries) => {
    entries.forEach((en) => {
      if (!en.isIntersecting) return;
      links.forEach(a => a.classList.toggle('is-current', a.dataset.toc === en.target.id));
    });
    build();
  }, { rootMargin: '-30% 0px -60% 0px' });
  SECTIONS.forEach(s => { const n = el.querySelector(`#${s.id}`); if (n) io.observe(n); });

  window.addEventListener('resize', () => instances.forEach(i => i.resize()));

  return el;
}
