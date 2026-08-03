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
import { TASK as RIF_TASK, HEADLINES as RIF_HEADLINES, COLUMNS as RIF_COLUMNS } from '../data/rif_benchmark.js';
import { TASK as LUX_TASK, HEADLINES as LUX_HEADLINES, COLUMNS as LUX_COLUMNS } from '../data/luxury_benchmark.js';
import { TASK as TRD_TASK, HEADLINES as TRD_HEADLINES, COLUMNS as TRD_COLUMNS } from '../data/trade_benchmark.js';
import { TASK as SEP_TASK, HEADLINES as SEP_HEADLINES, COLUMNS as SEP_COLUMNS } from '../data/sep_benchmark.js';

const esc = (s) => String(s == null ? '' : s)
  .replace(/&(?!(?:amp|lt|gt|quot|#\d+);)/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

// `rank` and the detail page's own eyebrow have to agree — a card numbered 01
// that opens a page titled "Benchmark 02" reads as a mistake. With the Vancouver
// card withdrawn this is the only case on the hub, so both were set to 01.
// Vancouver's page carries no number of its own, so nothing collides.
const BENCH_CASES = [
  {
    rank: '01',
    kicker: 'Labour · policy · US federal workforce reductions',
    question: RIF_TASK.question,
    // Three predictors here, not two: REMI published a dated forecast of the
    // same shock, so it joins as an industry comparator. "Compared", not
    // "Engines" — REMI never received the prompt and was never run.
    engines: ['LokaWorld', 'MiroFish', 'REMI'],
    enginesLabel: 'Compared',
    status: 'Live',
    // The one benchmark with ground truth — fifteen months of BLS, BEA and
    // Census data now settle part of it. Worth flagging on the card.
    badge: 'Checked against observed data',
    // The default footnote is wrong for this card: its right-hand column is not
    // read off any run log.
    foot: 'Forecasts read off run logs and output artifacts · observed column from BLS, BEA and Brookings, all published after the forecast date.',
    open: 'loka:open-rif-benchmark',
  },
  {
    rank: '02',
    kicker: 'Consumer · demand · global personal luxury goods',
    question: LUX_TASK.question,
    // Two entrants, not three: MiroFish was not run on this task. McKinsey is a
    // dated publication rather than a run, same as REMI above.
    engines: ['LokaWorld', 'McKinsey'],
    enginesLabel: 'Compared',
    status: 'Live',
    badge: 'Checked against observed data',
    // The honest headline for this card. "Both wrong" is the finding, and
    // burying it would make the page look like a win it is not.
    foot: 'Both forecasts missed — the outturn was a 19-point contraction nobody called. Scored on the one cell where both published a number, plus the regional ordering.',
    open: 'loka:open-luxury-benchmark',
  },
  {
    rank: '03',
    kicker: 'Trade · logistics · supply chain · world merchandise trade volume',
    question: TRD_TASK.question,
    engines: ['LokaWorld', 'WTO'],
    enginesLabel: 'Compared',
    status: 'Live',
    badge: 'Checked against observed data',
    // The one case where the comparator also publishes the ruler. Worth
    // flagging on the card: it is why this page carries no basis caveat.
    foot: 'The WTO published both the forecast and the statistic that settles it — no definitional gap to argue about. A draw: both missed 2023 in the same direction, both were accurate on 2024.',
    open: 'loka:open-trade-benchmark',
  },
  {
    rank: '04',
    kicker: 'Economics · finance · US macroeconomy 2024',
    question: SEP_TASK.question,
    engines: ['LokaWorld', 'FOMC SEP'],
    enginesLabel: 'Compared',
    status: 'Live',
    badge: 'Checked against observed data',
    // The strongest single result on the site, and the reason is checkable in
    // one line: the SEP publishes all nineteen projections.
    foot: 'On 2024 growth the outturn landed at the exact top of the Committee\'s full nineteen-participant range — nobody on the FOMC forecast a number that high. The engine was 0.2 points out, the Fed 1.1.',
    open: 'loka:open-sep-benchmark',
  },
  // Benchmark 01 — Vancouver FIFA World Cup 2026 — is off the hub for now. Its
  // detail page is untouched and still live at #engine-benchmark; only the card
  // is withdrawn, so restoring it is uncommenting this entry. The two-engine
  // renderers below (answerRow, comparisonTable, buildRows) are kept for the
  // same reason — they are this case's body and nothing else uses them.
  // {
  //   rank: '01',
  //   kicker: 'Public finance · event · Vancouver FIFA World Cup 2026',
  //   question: TASK.question,   // shared verbatim with the detail page + landing card
  //   engines: ['LokaWorld', 'MiroFish'],
  //   status: 'Live',
  //   open: 'loka:open-engine-benchmark',
  // },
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

// ── Card 02 body — three predictors against a reference ──────────────────
// Card 01's body is the two-tile answer plus the HIGHLIGHTS table, which is
// specific to a two-engine comparison. The RIF case has three predictors and
// an observed-data column, so it gets its own compact summary rather than
// being forced through the same renderer.
// Shared by both reference-column cases. Was rifSummary() with the data
// hard-wired; benchmark 03 has the identical shape (predictors + a reference)
// and duplicating 60 lines to change three strings was the wrong trade.
function benchSummary(COLS, ROWS, { comparator, help }) {
  const engines = COLS.filter(c => c.kind === 'engine');
  const engMod = ['loka', 'remi', 'mf'];
  // REMI is a dated publication, not a run — the detail page's Measured table
  // already tags it this way, and this card was the one place still calling it
  // an engine.
  const head = engines.map((c, i) =>
    `<th class="bh-tbl-eng bh-tbl-eng--${engMod[i] || 'mf'}"><span class="bh-tbl-eng-tag">${
      c.key === 'remi' ? 'Comparator' : 'Engine'}</span>${esc(c.short)}</th>`
  ).join('');

  const rows = ROWS.map(h => {
    // A forecast carrying `comparable: false` answered a different quantity than
    // the reference measures. Flat cells invited the one comparison the detail
    // page tells readers not to make — on the employment row that reads as
    // "REMI nearly nailed it, LokaWorld was half", which is not a finding.
    const offBasis = engines.some(c => h[c.key] && h[c.key].value != null && h[c.key].comparable === false);

    const cells = engines.map(c => {
      const d = h[c.key] || {};
      if (d.value == null) return `<td class="bh-tbl-v bh-tbl-v--na">not produced</td>`;
      const off = d.comparable === false;
      return `<td class="bh-tbl-v${off ? ' bh-tbl-v--off' : ''}"${
        off && d.scope ? ` title="${esc(d.scope)}"` : ''}>${esc(d.band || d.value)}</td>`;
    }).join('');

    // Two kinds of absent reference, and they are not the same claim: a
    // `settled: false` row can never be observed, a 'pending' one is simply not
    // published yet. Both used to render as "pending", which told a reader the
    // US ratio was on its way when nothing can ever settle it.
    const a = h.actual || {};
    const ref = (a.band || a.value) != null
      ? `<td class="bh-tbl-v bh-tbl-v--ref">${esc(a.band || a.value)}</td>`
      : `<td class="bh-tbl-v bh-tbl-v--ref"><span class="bh-tbl-pending">${
          h.settled === false ? 'not observable' : 'not yet published'}</span></td>`;

    return `<tr><td class="bh-tbl-metric">${esc(h.label)}${
      offBasis ? '<span class="bh-tbl-flag">not scored · different basis</span>' : ''
    }</td>${cells}${ref}</tr>`;
  }).join('');

  // Same .bh-tbl skin as the World Cup card — extra column colours (REMI,
  // Observed) and not-produced/pending states are the only additions.
  return `
    <div class="bh-answer">
      <span class="bh-score-label">The numbers</span>
      <p class="bh-answer-help">${help}</p>
      <div class="bh-tbl-wrap">
        <table class="bh-tbl bh-tbl--rif">
          <thead><tr>
            <th class="bh-tbl-metric"></th>
            ${head}
            <th class="bh-tbl-eng bh-tbl-eng--actual"><span class="bh-tbl-eng-tag">Observed</span>Actual</th>
          </tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
    </div>`;
}

function caseCard(c) {
  const CLS = ['loka', 'mf', 'remi'];
  const engines = c.engines.map((e, j) =>
    `<span class="bh-eng bh-eng--${CLS[j] || 'mf'}">${esc(e)}</span>`
  ).join('<span class="bh-vs">vs.</span>');

  let body;
  if (c.open === 'loka:open-rif-benchmark') {
    body = benchSummary(RIF_COLUMNS, RIF_HEADLINES, {
      comparator: 'remi',
      help: 'Four figures were asked for and observation settles two. The fifth row was not asked for — it is the quantity REMI was built to produce, kept so the metrics are not chosen to favour one side. The right-hand column is what happened, not a fourth entrant.',
    });
  } else if (c.open === 'loka:open-luxury-benchmark') {
    body = benchSummary(LUX_COLUMNS, LUX_HEADLINES, {
      comparator: 'mckinsey',
      help: 'Four figures were asked for. Only China has a number on both sides — McKinsey published no global luxury figure, and the reference reports Europe and the US qualitatively. The right-hand column is what happened, not a third entrant.',
    });
  } else if (c.open === 'loka:open-trade-benchmark') {
    body = benchSummary(TRD_COLUMNS, TRD_HEADLINES, {
      comparator: 'wto',
      help: 'Two years, both settled by the WTO\'s own later measurement — the same institution published the forecast and the statistic that checks it. The right-hand column is what happened, not a third entrant.',
    });
  } else if (c.open === 'loka:open-sep-benchmark') {
    body = benchSummary(SEP_COLUMNS, SEP_HEADLINES, {
      comparator: 'sep',
      help: 'Four cells, all settled by BEA, BLS and the Fed\'s own realised target range. The comparator is the median of nineteen FOMC participants — the Fed\'s own forecast, not a survey it publishes for others.',
    });
  } else {
    body = HIGHLIGHTS.filter(m => m.kind === 'answer').map(answerRow).join('') + comparisonTable();
  }

  return `
    <button class="bh-case lw-reveal" data-open="${esc(c.open)}" aria-label="Open the ${esc(c.question)} comparison">
      <div class="bh-case-head">
        <div class="bh-case-id">
          <span class="bh-case-rank">${esc(c.rank)}</span>
          <div>
            <span class="bh-case-kicker">${esc(c.kicker)}</span>
            <span class="bh-case-title lw-display">${esc(c.question)}</span>
            <span class="bh-engines"><span class="bh-engines-lbl">${esc(c.enginesLabel || 'Engines')}</span>${engines}</span>
          </div>
        </div>
        <div class="bh-case-tags">
          ${c.badge ? `<span class="bh-badge">${esc(c.badge)}</span>` : ''}
          <span class="bh-status">${esc(c.status)}</span>
        </div>
      </div>
      <div class="bh-score">${body}</div>
      <div class="bh-case-foot">
        <span class="bh-foot-note">${esc(c.foot || 'Numbers and marks read off run logs and output artifacts.')}</span>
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
