// Benchmark page — an ARENA of written reports. LokaWorld (multi-agent
// simulation) vs raw frontier models, each producing a full report for real
// historical cases, scored against what actually happened. Report-forward,
// not charts. Shares the dark-landing (.lw) visual system.
//
// createBenchmark({ onHome, onStart })

import '../dark-landing.css';
import { COMPETITORS, BENCHMARK, LEADERBOARD } from '../data/benchmark.js';
import { competitorCard } from './report-view.js';

const winnerId = (LEADERBOARD[0] || {}).id;

function leaderboardHTML() {
  const rows = LEADERBOARD.map((m, i) => {
    const medal = ['①', '②', '③', '④'][i] || (i + 1);
    return `<tr class="${m.id === winnerId ? 'is-win' : ''}">
      <td class="lw-lb-rank">${medal}</td>
      <td class="lw-lb-name">
        <b>${m.name}</b>
        ${m.kind === 'agent' ? '<span class="lw-lb-badge">Agent</span>' : '<span class="lw-lb-sub">model</span>'}
      </td>
      <td class="lw-lb-acc"><b>${m.accuracy}%</b><span class="lw-lb-frac"> ${m.correct}/${m.n}</span></td>
      <td>${m.medianErr === null ? '—' : m.medianErr + '%'}</td>
      <td>${m.ciPct === null ? '—' : m.ciPct + '%'}</td>
    </tr>`;
  }).join('');
  return `
    <div class="lw-lb">
      <div class="lw-lb-head">Leaderboard <span>real historical events · scored before the outcome was known</span></div>
      <table class="lw-lb-table">
        <thead><tr>
          <th>#</th><th>Competitor</th><th>Accuracy</th><th>Median error</th><th>Within 80% CI</th>
        </tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;
}

function caseHTML(c) {
  const cards = COMPETITORS
    .filter(comp => c.entries[comp.id])
    .map(comp => competitorCard({ comp, entry: c.entries[comp.id], c, win: comp.id === winnerId }))
    .join('');
  return `
    <article class="lw-bcase lw-reveal">
      <div class="lw-bcase-head">
        <div>
          <h3>${c.entity}</h3>
          <span class="lw-bcase-meta">${c.tag} · as of ${c.asOf} · horizon ${c.horizon}</span>
        </div>
      </div>
      <p class="lw-bcase-q">${c.question}</p>
      <div class="lw-reality">
        <span class="lw-reality-lbl">What actually happened</span>
        <b class="lw-reality-h">${c.actual.headline}</b>
        <p>${c.actual.detail}</p>
        <span class="lw-reality-src">Source: ${c.actual.source}</span>
      </div>
      <div class="lw-bcase-reports">${cards}</div>
    </article>`;
}

export function createBenchmark({ onHome, onStart } = {}) {
  const el = document.createElement('div');
  el.className = 'screen lw lw-bm-screen';
  el.id = 'screen-benchmark';
  el.innerHTML = `
    <style>
      .lw-bm-screen { background: #07090f; color: #cbd5e1; }
      .lw-bm-page { padding: 40px 0 80px; }
      .lw-bmh { max-width: 760px; margin: 0 auto 8px; text-align: center; }
      .lw-bmh-kicker { font-family: var(--font-mono, monospace); font-size: 12px; letter-spacing: .12em; text-transform: uppercase; color: #8b7fd0; }
      .lw-bmh-title { font-size: clamp(30px, 5vw, 46px); color: #f4f4f5; margin: 10px 0 12px; font-weight: 700; }
      .lw-bmh-title .accent { color: #a78bfa; }
      .lw-bmh-sub { color: #94a3b8; font-size: 15px; line-height: 1.6; }
      .lw-bm-note { max-width: 820px; margin: 18px auto 0; background: #1c1607; border: 1px solid #5c470f; border-radius: 8px; padding: 9px 14px; font-size: 12.5px; color: #e9c46a; }
      /* leaderboard */
      .lw-lb { max-width: 900px; margin: 26px auto 0; border: 1px solid #23293a; border-radius: 14px; background: #0e1320; overflow: hidden; }
      .lw-lb-head { padding: 14px 18px; border-bottom: 1px solid #1c2333; color: #f4f4f5; font-weight: 700; }
      .lw-lb-head span { color: #6b7688; font-weight: 400; font-size: 12px; margin-left: 6px; }
      .lw-lb-table { width: 100%; border-collapse: collapse; font-size: 14px; }
      .lw-lb-table th { text-align: left; padding: 10px 18px; color: #6b7688; font-weight: 500; font-size: 12px; }
      .lw-lb-table td { padding: 13px 18px; border-top: 1px solid #171d2b; color: #b8c1d1; }
      .lw-lb-table tr.is-win td { background: rgba(124, 92, 246, 0.07); }
      .lw-lb-rank { color: #6b7688; font-size: 16px; width: 40px; }
      .lw-lb-name b { color: #f4f4f5; }
      .lw-lb-badge { font-size: 10px; text-transform: uppercase; letter-spacing: .06em; color: #0e1320; background: linear-gradient(90deg, #c084fc, #818cf8); padding: 2px 7px; border-radius: 999px; margin-left: 8px; font-weight: 700; }
      .lw-lb-sub { color: #6b7688; font-size: 11px; margin-left: 8px; }
      .lw-lb-acc b { color: #f4f4f5; font-size: 17px; }
      .lw-lb-frac { color: #6b7688; font-size: 12px; }
      /* cases */
      .lw-bm-list { max-width: 900px; margin: 0 auto; }
      .lw-bm-sec { max-width: 900px; margin: 40px auto 6px; color: #f4f4f5; font-size: 20px; font-weight: 700; }
      .lw-bm-sec span { display: block; color: #6b7688; font-size: 13px; font-weight: 400; margin-top: 4px; }
      .lw-bcase { border-top: 1px solid #1c2333; padding: 30px 0; }
      .lw-bcase-head h3 { color: #f4f4f5; font-size: 20px; margin: 0; }
      .lw-bcase-meta { color: #6b7688; font-size: 12.5px; }
      .lw-bcase-q { color: #cbd5e1; font-size: 15px; margin: 10px 0 14px; font-style: italic; }
      .lw-reality { background: #0c1512; border: 1px solid #1f3a2c; border-radius: 12px; padding: 14px 18px; margin-bottom: 6px; }
      .lw-reality-lbl { font-size: 11px; text-transform: uppercase; letter-spacing: .08em; color: #34d399; }
      .lw-reality-h { display: block; color: #f4f4f5; font-size: 16px; margin: 4px 0 6px; }
      .lw-reality p { margin: 0 0 6px; color: #b8c1d1; font-size: 13.5px; }
      .lw-reality-src { color: #6b7688; font-size: 11.5px; }
      .lw-bcase-reports { margin-top: 8px; }
      .lw-bm-cta { max-width: 900px; margin: 50px auto 0; text-align: center; }
      .lw-bm-cta h2 { color: #f4f4f5; font-size: 26px; margin-bottom: 16px; }
    </style>

    <nav class="lw-nav lw-nav--solid">
      <button class="lw-logo" data-go="home">LokaWorld</button>
      <div class="lw-nav-links">
        <button class="lw-nav-link" data-section="uc">Use Cases</button>
        <button class="lw-nav-link is-current" data-go="top">Benchmark</button>
        <button class="lw-btn" data-act="start">Start Simulation</button>
      </div>
    </nav>

    <main class="lw-bm-page">
      <div class="lw-container">
        <header class="lw-bmh lw-reveal">
          <span class="lw-bmh-kicker">Benchmark · predicted before, proven after</span>
          <h1 class="lw-bmh-title">LokaWorld <span class="accent">vs.</span> frontier models</h1>
          <p class="lw-bmh-sub">We ask real historical questions <em>before the outcome was known</em>, and have every competitor write a full report. LokaWorld runs a multi-agent simulation across stakeholders; the raw models answer in a single shot. Then we lay each report beside reality and score it.</p>
          <div class="lw-bm-note">⚠️ Competitor predictions are MOCK_DEMO placeholders (real outcomes &amp; sources are genuine); live runs replace them from <b>${COMPETITORS.filter(c => c.kind === 'model').map(c => c.name).join(' / ')}</b>.</div>
        </header>

        ${leaderboardHTML()}

        <div class="lw-bm-sec lw-reveal">Case reports
          <span>Each competitor's report, scored against what actually happened.</span>
        </div>
        <div class="lw-bm-list">
          ${BENCHMARK.map(caseHTML).join('')}
        </div>

        <div class="lw-bm-cta lw-reveal">
          <h2>Run your own scenario.</h2>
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
    reveals.forEach((n, i) => setTimeout(() => n.classList.add('is-in'), 50 + i * 40));
  };
  el._onDeactivate = () => reveals.forEach(n => n.classList.remove('is-in'));

  return el;
}
