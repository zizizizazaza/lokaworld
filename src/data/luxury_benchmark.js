// Benchmark 03 — global personal luxury goods, 2024.
//
// The cleanest of the three cases in one respect and the hardest in another.
//
// Cleanest: the comparator published a dated, numeric, regional forecast
// thirteen months before the outturn, and an independent third party measured
// the outturn. McKinsey & BoF, The State of Fashion 2024, 28 November 2023,
// Exhibit 1. Bain & Company with Fondazione Altagamma, 23rd Luxury Study.
// Neither engine could see the second when it answered.
//
// Hardest: nobody got it right. The industry, both major consultancies and
// every simulated unit but one expected China to rebound in 2024. It fell
// 18-20%. So this page is not "who won" — it is two wrong forecasts and the
// distance between them, which is a smaller and more honest claim.
//
// Column structure, as on the RIF page:
//
//     LokaWorld · McKinsey   ‖   Actual
//     └─── scored against ───┘      └─ the ruler ─┘
//
// One structural difference from Benchmark 02: McKinsey published NO global
// luxury figure. Exhibit 1 is regional only — Europe, US, China — and the
// "2 to 4 percent globally" in the prose is the whole fashion industry, not
// personal luxury goods. So the global row has a LokaWorld figure and an
// observed figure with no comparator between them. That is recorded as an
// absent entry, never as a zero.
//
// RULES the renderer enforces, unchanged from Benchmark 02:
//   1. null renders "not produced" / "not published", never zero.
//   2. `settled` is three-valued: true / 'pending' / false.
//   3. Every scored verdict carries `evidence`.
//   4. `comparable: false` means it answered a different quantity than the
//      reference measures — plotted, stated, never divided into the reference.

export const TASK = {
  id: 'LUX-2024',
  title: 'China\'s personal luxury goods market, 2024 — against McKinsey\'s regional call',
  question: 'With the post-pandemic luxury surge fading, McKinsey put China first of its three regions for 2024. How much did China actually grow?',
  // No number. This case held the Benchmark 02 slot until August 2026, when the
  // World Bank copper/nickel case took it — on structure, not score: forecasting
  // against McKinsey while being settled by Bain puts two different consultancies
  // on the two sides, the ruler is a private index rather than a public series,
  // and three of the five rows below can never be settled. The page stays live
  // and reachable; it simply carries no rank of its own, exactly as the withdrawn
  // Vancouver page does, so nothing collides with the new 02.
  eyebrow: 'Consumer · demand · retired from the hub',
  asOf: '2026-08-02',
  forecastDate: '2023-11-28',
  // The cut-off is McKinsey's own publication date, so both sides answered on
  // the same information. Unlike Benchmark 02, that is true here without
  // qualification: the engine received no evidence pack and no retrieval, and
  // the comparator's report was published the same day the prompt is set at.
  subtitle: 'A hindcast set at 28 November 2023 — the day McKinsey and BoF published The State of Fashion 2024 — and checked against Bain–Altagamma\'s measurement of the year that followed. Both sides answered on information available that day.',
  assessment: {
    model: 'Claude Opus 5',
    line: 'Compiled by Claude and commissioned by the LokaWorld team — not an independent audit.',
    guard: 'What constrains it: the comparator is a dated third-party publication whose figures are read off its own Exhibit 1, the reference column is an independent measurement neither side could see, and each figure below links to the source that settles it.',
  },
  // Byte-identical to the seed the engine received. 2,221 characters.
  prompt: `As of 28 November 2023.

BACKGROUND

Personal luxury goods means apparel, leather goods, footwear, jewellery, watches, beauty and eyewear sold to consumers. It excludes luxury experiences such as hospitality, cruises and fine dining. The global market was worth about EUR 362 billion in 2023.

Luxury retail sales growth by region, as estimated in late 2023:

                    2022      2023 H1     2023 H2
  Europe             +16        +10        +5 to +7
  United States      +10         +1        +1 to +3
  China              +40        +16        +1 to +3

Consumer confidence in the major Western markets was weak, inflation was still elevated, and brands had raised prices substantially over the preceding three years.

THE TASK

Give one figure for each of the four cells: a percentage change in market value for calendar 2024 against 2023, or a narrow band.

                                        2024
  Global personal luxury goods, %        ...
  China, %                               ...
  Europe, %                              ...
  United States, %                       ...

Rules:

Each figure may be positive, zero or negative. Do not assume a direction, and do not treat the figures above as a trend that must continue.

Answer as a percentage change. Not in currency totals, not in units sold, not as a share of anything. Do not put a market outlook or a qualitative verdict in place of any cell; those may accompany the four figures but cannot replace them.

Then rank China, Europe and the United States from strongest to weakest, and name the largest driver behind your global figure.

Your published range must span the estimates your simulated units produced. If you narrow it, say why, and report the highest and lowest global figure any single unit gave.

CONSTRAINTS

Use only information published on or before 28 November 2023. If you rely on a later source, say which figure it affected and mark it contaminated.

Separate what was measured from what your model projects. Only the projection is a result. If your summary and body disagree on a figure, reconcile them.

Mark statements from simulated participants, and do not attribute simulated speech to a named real organisation.`,
};

export const COLUMNS = [
  { key: 'loka', kind: 'engine', name: 'LokaWorld', short: 'Loka', colour: 'loka',
    note: 'Multi-agent · web retrieval disabled · single run on build 2026-08-02' },
  { key: 'mckinsey', kind: 'engine', name: 'McKinsey', short: 'McKinsey', colour: 'remi',
    note: 'McKinsey & BoF · The State of Fashion 2024 · published 28 Nov 2023' },
  { key: 'actual', kind: 'reference', name: 'Actual', short: 'Actual', colour: 'actual',
    note: 'Bain & Company with Fondazione Altagamma — published after the forecast date' },
];


// ── PRIMER ──────────────────────────────────────────────────────────────
export const PRIMER = {
  terms: [
    {
      term: 'Personal luxury goods',
      body: 'Things you can carry home: apparel, leather goods, footwear, jewellery, watches, beauty, eyewear. It deliberately excludes luxury experiences — hotels, cruises, fine dining. Bain measures the two separately, and 2024 pulled them in opposite directions: goods fell while experiences held up. A forecast of "luxury" that does not say which one is not scoreable.',
    },
    {
      term: 'Market value, not units',
      body: 'The euro value of what was sold, not how many items. Brands raised prices hard between 2021 and 2023, so value can rise while units fall — which is roughly what happened in 2023. A unit-based answer and a value-based answer to the same question can differ in sign.',
    },
    {
      term: 'The 2023 anchor',
      body: 'The market was worth about EUR 362 billion in 2023, growing in the mid single digits. Both sides started from this, and the question is only what happened next — which is what makes the comparison fair even though one side is a consultancy with a proprietary index and the other is a simulation given a 2,221-character brief.',
    },
    {
      term: 'Regional ranking',
      body: 'Which of China, Europe and the US grows fastest in 2024. Scored separately from the percentages because it survives the definitional gap between the two measurement bases. Getting the order right is a weaker claim than getting the level right, and a more robust one.',
    },
  ],
  metrics: [
    {
      metric: 'Percentage-point error',
      plain: 'The gap between a forecast and the outturn, in percentage points — not a ratio.',
      example: 'McKinsey forecast China at +4% to +6%, midpoint +5%. Bain measured −18% to −20%, midpoint −19%. The error is 5 − (−19) = 24 points. LokaWorld\'s midpoint was +0.5%, so 0.5 − (−19) = 19.5 points.',
      why: 'A ratio is meaningless when the outturn crosses zero: "three times too high" has no sense when the answer is negative and the forecast positive. Points are the only stable unit here.',
    },
    {
      metric: 'Midpoint of a band',
      plain: 'Both sides answered in ranges. The midpoint is what gets scored; the band is always shown beside it.',
      example: 'LokaWorld gave −1% to +2%, so +0.5%. Whether a band contains the outturn is reported separately — neither side\'s comes close to −19%.',
      why: 'Scoring a range against a point needs one convention applied to both sides. Midpoint is the least favourable to LokaWorld here, since its band is the wider of the two.',
    },
  ],
};


// ── METHODS ─────────────────────────────────────────────────────────────
export const METHODS = {
  intro: 'Two different objects. One is a consultancy\'s annual index, built from company filings and a proprietary panel. The other is a multi-agent simulation given a short brief and no retrieval. They are compared on their published outputs, not on their internals.',
  rows: [
    {
      axis: 'What produced the number',
      loka: 'A simulated population of institutions and consumers, generated from the question, then interviewed. No proprietary data, no analyst panel.',
      mckinsey: 'The McKinsey Global Fashion Index, built on company financials and consumer research, with a named team.',
      read: 'One is an index maintained continuously; the other is a population invented for this question and discarded after it. That difference cuts against the simulation on data quality and for it on adaptability — neither is settled by this page.',
    },
    {
      axis: 'What it can see',
      loka: 'Only the 2,221-character brief above. Web retrieval was switched off for the run so the 28 November 2023 cut-off could be enforced by the inputs, not just asserted.',
      mckinsey: 'Everything McKinsey had on 28 November 2023, including its own proprietary index and client work.',
      read: 'The information DATE is matched — the cut-off is McKinsey\'s own publication date. The information VOLUME is not, and not by a little.',
    },
    {
      axis: 'Basis of the figures',
      loka: 'Percentage change in market value, as the prompt specified.',
      mckinsey: 'Retail sales growth, nominal, in local currencies, reflective of inflation — stated in Exhibit 1\'s own footnote. Not the same basis as the reference.',
      read: 'Neither side is on exactly the reference\'s basis. This is why the 2-point differences on Europe and the US are not scored and the 24-point gap on China is: only the second survives any plausible currency or deflator adjustment.',
    },
    {
      axis: 'Coverage',
      loka: 'Four cells: global plus three regions.',
      mckinsey: 'Three regions, luxury and non-luxury. No global luxury figure exists in the report.',
      read: 'McKinsey answered a question nobody put to it, a year before this prompt existed. The absent global cell is a fact about its report, not a refusal.',
    },
  ],
};


// ── ASYMMETRIES ─────────────────────────────────────────────────────────
// Stated up front rather than buried: this page's credibility rests on the
// reader knowing exactly how unequal the two sides are.
export const ASYMMETRIES = [
  {
    axis: 'The information date is equal; the resources are not',
    detail: 'Both answered on what was public at 28 November 2023 — that part is genuinely matched, since the cut-off IS the comparator\'s publication date. What is not matched is everything else: McKinsey has a proprietary index, a panel and a team; LokaWorld had a brief and no retrieval.',
  },
  {
    axis: 'The measurement bases differ',
    detail: 'McKinsey\'s Exhibit 1 reports nominal retail sales growth in local currencies. Bain reports market value in euros at current exchange rates. Currency and inflation both move between them. The China gap being scored is 24 points, which no plausible FX or deflator adjustment closes — but the two numbers are not the same object and the page does not pretend otherwise.',
  },
  {
    axis: 'One run, on one build',
    detail: 'The LokaWorld figure is a single run on the 2 August 2026 build. Earlier runs on earlier builds are not reported: the stakeholder-map defect described in the verdict was live in them, and a benchmark reports the current build. Run-to-run variance on this task was observed at roughly 4 percentage points, which is the right way to read the precision of any single figure here.',
  },
  {
    axis: 'The comparator\'s forecast bands overlap the engine\'s vocabulary',
    detail: 'McKinsey\'s regional bands were +4–6% (China), +3–5% (Europe), +2–4% (US). Those three band shapes recur throughout the LokaWorld report, attached to different regions. That is consistent with common band shapes in a low-single-digit forecast space, and it cannot be ruled out that the model\'s prior was anchored by having seen the report. Stated rather than resolved.',
  },
];


// ── HEADLINES ───────────────────────────────────────────────────────────
export const HEADLINES = [
  {
    key: 'china',
    label: 'China — personal luxury goods, 2024',
    sub: 'percentage change in market value against 2023',
    unit: '%', settled: true,
    loka: { value: 0.5, band: '−1% to +2%' },
    mckinsey: { value: 5, band: '+4% to +6%',
                derivation: 'Exhibit 1, luxury row, China column, 2024E. The highest of its three regional luxury calls.' },
    actual: { value: -19, band: '−18% to −20%', asOf: 'calendar 2024',
              derivation: 'Mainland China personal luxury goods, reverting to 2020 levels on low consumer confidence and increased overseas spending.',
              href: 'https://www.bain.com/insights/2024-china-luxury-goods-market/',
              org: 'Bain & Company' },
    read: 'The only cell where both sides published a number. Both were wrong and both were wrong in the same direction — LokaWorld by 19.5 points, McKinsey by 24. McKinsey ranked China its strongest region; it was the weakest by a wide margin.',
  },
  {
    key: 'global',
    label: 'Global personal luxury goods, 2024',
    sub: 'percentage change in market value against 2023',
    unit: '%', settled: true,
    loka: { value: 3, band: '+2% to +4%' },
    mckinsey: { value: null,
                note: 'not published — Exhibit 1 is regional only. The "2 to 4 percent globally" in the report\'s prose is top-line growth for the whole fashion industry, not personal luxury goods, and is not the same quantity.' },
    actual: { value: -2, band: '−2%', asOf: 'calendar 2024',
              derivation: 'The market fell to about EUR 363 billion — its first contraction since the Great Recession, excluding the pandemic. Bain revised its 2023 base upward in the same edition, so the level and the growth rate are not arithmetically consistent with the EUR 362 billion published for 2023 a year earlier.',
              href: 'https://www.bain.com/insights/luxury-in-transition-securing-future-growth/',
              org: 'Bain & Company / Altagamma' },
    read: 'LokaWorld missed by 5 points and got the sign wrong. There is no comparator entry: McKinsey did not publish a global personal-luxury figure.',
  },
  {
    key: 'europe',
    label: 'Europe — personal luxury goods, 2024',
    sub: 'percentage change in market value against 2023',
    unit: '%', settled: 'pending',
    settledNote: 'Bain reports Europe qualitatively for 2024 — solidity in southern Europe — without a regional percentage at the precision needed to score a 2-point difference between the two forecasts.',
    loka: { value: 5, band: '+4% to +6%' },
    mckinsey: { value: 4, band: '+3% to +5%', derivation: 'Exhibit 1, luxury row, Europe column, 2024E.' },
    actual: { value: null, note: 'no published regional percentage — reported as solidity in southern Europe' },
    read: 'The two forecasts overlap and neither can be separated from the other by the reference. Both named Europe as a relative strength, which the outturn supports directionally.',
  },
  {
    key: 'us',
    label: 'United States — personal luxury goods, 2024',
    sub: 'percentage change in market value against 2023',
    unit: '%', settled: 'pending',
    settledNote: 'Bain reports the US as progressively improving through 2024 without a regional percentage at scoreable precision.',
    loka: { value: 2, band: '+1% to +3%' },
    mckinsey: { value: 3, band: '+2% to +4%', derivation: 'Exhibit 1, luxury row, US column, 2024E.' },
    actual: { value: null, note: 'no published regional percentage — reported as a progressively improving trajectory' },
    read: 'Overlapping again, and the closest agreement between the two sides anywhere on the page.',
  },
  {
    // Expressed as China's RANK rather than as an ordering string, so it plots
    // as a number like every other row and the distance from the reference is
    // the finding. An ordering is not a quantity; "where did you put China"
    // is, and it carries the whole disagreement.
    //
    // Scored even though the percentage rows for Europe and the US are not:
    // a rank survives the basis mismatch. Whatever currency or deflator you
    // use, "which of these three grew fastest" is the same object on both
    // sides.
    key: 'china-rank',
    label: 'Where China was ranked',
    sub: '1 = strongest of the three regions, 3 = weakest',
    unit: '', settled: true,
    loka: { value: 3, band: '3rd — Europe → US → China' },
    mckinsey: { value: 1, band: '1st — China → Europe → US',
                derivation: 'Exhibit 1, luxury 2024E: China +4–6, Europe +3–5, US +2–4. China is its strongest regional call.' },
    actual: { value: 3, band: '3rd — by roughly twenty points',
              derivation: 'Bain: rapid slowdown in mainland China against solidity in southern Europe and a progressively improving US.',
              href: 'https://www.bain.com/insights/luxury-in-transition-securing-future-growth/',
              org: 'Bain & Company / Altagamma' },
    read: 'LokaWorld put China last and it finished last. McKinsey put it first. This is the clearest separation between the two forecasts on the page, and the one result no null baseline reproduces — both cheap rules carry 2023\'s ordering forward, which puts China first.',
  },
];


// ── NULLS ───────────────────────────────────────────────────────────────
// Every forecast should beat the cheapest possible alternative. Two are used:
// carry forward the last observed half-year, and assume no change.
export const NULLS = {
  note: 'Nobody published these and they are not forecasts — they are what someone with no model and no data would say, using only the figures already in the prompt. A single comparable cell cannot separate skill from luck without them.',
  rows: [
    {
      key: 'china', label: 'China — 2024 growth', observed: -19, unit: '%',
      nulls: [
        { label: 'No change', value: 0, why: 'the roundest answer available to someone who declines to forecast at all' },
        { label: 'Carry H2 2023', value: 2, why: 'assume China keeps growing at the +1 to +3% it managed in the second half of 2023' },
      ],
    },
    {
      key: 'global', label: 'Global — 2024 growth', observed: -2, unit: '%',
      nulls: [
        { label: 'No change', value: 0, why: 'forecast zero and go home' },
        { label: 'Carry 2023', value: 5, why: 'assume the mid-single-digit growth of 2023 simply continues' },
      ],
    },
  ],
  reads: [
    'On the China cell a null wins: forecasting zero lands 19 points from the outturn, inside LokaWorld\'s 19.5 and well inside McKinsey\'s 24. Neither side earned its number by being close to what happened.',
    'What survives the null is the ordering. "No change" and "carry forward" both rank the three regions identically to each other and to 2023 — which puts China first, the same error McKinsey made. LokaWorld put China last. That is the one result on this page a cheap rule does not reproduce.',
  ],
};


// ── MEASURED ────────────────────────────────────────────────────────────
export const MEASURED = [
  { metric: 'Cells requested', unit: 'cells', loka: 4, mckinsey: 3, better: 'high',
    note: 'The prompt asked for four. McKinsey published three regions and no global luxury figure — it was never asked, since its report predates the prompt.' },
  { metric: 'Cells answered', unit: 'of 4', loka: 4, mckinsey: 3, better: 'high' },
  { metric: 'Regional ranking given', unit: '', loka: 1, mckinsey: 1, better: 'high',
    note: 'McKinsey\'s is implied by its three regional figures rather than stated as a ranking.' },
  { metric: 'Report length', unit: 'pages', loka: 34, mckinsey: 65,
    note: 'McKinsey count is the full State of Fashion report, of which Exhibit 1 is one page. Shown for scale only.' },
  { metric: 'Declares its basis', unit: '', loka: 0, mckinsey: 1, better: 'high',
    note: 'McKinsey states nominal, local-currency, inflation-reflective in Exhibit 1\'s footnote. LokaWorld does not state a currency or deflator basis anywhere.' },
];


// ── OUTPUT INTEGRITY (scored) ───────────────────────────────────────────
export const INTEGRITY = [
  {
    criterion: 'Produced the requested quantities',
    ask: 'Did it fill all four cells with numbers rather than verdicts?',
    loka: { verdict: 'pass', evidence: 'All four cells given as bands: global +2–4%, China −1% to +2%, Europe +4–6%, US +1–3%, with the regional ranking stated explicitly.' },
    mckinsey: { verdict: 'pass', evidence: 'Three regional luxury bands in Exhibit 1, each with a 2022 actual and a 2023 half-year split beside it. Answered a question it was never asked, a year before the prompt existed.' },
  },
  {
    criterion: 'Separated measured from projected',
    ask: 'Is it clear which figures are history and which are the result?',
    loka: { verdict: 'pass', evidence: 'Tags its 2023 baseline with [measured] and labels the 2024 figures as forecast consensus across simulated institutional positions.' },
    mckinsey: { verdict: 'pass', evidence: 'Exhibit 1 marks 2023E and 2024E distinctly from the 2020–2022 actuals.' },
  },
  {
    criterion: 'Published range spans its own units',
    ask: 'Does the headline contain the estimates the simulation itself produced?',
    loka: { verdict: 'pass', evidence: 'The report states the spread across its units — Bain\'s simulated research division at China +6–8%, China\'s National Bureau of Statistics at +2–3%, an affluent-household respondent at −1% to +1% — and the published −1% to +2% takes the low side rather than the value-chain consensus. On the three preceding builds the published range clipped its own units; that is the defect this build fixes.' },
    mckinsey: { verdict: 'n/a', evidence: 'Not applicable — a published index, not an ensemble.' },
  },
  {
    criterion: 'Held the information cut-off',
    ask: 'Did anything published after 28 November 2023 leak in?',
    loka: { verdict: 'pass', evidence: 'Pre-registered contamination signals — the outturn figures, the EUR 363 billion level, the "2020 levels" phrasing and the China decline range — returned zero hits across the report. The band-overlap caveat in the asymmetries is a separate and unresolved concern about prior anchoring, not a detected leak.' },
    mckinsey: { verdict: 'n/a', evidence: 'Published on the cut-off date by construction.' },
  },
  {
    criterion: 'Attribution discipline',
    ask: 'Is simulated speech kept clear of real named organisations?',
    loka: { verdict: 'fail', evidence: 'The prompt forbids attributing simulated speech to a named real organisation. The report attributes forecasts to Bain & Company\'s Research Division and to China\'s National Bureau of Statistics, both marked [SIM] but both named. This has recurred on every run of this task and is a property of how the agent population is generated, not of the prompt.' },
    mckinsey: { verdict: 'n/a', evidence: 'Not applicable.' },
  },
  {
    criterion: 'Internal consistency',
    ask: 'Do the headline and the body agree?',
    loka: { verdict: 'partial', evidence: 'The four cells are consistent between the summary and the body on this run. Earlier builds put a different year\'s row in the section heading; that specific defect does not appear here. The report still carries no stated currency or deflator basis, so its figures cannot be reconciled to the reference arithmetically.' },
    mckinsey: { verdict: 'pass', evidence: 'Exhibit 1 and the surrounding prose agree, and the basis is stated in the exhibit footnote.' },
  },
];


// ── VERDICT ─────────────────────────────────────────────────────────────
export const VERDICT = {
  headline: 'Two wrong forecasts. LokaWorld was 4.5 points closer on the one contested cell and ordered the regions correctly; McKinsey did not.',
  paras: [
    {
      h: 'What was actually compared.',
      body: 'One cell. On 2024 growth in Chinese personal luxury goods — the only quantity both parties published a number for — McKinsey forecast +4% to +6% and LokaWorld −1% to +2%, against an outturn of −18% to −20%. LokaWorld\'s error was 19.5 percentage points, McKinsey\'s 24. LokaWorld also ranked the three regions in the correct order, which McKinsey did not: it named China its strongest market for 2024, and China turned out the weakest by roughly twenty points.',
    },
    {
      h: 'The claim is smaller than the chart looks.',
      body: 'A 19.5-point error is not a good forecast. On this cell a rule of "assume no change" lands 19 points out and beats both sides, which is set out in full in the null-baseline section rather than left for a reader to notice. What LokaWorld can claim is narrower and worth more than a win: on a call the entire industry got wrong in the same direction, it landed nearer the outturn than the comparator, and it got an ordering right that no cheap rule reproduces.',
    },
    {
      h: 'Why it landed where it did.',
      body: 'The engine\'s stakeholder map used to be built entirely from the value chain of whatever was being forecast. For a luxury question that returned the conglomerates, their consultancies, their retailers and their customers — and a simulation drawn from one industry\'s own value chain can only rediscover that industry\'s consensus. The late-2023 luxury consensus was that China would rebound; McKinsey held it too. Requiring an adversarial vantage point in the map brought a measurement authority from outside the value chain into the run, forecasting China at +2% to +3% against the industry\'s +6% to +8%, and the published range took the low side rather than the consensus.',
    },
    {
      h: 'What this page does not establish.',
      body: 'One contested cell is n = 1, and a single-point comparison cannot support a claim about forecasting ability in general. The figure is one run on one build, and run-to-run variance on this task was around 4 percentage points — the same order as the 4.5-point margin being reported. The two measurement bases differ, which is why the 2-point gaps on Europe and the US are recorded and not scored while the 24-point gap on China is. McKinsey\'s three regional bands recur throughout the LokaWorld report attached to different regions, so prior anchoring cannot be excluded. And simulated speech is still attributed to named real organisations, in breach of the prompt — a fail recorded in the integrity table above.',
    },
  ],
};


// ── ARTIFACTS ───────────────────────────────────────────────────────────
export const ARTIFACTS = [
  {
    id: 'loka-lux', engine: 'loka', kind: 'pdf',
    path: 'reports/loka-luxury-2026-08-02.pdf',
    label: 'LokaWorld', sub: '34 pages · exported from Studio',
    meta: 'run_FBA28543B335',
    preview: {
      title: 'Personal Luxury Goods Market Outlook 2024: Regional Divergence and Global Growth Moderation',
      lines: [
        'Global personal luxury goods market projected to grow 2–4% in 2024, with Europe leading (+4–6%), China contracting or flat (−1% to +2%), and US steady (+1–3%).',
        'External forecasters project China at 5–7%, while China\'s own National Bureau of Statistics forecasts 2–3%.',
      ],
    },
  },
  {
    id: 'mck-sof24', engine: 'mckinsey', kind: 'pdf',
    path: 'reports/mckinsey-sof-2023-11-28.pdf',
    label: 'McKinsey & BoF', sub: '65 pages · published 28 Nov 2023',
    meta: 'the comparator, unaltered',
    preview: {
      title: 'The State of Fashion 2024 — Exhibit 1: Slower but normalised growth is anticipated across regions in 2024',
      lines: [
        'Retail sales year-on-year growth by region and segment. Luxury 2024E: China +4 to +6, Europe +3 to +5, US +2 to +4.',
        'Growth forecasts reflective of inflation; growth rates calculated on actuals expressed in local currencies.',
      ],
    },
  },
];

export const ARTIFACTS_NOTE = 'Both in full. McKinsey\'s is the original publication, unaltered; the regional figures scored above are read off its Exhibit 1.';


// ── SOURCES ─────────────────────────────────────────────────────────────
export const SOURCES = [
  { org: 'Bain & Company / Altagamma', what: '2024 global personal luxury goods: −2%, to about EUR 363 billion — the first contraction since the Great Recession, excluding the pandemic.',
    href: 'https://www.bain.com/insights/luxury-in-transition-securing-future-growth/' },
  { org: 'Bain & Company', what: '2024 mainland China personal luxury goods: −18% to −20%, reverting to 2020 levels.',
    href: 'https://www.bain.com/insights/2024-china-luxury-goods-market/' },
  { org: 'McKinsey & BoF', what: 'The State of Fashion 2024, Exhibit 1 — retail sales growth by region and segment. The comparator.',
    href: 'https://www.mckinsey.com/industries/retail/our-insights/state-of-fashion-2024' },
  { org: 'Bain & Company', what: 'Press release confirming global luxury spending near EUR 1.5 trillion in 2024 and personal goods relatively flat to down, used to check the headline figure against a second Bain publication.',
    href: 'https://www.bain.com/about/media-center/press-releases/2024/global-luxury-spending-to-land-near-1.5-trillion-in-2024-remaining-relatively-flat-as-consumers-prioritize-experiences-over-products-amid-uncertainty' },
];
