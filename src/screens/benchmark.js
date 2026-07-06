// Benchmark — a standalone page (screen index 8). Real historical events,
// asked of Loka as of a date *before* the outcome was known, scored against
// what actually happened. Shares the dark-landing visual system (.lw scope).
//
// Predictions are MOCK_DEMO placeholders (see src/data/benchmark.js) pending
// live runs — the page says so. Historical outcomes are real and sourced.
//
// createBenchmark({ onHome, onStart }):
//   onHome  — brand/logo + "Back to home" (→ landing)
//   onStart — "Start simulation" CTA (login gate handled in main.js)

import '../dark-landing.css';
import { BENCHMARK, BENCHMARK_SUMMARY } from '../data/benchmark.js';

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
          <div class="lw-bm-score"><span class="lw-bm-score-num">${BENCHMARK_SUMMARY.dirCorrect}/${BENCHMARK_SUMMARY.total}</span><span class="lw-bm-score-lbl">Direction correct</span></div>
          <div class="lw-bm-score"><span class="lw-bm-score-num">${BENCHMARK_SUMMARY.ciHit}/${BENCHMARK_SUMMARY.ciTotal}</span><span class="lw-bm-score-lbl">Within 80% CI</span></div>
          <div class="lw-bm-score"><span class="lw-bm-score-num">${BENCHMARK_SUMMARY.total}</span><span class="lw-bm-score-lbl">Historical cases</span></div>
          <div class="lw-bm-note">Preview — Loka predictions shown are illustrative placeholders pending live simulation runs. Historical outcomes are real and sourced.</div>
        </div>

        <div class="lw-bm-list">
          ${BENCHMARK.map(c => `
            <article class="lw-bm-case lw-reveal">
              <div class="lw-bm-case-head">
                <div class="lw-bm-entity">
                  <h3>${c.entity}</h3>
                  <div class="lw-bm-tags"><span class="lw-pill">${c.tag}</span><span class="lw-mono lw-muted">Horizon ${c.horizon}</span><span class="lw-mono lw-muted">As of ${c.asOf}</span></div>
                </div>
                <div class="lw-bm-verdict">
                  <span class="lw-bm-chip ${c.verdict.direction ? 'is-hit' : 'is-miss'}">DIRECTION ${c.verdict.direction ? '✓' : '✗'}</span>
                  ${c.verdict.valueErr ? `<span class="lw-bm-chip">±${c.verdict.valueErr}</span>` : ''}
                  ${c.verdict.withinCI === true ? `<span class="lw-bm-chip is-hit">IN 80% CI</span>` : ''}
                </div>
              </div>
              <p class="lw-bm-q">${c.question}</p>
              <div class="lw-bm-compare">
                <div class="lw-bm-col lw-bm-col--pred">
                  <span class="lw-bm-col-lbl">Loka predicted <em>· as of ${c.asOf}</em></span>
                  <div class="lw-bm-col-headline">${c.prediction.headline}</div>
                  <div class="lw-bm-col-ci">${c.prediction.ci}</div>
                  <p class="lw-bm-col-note">${c.prediction.narrative}</p>
                </div>
                <div class="lw-bm-arrow" aria-hidden="true">→</div>
                <div class="lw-bm-col lw-bm-col--real">
                  <span class="lw-bm-col-lbl">What actually happened</span>
                  <div class="lw-bm-col-headline">${c.actual.headline}</div>
                  <p class="lw-bm-col-note">${c.actual.detail}</p>
                  <div class="lw-bm-src">Source · ${c.actual.source}</div>
                </div>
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
  // On a dedicated page the IntersectionObserver-based reveal is unreliable
  // (the screen is display-toggled), so just play them in on activate.
  el._onActivate = () => {
    window.scrollTo(0, 0);
    reveals.forEach((n, i) => setTimeout(() => n.classList.add('is-in'), 60 + i * 45));
  };
  el._onDeactivate = () => { reveals.forEach(n => n.classList.remove('is-in')); };

  return el;
}
