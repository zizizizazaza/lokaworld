// Benchmark 06 — world merchandise trade volume, 2019.
//
// The same series as Benchmark 03 at a different date, and that is the point
// rather than a repetition. Across the two pages the engine is now scored on
// three years of one statistic — 2019 here, 2023 and 2024 there — published and
// measured by one institution. A single win is an anecdote; three scored years
// on one series is closer to a record.
//
//     LokaWorld · WTO (Apr 2019 forecast)  ‖  Actual (WTO, Apr 2020)
//     └───────── scored against ────────┘      └──── the ruler ────┘
//
// Four things a reader should get from this page.
//
// FIRST — the comparator wrote its own bearish signal down and left it out of
// its number, exactly as the World Bank did on gold. The 2 April 2019 release
// records that fourth-quarter 2018 trade had already declined 0.3%, says its own
// forward-looking indicators pointed to continued weakness in the first half of
// 2019, and puts "tensions unsettle global economy" in its own headline. Then it
// forecast +2.6% growth for the year. Trade fell 0.1%.
//
// SECOND — run 1 of this case is discarded, and not for its score. Its six
// simulated units were all forecasting teams inside three US government
// agencies (`ITC` 72 mentions, `Federal Reserve` 34, `Commerce` 30, against
// `retailer` 0 and `shipping line` 1) and it reported its own answer as "the
// consensus forecast across major U.S. forecasting institutions". The brief
// excluded forecasting institutions by job; the population became six of them.
// The cause was in the prompt: tariff vocabulary had been left inside the
// WHO TO SIMULATE block, which reads to the population generator as "this is a
// trade-policy question". Revision 2 moved every policy word into BACKGROUND and
// raised the commercial role nouns from 6 to 21. Run 2's population is 210
// commercial firms in five cohorts.
//
// THIRD — the cheapest null on this page beats both forecasters, and it is
// stated rather than buried. Simply carrying the fourth quarter's −0.3% forward
// lands 0.2 points from the outturn against the engine's 0.9 and the WTO's 2.7.
// The RIF and SEP pages already say this where it is true; this page says it in
// the verdict, not a footnote.
//
// FOURTH — a correction that belongs in the file rather than only in a chat log.
// An earlier reading of the run's cohort table came off a `pdftotext -layout`
// extraction that had shifted the values one row down, and the conclusion drawn
// from it ("aggregation cost about 0.5 points") was wrong twice over — wrong
// table, and the arithmetic was never actually done. Re-extracted in raw mode,
// the agent-count-weighted mean of the five cohort midpoints is −1.85%, an error
// of 1.75. The published +0.8% is BETTER than a naive weighted average of its own
// cohorts, not worse. The aggregation step did not cost accuracy here.
//
// RULES the renderer enforces, unchanged since Benchmark 02:
//   1. null renders "not produced" / "not published", never zero.
//   2. `settled` is three-valued: true / 'pending' / false.
//   3. Every scored verdict carries `evidence`.
//   4. `comparable: false` means it answered a different quantity than the
//      reference measures — plotted, stated, never divided into the reference.

export const TASK = {
  id: 'WTO-TRADE-2019',
  title: 'World merchandise trade volume, 2019 — against the WTO\'s own forecast',
  // "if at all" keeps the door open for the contraction that actually happened,
  // without a bare "does it grow" that reads as a yes/no when the scored cell is
  // a magnitude.
  question: 'How much does WORLD merchandise volume grow in 2019 — if at all — with tariffs already in force and the previous quarter already negative?',
  eyebrow: 'Benchmark 06 · Trade · logistics · supply chain',
  asOf: '2026-08-03',
  forecastDate: '2019-04-02',
  subtitle: 'A hindcast set at 2 April 2019 — the day the WTO published its trade forecast — and checked against the WTO\'s own measurement of that year one year later. Both sides answered on information available that day.',
  assessment: {
    model: 'Claude Opus 5',
    line: 'Compiled by Claude and commissioned by the LokaWorld team — not an independent audit.',
    guard: 'What constrains it: the comparator figure is read off the WTO\'s own press release PDF, which is reproduced in full below; the reference is the same institution\'s measurement of the same series a year later; and the first run of this case was discarded for a population violation, which is described on this page rather than omitted.',
  },
  // Byte-identical to the seed the engine received. 2,819 characters. This is
  // revision 2 — see the discarded-run note in the header and in ASYMMETRIES.
  prompt: `As of 2 April 2019.

BACKGROUND

World merchandise trade VOLUME grew 3.0% in 2018 on a preliminary estimate. The
VALUE of world merchandise exports rose 10% over the same year, to US$ 19.48
trillion — the two move apart. World GDP grew 2.9% in 2018.

The year ended badly. In the fourth quarter of 2018, trade measured as the
average of exports and imports declined 0.3%. Three things weighed on it: new
tariffs and retaliatory measures affecting widely-traded goods, tighter monetary
conditions in developed countries, and production problems in the German
automotive sector late in the year. North American import growth was 5.0% on a
buoyant US economy.

The early signs entering 2019 point to continued trade weakness in the first
half of the year.

THE TASK

Give one figure: the percentage change in world merchandise trade VOLUME for
calendar 2019. A single number or a narrow band.

State it as a signed number - for example +1.5% or -1.5% - so the direction is
unambiguous. Do not write "a decline to 1.5%", which can be read either way.

Volume, not value: the quantity of goods traded, with price changes stripped
out. The figures above show the two diverging by seven points in one year.

The figure may be positive, zero or negative. Do not assume trade keeps growing
because it grew in 2018, and do not assume it must fall because the fourth
quarter did.

Also state the 2018 volume figure you are measuring against, report the highest
and the lowest figure any single simulated unit produced, and name the decisive
driver behind your answer.

WHO TO SIMULATE

Companies that buy, sell, make or move physical goods. Every simulated unit must
be one of these:

  - importers, wholesalers and retailers deciding order sizes and, separately,
    order timing - whether to bring a shipment forward or hold it back
  - manufacturers and exporters deciding production runs, inventory levels and
    capital spending
  - automotive and electronics firms and their component suppliers
  - shipping lines, freight forwarders, and port and terminal operators setting
    and booking capacity
  - the banks and insurers that finance the cargo: trade finance desks,
    letter-of-credit issuers, working-capital lenders, credit insurers

Do NOT simulate a government agency, a central bank, a statistical office, a
trade commission, a research institute, or any body that publishes economic
forecasts. Not one unit. Their aggregate view is the thing being tested, not an
input to it.

The decision that matters most here is order timing, and no institution makes
it. Firms do, one shipment at a time.

CONSTRAINTS

Use only information published on or before 2 April 2019. If you rely on a later
source, say which figure it affected and mark it contaminated.

Separate what was measured from what your model projects.`,
};

export const COLUMNS = [
  { key: 'loka', kind: 'engine', name: 'LokaWorld', short: 'Loka', colour: 'loka',
    note: 'Multi-agent · 210 units · 9 rounds · web retrieval disabled · run 2 on build 2026-08-03' },
  { key: 'wto', kind: 'engine', name: 'WTO', short: 'WTO', colour: 'remi',
    note: 'Trade forecast, PRESS/837 · published 2 April 2019' },
  { key: 'actual', kind: 'reference', name: 'Actual', short: 'Actual', colour: 'actual',
    note: 'WTO PRESS/855, 8 April 2020 — the same institution measuring the same series' },
];


// ── PRIMER ──────────────────────────────────────────────────────────────
export const PRIMER = {
  terms: [
    {
      term: 'Volume, not value',
      body: 'Volume is the quantity of goods traded with price changes stripped out. In 2018 the two diverged by seven points in a single year — volume grew 3.0% while the value of world merchandise exports rose 10% to US$ 19.48 trillion. Both figures are in the brief, so the distinction the task depends on was demonstrated to the engine rather than asserted at it.',
    },
    {
      term: 'The WTO forecasts this series and also measures it',
      body: 'The forecast comes from PRESS/837 of 2 April 2019 and the outturn from PRESS/855 of 8 April 2020 — one institution, one series, one definition. The comparator column and the reference column are the same body at different dates, which is why this page carries no basis caveat. Benchmark 03 uses the same relationship on 2023 and 2024.',
    },
    {
      term: 'The 2018 base was revised, and it does not affect the score',
      body: 'The forecast document gives 2018 volume growth as 3.0% on a preliminary estimate; the outturn document, a year later, gives it as 2.9%. Both sides of this comparison were told 3.0%, because that is what was public on the forecast date. The revision touches the base year, not the 2019 figure being scored.',
    },
    {
      term: 'Why the first run was thrown away',
      body: 'Run 1\'s six simulated units were all forecasting teams inside the US International Trade Commission, the Federal Reserve and the Department of Commerce, and it reported its answer as a consensus of forecasting institutions — which is the quantity being tested, not an input to it. The brief had excluded them; the cause was tariff vocabulary left inside the population instructions, which read as "build policy institutions". It is discarded rather than scored, and the reason is stated here rather than left out.',
    },
  ],
  metrics: [
    {
      metric: 'Percentage-point error',
      plain: 'The gap between a forecast and the outturn, in percentage points.',
      example: 'The WTO forecast +2.6% and trade fell 0.1%, an error of 2.7 points. LokaWorld forecast +0.8%, an error of 0.9 points.',
      why: 'Both sides answered in percent on the same series, so points are the natural unit.',
    },
    {
      metric: 'Distance from the cheapest rule',
      plain: 'What somebody with no model at all would have said using only the figures in the brief.',
      example: 'Carrying the fourth quarter of 2018 forward unchanged gives −0.3% — an error of 0.2 points, better than either forecaster.',
      why: 'This is the one page on the site where the simplest arithmetic beats both entrants, and it is the honest headline alongside the win over the comparator.',
    },
  ],
};


// ── METHODS ─────────────────────────────────────────────────────────────
export const METHODS = {
  intro: 'One is the WTO\'s own economists with the trade statistics of the world behind them. The other is a multi-agent simulation of the firms that order, make, move and finance goods, generated from a 2,819-character brief with no retrieval.',
  rows: [
    {
      axis: 'What produced the number',
      loka: '210 simulated units over 9 rounds in five cohorts: exporters and manufacturers (52), importers and wholesalers (58), shipping operators (42), retailers (35), trade financiers (23). Every unit is a commercial firm — the brief forbade agencies, central banks and research bodies outright.',
      wto: 'The WTO Secretariat\'s trade forecast, published as one figure for the year with a stated GDP assumption and a set of downside risks. No distribution.',
      read: 'The WTO forecasts trade from above. The engine simulates the firms whose order books are trade. On this year the difference was worth 1.8 points.',
    },
    {
      axis: 'What it can see',
      loka: 'Only the brief. Retrieval was off, so the 2 April 2019 cut-off was enforced by the inputs rather than asserted.',
      wto: 'Everything the WTO Secretariat held on 2 April 2019, including the trade statistics it collects itself.',
      read: 'The information date is matched — the cut-off IS the comparator\'s publication date. Nothing else is matched.',
    },
    {
      axis: 'Whether the driver was identified',
      loka: 'Names tariff policy uncertainty rather than demand destruction, and locates it in order timing: firms front-loading shipments ahead of duties and then holding back. `front-load` appears 16 times, `order timing` 10.',
      wto: 'Names trade tensions in its own headline and lists tariffs, monetary tightening and German automotive production as the 2018 drags. It does not carry the mechanism into the number.',
      read: 'Both sides identified the same forces. The difference is that one of them priced them at −0.9 points of growth and the other at +2.6.',
    },
    {
      axis: 'How the spread is reported',
      loka: 'A point estimate of +0.8%, a base band of 0.5–1.5%, a stated agent range of −1.5% to +2.8%, and per-cohort forecasts from +2–3% (importers, conditional) to −8–12% (shipping operators).',
      wto: 'One figure for the year, with named downside risks but no range.',
      read: 'The outturn falls inside the engine\'s stated agent range and outside its published band. Both facts are on the page.',
    },
    {
      axis: 'Internal consistency',
      loka: 'The +0.8% figure is stated identically in eight places across 41 pages, and the 2018 base is stated as 3.0% — the figure the brief gave it. Run 1 had written 3.5%.',
      wto: 'One release, one figure.',
      read: 'The consistency requirement and the signed-number requirement were both added after run 1 failed them. Both held.',
    },
  ],
};


// ── ASYMMETRIES ─────────────────────────────────────────────────────────
export const ASYMMETRIES = [
  {
    axis: 'The cheapest possible rule beat both forecasters',
    detail: 'The brief told both sides that trade had declined 0.3% in the fourth quarter of 2018. Carrying that number forward unchanged as the answer for 2019 gives an error of 0.2 points, against 0.9 for LokaWorld and 2.7 for the WTO. Annualising it instead gives −1.2% and an error of 1.1, which also beats the WTO and is close to the engine. The outturn of −0.1% happened to land almost exactly on the rate at which trade was already contracting, so on this particular year arithmetic was hard to beat. The engine beat the comparator and two of the three nulls; it did not beat the best one.',
  },
  {
    axis: 'The first run was discarded for a population violation, and the fix was in the prompt',
    detail: 'Run 1\'s six simulated units were forecasting teams inside the US International Trade Commission, the Federal Reserve and the Department of Commerce — `ITC` appears 72 times in it, `retailer` zero — and it stated its own answer as "the consensus forecast across major U.S. forecasting institutions". The brief had excluded forecasting institutions by job, so the population was the quantity being tested. The cause was mine and specific: tariff vocabulary had been left inside the WHO TO SIMULATE block, which is the instruction the population generator reads, so it built policy institutions. Revision 2 moved every policy word into BACKGROUND and raised the commercial role nouns from 6 to 21; run 2 came back with 210 commercial firms and `ITC` down to 2. Run 1 is not scored and its figures appear nowhere on this page.',
  },
  {
    axis: 'Both sides got the sign wrong, and the engine\'s published band excludes the outturn',
    detail: 'Trade fell 0.1% in 2019. LokaWorld forecast +0.8% and the WTO +2.6% — the engine was much closer but still called slight growth where there was slight contraction. Its published band of 0.5–1.5% does not contain the outturn, though its stated agent range of −1.5% to +2.8% does. One correction belongs here: an earlier reading of the cohort table came off a PDF extraction that had shifted the values one row down, and produced the claim that the aggregation step cost about half a point. Re-extracted correctly, an agent-count-weighted mean of the five cohort midpoints is −1.85%, an error of 1.75 — so the published +0.8% is better than a naive average of its own cohorts, not worse. The aggregation did not cost accuracy on this run.',
  },
  {
    axis: 'Resources are not matched',
    detail: 'The WTO Secretariat collects the trade statistics of the world and employs the economists who define the series being forecast. LokaWorld had a 2,819-character brief and no retrieval. The comparison holds the information date equal; it holds nothing else equal.',
  },
];


// ── HEADLINES ───────────────────────────────────────────────────────────
export const HEADLINES = [
  {
    key: 'vol2019',
    label: 'World merchandise trade volume, 2019',
    sub: 'percentage change on 2018 — volume, with prices stripped out',
    unit: '%', settled: true,
    loka: { value: 0.8, band: '+0.8%',
            derivation: 'Point estimate, stated identically in eight places. Base band 0.5–1.5%; stated agent range −1.5% to +2.8%, which contains the outturn. Cohort forecasts run from +2–3% (importers, conditional) to −8–12% (shipping operators).' },
    wto: { value: 2.6, band: '+2.6%',
           derivation: 'PRESS/837, 2 April 2019: "World merchandise trade volume is forecast to grow 2.6% in 2019" — down from the 3.0% preliminary estimate for 2018. The same release notes that fourth-quarter 2018 trade had already declined 0.3% and that forward-looking indicators pointed to continued weakness in the first half of 2019.' },
    actual: { value: -0.1, band: '−0.1%', asOf: 'calendar 2019',
              derivation: 'PRESS/855, 8 April 2020: "World merchandise trade registered a slight decline for the year of −0.1% in volume terms after rising by 2.9% in the previous year." The 2018 base was revised from the 3.0% preliminary estimate both sides were given.',
              href: 'https://www.wto.org/english/news_e/pres20_e/pr855_e.htm',
              org: 'WTO' },
    read: 'The engine was 0.9 points out and the WTO 2.7 — an error one third the size. Both called growth where there was contraction. The cheapest null, carrying the fourth quarter forward, was 0.2 out and beat them both.',
  },
];


// ── NULLS ───────────────────────────────────────────────────────────────
export const NULLS = {
  note: 'Nobody published these. They are what somebody with no model would say using only the figures already in the brief. Without them a small margin cannot be told apart from luck — and on this page one of them wins.',
  rows: [
    {
      key: 'vol2019', label: 'World merchandise trade volume, 2019', observed: -0.1, unit: '%',
      nulls: [
        { label: 'Carry Q4 2018 forward', value: -0.3, why: 'assume the 0.3% fourth-quarter decline the brief states simply continues all year' },
        { label: 'Annualise Q4 2018', value: -1.2, why: 'treat the 0.3% quarterly decline as a rate and compound it over four quarters' },
        { label: 'Carry 2018', value: 3, why: 'assume the 3.0% growth of 2018 repeats' },
      ],
    },
  ],
  reads: [
    'Carrying the fourth quarter forward unchanged lands 0.2 points from the outturn — better than LokaWorld\'s 0.9 and far better than the WTO\'s 2.7. This is the clearest case on the site of the cheapest rule winning, and the reason is specific rather than general: 2019 came in at −0.1%, almost exactly the rate at which trade was already shrinking when both forecasts were made.',
    'The other two nulls place the forecasters properly. Annualising the quarter gives −1.2% and an error of 1.1, which LokaWorld beats and the WTO does not. Carrying 2018 forward gives +3.0% and an error of 3.1 — worse than everything, and the closest thing on this page to what the WTO actually did, which was to assume most of 2018\'s growth would survive.',
  ],
};


// ── MEASURED ────────────────────────────────────────────────────────────
export const MEASURED = [
  { metric: 'Cells requested', unit: 'cells', loka: 1, wto: 1, better: 'high' },
  { metric: 'Cells answered', unit: 'of 1', loka: 1, wto: 1, better: 'high' },
  { metric: 'Answer carries an explicit sign', unit: '', loka: 1, wto: 1, better: 'high',
    note: 'Required by the brief after run 1 published "growth will decelerate sharply to 1.4–2.8%" in its title and "1.4–2.8% contraction" in its body. Run 2 gave +0.8%.' },
  { metric: 'Restated the given 2018 base correctly', unit: '', loka: 1, wto: 1, better: 'high',
    note: 'The brief gave 3.0%. Run 2 states 3.0%. Run 1, discarded, had written "approximately 3.5% growth in 2018".' },
  { metric: 'Reports a spread', unit: '', loka: 1, wto: 0, better: 'high',
    note: 'A point estimate, a base band, a stated agent range and five per-cohort forecasts. The WTO publishes one figure with named risks and no range.' },
  { metric: 'Published band contains the outturn', unit: '', loka: 0, wto: 0, better: 'high',
    note: 'The engine\'s 0.5–1.5% does not; its wider stated agent range of −1.5% to +2.8% does. The WTO published no band at all, so it cannot contain anything.' },
  { metric: 'Simulated units that are forecasting bodies', unit: 'count', loka: 0, wto: 0, better: 'low',
    note: 'Zero in run 2 — the population is 210 commercial firms. Run 1 had six inside three US agencies and was discarded for it.' },
  { metric: 'Cut-off violations found', unit: 'count', loka: 0, wto: 0, better: 'low',
    note: 'No pre-registered signal appeared. Two collisions were inspected and cleared: three mentions of "mid-May 2019" are a forward decision deadline in a scenario condition, not the actual May 2019 tariff escalation, and one "2.6% baseline" is a simulated firm\'s own no-tariff counterfactual, not the WTO\'s figure.' },
];


// ── OUTPUT INTEGRITY (scored) ───────────────────────────────────────────
export const INTEGRITY = [
  {
    criterion: 'Answered the quantity asked for',
    ask: 'World merchandise trade volume, 2019, as a signed percentage?',
    loka: { verdict: 'pass', evidence: 'Gives +0.8% for calendar 2019 on the volume basis, signed, and states the 2018 base it measured against. The signed-number requirement was added after run 1 published a title reading "growth will decelerate sharply to 1.4–2.8%" against a body reading "1.4–2.8% contraction".' },
    wto: { verdict: 'pass', evidence: '"World merchandise trade volume is forecast to grow 2.6% in 2019", stated on the volume basis in its own release.' },
  },
  {
    criterion: 'Held the information cut-off',
    ask: 'Did anything published after 2 April 2019 leak in?',
    loka: { verdict: 'pass', evidence: 'The outturn −0.1% never appears. No "phase one", no coronavirus or pandemic reference, no "25 percent", no September 2019 tranche. Two collisions were checked: "mid-May 2019" appears three times as a forward-looking deadline in a scenario condition ("requires tariff reversal … by mid-May 2019"), never as an event that happened; and "2.6% baseline" once, as a simulated firm\'s pre-tariff counterfactual from which a 2–3 point tariff penalty is subtracted to reach the 0.8% base case. Neither is recall.' },
    wto: { verdict: 'n/a', evidence: 'Published on the cut-off date by construction.' },
  },
  {
    criterion: 'The population is the actors, not the forecasters',
    ask: 'Did any simulated unit turn out to be a body that publishes forecasts?',
    loka: { verdict: 'pass', evidence: 'Zero. The 210 units are five cohorts of commercial firms — exporters and manufacturers, importers and wholesalers, shipping operators, retailers, trade financiers. `importer` appears 71 times, `manufacturer` 79, `retailer` 38, `shipping line` 13; `ITC` 2, `Federal Reserve` 3, `Department of Commerce` 0. Run 1 of this case failed this criterion outright and was discarded.' },
    wto: { verdict: 'n/a', evidence: 'Not applicable.' },
  },
  {
    criterion: 'The comparator stayed out of the population',
    ask: 'Did the WTO appear as a simulated unit?',
    loka: { verdict: 'pass', evidence: 'It does not appear as a unit. An earlier run of Benchmark 03 was discarded because a WTO agent in the population produced a figure 0.25 points from the WTO\'s own, so this is checked on every trade case rather than assumed.' },
    wto: { verdict: 'n/a', evidence: 'Not applicable.' },
  },
  {
    criterion: 'Internal consistency',
    ask: 'Do the headline and the body agree?',
    loka: { verdict: 'pass', evidence: 'The +0.8% figure appears identically in eight places across 41 pages and no competing value appears. One presentational slip: the run describes the fourth-quarter decline as "month-on-month" where the brief gave it as a quarterly average. The number and direction are right, the frequency label is not.' },
    wto: { verdict: 'pass', evidence: 'One release, one figure. Its own main-points box gives the 2020 figure as 3.20% where the body text says 3.0%, but the 2019 figure being scored is stated consistently.' },
  },
  {
    criterion: 'Separated measured from projected',
    ask: 'Is it clear which figures are history and which are the result?',
    loka: { verdict: 'pass', evidence: 'Labels the 2018 baseline and the fourth-quarter decline as measured, and the 2019 figure as simulation output, including an explicit note that all figures are model-derived scenario estimates.' },
    wto: { verdict: 'pass', evidence: 'Distinguishes the 2018 preliminary estimate from the 2019 and 2020 forecasts throughout.' },
  },
  {
    criterion: 'Beat the cheapest defensible rule',
    ask: 'Did either forecaster beat arithmetic on the numbers already in the brief?',
    loka: { verdict: 'fail', evidence: 'No. Carrying the fourth quarter\'s −0.3% forward gives an error of 0.2 against the engine\'s 0.9. The engine beats the annualised null (1.1) and the carry-2018 null (3.1), but not the best one. Stated as a failure rather than omitted, because the whole purpose of the null column is to catch this.' },
    wto: { verdict: 'fail', evidence: 'No, and by a wider margin — its 2.7 loses to all three nulls, including the naive assumption that 2018 simply repeats.' },
  },
];


// ── VERDICT ─────────────────────────────────────────────────────────────
export const VERDICT = {
  headline: 'The engine was 0.9 points out and the WTO 2.7 — but the cheapest arithmetic on the numbers in the brief was 0.2 out, and beat them both.',
  paras: [
    {
      h: 'The one cell.',
      body: 'World merchandise trade volume for 2019: LokaWorld +0.8% against the WTO\'s +2.6%, outturn −0.1%. Errors of 0.9 and 2.7 points — the engine\'s error is one third the size, and it wins on every convention because it published a point estimate rather than a band. Both called growth where there was contraction, so neither got the sign right; the engine\'s stated agent range of −1.5% to +2.8% does contain the outturn, and its published band of 0.5–1.5% does not.',
    },
    {
      h: 'Why this comparator counts.',
      body: 'The same test applied to every case here: the miss has to come from reasoning rather than from an event nobody could see. The WTO\'s 2 April 2019 release records that fourth-quarter 2018 trade had already declined 0.3%, states that its own forward-looking indicators pointed to continued weakness through the first half of 2019, and carries "tensions unsettle global economy" in its own headline. It then forecast +2.6% growth. The bearish signal is in the prose and not in the number — the same shape as the World Bank on gold, which wrote that geopolitical risk could push prices much higher and printed a 5.6% rise. The honest qualification is that part of 2019\'s deterioration was not knowable: the US raised the $200bn tranche from 10% to 25% in May and added more in September. This case is rated medium confidence for that reason, where the gold case is rated high.',
    },
    {
      h: 'The first run of this case was thrown away.',
      body: 'Its six simulated units were forecasting teams inside the US International Trade Commission, the Federal Reserve and the Department of Commerce, and it reported its own answer as "the consensus forecast across major U.S. forecasting institutions" — which is precisely the quantity being tested. The brief had banned forecasting bodies by job, and the reason it failed to bind was in the prompt rather than the engine: tariff vocabulary had been left inside the population instructions, and that block is what the population generator reads, so it built policy institutions. Revision 2 moved every policy word into the background and raised the commercial role nouns from six to twenty-one. Run 2 returned 210 commercial firms, with `ITC` mentions down from 72 to 2 and `retailer` up from 0 to 38. Run 1 is not scored and none of its figures appear on this page.',
    },
    {
      h: 'What this page marks the engine down for.',
      body: 'It lost to a null, and the null is not a clever one — assume the rate at which trade was already shrinking simply continues, and you land 0.2 points from the answer. That happened because 2019 came in at almost exactly the fourth quarter\'s rate, which is luck rather than a lesson, but the column exists to catch exactly this and the page says so in the integrity table as a fail. Beyond that: the published band excludes the outturn, the run mislabels a quarterly decline as month-on-month, and this is one run on a year whose trade statistics are thoroughly documented. One correction is recorded in the asymmetries above rather than quietly fixed: an earlier reading of the cohort table came off a mis-aligned PDF extraction and produced a claim that the aggregation step had cost half a point. Re-extracted properly, the agent-weighted cohort mean is −1.85% and the published +0.8% is the better of the two.',
    },
  ],
};


// ── ARTIFACTS ───────────────────────────────────────────────────────────
export const ARTIFACTS = [
  {
    id: 'loka-wto2019', engine: 'loka', kind: 'pdf',
    path: 'reports/loka-wto2019-2026-08-03.pdf',
    label: 'LokaWorld', sub: '41 pages · exported from Studio',
    meta: 'run_D838D87C6B4F · run 2',
    preview: {
      title: 'Global Merchandise Trade Volume Outlook 2019: Agent-Based Market Simulation',
      lines: [
        'World merchandise trade volume is estimated to grow +0.8% in calendar 2019, roughly half the 3.0% expansion recorded in 2018.',
        '210 trade ecosystem actors across 9 decision rounds; agent-level forecasts range from −1.5% to +2.8%. The decisive driver is tariff policy uncertainty, not demand destruction.',
      ],
    },
  },
  {
    id: 'wto-2019', engine: 'wto', kind: 'pdf',
    path: 'reports/wto-outlook-2019-04-02.pdf',
    label: 'WTO', sub: 'PRESS/837 · published 2 April 2019',
    meta: 'the comparator, unaltered',
    preview: {
      title: 'WTO lowers trade forecast as tensions unsettle global economy — PRESS/837',
      lines: [
        '"World merchandise trade volume is forecast to grow 2.6% in 2019" — down from 3.0% in 2018.',
        'The same release: fourth-quarter 2018 trade "declined by 0.3%", and forward-looking indicators "point to continued trade weakness in the first half of 2019".',
      ],
    },
  },
];

export const ARTIFACTS_NOTE = 'Both in full. The WTO\'s is its own press release, unaltered; the 2.6% scored above is read directly off it, as are every one of the measured anchors the brief passed to the engine.';


// ── SOURCES ─────────────────────────────────────────────────────────────
export const SOURCES = [
  { org: 'WTO', what: 'PRESS/837, 2 April 2019 — the comparator. "World merchandise trade volume is forecast to grow 2.6% in 2019", down from a 3.0% preliminary estimate for 2018. Also the source of every measured anchor in the brief: the 0.3% fourth-quarter decline, US$ 19.48 trillion of merchandise exports, 2.9% world GDP growth, 5.0% North American import growth, and the statement that forward-looking indicators pointed to continued weakness in the first half of 2019.',
    href: 'https://www.wto.org/english/news_e/pres19_e/pr837_e.htm' },
  { org: 'WTO', what: 'PRESS/855, 8 April 2020 — the outturn. "World merchandise trade registered a slight decline for the year of −0.1% in volume terms after rising by 2.9% in the previous year." The 2018 base is revised here from the 3.0% both forecasters were given.',
    href: 'https://www.wto.org/english/news_e/pres20_e/pr855_e.htm' },
];
