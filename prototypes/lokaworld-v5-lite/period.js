// One "期" of the civilisation simulation, stages 2–5, as a front-end demo:
//   立项 (six elements, locked + hashed) → 模拟 (20 trading days × 200 paths)
//   → 封存 (five things + four signatures + hash, "anchored") → 结算 (6-step verify,
//   Brier vs two baselines, three-part hit test, attribution, reallocation).
// Shapes follow docs/文明模拟--哈佛商学院整体流程和接口文档.pdf §3–§5.4.
// All numbers are made up for the demo and everything stays in this browser.

import { TEMPLATES, fingerprint, myOrgs } from './ontology.js';

export const LAYERS = [
  { id: 'behavior', label: '行为', desc: '每个岗位的判断本身对不对' },
  { id: 'relation', label: '关系', desc: '谁听谁的、跟随权重' },
  { id: 'orchestration', label: '编排', desc: '岗位之间的流程和顺序' },
  { id: 'timing', label: '时序', desc: '消息谁先知道、晚到多久' },
];
export const VENDORS = ['DeepSeek', 'Qwen', 'Kimi', 'GLM', 'OpenAI', 'Anthropic'];
export const DAYS = 20;
export const PATHS = 200;
export const CAPITAL = 1000000;

// --- 立项: preset topics (demo data, not real forecasts) ------------------------------------
export const TOPICS = [
  {
    id: 'cpi', question: '2026 年 11 月美国 CPI 同比落在哪一档？',
    bins: ['低于 2.5%', '2.5%–2.9%', '2.9%–3.3%', '高于 3.3%'],
    due: '2026-12-10', source: '美国劳工统计局（BLS）CPI 月报', rule: '取 12 月 10 日首次公布的未季调同比，保留一位小数',
    consensus: [0.12, 0.46, 0.32, 0.10], actual: 2, actualText: '3.0%',
    falsify: '如果 11 月汽油价格环比跌超 8%，或房租分项环比转负，第 3 档的判断作废',
    shocks: [
      { day: 1, bin: 2, s: 0.34, text: '9 月能源价格反弹，汽油环比 +4%', kol: '「油价起飞，通胀要回来了！」' },
      { day: 4, bin: 1, s: 0.22, text: '二手车价格继续回落', kol: '「通胀已经死了」' },
      { day: 8, bin: 2, s: 0.30, text: '房租分项连续三个月走高', kol: '「房租暴涨，3% 稳了」' },
      { day: 11, bin: 3, s: 0.30, text: '港口拥堵，进口商品价格上涨', kol: '「供应链危机重演，冲 4%」', big: true },
      { day: 15, bin: 2, s: 0.26, text: '密歇根大学通胀预期升到 3.1%', kol: '「老百姓都觉得要涨」' },
      { day: 18, bin: 2, s: 0.30, text: '克利夫兰联储即时预测 3.0%', kol: '「官方都说 3% 了」' },
    ],
    attribution: null,
  },
  {
    id: 'btc', question: '2026 年 11 月 30 日比特币收盘价落在哪一档？',
    bins: ['低于 9 万美元', '9 万–11 万', '11 万–13 万', '高于 13 万'],
    due: '2026-11-30', source: 'Coinbase BTC-USD 日线', rule: '取 11 月 30 日 UTC 23:59 的收盘价',
    consensus: [0.18, 0.40, 0.30, 0.12], actual: 1, actualText: '10.2 万美元',
    falsify: '如果 11 月现货 ETF 累计净流出超过 30 亿美元，第 3 档的判断作废',
    shocks: [
      { day: 2, bin: 2, s: 0.40, text: '现货 ETF 单周净流入 18 亿美元', kol: '「机构疯狂抄底，13 万见！」' },
      { day: 6, bin: 1, s: 0.18, text: '矿工抛压上升', kol: '「矿工在跑，小心」' },
      { day: 9, bin: 0, s: 0.20, text: '某交易所储备证明出问题的传闻', kol: '「又一个 FTX？」', big: true },
      { day: 12, bin: 2, s: 0.34, text: '美股科技股创新高', kol: '「风险资产全面起飞」' },
      { day: 16, bin: 1, s: 0.14, text: 'ETF 流入放缓', kol: '「只是休息一下」' },
      { day: 19, bin: 1, s: 0.14, text: '期货资金费率转负', kol: '「空头送钱来了」' },
    ],
    attribution: {
      layer: 'relation',
      why: 'ETF 流入的消息经 KOL 二次传播后被夸大成「13 万见」，散户大量跟随；组织内的研究员也给了 KOL 过高的跟随权重，没有打折扣。后面矿工抛压、资金费率转负这些反向消息，权重不够，没能把判断拉回来。',
      fix: '下期把 KOL 来源的跟随权重从 0.6 降到 0.35；研究员引用二手消息时必须同时给出原始来源。',
    },
  },
  {
    id: 'fed', question: '美联储 12 月议息后，联邦基金利率上限是多少？',
    bins: ['3.25% 及以下', '3.50%', '3.75%', '4.00% 及以上'],
    due: '2026-12-16', source: '美联储 FOMC 会后声明', rule: '取声明中联邦基金利率目标区间的上限',
    consensus: [0.08, 0.48, 0.38, 0.06], actual: 1, actualText: '3.50%',
    falsify: '如果 11 月核心 PCE 环比超过 0.4%，第 2 档的判断作废',
    shocks: [
      { day: 1, bin: 1, s: 0.26, text: '10 月非农新增 9 万，低于预期', kol: '「降息稳了」' },
      { day: 5, bin: 1, s: 0.30, text: '核心 PCE 回落到 2.6%', kol: '「通胀投降」' },
      { day: 9, bin: 2, s: 0.30, text: '两位票委公开支持暂停降息', kol: '「鹰派反扑！不降了」', big: true },
      { day: 13, bin: 1, s: 0.30, text: '失业率升到 4.6%', kol: '「衰退来了」' },
      { day: 17, bin: 1, s: 0.24, text: '期货市场定价 12 月降息概率 70%', kol: '「市场都押降息」' },
      { day: 19, bin: 2, s: 0.10, text: '主席讲话：「不预设路径」', kol: '「主席在暗示不降」' },
    ],
    attribution: null,
  },
];

// participant types (§2.1, simplified): arrival lag in days [min, max], capital weight, how hard they react
const TYPES = [
  { id: 'org', label: '你的组织', lag: [0, 0], w: 0.22, gain: 1.0 },
  { id: 'inst', label: '机构', lag: [0, 0], w: 0.26, gain: 0.9 },
  { id: 'research', label: '研究机构', lag: [0, 1], w: 0.14, gain: 1.0 },
  { id: 'kol', label: 'KOL', lag: [1, 1], w: 0.10, gain: 1.5 },
  { id: 'retail', label: '散户', lag: [2, 3], w: 0.28, gain: 1.7 },
];

// the city's nine institutions each trade by one formula (③ 机构级: one formula → one position).
// Their orders move the price a little every day; 随便改 can swap a formula, change the size
// or leave an institution out (assumption kind 'inst').
export const FORMULAS = {
  fund: { name: '跟基本面', verb: '买', rule: '哪个选项现在最可能，就买哪个', sign: 1 },
  trend: { name: '追涨', verb: '追涨', rule: '哪个选项涨得最快，就追哪个', sign: 1 },
  arb: { name: '反向', verb: '反向卖', rule: '哪个选项比大众预期贵得最多，就卖哪个', sign: -1 },
  relay: { name: '转述', verb: '转发看好', idle: '观望', rule: '有新消息就放大转发，没有就不动', sign: 1, news: true },
  short: { name: '唱空', verb: '唱空', rule: '赌最热门的选项会落空', sign: -1 },
  event: { name: '只看消息', verb: '买', idle: '等消息', rule: '消息指向哪个选项，就买哪个', sign: 1, news: true },
  follow: { name: '跟风', verb: '跟风买', idle: '定投', rule: '两天前 KOL 喊什么，今天就买什么', sign: 1 },
  report: { name: '出报告', verb: '报告看好', idle: '研究中', rule: '只在有消息的那天表态', sign: 1, news: true },
  tail: { name: '押冷门', verb: '押冷门', rule: '赌两头最便宜的那个极端选项', sign: 1 },
};
export const INST_DEFAULT = { BANK: 'fund', MER: 'trend', AUR: 'arb', PRESS: 'relay', STAR: 'short', CAFE: 'event', FARM: 'follow', LAB: 'report', ZERO: 'tail' };
export const SIZES = [[0, '不参与'], [0.5, '轻仓'], [1, '原样'], [2.5, '重仓']];

/** The nine institutions of 第 1 期, as a roster (civ.js grows and shrinks it period by period). */
export const DEFAULT_ROSTER = Object.entries(INST_DEFAULT).map(([id, f]) => ({ id, base: id, f, size: 1 }));

/**
 * { BANK: { f, size }, … } for a version's assumptions over the roster that period ran
 * with (its own formula and size where 随便改 changed nothing).
 */
export function instConfig(assumptions = [], roster = DEFAULT_ROSTER) {
  const cfg = Object.fromEntries(roster.map((r) => [r.id, { f: r.f, size: r.size == null ? 1 : r.size }]));
  assumptions.filter((a) => a.kind === 'inst' && cfg[a.k]).forEach((a) => { cfg[a.k] = { f: a.f || cfg[a.k].f, size: a.size == null ? 1 : a.size }; });
  return cfg;
}

/**
 * What formula f picks given the market: price (now), prev (the day before), cons (what the
 * crowd thought at the start), news (the option today's news points to, or null), news2
 * (two days ago). → { bin, verb, quiet } — quiet = nothing to do today.
 */
export function pickBin(f, { price, prev, cons, news, news2 }) {
  const F = FORMULAS[f] || FORMULAS.fund;
  const top = argmax(price);
  const idle = (bin) => ({ bin, verb: F.idle || '观望', quiet: true });
  switch (f) {
    case 'trend': return { bin: argmax(price.map((x, i) => x - prev[i])), verb: F.verb };
    case 'arb': return { bin: argmax(price.map((x, i) => x - cons[i])), verb: F.verb };
    case 'relay': case 'event': case 'report': return news != null ? { bin: news, verb: F.verb } : idle(top);
    case 'follow': return news2 != null ? { bin: news2, verb: F.verb } : { bin: top, verb: F.idle };
    case 'tail': return { bin: price[0] < price[price.length - 1] ? 0 : price.length - 1, verb: F.verb };
    default: return { bin: top, verb: F.verb };
  }
}

// --- storage -------------------------------------------------------------------------------------
const KEY = 'loka.lite.periods.v1';
export function loadPeriods() {
  try { const v = JSON.parse(localStorage.getItem(KEY) || '[]'); return Array.isArray(v) ? v : []; } catch (e) { return []; }
}
export function savePeriod(p) {
  const list = loadPeriods().filter((x) => x.id !== p.id);
  list.unshift(p);
  try { localStorage.setItem(KEY, JSON.stringify(list.slice(0, 30))); } catch (e) { /* private mode */ }
}
export function deletePeriod(id) {
  try { localStorage.setItem(KEY, JSON.stringify(loadPeriods().filter((x) => x.id !== id))); } catch (e) { /* ignore */ }
}
export const getPeriod = (id) => loadPeriods().find((x) => x.id === id) || null;

const clone = (x) => JSON.parse(JSON.stringify(x));
const sha = (x) => fingerprint(x);   // canonical JSON → SHA-256 {full, short}

/** Published orgs, plus a demo one so the flow works without building an org first. */
export function availableOrgs() {
  // the same rules published twice share a fingerprint; list each once
  const seen = new Set();
  // orgs published before their rules were saved get them back from their template
  const mine = myOrgs().filter((o) => { const k = o.name + o.fingerprint; if (seen.has(k)) return false; seen.add(k); return true; })
    .map((o) => ({ ...o, body: o.body || clone((TEMPLATES.find((t) => t.id === o.template) || TEMPLATES[0]).body), demo: false }));
  const fund = TEMPLATES.find((t) => t.id === 'tmpl_fund');
  mine.push({ ontology_id: 'ont_demo', name: '演示基金（模板）', template: 'tmpl_fund', version: 'v1', body: clone(fund.body), demo: true });
  return mine;
}

/** A new period around one org. The org's rules are snapshotted and re-fingerprinted. */
export async function newPeriod(org) {
  const body = clone(org.body || (TEMPLATES.find((t) => t.id === org.template) || TEMPLATES[0]).body);
  const fp = await sha(body);
  const n = loadPeriods().length + 1;
  const t = TOPICS[0];
  return {
    id: 'p_' + Math.random().toString(16).slice(2, 8), no: n, created_at: new Date().toISOString(), stage: 'topic',
    org: { ontology_id: org.ontology_id, name: org.name, version: org.version || 'v1', fingerprint: fp.short, body, demo: !!org.demo },
    topic: { preset: t.id, question: t.question, bins: [...t.bins], due: t.due, source: t.source, rule: t.rule, consensus: [...t.consensus], locked_at: null, hash: null },
    sim: null, seal: { signatures: LAYERS.map((l) => ({ layer: l.id, vendor: 'DeepSeek', signed: l.id !== 'timing' })) }, envelope: null, settle: null,
    tamper: { rules: false, envelope: false },
  };
}

// world-linked periods carry their own preset (built from the city's question)
export const presetOf = (p) => p.presetData || TOPICS.find((t) => t.id === p.topic.preset) || TOPICS[0];

// --- 立项 --------------------------------------------------------------------------------------
export async function lockTopic(p) {
  const t = p.topic;
  const h = await sha({ question: t.question, bins: t.bins, due: t.due, source: t.source, rule: t.rule, consensus: t.consensus, ontology_fingerprint: p.org.fingerprint });
  t.locked_at = new Date().toISOString();
  t.hash = h.short;
  p.stage = 'sim';
}

// --- 模拟 --------------------------------------------------------------------------------------
function rng(seed) {
  let a = seed >>> 0;
  return () => { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
const gauss = (r) => Math.sqrt(-2 * Math.log(r() || 1e-9)) * Math.cos(2 * Math.PI * r());
const softmax = (v) => { const m = Math.max(...v); const e = v.map((x) => Math.exp(x - m)); const s = e.reduce((a, b) => a + b, 0); return e.map((x) => x / s); };
const argmax = (v) => v.indexOf(Math.max(...v));
const round = (v, d = 3) => v.map((x) => Math.round(x * 10 ** d) / 10 ** d);

/** One path: 20 days × (shock → info layer → decisions → clearing → books). */
function runPath(topic, shocks, r, detail, kolGain = 1, insts = []) {
  const lag = Object.fromEntries(TYPES.map((t) => [t.id, t.lag[0] + Math.floor(r() * (t.lag[1] - t.lag[0] + 1))]));
  const belief = Object.fromEntries(TYPES.map((t) => [t.id, topic.consensus.map((c) => Math.log(Math.max(c, 0.01)))]));
  const prices = [topic.consensus.slice()];
  const mood = [0, 1, 2, 3].map(() => gauss(r) * 0.32);   // path-level noise: seeds and arrival order differ
  const days = [];
  const newsOn = {};
  shocks.forEach((sh) => { if (newsOn[sh.day] == null) newsOn[sh.day] = sh.bin; });
  let flow = [0, 0, 0, 0];   // the institutions' net orders, fading a little every day
  for (let d = 1; d <= DAYS; d++) {
    const arrived = [];
    shocks.forEach((sh) => {
      TYPES.forEach((t) => {
        if (sh.day + lag[t.id] !== d) return;
        // KOL re-broadcasts amplify the shock for whoever follows them (retail)
        const amp = t.id === 'retail' ? 1 + 0.25 * kolGain : t.id === 'kol' ? kolGain : 1;
        belief[t.id][sh.bin] += sh.s * 0.8 * t.gain * amp * (0.3 + 1.4 * r());
        arrived.push(t.label);
      });
    });
    TYPES.forEach((t) => { belief[t.id] = belief[t.id].map((x) => x + gauss(r) * 0.06); });
    const mkt = { price: prices[d - 1], prev: prices[Math.max(0, d - 2)], cons: topic.consensus, news: newsOn[d] ?? null, news2: newsOn[d - 2] ?? null };
    flow = flow.map((x) => x * 0.85);
    insts.forEach(({ f, size }) => {
      if (!size) return;
      const x = pickBin(f, mkt);
      if (!x.quiet) flow[x.bin] += FORMULAS[f].sign * 0.05 * size;
    });
    const logit = [0, 1, 2, 3].map((i) => TYPES.reduce((s, t) => s + t.w * belief[t.id][i], 0) + mood[i] * (d / DAYS) + flow[i]);
    const price = softmax(logit);
    prices.push(price);
    if (detail) days.push({ day: d, arrived: [...new Set(arrived)], price: round(price), org: round(softmax(belief.org)) });
  }
  return { final: prices[DAYS], prices: prices.map((p) => round(p)), orgFinal: softmax(belief.org), days };
}

/** Decision chain inside the user's org for one day (§3.2 step 3), driven by its ontology. */
function orgChain(body, day, orgDist, shock, bins) {
  const b = argmax(orgDist);
  const pct = Math.round(orgDist[b] * 100);
  const acts = Object.entries(body.actions);
  const lines = [];
  let betDone = false;
  const blockCheck = shock && shock.big ? Object.values(body.checks).find((c) => c.enabled !== false && body.actions[c.on] && !/signatures/.test(c.when)) : null;
  acts.forEach(([id, a], i) => {
    const who = a.executable_by.map((x) => (body.positions[x] ? body.positions[x].label : x)).join('、') || '没人';
    if (blockCheck && blockCheck.on === id) {
      if (a.irreversible) betDone = true;
      lines.push({ who, act: a.label, text: `被规矩「${blockCheck.message}」拦下，这一步今天不执行`, blocked: true });
      return;
    }
    let text;
    if (i === 0) text = shock ? `读到「${shock.text}」，判断第 ${b + 1} 档（${bins[b]}）最可能，${pct}%` : `没有新消息，维持第 ${b + 1} 档 ${pct}%`;
    else if (a.irreversible && !betDone) { betDone = true; text = shock ? `按判断押第 ${b + 1} 档，仓位 ${Math.round(4 + orgDist[b] * 20)}%` : '不动'; }
    else if (a.irreversible) text = '条件没到，不动';
    else text = shock ? '照流程过一遍，没有问题' : '无事';
    lines.push({ who, act: a.label, text });
  });
  return lines;
}

/**
 * 文明演化: how one of your organisations bets on a question that has been run — on the
 * option its own decision chain leans to most (the run's 押得最重), sized by how strict its
 * rules are: every enabled check that guards an irreversible action (下注、对外发言、接受捐款…,
 * not the signature checks on 封存) makes it more careful. size = 1.5 − 0.25 × checks,
 * between 0.5 and 1.5; with no irreversible action at all it only puts in 0.5.
 */
export function orgBet(p, body) {
  const sim = p.sim;
  if (!sim || !body) return null;
  const acts = body.actions || {};
  const irreversible = Object.keys(acts).filter((k) => acts[k].irreversible);
  const guards = Object.values(body.checks || {}).filter((c) => c.enabled !== false && irreversible.includes(c.on) && !/signatures/.test(c.when)).length;
  const size = !irreversible.length ? 0.5 : Math.max(0.5, Math.min(1.5, 1.5 - 0.25 * guards));
  return { bin: sim.heavy, sign: 1, size, guards };
}

// --- 沙盘: assumptions and versions ---------------------------------------------------------------
// Stage 3 is a loop: run → read this version's conclusion → not happy? 质疑 / 补充 → rerun.
// An assumption changes the inputs, never the seed, so v2 − v1 is exactly what you changed.
//   { kind: 'weight', day, factor, text }   a piece of news counts more (factor > 1) or less
//   { kind: 'drop',   day, text }           a piece of news is ignored
//   { kind: 'add',    day, bin, s, text }   a piece of news nobody had
//   { kind: 'kol',    gain, text }          how loud the KOL relay is (1 = as is)
//   { kind: 'move',   day, to, text }       a piece of news arrives on another day
//   { kind: 'inst',   k, f, size, text }    an institution trades by another formula / size (0 = out)
export function applyAssumptions(shocks, assumptions = []) {
  let list = shocks.map((sh) => ({ ...sh }));
  let kolGain = 1;
  for (const a of assumptions) {
    if (a.kind === 'weight') list = list.map((sh) => (sh.day === a.day ? { ...sh, s: sh.s * a.factor, tuned: a.factor } : sh));
    else if (a.kind === 'drop') list = list.filter((sh) => sh.day !== a.day);
    else if (a.kind === 'add') list.push({ day: a.day, bin: a.bin, s: a.s || 0.34, text: a.news || a.text, kol: `「${(a.news || a.text).slice(0, 14)}」`, added: true });
    else if (a.kind === 'kol') kolGain *= a.gain;
  }
  // moves last: weight / drop name a piece of news by the day it originally came
  const moves = assumptions.filter((a) => a.kind === 'move');
  if (moves.length) list = list.map((sh) => { const m = !sh.added && moves.find((a) => a.day === sh.day); return m ? { ...sh, day: m.to, movedFrom: sh.day } : sh; });
  list.sort((x, y) => x.day - y.day);
  return { shocks: list, kolGain };
}

function runAll(p, assumptions, salt = 0) {
  const preset = presetOf(p);
  const { shocks, kolGain } = applyAssumptions(preset.shocks, assumptions);
  const insts = Object.values(instConfig(assumptions, p.roster));
  // 随便重开 changes only the salt: same news, same rules, other random draws
  const seed = (parseInt((p.topic.hash || '1234abcd').slice(0, 8), 16) ^ Math.imul(salt, 2654435761)) >>> 0;
  const r = rng(seed);
  const sum = [0, 0, 0, 0];
  const orgSum = [0, 0, 0, 0];
  const winners = [0, 0, 0, 0];
  const converge = [];
  let first = null;
  for (let k = 0; k < PATHS; k++) {
    const path = runPath(p.topic, shocks, r, k === 0, kolGain, insts);
    if (k === 0) first = path;
    path.final.forEach((x, i) => { sum[i] += x; });
    path.orgFinal.forEach((x, i) => { orgSum[i] += x; });
    winners[argmax(path.final)]++;
    if ((k + 1) % 10 === 0) converge.push(round(sum.map((x) => x / (k + 1))));
  }
  const dist = round(sum.map((x) => x / PATHS));
  const orgDist = orgSum.map((x) => x / PATHS);
  const top = Math.max(...dist);
  const error = Math.round(Math.sqrt((top * (1 - top)) / PATHS) * 1000) / 1000;   // ≈ 3 pts at p ≈ 0.25–0.4
  const heavy = argmax(orgDist);
  const shockOn = {};
  shocks.forEach((sh) => { if (!shockOn[sh.day]) shockOn[sh.day] = sh; });
  const days = first.days.map((d) => {
    const sh = shockOn[d.day] || null;
    return {
      ...d,
      shock: sh ? sh.text : null,
      shockBin: sh ? sh.bin : null,
      added: !!(sh && sh.added),
      info: sh ? [`研究机构发报告：「${sh.text}」意味着第 ${sh.bin + 1} 档概率上升`, `KOL 转述：${sh.kol}`] : [],
      chain: orgChain(p.org.body, d.day, d.org, sh, p.topic.bins),
      volume: Math.round(800 + (sh ? 2400 * sh.s : 0) + d.day * 13),
    };
  });
  const posLabels = Object.values(p.org.body.positions).map((x) => x.label);
  const reasoning = [
    `${posLabels[0] || '研究'}：${shocks.filter((sh) => sh.bin === heavy).map((sh) => sh.text).slice(0, 2).join('；') || '综合 20 天的消息'}，指向第 ${heavy + 1} 档`,
    `反向证据：${shocks.filter((sh) => sh.bin !== heavy).map((sh) => sh.text).slice(0, 2).join('；') || '没有'}`,
    `200 条路径里，第 ${argmax(dist) + 1} 档在 ${winners[argmax(dist)]} 条里收盘最高`,
    `${posLabels[1] || '决策'}：押第 ${heavy + 1} 档最重`,
  ];
  if (assumptions.length) reasoning.push(`这一版的前提假设：${assumptions.map((a) => a.text).join('；')}`);
  return { dist, error, heavy, winners, converge, prices: first.prices, days, shocks, kolGain, reasoning, ran_at: new Date().toISOString() };
}

const normalize = (v) => { const t = v.reduce((a, b) => a + b, 0); return v.map((x) => x / t); };

/**
 * 200 independent paths; mean closing price = the distribution (§3.2, §5.3), under the
 * period's current assumptions. Every run is kept as a version (第 N 版) so the sandbox
 * can compare them and the envelope can name the one that was sealed.
 */
export async function simulate(p) {
  const assumptions = p.assumptions || [];
  const salt = p.salt || 0;
  const sim = runAll(p, assumptions, salt);
  // a question already shown in the city has fixed odds for its first version; later
  // versions move from there by exactly what the assumptions moved the raw run
  if (p.target) {
    let target = p.target.map((x) => x / 100);
    if (assumptions.length || salt) {
      const base = runAll(p, [], 0);
      target = round(normalize(target.map((t, i) => Math.max(0.01, t + sim.dist[i] - base.dist[i]))));
    }
    pinTo(sim, target);
  }
  sim.version = ((p.versions || []).length) + 1;
  sim.assumptions = JSON.parse(JSON.stringify(assumptions));
  sim.salt = salt;
  p.sim = sim;
  p.versions = [...(p.versions || []), { n: sim.version, assumptions: sim.assumptions, salt, reroll: !!p.rerolling, dist: sim.dist, heavy: sim.heavy, error: sim.error, org: p.org.name, at: sim.ran_at }];
  delete p.rerolling;
  p.convPlayed = false;
  p.stage = 'seal';
}

/**
 * 随便重开: the same assumptions with another random seed — another 200 runs of the same
 * world. If the conclusion barely moves, it is not luck.
 */
export async function reroll(p) {
  p.assumptions = JSON.parse(JSON.stringify((p.sim && p.sim.assumptions) || p.assumptions || []));
  let salt = p.salt || 0;
  while (salt === (p.salt || 0)) salt = 1 + Math.floor(Math.random() * 0x7ffffffe);
  p.salt = salt;
  p.rerolling = true;
  await simulate(p);
}

/** Go back to an earlier version (before sealing): its assumptions become current again. */
export async function useVersion(p, n) {
  const v = (p.versions || []).find((x) => x.n === n);
  if (!v) return;
  const keep = p.versions;
  p.assumptions = JSON.parse(JSON.stringify(v.assumptions));
  p.salt = v.salt || 0;
  p.versions = keep.filter((x) => x.n < n);
  await simulate(p);
  p.versions = keep;
  p.sim.version = n;
}

// --- 封存 --------------------------------------------------------------------------------------
/** The pre-conditions (§4.1): four layer signatures, not all from one vendor. Ties to the org's own checks. */
export function sealChecks(p) {
  const sig = p.seal.signatures;
  const signed = sig.filter((s) => s.signed);
  const vendors = new Set(signed.map((s) => s.vendor));
  const orgMsg = (re) => { const c = Object.values(p.org.body.checks).find((x) => x.enabled !== false && re.test(x.when)); return c ? c.message : null; };
  return [
    { id: 'four', ok: signed.length === 4, text: '四层都要签字', why: `现在只签了 ${signed.length} 层`, orgRule: orgMsg(/count\(signatures\)/) },
    { id: 'vendor', ok: signed.length < 2 || vendors.size > 1, text: '四个签字不能来自同一家模型厂商', why: `签字的全是 ${[...vendors][0] || ''}，只算一个`, orgRule: orgMsg(/distinct/) },
  ];
}

export function envelopeContent(p) {
  const s = p.sim;
  return {
    probability_tree: { bin_1: s.dist[0], bin_2: s.dist[1], bin_3: s.dist[2], bin_4: s.dist[3] },
    sampling_error: s.error,
    reasoning_chain: s.reasoning.join(' / '),
    assumption_version: 'v' + (p.sim.version || 1),
    assumptions: (p.sim.assumptions || []).map((a) => a.text),
    random_seed: p.sim.salt || 0,
    falsification_condition: presetOf(p).falsify,
    ontology_fingerprint: p.org.fingerprint,
    topic_ref: p.topic.hash,
    signatures: p.seal.signatures.map((x) => ({ layer: LAYERS.find((l) => l.id === x.layer).label, vendor: x.vendor })),
  };
}

export async function seal(p) {
  const content = envelopeContent(p);
  const h = await sha(content);
  const eth = await sha('eth:' + h.full);
  const ar = await sha('ar:' + h.full);
  p.envelope = {
    content, hash: h.full, sealed_at: new Date().toISOString(),
    anchors: {
      eth_tx: '0x' + eth.full,
      eth_block: 21000000 + (parseInt(h.full.slice(0, 6), 16) % 900000),
      ots: '已提交 OpenTimestamps 日历，约 2 小时后进入比特币区块',
      arweave: btoa(ar.full.slice(0, 32)).replace(/[+/=]/g, (c) => ({ '+': '-', '/': '_', '=': '' }[c])).slice(0, 43),
    },
  };
  p.stage = 'sealed';
}

// --- 结算 --------------------------------------------------------------------------------------
export const VERIFY_STEPS = [
  '拉取链上承诺与双链时间戳',
  '拉取 Arweave 密文，用已公布的密钥解密',
  '规范化 → 重算 SHA-256 → 与链上比对',
  '独立重算组织指纹 → 与信封里的值比对',
  '按出题时锁定的数据来源，查实际落在哪个选项',
  '重新算分，和大众、瞎猜比一比',
];

const brier = (dist, k) => dist.reduce((s, x, i) => s + (x - (i === k ? 1 : 0)) ** 2, 0);
export const accuracy = (b) => Math.round((1 - b / 2) * 1000) / 10;
// what the cards show: Brier rounded to two places, then 准确度 = (1 − Brier ÷ 2) × 100
const acc0 = (b) => Math.round((1 - Math.round(b * 100) / 100 / 2) * 100);

/** pramana verify --period … : every step recomputed; tampering shows up at ③ or ④. */
export async function verify(p) {
  const preset = presetOf(p);
  const out = [];
  out.push({ ok: true, detail: `以太坊区块 #${p.envelope.anchors.eth_block}；比特币 OpenTimestamps 已确认` });
  out.push({ ok: true, detail: `Arweave ${p.envelope.anchors.arweave.slice(0, 12)}… 解密成功` });

  const content = clone(p.envelope.content);
  if (p.tamper.envelope) content.probability_tree.bin_2 = Math.round((content.probability_tree.bin_2 + 0.05) * 1000) / 1000;
  const h = await sha(content);
  const okHash = h.full === p.envelope.hash;
  out.push({ ok: okHash, detail: okHash ? `重算 ${h.short}… = 链上 ${p.envelope.hash.slice(0, 16)}…` : `重算得到 ${h.short}…，链上是 ${p.envelope.hash.slice(0, 16)}…，对不上：信封内容被改过` });
  if (!okHash) return { steps: out, failAt: 3 };

  const body = clone(p.org.body);
  if (p.tamper.rules) { const c = Object.values(body.checks)[0]; if (c) c.enabled = c.enabled === false; else body.separations = []; }
  const fp = await sha(body);
  const okFp = fp.short === p.envelope.content.ontology_fingerprint;
  out.push({ ok: okFp, detail: okFp ? `现在的规矩算出 ${fp.short} = 信封里的 ${p.envelope.content.ontology_fingerprint}` : `现在的规矩算出 ${fp.short}，信封里是 ${p.envelope.content.ontology_fingerprint}：封存期间规矩被改过` });
  if (!okFp) return { steps: out, failAt: 4 };

  const k = preset.actual;
  out.push({ ok: true, detail: `${p.topic.source}：落在「${p.topic.bins[k].replace(/（.*）$/, '')}」` });

  const d = p.sim.dist;
  const ours = brier(d, k);
  const cons = brier(p.topic.consensus, k);
  const lazy = brier([0.25, 0.25, 0.25, 0.25], k);
  out.push({ ok: true, detail: `AI 准确度 ${acc0(ours)} · 大众 ${acc0(cons)} · 瞎猜 ${acc0(lazy)}` });

  const hits = [
    { text: '实际结果正是 AI 觉得最可能的选项', ok: argmax(d) === k },
    { text: '组织押得最重的选项就是实际结果', ok: p.sim.heavy === k },
    { text: 'AI 比大众猜得准', ok: ours < cons },
  ];
  const hit = hits.every((x) => x.ok);
  const lyr = preset.attribution || { layer: 'behavior', why: '判断方向和最终结果不一致，主要错在岗位本身对消息的理解。', fix: '下期研究员的判断要附上至少一条反向证据。' };
  const signer = p.envelope.content.signatures.find((s) => s.layer === LAYERS.find((l) => l.id === lyr.layer).label);
  const delta = Math.round(CAPITAL * (cons - ours) * 0.25);
  const posIds = Object.keys(p.org.body.positions);
  return {
    steps: out, failAt: 0, actual: k,
    scores: { brier: ours, consensus: cons, lazy, log: -Math.log(Math.max(d[k], 1e-6)), accuracy: accuracy(ours), accConsensus: accuracy(cons), accLazy: accuracy(lazy) },
    hits, hit,
    attribution: hit ? null : { layer: LAYERS.find((l) => l.id === lyr.layer), why: lyr.why, fix: lyr.fix, signer },
    realloc: {
      capital: { before: CAPITAL, after: CAPITAL + delta, delta },
      weights: posIds.slice(0, 4).map((id, i) => {
        const before = Math.round((1 / Math.min(4, posIds.length)) * 100);
        const ch = hit ? (i === 0 ? 4 : i === 1 ? 2 : -2) : (i === 0 ? -5 : i === 1 ? -2 : 3);
        return { label: p.org.body.positions[id].label, before, after: Math.max(5, before + ch) };
      }),
      follow: hit ? '跟随权重不变' : 'KOL 跟随权重 0.60 → 0.35',
    },
  };
}

// --- 世界 ↔ 一期 ---------------------------------------------------------------------------
// The city (world.html) shows each question on its card and runs a short version of
// the same flow (推演 → 锁进保险箱 → 开奖). world-link.js keeps a period per city
// question so this page is the detail view of that card, and turns periods started
// here into the city's 「你出的题」. Both sides read the same numbers.

export const WORLD_DUE = '2026-11-01';
export const WORLD_BINS = ['大跌', '小跌', '小涨', '大涨'];
const LAYER_BY_LABEL = { 行为: 'behavior', 关系: 'relation', 编排: 'orchestration', 时序: 'timing' };
const argmaxOf = (v) => v.indexOf(Math.max(...v));

function pinTo(sim, target) {
  const last = sim.converge[sim.converge.length - 1];
  const n = sim.converge.length;
  sim.converge = sim.converge.map((c, k) => c.map((x, i) => Math.max(0, Math.round((x + (target[i] - last[i]) * ((k + 1) / n)) * 1000) / 1000)));
  sim.dist = target.slice();
  sim.heavy = argmaxOf(target);
  const top = Math.max(...target);
  sim.error = Math.round(Math.sqrt((top * (1 - top)) / PATHS) * 1000) / 1000;
  const w = sim.winners.reduce((a, b) => a + b, 0);
  const ti = argmaxOf(target);
  if (argmaxOf(sim.winners) !== ti) { const m = Math.max(...sim.winners); const mi = argmaxOf(sim.winners); sim.winners[mi] = sim.winners[ti]; sim.winners[ti] = m; }
  sim.winners = sim.winners.map((x) => Math.round((x / w) * PATHS));
}

/** A consensus distribution whose Brier on the actual bin equals the city's 大众 number. */
function consensusFor(cons, actual) {
  const x = Math.max(0.05, Math.min(0.9, 1 - Math.sqrt((3 * Number(cons)) / 4)));
  const r = Math.round(((1 - x) / 3) * 1000) / 1000;
  const c = [r, r, r, r];
  c[actual] = Math.round((1 - 3 * r) * 1000) / 1000;
  return c;
}

const specOf = (QD, k) => { const row = (QD.spec || []).find((x) => x[0] === k); return row ? row[1] : ''; };

/** The city's question → a preset this module can simulate and settle. */
function presetFromWorld(QD, bins) {
  const top = argmaxOf(QD.pf);
  const shocks = (QD.ev || []).filter((e) => e[0] > 0 && e[0] < DAYS).map(([day, text]) => {
    const t = text.replace(/^D\d+\s*/, '');
    const against = /唱反调|唱空|做空|反着|反向|大跌|赎回|变少|你们想多了/.test(t);
    return { day, bin: against ? (top + 2) % 4 : top, s: against ? 0.22 : 0.3, text: t, kol: /KOL/.test(t) ? `「${t.replace(/^.*?[：:]/, '').slice(0, 16)}」` : `「${t.slice(0, 12)}…」` };
  });
  if (shocks.length) shocks[Math.min(2, shocks.length - 1)].big = true;
  const layer = LAYER_BY_LABEL[QD.aLayer];
  return {
    id: 'world', question: QD.title, bins, actual: QD.actual, actualText: `落在「${bins[QD.actual]}」`,
    falsify: `如果到期前出现和「${bins[top]}」方向相反的重大消息（比如官方数据大幅修正），这期判断作废`,
    shocks, attribution: QD.hit || !layer ? null : { layer, why: QD.aText, fix: '下期签这一层的要附上反面证据，按这次猜错的程度，少跟着别人跑。' },
  };
}

/** Period for one city question (q1–q4). Stage starts at 'sim': the city's questions are already 立项. */
export async function worldPeriod(qid, QD, org, roster) {
  const bins = QD.bins || (specOf(QD, '四个选项') ? specOf(QD, '四个选项').split(/\s*·\s*/) : WORLD_BINS);
  const p = await newPeriod(org);
  p.id = 'w_' + qid + '_' + String(QD.hash).slice(0, 6);
  p.world = { qid, hash: QD.hash };
  // 第 1 期's built-in questions show fixed odds on the card; later periods' questions
  // (civ-topics.js) bring their own news and crowd, and the AI odds are whatever the run gives
  if (!QD.preset) p.target = QD.pf.slice();
  p.presetData = QD.preset || presetFromWorld(QD, bins);
  if (roster) p.roster = roster.map((r) => ({ ...r }));
  if (QD.civPeriod) p.civPeriod = QD.civPeriod;
  if (qid === 'q4') p.worldQ = QD;
  Object.assign(p.topic, {
    preset: 'world', question: QD.title, bins, due: QD.due || WORLD_DUE,
    source: specOf(QD, '数据从哪来') || specOf(QD, '数据源') || '公开数据', rule: specOf(QD, '怎么算') || specOf(QD, '取数规则') || '到期日按公开数据取数',
    consensus: QD.preset ? QD.preset.consensus.slice() : consensusFor(QD.cons, QD.actual),
  });
  await lockTopic(p);
  return p;
}

/** A period started outside the city → its 「你出的题」 (the shape world.html's userQ uses). */
export async function toUserQ(p) {
  if (p.worldQ) return p.worldQ;
  const preset = presetOf(p);
  let dist = p.sim && p.sim.dist;
  if (!dist) { const c = JSON.parse(JSON.stringify(p)); await simulate(c); dist = c.sim.dist; }
  const pf = dist.map((x) => Math.round(x * 100));
  pf[argmaxOf(pf)] += 100 - pf.reduce((a, b) => a + b, 0);
  const k = preset.actual;
  const br = dist.reduce((s, x, i) => s + (x - (i === k ? 1 : 0)) ** 2, 0);
  const cons = p.topic.consensus.reduce((s, x, i) => s + (x - (i === k ? 1 : 0)) ** 2, 0);
  const hit = argmaxOf(dist) === k && br < cons;
  const at = preset.attribution;
  const L = at ? LAYERS.find((l) => l.id === at.layer) : null;
  return {
    title: p.topic.question, pf, actual: k, hit, brier: br.toFixed(2), cons: cons.toFixed(2), hash: p.topic.hash, mine: true, bins: p.topic.bins,
    spec: [['看什么', p.topic.question], ['数据从哪来', p.topic.source], ['怎么算', p.topic.rule], ['哪天开奖', p.topic.due], ['四个选项', p.topic.bins.join(' · ')], ['由谁来算', `${p.org.name}（指纹 ${p.org.fingerprint}）`]],
    ev: [[0, '你出的题规则已锁定，开奖前谁都改不了。点下面的按钮，看 AI 们怎么判断。'], ...preset.shocks.map((s) => [s.day, `D${s.day} ${s.text}`]), [20, 'D20 收盘：把这 20 天重演 200 遍取平均，四个选项的可能性出来了。']],
    attrLabel: hit ? '' : '看这次为什么没命中（复盘）→', aTitle: hit ? '' : '你出的这道题 AI 没猜中', aLayer: L ? L.label : (hit ? '' : '行为'),
    aText: hit ? '' : (at ? at.why : '错在行为层：多数参与者对消息反应过度，判断方向和最终结果不一致。'),
  };
}
