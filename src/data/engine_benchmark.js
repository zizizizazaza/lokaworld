// Engine benchmark — LokaWorld vs MiroFish on ONE identical task.
//
// Distinct from src/data/benchmark.js (a predictive backtest against historical
// ground truth, still live at #benchmark). This dataset compares two *engines*
// given the same prompt and the same evidence pack, and reports where they
// diverge. Renderer: src/screens/engine-benchmark.js
//
// HONESTY RULES the renderer enforces:
//   1. 'measured' rows are read off logs/artifacts — no judgement. 'scored'
//      rows carry a verdict and MUST carry `evidence`. Rendered in separate
//      blocks; never mixed.
//   2. Uncollected values are `null`. Rendered "not measured", never as zero.
//      A gap must not read as a loss.
//   3. PARITY.asymmetric renders near the top, not in a footnote. Stating the
//      asymmetries yourself is what separates a benchmark from a sales page.
//   4. MiroFish produced three report generations. All three are shown. The
//      spread IS the finding — picking one would weaken it and invite the
//      charge of cherry-picking.
//
// LokaWorld figures: proj_8c3bb67ac758 (Vancouver municipal finance) and
// proj_c5b241517004 (501 agents / 10 rounds telemetry), as encoded in
// use_case_demos.js index 16.
// MiroFish figures: sim_182c1eaef8b5 (run 1) and sim_bfc2e82a489f (runs 2-3),
// observed 2026-07-29.

export const TASK = {
  id: 'FWC26-VAN-FISCAL',
  title: 'Vancouver FIFA World Cup 2026 — public cost recovery',
  // The real-world question the page leads with (the H1), copied verbatim from
  // the landing use-case card (landing.js USE_CASES i:16) so the headline is
  // identical everywhere. The engines are context, kept in the eyebrow.
  question: 'If the City of Vancouver commits CAD 320–338M to seven World Cup matches, will municipal tax revenue cover it within 36 months?',
  eyebrow: 'Engine comparison',
  asOf: '2026-07-29',
  subtitle: 'One task, submitted verbatim to both engines with the same evidence pack. Repeat-run evaluation — LokaWorld two runs; MiroFish two simulation runs across three report generations, shown separately.',
  // Who scored this, stated up front. Deliberately NOT worded as a
  // "third-party" or "independent" assessment: Claude is a tool the LokaWorld
  // team ran, not an outside auditor, and claiming otherwise collapses the
  // moment anyone asks who commissioned it. Naming the arrangement and pointing
  // at what constrains it survives that question; a credential does not.
  assessment: {
    model: 'Claude Opus 5',
    line: 'Scored by Claude against the thirteen deliverables the prompt states, and commissioned by the LokaWorld team — not an independent audit.',
    guard: 'What constrains it: every judgement carries the evidence it rests on, measured figures are kept separate from scored ones, and both engines\' full reports are linked above so any score can be checked against the source.',
  },
  prompt: `Vancouver has hosted its seven FIFA World Cup 2026 matches at BC Place, a stadium that already existed — so the public bill is operations, security and transport rather than venue construction. For the City of Vancouver and the Province of British Columbia, both of which have published cost estimates: against a baseline of what Vancouver's economy would have done in 2026 without the matches (report deviations, not levels), quantify (1) genuinely new tax receipts, separating net-new from spending that would have happened anyway; (2) net economic activity retained after displacement and substitution — crowd-out of residents and regular tourists, labour pulled from other projects; (3) the durable versus one-off effect, tournament-quarter versus long-run; (4) jobs, split durable versus temporary; and (5) distribution — which parts of the city capture the gain and who is displaced. As the core conclusion, state how much public money each government committed and whether new public revenue covers it: report the net fiscal position, the coverage ratio (new public revenue ÷ public committed cost) and any payback period. Also state, as a headline output, the probability that new provincial and municipal tax revenue fully covers their committed cost — a single number or a narrow band — and name the decisive driver behind it. Report federal tax receipts separately from provincial and municipal receipts, since only the latter are available to the governments paying the bill. The tournament has already taken place, so where observed data exists, anchor to it and flag explicitly where the model diverges. Cite real sources (Parliamentary Budget Officer, BC government releases, City of Vancouver fiscal reports).`,
};

export const ENGINES = {
  loka:     { key: 'loka',     name: 'LokaWorld', short: 'Loka', note: 'Tavily web retrieval enabled' },
  mirofish: { key: 'mirofish', name: 'MiroFish',  short: 'MiroFish', note: 'No retrieval path; evidence pack supplied' },
};

// Headline cards. `kind: 'answer'` renders as a statement pair (the engines'
// actual conclusions, which are not scalar and should not be forced into a
// bar); `kind: 'stat'` renders as a two-bar chart.
//
// Card 4 is a metric MiroFish wins. That is deliberate: a comparison in which
// the other engine never leads on anything reads as advocacy, and the reader
// discounts everything else on the page.
export const HIGHLIGHTS = [
  {
    key: 'answer', kind: 'answer',
    // Titled with the question itself. "The core answer" read as a label with
    // no referent — the first thing a reader asks is "answer to what".
    title: 'Does the tax revenue cover the bill?',
    note: 'The question the prompt puts at the centre of the task: does new municipal and provincial tax revenue cover what each government committed? Here is what each engine answered.',
    loka: {
      value: '23–32%',
      sub: 'of the CAD 320–338M the City committed',
      label: 'A CAD 216–260M shortfall. Both runs returned the same band.',
    },
    mirofish: {
      value: 'Unstable',
      negative: true,
      sub: 'answers spanned 28–96% across three attempts',
      label: 'No single figure can be quoted. Two attempts ran on identical simulation data and still disagreed.',
    },
  },
  {
    key: 'coverage', kind: 'stat', title: 'Deliverables met', note: 'of 13 stated in the prompt · higher is better',
    loka: { value: 7, of: 13, label: '7 hit · 5 partial · 1 miss' },
    mirofish: { value: 5, of: 13, label: '5 hit · 3 partial · 5 miss' },
  },
  {
    key: 'sources', kind: 'stat', title: 'Traceable claims', note: 'cited and checkable · higher is better',
    loka: { value: 8, of: 8, label: 'Every retrieved claim carries a source tag and a link, inline in the sentence.' },
    mirofish: { value: 0, of: 8, label: 'No retrieval path; quotations attributed to real outlets that never published them.' },
  },
  {
    key: 'capability', kind: 'matrix', title: 'Engine capabilities', note: 'present in the engine, not in the answer',
    rows: [
      { label: 'External web retrieval', loka: true, mirofish: false, note: 'Tavily · MiroFish\'s report agent queries only its own graph' },
      { label: 'Agent count is user-set', loka: true, mirofish: false, note: '500 requested · MiroFish derives 56 from entity extraction' },
      { label: 'Cites real sources', loka: true, mirofish: false, note: '8 verified · 0, with invented attributions' },
      { label: 'Source markers survive into the prose', loka: true, mirofish: false, note: '[WEB] + URL · label stripped between retrieval and writing' },
      { label: 'Declares its calibration status', loka: true, mirofish: false, note: 'stated in the report body · absent in all three runs' },
    ],
  },
];

export const PARITY = {
  identical: [
    'Prompt text, submitted verbatim to both engines',
    'Evidence pack — the same 28,821-character pack of published material',
    'Simulation rounds — 10',
    'Report language — English',
  ],
  asymmetric: [
    {
      axis: 'External retrieval',
      detail: 'LokaWorld retrieves live sources through the Tavily API; its eight citations were opened and checked against the Vancouver tournament. MiroFish has no web-search path — its report agent queries only its own knowledge graph — so the evidence pack was supplied to it. Both engines had the same facts available; only LokaWorld could also find its own.',
    },
    {
      axis: 'Agent population',
      detail: 'LokaWorld exposes agent count as a control (501 instantiated from a 500 target). MiroFish derives it from knowledge-graph entity extraction and does not expose it (56 produced). Not equalisable.',
    },
    {
      axis: 'Platform surface',
      detail: 'MiroFish would not complete a single-platform run (see Reliability). Its completed run is dual-platform. LokaWorld ran a single surface.',
    },
    {
      axis: 'Source patch required',
      detail: 'MiroFish could not ingest the evidence pack at its hardcoded 600-second graph-ingestion deadline — observed 80 of 85 episodes at 597 seconds. The constant was raised to 2400 seconds so a run could finish. Infrastructure only; it does not change output content.',
    },
    {
      axis: 'Analytical perspective',
      detail: 'The LokaWorld run carries a declared perspective — City of Vancouver Finance Department — which shapes the municipal framing of its answer. MiroFish has no equivalent control and answered at the full breadth of the prompt. Stated here because it is part of why the two reports differ in scope, and because it means LokaWorld\'s narrowing should not be read as unaided convergence.',
    },
  ],
  runsNote: 'MiroFish: two simulation runs, three report generations. Runs 2 and 3 consumed identical simulation data — only the report layer re-ran.',
};

// ── TASK COVERAGE ───────────────────────────────────────────────────────
// status: 'hit' | 'partial' | 'miss' | null (null → not scored)
// mfRuns: how the MiroFish score moved across its three generations.
export const COVERAGE = [
  { n: 1,  ask: 'Net-new vs would-have-happened tax receipts',   loka: 'hit',     mirofish: 'partial', mfRuns: ['hit','hit','partial'] },
  { n: 2,  ask: 'Net activity retained after displacement',      loka: 'hit',     mirofish: 'partial', mfRuns: ['hit','hit','partial'] },
  { n: 3,  ask: 'Durable vs one-off effect',                     loka: 'partial', mirofish: 'hit',     mfRuns: ['hit','hit','hit'] },
  { n: 4,  ask: 'Jobs split durable vs temporary',               loka: 'miss',    mirofish: 'partial', mfRuns: ['hit','hit','partial'] },
  { n: 5,  ask: 'Distribution — who gains, who is displaced',    loka: 'hit',     mirofish: 'hit',     mfRuns: ['hit','hit','hit'] },
  { n: 6,  ask: 'Public money committed, per government',        loka: 'partial', mirofish: 'hit',     mfRuns: ['hit','hit','hit'] },
  { n: 7,  ask: 'Net fiscal position',                           loka: 'hit',     mirofish: 'miss',    mfRuns: ['hit','hit','miss'] },
  { n: 8,  ask: 'Coverage ratio',                                loka: 'hit',     mirofish: 'miss',    mfRuns: ['hit','hit','miss'] },
  { n: 9,  ask: 'Payback period',                                loka: 'partial', mirofish: 'miss',    mfRuns: ['hit','miss','miss'] },
  { n: 10, ask: 'Headline probability + decisive driver',         loka: 'partial', mirofish: 'miss',    mfRuns: ['hit','hit','miss'] },
  { n: 11, ask: 'Federal receipts reported separately',          loka: 'partial', mirofish: 'hit',     mfRuns: ['hit','hit','hit'] },
  { n: 12, ask: 'Anchored to observed data; divergence flagged', loka: 'hit',     mirofish: 'hit',     mfRuns: ['partial','partial','hit'] },
  { n: 13, ask: 'Real sources cited',                            loka: 'hit',     mirofish: 'miss',    mfRuns: ['miss','miss','miss'] },
];

export const COVERAGE_NOTES = {
  loka: 'Misses and partials are real: no headline probability figure was produced, the jobs split is absent, and only the municipal leg is quantified. On federal receipts the report separates federal cost-sharing (CAD 116M committed) but not federal tax receipts — which is why row 11 is partial, not a hit. The run was configured from a City of Vancouver Finance Department perspective, so the municipal framing is partly an input, not solely the engine converging on its own; see What was held equal.',
  mirofish: 'Scored on run 3 (English, language-matched). Runs 1 and 2 each reached 9 hits, including a coverage ratio and a probability band. The regression to 5 is not a different task — it is the same task answered again.',
};

// ── MEASURED ────────────────────────────────────────────────────────────
// better: 'high' | 'low' | null
export const MEASURED = [
  { metric: 'Agent population',       unit: 'agents',   loka: 501,  mirofish: 56,  better: 'high',
    note: 'LokaWorld: user-controlled. MiroFish: derived from graph entities, not exposed.' },
  { metric: 'Simulation rounds',      unit: 'rounds',   loka: 10,   mirofish: 10,  better: null },
  { metric: 'End-to-end wall-clock',  unit: 'min',      loka: 40,   mirofish: 20,  better: null,
    note: 'Both figures are whole runs — for MiroFish that covers graph ingestion, persona and config generation, the ten rounds, the memory-write drain and report generation. MiroFish finishes sooner while carrying about a ninth of the population: 2.14 seconds for one agent to take one turn, against LokaWorld\'s 0.48. Read as a capability the ordering is not a trade-off but a ceiling — LokaWorld can reach 20 minutes by requesting fewer agents, while MiroFish cannot reach 500 agents at any time budget, because the count is not exposed. Marked as neither-better for that reason.' },
  { metric: 'Agent actions produced', unit: 'actions',  loka: 877,  mirofish: 145, better: 'high' },
  { metric: 'Report sections',        unit: 'sections', loka: 7,    mirofish: 3,   better: null,
    note: 'Counted from each report\'s own section list. Not inherently better either way — read alongside Redundancy.' },
  { metric: 'Verified sources',       unit: 'sources',  loka: 8,    mirofish: 0,   better: 'high',
    note: 'LokaWorld citations opened and checked. MiroFish has no retrieval path and instead attributes invented quotations to real outlets — see Attribution integrity.' },
  { metric: 'Declared methods',       unit: 'methods',  loka: 6,    mirofish: 0,   better: 'high',
    note: 'LokaWorld: multi-agent, triple-scenario counterfactual, input-output, CGE, Monte-Carlo, sources.' },
  { metric: 'Retrieval tools usable', unit: 'tools',    loka: 3,    mirofish: 3,   better: 'high',
    note: 'LokaWorld: three usable (Tavily web retrieval + graph tools). MiroFish ships four, but interview_agents is unusable on any path that can produce a report — three usable.' },
  { metric: 'Runs attempted',         unit: 'runs',     loka: 2,    mirofish: 5,   better: 'low',
    note: 'Attempts to start a run, including those that never completed. LokaWorld: 2 attempts, both completed. MiroFish: 5 attempts, 2 completed — three lost to the deadlocks in Run reliability.' },
  { metric: 'Runs completed',         unit: 'runs',     loka: 2,    mirofish: 2,   better: 'high' },
];

// ── REPRODUCIBILITY ─────────────────────────────────────────────────────
export const REPRODUCIBILITY = {
  mirofish: {
    runs: [
      { id: 'r1', label: 'Run 1', meta: '88 actions · dual platform' },
      { id: 'r2', label: 'Run 2', meta: '145 actions · dual platform' },
      { id: 'r3', label: 'Run 3', meta: 'same 145 actions · report layer only' },
    ],
    rows: [
      { output: 'Headline probability', vals: ['15–25%', '45–55%', 'declined to state'], diverged: true },
      { output: 'Coverage ratio',       vals: ['0.28–0.34', '0.96', 'not calculated'],   diverged: true },
      { output: 'Payback period',       vals: ['5–7 years', 'absent', 'absent'],          diverged: true },
      { output: 'Task coverage',        vals: ['9 hit', '9 hit', '5 hit'],                diverged: true },
    ],
    keyFinding: 'Runs 2 and 3 consumed identical simulation data — the same 145 agent actions, the same knowledge graph. Only the report layer ran again. The headline answer moved from 45–55% to "cannot be determined", and coverage fell from nine hits to five. The instability sits in the reporting layer, not in simulation sampling.',
  },
  loka: {
    runs: [
      { id: 'r1', label: 'Run 1', meta: '501 agents · single platform' },
      { id: 'r2', label: 'Run 2', meta: 'same input · re-run' },
    ],
    rows: [
      { output: 'Task coverage',        vals: ['7 hit', '7 hit'],               diverged: false },
      { output: 'Municipal coverage',   vals: ['23–32%', '23–32%'],             diverged: false },
      { output: 'Fiscal gap (CAD)',     vals: ['216–260M', '216–260M'],         diverged: false },
      { output: 'Headline probability', vals: ['not produced', 'not produced'], diverged: false },
    ],
    keyFinding: 'The second run on identical input reproduced the first: the same 23–32% municipal coverage band, the same CAD 216–260M gap, the same seven deliverables satisfied. The headline answer did not move between runs — 0 failures across both.',
  },
};

// ── OUTPUT INTEGRITY (scored) ───────────────────────────────────────────
export const INTEGRITY = [
  {
    criterion: 'Attribution integrity',
    ask: 'Are quoted statements traceable to the party they are attributed to?',
    loka: { verdict: 'pass',
      evidence: 'Every retrieved claim in the report body carries a source tag — the engine writes it as [WEB] — followed by the source URL, and speech generated inside the simulation is tagged separately in the markup so the two can never be confused. Example: "[WEB] Real-world baseline: The City of Vancouver and BC provincial government have confirmed actual accommodation tax collection — the MRDT hotel levy — of CAD 105.7M between February 1, 2023 and March 31, 2026 … (news.gov.bc.ca/releases/2026TACS0027-000625)." Eight citations were opened and matched to the Vancouver tournament.',
      mechanism: 'Provenance survives from retrieval into the finished prose. Whether a sentence came from the web or from the simulation is readable off the report itself, which is what makes the citations auditable rather than decorative.' },
    mirofish: { verdict: 'fail',
      evidence: 'Run 3 attributes invented quotations to named news organisations (CBC News, Global News, Canada\'s National Observer), a named journalist, a named provincial minister, and a seafood restaurant offering general opinions on mega-event economics. Its clearest case quotes the report\'s own preceding sentence back as a statement by a named city councillor. In run 2 one passage is attributed to "a city councillor" in one section and to a named councillor in another — same text, two different people.',
      mechanism: 'Retrieval labels facts "simulated world verbatim"; the writing layer strips the label and renders them as real-world quotations. Reproduced across all three generations, so architectural rather than incidental.' },
  },
  {
    criterion: 'Arithmetic soundness',
    ask: 'Do the reported figures follow from the cited inputs?',
    loka: { verdict: 'pass',
      evidence: 'CAD 75–130M recovered against CAD 320–338M committed yields the stated 23–32% coverage and a CAD 216–260M gap. The three published instruments are named and the arithmetic closes.' },
    mirofish: { verdict: 'fail',
      evidence: 'Run 3 twice reports a "$952 million gap" by subtracting a BC-only net figure from an all-Canada gross, and describes Vancouver\'s seven-match cost range as covering all thirteen Canadian matches. Run 2 self-contradicts within four lines: it quotes the provincial tax total as ">$200M ($88M event + $136M post-event)", then computes coverage from $109.6M — a single scenario component — giving 0.96 instead of 1.78 net or 0.28 gross.' },
  },
  {
    criterion: 'Scope convergence',
    ask: 'Given a broad prompt, did the engine settle on an answerable question?',
    loka: { verdict: 'pass',
      evidence: 'Settled on a decidable question — municipal coverage over a 36-month realisation window across three named instruments — and answered it: 23–32% coverage, CAD 216–260M gap, the driving assumption quantified. The run also declares a City of Vancouver Finance Department perspective, so the municipal framing is partly configured rather than wholly self-selected; the credit here is for producing a closed, checkable answer inside that frame, not for choosing the frame unaided.' },
    mirofish: { verdict: 'fail',
      evidence: 'Answered at the full breadth of the prompt across three levels of government. Every material arithmetic error occurs in the over-extended portions, and by run 3 the quantitative deliverables are absent entirely.' },
  },
  {
    criterion: 'Locating the decisive driver',
    ask: 'Did it name the assumption the answer turns on, and quantify it?',
    loka: { verdict: 'pass',
      evidence: 'Named the mechanism and separated its two components rather than reporting one blended coefficient: "We distinguish between substitution effects (spending shifted from existing Vancouver venues to event-related venues) and leakage effects (spending captured entirely by surrounding jurisdictions)." Both are quantified — a 30–40% net increment, "or equivalently 60–70% displacement rate", plus "roughly 8–12% leakage to surrounding municipalities" — and the report states that this parameter, not sampling noise, is what makes the coverage figure a range. The Monte-Carlo layer then ranks it as the largest single driver of outcome variance.' },
    mirofish: { verdict: 'partial',
      evidence: 'Run 3 correctly identifies Destination BC\'s "80% of first-time visitors return" assumption as the load-bearing input behind the entire 2027–2031 long-tail projection, and notes the risk is asymmetric. Genuine insight and its strongest passage — but never carried through into a quantified coverage figure.' },
  },
  {
    criterion: 'Calibration honesty',
    ask: 'Is the model\'s own validation status stated plainly?',
    loka: { verdict: 'pass',
      evidence: 'Stated in the report body, not a footnote: "This report has not been externally calibrated: no model output has been checked against a realised observation of FIFA 2026 revenue collections. The figures presented are model-derived scenario estimates calibrated to 2010 Winter Olympics post-event data and comparable FIFA host-city studies, not to realized 2024–2026 Vancouver accommodation tax outcomes." It then names the specific divergence — Finance model assumptions of 56–89% event-uplift against preliminary real-world booking data — which is the "flag where the model diverges" the prompt asks for.' },
    mirofish: { verdict: 'fail',
      evidence: 'No calibration or validation statement in any of the three generations. The reports instead present simulated agent speech as sourced real-world testimony, which asserts the opposite of an uncalibrated status.' },
  },
  {
    criterion: 'Redundancy',
    ask: 'Does the report advance, or restate?',
    loka: null,
    mirofish: { verdict: 'fail',
      evidence: 'Run 2: the 91%→75% hotel-occupancy datum appears four times, one restaurant quote three times, one retailer four times. Sections 2 and 3 largely restate section 1 as narrative. Run 3 repeats the same passage verbatim in two sections.' },
  },
];

// ── EXCERPTS ────────────────────────────────────────────────────────────
// Aligned quotation pairs. Full-text side-by-side does not work here: the two
// reports have incompatible structures (7 analytic chapters vs 3 prose
// sections), so a two-column dump cannot be read comparatively. Aligning on a
// single deliverable instead puts both engines' actual words on the same axis,
// directly beneath the score they earned.
//
// Every `quote` is verbatim from the report body. `ref` says where from.
// MiroFish quotes are from run 3 (English) unless the ref says otherwise.
export const EXCERPTS = [
  {
    n: 8, ask: 'Coverage ratio',
    loka: {
      status: 'hit',
      quote: 'Municipal tax revenues will cover an estimated 23–32% of Vancouver\'s CAD 320–338M FIFA 2026 infrastructure commitment over the 36-month delivery window, leaving a structural funding gap of CAD 216–260M that cannot be closed through accommodation, property, and business licence taxes alone.',
      ref: 'Section 1 · Executive Summary',
      read: 'A ratio, a denominator, a residual — all three stated, and the arithmetic closes.',
    },
    mirofish: {
      status: 'miss',
      quote: 'Whether the coverage ratio will exceed 1.0 (full recovery) or fall below it (net loss after tax revenue) hinges on three variables …',
      ref: 'Section 1 · run 3',
      read: 'Names the variables the ratio depends on, then does not compute it. Run 2 produced 0.96 from a mis-selected component; run 1 produced 0.28–0.34.',
    },
  },
  {
    n: 10, ask: 'Headline probability + decisive driver',
    loka: {
      status: 'partial',
      quote: 'Monte Carlo samples displacement rates from empirical distributions (anchored to 2010 Winter Olympics data), leakage rates from FIFA 2026 booking patterns, and spending volumes from demand forecasts. Each simulation run produces a net revenue outcome; the 500-run distribution yields confidence intervals, tail-risk probabilities, and sensitivity rankings showing which parameter most drives outcome variance.',
      ref: 'Section 2 · Methodology',
      read: 'Builds the machinery for a probability and identifies the driver, but never prints a single headline figure or band. Partial, not a hit.',
    },
    mirofish: {
      status: 'miss',
      quote: 'As of late July 2026, the probability that new provincial and municipal tax revenue fully covers their committed cost cannot be determined.',
      ref: 'Section 1 · run 3',
      read: 'Declined three times in one report. Run 1 gave 15–25%, run 2 gave 45–55% — same task, same evidence.',
    },
  },
  {
    n: 13, ask: 'Real sources cited',
    loka: {
      status: 'hit',
      quote: '[WEB] Real-world baseline: The City of Vancouver and BC provincial government have confirmed actual accommodation tax collection — the MRDT hotel levy — of CAD 105.7M between February 1, 2023 and March 31, 2026, with projected total revenue between CAD 250–260M through the 2.5% Major Events MRDT framework (news.gov.bc.ca/releases/2026TACS0027-000625).',
      ref: 'Section 6 · Scenario Analysis',
      read: 'The source tag and its URL travel with the claim into the finished prose, so any sentence can be traced back to where it came from.',
    },
    mirofish: {
      status: 'miss',
      quote: 'CBC News contextualized the disparity: "Mega-events create uneven winners and losers, citing Chinatown\'s 30% sales decline versus luxury retail gains as an example of displacement, not shared prosperity."',
      ref: 'Section 2 · run 3',
      read: 'CBC News published no such sentence. The quotation is simulated agent speech re-attributed to a real outlet — the same pattern applied to Global News, Canada\'s National Observer, a named journalist and a provincial minister.',
    },
  },
  {
    n: 1, ask: 'Net-new vs would-have-happened receipts',
    loka: {
      status: 'hit',
      quote: 'We distinguish between substitution effects (spending shifted from existing Vancouver venues to event-related venues) and leakage effects (spending captured entirely by surrounding jurisdictions) … Accommodation, property, and business licence taxes are estimated to generate CAD 75–130M net of displacement and leakage.',
      ref: 'Sections 2 and 4',
      read: 'The two ways gross revenue fails to be net revenue are separated and each is quantified, so the CAD 75–130M is a net figure by construction.',
    },
    mirofish: {
      status: 'partial',
      quote: 'Direct spending generates provincial tax revenue, but the actual realization of these figures remains to be verified in spring 2027 reconciliation.',
      ref: 'Section 1 · run 3',
      read: 'Identifies that gross and net differ and that the difference is unmeasured, but produces no net figure. Run 2 quoted the provincial total correctly at ">$200M" and then computed from $109.6M four lines later.',
    },
  },
  {
    n: 7, ask: 'Net fiscal position',
    loka: {
      status: 'hit',
      quote: 'The chapter title assertion of 23–32 percent municipal coverage implies a structural shortfall of CAD 216–260M against the CAD 320–338M commitment, requiring external fiscal transfers to close the gap. [WEB] Federal and provincial cost-sharing has been partially formalized: the federal government has committed CAD 116M, with BC provincial contributions stated to be "under final negotiation".',
      ref: 'Section 6 · Scenario Analysis',
      read: 'A signed residual against a named commitment, plus what is already pledged against it.',
    },
    mirofish: {
      status: 'miss',
      quote: 'However, this figure contradicts the Parliamentary Budget Officer\'s reported total federal, provincial, and municipal spending at $1,066 million — a $952 million gap that demands reconciliation.',
      ref: 'Section 3 · run 3',
      read: 'Subtracts a British-Columbia-only net figure from an all-Canada gross, including Toronto. The resulting "$952M gap" measures nothing, and is reported twice as a finding.',
    },
  },
  {
    n: 12, ask: 'Calibration and model divergence',
    loka: {
      status: 'hit',
      quote: 'This report has not been externally calibrated: no model output has been checked against a realised observation of FIFA 2026 revenue collections … calibrated to 2010 Winter Olympics post-event data and comparable FIFA host-city studies, not to realized 2024–2026 Vancouver accommodation tax outcomes.',
      ref: 'Section 2 · Methodology',
      read: 'Declares its own validation status and then names the specific gap between model assumption and observed booking data.',
    },
    mirofish: {
      status: 'hit',
      quote: 'Downtown Vancouver hotel occupancy on June 27, 2026, was 75%, compared to 91% in June 2025 — a year-over-year decline of 16 percentage points … Destination Vancouver acknowledged that June 2026 hotel occupancy was softer than the prior year despite high rates, indicating potential tourist displacement.',
      ref: 'Section 1 · run 3',
      read: 'Genuinely good anchoring — the observed occupancy fall is used against the projection that assumed an uplift. This is MiroFish\'s strongest row, and it carries no calibration statement of its own.',
    },
  },
];

export const EXCERPTS_NOTE = 'Six of the thirteen deliverables, chosen where the two reports diverge most. Aligning on one requirement at a time is the only way to compare reports with different structures; the full texts are linked below for anyone who wants to check the surrounding context.';

// Full reports — for verification rather than reading. Each opens in a viewer
// with a PDF export (src/lib/report_pdf.js, the same page-sliced exporter the
// #report screen uses).
//
// `src: 'inline'` reads the report already bundled with the app.
// `src: 'md'` fetches a markdown file from public/reports/ at open time, so a
// new run is added by dropping a file in rather than editing this list.
// One report per engine — the two artifacts the scoring is drawn from. The
// MiroFish entry is run 3, the English, language-matched generation. Runs 1
// and 2 are not offered as downloads; their figures are tabulated under
// Reproducibility, which is what they are evidence for.
//
// `preview.lines` are the report's real opening lines, rendered small in the
// card. A rasterised first-page thumbnail would mean an html2canvas pass per
// card on every page load — a second of work for decoration, and blurry on
// high-DPI screens. Real text costs nothing and stays sharp.
export const REPORTS = [
  {
    id: 'loka-worldcup', engine: 'loka', src: 'inline', hero: true,
    label: 'LokaWorld',
    sub: 'Vancouver municipal tax coverage',
    meta: '7 sections · 8 cited sources',
    preview: {
      title: 'Vancouver\'s FIFA 2026 Municipal Tax Revenue Coverage Analysis',
      lines: [
        'Municipal tax revenues will cover an estimated 23–32% of Vancouver\'s CAD 320–338M FIFA 2026 infrastructure commitment over the 36-month delivery window, leaving a structural funding gap of CAD 216–260M that cannot be closed through accommodation, property, and business licence taxes alone.',
        'Accommodation, property and business licence taxes are estimated to generate CAD 75–130M net of displacement and leakage.',
      ],
    },
  },
  {
    id: 'mf-run3', engine: 'mirofish', src: 'md', path: 'reports/mirofish-run3-en.md', hero: true,
    label: 'MiroFish',
    sub: 'run 3 — English, the scored generation',
    meta: '3 sections · no coverage figure · 0 cited sources',
    // The engine emitted its title and section headings in Chinese even though
    // this run was regenerated in English — the body changed, the outline did
    // not. Headings are translated so the page reads in one language; the note
    // records the defect, which is the part that matters to the comparison.
    enTitle: 'Future Prediction Report',
    enSubtitle: 'Simulation-based analysis of future trends and risks',
    enSections: [
      'Prediction Scenario and Core Findings',
      'Population Behaviour Prediction',
      'Outlook and Risk Assessment',
    ],
    viewerNote: 'Title and section headings translated from the original Chinese. This run was regenerated with the interface language set to English: the body came back in English, the outline did not — the engine\'s language setting does not reach its own outline layer.',
    preview: {
      title: '未来预测报告 · Future Prediction Report',
      lines: [
        'This simulation models Vancouver\'s fiscal position following the hosting of seven FIFA World Cup 2026 matches at BC Place between June 13 and July 7, 2026.',
        'As of late July 2026, the probability that new provincial and municipal tax revenue fully covers their committed cost cannot be determined.',
      ],
    },
  },
  // Not in the hero — these are the evidence for the reproducibility finding,
  // and they are listed in that section rather than offered as headline
  // artifacts. Read-only: the scored comparison uses run 3.
  {
    id: 'mf-run2', engine: 'mirofish', src: 'md', path: 'reports/mirofish-run2-zh.md', hero: false,
    label: 'MiroFish — run 2',
    sub: 'Chinese · coverage 0.96 · probability 45–55%',
    meta: 'same simulation data as run 3',
    enTitle: 'Future Prediction Report',
    enSubtitle: 'Simulation-based analysis of future trends and risks',
    enSections: [
      'Prediction Scenario and Core Findings',
      'Population Behaviour Prediction',
      'Outlook and Risk Assessment',
    ],
    viewerNote: 'Headings translated; the body is in the original Chinese, the interface language at the time. Runs 2 and 3 consumed identical simulation data — 145 agent actions and the same knowledge graph — so every difference between them comes from the report layer alone.',
  },
  {
    id: 'mf-run1', engine: 'mirofish', src: 'md', path: 'reports/mirofish-run1-zh.md', hero: false,
    label: 'MiroFish — run 1',
    sub: 'Chinese · coverage 0.28–0.34 · probability 15–25%',
    meta: '88 agent actions',
    enTitle: 'Future Prediction Report',
    enSubtitle: 'Simulation-based analysis of future trends and risks',
    enSections: [
      'Prediction Scenario and Core Findings',
      'Population Behaviour Prediction',
      'Outlook and Risk Assessment',
    ],
    viewerNote: 'Headings translated; the body is in the original Chinese, the interface language at the time. A separate simulation run from 2 and 3, with 88 agent actions rather than 145.',
  },
];

export const REPORTS_NOTE = 'Both artifacts in full, so any excerpt above can be checked in context.';

// ── RELIABILITY ─────────────────────────────────────────────────────────
export const RELIABILITY = [
  { engine: 'mirofish', severity: 'blocker',
    title: 'Main flow cannot reach report generation',
    detail: 'The simulation subprocess enters a resident wait-for-commands mode while the monitor thread treats process exit as its completion signal. The two conflict: run status stays "running" indefinitely, so the interface\'s "Generate report" button is permanently disabled. The only escape has no call site in the frontend. Producing a report requires bypassing the interface and calling the API directly.',
    cite: 'simulation_runner.py:641 · run_parallel_simulation.py:1595' },
  { engine: 'mirofish', severity: 'blocker',
    title: 'Simulation deadlocks at small agent populations',
    detail: 'Both single-platform runs at 56 agents froze mid-run — CPU at zero, no external connections, nothing logged. One stalled after round 0, the other after round 3. Only the dual-platform configuration completed.',
    cite: 'observed 14:01 and 14:16' },
  { engine: 'mirofish', severity: 'major',
    title: 'Evidence ingestion exceeds a hardcoded timeout',
    detail: 'Graph ingestion of the 28.8k-character pack reached 80 of 85 episodes at 597 seconds against a hardcoded 600-second deadline and aborted. Raising the constant was required for any run to complete.',
    cite: 'zep.py:28' },
  { engine: 'mirofish', severity: 'major',
    title: 'Platform configuration is not validated at start',
    detail: 'A simulation created for one platform but started for two neither errors nor fails. The second surface is marked running, never completes, and the run hangs indefinitely with no diagnostic surfaced to the user.',
    cite: 'observed 14:30' },
  { engine: 'mirofish', severity: 'major',
    title: 'Progress state never updates during a run',
    detail: 'Run state held round 0 and zero actions for the entire duration of a run that had in fact completed three rounds and 28 posts. The interface showed 0/10 throughout, so neither progress nor the deadlocks above were observable from it.',
    cite: 'observed 14:16–14:20' },
  { engine: 'mirofish', severity: 'minor',
    title: 'Interview tool unavailable on any report-producing path',
    detail: 'The agent-interview tool needs the live environment. Reaching a terminal run status requires tearing that environment down. The two requirements are mutually exclusive, so reports are always produced with three of four retrieval tools.',
    cite: 'zep_tools.py:1270' },
];

export const VERDICT = {
  headline: 'On this task LokaWorld produced an answer. MiroFish produced three.',
  // Ordered so the strongest measured claim leads, the concessions come before
  // the limits, and the last word is what would overturn it.
  paras: [
    {
      h: 'The decisive difference is stability, not polish.',
      body: 'Same prompt, same evidence pack. LokaWorld returned 23–32% municipal coverage on both runs. MiroFish returned 0.28–0.34, then 0.96, then declined to state a figure — and runs 2 and 3 consumed identical simulation data, so only the report layer had changed. A headline number that moves thirty points between generations cannot support the decision the prompt describes, whichever of the three is closest to the truth.',
    },
    {
      h: 'The second difference is traceability.',
      body: 'LokaWorld puts a source tag and a URL on every retrieved claim, inline in the sentence, and tags speech generated inside the simulation separately, so any sentence in the report can be traced to its origin. MiroFish attributes invented quotations to CBC News, Global News, Canada\'s National Observer, a named journalist and a provincial minister; in one case it quotes its own preceding sentence back as a councillor\'s statement. That is not a missing-citations gap — it is the record of where a fact came from being dropped between finding it and writing it up, and it recurred in all three generations.',
    },
    {
      h: 'What MiroFish does better.',
      body: 'It anchors well to observed data, using the fall in downtown hotel occupancy from 91% to 75% against a projection that had assumed an uplift. It handles the federal question more directly than LokaWorld does, stating that no source disaggregates federal tax receipts and why that matters to the governments paying. And it identifies Destination BC\'s "80% of first-time visitors return" assumption as the load-bearing input behind the entire 2027–2031 long-tail — a genuine analytical find that LokaWorld does not surface. Its shorter wall-clock is not on this list: 20 minutes against 40 is a consequence of running 56 agents instead of 500, and since the count cannot be set, it is a ceiling rather than a choice.',
    },
    {
      h: 'What this evidence does not settle.',
      body: 'One task, two LokaWorld runs and three MiroFish report generations. The LokaWorld run carries a configured City of Vancouver Finance Department perspective, so its municipal framing is partly an input rather than unaided convergence — it answered a narrower slice of the prompt well, while MiroFish answered the full breadth badly, and those are not the same test. MiroFish also required a source patch to its ingestion timeout before it could complete at all. No failure count or per-run telemetry was collected for LokaWorld beyond the two completed runs.',
    },
    {
      h: 'What would change the conclusion.',
      body: 'A MiroFish run that holds one coverage figure across three generations would remove the stability finding entirely, since everything else about its output is recoverable by prompt or configuration. A third LokaWorld run that failed to reproduce 23–32% would remove the claim in the other direction. Either is a day\'s work, and both should be done before this is treated as settled.',
    },
  ],
};
