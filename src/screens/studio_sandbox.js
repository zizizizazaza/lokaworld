/**
 * studio_sandbox.js — Schema-Aligned Loka World Workbench
 *
 * Step 1: Minimal "What if...?" entry (left sidebar collapsed by default),
 *         My Life / The World switcher, platform-import Loka Twin auth modal,
 *         To C Twin summary card with cute Agent avatar.
 * Step 2: 100% aligned with real backend contracts:
 *   - Personal mode (`POST /api/workflow/analyze-personal`):
 *       router_meta (personal | sandbox | survey | experiment),
 *       options[], inputs[], horizon_years, currency,
 *       dimensions[] (weight 1-5, better higher/lower),
 *       variants[] (real input-override what-ifs),
 *       sim { agents: 5-500, rounds: 3-8, storylines: 1-4, models: 1-10 }
 *   - World / Economic mode (`POST /api/workflow/analyze-topic`):
 *       angle, summary, countries[], time_horizon,
 *       structure[] (core institutions & units),
 *       axes[] + axis_owners[] (stakeholder expansion axes),
 *       config { mode: dual|triple, models: io|cge|mc, agents, rounds }
 *
 * Calls live backend endpoints first; if running locally without the Flask
 * backend or auth session, falls back transparently to schema-identical data
 * and labels the top badge "SCHEMA PREVIEW" instead of faking a live run.
 */

import { analyzePersonal, analyzeTopic } from '../lib/workflow_client.js';

const ICONS = {
  rocket: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 2.18 0 0 0-2.91-.09z"/><path d="M12 15l-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 7.5-6 11a22.35 22.35 0 0 1-4 2z"/><path d="M9 12H4s.55-3.03 2-4c1.62-1.08 5 0 5 0"/><path d="M12 15v5s3.03-.55 4-2c1.08-1.62 0-5 0-5"/></svg>',
  zap: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>',
  cpu: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 14h3M1 9h3M1 14h3"/></svg>',
  car: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M14 16H9m10 0h3v-3.15a1 1 0 0 0-.84-.99L16 11l-2.7-3.6a1 1 0 0 0-.8-.4H5.24a2 2 0 0 0-1.8 1.1l-.8 1.63A6 6 0 0 0 2 12.42V16h2"/><circle cx="6.5" cy="16.5" r="2.5"/><circle cx="16.5" cy="16.5" r="2.5"/></svg>',
  power: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M18.36 6.64a9 9 0 1 1-12.73 0"/><line x1="12" y1="2" x2="12" y2="12"/></svg>',
  trend: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><polyline points="23 18 13.5 8.5 8.5 13.5 1 6"/><polyline points="17 18 23 18 23 12"/></svg>',
  globe: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>',
  twin: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><circle cx="9" cy="7" r="3.5"/><path d="M3 20v-1a5 5 0 0 1 5-5h2a5 5 0 0 1 5 5v1"/><path d="M16 4.5a3.2 3.2 0 0 1 0 6.2"/><path d="M18.5 14.5A4.5 4.5 0 0 1 21 18.5V20"/></svg>',
  building: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="2" width="16" height="20" rx="2"/><path d="M9 22v-4h6v4M8 6h.01M16 6h.01M12 6h.01M12 10h.01M12 14h.01M16 10h.01M16 14h.01M8 10h.01M8 14h.01"/></svg>',
  users: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>',
};
const iconSvg = (k) => ICONS[k] || ICONS.globe;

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

const ENTRY_CARDS = {
  personal: [
    {
      ico: 'rocket',
      title: 'You start a one-person business with $5,000',
      prompt: 'Starting with $5,000 capital, 0 followers, and 15 spare hours/week alongside an $80,000 day job, compare building a Micro-SaaS, selling digital templates, or offering custom SMB automation services over 12 months.',
    },
    {
      ico: 'zap',
      title: 'AI makes your tool skills outdated every 6 months',
      prompt: 'As a 30-year-old earning $90,000/year while AI absorbs prompt and workflow tricks every 6 months, compare chasing AI tool mastery, deepening client trust, or pivoting to physical-world hybrid roles over 24 months.',
    },
    {
      ico: 'cpu',
      title: 'You put $10,000 into a weekend AI trading bot',
      prompt: 'A non-quant office worker vibe-codes an RSI and news-sentiment Nasdaq trading bot over a weekend and puts $10,000 live for 6 months vs. passively holding an S&P 500 ETF (VOO).',
    },
  ],
  economic: [
    {
      ico: 'car',
      title: 'Every taxi turns into a robotaxi overnight',
      prompt: 'If a 5-million-person US city replaces all 60,000 ride-hailing and taxi drivers overnight with 24/7 autonomous robotaxis at 50% lower fares, what happens over 12 months?',
    },
    {
      ico: 'power',
      title: 'Every cloud AI service goes offline for 30 days',
      prompt: 'If every major cloud AI service — medical triage, bank fraud APIs, and security models — went offline globally for 30 days, what breaks first?',
    },
    {
      ico: 'trend',
      title: 'Open-source AI cuts API prices another 50%',
      prompt: 'If open-source AI labs cut frontier API prices by another 50% overnight while 70% of enterprises run multi-model routers, who breaks first over 12 months?',
    },
  ],
};

// Exact backend SIM_BOUNDS from studio_personal.js
const PERSONAL_SIM_BOUNDS = {
  agents: { min: 5, max: 500, step: 5, label: 'Agents (protagonist + ecosystem)' },
  rounds: { min: 3, max: 8, step: 1, label: 'Rounds per storyline' },
  storylines: { min: 1, max: 4, step: 1, label: 'Storylines (parallel lives)' },
  models: { min: 1, max: 10, step: 1, label: 'Decision models' },
};

const ENGINE_MODES = [
  { id: 'personal', label: 'Personal', hint: 'Single-actor multi-option decision' },
  { id: 'sandbox', label: 'Sandbox', hint: 'Multi-round game / market / network' },
  { id: 'survey', label: 'Survey / WTP', hint: 'Synthetic audience sampling' },
  { id: 'experiment', label: 'Experiment', hint: 'Controlled factorial audit' },
];

const ECON_MODELS = [
  { id: 'io', label: 'Input-Output (IO)' },
  { id: 'cge', label: 'General Equilibrium (CGE)' },
  { id: 'mc', label: 'Monte Carlo (MC)' },
];

// Schema-exact offline fallback builders (mirroring real analyze-personal / analyze-topic JSON responses)
function fallbackPersonalCard(question) {
  const q = (question || '').toLowerCase();
  if (q.includes('bot') || q.includes('trading') || q.includes('voo') || q.includes('炒股')) {
    return {
      kind: 'decision', template: 'generic', lang: 'en', currency: 'USD',
      comparison_months: 6, horizon_years: null,
      summary: question,
      router_meta: { mode: 'personal', reason: 'Single-actor capital allocation comparing two strategies' },
      options: [
        { id: 'o1', label: 'Weekend vibe-coded AI Nasdaq trading bot' },
        { id: 'o2', label: 'Passive S&P 500 ETF (VOO) hold' },
      ],
      inputs: [
        { id: 'capital', label: 'Live capital', value: 10000, unit: 'money', stated: true, required: true },
        { id: 'horizon_months', label: 'Test duration', value: 6, unit: 'months', stated: true },
        { id: 'max_drawdown_stop', label: 'Panic stop-loss threshold', value: 20, unit: 'percent', stated: false },
      ],
      dimensions: [
        { id: 'ending_balance', label: 'Ending portfolio balance', kind: 'money', weight: 5, better: 'higher' },
        { id: 'downside_tail', label: 'Worst 10% drawdown risk', kind: 'score', weight: 4, better: 'lower' },
        { id: 'stress', label: 'Daily stress & monitoring load', kind: 'score', weight: 3, better: 'lower' },
      ],
      variants: [
        { key: 'double_capital', label: 'Capital doubled ($20K)', change: { capital: 20000 } },
        { key: 'tight_stop', label: 'Stricter 10% stop-loss', change: { max_drawdown_stop: 10 } },
      ],
      sim: { agents: 200, rounds: 6, storylines: 3, models: 3 },
    };
  }
  if (q.includes('skill') || q.includes('6 months') || q.includes('career') || q.includes('护城河')) {
    return {
      kind: 'decision', template: 'generic', lang: 'en', currency: 'USD',
      comparison_months: 24, horizon_years: 2,
      summary: question,
      router_meta: { mode: 'personal', reason: 'Single-actor 24-month career path comparison' },
      options: [
        { id: 'o1', label: 'Path A · Chase AI tool & prompt mastery' },
        { id: 'o2', label: 'Path B · Deepen domain judgment & client trust' },
        { id: 'o3', label: 'Path C · Pivot to physical-world high-touch role' },
      ],
      inputs: [
        { id: 'age', label: 'Age', value: 30, unit: 'years', stated: true },
        { id: 'salary', label: 'Current annual salary', value: 90000, unit: 'money_per_year', stated: true, required: true },
        { id: 'weekly_hours', label: 'Weekly upskilling hours', value: 10, unit: 'hours', stated: true },
        { id: 'retrain_cost', label: 'Annual learning / retraining budget', value: 3000, unit: 'money', stated: false },
      ],
      dimensions: [
        { id: 'net_worth', label: '24-month ending net worth', kind: 'money', weight: 5, better: 'higher' },
        { id: 'layoff_risk', label: '24-month layoff probability', kind: 'score', weight: 4, better: 'lower' },
        { id: 'resilience', label: 'Career moat durability', kind: 'score', weight: 4, better: 'higher' },
      ],
      variants: [
        { key: 'higher_salary', label: 'Starting salary $130K', change: { salary: 130000 } },
        { key: 'slower_study', label: 'Only 5 hrs/wk available', change: { weekly_hours: 5 } },
      ],
      sim: { agents: 200, rounds: 6, storylines: 3, models: 3 },
    };
  }
  return {
    kind: 'decision', template: 'generic', lang: 'en', currency: 'USD',
    comparison_months: 12, horizon_years: 1,
    summary: question,
    router_meta: { mode: 'personal', reason: 'Single-actor multi-option solo business decision' },
    options: [
      { id: 'o1', label: 'Standalone Micro-SaaS subscription' },
      { id: 'o2', label: 'Content + paid digital templates' },
      { id: 'o3', label: 'Custom SMB automation → productize' },
    ],
    inputs: [
      { id: 'capital', label: 'Starting capital', value: 5000, unit: 'money', stated: true, required: true },
      { id: 'salary', label: 'Current day-job salary', value: 80000, unit: 'money_per_year', stated: true },
      { id: 'spare_hours', label: 'Spare hours per week', value: 15, unit: 'hours', stated: true },
      { id: 'followers', label: 'Starting social followers', value: 0, unit: 'count', stated: true },
    ],
    dimensions: [
      { id: 'net_worth', label: '12-month ending net worth', kind: 'money', weight: 5, better: 'higher' },
      { id: 'salary_replace', label: 'Full salary replacement odds', kind: 'score', weight: 4, better: 'higher' },
      { id: 'burnout', label: 'Burnout & execution strain', kind: 'score', weight: 3, better: 'lower' },
    ],
    variants: [
      { key: 'more_capital', label: 'Starting capital $20,000', change: { capital: 20000 } },
      { key: 'warm_audience', label: 'Start with 5,000 followers', change: { followers: 5000 } },
    ],
    sim: { agents: 200, rounds: 6, storylines: 3, models: 3 },
  };
}

function fallbackTopicAnalysis(question) {
  const q = (question || '').toLowerCase();
  if (q.includes('offline') || q.includes('outage') || q.includes('30 days') || q.includes('宕机')) {
    return {
      angle: 'institutional',
      summary: question,
      countries: ['US', 'Global'],
      time_horizon: '30d',
      structure: [
        { name: 'Hospital Clinical Systems', role: 'Emergency triage & radiology prioritization', units: ['ER Triage Ops', 'Radiology IT'] },
        { name: 'Commercial Bank Risk Desks', role: 'Real-time payment fraud detection', units: ['Fraud Ops', 'Compliance Review'] },
        { name: 'Enterprise Security (SOC)', role: 'Threat detection & incident response', units: ['SOC Analysts', 'CISO Office'] },
      ],
      axes: [
        'Acute-care ER clinicians & radiology nurses',
        'Commercial bank manual fraud reviewers',
        'Cybersecurity attackers & enterprise defenders',
        'Biomedical research labs & daily AI companion users',
      ],
      axis_owners: ['Hospital Clinical Systems', 'Commercial Bank Risk Desks', 'Enterprise Security (SOC)', ''],
      config: { agents: 200, rounds: 11, mode: 'triple', models: ['io', 'cge', 'mc'], time_horizon: '30d' },
    };
  }
  if (q.includes('api') || q.includes('open-source') || q.includes('gpu') || q.includes('data center') || q.includes('大模型')) {
    return {
      angle: 'market',
      summary: question,
      countries: ['US', 'Global'],
      time_horizon: '12m',
      structure: [
        { name: 'Closed Frontier AI Labs', role: 'API pricing & variable inference margins', units: ['API Pricing', 'Compute Allocation'] },
        { name: 'Hyperscale GPU Data Centers', role: 'Fixed multi-year compute capex & rentals', units: ['Capex Planning', 'Cloud Leasing'] },
        { name: 'AI Venture Capital Funds', role: 'Quarterly mark-to-market & funding deployment', units: ['Investment Committee'] },
      ],
      axes: [
        'Enterprise CIOs running multi-model routers (70%)',
        'Open-weight & budget inference providers',
        'AI application & wrapper startup founders',
        'GPU infrastructure & colocation operators',
      ],
      axis_owners: ['Closed Frontier AI Labs', 'Closed Frontier AI Labs', 'AI Venture Capital Funds', 'Hyperscale GPU Data Centers'],
      config: { agents: 500, rounds: 12, mode: 'triple', models: ['io', 'cge', 'mc'], time_horizon: '12m' },
    };
  }
  return {
    angle: 'population',
    summary: question,
    countries: ['US'],
    time_horizon: '12m',
    structure: [
      { name: 'Autonomous Fleet Operators', role: '24/7 robotaxi dispatch & 50% fare cut', units: ['Fleet Pricing', 'Curb Routing'] },
      { name: 'City Transport Regulator', role: 'Curb rules, medallions & congestion policy', units: ['Taxi Commission', 'Traffic Ops'] },
      { name: 'Commercial Parking & Auto Sector', role: 'Downtown garages, dealers & auto insurers', units: ['Garage Operators', 'Auto Insurers'] },
    ],
    axes: [
      'Displaced ride-hailing & taxi drivers (60,000)',
      'Food & grocery delivery couriers absorbing labor spillover',
      'Two-car urban households dropping second vehicles',
      'Bars, restaurants & late-night hospitality owners',
    ],
    axis_owners: ['City Transport Regulator', 'Autonomous Fleet Operators', 'Commercial Parking & Auto Sector', 'Autonomous Fleet Operators'],
    config: { agents: 200, rounds: 6, mode: 'triple', models: ['io', 'cge', 'mc'], time_horizon: '12m' },
  };
}

function fmtUnit(unit, currency = 'USD') {
  if (!unit) return '';
  if (unit === 'money') return currency;
  if (unit === 'money_per_year') return `${currency}/yr`;
  if (unit === 'money_per_month') return `${currency}/mo`;
  if (unit === 'percent') return '%';
  return unit;
}

export function mountSandboxHome({ homeEl, shellEl, esc, initialMode = 'personal', onModeChange, onRunRealBackend, onWatchReplay }) {
  let step = 'entry'; // 'entry' | 'analyzing' | 'workbench'
  let mode = initialMode === 'economic' ? 'economic' : 'personal';
  let currentPrompt = '';
  let dataSource = 'schema'; // 'live' | 'schema'
  let personalCard = null;
  let topicData = null;

  // Loka Twin state (Step 1 modal -> To C card -> synced into Personal workbench)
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

  let prevStep = null;

  async function enterWorkbench(promptText, forcedMode) {
    if (forcedMode) {
      mode = forcedMode;
      onModeChange && onModeChange(mode);
    }
    currentPrompt = promptText.trim();
    if (!currentPrompt) return;
    twinDrawerOpen = false;
    step = 'analyzing';
    render();

    if (mode === 'personal') {
      try {
        const res = await analyzePersonal(currentPrompt);
        if (res && res.kind !== 'safety') {
          personalCard = {
            ...res,
            options: res.options || [],
            inputs: res.inputs || [],
            dimensions: res.dimensions || [],
            variants: res.variants || [],
            sim: { agents: 50, rounds: 6, storylines: 3, models: 3, ...(res.sim || {}) },
          };
          dataSource = 'live';
        } else {
          personalCard = fallbackPersonalCard(currentPrompt);
          dataSource = 'schema';
        }
      } catch (_) {
        personalCard = fallbackPersonalCard(currentPrompt);
        dataSource = 'schema';
      }
    } else {
      try {
        const res = await analyzeTopic(currentPrompt);
        if (res && (res.structure || res.axes)) {
          topicData = {
            ...res,
            structure: res.structure || [],
            axes: res.axes || [],
            axis_owners: res.axis_owners || [],
            countries: res.countries || [],
            config: { agents: 200, rounds: 6, mode: 'triple', models: ['io', 'cge', 'mc'], time_horizon: res.time_horizon || '12m' },
          };
          dataSource = 'live';
        } else {
          topicData = fallbackTopicAnalysis(currentPrompt);
          dataSource = 'schema';
        }
      } catch (_) {
        topicData = fallbackTopicAnalysis(currentPrompt);
        dataSource = 'schema';
      }
    }

    step = 'workbench';
    render();
  }

  function renderEntry() {
    const isPers = mode === 'personal';
    const deck = ENTRY_CARDS[mode] || ENTRY_CARDS.personal;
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
              ${isPers ? `<button type="button" class="mx-twin-chip${twinAttached ? ' is-on' : ''}" id="mx-twin-open">${twinAttached ? '● Loka Twin on' : '+ Use Loka Twin'}</button>` : `<span class="mx-hint">Structured via /api/workflow/analyze-topic</span>`}
            </div>
            <button type="button" class="mx-cta" id="mx-enter">Configure Sandbox <span>&rarr;</span></button>
          </div>
        </div>
        ${twinDrawer}

        <div class="mx-cards">
          ${deck.map((p) => `
            <button type="button" class="mx-card" data-preset="${esc(p.prompt)}" data-pmode="${mode}">
              <span class="mx-card-ico">${iconSvg(p.ico)}</span>
              <span class="mx-card-title">${esc(p.title)}</span>
            </button>`).join('')}
        </div>
        <button type="button" class="mx-replay" id="mx-replay">&#9654; Watch a live 100-agent replay</button>
      </div>
      ${authModal}`;

    const inp = homeEl.querySelector('#mx-input');
    const go = () => enterWorkbench(inp.value.trim() || deck[0].prompt, mode);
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
      twinAuthModal = false; twinAuthorizing = false; renderEntry();
    });
    homeEl.querySelector('#mx-auth-scrim')?.addEventListener('click', (e) => {
      if (e.target.id === 'mx-auth-scrim') { twinAuthModal = false; twinAuthorizing = false; renderEntry(); }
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
      }, 480);
    });
    homeEl.querySelector('#mx-td-x')?.addEventListener('click', () => {
      currentPrompt = inp.value; twinDrawerOpen = false; renderEntry();
    });
    homeEl.querySelector('#mx-td-disc')?.addEventListener('click', () => {
      twinAuthorized = false; twinAttached = false; twinDrawerOpen = false; renderEntry();
    });
    homeEl.querySelector('#mx-td-apply')?.addEventListener('click', () => {
      currentPrompt = inp.value;
      twinAttached = !twinAttached;
      if (twinAttached) twinDrawerOpen = false;
      renderEntry();
    });
    homeEl.querySelectorAll('[data-preset]').forEach((b) => b.addEventListener('click', () => enterWorkbench(b.dataset.preset, b.dataset.pmode)));
    homeEl.querySelector('#mx-replay').addEventListener('click', () => onWatchReplay && onWatchReplay());
  }

  function renderAnalyzing() {
    homeEl.innerHTML = `
      <div class="mx-loading">
        <div class="mx-spin"></div>
        <b>Unpacking your question into Loka schema…</b>
        <p>${esc(currentPrompt)}</p>
        <span>Calling ${mode === 'personal' ? 'POST /api/workflow/analyze-personal' : 'POST /api/workflow/analyze-topic'}</span>
      </div>`;
  }

  function renderPersonalWorkbench() {
    const c = personalCard;
    const activeEngine = c.template === 'experiment' ? 'experiment'
      : c.template === 'survey' ? 'survey'
        : c.template === 'sandbox' ? 'sandbox' : 'personal';
    const optHeading = activeEngine === 'experiment' ? 'Factors'
      : activeEngine === 'survey' ? 'Audience Segments'
        : activeEngine === 'sandbox' ? 'Actors' : 'Options to Compare';

    homeEl.innerHTML = `
      <div class="wb-shell">
        <header class="wb-top">
          <button type="button" class="mx-back" id="wb-back">&larr; What if...?</button>
          <div class="wb-scn" title="${esc(currentPrompt)}">${esc(currentPrompt)}</div>
          <div class="wb-badges">
            <span class="wb-src-tag${dataSource === 'live' ? ' is-live' : ''}">${dataSource === 'live' ? 'LIVE API' : 'SCHEMA PREVIEW'}</span>
          </div>
        </header>

        <!-- Real Backend Engine Router Bar (router.py: personal | sandbox | survey | experiment) -->
        <div class="wb-router">
          <div class="wb-router-l">
            <span class="wb-k">Simulation Engine</span>
            <div class="wb-epills">
              ${ENGINE_MODES.map((m) => `
                <button type="button" class="wb-epill${m.id === activeEngine ? ' is-on' : ''}" data-eng="${m.id}" title="${esc(m.hint)}">${esc(m.label)}</button>`).join('')}
            </div>
          </div>
          ${c.router_meta?.reason ? `<span class="wb-rwhy">${esc(c.router_meta.reason)}</span>` : ''}
        </div>

        <div class="wb-grid">
          <!-- COL 1: REAL inputs[] + horizon + currency + optional Loka Twin -->
          <section class="wb-card">
            <div class="wb-card-h"><b>The Numbers</b><span>inputs[] · ${esc(c.currency || 'USD')}</span></div>
            <div class="wb-fields">
              ${c.inputs.map((inp, idx) => `
                <label class="wb-field">
                  <div class="wb-fmeta">
                    <span>${esc(inp.label)}</span>
                    <em class="${inp.stated ? 'is-stated' : ''}">${inp.stated ? 'from prompt' : 'estimated if empty'}</em>
                  </div>
                  <div class="wb-fin">
                    <input type="number" step="any" data-inidx="${idx}" value="${inp.value == null ? '' : esc(String(inp.value))}" placeholder="auto">
                    ${fmtUnit(inp.unit, c.currency) ? `<i>${esc(fmtUnit(inp.unit, c.currency))}</i>` : ''}
                  </div>
                </label>`).join('')}
              <div class="wb-fsplit">
                <label class="wb-field">
                  <div class="wb-fmeta"><span>Horizon</span></div>
                  <div class="wb-fin">
                    <input type="number" min="1" max="30" id="wb-horizon" value="${c.horizon_years ?? ''}" placeholder="${c.comparison_months ? `${c.comparison_months}m` : 'auto'}">
                    <i>${c.comparison_months && !c.horizon_years ? 'mo' : 'yrs'}</i>
                  </div>
                </label>
                <label class="wb-field">
                  <div class="wb-fmeta"><span>Currency</span></div>
                  <div class="wb-fin">
                    <input type="text" maxlength="6" id="wb-cur" value="${esc(c.currency || 'USD')}">
                  </div>
                </label>
              </div>
            </div>

            <div class="wb-twin-strip${twinAttached ? ' is-on' : ''}">
              <div class="wb-ts-l">
                <div class="wb-ts-ava">${CUTE_AGENT_AVATAR}</div>
                <div>
                  <b>${esc(twinProfile.name)}</b>
                  <span>${twinAttached ? `Fit ${twinProfile.dataFit}% · Match ${twinProfile.similarity}% · ${twinProfile.entries.toLocaleString()} entries` : 'Optional · attach behavioral Twin'}</span>
                </div>
              </div>
              <button type="button" class="mx-toggle${twinAttached ? ' is-on' : ''}" id="wb-twin-toggle" aria-pressed="${twinAttached}"><i></i></button>
            </div>
          </section>

          <!-- COL 2: REAL options[] + dimensions[] + variants[] -->
          <section class="wb-card">
            <div class="wb-card-h"><b>${esc(optHeading)}</b><span>options[] (${c.options.length}/4)</span></div>
            <div class="wb-opts">
              ${c.options.map((o, i) => `
                <div class="wb-opt-row">
                  <span class="wb-opt-no">${i + 1}</span>
                  <input type="text" data-optidx="${i}" value="${esc(o.label)}" placeholder="Option ${i + 1}">
                  ${c.options.length > 2 ? `<button type="button" class="wb-del" data-delopt="${i}" aria-label="Remove">&times;</button>` : ''}
                </div>`).join('')}
              ${c.options.length < 4 ? `<button type="button" class="wb-add" id="wb-add-opt">+ Add option</button>` : ''}
            </div>

            <div class="wb-subh"><b>What Matters</b><span>dimensions[] · weights 1–5</span></div>
            <div class="wb-dims">
              ${c.dimensions.map((d, i) => `
                <div class="wb-dim-row">
                  <div>
                    <b>${esc(d.label)}</b>
                    <button type="button" class="wb-dir" data-dimdir="${i}">${d.better === 'lower' ? '↓ lower is better' : '↑ higher is better'}</button>
                  </div>
                  <div class="wb-wbar" aria-label="Weight">
                    ${[1, 2, 3, 4, 5].map((w) => `<button type="button" class="wb-wdot${w <= (d.weight || 3) ? ' is-on' : ''}" data-dimw="${i}:${w}">${w}</button>`).join('')}
                  </div>
                </div>`).join('')}
            </div>

            <div class="wb-subh"><b>What-If Sensitivity</b><span>variants[] · change one input</span></div>
            <div class="wb-vars">
              ${c.variants.map((v, i) => {
                const desc = Object.entries(v.change || {}).map(([k, val]) => `${k} → ${val}`).join(', ');
                return `
                <div class="wb-var-row">
                  <div><b>${esc(v.label || v.key)}</b><span>${esc(desc)}</span></div>
                  <button type="button" class="wb-del" data-delvar="${i}" aria-label="Remove">&times;</button>
                </div>`;
              }).join('')}
              ${c.inputs.length ? `
                <div class="wb-var-add">
                  <select id="wb-var-in">${c.inputs.map((inp) => `<option value="${esc(inp.id)}">${esc(inp.label)}</option>`).join('')}</select>
                  <input type="number" step="any" id="wb-var-val" placeholder="new value">
                  <button type="button" id="wb-var-btn">+ Add</button>
                </div>` : ''}
            </div>
          </section>

          <!-- COL 3: REAL sim{} bounds + Launch -->
          <section class="wb-card">
            <div class="wb-card-h"><b>Simulation Scale</b><span>sim{}</span></div>
            <div class="mx-sliders">
              ${Object.entries(PERSONAL_SIM_BOUNDS).map(([k, b]) => {
                const v = c.sim[k] ?? b.min;
                const pct = Math.round(((v - b.min) / Math.max(1, b.max - b.min)) * 100);
                return `
                <div class="mx-slider-row">
                  <div class="mx-slider-meta"><span>${esc(b.label)}</span><b data-sval="${k}">${v}</b></div>
                  <div class="mx-pill-track">
                    <div class="mx-pill-fill" data-sfill="${k}" style="width:${pct}%"></div>
                    <input type="range" min="${b.min}" max="${b.max}" step="${b.step}" value="${v}" data-sim="${k}">
                  </div>
                </div>`;
              }).join('')}
            </div>

            <div class="wb-summary-box">
              <div><span>Contract</span><b>POST /api/workflow/plan</b></div>
              <div><span>sim_kind</span><b>personal (${esc(activeEngine)})</b></div>
              <div><span>Scale</span><b>${c.sim.agents} agents &middot; ${c.sim.rounds} rounds &middot; ${c.sim.models} models</b></div>
            </div>

            <button type="button" class="mx-cta wb-run" id="wb-run">Run Simulation &rarr;</button>
          </section>
        </div>
      </div>`;

    // Wire Personal Workbench events
    homeEl.querySelector('#wb-back').addEventListener('click', () => { step = 'entry'; render(); });
    homeEl.querySelectorAll('[data-eng]').forEach((b) => b.addEventListener('click', () => {
      c.template = b.dataset.eng === 'personal' ? 'generic' : b.dataset.eng;
      renderPersonalWorkbench();
    }));
    homeEl.querySelectorAll('[data-inidx]').forEach((el) => el.addEventListener('input', () => {
      const idx = Number(el.dataset.inidx);
      c.inputs[idx].value = el.value === '' ? null : Number(el.value);
      c.inputs[idx].stated = el.value !== '';
    }));
    homeEl.querySelector('#wb-horizon')?.addEventListener('input', (e) => {
      c.horizon_years = e.target.value === '' ? null : Number(e.target.value);
    });
    homeEl.querySelector('#wb-cur')?.addEventListener('input', (e) => {
      c.currency = e.target.value.trim().toUpperCase() || 'USD';
    });
    homeEl.querySelector('#wb-twin-toggle')?.addEventListener('click', () => {
      twinAuthorized = true;
      twinAttached = !twinAttached;
      renderPersonalWorkbench();
    });
    homeEl.querySelectorAll('[data-optidx]').forEach((el) => el.addEventListener('input', () => {
      c.options[Number(el.dataset.optidx)].label = el.value;
    }));
    homeEl.querySelectorAll('[data-delopt]').forEach((b) => b.addEventListener('click', () => {
      c.options.splice(Number(b.dataset.delopt), 1);
      renderPersonalWorkbench();
    }));
    homeEl.querySelector('#wb-add-opt')?.addEventListener('click', () => {
      c.options.push({ id: `o${c.options.length + 1}`, label: '' });
      renderPersonalWorkbench();
    });
    homeEl.querySelectorAll('[data-dimdir]').forEach((b) => b.addEventListener('click', () => {
      const d = c.dimensions[Number(b.dataset.dimdir)];
      d.better = d.better === 'lower' ? 'higher' : 'lower';
      renderPersonalWorkbench();
    }));
    homeEl.querySelectorAll('[data-dimw]').forEach((b) => b.addEventListener('click', () => {
      const [idx, w] = b.dataset.dimw.split(':').map(Number);
      c.dimensions[idx].weight = w;
      renderPersonalWorkbench();
    }));
    homeEl.querySelectorAll('[data-delvar]').forEach((b) => b.addEventListener('click', () => {
      c.variants.splice(Number(b.dataset.delvar), 1);
      renderPersonalWorkbench();
    }));
    homeEl.querySelector('#wb-var-btn')?.addEventListener('click', () => {
      const k = homeEl.querySelector('#wb-var-in').value;
      const valStr = homeEl.querySelector('#wb-var-val').value;
      if (valStr === '') return;
      const inp = c.inputs.find((x) => x.id === k);
      c.variants.push({ key: `${k}_${valStr}`, label: `${inp ? inp.label : k} → ${valStr}`, change: { [k]: Number(valStr) } });
      renderPersonalWorkbench();
    });
    homeEl.querySelectorAll('[data-sim]').forEach((sl) => sl.addEventListener('input', () => {
      const k = sl.dataset.sim;
      const b = PERSONAL_SIM_BOUNDS[k];
      c.sim[k] = Number(sl.value);
      const pct = Math.round(((c.sim[k] - b.min) / Math.max(1, b.max - b.min)) * 100);
      homeEl.querySelector(`[data-sval="${k}"]`).textContent = String(c.sim[k]);
      homeEl.querySelector(`[data-sfill="${k}"]`).style.width = `${pct}%`;
    }));
    homeEl.querySelector('#wb-run').addEventListener('click', () => {
      onRunRealBackend && onRunRealBackend(currentPrompt, { simKind: 'personal', personalCard: c, twinAttached, twinProfile });
    });
  }

  function renderEconomicWorkbench() {
    const t = topicData;
    const cfg = t.config;
    homeEl.innerHTML = `
      <div class="wb-shell">
        <header class="wb-top">
          <button type="button" class="mx-back" id="wb-back">&larr; What if...?</button>
          <div class="wb-scn" title="${esc(currentPrompt)}">${esc(currentPrompt)}</div>
          <div class="wb-badges">
            ${t.countries.length ? `<span class="wb-geo-tag">${esc(t.countries.join(' · '))}</span>` : ''}
            <span class="wb-src-tag${dataSource === 'live' ? ' is-live' : ''}">${dataSource === 'live' ? 'LIVE API' : 'SCHEMA PREVIEW'}</span>
          </div>
        </header>

        <div class="wb-grid">
          <!-- COL 1: REAL structure[] (decisionCore institutions) -->
          <section class="wb-card">
            <div class="wb-card-h"><b>Core Institutions</b><span>structure[] (${t.structure.length})</span></div>
            <div class="wb-orgs">
              ${t.structure.map((org, i) => `
                <div class="wb-org-row">
                  <div class="wb-org-top">
                    <span class="wb-org-ico">${iconSvg('building')}</span>
                    <div class="wb-org-meta">
                      <b>${esc(org.name)}</b>
                      <span>${esc(org.role || org.mandate || '')}</span>
                    </div>
                    ${t.structure.length > 1 ? `<button type="button" class="wb-del" data-delorg="${i}" aria-label="Remove">&times;</button>` : ''}
                  </div>
                  ${((org.units || org.children || []).length) ? `<div class="wb-units">${(org.units || org.children || []).map((u) => `<span>${esc(u)}</span>`).join('')}</div>` : ''}
                </div>`).join('')}
              <div class="wb-inline-add">
                <input type="text" id="wb-new-org" placeholder="Add institution…">
                <button type="button" id="wb-add-org">+ Add</button>
              </div>
            </div>
          </section>

          <!-- COL 2: REAL axes[] + axis_owners[] (stakeholder groups) -->
          <section class="wb-card">
            <div class="wb-card-h"><b>Stakeholder Groups</b><span>axes[] (${t.axes.length})</span></div>
            <p class="wb-card-sub">Edited groups ride the DAG verbatim and guide how the ${cfg.agents} agents are recruited.</p>
            <div class="wb-axes">
              ${t.axes.map((ax, i) => {
                const owner = (t.axis_owners && t.axis_owners[i]) || '';
                return `
                <div class="wb-ax-row">
                  <span class="wb-ax-ico">${iconSvg('users')}</span>
                  <div class="wb-ax-body">
                    <b>${esc(ax)}</b>
                    ${owner ? `<span>Influenced by ${esc(owner)}</span>` : '<span>Independent ecosystem group</span>'}
                  </div>
                  ${t.axes.length > 1 ? `<button type="button" class="wb-del" data-delax="${i}" aria-label="Remove">&times;</button>` : ''}
                </div>`;
              }).join('')}
              <div class="wb-inline-add">
                <input type="text" id="wb-new-ax" placeholder="Add stakeholder group…">
                <button type="button" id="wb-add-ax">+ Add</button>
              </div>
            </div>
          </section>

          <!-- COL 3: REAL economic config (horizon, scenarioMode, models, agents, rounds) -->
          <section class="wb-card">
            <div class="wb-card-h"><b>Engine Config</b><span>/api/workflow/plan</span></div>

            <div class="wb-cfg-grp">
              <span class="wb-k">Time Horizon</span>
              <div class="wb-seg">
                ${['30d', '6m', '12m', '5y'].map((h) => `<button type="button" class="${cfg.time_horizon === h ? 'is-on' : ''}" data-ehor="${h}">${h}</button>`).join('')}
              </div>
            </div>

            <div class="wb-cfg-grp">
              <span class="wb-k">Scenario Mode</span>
              <div class="wb-seg">
                <button type="button" class="${cfg.mode === 'dual' ? 'is-on' : ''}" data-emode="dual">Dual (2)</button>
                <button type="button" class="${cfg.mode === 'triple' ? 'is-on' : ''}" data-emode="triple">Triple (3)</button>
              </div>
            </div>

            <div class="wb-cfg-grp">
              <span class="wb-k">Economic Models</span>
              <div class="wb-checks">
                ${ECON_MODELS.map((m) => {
                  const on = cfg.models.includes(m.id);
                  return `<button type="button" class="mx-path${on ? ' is-on' : ''}" data-emod="${m.id}"><span class="mx-check">${on ? '✓' : ''}</span><span>${esc(m.label)}</span></button>`;
                }).join('')}
              </div>
            </div>

            <div class="mx-sliders" style="margin-top:14px;">
              <div class="mx-slider-row">
                <div class="mx-slider-meta"><span>Agents</span><b data-eval="agents">${cfg.agents}</b></div>
                <div class="mx-pill-track">
                  <div class="mx-pill-fill" data-efill="agents" style="width:${Math.round(((cfg.agents - 10) / 490) * 100)}%"></div>
                  <input type="range" min="10" max="500" step="10" value="${cfg.agents}" data-esim="agents">
                </div>
              </div>
              <div class="mx-slider-row">
                <div class="mx-slider-meta"><span>Rounds</span><b data-eval="rounds">${cfg.rounds}</b></div>
                <div class="mx-pill-track">
                  <div class="mx-pill-fill" data-efill="rounds" style="width:${Math.round(((cfg.rounds - 1) / 11) * 100)}%"></div>
                  <input type="range" min="1" max="12" step="1" value="${cfg.rounds}" data-esim="rounds">
                </div>
              </div>
            </div>

            <button type="button" class="mx-cta wb-run" id="wb-run">Run Simulation &rarr;</button>
          </section>
        </div>
      </div>`;

    homeEl.querySelector('#wb-back').addEventListener('click', () => { step = 'entry'; render(); });
    homeEl.querySelectorAll('[data-delorg]').forEach((b) => b.addEventListener('click', () => {
      t.structure.splice(Number(b.dataset.delorg), 1);
      renderEconomicWorkbench();
    }));
    homeEl.querySelector('#wb-add-org')?.addEventListener('click', () => {
      const v = homeEl.querySelector('#wb-new-org').value.trim();
      if (!v) return;
      t.structure.push({ name: v, role: 'User-added core actor', units: [] });
      renderEconomicWorkbench();
    });
    homeEl.querySelectorAll('[data-delax]').forEach((b) => b.addEventListener('click', () => {
      const i = Number(b.dataset.delax);
      t.axes.splice(i, 1);
      if (t.axis_owners) t.axis_owners.splice(i, 1);
      renderEconomicWorkbench();
    }));
    homeEl.querySelector('#wb-add-ax')?.addEventListener('click', () => {
      const v = homeEl.querySelector('#wb-new-ax').value.trim();
      if (!v) return;
      t.axes.push(v);
      t.axis_owners.push('');
      renderEconomicWorkbench();
    });
    homeEl.querySelectorAll('[data-ehor]').forEach((b) => b.addEventListener('click', () => {
      cfg.time_horizon = b.dataset.ehor; t.time_horizon = b.dataset.ehor; renderEconomicWorkbench();
    }));
    homeEl.querySelectorAll('[data-emode]').forEach((b) => b.addEventListener('click', () => {
      cfg.mode = b.dataset.emode; renderEconomicWorkbench();
    }));
    homeEl.querySelectorAll('[data-emod]').forEach((b) => b.addEventListener('click', () => {
      const id = b.dataset.emod;
      if (cfg.models.includes(id) && cfg.models.length > 1) cfg.models = cfg.models.filter((x) => x !== id);
      else if (!cfg.models.includes(id)) cfg.models.push(id);
      renderEconomicWorkbench();
    }));
    homeEl.querySelectorAll('[data-esim]').forEach((sl) => sl.addEventListener('input', () => {
      const k = sl.dataset.esim;
      cfg[k] = Number(sl.value);
      const pct = k === 'agents' ? Math.round(((cfg[k] - 10) / 490) * 100) : Math.round(((cfg[k] - 1) / 11) * 100);
      homeEl.querySelector(`[data-eval="${k}"]`).textContent = String(cfg[k]);
      homeEl.querySelector(`[data-efill="${k}"]`).style.width = `${pct}%`;
    }));
    homeEl.querySelector('#wb-run').addEventListener('click', () => {
      onRunRealBackend && onRunRealBackend(currentPrompt, { simKind: 'economic', topicData: t });
    });
  }

  function render() {
    if (shellEl && step !== prevStep) {
      shellEl.classList.toggle('st-collapsed', step === 'entry');
      prevStep = step;
    }
    if (step === 'entry') renderEntry();
    else if (step === 'analyzing') renderAnalyzing();
    else if (mode === 'personal') renderPersonalWorkbench();
    else renderEconomicWorkbench();
  }

  render();
  return {
    destroy: () => {
      if (shellEl) shellEl.classList.remove('st-collapsed');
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
  .mx-hint{font-size:.75rem; color:#8d8b84;}
  .mx-twin-chip{border:1px solid rgba(20,20,19,.10); background:#f7f7f5; color:#52514d; font:inherit; font-size:.76rem; font-weight:500; padding:6px 12px; border-radius:999px; cursor:pointer; transition:.15s;}
  .mx-twin-chip:hover{color:#141413; border-color:rgba(20,20,19,.28); background:#fff;}
  .mx-twin-chip.is-on{background:rgba(217,119,87,.12); border-color:rgba(217,119,87,.4); color:#b85636; font-weight:600;}

  .mx-twin-drawer{width:100%; max-width:680px; margin-top:12px; padding:18px 20px; border-radius:22px; background:#fff; border:1px solid rgba(20,20,19,.09); box-shadow:0 16px 40px rgba(20,20,19,.07); text-align:left;}
  .mx-tc-head{display:flex; justify-content:space-between; align-items:flex-start; gap:12px;}
  .mx-tc-who{display:flex; align-items:center; gap:12px;}
  .mx-tc-ava{width:46px; height:46px; border-radius:50%; overflow:hidden; border:1px solid rgba(20,20,19,.08); box-shadow:0 4px 12px rgba(217,119,87,.16); flex:none;}
  .mx-tc-ava svg{width:100%; height:100%; display:block;}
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
  .mx-tc-foot-l{display:flex; align-items:center; gap:12px; flex-wrap:wrap;}
  .mx-tc-link{font-size:.74rem; color:#74726c; text-decoration:none; font-weight:500;}
  .mx-tc-link:hover{color:#141413; text-decoration:underline;}
  .mx-tc-disc{border:0; background:transparent; padding:0; font:inherit; font-size:.72rem; color:#9b9992; cursor:pointer;}
  .mx-tc-disc:hover{color:#b85636; text-decoration:underline;}
  .mx-tc-cta{border:0; background:#141413; color:#fff; font:inherit; font-size:.78rem; font-weight:600; padding:8px 16px; border-radius:999px; cursor:pointer;}
  .mx-tc-cta.is-on{background:#d97757;}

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

  /* LOADING */
  .mx-loading{max-width:460px; margin:18vh auto 0; text-align:center; display:flex; flex-direction:column; align-items:center; gap:10px;}
  .mx-spin{width:28px; height:28px; border-radius:50%; border:2.5px solid #e5e3dd; border-top-color:#141413; animation:mx-rot .7s linear infinite;}
  @keyframes mx-rot{to{transform:rotate(360deg);}}
  .mx-loading b{font-size:.96rem; color:#141413;}
  .mx-loading p{margin:0; font-size:.82rem; color:#6b6a66; line-height:1.45;}
  .mx-loading span{font-family:'JetBrains Mono',monospace; font-size:.7rem; color:#8d8b84;}

  /* STEP 2: SCHEMA-ALIGNED WORKBENCH */
  .wb-shell{width:100%; max-width:1240px; margin:0 auto; display:flex; flex-direction:column; gap:14px;}
  .wb-top{display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap;}
  .mx-back{border:1px solid rgba(20,20,19,.10); background:#fff; color:#141413; font:inherit; font-size:.78rem; font-weight:500; padding:7px 14px; border-radius:999px; cursor:pointer;}
  .mx-back:hover{border-color:#141413;}
  .wb-scn{flex:1; min-width:220px; padding:7px 16px; border-radius:999px; background:#fff; border:1px solid rgba(20,20,19,.08); font-size:.82rem; font-weight:500; color:#2b2a27; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; text-align:center;}
  .wb-badges{display:flex; align-items:center; gap:8px;}
  .wb-geo-tag{font-size:.72rem; font-weight:600; color:#52514d; background:#fff; border:1px solid rgba(20,20,19,.08); padding:5px 11px; border-radius:999px;}
  .wb-src-tag{font-family:'JetBrains Mono',monospace; font-size:.66rem; font-weight:600; padding:5px 10px; border-radius:999px; background:#ecebe7; color:#6b6a66;}
  .wb-src-tag.is-live{background:#ecfdf5; color:#047857;}

  .wb-router{display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; background:#fff; border:1px solid rgba(20,20,19,.08); border-radius:14px; padding:10px 16px;}
  .wb-router-l{display:flex; align-items:center; gap:12px; flex-wrap:wrap;}
  .wb-k{font-size:.72rem; font-weight:600; color:#74726c; text-transform:uppercase; letter-spacing:.05em;}
  .wb-epills{display:flex; gap:4px; flex-wrap:wrap;}
  .wb-epill{border:1px solid rgba(20,20,19,.08); background:#f7f7f5; color:#52514d; font:inherit; font-size:.75rem; font-weight:500; padding:5px 12px; border-radius:999px; cursor:pointer;}
  .wb-epill.is-on{background:#141413; color:#fff; border-color:#141413;}
  .wb-rwhy{font-size:.75rem; color:#74726c;}

  .wb-grid{display:grid; grid-template-columns:1fr 1.25fr .9fr; gap:14px; align-items:start;}
  .wb-card{background:#fff; border:1px solid rgba(20,20,19,.08); border-radius:18px; padding:18px; box-shadow:0 4px 18px rgba(20,20,19,.03); display:flex; flex-direction:column;}
  .wb-card-h{display:flex; justify-content:space-between; align-items:baseline; gap:8px; padding-bottom:12px; border-bottom:1px solid rgba(20,20,19,.07); margin-bottom:14px;}
  .wb-card-h b{font-size:.88rem; color:#141413;}
  .wb-card-h span{font-family:'JetBrains Mono',monospace; font-size:.68rem; color:#8d8b84;}
  .wb-card-sub{margin:-6px 0 12px; font-size:.75rem; color:#74726c; line-height:1.4;}
  .wb-subh{display:flex; justify-content:space-between; align-items:baseline; margin:18px 0 10px; padding-top:14px; border-top:1px solid rgba(20,20,19,.07);}
  .wb-subh b{font-size:.82rem; color:#141413;}
  .wb-subh span{font-family:'JetBrains Mono',monospace; font-size:.66rem; color:#8d8b84;}

  /* PERSONAL FIELDS */
  .wb-fields{display:flex; flex-direction:column; gap:11px;}
  .wb-field{display:flex; flex-direction:column; gap:5px;}
  .wb-fmeta{display:flex; justify-content:space-between; align-items:center; font-size:.75rem; color:#3f3e3b;}
  .wb-fmeta em{font-style:normal; font-size:.66rem; color:#9b9992;}
  .wb-fmeta em.is-stated{color:#047857;}
  .wb-fin{display:flex; align-items:center; background:#f7f7f5; border:1px solid rgba(20,20,19,.08); border-radius:10px; padding:0 10px;}
  .wb-fin:focus-within{border-color:#141413; background:#fff;}
  .wb-fin input{width:100%; border:0; outline:none; background:transparent; padding:8px 0; font:inherit; font-size:.86rem; font-weight:600; color:#141413;}
  .wb-fin i{font-style:normal; font-family:'JetBrains Mono',monospace; font-size:.7rem; color:#8d8b84; margin-left:6px; white-space:nowrap;}
  .wb-fsplit{display:grid; grid-template-columns:1fr 1fr; gap:10px;}

  .wb-twin-strip{margin-top:16px; padding:11px 12px; border-radius:14px; background:#f7f7f5; border:1px solid rgba(20,20,19,.07); display:flex; align-items:center; justify-content:space-between; gap:10px;}
  .wb-twin-strip.is-on{background:rgba(217,119,87,.09); border-color:rgba(217,119,87,.32);}
  .wb-ts-l{display:flex; align-items:center; gap:10px; min-width:0;}
  .wb-ts-ava{width:34px; height:34px; border-radius:50%; overflow:hidden; flex:none;}
  .wb-ts-ava svg{width:100%; height:100%; display:block;}
  .wb-ts-l b{display:block; font-size:.78rem; color:#141413;}
  .wb-ts-l span{display:block; font-size:.68rem; color:#74726c; line-height:1.3;}
  .mx-toggle{width:38px; height:22px; border-radius:999px; border:0; background:#d6d4ce; padding:2px; cursor:pointer; display:flex; align-items:center; transition:.18s; flex:none;}
  .mx-toggle i{width:18px; height:18px; border-radius:50%; background:#fff; box-shadow:0 1px 4px rgba(20,20,19,.18); transition:transform .18s;}
  .mx-toggle.is-on{background:#d97757;}
  .mx-toggle.is-on i{transform:translateX(16px);}

  /* OPTIONS, DIMENSIONS, VARIANTS */
  .wb-opts{display:flex; flex-direction:column; gap:8px;}
  .wb-opt-row{display:flex; align-items:center; gap:8px;}
  .wb-opt-no{width:22px; height:22px; border-radius:6px; background:#f3f2ee; color:#6b6a66; font-family:'JetBrains Mono',monospace; font-size:.7rem; font-weight:600; display:flex; align-items:center; justify-content:center; flex:none;}
  .wb-opt-row input{flex:1; border:1px solid rgba(20,20,19,.10); border-radius:10px; padding:8px 11px; font:inherit; font-size:.82rem; color:#141413; background:#faf9f7; outline:none;}
  .wb-opt-row input:focus{border-color:#141413; background:#fff;}
  .wb-del{border:0; background:transparent; color:#9b9992; font-size:1.05rem; cursor:pointer; padding:2px 6px; border-radius:6px;}
  .wb-del:hover{background:#f3f2ee; color:#141413;}
  .wb-add{align-self:flex-start; border:1px dashed rgba(20,20,19,.2); background:transparent; color:#52514d; font:inherit; font-size:.75rem; font-weight:500; padding:6px 12px; border-radius:999px; cursor:pointer;}
  .wb-add:hover{border-color:#141413; color:#141413;}

  .wb-dims{display:flex; flex-direction:column; gap:8px;}
  .wb-dim-row{display:flex; justify-content:space-between; align-items:center; gap:10px; padding:9px 11px; border-radius:12px; background:#f7f7f5;}
  .wb-dim-row b{display:block; font-size:.78rem; color:#141413;}
  .wb-dir{border:0; background:transparent; padding:0; font:inherit; font-size:.69rem; color:#74726c; cursor:pointer; margin-top:2px;}
  .wb-dir:hover{color:#141413; text-decoration:underline;}
  .wb-wbar{display:flex; gap:3px;}
  .wb-wdot{width:22px; height:22px; border-radius:6px; border:0; background:#e7e5df; color:#74726c; font-family:'JetBrains Mono',monospace; font-size:.68rem; font-weight:600; cursor:pointer;}
  .wb-wdot.is-on{background:#141413; color:#fff;}

  .wb-vars{display:flex; flex-direction:column; gap:7px;}
  .wb-var-row{display:flex; justify-content:space-between; align-items:center; gap:8px; padding:8px 11px; border-radius:10px; background:#f7f7f5; font-size:.76rem;}
  .wb-var-row b{display:block; color:#141413; font-size:.78rem;}
  .wb-var-row span{display:block; font-family:'JetBrains Mono',monospace; font-size:.68rem; color:#74726c;}
  .wb-var-add{display:flex; gap:6px; margin-top:4px;}
  .wb-var-add select, .wb-var-add input{border:1px solid rgba(20,20,19,.1); border-radius:8px; padding:6px 8px; font:inherit; font-size:.75rem; background:#fff; color:#141413;}
  .wb-var-add select{flex:1; min-width:0;}
  .wb-var-add input{width:92px;}
  .wb-var-add button{border:0; background:#141413; color:#fff; font:inherit; font-size:.73rem; font-weight:500; padding:6px 11px; border-radius:8px; cursor:pointer;}

  /* ECONOMIC STRUCTURE & AXES */
  .wb-orgs, .wb-axes{display:flex; flex-direction:column; gap:9px;}
  .wb-org-row{padding:11px 12px; border-radius:12px; background:#f7f7f5; border:1px solid rgba(20,20,19,.06);}
  .wb-org-top{display:flex; align-items:flex-start; gap:10px;}
  .wb-org-ico, .wb-ax-ico{width:28px; height:28px; border-radius:8px; background:#fff; border:1px solid rgba(20,20,19,.07); color:#141413; display:flex; align-items:center; justify-content:center; flex:none;}
  .wb-org-ico svg, .wb-ax-ico svg{width:14px; height:14px;}
  .wb-org-meta{flex:1; min-width:0;}
  .wb-org-meta b{display:block; font-size:.8rem; color:#141413;}
  .wb-org-meta span{display:block; font-size:.71rem; color:#74726c; margin-top:2px; line-height:1.35;}
  .wb-units{display:flex; gap:5px; flex-wrap:wrap; margin-top:8px; padding-left:38px;}
  .wb-units span{font-size:.66rem; color:#52514d; background:#fff; border:1px solid rgba(20,20,19,.07); padding:2px 8px; border-radius:999px;}
  .wb-ax-row{display:flex; align-items:flex-start; gap:10px; padding:10px 12px; border-radius:12px; background:#f7f7f5;}
  .wb-ax-body{flex:1; min-width:0;}
  .wb-ax-body b{display:block; font-size:.8rem; color:#141413; line-height:1.35;}
  .wb-ax-body span{display:block; font-size:.7rem; color:#74726c; margin-top:2px;}
  .wb-inline-add{display:flex; gap:6px; margin-top:4px;}
  .wb-inline-add input{flex:1; border:1px solid rgba(20,20,19,.1); border-radius:10px; padding:7px 10px; font:inherit; font-size:.78rem; background:#fff; outline:none;}
  .wb-inline-add button{border:0; background:#141413; color:#fff; font:inherit; font-size:.74rem; font-weight:500; padding:7px 12px; border-radius:10px; cursor:pointer;}

  /* SLIDERS & ENGINE CONFIG */
  .mx-sliders{display:flex; flex-direction:column; gap:14px;}
  .mx-slider-meta{display:flex; justify-content:space-between; align-items:center; font-size:.75rem; color:#6b6a66; margin-bottom:7px;}
  .mx-slider-meta b{color:#141413; font-weight:600; font-variant-numeric:tabular-nums;}
  .mx-pill-track{position:relative; height:8px; border-radius:999px; background:#ecebe7; overflow:hidden;}
  .mx-pill-fill{position:absolute; left:0; top:0; bottom:0; border-radius:999px; background:#141413; pointer-events:none;}
  .mx-pill-track input[type="range"]{position:absolute; inset:0; width:100%; height:100%; opacity:0; cursor:ew-resize; margin:0;}

  .wb-cfg-grp{display:flex; flex-direction:column; gap:7px; margin-bottom:14px;}
  .wb-seg{display:flex; gap:4px; background:#f3f2ee; padding:3px; border-radius:10px;}
  .wb-seg button{flex:1; border:0; background:transparent; padding:6px 8px; border-radius:7px; font:inherit; font-size:.75rem; font-weight:500; color:#6b6a66; cursor:pointer;}
  .wb-seg button.is-on{background:#fff; color:#141413; font-weight:600; box-shadow:0 1px 3px rgba(20,20,19,.08);}
  .wb-checks{display:flex; flex-direction:column; gap:6px;}
  .mx-path{display:flex; align-items:center; gap:9px; padding:8px 10px; border-radius:10px; border:1px solid transparent; background:#f7f7f5; text-align:left; font-size:.75rem; font-weight:500; color:#74726c; cursor:pointer;}
  .mx-path.is-on{background:#fff; border-color:rgba(20,20,19,.14); color:#141413; font-weight:600;}
  .mx-check{width:17px; height:17px; border-radius:5px; display:flex; align-items:center; justify-content:center; font-size:.66rem; background:#dfddd7; color:#fff; flex:none;}
  .mx-path.is-on .mx-check{background:#141413;}

  .wb-summary-box{margin-top:16px; padding:11px 12px; border-radius:12px; background:#f7f7f5; display:flex; flex-direction:column; gap:6px; font-size:.72rem;}
  .wb-summary-box div{display:flex; justify-content:space-between; align-items:center; gap:8px;}
  .wb-summary-box span{color:#8d8b84; white-space:nowrap;}
  .wb-summary-box b{color:#141413; font-family:'JetBrains Mono',monospace; font-size:.66rem; text-align:right; white-space:nowrap;}
  .wb-run{width:100%; margin-top:16px; padding:11px 16px;}

  /* MODAL */
  .mx-modal-scrim{position:fixed; inset:0; background:rgba(20,20,19,.38); backdrop-filter:blur(6px); display:flex; align-items:center; justify-content:center; padding:20px; z-index:999;}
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

  @media (max-width: 1020px) {
    .wb-grid{grid-template-columns:1fr;}
    .mx-cards, .mx-tc-stats{grid-template-columns:1fr;}
  }
`;
