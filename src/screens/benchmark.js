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

const CW = 320, CH = 140, PAD = 8;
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
function toPath(ys, curve) {
  const { min, max } = curve;
  const py = (y) => PAD + ((max - y) / (max - min)) * (CH - 2 * PAD);
  const N = ys.length - 1;
  let d = '';
  ys.forEach((y, i) => { d += `${i === 0 ? 'M' : 'L'} ${((i / N) * CW).toFixed(1)} ${py(y).toFixed(1)} `; });
  return { d, endY: py(ys[N]) };
}

// y-axis tick formatting from the curve's unit
function fmtTick(v, u) {
  const r = Math.abs(v) >= 100 ? Math.round(v) : Math.round(v * 10) / 10;
  if (u === '%') return `${r}%`;
  if (u === '$') return Math.abs(r) >= 1000 ? `$${Math.round(r / 1000)}k` : `$${r}`;
  if (u === '$M') return `$${r}M`;
  if (u === '$B') return `$${r}B`;
  if (u === 'k') return Math.abs(r) >= 1000 ? `${(r / 1000).toFixed(1)}M` : `${r}k`;
  return String(r);
}
// x-axis: as-of date on the left, +half / +full horizon to the right
function xTicks(c) {
  const m = (c.horizon.match(/(\d+)\s*mo/) || [])[1];
  const months = m ? parseInt(m, 10) : 180;
  const half = months >= 48 ? `+${(months / 24).toFixed(1)} YRS` : `+${months / 2} MO`;
  const full = months >= 48 ? `+${Math.round(months / 12)} YRS` : `+${months} MO`;
  return [c.asOf.slice(0, 7), half, full];
}

function _chartPanel(c, which) {
  const v = c.viz, cu = v.curve;
  const seed = seedOf(c.id);
  const isPred = which === 'pred';
  const end = isPred ? v.pred : v.act;
  const ys = makeSeries(cu, end, seed);
  const { d, endY } = toPath(ys, cu);
  // CI fan rides the same noise track, widening toward the horizon
  let fan = '';
  if (isPred && v.ci) {
    const py = (y) => PAD + ((max2 - y) / (max2 - min2)) * (CH - 2 * PAD);
    const min2 = cu.min, max2 = cu.max;
    const N = ys.length - 1;
    let up = '', down = '';
    for (let i = 0; i <= N; i++) {
      const t = i / N;
      up += `${i === 0 ? 'M' : 'L'} ${((i / N) * CW).toFixed(1)} ${py(ys[i] + (v.ci[1] - end) * smooth(t)).toFixed(1)} `;
    }
    for (let i = N; i >= 0; i--) {
      const t = i / N;
      down += `L ${((i / N) * CW).toFixed(1)} ${py(ys[i] + (v.ci[0] - end) * smooth(t)).toFixed(1)} `;
    }
    fan = `<path class="lw-bmp-fan" d="${up}${down}Z"/>`;
  }
  const topPct = ((endY / CH) * 100).toFixed(1);
  const gridYs = [0.25, 0.5, 0.75].map(f => (PAD + f * (CH - 2 * PAD)).toFixed(1));
  const ticks = [cu.max, (cu.max + cu.min) / 2, cu.min].map(t => fmtTick(t, cu.u));
  const [x0, x1, x2] = xTicks(c);
  return `
    <div class="lw-bm-panel lw-bm-panel--${which}">
      <span class="lw-bm-panel-lbl">${isPred ? `Loka predicted · as of ${c.asOf}` : 'What actually happened'}</span>
      <div class="lw-bm-panel-body">
        <div class="lw-bm-panel-y"><span>${ticks[0]}</span><span>${ticks[1]}</span><span>${ticks[2]}</span></div>
        <div class="lw-bm-panel-chart">
          <span class="lw-bm-panel-what">${cu.what}</span>
          <svg viewBox="0 0 ${CW} ${CH}" preserveAspectRatio="none" aria-hidden="true">
            ${gridYs.map(y => `<line class="lw-bmp-grid" x1="0" y1="${y}" x2="${CW}" y2="${y}" vector-effect="non-scaling-stroke"/>`).join('')}
            <line class="lw-bmp-axis" x1="0" y1="${CH - PAD}" x2="${CW}" y2="${CH - PAD}" vector-effect="non-scaling-stroke"/>
            <line class="lw-bmp-axis" x1="0.5" y1="${PAD}" x2="0.5" y2="${CH - PAD}" vector-effect="non-scaling-stroke"/>
            ${fan}
            <path class="lw-bmp-line" d="${d}" pathLength="1" vector-effect="non-scaling-stroke"/>
          </svg>
          <span class="lw-bm-panel-val" style="top:${topPct}%">${isPred ? v.predLabel : v.actLabel}</span>
        </div>
      </div>
      <div class="lw-bm-panel-x"><span>${x0}</span><span>${x1}</span><span>${x2}</span></div>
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

// hit stamp — slams down (scale-in) after the curves finish drawing
function _stamp(c) {
  const hit = c.verdict.withinCI === true || c.verdict.direction;
  return `<span class="lw-bm-stamp ${hit ? 'is-hit' : 'is-miss'}">${hit ? '✓ Hit' : '✗ Miss'}</span>`;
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
        <div class="lw-bm-note lw-reveal">Preview — Loka predictions shown are illustrative placeholders pending live simulation runs; curves are illustrative paths between real endpoints. Historical outcomes are real and sourced.</div>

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
              <div class="lw-bm-foot"><span class="lw-bm-src">${c.actual.detail} · Source: ${c.actual.source}</span></div>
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
  // On a dedicated page the IntersectionObserver-based reveal is unreliable
  // (the screen is display-toggled), so just play them in on activate.
  el._onActivate = () => {
    window.scrollTo(0, 0);
    reveals.forEach((n, i) => setTimeout(() => n.classList.add('is-in'), 60 + i * 45));
  };
  el._onDeactivate = () => { reveals.forEach(n => n.classList.remove('is-in')); };

  return el;
}
