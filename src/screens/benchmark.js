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
// Styled to the dark-landing (.lw) system: near-black ground, Cormorant serif
// display, JetBrains mono labels, brand-blue accent, hairline rules.
//
// createBenchmark({ onHome, onStart })

import '../dark-landing.css';
import { COMPETITORS, BENCHMARK, LEADERBOARD } from '../data/benchmark.js';
import { fullReportHTML, processReplayHTML, verdictChip, fmtVal, fmtCI } from './report-view.js';

const winnerId = (LEADERBOARD[0] || {}).id;

const esc = (s) => String(s == null ? '' : s)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

const isFailed = (entry) => {
  const r = entry.report || {};
  return (!r.angles || !r.angles.length) && /^\(failed/.test(r.summary || '');
};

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

// ── one competitor's RESULT row inside a case (level 1: just the outcome) ──
function resultRowHTML(comp, entry, c) {
  if (isFailed(entry)) {
    const why = (entry.report.summary || '').replace(/^\(failed:\s*/, '').replace(/\)$/, '');
    return `
      <div class="lw-res-row is-failed">
        <span class="lw-res-name">${esc(comp.name)}<span class="lw-res-kind">model</span></span>
        <span class="lw-res-fc">—</span>
        <span class="lw-res-conf">—</span>
        <span class="lwr-verdict is-miss"><i>–</i>Did not complete</span>
        <span class="lw-res-why" title="${esc(why)}">endpoint error</span>
      </div>`;
  }
  let fc;
  if (c.type === 'match') {
    const opt = entry.choice
      ? (c.options || []).find(o => String(o).toLowerCase().includes(String(entry.choice).toLowerCase()))
      : null;
    fc = `<b>${esc(opt || entry.choice || '—')}</b>`;
  } else {
    fc = `<b>${fmtVal(entry.pred, c.unit)}</b><span class="lw-res-ci">${fmtCI(entry.ci, c.unit)}</span>`;
  }
  const badge = comp.kind === 'agent'
    ? '<span class="lw-lb-badge">Agent</span>'
    : '<span class="lw-res-kind">model</span>';
  const nDept = comp.kind === 'agent' && (entry.report?.angles?.length || 0) > 0
    ? `<button class="lw-res-btn lw-res-btn--proc" data-open="process" data-comp="${comp.id}">⦿ Process</button>` : '';
  return `
    <div class="lw-res-row${comp.kind === 'agent' ? ' is-agent' : ''}" data-open="report" data-comp="${comp.id}" role="button" tabindex="0">
      <span class="lw-res-name">${esc(comp.name)}${badge}</span>
      <span class="lw-res-fc">${fc}</span>
      <span class="lw-res-conf">${entry.confidence != null ? Number(entry.confidence).toFixed(2) : '—'}${entry.calConf != null ? `<i class="lw-res-cal" title="calibrated: observed hit rate of this confidence bin">→${Number(entry.calConf).toFixed(2)}</i>` : ''}</span>
      ${verdictChip(entry, c)}
      <span class="lw-res-acts">
        ${nDept}
        <button class="lw-res-btn" data-open="report" data-comp="${comp.id}">Report →</button>
      </span>
    </div>`;
}

// ── one case: question + reality + result rows (reports live in the modal) ──
function caseHTML(c) {
  const rows = COMPETITORS.filter(x => c.entries[x.id])
    .map(x => resultRowHTML(x, c.entries[x.id], c)).join('');
  return `
    <article class="lw-bcase lw-reveal" data-case="${c.id}">
      <div class="lw-bcase-top">
        <span class="lw-mono lw-bcase-eyebrow">${c.tag}</span>
        <span class="lw-bcase-when">as of ${c.asOf} · horizon ${c.horizon}</span>
      </div>
      <h3 class="lw-bcase-title lw-display">${c.entity}</h3>
      <p class="lw-bcase-q">${esc(c.question)}</p>

      <div class="lw-reality">
        <span class="lw-mono lw-reality-lbl">What actually happened</span>
        <p class="lw-reality-h lw-display">${esc(c.actual.headline)}</p>
        <p class="lw-reality-detail">${esc(c.actual.detail)}</p>
        <span class="lw-reality-src">${esc(c.actual.source)}</span>
      </div>

      <div class="lw-res">
        <div class="lw-res-row lw-res-row--head">
          <span>Competitor</span><span>Forecast</span><span>Conf.</span><span>Verdict</span><span></span>
        </div>
        ${rows}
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

      .lw-bcase { padding: 5rem 0; border-bottom: 1px solid var(--border-light); }
      .lw-bcase-top { display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; flex-wrap: wrap; }
      .lw-bcase-eyebrow { color: #2547f4 !important; }
      .lw-bcase-when { font-family: var(--font-mono); font-size: 0.68rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--text-muted); }
      .lw-bcase-title { font-size: clamp(1.9rem, 4vw, 3rem); margin: 0.8rem 0 0; }
      .lw-bcase-q { color: #b7b7bf; font-size: 1.1rem; line-height: 1.6; font-style: italic; max-width: 760px; margin: 1.1rem 0 0; font-family: var(--font-display); }

      .lw-reality { margin: 2.2rem 0; padding-left: 1.5rem; border-left: 2px solid #2547f4; }
      .lw-reality-lbl { display: block; color: #2547f4 !important; margin-bottom: 0.7rem; }
      .lw-reality-h { font-size: clamp(1.4rem, 2.6vw, 1.9rem); margin: 0; color: var(--text-main); }
      .lw-reality-detail { color: #c2c2c9; font-size: 0.92rem; line-height: 1.6; margin: 0.6rem 0 0.45rem; max-width: 720px; }
      .lw-reality-src { font-family: var(--font-mono); font-size: 0.64rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--text-muted); }

      /* results table (level 1) */
      .lw-res { margin-top: 2rem; border-top: 1px solid var(--border-light); }
      .lw-res-row {
        display: grid; grid-template-columns: minmax(11rem, 1.2fr) minmax(10rem, 1fr) 4rem minmax(9rem, 1fr) auto;
        gap: 1rem; align-items: center; padding: 1.05rem 0.6rem;
        border-bottom: 1px solid var(--border-light);
      }
      .lw-res-row[data-open] { cursor: pointer; transition: background 0.25s var(--ease-out-expo, ease-out); }
      .lw-res-row[data-open]:hover { background: rgba(255, 255, 255, 0.025); }
      .lw-res-row.is-agent { background: linear-gradient(90deg, rgba(37,71,244,0.05), transparent 55%); box-shadow: inset 2px 0 0 #2547f4; }
      .lw-res-row.is-agent:hover { background: linear-gradient(90deg, rgba(37,71,244,0.09), transparent 55%); }
      .lw-res-row.is-failed { opacity: 0.45; }
      .lw-res-row--head { padding: 0.7rem 0.6rem; cursor: default; }
      .lw-res-row--head span { font-family: var(--font-mono); font-size: 0.64rem; text-transform: uppercase; letter-spacing: 0.08em; color: var(--text-muted); }
      .lw-res-name { font-size: 0.98rem; font-weight: 600; color: var(--text-main); display: flex; align-items: baseline; gap: 0.55rem; }
      .lw-res-kind { font-family: var(--font-mono); font-size: 0.6rem; text-transform: uppercase; letter-spacing: 0.06em; color: var(--text-muted); }
      .lw-res-fc { color: var(--text-main); font-feature-settings: 'tnum' 1; }
      .lw-res-fc b { font-size: 1.15rem; font-weight: 600; letter-spacing: -0.01em; color: #7d96ff; }
      .lw-res-ci { display: block; font-family: var(--font-mono); font-size: 0.66rem; color: var(--text-muted); margin-top: 0.1rem; }
      .lw-res-conf { font-family: var(--font-mono); font-size: 0.78rem; color: #c9c9d0; font-feature-settings: 'tnum' 1; }
      .lw-res-cal { font-style: normal; font-size: 0.66rem; color: #7d96ff; margin-left: 0.25rem; }
      .lw-res-why { font-family: var(--font-mono); font-size: 0.62rem; color: var(--text-muted); }
      .lw-res-acts { display: flex; gap: 0.5rem; justify-content: flex-end; }
      .lw-res-btn {
        font-family: var(--font-mono); font-size: 0.62rem; letter-spacing: 0.06em; text-transform: uppercase;
        color: var(--text-muted); background: none; border: 1px solid var(--border-med);
        padding: 0.42rem 0.75rem; cursor: pointer; transition: all 0.25s var(--ease-out-expo, ease-out);
        white-space: nowrap;
      }
      .lw-res-btn:hover { color: var(--text-main); border-color: rgba(255,255,255,0.4); }
      .lw-res-btn--proc { color: #7d96ff; border-color: rgba(37,71,244,0.45); }
      .lw-res-btn--proc:hover { color: #a8b9ff; border-color: #2547f4; background: rgba(37,71,244,0.08); }

      /* the drill-down modal (levels 2 & 3) */
      .lw-bmodal { position: fixed; inset: 0; z-index: 300; display: none; }
      .lw-bmodal.is-open { display: block; }
      .lw-bmodal-bg { position: absolute; inset: 0; background: rgba(3, 3, 4, 0.78); backdrop-filter: blur(8px); }
      .lw-bmodal-panel {
        position: absolute; inset: 4vh 0 0 0; margin: 0 auto; max-width: 920px; width: min(94vw, 920px);
        background: #0A0A0C; border: 1px solid var(--border-med); border-bottom: none;
        display: flex; flex-direction: column; max-height: 96vh;
        animation: lwBmUp 0.45s cubic-bezier(0.16, 1, 0.3, 1);
      }
      @keyframes lwBmUp { from { transform: translateY(4vh); opacity: 0; } to { transform: none; opacity: 1; } }
      .lw-bmodal-top {
        display: flex; align-items: center; justify-content: space-between; gap: 1rem;
        padding: 1.15rem 1.9rem; border-bottom: 1px solid var(--border-light); flex-wrap: wrap;
      }
      .lw-bmodal-case { font-family: var(--font-mono); font-size: 0.66rem; text-transform: uppercase; letter-spacing: 0.07em; color: var(--text-muted); }
      .lw-bmodal-case b { color: var(--text-main); font-weight: 600; }
      .lw-bmodal-x {
        background: none; border: 1px solid var(--border-med); color: var(--text-muted);
        font-size: 0.95rem; line-height: 1; padding: 0.45rem 0.7rem; cursor: pointer;
        transition: all 0.2s ease-out;
      }
      .lw-bmodal-x:hover { color: var(--text-main); border-color: rgba(255,255,255,0.4); }
      .lw-bmodal-tabs { display: flex; gap: 0; padding: 0 1.9rem; border-bottom: 1px solid var(--border-light); }
      .lw-bmodal-tab {
        font-family: var(--font-mono); font-size: 0.66rem; letter-spacing: 0.08em; text-transform: uppercase;
        color: var(--text-muted); background: none; border: none; border-bottom: 2px solid transparent;
        padding: 0.9rem 0; margin-right: 2rem; cursor: pointer; transition: color 0.2s ease-out;
      }
      .lw-bmodal-tab:hover { color: var(--text-main); }
      .lw-bmodal-tab.is-on { color: var(--text-main); border-bottom-color: #2547f4; }
      .lw-bmodal-body { overflow-y: auto; padding: 1.9rem; overscroll-behavior: contain; }

      .lw-bm-cta { text-align: center; padding: 9rem 0 0; }
      .lw-bm-cta h2 { font-size: clamp(2.2rem, 5vw, 3.5rem); letter-spacing: -0.02em; margin: 0 0 2rem; }

      @media (max-width: 760px) {
        .lw-lb-row { grid-template-columns: 2rem 1fr 5rem; }
        .lw-lb-row .lw-lb-cell { display: none; }
        .lw-res-row { grid-template-columns: 1fr auto; row-gap: 0.4rem; }
        .lw-res-row--head { display: none; }
        .lw-res-conf { display: none; }
        .lw-bmodal-panel { inset: 2vh 0 0 0; width: 100vw; }
        .lw-bmodal-top, .lw-bmodal-body { padding-left: 5vw; padding-right: 5vw; }
        .lw-bmodal-tabs { padding-left: 5vw; }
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
          <p class="lw-bmh-sub">We ask real historical questions <em>before the outcome was known</em> and have every competitor commit to a number. LokaWorld runs a live multi-agent simulation across stakeholders; the raw models answer in a single shot. Every forecast is laid beside reality and scored — open any row for the full report and the simulation that produced it.</p>
          <div class="lw-bm-note">Model predictions are produced by live runs — LokaWorld via its multi-agent simulation, raw models single-shot. Real outcomes and sources are the historical record.</div>
        </header>

        ${leaderboardHTML()}

        <div class="lw-bm-sec lw-reveal">
          <span class="lw-mono">Case results</span>
          <h2 class="lw-display">Every forecast, scored against reality.</h2>
          <p>Reality first, then each competitor's call. Open a row to read the full report — and for LokaWorld, to replay the simulation behind it.</p>
        </div>

        ${BENCHMARK.map(caseHTML).join('')}

        <div class="lw-bm-cta lw-reveal">
          <h2 class="lw-display">Run your own scenario.</h2>
          <button class="lw-btn" data-act="start">Start Simulation</button>
        </div>
      </div>
    </main>

    <div class="lw-bmodal" aria-modal="true" role="dialog">
      <div class="lw-bmodal-bg" data-close></div>
      <div class="lw-bmodal-panel">
        <div class="lw-bmodal-top">
          <span class="lw-bmodal-case"></span>
          <button class="lw-bmodal-x" data-close>✕ Close</button>
        </div>
        <div class="lw-bmodal-tabs"></div>
        <div class="lw-bmodal-body"></div>
      </div>
    </div>
  `;

  // ── modal wiring ────────────────────────────────────────────────────────
  const modal = el.querySelector('.lw-bmodal');
  const mCase = modal.querySelector('.lw-bmodal-case');
  const mTabs = modal.querySelector('.lw-bmodal-tabs');
  const mBody = modal.querySelector('.lw-bmodal-body');
  let mCtx = null; // { c, comp, entry }

  const renderTab = (tab) => {
    if (!mCtx) return;
    mTabs.querySelectorAll('.lw-bmodal-tab').forEach(t =>
      t.classList.toggle('is-on', t.dataset.tab === tab));
    mBody.innerHTML = tab === 'process'
      ? processReplayHTML(mCtx)
      : fullReportHTML({ ...mCtx, win: mCtx.comp.id === winnerId });
    mBody.scrollTop = 0;
  };

  const openModal = (caseId, compId, tab) => {
    const c = BENCHMARK.find(x => x.id === caseId);
    const comp = COMPETITORS.find(x => x.id === compId);
    const entry = c && comp ? c.entries[comp.id] : null;
    if (!entry || isFailed(entry)) return;
    mCtx = { c, comp, entry };
    mCase.innerHTML = `<b>${esc(comp.name)}</b> · ${esc(c.entity)} · as of ${esc(c.asOf)}`;
    const hasProcess = comp.kind === 'agent' && (entry.report?.angles?.length || 0) > 0;
    mTabs.innerHTML = `
      <button class="lw-bmodal-tab" data-tab="report">Report</button>
      ${hasProcess ? '<button class="lw-bmodal-tab" data-tab="process">Simulation process</button>' : ''}`;
    mTabs.querySelectorAll('.lw-bmodal-tab').forEach(t =>
      t.addEventListener('click', () => renderTab(t.dataset.tab)));
    renderTab(tab === 'process' && hasProcess ? 'process' : 'report');
    modal.classList.add('is-open');
    document.documentElement.style.overflow = 'hidden';
  };

  const closeModal = () => {
    modal.classList.remove('is-open');
    document.documentElement.style.overflow = '';
    mCtx = null;
  };

  modal.querySelectorAll('[data-close]').forEach(b => b.addEventListener('click', closeModal));
  const onKey = (e) => { if (e.key === 'Escape' && modal.classList.contains('is-open')) closeModal(); };

  // result-row clicks (event delegation: rows + buttons)
  el.addEventListener('click', (e) => {
    const trigger = e.target.closest('[data-open]');
    if (!trigger || !el.contains(trigger)) return;
    const row = trigger.closest('.lw-res-row');
    const art = trigger.closest('.lw-bcase');
    if (!row || !art) return;
    e.stopPropagation();
    openModal(art.dataset.case, (trigger.dataset.comp || row.dataset.comp), trigger.dataset.open);
  });

  el.querySelectorAll('[data-go="home"]').forEach(b => b.addEventListener('click', () => onHome && onHome()));
  el.querySelectorAll('[data-go="top"]').forEach(b => b.addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'smooth' })));
  el.querySelectorAll('[data-act="start"]').forEach(b => b.addEventListener('click', () => onStart && onStart()));
  el.querySelectorAll('[data-section]').forEach(b => b.addEventListener('click', () => window.dispatchEvent(new CustomEvent('loka:go-section', { detail: { section: b.dataset.section } }))));

  const reveals = el.querySelectorAll('.lw-reveal');
  el._onActivate = () => {
    window.scrollTo(0, 0);
    document.addEventListener('keydown', onKey);
    reveals.forEach((n, i) => setTimeout(() => n.classList.add('is-in'), 50 + i * 45));
  };
  el._onDeactivate = () => {
    document.removeEventListener('keydown', onKey);
    closeModal();
    reveals.forEach(n => n.classList.remove('is-in'));
  };

  return el;
}
