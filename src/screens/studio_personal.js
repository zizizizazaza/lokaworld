// studio_personal.js — Studio's 个人决策 (personal decision) mode.
//
// Pure helpers only: the stage list, the decision card, the live run panel
// and their CSS. All state and wiring stay in studio.js; everything here
// takes plain data in and returns HTML.
//
// The backend contract (see backend/app/services/personal/):
//   POST /api/workflow/analyze-personal  → the decision card
//        {kind: 'decision'|'safety', template: 'repeat_attempt'|'generic', lang, summary,
//         options[{id,label}], inputs[{id,label,value,unit,stated,required?}],
//         dimensions[{id,label,kind:'money'|'score'|'measure',weight,better}], variants[{key,label,change}],
//         currency, horizon_years, sim{agents,rounds,storylines,models}, message (safety)}
//   POST /api/workflow/plan {sim_kind:'personal', personal_profile: <the card>}
//   timeline: personal_profile, self_world_built, assumptions_ready, agents_total,
//             agent_spawned, round_progress, round_action, agents_done,
//             decision_ready, report_ready, personal_safety
//   GET /api/project/<id>/data → config.sim_kind, decision{intake,profile,world,assumptions,agents,results}

// Same shape as the economic STAGES so the progress header works unchanged.
// Slugs 'simulate' / 'distill' are kept on purpose (studio.js looks them up):
// 'simulate' is the agent rounds, so the Discussion tab's "debate starting"
// state lines up with them.
export const PERSONAL_STAGES = [
  { slug: 'profile', name: 'Confirm the Decision', out: 'Options, the numbers, and what matters' },
  { slug: 'world', name: 'Map Their World', out: 'People, organisations and markets around the decision' },
  { slug: 'assume', name: 'Build the Model', out: 'Every assumption with a range and a source' },
  { slug: 'simulate', name: 'Agents Play It Out', out: 'The person and the people around them, round by round' },
  { slug: 'lives', name: 'Simulate Parallel Lives', out: 'Simulate each model and combine the results' },
  { slug: 'distill', name: 'Write the Decision', out: 'Conditional conclusion, what reverses it, what-ifs' },
];

const SURVEY_STAGES = [
  { slug: 'profile', name: 'Confirm the Survey', out: 'Target audience, sample size, and survey inputs' },
  { slug: 'world', name: 'Map the Context', out: 'Factors that may shape responses' },
  { slug: 'assume', name: 'Set Up the Sample', out: 'Audience segments and quotas' },
  { slug: 'simulate', name: 'Collect Responses', out: 'Virtual respondents answer in batches' },
  { slug: 'lives', name: 'Summarize Results', out: 'Aggregate survey responses across segments' },
  { slug: 'distill', name: 'Write the Report', out: 'Findings, response excerpts, and methods' },
];

const SANDBOX_STAGES = [
  { slug: 'profile', name: 'Confirm the Scenario', out: 'Participants and simulation settings' },
  { slug: 'world', name: 'Map the Context', out: 'Conditions that shape participant decisions' },
  { slug: 'assume', name: 'Set Initial Conditions', out: 'Starting state and settlement rules' },
  { slug: 'simulate', name: 'Run Interactive Rounds', out: 'Participants act and the engine settles each round' },
  { slug: 'lives', name: 'Summarize Results', out: 'Final outcomes and their round-by-round changes' },
  { slug: 'distill', name: 'Write the Report', out: 'Findings, decision logs, and methods' },
];

const EXPERIMENT_STAGES = [
  { slug: 'profile', name: 'Confirm the Experiment', out: 'Factors, levels, and screening quotas' },
  { slug: 'world', name: 'Map the Context', out: 'The setting for the controlled comparison' },
  { slug: 'assume', name: 'Assign the Samples', out: 'Balanced factor combinations and shuffled pools' },
  { slug: 'simulate', name: 'Run the Screenings', out: 'Evaluators review their assigned pools independently' },
  { slug: 'lives', name: 'Summarize Results', out: 'Selection counts and rates by factor' },
  { slug: 'distill', name: 'Write the Report', out: 'Comparisons, screening records, and methods' },
];

export const PERSONAL_EXAMPLE = "I'm 38. I've built 4 products and none of them took off. "
  + "I have $40k of savings left and a job offer at $150k a year. "
  + "Should I spend 18 more months on a 5th product, or take the job? "
  + "Also show what changes if I'd had one small success before, or twice the savings.";

export const PERSONAL_EXAMPLES = [
  PERSONAL_EXAMPLE,
  "I'm 29, a product manager earning $9k a month with $150k saved. I got into a full-time two-year MBA "
    + "that costs about $200k all in. Quit and go, or stay and push for a promotion next year? "
    + 'I care most about long-term income and career ceiling, but two years without pay worries me.',
  "My partner got a job offer in another city. We've been together 6 years and I like my own job a lot. "
    + "Do I move with them, stay and try long distance for a year, or ask them to turn it down?",
  "I have ¥300k savings and 12 months of runway to build an indie AI productivity app solo. "
    + "From this same starting point, compare 4 monetization & GTM strategies: "
    + "(1) One-time purchase via Product Hunt / social launch, "
    + "(2) Freemium + monthly SaaS subscription via SEO/content, "
    + "(3) High-ticket niche B2B workflow tool via cold outreach, "
    + "(4) Keep day job & validate nights/weekends first before quitting.",
];

export const PERSONAL_EXAMPLE_CARDS = [
  {
    tag: 'Startup vs Job',
    title: '5th product or $150k offer?',
    summary: '38yo · 4 past misses · $40k saved · 18-month runway vs stable $150k/yr salary.',
    prompt: PERSONAL_EXAMPLES[0],
  },
  {
    tag: 'Multi-Strategy · 4 Paths',
    title: 'Indie AI App: 4 Monetization Paths',
    summary: 'Same ¥300k runway · compare One-time vs SaaS vs Niche B2B vs Validate part-time.',
    prompt: PERSONAL_EXAMPLES[3],
  },
  {
    tag: 'MBA vs Promotion',
    title: 'Two-year MBA or stay?',
    summary: '29yo PM · $9k/mo · $150k saved · $200k tuition & living vs long-term ceiling.',
    prompt: PERSONAL_EXAMPLES[1],
  },
  {
    tag: 'Life & Relocation',
    title: 'Move with partner or stay?',
    summary: '6 years together · love current job · relocate, try 1-yr long distance, or decline.',
    prompt: PERSONAL_EXAMPLES[2],
  },
];

// v1 compatibility: the startup profile fields (old cards / restored v1 runs).
export const PROFILE_FIELDS = [
  { k: 'age', label: 'Age', unit: 'years' },
  { k: 'prior_failures', label: 'Past attempts that failed', unit: 'count' },
  { k: 'prior_successes', label: 'Past small successes', unit: 'count' },
  { k: 'savings', label: 'Savings', unit: 'money' },
  { k: 'monthly_burn', label: 'Monthly living cost', unit: 'money_per_month' },
  { k: 'offer_salary', label: 'Job offer (per year)', unit: 'money_per_year' },
  { k: 'attempt_months', label: 'Next attempt length', unit: 'months' },
  { k: 'horizon_years', label: 'Compare over', unit: 'years' },
];
const V1_REQUIRED = ['prior_failures', 'savings', 'offer_salary', 'attempt_months'];
const CJK = /[一-鿿]/;
const SIM_BOUNDS = { agents: [5, 500], rounds: [3, 8], storylines: [1, 4], models: [1, 10] };
const SIM_DEFAULT = { agents: 50, rounds: 6, storylines: 3, models: 3 };

// A v1 profile-info object (bare startup profile) → the v2 card shape.
function cardFromV1(info) {
  const p = (info && info.profile) || {};
  const provided = new Set((info && info.provided) || []);
  return {
    kind: 'decision', template: 'repeat_attempt', lang: info.lang, summary: info.summary,
    options: (info.options || []).map((o, i) => ({ id: `o${i + 1}`, label: o.label })),
    inputs: PROFILE_FIELDS.map((f) => ({
      id: f.k, label: f.label, value: p[f.k] ?? null, unit: f.unit, stated: provided.has(f.k),
      required: V1_REQUIRED.includes(f.k), estimate_if_empty: f.k === 'monthly_burn',
    })),
    dimensions: [{ id: 'money', label: 'Net worth over the horizon', kind: 'money', weight: 5, better: 'higher' }],
    variants: (info.variants || []).map((v) => ({ key: v.key, label: v.label, change: v.profile || v.change || {} })),
    currency: p.currency || 'USD',
    sim: { ...SIM_DEFAULT },
  };
}

export function normalizeCard(d) {
  if (!d) return null;
  if (d.kind === 'safety') return d;
  if (!d.inputs && d.profile) return cardFromV1(d);
  const c = { ...d };
  c.options = (c.options || []).map((o, i) => ({ id: o.id || `o${i + 1}`, label: o.label || '' }));
  while (c.options.length < 2) c.options.push({ id: `o${c.options.length + 1}`, label: '' });
  c.inputs = (c.inputs || []).map((x) => ({ ...x }));
  c.dimensions = (c.dimensions || []).map((x) => ({ better: 'higher', ...x }));
  c.variants = (c.variants || []).map((v) => ({ ...v, change: v.change || v.profile || {} }));
  c.sim = { ...SIM_DEFAULT, ...(c.sim || {}) };
  c.currency = c.currency || 'USD';
  return c;
}

export function emptyPersonal(question) {
  const zh = CJK.test(question || '');
  return normalizeCard({
    kind: 'decision', template: 'generic', lang: zh ? 'zh' : 'en', summary: question || '',
    options: [{ id: 'o1', label: '' }, { id: 'o2', label: '' }],
    inputs: [],
    dimensions: [{ id: 'wellbeing', label: zh ? '整体满意度' : 'Overall wellbeing', kind: 'score', weight: 3, better: 'higher' }],
    variants: [], currency: 'USD', horizon_years: null,
  });
}

// What still blocks the Run button, as human-readable labels.
export function personalBlocking(card) {
  if (!card) return ['the decision'];
  const out = [];
  const named = (card.options || []).filter((o) => (o.label || '').trim());
  if (named.length < 2) out.push('at least two options');
  (card.inputs || []).forEach((i) => {
    if (i.required && (i.value == null || i.value === '' || Number.isNaN(+i.value))) out.push(i.label);
  });
  return out;
}

export function personalPayload(card) {
  const c = normalizeCard(card);
  const opts = c.options.filter((o) => (o.label || '').trim()).map((o, i) => ({ id: `o${i + 1}`, label: o.label.trim() }));
  const num = (v) => (v == null || v === '' || Number.isNaN(+v) ? null : +v);
  const sim = {};
  Object.entries(SIM_BOUNDS).forEach(([k, [lo, hi]]) => {
    const v = num(c.sim[k]);
    sim[k] = v == null ? SIM_DEFAULT[k] : Math.max(lo, Math.min(hi, Math.round(v)));
  });
  return {
    kind: 'decision', template: c.template, lang: c.lang, summary: c.summary,
    currency: c.currency, horizon_years: num(c.horizon_years),
    options: opts,
    inputs: c.inputs.map((i) => ({ ...i, value: num(i.value), stated: num(i.value) != null })),
    dimensions: c.dimensions,
    weights_confirmed: Boolean(c.weights_confirmed),
    answer_requests: c.answer_requests || [],
    shared_conditions: c.shared_conditions || [],
    ...(c.cash_plan ? { cash_plan: c.cash_plan } : {}),
    ...(c.experiment ? { experiment: c.experiment } : {}),
    ...(c.survey ? { survey: c.survey } : {}),
    ...(c.sandbox ? { sandbox: c.sandbox } : {}),
    ...(c.router_meta ? { router_meta: c.router_meta } : {}),
    variants: (c.variants || []).filter((v) => v && (Object.keys(v.change || {}).length || v.pending_share != null))
      .map((v) => ({ ...v, confirmed: Object.keys(v.change || {}).length > 0 })),
    sim,
  };
}

// What-if presets: the startup template keeps the leader's two (+ half time);
// generic cards get a "change one number" builder instead (studio.js wires it).
export function variantPresets(card) {
  if (!card || card.template !== 'repeat_attempt') return [];
  const val = (id) => {
    const i = (card.inputs || []).find((x) => x.id === id);
    return i && i.value != null && i.value !== '' ? +i.value : null;
  };
  const zh = card.lang === 'zh';
  const out = [];
  if (!(val('prior_successes') > 0)) out.push({ key: 'small_success', label: zh ? '前面有过一次小成功' : 'Had one small success before', change: { prior_successes: 1 } });
  if (val('savings') > 0) out.push({ key: 'double_savings', label: zh ? '存款多一倍' : 'Twice the savings', change: { savings: val('savings') * 2 } });
  if (val('attempt_months') > 0) out.push({ key: 'half_time', label: zh ? '时间减半' : 'Half the time', change: { attempt_months: Math.max(1, Math.round(val('attempt_months') / 2)) } });
  const have = new Set((card.variants || []).map((v) => v.key));
  return out.filter((v) => !have.has(v.key));
}

// ── formatting ────────────────────────────────────────────────────────────
const CUR_SYM = { USD: '$', CNY: '¥', RMB: '¥', EUR: '€', GBP: '£', HKD: 'HK$', JPY: 'JP¥', SGD: 'S$', AUD: 'A$', CAD: 'C$' };
export function fmtMoney(x, currency = 'USD') {
  if (x == null || !Number.isFinite(+x)) return '—';
  const v = +x;
  const sym = CUR_SYM[String(currency).toUpperCase()];
  const a = Math.abs(v);
  const s = a >= 1e6 ? `${(a / 1e6).toFixed(2).replace(/\.?0+$/, '')}M`
    : a >= 1e4 ? `${Math.round(a / 1e3)}k` : Math.round(a).toLocaleString();
  return `${v < 0 ? '−' : ''}${sym || ''}${s}${sym ? '' : ` ${currency}`}`;
}
export function fmtPct(p) {
  if (p == null || !Number.isFinite(+p)) return '—';
  return `${(+p * 100).toFixed(1)}%`;
}
function fmtMonths(m) {
  if (m == null || !Number.isFinite(+m)) return 'unlimited';
  return `${(+m).toFixed(1).replace(/\.0$/, '')} mo`;
}
function fmtNum(v) {
  const a = Math.abs(+v);
  return a >= 100 ? Math.round(+v).toLocaleString() : String(+(+v).toFixed(a < 10 ? 2 : 1));
}
// Generic parameter value by kind (decision_model PARAM_KINDS). `own` = the
// param's own currency when it is not the run's (an amount stated in HKD).
export function fmtParam(kind, v, cur, own) {
  if (v == null || !Number.isFinite(+v)) return '—';
  if (kind === 'money') return fmtMoney(v, own || cur);
  if (kind === 'fx') return `1 ${own || '?'} = ${+(+v).toPrecision(4)} ${cur}`;
  if (kind === 'prob') return fmtPct(v);
  if (kind === 'ratio') return Math.abs(v) <= 1.5 ? fmtPct(v) : fmtNum(v);
  if (kind === 'months') return fmtMonths(v);
  const durationUnit = {days: 'days', weeks: 'weeks', years: 'yr'}[kind];
  if (durationUnit) return `${fmtNum(v)} ${durationUnit}`;
  if (kind === 'score') return `${(+v).toFixed(1)}/10`;
  return fmtNum(v);
}
function unitLabel(unit, cur) {
  return {
    money: cur, money_per_month: `${cur}/mo`, money_per_year: `${cur}/yr`, months: 'months',
    years: 'years', days: 'days', weeks: 'weeks', ratio: '%', percent: '%', score: '/10', count: '', number: '',
  }[unit] ?? '';
}
// Ratios are edited as percents.
export function inputShown(i) {
  if (i.value == null || i.value === '') return '';
  return i.unit === 'ratio' ? String(+(+i.value * 100).toFixed(4)) : String(i.value);
}
export function inputParsed(i, raw) {
  const v = String(raw).trim();
  if (v === '' || Number.isNaN(+v)) return null;
  return i.unit === 'ratio' ? +v / 100 : +v;
}
function credTag(p) {
  if (p.source_kind === 'user') return '🟢 stated';
  if (p.source_kind === 'web') return '🟢 sourced';
  if (p.kind === 'score') return '🔴 score';
  if (p.source_kind === 'default') return '⚪ default';
  return '🟡 estimate';
}

// Agent turns and a rough wall-clock. Members of a role are played 12 per
// call, ~16 calls at a time; rounds run one after another (~15 s per wave of
// calls), plus ~1.5 min for reading, the model, casting and the report.
export function simEstimate(sim) {
  const a = +sim.agents || 50, r = +sim.rounds || 6, s = +sim.storylines || 3;
  if (+sim.models > SIM_DEFAULT.models) {
    return `≈ ${a * r * s} agent turns · extra model builds may take longer`;
  }
  const calls = (Math.ceil(Math.max(0, a - 9) / 12) + 8) * s;     // ~8 roles, the big ones split
  const perRound = Math.ceil(calls / 16) * 4 + 8;      // measured: 200 agents ≈ 20 s a round
  const secs = r * perRound + 90;
  const lo = Math.max(1, Math.round(secs * 0.8 / 60));
  const hi = Math.max(lo + 1, Math.round(secs * 1.3 / 60));
  return `≈ ${a * r * s} agent turns · about ${lo}–${hi} min`;
}

// ── Decision card (left ask slot, or right Config tab when opts.mode === 'config') ──
export function personalCardHtml(card, NS, esc, optsCfg = {}) {
  const isConfigTab = optsCfg && optsCfg.mode === 'config';
  const c = normalizeCard(card);
  const cur = c.currency || 'USD';
  const blocking = personalBlocking(c);
  const startup = c.template === 'repeat_attempt';
  const opts = c.options;
  const field = (i) => {
    const miss = i.required && (i.value == null || i.value === '');
    const note = i.required ? '' : (i.value == null || i.value === '') ? 'estimated if empty' : '';
    const unit = unitLabel(i.unit, i.currency || cur);
    return `
      <label class="${NS}-pf-field${miss ? ' is-missing' : ''}" data-k="${esc(i.id)}">
        <span>${esc(i.label)}${note ? ` <em>${esc(note)}</em>` : ''}</span>
        <span class="${NS}-pf-in">
          <input type="number" inputmode="decimal" min="0" step="any" data-in="${esc(i.id)}"
            value="${esc(inputShown(i))}" placeholder="${miss ? 'required' : ''}">
          ${unit ? `<i>${esc(unit)}</i>` : ''}
        </span>
      </label>`;
  };
  const dimRow = (d, i) => `
    <div class="${NS}-pf-dim">
      <div><b>${esc(d.label)}</b><small>${esc(d.kind === 'money' ? 'money' : d.kind === 'measure' ? d.unit : '0–10 score')}${d.kind !== 'money'
        ? ` · <button type="button" data-dimdir="${i}" class="${NS}-pf-dir">${d.better === 'lower' ? '↓ lower is better' : '↑ higher is better'}</button>` : ''}</small></div>
      ${c.weights_confirmed && c.dimensions.length > 1 ? `<label><span>weight</span><select data-dimw="${i}">${[1, 2, 3, 4, 5].map((w) => `<option value="${w}"${+d.weight === w ? ' selected' : ''}>${w}</option>`).join('')}</select></label>` : ''}
    </div>`;
  const inputById = Object.fromEntries(c.inputs.map((i) => [i.id, i]));
  const varLabel = (v) => {
    const ch = Object.entries(v.change || {}).map(([k, val]) => {
      const i = inputById[k];
      const shown = i && /^money/.test(i.unit) ? fmtMoney(val, i.currency || cur) : i && i.unit === 'ratio' ? fmtPct(val) : val;
      const duration = i && ['days', 'weeks', 'months', 'years'].includes(i.unit) ? ` ${unitLabel(i.unit, cur)}` : '';
      return `${i ? i.label : k} → ${shown}${duration}`;
    }).join(', ');
    const description = v.pending_share != null
      ? (c.lang === 'zh' ? '建模时确定具体参数' : 'Input to be set during modeling')
      : ch;
    return `<b>${esc(v.label || v.key)}</b><small>${esc(description)}</small>`;
  };
  const presets = variantPresets(c);
  const numeric = c.inputs.filter((i) => i.id !== 'horizon_years');
  const varAdder = !startup && numeric.length ? `
    <div class="${NS}-pf-varadd">
      <select data-varin>${numeric.map((i) => `<option value="${esc(i.id)}">${esc(i.label)}</option>`).join('')}</select>
      <div><span>→</span><input type="number" min="0" step="any" data-varval placeholder="new value">
        <button type="button" data-varadd>+ Add what-if</button></div>
    </div>` : '';
  // Same slider as the economic Config tab — the range is the limit, nothing
  // to type past it.
  const simField = (k, label) => {
    const [lo, hi] = SIM_BOUNDS[k];
    const v = Math.max(lo, Math.min(hi, +c.sim[k] || lo));
    return `
    <label class="${NS}-slider ${NS}-pf-slider">
      <span>${esc(label)} <em>${lo}–${hi}</em></span>
      <input type="range" min="${lo}" max="${hi}" step="${k === 'agents' ? 5 : 1}" data-sim="${k}" value="${v}">
      <b data-simv="${k}">${v}</b>
    </label>`;
  };
  const zh = c.lang === 'zh';
  const activeMode = c.template === 'experiment' ? 'experiment'
    : c.template === 'survey' ? 'survey'
      : c.template === 'sandbox' ? 'sandbox'
        : 'personal';
  const rm = c.router_meta || {};
  const modeDefs = [
    { id: 'personal', label: zh ? '单人决策' : 'Personal' },
    { id: 'experiment', label: zh ? '受控对照' : 'Experiment' },
    { id: 'survey', label: zh ? '受众调研' : 'Survey / WTP' },
    { id: 'sandbox', label: zh ? '多轮博弈沙盘' : 'Sandbox' },
  ];
  const subLabel = activeMode === 'sandbox' && rm.submode
    ? ({ game: zh ? '动态博弈/价格战' : 'Dynamic game', market: zh ? '稀缺撮合/拍卖' : 'Market clearing', network: zh ? '社交网络传播' : 'Network diffusion' }[rm.submode] || rm.submode)
    : '';
  const routerBar = `
    <div class="${NS}-pf-router">
      <div class="${NS}-pf-router-top">
        <span>${zh ? '模拟引擎（已自动识别，可一键切换）' : 'Simulation engine (auto-detected — click to switch)'}</span>
        ${subLabel ? `<em>${esc(subLabel)}</em>` : ''}
      </div>
      <div class="${NS}-pf-router-pills">
        ${modeDefs.map((m) => `<button type="button" class="${NS}-pf-mpill${m.id === activeMode ? ' is-on' : ''}" data-engine-mode="${m.id}">${esc(m.label)}</button>`).join('')}
      </div>
      ${rm.reason ? `<small class="${NS}-pf-router-why">${esc(rm.reason)}</small>` : ''}
    </div>`;

  // Compact read-only summary chips so 90%+ of runs need ZERO form editing or scrolling
  const namedOpts = opts.filter((o) => (o.label || '').trim());
  const missingInputs = c.inputs.filter((i) => i.required && (i.value == null || i.value === ''));
  const missingIds = new Set(missingInputs.map((i) => i.id));
  const filledInputs = c.inputs.filter((i) => i.value != null && i.value !== '');
  const fmtChipVal = (i) => {
    const unit = unitLabel(i.unit, i.currency || cur);
    const raw = inputShown(i);
    if (/^money/.test(i.unit || '')) return fmtMoney(i.value, i.currency || cur) + (i.unit === 'money_per_month' ? '/mo' : i.unit === 'money_per_year' ? '/yr' : '');
    return `${raw}${unit ? ` ${unit}` : ''}`;
  };
  const optHeading = activeMode === 'experiment' ? (zh ? '控制变量' : 'Factors')
    : activeMode === 'survey' ? (zh ? '分层人群' : 'Segments')
      : activeMode === 'sandbox' ? (zh ? '参与主体' : 'Actors')
        : (zh ? '对比方案' : 'Options');
  const summaryHtml = `
    <div class="${NS}-pf-summary">
      ${namedOpts.length ? `
        <div class="${NS}-pf-sum-row">
          <span class="${NS}-pf-sum-k">${esc(optHeading)}</span>
          <div class="${NS}-pf-chips">${namedOpts.map((o) => `<span class="${NS}-pf-chip">${esc(o.label)}</span>`).join('')}</div>
        </div>` : ''}
      ${filledInputs.length ? `
        <div class="${NS}-pf-sum-row">
          <span class="${NS}-pf-sum-k">${zh ? '已提取参数' : 'Auto-filled'}</span>
          <div class="${NS}-pf-chips">
            ${filledInputs.slice(0, 6).map((i) => `<span class="${NS}-pf-chip is-num"><em>${esc(i.label)}</em> <b>${esc(fmtChipVal(i))}</b></span>`).join('')}
            ${filledInputs.length > 6 ? `<span class="${NS}-pf-chip">+${filledInputs.length - 6}</span>` : ''}
          </div>
        </div>` : ''}
      ${c.variants.length ? `
        <div class="${NS}-pf-sum-row">
          <span class="${NS}-pf-sum-k">${zh ? '情景假设' : 'What-ifs'}</span>
          <div class="${NS}-pf-chips">${c.variants.map((v) => `<span class="${NS}-pf-chip">${esc(v.label || v.key)}</span>`).join('')}</div>
        </div>` : ''}
    </div>`;

  // Only surface truly missing required inputs on the first screen
  const needOpts = namedOpts.length < 2;
  const reqBoxHtml = (missingInputs.length || needOpts) ? `
    <div class="${NS}-pf-reqbox">
      <div class="${NS}-pf-sub">${zh ? '只需补充以下缺失项即可开始' : 'Quickly fill what is missing to run'}</div>
      ${needOpts ? `
        <div class="${NS}-pf-opts">
          ${opts.map((o, i) => `
            <div class="${NS}-pf-optrow">
              <input type="text" maxlength="60" data-opt="${i}" value="${esc(o.label || '')}" placeholder="Option ${i + 1}" aria-label="Option ${i + 1}">
            </div>`).join('')}
        </div>` : ''}
      ${missingInputs.length ? `<div class="${NS}-pf-grid">${missingInputs.map(field).join('')}</div>` : ''}
    </div>` : '';

  const advInputs = c.inputs.filter((i) => !missingIds.has(i.id));
  const advCount = namedOpts.length + advInputs.length + c.dimensions.length + c.variants.length;

  const headTitle = isConfigTab
    ? (zh ? '推演配置（Configuration）' : 'Configuration')
    : (zh ? '模拟方案已就绪' : 'Ready to simulate');
  const headDesc = isConfigTab
    ? (zh ? '当前推演的全部方案、参数、情景与模拟规模——修改任意项后可重新运行。'
      : 'Your current decision setup — edit options, numbers, what-ifs or scale, then restore or re-run.')
    : (zh ? '已从你的问题中自动解析引擎与参数，确认无误即可一键开始；如需微调可展开下方高级设置。'
      : 'Auto-configured from your question — run right away, or expand settings below to fine-tune.');
  const scenarioField = isConfigTab ? `
    <div class="${NS}-review-field" style="margin-bottom:.65rem;">
      <span>${zh ? '问题描述' : 'Scenario'}</span>
      <textarea data-pf-scenario class="${NS}-config-scn" rows="2">${esc(optsCfg.scenario || c.summary || '')}</textarea>
    </div>` : '';
  const actionsHtml = isConfigTab ? `
    <div class="${NS}-config-actions" style="margin-top:.85rem;">
      <button type="button" class="${NS}-config-save" id="${NS}-pf-restore"${optsCfg.canRestore === false ? ' disabled' : ''}>↺ ${zh ? '恢复本次配置' : 'Restore Config'}</button>
      <button type="button" class="${NS}-review-run" id="${NS}-pf-run"${blocking.length ? ' disabled' : ''}>${zh ? '修改并重新推演 →' : 'Update & re-run →'}</button>
    </div>` : `
    <div class="${NS}-step-actions">
      <button type="button" class="${NS}-review-run" id="${NS}-pf-run"${blocking.length ? ' disabled' : ''}>${zh ? '开始推演 →' : 'Run simulation →'}</button>
    </div>`;

  return `
    <div class="${NS}-review ${NS}-step1 ${NS}-pf${isConfigTab ? ` ${NS}-config` : ''}">
      <div class="${NS}-review-head">
        <h3>${headTitle}</h3>
        <p>${headDesc}</p>
      </div>
      ${scenarioField}
      ${routerBar}
      ${startup ? `<p class="${NS}-pf-tpl">${zh ? '已匹配专项模型：<b>再创业 vs 接 Offer</b>。' : 'Matched the specialised model for <b>one more attempt vs a job</b>.'}</p>` : ''}
      ${c.thin ? `<p class="${NS}-pf-thin">${zh ? '⚠ 题目提供的个人数字较少，系统将使用行业均值估算并在报告中标注；你也可以在下方高级设置里补充自己的真实数字。'
        : '⚠ Few personal numbers were given, so defaults will be estimated and labelled in the report. Expand settings below to add your own numbers.'}</p>` : ''}
      ${isConfigTab ? '' : summaryHtml}
      ${reqBoxHtml}
      <p class="${NS}-pf-block" id="${NS}-pf-block">${blocking.length ? `${zh ? '仍需补充：' : 'Still needed: '}${esc(blocking.join(', '))}` : ''}</p>
      ${isConfigTab ? '' : actionsHtml}
      <details class="${NS}-pf-adv"${isConfigTab ? ' open' : ''}>
        <summary>${zh ? `⚙ 调整参数与高级设置（已自动填好 ${advCount} 项）` : `⚙ Customize parameters & settings (${advCount} auto-filled)`}</summary>
        <div class="${NS}-pf-adv-body">
          ${!needOpts ? `
            <div class="${NS}-pf-opts">
              <div class="${NS}-pf-sub">${esc(optHeading)}</div>
              ${opts.map((o, i) => `
                <div class="${NS}-pf-optrow">
                  <input type="text" maxlength="60" data-opt="${i}" value="${esc(o.label || '')}" placeholder="Option ${i + 1}" aria-label="Option ${i + 1}">
                  ${!startup && opts.length > 2 ? `<button type="button" data-delopt="${i}" aria-label="Remove">×</button>` : ''}
                </div>`).join('')}
              ${!startup && opts.length < 4 ? `<button type="button" class="${NS}-pf-addopt" data-addopt>+ Add an option</button>` : ''}
            </div>` : ''}
          <div class="${NS}-pf-sub">${zh ? '详细参数' : 'The numbers'}</div>
          ${advInputs.length ? `<div class="${NS}-pf-grid">${advInputs.map(field).join('')}</div>`
            : `<p class="${NS}-pf-none">${zh ? '无额外参数需要手填，未填项将由模型自动估算。' : 'No extra numbers — the run estimates what it needs and labels it.'}</p>`}
          <div class="${NS}-pf-grid">
            ${!startup && activeMode === 'personal' ? `<label class="${NS}-pf-field"><span>Compare over <em>chosen by the model if empty</em></span>
              <span class="${NS}-pf-in">${c.comparison_months && !c.horizon_years
                ? `<input type="number" value="${esc(c.comparison_months)}" readonly><i>months</i>`
                : `<input type="number" min="1" max="30" step="1" data-horizon value="${esc(c.horizon_years == null ? '' : String(c.horizon_years))}"><i>years</i>`}</span></label>` : ''}
            <label class="${NS}-pf-field ${NS}-pf-cur"><span>Currency</span>
              <span class="${NS}-pf-in"><input type="text" maxlength="8" data-cur value="${esc(cur)}"></span></label>
          </div>
          ${(c.shared_conditions || []).length ? `
            <div class="${NS}-pf-sub">${zh ? '按题目确认的条件' : 'Conditions from your question'}</div>
            ${[...new Set(c.shared_conditions.map((condition) => condition.q))].map((q) =>
              `<p class="${NS}-pf-none">${esc(q)}</p>`).join('')}` : ''}
          ${activeMode === 'personal' ? `
            <div class="${NS}-pf-dims">
              <div class="${NS}-pf-sub">What matters</div>
              ${!startup && c.dimensions.length > 1 ? `<label class="${NS}-pf-none"><input type="checkbox" data-use-dim-weights${c.weights_confirmed ? ' checked' : ''}>
                ${zh ? '按我的权重综合比较' : 'Compare using my weights'}</label>` : ''}
              ${c.dimensions.map(dimRow).join('')}
            </div>
            <div class="${NS}-pf-vars">
              <div class="${NS}-pf-sub">What-ifs at the end · same person, one input changed</div>
              ${c.variants.length ? c.variants.map((v, i) => `<div class="${NS}-pf-var">${varLabel(v)}<button type="button" data-delvar="${i}" aria-label="Remove">×</button></div>`).join('')
                : `<p class="${NS}-pf-none">None yet.</p>`}
              ${presets.length ? `<div class="${NS}-pf-presets">${presets.map((v, i) => `<button type="button" data-addvar="${i}">+ ${esc(v.label)}</button>`).join('')}</div>` : ''}
              ${varAdder}
            </div>
            <div class="${NS}-pf-simset">
              <div class="${NS}-pf-sub">Simulation settings</div>
              ${!startup ? simField('models', 'Decision models') : ''}
              ${simField('agents', 'Agents (the person + people around them)')}
              ${simField('rounds', 'Rounds per storyline')}
              ${simField('storylines', 'Storylines (lives played out)')}
              <p class="${NS}-pf-none" data-simest>${esc(simEstimate(c.sim))}</p>
            </div>` : ''}
        </div>
      </details>
      ${isConfigTab ? actionsHtml : ''}
    </div>`;
}

// ── Run panel (right, "Run" tab) ────────────────────────────────────────────
const ASSUMPTION_LABELS = {
  base_success_rate: 'Base success rate per attempt',
  prior_strength: 'Evidence per attempt (κ)',
  success_weight: 'Weight of a small success',
  success_value_median: 'Value of a success (median)',
  success_value_p90: 'Value of a success (90th pct)',
  salary_growth: 'Yearly raise',
  reemploy_salary_factor: 'Re-hire salary factor',
  job_search_months_low: 'Job search, months (low)',
  job_search_months_high: 'Job search, months (high)',
  monthly_burn: 'Monthly living cost (estimated)',
};
function fmtAssumption(k, v, cur) {
  if (v == null) return '—';
  if (k === 'base_success_rate' || k === 'salary_growth' || k === 'reemploy_salary_factor' || k === 'success_weight') return fmtPct(v);
  if (k.startsWith('success_value') || k === 'monthly_burn') return fmtMoney(v, cur);
  if (k.startsWith('job_search')) return fmtMonths(v);
  return String(+v);
}

function personalRunTemplate(P) {
  return P.decision?.template || P.card?.template || P.assumptions?.template;
}

const RECORD_PRESENTATION = {
  survey: {
    name: 'Survey', stages: SURVEY_STAGES, groupLabel: 'All segments', participantLabel: 'Respondents',
    profileDescription: 'Virtual respondents grouped by audience segment. Each answers the survey from their own profile.',
    activityLabel: 'Independent survey responses', activityUnit: 'answer',
    modelDescription: 'The sample is allocated by audience segment. See the Agents tab for the virtual respondent profiles.',
  },
  sandbox: {
    name: 'Sandbox', stages: SANDBOX_STAGES, groupLabel: 'All roles', participantLabel: 'Participants',
    profileDescription: 'Core strategic actors alongside sampled individual network hubs, virtual buyers, and audience cohorts from the simulation.',
    activityLabel: 'Recorded decisions by round', activityUnit: 'move',
    modelDescription: 'See Agents for the strategic actors and simulated population nodes, and Report for the settlement rules.',
  },
  experiment: {
    name: 'Controlled experiment', stages: EXPERIMENT_STAGES, groupLabel: 'All evaluators', participantLabel: 'Evaluators',
    profileDescription: 'Simulated evaluators independently screen their assigned samples. Each card represents one evaluator.',
    activityLabel: 'Independent screening decisions', activityUnit: 'screening',
    modelDescription: 'Samples are assigned to controlled factor combinations. Each evaluator receives a shuffled pool.',
  },
};

function counted(n, unit, plural = `${unit}s`) {
  return `${n.toLocaleString()} ${n === 1 ? unit : plural}`;
}

export function personalRunPresentation(P) {
  const template = personalRunTemplate(P);
  const config = Object.hasOwn(RECORD_PRESENTATION, template) ? RECORD_PRESENTATION[template] : null;
  const D = P.decision || {};
  const G = P.agents || {};
  if (!config) {
    const countLabel = D.fixed_cash_schedule ? 'Cash flow calculation'
      : D.sims_total == null ? 'Personal decision' : counted(D.sims_total, 'simulated life', 'simulated lives');
    return { template, name: 'Personal decision', stages: PERSONAL_STAGES, countLabel };
  }

  const record = P.record || (template === 'sandbox' ? sandboxRecord(P.card?.sandbox, [], [], P.card?.currency, D.kpis) : { participants: [], activity: [] });
  const progress = !G.done && G.total != null ? `${G.round ?? 0} / ${G.total}` : null;
  let total, unit, stats, resultDetail, sandboxTotal;
  switch (template) {
    case 'survey': {
      total = D.overall?.n ?? G.respondents;
      unit = 'synthetic respondent';
      const segments = D.segments?.length ?? P.card?.survey?.segments?.length;
      stats = [[total, 'virtual respondents'], [segments, 'segments'], [D.overall?.llm_ok, 'AI answers'],
        [progress ?? G.calls, 'response batches']];
      if (D.overall?.intent_rate != null) resultDetail = `${fmtPct(D.overall.intent_rate)} positive intent`;
      break;
    }
    case 'sandbox': {
      total = D.kpis?.rounds ?? G.rounds ?? record.rounds;
      unit = 'interactive round';
      const sub = D.submode || P.card?.sandbox?.submode;
      if (sub === 'market') {
        const demandN = D.kpis?.demand_agents ?? P.card?.sandbox?.market_params?.demand_agents;
        const supplyN = D.kpis?.supply_units ?? P.card?.sandbox?.market_params?.supply_units;
        sandboxTotal = demandN;
        stats = [[demandN ?? (record.participants.length || undefined), 'virtual buyers'],
          [supplyN, 'supply units'], [progress ?? total, 'rounds'],
          [D.kpis?.llm_ok_rounds ?? G.aiRounds, 'AI rounds']];
      } else if (sub === 'network') {
        const popN = D.kpis?.population ?? P.card?.sandbox?.network_params?.population;
        const kolN = D.kpis?.kol_count ?? P.card?.sandbox?.network_params?.kol_count;
        sandboxTotal = popN;
        stats = [[popN ?? (record.participants.length || undefined), 'network nodes'],
          [kolN, 'KOL hubs'], [progress ?? total, 'rounds'],
          [D.kpis?.llm_ok_rounds ?? G.aiRounds, 'AI rounds']];
      } else {
        stats = [[record.participants.length || undefined, 'participants'], [progress ?? total, 'rounds'],
          [D.kpis?.llm_ok_rounds ?? G.aiRounds, 'rounds with AI decisions'],
          [record.activity.length || undefined, 'recorded moves']];
      }
      break;
    }
    case 'experiment':
      total = D.totals?.evaluators ?? G.calls;
      unit = 'screening';
      stats = [[progress ?? total, 'screenings'], [D.totals?.subjects, 'samples'],
        [D.totals?.applications, 'applications'], [D.totals?.llm_ok_evaluators, 'AI screenings']];
      if (D.totals?.applications != null) resultDetail = counted(D.totals.applications, 'application');
      break;
  }

  return {
    ...config, template, record, resultDetail,
    participantTotal: template === 'sandbox' ? sandboxTotal : total,
    activityTotal: template === 'sandbox' ? undefined : total,
    activityLabel: template === 'sandbox' && total != null ? counted(total, 'interactive round') : config.activityLabel,
    countLabel: total == null ? config.name : counted(total, unit),
    stats: [...stats, [D.scenarios?.length || record.storylineCount, 'storylines']]
      .filter(([n]) => n != null).map(([n, label]) => ({ n: n.toLocaleString(), label })),
  };
}

function surveyRecord(profiles, answers, results, currency) {
  const byId = new Map();
  // Older bundles may only contain the reported sample. Prefer the saved answer for each ID.
  for (const answer of [...(results.quotes || []), ...(results.sample_logs || []), ...answers]) {
    if (answer.id == null) continue;
    const id = String(answer.id);
    byId.set(id, { ...byId.get(id), ...answer });
  }
  const people = new Map(profiles.filter((profile) => profile.id != null)
    .map((profile) => [String(profile.id), profile]));
  for (const id of byId.keys()) {
    if (!people.has(id)) people.set(id, {});
  }
  const entries = [...people].map(([id, profile]) => {
    const answer = byId.get(id);
    const tags = [answer?.intent == null ? '' : `Intent ${answer.intent}/5`,
      answer?.wtp == null ? '' : `Willing to pay ${fmtMoney(answer.wtp, currency)}`].filter(Boolean);
    const source = answer?.llm_ok === false ? 'Rule-based answer' : '';
    const detail = [...tags, answer?.concern && `Main concern · ${answer.concern}`,
      answer?.appeal && `Main appeal · ${answer.appeal}`, source].filter(Boolean).join(' · ');
    return {
      agent: {
        id: `survey:${id}`,
        name: profile.name || answer?.name || `Respondent #${id}`,
        faction: profile.segment_label || answer?.segment_label || answer?.segment || 'Segment not recorded',
        type: 'Virtual respondent',
        bio: profile.trait || answer?.trait,
        recordProfile: { tags, fields: [['Age band', profile.age_band || answer?.age_band],
          ['Income band', profile.income_band || answer?.income_band]], detailTitle: 'Survey response', quote: answer?.quote, detail },
      },
      answer,
      summary: [...tags, source].filter(Boolean).join(' · '),
    };
  });
  return {
    participants: entries.map(({ agent }) => agent),
    activity: entries.filter(({ answer }) => answer).map(({ agent, answer, summary }) => ({ agent, topic: answer.quote, summary })),
  };
}

const SANDBOX_KOL_ARCHETYPES_ZH = [
  ['消费评测大V', '垂直品类深度测评博主，擅长拆解产品原料与品控细节'],
  ['行业财经评论员', '聚焦消费品牌商业模式与公关应对的专栏作者'],
  ['维权曝光博主', '高互动消费者权益监督账号，对售后与致歉诚意极度敏感'],
  ['热点追踪自媒体', '泛娱乐与社会热点快讯大号，擅长二次剪辑与话题放大'],
  ['生活方式达人', '中产家庭生活与好物分享博主，粉丝粘性高、口碑转化强'],
  ['品质成分党KOL', '专注检测报告与成分科普的技术流博主，观点具强背书力'],
  ['渠道供应链观察员', '熟悉线下经销与电商渠道动态的行业内部观察账号'],
  ['社群团购主理人', '覆盖多个高活跃消费社群的团长型节点，直接影响复购'],
  ['职场与商业观察者', '关注企业治理与危机公关复盘的知乎/公众号长文作者'],
  ['短视频剧情博主', '以情景吐槽见长的泛流量创作者，易触发下沉市场二次裂变'],
];

const SANDBOX_KOL_ARCHETYPES_EN = [
  ['Consumer Reviewer', 'Deep-dive product tester scrutinizing quality and supply-chain claims'],
  ['Industry Columnist', 'Covers brand strategy, crisis playbook execution, and market trust'],
  ['Watchdog Creator', 'High-engagement consumer advocate focused on accountability and remedies'],
  ['Viral News Curator', 'Fast-moving social aggregator driving cross-platform repost waves'],
  ['Lifestyle Creator', 'High-trust everyday creator whose audience responds to peer sentiment'],
  ['Technical Analyst', 'Fact-checks test reports and official statements with high credibility'],
  ['Channel Insider', 'Tracks retail, distributor, and marketplace reactions on the ground'],
  ['Community Organizer', 'Leads high-intent buyer groups where churn spreads rapidly'],
  ['Brand Strategist', 'Dissects corporate apologies and reputation recovery timelines'],
  ['Short-Form Commentator', 'Turns breaking brand news into high-share commentary clips'],
];

const SANDBOX_USER_PERSONAS_ZH = [
  ['高频社交活跃用户', '习惯第一时间转发热点并在评论区表态的活跃节点'],
  ['品牌历史复购老客', '曾多次购买该品牌产品，对官方后续补偿方案高度关注'],
  ['理性核实型读者', '会对比多方信源与官方公告，待事实明朗后再决定立场'],
  ['价格敏感观望客', '更关注竞品替代与性价比，负面舆情易触发转向竞品'],
  ['社群讨论转发者', '常把热门话题转发至微信群/朋友圈，推动圈层二次扩散'],
  ['泛流量围观路人', '受头部 KOL 推送触达，情绪易随主流舆论风向波动'],
];

const SANDBOX_USER_PERSONAS_EN = [
  ['High-Frequency Sharer', 'Quickly amplifies trending posts and shapes comment-section tone'],
  ['Repeat Brand Customer', 'Existing buyer watching official remedies and apology sincerity'],
  ['Fact-Checking Reader', 'Cross-checks official statements before committing to a stance'],
  ['Price-Sensitive Switcher', 'Open to switching to rivals if trust erodes further'],
  ['Private-Group Forwarder', 'Shares viral threads into peer chats, fueling second-wave reach'],
  ['Casual Feed Bystander', 'Exposed via KOL feeds; sentiment tracks prevailing consensus'],
];

const SANDBOX_GAME_COHORTS_ZH = [
  ['价格敏感型客群', '对补贴和券后价高度敏感，哪家到手价低即立刻切换平台', '高弹性 · 占比 ~28%'],
  ['高频刚需通勤/上班族', '工作日稳定下单，看重配送履约时效与基础价格带平衡', '中弹性 · 占比 ~24%'],
  ['平台会员忠诚老客', '已购年卡/省钱包，存在一定迁移门槛，除非价差持续扩大', '低弹性 · 占比 ~18%'],
  ['补贴驱动薅羊毛群体', '仅在大幅补贴期活跃下单，停补后迅速流失回流', '极高弹性 · 占比 ~14%'],
  ['品质与服务优先客群', '关注商家供给质量与售后体验，对小幅涨价容忍度较高', '低弹性 · 占比 ~10%'],
  ['多平台比价摇摆客', '下单前必比价，对每轮调价与限时券动作反应最迅速', '高弹性 · 占比 ~6%'],
];

const SANDBOX_GAME_COHORTS_EN = [
  ['Price-Sensitive Switchers', 'Immediately migrates to whichever competitor offers the lowest net price', 'High elasticity · ~28%'],
  ['High-Frequency Commuters', 'Orders reliably each cycle; balances fulfillment speed with fair pricing', 'Medium elasticity · ~24%'],
  ['Loyalty-Pass Subscribers', 'Anchored by existing memberships unless price gap persists across rounds', 'Low elasticity · ~18%'],
  ['Subsidy-Driven Hunters', 'Spikes order volume during heavy promos and churns once subsidies end', 'Very high elasticity · ~14%'],
  ['Quality-First Customers', 'Prioritizes selection and reliability; tolerates modest price increases', 'Low elasticity · ~10%'],
  ['Multi-App Comparison Shoppers', 'Compares net checkout price every round and reacts fastest to cuts', 'High elasticity · ~6%'],
];

function seededUnit(seed, i) {
  const x = Math.sin((seed + 1) * 12.9898 + (i + 1) * 78.233) * 43758.5453;
  return x - Math.floor(x);
}

function hashSeed(text) {
  let h = 2166136261;
  const s = String(text || 'sandbox');
  for (let i = 0; i < s.length; i += 1) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return Math.abs(h % 99991);
}

function fmtReachCompact(n, zh) {
  if (zh) return n >= 10000 ? `${(n / 10000).toFixed(1)}万粉丝` : `${n.toLocaleString()}粉丝`;
  return n >= 1000 ? `${(n / 1000).toFixed(1)}K reach` : `${n.toLocaleString()} reach`;
}

function hydrateSandboxParticipants(baseParticipants, spec, history, kpis, fallbackCurrency) {
  const list = (baseParticipants || []).map((p) => ({
    ...p,
    is_core: Boolean(p.is_core || p.recordProfile?.is_core || String(p.id || '').startsWith('sandbox:')),
  }));
  const submode = spec?.submode || (kpis?.population != null ? 'network' : kpis?.demand_agents != null ? 'market' : 'game');
  const actorCount = spec?.actors?.length || 0;
  // Already populated by upgraded backend roster → preserve verbatim (just keep is_core flag).
  if (list.length > Math.max(5, actorCount)) return list;

  const currency = spec?.currency || fallbackCurrency || 'CNY';
  const zh = /[\u4e00-\u9fff]/.test(`${spec?.title || ''} ${list.map((p) => `${p.name || ''} ${p.bio || ''}`).join(' ')}`);
  const finalMetrics = (Array.isArray(history) && history.length ? history[history.length - 1]?.metrics : null) || {};
  const seed = hashSeed(`${spec?.title || ''}|${submode}|${kpis?.population || kpis?.demand_agents || list.length}`);

  const pop = Number(kpis?.population ?? spec?.network_params?.population ?? 0);
  const kols = Number(kpis?.kol_count ?? spec?.network_params?.kol_count ?? 0);
  const initExp = Number(spec?.network_params?.initial_exposed ?? Math.round(pop * 0.03));
  const demandN = Number(kpis?.demand_agents ?? spec?.market_params?.demand_agents ?? 0);
  const supplyN = Number(kpis?.supply_units ?? spec?.market_params?.supply_units ?? 0);
  const basePrice = Number(spec?.market_params?.base_price ?? kpis?.final_clearing_price ?? 100);
  const finalClear = Number(finalMetrics.clearing_price ?? kpis?.final_clearing_price ?? basePrice);

  const coreGroup = submode === 'game'
    ? (zh ? '核心博弈方' : 'Strategic Competitors')
    : (zh ? '核心策略阵营' : 'Strategic Factions');

  const out = list.map((p, idx) => {
    const existingTags = p.recordProfile?.tags?.length ? p.recordProfile.tags : [];
    let extraTags = existingTags;
    if (!extraTags.length) {
      if (submode === 'network') {
        const scope = idx === 0 ? (zh ? '官方应对中枢' : 'Official response hub')
          : idx === 1 && kols > 0 ? (zh ? `代表 ${kols} 个核心 KOL` : `Represents ${kols} KOL hubs`)
            : pop > 0 ? (zh ? `覆盖 ${pop.toLocaleString()} 人网络` : `Covers ${pop.toLocaleString()} nodes`)
              : (zh ? '决策阵营' : 'Faction');
        extraTags = [scope, zh ? 'AI 实时决策' : 'Live AI actor'];
      } else if (submode === 'market') {
        const isSupply = /(供给|卖方|开发商|平台|调度|主办|房东|运营商|supply|seller|platform|operator|host)/i.test(`${p.name || ''} ${p.bio || ''}`);
        const scope = isSupply && supplyN > 0 ? (zh ? `供给池 ${supplyN.toLocaleString()} 单位` : `Supply ${supplyN.toLocaleString()} units`)
          : demandN > 0 ? (zh ? `需求池 ${demandN.toLocaleString()} 买家` : `Demand ${demandN.toLocaleString()} buyers`)
            : (zh ? '市场主体' : 'Market actor');
        extraTags = [scope, zh ? 'AI 实时决策' : 'Live AI actor'];
      }
    }
    const cleanType = (!p.type || /Sandbox participant/i.test(p.type))
      ? (submode === 'game' ? (zh ? '战略竞争方' : 'Strategic Competitor') : (zh ? '核心决策方' : 'Strategic Actor'))
      : p.type;
    return {
      ...p,
      is_core: true,
      type: cleanType,
      faction: p.faction || coreGroup,
      recordProfile: {
        ...(p.recordProfile || {}),
        is_core: true,
        tags: extraTags,
        bioTitle: p.recordProfile?.bioTitle || (zh ? '场景策略角色' : 'Scenario role'),
      },
    };
  });

  if (submode === 'network' && (kols > 0 || pop > 0)) {
    const finalSent = Number(finalMetrics.sentiment ?? kpis?.final_sentiment ?? spec?.network_params?.initial_sentiment ?? -0.2);
    const finalReach = Number(finalMetrics.reach_rate ?? kpis?.final_reach_rate ?? 0.75);
    const kolPool = zh ? SANDBOX_KOL_ARCHETYPES_ZH : SANDBOX_KOL_ARCHETYPES_EN;
    const kolGroup = zh ? '核心 KOL 节点' : 'Core KOL Hubs';
    const shownKols = Math.min(kols, 30);
    for (let i = 1; i <= shownKols; i += 1) {
      const [archName, archDesc] = kolPool[(i - 1) % kolPool.length];
      const u1 = seededUnit(seed, i * 3);
      const u2 = seededUnit(seed, i * 7 + 11);
      const baseFans = Math.max(5000, Math.round((380000 / (i ** 0.62)) * Math.max(0.4, Math.min(2.5, (pop || 1000) / 1000)) * (0.85 + 0.33 * u1)));
      const reachLbl = fmtReachCompact(baseFans, zh);
      const tierLbl = i <= Math.max(3, Math.floor(kols / 5))
        ? (zh ? '头部枢纽' : 'Top Hub')
        : i <= Math.max(8, Math.floor((kols * 3) / 5))
          ? (zh ? '腰部放大节点' : 'Mid-Tier Amplifier')
          : (zh ? '垂类意见节点' : 'Niche Voice');
      let stance;
      if (finalSent < -0.15) {
        stance = u2 < 0.55 ? (zh ? '质疑转发' : 'Critical amplification')
          : u2 < 0.85 ? (zh ? '要求官方整改' : 'Demanding remedy') : (zh ? '理性观望' : 'Cautious watch');
      } else if (finalSent < 0.1) {
        stance = u2 < 0.5 ? (zh ? '审慎评估' : 'Cautious review')
          : u2 < 0.8 ? (zh ? '追问细节' : 'Probing details') : (zh ? '认可诚意' : 'Accepting apology');
      } else {
        stance = u2 < 0.6 ? (zh ? '正向背书' : 'Positive endorsement')
          : u2 < 0.88 ? (zh ? '二次口碑扩散' : 'Organic boost') : (zh ? '理性点评' : 'Balanced take');
      }
      const num = String(i).padStart(2, '0');
      out.push({
        id: `kol:${i}`,
        name: `${archName} #${num}`,
        type: zh ? '核心 KOL' : 'KOL Hub',
        faction: kolGroup,
        bio: zh ? `${archDesc}（${tierLbl}，影响半径约 ${reachLbl}）。` : `${archDesc} (${tierLbl}, ~${reachLbl}).`,
        recordProfile: {
          fields: [
            [zh ? '枢纽层级' : 'Hub tier', tierLbl],
            [zh ? '估算触达半径' : 'Estimated reach', reachLbl],
            [zh ? '末轮舆论倾向' : 'Final stance', stance],
          ],
          tags: [tierLbl, reachLbl, stance],
          bioTitle: zh ? '核心 KOL 节点画像' : 'KOL hub profile',
        },
      });
    }
    const sampleUsers = Math.min(Math.max(0, pop - shownKols), Math.max(0, 1000 - shownKols));
    const userPool = zh ? SANDBOX_USER_PERSONAS_ZH : SANDBOX_USER_PERSONAS_EN;
    const seedSample = Math.min(sampleUsers, Math.max(3, Math.round(sampleUsers * Math.min(0.3, Math.max(0.05, initExp / Math.max(1, pop))))));
    const reachedSample = Math.min(sampleUsers, Math.max(seedSample, Math.round(sampleUsers * Math.max(0.25, Math.min(0.95, finalReach)))));
    for (let i = 1; i <= sampleUsers; i += 1) {
      const [pname, pdesc] = userPool[(i - 1) % userPool.length];
      let waveGroup, waveTag;
      if (i <= seedSample) {
        waveGroup = zh ? '首批触达节点' : 'Seed Exposed';
        waveTag = zh ? '第 1 波触达' : 'Wave 1 · Seed';
      } else if (i <= reachedSample) {
        waveGroup = zh ? '二次扩散受众' : 'Secondary Reach';
        waveTag = zh ? 'KOL 联动触达' : 'KOL-driven reach';
      } else {
        waveGroup = zh ? '潜伏观望节点' : 'Unexposed / Quiet';
        waveTag = zh ? '未触达/静默' : 'Quiet / Unexposed';
      }
      const num = String(i).padStart(3, '0');
      out.push({
        id: `node:${i}`,
        name: `${pname} #${num}`,
        type: zh ? '网络节点' : 'Network Node',
        faction: waveGroup,
        bio: zh ? `${pdesc}；在 ${pop.toLocaleString()} 人社交网络中属于「${waveGroup}」。`
          : `${pdesc}; classified under ${waveGroup} in the ${pop.toLocaleString()}-node graph.`,
        recordProfile: {
          fields: [
            [zh ? '传播波次' : 'Diffusion wave', waveGroup],
            [zh ? '触达标签' : 'Exposure state', waveTag],
          ],
          tags: [waveTag, pname],
          bioTitle: zh ? '社交网络受众节点' : 'Network audience node',
        },
      });
    }
  } else if (submode === 'market' && demandN > 0) {
    const shown = Math.min(demandN, 1000);
    for (let i = 1; i <= shown; i += 1) {
      const urg = seededUnit(seed, i * 5) < 0.30;
      const uWtp = seededUnit(seed, i * 11 + 3);
      const wtp = Math.round(basePrice * (urg ? 1.15 + 0.60 * uWtp : 0.60 + 0.60 * uWtp) * 100) / 100;
      const matched = finalClear > 0 && wtp >= finalClear;
      const tier = urg ? (zh ? '高紧迫度买家' : 'High-urgency bidder') : (zh ? '价格敏感买家' : 'Price-sensitive bidder');
      const statusTag = matched ? (zh ? '已出清成交' : 'Cleared / Matched') : (zh ? '高于预算观望' : 'Priced out / Waiting');
      const wtpS = fmtMoney(wtp, currency);
      const num = String(i).padStart(3, '0');
      out.push({
        id: `buyer:${i}`,
        name: zh ? `${urg ? '高急迫买家' : '理性竞价买家'} #${num}` : `${urg ? 'Urgent' : 'Value'} Bidder #${num}`,
        type: zh ? '虚拟买家' : 'Virtual Bidder',
        faction: tier,
        bio: zh ? `${tier}，最高心理保留价 ${wtpS}；面对末轮出清价 ${fmtMoney(finalClear, currency)} 处于「${statusTag}」状态。`
          : `${tier} with reservation price ${wtpS}; ${statusTag.toLowerCase()} at final clearing price ${fmtMoney(finalClear, currency)}.`,
        recordProfile: {
          fields: [
            [zh ? '心理保留价 (WTP)' : 'Reservation price', wtpS],
            [zh ? '买家梯队' : 'Bidder tier', tier],
            [zh ? '末轮撮合状态' : 'Final status', statusTag],
          ],
          tags: [zh ? `保留价 ${wtpS}` : `WTP ${wtpS}`, statusTag],
          bioTitle: zh ? '虚拟买家画像' : 'Bidder profile',
        },
      });
    }
  } else if (submode === 'game') {
    const cohorts = zh ? SANDBOX_GAME_COHORTS_ZH : SANDBOX_GAME_COHORTS_EN;
    const cohortGroup = zh ? '市场消费分层' : 'Demand Cohorts';
    cohorts.forEach(([cname, cbio, celast], idx) => {
      out.push({
        id: `cohort:${idx + 1}`,
        name: cname,
        type: zh ? '消费客群' : 'Demand Cohort',
        faction: cohortGroup,
        bio: cbio,
        recordProfile: {
          fields: [[zh ? '价格弹性与占比' : 'Elasticity & weight', celast]],
          tags: [celast, zh ? '需求响应层' : 'Demand response'],
          bioTitle: zh ? '消费分层画像' : 'Demand cohort',
        },
      });
    });
  }
  return out;
}

function sandboxRecord(spec, roster, history, fallbackCurrency, kpis = null) {
  const currency = spec?.currency || fallbackCurrency;
  const submode = spec?.submode;
  const base = (roster?.length > (spec?.actors?.length || 0) ? roster : (spec?.actors?.length ? spec.actors : roster)).map((actor) => {
    const fields = submode === 'game' ? [
      ['Starting price', actor.initial_price == null ? '' : fmtMoney(actor.initial_price, currency)],
      ['Initial share', actor.initial_share == null ? '' : fmtPct(actor.initial_share)],
      ['Cash reserve', actor.cash_reserve == null ? '' : fmtMoney(actor.cash_reserve, currency)],
    ].filter(([, value]) => value) : (actor.record_profile?.fields || []);
    const rawId = String(actor.id || '');
    const id = rawId.includes(':') ? rawId : `sandbox:${rawId}`;
    return {
      id,
      name: actor.name,
      type: actor.type || 'Sandbox participant',
      faction: actor.group || '',
      bio: actor.role,
      is_core: Boolean(actor.record_profile?.is_core || id.startsWith('sandbox:')),
      recordProfile: actor.record_profile || { fields, tags: fields.map(([label, value]) => `${label} ${value}`), bioTitle: 'Scenario role' },
    };
  });
  const participants = hydrateSandboxParticipants(base, spec, history, kpis, currency);
  const byId = new Map(participants.map((actor) => [actor.id, actor]));
  const rounds = history.filter((entry) => entry.round > 0);
  const activity = rounds.flatMap((entry) => (entry.moves || []).map((move) => ({
    agent: byId.get(`sandbox:${move.id}`) || { name: move.name || String(move.id) },
    topic: move.rationale, summary: sandboxMoveSummary(move, entry.metrics?.[move.id] || {}, submode, currency),
    group: `Round ${entry.round}`,
  })));
  return { participants, activity, rounds: rounds.length || undefined };
}

function sandboxMoveSummary(move, metrics, submode, currency) {
  return [
    move.action && `Action: ${String(move.action).replaceAll('_', ' ')}`,
    move.price != null && `${submode === 'market' ? 'Clearing price' : 'Price'} ${fmtMoney(move.price, currency)}`,
    move.subsidy != null && `Subsidy ${fmtMoney(move.subsidy, currency)}`,
    metrics.share != null && `Market share ${fmtPct(metrics.share)}`,
    metrics.cum_profit != null && `Cumulative profit ${fmtMoney(metrics.cum_profit, currency)}`,
    move.sentiment != null && `Sentiment ${Number(move.sentiment).toFixed(2)}`,
  ].filter(Boolean).join(' · ');
}

function experimentRecord(plan, record, spec) {
  const evaluations = new Map((record?.decisions || []).map((d) => [String(d.evaluator_id), d]));
  const evaluators = new Map((plan?.evaluators || []).map((e) => [String(e.id), e]));
  const samples = new Map((plan?.subjects || []).map((s) => [String(s.id), s.name]));
  for (const agent of record?.roster || []) {
    const id = String(agent.id).replace(/^hr_/, '');
    if (!evaluators.has(id)) evaluators.set(id, { company: agent.name, persona: agent.role });
  }
  for (const id of evaluations.keys()) {
    if (!evaluators.has(id)) evaluators.set(id, {});
  }
  const entries = [...evaluators].map(([id, evaluator]) => {
    const decision = evaluations.get(id);
    const fields = [['Assigned applications', decision?.pool_size ?? evaluator.applicant_ids?.length]];
    const picks = [[spec?.stage1_label || 'Stage 1 picks', decision?.stage1]];
    if (spec?.stage2_quota > 0 || decision?.stage2?.length) picks.push([spec?.stage2_label || 'Stage 2 picks', decision?.stage2]);
    const tags = picks.filter(([, ids]) => ids != null).map(([label, ids]) => `${label} ${ids.length}`);
    const source = decision?.llm_ok === false ? 'Includes rule-based selections' : '';
    const detail = [...picks.filter(([, ids]) => ids?.length).map(([label, ids]) =>
      `${label} · ${ids.map((id) => samples.get(String(id)) || `#${id}`).join(', ')}`), source].filter(Boolean).join('\n');
    return {
      agent: { id: `experiment:${id}`, name: evaluator.company || decision?.company || `Evaluator #${id}`,
        type: 'Evaluator', bio: evaluator.persona || decision?.persona,
        recordProfile: { fields, tags, bioTitle: 'Evaluator profile', detailTitle: 'Screening decision', quote: decision?.reason, detail } },
      decision, summary: [...tags, source].filter(Boolean).join(' · '),
    };
  });
  return {
    participants: entries.map(({ agent }) => agent),
    activity: entries.filter(({ decision }) => decision).map(({ agent, decision, summary }) =>
      ({ agent, topic: decision.reason, summary })),
  };
}

function scenarioDiscussion(record, agentRun, template, submode, currency) {
  const people = new Map(record.participants.map((agent) => [agent.id, agent]));
  const stories = new Map((agentRun.storylines || []).map((s) => [s.key, s]));
  const order = new Map([...stories.keys()].map((key, index) => [key, index]));
  const actions = agentRun.actions || [];
  const history = { baseline: agentRun.history, ...agentRun.scenario_histories };
  const summaries = new Map();
  for (const [scenario, steps] of Object.entries(history)) {
    for (const step of steps || []) {
      for (const move of step.moves || []) {
        summaries.set(`${scenario}:${step.round}:${move.id}`,
          sandboxMoveSummary(move, step.metrics?.[move.id] || {}, submode, currency));
      }
    }
  }
  const posts = new Map();
  for (const action of actions) {
    const story = stories.get(action.scenario_id);
    const agent = people.get(action.agent_id);
    if (action.action_type !== 'CREATE_POST' || !story || !agent) continue;
    const detail = summaries.get(`${action.scenario_id}:${action.round_num}:${action.reference?.actor_id}`) || action.summary;
    const source = action.source === 'rule' ? 'Includes rule-based output'
      : action.source === 'scenario' ? 'Scenario setting' : '';
    const includeRound = !['survey', 'experiment'].includes(template);
    posts.set(action.id, {
      agent, topic: action.action_args?.content, recordedReplies: [],
      group: includeRound ? `${story.label} · Round ${action.round_num}` : story.label,
      scenarioOrder: order.get(action.scenario_id), round: action.round_num,
      summary: [detail, source].filter(Boolean).join(' · '),
    });
  }
  for (const action of actions) {
    const post = posts.get(action.reply_to);
    const agent = people.get(action.agent_id);
    if (action.action_type !== 'CREATE_COMMENT' || !post || !agent) continue;
    post.recordedReplies.push({
      agent, content: action.action_args?.content,
      context: action.source === 'ai_debrief' ? 'Debrief' : `Round ${action.round_num}`,
    });
  }
  return [...posts.values()].sort((a, b) => a.scenarioOrder - b.scenarioOrder || a.round - b.round);
}

function scenarioResultsHtml(decision, currency, NS, esc) {
  if (!decision?.scenarios?.length) return '';
  const fmt = (value, unit) => unit === 'money' ? fmtMoney(value, currency)
    : unit === 'ratio' ? fmtPct(value)
      : unit === 'pp' ? `${value >= 0 ? '+' : ''}${(value * 100).toFixed(1)} pp`
        : value.toLocaleString();
  const repetition = decision.repetitions;
  const label = repetition ? {
    per_scenario: `${repetition.count} settlement replays per scenario`,
    paired_panels: `${repetition.count} paired panel resamples`,
    assignment_runs: `${repetition.count} independent assignment runs`,
  }[repetition.unit] : '';
  return `
    <div class="${NS}-pr-scenarios">
      <h5>Scenario results</h5>
      ${label ? `<p><b>${esc(label)}</b> · ${esc(repetition.method || '')}</p>` : ''}
      ${repetition?.coverage ? `<p class="${NS}-pr-note">Complete AI screenings · ${esc(repetition.coverage.map(r => `${r.ai}/${r.screenings}`).join(' · '))}</p>` : ''}
      ${decision.scenarios.map(s => `
        <details${decision.scenarios.length <= 4 ? ' open' : ''}>
          <summary>${esc(s.label)}</summary>
          <div class="${NS}-pr-kv">${s.metrics.map(m => {
            const lines = [fmt(m.value, m.unit)];
            if (m.range) lines.push(`P10–P90 ${fmt(m.range.p10, m.unit)}–${fmt(m.range.p90, m.unit)}`);
            if (m.reruns?.length) lines.push(`Reruns ${m.reruns.map(v => fmt(v, m.unit)).join(' · ')}`);
            return `<div><span>${esc(m.label)}</span><b>${esc(lines.join(' · '))}</b></div>`;
          }).join('')}</div>
        </details>`).join('')}
    </div>`;
}

// P = { card, world, assumptions, agents, decision, report } — each filled by
// its timeline event (or by the restored bundle).
export function personalRunHtml(P, stageIdx, phase, NS, esc) {
  const st = (i) => (phase === 'report' || stageIdx > i ? 'done' : stageIdx === i ? 'active' : 'pending');
  const card = P.card ? normalizeCard(P.card) : null;
  const cur = (card && card.currency) || 'USD';
  const view = personalRunPresentation(P);
  const startup = view.template === 'repeat_attempt';
  const survey = view.template === 'survey';
  const step = (i, title, body) => `
    <section class="${NS}-pr-step is-${st(i)}">
      <header><span class="${NS}-pr-dot"></span><h4>${esc(title)}</h4>
        ${st(i) === 'active' ? `<span class="${NS}-spin" aria-hidden="true"></span>` : ''}</header>
      ${body ? `<div class="${NS}-pr-body">${body}</div>` : ''}
    </section>`;

  let dec0 = '';
  if (card) {
    const opts = survey ? '' : card.options.filter((o) => o.label).map((o) => `<span class="${NS}-pr-chip k-organization">${esc(o.label)}</span>`).join(view.record ? '' : `<span class="${NS}-pr-vs">vs</span>`);
    const rows = card.inputs.filter((i) => i.value != null && i.value !== '').map((i) => `<div><span>${esc(i.label)}</span><b>${esc(/^money/.test(i.unit) ? fmtMoney(i.value, i.currency || cur) : i.unit === 'ratio' ? fmtPct(i.value) : `${i.value}${unitLabel(i.unit, cur) && !/^money/.test(i.unit) ? ` ${unitLabel(i.unit, cur)}` : ''}`)}</b></div>`).join('');
    const est = card.inputs.filter((i) => i.value == null || i.value === '').map((i) => i.label);
    dec0 = `${survey ? '' : `<div class="${NS}-pr-chips">${opts}</div>`}
      ${rows ? `<div class="${NS}-pr-kv">${rows}</div>` : ''}
      ${est.length ? `<p class="${NS}-pr-note">Not given — the model estimates: ${esc(est.join(', '))}.</p>` : ''}
      ${view.record ? '' : `<p class="${NS}-pr-note">Judged on: ${esc(card.dimensions.map((d) => `${d.label} (×${d.weight}${d.better === 'lower' ? ', lower is better' : ''})`).join(' · '))}</p>`}`;
  }

  let world = '';
  if (P.world) {
    const nodes = (P.world.nodes || []).filter((n) => n.kind !== 'self');
    world = `${P.world.summary ? `<p>${esc(P.world.summary)}</p>` : ''}
      <div class="${NS}-pr-chips">${nodes.map((n) => `<span class="${NS}-pr-chip k-${esc(n.kind || '')}">${esc(n.name)}</span>`).join('')}</div>
      ${P.world.fallback ? `<p class="${NS}-pr-note">The model did not return a usable world; a generic one was used.</p>` : ''}`;
  }

  let assm = '';
  const A = P.assumptions;
  if (view.record && A) {
    assm = `<p>${esc(view.modelDescription)}</p>`;
  } else if (A && A.params) {
    const rows = Object.entries(A.params).map(([k, v]) => {
      const label = startup ? (ASSUMPTION_LABELS[k] || k) : (v.label || k);
      const f = (x) => (startup ? fmtAssumption(k, x, cur) : fmtParam(v.kind, x, cur, v.currency));
      const val = v.agent_adjusted && v.before != null ? `${f(v.before)} → ${f(v.value)}` : f(v.value);
      return `<tr><td>${esc(label)}</td><td>${esc(val)}</td><td class="${NS}-pr-src">${esc(startup
        ? (v.source_kind === 'web' ? '🟢 sourced' : v.source_kind === 'default' ? '⚪ default' : '🟡 estimate') : credTag(v))}</td></tr>`;
    }).join('');
    assm = `${!startup && A.events ? `<p>${esc(`${Object.keys(A.params).length} parameters · ${A.events.length} uncertain events · ${A.horizon_months} months ahead${A.models > 1 ? ` · main of ${A.models} independent models` : ''}`)}</p>` : ''}
      <table class="${NS}-pr-tbl"><tbody>${rows}</tbody></table>
      ${A.sources ? '' : `<p class="${NS}-pr-note">No web sources this run — 🟡 values are model estimates.</p>`}`;
  }

  let ag = '';
  const G = P.agents || {};
  if (view.record) {
    if (view.stats.length) {
      ag = `<div class="${NS}-pr-kpis">${view.stats.map(({ n, label }) =>
        `<div><b>${esc(n)}</b><span>${esc(label)}</span></div>`).join('')}</div>`;
    }
  } else if (G.total || G.done) {
    const head = `<div class="${NS}-pr-kpis">
        <div><b>${esc(String(G.agents || G.spawned || '—'))}</b><span>agents</span></div>
        <div><b>${esc(G.done ? String(G.rounds || G.total || '—') : `${G.round || 0} / ${G.total || '—'}`)}</b><span>${G.done ? 'rounds' : 'round'}</span></div>
        <div><b>${esc(String(G.storylines || '—'))}</b><span>storylines</span></div>
      </div>`;
    let cal = '';
    if (G.done) {
      const rows = Object.entries(G.calibration || {})
        .filter(([, c]) => Math.abs(c.after - c.before) > 1e-9)
        .sort((a, b) => Math.abs(b[1].after - b[1].before) / Math.max(1e-9, b[1].high - b[1].low)
          - Math.abs(a[1].after - a[1].before) / Math.max(1e-9, a[1].high - a[1].low))
        .map(([k, c]) => {
          const p = (A && A.params && A.params[k]) || {};
          const f = (x) => (startup ? fmtAssumption(k, x, cur) : fmtParam(p.kind, x, cur, p.currency));
          // a move too small to show at display precision is not shown at all
          return f(c.before) === f(c.after) ? ''
            : `<tr><td>${esc(c.label || k)}</td><td>${esc(`${f(c.before)} → ${f(c.after)}`)}</td></tr>`;
        }).filter(Boolean).slice(0, 6).join('');
      cal = rows ? `<p class="${NS}-pr-note">How their choices moved the assumptions (always inside the plausible range):</p>
          <table class="${NS}-pr-tbl"><tbody>${rows}</tbody></table>`
        : `<p class="${NS}-pr-note">The agents' choices balanced out — no assumption moved noticeably.</p>`;
      if (G.exploration) {
        const checks = (G.verification || []).map((item) => `<li>${esc(item.check)}</li>`).join('');
        cal = checks ? `<p class="${NS}-pr-note">Conditions to verify:</p><ul>${checks}</ul>`
          : `<p class="${NS}-pr-note">Role-play complete. See the storylines in the Discussion tab.</p>`;
      }
      if (G.failed && G.calls && G.failed / G.calls > 0.2) cal += `<p class="${NS}-pr-note">⚠ ${G.failed} of ${G.calls} agent turns returned nothing usable.</p>`;
    }
    ag = `${head}${cal}<p class="${NS}-pr-note">Who they are: <b>Agents</b> tab · what they said and did: <b>Discussion</b> tab.</p>`;
  }

  let dec = '';
  const D = P.decision;
  if (D && D.template === 'experiment') {
    const t = D.totals || {};
    dec = `<div class="${NS}-pr-kpis">
        <div><b>${esc((t.subjects || 0).toLocaleString())}</b><span>subjects (${esc(String(t.cells || 0))} cells)</span></div>
        <div><b>${esc((t.applications || 0).toLocaleString())}</b><span>shuffled applications</span></div>
        <div><b>${esc((t.stage1 || 0).toLocaleString())}${t.stage2 ? ` / ${esc((t.stage2 || 0).toLocaleString())}` : ''}</b><span>stage-1${t.stage2 ? ' / stage-2' : ''} picks</span></div>
      </div>
      <p class="${NS}-pr-note">Full factor breakdowns and cross-cell tables are in the <b>Report</b> tab.</p>`;
  } else if (D && D.template === 'survey') {
    const ov = D.overall || {};
    const optP = D.optimal_price;
    const scur = D.currency || cur;
    dec = `<div class="${NS}-pr-kpis">
        <div><b>${esc((ov.n || 0).toLocaleString())}</b><span>synthetic respondents</span></div>
        <div><b>${esc(fmtPct(ov.intent_rate))}</b><span>positive intent (4–5/5)</span></div>
        <div><b>${esc(optP ? fmtMoney(optP.price, scur) : (ov.median_wtp != null ? fmtMoney(ov.median_wtp, scur) : `${(ov.mean_score || 0).toFixed(2)}/5`))}</b><span>${optP ? 'revenue-optimal price' : (ov.median_wtp != null ? 'median WTP' : 'mean score')}</span></div>
      </div>
      <p class="${NS}-pr-note">Segment breakdowns, elasticity curve and verbatim quotes are in the <b>Report</b> tab.</p>`;
  } else if (D && D.template === 'sandbox') {
    const k = D.kpis || {};
    const scur = D.currency || cur;
    let kpiHtml = '';
    if (D.submode === 'game') {
      kpiHtml = `<div><b>${esc(k.leader || '—')}</b><span>leading actor</span></div>
        <div><b>${esc(fmtPct(k.leader_share))}</b><span>final share</span></div>
        <div><b>${esc(String(k.rounds || 0))}</b><span>interactive rounds</span></div>`;
    } else if (D.submode === 'market') {
      kpiHtml = `<div><b>${esc(fmtMoney(k.final_clearing_price, scur))}</b><span>final clearing price</span></div>
        <div><b>${esc(fmtPct(k.avg_fill_rate))}</b><span>avg fill rate</span></div>
        <div><b>${esc(String(k.rounds || 0))}</b><span>clearing rounds</span></div>`;
    } else {
      kpiHtml = `<div><b>${esc(fmtPct(k.final_reach_rate))}</b><span>cumulative reach</span></div>
        <div><b>${esc(k.final_sentiment != null ? `${k.final_sentiment >= 0 ? '+' : ''}${Number(k.final_sentiment).toFixed(2)}` : '—')}</b><span>final sentiment</span></div>
        <div><b>${esc(String(k.rounds || 0))}</b><span>diffusion rounds</span></div>`;
    }
    dec = `<div class="${NS}-pr-kpis">${kpiHtml}</div>
      <p class="${NS}-pr-note">See <b>Discussion</b> for recorded decisions and <b>Report</b> for the round-by-round results.</p>`;
  } else if (D && D.template === 'generic') {
    const lbl = Object.fromEntries((D.options || []).map((o) => [o.id, o.label]));
    const bars = (D.options || []).map((o) => `<div class="${NS}-pr-opt${o.id === D.best ? ' is-best' : ''}">
        <span>${esc(o.label)}</span><i style="width:${(((D.p_best || {})[o.id] || 0) * 100).toFixed(1)}%"></i><b>${esc(fmtPct((D.p_best || {})[o.id]))}</b></div>`).join('');
    const pb = D.p_best || {};
    const most = Object.keys(pb).sort((a, b) => pb[b] - pb[a])[0];
    const E = D.ensemble;
    const verdict = (most && most !== D.best
      ? `<b>${esc(lbl[D.best] || '')}</b> has the highest average score. <b>${esc(lbl[most] || '')}</b> leads most often.`
      : `<b>${esc(lbl[D.best] || '')}</b> has the highest average score${E && E.stable ? ` — all ${E.n} models agree` : ''}.`)
      + (E && !E.stable ? ' The leading option varies across models.' : '');
    const nLives = (D.sims_total || 10000).toLocaleString();
    dec = `<p>Best overall in each share of the ${esc(nLives)} lives${E ? ` (${E.n} models pooled)` : ''}:</p>${bars}
      <p>${verdict}</p>
      ${(D.variants || []).length ? `<div class="${NS}-pr-kv">${D.variants.map((v) => `<div><span>${esc(v.label || v.key)}</span><b>${esc(lbl[v.best] || '')}</b></div>`).join('')}</div>` : ''}`;
    const compare = D.comparison;
    const ending = D.cash_overview?.cash_end?.values;
    const missed = D.cash_overview?.cash_first_missed?.values;
    const gaps = D.cash_overview?.cash_first_gap?.values;
    if (compare?.mode === 'unverified') {
      dec = '<p>The confirmed conditions could not be applied. See the report for details.</p>';
    } else if (compare?.criteria?.length) {
      const number = (n) => n.toLocaleString(undefined, { maximumFractionDigits: 2 });
      dec = compare.criteria.map(({ dimension: d, values, leaders, exact, status }) => {
        if (status === 'inconsistent') return `<p><b>${esc(d.label)}</b> · Models disagree on the fixed calculation.</p>`;
        const value = (n) => d.kind === 'money' || d.unit === 'money' ? fmtMoney(n, cur)
          : [number(n), d.kind === 'score' ? '/10' : d.unit === 'number' ? '' : d.unit].filter(Boolean).join(' ');
        return `<p><b>${esc(d.label)}</b>${exact ? '' : ' (simulated average)'}</p><div class="${NS}-pr-kv">
          ${Object.entries(values).map(([o, n]) => `<div><span>${esc(lbl[o])}</span><b>${esc(value(n))}${leaders.includes(o) ? ' · leads' : ''}</b></div>`).join('')}</div>`;
      }).join('');
    } else if (ending && Object.keys(ending).length) {
      const month = D.cash_overview.cash_end.month;
      dec = `<p>Cash at month ${esc(month)}</p><div class="${NS}-pr-kv">${Object.entries(ending).map(([o, s]) => {
        const t = missed?.[o], gap = gaps?.[o];
        return `<div><span>${esc(lbl[o])}</span><b>${s.exact ? '' : 'median '}${esc(fmtMoney(s.p50, cur))}</b></div>
          ${t?.p50 != null && gap?.p50 != null ? `<div><span>First shortfall${t.share === 1 ? '' : ` (${esc(fmtPct(t.share))} of lives)`}</span>
            <b>${t.exact && gap.exact ? '' : 'median '}${esc(fmtMoney(gap.p50, cur))} in month ${esc(t.p50)}</b></div>` : ''}`;
      }).join('')}</div>`;
    } else if (D.fixed_cash_schedule) {
      dec = `<p>Calculated from the confirmed cash flows. <b>${esc(lbl[D.best] || '')}</b> has the highest net scheduled balance.</p>`;
    }
  } else if (D) {
    const mix = D.outcome_mix || {};
    const stop = D.stop_after;
    dec = `<div class="${NS}-pr-kpis">
        <div><b>${esc(fmtPct(D.p_success))}</b><span>next attempt works</span></div>
        <div><b>${esc(fmtMonths(D.runway_months))}</b><span>runway</span></div>
        <div><b>${esc(fmtMoney((D.ev_try || 0) - (D.ev_job || 0), cur))}</b><span>try vs job (expected)</span></div>
      </div>
      <div class="${NS}-pr-bar" title="Outcomes">
        <i style="width:${((mix.success || 0) * 100).toFixed(1)}%" class="b-ok"></i>
        <i style="width:${((mix.ran_out || 0) * 100).toFixed(1)}%" class="b-out"></i>
        <i style="width:${((mix.failed_full_term || 0) * 100).toFixed(1)}%" class="b-fail"></i>
      </div>
      <p class="${NS}-pr-legend"><span class="b-ok"></span>worked ${esc(fmtPct(mix.success))}
        <span class="b-out"></span>ran out of money ${esc(fmtPct(mix.ran_out))}
        <span class="b-fail"></span>ran full term, failed ${esc(fmtPct(mix.failed_full_term))}</p>
      <p>${stop == null ? 'Under these assumptions even the next attempt loses to the job in expectation.'
        : `Trying still beats the job in expectation up to attempt ${esc(String(stop))}.`}</p>
      ${(D.variants || []).length ? `<div class="${NS}-pr-kv">${D.variants.map((v) => `<div><span>${esc(v.label || v.key)}</span><b>${esc(fmtPct(v.p_success))}</b></div>`).join('')}</div>` : ''}`;
  }

  const rep = P.report ? `<p><b>${esc(P.report.title || '')}</b></p><p>${esc(P.report.summary || '')}</p>
      <p class="${NS}-pr-note">The full report is in the <b>Report</b> tab.</p>` : '';

  const headings = view.record ? view.stages.map((s) => s.name)
    : ['The decision', 'Their world', startup ? 'Assumptions' : 'Decision model', 'Agents play it out',
      D?.fixed_cash_schedule ? 'Cash flow results' : 'Parallel lives', 'Decision report'];
  return `<div class="${NS}-pr">${[dec0, world, assm, ag, dec + scenarioResultsHtml(D, D?.currency || cur, NS, esc), rep]
    .map((body, i) => step(i, headings[i], body)).join('')}</div>`;
}

// Timeline events and saved results carry different amounts of detail.
export function personalDecisionFromResult(r, card) {
  if (!r) return null;
  const { template } = r;
  const currency = r.currency || r.spec?.currency || card?.currency;
  const scenarios = { scenarios: r.scenarios, repetitions: r.repetitions };
  if (template === 'experiment') {
    return { template, ...scenarios, totals: r.totals || {}, factors: r.factors || (r.factor_tables || []).map((f) => ({ id: f.factor_id, label: f.label })) };
  }
  if (template === 'survey') return { template, ...scenarios, overall: r.overall || {}, optimal_price: r.optimal_price, currency, segments: r.segments };
  if (template === 'sandbox') return { template, ...scenarios, submode: r.submode, kpis: r.kpis || {}, currency };
  if (template === 'generic') {
    return { template, best: r.best, runner_up: r.runner_up, options: r.options,
      p_best: r.p_best || Object.fromEntries(Object.entries(r.per_option || {}).map(([o, v]) => [o, v.p_best])),
      flips: (r.flips || []).slice(0, 3), variants: r.variants || [],
      sims_total: r.sims_total ?? r.sims, fixed_cash_schedule: Boolean(r.fixed_cash_schedule),
      comparison: r.comparison, cash_overview: r.cash_overview, ensemble: r.ensemble };
  }
  if (template === 'repeat_attempt' || r.headline) {
    const h = r.headline || {};
    return { template: 'repeat_attempt', p_success: r.p_success ?? h.p_success_mc,
      p_success_analytic: r.p_success_analytic ?? h.p_success_analytic,
      runway_months: r.runway_months, ev_try: r.ev_try ?? h.ev_try, ev_job: r.ev_job ?? h.ev_job,
      sims_total: r.sims_total ?? r.sims ?? h.sims, stop_after: r.stop_after,
      outcome_mix: r.outcome_mix, variants: r.variants || [] };
  }
  return null;
}

// The restored bundle's `decision` block → the same P shape the live events
// build, so the Run tab looks identical after a reload. v1 runs (no intake,
// no agents) still restore.
export function personalFromBundle(decision) {
  if (!decision) return {};
  const r = decision.results || {};
  const intake = decision.intake;
  const card = intake ? normalizeCard(intake) : (decision.profile ? cardFromV1(decision.profile) : null);
  const a = decision.assumptions || null;
  let assumptions = null;
  if (a && (a.template === 'experiment' || a.template === 'survey' || a.template === 'sandbox')) {
    assumptions = { template: a.template, params: {}, sources: 0 };
  } else if (a && a.template === 'generic' && a.model) {
    const params = {};
    Object.entries(a.model.params || {}).forEach(([k, v]) => {
      params[k] = { ...v, before: v.value_before_agents };
    });
    assumptions = { template: 'generic', params, sources: (a.sources || []).length,
      horizon_months: a.model.horizon_months, events: a.model.events || [],
      models: 1 + ((a.model.members || []).length) };
  } else if (a) {
    const params = {};
    Object.entries(a.params || {}).forEach(([k, v]) => { params[k] = { ...v, before: v.value_before_agents }; });
    assumptions = { template: 'repeat_attempt', params, sources: (a.sources || []).length, filled_profile: a.filled_profile || null };
  }
  const ag = decision.agents;
  const agents = ag ? {
    done: true, agents: (ag.roster || []).length, storylines: (ag.storylines || []).length,
    rounds: (ag.config || {}).rounds, calls: (ag.stats || {}).calls, failed: (ag.stats || {}).failed,
    calibration: ag.calibration || {}, exploration: Boolean(ag.exploration), verification: ag.verification || [],
  } : {};
  const dec = personalDecisionFromResult(r, card);
  const personal = { card, world: decision.world || null, assumptions, agents, decision: dec, report: null };
  const template = personalRunTemplate(personal);
  if (template === 'survey') agents.respondents = ag?.stats?.total_respondents ?? ag?.responses?.length;
  if (template === 'sandbox') {
    agents.rounds ??= ag?.stats?.rounds;
    agents.aiRounds = ag?.stats?.llm_ok;
  }
  if (ag?.record_version === 2) {
    let participants = ag.roster.map((agent) => ({
      id: agent.id, name: agent.name, type: agent.type, bio: agent.role,
      faction: agent.group, node_id: agent.node_id || '',
      is_core: Boolean(agent.record_profile?.is_core),
      recordProfile: agent.record_profile,
    }));
    if (template === 'sandbox') {
      participants = hydrateSandboxParticipants(
        participants,
        r.spec || a?.plan?.spec || card?.sandbox,
        ag?.history?.length ? ag.history : r.history || [],
        r.kpis || dec?.kpis,
        dec?.currency || card?.currency,
      );
    }
    const discussion = scenarioDiscussion({ participants }, ag, template, r.submode, dec?.currency || card?.currency);
    if (['survey', 'sandbox', 'experiment'].includes(template)) {
      personal.record = { participants, activity: discussion, discussion, storylineCount: agents.storylines };
    } else {
      personal.discussion = discussion;
    }
  } else if (template === 'survey') {
    personal.record = surveyRecord(a?.plan?.respondents || [], ag?.responses || [], r, dec?.currency || card?.currency);
  } else if (template === 'sandbox') {
    personal.record = sandboxRecord(r.spec || a?.plan?.spec || card?.sandbox, ag?.roster || [],
      ag?.history?.length ? ag.history : r.history || [], dec?.currency || card?.currency, r.kpis || dec?.kpis);
  } else if (template === 'experiment') {
    personal.record = experimentRecord(a?.plan, ag, r.spec || a?.plan?.spec || card?.experiment);
  }
  if (personal.record && ag?.record_version === 1) {
    personal.record.discussion = scenarioDiscussion(personal.record, ag, template, r.submode, dec?.currency || card?.currency);
  }
  return personal;
}

export const PERSONAL_CSS = `
  .st-pr-scenarios{margin-top:1rem;}
  .st-pr-scenarios h5{margin:0 0 .5rem; font-size:.85rem;}
  .st-pr-scenarios details{border-top:1px solid var(--st-line-soft); padding:.45rem 0;}
  .st-pr-scenarios summary{cursor:pointer; font-size:.82rem; font-weight:600;}
  .st-pf-router{background:rgba(42,91,215,0.045); border:1px solid rgba(42,91,215,0.18); border-radius:10px; padding:.55rem .7rem; margin-bottom:.7rem; display:flex; flex-direction:column; gap:.4rem;}
  .st-pf-router-top{display:flex; align-items:center; justify-content:space-between; gap:.5rem; font-size:.73rem; color:var(--st-mut);}
  .st-pf-router-top em{font-style:normal; font-size:.71rem; color:var(--st-accent); font-weight:600; background:rgba(42,91,215,0.09); padding:.12rem .45rem; border-radius:999px;}
  .st-pf-router-pills{display:flex; flex-wrap:wrap; gap:.35rem;}
  .st-pf-mpill{appearance:none; border:1px solid #c7c3b8; background:var(--st-card); color:var(--st-ink); border-radius:999px; padding:.24rem .68rem; font:inherit; font-size:.78rem; cursor:pointer; transition:all .14s ease;}
  .st-pf-mpill:hover{border-color:var(--st-accent); color:var(--st-accent);}
  .st-pf-mpill.is-on{background:var(--st-accent); border-color:var(--st-accent); color:#fff; font-weight:600;}
  .st-pf-router-why{font-size:.72rem; color:var(--st-mut); line-height:1.35;}
  .st-pf-summary{display:flex; flex-direction:column; gap:.48rem; padding:.6rem .72rem; background:#faf9f6; border:1px solid #e4e1d8; border-radius:10px; margin-bottom:.65rem;}
  .st-pf-sum-row{display:flex; flex-direction:column; gap:.26rem;}
  .st-pf-sum-k{font-size:.7rem; color:var(--st-mut); letter-spacing:.03em; text-transform:uppercase; font-weight:600;}
  .st-pf-chips{display:flex; flex-wrap:wrap; gap:.32rem;}
  .st-pf-chip{display:inline-flex; align-items:center; gap:.28rem; font-size:.77rem; color:var(--st-ink); background:var(--st-card); border:1px solid #ddd9ce; border-radius:7px; padding:.22rem .52rem; line-height:1.3;}
  .st-pf-chip.is-num em{font-style:normal; color:var(--st-mut); font-size:.73rem;}
  .st-pf-chip.is-num b{font-weight:600; color:var(--st-ink);}
  .st-pf-reqbox{background:rgba(217,119,6,0.06); border:1px solid rgba(217,119,6,0.28); border-radius:10px; padding:.6rem .72rem; margin-bottom:.6rem;}
  .st-pf-adv{margin-top:.65rem; border-top:1px dashed #dcd8cd; padding-top:.55rem;}
  .st-pf-adv > summary{cursor:pointer; font-size:.79rem; color:var(--st-mut); list-style:none; display:flex; align-items:center; justify-content:space-between; user-select:none; padding:.2rem 0;}
  .st-pf-adv > summary::-webkit-details-marker{display:none;}
  .st-pf-adv > summary:hover{color:var(--st-accent);}
  .st-pf-adv[open] > summary{color:var(--st-ink); font-weight:600; margin-bottom:.55rem;}
  .st-pf-adv-body{display:flex; flex-direction:column; gap:.25rem;}
  .st-modes{display:flex; align-items:center; gap:.6rem; flex-wrap:wrap; padding:.2rem 0 .1rem;}
  .st-modes > span{font-size:.74rem; color:var(--st-mut); font-family:var(--font-mono, monospace); letter-spacing:.04em; text-transform:uppercase;}
  .st-pf-grid{display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:.55rem .8rem; margin-bottom:.55rem;}
  .st-pf-grid3{grid-template-columns:repeat(3, minmax(0,1fr));}
  .st-pf-field{display:flex; flex-direction:column; gap:.25rem; min-width:0; font-size:.76rem; color:var(--st-mut);}
  .st-pf-field em{font-style:normal; opacity:.75;}
  .st-pf-in{display:flex; align-items:center; gap:.35rem; background:var(--st-card); border:1px solid #c7c3b8; border-radius:9px; padding:0 .55rem;}
  .st-pf-in:focus-within{border-color:var(--st-accent);}
  .st-pf-in input{flex:1; min-width:0; border:0; outline:none; background:none; font:inherit; font-size:.88rem; color:var(--st-ink); padding:.45rem 0;}
  .st-pf-in i{font-style:normal; font-size:.72rem; color:var(--st-mut); white-space:nowrap;}
  .st-pf-field.is-missing .st-pf-in{border-color:#d9534f; background:#fff6f5;}
  .st-pf-cur{max-width:9rem;}
  .st-pf-tpl{font-size:.76rem; color:var(--st-mut); margin:0 0 .4rem;}
  .st-pf-thin{font-size:.76rem; color:#8a5a00; background:#fff7e6; border-radius:9px; padding:.45rem .6rem; margin:0 0 .5rem;}
  .st-pf-sub{font-size:.72rem; color:var(--st-mut); font-family:var(--font-mono, monospace); letter-spacing:.04em; text-transform:uppercase; margin:.5rem 0 .35rem;}
  .st-pf-optrow{display:flex; align-items:center; gap:.45rem; margin-bottom:.35rem;}
  .st-pf-optrow input, .st-pf-varadd input, .st-pf-varadd select, .st-pf-dim select{font:inherit; font-size:.85rem; border:1px solid #c7c3b8; border-radius:9px; padding:.42rem .55rem; background:var(--st-card); color:var(--st-ink); outline:none; min-width:0;}
  .st-pf-optrow input{flex:1;}
  .st-pf-optrow input:focus{border-color:var(--st-accent);}
  .st-pf-optrow button, .st-pf-var button{border:0; background:none; font-size:1rem; color:var(--st-mut); cursor:pointer; line-height:1;}
  .st-pf-addopt{font:inherit; font-size:.76rem; border:1px dashed #c7c3b8; border-radius:14px; background:none; padding:.3rem .65rem; color:var(--st-accent); cursor:pointer;}
  .st-pf-dim{display:flex; align-items:center; justify-content:space-between; gap:.6rem; padding:.35rem 0; border-bottom:1px dashed var(--st-line-soft); font-size:.8rem;}
  .st-pf-dim > div{display:flex; flex-direction:column; min-width:0;}
  .st-pf-dim small{color:var(--st-mut); font-size:.72rem;}
  .st-pf-dim label{display:flex; align-items:center; gap:.35rem; font-size:.72rem; color:var(--st-mut);}
  .st-pf-dir{border:0; background:none; padding:0; font:inherit; font-size:.72rem; color:var(--st-accent); cursor:pointer;}
  .st-pf-var{display:flex; align-items:center; gap:.5rem; background:var(--st-accent-bg); border-radius:9px; padding:.4rem .6rem; margin-bottom:.35rem; font-size:.8rem;}
  .st-pf-var b{font-weight:600; color:var(--st-ink);}
  .st-pf-var small{flex:1; color:var(--st-mut);}
  .st-pf{overflow-x:hidden;}
  .st-pf > *{min-width:0;}
  .st-pf-varadd{display:flex; flex-direction:column; gap:.35rem; margin-top:.3rem;}
  .st-pf-varadd select{width:100%;}
  .st-pf-varadd > div{display:flex; align-items:center; gap:.4rem;}
  .st-pf-varadd > div input{flex:1; min-width:0;}
  .st-pf-varadd > div span{font-size:.8rem; color:var(--st-mut);}
  .st-pf-slider{margin:.15rem 0 .35rem; gap:.6rem;}
  .st-pf .st-pf-slider span{width:11rem; font-size:.76rem; line-height:1.25;}
  .st-pf-slider input{flex:1; min-width:0;}
  .st-pf-slider b{min-width:1.6rem; text-align:right; font-size:.85rem;}
  .st-pf-slider em{font-style:normal; color:var(--st-mut); font-size:.7rem; margin-left:.25rem;}
  .st-pf-varadd button, .st-pf-presets button{font:inherit; font-size:.76rem; border:1px dashed #c7c3b8; border-radius:14px; background:none; padding:.3rem .65rem; color:var(--st-accent); cursor:pointer;}
  .st-pf-presets{display:flex; flex-wrap:wrap; gap:.35rem;}
  .st-pf-none{font-size:.78rem; color:var(--st-mut); margin:0 0 .35rem;}
  .st-pf-block{font-size:.76rem; color:#c0392b; margin:.3rem 0 0; min-height:1em;}
  .st-review-run[disabled]{opacity:.45; cursor:not-allowed;}
  @media (max-width:520px){ .st-pf-grid{grid-template-columns:1fr;} .st-pf-grid3{grid-template-columns:repeat(3, minmax(0,1fr));} }

  .st-pr{max-width:640px; margin:0 auto; padding:1.2rem 1rem 2rem; display:flex; flex-direction:column; gap:.7rem; overflow-y:auto;}
  .st-pr-step{background:var(--st-card); border:1px solid var(--st-line); border-radius:12px; padding:.75rem .95rem;}
  .st-pr-step header{display:flex; align-items:center; gap:.55rem;}
  .st-pr-step h4{margin:0; font-size:.9rem; font-weight:600; flex:1;}
  .st-pr-dot{width:9px; height:9px; border-radius:50%; background:#cfd2da; flex:none;}
  .st-pr-step.is-active .st-pr-dot{background:var(--st-accent);}
  .st-pr-step.is-done .st-pr-dot{background:var(--st-ok);}
  .st-pr-step.is-pending{opacity:.55;}
  .st-pr-body{margin-top:.55rem; font-size:.82rem; line-height:1.5; color:var(--st-ink);}
  .st-pr-body p{margin:.3rem 0;}
  .st-pr-note{color:var(--st-mut); font-size:.76rem;}
  .st-pr-kv{display:grid; grid-template-columns:1fr 1fr; gap:.25rem .9rem;}
  .st-pr-kv div{display:flex; justify-content:space-between; gap:.5rem; border-bottom:1px dashed var(--st-line-soft); padding:.15rem 0;}
  .st-pr-kv span{color:var(--st-mut);}
  .st-pr-chips{display:flex; flex-wrap:wrap; align-items:center; gap:.3rem; margin-bottom:.35rem;}
  .st-pr-chip{font-size:.74rem; padding:.22rem .55rem; border-radius:11px; background:#f1f2f5;}
  .st-pr-vs{font-size:.7rem; color:var(--st-mut);}
  .st-pr-chip.k-person{background:#fdf1e6;} .st-pr-chip.k-organization{background:var(--st-accent-bg);}
  .st-pr-chip.k-market{background:#eaf6ee;} .st-pr-chip.k-channel{background:#f3eefb;}
  .st-pr-tbl{width:100%; border-collapse:collapse; font-size:.78rem;}
  .st-pr-tbl td{padding:.22rem .3rem; border-bottom:1px solid var(--st-line-soft);}
  .st-pr-tbl td:nth-child(2){text-align:right; font-weight:600; white-space:nowrap;}
  .st-pr-src{color:var(--st-mut); text-align:right; white-space:nowrap;}
  .st-pr-kpis{display:grid; grid-template-columns:repeat(3,1fr); gap:.5rem; margin-bottom:.5rem;}
  .st-pr-kpis div{background:#f6f7f9; border-radius:9px; padding:.5rem .6rem; display:flex; flex-direction:column;}
  .st-pr-kpis b{font-size:1.05rem;} .st-pr-kpis span{font-size:.7rem; color:var(--st-mut);}
  .st-pr-bar{display:flex; height:10px; border-radius:6px; overflow:hidden; background:#eef0f3;}
  .st-pr-bar i{display:block; height:100%;}
  .st-pr-opt{display:grid; grid-template-columns:minmax(0,9rem) 1fr auto; align-items:center; gap:.5rem; margin:.25rem 0; font-size:.78rem;}
  .st-pr-opt span{overflow:hidden; text-overflow:ellipsis; white-space:nowrap;}
  .st-pr-opt i{display:block; height:9px; border-radius:5px; background:#c9cdd6;}
  .st-pr-opt.is-best i{background:var(--st-accent);}
  .b-ok{background:#16a34a;} .b-out{background:#e0a33a;} .b-fail{background:#c9cdd6;}
  .st-pr-legend{font-size:.72rem; color:var(--st-mut); display:flex; flex-wrap:wrap; align-items:center; gap:.3rem .6rem;}
  .st-pr-legend span{display:inline-block; width:9px; height:9px; border-radius:2px;}
  .st-agents-more{display:flex; justify-content:center; padding:1rem 0 1.4rem;}
  .st-agents-more-btn{appearance:none; border:1px solid #d6d3c9; background:var(--st-card,#fff); color:var(--st-ink,#1f2328); border-radius:999px; padding:.5rem 1.2rem; font:inherit; font-size:.8rem; font-weight:500; cursor:pointer; transition:all .15s ease;}
  .st-agents-more-btn:hover{border-color:var(--st-accent,#2a5bd7); color:var(--st-accent,#2a5bd7); background:rgba(42,91,215,0.04);}
  @media (max-width:520px){ .st-pr-kv, .st-pr-kpis{grid-template-columns:1fr;} }
`;
