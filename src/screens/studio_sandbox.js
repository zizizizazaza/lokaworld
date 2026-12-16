/**
 * studio_sandbox.js — Modern Spatial Canvas Sandbox (Step 1 Entry ↔ Step 2 Interactive Canvas)
 *   - Restores My Life (Personal) / The World (Macro) mode switch
 *   - Restores collapsed "+ Use Loka Twin" toggle on Step 1 (synced with Step 2 center hub)
 *   - 6 complete scenario presets (3 Personal + 3 World) with custom sliders, clickable actors & draggable shocks
 */

const PRESETS = [
  // PERSONAL (My Life)
  {
    id: 'solo',
    mode: 'personal',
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
      { id: 'viral', ico: '⭐', label: 'Viral Demo Post', desc: '+15K organic reach', effect: +16 },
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
    id: 'moat',
    mode: 'personal',
    keywords: ['skill', 'career', 'moat', '6 months', 'outdated', 'layoff', '护城河', '清零', '职场'],
    ico: '⚡',
    tint: 'amber',
    title: 'AI makes your tool skills outdated every 6 months',
    prompt: 'If frontier AI makes your tool and workflow skills outdated every 6 months, which career path earns more and stays safer over 24 months?',
    horizonUnit: 'Month',
    horizonMax: 24,
    center: { ico: '🎯', role: 'PROTAGONIST', name: '30yo Professional', sub: '$90K salary · 24-month test' },
    params: [
      { id: 'salary', label: 'Current salary', min: 50, max: 200, step: 10, val: 90, fmt: (v) => `$${v}K` },
      { id: 'upskill', label: 'Weekly study hrs', min: 2, max: 20, step: 1, val: 10, fmt: (v) => `${v} hrs` },
      { id: 'cadence', label: 'Model reset cycle', min: 3, max: 18, step: 3, val: 6, fmt: (v) => `${v} mo` },
    ],
    actors: [
      { id: 'cfos', ico: '💼', name: 'Enterprise CFOs', count: 55, role: 'Pay for accountable ROI', impact: +20 },
      { id: 'labs', ico: '🧠', name: 'Frontier AI Labs', count: 45, role: 'Absorb workflows into defaults', impact: -18 },
      { id: 'courses', ico: '📣', name: 'AI Course Sellers', count: 45, role: 'Monetize upgrade anxiety', impact: -10 },
      { id: 'peers', ico: '👥', name: 'Competing Peers', count: 55, role: 'Flood resumes with AI buzzwords', impact: -12 },
    ],
    branches: [
      { id: 'trust', label: 'Core Domain & Client Trust', baseWin: 49 },
      { id: 'physical', label: 'Physical-World Hybrid Role', baseWin: 41 },
      { id: 'tricks', label: 'Chasing AI Tool Tricks', baseWin: 10 },
    ],
    shocks: [
      { id: 'freeze', ico: '🧊', label: 'Q3 Hiring Freeze', desc: 'Layoff risk jumps +12%', effect: -14 },
      { id: 'sponsor', ico: '🤝', label: 'Executive Sponsor', desc: 'Locks key client account', effect: +15 },
      { id: 'release', ico: '⚡', label: 'Major Model Drop', desc: 'Resets prompt workflows overnight', effect: -12 },
    ],
    beats: [
      { m: 6, actor: 'labs', text: 'Frontier model update turns custom prompt workflows into a 1-click built-in feature.' },
      { m: 12, actor: 'cfos', text: 'Hiring managers filter out AI buzzword resumes and reward named ROI owners.' },
      { m: 18, actor: 'peers', text: 'Pure tool operators hit a 34.2% layoff risk while physical-world roles stay at 10.8%.' },
      { m: 24, actor: 'cfos', text: '90% of winning careers built moats outside the screen — client trust ($189K) or physical delivery.' },
    ],
  },
  {
    id: 'bot',
    mode: 'personal',
    keywords: ['bot', 'trading', 'stock', '10,000', '10000', 'sp500', 'voo', '炒股', '交易'],
    ico: '🤖',
    tint: 'mint',
    title: 'You put $10,000 into a weekend AI trading bot',
    prompt: 'If you vibe-code a Nasdaq AI trading bot over a weekend and put $10,000 live for 6 months vs. holding the S&P 500, what happens?',
    horizonUnit: 'Month',
    horizonMax: 6,
    center: { ico: '📈', role: 'PROTAGONIST', name: 'Weekend Builder', sub: '$10K live · 0 quant exp' },
    params: [
      { id: 'stake', label: 'Live capital', min: 2, max: 50, step: 2, val: 10, fmt: (v) => `$${v}K` },
      { id: 'leverage', label: 'Risk per trade', min: 1, max: 10, step: 1, val: 4, fmt: (v) => `${v}%` },
      { id: 'panic', label: 'Panic threshold', min: 5, max: 30, step: 5, val: 15, fmt: (v) => `-${v}%` },
    ],
    actors: [
      { id: 'vol', ico: '🌊', name: 'Nasdaq Volatility', count: 60, role: 'Breaks overfit RSI signals', impact: -20 },
      { id: 'bug', ico: '🐛', name: 'Plausible Code Bugs', count: 45, role: 'Silent edge-case losses', impact: -18 },
      { id: 'spouse', ico: '🏠', name: 'Household Pressure', count: 45, role: 'Triggers mid-run plug pull', impact: -12 },
      { id: 'index', ico: '🏛️', name: 'Passive S&P 500', count: 50, role: 'Steady benchmark ($10,299)', impact: +18 },
    ],
    branches: [
      { id: 'voo', label: 'Hold S&P 500 ETF (VOO)', baseWin: 75 },
      { id: 'bot', label: 'Weekend Vibe-Coded AI Bot', baseWin: 25 },
    ],
    shocks: [
      { id: 'cpi', ico: '📊', label: 'Surprise Inflation Print', desc: 'Intraday 4% Nasdaq whip', effect: -15 },
      { id: 'ratelimit', ico: '🔌', label: 'Broker API Rate Limit', desc: 'Missed stop-loss exit', effect: -16 },
      { id: 'bull', ico: '🚀', label: 'AI Earnings Rally', desc: 'Broad tech surge +8%', effect: +12 },
    ],
    beats: [
      { m: 1, actor: 'bug', text: 'Clean-looking vibe-coded script hides an order-sizing bug during a fast open.' },
      { m: 3, actor: 'vol', text: '56.8% of bot runs hit a >20% drawdown or overfit failure as regime shifts.' },
      { m: 4, actor: 'spouse', text: '45.3% of traders panic on red days and shut the bot off at the bottom.' },
      { m: 6, actor: 'index', text: 'Only 19.6% beat VOO; median bot ends at $9,009 (worst 10%: $3,092) vs. $10,299.' },
    ],
  },

  // WORLD (The World)
  {
    id: 'robotaxi',
    mode: 'economic',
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
    mode: 'economic',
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
  {
    id: 'apiwar',
    mode: 'economic',
    keywords: ['api', 'open-source', 'price', '50%', 'gpu', 'data center', '大模型', '降价'],
    ico: '💥',
    tint: 'indigo',
    title: 'Open-source AI cuts API prices another 50%',
    prompt: 'If open-source AI labs cut frontier API prices by another 50% overnight, who breaks first over 12 months across labs, VCs, startups, and GPU data centers?',
    horizonUnit: 'Month',
    horizonMax: 12,
    center: { ico: '⚡', role: 'PRICE SHOCK', name: '-50% Frontier API', sub: '502 actors · 70% multi-model' },
    params: [
      { id: 'cut', label: 'API price cut', min: 20, max: 80, step: 5, val: 50, fmt: (v) => `-${v}%` },
      { id: 'routing', label: 'Multi-model buyers', min: 20, max: 95, step: 5, val: 70, fmt: (v) => `${v}%` },
      { id: 'capex', label: 'Locked GPU capex', min: 30, max: 95, step: 5, val: 76, fmt: (v) => `${v}%` },
    ],
    actors: [
      { id: 'dc', ico: '🏗️', name: 'GPU Data Centers', count: 130, role: '$182.4B fixed capex exposed', impact: -24 },
      { id: 'vc', ico: '💼', name: 'Venture Investors', count: 120, role: 'Pull $72B (-30%) in Q1–Q2', impact: -18 },
      { id: 'apps', ico: '📱', name: 'AI App Startups', count: 132, role: 'Month 3 margin trough (-26.8pt)', impact: -14 },
      { id: 'labs', ico: '🧪', name: 'Closed Frontier Labs', count: 120, role: 'Variable compute ($7.2B profit)', impact: +15 },
    ],
    branches: [
      { id: 'fixed', label: 'Fixed Data Center Capex Hit', baseWin: 56 },
      { id: 'vc_pull', label: 'VC Q1–Q2 Retrenchment', baseWin: 27 },
      { id: 'startup', label: 'Wrapper Startup Squeeze', baseWin: 17 },
    ],
    shocks: [
      { id: 'm4', ico: '📈', label: 'Month 4 Volume Mirage', desc: 'Delays GPU capex cuts', effect: -15 },
      { id: 'lockin', ico: '🔒', label: 'Workflow Lock-in', desc: 'Protects vertical app margins', effect: +14 },
      { id: 'dump', ico: '💸', label: 'Zero-Margin Inference', desc: 'Open clouds take 67% volume', effect: -12 },
    ],
    beats: [
      { m: 3, actor: 'apps', text: 'Enterprise buyers immediately demand discounts; startup gross margins drop 26.8 points.' },
      { m: 4, actor: 'dc', text: 'Token volume surges temporarily lift GPU rents, masking the slowdown.' },
      { m: 6, actor: 'vc', text: 'With zero contract shield, venture investors pull $72B (-30%) off the table.' },
      { m: 12, actor: 'dc', text: 'Closed labs keep $7.2B profit, while $182.4B (76%) of fixed data center capex faces repricing.' },
    ],
  },
];

function pickPreset(promptText, mode) {
  const lower = (promptText || '').toLowerCase();
  const pool = PRESETS.filter((p) => p.mode === mode);
  for (const p of pool) {
    if (p.keywords.some((k) => lower.includes(k))) return p;
  }
  for (const p of PRESETS) {
    if (p.keywords.some((k) => lower.includes(k))) return p;
  }
  return pool[0] || PRESETS[0];
}

export function mountSandboxHome({ homeEl, esc, initialMode = 'personal', onModeChange, onRunRealBackend, onWatchReplay }) {
  let step = 'entry'; // 'entry' | 'sandbox'
  let mode = initialMode === 'economic' ? 'economic' : 'personal';
  let currentPrompt = '';
  let preset = PRESETS[0];
  let paramVals = {};
  let activeActors = new Set();
  let activeBranches = new Set();
  let droppedShocks = [];
  let twinAttached = false;
  let twinDrawerOpen = false;
  let twinTraits = { risk: 60, grit: 72, outreach: 40 };
  let runState = 'idle';
  let runTimer = null;
  let activeBeatIdx = -1;

  function twinTag() {
    const r = twinTraits.risk >= 65 ? 'Bold risk' : (twinTraits.risk <= 35 ? 'Cautious' : 'Balanced');
    const g = twinTraits.grit >= 65 ? 'High grit' : 'Steady grit';
    const o = twinTraits.outreach >= 65 ? 'Proactive seller' : (twinTraits.outreach <= 35 ? 'Dislikes cold sales' : 'Selective sales');
    return `${r} · ${g} · ${o}`;
  }

  function loadScenario(promptText, forcedMode) {
    if (forcedMode) {
      mode = forcedMode;
      onModeChange && onModeChange(mode);
    }
    currentPrompt = promptText.trim();
    preset = pickPreset(currentPrompt, mode);
    mode = preset.mode;
    onModeChange && onModeChange(mode);
    paramVals = {};
    preset.params.forEach((p) => { paramVals[p.id] = p.val; });
    activeActors = new Set(preset.actors.map((a) => a.id));
    activeBranches = new Set(preset.branches.map((b) => b.id));
    droppedShocks = [];
    if (mode !== 'personal') twinAttached = false;
    twinDrawerOpen = false;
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
    const isPers = mode === 'personal';
    const deck = PRESETS.filter((p) => p.mode === mode);
    const placeholder = isPers
      ? 'If I start a one-person business with $5,000, what happens in 12 months?'
      : 'If every taxi in a major city turns into a robotaxi overnight, what happens in 12 months?';

    const twinDrawer = (isPers && twinDrawerOpen) ? `
      <div class="mx-twin-drawer">
        <div class="mx-td-head">
          <div>
            <b>Use your Loka Twin</b>
            <span>Optional — import your behavioral model from chat.loka.global or tune traits below.</span>
          </div>
          <div class="mx-td-acts">
            <a class="mx-td-sync" href="https://chat.loka.global/" target="_blank" rel="noopener">Connect chat.loka.global &nearr;</a>
            <button type="button" class="mx-td-x" id="mx-td-x" aria-label="Close">&times;</button>
          </div>
        </div>
        <div class="mx-td-grid">
          ${[
            ['risk', 'Risk appetite'],
            ['grit', 'Burnout resilience'],
            ['outreach', 'Sales comfort'],
          ].map(([k, lbl]) => `
            <div class="mx-slider-row">
              <div class="mx-slider-meta"><span>${lbl}</span><b data-tval="${k}">${twinTraits[k]}%</b></div>
              <div class="mx-pill-track">
                <div class="mx-pill-fill" data-tfill="${k}" style="width:${twinTraits[k]}%"></div>
                <input type="range" min="10" max="95" value="${twinTraits[k]}" data-tparam="${k}">
              </div>
            </div>`).join('')}
        </div>
        <div class="mx-td-foot">
          <span id="mx-td-sum">${esc(twinTag())}</span>
          <button type="button" class="mx-solid-btn" id="mx-td-apply">${twinAttached ? 'Disable Twin' : 'Attach to Sandbox'}</button>
        </div>
      </div>` : '';

    homeEl.innerHTML = `
      <div class="mx-entry">
        <h1 class="mx-title">What if<span class="mx-q">...?</span></h1>
        <div class="mx-mode-pills" role="radiogroup" aria-label="Simulation mode">
          <button type="button" role="radio" class="mx-mode-pill${isPers ? ' is-on' : ''}" data-mode="personal" aria-checked="${isPers}">My Life</button>
          <button type="button" role="radio" class="mx-mode-pill${!isPers ? ' is-on' : ''}" data-mode="economic" aria-checked="${!isPers}">The World</button>
        </div>

        <div class="mx-composer">
          <textarea id="mx-input" rows="2" placeholder="${placeholder}">${esc(currentPrompt)}</textarea>
          <div class="mx-comp-bar">
            <div class="mx-comp-left">
              ${isPers ? `<button type="button" class="mx-twin-chip${twinAttached ? ' is-on' : ''}" id="mx-twin-open">${twinAttached ? '● Loka Twin on' : '+ Use Loka Twin'}</button>` : `<span class="mx-hint">200+ autonomous actors · dynamic sandbox</span>`}
            </div>
            <button type="button" class="mx-cta" id="mx-enter">Open Sandbox <span>&rarr;</span></button>
          </div>
        </div>
        ${twinDrawer}

        <div class="mx-cards">
          ${deck.map((p) => `
            <button type="button" class="mx-card is-${p.tint}" data-preset="${esc(p.prompt)}" data-pmode="${p.mode}">
              <span class="mx-card-ico">${p.ico}</span>
              <span class="mx-card-title">${esc(p.title)}</span>
            </button>`).join('')}
        </div>
        <button type="button" class="mx-replay" id="mx-replay">&#9654; Watch a live 100-agent replay</button>
      </div>`;

    const inp = homeEl.querySelector('#mx-input');
    const go = () => loadScenario(inp.value.trim() || deck[0].prompt, mode);
    homeEl.querySelector('#mx-enter').addEventListener('click', go);
    inp.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); go(); } });
    homeEl.querySelectorAll('[data-mode]').forEach((b) => b.addEventListener('click', () => {
      currentPrompt = inp.value;
      mode = b.dataset.mode;
      twinDrawerOpen = false;
      onModeChange && onModeChange(mode);
      renderEntry();
    }));
    homeEl.querySelector('#mx-twin-open')?.addEventListener('click', () => {
      currentPrompt = inp.value;
      twinDrawerOpen = !twinDrawerOpen;
      renderEntry();
    });
    homeEl.querySelector('#mx-td-x')?.addEventListener('click', () => {
      currentPrompt = inp.value;
      twinDrawerOpen = false;
      renderEntry();
    });
    homeEl.querySelector('#mx-td-apply')?.addEventListener('click', () => {
      currentPrompt = inp.value;
      twinAttached = !twinAttached;
      if (twinAttached) twinDrawerOpen = false;
      renderEntry();
    });
    homeEl.querySelectorAll('[data-tparam]').forEach((sl) => sl.addEventListener('input', () => {
      const k = sl.dataset.tparam;
      twinTraits[k] = Number(sl.value);
      twinAttached = true;
      const valEl = homeEl.querySelector(`[data-tval="${k}"]`);
      if (valEl) valEl.textContent = `${twinTraits[k]}%`;
      const fillEl = homeEl.querySelector(`[data-tfill="${k}"]`);
      if (fillEl) fillEl.style.width = `${twinTraits[k]}%`;
      const sumEl = homeEl.querySelector('#mx-td-sum');
      if (sumEl) sumEl.textContent = twinTag();
    }));
    homeEl.querySelectorAll('[data-preset]').forEach((b) => b.addEventListener('click', () => loadScenario(b.dataset.preset, b.dataset.pmode)));
    homeEl.querySelector('#mx-replay').addEventListener('click', () => onWatchReplay && onWatchReplay());
  }

  function renderSandbox() {
    const isPers = mode === 'personal';
    const activeActorTotal = preset.actors.filter((a) => activeActors.has(a.id)).reduce((s, a) => s + a.count, 0);
    const beat = activeBeatIdx >= 0 ? preset.beats[activeBeatIdx] : null;
    const outcomes = runState === 'done' ? computeOutcome() : [];

    homeEl.innerHTML = `
      <div class="mx-canvas-shell">
        <header class="mx-top">
          <button type="button" class="mx-back" id="mx-back">&larr; What if...?</button>
          <div class="mx-scn-pill" title="${esc(currentPrompt)}">${esc(currentPrompt)}</div>
          <div class="mx-pills-right">
            <span class="mx-stat-pill"><i class="mx-live-dot${runState === 'running' ? ' is-run' : ''}"></i>${activeActorTotal} actors</span>
            ${droppedShocks.length ? `<span class="mx-stat-pill is-shock">${droppedShocks.length} ${droppedShocks.length === 1 ? 'shock' : 'shocks'}</span>` : ''}
          </div>
        </header>

        <div class="mx-stage-grid">
          <aside class="mx-island">
            <div class="mx-island-title">Tune the World</div>
            <div class="mx-sliders">
              ${preset.params.map((p) => {
                const v = paramVals[p.id];
                const pct = Math.round(((v - p.min) / Math.max(1, p.max - p.min)) * 100);
                return `
                <div class="mx-slider-row">
                  <div class="mx-slider-meta"><span>${esc(p.label)}</span><b data-pval="${p.id}">${esc(p.fmt(v))}</b></div>
                  <div class="mx-pill-track">
                    <div class="mx-pill-fill" data-pfill="${p.id}" style="width:${pct}%"></div>
                    <input type="range" min="${p.min}" max="${p.max}" step="${p.step}" value="${v}" data-param="${p.id}">
                  </div>
                </div>`;
              }).join('')}
            </div>

            ${isPers ? `
            <div class="mx-twin-card${twinAttached ? ' is-on' : ''}">
              <div class="mx-twin-row">
                <div>
                  <b>Loka Twin</b>
                  <span>${twinAttached ? esc(twinTag()) : 'Optional · chat.loka.global'}</span>
                </div>
                <button type="button" class="mx-toggle${twinAttached ? ' is-on' : ''}" id="mx-twin-toggle" aria-pressed="${twinAttached}"><i></i></button>
              </div>
              ${twinAttached ? `<a class="mx-twin-link" href="https://chat.loka.global/" target="_blank" rel="noopener">Sync on chat.loka.global &nearr;</a>` : ''}
            </div>` : ''}
          </aside>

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
                <span>${twinAttached ? esc(twinTag()) : esc(preset.center.sub)}</span>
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

    homeEl.querySelector('#mx-twin-toggle')?.addEventListener('click', () => {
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
      const twinTxt = twinAttached ? ` | Protagonist: My Loka Twin (${twinTag()})` : '';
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
  .mx-entry{max-width:780px; width:100%; margin:clamp(36px,9vh,104px) auto 0; display:flex; flex-direction:column; align-items:center; text-align:center;}
  .mx-title{font-family:'Familjen Grotesk','Inter Tight',sans-serif; font-weight:700; font-size:clamp(3.6rem,6.8vw,5.4rem); line-height:1; letter-spacing:-.045em; color:#0f172a; margin:0;}
  .mx-q{display:inline-block; background:linear-gradient(125deg,#4f46e5 0%,#ec4899 58%,#f59e0b 100%); -webkit-background-clip:text; background-clip:text; color:transparent; transform:rotate(-3deg); margin-left:2px;}

  .mx-mode-pills{display:inline-flex; gap:4px; padding:4px; border-radius:999px; background:rgba(15,23,42,.055); margin-top:22px;}
  .mx-mode-pill{border:0; background:transparent; padding:8px 18px; border-radius:999px; font:inherit; font-size:.84rem; font-weight:600; color:#64748b; cursor:pointer; transition:.18s ease;}
  .mx-mode-pill:hover{color:#0f172a;}
  .mx-mode-pill.is-on{background:#fff; color:#0f172a; box-shadow:0 4px 12px rgba(15,23,42,.08);}

  .mx-composer{width:100%; max-width:700px; margin-top:18px; background:rgba(255,255,255,.92); backdrop-filter:blur(16px); border:1px solid rgba(15,23,42,.07); border-radius:24px; padding:18px 20px 14px; box-shadow:0 24px 60px rgba(15,23,42,.07), 0 2px 6px rgba(15,23,42,.03); transition:box-shadow .2s, border-color .2s;}
  .mx-composer:focus-within{border-color:rgba(79,70,229,.32); box-shadow:0 26px 64px rgba(79,70,229,.12), 0 0 0 4px rgba(99,102,241,.08);}
  .mx-composer textarea{width:100%; border:0; outline:none; resize:none; background:transparent; font:inherit; font-size:1rem; line-height:1.55; color:#0f172a;}
  .mx-comp-bar{display:flex; justify-content:space-between; align-items:center; gap:12px; margin-top:10px;}
  .mx-comp-left{display:flex; align-items:center; gap:8px;}
  .mx-hint{font-size:.78rem; color:#94a3b8;}
  .mx-twin-chip{border:1px solid rgba(15,23,42,.1); background:#f8fafc; color:#475569; font:inherit; font-size:.78rem; font-weight:600; padding:7px 13px; border-radius:999px; cursor:pointer; transition:.15s;}
  .mx-twin-chip:hover{color:#0f172a; border-color:#4f46e5; background:#fff;}
  .mx-twin-chip.is-on{background:rgba(79,70,229,.1); border-color:#4f46e5; color:#4f46e5;}

  .mx-twin-drawer{width:100%; max-width:700px; margin-top:10px; padding:16px 18px; border-radius:20px; background:rgba(255,255,255,.94); backdrop-filter:blur(16px); border:1px solid rgba(79,70,229,.22); box-shadow:0 16px 36px rgba(79,70,229,.09); text-align:left;}
  .mx-td-head{display:flex; justify-content:space-between; align-items:flex-start; gap:12px; flex-wrap:wrap; padding-bottom:12px; border-bottom:1px solid rgba(15,23,42,.06);}
  .mx-td-head b{display:block; font-size:.86rem; color:#0f172a;}
  .mx-td-head span{display:block; font-size:.74rem; color:#64748b; margin-top:2px;}
  .mx-td-acts{display:flex; align-items:center; gap:8px;}
  .mx-td-sync{font-size:.74rem; font-weight:600; color:#4f46e5; text-decoration:none; padding:5px 11px; border-radius:999px; background:rgba(79,70,229,.09);}
  .mx-td-x{border:0; background:transparent; color:#64748b; font-size:1.1rem; cursor:pointer; padding:2px 6px;}
  .mx-td-grid{display:grid; grid-template-columns:repeat(3,1fr); gap:14px; margin-top:12px;}
  .mx-td-foot{display:flex; justify-content:space-between; align-items:center; gap:12px; margin-top:14px; padding-top:10px; border-top:1px solid rgba(15,23,42,.06); font-size:.76rem; color:#4f46e5; font-weight:500;}

  .mx-cta{border:0; background:linear-gradient(125deg,#4f46e5 0%,#7c3aed 100%); color:#fff; font:inherit; font-size:.82rem; font-weight:600; padding:10px 18px; border-radius:999px; cursor:pointer; box-shadow:0 10px 24px rgba(79,70,229,.26); transition:transform .16s ease, box-shadow .16s ease, filter .16s ease;}
  .mx-cta:hover{transform:translateY(-1px); filter:brightness(1.06); box-shadow:0 14px 28px rgba(79,70,229,.32);}
  .mx-cta:disabled{opacity:.65; cursor:wait; transform:none;}

  .mx-cards{width:100%; max-width:760px; display:grid; grid-template-columns:repeat(3,1fr); gap:14px; margin-top:24px;}
  .mx-card{display:flex; flex-direction:column; align-items:flex-start; justify-content:space-between; gap:14px; min-height:128px; padding:18px; border-radius:22px; border:1px solid rgba(15,23,42,.06); background:#fff; text-align:left; cursor:pointer; box-shadow:0 10px 28px rgba(15,23,42,.04); transition:transform .22s cubic-bezier(.16,1,.3,1), box-shadow .22s ease;}
  .mx-card:hover{transform:translateY(-4px); box-shadow:0 20px 40px rgba(79,70,229,.11);}
  .mx-card.is-indigo{background:linear-gradient(155deg,#ffffff 45%,#eef2ff 100%);}
  .mx-card.is-amber{background:linear-gradient(155deg,#ffffff 45%,#fffbeb 100%);}
  .mx-card.is-mint{background:linear-gradient(155deg,#ffffff 45%,#ecfdf5 100%);}
  .mx-card.is-rose{background:linear-gradient(155deg,#ffffff 45%,#fff1f2 100%);}
  .mx-card-ico{width:38px; height:38px; border-radius:13px; background:#fff; display:flex; align-items:center; justify-content:center; font-size:1.15rem; line-height:1; box-shadow:0 6px 14px rgba(15,23,42,.06);}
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
  .mx-twin-row span{display:block; font-size:.69rem; color:#64748b; margin-top:2px; line-height:1.3;}
  .mx-toggle{width:40px; height:23px; border-radius:999px; border:0; background:#cbd5e1; padding:2px; cursor:pointer; display:flex; align-items:center; transition:.2s; flex:none;}
  .mx-toggle i{width:19px; height:19px; border-radius:50%; background:#fff; box-shadow:0 2px 6px rgba(15,23,42,.18); transition:transform .2s cubic-bezier(.16,1,.3,1);}
  .mx-toggle.is-on{background:linear-gradient(125deg,#4f46e5,#7c3aed);}
  .mx-toggle.is-on i{transform:translateX(17px);}
  .mx-twin-link{display:inline-block; margin-top:8px; font-size:.7rem; font-weight:600; color:#4f46e5; text-decoration:none;}

  .mx-canvas{background:rgba(255,255,255,.72); backdrop-filter:blur(20px); border:1px solid rgba(15,23,42,.06); border-radius:28px; padding:16px; box-shadow:0 22px 60px rgba(15,23,42,.06); display:flex; flex-direction:column; gap:12px; transition:box-shadow .2s, border-color .2s;}
  .mx-canvas.is-over{border-color:#6366f1; box-shadow:0 0 0 4px rgba(99,102,241,.16), 0 22px 60px rgba(79,70,229,.12);}
  .mx-canvas-hint{font-size:.74rem; color:#94a3b8; text-align:center;}

  .mx-world{position:relative; height:352px; border-radius:22px; background:radial-gradient(circle at 50% 50%, rgba(99,102,241,.09) 0%, rgba(255,255,255,.55) 56%, rgba(241,245,249,.65) 100%); overflow:hidden;}
  .mx-curves{position:absolute; inset:0; width:100%; height:100%; pointer-events:none;}
  .mx-curve{fill:none; stroke:rgba(148,163,184,.28); stroke-width:2; stroke-dasharray:5 5; transition:.25s;}
  .mx-curve.is-on{stroke:url(#mxLineGrad); stroke-dasharray:none; stroke-width:2.2;}

  .mx-hub{position:absolute; left:50%; top:50%; transform:translate(-50%,-50%); width:180px; padding:14px 16px; border-radius:22px; background:#0f172a; color:#fff; text-align:center; box-shadow:0 20px 44px rgba(15,23,42,.24); z-index:2; transition:.25s;}
  .mx-hub.is-twin{background:linear-gradient(135deg,#4f46e5,#9333ea); box-shadow:0 20px 44px rgba(79,70,229,.34);}
  .mx-hub.is-pulse{animation:mx-pulse .9s infinite alternate;}
  @keyframes mx-pulse{from{transform:translate(-50%,-50%) scale(1);}to{transform:translate(-50%,-50%) scale(1.05);}}
  .mx-hub-ico{font-size:1.35rem; margin-bottom:2px; line-height:1;}
  .mx-hub-tag{font-size:.64rem; font-weight:700; text-transform:uppercase; letter-spacing:.08em; opacity:.72;}
  .mx-hub b{display:block; font-family:'Familjen Grotesk','Inter',sans-serif; font-size:1.02rem; margin:2px 0;}
  .mx-hub span{display:block; font-size:.68rem; opacity:.78; line-height:1.3;}

  .mx-node{position:absolute; width:min(176px, 41%); padding:11px 13px; border-radius:18px; background:rgba(255,255,255,.94); border:1px solid rgba(15,23,42,.07); text-align:left; cursor:pointer; box-shadow:0 10px 26px rgba(15,23,42,.06); transition:transform .2s cubic-bezier(.16,1,.3,1), box-shadow .2s, opacity .2s; z-index:2;}
  .mx-node:hover{transform:translateY(-3px); box-shadow:0 16px 32px rgba(79,70,229,.12);}
  .mx-node.is-off{opacity:.38; box-shadow:none; background:rgba(241,245,249,.8);}
  .mx-node.is-lit{box-shadow:0 0 0 3px rgba(99,102,241,.38), 0 16px 32px rgba(79,70,229,.18);}
  .mx-node.pos-0{left:14px; top:14px;}
  .mx-node.pos-1{right:14px; top:14px;}
  .mx-node.pos-2{left:14px; bottom:14px;}
  .mx-node.pos-3{right:14px; bottom:14px;}
  .mx-node-top{display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;}
  .mx-node-ico{font-size:1rem; line-height:1;}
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

  .mx-paths{display:flex; flex-direction:column; gap:8px;}
  .mx-path{display:flex; align-items:center; gap:9px; padding:9px 11px; border-radius:14px; border:1px solid transparent; background:#f8fafc; text-align:left; font-size:.76rem; font-weight:500; color:#64748b; cursor:pointer; transition:.15s;}
  .mx-path.is-on{background:#fff; border-color:rgba(99,102,241,.28); color:#0f172a; font-weight:600; box-shadow:0 6px 16px rgba(15,23,42,.04);}
  .mx-check{width:18px; height:18px; border-radius:6px; display:flex; align-items:center; justify-content:center; font-size:.68rem; background:#e2e8f0; color:#fff; flex:none;}
  .mx-path.is-on .mx-check{background:linear-gradient(125deg,#4f46e5,#7c3aed);}

  .mx-shocks{display:flex; flex-direction:column; gap:8px;}
  .mx-shock{display:flex; align-items:center; gap:10px; padding:10px 12px; border-radius:16px; background:#f8fafc; border:1px solid rgba(15,23,42,.05); cursor:grab; transition:transform .16s, box-shadow .16s, background .16s;}
  .mx-shock:hover{background:#fff; transform:translateY(-2px); box-shadow:0 10px 22px rgba(79,70,229,.1);}
  .mx-shock.is-used{opacity:.42;}
  .mx-shock-ico{width:32px; height:32px; border-radius:10px; background:#fff; display:flex; align-items:center; justify-content:center; font-size:.95rem; line-height:1; box-shadow:0 3px 8px rgba(15,23,42,.06); flex:none;}
  .mx-shock b{display:block; font-size:.76rem; color:#0f172a;}
  .mx-shock span{display:block; font-size:.68rem; color:#64748b;}

  .mx-run-btn{width:100%; margin-top:18px; padding:12px 16px; font-size:.84rem;}

  @media (max-width: 1020px) {
    .mx-stage-grid{grid-template-columns:1fr;}
    .mx-cards, .mx-td-grid{grid-template-columns:1fr;}
    .mx-world{height:auto; padding:14px; display:flex; flex-direction:column; gap:10px;}
    .mx-curves{display:none;}
    .mx-hub, .mx-node{position:static; transform:none; width:100%;}
  }
`;
