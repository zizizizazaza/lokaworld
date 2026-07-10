// Benchmark page — an arena of written reports. LokaWorld (live multi-agent
// simulation) vs raw frontier models on real historical cases, scored against
// what actually happened. Styled to the dark-landing (.lw) system: near-black
// ground, Cormorant serif display, JetBrains mono labels, brand-blue accent,
// hairline rules, generous whitespace. Report-forward, English.
//
// createBenchmark({ onHome, onStart })

import '../dark-landing.css';
import { COMPETITORS, BENCHMARK, LEADERBOARD } from '../data/benchmark.js';
import { competitorCard } from './report-view.js';

const winnerId = (LEADERBOARD[0] || {}).id;

function leaderboardHTML() {
  const rows = LEADERBOARD.map((m, i) => `
    <div class="lw-lb-row${m.id === winnerId ? ' is-win' : ''}">
      <span class="lw-lb-rank">${String(i + 1).padStart(2, '0')}</span>
      <span class="lw-lb-name">${m.name}${m.kind === 'agent'
        ? '<span class="lw-lb-badge">Agent</span>'
        : '<span class="lw-lb-kind">model</span>'}</span>
      <span class="lw-lb-acc">${m.accuracy}<i>%</i><span class="lw-lb-frac">${m.correct}/${m.n}</span></span>
      <span class="lw-lb-cell">${m.medianErr === null ? '—' : m.medianErr + '%'}</span>
      <span class="lw-lb-cell">${m.ciPct === null ? '—' : m.ciPct + '%'}</span>
    </div>`).join('');
  return `
    <section class="lw-lb">
      <div class="lw-lb-row lw-lb-row--head">
        <span class="lw-lb-rank">#</span>
        <span class="lw-lb-name">Competitor</span>
        <span class="lw-lb-acc">Accuracy</span>
        <span class="lw-lb-cell">Median error</span>
        <span class="lw-lb-cell">Within 80% CI</span>
      </div>
      ${rows}
    </section>`;
}

function caseHTML(c) {
  const loka = COMPETITORS.find(x => x.kind === 'agent');
  const models = COMPETITORS.filter(x => x.kind === 'model' && c.entries[x.id]);
  const lokaCard = c.entries[loka.id]
    ? competitorCard({ comp: loka, entry: c.entries[loka.id], c, win: loka.id === winnerId })
    : '';
  const modelCards = models
    .map(m => competitorCard({ comp: m, entry: c.entries[m.id], c, win: m.id === winnerId }))
    .join('');
  return `
    <article class="lw-bcase lw-reveal">
      <div class="lw-bcase-top">
        <span class="lw-mono lw-bcase-eyebrow">${c.tag}</span>
        <span class="lw-bcase-when">as of ${c.asOf} · horizon ${c.horizon}</span>
      </div>
      <h3 class="lw-bcase-title lw-display">${c.entity}</h3>
      <p class="lw-bcase-q">${c.question}</p>

      <div class="lw-reality">
        <span class="lw-mono lw-reality-lbl">What actually happened</span>
        <p class="lw-reality-h lw-display">${c.actual.headline}</p>
        <p class="lw-reality-detail">${c.actual.detail}</p>
        <span class="lw-reality-src">${c.actual.source}</span>
      </div>

      <div class="lw-bcase-reports">
        ${lokaCard}
        <div class="lw-bcase-models">${modelCards}</div>
      </div>
    </article>`;
}

export function createBenchmark({ onHome, onStart } = {}) {
  const el = document.createElement('div');
  el.className = 'screen lw lw-bm-screen';
  el.id = 'screen-benchmark';
  el.innerHTML = `
    <style>
      .lw-bm-screen { background: var(--bg-base); color: var(--text-main); min-height: 100vh; }
      .lw-bm-page { padding: 20vh 0 14vh; }
      .lw-bm-narrow { max-width: 1080px; margin: 0 auto; padding: 0 4vw; }

      /* hero */
      .lw-bmh { max-width: 760px; }
      .lw-bmh .lw-mono { display: block; color: var(--text-muted); margin-bottom: 1.5rem; }
      .lw-bmh-title { font-size: clamp(2.8rem, 6.5vw, 5rem); letter-spacing: -0.02em; margin: 0 0 1.75rem; }
      .lw-bmh-title em { font-style: italic; color: #2547f4; }
      .lw-bmh-sub { color: var(--text-muted); font-size: 1.05rem; line-height: 1.7; max-width: 620px; }
      .lw-bm-note {
        margin-top: 2rem; padding: 0.8rem 1.1rem; border-left: 2px solid #7a5c12;
        background: rgba(233, 196, 106, 0.05); color: #d8b45f; font-size: 0.8rem; line-height: 1.5;
        font-family: var(--font-mono); letter-spacing: 0.02em; max-width: 720px;
      }

      /* leaderboard */
      .lw-lb { margin: 5.5rem 0 0; border-top: 1px solid var(--border-light); }
      .lw-lb-row {
        display: grid; grid-template-columns: 3rem 1fr 8rem 8rem 8rem; align-items: baseline;
        gap: 1rem; padding: 1.35rem 0; border-bottom: 1px solid var(--border-light);
      }
      .lw-lb-row--head { padding: 1rem 0; }
      .lw-lb-row--head span { font-family: var(--font-mono); font-size: 0.66rem; text-transform: uppercase; letter-spacing: 0.08em; color: var(--text-muted); }
      .lw-lb-row.is-win { background: linear-gradient(90deg, rgba(37,71,244,0.06), transparent 60%); }
      .lw-lb-rank { font-family: var(--font-mono); font-size: 0.85rem; color: var(--text-muted); font-feature-settings: 'tnum' 1; }
      .lw-lb-name { font-size: 1.05rem; font-weight: 600; color: var(--text-main); display: flex; align-items: baseline; gap: 0.6rem; }
      .lw-lb-badge { font-family: var(--font-mono); font-size: 0.58rem; font-weight: 700; letter-spacing: 0.1em; text-transform: uppercase; color: #fff; background: #2547f4; padding: 0.18rem 0.45rem; border-radius: 2px; }
      .lw-lb-kind { font-family: var(--font-mono); font-size: 0.62rem; text-transform: uppercase; letter-spacing: 0.06em; color: var(--text-muted); }
      .lw-lb-acc { font-size: clamp(1.6rem, 3vw, 2.1rem); font-weight: 600; letter-spacing: -0.03em; color: var(--text-main); font-feature-settings: 'tnum' 1; display: flex; align-items: baseline; gap: 0.5rem; }
      .lw-lb-row.is-win .lw-lb-acc { color: #2547f4; }
      .lw-lb-acc i { font-style: normal; font-size: 0.9rem; font-weight: 500; color: var(--text-muted); }
      .lw-lb-frac { font-family: var(--font-mono); font-size: 0.72rem; color: var(--text-muted); }
      .lw-lb-cell { font-size: 0.95rem; color: #c9c9d0; font-feature-settings: 'tnum' 1; }

      /* cases */
      .lw-bm-sec { margin: 9rem 0 0; }
      .lw-bm-sec .lw-mono { display: block; color: var(--text-muted); margin-bottom: 1rem; }
      .lw-bm-sec h2 { font-size: clamp(2rem, 4vw, 3rem); letter-spacing: -0.02em; margin: 0; }
      .lw-bm-sec p { color: var(--text-muted); font-size: 1rem; margin: 1rem 0 0; max-width: 560px; }

      .lw-bcase { padding: 5.5rem 0; border-bottom: 1px solid var(--border-light); }
      .lw-bcase-top { display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; flex-wrap: wrap; }
      .lw-bcase-eyebrow { color: #2547f4 !important; }
      .lw-bcase-when { font-family: var(--font-mono); font-size: 0.68rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--text-muted); }
      .lw-bcase-title { font-size: clamp(1.9rem, 4vw, 3rem); margin: 0.8rem 0 0; }
      .lw-bcase-q { color: #b7b7bf; font-size: 1.15rem; line-height: 1.6; font-style: italic; max-width: 760px; margin: 1.1rem 0 0; font-family: var(--font-display); }

      .lw-reality { margin: 2.5rem 0; padding-left: 1.5rem; border-left: 2px solid #2547f4; }
      .lw-reality-lbl { display: block; color: #2547f4 !important; margin-bottom: 0.7rem; }
      .lw-reality-h { font-size: clamp(1.5rem, 3vw, 2.1rem); margin: 0; color: var(--text-main); }
      .lw-reality-detail { color: #c2c2c9; font-size: 0.95rem; line-height: 1.6; margin: 0.7rem 0 0.5rem; max-width: 720px; }
      .lw-reality-src { font-family: var(--font-mono); font-size: 0.66rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--text-muted); }

      .lw-bcase-reports { display: flex; flex-direction: column; gap: 1.25rem; margin-top: 2.5rem; }
      .lw-bcase-models { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 1.25rem; }

      .lw-bm-cta { text-align: center; padding: 9rem 0 0; }
      .lw-bm-cta h2 { font-size: clamp(2.2rem, 5vw, 3.5rem); letter-spacing: -0.02em; margin: 0 0 2rem; }

      @media (max-width: 720px) {
        .lw-lb-row { grid-template-columns: 2rem 1fr 5rem; }
        .lw-lb-row .lw-lb-cell { display: none; }
      }
    </style>

    <nav class="lw-nav lw-nav--dark">
      <button class="lw-logo" data-go="home">LokaWorld</button>
      <div class="lw-nav-links">
        <button class="lw-nav-link" data-section="uc">Use Cases</button>
        <button class="lw-nav-link is-current" data-go="top">Benchmark</button>
        <button class="lw-btn" data-act="start">Start Simulation</button>
      </div>
    </nav>

    <main class="lw-bm-page">
      <div class="lw-bm-narrow">
        <header class="lw-bmh lw-reveal">
          <span class="lw-mono">Benchmark · predicted before, proven after</span>
          <h1 class="lw-bmh-title lw-display">LokaWorld <em>vs.</em> frontier models</h1>
          <p class="lw-bmh-sub">We ask real historical questions <em>before the outcome was known</em> and have every competitor write a full report. LokaWorld runs a live multi-agent simulation across stakeholders; the raw models answer in a single shot. Each report is then laid beside reality and scored.</p>
          <div class="lw-bm-note">Model predictions are produced by live runs — LokaWorld via its multi-agent simulation, raw models single-shot. Real outcomes and sources are the historical record.</div>
        </header>

        ${leaderboardHTML()}

        <div class="lw-bm-sec lw-reveal">
          <span class="lw-mono">Case reports</span>
          <h2 class="lw-display">Every competitor's report, scored.</h2>
          <p>Reality first, then each competitor's written analysis and forecast — graded against what actually happened.</p>
        </div>

        ${BENCHMARK.map(caseHTML).join('')}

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

  const reveals = el.querySelectorAll('.lw-reveal');
  el._onActivate = () => {
    window.scrollTo(0, 0);
    reveals.forEach((n, i) => setTimeout(() => n.classList.add('is-in'), 50 + i * 45));
  };
  el._onDeactivate = () => reveals.forEach(n => n.classList.remove('is-in'));

  return el;
}
