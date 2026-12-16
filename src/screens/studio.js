// Studio screen — the new "one persistent session" interaction.
//
// Replaces the linear Scenario → Simulation → Report walk with a single
// two-pane surface: a conversation thread on the LEFT drives a workbench
// on the RIGHT that continuously morphs through three phases —
//   scenario   → capture role + scenario, show a placeholder canvas
//   simulating → live agent instantiation + progress
//   report     → KPIs, chart, adjustable assumptions
//
// The RUN flow is a front-end mock (scripted animation, no real run). But
// the two OUTPUT tabs are wired READ-ONLY to the real backend: when a real
// completed project is available (via `#studio?project=<id>`, else the
// newest from listProjects()), the Causal Graph tab renders its real Zep
// graph and the Report tab renders its real generated sections. With no
// project (e.g. anon/dev), both fall back to the mock.
import { fetchProjectData, listProjects, adaptReportForFrontend, markdownToHtml } from '../lib/project_client.js';
import { isShareMode, withShareToken } from '../lib/share_mode.js';
import { getUser, getUserDisplay, isLoggedIn } from '../lib/auth.js';
import { openLoginModal } from '../components/login_modal.js';
import { applyEvidence, renderEvidenceSummaryHtml } from '../lib/evidence.js';
import {
  streamTriageIntake, analyzeTopic, analyzePersonal, planWorkflow, runWorkflow, pollRun,
  fetchRunTimeline, cancelWorkflowRun,
} from '../lib/workflow_client.js';
import {
  PERSONAL_STAGES, PERSONAL_EXAMPLE, PERSONAL_EXAMPLES, PERSONAL_EXAMPLE_CARDS, PERSONAL_CSS, emptyPersonal, personalBlocking,
  personalPayload, variantPresets, personalCardHtml, personalRunHtml, personalFromBundle,
  normalizeCard, inputParsed, simEstimate, fmtPct, fmtMoney, fmtParam,
  personalRunPresentation, personalDecisionFromResult,
} from './studio_personal.js';
import { renderInlineChart, CHART_TITLES, hasChartData, renderExhibit } from '../components/inline-charts.js';
import { buildReportChatPayload, streamReportChat } from '../lib/report_chat.js';
import { IS_LOCAL_DEV } from '../lib/invite.js';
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

// The LokaWorld simulation narrative — 5 steps, in the order they stream:
//   Frame the Core → Map the Ecosystem → Populate the World →
//   Run the Simulation → Distill the Insights.
// Drives the persistent "Task Progress N/5" header and the run choreography.
const ECON_STAGES = [
  { slug: 'groups', name: 'Core Organizations', out: 'Define the core organizations that drive the outcome' },
  { slug: 'dimensions', name: 'Stakeholder Groups', out: 'Map the affected groups around the decision core' },
  { slug: 'populate', name: 'Populate the World', out: 'Turn stakeholders into personas, core organizations highlighted' },
  { slug: 'simulate', name: 'Run the Simulation', out: 'Agents post, reply and influence each other across the rounds' },
  { slug: 'distill', name: 'Distill the Insights', out: 'Aggregate the whole run into one decision report' },
];
// The stage list the progress header shows. Swapped (never mutated) by
// setSimKind() inside the screen when the user picks 个人决策, so every
// STAGES[...] read picks up the current mode's list. Both lists have 5 steps.
let STAGES = ECON_STAGES;
const PERSONAL_PROMPT = 'Describe the decision in your own words — who the person is, the options, and the '
  + 'numbers you know (savings, offer, how many tries so far). The example below is pre-filled, just hit send.';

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

// Default run configuration for a FRESH session. start() (the New-simulation /
// new-scenario entry) resets state.config back to this so a new session never
// inherits the previous session's rounds/agents/etc. A factory (not a shared
// literal) so each reset gets its own object + a fresh `models` array copy.
// NOTE: "Run new analysis" from the Config tab goes through startFreshRun(),
// which does NOT call start() — so a user-edited config is preserved there.
// mode: 'triple' matches backend Config.DEFAULT_SCENARIO_MODE. It was 'dual',
// and across 80 shipped runs the report produced Bull/Base/Bear anyway in all
// but 11 — a base case is what a decision-maker anchors on, so dropping it to
// satisfy a count of two made the chapter worse. Keep the two ends in sync:
// the UI default is what gets POSTed, so a stale value here reintroduces the
// mismatch even after the backend is fixed.
const defaultConfig = () => ({ horizon: '4w', confidence: 80, rounds: 1, agents: 10, mode: 'triple', models: ['io', 'cge', 'mc'] });

// Skeleton loader — shown while a saved run's data loads on re-entry.
// Report-shaped placeholder blocks with a soft shimmer sweep, in keeping
// with the app's editorial/research tone (replaced an earlier decorative
// "LOADING" bouncing-wordmark). Themes via the studio's CSS vars; the
// shimmer respects prefers-reduced-motion (see .st-sk CSS).
const LOADER_HTML = `
  <div class="st-sk" role="status" aria-label="Loading report">
    <div class="st-sk-line st-sk-title"></div>
    <div class="st-sk-line st-sk-sub"></div>
    <div class="st-sk-gap"></div>
    <div class="st-sk-line" style="width:96%"></div>
    <div class="st-sk-line" style="width:90%"></div>
    <div class="st-sk-line" style="width:94%"></div>
    <div class="st-sk-chart"></div>
    <div class="st-sk-line" style="width:88%"></div>
    <div class="st-sk-line" style="width:72%"></div>
  </div>`;
const HORIZON_OPTIONS = [
  ['1w', '1 week'], ['2w', '2 weeks'], ['4w', '4 weeks'], ['12w', '12 weeks · quarter'],
  ['52w', '52 weeks · annual'], ['3y', '3 years · multi-year'], ['5y', '5 years · multi-year'], ['10y', '10 years · decade'],
];
const CUSTOM_HORIZON_RE = /^(\d+)\s*([dwmy])$/i;
function formatHorizonLabel(code) {
  const s = String(code || '').trim().toLowerCase();
  const hit = HORIZON_OPTIONS.find(([v]) => v === s);
  if (hit) return hit[1];
  const m = s.match(CUSTOM_HORIZON_RE);
  if (!m) return String(code || '');
  const n = Number(m[1]);
  const unitMap = { d: n === 1 ? 'day' : 'days', w: n === 1 ? 'week' : 'weeks', m: n === 1 ? 'month' : 'months', y: n === 1 ? 'year' : 'years' };
  return `${n} ${unitMap[m[2].toLowerCase()]} · custom`;
}
const CONFIDENCE_OPTIONS = ['80', '90', '95', '99'];
// Confidence is chosen on a qualitative slider (tighter↔wider), not as a raw
// percentage — these are the discrete stops the slider snaps to.
const CONF_STEPS = CONFIDENCE_OPTIONS.map(Number);
// Plain-language labels for the outcome-paths segmented control (data-val
// stays single/dual/triple so state + backend payload are unchanged).
const MODE_LABELS = [['single', 'Most likely'], ['dual', 'Best & worst'], ['triple', 'Best · Middle · Worst']];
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
// Canvas background for the causal graph — a deep navy (not pure black) so
// it reads as an intentional tinted surface and the pastel nodes pop warmer.
const KG_BG = '#0e1a2e';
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

// ── The demo dataset (real illustrative run) ──────────────────────────
// A single canonical scenario whose data drives every step's UI. Replaces
// the old generic mocks so the walkthrough tells ONE coherent story end to
// end: the 2025-09 Fed 50bp cut and its 6-month effect on ASEAN-5 markets.
// `topic` is also the composer PREFILL for new sessions — kept as the
// English Eras Tour scenario (the canonical live-run demo); with a backend
// present the analysis gate means none of the Fed-themed SIM data below is
// ever shown for it.
const SIM = {
  topic: "Predict the economic impact of Taylor Swift's Eras Tour concert series in Singapore. Analyze the effects on tourism, hospitality, aviation, local businesses, and overall GDP contribution. Consider both direct and indirect economic multiplier effects across all relevant industries.",
  meta: { angle: 'market · macro', horizon: '6 months', as_of: '2025-09-30', unit: 'USD bn', target_metric: 'ASEAN-5 外资股票组合净流入' },
  step1_frame_the_core: {
    narrative: 'Lock who decides the outcome → build the whole ecosystem → let them simulate',
    // The decision core — organizations that actually drive the outcome. `by`
    // on each stakeholder group (below) points back to the core org that
    // influences it, which is what the world graph's hub→spoke links express.
    decision_core: [
      { name: 'US Federal Reserve (FOMC)', role: 'Sets the federal funds rate & the pace of easing', units: ['FOMC', 'NY Fed open-market desk'] },
      { name: 'Monetary Authority of Singapore', role: 'Manages the SGD NEER band & financial stability', units: ['Monetary & macro policy', 'Financial-market ops'] },
      { name: 'Bank Indonesia', role: 'Sets the BI rate & rupiah FX intervention', units: ['Monetary policy board', 'FX-market ops'] },
      { name: 'Bank of Thailand', role: 'Policy rate & capital-flow management', units: ['Monetary policy committee', 'Reserve management'] },
    ],
    expansion_directions: [
      { short: 'Sovereign funds', desc: 'Sovereign & pension funds', eg: 'GIC, Temasek, Khazanah, EPF', by: 'Monetary Authority of Singapore' },
      { short: 'Global IBs', desc: 'Global investment banks & buy-side research', eg: 'Goldman Sachs, JPMorgan, Morgan Stanley, UBS', by: 'US Federal Reserve (FOMC)' },
      { short: 'Hedge funds', desc: 'Hedge funds & macro quant', eg: 'Bridgewater, Citadel, regional macro funds', by: 'US Federal Reserve (FOMC)' },
      { short: 'Regional banks', desc: 'Regional commercial banks', eg: 'DBS, OCBC, UOB, Bank Mandiri, Bangkok Bank', by: 'Bank Indonesia' },
      { short: 'FX desks', desc: 'FX & rates trading desks', eg: 'Bank FX/rates desks, CME FX futures', by: 'Monetary Authority of Singapore' },
      { short: 'Exporters', desc: 'Export-oriented corporates', eg: 'Electronics, palm oil, tourism', by: 'Bank of Thailand' },
      { short: 'Retail & media', desc: 'Retail investors & financial media', eg: 'Bloomberg, Reuters, local brokers', by: 'Bank Indonesia' },
    ],
  },
  step2_map_the_ecosystem: {
    summary: { total_stakeholders: 342, direction_count: 7 },
    directions: [
      { short: 'Sovereign funds', count: 34, examples: ['GIC', 'Temasek', 'Khazanah Nasional', 'EPF Malaysia', 'GPF Thailand'] },
      { short: 'Global IBs', count: 41, examples: ['Goldman Sachs', 'JPMorgan', 'Morgan Stanley', 'UBS', 'Citi'] },
      { short: 'Hedge funds', count: 38, examples: ['Bridgewater', 'Citadel', 'Millennium', 'Dymon Asia', 'APS Asset Mgmt'] },
      { short: 'Regional banks', count: 52, examples: ['DBS', 'OCBC', 'UOB', 'Bank Mandiri', 'Bangkok Bank', 'Maybank'] },
      { short: 'FX desks', count: 47, examples: ['DBS FX desk', 'Standard Chartered rates', 'CME USD/SGD futures'] },
      { short: 'Exporters', count: 66, examples: ['Sea Ltd', 'Wilmar', 'Delta Electronics TH', 'Astra International'] },
      { short: 'Retail & media', count: 64, examples: ['Bloomberg', 'Reuters', 'The Business Times', 'Stockbit', 'Moomoo SG'] },
    ],
  },
  step3_populate_the_world: {
    target_agents: 150,
    shown_on_graph: 150,
    factions: [
      { name: 'US Federal Reserve (FOMC)', is_core: true, count: 6 },
      { name: 'Monetary Authority of Singapore', is_core: true, count: 5 },
      { name: 'Bank Indonesia', is_core: true, count: 5 },
      { name: 'Bank of Thailand', is_core: true, count: 4 },
      { name: 'Ecosystem · Sovereign funds', is_core: false, count: 18 },
      { name: 'Ecosystem · Hedge funds', is_core: false, count: 20 },
      { name: 'Ecosystem · Regional banks', is_core: false, count: 24 },
      { name: 'Ecosystem · Retail & media', is_core: false, count: 28 },
    ],
    sample_agents: [
      { id: 'a001', name: 'Jerome-style Chair', type: 'PolicyMaker', faction: 'US Federal Reserve (FOMC)', is_core: true, country: 'US', profession: '央行主席', bio: '确认 50bp 降息，强调数据依赖、留有后续宽松空间' },
      { id: 'a014', name: 'Lim Wei Sheng', type: 'PolicyMaker', faction: 'Monetary Authority of Singapore', is_core: true, age: 47, gender: 'M', mbti: 'INTJ', country: 'SG', profession: '货币政策官员', bio: '维持 SGD NEER 区间，容忍小幅升值，警惕热钱' },
      { id: 'a022', name: 'Siti Rahmawati', type: 'PolicyMaker', faction: 'Bank Indonesia', is_core: true, age: 51, gender: 'F', mbti: 'ESTJ', country: 'ID', profession: '货币政策委员', bio: '倾向跟随降息以保增长，担心印尼盾波动' },
      { id: 'a061', name: 'GIC Asia Macro Desk', type: 'InstitutionalInvestor', faction: 'Ecosystem · Sovereign funds', is_core: false, country: 'SG', profession: '主权基金配置', bio: '增配 ASEAN 股票，看好利差收敛前的估值修复' },
      { id: 'a088', name: 'Arjun Mehta', type: 'HedgeFundPM', faction: 'Ecosystem · Hedge funds', is_core: false, age: 39, gender: 'M', mbti: 'ENTP', country: 'SG', profession: '宏观基金经理', bio: '做多 IDR/做多雅加达指数，若区域央行跟随降息则减仓' },
      { id: 'a119', name: 'Retail_Swiftie_Trader', type: 'RetailInvestor', faction: 'Ecosystem · Retail & media', is_core: false, age: 28, gender: 'F', country: 'MY', profession: '散户', bio: '跟风买入银行股，关注马币升值' },
    ],
  },
  step4_run_the_simulation: {
    round: 6, total_rounds: 10, progress: 0.6,
    action_feed: [
      { round: 6, agent: 'Jerome-style Chair', faction: 'US Federal Reserve (FOMC)', action: 'post', content: '50bp 降息落地；后续路径取决于就业与通胀数据' },
      { round: 6, agent: 'GIC Asia Macro Desk', faction: 'Ecosystem · Sovereign funds', action: 'comment', target: 'Jerome-style Chair', content: '利差窗口打开，逐步增配 ASEAN 股票与本币债' },
      { round: 6, agent: 'Siti Rahmawati', faction: 'Bank Indonesia', action: 'post', content: '考虑同步降息 25bp 以稳增长——会收窄对美利差' },
      { round: 6, agent: 'Arjun Mehta', faction: 'Ecosystem · Hedge funds', action: 'comment', target: 'Siti Rahmawati', content: '若 BI 跟随降息，我会把印尼盾多头减半' },
      { round: 6, agent: 'Lim Wei Sheng', faction: 'Monetary Authority of Singapore', action: 'post', content: '维持区间不变，容忍 SGD 温和升值，加强热钱监测' },
    ],
    graph: { node_count: 150, edge_count: 412 },
  },
  step5_distill_the_insights: {
    stat_strip: [
      { label: '外资净流入 (6mo)', value: '+$18.5B' },
      { label: 'STI 指数', value: '+6.0%' },
      { label: '雅加达指数 JCI', value: '+8.0%' },
      { label: '置信度', value: '74%' },
    ],
    forecast: { point_estimate: 18.5, unit: 'USD bn', ci_80: [12.0, 24.0], confidence: 0.74, direction: 'up' },
    report_sections: ['执行摘要', '现状评估', '核心发现', '情景分析', '风险清单', '行动建议'],
    scenario_analysis: {
      bull: { label: '牛市 · 区域央行按兵不动', inflow: 24.0, note: '利差维持宽，热钱持续流入，本币走强 3–4%' },
      base: { label: '基准 · 印尼/泰国小幅跟随降息', inflow: 18.5, note: '流入稳健但趋缓，本币升值 2–3%' },
      bear: { label: '熊市 · 全球风险偏好逆转', inflow: 12.0, note: '避险资金回流美元，ASEAN 股汇双弱' },
    },
    decision_core_positions: [
      { department: 'US Federal Reserve (FOMC)', stance: 'Dovish · 触发', supporting_actions: 40, sentiment: 82 },
      { department: 'Monetary Authority of Singapore', stance: 'Supportive · 维持区间', supporting_actions: 34, sentiment: 68 },
      { department: 'Bank Indonesia', stance: 'Mixed · 跟随降息', supporting_actions: 28, sentiment: 55 },
      { department: 'Bank of Thailand', stance: 'Supportive · 观望', supporting_actions: 22, sentiment: 63 },
    ],
    sentiment_timeline: {
      rounds: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
      series: [
        { department: 'US Federal Reserve (FOMC)', points: [70, 72, 75, 78, 80, 82, 82, 83, 83, 82] },
        { department: 'Monetary Authority of Singapore', points: [60, 61, 63, 64, 66, 68, 69, 69, 68, 68] },
        { department: 'Bank Indonesia', points: [58, 57, 56, 55, 54, 55, 55, 54, 55, 55] },
        { department: 'Bank of Thailand', points: [62, 62, 63, 63, 64, 63, 63, 64, 63, 63] },
      ],
    },
  },
};
// Total agents targeted across all factions (= the population the run fills).
const SIM_AGENT_TOTAL = SIM.step3_populate_the_world.target_agents;

// Per-core-organization accent palette. Each core org gets one colour; the
// stakeholder groups it influences are tinted the same, both in the Step-2
// card (a dot) and in the world graph (hub + spokes) — so "who influences
// whom" reads at a glance. Members/agents stay neutral grey.
const ORG_PALETTE = ['#E8A33D', '#3DB0A8', '#8B7FE8', '#E86F9E', '#5B9BD5', '#6BBF59'];
const MEMBER_COLOR = '#9aa3b5';

// Line-style icons for the organization cards (soft-tile look). Keyed by kind;
// `orgIconSvg` maps an org name → the best-fitting glyph.
const ORG_ICONS = {
  bank: '<path d="M3 9.5 12 4l9 5.5"/><path d="M5 10.5v6.5M9 10.5v6.5M15 10.5v6.5M19 10.5v6.5"/><path d="M3.5 20h17"/>',
  coins: '<ellipse cx="12" cy="5.5" rx="7" ry="2.6"/><path d="M5 5.5v9c0 1.4 3.1 2.6 7 2.6s7-1.2 7-2.6v-9"/><path d="M5 10c0 1.4 3.1 2.6 7 2.6s7-1.2 7-2.6"/>',
  briefcase: '<rect x="3" y="7.5" width="18" height="12.5" rx="2"/><path d="M8 7.5V6a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v1.5"/><path d="M3 13h18"/>',
  trend: '<path d="M4 15.5l5-5 3 3 7.5-7.5"/><path d="M15 6h5v5"/>',
  swap: '<path d="M6.5 8.5H18l-3.2-3.2"/><path d="M17.5 15.5H6l3.2 3.2"/>',
  globe: '<circle cx="12" cy="12" r="8"/><path d="M4 12h16"/><path d="M12 4c2.6 2.6 2.6 13.4 0 16M12 4c-2.6 2.6-2.6 13.4 0 16"/>',
  people: '<circle cx="9" cy="9" r="3"/><path d="M3.5 19c0-3 2.5-5.2 5.5-5.2S14.5 16 14.5 19"/><path d="M15.5 6.6a3 3 0 0 1 0 5.8"/><path d="M16 13.9c2.5.3 4.5 2.4 4.5 5.1"/>',
  org: '<rect x="4" y="8" width="16" height="12" rx="2"/><path d="M9 8V5.5A1.5 1.5 0 0 1 10.5 4h3A1.5 1.5 0 0 1 15 5.5V8"/><path d="M9 13h6M9 16.5h6"/>',
  scales: '<path d="M12 4v16"/><path d="M7 20h10"/><path d="M4 8h16"/><path d="M4 8l-2.2 4.5a2.4 2.4 0 0 0 4.4 0z"/><path d="M20 8l-2.2 4.5a2.4 2.4 0 0 0 4.4 0z"/><circle cx="12" cy="5" r="1"/>',
  building: '<rect x="5" y="3" width="14" height="17" rx="1"/><path d="M3.5 20h17"/><path d="M9 7h1.5M13.5 7h1.5M9 11h1.5M13.5 11h1.5M9 15h1.5M13.5 15h1.5"/>',
  factory: '<path d="M3 20h18"/><path d="M4 20V11l5 3.2V11l5 3.2V8l6 3v9"/><path d="M8 20v-3.5M13 20v-3.5"/>',
  box: '<path d="M21 8l-9-4.5L3 8l9 4.5z"/><path d="M3 8v8l9 4.5 9-4.5V8"/><path d="M12 12.5V21"/>',
  cart: '<circle cx="9.5" cy="20" r="1.2"/><circle cx="17" cy="20" r="1.2"/><path d="M3 4h2l2.3 11a1.4 1.4 0 0 0 1.4 1.1h7.6a1.4 1.4 0 0 0 1.4-1.1L20.5 7.5H6"/>',
  bolt: '<path d="M13 2.5 5.5 13H11l-1 8.5L18.5 10H13z"/>',
  leaf: '<path d="M4.5 19.5C3 12 8 5 20 4.5c.5 11-6 16-15.5 15z"/><path d="M9 15c2.2-3.2 5.3-5.4 8.5-6.3"/>',
  megaphone: '<path d="M4 10v4a1 1 0 0 0 1 1h2l4.5 4V5L7 9H5a1 1 0 0 0-1 1z"/><path d="M15 8.5a4 4 0 0 1 0 7"/>',
  target: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="4.2"/><circle cx="12" cy="12" r="1"/>',
  chart: '<path d="M4 4v16h16"/><path d="M8 16v-3.5M12.5 16V9M17 16v-6"/>',
  shield: '<path d="M12 3l7 3v5c0 4.6-3 8.2-7 9.8-4-1.6-7-5.2-7-9.8V6z"/><path d="M9 11.8l2 2 4-4.2"/>',
};
function orgIconSvg(name) {
  const n = (name || '').toLowerCase();
  const has = (re) => re.test(n);
  // Keyword → glyph, bilingual (CN + EN). Order = priority (most specific first)
  // so a name matching several categories gets the most telling icon.
  const kind =
    has(/法务|法律|合同|司法|legal|\blaw\b|contract|counsel|judicial/) ? 'scales'
    : has(/媒体|传播|新闻|舆论|media|press|communicat|journal|broadcast|news/) ? 'megaphone'
    : has(/制造|生产|运营|工厂|车间|manufactur|operations|industrial|producer|factory|plant/) ? 'factory'
    : has(/供应链|采购|物流|库存|仓储|supply|procurement|logistic|inventory|warehouse/) ? 'box'
    : has(/销售|商务|零售|消费者|终端|客户|买家|retail|consumer|household|sales|commerce|customer|buyer/) ? 'cart'
    : has(/能源|电力|电网|燃气|石油|天然气|电|发电|energy|utilit|grid|power|\bgas\b|\boil\b|electric|fuel/) ? 'bolt'
    : has(/环境|气候|绿色|碳|排放|生态|environment|climate|green|carbon|emission|ecolog/) ? 'leaf'
    : has(/战略|情报|研究|智库|策略|policy|strateg|intelligence|research|think.?tank/) ? 'target'
    : has(/监管|政府|部委|议会|国会|当局|regulator|government|\bgov\b|authority|bureau|agency|ministry|council|commission|congress|treasury|财政|央行|reserve|central bank/) ? 'building'
    : has(/金融|投资|基金|资本|证券|分析师|银行|market|financ|invest|\bfund\b|capital|securit|analyst|\bbank\b/) ? 'chart'
    : has(/工会|劳动|劳工|员工|union|labor|labour|workforce|worker|employee/) ? 'people'
    : has(/贸易|出口|进口|外贸|trade|export|import|trader|customs/) ? 'globe'
    : has(/委员会|决策|核心|领导|理事会|executive|committee|board|decision|leadership/) ? 'shield'
    : has(/伙伴|合作|联盟|价值链|partner|alliance|value.?chain|coalition/) ? 'swap'
    : 'org';
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${ORG_ICONS[kind]}</svg>`;
}
// One organization card: soft icon tile + name + count, CORE badge on the core
// orgs, and (for stakeholder groups) a footer linking back to the core org it
// belongs to — tinted the same colour so the relationship stays visible.
function orgCardHtml({ name, color, count, core, parent, unit = 'agents', noCount = false }) {
  // count === null → the real figure hasn't arrived yet (live run): show a
  // spinner, never a fabricated placeholder. noCount → omit the count line
  // entirely (e.g. stakeholder groups, which don't hold agents themselves).
  const countHtml = noCount ? ''
    : `<span class="${NS}-oc-n">${count == null
      ? `<em class="st-oc-load"><span class="st-spin" aria-hidden="true"></span>${unit}</em>`
      : `${count} ${unit}`}</span>`;
  return `
    <div class="${NS}-oc ${core ? `${NS}-oc--core` : ''}" style="--c:${color}">
      ${core ? `<span class="${NS}-oc-core">core</span>` : ''}
      <span class="${NS}-oc-ic">${orgIconSvg(name)}</span>
      <span class="${NS}-oc-name">${_esc(name)}</span>
      ${countHtml}
      ${parent ? `<span class="${NS}-oc-parent"><span class="${NS}-oc-pdot"></span>${_esc(parent)}</span>` : ''}
    </div>`;
}
// Approximate agent headcount per organization (the population that fills the
// world). The demo's core orgs (policymakers) + stakeholder groups sum to
// SIM_AGENT_TOTAL; unknown/edited names fall back to a plausible default.
const ORG_AGENT_COUNT = {
  'US Federal Reserve (FOMC)': 6, 'Monetary Authority of Singapore': 5, 'Bank Indonesia': 5, 'Bank of Thailand': 4,
  'Sovereign funds': 18, 'Global IBs': 16, 'Hedge funds': 20, 'Regional banks': 24, 'FX desks': 12, 'Exporters': 12, 'Retail & media': 28,
};
function orgAgentCount(name, core) {
  const n = (name || '').trim();
  if (ORG_AGENT_COUNT[n] != null) return ORG_AGENT_COUNT[n];
  return core ? 5 : 15;
}

// Line-style persona avatar (DiceBear "notionists", same set the agents/landing
// pages use) — deterministic per name so a given agent always gets one face.
const AVATAR_URL = (name) => `https://api.dicebear.com/7.x/notionists/svg?seed=${encodeURIComponent(name || 'agent')}&backgroundColor=transparent`;

// A pool of substantive opinions (in the SIM's finance context) used to fill
// out each round's Discussion chat with a lively, multi-turn back-and-forth.
const DISC_OPINIONS = [
  '利差窗口打开,我会逐步增配 ASEAN 股票和本币债,但控制单一市场敞口。',
  '若区域央行跟随降息,利差收窄,我把印尼盾多头减半,转向新元资产。',
  '短期波动难免,但估值修复的方向没变,回调反而是加仓机会。',
  '热钱流入偏快,要警惕后段一旦风险偏好逆转的踩踏风险。',
  '散户情绪明显升温,银行股和地产被爆买,顺周期信号需要留意。',
  '我更看重就业和通胀数据,不预设后续降息节奏,仓位保持灵活。',
  '本币温和升值利于压低进口成本,但出口企业的利润会被挤压。',
  '跨境资金都在找收益,ASEAN 的实际利率对长钱仍有吸引力。',
  '干预窗口要备好,但以稳预期为主,不逆势去对抗趋势。',
  '雅加达指数这波修复兑现得差不多了,我先获利了结一部分。',
  '外资净流入能否持续,取决于美元走弱还能维持多久。',
  '中小盘和地产链的弹性更大,但流动性风险也同步放大。',
  '我担心政策沟通不一致,会让市场过度定价宽松。',
  '棕榈油和电子出口对汇率的敏感度不同,得分开来看。',
  '养老金这类长钱在逢低布局,不太在意短期噪音。',
  '对冲基金的仓位已经比较拥挤了,注意反向波动。',
  '本地券商的开户和成交量都在上升,散户确实在进场。',
  '如果 STI 继续走强,被动配置盘会跟着增配新加坡。',
  '我把久期拉长了一点,押注宽松周期还会延续。',
  '汇率波动率下降利于套息交易,但一定要设好止损。',
  '媒体口径偏乐观,这反而让我更谨慎一点。',
  '监管对热钱的表态,会直接影响短端的资金面。',
  '我的判断是资金温和回流,但节奏比市场想的更慢。',
  '保留核心多头,用期权对冲尾部风险,进可攻退可守。',
];

// Local-dev last-resort project for the read-only tabs: the anonymous local
// session has an empty project list, so on localhost we fall back to a real
// on-disk project to show a REAL causal graph out of the box. Override via
// localStorage['loka:studio-project']. Only ever used on localhost, and only
// when nothing else resolves; a missing id simply falls back to mock.
// NOTE: must be a `proj_*` id — the /api/project/<id>/data endpoint only
// serves projects, so a `_run_*` archive id here 404s (was the old default).
// NOTE: no hardcoded default id any more — the old carbon-tax project
// (proj_c0cc5cb39d4c) was a population-angle run with the wrong departments and
// kept auto-loading as the demo. Set localStorage['loka:studio-project'] to a
// good project id to opt in; otherwise localhost read-only tabs stay on mock.
const DEV_FALLBACK_PROJECT = (() => {
  try { return localStorage.getItem('loka:studio-project') || ''; } catch { return ''; }
})();

export function createStudio(onExit, onProfile) {
  const el = document.createElement('div');
  el.className = 'screen flow-screen flow-screen--studio';
  el.id = 'screen-studio';

  // Capture any ?project=<id> from the URL at boot, before the router can
  // rewrite the hash — the robust source for the read-only real data.
  const _bootProjectId = ((window.location.hash || '').match(/project=([^&]+)/) || [])[1];

  _injectStyles();

  // ── State ────────────────────────────────────────────────────────────
  const state = {
    phase: 'scenario',            // scenario | simulating | report
    // 经济模拟 / 个人决策 — chosen with the toggle above the composer, never
    // inferred. Survives start() so a new session keeps the user's last pick.
    simKind: 'personal',
    personal: null,               // personal mode: the profile card's data (analyze-personal → user edits)
    activeSession: null,          // nav rail — which Recents item is loaded (null = current/new)
    role: null,                   // individual | organization
    lens: 'investor',             // active perspective in report
    // Step 3 · Your Perspective — asked only after Step 1/2 exist (the org +
    // stakeholder list) so the picker has real options instead of asking
    // blind. A two-level choice, not a flat list — a scenario can generate
    // many orgs, so "which one" needs its own scrollable picker rather than
    // one giant row of chips:
    //   1. individual or organization?
    //   2a. organization → which one (from decisionCore, or "other — not
    //       listed", since the user's own org may genuinely not appear here)
    //   2b. individual → affiliated with one of these orgs (personal voice,
    //       not the institution's) · an outside professional/observer ·  a
    //       fully independent individual with no institutional standing here
    perspectiveMode: null,            // 'individual' | 'organization'
    perspectiveOrgIdx: null,          // index into whichever list perspectiveEntityKind points at
    perspectiveEntityKind: null,      // 'org' (decisionCore) | 'group' (axes) — which list perspectiveOrgIdx indexes
    perspectiveIndividualKind: null,  // 'affiliated' | 'independent'
    perspectiveOtherText: null,       // free text: "org not listed" detail, or outside-professional detail
    perspectiveText: null,            // final human-readable seat string, derived by _derivePerspective()
    _perspectiveOther: false,         // UI-only: is the "org not listed" text box open
    scenario: '',
    analysisFocus: [],            // collected conversationally, shown in the review card
    // Step 1 · Frame the Core — the user-editable decision core (organizations
    // that drive the outcome) and expansion axes (how we recruit the world).
    // Editable copies of the SIM defaults, mutated in the left Step-1 card.
    decisionCore: [],
    axes: [],
    setupStep: 1,                 // 1 = Organizations · 2 = Stakeholder Groups (left-side intake wizard)
    ready: false,                 // true once the chat Q&A is done — workbench swaps to the review/confirm card
    config: defaultConfig(),
    assumptions: { horizon: 3, delay: 0 },
    resimSeed: 0,                 // bumps on each re-sim to vary numbers
    stageIdx: 0,                  // 0..5 — how many pipeline STAGES are complete
    // Once a run starts the workbench splits into three switchable tabs
    // (process / graph / report). simStarted gates the tab bar; the run
    // auto-advances the active tab, but the user can click freely too.
    simStarted: false,
    tab: 'process',               // process | graph | report
    simProgress: 0,               // 0..1 — Run-the-Simulation animation position (survives tab switches)
    procBuilding: false,          // true while a beat is streaming (shows the live ticker)
    procStartMs: 0,               // beat start timestamp for the elapsed ticker
    agentCards: 0,                // Populate — agent-persona sample cards streamed in so far
    agentGen: 0,                  // Populate — agents generated so far (ramps 0..target for the progress bar)
    agentFilter: 'all',           // Populate — filter the profile grid by faction/group
    agentPageLimit: 60,           // Populate — client-side pagination cap for 1,000-node rosters
    discView: 'all',              // Discussion tab — 'all' (overview) | round number (drill into one round's chat)
    reportOpened: false,          // Report becomes a tab only once opened from its card
    demo: false,                  // Live-demo session — composer is replaced by the demo control bar
    demoReplaying: false,         // true while the paced replay is animating (bar shows "…is replaying")
    feedStep: 0,                  // Run — action-feed lines streamed in so far
    simRound: 0,                  // Run — current simulation round (0..total_rounds)
    lastRun: null,                // snapshot of the config the current analysis was built from
    reports: [],                  // history of generated reports (one per completed analysis)
    activeReport: null,           // id of the report currently shown in the Report tab
    realGraph: null,              // READ-ONLY: real Zep graph {nodes, edges} from a completed project
    realReport: null,             // READ-ONLY: real report {title, sections[], ...} from a completed project
    realProjectId: null,          // the project the real data came from
  };

  // ── LIVE run bridge ────────────────────────────────────────────────────
  // Everything real-backend for an in-session run lives here. The render
  // functions stay untouched: they read through the *Now() helpers below,
  // which return LIVE data while a real run is active and fall back to the
  // SIM demo dataset otherwise (so the walkthrough still works offline).
  const LIVE = {
    pending: false,      // Run clicked, plan/run still in flight (mock beats freeze)
    active: false,       // run_id obtained — timeline events drive the UI
    runId: null,
    personal: {},        // personal mode: step outputs from the timeline (see studio_personal.js)
    cursor: 0,           // timeline event cursor (max consumed event id)
    agentTotal: 0,       // from agents_total
    agentIds: new Set(), // dedup for agent_spawned (marked at enqueue time)
    agentQueue: [],      // spawned-but-not-yet-admitted events (drip pacing)
    agents: [],          // mapped into the SIM sample_agents shape
    world: null,         // world_built → {nodes, edges} for buildWorldGraph()
    // The PLANNED workflow, straight off /workflow/plan. The observatory needs
    // it to draw the nodes that have not started yet: the trace only reports a
    // node once it opens, so without the plan the canvas can only ever show
    // the past and the reader cannot see what the run is about to do.
    dag: null,
    totalRounds: 0,
    roundsMap: new Map(),// round → {round, topics:[...]} accumulated from round_action
    appendedRound: 0,    // last round whose block was appended to the chat card
    axes: [],            // axis_expanded → [{short, count}] real expansion axes
    axisOwner: null,     // snapshot of confirmed short→org-id linkage (Step 2 tree)
    axesUserSeeded: false, // true when state.axes held a USER-confirmed preview
                         // before the live stream began (intake / applyAnalysis).
                         // Decides whether axis_expanded may rebuild state.axes:
                         // false → keep state.axes in sync with the full LIVE.axes
                         // on EVERY event (reattach/reclassify, no preview);
                         // true → never clobber the user's confirmed list.
    allTopics: [],       // chronological topic index (engagement attachment)
    reportSections: [],  // report_section_start/end → [{file, title, done}] distill card rows
    reportTotal: 0,      // report_progress.total_sections (outline length)
    reportProgress: 0,   // report_progress.progress (0-100)
    reportCurrent: '',   // section title being written RIGHT NOW
    projectId: null,     // set on completion — unlocks the real-data tabs
    stopped: false,
    statusAbort: null,   // AbortController for watchLiveStatus's pollRun loop
  };

  // ── Session token ──────────────────────────────────────────────────────
  // A monotonically-increasing id bumped whenever we enter/switch a session
  // (start / goHome / restore / reattach / demo / fresh-run). Async work
  // captures the token at SCHEDULE time and re-checks it before writing state
  // or the DOM — if the user navigated to another session while a slow
  // analyze-topic / intake stream / project load / timer was in flight, the
  // stale continuation is dropped instead of contaminating the new session.
  let sessionToken = 0;
  function newSession() { sessionToken += 1; return sessionToken; }
  const sessionAlive = (tok) => tok === sessionToken;

  // ── Login gate ─────────────────────────────────────────────────────────
  // Studio is reachable while logged out (the landing CTA jumps straight in),
  // but running a simulation, chatting, and viewing the dashboard require an
  // account. Any gated action calls this first: if logged out it opens the
  // login modal and returns false so the caller aborts. (openLoginModal has no
  // onSuccess callback — the user completes login, then repeats the action.)
  function requireLogin() {
    if (isLoggedIn()) return true;
    try { openLoginModal(); } catch (_) { /* modal unavailable — fail safe: still block */ }
    return false;
  }

  // PROACTIVE invite gate — call at the scenario-entry choke points BEFORE any
  // pipeline work fires. Resolves true when the run may proceed, false when the
  // user isn't approved and cancels the modal.
  //
  // CRITICAL: approval is per-USER on the server (users.meta.invite_redeemed),
  // NOT the localStorage code — the backend explicitly ignores the old header.
  // So we ASK THE SERVER: POST /api/auth/check-invite with an empty code is a
  // pure status probe (returns {approved:true} for a redeemed user, consumes
  // nothing). Only when the server says "not approved" do we open the modal,
  // which redeems a real code. Checking localStorage instead was the bug: a
  // stale local code let an un-redeemed user through, the pipeline started, the
  // intake request 403'd, the REACTIVE api.js modal popped over a running
  // workbench, and cancel was swallowed downstream. Gating on the real server
  // state up front means the pipeline never starts unless the user is approved.
  async function requireInvite() {
    try {
      const { authFetch } = await import('../lib/api.js');
      // Empty-code probe: pure status check, redeems nothing (see
      // auth_check_invite — an approved user short-circuits to approved:true).
      const res = await authFetch('/api/auth/check-invite', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code: '' }),
      });
      const body = await res.json().catch(() => ({}));
      if (res.ok && body && body.data && body.data.approved) return true;
    } catch (_) {
      // Status probe failed (network/backend) — fall through to the modal
      // rather than silently allow an un-vetted run.
    }
    // Not approved (or probe failed) → the modal redeems a real code against
    // the server; it only resolves with a code after a successful redemption.
    try {
      const { openInviteModal } = await import('../components/invite_modal.js');
      const code = await openInviteModal();   // redeemed code on success, null on cancel
      return !!code;
    } catch (_) {
      return false;   // modal unavailable — fail closed, don't launch a gated run
    }
  }

  // PROACTIVE concurrency gate — one running simulation per account. Called at
  // the scenario-entry choke points (home + work composers) BEFORE the intake
  // pipeline fires, so a user who already has a run in flight is told UP FRONT
  // instead of walking the whole intake Q&A only to bounce off the backend's
  // 429 (concurrent_run_blocked) at launch. Resolves true when the run may
  // proceed (no active run, the probe failed, or the user chose to stop the
  // existing run and it went terminal), false when the user chose to wait (or
  // the stop failed).
  //
  // Mirrors the backend's own gate (Project.status=='running' for this user):
  // the dashboard's `active` bucket supplies candidates and each is verified
  // against the live status endpoint, since that bucket can hold ZOMBIES (rows
  // stuck at 'running' after a crash) — the same guard reattachLiveRun uses.
  async function requireNoActiveRun() {
    let active = null;
    try {
      const { authFetchJson } = await import('../lib/api.js');
      const dash = await authFetchJson('/api/dashboard');
      const rows = (dash && dash.data && dash.data.active) || [];
      for (const p of rows) {
        if (!p || !p.run_id) continue;
        try {
          const st = await authFetchJson(`/api/workflow/run/${encodeURIComponent(p.run_id)}/status`);
          if (st && st.data && st.data.status === 'running') {
            active = { runId: p.run_id, projectId: p.id, scenario: p.scenario || p.title || '' };
            break;
          }
        } catch (_) { /* status probe failed for this row — not a confirmed blocker */ }
      }
    } catch (_) {
      // Probe failed (network/backend) — don't hard-block here; the backend's
      // own 429 at run-launch is the authoritative backstop.
      return true;
    }
    if (!active) return true;
    return await promptStopOrWait(active);
  }

  // The stop-or-wait modal: one simulation per account, so offer to STOP the
  // running one and start this new scenario, or WAIT for it to finish. Uses
  // the shared confirm modal (same visual language as plan.js / main.js's
  // concurrent-run prompt). Returns true only after the running run has been
  // stopped AND gone terminal (slot freed), so the caller can safely start.
  async function promptStopOrWait(active) {
    const { showConfirmModal } = await import('../components/confirm_modal.js');
    const stop = await showConfirmModal({
      title: 'A simulation is already running',
      body: 'Only one simulation can run per account at a time. Stop the one '
          + 'that is currently running to start this new one, or wait for it '
          + 'to finish.',
      confirmText: 'Stop it & start new',
      cancelText: 'Wait for it to finish',
      tone: 'danger',
      footnote: active.scenario ? `Running: ${String(active.scenario).slice(0, 80)}` : undefined,
    });
    if (!stop) return false;   // user chose to wait — keep the typed text, do nothing
    // Stop the running run and BLOCK until it goes terminal — the backend frees
    // the one-run slot only then, so proceeding earlier would 429 at launch.
    const overlay = document.createElement('div');
    overlay.className = `${NS}-load-overlay`;
    overlay.innerHTML = LOADER_HTML;
    el.appendChild(overlay);
    try {
      await cancelRunAndAwaitTerminal(active.runId);
      // The stopped run is no longer in flight — force-refresh Recents so it
      // reappears as a normal (cancelled) row rather than a pulsing live one.
      loadRecents(true);
      return true;
    } catch (e) {
      console.warn('[studio] stop-active-run failed:', e);
      bubble('sys', '⚠ Could not stop the running simulation — it is still going. Try again in a moment, or cancel it from the Dashboard.');
      return false;
    } finally {
      overlay.remove();
    }
  }

  // Nav-rail identity pill: real signed-in identity when logged in, an explicit
  // "Sign in" prompt when logged out (the fallback "user" label read as a real
  // account). Re-run on login-state changes so the pill updates live.
  function refreshNavIdentity() {
    try {
      const ava = el.querySelector(`#${NS}-nav-ava`);
      const uname = el.querySelector(`#${NS}-nav-uname`);
      const usub = el.querySelector(`#${NS}-nav-usub`);
      if (isLoggedIn()) {
        const disp = getUserDisplay(getUser());
        if (ava) ava.textContent = disp.avatarChar;
        if (uname) { uname.textContent = disp.label; uname.title = disp.title; }
        if (usub) usub.textContent = 'View profile';
      } else {
        if (ava) ava.textContent = '→';
        if (uname) { uname.textContent = 'Sign in'; uname.title = 'Sign in'; }
        if (usub) usub.textContent = 'to run simulations';
      }
    } catch (_) { /* keep placeholders */ }
  }

  function resetLive() {
    if (agentDripTimer) { clearInterval(agentDripTimer); agentDripTimer = null; }
    // Abort any prior status poller so a reattach/restore doesn't leave the
    // previous run's pollRun loop running alongside the new one.
    if (LIVE.statusAbort) { try { LIVE.statusAbort.abort(); } catch (_) {} }
    LIVE.statusAbort = null;
    LIVE.pending = false; LIVE.active = false; LIVE.runId = null; LIVE.cursor = 0;
    LIVE.agentTotal = 0; LIVE.agentIds = new Set(); LIVE.agentQueue = []; LIVE.agents = [];
    LIVE.world = null; LIVE.dag = null; LIVE.totalRounds = 0; LIVE.roundsMap = new Map();
    LIVE.appendedRound = 0; LIVE.axes = []; LIVE.axisOwner = null; LIVE.axesUserSeeded = false; LIVE.allTopics = []; LIVE.reportSections = [];
    LIVE.reportTotal = 0; LIVE.reportProgress = 0; LIVE.reportCurrent = '';
    LIVE.projectId = null; LIVE.stopped = false;
    LIVE.personal = {};   // personal mode: {profile, world, assumptions, decision, report} from the timeline
    LIVE._personalGraphStats = null;
    LIVE.simQueued = false; LIVE.simQueuedMin = 0; LIVE.simQueuedPos = 0;
    _population = null;
    _realProfilesLoaded = false; _realProfilesPromise = null;
  }
  // True from the moment THIS studio instance starts a run until the session is
  // replaced (New simulation / open another) or the run fails. It survives a
  // screen deactivate/reactivate, so returning to Studio mid-run RESUMES the run
  // in place (see resumeOwnedRun) instead of resetting to home + dashboard-
  // reattach — which can't see the run during the planning window (before the
  // backend run/row exists), making a just-started run appear to vanish.
  let _liveRunOwned = false;
  // Halt the live pollers WITHOUT wiping LIVE — used on every navigation exit
  // (back / New simulation / screen deactivate). pollLiveTimeline (guarded by
  // `while (LIVE.active && !LIVE.stopped)`) and watchLiveStatus's pollRun (which
  // early-returns while `LIVE.stopped`) both settle on the next tick, so we
  // stop re-polling the backend and — with the consumeRunEvent guard below —
  // stop writing a departed run's events into whatever view is now on screen.
  // The BACKEND run keeps executing; re-entry rebuilds it via reattachLiveRun
  // (which calls resetLive(), clearing `stopped`), so this never breaks resume.
  function stopLiveRun() {
    LIVE.stopped = true;
    LIVE.active = false;
    LIVE.pending = false;
    // pollLiveTimeline exits via the LIVE.stopped flag above, but pollRun
    // (watchLiveStatus) runs its own while(true) loop that only checks its
    // AbortSignal — without this abort the /status endpoint keeps polling
    // every 2s after navigation. Abort it explicitly.
    if (LIVE.statusAbort) { try { LIVE.statusAbort.abort(); } catch (_) {} LIVE.statusAbort = null; }
    if (agentDripTimer) { clearInterval(agentDripTimer); agentDripTimer = null; }
  }
  const liveOn = () => LIVE.pending || LIVE.active;
  function agentTotalNow() { return LIVE.active && LIVE.agentTotal ? LIVE.agentTotal : (liveOn() && state.config.agents) || SIM_AGENT_TOTAL; }
  function sampleAgentsNow() { return LIVE.active && LIVE.agents.length ? LIVE.agents : SIM.step3_populate_the_world.sample_agents; }
  function totalRoundsNow() { return liveOn() ? (LIVE.totalRounds || state.config.rounds) : SIM.step4_run_the_simulation.total_rounds; }
  function liveRoundGroups() {
    // Rounds with topics OR recorded activity render; truly silent rounds
    // are synthesized as quiet placeholders at the Discussion layer.
    return [...LIVE.roundsMap.keys()].sort((a, b) => a - b)
      .map((r) => LIVE.roundsMap.get(r))
      .filter((g) => g.topics.length || (g.activity && g.activity.length));
  }
  function roundGroupsNow() {
    if (LIVE.active && LIVE.roundsMap.size) return liveRoundGroups();
    // A REAL run with no debate rounds yet (still building the world / rounds
    // not started) must NOT fall back to the demo's mock threads — return empty
    // so the Discussion tab shows an empty/loading state instead. Mock threads
    // are only for the non-live "Live demo".
    if (liveOn()) return [];
    return roundGroups();
  }
  // Real per-org headcount (agents grouped by faction/department); null when
  // no live population or the name doesn't match — caller falls back to mock.
  function liveOrgCount(name) {
    if (!(LIVE.active && LIVE.agents.length)) return null;
    const n = String(name || '').trim().toLowerCase();
    if (!n) return null;
    const c = LIVE.agents.filter((a) => String(a.faction || '').trim().toLowerCase() === n).length;
    return c || null;
  }
  // ── Real discussion threads (post-run) ─────────────────────────────────
  // The timeline's round_action events are a coarse live feed (round often 0,
  // no threading). Once the simulation is on disk, the actions API has the
  // real story: round_num, CREATE_POST/CREATE_COMMENT with content, and
  // engagement rows carrying the TARGET AUTHOR — enough to rebuild proper
  // round → topic → replies threads for the Discussion tab.
  function rebuildRoundsFromActions(actions) {
    const byName = new Map(LIVE.agents.map((a) => [a.name, a]));
    const map = new Map();
    // An author can post in several rounds — keep ALL their topics so an
    // engagement row attaches to the topic nearest BEFORE its own round
    // (attaching to "the author's latest" starved every early-round post
    // of its replies: rounds 2-5 engagement got pulled onto round 6-8 posts).
    const topicsByAuthor = new Map();
    const seenTopicKeys = new Set();
    let lastTopic = null;
    // The API returns actions NEWEST-FIRST; this rebuild assumes
    // chronological flow (engagement can only attach to topics already
    // registered). Unsorted, round-10 likes arrived before any post existed
    // and were all dropped — every topic showed "0 replies". Sort ASC first.
    const ordered = (actions || []).slice().sort((x, y) => {
      const rx = parseInt(x.round_num ?? x.round, 10) || 0;
      const ry = parseInt(y.round_num ?? y.round, 10) || 0;
      if (rx !== ry) return rx - ry;
      const tx = String(x.timestamp || ''), ty = String(y.timestamp || '');
      return tx < ty ? -1 : tx > ty ? 1 : 0;
    });
    ordered.forEach((a) => {
      const parsed = parseInt(a.round_num ?? a.round, 10);
      // Round 0 = OASIS seeding posts (each agent's opening statement).
      // Keep it as its own group instead of folding into Round 1 — folding
      // bloated Round 1 to 40+ topics and mislabeled the seeds.
      const r = Number.isFinite(parsed) && parsed >= 0 ? parsed : 0;
      const args = (a.action_args && typeof a.action_args === 'object') ? a.action_args : {};
      const type = String(a.action_type || a.action || '').toUpperCase();
      const who = a.agent_name || String(a.agent_id || 'agent');
      const content = args.content || args.text || args.quote_content || '';
      let g = map.get(r);
      if (!g) { g = { round: r, topics: [], activity: [] }; map.set(r, g); }
      // Only an original CREATE_POST is a new topic. A QUOTE_POST is engagement
      // WITH someone else's post: its `content` is the quoter's own comment and
      // `who` is the quoter — treating it as a topic mis-attributed the quoted
      // discussion to the wrong speaker ("Convenience Store" authoring a central
      // bank's post). Let it fall through to the engagement branch below, which
      // attaches it to the original post (matched via quoted_content /
      // original_author_name) as a "quoted" reply.
      const isTopic = type === 'CREATE_POST' && content;
      if (isTopic) {
        // The sim logs the same post multiple times — once per platform
        // (twitter + reddit) and the seed batch again on the first active
        // round (observed: R9 repeating all 30 R0 seeds verbatim). Keep the
        // first occurrence only; engagement matches it by content anyway.
        const dupKey = `${who}||${String(content).slice(0, 120)}`;
        if (seenTopicKeys.has(dupKey)) return;
        seenTopicKeys.add(dupKey);
        const prof = byName.get(who);
        const t = {
          round: r,
          agent: {
            name: who,
            faction: (prof && prof.faction) || '',
            is_core: !!(prof && prof.is_core),
            type: (prof && prof.type) || '',
          },
          topic: String(content),
          summary: '',           // real topics have no per-topic LLM summary
          replies: [], replyCount: 0, faces: [], stats: {},
          ts: String(a.timestamp || ''),
        };
        g.topics.push(t);
        const list = topicsByAuthor.get(who) || [];
        list.push(t);
        topicsByAuthor.set(who, list);
        lastTopic = t;
        return;
      }
      // FOLLOW targets a USER, not a post — ledger only. Attaching it to a
      // topic misfiled it (fallback picked the latest topic's author, which
      // rendered as agents "following themselves" and inflated that topic).
      if (/FOLLOW/.test(type)) {
        g.activity.push({
          kind: type, who,
          target: args.target_user_name || a.target_name || '',
          text: '', ts: String(a.timestamp || ''),
        });
        return;
      }
      // Engagement (comment/like/repost/quote-without-content).
      // Best match first: LIKE/REPOST args carry the original post's content
      // — attach to THAT exact topic. Then the target author's nearest topic
      // at-or-before this round. Comments carry no post reference at all →
      // they fall back to the most recent topic (the one under discussion).
      let t = null;
      // Include original_content / quote_content — a QUOTE_POST carries the
      // quoted post's text under those keys (the quoter's own words are in
      // `content`), so match against the original to attach to the right topic.
      const pc = String(args.post_content || args.quoted_content
        || args.original_content || args.quote_content || '').trim().slice(0, 60);
      if (pc) {
        outer: for (const g2 of map.values()) {
          for (const cand of g2.topics) {
            if (cand.topic.startsWith(pc)) { t = cand; break outer; }
          }
        }
      }
      if (!t) {
        const target = args.post_author_name || args.original_author_name
          || args.comment_author_name || a.target_name || '';
        const candidates = topicsByAuthor.get(target) || [];
        for (const c of candidates) { if (c.round <= r) t = c; else break; }
        t = t || candidates[candidates.length - 1];
      }
      t = t || lastTopic;
      // Per-round activity ledger (engagement shows in ITS OWN round).
      g.activity.push({
        kind: type,
        who,
        target: (t && t.agent.name) || args.post_author_name || args.original_author_name || '',
        text: type === 'CREATE_COMMENT' ? String(content) : '',
        ts: String(a.timestamp || ''),
      });
      if (!t) return;
      t.replyCount += 1;
      const lb = actKind(type);
      t.stats[lb] = (t.stats[lb] || 0) + 1;
      if (t.faces.length < 6 && who) t.faces.push(who);
      // A comment or a quote-with-comment both carry the engager's own words —
      // show them as a reply on the original topic (a quote is prefixed so the
      // reader sees it was a quote-reply, not an original post by the quoter).
      if ((type === 'CREATE_COMMENT' || type === 'QUOTE_POST') && content) {
        const body = String(content);
        t.replies.push({ agent: { name: who, faction: '', is_core: false, type: '' }, content: body, ts: String(a.timestamp || '') });
      }
    });
    const cleaned = new Map([...map.entries()]
      .filter(([, g]) => g.topics.length || (g.activity && g.activity.length)));
    if (cleaned.size) LIVE.roundsMap = cleaned;
    return cleaned.size > 0;
  }
  async function loadRealDiscussion(pid) {
    try {
      const { authFetchJson } = await import('../lib/api.js');
      const sims = await authFetchJson(`/api/simulation/list?project_id=${encodeURIComponent(pid)}`);
      const rows = (sims && sims.data && (sims.data.simulations || sims.data)) || [];
      const sid = (Array.isArray(rows) ? (rows[0] || {}) : rows).simulation_id;
      if (!sid) return false;
      const res = await authFetchJson(`/api/simulation/${encodeURIComponent(sid)}/actions?limit=2000`);
      const actions = (res && res.data && res.data.actions) || [];
      if (!actions.length) return false;
      return rebuildRoundsFromActions(actions);
    } catch (e) {
      console.debug('[studio] real discussion threads skipped:', e && e.message);
      return false;
    }
  }
  function isCoreDept(dept) {
    const d = String(dept || '').trim().toLowerCase();
    if (!d) return false;
    return state.decisionCore.some((c) => {
      const nm = String(c.name || '').trim().toLowerCase();
      return nm && (d === nm || d.includes(nm) || nm.includes(d)
        || (c.units || []).some((u) => String(u || '').trim().toLowerCase() === d));
    });
  }
  function mapAgentEvent(d) {
    const dept = d.department || '';
    return {
      id: d.id, name: d.name || String(d.id), type: d.type || 'Agent',
      faction: dept || (d.type || 'Agent'), is_core: isCoreDept(dept),
      // The event already carries the demographic fields and the first
      // ~600 chars of the persona — take them all, so the Population modal
      // is populated MID-RUN; ensureRealProfiles upgrades to the full
      // persona once the project id exists.
      age: d.age || null, gender: d.gender || '', mbti: d.mbti || '',
      country: d.country || '', profession: d.profession || '',
      bio: d.summary || '',
      persona: d.persona || '',
      topics: (Array.isArray(d.interests) && d.interests.length) ? d.interests : undefined,
      node_id: d.node_id || '',   // world hub this agent hangs on (graph layer)
    };
  }
  function accumulateAction(d) {
    // Same attachment algorithm the restored path uses (rebuildRounds…):
    // the old `kind.includes('post')` treated every LIKE_POST/REPOST as a
    // NEW topic — live Discussion showed 69 "topics" and 0 replies until
    // completion rebuilt it.
    const r = d.round ?? d.round_num ?? (LIVE.appendedRound + 1);
    let g = LIVE.roundsMap.get(r);
    if (!g) { g = { round: r, topics: [], activity: [] }; LIVE.roundsMap.set(r, g); }
    if (!g.activity) g.activity = [];
    const kind = String(d.action_type || d.action || '').toUpperCase();
    const who = d.agent_name || d.agent || String(d.agent_id || 'agent');
    const content = String(d.content || d.text || d.message || '');
    const actionId = d.scenario_id == null ? null : d.id;
    // Only CREATE_POST is an original topic. A QUOTE_POST is engagement with
    // another agent's post (its content is the quoter's comment), so it falls
    // through to the engagement branch below — same fix as rebuildRounds…,
    // preventing the quoted discussion being mis-attributed to the quoter.
    if (kind === 'CREATE_POST' && content) {
      // Skip duplicate log entries of the same post (per-platform twins and
      // the seed batch re-logged on the first active round).
      if (LIVE.allTopics.some((x) => actionId ? x.id === actionId : x.agent.name === who && x.topic === content)) return;
      const t = {
        id: actionId,
        round: r,
        agent: { name: who, faction: d.department || '', is_core: isCoreDept(d.department), type: d.type || '' },
        topic: content,
        summary: '',
        replies: [], replyCount: 0, faces: [], stats: {},
        ts: String(d.timestamp || ''),
      };
      g.topics.push(t);
      LIVE.allTopics.push(t);
      return;
    }
    // FOLLOW targets a user, not a post — ledger only, never topic-attached.
    if (/FOLLOW/.test(kind)) {
      g.activity.push({ kind, who, target: d.target_name || '', text: '', ts: String(d.timestamp || '') });
      return;
    }
    // Engagement. For likes/reposts the event content carries the ORIGINAL
    // post's text — match that exact topic. Comments carry only their own
    // text, so fall through to target-author, then the most recent topic.
    let t = null;
    // For a QUOTE_POST the event `content` is the quoter's OWN comment, not the
    // original — match on the quoted post's text (quoted_content/post_content)
    // instead, so it attaches to the right topic. LIKE/REPOST already carry the
    // original text in `content`.
    // A comment that names its post (personal-mode agents reply to one of
    // several same-round storyline posts by the same author) attaches to it.
    const pc = kind === 'CREATE_COMMENT' ? String(d.post_content || '').trim().slice(0, 60)
      : kind === 'QUOTE_POST' ? String(d.quoted_content || d.original_content || d.quote_content || d.post_content || '').trim().slice(0, 60)
      : content.trim().slice(0, 60);
    if (actionId && d.reply_to) t = LIVE.allTopics.find((x) => x.id === d.reply_to) || null;
    if (!t && pc) t = LIVE.allTopics.find((x) => x.topic.startsWith(pc)) || null;
    // A QUOTE_POST names the quoted author in original_author_name; fall back to
    // that when there's no explicit target_name so it attaches to their post.
    const targetName = d.target_name || d.original_author_name || '';
    if (!t && targetName) {
      for (const c of LIVE.allTopics) { if (c.agent.name === targetName && c.round <= r) t = c; }
      if (!t) {
        const byA = LIVE.allTopics.filter((c) => c.agent.name === targetName);
        t = byA[byA.length - 1] || null;
      }
    }
    t = t || LIVE.allTopics[LIVE.allTopics.length - 1];
    // Per-round activity ledger — engagement is visible in ITS OWN round
    // (rounds without new posts used to vanish from the Discussion tab).
    g.activity.push({
      kind,
      who,
      target: (t && t.agent.name) || d.target_name || '',
      text: kind === 'CREATE_COMMENT' ? content : '',
      ts: String(d.timestamp || ''),
    });
    if (!t) return;
    t.replyCount += 1;
    if (!t.stats) t.stats = {};
    const lb = actKind(kind);
    t.stats[lb] = (t.stats[lb] || 0) + 1;
    if (t.faces.length < 6 && who) t.faces.push(who);
    // Comment or quote-with-comment → show the engager's words as a reply on
    // the original topic (quotes prefixed so they read as quote-replies).
    if ((kind === 'CREATE_COMMENT' || kind === 'QUOTE_POST') && content) {
      const body = content;
      t.replies.push({ agent: { name: who, faction: '', is_core: false, type: '' }, content: body, ts: String(d.timestamp || '') });
    }
  }
  const AGENT_CARD_CAP = 6;   // chat card shows a sample; the full crowd lives on the Population tab

  // ── agent_spawned drip ──────────────────────────────────────────────────
  // Admit queued agents at a steady visual rate. Adaptive: a big backlog
  // (reattach replay, burst after a slow poll) drains in ~2.5s, a live
  // trickle goes one at a time. Flushed instantly when the profiles node
  // completes so the beat handoff never waits on the animation.
  let agentDripTimer = null;
  function admitAgent(d) {
    LIVE.agents.push(mapAgentEvent(d));
    _population = null;   // Population tab cache now stale
    state.agentGen = LIVE.agents.length;
    if (state.agentCards < Math.min(AGENT_CARD_CAP, LIVE.agents.length)) {
      state.agentCards = Math.min(AGENT_CARD_CAP, LIVE.agents.length);
      refreshProc2();
    }
  }
  function ensureAgentDrip() {
    if (agentDripTimer) return;
    agentDripTimer = setInterval(() => {
      const q = LIVE.agentQueue;
      if (!q.length) { clearInterval(agentDripTimer); agentDripTimer = null; return; }
      const n = Math.max(1, Math.ceil(q.length / 25));
      for (let i = 0; i < n && q.length; i++) admitAgent(q.shift());
      updateGenBar();
      // Hang the new agents onto the world graph in small waves (the 3D
      // rebuild is too heavy to churn per agent).
      if (LIVE.world && (LIVE.agents.length % 5 === 0 || !q.length)) refreshWorld();
    }, 110);
  }
  function flushAgentQueue() {
    if (agentDripTimer) { clearInterval(agentDripTimer); agentDripTimer = null; }
    if (!LIVE.agentQueue.length) return;
    while (LIVE.agentQueue.length) admitAgent(LIVE.agentQueue.shift());
    updateGenBar();
    if (LIVE.world) refreshWorld();
  }

  function consumeRunEvent(ev) {
    const d = (ev && ev.data) || {};
    switch (ev.type) {
      case 'agents_total':
        LIVE.agentTotal = d.target || d.actual || LIVE.agentTotal;
        if (isPersonal()) {
          LIVE.personal.agents = { ...(LIVE.personal.agents || {}), agents: LIVE.agentTotal };
          bumpPersonal(3);
          break;
        }
        updateGenBar();
        break;
      case 'agent_spawned':
        // Personal runs have ~10 agents, all at once — no drip, no populate
        // card; they go straight onto the Population tab.
        if (isPersonal()) {
          if (d.id == null || LIVE.agentIds.has(String(d.id))) break;
          LIVE.agentIds.add(String(d.id));
          LIVE.agents.push({ ...mapAgentEvent(d), is_core: !!d.is_core });
          _population = null;
          if (state.simStarted && state.tab === 'population') renderWork();
          else if (state.simStarted && state.tab === 'graph'
            && (LIVE.agents.length <= 15 || LIVE.agents.length % 10 === 0)) {
            if (!kgHandle) renderWork();
            else refreshWorld();
          }
          break;
        }
        // Backend emits one event per generated profile, but parallel
        // generation + the 2s timeline poll means they ARRIVE in bursts of
        // dozens. Queue them and admit via the drip timer so the counter,
        // roster cards and graph dots stream in one by one (like the
        // simulation screen's grow-in) instead of popping all at once.
        if (d.id == null || LIVE.agentIds.has(String(d.id))) break;
        LIVE.agentIds.add(String(d.id));
        LIVE.agentQueue.push(d);
        ensureAgentDrip();
        break;
      case 'world_built': {
        // Keep kind/category/authority so buildWorldGraph can colour + size
        // hubs the same way #agents densifies the influence graph (not a
        // flat 3-colour orange/teal/grey marble).
        LIVE.world = {
          nodes: (d.nodes || []).map((n) => ({
            id: `w:${n.id}`,
            rawId: n.id,
            label: n.name || String(n.id),
            name: n.name || String(n.id),
            kind: n.kind || '',
            category: n.category || '',
            authority: n.authority || 0,
            influence: n.influence || 0,
            role: n.role || '',
            summary: [n.role, n.authority != null ? `authority ${n.authority}` : '',
              n.influence != null ? `influence ${n.influence}` : '']
              .filter(Boolean).join(' · '),
          })),
          edges: (d.edges || []).map((e) => ({
            from: `w:${e.from}`, to: `w:${e.to}`,
            label: e.mechanism || e.label || 'influences',
          })),
        };
        // If the graph tab is sitting on the "Forming the world model…"
        // ambience (no graph mounted), swap to the REAL graph now with its
        // grow-in; otherwise just refresh the mounted one.
        if (state.simStarted && state.tab === 'graph' && !kgHandle) renderWork();
        else refreshWorld();
        refreshDimsStatus();
        break;
      }
      case 'sim_queued': {
        // All machine simulation slots (SIM_MAX_CONCURRENT) are busy — this run
        // waits for one. Show a distinct "Queued" badge on the simulation step
        // instead of a stalled 0% round bar. Cleared once a slot is grabbed.
        if (d.cleared) { LIVE.simQueued = false; }
        else { LIVE.simQueued = true; LIVE.simQueuedMin = d.minutes || 0; LIVE.simQueuedPos = d.position || 0; }
        ensureRunSimCard();
        refreshProc3();
        break;
      }
      case 'round_progress': {
        if (isPersonal()) {
          LIVE.totalRounds = d.total || LIVE.totalRounds;
          LIVE.appendedRound = Math.max(LIVE.appendedRound, d.round || 0);
          state.simRound = LIVE.appendedRound;
          LIVE.personal.agents = { ...(LIVE.personal.agents || {}), round: d.round, total: d.total };
          if (state.simStarted && (state.tab === 'record' || state.tab === 'run')) renderWork();
          break;
        }
        LIVE.simQueued = false;   // rounds are streaming → no longer queued
        LIVE.totalRounds = d.total || LIVE.totalRounds;
        const cur = d.round ?? d.current ?? 0;
        const advanced = cur > LIVE.appendedRound;
        while (LIVE.appendedRound < cur) {
          LIVE.appendedRound += 1;
          state.simRound = LIVE.appendedRound;
        }
        updateRoundBar();
        // Refresh the Step-4 card once per round so its stat line + headline
        // topics grow live, instead of staying empty until completion. The old
        // per-round guard keyed on LIVE.roundsMap.get(thatRound), but live
        // round_action events often carry round 0 (see accumulateAction), so
        // the topics pile into the round-0 group and get(1)/get(2)/… missed —
        // the card never refreshed mid-run. proc3Html aggregates topics across
        // ALL round groups, so a plain refresh surfaces them wherever they
        // landed. Gate on any accumulated topic so we don't churn empty cards.
        if (advanced && procCard3El && LIVE.roundsMap.size) refreshProc3();
        // Step 4 just hit 100% — surface the Step 5 loading card immediately.
        // The sim node_completed (which normally opens it) can be minutes away
        // while graph construction runs, so key off the round bar instead.
        if (LIVE.totalRounds > 0 && state.simRound >= LIVE.totalRounds) openDistillPending();
        // If the user is watching the Discussion tab, refresh it once per round
        // so debates stream in progressively (empty state → rounds appear).
        if (state.simStarted && state.tab === 'record') renderWork();
        break;
      }
      case 'round_action': {
        const firstData = !LIVE.roundsMap.size;
        accumulateAction(d);
        // If the user is parked on the Discussion tab's "No debates yet"
        // waiting state, the first real action swaps it for the live rounds.
        if (firstData && LIVE.roundsMap.size && state.tab === 'record') {
          try { renderWork(); } catch (_) { /* next tab switch re-renders */ }
        }
        break;
      }
      case 'topic_classified': {
        // Carries the confirmed decision-core structure. For a LIVE run this
        // echoes what the user already edited (harmless); for a RESTORED
        // session it's the source of truth for core-org names and badges.
        const structure = Array.isArray(d.structure) ? d.structure : [];
        // Stash it as the session's analysis too, so a restored session's
        // "Update & replay" sends this REAL structure instead of forcing the
        // backend to re-analyze from scratch (startRealRun skips
        // topic_analysis whenever state._analysis is empty and untouched).
        if (!state._analysis && (structure.length || d.angle)) {
          state._analysis = { angle: d.angle, summary: d.summary || '', marginals: {}, structure };
        }
        if (structure.length) {
          state.decisionCore = structure.map((s, i) => ({
            id: `o${i + 1}`, name: s.name || '', role: s.mandate || '',
            units: Array.isArray(s.children) ? s.children.slice() : [],
          }));
          state._orgSeq = state.decisionCore.length;
          try { if (groupsCardEl) recordGroupsCard(); } catch (_) { /* card refresh is cosmetic */ }
        }
        break;
      }
      case 'axis_expanded':
        // Per-axis stakeholder counts from the backend. Upsert into LIVE.axes
        // for sizes, but NEVER replace state.axes with only the arrived
        // subset — that shrank preview "12 groups" down to "1 group" mid-run.
        // When the user already confirmed groups in intake, keep that list
        // and just refresh counts; only rebuild state.axes when it was empty
        // (reclassify / restored run with no preview).
        if (d.short_name) {
          if (!LIVE.axisOwner) {
            LIVE.axisOwner = {};
            state.axes.forEach((a) => {
              const k = (a.short || '').trim().toLowerCase();
              if (k && a.by) LIVE.axisOwner[k] = a.by;
            });
          }
          const ownerOf = (s) => {
            const t = String(s || '').trim().toLowerCase();
            if (!t) return null;
            if (LIVE.axisOwner[t] != null) return LIVE.axisOwner[t];
            const hit = Object.keys(LIVE.axisOwner).find((k) => k.startsWith(t) || t.startsWith(k));
            return hit ? LIVE.axisOwner[hit] : null;
          };
          const short = String(d.short_name);
          const count = d.count || 0;
          const key = short.trim().toLowerCase();
          // The backend now echoes each axis's owner (core org NAME) on the
          // event. On a REATTACH there's no confirmed preview to seed
          // LIVE.axisOwner from — this is the only source of the group→org
          // linkage — so resolve the name to an org id (decisionCore is already
          // rebuilt from the replayed structure by the time axes arrive) and
          // cache it. Empty owner / no match leaves the cache untouched, so a
          // later fuzzy match or preview seed still wins.
          if (d.owner) {
            const on = String(d.owner).trim().toLowerCase();
            const oc = state.decisionCore.find((c) => (c.name || '').trim().toLowerCase() === on)
              || state.decisionCore.find((c) => {
                const n = (c.name || '').trim().toLowerCase();
                return n && (n.includes(on) || on.includes(n));
              });
            if (oc) LIVE.axisOwner[key] = oc.id;
          }
          const hitLive = LIVE.axes.find((a) => {
            const k = (a.short || '').trim().toLowerCase();
            return k === key || k.startsWith(key) || key.startsWith(k);
          });
          if (hitLive) hitLive.count = count;
          else LIVE.axes.push({ short, count });

          // Sync state.axes from the FULL current LIVE.axes on EVERY event when
          // there's no user-confirmed preview (reattach/reclassify). The old
          // `state.axes.some(...)` guard latched true after the first event
          // copied a 1-entry LIVE.axes in, freezing state.axes at 1 group while
          // LIVE.axes grew to N — that was the reattach "1 group / Ecosystem-
          // wide" collapse. axesUserSeeded is decided ONCE before the stream, so
          // a confirmed intake list is still never clobbered (only counts update).
          if (!LIVE.axesUserSeeded) {
            state.axes = LIVE.axes.map((a) => ({
              short: a.short, desc: '', eg: '', by: ownerOf(a.short),
            }));
          }
          try { if (dimsCardEl) recordDimsCard(); } catch (_) { /* card refresh is cosmetic */ }
        }
        break;
      case 'personal_profile':
        // A reattached run arrives with whatever mode the shell was in —
        // the first personal event is proof of what this run is.
        adoptPersonalMode();
        LIVE.personal.card = normalizeCard(d);
        if (!LIVE.personal.agents) LIVE.personal.agents = {};
        bumpPersonal(1);
        break;
      case 'personal_safety':
        bubble('sys', `⚠ ${_esc(d.message || '')}`);
        break;
      case 'agents_done': {
        LIVE.personal.agents = { ...(LIVE.personal.agents || {}), ...d, done: true };
        const view = personalRunPresentation(LIVE.personal);
        if (view.record) {
          const stats = view.stats.map(({ n, label }) => `${n} ${label}`).join(' · ');
          bubble('sys', `✓ ${_esc(view.stages[3].name)} complete${stats ? ` · ${_esc(stats)}` : ''}. Summarizing results…`);
        } else {
          const moved = Object.values(d.calibration || {}).filter((c) => Math.abs(c.after - c.before) > 1e-9).length;
          const checks = (d.verification || []).length;
          const result = d.exploration
            ? `${checks} condition${checks === 1 ? '' : 's'} to verify`
            : `${moved} assumption${moved === 1 ? '' : 's'} adjusted`;
          bubble('sys', `✓ ${d.agents} agents played ${d.rounds} rounds in ${d.storylines} storylines (${d.calls} model calls)`
            + ` · ${result}. See the <strong>Agents</strong> and <strong>Discussion</strong> tabs.`);
        }
        bumpPersonal(4);
        if (state.simStarted && state.tab === 'graph') {
          if (!kgHandle) renderWork();
          else refreshWorld();
        }
        break;
      }
      case 'self_world_built': {
        LIVE.personal.world = d;
        const n = (d.nodes || []).filter((x) => x.kind !== 'self').length;
        bubble('sys', personalRunPresentation(LIVE.personal).record
          ? '✓ Mapped the context for this run.'
          : `✓ Mapped the person's world — ${n} people, organisations and forces around the decision.`);
        bumpPersonal(2);
        if (state.simStarted && state.tab === 'graph') {
          if (!kgHandle) renderWork();
          else refreshWorld();
        }
        break;
      }
      case 'assumptions_ready': {
        LIVE.personal.assumptions = d;
        const pr = d.params || {};
        const cur = (LIVE.personal.card || {}).currency || 'USD';
        if (d.template === 'experiment') {
          bubble('sys', '✓ Controlled experiment pool ready — subjects balanced across factor cells and randomly shuffled per evaluator. Running independent blind screenings…');
        } else if (d.template === 'survey') {
          bubble('sys', '✓ Synthetic audience panel stratified by segment quotas. Polling virtual respondents for intent, WTP, and verbatim feedback…');
        } else if (d.template === 'sandbox') {
          bubble('sys', '✓ Interactive multi-round sandbox world initialized. Running strategic actor rounds with strict state clearing…');
        } else if (d.template === 'generic') {
          const est = Object.values(pr).filter((p) => p.source_kind !== 'user').length;
          bubble('sys', `✓ Decision model built — ${Object.keys(pr).length} parameters (${est} estimated), `
            + `${(d.events || []).length} uncertain events, looking ${d.horizon_months} months ahead`
            + `${d.sources ? '' : ' (model estimates — no web sources this run)'}. Casting the agents…`);
        } else {
          const base = pr.base_success_rate ? fmtPct(pr.base_success_rate.value) : '—';
          const burn = (d.filled_profile || {}).monthly_burn;
          bubble('sys', `✓ Assumptions set — a typical attempt like this works ${base} of the time`
            + `${burn ? `; monthly living cost not given, estimated at ${fmtMoney(burn, cur)}` : ''}`
            + `${d.sources ? '' : ' (model estimates — no web sources this run)'}. Casting the agents…`);
        }
        bumpPersonal(3);
        break;
      }
      case 'decision_ready': {
        LIVE.personal.decision = personalDecisionFromResult(d, LIVE.personal.card);
        const { countLabel, name, record, resultDetail } = personalRunPresentation(LIVE.personal);
        if (record) {
          bubble('sys', `✓ <strong>${_esc(countLabel)}</strong>${resultDetail ? ` · ${_esc(resultDetail)}` : ''}. Writing the report…`);
        } else if (d.template === 'generic') {
          const lbl = Object.fromEntries((d.options || []).map((o) => [o.id, o.label]));
          const pb = d.p_best || {};
          const most = Object.keys(pb).sort((a, b) => pb[b] - pb[a])[0];
          const E = d.ensemble;
          const head = `✓ ${_esc(countLabel)}${E && d.sims_total != null ? ` across ${E.n} independently built models` : ''}`;
          const agree = E ? (E.stable ? ` All ${E.n} models agree.` : ' The leading option varies across models.') : '';
          bubble('sys', d.fixed_cash_schedule || pb[d.best] == null ? `${head}. Writing the report…` : most && most !== d.best
            ? `${head} — nearly a tie: <strong>${_esc(lbl[d.best] || '')}</strong> has the higher average score, `
              + `<strong>${_esc(lbl[most] || '')}</strong> is better in <strong>${fmtPct(pb[most])}</strong> of them.${agree} Writing the report…`
            : `${head} — <strong>${_esc(lbl[d.best] || '')}</strong> comes out ahead in `
              + `<strong>${fmtPct(pb[d.best])}</strong> of them.${agree} Writing the report…`);
        } else if (d.template === 'repeat_attempt') {
          const count = countLabel !== name ? `${_esc(countLabel)} · ` : '';
          bubble('sys', `✓ ${count}estimated success rate for the next attempt: <strong>${fmtPct(d.p_success)}</strong>. Writing the report…`);
        }
        bumpPersonal(5);
        break;
      }
      case 'report_ready':
        LIVE.personal.report = d;
        bumpPersonal(5);
        break;
      case 'node_started': {
        if (isPersonal()) break;
        // The populate card appears when the backend actually starts
        // generating agents — not minutes earlier at Run-click (a 0/100 bar
        // hanging through stakeholder expansion read as a stall).
        const nid = String(ev.node_id || '').toLowerCase();
        if (/profile|populat/.test(nid) && !procCard2El) {
          state.agentCards = 0; state.agentGen = 0;
          procCard2El = newProcCard(3);
          refreshProc2();
          refreshDimsStatus();   // stage-2 footer flips ✓ (handover complete)
        }
        break;
      }
      case 'node_completed': {
        if (isPersonal()) break;
        const nid = String(ev.node_id || '').toLowerCase();
        // Stakeholder expansion done → Stage 2 (Stakeholder Groups) complete,
        // Stage 3 (Populate the World: ontology → world → agents) active.
        if (/stakeholder/.test(nid) && state.stageIdx < 2) { state.stageIdx = 2; updateProgressHeader(); refreshDimsStatus(); }
        else if (/ontolog|world/.test(nid)) refreshKgOverlay();
        else if (/profile|populat/.test(nid)) populateDoneLive();
        else if (/simulation|sim_run/.test(nid)) runSimDoneLive();
        break;
      }
      case 'report_section_start': {
        // Distill process card (C1, design approved): one row per report
        // section as the writer reaches it — fills the ~10-minute report
        // beat that used to be a silent gap in the left column.
        const f = d.section_file || d.title || `s${LIVE.reportSections.length}`;
        if (!LIVE.reportSections.some((s) => s.file === f)) {
          LIVE.reportSections.push({ file: f, title: d.title || f, done: false });
        }
        if (!procCard4El) procCard4El = newProcCard(5);
        refreshProc4();
        break;
      }
      case 'report_section_end': {
        const s = LIVE.reportSections.find((x) => x.file === (d.section_file || ''));
        if (s && !s.done) { s.done = true; refreshProc4(); }
        break;
      }
      case 'report_progress':
        LIVE.reportProgress = Math.max(LIVE.reportProgress, d.progress || 0);
        LIVE.reportTotal = d.total_sections || LIVE.reportTotal;
        LIVE.reportCurrent = d.current_section || '';
        if (!procCard4El && state.stageIdx >= 4) procCard4El = newProcCard(5);
        refreshProc4();
        break;
      case 'node_failed':
        bubble('sys', `⚠ <strong>${_esc(ev.node_id || 'step')}</strong> failed: ${_esc(String(d.error || 'unknown error').slice(0, 240))}`);
        break;
      default:
        break;
    }
  }
  // Mirrors the mock populate-timer's completion block (kept in sync by hand).
  function populateDoneLive() {
    flushAgentQueue();            // the beat is over — admit any queued agents now
    // Already past populate (completion poll ran ahead of the replay, or a
    // restore closed the beats): the handoff below is a no-op, but the Step-4
    // card it normally creates still has to exist.
    if (state.stageIdx >= 3) { ensureRunSimCard(); return; }
    state.agentGen = Math.max(state.agentGen, LIVE.agents.length);
    state.stageIdx = 3;
    updateProgressHeader();
    refreshDimsStatus();          // stage-2 footer flips done if it hasn't yet
    refreshProc2();
    refreshWorld();               // final wave: every agent on the graph
    refreshKgOverlay();
    // Freezing (Graph.pauseAnimation) is a MOCK-flow optimisation — it kills
    // all interaction (drag/zoom/click render no frames), which on live runs
    // left the Causal Graph dead until a tab switch remounted it.
    if (!liveOn() && kgHandle) kgHandle.pause();
    // Restored sessions pre-create the rounds card so replayed round events
    // have a DOM target — don't stack a duplicate on top of it.
    if (!procCard3El) startRunSim();
  }
  // Mirrors the mock run-timer's completion block.
  function runSimDoneLive() {
    flushAgentQueue();            // safety: no queued agents past the sim beat
    ensureRunSimCard();           // Step 4 exists even when its beat was skipped
    if (state.stageIdx >= 4) { openDistillPending(); return; }
    // Flush any rounds whose block hasn't been appended yet.
    liveRoundGroups().forEach((g) => {
      if (g.round > LIVE.appendedRound && procCard3El) { LIVE.appendedRound = g.round; appendRoundBlock(g); }
    });
    state.simRound = totalRoundsNow();
    state.stageIdx = 4;
    updateProgressHeader();
    updateRoundBar();
    if (procCard3El) {
      const card = procCard3El.querySelector(`.${NS}-proc`);
      if (card) card.classList.add(`${NS}-proc--done`);
      const icon = procCard3El.querySelector(`.${NS}-proc-head i`);
      if (icon) icon.textContent = '✓';
    }
    // Open the Distill card right away (empty "synthesizing…" state) so the
    // report-generation minutes have a visible home in the thread.
    openDistillPending();
  }
  // Open the Distill (Step 5) card in its "synthesizing…" loading state. Called
  // both when the simulation NODE completes AND the moment the round bar hits
  // 100% (round_progress) — the sim node_completed can lag the final round by
  // minutes (graph construction sits between), and without this the left column
  // sat at "Step 4 · 100%" with no Step 5 card for that whole gap.
  function openDistillPending() {
    if (LIVE.active && !procCard4El) { procCard4El = newProcCard(5); refreshProc4(); }
  }
  // Distill process card — one row per report section, live-updating as the
  // writer reaches/finishes each one. Reuses the setup-card row classes so
  // it reads as part of the same pipeline visual language.
  function proc4Html() {
    const secs = LIVE.reportSections;
    const done = state.stageIdx >= STAGES.length;
    // Section titles read "Label: long description" — split into a bold label
    // and a lighter sub-line for a clean report table-of-contents look.
    const splitTitle = (title) => {
      const i = (title || '').indexOf(':');
      return i > 0
        ? { label: title.slice(0, i).trim(), desc: title.slice(i + 1).trim() }
        : { label: (title || '').trim(), desc: '' };
    };
    const secRow = (s, n, isDone, writing) => {
      const { label, desc } = splitTitle(s.title || s);
      return `
      <div class="${NS}-rsec ${isDone ? 'is-done' : ''}">
        <span class="${NS}-rsec-no">${String(n).padStart(2, '0')}</span>
        <div class="${NS}-rsec-main">
          <b class="${NS}-rsec-title">${_esc(label)}</b>
          ${desc ? `<span class="${NS}-rsec-desc">${_esc(desc)}</span>` : ''}
        </div>
        <span class="${NS}-rsec-mark">${isDone ? '✓' : (writing ? `<span class="${NS}-spin" aria-hidden="true"></span>` : '')}</span>
      </div>`;
    };
    let rows = secs.map((s, i) => secRow(s, i + 1, done || s.done, false)).join('');
    // The section being written RIGHT NOW gets a live loading row — its
    // file only lands (and joins the list above) once it's finished, so
    // without this the card looked complete while sections were coming.
    const cur = (LIVE.reportCurrent || '').trim();
    const curKnown = cur && secs.some((s) => s.title.includes(cur) || cur.includes(s.title));
    if (!done && cur && !curKnown) {
      rows += secRow({ title: cur }, secs.length + 1, false, true);
    }
    rows = rows ? `<div class="${NS}-rsecs">${rows}</div>` : '';
    const doneCount = secs.filter((s) => s.done).length;
    // Denominator: the OUTLINE's planned total (6 sections) — counting only
    // landed files read as "4/4 done" while two more were still coming.
    const total = LIVE.reportTotal || Math.max(secs.length, doneCount);
    const pct = done ? 100 : Math.min(99, Math.round(LIVE.reportProgress));
    // Numeric progress bar only once the outline is known (total > 0). Before
    // that — the gap right after Step 4 — a "0/0 · 0%" bar reads as broken, so
    // the empty state below carries an indeterminate spinner instead.
    const bar = done || total <= 0 ? '' : `
      <div class="${NS}-gen" style="margin-top:8px;">
        <div class="${NS}-gen-lbl">Writing the report <b>${doneCount} / ${total} sections</b> · ${pct}%</div>
        <div class="${NS}-gen-bar"><span style="width:${pct}%"></span></div>
      </div>`;
    return `
      <div class="${NS}-proc ${done ? `${NS}-proc--done` : ''}">
        <div class="${NS}-proc-head"><i>${done ? '✓' : '◷'}</i><span>${stepLabel('distill')}</span></div>
        ${rows || `<div class="${NS}-scard-empty"><span class="${NS}-spin" aria-hidden="true"></span>Synthesizing the whole run into the report…</div>`}
        ${bar}
        ${done && secs.length ? `<div class="${NS}-rsec-ready"><span class="${NS}-rsec-ready-ic">✓</span>Report ready · ${secs.length} sections</div>` : ''}
      </div>`;
  }
  function refreshProc4() {
    if (procCard4El) { procCard4El.innerHTML = proc4Html(); toBottom(); }
    // As soon as distill finishes writing, surface the Report tab — don't
    // wait for the user to notice the chat card.
    const doneCount = LIVE.reportSections.filter((s) => s.done).length;
    if (state.stageIdx >= STAGES.length
      || (LIVE.reportTotal > 0 && doneCount >= LIVE.reportTotal)) {
      try { revealReportTab(); } catch (_) { /* defined later in boot; ok */ }
    }
  }
  async function pollLiveTimeline() {
    while (LIVE.active && !LIVE.stopped) {
      try {
        const batch = await fetchRunTimeline(LIVE.runId, LIVE.cursor);
        // The await above can resolve AFTER stopLiveRun() flipped the flag (user
        // navigated away mid-fetch) — drop this late batch so it doesn't write a
        // departed run's events into whatever view is now on screen. NOTE: the
        // guard lives HERE, not inside consumeRunEvent, because restoreSession /
        // reattach legitimately replay events while LIVE.stopped is true.
        if (LIVE.stopped) break;
        const evs = (batch && batch.events) || [];
        evs.forEach((ev) => { try { consumeRunEvent(ev); } catch (e) { console.warn('[studio] event skipped:', e); } });
        if (batch && batch.cursor != null) LIVE.cursor = batch.cursor;
        else if (evs.length) LIVE.cursor = Math.max(LIVE.cursor, ...evs.map((e) => e.id || 0));
      } catch (_) { /* transient poll error — keep going */ }
      await new Promise((r) => { setTimeout(r, 2000); });
    }
  }
  function watchLiveStatus() {
    const rid = LIVE.runId;
    const startedTok = sessionToken;   // pin the session for the 12s completion watchdog
    // AbortController so stopLiveRun() can actually halt pollRun's own loop
    // (it polls /status independently of pollLiveTimeline's LIVE.stopped gate).
    const ctrl = (typeof AbortController !== 'undefined') ? new AbortController() : null;
    LIVE.statusAbort = ctrl;
    pollRun(rid, (s) => {
      // Session restarted onto a different run → this poller is stale.
      if (!s || LIVE.stopped || LIVE.runId !== rid) return;
      // Grab the project id as SOON as the status carries it (world_building
      // mints it minutes before completion) — real profiles / discussion
      // fetches need it mid-run.
      if (s.project_id && !LIVE.projectId) LIVE.projectId = s.project_id;
      if (s.status === 'completed') {
        LIVE.stopped = true;
        LIVE.projectId = s.project_id || LIVE.projectId || null;
        // Stamp the finished project onto the URL so a refresh (or a
        // shared/bookmarked link) restores THIS session via restoreSession
        // instead of degrading to the read-only fallback. replaceState —
        // no extra history entry.
        if (LIVE.projectId) {
          try {
            history.replaceState(history.state, '',
              `#studio?project=${encodeURIComponent(LIVE.projectId)}`);
          } catch (_) { /* sandboxed iframes reject history calls */ }
          // The finished run is a project now — retire the in-flight entry
          // and surface the real project row (force past the short cache).
          dropLiveRecent();
          state.activeSession = LIVE.projectId;
          loadRecents(true);
        }
        // Close out any beats the event stream didn't finish, then let the
        // existing completion chain (summary bubble + report card) run.
        // LIVE.active stays true: the *Now() helpers must keep serving the
        // real data after completion (tab switches would otherwise fall back
        // to the SIM mock); the pollers already exited via LIVE.stopped.
        // Every step is exception-guarded and finish() is idempotent with a
        // watchdog: this branch runs EXACTLY ONCE (LIVE.stopped gates any
        // retry), so a single throw here used to freeze the page at 99%.
        if (!isPersonal()) {
          try { populateDoneLive(); } catch (e) { console.warn('[studio] populateDoneLive failed:', e); }
          try { runSimDoneLive(); } catch (e) { console.warn('[studio] runSimDoneLive failed:', e); }
        }
        let finished = false;
        const finish = () => {
          if (finished) return;
          finished = true;
          // Drop the finalizer if the user started a different session during
          // enrichment / the 12s watchdog window — otherwise it forces the new
          // session into report phase with this run's summary + report card.
          if (!sessionAlive(startedTok)) return;
          try { startRunSimDone(); } catch (e) { console.warn('[studio] run finalizer failed:', e); }
          // loadRealDiscussion (awaited before this runs) rebuilt the rounds
          // from the actions API with correct round_num/threading — repaint the
          // Step-4 card so its final stat line + headlines reflect that precise
          // data, not the coarser live-event tallies the mid-run refreshes used.
          if (isPersonal()) return;
          try { refreshProc3(); } catch (e) { console.warn('[studio] sim card refresh failed:', e); }
          try { refreshProc4(); } catch (e) { console.warn('[studio] distill refresh failed:', e); }
        };
        if (LIVE.projectId) {
          // Real report/graph for the output tabs + real discussion threads
          // (round/topic/replies from the actions API) for the Record tab.
          Promise.allSettled([loadRealData(),
            isPersonal() ? Promise.resolve() : loadRealDiscussion(LIVE.projectId)])
            .then(finish, finish);
          // Watchdog: even if the enrichment hangs, the run STILL completes
          // in the UI (tabs lazily reload real data on their own).
          setTimeout(finish, 12000);
        } else finish();
      } else if (s.status === 'failed' || s.status === 'cancelled' || s.status === 'interrupted') {
        LIVE.stopped = true; LIVE.active = false;
        el.classList.remove(`${NS}-running`);
        dropLiveRecent();   // the run never became a project
        bubble('sys', `⚠ The run ${_esc(s.status)}${s.error ? `: ${_esc(String(s.error).slice(0, 240))}` : ''}. Adjust the setup and run again.`);
        showReviewForm();
      }
    }, { intervalMs: 3000, signal: ctrl ? ctrl.signal : undefined }).catch((e) => {
      // pollRun rejects when the run lands failed/cancelled (incl. a cancel
      // WE requested) or when stopLiveRun() aborts the signal on navigation —
      // the callback above already handled the UI in the terminal cases.
      console.debug('[studio] status poll ended:', e && e.message);
    });
  }
  async function startRealRun() {
    // Reserved run_id from the eager /plan below — held here so the catch can
    // clean it up if the run never actually starts.
    let reservedRunId = null;
    try {
      // The backend trusts a provided topic_analysis VERBATIM (no
      // re-classification), so only send the structure when it's real:
      // the landed analysis, or something the user hand-edited. If the
      // analysis failed/timed out and the template sat untouched, send
      // nothing — the run's first node re-analyzes the topic itself.
      const a = state._analysis;
      // Group→org linkage travels to the run as axis_owners (org NAME per axis,
      // "" = unassigned), index-aligned with `axes`. The run node echoes it back
      // in each axis_expanded event so a mid-run REATTACH — which clears
      // state.axes and has no confirmed preview to rebuild ownership from — can
      // still group the Step-2 card under the right org instead of collapsing to
      // a flat "Stakeholder groups" list. `by` holds the org id; map it to name.
      const _keptAxes = state.axes.filter((x) => (x.short || '').trim());
      const orgNameById = (id) => (state.decisionCore.find((c) => c.id === id) || {}).name || '';
      const topicAnalysis = (a || state._structEdited) ? {
        angle: (a && a.angle) || 'market',
        suggested_angle: (a && a.angle) || 'market',
        summary: (a && a.summary) || '',
        marginals: (a && a.marginals) || {},
        // Geography anchor. This object is REBUILT field by field (not spread
        // from `a`), so any field not named here is dropped before it can ride
        // the DAG — which is exactly how `countries` went missing in 60/60
        // shipped runs and left the report layer calibrating an Abu Dhabi
        // hospital against US Medicare. Add new analysis fields HERE too.
        countries: (a && a.countries) || [],
        structure: state.decisionCore
          .filter((c) => (c.name || '').trim())
          .map((c) => ({ name: c.name, mandate: c.role || '', children: (c.units || []).filter(Boolean) })),
        axes: _keptAxes
          .map((x) => (x.desc ? `${x.short}: ${x.desc}${x.eg ? `（${x.eg}）` : ''}` : x.short)),
        axis_owners: _keptAxes.map((x) => orgNameById(x.by)),
      } : null;
      const dag = isPersonal() ? await planWorkflow({
        question: state.scenario,
        mode: 'sandbox',
        simKind: 'personal',
        personalProfile: personalPayload(state.personal || emptyPersonal(state.scenario)),
        eagerRun: true,
      }) : await planWorkflow({
        question: state.scenario,
        mode: 'sandbox',
        agentCount: state.config.agents,
        maxRounds: state.config.rounds,
        timeHorizon: state.config.horizon,
        confidenceLevel: +state.config.confidence || 80,
        scenarioMode: state.config.mode,
        economicModels: state.config.models,
        analysisFocus: state.analysisFocus,
        // "Who's asking?" → report framing (personal vs institutional
        // recommendations). Defaults to individual when the user skipped it.
        audience: state.role === 'organization' ? 'organization' : 'individual',
        // Step 3's specific seat (see _derivePerspective) — the detail behind
        // the coarse audience split above. Empty when Step 3 was skipped.
        perspective: state.perspectiveText || '',
        topicAnalysis,
        // Reserve the run (placeholder row + one-run slot + heartbeat) NOW,
        // before this planning call runs — so the dashboard shows the run and a
        // mid-plan reattach can find it during the whole planning window.
        eagerRun: true,
      });
      // Shape guard: a {success:true, data:null} response makes planWorkflow
      // return null — reading dag.workflow_id would TypeError (or send an
      // undefined workflow_id downstream). Fail loud with a clear message.
      if (!dag || !dag.workflow_id) throw new Error('plan returned no workflow_id');
      // Capture the reserved run_id and strip it off the DAG before /run
      // validates the DAG (keep the run_id out of the WorkflowDAG schema).
      reservedRunId = dag.run_id || null;
      if (dag.run_id) delete dag.run_id;
      // Hand the plan to the observatory before the run starts, so its canvas
      // opens with all N nodes (the ones ahead drawn as pending) instead of
      // growing one card at a time with no sense of what is coming.
      LIVE.dag = dag;
      // Adopt the reserved id NOW so a reattach/resume during the brief window
      // before runWorkflow returns already points at the real backend run.
      if (reservedRunId) LIVE.runId = reservedRunId;
      // A just-cancelled run can take a beat to release the one-run-per-
      // account slot — retry a single 429 once before surfacing it. Detect
      // 429 by the structured status/code (runWorkflow sets e.status and, for
      // the concurrent case, e.code='concurrent_run_blocked'), NOT by regex on
      // the message — the backend replaces the message with human text that no
      // longer contains "429".
      let run;
      try {
        run = await runWorkflow(dag.workflow_id, { dag, runId: reservedRunId });
      } catch (e) {
        const is429 = (e && (e.status === 429 || e.code === 'concurrent_run_blocked'));
        if (!is429) throw e;
        await new Promise((r) => { setTimeout(r, 2500); });
        run = await runWorkflow(dag.workflow_id, { dag, runId: reservedRunId });
      }
      // Same shape guard for the run response — an undefined run_id would make
      // LIVE.runId undefined and the pollers hit /run/undefined/status forever.
      if (!run || !run.run_id) throw new Error('run returned no run_id');
      LIVE.pending = false;
      LIVE.active = true;
      LIVE.runId = run.run_id;
      LIVE.totalRounds = state.config.rounds;
      pollLiveTimeline();
      watchLiveStatus();
    } catch (e) {
      LIVE.pending = false;
      LIVE.runId = null;   // adopted the reserved id above; drop it — run never started
      // The run never started (plan or run failed). If /plan had already
      // reserved a row (reservedRunId set, i.e. the failure was at runWorkflow —
      // a plan-time failure cleans up server-side), cancel it so it doesn't
      // linger as a phantom 'running' row / held slot.
      if (reservedRunId) {
        try { cancelWorkflowRun(reservedRunId).catch(() => {}); } catch (_) { /* ignore */ }
      }
      const msg = String((e && e.message) || e);
      // Classify by the structured HTTP status/code (set by workflow_client /
      // authFetch), not by regex on the message — the backend often replaces
      // the message with human text that no longer carries the numeric code,
      // which made the 403/401/429 hints fall through to the generic one.
      const status = (e && (e.status || e.code)) || null;
      const is429 = status === 429 || status === 'concurrent_run_blocked' || /\b429\b/.test(msg);
      const is403 = status === 403 || /\b403\b/.test(msg);
      const is401 = status === 401 || /\b401\b/.test(msg);
      let hint = 'The backend rejected the run.';
      if (is429) hint = 'You already have a run in flight — wait for it to finish (or cancel it from the dashboard), then run again.';
      else if (is403) hint = 'A valid invite code is required — enter one when prompted to unlock LokaWorld.';
      else if (is401) hint = 'Please sign in first — runs require an account.';
      bubble('sys', `⚠ Could not start the real run (${_esc(msg)}). ${hint}`);
      clearKGTimers();
      dropLiveRecent();   // never actually started
      state.simStarted = false;
      _liveRunOwned = false;   // failed to start — nothing to resume
      state.phase = 'scenario';
      el.classList.remove(`${NS}-running`);
      renderWork();
      showReviewForm();
    }
  }
  // analyze-topic lands mid-conversation: swap the SIM defaults for the real
  // decision core + axes, provided the user hasn't already launched the run.
  function applyAnalysis(d) {
    if (!d || state.simStarted) return;
    // A real upstream-LLM outage doesn't 500 — scoping.py swallows the error
    // and the endpoint returns success:true with an EMPTY structure. Treat "no
    // decision core" as a failure: leave state._analysis null so the caller
    // shows the error instead of proceeding on the seeded template.
    const structure = Array.isArray(d.structure) ? d.structure : [];
    if (!structure.length) return;
    state._analysis = d;
    // Pre-fill the time horizon from the topic (backend infers any <N>d/w/m/y)
    // unless the user already picked one by hand.
    if (d.time_horizon && !state._horizonTouched
        && CUSTOM_HORIZON_RE.test(String(d.time_horizon).trim())) {
      state.config.horizon = String(d.time_horizon).trim().toLowerCase();
    }
    // Landed AFTER the timeout reveal and the user already reshaped the
    // structure by hand — keep their edits (angle/summary/marginals above
    // still feed the run); only swap untouched data.
    if (state.ready && state._structEdited) return;
    // `structure` is guaranteed non-empty (guarded at the top).
    state.decisionCore = structure.map((s, i) => ({
      id: `o${i + 1}`, name: s.name || '', role: s.mandate || '',
      units: Array.isArray(s.children) ? s.children.slice() : [],
    }));
    state._orgSeq = state.decisionCore.length;
    const axes = Array.isArray(d.axes) ? d.axes : [];
    // axis_owners[i] names the core org that influences axes[i] ("" = none) —
    // resolve it to the org id so Step 2's subordination tree groups the
    // stakeholder groups under their org instead of piling into "Unassigned".
    const owners = Array.isArray(d.axis_owners) ? d.axis_owners : [];
    const orgIdByName = (nm) => {
      const t = String(nm || '').trim().toLowerCase();
      if (!t) return null;
      const hit = state.decisionCore.find((c) => (c.name || '').trim().toLowerCase() === t)
        || state.decisionCore.find((c) => {
          const n = (c.name || '').trim().toLowerCase();
          return n && (n.includes(t) || t.includes(n));
        });
      return hit ? hit.id : null;
    };
    if (axes.length) {
      state.axes = axes.map((x, i) => ({ x, owner: owners[i] }))
        .filter((p) => typeof p.x === 'string' && p.x.trim())
        .map(({ x, owner }) => {
          const m = x.match(/^([^:：]{1,40})[:：]\s*(.*)$/);
          const desc = m ? m[2] : x;
          const eg = (desc.match(/[（(]([^（）()]+)[）)]\s*$/) || [])[1] || '';
          return {
            short: (m ? m[1] : x).trim().slice(0, 40),
            desc: desc.replace(/[（(][^（）()]+[）)]\s*$/, '').trim(),
            eg, by: orgIdByName(owner),
          };
        });
    } else if (structure.length) {
      // Analysis returned real orgs but no axes (backend generate_axes
      // fallback). Keep the mock groups OUT — real Singapore agencies over
      // Fed-scenario hedge funds read as broken data. The run recruits the
      // real groups at stakeholder-expansion time (axis_expanded events).
      state.axes = [];
    }
    if (state.ready && !state.simStarted) {
      renderWork();
      bubble('sys', 'I analyzed your scenario — the decision core and stakeholder groups on the right are now generated from it. Edit anything, then run.');
    }
  }

  el.innerHTML = `
    <div class="${NS}-shell">
      <!-- NAV RAIL: history + profile -->
      <nav class="${NS}-nav" id="${NS}-nav">
        <div class="${NS}-nav-head">
          <button class="${NS}-nav-logo" id="${NS}-back" aria-label="Home"><span class="${NS}-nav-brand">Loka World</span></button>
          <button class="${NS}-nav-icon" id="${NS}-navtoggle" aria-label="Toggle sidebar" title="Collapse sidebar">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4.5" width="18" height="15" rx="2.5"/><line x1="9.5" y1="4.5" x2="9.5" y2="19.5"/></svg>
          </button>
        </div>
        <button class="${NS}-nav-new" id="${NS}-newchat">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
          <span>New simulation</span>
        </button>
        <div class="${NS}-nav-scroll" id="${NS}-recents"></div>
        <button class="${NS}-nav-user" id="${NS}-profile">
          <span class="${NS}-nav-ava" id="${NS}-nav-ava">U</span>
          <span class="${NS}-nav-uinfo"><b id="${NS}-nav-uname">Sign in</b><span id="${NS}-nav-usub">to run simulations</span></span>
          <svg class="${NS}-nav-uchev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M9 6l6 6-6 6"/></svg>
        </button>
      </nav>

      <button class="${NS}-navexpand" id="${NS}-navexpand" aria-label="Open sidebar" title="Open sidebar">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4.5" width="18" height="15" rx="2.5"/><line x1="9.5" y1="4.5" x2="9.5" y2="19.5"/></svg>
      </button>
      <!-- Mobile only: opens the conversation as a bottom sheet. The workbench
           is the mobile main view; chat + the ask/inject composer live in a
           sheet you pull up on demand. Hidden on desktop (two-pane layout). -->
      <button class="${NS}-chatfab" id="${NS}-chatfab" aria-label="Open conversation" title="Conversation">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z"/></svg>
      </button>
      <div class="${NS}-body">
        <!-- HOME: big input + pills + demo (default landing) -->
        <div class="${NS}-home" id="${NS}-home"></div>
        <!-- LEFT: conversation (bottom sheet on mobile) -->
        <aside class="${NS}-chat">
          <!-- Mobile-only bottom-sheet header: grabber + Conversation label +
               close. Tapping the grabber or close collapses the sheet. -->
          <div class="${NS}-sheet-head">
            <span class="${NS}-sheet-grab"></span>
            <span class="${NS}-sheet-title">Conversation</span>
            <button class="${NS}-sheet-close" id="${NS}-sheetclose" aria-label="Close conversation">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><line x1="6" y1="6" x2="18" y2="18"/><line x1="18" y1="6" x2="6" y2="18"/></svg>
            </button>
          </div>
          <div class="${NS}-thread" id="${NS}-thread"></div>
          <div class="${NS}-ask-slot" id="${NS}-ask"></div>
          <div class="${NS}-composer">
            <textarea id="${NS}-input" rows="1" placeholder="Ask, adjust, or inject an event…"></textarea>
            <button id="${NS}-send" aria-label="Send"><i>↑</i></button>
          </div>
          <!-- Live-demo control bar — replaces the composer during a demo replay -->
          <div class="${NS}-demobar" id="${NS}-demobar"></div>
        </aside>

        <!-- RIGHT: workbench -->
        <section class="${NS}-work" id="${NS}-work"></section>
      </div>
    </div>
    <div class="${NS}-nav-menu" id="${NS}-navmenu"></div>
  `;

  const thread = el.querySelector(`#${NS}-thread`);
  const work = el.querySelector(`#${NS}-work`);
  const askSlot = el.querySelector(`#${NS}-ask`);
  // Dim the workspace whenever the setup wizard (Config / Step 1-3) is the
  // thing on screen — it reads as a modal step, so the backdrop should recede.
  // Driven by an observer rather than by each call site: the ask slot is
  // cleared from ~10 different places (answered question, run start, session
  // switch, error, reattach…), and any missed one would leave a stuck scrim.
  if (askSlot) {
    const syncSetupScrim = () => {
      el.classList.toggle(`${NS}-setup-open`, !!askSlot.querySelector(`.${NS}-ask--review`));
    };
    new MutationObserver(syncSetupScrim).observe(askSlot, { childList: true, subtree: true });
    syncSetupScrim();
  }
  const input = el.querySelector(`#${NS}-input`);
  const sendBtn = el.querySelector(`#${NS}-send`);
  const demoBar = el.querySelector(`#${NS}-demobar`);
  const recentsEl = el.querySelector(`#${NS}-recents`);

  // Live-demo control bar (Kimi-style playback strip) that stands in for the
  // composer during a demo replay: a status line on the left + one toggling
  // action on the right. While the paced replay is animating it reads
  // "Loka agent is replaying" with a "Result" button (jump straight to the
  // finished state); once the result is on screen it flips to "Loka agent
  // playback" with a "Replay" button (run the whole choreography again).
  function renderDemoBar() {
    if (!demoBar) return;
    if (!state.demo) { demoBar.innerHTML = ''; el.classList.remove(`${NS}-demo`); return; }
    el.classList.add(`${NS}-demo`);
    const replaying = state.demoReplaying;
    demoBar.innerHTML = `
      <div class="${NS}-demobar-status">
        ${replaying
          ? `<span class="${NS}-spin" aria-hidden="true"></span>`
          : `<span class="${NS}-demobar-dot" aria-hidden="true"></span>`}
        <span>${replaying ? 'Loka agent is replaying' : 'Loka agent playback'}</span>
      </div>
      <button type="button" class="${NS}-demobar-btn" data-act="${replaying ? 'result' : 'replay'}">
        ${replaying ? 'Result' : 'Replay'} <span aria-hidden="true">→</span>
      </button>`;
  }
  demoBar && demoBar.addEventListener('click', (e) => {
    const btn = e.target.closest && e.target.closest(`.${NS}-demobar-btn`);
    if (!btn) return;
    // "Result" → rebuild the finished state instantly; "Replay" → paced run.
    openDemoSession(btn.dataset.act !== 'result');
  });

  // Nav-rail history — the user's REAL projects (GET /api/project/list).
  // Pin state and rename overrides live client-side in localStorage (the
  // backend has no fields for them); Delete is real (DELETE /api/project/<id>).
  let SESSIONS = [];
  const NAV_META_KEY = 'st-nav-meta';
  function navMeta() {
    try { return JSON.parse(localStorage.getItem(NAV_META_KEY)) || {}; } catch { return {}; }
  }
  function patchNavMeta(id, patch) {
    const m = navMeta();
    m[id] = { ...(m[id] || {}), ...patch };
    try { localStorage.setItem(NAV_META_KEY, JSON.stringify(m)); } catch (_) { /* quota */ }
  }
  // Optimistic entry for the run happening RIGHT NOW (ChatGPT-style): it
  // appears the moment a simulation starts, pinned to the top with a pulse
  // dot, and is replaced by the real project row when the run completes
  // (loadRecents rebuilds the list from the API).
  const LIVE_SESSION_ID = '__live__';
  // One in-flight/short-lived cache for /api/project/list — on entry BOTH
  // the recents rail and loadRealData's project probe need it, which used
  // to fire the (expensive) endpoint twice back to back.
  let _projectsPromise = null;
  let _projectsPromiseT = 0;
  function fetchProjectsCached(force) {
    const now = Date.now();
    if (!force && _projectsPromise && now - _projectsPromiseT < 15000) return _projectsPromise;
    _projectsPromiseT = now;
    _projectsPromise = listProjects().catch((e) => { _projectsPromise = null; throw e; });
    return _projectsPromise;
  }
  function upsertLiveRecent() {
    SESSIONS = SESSIONS.filter((s) => s.id !== LIVE_SESSION_ID);
    SESSIONS.unshift({
      id: LIVE_SESSION_ID,
      title: (state.scenario || 'New simulation').slice(0, 48),
      running: true,
    });
    state.activeSession = LIVE_SESSION_ID;
    renderRecents();
  }
  function dropLiveRecent() {
    const before = SESSIONS.length;
    SESSIONS = SESSIONS.filter((s) => s.id !== LIVE_SESSION_ID);
    if (state.activeSession === LIVE_SESSION_ID) state.activeSession = null;
    if (SESSIONS.length !== before) renderRecents();
  }
  // Is the optimistic in-flight rail row still backed by an EXECUTING run?
  // Our own pollers are authoritative while they're armed, and so is a run
  // this instance just submitted (LIVE.runId isn't assigned until /plan
  // returns, so a fresh Run would otherwise fail the backend check and drop
  // its own row). Otherwise ask the backend's active bucket — the same source
  // reattachLiveRun trusts. A failed check KEEPS the row: never retire a real
  // run over a network blip.
  async function liveRunStillExecuting() {
    if (_liveRunOwned || (LIVE.runId && !LIVE.stopped)) return true;
    try {
      const { authFetchJson } = await import('../lib/api.js');
      const dash = await authFetchJson('/api/dashboard');
      return ((dash && dash.data && dash.data.active) || []).some((p) => p && p.run_id);
    } catch (_) {
      return true;
    }
  }
  let recentsLoading = false;
  async function loadRecents(force) {
    // Logged out → no Recents. The backend's ALLOW_ANON path would otherwise
    // return the shared anonymous projects, exposing data before login. Clear
    // any list from a prior logged-in session and render an empty rail.
    if (!isLoggedIn()) { SESSIONS = []; renderRecents(); return; }
    recentsLoading = true;
    if (!SESSIONS.length) renderRecents();   // skeleton pass while empty
    try {
      const projects = await fetchProjectsCached(force);
      const meta = navMeta();
      // Keep the in-flight optimistic entry across API refreshes.
      const liveEntry = SESSIONS.find((s) => s.id === LIVE_SESSION_ID);
      SESSIONS = (projects || []).map((p) => {
        const pid = p.project_id || p.id;
        const m = meta[pid] || {};
        return {
          id: pid,
          title: m.title || p.title || (p.requirement ? String(p.requirement).slice(0, 48) : pid),
          pinned: !!m.pinned,
        };
      });
      // The in-flight entry can't be gated on local LIVE state (opening
      // ANOTHER project mid-run clobbers LIVE even though the run is still
      // executing — a liveOn() guard here silently dropped the row), but
      // preserving it UNCONDITIONALLY was worse: it made the row's retirement
      // depend on the poller that created it, and the #studio?project= entry
      // path restores a saved project without ever re-arming that poller. A
      // run that finished while the user was on the Dashboard then left a
      // phantom green "running" row at the top of the rail, self-correcting
      // only when clicked. Ask the backend which it is.
      if (liveEntry) {
        if (await liveRunStillExecuting()) SESSIONS.unshift(liveEntry);
        else if (state.activeSession === LIVE_SESSION_ID) state.activeSession = null;
      }
    } catch (e) {
      console.debug('[studio] recents skipped:', e && e.message);
    } finally {
      recentsLoading = false;
      renderRecents();
    }
  }
  const navMenuEl = el.querySelector(`#${NS}-navmenu`);
  let renamingId = null;
  const _dots = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="5" cy="12" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="19" cy="12" r="1.4"/></svg>';
  function renderRecents() {
    // Skeleton shimmer while the first project fetch is in flight — the
    // rail used to sit blank for the whole request.
    if (recentsLoading && !SESSIONS.length) {
      recentsEl.innerHTML = `<div class="${NS}-nav-lbl">Recents</div>`
        + Array.from({ length: 5 }, (_, i) => `<div class="${NS}-nav-skel" style="width:${88 - (i % 3) * 14}%"></div>`).join('');
      return;
    }
    const _navTitle = (t) => String(t || '').replace(
      /^(?:(?:个人决策推演|受众调研报告|多轮博弈推演|受控对照实验)[：:]\s*|(?:Personal decision|Audience survey|Multi-round sandbox|Controlled experiment):\s*)/i,
      '',
    ).trim() || String(t || '');
    const rowHtml = (s) => {
      const on = state.activeSession === s.id ? ' is-on' : '';
      const label = _navTitle(s.title);
      // The in-flight entry pulses and has no row menu (nothing to pin,
      // rename or delete until it becomes a real project on completion).
      const inner = s.running
        ? `<b>${_esc(label)}</b><span class="${NS}-nav-live" title="Running"></span>`
        : s.id === renamingId
          ? `<input class="${NS}-nav-rename" value="${_esc(label)}" data-rename="${s.id}">`
          : `<b>${_esc(label)}</b><button type="button" class="${NS}-nav-more" data-more="${s.id}" aria-label="More">${_dots}</button>`;
      return `<div class="${NS}-nav-item${on}" data-session="${s.id}" role="button" tabindex="0">${inner}</div>`;
    };
    const group = (label, arr) => (arr.length ? `<div class="${NS}-nav-lbl">${label}</div>${arr.map(rowHtml).join('')}` : '');
    const pinned = SESSIONS.filter((s) => s.pinned);
    const rest = SESSIONS.filter((s) => !s.pinned);
    recentsEl.innerHTML = group('Pinned', pinned) + group('Recents', rest);
    if (renamingId) {
      const inp = recentsEl.querySelector(`.${NS}-nav-rename`);
      if (inp) {
        inp.focus(); inp.select();
        const commit = () => {
          const s = SESSIONS.find((x) => x.id === renamingId);
          if (s) {
            s.title = inp.value.trim() || s.title;
            patchNavMeta(s.id, { title: s.title });   // survives reloads
          }
          renamingId = null; renderRecents();
        };
        inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') commit(); else if (e.key === 'Escape') { renamingId = null; renderRecents(); } });
        inp.addEventListener('blur', commit);
      }
    }
  }
  function closeNavMenu() { navMenuEl.classList.remove('is-open'); }
  function openNavMenu(id, anchor) {
    const s = SESSIONS.find((x) => x.id === id); if (!s || s.running) return;
    navMenuEl.innerHTML = `
      <button type="button" data-mact="pin">${s.pinned ? 'Unpin' : 'Pin'}</button>
      <button type="button" data-mact="rename">Rename</button>
      <button type="button" data-mact="del" class="is-danger">Delete</button>`;
    const r = anchor.getBoundingClientRect();
    navMenuEl.style.left = `${Math.round(r.left)}px`;
    navMenuEl.style.top = `${Math.round(r.bottom + 6)}px`;
    navMenuEl.classList.add('is-open');
    navMenuEl.querySelectorAll('[data-mact]').forEach((b) => b.addEventListener('click', (e) => {
      e.stopPropagation();
      const act = b.dataset.mact;
      if (act === 'pin') {
        s.pinned = !s.pinned;
        patchNavMeta(id, { pinned: s.pinned });
      } else if (act === 'rename') { renamingId = id; }
      else if (act === 'del') {
        closeNavMenu();
        confirmDialog({
          title: 'Delete this project?',
          body: `"${s.title}" — the project, its report and all its data will be removed permanently. This cannot be undone.`,
          confirmLabel: 'Delete',
          danger: true,
        }).then((ok) => {
          if (!ok) return null;
          return import('../lib/api.js')
            .then(({ authFetch }) => authFetch(`/api/project/${encodeURIComponent(id)}`, { method: 'DELETE' }));
        })
          .then((res) => {
            if (res === null) return;   // user cancelled the dialog
            if (!res.ok) throw new Error(`delete ${res.status}`);
            _projectsPromise = null;   // bust the short cache — it's gone
            const i = SESSIONS.findIndex((x) => x.id === id);
            if (i >= 0) SESSIONS.splice(i, 1);
            if (state.activeSession === id) {
              state.activeSession = null;
              try { history.replaceState(history.state, '', '#studio'); } catch (_) { /* iframe */ }
              goHome();
            }
            renderRecents();
          })
          .catch((err) => {
            console.warn('[studio] project delete failed:', err);
            bubble('sys', '⚠ Could not delete that project — please try again.');
          });
        return;
      }
      closeNavMenu();
      renderRecents();
    }));
  }
  // (The mock "jumpToComplete" session replay is gone — Recents rows open
  // their REAL project via restoreSession, same as the Dashboard deep link.)

  // ── Home landing (default view) ───────────────────────────────────────
  const homeEl = el.querySelector(`#${NS}-home`);
  // Reference pills; each opens a set of example scenario prompts.
  const HOME_PILLS = [
    { id: 'predict', label: 'Predict a real event', icon: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/>', egs: ['The Fed cuts its policy rate by 50bp in September. Trace the six-month impact on ASEAN-5 equities, currencies, and cross-border capital flows.', 'A major economy wins the right to host the next World Cup. Model the tourism surge, infrastructure spending, and net GDP lift over the following three years.', 'A new 25% export tariff on steel takes effect next quarter. Work out who ultimately absorbs the cost — exporters, importers, or consumers — and how margins shift along the chain.'] },
    { id: 'whatif', label: 'Explore a what-if', icon: '<path d="M12 4v6"/><path d="M12 10l-6 10"/><path d="M12 10l6 10"/>', egs: ['What if a sovereign wealth fund commits $100B to domestic AI infrastructure over five years? Map the effect on chip demand, energy load, wages, and private co-investment.', 'What if the two largest chipmakers in the region announce a merger next year? Simulate pricing power, supply-chain concentration, and the likely regulatory response.', 'What if a long-standing currency peg is abandoned overnight? Trace the shock to inflation, foreign-debt burdens, and household purchasing power over the next 12 months.'] },
    { id: 'policy', label: 'Simulate a policy', icon: '<rect x="6" y="4" width="12" height="16" rx="1.6"/><path d="M9 9h6M9 12.5h6M9 16h4"/>', egs: ['A financial regulator requires the largest banks to hold an extra 3% capital buffer starting next year. Model how each major lender adjusts credit supply, deposit pricing, and capital-raising plans.', 'Cut cross-border remittance fees toward zero for a diaspora-heavy economy. Model the change in inflows, domestic consumption, and informal-channel usage.', 'Launch a 10-year skilled-residency visa. Simulate the resulting talent inflow, wage pressure in key sectors, and knock-on foreign direct investment.'] },
    { id: 'shock', label: 'Stress-test a shock', icon: '<path d="M13 3L4 14h7l-1 7 9-11h-7z"/>', egs: ['A sudden 30% spike in regional energy prices lasts two quarters. Stress-test manufacturing margins, inflation, and the central-bank response across the region.', 'A global risk-off event triggers a flight to the US dollar. Trace the pressure on emerging-market currencies, reserves, and refinancing costs.', 'Automation displaces 30% of white-collar work within five years. Model the impact on employment, the wage distribution, and tax revenue.'] },
    { id: 'compare', label: 'Compare options', icon: '<path d="M6 20V10M12 20V4M18 20v-7"/>', egs: ['Compare retraining programs, an AI dividend, and wage insurance as responses to automation — ranked by cost per job saved and speed of impact.', 'For a $100B AI fund, compare spending it on infrastructure, talent, or domestic chip capacity — which delivers the highest long-run return?', 'Two neighbouring hubs are competing for the same wave of foreign investment. Compare their incentive packages and project who wins which industries.'] },
  ];
  // The Live demo = a REAL completed benchmark run, bundled as a static
  // snapshot (src/data/demo_session.js). Copy below mirrors that report;
  // regenerate the snapshot (scripts/export_demo_session.mjs) and update
  // these figures when the benchmark project changes.
  const HOME_DEMO = {
    title: 'HK Stablecoins Ordinance → Cyberport hub',
    blurb: 'A <b>100-agent</b> simulation of Hong Kong\'s Stablecoins Ordinance projects <b>6–8 licensed issuers</b> by 2028 and <b>HKD 8.5–12B</b> settlement volume in the base case — full report, population and debates included.',
  };
  // A miniature "report page" preview — looks like a screenshot of a scored
  // forecast document: real heading + greeked body text + chart + table, clipped
  // at the bottom edge so it reads as a captured page.
  const DEMO_CHART = `
    <div class="${NS}-rep">
      <div class="${NS}-rep-kick">Scored forecast · 3-year outlook</div>
      <div class="${NS}-rep-title2">HK Stablecoins Ordinance → Cyberport hub</div>
      <div class="${NS}-rep-para"><i></i><i></i><i class="${NS}-sh"></i></div>
      <div class="${NS}-rep-chart">
        <svg viewBox="0 0 238 76" preserveAspectRatio="xMidYMid meet" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <linearGradient id="stRepFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stop-color="var(--st-accent)" stop-opacity=".2"/>
              <stop offset="1" stop-color="var(--st-accent)" stop-opacity="0"/>
            </linearGradient>
          </defs>
          <g stroke="var(--st-line)" stroke-width="1">
            <line x1="4" y1="16" x2="234" y2="16"/><line x1="4" y1="42" x2="234" y2="42"/><line x1="4" y1="68" x2="234" y2="68"/>
          </g>
          <path d="M6 60 L44 55 L82 58 L120 44 L158 33 L196 23 L232 14 L232 72 L6 72 Z" fill="url(#stRepFill)"/>
          <path d="M6 60 L44 55 L82 58 L120 44 L158 33 L196 23 L232 14" fill="none" stroke="var(--st-accent)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
          <circle cx="232" cy="14" r="2.6" fill="var(--st-accent)" stroke="#fff" stroke-width="1.2"/>
        </svg>
      </div>
      <div class="${NS}-rep-tbl">
        <div class="${NS}-rep-trow"><span>Licensed issuers by 2028</span><b>6–8</b></div>
        <div class="${NS}-rep-trow"><span>Settlement volume (base)</span><b>HKD 8.5–12B</b></div>
        <div class="${NS}-rep-trow"><span>Agents · rounds</span><b>100 · 10</b></div>
      </div>
      <div class="${NS}-rep-para"><i></i><i class="${NS}-sh"></i></div>
    </div>`;
  let homePill = null;
  let homeGrowRO = null;
  let castMode = 'twin'; // 'baseline' | 'twin'
  let twinParams = { risk: 62, grit: 74, outreach: 38, runway: '$5,000' };

  const PLAYGROUND_DECK = {
    personal: [
      {
        tag: 'SOLO BUSINESS',
        badge: '10,000 lives',
        title: 'If you start a one-person business with $5,000…',
        cast: '200 actors: SMB owners, 48-hr AI clone rivals, platforms',
        report: '/research/one-person-business-12-month-simulation',
        prompt: 'Starting with $5,000 capital, 0 followers, and 15 spare hours/week alongside an $80,000 day job, compare building a Micro-SaaS, selling digital templates, or offering custom SMB automation services over 12 months.'
      },
      {
        tag: 'CAREER MOAT',
        badge: '30,000 lives',
        title: 'If AI resets your tool skills every 6 months…',
        cast: '200 actors: hiring managers, enterprise CFOs, course sellers',
        report: '/research/ai-six-month-skill-reset-career-moat-24-month-simulation',
        prompt: 'As a 30-year-old earning $90,000/year while AI absorbs prompt and workflow tricks every 6 months, compare chasing AI tool mastery, deepening client trust, or pivoting to physical-world hybrid roles over 24 months.'
      },
      {
        tag: 'VIBE-CODED BOT',
        badge: '30,000 lives',
        title: 'If you drop $10,000 into a weekend AI trading bot…',
        cast: '200 actors: Nasdaq swings, retail panic triggers, spouse',
        report: '/research/vibe-coded-ai-trading-bot-6-month-simulation',
        prompt: 'A non-quant office worker vibe-codes an RSI and news-sentiment Nasdaq trading bot over a weekend and puts $10,000 live for 6 months vs. passively holding an S&P 500 ETF (VOO).'
      }
    ],
    economic: [
      {
        tag: 'CITY SHOCK',
        badge: '12 months',
        title: 'If every Uber & taxi turns into a robotaxi overnight…',
        cast: '200 actors: 60K drivers, parking garages, delivery couriers',
        report: '/research/city-replaces-ride-hailing-with-robotaxis-12-month-simulation',
        prompt: 'A 5-million-person city replaces all 60,000 ride-hailing and taxi drivers overnight with 24/7 autonomous robotaxis at 50% lower fares. Simulate the 12-month ripple effects across drivers, delivery pay, parking garages, traffic, and nightlife.'
      },
      {
        tag: 'INFRASTRUCTURE',
        badge: '30 days',
        title: 'If every cloud AI service goes offline for 30 days…',
        cast: '200 institutions: ER doctors, bank fraud chiefs, hackers',
        report: '/research/global-cloud-ai-offline-30-days-simulation',
        prompt: 'Every major cloud AI service — medical triage, bank fraud APIs, security models, and consumer chatbots — goes offline globally for 30 days. Simulate what breaks first across hospitals, banks, cybersecurity, and research labs.'
      },
      {
        tag: 'AI PRICE WAR',
        badge: '502 actors',
        title: 'If open-source AI cuts API prices another 50%…',
        cast: '502 actors: frontier labs, VCs, GPU data centers, CIOs',
        report: '/research/open-source-ai-api-price-cut-50-percent-12-month-simulation',
        prompt: 'Open-weight and budget inference providers slash frontier AI API prices by another 50% overnight while 70% of enterprises already run multi-model routers. Simulate 12 months across closed labs, startups, VCs, and data center capex.'
      }
    ]
  };

  const SURPRISE_PROMPTS = {
    personal: [
      'A 32-year-old earning $35,000/year with $42,000 in savings considers quitting to open a neighborhood food shop or franchise vs. keeping their day job over 10 years.',
      'A 0-follower software engineer with $50,000 in savings quits a $160,000 job ($4,000/mo burn) to build a $19/month AI micro-SaaS full-time for 12 months.',
      'A 30-year-old office worker with 0 followers, $5,000 capital, and 12 spare hours/week tests 3 AI side hustles for 12 months: freelance client work, selling AI courses, or AI-assisted stock trading.'
    ],
    economic: [
      'Every major university makes AI coding and writing assistants mandatory in exams while employers ban unsupervised take-home tests. Simulate the 24-month impact on graduate hiring.',
      'A major city bans short-term rentals overnight to ease housing costs. Simulate 12 months across landlords, hotel chains, local restaurants, and young renters.',
      'Autonomous delivery drones capture 40% of urban lunch orders within 6 months. Simulate the impact on gig couriers, neighborhood restaurants, and city airspace regulators.'
    ]
  };
  let surpriseIdx = 0;

  function twinSummaryTag() {
    const r = twinParams.risk >= 65 ? 'Bold risk-taker' : (twinParams.risk <= 35 ? 'Risk-averse' : 'Balanced risk');
    const g = twinParams.grit >= 65 ? 'High grit' : (twinParams.grit <= 35 ? 'Burnout-sensitive' : 'Steady grit');
    const o = twinParams.outreach >= 65 ? 'Loves cold outreach' : (twinParams.outreach <= 35 ? 'Dislikes cold selling' : 'Selective outreach');
    return `${r} · ${g} · ${o} · ${twinParams.runway} runway`;
  }

  function renderHome(keepText) {
    const personal = isPersonal();
    const deck = personal ? PLAYGROUND_DECK.personal : PLAYGROUND_DECK.economic;
    const modes = `<div class="${NS}-pg-modes" role="radiogroup" aria-label="Simulation mode">
          <button type="button" role="radio" data-kind="personal" class="${NS}-pg-mode${personal ? ' is-on' : ''}" aria-checked="${personal}">
            <span class="${NS}-pg-mode-ico">◎</span>
            <span class="${NS}-pg-mode-txt"><b>Personal Life &amp; Career</b><em>Test a choice for yourself or your Twin</em></span>
          </button>
          <button type="button" role="radio" data-kind="economic" class="${NS}-pg-mode${!personal ? ' is-on' : ''}" aria-checked="${!personal}">
            <span class="${NS}-pg-mode-ico">◈</span>
            <span class="${NS}-pg-mode-txt"><b>World &amp; Market Shock</b><em>Simulate 200+ actors reacting to an event</em></span>
          </button>
        </div>`;

    const castBar = personal ? `
      <div class="${NS}-cast-wrap">
        <div class="${NS}-cast-bar">
          <span class="${NS}-cast-lbl">WHO ENTERS THE SANDBOX?</span>
          <div class="${NS}-cast-tabs">
            <button type="button" class="${NS}-cast-tab${castMode === 'baseline' ? ' is-on' : ''}" data-cast="baseline">Average Person</button>
            <button type="button" class="${NS}-cast-tab${castMode === 'twin' ? ' is-on' : ''}" data-cast="twin">
              <span class="${NS}-twin-dot"></span>My Loka Twin <span class="${NS}-cast-chip">chat.loka.global</span>
            </button>
          </div>
        </div>
        ${castMode === 'twin' ? `
        <div class="${NS}-twin-panel">
          <div class="${NS}-twin-head">
            <div class="${NS}-twin-id">
              <span class="${NS}-twin-ava">LT</span>
              <div>
                <b>Behavioral Twin Active</b>
                <span class="${NS}-twin-sum" id="${NS}-twin-sum">${_esc(twinSummaryTag())}</span>
              </div>
            </div>
            <a class="${NS}-twin-sync" href="https://chat.loka.global/" target="_blank" rel="noopener">Sync from chat.loka.global ↗</a>
          </div>
          <div class="${NS}-twin-sliders">
            <label><span>Risk appetite <b data-tval="risk">${twinParams.risk}%</b></span><input type="range" min="10" max="95" value="${twinParams.risk}" data-tparam="risk"></label>
            <label><span>Burnout resilience <b data-tval="grit">${twinParams.grit}%</b></span><input type="range" min="10" max="95" value="${twinParams.grit}" data-tparam="grit"></label>
            <label><span>Sales / outreach comfort <b data-tval="outreach">${twinParams.outreach}%</b></span><input type="range" min="10" max="95" value="${twinParams.outreach}" data-tparam="outreach"></label>
            <label><span>Cash runway</span>
              <div class="${NS}-runway-pills">
                ${['$5,000', '$20,000', '$50,000'].map((rv) => `<button type="button" class="${NS}-rpill${twinParams.runway === rv ? ' is-on' : ''}" data-runway="${rv}">${rv}</button>`).join('')}
              </div>
            </label>
          </div>
        </div>` : ''}
      </div>` : '';

    const cardsHtml = `<div class="${NS}-pg-deck-head">
        <span>PLAYABLE PARALLEL WORLDS</span>
        <em>Click any scenario to load it into the sandbox</em>
      </div>
      <div class="${NS}-pg-deck">${deck.map((c) => `
        <div class="${NS}-pg-card" data-eg="${_esc(c.prompt)}" role="button" tabindex="0">
          <div class="${NS}-pg-card-top">
            <span class="${NS}-pg-tag">${_esc(c.tag)}</span>
            <span class="${NS}-pg-badge">${_esc(c.badge)}</span>
          </div>
          <h3>${_esc(c.title)}</h3>
          <p class="${NS}-pg-cast">${_esc(c.cast)}</p>
          <div class="${NS}-pg-card-foot">
            <span class="${NS}-pg-use">Load scenario →</span>
            <a class="${NS}-pg-study" href="${c.report}" target="_blank" rel="noopener" data-stop-card>Published report ↗</a>
          </div>
        </div>`).join('')}</div>`;

    const placeholder = personal
      ? 'If I quit my job with $20,000 to launch an AI studio, what happens over the next 12 months?'
      : 'If a major city replaces all taxis with robotaxis overnight, what happens in 12 months?';

    homeEl.innerHTML = `
      <div class="${NS}-home-in ${NS}-pg-in">
        <div class="${NS}-pg-kicker"><span class="${NS}-pg-live"></span>LIVE MULTI-AGENT SANDBOX &middot; 200+ AUTONOMOUS ACTORS</div>
        <h1 class="${NS}-home-title">What if you could live it twice?</h1>
        <p class="${NS}-pg-sub">Drop a decision — or your <strong>Loka Twin</strong> — into a simulated market of real buyers, rivals, and institutions before committing in real life.</p>
        ${modes}
        ${castBar}
        <div class="${NS}-home-box ${NS}-pg-box">
          <div class="${NS}-pg-box-top">
            <span class="${NS}-pg-whatif">WHAT IF</span>
            <button type="button" class="${NS}-pg-dice" id="${NS}-pg-dice">🎲 Surprise me</button>
          </div>
          <textarea id="${NS}-home-input" rows="2" placeholder="${placeholder}"></textarea>
          <div class="${NS}-home-bar ${NS}-pg-bar">
            <div class="${NS}-pg-chips">
              <span class="${NS}-pg-chips-lbl">Horizon:</span>
              ${['6 months', '12 months', '24 months', '10 years'].map((h) => `<button type="button" class="${NS}-pg-chip" data-horizon="${h}">${h}</button>`).join('')}
            </div>
            <button type="button" class="${NS}-home-send ${NS}-pg-send" id="${NS}-home-send" aria-label="Simulate">
              <span>Simulate</span><i>→</i>
            </button>
          </div>
        </div>
        ${cardsHtml}
        <div class="${NS}-pg-replay" id="${NS}-home-demo">
          <div class="${NS}-pg-replay-txt">
            <span class="${NS}-pg-tag">INTERACTIVE REPLAY</span>
            <b>${_esc(HOME_DEMO.title)}</b>
            <span>Watch how 100 agents debate and converge in real time.</span>
          </div>
          <button type="button" class="${NS}-demo-play" id="${NS}-demo-play"><span class="${NS}-demo-ptri">▶</span> Watch replay</button>
        </div>
      </div>`;

    const hi = homeEl.querySelector(`#${NS}-home-input`);
    const sendBtn = homeEl.querySelector(`#${NS}-home-send`);
    const boxEl = homeEl.querySelector(`.${NS}-pg-box`);
    const syncSend = () => sendBtn.classList.toggle('is-ready', !!hi.value.trim());

    const submit = async () => {
      let t = hi.value.trim();
      if (!t) return;
      if (personal && castMode === 'twin' && !t.includes('[Loka Twin Profile:')) {
        t = `${t}\n\n[Loka Twin Profile: ${twinSummaryTag()}]`;
      }
      if (!requireLogin()) return;
      if (!await requireInvite()) return;
      if (!await requireNoActiveRun()) return;
      beginFromScenario(t);
    };

    const grow = () => { hi.style.height = 'auto'; hi.style.height = hi.scrollHeight + 'px'; };
    hi.addEventListener('input', () => { grow(); syncSend(); });
    if (homeGrowRO) homeGrowRO.disconnect();
    let lastW = 0;
    homeGrowRO = new ResizeObserver(([entry]) => {
      const w = Math.round(entry.contentRect.width);
      if (w === lastW) return;
      lastW = w;
      grow();
    });
    homeGrowRO.observe(boxEl);
    hi.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit(); } });
    sendBtn.addEventListener('click', submit);

    const flashInput = (text) => {
      hi.value = text;
      grow();
      syncSend();
      hi.focus();
      boxEl.classList.remove('is-flash');
      void boxEl.offsetWidth;
      boxEl.classList.add('is-flash');
    };

    homeEl.querySelector(`#${NS}-pg-dice`)?.addEventListener('click', () => {
      const pool = personal ? SURPRISE_PROMPTS.personal : SURPRISE_PROMPTS.economic;
      const pick = pool[surpriseIdx % pool.length];
      surpriseIdx += 1;
      flashInput(pick);
    });

    homeEl.querySelectorAll(`.${NS}-pg-chip`).forEach((b) => b.addEventListener('click', () => {
      const h = b.dataset.horizon;
      const cur = hi.value.trim();
      if (!cur) {
        flashInput(personal
          ? `If I start a new venture with ${twinParams.runway}, what happens over the next ${h}?`
          : `What happens over the next ${h} if `);
      } else if (/\b\d+\s+(months?|years?|days?)\b/i.test(cur)) {
        flashInput(cur.replace(/\b\d+\s+(months?|years?|days?)\b/i, h));
      } else {
        flashInput(`${cur.replace(/[.?]+$/, '')} over the next ${h}?`);
      }
    }));

    homeEl.querySelectorAll(`.${NS}-pg-modes [data-kind]`).forEach((b) => b.addEventListener('click', () => {
      if (b.dataset.kind === state.simKind) return;
      setSimKind(b.dataset.kind);
      homePill = null;
      renderHome(hi.value);
    }));

    homeEl.querySelectorAll('[data-cast]').forEach((b) => b.addEventListener('click', () => {
      castMode = b.dataset.cast;
      renderHome(hi.value);
    }));

    homeEl.querySelectorAll('[data-tparam]').forEach((inp) => inp.addEventListener('input', () => {
      const k = inp.dataset.tparam;
      twinParams[k] = Number(inp.value);
      const valEl = homeEl.querySelector(`[data-tval="${k}"]`);
      if (valEl) valEl.textContent = `${twinParams[k]}%`;
      const sumEl = homeEl.querySelector(`#${NS}-twin-sum`);
      if (sumEl) sumEl.textContent = twinSummaryTag();
    }));

    homeEl.querySelectorAll('[data-runway]').forEach((b) => b.addEventListener('click', () => {
      twinParams.runway = b.dataset.runway;
      homeEl.querySelectorAll('[data-runway]').forEach((x) => x.classList.toggle('is-on', x === b));
      const sumEl = homeEl.querySelector(`#${NS}-twin-sum`);
      if (sumEl) sumEl.textContent = twinSummaryTag();
    }));

    homeEl.querySelectorAll('[data-stop-card]').forEach((a) => a.addEventListener('click', (e) => e.stopPropagation()));
    homeEl.querySelectorAll(`.${NS}-pg-card`).forEach((card) => {
      const pick = () => flashInput(card.dataset.eg);
      card.addEventListener('click', pick);
      card.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(); } });
    });

    if (keepText) { hi.value = keepText; grow(); }
    syncSend();
    homeEl.querySelector(`#${NS}-demo-play`)?.addEventListener('click', () => playDemo(HOME_DEMO));
  }
  function goHome() {
    newSession();        // invalidate any in-flight async from the session we're leaving
    cancelDemoReplay();  // leaving the work view also ends a playing demo replay
    stopLiveRun();  // leaving the work view — halt the live pollers (backend keeps running)
    _liveRunOwned = false;   // New simulation / back → stop owning the prior run
    clearInterval(simTimer); clearInterval(popTimer); clearKGTimers(); teardownKG();
    // The setup wizard belongs to the session we're abandoning. Leaving it in
    // the ask slot kept `.st-ask--review` alive, so the scrim observer never
    // fired and the fresh home rendered under a stuck dim (nav rail included).
    if (askSlot) askSlot.innerHTML = '';
    // New simulation → default run config (1 round / 10 agents / …). Reset here
    // too (not just in start()) so the config is clean the moment the button is
    // clicked, even before the user types a scenario. start() resets it again
    // on the actual new-scenario entry — both cover the "fresh = defaults" rule.
    state.config = defaultConfig();
    state.activeSession = null;
    state.view = 'home';
    el.querySelector(`.${NS}-body`).classList.add(`${NS}-body--home`);
    // Mirror home/work onto the shell so the mobile chat FAB (a sibling of
    // .st-body, unreachable from .st-body--home via CSS) can hide on home; and
    // never leave the chat sheet open across a view switch.
    const _sh = el.querySelector(`.${NS}-shell`);
    _sh.classList.add(`${NS}-athome`);
    _sh.classList.remove(`${NS}-chat-open`);
    // Mobile: the nav rail is an off-canvas drawer over the main view. "New
    // simulation" is fired from inside that open drawer, so collapse it here —
    // otherwise it stays draped over the fresh home we just navigated to.
    // Desktop ignores .st-collapsed (the rail is a permanent column).
    if (typeof window.matchMedia === 'function' && window.matchMedia('(max-width:768px)').matches) {
      _sh.classList.add(`${NS}-collapsed`);
    }
    homePill = null;
    // Drop ?project=<id> so a refresh / boot path can't re-open the old
    // session on top of this fresh home (New simulation must be clean).
    try { history.replaceState(history.state, '', '#studio'); } catch (_) { /* iframe */ }
    renderHome();
    renderRecents();
  }
  function goWork() {
    state.view = 'work';
    el.querySelector(`.${NS}-body`).classList.remove(`${NS}-body--home`);
    el.querySelector(`.${NS}-shell`).classList.remove(`${NS}-athome`);
  }
  // Submit from the landing → open the workspace and triage (chat vs scenario).
  function beginFromScenario(text) {
    goWork();
    start();
    askSlot.innerHTML = '';  // the mode was already picked on the home screen
    thread.innerHTML = '';   // skip the canned intake prompt; the user already asked
    input.value = '';
    input.style.height = 'auto';
    bubble('user', _esc(text));
    handleIntakeMessage(text);
  }
  // Demo card → open the bundled benchmark snapshot as a fully-interactive
  // completed session. (The old version called runSimulation, which after
  // the backend wiring launched a REAL run — a full LLM spend per click.)
  function playDemo() { openDemoSession(); }

  // ── Live demo session ───────────────────────────────────────────────────
  // Rebuild a completed session from src/data/demo_session.js — a frozen
  // snapshot of a real benchmark run (report, timeline, discussion,
  // profiles). Zero backend calls: works in production where the source
  // project id doesn't exist, and even offline. Refresh the snapshot with
  // scripts/export_demo_session.mjs <project_id>.
  // ── Live demo: choreographed replay ─────────────────────────────────────
  // The demo plays the WHOLE journey back like a director's cut: the scenario
  // types itself into the composer, the intake questions appear and answer
  // themselves, then Steps 1→5 stream in at a watchable pace using the same
  // event handlers a real run uses. `paced:false` (the Skip button) rebuilds
  // the finished state instantly. Cancellation: `_demoToken` bumps whenever
  // another session shell is built (start()) or the user leaves (goHome).
  let _demoToken = 0;
  function cancelDemoReplay() {
    _demoToken += 1;
    // Leaving/restarting a demo also drops demo mode so the composer comes
    // back on the next real session. openDemoSession re-arms it right after.
    state.demo = false; state.demoReplaying = false;
    renderDemoBar();
  }
  async function openDemoSession(paced = true) {
    goWork();
    start();                       // calls cancelDemoReplay → clears demo flags
    const token = ++_demoToken;
    const alive = () => _demoToken === token;
    // Enter demo mode: the composer is swapped for the demo control bar.
    // Paced runs show the "…is replaying" state; the instant "Result" rebuild
    // goes straight to the settled "playback" state.
    state.demo = true;
    state.demoReplaying = paced;
    renderDemoBar();
    const wait = (ms) => (paced && alive()
      ? new Promise((r) => setTimeout(r, ms))
      : Promise.resolve());
    const loadOverlay = document.createElement('div');
    loadOverlay.className = `${NS}-load-overlay`;
    loadOverlay.innerHTML = LOADER_HTML;
    const body = el.querySelector(`.${NS}-body`) || el;
    body.appendChild(loadOverlay);
    const cleanup = () => {
      loadOverlay.remove();
      // The composer is script-owned during the replay (the typewriter beat
      // writes into it) — always hand it back, even on cancel/skip.
      input.readOnly = false;
      sendBtn.disabled = false;
    };
    // Walk a slice of the timeline through the LIVE event pipeline, pausing
    // per event type so each beat is watchable (0ms in instant mode).
    const EV_DELAY = {
      node_started: 500, node_completed: 400,
      topic_classified: 400, stakeholder_added: 90,
      ontology_entity_type: 40, ontology_relation_type: 25,
      world_built: 900, agents_total: 300,
      round_progress: 650, round_action: 70, interaction_edges: 100,
      report_progress: 150, report_section_start: 350,
      report_section_end: 250, report_chunk: 8,
    };
    const walk = async (evs) => {
      for (const ev of evs) {
        if (!alive()) return false;
        // node_completed for the profiles node flushes the agent drip queue
        // instantly (live-run behaviour) — in the compressed replay it would
        // arrive milliseconds after the spawns and skip the drip animation.
        // Let the queue drain at its visual pace first.
        if (paced && ev.type === 'node_completed') {
          for (let t = 0; t < 60 && LIVE.agentQueue.length && alive(); t++) await wait(120);
        }
        if (!alive()) return false;
        try { consumeRunEvent(ev); } catch (_) { /* skip malformed */ }
        const d = paced ? (EV_DELAY[ev.type] || 0) : 0;
        if (d) await wait(d);
      }
      return alive();
    };
    // A static, non-interactive replica of the intake ask card: question →
    // beat → the recorded choice highlights itself → collapses to the blue
    // user bubble (exactly what a restored transcript shows).
    const demoAsk = async (question, options, chosen, { multi = false } = {}) => {
      bubble('sys', question);
      if (paced) {
        askSlot.innerHTML = `
          <div class="${NS}-ask" style="pointer-events:none;">
            <div class="${NS}-ask-q">${_esc(question)}</div>
            <div class="${NS}-ask-opts${multi ? ` ${NS}-ask-opts--multi` : ''}">
              ${options.map((o, i) => `
                <button type="button" class="${NS}-ask-opt" data-i="${i}" tabindex="-1">
                  <span class="${multi ? `${NS}-ask-box` : `${NS}-ask-radio`}"></span>
                  ${o.icon ? `<span class="${NS}-ask-ico">${o.icon}</span>` : ''}
                  <span>${_esc(o.label)}</span>
                </button>`).join('')}
            </div>
          </div>`;
        toBottom();
        await wait(800);
        for (const ci of (Array.isArray(chosen) ? chosen : [chosen])) {
          const opt = askSlot.querySelector(`[data-i="${ci}"]`);
          if (opt) opt.classList.add('is-on');
          await wait(320);
        }
        await wait(500);
        if (alive()) askSlot.innerHTML = '';
      }
      if (!alive()) return;
      const picked = (Array.isArray(chosen) ? chosen : [chosen])
        .map((ci) => (options[ci] || {}).label).filter(Boolean).join(', ');
      if (picked) bubble('user', _esc(picked));
    };
    try {
      const { default: SNAP } = await import('../data/demo_session.js');
      if (!alive()) return;
      const bundle = SNAP.bundle || {};
      applyBundle(bundle, SNAP.projectId);
      resetLive();
      LIVE.active = true;
      LIVE.stopped = true;           // record mode — no pollers
      LIVE.projectId = null;         // id doesn't exist on THIS backend — no chat save etc.
      state.activeSession = null;    // the demo doesn't belong to Recents
      renderRecents();
      state.scenario = bundle.requirement || '';
      const rc = bundle.config || {};
      if (rc.max_rounds) state.config.rounds = +rc.max_rounds;
      if (rc.agent_count) state.config.agents = +rc.agent_count;
      if (rc.time_horizon) state.config.horizon = rc.time_horizon;
      if (rc.confidence_level) state.config.confidence = +rc.confidence_level;
      if (rc.scenario_mode) state.config.mode = rc.scenario_mode;
      if (Array.isArray(rc.economic_models) && rc.economic_models.length) state.config.models = rc.economic_models.slice();
      if (Array.isArray(rc.analysis_focus) && rc.analysis_focus.length) state.analysisFocus = rc.analysis_focus.slice();
      if (rc.audience) {
        state.role = rc.audience === 'organization' ? 'organization' : 'individual';
        state.lens = state.role === 'organization' ? 'policymaker' : 'investor';
      }
      thread.innerHTML = '';
      askSlot.innerHTML = '';
      input.value = '';
      input.style.height = 'auto';
      loadOverlay.remove();
      bubble('sys', 'Live demo — a real completed simulation replayed from a saved snapshot. Everything below is genuine run data.');
      // The composer belongs to the SCRIPT during the replay: a user send in
      // this window would splice foreign bubbles into the choreography and
      // could fire real intake-triage calls. Lock it for the typewriter beat,
      // then hide it outright once the scenario is "sent" (same as a running
      // session); completion re-shows it for Ask-the-model.
      input.readOnly = true;
      sendBtn.disabled = true;
      // ── Intake beats ──
      if (paced && state.scenario) {
        // The scenario types itself into the composer, then sends.
        await wait(500);
        const text = state.scenario;
        const step = Math.max(1, Math.ceil(text.length / 90));
        for (let i = 0; i < text.length && alive(); i += step) {
          input.value = text.slice(0, i + step);
          input.dispatchEvent(new Event('input', { bubbles: true }));
          await wait(22);
        }
        await wait(400);
        input.value = '';
        input.dispatchEvent(new Event('input', { bubbles: true }));
      }
      if (!alive()) return;
      if (state.scenario) bubble('user', _esc(state.scenario));
      el.classList.add(`${NS}-running`);   // scenario sent → composer hides for the rest of the replay
      await wait(650);
      if (!alive()) return;
      await demoAsk("Got it. A couple of quick questions before I build the plan — who's asking?", [
        { label: 'An individual', val: 'individual', icon: '👤' },
        { label: 'An organization', val: 'organization', icon: '🏛' },
      ], state.role === 'organization' ? 1 : 0);
      await wait(500);
      if (!alive()) return;
      const focusOpts = Object.entries(FOCUS_LABELS).map(([val, label]) => ({ val, label }));
      const focusIdx = state.analysisFocus
        .map((f) => focusOpts.findIndex((o) => o.val === f)).filter((i) => i >= 0);
      if (focusIdx.length) {
        await demoAsk('Which angles should this analysis focus on? Pick one or more.',
          focusOpts, focusIdx, { multi: true });
      }
      await wait(500);
      if (!alive()) return;
      // ── Analysis reveal ──
      state.analyzing = true;
      renderWork();                  // right panel shows the analyzing placeholder
      const analyzingEl = bubble('sys',
        `<span class="${NS}-spin" aria-hidden="true"></span>`
        + 'Analyzing your scenario — identifying the real decision core and '
        + `stakeholder groups<span class="${NS}-proc-dots">…</span>`);
      await wait(1400);
      if (!alive()) return;
      const txtEl = analyzingEl && analyzingEl.querySelector(`.${NS}-txt`);
      if (txtEl) txtEl.innerHTML = '✓ Scenario analyzed — the decision core and stakeholder groups below are generated from it.';
      state.analyzing = false;
      state.ready = true;
      renderWork();                  // …and swaps to the Frame-the-Core preview
      // Pre-fill Step 1 with the run's REAL structure (the same
      // topic_classified event the walk replays later — idempotent).
      state.decisionCore = [];
      state.axes = [];
      const tcEv = (SNAP.timeline || []).find((e) => e.type === 'topic_classified');
      if (tcEv) { try { consumeRunEvent(tcEv); } catch (_) { /* card stays empty */ } }
      recordGroupsCard();
      recordDimsCard();
      await wait(900);
      if (!alive()) return;
      bubble('sys', 'Configuration ready — two quick setup steps below: first the <strong>organizations</strong> that drive the outcome, then the <strong>stakeholder groups</strong> around them. Edit either, then run.');
      await wait(1100);
      if (!alive()) return;
      // ── Run ──
      bubble('user', 'Run simulation');
      state.simStarted = true;
      state.phase = 'simulating';
      el.classList.add(`${NS}-running`);
      updateProgressHeader();
      renderWork();
      // Chunk the timeline at the populate / simulate / report boundaries so
      // the beat transitions (populateDoneLive / runSimDoneLive) land exactly
      // where a live run fires them.
      const tl = SNAP.timeline || [];
      const isPop = (e) => e.type === 'agents_total' || e.type === 'agent_spawned';
      const isSim = (e) => e.type === 'round_progress' || e.type === 'round_action' || e.type === 'interaction_edges';
      const isRep = (e) => String(e.type || '').startsWith('report_');
      let i1 = tl.findIndex(isPop); if (i1 < 0) i1 = tl.length;
      let i2 = tl.findIndex(isSim); if (i2 < 0) i2 = tl.length;
      let i3 = tl.findIndex(isRep); if (i3 < 0) i3 = tl.length;
      i2 = Math.max(i2, i1); i3 = Math.max(i3, i2);
      if (!(await walk(tl.slice(0, i1)))) return;      // stage 2: world builds on the graph
      // Name the stakeholder groups NOW from the world's group/public nodes —
      // this snapshot predates axis_expanded events, so without it the graph
      // overlay reads "0 groups" and the Step-2 roster sits empty through the
      // replay. Real per-node headcounts land at completion.
      if (!state.axes.length && LIVE.world && LIVE.world.nodes) {
        state.axes = LIVE.world.nodes
          .filter((n) => n.kind === 'group' || n.kind === 'public')
          .map((n) => ({ short: n.name || '', desc: '', eg: '', by: null }));
        try { recordDimsCard(); } catch (_) { /* cosmetic */ }
      }
      // The profile node's node_started event usually creates the populate
      // card (same as a live run) — only create it here if the snapshot's
      // node ids didn't match that handler. Both paths guard on procCard2El,
      // so exactly ONE Step-3 card exists (two stacked cards = the old bug).
      if (!procCard2El) startPopulate();
      if (!(await walk(tl.slice(i1, i2)))) return;      // agents drip in
      if (paced) {
        // Let the drip animation drain naturally (~2.5s), capped.
        for (let t = 0; t < 60 && LIVE.agentQueue.length && alive(); t++) await wait(120);
      } else {
        flushAgentQueue();
      }
      if (!alive()) return;
      populateDoneLive();                               // Step 4 card
      if (!(await walk(tl.slice(i2, i3)))) return;      // rounds appear one by one
      runSimDoneLive();                                 // Step 5 card
      if (!(await walk(tl.slice(i3)))) return;          // report streams in
      // ── Completion (same as the restored path) ──
      if (Array.isArray(SNAP.actions) && SNAP.actions.length) {
        try { rebuildRoundsFromActions(SNAP.actions); } catch (_) { /* keep event-derived rounds */ }
      }
      try { mergeProfilesIntoAgents(SNAP.profiles || []); } catch (_) { /* cards keep event fields */ }
      // This snapshot predates axis_expanded events, so the Step-2 card's
      // headcounts would spin forever. Fill LIVE.axes with REAL per-node
      // agent counts (never the mock 40-per-group estimates); the group
      // NAMES were already synthesized right after world_built.
      if (!LIVE.axes.length && LIVE.world && LIVE.world.nodes) {
        const perDept = {};
        LIVE.agents.forEach((a) => {
          const k = (a.faction || '').trim().toLowerCase();
          if (k) perDept[k] = (perDept[k] || 0) + 1;
        });
        const rows = LIVE.world.nodes.filter((n) => n.kind === 'group' || n.kind === 'public');
        if (!state.axes.length) {
          state.axes = rows.map((n) => ({ short: n.name || '', desc: '', eg: '', by: null }));
        }
        LIVE.axes = rows.map((n) => ({
          short: n.name || '',
          count: perDept[(n.name || '').trim().toLowerCase()] || 0,
        }));
      }
      state.phase = 'report';
      state.reportOpened = true;
      state.stageIdx = STAGES.length;
      // Final settle pass: header ✓ + settled footer on the Step 1/2 cards
      // (mid-replay refreshes may have left an in-progress state).
      try { recordGroupsCard(); recordDimsCard(); } catch (_) { /* cosmetic */ }
      refreshProc2();
      refreshProc3();
      refreshProc4();
      el.classList.remove(`${NS}-running`);
      // Replay finished — the result is on screen. Flip the demo bar to its
      // settled state ("Local agent playback" + "Replay"). .st-demo keeps the
      // composer hidden even though .st-running is now off.
      state.demoReplaying = false;
      renderDemoBar();
      bubble('sys', `Ran <strong>${agentTotalNow()} agents</strong> across ${totalRoundsNow()} rounds. The report is open on the right — their debates are in the <strong>Discussion</strong> tab.`);
      recordReport();
      state.tab = 'report';     // same landing as a real run's completion
      renderWork();
      updateProgressHeader();
    } catch (e) {
      console.warn('[studio] demo session failed:', e);
      if (alive()) bubble('sys', '⚠ Could not load the demo — please try again.');
    } finally {
      cleanup();
    }
  }

  // Auto-scroll only sticks to the bottom while the user is already there.
  // Once they scroll up (to read history mid-run), streaming refreshes stop
  // yanking the view down until they scroll back to the bottom themselves.
  let stickBottom = true;
  thread.addEventListener('scroll', () => {
    stickBottom = thread.scrollHeight - thread.scrollTop - thread.clientHeight < 80;
  });
  function toBottom() { if (stickBottom) thread.scrollTop = thread.scrollHeight; }

  // "See all →" on the Step-3 / Step-4 cards jumps the right panel to the
  // matching tab (Population / Record). Delegated so it survives re-renders.
  thread.addEventListener('click', (e) => {
    const btn = e.target.closest && e.target.closest(`.${NS}-seeall, .${NS}-viewall`);
    if (btn && state.simStarted) setTab(btn.dataset.goto);
  });

  // Any persona card (Step-3 stream or Population tab) → open its profile
  // detail sheet. Delegated on the root so it survives every re-render.
  el.addEventListener('click', (e) => {
    const card = e.target.closest && e.target.closest(`.${NS}-agent--link`);
    if (card && card.dataset.agent) openAgentModal(card.dataset.agent);
    // Retry button in the analysis-failed error bubble — retry IN PLACE
    // (reuse this same bubble) instead of stacking a new one.
    const retry = e.target.closest && e.target.closest(`.${NS}-retry-analyze`);
    if (retry) { e.preventDefault(); retryAnalysis(retry.closest(`.${NS}-msg`)); }
    const devPreview = e.target.closest && e.target.closest(`.${NS}-devpreview-analyze`);
    if (devPreview) { e.preventDefault(); seedDevPreview(devPreview.closest(`.${NS}-msg`)); }
  });
  el.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { closeAgentModal(); return; }
    const card = e.target.closest && e.target.closest(`.${NS}-agent--link`);
    if (card && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); openAgentModal(card.dataset.agent); }
  });

  // ── Report history ────────────────────────────────────────────────────
  // Each completed analysis produces a report card that lives IN the
  // conversation (a message, not pinned to the composer). Clicking it opens
  // that report, which renders from its own snapshot so old ones stay put.
  function activeReportEntry() {
    if (!state.reports.length) return null;
    return state.reports.find((r) => r.id === state.activeReport) || state.reports[state.reports.length - 1];
  }
  function recordReport() {
    const n = state.reports.length + 1;
    const entry = {
      id: `r${n}`, n,
      scenario: state.scenario || 'Untitled scenario',
      role: state.role, lens: state.lens, mode: state.config.mode,
      seed: 0, horizon: state.assumptions.horizon, delay: state.assumptions.delay,
    };
    state.reports.push(entry);
    state.activeReport = entry.id;
    // Report is ready → surface the Report tab immediately (don't wait for
    // the user to click the chat card first).
    revealReportTab();
    // Real run → the card carries the REAL report's title + run stats; the
    // SIM headline only backs the offline demo walkthrough.
    const personal = LIVE.active && isPersonal();
    const isReal = LIVE.active && (state.realReport || personal);
    const cardTitle = isReal
      ? (state.realReport?.title || (personal && LIVE.personal.report?.title) || state.scenario || 'Analysis report')
      : SIM.topic;
    const S5 = SIM.step5_distill_the_insights;
    const headline = isReal
      ? (personal
        ? personalReportStats()
        : `${agentTotalNow()} agents · ${totalRoundsNow()} rounds · ${(state.realReport.sections || []).length} sections`)
      : S5.stat_strip.slice(0, 3).map((s) => `${s.label} ${s.value}`).join(' · ');
    const row = document.createElement('div');
    row.className = `${NS}-msg ${NS}-msg--report`;
    row.innerHTML = `<button type="button" class="${NS}-rcard is-active" data-report="${entry.id}">
        <span class="${NS}-rcard-ico">▤</span>
        <span class="${NS}-rcard-body">
          <span class="${NS}-rcard-eyebrow">Simulation report</span>
          <b class="${NS}-rcard-title">${_esc(cardTitle)}</b>
          <span class="${NS}-rcard-sub">${_esc(headline)}</span>
        </span>
        <span class="${NS}-rcard-open">Open →</span>
      </button>`;
    row.querySelector(`.${NS}-rcard`).addEventListener('click', () => openReport(entry.id));
    // Stage 6 — past every step card, so a Distill card that only materialises
    // after completion still slots in above the report it produced.
    placeStageCard(row, 6);
    toBottom();
  }
  // Show the Report tab in the workbench header as soon as a report exists.
  // Prefer an in-place header swap so we don't remount the causal graph.
  function revealReportTab() {
    if (state.reportOpened) {
      // Tab already flagged — still refresh the strip if the DOM is stale
      // (e.g. header rendered before the flag flipped).
      const tabs = work.querySelector(`.${NS}-tabs`);
      if (tabs && tabs.querySelector(`[data-tab="report"]`)) return;
    }
    state.reportOpened = true;
    const head = work.querySelector(`.${NS}-work-head`);
    if (!head || !state.simStarted) return;
    try {
      const wrap = document.createElement('div');
      wrap.innerHTML = workHeaderHtml();
      const next = wrap.firstElementChild;
      if (!next) return;
      head.replaceWith(next);
      wireTabs();
      wireProgress();
    } catch (_) { /* cosmetic */ }
  }
  function openReport(id) {
    state.activeReport = id;
    state.reportOpened = true;   // reveal the Report tab now that one is open
    state.tab = 'report';
    renderWork();
    // Highlight the active card among all report cards in the conversation.
    thread.querySelectorAll(`.${NS}-rcard`).forEach((c) => c.classList.toggle('is-active', c.dataset.report === id));
  }

  // ── Setup summary cards ───────────────────────────────────────────────
  // As each intake step is confirmed, a compact card is dropped into the
  // conversation recording that step's picks (groups / dimensions), so the
  // thread keeps a legible trail of the configuration. Updated in place if
  // the user goes back and edits, so re-confirming never duplicates a card.
  let groupsCardEl = null, dimsCardEl = null;
  // Same card shell + "Step N · Name" header as the run-process cards, so the
  // confirmed-setup cards read as part of the same numbered pipeline. Each row
  // carries a title + secondary line (org → its role, dimension → its focus).
  function setupCardHtml(slug, rows, footer, done = true) {
    // Empty card on a live run = the structure is being (re)classified by
    // the backend right now — say so instead of a bare "none set".
    const busy = !done && !rows.length;
    const list = rows.length
      ? rows.map((r) => `<div class="${NS}-scard-item">
          ${r.dot ? `<span class="${NS}-scard-dot" style="--c:${r.dot}"></span>` : ''}
          <div class="${NS}-scard-item-main"><b>${_esc(r.title)}</b>${r.sub ? `<span>${_esc(r.sub)}</span>` : ''}</div>
          ${r.meta ? `<span class="${NS}-scard-item-meta">${_esc(r.meta)}</span>` : ''}
        </div>`).join('')
      : busy
        ? `<div class="${NS}-scard-empty">◷ identifying the decision core<span class="${NS}-proc-dots">…</span></div>`
        : `<div class="${NS}-scard-empty">none set</div>`;
    return `
      <div class="${NS}-proc ${NS}-scard">
        <div class="${NS}-proc-head"><i>${done ? '✓' : '◷'}</i><span>${stepLabel(slug)}</span><b class="${NS}-scard-n">${rows.length}</b></div>
        <div class="${NS}-scard-list">${list}</div>
        ${footer ? `<div class="${NS}-proc-done"><i>✓</i> ${footer}</div>` : ''}
      </div>`;
  }
  function recordGroupsCard() {
    const rows = state.decisionCore
      .map((c, i) => ({ c, i }))
      .filter(({ c }) => (c.name || '').trim())
      .map(({ c, i }) => ({ title: c.name.trim(), sub: c.role, dot: ORG_PALETTE[i % ORG_PALETTE.length] }));
    // Only an ACTIVELY RUNNING session with no structure yet shows ◷ — a
    // restored record (phase 'report') with no replayed structure is simply
    // an empty ✓ card ("none set"), not a forever-spinning one.
    const done = rows.length > 0 || state.phase !== 'simulating' || !(liveOn() && state.simStarted);
    if (!groupsCardEl) { groupsCardEl = document.createElement('div'); groupsCardEl.className = `${NS}-msg ${NS}-msg--setup`; placeStageCard(groupsCardEl, 1); }
    groupsCardEl.innerHTML = setupCardHtml('groups', rows, '', done);
    toBottom();
  }
  function recordDimsCard() {
    // Grouped by the core org that influences each stakeholder group. The COUNT
    // lives at the org level — how many stakeholders that org reaches in total
    // (sum of its groups). The child groups collapse to name-only chips, so the
    // card stays compact and shows more.
    // Child groups render as name-only chips. Per-org stakeholder headcounts
    // were removed — they were a soft estimate that didn't drive anything and
    // read as confusing false precision.
    const used = new Set();
    const sectionHtml = (label, color, groups) => {
      const chips = groups.map((a) => `<span>${_esc(a.short.trim())}</span>`).join('');
      return `<div class="${NS}-scard-grp">
          <div class="${NS}-scard-grp-hd">
            <span class="${NS}-scard-dot" style="--c:${color}"></span>
            <b>${_esc(label)}</b>
          </div>
          <div class="${NS}-scard-chips">${chips}</div>
        </div>`;
    };
    const sections = state.decisionCore.map((c, i) => {
      if (!(c.name || '').trim()) return '';
      const gs = [];
      state.axes.forEach((a, ai) => { if (a.by === c.id && (a.short || '').trim()) { used.add(ai); gs.push(a); } });
      if (!gs.length) return '';
      return sectionHtml(c.name, ORG_PALETTE[i % ORG_PALETTE.length], gs);
    }).join('');
    const orphans = [];
    state.axes.forEach((a, ai) => { if (!used.has(ai) && (a.short || '').trim()) orphans.push(a); });
    // Label the un-owned bucket honestly. When SOME groups mapped to orgs, the
    // leftovers are genuinely cross-cutting → "Ecosystem-wide". But when NONE
    // mapped (sections empty — e.g. a reattach where the owner mapping wasn't
    // recoverable), there's no real "Ecosystem-wide" category; showing every
    // group under that fake heading is misleading. Fall back to a neutral
    // "Stakeholder groups" heading and just list the real group names flat.
    const orphanLabel = sections ? 'Ecosystem-wide' : 'Stakeholder groups';
    const orphanHtml = orphans.length ? sectionHtml(orphanLabel, MEMBER_COLOR, orphans) : '';
    const orgCount = state.decisionCore.filter((c) => (c.name || '').trim()).length;
    const gcount = state.axes.filter((a) => (a.short || '').trim()).length;
    // Live-run status + progress bar on this card while Step 2 is active.
    let runStatus = '';
    let stage2Done = true;
    if (liveOn() && state.simStarted) {
      stage2Done = state.stageIdx >= 2;
      const handedOver = state.stageIdx >= 3 || !!procCard2El;
      const groups = LIVE.axes.length;
      const worldReady = !!(LIVE.world && LIVE.world.nodes.length);
      const expected = Math.max(gcount, groups, 1);
      // Progress: expand groups → world ready → hand off to populate.
      let pct = 0;
      if (!stage2Done) {
        pct = Math.min(88, Math.round((groups / expected) * 70) + (worldReady ? 18 : 0));
        if (groups === 0 && !worldReady) pct = Math.max(pct, 8); // show motion early
      } else if (!handedOver) {
        pct = 96;
      } else {
        pct = 100;
      }
      let txt;
      let running = true;
      if (!stage2Done) {
        txt = worldReady
          ? `World model ready — expanding stakeholder groups (${groups}/${expected})`
          : groups
            ? `Expanding stakeholder groups (${groups}/${expected})`
            : 'Building the world model & mapping stakeholder groups';
      } else if (!handedOver) {
        txt = `Stakeholder groups ready (${groups || gcount}) — generating personas`;
      } else {
        running = false;
        txt = `Identified ${groups || gcount} stakeholder groups — now generating their personas`;
      }
      const bar = running
        ? `<div class="${NS}-gen" style="margin-top:8px;">
            <div class="${NS}-gen-lbl">Step 2 progress <b>${pct}%</b>${groups ? ` · ${groups}/${expected} groups` : ''}</div>
            <div class="${NS}-gen-bar"><span style="width:${pct}%"></span></div>
          </div>`
        : '';
      runStatus = running
        ? `<div class="${NS}-scard-run">◷ ${_esc(txt)}<span class="${NS}-proc-dots">…</span></div>${bar}`
        : `<div class="${NS}-proc-done"><i>✓</i> ${_esc(txt)}</div>`;
    }
    if (!dimsCardEl) { dimsCardEl = document.createElement('div'); dimsCardEl.className = `${NS}-msg ${NS}-msg--setup`; placeStageCard(dimsCardEl, 2); }
    dimsCardEl.innerHTML = `
      <div class="${NS}-proc ${NS}-scard">
        <div class="${NS}-proc-head"><i>${stage2Done ? '✓' : '◷'}</i><span>${stepLabel('dimensions')}</span></div>
        ${miniStatsHtml([{ n: orgCount, label: 'core orgs' }, { n: gcount, label: 'groups' }])}
        ${sections}${orphanHtml}
        ${runStatus}
      </div>`;
    toBottom();
  }

  // ── In-app confirm dialog ───────────────────────────────────────────
  // Promise-based replacement for window.confirm — same visual system as
  // the rest of the studio (light card, accent/danger primary button).
  // Backdrop click / Escape / Cancel all resolve false.
  function confirmDialog({ title, body, confirmLabel = 'Confirm', danger = false }) {
    return new Promise((resolve) => {
      const overlay = document.createElement('div');
      overlay.className = `${NS}-cfm-overlay`;
      overlay.innerHTML = `
        <div class="${NS}-cfm" role="alertdialog" aria-modal="true">
          <div class="${NS}-cfm-title">${_esc(title)}</div>
          <div class="${NS}-cfm-body">${_esc(body)}</div>
          <div class="${NS}-cfm-actions">
            <button type="button" class="${NS}-cfm-btn" data-cfm="no">Cancel</button>
            <button type="button" class="${NS}-cfm-btn ${danger ? `${NS}-cfm-btn--danger` : `${NS}-cfm-btn--primary`}" data-cfm="yes">${_esc(confirmLabel)}</button>
          </div>
        </div>`;
      const done = (val) => {
        document.removeEventListener('keydown', onKey);
        overlay.remove();
        resolve(val);
      };
      const onKey = (e) => {
        if (e.key === 'Escape') done(false);
        else if (e.key === 'Enter') done(true);
      };
      overlay.addEventListener('click', (e) => {
        if (e.target === overlay) done(false);
        const b = e.target.closest && e.target.closest('[data-cfm]');
        if (b) done(b.dataset.cfm === 'yes');
      });
      document.addEventListener('keydown', onKey);
      el.appendChild(overlay);
      const yes = overlay.querySelector('[data-cfm="yes"]');
      if (yes) yes.focus();
    });
  }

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
    toBottom();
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

    // A question needs an answer — surface the conversation sheet on mobile so
    // the user isn't left staring at the empty workbench wondering where the
    // steps are (they were hidden behind the chat FAB).
    openChatSheetIfMobile();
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

    // cancel() drops the card WITHOUT resolving — used when analysis fails
    // mid-intake so the (now pointless) question stops blocking the flow.
    return {
      promise,
      settle: (chosen) => finish([chosen]),
      cancel: () => { if (!settled) { settled = true; askSlot.innerHTML = ''; } },
    };
  }

  function setPhase(p) {
    state.phase = p;
    renderWork();
  }

  // ── Conversation flow ────────────────────────────────────────────────
  // `openForm` tracks whichever ask-card is currently unanswered, so free
  // text typed into the composer can settle it too (see submitInput).
  let openForm = null;
  // Intake triage history (user/assistant turns before a ready scenario).
  // Lets the router combine a greeting + later details into one scenario.
  let intakeHistory = [];
  let intakeBusy = false;

  // Order matters here per the redesign: lead with the open scenario ask
  // (the user describes what they want, in their own words) — only THEN
  // does the assistant ask the config questions (role, focus areas), each
  // via an anchored ask-card. Once answered, the workbench swaps from the
  // empty state to a review/confirm card (the old Scenario page's fields),
  // and running is a deliberate click, not implicit on the last answer.
  function start() {
    newSession();                 // invalidate any in-flight async from the prior session
    cancelDemoReplay();           // a new session shell kills any running demo choreography
    thread.innerHTML = '';
    askSlot.innerHTML = '';
    stickBottom = true;           // fresh session starts pinned to the bottom
    el.classList.remove(`${NS}-running`); // ensure composer is visible on (re)entry
    input.disabled = false;       // clear any disabled state left by the prior
    sendBtn.disabled = false;     // session so the new one always opens typable
    resetLive();                  // stop consuming a previous session's run
    _chatHistory = [];            // fresh Ask-the-model conversation
    intakeHistory = [];
    intakeBusy = false;
    procCard2El = null; procCard3El = null; procCard4El = null;
    groupsCardEl = null; dimsCardEl = null;
    state.ready = false;
    state.analyzing = false;
    state._analysisSettled = false;
    state._analysisPromise = null;
    state._structEdited = false;
    state.simStarted = false;
    _liveRunOwned = false;   // fresh session — no longer own the prior run
    state.tab = 'graph';
    state.simProgress = 0;
    state.stageIdx = 0;
    state.procBuilding = false;
    state.agentCards = 0;
    state.agentGen = 0;
    state.agentFilter = 'all';
    state.agentPageLimit = 60;
    state.discView = 'all';
    state.reportOpened = false;
    state.feedStep = 0;
    state.simRound = 0;
    state.reports = [];
    state.activeReport = null;
    state.lastRun = null;
    state.role = null;
    state.scenario = '';
    state.analysisFocus = [];
    // A fresh session must NOT inherit the previous run's rounds/agents/etc —
    // reset the run config to defaults (1 round / 10 agents / …). Config-tab
    // "Run new analysis" preserves user edits via startFreshRun(), which does
    // not call start(), so this reset only affects genuinely new sessions.
    state.config = defaultConfig();
    // Fresh editable copies of the Frame-the-Core defaults for this session.
    // Core orgs carry a stable id so a stakeholder group's `by` link survives
    // renames; new orgs get a fresh id from _orgSeq.
    state.decisionCore = SIM.step1_frame_the_core.decision_core.map((c, i) => ({ id: `o${i + 1}`, name: c.name, role: c.role, units: c.units.slice() }));
    state._orgSeq = state.decisionCore.length;
    const idOfName = (nm) => (state.decisionCore.find((o) => o.name === nm) || {}).id || null;
    state.axes = SIM.step1_frame_the_core.expansion_directions.map((d) => ({ short: d.short, desc: d.desc, eg: d.eg, by: idOfName(d.by) }));
    state.setupStep = 1;
    openForm = null;
    // Scenario is FREE TEXT, asked conversationally — no pop-up card. The user
    // just types their scenario into the composer (handled in submitInput). We
    // pre-fill the demo scenario so the walkthrough flows straight into the
    // canned dataset; clear it and type your own to override.
    state.personal = null;
    setSimKind(state.simKind);    // keep the user's last pick; re-sync STAGES
    bubble('sys', isPersonal()
      ? PERSONAL_PROMPT
      : 'What would you like to simulate? Describe a real-world scenario, policy, or event in your own words — the example below is pre-filled, just hit send.');
    input.value = isPersonal() ? PERSONAL_EXAMPLE : SIM.topic;
    setTimeout(() => { input.style.height = 'auto'; input.style.height = Math.min(input.scrollHeight, 120) + 'px'; }, 0);
    renderModeToggle();
    setPhase('scenario');
    // Fresh intake starts in the conversation — open the sheet on mobile so the
    // first prompt + composer are visible without hunting for the chat FAB.
    openChatSheetIfMobile();
  }

  // ── 经济模拟 / 个人决策 ───────────────────────────────────────────────────
  // The user picks the simulation kind explicitly — the backend never guesses
  // it (guessing is how a personal question came back as a macro simulation).
  function isPersonal() { return state.simKind === 'personal'; }
  function personalReportStats() {
    const { countLabel } = personalRunPresentation(LIVE.personal);
    const sections = state.realReport?.sections?.length;
    return sections ? `${countLabel} · ${sections} ${sections === 1 ? 'section' : 'sections'}` : countLabel;
  }
  function personalCompletionHtml() {
    const { countLabel, name, record } = personalRunPresentation(LIVE.personal);
    const models = LIVE.personal.decision?.ensemble?.n;
    const modelCount = models > 1 && LIVE.personal.decision?.sims_total != null ? ` across ${models} independently built models` : '';
    const summary = countLabel === name ? '' : ` · <strong>${_esc(countLabel)}</strong>${modelCount}`;
    const detail = record ? ' See <strong>Agents</strong> for participants and <strong>Discussion</strong> for their records.'
      : ' See <strong>Run</strong> for calculations and <strong>Discussion</strong> for any recorded interactions.';
    return `${_esc(name)} complete${summary}.${detail}`;
  }
  function finishPersonalConversation() {
    bubble('sys', personalCompletionHtml()).classList.add(`${NS}-personal-completion`);
    recordReport();
  }
  function setSimKind(kind) {
    state.simKind = kind === 'personal' ? 'personal' : 'economic';
    STAGES = isPersonal() ? PERSONAL_STAGES : ECON_STAGES;
  }
  function adoptPersonalMode() {
    if (isPersonal()) return;
    setSimKind('personal');
    // Reattach can build economic setup cards before the first typed event arrives.
    groupsCardEl?.remove();
    dimsCardEl?.remove();
    groupsCardEl = null;
    dimsCardEl = null;
    if (state.phase === 'simulating') state.tab = 'run';
  }
  // Segmented toggle in the ask slot above the composer — only before a
  // scenario is submitted (onScenarioText clears the slot).
  function renderModeToggle() {
    askSlot.innerHTML = `<div class="${NS}-modes" role="radiogroup" aria-label="Simulation type">
        <span>Simulate</span>
        <div class="${NS}-review-seg">
          <button type="button" role="radio" data-kind="economic" class="${!isPersonal() ? 'is-on' : ''}" aria-checked="${!isPersonal()}">Economic / social scenario</button>
          <button type="button" role="radio" data-kind="personal" class="${isPersonal() ? 'is-on' : ''}" aria-checked="${isPersonal()}">Personal decision</button>
        </div>
      </div>`;
    askSlot.querySelectorAll('[data-kind]').forEach((b) => b.addEventListener('click', () => {
      const prev = state.simKind;
      if (b.dataset.kind === prev) return;
      setSimKind(b.dataset.kind);
      // Swap the prefilled example only if the user hasn't typed their own.
      const prevExample = prev === 'personal' ? PERSONAL_EXAMPLE : SIM.topic;
      if (!input.value.trim() || input.value === prevExample) {
        input.value = isPersonal() ? PERSONAL_EXAMPLE : SIM.topic;
        input.style.height = 'auto';
        input.style.height = Math.min(input.scrollHeight, 120) + 'px';
      }
      bubble('sys', isPersonal() ? PERSONAL_PROMPT
        : 'Back to an economic / social scenario — describe a policy, event, or shock in your own words.');
      renderModeToggle();
      updateProgressHeader();
      renderWork();
    }));
  }

  // Entry router: classify free text before analyze-topic. meta_chat /
  // needs_clarify stay in the thread with the composer open; ready_scenario
  // hands off to the existing Who's asking? → focus → run pipeline.
  // Reply streams over SSE (typewriter) via /intake-triage/stream.
  async function handleIntakeMessage(text) {
    if (intakeBusy) return;
    // Personal mode skips the triage: it is tuned for economic scenarios and
    // would answer a personal question with clarifying questions (or treat
    // it as chat). The profile card is the personal mode's clarification.
    if (isPersonal()) { onScenarioText(text); return; }
    intakeBusy = true;
    const tok = sessionToken;   // pin this session across the SSE stream await
    input.disabled = true;
    sendBtn.disabled = true;
    const row = bubble(
      'sys',
      `<span class="${NS}-spin" aria-hidden="true"></span>`
      + `Reading your message<span class="${NS}-proc-dots">…</span>`,
    );
    const txtEl = row.querySelector(`.${NS}-txt`);
    let started = false;
    const paint = (acc) => {
      if (!txtEl) return;
      if (!started) { started = true; }
      txtEl.innerHTML = acc
        ? markdownToHtml(acc)
        : `<span class="${NS}-spin" aria-hidden="true"></span>`
          + `Reading your message<span class="${NS}-proc-dots">…</span>`;
      toBottom();
    };
    try {
      const result = await streamTriageIntake(text, intakeHistory, paint);
      // User switched sessions while the intake reply streamed — drop it so it
      // can't set the new session's scenario / kick a stale analyze-topic.
      if (!sessionAlive(tok)) return;
      const reply = (result && result.reply) || '';
      const intent = (result && result.intent) || 'needs_clarify';
      const scenario = ((result && result.scenario) || text).trim();
      intakeHistory = [
        ...intakeHistory,
        { role: 'user', content: text },
        { role: 'assistant', content: reply || (intent === 'ready_scenario' ? scenario : '') },
      ];
      if (intent === 'ready_scenario' && scenario) {
        // Drop an empty / tiny ack bubble so Who's asking? leads cleanly.
        if (!reply || reply.length < 8) row.remove();
        else if (txtEl) txtEl.innerHTML = markdownToHtml(reply);
        onScenarioText(isPersonal() ? text : scenario);
        return;
      }
      el.classList.remove(`${NS}-running`);
      if (txtEl) {
        txtEl.innerHTML = reply
          ? markdownToHtml(reply)
          : 'Describe a concrete scenario, policy, or event — who is involved, where, and what change you want to test.';
      }
      toBottom();
    } catch (e) {
      console.warn('[studio] intake-triage stream failed:', e);
      if (!sessionAlive(tok)) return;   // navigated away — let finally clean up, write nothing
      // Network/LLM hiccup: long text is almost certainly a scenario; short
      // text gets a static guide so we never launch analyze-topic on "hi".
      if (text.trim().length >= 40) {
        row.remove();
        onScenarioText(text);
      } else {
        el.classList.remove(`${NS}-running`);
        if (txtEl) {
          txtEl.innerHTML = 'I simulate real-world scenarios before you decide — policies, events, '
            + 'shocks, or what-ifs. Describe a concrete scenario (what happens, where, '
            + 'and what you want to learn), and I\'ll build the world.';
        }
      }
    } finally {
      intakeBusy = false;
      if (!el.classList.contains(`${NS}-running`)) {
        input.disabled = false;
        sendBtn.disabled = false;
        input.focus();
      }
    }
  }

  // Analysis lifecycle: the "Analyzing…" bubble (flipped in place to the
  // success/error outcome) and a once-only flag for the error.
  let _analyzingBubble = null;
  let _analysisErrored = false;
  const analysisErrorHtml = () =>
    `⚠ The model service is unavailable right now. Please try again in a moment.`
    + `<div class="${NS}-retry-wrap"><button type="button" class="${NS}-retry-analyze">↻ Retry</button>`
    // Local-dev only (see IS_LOCAL_DEV) — there's no backend to call on
    // localhost, so offer a clearly-labelled sample-data path into the real
    // Step 1/2/3 wizard for UI testing. Never renders on a deployed origin.
    + (IS_LOCAL_DEV ? `<button type="button" class="${NS}-devpreview-analyze">🔧 Dev preview (sample data)</button>` : '')
    + `</div>`;

  // Surface an analysis failure THE MOMENT it happens — not after the user has
  // answered the intake questions. Cancels the pending question, drops the
  // seeded template, hands the composer back, and offers Retry.
  function showAnalysisError() {
    if (state.ready || state.simStarted || _analysisErrored) return;
    _analysisErrored = true;
    state.analyzing = false;
    if (openForm) { try { openForm.cancel(); } catch (_) { /* already gone */ } openForm = null; }
    const html = analysisErrorHtml();
    const txt = _analyzingBubble && _analyzingBubble.querySelector(`.${NS}-txt`);
    if (txt) txt.innerHTML = html; else bubble('sys', html);
    _analyzingBubble = null;
    // No mock template as this scenario's structure; reopen the composer.
    state.decisionCore = [];
    state.axes = [];
    askSlot.innerHTML = '';
    el.classList.remove(`${NS}-running`);
    input.disabled = false;
    sendBtn.disabled = false;
    renderWork();       // right panel back to the empty "nothing running yet" state
  }

  // Kick the real topic analysis in the background. Extracted so Retry can
  // re-run it without re-asking the intake questions. A failure surfaces
  // immediately (below) — the template orgs never match the backend's world,
  // so they must never show as this scenario's structure.
  function startAnalysis(text) {
    _analysisErrored = false;
    state._analysis = null;
    state._analysisSettled = false;
    const tok = sessionToken;   // pin this scenario's session
    state._analysisPromise = analyzeTopic(text)
      // Only apply if still in the SAME session — a slow analysis for scenario A
      // must not overwrite scenario B after the user hit New simulation mid-flight.
      .then((d) => { if (sessionAlive(tok)) applyAnalysis(d); return d; })
      .catch((e) => { console.debug('[studio] analyze-topic failed:', e && e.message); return null; })
      .finally(() => { if (sessionAlive(tok)) state._analysisSettled = true; });
    // The moment analysis fails, error out — don't wait for the intake answers.
    // Keys off state._analysis (set only when a usable decision core came back),
    // so a degraded success:true-with-empty-structure counts as a failure too.
    state._analysisPromise.then(() => { if (sessionAlive(tok) && !state._analysis) showAnalysisError(); });
  }

  function onScenarioText(text) {
    state.scenario = text;
    // Composer hides from scenario-submit until the run completes (report
    // phase brings it back as Ask-the-model). The intake questions resolve
    // via their cards; free text has no job in between.
    el.classList.add(`${NS}-running`);
    input.disabled = true;
    sendBtn.disabled = true;
    askSlot.innerHTML = '';   // the 经济/个人 toggle is a pre-submit choice
    if (isPersonal()) { startPersonalIntake(text); return; }
    startAnalysis(text);
    // Both intake questions moved into Step 3 ("who is this for" + "what should
    // it weight"), which sits AFTER the decision core and stakeholder groups
    // exist. Asked here they were guesses: the user hadn't yet seen which
    // organizations this scenario actually produces. Nothing to ask now, so go
    // straight to the analysis wait.
    bubble('sys', 'Got it — analyzing the scenario to build the world.');
    awaitAnalysisThenReveal();
  }

  // Personal mode: read the person's numbers (analyze-personal), then open
  // the profile card. A failed read still opens the card — empty, every
  // required field flagged — so the user can type the numbers in.
  function startPersonalIntake(text) {
    const tok = sessionToken;
    state.analyzing = true;
    state.ready = false;
    const b = bubble('sys', `<span class="${NS}-spin" aria-hidden="true"></span>`
      + `Reading the decision from your question<span class="${NS}-proc-dots">…</span>`);
    renderWork();
    updateProgressHeader();
    analyzePersonal(text)
      .catch((e) => { console.debug('[studio] analyze-personal failed:', e && e.message); return null; })
      .then((d) => {
        if (!sessionAlive(tok) || state.simStarted) return;
        state.analyzing = false;
        const txt = b.querySelector(`.${NS}-txt`);
        if (d && d.kind === 'safety') {
          // No simulation for a safety question — say so and hand the
          // composer back; the mode toggle stays where it was.
          if (txt) txt.innerHTML = `⚠ ${_esc(d.message || 'This question is not simulated here.')}`;
          state.ready = false;
          el.classList.remove(`${NS}-running`);
          input.disabled = false;
          sendBtn.disabled = false;
          renderWork();
          updateProgressHeader();
          return;
        }
        const card = d && (d.inputs || d.profile) ? normalizeCard(d) : null;
        if (card) {
          state.personal = card;
          const miss = personalBlocking(card);
          const nOpt = card.options.filter((o) => (o.label || '').trim()).length;
          if (txt) {
            txt.innerHTML = miss.length
              ? `Read what I could. Still needed on the card below: ${_esc(miss.join(', '))}.`
              : `✓ Read the decision — ${nOpt} options, ${card.inputs.filter((i) => i.value != null).length} numbers from your question. Check the card below, then run.`;
          }
        } else {
          state.personal = emptyPersonal(text);
          if (txt) txt.innerHTML = '⚠ Could not read the question automatically — fill in the options on the card below.';
        }
        state.ready = true;
        state.setupStep = 1;
        renderWork();
        showReviewForm();
        updateProgressHeader();
      });
  }

  function wirePersonalCard(root = askSlot, onRedraw = showReviewForm, opts = {}) {
    const isConfigTab = Boolean(opts && opts.isConfigTab);
    const P = state.personal;
    if (!P || !root) return;
    const runBtn = root.querySelector(`#${NS}-pf-run`);
    const blockEl = root.querySelector(`#${NS}-pf-block`);
    const scnInput = root.querySelector('[data-pf-scenario]');
    if (scnInput) scnInput.addEventListener('input', () => {
      state.scenario = scnInput.value;
      P.summary = scnInput.value;
    });
    const restoreBtn = root.querySelector(`#${NS}-pf-restore`);
    if (restoreBtn) {
      if (!state.personalLastRun) restoreBtn.disabled = true;
      restoreBtn.addEventListener('click', () => {
        const lr = state.personalLastRun;
        if (!lr) return;
        state.scenario = lr.scenario;
        state.personal = normalizeCard(JSON.parse(JSON.stringify(lr.card)));
        onRedraw();
      });
    }
    root.querySelectorAll('[data-engine-mode]').forEach((btn) => btn.addEventListener('click', () => {
      const targetMode = btn.dataset.engineMode;
      const curMode = P.template === 'experiment' ? 'experiment'
        : P.template === 'survey' ? 'survey'
          : P.template === 'sandbox' ? 'sandbox' : 'personal';
      if (!targetMode || targetMode === curMode || state.analyzing || (!isConfigTab && state.simStarted)) return;
      const q = (state.scenario || P.summary || '').trim();
      if (!q) return;
      const tok = sessionToken;
      state.analyzing = true;
      btn.disabled = true;
      const b = bubble('sys', `<span class="${NS}-spin" aria-hidden="true"></span>`
        + `Switching simulation engine to <strong>${_esc(targetMode)}</strong><span class="${NS}-proc-dots">…</span>`);
      analyzePersonal(q, { force_mode: targetMode })
        .catch((e) => { console.debug('[studio] engine switch failed:', e && e.message); return null; })
        .then((d) => {
          if (!sessionAlive(tok) || (!isConfigTab && state.simStarted)) return;
          state.analyzing = false;
          const txt = b.querySelector(`.${NS}-txt`);
          if (d && (d.inputs || d.profile)) {
            state.personal = normalizeCard(d);
            if (txt) txt.innerHTML = `✓ Switched simulation engine to <strong>${_esc(targetMode)}</strong>. Check the ${isConfigTab ? 'Config tab' : 'card below'}, then run.`;
          } else if (txt) {
            txt.innerHTML = '⚠ Could not switch engine right now — keeping the current card.';
          }
          onRedraw();
          updateProgressHeader();
        });
    }));
    const inputOf = (id) => (P.inputs || []).find((i) => i.id === id);
    const syncBlocking = () => {
      const blocking = personalBlocking(P);
      root.querySelectorAll(`.${NS}-pf-field[data-k]`).forEach((f) => {
        const i = inputOf(f.dataset.k);
        f.classList.toggle('is-missing', !!(i && i.required && (i.value == null || i.value === '')));
      });
      if (runBtn) runBtn.disabled = blocking.length > 0;
      if (blockEl) blockEl.textContent = blocking.length ? `Still needed: ${blocking.join(', ')}` : '';
    };
    // Typing never re-renders the card (that would steal focus) — only the
    // missing markers and the Run button follow the values. Structural edits
    // (add/remove an option or a what-if) re-render it.
    root.querySelectorAll('input[data-in]').forEach((inp) => inp.addEventListener('input', () => {
      const i = inputOf(inp.dataset.in);
      if (!i) return;
      i.value = inputParsed(i, inp.value);
      i.confirmed = i.value != null;
      syncBlocking();
    }));
    const cur = root.querySelector('input[data-cur]');
    if (cur) cur.addEventListener('input', () => { P.currency = cur.value.trim().toUpperCase() || 'USD'; });
    const hz = root.querySelector('input[data-horizon]');
    if (hz) hz.addEventListener('input', () => { const v = hz.value.trim(); P.horizon_years = v === '' || Number.isNaN(+v) ? null : +v; });
    root.querySelectorAll('input[data-opt]').forEach((inp) => inp.addEventListener('input', () => {
      const i = +inp.dataset.opt;
      P.options[i] = { ...(P.options[i] || { id: `o${i + 1}` }), label: inp.value };
      syncBlocking();
    }));
    root.querySelectorAll('[data-delopt]').forEach((b) => b.addEventListener('click', () => {
      P.options.splice(+b.dataset.delopt, 1);
      onRedraw();
    }));
    const addOpt = root.querySelector('[data-addopt]');
    if (addOpt) addOpt.addEventListener('click', () => {
      P.options.push({ id: `o${P.options.length + 1}`, label: '' });
      onRedraw();
    });
    const useWeights = root.querySelector('[data-use-dim-weights]');
    if (useWeights) useWeights.addEventListener('change', () => {
      P.weights_confirmed = useWeights.checked;
      onRedraw();
    });
    root.querySelectorAll('select[data-dimw]').forEach((s) => s.addEventListener('change', () => {
      P.dimensions[+s.dataset.dimw].weight = +s.value;
    }));
    root.querySelectorAll('[data-dimdir]').forEach((b) => b.addEventListener('click', () => {
      const d = P.dimensions[+b.dataset.dimdir];
      d.better = d.better === 'lower' ? 'higher' : 'lower';
      onRedraw();
    }));
    root.querySelectorAll('input[data-sim]').forEach((inp) => inp.addEventListener('input', () => {
      P.sim = P.sim || {};
      P.sim[inp.dataset.sim] = +inp.value;
      const lbl = root.querySelector(`[data-simv="${inp.dataset.sim}"]`);
      if (lbl) lbl.textContent = inp.value;
      const est = root.querySelector('[data-simest]');
      if (est) est.textContent = simEstimate(P.sim);
    }));
    root.querySelectorAll('[data-delvar]').forEach((b) => b.addEventListener('click', () => {
      P.variants.splice(+b.dataset.delvar, 1);
      onRedraw();
    }));
    root.querySelectorAll('[data-addvar]').forEach((b) => b.addEventListener('click', () => {
      const v = variantPresets(P)[+b.dataset.addvar];
      if (v) { P.variants = (P.variants || []).concat([v]); onRedraw(); }
    }));
    const varAdd = root.querySelector('[data-varadd]');
    if (varAdd) varAdd.addEventListener('click', () => {
      const id = root.querySelector('select[data-varin]').value;
      const i = inputOf(id);
      const raw = root.querySelector('input[data-varval]').value;
      const val = i ? inputParsed(i, raw) : null;
      if (!i || val == null) return;
      const shown = /^money/.test(i.unit) ? fmtMoney(val, P.currency) : i.unit === 'ratio' ? fmtPct(val) : String(val);
      P.variants = (P.variants || []).concat([{ key: `v_${id}_${(P.variants || []).length + 1}`,
        label: `${i.label} → ${shown}`, change: { [id]: val } }]);
      onRedraw();
    });
    if (runBtn) runBtn.addEventListener('click', () => {
      if (personalBlocking(P).length) return;
      const optsLbl = (P.options || []).map((o) => o && (o.label || '').trim()).filter(Boolean);
      bubble('user', `${isConfigTab ? 'Re-run' : 'Run'}: ${optsLbl.map(_esc).join(' vs ')}`);
      runSimulation();
    });
    syncBlocking();
  }

  // Retry after an analysis failure — re-run analyze for the SAME scenario
  // (the intake answers are already captured). Reuses the clicked error bubble
  // (bubbleEl) so the loading/outcome flips IN PLACE instead of stacking a new
  // box on every retry.
  // Local-dev-only shortcut (see IS_LOCAL_DEV in ../lib/invite.js): there's no
  // backend on localhost to generate a real decision core, so this seeds
  // CLEARLY-LABELLED sample orgs/stakeholders and jumps straight to the real
  // Step 1/2/3 wizard — same code path a real analysis would reveal, just
  // fed fake data, so the actual UI (including the new Step 3 seat picker)
  // can be clicked through and verified without a backend. Every seeded
  // name is prefixed "Sample" so it can never be mistaken for a real result.
  function seedDevPreview(bubbleEl) {
    if (!state.scenario || state.ready || state.simStarted) return;
    _analysisErrored = false;
    state.analyzing = false;
    state.decisionCore = [
      { name: 'Sample Org A — Finance Ministry', role: 'Controls budget allocation', units: ['Budget office', 'Treasury'] },
      { name: 'Sample Org B — Central Bank', role: 'Sets policy rate', units: ['Monetary policy committee'] },
      { name: 'Sample Org C — Regulator', role: 'Approves licenses', units: ['Licensing unit'] },
    ];
    state.axes = [
      { short: 'Investors', desc: 'Institutional & retail investors', eg: 'Funds, banks', by: 'Sample Org B — Central Bank' },
      { short: 'Local firms', desc: 'Firms affected by the policy', eg: 'SMEs, corporates', by: 'Sample Org A — Finance Ministry' },
    ];
    const txt = bubbleEl && bubbleEl.querySelector(`.${NS}-txt`);
    const html = '🔧 <strong>Dev preview</strong> — sample organizations/stakeholders below (no backend call). '
      + 'Configuration ready — three quick setup steps: organizations, stakeholder groups, then your perspective. Edit any of them, then run.';
    if (txt) txt.innerHTML = html; else bubble('sys', html);
    state.ready = true;
    state.setupStep = 0;
    renderWork();
    showReviewForm();
  }

  function retryAnalysis(bubbleEl) {
    if (!state.scenario || state.ready || state.simStarted) return;
    el.classList.add(`${NS}-running`);   // hide composer again during the retry
    input.disabled = true;
    sendBtn.disabled = true;
    _analyzingBubble = bubbleEl || null;   // reuse this bubble for the retry cycle
    startAnalysis(state.scenario);
    awaitAnalysisThenReveal();
  }

  // Reveal the setup once analysis succeeds. Failure is handled immediately by
  // showAnalysisError (fired from startAnalysis) — this only reveals the
  // success path, or converts a 30s hang into the same error.
  function awaitAnalysisThenReveal() {
    if (_analysisErrored || state.ready || state.simStarted) return;
    const tok = sessionToken;   // pin the session across the analysis wait
    const reveal = () => {
      if (!sessionAlive(tok)) return;                       // user switched sessions — don't reveal into it
      if (state.ready || state.simStarted || _analysisErrored) return;
      state.analyzing = false;
      if (!state._analysis) { showAnalysisError(); return; }
      // Flip the loading bubble into its success outcome (not a new message
      // stacked under a stale spinner).
      const txt = _analyzingBubble && _analyzingBubble.querySelector(`.${NS}-txt`);
      if (txt) txt.innerHTML = '✓ Scenario analyzed — the decision core and stakeholder groups below are generated from it.';
      _analyzingBubble = null;
      bubble('sys', 'Configuration ready — first confirm the <strong>analysis parameters</strong>, then three quick setup steps: the <strong>organizations</strong> that drive the outcome, the <strong>stakeholder groups</strong> around them, and finally <strong>your perspective</strong> — now that you can see the actual landscape. Edit any of them, then run.');
      state.ready = true;
      state.setupStep = 0;  // open on the config pre-step, before Step 1
      renderWork();       // right panel swaps the analyzing state for the Frame-the-Core preview
      showReviewForm();   // the review/confirm form lives above the composer, not in the right panel
    };
    if (state._analysisSettled) { reveal(); return; }
    state.analyzing = true;
    const spinHtml = `<span class="${NS}-spin" aria-hidden="true"></span>`
      + 'Analyzing your scenario — identifying the real decision core and '
      + `stakeholder groups<span class="${NS}-proc-dots">…</span>`;
    // Reuse the existing bubble (a Retry click reuses its error bubble) instead
    // of stacking a fresh one; only create a new bubble on the first analysis.
    if (_analyzingBubble) {
      const txt = _analyzingBubble.querySelector(`.${NS}-txt`);
      if (txt) txt.innerHTML = spinHtml; else _analyzingBubble = bubble('sys', spinHtml);
    } else {
      _analyzingBubble = bubble('sys', spinHtml);
    }
    renderWork();         // right panel shows the analyzing placeholder
    // Reveal on the analysis's ACTUAL settlement — not on a fixed deadline. A
    // sluggish gateway can take 60s+ to return a perfectly good analysis, and
    // racing a 30s timer (the July-21 fail-loudly change) turned that slow-but-
    // successful case into a hard "model service unavailable" error. A GENUINE
    // failure still errors the moment the promise settles without a decision
    // core (see startAnalysis's own .then) — so here we only reveal success,
    // keep waiting while it's merely slow, and hard-cap a truly stuck request.
    let settledHandled = false;
    state._analysisPromise.then(() => {
      if (settledHandled) return;
      settledHandled = true;
      reveal();
    });
    // Past ~30s but still running: reassure, don't fail — keep the spinner up.
    setTimeout(() => {
      if (settledHandled || !sessionAlive(tok) || state._analysis || _analysisErrored) return;
      const txt = _analyzingBubble && _analyzingBubble.querySelector(`.${NS}-txt`);
      if (txt) {
        txt.innerHTML = `<span class="${NS}-spin" aria-hidden="true"></span>`
          + 'Still analyzing — this scenario is taking a little longer than usual'
          + `<span class="${NS}-proc-dots">…</span>`;
      }
    }, 30000);
    // Safety net: if the request is genuinely stuck (never settles), surface the
    // error so the user isn't left on a spinner forever. Generous cap so a slow-
    // but-successful analysis still lands (observed sluggish runs ~60s).
    setTimeout(() => {
      if (settledHandled || !sessionAlive(tok) || state.ready || state.simStarted || _analysisErrored) return;
      if (state._analysisSettled) return;   // it settled — reveal() owns the outcome
      settledHandled = true;
      showAnalysisError();
    }, 180000);
  }

  // Render the "Ready to run" review form into the anchored ask-slot (left,
  // above the composer) — same place the question cards appear.
  function showReviewForm() {
    askSlot.innerHTML = `<div class="${NS}-ask ${NS}-ask--review">${reviewHtml()}</div>`;
    wireReview();
    // The confirm/Run card is the last intake beat — make sure it's visible on
    // mobile rather than hidden behind the chat FAB.
    openChatSheetIfMobile();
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

  // The run PROCESS streams as evolving cards in the LEFT conversation
  // (Kimi-style running log), not in the right panel. One card per narrative
  // step so they read as distinct beats, not one long block:
  //   Card 1 — Populate the World  (agent-persona cards stream in)
  //   Card 2 — Run the Simulation  (round progress + action feed)
  let procCard2El = null, procCard3El = null, procCard4El = null;

  // Every step card is created lazily by its OWN trigger, and those triggers do
  // not arrive in step order: `sim_queued` precedes populate, a completion
  // status poll can beat the cursor-0 timeline replay, and restore/reattach
  // close the beats out of band. Blind appendChild is what put "Step 5 ·
  // Distill" above "Step 3 · Populate" in the thread. Anchor each card to its
  // step number and drop it into that slot instead, so the column always reads
  // 1 → 5 whichever card gets built first. Bubbles stay unnumbered and keep
  // their natural append position.
  function placeStageCard(node, stage) {
    node.dataset.stage = String(stage);
    const later = Array.from(thread.querySelectorAll('[data-stage]'))
      .find((n) => Number(n.dataset.stage) > stage);
    if (later) thread.insertBefore(node, later);
    else thread.appendChild(node);
    return node;
  }

  function newProcCard(stage) {
    const d = document.createElement('div');
    d.className = `${NS}-msg ${NS}-msg--sys`;
    return placeStageCard(d, stage);
  }

  // The Step-4 card must exist whenever the simulation beat is closed out —
  // including the paths that never run startRunSim() because the stage index
  // already moved past populate (completion poll ahead of the replay, restore,
  // a populateDoneLive that threw before its handoff). Those paths used to
  // leave a Step-3 → Step-5 hole where Step 4 should be. Separate from
  // startRunSim() because that one also RESETS the round counters, which is
  // wrong when the rounds already happened.
  function ensureRunSimCard() {
    if (procCard3El) return;
    procCard3El = newProcCard(4);
    refreshProc3();
  }

  // The stage-2 run progress (stakeholder expansion → world building) lives
  // as a status footer ON the Step-2 record card — a separate proc card
  // duplicated the "Step 2 · Stakeholder Groups" header. This refresh is
  // called from the events that advance that stage.
  function refreshDimsStatus() {
    try { if (dimsCardEl) recordDimsCard(); } catch (_) { /* cosmetic */ }
  }

  // Short faction label — drops the "Ecosystem · " prefix for compact tags.
  function facShort(name) { return String(name).replace(/^Ecosystem\s*·\s*/, ''); }

  // Profile-avatar helpers for the agent cards: initials from the name, and a
  // deterministic accent colour — core agents inherit their org's colour, the
  // rest get a stable colour hashed from their faction.
  function agentColor(a) {
    if (a.is_core) {
      const oi = state.decisionCore.findIndex((o) => o.name === a.faction);
      if (oi >= 0) return ORG_PALETTE[oi % ORG_PALETTE.length];
    }
    const s = String(a.faction || a.name);
    let h = 0; for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
    const soft = ['#5B9BD5', '#6BBF59', '#E8A33D', '#8B7FE8', '#3DB0A8', '#E86F9E'];
    return soft[h % soft.length];
  }

  // "Step N · Name" for a stage, derived from STAGES so every card's number
  // stays in lockstep with the pipeline (no hand-numbered headers to drift).
  function stepLabel(slug) {
    const i = STAGES.findIndex((s) => s.slug === slug);
    return `Step ${i + 1} · ${STAGES[i].name}`;
  }

  // A compact metrics strip for the top of a step card — `[{ n, label }]`.
  function miniStatsHtml(stats) {
    return `<div class="${NS}-mstats">${stats.map((s) =>
      `<div class="${NS}-mstat"><b>${_esc(s.n)}</b><span>${_esc(s.label)}</span></div>`).join('')}</div>`;
  }

  // The axes = the user's edited Step-2 dimensions, each carrying a
  // stakeholder count from the matching SIM direction (or a plausible default
  // for a hand-added dimension). Feeds the Dimensions setup card so editing a
  // dimension changes the recruited ecosystem size shown there.
  function ecoDirs() {
    // Prefer the confirmed preview group list (state.axes) as the roster;
    // overlay real per-axis counts from axis_expanded when present. This
    // keeps "12 groups" stable while stakeholder totals fill in.
    const named = state.axes.filter((a) => (a.short || '').trim());
    if (LIVE.active && LIVE.axes.length) {
      if (!named.length) {
        return LIVE.axes.map((a) => ({ short: a.short, count: a.count || 0 }));
      }
      return named.map((a) => {
        const k = a.short.trim().toLowerCase();
        const hit = LIVE.axes.find((l) => {
          const lk = (l.short || '').trim().toLowerCase();
          return lk === k || lk.startsWith(k) || k.startsWith(lk);
        });
        return { short: a.short.trim(), count: hit ? (hit.count || 0) : null };
      });
    }
    // Live run but the real counts haven't arrived yet: the sizes are simply
    // UNKNOWN — never show the mock 40-per-group estimates as if they were
    // data (a "440 stakeholders" total seconds after Run-click reads as
    // fabricated, because it is).
    if (liveOn()) {
      return named.map((a) => ({ short: a.short.trim(), count: null }));
    }
    const byShort = {};
    SIM.step2_map_the_ecosystem.directions.forEach((d) => { byShort[d.short] = d.count; });
    return named.map((a) => ({ short: a.short.trim(), count: byShort[a.short.trim()] || 40 }));
  }

  // One persona profile card — shared by the Step-3 stream and the Population tab.
  // The full population = the featured sample personas + synthesized members
  // per faction, so the Population tab reads like a real crowd (not just 6).
  // Cached once per session so avatars/positions stay stable across re-renders.
  let _population = null;

  // ── Real persona profiles ───────────────────────────────────────────────
  // agent_spawned events only carry the roster line (name/type/profession/
  // summary) — the FULL persona (age, gender, MBTI, country, real bio, the
  // ~2000-char persona text, interested_topics) lives in the backend's
  // reddit_profiles.json. Fetched lazily once (Population tab / first modal
  // click) and merged into LIVE.agents in place, so cards and the detail
  // modal show the real person instead of demo-template filler.
  let _realProfilesLoaded = false;
  let _realProfilesPromise = null;
  // Merge full profile records into LIVE.agents by name — shared by the
  // network path (ensureRealProfiles) and the Live-demo snapshot path.
  function mergeProfilesIntoAgents(profiles) {
    const byName = new Map();
    (profiles || []).forEach((p) => {
      const k = String(p.name || p.username || '').trim().toLowerCase();
      if (k && !byName.has(k)) byName.set(k, p);
    });
    let merged = 0;
    LIVE.agents.forEach((a) => {
      const p = byName.get(String(a.name || '').trim().toLowerCase());
      if (!p) return;
      if (p.age) a.age = p.age;
      if (p.gender) a.gender = p.gender;
      if (p.mbti) a.mbti = p.mbti;
      if (p.country) a.country = p.country;
      if (p.profession) a.profession = p.profession;
      if (p.bio) a.bio = p.bio;
      if (p.persona) a.persona = p.persona;
      if (Array.isArray(p.interested_topics) && p.interested_topics.length) a.topics = p.interested_topics;
      merged += 1;
    });
    if (merged) {
      _population = null;          // Population view rebuilds with real fields
      _realProfilesLoaded = true;
    }
    return merged;
  }
  async function ensureRealProfiles() {
    if (_realProfilesLoaded) return true;
    if (_realProfilesPromise) return _realProfilesPromise;
    _realProfilesPromise = (async () => {
      const pid = studioProjectId();
      if (!pid || !liveOn()) return false;
      try {
        const { authFetchJson } = await import('../lib/api.js');
        const sims = await authFetchJson(`/api/simulation/list?project_id=${encodeURIComponent(pid)}`);
        const rows = (sims && sims.data && (sims.data.simulations || sims.data)) || [];
        const sid = (Array.isArray(rows) ? (rows[0] || {}) : rows).simulation_id;
        if (!sid) return false;
        const res = await authFetchJson(`/api/simulation/${encodeURIComponent(sid)}/profiles?platform=reddit`);
        const profiles = (res && res.data && res.data.profiles) || [];
        if (!profiles.length) return false;
        return mergeProfilesIntoAgents(profiles) > 0;
      } catch (e) {
        console.debug('[studio] real profiles skipped:', e && e.message);
        return false;
      } finally {
        // Not loaded (mid-run without a project id, transient error) → allow
        // a later retry instead of caching the failure for the session.
        if (!_realProfilesLoaded) _realProfilesPromise = null;
      }
    })();
    return _realProfilesPromise;
  }
  function populationAgents() {
    if (isPersonal()) {
      const { record } = personalRunPresentation(LIVE.personal);
      if (record) return record.participants;
    }
    // Real run: the Population tab shows the actual spawned agents.
    if (LIVE.active && LIVE.agents.length) return LIVE.agents;
    if (_population) return _population;
    // A real run is in progress but hasn't spawned agents yet (Stages 1-2) —
    // return EMPTY rather than the SIM Fed-scenario sample, so the tab shows a
    // "populating…" empty state instead of fabricated personas posing as this
    // run's population. Only the pure-mock demo (no live run) shows the sample.
    if (liveOn()) return [];
    const out = SIM.step3_populate_the_world.sample_agents.slice();
    const factions = SIM.step3_populate_the_world.factions;
    const first = ['David', 'Mei', 'Rajesh', 'Sarah', 'Kenji', 'Aisha', 'Wei', 'Priya', 'Marcus', 'Yuki', 'Arun', 'Lena', 'Hao', 'Nadia', 'Sam', 'Ivy', 'Ravi', 'Rina', 'Omar', 'Cindy', 'Jun', 'Lisa', 'Karan', 'Fang'];
    const last = ['Park', 'Lim', 'Kumar', 'Chen', 'Sato', 'Rahman', 'Zhang', 'Sharma', 'Tan', 'Ong', 'Nair', 'Koh', 'Wu', 'Lee', 'Goh', 'Yap', 'Sim', 'Teo', 'Das', 'Loh'];
    const tpl = {
      'US Federal Reserve (FOMC)': { type: 'PolicyMaker', prof: '政策研究', bio: '跟踪就业与通胀数据,评估后续降息空间' },
      'Monetary Authority of Singapore': { type: 'PolicyMaker', prof: '市场操作', bio: '管理 SGD 区间,监测跨境资金流' },
      'Bank Indonesia': { type: 'PolicyMaker', prof: '外汇操作', bio: '评估印尼盾波动与临时干预窗口' },
      'Bank of Thailand': { type: 'PolicyMaker', prof: '储备管理', bio: '关注资本流动与政策利率路径' },
      'Ecosystem · Sovereign funds': { type: 'InstitutionalInvestor', prof: '资产配置', bio: '布局 ASEAN 股债,看重长期利差' },
      'Ecosystem · Hedge funds': { type: 'HedgeFundPM', prof: '宏观交易', bio: '围绕利差与汇率做多空对冲' },
      'Ecosystem · Regional banks': { type: 'BankStrategist', prof: '银行策略', bio: '重定价结算流与本币资金成本' },
      'Ecosystem · Retail & media': { type: 'RetailInvestor', prof: '散户 / 自媒体', bio: '跟随热点与本币升值预期' },
    };
    const genders = ['M', 'F'], mbtis = ['INTJ', 'ENTP', 'ESTJ', 'INFJ', 'ISTP', 'ENFP'], countries = ['SG', 'ID', 'MY', 'TH', 'US', 'HK'];
    // Name pool with both first + last varied per entry (no runs of one surname).
    const pool = [];
    for (let i = 0; i < 60; i++) pool.push(`${first[i % first.length]} ${last[(i * 7) % last.length]}`);
    let n = 0;
    factions.forEach((fac) => {
      const t = tpl[fac.name] || { type: 'Agent', prof: '参与者', bio: '参与讨论' };
      for (let k = 0; k < 5; k++) {
        const nm = pool[n % pool.length]; n += 1;
        out.push({ name: nm, type: t.type, faction: fac.name, is_core: fac.is_core, age: 26 + ((n * 7) % 34), gender: genders[n % 2], mbti: mbtis[n % mbtis.length], country: countries[n % countries.length], profession: t.prof, bio: t.bio });
      }
    });
    _population = out;
    return out;
  }

  // Persona names arrive as "Org·Role" (e.g. "US Treasury Department·Carbon Tax
  // Revenue Administration Manager"). The org already shows on the card's
  // faction line, so drop that prefix and keep just the role — far shorter, no
  // redundancy. Plain person-names (no "·") pass through unchanged.
  function shortAgentName(a) {
    let n = (a.name || '').trim();
    const fac = (a.faction || '').trim();
    if (fac && n.toLowerCase().startsWith(fac.toLowerCase())) {
      const rest = n.slice(fac.length).replace(/^\s*[·:：|\-–—]\s*/, '').trim();
      if (rest) return rest;
    }
    const parts = n.split(/\s*·\s*/);
    return parts.length > 1 ? parts[parts.length - 1].trim() : n;
  }
  function agentCardKey(a) {
    return a.recordProfile ? a.id : a.name;
  }
  function agentProfileHtml(a) {
    // MirrorFace-style card: name + @org handle, a short description, and a few
    // tags (type + focus topics). Demographics (age/gender/MBTI/country) are
    // intentionally dropped — they cluttered the card without adding meaning.
    const topics = a.recordProfile?.tags ?? ((Array.isArray(a.topics) && a.topics.length) ? a.topics : agentFocus(a));
    const shown = (topics || []).slice(0, 3);
    const extra = Math.max(0, (topics || []).length - shown.length);
    const typeLabel = (a.type || '').trim();
    const tags = (typeLabel || shown.length) ? `
        <div class="${NS}-agent-tags">
          ${typeLabel ? `<span class="${NS}-agent-type">${_esc(typeLabel)}</span>` : ''}
          ${shown.map((t) => `<span class="${NS}-agent-tag">${_esc(t)}</span>`).join('')}
          ${extra ? `<span class="${NS}-agent-more">+${extra}</span>` : ''}
        </div>` : '';
    return `
      <div class="${NS}-agent ${NS}-agent--link ${a.is_core ? 'is-core' : ''}" data-agent="${_esc(agentCardKey(a))}" role="button" tabindex="0">
        <div class="${NS}-agent-top">
          <span class="${NS}-agent-av" style="--c:${agentColor(a)}"><img src="${AVATAR_URL(a.name)}" alt="" loading="lazy"></span>
          <div class="${NS}-agent-hd">
            <b class="${NS}-agent-name" title="${_esc(a.name)}">${_esc(shortAgentName(a))}</b>
            ${a.faction ? `<span class="${NS}-agent-handle">@${_esc(facShort(a.faction))}</span>` : ''}
          </div>
          ${a.is_core ? `<span class="${NS}-agent-core">core</span>` : ''}
        </div>
        ${a.bio ? `<div class="${NS}-agent-desc">${_esc(a.bio)}</div>` : ''}
        ${tags}
      </div>`;
  }
  // ── Agent profile modal ───────────────────────────────────────────────
  // Focus topics + a synthesized "detailed persona" derived from the agent's
  // faction/type, so clicking any profile opens a rich, on-brand detail sheet.
  const AGENT_FOCUS = {
    'US Federal Reserve (FOMC)': ['Monetary policy', 'Rate path', 'Jobs & inflation', 'Market comms'],
    'Monetary Authority of Singapore': ['SGD NEER', 'Financial stability', 'Cross-border flows', 'FX band'],
    'Bank Indonesia': ['IDR exchange rate', 'Policy rate', 'FX intervention', 'Capital flows'],
    'Bank of Thailand': ['THB moves', 'Policy rate', 'Reserve mgmt', 'Capital flows'],
    'Sovereign funds': ['Asset allocation', 'Valuation recovery', 'Long-run carry', 'Cross-border investing'],
    'Global IBs': ['Sell-side research', 'Fund flows', 'Rates trading', 'Strategy calls'],
    'Hedge funds': ['Macro trading', 'Carry & spreads', 'FX hedging', 'Volatility'],
    'Regional banks': ['Local funding cost', 'Settlement flows', 'Credit pricing', 'Liquidity'],
    'FX desks': ['Spot & forwards', 'Rate swaps', 'FX volatility', 'Market making'],
    'Exporters': ['Export receipts', 'FX exposure', 'Cost pass-through', 'Order cycle'],
    'Retail & media': ['Market sentiment', 'Trend following', 'Currency upside', 'Narrative spread'],
  };
  function agentFocus(a) {
    return AGENT_FOCUS[facShort(a.faction)] || AGENT_FOCUS[a.faction] || ['Market view', 'Risk appetite', 'Fund flows'];
  }
  // Turn the persona's "Authority ★★ · Influence ★★★ · Knowledge ★★" line into
  // discrete, labelled star meters instead of one cramped text run.
  function personaMetricsHtml(starsLine) {
    if (!starsLine) return '';
    const metrics = String(starsLine).split(/\s*[·、|]\s*/).map((p) => {
      const filled = (p.match(/★/g) || []).length;
      const label = p.replace(/[★☆]+/g, '').replace(/[:：]\s*$/, '').trim();
      return label && filled ? { label, filled } : null;
    }).filter(Boolean);
    if (!metrics.length) return '';
    const max = Math.max(5, ...metrics.map((m) => m.filled));
    return `<div class="${NS}-pm-metrics">${metrics.map((m) => `
      <div class="${NS}-pm-metric">
        <span class="${NS}-pm-metric-l">${_esc(m.label)}</span>
        <span class="${NS}-pm-metric-stars" aria-label="${m.filled}/${max}">${'★'.repeat(m.filled)}<span class="${NS}-pm-metric-off">${'★'.repeat(Math.max(0, max - m.filled))}</span></span>
      </div>`).join('')}</div>`;
  }
  function agentDetailCards(a) {
    const fac = facShort(a.faction);
    return [
      { t: 'Event history', d: 'Personal experience tied to this topic', body: `As a ${a.type} in ${fac}, has tracked the Fed's 50bp cut and its spillover into ASEAN markets.` },
      { t: 'Behavior profile', d: 'Habits & tone on social platforms', body: `${a.mbti || 'Analytical'} decision style — ${a.is_core ? 'measured, sticks to the official line' : 'direct, speaks through positions and data'}.` },
      { t: 'Signature memory', d: 'Formative experience shaping their views', body: 'Lived through capital outflows in the last hiking cycle — highly sensitive to narrowing rate differentials.' },
      { t: 'Social graph', d: 'Relationships & interaction circle', body: `Interacts mainly with ${fac} peers and ${a.is_core ? 'market participants' : 'policy-comms channels'}; influence concentrated within the bloc.` },
    ];
  }
  // World-derived agents store the ROLE-BOUNDING prompt in `persona`
  // (population_from_world.persona_prompt): "You are the X of Y / Objective:
  // … / Constraint: … / Authority ★ · Influence ★★★ … / Information
  // boundary: … / You mainly react to moves from: … / Speak and act only…".
  // Parse it into fields so the modal renders it as readable cards, with the
  // trailing meta-instructions (roleplay + language directives) dropped.
  function parseRolePersona(text) {
    const t = String(text || '');
    if (!/You are the .+ of/.test(t) || !/Objective:/.test(t)) return null;
    const grab = (re) => { const m = t.match(re); return m ? m[1].trim() : ''; };
    const out = {
      objective: grab(/Objective:\s*([^\n]+)/),
      constraint: grab(/Constraint:\s*([^\n]+)/),
      starsLine: grab(/(Authority\s*★[^\n]*)/),
      boundary: grab(/Information boundary:\s*([^\n]+)/),
      reacts: grab(/You mainly react to moves from:\s*([^\n]+)/),
    };
    return (out.objective || out.boundary) ? out : null;
  }
  // Oasis-generated personas in world runs may carry a prepended
  // "[SOCIAL ROLE] You belong to … Always write in ENGLISH." bounding line —
  // an instruction to the simulation LLM, not biography. Strip it for display.
  function stripRoleMeta(text) {
    let t = String(text || '');
    if (t.startsWith('[SOCIAL ROLE]')) {
      const cut = t.indexOf('Always write in ENGLISH.');
      if (cut >= 0) {
        const rest = t.slice(cut + 'Always write in ENGLISH.'.length).trim();
        if (rest) t = rest;
      }
    }
    return t;
  }

  function agentModalHtml(a) {
    const facColor = agentColor(a);
    const live = liveOn();
    const record = a.recordProfile;
    // World-derived agents (type institution/group/public) carry a REAL
    // age/country but their gender ('other') and mbti ('ISTJ') are backend
    // defaults required by the OASIS engine — not data. Show the real
    // fields, blank the defaults. Oasis-persona agents keep all four.
    const worldDerived = ['institution', 'group', 'public'].includes(String(a.type || '').toLowerCase());
    const g = String(a.gender || '').toLowerCase();
    const genderLabel = (g === 'm' || g === 'male') ? 'Male'
      : (g === 'f' || g === 'female') ? 'Female'
        : g === 'other' ? 'Other' : '—';
    // Only render cells that carry REAL data — a world-derived agent shows
    // Age + Country and simply omits Gender/MBTI (never generated for them)
    // instead of a grid full of dashes.
    const grid = (record?.fields ?? [
      ['Age', a.age ? `${a.age}` : ''],
      ['Gender', (live && worldDerived) ? '' : (genderLabel === '—' ? '' : genderLabel)],
      ['Country / Region', a.country || ''],
      ['MBTI', (live && worldDerived) ? '' : (a.mbti || '')],
    ]).filter(([, v]) => v != null && v !== '');
    // Focus topics: real interested_topics when we have them. Live runs
    // never fall back to the demo chips (they're Fed-scenario filler).
    const topics = (a.topics && a.topics.length) ? a.topics.slice(0, 8) : (live ? [] : agentFocus(a));
    const topicsHtml = topics.length ? `
      <div class="${NS}-pm-sec-t">Focus topics</div>
      <div class="${NS}-pm-tags">${topics.map((t) => `<span class="${NS}-pm-tag">${_esc(t)}</span>`).join('')}</div>` : '';
    // Persona detail: the REAL persona once profiles are merged. Two real
    // shapes exist: world-derived agents carry the ROLE-BOUNDING prompt
    // (Objective / Constraint / stars / information boundary) — parsed into
    // readable cards with the meta-instructions dropped; oasis-generated
    // agents carry a biography — shown as text (any [SOCIAL ROLE] prefix
    // stripped). Live runs never show the four demo-template cards
    // (Fed-scenario filler posing as this agent's biography); while the
    // profile fetch is in flight a quiet loading note upgrades in place.
    let detailHtml;
    const rp = a.persona ? parseRolePersona(a.persona) : null;
    if (record) {
      detailHtml = record.quote || record.detail ? `
        <div class="${NS}-pm-sec-t">${_esc(record.detailTitle)}</div>
        ${record.quote ? `<div class="${NS}-pm-persona">${_esc(record.quote)}</div>` : ''}
        ${record.detail ? `<p class="${NS}-pm-role">${_esc(record.detail).replaceAll('\n', '<br>')}</p>` : ''}` : '';
    } else if (rp) {
      const cards = [
        rp.objective && { t: 'Objective', d: 'What this role pursues on this topic', body: rp.objective },
        rp.constraint && { t: 'Constraint', d: 'What limits its actions', body: rp.constraint },
        rp.boundary && { t: 'Information boundary', d: 'What it can actually know', body: rp.boundary },
        rp.reacts && { t: 'Reacts to', d: 'Upstream forces it responds to', body: rp.reacts },
      ].filter(Boolean).map((c) => `
        <div class="${NS}-pm-dcard">
          <div class="${NS}-pm-dcard-t">${_esc(c.t)}</div>
          <div class="${NS}-pm-dcard-d">${_esc(c.d)}</div>
          <div class="${NS}-pm-dcard-b">${_esc(c.body)}</div>
        </div>`).join('');
      detailHtml = `
        <div class="${NS}-pm-sec-t">Persona detail</div>
        <div class="${NS}-pm-dcards">${cards}</div>`;
    } else if (a.persona) {
      detailHtml = `
        <div class="${NS}-pm-sec-t">Persona detail</div>
        <div class="${NS}-pm-persona">${_esc(stripRoleMeta(a.persona))}</div>`;
    } else if (live) {
      detailHtml = `
        <div class="${NS}-pm-sec-t">Persona detail</div>
        <div class="${NS}-pm-persona ${NS}-pm-persona--loading">Loading the full persona…</div>`;
    } else {
      const cards = agentDetailCards(a).map((c) => `
        <div class="${NS}-pm-dcard">
          <div class="${NS}-pm-dcard-t">${_esc(c.t)}</div>
          <div class="${NS}-pm-dcard-d">${_esc(c.d)}</div>
          <div class="${NS}-pm-dcard-b">${_esc(c.body)}</div>
        </div>`).join('');
      detailHtml = `
        <div class="${NS}-pm-sec-t">Persona detail</div>
        <div class="${NS}-pm-dcards">${cards}</div>`;
    }
    // Authority / Influence / Knowledge meters sit high up (right under the
    // identity header) — they read as a quick at-a-glance profile.
    const metricsHtml = rp ? personaMetricsHtml(rp.starsLine) : '';
    return `
      <button type="button" class="${NS}-pm-close" aria-label="Close">✕</button>
      <div class="${NS}-pm-scroll">
      <div class="${NS}-pm-hd">
        <span class="${NS}-pm-av" style="--c:${facColor}"><img src="${AVATAR_URL(a.name)}" alt=""></span>
        <div class="${NS}-pm-hd-main">
          <div class="${NS}-pm-name">${_esc(a.name)}${a.is_core ? `<span class="${NS}-pm-core">core</span>` : ''}</div>
          ${a.faction ? `<div class="${NS}-pm-fac">@${_esc(facShort(a.faction))}</div>` : ''}
        </div>
      </div>
      <div class="${NS}-pm-role">${_esc(a.type)}${a.profession ? ` · ${_esc(a.profession)}` : ''}</div>
      ${metricsHtml}
      ${grid.length ? `<div class="${NS}-pm-grid">
        ${grid.map(([k, v]) => `<div class="${NS}-pm-cell"><div class="${NS}-pm-cell-k">${_esc(k)}</div><div class="${NS}-pm-cell-v">${_esc(v)}</div></div>`).join('')}
      </div>` : ''}
      ${a.bio || !record ? `<div class="${NS}-pm-sec-t">${_esc(record?.bioTitle || (record ? 'Profile notes' : 'Bio'))}</div>
      <div class="${NS}-pm-bio">${_esc(a.bio || '—')}</div>` : ''}
      ${topicsHtml}
      ${detailHtml}
      </div>`;
  }
  let pmEl = null;
  let pmReturnFocus = null;   // element to restore focus to when the modal closes
  function openAgentModal(key) {
    const a = populationAgents().find((x) => agentCardKey(x) === key);
    if (!a) return;
    if (!pmEl) {
      pmEl = document.createElement('div');
      pmEl.className = `${NS}-pm-overlay`;
      el.appendChild(pmEl);
      pmEl.addEventListener('click', (e) => { if (e.target === pmEl || e.target.closest(`.${NS}-pm-close`)) closeAgentModal(); });
    }
    // Remember what to return focus to, then move focus into the dialog so a
    // keyboard/screen-reader user lands inside it (aria-modal was declared but
    // focus never entered — Tab used to walk the page behind the modal).
    pmReturnFocus = document.activeElement;
    pmEl.dataset.agent = key;
    pmEl.innerHTML = `<div class="${NS}-pm" role="dialog" aria-modal="true" tabindex="-1">${agentModalHtml(a)}</div>`;
    pmEl.classList.add('is-open');
    try { pmEl.querySelector(`.${NS}-pm`).focus(); } catch (_) { /* noop */ }
    // Real persona not merged yet → fetch and upgrade this modal in place
    // (only if it's still open on the same agent when the data lands).
    if (liveOn() && !a.recordProfile && !a.persona && !_realProfilesLoaded) {
      ensureRealProfiles().then((ok) => {
        if (!ok || !pmEl || !pmEl.classList.contains('is-open') || pmEl.dataset.agent !== key) return;
        const fresh = populationAgents().find((x) => agentCardKey(x) === key);
        if (fresh) pmEl.innerHTML = `<div class="${NS}-pm" role="dialog" aria-modal="true" tabindex="-1">${agentModalHtml(fresh)}</div>`;
      });
    }
  }
  function closeAgentModal() {
    if (!pmEl) return;
    pmEl.classList.remove('is-open');
    // Return focus to the card that opened the modal (a11y).
    if (pmReturnFocus && typeof pmReturnFocus.focus === 'function') {
      try { pmReturnFocus.focus(); } catch (_) { /* noop */ }
    }
    pmReturnFocus = null;
  }

  // Card 1 — Populate the World: a generation progress bar ramps toward the
  // target agent count while a representative sample of persona profiles streams
  // in below. Full roster + group filter live on the Population tab ("See all").
  function proc2Html() {
    const agents = sampleAgentsNow();
    const shown = agents.slice(0, state.agentCards);
    const done = state.stageIdx >= 3;
    const body = shown.map(agentProfileHtml).join('');
    const total = agentTotalNow();
    const pct = Math.round((state.agentGen / total) * 100);
    // Done → just a number; still ramping → the progress bar. (See-all is in the head.)
    const genBlock = done
      ? `<div class="${NS}-gen-row"><div class="${NS}-gen-done">Agents generated <b>${total}</b></div></div>`
      : `<div class="${NS}-gen">
           <div class="${NS}-gen-lbl">Generating agents <b class="${NS}-gen-count">${state.agentGen} / ${total}</b></div>
           <div class="${NS}-gen-bar"><span style="width:${pct}%"></span></div>
         </div>`;
    // A footer link once populated, so it's clear the 6 cards are a sample.
    const more = done
      ? `<button type="button" class="${NS}-viewall" data-goto="population">View all ${total} agents →</button>`
      : '';
    return `
      <div class="${NS}-proc ${done ? `${NS}-proc--done` : ''}">
        <div class="${NS}-proc-head"><i>${done ? '✓' : '◷'}</i><span>${stepLabel('populate')}</span>
          <button type="button" class="${NS}-seeall" data-goto="population">See all →</button></div>
        ${genBlock}
        <div class="${NS}-agents">${body}</div>
        ${more}
      </div>`;
  }

  // Per-round discussion script: each round a core agent initiates a topic and
  // a few dozen agents pile in. Built from the sample personas + a rotating set
  // of finance topics (in the SIM's own style) so every round reads distinctly.
  // Unified topic dataset for both Step 4's stream and the Discussion tab.
  // Each entry is one thrown topic: initiator post → replies → a summary.
  // A round can carry MORE THAN ONE topic (e.g. round 3 below).
  function simTopics() {
    const pool = SIM.step3_populate_the_world.sample_agents;
    const byName = {}; pool.forEach((a) => { byName[a.name] = a; });
    const A = (n) => byName[n] || { name: n, faction: '', is_core: false, type: '' };
    const rp = (by, txt) => ({ agent: A(by), content: txt });
    return [
      { round: 1, agent: A('Jerome-style Chair'), topic: '50bp 降息落地;后续路径取决于就业与通胀数据', replies: [rp('GIC Asia Macro Desk', '利差窗口打开,逐步增配 ASEAN 股票与本币债'), rp('Arjun Mehta', '若区域央行跟随降息,把印尼盾多头减半')], summary: '维持数据依赖,不预设后续节奏;市场已按渐进宽松定价。', replyCount: 14 },
      { round: 2, agent: A('Siti Rahmawati'), topic: '考虑同步降息 25bp 以稳增长——会收窄对美利差', replies: [rp('Arjun Mehta', '若 BI 跟随降息,我把印尼盾多头减半'), rp('GIC Asia Macro Desk', '短期波动,但估值修复方向不变')], summary: '倾向小幅跟随以保增长,并备好干预平抑印尼盾波动。', replyCount: 23 },
      { round: 3, agent: A('Lim Wei Sheng'), topic: '维持 SGD NEER 区间,容忍温和升值,加强热钱监测', replies: [rp('Retail_Swiftie_Trader', '新元走强,散户跟风买银行股'), rp('GIC Asia Macro Desk', '增配新元资产对冲美元走弱')], summary: '区间不变,以升值吸收部分外部宽松,警惕热钱。', replyCount: 32 },
      { round: 3, agent: A('GIC Asia Macro Desk'), topic: '利差窗口打开,逐步增配 ASEAN 股票与本币债', replies: [rp('Arjun Mehta', '认同,但对印尼盾敞口保持灵活'), rp('Retail_Swiftie_Trader', '跟着机构加仓银行与地产')], summary: '趁利差收敛前分批建仓,控制单一市场敞口。', replyCount: 20 },
      { round: 4, agent: A('Arjun Mehta'), topic: '做多 IDR / 做多雅加达指数,若区域央行跟随降息则减仓', replies: [rp('Siti Rahmawati', '若同步降息,利差收窄需注意'), rp('GIC Asia Macro Desk', '阶段性获利了结,保留核心仓位')], summary: '保持多头但设好触发条件,央行跟随即减半。', replyCount: 41 },
      { round: 5, agent: A('Jerome-style Chair'), topic: '重申数据依赖,不预设后续降息节奏', replies: [rp('GIC Asia Macro Desk', '市场已定价渐进宽松'), rp('Arjun Mehta', '波动率下降,利于套利交易')], summary: '沟通一致性优先,避免市场过度定价宽松。', replyCount: 19 },
      { round: 6, agent: A('Siti Rahmawati'), topic: '印尼盾波动加大,评估临时干预窗口', replies: [rp('Arjun Mehta', '干预抬高做空成本,我减仓'), rp('Retail_Swiftie_Trader', '散户情绪偏谨慎')], summary: '备好干预工具,以稳预期为主、不逆势。', replyCount: 26 },
      { round: 7, agent: A('GIC Asia Macro Desk'), topic: '雅加达指数估值修复兑现,部分获利了结', replies: [rp('Arjun Mehta', '同步减仓,等回调再进'), rp('Retail_Swiftie_Trader', '跟风止盈')], summary: '兑现部分收益,保留结构性多头。', replyCount: 22 },
      { round: 8, agent: A('Lim Wei Sheng'), topic: '热钱流入超预期,微调区间斜率', replies: [rp('GIC Asia Macro Desk', '新元温和升值可持续'), rp('Retail_Swiftie_Trader', '买新元资产')], summary: '以斜率微调吸收流入,避免一次性升值冲击。', replyCount: 30 },
      { round: 9, agent: A('Retail_Swiftie_Trader'), topic: '跟风买入银行股,关注马币升值', replies: [rp('GIC Asia Macro Desk', '散户情绪是顺周期信号'), rp('Arjun Mehta', '注意追高风险')], summary: '散户情绪升温,提示后段波动加大。', replyCount: 35 },
      { round: 10, agent: A('Jerome-style Chair'), topic: '收尾:渐进宽松下,资金温和回流 ASEAN', replies: [rp('GIC Asia Macro Desk', '净流入约 +$18.5B'), rp('Siti Rahmawati', '本币温和升值 2–3%')], summary: '基准情形:6 个月净流入 +$18.5B,本币升值 2–3%。', replyCount: 40 },
    ];
  }
  // Group topics by round (a round may hold multiple topics).
  function roundGroups() {
    const map = {};
    simTopics().forEach((t) => { (map[t.round] = map[t.round] || []).push(t); });
    return Object.keys(map).map(Number).sort((a, b) => a - b).map((r) => ({ round: r, topics: map[r] }));
  }
  const _faces = SIM.step3_populate_the_world.sample_agents.map((a) => a.name);

  // One round's block: each thrown topic = the initiator's post + a stacked
  // row of participant avatars + a reply count. Conclusion is hidden here.
  function roundBlockHtml(g, clickable, displayNo) {
    // Chat-card previews cap the topics per round — a restored Round 0 can
    // carry 80 seed topics and the full list belongs on the Discussion tab.
    // Clickable blocks (the Discussion tab's own round list) stay complete.
    const TOPIC_PREVIEW_CAP = 3;
    const shown = clickable ? g.topics : g.topics.slice(0, TOPIC_PREVIEW_CAP);
    const hiddenCount = g.topics.length - shown.length;
    const items = shown.map((t) => {
      const faces = ((t.faces && t.faces.length) ? t.faces : _faces).slice(0, 6).map((nm) => `<span class="${NS}-rb-face"><img src="${AVATAR_URL(nm)}" alt="" loading="lazy"></span>`).join('');
      const extra = Math.max(0, t.replyCount - 6);
      return `
        <div class="${NS}-rb-item">
          <div class="${NS}-rb-post">
            <span class="${NS}-rb-av" style="--c:${agentColor(t.agent)}"><img src="${AVATAR_URL(t.agent.name)}" alt="" loading="lazy"></span>
            <div class="${NS}-rb-main">
              <div class="${NS}-rb-name"><b>${_esc(t.agent.name)}</b> <span>${_esc(facShort(t.agent.faction))}</span> <em>posted a topic</em>${tsHtml(t.ts)}</div>
              <div class="${NS}-rb-topic">${_esc(t.topic)}</div>
            </div>
          </div>
          <div class="${NS}-rb-join">
            <div class="${NS}-rb-faces">${faces}${extra ? `<span class="${NS}-rb-more">+${extra}</span>` : ''}</div>
            ${t.stats ? twBarHtml(t, (t.replies || []).length, true) : `<span class="${NS}-rb-cnt">${t.replyCount} replies</span>`}
          </div>
        </div>`;
    }).join('');
    const totalReplies = g.topics.reduce((s, t) => s + t.replyCount, 0);
    const moreLine = hiddenCount > 0
      ? `<div class="${NS}-rb-morelist">+${hiddenCount} more topic${hiddenCount > 1 ? 's' : ''} in this round — read them in the Discussion tab</div>`
      : '';
    // Per-round activity digest — engagement that HAPPENED this round (its
    // targets may be earlier rounds' topics). Keeps engagement-only rounds
    // visible instead of vanishing from the timeline.
    const act = g.activity || [];
    const digest = actDigest(act);
    const actLine = digest
      ? `<div class="${NS}-rb-act">${g.topics.length ? 'Also this round: ' : ''}${digest}${g.topics.length ? '' : ' — on earlier rounds’ topics'}</div>`
      : (!g.topics.length ? `<div class="${NS}-rb-quiet">No recorded activity this round.</div>` : '');
    const rn = displayNo || g.round;
    const hd = g.topics.length
      ? `Round ${rn}${g.topics.length > 1 ? ` · ${g.topics.length} topics` : ''}`
      : `Round ${rn}${act.length ? ' · activity' : ''}`;
    const openLabel = totalReplies || act.length
      ? `${totalReplies || act.length} interaction${(totalReplies || act.length) === 1 ? '' : 's'} · open chat →`
      : '';
    return `
      <div class="${NS}-rb ${clickable ? `${NS}-rb--link` : ''}" ${clickable ? `data-round="${g.round}" role="button" tabindex="0"` : ''}>
        <div class="${NS}-rb-hd">${hd}${clickable && openLabel ? `<span class="${NS}-rb-open">${openLabel}</span>` : ''}</div>
        ${items}
        ${moreLine}
        ${actLine}
      </div>`;
  }
  // "2 comments · 5 likes · 1 repost" from an activity list.
  // Classify a raw OASIS action_type (LIKE_POST, CREATE_COMMENT, …) into the
  // engagement bucket used by digests, verbs and per-topic stat counters.
  function actKind(k) {
    return /COMMENT/.test(k) && !/LIKE|DISLIKE/.test(k) ? 'comment'
      : /DISLIKE/.test(k) ? 'dislike'
        : /LIKE/.test(k) ? 'like'
          : /REPOST/.test(k) ? 'repost'
            : /QUOTE/.test(k) ? 'quote'
              : /FOLLOW/.test(k) ? 'follow' : 'action';
  }
  function actDigest(act) {
    if (!act || !act.length) return '';
    const tally = {};
    act.forEach((a) => { const k = actKind(a.kind); tally[k] = (tally[k] || 0) + 1; });
    return Object.entries(tally).map(([k, n]) => `${n} ${k}${n > 1 ? 's' : ''}`).join(' · ');
  }

  // Card 2 — Run the Simulation: round progress + a preview of the first few
  // rounds, then a "see all" footer (mirrors Step 3). Full history lives on the
  // Discussion tab.
  const ROUND_CAP = 3;
  // Card 2 — a CONCISE run summary, not a re-run of the Discussion tab: progress
  // + a one-line stat + a few headline topics (most-replied first). The full
  // round-by-round threads live on the Discussion tab (linked below).
  function proc3Html() {
    const total = totalRoundsNow();
    const pct = Math.min(100, Math.round((state.simRound / (total || 1)) * 100));
    const done = state.stageIdx >= 4;
    // Waiting for a machine simulation slot (SIM_MAX_CONCURRENT full): show a
    // distinct queued state rather than a 0% round bar (which reads as a stall).
    // The run starts automatically the moment a slot frees. Gated on a LIVE,
    // non-stopped run so it NEVER shows on a cancelled/completed/restored view
    // (which set LIVE.stopped) even if a stale flag lingers.
    if (!done && LIVE.simQueued && LIVE.active && !LIVE.stopped) {
      const pos = LIVE.simQueuedPos > 0 ? ` · #${LIVE.simQueuedPos} in line` : '';
      const waited = LIVE.simQueuedMin > 0 ? ` · waited ${LIVE.simQueuedMin} min` : '';
      return `
      <div class="${NS}-proc">
        <div class="${NS}-proc-head"><i>◷</i><span>${stepLabel('simulate')}</span></div>
        <div class="${NS}-queued">
          <span class="${NS}-queued-dot" aria-hidden="true"></span>
          <div class="${NS}-queued-main">
            <b>Queued — waiting for a simulation slot${pos}${waited}</b>
            <span>All simulation slots are busy right now. Runs start in the order they arrive — yours begins automatically when it reaches the front.</span>
          </div>
        </div>
      </div>`;
    }
    const groups = roundGroupsNow();
    const allTopics = groups.flatMap((g) => g.topics || []);
    const topicCount = allTopics.length;
    const replyTotal = allTopics.reduce((s, t) => s + (t.replyCount || 0), 0);
    const activeRounds = groups.filter((g) => (g.topics && g.topics.length) || (g.activity && g.activity.length)).length;
    const highlights = allTopics.slice().sort((a, b) => (b.replyCount || 0) - (a.replyCount || 0)).slice(0, 4);
    const lines = highlights.map((t) => `
        <div class="${NS}-tl">
          <span class="${NS}-tl-av" style="--c:${agentColor(t.agent)}"><img src="${AVATAR_URL(t.agent.name)}" alt="" loading="lazy"></span>
          <div class="${NS}-tl-main">
            <div class="${NS}-tl-topic">${_esc(t.topic)}</div>
            <div class="${NS}-tl-by">${_esc(facShort(t.agent.faction))}${t.replyCount ? ` · ${t.replyCount} replies` : ''}</div>
          </div>
        </div>`).join('');
    const statLine = (done || topicCount)
      ? `<div class="${NS}-proc-stat">${agentTotalNow()} agents · ${activeRounds || state.simRound} rounds · ${topicCount} topics${replyTotal ? ` · ${replyTotal} replies` : ''}</div>`
      : '';
    const more = (topicCount || done)
      ? `<button type="button" class="${NS}-viewall" data-goto="record">Read the full debate in Discussion →</button>`
      : '';
    return `
      <div class="${NS}-proc ${done ? `${NS}-proc--done` : ''}">
        <div class="${NS}-proc-head"><i>${done ? '✓' : '◷'}</i><span>${stepLabel('simulate')}</span>
          <button type="button" class="${NS}-seeall" data-goto="record">See all →</button></div>
        <div class="${NS}-round">
          <div class="${NS}-round-lbl">Round <b>${state.simRound}</b> / ${total} · ${pct}%</div>
          <div class="${NS}-round-bar"><span style="width:${pct}%"></span></div>
        </div>
        ${statLine}
        ${lines ? `<div class="${NS}-tls">${lines}</div>` : ''}
        ${more}
      </div>`;
  }

  function refreshProc2() { if (procCard2El) { procCard2El.innerHTML = proc2Html(); toBottom(); } }
  function refreshProc3() { if (procCard3El) { procCard3El.innerHTML = proc3Html(); toBottom(); } }

  // Update just the generation progress bar + count in place, so the ramp
  // doesn't force a full card re-render (which would reload avatar images).
  function updateGenBar() {
    if (!procCard2El) return;
    const bar = procCard2El.querySelector(`.${NS}-gen-bar span`);
    const cnt = procCard2El.querySelector(`.${NS}-gen-count`);
    if (bar) bar.style.width = `${Math.round((state.agentGen / agentTotalNow()) * 100)}%`;
    if (cnt) cnt.textContent = `${state.agentGen} / ${agentTotalNow()}`;
  }

  // Beat 1 — Populate the World: the knowledge graph forms in the right panel
  // while the generation counter ramps to the target and representative persona
  // profiles stream in; once populated, freeze the graph and run.
  function startPopulate() {
    state.agentCards = 0; state.agentGen = 0;
    procCard2El = newProcCard(3);
    refreshProc2();
    // Real run: agent_spawned / node_completed events drive the ramp and the
    // handoff to the next beat — no mock timer.
    if (liveOn()) return;
    const agents = sampleAgentsNow();
    // Time-based ramp (not tick-count): each tick reads elapsed wall-clock, so
    // even if the graph starves the interval, generation still finishes on time.
    const startMs = performance.now();
    const durationMs = 4000;
    let lastCards = 0;
    clearInterval(popTimer);
    popTimer = setInterval(() => {
      const p = Math.min(1, (performance.now() - startMs) / durationMs);
      state.agentGen = Math.round(p * SIM_AGENT_TOTAL);
      const cards = Math.min(agents.length, Math.round(p * agents.length));
      if (cards !== lastCards) { lastCards = cards; state.agentCards = cards; refreshProc2(); }
      else updateGenBar();
      if (p >= 1) {
        clearInterval(popTimer);
        state.agentGen = SIM_AGENT_TOTAL; state.agentCards = agents.length;
        state.stageIdx = 3;           // Step 3 (Populate the World) complete
        updateProgressHeader();
        refreshProc2();
        refreshKgOverlay();           // graph tab flips from "forming" to settled
        if (kgHandle) kgHandle.pause(); // freeze the built graph so it stops starving the run loop
        startRunSim();
      }
    }, 120);
    kgTimers.push(popTimer);
  }

  // Update the round progress bar/label in place (no full re-render, so the
  // appended discussion blocks don't all re-animate each tick).
  function updateRoundBar() {
    if (!procCard3El) return;
    const total = totalRoundsNow();
    const pct = Math.round((state.simRound / total) * 100);
    const bar = procCard3El.querySelector(`.${NS}-round-bar span`);
    const lbl = procCard3El.querySelector(`.${NS}-round-lbl`);
    if (bar) bar.style.width = `${pct}%`;
    if (lbl) lbl.innerHTML = `Round <b>${state.simRound}</b> / ${total} · ${pct}%`;
  }
  // The Step-4 card is now a concise summary (stat + headline topics), so a new
  // round just re-renders it rather than appending a full thread block.
  function appendRoundBlock() { refreshProc3(); }

  // Beat 2 — Run the Simulation: stream one discussion block per round (a core
  // agent initiates a topic, dozens pile in), then hand off to the report.
  function startRunSim() {
    state.simRound = 0; state.simProgress = 0;
    ensureRunSimCard();
    refreshProc3();
    // Real run: round_progress / round_action events append the blocks and
    // node_completed(simulation) closes the beat — no mock timer.
    if (liveOn()) return;
    const script = roundGroups();
    const total = script.length;
    const startMs = performance.now();
    const durationMs = 5600;      // ~0.55s per round; time-based so it never stalls
    let lastRound = 0;
    clearInterval(simTimer);
    simTimer = setInterval(() => {
      const p = Math.min(1, (performance.now() - startMs) / durationMs);
      const r = Math.min(total, Math.max(1, Math.round(p * total)));
      state.simProgress = p;
      while (lastRound < r) { lastRound += 1; state.simRound = lastRound; appendRoundBlock(script[lastRound - 1]); }
      updateRoundBar();
      if (p >= 1) {
        clearInterval(simTimer);
        state.simRound = total; state.stageIdx = 4;   // Step 4 (Run the Simulation) complete
        updateProgressHeader();
        // Mark the card done in place: header clock → green check.
        const card = procCard3El.querySelector(`.${NS}-proc`);
        if (card) card.classList.add(`${NS}-proc--done`);
        const icon = procCard3El.querySelector(`.${NS}-proc-head i`);
        if (icon) icon.textContent = '✓';
        startRunSimDone();
      }
    }, 130);
    kgTimers.push(simTimer);
  }

  // Snapshot the inputs this analysis is built from, so a later Config edit
  // can tell a NEW analysis (scenario / role / focus changed → full rebuild)
  // from a config UPDATE (agents / rounds / confidence / mode / models →
  // same analysis, light re-sim).
  function snapshotRun() {
    state.lastRun = {
      scenario: state.scenario,
      role: state.role,
      analysisFocus: state.analysisFocus.slice(),
      config: JSON.parse(JSON.stringify(state.config)),
    };
  }
  function configChangeKind() {
    const lr = state.lastRun;
    if (!lr) return 'new';
    const focusSame = lr.analysisFocus.length === state.analysisFocus.length
      && lr.analysisFocus.every((f) => state.analysisFocus.includes(f));
    const structural = lr.scenario !== state.scenario || lr.role !== state.role || !focusSame;
    return structural ? 'new' : 'update';
  }

  function runSimulation() {
    if (isPersonal()) { runPersonalSimulation(); return; }
    clearKGTimers();
    resetLive();
    // Record whether the user already has a confirmed stakeholder-group preview
    // (state.axes populated from intake / applyAnalysis) BEFORE the live stream
    // starts. If so, axis_expanded events must not clobber it — only refresh
    // counts. If not (shouldn't happen for a fresh run, but for safety), the
    // handler will sync state.axes from the full LIVE.axes as events arrive.
    LIVE.axesUserSeeded = state.axes.some((a) => (a.short || '').trim());
    LIVE.pending = true;          // freeze the mock beats — real events take over
    askSlot.innerHTML = '';       // clear the review form above the composer
    el.classList.add(`${NS}-running`); // hide the composer while the run streams
    snapshotRun();                // this analysis is now built from the current config
    // Mock runs lock Steps 1–2 on Run (the intake IS those steps). A REAL
    // run's first backend node re-runs stakeholder expansion for 1–2 min,
    // so live sessions start with Stage 2 ACTIVE (its card updates from
    // axis_expanded events) and advance via node_completed.
    state.stageIdx = liveOn() ? 1 : 2;
    state.simStarted = true;
    _liveRunOwned = true;   // this instance now owns a live run → resume it on re-entry
    state.simProgress = 0;
    state.agentCards = 0; state.agentGen = 0; state.agentFilter = 'all'; state.feedStep = 0; state.simRound = 0;
    procCard2El = null; procCard3El = null; procCard4El = null;
    // The Observatory, not the graph. A run that has just started has no graph
    // yet — world_built lands several nodes in — whereas the Observatory has
    // something true to show from its first event, and it is the screen that
    // answers "what is it doing right now".
    state.tab = 'observatory';
    state.phase = 'simulating';
    // Intake is done — on mobile, drop the conversation sheet so the live
    // workbench (graph forming, progress) is what the user sees. No-op on
    // desktop (the chat is a permanent column there).
    closeChatSheet();
    renderWork();
    updateProgressHeader();
    // Live runs: re-render the Step-2 record card now that the run started —
    // its status footer (◷ recruiting stakeholders / building the world…)
    // narrates the 1-3 min wait before the populate card appears. The run
    // also lands in the nav rail immediately (ChatGPT-style), pulsing until
    // completion swaps it for the real project row.
    if (liveOn()) {
      refreshDimsStatus();
      try { if (groupsCardEl) recordGroupsCard(); } catch (_) { /* cosmetic */ }
      upsertLiveRecent();
      toBottom();
    }
    // Beat 1 → 2 chain (each hands off on completion); beat 2 finishes here.
    // Live runs defer the populate card to the profile node's node_started
    // event (see consumeRunEvent) — mock runs start the beat immediately.
    if (!liveOn()) startPopulate();
    // Fire the real backend run: plan → run → poll timeline+status. The
    // KG-forming beat above doubles as the planning wait; on failure this
    // unwinds back to the review form with a chat explanation.
    startRealRun();
  }
  // Personal mode run: same plan → run → poll → report chain as the economic
  // run (startRealRun / watchLiveStatus), minus the agent/round choreography.
  // The right panel is the "Run" tab: one card per step, filled by events.
  function runPersonalSimulation() {
    clearKGTimers();
    resetLive();
    LIVE.pending = true;
    askSlot.innerHTML = '';
    el.classList.add(`${NS}-running`);
    const payload = personalPayload(state.personal);
    state.personalLastRun = {
      scenario: state.scenario,
      card: JSON.parse(JSON.stringify(normalizeCard(state.personal || payload))),
    };
    LIVE.personal = { card: payload, agents: {} };
    state.stageIdx = 1;            // the person is confirmed — world comes next
    state.simStarted = true;
    _liveRunOwned = true;
    state.simProgress = 0;
    state.tab = 'run';
    state.phase = 'simulating';
    closeChatSheet();
    renderWork();
    updateProgressHeader();
    upsertLiveRecent();
    toBottom();
    startRealRun();
  }
  function bumpPersonal(i) {
    if (state.phase === 'report') return;
    state.stageIdx = Math.max(state.stageIdx, i);
    updateProgressHeader();
    if (state.simStarted && (state.tab === 'run' || state.tab === 'population' || state.tab === 'record')) renderWork();
  }
  function renderPersonalRunWork() {
    teardownKG();
    work.innerHTML = workHeaderHtml()
      + personalRunHtml(LIVE.personal || {}, state.stageIdx, state.phase, NS, _esc);
    wireProgress();
    wireTabs();
  }
  function renderPersonalConfigWork() {
    teardownKG();
    if (!state.personal) {
      const seed = LIVE.personal?.card || emptyPersonal(state.scenario);
      state.personal = normalizeCard(JSON.parse(JSON.stringify(seed)));
    }
    work.innerHTML = workHeaderHtml() + `
      <div class="${NS}-config-pane">
        ${personalCardHtml(state.personal, NS, _esc, {
          mode: 'config',
          scenario: state.scenario,
          canRestore: Boolean(state.personalLastRun),
        })}
      </div>`;
    wireProgress();
    wireTabs();
    wirePersonalCard(work, renderPersonalConfigWork, { isConfigTab: true });
  }

  // Run finalizer — flips the session into its completed state. A PLAIN
  // function shared by every path (wizard Run, fresh relaunch, mock demo
  // AND mid-run reattach). It used to be a late-bound closure assigned only
  // inside runSimulation, so reattached sessions — which never call
  // runSimulation — completed against the no-op default and froze at 99%.
  function startRunSimDone() {
    if (state.phase === 'report') return;   // idempotent (completion + watchdog)
    state.stageIdx = STAGES.length; // Step 5 (Distill) complete → report ready
    state.phase = 'report';
    state.reportOpened = true;   // Report tab appears with the finished run
    // Land on the REPORT. It is the deliverable — the thing the whole run was
    // for — and landing next to it instead meant every finished run needed one
    // more click before it showed its answer.
    state.tab = 'report';
    el.classList.remove(`${NS}-running`); // run done → restore the composer
    renderWork();
    if (isPersonal()) return finishPersonalConversation();
    bubble('sys', `Ran <strong>${agentTotalNow()} agents</strong> across ${totalRoundsNow()} rounds. The report is open on the right — their debates are in the <strong>Discussion</strong> tab.`);
    recordReport();             // drop the report card into the conversation, right after the summary
  }

  // ── Fresh run from the Config tab ───────────────────────────────────────
  // Clean-slate relaunch that KEEPS the edited configuration: the chat is
  // rebuilt as record bubbles (scenario + intake answers, like a restored
  // session) and the run starts immediately — no re-doing the intake Q&A.
  function startFreshRun() {
    // Scenario changed since the last run → the existing topic analysis
    // (decision core / axes) belongs to the OLD topic. Drop it so the run's
    // first node re-classifies; keeping it would build the wrong world.
    const scenarioChanged = !state.lastRun || state.lastRun.scenario !== state.scenario;
    if (scenarioChanged) {
      state._analysis = null;
      state._analysisSettled = true;
      state._analysisPromise = null;
      state._structEdited = false;
      // The confirmed structure belongs to the OLD topic — clear it; the new
      // run's topic_classified / axis_expanded events rebuild the cards with
      // the re-classified structure.
      state.decisionCore = [];
      state.axes = [];
    }
    thread.innerHTML = '';
    askSlot.innerHTML = '';
    _chatHistory = [];
    groupsCardEl = null; dimsCardEl = null;
    state.reports = []; state.activeReport = null; state.reportOpened = false;
    // Drop a stale ?project=<old> from the URL: a mid-run refresh must
    // reattach to the NEW run, not restore the old report. Completion
    // stamps the new project id back on.
    try { history.replaceState(history.state, '', '#studio'); } catch (_) { /* sandboxed iframe */ }
    if (state.scenario) bubble('user', _esc(state.scenario));
    if (state.role) bubble('user', state.role === 'organization' ? 'An organization' : 'An individual');
    if (state.analysisFocus.length) bubble('user', _esc(state.analysisFocus.map((f) => FOCUS_LABELS[f] || f).join(', ')));
    // Recreate the setup record cards — the Stage-2 status footer (◷
    // recruiting stakeholders / building the world…) lives on the Step-2
    // card, and without it the chat sat EMPTY until the populate card
    // appeared minutes later. Live events refresh both with the new run's
    // real structure (brief "none set" shells when the topic changed).
    recordGroupsCard();
    recordDimsCard();
    bubble('user', 'Run simulation');
    runSimulation();
  }

  // Cancel a run and BLOCK until it actually leaves the 'running' state. The
  // backend frees the one-run-per-account slot only once the row goes
  // terminal, and cancel is cooperative (checked at node boundaries), so this
  // can lag an in-flight LLM call by up to ~60s. Resolves once terminal;
  // throws on a hard cancel error or if it never lands terminal within
  // `timeoutMs`. "Already terminal" cancel errors count as success. Shared by
  // the pre-run stop-or-wait gate and the mid-run "Run new analysis" flow.
  async function cancelRunAndAwaitTerminal(runId, { timeoutMs = 60000 } = {}) {
    try {
      await cancelWorkflowRun(runId);
    } catch (e) {
      // "already terminal" flavours are fine — we just need it stopped.
      if (!/terminal|already|completed|cancelled/i.test(String(e && e.message))) throw e;
    }
    const { authFetchJson } = await import('../lib/api.js');
    const t0 = Date.now();
    for (;;) {
      let s = null;
      try {
        const res = await authFetchJson(`/api/workflow/run/${encodeURIComponent(runId)}/status`);
        s = res && res.data && res.data.status;
      } catch (_) { /* transient poll error — keep waiting */ }
      if (s === 'cancelled' || s === 'failed' || s === 'completed' || s === 'interrupted') return;
      if (Date.now() - t0 > timeoutMs) throw new Error('cancel timeout');
      await new Promise((r) => { setTimeout(r, 2000); });
    }
  }

  // Mid-run "Run new analysis": confirm → cooperatively cancel the in-flight
  // run → WAIT until it actually lands terminal (cancel is checked at node
  // boundaries; can take a while mid-LLM-call) → clean relaunch. Nothing is
  // touched before the user confirms, and a failed/timed-out cancel leaves
  // the running session fully intact.
  async function confirmCancelAndRerun() {
    const ok = await confirmDialog({
      title: 'Cancel the running simulation?',
      body: 'A simulation is still running. It will be cancelled — it cannot be resumed — and a new run will start with the current configuration.',
      confirmLabel: 'Cancel & start new run',
      danger: true,
    });
    if (!ok) return;
    const overlay = document.createElement('div');
    overlay.className = `${NS}-load-overlay`;
    overlay.innerHTML = LOADER_HTML;
    el.appendChild(overlay);
    try {
      await cancelRunAndAwaitTerminal(LIVE.runId);
      startFreshRun();
    } catch (e) {
      console.warn('[studio] cancel-and-rerun failed:', e);
      bubble('sys', '⚠ Could not cancel the running simulation — it keeps running. Try again in a moment, or cancel it from the Dashboard.');
    } finally {
      overlay.remove();
    }
  }

  // ── Ask the model (report-phase follow-ups) ─────────────────────────────
  // Streams an answer grounded in the finished report via /api/chat/stream —
  // shared mechanism with the #report page's side panel (src/lib/report_chat).
  let _chatHistory = [];
  // ── Ask-the-model persistence ────────────────────────────────────────
  // Each completed Q&A round is saved to the backend (chat_history.json in
  // the project dir) and replayed on session restore — refresh no longer
  // wipes the conversation. Both directions fail soft.
  async function replayChatHistory(pid) {
    // Shared read-only viewers have the chat pane hidden and no auth for the
    // (login-gated) chat endpoint — skip the fetch entirely.
    if (isShareMode()) return;
    try {
      const { authFetchJson } = await import('../lib/api.js');
      const res = await authFetchJson(`/api/project/${encodeURIComponent(pid)}/chat`);
      const msgs = (res && res.data && res.data.messages) || [];
      msgs.forEach((m) => {
        if (!m || !m.content) return;
        if (m.role === 'user') bubble('user', _esc(m.content));
        else bubble('sys', markdownToHtml(m.content));
        _chatHistory.push({ role: m.role === 'user' ? 'user' : 'assistant', content: m.content });
      });
    } catch (e) { console.debug('[studio] chat history replay skipped:', e && e.message); }
  }
  function saveChatRound(question, answer) {
    const pid = studioProjectId();
    if (!pid || !question || !answer) return;
    import('../lib/api.js')
      .then(({ authFetch }) => authFetch(`/api/project/${encodeURIComponent(pid)}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question, answer }),
      }))
      .catch((e) => console.debug('[studio] chat save skipped:', e && e.message));
  }

  async function askModel(text) {
    const row = bubble('sys', '<em>Reading the report…</em>');
    const body = row.querySelector(`.${NS}-txt`);
    input.disabled = true;
    sendBtn.disabled = true;
    try {
      const r = state.realReport;
      const md = (r.sections || [])
        .map((s) => `## ${s.title || ''}\n${String(s.body || '').replace(/<[^>]+>/g, ' ')}`)
        .join('\n\n');
      const payload = buildReportChatPayload({
        history: _chatHistory,
        userText: text,
        reportTitle: r.title || state.scenario || '',
        reportMarkdown: md,
        system:
          'You are Loka, the analyst behind this simulation run. Answer the '
          + "user's questions strictly grounded in the report content provided. "
          + 'Respond in ENGLISH only (the product output language). Be concise and '
          + 'cite specific numbers from the report when relevant. If the report '
          + 'does not cover the asked aspect, say so plainly instead of '
          + 'guessing. If the user asks to CHANGE assumptions, settings, or to '
          + 're-run the simulation, explain that chat cannot modify the '
          + (isPersonal()
            ? 'analysis and tell them to start a New simulation in Personal '
              + 'decision mode and change the numbers on the profile card. '
            : 'analysis and point them to the Config tab\'s "Update & replay" '
              + 'button. ')
          + 'Never echo machine identifiers of the form '
          + 'xxx_<digits>_xxx; refer to stakeholders by their role names.',
      });
      const finalText = await streamReportChat(payload, (acc) => {
        // The model answers in markdown (**bold**, - lists) — render it,
        // don't show raw asterisks. markdownToHtml escapes HTML first.
        body.innerHTML = markdownToHtml(acc);
        toBottom();
      });
      _chatHistory.push({ role: 'assistant', content: finalText || '' });
      if (!finalText) body.innerHTML = '<em>(no answer returned — try rephrasing)</em>';
      else saveChatRound(text, finalText);
    } catch (e) {
      console.warn('[studio] ask-model failed:', e);
      // buildReportChatPayload already pushed the user turn into _chatHistory
      // BEFORE the network call. On failure no assistant turn follows it — roll
      // the orphan user turn back, or the next send would post two consecutive
      // user turns and corrupt the alternating-role conversation the model sees.
      const last = _chatHistory[_chatHistory.length - 1];
      if (last && last.role === 'user' && last.content === text) _chatHistory.pop();
      body.innerHTML = '⚠ Could not reach the model — please try again in a moment.';
    } finally {
      input.disabled = false;
      sendBtn.disabled = false;
      input.focus();
    }
  }

  let _resimTimer = null;
  function resim(reason) {
    // Fake incremental re-simulation: brief "updating" state, then bump the
    // seed so numbers shift, and flag the workbench as updated.
    // Guard against a second resim while one is in flight — the composer isn't
    // disabled here (unlike askModel), so double-Enter used to stack two timers
    // and print two "Done" bubbles. Ignore re-entry until the first settles.
    if (_resimTimer) return;
    const tok = sessionToken;   // pin the session — drop the 1.1s callback if the user leaves
    bubble('sys', `<em>Re-simulating — ${reason}…</em>`);
    const badge = work.querySelector(`.${NS}-updated`);
    if (badge) { badge.classList.add('is-live'); badge.textContent = 'updating…'; }
    _resimTimer = setTimeout(() => {
      _resimTimer = null;
      // Dropped if the user navigated to another session in the 1.1s window —
      // otherwise a stray "Done…" bubble + renderWork lands in the new session.
      if (!sessionAlive(tok)) return;
      const e = activeReportEntry(); if (e) e.seed += 1;
      renderWork();
      const b2 = work.querySelector(`.${NS}-updated`);
      if (b2) { b2.classList.add('is-live'); }
      bubble('sys', 'Done. The workbench reflects the new assumptions — changed figures are highlighted.');
    }, 1100);
  }

  // ── Composer input ────────────────────────────────────────────────────
  async function submitInput() {
    const text = input.value.trim();
    if (!text) return;
    // Gate: chatting / running requires an account. Keep the typed text in the
    // box (don't clear) so after login the user can just hit send again.
    if (!requireLogin()) return;
    // Free text answers whichever ask-card is still open, so it doesn't
    // linger unresolved once the user types past it.
    if (openForm) {
      input.value = ''; input.style.height = 'auto';
      openForm.settle({ label: text, val: text }); openForm = null; return;
    }
    // First free text in the scenario phase goes through intake triage
    // (chat / clarify / ready scenario) — never assume it is a scenario.
    // PROACTIVE gates: this is the entry to the whole run pipeline, so block
    // HERE (before intake fires) — not reactively mid-flight. First invite,
    // then the one-run-per-account concurrency gate (stop-or-wait modal). On
    // cancel of either, keep the typed scenario in the box and do nothing (the
    // old reactive gate let a cancelled run launch anyway). Await before
    // clearing / bubbling.
    if (state.phase === 'scenario' && !state.role && !state.ready && !state.simStarted) {
      if (!await requireInvite()) return;
      if (!await requireNoActiveRun()) return;
      input.value = ''; input.style.height = 'auto';
      bubble('user', _esc(text));
      handleIntakeMessage(text);
      return;
    }
    input.value = '';
    input.style.height = 'auto';
    if (state.phase === 'report') {
      bubble('user', _esc(text));
      // Real report available → real answers: the same Ask-the-model
      // mechanism as the #report page (chat stream grounded in the report
      // text), rendered as a streaming bubble in this thread. The fake
      // re-sim stays demo-only.
      if (LIVE.active && state.realReport) askModel(text);
      else resim('applying your follow-up');
      return;
    }
    if (state.phase === 'scenario' && !state.ready && state.analyzing) {
      // Waiting on the topic analysis — acknowledge instead of swallowing.
      bubble('user', _esc(text));
      bubble('sys', 'One moment — still analyzing your scenario. Step 1 opens as soon as the decision core is ready.');
      return;
    }
    if (state.phase === 'scenario' && state.ready) {
      // Q&A is done and the review card is up — free text here is a note,
      // not a new answer; the run happens from the workbench's button.
      bubble('user', _esc(text));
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
    // Scenario phase: before the Q&A, stage 1 is "up next"; once the intake
    // wizard is open, the active stage tracks the current setup step (1 or 2).
    if (!state.ready) return i === 0 ? 'active' : 'pending';
    const active = Math.max(0, state.setupStep - 1);  // config pre-step (0) shows Stage 1 as up-next
    if (i < active) return 'done';
    if (i === active) return 'active';
    return 'pending';
  }

  function displayStages() {
    return isPersonal() ? personalRunPresentation(LIVE.personal).stages : STAGES;
  }
  function progressSummary() {
    const stages = displayStages();
    const N = stages.length;
    if (state.phase === 'report') return { title: `Task Progress ${N}/${N}`, sub: 'Run complete' };
    if (state.phase === 'simulating') {
      const s = stages[Math.min(state.stageIdx, N - 1)];
      return { title: `Task Progress ${state.stageIdx}/${N}`, sub: `Stage ${Math.min(state.stageIdx + 1, N)}: ${s.name} — ${s.out}` };
    }
    if (!state.ready) return { title: `Task Progress 0/${N}`, sub: `Stage 1: ${stages[0].name} — ${state.analyzing ? 'analyzing your scenario…' : 'ready to start'}` };
    if (state.setupStep === 0) return { title: `Task Progress 0/${N}`, sub: 'Setup: Configuration — confirm the analysis parameters' };
    if (state.setupStep === 3) return { title: `Task Progress 0/${N}`, sub: 'Setup: Your Perspective — choose who this report is written for' };
    const done = Math.max(0, state.setupStep - 1);
    const s = stages[Math.min(done, N - 1)];
    return { title: `Task Progress ${done}/${N}`, sub: `Stage ${Math.max(1, state.setupStep)}: ${s.name} — ${s.out}` };
  }

  // Workbench header: a small "window title" for the floating card, plus
  // the persistent progress pill — prepended to every renderXWork() so both
  // stay put across the scenario/simulating/report morph.
  // One compact header row: tabs on the left (once a run starts), the Task
  // Progress status line on the right. No separate title row.
  function workHeaderHtml() {
    return `<div class="${NS}-work-head">
        ${state.simStarted ? tabsHtml() : `<span class="${NS}-head-spacer"></span>`}
        ${progressHtml()}
      </div>`;
  }

  // Right panel tabs: the two visual outputs first, then the editable Config
  // record. The run PROCESS streams in the chat, not here.
  // Default tabs: the causal graph, the world's Population (orgs + personas),
  // the Record of their interactions, and the editable Config. Report appears
  // once a report is ready (revealReportTab) — not only after clicking the card.
  // Observatory FIRST: it is the only tab that says what the engine is doing
  // right now, so it is where a run should land and where a reader returns to.
  // The rest keep their order — outputs, then the editable record.
  const TABS = [
    { k: 'observatory', label: 'Observatory' },
    { k: 'graph', label: 'Causal Graph' },
    { k: 'population', label: 'Population' },
    { k: 'record', label: 'Discussion' },
    { k: 'config', label: 'Config' },
  ];
  function tabList() {
    // Personal runs: Run overview, 3D Causal Graph, Agents, Discussion, editable Config (+ Report).
    const t = isPersonal()
      ? [
        { k: 'run', label: 'Run' },
        { k: 'graph', label: 'Causal Graph' },
        { k: 'population', label: 'Agents' },
        { k: 'record', label: 'Discussion' },
        { k: 'config', label: 'Config' },
      ]
      : TABS.slice();
    if (state.reportOpened) t.push({ k: 'report', label: 'Report' });
    return t;
  }
  function tabsHtml() {
    let tabs = tabList();
    // Mobile only: the Report tab is last, so on a phone it sits off-screen
    // past the horizontal-scroll edge and users miss it. When a report exists,
    // pull it to the FRONT so it's the first thing in the strip. Desktop order
    // is untouched (all tabs are visible there, and the layout expects Report
    // last). Reordering is display-only — nothing keys off array position.
    const isMobile = typeof window.matchMedia === 'function'
      && window.matchMedia('(max-width:768px)').matches;
    if (isMobile) {
      const ri = tabs.findIndex((t) => t.k === 'report');
      if (ri > 0) tabs = [tabs[ri], ...tabs.slice(0, ri), ...tabs.slice(ri + 1)];
    }
    return `<div class="${NS}-tabs" role="tablist">
      ${tabs.map((t) => `<button type="button" role="tab" class="${NS}-tab ${t.k === state.tab ? 'is-on' : ''}" data-tab="${t.k}">${t.label}</button>`).join('')}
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
    const stages = displayStages();
    return `
      <div class="${NS}-prog">
        <button type="button" class="${NS}-prog-sum" id="${NS}-prog-toggle" aria-expanded="false">
          <span class="${NS}-prog-ico"><i></i></span>
          <span class="${NS}-prog-txt"><b>${title}</b><span>${_esc(sub)}</span></span>
          <i class="${NS}-prog-chev">⌄</i>
        </button>
        <div class="${NS}-prog-drop" id="${NS}-prog-drop">
          ${stages.map((s, i) => `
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
    // Close the Population group dropdown on any outside click.
    const fd = work.querySelector(`.${NS}-fdrop.is-open`);
    if (fd && !e.target.closest(`.${NS}-fdrop`)) fd.classList.remove('is-open');
  });

  // ── Workbench rendering ───────────────────────────────────────────────
  // Before a run: the scenario empty-state / review card (no tabs).
  // Once a run starts: three switchable tabs — process / graph / report.
  function renderWork() {
    // Causal Graph → the whole workbench goes dark and the graph fills it
    // edge-to-edge (Kimi-style), so the header sits ON the dark canvas with
    // no white seam. Report/scenario stay light. Bare (pre-run) drops the
    // header divider so the lone progress line doesn't float over a rule.
    // The world graph shows during the setup wizard too (dark), so orgs/groups
    // grow in the right panel as the user fills Steps 1–2.
    const setupGraph = !state.simStarted && state.ready && !isPersonal();
    const dark = setupGraph || (!state.simStarted && state.analyzing) || (state.simStarted && state.tab === 'graph');
    work.classList.toggle(`${NS}-work--dark`, dark);
    work.classList.toggle(`${NS}-work--bare`, !state.simStarted && !state.ready && !state.analyzing);
    work.classList.toggle(`${NS}-work--ob`, state.simStarted && state.tab === 'observatory');
    // The sparkles ambience only lives in specific scenario-phase panels;
    // renderScenarioWork re-mounts it where wanted, every other panel must
    // not leak a detached tsparticles loop.
    teardownSparkles();
    if (!state.simStarted) return renderScenarioWork();
    if (isPersonal()) {
      if (state.tab === 'graph') return renderKGWork();
      if (state.tab === 'config') return renderPersonalConfigWork();
      if (state.tab === 'report') return renderReportWork();
      if (state.tab === 'population') return renderPopulationWork();
      if (state.tab === 'record') return renderRecordWork();
      return renderPersonalRunWork();
    }
    if (state.tab === 'config') return renderConfigWork();
    if (state.tab === 'report') return renderReportWork();
    if (state.tab === 'population') return renderPopulationWork();
    if (state.tab === 'record') return renderRecordWork();
    if (state.tab === 'observatory') return renderObservatoryWork();
    return renderKGWork();   // default output view during a run = the causal graph
  }

  function renderScenarioWork() {
    // Before the Q&A: a calm placeholder. Once the intake opens, the right
    // panel becomes the live world graph — core orgs appear at Step 1, then
    // stakeholder groups radiate out at Step 2.
    if (!state.ready) {
      teardownKG();
      // While the topic analysis is in flight: the "Building LokaWorld"
      // sparkles ambience (same effect as the simulation screen's planning
      // wait) instead of a static placeholder — Step 1 is deliberately
      // blocked on the real decision core.
      if (state.analyzing) {
        const what = isPersonal() ? "Reading the person's numbers" : 'Analyzing your scenario · identifying the decision core';
        work.innerHTML = workHeaderHtml() + `
          <div class="${NS}-kg">
            <div class="${NS}-kg-canvas" id="${NS}-kg-canvas"></div>
            <div class="${NS}-kg-overlay"><p>${what}</p></div>
          </div>`;
        wireProgress();
        mountAmbience(isPersonal() ? 'Reading the profile' : 'Analyzing your scenario');
        return;
      }
      work.innerHTML = workHeaderHtml() + `
        <div class="${NS}-empty">
          <svg viewBox="0 0 72 72" fill="none" class="${NS}-empty-svg">
            <circle cx="36" cy="36" r="25"/>
            <ellipse cx="36" cy="36" rx="25" ry="10.5"/>
            <path d="M36 11v50" stroke-dasharray="2 5"/>
          </svg>
          <h3>Nothing running yet</h3>
          <p>${isPersonal()
            ? "Describe the decision on the left — the person's profile opens there, and the simulation runs here."
            : 'Answer on the left — once the intake opens, the core organizations appear here and the world grows as you add stakeholder groups.'}</p>
        </div>`;
      wireProgress();
      return;
    }
    // Setup (Steps 1–2): the "Building LokaWorld" ambience instead of the
    // synthetic org-ring/spoke preview — those placeholder layouts were
    // anonymous dots with decorative edges, no real information. The left
    // cards are the setup's working surface; the REAL world graph mounts
    // when the run starts and world_built data lands.
    teardownKG();
    if (isPersonal()) {
      work.innerHTML = workHeaderHtml() + `
        <div class="${NS}-kg">
          <div class="${NS}-kg-canvas" id="${NS}-kg-canvas"></div>
          <div class="${NS}-kg-overlay"><p>Check the person's numbers on the left · one click from running</p></div>
        </div>`;
      wireProgress();
      mountAmbience('Confirm the profile · then simulate parallel lives');
      return;
    }
    work.innerHTML = workHeaderHtml() + `
      <div class="${NS}-kg">
        <div class="${NS}-kg-canvas" id="${NS}-kg-canvas"></div>
        <div class="${NS}-kg-overlay">${worldOverlayHtml()}</div>
      </div>`;
    wireProgress();
    mountAmbience(
      state.setupStep === 3 ? 'Choosing your perspective · one click from running'
      : state.setupStep === 2 ? 'Stakeholder groups mapping · your perspective comes next'
      : 'Core organizations locked · stakeholder groups come next');
  }

  // The old Scenario page's fields, resurfaced here as a final review —
  // the chat already collected scenario/role/focus; everything else is a
  // sensible adjustable default. One deliberate click runs the simulation.
  // Shared advanced-config fields (horizon / confidence / rounds / agents /
  // scenario mode / economic models) — reused by the first-run review form
  // and the persistent Config tab.
  function configAdvancedHtml() {
    const cfg = state.config;
    // Reflect any dynamic/custom horizon (e.g. "2y", "7y", "18m", "20y") not in
    // the quick-pick presets by prepending it cleanly with a human label.
    const horizonInList = HORIZON_OPTIONS.some(([v]) => v === cfg.horizon);
    const horizonExtra = (!horizonInList && cfg.horizon)
      ? `<option value="${_esc(String(cfg.horizon))}" selected>${_esc(formatHorizonLabel(cfg.horizon))}</option>` : '';
    // Confidence is a stepped slider — snap an off-list value (e.g. 85) to the
    // nearest stop so the thumb reflects the real config.
    let confIdx = CONF_STEPS.indexOf(+cfg.confidence);
    if (confIdx < 0) { confIdx = 0; if (cfg.confidence) CONF_STEPS.forEach((s, i) => { if (Math.abs(s - +cfg.confidence) < Math.abs(CONF_STEPS[confIdx] - +cfg.confidence)) confIdx = i; }); }
    return `
      <label class="${NS}-review-field">
        <span>Time horizon</span>
        <select id="${NS}-cfg-horizon">${horizonExtra}${HORIZON_OPTIONS.map(([v, l]) => `<option value="${v}"${v === cfg.horizon ? ' selected' : ''}>${l}</option>`).join('')}<option value="__custom__">Custom horizon…</option></select>
        <input type="text" id="${NS}-cfg-horizon-custom" placeholder="e.g. 18m, 2y, 7y, 20y" value="${!horizonInList && cfg.horizon ? _esc(String(cfg.horizon)) : ''}" style="display:none;margin-top:6px;padding:6px 10px;border:1px solid var(--border, #d8d4cc);border-radius:7px;font-family:'JetBrains Mono',monospace;font-size:12px;" />
      </label>
      <div class="${NS}-review-field ${NS}-conf">
        <span>Forecast range <i class="${NS}-info" tabindex="0" data-tip="How wide a band the forecast commits to. More decisive gives a narrower range that can miss more often; more cautious gives a wider range that's more likely to contain the real outcome.">i</i></span>
        <div class="${NS}-conf-ends"><span>More decisive</span><span>More cautious</span></div>
        <div class="${NS}-conf-slider">
          <div class="${NS}-conf-track"></div>
          <div class="${NS}-conf-fill" id="${NS}-cfg-conf-fill"></div>
          <div class="${NS}-conf-dots">${CONF_STEPS.map(() => `<span class="${NS}-conf-dot"></span>`).join('')}</div>
          <input type="range" min="0" max="${CONF_STEPS.length - 1}" step="1" value="${confIdx}" id="${NS}-cfg-confidence" class="${NS}-conf-range">
        </div>
      </div>
      <label class="${NS}-slider">
        <span>Simulation rounds</span>
        <input type="range" min="1" max="100" step="1" value="${cfg.rounds}" id="${NS}-cfg-rounds">
        <b id="${NS}-cfg-rounds-v">${cfg.rounds}</b>
      </label>
      <label class="${NS}-slider">
        <span>Agent population</span>
        <input type="range" min="10" max="2000" step="10" value="${cfg.agents}" id="${NS}-cfg-agents">
        <b id="${NS}-cfg-agents-v">${cfg.agents}</b>
      </label>
      <div class="${NS}-review-field">
        <span>Outcomes to explore <i class="${NS}-info" tabindex="0" data-tip="How many futures the report lays out — just the most likely one, a best & worst pair, or best / middle / worst.">i</i></span>
        <div class="${NS}-review-seg" id="${NS}-cfg-mode">
          ${MODE_LABELS.map(([m, l]) => `<button type="button" data-val="${m}" class="${m === cfg.mode ? 'is-on' : ''}">${l}</button>`).join('')}
        </div>
      </div>`;
  }

  // Colour keyed to a core org's position, so a group and the org that
  // influences it share one accent (dot in the card, hub+spokes in the graph).
  function orgIdxById(id) { return state.decisionCore.findIndex((c) => c.id === id); }
  function orgColor(id) { const i = orgIdxById(id); return i >= 0 ? ORG_PALETTE[i % ORG_PALETTE.length] : MEMBER_COLOR; }

  // The editable Step-1 content: the decision-core organizations (each a
  // colour-keyed hub) and the stakeholder groups (each tagged with the core
  // org that influences it). Both are add/edit/delete lists.
  function coreListHtml() {
    return state.decisionCore.map((c, i) => `
      <div class="${NS}-ce-core" data-i="${i}">
        <div class="${NS}-ce-line">
          <span class="${NS}-ce-dot" style="--c:${ORG_PALETTE[i % ORG_PALETTE.length]}"></span>
          <input class="${NS}-ce-name" data-i="${i}" value="${_esc(c.name)}" placeholder="Organization">
          <button type="button" class="${NS}-ce-del" data-kind="core" data-i="${i}" aria-label="Remove">×</button>
        </div>
        <input class="${NS}-ce-role" data-i="${i}" value="${_esc(c.role)}" placeholder="What it controls">
      </div>`).join('');
  }
  // One stakeholder-group row (name + description + delete). It lives inside
  // its parent org's section, so the influence link is implicit — no picker.
  function axisRowHtml(a, ai) {
    return `
      <div class="${NS}-ce-axis" data-i="${ai}">
        <div class="${NS}-ce-line">
          <input class="${NS}-ce-axname" data-i="${ai}" value="${_esc(a.short)}" placeholder="Stakeholder group">
          <button type="button" class="${NS}-ce-del" data-kind="axis" data-i="${ai}" aria-label="Remove">×</button>
        </div>
        <input class="${NS}-ce-axdesc" data-i="${ai}" value="${_esc(a.desc)}" placeholder="Description">
      </div>`;
  }
  // Step 2 rendered as a subordination tree: one section per core org, its
  // influenced stakeholder groups nested underneath. Groups no single org
  // owns (market/ecosystem actors, or an org that was renamed/removed)
  // fall into an "Ecosystem-wide" section so nothing is lost.
  function axisGroupsHtml() {
    const used = new Set();
    const sections = state.decisionCore
      .map((c, i) => ({ c, i }))
      .filter(({ c }) => (c.name || '').trim())
      .map(({ c, i }) => {
        const color = ORG_PALETTE[i % ORG_PALETTE.length];
        const rows = [];
        state.axes.forEach((a, ai) => { if (a.by === c.id) { used.add(ai); rows.push(axisRowHtml(a, ai)); } });
        const body = rows.length ? rows.join('') : `<div class="${NS}-og-empty">No stakeholder groups yet</div>`;
        return `
          <div class="${NS}-og" style="--c:${color}">
            <div class="${NS}-og-hd"><span class="${NS}-ce-dot" style="--c:${color}"></span><b>${_esc(c.name)}</b><span class="${NS}-og-n">${rows.length}</span></div>
            <div class="${NS}-og-list">${body}</div>
            <button type="button" class="${NS}-og-add" data-org="${c.id}">+ Add stakeholder group</button>
          </div>`;
      }).join('');
    const orphans = [];
    state.axes.forEach((a, ai) => { if (!used.has(ai) && (a.short || '').trim()) orphans.push(axisRowHtml(a, ai)); });
    const orphanSection = orphans.length ? `
      <div class="${NS}-og ${NS}-og--orphan" style="--c:${MEMBER_COLOR}">
        <div class="${NS}-og-hd"><span class="${NS}-ce-dot" style="--c:${MEMBER_COLOR}"></span><b>Ecosystem-wide</b></div>
        <div class="${NS}-og-list">${orphans.join('')}</div>
      </div>` : '';
    return sections + orphanSection;
  }

  // Step 3's seat picker — a TWO-LEVEL choice, not a flat chip row: a
  // scenario can generate many core orgs, so "which one" gets its own
  // scrollable list (orgPickerHtml) rather than ballooning into a wall of
  // chips. Individual mode has three genuinely different sub-cases, so it
  // gets short descriptions, not just a label — the reader-framing differs
  // for each (personal voice inside an org vs an engaged outsider vs a
  // private citizen with no institutional standing at all).
  //
  //   1. Individual or organization?
  //   2a. Organization → which one (+ "not listed" free text — the user's
  //       own org may genuinely not be in this scenario's decision core).
  //   2b. Individual → affiliated with one of these orgs (same org picker,
  //       personal voice) · an outside professional/observer · a fully
  //       independent individual, unconnected to any of them.
  // Pickable entities for the seat picker = core orgs (decisionCore) AND
  // stakeholder groups (axes) — a real seat is just as likely to be "an
  // investor" or "a local firm" as one of the 3-4 core orgs, so limiting the
  // picker to core orgs only would leave most real seats unrepresented.
  function perspectiveEntities() {
    const orgs = state.decisionCore.map((c, i) => ({ ekind: 'org', idx: i, name: c.name, sub: c.role || '' }));
    const groups = state.axes
      .filter((a) => (a.short || '').trim())
      .map((a, i) => ({ ekind: 'group', idx: i, name: a.short, sub: a.desc || '' }));
    return [...orgs, ...groups];
  }
  function _pickedEntity() {
    if (state._perspectiveOther) return null;
    const list = perspectiveEntities();
    return list.find((e) => e.ekind === state.perspectiveEntityKind && e.idx === state.perspectiveOrgIdx) || null;
  }
  // Plain radio list — no card boxes. A scenario can generate a dozen+
  // entities, so the boxed-card look got heavy fast; a bare radio row reads
  // lighter and scans faster for a long list.
  function orgPickerHtml() {
    const rows = perspectiveEntities().map((e) => `
      <button type="button" data-orgpick="${e.ekind}:${e.idx}" class="${NS}-persp-row${(state.perspectiveEntityKind === e.ekind && state.perspectiveOrgIdx === e.idx && !state._perspectiveOther) ? ' is-on' : ''}">
        <span class="${NS}-persp-radio"></span>
        <span class="${NS}-persp-row-name">${_esc(e.name)}</span>
        ${e.sub ? `<span class="${NS}-persp-row-role">${_esc(e.sub)}</span>` : ''}
      </button>`).join('');
    return `
      <div class="${NS}-persp-orglist" id="${NS}-persp-orglist">
        ${rows}
        <button type="button" data-orgpick="other" class="${NS}-persp-row${state._perspectiveOther ? ' is-on' : ''}">
          <span class="${NS}-persp-radio"></span>
          <span class="${NS}-persp-row-name">Other — not listed above</span>
        </button>
      </div>
      ${state._perspectiveOther ? `
      <textarea id="${NS}-persp-other" class="${NS}-config-scn" rows="2"
        placeholder="e.g. Risk officer at a regional bank not listed above">${_esc(state.perspectiveOtherText || '')}</textarea>` : ''}`;
  }
  // Two individual sub-cases, not three: "outside professional" and
  // "independent individual" collapsed into one — the distinction rarely
  // stays clean in practice (a retail investor is both personally affected
  // AND reading this with a professional eye), and the report should keep
  // an analytical, professional register either way, just from outside the
  // room — not a separate "casual/personal" voice for this branch.
  const INDIVIDUAL_KINDS = [
    { val: 'affiliated', title: 'Affiliated with one of these organizations',
      desc: 'Speaking personally, from inside one of the organizations above.' },
    { val: 'independent', title: 'An independent, outside perspective',
      desc: 'No stake in the organizations above — analysed with the same professional rigor.' },
  ];
  function perspectiveHtml() {
    const mode = state.perspectiveMode;
    const kind = state.perspectiveIndividualKind;
    const orgSection = mode === 'organization' ? `
      <div class="${NS}-persp-sub">
        <p class="${NS}-persp-sub-lbl">Which organization or stakeholder group?</p>
        ${orgPickerHtml()}
      </div>` : '';
    // Each row's expansion renders as its OWN immediate sibling, not after
    // the whole list — so picking "Affiliated" (row 1) shows its org picker
    // right there, not below an unrelated "Independent" row.
    const kindRows = INDIVIDUAL_KINDS.map((k) => {
      const isOn = kind === k.val;
      const row = `
        <button type="button" data-kind="${k.val}" class="${NS}-persp-kindrow${isOn ? ' is-on' : ''}">
          <b>${_esc(k.title)}</b><span>${_esc(k.desc)}</span>
        </button>`;
      const expand = !isOn ? '' : k.val === 'affiliated'
        ? `<div class="${NS}-persp-sub2">${orgPickerHtml()}</div>`
        : `<div class="${NS}-persp-sub2">
            <textarea id="${NS}-persp-outside" class="${NS}-config-scn" rows="2"
              placeholder="Optional — add detail if useful (e.g. retail investor, financial journalist)">${_esc(state.perspectiveOtherText || '')}</textarea>
          </div>`;
      return row + expand;
    }).join('');
    const individualSection = mode !== 'organization' ? `
      <div class="${NS}-persp-sub">
        <p class="${NS}-persp-sub-lbl">What's your relationship to this decision?</p>
        <div class="${NS}-persp-kind">${kindRows}</div>
      </div>` : '';
    const icoPerson = `<svg class="${NS}-persp-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="7.8" r="3.3"/><path d="M5.2 19.5c.5-3.7 3.4-6.2 6.8-6.2s6.3 2.5 6.8 6.2"/></svg>`;
    const icoOrg = `<svg class="${NS}-persp-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8.5L12 4.2l8 4.3"/><path d="M6 9v8.3M10 9v8.3M14 9v8.3M18 9v8.3"/><path d="M4.5 17.8h15"/></svg>`;
    return `
      <div class="${NS}-review-seg" id="${NS}-persp-mode">
        <button type="button" data-mode="individual" class="${mode !== 'organization' ? 'is-on' : ''}">${icoPerson}An individual</button>
        <button type="button" data-mode="organization" class="${mode === 'organization' ? 'is-on' : ''}">${icoOrg}An organization</button>
      </div>
      ${orgSection}${individualSection}`;
  }
  // Pure derivation: turns the raw picks above into the one human-readable
  // string (perspectiveText) the rest of the app echoes/sends, plus the
  // legacy role/lens fields report narration already reads. Call after every
  // Step 3 state change, before redrawing. Note: the independent/outside
  // branch deliberately keeps lens='investor' (professional register), NOT
  // 'citizen' (casual/personal) — see INDIVIDUAL_KINDS comment above.
  function _derivePerspective() {
    const mode = state.perspectiveMode;
    if (mode === 'organization') {
      const e = _pickedEntity();
      state.perspectiveText = e ? `${e.name}${e.sub ? ` — ${e.sub}` : ''}` : (state.perspectiveOtherText || null);
      state.role = 'organization';
      state.lens = 'policymaker';
      return;
    }
    if (mode === 'individual') {
      const kind = state.perspectiveIndividualKind;
      state.role = 'individual';
      if (kind === 'affiliated') {
        const e = _pickedEntity();
        const label = e ? `${e.name}${e.sub ? ` (${e.sub})` : ''}` : (state.perspectiveOtherText ? `an organization not listed above (${state.perspectiveOtherText})` : null);
        state.perspectiveText = label ? `An individual affiliated with ${label}` : null;
        state.lens = 'investor';
      } else if (kind === 'independent') {
        state.perspectiveText = state.perspectiveOtherText
          ? `An independent, outside perspective — ${state.perspectiveOtherText}`
          : 'An independent, outside perspective — not affiliated with the organizations above';
        state.lens = 'investor';
      } else {
        state.perspectiveText = null;
      }
      return;
    }
    state.perspectiveText = null;
  }

  // The intake is a three-step wizard, each its own card in the left slot:
  //   Step 1 · Organizations — the organizations that drive the outcome
  //   Step 2 · Stakeholder Groups — the participant groups recruited around the core
  //   Step 3 · Your Perspective — which seat the report is written for, asked
  //     LAST because it needs Step 1/2's real org list to offer real choices
  //     instead of a blind individual/organization guess.
  function reviewHtml() {
    if (isPersonal()) return personalCardHtml(state.personal || emptyPersonal(state.scenario), NS, _esc);
    if (state.setupStep === 0) {
      // Pre-step: confirm the analysis parameters (horizon / confidence /
      // rounds / agents / mode / models) BEFORE editing the world. Same
      // advanced fields as the persistent Config tab, surfaced up front so
      // the user sets the run's shape before Step 1.
      return `
        <div class="${NS}-review ${NS}-step1">
          <div class="${NS}-review-head"><h3>Configuration</h3><p>Confirm the analysis parameters before we build the world.</p></div>
          ${configAdvancedHtml()}
          <button type="button" class="${NS}-review-run" id="${NS}-cfg-next">Next: organizations →</button>
        </div>`;
    }
    if (state.setupStep === 2) {
      return `
        <div class="${NS}-review ${NS}-step1">
          <div class="${NS}-review-head"><h3>Step 2 · Stakeholder Groups</h3></div>
          <div class="${NS}-ce-block">
            <div class="${NS}-ce-hd">Grouped under the core org that influences them</div>
            <div class="${NS}-ce-groups">${axisGroupsHtml()}</div>
          </div>
          <div class="${NS}-step-actions">
            <button type="button" class="${NS}-step-back" id="${NS}-back-step">← Back</button>
            <button type="button" class="${NS}-review-run" id="${NS}-next2">Next: your perspective →</button>
          </div>
        </div>`;
    }
    if (state.setupStep === 3) {
      return `
        <div class="${NS}-review ${NS}-step1">
          <div class="${NS}-review-head"><h3>Step 3 · Your Perspective</h3>
            <p>Who is this report written for, and what should it weight? Pick a seat from the organizations you just confirmed, or describe your own — it doesn't need to be one of them.</p></div>
          <div class="${NS}-ce-block">${perspectiveHtml()}</div>
          <div class="${NS}-persp-sub">
            <p class="${NS}-persp-sub-lbl">Analysis focus <span class="${NS}-persp-opt">optional · pick any</span></p>
            <div class="${NS}-review-chips" id="${NS}-persp-focus">
              ${FOCUS_OPTIONS.map((o) => `<button type="button" data-val="${o.val}" class="${state.analysisFocus.includes(o.val) ? 'is-on' : ''}">${_esc(o.label)}</button>`).join('')}
            </div>
          </div>
          <div class="${NS}-step-actions">
            <button type="button" class="${NS}-step-back" id="${NS}-back-step3">← Back</button>
            <button type="button" class="${NS}-review-run" id="${NS}-run">Run simulation →</button>
          </div>
        </div>`;
    }
    return `
      <div class="${NS}-review ${NS}-step1">
        <div class="${NS}-review-head"><h3>Step 1 · Core Organizations</h3></div>
        <div class="${NS}-ce-block">
          <div class="${NS}-ce-hd">Core organizations · who drives the outcome</div>
          <div class="${NS}-ce-list" id="${NS}-core-list">${coreListHtml()}</div>
          <button type="button" class="${NS}-ce-add" id="${NS}-core-add">+ Add organization</button>
        </div>
        <div class="${NS}-step-actions">
          <button type="button" class="${NS}-step-back" id="${NS}-back-cfg">← Back</button>
          <button type="button" class="${NS}-review-run" id="${NS}-next">Next: stakeholder groups →</button>
        </div>
      </div>`;
  }

  // Wire the shared advanced fields. `el` scope is fine — only one config
  // form (review or Config tab) is in the DOM at a time.
  function wireConfigFields(onChange) {
    const ch = () => { if (typeof onChange === 'function') onChange(); };
    const h = el.querySelector(`#${NS}-cfg-horizon`);
    const hCustom = el.querySelector(`#${NS}-cfg-horizon-custom`);
    if (h) h.addEventListener('change', () => {
      if (h.value === '__custom__') {
        if (hCustom) {
          hCustom.style.display = 'block';
          hCustom.value = state.config.horizon || '';
          hCustom.focus();
        }
        return;
      }
      if (hCustom) hCustom.style.display = 'none';
      state.config.horizon = h.value;
      state._horizonTouched = true;
      ch();
    });
    if (hCustom) {
      const applyCustomHorizon = () => {
        const raw = String(hCustom.value || '').trim().toLowerCase();
        const m = raw.match(CUSTOM_HORIZON_RE);
        if (!m) {
          hCustom.style.borderColor = '#dc2626';
          return;
        }
        const n = Number(m[1]), u = m[2].toLowerCase();
        const maxMap = { d: 3650, w: 2600, m: 600, y: 50 };
        if (n < 1 || n > (maxMap[u] || 50)) {
          hCustom.style.borderColor = '#dc2626';
          return;
        }
        hCustom.style.borderColor = '';
        const norm = `${n}${u}`;
        state.config.horizon = norm;
        state._horizonTouched = true;
        if (h) {
          let opt = Array.from(h.options).find((o) => o.value === norm);
          if (!opt) {
            opt = document.createElement('option');
            opt.value = norm;
            opt.textContent = formatHorizonLabel(norm);
            h.insertBefore(opt, h.firstChild);
          }
          h.value = norm;
        }
        hCustom.style.display = 'none';
        ch();
      };
      hCustom.addEventListener('keydown', (ev) => {
        if (ev.key === 'Enter') { ev.preventDefault(); applyCustomHorizon(); }
        else if (ev.key === 'Escape') { hCustom.style.display = 'none'; if (h) h.value = state.config.horizon || '4w'; }
      });
      hCustom.addEventListener('blur', () => {
        if (hCustom.style.display !== 'none' && hCustom.value.trim()) applyCustomHorizon();
      });
    }
    const c = el.querySelector(`#${NS}-cfg-confidence`);
    if (c) {
      const fill = el.querySelector(`#${NS}-cfg-conf-fill`);
      const THUMB = 24; // px, matches .st-conf-range thumb width — fill ends at the thumb centre
      const syncConf = () => {
        if (!fill) return;
        const max = +c.max || 1;
        const f = max ? (+c.value) / max : 0;
        const w = c.clientWidth || 230;
        fill.style.width = `${Math.round(THUMB / 2 + f * (w - THUMB))}px`;
      };
      c.addEventListener('input', () => { state.config.confidence = CONF_STEPS[+c.value] || CONF_STEPS[0]; syncConf(); ch(); });
      syncConf();
      requestAnimationFrame(syncConf); // clientWidth is reliable after layout
    }
    const rSlider = el.querySelector(`#${NS}-cfg-rounds`), rVal = el.querySelector(`#${NS}-cfg-rounds-v`);
    if (rSlider) rSlider.addEventListener('input', () => { state.config.rounds = +rSlider.value; rVal.textContent = rSlider.value; ch(); });
    const aSlider = el.querySelector(`#${NS}-cfg-agents`), aVal = el.querySelector(`#${NS}-cfg-agents-v`);
    if (aSlider) aSlider.addEventListener('input', () => { state.config.agents = +aSlider.value; aVal.textContent = aSlider.value; ch(); });
    el.querySelectorAll(`#${NS}-cfg-mode button`).forEach((b) => b.addEventListener('click', () => {
      state.config.mode = b.dataset.val;
      el.querySelectorAll(`#${NS}-cfg-mode button`).forEach((x) => x.classList.toggle('is-on', x === b));
      ch();
    }));
  }

  function wireReview() {
    if (isPersonal()) { wirePersonalCard(); return; }
    // Config pre-step (setupStep 0): live-edit the advanced knobs, then
    // advance to Step 1 (organizations).
    wireConfigFields();
    const cfgNext = el.querySelector(`#${NS}-cfg-next`);
    if (cfgNext) cfgNext.addEventListener('click', () => {
      state.setupStep = 1;
      showReviewForm();
      updateProgressHeader();
      renderWork();
    });
    const backCfg = el.querySelector(`#${NS}-back-cfg`);
    if (backCfg) backCfg.addEventListener('click', () => {
      state.setupStep = 0;
      showReviewForm();
      updateProgressHeader();
      renderWork();
    });
    const runBtn = el.querySelector(`#${NS}-run`);
    if (runBtn) runBtn.addEventListener('click', () => {
      recordDimsCard();               // record the confirmed dimensions in the thread
      // Echo the chosen seat too, if Step 3 set one — makes the transcript
      // show what perspective this run's report will be framed for.
      if (state.perspectiveText) bubble('user', `Perspective: ${state.perspectiveText}`);
      // Echo WITHOUT the arrow — "Run simulation →" in a blue bubble read as
      // a still-clickable button sitting in the transcript.
      bubble('user', 'Run simulation');
      runSimulation();
    });
    // Wizard navigation — advance/rewind the step, then grow/shrink the world
    // graph in place (no full re-mount) so Step 2's groups radiate onto Step 1.
    const nextBtn = el.querySelector(`#${NS}-next`);
    if (nextBtn) nextBtn.addEventListener('click', () => {
      recordGroupsCard();             // record the confirmed orgs in the thread
      state.setupStep = 2;
      showReviewForm();
      updateProgressHeader();
      renderWork();   // Step 1 ambience → Step 2 world graph (panel type swaps)
    });
    const backBtn = el.querySelector(`#${NS}-back-step`);
    if (backBtn) backBtn.addEventListener('click', () => {
      state.setupStep = 1;
      showReviewForm();
      updateProgressHeader();
      renderWork();   // back to the Step 1 ambience
    });
    // Step 2 → Step 3: the org + stakeholder lists are locked in, so the
    // perspective picker can now offer real choices instead of a blind guess.
    const next2Btn = el.querySelector(`#${NS}-next2`);
    if (next2Btn) next2Btn.addEventListener('click', () => {
      recordDimsCard();               // record the confirmed stakeholder groups in the thread
      state.setupStep = 3;
      showReviewForm();
      updateProgressHeader();
      renderWork();
    });
    const backStep3 = el.querySelector(`#${NS}-back-step3`);
    if (backStep3) backStep3.addEventListener('click', () => {
      state.setupStep = 2;
      showReviewForm();
      updateProgressHeader();
      renderWork();
    });
    // Step 3 · Your Perspective — two levels (see perspectiveHtml/
    // _derivePerspective above). Only a redraw of the review card is needed
    // (showReviewForm), never renderWork(): picking a seat doesn't change
    // the right-panel graph.
    const modeSeg = el.querySelector(`#${NS}-persp-mode`);
    if (modeSeg) modeSeg.querySelectorAll('button').forEach((b) => b.addEventListener('click', () => {
      state.perspectiveMode = b.dataset.mode;
      // Switching the top-level choice invalidates whatever was picked below it.
      state.perspectiveOrgIdx = null;
      state.perspectiveEntityKind = null;
      state.perspectiveIndividualKind = null;
      state.perspectiveOtherText = null;
      state._perspectiveOther = false;
      _derivePerspective();
      showReviewForm();
    }));
    el.querySelectorAll(`.${NS}-persp-kindrow`).forEach((b) => b.addEventListener('click', () => {
      state.perspectiveIndividualKind = b.dataset.kind;
      state.perspectiveOrgIdx = null;
      state.perspectiveEntityKind = null;
      state.perspectiveOtherText = null;
      state._perspectiveOther = false;
      _derivePerspective();
      showReviewForm();
    }));
    el.querySelectorAll(`.${NS}-persp-row`).forEach((b) => b.addEventListener('click', () => {
      const v = b.dataset.orgpick;
      if (v === 'other') {
        state._perspectiveOther = !state._perspectiveOther;
        if (!state._perspectiveOther) state.perspectiveOtherText = null;
        state.perspectiveOrgIdx = null;
        state.perspectiveEntityKind = null;
      } else {
        // "org:2" / "group:1" — see perspectiveEntities()/orgPickerHtml().
        const [ekind, idxStr] = v.split(':');
        state.perspectiveEntityKind = ekind;
        state.perspectiveOrgIdx = +idxStr;
        state._perspectiveOther = false;
      }
      _derivePerspective();
      showReviewForm();
    }));
    const otherInput = el.querySelector(`#${NS}-persp-other`);
    if (otherInput) otherInput.addEventListener('input', () => {
      state.perspectiveOtherText = otherInput.value;
      _derivePerspective();
    });
    const outsideInput = el.querySelector(`#${NS}-persp-outside`);
    if (outsideInput) outsideInput.addEventListener('input', () => {
      state.perspectiveOtherText = outsideInput.value;
      _derivePerspective();
    });
    // Analysis focus — multi-select, so toggle in place rather than redrawing
    // the whole card (a redraw would collapse any open perspective sub-picker).
    el.querySelectorAll(`#${NS}-persp-focus button`).forEach((b) => b.addEventListener('click', () => {
      const v = b.dataset.val;
      const i = state.analysisFocus.indexOf(v);
      if (i >= 0) state.analysisFocus.splice(i, 1); else state.analysisFocus.push(v);
      b.classList.toggle('is-on', state.analysisFocus.includes(v));
    }));
    // Live-edit the decision core. Any hand edit marks the structure as
    // user-authored, so startRealRun trusts it even if the analysis failed.
    el.querySelectorAll(`.${NS}-ce-name`).forEach((inp) => inp.addEventListener('input', () => {
      const c = state.decisionCore[+inp.dataset.i]; if (c) { c.name = inp.value; state._structEdited = true; }
    }));
    el.querySelectorAll(`.${NS}-ce-role`).forEach((inp) => inp.addEventListener('input', () => {
      const c = state.decisionCore[+inp.dataset.i]; if (c) { c.role = inp.value; state._structEdited = true; }
    }));
    // Live-edit the expansion axes.
    el.querySelectorAll(`.${NS}-ce-axname`).forEach((inp) => inp.addEventListener('input', () => {
      const a = state.axes[+inp.dataset.i]; if (a) { a.short = inp.value; state._structEdited = true; }
    }));
    el.querySelectorAll(`.${NS}-ce-axdesc`).forEach((inp) => inp.addEventListener('input', () => {
      const a = state.axes[+inp.dataset.i]; if (a) { a.desc = inp.value; state._structEdited = true; }
    }));
    // Delete a row (either list) → re-render the card + update the graph.
    el.querySelectorAll(`.${NS}-ce-del`).forEach((b) => b.addEventListener('click', () => {
      const i = +b.dataset.i;
      if (b.dataset.kind === 'core') state.decisionCore.splice(i, 1);
      else state.axes.splice(i, 1);
      state._structEdited = true;
      showReviewForm();
      refreshWorld();
    }));
    // Add a blank row, re-render, and focus the new first input.
    const coreAdd = el.querySelector(`#${NS}-core-add`);
    if (coreAdd) coreAdd.addEventListener('click', () => {
      state.decisionCore.push({ id: `o${++state._orgSeq}`, name: '', role: '', units: [] });
      state._structEdited = true;
      showReviewForm();
      refreshWorld();
      const inputs = el.querySelectorAll(`.${NS}-ce-name`);
      const last = inputs[inputs.length - 1]; if (last) last.focus();
    });
    // Add a stakeholder group UNDER a specific core org (the section's + button).
    el.querySelectorAll(`.${NS}-og-add`).forEach((b) => b.addEventListener('click', () => {
      state.axes.push({ short: '', desc: '', eg: '', by: b.dataset.org });
      state._structEdited = true;
      showReviewForm();
      refreshWorld();
      // Focus the last group's name input in this org's section.
      const sec = [...el.querySelectorAll(`.${NS}-og-add`)].indexOf(b);
      const names = el.querySelectorAll(`.${NS}-og`)[sec]?.querySelectorAll(`.${NS}-ce-axname`);
      const last = names && names[names.length - 1]; if (last) last.focus();
    }));
  }

  // Persistent Config tab: the full, EDITABLE record of the user's setup —
  // scenario, individual/organization, analysis focus, and the advanced
  // knobs. Edit anything and re-run.
  function renderConfigWork() {
    teardownKG();
    // Full-width scroll pane so the scrollbar sits at the panel's right edge
    // (not floating beside the centred 560px form like a stray progress bar).
    work.innerHTML = workHeaderHtml() + `
      <div class="${NS}-config-pane">
      <div class="${NS}-review ${NS}-config">
        <div class="${NS}-review-head">
          <h3>Configuration</h3>
          <p>Your current setup — edit anything, then save or re-run.</p>
        </div>
        <div class="${NS}-review-field">
          <span>Scenario</span>
          <textarea id="${NS}-cfg-scenario" class="${NS}-config-scn" rows="2">${_esc(state.scenario)}</textarea>
        </div>
        <div class="${NS}-review-field">
          <span>Who's asking?</span>
          <div class="${NS}-review-seg" id="${NS}-cfg-role">
            <button type="button" data-val="individual" class="${state.role !== 'organization' ? 'is-on' : ''}">👤 Individual</button>
            <button type="button" data-val="organization" class="${state.role === 'organization' ? 'is-on' : ''}">🏛 Organization</button>
          </div>
        </div>
        <div class="${NS}-review-field">
          <span>Analysis focus</span>
          <div class="${NS}-review-chips" id="${NS}-cfg-focus">
            ${FOCUS_OPTIONS.map((o) => `<button type="button" data-val="${o.val}" class="${state.analysisFocus.includes(o.val) ? 'is-on' : ''}">${o.label}</button>`).join('')}
          </div>
        </div>
        ${configAdvancedHtml()}
        <div class="${NS}-config-actions">
          <button type="button" class="${NS}-config-save" id="${NS}-cfg-restore">↺ Restore Config</button>
          <button type="button" class="${NS}-review-run" id="${NS}-run">Re-run simulation →</button>
        </div>
      </div>
      </div>`;
    wireProgress();
    wireTabs();
    // The run button's label reflects whether the edits make a NEW analysis
    // (scenario / role / focus changed) or just UPDATE the current one.
    const runBtn = el.querySelector(`#${NS}-run`);
    function refreshRunLabel() {
      if (!runBtn) return;
      runBtn.textContent = configChangeKind() === 'new' ? 'Run new analysis →' : 'Update & re-run →';
    }
    wireConfigFields(refreshRunLabel);
    // Scenario text
    const scn = el.querySelector(`#${NS}-cfg-scenario`);
    if (scn) scn.addEventListener('input', () => { state.scenario = scn.value; refreshRunLabel(); });
    // Role (individual / organization) — a structural input (→ new analysis).
    el.querySelectorAll(`#${NS}-cfg-role button`).forEach((b) => b.addEventListener('click', () => {
      state.role = b.dataset.val;
      state.lens = state.role === 'organization' ? 'policymaker' : 'investor';
      el.querySelectorAll(`#${NS}-cfg-role button`).forEach((x) => x.classList.toggle('is-on', x === b));
      refreshRunLabel();
    }));
    // Analysis focus (multi) — structural (→ new analysis).
    el.querySelectorAll(`#${NS}-cfg-focus button`).forEach((b) => b.addEventListener('click', () => {
      b.classList.toggle('is-on');
      const v = b.dataset.val;
      if (state.analysisFocus.includes(v)) state.analysisFocus = state.analysisFocus.filter((x) => x !== v);
      else state.analysisFocus.push(v);
      refreshRunLabel();
    }));
    refreshRunLabel();
    // Restore — discard edits and revert to the config the current analysis
    // was actually run with (the last-run snapshot).
    const restoreBtn = el.querySelector(`#${NS}-cfg-restore`);
    if (restoreBtn) {
      if (!state.lastRun) restoreBtn.disabled = true;
      restoreBtn.addEventListener('click', () => {
        const lr = state.lastRun;
        if (!lr) return;
        state.scenario = lr.scenario;
        state.role = lr.role;
        state.lens = state.role === 'organization' ? 'policymaker' : 'investor';
        state.analysisFocus = lr.analysisFocus.slice();
        state.config = JSON.parse(JSON.stringify(lr.config));
        renderConfigWork(); // re-render fields with the restored values
      });
    }
    if (runBtn) runBtn.addEventListener('click', async () => {
      const kind = configChangeKind();
      // A config-only change (rounds/agents/models…) on a REAL report cannot be
      // faked by the mock resim() — renderRealReport() ignores the resim seed,
      // so the numbers never move while the chat claims "done, figures updated".
      // Changing simulation parameters must actually re-run the backend. Only
      // the pure-mock demo report (no real report loaded) keeps the light resim.
      const realReportLoaded = LIVE.active && state.realReport;
      // A run still executing → confirm, cancel it, WAIT, then relaunch clean.
      const midRun = LIVE.active && !LIVE.stopped && LIVE.runId && state.phase === 'simulating';
      const willRunReal = midRun || kind === 'new'
        || state.stageIdx < STAGES.length || realReportLoaded;
      if (willRunReal) {
        // A real backend run is an account action — gate it EXACTLY like the
        // composer submit (login → invite approval → one-run cap). This closes
        // the hole where a logged-out shared viewer could launch a real run
        // straight from the Config tab, bypassing every check.
        if (!requireLogin()) return;
        // Shared read-only view: running belongs in the visitor's OWN Studio,
        // not the shared session (the cached share token would 403 the new
        // run's data fetches). Send them to a clean Studio.
        if (isShareMode()) { _shareHardNav('#studio'); return; }
        if (midRun) { confirmCancelAndRerun(); return; }
        if (!await requireInvite()) return;
        if (!await requireNoActiveRun()) return;
        // Structural change, an unfinished prior run, OR any change to a real
        // report → full rebuild on a clean slate that keeps the edited config.
        startFreshRun();
      } else {
        // Config-only change on the MOCK demo report → light re-sim of outputs.
        // Pure client-side (no backend), so no login/invite gate needed.
        bubble('user', 'Update & re-run →');
        state.tab = 'report';
        snapshotRun();             // config is now the baseline for the next diff
        resim('updated configuration');
      }
    });
  }

  let simTimer = null;
  let popTimer = null;
  // Stages 1–2: the knowledge graph forms. Reuses kg-3d.js's mount3DGraph
  // (the same renderer agents.js uses) with mocked node data — full visual
  // fidelity with the real product's "building the world model" moment,
  // without a real backend run.
  let kgHandle = null;
  let kgModal = null;

  // ── World model graph ─────────────────────────────────────────────────
  // A config-derived hub→spoke graph: each core organization is a coloured
  // hub; each stakeholder group is a spoke tinted to the core org that
  // influences it; during the run, members radiate off each group. Level
  // tracks how much of the world exists so the graph grows with the steps:
  //   1 = core orgs (Step 1) · 2 = + groups (Step 2) · 3 = + members (run).
  function worldLevel() {
    if (state.simStarted) return 3;
    if (!state.ready) return 0;
    return state.setupStep;
  }
  // Studio palette stays orange / teal / grey (core org · group · member).
  // Layout still follows #agents (hub sizing + affinity weave) — only hue
  // is pinned to this three-tone scheme.
  function worldKindColor(kind) {
    const k = String(kind || '').toLowerCase();
    if (k === 'institution') return ORG_PALETTE[0];
    if (k === 'group') return ORG_PALETTE[1];
    return MEMBER_COLOR;
  }
  function worldKindType(kind) {
    const k = String(kind || '').toLowerCase();
    if (k === 'institution') return 'Core org';
    if (k === 'group') return 'Group';
    return 'Member';
  }

  // Restrained 3-tier palette matching the Economic Simulation nebula:
  // amber gold (core decision factors) · teal (people, groups, KOLs) · slate grey (agents).
  const PERSONAL_CORE_COLOR = ORG_PALETTE[0];   // '#F59E0B' amber gold
  const PERSONAL_GROUP_COLOR = ORG_PALETTE[1];  // '#14B8A6' teal
  const PERSONAL_KIND_TYPE = {
    self: 'Self',
    person: 'Person',
    organization: 'Organization',
    market: 'Market',
    channel: 'Channel',
  };

  function personalWorldHasData() {
    const p = LIVE.personal || {};
    return Boolean(
      (p.world && Array.isArray(p.world.nodes) && p.world.nodes.length)
      || (p.record && Array.isArray(p.record.participants) && p.record.participants.length)
      || LIVE.agents.length,
    );
  }

  function buildPersonalWorldGraph() {
    const p = LIVE.personal || {};
    const view = personalRunPresentation(p);
    const tmpl = view.template || 'generic';
    const world = p.world || {};
    const rawNodes = Array.isArray(world.nodes) ? world.nodes : [];
    const rawEdges = Array.isArray(world.edges) ? world.edges : [];

    const nodes = [];
    const edges = [];
    const hubIds = new Set();
    const nameToHub = new Map();
    const worldNodeList = [];

    // 1. Core causal world nodes (self_world.py) — high-influence (>=4) and
    // self nodes take warm amber gold; supporting channels/stakeholders take teal,
    // mirroring the Economic Simulation's orange + teal + grey visual hierarchy.
    rawNodes.forEach((n) => {
      const rawId = String(n.id || n.name || '').trim();
      if (!rawId) return;
      const wid = `w:${rawId}`;
      const kind = String(n.kind || 'organization').toLowerCase();
      const infl = Math.max(1, Math.min(5, +(n.influence || 3)));
      const isPrimaryCore = kind === 'self' || infl >= 4;
      const label = n.name || rawId;
      hubIds.add(wid);
      nameToHub.set(String(label).trim().toLowerCase(), wid);
      nameToHub.set(rawId.toLowerCase(), wid);
      const nodeObj = {
        id: wid,
        label,
        name: label,
        type: PERSONAL_KIND_TYPE[kind] || 'Organization',
        color: isPrimaryCore ? PERSONAL_CORE_COLOR : PERSONAL_GROUP_COLOR,
        size: kind === 'self' ? 16 : (isPrimaryCore ? 11 + infl : 8 + infl),
        core: true,
        realEntity: true,
        _kind: kind,
        _infl: infl,
        summary: [
          n.role || '',
          `Influence ${infl}/5`,
          kind === 'self' && world.summary ? world.summary : '',
        ].filter(Boolean).join(' · '),
      };
      nodes.push(nodeObj);
      worldNodeList.push(nodeObj);
    });

    // Ensure a central anchor exists even if self_world hasn't arrived yet but agents have
    const anchorId = hubIds.has('w:self') ? 'w:self' : (nodes[0]?.id || 'w:self');
    if (!hubIds.size) {
      const title = (p.card && p.card.summary) || state.scenario || 'Decision Core';
      hubIds.add('w:self');
      const selfObj = {
        id: 'w:self',
        label: title.length > 26 ? `${title.slice(0, 25)}…` : title,
        name: title,
        type: 'Self',
        color: PERSONAL_CORE_COLOR,
        size: 16,
        core: true,
        realEntity: true,
        _kind: 'self',
        _infl: 5,
        summary: title,
      };
      nodes.push(selfObj);
      worldNodeList.push(selfObj);
    }

    const seenPair = new Set();
    const addEdge = (a, b, label) => {
      if (!a || !b || a === b) return;
      const key = a < b ? `${a}|${b}` : `${b}|${a}`;
      if (seenPair.has(key)) return;
      seenPair.add(key);
      edges.push({ from: a, to: b, label: label || 'influences' });
    };

    rawEdges.forEach((e) => {
      const from = `w:${e.from}`;
      const to = `w:${e.to}`;
      if (hubIds.has(from) && hubIds.has(to)) {
        addEdge(from, to, e.mechanism || e.label || 'influences');
      }
    });

    // Connect any orphan world nodes to the central anchor so nothing floats detached
    worldNodeList.forEach((n) => {
      if (n.id !== anchorId && !edges.some((e) => e.from === n.id || e.to === n.id)) {
        addEdge(n.id, anchorId, 'shapes outcome');
      }
    });

    // If the world backbone is a pure star (almost all edges touch anchorId,
    // leaving outer factors floating like a flat dandelion), add light co-influence
    // bridges among non-anchor factors so the backbone forms a balanced 3D lattice.
    const nonAnchorWorld = worldNodeList.filter((n) => n.id !== anchorId);
    const nonAnchorEdges = edges.filter((e) => e.from !== anchorId && e.to !== anchorId).length;
    if (nonAnchorWorld.length >= 4 && nonAnchorEdges < Math.floor(nonAnchorWorld.length / 2)) {
      for (let i = 0; i < nonAnchorWorld.length; i++) {
        const cur = nonAnchorWorld[i];
        const next = nonAnchorWorld[(i + 1) % nonAnchorWorld.length];
        addEdge(cur.id, next.id, 'co-influences');
      }
    }

    // 2. Participants: use structured record.participants (sandbox/survey/experiment) or LIVE.agents
    const sourceParts = (p.record && Array.isArray(p.record.participants) && p.record.participants.length)
      ? p.record.participants
      : LIVE.agents;
    const totalSimCount = Math.max(
      sourceParts.length,
      +(p.agents?.respondents || 0),
      +(p.decision?.kpis?.population || 0),
      +(p.decision?.overall?.n || 0),
    );

    const findWorldHub = (a) => {
      const byId = a.node_id ? `w:${String(a.node_id).trim()}` : '';
      if (byId && hubIds.has(byId)) return byId;
      const keys = [a.faction, a.department, a.group, a.profession].filter(Boolean);
      for (const raw of keys) {
        const d = String(raw).trim().toLowerCase();
        if (nameToHub.has(d)) return nameToHub.get(d);
        for (const [nm, hid] of nameToHub) {
          if (nm && nm.length >= 2 && (nm.includes(d) || d.includes(nm))) return hid;
        }
      }
      return null;
    };

    // Stratified cap so 1,000-node survey/sandbox runs stay 60fps in WebGL
    const MAX_3D_CROWD = 160;
    const coreParts = [];
    const crowdParts = [];
    sourceParts.forEach((a) => {
      const isCoreP = Boolean(
        a.is_core
        || a.recordProfile?.is_core
        || String(a.type || '').toLowerCase() === 'protagonist'
        || /kol|brand|official|actor/i.test(`${a.type || ''} ${a.faction || ''}`),
      );
      if (isCoreP) coreParts.push(a);
      else crowdParts.push(a);
    });

    let sampledCrowd = crowdParts;
    if (crowdParts.length > MAX_3D_CROWD) {
      const byGrp = new Map();
      crowdParts.forEach((a) => {
        const g = String(a.faction || a.department || a.type || 'Members');
        if (!byGrp.has(g)) byGrp.set(g, []);
        byGrp.get(g).push(a);
      });
      sampledCrowd = [];
      const groupsArr = [...byGrp.values()];
      const perGrp = Math.max(1, Math.floor(MAX_3D_CROWD / Math.max(1, groupsArr.length)));
      groupsArr.forEach((arr) => {
        const step = Math.max(1, Math.floor(arr.length / perGrp));
        for (let i = 0; i < arr.length && sampledCrowd.length < MAX_3D_CROWD; i += step) {
          sampledCrowd.push(arr[i]);
        }
      });
    }

    const clusterHubs = new Map();
    const clusterHubIds = [];
    const ensureClusterHub = (groupName) => {
      const clean = String(groupName || 'Participants').trim();
      const key = clean.toLowerCase();
      if (clusterHubs.has(key)) return clusterHubs.get(key);
      const cid = `c:${clusterHubs.size + 1}`;
      clusterHubs.set(key, cid);
      clusterHubIds.push(cid);
      const cType = tmpl === 'survey' ? 'Segment'
        : tmpl === 'experiment' ? 'Evaluator'
          : tmpl === 'sandbox' ? 'Actor' : 'Group';
      nodes.push({
        id: cid,
        label: clean,
        name: clean,
        type: cType,
        color: PERSONAL_GROUP_COLOR,
        size: 11,
        core: true,
        realEntity: true,
        summary: `${clean} · ${cType} cluster in this simulation`,
      });
      // Anchor to a matching or distributed world factor (not only the center node)
      // so clusters integrate into the world backbone instead of dangling on long strings.
      const matchedWorld = nonAnchorWorld.length
        ? nonAnchorWorld[(clusterHubIds.length - 1) % nonAnchorWorld.length].id
        : anchorId;
      addEdge(cid, anchorId, tmpl === 'survey' ? 'segment of' : tmpl === 'sandbox' ? 'acts in' : 'participates in');
      if (matchedWorld && matchedWorld !== anchorId) {
        addEdge(cid, matchedWorld, 'influenced by');
      }
      return cid;
    };

    const agentNodeList = [];
    const kolNodeIds = [];
    let labeledCoreCount = 0;
    // Pre-sort coreParts by reach so the few labelled KOL/actor hubs are the top ones
    const sortedShown = [
      ...coreParts.slice(0, 32).sort((a, b) => (+(b.recordProfile?.reach || 0)) - (+(a.recordProfile?.reach || 0))),
      ...sampledCrowd,
    ];

    sortedShown.forEach((a, idx) => {
      const aid = `agent:${a.id ?? idx}`;
      if (nodes.some((n) => n.id === aid)) return;
      const isCoreP = coreParts.includes(a);
      // Avoid creating a duplicate sphere on top of w:self for protagonist, OR
      // duplicating a core strategic actor (e.g. 车企A/B/C) already present as a world node.
      const cleanNameKey = String(a.name || '').trim().toLowerCase();
      const matchedExistingWorldId = (String(a.id) === 'protagonist' && hubIds.has('w:self'))
        ? 'w:self'
        : (isCoreP && cleanNameKey && nameToHub.has(cleanNameKey) ? nameToHub.get(cleanNameKey) : null);
      if (matchedExistingWorldId) {
        const wNode = nodes.find((n) => n.id === matchedExistingWorldId);
        const rp0 = a.recordProfile || {};
        const enrichBits = [
          a.bio || a.persona || '',
          rp0.stance ? `Stance: ${rp0.stance}` : '',
          rp0.reach ? `Reach ${rp0.reach}` : '',
        ].filter(Boolean);
        if (wNode && enrichBits.length) {
          wNode.summary = [enrichBits.join(' · '), wNode.summary].filter(Boolean).join(' · ');
        }
        return;
      }
      const hub = findWorldHub(a) || ensureClusterHub(a.faction || a.department || a.group || a.type || 'Agents');
      const isKolOrActor = isCoreP && (tmpl === 'sandbox' || /kol|brand|actor/i.test(`${a.type || ''} ${a.faction || ''}`));
      // Only label the top 4 KOL/strategic actors at rest so they never pile into
      // an unreadable wall of overlapping green text; all others show on hover.
      const showLabel = isKolOrActor && labeledCoreCount < 4;
      if (showLabel) labeledCoreCount += 1;
      const nodeType = isKolOrActor
        ? (/kol/i.test(`${a.type || ''} ${a.faction || ''}`) ? 'KOL' : 'Actor')
        : (tmpl === 'experiment' ? 'Evaluator' : 'Member');
      const rp = a.recordProfile || {};
      const extraBits = [
        a.faction || a.department || '',
        a.profession && a.profession !== a.faction ? a.profession : '',
        rp.reach ? `Reach ${rp.reach}` : '',
        rp.stance ? `Stance: ${rp.stance}` : '',
        rp.wtp != null ? `WTP ${rp.wtp}` : '',
        a.bio || a.persona || '',
      ].filter(Boolean);
      nodes.push({
        id: aid,
        label: showLabel ? (a.name || '') : '',
        name: a.name || `Agent ${idx + 1}`,
        type: nodeType,
        color: isKolOrActor ? PERSONAL_GROUP_COLOR : MEMBER_COLOR,
        size: isKolOrActor ? 7 : 4,
        core: showLabel,
        showLabel: showLabel ? true : false,
        realEntity: true,
        summary: extraBits.join(' · ') || `${a.name || 'Agent'} · ${nodeType}`,
      });
      addEdge(aid, hub, isKolOrActor ? 'hub in' : 'belongs to');
      if (isKolOrActor) kolNodeIds.push(aid);
      agentNodeList.push({
        id: aid,
        agent: a,
        group: String(a.faction || a.department || hub),
        hub,
        isKol: isKolOrActor,
      });
    });

    // Bridge cluster hubs into a gentle ring and spread KOLs across audience
    // clusters so sandbox/survey populations form ONE cohesive 3D nebula rather
    // than 4 disconnected corner triangles + a crushed KOL blob.
    if (clusterHubIds.length >= 2) {
      for (let i = 0; i < clusterHubIds.length; i++) {
        addEdge(clusterHubIds[i], clusterHubIds[(i + 1) % clusterHubIds.length], 'cross-exposure');
      }
    }
    if (kolNodeIds.length && clusterHubIds.length) {
      kolNodeIds.forEach((kid, idx) => {
        const targetCluster = clusterHubIds[idx % clusterHubIds.length];
        addEdge(kid, targetCluster, 'reaches');
        if (clusterHubIds.length > 2) {
          addEdge(kid, clusterHubIds[(idx + 1) % clusterHubIds.length], 'amplifies');
        }
      });
    }

    // 3. Multi-dimensional affinity weave (mirroring Economic Simulation's
    // 4-layer weave) using organic ring/skip chains instead of deg-12 stars so
    // no random member becomes a giant hub and clusters pull into a 3D sphere.
    const weaveOrganic = (keyFn, relation, maxSpan = 3) => {
      const buckets = new Map();
      agentNodeList.forEach((entry) => {
        const k = keyFn(entry);
        if (!k) return;
        if (!buckets.has(k)) buckets.set(k, []);
        buckets.get(k).push(entry.id);
      });
      for (const ids of buckets.values()) {
        if (ids.length < 2) continue;
        for (let i = 0; i < ids.length; i++) {
          if (i + 1 < ids.length) addEdge(ids[i], ids[i + 1], relation);
          if (maxSpan >= 3 && i + maxSpan < ids.length && i % 2 === 0) {
            addEdge(ids[i], ids[i + maxSpan], relation);
          }
        }
      }
    };

    // Layer A: intra-group organic mesh
    weaveOrganic((e) => e.group, 'same group', 3);
    // Layer B: cross-group shared stance / sentiment / choice / intent
    weaveOrganic((e) => {
      const rp = e.agent.recordProfile || {};
      const st = rp.stance || rp.sentiment || rp.choice || rp.intent || rp.verdict;
      return st ? `stance:${String(st).trim().toLowerCase()}` : '';
    }, 'shared stance', 4);
    // Layer C: cross-group similar profession / profile / WTP tier
    weaveOrganic((e) => {
      const rp = e.agent.recordProfile || {};
      if (e.agent.profession && e.agent.profession !== e.group) return `prof:${e.agent.profession}`;
      if (rp.wtp != null && Number.isFinite(+rp.wtp)) return `wtp:${Math.round(+rp.wtp / 100)}`;
      if (rp.city || rp.tier) return `tier:${rp.city || rp.tier}`;
      return '';
    }, 'similar profile', 5);

    // Layer D: light cross-cluster peer filaments so even sparse-metadata runs
    // knit smoothly across clusters into a spherical constellation like Economic Sim.
    const groupArrays = [];
    const byGrpMap = new Map();
    agentNodeList.forEach((e) => {
      if (e.isKol) return;
      if (!byGrpMap.has(e.group)) byGrpMap.set(e.group, []);
      byGrpMap.get(e.group).push(e.id);
    });
    for (const arr of byGrpMap.values()) groupArrays.push(arr);
    if (groupArrays.length >= 2) {
      for (let g = 0; g < groupArrays.length; g++) {
        const aArr = groupArrays[g];
        const bArr = groupArrays[(g + 1) % groupArrays.length];
        const bridges = Math.min(8, Math.max(2, Math.floor(Math.min(aArr.length, bArr.length) * 0.2)));
        for (let b = 0; b < bridges; b++) {
          const ai = Math.floor((b * aArr.length) / bridges);
          const bi = Math.floor(((b + 0.5) * bArr.length) / bridges) % bArr.length;
          addEdge(aArr[ai], bArr[bi], 'peer network');
        }
      }
    }

    LIVE._personalGraphStats = {
      worldCount: rawNodes.length,
      hubCount: rawNodes.length + clusterHubs.size,
      memberShown: agentNodeList.length,
      memberTotal: totalSimCount,
      template: tmpl,
    };
    return { nodes, edges };
  }

  function buildWorldGraph() {
    if (isPersonal()) return buildPersonalWorldGraph();
    // Real influence graph: #agents-style structure (hubs + agents + affinity
    // edges) with Studio's orange / teal / grey colouring.
    if (LIVE.active && LIVE.world && LIVE.world.nodes.length) {
      const hubIds = new Set(LIVE.world.nodes.map((n) => n.id));
      const nameToHub = new Map();
      LIVE.world.nodes.forEach((n) => {
        nameToHub.set(String(n.label || n.name || '').trim().toLowerCase(), n.id);
      });
      const findHub = (dept) => {
        const d = String(dept || '').trim().toLowerCase();
        if (!d) return null;
        if (nameToHub.has(d)) return nameToHub.get(d);
        for (const [nm, hub] of nameToHub) {
          if (nm && (nm.includes(d) || d.includes(nm))) return hub;
        }
        return null;
      };

      const nodes = LIVE.world.nodes.map((n) => {
        const auth = +n.authority || 0;
        const kind = n.kind || '';
        const isCore = auth >= 4 || String(kind).toLowerCase() === 'institution';
        return {
          id: n.id,
          label: n.label || n.name || n.id,
          type: worldKindType(kind),
          color: worldKindColor(kind),
          size: isCore ? 12 + Math.min(6, auth) : 7 + Math.min(4, auth),
          core: isCore,
          summary: n.summary || '',
        };
      });
      const edges = LIVE.world.edges.map((e) => ({
        from: e.from, to: e.to, label: e.label || 'influences',
      }));

      const agentIds = [];
      LIVE.agents.forEach((a) => {
        const byId = a.node_id ? `w:${a.node_id}` : null;
        const hub = (byId && hubIds.has(byId)) ? byId : findHub(a.department || a.institution || a.faction);
        const aid = `agent:${a.id}`;
        agentIds.push({ id: aid, agent: a, hub });
        nodes.push({
          id: aid,
          label: '',
          name: a.name || '',
          type: 'Member',
          color: MEMBER_COLOR,
          size: 4,
          summary: [a.name, a.profession, a.country, a.bio].filter(Boolean).join(' · '),
        });
        if (hub) edges.push({ from: aid, to: hub, label: 'belongs to' });
      });

      // Affinity weave (same idea as #agents): shared type/profession/country
      // edges open the hollow hub-spoke into a real network.
      const seenPair = new Set();
      const addEdge = (a, b, relation) => {
        if (!a || !b || a === b) return;
        const key = a < b ? `${a}|${b}` : `${b}|${a}`;
        if (seenPair.has(key)) return;
        seenPair.add(key);
        edges.push({ from: a, to: b, label: relation });
      };
      edges.forEach((e) => {
        const key = e.from < e.to ? `${e.from}|${e.to}` : `${e.to}|${e.from}`;
        seenPair.add(key);
      });
      const CHUNK = 12;
      const weaveByKey = (keyFn, relation) => {
        const groups = new Map();
        agentIds.forEach(({ id, agent }) => {
          const k = keyFn(agent);
          if (!k) return;
          if (!groups.has(k)) groups.set(k, []);
          groups.get(k).push(id);
        });
        for (const members of groups.values()) {
          if (members.length < 2) continue;
          const subHubs = [];
          for (let i = 0; i < members.length; i += CHUNK) {
            const chunk = members.slice(i, i + CHUNK);
            subHubs.push(chunk[0]);
            for (let j = 1; j < chunk.length; j++) addEdge(chunk[0], chunk[j], relation);
          }
          for (let i = 1; i < subHubs.length; i++) addEdge(subHubs[i - 1], subHubs[i], relation);
        }
      };
      weaveByKey((a) => (a.department || a.faction) ? `dept:${a.department || a.faction}` : '', 'same department');
      weaveByKey((a) => (a.type && a.type !== 'Agent') ? `type:${a.type}` : '', 'same type');
      weaveByKey((a) => a.profession ? `prof:${a.profession}` : '', 'same profession');
      weaveByKey((a) => a.country ? `country:${a.country}` : '', 'same country');

      return { nodes, edges };
    }
    const level = worldLevel();
    const nodes = [], edges = [];
    if (level < 1) return { nodes, edges };
    const orgIdxs = [];
    state.decisionCore.forEach((c, i) => {
      if (!(c.name || '').trim()) return;
      orgIdxs.push(i);
      nodes.push({ id: `org:${i}`, label: c.name.trim(), type: 'CoreOrg', color: ORG_PALETTE[i % ORG_PALETTE.length], size: 16 });
    });
    // Wire the core orgs into a ring so they read as one cohesive "core team".
    for (let k = 1; k < orgIdxs.length; k++) edges.push({ from: `org:${orgIdxs[k - 1]}`, to: `org:${orgIdxs[k]}` });
    if (orgIdxs.length > 2) edges.push({ from: `org:${orgIdxs[orgIdxs.length - 1]}`, to: `org:${orgIdxs[0]}` });
    if (level >= 2) {
      const fallback = orgIdxs.length ? orgIdxs[0] : null;
      state.axes.forEach((a, gi) => {
        if (!(a.short || '').trim()) return;
        const oi = orgIdxById(a.by);
        const parent = oi >= 0 ? oi : fallback;
        const color = parent != null ? ORG_PALETTE[parent % ORG_PALETTE.length] : MEMBER_COLOR;
        const gid = `grp:${gi}`;
        nodes.push({ id: gid, label: a.short.trim(), type: 'Group', color, size: 11 });
        if (parent != null) edges.push({ from: `org:${parent}`, to: gid });
        if (level >= 3) {
          const n = 6 + (gi % 3) * 2; // 6–10 member spokes per group
          for (let m = 0; m < n; m++) {
            const mid = `${gid}:m${m}`;
            nodes.push({ id: mid, label: '', type: 'Member', color: MEMBER_COLOR, size: 5 });
            edges.push({ from: gid, to: mid });
          }
        }
      });
    }
    return { nodes, edges };
  }
  function worldOverlayHtml() {
    if (isPersonal()) {
      const p = LIVE.personal || {};
      const st = LIVE._personalGraphStats;
      if (!personalWorldHasData()) return `<p>Mapping the decision world…</p>`;
      const worldN = st ? st.worldCount : ((p.world?.nodes || []).length);
      const fallbackTot = Math.max(
        LIVE.agents.length,
        Array.isArray(p.record?.participants) ? p.record.participants.length : 0,
        +(p.agents?.respondents || 0),
        +(p.decision?.kpis?.population || 0),
        +(p.decision?.overall?.n || 0),
      );
      const tot = st ? st.memberTotal : fallbackTot;
      const shown = st ? st.memberShown : Math.min(fallbackTot, 160);
      const tmpl = st?.template || personalRunPresentation(p).template || 'generic';
      const prefix = tmpl === 'sandbox' ? 'Sandbox network'
        : tmpl === 'survey' ? 'Survey panel'
          : tmpl === 'experiment' ? 'Experiment world'
            : 'Decision world';
      const popTxt = tot > shown && shown > 0
        ? `${tot.toLocaleString()} simulated (${shown} shown in 3D)`
        : `${tot.toLocaleString()} agents`;
      return `<p>${prefix} · ${worldN} factors · ${popTxt}</p>`;
    }
    const orgs = state.decisionCore.filter((c) => (c.name || '').trim()).length;
    const groups = state.axes.filter((a) => (a.short || '').trim()).length;
    if (state.simStarted && state.stageIdx < 3) {
      // Once the real world model has landed, say so — "Forming…" lingering
      // over a fully built graph read as a stall.
      return (LIVE.active && LIVE.world)
        ? `<p>World model live · ${LIVE.world.nodes.length} nodes · ${LIVE.agents.length} agents joined</p>`
        : `<p>Forming the world model…</p>`;
    }
    const lvl = worldLevel();
    if (lvl <= 1) return `<p>${orgs} core organizations · who drives the outcome</p>`;
    if (lvl === 2) return `<p>${orgs} core orgs → ${groups} stakeholder groups · grouped under the org that influences them</p>`;
    return `<p>World model · ${orgs} orgs · ${groups} groups · ${agentTotalNow()} agents</p>`;
  }
  function worldLegendHtml() {
    if (isPersonal()) {
      return `
        <span><i style="background:${PERSONAL_CORE_COLOR}"></i>Core factor</span>
        <span><i style="background:${PERSONAL_GROUP_COLOR}"></i>People &amp; groups</span>
        <span><i style="background:${MEMBER_COLOR}"></i>Agents</span>`;
    }
    return `
      <span><i style="background:${ORG_PALETTE[0]}"></i>Core org</span>
      <span><i style="background:${ORG_PALETTE[1]}"></i>Stakeholder group</span>
      <span><i style="background:${MEMBER_COLOR}"></i>Member</span>`;
  }
  // Refresh the mounted world graph in place (incremental add/remove) — used
  // on step change and on edits, so the panel never fully re-mounts/regrows.
  function refreshWorld() {
    if (!kgHandle) return;
    try { kgHandle.rebuild(); } catch (_) { /* noop */ }
    const box = work.querySelector(`.${NS}-kg-overlay`);
    if (box) box.innerHTML = worldOverlayHtml();
  }

  function kgPanelHtml() {
    return `
      <div class="${NS}-kg">
        <div class="${NS}-kg-canvas" id="${NS}-kg-canvas"></div>
        <div class="${NS}-kg-overlay">${worldOverlayHtml()}</div>
        <div class="${NS}-kg-legend">${worldLegendHtml()}</div>
      </div>`;
  }

  function renderKGWork() {
    // Live run, world model not built yet: keep the "Forming the world
    // model…" ambience instead of the synthetic org/group/member preview.
    // Rendering fabricated structure (and its ~40-per-group member dots)
    // for the minutes before world_built lands read as real data that then
    // "mysteriously" got replaced — the swap confused more than it helped.
    // Mock walkthroughs (no live run) keep the synthetic preview.
    const hasRealWorld = isPersonal()
      ? personalWorldHasData()
      : Boolean(LIVE.world && LIVE.world.nodes.length);
    if (liveOn() && state.phase === 'simulating' && !hasRealWorld) {
      teardownKG();
      work.innerHTML = workHeaderHtml() + `
        <div class="${NS}-kg">
          <div class="${NS}-kg-canvas" id="${NS}-kg-canvas"></div>
          <div class="${NS}-kg-overlay">${worldOverlayHtml()}</div>
        </div>`;
      wireProgress();
      wireTabs();
      mountAmbience(isPersonal() ? 'Mapping the decision world' : 'Forming the world model');
      return;
    }
    work.innerHTML = workHeaderHtml() + kgPanelHtml();
    wireProgress();
    wireTabs();
    mountKG();
  }

  // Flip the graph overlay to its current label in place (world construction
  // finishing, or a setup step advancing while the graph tab is open).
  function refreshKgOverlay() {
    const box = work.querySelector(`.${NS}-kg-overlay`);
    if (box) box.innerHTML = worldOverlayHtml();
  }

  let kgToken = 0;
  async function mountKG() {
    const target = work.querySelector(`#${NS}-kg-canvas`);
    if (!target) return;
    // Re-entrancy guard (mirrors mountAmbience's sparklesToken): mountKG awaits
    // two dynamic imports, so rapid tab switches (graph→other→graph) can run two
    // mounts concurrently — the first's teardown runs while kgHandle is still
    // null, then both create a renderer and the 2nd overwrites kgHandle, leaking
    // the 1st's WebGL context + rAF loop.
    // IMPORTANT: tear down the existing graph FIRST, THEN take this mount's token
    // — teardownKG must NOT touch kgToken, or this mount would invalidate its own
    // token before the await and never render.
    teardownKG();                          // never stack two graph instances
    const token = ++kgToken;
    const [{ mount3DGraph }, { createAgentModal }] = await Promise.all([
      import('./kg-3d.js'),
      import('../components/agent-modal.js'),
    ]);
    const stillHere = work.querySelector(`#${NS}-kg-canvas`);
    // A newer mountKG started (or the canvas is gone) while we awaited imports —
    // abandon this one so it can't create an orphan renderer.
    if (token !== kgToken || !stillHere) return;
    if (!kgModal) kgModal = createAgentModal();
    kgHandle = mount3DGraph(stillHere, kgModal, () => buildWorldGraph(), { theme: 'sim', background: KG_BG });
    kgHandle.grow({ totalDurationMs: state.simStarted ? KG_PHASE_MS * 0.8 : 1500 });
    // grow() calls buildWorldGraph() synchronously before rAF, so refreshKgOverlay()
    // immediately picks up LIVE._personalGraphStats on the very first open.
    refreshKgOverlay();
  }

  function teardownKG() {
    // Bump the token so any mountKG still awaiting its imports abandons itself
    // (prevents an in-flight mount from creating an orphan renderer after we
    // tore down). mountKG takes its own token AFTER calling this, so it is not
    // self-invalidated.
    kgToken++;
    if (kgHandle) { try { kgHandle.destroy(); } catch { /* noop */ } kgHandle = null; }
  }

  // ── "Building LokaWorld" sparkles ambience ─────────────────────────────
  // The simulation screen's planning-wait effect (components/sparkles.js),
  // reused for the analyzing wait and Step 1 — phases where the world graph
  // has no real structure to show yet. Token-guarded: a re-render that
  // supersedes a mount in flight wins, the stale mount self-destroys.
  let sparklesHandle = null;
  let sparklesToken = 0;
  async function mountAmbience(subtitle) {
    const token = ++sparklesToken;
    if (!work.querySelector(`#${NS}-kg-canvas`)) return;
    try {
      const { mountSparkles } = await import('../components/sparkles.js');
      const target = work.querySelector(`#${NS}-kg-canvas`);
      if (token !== sparklesToken || !target) return;
      const handle = await mountSparkles(target, {
        color: '#E7C878', density: 200, speed: 3,
        title: 'Building LokaWorld', subtitle,
      });
      if (token !== sparklesToken || !work.contains(handle.el)) { handle.destroy(); return; }
      sparklesHandle = handle;
    } catch (e) {
      console.debug('[studio] sparkles ambience skipped:', e && e.message);
    }
  }
  function teardownSparkles() {
    sparklesToken++;                    // invalidate any mount in flight
    if (sparklesHandle) { try { sparklesHandle.destroy(); } catch { /* noop */ } sparklesHandle = null; }
  }

  // ── READ-ONLY real backend data (Causal Graph + Report tabs) ──────────
  // Resolve a project id from the hash (#studio?project=<id>) or the newest
  // completed project, fetch its bundle, and adapt the real graph + report.
  function studioProjectId() {
    // A project minted by THIS session's live run wins over the URL param.
    if (LIVE.projectId) return LIVE.projectId;
    const m = (window.location.hash || '').match(/project=([^&]+)/);
    const raw = (m && m[1]) || _bootProjectId;
    return raw ? decodeURIComponent(raw) : null;
  }

  function adaptRealGraph(graphData) {
    const rawNodes = (graphData && graphData.nodes) || [];
    const rawEdges = (graphData && graphData.edges) || [];
    if (!rawNodes.length) return null;
    const nodes = rawNodes.map((n, i) => ({
      id: n.id || n.uuid || `n${i}`,
      label: n.name || n.label || n.id || `Node ${i}`,
      type: (Array.isArray(n.labels) && n.labels[0]) || n.type || 'Entity',
      size: 8 + ((i * 7) % 5) * 2,
    }));
    const ids = new Set(nodes.map((n) => n.id));
    const edges = rawEdges
      .map((e) => ({ from: e.from || e.source, to: e.to || e.target, label: e.label || e.relation || '' }))
      .filter((e) => ids.has(e.from) && ids.has(e.to));
    return { nodes, edges };
  }

  // Adopt one project bundle into the read-only real-data slots. Shared by
  // the passive enrichment path (loadRealData) and session restore.
  function applyBundle(bundle, pid) {
    const graph = adaptRealGraph(bundle && bundle.agents && bundle.agents.graphData);
    const report = adaptReportForFrontend(bundle);
    const hasReport = report && Array.isArray(report.sections) && report.sections.length > 0;
    // When realProjectId changes, EVERY real-data slot must be reset together.
    // Previously realProjectId was set unconditionally while realReport/Graph/
    // Analytics were only overwritten when present — so opening project B with
    // a graph but no report yet would keep project A's report body stamped
    // under B's id. Clear a slot the new bundle doesn't fill.
    const switchingProject = state.realProjectId !== pid;
    state.realProjectId = pid;
    // The observatory trace is per-run, so it belongs in this reset too.
    if (switchingProject) resetObservatory();
    if (graph) state.realGraph = graph;
    else if (switchingProject) state.realGraph = null;
    if (hasReport) state.realReport = report;
    else if (switchingProject) state.realReport = null;
    // Charts payload for the report's [[chart:*]] placeholders (same
    // analytics object the #report page hydrates from).
    if (bundle && bundle.analytics) state.realAnalytics = bundle.analytics;
    else if (switchingProject) state.realAnalytics = null;
    return { graph, hasReport };
  }

  function applySavedPersonalRun(decision) {
    const saved = personalFromBundle(decision);
    const live = LIVE.personal;
    LIVE.personal = {
      ...saved,
      card: saved.card ?? live.card,
      world: saved.world ?? live.world,
      assumptions: saved.assumptions ?? live.assumptions,
      decision: saved.decision ?? live.decision,
      agents: { ...live.agents, ...saved.agents },
      report: state.realReport ? { title: state.realReport.title, summary: state.realReport.subtitle } : live.report,
    };
    if (LIVE.personal.card) {
      state.personal = normalizeCard(JSON.parse(JSON.stringify(LIVE.personal.card)));
      state.personalLastRun = {
        scenario: state.scenario || LIVE.personal.card.summary || '',
        card: JSON.parse(JSON.stringify(state.personal)),
      };
    }
    const ag = decision?.agents;
    if (!ag || personalRunPresentation(LIVE.personal).record) return;
    if (Array.isArray(ag.roster)) {
      LIVE.agents = ag.roster.map((r) => ({ ...mapAgentEvent(r), is_core: !!r.is_core }));
      LIVE.agentTotal = LIVE.agents.length;
      _population = null;
    }
    LIVE.totalRounds = ag.config?.rounds ?? LIVE.totalRounds;
    if (Array.isArray(ag.actions)) rebuildRoundsFromActions(ag.actions);
  }

  // ── Session restore ─────────────────────────────────────────────────────
  // Opening #studio?project=<id> for a FINISHED project rebuilds the whole
  // session as a saved record: the archived run timeline replays through the
  // SAME event consumer the live run uses (instant, no pacing), then the
  // completion chain drops the summary + report card. Old projects without a
  // run_id degrade to the read-only tabs (previous behaviour).
  async function restoreSession(pid, opts = {}) {
    // Switching to a saved session — bump the token and capture it, so a
    // slower restore the user navigated away from can't write its bundle /
    // replayed timeline / summary into whatever session is now on screen.
    const tok = newSession();
    // Drop the outgoing session's setup wizard NOW, not after the bundle
    // lands. The clear used to sit past the `await` (line ~5700), so the two
    // failure exits below — null bundle and the catch, both of which bail to
    // loadRealData() — left the wizard in the ask slot with its scrim still
    // dimming the whole shell. Clearing on commit covers every exit by
    // construction, and the load overlay hides the empty slot meanwhile.
    if (askSlot) askSlot.innerHTML = '';
    // Loading overlay (the LOADING letters loader) over the CONTENT area —
    // chat + workbench — while the saved run's APIs load (bundle + timeline
    // + discussion take a few seconds). The nav rail stays visible and
    // usable. Removed when data lands, success or failure.
    const loadOverlay = document.createElement('div');
    loadOverlay.className = `${NS}-load-overlay`;
    loadOverlay.innerHTML = LOADER_HTML;
    (el.querySelector(`.${NS}-body`) || el).appendChild(loadOverlay);
    try {
      const bundle = await fetchProjectData(pid);
      // User navigated to another session while the bundle loaded — abandon
      // this restore so it can't overwrite the current session's state/DOM.
      if (!sessionAlive(tok)) return;
      if (!bundle) { loadRealData(); return; }
      applyBundle(bundle, pid);
      resetLive();
      LIVE.active = true;
      LIVE.stopped = true;          // record mode — no pollers
      LIVE.projectId = pid;
      state.activeSession = pid;    // highlight this project in Recents
      renderRecents();
      state.scenario = bundle.requirement || '';
      // Apply the run's REAL configuration (persisted DAG via the bundle) so
      // the Config tab shows what the run actually used, not fresh defaults.
      const rc = bundle.config || {};
      if (rc.max_rounds) state.config.rounds = +rc.max_rounds;
      if (rc.agent_count) state.config.agents = +rc.agent_count;
      if (rc.time_horizon) state.config.horizon = rc.time_horizon;
      if (rc.confidence_level) state.config.confidence = +rc.confidence_level;
      if (rc.scenario_mode) state.config.mode = rc.scenario_mode;
      if (Array.isArray(rc.economic_models) && rc.economic_models.length) state.config.models = rc.economic_models.slice();
      if (Array.isArray(rc.analysis_focus) && rc.analysis_focus.length) state.analysisFocus = rc.analysis_focus.slice();
      if (rc.audience) {
        state.role = rc.audience === 'organization' ? 'organization' : 'individual';
        state.lens = state.role === 'organization' ? 'policymaker' : 'investor';
      }
      // The saved run decides the mode, not whatever the shell was last on.
      setSimKind(rc.sim_kind === 'personal' ? 'personal' : 'economic');
      if (isPersonal()) {
        applySavedPersonalRun(bundle.decision);
        state.ready = true;
        state.simStarted = true;
        state.phase = 'report';
        state.tab = 'report';
        state.reportOpened = true;
        state.stageIdx = STAGES.length;
        thread.innerHTML = '';
        askSlot.innerHTML = '';
        input.value = '';
        input.style.height = 'auto';
        const { name } = personalRunPresentation(LIVE.personal);
        bubble('sys', `Restored this ${_esc(name.toLowerCase())} and its saved results.`);
        if (state.scenario) bubble('user', _esc(state.scenario));
        finishPersonalConversation();
        await replayChatHistory(pid);
        if (!sessionAlive(tok)) return;
        el.classList.remove(`${NS}-running`);
        input.disabled = false;
        sendBtn.disabled = false;
        renderWork();
        updateProgressHeader();
        return;
      }
      state.ready = true;
      state.simStarted = true;
      state.phase = 'report';
      // Owner restore lands on Discussion; a shared report link lands on the
      // Report tab (opts.landingTab). Both keep every other tab available.
      state.tab = opts.landingTab || 'record';
      // The report exists in a restored session — its tab is immediately
      // available (the open-from-card gate is for fresh completions).
      state.reportOpened = true;
      // Rebuild the conversation as a record.
      thread.innerHTML = '';
      askSlot.innerHTML = '';
      // start() prefills the composer with the demo topic for fresh
      // sessions — a restored record must not carry it.
      input.value = '';
      input.style.height = 'auto';
      el.classList.remove(`${NS}-running`);
      bubble('sys', 'Restored this analysis — everything below is the saved record of the run.');
      if (state.scenario) bubble('user', _esc(state.scenario));
      // Rebuild the intake answers as record bubbles (mirrors the original
      // flow: who's asking, then the analysis-focus picks).
      if (state.role) bubble('user', state.role === 'organization' ? 'An organization' : 'An individual');
      if (state.analysisFocus.length) {
        bubble('user', _esc(state.analysisFocus.map((f) => FOCUS_LABELS[f] || f).join(', ')));
      }
      // Cards first so replayed events have DOM targets to stream into.
      // Step 1/2 record cards were MISSING from restored sessions entirely —
      // the replayed topic_classified / axis_expanded events carry the run's
      // confirmed structure but their refreshes are guarded on the cards
      // existing. Clear the mock structure start() seeded first, so legacy
      // runs without those events show an honest empty card, never Fed demo
      // orgs posing as this run's decision core.
      state.decisionCore = [];
      state.axes = [];
      recordGroupsCard();
      recordDimsCard();
      procCard2El = newProcCard(3);
      procCard3El = newProcCard(4);
      if (bundle.run_id) {
        try {
          const tl = await fetchRunTimeline(bundle.run_id, 0);
          ((tl && tl.events) || []).forEach((ev) => {
            try { consumeRunEvent(ev); } catch (_) { /* skip malformed */ }
          });
        } catch (e) {
          console.debug('[studio] timeline replay skipped:', e && e.message);
        }
      }
      // Real discussion threads override the crude event-derived rounds.
      await loadRealDiscussion(pid);
      if (!sessionAlive(tok)) return;   // navigated away during discussion load
      // Close out the beats and land on the finished state.
      populateDoneLive();
      runSimDoneLive();
      state.stageIdx = STAGES.length;
      // Final pass on the Step 1/2 record cards: header ✓ + settled footer
      // (mid-replay refreshes may have left an in-progress state).
      try { recordGroupsCard(); recordDimsCard(); } catch (_) { /* cosmetic */ }
      refreshProc2();
      refreshProc3();
      refreshProc4();   // flip the Distill card to done (hides the 0% bar)
      bubble('sys', `Ran <strong>${agentTotalNow()} agents</strong> across ${totalRoundsNow()} rounds. Read their debates in the <strong>Discussion</strong> tab, or open the report from the card below.`);
      recordReport();
      await replayChatHistory(pid);   // saved Ask-the-model Q&A, if any
      if (!sessionAlive(tok)) return;   // navigated away during chat replay
      // Land in the interactive report state with the composer USABLE. The
      // restore path runs after start(), which may have left the input
      // disabled from the prior session (intake in flight, an askModel that
      // threw, or onScenarioText's disable) — and nothing here re-enables it,
      // so the "Ask, adjust, or inject an event…" box was dead on a restored
      // report. It's the Ask-the-model entry now, so force it back on.
      el.classList.remove(`${NS}-running`);   // CSS also hides the composer while .st-running is set
      input.disabled = false;
      sendBtn.disabled = false;
      renderWork();
      updateProgressHeader();
    } catch (e) {
      console.warn('[studio] session restore failed, falling back to read-only:', e);
      loadRealData();
    } finally {
      loadOverlay.remove();
    }
  }

  // ── In-flight reattach (A8) ─────────────────────────────────────────────
  // Entering plain #studio while one of the user's runs is still executing
  // (e.g. after a mid-run refresh) rebuilds the live session: the dashboard's
  // active bucket supplies run_id + scenario, and pollLiveTimeline's
  // cursor-0 start naturally replays everything so far before following the
  // live tail — the beats, cards and pollers resume exactly like an
  // uninterrupted session.
  async function reattachLiveRun() {
    // Capture the token BEFORE the dashboard/status awaits (start() below will
    // bump it for the rebuilt session). If the user navigates to a different
    // session while these awaits are in flight, bail instead of yanking them
    // into the reattached run.
    const tok = sessionToken;
    try {
      const { authFetchJson } = await import('../lib/api.js');
      const dash = await authFetchJson('/api/dashboard');
      if (!sessionAlive(tok)) return false;
      const active = (dash && dash.data && dash.data.active) || [];
      const run = active.find((p) => p && p.run_id);
      if (!run) return false;
      // The dashboard's active bucket can contain ZOMBIES (rows stuck at
      // 'running' after a backend crash) — verify against the live status
      // endpoint before rebuilding a whole session around a ghost.
      try {
        const st = await authFetchJson(`/api/workflow/run/${encodeURIComponent(run.run_id)}/status`);
        if (!sessionAlive(tok)) return false;
        const s = st && st.data && st.data.status;
        if (s !== 'running') return false;
      } catch (_) { return false; }
      // A run IS executing → swap from the home landing to the work view
      // before rebuilding the live session (start() resets the session shell
      // exactly like the scenario entry path does).
      goWork();
      start();
      // Assume economic until the replay says otherwise — the first
      // personal_profile event flips a personal run (see consumeRunEvent).
      setSimKind('economic');
      resetLive();
      LIVE.active = true;
      LIVE.runId = run.run_id;
      LIVE.totalRounds = state.config.rounds;
      state.scenario = run.scenario || run.title || '';
      state.ready = true;
      state.simStarted = true;
      state.phase = 'simulating';
      state.tab = 'observatory';   // same reason as the fresh-run path above
      state.stageIdx = 0;
      thread.innerHTML = '';
      askSlot.innerHTML = '';
      input.value = '';           // drop the demo prefill — this is a real run
      input.style.height = 'auto';
      el.classList.add(`${NS}-running`);
      bubble('sys', 'Reattached to your running analysis — catching up on what has happened so far…');
      upsertLiveRecent();   // the in-flight run shows in the nav rail too
      if (state.scenario) bubble('user', _esc(state.scenario));
      // Step 1/2 record cards must exist BEFORE the timeline replay — the
      // structure/axis events only REFRESH existing cards (same fix as
      // restoreSession's; without this, switching away and back mid-run
      // dropped both cards). Clear the mock structure start() seeded so the
      // replayed events fill in THIS run's real orgs/dimensions.
      state.decisionCore = [];
      state.axes = [];
      recordGroupsCard();
      recordDimsCard();
      // Do NOT pre-create the Populate card here. Creating procCard2El up front
      // made `handedOver` true immediately (recordDimsCard), so Step 2 flipped
      // to its done "now generating personas" footer and Step 3 appeared even
      // while the backend was still doing stakeholder expansion. Let the
      // replayed `node_started` (profile/populate) event create it at the right
      // moment — it always precedes that node's agent_spawned events in the
      // cursor-0 replay, so no agent card is lost. Distill/rounds cards are
      // likewise created by their own replayed completion handlers.
      renderWork();
      updateProgressHeader();
      pollLiveTimeline();
      watchLiveStatus();
      return true;
    } catch (e) {
      console.debug('[studio] live reattach skipped:', e && e.message);
      return false;
    }
  }

  async function loadRealData() {
    const tok = sessionToken;   // best-effort enrichment — don't apply to a session the user left
    try {
      let pid = studioProjectId();
      let listErr = null;
      if (!pid) {
        // Distinguish a genuine empty list from a backend failure. A blanket
        // catch(()=>[]) used to collapse 401/403/429/500 into "no projects" —
        // an expired session would then silently show mock data as if real.
        let projects = [];
        try {
          projects = await fetchProjectsCached();
        } catch (e) {
          listErr = e;
          // Surface an expired session so the app can prompt re-login rather
          // than pretending the user has no projects.
          if (e && (e.status === 401 || /\b401\b/.test(String(e.message)))) {
            try { window.dispatchEvent(new CustomEvent('loka:auth-expired')); } catch (_) {}
          }
          console.debug('[studio] project list failed (not treated as empty):', e && e.message);
        }
        // Prefer a project that actually finished a report; else newest completed; else newest.
        const pick = (projects || []).find((p) => p.has_report)
          || (projects || []).find((p) => (p.status || '').toLowerCase() === 'completed')
          || (projects || [])[0];
        pid = pick && (pick.project_id || pick.id || pick.run_id);
      }
      // Dev-only last resort: the anonymous local session has an empty project
      // list, so fall back to the newest on-disk run so localhost demos still
      // show the REAL causal graph. Only when the list genuinely came back
      // EMPTY (not on a backend error — that would mask a real failure with a
      // stale demo id). Harmless in prod (id won't exist → mock).
      if (!pid && !listErr && /^(localhost|127\.0\.0\.1)$/.test(window.location.hostname)) {
        pid = DEV_FALLBACK_PROJECT;
      }
      if (!pid) return; // nothing to load — tabs stay on mock
      const bundle = await fetchProjectData(pid);
      if (!sessionAlive(tok)) return;   // navigated to another session while loading
      const { graph, hasReport } = applyBundle(bundle, pid);
      // Finalize with the same saved data as a restored or shared run.
      if (LIVE.projectId === pid && LIVE.stopped && bundle?.decision
        && (isPersonal() || bundle.config?.sim_kind === 'personal')) {
        adoptPersonalMode();
        applySavedPersonalRun(bundle.decision);
        const summary = thread.querySelector(`.${NS}-personal-completion .${NS}-txt`);
        if (summary) summary.innerHTML = personalCompletionHtml();
        const card = thread.querySelector(`.${NS}-rcard.is-active`);
        if (card) {
          card.querySelector(`.${NS}-rcard-sub`).textContent = personalReportStats();
          if (state.realReport?.title) card.querySelector(`.${NS}-rcard-title`).textContent = state.realReport.title;
        }
        if (state.simStarted) renderWork();
        return;
      }
      // Re-render the currently-open output tab if it now has real data.
      if (state.simStarted && ((state.tab === 'graph' && graph) || (state.tab === 'report' && hasReport))) {
        renderWork();
      }
    } catch (e) {
      // Read-only enrichment is best-effort — never break the demo.
      console.debug('[studio] real data load skipped:', e && e.message);
    }
  }

  // Shared organization view — soft icon cards in two sections (core orgs, then
  // every stakeholder group tagged with the core org it belongs to). Reused by
  // the Population tab and the Step-2 summary card so both read identically.
  function orgCounts() {
    return {
      coreCount: state.decisionCore.filter((c) => (c.name || '').trim()).length,
      groupCount: state.axes.filter((a) => (a.short || '').trim()).length,
    };
  }
  // Stakeholder groups minus the ones that merely repeat a core-org name — the
  // backend sometimes emits an org as one of its own groups, which renders as a
  // confusing duplicate ("财政部" listed under both core orgs AND groups).
  // Display-only: never mutates state.axes (the run still uses the full set).
  function distinctGroupList() {
    const coreNames = new Set(
      state.decisionCore.map((c) => (c.name || '').trim().toLowerCase()).filter(Boolean));
    return state.axes
      .map((a) => ({ a, oi: orgIdxById(a.by) }))
      .filter(({ a }) => (a.short || '').trim())
      .filter(({ a }) => !coreNames.has((a.short || '').trim().toLowerCase()));
  }
  function orgSectionsHtml() {
    const coreList = state.decisionCore
      .map((c, i) => ({ c, i })).filter(({ c }) => (c.name || '').trim());
    const groupList = distinctGroupList();
    // Core-org tiles show the real AGENT count (LIVE.agents grouped by
    // department; null → loading spinner, never a fabricated number). The demo
    // keeps its plausible mock estimate. Stakeholder GROUPS don't hold agents
    // themselves, so their tiles show no count (name + parent only).
    // Spinner only WHILE agents are still being generated. Once populate is
    // done, a still-null count means no agent maps to this node (e.g. a
    // population-angle topic whose tiles are demographic segments, while agents
    // are keyed by institution) — hide the count rather than spin forever.
    const popIdx = STAGES.findIndex((s) => s.slug === 'populate');
    const genDone = !liveOn() || state.phase === 'report' || (popIdx >= 0 && state.stageIdx > popIdx);
    // Compact chart node used at both levels (org + group).
    // `plain` = a neutral grey card (no palette colour) for ecosystem-wide
    // stakeholder groups. `desc` (org mandate / group description) becomes a
    // hover tooltip — same explanation the intake shows in Step 1.
    const nodeHtml = (name, color, core, plain = false, desc = '') => {
      const count = liveOn() ? liveOrgCount(name) : orgAgentCount(name, core);
      const hideCount = liveOn() && count == null && genDone;
      const countHtml = hideCount ? ''
        : (count == null
          ? `<span class="${NS}-node-n"><span class="${NS}-spin" aria-hidden="true"></span>agents</span>`
          : `<span class="${NS}-node-n">${count} agents</span>`);
      const tip = String(desc || '').trim();
      const cls = `${NS}-node${core ? ' is-core' : ''}${plain ? ` ${NS}-node--plain` : ''}${tip ? ` ${NS}-node--tip` : ''}`;
      return `<div class="${cls}" style="--c:${color}"${tip ? ` data-tip="${_esc(tip)}" tabindex="0"` : ''}>
          <span class="${NS}-node-ic">${orgIconSvg(name)}</span>
          <span class="${NS}-node-name" title="${_esc(name)}">${_esc(name)}</span>
          ${countHtml}
        </div>`;
    };
    // Classic top-down org chart: each core org is a small tree (org node on top,
    // a connector down to its group nodes in a row) built as nested <ul>/<li> so
    // the connector lines come from CSS. Trees flow and wrap. Groups with no
    // parent org render as a compact grid below.
    // Node-columns per row: keep each row's total tree width at/under this.
    const ROW_BUDGET = 6;
    const used = new Set();
    const treeData = coreList.map(({ c, i }) => {
      const color = ORG_PALETTE[i % ORG_PALETTE.length];
      const kids = groupList.filter(({ a }) => a.by === c.id);
      kids.forEach(({ a }) => used.add(a));
      const kidLis = kids.map(({ a }) => `<li>${nodeHtml(a.short, color, false, false, a.desc)}</li>`).join('');
      // Span = the tree's real width in node-columns (≈ child count, min 1).
      const span = Math.min(ROW_BUDGET, Math.max(1, kids.length));
      return { span, html: `<ul class="${NS}-org"><li>${nodeHtml(c.name, color, true, false, c.role)}${kids.length ? `<ul>${kidLis}</ul>` : ''}</li></ul>` };
    });
    // Ecosystem-wide stakeholder groups have no parent core org — fold them
    // into the SAME map as standalone nodes, but render them as neutral GREY
    // cards (no palette colour) so they're clearly not core organizations.
    const orphans = groupList.filter(({ a }) => !used.has(a));
    orphans.forEach(({ a }) => {
      treeData.push({ span: 1, html: `<ul class="${NS}-org"><li>${nodeHtml(a.short, MEMBER_COLOR, false, true, a.desc)}</li></ul>` });
    });
    // First-fit packing: place each tree in the FIRST row that still has room,
    // so a later NARROW tree backfills an earlier row's leftover space instead
    // of stranding it as an empty gap (plain greedy only ever appends to the
    // current row). Keeps rows tightly filled; a divider sits between rows.
    const rows = [];
    treeData.forEach((t) => {
      let row = rows.find((r) => r.span + t.span <= ROW_BUDGET);
      if (!row) { row = { span: 0, items: [] }; rows.push(row); }
      row.items.push(t); row.span += t.span;
    });
    const trees = rows.map((r) => `<div class="${NS}-orgrow">${r.items.map((t) => t.html).join('')}</div>`).join('');
    return `
      <div class="${NS}-pane-sec">Stakeholder map · ${coreList.length} core orgs · ${groupList.length} stakeholder groups</div>
      <div class="${NS}-orgs">${trees}</div>`;
  }

  // Observatory — live while the run is happening, replayable once it is done.
  //
  // ONE source: the run's own trace file, tailed by polling (see
  // src/lib/trace_client.js for why polling and not SSE).
  //
  // There used to be a second source — a trace reconstructed offline from one
  // finished project's artefacts — that filled the tab whenever a real one was
  // missing. It has been removed. It was indistinguishable from a real run at
  // a glance while showing another project's id, another question and another
  // run's cost, so the honest states below are worth more than a full-looking
  // screen: this tab's entire pitch is that you can trust what it shows.
  let _obTrace = null;
  let _obFollow = null;      // AbortController for the live poll
  let _obRetry = null;       // re-check timer while there is nothing to follow
  // Declared with the rest of the observatory state, not down beside
  // paintObservatory: resetObservatory and stopObservatoryFollow are hoisted
  // function declarations that read it, and a `let` further down the closure
  // would leave them one early call away from a TDZ ReferenceError.
  let _obInst = null;        // the bound component, or null if not mounted
  function renderObservatoryWork() {
    teardownKG();
    if (_obRetry) { clearTimeout(_obRetry); _obRetry = null; }
    // runId first. The project id does not exist until world_building mints it
    // part-way through, so keying on it left the first two stages of every run
    // with nothing to ask about — which is what surfaced as "this run has no
    // recorded trace" over a run that was actively going.
    const pid = LIVE.projectId ? (state.realProjectId || LIVE.projectId) : '';
    const target = LIVE.runId ? { runId: LIVE.runId, projectId: pid } : { projectId: pid };
    const keyed = !!(LIVE.runId || pid);

    // The cache is keyed. It used to be a bare `if (_obTrace)`, so opening a
    // different project from Recents repainted the PREVIOUS project's trace —
    // its question, its id, its stages — under the new project's name. Same
    // class of bug as the realReport/realGraph reset a few hundred lines up.
    const obKey = LIVE.runId || pid || '';
    if (_obTrace && _obTrace.key !== obKey) resetObservatory();

    if (_obTrace) {
      // Paint the cached trace first so there is no flash, then — if the run
      // was still going when the tab was left — resume the poll. Leaving this
      // out froze the view at whatever the last visit saw, which on a live run
      // is a stale screen that looks current.
      _obInst = null;                 // torn down on deactivate; remount fresh
      paintObservatory(_obTrace);
      if (keyed && _obTrace.trace.meta.live && !_obFollow) {
        tryLiveTrace(_obTrace.mod, target)
          .then((why) => { if (why) paintObNotice(why, why === 'error'); });
      }
      return;
    }

    // Same pixel-grid loader the running node uses, so the tab's first paint
    // and its steady state speak with one voice.
    work.innerHTML = workHeaderHtml()
      + `<div class="${NS}-ob-load"><span class="${NS}-ob-load-g" aria-hidden="true">`
      + [90, 180, 270, 0, 90, 180, 90, 180, 270]
        .map((d) => `<i style="animation-delay:${d}ms"></i>`).join('')
      + `</span><span class="${NS}-ob-load-l">Reading the run trace</span></div>`;
    // workHeaderHtml() rebuilds the tab strip, so its listeners are gone with
    // the old DOM. Without this the tabs go dead the moment this branch paints
    // — which is every visit to the Observatory, so the whole workbench looked
    // stuck on this tab.
    wireTabs();
    wireProgress();
    // Nothing to ask about yet — this is the one case that needs a re-check.
    if (!keyed) return paintObNotice('waiting', true);

    import('../components/blueprint.js').then(async (mod) => {
      const why = await tryLiveTrace(mod, target);
      // 'error' means the poll itself died, so nothing is left to recover it.
      // 'waiting' / 'starting' mean the poll is alive and will paint when the
      // first event lands.
      if (why) paintObNotice(why, why === 'error');
    }).catch((e) => {
      console.warn('[studio] observatory load failed:', e);
      paintObNotice('error', true);
    });
  }

  // Why the tab is empty, said plainly. Each of these used to be papered over
  // with the demo trace.
  function paintObNotice(why, retry) {
    if (state.tab !== 'observatory') return;
    // These notices used to be dead ends: painted once, never re-checked. Open
    // the tab a moment before the run begins and it stayed on "no run to
    // observe" until the page was reloaded.
    //
    // `retry` is only set when nothing else is going to fix it. Once a poll is
    // running against the right key it loops until the run ends, so IT is the
    // retry — re-entering here would abort a working poll and restart it from
    // offset 0 every couple of seconds.
    if (retry) {
      if (_obRetry) clearTimeout(_obRetry);
      _obRetry = setTimeout(() => {
        _obRetry = null;
        if (state.tab === 'observatory') renderObservatoryWork();
      }, why === 'error' ? 5000 : 2000);
    }
    const M = {
      waiting: ['No run to observe yet',
        'Watching for one. Start a run and this fills in as it happens — '
        + 'stage by stage, call by call.'],
      // A run that has started but has not written its first event yet. The
      // poll is still going, so this is replaced the moment one arrives.
      starting: ['Waiting for the first event',
        'The run has started. Its trace appears here within a few seconds.'],
      legacy: ['This run has no recorded trace',
        'It finished before the observatory shipped. Runs started from now on are recorded.'],
      error: ['Run trace unavailable',
        'The trace could not be read. The run itself is unaffected.'],
    };
    if (why === 'waiting' && LIVE.runId) why = 'starting';
    const [h, p] = M[why] || M.error;
    work.innerHTML = workHeaderHtml()
      + `<div class="${NS}-ob-empty"><b>${h}</b><span>${p}</span></div>`;
    // Same reason as the loader branch: this replaces the header, so the tab
    // listeners have to be re-attached or the reader is stranded here. A notice
    // is the MOST likely place to be stranded — every historical run lands on
    // one, and the only thing to do from a notice is leave.
    wireTabs();
    wireProgress();
  }

  // Returns '' once a real trace is driving the tab, or the reason it is not.
  // Repaints on every batch, which is what makes the view live and not a
  // snapshot taken when the tab opened.
  async function tryLiveTrace(mod, target) {
    const { followTrace } = await import('../lib/trace_client.js');
    const events = [];
    let started = false;
    stopObservatoryFollow();
    _obFollow = new AbortController();
    let resolveFirst;
    const first = new Promise((r) => { resolveFirst = r; });

    followTrace(target, (batch, info) => {
      if (!info.instrumented) { resolveFirst('legacy'); return; }
      events.push(...batch);
      if (!events.length) return;
      // runId goes through too: the drawer fetches a full prompt out of
      // 06_trace.blob, and mid-run the only key that resolves is the runId —
      // the project dir does not exist until the last node closes.
      _obTrace = { mod, key: target.runId || target.projectId || '',
                   trace: mod.blueprintFromEvents(events, {
                     ...info, project: target.projectId, runId: target.runId,
                     // The plan, when this session is the one that made it.
                     // Gives the canvas the nodes that have not started and the
                     // DAG's real edges (so forks are drawn as forks instead of
                     // as a straight chain). Absent when replaying somebody
                     // else's finished project — the canvas falls back.
                     plan: (LIVE.dag && LIVE.dag.nodes) || null,
                     dagEdges: (LIVE.dag && LIVE.dag.edges) || null }) };
      if (!started) { started = true; resolveFirst(''); }
      // Only repaint the tab the user is actually on.
      if (state.tab === 'observatory') paintObservatory(_obTrace);
    }, { signal: _obFollow.signal }).catch(() => resolveFirst(started ? '' : 'error'));

    // A run that has started but not yet written its first event is normal —
    // keep the notice up and let the poll fill it in when events arrive.
    return await Promise.race([
      first,
      new Promise((r) => setTimeout(() => r(started ? '' : 'waiting'), 2500)),
    ]);
  }

  // Everything the observatory holds for one run. Called on a project switch
  // and whenever the cached key stops matching.
  function resetObservatory() {
    stopObservatoryFollow();
    _obTrace = null;
    _obInst = null;
  }

  function stopObservatoryFollow() {
    if (_obFollow) { try { _obFollow.abort(); } catch (e) { /* noop */ } }
    _obFollow = null;
    if (_obRetry) { clearTimeout(_obRetry); _obRetry = null; }
    // The ticking clock is an interval; leaving it running off-screen would
    // keep firing against a detached tree.
    if (_obInst) { try { _obInst.destroy(); } catch (e) { /* noop */ } }
  }

  // Mount once. Every later batch goes through the instance's update(), which
  // repaints the regions in place. Rebuilding work.innerHTML on each poll is
  // what threw the reader back to the top of the page every second — a new
  // subtree has no scroll position to keep.
  function paintObservatory(bundle) {
    if (_obInst && work.querySelector('[data-bp]')) {
      _obInst.update(bundle.trace);
      return;
    }
    if (_obInst) { try { _obInst.destroy(); } catch (e) { /* noop */ } }
    work.innerHTML = workHeaderHtml() + bundle.mod.blueprintHtml(bundle.trace);
    // The blueprint's Population link hands off rather than rebuilding the
    // persona browser inside a 24rem drawer.
    _obInst = bundle.mod.bindBlueprint(work, bundle.trace, { onNavigate: setTab });
    wireTabs();
    wireProgress();
  }

  // ── Population tab — the world's inhabitants (orgs + persona profiles) ──
  function renderPopulationWork() {
    teardownKG();
    // Kick the real-profile merge; when it lands, re-render so the cards
    // pick up real age/MBTI/country/bio (guarded: only while still here).
    if (liveOn() && !_realProfilesLoaded && !isPersonal()) {
      ensureRealProfiles().then((ok) => {
        if (ok && state.simStarted && state.tab === 'population') renderWork();
      });
    }
    const agents = populationAgents();
    if (isPersonal()) {
      const G = LIVE.personal.agents || {};
      const view = personalRunPresentation(LIVE.personal);
      // Roles (the agent's department) with their headcount — a big run has
      // ~200 agents, so the grid is filterable by role.
      const counts = new Map();
      agents.forEach((a) => counts.set(a.faction, (counts.get(a.faction) || 0) + 1));
      const roles = [...counts.keys()];
      if (state.agentFilter !== 'all' && !counts.has(state.agentFilter)) state.agentFilter = 'all';
      const list = state.agentFilter === 'all' ? agents : agents.filter((a) => a.faction === state.agentFilter);
      const allRoles = view.groupLabel || 'All roles';
      const dropdown = roles.length > 1 ? `
        <div class="${NS}-fdrop">
          <button type="button" class="${NS}-fdrop-btn"><span>${_esc(state.agentFilter === 'all' ? allRoles : state.agentFilter)}</span><i class="${NS}-fdrop-chev">⌄</i></button>
          <div class="${NS}-fdrop-menu">
            <button type="button" class="${NS}-fdrop-opt ${state.agentFilter === 'all' ? 'is-sel' : ''}" data-val="all">${allRoles} · ${agents.length}</button>
            ${roles.map((r) => `<button type="button" class="${NS}-fdrop-opt ${state.agentFilter === r ? 'is-sel' : ''}" data-val="${_esc(r)}">${_esc(r)} · ${counts.get(r)}</button>`).join('')}
          </div>
        </div>` : '';
      const stats = view.stats ?? [{ n: agents.length, label: 'agents' }, { n: roles.length, label: 'roles' },
        { n: G.storylines || '—', label: 'storylines' }, { n: G.rounds || G.total || LIVE.totalRounds || '—', label: 'rounds' }];
      const description = view.profileDescription || 'The person and the people and organisations around the decision, grouped by role. Each acts round by round; its choices — not its words — move the model\'s assumptions, and each role counts once however many agents it has.';
      const empty = state.phase === 'report' ? 'No individual profiles were recorded for this run.'
        : view.record ? 'Profiles appear when the run record is saved.' : 'Agents appear once the decision model is built.';
      const shown = view.participantTotal > agents.length && state.agentFilter === 'all'
        ? `${list.length.toLocaleString()} shown of ${view.participantTotal.toLocaleString()} simulated`
        : list.length.toLocaleString();
      const pageLimit = state.agentPageLimit || 60;
      const visible = list.slice(0, pageLimit);
      const remaining = Math.max(0, list.length - visible.length);
      const moreBtn = remaining > 0 ? `
        <div class="${NS}-agents-more">
          <button type="button" class="${NS}-agents-more-btn" data-more-agents="1">
            Show more (+${Math.min(60, remaining)}) · showing ${visible.length.toLocaleString()} of ${list.length.toLocaleString()}
          </button>
        </div>` : '';
      work.innerHTML = workHeaderHtml() + `
        <div class="${NS}-pane">
          <div class="${NS}-pane-hd"><h2>Agents</h2><p>${_esc(description)}</p></div>
          ${stats.length ? miniStatsHtml(stats) : ''}
          ${agents.length ? `<div class="${NS}-pane-sec ${NS}-pane-sec--row"><span>${_esc(view.participantLabel || 'Agents')} · ${shown}</span>${dropdown}</div>` : ''}
          ${agents.length
            ? `<div class="${NS}-agents ${NS}-agents--pop">${visible.map(agentProfileHtml).join('')}</div>${moreBtn}`
            : `<div class="${NS}-empty">${_esc(empty)}</div>`}
        </div>`;
      wireProgress();
      wireTabs();
      const moreEl = work.querySelector('[data-more-agents]');
      if (moreEl) {
        moreEl.addEventListener('click', () => {
          state.agentPageLimit = pageLimit + 60;
          renderWork();
        });
      }
      const drop = work.querySelector(`.${NS}-fdrop`);
      if (drop) {
        const btn = drop.querySelector(`.${NS}-fdrop-btn`);
        if (btn) btn.addEventListener('click', (e) => { e.stopPropagation(); drop.classList.toggle('is-open'); });
        drop.querySelectorAll(`.${NS}-fdrop-opt`).forEach((o) => o.addEventListener('click', () => {
          state.agentFilter = o.dataset.val;
          state.agentPageLimit = 60;
          renderWork();
        }));
      }
      return;
    }
    const org = orgCounts();
    // Persona group filter — every distinct faction present.
    const factions = [...new Set(agents.map((a) => a.faction))];
    // If the selected faction no longer exists in the current roster (real
    // profiles merged / live agents replaced the mock set), fall back to 'all'
    // so the grid can't strand empty behind a stale filter label. (#I)
    if (state.agentFilter !== 'all' && !factions.includes(state.agentFilter)) {
      state.agentFilter = 'all';
    state.agentPageLimit = 60;
    }
    const list = state.agentFilter === 'all' ? agents : agents.filter((a) => a.faction === state.agentFilter);
    const curLabel = state.agentFilter === 'all' ? 'All groups' : facShort(state.agentFilter);
    const dropdown = `
      <div class="${NS}-fdrop">
        <button type="button" class="${NS}-fdrop-btn"><span>${_esc(curLabel)}</span><i class="${NS}-fdrop-chev">⌄</i></button>
        <div class="${NS}-fdrop-menu">
          <button type="button" class="${NS}-fdrop-opt ${state.agentFilter === 'all' ? 'is-sel' : ''}" data-val="all">All groups</button>
          ${factions.map((f) => `<button type="button" class="${NS}-fdrop-opt ${state.agentFilter === f ? 'is-sel' : ''}" data-val="${_esc(f)}">${_esc(facShort(f))}</button>`).join('')}
        </div>
      </div>`;
    work.innerHTML = workHeaderHtml() + `
      <div class="${NS}-pane">
        <div class="${NS}-pane-hd"><h2>Population</h2></div>
        ${miniStatsHtml([{ n: org.coreCount, label: 'core orgs' }, { n: distinctGroupList().length, label: 'stakeholder groups' }, { n: agentTotalNow(), label: 'agents' }])}
        ${orgSectionsHtml()}
        <div class="${NS}-pane-sec ${NS}-pane-sec--row"><span>Personas · ${list.length}</span>${dropdown}</div>
        ${list.length
          ? `<div class="${NS}-agents ${NS}-agents--pop">${list.map(agentProfileHtml).join('')}</div>`
          : `<div class="${NS}-empty">${liveOn() ? '◷ Populating the world — personas appear as agents are generated…' : 'No personas to show.'}</div>`}
      </div>`;
    wireProgress();
    wireTabs();
    // Self-drawn dropdown wiring (this tab re-renders fully on change).
    const drop = work.querySelector(`.${NS}-fdrop`);
    if (drop) {
      const btn = drop.querySelector(`.${NS}-fdrop-btn`);
      if (btn) btn.addEventListener('click', (e) => { e.stopPropagation(); drop.classList.toggle('is-open'); });
      drop.querySelectorAll(`.${NS}-fdrop-opt`).forEach((o) => o.addEventListener('click', () => {
        state.agentFilter = o.dataset.val;
        renderWork();
      }));
    }
  }

  // ── Discussion tab — a chat room per thrown topic ─────────────────────
  // A highlighted TOPIC → a lively group chat (the curated on-topic replies +
  // many more voices from the population, with substantive lines) → a SUMMARY.
  // Build a round's chat: the 2 curated replies, then fill out with varied
  // voices from the population so it reads like a real busy discussion.
  function topicChat(t) {
    // REAL data mode: show only what was actually said. The DISC_OPINIONS
    // filler below is a demo device — padding real topics with mock finance
    // quotes attributed to REAL personas fabricates statements they never
    // made (observed: Singapore officials "saying" Fed-scenario lines).
    if (LIVE.active && LIVE.roundsMap.size) return (t.replies || []).slice();
    const pool = populationAgents().filter((a) => a.name !== t.agent.name);
    const out = (t.replies || []).slice();
    const target = Math.min(12, Math.max(9, Math.round(t.replyCount / 2)));
    const base = t.round * 5;
    let i = 0;
    while (out.length < target && pool.length) {
      const a = pool[(base + i * 3) % pool.length];
      out.push({ agent: a, content: DISC_OPINIONS[(t.round * 3 + i) % DISC_OPINIONS.length] });
      i += 1;
    }
    return out;
  }
  // Twitter-style engagement bar — per-topic breakdown of the raw OASIS
  // engagement (written comments / reposts+quotes / likes / dislikes) that
  // used to be lumped into one "N reactions (likes & reposts)" line.
  const TW_SVG = {
    reply: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 11.5a8.38 8.38 0 0 1-8.5 8.5 8.5 8.5 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 8.5-8.5 8.38 8.38 0 0 1 8.5 8.5z"/></svg>',
    rt: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polyline points="17 1 21 5 17 9"/><path d="M3 11V9a4 4 0 0 1 4-4h14"/><polyline points="7 23 3 19 7 15"/><path d="M21 13v2a4 4 0 0 1-4 4H3"/></svg>',
    heart: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/></svg>',
    down: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M10 15v4a3 3 0 0 0 3 3l4-9V2H5.72a2 2 0 0 0-2 1.7l-1.38 9a2 2 0 0 0 2 2.3zM17 2h2.67A2.31 2.31 0 0 1 22 4v7a2.31 2.31 0 0 1-2.33 2H17"/></svg>',
  };
  // Wall-clock time an action was executed (from the sim's action log).
  // NOTE: this is REAL run time, not the simulated in-world clock.
  function fmtActionTs(ts) {
    const m = String(ts || '').match(/T(\d{2}:\d{2}:\d{2})/);
    return m ? m[1] : '';
  }
  function tsHtml(ts) {
    const v = fmtActionTs(ts);
    return v ? `<time class="${NS}-ts" title="Recorded at ${v} (run time)">${v}</time>` : '';
  }
  function twBarHtml(t, msgsLen, compact) {
    const st = t.stats || {};
    // A quote carries the quoter's own words and is rendered as a reply in the
    // thread below, so it belongs on the reply counter — not on the repost one.
    // Counting it as a repost double-counted it against the replies the reader
    // can see, which is half of why "6 posts · 162 replies" reconciled with
    // nothing. Repost stays what it is: amplification with no words added.
    const written = (st.comment || 0) + (st.quote || 0);
    const c = {
      reply: written || (msgsLen || 0),
      rt: st.repost || 0,
      like: st.like || 0,
      dislike: st.dislike || 0,
    };
    const item = (icon, n, cls, tip) => `<span class="${NS}-tw-item${cls ? ` ${cls}` : ''}" title="${tip}">${TW_SVG[icon]}${n ? `<b>${n}</b>` : ''}</span>`;
    return `<div class="${NS}-tw${compact ? ` ${NS}-tw--sm` : ''}">`
      + item('reply', c.reply, '', 'Replies (comments + quotes)')
      + item('rt', c.rt, '', 'Reposts')
      + item('heart', c.like, c.like ? `${NS}-tw-liked` : '', 'Likes')
      + (c.dislike ? item('down', c.dislike, `${NS}-tw-dis`, 'Dislikes') : '')
      + '</div>';
  }
  // One feed item can hold a discussion thread or an independent run record.
  function discThreadHtml(t) {
    const msgs = t.recordedReplies ?? (t.standalone ? [] : topicChat(t));
    const chat = msgs.map((m) => `
      <div class="${NS}-cmsg">
        <span class="${NS}-cmsg-av" style="--c:${agentColor(m.agent)}"><img src="${AVATAR_URL(m.agent.name)}" alt="" loading="lazy"></span>
        <div class="${NS}-cmsg-body">
          <div class="${NS}-cmsg-hd"><b>${_esc(m.agent.name)}</b>
            ${m.agent.faction ? ` <span>@${_esc(facShort(m.agent.faction))}</span>` : ''}
            ${m.context ? ` <span>· ${_esc(m.context)}</span>` : tsHtml(m.ts)}</div>
          <div class="${NS}-cmsg-bubble">${_esc(m.content)}</div>
        </div>
      </div>`).join('');
    // Honest counts on real data: the per-topic stats ledger breaks the raw
    // engagement into comments / reposts / likes / dislikes, rendered as a
    // Twitter-style action row under the post (replaces the old lumped
    // "N reactions (likes & reposts)" line).
    const isReal = !t.standalone && LIVE.active && LIVE.roundsMap.size;
    const twBar = isReal ? twBarHtml(t, msgs.length) : '';
    return `
      <div class="${NS}-dth">
        <div class="${NS}-dth-topic">
          <div class="${NS}-dm">
            <span class="${NS}-dm-av" style="--c:${agentColor(t.agent)}"><img src="${AVATAR_URL(t.agent.name)}" alt="" loading="lazy"></span>
            <div class="${NS}-dm-body">
              <div class="${NS}-dm-hd"><b>${_esc(t.agent.name)}</b>${t.agent.faction ? ` <span>@${_esc(facShort(t.agent.faction))}</span>` : ''}${tsHtml(t.ts)}</div>
              ${t.topic ? `<div class="${NS}-dm-txt">${_esc(t.topic)}</div>` : ''}
            </div>
          </div>
          ${twBar}
        </div>
        ${chat ? `<div class="${NS}-creplies">${chat}</div>` : ''}
        ${t.summary ? `<div class="${NS}-dth-sum"><p>${_esc(t.summary)}</p></div>` : ''}
      </div>`;
  }
  function renderDiscussionFeed(description, body) {
    work.innerHTML = workHeaderHtml() + `
      <div class="${NS}-pane">
        <div class="${NS}-pane-hd"><h2>Discussion</h2><p>${_esc(description)}</p></div>
        ${body}
      </div>`;
    wireProgress();
    wireTabs();
  }
  function renderRecordWork() {
    teardownKG();
    const view = isPersonal() ? personalRunPresentation(LIVE.personal) : null;
    const discussion = view?.record?.discussion ?? (view ? LIVE.personal.discussion : null);
    if (view?.record || discussion) {
      const activity = discussion ?? view.record.activity;
      let lastGroup = '';
      const items = activity.map((item) => {
        const heading = item.group && item.group !== lastGroup ? `<div class="${NS}-tsep">${_esc(item.group)}</div>` : '';
        lastGroup = item.group;
        return heading + discThreadHtml({ ...item, standalone: true });
      }).join('');
      const empty = state.phase === 'report' ? 'No individual records are available for this run.'
        : 'Individual records appear when the run is saved.';
      let description;
      if (discussion) {
        const replies = discussion.reduce((n, item) => n + item.recordedReplies.length, 0);
        const unit = view.record ? 'replies' : 'comments';
        description = `${discussion.length} posts · ${replies} ${unit}`;
      } else {
        const total = view.activityTotal ?? activity.length;
        const count = total > activity.length ? `${activity.length} of ${total}` : activity.length;
        const unit = `${view.activityUnit}${total === 1 ? '' : 's'}`;
        description = `${view.activityLabel} · ${count} ${unit}`;
      }
      return renderDiscussionFeed(description,
        items ? `<div class="${NS}-dths">${items}</div>` : `<div class="${NS}-empty"><p>${_esc(empty)}</p></div>`);
    }
    const groups = roundGroupsNow();
    // Empty / loading state — a REAL run has no debates until the simulation
    // rounds run (Stage 4). Before that, show a composed empty state instead of
    // an empty grid or (worse) the demo's mock threads.
    if (liveOn() && !groups.length) {
      // Debates only exist once the run reaches the "Run the Simulation" stage.
      // Before that (framing / populating) it's a plain empty state — NOT a
      // loading spinner. The spinner only appears once rounds are actually due.
      const simStageIdx = STAGES.findIndex((s) => s.slug === 'simulate');
      const roundsDue = state.phase === 'simulating' && simStageIdx >= 0 && state.stageIdx >= simStageIdx;
      const chatIcon = `<svg class="${NS}-empty-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z"/><path d="M8 10.5h6M8 13.5h4"/></svg>`;
      const inner = state.phase === 'report'
        ? `${chatIcon}<h3>No discussion records</h3><p>No recorded interactions are available for this run.</p>`
        : roundsDue
        ? `<span class="${NS}-spin ${NS}-spin--lg" aria-hidden="true"></span>
           <h3>The debate is starting…</h3>
           <p>Round-by-round posts, replies and reactions stream in here as the agents talk.</p>`
        : `${chatIcon}
           <h3>No debate yet</h3>
           <p>The agents are still being assembled. Their round-by-round debate appears here once the run reaches the <strong>Run the Simulation</strong> stage.</p>`;
      return renderDiscussionFeed('What the agents debate, round by round.', `<div class="${NS}-empty">${inner}</div>`);
    }
    // Discussion is a single chronological feed (Twitter-style). Rounds are an
    // internal simulation mechanic — not something users think in — so every
    // topic (post) from every round is flattened, sorted by time, and shown
    // with its replies threaded underneath (discThreadHtml). No round tabs.
    const feed = groups.flatMap((g) => g.topics || [])
      .slice()
      .sort((a, b) => String(a.ts || '').localeCompare(String(b.ts || '')));
    // Break the engagement out by what it actually was. The header used to read
    // "N posts · M replies", where M was replyCount — every like, repost and
    // quote lumped together. A 200-agent run showed "6 posts · 162 replies"
    // against 11 CREATE_POST / 75 QUOTE_POST / 78 LIKE_POST / 9 REPOST, so a
    // reader counting replies in the thread could never reconcile the number.
    // `t.stats` already tallies per kind (see actKind) — it just was not read.
    const tally = feed.reduce((acc, t) => {
      Object.entries(t.stats || {}).forEach(([k, n]) => {
        acc[k] = (acc[k] || 0) + n;
      });
      return acc;
    }, {});
    // Order matters: the two that carry words first, then the one-click ones.
    const LABELS = [
      ['comment', 'comment', 'comments'],
      ['quote', 'quote', 'quotes'],
      ['repost', 'repost', 'reposts'],
      ['like', 'like', 'likes'],
      ['dislike', 'dislike', 'dislikes'],
      ['follow', 'follow', 'follows'],
    ];
    const parts = [`${feed.length} ${feed.length === 1 ? 'post' : 'posts'}`];
    LABELS.forEach(([key, one, many]) => {
      const n = tally[key] || 0;
      if (n) parts.push(`${n} ${n === 1 ? one : many}`);
    });
    // Time-axis: drop a separator each time the post hour changes, so the feed
    // reads chronologically (posts within the same hour stay grouped).
    let lastHour = null;
    const items = feed.map((t) => {
      const ts = String(t.ts || '');
      const hour = ts.length >= 2 ? ts.slice(0, 2) : '';
      let sep = '';
      if (hour && hour !== lastHour) { lastHour = hour; sep = `<div class="${NS}-tsep">${hour}:00</div>`; }
      return sep + discThreadHtml(t);
    }).join('');
    renderDiscussionFeed(`What the agents debated · ${parts.join(' · ')}`, `<div class="${NS}-dths">${items}</div>`);
  }

  function renderReportWork() {
    teardownKG();
    // Report is always clickable; before the run finishes it shows a calm
    // "waiting for the simulation" state (not a disabled tab).
    if (state.stageIdx < STAGES.length) {
      const running = state.simStarted;
      work.innerHTML = workHeaderHtml() + `
        <div class="${NS}-empty">
          <svg viewBox="0 0 72 72" fill="none" class="${NS}-empty-svg">
            <rect x="18" y="14" width="36" height="46" rx="3"/>
            <path d="M26 30h20M26 40h20M26 50h12"/>
          </svg>
          <h3>${running ? 'Waiting for the simulation…' : 'No report yet'}</h3>
          <p>${running
            ? 'The report is synthesized once all agents finish — you can watch it build on the Causal Graph tab and in the conversation.'
            : 'Run a simulation and its 6-section report will appear here.'}</p>
        </div>`;
      wireProgress();
      wireTabs();
      return;
    }
    // Real report from a completed project (read-only) takes precedence.
    if (state.realReport) { renderRealReport(); return; }
    // Step 5 · Distill the Insights — the aggregated decision report, driven
    // entirely by the SIM dataset (stat strip, forecast band, scenario paths,
    // decision-core positions + sentiment timeline, and the 6-section index).
    const S5 = SIM.step5_distill_the_insights;
    const entry = activeReportEntry();
    const rn = entry ? ` #${entry.n}` : '';
    const changed = entry && entry.seed > 0;

    const statHtml = S5.stat_strip.map((s) => `
      <div class="${NS}-stat">
        <div class="${NS}-stat-v">${_esc(s.value)}</div>
        <div class="${NS}-stat-k">${_esc(s.label)}</div>
      </div>`).join('');

    // Forecast band: 80% CI as the track, the point estimate as a marker.
    const fc = S5.forecast;
    const [lo, hi] = fc.ci_80;
    const pos = Math.max(0, Math.min(100, ((fc.point_estimate - lo) / Math.max(0.1, hi - lo)) * 100));

    // Scenario analysis (bull / base / bear) — bar width scaled to the widest.
    const sa = S5.scenario_analysis;
    const rows = [['bull', sa.bull], ['base', sa.base], ['bear', sa.bear]];
    const maxInflow = Math.max(...rows.map(([, r]) => r.inflow));
    const scenarioHtml = rows.map(([k, r]) => `
      <div class="${NS}-scn ${NS}-scn--${k}">
        <div class="${NS}-scn-top"><span class="${NS}-scn-lbl">${_esc(r.label)}</span><b>+$${r.inflow.toFixed(1)}B</b></div>
        <div class="${NS}-scn-bar"><span style="width:${Math.round((r.inflow / maxInflow) * 100)}%"></span></div>
        <div class="${NS}-scn-note">${_esc(r.note)}</div>
      </div>`).join('');

    // Sentiment sparkline (0–100 over the run's rounds), auto-scaled per series.
    const spark = (pts) => {
      const w = 120, h = 30, min = Math.min(...pts) - 4, max = Math.max(...pts) + 4, rng = Math.max(1, max - min);
      const d = pts.map((p, i) => `${(i / (pts.length - 1) * w).toFixed(1)},${(h - ((p - min) / rng) * h).toFixed(1)}`).join(' ');
      return `<svg viewBox="0 0 ${w} ${h}" class="${NS}-spark" preserveAspectRatio="none"><polyline points="${d}"/></svg>`;
    };
    const tl = S5.sentiment_timeline;
    const dcHtml = S5.decision_core_positions.map((p) => {
      const series = tl.series.find((s) => s.department === p.department);
      return `<div class="${NS}-dc-row">
          <div class="${NS}-dc-main"><b>${_esc(p.department)}</b><span>${_esc(p.stance)}</span></div>
          <div class="${NS}-dc-spark">${series ? spark(series.points) : ''}</div>
          <div class="${NS}-dc-meta">
            <span class="${NS}-dc-act">${p.supporting_actions} actions</span>
            <span class="${NS}-dc-sent"><i style="--w:${p.sentiment}%"></i><em>${p.sentiment}</em></span>
          </div>
        </div>`;
    }).join('');

    const m = SIM.meta;
    work.innerHTML = workHeaderHtml() + `
      <div class="${NS}-rpt">
        <div class="${NS}-rpt-head">
          <div>
            <h2>${_esc(SIM.topic)}</h2>
            <p class="${NS}-rpt-lens">Report${rn} · ${_esc(m.angle)} · ${_esc(m.horizon)} · core: ${state.decisionCore.length} orgs</p>
          </div>
          <span class="${NS}-updated ${changed ? 'is-live' : 'is-live'}"><i>↻</i> ${changed ? 'updated' : 'live'}</span>
        </div>

        <div class="${NS}-stats">${statHtml}</div>

        <div class="${NS}-fc">
          <div class="${NS}-fc-head"><span>6-month forecast · ${_esc(m.target_metric)}</span><b>+$${fc.point_estimate.toFixed(1)}B</b></div>
          <div class="${NS}-fc-track"><span class="${NS}-fc-band"></span><span class="${NS}-fc-point" style="left:${pos}%"></span></div>
          <div class="${NS}-fc-scale"><span>+$${lo.toFixed(1)}B</span><span>${Math.round(fc.confidence * 100)}% CI · point estimate</span><span>+$${hi.toFixed(1)}B</span></div>
        </div>

        <div class="${NS}-block-hd">Scenario paths</div>
        <div class="${NS}-scns">${scenarioHtml}</div>

        <div class="${NS}-block-hd">Decision-core positions <em>sentiment over ${tl.rounds.length} rounds</em></div>
        <div class="${NS}-dc">${dcHtml}</div>

        <div class="${NS}-sections">
          <div class="${NS}-sections-hd">Full report · ${S5.report_sections.length} sections</div>
          ${S5.report_sections.map((t, i) => `
            <div class="${NS}-section-row">
              <span class="${NS}-section-n">${String(i + 1).padStart(2, '0')}</span>
              <span class="${NS}-section-t">${_esc(t)}</span>
            </div>`).join('')}
        </div>
      </div>`;
    wireProgress();
    wireTabs();
  }

  // Real generated report (read-only) — the backend's 6-section consulting
  // template, rendered with its structured section bodies.
  function renderRealReport() {
    const r = state.realReport;
    const showHeaderSummary = !isPersonal() || !r.sections?.some((s) => s.body);
    const sections = (r.sections || []).map((s) => `
      <div class="${NS}-rr-sec">
        <div class="${NS}-rr-sec-hd"><span class="${NS}-rr-num">${_esc(String(s.num || ''))}</span>
          <h3>${_esc(s.title || '')}</h3>
          ${s.role && !isPersonal() ? `<span class="${NS}-rr-role">${_esc(s.role)}</span>` : ''}
        </div>
        <div class="${NS}-rr-body">${_sanitizeHtml(s.body)}</div>
      </div>`).join('');
    // (The old "Real-world sources" section — the backend references array —
    // was dropped: it degraded to a lone "Project ID: …" line, and the
    // Evidence & Sources section below covers real sources properly.)

    // Personal reports already open with the conclusion in the article body.
    const showAbstract = showHeaderSummary && r.abstract
      && !_saysTheSame(_plainText(r.subtitle), _plainText(r.abstract));

    // P2: Executive Timeline Summary + Top-5 High-Conflict Verbatim Agent Quotes
    // Rendered right inside Studio's inline Report tab too (matching #report page).
    const execCard = (!isPersonal() && (r.executiveSummaryCard || r.executive_summary_card)) || null;
    const execMilestones = (execCard && Array.isArray(execCard.milestones)) ? execCard.milestones : [];
    const execQuotes = (execCard && Array.isArray(execCard.conflict_quotes)) ? execCard.conflict_quotes : [];
    const trimPill = (str, maxLen = 28) => {
      const s = String(str || '').replace(/\s*\([^)]*\)\s*/g, ' ').replace(/\s+/g, ' ').trim();
      if (s.length <= maxLen) return s;
      const cut = s.slice(0, maxLen);
      const sp = cut.lastIndexOf(' ');
      return (sp >= 12 ? cut.slice(0, sp) : cut).trim() + '…';
    };
    const stanceBadge = (stance) => {
      const s = String(stance || '');
      if (/pushback|risk/i.test(s)) return 'background:rgba(220,38,38,0.08);color:#b91c1c;border:1px solid rgba(220,38,38,0.22);';
      if (/pro-action|bull/i.test(s)) return 'background:rgba(15,123,108,0.09);color:#0f7b6c;border:1px solid rgba(15,123,108,0.22);';
      return 'background:rgba(194,161,90,0.12);color:#926c24;border:1px solid rgba(194,161,90,0.28);';
    };
    const execTimelineHtml = (execMilestones.length || execQuotes.length) ? `
      <div class="report-exec-timeline" id="${NS}-exec-timeline" style="margin:18px 0 24px;padding:18px 20px;border:1px solid #e2e8f0;border-radius:12px;background:#fcfbf8;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:14px;">
          <div>
            <div style="font-family:'JetBrains Mono',monospace;font-size:10px;letter-spacing:0.08em;text-transform:uppercase;color:#a9853f;">Executive Timeline Summary · ${_esc(execCard.time_horizon || '')}</div>
            <div style="font-family:'Source Serif 4',serif;font-size:17px;font-weight:600;color:#0f172a;margin-top:2px;">Causal Milestones &amp; Sharpest Stakeholder Clashes</div>
          </div>
          <button type="button" class="${NS}-rr-abtn" id="${NS}-copy-exec-timeline" title="Copy plain-text Executive Timeline Summary">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
            <span>Copy Summary</span>
          </button>
        </div>
        ${execMilestones.length ? `
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin-bottom:${execQuotes.length ? '18px' : '0'};">
            ${execMilestones.map((m, idx) => `
              <div style="padding:12px 13px;border:1px solid #e5e7eb;border-radius:9px;background:#ffffff;display:flex;flex-direction:column;gap:5px;">
                <div style="display:flex;align-items:center;gap:6px;">
                  <span style="display:inline-flex;align-items:center;justify-content:center;width:18px;height:18px;border-radius:50%;background:#0f172a;color:#ffffff;font-family:'JetBrains Mono',monospace;font-size:9.5px;font-weight:600;flex-shrink:0;">${idx + 1}</span>
                  <span style="font-family:'JetBrains Mono',monospace;font-size:10.5px;font-weight:600;color:#475569;">${_esc(m.period)}</span>
                </div>
                <div style="font-family:'Inter Tight',sans-serif;font-size:12.5px;font-weight:600;color:#0f172a;line-height:1.35;">${_esc(m.headline)}</div>
                ${m.detail ? `<div style="font-family:'Source Serif 4',serif;font-size:12px;color:#475569;line-height:1.45;">${_esc(m.detail)}</div>` : ''}
                ${Array.isArray(m.metrics) && m.metrics.length ? `
                  <div style="display:flex;flex-wrap:wrap;gap:4px;margin-top:3px;">
                    ${m.metrics.slice(0, 2).map((mt) => `
                      <span title="${_esc(mt.label)}" style="font-family:'JetBrains Mono',monospace;font-size:10px;padding:2px 6px;border-radius:999px;background:${mt.direction === 'down' ? 'rgba(220,38,38,0.08);color:#b91c1c' : mt.direction === 'up' ? 'rgba(15,123,108,0.09);color:#0f7b6c' : '#f1f5f9;color:#475569'};">${_esc(trimPill(mt.label))}: ${_esc(mt.delta)}</span>
                    `).join('')}
                  </div>
                ` : ''}
              </div>
            `).join('')}
          </div>
        ` : ''}
        ${execQuotes.length ? `
          <div style="border-top:1px solid #e5e7eb;padding-top:14px;">
            <div style="font-family:'JetBrains Mono',monospace;font-size:10px;letter-spacing:0.06em;text-transform:uppercase;color:#64748b;margin-bottom:8px;">Top ${execQuotes.length} High-Conflict Verbatim Agent Quotes</div>
            <div style="display:flex;flex-direction:column;gap:8px;">
              ${execQuotes.map((q) => `
                <blockquote style="margin:0;padding:10px 13px;border-left:3px solid #fb7c4d;background:#ffffff;border-radius:0 8px 8px 0;border-top:1px solid #f1f5f9;border-right:1px solid #f1f5f9;border-bottom:1px solid #f1f5f9;">
                  <div style="font-family:'Source Serif 4',serif;font-size:13px;line-height:1.5;color:#1e293b;font-style:italic;">“${_esc(q.quote)}”</div>
                  <div style="display:flex;align-items:center;flex-wrap:wrap;gap:7px;margin-top:6px;font-family:'Inter Tight',sans-serif;font-size:11px;color:#64748b;">
                    <strong style="color:#0f172a;font-weight:600;">${_esc(q.agent_name)}</strong>
                    ${q.role && !String(q.agent_name || '').includes(q.role) ? `<span>· ${_esc(q.role)}</span>` : ''}
                    <span style="font-family:'JetBrains Mono',monospace;font-size:10px;color:#475569;">${_esc(q.period_label)}</span>
                    <span style="font-family:'JetBrains Mono',monospace;font-size:9.5px;padding:1px 6px;border-radius:999px;${stanceBadge(q.stance)}">${_esc(q.stance)}</span>
                  </div>
                </blockquote>
              `).join('')}
            </div>
          </div>
        ` : ''}
      </div>` : '';

    work.innerHTML = workHeaderHtml() + `
      <div class="${NS}-rpt ${NS}-rr">
        <div class="${NS}-rr-inner">
        <div class="${NS}-rpt-head">
          <div>
            <h2>${_esc(r.title || 'Analysis report')}</h2>
            ${showHeaderSummary ? `<p class="${NS}-rpt-lens">${_esc(r.subtitle || `${(r.sections || []).length} sections`)}</p>` : ''}
          </div>
        </div>
        <div class="${NS}-rr-actions">
          <button type="button" class="${NS}-rr-abtn ${NS}-rr-abtn--primary" data-act="share" title="Share a read-only link or download a PDF">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><line x1="8.59" y1="13.51" x2="15.42" y2="17.49"/><line x1="15.41" y1="6.51" x2="8.59" y2="10.49"/></svg>
            <span>Share</span>
          </button>
          <button type="button" class="${NS}-rr-abtn" data-act="video" title="Generate a narrated explainer video from this report">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="23 7 16 12 23 17 23 7"/><rect x="1" y="5" width="15" height="14" rx="2" ry="2"/></svg>
            <span>Video</span>
          </button>
        </div>
        ${showAbstract ? `<div class="${NS}-rr-abstract">${_sanitizeHtml(r.abstract)}</div>` : ''}
        ${execTimelineHtml}
        ${sections}
        </div>
      </div>
      <div class="${NS}-rr-fabs" aria-label="Report navigation">
        <button type="button" class="${NS}-rr-fab" data-dir="top" title="Jump to top" aria-label="Jump to top">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="18 15 12 9 6 15"/></svg>
        </button>
        <button type="button" class="${NS}-rr-fab" data-dir="bottom" title="Jump to bottom" aria-label="Jump to bottom">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>
        </button>
      </div>`;
    // Evidence layer — the same enhancements the #report page applies:
    // (1) parenthetical "(domain.com)" citations → clickable gold pills,
    // (2) [WEB]/[SIM] blockquote badges (CSS on .st-rr below),
    // (3) a per-section "Sourced from N references" credit line,
    // (4) an aggregated Evidence & Sources section appended at the end.
    // Personal reports carry their own sources and credibility section; the
    // economic evidence layer would read their ⚠ notes as "simulation
    // citations" and append an unrelated Evidence & Sources block.
    if (!isPersonal()) try {
      const copyBtn = work.querySelector(`#${NS}-copy-exec-timeline`);
      if (copyBtn && execCard && execCard.copy_text) {
        copyBtn.addEventListener('click', async () => {
          const span = copyBtn.querySelector('span');
          const prev = span ? span.textContent : 'Copy Summary';
          try {
            await navigator.clipboard.writeText(execCard.copy_text);
            if (span) span.textContent = 'Copied ✓';
            setTimeout(() => { if (span) span.textContent = prev; }, 1800);
          } catch (_) {
            if (span) span.textContent = 'Copy failed';
            setTimeout(() => { if (span) span.textContent = prev; }, 1400);
          }
        });
      }
      const doc = work.querySelector(`.${NS}-rr`);
      const ev = applyEvidence(doc, {
        sectionSelector: `.${NS}-rr-sec`,
        abstractSelector: `.${NS}-rr-abstract`,
      });
      if (ev && (ev.totals.uniqueSources || ev.totals.simCitations)) {
        const evSec = document.createElement('div');
        evSec.className = `${NS}-rr-sec`;
        evSec.innerHTML = `
          <div class="${NS}-rr-sec-hd"><span class="${NS}-rr-num">E</span><h3>Evidence &amp; Sources</h3></div>
          <div class="${NS}-rr-body">${renderEvidenceSummaryHtml(ev)}</div>`;
        // Append INSIDE .st-rr-inner (the max-width:640px centered column) so
        // the Evidence section lines up with the report body — appending to
        // .st-rr (the outer, unconstrained wrapper) made it span full width and
        // look misaligned from the centered text above it, esp. on wide screens.
        const inner = doc.querySelector(`.${NS}-rr-inner`) || doc;
        inner.appendChild(evSec);
      }
      // NOTE: two reader-facing sections used to render here — "Where these
      // numbers come from" (the fact sheet's WEB/MODELED/ASSUMED breakdown)
      // and "Numeric consistency audit" (the run's own defect counts). Both
      // were removed on request: they are internal quality signals, not
      // something a client should read.
      //
      // The DATA is still produced and still travels — report.provenance and
      // report.quality_audit are on the payload, in 05b_report.json, and in
      // the backend logs, and scripts/check_report_run.py reads them. Only the
      // rendering is gone, so nothing has to be recomputed to bring it back.
    } catch (e) { console.debug('[studio] evidence layer skipped:', e && e.message); }
    // Hydrate [[chart:*]] placeholders (backend emits
    // `<div class="inline-chart" data-chart="x">`) exactly like the #report
    // page: hide hosts with no data, else inject caption+canvas and render
    // from the bundled analytics payload.
    const analytics = state.realAnalytics || {};
    work.querySelectorAll('.inline-chart[data-chart]').forEach((host) => {
      const chartId = host.getAttribute('data-chart');
      if (!chartId || !hasChartData(chartId, analytics)) {
        host.style.display = 'none';
        const next = host.nextElementSibling;
        if (next && next.tagName === 'P' && (next.textContent || '').trim().startsWith('*')) {
          next.style.display = 'none';
        }
        return;
      }
      host.innerHTML = `
        <div class="inline-chart__caption">${_esc(CHART_TITLES[chartId] || chartId.toUpperCase())}</div>
        <canvas class="inline-chart__canvas"></canvas>`;
      const canvas = host.querySelector('canvas');
      requestAnimationFrame(() => {
        try { renderInlineChart(chartId, canvas, analytics); }
        catch (e) { console.warn('[studio] chart render failed:', chartId, e); }
      });
    });
    // Hydrate [[exhibit]] placeholders (backend emits
    // `<div class="inline-exhibit" data-exhibit='<json>'>` for structured
    // report-number charts: comparison / scenario_range / grouped_bars /
    // waterfall / timeseries / dumbbell / bubble_scatter / connected_scatter).
    // Same pattern as the #report page and the chart block above — parse the
    // spec, inject caption/sub, render via inline-charts.renderExhibit. A
    // bad/empty spec hides the host so the report reads cleanly.
    work.querySelectorAll('.inline-exhibit[data-exhibit]').forEach((host) => {
      let spec = null;
      try { spec = JSON.parse(host.getAttribute('data-exhibit')); } catch (e) { spec = null; }
      if (!spec || !spec.type) { host.style.display = 'none'; return; }
      const cap = spec.title ? `<div class="inline-chart__caption">${_esc(spec.title)}</div>` : '';
      const sub = spec.subtitle ? `<div class="inline-chart__sub">${_esc(spec.subtitle)}</div>` : '';
      host.innerHTML = cap + sub;
      // renderExhibit sizes its own mount div (fixed px height) and defers the
      // actual chart to an async echarts import, so — unlike the inline-chart
      // block above, which needs a frame for CSS-driven canvas sizing — it does
      // NOT need requestAnimationFrame. rAF here proved unreliable in the studio
      // container (callbacks never fired), leaving exhibits blank; call directly.
      try { renderExhibit(host, spec); }
      catch (e) { console.warn('[studio] exhibit render failed:', spec.type, e); }
    });
    // Report actions (ported from the #report page): Download PDF / Share /
    // Share needs a project that exists on THIS backend — the static
    // demo replay has none, so it's disabled there.
    const actionsRow = work.querySelector(`.${NS}-rr-actions`);
    if (actionsRow) {
      const pid = LIVE.projectId ? (state.realProjectId || LIVE.projectId) : '';
      // PDF export now lives INSIDE the Share modal (vector fast-path via the
      // backend, client-side fallback otherwise). Defined here so the modal
      // can trigger it via the onDownloadPdf callback — no toolbar button.
      const runPdfDownload = async (title) => {
        let done = false;
        if (pid) {
          try {
            let res;
            if (isShareMode()) {
              res = await fetch(withShareToken(`/api/project/${encodeURIComponent(pid)}/report.pdf`));
            } else {
              const { authFetch } = await import('../lib/api.js');
              res = await authFetch(`/api/project/${encodeURIComponent(pid)}/report.pdf`);
            }
            if (res.ok) {
              const blob = await res.blob();
              const url = URL.createObjectURL(blob);
              const a = document.createElement('a');
              a.href = url;
              a.download = `${(title.replace(/[\\/:*?"<>|]+/g, '').slice(0, 80)) || 'Loka Report'}.pdf`;
              document.body.appendChild(a);
              a.click();
              a.remove();
              setTimeout(() => URL.revokeObjectURL(url), 4000);
              done = true;
            }
          } catch (_) { /* network hiccup → client-side fallback below */ }
        }
        if (!done) {
          const { downloadElementAsPdf } = await import('../lib/report_pdf.js');
          await downloadElementAsPdf({
            sourceEl: work.querySelector(`.${NS}-rr`),
            title,
            stripSelectors: [`.${NS}-rr-actions`, `.${NS}-updated`],
          });
        }
      };
      const videoBtn = actionsRow.querySelector('[data-act="video"]');
      let videoWatcher = null;
      if (videoBtn && pid) {
        import('../components/video_modal.js').then(({ watchVideoButton }) => {
          videoWatcher = watchVideoButton({
            btn: videoBtn,
            projectId: pid,
            projectTitle: (r && r.title) || 'Loka Analysis Report',
            readonly: isShareMode(),
          });
        }).catch(() => {});
      }
      actionsRow.addEventListener('click', async (e) => {
        const btn = e.target.closest(`.${NS}-rr-abtn`);
        if (!btn || btn.disabled) return;
        const act = btn.dataset.act;
        const title = (r && r.title) || 'Loka Analysis Report';
        if (act === 'share') {
          // Share modal now hosts BOTH the read-only link and the PDF export.
          // Owner: mint/copy a link. Read-only viewer: copy the current link.
          // Either way, onDownloadPdf exposes the PDF download inside it.
          const { openShareModal } = await import('../components/share_modal.js');
          openShareModal({
            projectId: isShareMode() ? '' : pid,
            projectTitle: title,
            readonly: isShareMode(),
            shareUrl: isShareMode() ? window.location.href : '',
            onDownloadPdf: () => runPdfDownload(title),
          });
        } else if (act === 'video') {
          const { openVideoModal, applyVideoButtonState } = await import('../components/video_modal.js');
          openVideoModal({
            projectId: pid,
            projectTitle: title,
            readonly: isShareMode(),
            onStatusChange: (data) => applyVideoButtonState(videoBtn, data),
            onCloseWhileRunning: () => { if (videoWatcher) videoWatcher.triggerPoll(); },
          });
        }
      });
    }
    // Jump to top/bottom FABs (ported from the #report page) — the report
    // scrolls inside .st-rpt, so the buttons drive that pane, not the window.
    // Each is visible only when jumping that way is useful.
    const pane = work.querySelector(`.${NS}-rpt`);
    const fabs = work.querySelectorAll(`.${NS}-rr-fab`);
    if (pane && fabs.length) {
      fabs.forEach((b) => b.addEventListener('click', () => {
        pane.scrollTo({ top: b.dataset.dir === 'top' ? 0 : pane.scrollHeight, behavior: 'smooth' });
      }));
      let fabFrame = false;
      const updateFabs = () => {
        fabFrame = false;
        const nearTop = pane.scrollTop < 240;
        const nearBottom = pane.scrollHeight - pane.scrollTop - pane.clientHeight < 240;
        fabs.forEach((b) => {
          const show = b.dataset.dir === 'top' ? !nearTop : !nearBottom;
          b.classList.toggle('is-visible', show);
        });
      };
      pane.addEventListener('scroll', () => {
        if (fabFrame) return;
        fabFrame = true;
        requestAnimationFrame(updateFabs);
      }, { passive: true });
      updateFabs();
    }
    wireProgress();
    wireTabs();
  }

  // In share mode, any rail navigation LEAVES the read-only shared view — hard
  // nav to the clean URL so the ?share= token is dropped and the visitor lands
  // in the real app (their own Studio if logged in, marketing home otherwise).
  // This also avoids reusing the shared project's token for the viewer's own
  // fetches (which would 403).
  function _shareHardNav(hash) {
    try { window.location.assign(window.location.pathname + (hash || '')); }
    catch (_) { window.location.href = window.location.pathname + (hash || ''); }
  }
  el.querySelector(`#${NS}-back`).addEventListener('click', () => {
    if (isShareMode()) { _shareHardNav(''); return; }   // → marketing home, share dropped
    stopLiveRun();  // leaving the screen — halt the live pollers (backend keeps running)
    if (typeof onExit === 'function') onExit();
  });
  // Nav rail: New simulation → fresh session; profile → the Profile page;
  // a Recents item → load that (mock) finished session.
  el.querySelector(`#${NS}-newchat`).addEventListener('click', () => {
    if (isShareMode()) { _shareHardNav('#studio'); return; }   // start fresh in the real app
    goHome();
  });
  el.querySelector(`#${NS}-profile`).addEventListener('click', () => {
    // The profile pill opens the dashboard — an account-only view. Logged out,
    // pop the login modal instead of navigating into it.
    if (!requireLogin()) return;   // logged-out shared viewer → sign in, stay on the report
    if (isShareMode()) { _shareHardNav('#dashboard'); return; }  // logged in → leave to dashboard
    if (typeof onProfile === 'function') onProfile();
  });
  el.querySelector(`#${NS}-navtoggle`).addEventListener('click', () => {
    el.querySelector(`.${NS}-shell`).classList.add(`${NS}-collapsed`);
    closeNavMenu();
  });
  el.querySelector(`#${NS}-navexpand`).addEventListener('click', (e) => {
    // Stop the click bubbling to the shell's scrim-close handler below, which
    // would immediately re-collapse the drawer we're opening.
    e.stopPropagation();
    el.querySelector(`.${NS}-shell`).classList.remove(`${NS}-collapsed`);
  });
  // Mobile chat bottom sheet: the FAB opens it, the sheet header's close /
  // grabber and a scrim tap close it. Desktop ignores the class entirely
  // (the chat pane is always a visible column there).
  const _shell = el.querySelector(`.${NS}-shell`);
  const openChatSheet = () => { _shell.classList.add(`${NS}-chat-open`); };
  const closeChatSheet = () => { _shell.classList.remove(`${NS}-chat-open`); };
  // Auto-surface the conversation on mobile when it needs the user's input
  // (intake questions, the confirm card). On desktop the chat is a permanent
  // column so this is a no-op. Guard on the same breakpoint the layout uses.
  const isMobileView = () => typeof window.matchMedia === 'function'
    && window.matchMedia('(max-width:768px)').matches;
  // Never in share mode: a shared report hides the chat pane and its FAB
  // outright, so there is no sheet to open — but the class still went on the
  // shell, and the mobile scrim keys off it. The result was a finished report
  // sitting under a 42%-black veil with nothing on top of it, and no way to
  // dismiss it because the thing it was dimming for did not exist.
  function openChatSheetIfMobile() {
    if (isShareMode()) return;
    if (isMobileView()) openChatSheet();
  }
  el.querySelector(`#${NS}-chatfab`).addEventListener('click', (e) => {
    e.stopPropagation();   // don't let the scrim handler swallow the open
    openChatSheet();
  });
  el.querySelector(`#${NS}-sheetclose`).addEventListener('click', (e) => {
    e.stopPropagation();
    closeChatSheet();
  });
  el.querySelector(`.${NS}-sheet-grab`).addEventListener('click', closeChatSheet);
  // Mobile: tapping the scrim (anywhere outside the open drawer/sheet) closes it.
  el.querySelector(`.${NS}-shell`).addEventListener('click', (e) => {
    const shell = el.querySelector(`.${NS}-shell`);
    if (!window.matchMedia || !window.matchMedia('(max-width:768px)').matches) return; // desktop: no scrim
    // A handler earlier in the bubble path may have already removed the clicked
    // node from the DOM (e.g. an intake option answers and clears .st-ask-slot).
    // Such a target is DETACHED, so .closest('.st-chat') below would wrongly
    // return null and we'd treat an INSIDE click as an outside tap — closing the
    // sheet on every option press (the figure-3 bug). If the target is no longer
    // connected, it came from within whatever just re-rendered, so ignore it.
    if (e.target && e.target.isConnected === false) return;
    // Chat sheet takes priority — if it's open, an outside tap closes IT first.
    if (shell.classList.contains(`${NS}-chat-open`)) {
      if (e.target.closest(`.${NS}-chat`)) return;                     // tap inside the sheet — keep open
      if (e.target.closest(`#${NS}-chatfab`)) return;                  // the open button itself — ignore
      closeChatSheet();
      return;
    }
    if (shell.classList.contains(`${NS}-collapsed`)) return;          // nav drawer already closed
    if (e.target.closest(`.${NS}-nav`)) return;                        // click inside the rail — keep open
    if (e.target.closest(`#${NS}-navexpand`)) return;                  // the open button itself — ignore
    shell.classList.add(`${NS}-collapsed`);
    closeNavMenu();
  });
  recentsEl.addEventListener('click', (e) => {
    const more = e.target.closest(`.${NS}-nav-more`);
    if (more) { e.stopPropagation(); openNavMenu(more.dataset.more, more); return; }
    if (e.target.closest(`.${NS}-nav-rename`)) return;
    const item = e.target.closest(`.${NS}-nav-item`);
    if (!item) return;
    // Share mode (a logged-in viewer sees their own Recents): opening one of
    // their projects leaves the shared view — hard nav to the clean URL so the
    // ?share= token is dropped (else fetchProjectData reuses it and 403s).
    if (isShareMode()) { _shareHardNav(`#studio?project=${encodeURIComponent(item.dataset.session)}`); return; }
    const sess = SESSIONS.find((s) => s.id === item.dataset.session);
    if (!sess) return;
    if (sess.running) {
      state.activeSession = sess.id;
      renderRecents();
      // Work view still holds the live session → just switch back.
      if (LIVE.runId && !LIVE.stopped) { goWork(); return; }
      // The live state was replaced (another project was opened mid-run) —
      // the run itself is still executing on the backend, so REATTACH to it
      // exactly like a mid-run refresh does (cursor-0 replay catches up).
      try { history.replaceState(history.state, '', '#studio'); } catch (_) { /* iframe */ }
      reattachLiveRun().then((ok) => {
        if (!ok) {
          // Run finished (or died) while we were away — refresh the list so
          // its completed project row appears, and land on home.
          dropLiveRecent();
          loadRecents(true);
          goHome();
        }
      });
      return;
    }
    state.activeSession = sess.id;
    renderRecents();
    // Open the REAL project as a restored session (same path as the
    // Dashboard "Open report" deep link), and stamp the URL so a refresh
    // lands back on it.
    goWork();
    start();
    try { history.replaceState(history.state, '', `#studio?project=${encodeURIComponent(sess.id)}`); } catch (_) { /* iframe */ }
    restoreSession(sess.id);
  });
  // Dismiss the row menu on any outside click / scroll.
  document.addEventListener('click', (e) => {
    if (navMenuEl.classList.contains('is-open') && !navMenuEl.contains(e.target) && !e.target.closest(`.${NS}-nav-more`)) closeNavMenu();
  });
  recentsEl.addEventListener('scroll', closeNavMenu);

  // Studio is an immersive workspace: hide the global flow-nav while it's
  // active (its brand + step breadcrumb are duplicated by our own top bar)
  // and restore it on the way out. Reset the conversation on each entry.
  // Login state can change WHILE studio is open (user logs in via the modal we
  // pop on a gated action, or logs out). Re-sync the identity pill + Recents so
  // the rail reflects it live instead of staying on "Sign in" / stale data.
  const _onAuthChanged = () => { refreshNavIdentity(); loadRecents(); };

  // Returning to Studio while THIS instance still owns an in-flight run
  // (_liveRunOwned): resume it in place rather than resetting to home and
  // reattaching via the dashboard. This is the fix for "click Run → switch to
  // dashboard → switch back → the run vanished": during the planning window
  // (startRealRun's planWorkflow, before the backend run/row exists) the
  // dashboard active bucket is still empty, so a dashboard-reattach finds
  // nothing and drops the run the screen's own closure is already driving.
  // _onDeactivate halted the pollers (stopLiveRun → LIVE.stopped=true); re-arm.
  function resumeOwnedRun() {
    goWork();
    LIVE.stopped = false;   // deactivate set this true to halt the pollers — clear it
    if (LIVE.runId) {
      // Backend run already exists (started before or during the away trip) —
      // restart its pollers. LIVE wasn't wiped (no resetLive on this path), so
      // the cursor is preserved and the timeline continues / catches up.
      LIVE.active = true;
      pollLiveTimeline();
      watchLiveStatus();
    } else {
      // Still planning: startRealRun is in flight in this closure and will set
      // LIVE + start the pollers when runWorkflow returns (they run now that
      // `stopped` is cleared). Restore `pending` so the work view shows the
      // "building the world model…" step, not the mock/empty fallback.
      LIVE.pending = true;
    }
    renderWork();
    updateProgressHeader();
  }

  el._onActivate = () => {
    document.body.classList.add('st-studio-active');
    // Nav rail: expanded on desktop, collapsed (off-canvas drawer) on mobile so
    // the main content gets the full width. The rail is toggled open via
    // #st-navexpand and closed by the toggle / scrim tap.
    const shell = el.querySelector(`.${NS}-shell`);
    const isMobile = typeof window.matchMedia === 'function' && window.matchMedia('(max-width:768px)').matches;
    shell.classList.toggle(`${NS}-collapsed`, isMobile);
    // Set up the nav rail FIRST (identity + Recents) so it reflects the current
    // login state — this also drives the shared-view rail below (logged-out vs
    // logged-in). loadRecents 401s harmlessly for an anonymous viewer.
    window.addEventListener('loka:auth-changed', _onAuthChanged);
    refreshNavIdentity();
    loadRecents();
    // #studio?project=<id> (e.g. Dashboard "Open report") → rebuild that
    // project's whole session as a saved record in the WORK view. Plain
    // #studio lands on the home view, then quietly checks for a still-
    // executing run to reattach (mid-run refresh recovery); otherwise the
    // home stays up with passive real-data enrichment for the tabs.
    const m = (window.location.hash || '').match(/project=([^&]+)/);
    const pid = (m && decodeURIComponent(m[1])) || null;
    // Shared read-only link (?share=<token>): render the shared project's report
    // in the workbench (full restore — report, population, config, and the
    // Discussion with core-department highlighting, all from the share-authorized
    // bundle + timeline). The nav rail set up above shows the normal login-state
    // chrome, so it reads as a real Studio rather than a stripped shell.
    if (isShareMode() && pid) {
      el.classList.add(`${NS}-share`);
      goWork();
      start();
      restoreSession(pid, { landingTab: 'report' });
      return;
    }
    // Logged out → never load real/anon project data (restore, reattach, or
    // the passive loadRealData enrichment all hit ALLOW_ANON and would surface
    // shared anonymous projects). Just land on the clean home view; any action
    // there (send / profile) pops the login modal.
    if (!isLoggedIn()) {
      goHome();
    } else if (pid) {
      goWork();
      start();
      restoreSession(pid);
    } else if (_liveRunOwned) {
      // A run started in THIS instance is still live (or just finished) —
      // resume it in place. Covers the planning window where the dashboard
      // bucket has no row yet, so the reattach branch below would lose it.
      resumeOwnedRun();
    } else {
      goHome();
      reattachLiveRun().then((ok) => { if (!ok) loadRealData(); });
    }
  };
  // ── Info tooltips ──────────────────────────────────────────────────────
  // A body-level fixed tooltip for .st-info icons. A pure-CSS ::after gets
  // clipped by the scrollable config/review card (overflow-y:auto); a fixed
  // node in <body> escapes every overflow ancestor. Delegated on `el`, so it
  // covers every .st-info the studio renders (intake config step + Config tab).
  let _infoTip = null;
  function showInfoTip(icon) {
    if (!_infoTip) { _infoTip = document.createElement('div'); _infoTip.className = `${NS}-infotip`; document.body.appendChild(_infoTip); }
    _infoTip.textContent = icon.getAttribute('data-tip') || '';
    _infoTip.style.display = 'block';
    const r = icon.getBoundingClientRect();
    const tw = _infoTip.offsetWidth, th = _infoTip.offsetHeight;
    let top = r.top - th - 8;              // prefer above the icon
    if (top < 8) top = r.bottom + 8;       // flip below when there's no room
    const left = Math.min(Math.max(8, r.left - 4), window.innerWidth - tw - 8);
    _infoTip.style.left = `${left}px`;
    _infoTip.style.top = `${top}px`;
  }
  function hideInfoTip() { if (_infoTip) _infoTip.style.display = 'none'; }
  const _tipHit = (e) => (e.target.closest ? e.target.closest(`.${NS}-info, .${NS}-node--tip`) : null);
  el.addEventListener('mouseover', (e) => { const i = _tipHit(e); if (i) showInfoTip(i); });
  el.addEventListener('mouseout', (e) => { if (_tipHit(e)) hideInfoTip(); });
  el.addEventListener('focusin', (e) => { const i = _tipHit(e); if (i) showInfoTip(i); });
  el.addEventListener('focusout', (e) => { if (_tipHit(e)) hideInfoTip(); });

  el._onDeactivate = () => {
    document.body.classList.remove('st-studio-active');
    window.removeEventListener('loka:auth-changed', _onAuthChanged);
    stopLiveRun();  // screen deactivated — halt the live pollers (backend keeps running; re-entry reattaches)
    stopObservatoryFollow();   // never leave a trace poll running off-screen
    clearInterval(simTimer);
    clearInterval(popTimer);
    if (agentDripTimer) { clearInterval(agentDripTimer); agentDripTimer = null; }
    clearKGTimers();
    teardownKG();
    teardownSparkles();
    hideInfoTip();
  };

  return el;
}

function _esc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

// Visible text of an HTML fragment, whitespace-collapsed and lowercased.
// Parsed into an inert <template> (same trick as _sanitizeHtml) so nothing
// loads or executes on the way to the string.
function _plainText(html) {
  const tpl = document.createElement('template');
  tpl.innerHTML = String(html == null ? '' : html);
  return (tpl.content.textContent || '').replace(/\s+/g, ' ').trim().toLowerCase();
}

// True when two strings say substantially the same thing. Plain containment
// is too eager on its own — a two-word subtitle sits inside almost any
// abstract — so the shorter string also has to dominate the longer one.
function _saysTheSame(a, b) {
  if (!a || !b) return false;
  const [short, long] = a.length <= b.length ? [a, b] : [b, a];
  return long.includes(short) && short.length / long.length >= 0.6;
}

// Whitelist HTML sanitizer for backend/LLM-generated report bodies (s.body,
// r.abstract). Those are "pre-rendered HTML" (build_report_payload in
// data_adapter.py emits <strong>/<em>/<code>/<p>/<table>/<ul>/<ol>/<li>/
// <blockquote>/<a> + a couple of styled wrappers) — so we CAN'T just _esc them
// (that would show raw tags). Instead we parse into a detached document and
// keep only whitelisted tags/attributes, dropping <script>/<iframe>/event
// handlers/javascript: URLs. This is the missing sanitization layer that made
// report bodies an XSS sink (they derive transitively from the user scenario).
const _SANITIZE_ALLOWED_TAGS = new Set([
  'p', 'br', 'strong', 'b', 'em', 'i', 'u', 'code', 'pre', 'span', 'div',
  'ul', 'ol', 'li', 'blockquote', 'a', 'table', 'thead', 'tbody', 'tr',
  'th', 'td', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'hr', 'sup', 'sub',
  'details', 'summary',
]);
// Attributes kept per tag. `style`/`class` are cosmetic-only and safe to keep
// (CSP blocks any expression()-style vector); href is re-validated below. Any
// `data-*` attribute is allowed too — they're inert data carriers (never
// executable) and the report body relies on them (data-chart hydrates inline
// charts, data-source tags [WEB]/[SIM] blockquotes). Stripping data-chart was
// a regression that left empty chart placeholder boxes in the report.
const _SANITIZE_ALLOWED_ATTRS = new Set(['class', 'style', 'href', 'title', 'colspan', 'rowspan']);
const _isAllowedAttr = (name) => _SANITIZE_ALLOWED_ATTRS.has(name) || name.startsWith('data-');
function _sanitizeHtml(dirty) {
  const str = String(dirty == null ? '' : dirty);
  if (!str) return '';
  const tpl = document.createElement('template');
  tpl.innerHTML = str;               // parsed inert — no scripts run, no resources load
  const walk = (node) => {
    // Iterate over a static copy: we mutate childNodes as we go.
    [...node.childNodes].forEach((child) => {
      if (child.nodeType === 1) {     // ELEMENT
        const tag = child.tagName.toLowerCase();
        if (!_SANITIZE_ALLOWED_TAGS.has(tag)) {
          // Disallowed element (script/iframe/img/…): drop it entirely,
          // keeping its text children so wording survives.
          const text = document.createTextNode(child.textContent || '');
          child.replaceWith(text);
          return;
        }
        // Strip every attribute not on the whitelist (kills on*=handlers).
        [...child.attributes].forEach((attr) => {
          const name = attr.name.toLowerCase();
          if (!_isAllowedAttr(name)) { child.removeAttribute(attr.name); return; }
          if (name === 'href') {
            // Only http(s)/mailto/anchors — blocks javascript:/data: URLs.
            const v = (attr.value || '').trim().toLowerCase();
            if (!/^(https?:|mailto:|#|\/)/.test(v)) child.removeAttribute(attr.name);
          }
        });
        walk(child);
      } else if (child.nodeType !== 3) {
        // Comments / CDATA / etc. — remove (only elements + text survive).
        child.remove();
      }
    });
  };
  walk(tpl.content);
  return tpl.innerHTML;
}

function _injectStyles() {
  if (document.getElementById(NS + '-style')) return;
  const s = document.createElement('style');
  s.id = NS + '-style';
  s.textContent = PERSONAL_CSS + `
  .flow-screen--studio{
    --st-paper:#eeeeef; --st-card:#ffffff; --st-nav:#f4f4f6; --st-ink:#16171d; --st-mut:#6a6f7c;
    --st-line:#e4e5e9; --st-line-soft:#ededf0; --st-accent:#2547f4; --st-accent-soft:#8497ff;
    --st-accent-bg:#eef1fb; --st-ok:#16a34a; --st-warn:#c2790b;
    position:absolute; inset:0; background:var(--st-paper);
    font-family:'Inter Tight',Inter,system-ui,sans-serif; color:var(--st-ink);
    display:flex; flex-direction:column;
    /* Height from the VISIBLE viewport, not from #app.
       #app is min-height:100vh, and on a phone 100vh is the height with the
       address bar HIDDEN -- a constant that ignores whether the bar is
       actually on screen. Studio stretches to #app via inset:0, so with the
       bar showing the shell ran taller than the visible area and anything
       pinned to its bottom went under the fold: the nav drawer's "Sign in"
       footer could only be reached by scrolling the bar away first.
       dvh tracks the browser chrome, so the drawer always ends where the
       screen does. The vh line stays as the fallback for anything that does
       not know dvh; the second declaration simply wins where it does. */
    /* min-height MUST come with it. .screen sets min-height:100vh at the
       same specificity, and used height is max(min-height, height) -- so
       with the address bar showing, 100vh > 100dvh and the min-height floor
       silently put the screen straight back to 100vh. Setting height alone
       changed nothing at all, which is exactly how it behaved. */
    height:100vh;     min-height:100vh;
    height:100dvh;    min-height:100dvh;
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

  /* App shell: nav rail | (chat + workbench) */
  .st-shell{position:relative; flex:1; width:100%; display:flex; min-height:0;}
  /* min-width:0 + max-width: real project titles are long nowrap lines —
     without the cap the flex min-content blows the rail past its 256px
     basis and the per-item ellipsis never engages. */
  .st-nav{flex:0 0 256px; max-width:256px; min-width:0; background:var(--st-nav); border-right:1px solid var(--st-line);
    display:flex; flex-direction:column; padding:14px 12px 12px; min-height:0; transition:flex-basis .18s ease;}
  .st-nav-head{display:flex; align-items:center; justify-content:space-between; gap:6px; padding:2px 4px 0; margin-bottom:16px;}
  .st-nav-logo{display:flex; align-items:center; gap:9px; background:none; border:0; cursor:pointer; font:inherit;
    font-weight:700; font-size:1.08rem; letter-spacing:-.01em; color:var(--st-ink); padding:2px; min-width:0;}
  .st-nav-mark{flex:none; width:24px; height:24px; border-radius:8px; background:linear-gradient(135deg,var(--st-accent),var(--st-accent-soft));
    box-shadow:0 2px 8px rgba(37,71,244,.28);}
  .st-nav-icon{flex:none; width:30px; height:30px; display:grid; place-items:center; border:0; border-radius:8px; background:none;
    color:var(--st-mut); cursor:pointer; transition:.12s;}
  .st-nav-icon svg{width:18px; height:18px;}
  .st-nav-icon:hover{background:rgba(20,22,32,.06); color:var(--st-ink);}
  .st-nav-new{display:flex; align-items:center; gap:9px; width:100%; padding:9px 10px; border:0; border-radius:9px;
    background:none; font:inherit; font-size:.82rem; font-weight:500; color:var(--st-ink); cursor:pointer; transition:background .12s; margin-bottom:6px;}
  .st-nav-new svg{flex:none; width:16px; height:16px; color:var(--st-mut); transition:transform .25s cubic-bezier(.34,1.56,.64,1), color .12s;}
  .st-nav-new:hover{background:rgba(20,22,32,.05);}
  .st-nav-new:hover svg{color:var(--st-accent); transform:rotate(90deg);}
  .st-nav-new:active svg{transform:rotate(90deg) scale(.85);}
  .st-nav-scroll{flex:1; min-height:0; overflow-y:auto; overflow-x:hidden; display:flex; flex-direction:column; gap:1px; padding-top:6px;
    scrollbar-width:thin; scrollbar-color:transparent transparent;}
  .st-nav-scroll:hover{scrollbar-color:rgba(20,22,32,.18) transparent;}
  /* Overlay-style: transparent track (no white gutter), and the thumb's border
     is transparent + clipped to the padding box so there's no white edge — it
     only appears while hovering the list. */
  .st-nav-scroll::-webkit-scrollbar{width:8px;}
  .st-nav-scroll::-webkit-scrollbar-track{background:transparent;}
  .st-nav-scroll::-webkit-scrollbar-thumb{background:transparent; border-radius:99px; border:2px solid transparent; background-clip:padding-box;}
  .st-nav-scroll:hover::-webkit-scrollbar-thumb{background:rgba(20,22,32,.2); background-clip:padding-box;}
  .st-nav-lbl{font-size:.62rem; font-weight:600; letter-spacing:.03em; color:var(--st-mut); padding:12px 10px 4px;}
  .st-nav-lbl:first-child{padding-top:2px;}
  .st-nav-item{position:relative; display:flex; align-items:center; width:100%; padding:8px 10px; border:0;
    border-radius:8px; background:none; cursor:pointer; font:inherit; transition:background .1s;}
  .st-nav-item:hover{background:rgba(20,22,32,.05);}
  .st-nav-item.is-on{background:var(--st-accent-bg);}
  .st-nav-item b{flex:1; min-width:0; font-size:.78rem; font-weight:500; color:var(--st-ink); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; text-align:left;}
  .st-nav-item.is-on b{color:var(--st-accent); font-weight:600;}
  .st-nav-live{flex:none; width:8px; height:8px; border-radius:50%; background:var(--st-ok);
    margin-left:6px; animation:st-blink 1.4s ease infinite;}
  /* In-app confirm dialog (replaces window.confirm). */
  .st-cfm-overlay{position:absolute; inset:0; z-index:90; background:rgba(16,17,22,.38);
    display:flex; align-items:center; justify-content:center; animation:st-fade .14s ease;}
  .st-cfm{width:min(440px, calc(100% - 48px)); background:var(--st-card); border-radius:14px;
    box-shadow:0 24px 64px rgba(16,17,22,.24), 0 4px 14px rgba(16,17,22,.12); padding:1.15rem 1.25rem 1rem;}
  .st-cfm-title{font-family:'Source Serif 4',Georgia,serif; font-size:1.05rem; font-weight:600; color:var(--st-ink); margin-bottom:.45rem;}
  .st-cfm-body{font-size:.85rem; line-height:1.55; color:var(--st-mut); margin-bottom:1rem;}
  .st-cfm-actions{display:flex; justify-content:flex-end; gap:.55rem;}
  .st-cfm-btn{font:inherit; font-size:.83rem; font-weight:500; padding:.45rem .95rem; border-radius:9px;
    border:1px solid var(--st-line); background:var(--st-card); color:var(--st-ink); cursor:pointer;
    transition:background .14s ease, filter .14s ease;}
  .st-cfm-btn:hover{background:var(--st-paper);}
  .st-cfm-btn--primary{background:var(--st-accent); border-color:var(--st-accent); color:#fff;}
  .st-cfm-btn--primary:hover{background:var(--st-accent); filter:brightness(1.08);}
  .st-cfm-btn--danger{background:#dc2626; border-color:#dc2626; color:#fff;}
  .st-cfm-btn--danger:hover{background:#dc2626; filter:brightness(1.08);}
  .st-nav-skel{height:14px; margin:7px 10px; border-radius:6px;
    background:linear-gradient(90deg, rgba(20,22,32,.06) 25%, rgba(20,22,32,.11) 50%, rgba(20,22,32,.06) 75%);
    background-size:200% 100%; animation:st-skel 1.2s linear infinite;}
  @keyframes st-skel{from{background-position:200% 0;}to{background-position:-200% 0;}}
  .st-nav-more{flex:none; width:24px; height:24px; margin-right:-4px; display:grid; place-items:center; border:0; border-radius:6px;
    background:none; color:var(--st-mut); cursor:pointer; opacity:0; transition:opacity .12s, background .12s, color .12s;}
  .st-nav-more svg{width:16px; height:16px;}
  .st-nav-item:hover .st-nav-more{opacity:1;}
  .st-nav-more:hover{background:rgba(0,0,0,.06); color:var(--st-ink);}
  .st-nav-rename{flex:1; min-width:0; font:inherit; font-size:.83rem; color:var(--st-ink); border:1px solid var(--st-accent);
    border-radius:6px; padding:2px 6px; background:#fff; outline:none;}
  /* row menu (Pin / Rename / Delete) */
  .st-nav-menu{position:fixed; z-index:80; display:none; min-width:150px; background:var(--st-card); border:1px solid var(--st-line);
    border-radius:11px; box-shadow:0 12px 32px rgba(16,17,22,.16); padding:5px;}
  .st-nav-menu.is-open{display:block; animation:st-fade .12s ease;}
  .st-nav-menu button{display:flex; align-items:center; width:100%; text-align:left; font:inherit; font-size:.8rem; color:var(--st-ink);
    background:none; border:0; border-radius:7px; padding:8px 10px; cursor:pointer;}
  .st-nav-menu button:hover{background:var(--st-paper);}
  .st-nav-menu button.is-danger{color:#dc2626;}
  .st-nav-menu button.is-danger:hover{background:rgba(220,38,38,.08);}
  .st-nav-user{display:flex; align-items:center; gap:10px; width:100%; padding:8px 10px; border:0; border-radius:10px;
    background:none; cursor:pointer; font:inherit; transition:.12s; margin-top:8px;}
  .st-nav-user:hover{background:rgba(20,22,32,.05);}
  .st-nav-ava{flex:none; width:30px; height:30px; border-radius:50%; display:grid; place-items:center;
    background:linear-gradient(135deg,var(--st-accent),var(--st-accent-soft)); color:#fff; font-weight:700; font-size:.78rem;}
  .st-nav-uinfo{flex:1; min-width:0; display:flex; flex-direction:column; text-align:left;}
  .st-nav-uinfo b{font-size:.82rem; font-weight:600; color:var(--st-ink);}
  .st-nav-uinfo span{font-size:.66rem; color:var(--st-mut);}
  .st-nav-uchev{flex:none; width:15px; height:15px; color:var(--st-mut);}
  /* collapsed: hide the whole rail; only a floating expand button remains */
  .st-collapsed .st-nav{display:none;}
  .st-navexpand{position:absolute; top:14px; left:14px; z-index:30; width:32px; height:32px; display:none;
    place-items:center; border:0; border-radius:9px; background:transparent; color:var(--st-mut); cursor:pointer;
    transition:background .16s ease, color .16s ease, transform .12s ease;}
  .st-navexpand svg{width:18px; height:18px; transition:transform .18s ease;}
  .st-navexpand:hover{background:rgba(20,22,32,.07); color:var(--st-ink);}
  .st-navexpand:hover svg{transform:translateX(1px);}
  .st-navexpand:active{transform:scale(.9);}
  .st-collapsed .st-navexpand{display:grid; animation:st-fade .2s ease;}

  /* Chat FAB + bottom-sheet header — mobile-only. Hidden on desktop (the
     conversation is a permanent left column there); switched on inside the
     max-width:768px block. */
  .st-chatfab{display:none;}
  .st-sheet-head{display:none;}

  .st-body{flex:1; min-width:0; display:grid; grid-template-columns:520px 1fr; min-height:0; background:var(--st-paper); position:relative;}
  /* Home landing mode — big input + pills + demo; the two-pane is hidden. */
  .st-home{display:none;}
  .st-body--home{display:block; overflow-y:auto; background:var(--st-paper);}
  .st-body--home > .st-chat, .st-body--home > .st-work{display:none;}
  .st-body--home > .st-home{display:flex;}
  /* Shared read-only view (?share=<token>): KEEP the login-state nav rail so it
     reads as a real Studio — logged-out rail (brand + New simulation + "Sign in
     to run simulations") for anonymous viewers, full rail (avatar + Recents)
     for logged-in ones. Hide only the conversation pane + composer (a read-only
     viewer can't chat) and let the workbench fill. The rail's own "Loka World"
     brand replaces the injected share banner (hidden below). */
  #screen-studio.st-share .st-chat,
  #screen-studio.st-share .st-chatfab{display:none !important;}
  #screen-studio.st-share .st-body{grid-template-columns:1fr;}
  #screen-studio.st-share .st-work{margin:16px;}
  body.st-studio-active .loka-share-banner{display:none;}   /* rail brand covers it — no double top bar */
  .st-home{padding:clamp(44px,12vh,124px) 5vw 6vh; flex-direction:column; justify-content:flex-start; align-items:center; min-height:100%; box-sizing:border-box;}
  .st-home{background-image:radial-gradient(rgba(16,17,22,.085) 1px, transparent 1px); background-size:22px 22px; padding:clamp(28px,5.5vh,64px) 4vw 6vh;}
  .st-home-in{width:100%; max-width:920px; margin:0 auto; display:flex; flex-direction:column; align-items:center; text-align:center;}
  .st-pg-kicker{display:inline-flex; align-items:center; gap:8px; padding:6px 12px; border-radius:999px; background:#fff; border:1px solid var(--st-line); font-family:'JetBrains Mono',monospace; font-size:.66rem; letter-spacing:.08em; color:var(--st-mut); margin-bottom:14px; box-shadow:0 4px 14px rgba(16,17,22,.04);}
  .st-pg-live{width:7px; height:7px; border-radius:50%; background:#10b981; box-shadow:0 0 0 4px rgba(16,185,129,.18);}
  .st-pg-sub{max-width:600px; margin:12px 0 0; font-size:.96rem; color:var(--st-mut); line-height:1.55;}
  .st-pg-sub strong{color:var(--st-ink); font-weight:600;}

  .st-pg-modes{display:grid; grid-template-columns:1fr 1fr; gap:12px; width:100%; max-width:660px; margin:22px 0 0;}
  .st-pg-mode{display:flex; align-items:center; gap:12px; text-align:left; padding:12px 15px; border-radius:14px; border:1px solid var(--st-line); background:rgba(255,255,255,.78); cursor:pointer; transition:all .18s ease;}
  .st-pg-mode:hover{border-color:#b8bcc8; background:#fff; transform:translateY(-1px);}
  .st-pg-mode.is-on{border-color:var(--st-ink); background:#fff; box-shadow:0 10px 26px rgba(16,17,22,.08);}
  .st-pg-mode-ico{width:34px; height:34px; border-radius:10px; display:grid; place-items:center; background:var(--st-paper); font-size:1rem; color:var(--st-ink); flex:none;}
  .st-pg-mode.is-on .st-pg-mode-ico{background:var(--st-ink); color:#fff;}
  .st-pg-mode-txt{display:flex; flex-direction:column; gap:2px;}
  .st-pg-mode-txt b{font-size:.88rem; color:var(--st-ink); font-weight:600;}
  .st-pg-mode-txt em{font-style:normal; font-size:.75rem; color:var(--st-mut);}

  .st-cast-wrap{width:100%; max-width:820px; margin:14px 0 0; text-align:left;}
  .st-cast-bar{display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; padding:8px 12px; border-radius:12px; background:rgba(255,255,255,.72); border:1px solid var(--st-line);}
  .st-cast-lbl{font-family:'JetBrains Mono',monospace; font-size:.66rem; letter-spacing:.08em; color:var(--st-mut);}
  .st-cast-tabs{display:flex; gap:6px; flex-wrap:wrap;}
  .st-cast-tab{display:inline-flex; align-items:center; gap:6px; padding:6px 12px; border-radius:999px; border:1px solid transparent; background:transparent; font:inherit; font-size:.78rem; font-weight:500; color:var(--st-mut); cursor:pointer; transition:.15s;}
  .st-cast-tab:hover{color:var(--st-ink); background:rgba(16,17,22,.04);}
  .st-cast-tab.is-on{background:var(--st-ink); color:#fff; border-color:var(--st-ink);}
  .st-twin-dot{width:7px; height:7px; border-radius:50%; background:#3a5cff;}
  .st-cast-tab.is-on .st-twin-dot{background:#60a5fa; box-shadow:0 0 8px #60a5fa;}
  .st-cast-chip{font-family:'JetBrains Mono',monospace; font-size:.62rem; padding:2px 6px; border-radius:999px; background:rgba(58,92,255,.12); color:#3a5cff;}
  .st-cast-tab.is-on .st-cast-chip{background:rgba(255,255,255,.16); color:#e2e8f0;}

  .st-twin-panel{margin-top:8px; padding:14px 16px; border-radius:14px; background:#fff; border:1px solid rgba(58,92,255,.28); box-shadow:0 10px 26px rgba(58,92,255,.07);}
  .st-twin-head{display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; padding-bottom:10px; border-bottom:1px solid var(--st-line-soft);}
  .st-twin-id{display:flex; align-items:center; gap:10px;}
  .st-twin-ava{width:32px; height:32px; border-radius:10px; background:linear-gradient(135deg,#101116,#3a5cff); color:#fff; font-family:'JetBrains Mono',monospace; font-size:.72rem; font-weight:700; display:grid; place-items:center;}
  .st-twin-id b{display:block; font-size:.84rem; color:var(--st-ink);}
  .st-twin-sum{display:block; font-size:.74rem; color:#3a5cff; font-weight:500;}
  .st-twin-sync{font-family:'JetBrains Mono',monospace; font-size:.68rem; color:var(--st-ink); text-decoration:none; padding:5px 10px; border-radius:8px; border:1px solid var(--st-line); transition:.15s;}
  .st-twin-sync:hover{border-color:var(--st-ink); background:var(--st-paper);}
  .st-twin-sliders{display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-top:12px;}
  .st-twin-sliders label{display:flex; flex-direction:column; gap:6px; font-size:.72rem; color:var(--st-mut);}
  .st-twin-sliders label span{display:flex; justify-content:space-between; align-items:center;}
  .st-twin-sliders label b{color:var(--st-ink); font-family:'JetBrains Mono',monospace; font-size:.7rem;}
  .st-twin-sliders input[type="range"]{width:100%; accent-color:#3a5cff; cursor:pointer; margin:0;}
  .st-runway-pills{display:flex; gap:4px;}
  .st-rpill{flex:1; padding:4px 0; border-radius:6px; border:1px solid var(--st-line); background:var(--st-paper); font-family:'JetBrains Mono',monospace; font-size:.66rem; color:var(--st-ink); cursor:pointer;}
  .st-rpill.is-on{background:var(--st-ink); color:#fff; border-color:var(--st-ink);}

  .st-pg-box{max-width:820px; margin:14px 0 0 !important; padding:14px 18px 14px !important; border-radius:18px !important; border:1.5px solid rgba(16,17,22,.16) !important; box-shadow:0 14px 36px rgba(16,17,22,.07) !important;}
  .st-pg-box.is-flash{animation:st-pg-pulse .45s ease;}
  @keyframes st-pg-pulse{0%{box-shadow:0 0 0 0 rgba(58,92,255,.35);}100%{box-shadow:0 14px 36px rgba(16,17,22,.07);}}
  .st-pg-box-top{display:flex; align-items:center; justify-content:space-between; margin-bottom:6px;}
  .st-pg-whatif{font-family:'JetBrains Mono',monospace; font-size:.68rem; font-weight:600; letter-spacing:.1em; color:#3a5cff; background:rgba(58,92,255,.09); padding:3px 8px; border-radius:6px;}
  .st-pg-dice{border:1px solid var(--st-line); background:var(--st-paper); color:var(--st-ink); font:inherit; font-size:.76rem; font-weight:500; padding:5px 11px; border-radius:999px; cursor:pointer; transition:.15s;}
  .st-pg-dice:hover{border-color:var(--st-ink); background:#fff; transform:translateY(-1px);}
  .st-pg-bar{justify-content:space-between !important; gap:12px; flex-wrap:wrap; padding-top:10px; border-top:1px solid var(--st-line-soft);}
  .st-pg-chips{display:flex; align-items:center; gap:6px; flex-wrap:wrap;}
  .st-pg-chips-lbl{font-family:'JetBrains Mono',monospace; font-size:.66rem; color:var(--st-mut); text-transform:uppercase;}
  .st-pg-chip{padding:4px 9px; border-radius:999px; border:1px solid var(--st-line); background:transparent; font-family:'JetBrains Mono',monospace; font-size:.68rem; color:var(--st-ink); cursor:pointer; transition:.14s;}
  .st-pg-chip:hover{background:var(--st-ink); color:#fff; border-color:var(--st-ink);}
  .st-pg-send{width:auto !important; padding:0 16px !important; gap:6px; display:inline-flex !important; align-items:center; font-family:'JetBrains Mono',monospace; font-size:.74rem !important; font-weight:600; letter-spacing:.04em; text-transform:uppercase; border-radius:10px !important;}

  .st-pg-deck-head{width:100%; display:flex; align-items:baseline; justify-content:space-between; gap:12px; margin:28px 0 12px; flex-wrap:wrap;}
  .st-pg-deck-head span{font-family:'JetBrains Mono',monospace; font-size:.7rem; letter-spacing:.09em; color:var(--st-ink); font-weight:600;}
  .st-pg-deck-head em{font-style:normal; font-size:.78rem; color:var(--st-mut);}
  .st-pg-deck{width:100%; display:grid; grid-template-columns:repeat(3,1fr); gap:14px; text-align:left;}
  .st-pg-card{display:flex; flex-direction:column; padding:16px 16px 14px; border-radius:14px; background:#fff; border:1px solid var(--st-line); cursor:pointer; transition:transform .22s ease, box-shadow .22s ease, border-color .22s ease;}
  .st-pg-card:hover{transform:translateY(-3px); border-color:var(--st-ink); box-shadow:0 16px 32px rgba(16,17,22,.08);}
  .st-pg-card-top{display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:10px;}
  .st-pg-tag{font-family:'JetBrains Mono',monospace; font-size:.62rem; letter-spacing:.07em; padding:3px 7px; border-radius:5px; background:var(--st-paper); color:var(--st-ink); font-weight:600;}
  .st-pg-badge{font-family:'JetBrains Mono',monospace; font-size:.64rem; color:#3a5cff; font-weight:600;}
  .st-pg-card h3{font-family:'Cormorant Garamond','Source Serif 4',Georgia,serif; font-size:1.3rem; font-weight:500; line-height:1.18; color:var(--st-ink); margin:0 0 8px;}
  .st-pg-cast{margin:0; font-size:.76rem; color:var(--st-mut); line-height:1.45;}
  .st-pg-card-foot{display:flex; justify-content:space-between; align-items:center; gap:8px; margin-top:auto; padding-top:12px; border-top:1px solid var(--st-line-soft); margin-top:14px;}
  .st-pg-use{font-family:'JetBrains Mono',monospace; font-size:.68rem; font-weight:600; color:var(--st-ink);}
  .st-pg-study{font-family:'JetBrains Mono',monospace; font-size:.64rem; color:var(--st-mut); text-decoration:none;}
  .st-pg-study:hover{color:#3a5cff; text-decoration:underline;}

  .st-pg-replay{width:100%; margin:22px 0 0; padding:14px 18px; border-radius:14px; background:rgba(255,255,255,.78); border:1px solid var(--st-line); display:flex; align-items:center; justify-content:space-between; gap:16px; flex-wrap:wrap; text-align:left;}
  .st-pg-replay-txt{display:flex; align-items:center; gap:10px; flex-wrap:wrap; font-size:.84rem; color:var(--st-mut);}
  .st-pg-replay-txt b{color:var(--st-ink);}
  .st-pg-replay .st-demo-play{margin-top:0 !important;}
  @media (max-width:860px){
    .st-pg-modes{grid-template-columns:1fr;}
    .st-twin-sliders{grid-template-columns:1fr 1fr;}
    .st-pg-deck{grid-template-columns:1fr;}
  }
  .st-home-title{font-family:'Cormorant Garamond','Source Serif 4',Georgia,serif; font-weight:400; font-size:clamp(2rem,3.2vw,2.9rem); line-height:1.08; letter-spacing:-.02em; color:var(--st-ink); margin:0;}
  .st-home-modes{justify-content:center; margin:24px 0 0; padding:0;}
  .st-home-modes + .st-home-box{margin-top:14px;}
  .st-home-box{width:100%; margin:32px 0 0; background:var(--st-card); border:1px solid var(--st-line); border-radius:16px;
    padding:16px 16px 12px; box-shadow:0 8px 30px rgba(16,17,22,.05); transition:border-color .15s, box-shadow .15s;}
  .st-home-box:focus-within{border-color:#c9cdd6; box-shadow:0 12px 34px rgba(16,17,22,.09);}
  /* The line box is pinned to a whole pixel and both bounds are multiples of
     it, so the last visible line is never sliced through the middle. It used
     to be line-height:1.55 (= 24.8px at the 16px root) against a 160px cap
     written in JS: 6.45 lines, which cut the 7th line at 45% of its height on
     every prompt long enough to scroll. 3 lines resting, 7 before it scrolls.
     max-height lives here and nowhere else — the JS only measures. */
  .st-home-box textarea{width:100%; resize:none; border:0; background:transparent; outline:none; font:inherit; font-size:1rem;
    color:var(--st-ink); line-height:25px; min-height:75px; max-height:175px;
    /* Room between the last glyph and the scrollbar, reserved whether or not
       one is showing, so the text does not shift sideways as it appears. */
    padding-right:10px; scrollbar-width:thin; scrollbar-color:#c9cdd6 transparent;}
  .st-home-box textarea::-webkit-scrollbar{width:8px;}
  .st-home-box textarea::-webkit-scrollbar-track{background:transparent;}
  .st-home-box textarea::-webkit-scrollbar-thumb{background:#d6d8de; border-radius:99px; border:2px solid transparent; background-clip:content-box;}
  .st-home-box textarea:hover::-webkit-scrollbar-thumb{background:#c2c5ce; background-clip:content-box;}
  .st-home-box textarea::placeholder{color:var(--st-mut);}
  .st-home-bar{display:flex; align-items:center; justify-content:flex-end; margin-top:10px;}
  .st-home-send{width:36px; height:36px; border:0; border-radius:10px; background:#d6d8de; color:#fff; cursor:default;
    display:grid; place-items:center; font-size:1.05rem; transition:background .16s ease, filter .12s ease;}
  .st-home-send.is-ready{background:var(--st-accent); cursor:pointer;}
  .st-home-send.is-ready:hover{filter:brightness(1.07);}
  .st-home-send i{font-style:normal;}
  .st-home-pills{display:flex; flex-wrap:nowrap; justify-content:center; gap:8px; margin:22px 0 0; width:100%;}
  .st-pill{display:inline-flex; align-items:center; gap:7px; padding:8px 13px; border:1px solid var(--st-line); border-radius:999px;
    background:var(--st-card); font:inherit; font-size:.8rem; font-weight:500; color:var(--st-ink); cursor:pointer; white-space:nowrap; transition:.14s;}
  .st-pill svg{width:15px; height:15px; flex:none; color:var(--st-mut);}
  .st-pill:hover{background:rgba(20,22,32,.06); border-color:var(--st-line);}
  .st-pill.is-on{background:var(--st-ink); border-color:var(--st-ink); color:#fff;}
  .st-pill.is-on svg{color:#fff;}
  .st-egs{width:100%; margin:16px 0 0; display:flex; flex-direction:column; gap:6px; animation:st-fade .18s ease;}
  .st-eg{display:flex; align-items:center; justify-content:space-between; gap:12px; width:100%; text-align:left; padding:11px 14px;
    border:0; border-radius:9px; background:transparent; font:inherit; font-size:.86rem; color:var(--st-ink); cursor:pointer; transition:background .12s;}
  .st-eg i{flex:none; font-style:normal; color:var(--st-mut); transition:transform .12s, color .12s;}
  .st-eg:hover{background:rgba(20,22,32,.05);}
  .st-eg:hover i{color:var(--st-ink); transform:translateX(3px);}
  .st-home-demo{width:100%; margin:34px 0 0; min-height:238px; border:1px solid var(--st-line); border-radius:16px;
    background:var(--st-card); padding:0; overflow:hidden; text-align:left; display:flex; align-items:stretch;
    box-shadow:0 8px 30px rgba(16,17,22,.05);}
  .st-demo-fig{flex:none; width:300px; padding:24px 26px 0; display:flex; align-items:flex-start; justify-content:center; overflow:hidden;
    background:linear-gradient(140deg,var(--st-accent-bg),#f2f3fb 62%,var(--st-card)); border-right:1px solid var(--st-line);}
  /* miniature report page — scaled like a captured document, clipped at bottom */
  .st-rep{width:100%; background:#fff; border:1px solid var(--st-line); border-radius:8px 8px 0 0; padding:12px 13px 0;
    box-shadow:0 12px 30px rgba(16,17,22,.14); display:flex; flex-direction:column; gap:8px;}
  .st-rep-kick{font-family:'JetBrains Mono',monospace; font-size:.48rem; letter-spacing:.06em; text-transform:uppercase; color:var(--st-mut);}
  .st-rep-title2{font-family:'Source Serif 4',Georgia,serif; font-size:.76rem; font-weight:600; color:var(--st-ink); line-height:1.15;}
  .st-rep-para{display:flex; flex-direction:column; gap:4px;}
  .st-rep-para i{height:4px; border-radius:2px; background:var(--st-line);}
  .st-rep-para i.st-sh{width:60%;}
  .st-rep-chart{margin:1px 0;}
  .st-rep-chart svg{width:100%; height:auto; display:block;}
  .st-rep-tbl{display:flex; flex-direction:column;}
  .st-rep-trow{display:flex; align-items:center; justify-content:space-between; gap:8px; font-size:.55rem; padding:3.5px 0; border-top:1px solid var(--st-line-soft); color:var(--st-mut);}
  .st-rep-trow b{color:var(--st-ink); font-weight:600; font-variant-numeric:tabular-nums;}
  .st-demo-body{flex:1; min-width:0; display:flex; flex-direction:column; justify-content:center; gap:10px; padding:22px 24px;}
  .st-demo-body h3{font-family:'Source Serif 4',Georgia,serif; font-size:1.24rem; margin:0; color:var(--st-ink); line-height:1.2;}
  .st-demo-body p{font-size:.92rem; color:var(--st-mut); line-height:1.5; margin:0;}
  .st-demo-body p b{color:var(--st-ink); font-weight:700;}
  .st-demo-play{align-self:flex-start; margin-top:14px; display:inline-flex; align-items:center; gap:8px; padding:9px 16px; border:1px solid var(--st-line); border-radius:10px;
    background:transparent; color:var(--st-ink); font:inherit; font-size:.82rem; font-weight:600; cursor:pointer; transition:.14s;}
  .st-demo-play:hover{background:var(--st-accent); border-color:var(--st-accent); color:#fff;}
  .st-demo-play:hover .st-demo-ptri{color:#fff;}
  .st-demo-ptri{font-size:.6rem; color:var(--st-accent);}
  .st-chat{display:flex; flex-direction:column; min-height:0; background:transparent;}
  /* Fade content out toward the top so messages scrolling up dissolve
     before they collide with the floating back button. */
  .st-thread{flex:1; overflow-y:auto; padding:4.6rem 1.1rem 1.4rem; display:flex; flex-direction:column; gap:1.15rem;
    -webkit-mask-image:linear-gradient(to bottom, transparent 0, transparent 22px, #000 104px);
    mask-image:linear-gradient(to bottom, transparent 0, transparent 22px, #000 104px);}
  .st-msg{display:flex; gap:.55rem; max-width:100%;}
  .st-msg--sys .st-txt{background:var(--st-card); border:1px solid var(--st-line); color:var(--st-ink);
    border-radius:12px;}
  .st-msg--user{justify-content:flex-end;}
  .st-msg--user .st-txt{background:var(--st-accent); color:#fff; border-radius:12px 12px 3px 12px; max-width:80%;}
  .st-txt{font-size:.86rem; line-height:1.5; padding:.55rem .7rem;}
  .st-txt strong{font-weight:600;}
  /* Markdown-rendered model answers (askModel): tidy paragraph/list rhythm. */
  .st-txt p{margin:.4em 0;}
  .st-txt p:first-child{margin-top:0;}
  .st-txt p:last-child{margin-bottom:0;}
  .st-txt ul{margin:.4em 0; padding-left:1.15em;}
  .st-txt li{margin:.18em 0;}
  .st-txt code{font-family:'JetBrains Mono',monospace; font-size:.78em; background:var(--st-paper);
    border:1px solid var(--st-line); border-radius:5px; padding:.05em .3em;}
  .st-ava{width:22px; height:22px; flex:none; border-radius:50%; background:var(--st-accent-bg);
    color:var(--st-accent); display:flex; align-items:center; justify-content:center; font-size:.6rem;}

  /* Process cards — light, matching the conversation. Phase 1 and Phase 2
     each render as their own separate card (own chat bubble). */
  .st-proc{flex:1; min-width:0; background:var(--st-card); border:1px solid var(--st-line); border-radius:14px; padding:1.15rem 1.25rem; color:var(--st-ink);}
  .st-proc-head{display:flex; align-items:center; gap:.55rem; font-size:.82rem; font-weight:600; color:var(--st-ink); margin-bottom:1rem;}
  .st-proc-head span{font-family:'Source Serif 4',Georgia,serif; font-size:1.12rem; font-weight:600; letter-spacing:-.01em; line-height:1.2;}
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

  /* Step 2 · Map the Ecosystem — one recruited direction per row. */
  .st-eco-rows{display:flex; flex-direction:column; gap:.3rem; margin-bottom:.6rem;}
  .st-eco-row{display:flex; align-items:center; gap:.55rem; font-size:.78rem; animation:st-fade .3s ease;}
  .st-eco-axis{flex:none; font-family:'JetBrains Mono',monospace; font-size:.62rem; font-weight:600; letter-spacing:.06em;
    color:var(--st-accent); background:var(--st-accent-bg); border-radius:6px; padding:.14rem .4rem;}
  .st-eco-name{flex:1; min-width:0; font-weight:600; color:var(--st-ink);}
  .st-eco-count{flex:none; font-family:'JetBrains Mono',monospace; font-size:.72rem; color:var(--st-mut);}

  /* Step 3 · Populate the World — agent generation progress + profile grid. */
  .st-gen{margin-bottom:.8rem;}
  .st-gen-lbl{display:flex; align-items:baseline; justify-content:space-between; font-size:.76rem; color:var(--st-mut); margin-bottom:.4rem;}
  .st-gen-lbl b{font-family:'JetBrains Mono',monospace; font-size:.8rem; font-weight:600; color:var(--st-ink); font-variant-numeric:tabular-nums;}
  .st-gen-bar{height:7px; background:var(--st-line); border-radius:99px; overflow:hidden;}
  .st-gen-bar span{display:block; height:100%; background:linear-gradient(90deg,var(--st-accent-soft),var(--st-accent)); border-radius:99px; transition:width .18s ease;}
  /* Group filter — narrows the grid once the roster is populated. */
  /* Done state — the generated count sits left, the group dropdown right. */
  .st-gen-row{display:flex; align-items:center; gap:.8rem; margin-bottom:.85rem;}
  .st-gen-done{font-size:.8rem; color:var(--st-mut);}
  .st-gen-done b{font-family:'JetBrains Mono',monospace; font-size:.9rem; font-weight:600; color:var(--st-ink); margin-left:.2rem;}
  /* Self-drawn group dropdown. */
  .st-fdrop{position:relative; margin-left:auto;}
  .st-fdrop-btn{display:flex; align-items:center; gap:.45rem; font:inherit; font-size:.74rem; color:var(--st-ink);
    background:var(--st-card); border:1px solid var(--st-line); border-radius:9px; padding:.32rem .6rem; cursor:pointer; transition:.12s;}
  .st-fdrop-btn:hover{border-color:var(--st-accent);}
  .st-fdrop-chev{font-style:normal; color:var(--st-mut); font-size:.7rem; transition:transform .15s;}
  .st-fdrop.is-open .st-fdrop-chev{transform:rotate(180deg);}
  .st-fdrop-menu{position:absolute; top:calc(100% + 5px); right:0; min-width:180px; background:var(--st-card);
    border:1px solid var(--st-line); border-radius:11px; box-shadow:0 10px 28px rgba(16,17,22,.14); padding:.3rem; z-index:30;
    display:none; max-height:260px; overflow-y:auto;}
  .st-fdrop.is-open .st-fdrop-menu{display:block; animation:st-fade .14s ease;}
  .st-fdrop-opt{display:block; width:100%; text-align:left; font:inherit; font-size:.76rem; color:var(--st-ink);
    background:transparent; border:0; border-radius:7px; padding:.42rem .55rem; cursor:pointer; transition:.1s;}
  .st-fdrop-opt:hover{background:var(--st-accent-bg); color:var(--st-accent);}
  .st-fdrop-opt.is-sel{color:var(--st-accent); font-weight:600;}
  /* Completed Step 3 → header clock becomes a green check. */
  .st-proc--done .st-proc-head i{background:var(--st-ok); color:#fff; width:19px; height:19px; border-radius:50%;
    font-size:.66rem; display:inline-flex; align-items:center; justify-content:center;}
  /* Grid so a large roster packs into columns; capped height with inner scroll
     keeps the card contained when there are many agents. Fixed card height
     keeps the grid perfectly even. */
  .st-agents{display:grid; grid-template-columns:repeat(auto-fill, minmax(210px, 1fr)); gap:.55rem; margin:.2rem 0 .6rem;
    align-content:start; max-height:420px; overflow-y:auto;}
  /* Agent = a person profile card: avatar (initials, faction-tinted) + details. */
  /* Profile card: avatar + name on the header row, then the details span the
     full width beneath (no empty column under the avatar). */
  .st-agent{display:flex; flex-direction:column; gap:.3rem; overflow:hidden; background:var(--st-paper); border:1px solid var(--st-line);
    border-radius:10px; padding:.6rem .8rem; animation:st-fade .3s ease;}
  .st-agent.is-core{background:#fffaf1; border-color:#f2d9a8;}
  .st-agent--link{cursor:pointer; transition:border-color .15s, box-shadow .15s, transform .15s;}
  .st-agent--link:hover{border-color:var(--st-accent); box-shadow:0 6px 16px rgba(16,17,22,.08); transform:translateY(-1px);}
  .st-agent-top{display:flex; align-items:center; gap:.55rem;}
  .st-agent-av{flex:none; width:34px; height:34px; border-radius:50%; overflow:hidden; background:#fff;
    border:2px solid var(--c,#89B4FA); box-shadow:0 0 0 3px color-mix(in srgb, var(--c,#89B4FA) 14%, transparent);}
  .st-agent-av img{width:100%; height:100%; display:block; object-fit:cover;}
  .st-agent-hd{flex:1; min-width:0; display:flex; flex-direction:column; gap:.05rem;}
  .st-agent-name{min-width:0; font-size:.82rem; font-weight:600; color:var(--st-ink); line-height:1.25;
    display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden;}
  .st-agent-handle{font-size:.68rem; color:var(--st-accent); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
  .st-agent.is-core .st-agent-handle{color:#c2790b;}
  .st-agent-core{flex:none; align-self:flex-start; font-size:.56rem; font-weight:600; letter-spacing:.05em; text-transform:uppercase; color:#c2790b;
    background:#fdf3e2; border:1px solid #f2d9a8; border-radius:5px; padding:.06rem .34rem;}
  .st-agent-desc{font-size:.72rem; line-height:1.45; color:var(--st-mut);
    display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden;}
  .st-agent-tags{display:flex; flex-wrap:wrap; align-items:center; gap:.3rem; margin-top:.05rem;}
  .st-agent-type{flex:none; font-size:.64rem; color:var(--st-mut); background:var(--st-nav);
    border:1px solid var(--st-line); border-radius:6px; padding:.1rem .42rem;}
  .st-agent-tag{max-width:130px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:.64rem;
    color:var(--st-accent); background:var(--st-accent-bg); border:1px solid color-mix(in srgb,var(--st-accent) 16%,var(--st-line));
    border-radius:6px; padding:.1rem .42rem;}
  .st-agent-more{font-size:.64rem; color:var(--st-mut);}
  .st-agents-note{font-family:'JetBrains Mono',monospace; font-size:.66rem; color:var(--st-mut); margin-bottom:.6rem;}

  /* Step 4 · Run the Simulation — round progress + per-round discussion blocks. */
  .st-round{margin-bottom:.8rem;}
  /* Simulation "Queued — waiting for a slot" badge (SIM_MAX_CONCURRENT full). */
  .st-queued{display:flex; gap:.6rem; align-items:flex-start; margin-top:8px; padding:.7rem .8rem;
    background:rgba(234,138,60,.09); border:1px solid rgba(234,138,60,.28); border-radius:12px;}
  .st-queued-dot{flex:none; width:9px; height:9px; margin-top:5px; border-radius:50%; background:#ea8a3c;
    animation:st-queued-pulse 1.6s ease-out infinite;}
  @keyframes st-queued-pulse{0%{box-shadow:0 0 0 0 rgba(234,138,60,.45);}70%{box-shadow:0 0 0 7px rgba(234,138,60,0);}100%{box-shadow:0 0 0 0 rgba(234,138,60,0);}}
  .st-queued-main{display:flex; flex-direction:column; gap:2px; min-width:0;}
  .st-queued-main b{font-size:.84rem; color:#b3671f; font-weight:600;}
  .st-queued-main span{font-size:.76rem; color:var(--st-mut); line-height:1.5;}
  .st-round-lbl{font-size:.76rem; color:var(--st-ink); margin-bottom:.4rem;}
  .st-round-lbl b{font-weight:700;}
  .st-round-bar{height:6px; background:var(--st-line); border-radius:99px; overflow:hidden;}
  .st-round-bar span{display:block; height:100%; background:linear-gradient(90deg,var(--st-accent-soft),var(--st-accent)); border-radius:99px; transition:width .25s ease;}
  .st-rounds{display:flex; flex-direction:column; gap:.7rem;}
  .st-proc-stat{font-family:'JetBrains Mono',monospace; font-size:.7rem; color:var(--st-mut); margin:.1rem 0 .2rem;}
  .st-tls{display:flex; flex-direction:column; gap:.55rem; margin-top:.4rem;}
  .st-tl{display:flex; gap:.55rem; align-items:flex-start;}
  .st-tl-av{flex:none; width:26px; height:26px; border-radius:50%; overflow:hidden; background:#fff;
    border:2px solid var(--c,#89B4FA); box-shadow:0 0 0 2px color-mix(in srgb, var(--c,#89B4FA) 14%, transparent);}
  .st-tl-av img{width:100%; height:100%; display:block; object-fit:cover;}
  .st-tl-main{min-width:0;}
  .st-tl-topic{font-size:.76rem; color:var(--st-ink); line-height:1.4;
    display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden;}
  .st-tl-by{font-size:.66rem; color:var(--st-mut); margin-top:.1rem;}
  .st-rb{border:1px solid var(--st-line); border-radius:11px; padding:.7rem .8rem; background:var(--st-paper); animation:st-fade .35s ease;}
  .st-rb-hd{font-family:'JetBrains Mono',monospace; font-size:.62rem; font-weight:600; letter-spacing:.07em; color:var(--st-accent); margin-bottom:.55rem;
    display:flex; align-items:center;}
  .st-rb-open{margin-left:auto; text-transform:none; letter-spacing:0; color:var(--st-mut); font-weight:500; opacity:0; transition:opacity .15s;}
  .st-rb--link{cursor:pointer; transition:border-color .15s, box-shadow .15s, transform .15s;}
  .st-rb--link:hover{border-color:var(--st-accent); box-shadow:0 6px 18px rgba(16,17,22,.07); transform:translateY(-1px);}
  .st-rb--link:hover .st-rb-open{opacity:1; color:var(--st-accent);}
  .st-rb-post{display:flex; gap:.6rem; align-items:flex-start;}
  .st-rb-av{flex:none; width:32px; height:32px; border-radius:50%; overflow:hidden; background:#fff; border:2px solid var(--c,#89B4FA);}
  .st-rb-av img{width:100%; height:100%; display:block; object-fit:cover;}
  .st-rb-main{flex:1; min-width:0;}
  .st-rb-name{font-size:.76rem; line-height:1.3;}
  .st-rb-name b{font-weight:600; color:var(--st-ink);}
  .st-rb-name span{color:var(--st-accent); font-size:.68rem; margin-left:.15rem;}
  .st-rb-name em{font-style:normal; color:var(--st-mut); font-size:.68rem; margin-left:.15rem;}
  .st-rb-topic{font-size:.76rem; line-height:1.45; color:var(--st-ink); margin-top:.25rem;}
  .st-rb-join{display:flex; align-items:center; gap:.6rem; margin-top:.6rem; padding-top:.55rem; border-top:1px dashed var(--st-line);}
  .st-rb-faces{display:flex; align-items:center;}
  .st-rb-face{flex:none; width:22px; height:22px; border-radius:50%; overflow:hidden; background:#fff; border:2px solid var(--st-paper); margin-left:-7px;}
  .st-rb-face:first-child{margin-left:0;}
  .st-rb-face img{width:100%; height:100%; display:block; object-fit:cover;}
  .st-rb-more{display:inline-flex; align-items:center; justify-content:center; min-width:22px; height:22px; padding:0 5px; margin-left:-7px;
    border-radius:11px; background:var(--st-line); color:var(--st-mut); font-size:.6rem; font-weight:600; border:2px solid var(--st-paper);}
  .st-rb-cnt{font-size:.68rem; color:var(--st-mut);}
  .st-rb-morelist{font-size:.72rem; color:var(--st-mut); font-style:italic; padding:.45rem 0 .1rem;
    border-top:1px dashed var(--st-line); margin-top:.35rem;}
  /* Action timestamps (wall-clock run time from the sim's action log). */
  .st-ts{font-family:'JetBrains Mono',monospace; font-size:.62rem; color:var(--st-mut); margin-left:.5rem; white-space:nowrap;}
  .st-dact-row .st-ts{margin-left:auto; padding-left:.6rem; align-self:flex-start; padding-top:.15rem;}
  /* Twitter-style per-topic engagement row: replies / reposts / likes. */
  .st-tw{display:flex; align-items:center; gap:2.2rem; padding:.6rem .15rem 0; color:var(--st-mut);}
  /* Inside a topic card, indent to the text column (card pad + 30px avatar
     + .55rem gap) so the icons line up under the post body, Twitter-style. */
  .st-dth-topic .st-tw{padding-left:calc(38px + .6rem); margin-top:.5rem;}
  .st-tw-item{display:inline-flex; align-items:center; gap:.4rem;
    font-family:'JetBrains Mono',monospace; font-size:.72rem; line-height:1;}
  .st-tw-item svg{width:16px; height:16px; flex:none;}
  .st-tw-item b{font-weight:600;}
  .st-tw-liked{color:#f91880;}
  .st-tw-liked svg{fill:#f91880; stroke:#f91880;}
  .st-tw-dis{color:var(--st-mut);}
  .st-tw--sm{gap:1.1rem; padding:0;}
  .st-tw--sm svg{width:13px; height:13px;}
  .st-tw--sm .st-tw-item{font-size:.64rem;}
  .st-rb-act{font-family:'JetBrains Mono',monospace; font-size:.66rem; color:var(--st-mut);
    padding:.45rem 0 .1rem; border-top:1px dashed var(--st-line); margin-top:.35rem;}
  .st-rb-quiet{font-size:.74rem; color:var(--st-mut); font-style:italic; padding:.3rem 0 .1rem;}
  /* Round-detail activity ledger (likes/reposts/comments of THIS round). */
  .st-dact{background:var(--st-card); border:1px solid var(--st-line); border-radius:14px; padding:.85rem 1rem;}
  .st-dact-hd{font-family:'JetBrains Mono',monospace; font-size:.66rem; font-weight:600; letter-spacing:.05em;
    color:var(--st-mut); text-transform:uppercase; margin-bottom:.6rem;}
  .st-dact-row{display:flex; gap:.55rem; align-items:flex-start; padding:.35rem 0;
    border-top:1px solid color-mix(in srgb, var(--st-line) 55%, transparent);}
  .st-dact-row:first-of-type{border-top:0;}
  .st-dact-av{flex:none; width:22px; height:22px; border-radius:50%; overflow:hidden; background:var(--st-paper);}
  .st-dact-av img{width:100%; height:100%; object-fit:cover;}
  .st-dact-main{font-size:.78rem; line-height:1.45; color:var(--st-ink); min-width:0;}
  .st-dact-main em{font-style:normal; color:var(--st-mut);}
  .st-dact-txt{margin-top:.2rem; font-size:.78rem; color:var(--st-ink);
    background:var(--st-paper); border:1px solid var(--st-line); border-radius:9px; padding:.4rem .6rem;}
  .st-dact-quiet{font-size:.82rem; color:var(--st-mut); font-style:italic; padding:.8rem .2rem;}
  .st-rb-item + .st-rb-item{margin-top:.7rem; padding-top:.7rem; border-top:1px solid var(--st-line);}
  /* See-all — top-right of a step card's header, revealed once the step is done. */
  .st-seeall{margin-left:auto; flex:none; border:0; background:transparent; font:inherit; font-size:.72rem; font-weight:600;
    color:var(--st-accent); cursor:pointer; padding:.1rem .2rem; border-radius:6px; transition:.12s;}
  .st-seeall:hover{text-decoration:underline;}
  .st-proc-head .st-seeall{display:none;}
  .st-proc--done .st-proc-head .st-seeall{display:inline-flex;}
  /* Footer "view all" link on Step 3 / Step 4 cards. */
  .st-viewall{display:block; width:100%; margin-top:.7rem; border:1px dashed var(--st-line); background:transparent;
    font:inherit; font-size:.72rem; color:var(--st-mut); padding:.45rem; border-radius:9px; cursor:pointer; transition:.12s; text-align:center;}
  .st-viewall:hover{border-color:var(--st-accent); color:var(--st-accent); background:var(--st-accent-bg);}

  /* Population / Record — light right-panel tab panes. */
  .st-pane{padding:.4rem .2rem 1.2rem; overflow-y:auto;}
  .st-pane-hd h2{font-family:'Source Serif 4',Georgia,serif; font-size:1.4rem; font-weight:500; color:var(--st-ink); margin:0 0 .2rem;}
  .st-pane-hd p{font-size:.8rem; color:var(--st-mut); margin:0 0 1.1rem;}
  .st-pane-sec{font-size:.72rem; font-weight:600; color:var(--st-mut); margin:.4rem 0 .55rem;}
  .st-pane-sec--row{display:flex; align-items:center; justify-content:space-between; margin-top:1.2rem;}
  /* Organizations — soft icon cards in two sections (core orgs, then every
     stakeholder group tagged with the core org it belongs to). */
  .st-ocs{display:grid; grid-template-columns:repeat(auto-fill,minmax(158px,1fr)); gap:.6rem; margin-bottom:.2rem;}
  /* Org-chart — classic top-down: each core org is a small nested-<ul> tree.
     Connectors via pseudo-elements. Trees sit in a dense grid, each spanning
     columns by its child count (--span), so narrow 1-child trees pack side by
     side and the chart stays compact yet aligned. */
  .st-orgs{margin-bottom:.4rem;}
  /* One flex row per first-fit-packed group of trees; a divider between rows. */
  .st-orgrow{display:flex; flex-wrap:wrap; justify-content:center; align-items:flex-start; gap:1.4rem 1.6rem; padding:1.5rem 0;}
  .st-orgrow:first-child{padding-top:.2rem;}
  .st-orgrow:last-child{padding-bottom:.2rem;}
  .st-orgrow:not(:last-child){border-bottom:1px solid var(--st-line);}
  .st-org, .st-org ul{list-style:none; margin:0; padding:0;}
  .st-org{flex:0 0 auto; text-align:center; min-width:0;}
  .st-org ul{position:relative; display:flex; justify-content:center; padding-top:20px;}
  .st-org ul::before{content:''; position:absolute; top:0; left:50%; width:2px; height:20px; background:var(--st-line); transform:translateX(-1px);}
  .st-org li{position:relative; padding:20px 8px 0; display:flex; flex-direction:column; align-items:center;}
  .st-org li::before, .st-org li::after{content:''; position:absolute; top:0; width:50%; height:20px; border-top:2px solid var(--st-line);}
  .st-org li::before{right:50%;}
  .st-org li::after{left:50%; border-left:2px solid var(--st-line);}
  .st-org > li{padding-top:0;}
  .st-org > li::before, .st-org > li::after, .st-org li:only-child::before, .st-org li:only-child::after{display:none;}
  .st-org li:only-child{padding-top:20px;}
  .st-org > li:only-child{padding-top:0;}
  .st-org li:first-child::before, .st-org li:last-child::after{border-top:0;}
  /* Compact chart node + the ecosystem grid. */
  .st-nodegrid{display:grid; grid-template-columns:repeat(auto-fill,minmax(134px,1fr)); gap:.6rem; margin-bottom:.2rem;}
  .st-node{width:134px; box-sizing:border-box; display:flex; flex-direction:column; align-items:center; gap:.35rem; text-align:center;
    background:var(--st-card); border:1px solid var(--st-line); border-top:3px solid var(--c,#89B4FA); border-radius:11px; padding:.6rem .5rem .55rem;}
  .st-node.is-core{background:color-mix(in srgb, var(--c,#89B4FA) 8%, var(--st-card));}
  /* Neutral grey card for ecosystem-wide (non-core) stakeholder groups. */
  .st-node--plain{background:var(--st-nav); border-top-color:color-mix(in srgb, var(--st-mut) 40%, var(--st-line));}
  .st-node--plain .st-node-ic{color:var(--st-mut);}
  .st-node--tip{cursor:help;}
  .st-node--tip:hover{border-color:color-mix(in srgb, var(--c,#89B4FA) 40%, var(--st-line));}
  .st-node-ic{width:26px; height:26px; color:var(--c,#89B4FA);}
  .st-node-ic svg{width:100%; height:100%;}
  .st-node-name{font-size:.72rem; font-weight:600; line-height:1.25; color:var(--st-ink);
    display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden;}
  .st-node-n{display:inline-flex; align-items:center; gap:.25rem; font-family:'JetBrains Mono',monospace; font-size:.6rem; color:var(--st-mut);}
  .st-oc{position:relative; display:flex; flex-direction:column; align-items:center; text-align:center; gap:.45rem;
    background:var(--st-card); border:1px solid var(--st-line); border-radius:16px; padding:1.05rem .7rem .9rem;
    box-shadow:0 1px 3px rgba(16,17,22,.04); transition:box-shadow .15s, transform .15s;}
  .st-oc:hover{box-shadow:0 6px 18px rgba(16,17,22,.08); transform:translateY(-1px);}
  .st-oc--core{background:color-mix(in srgb, var(--c,#ccc) 6%, var(--st-card)); border-color:color-mix(in srgb, var(--c,#ccc) 28%, var(--st-line));}
  .st-oc-ic{width:46px; height:46px; border-radius:14px; display:flex; align-items:center; justify-content:center;
    color:var(--c,#89B4FA); background:color-mix(in srgb, var(--c,#89B4FA) 15%, #fff);}
  .st-oc-ic svg{width:24px; height:24px;}
  .st-oc-name{font-size:.82rem; font-weight:700; color:var(--st-ink); line-height:1.25;}
  .st-oc-n{font-family:'JetBrains Mono',monospace; font-size:.64rem; color:var(--st-mut);}
  .st-oc-load{display:inline-flex; align-items:center; gap:.3rem; font-style:normal; opacity:.75;}
  .st-oc-core{position:absolute; top:.55rem; right:.55rem; font-size:.5rem; font-weight:700; letter-spacing:.05em;
    text-transform:uppercase; color:#c2790b; background:#fdf3e2; border:1px solid #f2d9a8; border-radius:5px; padding:.06rem .3rem;}
  .st-oc-parent{display:inline-flex; align-items:center; gap:.32rem; margin-top:.15rem; padding-top:.5rem;
    border-top:1px dashed var(--st-line); width:100%; justify-content:center; font-size:.62rem; color:var(--st-mut);}
  .st-oc-pdot{flex:none; width:7px; height:7px; border-radius:50%; background:var(--c,#ccc);}
  .st-agents--pop{max-height:none;}
  /* Agent profile modal — rich detail sheet opened from any persona card. */
  .st-pm-overlay{position:absolute; inset:0; z-index:60; display:none; align-items:center; justify-content:center; padding:2rem;
    background:rgba(16,17,22,.42); backdrop-filter:blur(2px);}
  .st-pm-overlay.is-open{display:flex; animation:st-fade .16s ease;}
  .st-pm{position:relative; width:min(560px,100%); max-height:86%; display:flex; flex-direction:column; overflow:hidden; background:var(--st-card);
    border:1px solid var(--st-line); border-radius:18px; box-shadow:0 24px 60px rgba(16,17,22,.28);}
  .st-pm-scroll{flex:1 1 auto; min-height:0; overflow-y:auto; padding:1.5rem 1.6rem 1.7rem;}
  .st-pm-close{position:absolute; top:1rem; right:1rem; z-index:3; width:28px; height:28px; border-radius:8px; border:1px solid var(--st-line);
    background:var(--st-paper); color:var(--st-mut); font-size:.8rem; cursor:pointer; display:flex; align-items:center; justify-content:center; transition:.12s;}
  .st-pm-close:hover{border-color:var(--st-accent); color:var(--st-accent);}
  .st-pm-hd{display:flex; align-items:center; gap:.85rem;}
  .st-pm-av{flex:none; width:52px; height:52px; border-radius:50%; overflow:hidden; background:#fff; border:2px solid var(--c,#89B4FA);
    box-shadow:0 0 0 4px color-mix(in srgb, var(--c,#89B4FA) 14%, transparent);}
  .st-pm-av img{width:100%; height:100%; display:block; object-fit:cover;}
  .st-pm-name{display:flex; align-items:center; gap:.5rem; font-family:'Source Serif 4',Georgia,serif; font-size:1.3rem; font-weight:600; color:var(--st-ink); line-height:1.2;}
  .st-pm-core{font-family:'JetBrains Mono',monospace; font-size:.54rem; font-weight:700; letter-spacing:.05em; text-transform:uppercase; color:#c2790b;
    background:#fdf3e2; border:1px solid #f2d9a8; border-radius:5px; padding:.08rem .32rem;}
  .st-pm-fac{font-size:.78rem; color:var(--st-accent); margin-top:.15rem;}
  .st-pm-role{font-size:.76rem; color:var(--st-mut); margin:.55rem 0 0;}
  .st-pm-grid{display:grid; grid-template-columns:1fr 1fr; gap:.9rem 1.4rem; margin:1.2rem 0 .4rem; padding-bottom:1.1rem; border-bottom:1px solid var(--st-line);}
  .st-pm-cell-k{font-size:.68rem; color:var(--st-mut); margin-bottom:.2rem;}
  .st-pm-cell-v{font-size:.9rem; font-weight:600; color:var(--st-ink);}
  .st-pm-sec-t{font-size:.72rem; font-weight:600; color:var(--st-mut); margin:1.2rem 0 .5rem;}
  .st-pm-bio{font-size:.82rem; line-height:1.6; color:var(--st-ink); background:var(--st-paper); border:1px solid var(--st-line);
    border-radius:11px; padding:.75rem .85rem;}
  .st-pm-tags{display:flex; flex-wrap:wrap; gap:.4rem;}
  .st-pm-tag{font-size:.72rem; color:var(--st-accent); background:var(--st-accent-bg); border:1px solid color-mix(in srgb,var(--st-accent) 22%,var(--st-line));
    border-radius:99px; padding:.22rem .6rem;}
  .st-pm-dcards{display:grid; grid-template-columns:1fr 1fr; gap:.6rem;}
  .st-pm-persona{font-size:.8rem; line-height:1.65; color:var(--st-ink); background:var(--st-paper);
    border:1px solid var(--st-line); border-radius:11px; padding:.75rem .85rem;
    max-height:16rem; overflow-y:auto; white-space:pre-wrap;}
  .st-pm-persona--loading{color:var(--st-mut); font-style:italic;}
  .st-pm-metrics{display:flex; flex-direction:column; gap:.55rem; background:var(--st-paper);
    border:1px solid var(--st-line); border-radius:11px; padding:.75rem .85rem; margin:.9rem 0 .2rem;}
  .st-pm-metric{display:flex; align-items:center; justify-content:space-between; gap:1rem;}
  .st-pm-metric-l{font-size:.78rem; color:var(--st-mut);}
  .st-pm-metric-stars{font-size:.92rem; letter-spacing:1.5px; color:var(--st-accent); line-height:1;}
  .st-pm-metric-off{color:var(--st-line);}
  .st-pm-dcard{background:var(--st-paper); border:1px solid var(--st-line); border-radius:11px; padding:.7rem .8rem;}
  .st-pm-dcard-t{font-size:.8rem; font-weight:600; color:var(--st-ink);}
  .st-pm-dcard-d{font-size:.66rem; color:var(--st-mut); margin:.15rem 0 .45rem;}
  .st-pm-dcard-b{font-size:.74rem; line-height:1.5; color:var(--st-ink);}
  /* Record — round chips + tweet-style message list. */
  /* Discussion tab row: All + one chip per round → its chat detail. */
  .st-dtabs{display:flex; flex-wrap:wrap; gap:.4rem; margin-bottom:1.1rem;}
  .st-dtab{border:1px solid var(--st-line); background:var(--st-card); font:inherit; font-size:.72rem; color:var(--st-mut);
    padding:.3rem .68rem; border-radius:99px; cursor:pointer; transition:.12s;}
  .st-dtab:hover{border-color:var(--st-accent); color:var(--st-accent);}
  .st-dtab.is-on{background:var(--st-accent); border-color:var(--st-accent); color:#fff;}
  /* Discussion — one forum thread per topic: topic banner → replies → summary. */
  /* Discussion — a Twitter-style feed: posts separated by hairline dividers
     (no cards), replies threaded underneath as plain text (no bubbles). */
  .st-dths{display:flex; flex-direction:column;}
  .st-dth{border-top:1px solid var(--st-line-soft); padding:.95rem .1rem;}
  .st-dth:first-child{border-top:0; padding-top:.2rem;}
  .st-dth-topic{padding:0;}
  .st-dth-sum{margin-top:.55rem; padding-left:calc(38px + .6rem);}
  .st-dth-sum p{font-size:.76rem; line-height:1.5; color:var(--st-mut); margin:0;}
  /* Time-axis separator inserted when the post hour changes. */
  .st-tsep{display:flex; align-items:center; gap:.7rem; margin:.5rem 0 .2rem; font-family:'JetBrains Mono',monospace;
    font-size:.64rem; letter-spacing:.06em; color:var(--st-mut);}
  .st-tsep::before,.st-tsep::after{content:''; flex:1; height:1px; background:var(--st-line-soft);}
  /* The thrown topic post. */
  .st-dm{display:flex; gap:.6rem; align-items:flex-start;}
  .st-dm-av{flex:none; width:38px; height:38px; border-radius:50%; overflow:hidden; background:#fff; border:2px solid var(--c,#89B4FA);}
  .st-dm-av img{width:100%; height:100%; display:block; object-fit:cover;}
  .st-dm-body{flex:1; min-width:0;}
  .st-dm-hd{font-size:.8rem; line-height:1.25;}
  .st-dm-hd b{font-weight:600; color:var(--st-ink);}
  .st-dm-hd span{color:var(--st-mut); font-size:.74rem; margin-left:.25rem;}
  .st-dm-txt{font-size:.9rem; line-height:1.5; color:var(--st-ink); margin-top:.25rem;}
  /* Replies — threaded under the post, aligned to the post text, no bubbles. */
  .st-creplies{margin-top:.6rem; padding-left:calc(38px + .6rem); display:flex; flex-direction:column; gap:.85rem;}
  .st-cmsg{display:flex; gap:.55rem; align-items:flex-start;}
  .st-cmsg-av{flex:none; width:30px; height:30px; border-radius:50%; overflow:hidden; background:#fff; border:2px solid var(--c,#89B4FA);}
  .st-cmsg-av img{width:100%; height:100%; display:block; object-fit:cover;}
  .st-cmsg-body{flex:1; min-width:0;}
  .st-cmsg-hd{font-size:.76rem; line-height:1.2; margin-bottom:.12rem;}
  .st-cmsg-hd b{font-weight:600; color:var(--st-ink);}
  .st-cmsg-hd span{color:var(--st-mut); font-size:.7rem; margin-left:.2rem;}
  .st-cmsg-bubble{display:block; font-size:.82rem; line-height:1.5; color:var(--st-ink);}

  /* Ask-card: anchored above the composer (not stacked into the scrolling
     thread) — question header + options live together as one self-contained
     card; answering clears the slot and echoes the choice as a user bubble. */
  .st-ask-slot{padding:0 1.1rem .8rem;}
  .st-ask-slot:empty{display:none;}

  /* Report card — a filled, coloured result card that lives IN the
     conversation (solid accent block, not a thin outline). */
  .st-msg--report{width:100%;}
  .st-msg--report .st-rcard{flex:1;}
  .st-rcard{display:flex; align-items:center; gap:.85rem; width:100%; text-align:left; border:0;
    background:linear-gradient(135deg, #2547f4, #4f6bff); border-radius:15px; padding:.95rem 1.05rem; cursor:pointer;
    transition:.15s; box-shadow:0 6px 20px rgba(37,71,244,.22);}
  .st-rcard:hover{box-shadow:0 8px 26px rgba(37,71,244,.30); transform:translateY(-1px);}
  .st-rcard.is-active{box-shadow:0 8px 26px rgba(37,71,244,.30);}
  .st-rcard-ico{flex:none; width:42px; height:42px; border-radius:11px; background:rgba(255,255,255,.18); color:#fff;
    display:flex; align-items:center; justify-content:center; font-size:1.2rem;}
  .st-rcard-body{flex:1; min-width:0; display:flex; flex-direction:column; gap:.15rem;}
  .st-rcard-eyebrow{font-family:'JetBrains Mono',monospace; font-size:.6rem; font-weight:600; letter-spacing:.1em;
    text-transform:uppercase; color:rgba(255,255,255,.75);}
  .st-rcard-title{font-size:.96rem; font-weight:600; color:#fff; line-height:1.3;
    display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden;}
  .st-rcard-sub{font-size:.75rem; color:rgba(255,255,255,.8); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
  .st-rcard-open{flex:none; font-size:.76rem; color:var(--st-accent); font-weight:600; border:0;
    background:#fff; padding:.42rem .85rem; border-radius:9px; transition:.12s;}
  .st-rcard:hover .st-rcard-open{background:#fff; opacity:.92;}

  /* Confirmed-setup cards — same shell as the run-process cards, dropped into
     the conversation as a legible record of each numbered intake step. */
  .st-msg--setup{width:100%;}
  .st-scard{flex:1; min-width:0;}
  .st-scard .st-proc-head i{background:var(--st-ok); color:#fff; width:16px; height:16px; border-radius:50%;
    font-size:.6rem; display:flex; align-items:center; justify-content:center;}
  .st-scard-n{margin-left:auto; font-family:'JetBrains Mono',monospace; font-size:.66rem; font-weight:600; color:var(--st-mut);
    background:var(--st-paper); border:1px solid var(--st-line); border-radius:7px; padding:.1rem .45rem;}
  .st-scard-list{display:flex; flex-direction:column; gap:.35rem; margin-bottom:.6rem;}
  /* Grouped summary — a small core-org label with its influenced group cards. */
  .st-scard-grp{display:flex; flex-direction:column; gap:.35rem; margin-bottom:.65rem;}
  .st-scard-grp-hd{display:flex; align-items:center; gap:.45rem;}
  .st-scard-grp-hd b{flex:1; min-width:0; font-size:.78rem; font-weight:600; color:var(--st-ink); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
  .st-scard-grp-hd em{flex:none; font-style:normal; font-family:'JetBrains Mono',monospace; font-size:.66rem; color:var(--st-mut);}
  /* Top-of-card metrics strip (Step 2 summary, Step 3 populate). */
  /* Evenly-spread metric columns that gracefully wrap on narrow sidebars
     instead of overlapping digits. */
  .st-mstats{display:grid; grid-template-columns:repeat(auto-fit, minmax(84px, 1fr)); row-gap:.65rem;
    margin:.35rem 0 .9rem; padding:.1rem 0 .8rem; border-bottom:1px solid var(--st-line);}
  .st-mstat{min-width:0; text-align:center; padding:0 .45rem;}
  .st-mstat + .st-mstat{border-left:1px solid var(--st-line);}
  .st-mstat b{display:block; font-family:'Source Serif 4',Georgia,serif; font-size:clamp(1.12rem, 1.8vw, 1.5rem); font-weight:500; line-height:1.05;
    color:var(--st-ink); font-variant-numeric:tabular-nums; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;}
  .st-mstat span{display:block; margin-top:.3rem; font-size:.64rem; letter-spacing:.02em; color:var(--st-mut); line-height:1.25;}
  .st-scard-chips{display:flex; flex-wrap:wrap; gap:.3rem; padding-left:1rem;}
  .st-scard-chips span{font-size:.72rem; color:var(--st-ink); background:var(--st-paper); border:1px solid var(--st-line);
    border-radius:7px; padding:.16rem .5rem;}
  .st-scard-item{display:flex; align-items:center; gap:.6rem; padding:.4rem .55rem; background:var(--st-paper);
    border:1px solid var(--st-line); border-radius:8px;}
  .st-scard-item-main{flex:1; min-width:0; display:flex; flex-direction:column; gap:.1rem;}
  .st-scard-item-main b{font-size:.76rem; font-weight:600; color:var(--st-ink); line-height:1.3;}
  .st-scard-item-main span{font-size:.7rem; color:var(--st-mut); line-height:1.4;}
  .st-scard-item-meta{flex:none; font-family:'JetBrains Mono',monospace; font-size:.66rem; color:var(--st-mut);}
  .st-scard-empty{font-size:.72rem; color:var(--st-mut);}
  /* Step 5 · report sections — numbered table-of-contents rows */
  .st-rsecs{display:flex; flex-direction:column; margin-top:.15rem;}
  .st-rsec{display:flex; align-items:flex-start; gap:.7rem; padding:.6rem .15rem; border-top:1px solid var(--st-line-soft);}
  .st-rsec:first-child{border-top:0;}
  .st-rsec-no{flex:none; width:22px; height:22px; border-radius:6px; display:flex; align-items:center; justify-content:center;
    font-family:'JetBrains Mono',monospace; font-size:.62rem; font-weight:600; color:var(--st-accent);
    background:var(--st-accent-bg); border:1px solid color-mix(in srgb,var(--st-accent) 16%,var(--st-line)); margin-top:.05rem;}
  .st-rsec.is-done .st-rsec-no{color:#2f8f88; background:color-mix(in srgb,#3DB0A8 12%,transparent); border-color:color-mix(in srgb,#3DB0A8 26%,var(--st-line));}
  .st-rsec-main{flex:1; min-width:0;}
  .st-rsec-title{display:block; font-size:.8rem; font-weight:600; color:var(--st-ink); line-height:1.3;}
  .st-rsec-desc{display:block; font-size:.72rem; color:var(--st-mut); line-height:1.4; margin-top:.12rem;}
  .st-rsec-mark{flex:none; color:#3DB0A8; font-size:.78rem; line-height:1.4; margin-top:.05rem;}
  .st-rsec-ready{display:inline-flex; align-items:center; gap:.4rem; margin-top:.7rem; font-size:.74rem; color:#2f8f88;
    background:color-mix(in srgb,#3DB0A8 10%,transparent); border:1px solid color-mix(in srgb,#3DB0A8 24%,var(--st-line));
    border-radius:8px; padding:.35rem .6rem;}
  .st-rsec-ready-ic{font-weight:700;}
  .st-scard-load{display:inline-flex; align-items:center; gap:.15rem; font-style:normal;
    font-size:.72rem; color:var(--st-mut); white-space:nowrap;}
  .st-scard-load .st-spin{margin-right:.3rem;}
  .st-scard-run{font-size:.74rem; color:var(--st-mut); margin-top:.55rem; padding-top:.5rem;
    border-top:1px dashed var(--st-line);}
  .st-scard .st-proc-done{margin-top:0;}

  .st-ask{background:var(--st-card); border:1px solid var(--st-line); border-radius:16px;
    padding:1.1rem 1.2rem; box-shadow:0 4px 16px rgba(16,17,22,.055);}
  /* Setup wizard (Config / Step 1 / 2 / 3) reads as a modal step, so dim the
     workspace behind it: a scrim over .st-shell, with the ask-slot card
     lifted above it. Shell-level (not .st-body) so the nav rail dims too —
     a body-level scrim left the sidebar bright and the modal half-committed.
     Only while .st-setup-open is on the screen root. */
  .st-shell::after{content:''; position:absolute; inset:0; background:rgba(16,17,22,.42);
    opacity:0; pointer-events:none; transition:opacity .22s ease; z-index:20;}
  /* :not(.st-athome) — the scrim is a WORK-view modal backdrop. .st-athome is
     set the instant we land on home, so even a stale .st-setup-open (an ask
     slot some path forgot to clear) can't dim the landing page. */
  .flow-screen--studio.st-setup-open .st-shell:not(.st-athome)::after{opacity:1;}
  .flow-screen--studio.st-setup-open .st-ask-slot{position:relative; z-index:21;}
  /* The composer stays usable/visible above the scrim too, so the step card
     doesn't look like it's floating on top of a dead input. */
  .flow-screen--studio.st-setup-open .st-composer{position:relative; z-index:21;}
  /* The review/confirm form, hosted in the ask-slot above the composer.
     Compact enough to show in one view — no inner scroll. */
  /* The Step-1 editor can grow tall (add rows) — cap it and scroll inside so
     the composer below always stays on screen. */
  .st-ask--review{overflow:visible; padding:.9rem 1rem;}
  .st-ask--review .st-review{flex:none; max-width:none; padding-top:0; gap:.7rem; max-height:min(56vh,520px); overflow-y:auto;}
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
  .st-composer{flex:none; margin:0 1.1rem 1.2rem; padding:.6rem .6rem .6rem 1.1rem; display:flex; gap:.5rem;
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
    overflow-x:hidden; padding:.85rem 2rem 1.9rem; min-height:0; position:relative;
    display:flex; flex-direction:column;}
  /* Only the INNER padding goes, so the canvas can run edge to edge. The card
     itself — its inset, radius, elevation and paper — is inherited from
     .st-work unchanged, and overflow:hidden makes the radius clip the canvas.
     Overriding those was what made this one tab look like a different screen:
     the rounded elevated card flattened out and the header turned white, which
     reads as a rendering glitch rather than as a deliberate choice. */
  .st-work--ob{padding:0; overflow:hidden;}
  /* The header keeps the same insets every other tab gives it, so the tab strip
     and the Task Progress readout sit exactly where they do elsewhere. */
  .st-work--ob .st-work-head{padding:.85rem 2rem 0; margin-bottom:.55rem;}
  .st-ob-load{padding:2rem 1.4rem;display:flex;align-items:center;gap:.6rem;}
  .st-ob-load-g{display:grid;grid-template-columns:repeat(3,4px);gap:1.5px;flex:none;}
  .st-ob-load-g i{width:4px;height:4px;border-radius:1px;background:var(--st-accent);
    opacity:.15;animation:st-pixel 650ms ease-in-out infinite;}
  @keyframes st-pixel{0%,100%{opacity:.12;}50%{opacity:1;}}
  .st-ob-load-l{font-size:.82rem;font-weight:600;color:transparent;
    -webkit-background-clip:text;background-clip:text;
    background-image:linear-gradient(90deg,var(--st-mut) 35%,var(--st-ink) 50%,var(--st-mut) 65%);
    background-size:200% 100%;animation:st-shimmer 1.4s linear infinite;}
  @keyframes st-shimmer{0%{background-position:200% 0;}100%{background-position:-200% 0;}}
  @media (prefers-reduced-motion:reduce){
    .st-ob-load-g i{animation:none;opacity:.35;}
    .st-ob-load-l{animation:none;color:var(--st-mut);background-image:none;
      -webkit-background-clip:border-box;background-clip:border-box;}
  }
  .st-ob-empty{display:flex;flex-direction:column;gap:.45rem;align-items:flex-start;
    padding:4rem 1.6rem;}
  .st-ob-empty b{font-size:1.05rem;font-weight:750;color:var(--st-ink);}
  .st-ob-empty span{font-size:.82rem;line-height:1.6;color:var(--st-mut);max-width:46ch;}
  /* The blueprint canvas owns its own pan/zoom, so the pane must NOT scroll —
     a scrollbar here fights the wheel-zoom for the same gesture. */
  .st-work--ob .bp{flex:1 1 auto; min-height:0; overflow:hidden;}
  /* No tab-colour override any more either — the strip is on the same paper as
     on every other tab, so it should look identical. */
  /* One compact header row: tabs (left) + Task Progress (right) share it, with
     a full-width divider under the whole row. No separate title row. */
  .st-work-head{flex:none; display:flex; flex-direction:row; align-items:flex-end; justify-content:space-between;
    gap:1rem; margin-bottom:1rem; border-bottom:1px solid var(--st-line); min-height:34px;}
  .st-head-spacer{flex:1;}

  /* Workbench tabs — underline-style segmented control; the divider now lives
     on the header row, so the tab strip itself is border-free. */
  .st-tabs{flex:1 1 auto; min-width:0; display:flex; gap:.18rem; overflow-x:auto; scrollbar-width:none;}
  .st-tabs::-webkit-scrollbar{display:none;}
  .st-tab{flex:none; white-space:nowrap; border:0; background:none; font:inherit; font-size:.82rem; color:var(--st-mut); cursor:pointer;
    padding:.55rem .18rem; margin-right:.65rem; position:relative; transition:color .12s;}
  .st-tab:last-child{margin-right:0;}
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
  .st-empty-svg--pulse{animation:st-blink 1.6s ease infinite;}
  /* LOADING letters loader (test/ design pick) — full-page overlay while a
     saved run's data loads on re-entry. Sits above chat + workbench. */
  /* Live-demo control bar — stands in for the composer during a demo replay. */
  .st-demobar{display:none; align-items:center; justify-content:space-between; gap:.75rem;
    flex:none; margin:0 1.1rem 1.2rem; padding:.7rem .7rem .7rem 1.1rem;
    border:1px solid var(--st-line); border-radius:15px; background:var(--st-card);
    box-shadow:0 1px 3px rgba(16,17,22,.05);}
  #screen-studio.st-demo .st-demobar{display:flex;}
  #screen-studio.st-demo .st-composer{display:none;}
  .st-demobar-status{display:flex; align-items:center; gap:.55rem; min-width:0;
    font-size:.9rem; font-weight:600; color:var(--st-ink);}
  .st-demobar-status > span:last-child{overflow:hidden; text-overflow:ellipsis; white-space:nowrap;}
  .st-demobar-status .st-spin{width:13px; height:13px; border-width:2px; margin-right:0;}
  .st-demobar-dot{width:9px; height:9px; border-radius:50%; flex:none; background:var(--st-accent);
    box-shadow:0 0 0 3px color-mix(in srgb, var(--st-accent) 20%, transparent);}
  .st-demobar-btn{flex:none; display:inline-flex; align-items:center; gap:.3rem; cursor:pointer;
    font:inherit; font-size:.88rem; font-weight:600; color:var(--st-ink); background:var(--st-nav);
    border:1px solid var(--st-line); border-radius:11px; padding:.55rem .95rem;
    transition:background .15s, border-color .15s, color .15s;}
  .st-demobar-btn:hover{background:var(--st-card); border-color:var(--st-accent-soft); color:var(--st-accent);}
  /* Retry button inside the "analysis failed" error bubble — small + subtle. */
  .st-retry-wrap{margin-top:.45rem; display:flex; flex-wrap:wrap; gap:.4rem;}
  .st-retry-analyze, .st-devpreview-analyze{display:inline-flex; align-items:center; gap:.28rem; cursor:pointer;
    font:inherit; font-size:.72rem; font-weight:500; color:var(--st-mut); background:transparent;
    border:1px solid var(--st-line); border-radius:8px; padding:.22rem .55rem; transition:color .15s, border-color .15s, background .15s;}
  .st-retry-analyze:hover, .st-devpreview-analyze:hover{color:var(--st-accent); border-color:var(--st-accent-soft); background:var(--st-card);}
  .st-load-overlay{position:absolute; inset:0; z-index:80; background:var(--st-paper);
    display:flex; align-items:flex-start; justify-content:center; overflow:hidden;
    padding:2.4rem 1.5rem;}
  /* Report-shaped skeleton (replaces the old LOADING wordmark). Calm shimmer
     sweep; falls back to a gentle pulse under prefers-reduced-motion. */
  .st-sk{width:100%; max-width:640px; display:flex; flex-direction:column; gap:.85rem;}
  .st-sk-line{height:.95rem; border-radius:7px; background:var(--st-line);
    position:relative; overflow:hidden;}
  .st-sk-title{height:1.7rem; width:60%; border-radius:9px;}
  .st-sk-sub{height:.9rem; width:36%;}
  .st-sk-gap{height:.5rem;}
  .st-sk-chart{height:11rem; border-radius:12px; background:var(--st-line);
    position:relative; overflow:hidden; margin:.6rem 0;}
  .st-sk-line::after, .st-sk-chart::after{content:''; position:absolute; inset:0;
    transform:translateX(-100%);
    background:linear-gradient(90deg, transparent,
      color-mix(in srgb, var(--st-paper) 72%, transparent), transparent);
    animation:st-sk-shimmer 1.4s ease-in-out infinite;}
  @keyframes st-sk-shimmer{100%{transform:translateX(100%);}}
  @media (prefers-reduced-motion: reduce){
    .st-sk-line::after, .st-sk-chart::after{animation:none;}
    .st-sk{animation:st-sk-pulse 1.6s ease-in-out infinite;}
  }
  @keyframes st-sk-pulse{0%,100%{opacity:1;}50%{opacity:.55;}}
  .st-spin{display:inline-block; width:11px; height:11px; margin-right:.45rem; vertical-align:-1px;
    border:2px solid var(--st-line); border-top-color:var(--st-accent); border-radius:50%;
    animation:st-spin .8s linear infinite;}
  .st-spin--lg{width:26px; height:26px; border-width:2.5px; margin-right:0;}
  @keyframes st-spin{to{transform:rotate(360deg);}}
  .st-empty h3{font-family:'Source Serif 4',Georgia,serif; font-size:1.05rem; font-weight:500; color:var(--st-ink); margin:0;}
  .st-empty p{font-size:.85rem; line-height:1.55; margin:0;}

  /* Step 1 · Frame the Core — editable decision core + expansion axes, hosted
     in the left card above the composer. Add / edit inline / delete each row. */
  .st-core-units{display:flex; flex-wrap:wrap; gap:.3rem; margin-top:.35rem;}
  .st-core-units span{font-size:.62rem; color:#c2790b; background:#fdf3e2; border:1px solid #f2d9a8; border-radius:5px; padding:.08rem .4rem;}
  .st-ce-block{display:flex; flex-direction:column; gap:.4rem;}
  .st-ce-hd{font-size:.72rem; font-weight:500; color:var(--st-mut);}
  .st-ce-list{display:flex; flex-direction:column; gap:.4rem;}
  .st-ce-core, .st-ce-axis{background:var(--st-card); border:1px solid var(--st-line); border-radius:10px; padding:.55rem .65rem;
    display:flex; flex-direction:column; gap:.1rem;}
  .st-ce-line{display:flex; align-items:center; gap:.5rem;}
  .st-ce-dot{flex:none; width:9px; height:9px; border-radius:50%; background:var(--c,#ccc); box-shadow:0 0 0 3px color-mix(in srgb, var(--c,#ccc) 18%, transparent);}
  .st-ce-core .st-ce-name{flex:1; min-width:0; font-weight:600; color:var(--st-ink);}
  .st-ce-axis .st-ce-axname{flex:1; min-width:0; font-weight:600; color:var(--st-ink);}
  .st-ce-core input, .st-ce-axis input{border:0; background:transparent; font:inherit; font-size:.78rem; padding:.15rem .1rem; color:var(--st-ink);
    border-bottom:1px solid transparent; transition:.12s;}
  .st-ce-core .st-ce-role, .st-ce-axis .st-ce-axdesc{display:block; width:100%; font-size:.72rem; color:var(--st-mut); margin-top:.05rem;}
  .st-ce-core input:focus, .st-ce-axis input:focus{outline:none; border-bottom-color:var(--st-accent);}
  .st-ce-core input:hover, .st-ce-axis input:hover{border-bottom-color:var(--st-line);}
  .st-scard-dot{flex:none; width:9px; height:9px; border-radius:50%; background:var(--c,#ccc); align-self:center;}
  .st-ce-del{flex:none; border:0; background:transparent; color:var(--st-mut); font-size:1.05rem; line-height:1; cursor:pointer;
    width:22px; height:22px; border-radius:6px; transition:.12s;}
  .st-ce-del:hover{background:#fdecec; color:#dc2626;}
  .st-ce-add{align-self:flex-start; border:1px dashed var(--st-line); background:transparent; font:inherit; font-size:.74rem;
    color:var(--st-mut); padding:.35rem .7rem; border-radius:8px; cursor:pointer; transition:.12s;}
  .st-ce-add:hover{border-color:var(--st-accent); color:var(--st-accent); background:var(--st-accent-bg);}
  /* Step 2 subordination tree — each core org is a section, its influenced
     stakeholder groups nested beneath. */
  .st-ce-groups{display:flex; flex-direction:column; gap:.6rem;}
  /* Flattened: no section/row cards — org is a label, its groups sit on a
     colour rail beneath as compact divided rows. Removes the card-in-card
     nesting and cuts height so a long list stays manageable (outer scroll). */
  .st-og{margin-bottom:.55rem;}
  .st-og-hd{display:flex; align-items:center; gap:.45rem; margin-bottom:.15rem;}
  .st-og-hd b{flex:1; min-width:0; font-size:.8rem; font-weight:600; color:var(--st-ink); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
  .st-og-n{flex:none; font-family:'JetBrains Mono',monospace; font-size:.64rem; color:var(--st-mut);}
  .st-og-list{display:flex; flex-direction:column; margin:.15rem 0 0 .35rem;
    border-left:2px solid color-mix(in srgb, var(--c,#ccc) 60%, var(--st-line)); padding-left:.7rem;}
  .st-og-list .st-ce-axis{background:transparent; border:0; border-radius:0; padding:.3rem 0; gap:.02rem;
    border-bottom:1px solid var(--st-line);}
  .st-og-list .st-ce-axis:last-child{border-bottom:0;}
  .st-og-list .st-ce-axdesc{font-size:.7rem;}
  .st-og-empty{font-size:.72rem; color:var(--st-mut); padding:.2rem 0;}
  .st-og-add{margin:.2rem 0 0 1rem; border:0; background:transparent; font:inherit; font-size:.72rem; color:var(--st-accent);
    padding:.15rem 0; cursor:pointer; transition:.12s;}
  .st-og-add:hover{text-decoration:underline;}
  /* Wizard footer — Back + Run on the Dimensions step. */
  .st-step-actions{display:flex; align-items:center; gap:.6rem;}
  .st-step-actions .st-review-run{flex:1; margin:0;}
  .st-step-back{flex:none; border:1px solid var(--st-line); background:var(--st-card); font:inherit; font-size:.8rem;
    color:var(--st-mut); padding:.55rem .9rem; border-radius:10px; cursor:pointer; transition:.12s;}
  .st-step-back:hover{border-color:var(--st-accent); color:var(--st-accent);}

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
  /* Small info affordance — explanation lives in a hover/focus tooltip. */
  .st-info{display:inline-flex; align-items:center; justify-content:center; width:15px; height:15px; border-radius:50%;
    border:1px solid var(--st-line); color:var(--st-mut); font-family:'JetBrains Mono',monospace; font-size:.62rem;
    font-weight:600; font-style:normal; cursor:help; position:relative; vertical-align:middle; margin-left:.15rem; text-transform:none;}
  .st-info:hover, .st-info:focus{color:var(--st-accent); border-color:var(--st-accent); outline:none;}
  /* Tooltip is rendered in a body-level fixed node (see initInfoTips) so it
     escapes the scrollable config/review card that used to clip a CSS ::after. */
  .st-infotip{position:fixed; z-index:9999; display:none; width:250px; max-width:calc(100vw - 16px);
    background:#1c2030; color:#e6e9f0; font-family:'JetBrains Mono',monospace; font-size:.72rem; font-weight:400;
    line-height:1.5; letter-spacing:0; text-transform:none; padding:.6rem .75rem; border-radius:9px;
    box-shadow:0 8px 24px rgba(0,0,0,.28); pointer-events:none;}
  .st-review-field select{font:inherit; font-size:.85rem; color:var(--st-ink); background:var(--st-card);
    border:1px solid #c7c3b8; border-radius:9px; padding:.5rem .6rem; outline:none;}
  .st-review-field select:focus{border-color:var(--st-accent);}
  .st-review-seg{display:flex; gap:2px; background:var(--st-card); border:1px solid #c7c3b8; border-radius:9px; padding:3px; width:fit-content;}
  .st-review-seg button{border:0; background:none; font:inherit; font-size:.8rem; color:var(--st-mut);
    padding:5px 12px; border-radius:6px; cursor:pointer; transition:.15s; display:inline-flex; align-items:center; gap:5px;}
  .st-review-seg button.is-on{background:var(--st-accent-bg); color:var(--st-accent); font-weight:500;}
  .st-persp-ico{width:15px; height:15px; flex:none;}
  .st-review-chips{display:flex; flex-wrap:wrap; gap:.4rem;}
  .st-review-chips button{border:1px solid #c7c3b8; background:var(--st-card); font:inherit; font-size:.78rem;
    color:var(--st-mut); padding:.4rem .7rem; border-radius:14px; cursor:pointer; transition:.15s;}
  .st-review-chips button.is-on{border-color:var(--st-accent); background:var(--st-accent-bg); color:var(--st-accent); font-weight:500;}
  /* Step 3 · Your Perspective — the two-level seat picker. */
  .st-persp-sub{margin-top:.9rem;}
  .st-persp-sub2{margin-top:.6rem; padding-left:.9rem; border-left:2px solid var(--st-line);}
  .st-persp-sub-lbl{font-size:.82rem; font-weight:600; color:var(--st-ink); margin:0 0 .5rem;}
  .st-persp-opt{font-weight:400; font-size:.74rem; color:var(--st-mut); margin-left:.35rem;}
  /* Scrollable so a scenario with many core orgs never balloons the card —
     caps at ~4 rows visible, the rest scroll. */
  /* Rows kept short (real scenarios can generate a dozen+ orgs/groups) —
     the list scrolls at ~7 rows instead of ~3, so far more fit before
     scrolling kicks in. */
  .st-persp-orglist{display:flex; flex-direction:column; gap:.05rem; max-height:280px; overflow-y:auto; padding-right:2px;}
  .st-persp-row{display:flex; align-items:baseline; gap:.5rem; text-align:left; width:100%;
    border:0; background:none; border-radius:6px; padding:.3rem .35rem;
    cursor:pointer; transition:background .15s; font:inherit;}
  .st-persp-row:hover{background:var(--st-line-soft);}
  .st-persp-radio{flex:none; width:14px; height:14px; margin-top:.15em; border-radius:50%;
    border:1.5px solid #b9b4a6; position:relative; transition:border-color .15s;}
  .st-persp-row.is-on .st-persp-radio{border-color:var(--st-accent);}
  .st-persp-row.is-on .st-persp-radio::after{content:''; position:absolute; inset:2.5px; border-radius:50%; background:var(--st-accent);}
  .st-persp-row-name{font-size:.8rem; font-weight:600; color:var(--st-ink);}
  .st-persp-row.is-on .st-persp-row-name{color:var(--st-accent);}
  .st-persp-row-role{font-size:.72rem; color:var(--st-mut);}
  .st-persp-kind{display:flex; flex-direction:column; gap:.4rem;}
  .st-persp-kindrow{display:flex; flex-direction:column; align-items:flex-start; gap:.15rem; text-align:left;
    border:1px solid #c7c3b8; background:var(--st-card); border-radius:10px; padding:.6rem .8rem;
    cursor:pointer; transition:border-color .15s, background .15s; font:inherit;}
  .st-persp-kindrow:hover{border-color:var(--st-accent-soft);}
  .st-persp-kindrow.is-on{border-color:var(--st-accent); background:var(--st-accent-bg);}
  .st-persp-kindrow b{font-size:.84rem; color:var(--st-ink);}
  .st-persp-kindrow.is-on b{color:var(--st-accent);}
  .st-persp-kindrow span{font-size:.76rem; color:var(--st-mut); line-height:1.35;}
  .st-review-run{align-self:flex-start; border:0; background:var(--st-accent); color:#fff; font:inherit;
    font-size:.9rem; font-weight:600; padding:.75rem 1.3rem; border-radius:11px; cursor:pointer; transition:opacity .15s;}
  .st-review-run:hover{opacity:.9;}
  /* Config tab: full-width scroll pane (scrollbar hugs the panel edge, not
     the centred form), editable scenario textarea, and the action row. */
  .st-config-pane{flex:1 1 auto; min-height:0; overflow-y:auto; overflow-x:hidden; padding-top:1.3rem;}
  .st-config-pane .st-review{flex:none; overflow:visible; padding-top:0;}
  .st-config-scn{width:100%; resize:vertical; min-height:52px; font:inherit; font-size:.9rem; line-height:1.5;
    color:var(--st-ink); background:var(--st-card); border:1px solid #c7c3b8; border-radius:10px;
    padding:.6rem .75rem; outline:none;}
  .st-config-scn:focus{border-color:var(--st-accent);}
  /* The global .flow-screen input/select/textarea reset (style.css) strips
     borders; win it back with an ID-scoped rule so the config controls have
     a visible box. */
  #screen-studio .st-review-field select,
  #screen-studio .st-config-scn{border:1px solid #c7c3b8; background:var(--st-card);}
  #screen-studio .st-review-field select:focus,
  #screen-studio .st-config-scn:focus{border-color:var(--st-accent);}
  .st-config-actions{display:flex; gap:.6rem; align-items:center; margin-top:.3rem;}
  .st-config-save:disabled{opacity:.4; cursor:not-allowed;}
  .st-config-save{border:1px solid #c7c3b8; background:var(--st-card); color:var(--st-ink); font:inherit;
    font-size:.85rem; font-weight:500; padding:.7rem 1.1rem; border-radius:11px; cursor:pointer; transition:.15s;}
  .st-config-save:hover{border-color:var(--st-accent); color:var(--st-accent);}
  .st-config-save.is-saved{border-color:var(--st-ok); color:var(--st-ok);}

  /* Persistent pipeline progress — a compact "Task Progress N/5" summary
     with a dropdown of all 5 STAGES (done/active/pending), always at the
     top of the workbench during simulating/report (Kimi-style). */
  /* A lightweight status LINE under the title (Kimi-style) — a status dot +
     plain text, no border/box. Clickable to expand the stage list. */
  .st-prog{position:relative; margin:0 0 .5rem; min-width:0; max-width:min(48%, 430px); align-self:center;}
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
  /* Chevron hugs the text (small gap) and self-centers vertically. */
  .st-prog-chev{flex:none; align-self:center; margin-left:-.15rem; font-style:normal; color:var(--st-mut); font-size:.72rem; transition:transform .15s; opacity:.55;}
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
  /* A self-contained dark "canvas" panel inset inside the light card — even
     gutters + rounded on all sides + a soft lift, so the light header reads
     as a toolbar above a viewport rather than a white strip on a dark block. */
  .st-kg{position:relative; flex:1; min-height:300px; margin:.85rem 0 0;
    background:#0e1a2e; border-radius:16px; overflow:hidden;
    box-shadow:0 6px 22px rgba(16,17,22,.12);}
  .st-kg-canvas{position:absolute; inset:0;}
  .st-kg-overlay{position:absolute; left:1.3rem; top:1.2rem; right:1.3rem; pointer-events:none;}
  .st-kg-overlay p{font-family:'JetBrains Mono',monospace; font-size:.72rem; letter-spacing:.02em; color:#8b90a3; margin:0;}
  .st-kg-legend{position:absolute; left:1.3rem; bottom:1.2rem; display:flex; flex-direction:column; gap:.4rem;}
  .st-kg-legend span{display:flex; align-items:center; gap:.5rem; font-size:.76rem; color:#c7ccda;}
  .st-kg-legend i{width:8px; height:8px; border-radius:50%; display:inline-block;}

  /* ── Causal Graph tab: whole workbench goes dark, graph fills edge-to-edge,
     header becomes a dark toolbar on top (Kimi-style — no white seam). ── */
  .st-work--dark{background:#0e1a2e;}
  .st-work--dark .st-work-head{border-bottom-color:rgba(255,255,255,.10);}
  .st-work--dark .st-tab{color:#8b90a0;}
  .st-work--dark .st-tab:hover{color:#e6e9f0;}
  .st-work--dark .st-tab.is-on{color:#a9b6ff;}
  .st-work--dark .st-tab.is-on::after{background:#8b9bff;}
  .st-work--dark .st-prog-txt b{color:#f0f2f7;}
  .st-work--dark .st-prog-txt span{color:#8b90a0;}
  .st-work--dark .st-prog-chev{color:#8b90a0;}
  .st-work--dark .st-prog-drop{background:#161f30; border-color:rgba(255,255,255,.12);}
  .st-work--dark .st-prog-name{color:#e6e9f0;}
  .st-work--dark .st-prog-out{color:#8b90a0;}
  /* Graph bleeds past the card padding to fill the dark card, rounded only at
     the card's bottom corners; no inset shadow (it's on the same surface). */
  .st-work--dark .st-kg{margin:.6rem -2rem -1.9rem; border-radius:0 0 20px 20px; background:transparent; box-shadow:none;}

  /* Pre-run (no tabs): drop the header divider so the lone progress line
     doesn't hang over an empty rule. */
  .st-work--bare .st-work-head{border-bottom:0; margin-bottom:0; min-height:0;}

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

  .st-rpt{max-width:none;}
  /* Reading measure: the report body is 16px, so 620px lands at ~75 characters
     per line — the comfortable ceiling. The old 640px/14.4px pairing ran to
     ~90ch, wide enough that the eye loses its place on the return sweep. */
  .st-rr-inner{max-width:620px; margin:0 auto;}
  .st-rpt-head{display:flex; align-items:flex-start; justify-content:space-between; gap:1rem; margin-bottom:1.1rem;}
  .st-rpt-head h2{font-family:'Source Serif 4',Georgia,serif; font-size:1.35rem; font-weight:500; margin:0 0 .2rem; line-height:1.2;}
  .st-rpt-lens{font-size:.82rem; color:var(--st-mut); margin:0;}

  /* Real generated report (read-only) — structured sections. The type scale
     below is scoped to .st-rr: .st-rpt-head is shared with the demo report,
     which keeps the tighter sizes above. */
  .st-rr .st-rpt-head h2{font-size:1.75rem; line-height:1.15; letter-spacing:-.01em; margin-bottom:.3rem;}
  .st-rr .st-rpt-lens{font-size:.92rem; line-height:1.5;}
  .st-rr-abstract{font-size:1rem; line-height:1.7; color:var(--st-ink); margin-bottom:1.4rem;
    padding-bottom:1.2rem; border-bottom:1px solid var(--st-line);}
  .st-rr-sec{margin-bottom:2.2rem;}
  .st-rr-sec-hd{display:flex; align-items:baseline; gap:.6rem; margin-bottom:.7rem;}
  .st-rr-num{font-family:'JetBrains Mono',monospace; font-size:.85rem; color:var(--st-accent); flex:none;}
  .st-rr-sec-hd h3{font-family:'Source Serif 4',Georgia,serif; font-size:1.32rem; font-weight:600; line-height:1.3; margin:0; flex:1; min-width:0;}
  .st-rr-role{flex:none; font-size:.7rem; color:var(--st-mut); background:var(--st-paper); border:1px solid var(--st-line);
    padding:.15rem .5rem; border-radius:10px; text-transform:capitalize;}
  .st-rr-body{font-size:1rem; line-height:1.75; color:var(--st-ink);}
  .st-rr-body h1,.st-rr-body h2,.st-rr-body h3,.st-rr-body h4{font-family:'Source Serif 4',Georgia,serif; line-height:1.3; margin:1.3rem 0 .55rem;}
  .st-rr-body h1{font-size:1.28rem;} .st-rr-body h2{font-size:1.16rem;} .st-rr-body h3{font-size:1.06rem;}
  .st-rr-body .report-appendix{margin-top:1.5rem; border-top:1px solid var(--st-line); padding-top:.9rem;}
  .st-rr-body .report-appendix > summary,.st-rr-body .report-calculation > summary{cursor:pointer; font-weight:600;}
  .st-rr-body p{margin:0 0 .8rem;}
  .st-rr-body ul,.st-rr-body ol{margin:0 0 .8rem 1.2rem; padding:0;}
  .st-rr-body li{margin-bottom:.35rem;}
  .st-rr-body strong{font-weight:600;}
  .st-rr-body a{color:var(--st-accent); text-decoration:none; border-bottom:1px solid var(--st-accent-soft);}
  .st-rr-body table{width:100%; border-collapse:collapse; font-size:.88rem; margin:0 0 .9rem;}
  .st-rr-body th,.st-rr-body td{border:1px solid var(--st-line); padding:.4rem .55rem; text-align:left;}
  .st-rr-body th{background:var(--st-paper); font-weight:600;}
  /* ── Evidence layer (ported from the #report page, scoped to .st-rr) ──
     [WEB]/[SIM] blockquote badges — the backend stamps data-source.
     Colour carries meaning here: gold = grounded in a real-world source,
     neutral = the model talking. Blue stays reserved for structure and
     interaction (section numerals, links, buttons) so a citation pill can
     never be mistaken for a hyperlink.
     The !important below is for reports generated before the backend stopped
     inlining an orange border-left — inline styles outrank us. (No backticks
     in this block: the whole stylesheet is a JS template literal.) */
  .st-rr blockquote{border-left:2px solid var(--st-line) !important; border-radius:0 !important;}
  .st-rr blockquote[data-source]{position:relative; padding-top:30px !important;}
  .st-rr blockquote[data-source="web"]{border-left-color:rgba(169,133,63,.45) !important;}
  .st-rr blockquote[data-source="sim"]{border-left-color:rgba(20,22,32,.14) !important;}
  .st-rr blockquote[data-source]::before{position:absolute; top:8px; left:16px; display:inline-flex; align-items:center;
    padding:3px 9px 3px 7px; border-radius:999px; font-family:'Inter Tight',system-ui,sans-serif;
    font-size:10.5px; font-weight:600; font-style:normal; letter-spacing:.04em; text-transform:uppercase; line-height:1;}
  .st-rr blockquote[data-source="web"]::before{content:'Real-world source'; background:rgba(169,133,63,.09); color:#8a6d2f; border:1px solid rgba(169,133,63,.32);}
  /* Simulation is the common case — most quotes in a run are model output. A
     loud badge on the majority stops carrying information, so keep it quiet
     and let the rarer gold "real-world" badge be the one that reads. */
  .st-rr blockquote[data-source="sim"]::before{content:'Simulation'; background:rgba(20,22,32,.04); color:var(--st-mut); border:1px solid var(--st-line);}
  /* Inline citation pills (evidence.js A) */
  .st-rr .ev-cite{display:inline-flex; align-items:center; gap:3px; margin:0 1px; padding:.5px 7px .5px 5px; border-radius:999px;
    background:rgba(169,133,63,.09); border:1px solid rgba(169,133,63,.28); border-bottom:1px solid rgba(169,133,63,.28);
    color:#8a6d2f !important; font-family:'Inter Tight',system-ui,sans-serif; font-size:.78em; font-weight:500;
    font-style:normal; line-height:1.3; text-decoration:none; white-space:nowrap; vertical-align:baseline;}
  .st-rr .ev-cite:hover{background:rgba(169,133,63,.16); border-color:rgba(169,133,63,.5);}
  .st-rr .ev-cite--deep{background:rgba(169,133,63,.16); border-color:rgba(169,133,63,.45); font-weight:600;}
  .st-rr .ev-cite__ico{font-size:.82em; line-height:1;}
  .st-rr .ev-cite__txt{max-width:240px; overflow:hidden; text-overflow:ellipsis;}
  /* Per-section evidence credit (evidence.js B) */
  .st-rr .ev-bar{margin:-2px 0 .9rem;}
  .st-rr .ev-bar__text{font-family:'Source Serif 4',Georgia,serif; font-style:italic; font-size:.86rem; color:#475569;}
  .st-rr .ev-bar__n{font-style:normal; font-weight:600; color:#a9853f; font-variant-numeric:tabular-nums; padding:0 .5px;}
  .st-rr .ev-bar__ico{display:none;}
  /* Evidence & Sources summary (evidence.js C) */
  .st-rr .ev-sum__stats{display:grid; grid-template-columns:repeat(3,1fr); gap:10px; margin:0 0 1.2rem;}
  .st-rr .ev-sum__stat{padding:14px 16px; border-radius:10px; background:rgba(169,133,63,.05); border:1px solid rgba(169,133,63,.18); text-align:center;}
  .st-rr .ev-sum__stat-num{font-family:'Source Serif 4',Georgia,serif; font-size:26px; line-height:1; color:#8a6d2f; font-weight:600;}
  .st-rr .ev-sum__stat-lbl{font-size:11px; color:#64748b; margin-top:6px; line-height:1.35;}
  .st-rr .ev-sum__group{margin-bottom:1.1rem;}
  .st-rr .ev-sum__gh{display:flex; align-items:center; gap:8px; font-size:12px; font-weight:600; letter-spacing:.02em;
    text-transform:uppercase; color:#334155; margin:0 0 .6rem; font-family:'Inter Tight',system-ui,sans-serif;}
  .st-rr .ev-sum__list{list-style:none; margin:0; padding:0; display:flex; flex-wrap:wrap; gap:8px;}
  .st-rr .ev-sum__list--sim{flex-direction:column; gap:10px;}
  .st-rr .ev-sum__row{display:inline-flex; align-items:center; gap:6px; padding:5px 11px; border-radius:999px;
    background:rgba(169,133,63,.06); border:1px solid rgba(169,133,63,.22);}
  .st-rr .ev-sum__link{display:inline-flex; align-items:center; gap:7px; min-width:0; font-size:12.5px; font-weight:500;
    color:#8a6d2f; text-decoration:none; border-bottom:none;}
  .st-rr .ev-sum__link:hover{text-decoration:underline;}
  .st-rr .ev-sum__fav{flex:none; width:16px; height:16px; border-radius:3px; object-fit:contain;}
  .st-rr .ev-sum__dom{overflow:hidden; text-overflow:ellipsis; white-space:nowrap;}
  .st-rr .ev-sum__count{font-family:'JetBrains Mono',monospace; font-size:10.5px; color:#64748b;}
  .st-rr .ev-sum__simrow{padding:2px 0 2px 16px;}
  .st-rr .ev-sum__simtext{font-family:'Source Serif 4',Georgia,serif; font-style:italic; font-size:.82rem; line-height:1.55; color:#1e293b;}
  .st-rr .ev-sum__simsec{font-family:'JetBrains Mono',monospace; font-size:10px; letter-spacing:.06em; text-transform:uppercase; color:#4a5568; margin-top:6px;}
  .st-rr .ev-sum__empty{color:#94a3b8; font-size:12.5px;}
  @media (max-width:900px){ .st-rr .ev-sum__stats{grid-template-columns:1fr;} }
  /* Report action row — Download PDF / Share, ported
     from the #report page's inline actions, restyled as studio pills. */
  .st-rr-actions{display:flex; flex-wrap:wrap; gap:.45rem; margin:0 0 1.15rem;}
  .st-rr-abtn{display:inline-flex; align-items:center; gap:.42rem; border:1px solid var(--st-line);
    background:var(--st-card); font:inherit; font-size:.76rem; font-weight:600; color:var(--st-ink);
    padding:.42rem .85rem; border-radius:999px; cursor:pointer;
    transition:border-color .15s ease, color .15s ease, filter .15s ease;}
  .st-rr-abtn svg{width:14px; height:14px; flex:none;}
  .st-rr-abtn:hover{border-color:var(--st-accent); color:var(--st-accent);}
  .st-rr-abtn--primary{background:var(--st-accent); border-color:var(--st-accent); color:#fff;}
  .st-rr-abtn--primary:hover{filter:brightness(1.07); color:#fff;}
  .st-rr-abtn:disabled{opacity:.45; cursor:not-allowed;}
  .st-rr-abtn:disabled:hover{border-color:var(--st-line); color:var(--st-ink);}
  .st-rr-abtn--primary:disabled:hover{color:#fff;}
  .st-rr-abtn.is-copied{border-color:var(--st-ok); color:var(--st-ok);}
  .st-rr-abtn.is-running{background:rgba(37,99,235,.08); border-color:rgba(37,99,235,.42); color:var(--st-accent);}
  .st-rr-abtn.is-ready{background:rgba(16,185,129,.10); border-color:rgba(16,185,129,.45); color:#047857;}
  .st-rr-abtn.is-ready:hover{background:rgba(16,185,129,.16); border-color:#059669; color:#065F46;}
  .st-rr-abtn.is-error{background:rgba(239,68,68,.07); border-color:rgba(239,68,68,.40); color:#B91C1C;}
  @keyframes st-spin{to{transform:rotate(360deg);}}
  .st-spin{animation:st-spin .9s linear infinite;}
  /* Personal decision home example cards */
  .st-peg-grid{display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; width:100%; margin:18px 0 26px;}
  .st-peg{display:flex; flex-direction:column; align-items:flex-start; text-align:left; gap:7px;
    background:#fff; border:1px solid rgba(15,23,42,.09); border-radius:14px; padding:15px 16px;
    cursor:pointer; font:inherit; color:var(--st-ink);
    box-shadow:0 2px 8px rgba(15,23,42,.03);
    transition:transform .16s ease, border-color .16s ease, box-shadow .16s ease;}
  .st-peg:hover{transform:translateY(-2px); border-color:rgba(37,99,235,.42);
    box-shadow:0 10px 24px rgba(15,23,42,.08);}
  .st-peg-top{display:flex; align-items:center; justify-content:space-between; width:100%; gap:8px;}
  .st-peg-tag{font-size:11px; font-weight:700; letter-spacing:.03em; color:#1D4ED8;
    background:rgba(37,99,235,.08); padding:3px 9px; border-radius:999px;}
  .st-peg-arrow{font-size:13px; color:#94A3B8; transition:transform .16s ease, color .16s ease;}
  .st-peg:hover .st-peg-arrow{color:#1D4ED8; transform:translate(2px,-2px);}
  .st-peg-title{font-size:14.5px; font-weight:700; line-height:1.3; color:#0F172A;}
  .st-peg-sum{font-size:12.5px; line-height:1.48; color:#64748B;}
  @media (max-width:760px){ .st-peg-grid{grid-template-columns:1fr;} }
  /* Jump to top/bottom FABs — bottom-left of the work panel, ported from the
     #report page. Hidden until useful; pure opacity/transform transitions. */
  .st-rr-fabs{position:absolute; right:16px; bottom:16px; display:flex; flex-direction:column; gap:6px; z-index:5;}
  .st-rr-fab{width:28px; height:28px; border-radius:50%; cursor:pointer;
    display:flex; align-items:center; justify-content:center;
    background:var(--st-card); color:var(--st-mut); border:1px solid var(--st-line);
    box-shadow:0 2px 8px rgba(16,17,22,.10);
    opacity:0; transform:translateY(6px); pointer-events:none;
    transition:opacity .18s ease, transform .18s ease, border-color .15s ease, color .15s ease;}
  .st-rr-fab.is-visible{opacity:1; transform:translateY(0); pointer-events:auto;}
  .st-rr-fab:hover{border-color:var(--st-accent); color:var(--st-accent);}
  .st-rr-fab svg{width:14px; height:14px;}
  .st-updated{flex:none; display:inline-flex; align-items:center; gap:.3rem; font-size:.72rem; padding:.25rem .55rem;
    border-radius:12px; background:var(--st-line); color:var(--st-mut);}
  .st-updated i{font-style:normal;}
  .st-updated.is-live{background:#dcf5e5; color:var(--st-ok);}
  @keyframes st-flash{0%{background:#fff3cf;}100%{background:transparent;}}
  /* Step 5 · Distill — headline stat strip. */
  .st-stats{display:grid; grid-template-columns:repeat(4,1fr); gap:.55rem; margin-bottom:1.1rem;}
  .st-stat{background:var(--st-card); border:1px solid var(--st-line); border-radius:11px; padding:.7rem .75rem;}
  .st-stat-v{font-family:'Source Serif 4',Georgia,serif; font-size:1.4rem; font-weight:500; line-height:1; color:var(--st-ink);
    font-variant-numeric:tabular-nums;}
  .st-stat-k{font-size:.68rem; color:var(--st-mut); margin-top:.35rem; line-height:1.3;}

  /* Forecast band — point estimate within the 80% CI. */
  .st-fc{background:var(--st-card); border:1px solid var(--st-line); border-radius:12px; padding:.85rem .95rem; margin-bottom:1.1rem;}
  .st-fc-head{display:flex; align-items:baseline; justify-content:space-between; gap:.6rem; margin-bottom:.75rem;}
  .st-fc-head span{font-size:.76rem; color:var(--st-mut); min-width:0;}
  .st-fc-head b{flex:none; font-family:'Source Serif 4',Georgia,serif; font-size:1.5rem; font-weight:500; color:var(--st-accent);}
  .st-fc-track{position:relative; height:8px; background:var(--st-accent-bg); border-radius:99px;}
  .st-fc-band{position:absolute; inset:0; border-radius:99px; background:linear-gradient(90deg,var(--st-accent-soft),var(--st-accent));}
  .st-fc-point{position:absolute; top:50%; width:14px; height:14px; border-radius:50%; background:#fff; border:3px solid var(--st-accent);
    transform:translate(-50%,-50%); box-shadow:0 1px 4px rgba(37,71,244,.4);}
  .st-fc-scale{display:flex; justify-content:space-between; margin-top:.5rem; font-family:'JetBrains Mono',monospace; font-size:.66rem; color:var(--st-mut);}

  /* Section headings inside the report. */
  .st-block-hd{font-size:.82rem; font-weight:600; color:var(--st-ink); margin:0 0 .6rem; display:flex; align-items:baseline; gap:.5rem;}
  .st-block-hd em{font-style:normal; font-size:.68rem; font-weight:400; color:var(--st-mut);}

  /* Scenario paths — bull / base / bear. */
  .st-scns{display:flex; flex-direction:column; gap:.55rem; margin-bottom:1.2rem;}
  .st-scn{border:1px solid var(--st-line); border-left:3px solid var(--st-line); border-radius:10px; padding:.65rem .8rem; background:var(--st-card);}
  .st-scn--bull{border-left-color:var(--st-ok);}
  .st-scn--base{border-left-color:var(--st-accent);}
  .st-scn--bear{border-left-color:var(--st-warn);}
  .st-scn-top{display:flex; align-items:baseline; justify-content:space-between; gap:.6rem; margin-bottom:.4rem;}
  .st-scn-lbl{font-size:.8rem; font-weight:600; color:var(--st-ink);}
  .st-scn-top b{flex:none; font-family:'Source Serif 4',Georgia,serif; font-size:1.05rem; font-weight:500; color:var(--st-ink);}
  .st-scn-bar{height:5px; background:var(--st-line); border-radius:99px; overflow:hidden; margin-bottom:.4rem;}
  .st-scn--bull .st-scn-bar span{background:var(--st-ok);}
  .st-scn--base .st-scn-bar span{background:var(--st-accent);}
  .st-scn--bear .st-scn-bar span{background:var(--st-warn);}
  .st-scn-bar span{display:block; height:100%; border-radius:99px;}
  .st-scn-note{font-size:.74rem; line-height:1.45; color:var(--st-mut);}

  /* Decision-core positions + sentiment sparklines. */
  .st-dc{display:flex; flex-direction:column; gap:.4rem; margin-bottom:1.2rem;}
  .st-dc-row{display:grid; grid-template-columns:1fr 120px auto; align-items:center; gap:.7rem;
    border:1px solid var(--st-line); border-radius:10px; padding:.55rem .75rem; background:var(--st-card);}
  .st-dc-main{min-width:0;}
  .st-dc-main b{display:block; font-size:.78rem; font-weight:600; color:var(--st-ink); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
  .st-dc-main span{font-size:.7rem; color:var(--st-mut);}
  .st-dc-spark{width:120px; height:30px;}
  .st-spark{width:100%; height:100%; overflow:visible;}
  .st-spark polyline{fill:none; stroke:var(--st-accent); stroke-width:1.5; vector-effect:non-scaling-stroke;}
  .st-dc-meta{display:flex; flex-direction:column; align-items:flex-end; gap:.25rem;}
  .st-dc-act{font-family:'JetBrains Mono',monospace; font-size:.64rem; color:var(--st-mut);}
  .st-dc-sent{display:flex; align-items:center; gap:.4rem;}
  .st-dc-sent i{position:relative; display:block; width:56px; height:5px; background:var(--st-line); border-radius:99px; overflow:hidden;}
  .st-dc-sent i::after{content:''; position:absolute; inset:0 auto 0 0; width:var(--w,0); background:var(--st-accent); border-radius:99px;}
  .st-dc-sent em{flex:none; font-style:normal; font-family:'JetBrains Mono',monospace; font-size:.64rem; color:var(--st-ink); width:16px; text-align:right;}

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
  /* Forecast-range slider — Claude effort-slider style: a pill track with a
     dot per stop and a rounded accent thumb. Reused on the light intake card
     and the dark Config tab (same light-boxed control as the selects). */
  /* Compact, left-aligned (not full width) filled pill with a lozenge thumb —
     modelled on Claude's Effort slider. Labels sit above the two ends. */
  .st-conf-ends{display:flex; justify-content:space-between; width:100%; max-width:230px; font-size:.7rem; color:var(--st-mut); margin-bottom:.25rem;}
  .st-conf-slider{position:relative; width:100%; max-width:230px; height:24px; display:flex; align-items:center;}
  .st-conf-track{position:absolute; inset:0; border-radius:12px; background:#eae6dc; border:1px solid #d5d0c4; box-shadow:inset 0 1px 2px rgba(0,0,0,.06);}
  .st-conf-fill{position:absolute; left:1px; top:1px; bottom:1px; width:0; border-radius:11px; background:#c6bfae; pointer-events:none; transition:width .12s cubic-bezier(.16,1,.3,1);}
  .st-conf-dots{position:absolute; left:0; right:0; display:flex; justify-content:space-between; padding:0 12px; pointer-events:none;}
  .st-conf-dot{width:3px; height:3px; border-radius:50%; background:#8f8878;}
  .st-conf-range{position:relative; width:100%; height:24px; margin:0; background:transparent; -webkit-appearance:none; appearance:none; cursor:pointer;}
  .st-conf-range:focus{outline:none;}
  .st-conf-range::-webkit-slider-runnable-track{height:24px; background:transparent; border:0;}
  .st-conf-range::-webkit-slider-thumb{-webkit-appearance:none; width:24px; height:18px; margin-top:3px; border-radius:7px;
    background:#fff; border:1px solid #cbc6b9; box-shadow:0 1px 3px rgba(0,0,0,.2); cursor:pointer;}
  .st-conf-range::-moz-range-track{height:24px; background:transparent; border:0;}
  .st-conf-range::-moz-range-thumb{width:24px; height:18px; border-radius:7px; background:#fff;
    border:1px solid #cbc6b9; box-shadow:0 1px 3px rgba(0,0,0,.2); cursor:pointer;}
  .st-slider b{font-size:.82rem; width:56px; text-align:right; font-variant-numeric:tabular-nums;}
  .st-slider b.is-accent{color:var(--st-accent);}

  /* ── Mobile / narrow viewport (≤768px) ─────────────────────────────────
     The desktop layout is a fixed two-pane grid (256px nav + 520px chat +
     workbench) — ~776px of fixed structure that can't fit a phone. On narrow
     screens: the nav rail becomes an off-canvas drawer over a scrim, and the
     main content (home + the chat/workbench) goes single-column full-width. */
  @media (max-width:768px){
    /* Nav rail → off-canvas drawer. It still uses .st-collapsed to hide, but
       here even when OPEN it overlays the content instead of taking a column.
       NOTE: .st-collapsed is set ON .st-shell itself, so target it with
       .st-shell.st-collapsed (same element) — NOT a descendant combinator. */
    .st-nav{position:absolute; top:0; left:0; bottom:0; z-index:60; width:82vw; max-width:300px; flex-basis:auto;
      box-shadow:2px 0 24px rgba(0,0,0,.18);}
    .st-shell.st-collapsed .st-nav{display:none;}
    /* Shared scrim behind whichever overlay is open (nav drawer OR chat sheet).
       Visible unless BOTH are closed — i.e. hidden only when the nav is
       collapsed AND the chat sheet isn't open. Tap it to dismiss (JS decides
       which layer closes). */
    .st-shell::before{content:''; position:absolute; inset:0; z-index:55; background:rgba(15,17,24,.42);
      opacity:1; transition:opacity .2s ease;}
    .st-shell.st-collapsed:not(.st-chat-open)::before{opacity:0; pointer-events:none;}
    /* In share mode the only overlay that can exist is the nav drawer, which
       announces itself by dropping .st-collapsed. The chat sheet is display:none
       there, so its open-flag must not be allowed to hold the scrim up on its
       own -- whatever route set it. Belt to the braces above. */
    #screen-studio.st-share .st-shell.st-collapsed::before{opacity:0; pointer-events:none;}
    /* The floating re-open button is always available on mobile. */
    .st-navexpand{display:grid;}
    .st-shell.st-collapsed .st-navexpand{display:grid;}

    /* ── Workbench-first layout ──────────────────────────────────────────
       The workbench is the mobile main view (full-bleed, full-height). The
       conversation becomes a bottom sheet you pull up via the chat FAB. */
    .st-body{grid-template-columns:1fr;}
    /* Work view: the workbench fills the body; the chat pane is pulled out of
       the flow and shown as an overlay sheet instead of a stacked block. */
    .st-body:not(.st-body--home){display:block; position:relative;}
    .st-work{margin:0; border-radius:0; box-shadow:none; padding:.6rem .9rem 1.4rem;
      height:100%; min-height:0;}
    /* Share mode has to be re-stated at its own specificity, not inherited
       from the rule above. The share rule up top is written as
       #screen-studio.st-share .st-work {margin:16px} -- specificity (1,2,0),
       and a media query adds nothing to specificity, so the bare
       .st-work {margin:0} at (0,1,0) never won. A shared report on a phone
       kept a 16px frame on all four sides and lost that much width to it.
       The desktop inset stays; only the phone goes full-bleed.
       (No backticks in here: this whole block is a JS template literal.) */
    #screen-studio.st-share .st-work{margin:0; border-radius:0; box-shadow:none;}

    /* Chat → bottom sheet. Off-screen by default; slides up when the shell
       gets .st-chat-open. Rounded top, its own scroll, capped height so the
       workbench stays visible behind the scrim. */
    /* fixed, not absolute. An absolutely positioned child still counts
       toward its ancestor's scrollable overflow, so the CLOSED sheet --
       pushed 102% down, about 653px on a 844px screen -- handed .st-body
       exactly that much extra scroll. Scrolling the workbench then dragged
       the conversation into view from underneath, with no one having
       touched the chat button. Clipping the container does not fix it
       (the overflow is still there, measured); taking the sheet out of
       flow entirely does, and viewport-fixed is what a bottom sheet is
       anyway. Verified: no ancestor sets transform/filter/will-change, so
       fixed resolves against the viewport and not against some element. */
    .st-chat{position:fixed; left:0; right:0; bottom:0; z-index:58;
      height:min(82vh,640px); background:var(--st-paper); border-radius:18px 18px 0 0;
      box-shadow:0 -10px 34px rgba(16,17,22,.22); transform:translateY(102%);
      transition:transform .26s cubic-bezier(.22,.61,.36,1); will-change:transform;}
    .st-shell.st-chat-open .st-chat{transform:translateY(0);}
    /* Bottom-sheet header: grabber + title + close. */
    .st-sheet-head{display:flex; align-items:center; gap:.5rem; flex:none; position:relative;
      padding:.5rem 1rem .35rem;}
    .st-sheet-grab{position:absolute; top:8px; left:50%; transform:translateX(-50%);
      width:38px; height:4px; border-radius:99px; background:var(--st-line); cursor:pointer;}
    .st-sheet-title{flex:1; margin-top:.5rem; font-size:.8rem; font-weight:600; color:var(--st-mut);
      letter-spacing:.01em;}
    .st-sheet-close{flex:none; margin-top:.4rem; width:30px; height:30px; display:grid; place-items:center;
      border:0; border-radius:8px; background:transparent; color:var(--st-mut); cursor:pointer;}
    .st-sheet-close svg{width:17px; height:17px;}
    .st-sheet-close:active{background:rgba(20,22,32,.08);}
    /* Thread: drop the desktop top-mask + big top padding (they clipped the
       first agent card on mobile); it now scrolls cleanly inside the sheet. */
    .st-thread{-webkit-mask-image:none; mask-image:none; padding:.4rem 1rem 1rem;}
    /* Composer pinned to the sheet bottom, above the iOS home indicator. */
    .st-composer{margin:0; position:sticky; bottom:0; border-radius:0;
      padding:.6rem .9rem calc(.6rem + env(safe-area-inset-bottom,0px));
      background:var(--st-paper); border-top:1px solid var(--st-line);}
    .st-ask-slot{padding:0 .9rem .6rem;}
    .st-demobar{margin:0 .9rem calc(.8rem + env(safe-area-inset-bottom,0px));}

    /* Chat FAB — bottom-right, above the workbench; hidden while the sheet is
       open (its own close/scrim handle dismissal) and on the home view. */
    .st-chatfab{position:absolute; right:16px; bottom:calc(18px + env(safe-area-inset-bottom,0px));
      z-index:40; display:grid; place-items:center; width:50px; height:50px; border:0; border-radius:50%;
      background:var(--st-accent); color:#fff; cursor:pointer;
      box-shadow:0 8px 22px rgba(37,71,244,.34); transition:transform .12s ease, filter .12s ease;}
    .st-chatfab svg{width:22px; height:22px;}
    .st-chatfab:active{transform:scale(.92);}
    .st-shell.st-chat-open .st-chatfab{opacity:0; pointer-events:none;}
    /* No FAB on the home landing — there's no workbench to sit over there. */
    .st-shell.st-athome .st-chatfab{display:none;}

    /* Home view fixes. */
    .st-home{padding:clamp(24px,6vh,56px) 18px 6vh;}
    .st-home-title{margin-bottom:.2rem;}
    .st-home-box{margin-top:22px;}
    /* Pills → 2-col grid instead of a tall single stacked column, so they
       don't push the demo card below the fold. There are 5 pills (an odd
       count), so the last one is stretched across both columns — otherwise it
       sits alone in the left cell and reads as a broken, lopsided row. */
    .st-home-pills{display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-top:16px;}
    .st-home-pills .st-pill:last-child:nth-child(odd){grid-column:1 / -1;}
    .st-pill{justify-content:center;}
    .st-home-demo{flex-direction:column; margin-top:24px; min-height:0;}
    .st-demo-fig{width:100%;}                        /* was fixed 300px */

    /* Header: STACK on mobile — progress row on top, then the scrolling tab
       strip below. A side-by-side row starved the tabs of width (the progress
       pill took ~half), so they couldn't scroll and the first tab hid under
       the floating ☰ button. Stacking gives the tab strip the full width. */
    .st-work-head{flex-direction:column; align-items:stretch; gap:.5rem;
      position:sticky; top:0; z-index:12; background:#fbfaf7; margin-bottom:.7rem;
      /* Clear the absolutely-positioned ☰ nav button (top/left:14px, 32px tall,
         so it spans y≈14–46px) so it never overlaps the header content. */
      padding-top:46px;}
    .st-work--dark .st-work-head{background:#0e1a2e;}
    /* Progress pill: full width on its own row (was capped at 48%). */
    .st-prog{max-width:100%; align-self:stretch; margin:0;}
    /* Tab strip: take the full row and scroll horizontally within its own
       track instead of widening the pane. Right-fade hint that there's more. */
    .st-tabs{flex:1 1 auto; min-width:0; overflow-x:auto; -webkit-overflow-scrolling:touch;
      flex-wrap:nowrap; scrollbar-width:none; padding-bottom:2px;}
    .st-tabs::-webkit-scrollbar{display:none;}
    .st-tab{flex:none;}
    .st-head-spacer{display:none;}
    .st-work--ob{padding:0;}
    .st-work--ob .st-work-head{padding:46px .9rem 0;}

    /* Multi-column grids → single column so they don't cram/overflow. */
    .st-review-grid{grid-template-columns:1fr;}
    .st-pm-grid, .st-pm-dcards{grid-template-columns:1fr;}
    .st-stats{grid-template-columns:repeat(2,1fr);} /* 4-up stat strip → 2-up */
    .st-depts{grid-template-columns:1fr;}

    /* Report typography: the 640px centered column becomes full-width, and
       wide content (tables) scrolls in its own track rather than the page. */
    .st-rr-inner{max-width:100%;}
    .st-rr .st-rpt-head h2{font-size:1.4rem;}
    .st-rr-sec-hd h3{font-size:1.15rem;}
    .st-rr-body{font-size:.95rem;}
    .st-rr table{display:block; overflow-x:auto; -webkit-overflow-scrolling:touch;}

    /* Dropdowns with fixed min-widths can exceed a narrow pane — cap them. */
    .st-prog-drop{min-width:0; max-width:calc(100vw - 32px);}
    .st-back{top:12px; left:12px;}
  }
  `;
  document.head.appendChild(s);
}
