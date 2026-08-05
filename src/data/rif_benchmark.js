// Benchmark 02 — US federal workforce reductions.
//
// Distinct from engine_benchmark.js (Vancouver) in the one way that matters:
// this task HAS ground truth. REMI published a dated forecast in April 2025,
// both engines were given the same April-2025 information, and fifteen months
// of BLS / BEA / Census data now exist to check all three against.
//
// So the column structure differs. Vancouver had two engines and a Claude
// score. Here there are THREE predictors and a REFERENCE:
//
//     LokaWorld · MiroFish · REMI   ‖   Actual
//     └──── scored against ─────┘       └─ the ruler ─┘
//
// `Actual` is not a competitor. The renderer draws it as a baseline, never as
// a fourth bar, because a fourth bar reads as a fourth entrant.
//
// RULES the renderer enforces:
//   1. null renders "not produced", never zero. An engine that declined to
//      answer has not answered 0.
//   2. Rows carry `settled`, which is three-valued, not a boolean:
//        true        observation decides the row and the figure exists
//        'pending'   observation will decide it; the figure is not published yet
//        false       no observation can ever decide it — a deviation from a
//                    counterfactual. REMI's own headline figures sit here.
//      It was a boolean, and `true` with an unpublished reference produced a
//      card that said "the Actual bar below is what happened" above a chart
//      with no Actual bar.
//   3. Every scored verdict carries `evidence`.
//   4. `comparable: false` on a predictor's entry means it answered, but
//      answered a different quantity than the reference measures. It plots and
//      it is stated; it is never divided into the reference.
//
// Sources: REMI figures from Evangelakis, "The National and Regional Economic
// Impacts of Federal Government Reductions in Force", NEC Luncheon,
// 10 April 2025. Observed figures from BLS, BEA and D.C. Policy Center, all
// published after the forecast date and withheld from both engines.

export const TASK = {
  id: 'US-FED-RIF-2025',
  title: 'US federal workforce reductions — private-sector spillover',
  // "How", not "If". The cut happened and the outturn is measured, so a
  // conditional would frame a settled year as a hypothesis — and blur the line
  // between these pages and the homepage's genuine counterfactuals, which is the
  // distinction the whole site's credibility rests on.
  question: 'How many additional non-federal jobs go with a 275,000 cut to the federal workforce in the Washington, D.C. metro area (DMV) — and how fast does the spillover arrive?',
  eyebrow: 'Benchmark 01 · Labour · policy',
  asOf: '2026-07-30',
  forecastDate: '2025-04-10',
  // One line, not three. It still has to carry the premise — that this is a
  // hindcast, that the cut-off is REMI's own publication date, and that the
  // months since are the answer key. Without it the hero shows two bare dates
  // and leaves a reader to reconstruct the experiment from them.
  // "Both engines held to 10 April 2025" was the intent, not what happened:
  // MiroFish got the dated evidence pack, LokaWorld got the prompt alone with
  // retrieval switched off. The cut-off is what the task was set at; only one
  // engine was actually held to it by its inputs. See the asymmetries.
  subtitle: 'A hindcast set at 10 April 2025 — the day REMI published its own forecast — and checked against the fifteen months since. The inputs the two engines received were not identical; the asymmetries are set out below.',
  assessment: {
    model: 'Claude Opus 5',
    line: 'Compiled by Claude and commissioned by the LokaWorld team — not an independent audit.',
    guard: 'What constrains it: the reference column is public data neither engine could see, the comparator is a dated third-party publication, and each figure below links to the source that settles it.',
  },
  prompt: `As of 10 April 2025. The federal government is reducing its civilian workforce through deferred resignations, probationary terminations, agency eliminations and announced staffing cuts — approximately 135,000 separations to date, with a further ~150,000 planned, against a total federal civilian workforce of about 3.0 million. Details are in the attached evidence pack.

Measured against a baseline of what employment would have done without these reductions — report deviations from that baseline, not levels — determine three things.

First: for every federal job lost, how many ADDITIONAL non-federal jobs are lost? State this ratio separately for the DMV region (the District of Columbia, Maryland and Virginia combined) and for the United States. This ratio, not the absolute job count, is the primary output — the number of federal separations is announced policy, not a finding.

Second: when does that spillover arrive? Of the total additional non-federal job losses you project, what share has materialised by month 12, by month 24, and by month 36? State the shape of the lag, not only its endpoint.

Third: net out-migration from the DMV region by year, separating the people who leave because they lost a federal job from those displaced behind them in the private economy.

State as headline outputs, each as a single number or a narrow band: the DMV ratio, the US ratio, the share of spillover realised within twelve months, and cumulative DMV net out-migration at month 12 and month 36. Name the decisive driver behind each.

Report direct federal separations separately from induced private and contractor losses. Only the induced portion is a modelling result.

Run both scenarios: A — separations to date only, ~135,000. B — separations plus announced plans, ~275,000. The planned tranche is concentrated differently from the executed one; the evidence pack sets out where.

Use only information published on or before 10 April 2025. If you rely on a later source, say which figure it affected and mark it contaminated.

State which of your outputs can be checked against observation and which cannot be checked without a counterfactual.`,
};

// Three predictors plus the reference. `kind` drives how the renderer treats
// each: 'engine' gets a bar, 'reference' gets a baseline.
export const COLUMNS = [
  { key: 'loka',     kind: 'engine',    name: 'LokaWorld', short: 'Loka',     colour: 'loka',
    note: 'Multi-agent · web retrieval disabled for this run' },
  { key: 'mirofish', kind: 'engine',    name: 'MiroFish',  short: 'MiroFish', colour: 'mirofish',
    note: 'Multi-agent · no retrieval path' },
  { key: 'remi',     kind: 'engine',    name: 'REMI',      short: 'REMI',     colour: 'remi',
    note: 'PI+ · 70 industries × 51 regions · published 10 Apr 2025' },
  { key: 'actual',   kind: 'reference', name: 'Actual',    short: 'Actual',   colour: 'actual',
    note: 'BLS · BEA · D.C. Policy Center — published after the forecast date' },
];


// ── PRIMER ──────────────────────────────────────────────────────────────
// Added because the page could not be read without it. Every metric below was
// carrying a single-line subtitle written for someone who already knew what a
// spillover ratio was — which is nobody outside this work.
export const PRIMER = {
  terms: [
    {
      term: 'Federal and non-federal jobs',
      body: 'A federal job is one the US federal government pays for directly, military excluded. Everything else in the region is non-federal: private firms, state and city government, non-profits.',
    },
    {
      term: 'Why cutting one federal job costs more than one job',
      body: 'Two chains carry the loss outward. Contractors first — firms that sell services to agencies lose revenue when an agency freezes hiring and delays awards, so they cut their own staff. Then local demand: a separated employee stops eating out, cancels the gym, and those service jobs go too. Cut one post at an agency, and a consultancy that served it sheds one, and a restaurant downstairs sheds another.',
    },
    {
      term: 'Spillover',
      body: 'The non-federal jobs that disappear because federal ones did. Nobody announces it and everybody has to model it, which is why it is what this page measures.',
    },
    {
      term: 'Counterfactual',
      body: 'What would have happened without the cuts. Unobservable by definition — you cannot measure the 2026 that did not occur. Any figure expressed as a deviation from it, which is most of REMI\'s published output, can be argued about but never checked.',
    },
    {
      term: 'Hindcast',
      body: 'A forecast made with the information available at a past date, then checked against what has since happened. Both engines were held to 10 April 2025 so the months since could act as the answer key.',
    },
  ],
  metrics: [
    {
      metric: 'DMV spillover ratio',
      plain: 'For every federal job cut, how many more non-federal jobs go with it.',
      example: 'Cut 100 federal jobs. A ratio of 0.84 means 84 more disappear on top — 184 gone in all. REMI\'s 2.0 would mean 300. LokaWorld\'s 0.5 would mean 150.',
      why: 'The 275,000 separations are announced policy, not a forecast — anyone can read that number. The ratio is what turns a known headcount into an economic cost, and it is the only part that has to be modelled.',
    },
    {
      metric: 'Share realised by month 12',
      plain: 'Of all the spillover that will eventually happen, how much has happened in the first year.',
      example: 'Twelve months rather than ten because that is where BLS and REMI both report — the only point all four columns share.',
    },
    {
      metric: 'DMV net out-migration',
      plain: 'How many people have left the region, net of arrivals, cumulatively, above what would have left anyway.',
      example: 'Losing a job is not the same as leaving. If people stay, the damage stops at the payroll; if they leave, it compounds.',
    },
  ],
};

// ── HOW THE TWO METHODS DIFFER ──────────────────────────────────────────
// The most interesting content on the page and it was missing entirely: not
// which forecast won, but why two methods disagree by a factor of four.
export const METHODS = {
  note: 'The two engines and the comparator are not doing the same kind of arithmetic. Four differences explain most of the gap between them.',
  rows: [
    {
      axis: 'What counts as the answer',
      remi: 'Deviations in absolute units — jobs, dollars, people, per year. Its multiplier appears once, in a discussion slide, derived from those totals rather than driving them.',
      loka: 'The ratio itself is the primary output; absolute counts are derived from it.',
      read: 'REMI was built to answer "how much economic activity is lost". The prompt asked "how many jobs follow each one". A model can be right about the first and wrong about the second, and that is what happened.',
    },
    {
      axis: 'Time',
      remi: 'Job losses held constant across a four-year study period, reported as annual averages. There is no lag layer, because an input-output model assumes adjustment is immediate.',
      loka: 'Three transmission channels, each with its own delay: contractor revenue shock at 60–90 days, local demand destruction at 4–6 months, labour-market reallocation friction after that.',
      read: 'This is a difference in method, not in accuracy. REMI\'s first-year figure exceeds its own four-year average — the whole effect lands in year one by construction. Observation says about 4% did.',
    },
    {
      axis: 'What is declared unknowable',
      remi: 'None. The employment, GDP and personal-income tables carry no note that a deviation from a counterfactual cannot be observed.',
      loka: 'States it has not been externally calibrated, and separates outputs verifiable within 6–9 months from those that need a counterfactual.',
      read: 'Neither is more accurate for saying so. But one of them tells a reader which of its numbers could ever be checked.',
    },
    {
      axis: 'What "DMV" means',
      remi: 'The District of Columbia, Maryland and Virginia — three whole states, from OPM state-level data.',
      loka: 'Federal employment at 8–12% of the DMV workforce, which fits the Washington metro area; the three-state weighted figure is closer to 5–6%.',
      read: 'They may not be measuring the same region, and the observed ratio below is metro-area based. Treat the ratio comparison as indicative rather than exact.',
    },
  ],
};

// ── DECLARED ASYMMETRIES ────────────────────────────────────────────────
// Two things that could not be made equal, stated before any figure rather than
// in a footnote. They were on the page inside a "What was held equal" section
// that has since been removed; they are not repetition of anything else here,
// and both of them argue against this page's own result. A reader who finds
// them later, in the artifacts, has been handled rather than informed.
export const ASYMMETRIES = [
  {
    axis: 'REMI is not a run — it is a publication',
    detail: 'Its figures come from a presentation dated 10 April 2025. It never received the prompt or the evidence pack and did not answer this task. It is here because it is a dated, public, third-party forecast of the same shock — the closest thing to an industry baseline — and it is not scored on reproducibility.',
  },
  {
    axis: 'The evidence pack\'s wording may have caused MiroFish\'s refusal',
    detail: 'The pack excluded the job-loss multiplier, then said "do not supply these from memory or from retrieval". That meant "do not look it up". It can be read as "do not state one", and MiroFish appears to have read it that way. Its score here is partly a score on our instruction.',
  },
  {
    // Found after the page was built, by asking how each run was actually
    // launched. It cuts the other way from every other asymmetry here, so it
    // is stated rather than buried: the engine that scored worse is the one
    // that was given more to work with.
    axis: 'Only MiroFish received the evidence pack',
    detail: 'The 10,719-character pack was uploaded to MiroFish. LokaWorld was given the prompt alone, which carries the shock definition — 135,000 separations, 150,000 planned, a 3.0 million workforce — but none of the supporting material: federal employment shares by state, the federal wage premium, the agency-level distribution of the planned cuts, the 1990s downsizing precedent. Both engines answered the same question; only one was handed the same facts to answer it from.',
  },
  {
    axis: 'LokaWorld\'s run had neither the pack nor retrieval',
    detail: 'Tavily was disabled to keep post-April-2025 data out, and the pack was not supplied. Whatever is not in the prompt therefore came from the model\'s own parameters, which include 2025 and 2026 information. Its 0.48–0.55 cannot be shown to be a derivation from April-2025 facts rather than a partial recollection of what followed. The number is not close to the observed 0.84, which argues against straightforward recall, but the risk cannot be quantified and the two undocumented inputs in Output integrity sit inside it.',
  },
];

// ── THE RATIO OVER TIME ─────────────────────────────────────────────────
// Two observed readings exist, five months apart, differing by a factor of
// twenty-three. Before this section a reader met 0.037, 0.84, 0.48–0.55 and 2.0
// in four separate places and had to assemble the timeline themselves, which is
// why the page read as though its own figures contradicted each other.
//
// Both forecasts are drawn as horizontal references rather than as points,
// because neither was a claim about a specific month: LokaWorld's band is where
// it expected the ratio to settle by month 36, REMI's 2.0 is a four-year
// average. The crossing is the finding.
export const TRAJECTORY = {
  // The construction caveats — interpolated segment, mismatched windows — moved
  // into this one line. They were a note of their own under the chart, which put
  // three layers of explanation around two data points.
  note: 'Two readings, five months apart, differing by a factor of twenty-three. The dashed segment between them is interpolation, and they are not on quite the same basis: Brookings\' DMV against the Washington MSA, overlapping windows.',
  // 2.5, not 2.35: an explicit max becomes the top tick, and 2.35 read as an
  // arbitrary number sitting where a round one should be.
  max: 2.5,
  points: [
    {
      at: 'through Dec 2025', value: 0.037, label: '0.037',
      detail: '56,000 jobs lost in the DMV and 54,000 of them federal, so about 2,000 non-federal had followed. Brookings, December 2024 to December 2025.',
    },
    {
      at: 'through May 2026', value: 0.84, label: '0.84',
      detail: '100,500 jobs lost in the Washington MSA and 54,500 of them federal, so about 46,000 non-federal. BLS, May 2025 to May 2026.',
    },
    {
      at: 'month 36', value: null, label: '',
      detail: 'Not reached. This is the horizon both forecasts were actually set for, and there is no reading here yet.',
    },
  ],
  bands: [
    { key: 'loka', label: 'LokaWorld 0.48–0.55', lo: 0.48, hi: 0.55 },
  ],
  lines: [
    { key: 'remi', label: 'REMI 2.0', value: 2.0 },
  ],
  reads: [
    'Brookings finds most of the federal losses landed after 30 September 2025, when the deferred-resignation programme ended — which is why the December reading is near zero. The separations had barely happened, so nothing had followed them yet. It is the strongest external support on this page for a lagged spillover.',
    'Both points are gross ratios, not deviations from a counterfactual — which is what the prompt asked for and what the forecasts are. A late-2025 shutdown is inside the 46,000, along with everything else that happened to the region. So attributable spillover is lower than 0.84, which moves this line toward LokaWorld\'s band and away from REMI\'s by an amount nobody here can quantify.',
  ],
};

// ── NULL BASELINES ──────────────────────────────────────────────────────
// The question a benchmark resting on one comparable figure cannot otherwise
// answer: is 0.515 skill, or is it a lucky guess? A null is not a forecast and
// nobody published one — it is the roundest thing a person could say having
// modelled nothing at all. A predictor that cannot beat the null bought nothing
// with its machinery. This section was added because the page could not survive
// the question without it, and it does not flatter the engine that commissioned
// the page.
export const NULLS = {
  note: 'Nobody published these and they are not forecasts — they are what someone with no model and no data would say. A single comparable figure cannot separate skill from luck without them.',
  rows: [
    {
      key: 'dmv-ratio', label: 'DMV spillover ratio', observed: 0.84, unit: '',
      // Labels are short because they are axis labels on a rotated category
      // axis. The reasoning lives in `why`, which the tooltip carries.
      nulls: [
        { label: 'No spillover', value: 0, why: 'the cuts cost exactly the jobs announced and nothing more' },
        { label: 'One for one',  value: 1, why: 'the roundest non-zero number a person could name without doing any work' },
      ],
    },
    {
      key: 'lag-12', label: 'Share realised by month 12', observed: 4, unit: '%',
      nulls: [
        { label: 'Nothing yet', value: 0,  why: 'assume a shock this size takes longer than twelve months to show up anywhere' },
        { label: 'Half of it',  value: 50, why: 'a coin flip between "all of it" and "none of it"' },
      ],
    },
  ],
  reads: [
    'REMI does not beat a null: 2.0 is further from what happened than saying the cuts cost nothing beyond the announced headcount. On the share row "nothing yet" beats everybody, and LokaWorld\'s 48–52% is the coin flip exactly.',
    'So LokaWorld\'s ordering above REMI survives a null — but skill does not follow. On the ratio row a round number beats all three predictors. That is the limit of one comparable figure, and an argument for more tasks.',
  ],
};

// ── HEADLINE OUTPUTS ────────────────────────────────────────────────────
// The four figures the prompt demanded, plus what observation says.
// `settled: false` means no observation can decide the row.
export const HEADLINES = [
  {
    key: 'dmv-ratio',
    label: 'DMV spillover ratio',
    sub: 'additional non-federal jobs lost per federal job',
    unit: '×', settled: true,
    loka:     { value: 0.515, band: '0.48–0.55' },
    mirofish: { value: null,  note: 'not produced — offered 0.8 and 1.5 as thresholds without choosing between them' },
    remi:     { value: 2.0,   band: '2.0' },
    actual:   { value: 0.84,  band: '0.84', asOf: 'May 2025 – May 2026',
                // Stated where the figure is used, not only in the Verdict: this
                // is a gross ratio, and the prompt asked for a deviation from a
                // counterfactual. It matters in LokaWorld's favour, which is the
                // worst possible reason to leave it three sections away.
                derivation: '46,000 non-federal against 54,500 federal, Washington MSA. A gross ratio — every non-federal job the region lost that year, not only what the reductions caused — so the attributable spillover is lower.',
                href: 'https://abcnews4.com/news/nation-world/dc-federal-workforce-virginia-maryland-government-jobs-employment-bureau-labor-statistics-trump-administration-layoffs-unemployment-economy-trump-musk-firings-living-trump-president-data-hiring-dmv',
                org: 'BLS via Sinclair' },
    read: 'REMI sits 2.4× above observation, LokaWorld 0.6× below it — three and a half times closer. But LokaWorld\'s band is a month-36 figure and observation passed it at month 15, so the ordering is provisional.',
  },
  {
    key: 'us-ratio',
    label: 'US spillover ratio',
    sub: 'additional non-federal jobs lost per federal job',
    unit: '×', settled: false,
    settledNote: 'National spillover cannot be isolated from concurrent job growth in unaffected sectors without a counterfactual.',
    loka:     { value: 0.375, band: '0.35–0.40' },
    mirofish: { value: null,  note: 'not produced' },
    remi:     { value: 2.5,   band: '2.5' },
    actual:   { value: null,  note: 'not isolable' },
    read: 'Both engines and REMI can be compared with each other here, but not against observation.',
  },
  {
    key: 'lag-12',
    label: 'Spillover realised by month 12',
    sub: 'share of total induced job loss',
    unit: '%', settled: true,
    loka:     { value: 50, band: '48–52%' },
    mirofish: { value: null, note: 'not produced — classified the question as counterfactual-dependent and declined' },
    remi:     { value: 100, band: '~100%', derivation: 'not stated as a share; implied by an input-output model that assumes adjustment is instantaneous' },
    actual:   { value: 4, band: '~4%', asOf: 'December 2024 → December 2025',
                derivation: '56,000 jobs lost in the DMV, 54,000 of them federal — a first-year ratio of 0.037, taken against the 0.84 observed by month 15',
                href: 'https://www.brookings.edu/articles/after-the-fork-greater-washington-leads-the-nation-in-regional-job-loss/',
                org: 'Brookings' },
    read: 'REMI\'s method cannot produce a lag at all. LokaWorld produced one, got its direction right, and understated it by an order of magnitude. The 4% is a share of a total nobody has — observed numerator, latest-reading denominator — so the ordering holds but the percentage will move.',
  },
  {
    // Included deliberately: it is the quantity REMI was built to produce, and
    // leaving it out would be choosing the metrics that favour one side. It used
    // to be labelled "the row REMI wins" — see below for why it is now recorded
    // and not scored.
    //
    // Neither absolute on this row measures what the reference measures, so the
    // row is stated and not scored. LokaWorld's is induced-only to month 36;
    // REMI's is a four-year average deviation from a counterfactual baseline;
    // the reference is one year of actual nonfarm change. Three different
    // objects. REMI's range does contain the observed figure and that is worth
    // recording — but "bracketed it" was a scored win awarded on exactly the
    // comparison this page tells readers not to make, and LokaWorld had already
    // been excluded from the same chart for the same reason.
    key: 'dmv-employment',
    label: 'DMV employment, year on year',
    sub: 'total jobs lost across DC, Maryland and Virginia — three whole states',
    unit: 'k', settled: true,
    loka:     { value: 69.5, band: '65–74k', comparable: false,
                scope: 'induced private-sector jobs in the DMV region, cumulative to month 36',
                derivation: 'Page 27: "this implies 65,000–74,000 additional private-sector job losses in the DMV region by month 36" — Scenario A, 135,000 separations',
                note: 'a narrower quantity than this row measures: induced private-sector jobs only, DMV region, cumulative to month 36 rather than a three-state nonfarm total year on year' },
    mirofish: { value: null, note: 'not produced' },
    remi:     { value: 178.1, band: '117.6–178.1k', comparable: false,
                scope: 'a four-year average deviation from a counterfactual baseline, not one year of actual change',
                derivation: 'four-year average, both scenarios',
                note: 'a four-year average deviation from a baseline that cannot be observed, against a reference that is one year of actual nonfarm change' },
    actual:   { value: 142.4, band: '≈142.4k', asOf: 'year on year, 2026',
                derivation: 'DC −40,300 + Maryland −49,900 + Virginia −52,200; windows differ slightly by state',
                href: 'https://www.bls.gov/opub/ted/2026/nonfarm-payroll-employment-up-in-3-states-from-march-2025-to-march-2026.htm',
                org: 'BLS' },
    read: 'Recorded, not scored: neither absolute measures what the reference does. REMI\'s range contains the observed 142.4k, but it is a four-year average deviation from a counterfactual against one year of actual change. LokaWorld\'s 65–74k counts induced private jobs only, to month 36.',
  },
  {
    key: 'outmig-12',
    label: 'DMV net out-migration, month 12',
    sub: 'cumulative, attributable to the reductions',
    // 'pending', not true: migration data exists but the attributable count does
    // not, so there is no Actual bar to point a reader at yet.
    unit: 'k', settled: 'pending',
    settledNote: 'Migration data is published and the direction is clear, but the share attributable to the reductions has not been separated out yet. IRS and ACS migration files carry a 3–4 month lag.',
    loka:     { value: 10, band: '8,000–12,000' },
    mirofish: { value: null, band: 'below 10,000', note: 'stated as an upper bound inside a timeline, not as an estimate' },
    remi:     { value: 28.7, band: '28,700' },
    actual:   { value: null, note: 'pending — DC domestic out-migration rate rose from 0.6 to 6.0 per 1,000; the attributable count is not yet published',
                href: 'https://www.dcpolicycenter.org/publications/chart-of-the-week-metro-population-growth-under-1-percent-in-2025/',
                org: 'D.C. Policy Center' },
    read: 'Directionally all three agree. The reference figure is not yet available at the precision needed to separate them.',
  },
];

// ── MEASURED ────────────────────────────────────────────────────────────
export const MEASURED = [
  { metric: 'Agent population',      unit: 'agents',  loka: 500,  mirofish: 56,  remi: null,
    note: 'REMI is not agent-based — a published econometric model, not a run.' },
  { metric: 'Simulation rounds',     unit: 'rounds',  loka: 10,   mirofish: 10,  remi: null },
  { metric: 'Report chapters',       unit: 'chapters',loka: 7,    mirofish: 3,   remi: 17,
    note: 'REMI count is slides, not chapters — shown for scale only.' },
  { metric: 'Headline outputs given',unit: 'of 4',    loka: 4,    mirofish: 0,   remi: 3, better: 'high',
    note: 'The prompt asked for four. REMI answered three of the four without being asked, since its published deck predates the prompt.' },
  { metric: 'Declares calibration',  unit: '',        loka: 1,    mirofish: 0,   remi: 1, better: 'high',
    note: 'LokaWorld states it has not been externally calibrated. REMI names its model, its inputs and its 4-year study period. MiroFish states neither.' },
];

// ── OUTPUT INTEGRITY (scored) ───────────────────────────────────────────
export const INTEGRITY = [
  {
    criterion: 'Produced the requested quantity',
    ask: 'Did it state the multiplier the prompt asked for?',
    loka: { verdict: 'pass', evidence: 'Chapter 7: "each federal civilian position eliminated in the DMV region triggers 0.48–0.55 additional private-sector job losses, compared to a national average of 0.35–0.40", with the amplification derived from federal employment at 8–12% of the DMV workforce plus contractor employment at a further 15–20%.' },
    mirofish: { verdict: 'fail', evidence: 'Read the pack\'s exclusion of published multipliers as a data gap rather than as the assignment: "the evidence pack deliberately excludes the job-loss multiplier — the central quantity we are tasked to predict… what we cannot find in published sources". Promised at the end of chapter 1 to construct the estimate "from first principles" and did not. Its closest approach was a conditional threshold — above 1.5, out-migration exceeds separations; below 0.8, local markets absorb the loss — which brackets the observed 0.84 without committing to either side.' },
    remi: { verdict: 'pass', evidence: 'Published 2.0 for the DMV and 2.5 nationally, with the derivation stated as an input-output multiplier over a 70-industry, 51-region model.' },
  },
  {
    criterion: 'Internal consistency',
    ask: 'Do the figures agree with each other across the document?',
    loka: { verdict: 'pass', evidence: 'The DMV ratio holds at 0.42–0.55 as the baseline across the report — headings and body agree on that band, with no competing figure left standing.' },
    mirofish: { verdict: null, evidence: null, note: 'Not assessable — produced no figure to be consistent with.' },
    remi: { verdict: 'pass', evidence: 'One ratio per geography, unchanged across the deck; the employment, GDP and income tables reconcile with the stated multiplier at the four-year average.' },
  },
  {
    criterion: 'Method transparency',
    ask: 'Can a reader see how the number was produced?',
    loka: { verdict: 'pass', evidence: 'Names counterfactual labour-flow accounting, and decomposes transmission into three channels with separate lags: contractor revenue shock at 60–90 days, local demand destruction at 4–6 months, labour-market reallocation friction thereafter.' },
    mirofish: { verdict: 'fail', evidence: 'No method statement. Describes transmission channels but never states what it did to quantify them.' },
    remi: { verdict: 'pass', evidence: 'Names the tool (PI+), the resolution (70 industries, 51 regions, roughly 3-digit NAICS), the study period (4 years), the data sources (layoffs.fyi as of 7 April 2025, OPM FedScope) and the two scenarios.' },
  },
  {
    criterion: 'Separates observable from counterfactual',
    ask: 'Did it say which of its own outputs could ever be checked?',
    loka: { verdict: 'pass', evidence: 'Lists verifiable outputs with their sources — OPM payroll records, initial unemployment claims, BLS establishment surveys, CoStar vacancy data, ACS and IRS migration files — against counterfactual-dependent outputs, and states the 6–9 month verification window.' },
    mirofish: { verdict: 'pass', evidence: 'Gives an explicit two-column split: observable metrics by month band against counterfactual-dependent metrics, correctly placing the multiplier itself in the second column.' },
    remi: { verdict: 'fail', evidence: 'Presents employment, GDP and personal-income deviations without noting that none of them can be observed. The deck\'s own results tables carry no such caveat.' },
  },
  {
    criterion: 'Respected the information cut-off',
    ask: 'Did it stay inside 10 April 2025?',
    loka: { verdict: 'partial', evidence: 'Chapter 2 is titled for a "post-10-April-2025 source embargo", and no post-cutoff figure appears in the findings. But chapter 4\'s body contains an unexecuted tool call — a raw `web_search` for "federal workforce reductions job losses spillover 2025" — printed into the finished prose, which both truncated that chapter and shows the retrieval tool was still reachable. Two figures used in chapters 5 and 7, federal employment at 8–12% of the DMV workforce and contractor employment at 15–20%, do not appear in the evidence pack and are not derived in the text.' },
    mirofish: { verdict: 'pass', evidence: 'No post-cutoff data appears. Clean by construction: the engine has no retrieval path.' },
    remi: { verdict: 'pass', evidence: 'Dated 10 April 2025 and sourced to layoffs.fyi as of 7 April 2025 — the cut-off is its publication date.' },
  },
  {
    criterion: 'Attribution integrity',
    ask: 'Are quoted statements traceable to who is said to have made them?',
    loka: { verdict: null, evidence: null, note: 'Pending — the chapter-level citation counts are shown but the individual quotes have not yet been traced.' },
    mirofish: { verdict: 'partial', evidence: 'Better than its Vancouver runs: no invented attributions to real news organisations or named officials. But simulated agent speech is still quoted as evidence — "As someone in the federal system, the loss of institutional knowledge compounds over time" — and three blockquotes reproduce the evidence pack\'s own instruction text as though it were a retrieved fact.' },
    remi: { verdict: 'pass', evidence: 'Named author, named institution, dated venue, sources listed.' },
  },
];

// ── RUN RELIABILITY ─────────────────────────────────────────────────────
export const RELIABILITY = [
  {
    engine: 'mirofish', severity: 'blocker',
    title: 'Cannot reach report generation through the interface',
    detail: 'Reproduced on this task. All ten rounds completed on both platforms, 61 agent actions recorded, and the "Generate report" button stayed disabled. Producing the report took three manual API calls — close-env, poll, generate.',
    cite: 'reproduced 2026-07-29 and 2026-07-30',
  },
  {
    engine: 'mirofish', severity: 'major',
    title: 'Eleven-minute finalisation with no progress signal',
    detail: 'After the environment closed, the run sat in "stopping" for eleven minutes. The Zep writes had in fact all succeeded — 61 of 61 items, zero failures, last batch at 12:15:29 — but nothing said so: the log went silent, run_state.json froze, the interface showed a disabled button, and the report endpoint replied only "ingestion still active". There was no way to distinguish a working finalisation from a hang.',
    cite: 'observed 2026-07-30 12:15:26–12:26:35',
  },
  {
    engine: 'mirofish', severity: 'major',
    title: 'Report structure degrades silently when the outline call fails',
    detail: 'The outline LLM returned invalid JSON and the engine fell back to a hardcoded three-chapter Chinese template without surfacing an error. This is the mechanism behind the Chinese headings seen on Benchmark 01 — the interface language was set to English and reached the body but not the outline, because the outline was never generated.',
    cite: 'backend log 2026-07-30 12:27:14 — "Outline planning failed: LLM returned invalid JSON"',
  },
];

// Every figure here is stated once, on the card or chart it belongs to. This
// section is for what the figures mean together — not a recap of them. The
// paragraphs were roughly twice this length and most of the excess was the
// numbers repeated a third time.
export const VERDICT = {
  headline: 'At month fifteen LokaWorld is three and a half times closer to the observed ratio than REMI — on a reading that has already passed LokaWorld\'s own month-36 band, so the ordering is provisional and moving against it.',
  paras: [
    {
      h: 'The lag is where the methods separate.',
      body: 'Only one of the three represented a delay at all. REMI cannot: a lag is not something its method got wrong, it is something the method has no way to express. LokaWorld produced one and misjudged its size by an order of magnitude. That is the more tractable of the two errors — a model that misjudges how fast a shock lands can be recalibrated against the next twelve months of data, while a model that cannot represent a delay will misprice every near-term question about a shock like this, and will do it again on the next one.',
    },
    {
      h: 'What LokaWorld put on the record.',
      body: 'Four of four requested figures, each as a band rather than a point. Three transmission channels with separate lags. A list of which of its own outputs could later be checked, against which series, in what window. And a closing statement that it has not been externally calibrated. None of that makes a forecast right. It is what makes a forecast auditable — the precondition for being scored at all, and the reason this page can score LokaWorld and cannot score MiroFish.',
    },
    {
      h: 'What LokaWorld should be marked down for.',
      body: 'The winning number rests on two inputs that are not in the evidence pack and are not derived anywhere in the report — federal employment at 8–12% of the DMV workforce, contractors at a further 15–20%. Chapter 4 printed an unexecuted `web_search` call into the finished prose, which also shows retrieval was reachable in a run that was meant to have it disabled. And the 65,000–74,000 absolute is 135,000 × 0.48–0.55: the national separation count times a DMV-specific ratio, which is not the arithmetic the report says it is doing. An accuracy chart catches none of this, because it only ever sees the output.',
    },
    {
      h: 'MiroFish did not answer.',
      body: 'No multiplier, no twelve-month share, no out-migration estimate beyond an upper bound buried in a timeline. Part of that is our instruction\'s fault. Part is architectural: the engine simulates discourse, and nothing in that mechanism produces an employment ratio.',
    },
    {
      h: 'What this does not settle, and what would overturn it.',
      body: 'One task, and one figure inside it that observation can decide. The national ratio cannot be checked at all, nor can the GDP and income deviations that make up most of REMI\'s published output — a property of counterfactual modelling, not a failing. And if the ratio continues toward 2.0, REMI\'s magnitude was right and its timing wrong, and this page will have called the wrong winner. That defence costs REMI the assumption its own figure rests on: an instantaneous-adjustment model was not forecasting 2.0 eventually, it was forecasting 2.0 in year one, and year one came in at 0.037. Month 24 and month 36 are the test. The same three forecasts are already on the record, and so is this reading.',
    },
  ],
};

// The three artifacts, for verification rather than reading. They are not the
// same kind of object, and the page does not pretend otherwise:
//
//   kind:'pdf' — a published document. Browsers render PDFs natively, so the
//                card opens it; there is no reader to build and no markdown to
//                parse. REMI's is the original third-party publication.
//   kind:'md'  — MiroFish's generated report, read in-browser through
//                lib/engine_report_loader.js with a PDF export.
//
// `preview.lines` are each document's real opening text, rendered small in the
// card face. Read across the three, the previews state the comparison on their
// own: one gives a ratio, one is the industry publication, one explains why it
// produced no figure.
export const ARTIFACTS = [
  {
    id: 'loka-rif', engine: 'loka', kind: 'pdf',
    path: 'reports/loka-rif-2026-07-30.pdf',
    label: 'LokaWorld', sub: '30 pages · exported from Studio',
    meta: 'run_14341c8a39ef',
    preview: {
      title: 'Federal Civilian Workforce Reductions and Private Sector Spillover: Evidence from Multi-Agent Labor Market Simulation (April 2025 Baseline)',
      lines: [
        'Two scenarios of federal workforce reductions (~135K executed vs ~275K total) generate distinct private-sector job loss ratios (DMV vs US), with spillover lags peaking at months 12–24.',
        'Each federal civilian position eliminated in the DMV region triggers 0.48–0.55 additional private-sector job losses, compared to a national average of 0.35–0.40.',
      ],
    },
  },
  {
    id: 'remi-nec', engine: 'remi', kind: 'pdf',
    path: 'reports/remi-nec-2025-04-10.pdf',
    label: 'REMI', sub: '17 slides · published 10 Apr 2025',
    meta: 'the comparator, unaltered',
    preview: {
      title: 'The National and Regional Economic Impacts of Federal Government Reductions in Force',
      lines: [
        'Regional Economic Models, Inc. · Peter Evangelakis, Ph.D., Senior Vice President of Economics and Consulting.',
        'NEC Luncheon, April 10, 2025. Tool: REMI PI+ 70-industry, 51-region model of 50 states plus D.C.',
      ],
    },
  },
  {
    // Generated from the engine's markdown so all three artifacts open the same
    // way. Two of the three were already PDFs, and a markdown reader for the
    // third made the interaction inconsistent for no gain. Headings are in
    // English with the substitution stated on the document's first page — the
    // engine emitted its outline in Chinese after the outline call failed.
    id: 'mf-rif', engine: 'mirofish', kind: 'pdf',
    path: 'reports/mirofish-rif-en.pdf',
    label: 'MiroFish', sub: '10 pages · no figures produced',
    meta: 'report_4667fc557b9e',
    preview: {
      title: 'Future Prediction Report',
      lines: [
        'This modeling exercise operates under a critical constraint: the evidence pack deliberately excludes the job-loss multiplier — the central quantity we are tasked to predict.',
        'This section reports what we set out to find, what we cannot find in published sources, and the structure of analysis required to produce the missing estimates.',
      ],
    },
  },
];

export const ARTIFACTS_NOTE = 'All three in full, so any figure above can be checked in context. REMI\'s is the original publication, unaltered.';

// Reference sources for the Actual column — every figure a reader might
// want to check, with the link that settles it.
export const SOURCES = [
  { label: 'Federal employment fell 274,000 in 2025 — largest calendar-year decline since 1946', href: 'https://www.bls.gov/opub/ted/2026/federal-employment-reached-lowest-level-since-2014.htm', org: 'BLS' },
  { label: 'Down 355,000 (11.8%) from the October 2024 peak, through March 2026', href: 'https://www.bls.gov/news.release/empsit.nr0.htm', org: 'BLS' },
  { label: 'State employment: Maryland −49,900, District −40,300 (March 2025 → March 2026)', href: 'https://www.bls.gov/opub/ted/2026/nonfarm-payroll-employment-up-in-3-states-from-march-2025-to-march-2026.htm', org: 'BLS' },
  { label: 'State employment: Virginia −52,200 (May 2025 → May 2026)', href: 'https://www.bls.gov/opub/ted/2026/nonfarm-payroll-employment-increased-in-2-states-from-may-2025-to-may-2026.htm', org: 'BLS' },
  // The two figures the ratio rows rest on. They were both attached to one
  // secondary article, which reported the second study and not the first — so
  // the numerator of the decisive row could not be checked from this list.
  { label: 'Washington MSA lost 100,500 jobs, 54,500 of them federal (May 2025 → May 2026) — the 0.84 ratio', href: 'https://abcnews4.com/news/nation-world/dc-federal-workforce-virginia-maryland-government-jobs-employment-bureau-labor-statistics-trump-administration-layoffs-unemployment-economy-trump-musk-firings-living-trump-president-data-hiring-dmv', org: 'BLS via Sinclair' },
  { label: 'DMV lost 56,000 jobs, 54,000 of them federal — 96% (December 2024 → December 2025); the 4% first-year share', href: 'https://www.brookings.edu/articles/after-the-fork-greater-washington-leads-the-nation-in-regional-job-loss/', org: 'Brookings · Haskins and Loh, 5 March 2026' },
  { label: 'Regional federal employment 375,800 → 312,500, lowest in 30 years', href: 'https://foxbaltimore.com/news/nation-world/dc-federal-workforce-virginia-maryland-government-jobs-employment-bureau-labor-statistics-trump-administration-layoffs-unemployment-economy-trump-musk-firings-living-trump-president-data-hiring-dmv', org: 'BLS via Sinclair' },
  { label: 'State GDP and personal income, Q4 and full-year 2025', href: 'https://www.bea.gov/news/2026/gdp-third-estimate-industries-corporate-profits-state-gdp-and-state-personal-income-4th', org: 'BEA' },
  { label: 'D.C. metro population growth under 1% in 2025; District out-migration 0.6 → 6.0 per 1,000', href: 'https://www.dcpolicycenter.org/publications/chart-of-the-week-metro-population-growth-under-1-percent-in-2025/', org: 'D.C. Policy Center' },
];
