// Benchmark — a standalone page (screen index 8). Real historical events,
// asked of Loka as of a date *before* the outcome was known, scored against
// what actually happened. Shares the dark-landing visual system (.lw scope).
//
// Card anatomy (ruthlessly simple):
//   entity + the QUESTION as the card's subtitle
//   → two panels side by side: LOKA PREDICTED (orange curve + CI fan)
//     vs WHAT ACTUALLY HAPPENED (ink curve) — same axes, same seed, so
//     "the two pictures look the same" IS the message
//   → one verdict line, one source line. Nothing else.
// Categorical cases (suspended / delayed / above-offer) show the two
// answers as big words instead of curves.
//
// Curves are illustrative paths from the case's start value to its end
// value (the page's preview note says so); endpoints and CI are the data.
//
// createBenchmark({ onHome, onStart }):
//   onHome  — brand/logo + "Back to home" (→ landing)
//   onStart — "Start simulation" CTA (login gate handled in main.js)

import '../dark-landing.css';
import { BENCHMARK, BENCHMARK_SUMMARY } from '../data/benchmark.js';
import { echarts, buildOption } from './benchmarkChart.js';

const smooth = (t) => t * t * (3 - 2 * t);

// deterministic per-case seed so pred/act share the same noise track → the
// two panels rhyme, and only the endpoint differs
function seedOf(id) { let h = 0; for (const ch of id) h = (h * 31 + ch.charCodeAt(0)) % 997; return h + 1; }
function makeRng(seed) { let s = seed; return () => { s = (s * 9301 + 49297) % 233280; return (s / 233280) * 2 - 1; }; }

// Monthly-ish series: smooth trend from y0 to `end`, plus an AR(1) noise
// track (momentum, like a real time series). Envelope pins both endpoints.
function makeSeries(curve, end, seed) {
  const { y0, min, max } = curve;
  const N = 36;
  const rng = makeRng(seed);
  const vol = (max - min) * 0.022;
  let n = 0;
  const ys = [];
  for (let i = 0; i <= N; i++) {
    const t = i / N;
    n = n * 0.62 + rng() * vol;
    const env = Math.sin(Math.PI * t);          // zero at both endpoints
    ys.push(y0 + (end - y0) * smooth(t) + n * env * 2.4);
  }
  ys[N] = end;
  return ys;
}

// Compute the series (and, for pred, the CI band) once — echarts renders it
// on activate. CI band rides the same noise track, widening to the horizon —
// exactly as the old hand-drawn fan did.
function seriesFor(c, which) {
  const v = c.viz, cu = v.curve;
  const isPred = which === 'pred';
  const end = isPred ? v.pred : v.act;
  const ys = makeSeries(cu, end, seedOf(c.id));
  let ciBands = null;
  if (isPred && v.ci) {
    const N = ys.length - 1;
    const lower = [], upper = [];
    for (let i = 0; i <= N; i++) {
      const t = i / N;
      lower.push(ys[i] + (v.ci[0] - end) * smooth(t));
      upper.push(ys[i] + (v.ci[1] - end) * smooth(t));
    }
    ciBands = { lower, upper };
  }
  return { ys, ciBands };
}

function _chartPanel(c, which) {
  const v = c.viz, cu = v.curve;
  const isPred = which === 'pred';
  return `
    <div class="lw-bm-panel lw-bm-panel--${which}">
      <span class="lw-bm-panel-lbl">${isPred ? 'Loka predicted' : 'What actually happened'}</span>
      <div class="lw-bm-panel-chart">
        ${isPred ? `<span class="lw-bm-panel-what">${cu.what}</span>` : ''}
        <div class="lw-bm-echart" data-case="${c.id}" data-which="${which}" aria-hidden="true"></div>
        <span class="lw-bm-panel-val">${isPred ? v.predLabel : v.actLabel}</span>
      </div>
    </div>`;
}

function _wordPanel(c, which) {
  const v = c.viz;
  const isPred = which === 'pred';
  const isMatch = v.type === 'match';
  const word = isPred ? (isMatch ? v.pred : v.predLabel) : (isMatch ? (v.act || '').split('·')[0].trim() : v.actLabel);
  const sub = isPred
    ? (v.conf ? `confidence ${v.conf.toFixed(2)}` : (c.prediction.confidence ? `confidence ${c.prediction.confidence.toFixed(2)}` : ''))
    : c.actual.detail;
  return `
    <div class="lw-bm-panel lw-bm-panel--${which} lw-bm-panel--word">
      <span class="lw-bm-panel-lbl">${isPred ? `Loka predicted · as of ${c.asOf}` : 'What actually happened'}</span>
      <div class="lw-bm-panel-big">${word}</div>
      <div class="lw-bm-panel-sub">${sub}</div>
    </div>`;
}

function _twin(c) {
  const hasCurve = c.viz && c.viz.curve;
  const L = hasCurve ? _chartPanel(c, 'pred') : _wordPanel(c, 'pred');
  const R = hasCurve ? _chartPanel(c, 'act') : _wordPanel(c, 'act');
  return `<div class="lw-bm-twin">${L}${R}</div>`;
}

// Verdict badge shown next to the case title — a rubber-stamp seal:
// double-ruled ink frame, uppercase, tilted, ink-textured single color,
// slammed down after the case reveals. Reads unmistakably as "命中 / HIT".
function _chip(c) {
  const v = c.verdict || {};
  const hit = v.withinCI === true || v.direction === true;
  const kicker = v.withinCI === true
    ? 'Within 80% CI'
    : (v.direction === true ? 'Direction correct' : 'Off band');
  const word = hit ? 'HIT' : 'MISS';
  const mark = hit ? '✓' : '✕';
  return `<span class="lw-bm-stamp ${hit ? 'is-hit' : 'is-miss'}" aria-label="${word} — ${kicker}">
    <span class="lw-bm-stamp-mark">${mark}</span>
    <span class="lw-bm-stamp-text"><span class="lw-bm-stamp-word">${word}</span><span class="lw-bm-stamp-sub">${kicker}</span></span>
  </span>`;
}

// One line that says the conclusion for the reader.
function _closeness(c) {
  const v = c.verdict;
  if (c.viz && c.viz.type === 'match') return 'Exactly as predicted.';
  if (v.valueErr && v.withinCI) return `Off by only ${v.valueErr} — inside Loka’s 80% confidence band.`;
  if (v.withinCI) return 'Landed inside Loka’s 80% confidence band.';
  if (v.direction) return 'Direction called correctly.';
  return '';
}

export function createBenchmark({ onHome, onStart } = {}) {
  const el = document.createElement('div');
  el.className = 'screen lw lw-bm-screen';
  el.id = 'screen-benchmark';
  el.innerHTML = `
    <nav class="lw-nav lw-nav--solid">
      <button class="lw-logo" data-go="home">LokaWorld</button>
      <div class="lw-nav-links">
        <button class="lw-nav-link" data-go="home">← Home</button>
        <button class="lw-btn" data-act="start">Start Simulation</button>
      </div>
    </nav>

    <main class="lw-bm-page">
      <div class="lw-container">
        <div class="lw-bm-head">
          <div>
            <span class="lw-mono lw-muted">Benchmark</span>
            <h1 class="lw-display lw-sechead lw-reveal">Predicted before.<br>Proven after.</h1>
          </div>
          <p class="lw-bm-intro">We take real historical events, ask Loka the question <em>as of a date before the outcome was known</em>, then score the answer against what actually happened.</p>
        </div>

        <div class="lw-bm-scoreboard lw-reveal">
          <div class="lw-bm-score"><span class="lw-bm-score-num">${BENCHMARK_SUMMARY.dirPct}%</span><span class="lw-bm-score-lbl">Direction correct · ${BENCHMARK_SUMMARY.dirCorrect}/${BENCHMARK_SUMMARY.total}</span></div>
          <div class="lw-bm-score"><span class="lw-bm-score-num">${BENCHMARK_SUMMARY.ciPct}%</span><span class="lw-bm-score-lbl">Within 80% CI · ${BENCHMARK_SUMMARY.ciHit}/${BENCHMARK_SUMMARY.ciTotal}</span></div>
          <div class="lw-bm-score"><span class="lw-bm-score-num">${BENCHMARK_SUMMARY.medianErr}%</span><span class="lw-bm-score-lbl">Median point error</span></div>
          <div class="lw-bm-score"><span class="lw-bm-score-num">${BENCHMARK_SUMMARY.total}</span><span class="lw-bm-score-lbl">Historical cases</span></div>
        </div>
        <div class="lw-bm-note lw-reveal">Preview — predicted values are placeholders pending live runs; outcomes are real and sourced.</div>

        <div class="lw-bm-list">
          ${BENCHMARK.map(c => `
            <article class="lw-bm-case lw-reveal">
              <div class="lw-bm-case-head">
                <div>
                  <h3>${c.entity}</h3>
                  <span class="lw-bm-when">As of ${c.asOf} · horizon ${c.horizon}</span>
                </div>
                ${_chip(c)}
              </div>
              <p class="lw-bm-q">${c.question}</p>
              ${_twin(c)}
              <p class="lw-bm-close">${_closeness(c)}</p>
              <div class="lw-bm-foot">
                <span class="lw-bm-ev-kicker">Evidence</span>
                <span class="lw-bm-ev-data">${c.actual.detail}</span>
                <span class="lw-bm-ev-src">${c.actual.source}</span>
              </div>
            </article>`).join('')}
        </div>

        <div class="lw-bm-cta lw-reveal">
          <h2 class="lw-display">Run your own scenario.</h2>
          <button class="lw-btn" data-act="start">Start Simulation</button>
        </div>
      </div>
    </main>
  `;

  el.querySelectorAll('[data-go="home"]').forEach(b => b.addEventListener('click', () => onHome && onHome()));
  el.querySelectorAll('[data-act="start"]').forEach(b => b.addEventListener('click', () => onStart && onStart()));

  const reveals = el.querySelectorAll('.lw-reveal');
  // by case id → its computed { pred, act } series, built once
  const seriesCache = new Map();
  const charts = [];        // live echarts instances (for dispose/resize)
  let resizeRaf = 0;
  const onResize = () => {
    cancelAnimationFrame(resizeRaf);
    resizeRaf = requestAnimationFrame(() => charts.forEach(ch => ch && ch.resize()));
  };

  function initCharts() {
    if (charts.length) return;                 // already mounted
    el.querySelectorAll('.lw-bm-echart').forEach(node => {
      const id = node.dataset.case, which = node.dataset.which;
      const c = BENCHMARK.find(x => x.id === id);
      if (!c) return;
      let cached = seriesCache.get(id);
      if (!cached) { cached = { pred: seriesFor(c, 'pred'), act: seriesFor(c, 'act') }; seriesCache.set(id, cached); }
      const { ys, ciBands } = cached[which];
      const chart = echarts.init(node, null, { renderer: 'canvas' });
      chart.setOption(buildOption({ c, which, ys, ciBands }));
      charts.push(chart);
    });
    window.addEventListener('resize', onResize);
  }
  function disposeCharts() {
    window.removeEventListener('resize', onResize);
    charts.forEach(ch => ch && ch.dispose());
    charts.length = 0;
  }

  // On a dedicated page the IntersectionObserver-based reveal is unreliable
  // (the screen is display-toggled), so just play them in on activate.
  el._onActivate = () => {
    window.scrollTo(0, 0);
    reveals.forEach((n, i) => setTimeout(() => n.classList.add('is-in'), 60 + i * 45));
    // charts need a laid-out (visible, sized) container; wait a frame
    requestAnimationFrame(initCharts);
  };
  el._onDeactivate = () => {
    reveals.forEach(n => n.classList.remove('is-in'));
    disposeCharts();
  };

  return el;
}
