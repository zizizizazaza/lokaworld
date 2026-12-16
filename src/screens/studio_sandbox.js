/**
 * studio_sandbox.js — Modern Spatial Canvas Sandbox (Step 1 Entry ↔ Step 2 Interactive Canvas)
 *   - Restores My Life (Personal) / The World (Macro) mode switch
 *   - Restores collapsed "+ Use Loka Twin" toggle on Step 1 (synced with Step 2 center hub)
 *   - 6 complete scenario presets (3 Personal + 3 World) with custom sliders, clickable actors & draggable shocks
 */

const ICONS = {
  rocket: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 2.18 0 0 0-2.91-.09z"/><path d="M12 15l-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 7.5-6 11a22.35 22.35 0 0 1-4 2z"/><path d="M9 12H4s.55-3.03 2-4c1.62-1.08 5 0 5 0"/><path d="M12 15v5s3.03-.55 4-2c1.08-1.62 0-5 0-5"/></svg>',
  zap: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>',
  cpu: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 14h3M1 9h3M1 14h3"/></svg>',
  car: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M14 16H9m10 0h3v-3.15a1 1 0 0 0-.84-.99L16 11l-2.7-3.6a1 1 0 0 0-.8-.4H5.24a2 2 0 0 0-1.8 1.1l-.8 1.63A6 6 0 0 0 2 12.42V16h2"/><circle cx="6.5" cy="16.5" r="2.5"/><circle cx="16.5" cy="16.5" r="2.5"/></svg>',
  power: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M18.36 6.64a9 9 0 1 1-12.73 0"/><line x1="12" y1="2" x2="12" y2="12"/></svg>',
  trend: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><polyline points="23 18 13.5 8.5 8.5 13.5 1 6"/><polyline points="17 18 23 18 23 12"/></svg>',
  user: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>',
  users: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>',
  globe: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>',
  shield: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>',
  flame: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.072-2.143-.224-4.054 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.153.433-2.294 1-3a2.5 2.5 0 0 0 2.5 2.5z"/></svg>',
  spark: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.9 5.8L20 10.7l-5 3.6 1.9 5.7L12 16.4 7.1 20 9 14.3 4 10.7l6.1-1.9z"/></svg>',
  layers: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>',
  twin: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><circle cx="9" cy="7" r="3.5"/><path d="M3 20v-1a5 5 0 0 1 5-5h2a5 5 0 0 1 5 5v1"/><path d="M16 4.5a3.2 3.2 0 0 1 0 6.2"/><path d="M18.5 14.5A4.5 4.5 0 0 1 21 18.5V20"/></svg>',
};
const iconSvg = (k) => ICONS[k] || ICONS.layers;
const CUTE_AGENT_AVATAR = `<svg viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <rect width="64" height="64" rx="32" fill="#F4EFE6"/>
  <line x1="32" y1="11" x2="32" y2="18" stroke="#141413" stroke-width="2.6" stroke-linecap="round"/>
  <circle cx="32" cy="9.5" r="4" fill="#D97757"/>
  <rect x="13" y="27" width="5" height="11" rx="2.5" fill="#D97757"/>
  <rect x="46" y="27" width="5" height="11" rx="2.5" fill="#D97757"/>
  <rect x="16" y="18" width="32" height="30" rx="13" fill="#FFFFFF" stroke="#141413" stroke-width="2.4"/>
  <rect x="21" y="24" width="22" height="15" rx="7.5" fill="#141413"/>
  <path d="M25.5 31.5C26.3 29.8 28.2 29.8 29 31.5" stroke="#FFF8F1" stroke-width="2.2" stroke-linecap="round"/>
  <path d="M35 31.5C35.8 29.8 37.7 29.8 38.5 31.5" stroke="#FFF8F1" stroke-width="2.2" stroke-linecap="round"/>
  <circle cx="24" cy="39.5" r="2.2" fill="#F2A68D" opacity="0.85"/>
  <circle cx="40" cy="39.5" r="2.2" fill="#F2A68D" opacity="0.85"/>
  <path d="M29.2 42.5C30.4 43.9 33.6 43.9 34.8 42.5" stroke="#141413" stroke-width="2" stroke-linecap="round"/>
</svg>`;


const PRESETS = [
  // PERSONAL (My Life)
  {
    id: 'solo',
    mode: 'personal',
    keywords: ['solo', 'one-person', 'business', 'saas', '5,000', '5000', 'startup', '一人', '副业', '创业'],
    ico: 'rocket',
    tint: 'indigo',
    title: 'You start a one-person business with $5,000',
    prompt: 'If you start a one-person business with $5,000, 0 followers, and 15 spare hours/week, what happens in 12 months?',
    horizonUnit: 'Month',
    horizonMax: 12,
    center: { ico: 'user', role: 'PROTAGONIST', name: 'Solo Founder', sub: '$5K · 0 followers · 15h/wk' },
    params: [
      { id: 'capital', label: 'Starting capital', min: 1, max: 50, step: 1, val: 5, fmt: (v) => `$${v}K` },
      { id: 'hours', label: 'Weekly hours', min: 5, max: 40, step: 1, val: 15, fmt: (v) => `${v} hrs` },
      { id: 'audience', label: 'Starting followers', min: 0, max: 50, step: 1, val: 0, fmt: (v) => (v === 0 ? '0' : `${v}K`) },
    ],
    actors: [
      { id: 'clones', ico: 'cpu', name: 'AI Clone Rivals', count: 55, role: 'Clone simple tools in 48h', impact: -18 },
      { id: 'smbs', ico: 'layers', name: 'Local SMB Owners', count: 54, role: 'Pay for Friday-ready bots', impact: +24 },
      { id: 'buyers', ico: 'users', name: 'Skeptical Buyers', count: 50, role: 'Demand proof & refunds', impact: -10 },
      { id: 'algo', ico: 'trend', name: 'Social Algorithms', count: 41, role: 'Throttle cold-start links', impact: -12 },
    ],
    branches: [
      { id: 'services', label: 'Custom SMB Services → Product', baseWin: 90 },
      { id: 'saas', label: 'Standalone Micro-SaaS', baseWin: 6 },
      { id: 'templates', label: 'Paid Digital Templates', baseWin: 4 },
    ],
    shocks: [
      { id: 'burnout', ico: 'flame', label: 'Month 5 Burnout', desc: '-40% solo output', effect: -14 },
      { id: 'viral', ico: 'spark', label: 'Viral Demo Post', desc: '+15K organic reach', effect: +16 },
      { id: 'pricewar', ico: 'trend', label: '50% Price Undercut', desc: 'Rivals slash prices', effect: -11 },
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
    ico: 'zap',
    tint: 'amber',
    title: 'AI makes your tool skills outdated every 6 months',
    prompt: 'If frontier AI makes your tool and workflow skills outdated every 6 months, which career path earns more and stays safer over 24 months?',
    horizonUnit: 'Month',
    horizonMax: 24,
    center: { ico: 'user', role: 'PROTAGONIST', name: '30yo Professional', sub: '$90K salary · 24-month test' },
    params: [
      { id: 'salary', label: 'Current salary', min: 50, max: 200, step: 10, val: 90, fmt: (v) => `$${v}K` },
      { id: 'upskill', label: 'Weekly study hrs', min: 2, max: 20, step: 1, val: 10, fmt: (v) => `${v} hrs` },
      { id: 'cadence', label: 'Model reset cycle', min: 3, max: 18, step: 3, val: 6, fmt: (v) => `${v} mo` },
    ],
    actors: [
      { id: 'cfos', ico: 'layers', name: 'Enterprise CFOs', count: 55, role: 'Pay for accountable ROI', impact: +20 },
      { id: 'labs', ico: 'cpu', name: 'Frontier AI Labs', count: 45, role: 'Absorb workflows into defaults', impact: -18 },
      { id: 'courses', ico: 'spark', name: 'AI Course Sellers', count: 45, role: 'Monetize upgrade anxiety', impact: -10 },
      { id: 'peers', ico: 'users', name: 'Competing Peers', count: 55, role: 'Flood resumes with AI buzzwords', impact: -12 },
    ],
    branches: [
      { id: 'trust', label: 'Core Domain & Client Trust', baseWin: 49 },
      { id: 'physical', label: 'Physical-World Hybrid Role', baseWin: 41 },
      { id: 'tricks', label: 'Chasing AI Tool Tricks', baseWin: 10 },
    ],
    shocks: [
      { id: 'freeze', ico: 'shield', label: 'Q3 Hiring Freeze', desc: 'Layoff risk jumps +12%', effect: -14 },
      { id: 'sponsor', ico: 'users', label: 'Executive Sponsor', desc: 'Locks key client account', effect: +15 },
      { id: 'release', ico: 'zap', label: 'Major Model Drop', desc: 'Resets prompt workflows overnight', effect: -12 },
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
    ico: 'cpu',
    tint: 'mint',
    title: 'You put $10,000 into a weekend AI trading bot',
    prompt: 'If you vibe-code a Nasdaq AI trading bot over a weekend and put $10,000 live for 6 months vs. holding the S&P 500, what happens?',
    horizonUnit: 'Month',
    horizonMax: 6,
    center: { ico: 'trend', role: 'PROTAGONIST', name: 'Weekend Builder', sub: '$10K live · 0 quant exp' },
    params: [
      { id: 'stake', label: 'Live capital', min: 2, max: 50, step: 2, val: 10, fmt: (v) => `$${v}K` },
      { id: 'leverage', label: 'Risk per trade', min: 1, max: 10, step: 1, val: 4, fmt: (v) => `${v}%` },
      { id: 'panic', label: 'Panic threshold', min: 5, max: 30, step: 5, val: 15, fmt: (v) => `-${v}%` },
    ],
    actors: [
      { id: 'vol', ico: 'trend', name: 'Nasdaq Volatility', count: 60, role: 'Breaks overfit RSI signals', impact: -20 },
      { id: 'bug', ico: 'shield', name: 'Plausible Code Bugs', count: 45, role: 'Silent edge-case losses', impact: -18 },
      { id: 'spouse', ico: 'user', name: 'Household Pressure', count: 45, role: 'Triggers mid-run plug pull', impact: -12 },
      { id: 'index', ico: 'layers', name: 'Passive S&P 500', count: 50, role: 'Steady benchmark ($10,299)', impact: +18 },
    ],
    branches: [
      { id: 'voo', label: 'Hold S&P 500 ETF (VOO)', baseWin: 75 },
      { id: 'bot', label: 'Weekend Vibe-Coded AI Bot', baseWin: 25 },
    ],
    shocks: [
      { id: 'cpi', ico: 'trend', label: 'Surprise Inflation Print', desc: 'Intraday 4% Nasdaq whip', effect: -15 },
      { id: 'ratelimit', ico: 'power', label: 'Broker API Rate Limit', desc: 'Missed stop-loss exit', effect: -16 },
      { id: 'bull', ico: 'rocket', label: 'AI Earnings Rally', desc: 'Broad tech surge +8%', effect: +12 },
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
    ico: 'car',
    tint: 'amber',
    title: 'Every taxi turns into a robotaxi overnight',
    prompt: 'If a 5-million-person city replaces all 60,000 ride-hailing drivers with 50%-cheaper robotaxis overnight, what happens in 12 months?',
    horizonUnit: 'Month',
    horizonMax: 12,
    center: { ico: 'car', role: 'SHOCK CORE', name: '24/7 Robotaxi Fleet', sub: '50% fare cut · 60K displaced' },
    params: [
      { id: 'farecut', label: 'Fare reduction', min: 15, max: 70, step: 5, val: 50, fmt: (v) => `-${v}%` },
      { id: 'empty', label: 'Empty cruising', min: 5, max: 45, step: 5, val: 25, fmt: (v) => `${v}%` },
      { id: 'speed', label: 'Fleet rollout', min: 10, max: 100, step: 10, val: 100, fmt: (v) => `${v}%` },
    ],
    actors: [
      { id: 'drivers', ico: 'users', name: 'Displaced Drivers', count: 60, role: '60K shift to gig & logistics', impact: -18 },
      { id: 'couriers', ico: 'car', name: 'Delivery Couriers', count: 45, role: 'Hourly pay drops 8%–18%', impact: -12 },
      { id: 'parking', ico: 'layers', name: 'Parking Garages', count: 45, role: 'Occupancy drops 78% → 45%', impact: -14 },
      { id: 'nightlife', ico: 'spark', name: 'Bars & Nightlife', count: 50, role: '+3% to +9% late-night spend', impact: +15 },
    ],
    branches: [
      { id: 'unregulated', label: 'Uncapped 24/7 Cruising', baseWin: 58 },
      { id: 'curbfee', label: 'Congestion + Curb Fee', baseWin: 28 },
      { id: 'retrain', label: 'Driver Transition Fund', baseWin: 14 },
    ],
    shocks: [
      { id: 'strike', ico: 'shield', label: 'Curbside Protest', desc: '60-day rollout pause', effect: -15 },
      { id: 'charging', ico: 'zap', label: 'Garage → EV Hubs', desc: 'Garages pivot to charging', effect: +12 },
      { id: 'crash', ico: 'flame', label: 'Rain Incident', desc: '-25% rider trust for 60d', effect: -18 },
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
    ico: 'power',
    tint: 'rose',
    title: 'Every cloud AI service goes offline for 30 days',
    prompt: 'If every major cloud AI service — medical triage, bank fraud APIs, and security models — went offline globally for 30 days, what happens?',
    horizonUnit: 'Day',
    horizonMax: 30,
    center: { ico: 'globe', role: 'OUTAGE CORE', name: 'Global Cloud AI Off', sub: 'Zero APIs · 30-day blackout' },
    params: [
      { id: 'duration', label: 'Outage length', min: 5, max: 60, step: 5, val: 30, fmt: (v) => `${v} days` },
      { id: 'drills', label: 'Manual drills ready', min: 0, max: 100, step: 10, val: 10, fmt: (v) => `${v}%` },
      { id: 'local', label: 'Local backup models', min: 0, max: 80, step: 10, val: 15, fmt: (v) => `${v}%` },
    ],
    actors: [
      { id: 'er', ico: 'shield', name: 'Hospital ER Triage', count: 50, role: 'Wait times 2× within hours', impact: -25 },
      { id: 'banks', ico: 'layers', name: 'Bank Fraud Desks', count: 50, role: 'Detection falls 90% → 55%', impact: -20 },
      { id: 'cyber', ico: 'shield', name: 'Cyber Defense / SOC', count: 50, role: 'Phishing +300%, defense 4× slower', impact: -22 },
      { id: 'labs', ico: 'twin', name: 'Biomed & Companions', count: 50, role: 'Lab output -60%; usage -95%', impact: -12 },
    ],
    branches: [
      { id: 'no_prep', label: 'Status Quo (No Manual Drills)', baseWin: 74 },
      { id: 'drilled', label: 'Rehearsed Manual Fallback (<$900M)', baseWin: 18 },
      { id: 'hybrid', label: 'Local On-Prem Backup Models', baseWin: 8 },
    ],
    shocks: [
      { id: 'phish', ico: 'flame', label: 'Phishing Wave', desc: 'Hits silent fraud desks Day 3', effect: -18 },
      { id: 'paper', ico: 'layers', label: 'Paper ER Protocols', desc: 'Cuts ER backlog by 30%', effect: +14 },
      { id: 'panic', ico: 'power', label: 'Clearing Freeze', desc: '48-hr manual review queue', effect: -16 },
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
    ico: 'trend',
    tint: 'indigo',
    title: 'Open-source AI cuts API prices another 50%',
    prompt: 'If open-source AI labs cut frontier API prices by another 50% overnight, who breaks first over 12 months across labs, VCs, startups, and GPU data centers?',
    horizonUnit: 'Month',
    horizonMax: 12,
    center: { ico: 'zap', role: 'PRICE SHOCK', name: '-50% Frontier API', sub: '502 actors · 70% multi-model' },
    params: [
      { id: 'cut', label: 'API price cut', min: 20, max: 80, step: 5, val: 50, fmt: (v) => `-${v}%` },
      { id: 'routing', label: 'Multi-model buyers', min: 20, max: 95, step: 5, val: 70, fmt: (v) => `${v}%` },
      { id: 'capex', label: 'Locked GPU capex', min: 30, max: 95, step: 5, val: 76, fmt: (v) => `${v}%` },
    ],
    actors: [
      { id: 'dc', ico: 'layers', name: 'GPU Data Centers', count: 130, role: '$182.4B fixed capex exposed', impact: -24 },
      { id: 'vc', ico: 'layers', name: 'Venture Investors', count: 120, role: 'Pull $72B (-30%) in Q1–Q2', impact: -18 },
      { id: 'apps', ico: 'cpu', name: 'AI App Startups', count: 132, role: 'Month 3 margin trough (-26.8pt)', impact: -14 },
      { id: 'labs', ico: 'cpu', name: 'Closed Frontier Labs', count: 120, role: 'Variable compute ($7.2B profit)', impact: +15 },
    ],
    branches: [
      { id: 'fixed', label: 'Fixed Data Center Capex Hit', baseWin: 56 },
      { id: 'vc_pull', label: 'VC Q1–Q2 Retrenchment', baseWin: 27 },
      { id: 'startup', label: 'Wrapper Startup Squeeze', baseWin: 17 },
    ],
    shocks: [
      { id: 'm4', ico: 'trend', label: 'Month 4 Volume Mirage', desc: 'Delays GPU capex cuts', effect: -15 },
      { id: 'lockin', ico: 'shield', label: 'Workflow Lock-in', desc: 'Protects vertical app margins', effect: +14 },
      { id: 'dump', ico: 'trend', label: 'Zero-Margin Inference', desc: 'Open clouds take 67% volume', effect: -12 },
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

export function mountSandboxHome({ homeEl, shellEl, esc, initialMode = 'personal', onModeChange, onExitHome, onRunRealBackend, onWatchReplay }) {
  let step = 'entry'; // 'entry' | 'sandbox'
  let mode = initialMode === 'economic' ? 'economic' : 'personal';
  let currentPrompt = '';
  let preset = PRESETS[0];
  let paramVals = {};
  let activeActors = new Set();
  let activeBranches = new Set();
  let droppedShocks = [];
  let twinAuthorized = false;
  let twinAuthModal = false;
  let twinAuthorizing = false;
  let twinAttached = false;
  let twinDrawerOpen = false;
  let twinProfile = {
    hasData: true,
    name: 'Ellie’s Twin',
    dataFit: 92,
    similarity: 88,
    entries: 1284,
    strengths: ['Product Strategy', 'Solo Business', 'Career Moves', 'Negotiation'],
  };
  let runState = 'idle';
  let runTimer = null;
  let activeBeatIdx = -1;

  function twinTag() {
    if (!twinProfile.hasData) return 'No data yet · chat.loka.global';
    return `${twinProfile.similarity}% like you · ${twinProfile.entries.toLocaleString()} memories`;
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

    const twinDrawer = (isPers && twinAuthorized && twinDrawerOpen) ? `
      <div class="mx-twin-drawer">
        <div class="mx-tc-head">
          <div class="mx-tc-who">
            <div class="mx-tc-ava">${CUTE_AGENT_AVATAR}</div>
            <div>
              <div class="mx-tc-name-row">
                <b>${esc(twinProfile.name)}</b>
                <span class="mx-tc-status${twinProfile.hasData ? ' is-ready' : ''}">
                  <i></i>${twinProfile.hasData ? 'Data Ready' : 'No Data Yet'}
                </span>
              </div>
              <span class="mx-tc-sub">${twinProfile.hasData ? 'Synced from chat.loka.global · Ready to step into your simulation' : 'Start a quick chat on chat.loka.global to train your Twin'}</span>
            </div>
          </div>
          <button type="button" class="mx-td-x" id="mx-td-x" aria-label="Close">&times;</button>
        </div>

        <div class="mx-tc-stats">
          <div class="mx-tc-stat">
            <span class="mx-tc-lbl">Data Fit</span>
            <b>${twinProfile.hasData ? `${twinProfile.dataFit}%` : '—'}</b>
            <div class="mx-tc-bar"><i style="width:${twinProfile.hasData ? twinProfile.dataFit : 0}%"></i></div>
          </div>
          <div class="mx-tc-stat">
            <span class="mx-tc-lbl">Similarity to You</span>
            <b>${twinProfile.hasData ? `${twinProfile.similarity}%` : '—'}</b>
            <div class="mx-tc-bar"><i style="width:${twinProfile.hasData ? twinProfile.similarity : 0}%"></i></div>
          </div>
          <div class="mx-tc-stat">
            <span class="mx-tc-lbl">Data Entries</span>
            <b>${twinProfile.hasData ? twinProfile.entries.toLocaleString() : '0'}</b>
            <span class="mx-tc-note">memories &amp; choices</span>
          </div>
        </div>

        <div class="mx-tc-skills">
          <span class="mx-tc-lbl">Best At</span>
          <div class="mx-tc-tags">
            ${twinProfile.strengths.map((st) => `<span class="mx-tc-tag">${esc(st)}</span>`).join('')}
          </div>
        </div>

        <div class="mx-tc-foot">
          <div class="mx-tc-foot-l">
            <a class="mx-tc-link" href="https://chat.loka.global/" target="_blank" rel="noopener">Manage on chat.loka.global &nearr;</a>
            <button type="button" class="mx-tc-disc" id="mx-td-disc">Disconnect</button>
          </div>
          <button type="button" class="mx-tc-cta${twinAttached ? ' is-on' : ''}" id="mx-td-apply">
            ${twinAttached ? '✓ Using My Twin' : 'Bring Twin into Sandbox'}
          </button>
        </div>
      </div>` : '';


    const authModal = twinAuthModal ? `
      <div class="mx-modal-scrim" id="mx-auth-scrim">
        <div class="mx-modal" role="dialog" aria-modal="true" aria-labelledby="mx-auth-title">
          <div class="mx-imp-head">
            <div>
              <h3 id="mx-auth-title">Import your Twin</h3>
              <p>Choose a platform to sync your behavioral profile</p>
            </div>
            <button type="button" class="mx-td-x" id="mx-auth-cancel" aria-label="Close">&times;</button>
          </div>

          <div class="mx-imp-list">
            <div class="mx-imp-row is-primary">
              <div class="mx-imp-l">
                <span class="mx-imp-ico is-loka">${iconSvg('twin')}</span>
                <div>
                  <b>Loka Chat</b>
                  <span>chat.loka.global</span>
                </div>
              </div>
              <button type="button" class="mx-cta mx-imp-btn" id="mx-auth-confirm" ${twinAuthorizing ? 'disabled' : ''}>
                ${twinAuthorizing ? 'Connecting...' : 'Connect'}
              </button>
            </div>

            <div class="mx-imp-row is-soon">
              <div class="mx-imp-l">
                <span class="mx-imp-ico">${iconSvg('cpu')}</span>
                <div>
                  <b>ChatGPT Memory</b>
                  <span>Import personal preferences</span>
                </div>
              </div>
              <span class="mx-soon-tag">Soon</span>
            </div>

            <div class="mx-imp-row is-soon">
              <div class="mx-imp-l">
                <span class="mx-imp-ico">${iconSvg('globe')}</span>
                <div>
                  <b>X / Social Profile</b>
                  <span>Public voice &amp; interests</span>
                </div>
              </div>
              <span class="mx-soon-tag">Soon</span>
            </div>
          </div>

          <div class="mx-imp-foot">
            <span>Read-only &middot; Never posts on your behalf</span>
            <a href="https://chat.loka.global/" target="_blank" rel="noopener">New to Loka Chat? &nearr;</a>
          </div>
        </div>
      </div>` : '';

    homeEl.innerHTML = `
      <div class="mx-entry-nav"><button type="button" class="mx-brand-btn" id="mx-exit-home">Loka World</button></div>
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
              <span class="mx-card-ico">${iconSvg(p.ico)}</span>
              <span class="mx-card-title">${esc(p.title)}</span>
            </button>`).join('')}
        </div>
        <button type="button" class="mx-replay" id="mx-replay">&#9654; Watch a live 100-agent replay</button>
      </div>
      ${authModal}`;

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
      if (!twinAuthorized) {
        twinAuthModal = true;
        renderEntry();
        return;
      }
      twinDrawerOpen = !twinDrawerOpen;
      renderEntry();
    });
    homeEl.querySelector('#mx-auth-cancel')?.addEventListener('click', () => {
      twinAuthModal = false;
      twinAuthorizing = false;
      renderEntry();
    });
    homeEl.querySelector('#mx-auth-scrim')?.addEventListener('click', (e) => {
      if (e.target.id === 'mx-auth-scrim') {
        twinAuthModal = false;
        twinAuthorizing = false;
        renderEntry();
      }
    });
    homeEl.querySelector('#mx-auth-confirm')?.addEventListener('click', () => {
      if (twinAuthorizing) return;
      twinAuthorizing = true;
      renderEntry();
      setTimeout(() => {
        twinAuthorizing = false;
        twinAuthModal = false;
        twinAuthorized = true;
        twinDrawerOpen = true;
        renderEntry();
      }, 550);
    });
    homeEl.querySelector('#mx-td-disc')?.addEventListener('click', () => {
      twinAuthorized = false;
      twinAttached = false;
      twinDrawerOpen = false;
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

    homeEl.querySelectorAll('[data-preset]').forEach((b) => b.addEventListener('click', () => loadScenario(b.dataset.preset, b.dataset.pmode)));
    homeEl.querySelector('#mx-replay').addEventListener('click', () => onWatchReplay && onWatchReplay());
    homeEl.querySelector('#mx-exit-home')?.addEventListener('click', () => onExitHome && onExitHome());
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
                  <b>${esc(twinProfile.name)}</b>
                  <span>${twinAttached ? `${twinProfile.similarity}% match · ${twinProfile.entries.toLocaleString()} entries` : 'Data Ready · chat.loka.global'}</span>
                </div>
                <button type="button" class="mx-toggle${twinAttached ? ' is-on' : ''}" id="mx-twin-toggle" aria-pressed="${twinAttached}"><i></i></button>
              </div>
              ${twinAttached ? `
                <div class="mx-twin-mini">
                  <span>Fit <b>${twinProfile.dataFit}%</b></span>
                  <span>Match <b>${twinProfile.similarity}%</b></span>
                </div>
                <a class="mx-twin-link" href="https://chat.loka.global/" target="_blank" rel="noopener">Update on chat.loka.global &nearr;</a>` : ''}
            </div>` : ''}
          </aside>

          <section class="mx-canvas" id="mx-dropzone">
            <div class="mx-canvas-hint">Click any actor to toggle &middot; Drag shock pills onto the canvas</div>

            <div class="mx-world">
              <svg class="mx-curves" viewBox="0 0 640 360" preserveAspectRatio="none" aria-hidden="true">
                <defs>
                  <linearGradient id="mxLineGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                    <stop offset="0%" stop-color="#141413" stop-opacity="0.28" />
                    <stop offset="100%" stop-color="#d97757" stop-opacity="0.42" />
                  </linearGradient>
                </defs>
                <path d="M 320 180 Q 220 110 135 82" class="mx-curve${activeActors.has(preset.actors[0].id) ? ' is-on' : ''}" />
                <path d="M 320 180 Q 420 110 505 82" class="mx-curve${activeActors.has(preset.actors[1].id) ? ' is-on' : ''}" />
                <path d="M 320 180 Q 220 250 135 278" class="mx-curve${activeActors.has(preset.actors[2].id) ? ' is-on' : ''}" />
                <path d="M 320 180 Q 420 250 505 278" class="mx-curve${activeActors.has(preset.actors[3].id) ? ' is-on' : ''}" />
              </svg>

              <div class="mx-hub${twinAttached ? ' is-twin' : ''}${runState === 'running' ? ' is-pulse' : ''}">
                <div class="mx-hub-ico${twinAttached ? ' is-cute' : ''}">${twinAttached ? CUTE_AGENT_AVATAR : iconSvg(preset.center.ico)}</div>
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
                    <span class="mx-node-ico">${iconSvg(a.ico)}</span>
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
                    return `<span class="mx-dock-pill">${iconSvg(sh.ico)} ${esc(sh.label)} <button type="button" data-rm-shock="${sid}" aria-label="Remove">&times;</button></span>`;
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
                  <span class="mx-shock-ico">${iconSvg(sh.ico)}</span>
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
      if (!twinAuthorized) {
        twinAuthorized = true;
        twinAttached = true;
      } else {
        twinAttached = !twinAttached;
      }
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
    if (shellEl) shellEl.classList.toggle('st-entry-clean', step === 'entry');
    if (step === 'entry') renderEntry();
    else renderSandbox();
  }

  render();
  return {
    destroy: () => {
      clearInterval(runTimer);
      if (shellEl) shellEl.classList.remove('st-entry-clean');
    },
  };
}

export const SANDBOX_CSS = `
  .st-home{
    background:#f7f7f5 !important;
    padding:22px 2.5vw 32px !important;
    align-items:stretch !important;
    font-family:'Inter',system-ui,-apple-system,sans-serif !important;
  }

  .st-shell.st-entry-clean .st-nav,
  .st-shell.st-entry-clean .st-navexpand { display: none !important; }
  .mx-entry-nav{position:absolute; top:20px; left:28px; z-index:10;}
  .mx-brand-btn{border:0; background:transparent; padding:4px 0; font-family:'Inter',sans-serif; font-size:1.05rem; font-weight:700; letter-spacing:-.02em; color:#141413; cursor:pointer;}
  .mx-brand-btn:hover{opacity:.7;}

  /* STEP 1: ENTRY */
  .mx-entry{max-width:760px; width:100%; margin:clamp(40px,10vh,108px) auto 0; display:flex; flex-direction:column; align-items:center; text-align:center;}
  .mx-title{font-family:'Familjen Grotesk','Inter Tight',sans-serif; font-weight:700; font-size:clamp(3.6rem,6.6vw,5.2rem); line-height:1; letter-spacing:-.045em; color:#141413; margin:0;}
  .mx-q{display:inline-block; color:#d97757; transform:rotate(-2deg); margin-left:2px;}

  .mx-mode-pills{display:inline-flex; gap:3px; padding:3px; border-radius:999px; background:rgba(20,20,19,.055); margin-top:22px;}
  .mx-mode-pill{border:0; background:transparent; padding:7px 17px; border-radius:999px; font:inherit; font-size:.82rem; font-weight:500; color:#6b6a66; cursor:pointer; transition:.15s;}
  .mx-mode-pill:hover{color:#141413;}
  .mx-mode-pill.is-on{background:#fff; color:#141413; font-weight:600; box-shadow:0 1px 4px rgba(20,20,19,.08);}

  .mx-composer{width:100%; max-width:680px; margin-top:18px; background:#fff; border:1px solid rgba(20,20,19,.10); border-radius:20px; padding:18px 20px 14px; box-shadow:0 8px 30px rgba(20,20,19,.04); transition:border-color .18s, box-shadow .18s;}
  .mx-composer:focus-within{border-color:rgba(20,20,19,.28); box-shadow:0 12px 36px rgba(20,20,19,.07);}
  .mx-composer textarea{width:100%; border:0; outline:none; resize:none; background:transparent; font:inherit; font-size:.98rem; line-height:1.55; color:#141413;}
  .mx-composer textarea::placeholder{color:#9b9992;}
  .mx-comp-bar{display:flex; justify-content:space-between; align-items:center; gap:12px; margin-top:10px;}
  .mx-comp-left{display:flex; align-items:center; gap:8px;}
  .mx-hint{font-size:.76rem; color:#8d8b84;}
  .mx-twin-chip{border:1px solid rgba(20,20,19,.10); background:#f7f7f5; color:#52514d; font:inherit; font-size:.76rem; font-weight:500; padding:6px 12px; border-radius:999px; cursor:pointer; transition:.15s;}
  .mx-twin-chip:hover{color:#141413; border-color:rgba(20,20,19,.28); background:#fff;}
  .mx-twin-chip.is-on{background:rgba(217,119,87,.12); border-color:rgba(217,119,87,.4); color:#b85636; font-weight:600;}

  .mx-twin-drawer{width:100%; max-width:680px; margin-top:12px; padding:18px 20px; border-radius:22px; background:#fff; border:1px solid rgba(20,20,19,.09); box-shadow:0 16px 40px rgba(20,20,19,.07); text-align:left;}
  .mx-tc-head{display:flex; justify-content:space-between; align-items:flex-start; gap:12px;}
  .mx-tc-who{display:flex; align-items:center; gap:12px;}
  .mx-tc-ava{width:46px; height:46px; border-radius:50%; overflow:hidden; border:1px solid rgba(20,20,19,.08); box-shadow:0 4px 12px rgba(217,119,87,.16); flex:none;}
  .mx-tc-ava svg{width:100%; height:100%; display:block;}
  .mx-hub-ico.is-cute{width:38px; height:38px; border-radius:50%; overflow:hidden; background:transparent !important;}
  .mx-hub-ico.is-cute svg{width:100%; height:100%; display:block;}
  .mx-tc-name-row{display:flex; align-items:center; gap:8px; flex-wrap:wrap;}
  .mx-tc-name-row b{font-size:.94rem; font-weight:600; color:#141413;}
  .mx-tc-status{display:inline-flex; align-items:center; gap:5px; font-size:.68rem; font-weight:600; padding:3px 9px; border-radius:999px; background:#f3f2ee; color:#74726c;}
  .mx-tc-status.is-ready{background:#ecfdf5; color:#047857;}
  .mx-tc-status i{width:6px; height:6px; border-radius:50%; background:currentColor; display:inline-block;}
  .mx-tc-sub{display:block; font-size:.76rem; color:#74726c; margin-top:3px;}
  .mx-td-x{border:0; background:#f7f7f5; color:#74726c; width:28px; height:28px; border-radius:50%; font-size:1rem; cursor:pointer; display:flex; align-items:center; justify-content:center;}
  .mx-td-x:hover{background:#ecebe7; color:#141413;}

  .mx-tc-stats{display:grid; grid-template-columns:repeat(3,1fr); gap:10px; margin-top:16px;}
  .mx-tc-stat{padding:12px 14px; border-radius:14px; background:#f7f7f5;}
  .mx-tc-lbl{display:block; font-size:.7rem; font-weight:500; color:#74726c;}
  .mx-tc-stat b{display:block; font-family:'Familjen Grotesk','Inter',sans-serif; font-size:1.45rem; font-weight:700; color:#141413; line-height:1.15; margin-top:4px; letter-spacing:-.02em;}
  .mx-tc-bar{height:5px; border-radius:999px; background:#e5e3dd; overflow:hidden; margin-top:8px;}
  .mx-tc-bar i{display:block; height:100%; border-radius:999px; background:#d97757;}
  .mx-tc-note{display:block; font-size:.68rem; color:#8d8b84; margin-top:6px;}

  .mx-tc-skills{margin-top:14px; display:flex; align-items:center; gap:10px; flex-wrap:wrap;}
  .mx-tc-tags{display:flex; gap:6px; flex-wrap:wrap;}
  .mx-tc-tag{font-size:.73rem; font-weight:500; color:#2b2a27; background:#f7f7f5; border:1px solid rgba(20,20,19,.07); padding:4px 11px; border-radius:999px;}

  .mx-tc-foot{display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; margin-top:16px; padding-top:14px; border-top:1px solid rgba(20,20,19,.07);}
  .mx-tc-link{font-size:.74rem; color:#74726c; text-decoration:none; font-weight:500;}
  .mx-tc-link:hover{color:#141413; text-decoration:underline;}
  .mx-tc-cta{border:0; background:#141413; color:#fff; font:inherit; font-size:.78rem; font-weight:600; padding:8px 16px; border-radius:999px; cursor:pointer; transition:.15s;}
  .mx-tc-cta:hover{background:#2b2a27;}
  .mx-tc-cta.is-on{background:#d97757;}
  .mx-twin-mini{display:flex; gap:12px; margin-top:8px; font-size:.7rem; color:#74726c;}
  .mx-twin-mini b{color:#141413;}

  .mx-cta{border:0; background:#141413; color:#fff; font:inherit; font-size:.82rem; font-weight:500; padding:9px 17px; border-radius:999px; cursor:pointer; transition:background .15s, transform .15s;}
  .mx-cta:hover{background:#2a2927; transform:translateY(-1px);}
  .mx-cta:disabled{opacity:.55; cursor:wait; transform:none;}

  .mx-cards{width:100%; max-width:740px; display:grid; grid-template-columns:repeat(3,1fr); gap:12px; margin-top:22px;}
  .mx-card{display:flex; flex-direction:column; align-items:flex-start; justify-content:space-between; gap:16px; min-height:124px; padding:16px 18px 18px; border-radius:16px; border:1px solid rgba(20,20,19,.08); background:#fff; text-align:left; cursor:pointer; transition:transform .18s cubic-bezier(.16,1,.3,1), border-color .18s, box-shadow .18s;}
  .mx-card:hover{transform:translateY(-2px); border-color:rgba(20,20,19,.22); box-shadow:0 12px 26px rgba(20,20,19,.05);}
  .mx-card-ico{width:32px; height:32px; border-radius:9px; background:#f7f7f5; color:#141413; display:flex; align-items:center; justify-content:center; border:1px solid rgba(20,20,19,.06);}
  .mx-card-ico svg{width:16px; height:16px;}
  .mx-card:hover .mx-card-ico{background:#141413; color:#fff; border-color:#141413;}
  .mx-card-title{font-family:'Familjen Grotesk','Inter',sans-serif; font-size:1.02rem; font-weight:600; line-height:1.28; color:#141413; letter-spacing:-.015em;}
  .mx-replay{margin-top:22px; border:0; background:transparent; color:#74726c; font:inherit; font-size:.8rem; font-weight:500; cursor:pointer; padding:6px 12px; border-radius:999px; transition:.15s;}
  .mx-replay:hover{color:#141413; background:rgba(20,20,19,.05);}

  /* STEP 2: REFINED SILICON VALLEY SANDBOX */
  .mx-canvas-shell{width:100%; max-width:1280px; margin:0 auto; display:flex; flex-direction:column; gap:14px;}
  .mx-top{display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap;}
  .mx-back{border:1px solid rgba(20,20,19,.10); background:#fff; color:#141413; font:inherit; font-size:.78rem; font-weight:500; padding:7px 14px; border-radius:999px; cursor:pointer; transition:.15s;}
  .mx-back:hover{border-color:#141413;}
  .mx-scn-pill{flex:1; min-width:200px; max-width:620px; padding:7px 16px; border-radius:999px; background:#fff; border:1px solid rgba(20,20,19,.08); font-size:.82rem; font-weight:500; color:#2b2a27; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; text-align:center;}
  .mx-pills-right{display:flex; gap:8px; align-items:center;}
  .mx-stat-pill{display:inline-flex; align-items:center; gap:7px; padding:6px 12px; border-radius:999px; background:#fff; border:1px solid rgba(20,20,19,.08); font-size:.75rem; font-weight:500; color:#3f3e3b;}
  .mx-stat-pill.is-shock{background:rgba(217,119,87,.12); color:#b85636; border-color:rgba(217,119,87,.3);}
  .mx-live-dot{width:6px; height:6px; border-radius:50%; background:#16a34a;}
  .mx-live-dot.is-run{background:#d97757; box-shadow:0 0 0 4px rgba(217,119,87,.22);}

  .mx-stage-grid{display:grid; grid-template-columns:236px 1fr 244px; gap:14px; align-items:start;}
  .mx-island{background:#fff; border:1px solid rgba(20,20,19,.08); border-radius:18px; padding:16px; box-shadow:0 4px 18px rgba(20,20,19,.03); display:flex; flex-direction:column;}
  .mx-island-title{display:flex; justify-content:space-between; align-items:center; font-size:.76rem; font-weight:600; color:#141413; margin-bottom:14px; letter-spacing:-.01em;}
  .mx-island-title em{font-style:normal; font-size:.66rem; font-weight:500; color:#74726c; background:#f3f2ee; padding:2px 8px; border-radius:999px;}

  .mx-sliders{display:flex; flex-direction:column; gap:14px;}
  .mx-slider-meta{display:flex; justify-content:space-between; align-items:center; font-size:.75rem; color:#6b6a66; margin-bottom:7px;}
  .mx-slider-meta b{color:#141413; font-weight:600; font-variant-numeric:tabular-nums;}
  .mx-pill-track{position:relative; height:8px; border-radius:999px; background:#ecebe7; overflow:hidden;}
  .mx-pill-fill{position:absolute; left:0; top:0; bottom:0; border-radius:999px; background:#141413; pointer-events:none; transition:width .06s linear;}
  .mx-pill-track input[type="range"]{position:absolute; inset:0; width:100%; height:100%; opacity:0; cursor:ew-resize; margin:0;}

  .mx-twin-card{margin-top:18px; padding:12px 13px; border-radius:14px; background:#f7f7f5; border:1px solid rgba(20,20,19,.07); transition:.18s;}
  .mx-twin-card.is-on{background:rgba(217,119,87,.08); border-color:rgba(217,119,87,.32);}
  .mx-twin-row{display:flex; justify-content:space-between; align-items:center; gap:10px;}
  .mx-twin-row b{display:block; font-size:.78rem; color:#141413;}
  .mx-twin-row span{display:block; font-size:.68rem; color:#74726c; margin-top:2px; line-height:1.3;}
  .mx-toggle{width:38px; height:22px; border-radius:999px; border:0; background:#d6d4ce; padding:2px; cursor:pointer; display:flex; align-items:center; transition:.18s; flex:none;}
  .mx-toggle i{width:18px; height:18px; border-radius:50%; background:#fff; box-shadow:0 1px 4px rgba(20,20,19,.18); transition:transform .18s cubic-bezier(.16,1,.3,1);}
  .mx-toggle.is-on{background:#d97757;}
  .mx-toggle.is-on i{transform:translateX(16px);}
  .mx-twin-link{display:inline-block; margin-top:8px; font-size:.7rem; font-weight:500; color:#b85636; text-decoration:none;}

  .mx-canvas{background:#fff; border:1px solid rgba(20,20,19,.08); border-radius:20px; padding:14px; box-shadow:0 6px 24px rgba(20,20,19,.03); display:flex; flex-direction:column; gap:12px; transition:border-color .18s, box-shadow .18s;}
  .mx-canvas.is-over{border-color:#d97757; box-shadow:0 0 0 3px rgba(217,119,87,.16);}
  .mx-canvas-hint{font-size:.73rem; color:#8d8b84; text-align:center;}

  .mx-world{position:relative; height:352px; border-radius:14px; background-color:#faf9f7; background-image:radial-gradient(rgba(20,20,19,.08) 1px, transparent 1px); background-size:20px 20px; overflow:hidden; border:1px solid rgba(20,20,19,.05);}
  .mx-curves{position:absolute; inset:0; width:100%; height:100%; pointer-events:none;}
  .mx-curve{fill:none; stroke:rgba(20,20,19,.12); stroke-width:1.5; stroke-dasharray:4 4; transition:.2s;}
  .mx-curve.is-on{stroke:url(#mxLineGrad); stroke-dasharray:none; stroke-width:1.8;}

  .mx-hub{position:absolute; left:50%; top:50%; transform:translate(-50%,-50%); width:178px; padding:14px 16px; border-radius:16px; background:#141413; color:#fff; text-align:center; box-shadow:0 16px 36px rgba(20,20,19,.18); z-index:2; transition:.22s;}
  .mx-hub.is-twin{background:#141413; box-shadow:0 0 0 2px #d97757, 0 16px 36px rgba(217,119,87,.22);}
  .mx-hub.is-pulse{animation:mx-pulse .9s infinite alternate;}
  @keyframes mx-pulse{from{transform:translate(-50%,-50%) scale(1);}to{transform:translate(-50%,-50%) scale(1.035);}}
  .mx-hub-ico{width:28px; height:28px; margin:0 auto 6px; border-radius:8px; background:rgba(255,255,255,.1); display:flex; align-items:center; justify-content:center; color:#fff;}
  .mx-hub.is-twin .mx-hub-ico{background:#d97757;}
  .mx-hub-ico svg{width:15px; height:15px;}
  .mx-hub-tag{font-size:.62rem; font-weight:600; text-transform:uppercase; letter-spacing:.08em; opacity:.62;}
  .mx-hub b{display:block; font-family:'Familjen Grotesk','Inter',sans-serif; font-size:1rem; margin:2px 0;}
  .mx-hub span{display:block; font-size:.68rem; opacity:.72; line-height:1.3;}

  .mx-node{position:absolute; width:min(176px, 41%); padding:11px 13px; border-radius:14px; background:#fff; border:1px solid rgba(20,20,19,.09); text-align:left; cursor:pointer; box-shadow:0 4px 14px rgba(20,20,19,.04); transition:transform .18s ease, border-color .18s, opacity .18s; z-index:2;}
  .mx-node:hover{transform:translateY(-2px); border-color:rgba(20,20,19,.28);}
  .mx-node.is-off{opacity:.38; box-shadow:none; background:#f4f3ef; border-style:dashed;}
  .mx-node.is-lit{border-color:#d97757; box-shadow:0 0 0 3px rgba(217,119,87,.18);}
  .mx-node.pos-0{left:14px; top:14px;}
  .mx-node.pos-1{right:14px; top:14px;}
  .mx-node.pos-2{left:14px; bottom:14px;}
  .mx-node.pos-3{right:14px; bottom:14px;}
  .mx-node-top{display:flex; justify-content:space-between; align-items:center; margin-bottom:5px;}
  .mx-node-ico{width:24px; height:24px; border-radius:7px; background:#f7f7f5; color:#141413; display:flex; align-items:center; justify-content:center;}
  .mx-node-ico svg{width:13px; height:13px;}
  .mx-node-cnt{font-size:.68rem; font-weight:600; color:#52514d; background:#f3f2ee; padding:2px 7px; border-radius:999px; font-variant-numeric:tabular-nums;}
  .mx-node.is-off .mx-node-cnt{color:#9b9992;}
  .mx-node b{display:block; font-size:.8rem; font-weight:600; color:#141413;}
  .mx-node p{margin:2px 0 0; font-size:.69rem; color:#74726c; line-height:1.35;}

  .mx-shock-dock{display:flex; align-items:center; justify-content:center; gap:8px; flex-wrap:wrap; padding:9px 14px; border-radius:12px; background:#f7f7f5; min-height:40px; border:1px dashed rgba(20,20,19,.12);}
  .mx-dock-empty{font-size:.74rem; color:#8d8b84;}
  .mx-dock-pill{display:inline-flex; align-items:center; gap:6px; padding:4px 10px; border-radius:999px; background:#141413; color:#fff; font-size:.73rem; font-weight:500;}
  .mx-dock-pill svg{width:13px; height:13px; color:#d97757;}
  .mx-dock-pill button{border:0; background:transparent; color:#d97757; cursor:pointer; font-size:.95rem; padding:0; line-height:1;}

  .mx-beat{display:flex; align-items:center; gap:10px; padding:11px 14px; border-radius:12px; background:#141413; color:#f7f7f5;}
  .mx-beat-pill{flex:none; font-size:.68rem; font-weight:600; padding:3px 9px; border-radius:999px; background:#d97757; color:#fff;}
  .mx-beat p{margin:0; font-size:.8rem; line-height:1.45;}

  .mx-result{padding:14px 16px; border-radius:14px; background:#faf9f7; border:1px solid rgba(20,20,19,.08);}
  .mx-res-top{display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:12px;}
  .mx-res-top b{font-size:.84rem; color:#141413;}
  .mx-res-btns{display:flex; gap:8px;}
  .mx-ghost-btn{border:1px solid rgba(20,20,19,.14); background:#fff; color:#141413; font:inherit; font-size:.73rem; font-weight:500; padding:5px 11px; border-radius:999px; cursor:pointer;}
  .mx-solid-btn{border:0; background:#141413; color:#fff; font:inherit; font-size:.73rem; font-weight:500; padding:5px 12px; border-radius:999px; cursor:pointer;}
  .mx-res-list{display:flex; flex-direction:column; gap:9px;}
  .mx-res-row{display:grid; grid-template-columns:180px 1fr 48px; gap:10px; align-items:center; font-size:.76rem;}
  .mx-res-row span{color:#3f3e3b; font-weight:500; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
  .mx-res-track{height:8px; border-radius:999px; background:#e8e6e1; overflow:hidden;}
  .mx-res-bar{height:100%; border-radius:999px; background:#b5b3ac;}
  .mx-res-bar.is-win{background:#d97757;}
  .mx-res-row b{text-align:right; color:#141413; font-variant-numeric:tabular-nums;}

  .mx-paths{display:flex; flex-direction:column; gap:7px;}
  .mx-path{display:flex; align-items:center; gap:9px; padding:8px 10px; border-radius:11px; border:1px solid transparent; background:#f7f7f5; text-align:left; font-size:.75rem; font-weight:500; color:#74726c; cursor:pointer; transition:.15s;}
  .mx-path.is-on{background:#fff; border-color:rgba(20,20,19,.14); color:#141413; font-weight:600;}
  .mx-check{width:17px; height:17px; border-radius:5px; display:flex; align-items:center; justify-content:center; font-size:.66rem; background:#dfddd7; color:#fff; flex:none;}
  .mx-path.is-on .mx-check{background:#141413;}

  .mx-shocks{display:flex; flex-direction:column; gap:7px;}
  .mx-shock{display:flex; align-items:center; gap:10px; padding:9px 11px; border-radius:12px; background:#f7f7f5; border:1px solid rgba(20,20,19,.06); cursor:grab; transition:transform .15s, border-color .15s, background .15s;}
  .mx-shock:hover{background:#fff; border-color:rgba(20,20,19,.2); transform:translateY(-1px);}
  .mx-shock.is-used{opacity:.42;}
  .mx-shock-ico{width:30px; height:30px; border-radius:8px; background:#fff; color:#141413; border:1px solid rgba(20,20,19,.07); display:flex; align-items:center; justify-content:center; flex:none;}
  .mx-shock-ico svg{width:14px; height:14px;}
  .mx-shock b{display:block; font-size:.75rem; color:#141413;}
  .mx-shock span{display:block; font-size:.67rem; color:#74726c;}

  .mx-run-btn{width:100%; margin-top:18px; padding:11px 16px; font-size:.82rem;}

  @media (max-width: 1020px) {
    .mx-stage-grid{grid-template-columns:1fr;}
    .mx-cards, .mx-tc-stats{grid-template-columns:1fr;}
    .mx-world{height:auto; padding:14px; display:flex; flex-direction:column; gap:10px;}
    .mx-curves{display:none;}
    .mx-hub, .mx-node{position:static; transform:none; width:100%;}
  }

  .mx-tc-foot-l{display:flex; align-items:center; gap:12px; flex-wrap:wrap;}
  .mx-tc-disc{border:0; background:transparent; padding:0; font:inherit; font-size:.72rem; color:#9b9992; cursor:pointer;}
  .mx-tc-disc:hover{color:#b85636; text-decoration:underline;}

  .mx-modal-scrim{position:fixed; inset:0; background:rgba(20,20,19,.38); backdrop-filter:blur(6px); display:flex; align-items:center; justify-content:center; padding:20px; z-index:999; animation:mx-fade .16s ease;}
  @keyframes mx-fade{from{opacity:0;}to{opacity:1;}}
  .mx-modal{width:100%; max-width:410px; background:#fff; border:1px solid rgba(20,20,19,.08); border-radius:20px; padding:20px 22px 18px; box-shadow:0 24px 64px rgba(20,20,19,.18); text-align:left;}
  .mx-imp-head{display:flex; justify-content:space-between; align-items:flex-start; gap:12px; margin-bottom:16px;}
  .mx-imp-head h3{margin:0; font-family:'Familjen Grotesk','Inter',sans-serif; font-size:1.25rem; font-weight:700; color:#141413; letter-spacing:-.02em;}
  .mx-imp-head p{margin:3px 0 0; font-size:.78rem; color:#74726c;}
  .mx-imp-list{display:flex; flex-direction:column; gap:8px;}
  .mx-imp-row{display:flex; justify-content:space-between; align-items:center; gap:12px; padding:11px 13px; border-radius:14px; background:#f7f7f5; border:1px solid rgba(20,20,19,.06);}
  .mx-imp-row.is-primary{background:#fff; border-color:rgba(20,20,19,.14); box-shadow:0 4px 14px rgba(20,20,19,.04);}
  .mx-imp-row.is-soon{opacity:.62;}
  .mx-imp-l{display:flex; align-items:center; gap:11px;}
  .mx-imp-ico{width:34px; height:34px; border-radius:10px; background:#fff; border:1px solid rgba(20,20,19,.08); color:#141413; display:flex; align-items:center; justify-content:center; flex:none;}
  .mx-imp-ico.is-loka{background:#141413; color:#fff; border-color:#141413;}
  .mx-imp-ico svg{width:16px; height:16px;}
  .mx-imp-l b{display:block; font-size:.84rem; font-weight:600; color:#141413;}
  .mx-imp-l > div > span{display:block; font-size:.72rem; color:#74726c; margin-top:1px;}
  .mx-imp-btn{padding:7px 14px !important; font-size:.76rem !important;}
  .mx-soon-tag{font-size:.68rem; font-weight:600; color:#8d8b84; background:#ecebe7; padding:3px 9px; border-radius:999px;}
  .mx-imp-foot{display:flex; justify-content:space-between; align-items:center; gap:10px; margin-top:16px; padding-top:12px; border-top:1px solid rgba(20,20,19,.07); font-size:.71rem; color:#8d8b84;}
  .mx-imp-foot a{color:#52514d; text-decoration:none; font-weight:500;}
  .mx-imp-foot a:hover{color:#141413; text-decoration:underline;}
`;
