// Benchmark hub (screen index 8) — an index of engine-comparison cases.
//
// Display follows artificialanalysis.ai's model-comparison page, whose clearest
// element is a plain comparison TABLE: metric | LokaWorld | MiroFish | a one-line
// "how to read it". No scores to decode, no metaphor — it works with exactly two
// engines and explains itself. The headline "core answer" stays as two tiles.
//
// Rows come straight from HIGHLIGHTS (single source):
//   · kind:'answer' → the two headline tiles (with per-run breakdown).
//   · kind:'stat'   → a numeric row (values + auto-composed read).
//   · kind:'matrix' → each capability becomes a ✓/✗ row (its note is the read).
// Unknown/!shaped entries are skipped, never crash.
//
// The old "Simulated vs. Reality" backtest is retired from view (still in git).
//
// createBenchmark({ onHome, onStart })

import '../dark-landing.css';
import { HIGHLIGHTS, TASK } from '../data/engine_benchmark.js';

const esc = (s) => String(s == null ? '' : s)
  .replace(/&(?!(?:amp|lt|gt|quot|#\d+);)/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

const BENCH_CASES = [
  {
    rank: '01',
    kicker: 'Public finance · event · Vancouver FIFA World Cup 2026',
    question: TASK.question,   // shared verbatim with the detail page + landing card
    engines: ['LokaWorld', 'MiroFish'],
    status: 'Live',
    open: 'loka:open-engine-benchmark',
  },
];

// ── kind:'answer' — two conclusion tiles with a per-run breakdown ─────────
function answerRow(m) {
  const tile = (key, d) => {
    const good = !d.negative;
    return `
    <div class="bh-ans bh-ans--${key === 'loka' ? 'loka' : 'mf'}${d.negative ? ' is-neg' : ''}">
      <div class="bh-ans-top">
        <span class="bh-ans-eng">${esc(key === 'loka' ? 'LokaWorld' : 'MiroFish')}</span>
        <span class="bh-ans-tag ${good ? 'is-good' : 'is-bad'}">${good ? 'Consistent' : 'Unstable'}</span>
      </div>
      <span class="bh-ans-val">${esc(d.value)}</span>
      ${Array.isArray(d.runs) && d.runs.length ? `<div class="bh-ans-runs">${d.runs.map(r => `<span class="bh-ans-run"><em>${esc(r.k)}</em> ${esc(r.v)}</span>`).join('')}</div>` : ''}
      ${d.label ? `<span class="bh-ans-note">${esc(d.label)}</span>` : ''}
    </div>`;
  };
  return `
    <div class="bh-answer">
      <span class="bh-score-label">The core answer</span>
      <p class="bh-answer-help">The same question, put to both engines — did each return one clear, stable answer? LokaWorld gave the same result on a repeat run; MiroFish gave a different one each time.</p>
      <div class="bh-answer-tiles">${tile('loka', m.loka)}${tile('mirofish', m.mirofish)}</div>
    </div>`;
}

// ── AA-style comparison table ────────────────────────────────────────────
function buildRows() {
  const rows = [];
  HIGHLIGHTS.forEach(h => {
    if (h.kind === 'stat' && h.loka && h.mirofish && h.loka.value != null && h.mirofish.value != null) {
      const invert = !!h.invert || /lower is better/i.test(h.note || '');
      const unit = /minute/i.test(h.note || '') ? ' min' : '';
      const L = Number(h.loka.value), M = Number(h.mirofish.value);
      const tie = L === M;
      const lokaWins = invert ? L <= M : L >= M;
      const win = lokaWins ? 'LokaWorld' : 'MiroFish';
      const read = tie
        ? `Even — both ${h.loka.value}${unit}.`
        : `${win} leads, ${lokaWins ? h.loka.value : h.mirofish.value}${unit} to ${lokaWins ? h.mirofish.value : h.loka.value}${unit}.`;
      rows.push({
        kind: 'num', metric: h.title,
        loka: `${h.loka.value}${unit}`, mirofish: `${h.mirofish.value}${unit}`,
        lokaWins, tie, read,
      });
    } else if (h.kind === 'matrix' && Array.isArray(h.rows)) {
      h.rows.forEach(r => rows.push({
        kind: 'bool', metric: r.label,
        loka: r.loka === true, mirofish: r.mirofish === true,
        lokaWins: r.loka === true && r.mirofish !== true,
        tie: (r.loka === true) === (r.mirofish === true),
        read: r.note || '',
      }));
    }
  });
  return rows;
}

function markCell(v) {
  return v ? '<span class="bh-tbl-yes">✓</span>' : '<span class="bh-tbl-no">✕</span>';
}

function comparisonTable() {
  const rows = buildRows();
  if (!rows.length) return '';
  const body = rows.map(r => `
    <tr>
      <td class="bh-tbl-metric">${esc(r.metric)}</td>
      <td class="bh-tbl-v${r.lokaWins && !r.tie ? ' is-win is-win--loka' : ''}">${r.kind === 'bool' ? markCell(r.loka) : esc(r.loka)}</td>
      <td class="bh-tbl-v${!r.lokaWins && !r.tie ? ' is-win is-win--mf' : ''}">${r.kind === 'bool' ? markCell(r.mirofish) : esc(r.mirofish)}</td>
      <td class="bh-tbl-read">${esc(r.read)}</td>
    </tr>`).join('');
  return `
    <span class="bh-score-label bh-score-label--hi">Side by side</span>
    <div class="bh-tbl-wrap">
      <table class="bh-tbl">
        <thead><tr>
          <th class="bh-tbl-metric"></th>
          <th class="bh-tbl-eng bh-tbl-eng--loka"><span class="bh-tbl-eng-tag">Engine</span>LokaWorld</th>
          <th class="bh-tbl-eng bh-tbl-eng--mf"><span class="bh-tbl-eng-tag">Engine</span>MiroFish</th>
          <th class="bh-tbl-read bh-tbl-read--head">How to read it</th>
        </tr></thead>
        <tbody>${body}</tbody>
      </table>
    </div>`;
}

function caseCard(c) {
  const engines = c.engines.map((e, j) =>
    `<span class="bh-eng bh-eng--${j === 0 ? 'loka' : 'mf'}">${esc(e)}</span>`
  ).join('<span class="bh-vs">vs.</span>');

  const answers = HIGHLIGHTS.filter(m => m.kind === 'answer').map(answerRow).join('');

  return `
    <button class="bh-case lw-reveal" data-open="${esc(c.open)}" aria-label="Open the ${esc(c.question)} comparison">
      <div class="bh-case-head">
        <div class="bh-case-id">
          <span class="bh-case-rank">${esc(c.rank)}</span>
          <div>
            <span class="bh-case-kicker">${esc(c.kicker)}</span>
            <span class="bh-case-title lw-display">${esc(c.question)}</span>
            <span class="bh-engines"><span class="bh-engines-lbl">Engines</span>${engines}</span>
          </div>
        </div>
        <span class="bh-status">${esc(c.status)}</span>
      </div>
      <div class="bh-score">
        ${answers}
        ${comparisonTable()}
      </div>
      <div class="bh-case-foot">
        <span class="bh-foot-note">Numbers and marks read off run logs and output artifacts.</span>
        <span class="bh-case-go">View the full comparison <i>&rarr;</i></span>
      </div>
    </button>`;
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
      <div class="lw-container bh-wrap">
        <header class="bh-head lw-reveal">
          <span class="bh-kicker">Benchmarks</span>
          <h1 class="bh-title lw-display">How Loka compares.</h1>
          <p class="bh-sub">Each scenario is put to competing simulation engines as one identical task on the same evidence pack. We publish the full result — coverage, sourcing, reproducibility and output integrity — including where Loka falls short.</p>
        </header>

        <div class="bh-list">${BENCH_CASES.map(caseCard).join('')}</div>

        <p class="bh-more lw-reveal">More scenarios coming soon — Hong Kong stablecoin hub · Saudi non-oil program.</p>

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
  el.querySelectorAll('[data-open]').forEach(b => b.addEventListener('click', () => window.dispatchEvent(new CustomEvent(b.dataset.open))));

  const reveals = el.querySelectorAll('.lw-reveal');
  el._onActivate = () => {
    window.scrollTo(0, 0);
    reveals.forEach((n, i) => setTimeout(() => n.classList.add('is-in'), 60 + i * 60));
  };
  el._onDeactivate = () => {
    reveals.forEach(n => n.classList.remove('is-in'));
  };

  return el;
}
