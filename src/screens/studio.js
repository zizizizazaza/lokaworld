// Studio screen — the new "one persistent session" interaction.
//
// Replaces the linear Scenario → Simulation → Report walk with a single
// two-pane surface: a conversation thread on the LEFT drives a workbench
// on the RIGHT that continuously morphs through three phases —
//   scenario   → capture role + scenario, show a placeholder canvas
//   simulating → live agent instantiation + progress
//   report     → KPIs, chart, adjustable assumptions
//
// Everything here is a FRONT-END PROTOTYPE running on fake data. There is
// no backend call — the "re-simulation" is a scripted animation. The goal
// is to let us feel the interaction before wiring it to the real workflow.
//
// Three ideas this prototype demonstrates:
//   1. Role/perspective — the system asks "individual vs organization",
//      then the report can be re-framed per stakeholder lens INSTANTLY
//      (same simulation, different narration), no re-run.
//   2. Continuous engage — the chat composer is always live; you can ask
//      follow-ups or inject events at any time.
//   3. Post-report adjustment — assumption sliders + follow-ups trigger an
//      "updated" re-sim that mutates the numbers with a visible delta.

const NS = 'st';

// ── Perspective lenses ────────────────────────────────────────────────
// Same underlying simulation, re-narrated per stakeholder. Switching lens
// is instant (no re-run) — this is the cheap, high-value differentiator.
const LENSES = {
  investor: {
    label: 'Investor',
    role: 'individual',
    headline: 'Where the money moves',
    insight: 'Early licensed issuers capture ~60% of settlement flow. Being late is the real risk, not the policy itself.',
    kpis: [
      { k: 'Fintech job growth', base: 18, unit: '%', pre: '+', d: 'vs. no policy', tone: 'success' },
      { k: 'Licensed issuers', base: 9, unit: '', pre: '', d: 'by year 3', tone: 'muted' },
      { k: 'Your drawdown risk', base: 0, unit: '', pre: '', d: 'concentration exposure', tone: 'warning', text: 'Med' },
    ],
  },
  policymaker: {
    label: 'Policymaker',
    role: 'organization',
    headline: 'Jobs, tax base, systemic risk',
    insight: 'Net positive for employment and fintech tax receipts, but reserve quality across issuers is uneven — supervision cost rises with issuer count.',
    kpis: [
      { k: 'Net new jobs', base: 24, unit: 'k', pre: '+', d: 'direct + indirect', tone: 'success' },
      { k: 'Fintech tax base', base: 12, unit: '%', pre: '+', d: 'over horizon', tone: 'success' },
      { k: 'Systemic risk', base: 0, unit: '', pre: '', d: 'reserve-quality spread', tone: 'warning', text: 'Watch' },
    ],
  },
  citizen: {
    label: 'Citizen',
    role: 'individual',
    headline: 'Your savings, prices, and jobs',
    insight: 'Cheaper cross-border remittances and more fintech hiring. Deposit safety depends on which issuer you hold — stick to fully-reserved ones.',
    kpis: [
      { k: 'Remittance cost', base: 22, unit: '%', pre: '−', d: 'lower fees', tone: 'success' },
      { k: 'Local fintech hiring', base: 18, unit: '%', pre: '+', d: 'more openings', tone: 'success' },
      { k: 'Deposit safety', base: 0, unit: '', pre: '', d: 'varies by issuer', tone: 'warning', text: 'Mixed' },
    ],
  },
};

// The simulation pipeline. Shown as a "queued" preview in the scenario
// phase (so the workbench is never a dead placeholder — you see what's
// about to happen), and later drives the live Simulating stages. Mirrors
// the real backend pipeline (ontology → GraphRAG → agents → run → synth).
// Mirrors the REAL backend pipeline (backend/app/services/pipeline_runner.py
// STAGE_RANGES + workflow_nodes.py handlers): 7 sequential stages, real slugs.
const STAGES = [
  { slug: 'expansion', name: 'Stakeholder expansion', out: 'LLM expands affected stakeholders across demographic, firm & institutional axes' },
  { slug: 'ontology', name: 'Ontology generation', out: 'Derive the entity types and relation types' },
  { slug: 'graph', name: 'Graph construction', out: 'Assemble the Zep knowledge graph from the ontology' },
  { slug: 'entities', name: 'Entity extraction', out: 'Extract and enrich entity nodes and their edges' },
  { slug: 'simulation_prepare', name: 'Profile generation', out: 'Instantiate agents with personas, goals and interests' },
  { slug: 'simulation_run', name: 'Simulation run', out: 'OASIS multi-round agent interactions' },
  { slug: 'report', name: 'Report generation', out: 'ReportAgent synthesizes the 6-section report' },
];

const STARTERS = [
  "Predict the impact of Hong Kong's stablecoin ordinance",
  'Model a 50bp Fed cut on Asian capital flows',
  "Taylor Swift's Eras Tour on Singapore's GDP",
];

// The old Scenario page's config fields — now collected conversationally
// (focus areas) or left as adjustable defaults, then all surfaced together
// in the workbench's review card for a final confirm before running.
const FOCUS_OPTIONS = [
  { label: 'Economic impact', val: 'economic' },
  { label: 'Risk & resilience', val: 'risk' },
  { label: 'Strategy & decisions', val: 'strategy' },
  { label: 'Social & distribution', val: 'social' },
  { label: 'Markets & capital', val: 'markets' },
  { label: 'Stakeholder behavior', val: 'stakeholders' },
  { label: 'Policy & regulation', val: 'policy' },
];
const FOCUS_LABELS = Object.fromEntries(FOCUS_OPTIONS.map((o) => [o.val, o.label]));
const HORIZON_OPTIONS = [
  ['1w', '1 week'], ['2w', '2 weeks'], ['4w', '4 weeks'], ['12w', '12 weeks · quarter'], ['52w', '52 weeks · annual'],
];
const CONFIDENCE_OPTIONS = ['80', '90', '95', '99'];
const MODEL_OPTIONS = [
  ['io', 'Input-Output'], ['cge', 'CGE'], ['mc', 'Monte Carlo'], ['dsge', 'DSGE'], ['var', 'VAR / Bayesian'],
];

// The real ReportAgent 6-section template (backend report_agent.py:2203).
// The Scenario Analysis section's shape is driven by scenario_mode.
const REPORT_SECTIONS = [
  { n: '01', title: 'Executive Summary', role: 'strategist' },
  { n: '02', title: 'Situation Assessment', role: 'analyst' },
  { n: '03', title: 'Core Findings', role: 'analyst' },
  { n: '04', title: 'Scenario Analysis', role: 'strategist' },
  { n: '05', title: 'Risk Register', role: 'risk officer' },
  { n: '06', title: 'Recommendations', role: 'strategist' },
];
const SCENARIO_MODE_LABEL = {
  single: 'most-likely path',
  dual: 'optimistic + pessimistic',
  triple: 'Bull / Base / Bear',
};

// Knowledge-graph forming moment (stages 1–2) — reuses the REAL production
// 3D graph renderer (kg-3d.js's mount3DGraph, the same engine agents.js
// uses) so this prototype's "building the world model" beat has the same
// visual fidelity as the live product, instead of a from-scratch mock-up.
// The node data itself IS mocked (generic typed placeholders, not tied to
// the real scenario) — this is a front-end prototype, no backend call.
const KG_LEGEND = [
  ['Person', '#F38BA8'], ['Company', '#89B4FA'], ['Entity', '#A6E3A1'],
  ['GovAgency', '#CBA6F7'], ['MediaOutlet', '#F9E2AF'],
];
const KG_NODE_COUNT = 30;
function mockKGData() {
  const types = KG_LEGEND.map(([t]) => t);
  const n = KG_NODE_COUNT;
  const nodes = Array.from({ length: n }, (_, i) => ({
    id: `n${i}`,
    label: `${types[i % types.length]} ${Math.floor(i / types.length) + 1}`,
    type: types[i % types.length],
    size: 8 + ((i * 7) % 5) * 2,
  }));
  // Denser web than a bare tree so it reads as an interconnected causal
  // graph: every node links to an earlier one, plus extra cross-links.
  const edges = [];
  for (let i = 1; i < n; i++) {
    edges.push({ from: nodes[i].id, to: nodes[Math.floor(Math.random() * i)].id });
    if (i > 3) edges.push({ from: nodes[i].id, to: nodes[Math.floor(Math.random() * i)].id });
    if (i % 4 === 0 && i > 5) edges.push({ from: nodes[i].id, to: nodes[Math.floor(Math.random() * i)].id });
  }
  return { nodes, edges };
}

// Mock agent personas surfaced as cards during Profile Generation (stage 4a),
// mirroring the real backend's `agent_spawned` events (name, handle, persona,
// interests). mirofish-style: they stream in one at a time.
const MOCK_AGENTS = [
  { name: 'Household_112', handle: '@retail_saver', role: 'Retail saver', desc: 'A middle-income household weighing cross-border remittance costs against deposit safety.', tags: ['remittance', 'savings', 'risk-averse'] },
  { name: 'Fintech_083', handle: '@stablecoin_co', role: 'Fintech issuer', desc: 'An early issuer racing to capture settlement share before incumbents react.', tags: ['issuance', 'growth', 'first-mover'] },
  { name: 'Bank_037', handle: '@tier1_bank', role: 'Commercial bank', desc: 'A licensed bank re-pricing settlement flows and reserve requirements under the policy.', tags: ['settlement', 'compliance', 'liquidity'] },
  { name: 'Regulator_010', handle: '@policy_desk', role: 'Regulator', desc: 'A supervisor balancing innovation against systemic and reserve-quality risk.', tags: ['supervision', 'systemic-risk', 'policy'] },
  { name: 'Exchange_056', handle: '@spot_venue', role: 'Exchange operator', desc: 'A trading venue routing volume as on- and off-ramp demand shifts.', tags: ['liquidity', 'volume', 'on-ramp'] },
  { name: 'Merchant_085', handle: '@sme_shop', role: 'SME merchant', desc: 'A small merchant deciding whether to accept stablecoin payments for lower fees.', tags: ['payments', 'fees', 'adoption'] },
];

export function createStudio(onExit) {
  const el = document.createElement('div');
  el.className = 'screen flow-screen flow-screen--studio';
  el.id = 'screen-studio';

  _injectStyles();

  // ── State ────────────────────────────────────────────────────────────
  const state = {
    phase: 'scenario',            // scenario | simulating | report
    role: null,                   // individual | organization
    lens: 'investor',             // active perspective in report
    scenario: '',
    analysisFocus: [],            // collected conversationally, shown in the review card
    ready: false,                 // true once the chat Q&A is done — workbench swaps to the review/confirm card
    config: { horizon: '4w', confidence: 80, rounds: 10, agents: 100, mode: 'dual', models: ['io', 'cge', 'mc'] },
    assumptions: { horizon: 3, delay: 0 },
    resimSeed: 0,                 // bumps on each re-sim to vary numbers
    stageIdx: 0,                  // 0..5 — how many pipeline STAGES are complete
    // Once a run starts the workbench splits into three switchable tabs
    // (process / graph / report). simStarted gates the tab bar; the run
    // auto-advances the active tab, but the user can click freely too.
    simStarted: false,
    tab: 'process',               // process | graph | report
    simProgress: 0,               // 0..1 — agent-instantiation animation position (survives tab switches)
    simLog: [],                   // process-tab log lines accumulated so far
    procStep: 0,                  // 0..PROCESS_STEPS.length — completed causal-graph build sub-steps
    procBuilding: false,          // true while the graph builds (shows the live ticker)
    procStartMs: 0,               // build start timestamp for the elapsed ticker
    agentCards: 0,                // how many agent-persona cards have streamed in (stage 4a)
  };

  el.innerHTML = `
    <button class="${NS}-back" id="${NS}-back" aria-label="Back to home"><i>←</i></button>

    <div class="${NS}-body">
      <!-- LEFT: conversation -->
      <aside class="${NS}-chat">
        <div class="${NS}-thread" id="${NS}-thread"></div>
        <div class="${NS}-ask-slot" id="${NS}-ask"></div>
        <div class="${NS}-composer">
          <textarea id="${NS}-input" rows="1" placeholder="Ask, adjust, or inject an event…"></textarea>
          <button id="${NS}-send" aria-label="Send"><i>↑</i></button>
        </div>
      </aside>

      <!-- RIGHT: workbench -->
      <section class="${NS}-work" id="${NS}-work"></section>
    </div>
  `;

  const thread = el.querySelector(`#${NS}-thread`);
  const work = el.querySelector(`#${NS}-work`);
  const askSlot = el.querySelector(`#${NS}-ask`);
  const input = el.querySelector(`#${NS}-input`);
  const sendBtn = el.querySelector(`#${NS}-send`);

  // ── Chat helpers ───────────────────────────────────────────────────
  function bubble(kind, html) {
    const row = document.createElement('div');
    row.className = `${NS}-msg ${NS}-msg--${kind}`;
    if (kind === 'sys') {
      row.innerHTML = `<div class="${NS}-txt">${html}</div>`;
    } else {
      row.innerHTML = `<div class="${NS}-txt">${html}</div>`;
    }
    thread.appendChild(row);
    thread.scrollTop = thread.scrollHeight;
    return row;
  }

  // An "ask" card anchored above the composer — question header + options
  // live together in one self-contained card (not a bubble + loose pills).
  // Single-select: pill-row options, click resolves immediately.
  // Multi-select: checkbox rows + a bottom bar ("N selected" · Skip · →).
  // Both support a Skip, which resolves with a sensible default so the flow
  // never stalls. Free-typed input (via `.settle`, see submitInput) also
  // resolves whichever card is open.
  function askForm(question, options, { multi = false, chips = false } = {}) {
    bubble('sys', question);
    askSlot.innerHTML = `
      <div class="${NS}-ask">
        <div class="${NS}-ask-q">${question}</div>
        <div class="${NS}-ask-opts${multi ? ` ${NS}-ask-opts--multi` : ''}${chips ? ` ${NS}-ask-opts--chips` : ''}">
          ${options.map((o, i) => `
            <button type="button" class="${NS}-ask-opt" data-i="${i}">
              ${chips ? '' : `<span class="${multi ? `${NS}-ask-box` : `${NS}-ask-radio`}"></span>`}
              ${o.icon ? `<span class="${NS}-ask-ico">${o.icon}</span>` : ''}
              <span>${_esc(o.label)}</span>
            </button>`).join('')}
        </div>
        ${chips ? `<div class="${NS}-ask-hint">or type your own below ↓</div>` : ''}
        ${multi ? `
          <div class="${NS}-ask-bar">
            <span class="${NS}-ask-count" id="${NS}-ask-count">0 selected</span>
            <span class="${NS}-ask-bar-btns">
              <button type="button" class="${NS}-ask-skip">Skip</button>
              <button type="button" class="${NS}-ask-go" disabled aria-label="Confirm">→</button>
            </span>
          </div>` : ''}
      </div>`;

    const card = askSlot.firstElementChild;
    const optEls = [...card.querySelectorAll(`.${NS}-ask-opt`)];
    const goBtn = card.querySelector(`.${NS}-ask-go`);
    const skipBtn = card.querySelector(`.${NS}-ask-skip`);
    const countEl = card.querySelector(`.${NS}-ask-count`);
    const chosenSet = new Set();

    let settled = false, resolveFn = () => {};
    const promise = new Promise((res) => { resolveFn = res; });

    function finish(list) {
      if (settled) return;
      settled = true;
      askSlot.innerHTML = '';
      bubble('user', list.length ? _esc(list.map((c) => c.label).join(', ')) : 'Skip');
      resolveFn(multi ? list : list[0]);
    }

    optEls.forEach((btn, i) => {
      btn.addEventListener('click', () => {
        if (settled) return;
        if (!multi) { finish([options[i]]); return; }
        btn.classList.toggle('is-on');
        if (chosenSet.has(i)) chosenSet.delete(i); else chosenSet.add(i);
        if (goBtn) goBtn.disabled = chosenSet.size === 0;
        if (countEl) countEl.textContent = `${chosenSet.size} selected`;
      });
    });
    if (goBtn) {
      goBtn.addEventListener('click', () => {
        finish([...chosenSet].sort((a, b) => a - b).map((i) => options[i]));
      });
    }
    if (skipBtn) skipBtn.addEventListener('click', () => finish([]));

    return { promise, settle: (chosen) => finish([chosen]) };
  }

  function setPhase(p) {
    state.phase = p;
    renderWork();
  }

  // ── Conversation flow ────────────────────────────────────────────────
  // `openForm` tracks whichever ask-card is currently unanswered, so free
  // text typed into the composer can settle it too (see submitInput).
  let openForm = null;

  // Order matters here per the redesign: lead with the open scenario ask
  // (the user describes what they want, in their own words) — only THEN
  // does the assistant ask the config questions (role, focus areas), each
  // via an anchored ask-card. Once answered, the workbench swaps from the
  // empty state to a review/confirm card (the old Scenario page's fields),
  // and running is a deliberate click, not implicit on the last answer.
  function start() {
    thread.innerHTML = '';
    askSlot.innerHTML = '';
    el.classList.remove(`${NS}-running`); // ensure composer is visible on (re)entry
    procCard1El = null; procCard2El = null;
    state.ready = false;
    state.simStarted = false;
    state.tab = 'graph';
    state.simProgress = 0;
    state.simLog = [];
    state.stageIdx = 0;
    state.procStep = 0;
    state.procBuilding = false;
    state.agentCards = 0;
    state.role = null;
    state.scenario = '';
    state.analysisFocus = [];
    openForm = null;
    // Scenario is FREE TEXT, asked conversationally — no pop-up card. The user
    // just types their scenario into the composer (handled in submitInput).
    bubble('sys', "What would you like to simulate? Describe a real-world scenario, policy, or event in your own words — e.g. “Predict the impact of Hong Kong's stablecoin ordinance.”");
    setPhase('scenario');
  }

  function onScenarioText(text) {
    state.scenario = text;
    bubble('sys', "Got it. A couple of quick questions before I build the plan — <strong>who's asking?</strong>");
    const form = askForm("Who's asking?", [
      { label: 'An individual', val: 'individual', icon: '👤' },
      { label: 'An organization', val: 'organization', icon: '🏛' },
    ]);
    openForm = form;
    form.promise.then((chosen) => { openForm = null; onRole(chosen.val); });
  }

  function onRole(val) {
    state.role = val;
    // Default lens follows role — still drives report framing even
    // without a manual switcher UI.
    state.lens = val === 'organization' ? 'policymaker' : 'investor';
    const form = askForm('Which angles should this analysis focus on? Pick one or more.', FOCUS_OPTIONS, { multi: true });
    openForm = form;
    form.promise.then((chosen) => { openForm = null; onFocus(chosen); });
  }

  function onFocus(chosenList) {
    state.analysisFocus = chosenList.map((c) => c.val);
    bubble('sys', 'Configuration ready — review it below, then run the simulation whenever you are.');
    state.ready = true;
    showReviewForm();   // the review/confirm form lives above the composer, not in the right panel
  }

  // Render the "Ready to run" review form into the anchored ask-slot (left,
  // above the composer) — same place the question cards appear.
  function showReviewForm() {
    askSlot.innerHTML = `<div class="${NS}-ask ${NS}-ask--review">${reviewHtml()}</div>`;
    wireReview();
  }

  // The pipeline runs in two visual beats: first the knowledge graph forms
  // (stages 0–1, a fixed-duration intro using the real 3D graph renderer),
  // then the agent counters tick up (stages 2–4, the existing tick loop).
  const KG_PHASE_MS = 4600; // long enough for the process timeline + graph-forming to feel real, still brisk
  let kgTimers = [];
  // Timeout and interval ids share one numeric namespace in browsers, so
  // calling both clear fns on every id safely tears down either kind —
  // this array holds a mix (the process-card ticker is a setInterval).
  function clearKGTimers() { kgTimers.forEach((t) => { clearTimeout(t); clearInterval(t); }); kgTimers = []; }

  // A mirofish-style running process log — a small card that fills in
  // discrete sub-steps (with a live "working on X · Ns" ticker) instead of
  // one flat text line, while the knowledge graph forms in the workbench.
  // The 4 world-construction stages (backend stages 0–3), in real order.
  const PROCESS_STEPS = [
    { title: 'Stakeholder expansion', desc: 'Expanding the affected stakeholders across demographic, firm, and institutional axes.' },
    { title: 'Ontology generation', desc: 'Deriving the entity types and the relation types between them.' },
    { title: 'Graph construction', desc: 'Assembling the Zep knowledge graph from the ontology.' },
    { title: 'Entity extraction', desc: 'Extracting and enriching entity nodes and their edges.' },
  ];
  const PROCESS_SLUGS = ['stakeholder_expansion', 'ontology_generation', 'graph_construction', 'entity_extraction'];

  // The run PROCESS streams as ONE evolving card in the LEFT conversation
  // (Kimi-style running log), not in the right panel. Phase 1 (world
  // construction, 4 steps) then Phase 2 (multi-agent simulation) fill in.
  // Two SEPARATE cards (own chat bubbles) so Phase 1 and Phase 2 read as
  // distinct steps, not one long block.
  let procCard1El = null, procCard2El = null;

  function newProcCard() {
    const d = document.createElement('div');
    d.className = `${NS}-msg ${NS}-msg--sys`;
    thread.appendChild(d);
    return d;
  }

  // Phase 1 — world construction.
  function proc1Html() {
    const worldSteps = PROCESS_STEPS.slice(0, state.procStep).map((s) =>
      `<div class="${NS}-proc-step"><i>✓</i><div><b>${_esc(s.title)}</b><span>${_esc(s.desc)}</span></div></div>`
    ).join('');
    const elapsed = state.procStartMs ? Math.max(0, Math.round((Date.now() - state.procStartMs) / 1000)) : 0;
    const footer = state.procBuilding
      ? `<div class="${NS}-proc-ticker">
           <span class="${NS}-proc-dots">●●●</span>
           <span class="${NS}-proc-tickertxt">Working on ${PROCESS_SLUGS[Math.min(state.procStep, PROCESS_SLUGS.length - 1)]}</span>
           <b class="${NS}-proc-time">${elapsed}s</b>
         </div>`
      : `<div class="${NS}-proc-done"><i>✓</i> World model assembled</div>`;
    return `
      <div class="${NS}-proc">
        <div class="${NS}-proc-head"><i>◷</i><span>Phase 1 — World construction</span></div>
        <div class="${NS}-proc-steps">${worldSteps}</div>
        ${footer}
      </div>`;
  }

  // Phase 2 — multi-agent simulation (agent-persona cards stream in).
  function proc2Html() {
    const total = DEPTS.reduce((s, [, n]) => s + n, 0);
    const logs = state.simLog.map((l) =>
      `<div class="${NS}-proc-step"><i>✓</i><div><b>${_esc(l)}</b></div></div>`
    ).join('');
    const cards = MOCK_AGENTS.slice(0, state.agentCards).map((a) => `
      <div class="${NS}-agent">
        <div class="${NS}-agent-hd"><b>${_esc(a.name)}</b><span>${_esc(a.handle)}</span></div>
        <div class="${NS}-agent-role">${_esc(a.role)}</div>
        <div class="${NS}-agent-desc">${_esc(a.desc)}</div>
        <div class="${NS}-agent-tags">${a.tags.map((t) => `<span>${_esc(t)}</span>`).join('')}</div>
      </div>`).join('');
    const agentsGrid = state.agentCards > 0 ? `<div class="${NS}-agents">${cards}</div>` : '';
    const done = state.stageIdx >= STAGES.length;
    const footer = done
      ? `<div class="${NS}-proc-done"><i>✓</i> Simulation complete · 2,400 agents · 30 rounds</div>`
      : `<div class="${NS}-proc-ticker">
           <span class="${NS}-proc-dots">●●●</span>
           <span class="${NS}-proc-count">${Math.round(state.simProgress * total).toLocaleString()} agents active</span>
         </div>`;
    return `
      <div class="${NS}-proc">
        <div class="${NS}-proc-head"><i>◷</i><span>Phase 2 — Multi-agent simulation</span></div>
        ${logs}${agentsGrid}${footer}
      </div>`;
  }

  function refreshProc1() { if (procCard1El) { procCard1El.innerHTML = proc1Html(); thread.scrollTop = thread.scrollHeight; } }
  function refreshProc2() { if (procCard2El) { procCard2El.innerHTML = proc2Html(); thread.scrollTop = thread.scrollHeight; } }

  function startProcessTimeline() {
    state.procStep = 0;
    state.procBuilding = true;
    state.procStartMs = Date.now();
    procCard1El = newProcCard();
    refreshProc1();
    // Live elapsed-seconds ticker for the Phase-1 footer.
    kgTimers.push(setInterval(() => {
      if (!state.procBuilding) return;
      const t = procCard1El && procCard1El.querySelector(`.${NS}-proc-time`);
      if (t) t.textContent = `${Math.round((Date.now() - state.procStartMs) / 1000)}s`;
    }, 1000));
    // Reveal each sub-step across the KG phase.
    PROCESS_STEPS.forEach((_, i) => {
      kgTimers.push(setTimeout(() => {
        state.procStep = i + 1;
        state.stageIdx = i + 1;      // stages 1..4 = expansion/ontology/graph/entities done
        updateProgressHeader();
        refreshProc1();
      }, Math.round(KG_PHASE_MS * ((i + 1) / (PROCESS_STEPS.length + 1)))));
    });
  }

  function runSimulation() {
    clearKGTimers();
    askSlot.innerHTML = '';       // clear the review form above the composer
    el.classList.add(`${NS}-running`); // hide the composer while the run streams
    state.stageIdx = 0;
    state.simStarted = true;
    state.simProgress = 0;
    state.simLog = [];
    state.tab = 'graph';          // right panel shows the causal graph forming
    state.phase = 'simulating';
    renderWork();
    startProcessTimeline();       // the run process streams in the conversation

    kgTimers.push(setTimeout(() => {
      state.procStep = PROCESS_STEPS.length;
      state.procBuilding = false; // Phase 1 done → "World model assembled"
      state.stageIdx = 4;         // stages 0–3 (world construction) complete
      refreshProc1();
      procCard2El = newProcCard(); // Phase 2 gets its own separate card
      refreshProc2();
      // Drive stages 5–6 (profile generation → simulation run); on finish, the report.
      animateSimulation(() => {
        state.phase = 'report';
        state.tab = 'report';
        el.classList.remove(`${NS}-running`); // run done → restore the composer
        renderWork();
        const lens = LENSES[state.lens];
        bubble('sys', `Ran <strong>2,400 agents</strong> across 30 rounds. The 6-section report is on the Report tab — framed for a <strong>${lens.label.toLowerCase()}</strong>. Ask a follow-up or adjust the assumptions anytime.`);
      });
    }, KG_PHASE_MS));
  }

  function resim(reason) {
    // Fake incremental re-simulation: brief "updating" state, then bump the
    // seed so numbers shift, and flag the workbench as updated.
    bubble('sys', `<em>Re-simulating — ${reason}…</em>`);
    const badge = work.querySelector(`.${NS}-updated`);
    if (badge) { badge.classList.add('is-live'); badge.textContent = 'updating…'; }
    setTimeout(() => {
      state.resimSeed += 1;
      renderWork();
      const b2 = work.querySelector(`.${NS}-updated`);
      if (b2) { b2.classList.add('is-live'); }
      bubble('sys', 'Done. The workbench reflects the new assumptions — changed figures are highlighted.');
    }, 1100);
  }

  // ── Composer input ────────────────────────────────────────────────────
  function submitInput() {
    const text = input.value.trim();
    if (!text) return;
    input.value = '';
    input.style.height = 'auto';
    // Free text answers whichever ask-card is still open, so it doesn't
    // linger unresolved once the user types past it.
    if (openForm) { openForm.settle({ label: text, val: text }); openForm = null; return; }
    // First free text in the scenario phase IS the scenario description
    // (asked conversationally, no card). It kicks off the role/focus questions.
    if (state.phase === 'scenario' && !state.role && !state.ready && !state.simStarted) {
      bubble('user', text);
      onScenarioText(text);
      return;
    }
    if (state.phase === 'report') {
      // In report phase, free text is a follow-up → light re-sim.
      bubble('user', text);
      resim('applying your follow-up');
      return;
    }
    if (state.phase === 'scenario' && state.ready) {
      // Q&A is done and the review card is up — free text here is a note,
      // not a new answer; the run happens from the workbench's button.
      bubble('user', text);
      bubble('sys', 'Noted — adjust the settings on the right, then run when ready.');
    }
  }

  sendBtn.addEventListener('click', submitInput);
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submitInput(); }
  });
  input.addEventListener('input', () => {
    input.style.height = 'auto';
    input.style.height = Math.min(input.scrollHeight, 120) + 'px';
  });

  // ── Persistent pipeline progress (Kimi-style: a compact "N/5" summary
  // that always reflects the same 5 STAGES, everywhere in the workbench —
  // scenario/simulating/report — with a dropdown listing each stage's
  // done/active/pending state). Rendered at the top of every renderXWork().
  function stageStatus(i) {
    if (state.phase === 'report') return 'done';
    if (state.phase === 'simulating') {
      if (i < state.stageIdx) return 'done';
      if (i === state.stageIdx) return 'active';
      return 'pending';
    }
    return i === 0 ? 'active' : 'pending'; // scenario: stage 1 shown as "up next"
  }

  function progressSummary() {
    const N = STAGES.length;
    if (state.phase === 'report') return { title: `Task Progress ${N}/${N}`, sub: 'Run complete' };
    if (state.phase === 'simulating') {
      const s = STAGES[Math.min(state.stageIdx, N - 1)];
      return { title: `Task Progress ${state.stageIdx}/${N}`, sub: `Stage ${Math.min(state.stageIdx + 1, N)}: ${s.name} — ${s.out}` };
    }
    return { title: `Task Progress 0/${N}`, sub: `Stage 1: ${STAGES[0].name} — ready to start` };
  }

  // Workbench header: a small "window title" for the floating card, plus
  // the persistent progress pill — prepended to every renderXWork() so both
  // stay put across the scenario/simulating/report morph.
  function workHeaderHtml() {
    return `<div class="${NS}-work-head">
        <div class="${NS}-work-title">Loka Simulation Table</div>
        ${progressHtml()}
      </div>`
      + (state.simStarted ? tabsHtml() : '');
  }

  // Right panel = visual OUTPUTS only (Kimi-style): the causal graph and the
  // report. The run PROCESS streams in the left conversation, not here.
  const TABS = [
    { k: 'graph', label: 'Causal Graph' },
    { k: 'report', label: 'Report' },
  ];
  function tabsHtml() {
    return `<div class="${NS}-tabs" role="tablist">
      ${TABS.map((t) => `
        <button type="button" role="tab" class="${NS}-tab ${t.k === state.tab ? 'is-on' : ''}" data-tab="${t.k}">${t.label}</button>
      `).join('')}
    </div>`;
  }
  function wireTabs() {
    work.querySelectorAll(`.${NS}-tab`).forEach((b) =>
      b.addEventListener('click', () => setTab(b.dataset.tab)));
  }
  function setTab(t) {
    if (t === state.tab) return;
    state.tab = t;
    renderWork();
  }

  function progressHtml() {
    const { title, sub } = progressSummary();
    return `
      <div class="${NS}-prog">
        <button type="button" class="${NS}-prog-sum" id="${NS}-prog-toggle" aria-expanded="false">
          <span class="${NS}-prog-ico"><i></i></span>
          <span class="${NS}-prog-txt"><b>${title}</b><span>${_esc(sub)}</span></span>
          <i class="${NS}-prog-chev">⌄</i>
        </button>
        <div class="${NS}-prog-drop" id="${NS}-prog-drop">
          ${STAGES.map((s, i) => `
            <div class="${NS}-prog-row ${NS}-prog-row--${stageStatus(i)}">
              <span class="${NS}-prog-mark">${stageStatus(i) === 'done' ? '✓' : ''}</span>
              <div class="${NS}-prog-body">
                <div class="${NS}-prog-name">${s.name}</div>
                <div class="${NS}-prog-out">${s.out}</div>
              </div>
            </div>`).join('')}
        </div>
      </div>`;
  }

  function wireProgress() {
    const toggle = work.querySelector(`#${NS}-prog-toggle`);
    const drop = work.querySelector(`#${NS}-prog-drop`);
    if (!toggle || !drop) return;
    toggle.addEventListener('click', (e) => {
      e.stopPropagation();
      const open = drop.classList.toggle('is-open');
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  }

  // Live-refresh the header in place (used during the simulating animation,
  // which updates counters on a fast timer without a full re-render).
  function updateProgressHeader() {
    const { title, sub } = progressSummary();
    const b = work.querySelector(`#${NS}-prog-toggle b`);
    const s = work.querySelector(`#${NS}-prog-toggle .${NS}-prog-txt span`);
    if (b) b.textContent = title;
    if (s) s.textContent = sub;
    const drop = work.querySelector(`#${NS}-prog-drop`);
    if (!drop) return;
    STAGES.forEach((_, i) => {
      const row = drop.children[i];
      if (!row) return;
      const st = stageStatus(i);
      row.className = `${NS}-prog-row ${NS}-prog-row--${st}`;
      row.querySelector(`.${NS}-prog-mark`).textContent = st === 'done' ? '✓' : '';
    });
  }

  // Close the dropdown on outside click. `work` is replaced via innerHTML
  // per render but never re-created, so one listener for the studio's
  // lifetime is enough (createStudio runs once per app load).
  document.addEventListener('click', (e) => {
    const drop = work.querySelector(`#${NS}-prog-drop`);
    if (drop && drop.classList.contains('is-open') && !e.target.closest(`.${NS}-prog`)) {
      drop.classList.remove('is-open');
      const t = work.querySelector(`#${NS}-prog-toggle`);
      if (t) t.setAttribute('aria-expanded', 'false');
    }
  });

  // ── Workbench rendering ───────────────────────────────────────────────
  // Before a run: the scenario empty-state / review card (no tabs).
  // Once a run starts: three switchable tabs — process / graph / report.
  function renderWork() {
    if (!state.simStarted) return renderScenarioWork();
    if (state.tab === 'report') return renderReportWork();
    return renderKGWork();   // default output view during a run = the causal graph
  }

  function renderScenarioWork() {
    teardownKG();
    // The right panel stays a calm placeholder through the whole scenario
    // phase — the review/confirm form is anchored above the composer instead.
    work.innerHTML = workHeaderHtml() + `
      <div class="${NS}-empty">
        <svg viewBox="0 0 72 72" fill="none" class="${NS}-empty-svg">
          <circle cx="36" cy="36" r="25"/>
          <ellipse cx="36" cy="36" rx="25" ry="10.5"/>
          <path d="M36 11v50" stroke-dasharray="2 5"/>
        </svg>
        <h3>Nothing running yet</h3>
        <p>Answer on the left — once your configuration is ready, hit Run and this panel comes alive with live agents, then your report.</p>
      </div>`;
    wireProgress();
  }

  // The old Scenario page's fields, resurfaced here as a final review —
  // the chat already collected scenario/role/focus; everything else is a
  // sensible adjustable default. One deliberate click runs the simulation.
  function reviewHtml() {
    const cfg = state.config;
    return `
      <div class="${NS}-review">
        <div class="${NS}-review-head">
          <h3>Ready to run</h3>
          <p>Review the configuration below, then start the simulation.</p>
        </div>
        <div class="${NS}-review-scn">
          <span class="${NS}-review-lbl">Scenario</span>
          <p>${_esc(state.scenario)}</p>
        </div>
        <div class="${NS}-review-tags">
          <span class="${NS}-review-tag">${state.role === 'organization' ? '🏛 Organization' : '👤 Individual'}</span>
          ${state.analysisFocus.map((f) => `<span class="${NS}-review-tag">${FOCUS_LABELS[f] || f}</span>`).join('')}
        </div>
        <div class="${NS}-review-grid">
          <label class="${NS}-review-field">
            <span>Time horizon</span>
            <select id="${NS}-cfg-horizon">${HORIZON_OPTIONS.map(([v, l]) => `<option value="${v}"${v === cfg.horizon ? ' selected' : ''}>${l}</option>`).join('')}</select>
          </label>
          <label class="${NS}-review-field">
            <span>Confidence level</span>
            <select id="${NS}-cfg-confidence">${CONFIDENCE_OPTIONS.map((c) => `<option value="${c}"${+c === cfg.confidence ? ' selected' : ''}>${c}%</option>`).join('')}</select>
          </label>
        </div>
        <label class="${NS}-slider">
          <span>Simulation rounds</span>
          <input type="range" min="10" max="100" step="5" value="${cfg.rounds}" id="${NS}-cfg-rounds">
          <b id="${NS}-cfg-rounds-v">${cfg.rounds}</b>
        </label>
        <label class="${NS}-slider">
          <span>Agent population</span>
          <input type="range" min="100" max="2000" step="100" value="${cfg.agents}" id="${NS}-cfg-agents">
          <b id="${NS}-cfg-agents-v">${cfg.agents}</b>
        </label>
        <div class="${NS}-review-field">
          <span>Scenario mode</span>
          <div class="${NS}-review-seg" id="${NS}-cfg-mode">
            ${['single', 'dual', 'triple'].map((m) => `<button type="button" data-val="${m}" class="${m === cfg.mode ? 'is-on' : ''}">${m[0].toUpperCase()}${m.slice(1)}</button>`).join('')}
          </div>
        </div>
        <div class="${NS}-review-field">
          <span>Economic models</span>
          <div class="${NS}-review-chips" id="${NS}-cfg-models">
            ${MODEL_OPTIONS.map(([k, l]) => `<button type="button" data-key="${k}" class="${cfg.models.includes(k) ? 'is-on' : ''}">${l}</button>`).join('')}
          </div>
        </div>
        <button type="button" class="${NS}-review-run" id="${NS}-run">Run simulation →</button>
      </div>`;
  }

  function wireReview() {
    const runBtn = el.querySelector(`#${NS}-run`);
    if (runBtn) runBtn.addEventListener('click', () => { bubble('user', 'Run simulation →'); runSimulation(); });
    const h = el.querySelector(`#${NS}-cfg-horizon`);
    if (h) h.addEventListener('change', () => { state.config.horizon = h.value; });
    const c = el.querySelector(`#${NS}-cfg-confidence`);
    if (c) c.addEventListener('change', () => { state.config.confidence = +c.value; });
    const rSlider = el.querySelector(`#${NS}-cfg-rounds`), rVal = el.querySelector(`#${NS}-cfg-rounds-v`);
    if (rSlider) rSlider.addEventListener('input', () => { state.config.rounds = +rSlider.value; rVal.textContent = rSlider.value; });
    const aSlider = el.querySelector(`#${NS}-cfg-agents`), aVal = el.querySelector(`#${NS}-cfg-agents-v`);
    if (aSlider) aSlider.addEventListener('input', () => { state.config.agents = +aSlider.value; aVal.textContent = aSlider.value; });
    el.querySelectorAll(`#${NS}-cfg-mode button`).forEach((b) => b.addEventListener('click', () => {
      state.config.mode = b.dataset.val;
      el.querySelectorAll(`#${NS}-cfg-mode button`).forEach((x) => x.classList.toggle('is-on', x === b));
    }));
    el.querySelectorAll(`#${NS}-cfg-models button`).forEach((b) => b.addEventListener('click', () => {
      b.classList.toggle('is-on');
      const k = b.dataset.key;
      if (state.config.models.includes(k)) state.config.models = state.config.models.filter((x) => x !== k);
      else state.config.models.push(k);
    }));
  }

  let simTimer = null;
  const DEPTS = [
    ['Households', 640], ['Banks', 210], ['Fintech firms', 480],
    ['Regulator', 60], ['Exchanges', 320], ['Merchants', 490],
  ];
  // Process tab: the full run log — the causal-graph build timeline first,
  // then (once agents start) the instantiation counters. Everything is seeded
  // from state (procStep, simProgress, simLog) so switching tabs mid-run and
  // back never resets the view.
  // Stages 0–1: the knowledge graph forms. Reuses kg-3d.js's mount3DGraph
  // (the same renderer agents.js uses) with mocked node data — full visual
  // fidelity with the real product's "building the world model" moment,
  // without a real backend run.
  let kgHandle = null;
  let kgModal = null;

  function kgTitle() {
    const s = (state.scenario || 'your scenario').trim();
    const parts = s.split(/\s+/);
    if (parts.length <= 9) return s;
    return `${parts.slice(0, 9).join(' ')}…`;
  }

  function renderKGWork() {
    // Overlay text tracks state: "building/forming" only while the graph is
    // still assembling (stages 0–1). Once past that it's a settled artifact.
    const forming = state.stageIdx < 2;
    const overlay = forming
      ? `<h2>Building <em>${_esc(kgTitle())}</em></h2><p>Forming world model…</p>`
      : `<h2>${_esc(kgTitle())}</h2><p>Causal graph · ${KG_NODE_COUNT} entities · ${KG_LEGEND.length} types</p>`;
    work.innerHTML = workHeaderHtml() + `
      <div class="${NS}-kg">
        <div class="${NS}-kg-canvas" id="${NS}-kg-canvas"></div>
        <div class="${NS}-kg-overlay">${overlay}</div>
        <div class="${NS}-kg-legend">
          ${KG_LEGEND.map(([t, c]) => `<span><i style="background:${c}"></i>${t}</span>`).join('')}
        </div>
      </div>`;
    wireProgress();
    wireTabs();
    mountKG();
  }

  async function mountKG() {
    const target = work.querySelector(`#${NS}-kg-canvas`);
    if (!target) return;
    const [{ mount3DGraph }, { createAgentModal }] = await Promise.all([
      import('./kg-3d.js'),
      import('../components/agent-modal.js'),
    ]);
    // The KG phase has a fixed short duration — by the time these dynamic
    // imports resolve we may already be on the next sub-view.
    const stillHere = work.querySelector(`#${NS}-kg-canvas`);
    if (!stillHere) return;
    if (!kgModal) kgModal = createAgentModal();
    const data = mockKGData();
    kgHandle = mount3DGraph(stillHere, kgModal, () => data, { theme: 'sim' });
    kgHandle.grow({ totalDurationMs: KG_PHASE_MS * 0.8 });
  }

  function teardownKG() {
    if (kgHandle) { try { kgHandle.destroy(); } catch { /* noop */ } kgHandle = null; }
  }

  function animateSimulation(done) {
    // Covers STAGES[4..5] (Profile generation → Simulation run), streamed into
    // the conversation's process card. The four world-construction stages
    // (0–3) already ran as Phase 1 before this is called.
    const total = DEPTS.reduce((s, [, n]) => s + n, 0);
    // Two beats mapped to the real backend events: profile generation
    // (agent_spawned) then the OASIS multi-round run (round_progress).
    const LOG = [
      'Generating agent profiles — personas, goals, interests',
      'Round 1–30 · agents posting, replying, reacting',
    ];
    let t = 0, lastLi = -1;
    const steps = 46;
    clearInterval(simTimer);
    simTimer = setInterval(() => {
      t += 1;
      const p = t / steps;
      state.simProgress = p;
      // Update the live agent count in the Phase 2 card without a full re-render.
      const c = procCard2El && procCard2El.querySelector(`.${NS}-proc-count`);
      if (c) c.textContent = `${Math.round(p * total).toLocaleString()} agents active`;
      const li = Math.min(LOG.length - 1, Math.floor(p * LOG.length));
      // Stream agent-persona cards during the profile-gen beat (first half),
      // all shown once the run moves on to the round-by-round beat.
      const targetCards = li === 0
        ? Math.min(MOCK_AGENTS.length, Math.floor((p / 0.5) * MOCK_AGENTS.length) + 1)
        : MOCK_AGENTS.length;
      let dirty = false;
      if (li !== lastLi) {
        lastLi = li;
        state.stageIdx = 4 + li; // stage 5 (profile gen) active, then stage 6 (sim run)
        state.simLog.push(LOG[li]);
        updateProgressHeader();
        dirty = true;
      }
      if (targetCards !== state.agentCards) { state.agentCards = targetCards; dirty = true; }
      if (dirty) refreshProc2();
      if (t >= steps) {
        clearInterval(simTimer);
        state.simProgress = 1;
        state.stageIdx = STAGES.length; // all 7 stages complete (report renders instantly)
        updateProgressHeader();
        refreshProc2();
        setTimeout(done, 350);
      }
    }, 55);
  }

  function renderReportWork() {
    teardownKG();
    // The report tab is clickable during the run too — show a placeholder
    // until the whole pipeline (all 7 stages) completes.
    if (state.stageIdx < STAGES.length) {
      work.innerHTML = workHeaderHtml() + `
        <div class="${NS}-empty">
          <svg viewBox="0 0 72 72" fill="none" class="${NS}-empty-svg">
            <rect x="18" y="14" width="36" height="46" rx="3"/>
            <path d="M26 30h20M26 40h20M26 50h12"/>
          </svg>
          <h3>Report not ready</h3>
          <p>The report generates once the simulation finishes synthesizing. Watch it build under the Process and Causal Graph tabs.</p>
        </div>`;
      wireProgress();
      wireTabs();
      return;
    }
    const lens = LENSES[state.lens];
    const delayed = state.assumptions.delay > 0;
    const seed = state.resimSeed;

    // Fake assumption effects: a rollout delay softens the upside and
    // raises the risk read; each re-sim nudges figures a little.
    const kpiHtml = lens.kpis.map((m) => {
      let val, changed = false;
      if (m.text) {
        val = m.text;
        if (delayed && m.tone === 'warning') { val = m.text === 'Med' ? 'High' : (m.text === 'Watch' ? 'Elevated' : m.text); changed = true; }
      } else {
        let n = m.base;
        if (delayed) { n = Math.round(n * 0.72); changed = true; }
        n = n + (seed % 2 === 1 ? 1 : 0);
        val = `${m.pre}${n}${m.unit}`;
        if (seed > 0) changed = true;
      }
      return `
        <div class="${NS}-kpi">
          <div class="${NS}-kpi-k">${m.k}</div>
          <div class="${NS}-kpi-v ${changed ? 'is-changed' : ''}">${val}</div>
          <div class="${NS}-kpi-d ${NS}-tone-${m.tone}">${m.d}</div>
        </div>`;
    }).join('');

    const bars = [30, 45, delayed ? 40 : 52, delayed ? 48 : 68, delayed ? 55 : 80, delayed ? 60 : 74, delayed ? 66 : 88];
    const barHtml = bars.map((h, i) =>
      `<span style="height:${h}%; background:${i < 2 ? 'var(--st-line)' : (i < 4 ? 'var(--st-accent-soft)' : 'var(--st-accent)')}"></span>`
    ).join('');

    work.innerHTML = workHeaderHtml() + `
      <div class="${NS}-rpt">
        <div class="${NS}-rpt-head">
          <div>
            <h2>${_esc(state.scenario) || 'Simulation'}</h2>
            <p class="${NS}-rpt-lens">${lens.headline} · for ${lens.role === 'organization' ? 'an organization' : 'an individual'}</p>
          </div>
          <span class="${NS}-updated ${seed > 0 || delayed ? 'is-live' : ''}"><i>↻</i> ${seed > 0 || delayed ? 'updated' : 'live'}</span>
        </div>

        <div class="${NS}-kpis">${kpiHtml}</div>

        <div class="${NS}-chart"><div class="${NS}-chart-bars">${barHtml}</div></div>

        <div class="${NS}-insight"><i>◆</i><span>${lens.insight}</span></div>

        <div class="${NS}-sections">
          <div class="${NS}-sections-hd">Full report · ${REPORT_SECTIONS.length} sections</div>
          ${REPORT_SECTIONS.map((s) => {
            const sub = s.title === 'Scenario Analysis'
              ? ` · ${SCENARIO_MODE_LABEL[state.config.mode] || SCENARIO_MODE_LABEL.dual}`
              : '';
            return `<div class="${NS}-section-row">
              <span class="${NS}-section-n">${s.n}</span>
              <span class="${NS}-section-t">${s.title}<em>${sub}</em></span>
              <span class="${NS}-section-role">${s.role}</span>
            </div>`;
          }).join('')}
        </div>

        <div class="${NS}-assume">
          <div class="${NS}-assume-hd">Assumptions — drag to re-simulate</div>
          <label class="${NS}-slider">
            <span>Time horizon</span>
            <input type="range" min="1" max="7" value="${state.assumptions.horizon}" data-k="horizon">
            <b>${state.assumptions.horizon} yr</b>
          </label>
          <label class="${NS}-slider">
            <span>Rollout delay</span>
            <input type="range" min="0" max="24" step="3" value="${state.assumptions.delay}" data-k="delay">
            <b class="${delayed ? 'is-accent' : ''}">${state.assumptions.delay} mo</b>
          </label>
        </div>
      </div>`;

    // Slider wiring
    work.querySelectorAll(`.${NS}-slider input`).forEach(sl => {
      sl.addEventListener('input', () => {
        const k = sl.dataset.k;
        state.assumptions[k] = parseInt(sl.value, 10);
        const b = sl.parentElement.querySelector('b');
        b.textContent = `${sl.value} ${k === 'delay' ? 'mo' : 'yr'}`;
        b.classList.toggle('is-accent', k === 'delay' && +sl.value > 0);
      });
      sl.addEventListener('change', () => {
        resim(`${sl.dataset.k === 'delay' ? 'rollout delay' : 'horizon'} → ${sl.value}${sl.dataset.k === 'delay' ? 'mo' : 'yr'}`);
      });
    });
    wireProgress();
    wireTabs();
  }

  el.querySelector(`#${NS}-back`).addEventListener('click', () => {
    if (typeof onExit === 'function') onExit();
  });

  // Studio is an immersive workspace: hide the global flow-nav while it's
  // active (its brand + step breadcrumb are duplicated by our own top bar)
  // and restore it on the way out. Reset the conversation on each entry.
  el._onActivate = () => {
    document.body.classList.add('st-studio-active');
    start();
  };
  el._onDeactivate = () => {
    document.body.classList.remove('st-studio-active');
    clearInterval(simTimer);
    clearKGTimers();
    teardownKG();
  };

  return el;
}

function _esc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function _injectStyles() {
  if (document.getElementById(NS + '-style')) return;
  const s = document.createElement('style');
  s.id = NS + '-style';
  s.textContent = `
  .flow-screen--studio{
    --st-paper:#f4f3ef; --st-card:#ffffff; --st-ink:#101116; --st-mut:#6b6f7a;
    --st-line:#e3e1da; --st-accent:#2547f4; --st-accent-soft:#8497ff;
    --st-accent-bg:#eef1fb; --st-ok:#16a34a; --st-warn:#c2790b;
    position:absolute; inset:0; background:var(--st-paper);
    font-family:'Inter Tight',Inter,system-ui,sans-serif; color:var(--st-ink);
    display:flex; flex-direction:column;
  }
  /* The global .screen.active{display:block!important} rule (style.css) beats
     the flex column above on specificity+!important, collapsing .st-body to
     its content height and leaving a dead gap below. Win back display:flex
     with an ID selector (specificity trumps .screen.active's two classes). */
  #screen-studio.active{ display:flex !important; }
  /* No top bar — the back button floats directly on the paper background. */
  body.st-studio-active .flow-nav{display:none !important;}
  .st-back{position:absolute; top:20px; left:20px; z-index:20; border:1px solid var(--st-line); background:var(--st-card);
    width:34px; height:34px; border-radius:10px; cursor:pointer; color:var(--st-ink); display:flex; align-items:center;
    justify-content:center; font-size:1rem; box-shadow:0 2px 10px rgba(16,17,22,.06); transition:.15s;}
  .st-back:hover{border-color:var(--st-accent); color:var(--st-accent);}
  .st-back i{font-style:normal;}

  .st-body{flex:1; display:grid; grid-template-columns:480px 1fr; min-height:0; background:var(--st-paper);}
  .st-chat{display:flex; flex-direction:column; min-height:0; background:transparent;}
  .st-thread{flex:1; overflow-y:auto; padding:4.6rem 1.5rem 1.4rem; display:flex; flex-direction:column; gap:.85rem;}
  .st-msg{display:flex; gap:.55rem; max-width:100%;}
  .st-msg--sys .st-txt{background:var(--st-card); border:1px solid var(--st-line); color:var(--st-ink);
    border-radius:12px;}
  .st-msg--user{justify-content:flex-end;}
  .st-msg--user .st-txt{background:var(--st-accent); color:#fff; border-radius:12px 12px 3px 12px; max-width:80%;}
  .st-txt{font-size:.86rem; line-height:1.5; padding:.55rem .7rem;}
  .st-txt strong{font-weight:600;}
  .st-ava{width:22px; height:22px; flex:none; border-radius:50%; background:var(--st-accent-bg);
    color:var(--st-accent); display:flex; align-items:center; justify-content:center; font-size:.6rem;}

  /* Process cards — light, matching the conversation. Phase 1 and Phase 2
     each render as their own separate card (own chat bubble). */
  .st-proc{flex:1; min-width:0; background:var(--st-card); border:1px solid var(--st-line); border-radius:14px; padding:.9rem 1rem; color:var(--st-ink);}
  .st-proc-head{display:flex; align-items:center; gap:.5rem; font-size:.82rem; font-weight:600; color:var(--st-ink); margin-bottom:.7rem;}
  .st-proc-head i{font-style:normal; color:var(--st-accent);}
  .st-proc-count{flex:1; min-width:0;}
  .st-proc-steps{display:flex; flex-direction:column; gap:.55rem; margin-bottom:.6rem;}
  .st-proc-step{display:flex; gap:.5rem; align-items:flex-start; animation:st-fade .3s ease;}
  .st-proc-step i{flex:none; font-style:normal; width:16px; height:16px; border-radius:50%; background:var(--st-ok);
    color:#fff; font-size:.6rem; display:flex; align-items:center; justify-content:center; margin-top:1px;}
  .st-proc-step b{display:block; font-size:.8rem; font-weight:600; color:var(--st-ink);}
  .st-proc-step span{display:block; font-size:.74rem; color:var(--st-mut); line-height:1.4; margin-top:.1rem;}
  .st-proc-ticker{display:flex; align-items:center; gap:.5rem; font-family:'JetBrains Mono',monospace; font-size:.72rem;
    color:var(--st-mut); border-top:1px dashed var(--st-line); padding-top:.6rem;}
  .st-proc-dots{color:var(--st-accent); letter-spacing:1px; animation:st-blink 1.2s ease infinite;}
  @keyframes st-blink{0%,100%{opacity:1;}50%{opacity:.35;}}
  .st-proc-time{margin-left:auto; color:var(--st-mut);}
  .st-proc-done{flex:1; min-width:0; display:flex; align-items:center; gap:.4rem; font-family:'JetBrains Mono',monospace;
    font-size:.76rem; color:#15803d; background:#f0fdf4; border:1px solid #bbf7d0; border-radius:12px; padding:.7rem .9rem;}

  /* Agent-persona cards streamed during Profile Generation (mirofish-style). */
  .st-agents{display:grid; grid-template-columns:repeat(auto-fill, minmax(175px, 1fr)); gap:.5rem; margin:.2rem 0 .7rem;}
  .st-agent{background:var(--st-paper); border:1px solid var(--st-line); border-radius:10px; padding:.6rem .7rem; animation:st-fade .3s ease;}
  .st-agent-hd{display:flex; align-items:baseline; gap:.4rem; flex-wrap:wrap;}
  .st-agent-hd b{font-size:.78rem; font-weight:600; color:var(--st-ink);}
  .st-agent-hd span{font-family:'JetBrains Mono',monospace; font-size:.66rem; color:var(--st-mut);}
  .st-agent-role{font-size:.68rem; color:var(--st-accent); margin:.25rem 0 .35rem;}
  .st-agent-desc{font-size:.72rem; line-height:1.45; color:var(--st-mut); display:-webkit-box; -webkit-line-clamp:3; -webkit-box-orient:vertical; overflow:hidden;}
  .st-agent-tags{display:flex; flex-wrap:wrap; gap:.3rem; margin-top:.45rem;}
  .st-agent-tags span{font-size:.64rem; color:var(--st-accent); background:var(--st-accent-bg); border-radius:6px; padding:.12rem .4rem;}

  /* Ask-card: anchored above the composer (not stacked into the scrolling
     thread) — question header + options live together as one self-contained
     card; answering clears the slot and echoes the choice as a user bubble. */
  .st-ask-slot{padding:0 1.4rem .8rem;}
  .st-ask-slot:empty{display:none;}
  .st-ask{background:var(--st-card); border:1px solid var(--st-line); border-radius:16px;
    padding:1.1rem 1.2rem; box-shadow:0 4px 16px rgba(16,17,22,.055);}
  /* The review/confirm form, hosted in the ask-slot above the composer.
     Compact enough to show in one view — no inner scroll. */
  .st-ask--review{overflow:visible; padding:.9rem 1rem;}
  .st-ask--review .st-review{flex:none; max-width:none; padding-top:0; overflow:visible; gap:.55rem;}
  .st-ask--review .st-review-head h3{font-size:1.02rem; margin:0;}
  .st-ask--review .st-review-head p{display:none;}
  .st-ask--review .st-review-scn{padding:.5rem .7rem; border-radius:9px;}
  .st-ask--review .st-review-scn p{font-size:.82rem; line-height:1.4; margin-top:.25rem;}
  .st-ask--review .st-review-field{gap:.3rem;}
  .st-ask--review .st-review-field select{padding:.4rem .55rem;}
  .st-ask--review .st-slider{margin-bottom:0;}
  .st-ask--review .st-review-run{margin-top:.15rem; padding:.55rem 1.1rem;}
  .st-ask-q{font-size:.85rem; font-weight:500; line-height:1.4; margin-bottom:.85rem; padding-bottom:.85rem;
    border-bottom:1px solid var(--st-line);}
  /* Both single- and multi-select render as a full-width row list — a radio
     dot or checkbox on the left, a thin divider between rows, and a soft
     highlight on hover/focus — one consistent "form" language either way. */
  .st-ask-opts{display:flex; flex-direction:column;}
  .st-ask-opt{display:flex; align-items:center; gap:.65rem; width:100%; border:0; border-bottom:1px solid var(--st-line);
    background:transparent; font:inherit; font-size:.86rem; color:var(--st-ink); padding:.65rem .4rem; cursor:pointer;
    text-align:left; transition:.12s;}
  .st-ask-opt:last-child{border-bottom:0;}
  .st-ask-opt:hover{background:var(--st-accent-bg); color:var(--st-accent); border-radius:9px;}
  .st-ask-radio{flex:none; width:17px; height:17px; border:1.5px solid var(--st-line); border-radius:50%; transition:.12s;}
  .st-ask-opt:hover .st-ask-radio{border-color:var(--st-accent);}
  .st-ask-box{flex:none; width:17px; height:17px; border:1.5px solid var(--st-line); border-radius:5px; position:relative; transition:.12s;}
  .st-ask-opt.is-on .st-ask-box{background:var(--st-accent); border-color:var(--st-accent);}
  .st-ask-opt.is-on .st-ask-box::after{content:''; position:absolute; left:5px; top:2px; width:4px; height:8px;
    border:solid #fff; border-width:0 2px 2px 0; transform:rotate(45deg);}
  .st-ask-opt.is-on{color:var(--st-accent); font-weight:500;}
  .st-ask-ico{flex:none; font-size:.92rem; line-height:1;}
  /* Chips variant (scenario starters, report follow-ups): optional quick-pick
     pills — free text in the composer is the primary path, so no radio/rows. */
  .st-ask-opts--chips{flex-direction:column; gap:.4rem;}
  .st-ask-opts--chips .st-ask-opt{width:100%; border:1px solid var(--st-line); border-radius:10px;
    background:var(--st-paper); padding:.55rem .7rem;}
  .st-ask-opts--chips .st-ask-opt:hover{border-color:var(--st-accent); background:var(--st-accent-bg);}
  .st-ask-hint{margin-top:.7rem; font-size:.74rem; color:var(--st-mut);}
  .st-ask-bar{display:flex; align-items:center; justify-content:space-between; margin-top:.6rem; padding-top:.7rem;
    border-top:1px solid var(--st-line);}
  .st-ask-count{font-size:.76rem; color:var(--st-mut);}
  .st-ask-bar-btns{display:flex; align-items:center; gap:.55rem;}
  .st-ask-skip{border:1px solid var(--st-line); background:var(--st-card); font:inherit; font-size:.78rem;
    color:var(--st-mut); padding:.4rem .85rem; border-radius:16px; cursor:pointer; transition:.12s;}
  .st-ask-skip:hover{border-color:var(--st-mut); color:var(--st-ink);}
  .st-ask-go{flex:none; border:0; background:var(--st-accent); color:#fff; width:32px; height:32px; border-radius:50%;
    cursor:pointer; font-size:.9rem; display:flex; align-items:center; justify-content:center; transition:opacity .15s;}
  .st-ask-go:disabled{opacity:.35; cursor:not-allowed;}

  /* A raised floating pill (no divider line), inset from the edges — not a
     flush bottom bar. */
  .st-composer{flex:none; margin:0 1.2rem 1.2rem; padding:.6rem .6rem .6rem 1.1rem; display:flex; gap:.5rem;
    align-items:flex-end; background:var(--st-card); border:1px solid var(--st-line); border-radius:18px;
    box-shadow:0 6px 20px rgba(16,17,22,.07); transition:border-color .15s, box-shadow .15s;}
  /* Composer is hidden while a run streams — the conversation shows only the
     process, like Kimi; it returns when the report is ready. */
  #screen-studio.st-running .st-composer{display:none;}
  .st-composer:focus-within{border-color:var(--st-accent-soft); box-shadow:0 6px 22px rgba(37,71,244,.12);}
  .st-composer textarea{flex:1; resize:none; border:0; background:transparent; min-height:26px;
    padding:.45rem 0; font:inherit; font-size:.92rem; line-height:1.45; color:var(--st-ink); outline:none;}
  .st-composer button{flex:none; width:38px; height:38px; border:0; border-radius:11px; background:var(--st-accent);
    color:#fff; font-size:1.05rem; cursor:pointer; display:flex; align-items:center; justify-content:center;}
  .st-composer button i{font-style:normal;}

  /* Workbench: a floating card inset from the paper canvas (Kimi-style —
     the chat stays flat on the background, the workbench elevates). */
  .st-work{margin:16px 16px 16px 0; background:#fbfaf7; border-radius:20px;
    box-shadow:0 10px 34px rgba(16,17,22,.10), 0 2px 8px rgba(16,17,22,.05);
    overflow-x:hidden; padding:1.4rem 2rem 1.9rem; min-height:0; position:relative;
    display:flex; flex-direction:column;}
  /* Header stacks vertically (Kimi-style): a big title, then the full-width
     Task Progress pill beneath it, then the tab bar below that. */
  .st-work-head{flex:none; display:flex; flex-direction:row; align-items:center; justify-content:space-between; gap:1rem; margin-bottom:1rem;}
  .st-work-title{font-family:'Source Serif 4',Georgia,serif; font-size:1.35rem; font-weight:600; color:var(--st-ink); line-height:1.1;}

  /* Workbench tab bar — underline-style segmented control. margin-bottom:0
     so the graph canvas below sits flush under the tab line (no white gap);
     the lighter panes add their own top padding instead. */
  .st-tabs{flex:none; display:flex; gap:.3rem; border-bottom:1px solid var(--st-line); margin-bottom:0;}
  .st-tab{border:0; background:none; font:inherit; font-size:.84rem; color:var(--st-mut); cursor:pointer;
    padding:.55rem .2rem; margin-right:.9rem; position:relative; transition:color .12s;}
  .st-tab:hover{color:var(--st-ink);}
  .st-tab.is-on{color:var(--st-accent); font-weight:600;}
  .st-tab.is-on::after{content:''; position:absolute; left:0; right:0; bottom:-1px; height:2px;
    background:var(--st-accent); border-radius:2px 2px 0 0;}

  /* Content region below the header/tabs flex-fills the card so there's no
     dead white space; scrollable panes handle their own overflow. The light
     panes get top padding; the graph stays flush (its own rule, margin:0). */
  .st-sim, .st-rpt, .st-review{flex:1 1 auto; min-height:0; overflow-y:auto; overflow-x:hidden; padding-top:1.3rem;}
  .st-sim-agents{margin-top:1.2rem;}

  .st-empty{flex:1; display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center;
    gap:.9rem; padding:3rem 1.5rem; color:var(--st-mut); max-width:340px; margin:0 auto;}
  .st-empty-svg{width:64px; height:64px; stroke:var(--st-accent-soft); stroke-width:1.1; fill:none; opacity:.85;}
  .st-empty h3{font-family:'Source Serif 4',Georgia,serif; font-size:1.05rem; font-weight:500; color:var(--st-ink); margin:0;}
  .st-empty p{font-size:.85rem; line-height:1.55; margin:0;}

  /* Review/confirm card — the old Scenario page's fields, resurfaced for
     a final check before the simulation actually runs. */
  .st-review{max-width:560px; margin:0 auto; display:flex; flex-direction:column; gap:1.1rem;}
  .st-review-head h3{font-family:'Source Serif 4',Georgia,serif; font-size:1.25rem; font-weight:500; margin:0 0 .2rem;}
  .st-review-head p{font-size:.83rem; color:var(--st-mut); margin:0;}
  .st-review-scn{background:var(--st-card); border:1px solid var(--st-line); border-radius:11px; padding:.85rem 1rem;}
  .st-review-lbl{font-family:var(--font-mono, monospace); font-size:.66rem; letter-spacing:.06em; text-transform:uppercase; color:var(--st-mut);}
  .st-review-scn p{font-size:.88rem; line-height:1.5; margin:.4rem 0 0;}
  .st-review-tags{display:flex; flex-wrap:wrap; gap:.4rem;}
  .st-review-tag{font-size:.76rem; color:var(--st-accent); background:var(--st-accent-bg); padding:.3rem .65rem; border-radius:12px;}
  .st-review-grid{display:grid; grid-template-columns:1fr 1fr; gap:.8rem;}
  .st-review-field{display:flex; flex-direction:column; gap:.4rem; font-size:.8rem; color:var(--st-mut);}
  .st-review-field select{font:inherit; font-size:.85rem; color:var(--st-ink); background:var(--st-card);
    border:1px solid var(--st-line); border-radius:9px; padding:.5rem .6rem; outline:none;}
  .st-review-field select:focus{border-color:var(--st-accent);}
  .st-review-seg{display:flex; gap:2px; background:var(--st-card); border:1px solid var(--st-line); border-radius:9px; padding:3px; width:fit-content;}
  .st-review-seg button{border:0; background:none; font:inherit; font-size:.8rem; color:var(--st-mut);
    padding:5px 12px; border-radius:6px; cursor:pointer; transition:.15s;}
  .st-review-seg button.is-on{background:var(--st-accent-bg); color:var(--st-accent); font-weight:500;}
  .st-review-chips{display:flex; flex-wrap:wrap; gap:.4rem;}
  .st-review-chips button{border:1px solid var(--st-line); background:var(--st-card); font:inherit; font-size:.78rem;
    color:var(--st-mut); padding:.4rem .7rem; border-radius:14px; cursor:pointer; transition:.15s;}
  .st-review-chips button.is-on{border-color:var(--st-accent); background:var(--st-accent-bg); color:var(--st-accent); font-weight:500;}
  .st-review-run{align-self:flex-start; border:0; background:var(--st-accent); color:#fff; font:inherit;
    font-size:.9rem; font-weight:600; padding:.75rem 1.3rem; border-radius:11px; cursor:pointer; transition:opacity .15s;}
  .st-review-run:hover{opacity:.9;}

  /* Persistent pipeline progress — a compact "Task Progress N/5" summary
     with a dropdown of all 5 STAGES (done/active/pending), always at the
     top of the workbench during simulating/report (Kimi-style). */
  /* A lightweight status LINE under the title (Kimi-style) — a status dot +
     plain text, no border/box. Clickable to expand the stage list. */
  .st-prog{position:relative; margin:0; min-width:0; max-width:62%;}
  .st-prog-sum{display:inline-flex; align-items:center; gap:.5rem; max-width:100%; background:none; border:0;
    padding:.1rem 0; cursor:pointer; color:inherit; transition:.12s;}
  .st-prog-ico{flex:none; width:9px; height:9px; border-radius:50%; background:#22c55e;
    box-shadow:0 0 0 3px rgba(34,197,94,.16); animation:st-dotpulse 1.8s ease infinite;}
  .st-prog-ico i{display:none;}
  @keyframes st-dotpulse{0%,100%{box-shadow:0 0 0 3px rgba(34,197,94,.16);}50%{box-shadow:0 0 0 5px rgba(34,197,94,.08);}}
  .st-prog-txt{min-width:0; display:flex; align-items:baseline; gap:.5rem; overflow:hidden;}
  .st-prog-txt b{font-size:.82rem; font-weight:600; flex:none; color:var(--st-ink);}
  .st-prog-txt span{font-size:.8rem; color:var(--st-mut); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
  .st-prog-sum:hover .st-prog-txt b{color:var(--st-accent);}
  .st-prog-chev{flex:none; font-style:normal; color:var(--st-mut); font-size:.7rem; transition:transform .15s; opacity:.6;}
  .st-prog-sum[aria-expanded="true"] .st-prog-chev{transform:rotate(180deg);}
  .st-prog-drop{position:absolute; top:calc(100% + 6px); left:auto; right:0; min-width:340px; z-index:20; background:var(--st-card);
    border:1px solid var(--st-line); border-radius:11px; box-shadow:0 12px 28px rgba(16,17,22,.12);
    padding:.4rem; display:none; flex-direction:column; gap:.15rem;}
  .st-prog-drop.is-open{display:flex;}
  .st-prog-row{display:flex; align-items:flex-start; gap:.6rem; padding:.5rem .55rem; border-radius:8px;}
  .st-prog-mark{flex:none; width:18px; height:18px; margin-top:1px; border-radius:50%; border:1.5px solid var(--st-line);
    display:flex; align-items:center; justify-content:center; font-size:.66rem; color:#fff;}
  .st-prog-row--done .st-prog-mark{background:var(--st-ok); border-color:var(--st-ok);}
  .st-prog-row--active .st-prog-mark{border-color:var(--st-accent); animation:st-pulse 1.4s ease infinite;}
  @keyframes st-pulse{0%,100%{box-shadow:0 0 0 3px var(--st-accent-bg);}50%{box-shadow:0 0 0 5px var(--st-accent-bg);}}
  .st-prog-body{flex:1; min-width:0;}
  .st-prog-name{font-size:.84rem; font-weight:500; line-height:1.3;}
  .st-prog-row--pending .st-prog-name{color:var(--st-mut);}
  .st-prog-out{font-size:.74rem; color:var(--st-mut); margin-top:.1rem; line-height:1.4;}

  /* Knowledge-graph forming view (stages 0–1) — full-bleed dark canvas,
     bleeding past .st-work's own padding to fill the card edge-to-edge,
     with the persistent progress pill still visible above it. */
  /* Fills the remaining card height (flex:1) so there's no white gap below,
     and bleeds past the card padding to sit flush with the card edges. */
  .st-kg{position:relative; flex:1; min-height:300px; margin:0 -2rem -1.9rem;
    background:#0a0d14; border-radius:0 0 20px 20px; overflow:hidden;}
  .st-kg-canvas{position:absolute; inset:0;}
  .st-kg-overlay{position:absolute; left:2rem; top:1.8rem; right:2rem; pointer-events:none;}
  .st-kg-overlay h2{font-family:'Source Serif 4',Georgia,serif; font-weight:500; font-size:1.5rem; color:#f4f4f5; margin:0 0 .3rem;}
  .st-kg-overlay h2 em{font-style:italic; color:#8b9bff;}
  .st-kg-overlay p{font-family:'JetBrains Mono',monospace; font-size:.7rem; letter-spacing:.06em; text-transform:uppercase; color:#7c8194; margin:0;}
  .st-kg-legend{position:absolute; left:2rem; bottom:1.5rem; display:flex; flex-direction:column; gap:.4rem;}
  .st-kg-legend span{display:flex; align-items:center; gap:.5rem; font-size:.76rem; color:#c7ccda;}
  .st-kg-legend i{width:8px; height:8px; border-radius:50%; display:inline-block;}

  .st-sim{max-width:560px; margin:1rem auto 0;}
  .st-sim-head{display:flex; align-items:baseline; gap:.5rem; margin-bottom:.8rem;}
  .st-sim-count{font-family:'Source Serif 4',Georgia,serif; font-size:2.6rem; font-weight:500; font-variant-numeric:tabular-nums;}
  .st-sim-lbl{color:var(--st-mut); font-size:.9rem;}
  .st-bar{height:5px; background:var(--st-line); border-radius:3px; overflow:hidden;}
  .st-bar-fill{height:100%; width:0; background:var(--st-accent); transition:width .12s linear;}
  .st-depts{display:grid; grid-template-columns:repeat(3,1fr); gap:.5rem; margin:1rem 0;}
  .st-dept{background:var(--st-card); border:1px solid var(--st-line); border-radius:9px; padding:.6rem .7rem;
    display:flex; flex-direction:column; gap:.15rem;}
  .st-dept span{font-size:.75rem; color:var(--st-mut);}
  .st-dept b{font-size:1.05rem; font-variant-numeric:tabular-nums;}
  .st-sim-log{margin-top:.8rem; display:flex; flex-direction:column; gap:.3rem;}
  .st-sim-line{font-size:.8rem; color:var(--st-mut); font-family:'JetBrains Mono',monospace;
    animation:st-fade .3s ease;}
  @keyframes st-fade{from{opacity:0; transform:translateY(3px);}to{opacity:1;}}

  .st-rpt{max-width:640px; margin:0 auto;}
  .st-rpt-head{display:flex; align-items:flex-start; justify-content:space-between; gap:1rem; margin-bottom:1.1rem;}
  .st-rpt-head h2{font-family:'Source Serif 4',Georgia,serif; font-size:1.35rem; font-weight:500; margin:0 0 .2rem; line-height:1.2;}
  .st-rpt-lens{font-size:.82rem; color:var(--st-mut); margin:0;}
  .st-updated{flex:none; display:inline-flex; align-items:center; gap:.3rem; font-size:.72rem; padding:.25rem .55rem;
    border-radius:12px; background:var(--st-line); color:var(--st-mut);}
  .st-updated i{font-style:normal;}
  .st-updated.is-live{background:#dcf5e5; color:var(--st-ok);}
  .st-kpis{display:grid; grid-template-columns:repeat(3,1fr); gap:.6rem; margin-bottom:1rem;}
  .st-kpi{background:var(--st-card); border:1px solid var(--st-line); border-radius:11px; padding:.75rem .85rem;}
  .st-kpi-k{font-size:.75rem; color:var(--st-mut); margin-bottom:.25rem;}
  .st-kpi-v{font-family:'Source Serif 4',Georgia,serif; font-size:1.7rem; font-weight:500; line-height:1; font-variant-numeric:tabular-nums;}
  .st-kpi-v.is-changed{animation:st-flash .9s ease;}
  @keyframes st-flash{0%{background:#fff3cf;}100%{background:transparent;}}
  .st-kpi-d{font-size:.72rem; margin-top:.3rem;}
  .st-tone-success{color:var(--st-ok);} .st-tone-warning{color:var(--st-warn);} .st-tone-muted{color:var(--st-mut);}
  .st-chart{background:var(--st-card); border:1px solid var(--st-line); border-radius:11px; padding:.9rem; margin-bottom:1rem;}
  .st-chart-bars{display:flex; align-items:flex-end; gap:.4rem; height:90px;}
  .st-chart-bars span{flex:1; border-radius:3px 3px 0 0; transition:height .5s cubic-bezier(.22,1,.36,1);}
  .st-insight{display:flex; gap:.55rem; background:var(--st-accent-bg); border-radius:11px; padding:.75rem .9rem; margin-bottom:1.1rem;}
  .st-insight i{font-style:normal; color:var(--st-accent);}
  .st-insight span{font-size:.85rem; line-height:1.5; color:#1c2b6b;}

  /* Full-report table of contents — the real 6 ReportAgent sections. */
  .st-sections{border:1px solid var(--st-line); border-radius:12px; overflow:hidden; margin-bottom:1.1rem;}
  .st-sections-hd{font-family:'JetBrains Mono',monospace; font-size:.66rem; font-weight:600; letter-spacing:.08em;
    text-transform:uppercase; color:var(--st-mut); padding:.6rem .85rem; border-bottom:1px solid var(--st-line); background:var(--st-card);}
  .st-section-row{display:flex; align-items:center; gap:.7rem; padding:.55rem .85rem; border-bottom:1px solid var(--st-line);}
  .st-section-row:last-child{border-bottom:0;}
  .st-section-n{flex:none; font-family:'JetBrains Mono',monospace; font-size:.72rem; color:var(--st-accent); width:20px;}
  .st-section-t{flex:1; min-width:0; font-size:.85rem; color:var(--st-ink);}
  .st-section-t em{font-style:normal; color:var(--st-mut);}
  .st-section-role{flex:none; font-size:.72rem; color:var(--st-mut); background:var(--st-paper); border:1px solid var(--st-line);
    padding:.15rem .5rem; border-radius:10px;}

  .st-assume{border-top:1px solid var(--st-line); padding-top:1rem;}
  .st-assume-hd{font-size:.75rem; color:var(--st-mut); margin-bottom:.8rem;}
  .st-slider{display:flex; align-items:center; gap:.8rem; margin-bottom:.7rem;}
  .st-slider span{font-size:.82rem; color:var(--st-mut); width:92px; flex:none;}
  .st-slider input{flex:1; accent-color:var(--st-accent);}
  .st-slider b{font-size:.82rem; width:56px; text-align:right; font-variant-numeric:tabular-nums;}
  .st-slider b.is-accent{color:var(--st-accent);}
  `;
  document.head.appendChild(s);
}
