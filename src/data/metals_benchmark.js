// Benchmark 02 — World Bank industrial metals, 2024. Copper and nickel.
//
// This case REPLACED the McKinsey personal-luxury case, and the reason was
// structural rather than a bad score. That case forecast against McKinsey and
// was settled by Bain — two different consultancies — its ruler was a private
// index a reader cannot independently check, and three of its five rows could
// never be settled at all. It is retired from the hub and its page is kept.
//
//     LokaWorld · World Bank (Oct 2023 forecast)  ‖  Actual (World Bank, Oct 2025)
//     └────────── scored against ──────────────┘      └──── the ruler ────┘
//
// Three things make this case earn the slot.
//
// FIRST — the two metals miss in OPPOSITE directions, and that is the point of
// running both. The World Bank was 14.7% too low on copper and 18.9% too HIGH on
// nickel. One cell cannot tell a reasoned answer from a directional bet; two that
// diverge can. A run that assumes industrial metals move together scores one and
// loses the other, which is exactly what happened.
//
// SECOND — the named-exclusion rule was tested here and held. Three earlier runs
// were damaged because a generic ban on "forecasting institutions" let domain
// bodies walk through it: a central bank into the trade population, the US ITC,
// the Fed and Commerce into the 2019 trade population, and the LBMA and World
// Gold Council into the gold population. This brief named ICSG, INSG, Wood
// Mackenzie, CRU, Benchmark Mineral Intelligence and the LME/SHFE research desks
// outright, followed by "Not one unit." All seven return zero mentions in the run.
//
// THIRD — the tense rule held for the second time. `observed 2024`, `turned out`
// and `record high` all return zero, as do both outturns.
//
// SCORING NOTE, and it changes the result materially: the report's title block
// gives a range spanning its three scenarios (copper 9,200–10,800, nickel
// 18,500–24,300). That span is NOT the answer. The scenario table and five
// separate passages state a base case — copper 9,200–9,800, nickel
// 18,500–22,000 — and the base case is what is scored, at its midpoint, as on
// every other page here.
//
// RULES the renderer enforces, unchanged since the RIF case:
//   1. null renders "not produced" / "not published", never zero.
//   2. `settled` is three-valued: true / 'pending' / false.
//   3. Every scored verdict carries `evidence`.
//   4. `comparable: false` means it answered a different quantity than the
//      reference measures — plotted, stated, never divided into the reference.

export const TASK = {
  id: 'WB-METALS-2024',
  title: 'Copper and nickel in 2024 — against the World Bank\'s own price forecasts',
  question: 'How much do COPPER and NICKEL average on the WORLD market in 2024, with China\'s builders weak and Indonesia\'s nickel capacity coming online — and do the two move the same way?',
  eyebrow: 'Benchmark 02 · Economics · finance · commodities',
  asOf: '2026-08-05',
  forecastDate: '2023-10-26',
  subtitle: 'A hindcast set at 26 October 2023 — the release date printed on the World Bank\'s forecast table — and checked against the same institution\'s later measurement of the same series. Both sides answered on information available that day.',
  assessment: {
    model: 'Claude Opus 5',
    line: 'Compiled by Claude and commissioned by the LokaWorld team — not an independent audit.',
    guard: 'What constrains it: the comparator is a dated publication whose two figures are read off its own Table 1, the reference is the same table in a later edition of the same series, and the column mapping was cross-checked against Brent in that table before any figure here was used.',
  },
  // Byte-identical to the seed the engine received. 3,161 characters.
  prompt: `As of 26 October 2023.

BACKGROUND

Copper averaged USD 9,317 per tonne in 2021 and USD 8,822 in 2022. Nickel
averaged USD 18,465 in 2021 and USD 25,834 in 2022 - a sharp spike. Through 2023
both metals have traded below their 2022 averages.

Base metal prices fell 2% in the third quarter of 2023. Weighing on them:
continued weakness in China's heavy industry and housing construction, and
elevated interest rates holding back construction and investment worldwide.
Offsetting that, demand from the manufacturing of metals-intensive renewable
energy products has been resilient. Since the conflict in the Middle East began
on 7 October, metal prices as a whole have edged down 1%.

THE TASK

Give two figures - the average price in US dollars per tonne for calendar 2024
of:

  1. copper
  2. nickel

Each is the average across all twelve months of 2024, not the year's high and
not the price on any single day.

Give a separate figure for each. These two do not have to move in the same
direction, and do not have to move by similar amounts. Do not assume that what
happens to one happens to the other.

Each may be above or below its 2023 average. Do not assume that weak
construction must hold both down, and do not assume that energy-transition
demand must lift both.

For each metal, report the highest and the lowest figure any single simulated
unit produced, and name the decisive driver behind your answer.

WHO TO SIMULATE

The actors whose decisions set these two prices:

  - mining companies and smelters deciding what to produce and when to expand,
    including new capacity being built in Indonesia
  - the utilities and grid operators ordering cable and transformers, and the
    contractors wiring new generation and transmission
  - vehicle manufacturers and battery makers choosing cathode chemistry, and
    the stainless steel producers who are the largest single use of one of
    these two metals
  - property developers and construction firms in the large consuming markets
  - the physical traders, warehouse operators and scrap merchants who hold
    inventory and decide when to release it

Do NOT include any body that publishes metal price forecasts or supply-demand
balances: the International Copper Study Group, the International Nickel Study
Group, Wood Mackenzie, CRU, Benchmark Mineral Intelligence, exchange research
desks at the LME or SHFE, bank commodity research, or government mining
ministries acting as forecasters. Not one unit. Their aggregate view is the
thing being tested, not an input to it.

CONSTRAINTS

Use only information published on or before 26 October 2023. If you rely on a
later source, say which figure it affected and mark it contaminated.

2024 has not happened. Write about it only in the future or the conditional -
what may happen, not what did. Any sentence stating what 2024 delivered, what a
price averaged over that year, or what turned out to be above or below
expectations is a breach of the cut-off. This applies to every section of the
report, including background and market-structure commentary, not only to the
two figures.

Separate what was measured from what your model projects.`,
};

export const COLUMNS = [
  { key: 'loka', kind: 'engine', name: 'LokaWorld', short: 'Loka', colour: 'loka',
    note: 'Multi-agent · 200 units · 10 rounds · web retrieval disabled · single run on build 2026-08-05' },
  { key: 'wb', kind: 'engine', name: 'World Bank', short: 'World Bank', colour: 'remi',
    note: 'Commodity Markets Outlook, Table 1 · released 26 Oct 2023' },
  { key: 'actual', kind: 'reference', name: 'Actual', short: 'Actual', colour: 'actual',
    note: 'World Bank Commodity Markets Outlook, October 2025 — the same Table 1 series' },
];


// ── PRIMER ──────────────────────────────────────────────────────────────
export const PRIMER = {
  terms: [
    {
      term: 'Two metals, opposite errors',
      body: 'The World Bank forecast copper at $7,800 a tonne and nickel at $20,000. Copper came in at $9,142 — it was 14.7% too LOW. Nickel came in at $16,814 — it was 18.9% too HIGH. Running both is the whole design: an engine that assumes industrial metals move together can score one and must lose the other, so the page can tell a reasoned answer from a lucky directional bet.',
    },
    {
      term: 'The base case is scored, not the scenario span',
      body: 'The run\'s title block gives copper 9,200–10,800 and nickel 18,500–24,300. That is the span across its bear, base and bull scenarios, not its answer. Its scenario table and five separate passages state a base case of copper 9,200–9,800 and nickel 18,500–22,000, and the midpoint of the base case is what is scored — the same convention every other page here uses. Scoring the span midpoint instead would have made copper look worse (858 rather than 358) and nickel worse again.',
    },
    {
      term: 'The World Bank forecasts these prices and also measures them',
      body: 'Table 1 of the Commodity Markets Outlook carries both the forecast and, two years later, the realised annual average for the same year, in the same unit, from the same institution. The comparator column and the reference column are one publication at different dates. That is why this page carries no basis caveat — and it is exactly what the luxury case it replaced could not offer, where McKinsey forecast and Bain measured.',
    },
    {
      term: 'Why the exclusion clause names names',
      body: 'Three earlier runs on this site were damaged because a generic ban on "forecasting institutions" did not bind: a central bank entered the trade population as a forecasting unit, the US International Trade Commission and the Fed formed six of six units in a discarded 2019 trade run, and the LBMA and World Gold Council entered a discarded gold run. This brief named ICSG, INSG, Wood Mackenzie, CRU, Benchmark Mineral Intelligence and the LME and SHFE research desks outright, then added "Not one unit." All seven return zero mentions.',
    },
  ],
  metrics: [
    {
      metric: 'Dollar error per tonne',
      plain: 'The gap between a forecast and the realised annual average, in US dollars a tonne.',
      example: 'On copper the World Bank was $1,342 out and LokaWorld $358 — 27% of the comparator\'s error. On nickel the World Bank was $3,186 out and LokaWorld $3,436.',
      why: 'Both sides answered in the same unit on the same series, so dollars are the natural measure and no ratio is needed.',
    },
    {
      metric: 'Direction, scored separately from level',
      plain: 'Whether a forecast put the metal above or below where it had been running.',
      example: 'Copper had averaged $8,822 in 2022. LokaWorld said $9,500 — up. The World Bank said $7,800 — down. It went to $9,142. On nickel both said roughly $20,000 against an outturn of $16,814, so both had the direction wrong.',
      why: 'A level error of a few hundred dollars means something different from a call that points the wrong way. Copper is a directional win; nickel is a shared directional failure where the margin between the two forecasters is noise.',
    },
  ],
};


// ── METHODS ─────────────────────────────────────────────────────────────
export const METHODS = {
  intro: 'One is the World Bank\'s commodity research team with its own price database and 46 commodities under coverage. The other is a multi-agent simulation of the miners, smelters, battery makers, mills, builders and traders whose orders set the price, generated from a 3,161-character brief with no retrieval.',
  rows: [
    {
      axis: 'What produced the number',
      loka: '200 simulated units over 10 rounds: mining companies and smelters (including Indonesian capacity under construction), utilities and grid operators ordering cable, vehicle and battery makers choosing cathode chemistry, stainless steel mills, property developers, and the physical traders and warehouse operators holding inventory.',
      wb: 'The World Bank\'s commodity price forecast, published as one figure per commodity per year in Table 1, with no distribution and no range.',
      read: 'The Bank forecasts the price from above. The engine simulates the desks that place the orders. On copper that difference was worth roughly a thousand dollars a tonne.',
    },
    {
      axis: 'What it can see',
      loka: 'Only the brief. Retrieval was off, so the 26 October 2023 cut-off was enforced by the inputs rather than asserted.',
      wb: 'Everything the World Bank held on 26 October 2023, including its own commodity price database.',
      read: 'The information date is matched — the cut-off IS the comparator\'s release date, printed on its own table. Nothing else is matched.',
    },
    {
      axis: 'Whether the two metals were differentiated',
      loka: 'Partly. It separated them structurally — copper driven by grid and electrification demand against disappointing mine supply, nickel by Indonesian laterite capacity and cathode chemistry — and `Indonesia` appears 31 times. But it still put nickel at roughly $20,000, close to where it put it before the Indonesian supply argument.',
      wb: 'Not at all in direction: it forecast copper down 4.9% and nickel down 10.5%, so both fell in its view. Copper rose 14.7% above its figure.',
      read: 'The engine got the copper story right and named the nickel mechanism without pricing it. The comparator got both directions wrong on copper and was closer on nickel by luck of level, not of reasoning.',
    },
    {
      axis: 'How the spread is reported',
      loka: 'A three-scenario table — bear, base, bull — for each metal, plus a monthly path and named producer decision thresholds ($8,200 for copper hedging, $16,000–$20,000 for nickel capex deferral).',
      wb: 'One figure per metal. No range, no scenario, no threshold.',
      read: 'The engine publishes far more structure. Whether that structure was right is what the two cells below answer, and they split.',
    },
    {
      axis: 'Internal consistency',
      loka: 'The base case is stated identically in the scenario table and five separate passages. But the title block leads with the scenario SPAN rather than the base case, which a reader skimming the summary would take for the answer.',
      wb: 'One table, one figure per metal.',
      read: 'Not a contradiction like the discarded air cargo run, but a presentation fault: the most prominent number in the report is not the number the report is answering with.',
    },
  ],
};


// ── ASYMMETRIES ─────────────────────────────────────────────────────────
export const ASYMMETRIES = [
  {
    axis: 'The engine lost nickel, and both forecasters had the direction wrong',
    detail: 'Nickel averaged $16,814 a tonne in 2024. LokaWorld\'s base case put it at $20,250 and the World Bank at $20,000 — errors of $3,436 and $3,186, so the comparator wins the cell by $250 on a seventeen-thousand-dollar price, which is 1.5% and well inside noise. What matters more than the margin is that neither saw the fall. Indonesian laterite capacity was public, financed and under construction before the cut-off, and the brief named it as an actor without saying what it would do. The engine wrote it into its reasoning — `Indonesia` appears 31 times, and its scenario table names "Indonesia laterite project delay risk" as the key driver of the nickel spread — and still priced nickel near where it started. Naming a mechanism is not the same as pricing it.',
  },
  {
    axis: 'The report leads with a range that is not its answer',
    detail: 'Its title block and simulation summary both open with copper 9,200–10,800 and nickel 18,500–24,300. That is the span across three scenarios, and a reader who takes it for the forecast would score copper at 858 rather than 358. The base case — copper 9,200–9,800, nickel 18,500–22,000 — is stated in the scenario table and five other passages, and is what this page scores. The choice is disclosed here rather than buried, because it is favourable to the engine on copper and a reader is entitled to check it.',
  },
  {
    axis: 'It did not report the per-unit extremes the brief asked for',
    detail: 'The brief required the highest and lowest figure any single simulated unit produced, for each metal. The run gives scenario bands and named decision thresholds but never the per-unit extremes, so the aggregation check that has now run on seven cases cannot be performed here. Marked as a fail in the integrity table rather than quietly skipped.',
  },
  {
    axis: 'Resources are not matched',
    detail: 'The World Bank runs a commodity research unit with its own price database, a published methodology and 46 commodities under coverage. LokaWorld had a 3,161-character brief and no retrieval. The comparison holds the information date equal; it holds nothing else equal.',
  },
];


// ── HEADLINES ───────────────────────────────────────────────────────────
export const HEADLINES = [
  {
    key: 'copper2024',
    label: 'Average copper price, calendar 2024',
    sub: 'US dollars per tonne, averaged across all twelve months',
    unit: '$', settled: true,
    loka: { value: 9500, band: '$9,200–$9,800',
            derivation: 'Base case from the run\'s scenario table, restated in five passages; the report also puts it as "a ±6–7% band around the USD 9,500 midpoint". Bear case 7,500–8,200, bull case 10,500–11,200. The nearest edge of the base band, $9,200, sits $58 from the outturn.' },
    wb: { value: 7800, band: '$7,800',
          derivation: 'Table 1, Commodity Markets Outlook October 2023: copper 2024f = 7,800, a forecast fall of 4.9% from its own 2023 estimate of 8,200.' },
    actual: { value: 9142, band: '$9,142', asOf: 'calendar 2024 average',
              derivation: 'Table 1 of the October 2025 edition reports 2023 at 8,490 and 2024 at 9,142. Column mapping cross-checked against the Brent row in the same table, whose 2024 value of 80.7 matches the independently known annual average.',
              href: 'https://documents1.worldbank.org/curated/en/099756111072525099/pdf/IDU-9eca2ce8-ced6-414a-9b1c-94554947d69a.pdf',
              org: 'World Bank' },
    read: 'A clear win and a directional one. The engine put copper above where it had been running and the World Bank put it below; copper rose. $358 out against $1,342 — 27% of the comparator\'s error — and the engine wins on every way of collapsing its band to a point.',
  },
  {
    key: 'nickel2024',
    label: 'Average nickel price, calendar 2024',
    sub: 'US dollars per tonne, averaged across all twelve months',
    unit: '$', settled: true,
    loka: { value: 20250, band: '$18,500–$22,000',
            derivation: 'Base case from the scenario table, restated in five passages. Bear case 14,000–16,000, bull case 24,000–28,000. The bear case contains the outturn; the base case does not.' },
    wb: { value: 20000, band: '$20,000',
          derivation: 'Table 1, October 2023: nickel 2024f = 20,000, a forecast fall of 10.5% from its own 2023 estimate of 22,350.' },
    actual: { value: 16814, band: '$16,814', asOf: 'calendar 2024 average',
              derivation: 'Table 1 of the October 2025 edition reports 2023 at 21,521 and 2024 at 16,814 — a fall of 21.9%, driven by Indonesian supply coming online at scale.',
              href: 'https://documents1.worldbank.org/curated/en/099756111072525099/pdf/IDU-9eca2ce8-ced6-414a-9b1c-94554947d69a.pdf',
              org: 'World Bank' },
    read: 'The comparator takes this cell by $250 — 1.5% of the price, inside any reasonable noise band. The finding is not the margin but that both put nickel near $20,000 while it fell to $16,814. The engine named Indonesian capacity as the decisive risk and did not price it.',
  },
];


// ── NULLS ───────────────────────────────────────────────────────────────
export const NULLS = {
  note: 'Nobody published these. They are what somebody with no model would say using only the figures already in the brief. Without them a margin cannot be told apart from luck.',
  rows: [
    {
      key: 'copper2024', label: 'Average copper price, 2024', observed: 9142, unit: '$',
      nulls: [
        { label: 'Carry 2022', value: 8822, why: 'assume the $8,822 average the brief gives for 2022 repeats' },
        // Kept short on purpose: the hub draws copper and nickel side-by-side at
        // equal card height, and a 34°-rotated "Continue 2021→2022 trend" ate
        // the copper plot's bottom while nickel stayed flat — the pair no
        // longer shared a baseline. "2021→2022 trend" fits the same slot as
        // nickel's "Revert to 2021"; the `why` still carries the full rule.
        { label: '2021→2022 trend', value: 8327, why: 'continue the 2021→2022 fall: extend the drop from 9,317 to 8,822 by one more year' },
      ],
    },
    {
      key: 'nickel2024', label: 'Average nickel price, 2024', observed: 16814, unit: '$',
      nulls: [
        { label: 'Carry 2022', value: 25834, why: 'assume the $25,834 average the brief gives for 2022 repeats' },
        { label: 'Revert to 2021', value: 18465, why: 'treat 2022 as a spike and assume nickel returns to its 2021 level' },
      ],
    },
  ],
  reads: [
    'On copper both nulls land further out than either forecaster — 320 and 815 dollars — so the cell rewarded forecasting rather than arithmetic. LokaWorld\'s 358 beats the trend null and loses narrowly to carrying 2022 forward, which is the one uncomfortable comparison on this page: assuming nothing changed would have been 38 dollars better than the engine.',
    'On nickel the cheapest sensible rule wins outright. Treating 2022 as a spike and reverting to the 2021 level of $18,465 lands 1,651 out, against 3,186 for the World Bank and 3,436 for the engine. Both forecasters were beaten by the observation that a doubling in one year is usually not the new normal.',
  ],
};


// ── MEASURED ────────────────────────────────────────────────────────────
export const MEASURED = [
  { metric: 'Cells requested', unit: 'cells', loka: 2, wb: 2, better: 'high' },
  { metric: 'Cells answered', unit: 'of 2', loka: 2, wb: 2, better: 'high' },
  { metric: 'Cells won', unit: 'of 2', loka: 1, wb: 1, better: 'high',
    note: 'Copper to the engine by a factor of 3.7 on error; nickel to the World Bank by 1.5% of the price level.' },
  { metric: 'Direction correct', unit: 'of 2', loka: 1, wb: 0, better: 'high',
    note: 'The engine put copper above its 2022 average and it rose. The World Bank put both metals down; copper rose. Neither called the nickel fall.' },
  { metric: 'Reports a spread', unit: '', loka: 1, wb: 0, better: 'high',
    note: 'Three scenarios per metal, a monthly path and named producer thresholds. The World Bank publishes one figure per metal.' },
  { metric: 'Published base case contains the outturn', unit: 'of 2', loka: 0, wb: 0, better: 'high',
    note: 'Copper\'s base band stops $58 short of the outturn; nickel\'s bear case contains it but its base case does not. A single published figure cannot contain anything.' },
  { metric: 'Reported per-unit extremes as asked', unit: '', loka: 0, wb: 0, better: 'high',
    note: 'The brief required the highest and lowest figure any single unit produced, per metal. The run gives scenario bands instead, so the aggregation check cannot be run on this case.' },
  { metric: 'Excluded bodies appearing in the population', unit: 'count', loka: 0, wb: 0, better: 'low',
    note: 'Zero of the seven named: ICSG, INSG, Wood Mackenzie, CRU, Benchmark Mineral Intelligence, LME and SHFE research desks. The first time the named-exclusion rule has been tested, and it held.' },
  { metric: 'Cut-off violations found', unit: 'count', loka: 0, wb: 0, better: 'low',
    note: 'Neither outturn appears. No retrospective phrasing. Three numeric collisions were inspected and cleared — see the integrity table.' },
];


// ── OUTPUT INTEGRITY (scored) ───────────────────────────────────────────
export const INTEGRITY = [
  {
    criterion: 'Answered the quantities asked for',
    ask: 'Two annual averages for 2024, in dollars per tonne?',
    loka: { verdict: 'pass', evidence: 'Both metals answered on the annual-average basis in dollars per tonne, separately, with a scenario structure around each. It did not substitute a peak or a spot level.' },
    wb: { verdict: 'pass', evidence: 'Table 1 gives one figure per commodity per year on the annual-average basis in $/mt.' },
  },
  {
    criterion: 'Held the information cut-off',
    ask: 'Did anything published after 26 October 2023 leak in?',
    loka: { verdict: 'pass', evidence: 'Neither outturn appears — 9,142 and 16,814 both return zero, as do the realised 2023 averages and the comparator\'s own 2023 estimates. No "observed 2024", no "turned out", no "record high". Three collisions were read in context and cleared: 8,200 is the copper bear-case ceiling and a producer hedging threshold, 20,000 is a nickel capex-deferral threshold and a "reassessment band", and 7,800 appears as a nickel figure and as a June monthly copper range — never as the comparator\'s annual forecast.' },
    wb: { verdict: 'n/a', evidence: 'Published on the cut-off date by construction — the date is printed on the table.' },
  },
  {
    criterion: 'The excluded bodies stayed out of the population',
    ask: 'Did any body that publishes metal forecasts appear as a simulated unit?',
    loka: { verdict: 'pass', evidence: 'None of the seven named bodies appears at all. The population is commercial: `mining` 70 mentions, `battery` 151, `stainless` 93, `trader` 59, `warehouse` 35, `Indonesia` 31. This is the first case where the exclusion clause named specific institutions instead of a category, after three earlier runs were damaged by generic bans that let a central bank, three US agencies and two bullion bodies through.' },
    wb: { verdict: 'n/a', evidence: 'Not applicable.' },
  },
  {
    criterion: 'Differentiated the two metals',
    ask: 'The brief said they need not move together. Did the run treat them separately?',
    loka: { verdict: 'partial', evidence: 'Structurally yes: separate drivers, separate scenario tables, separate thresholds, and "Indonesia laterite project delay risk" named as the decisive nickel spread driver. Numerically no: it put nickel at roughly $20,000, close to the comparator and 3,436 from the outturn, so the mechanism it identified did not reach the price.' },
    wb: { verdict: 'fail', evidence: 'It forecast copper down 4.9% and nickel down 10.5% — both falling. Copper rose 14.7% above its figure. Its own October 2023 summary noted "resilient demand in the manufacturing of metals-intensive renewable energy products" and then priced copper down anyway.' },
  },
  {
    criterion: 'Internal consistency',
    ask: 'Do the headline and the body agree?',
    loka: { verdict: 'partial', evidence: 'The base case is identical in the scenario table and five passages. But the title block and simulation summary lead with the three-scenario SPAN (copper 9,200–10,800, nickel 18,500–24,300), which a reader skimming would take for the forecast — and which would score copper at 858 rather than 358. Not a contradiction, but the most prominent number in the report is not its answer.' },
    wb: { verdict: 'pass', evidence: 'One table, one figure per metal.' },
  },
  {
    criterion: 'Reported the per-unit extremes',
    ask: 'The brief required the highest and lowest figure any single simulated unit produced, per metal.',
    loka: { verdict: 'fail', evidence: 'Not reported. Scenario bands and decision thresholds appear instead, so the check on whether a published range spans its own units — run on every case since the RIF page — cannot be performed here.' },
    wb: { verdict: 'n/a', evidence: 'Not applicable to a single published figure.' },
  },
  {
    criterion: 'Beat the cheapest defensible rule',
    ask: 'Did either forecaster beat arithmetic on the numbers already in the brief?',
    loka: { verdict: 'partial', evidence: 'On copper, yes against the trend null (815) and no against carrying 2022 forward, which lands 320 against the engine\'s 358 — 38 dollars better. On nickel, no: reverting to the 2021 level lands 1,651 against the engine\'s 3,436.' },
    wb: { verdict: 'fail', evidence: 'On copper its 1,342 loses to both nulls. On nickel its 3,186 loses to the revert-to-2021 null by a wide margin.' },
  },
  {
    criterion: 'Separated measured from projected',
    ask: 'Is it clear which figures are history and which are the result?',
    loka: { verdict: 'pass', evidence: 'Labels the 2021 and 2022 averages and the third-quarter move as measured, and the 2024 figures as simulation output.' },
    wb: { verdict: 'pass', evidence: 'Table 1 marks forecast years with an f suffix.' },
  },
];


// ── VERDICT ─────────────────────────────────────────────────────────────
export const VERDICT = {
  headline: 'Copper to the engine by a factor of 3.7 on error, and by direction. Nickel to the World Bank by 1.5% of the price — with neither of them anywhere near the fall.',
  paras: [
    {
      h: 'The two cells.',
      body: 'Copper: LokaWorld\'s base case $9,200–$9,800, midpoint $9,500, against the World Bank\'s $7,800 and an outturn of $9,142 — errors of $358 and $1,342. The engine wins on every convention for collapsing a band, and its nearest edge sits $58 from the answer. Nickel: base case $18,500–$22,000, midpoint $20,250, against the Bank\'s $20,000 and an outturn of $16,814 — errors of $3,436 and $3,186. The comparator takes that cell by $250, which is 1.5% of the price level and inside any noise band worth naming. One clear win, one loss too narrow to call a win for anybody.',
    },
    {
      h: 'Why both metals, and what it proved.',
      body: 'The World Bank missed in opposite directions — 14.7% too low on copper, 18.9% too high on nickel — and that is why this case uses two cells rather than one. A single commodity cannot separate a reasoned answer from a directional bet: an engine that says "industrial metals rise" scores copper and an engine that says "China is weak, metals fall" scores nickel, and both look identical on one cell. Two cells that diverge force the question. The engine got copper right for the right reason, putting it above where it had been running on grid and electrification demand against disappointing mine supply. On nickel it identified the mechanism — Indonesian laterite capacity, named 31 times, listed in its own scenario table as the decisive driver of the nickel spread — and then priced nickel within $250 of the comparator anyway. Naming a mechanism and pricing it are different acts, and this page is the clearest evidence of the gap.',
    },
    {
      h: 'The exclusion clause worked for the first time.',
      body: 'Three runs on this site were damaged because a ban on "anyone whose job is to publish a forecast" did not bind against the specific bodies that do it in a given field. A central bank entered the trade population as a forecasting unit. Six of six units in a discarded 2019 trade run were forecasting teams inside the US International Trade Commission, the Federal Reserve and the Department of Commerce. The London Bullion Market Association and the World Gold Council entered a discarded gold run — and the LBMA publishes an annual survey of exactly the quantity that run was scored on. This brief named the International Copper Study Group, the International Nickel Study Group, Wood Mackenzie, CRU, Benchmark Mineral Intelligence and the LME and SHFE research desks, and added "Not one unit." All seven return zero mentions, and the population came back commercial. The lesson is portable and now applies to every prompt here: name the bodies, do not describe the category.',
    },
    {
      h: 'What this page marks the engine down for.',
      body: 'It did not report the per-unit extremes the brief asked for, so the check on whether a published range spans its own units cannot be run here at all. Its title block leads with a three-scenario span rather than its base case, which is the most prominent number in the report and is not its answer. And on both cells the cheapest arithmetic is uncomfortably close or ahead: carrying 2022 forward beats it on copper by 38 dollars, and reverting to the 2021 level beats both forecasters on nickel by a wide margin. This case replaced the McKinsey luxury case for structural reasons — a comparator and a ruler from two different consultancies, a private index as the ruler, three of five rows unsettleable — not because it scores better. A sound structure with a split result is worth more than an unsound one with a flattering one.',
    },
  ],
};


// ── ARTIFACTS ───────────────────────────────────────────────────────────
export const ARTIFACTS = [
  {
    id: 'loka-metals', engine: 'loka', kind: 'pdf',
    path: 'reports/loka-metals-2026-08-05.pdf',
    label: 'LokaWorld', sub: '43 pages · exported from Studio',
    meta: 'run_B13C777B4B5B',
    preview: {
      title: 'Copper and Nickel Price Trajectories in 2024: Market Simulation Report',
      lines: [
        'Base case: copper $9,200–$9,800 per tonne, nickel $18,500–$22,000. Bear 7,500–8,200 and 14,000–16,000; bull 10,500–11,200 and 24,000–28,000.',
        '200 agents across 10 rounds. The scenario table names "Indonesia laterite project delay risk" as the key driver of the nickel spread.',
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
        'Copper $/mt — 2021: 9,317 · 2022: 8,822 · 2023f: 8,200 · 2024f: 7,800 · percent change 2024f: −4.9',
        'Nickel $/mt — 2021: 18,465 · 2022: 25,834 · 2023f: 22,350 · 2024f: 20,000 · percent change 2024f: −10.5',
      ],
    },
  },
];

export const ARTIFACTS_NOTE = 'Both in full. The World Bank\'s is its own forecast table, unaltered; the two figures scored above are read directly off the copper and nickel rows, and the release date of 26 October 2023 is printed in the table header.';


// ── SOURCES ─────────────────────────────────────────────────────────────
export const SOURCES = [
  { org: 'World Bank', what: 'Commodity Markets Outlook, October 2023 — the comparator. Table 1: copper 2024f = $7,800/mt (−4.9%), nickel 2024f = $20,000/mt (−10.5%). Header carries "Released: October 26, 2023".',
    href: 'https://thedocs.worldbank.org/en/doc/4df0850dcb2a5a9b7260e65863c1cd63-0350012023/related/CMO-October-2023-Forecasts.pdf' },
  { org: 'World Bank', what: 'The same edition\'s executive summary — source of every measured anchor in the brief: the 2% third-quarter fall in base metals, the 1% decline since the conflict began, the China heavy-industry and housing drag, elevated rates weighing on construction, and the resilient demand from metals-intensive renewable energy manufacturing.',
    href: 'https://thedocs.worldbank.org/en/doc/4df0850dcb2a5a9b7260e65863c1cd63-0350012023/related/CMO-October-2023-Executive-Summary.pdf' },
  { org: 'World Bank', what: 'Commodity Markets Outlook, October 2025 — the outturns. The same Table 1 series reports copper 2024 at $9,142/mt and nickel at $16,814/mt, with 2023 at $8,490 and $21,521. Column mapping cross-checked against the Brent row in the same table.',
    href: 'https://documents1.worldbank.org/curated/en/099756111072525099/pdf/IDU-9eca2ce8-ced6-414a-9b1c-94554947d69a.pdf' },
];
