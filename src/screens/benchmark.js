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
import * as echarts from 'echarts/core';
import { BarChart } from 'echarts/charts';
import { GridComponent, TooltipComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import { HIGHLIGHTS, TASK } from '../data/engine_benchmark.js';
import { TASK as RIF_TASK, HEADLINES as RIF_HEADLINES, COLUMNS as RIF_COLUMNS } from '../data/rif_benchmark.js';
import { TASK as LUX_TASK, HEADLINES as LUX_HEADLINES, COLUMNS as LUX_COLUMNS } from '../data/luxury_benchmark.js';
import { TASK as TRD_TASK, HEADLINES as TRD_HEADLINES, COLUMNS as TRD_COLUMNS } from '../data/trade_benchmark.js';
import { TASK as SEP_TASK, HEADLINES as SEP_HEADLINES, COLUMNS as SEP_COLUMNS } from '../data/sep_benchmark.js';
import { TASK as GLD_TASK, HEADLINES as GLD_HEADLINES, COLUMNS as GLD_COLUMNS } from '../data/gold_benchmark.js';
import { TASK as W19_TASK, HEADLINES as W19_HEADLINES, COLUMNS as W19_COLUMNS } from '../data/wto2019_benchmark.js';

// Null baselines, imported per case so the hub charts can rank a forecast
// against the cheapest defensible rule the same way the detail pages do. Passed
// into benchSummary explicitly rather than looked up by comparator key: cases 03
// and 06 are BOTH scored against `wto`, so a comparator-keyed map silently gave
// the 2019 card the 2023/2024 case's nulls and dropped its own three.
import { NULLS as RIF_NULLS } from '../data/rif_benchmark.js';
import { NULLS as LUX_NULLS } from '../data/luxury_benchmark.js';
import { NULLS as TRD_NULLS } from '../data/trade_benchmark.js';
import { NULLS as SEP_NULLS } from '../data/sep_benchmark.js';
import { NULLS as GLD_NULLS } from '../data/gold_benchmark.js';
import { NULLS as W19_NULLS } from '../data/wto2019_benchmark.js';
// Benchmark 02 as of August 2026 — the World Bank's copper and nickel forecasts.
// It took the slot the McKinsey luxury case held; that case's imports stay above
// because its page is still reachable, only its hub card is withdrawn.
import { TASK as MTL_TASK, HEADLINES as MTL_HEADLINES, COLUMNS as MTL_COLUMNS, NULLS as MTL_NULLS } from '../data/metals_benchmark.js';

const nullRows = (N) => ((N && N.rows) || []);

echarts.use([BarChart, GridComponent, TooltipComponent, CanvasRenderer]);

// The detail pages' palette and type, as literals. Importing their stylesheets
// into the hub would drop a second cascade on top of dark-landing.css, which is
// what styles every bh-* class on this screen — so the charts borrow the look
// without the CSS.
const CH = {
  loka: '#7f4bf3', comparator: '#cc785c', actual: '#2f7d4f',
  // Every colour key the six data files actually use, so a card with three
  // entrants does not paint two of them the same. Collapsing everything
  // non-Loka to one orange was fine while each case had a single comparator;
  // the SEP card now carries the FOMC's projections AND the New York Fed's
  // DSGE, and they are different kinds of thing.
  remi: '#cc785c', mirofish: '#1f1f1f', dsge: '#1f1f1f',
  faint: '#949494', line: '#d9d9d9', soft: '#ececec', pend: '#c4c4c4',
};
const CH_SANS = "suisseIntl, Inter, ui-sans-serif, system-ui, sans-serif";
const CH_MONO = "ui-monospace, 'JetBrains Mono', Menlo, monospace";

// Gold is the one case scored in dollars; everything else is percentage points.
const chFmt = (v, unit) => (unit === '%' ? `${v}%`
  : unit === '$' ? `$${Number(v).toLocaleString('en-US')}`
  : String(v));

// Charts register at template time and instantiate on activate — echarts
// measures zero width while the screen is display:none. Prefixed bhch so the ids
// cannot collide with the detail screens, which all mint rifch0 and live in the
// same document.
const hubCharts = [];
const hubChart = (height, option) => {
  const id = `bhch${hubCharts.length}`;
  hubCharts.push({ id, option });
  return `<div class="bh-ch-plot" id="${id}" style="height:${height}px"></div>`;
};

const esc = (s) => String(s == null ? '' : s)
  .replace(/&(?!(?:amp|lt|gt|quot|#\d+);)/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

// One tooltip for every hub chart. It was inlined twice, identically apart from
// a max-width, which is how `appendToBody` came to be missing: fixing clipping in
// one place would have left the other half of the cards clipped.
//
// appendToBody moves the tooltip's DOM out of the chart container and onto
// document.body. Without it echarts renders the tooltip INSIDE the container,
// where .bh-ch-card's `overflow: hidden` cuts it off at the card edge — badly on
// the four-chart cards, whose cards are barely wider than the tooltip. Not
// `confine: true`: that keeps the tooltip inside the plot rect, which on a 230px
// card is the same problem wearing a different hat.
const chTooltip = (all, obs, unit, maxWidth = 260) => ({
  trigger: 'item', appendToBody: true,
  backgroundColor: '#fff', borderColor: CH.line, borderWidth: 1,
  textStyle: { color: '#1a1a1a', fontSize: 12, fontFamily: CH_SANS },
  extraCssText: `box-shadow:0 4px 16px rgba(16,17,22,0.10);border-radius:6px;`
              + `max-width:${maxWidth}px;white-space:normal;`,
  formatter: (p) => {
    const e = all[p.dataIndex];
    return `<b>${esc(e.full)}</b>${e.isNull ? ' <span style="color:#949494">· null</span>' : ''}`
      + `<br/>said ${esc(e.shown)} · observed ${esc(chFmt(obs, unit))}`
      + (e.why ? `<br/><span style="color:#777">${esc(e.why)}</span>` : '');
  },
});

// `rank` and the detail page's own eyebrow have to agree — a card numbered 01
// that opens a page titled "Benchmark 02" reads as a mistake. Vancouver's page
// carries no number of its own, so nothing collides.
//
// They had drifted apart. Vancouver was originally 01 and the RIF case 02; when
// the Vancouver card was withdrawn the RIF case was renumbered to 01, but the
// three cases added after it kept the numbering that assumed RIF was still 02.
// So card 02 opened "Benchmark 03", card 03 opened "Benchmark 04", and so on for
// every case on the hub except the first. The eyebrows are now contiguous with
// the ranks: luxury 03→02, trade 04→03, SEP 05→04, gold 06→05. Internal comments
// elsewhere still use the old numbers in places; nothing user-visible does.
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
    kicker: 'Economics · finance · commodities · copper and nickel',
    question: MTL_TASK.question,
    engines: ['LokaWorld', 'World Bank'],
    enginesLabel: 'Compared',
    status: 'Live',
    badge: 'Checked against observed data',
    // The split is the finding, and it is the reason the case uses two metals.
    // A card that advertised only the copper win would be selling the half of
    // the page that flatters us.
    foot: 'The World Bank missed both metals in OPPOSITE directions — 14.7% too low on copper, 18.9% too high on nickel. The engine won copper by a factor of 3.7 on error and by direction, and lost nickel by 1.5% of the price. Neither of them saw the nickel fall.',
    open: 'loka:open-metals-benchmark',
  },
  // Benchmark 02 was the McKinsey personal-luxury case until August 2026. It was
  // withdrawn from the hub on STRUCTURE, not score: its comparator was McKinsey
  // and its ruler was Bain — two different consultancies — its ruler was a
  // private index a reader cannot independently check, and three of its five
  // rows could never be settled. The page is untouched and still live at
  // #luxury-benchmark; restoring the card is uncommenting this entry, and its
  // eyebrow has had its number removed so nothing collides with the new 02.
  // {
  //   rank: '02',
  //   kicker: 'Consumer · demand · China personal luxury goods',
  //   question: LUX_TASK.question,
  //   engines: ['LokaWorld', 'McKinsey'],
  //   enginesLabel: 'Compared',
  //   status: 'Live',
  //   badge: 'Checked against observed data',
  //   foot: 'Both forecasts missed — the outturn was a 19-point contraction nobody called. Scored on the one cell where both published a number, plus the regional ordering.',
  //   open: 'loka:open-luxury-benchmark',
  // },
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
  {
    rank: '05',
    kicker: 'Economics · finance · commodities · gold',
    question: GLD_TASK.question,
    engines: ['LokaWorld', 'World Bank'],
    enginesLabel: 'Compared',
    status: 'Live',
    badge: 'Checked against observed data',
    // The one case where the comparator wrote the mechanism down in prose and
    // left it out of its own number. Worth flagging on the card, because it is
    // why this comparator counts and the air cargo comparator was dropped.
    foot: 'The World Bank wrote that geopolitical risk "could lead to much higher gold prices" — then forecast $1,900 for 2024 and a fall to $1,700 in 2025. Gold averaged $2,388. The engine said $1,950–$2,050 and named the driver the Bank\'s own summary never mentions.',
    open: 'loka:open-gold-benchmark',
  },
  {
    rank: '06',
    kicker: 'Trade · logistics · supply chain · world merchandise trade volume 2019',
    question: W19_TASK.question,
    engines: ['LokaWorld', 'WTO'],
    enginesLabel: 'Compared',
    status: 'Live',
    badge: 'Checked against observed data',
    // The one card that has to advertise its own loss. A null beats both
    // entrants here, and burying that would make every other null column on the
    // site look decorative.
    foot: 'The WTO recorded that trade had already declined 0.3% in the previous quarter, then forecast +2.6% growth. Trade fell 0.1%. The engine said +0.8% — an error one third the size — but the cheapest rule available, carrying that quarter forward, beat them both.',
    open: 'loka:open-wto2019-benchmark',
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
// A row can be drawn only if there is something to measure distance FROM and at
// least two answers to compare. `comparable: false` disqualifies a row for the
// reason the detail pages state: the forecast answered a narrower quantity than
// the reference measures, so plotting its distance invites the one comparison
// those pages tell readers not to make.
function chartableRow(COLS, h) {
  const engines = COLS.filter(c => c.kind === 'engine');
  const answered = engines.filter(c => h[c.key] && h[c.key].value != null).length;
  const offBasis = engines.some(c => h[c.key] && h[c.key].value != null && h[c.key].comparable === false);
  return !!(h.actual && h.actual.value != null) && answered >= 2 && !offBasis;
}

// Why a row is not drawn, in the row's own terms. Six of the nineteen rows
// across the six cases cannot be plotted, and every one of those is a finding
// rather than missing data: McKinsey published no global luxury figure, the US
// spillover ratio can never be observed, two luxury regions are still
// unpublished. Dropping them silently would turn the honest part of these cards
// into blank space.
function unscoredReason(COLS, h) {
  const engines = COLS.filter(c => c.kind === 'engine');
  const offBasis = engines.find(c => h[c.key] && h[c.key].value != null && h[c.key].comparable === false);
  if (offBasis) return h[offBasis.key].scope || 'answered a differently-scoped quantity — not scored';
  if (!h.actual || h.actual.value == null) {
    return h.settled === false
      ? 'no observation can settle this row'
      : 'the observed figure is not published yet';
  }
  const silent = engines.filter(c => !h[c.key] || h[c.key].value == null).map(c => c.name);
  if (silent.length) return `${silent.join(' and ')} published no figure for this row`;
  return 'not scored';
}

// One column chart per scored row, in the detail pages' idiom: bar height is
// absolute error so SHORT IS GOOD, the number is printed above the bar with the
// forecast beneath it, no y-axis, dashed gridlines, best on the left. Nulls are
// grey and join the ranking where the case defines them — a grey bar shorter
// than a coloured one means the forecast bought nothing.
//
// `cols` is how many of these charts share the row, which is the only way to
// know how wide this one will be: the grid gives each chart ~580px at two per
// row but ~290px at four. Horizontal category labels need the wide case.
function errCard(COLS, h, nullsRow, cols = 2) {
  const obs = h.actual.value;
  const unit = h.unit || '';
  const engines = COLS.filter(c => c.kind === 'engine');

  const preds = engines
    .filter(c => h[c.key] && h[c.key].value != null)
    .map(c => ({
      name: c.short || c.name, full: c.name,
      colour: CH[c.colour] || CH.comparator,
      value: h[c.key].value,
      shown: h[c.key].band || String(h[c.key].value),
      isNull: false,
    }));

  const ns = ((nullsRow && nullsRow.nulls) || []).map(n => ({
    name: n.label, full: n.full || n.label, colour: CH.pend,
    value: n.value, shown: chFmt(n.value, nullsRow.unit || unit),
    isNull: true, why: n.why,
  }));

  const all = [...preds, ...ns]
    .map(e => ({ ...e, err: +Math.abs(e.value - obs).toFixed(3) }))
    .sort((a, b) => a.err - b.err);

  // 6% of headroom only: the tallest bar's two-line label sits in the grid's top
  // margin rather than inside the plot, which is what lets the bars fill the box
  // on the detail pages instead of leaving a third of it empty.
  const max = Math.max(...all.map(e => e.err), 0.001) * 1.06;

  const tooltip = chTooltip(all, obs, unit, 250);

  const catAxis = {
    type: 'category', data: all.map(e => e.name),
    axisTick: { show: false }, axisLine: { lineStyle: { color: CH.line } },
  };
  const valAxis = {
    type: 'value', max,
    axisLabel: { show: false }, axisLine: { show: false }, axisTick: { show: false },
    splitLine: { lineStyle: { color: CH.soft, type: 'dashed' } },
  };
  const labelColour = (v) => ((all.find(e => e.name === v) || {}).isNull ? CH.faint : '#33332f');

  // Rotate only when the labels genuinely don't fit, judged per CATEGORY SLOT
  // rather than per card — a four-chart row still leaves 145px a label when the
  // chart holds two bars, and only gets tight at five. 34° was applied to all of
  // them, costing ~35px of plot height and legibility where there was room to
  // spare. ~6.2px per character at 10.5px sans, plus a gutter.
  //
  // At five bars in a four-card row the slot is ~58px (~8 characters). Nulls
  // that used to read "Hit the target" / "Long-run trend" are shortened in the
  // data so this stays at 0° and the row shares one baseline with the two-bar
  // neighbours; `full` + `why` still carry the long form in the tooltip.
  const cell = cols <= 2 ? 580 : 1160 / cols;
  const per = cell / all.length;
  const longest = Math.max(...all.map(e => String(e.name).length));
  const rot = (longest * 6.2 + 8 <= per) ? 0 : 34;

  const option = {
    // top: 20, not 34 — the bar label is one line now, so the reserved strip
    // above the plot shrinks and the 14px goes back to bar height.
    grid: { left: 2, right: 2, top: 20, bottom: 2, containLabel: true },
    tooltip,
    xAxis: {
      ...catAxis,
      axisLabel: {
        interval: 0, rotate: rot, align: rot ? 'right' : 'center', margin: 9,
        fontSize: 10.5, fontFamily: CH_SANS, color: labelColour,
      },
    },
    yAxis: valAxis,
    series: [{
      type: 'bar', barWidth: '48%',
      data: all.map(e => ({
        value: e.err,
        itemStyle: { color: e.colour, borderRadius: [3, 3, 0, 0] },
        // The error only. A second line carrying "said <forecast>" used to sit
        // under it, and on a card with four or five entrants it did not fit:
        // "said +3.1% to +3.5%" is ~110px of text over a ~46px category band,
        // so the labels overlapped each other and the bars. The forecast is not
        // lost — the tooltip gives it against the observed figure, and the
        // detail page states it in full. On the hub the bar length is the point.
        label: {
          show: true, position: 'top', distance: 5,
          formatter: String(e.err),
          fontSize: 12, fontFamily: CH_MONO, color: '#1a1a1a', fontWeight: 600,
        },
      })),
    }],
  };

  return `
    <div class="bh-ch-card">
      <div class="bh-ch-top">
        <span class="bh-ch-sw"></span>
        <p class="bh-ch-title">${esc(h.label)}</p>
      </div>
      <p class="bh-ch-note">Observed ${esc(chFmt(obs, unit))}</p>
      ${hubChart(212, option)}
    </div>`;
}

// The one-cell cases (gold, WTO-2019) turn the SAME chart on its side and let it
// run the full measure of the card.
//
// A vertical chart cannot serve a single row. Stretched it puts four bars 250px
// apart and stops reading as a comparison; boxed at chart width it strands a
// 340px island beside a mostly-empty column of figures. Worse, these two cases
// are exactly the ones whose categories are null RULES rather than engine names
// — "Carry the post-conflict level", "Annualise Q4 2018" — and a 34°-rotated
// 29-character label eats half of a 212px plot before a single bar is drawn.
// Gold's four errors span 388 to 587, a 1.5x range that arrives visually flat.
//
// Horizontally, the category label is the one thing that has room: it sits
// unrotated on the left at full length, bar length still reads as error so
// "shorter is better" survives the rotation, long bars fill a wide card the way
// four tall ones never could, and the figures print at each bar's end — which
// absorbs the readout column instead of printing every number twice.
function errCardWide(COLS, h, nullsRow) {
  const obs = h.actual.value;
  const unit = h.unit || '';
  const engines = COLS.filter(c => c.kind === 'engine');

  const preds = engines
    .filter(c => h[c.key] && h[c.key].value != null)
    .map(c => ({
      // Full names here, not the `short` the vertical charts need: horizontal
      // rows have the width, and "World Bank" beats "WB" when there is no
      // legend anywhere near it.
      name: c.name, full: c.name,
      colour: CH[c.colour] || CH.comparator,
      value: h[c.key].value,
      shown: h[c.key].band || String(h[c.key].value),
      isNull: false,
    }));

  const ns = ((nullsRow && nullsRow.nulls) || []).map(n => ({
    name: n.label, full: n.full || n.label, colour: CH.pend,
    value: n.value, shown: chFmt(n.value, nullsRow.unit || unit),
    isNull: true, why: n.why,
  }));

  const all = [...preds, ...ns]
    .map(e => ({ ...e, err: +Math.abs(e.value - obs).toFixed(3) }))
    .sort((a, b) => a.err - b.err);

  const tooltip = chTooltip(all, obs, unit, 280);

  const option = {
    // `right: 118` is a gutter, not padding: the end-of-bar labels are series
    // labels, which containLabel does not measure, so they need reserved room
    // or the longest one ("$1,950–$2,050") clips at the card edge.
    grid: { left: 2, right: 118, top: 4, bottom: 4, containLabel: true },
    tooltip,
    xAxis: {
      type: 'value',
      axisLabel: { show: false }, axisLine: { show: false }, axisTick: { show: false },
      splitLine: { lineStyle: { color: CH.soft, type: 'dashed' } },
    },
    yAxis: {
      // inverse — echarts stacks a category axis bottom-up, and best-first has
      // to read top-down to match every other ranking on the page.
      type: 'category', inverse: true, data: all.map(e => e.name),
      axisTick: { show: false },
      axisLine: { lineStyle: { color: CH.line } },
      axisLabel: {
        fontSize: 11, fontFamily: CH_SANS, margin: 10,
        // Cap + wrap rather than let the longest rule name set the left gutter:
        // unbounded, "Carry the post-conflict level" claims 170px of a card that
        // is only 340px wide on a phone. Two lines at 14px fit the 38px row.
        width: 148, overflow: 'break', lineHeight: 14,
        color: (v) => ((all.find(e => e.name === v) || {}).isNull ? CH.faint : '#33332f'),
      },
    },
    series: [{
      type: 'bar', barWidth: 13,
      data: all.map(e => ({
        value: e.err,
        itemStyle: { color: e.colour, borderRadius: [0, 3, 3, 0] },
        label: {
          show: true, position: 'right', distance: 8,
          formatter: `{v|${e.err}}{f|  said ${e.shown}}`,
          rich: {
            v: { fontSize: 12, fontFamily: CH_MONO, color: '#1a1a1a', fontWeight: 600 },
            f: { fontSize: 9.5, fontFamily: CH_MONO, color: CH.faint },
          },
        },
      })),
    }],
  };

  return `
    <div class="bh-ch-card bh-ch-card--wide">
      <div class="bh-ch-top">
        <span class="bh-ch-sw"></span>
        <p class="bh-ch-title">${esc(h.label)}</p>
      </div>
      <p class="bh-ch-note">Observed ${esc(chFmt(obs, unit))}</p>
      ${hubChart(38 * all.length + 18, option)}
      <div class="bh-ch-obs">
        <span class="bh-ch-obs-lbl">Observed</span>
        <span class="bh-ch-obs-val">${esc(h.actual.band || chFmt(obs, unit))}</span>
        <span class="bh-ch-obs-sub">${esc(h.actual.asOf || 'what happened')}</span>
      </div>
    </div>`;
}

// Shared by every reference-column case. Was a values table; it is now one error
// chart per scored row, because a table of six numbers makes a reader do the
// subtraction that decides the case. The unscored rows keep their text line
// underneath rather than disappearing.
// `comparator` is no longer read: it existed to tag one column header
// "Comparator" in the table this function used to render. Kept in the call
// signature so the call sites stay self-documenting about which entrant is
// the published forecast, and ignored here.
function benchSummary(COLS, ROWS, { comparator, help, nulls = [] }) {
  const drawn = ROWS.filter(h => chartableRow(COLS, h));
  const rest = ROWS.filter(h => !chartableRow(COLS, h));
  const nullsFor = (key) => nulls.find(r => r.key === key);

  // One scored row → the horizontal full-width chart; two or more → the grid of
  // vertical ones, which only works because their categories are short engine
  // names and each bar has a neighbour to be measured against.
  const single = drawn.length === 1;
  const charts = single
    ? errCardWide(COLS, drawn[0], nullsFor(drawn[0].key))
    : drawn.map(h => errCard(COLS, h, nullsFor(h.key), drawn.length)).join('');

  // The legend, once per card. It used to ride on every chart's caption — the
  // identical "shorter is better · grey is a null" twice on this card and four
  // times on the SEP one — while the only part that actually varied per chart
  // was the observed figure, which is all those captions carry now.
  const anyNull = drawn.some(h => {
    const r = nullsFor(h.key);
    return !!(r && (r.nulls || []).length);
  });
  const legend = `Bar length is the distance from the observed figure — shorter is better.${
    anyNull ? ' Grey is a null: what somebody with no model would have said.' : ''}`;

  const unscored = rest.map(h => {
    const engines = COLS.filter(c => c.kind === 'engine');
    const said = engines
      .filter(c => h[c.key] && h[c.key].value != null)
      .map(c => `${esc(c.short || c.name)} ${esc(h[c.key].band || h[c.key].value)}`)
      .join(' · ');
    const a = h.actual || {};
    const obsTxt = (a.band || a.value) != null ? ` · observed ${esc(a.band || a.value)}` : '';
    return `<li><b>${esc(h.label)}</b> — ${esc(unscoredReason(COLS, h))}.${
      said ? ` ${said}${obsTxt}.` : ''}</li>`;
  }).join('');

  return `
    <div class="bh-answer">
      ${/* No "The numbers" label: it cost a line and a gap to announce that the
           numbers below are numbers. .bh-score-label survives for the withdrawn
           two-engine card, whose "The core answer" / "Side by side" headings do
           separate two genuinely different blocks. */''}
      <p class="bh-answer-help">${help}</p>
      <div class="bh-ch-grid${single ? ' is-single' : ''}">${charts}</div>
      <p class="bh-ch-legend">${legend}</p>
      ${unscored ? `<ul class="bh-ch-unscored">${unscored}</ul>` : ''}
    </div>`;
}

// The header carries no chips at all now. There were three, and all three said
// something the card says better somewhere else:
//   · "Checked against observed data" and "Live" were IDENTICAL on all six
//     cases — a tag that never varies costs a scan and informs nothing. The
//     observed-data claim moved to the page header, where it is a property of
//     the benchmark rather than a sticker on each card.
//   · "Settled 2 of 5 scored" was the third statement of one fact: the charts
//     below already show two, and the unscored bullets name the reason each
//     remaining row cannot be drawn ("no observation can settle this row", "not
//     published yet"). That list is strictly more informative than its own
//     count, and "Settled … scored" used two words for one idea.
function caseCard(c) {
  const CLS = ['loka', 'mf', 'remi'];
  const engines = c.engines.map((e, j) =>
    `<span class="bh-eng bh-eng--${CLS[j] || 'mf'}">${esc(e)}</span>`
  ).join('<span class="bh-vs">vs.</span>');

  // `help` (above the charts) and `foot` (below them) had drifted into doing the
  // same job — card 03's help and foot both said the WTO publishes the statistic
  // that checks its own forecast, and every help opened by counting cells the
  // charts and the unscored bullets already show. Around two small charts that
  // was ~90 words of prose saying it twice. The split is now:
  //   help — what a reader needs in order to READ the charts: scope, who the
  //          comparator is, why a row has no number on one side.
  //   foot — the RESULT: what happened, and what it means.
  // Anything that counts rows, restates a figure the chart prints, or comments
  // on significance belongs in foot, or nowhere.
  let body;
  if (c.open === 'loka:open-rif-benchmark') {
    body = benchSummary(RIF_COLUMNS, RIF_HEADLINES, {
      comparator: 'remi', nulls: nullRows(RIF_NULLS),
      help: 'Three predictors. One row was never asked for — REMI\'s own native quantity, kept so the metrics are not chosen to favour one side.',
    });
  } else if (c.open === 'loka:open-metals-benchmark') {
    body = benchSummary(MTL_COLUMNS, MTL_HEADLINES, {
      comparator: 'wb', nulls: nullRows(MTL_NULLS),
      help: 'Two metals from one table, and the comparator missed them in OPPOSITE directions — 14.7% too low on copper, 18.9% too high on nickel. That split is why the case uses two cells: one commodity cannot separate a reasoned answer from a directional bet.',
    });
  } else if (c.open === 'loka:open-luxury-benchmark') {
    // Card withdrawn from the hub — see BENCH_CASES — but the page is still
    // reachable and this branch keeps it rendering if it is ever restored.
    body = benchSummary(LUX_COLUMNS, LUX_HEADLINES, {
      comparator: 'mckinsey', nulls: nullRows(LUX_NULLS),
      help: 'Only China has a number on both sides: McKinsey published no global luxury figure and reports Europe and the US qualitatively.',
    });
  } else if (c.open === 'loka:open-trade-benchmark') {
    body = benchSummary(TRD_COLUMNS, TRD_HEADLINES, {
      comparator: 'wto', nulls: nullRows(TRD_NULLS),
      help: 'Two forecast years of the same statistic, 2023 and 2024.',
    });
  } else if (c.open === 'loka:open-sep-benchmark') {
    body = benchSummary(SEP_COLUMNS, SEP_HEADLINES, {
      comparator: 'sep', nulls: nullRows(SEP_NULLS),
      help: 'The comparator is the median of nineteen FOMC participants — the Fed\'s own forecast, not a survey it publishes for others.',
    });
  } else if (c.open === 'loka:open-gold-benchmark') {
    body = benchSummary(GLD_COLUMNS, GLD_HEADLINES, {
      comparator: 'wb', nulls: nullRows(GLD_NULLS),
      help: 'The World Bank published the forecast and, two years later, the realised average of the same series in the same table.',
    });
  } else if (c.open === 'loka:open-wto2019-benchmark') {
    body = benchSummary(W19_COLUMNS, W19_HEADLINES, {
      comparator: 'wto', nulls: nullRows(W19_NULLS),
      help: 'The same statistic as case 03, five years earlier — a third scored year on one series.',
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
          <p class="bh-sub">Each scenario is put to competing simulation engines as one identical task on the same evidence pack, and every case below is scored against observed data published after the forecast date. We publish the full result — coverage, sourcing, reproducibility and output integrity — including where Loka falls short.</p>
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

  // ── Error charts ────────────────────────────────────────────────────────
  // Built on activate, not at template time: the screen is assembled while
  // display:none, where echarts measures a zero-width container and renders a
  // 0x0 canvas that never recovers. Guarded on clientWidth for the same reason.
  const instances = [];
  let built = false;
  // echarts sizes its canvas ONCE at init and only re-measures when told to. A
  // window-resize listener is not enough: the card that holds a chart can change
  // width without the window doing anything — the grid reflows at a breakpoint,
  // the single-cell card is centred at a fixed track width, a stylesheet swaps in
  // during development. When that happened the canvas kept its initial width and
  // bled straight across the card and off the page. A ResizeObserver on each plot
  // node ties the canvas to its actual container instead of to the viewport.
  const ro = ('ResizeObserver' in window)
    ? new ResizeObserver((entries) => {
        entries.forEach((e) => {
          const inst = echarts.getInstanceByDom(e.target);
          if (inst && e.contentRect.width) inst.resize();
        });
      })
    : null;

  const buildCharts = () => {
    if (built) return;
    const probe = el.querySelector('.bh-ch-plot');
    if (!probe || !probe.clientWidth) return;
    built = true;
    hubCharts.forEach(({ id, option }) => {
      const node = el.querySelector(`#${id}`);
      if (!node) return;
      const inst = echarts.init(node, null, { renderer: 'canvas' });
      inst.setOption(option);
      instances.push(inst);
      if (ro) ro.observe(node);
    });
  };
  const onResize = () => instances.forEach(i => i.resize());
  window.addEventListener('resize', onResize);

  const reveals = el.querySelectorAll('.lw-reveal');
  el._onActivate = () => {
    window.scrollTo(0, 0);
    reveals.forEach((n, i) => setTimeout(() => n.classList.add('is-in'), 60 + i * 60));
    requestAnimationFrame(buildCharts);
  };
  el._onDeactivate = () => {
    reveals.forEach(n => n.classList.remove('is-in'));
  };

  return el;
}
