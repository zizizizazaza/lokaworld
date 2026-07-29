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
import { echarts, buildOption, buildCombinedOption } from './benchmarkChart.js';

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
      <span class="lw-bm-panel-lbl">${isPred ? 'Simulated' : 'Reality'}</span>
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
      <span class="lw-bm-panel-lbl">${isPred ? 'Simulated' : 'Reality'}</span>
      <div class="lw-bm-panel-big">${word}</div>
      <div class="lw-bm-panel-sub">${sub}</div>
    </div>`;
}

// Simulated + Reality on a single combined chart (curve cases). Match-type
// cases have no curve, so they keep the two word panels.
function _combined(c) {
  const hasCurve = c.viz && c.viz.curve;
  if (!hasCurve) return `<div class="lw-bm-twin">${_wordPanel(c, 'pred')}${_wordPanel(c, 'act')}</div>`;
  const v = c.viz, cu = v.curve;
  return `
    <div class="lw-bm-combo">
      <div class="lw-bm-combo-head">
        <span class="lw-bm-leg lw-bm-leg--pred"><i></i>Simulated <b>${v.predLabel}</b></span>
        <span class="lw-bm-leg lw-bm-leg--act"><i></i>Reality <b>${v.actLabel}</b></span>
        ${cu.what ? `<span class="lw-bm-combo-what">${cu.what}</span>` : ''}
      </div>
      <div class="lw-bm-echart lw-bm-echart--combo" data-case="${c.id}" data-which="combined" aria-hidden="true"></div>
    </div>`;
}

// Verdict badge — a bullseye target with a checkmark punched dead-centre
// (a "hit"), with the verdict dimensions listed below. Slams in on reveal.
function _seal(c) {
  const v = c.verdict || {};
  const hit = v.withinCI === true || v.direction === true;
  const caps = [];
  if (v.direction === true) caps.push('Direction correct');
  if (v.withinCI === true) caps.push('Within 80% CI');
  if (!caps.length) caps.push('Off band');
  return `<div class="lw-bm-seal ${hit ? 'is-hit' : 'is-miss'}" aria-label="${hit ? 'Hit' : 'Miss'}">
    <span class="lw-bm-seal-target">
      <svg viewBox="0 0 52 52" aria-hidden="true">
        <circle cx="26" cy="26" r="23"/>
        <circle cx="26" cy="26" r="15"/>
      </svg>
      <span class="lw-bm-seal-mark">${hit ? '✓' : '✕'}</span>
    </span>
    <span class="lw-bm-seal-caps">${caps.map(t => `<span>${t}</span>`).join('')}</span>
  </div>`;
}

// ── header metrics, graphically ────────────────────────────────────────
// A circular ring gauge — the fill sweep makes "how close to perfect" legible
// without reading the number. Used for the two accuracy percentages.
function _ring(pct, big, label, sub) {
  const R = 34, C = (2 * Math.PI * R).toFixed(1);
  const off = (C * (1 - pct / 100)).toFixed(1);
  return `
    <div class="lw-bmm lw-bmm--ring">
      <div class="lw-bmm-gauge" style="--dash:${C};--off:${off}">
        <svg viewBox="0 0 80 80" aria-hidden="true">
          <circle class="lw-bmm-track" cx="40" cy="40" r="${R}"/>
          <circle class="lw-bmm-fill" cx="40" cy="40" r="${R}"/>
        </svg>
        <span class="lw-bmm-num">${big}</span>
      </div>
      <span class="lw-bmm-lbl">${label}</span>
      <span class="lw-bmm-sub">${sub}</span>
    </div>`;
}
// Median error — a track with a tiny marker: visually small = good.
function _errBlock(err) {
  return `
    <div class="lw-bmm lw-bmm--bar">
      <span class="lw-bmm-big">${err}%</span>
      <div class="lw-bmm-bar-track"><i style="width:${Math.min(100, err * 4)}%"></i></div>
      <span class="lw-bmm-lbl">Median point error</span>
      <span class="lw-bmm-sub">how far the number was off</span>
    </div>`;
}
// Sample size — dots you can count.
function _casesBlock(n) {
  const dots = Array.from({ length: n }, () => '<i></i>').join('');
  return `
    <div class="lw-bmm lw-bmm--dots">
      <span class="lw-bmm-big">${n}</span>
      <div class="lw-bmm-dots">${dots}</div>
      <span class="lw-bmm-lbl">Historical cases</span>
      <span class="lw-bmm-sub">tested end-to-end</span>
    </div>`;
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
        <button class="lw-nav-link" data-section="uc">Use Cases</button>
        <button class="lw-nav-link" data-section="research">Research</button>
        <button class="lw-nav-link is-current" data-go="top">Benchmark</button>
        <button class="lw-btn" data-act="start">Start Simulation</button>
      </div>
    </nav>

    <main class="lw-bm-page">
      <div class="lw-container">
        <header class="lw-bmh">
          <span class="lw-bmh-kicker lw-reveal">Benchmark · predicted before, proven after</span>
          <h1 class="lw-bmh-title lw-display lw-reveal">Simulated <span class="lw-bmh-vs">vs.</span> Reality</h1>
          <p class="lw-bmh-sub lw-reveal">We ask Loka real historical questions <em>before the outcome was known</em>, then lay its forecast beside what actually happened. Here is the scorecard.</p>
          <div class="lw-bmh-metrics lw-reveal">
            ${_ring(BENCHMARK_SUMMARY.dirPct, `${BENCHMARK_SUMMARY.dirPct}%`, 'Direction correct', `${BENCHMARK_SUMMARY.dirCorrect} of ${BENCHMARK_SUMMARY.total} cases`)}
            ${_ring(BENCHMARK_SUMMARY.ciPct, `${BENCHMARK_SUMMARY.ciPct}%`, 'Within 80% CI', `${BENCHMARK_SUMMARY.ciHit} of ${BENCHMARK_SUMMARY.ciTotal} numeric`)}
            ${_errBlock(BENCHMARK_SUMMARY.medianErr)}
            ${_casesBlock(BENCHMARK_SUMMARY.total)}
          </div>
        </header>

        <button class="lw-bm-entry lw-reveal" data-act="engine" aria-label="Open the LokaWorld vs MiroFish engine comparison">
          <span class="lw-bm-entry-kicker">Engine comparison · new</span>
          <span class="lw-bm-entry-title lw-display">LokaWorld <i>vs.</i> MiroFish</span>
          <span class="lw-bm-entry-sub">A different test: one identical task — the Vancouver FIFA World Cup 2026 fiscal question — run through both engines on the same evidence pack. Coverage, sourcing, reproducibility and output integrity, side by side.</span>
          <span class="lw-bm-entry-go">Open the comparison <i>&rarr;</i></span>
        </button>

        <div class="lw-bm-list">
          ${BENCHMARK.map(c => `
            <article class="lw-bm-case lw-reveal">
              <div class="lw-bm-case-head">
                <div>
                  <h3>${c.entity}</h3>
                  <span class="lw-bm-when">As of ${c.asOf} · horizon ${c.horizon}</span>
                </div>
                ${_seal(c)}
              </div>
              <p class="lw-bm-q">${c.question}</p>
              ${_combined(c)}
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
  el.querySelectorAll('[data-go="top"]').forEach(b => b.addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'smooth' })));
  el.querySelectorAll('[data-act="start"]').forEach(b => b.addEventListener('click', () => onStart && onStart()));
  el.querySelectorAll('[data-section]').forEach(b => b.addEventListener('click', () => window.dispatchEvent(new CustomEvent('loka:go-section', { detail: { section: b.dataset.section } }))));
  el.querySelectorAll('[data-act="engine"]').forEach(b => b.addEventListener('click', () => window.dispatchEvent(new CustomEvent('loka:open-engine-benchmark'))));
  el.querySelectorAll('[data-act="signin"]').forEach(b => b.addEventListener('click', () => window.dispatchEvent(new CustomEvent('loka:open-signin'))));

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
      const chart = echarts.init(node, null, { renderer: 'canvas' });
      if (which === 'combined') {
        chart.setOption(buildCombinedOption({ c, pred: cached.pred, act: cached.act }));
      } else {
        const { ys, ciBands } = cached[which];
        chart.setOption(buildOption({ c, which, ys, ciBands }));
      }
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
