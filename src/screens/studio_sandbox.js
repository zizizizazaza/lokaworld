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

import gsap from 'gsap';
import { analyzePersonal, analyzeTopic } from '../lib/workflow_client.js';

function prefersReducedMotion() {
  return typeof window !== 'undefined' && window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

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
  user: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>',
  sliders: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/></svg>',
  dice: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="4"/><circle cx="8.5" cy="8.5" r="1" fill="currentColor"/><circle cx="15.5" cy="8.5" r="1" fill="currentColor"/><circle cx="12" cy="12" r="1" fill="currentColor"/><circle cx="8.5" cy="15.5" r="1" fill="currentColor"/><circle cx="15.5" cy="15.5" r="1" fill="currentColor"/></svg>',
  arrowUpRight: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><line x1="7" y1="17" x2="17" y2="7"/><polyline points="7 7 17 7 17 17"/></svg>',
};
const iconSvg = (k) => ICONS[k] || ICONS.globe;

const CUTE_AGENT_AVATAR = `<svg viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <rect width="64" height="64" rx="32" fill="#F4EFE6"/>
  <g class="mx-bot-ant">
    <line x1="32" y1="11" x2="32" y2="18" stroke="#0F172A" stroke-width="2.6" stroke-linecap="round"/>
    <circle cx="32" cy="9.5" r="4" fill="#D97757"/>
  </g>
  <rect x="13" y="27" width="5" height="11" rx="2.5" fill="#D97757"/>
  <rect x="46" y="27" width="5" height="11" rx="2.5" fill="#D97757"/>
  <rect x="16" y="18" width="32" height="30" rx="13" fill="#FFFFFF" stroke="#0F172A" stroke-width="2.4"/>
  <rect x="21" y="24" width="22" height="15" rx="7.5" fill="#0F172A"/>
  <g class="mx-bot-eyes">
    <path d="M25.5 31.5C26.3 29.8 28.2 29.8 29 31.5" stroke="#F8FAFC" stroke-width="2.2" stroke-linecap="round"/>
    <path d="M35 31.5C35.8 29.8 37.7 29.8 38.5 31.5" stroke="#F8FAFC" stroke-width="2.2" stroke-linecap="round"/>
  </g>
  <circle cx="24" cy="39.5" r="2.2" fill="#F2A68D" opacity="0.85"/>
  <circle cx="40" cy="39.5" r="2.2" fill="#F2A68D" opacity="0.85"/>
  <path d="M29.2 42.5C30.4 43.9 33.6 43.9 34.8 42.5" stroke="#0F172A" stroke-width="2" stroke-linecap="round"/>
</svg>`;

const DOODLE_SQUIGGLE = `<svg viewBox="0 0 184 22" fill="none" aria-hidden="true">
  <path class="mx-draw-stroke" d="M6 12C38 5 64 15 90 9C114 4 134 15 156 8C168 4 175 10 179 7" stroke="#d97757" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
  <path class="mx-draw-stroke is-sec" d="M26 17C62 11 102 18 144 12" stroke="#d97757" stroke-opacity="0.72" stroke-width="1.9" stroke-linecap="round"/>
</svg>`;

const DOODLE_SPARKS = `<svg viewBox="0 0 34 34" fill="none" aria-hidden="true">
  <path d="M8 14C9.5 10 11 7 13 4" stroke="#0F172A" stroke-width="2" stroke-linecap="round"/>
  <path d="M14 19C19 14 24 10 29 7" stroke="#d97757" stroke-width="2.1" stroke-linecap="round"/>
  <path d="M18 25C23 24 27 24 31 25" stroke="#0F172A" stroke-width="2" stroke-linecap="round"/>
</svg>`;

const DOODLE_LIFE_FIGURE = `<svg viewBox="0 0 86 78" fill="none" aria-hidden="true">
  <path d="M40 25C40.5 19.5 48.5 19.5 49.5 25.5C50.2 31 41.8 32 40 25Z" stroke="#0F172A" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="43.8" cy="24.5" r="0.9" fill="#0F172A"/>
  <circle cx="47.2" cy="24.8" r="0.9" fill="#0F172A"/>
  <path d="M44.5 31C43.5 39 42.5 46 41.5 54" stroke="#0F172A" stroke-width="1.75" stroke-linecap="round"/>
  <path d="M41.5 54C39.5 61 37.5 68 35.5 74.5C38.5 74.5 41.5 74.5 43.5 74.2" stroke="#0F172A" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M41.5 54C49.5 56 55.5 61 60.5 68C62.5 66.5 64 66.2 65.5 67" stroke="#0F172A" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M43 38C36 41 30 42 24 39" stroke="#0F172A" stroke-width="1.75" stroke-linecap="round"/>
  <path d="M14 33L23 39L30 35L21 29Z" fill="#fff" stroke="#0F172A" stroke-width="1.6" stroke-linejoin="round"/>
  <g class="mx-fig-wave">
    <path d="M44 37C52.5 33 58.5 27.5 62.5 20.5" stroke="#0F172A" stroke-width="1.75" stroke-linecap="round"/>
    <path d="M68 10V16M65 13H71M66 11L70 15" stroke="#d97757" stroke-width="1.8" stroke-linecap="round"/>
  </g>
</svg>`;

const DOODLE_WORLD_FIGURE = `<svg viewBox="0 0 86 78" fill="none" aria-hidden="true">
  <path d="M35 25C35.5 19.5 43.5 19.5 44.5 25.5C45.2 31 36.8 32 35 25Z" stroke="#0F172A" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="38.8" cy="24.5" r="0.9" fill="#0F172A"/>
  <circle cx="42.2" cy="24.8" r="0.9" fill="#0F172A"/>
  <path d="M39.5 31C39 39 38.5 46 38 54" stroke="#0F172A" stroke-width="1.75" stroke-linecap="round"/>
  <path d="M38 54C35.5 61 33.5 68 32 74.5C34.5 74.5 36.8 74.5 38.5 74.2" stroke="#0F172A" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M38 54C42.5 61 45 68 47 74.5C49.5 74.5 51.5 74.2 53 73.8" stroke="#0F172A" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M39 39C33 41 29.5 45 33.5 49" stroke="#0F172A" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>
  <g class="mx-fig-wave">
    <path d="M39.5 38C45.5 36 50.5 33.5 55 30" stroke="#0F172A" stroke-width="1.75" stroke-linecap="round"/>
    <path d="M51 30C54.5 28 57 26.5 59.5 25" stroke="#d97757" stroke-width="1.6" stroke-dasharray="2.5 3.5" stroke-linecap="round"/>
    <path d="M60 22L77 16L67 29L65.5 24.5Z" fill="#fff" stroke="#0F172A" stroke-width="1.6" stroke-linejoin="round"/>
  </g>
</svg>`;

const DOODLE_UNDERLINE = `<svg viewBox="0 0 180 12" fill="none" aria-hidden="true">
  <path class="mx-ul-p1" d="M4 7C58 3 124 9 176 5" stroke="#0F172A" stroke-width="1.5" stroke-linecap="round"/>
  <path class="mx-ul-p2" d="M34 10.2C82 8 128 11 154 9" stroke="#d97757" stroke-opacity="0.75" stroke-width="1.35" stroke-linecap="round"/>
</svg>`;

const SURPRISE_PROMPTS = [
  'If I take $12,000 from savings to launch a weekend coffee stand vs. keeping my $95,000 tech job, what happens over 18 months?',
  'Starting with $8,000 and 12 spare hours a week, compare launching a paid newsletter, startup consulting, or staying put over 12 months.',
  'If I move from a $3,200/month downtown apartment to work remotely from Lisbon on a $70,000 salary, how do savings and burnout change in 12 months?',
  'With $15,000 in cash and $85,000 income, compare paying down debt fast, buying S&P 500 index funds, or funding a 6-month sabbatical.',
  'As a designer earning $110,000/year, compare learning AI product engineering, selling Figma systems, or joining an early startup over 24 months.',
  'If I drop hourly freelancing for a $2,500/month productized retainer with $3,000 runway, how does monthly income stabilize over 12 months?',
];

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
  let dataSourceReason = 'offline'; // 'live' | 'auth' | 'invite' | 'offline'
  let personalCard = null;
  let topicData = null;

  function classifyAuthErr(err) {
    const s = err && err.status;
    const m = String((err && err.message) || '');
    if (s === 401 || /\b401\b|auth_missing/i.test(m)) return 'auth';
    if (s === 403 || /\b403\b|invite/i.test(m)) return 'invite';
    return 'offline';
  }

  function sourceStatusText() {
    if (dataSource === 'live' || dataSourceReason === 'live') return 'Live Loka engine connected';
    if (dataSourceReason === 'auth') return 'Backend connected · Sign in required for live AI analysis (preview mode)';
    if (dataSourceReason === 'invite') return 'Backend connected · Invite code required for live AI analysis (preview mode)';
    return 'Offline preview · Ready to run';
  }

  // Loka Twin state (Step 1 modal -> To C card -> synced into Personal workbench)
  let twinAuthorized = false;
  let twinAuthModal = false;
  let twinAuthorizing = false;
  let twinAttached = false;
  let twinDrawerOpen = false;
  let panelOpen = true;
  let advancedOpen = false;
  let addingGroup = false;
  let shouldAnimateEntry = true;
  let shouldAnimateWb = false;
  let prevModeForSlide = mode;
  let surpriseTimer = null;
  let lastSurpriseIdx = -1;

  function stopSurpriseTyping() {
    if (surpriseTimer) {
      clearInterval(surpriseTimer);
      surpriseTimer = null;
    }
  }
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
    stopSurpriseTyping();
    currentPrompt = promptText.trim();
    if (!currentPrompt) return;
    twinDrawerOpen = false;
    panelOpen = true;
    advancedOpen = false;
    addingGroup = false;
    shouldAnimateWb = true;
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
          dataSourceReason = 'live';
        } else {
          personalCard = fallbackPersonalCard(currentPrompt);
          dataSource = 'schema';
          dataSourceReason = 'offline';
        }
      } catch (err) {
        personalCard = fallbackPersonalCard(currentPrompt);
        dataSource = 'schema';
        dataSourceReason = classifyAuthErr(err);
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
          dataSourceReason = 'live';
        } else {
          topicData = fallbackTopicAnalysis(currentPrompt);
          dataSource = 'schema';
          dataSourceReason = 'offline';
        }
      } catch (err) {
        topicData = fallbackTopicAnalysis(currentPrompt);
        dataSource = 'schema';
        dataSourceReason = classifyAuthErr(err);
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

    const animateEntry = shouldAnimateEntry;
    shouldAnimateEntry = false;
    const prevWasWorld = prevModeForSlide === 'economic';
    const targetSlideClass = isPers ? 'is-life' : 'is-world';
    const shouldSlideThumb = prevModeForSlide !== mode;
    prevModeForSlide = mode;

    homeEl.innerHTML = `
      <div class="mx-entry${animateEntry ? ' is-entering' : ''}">
        <div class="mx-hero-wrap">
          <span class="mx-doodle-sparks" aria-hidden="true">${DOODLE_SPARKS}</span>
          <h1 class="mx-title"><span class="mx-what">What</span> <em class="mx-if">if</em><span class="mx-dots" aria-hidden="true"><span class="mx-dot mx-d1">.</span><span class="mx-dot mx-d2">.</span><span class="mx-dot mx-d3">.</span></span><span class="mx-q">?</span></h1>
          <span class="mx-doodle-squiggle" aria-hidden="true">${DOODLE_SQUIGGLE}</span>
        </div>
        <div class="mx-mode-pills lg-tabs ${targetSlideClass}" role="radiogroup" aria-label="Simulation mode">
          <span class="mx-mode-thumb" aria-hidden="true"></span>
          <button type="button" role="radio" class="mx-mode-pill${isPers ? ' is-on' : ''}" data-mode="personal" aria-checked="${isPers}">My Life</button>
          <button type="button" role="radio" class="mx-mode-pill${!isPers ? ' is-on' : ''}" data-mode="economic" aria-checked="${!isPers}">The World</button>
        </div>

        <div class="mx-composer">
          <span class="mx-doodle-figure" aria-hidden="true">${isPers ? DOODLE_LIFE_FIGURE : DOODLE_WORLD_FIGURE}</span>
          <textarea id="mx-input" rows="2" placeholder="${placeholder}">${esc(currentPrompt)}</textarea>
          <div class="mx-comp-bar">
            <div class="mx-comp-left">
              ${isPers ? `
                <button type="button" class="mx-twin-chip${twinAttached ? ' is-on' : ''}" id="mx-twin-open">
                  <span class="mx-chip-bot">${CUTE_AGENT_AVATAR}</span>
                  <span>${twinAttached ? 'Loka Twin on' : 'Use Loka Twin'}</span>
                </button>
                <button type="button" class="mx-surprise-btn" id="mx-surprise" title="Pick a fun personal scenario">
                  <span class="mx-dice-ico">${iconSvg('dice')}</span>
                  <span>Surprise me</span>
                </button>` : ''}
            </div>
            <button type="button" class="mx-cta" id="mx-enter">Configure Sandbox <span class="mx-cta-arr">&rarr;</span></button>
          </div>
        </div>
        ${twinDrawer}

        <div class="mx-cards">
          ${deck.map((p, idx) => `
            <button type="button" class="mx-card" data-preset="${esc(p.prompt)}" data-pmode="${mode}" data-ico="${esc(p.ico)}" style="--ci:${idx}">
              <div class="mx-card-top">
                <span class="mx-card-ico">${iconSvg(p.ico)}</span>
                <span class="mx-card-go" aria-hidden="true">${iconSvg('arrowUpRight')}</span>
              </div>
              <span class="mx-card-title">${esc(p.title)}</span>
            </button>`).join('')}
        </div>
        <button type="button" class="mx-replay" id="mx-replay">
          <span>&#9654; Watch a live 100-agent replay</span>
          <span class="mx-doodle-ul" aria-hidden="true">${DOODLE_UNDERLINE}</span>
        </button>
      </div>
      ${authModal}`;

    const thumbEl = homeEl.querySelector('.mx-mode-thumb');
    if (thumbEl) {
      const targetX = isPers ? 0 : 100;
      if (shouldSlideThumb && !prefersReducedMotion()) {
        const startX = prevWasWorld ? 100 : 0;
        gsap.set(thumbEl, { xPercent: startX, scaleX: 1, scaleY: 1 });
        gsap.to(thumbEl, { xPercent: targetX, duration: 0.36, ease: 'power3.out' });
        gsap.to(thumbEl, {
          keyframes: [
            { scaleX: 1.15, scaleY: 0.90, duration: 0.14, ease: 'power2.out' },
            { scaleX: 1, scaleY: 1, duration: 0.24, ease: 'power3.out' },
          ],
        });
      } else {
        gsap.set(thumbEl, { xPercent: targetX, scaleX: 1, scaleY: 1 });
      }
    }

    const inp = homeEl.querySelector('#mx-input');
    const go = () => enterWorkbench(inp.value.trim() || deck[0].prompt, mode);
    homeEl.querySelector('#mx-enter').addEventListener('click', go);
    inp.addEventListener('input', () => {
      stopSurpriseTyping();
      currentPrompt = inp.value;
    });
    inp.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); go(); } });
    homeEl.querySelectorAll('[data-mode]').forEach((b) => b.addEventListener('click', () => {
      stopSurpriseTyping();
      currentPrompt = inp.value;
      const nextMode = b.dataset.mode;
      if (nextMode === mode) return;
      mode = nextMode;
      twinDrawerOpen = false;
      shouldAnimateEntry = true;
      onModeChange && onModeChange(mode);
      renderEntry();
    }));
    homeEl.querySelector('#mx-surprise')?.addEventListener('click', (e) => {
      const btn = e.currentTarget;
      const diceEl = btn.querySelector('.mx-dice-ico');
      if (diceEl) {
        diceEl.classList.remove('is-spin');
        void diceEl.offsetWidth;
        diceEl.classList.add('is-spin');
      }
      const figEl = homeEl.querySelector('.mx-doodle-figure');
      if (figEl) {
        figEl.classList.remove('is-cheer');
        void figEl.offsetWidth;
        figEl.classList.add('is-cheer');
        setTimeout(() => figEl.classList.remove('is-cheer'), 540);
      }
      let nextIdx = Math.floor(Math.random() * SURPRISE_PROMPTS.length);
      if (SURPRISE_PROMPTS.length > 1 && nextIdx === lastSurpriseIdx) {
        nextIdx = (nextIdx + 1) % SURPRISE_PROMPTS.length;
      }
      lastSurpriseIdx = nextIdx;
      const words = SURPRISE_PROMPTS[nextIdx].split(' ');
      stopSurpriseTyping();
      let cursor = 0;
      inp.value = '';
      currentPrompt = '';
      inp.focus();
      surpriseTimer = setInterval(() => {
        cursor = Math.min(words.length, cursor + 2);
        const partial = words.slice(0, cursor).join(' ');
        inp.value = partial;
        currentPrompt = partial;
        inp.scrollTop = inp.scrollHeight;
        if (cursor >= words.length) {
          stopSurpriseTyping();
        }
      }, 22);
    });
    homeEl.querySelector('#mx-twin-open')?.addEventListener('click', () => {
      stopSurpriseTyping();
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
    homeEl.querySelectorAll('.mx-card').forEach((card) => {
      card.addEventListener('click', () => enterWorkbench(card.dataset.preset, card.dataset.pmode));
    });
    homeEl.querySelector('#mx-replay').addEventListener('click', () => onWatchReplay && onWatchReplay());
  }

  function renderAnalyzing() {
    homeEl.innerHTML = `
      <div class="mx-loading">
        <div class="mx-spin"></div>
        <b>Building your simulation sandbox…</b>
        <p>${esc(currentPrompt)}</p>
        <span>${mode === 'personal' ? 'Mapping variables, paths & outcomes' : 'Mapping core institutions & stakeholder groups'}</span>
      </div>`;
  }

  function renderAuthModal() {
    if (!twinAuthModal) return '';
    return `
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
      </div>`;
  }

  function bindAuthModalEvents(onAfterConnect) {
    homeEl.querySelector('#mx-auth-cancel')?.addEventListener('click', () => {
      twinAuthModal = false;
      twinAuthorizing = false;
      render();
    });
    homeEl.querySelector('#mx-auth-scrim')?.addEventListener('click', (e) => {
      if (e.target.id === 'mx-auth-scrim') {
        twinAuthModal = false;
        twinAuthorizing = false;
        render();
      }
    });
    homeEl.querySelector('#mx-auth-confirm')?.addEventListener('click', () => {
      if (twinAuthorizing) return;
      twinAuthorizing = true;
      render();
      setTimeout(() => {
        twinAuthorizing = false;
        twinAuthModal = false;
        twinAuthorized = true;
        onAfterConnect();
      }, 480);
    });
  }

  function buildForkSvg(count, totalCols) {
    const paths = [];
    for (let i = 0; i < count; i += 1) {
      const x = (((i + 0.5) / totalCols) * 600).toFixed(1);
      const d = `M300 0 C300 24 ${x} 22 ${x} 46`;
      paths.push(`<path d="${d}" fill="none" stroke="#cbd5e1" stroke-width="1.5"/>`);
      paths.push(`<path class="sb2-flow-pulse" d="${d}" fill="none" stroke="#2563eb" stroke-opacity="0.58" stroke-width="1.8" stroke-linecap="round" stroke-dasharray="14 88" style="animation-delay:${(i * 0.35).toFixed(2)}s"/>`);
      paths.push(`<circle cx="${x}" cy="46" r="2.6" fill="#2563eb"/>`);
    }
    return `<svg class="sb2-fork-svg" viewBox="0 0 600 48" preserveAspectRatio="none" aria-hidden="true">${paths.join('')}</svg>`;
  }

  function buildWorldFlowSvg(topCount, bottomCount) {
    const up = [];
    for (let i = 0; i < topCount; i += 1) {
      const x = (((i + 0.5) / Math.max(1, topCount)) * 600).toFixed(1);
      const d = `M${x} 0 C${x} 16 300 10 300 22`;
      up.push(`<path d="${d}" fill="none" stroke="#cbd5e1" stroke-width="1.35"/>`);
      up.push(`<path class="sb2-flow-pulse" d="${d}" fill="none" stroke="#2563eb" stroke-opacity="0.48" stroke-width="1.6" stroke-linecap="round" stroke-dasharray="14 88" style="animation-delay:${(i * 0.3).toFixed(2)}s"/>`);
    }
    const down = [];
    for (let j = 0; j < bottomCount; j += 1) {
      const x = (((j + 0.5) / Math.max(1, bottomCount)) * 600).toFixed(1);
      const d = `M300 22 C300 34 ${x} 28 ${x} 44`;
      down.push(`<path d="${d}" fill="none" stroke="#cbd5e1" stroke-width="1.35"/>`);
      down.push(`<path class="sb2-flow-pulse" d="${d}" fill="none" stroke="#2563eb" stroke-opacity="0.48" stroke-width="1.6" stroke-linecap="round" stroke-dasharray="14 88" style="animation-delay:${(0.2 + j * 0.25).toFixed(2)}s"/>`);
      down.push(`<circle cx="${x}" cy="43" r="2.3" fill="#94a3b8"/>`);
    }
    return `<svg class="sb2-flow-svg" viewBox="0 0 600 46" preserveAspectRatio="none" aria-hidden="true">${up.join('')}${down.join('')}<circle cx="300" cy="22" r="3.2" fill="#2563eb"/></svg>`;
  }

  function renderPersonalWorkbench() {
    const c = personalCard;
    const animateWb = shouldAnimateWb;
    shouldAnimateWb = false;
    const activeEngine = c.template === 'experiment' ? 'experiment'
      : c.template === 'survey' ? 'survey'
        : c.template === 'sandbox' ? 'sandbox' : 'personal';
    const horizonText = c.horizon_years
      ? `${c.horizon_years} ${c.horizon_years === 1 ? 'year' : 'years'}`
      : (c.comparison_months ? `${c.comparison_months} months` : 'Custom horizon');
    const totalCols = c.options.length < 4 ? c.options.length + 1 : c.options.length;
    const dockMeta = c.variants.length
      ? `${c.sim.agents} agents · ${c.sim.rounds} rounds · ${c.variants.length} what-if`
      : `${c.sim.agents} agents · ${c.sim.rounds} rounds`;
    const renderSimSlider = (k) => {
      const b = PERSONAL_SIM_BOUNDS[k];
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
    };

    homeEl.innerHTML = `
      <div class="sb2-shell">
        <header class="sb2-top">
          <button type="button" class="mx-back" id="sb2-back">&larr; What if...?</button>
          <div class="sb2-title" title="${esc(currentPrompt)}">${esc(currentPrompt)}</div>
          <div class="sb2-top-r">
            <span class="sb2-scope" id="sb2-scope">My Life &middot; ${esc(horizonText)}</span>
            <button type="button" class="sb2-panel-toggle${panelOpen ? ' is-on' : ''}" id="sb2-toggle-panel" aria-expanded="${panelOpen}">
              ${iconSvg('sliders')}
              <span>${panelOpen ? 'Hide controls' : 'Controls'}</span>
            </button>
          </div>
        </header>

        <div class="sb2-workspace${panelOpen ? '' : ' is-solo'}">
          <main class="sb2-stage">
            <div class="sb2-canvas sb2-canvas-pers${animateWb ? ' is-entering' : ''}">
              <!-- Protagonist + inline variables -->
              <section class="sb2-protag">
                <div class="sb2-protag-head">
                  <div class="sb2-who">
                    <div class="sb2-ava${twinAttached ? ' is-twin' : ''}">
                      ${twinAttached ? CUTE_AGENT_AVATAR : iconSvg('user')}
                    </div>
                    <div class="sb2-who-txt">
                      <div class="sb2-who-row">
                        <b>${twinAttached ? esc(twinProfile.name) : 'You'}</b>
                        ${twinAttached ? `<span class="sb2-twin-badge">${twinProfile.similarity}% match &middot; ${twinProfile.entries.toLocaleString()} entries</span>` : ''}
                      </div>
                      <span>${twinAttached ? 'Synced behavioral profile active in this scenario' : 'Adjust starting numbers directly or attach your Twin'}</span>
                    </div>
                  </div>
                  <button type="button" class="sb2-twin-btn${twinAttached ? ' is-on' : ''}" id="sb2-twin-switch">
                    ${twinAttached ? 'Use baseline' : 'Switch to Twin'}
                  </button>
                </div>

                ${c.inputs.length ? `
                  <div class="sb2-pills">
                    ${c.inputs.map((inp, idx) => {
                      const unitTxt = fmtUnit(inp.unit, c.currency);
                      return `
                      <label class="sb2-num-pill">
                        <span class="sb2-pill-lbl">${esc(inp.label)}</span>
                        <span class="sb2-pill-val">
                          <input type="number" step="any" data-inidx="${idx}" value="${inp.value == null ? '' : esc(String(inp.value))}" placeholder="auto" aria-label="${esc(inp.label)}">
                          ${unitTxt ? `<i>${esc(unitTxt)}</i>` : ''}
                        </span>
                      </label>`;
                    }).join('')}
                  </div>` : ''}
              </section>

              <!-- Fork arcs -->
              <div class="sb2-fork-wrap">
                ${buildForkSvg(c.options.length, totalCols)}
              </div>

              <!-- Branch cards -->
              <section class="sb2-paths" style="--cols:${totalCols}">
                ${c.options.map((o, i) => `
                  <div class="sb2-path-card">
                    <div class="sb2-path-top">
                      <span class="sb2-path-tag">Path ${i + 1}</span>
                      ${c.options.length > 2 ? `<button type="button" class="sb2-x" data-delopt="${i}" aria-label="Remove path">&times;</button>` : ''}
                    </div>
                    <textarea rows="2" class="sb2-path-edit" data-optidx="${i}" placeholder="Describe path ${i + 1}…">${esc(o.label)}</textarea>
                  </div>`).join('')}
                ${c.options.length < 4 ? `
                  <button type="button" class="sb2-add-card" id="sb2-add-opt">
                    <span>+ Add path</span>
                    <em>Compare up to 4 outcomes</em>
                  </button>` : ''}
              </section>
            </div>

            <div class="sb2-dock-spacer"></div>
            <div class="sb2-dock">
              <span class="sb2-dock-meta" id="sb2-dock-meta">${esc(dockMeta)}</span>
              <span class="sb2-dock-sep"></span>
              <button type="button" class="mx-cta sb2-run" id="sb2-run">Run Simulation <span class="mx-cta-arr">&rarr;</span></button>
            </div>
          </main>

          ${panelOpen ? `
            <aside class="sb2-panel" aria-label="Simulation controls">
              <div class="sb2-p-head">
                <div>
                  <h3>Controls</h3>
                  <p>Adjust priorities &amp; scale</p>
                </div>
                <button type="button" class="mx-td-x" id="sb2-panel-close" aria-label="Collapse controls">&times;</button>
              </div>

              <div class="sb2-p-body">
                <div class="sb2-dr-sec">
                  <span class="sb2-dr-k">Horizon &amp; Currency</span>
                  <div class="sb2-dr-split">
                    <label class="sb2-dr-field">
                      <span>Duration</span>
                      <div class="sb2-dr-in">
                        <input type="number" min="1" max="30" id="sb2-horizon" value="${c.horizon_years ?? ''}" placeholder="${c.comparison_months ? `${c.comparison_months}m` : 'auto'}">
                        <i>${c.comparison_months && !c.horizon_years ? 'mo' : 'yrs'}</i>
                      </div>
                    </label>
                    <label class="sb2-dr-field">
                      <span>Currency</span>
                      <div class="sb2-dr-in">
                        <input type="text" maxlength="6" id="sb2-cur" value="${esc(c.currency || 'USD')}">
                      </div>
                    </label>
                  </div>
                </div>

                <div class="sb2-dr-sec">
                  <span class="sb2-dr-k">What Matters Most</span>
                  <div class="sb2-dims">
                    ${c.dimensions.map((d, i) => `
                      <div class="sb2-dim-row">
                        <div>
                          <b>${esc(d.label)}</b>
                          <button type="button" class="sb2-dir" data-dimdir="${i}">${d.better === 'lower' ? '&darr; lower is better' : '&uarr; higher is better'}</button>
                        </div>
                        <div class="sb2-wbar" aria-label="Weight">
                          ${[1, 2, 3, 4, 5].map((w) => `<button type="button" class="sb2-wdot${w <= (d.weight || 3) ? ' is-on' : ''}" data-dimw="${i}:${w}">${w}</button>`).join('')}
                        </div>
                      </div>`).join('')}
                  </div>
                </div>

                <div class="sb2-dr-sec">
                  <span class="sb2-dr-k">Simulation Scale</span>
                  <div class="mx-sliders">
                    ${['agents', 'rounds'].map(renderSimSlider).join('')}
                  </div>
                </div>

                <div class="sb2-adv">
                  <button type="button" class="sb2-adv-toggle${advancedOpen ? ' is-on' : ''}" id="sb2-adv-toggle" aria-expanded="${advancedOpen}">
                    <span>Advanced</span>
                    <span class="sb2-adv-meta">Engine &middot; What-If &middot; Depth</span>
                    <i class="sb2-adv-caret" aria-hidden="true">&#9662;</i>
                  </button>
                  ${advancedOpen ? `
                    <div class="sb2-adv-body">
                      <div class="sb2-dr-sec">
                        <span class="sb2-dr-k">Simulation Engine</span>
                        <div class="sb2-epills">
                          ${ENGINE_MODES.map((m) => `
                            <button type="button" class="sb2-epill${m.id === activeEngine ? ' is-on' : ''}" data-eng="${m.id}" title="${esc(m.hint)}">${esc(m.label)}</button>`).join('')}
                        </div>
                        ${c.router_meta?.reason ? `<p class="sb2-dr-note">${esc(c.router_meta.reason)}</p>` : ''}
                      </div>

                      <div class="sb2-dr-sec">
                        <span class="sb2-dr-k">What-If Sensitivity</span>
                        <div class="sb2-vars">
                          ${c.variants.map((v, i) => {
                            const desc = Object.entries(v.change || {}).map(([k, val]) => `${k} → ${val}`).join(', ');
                            return `
                            <div class="sb2-var-row">
                              <div><b>${esc(v.label || v.key)}</b><span>${esc(desc)}</span></div>
                              <button type="button" class="sb2-x" data-delvar="${i}" aria-label="Remove">&times;</button>
                            </div>`;
                          }).join('')}
                          ${c.inputs.length ? `
                            <div class="sb2-var-add">
                              <select id="sb2-var-in">${c.inputs.map((inp) => `<option value="${esc(inp.id)}">${esc(inp.label)}</option>`).join('')}</select>
                              <input type="number" step="any" id="sb2-var-val" placeholder="new value">
                              <button type="button" id="sb2-var-btn">+ Add</button>
                            </div>` : ''}
                        </div>
                      </div>

                      <div class="sb2-dr-sec">
                        <span class="sb2-dr-k">Extra Scale</span>
                        <div class="mx-sliders">
                          ${['storylines', 'models'].map(renderSimSlider).join('')}
                        </div>
                      </div>
                    </div>` : ''}
                </div>
              </div>

              <div class="sb2-p-foot">
                <span>${esc(sourceStatusText())}</span>
              </div>
            </aside>` : ''}
        </div>
      </div>
      ${renderAuthModal()}`;

    homeEl.querySelector('#sb2-back').addEventListener('click', () => {
      advancedOpen = false;
      shouldAnimateEntry = true;
      step = 'entry';
      render();
    });
    homeEl.querySelector('#sb2-twin-switch')?.addEventListener('click', () => {
      if (!twinAttached && !twinAuthorized) {
        twinAuthModal = true;
        render();
        return;
      }
      twinAttached = !twinAttached;
      renderPersonalWorkbench();
    });
    bindAuthModalEvents(() => {
      twinAttached = true;
      render();
    });

    homeEl.querySelectorAll('[data-inidx]').forEach((el) => el.addEventListener('input', () => {
      const idx = Number(el.dataset.inidx);
      c.inputs[idx].value = el.value === '' ? null : Number(el.value);
      c.inputs[idx].stated = el.value !== '';
    }));
    homeEl.querySelectorAll('[data-optidx]').forEach((el) => el.addEventListener('input', () => {
      c.options[Number(el.dataset.optidx)].label = el.value;
    }));
    homeEl.querySelectorAll('[data-delopt]').forEach((b) => b.addEventListener('click', () => {
      c.options.splice(Number(b.dataset.delopt), 1);
      renderPersonalWorkbench();
    }));
    homeEl.querySelector('#sb2-add-opt')?.addEventListener('click', () => {
      c.options.push({ id: `o${c.options.length + 1}`, label: '' });
      renderPersonalWorkbench();
      const edits = homeEl.querySelectorAll('[data-optidx]');
      edits[edits.length - 1]?.focus();
    });

    homeEl.querySelector('#sb2-toggle-panel').addEventListener('click', () => {
      panelOpen = !panelOpen;
      renderPersonalWorkbench();
    });
    homeEl.querySelector('#sb2-panel-close')?.addEventListener('click', () => {
      panelOpen = false;
      renderPersonalWorkbench();
    });
    homeEl.querySelector('#sb2-adv-toggle')?.addEventListener('click', () => {
      advancedOpen = !advancedOpen;
      renderPersonalWorkbench();
    });

    homeEl.querySelectorAll('[data-eng]').forEach((b) => b.addEventListener('click', () => {
      const nextEng = b.dataset.eng;
      c.template = nextEng === 'personal' ? 'generic' : nextEng;
      c.router_meta = { ...(c.router_meta || {}), mode: nextEng };
      renderPersonalWorkbench();
      if (dataSource === 'live') {
        analyzePersonal(currentPrompt, { force_mode: nextEng }).then((res) => {
          if (res && res.kind !== 'safety' && step === 'workbench' && mode === 'personal') {
            personalCard = {
              ...res,
              options: res.options || [],
              inputs: res.inputs || [],
              dimensions: res.dimensions || [],
              variants: res.variants || [],
              sim: { ...c.sim, ...(res.sim || {}) },
            };
            renderPersonalWorkbench();
          }
        }).catch(() => {});
      }
    }));
    homeEl.querySelector('#sb2-horizon')?.addEventListener('input', (e) => {
      c.horizon_years = e.target.value === '' ? null : Number(e.target.value);
      const nextHorizon = c.horizon_years
        ? `${c.horizon_years} ${c.horizon_years === 1 ? 'year' : 'years'}`
        : (c.comparison_months ? `${c.comparison_months} months` : 'Custom horizon');
      const scopeEl = homeEl.querySelector('#sb2-scope');
      if (scopeEl) scopeEl.textContent = `My Life · ${nextHorizon}`;
    });
    homeEl.querySelector('#sb2-cur')?.addEventListener('input', (e) => {
      c.currency = e.target.value.trim().toUpperCase() || 'USD';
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
    homeEl.querySelector('#sb2-var-btn')?.addEventListener('click', () => {
      const k = homeEl.querySelector('#sb2-var-in').value;
      const valStr = homeEl.querySelector('#sb2-var-val').value;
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
      const metaEl = homeEl.querySelector('#sb2-dock-meta');
      if (metaEl) {
        metaEl.textContent = c.variants.length
          ? `${c.sim.agents} agents · ${c.sim.rounds} rounds · ${c.variants.length} what-if`
          : `${c.sim.agents} agents · ${c.sim.rounds} rounds`;
      }
    }));

    homeEl.querySelector('#sb2-run').addEventListener('click', () => {
      onRunRealBackend && onRunRealBackend(currentPrompt, { simKind: 'personal', personalCard: c, twinAttached, twinProfile });
    });
  }

  function renderEconomicWorkbench() {
    const t = topicData;
    const cfg = t.config;
    const animateWb = shouldAnimateWb;
    shouldAnimateWb = false;
    const scopeParts = ['The World', ...(t.countries.length ? [t.countries.join(' · ')] : []), cfg.time_horizon];
    const bottomSlots = Math.min(4, Math.max(1, t.axes.length));
    const modelsMeta = cfg.models.map((m) => m.toUpperCase()).join(' · ');

    homeEl.innerHTML = `
      <div class="sb2-shell">
        <header class="sb2-top">
          <button type="button" class="mx-back" id="sb2-back">&larr; What if...?</button>
          <div class="sb2-title" title="${esc(currentPrompt)}">${esc(currentPrompt)}</div>
          <div class="sb2-top-r">
            <span class="sb2-scope" id="sb2-scope">${esc(scopeParts.join(' · '))}</span>
            <button type="button" class="sb2-panel-toggle${panelOpen ? ' is-on' : ''}" id="sb2-toggle-panel" aria-expanded="${panelOpen}">
              ${iconSvg('sliders')}
              <span>${panelOpen ? 'Hide controls' : 'Controls'}</span>
            </button>
          </div>
        </header>

        <div class="sb2-workspace${panelOpen ? '' : ' is-solo'}">
          <main class="sb2-stage">
            <div class="sb2-canvas sb2-canvas-world${animateWb ? ' is-entering' : ''}">
              <!-- Tier 1: Core Institutions -->
              <div class="sb2-tier">
                <div class="sb2-tier-head">
                  <span>Core Institutions</span>
                  <em>${t.structure.length}</em>
                </div>
                <div class="sb2-inst-grid">
                  ${t.structure.map((org, i) => `
                    <div class="sb2-inst-card">
                      <span class="sb2-node-ico">${iconSvg('building')}</span>
                      <div class="sb2-node-body">
                        <b>${esc(org.name)}</b>
                        <span>${esc(org.role || org.mandate || '')}</span>
                      </div>
                      ${t.structure.length > 1 ? `<button type="button" class="sb2-x" data-delorg="${i}" aria-label="Remove institution">&times;</button>` : ''}
                    </div>`).join('')}
                </div>
              </div>

              <!-- Flow Arcs -->
              <div class="sb2-flow-wrap">
                ${buildWorldFlowSvg(t.structure.length, bottomSlots)}
              </div>

              <!-- Tier 2: Stakeholder Groups -->
              <div class="sb2-tier">
                <div class="sb2-tier-head">
                  <span>Stakeholder Groups</span>
                  <div class="sb2-tier-acts">
                    ${addingGroup ? `
                      <div class="sb2-add-inline-chip">
                        <input type="text" id="sb2-new-ax" placeholder="Name a stakeholder group…">
                        <button type="button" id="sb2-confirm-ax">Add</button>
                      </div>` : `
                      <button type="button" class="sb2-add-mini" id="sb2-start-ax">+ Add group</button>`}
                    <em>${t.axes.length}</em>
                  </div>
                </div>
                <div class="sb2-group-grid">
                  ${t.axes.map((ax, i) => {
                    const owner = (t.axis_owners && t.axis_owners[i]) || '';
                    return `
                    <div class="sb2-group-card">
                      <span class="sb2-node-ico is-soft">${iconSvg('users')}</span>
                      <div class="sb2-node-body">
                        <b>${esc(ax)}</b>
                        <span>${owner ? `Influenced by ${esc(owner)}` : 'Independent market group'}</span>
                      </div>
                      ${t.axes.length > 1 ? `<button type="button" class="sb2-x" data-delax="${i}" aria-label="Remove group">&times;</button>` : ''}
                    </div>`;
                  }).join('')}
                </div>
              </div>
            </div>

            <div class="sb2-dock-spacer"></div>
            <div class="sb2-dock">
              <span class="sb2-dock-meta" id="sb2-dock-meta">${cfg.agents} agents &middot; ${cfg.rounds} rounds &middot; ${esc(cfg.time_horizon)}</span>
              <span class="sb2-dock-sep"></span>
              <button type="button" class="mx-cta sb2-run" id="sb2-run">Run Simulation <span class="mx-cta-arr">&rarr;</span></button>
            </div>
          </main>

          ${panelOpen ? `
            <aside class="sb2-panel" aria-label="Simulation controls">
              <div class="sb2-p-head">
                <div>
                  <h3>Controls</h3>
                  <p>Institutions, horizon &amp; scale</p>
                </div>
                <button type="button" class="mx-td-x" id="sb2-panel-close" aria-label="Collapse controls">&times;</button>
              </div>

              <div class="sb2-p-body">
                <div class="sb2-dr-sec">
                  <span class="sb2-dr-k">Add Institution</span>
                  <div class="sb2-var-add">
                    <input type="text" id="sb2-new-org" placeholder="e.g. City Transit Authority…" style="flex:1;width:auto;">
                    <button type="button" id="sb2-add-org">+ Add</button>
                  </div>
                </div>

                <div class="sb2-dr-sec">
                  <span class="sb2-dr-k">Time Horizon</span>
                  <div class="sb2-seg">
                    ${['30d', '6m', '12m', '5y'].map((h) => `<button type="button" class="${cfg.time_horizon === h ? 'is-on' : ''}" data-ehor="${h}">${h}</button>`).join('')}
                  </div>
                </div>

                <div class="sb2-dr-sec">
                  <span class="sb2-dr-k">Scenario Mode</span>
                  <div class="sb2-seg">
                    <button type="button" class="${cfg.mode === 'dual' ? 'is-on' : ''}" data-emode="dual">Dual (2)</button>
                    <button type="button" class="${cfg.mode === 'triple' ? 'is-on' : ''}" data-emode="triple">Triple (3)</button>
                  </div>
                </div>

                <div class="sb2-dr-sec">
                  <span class="sb2-dr-k">Simulation Scale</span>
                  <div class="mx-sliders">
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
                </div>

                <div class="sb2-adv">
                  <button type="button" class="sb2-adv-toggle${advancedOpen ? ' is-on' : ''}" id="sb2-adv-toggle" aria-expanded="${advancedOpen}">
                    <span>Advanced</span>
                    <span class="sb2-adv-meta">${esc(modelsMeta)}</span>
                    <i class="sb2-adv-caret" aria-hidden="true">&#9662;</i>
                  </button>
                  ${advancedOpen ? `
                    <div class="sb2-adv-body">
                      <div class="sb2-dr-sec">
                        <span class="sb2-dr-k">Economic Models</span>
                        <div class="sb2-checks">
                          ${ECON_MODELS.map((m) => {
                            const on = cfg.models.includes(m.id);
                            return `<button type="button" class="mx-path${on ? ' is-on' : ''}" data-emod="${m.id}"><span class="mx-check">${on ? '✓' : ''}</span><span>${esc(m.label)}</span></button>`;
                          }).join('')}
                        </div>
                      </div>
                    </div>` : ''}
                </div>
              </div>

              <div class="sb2-p-foot">
                <span>${esc(sourceStatusText())}</span>
              </div>
            </aside>` : ''}
        </div>
      </div>`;

    homeEl.querySelector('#sb2-back').addEventListener('click', () => {
      advancedOpen = false;
      addingGroup = false;
      shouldAnimateEntry = true;
      step = 'entry';
      render();
    });
    homeEl.querySelectorAll('[data-delorg]').forEach((b) => b.addEventListener('click', () => {
      t.structure.splice(Number(b.dataset.delorg), 1);
      renderEconomicWorkbench();
    }));
    homeEl.querySelectorAll('[data-delax]').forEach((b) => b.addEventListener('click', () => {
      const i = Number(b.dataset.delax);
      t.axes.splice(i, 1);
      if (t.axis_owners) t.axis_owners.splice(i, 1);
      renderEconomicWorkbench();
    }));
    homeEl.querySelector('#sb2-start-ax')?.addEventListener('click', () => {
      addingGroup = true;
      renderEconomicWorkbench();
      homeEl.querySelector('#sb2-new-ax')?.focus();
    });
    const commitGroup = () => {
      const inp = homeEl.querySelector('#sb2-new-ax');
      const v = inp ? inp.value.trim() : '';
      addingGroup = false;
      if (v) {
        t.axes.push(v);
        t.axis_owners.push('');
      }
      renderEconomicWorkbench();
    };
    homeEl.querySelector('#sb2-confirm-ax')?.addEventListener('click', commitGroup);
    homeEl.querySelector('#sb2-new-ax')?.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') { e.preventDefault(); commitGroup(); }
      if (e.key === 'Escape') { addingGroup = false; renderEconomicWorkbench(); }
    });

    homeEl.querySelector('#sb2-toggle-panel').addEventListener('click', () => {
      panelOpen = !panelOpen;
      renderEconomicWorkbench();
    });
    homeEl.querySelector('#sb2-panel-close')?.addEventListener('click', () => {
      panelOpen = false;
      renderEconomicWorkbench();
    });
    homeEl.querySelector('#sb2-adv-toggle')?.addEventListener('click', () => {
      advancedOpen = !advancedOpen;
      renderEconomicWorkbench();
    });

    const addOrg = () => {
      const inp = homeEl.querySelector('#sb2-new-org');
      const v = inp ? inp.value.trim() : '';
      if (!v) return;
      t.structure.push({ name: v, role: 'Added core institution', units: [] });
      renderEconomicWorkbench();
    };
    homeEl.querySelector('#sb2-add-org')?.addEventListener('click', addOrg);
    homeEl.querySelector('#sb2-new-org')?.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') { e.preventDefault(); addOrg(); }
    });
    homeEl.querySelectorAll('[data-ehor]').forEach((b) => b.addEventListener('click', () => {
      cfg.time_horizon = b.dataset.ehor;
      t.time_horizon = b.dataset.ehor;
      renderEconomicWorkbench();
    }));
    homeEl.querySelectorAll('[data-emode]').forEach((b) => b.addEventListener('click', () => {
      cfg.mode = b.dataset.emode;
      renderEconomicWorkbench();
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
      const metaEl = homeEl.querySelector('#sb2-dock-meta');
      if (metaEl) metaEl.textContent = `${cfg.agents} agents · ${cfg.rounds} rounds · ${cfg.time_horizon}`;
    }));

    homeEl.querySelector('#sb2-run').addEventListener('click', () => {
      onRunRealBackend && onRunRealBackend(currentPrompt, { simKind: 'economic', topicData: t });
    });
  }

  function render() {
    if (shellEl && step !== prevStep) {
      shellEl.classList.toggle('st-collapsed', step === 'entry' || step === 'analyzing' || step === 'workbench');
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
      stopSurpriseTyping();
      if (shellEl) shellEl.classList.remove('st-collapsed');
    },
  };
}

export const SANDBOX_CSS = `
  .st-home{
    position:relative;
    overflow-x:hidden;
    background:#f6f7f9 !important;
    padding:22px 2.5vw 32px !important;
    align-items:stretch !important;
    font-family:'Inter',system-ui,-apple-system,sans-serif !important;
  }

  /* STEP 1: CRISP ENTRY MOTION & HAND-DRAWN DOODLES */
  .mx-entry{position:relative; z-index:1; max-width:760px; width:100%; margin:clamp(28px,7.5vh,84px) auto 0; display:flex; flex-direction:column; align-items:center; text-align:center;}
  .mx-entry.is-entering .mx-hero-wrap{animation:mx-rise .42s cubic-bezier(.16,1,.3,1) both;}
  .mx-entry.is-entering .mx-mode-pills{animation:mx-rise .42s cubic-bezier(.16,1,.3,1) .06s both;}
  .mx-entry.is-entering .mx-composer{animation:mx-rise .46s cubic-bezier(.16,1,.3,1) .11s both;}
  .mx-entry.is-entering .mx-card{animation:mx-rise .44s cubic-bezier(.16,1,.3,1) calc(.16s + var(--ci, 0) * .05s) both;}
  .mx-entry.is-entering .mx-replay{animation:mx-rise .42s cubic-bezier(.16,1,.3,1) .30s both;}
  @keyframes mx-rise{from{opacity:0; transform:translate3d(0,12px,0);} to{opacity:1; transform:translate3d(0,0,0);}}

  .mx-hero-wrap{position:relative; display:inline-flex; flex-direction:column; align-items:center;}
  .mx-title{
    font-family:'Fraunces','Source Serif 4',Georgia,serif;
    font-variation-settings:'opsz' 144, 'SOFT' 100, 'WONK' 1;
    font-weight:800; font-size:clamp(3.9rem,7vw,5.5rem);
    line-height:1.02; letter-spacing:-.035em; color:#141d38;
    margin:0; user-select:none;
  }
  .mx-title *{font-family:inherit !important; font-variation-settings:inherit;}
  .mx-what{color:#141d38;}
  .mx-if{
    font-style:italic; font-weight:700; color:#d97757;
    display:inline-block; padding-right:2px;
    transition:transform .24s cubic-bezier(.16,1,.3,1);
  }
  .mx-hero-wrap:hover .mx-if{transform:translateY(-2px) rotate(-1.5deg);}
  .mx-dots{display:inline-flex; margin-left:1px; color:#d97757; font-style:italic;}
  .mx-dot{display:inline-block; animation:mx-dot-pulse 3.2s ease-in-out infinite;}
  .mx-d1{animation-delay:0s;}
  .mx-d2{animation-delay:.18s;}
  .mx-d3{animation-delay:.36s;}
  @keyframes mx-dot-pulse{0%,60%,100%{opacity:1; transform:translateY(0);} 30%{opacity:.45; transform:translateY(-3px);}}
  .mx-q{display:inline-block; font-style:italic; color:#d97757; transform:rotate(-4deg); margin-left:2px; transition:transform .26s cubic-bezier(.16,1,.3,1);}
  .mx-hero-wrap:hover .mx-q{transform:rotate(6deg) translateY(-3px);}

  .mx-doodle-sparks{
    position:absolute; top:-12px; right:-28px; width:28px; height:28px; pointer-events:none;
    transform-origin:bottom left; transition:transform .26s cubic-bezier(.16,1,.3,1);
  }
  .mx-doodle-sparks svg{width:100%; height:100%; display:block;}
  .mx-hero-wrap:hover .mx-doodle-sparks{transform:scale(1.12) rotate(8deg);}
  .mx-entry.is-entering .mx-doodle-sparks{animation:mx-spark-pop .4s cubic-bezier(.16,1,.3,1) .2s both;}
  @keyframes mx-spark-pop{from{opacity:0; transform:scale(.6) rotate(-12deg);} to{opacity:1; transform:scale(1) rotate(0);}}

  .mx-doodle-squiggle{
    width:154px; height:18px; margin-top:2px; transform:translateX(36px) rotate(-1.5deg);
    pointer-events:none; display:block;
  }
  .mx-doodle-squiggle svg{width:100%; height:100%; display:block;}
  .mx-draw-stroke{stroke-dasharray:240; stroke-dashoffset:0;}
  .mx-entry.is-entering .mx-draw-stroke{animation:mx-draw .56s cubic-bezier(.16,1,.3,1) .14s both;}
  .mx-entry.is-entering .mx-draw-stroke.is-sec{animation-delay:.26s;}
  @keyframes mx-draw{from{stroke-dashoffset:240;} to{stroke-dashoffset:0;}}

  /* SOLID SLIDING MODE PILL SWITCH */
  .mx-mode-pills{
    position:relative; display:grid; grid-template-columns:1fr 1fr; min-width:214px;
    padding:3px; border-radius:999px; margin-top:22px;
    background:rgba(15,23,42,.055);
  }
  .mx-mode-thumb{
    position:absolute; top:3px; bottom:3px; left:3px; width:calc(50% - 3px);
    border-radius:999px; z-index:0; pointer-events:none; will-change:transform;
    background:#fff;
    box-shadow:0 2px 8px rgba(15,23,42,.08);
  }
  .mx-mode-pill{position:relative; z-index:1; border:0; background:transparent; padding:7px 18px; border-radius:999px; font:inherit; font-size:.82rem; font-weight:500; color:#64748b; cursor:pointer; transition:color .18s;}
  .mx-mode-pill:hover{color:#0F172A;}
  .mx-mode-pill.is-on{color:#0F172A; font-weight:600;}

  /* SOLID COMPOSER + EDITORIAL LINE FIGURE */
  .mx-composer{
    position:relative;
    width:100%; max-width:680px; margin-top:24px; border-radius:20px; padding:18px 20px 14px;
    background:#fff;
    border:1px solid rgba(15,23,42,.09);
    box-shadow:0 8px 30px rgba(15,23,42,.04);
    transition:border-color .18s, box-shadow .18s;
  }
  .mx-doodle-figure{
    position:absolute; top:-54px; right:24px; width:64px; height:58px;
    pointer-events:none; transform-origin:bottom center;
    transition:transform .28s cubic-bezier(.16,1,.3,1);
  }
  .mx-doodle-figure svg{width:100%; height:100%; display:block;}
  .mx-fig-wave{transform-box:fill-box; transform-origin:bottom left; transition:transform .28s cubic-bezier(.16,1,.3,1);}
  .mx-composer:focus-within .mx-doodle-figure{transform:translateY(-2px) rotate(-3deg);}
  .mx-composer:focus-within .mx-fig-wave{transform:rotate(7deg);}
  .mx-doodle-figure.is-cheer{animation:mx-fig-cheer .52s cubic-bezier(.16,1,.3,1);}
  @keyframes mx-fig-cheer{
    0%{transform:translateY(0) rotate(0deg);}
    38%{transform:translateY(-8px) rotate(4deg);}
    100%{transform:translateY(0) rotate(0deg);}
  }
  .mx-composer:focus-within{
    border-color:rgba(15,23,42,.28);
    box-shadow:0 12px 36px rgba(15,23,42,.07);
  }
  .mx-composer textarea{width:100%; border:0; outline:none; resize:none; background:transparent; font:inherit; font-size:.98rem; line-height:1.55; color:#0F172A;}
  .mx-composer textarea::placeholder{color:#94a3b8;}
  .mx-comp-bar{display:flex; justify-content:space-between; align-items:center; gap:12px; margin-top:10px; flex-wrap:wrap;}
  .mx-comp-left{display:flex; align-items:center; gap:8px; flex-wrap:wrap;}

  /* CUTE ROBOT BLINK + CLEAN CHIPS */
  .mx-bot-eyes{transform-box:fill-box; transform-origin:center; animation:mx-blink 4.6s ease-in-out infinite;}
  .mx-bot-ant{transform-box:fill-box; transform-origin:bottom center; transition:transform .24s cubic-bezier(.16,1,.3,1);}
  @keyframes mx-blink{0%,91%,100%{transform:scaleY(1);} 94%{transform:scaleY(.12);} 97%{transform:scaleY(1);}}

  .mx-twin-chip{
    display:inline-flex; align-items:center; gap:7px;
    border:1px solid rgba(15,23,42,.10);
    background:#f6f7f9;
    color:#475569; font:inherit; font-size:.76rem; font-weight:500;
    padding:4px 12px 4px 5px; border-radius:999px; cursor:pointer;
    transition:border-color .16s, background .16s, color .16s, transform .18s cubic-bezier(.16,1,.3,1);
  }
  .mx-twin-chip:hover{color:#0F172A; background:#fff; border-color:rgba(15,23,42,.22); transform:translateY(-1px);}
  .mx-twin-chip:active{transform:scale(.97);}
  .mx-twin-chip:hover .mx-bot-ant, .sb2-twin-btn:hover .mx-bot-ant{transform:rotate(-10deg);}
  .mx-twin-chip.is-on{background:rgba(37,99,235,.12); border-color:rgba(37,99,235,.40); color:#1d4ed8; font-weight:600;}
  .mx-chip-bot{width:20px; height:20px; border-radius:50%; overflow:hidden; display:flex; align-items:center; justify-content:center; flex:none;}
  .mx-chip-bot svg{width:100%; height:100%; display:block;}

  .mx-surprise-btn{
    display:inline-flex; align-items:center; gap:6px;
    border:1px solid rgba(15,23,42,.10);
    background:#f6f7f9;
    color:#475569; font:inherit; font-size:.75rem; font-weight:500;
    padding:5px 11px; border-radius:999px; cursor:pointer;
    transition:border-color .15s, color .15s, background .15s, transform .18s cubic-bezier(.16,1,.3,1);
  }
  .mx-surprise-btn:hover{border-color:rgba(15,23,42,.22); color:#0F172A; background:#fff; transform:translateY(-1px);}
  .mx-surprise-btn:active{transform:scale(.97);}
  .mx-dice-ico{width:14px; height:14px; display:inline-flex; color:#475569;}
  .mx-dice-ico svg{width:14px; height:14px;}
  .mx-dice-ico.is-spin{animation:mx-dice-roll .42s cubic-bezier(.16,1,.3,1);}
  @keyframes mx-dice-roll{from{transform:rotate(0deg) scale(.9);} 50%{transform:rotate(190deg) scale(1.12);} to{transform:rotate(360deg) scale(1);}}

  .mx-twin-drawer{
    width:100%; max-width:680px; margin-top:12px; padding:18px 20px; border-radius:22px;
    background:#fff;
    border:1px solid rgba(15,23,42,.09);
    box-shadow:0 16px 40px rgba(15,23,42,.07);
    text-align:left; animation:mx-pop .24s cubic-bezier(.16,1,.3,1) both;
  }
  @keyframes mx-pop{from{opacity:0; transform:translate3d(0,8px,0) scale(.985);} to{opacity:1; transform:translate3d(0,0,0) scale(1);}}
  .mx-tc-head{display:flex; justify-content:space-between; align-items:flex-start; gap:12px;}
  .mx-tc-who{display:flex; align-items:center; gap:12px;}
  .mx-tc-ava{width:46px; height:46px; border-radius:50%; overflow:hidden; border:1px solid rgba(15,23,42,.08); box-shadow:0 4px 12px rgba(37,99,235,.16); flex:none;}
  .mx-tc-ava svg{width:100%; height:100%; display:block;}
  .mx-tc-name-row{display:flex; align-items:center; gap:8px; flex-wrap:wrap;}
  .mx-tc-name-row b{font-size:.94rem; font-weight:600; color:#0F172A;}
  .mx-tc-status{display:inline-flex; align-items:center; gap:5px; font-size:.68rem; font-weight:600; padding:3px 9px; border-radius:999px; background:#f1f4f9; color:#64748b;}
  .mx-tc-status.is-ready{background:#ecfdf5; color:#047857;}
  .mx-tc-status i{width:6px; height:6px; border-radius:50%; background:currentColor; display:inline-block;}
  .mx-tc-sub{display:block; font-size:.76rem; color:#64748b; margin-top:3px;}
  .mx-td-x{border:0; background:#f6f7f9; color:#64748b; width:28px; height:28px; border-radius:50%; font-size:1rem; cursor:pointer; display:flex; align-items:center; justify-content:center; transition:.15s;}
  .mx-td-x:hover{background:#e8edf5; color:#0F172A;}
  .mx-tc-stats{display:grid; grid-template-columns:repeat(3,1fr); gap:10px; margin-top:16px;}
  .mx-tc-stat{padding:12px 14px; border-radius:14px; background:#f6f7f9;}
  .mx-tc-lbl{display:block; font-size:.7rem; font-weight:500; color:#64748b;}
  .mx-tc-stat b{display:block; font-family:'Familjen Grotesk','Inter',sans-serif; font-size:1.45rem; font-weight:700; color:#0F172A; line-height:1.15; margin-top:4px; letter-spacing:-.02em;}
  .mx-tc-bar{height:5px; border-radius:999px; background:#dfe5f0; overflow:hidden; margin-top:8px;}
  .mx-tc-bar i{display:block; height:100%; border-radius:999px; background:#2563eb;}
  .mx-tc-note{display:block; font-size:.68rem; color:#94a3b8; margin-top:6px;}
  .mx-tc-skills{margin-top:14px; display:flex; align-items:center; gap:10px; flex-wrap:wrap;}
  .mx-tc-tags{display:flex; gap:6px; flex-wrap:wrap;}
  .mx-tc-tag{font-size:.73rem; font-weight:500; color:#1e293b; background:#f6f7f9; border:1px solid rgba(15,23,42,.07); padding:4px 11px; border-radius:999px;}
  .mx-tc-foot{display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; margin-top:16px; padding-top:14px; border-top:1px solid rgba(15,23,42,.07);}
  .mx-tc-foot-l{display:flex; align-items:center; gap:12px; flex-wrap:wrap;}
  .mx-tc-link{font-size:.74rem; color:#64748b; text-decoration:none; font-weight:500;}
  .mx-tc-link:hover{color:#0F172A; text-decoration:underline;}
  .mx-tc-disc{border:0; background:transparent; padding:0; font:inherit; font-size:.72rem; color:#94a3b8; cursor:pointer;}
  .mx-tc-disc:hover{color:#1d4ed8; text-decoration:underline;}
  .mx-tc-cta{border:0; background:#0F172A; color:#fff; font:inherit; font-size:.78rem; font-weight:600; padding:8px 16px; border-radius:999px; cursor:pointer; transition:.15s;}
  .mx-tc-cta.is-on{background:#2563eb;}

  .mx-cta{
    border:0; background:#0F172A; color:#fff; font:inherit; font-size:.82rem; font-weight:500;
    padding:9px 18px; border-radius:999px; cursor:pointer;
    box-shadow:inset 0 1px 0 rgba(255,255,255,.16), 0 6px 18px rgba(15,23,42,.14);
    transition:background .15s, box-shadow .2s, transform .18s cubic-bezier(.16,1,.3,1);
    display:inline-flex; align-items:center; gap:7px;
  }
  .mx-cta:hover{background:#1e293b; transform:translateY(-1px); box-shadow:inset 0 1px 0 rgba(255,255,255,.22), 0 10px 24px rgba(15,23,42,.20);}
  .mx-cta:active{transform:scale(.975);}
  .mx-cta:disabled{opacity:.55; cursor:wait; transform:none;}
  .mx-cta-arr{display:inline-block; transition:transform .18s cubic-bezier(.16,1,.3,1);}
  .mx-cta:hover .mx-cta-arr{transform:translateX(3px);}

  /* CRISP SOLID PRESET CARDS */
  .mx-cards{width:100%; max-width:740px; display:grid; grid-template-columns:repeat(3,1fr); gap:12px; margin-top:22px;}
  .mx-card{
    position:relative;
    display:flex; flex-direction:column; align-items:flex-start; justify-content:space-between;
    gap:16px; min-height:124px; padding:16px 18px 18px; border-radius:16px;
    background:#fff;
    border:1px solid rgba(15,23,42,.085);
    box-shadow:0 2px 10px rgba(15,23,42,.025);
    text-align:left; cursor:pointer;
    transition:transform .2s cubic-bezier(.16,1,.3,1), border-color .18s, box-shadow .2s;
  }
  .mx-card:hover{
    transform:translateY(-3px);
    border-color:rgba(15,23,42,.24);
    box-shadow:0 12px 28px rgba(15,23,42,.065);
  }
  .mx-card:active{transform:translateY(-1px) scale(.99);}
  .mx-card-top{width:100%; display:flex; align-items:center; justify-content:space-between;}
  .mx-card-ico{width:32px; height:32px; border-radius:9px; background:#f6f7f9; color:#0F172A; display:flex; align-items:center; justify-content:center; border:1px solid rgba(15,23,42,.06); transition:background .18s, color .18s, border-color .18s, transform .22s cubic-bezier(.16,1,.3,1);}
  .mx-card-ico svg{width:16px; height:16px; transition:transform .24s cubic-bezier(.16,1,.3,1);}
  .mx-card:hover .mx-card-ico{background:#0F172A; color:#fff; border-color:#0F172A;}
  .mx-card[data-ico="rocket"]:hover .mx-card-ico svg{transform:translate(1.5px,-1.5px) rotate(-6deg);}
  .mx-card[data-ico="zap"]:hover .mx-card-ico svg{transform:scale(1.12);}
  .mx-card[data-ico="cpu"]:hover .mx-card-ico svg{transform:rotate(12deg);}
  .mx-card[data-ico="car"]:hover .mx-card-ico svg{transform:translateX(2px);}
  .mx-card-go{width:22px; height:22px; border-radius:999px; color:#475569; display:flex; align-items:center; justify-content:center; opacity:0; transform:translate(-4px,4px); transition:opacity .2s, transform .22s cubic-bezier(.16,1,.3,1);}
  .mx-card-go svg{width:14px; height:14px;}
  .mx-card:hover .mx-card-go{opacity:1; transform:translate(0,0);}
  .mx-card-title{font-family:'Familjen Grotesk','Inter',sans-serif; font-size:1.02rem; font-weight:600; line-height:1.28; color:#0F172A; letter-spacing:-.015em;}

  .mx-replay{
    position:relative; margin-top:20px; border:0; background:transparent; color:#64748b;
    font:inherit; font-size:.8rem; font-weight:500; cursor:pointer;
    padding:6px 12px 10px; border-radius:999px; transition:color .16s, background .16s;
    display:inline-flex; flex-direction:column; align-items:center;
  }
  .mx-replay:hover{color:#0F172A; background:rgba(15,23,42,.04);}
  .mx-doodle-ul{width:150px; height:10px; margin-top:1px; pointer-events:none; display:block;}
  .mx-doodle-ul svg{width:100%; height:100%; display:block;}
  .mx-ul-p1, .mx-ul-p2{stroke-dasharray:200; stroke-dashoffset:200; transition:stroke-dashoffset .34s cubic-bezier(.16,1,.3,1);}
  .mx-ul-p2{transition-delay:.06s;}
  .mx-replay:hover .mx-ul-p1, .mx-replay:hover .mx-ul-p2{stroke-dashoffset:0;}

  /* LOADING */
  .mx-loading{max-width:460px; margin:18vh auto 0; text-align:center; display:flex; flex-direction:column; align-items:center; gap:10px;}
  .mx-spin{width:28px; height:28px; border-radius:50%; border:2.5px solid #dfe5f0; border-top-color:#0F172A; animation:mx-rot .7s linear infinite;}
  @keyframes mx-rot{to{transform:rotate(360deg);}}
  .mx-loading b{font-size:.96rem; color:#0F172A;}
  .mx-loading p{margin:0; font-size:.82rem; color:#64748b; line-height:1.45;}
  .mx-loading span{font-family:'JetBrains Mono',monospace; font-size:.7rem; color:#94a3b8;}

  /* STEP 2: LIGHTWEIGHT SPATIAL SANDBOX */
  .sb2-shell{width:100%; max-width:1280px; margin:0 auto; min-height:calc(100vh - 54px); display:flex; flex-direction:column;}
  .sb2-top{display:flex; align-items:center; justify-content:space-between; gap:12px; padding-bottom:14px; transition:padding-left .2s ease;}
  .st-collapsed .sb2-top{padding-left:44px;}
  .sb2-top-r{display:flex; align-items:center; gap:8px; flex:none;}
  .mx-back{
    border:1px solid rgba(15,23,42,.10); background:#fff; color:#0F172A;
    font:inherit; font-size:.77rem; font-weight:500; padding:6px 14px; border-radius:999px;
    cursor:pointer; flex:none; transition:border-color .15s, transform .18s cubic-bezier(.16,1,.3,1);
  }
  .mx-back:hover{border-color:#0F172A; transform:translateY(-1px);}
  .mx-back:active{transform:scale(.97);}
  .sb2-title{flex:1; min-width:140px; font-size:.84rem; font-weight:500; color:#1e293b; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; text-align:center; padding:0 8px;}
  .sb2-scope{
    flex:none; font-size:.72rem; font-weight:600; color:#475569; background:#fff;
    border:1px solid rgba(15,23,42,.08); padding:5px 12px; border-radius:999px; white-space:nowrap;
  }
  .sb2-panel-toggle{
    display:inline-flex; align-items:center; gap:6px;
    border:1px solid rgba(15,23,42,.10); background:#fff; color:#0F172A;
    font:inherit; font-size:.73rem; font-weight:500; padding:5px 12px; border-radius:999px;
    cursor:pointer; white-space:nowrap; transition:border-color .15s, background .15s, transform .18s cubic-bezier(.16,1,.3,1);
  }
  .sb2-panel-toggle svg{width:13px; height:13px;}
  .sb2-panel-toggle:hover{border-color:#0F172A; transform:translateY(-1px);}
  .sb2-panel-toggle.is-on{background:#f1f4f9; border-color:rgba(15,23,42,.18);}

  .sb2-workspace{
    flex:1; min-height:0;
    display:grid; grid-template-columns:minmax(0, 1fr) 316px;
    gap:16px; align-items:stretch;
  }
  .sb2-workspace.is-solo{grid-template-columns:minmax(0, 1fr);}

  .sb2-stage{
    flex:1; min-width:0; display:flex; flex-direction:column; align-items:center; justify-content:space-between;
    position:relative; padding:22px 22px 18px; border-radius:24px;
    background-color:#f6f7f9;
    background-image:radial-gradient(rgba(15,23,42,.11) 1px, transparent 1px);
    background-size:22px 22px;
    border:1px solid rgba(15,23,42,.07);
  }
  .sb2-canvas{width:100%; max-width:860px; margin:auto 0; display:flex; flex-direction:column; align-items:stretch;}

  /* PERSONAL STAGE: PROTAGONIST & NUMBER PILLS */
  .sb2-protag{
    background:#fff; border:1px solid rgba(15,23,42,.08); border-radius:22px;
    padding:18px 22px; box-shadow:0 8px 28px rgba(15,23,42,.04);
  }
  .sb2-protag-head{display:flex; align-items:center; justify-content:space-between; gap:14px; flex-wrap:wrap;}
  .sb2-who{display:flex; align-items:center; gap:12px; min-width:0;}
  .sb2-ava{
    width:42px; height:42px; border-radius:50%; background:#f1f4f9; color:#475569;
    border:1px solid rgba(15,23,42,.08); display:flex; align-items:center; justify-content:center;
    overflow:hidden; flex:none;
  }
  .sb2-ava svg{width:19px; height:19px;}
  .sb2-ava.is-twin{background:transparent; border-color:rgba(37,99,235,.3);}
  .sb2-ava.is-twin svg{width:100%; height:100%; display:block;}
  .sb2-who-txt{min-width:0;}
  .sb2-who-row{display:flex; align-items:center; gap:8px; flex-wrap:wrap;}
  .sb2-who-row b{font-family:'Familjen Grotesk','Inter',sans-serif; font-size:1.02rem; font-weight:700; color:#0F172A; letter-spacing:-.015em;}
  .sb2-twin-badge{font-size:.69rem; font-weight:600; color:#047857; background:#ecfdf5; padding:2px 9px; border-radius:999px;}
  .sb2-who-txt > span{display:block; font-size:.75rem; color:#64748b; margin-top:2px;}
  .sb2-twin-btn{
    border:1px solid rgba(15,23,42,.12); background:#f8fafc; color:#1e293b;
    font:inherit; font-size:.75rem; font-weight:500; padding:6px 13px; border-radius:999px;
    cursor:pointer; transition:.15s; flex:none;
  }
  .sb2-twin-btn:hover{border-color:#0F172A; background:#fff;}
  .sb2-twin-btn.is-on{background:rgba(37,99,235,.11); border-color:rgba(37,99,235,.35); color:#1d4ed8; font-weight:600;}

  .sb2-pills{display:flex; flex-wrap:wrap; gap:8px; margin-top:16px; padding-top:14px; border-top:1px solid rgba(15,23,42,.06);}
  .sb2-num-pill{
    display:inline-flex; align-items:center; gap:8px; padding:6px 12px;
    border-radius:999px; background:#f6f7f9; border:1px solid rgba(15,23,42,.08);
    transition:border-color .15s, background .15s; cursor:text;
  }
  .sb2-num-pill:hover{border-color:rgba(15,23,42,.22); background:#fff;}
  .sb2-num-pill:focus-within{border-color:#0F172A; background:#fff; box-shadow:0 2px 10px rgba(15,23,42,.06);}
  .sb2-pill-lbl{font-size:.74rem; color:#64748b; white-space:nowrap;}
  .sb2-pill-val{display:inline-flex; align-items:baseline; gap:3px;}
  .sb2-pill-val input{
    width:62px; border:0; outline:none; background:transparent; padding:0;
    font:inherit; font-size:.82rem; font-weight:700; color:#0F172A; text-align:right;
    font-variant-numeric:tabular-nums;
  }
  .sb2-pill-val input::-webkit-inner-spin-button{opacity:.4;}
  .sb2-pill-val i{font-style:normal; font-size:.69rem; font-weight:500; color:#94a3b8; white-space:nowrap;}

  /* FORK SVG & BRANCH CARDS */
  .sb2-fork-wrap{height:48px; width:100%; display:block;}
  .sb2-fork-svg{width:100%; height:100%; display:block;}
  .sb2-flow-pulse{animation:sb2-dash 2.8s linear infinite;}
  @keyframes sb2-dash{from{stroke-dashoffset:0;} to{stroke-dashoffset:-102;}}

  .sb2-canvas.is-entering .sb2-protag,
  .sb2-canvas.is-entering .sb2-tier:first-child{animation:mx-rise .38s cubic-bezier(.16,1,.3,1) both;}
  .sb2-canvas.is-entering .sb2-paths,
  .sb2-canvas.is-entering .sb2-tier:last-child{animation:mx-rise .42s cubic-bezier(.16,1,.3,1) .08s both;}

  .sb2-paths{display:grid; grid-template-columns:repeat(var(--cols, 3), minmax(0, 1fr)); gap:12px; align-items:stretch;}
  .sb2-path-card{
    position:relative; background:#fff; border:1px solid rgba(15,23,42,.08); border-radius:18px;
    padding:14px 16px 16px; box-shadow:0 6px 20px rgba(15,23,42,.035);
    display:flex; flex-direction:column; gap:8px; transition:border-color .15s, box-shadow .15s;
  }
  .sb2-path-card:hover{border-color:rgba(15,23,42,.2); box-shadow:0 10px 26px rgba(15,23,42,.055);}
  .sb2-path-card:focus-within{border-color:#2563eb; box-shadow:0 10px 28px rgba(37,99,235,.1);}
  .sb2-path-top{display:flex; justify-content:space-between; align-items:center; min-height:18px;}
  .sb2-path-tag{font-size:.66rem; font-weight:600; letter-spacing:.06em; text-transform:uppercase; color:#94a3b8;}
  .sb2-path-edit{
    width:100%; border:0; outline:none; resize:none; background:transparent; padding:0;
    font-family:'Familjen Grotesk','Inter',sans-serif; font-size:.96rem; font-weight:600;
    line-height:1.32; color:#0F172A; letter-spacing:-.01em; overflow:hidden;
  }
  .sb2-path-edit::placeholder{color:#94a3b8; font-weight:500;}
  .sb2-x{
    border:0; background:transparent; color:#94a3b8; width:20px; height:20px; border-radius:999px;
    font-size:.95rem; line-height:1; cursor:pointer; display:flex; align-items:center; justify-content:center;
    opacity:.55; transition:.12s; flex:none;
  }
  .sb2-path-card:hover .sb2-x, .sb2-inst-card:hover .sb2-x, .sb2-group-card:hover .sb2-x, .sb2-x:hover{opacity:1; background:#f1f4f9; color:#0F172A;}

  .sb2-add-card{
    border:1.5px dashed rgba(15,23,42,.17); background:rgba(255,255,255,.45); border-radius:18px;
    padding:14px 16px; display:flex; flex-direction:column; align-items:center; justify-content:center;
    gap:4px; text-align:center; cursor:pointer; color:#475569; transition:.15s; min-height:92px;
  }
  .sb2-add-card:hover{border-color:#0F172A; background:#fff; color:#0F172A;}
  .sb2-add-card span{font-size:.82rem; font-weight:600;}
  .sb2-add-card em{font-style:normal; font-size:.69rem; color:#94a3b8;}

  /* WORLD STAGE: TWO-TIER CAUSAL CANVAS */
  .sb2-tier{display:flex; flex-direction:column; gap:10px;}
  .sb2-tier-head{display:flex; align-items:center; justify-content:space-between; padding:0 4px; gap:10px;}
  .sb2-tier-head > span{font-size:.69rem; font-weight:700; letter-spacing:.07em; text-transform:uppercase; color:#64748b;}
  .sb2-tier-head em{font-style:normal; font-size:.7rem; font-weight:600; color:#94a3b8; background:rgba(255,255,255,.75); border:1px solid rgba(15,23,42,.07); padding:2px 8px; border-radius:999px;}
  .sb2-tier-acts{display:flex; align-items:center; gap:7px;}
  .sb2-add-mini{border:1px dashed rgba(15,23,42,.2); background:rgba(255,255,255,.65); color:#475569; font:inherit; font-size:.71rem; font-weight:600; padding:3px 10px; border-radius:999px; cursor:pointer; transition:.15s;}
  .sb2-add-mini:hover{border-color:#0F172A; color:#0F172A; background:#fff;}
  .sb2-add-inline-chip{display:flex; align-items:center; gap:5px; background:#fff; border:1px solid #0F172A; border-radius:999px; padding:2px 3px 2px 10px;}
  .sb2-add-inline-chip input{border:0; outline:none; font:inherit; font-size:.73rem; color:#0F172A; width:165px; background:transparent;}
  .sb2-add-inline-chip button{border:0; background:#0F172A; color:#fff; font:inherit; font-size:.69rem; font-weight:600; padding:3px 10px; border-radius:999px; cursor:pointer;}

  .sb2-inst-grid{display:grid; grid-template-columns:repeat(auto-fit, minmax(190px, 1fr)); gap:10px;}
  .sb2-inst-card{
    position:relative; background:#fff; border:1px solid rgba(15,23,42,.08); border-radius:16px;
    padding:13px 14px; display:flex; align-items:flex-start; gap:10px;
    box-shadow:0 5px 18px rgba(15,23,42,.03); transition:border-color .15s;
  }
  .sb2-inst-card:hover{border-color:rgba(15,23,42,.2);}
  .sb2-node-ico{
    width:30px; height:30px; border-radius:9px; background:#f6f7f9; border:1px solid rgba(15,23,42,.07);
    color:#0F172A; display:flex; align-items:center; justify-content:center; flex:none;
  }
  .sb2-node-ico.is-soft{background:#f8fafc; color:#475569;}
  .sb2-node-ico svg{width:15px; height:15px;}
  .sb2-node-body{flex:1; min-width:0;}
  .sb2-node-body b{display:block; font-size:.82rem; font-weight:600; color:#0F172A; line-height:1.25;}
  .sb2-node-body span{
    display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden;
    font-size:.71rem; color:#64748b; margin-top:3px; line-height:1.35;
  }

  .sb2-flow-wrap{height:46px; width:100%; margin:4px 0 8px;}
  .sb2-flow-svg{width:100%; height:100%; display:block;}

  .sb2-group-grid{display:grid; grid-template-columns:repeat(auto-fit, minmax(175px, 1fr)); gap:10px; align-items:stretch;}
  .sb2-group-card{
    background:#fff; border:1px solid rgba(15,23,42,.08); border-radius:15px;
    padding:12px 13px; display:flex; align-items:flex-start; gap:10px;
    box-shadow:0 4px 14px rgba(15,23,42,.025); transition:border-color .15s;
  }
  .sb2-group-card:hover{border-color:rgba(15,23,42,.2);}
  .sb2-add-pill{
    border:1.5px dashed rgba(15,23,42,.18); background:rgba(255,255,255,.45); border-radius:15px;
    padding:12px 14px; font:inherit; font-size:.79rem; font-weight:600; color:#475569;
    cursor:pointer; display:flex; align-items:center; justify-content:center; transition:.15s; min-height:60px;
  }
  .sb2-add-pill:hover{border-color:#0F172A; background:#fff; color:#0F172A;}
  .sb2-add-inline{
    background:#fff; border:1px solid #0F172A; border-radius:15px; padding:10px 12px;
    display:flex; align-items:center; gap:6px; min-height:60px;
  }
  .sb2-add-inline input{flex:1; min-width:0; border:0; outline:none; font:inherit; font-size:.78rem; color:#0F172A;}
  .sb2-add-inline button{border:0; background:#0F172A; color:#fff; font:inherit; font-size:.72rem; font-weight:600; padding:6px 11px; border-radius:999px; cursor:pointer;}

  /* BOTTOM FLOATING DOCK */
  .sb2-dock-spacer{height:18px;}
  .sb2-dock{
    position:sticky; bottom:16px; z-index:20;
    display:inline-flex; align-items:center; gap:10px;
    padding:7px 9px 7px 18px; border-radius:999px;
    background:rgba(255,255,255,.94);
    backdrop-filter:blur(12px); -webkit-backdrop-filter:blur(12px);
    border:1px solid rgba(15,23,42,.09);
    box-shadow:0 12px 34px rgba(15,23,42,.10);
  }
  .sb2-dock-meta{font-size:.76rem; font-weight:500; color:#475569; white-space:nowrap; font-variant-numeric:tabular-nums;}
  .sb2-dock-sep{width:1px; height:18px; background:rgba(15,23,42,.10);}
  .sb2-dock-btn{
    display:inline-flex; align-items:center; gap:6px;
    border:1px solid rgba(15,23,42,.10);
    background:#f6f7f9;
    color:#0F172A; font:inherit; font-size:.78rem; font-weight:500;
    padding:7px 13px; border-radius:999px;
    cursor:pointer; white-space:nowrap;
    transition:background .15s, border-color .15s, transform .18s cubic-bezier(.16,1,.3,1);
  }
  .sb2-dock-btn svg{width:14px; height:14px;}
  .sb2-dock-btn:hover, .sb2-dock-btn.is-on{background:#e8edf5; border-color:rgba(15,23,42,.24); transform:translateY(-1px);}
  .sb2-dock-btn:active{transform:scale(.97);}
  .sb2-run{padding:8px 18px !important; font-size:.8rem !important; white-space:nowrap;}

  /* RIGHT DOCKED CONTROLS PANEL */
  .sb2-panel{
    background:#fff; border:1px solid rgba(15,23,42,.085); border-radius:22px;
    box-shadow:0 4px 20px rgba(15,23,42,.035);
    display:flex; flex-direction:column; min-height:0;
    max-height:calc(100vh - 108px);
    position:sticky; top:16px; overflow:hidden;
  }
  @keyframes sb2-fade{from{opacity:0;} to{opacity:1;}}
  .sb2-p-head{
    display:flex; justify-content:space-between; align-items:flex-start; gap:10px;
    padding:15px 18px 13px; border-bottom:1px solid rgba(15,23,42,.07); flex:none;
  }
  .sb2-p-head h3{margin:0; font-family:'Familjen Grotesk','Inter',sans-serif; font-size:1.02rem; font-weight:700; color:#0F172A; letter-spacing:-.015em;}
  .sb2-p-head p{margin:2px 0 0; font-size:.72rem; color:#64748b;}
  .sb2-p-body{
    flex:1; min-height:0; overflow-y:auto;
    padding:14px 18px 18px; display:flex; flex-direction:column; gap:16px;
  }
  .sb2-dr-sec{display:flex; flex-direction:column; gap:8px;}
  .sb2-dr-k{font-size:.69rem; font-weight:700; letter-spacing:.06em; text-transform:uppercase; color:#64748b;}
  .sb2-dr-note{margin:0; font-size:.72rem; color:#64748b; line-height:1.4;}
  .sb2-epills{display:flex; flex-wrap:wrap; gap:5px;}
  .sb2-epill{border:1px solid rgba(15,23,42,.09); background:#f6f7f9; color:#475569; font:inherit; font-size:.72rem; font-weight:500; padding:5px 10px; border-radius:999px; cursor:pointer;}
  .sb2-epill.is-on{background:#0F172A; color:#fff; border-color:#0F172A;}

  .sb2-adv{border-top:1px solid rgba(15,23,42,.07); padding-top:12px;}
  .sb2-adv-toggle{
    width:100%; display:flex; align-items:center; gap:8px;
    border:1px solid rgba(15,23,42,.08); background:#f6f7f9; color:#1e293b;
    font:inherit; font-size:.74rem; font-weight:600; padding:8px 11px; border-radius:11px;
    cursor:pointer; transition:border-color .15s, background .15s;
  }
  .sb2-adv-toggle:hover{border-color:rgba(15,23,42,.2); background:#fff;}
  .sb2-adv-toggle.is-on{background:#fff; border-color:rgba(15,23,42,.18); color:#0F172A;}
  .sb2-adv-meta{margin-left:auto; font-size:.66rem; font-weight:500; color:#94a3b8; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
  .sb2-adv-caret{font-style:normal; font-size:.78rem; color:#64748b; transition:transform .18s ease; flex:none;}
  .sb2-adv-toggle.is-on .sb2-adv-caret{transform:rotate(180deg); color:#0F172A;}
  .sb2-adv-body{display:flex; flex-direction:column; gap:16px; padding-top:14px;}

  .sb2-dr-split{display:grid; grid-template-columns:1fr 1fr; gap:10px;}
  .sb2-dr-field{display:flex; flex-direction:column; gap:5px;}
  .sb2-dr-field > span{font-size:.73rem; color:#475569; font-weight:500;}
  .sb2-dr-in{display:flex; align-items:center; background:#f6f7f9; border:1px solid rgba(15,23,42,.08); border-radius:10px; padding:0 10px;}
  .sb2-dr-in:focus-within{border-color:#0F172A; background:#fff;}
  .sb2-dr-in input{width:100%; border:0; outline:none; background:transparent; padding:7px 0; font:inherit; font-size:.82rem; font-weight:600; color:#0F172A;}
  .sb2-dr-in i{font-style:normal; font-size:.7rem; color:#94a3b8; margin-left:6px;}

  .sb2-dims{display:flex; flex-direction:column; gap:8px;}
  .sb2-dim-row{display:flex; justify-content:space-between; align-items:center; gap:10px; padding:9px 11px; border-radius:12px; background:#f6f7f9;}
  .sb2-dim-row b{display:block; font-size:.78rem; color:#0F172A;}
  .sb2-dir{border:0; background:transparent; padding:0; font:inherit; font-size:.69rem; color:#64748b; cursor:pointer; margin-top:2px;}
  .sb2-dir:hover{color:#0F172A; text-decoration:underline;}
  .sb2-wbar{display:flex; gap:3px;}
  .sb2-wdot{width:22px; height:22px; border-radius:6px; border:0; background:#e2e8f0; color:#64748b; font-size:.68rem; font-weight:600; cursor:pointer;}
  .sb2-wdot.is-on{background:#0F172A; color:#fff;}

  .sb2-vars{display:flex; flex-direction:column; gap:7px;}
  .sb2-var-row{display:flex; justify-content:space-between; align-items:center; gap:8px; padding:8px 11px; border-radius:10px; background:#f6f7f9; font-size:.76rem;}
  .sb2-var-row b{display:block; color:#0F172A; font-size:.77rem;}
  .sb2-var-row span{display:block; font-size:.69rem; color:#64748b;}
  .sb2-var-add{display:flex; gap:6px; margin-top:2px;}
  .sb2-var-add select, .sb2-var-add input{border:1px solid rgba(15,23,42,.12); border-radius:9px; padding:7px 9px; font:inherit; font-size:.75rem; background:#fff; color:#0F172A; outline:none;}
  .sb2-var-add select{flex:1; min-width:0;}
  .sb2-var-add input{width:88px;}
  .sb2-var-add button{border:0; background:#0F172A; color:#fff; font:inherit; font-size:.73rem; font-weight:500; padding:7px 12px; border-radius:9px; cursor:pointer; white-space:nowrap;}

  .mx-sliders{display:flex; flex-direction:column; gap:13px;}
  .mx-slider-meta{display:flex; justify-content:space-between; align-items:center; font-size:.75rem; color:#64748b; margin-bottom:6px;}
  .mx-slider-meta b{color:#0F172A; font-weight:600; font-variant-numeric:tabular-nums;}
  .mx-pill-track{position:relative; height:8px; border-radius:999px; background:#e8edf5; overflow:hidden;}
  .mx-pill-fill{position:absolute; left:0; top:0; bottom:0; border-radius:999px; background:#0F172A; pointer-events:none;}
  .mx-pill-track input[type="range"]{position:absolute; inset:0; width:100%; height:100%; opacity:0; cursor:ew-resize; margin:0;}

  .sb2-seg{display:flex; gap:4px; background:#f1f4f9; padding:3px; border-radius:10px;}
  .sb2-seg button{flex:1; border:0; background:transparent; padding:6px 8px; border-radius:7px; font:inherit; font-size:.75rem; font-weight:500; color:#64748b; cursor:pointer;}
  .sb2-seg button.is-on{background:#fff; color:#0F172A; font-weight:600; box-shadow:0 1px 3px rgba(15,23,42,.08);}
  .sb2-checks{display:flex; flex-direction:column; gap:6px;}
  .mx-path{display:flex; align-items:center; gap:9px; padding:8px 10px; border-radius:10px; border:1px solid transparent; background:#f6f7f9; text-align:left; font-size:.75rem; font-weight:500; color:#64748b; cursor:pointer;}
  .mx-path.is-on{background:#fff; border-color:rgba(15,23,42,.14); color:#0F172A; font-weight:600;}
  .mx-check{width:17px; height:17px; border-radius:5px; display:flex; align-items:center; justify-content:center; font-size:.66rem; background:#cbd5e1; color:#fff; flex:none;}
  .mx-path.is-on .mx-check{background:#0F172A;}

  .sb2-p-foot{
    padding:10px 16px; border-top:1px solid rgba(15,23,42,.07);
    font-size:.67rem; color:#94a3b8; text-align:center; line-height:1.35; flex:none;
    background:#f8fafc;
  }

  /* MODAL */
  .mx-modal-scrim{position:fixed; inset:0; background:rgba(15,23,42,.38); backdrop-filter:blur(6px); display:flex; align-items:center; justify-content:center; padding:20px; z-index:999; animation:sb2-fade .18s ease both;}
  .mx-modal{width:100%; max-width:410px; background:#fff; border:1px solid rgba(15,23,42,.08); border-radius:20px; padding:20px 22px 18px; box-shadow:0 24px 64px rgba(15,23,42,.18); text-align:left; animation:mx-pop .22s cubic-bezier(.16,1,.3,1) both;}
  .mx-imp-head{display:flex; justify-content:space-between; align-items:flex-start; gap:12px; margin-bottom:16px;}
  .mx-imp-head h3{margin:0; font-family:'Familjen Grotesk','Inter',sans-serif; font-size:1.25rem; font-weight:700; color:#0F172A; letter-spacing:-.02em;}
  .mx-imp-head p{margin:3px 0 0; font-size:.78rem; color:#64748b;}
  .mx-imp-list{display:flex; flex-direction:column; gap:8px;}
  .mx-imp-row{display:flex; justify-content:space-between; align-items:center; gap:12px; padding:11px 13px; border-radius:14px; background:#f6f7f9; border:1px solid rgba(15,23,42,.06);}
  .mx-imp-row.is-primary{background:#fff; border-color:rgba(15,23,42,.14); box-shadow:0 4px 14px rgba(15,23,42,.04);}
  .mx-imp-row.is-soon{opacity:.62;}
  .mx-imp-l{display:flex; align-items:center; gap:11px;}
  .mx-imp-ico{width:34px; height:34px; border-radius:10px; background:#fff; border:1px solid rgba(15,23,42,.08); color:#0F172A; display:flex; align-items:center; justify-content:center; flex:none;}
  .mx-imp-ico.is-loka{background:#0F172A; color:#fff; border-color:#0F172A;}
  .mx-imp-ico svg{width:16px; height:16px;}
  .mx-imp-l b{display:block; font-size:.84rem; font-weight:600; color:#0F172A;}
  .mx-imp-l > div > span{display:block; font-size:.72rem; color:#64748b; margin-top:1px;}
  .mx-imp-btn{padding:7px 14px !important; font-size:.76rem !important;}
  .mx-soon-tag{font-size:.68rem; font-weight:600; color:#94a3b8; background:#e8edf5; padding:3px 9px; border-radius:999px;}
  .mx-imp-foot{display:flex; justify-content:space-between; align-items:center; gap:10px; margin-top:16px; padding-top:12px; border-top:1px solid rgba(15,23,42,.07); font-size:.71rem; color:#94a3b8;}
  .mx-imp-foot a{color:#475569; text-decoration:none; font-weight:500;}
  .mx-imp-foot a:hover{color:#0F172A; text-decoration:underline;}

  @media (max-width: 1020px) {
    .sb2-workspace{grid-template-columns:1fr;}
    .sb2-panel{position:static; max-height:none;}
  }
  @media (max-width: 960px) {
    .sb2-paths{grid-template-columns:repeat(2, minmax(0, 1fr));}
    .sb2-fork-wrap, .sb2-flow-wrap{display:none;}
  }
  @media (max-width: 720px) {
    .sb2-paths{grid-template-columns:1fr;}
    .sb2-dock{flex-wrap:wrap; border-radius:20px; padding:10px 12px;}
    .mx-cards, .mx-tc-stats{grid-template-columns:1fr;}
  }
  @media (max-width: 640px) {
    .mx-doodle-figure{width:50px; height:45px; top:-42px; right:16px;}
    .mx-doodle-sparks{width:22px; height:22px; right:-18px; top:-8px;}
    .mx-doodle-squiggle{width:128px; transform:translateX(22px) rotate(-1.5deg);}
  }
  @media (prefers-reduced-motion: reduce) {
    .st-home *, .st-home *::before, .st-home *::after {
      animation-duration:0.01ms !important;
      animation-iteration-count:1 !important;
      transition-duration:0.01ms !important;
    }
    .mx-draw-stroke, .mx-ul-p1, .mx-ul-p2{stroke-dashoffset:0 !important;}
  }
`;
