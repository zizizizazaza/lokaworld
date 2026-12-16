/**
 * studio_sandbox.js — Modern Spatial Canvas Sandbox (2026 Apple / Figma / Linear aesthetic)
 *   Step 1: Ultra-clean playful "What if...?" entry
 *   Step 2: Full-bleed spatial sandbox canvas with floating frosted-glass panels,
 *           custom iOS-style pill sliders, interactive actor bubbles, and drag-and-drop shock pills
 *   Step 3: Live glowing timeline beats on the canvas → sleek floating result card + tweak & re-run
 */

const PRESETS = [
  {
    id: 'solo',
    keywords: ['solo', 'one-person', 'business', 'saas', '5,000', '5000', 'startup', '一人', '副业', '创业'],
    ico: '🚀',
    tint: 'indigo',
    title: 'You start a one-person business with $5,000',
    prompt: 'If you start a one-person business with $5,000, 0 followers, and 15 spare hours/week, what happens in 12 months?',
    horizonUnit: 'Month',
    horizonMax: 12,
    center: { ico: '🧑‍💻', role: 'PROTAGONIST', name: 'Solo Founder', sub: '$5K · 0 followers · 15h/wk' },
    params: [
      { id: 'capital', label: 'Starting capital', min: 1, max: 50, step: 1, val: 5, fmt: (v) => `$${v}K` },
      { id: 'hours', label: 'Weekly hours', min: 5, max: 40, step: 1, val: 15, fmt: (v) => `${v} hrs` },
      { id: 'audience', label: 'Starting followers', min: 0, max: 50, step: 1, val: 0, fmt: (v) => (v === 0 ? '0' : `${v}K`) },
    ],
    actors: [
      { id: 'clones', ico: '🤖', name: 'AI Clone Rivals', count: 55, role: 'Clone simple tools in 48h', impact: -18 },
      { id: 'smbs', ico: '🏪', name: 'Local SMB Owners', count: 54, role: 'Pay for Friday-ready bots', impact: +24 },
      { id: 'buyers', ico: '🧐', name: 'Skeptical Buyers', count: 50, role: 'Demand proof & refunds', impact: -10 },
      { id: 'algo', ico: '📉', name: 'Social Algorithms', count: 41, role: 'Throttle cold-start links', impact: -12 },
    ],
    branches: [
      { id: 'services', label: 'Custom SMB Services → Product', baseWin: 90 },
      { id: 'saas', label: 'Standalone Micro-SaaS', baseWin: 6 },
      { id: 'templates', label: 'Paid Digital Templates', baseWin: 4 },
    ],
    shocks: [
      { id: 'burnout', ico: '🔥', label: 'Month 5 Burnout', desc: '-40% solo output', effect: -14 },
      { id: 'viral', ico: '✨', label: 'Viral Demo Post', desc: '+15K organic reach', effect: +16 },
      { id: 'pricewar', ico: '💸', label: '50% Price Undercut', desc: 'Rivals slash prices', effect: -11 },
    ],
    beats: [
      { m: 2, actor: 'clones', text: '46 of 55 AI rivals ship cheaper clones within 48 hours of Micro-SaaS launch.' },
      { m: 5, actor: 'smbs', text: '51 of 54 local SMB owners skip subscriptions and sign $2,500/mo custom bot deals.' },
      { m: 8, actor: 'buyers', text: 'Zero-follower template links lose reach; skeptical buyers ask for verified reviews.' },
      { m: 12, actor: 'smbs', text: '30.6% of service founders productize repeated workflows — reaching $84,570 median net worth.' },
    ],
  },
  {
    id: 'robotaxi',
    keywords: ['robotaxi', 'uber', 'taxi', 'city', 'driver', '无人驾驶', '网约车', '出租车'],
    ico: '🚕',
    tint: 'amber',
    title: 'Every taxi turns into a robotaxi overnight',
    prompt: 'If a 5-million-person city replaces all 60,000 ride-hailing drivers with 50%-cheaper robotaxis overnight, what happens in 12 months?',
    horizonUnit: 'Month',
    horizonMax: 12,
    center: { ico: '🚘', role: 'SHOCK CORE', name: '24/7 Robotaxi Fleet', sub: '50% fare cut · 60K displaced' },
    params: [
      { id: 'farecut', label: 'Fare reduction', min: 15, max: 70, step: 5, val: 50, fmt: (v) => `-${v}%` },
      { id: 'empty', label: 'Empty cruising', min: 5, max: 45, step: 5, val: 25, fmt: (v) => `${v}%` },
      { id: 'speed', label: 'Fleet rollout', min: 10, max: 100, step: 10, val: 100, fmt: (v) => `${v}%` },
    ],
    actors: [
      { id: 'drivers', ico: '🧑‍✈️', name: 'Displaced Drivers', count: 60, role: '60K shift to gig & logistics', impact: -18 },
      { id: 'couriers', ico: '🛵', name: 'Delivery Couriers', count: 45, role: 'Hourly pay drops 8%–18%', impact: -12 },
      { id: 'parking', ico: '🅿️', name: 'Parking Garages', count: 45, role: 'Occupancy drops 78% → 45%', impact: -14 },
      { id: 'nightlife', ico: '🍸', name: 'Bars & Nightlife', count: 50, role: '+3% to +9% late-night spend', impact: +15 },
    ],
    branches: [
      { id: 'unregulated', label: 'Uncapped 24/7 Cruising', baseWin: 58 },
      { id: 'curbfee', label: 'Congestion + Curb Fee', baseWin: 28 },
      { id: 'retrain', label: 'Driver Transition Fund', baseWin: 14 },
    ],
    shocks: [
      { id: 'strike', ico: '🚧', label: 'Curbside Protest', desc: '60-day rollout pause', effect: -15 },
      { id: 'charging', ico: '⚡', label: 'Garage → EV Hubs', desc: 'Garages pivot to charging', effect: +12 },
      { id: 'crash', ico: '🌧️', label: 'Rain Incident', desc: '-25% rider trust for 60d', effect: -18 },
    ],
    beats: [
      { m: 1, actor: 'drivers', text: 'Riders save $1.07B/yr on fares; taxi medallion values plunge 60%–85%.' },
      { m: 3, actor: 'couriers', text: '30% of displaced drivers flood food delivery, pushing active pay down 8%–18%.' },
      { m: 6, actor: 'parking', text: 'Two-car families sell second cars; downtown parking occupancy drops to 40%–50%.' },
      { m: 12, actor: 'nightlife', text: 'Nightlife grows +3% to +9%, while 55%–70% of former drivers still earn 15%–25% less.' },
    ],
  },
  {
    id: 'outage',
    keywords: ['offline', 'outage', 'blackout', '30 days', 'cloud', 'hospital', '宕机', '断网', '停机'],
    ico: '🔌',
    tint: 'rose',
    title: 'Every cloud AI service goes offline for 30 days',
    prompt: 'If every major cloud AI service — medical triage, bank fraud APIs, and security models — went offline globally for 30 days, what happens?',
    horizonUnit: 'Day',
    horizonMax: 30,
    center: { ico: '🌐', role: 'OUTAGE CORE', name: 'Global Cloud AI Off', sub: 'Zero APIs · 30-day blackout' },
    params: [
      { id: 'duration', label: 'Outage length', min: 5, max: 60, step: 5, val: 30, fmt: (v) => `${v} days` },
      { id: 'drills', label: 'Manual drills ready', min: 0, max: 100, step: 10, val: 10, fmt: (v) => `${v}%` },
      { id: 'local', label: 'Local backup models', min: 0, max: 80, step: 10, val: 15, fmt: (v) => `${v}%` },
    ],
    actors: [
      { id: 'er', ico: '🏥', name: 'Hospital ER Triage', count: 50, role: 'Wait times 2× within hours', impact: -25 },
      { id: 'banks', ico: '🏦', name: 'Bank Fraud Desks', count: 50, role: 'Detection falls 90% → 55%', impact: -20 },
      { id: 'cyber', ico: '🛡️', name: 'Cyber Defense / SOC', count: 50, role: 'Phishing +300%, defense 4× slower', impact: -22 },
      { id: 'labs', ico: '🧬', name: 'Biomed & Companions', count: 50, role: 'Lab output -60%; usage -95%', impact: -12 },
    ],
    branches: [
      { id: 'no_prep', label: 'Status Quo (No Manual Drills)', baseWin: 74 },
      { id: 'drilled', label: 'Rehearsed Manual Fallback (<$900M)', baseWin: 18 },
      { id: 'hybrid', label: 'Local On-Prem Backup Models', baseWin: 8 },
    ],
    shocks: [
      { id: 'phish', ico: '🎣', label: 'Phishing Wave', desc: 'Hits silent fraud desks Day 3', effect: -18 },
      { id: 'paper', ico: '📋', label: 'Paper ER Protocols', desc: 'Cuts ER backlog by 30%', effect: +14 },
      { id: 'panic', ico: '⏸️', label: 'Clearing Freeze', desc: '48-hr manual review queue', effect: -16 },
    ],
    beats: [
      { m: 1, actor: 'er', text: 'Within hours: AI scan triage vanishes; ER wait times double ($4.8B direct hit).' },
      { m: 3, actor: 'banks', text: 'Day 1–3: Bank fraud alarms go eerily quiet as detection drops from 90% to 55%.' },
      { m: 10, actor: 'cyber', text: 'Day 7–10: Phishing surges +300% because attackers need no approval committees.' },
      { m: 30, actor: 'labs', text: 'Day 30: Global loss reaches $25B–$33B vs. under $900M to rehearse manual backups.' },
    ],
  },
];

function pickPreset(promptText) {
  const lower = (promptText || '').toLowerCase();
  for (const p of PRESETS) {
    if (p.keywords.some((k) => lower.includes(k))) return p;
  }
  return PRESETS[0];
}

export function mountSandboxHome({ homeEl, esc, onRunRealBackend, onWatchReplay }) {
  let step = 'entry'; // 'entry' | 'sandbox'
  let currentPrompt = '';
  let preset = PRESETS[0];
  let paramVals = {};
  let activeActors = new Set();
  let activeBranches = new Set();
  let droppedShocks = [];
  let twinAttached = false;
  let runState = 'idle'; // 'idle' | 'running' | 'done'
  let runTimer = null;
  let activeBeatIdx = -1;

  function loadScenario(promptText) {
    currentPrompt = promptText.trim();
    preset = pickPreset(currentPrompt);
    paramVals = {};
    preset.params.forEach((p) => { paramVals[p.id] = p.val; });
    activeActors = new Set(preset.actors.map((a) => a.id));
    activeBranches = new Set(preset.branches.map((b) => b.id));
    droppedShocks = [];
    twinAttached = false;
    runState = 'idle';
    activeBeatIdx = -1;
    clearInterval(runTimer);
    step = 'sandbox';
    render();
  }

  function computeOutcome() {
    const enabledBranches = preset.branches.filter((b) => activeBranches.has(b.id));
    if (!enabledBranches.length) return [];
    let delta = twinAttached ? 6 : 0;
    preset.actors.forEach((a) => {
      if (!activeActors.has(a.id)) delta -= a.impact * 0.35;
    });
    droppedShocks.forEach((sid) => {
      const sh = preset.shocks.find((s) => s.id === sid);
      if (sh) delta += sh.effect * 0.45;
    });
    const firstParam = preset.params[0];
    if (firstParam) {
      const norm = (paramVals[firstParam.id] - firstParam.val) / Math.max(1, firstParam.max - firstParam.min);
      delta += norm * 14;
    }
    const raw = enabledBranches.map((b, i) => {
      const shift = i === 0 ? delta : -delta / Math.max(1, enabledBranches.length - 1);
      return Math.max(4, Math.round(b.baseWin + shift));
    });
    const sum = raw.reduce((a, b) => a + b, 0) || 1;
    return enabledBranches.map((b, i) => ({
      label: b.label,
      pct: Math.round((raw[i] / sum) * 1000) / 10,
    })).sort((a, b) => b.pct - a.pct);
  }

  function renderEntry() {
    homeEl.innerHTML = `
      <div class="mx-entry">
        <h1 class="mx-title">What if<span class="mx-q">...?</span></h1>
        <div class="mx-composer">
          <textarea id="mx-input" rows="2" placeholder="If I start a one-person business with $5,000, what happens in 12 months?">${esc(currentPrompt)}</textarea>
          <div class="mx-comp-bar">
            <span class="mx-hint">Type a question to unpack your interactive world</span>
            <button type="button" class="mx-cta" id="mx-enter">Open Sandbox <span>&rarr;</span></button>
          </div>
        </div>
        <div class="mx-cards">
          ${PRESETS.map((p) => `
            <button type="button" class="mx-card is-${p.tint}" data-preset="${esc(p.prompt)}">
              <span class="mx-card-ico">${p.ico}</span>
              <span class="mx-card-title">${esc(p.title)}</span>
            </button>`).join('')}
        </div>
        <button type="button" class="mx-replay" id="mx-replay">&#9654; Watch a live 100-agent replay</button>
      </div>`;

    const inp = homeEl.querySelector('#mx-input');
    const go = () => loadScenario(inp.value.trim() || PRESETS[0].prompt);
    homeEl.querySelector('#mx-enter').addEventListener('click', go);
    inp.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); go(); } });
    homeEl.querySelectorAll('[data-preset]').forEach((b) => b.addEventListener('click', () => loadScenario(b.dataset.preset)));
    homeEl.querySelector('#mx-replay').addEventListener('click', () => onWatchReplay && onWatchReplay());
  }

  function renderSandbox() {
    const activeActorTotal = preset.actors.filter((a) => activeActors.has(a.id)).reduce((s, a) => s + a.count, 0);
    const beat = activeBeatIdx >= 0 ? preset.beats[activeBeatIdx] : null;
    const outcomes = runState === 'done' ? computeOutcome() : [];

    homeEl.innerHTML = `
      <div class="mx-canvas-shell">
        <!-- FLOATING TOP BAR -->
        <header class="mx-top">
          <button type="button" class="mx-back" id="mx-back">&larr; What if...?</button>
          <div class="mx-scn-pill" title="${esc(currentPrompt)}">${esc(currentPrompt)}</div>
          <div class="mx-pills-right">
            <span class="mx-stat-pill"><i class="mx-live-dot${runState === 'running' ? ' is-run' : ''}"></i>${activeActorTotal} actors</span>
            ${droppedShocks.length ? `<span class="mx-stat-pill is-shock">${droppedShocks.length} ${droppedShocks.length === 1 ? 'shock' : 'shocks'}</span>` : ''}
          </div>
        </header>

        <!-- MAIN SPATIAL WORKSPACE -->
        <div class="mx-stage-grid">
          <!-- LEFT FLOATING ISLAND: PARAMETERS -->
          <aside class="mx-island">
            <div class="mx-island-title">Tune the World</div>
            <div class="mx-sliders">
              ${preset.params.map((p) => {
                const v = paramVals[p.id];
                const pct = Math.round(((v - p.min) / Math.max(1, p.max - p.min)) * 100);
                return `
                <div class="mx-slider-row">
                  <div class="mx-slider-meta"><span>${esc(p.label)}</span><b data-pval="${p.id}">${esc(p.fmt(v))}</b></div>
                  <div class="mx-pill-track" style="--p:${pct}%">
                    <div class="mx-pill-fill" data-pfill="${p.id}" style="width:${pct}%"></div>
                    <input type="range" min="${p.min}" max="${p.max}" step="${p.step}" value="${v}" data-param="${p.id}">
                  </div>
                </div>`;
              }).join('')}
            </div>

            <div class="mx-twin-card${twinAttached ? ' is-on' : ''}">
              <div class="mx-twin-row">
                <div>
                  <b>Loka Twin</b>
                  <span>${twinAttached ? 'Synced behavioral model' : 'Optional · chat.loka.global'}</span>
                </div>
                <button type="button" class="mx-toggle${twinAttached ? ' is-on' : ''}" id="mx-twin-toggle" aria-pressed="${twinAttached}"><i></i></button>
              </div>
              ${twinAttached ? `<a class="mx-twin-link" href="https://chat.loka.global/" target="_blank" rel="noopener">Manage Twin on chat.loka.global &nearr;</a>` : ''}
            </div>
          </aside>

          <!-- CENTER SPATIAL CANVAS -->
          <section class="mx-canvas" id="mx-dropzone">
            <div class="mx-canvas-hint">Click any actor to toggle &middot; Drag shock pills onto the canvas</div>

            <div class="mx-world">
              <svg class="mx-curves" viewBox="0 0 640 360" preserveAspectRatio="none" aria-hidden="true">
                <defs>
                  <linearGradient id="mxLineGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                    <stop offset="0%" stop-color="#6366f1" stop-opacity="0.55" />
                    <stop offset="100%" stop-color="#ec4899" stop-opacity="0.45" />
                  </linearGradient>
                </defs>
                <path d="M 320 180 Q 220 110 135 82" class="mx-curve${activeActors.has(preset.actors[0].id) ? ' is-on' : ''}" />
                <path d="M 320 180 Q 420 110 505 82" class="mx-curve${activeActors.has(preset.actors[1].id) ? ' is-on' : ''}" />
                <path d="M 320 180 Q 220 250 135 278" class="mx-curve${activeActors.has(preset.actors[2].id) ? ' is-on' : ''}" />
                <path d="M 320 180 Q 420 250 505 278" class="mx-curve${activeActors.has(preset.actors[3].id) ? ' is-on' : ''}" />
              </svg>

              <div class="mx-hub${twinAttached ? ' is-twin' : ''}${runState === 'running' ? ' is-pulse' : ''}">
                <div class="mx-hub-ico">${twinAttached ? '🧬' : preset.center.ico}</div>
                <div class="mx-hub-tag">${twinAttached ? 'Loka Twin' : esc(preset.center.role)}</div>
                <b>${twinAttached ? 'My Behavioral Twin' : esc(preset.center.name)}</b>
                <span>${esc(preset.center.sub)}</span>
              </div>

              ${preset.actors.map((a, idx) => {
                const on = activeActors.has(a.id);
                const lit = beat && beat.actor === a.id;
                return `
                <button type="button" class="mx-node pos-${idx}${on ? ' is-on' : ' is-off'}${lit ? ' is-lit' : ''}" data-actor="${a.id}">
                  <div class="mx-node-top">
                    <span class="mx-node-ico">${a.ico}</span>
                    <span class="mx-node-cnt">${on ? a.count : 'Off'}</span>
                  </div>
                  <b>${esc(a.name)}</b>
                  <p>${esc(a.role)}</p>
                </button>`;
              }).join('')}
            </div>

            <!-- Active dropped shocks dock -->
            <div class="mx-shock-dock">
              ${droppedShocks.length
                ? droppedShocks.map((sid) => {
                    const sh = preset.shocks.find((x) => x.id === sid);
                    return `<span class="mx-dock-pill">${sh.ico} ${esc(sh.label)} <button type="button" data-rm-shock="${sid}" aria-label="Remove">&times;</button></span>`;
                  }).join('')
                : `<span class="mx-dock-empty">Drop a shock pill here to stress-test the simulation</span>`}
            </div>

            ${beat ? `
              <div class="mx-beat">
                <span class="mx-beat-pill">${preset.horizonUnit} ${beat.m} / ${preset.horizonMax}</span>
                <p>${esc(beat.text)}</p>
              </div>` : ''}

            ${runState === 'done' ? `
              <div class="mx-result">
                <div class="mx-res-top">
                  <b>Simulation Outcome</b>
                  <div class="mx-res-btns">
                    <button type="button" class="mx-ghost-btn" id="mx-rerun">↺ Tweak</button>
                    <button type="button" class="mx-solid-btn" id="mx-real-run">Run Full Engine &rarr;</button>
                  </div>
                </div>
                <div class="mx-res-list">
                  ${outcomes.map((o, i) => `
                    <div class="mx-res-row">
                      <span>${esc(o.label)}</span>
                      <div class="mx-res-track"><div class="mx-res-bar${i === 0 ? ' is-win' : ''}" style="width:${Math.max(4, o.pct)}%"></div></div>
                      <b>${o.pct.toFixed(1)}%</b>
                    </div>`).join('')}
                </div>
              </div>` : ''}
          </section>

          <!-- RIGHT FLOATING ISLAND: PATHS & DRAGGABLE SHOCKS -->
          <aside class="mx-island">
            <div class="mx-island-title">Compare Paths</div>
            <div class="mx-paths">
              ${preset.branches.map((b) => {
                const on = activeBranches.has(b.id);
                return `
                <button type="button" class="mx-path${on ? ' is-on' : ''}" data-branch="${b.id}">
                  <span class="mx-check">${on ? '✓' : ''}</span>
                  <span>${esc(b.label)}</span>
                </button>`;
              }).join('')}
            </div>

            <div class="mx-island-title" style="margin-top:20px;">Inject Shocks <em>Drag</em></div>
            <div class="mx-shocks">
              ${preset.shocks.map((sh) => {
                const used = droppedShocks.includes(sh.id);
                return `
                <div class="mx-shock${used ? ' is-used' : ''}" draggable="true" data-shock="${sh.id}">
                  <span class="mx-shock-ico">${sh.ico}</span>
                  <div>
                    <b>${esc(sh.label)}</b>
                    <span>${esc(sh.desc)}</span>
                  </div>
                </div>`;
              }).join('')}
            </div>

            <button type="button" class="mx-cta mx-run-btn${runState === 'running' ? ' is-busy' : ''}" id="mx-launch" ${runState === 'running' ? 'disabled' : ''}>
              ${runState === 'running' ? 'Simulating...' : 'Run Simulation →'}
            </button>
          </aside>
        </div>
      </div>`;

    homeEl.querySelector('#mx-back').addEventListener('click', () => {
      clearInterval(runTimer);
      step = 'entry';
      render();
    });

    homeEl.querySelectorAll('[data-param]').forEach((inp) => inp.addEventListener('input', () => {
      const id = inp.dataset.param;
      const p = preset.params.find((x) => x.id === id);
      paramVals[id] = Number(inp.value);
      const pct = Math.round(((paramVals[id] - p.min) / Math.max(1, p.max - p.min)) * 100);
      const valEl = homeEl.querySelector(`[data-pval="${id}"]`);
      if (valEl) valEl.textContent = p.fmt(paramVals[id]);
      const fillEl = homeEl.querySelector(`[data-pfill="${id}"]`);
      if (fillEl) fillEl.style.width = `${pct}%`;
    }));

    homeEl.querySelector('#mx-twin-toggle').addEventListener('click', () => {
      twinAttached = !twinAttached;
      renderSandbox();
    });

    homeEl.querySelectorAll('[data-actor]').forEach((b) => b.addEventListener('click', () => {
      const id = b.dataset.actor;
      if (activeActors.has(id) && activeActors.size > 1) activeActors.delete(id);
      else activeActors.add(id);
      renderSandbox();
    }));

    homeEl.querySelectorAll('[data-branch]').forEach((b) => b.addEventListener('click', () => {
      const id = b.dataset.branch;
      if (activeBranches.has(id) && activeBranches.size > 1) activeBranches.delete(id);
      else activeBranches.add(id);
      renderSandbox();
    }));

    const addShock = (sid) => {
      if (!droppedShocks.includes(sid)) {
        droppedShocks.push(sid);
        renderSandbox();
      }
    };

    homeEl.querySelectorAll('[data-shock]').forEach((el) => {
      el.addEventListener('dragstart', (e) => e.dataTransfer.setData('text/plain', el.dataset.shock));
      el.addEventListener('click', () => addShock(el.dataset.shock));
    });

    const dropzone = homeEl.querySelector('#mx-dropzone');
    dropzone.addEventListener('dragover', (e) => { e.preventDefault(); dropzone.classList.add('is-over'); });
    dropzone.addEventListener('dragleave', () => dropzone.classList.remove('is-over'));
    dropzone.addEventListener('drop', (e) => {
      e.preventDefault();
      dropzone.classList.remove('is-over');
      const sid = e.dataTransfer.getData('text/plain');
      if (sid) addShock(sid);
    });

    homeEl.querySelectorAll('[data-rm-shock]').forEach((b) => b.addEventListener('click', () => {
      droppedShocks = droppedShocks.filter((x) => x !== b.dataset.rmShock);
      renderSandbox();
    }));

    homeEl.querySelector('#mx-launch').addEventListener('click', () => {
      clearInterval(runTimer);
      runState = 'running';
      activeBeatIdx = 0;
      renderSandbox();
      runTimer = setInterval(() => {
        activeBeatIdx += 1;
        if (activeBeatIdx >= preset.beats.length) {
          clearInterval(runTimer);
          activeBeatIdx = preset.beats.length - 1;
          runState = 'done';
        }
        renderSandbox();
      }, 800);
    });

    homeEl.querySelector('#mx-rerun')?.addEventListener('click', () => {
      runState = 'idle';
      activeBeatIdx = -1;
      renderSandbox();
    });

    homeEl.querySelector('#mx-real-run')?.addEventListener('click', () => {
      const cfg = preset.params.map((p) => `${p.label}=${p.fmt(paramVals[p.id])}`).join(', ');
      const shocksTxt = droppedShocks.length ? ` | Shocks: ${droppedShocks.join(', ')}` : '';
      const twinTxt = twinAttached ? ' | Protagonist: My Loka Twin (chat.loka.global)' : '';
      onRunRealBackend && onRunRealBackend(`${currentPrompt}\n\n[Sandbox Config: ${cfg}${shocksTxt}${twinTxt}]`);
    });
  }

  function render() {
    if (step === 'entry') renderEntry();
    else renderSandbox();
  }

  render();
  return { destroy: () => clearInterval(runTimer) };
}

export const SANDBOX_CSS = `
  .st-home{
    background:
      radial-gradient(680px 420px at 18% 12%, rgba(99,102,241,.10), transparent 68%),
      radial-gradient(560px 380px at 84% 16%, rgba(244,114,182,.09), transparent 68%),
      radial-gradient(600px 420px at 52% 90%, rgba(56,189,248,.08), transparent 68%),
      #f8f9fc !important;
    padding:22px 2.5vw 32px !important;
    align-items:stretch !important;
    font-family:'Inter',system-ui,-apple-system,sans-serif !important;
  }

  /* STEP 1: ENTRY */
  .mx-entry{max-width:780px; width:100%; margin:clamp(44px,11vh,112px) auto 0; display:flex; flex-direction:column; align-items:center; text-align:center;}
  .mx-title{font-family:'Familjen Grotesk','Inter Tight',sans-serif; font-weight:700; font-size:clamp(3.6rem,6.8vw,5.4rem); line-height:1; letter-spacing:-.045em; color:#0f172a; margin:0;}
  .mx-q{display:inline-block; background:linear-gradient(125deg,#4f46e5 0%,#ec4899 58%,#f59e0b 100%); -webkit-background-clip:text; background-clip:text; color:transparent; transform:rotate(-3deg); margin-left:2px;}
  .mx-composer{width:100%; max-width:700px; margin-top:28px; background:rgba(255,255,255,.9); backdrop-filter:blur(16px); border:1px solid rgba(15,23,42,.07); border-radius:24px; padding:18px 20px 14px; box-shadow:0 24px 60px rgba(15,23,42,.07), 0 2px 6px rgba(15,23,42,.03); transition:box-shadow .2s, border-color .2s;}
  .mx-composer:focus-within{border-color:rgba(79,70,229,.32); box-shadow:0 26px 64px rgba(79,70,229,.12), 0 0 0 4px rgba(99,102,241,.08);}
  .mx-composer textarea{width:100%; border:0; outline:none; resize:none; background:transparent; font:inherit; font-size:1rem; line-height:1.55; color:#0f172a;}
  .mx-comp-bar{display:flex; justify-content:space-between; align-items:center; gap:12px; margin-top:10px;}
  .mx-hint{font-size:.78rem; color:#94a3b8;}
  .mx-cta{border:0; background:linear-gradient(125deg,#4f46e5 0%,#7c3aed 100%); color:#fff; font:inherit; font-size:.82rem; font-weight:600; padding:10px 18px; border-radius:999px; cursor:pointer; box-shadow:0 10px 24px rgba(79,70,229,.26); transition:transform .16s ease, box-shadow .16s ease, filter .16s ease;}
  .mx-cta:hover{transform:translateY(-1px); filter:brightness(1.06); box-shadow:0 14px 28px rgba(79,70,229,.32);}
  .mx-cta:disabled{opacity:.65; cursor:wait; transform:none;}

  .mx-cards{width:100%; max-width:760px; display:grid; grid-template-columns:repeat(3,1fr); gap:14px; margin-top:24px;}
  .mx-card{display:flex; flex-direction:column; align-items:flex-start; justify-content:space-between; gap:14px; min-height:128px; padding:18px; border-radius:22px; border:1px solid rgba(15,23,42,.06); background:#fff; text-align:left; cursor:pointer; box-shadow:0 10px 28px rgba(15,23,42,.04); transition:transform .22s cubic-bezier(.16,1,.3,1), box-shadow .22s ease;}
  .mx-card:hover{transform:translateY(-4px); box-shadow:0 20px 40px rgba(79,70,229,.11);}
  .mx-card.is-indigo{background:linear-gradient(155deg,#ffffff 45%,#eef2ff 100%);}
  .mx-card.is-amber{background:linear-gradient(155deg,#ffffff 45%,#fffbeb 100%);}
  .mx-card.is-rose{background:linear-gradient(155deg,#ffffff 45%,#fff1f2 100%);}
  .mx-card-ico{width:38px; height:38px; border-radius:13px; background:#fff; display:grid; place-items:center; font-size:1.15rem; box-shadow:0 6px 14px rgba(15,23,42,.06);}
  .mx-card-title{font-family:'Familjen Grotesk','Inter',sans-serif; font-size:1.04rem; font-weight:600; line-height:1.28; color:#0f172a; letter-spacing:-.015em;}
  .mx-replay{margin-top:24px; border:0; background:transparent; color:#64748b; font:inherit; font-size:.82rem; font-weight:500; cursor:pointer; padding:6px 12px; border-radius:999px; transition:.15s;}
  .mx-replay:hover{color:#4f46e5; background:rgba(79,70,229,.07);}

  /* STEP 2: MODERN SPATIAL SANDBOX */
  .mx-canvas-shell{width:100%; max-width:1280px; margin:0 auto; display:flex; flex-direction:column; gap:16px;}
  .mx-top{display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap;}
  .mx-back{border:1px solid rgba(15,23,42,.07); background:rgba(255,255,255,.82); backdrop-filter:blur(12px); color:#0f172a; font:inherit; font-size:.8rem; font-weight:600; padding:8px 14px; border-radius:999px; cursor:pointer; box-shadow:0 4px 14px rgba(15,23,42,.04); transition:.15s;}
  .mx-back:hover{background:#fff; transform:translateX(-2px);}
  .mx-scn-pill{flex:1; min-width:200px; max-width:620px; padding:8px 16px; border-radius:999px; background:rgba(255,255,255,.78); backdrop-filter:blur(12px); border:1px solid rgba(15,23,42,.06); font-size:.84rem; font-weight:500; color:#1e293b; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; text-align:center;}
  .mx-pills-right{display:flex; gap:8px; align-items:center;}
  .mx-stat-pill{display:inline-flex; align-items:center; gap:7px; padding:7px 12px; border-radius:999px; background:rgba(255,255,255,.85); border:1px solid rgba(15,23,42,.06); font-size:.76rem; font-weight:600; color:#334155;}
  .mx-stat-pill.is-shock{background:rgba(244,63,94,.1); color:#e11d48; border-color:rgba(244,63,94,.2);}
  .mx-live-dot{width:7px; height:7px; border-radius:50%; background:#10b981; box-shadow:0 0 0 4px rgba(16,185,129,.16);}
  .mx-live-dot.is-run{background:#4f46e5; box-shadow:0 0 0 4px rgba(79,70,229,.22);}

  .mx-stage-grid{display:grid; grid-template-columns:236px 1fr 244px; gap:16px; align-items:start;}
  .mx-island{background:rgba(255,255,255,.84); backdrop-filter:blur(18px); border:1px solid rgba(15,23,42,.06); border-radius:24px; padding:18px; box-shadow:0 16px 40px rgba(15,23,42,.05); display:flex; flex-direction:column;}
  .mx-island-title{display:flex; justify-content:space-between; align-items:center; font-size:.78rem; font-weight:700; color:#0f172a; margin-bottom:14px; letter-spacing:-.01em;}
  .mx-island-title em{font-style:normal; font-size:.68rem; font-weight:600; color:#6366f1; background:rgba(99,102,241,.1); padding:2px 8px; border-radius:999px;}

  /* CUSTOM iOS-STYLE PILL SLIDERS */
  .mx-sliders{display:flex; flex-direction:column; gap:14px;}
  .mx-slider-meta{display:flex; justify-content:space-between; align-items:center; font-size:.76rem; color:#64748b; margin-bottom:7px;}
  .mx-slider-meta b{color:#0f172a; font-weight:700; font-variant-numeric:tabular-nums;}
  .mx-pill-track{position:relative; height:12px; border-radius:999px; background:#e2e8f0; overflow:hidden;}
  .mx-pill-fill{position:absolute; left:0; top:0; bottom:0; border-radius:999px; background:linear-gradient(90deg,#6366f1,#8b5cf6); pointer-events:none; transition:width .06s linear;}
  .mx-pill-track input[type="range"]{position:absolute; inset:0; width:100%; height:100%; opacity:0; cursor:ew-resize; margin:0;}

  .mx-twin-card{margin-top:18px; padding:12px 14px; border-radius:18px; background:#f8fafc; border:1px solid rgba(15,23,42,.06); transition:.2s;}
  .mx-twin-card.is-on{background:linear-gradient(145deg,#eef2ff,#f5f3ff); border-color:rgba(99,102,241,.28);}
  .mx-twin-row{display:flex; justify-content:space-between; align-items:center; gap:10px;}
  .mx-twin-row b{display:block; font-size:.8rem; color:#0f172a;}
  .mx-twin-row span{display:block; font-size:.7rem; color:#64748b; margin-top:2px;}
  .mx-toggle{width:40px; height:23px; border-radius:999px; border:0; background:#cbd5e1; padding:2px; cursor:pointer; display:flex; align-items:center; transition:.2s; flex:none;}
  .mx-toggle i{width:19px; height:19px; border-radius:50%; background:#fff; box-shadow:0 2px 6px rgba(15,23,42,.18); transition:transform .2s cubic-bezier(.16,1,.3,1);}
  .mx-toggle.is-on{background:linear-gradient(125deg,#4f46e5,#7c3aed);}
  .mx-toggle.is-on i{transform:translateX(17px);}
  .mx-twin-link{display:inline-block; margin-top:8px; font-size:.7rem; font-weight:600; color:#4f46e5; text-decoration:none;}

  /* CENTER SPATIAL CANVAS */
  .mx-canvas{background:rgba(255,255,255,.72); backdrop-filter:blur(20px); border:1px solid rgba(15,23,42,.06); border-radius:28px; padding:16px; box-shadow:0 22px 60px rgba(15,23,42,.06); display:flex; flex-direction:column; gap:12px; transition:box-shadow .2s, border-color .2s;}
  .mx-canvas.is-over{border-color:#6366f1; box-shadow:0 0 0 4px rgba(99,102,241,.16), 0 22px 60px rgba(79,70,229,.12);}
  .mx-canvas-hint{font-size:.74rem; color:#94a3b8; text-align:center;}

  .mx-world{position:relative; height:352px; border-radius:22px; background:radial-gradient(circle at 50% 50%, rgba(99,102,241,.09) 0%, rgba(255,255,255,.55) 56%, rgba(241,245,249,.65) 100%); overflow:hidden;}
  .mx-curves{position:absolute; inset:0; width:100%; height:100%; pointer-events:none;}
  .mx-curve{fill:none; stroke:rgba(148,163,184,.28); stroke-width:2; stroke-dasharray:5 5; transition:.25s;}
  .mx-curve.is-on{stroke:url(#mxLineGrad); stroke-dasharray:none; stroke-width:2.2;}

  .mx-hub{position:absolute; left:50%; top:50%; transform:translate(-50%,-50%); width:176px; padding:14px 16px; border-radius:22px; background:#0f172a; color:#fff; text-align:center; box-shadow:0 20px 44px rgba(15,23,42,.24); z-index:2; transition:.25s;}
  .mx-hub.is-twin{background:linear-gradient(135deg,#4f46e5,#9333ea); box-shadow:0 20px 44px rgba(79,70,229,.34);}
  .mx-hub.is-pulse{animation:mx-pulse .9s infinite alternate;}
  @keyframes mx-pulse{from{transform:translate(-50%,-50%) scale(1);}to{transform:translate(-50%,-50%) scale(1.05);}}
  .mx-hub-ico{font-size:1.35rem; margin-bottom:2px;}
  .mx-hub-tag{font-size:.64rem; font-weight:700; text-transform:uppercase; letter-spacing:.08em; opacity:.72;}
  .mx-hub b{display:block; font-family:'Familjen Grotesk','Inter',sans-serif; font-size:1.02rem; margin:2px 0;}
  .mx-hub span{display:block; font-size:.68rem; opacity:.78;}

  .mx-node{position:absolute; width:min(176px, 41%); padding:11px 13px; border-radius:18px; background:rgba(255,255,255,.94); border:1px solid rgba(15,23,42,.07); text-align:left; cursor:pointer; box-shadow:0 10px 26px rgba(15,23,42,.06); transition:transform .2s cubic-bezier(.16,1,.3,1), box-shadow .2s, opacity .2s; z-index:2;}
  .mx-node:hover{transform:translateY(-3px); box-shadow:0 16px 32px rgba(79,70,229,.12);}
  .mx-node.is-off{opacity:.38; box-shadow:none; background:rgba(241,245,249,.8);}
  .mx-node.is-lit{box-shadow:0 0 0 3px rgba(99,102,241,.38), 0 16px 32px rgba(79,70,229,.18);}
  .mx-node.pos-0{left:14px; top:14px;}
  .mx-node.pos-1{right:14px; top:14px;}
  .mx-node.pos-2{left:14px; bottom:14px;}
  .mx-node.pos-3{right:14px; bottom:14px;}
  .mx-node-top{display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;}
  .mx-node-ico{font-size:1rem;}
  .mx-node-cnt{font-size:.68rem; font-weight:700; color:#4f46e5; background:rgba(99,102,241,.1); padding:2px 7px; border-radius:999px;}
  .mx-node.is-off .mx-node-cnt{color:#94a3b8; background:rgba(148,163,184,.16);}
  .mx-node b{display:block; font-size:.82rem; font-weight:600; color:#0f172a;}
  .mx-node p{margin:2px 0 0; font-size:.69rem; color:#64748b; line-height:1.35;}

  .mx-shock-dock{display:flex; align-items:center; justify-content:center; gap:8px; flex-wrap:wrap; padding:10px 14px; border-radius:16px; background:rgba(241,245,249,.75); min-height:42px;}
  .mx-dock-empty{font-size:.76rem; color:#94a3b8;}
  .mx-dock-pill{display:inline-flex; align-items:center; gap:6px; padding:5px 11px; border-radius:999px; background:#0f172a; color:#fff; font-size:.74rem; font-weight:600; box-shadow:0 6px 14px rgba(15,23,42,.15);}
  .mx-dock-pill button{border:0; background:transparent; color:#f472b6; cursor:pointer; font-size:.95rem; padding:0; line-height:1;}

  .mx-beat{display:flex; align-items:center; gap:10px; padding:12px 15px; border-radius:16px; background:linear-gradient(135deg,#0f172a,#1e1b4b); color:#f8fafc;}
  .mx-beat-pill{flex:none; font-size:.7rem; font-weight:700; padding:4px 10px; border-radius:999px; background:rgba(99,102,241,.35); color:#c7d2fe;}
  .mx-beat p{margin:0; font-size:.82rem; line-height:1.45;}

  .mx-result{padding:16px 18px; border-radius:20px; background:#fff; border:1px solid rgba(15,23,42,.06); box-shadow:0 12px 30px rgba(15,23,42,.05);}
  .mx-res-top{display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:12px;}
  .mx-res-top b{font-size:.88rem; color:#0f172a;}
  .mx-res-btns{display:flex; gap:8px;}
  .mx-ghost-btn{border:1px solid rgba(15,23,42,.1); background:#f8fafc; color:#334155; font:inherit; font-size:.74rem; font-weight:600; padding:6px 12px; border-radius:999px; cursor:pointer;}
  .mx-solid-btn{border:0; background:#0f172a; color:#fff; font:inherit; font-size:.74rem; font-weight:600; padding:6px 13px; border-radius:999px; cursor:pointer;}
  .mx-res-list{display:flex; flex-direction:column; gap:10px;}
  .mx-res-row{display:grid; grid-template-columns:180px 1fr 48px; gap:10px; align-items:center; font-size:.78rem;}
  .mx-res-row span{color:#334155; font-weight:500; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
  .mx-res-track{height:10px; border-radius:999px; background:#f1f5f9; overflow:hidden;}
  .mx-res-bar{height:100%; border-radius:999px; background:#cbd5e1;}
  .mx-res-bar.is-win{background:linear-gradient(90deg,#4f46e5,#ec4899);}
  .mx-res-row b{text-align:right; color:#0f172a; font-variant-numeric:tabular-nums;}

  /* RIGHT ISLAND */
  .mx-paths{display:flex; flex-direction:column; gap:8px;}
  .mx-path{display:flex; align-items:center; gap:9px; padding:9px 11px; border-radius:14px; border:1px solid transparent; background:#f8fafc; text-align:left; font-size:.76rem; font-weight:500; color:#64748b; cursor:pointer; transition:.15s;}
  .mx-path.is-on{background:#fff; border-color:rgba(99,102,241,.28); color:#0f172a; font-weight:600; box-shadow:0 6px 16px rgba(15,23,42,.04);}
  .mx-check{width:18px; height:18px; border-radius:6px; display:grid; place-items:center; font-size:.68rem; background:#e2e8f0; color:#fff; flex:none;}
  .mx-path.is-on .mx-check{background:linear-gradient(125deg,#4f46e5,#7c3aed);}

  .mx-shocks{display:flex; flex-direction:column; gap:8px;}
  .mx-shock{display:flex; align-items:center; gap:10px; padding:10px 12px; border-radius:16px; background:#f8fafc; border:1px solid rgba(15,23,42,.05); cursor:grab; transition:transform .16s, box-shadow .16s, background .16s;}
  .mx-shock:hover{background:#fff; transform:translateY(-2px); box-shadow:0 10px 22px rgba(79,70,229,.1);}
  .mx-shock.is-used{opacity:.42;}
  .mx-shock-ico{width:30px; height:30px; border-radius:10px; background:#fff; display:grid; place-items:center; font-size:.95rem; box-shadow:0 3px 8px rgba(15,23,42,.06); flex:none;}
  .mx-shock b{display:block; font-size:.76rem; color:#0f172a;}
  .mx-shock span{display:block; font-size:.68rem; color:#64748b;}

  .mx-run-btn{width:100%; margin-top:18px; padding:12px 16px; font-size:.84rem;}

  @media (max-width: 1020px) {
    .mx-stage-grid{grid-template-columns:1fr;}
    .mx-cards{grid-template-columns:1fr;}
    .mx-world{height:auto; padding:14px; display:flex; flex-direction:column; gap:10px;}
    .mx-curves{display:none;}
    .mx-hub, .mx-node{position:static; transform:none; width:100%;}
  }
`;
