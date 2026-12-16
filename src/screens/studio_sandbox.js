/**
 * studio_sandbox.js — Tactile Hardware / Instrument Workbench Prototype
 * Inspired by Teenage Engineering / EV Studio Simulator:
 *   Step 1: Minimal "What if...?" entry
 *   Step 2: Dynamic 3-column hardware sandbox (Parameters · Actor Stage · Branches & Shocks)
 *           with live LED segmented meters, clickable actor pods, and drag-and-drop shock chips
 *   Step 3: Live animated stage run → dynamic outcome panel + tweak & re-run
 */

const PRESETS = [
  {
    id: 'solo',
    keywords: ['solo', 'one-person', 'business', 'saas', '5,000', '5000', 'startup', '一人', '副业', '创业'],
    tag: 'SOLO BUSINESS',
    title: 'If you start a one-person business with $5,000',
    prompt: 'If you start a one-person business with $5,000, 0 followers, and 15 spare hours/week, what happens in 12 months?',
    horizonUnit: 'MONTHS',
    horizonMax: 12,
    actorCount: 200,
    center: { code: 'PROTAGONIST', name: 'Solo Founder', sub: '$5K · 0 followers · 15h/wk' },
    params: [
      { id: 'capital', label: 'Starting Capital', min: 1, max: 50, step: 1, val: 5, fmt: (v) => `$${v}K` },
      { id: 'hours', label: 'Spare Hours / Wk', min: 5, max: 40, step: 1, val: 15, fmt: (v) => `${v} hrs` },
      { id: 'audience', label: 'Starting Audience', min: 0, max: 50, step: 1, val: 0, fmt: (v) => (v === 0 ? '0 (Cold)' : `${v}K`) },
    ],
    actors: [
      { id: 'clones', code: 'A-01', name: 'AI Clone Rivals', count: 55, role: 'Clone simple tools in 48h', active: true, impact: -18 },
      { id: 'smbs', code: 'A-02', name: 'Local SMB Owners', count: 54, role: 'Pay for Friday-ready bots', active: true, impact: +24 },
      { id: 'buyers', code: 'A-03', name: 'Skeptical Buyers', count: 50, role: 'Demand proof & refunds', active: true, impact: -10 },
      { id: 'algo', code: 'A-04', name: 'Social Algorithms', count: 41, role: 'Throttle 0-follower links', active: true, impact: -12 },
    ],
    branches: [
      { id: 'services', label: 'C · Custom SMB Automation → Product', baseWin: 90, active: true },
      { id: 'saas', label: 'A · Standalone Micro-SaaS', baseWin: 6, active: true },
      { id: 'templates', label: 'B · Paid Digital Templates', baseWin: 4, active: true },
    ],
    shocks: [
      { id: 'burnout', icon: '⚡', label: 'Month 5 Burnout Spike', desc: 'Drops execution capacity 40%', effect: -14 },
      { id: 'viral', icon: '✦', label: 'Viral Demo Thread', desc: '+15K organic impressions in Month 2', effect: +16 },
      { id: 'pricewar', icon: '▼', label: '50% Competitor Undercut', desc: 'Rivals slash monthly pricing in half', effect: -11 },
    ],
    beats: [
      { m: 2, actor: 'clones', text: '46 / 55 AI rivals ship cheaper clones within 48 hours of Micro-SaaS launch.' },
      { m: 5, actor: 'smbs', text: '51 / 54 local SMB owners reject SaaS subscriptions but sign $2,500/mo custom bot deals.' },
      { m: 8, actor: 'buyers', text: 'Cold-start template links get throttled; buyers ask for verified reviews first.' },
      { m: 12, actor: 'smbs', text: '30.6% of service founders productize repeated workflows, pushing median net worth to $84,570.' },
    ],
  },
  {
    id: 'robotaxi',
    keywords: ['robotaxi', 'uber', 'taxi', 'city', 'driver', '无人驾驶', '网约车', '出租车'],
    tag: 'CITY SHOCK',
    title: 'If every taxi turns into a robotaxi overnight',
    prompt: 'If a 5-million-person city replaces all 60,000 ride-hailing drivers with 50%-cheaper robotaxis overnight, what happens in 12 months?',
    horizonUnit: 'MONTHS',
    horizonMax: 12,
    actorCount: 200,
    center: { code: 'SHOCK CORE', name: '24/7 Robotaxi Fleet', sub: '50% fare cut · 60K displaced' },
    params: [
      { id: 'farecut', label: 'Fare Reduction', min: 15, max: 70, step: 5, val: 50, fmt: (v) => `-${v}%` },
      { id: 'empty', label: 'Empty Cruising Rate', min: 5, max: 45, step: 5, val: 25, fmt: (v) => `${v}%` },
      { id: 'speed', label: 'Fleet Rollout Speed', min: 10, max: 100, step: 10, val: 100, fmt: (v) => `${v}%` },
    ],
    actors: [
      { id: 'drivers', code: 'C-01', name: 'Displaced Drivers', count: 60, role: '60K exit into gig & logistics', active: true, impact: -18 },
      { id: 'couriers', code: 'C-02', name: 'Food Delivery Couriers', count: 45, role: 'Face -8% to -18% wage drop', active: true, impact: -12 },
      { id: 'parking', code: 'C-03', name: 'Parking Garages', count: 45, role: 'Occupancy falls 78% → 45%', active: true, impact: -14 },
      { id: 'nightlife', code: 'C-04', name: 'Bars & Nightlife', count: 50, role: '+3% to +9% late-night spend', active: true, impact: +15 },
    ],
    branches: [
      { id: 'unregulated', label: 'A · Uncapped 24/7 Cruising', baseWin: 58, active: true },
      { id: 'curbfee', label: 'B · Congestion + Curb Fee', baseWin: 28, active: true },
      { id: 'retrain', label: 'C · Transition Wage Fund', baseWin: 14, active: true },
    ],
    shocks: [
      { id: 'strike', icon: '⚡', label: 'Citywide Curbside Protest', desc: 'Regulators freeze fleet expansion 60 days', effect: -15 },
      { id: 'charging', icon: '✦', label: 'Garage → Charging Pivot', desc: 'Downtown garages convert to EV hubs', effect: +12 },
      { id: 'crash', icon: '▼', label: 'High-Profile Rain Incident', desc: 'Public trust dips 25% for 2 months', effect: -18 },
    ],
    beats: [
      { m: 1, actor: 'drivers', text: 'Riders save $1.07B/yr on fares; taxi medallion values drop 60%–85%.' },
      { m: 3, actor: 'couriers', text: '30% of displaced drivers flood into food delivery, pushing hourly pay down 8%–18%.' },
      { m: 6, actor: 'parking', text: 'Two-car families sell second cars; downtown parking occupancy plunges to 40%–50%.' },
      { m: 12, actor: 'nightlife', text: 'Nightlife grows +3% to +9%, while 55%–70% of former drivers still earn 15%–25% less.' },
    ],
  },
  {
    id: 'outage',
    keywords: ['offline', 'outage', 'blackout', '30 days', 'cloud', 'hospital', '宕机', '断网', '停机'],
    tag: 'GLOBAL RISK',
    title: 'If every cloud AI service goes offline for 30 days',
    prompt: 'If every major cloud AI service — medical triage, bank fraud APIs, and security models — went offline globally for 30 days, what happens?',
    horizonUnit: 'DAYS',
    horizonMax: 30,
    actorCount: 200,
    center: { code: 'OUTAGE CORE', name: 'Global Cloud AI Off', sub: 'Zero APIs · 30-day blackout' },
    params: [
      { id: 'duration', label: 'Outage Duration', min: 5, max: 60, step: 5, val: 30, fmt: (v) => `${v} days` },
      { id: 'drills', label: 'Manual Fallback Drills', min: 0, max: 100, step: 10, val: 10, fmt: (v) => `${v}% ready` },
      { id: 'local', label: 'On-Prem Local Models', min: 0, max: 80, step: 10, val: 15, fmt: (v) => `${v}%` },
    ],
    actors: [
      { id: 'er', code: 'S-01', name: 'Hospital ER Triage', count: 50, role: 'Wait times 2× within hours', active: true, impact: -25 },
      { id: 'banks', code: 'S-02', name: 'Bank Fraud Desks', count: 50, role: 'Detection falls 90% → 55%', active: true, impact: -20 },
      { id: 'cyber', code: 'S-03', name: 'Cyber Attackers / SOC', count: 50, role: 'Phishing +300%, defense 4× slower', active: true, impact: -22 },
      { id: 'labs', code: 'S-04', name: 'Biomed & Companions', count: 50, role: 'Lab output -60%; usage -95%', active: true, impact: -12 },
    ],
    branches: [
      { id: 'no_prep', label: 'A · Status Quo (No Manual Drills)', baseWin: 74, active: true },
      { id: 'drilled', label: 'B · Rehearsed Manual Fallback (<$900M)', baseWin: 18, active: true },
      { id: 'hybrid', label: 'C · Local On-Prem Backup Models', baseWin: 8, active: true },
    ],
    shocks: [
      { id: 'phish', icon: '⚡', label: 'Coordinated Phishing Wave', desc: 'Attackers exploit quiet fraud desks on Day 3', effect: -18 },
      { id: 'paper', icon: '✦', label: 'Emergency Paper Protocols', desc: 'Hospitals cut ER backlog by 30%', effect: +14 },
      { id: 'panic', icon: '▼', label: 'Payment Clearing Freeze', desc: '48-hour manual review bottleneck', effect: -16 },
    ],
    beats: [
      { m: 1, actor: 'er', text: 'Within hours: AI scan triage vanishes; ER wait times double ($4.8B direct hit).' },
      { m: 3, actor: 'banks', text: 'Day 1–3: Bank fraud alarms go eerily silent as detection falls from 90% to 55%.' },
      { m: 10, actor: 'cyber', text: 'Day 7–10: Phishing surges +300% because offense needs no approval committees.' },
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

function ledBarHtml(ratio, tone = 'green') {
  const total = 10;
  const lit = Math.max(1, Math.min(total, Math.round(ratio * total)));
  return Array.from({ length: total }, (_, i) =>
    `<i class="sb-led${i < lit ? ` is-lit is-${tone}` : ''}"></i>`
  ).join('');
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
    // Compute gentle realistic shift based on user tweaks so every knob/drag visibly matters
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
      <div class="sb-entry">
        <div class="sb-entry-badge"><span class="sb-dot"></span>LOKA WORLD INSTRUMENT &middot; SANDBOX V2</div>
        <h1 class="sb-entry-title">What if<span class="sb-accent">...?</span></h1>
        <p class="sb-entry-sub">Type any question. We unpack it into an interactive sandbox of 200 actors you can tune, drag, and stress-test before running.</p>
        <div class="sb-entry-box">
          <textarea id="sb-entry-input" rows="2" placeholder="If I start a one-person business with $5,000, what happens in 12 months?">${esc(currentPrompt)}</textarea>
          <div class="sb-entry-bar">
            <span class="sb-entry-hint">Press Enter to build your sandbox</span>
            <button type="button" class="sb-btn-orange" id="sb-enter-btn">Open Sandbox &rarr;</button>
          </div>
        </div>
        <div class="sb-entry-cards">
          ${PRESETS.map((p) => `
            <button type="button" class="sb-ecard" data-preset="${esc(p.prompt)}">
              <span class="sb-ecard-tag">${esc(p.tag)}</span>
              <b>${esc(p.title)}</b>
            </button>`).join('')}
        </div>
        <button type="button" class="sb-replay-link" id="sb-replay-btn">&#9654; Watch a completed 100-agent replay</button>
      </div>`;

    const inp = homeEl.querySelector('#sb-entry-input');
    const go = () => {
      const val = inp.value.trim() || PRESETS[0].prompt;
      loadScenario(val);
    };
    homeEl.querySelector('#sb-enter-btn').addEventListener('click', go);
    inp.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); go(); } });
    homeEl.querySelectorAll('[data-preset]').forEach((b) => b.addEventListener('click', () => loadScenario(b.dataset.preset)));
    homeEl.querySelector('#sb-replay-btn').addEventListener('click', () => onWatchReplay && onWatchReplay());
  }

  function renderSandbox() {
    const activeActorTotal = preset.actors.filter((a) => activeActors.has(a.id)).reduce((s, a) => s + a.count, 0);
    const beat = activeBeatIdx >= 0 ? preset.beats[activeBeatIdx] : null;
    const outcomes = runState === 'done' ? computeOutcome() : [];
    const statusLabel = runState === 'running' ? 'SIMULATING' : (runState === 'done' ? 'COMPLETE' : 'READY');

    homeEl.innerHTML = `
      <div class="sb-bench">
        <header class="sb-topbar">
          <div class="sb-top-left">
            <button type="button" class="sb-back" id="sb-back">&larr; What if...?</button>
            <span class="sb-div"></span>
            <span class="sb-scn-title" title="${esc(currentPrompt)}">${esc(currentPrompt)}</span>
          </div>
          <div class="sb-top-right">
            <span class="sb-status is-${runState}"><i class="sb-dot"></i>STATUS &bull; ${statusLabel}</span>
            <span class="sb-readout">${activeActorTotal} ACTORS</span>
            <span class="sb-readout">${droppedShocks.length} ${droppedShocks.length === 1 ? 'SHOCK' : 'SHOCKS'}</span>
          </div>
        </header>

        <div class="sb-grid">
          <!-- LEFT RACK: 01 PARAMETERS -->
          <section class="sb-rack">
            <div class="sb-rack-head"><span>01 &middot; PARAMETERS</span><em>TUNE INPUTS</em></div>
            <div class="sb-params">
              ${preset.params.map((p) => {
                const v = paramVals[p.id];
                const ratio = (v - p.min) / Math.max(1, p.max - p.min);
                return `
                <div class="sb-param">
                  <div class="sb-param-top"><span>${esc(p.label)}</span><b data-pval="${p.id}">${esc(p.fmt(v))}</b></div>
                  <div class="sb-leds" data-pled="${p.id}">${ledBarHtml(ratio, 'green')}</div>
                  <input type="range" min="${p.min}" max="${p.max}" step="${p.step}" value="${v}" data-param="${p.id}">
                </div>`;
              }).join('')}
            </div>

            <div class="sb-twin-box${twinAttached ? ' is-on' : ''}">
              <div class="sb-twin-top">
                <span>PROTAGONIST CHIP</span>
                <button type="button" class="sb-switch${twinAttached ? ' is-on' : ''}" id="sb-twin-toggle" aria-pressed="${twinAttached}">
                  ${twinAttached ? 'TWIN ON' : 'GENERIC'}
                </button>
              </div>
              <p>${twinAttached ? 'Injecting behavioral profile from chat.loka.global into center node.' : 'Optional: toggle on to drop your Loka Twin into this sandbox.'}</p>
              <a href="https://chat.loka.global/" target="_blank" rel="noopener">Sync chat.loka.global &nearr;</a>
            </div>
          </section>

          <!-- CENTER STAGE: 02 LIVE SANDBOX -->
          <section class="sb-stage" id="sb-dropzone">
            <div class="sb-stage-head">
              <span>02 &middot; INTERACTIVE SANDBOX</span>
              <em>Click actors to mute &middot; Drag shocks from right rack into stage</em>
            </div>

            <div class="sb-board">
              <svg class="sb-wires" viewBox="0 0 600 320" preserveAspectRatio="none" aria-hidden="true">
                <line x1="300" y1="160" x2="120" y2="70" class="sb-wire${activeActors.has(preset.actors[0].id) ? ' is-on' : ''}" />
                <line x1="300" y1="160" x2="480" y2="70" class="sb-wire${activeActors.has(preset.actors[1].id) ? ' is-on' : ''}" />
                <line x1="300" y1="160" x2="120" y2="250" class="sb-wire${activeActors.has(preset.actors[2].id) ? ' is-on' : ''}" />
                <line x1="300" y1="160" x2="480" y2="250" class="sb-wire${activeActors.has(preset.actors[3].id) ? ' is-on' : ''}" />
              </svg>

              <div class="sb-center-node${twinAttached ? ' is-twin' : ''}${runState === 'running' ? ' is-pulse' : ''}">
                <span class="sb-node-code">${twinAttached ? 'LOKA TWIN' : esc(preset.center.code)}</span>
                <b>${twinAttached ? 'My Behavioral Twin' : esc(preset.center.name)}</b>
                <em>${esc(preset.center.sub)}</em>
              </div>

              ${preset.actors.map((a, idx) => {
                const on = activeActors.has(a.id);
                const lit = beat && beat.actor === a.id;
                return `
                <button type="button" class="sb-actor pos-${idx}${on ? ' is-on' : ' is-muted'}${lit ? ' is-lit' : ''}" data-actor="${a.id}">
                  <div class="sb-actor-top"><span>${esc(a.code)}</span><em>${on ? `${a.count} active` : 'MUTED'}</em></div>
                  <b>${esc(a.name)}</b>
                  <p>${esc(a.role)}</p>
                </button>`;
              }).join('')}
            </div>

            <!-- Dropped shocks tray -->
            <div class="sb-dropped-bar">
              <span class="sb-drop-lbl">ACTIVE SHOCKS ON STAGE:</span>
              ${droppedShocks.length
                ? droppedShocks.map((sid) => {
                    const sh = preset.shocks.find((x) => x.id === sid);
                    return `<span class="sb-dropped-chip">${sh.icon} ${esc(sh.label)} <button type="button" data-rm-shock="${sid}" aria-label="Remove">&times;</button></span>`;
                  }).join('')
                : `<span class="sb-drop-empty">Drop any event chip here to stress-test the world</span>`}
            </div>

            ${beat ? `
              <div class="sb-ticker-live">
                <span class="sb-ticker-tag">${preset.horizonUnit} ${String(beat.m).padStart(2, '0')} / ${preset.horizonMax}</span>
                <p>${esc(beat.text)}</p>
              </div>` : ''}

            ${runState === 'done' ? `
              <div class="sb-result-panel">
                <div class="sb-res-head">
                  <span>SIMULATION RESULT &middot; ${activeActorTotal} ACTORS</span>
                  <div class="sb-res-acts">
                    <button type="button" class="sb-res-btn" id="sb-rerun">↺ Tweak &amp; Re-run</button>
                    <button type="button" class="sb-res-btn is-primary" id="sb-real-run">Run Full Engine &rarr;</button>
                  </div>
                </div>
                <div class="sb-res-bars">
                  ${outcomes.map((o, idx) => `
                    <div class="sb-rbar-row">
                      <span class="sb-rbar-lbl">${esc(o.label)}</span>
                      <div class="sb-rbar-track"><div class="sb-rbar-fill${idx === 0 ? ' is-win' : ''}" style="width:${Math.max(4, o.pct)}%"></div></div>
                      <b class="sb-rbar-val">${o.pct.toFixed(1)}%</b>
                    </div>`).join('')}
                </div>
              </div>` : ''}
          </section>

          <!-- RIGHT RACK: 03 BRANCHES & DRAGGABLE SHOCKS -->
          <section class="sb-rack">
            <div class="sb-rack-head"><span>03 &middot; BRANCHES</span><em>COMPARE PATHS</em></div>
            <div class="sb-branches">
              ${preset.branches.map((b) => {
                const on = activeBranches.has(b.id);
                return `
                <button type="button" class="sb-branch${on ? ' is-on' : ''}" data-branch="${b.id}">
                  <span class="sb-bdot"></span>
                  <span>${esc(b.label)}</span>
                </button>`;
              }).join('')}
            </div>

            <div class="sb-rack-head" style="margin-top:18px;"><span>04 &middot; SHOCK CHIPS</span><em>DRAG TO STAGE</em></div>
            <div class="sb-shocks">
              ${preset.shocks.map((sh) => {
                const used = droppedShocks.includes(sh.id);
                return `
                <div class="sb-shock${used ? ' is-used' : ''}" draggable="true" data-shock="${sh.id}" title="Drag into center sandbox or click to attach">
                  <div class="sb-shock-top"><span>${sh.icon} <b>${esc(sh.label)}</b></span><i>⋮⋮</i></div>
                  <p>${esc(sh.desc)}</p>
                </div>`;
              }).join('')}
            </div>
          </section>
        </div>

        <footer class="sb-launchbar">
          <div class="sb-launch-meta">
            <span>ENGINE: <b>MULTI-AGENT MONTE CARLO</b></span>
            <span>ACTIVE PATHS: <b>${activeBranches.size}</b></span>
            <span>PROTAGONIST: <b>${twinAttached ? 'MY LOKA TWIN' : 'BASELINE'}</b></span>
          </div>
          <button type="button" class="sb-btn-orange sb-launch-btn${runState === 'running' ? ' is-busy' : ''}" id="sb-launch" ${runState === 'running' ? 'disabled' : ''}>
            <span class="sb-launch-dot"></span>${runState === 'running' ? 'RUNNING SANDBOX...' : 'RUN SIMULATION'}
          </button>
        </footer>
      </div>`;

    // Wire interactions
    homeEl.querySelector('#sb-back').addEventListener('click', () => {
      clearInterval(runTimer);
      step = 'entry';
      render();
    });

    homeEl.querySelectorAll('[data-param]').forEach((inp) => inp.addEventListener('input', () => {
      const id = inp.dataset.param;
      const p = preset.params.find((x) => x.id === id);
      paramVals[id] = Number(inp.value);
      const valEl = homeEl.querySelector(`[data-pval="${id}"]`);
      if (valEl) valEl.textContent = p.fmt(paramVals[id]);
      const ledEl = homeEl.querySelector(`[data-pled="${id}"]`);
      if (ledEl) ledEl.innerHTML = ledBarHtml((paramVals[id] - p.min) / Math.max(1, p.max - p.min), 'green');
    }));

    homeEl.querySelector('#sb-twin-toggle').addEventListener('click', () => {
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
      el.addEventListener('dragstart', (e) => {
        e.dataTransfer.setData('text/plain', el.dataset.shock);
        el.classList.add('is-dragging');
      });
      el.addEventListener('dragend', () => el.classList.remove('is-dragging'));
      el.addEventListener('click', () => addShock(el.dataset.shock));
    });

    const dropzone = homeEl.querySelector('#sb-dropzone');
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

    homeEl.querySelector('#sb-launch').addEventListener('click', () => {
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
      }, 850);
    });

    homeEl.querySelector('#sb-rerun')?.addEventListener('click', () => {
      runState = 'idle';
      activeBeatIdx = -1;
      renderSandbox();
    });

    homeEl.querySelector('#sb-real-run')?.addEventListener('click', () => {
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
    background-color:#f3f2ee !important;
    background-image:linear-gradient(rgba(17,19,24,.045) 1px, transparent 1px), linear-gradient(90deg, rgba(17,19,24,.045) 1px, transparent 1px) !important;
    background-size:24px 24px !important;
    padding:24px 3vw 32px !important;
    align-items:stretch !important;
  }
  .sb-entry{max-width:780px; width:100%; margin:clamp(36px,9vh,96px) auto 0; display:flex; flex-direction:column; align-items:center; text-align:center;}
  .sb-entry-badge{display:inline-flex; align-items:center; gap:8px; padding:5px 12px; border-radius:4px; background:#fff; border:1px solid rgba(17,19,24,.14); font-family:'JetBrains Mono',monospace; font-size:.66rem; letter-spacing:.09em; color:#525560; margin-bottom:16px;}
  .sb-dot{width:7px; height:7px; border-radius:50%; background:#10b981; display:inline-block;}
  .sb-entry-title{font-family:'Familjen Grotesk','Inter Tight',sans-serif; font-weight:700; font-size:clamp(3.4rem,6.4vw,5.2rem); line-height:1; letter-spacing:-.04em; color:#111318; margin:0;}
  .sb-accent{color:#ff5500;}
  .sb-entry-sub{max-width:560px; margin:14px 0 0; font-size:.94rem; color:#525560; line-height:1.55;}
  .sb-entry-box{width:100%; margin-top:26px; background:#fff; border:1.5px solid #111318; border-radius:10px; padding:16px 18px 12px; box-shadow:0 6px 0 rgba(17,19,24,.08);}
  .sb-entry-box textarea{width:100%; border:0; outline:none; resize:none; background:transparent; font-family:'Inter',sans-serif; font-size:1rem; line-height:1.5; color:#111318;}
  .sb-entry-bar{display:flex; justify-content:space-between; align-items:center; gap:12px; margin-top:10px; padding-top:10px; border-top:1px solid rgba(17,19,24,.08);}
  .sb-entry-hint{font-family:'JetBrains Mono',monospace; font-size:.68rem; color:#787c88; text-transform:uppercase;}
  .sb-btn-orange{border:1px solid #111318; background:#ff5500; color:#fff; font-family:'JetBrains Mono',monospace; font-size:.74rem; font-weight:700; letter-spacing:.06em; text-transform:uppercase; padding:9px 16px; border-radius:6px; cursor:pointer; box-shadow:0 2px 0 #111318; transition:transform .1s, box-shadow .1s, filter .15s;}
  .sb-btn-orange:hover{filter:brightness(1.05); transform:translateY(-1px); box-shadow:0 3px 0 #111318;}
  .sb-btn-orange:active{transform:translateY(1px); box-shadow:0 1px 0 #111318;}
  .sb-entry-cards{width:100%; display:grid; grid-template-columns:repeat(3,1fr); gap:12px; margin-top:20px;}
  .sb-ecard{display:flex; flex-direction:column; align-items:flex-start; gap:8px; padding:14px 16px; border-radius:8px; background:#fff; border:1px solid rgba(17,19,24,.14); text-align:left; cursor:pointer; transition:.15s;}
  .sb-ecard:hover{border-color:#111318; transform:translateY(-2px); box-shadow:0 6px 16px rgba(17,19,24,.07);}
  .sb-ecard-tag{font-family:'JetBrains Mono',monospace; font-size:.62rem; letter-spacing:.08em; color:#ff5500; font-weight:700;}
  .sb-ecard b{font-family:'Familjen Grotesk','Inter',sans-serif; font-size:.98rem; line-height:1.25; color:#111318;}
  .sb-replay-link{margin-top:22px; border:0; background:transparent; font-family:'JetBrains Mono',monospace; font-size:.72rem; color:#646874; cursor:pointer; text-transform:uppercase; letter-spacing:.06em;}
  .sb-replay-link:hover{color:#111318;}

  /* WORKBENCH HARDWARE SHELL */
  .sb-bench{width:100%; max-width:1280px; margin:0 auto; display:flex; flex-direction:column; gap:14px;}
  .sb-topbar{display:flex; justify-content:space-between; align-items:center; gap:16px; flex-wrap:wrap; background:#fff; border:1px solid rgba(17,19,24,.15); border-radius:8px; padding:10px 14px;}
  .sb-top-left{display:flex; align-items:center; gap:12px; min-width:0; flex:1;}
  .sb-back{border:1px solid rgba(17,19,24,.16); background:#f3f2ee; color:#111318; font-family:'JetBrains Mono',monospace; font-size:.7rem; font-weight:600; padding:5px 10px; border-radius:5px; cursor:pointer; white-space:nowrap;}
  .sb-back:hover{border-color:#111318;}
  .sb-div{width:1px; height:18px; background:rgba(17,19,24,.14);}
  .sb-scn-title{font-family:'Familjen Grotesk','Inter',sans-serif; font-size:.96rem; font-weight:600; color:#111318; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
  .sb-top-right{display:flex; align-items:center; gap:8px; flex-wrap:wrap;}
  .sb-status{display:inline-flex; align-items:center; gap:6px; font-family:'JetBrains Mono',monospace; font-size:.66rem; font-weight:700; padding:4px 9px; border-radius:4px; background:#ecfdf5; color:#047857; border:1px solid rgba(16,185,129,.3);}
  .sb-status.is-running{background:#fff7ed; color:#c2410c; border-color:rgba(255,85,0,.35);}
  .sb-status.is-running .sb-dot{background:#ff5500;}
  .sb-readout{font-family:'JetBrains Mono',monospace; font-size:.66rem; padding:4px 8px; border-radius:4px; background:#f3f2ee; color:#111318; border:1px solid rgba(17,19,24,.1);}

  .sb-grid{display:grid; grid-template-columns:224px 1fr 224px; gap:12px; align-items:start;}
  .sb-rack{background:#fff; border:1px solid rgba(17,19,24,.15); border-radius:8px; padding:14px; display:flex; flex-direction:column;}
  .sb-rack-head{display:flex; justify-content:space-between; align-items:center; font-family:'JetBrains Mono',monospace; font-size:.66rem; font-weight:700; letter-spacing:.07em; color:#111318; padding-bottom:10px; border-bottom:1px solid rgba(17,19,24,.1); margin-bottom:12px;}
  .sb-rack-head em{font-style:normal; color:#787c88; font-weight:500;}

  .sb-params{display:flex; flex-direction:column; gap:14px;}
  .sb-param-top{display:flex; justify-content:space-between; font-size:.76rem; color:#4b4f5a; margin-bottom:6px;}
  .sb-param-top b{font-family:'JetBrains Mono',monospace; color:#111318; font-size:.74rem;}
  .sb-leds{display:grid; grid-template-columns:repeat(10,1fr); gap:3px; margin-bottom:6px;}
  .sb-led{height:7px; border-radius:1.5px; background:#e5e4df;}
  .sb-led.is-lit.is-green{background:#10b981;}
  .sb-param input[type="range"]{width:100%; accent-color:#111318; cursor:pointer; margin:0;}

  .sb-twin-box{margin-top:18px; padding:11px; border-radius:6px; background:#f7f6f2; border:1px dashed rgba(17,19,24,.22);}
  .sb-twin-box.is-on{background:#fff7ed; border-style:solid; border-color:#ff5500;}
  .sb-twin-top{display:flex; justify-content:space-between; align-items:center; font-family:'JetBrains Mono',monospace; font-size:.64rem; font-weight:700; color:#111318;}
  .sb-switch{border:1px solid #111318; background:#fff; color:#111318; font-family:'JetBrains Mono',monospace; font-size:.62rem; font-weight:700; padding:3px 8px; border-radius:4px; cursor:pointer;}
  .sb-switch.is-on{background:#ff5500; color:#fff; border-color:#ff5500;}
  .sb-twin-box p{margin:8px 0 6px; font-size:.72rem; color:#525560; line-height:1.4;}
  .sb-twin-box a{font-family:'JetBrains Mono',monospace; font-size:.64rem; color:#ff5500; text-decoration:none;}

  /* CENTER STAGE */
  .sb-stage{background:#fff; border:1.5px solid rgba(17,19,24,.18); border-radius:8px; padding:14px; display:flex; flex-direction:column; gap:12px; transition:border-color .15s, box-shadow .15s;}
  .sb-stage.is-over{border-color:#ff5500; box-shadow:inset 0 0 0 2px rgba(255,85,0,.22);}
  .sb-stage-head{display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap; font-family:'JetBrains Mono',monospace; font-size:.66rem; font-weight:700; color:#111318;}
  .sb-stage-head em{font-style:normal; color:#787c88; font-weight:500;}
  .sb-board{position:relative; height:320px; border-radius:6px; background-color:#f8f7f3; background-image:radial-gradient(rgba(17,19,24,.12) 1px, transparent 1px); background-size:16px 16px; border:1px solid rgba(17,19,24,.1); overflow:hidden;}
  .sb-wires{position:absolute; inset:0; width:100%; height:100%; pointer-events:none;}
  .sb-wire{stroke:rgba(17,19,24,.16); stroke-width:1.5; stroke-dasharray:4 4;}
  .sb-wire.is-on{stroke:#111318; stroke-dasharray:none; opacity:.45;}

  .sb-center-node{position:absolute; left:50%; top:50%; transform:translate(-50%,-50%); width:176px; padding:12px 14px; border-radius:8px; background:#111318; color:#fff; text-align:center; box-shadow:0 12px 26px rgba(17,19,24,.22); z-index:2;}
  .sb-center-node.is-twin{background:#ff5500; box-shadow:0 12px 28px rgba(255,85,0,.32);}
  .sb-center-node.is-pulse{animation:sb-pulse .9s infinite alternate;}
  @keyframes sb-pulse{from{transform:translate(-50%,-50%) scale(1);}to{transform:translate(-50%,-50%) scale(1.04);}}
  .sb-node-code{display:block; font-family:'JetBrains Mono',monospace; font-size:.6rem; letter-spacing:.09em; opacity:.75;}
  .sb-center-node b{display:block; font-family:'Familjen Grotesk','Inter',sans-serif; font-size:1rem; margin:3px 0 2px;}
  .sb-center-node em{display:block; font-style:normal; font-size:.68rem; opacity:.82;}

  .sb-actor{position:absolute; width:min(176px, 43%); padding:9px 11px; border-radius:6px; background:#fff; border:1px solid rgba(17,19,24,.2); text-align:left; cursor:pointer; transition:.16s; z-index:2;}
  .sb-actor:hover{border-color:#111318; transform:translateY(-2px); box-shadow:0 8px 18px rgba(17,19,24,.08);}
  .sb-actor.is-muted{opacity:.42; border-style:dashed; background:#f3f2ee;}
  .sb-actor.is-lit{border-color:#ff5500; box-shadow:0 0 0 3px rgba(255,85,0,.22);}
  .sb-actor.pos-0{left:12px; top:14px;}
  .sb-actor.pos-1{right:12px; top:14px;}
  .sb-actor.pos-2{left:12px; bottom:14px;}
  .sb-actor.pos-3{right:12px; bottom:14px;}
  .sb-actor-top{display:flex; justify-content:space-between; font-family:'JetBrains Mono',monospace; font-size:.58rem; color:#787c88; margin-bottom:3px;}
  .sb-actor.is-on .sb-actor-top em{color:#047857; font-style:normal; font-weight:700;}
  .sb-actor b{display:block; font-size:.8rem; color:#111318;}
  .sb-actor p{margin:2px 0 0; font-size:.68rem; color:#646874; line-height:1.3;}

  .sb-dropped-bar{display:flex; align-items:center; gap:8px; flex-wrap:wrap; padding:8px 10px; border-radius:6px; background:#f7f6f2; border:1px dashed rgba(17,19,24,.18); min-height:38px;}
  .sb-drop-lbl{font-family:'JetBrains Mono',monospace; font-size:.62rem; font-weight:700; color:#525560;}
  .sb-drop-empty{font-size:.74rem; color:#8b8f9c;}
  .sb-dropped-chip{display:inline-flex; align-items:center; gap:6px; padding:4px 8px; border-radius:4px; background:#111318; color:#fff; font-family:'JetBrains Mono',monospace; font-size:.66rem;}
  .sb-dropped-chip button{border:0; background:transparent; color:#ff8c52; cursor:pointer; font-size:.85rem; padding:0; line-height:1;}

  .sb-ticker-live{display:flex; align-items:center; gap:10px; padding:10px 12px; border-radius:6px; background:#111318; color:#f4f4f5;}
  .sb-ticker-tag{flex:none; font-family:'JetBrains Mono',monospace; font-size:.64rem; font-weight:700; padding:3px 7px; border-radius:4px; background:#ff5500; color:#fff;}
  .sb-ticker-live p{margin:0; font-size:.8rem; line-height:1.4;}

  .sb-result-panel{padding:12px 14px; border-radius:6px; background:#f8f7f3; border:1px solid #111318;}
  .sb-res-head{display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:10px; font-family:'JetBrains Mono',monospace; font-size:.66rem; font-weight:700; color:#111318;}
  .sb-res-acts{display:flex; gap:6px;}
  .sb-res-btn{border:1px solid rgba(17,19,24,.22); background:#fff; color:#111318; font-family:'JetBrains Mono',monospace; font-size:.64rem; font-weight:600; padding:5px 9px; border-radius:4px; cursor:pointer;}
  .sb-res-btn.is-primary{background:#111318; color:#fff; border-color:#111318;}
  .sb-res-bars{display:flex; flex-direction:column; gap:8px;}
  .sb-rbar-row{display:grid; grid-template-columns:190px 1fr 48px; gap:10px; align-items:center; font-size:.76rem;}
  .sb-rbar-lbl{color:#111318; font-weight:500; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
  .sb-rbar-track{height:10px; background:#e5e4df; border-radius:2px; overflow:hidden;}
  .sb-rbar-fill{height:100%; background:#8b8f9c;}
  .sb-rbar-fill.is-win{background:#ff5500;}
  .sb-rbar-val{font-family:'JetBrains Mono',monospace; font-size:.74rem; text-align:right; color:#111318;}

  /* RIGHT RACK */
  .sb-branches{display:flex; flex-direction:column; gap:6px;}
  .sb-branch{display:flex; align-items:center; gap:8px; padding:8px 10px; border-radius:6px; border:1px solid rgba(17,19,24,.14); background:#f8f7f3; text-align:left; font-size:.75rem; color:#646874; cursor:pointer; transition:.14s;}
  .sb-branch.is-on{background:#fff; border-color:#111318; color:#111318; font-weight:600;}
  .sb-bdot{width:8px; height:8px; border-radius:50%; border:1.5px solid #9498a4; flex:none;}
  .sb-branch.is-on .sb-bdot{background:#10b981; border-color:#10b981;}

  .sb-shocks{display:flex; flex-direction:column; gap:8px;}
  .sb-shock{padding:9px 10px; border-radius:6px; background:#f8f7f3; border:1px solid rgba(17,19,24,.18); cursor:grab; transition:.14s;}
  .sb-shock:hover{border-color:#ff5500; background:#fff; transform:translateX(-2px);}
  .sb-shock.is-used{opacity:.48; border-style:dashed;}
  .sb-shock-top{display:flex; justify-content:space-between; align-items:center; font-size:.75rem; color:#111318;}
  .sb-shock-top i{font-style:normal; color:#8b8f9c; letter-spacing:1px;}
  .sb-shock p{margin:3px 0 0; font-size:.68rem; color:#646874; line-height:1.3;}

  /* BOTTOM LAUNCH BAR */
  .sb-launchbar{display:flex; justify-content:space-between; align-items:center; gap:16px; flex-wrap:wrap; background:#111318; color:#f4f4f5; border-radius:8px; padding:12px 16px;}
  .sb-launch-meta{display:flex; gap:18px; flex-wrap:wrap; font-family:'JetBrains Mono',monospace; font-size:.68rem; color:#9ca3af;}
  .sb-launch-meta b{color:#fff;}
  .sb-launch-btn{display:inline-flex; align-items:center; gap:8px; border-color:#ff5500; padding:10px 22px; font-size:.78rem;}
  .sb-launch-dot{width:8px; height:8px; border-radius:50%; background:#fff;}

  @media (max-width: 1020px) {
    .sb-grid{grid-template-columns:1fr;}
    .sb-entry-cards{grid-template-columns:1fr;}
    .sb-board{height:auto; padding:14px; display:flex; flex-direction:column; gap:10px;}
    .sb-wires{display:none;}
    .sb-center-node, .sb-actor{position:static; transform:none; width:100%;}
  }
`;
