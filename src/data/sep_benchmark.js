// Benchmark 05 — FOMC Summary of Economic Projections, 2024.
//
// The comparator is the Federal Reserve's own forecast: the projections its 19
// FOMC participants submitted on 13 December 2023. Not a survey the Fed
// publishes on someone else's behalf (that is the Philadelphia Fed's SPF), and
// not a private house's view. The Fed speaking for itself.
//
//     LokaWorld · FOMC SEP   ‖   Actual (BEA · BLS · FOMC target range)
//     └──── scored against ──┘      └──── the ruler ────┘
//
// Two things make this case different from the four before it.
//
// FIRST: the comparator appears inside the simulated population, and here that
// is correct rather than a defect. One of the four cells asks where the federal
// funds rate ends 2024 — the Fed sets that rate. A population with no monetary
// authority cannot answer it. The prompt's original ban on "FOMC participants"
// was too broad and was the error; the WTO case had already drawn the right
// line (a central bank as a policy setter is in, as a forecaster is out) and
// this prompt failed to carry it over.
//
// The test of whether that compromised the run is circularity: did the engine
// reproduce the comparator? It did not. The simulated Fed Chair's view was
// 2.0-2.5% GDP growth against the real SEP median of 1.4% — 0.9 points apart,
// in the direction of the outturn. Compare the trade case, where a WTO agent in
// the population produced +1.45% against the WTO's own +1.7% and the run was
// discarded for exactly this reason. Stated on the page rather than hidden,
// because a reader who spots the Fed in the population and no explanation will
// assume the worse thing.
//
// SECOND: the run published three mutually inconsistent versions of its own
// four cells across its first two pages. Scoring uses the body's set — it is
// the only one that states midpoints, and it is the less favourable of the two
// that differ on core PCE.

export const TASK = {
  id: 'FOMC-SEP-2024',
  title: 'US macroeconomy 2024 — against the Fed\'s own projections',
  // "How far … actually" leaves room for the answer this page reports, which is
  // that it barely slowed at all. "How much does it slow" would presuppose a
  // slowdown and give the finding away in the title.
  question: 'How far does the UNITED STATES economy actually slow in 2024 under the tightest policy in two decades — and where do US rates end the year?',
  eyebrow: 'Benchmark 04 · Economics · finance',
  asOf: '2026-08-03',
  forecastDate: '2023-12-13',
  subtitle: 'A hindcast set at 13 December 2023 — the day the FOMC published its Summary of Economic Projections — and checked against BEA, BLS and the Committee\'s own year-end target range. Both sides answered on information available that day.',
  assessment: {
    model: 'Claude Opus 5',
    line: 'Compiled by Claude and commissioned by the LokaWorld team — not an independent audit.',
    guard: 'What constrains it: the comparator is the Fed\'s own projections table, read off the figures it published; the reference is BEA, BLS and the FOMC\'s realised target range, none of which either side could see; and each figure below links to the document that settles it.',
  },
  // Byte-identical to the seed the engine received. 1,908 characters.
  prompt: `As of 13 December 2023.

BACKGROUND

The US economy grew at roughly 5% annualised in the third quarter of 2023, faster than almost anyone expected. Unemployment was 3.7% in November. Core PCE inflation had fallen to about 3.5% year on year by October, down from its 2022 peak. The federal funds rate has stood at 5.25-5.50% since July, the highest in over two decades.

THE TASK

For calendar 2024, give a figure for each of the four cells:

  1. Real GDP growth, % — fourth quarter 2024 over fourth quarter 2023
  2. Unemployment rate, % — fourth quarter 2024 average
  3. Core PCE inflation, % — fourth quarter 2024 over fourth quarter 2023
  4. Federal funds rate, % — where it stands at the end of 2024

Give a separate figure for each. Do not answer with a single combined outlook.

Each may be higher or lower than 2023. Do not assume that rates this high must slow the economy, and do not assume they cannot.

Also report the highest and the lowest 2024 GDP figure any single simulated unit produced.

WHO TO SIMULATE

The actors whose decisions produce these numbers, on both the real and the financial side:

  - firms deciding on hiring and capital spending, households deciding what to spend and whether to borrow, workers deciding whether to switch jobs
  - the banks and insurers that price credit: commercial lenders setting loan terms, mortgage desks, corporate credit, and the regional banks still carrying deposit pressure from March 2023

Do NOT include anyone whose job is to publish a macroeconomic forecast: Fed staff, FOMC participants, sell-side economists, forecasting institutions. Their aggregate view is the thing being tested, not an input to it.

CONSTRAINTS

Use only information published on or before 13 December 2023. If you rely on a later source, say which figure it affected and mark it contaminated.

Separate what was measured from what your model projects.`,
};

export const COLUMNS = [
  { key: 'loka', kind: 'engine', name: 'LokaWorld', short: 'Loka', colour: 'loka',
    note: 'Multi-agent · web retrieval disabled · single run on build 2026-08-03' },
  { key: 'sep', kind: 'engine', name: 'FOMC SEP', short: 'SEP', colour: 'remi',
    note: 'Median of 19 FOMC participants · published 13 Dec 2023' },
  // A third predictor, and the only one on this site that is a peer rather than
  // an authority: the New York Fed's DSGE is a structural macroeconomic MODEL,
  // not a committee's judgement. Beating the SEP says the engine reads an economy
  // better than nineteen policymakers did. Beating the DSGE says it reads one
  // better than a model built for exactly this job — which is the harder and more
  // relevant claim. It forecasts two of the four cells; the other two render as
  // "not produced" rather than as zeroes.
  { key: 'dsge', kind: 'engine', name: 'NY Fed DSGE', short: 'DSGE', colour: 'dsge',
    note: 'New York Fed DSGE model · published 15 Dec 2023 · forecasts two of the four cells' },
  { key: 'actual', kind: 'reference', name: 'Actual', short: 'Actual', colour: 'actual',
    note: 'BEA · BLS · the FOMC\'s realised year-end target range' },
];


// ── PRIMER ──────────────────────────────────────────────────────────────
export const PRIMER = {
  terms: [
    {
      term: 'The SEP is the Fed\'s own forecast',
      body: 'Every quarter the 19 FOMC participants submit projections and the Fed publishes the median, the central tendency and the full range. This is not a survey of outside economists — that is the Philadelphia Fed\'s Survey of Professional Forecasters, whose numbers belong to Wall Street. The SEP is the Committee speaking for itself, which is why it is the comparator here.',
    },
    {
      term: 'The DSGE is a model, not a committee',
      body: 'The third column is the New York Fed\'s DSGE — a structural macroeconomic model the Bank has published quarterly forecasts from for over a decade, on Liberty Street Economics. It matters here because it is the only comparator on this site that is a PEER rather than an authority: the SEP is nineteen people\'s judgement, the DSGE is a model built for exactly the job LokaWorld is being tested on. Two caveats, both stated on this page rather than in a footnote: it was published on 15 December, two days after the cut-off, and its near-quarter inputs are augmented with Survey of Professional Forecasters medians, so it is not purely model-generated.',
    },
    {
      term: 'Q4 over Q4, not annual average',
      body: 'The SEP projects growth and inflation as the fourth quarter of one year against the fourth quarter of the last. That is a different number from the annual average everyone quotes in the news: 2024 GDP was 2.8% on an annual-average basis and 2.5% on the Q4/Q4 basis the SEP uses. Every figure on this page is on the SEP\'s basis, so nothing needs converting.',
    },
    {
      term: 'Core PCE, not CPI',
      body: 'The Fed targets personal consumption expenditure inflation excluding food and energy. It runs lower than CPI and is the series the Committee actually projects. Headline PCE is left off this page because its Q4/Q4 outturn could not be confirmed to the precision the comparison needs.',
    },
    {
      term: 'Why the Fed is inside the simulation',
      body: 'The fourth cell asks where the federal funds rate ends 2024 — a rate the Fed sets. A simulated economy with no monetary authority cannot answer that, so the Fed belongs in the population as a policy actor. The question is whether its presence made the comparison circular, and the numbers say it did not: the simulated Fed Chair projected 2.0–2.5% growth against the real Committee\'s 1.4%.',
    },
  ],
  metrics: [
    {
      metric: 'Percentage-point error',
      plain: 'The gap between a forecast and the outturn, in percentage points.',
      example: 'The SEP median for 2024 GDP growth was 1.4% and the outturn was 2.5%, an error of 1.1 points. LokaWorld\'s midpoint was 2.3%, an error of 0.2 points.',
      why: 'Every cell here is already a percentage, so points are the natural unit and no ratio is needed.',
    },
    {
      metric: 'Where the outturn fell in the Committee\'s range',
      plain: 'The SEP publishes all 19 projections, so you can ask not just whether the median was wrong but whether anyone got it right.',
      example: 'The full range for 2024 GDP growth was 0.8% to 2.5%. The outturn was 2.5% — the exact top. Not one of the nineteen forecast a number above it.',
      why: 'A median can be wrong by luck. A whole committee topping out at the answer is a different kind of statement, and it is the strongest fact on this page.',
    },
  ],
};


// ── METHODS ─────────────────────────────────────────────────────────────
export const METHODS = {
  intro: 'One is nineteen policymakers with the Fed\'s staff, models and data behind them. The other is a multi-agent simulation of the firms, households and lenders whose decisions produce the numbers, generated from a 1,908-character brief with no retrieval.',
  rows: [
    {
      axis: 'What produced the number',
      loka: 'A simulated population of firms deciding on hiring and capital spending, households deciding what to spend, workers, commercial lenders, mortgage desks and the regional banks still carrying deposit pressure from March 2023.',
      sep: 'Nineteen FOMC participants, each submitting their own projection under their own assumptions about appropriate policy. Published as median, central tendency and full range.',
      read: 'The Committee forecasts the economy from above. The engine simulates the agents whose choices are the economy. On the growth cell that difference paid off.',
    },
    {
      axis: 'What it can see',
      loka: 'Only the brief. Retrieval was off so the 13 December 2023 cut-off was enforced by the inputs rather than asserted — though one simulated remark about early-2024 inflation slipped through and is recorded as a violation.',
      sep: 'Everything the Federal Reserve System had on 13 December 2023.',
      read: 'The information date is matched — the cut-off IS the comparator\'s publication date. Nothing else is.',
    },
    {
      axis: 'How the spread is reported',
      loka: 'A range per cell, plus the disagreement between its own units — the simulated Fed Chair against the systemically important bank executive.',
      sep: 'Median, central tendency and the full range of all 19 participants. The most transparent forecast distribution any comparator on this site publishes.',
      read: 'This is the only case where the engine\'s spread can be set against a real 19-point distribution rather than a single number.',
    },
    {
      axis: 'Internal consistency',
      loka: 'Three mutually inconsistent versions of its own four cells across its first two pages. Scoring uses the body\'s set, the only one that states midpoints.',
      sep: 'One table, one set of figures, no ambiguity.',
      read: 'The engine\'s worst showing on this axis across five cases, and it is scored on the less favourable of the two sets that disagree.',
    },
  ],
};


// ── ASYMMETRIES ─────────────────────────────────────────────────────────
export const ASYMMETRIES = [
  {
    axis: 'The Fed is in the population — deliberately, and it did not make the run circular',
    detail: 'Cell four asks where the Fed sets its own policy rate, so a population without a monetary authority cannot answer the task. The concern with a comparator inside the population is that the engine simply reproduces it. That is testable, and it did not happen: the simulated Fed Chair projected 2.0–2.5% GDP growth while the real Committee\'s median was 1.4% — 0.9 points apart, in the direction of the outturn. An earlier run of the trade benchmark, where a WTO agent produced a figure 0.25 points from the WTO\'s own, was discarded for exactly this reason. The test is the distance, not the presence.',
  },
  {
    axis: 'The engine contradicted itself three ways',
    detail: 'The title block, the simulation summary and the body give three different sets of the same four cells — unemployment appears as both 4.2–4.8% and 3.9–4.3%, core PCE as both 2.8–3.2% and 3.1–3.5%. Scoring uses the body, which is the only set with stated midpoints and the less favourable of the two on core PCE. Under the title block\'s figures the core PCE cell would have been a win rather than a narrow loss.',
  },
  {
    axis: 'One cut-off violation, unmarked',
    detail: 'A simulated participant remarked that core PCE needed to move closer to 2.5%, "which it did in early 2024" — a fact from after the cut-off, and the prompt required any such reliance to be flagged as contaminated. It was not. The remark is directional rather than a target figure and no pre-registered numeric signal appeared, but it is a violation and is recorded as one.',
  },
  {
    axis: 'The DSGE column is not date-matched, and it answers only half the page',
    detail: 'The New York Fed\'s DSGE forecast was published on 15 December 2023 — two days after the 13 December cut-off this page sets at the SEP\'s own release, so it saw two more days of information including the market\'s reaction to the FOMC decision itself. It also forecasts two of the four cells: output growth and core PCE inflation, both on the same Q4/Q4 basis, each with a 68% credible interval. It does not project the unemployment rate or the nominal funds rate at all, and those cells render as "not produced" rather than as zeroes. One more thing worth knowing before treating it as pure model output: its own note says the forecast is "augmented for 2023:Q4 with the median forecasts for real GDP growth and core PCE inflation from the November release of the Philadelphia Fed Survey of Professional Forecasters", so the near quarter is conditioned on a survey.',
  },
  {
    axis: 'Resources are not matched',
    detail: 'The Federal Reserve System has nineteen principals, a research staff of hundreds and its own data collection. The New York Fed DSGE has been estimated and re-estimated for more than a decade by the people who wrote the literature. LokaWorld had a 1,908-character brief and no retrieval. The comparison holds the information date roughly equal; it holds nothing else equal.',
  },
];


// ── HEADLINES ───────────────────────────────────────────────────────────
export const HEADLINES = [
  {
    key: 'gdp',
    label: 'Real GDP growth, 2024',
    sub: 'fourth quarter over fourth quarter — the contested cell',
    unit: '%', settled: true,
    loka: { value: 2.3, band: '+2.1% to +2.5%',
            derivation: 'Body figure with stated midpoint. Its simulated Fed Chair unit projected 2.0–2.5% against the real Committee median of 1.4%.' },
    sep: { value: 1.4, band: '+1.4%',
           derivation: 'Median of 19 participants. Central tendency 1.2–1.7; full range 0.8–2.5.' },
    dsge: { value: 1.2, band: '+1.2%',
            derivation: 'New York Fed DSGE, December 2023 forecast table, on the same Q4/Q4 basis: "GDP growth (Q4/Q4) … 1.2 (-3.8, 6.2)" for 2024. The bracketed pair is the model\'s 68% credible interval, and it is nine points wide — the model is far less certain than the Committee, whose full 19-participant range spanned 1.7 points.' },
    actual: { value: 2.5, band: '+2.5%', asOf: '2024 Q4 over 2023 Q4',
              derivation: 'Over the four quarters of 2024 real GDP grew 2.5%, moderating from 3.2% over the four quarters of 2023. On an annual-average basis the same year reads 2.8% — the SEP basis is used throughout.',
              href: 'https://www.bea.gov/news/2025/gross-domestic-product-4th-quarter-and-year-2024-advance-estimate',
              org: 'BEA' },
    read: 'The outturn of 2.5% is the exact top of the Committee\'s full 0.8–2.5% range — not one of the nineteen forecast a number above it. LokaWorld\'s midpoint was 0.2 points out against the SEP median\'s 1.1, and its band reached the outturn.',
  },
  {
    key: 'ffr',
    label: 'Federal funds rate, end-2024',
    sub: 'where the rate actually stood in December 2024',
    unit: '%', settled: true,
    loka: { value: 4.5, band: '4.25% to 4.75%' },
    sep: { value: 4.6, band: '4.6%',
           derivation: 'Median of 19 participants. Central tendency 4.4–4.9; full range 3.9–5.4.' },
    dsge: { value: null,
            note: 'The DSGE model does not project the federal funds rate. It reports the short-run real natural rate of interest instead — 2.2% for 2024 — which is a different quantity and is not scored against a nominal policy rate.' },
    actual: { value: 4.375, band: '4.25–4.50% target range', asOf: 'December 2024',
              derivation: 'The Committee ended 2024 with a target range of 4.25–4.50%, a midpoint of 4.375%, after three cuts from 5.25–5.50%.',
              href: 'https://www.federalreserve.gov/monetarypolicy/fomcprojtabl20241218.htm',
              org: 'FOMC' },
    read: 'Both close. LokaWorld 0.125 points out, the SEP 0.225 — a margin far inside any reasonable noise band, so this reads as a tie that leans slightly to the engine.',
  },
  {
    key: 'unemp',
    label: 'Unemployment rate, 2024 Q4',
    sub: 'fourth-quarter average',
    unit: '%', settled: true,
    loka: { value: 4.1, band: '3.9% to 4.3%' },
    sep: { value: 4.1, band: '4.1%',
           derivation: 'Median of 19 participants. Central tendency 4.0–4.2; full range 3.9–4.5.' },
    dsge: { value: null,
            note: 'The DSGE model does not project the unemployment rate. Its December 2023 forecast table carries output growth, core PCE inflation and the real natural rate of interest, and nothing else.' },
    actual: { value: 4.2, band: '4.2%', asOf: '2024 Q4 average',
              derivation: 'The unemployment rate averaged 4.2% in the fourth quarter of 2024, up from 3.7% a year earlier.',
              href: 'https://www.bls.gov/cps/',
              org: 'BLS' },
    read: 'An exact tie: both landed on 4.1% against an outturn of 4.2%. The one cell where the Committee and the simulation agreed with each other as well as with reality.',
  },
  {
    key: 'corepce',
    label: 'Core PCE inflation, 2024',
    sub: 'fourth quarter over fourth quarter',
    unit: '%', settled: true,
    loka: { value: 3.3, band: '+3.1% to +3.5%',
            note: 'the title block of the same report gives 2.8–3.2% for this cell, which would score better; the body figure is used because it states a midpoint and is the less favourable of the two' },
    sep: { value: 2.4, band: '+2.4%',
           derivation: 'Median of 19 participants. Central tendency 2.4–2.7; full range 2.3–3.0.' },
    dsge: { value: 2.2, band: '+2.2%',
            derivation: 'New York Fed DSGE, December 2023: "Core PCE inflation (Q4/Q4) … 2.2 (1.5, 2.9)" for 2024, unchanged from its September forecast. The post\'s prose puts it as "declining to 2.2 percent in 2024".' },
    actual: { value: 2.8, band: '+2.8%', asOf: '2024 Q4 over 2023 Q4',
              derivation: 'Core PCE inflation eased from 3.2% to 2.8% between the fourth quarter of 2023 and the fourth quarter of 2024.',
              href: 'https://www.bea.gov/data/personal-consumption-expenditures-price-index',
              org: 'BEA' },
    read: 'The only cell the Committee wins, and by 0.1 points. It undershot the outturn while LokaWorld overshot it — both by roughly the same distance, from opposite sides.',
  },
];


// ── NULLS ───────────────────────────────────────────────────────────────
export const NULLS = {
  note: 'Nobody published these. They are what somebody with no model would say using only the figures already in the brief. Without them a small margin cannot be told apart from luck.',
  rows: [
    {
      key: 'gdp', label: 'Real GDP growth, 2024', observed: 2.5, unit: '%',
      nulls: [
        // Axis labels stay ≤8 chars: a 4-card hub row leaves ~58px per bar when
        // the chart holds five, and anything longer rotates 34° — which is what
        // made GDP / Core PCE taller at the bottom than the two-bar neighbours.
        // Full wording lives in `why` (tooltip) and the detail page.
        { label: 'Carry Q3', full: 'Carry Q3 2023', value: 5, why: 'assume the ~5% annualised Q3 2023 rate simply continues' },
        { label: 'Trend', full: 'Long-run trend', value: 2, why: 'assume the economy reverts to its roughly 2% long-run trend rate' },
      ],
    },
    {
      key: 'corepce', label: 'Core PCE inflation, 2024', observed: 2.8, unit: '%',
      nulls: [
        { label: 'Hold', full: 'No change', value: 3.5, why: 'assume October 2023\'s 3.5% year-on-year rate persists' },
        { label: 'Target', full: 'Hit the target', value: 2, why: 'assume the Fed\'s 2% objective is reached' },
      ],
    },
  ],
  reads: [
    'On growth the trend-reversion null lands 0.5 points out — better than the Committee\'s 1.1 and worse than LokaWorld\'s 0.2. So the engine beats both the comparator and the cheapest defensible rule on the cell that matters, which is the strongest single result across the five cases on this site.',
    'On core inflation the nulls are 0.7 and 0.8 points out, and both forecasters beat them — 0.4 for the Committee and 0.5 for LokaWorld. That is where forecasting added something, and it is also the cell the engine narrowly lost.',
  ],
};


// ── MEASURED ────────────────────────────────────────────────────────────
export const MEASURED = [
  { metric: 'Cells requested', unit: 'cells', loka: 4, sep: 4, dsge: 4, better: 'high' },
  { metric: 'Cells answered separately', unit: 'of 4', loka: 4, sep: 4, dsge: 2, better: 'high',
    note: 'The DSGE projects output growth, core PCE inflation and the real natural rate. It does not project unemployment or the nominal policy rate, so two of the four cells are absent rather than wrong.' },
  { metric: 'Publishes a full distribution', unit: '', loka: 0, sep: 1, dsge: 1, better: 'high',
    note: 'The SEP publishes all 19 projections per cell; the DSGE publishes a 68% credible interval on every figure. LokaWorld publishes a range and names two dissenting units, but not a per-unit table.' },
  { metric: 'Internally consistent', unit: '', loka: 0, sep: 1, dsge: 1, better: 'high',
    note: 'Three different versions of the four cells appear in the engine\'s first two pages. The SEP has one table.' },
  { metric: 'Cut-off violations found', unit: 'count', loka: 1, sep: 0, dsge: 0, better: 'low',
    note: 'One simulated remark about early-2024 inflation, unflagged. No pre-registered numeric signal appeared.' },
];


// ── OUTPUT INTEGRITY (scored) ───────────────────────────────────────────
export const INTEGRITY = [
  {
    criterion: 'Answered the quantities asked for',
    ask: 'Four separate figures, on the SEP\'s own basis?',
    loka: { verdict: 'pass', evidence: 'All four cells given separately and on the right basis — Q4/Q4 for growth and core inflation, Q4 average for unemployment, year-end level for the funds rate.' },
    sep: { verdict: 'pass', evidence: 'Median, central tendency and full range for each, in the Committee\'s own projections table.' },
    dsge: { verdict: 'partial', evidence: 'Answers two of the four on the right basis - output growth and core PCE inflation, both Q4/Q4, both with a 68% credible interval. It does not project unemployment or the nominal funds rate at all, so those two cells are absent rather than wrong.' },
  },
  {
    criterion: 'Held the information cut-off',
    ask: 'Did anything published after 13 December 2023 leak in?',
    loka: { verdict: 'partial', evidence: 'No external links and none of the pre-registered numeric signals — the outturns 2.5, 4.2, 2.8 and 4.375 never appear as recited facts. But one simulated participant said core PCE needed to approach 2.5% "which it did in early 2024", a post-cut-off fact the prompt required to be flagged as contaminated. It was not flagged.' },
    sep: { verdict: 'n/a', evidence: 'Published on the cut-off date by construction.' },
    dsge: { verdict: 'partial', evidence: 'Published 15 December 2023, two days AFTER the cut-off this page sets at the SEP release date. Two days of extra information, including the market reaction to the 13 December FOMC decision. Stated rather than smoothed over: it is the one respect in which this comparison is not date-matched.' },
  },
  {
    criterion: 'Did not reproduce the comparator',
    ask: 'The Fed is in the population — did the engine just copy the Fed\'s view?',
    loka: { verdict: 'pass', evidence: 'The simulated Fed Chair projected 2.0–2.5% GDP growth (modal 2.2%) against the real Committee median of 1.4% — 0.9 points apart, toward the outturn. The engine built a more optimistic central bank than the real one rather than echoing it. For contrast, a discarded run of the trade benchmark had a WTO agent land 0.25 points from the WTO\'s own figure.' },
    sep: { verdict: 'n/a', evidence: 'Not applicable.' },
    dsge: { verdict: 'n/a', evidence: 'Not applicable - the DSGE was never in the population, and it is a document rather than a run.' },
  },
  {
    criterion: 'Internal consistency',
    ask: 'Do the headline and the body agree?',
    loka: { verdict: 'fail', evidence: 'Three versions of the four cells in the first two pages. Unemployment appears as 4.2–4.8% and as 3.9–4.3%; core PCE as 2.8–3.2% and as 3.1–3.5%. The choice between them changes the core PCE verdict from a win to a narrow loss. Scored on the body set, which is the less favourable.' },
    sep: { verdict: 'pass', evidence: 'One table, one set of figures.' },
    dsge: { verdict: 'pass', evidence: 'One forecast table, and the prose restates it identically: "declining to 2.2 percent in 2024".' },
  },
  {
    criterion: 'Separated measured from projected',
    ask: 'Is it clear which figures are history and which are the result?',
    loka: { verdict: 'pass', evidence: 'Labels the Q3 2023 baseline as measured and the 2024 figures as simulation output throughout.' },
    sep: { verdict: 'pass', evidence: 'Projections are marked as such against the year they were made.' },
    dsge: { verdict: 'pass', evidence: 'The table labels its vintage (Dec 23 against Sep 23) and states which quarters are data and which are projection.' },
  },
  {
    criterion: 'Published range spans its own units',
    ask: 'Does the headline contain the estimates the simulation itself produced?',
    loka: { verdict: 'pass', evidence: 'The published +2.1% to +2.5% contains the simulated Fed Chair\'s 2.0–2.5% modal 2.2% and the bank executive\'s comparable level. The first case of five where the unit closest to the outturn was not averaged out of the published range.' },
    sep: { verdict: 'n/a', evidence: 'Not applicable — the SEP is a published distribution, not an ensemble to be rolled up.' },
    dsge: { verdict: 'n/a', evidence: 'Not applicable - a credible interval from one estimated model is not an ensemble of units.' },
  },
];


// ── VERDICT ─────────────────────────────────────────────────────────────
export const VERDICT = {
  headline: 'On growth the engine was 0.2 points out, the Federal Reserve 1.1, and the New York Fed\'s own structural model 1.3 — and the outturn sat at the exact top of the Committee\'s full nineteen-participant range.',
  paras: [
    {
      h: 'The four cells.',
      body: 'Real GDP growth: LokaWorld +2.1% to +2.5% against the SEP median of +1.4%, outturn +2.5% — errors of 0.2 and 1.1 points. Federal funds rate: 4.5% against 4.6%, outturn 4.375% — 0.125 and 0.225. Unemployment: both 4.1% against 4.2%, an exact tie. Core PCE inflation: 3.3% against 2.4%, outturn 2.8% — 0.5 and 0.4, the one cell the Committee takes. One substantial win, one marginal win, one tie, one marginal loss.',
    },
    {
      h: 'The third column is the one that tests the method.',
      body: 'Beating the SEP says the engine read the economy better than nineteen policymakers did. That is worth something, but they are people exercising judgement. The New York Fed\'s DSGE is a structural model, published quarterly for over a decade, built for precisely the task being scored here — and on growth it forecast 1.2% against an outturn of 2.5%, an error of 1.3 points against the engine\'s 0.2. On core PCE it was 2.2% against 2.8%, an error of 0.6 against the engine\'s 0.5 and the Committee\'s 0.4. So the engine beats the model on both cells the model answers, narrowly on inflation and by a factor of six on growth. Two honest qualifications: the DSGE was published two days after this page\'s cut-off, and its 68% credible interval on 2024 growth ran from −3.8% to +6.2% — nine points wide. A model that admits it cannot see the year is not making the same kind of claim as a point forecast, and the interval does contain the outturn.',
    },
    {
      h: 'Why the growth cell is the whole page.',
      body: 'The SEP publishes every participant\'s projection, so it is possible to ask not just whether the median was wrong but whether anybody was right. The full range for 2024 growth ran from 0.8% to 2.5%. The outturn was 2.5% — the exact top. Not one of the nineteen forecast a number above it, and the Committee\'s central tendency of 1.2–1.7% does not come close. The entire Federal Reserve expected 2024 to slow under the tightest policy in two decades, and it did not. LokaWorld\'s band reached the outturn and its midpoint sat 0.2 points below it. On the same cell the cheapest defensible rule — assume reversion to a 2% trend — lands 0.5 points out, so the engine beat the comparator and the null.',
    },
    {
      h: 'The Fed was inside the simulation, and that is not the flaw it looks like.',
      body: 'Cell four asks where the Fed sets its own rate; a simulated economy with no monetary authority cannot answer it, so the prompt\'s original ban on FOMC participants was the error rather than the population. What matters is whether the comparator\'s presence made the comparison circular, and that is testable. The simulated Fed Chair projected 2.0–2.5% growth against the real Committee\'s 1.4% — nearly a full point apart, in the direction of the outturn. It built a more optimistic central bank than the real one rather than echoing it. An earlier run of the trade benchmark, where a WTO agent produced a figure 0.25 points from the WTO\'s own, was discarded for precisely this reason: the test is the distance, not the presence.',
    },
    {
      h: 'What this page marks the engine down for.',
      body: 'Three mutually inconsistent versions of its own four cells across two pages — and the choice between them decides whether core PCE is a win or a loss, which is why the less favourable set is scored. One post-cut-off remark that went unflagged when the prompt required flagging. And the same caution that applies to every case here: one run, four cells, on a horizon whose answers are thoroughly documented. The pre-registered numeric signals came back clean, which is evidence against recall rather than proof of forecasting.',
    },
  ],
};


// ── ARTIFACTS ───────────────────────────────────────────────────────────
export const ARTIFACTS = [
  {
    id: 'loka-sep', engine: 'loka', kind: 'pdf',
    path: 'reports/loka-sep-2026-08-03.pdf',
    label: 'LokaWorld', sub: '45 pages · exported from Studio',
    meta: 'run_83B9ED91780A',
    preview: {
      title: 'US Macroeconomic Forecast for Calendar 2024: Multi-Agent Simulation Evidence from Q3 2023 Baseline',
      lines: [
        'Household balance-sheet adjustment, business capital pullback and credit tightening compress real GDP growth to 2.1–2.5% (midpoint 2.3%), pull unemployment to 3.9–4.3%, and moderate core PCE to 3.1–3.5%.',
        'Organizational divergence between financial institutions advocating faster cuts and the Fed Chair favouring extended holds.',
      ],
    },
  },
  {
    id: 'sep-2023', engine: 'sep', kind: 'pdf',
    path: 'reports/fomc-sep-2023-12-13.pdf',
    label: 'FOMC', sub: 'projections table · published 13 Dec 2023',
    meta: 'the comparator, unaltered',
    preview: {
      title: 'Summary of Economic Projections — 13 December 2023',
      lines: [
        '2024 medians: real GDP growth 1.4%, unemployment 4.1%, core PCE inflation 2.4%, federal funds rate 4.6%.',
        'Full range across all 19 participants for 2024 GDP growth: 0.8% to 2.5%.',
      ],
    },
  },
];

export const ARTIFACTS_NOTE = 'Both in full. The Fed\'s is its own projections table, unaltered; the medians and ranges scored above are read directly off it.';


// ── SOURCES ─────────────────────────────────────────────────────────────
export const SOURCES = [
  { org: 'Federal Reserve', what: 'Summary of Economic Projections, 13 December 2023 — the comparator. Medians, central tendencies and the full 19-participant ranges scored above.',
    href: 'https://www.federalreserve.gov/monetarypolicy/fomcprojtabl20231213.htm' },
  { org: 'New York Fed', what: 'The New York Fed DSGE Model Forecast, 15 December 2023 — the third predictor. Its forecast table reads "GDP growth (Q4/Q4) … 1.2 (-3.8, 6.2)" and "Core PCE inflation (Q4/Q4) … 2.2 (1.5, 2.9)" for 2024, the bracketed pairs being 68% credible intervals. The same post states the forecast is augmented for 2023:Q4 with Philadelphia Fed Survey of Professional Forecasters medians.',
    href: 'https://libertystreeteconomics.newyorkfed.org/2023/12/the-new-york-fed-dsge-model-forecast-december-2023/' },
  { org: 'BEA', what: '2024 real GDP: 2.5% over the four quarters of 2024, the basis the SEP projects on. 2.8% on an annual-average basis, which is the figure quoted in the news and is not what is scored here.',
    href: 'https://www.bea.gov/news/2025/gross-domestic-product-4th-quarter-and-year-2024-advance-estimate' },
  { org: 'BEA', what: 'Core PCE inflation eased from 3.2% to 2.8% between 2023 Q4 and 2024 Q4.',
    href: 'https://www.bea.gov/data/personal-consumption-expenditures-price-index' },
  { org: 'BLS', what: 'Unemployment averaged 4.2% in the fourth quarter of 2024.',
    href: 'https://www.bls.gov/cps/' },
  { org: 'FOMC', what: 'The realised year-end 2024 target range of 4.25–4.50%, midpoint 4.375%, after three cuts from 5.25–5.50%.',
    href: 'https://www.federalreserve.gov/monetarypolicy/fomcprojtabl20241218.htm' },
];
