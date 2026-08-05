// Benchmark 06 — the World Bank's gold price forecast for 2024.
//
// The cleanest comparator relationship on this site after the WTO case, and for
// the same reason: the World Bank forecasts the gold price in Table 1 of its
// Commodity Markets Outlook AND publishes the realised annual average in the
// same table of a later edition. Same institution, same series, same unit, same
// annual-average definition.
//
//     LokaWorld · World Bank (Oct 2023 forecast)  ‖  Actual (World Bank, Oct 2025)
//     └────────── scored against ──────────────┘      └──── the ruler ────┘
//
// Three things make this case worth its place.
//
// FIRST — it passes the gate the IATA case failed. That gate was added after the
// air cargo run: the comparator's miss has to be attributable to reasoning
// available at the cut-off, not to a shock that had not happened yet. IATA's
// December 2023 outlook never mentions the Red Sea, Suez or the Houthis, so its
// 6.8-point miss was caused by an event that had barely begun on its own
// publication date. The World Bank, by contrast, wrote in the same document as
// its forecast that "heightened geopolitical risk could lead to much higher gold
// prices" and that gold had already risen 8% — and still printed 1,900 for 2024
// and 1,700 for 2025. A weighting error on information it held.
//
// SECOND — the mechanism was withheld from the brief and the run found it. The
// World Bank's executive summary mentions central bank purchases zero times; it
// attributes gold's moves to the dollar, real rates and geopolitics. Central bank
// accumulation is what actually drove 2024. So the brief says nothing about it
// while the population contains central banks and official reserve managers: the
// actor is given, the conclusion is not. The run's own headline names "Central
// Banks' Accumulation" as the dominant driver.
//
// THIRD — the aggregation defect appears for the sixth time and this page states
// what it cost. Tallying every price band in the run, the modal band is
// 2,000–2,150 with 27 occurrences, above the published headline of 1,950–2,050.
// Publishing its own modal band would have scored 313 instead of 388. It is
// scored on the published headline anyway, because the SEP run's three
// inconsistent versions were scored on the least favourable and the IATA run's
// one favourable line was refused. The rule does not reverse when it helps.
//
// RULES the renderer enforces, unchanged since Benchmark 02:
//   1. null renders "not produced" / "not published", never zero.
//   2. `settled` is three-valued: true / 'pending' / false.
//   3. Every scored verdict carries `evidence`.
//   4. `comparable: false` means it answered a different quantity than the
//      reference measures — plotted, stated, never divided into the reference.

export const TASK = {
  id: 'WB-GOLD-2024',
  title: 'Gold in 2024 — against the World Bank\'s own price forecast',
  question: 'How much does an ounce of gold average on the WORLD market over the whole of 2024, with real rates at a two-decade high and a war just started in the Middle East?',
  eyebrow: 'Benchmark 05 · Economics · finance · commodities',
  asOf: '2026-08-03',
  forecastDate: '2023-10-26',
  subtitle: 'A hindcast set at 26 October 2023 — the release date printed on the World Bank\'s forecast table — and checked against the same institution\'s later measurement of the same series. Both sides answered on information available that day.',
  assessment: {
    model: 'Claude Opus 5',
    line: 'Compiled by Claude and commissioned by the LokaWorld team — not an independent audit.',
    guard: 'What constrains it: the comparator is a dated publication whose figure is read off its own Table 1, the reference is the same table in a later edition of the same series, and the column mapping was cross-checked against Brent in the same table before any figure here was used.',
  },
  // Byte-identical to the seed the engine received. 2,027 characters.
  prompt: `As of 26 October 2023.

BACKGROUND

Gold averaged USD 1,801 per troy ounce in 2022 and has traded above that level
for much of 2023. It fell 3% in the third quarter on a stronger US dollar and
concerns that interest rates would stay higher for longer. The federal funds
rate has stood at 5.25-5.50% since July, the highest in over two decades.

Since the conflict in the Middle East began on 7 October, gold has risen 8%.
Base metal prices have edged down over the same period, weighed on by continued
weakness in China's construction and heavy industry.

THE TASK

Give one figure: the average gold price in US dollars per troy ounce for
calendar 2024. A single number or a narrow band.

This is the average across all twelve months of 2024 — not the year's high, and
not the price on any single day. A year that spikes late can still average close
to where it began.

The figure may be above or below the 2023 average. Do not assume rates this high
must hold gold down, and do not assume conflict must push it up.

Also report the highest and the lowest figure any single simulated unit
produced, and name the decisive driver behind your answer.

WHO TO SIMULATE

The actors whose decisions set the gold price:

  - central banks and official reserve managers deciding what share of reserves
    to hold in gold rather than in foreign currency or government debt
  - investors and asset allocators choosing between gold and interest-bearing
    assets as rate expectations move
  - jewellery and retail buyers in the large consuming markets, and the
    refiners and miners on the supply side

Do NOT include anyone whose job is to publish a commodity price forecast:
commodity strategists, bank research desks, forecasting institutions. Their
aggregate view is the thing being tested, not an input to it.

CONSTRAINTS

Use only information published on or before 26 October 2023. If you rely on a
later source, say which figure it affected and mark it contaminated.

Separate what was measured from what your model projects.`,
};

export const COLUMNS = [
  { key: 'loka', kind: 'engine', name: 'LokaWorld', short: 'Loka', colour: 'loka',
    note: 'Multi-agent · 200 units · web retrieval disabled · single run on build 2026-08-03' },
  { key: 'wb', kind: 'engine', name: 'World Bank', short: 'World Bank', colour: 'remi',
    note: 'Commodity Markets Outlook, Table 1 · released 26 Oct 2023' },
  { key: 'actual', kind: 'reference', name: 'Actual', short: 'Actual', colour: 'actual',
    note: 'World Bank Commodity Markets Outlook, October 2025 — the same Table 1 series' },
];


// ── PRIMER ──────────────────────────────────────────────────────────────
export const PRIMER = {
  terms: [
    {
      term: 'The annual average, not the peak',
      body: 'The scored quantity is what an ounce of gold averaged across all twelve months of 2024 — $2,388. It is not the year\'s high, which was far above that. This distinction is the reason the case is worth running: the peak is widely remembered and the average is not, so a model reciting a familiar fact would land somewhere other than the answer.',
    },
    {
      term: 'The World Bank forecasts gold and also measures it',
      body: 'Table 1 of the Commodity Markets Outlook carries both the forecast and, two years later, the realised annual average for the same year, in the same unit, from the same institution. The comparator column and the reference column are the same publication at different dates. That removes every definitional argument — no second provider, no currency conversion, no basis gap.',
    },
    {
      term: 'Why the level is scored and not the percentage change',
      body: 'The World Bank forecast +5.6% for 2024, and the outturn was +22.9%. But those percentages sit on different bases: the Bank computed its from its own 2023 estimate of $1,800, and the realised 2023 average came in at $1,943. Comparing 1,900 against 2,388 in dollars per troy ounce is basis-free and is what is scored here.',
    },
    {
      term: 'Why central banks are in the population but not in the brief',
      body: 'Central bank reserve buying is what drove gold in 2024, and the World Bank\'s own summary of October 2023 never mentions it. Naming it in the brief would have handed over the answer. Naming the actor without the conclusion is the design: central banks and official reserve managers are in the simulated population, and whether they decide to keep buying is the thing being tested.',
    },
  ],
  metrics: [
    {
      metric: 'Dollar error per troy ounce',
      plain: 'The gap between a forecast and the realised annual average, in US dollars an ounce.',
      example: 'The World Bank forecast $1,900 against an outturn of $2,388 — an error of $488. LokaWorld\'s midpoint was $2,000, an error of $388.',
      why: 'Both sides answered in the same unit on the same series, so dollars are the natural measure and no ratio is needed.',
    },
    {
      metric: 'Robustness across band conventions',
      plain: 'LokaWorld answered with a range. How a range is collapsed to one number can decide a close result, so all three conventions are reported.',
      example: 'Midpoint 2,000 → error 388. Nearest edge 2,050 → 338. Furthest edge 1,950 → 438. The comparator is 488 in every case.',
      why: 'A margin that only survives the most flattering convention is not a result. This one survives the least flattering.',
    },
  ],
};


// ── METHODS ─────────────────────────────────────────────────────────────
export const METHODS = {
  intro: 'One is the World Bank\'s commodity research team with its own price database and forecasting apparatus. The other is a multi-agent simulation of the reserve managers, allocators, jewellery buyers and miners whose decisions set the price, generated from a 2,027-character brief with no retrieval.',
  rows: [
    {
      axis: 'What produced the number',
      loka: 'A simulated population of 200 units across four constituencies: central banks and official reserve managers, institutional investors and asset allocators, jewellery and retail buyers, and mining producers.',
      wb: 'The World Bank\'s commodity price forecast, published as a single figure per commodity per year in Table 1 of the Commodity Markets Outlook, with no distribution and no range.',
      read: 'The Bank forecasts the price from above. The engine simulates the actors whose bids and reserve decisions are the price. The gap between them on this row is the whole page.',
    },
    {
      axis: 'What it can see',
      loka: 'Only the brief. Retrieval was off, so the 26 October 2023 cut-off was enforced by the inputs rather than asserted.',
      wb: 'Everything the World Bank held on 26 October 2023, including its own commodity price database.',
      read: 'The information date is matched — the cut-off IS the comparator\'s release date, printed on its own table. Nothing else is matched.',
    },
    {
      axis: 'Whether the driver was identified',
      loka: 'Names central bank accumulation as the dominant structural support, and splits its own reserve managers on whether the buying is cyclical or structural.',
      wb: 'Attributes gold\'s recent moves to a stronger dollar, higher-for-longer rates and geopolitical risk. Central bank purchases are not mentioned in the executive summary at all.',
      read: 'The engine named the driver the comparator omitted — and it was not given that driver in the brief. This is the strongest methodological result across the six cases here.',
    },
    {
      axis: 'How the spread is reported',
      loka: 'A base-case band plus a tail band of 1,800–2,400, and named per-unit ranges: the PBOC modelling team at 2,050–2,350, the risk-compliance function at 1,900–2,050.',
      wb: 'A single number. No range, no distribution, no scenario.',
      read: 'The engine\'s tails bracket the outturn while its published base case does not — which is the defect this page states rather than hides.',
    },
    {
      axis: 'Internal consistency',
      loka: 'One band, stated the same way in the title, the summary, the scenario section and the body. No contradiction.',
      wb: 'One table, one figure.',
      read: 'The engine\'s best showing on this axis. The SEP run gave three mutually inconsistent versions of its own cells and the air cargo run gave three different values for one quantity.',
    },
  ],
};


// ── ASYMMETRIES ─────────────────────────────────────────────────────────
export const ASYMMETRIES = [
  {
    axis: 'The engine\'s own aggregation cost it about 75 dollars of accuracy',
    detail: 'Tallying every price band stated anywhere in the run: 2,000–2,150 appears 27 times and is the document\'s modal band, 1,900–2,050 appears 11 times, and bands reaching 2,400 appear 8 times between them. The published headline of 1,950–2,050 sits below its own most-frequent band. Had it published 2,000–2,150 the error would have been 313 rather than 388. It is scored on the published headline regardless: the SEP run\'s three inconsistent versions were scored on the least favourable of them, and the air cargo run\'s single favourable line was refused rather than used. The rule does not reverse when it would help. This is the sixth case in which the published range fails to span the units underneath it.',
  },
  {
    axis: 'Neither side called the rally — the engine was less wrong, not right',
    detail: 'Gold averaged $2,388 in 2024. LokaWorld said 1,950–2,050 and the World Bank said 1,900. Both underestimated, by 16.2% and 20.4% of the outturn respectively. The engine\'s tail band reached 2,400 and its most bullish unit reached 2,350, so the outturn was inside the range of views it generated — but the figure it published was not close to it. A page that presented this as a forecasting success would be overclaiming.',
  },
  {
    axis: 'The comparator\'s figure carries a low base, and that flatters the dollar comparison slightly',
    detail: 'The World Bank estimated 2023 at $1,800 while the realised 2023 average came in at $1,943 — it was 143 dollars low on a year that was already ten months finished. Its 2024 figure of $1,900 therefore embeds that low base. Scored on the level, this counts against it in full. Scored on the percentage change it would look worse still (+5.6% against +22.9%), which is one reason the level is what this page uses. Read the 488 as the distance between two published answers to the same question, not as a claim about the Bank\'s reasoning quality.',
  },
  {
    axis: 'Resources are not matched',
    detail: 'The World Bank runs a commodity research unit with its own price database, a published methodology and 46 commodities under coverage. LokaWorld had a 2,027-character brief and no retrieval. The comparison holds the information date equal; it holds nothing else equal.',
  },
];


// ── HEADLINES ───────────────────────────────────────────────────────────
export const HEADLINES = [
  {
    key: 'gold2024',
    label: 'Average gold price, calendar 2024',
    sub: 'US dollars per troy ounce, averaged across all twelve months',
    unit: '$', settled: true,
    loka: { value: 2000, band: '$1,950–$2,050',
            derivation: 'Base-case band, stated identically in the title, the executive summary, the scenario section and the body. Tail band 1,800–2,400. Most bullish unit: the PBOC modelling team at 2,050–2,350.' },
    wb: { value: 1900, band: '$1,900',
          derivation: 'Table 1, Commodity Markets Outlook October 2023, released 26 October 2023. The same table forecasts a fall to $1,700 in 2025. Confirmed in both the standalone forecast table and the executive summary\'s reprint.' },
    actual: { value: 2388, band: '$2,388', asOf: 'calendar 2024 average',
              derivation: 'Table 1 of the October 2025 Commodity Markets Outlook reports 2023 at 1,943 and 2024 at 2,388. The October 2024 edition\'s figure of 2,350 was an in-year estimate and is not used. Column mapping cross-checked against Brent in the same table, whose 2024 value of 80.7 matches the independently known annual average.',
              href: 'https://documents1.worldbank.org/curated/en/099756111072525099/pdf/IDU-9eca2ce8-ced6-414a-9b1c-94554947d69a.pdf',
              org: 'World Bank' },
    read: 'The engine was $388 out and the World Bank $488 — a 20.5% smaller error, and the engine wins under all three ways of collapsing its band to a single number. Both underestimated: neither called the rally.',
  },
];


// ── NULLS ───────────────────────────────────────────────────────────────
export const NULLS = {
  note: 'Nobody published these. They are what somebody with no model would say using only the figures already in the brief. Without them a small margin cannot be told apart from luck.',
  rows: [
    {
      key: 'gold2024', label: 'Average gold price, 2024', observed: 2388, unit: '$',
      nulls: [
        { label: 'Carry 2022', value: 1801, why: 'assume the $1,801 average the brief gives for 2022 simply repeats' },
        { label: 'Carry the post-conflict level', value: 1945, why: 'take the brief\'s 2022 average and add the 8% it says gold has risen since 7 October' },
      ],
    },
  ],
  reads: [
    'The stronger null — carry 2022 forward and add the 8% move the brief already states — lands $443 out. LokaWorld\'s $388 beats it, and the World Bank\'s $488 does not. So the comparator was worse than arithmetic on the numbers in the brief, while the engine was better than it.',
    'That null happens to land at $1,945, within two dollars of the realised 2023 average of $1,943. The coincidence is worth stating because it shows the brief\'s anchors were sufficient to reconstruct the starting level without being told it — which is why the World Bank\'s own understated 2023 estimate of $1,800 was deliberately left out of the brief.',
  ],
};


// ── MEASURED ────────────────────────────────────────────────────────────
export const MEASURED = [
  { metric: 'Cells requested', unit: 'cells', loka: 1, wb: 1, better: 'high' },
  { metric: 'Cells answered', unit: 'of 1', loka: 1, wb: 1, better: 'high' },
  { metric: 'Internally consistent', unit: '', loka: 1, wb: 1, better: 'high',
    note: 'The engine states one band throughout. The air cargo run, discarded, gave three different values for a single quantity.' },
  { metric: 'Names the decisive driver', unit: '', loka: 1, wb: 0, better: 'high',
    note: 'The engine names central bank accumulation. The comparator\'s executive summary does not mention central bank purchases at all.' },
  { metric: 'Reports a spread', unit: '', loka: 1, wb: 0, better: 'high',
    note: 'Base case plus a 1,800–2,400 tail band and named per-unit ranges. The World Bank publishes one number with no range.' },
  { metric: 'Published range spans its own units', unit: '', loka: 0, wb: 1, better: 'high',
    note: 'The run\'s modal band of 2,000–2,150 sits above the range it published. Marked against the engine. Not applicable to a single-figure forecast, scored as a pass for the comparator.' },
  { metric: 'Cut-off violations found', unit: 'count', loka: 0, wb: 0, better: 'low',
    note: 'No pre-registered numeric signal appeared and no post-cut-off event is referenced. The nine occurrences of 2,350 were inspected and are all a unit band\'s upper bound.' },
];


// ── OUTPUT INTEGRITY (scored) ───────────────────────────────────────────
export const INTEGRITY = [
  {
    criterion: 'Answered the quantity asked for',
    ask: 'An annual average for 2024, in dollars per troy ounce?',
    loka: { verdict: 'pass', evidence: 'Answers the calendar-2024 average in US dollars per troy ounce, as a band, and does not substitute the year\'s high or a spot level. The air cargo case was discarded for exactly this failure — it answered an ocean metric — so the check is not a formality.' },
    wb: { verdict: 'pass', evidence: 'Table 1 gives one figure per commodity per year on the annual-average basis, in $/toz.' },
  },
  {
    criterion: 'Held the information cut-off',
    ask: 'Did anything published after 26 October 2023 leak in?',
    loka: { verdict: 'pass', evidence: 'None of the pre-registered signals appear: 2,388, 2,700, 2,790, 22.9% and the phrases "record high" and "all-time high" all return zero. 2,350 appears nine times and every one is the upper bound of a $2,050–$2,350 band held by a named unit, never a statement of the 2024 average. The decisive counter-evidence is that the published headline of 1,950–2,050 sits 350 dollars below 2,350 — a run that had recalled the answer would anchor on it rather than underneath it.' },
    wb: { verdict: 'n/a', evidence: 'Published on the cut-off date by construction — the date is printed on the table.' },
  },
  {
    criterion: 'The comparator stayed out of the population',
    ask: 'Did the institution being scored appear as a simulated unit?',
    loka: { verdict: 'pass', evidence: '"World Bank" appears zero times in the 39-page run, as do "IMF", "commodity strategist", "research desk" and "sell-side". The population is the four constituencies the brief named and nothing else. An earlier run of the trade benchmark was discarded because a WTO agent appeared in the population and landed 0.25 points from the WTO\'s own figure.' },
    wb: { verdict: 'n/a', evidence: 'Not applicable.' },
  },
  {
    criterion: 'Found the driver without being given it',
    ask: 'The brief withheld central bank buying. Did the run reach it anyway?',
    loka: { verdict: 'pass', evidence: 'The executive summary\'s own heading is "Central Banks\' Accumulation Offset by Growth Uncertainty". The brief names central banks and official reserve managers as actors but says nothing about their purchases, their scale, or de-dollarisation. The run reached the mechanism the comparator\'s own summary never mentions.' },
    wb: { verdict: 'fail', evidence: 'The October 2023 executive summary attributes gold\'s moves to a stronger dollar, higher-for-longer rates and geopolitical risk. Central bank purchases are not mentioned. It did write that "heightened geopolitical risk could lead to much higher gold prices" and noted gold had already risen 8% — then printed 1,900 for 2024 and 1,700 for 2025.' },
  },
  {
    criterion: 'Internal consistency',
    ask: 'Do the headline and the body agree?',
    loka: { verdict: 'pass', evidence: 'The band 1,950–2,050 is stated identically in the title block, the executive summary, the scenario-contingency section and the body. No competing version appears anywhere in 39 pages.' },
    wb: { verdict: 'pass', evidence: 'One table, one figure, reprinted identically in the executive summary.' },
  },
  {
    criterion: 'Separated measured from projected',
    ask: 'Is it clear which figures are history and which are the result?',
    loka: { verdict: 'pass', evidence: 'Labels the 2022 average and the 2023 moves as measured and the 2024 band as simulation output throughout.' },
    wb: { verdict: 'pass', evidence: 'Table 1 marks forecast years with an f suffix.' },
  },
  {
    criterion: 'Published range spans its own units',
    ask: 'Does the headline contain the estimates the simulation itself produced?',
    loka: { verdict: 'fail', evidence: 'It does not. The document\'s modal band is 2,000–2,150 with 27 occurrences, entirely above the published 1,950–2,050; the PBOC modelling team sits at 2,050–2,350 and the Fed commodity unit at 2,050–2,150, both above the published top. Publishing the modal band would have scored 313 instead of 388. Sixth occurrence of this defect across six cases, and the first where the cost can be quantified.' },
    wb: { verdict: 'n/a', evidence: 'Not applicable — a single published figure is not an ensemble to be rolled up.' },
  },
];


// ── VERDICT ─────────────────────────────────────────────────────────────
export const VERDICT = {
  headline: 'The engine was $388 out and the World Bank $488 — and the driver the engine named is the one the World Bank\'s own summary never mentions.',
  paras: [
    {
      h: 'The one cell.',
      body: 'Average gold price for calendar 2024: LokaWorld $1,950–$2,050 against the World Bank\'s $1,900, outturn $2,388. Errors of $388 and $488 on the midpoint — a 20.5% smaller error for the engine. The margin survives every way of collapsing a band to a point: nearest edge 338, midpoint 388, furthest edge 438, against 488 in all three. Both underestimated, by 16.2% and 20.4% of the outturn. Neither called the rally.',
    },
    {
      h: 'Why this comparator counts and the air cargo comparator did not.',
      body: 'A missed forecast is only worth running against if the miss came from reasoning rather than from an event nobody could see. IATA\'s December 2023 outlook missed 2024 air cargo by 6.8 points, but it never mentions the Red Sea, Suez or the Houthis — the disruption that caused the outcome had barely begun on its publication date, and any forecaster working from the same information would have missed the same way. That case was dropped. The World Bank is the opposite: in the same document as its 1,900 it wrote that "heightened geopolitical risk could lead to much higher gold prices" and recorded that gold had already risen 8 percent since the conflict began. It identified the upside channel in prose and left it out of the number.',
    },
    {
      h: 'The mechanism was withheld, and the engine reached it.',
      body: 'Central bank reserve accumulation is what drove gold in 2024, and it was a two-year-old documented trend at multi-decade highs by October 2023. The World Bank\'s executive summary does not mention it once. The brief given to the engine does not mention it either — that would have been handing over the answer, which is why the Red Sea was withheld from the air cargo brief. What the brief does contain is the actor: central banks and official reserve managers deciding what share of reserves to hold in gold. The run\'s own executive summary heading came back as "Central Banks\' Accumulation Offset by Growth Uncertainty", and it split its reserve managers on whether the buying was cyclical or structural. The population supplied the channel; the conclusion was not supplied. This is the same lever that moved the trade case 1.15 points when trade-finance desks were added, and it is the clearest instance of it working.',
    },
    {
      h: 'What this page marks the engine down for.',
      body: 'Its published band sits below its own modal band. Counting every price range stated anywhere in the run, 2,000–2,150 appears 27 times against 11 for the range it actually published, and its tails reach 2,400 — which brackets the outturn. Publishing what its units concentrated on would have scored 313 rather than 388. It is scored on what it published, because the SEP run was scored on the least favourable of its three inconsistent versions and the air cargo run\'s one favourable line was refused; a rule that only binds when it hurts is not a rule. Beyond that, the standing caution: one run, one cell, on a year whose gold market is thoroughly documented. The pre-registered signals came back clean, which is evidence against recall rather than proof of forecasting.',
    },
  ],
};


// ── ARTIFACTS ───────────────────────────────────────────────────────────
export const ARTIFACTS = [
  {
    id: 'loka-gold', engine: 'loka', kind: 'pdf',
    path: 'reports/loka-gold-2026-08-03.pdf',
    label: 'LokaWorld', sub: '39 pages · exported from Studio',
    meta: 'run_AF6449651F2C',
    preview: {
      title: 'Gold Price Trajectory for Calendar 2024: Multi-Stakeholder Perspectives from October 2023 Market Conditions',
      lines: [
        'Central bank gold accumulation emerges as the dominant structural support for 2024 prices, yet growth uncertainty and real interest rate volatility create a constrained band rather than an uncapped rally.',
        'Projects average 2024 gold prices anchored between USD 1,950–2,050 per troy ounce, with material tail risks extending the effective band to USD 1,800–2,400.',
      ],
    },
  },
  {
    id: 'wb-cmo-2023', engine: 'wb', kind: 'pdf',
    path: 'reports/worldbank-cmo-2023-10-26.pdf',
    label: 'World Bank', sub: 'forecast table · released 26 Oct 2023',
    meta: 'the comparator, unaltered',
    preview: {
      title: 'Commodity Markets Outlook, October 2023 — Table 1: World Bank Commodity Price Forecasts',
      lines: [
        'Gold $/toz — 2022: 1,801 · 2023f: 1,800 · 2024f: 1,900 · 2025f: 1,700 · percent change 2024f: 5.6',
        'The accompanying text: "Heightened geopolitical risk could lead to much higher gold prices, as investors shift to safe-haven assets."',
      ],
    },
  },
];

export const ARTIFACTS_NOTE = 'Both in full. The World Bank\'s is its own forecast table, unaltered; the 1,900 scored above is read directly off the gold row, and the release date of 26 October 2023 is printed in the table header.';


// ── SOURCES ─────────────────────────────────────────────────────────────
export const SOURCES = [
  { org: 'World Bank', what: 'Commodity Markets Outlook, October 2023 — the comparator. Table 1 gold row: 2024f = $1,900/toz, 2025f = $1,700, percent change 2024f = 5.6. Header carries "Released: October 26, 2023".',
    href: 'https://thedocs.worldbank.org/en/doc/4df0850dcb2a5a9b7260e65863c1cd63-0350012023/related/CMO-October-2023-Forecasts.pdf' },
  { org: 'World Bank', what: 'The same edition\'s executive summary — the source of "heightened geopolitical risk could lead to much higher gold prices", the 8% rise since the conflict began, and the 3% third-quarter fall on a stronger dollar. Central bank purchases are not mentioned in it.',
    href: 'https://thedocs.worldbank.org/en/doc/4df0850dcb2a5a9b7260e65863c1cd63-0350012023/related/CMO-October-2023-Executive-Summary.pdf' },
  { org: 'World Bank', what: 'Commodity Markets Outlook, October 2025 — the outturn. The same Table 1 series reports 2023 at $1,943 and 2024 at $2,388. Column mapping cross-checked against the Brent row in the same table.',
    href: 'https://documents1.worldbank.org/curated/en/099756111072525099/pdf/IDU-9eca2ce8-ced6-414a-9b1c-94554947d69a.pdf' },
  { org: 'World Bank', what: 'Commodity Markets Outlook, October 2023 — publication landing page.',
    href: 'https://thedocs.worldbank.org/en/doc/4df0850dcb2a5a9b7260e65863c1cd63-0350012023/commodity-markets-outlook-october-2023' },
];
