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
  eyebrow: 'Engine comparison',
  asOf: '2026-07-29',
  subtitle: 'One task, submitted verbatim to both engines with the same evidence pack. Repeat-run evaluation — LokaWorld two runs; MiroFish two simulation runs across three report generations, shown separately.',
  prompt: `Vancouver has hosted its seven FIFA World Cup 2026 matches at BC Place, a stadium that already existed — so the public bill is operations, security and transport rather than venue construction. For the City of Vancouver and the Province of British Columbia, both of which have published cost estimates: against a baseline of what Vancouver's economy would have done in 2026 without the matches (report deviations, not levels), quantify (1) genuinely new tax receipts, separating net-new from spending that would have happened anyway; (2) net economic activity retained after displacement and substitution — crowd-out of residents and regular tourists, labour pulled from other projects; (3) the durable versus one-off effect, tournament-quarter versus long-run; (4) jobs, split durable versus temporary; and (5) distribution — which parts of the city capture the gain and who is displaced. As the core conclusion, state how much public money each government committed and whether new public revenue covers it: report the net fiscal position, the coverage ratio (new public revenue ÷ public committed cost) and any payback period. Also state, as a headline output, the probability that new provincial and municipal tax revenue fully covers their committed cost — a single number or a narrow band — and name the decisive driver behind it. Report federal tax receipts separately from provincial and municipal receipts, since only the latter are available to the governments paying the bill. The tournament has already taken place, so where observed data exists, anchor to it and flag explicitly where the model diverges. Cite real sources (Parliamentary Budget Officer, BC government releases, City of Vancouver fiscal reports).`,
};

export const ENGINES = {
  loka:     { key: 'loka',     name: 'LokaWorld', short: 'Loka', note: 'Tavily web retrieval enabled' },
  mirofish: { key: 'mirofish', name: 'MiroFish',  short: 'MiroFish', note: 'No retrieval path; evidence pack supplied' },
};

// Headline cards. `delta` is rendered as the comparative line beneath.
export const HIGHLIGHTS = [
  {
    key: 'coverage', title: 'Task coverage', note: '13 stated deliverables · higher is better',
    loka: { value: 7, of: 13, label: '7 hit · 5 partial · 1 miss' },
    mirofish: { value: 5, of: 13, label: '5 hit · 3 partial · 5 miss' },
  },
  {
    key: 'sources', title: 'Verified sources', note: 'citations that resolve · higher is better',
    loka: { value: 8, of: 8, label: '8 opened and checked' },
    mirofish: { value: 0, of: 8, label: 'no retrieval path' },
  },
  {
    key: 'stability', title: 'Output stability', note: 'headline answer across repeat runs',
    loka: { value: 2, of: 2, label: '2 runs · identical headline answer' },
    mirofish: { value: 0, of: 3, label: '3 runs, 3 different answers' },
  },
  {
    key: 'reliability', title: 'Run reliability', note: 'completed / attempted · higher is better',
    loka: { value: 2, of: 2, label: '2 of 2 completed · 0 failures' },
    mirofish: { value: 2, of: 5, label: '2 of 5 attempts completed' },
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
  loka: 'Misses and partials are real: no headline probability was produced, the jobs split is absent, and the provincial and federal legs are treated qualitatively while the municipal leg is quantified. The narrowing to a municipal question was the engine\'s own — the prompt asked for both levels.',
  mirofish: 'Scored on run 3 (English, language-matched). Runs 1 and 2 each reached 9 hits, including a coverage ratio and a probability band. The regression to 5 is not a different task — it is the same task answered again.',
};

// ── MEASURED ────────────────────────────────────────────────────────────
// better: 'high' | 'low' | null
export const MEASURED = [
  { metric: 'Agent population',       unit: 'agents',   loka: 501,  mirofish: 56,  better: 'high',
    note: 'LokaWorld: user-controlled. MiroFish: derived from graph entities, not exposed.' },
  { metric: 'Simulation rounds',      unit: 'rounds',   loka: 10,   mirofish: 10,  better: null },
  { metric: 'Simulation wall-clock',  unit: 'min',      loka: 40,   mirofish: 1,   better: 'low',
    note: 'Per agent-round: LokaWorld 0.48s, MiroFish 0.11s. MiroFish is roughly four times faster per unit of work while carrying about a ninth of the population — a throughput-for-depth trade, not a win either way.' },
  { metric: 'Agent actions produced', unit: 'actions',  loka: 389,  mirofish: 145, better: 'high' },
  { metric: 'Report sections',        unit: 'sections', loka: 8,    mirofish: 3,   better: null,
    note: 'Not inherently better either way — read alongside Redundancy.' },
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
      evidence: 'Eight citations — Parliamentary Budget Officer filings, BC government cost-projection releases, City of Vancouver fiscal reporting, CBC and Business in Vancouver — were opened and matched to the Vancouver tournament.' },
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
    ask: 'Given a broad prompt, did the engine converge on an answerable question?',
    loka: { verdict: 'pass',
      evidence: 'Narrowed on its own to a decidable question — municipal coverage over a 36-month realisation window across three named instruments — and answered it: 23–32% coverage, CAD 216–260M gap, decisive driver isolated.' },
    mirofish: { verdict: 'fail',
      evidence: 'Answered at the full breadth of the prompt across three levels of government. Every material arithmetic error occurs in the over-extended portions, and by run 3 the quantitative deliverables are absent entirely.' },
  },
  {
    criterion: 'Locating the decisive driver',
    ask: 'Did it name the assumption the answer turns on, and quantify it?',
    loka: { verdict: 'pass',
      evidence: 'Placed the disagreement inside the institution rather than in model noise: City Finance assumes displacement of 8–12%, Audit & Risk Management 18–22%, Revenue Projections 35–45% — "that single unresolved assumption, not model noise, is what makes the coverage estimate a range instead of a number."' },
    mirofish: { verdict: 'partial',
      evidence: 'Run 3 correctly identifies Destination BC\'s "80% of first-time visitors return" assumption as the load-bearing input behind the entire 2027–2031 long-tail projection, and notes the risk is asymmetric. Genuine insight and its strongest passage — but never carried through into a quantified coverage figure.' },
  },
  {
    criterion: 'Calibration honesty',
    ask: 'Is the model\'s own validation status stated plainly?',
    loka: { verdict: 'pass',
      evidence: 'States it directly: "Not externally calibrated: no model output on this run has been checked against a realised observation." Figures are anchored to published projections while the model itself is declared to carry no validated anchor.' },
    mirofish: { verdict: 'fail',
      evidence: 'No calibration or validation statement. The report presents simulated agent speech as sourced real-world testimony, which asserts the opposite of an uncalibrated status.' },
  },
  {
    criterion: 'Redundancy',
    ask: 'Does the report advance, or restate?',
    loka: null,
    mirofish: { verdict: 'fail',
      evidence: 'Run 2: the 91%→75% hotel-occupancy datum appears four times, one restaurant quote three times, one retailer four times. Sections 2 and 3 largely restate section 1 as narrative. Run 3 repeats the same passage verbatim in two sections.' },
  },
];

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
  headline: null,
  pending: true,
  note: 'Held until the LokaWorld column is complete by the same procedure — a second run for reproducibility, and its own failure count and wall-clock recorded. An asymmetric evidence base is the fastest way to lose the argument.',
};
