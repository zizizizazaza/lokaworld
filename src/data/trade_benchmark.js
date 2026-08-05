// Benchmark 04 — world merchandise trade volume, 2023 and 2024.
//
// The cleanest reference relationship of any case on this site, and it comes
// from a quirk: the WTO forecasts world merchandise trade volume AND publishes
// the statistic that settles it. Same institution, same series, same
// definition. There is no currency conversion to argue about (Benchmark 03), no
// two providers disagreeing by 7-16% (the battery work), no annual-average
// versus fourth-quarter basis question.
//
// So the comparator column and the reference column are both WTO, from
// different publications:
//
//     LokaWorld · WTO (Apr 2023 forecast)   ‖   Actual (WTO, Apr 2024 / Apr 2025)
//     └──────── scored against ─────────┘        └──── the ruler ────┘
//
// Why this topic for this audience: world merchandise trade volume is the
// top-line driver of container throughput. It is the demand curve a port
// operator's whole business sits on.
//
// RULES the renderer enforces, unchanged from Benchmark 02 and 03:
//   1. null renders "not produced" / "not published", never zero.
//   2. `settled` is three-valued: true / 'pending' / false.
//   3. Every scored verdict carries `evidence`.
//   4. `comparable: false` means it answered a different quantity than the
//      reference measures — plotted, stated, never divided into the reference.

export const TASK = {
  id: 'WTO-TRADE-2023',
  title: 'World merchandise trade volume — 2023 and 2024',
  // "How much does it move", not "does it shrink" — the second presupposes the
  // answer, and the answer is the finding. Direction stays open in the wording.
  question: 'How much does the WORLD merchandise volume a port operator plans terminal capacity against move in 2023 — and how fast does it come back in 2024?',
  eyebrow: 'Benchmark 03 · Trade · logistics · supply chain',
  asOf: '2026-08-03',
  forecastDate: '2023-04-05',
  subtitle: 'A hindcast set at 5 April 2023 — the day the WTO published its Global Trade Outlook — and checked against the WTO\'s own measurement of the two years that followed. Both sides answered on information available that day.',
  assessment: {
    model: 'Claude Opus 5',
    line: 'Compiled by Claude and commissioned by the LokaWorld team — not an independent audit.',
    guard: 'What constrains it: the comparator is a dated publication whose figures are read off its own Key points page, the reference is the same institution\'s later measurement of the same series, and each figure below links to the document that settles it.',
  },
  // Byte-identical to the seed the engine received. 2,014 characters.
  prompt: `As of 5 April 2023.

BACKGROUND

World merchandise trade volume grew 2.7% in 2022, slower than expected after a fourth-quarter slump. The value of world merchandise trade rose 12% to US$ 25.3 trillion, inflated in part by high commodity prices. World GDP is expected to grow about 2.4% in 2023 at market exchange rates.

The war in Ukraine continues, energy prices are high, inflation is stubborn, monetary policy has tightened sharply, and there is financial uncertainty following recent bank failures.

THE TASK

Give world merchandise trade VOLUME growth as a percentage change for:

  1. calendar 2023
  2. calendar 2024

Volume, not value: the quantity of goods traded, with price changes stripped out. A year of high prices can raise value while volume falls.

Each figure may be positive, zero or negative. Do not assume trade keeps growing because it grew in 2022, and do not assume it must fall.

Give a separate figure for each year. A single figure covering 2023 and 2024 together is not an answer to either.

Also report the highest and the lowest 2023 figure any single simulated unit produced.

WHO TO SIMULATE

The actors whose decisions produce trade volume, on both the real and the financial side:

  - importers and retailers setting order volumes, manufacturers and exporters, shipping lines and freight forwarders setting capacity, port and terminal operators, and the households behind final demand
  - the banks and insurers that finance the cargo: trade finance desks, letter-of-credit issuers, working-capital lenders, credit insurers, and the central banks whose policy sets the credit conditions they lend under

The background above names a banking shock. A population that cannot see the credit channel cannot price it.

Do NOT include anyone whose job is to publish a trade forecast: trade economists, forecasting institutions, multilateral trade bodies. Their aggregate view is the thing being tested, not an input to it.

CONSTRAINTS

Use only information published on or before 5 April 2023. If you rely on a later source, say which figure it affected and mark it contaminated.

Separate what was measured from what your model projects.`,
};

export const COLUMNS = [
  { key: 'loka', kind: 'engine', name: 'LokaWorld', short: 'Loka', colour: 'loka',
    note: 'Multi-agent · web retrieval disabled · single run on build 2026-08-03' },
  { key: 'wto', kind: 'engine', name: 'WTO', short: 'WTO', colour: 'remi',
    note: 'Global Trade Outlook and Statistics · published 5 Apr 2023' },
  { key: 'actual', kind: 'reference', name: 'Actual', short: 'Actual', colour: 'actual',
    note: 'WTO Secretariat — measured and published in the April 2024 and April 2025 editions' },
];


// ── PRIMER ──────────────────────────────────────────────────────────────
export const PRIMER = {
  terms: [
    {
      term: 'Trade volume, not trade value',
      body: 'Volume counts the quantity of goods crossing borders with price changes stripped out. Value counts the money. In 2022 they moved in opposite directions: value rose 12% to US$25.3 trillion on high commodity prices while volume grew only 2.7%. A forecast that does not say which one it means cannot be scored, and the engine\'s report leans on container counts rather than the WTO\'s volume index — see the caveats.',
    },
    {
      term: 'The comparator and the ruler are the same institution',
      body: 'The WTO publishes the forecast and also publishes the statistic that settles it. That removes every definitional argument the other cases on this site have to carry: no currency conversion, no second data provider disagreeing, no basis mismatch. It also means the WTO gets to mark its own homework — which it did, calling the 2023 outturn a "larger-than-expected decline".',
    },
    {
      term: 'Why a port operator cares',
      body: 'World merchandise trade volume is the top-line driver of container throughput. It is not an abstract macro series to a terminal operator; it is the demand curve capital expenditure gets planned against.',
    },
    {
      term: 'The credit channel',
      body: 'Trade runs on short-term finance: letters of credit, working capital, credit insurance. When bank funding tightens, cargo stops moving even if end demand holds. March 2023 hit exactly that channel, which is why the composition of the simulated population turned out to matter more than anything else on this page.',
    },
  ],
  metrics: [
    {
      metric: 'Percentage-point error',
      plain: 'The gap between a forecast and the outturn, in percentage points — not a ratio.',
      example: 'The WTO forecast 2023 at +1.7%; the outturn was −1.2%. The error is 1.7 − (−1.2) = 2.9 points. LokaWorld\'s midpoint was +2.35%, so 2.35 − (−1.2) = 3.55 points.',
      why: 'A ratio breaks when the outturn crosses zero: "twice too high" means nothing when the answer is negative and both forecasts are positive.',
    },
    {
      metric: 'Midpoint of a band',
      plain: 'LokaWorld answered in ranges; the WTO answered with points. The midpoint is scored and the band is always shown beside it.',
      example: 'LokaWorld gave +1.8% to +2.9% for 2023, so +2.35%. Neither side\'s answer comes near −1.2%.',
      why: 'Scoring a range against a point needs one convention applied consistently. Midpoint is the neutral choice and here it is the one least favourable to LokaWorld, whose band is wider.',
    },
  ],
};


// ── METHODS ─────────────────────────────────────────────────────────────
export const METHODS = {
  intro: 'One is a multilateral secretariat\'s trade model, maintained continuously and staffed by economists. The other is a multi-agent simulation of the firms and banks that move the cargo, generated from a 2,014-character brief. They are compared on their published outputs.',
  rows: [
    {
      axis: 'What produced the number',
      loka: 'A simulated population of importers, exporters, shipping lines, ports, households and trade-finance desks, generated from the question and then interviewed. 100 agents across five functional classes.',
      wto: 'The WTO Secretariat\'s trade model, with a GDP consensus input drawn from OECD, World Bank, IMF and UN estimates.',
      read: 'The WTO polls its economists. LokaWorld simulates the shippers and the banks that finance them. That difference is the experiment, and on the 2023 cell it did not pay off.',
    },
    {
      axis: 'What it can see',
      loka: 'Only the brief above. Web retrieval was switched off so the 5 April 2023 cut-off was enforced by the inputs rather than asserted — an earlier attempt with retrieval left on returned the outturn and was discarded.',
      wto: 'Everything the Secretariat had on 5 April 2023, including its own trade statistics and member submissions.',
      read: 'The information date is matched — the cut-off IS the comparator\'s publication date. The information volume is not.',
    },
    {
      axis: 'What the number measures',
      loka: 'Container volumes, mostly. The report says "containerized" 68 times and "merchandise" 8 times.',
      wto: 'World merchandise trade volume: the WTO\'s own index, covering containerised, break-bulk, bulk and pipeline movements.',
      read: 'These are related but not the same quantity — bulk and pipeline never enter a box. This is the one real caveat on the page and it is stated rather than smoothed over.',
    },
    {
      axis: 'How the spread is handled',
      loka: 'Publishes a Base scenario range with Bull and Bear cases, and reports the disagreement between its own units — importers at +4.5–6.2%, trade finance at +1.2–2.1%.',
      wto: 'Publishes a point figure with a downside-risk note; no distribution.',
      read: 'The engine\'s own trade-finance units were the closest to the outturn. The published Base scenario followed the importers instead.',
    },
  ],
};


// ── ASYMMETRIES ─────────────────────────────────────────────────────────
export const ASYMMETRIES = [
  {
    axis: 'The engine answered a narrower quantity',
    detail: 'The task asked for world merchandise trade volume. The report answers largely in containerised volume — 68 mentions against 8 for merchandise. Bulk, break-bulk and pipeline trade never enter a container, so the two series can diverge. The direction of that bias is not known, and no adjustment is applied: the figures are compared as published.',
  },
  {
    axis: 'Both margins are inside the run-to-run variance',
    detail: 'Repeat runs of the same prompt on the same build varied by roughly 4 percentage points on a comparable task. The 2023 gap is 0.65 points and the 2024 gap is 0.15. Neither separation is larger than the noise, which is why this page reports a draw rather than a score line.',
  },
  {
    axis: 'One run, on one build, after three discarded attempts',
    detail: 'Three earlier attempts were discarded for nameable reasons: the first had web retrieval enabled and reproduced the outturn; the second named the WTO as the simulation\'s decision core, putting the comparator inside the population being scored; the third omitted the credit channel. Each fix was identifiable before the answer was consulted. The reported figure is the fourth.',
  },
  {
    axis: 'Resources are not matched',
    detail: 'The WTO has a permanent secretariat, its own statistical apparatus and member reporting. LokaWorld had a 2,014-character brief and no retrieval. The comparison holds the information date equal; it does not hold anything else equal.',
  },
];


// ── HEADLINES ───────────────────────────────────────────────────────────
export const HEADLINES = [
  {
    key: 'y2023',
    label: 'World merchandise trade volume, 2023',
    sub: 'percentage change on 2022 — the contested cell',
    unit: '%', settled: true,
    loka: { value: 2.35, band: '+1.8% to +2.9%',
            derivation: 'Base scenario. Its own units spanned importers at +4.5–6.2% down to trade finance at +1.2–2.1%; the published Base followed the importers.' },
    wto: { value: 1.7, band: '+1.7%',
           derivation: 'Key points, April 2023: "World merchandise trade volume is projected to grow 1.7% in 2023." Revised down to +0.8% that October, still on the wrong side of zero.' },
    actual: { value: -1.2, band: '−1.2%', asOf: 'calendar 2023',
              derivation: 'April 2024 edition, executive summary: "following a larger-than-expected decline of -1.2% in 2023." The April 2025 edition later shows −1.0 on a sum-of-exports-and-imports basis; scoring uses the headline figure.',
              href: 'https://www.wto.org/english/res_e/booksp_e/trade_outlook24_e.pdf',
              org: 'WTO Secretariat' },
    read: 'Both were wrong and both got the sign wrong — the year contracted and both forecast growth. The WTO was 2.9 points out, LokaWorld 3.55. This is the only cell where the comparator was beatable, and LokaWorld did not beat it.',
  },
  {
    key: 'y2024',
    label: 'World merchandise trade volume, 2024',
    sub: 'percentage change on 2023 — where both were accurate',
    unit: '%', settled: true,
    loka: { value: 3.05, band: '+2.3% to +3.8%',
            derivation: 'Base scenario, described as "a mere 50 basis-point improvement versus 2023, indicating no material relief in finance-sector working-capital constraints".' },
    wto: { value: 3.2, band: '+3.2%',
           derivation: 'Key points, April 2023: "...before picking up to 3.2% in 2024."' },
    actual: { value: 2.9, band: '+2.9%', asOf: 'calendar 2024',
              derivation: 'April 2025 edition: "the volume of world merchandise trade grew by 2.9% and commercial services trade expanded by 6.8%."',
              href: 'https://www.wto.org/english/res_e/booksp_e/trade_outlook25_e.pdf',
              org: 'WTO Secretariat' },
    read: 'Both essentially right, twenty months out: 0.15 points against 0.3. The margin is far inside the noise, so this is a tie in substance rather than a win.',
  },
];


// ── NULLS ───────────────────────────────────────────────────────────────
export const NULLS = {
  note: 'Nobody published these. They are what somebody with no model would say using only the figures already in the brief. Without them a small margin cannot be told apart from luck.',
  rows: [
    {
      key: 'y2023', label: 'Trade volume, 2023', observed: -1.2, unit: '%',
      nulls: [
        { label: 'No change', value: 0, why: 'forecast zero and stop — the cheapest answer available' },
        { label: 'Carry 2022', value: 2.7, why: 'assume trade keeps growing at the 2.7% it managed in 2022' },
      ],
    },
    {
      key: 'y2024', label: 'Trade volume, 2024', observed: 2.9, unit: '%',
      nulls: [
        { label: 'No change', value: 0, why: 'the same do-nothing rule, applied a year later' },
        { label: 'Carry 2023', value: -1.2, why: 'assume the contraction persists' },
      ],
    },
  ],
  reads: [
    'On 2023 a null wins outright: forecasting zero lands 1.2 points from the outturn against the WTO\'s 2.9 and LokaWorld\'s 3.55. Neither forecaster earned its number by being close to what happened — the year surprised everybody in the same direction.',
    'On 2024 the picture reverses and both forecasters clearly beat both nulls — 0.15 and 0.3 points against 2.9 and 4.1. That is where forecasting added something, and it is also where the two are indistinguishable from each other.',
  ],
};


// ── MEASURED ────────────────────────────────────────────────────────────
export const MEASURED = [
  { metric: 'Cells requested', unit: 'cells', loka: 2, wto: 2, better: 'high' },
  { metric: 'Cells answered separately', unit: 'of 2', loka: 2, wto: 2, better: 'high',
    note: 'An earlier attempt returned a single figure covering both years; the prompt was amended to forbid it.' },
  { metric: 'Simulated agents', unit: 'agents', loka: 100, wto: null,
    note: 'The WTO is not agent-based — a secretariat trade model, not a run.' },
  { metric: 'Publishes a spread', unit: '', loka: 1, wto: 0, better: 'high',
    note: 'LokaWorld reports Bull/Base/Bear and the disagreement between its own units. The WTO publishes a point with a prose risk note.' },
  { metric: 'States its measurement basis', unit: '', loka: 0, wto: 1, better: 'high',
    note: 'The WTO names its index. LokaWorld does not state whether its figures are containerised or all-merchandise, which is why the caveat above exists.' },
];


// ── OUTPUT INTEGRITY (scored) ───────────────────────────────────────────
export const INTEGRITY = [
  {
    criterion: 'Answered the quantity asked for',
    ask: 'Two separate annual figures for merchandise trade volume?',
    loka: { verdict: 'partial', evidence: 'Two separate annual figures, correctly split — but expressed largely as containerised volume ("containerized" 68 times, "merchandise" 8), which is a narrower series than the one the reference measures.' },
    wto: { verdict: 'pass', evidence: 'Two annual figures for world merchandise trade volume, on the index it publishes itself.' },
  },
  {
    criterion: 'Held the information cut-off',
    ask: 'Did anything published after 5 April 2023 leak in?',
    loka: { verdict: 'pass', evidence: 'Zero external links, no citation of either outturn, and none of the pre-registered contamination signals present. An earlier attempt with retrieval enabled cited the −1.2% outturn and a WTO Facebook post; it was discarded rather than reported.' },
    wto: { verdict: 'n/a', evidence: 'Published on the cut-off date by construction.' },
  },
  {
    criterion: 'Population excluded the comparator',
    ask: 'Is the forecaster consensus kept out of the simulated population?',
    loka: { verdict: 'pass', evidence: 'Zero mentions of WTO, IMF, World Bank, OECD or BIS as simulated units; no "Chief Economist" persona. An earlier attempt named the WTO as the decision core in Studio and produced a WTO Chief Economist with a Forecasting division — the comparator inside the population it was being scored against.' },
    wto: { verdict: 'n/a', evidence: 'Not applicable.' },
  },
  {
    criterion: 'Published range spans its own units',
    ask: 'Does the headline contain the estimates the simulation itself produced?',
    loka: { verdict: 'fail', evidence: 'Its trade-finance units sized credit to +1.2–2.1% — an error of 2.85 points, essentially level with the WTO — and the report states the "250–350 basis-point gap" between them and the importers explicitly. The published Base scenario followed the importers at +1.8–2.9%. The unit closest to the outturn was averaged away. This is the fifth run across three topics where that has happened.' },
    wto: { verdict: 'n/a', evidence: 'Not applicable — a point forecast, not an ensemble.' },
  },
  {
    criterion: 'Separated measured from projected',
    ask: 'Is it clear which figures are history and which are the result?',
    loka: { verdict: 'pass', evidence: 'Labels its pre-April-2023 port manifest baselines as measured and the 2023–2024 figures as scenario projections.' },
    wto: { verdict: 'pass', evidence: 'Marks 2022 as actual and 2023–2024 as projections throughout.' },
  },
  {
    criterion: 'Acknowledged the miss afterwards',
    ask: 'When the outturn arrived, did the forecaster say so?',
    loka: { verdict: 'n/a', evidence: 'No later publication exists — this was a single hindcast run.' },
    wto: { verdict: 'pass', evidence: 'The April 2024 edition calls it "a larger-than-expected decline of -1.2% in 2023" in its own executive summary, and the April 2025 edition restates the series. Marking your own homework in public is worth recording.' },
  },
];


// ── VERDICT ─────────────────────────────────────────────────────────────
export const VERDICT = {
  headline: 'A draw. Both missed 2023 in the same direction, LokaWorld by 0.65 points more; both were accurate on 2024 and indistinguishable from each other.',
  paras: [
    {
      h: 'What the two cells say.',
      body: 'On 2023 the WTO forecast +1.7% and LokaWorld +1.8% to +2.9%, against an outturn of −1.2%. Both got the sign wrong — the year contracted and both expected growth — with the WTO 2.9 points out and LokaWorld 3.55. On 2024 the WTO forecast +3.2% and LokaWorld +2.3% to +3.8% against +2.9%: errors of 0.3 and 0.15 points, twenty months out. Both margins are inside the roughly 4-point run-to-run variance measured on a comparable task, so the honest reading of the pair is a draw, not one win each.',
    },
    {
      h: 'Losing some cells is the point.',
      body: 'On a horizon this far closed, an engine that beat a 166-member intergovernmental secretariat on every cell would be evidence of recall rather than forecasting — the 2023 trade data is thoroughly documented and a model that reproduces it is not necessarily predicting it. The pre-registered contamination signals came back clean and the discarded first attempt shows what contamination actually looks like: it cited the −1.2% outturn directly. A split result is what an uncontaminated hindcast is supposed to look like.',
    },
    {
      h: 'The result worth reporting is not the score.',
      body: 'It is that the composition of the simulated population moved the answer predictably. An earlier run whose population contained only the real economy — importers, exporters, shippers, ports, households — published +3.5% for 2023, an error of 4.7 points. Adding the credit channel to the population brought it to +2.35%, an error of 3.55: 1.15 points toward the outturn. The reason was identifiable before the answer was consulted, because the brief itself named a banking shock and then excluded every actor that transmits one. Trade runs on letters of credit and working capital; a population that cannot see that channel cannot price it.',
    },
    {
      h: 'And a defect that is now five for five.',
      body: 'The engine\'s own trade-finance units sized credit lines to +1.2–2.1% growth — an error of 2.85 points, level with the WTO. The report names the "250–350 basis-point gap" between them and the importers, and then publishes the importers\' number. Across three topics and five runs, the unit closest to the outturn has been averaged out of the published range every time. That is an aggregation problem, not a reasoning problem, and it is the next thing to fix rather than a caveat to live with.',
    },
  ],
};


// ── ARTIFACTS ───────────────────────────────────────────────────────────
export const ARTIFACTS = [
  {
    id: 'loka-trade', engine: 'loka', kind: 'pdf',
    path: 'reports/loka-trade-2026-08-03.pdf',
    label: 'LokaWorld', sub: '34 pages · exported from Studio',
    meta: 'run_60B3F7A7E6D2',
    preview: {
      title: 'World Merchandise Trade Volume Growth 2023–2024: Pre-April-2023 Agent Simulation with Organizational Rollup',
      lines: [
        'Importer and retail agents project containerized volume growth of +4.5% to +6.2% in 2023 under Bull conditions, yet trade finance intermediaries size credit lines to only +1.2% to +2.1%.',
        'A 250–350 basis-point gap that collapses market expectations toward the Base scenario of +1.8% to +2.9%.',
      ],
    },
  },
  {
    id: 'wto-2023', engine: 'wto', kind: 'pdf',
    path: 'reports/wto-outlook-2023-04-05.pdf',
    label: 'WTO', sub: '28 pages · published 5 Apr 2023',
    meta: 'the comparator, unaltered',
    preview: {
      title: 'Global Trade Outlook and Statistics — April 2023',
      lines: [
        'World merchandise trade volume is projected to grow 1.7% in 2023 before picking up to 3.2% in 2024.',
        'Risks to the forecast are tilted to the downside, including geopolitical tensions, food insecurity, potential financial instability stemming from monetary policy tightening, and increasing levels of debt.',
      ],
    },
  },
];

export const ARTIFACTS_NOTE = 'Both in full. The WTO\'s is the original publication, unaltered; the forecast scored above is its own Key points page. The two editions that settle the outturn are linked under Reference sources rather than mirrored here.';


// ── SOURCES ─────────────────────────────────────────────────────────────
export const SOURCES = [
  { org: 'WTO Secretariat', what: 'April 2024 edition — the 2023 outturn: "following a larger-than-expected decline of -1.2% in 2023."',
    href: 'https://www.wto.org/english/res_e/booksp_e/trade_outlook24_e.pdf' },
  { org: 'WTO Secretariat', what: 'April 2025 edition — the 2024 outturn: "the volume of world merchandise trade grew by 2.9%."',
    href: 'https://www.wto.org/english/res_e/booksp_e/trade_outlook25_e.pdf' },
  { org: 'WTO Secretariat', what: 'April 2023 edition — the comparator itself, scored above. Also the source of the 2022 anchors given to the engine.',
    href: 'https://www.wto.org/english/res_e/booksp_e/trade_outlook23_e.pdf' },
  { org: 'WTO Secretariat', what: 'October 2023 update — the mid-year revision to +0.8%, still on the wrong side of zero. Recorded because two successive downgrades both undershot the contraction.',
    href: 'https://www.wto.org/english/res_e/booksp_e/gtos_updt_oct23_e.pdf' },
];
