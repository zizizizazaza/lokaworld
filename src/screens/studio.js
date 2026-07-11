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
const STAGES = [
  { n: '01', name: 'Parse scenario', out: 'Extract entities and relationships' },
  { n: '02', name: 'Build knowledge graph', out: 'Ontology + GraphRAG over real-world seeds' },
  { n: '03', name: 'Instantiate agents', out: '~2,400 agents from demographic and firm data' },
  { n: '04', name: 'Run simulation', out: 'Agents interact and adapt across 12 rounds' },
  { n: '05', name: 'Synthesize', out: 'Aggregate micro-behaviour into metrics' },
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
function mockKGData() {
  const types = KG_LEGEND.map(([t]) => t);
  const n = 24;
  const nodes = Array.from({ length: n }, (_, i) => ({
    id: `n${i}`,
    label: `${types[i % types.length]} ${Math.floor(i / types.length) + 1}`,
    type: types[i % types.length],
    size: 8 + ((i * 7) % 5) * 2,
  }));
  const edges = [];
  for (let i = 1; i < n; i++) {
    edges.push({ from: nodes[i].id, to: nodes[Math.floor(Math.random() * i)].id });
    if (i % 3 === 0 && i > 3) edges.push({ from: nodes[i].id, to: nodes[Math.floor(Math.random() * i)].id });
  }
  return { nodes, edges };
}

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
  };

  el.innerHTML = `
    <button class="${NS}-back" id="${NS}-back" aria-label="Back to home"><i>←</i></button>

    <div class="${NS}-body">
      <!-- LEFT: conversation -->
      <aside class="${NS}-chat">
        <div class="${NS}-thread" id="${NS}-thread"></div>
        <div class="${NS}-ask" id="${NS}-ask"></div>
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
  function askForm(question, options, { multi = false } = {}) {
    bubble('sys', question);
    askSlot.innerHTML = `
      <div class="${NS}-ask">
        <div class="${NS}-ask-q">${question}</div>
        <div class="${NS}-ask-opts${multi ? ` ${NS}-ask-opts--multi` : ''}">
          ${options.map((o, i) => `
            <button type="button" class="${NS}-ask-opt" data-i="${i}">
              ${multi ? `<span class="${NS}-ask-box"></span>` : ''}
              ${o.icon ? `<span class="${NS}-ask-ico">${o.icon}</span>` : ''}
              <span>${_esc(o.label)}</span>
            </button>`).join('')}
        </div>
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
    state.ready = false;
    const form = askForm('What would you like to simulate? Describe a real-world scenario, policy, or event — or pick a starter.',
      STARTERS.map((s) => ({ label: s, val: s })));
    openForm = form;
    form.promise.then((chosen) => { openForm = null; onScenarioText(chosen.val || chosen.label); });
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
    bubble('sys', 'Configuration ready — review it on the right, then run the simulation whenever you are.');
    state.ready = true;
    renderWork();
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
  const PROCESS_STEPS = [
    { title: 'Extracting entities', desc: 'Parsing the scenario for people, organizations, and locations.' },
    { title: 'Building ontology', desc: 'Mapping causal and structural relationships between entities.' },
    { title: 'Identifying stakeholders', desc: 'Segmenting the affected population, firms, and institutions.' },
    { title: 'Grounding in evidence', desc: 'Linking each node to real-world data sources.' },
  ];
  const PROCESS_SLUGS = ['entity_extraction', 'ontology_build', 'stakeholder_expansion', 'evidence_linking'];

  function buildProcessCard(totalMs) {
    const row = document.createElement('div');
    row.className = `${NS}-msg ${NS}-msg--sys`;
    row.innerHTML = `
      <div class="${NS}-proc">
        <div class="${NS}-proc-head"><i>◷</i><span>Building the knowledge graph</span></div>
        <div class="${NS}-proc-steps"></div>
        <div class="${NS}-proc-ticker">
          <span class="${NS}-proc-dots">●●●</span>
          <span class="${NS}-proc-tickertxt">Working on ${PROCESS_SLUGS[0]}</span>
          <b class="${NS}-proc-time">0s</b>
        </div>
      </div>`;
    thread.appendChild(row);
    thread.scrollTop = thread.scrollHeight;

    const stepsEl = row.querySelector(`.${NS}-proc-steps`);
    const tickerTxt = row.querySelector(`.${NS}-proc-tickertxt`);
    const tickerTime = row.querySelector(`.${NS}-proc-time`);

    let elapsed = 0;
    const secTimer = setInterval(() => {
      elapsed += 1;
      if (tickerTime) tickerTime.textContent = `${elapsed}s`;
    }, 1000);
    kgTimers.push(secTimer);

    PROCESS_STEPS.forEach((s, i) => {
      kgTimers.push(setTimeout(() => {
        const stepRow = document.createElement('div');
        stepRow.className = `${NS}-proc-step`;
        stepRow.innerHTML = `<i>✓</i><div><b>${_esc(s.title)}</b><span>${_esc(s.desc)}</span></div>`;
        stepsEl.appendChild(stepRow);
        if (tickerTxt) tickerTxt.textContent = `Working on ${PROCESS_SLUGS[Math.min(i + 1, PROCESS_SLUGS.length - 1)]}`;
        thread.scrollTop = thread.scrollHeight;
      }, Math.round(totalMs * ((i + 1) / (PROCESS_STEPS.length + 1)))));
    });

    return {
      finish() {
        clearInterval(secTimer);
        const ticker = row.querySelector(`.${NS}-proc-ticker`);
        if (ticker) ticker.outerHTML = `<div class="${NS}-proc-done"><i>✓</i> Knowledge graph ready</div>`;
      },
    };
  }

  function runSimulation() {
    clearKGTimers();
    state.stageIdx = 0;
    setPhase('simulating'); // stageIdx=0 → renderSimulatingWork() shows the KG view
    const proc = buildProcessCard(KG_PHASE_MS);

    kgTimers.push(setTimeout(() => { state.stageIdx = 1; updateProgressHeader(); }, KG_PHASE_MS * 0.42));
    kgTimers.push(setTimeout(() => {
      teardownKG();
      proc.finish();
      state.stageIdx = 2;
      const line = bubble('sys', 'Instantiating agents from demographic + firm data…');
      renderWork(); // stageIdx>=2 → swaps to the agent-counters view
      // Drive the workbench progress; when it finishes, produce the report.
      animateSimulation(() => {
        line.querySelector(`.${NS}-txt`).innerHTML =
          'Ran <strong>2,400 agents</strong> across 12 rounds. Report is on the right →';
        setPhase('report');
        const lens = LENSES[state.lens];
        bubble('sys', `Framed for a <strong>${lens.label.toLowerCase()}</strong>. Switch perspective up top anytime, or keep steering below.`);
        askForm('Try a follow-up, or type your own below.', [
          { label: 'What if the rollout slips a year?', kind: 'delay' },
          { label: 'Compare to no policy', kind: 'ask' },
          { label: 'Who benefits most?', kind: 'ask' },
        ]).promise.then((chosen) => {
          if (chosen.kind === 'delay') {
            state.assumptions.delay = 12;
            renderWork();
            resim('rollout delayed 12 months');
          } else {
            bubble('sys', LENSES[state.lens].insight);
          }
        });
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
    if (state.phase === 'report') return { title: 'Task Progress 5/5', sub: 'Synthesis complete' };
    if (state.phase === 'simulating') {
      const s = STAGES[Math.min(state.stageIdx, STAGES.length - 1)];
      return { title: `Task Progress ${state.stageIdx}/5`, sub: `Stage ${Math.min(state.stageIdx + 1, 5)}: ${s.name} — ${s.out}` };
    }
    return { title: 'Task Progress 0/5', sub: `Stage 1: ${STAGES[0].name} — ready to start` };
  }

  // Workbench header: a small "window title" for the floating card, plus
  // the persistent progress pill — prepended to every renderXWork() so both
  // stay put across the scenario/simulating/report morph.
  function workHeaderHtml() {
    return `<div class="${NS}-work-title">Loka Simulation Table</div>` + progressHtml();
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

  // ── Workbench rendering (phase-dependent) ─────────────────────────────
  function renderWork() {
    if (state.phase === 'scenario') return renderScenarioWork();
    if (state.phase === 'simulating') return renderSimulatingWork();
    return renderReportWork();
  }

  function renderScenarioWork() {
    work.innerHTML = workHeaderHtml() + (state.ready ? reviewHtml() : `
      <div class="${NS}-empty">
        <svg viewBox="0 0 72 72" fill="none" class="${NS}-empty-svg">
          <circle cx="36" cy="36" r="25"/>
          <ellipse cx="36" cy="36" rx="25" ry="10.5"/>
          <path d="M36 11v50" stroke-dasharray="2 5"/>
        </svg>
        <h3>Nothing running yet</h3>
        <p>Answer on the left — the moment you describe a scenario, this panel comes alive with live agents, then your report.</p>
      </div>`);
    wireProgress();
    if (state.ready) wireReview();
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
    const runBtn = work.querySelector(`#${NS}-run`);
    if (runBtn) runBtn.addEventListener('click', () => { bubble('user', 'Run simulation →'); runSimulation(); });
    const h = work.querySelector(`#${NS}-cfg-horizon`);
    if (h) h.addEventListener('change', () => { state.config.horizon = h.value; });
    const c = work.querySelector(`#${NS}-cfg-confidence`);
    if (c) c.addEventListener('change', () => { state.config.confidence = +c.value; });
    const rSlider = work.querySelector(`#${NS}-cfg-rounds`), rVal = work.querySelector(`#${NS}-cfg-rounds-v`);
    if (rSlider) rSlider.addEventListener('input', () => { state.config.rounds = +rSlider.value; rVal.textContent = rSlider.value; });
    const aSlider = work.querySelector(`#${NS}-cfg-agents`), aVal = work.querySelector(`#${NS}-cfg-agents-v`);
    if (aSlider) aSlider.addEventListener('input', () => { state.config.agents = +aSlider.value; aVal.textContent = aSlider.value; });
    work.querySelectorAll(`#${NS}-cfg-mode button`).forEach((b) => b.addEventListener('click', () => {
      state.config.mode = b.dataset.val;
      work.querySelectorAll(`#${NS}-cfg-mode button`).forEach((x) => x.classList.toggle('is-on', x === b));
    }));
    work.querySelectorAll(`#${NS}-cfg-models button`).forEach((b) => b.addEventListener('click', () => {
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
  function renderSimulatingWork() {
    if (state.stageIdx < 2) return renderKGWork();
    work.innerHTML = workHeaderHtml() + `
      <div class="${NS}-sim">
        <div class="${NS}-sim-head">
          <span class="${NS}-sim-count" id="${NS}-simcount">0</span>
          <span class="${NS}-sim-lbl">agents active</span>
        </div>
        <div class="${NS}-bar"><div class="${NS}-bar-fill" id="${NS}-simbar"></div></div>
        <div class="${NS}-depts" id="${NS}-depts">
          ${DEPTS.map(([n]) => `<div class="${NS}-dept"><span>${n}</span><b>0</b></div>`).join('')}
        </div>
        <div class="${NS}-sim-log" id="${NS}-simlog"></div>
      </div>`;
    wireProgress();
  }

  // Stages 0–1: the knowledge graph forms. Reuses kg-3d.js's mount3DGraph
  // (the same renderer agents.js uses) with mocked node data — full visual
  // fidelity with the real product's "building the world model" moment,
  // without a real backend run.
  let kgHandle = null;
  let kgModal = null;

  function kgTitle() {
    const s = (state.scenario || 'your scenario').trim();
    const words = s.split(/\s+/).slice(0, 5).join(' ');
    return words.length < s.length ? `${words}…` : words;
  }

  function renderKGWork() {
    work.innerHTML = workHeaderHtml() + `
      <div class="${NS}-kg">
        <div class="${NS}-kg-canvas" id="${NS}-kg-canvas"></div>
        <div class="${NS}-kg-overlay">
          <h2>Building <em>${_esc(kgTitle())}</em></h2>
          <p>Forming world model…</p>
        </div>
        <div class="${NS}-kg-legend">
          ${KG_LEGEND.map(([t, c]) => `<span><i style="background:${c}"></i>${t}</span>`).join('')}
        </div>
      </div>`;
    wireProgress();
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
    // Covers STAGES[2..4] (Instantiate agents / Run simulation / Synthesize)
    // — the knowledge-graph stages (0–1) already ran as their own KG-view
    // phase in runSimulation() before this is called.
    const total = DEPTS.reduce((s, [, n]) => s + n, 0);
    const bar = () => el.querySelector(`#${NS}-simbar`);
    const countEl = () => el.querySelector(`#${NS}-simcount`);
    const deptEls = () => el.querySelectorAll(`#${NS}-depts .${NS}-dept b`);
    const log = () => el.querySelector(`#${NS}-simlog`);
    const LOG = [
      'Assigning goals, balance sheets, risk appetites',
      'Round 1–12 · agents trading, adapting, converging',
      'Aggregating micro-behaviour into macro metrics',
    ];
    let t = 0;
    const steps = 46;
    clearInterval(simTimer);
    simTimer = setInterval(() => {
      t += 1;
      const p = t / steps;
      if (bar()) bar().style.width = Math.round(p * 100) + '%';
      if (countEl()) countEl().textContent = Math.round(p * total).toLocaleString();
      deptEls().forEach((b, i) => { b.textContent = Math.round(p * DEPTS[i][1]).toLocaleString(); });
      const li = Math.min(LOG.length - 1, Math.floor(p * LOG.length));
      if (log() && log().dataset.li != li) {
        log().dataset.li = li;
        state.stageIdx = 2 + li; // offset: this loop only drives stages 2..4
        updateProgressHeader();
        const line = document.createElement('div');
        line.className = `${NS}-sim-line`;
        line.textContent = LOG[li];
        log().appendChild(line);
      }
      if (t >= steps) {
        clearInterval(simTimer);
        state.stageIdx = 5;
        updateProgressHeader();
        setTimeout(done, 350);
      }
    }, 55);
  }

  function renderReportWork() {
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

  .st-body{flex:1; display:grid; grid-template-columns:400px 1fr; min-height:0; background:var(--st-paper);}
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

  /* Process card — a mirofish-style running log embedded in the (light)
     thread; deliberately dark/terminal-like to read as "system at work". */
  .st-proc{flex:1; min-width:0; background:#14161d; border:1px solid #262a35; border-radius:14px; padding:.9rem 1rem; color:#c7ccda;}
  .st-proc-head{display:flex; align-items:center; gap:.5rem; font-size:.8rem; font-weight:600; color:#f4f4f5; margin-bottom:.6rem;}
  .st-proc-head i{font-style:normal; color:#f5a35c;}
  .st-proc-steps{display:flex; flex-direction:column; gap:.5rem; margin-bottom:.6rem;}
  .st-proc-step{display:flex; gap:.5rem; align-items:flex-start; animation:st-fade .3s ease;}
  .st-proc-step i{flex:none; font-style:normal; width:16px; height:16px; border-radius:50%; background:#2f6f52;
    color:#bdf5d6; font-size:.6rem; display:flex; align-items:center; justify-content:center; margin-top:1px;}
  .st-proc-step b{display:block; font-size:.8rem; font-weight:600; color:#eceef2;}
  .st-proc-step span{display:block; font-size:.74rem; color:#8b90a0; line-height:1.4; margin-top:.1rem;}
  .st-proc-ticker{display:flex; align-items:center; gap:.5rem; font-family:'JetBrains Mono',monospace; font-size:.72rem;
    color:#9aa0b2; border-top:1px dashed #262a35; padding-top:.6rem;}
  .st-proc-dots{color:#f5a35c; letter-spacing:1px; animation:st-blink 1.2s ease infinite;}
  @keyframes st-blink{0%,100%{opacity:1;}50%{opacity:.35;}}
  .st-proc-time{margin-left:auto; color:#6b7086;}
  .st-proc-done{flex:1; min-width:0; display:flex; align-items:center; gap:.4rem; font-family:'JetBrains Mono',monospace;
    font-size:.76rem; color:#3ecf8e; background:#101a15; border:1px solid #1e3a2c; border-radius:12px; padding:.7rem .9rem;}

  /* Ask-card: anchored above the composer (not stacked into the scrolling
     thread) — question header + options live together as one self-contained
     card; answering clears the slot and echoes the choice as a user bubble. */
  .st-ask:empty{display:none;}
  .st-ask{margin:0 1.4rem .8rem; background:var(--st-card); border:1px solid var(--st-line); border-radius:16px;
    padding:1rem 1.1rem; box-shadow:0 4px 16px rgba(16,17,22,.055);}
  .st-ask-q{font-size:.85rem; font-weight:500; line-height:1.4; margin-bottom:.75rem;}
  .st-ask-opts{display:flex; flex-direction:column; gap:.1rem;}
  .st-ask-opts:not(.st-ask-opts--multi){flex-direction:row; flex-wrap:wrap; gap:.45rem;}
  .st-ask-opt{display:flex; align-items:center; gap:.6rem; width:100%; border:0; background:transparent;
    font:inherit; font-size:.85rem; color:var(--st-ink); padding:.55rem .5rem; border-radius:9px; cursor:pointer;
    text-align:left; transition:.12s;}
  .st-ask-opts:not(.st-ask-opts--multi) .st-ask-opt{width:auto; border:1px solid var(--st-line); background:var(--st-paper);
    padding:.5rem .75rem; border-radius:20px;}
  .st-ask-opt:hover{background:var(--st-accent-bg); color:var(--st-accent);}
  .st-ask-opts:not(.st-ask-opts--multi) .st-ask-opt:hover{border-color:var(--st-accent);}
  .st-ask-box{flex:none; width:17px; height:17px; border:1.5px solid var(--st-line); border-radius:5px; position:relative; transition:.12s;}
  .st-ask-opt.is-on .st-ask-box{background:var(--st-accent); border-color:var(--st-accent);}
  .st-ask-opt.is-on .st-ask-box::after{content:''; position:absolute; left:5px; top:2px; width:4px; height:8px;
    border:solid #fff; border-width:0 2px 2px 0; transform:rotate(45deg);}
  .st-ask-opt.is-on{color:var(--st-accent); font-weight:500;}
  .st-ask-ico{flex:none; font-size:.92rem; line-height:1;}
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
    overflow-y:auto; overflow-x:hidden; padding:1.9rem 2rem; min-height:0; position:relative;}
  .st-work-title{font-family:'JetBrains Mono',monospace; font-size:.66rem; font-weight:600; letter-spacing:.1em;
    text-transform:uppercase; color:var(--st-mut); margin-bottom:.9rem;}

  .st-empty{display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center;
    gap:.9rem; padding:3rem 1.5rem; color:var(--st-mut); max-width:340px; margin:2.5rem auto 0;}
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
  .st-prog{position:relative; max-width:560px; margin:0 auto 1rem;}
  .st-prog-sum{width:100%; display:flex; align-items:center; gap:.6rem; background:var(--st-card);
    border:1px solid var(--st-line); border-radius:11px; padding:.6rem .85rem; cursor:pointer; transition:.15s;}
  .st-prog-sum:hover{border-color:var(--st-accent-soft);}
  .st-prog-ico{flex:none; width:20px; height:20px; border-radius:50%; background:var(--st-accent-bg);
    display:flex; align-items:center; justify-content:center;}
  .st-prog-ico i{width:7px; height:7px; border-radius:50%; background:var(--st-accent); display:block;}
  .st-prog-txt{flex:1; min-width:0; display:flex; align-items:baseline; gap:.5rem; overflow:hidden;}
  .st-prog-txt b{font-size:.84rem; font-weight:600; flex:none;}
  .st-prog-txt span{font-size:.8rem; color:var(--st-mut); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
  .st-prog-chev{flex:none; font-style:normal; color:var(--st-mut); font-size:.7rem; transition:transform .15s;}
  .st-prog-sum[aria-expanded="true"] .st-prog-chev{transform:rotate(180deg);}
  .st-prog-drop{position:absolute; top:calc(100% + 6px); left:0; right:0; z-index:20; background:var(--st-card);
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
  .st-kg{position:relative; margin:1rem -2rem -1.9rem; height:min(56vh, 520px);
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
