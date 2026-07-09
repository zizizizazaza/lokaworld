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
    assumptions: { horizon: 3, delay: 0 },
    resimSeed: 0,                 // bumps on each re-sim to vary numbers
  };

  el.innerHTML = `
    <div class="${NS}-top">
      <div class="${NS}-brand">
        <button class="${NS}-back" id="${NS}-back" aria-label="Back to home"><i>←</i></button>
        <span class="${NS}-logo">LokaWorld</span>
        <nav class="${NS}-phases" aria-label="Progress">
          <span data-phase="scenario">Scenario</span>
          <i class="${NS}-sep">›</i>
          <span data-phase="simulating">Simulating</span>
          <i class="${NS}-sep">›</i>
          <span data-phase="report">Report</span>
        </nav>
      </div>
      <div class="${NS}-lens" role="tablist" aria-label="Perspective" hidden>
        ${Object.entries(LENSES).map(([k, v]) => `
          <button role="tab" data-lens="${k}" class="${k === state.lens ? 'is-on' : ''}">${v.label}</button>
        `).join('')}
      </div>
    </div>

    <div class="${NS}-body">
      <!-- LEFT: conversation -->
      <aside class="${NS}-chat">
        <div class="${NS}-thread" id="${NS}-thread"></div>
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
  const lensBar = el.querySelector(`.${NS}-lens`);
  const input = el.querySelector(`#${NS}-input`);
  const sendBtn = el.querySelector(`#${NS}-send`);

  // ── Chat helpers ───────────────────────────────────────────────────
  function bubble(kind, html) {
    const row = document.createElement('div');
    row.className = `${NS}-msg ${NS}-msg--${kind}`;
    if (kind === 'sys') {
      row.innerHTML = `<span class="${NS}-ava"><i>◆</i></span><div class="${NS}-txt">${html}</div>`;
    } else {
      row.innerHTML = `<div class="${NS}-txt">${html}</div>`;
    }
    thread.appendChild(row);
    thread.scrollTop = thread.scrollHeight;
    return row;
  }

  function chips(items) {
    const wrap = document.createElement('div');
    wrap.className = `${NS}-chips`;
    wrap.innerHTML = items.map(it =>
      `<button class="${NS}-chip" data-act="${it.act}" data-val="${it.val || ''}">${it.label}</button>`
    ).join('');
    thread.appendChild(wrap);
    thread.scrollTop = thread.scrollHeight;
    return wrap;
  }

  function setPhase(p) {
    state.phase = p;
    el.querySelectorAll(`.${NS}-phases [data-phase]`).forEach(s =>
      s.classList.toggle('is-on', s.dataset.phase === p));
    lensBar.hidden = (p !== 'report');
    renderWork();
  }

  // ── Conversation flow ────────────────────────────────────────────────
  function start() {
    thread.innerHTML = '';
    bubble('sys', "Before we simulate — <strong>who's asking?</strong> I'll frame every result for your vantage point.");
    chips([
      { label: '👤 An individual', act: 'role', val: 'individual' },
      { label: '🏛 An organization', act: 'role', val: 'organization' },
    ]);
    setPhase('scenario');
  }

  function onRole(val) {
    state.role = val;
    // Default lens follows role.
    state.lens = val === 'organization' ? 'policymaker' : 'investor';
    el.querySelectorAll(`.${NS}-lens button`).forEach(b =>
      b.classList.toggle('is-on', b.dataset.lens === state.lens));
    bubble('user', val === 'organization' ? 'An organization' : 'An individual');
    bubble('sys', 'Got it. Now describe the scenario in a sentence — or pick a starter.');
    chips(STARTERS.map(s => ({ label: s, act: 'scenario', val: s })));
  }

  function onScenario(text) {
    state.scenario = text;
    bubble('user', text);
    runSimulation();
  }

  function runSimulation() {
    setPhase('simulating');
    const line = bubble('sys', 'Instantiating agents from demographic + firm data…');
    // Drive the workbench progress; when it finishes, produce the report.
    animateSimulation(() => {
      line.querySelector(`.${NS}-txt`).innerHTML =
        'Ran <strong>2,400 agents</strong> across 12 rounds. Report is on the right →';
      setPhase('report');
      const lens = LENSES[state.lens];
      bubble('sys', `Framed for a <strong>${lens.label.toLowerCase()}</strong>. Switch perspective up top anytime, or keep steering below.`);
      chips([
        { label: 'What if the rollout slips a year?', act: 'delay', val: '12' },
        { label: 'Compare to no policy', act: 'ask', val: 'compare' },
        { label: 'Who benefits most?', act: 'ask', val: 'who' },
      ]);
    });
  }

  function onLens(k) {
    if (k === state.lens) return;
    state.lens = k;
    el.querySelectorAll(`.${NS}-lens button`).forEach(b =>
      b.classList.toggle('is-on', b.dataset.lens === k));
    renderWork();
    bubble('sys', `Reframed for a <strong>${LENSES[k].label.toLowerCase()}</strong> — same simulation, different lens.`);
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
    if (state.phase === 'scenario' && !state.role) {
      // Treat free text as a scenario, assume individual.
      onRole('individual');
      onScenario(text);
      return;
    }
    if (state.phase === 'scenario') { onScenario(text); return; }
    // In report phase, free text is a follow-up → light re-sim.
    bubble('user', text);
    resim('applying your follow-up');
  }

  // ── Event wiring (delegated) ──────────────────────────────────────────
  thread.addEventListener('click', (e) => {
    const chip = e.target.closest(`.${NS}-chip`);
    if (!chip) return;
    const { act, val } = chip.dataset;
    // Consume the chip row so it can't be re-clicked.
    const row = chip.closest(`.${NS}-chips`);
    if (act === 'role') { row.remove(); onRole(val); }
    else if (act === 'scenario') { row.remove(); onScenario(val); }
    else if (act === 'delay') {
      row.remove();
      bubble('user', 'Delay the rollout by a year');
      state.assumptions.delay = 12;
      renderWork();
      resim('rollout delayed 12 months');
    } else if (act === 'ask') {
      row.remove();
      bubble('user', chip.textContent);
      const lens = LENSES[state.lens];
      bubble('sys', lens.insight);
    }
  });

  lensBar.addEventListener('click', (e) => {
    const b = e.target.closest('button[data-lens]');
    if (b) onLens(b.dataset.lens);
  });

  sendBtn.addEventListener('click', submitInput);
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submitInput(); }
  });
  input.addEventListener('input', () => {
    input.style.height = 'auto';
    input.style.height = Math.min(input.scrollHeight, 120) + 'px';
  });

  // ── Workbench rendering (phase-dependent) ─────────────────────────────
  function renderWork() {
    if (state.phase === 'scenario') return renderScenarioWork();
    if (state.phase === 'simulating') return renderSimulatingWork();
    return renderReportWork();
  }

  function renderScenarioWork() {
    work.innerHTML = `
      <div class="${NS}-plan">
        <div class="${NS}-plan-head">
          <div>
            <h3>Simulation plan</h3>
            <p>5 stages · runs the moment you describe a scenario on the left.</p>
          </div>
          <span class="${NS}-plan-badge">ready</span>
        </div>
        <div class="${NS}-plan-list">
          ${STAGES.map((s, i) => `
            <div class="${NS}-plan-row${i === 0 ? ' is-next' : ''}">
              <span class="${NS}-plan-n">${s.n}</span>
              <div class="${NS}-plan-body">
                <div class="${NS}-plan-name">${s.name}</div>
                <div class="${NS}-plan-out">${s.out}</div>
              </div>
              <span class="${NS}-plan-status">${i === 0 ? 'next up' : 'queued'}</span>
            </div>
          `).join('')}
        </div>
      </div>`;
  }

  let simTimer = null;
  const DEPTS = [
    ['Households', 640], ['Banks', 210], ['Fintech firms', 480],
    ['Regulator', 60], ['Exchanges', 320], ['Merchants', 490],
  ];
  function renderSimulatingWork() {
    work.innerHTML = `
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
  }

  function animateSimulation(done) {
    const total = DEPTS.reduce((s, [, n]) => s + n, 0);
    const bar = () => el.querySelector(`#${NS}-simbar`);
    const countEl = () => el.querySelector(`#${NS}-simcount`);
    const deptEls = () => el.querySelectorAll(`#${NS}-depts .${NS}-dept b`);
    const log = () => el.querySelector(`#${NS}-simlog`);
    const LOG = [
      'Sampling 2,400 agents from HK demographic microdata',
      'Assigning goals, balance sheets, risk appetites',
      'Building the market interaction graph',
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
        const line = document.createElement('div');
        line.className = `${NS}-sim-line`;
        line.textContent = LOG[li];
        log().appendChild(line);
      }
      if (t >= steps) { clearInterval(simTimer); setTimeout(done, 350); }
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

    work.innerHTML = `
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
  .st-top{display:flex; align-items:center; justify-content:space-between;
    padding:.7rem 1.4rem; border-bottom:1px solid var(--st-line); background:var(--st-paper); flex:none;}
  body.st-studio-active .flow-nav{display:none !important;}
  .st-brand{display:flex; align-items:center; gap:.75rem;}
  .st-back{border:1px solid var(--st-line); background:var(--st-card); width:28px; height:28px; border-radius:8px;
    cursor:pointer; color:var(--st-ink); display:flex; align-items:center; justify-content:center; font-size:.95rem; transition:.15s;}
  .st-back:hover{border-color:var(--st-accent); color:var(--st-accent);}
  .st-back i{font-style:normal;}
  .st-logo{font-family:'Source Serif 4',Georgia,serif; font-size:1.05rem; font-weight:600;}
  .st-phases{display:flex; align-items:center; gap:.4rem; font-size:.8rem; color:var(--st-mut);}
  .st-phases .is-on{color:var(--st-ink); font-weight:500;}
  .st-sep{font-style:normal; color:var(--st-line);}
  .st-lens{display:flex; gap:2px; background:var(--st-card); border:1px solid var(--st-line);
    border-radius:9px; padding:3px;}
  .st-lens button{border:0; background:none; font:inherit; font-size:.8rem; color:var(--st-mut);
    padding:4px 11px; border-radius:6px; cursor:pointer; transition:.15s;}
  .st-lens button.is-on{background:var(--st-accent-bg); color:var(--st-accent); font-weight:500;}

  .st-body{flex:1; display:grid; grid-template-columns:340px 1fr; min-height:0;}
  .st-chat{border-right:1px solid var(--st-line); display:flex; flex-direction:column; min-height:0; background:var(--st-paper);}
  .st-thread{flex:1; overflow-y:auto; padding:1.2rem 1rem; display:flex; flex-direction:column; gap:.85rem;}
  .st-msg{display:flex; gap:.55rem; max-width:100%;}
  .st-msg--sys .st-txt{background:var(--st-card); border:1px solid var(--st-line); color:var(--st-ink);
    border-radius:3px 12px 12px 12px;}
  .st-msg--user{justify-content:flex-end;}
  .st-msg--user .st-txt{background:var(--st-accent); color:#fff; border-radius:12px 12px 3px 12px; max-width:80%;}
  .st-txt{font-size:.86rem; line-height:1.5; padding:.55rem .7rem;}
  .st-txt strong{font-weight:600;}
  .st-ava{width:22px; height:22px; flex:none; border-radius:50%; background:var(--st-accent-bg);
    color:var(--st-accent); display:flex; align-items:center; justify-content:center; font-size:.6rem;}
  .st-chips{display:flex; flex-wrap:wrap; gap:.4rem; padding-left:1.75rem;}
  .st-chip{border:1px solid var(--st-line); background:var(--st-card); font:inherit; font-size:.8rem;
    color:var(--st-ink); padding:.4rem .7rem; border-radius:16px; cursor:pointer; text-align:left; transition:.15s;}
  .st-chip:hover{border-color:var(--st-accent); color:var(--st-accent);}
  .st-composer{flex:none; border-top:1px solid var(--st-line); padding:.7rem; display:flex; gap:.5rem; align-items:flex-end;}
  .st-composer textarea{flex:1; resize:none; border:1px solid var(--st-line); border-radius:9px;
    background:var(--st-card); padding:.55rem .65rem; font:inherit; font-size:.85rem; line-height:1.4; color:var(--st-ink); outline:none;}
  .st-composer textarea:focus{border-color:var(--st-accent);}
  .st-composer button{flex:none; width:34px; height:34px; border:0; border-radius:8px; background:var(--st-accent);
    color:#fff; font-size:1rem; cursor:pointer; display:flex; align-items:center; justify-content:center;}
  .st-composer button i{font-style:normal;}

  .st-work{overflow-y:auto; padding:1.6rem; min-height:0;}
  .st-plan{max-width:560px; margin:0 auto;}
  .st-plan-head{display:flex; align-items:flex-start; justify-content:space-between; gap:1rem; margin-bottom:1.1rem;}
  .st-plan-head h3{font-family:'Source Serif 4',Georgia,serif; font-size:1.25rem; font-weight:500; margin:0 0 .2rem;}
  .st-plan-head p{font-size:.83rem; color:var(--st-mut); margin:0; max-width:360px; line-height:1.5;}
  .st-plan-badge{flex:none; font-size:.72rem; padding:.25rem .6rem; border-radius:12px; background:var(--st-accent-bg); color:var(--st-accent);}
  .st-plan-list{display:flex; flex-direction:column; gap:.5rem;}
  .st-plan-row{display:flex; align-items:center; gap:.85rem; background:var(--st-card); border:1px solid var(--st-line);
    border-radius:11px; padding:.75rem .9rem; transition:.15s;}
  .st-plan-row.is-next{border-color:var(--st-accent-soft); background:#fbfcff;}
  .st-plan-n{flex:none; width:30px; height:30px; border-radius:8px; background:var(--st-paper); border:1px solid var(--st-line);
    display:flex; align-items:center; justify-content:center; font-family:'JetBrains Mono',monospace; font-size:.78rem; color:var(--st-mut);}
  .st-plan-row.is-next .st-plan-n{background:var(--st-accent); border-color:var(--st-accent); color:#fff;}
  .st-plan-body{flex:1; min-width:0;}
  .st-plan-name{font-size:.92rem; font-weight:500; line-height:1.2;}
  .st-plan-out{font-size:.78rem; color:var(--st-mut); margin-top:.15rem;}
  .st-plan-status{flex:none; font-size:.72rem; color:var(--st-mut); font-variant-numeric:tabular-nums;}
  .st-plan-row.is-next .st-plan-status{color:var(--st-accent);}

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
