// 档案馆 · the real organisations, and 提问 · 推演 with any of them.
//
// org.html's strip and file came from v5's story table (nine founders + a made-up 「趋势基金
// v2」, 做空者 always 正在出局). build.mjs now asks window.LiteArchive.orgs() instead: the
// organisations you built (ontology.js, kept in this browser) first, then the city's roster
// (civ.js) — the living, the descendants and newcomers 演化 brought in, the wound up — each in
// the table's shape, so the page renders them unchanged. The v5 rows stay as the look an
// institution inherits (a descendant looks like its root).
//
// Below the overview, #lite-ask (build.mjs adds the empty slot) lets you run one of this
// period's questions with the selected organisation and then question it about that run,
// with the same engine (period.js simulate) and the same answers (sandbox.js) as the city.
// Runs started here are kept apart (loka.lite.archiveRuns.v1), so the city's own run of a
// question — its card, its envelope — is never replaced from the archive.

import { availableOrgs, loadPeriods, savePeriod, worldPeriod, simulate, reroll, sealChecks, seal, LAYERS, VENDORS, FORMULAS } from './period.js';
import { civ, rosterForRun, isUser, RULES, syncUserOrgs, questions as civQuestions } from './civ.js';
import { dayPositions, askList, answer, rosterOf, shortBins } from './sandbox.js';
import { TEMPLATES } from './ontology.js';
import { CITY_QS } from './city-qs.js';
import { acc as accOf } from './settle-view.js';   // 准确度 the way the wall and 我的 show it

const ORG_KEY = 'loka.lite.activeOrg.v1';
const RUNS_KEY = 'loka.lite.archiveRuns.v1';
const PINK = ['#FF3D8B', '#E0306F', '#B8265A'];
const r0 = (x) => Math.round(x);
const signed = (x) => (x > 0 ? '+' : '') + r0(x);
const md = (iso) => { const d = new Date(iso); return isNaN(d) ? '' : `${d.getMonth() + 1}/${d.getDate()}`; };
const activeId = () => { try { return localStorage.getItem(ORG_KEY) || ''; } catch (e) { return ''; } };
const userKey = (o) => 'U:' + o.ontology_id;
const argmax = (v) => v.indexOf(Math.max(...v));

function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'class') e.className = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  kids.flat().forEach((k) => k != null && k !== false && e.append(k.nodeType ? k : document.createTextNode(String(k))));
  return e;
}

// --- the city's record --------------------------------------------------------------------------
const lastPnl = (c, id) => { const h = c.history[c.history.length - 1]; return h && h.pnl[id] != null ? h.pnl[id] : 0; };
function lossStreak(c, id) {
  let n = 0;
  for (let i = c.history.length - 1; i >= 0; i--) { const v = c.history[i].pnl[id]; if (v == null || v >= 0) break; n++; }
  return n;
}
function trades(c, id) {
  const t = c.history.flatMap((h) => (h.trades && h.trades[id]) || []);
  return { n: t.length, won: t.filter((x) => x.win > 0).length, pnl: t.reduce((s, x) => s + x.win, 0) };
}
/** The latest run of this period's questions in the city that this organisation took part in. */
function cityRun(fits) {
  return loadPeriods().filter((p) => p.world && p.sim && fits(p)).pop() || null;
}

// --- the file of one institution (the city's roster) ----------------------------------------------
function instEntry(r, c, base) {
  const b = base[r.id] || base[r.base] || base.MER || Object.values(base)[0];
  const F = FORMULAS[r.f] || { name: '', rule: '' };
  const dead = !!r.died;
  const parent = r.parent ? (c.roster.find((x) => x.id === r.parent) || { name: r.parent }).name : '';
  const fresh = !dead && r.born > 0 && r.born === c.history.length;
  const cap = r0(r.capital);
  const pnl = lastPnl(c, r.id);
  const streak = lossStreak(c, r.id);
  const t = trades(c, r.id);
  const lived = Math.max(0, (dead ? r.died : c.history.length) - (r.born || 0));
  const run = cityRun((p) => rosterOf(p).some((x) => x.id === r.id));
  const end = run ? dayPositions(run, 20)[r.id] : null;
  const acted = run ? Array.from({ length: 20 }, (_, i) => [i + 1, dayPositions(run, i + 1)[r.id]]).filter(([, x]) => x && !x.quiet && !x.out) : [];
  const path = b.path.map((s) => s.slice());
  if (end) path[2] = ['D20', '定下本期仓位', `按公式「${F.name}」，${end.text}`];
  path[5] = ['开奖', '开奖后重新洗牌', dead ? `本金跌破清盘线 ${RULES.windUp} · 出局` : !c.history.length ? '还没开过奖' : pnl >= 0 ? '赚了 · 本金调高' : '亏了 · 本金调低'];
  const products = b.products.map((p) => p.slice());
  products[0] = ['亏太多就强制减仓', dead ? '已触发 · 禁止再买' : '通过', dead ? 0 : 1];
  return {
    ...b,
    name: r.name,
    code: base[r.id] ? b.code : 'ORG-' + r.id.toUpperCase(),
    kind: r.outsider ? `外来者 · ${r.en}` : parent ? `后代 · ${parent}` : b.kind,
    status: dead ? `已清盘 · 第 ${r.died} 期` : fresh ? '新入驻' : '运营中',
    note: '想法：' + F.rule,
    origin: r.outsider ? `第 ${r.born} 期入场的外来者 · 公式「${F.name}」`
      : parent ? `第 ${r.born} 期由${parent}复制而来${r.mutation ? ' · ' + r.mutation : ''}`
        : `第一批入驻的 AI · 公式「${F.name}」`,
    rate: r0(pnl), rev: cap, lv: Math.min(9, 1 + lived), exp: Math.min(100, cap / 2),
    chip1: `已过 ${lived} 期`, chip2: `累计盈亏 ${signed(t.pnl)}`, chip2Label: '累计盈亏', chip2Value: signed(t.pnl),
    keep: t.n ? `${r0((t.won / t.n) * 100)}%` : '—', alive: `${lived} 期`, crisis: dead, dead, mine: false,
    stage: run ? (c.history.length ? 6 : 3) : 2,
    products, path,
    decisions: acted.length ? acted.slice(-3).map(([d, x]) => [`D${d}`, '下单', x.text, '已执行']) : b.decisions,
    grad: [
      ['猜中率 · 过半', t.n ? `${r0((t.won / t.n) * 100)}%` : '—', t.n && t.won * 2 >= t.n ? 1 : 0],
      [`本金 / 清盘线 ${RULES.windUp}`, String(cap), cap >= RULES.windUp ? 1 : 0],
      ['上一期盈亏', c.history.length ? signed(pnl) : '—', pnl >= 0 ? 1 : 0],
      ['连续亏损期数', `${streak} / 2`, streak < 2 ? 1 : 0],
    ],
    rolesTitle: '四个岗位 · AI 模型扮演角色，规矩提前写死',
    pathTitle: `本期在做什么 · 第 ${c.period} 期`,
  };
}

// --- the file of one organisation you built (its ontology) ---------------------------------------
function userEntry(o, c, base) {
  const r = c.roster.find((x) => x.id === userKey(o));
  const body = o.body;
  const posLabel = (id) => (body.positions[id] ? body.positions[id].label : id);
  const tmpl = TEMPLATES.find((t) => t.id === o.template) || TEMPLATES[0];
  const ps = loadPeriods().filter((p) => p.org && p.org.ontology_id === o.ontology_id);
  const settled = ps.filter((p) => p.settle);
  const acc = settled.length ? r0(settled.reduce((s, p) => s + accOf(p.settle.scores.brier), 0) / settled.length) : null;
  const hits = settled.filter((p) => p.settle.hit).length;
  const keep = settled.length ? `${r0((hits / settled.length) * 100)}%` : '—';
  const run = ps.filter((p) => p.sim).pop() || null;
  const cap = r0(r ? r.capital : RULES.start);
  const pnl = r ? lastPnl(c, r.id) : 0;
  const streak = r ? lossStreak(c, r.id) : 0;
  const dead = !!(r && r.died);
  const lived = r ? Math.max(0, (dead ? r.died : c.history.length) - (r.born || 0)) : 0;
  const acts = Object.values(body.actions);
  const roles = Object.entries(body.positions).sort((a, b) => b[1].rank - a[1].rank).slice(0, 6).map(([id, pos]) => {
    const duty = acts.filter((a) => a.executable_by.includes(id)).map((a) => a.label);
    return [pos.label, 'AI 模型', duty.length ? '负责：' + duty.join('、') : '这一版没有分到动作'];
  });
  const lines = run ? run.sim.days.flatMap((d) => (d.chain || []).map((x) => [d, x])) : [];
  const shown = [...lines.filter(([, x]) => x.blocked), ...lines.filter(([d, x]) => !x.blocked && d.shock)].slice(0, 3);
  return {
    ...(base.MER || Object.values(base)[0]),
    name: o.name,
    code: o.demo ? 'ORG-DEMO' : 'ORG-' + String(o.fingerprint || o.ontology_id).slice(0, 6).toUpperCase(),
    kind: o.demo ? '模板 · 演示用' : `${tmpl.name} · 你建的`,
    status: dead ? `已清盘 · 第 ${r.died} 期` : o.demo ? '演示模板' : '我的组织',
    note: '想法：' + tmpl.desc,
    origin: o.demo ? '城里自带的演示组织，用「投资机构」模板，没建组织也能先跑一遍'
      : `${md(o.published_at)} 发布 · 审核人 ${o.reviewer || '我'} · 设定指纹 ${o.fingerprint}`,
    roof: PINK, rate: r0(pnl), rev: cap, lv: Math.min(9, 1 + settled.length), exp: Math.min(100, settled.length * 25),
    expNote: '每开奖一题，经验加一格',
    chip1: `参与过 ${ps.length} 道题`, chip2: `累计准确度 ${acc == null ? '—' : acc}`,
    keep, alive: `${lived} 期`, crisis: dead, dead, mine: true, ai: lines.length, listed: false,
    roles,
    products: Object.values(body.checks).map((k) => [k.message, k.enabled === false ? '已关闭' : `管「${(body.actions[k.on] || { label: k.on }).label}」`, k.enabled === false ? 0 : 1]),
    path: acts.slice(0, 6).map((a, i) => [`第 ${i + 1} 步`, a.label, a.executable_by.map(posLabel).join('、') + (a.irreversible ? ' · 做了不能撤回' : '')]),
    stage: run ? acts.slice(0, 6).length : 0,
    decisions: shown.length ? shown.map(([d, x]) => [`D${d.day}`, x.who, `${x.act}：${x.text}`, x.blocked ? '被规矩否决' : '已执行'])
      : [['—', '系统', '还没推演过：在上面「推演」里跑一道题', '待开始']],
    grad: [
      ['累计准确度 · 高于 70 分', acc == null ? '—' : String(acc), acc != null && acc >= 70 ? 1 : 0],
      ['猜中率', keep, settled.length && hits * 2 >= settled.length ? 1 : 0],
      [`本金 / 清盘线 ${RULES.windUp}`, String(cap), cap >= RULES.windUp ? 1 : 0],
      ['连续亏损期数', `${streak} / 2`, streak < 2 ? 1 : 0],
    ],
    rolesTitle: `${roles.length} 个岗位 · 你写下的分工`,
    pathTitle: '这个组织怎么运转 · 每一步按写死的规矩走',
  };
}

/** The archive's organisations, keyed as the city keys them (U:<ontology id> for yours). */
let cache = { key: null, out: null };
function orgs(base) {
  // the page asks on every render (a toast is a render): rebuild only when the record changed
  const raw = (k) => { try { return localStorage.getItem(k) || ''; } catch (e) { return ''; } };
  const key = [raw('loka.lite.civ.v1'), raw('loka.lite.periods.v1'), raw('loka.lite.orgs.v1')].join('\u0001');
  if (cache.key === key && cache.out) return cache.out;
  const out = build(base);
  cache = { key: [raw('loka.lite.civ.v1'), raw('loka.lite.periods.v1'), raw('loka.lite.orgs.v1')].join('\u0001'), out };
  return out;
}
function build(base) {
  const c = civ();
  const mine = availableOrgs();
  syncUserOrgs(c, mine);
  const out = {};
  mine.forEach((o) => { out[userKey(o)] = userEntry(o, c, base); });
  c.roster.filter((r) => !isUser(r)).sort((a, b) => (!!a.died - !!b.died) || (a.born - b.born)).forEach((r) => { out[r.id] = instEntry(r, c, base); });
  return out;
}

/** Which file opens first: org.html#org=<key>, else the organisation the city is using. */
function initial(ORGS) {
  const m = location.hash.match(/org=([^&]+)/);
  const want = m ? decodeURIComponent(m[1]) : '';
  if (want && ORGS[want]) return want;
  const a = 'U:' + activeId();
  if (ORGS[a]) return a;
  return Object.keys(ORGS)[0];
}

window.LiteArchive = { orgs, initial };

// --- 提问 · 推演 -----------------------------------------------------------------------------
const ui = { key: '', qid: 'q1', post: '', log: [], busy: false, note: '', typing: false, typingNote: '', sealOpen: false, stamp: '' };

/** This period's questions: 第 1 期 the city's own (city-qs.js), later ones from civ-topics. */
function periodQs() { return civQuestions(civ()) || CITY_QS; }

function loadRuns() { try { const v = JSON.parse(localStorage.getItem(RUNS_KEY) || '[]'); return Array.isArray(v) ? v : []; } catch (e) { return []; } }
function saveRun(entry) {
  const list = loadRuns().filter((x) => !(x.key === entry.key && x.qid === entry.qid && x.hash === entry.hash));
  list.push(entry);
  // runs carry their 20 days; keep the last few
  try { localStorage.setItem(RUNS_KEY, JSON.stringify(list.slice(-6))); } catch (e) { /* storage full or private mode */ }
}

const isMine = (key) => key.startsWith('U:');
const orgOf = (key) => availableOrgs().find((o) => userKey(o) === key) || null;
const runOrg = (key) => orgOf(key) || availableOrgs().find((o) => o.ontology_id === activeId()) || availableOrgs()[0];
const fits = (key) => (p) => (isMine(key) ? p.org && userKey(p.org) === key : rosterOf(p).some((x) => x.id === key));

/**
 * The envelope one of your organisations sealed for this question here (one per organisation
 * and question: no re-running until a run looks good). It sits in the periods with an
 * archive tag and no world tag, so the city's cards, its 保险箱 and its 演化 never see it.
 */
function sealedFor(key, qid) {
  const QD = periodQs()[qid];
  if (!QD) return null;
  return loadPeriods().find((p) => p.archive && p.archive.key === key && p.archive.qid === qid && p.archive.hash === QD.hash && p.envelope) || null;
}

/** The run to talk about: one started here, else the envelope sealed here, else the city's own run. */
function runFor(key, qid) {
  const QD = periodQs()[qid];
  if (!QD) return null;
  const own = loadRuns().filter((x) => x.key === key && x.qid === qid && x.hash === QD.hash).pop();
  if (own) return { p: own.p, from: 'archive' };
  const env = sealedFor(key, qid);
  if (env) return { p: env, from: 'sealed' };
  const city = loadPeriods().find((p) => p.world && p.world.qid === qid && p.world.hash === QD.hash && p.sim && fits(key)(p));
  return city ? { p: city, from: 'city' } : null;
}

async function runQuestion(again, keepLog) {
  const key = ui.key;
  const QD = periodQs()[ui.qid];
  if (!QD || ui.busy) return;
  ui.busy = true; ui.note = ''; render(true);
  try {
    const cur = runFor(key, ui.qid);
    let p;
    if (again && cur && cur.from === 'archive') { p = cur.p; await reroll(p); }
    else {
      p = await worldPeriod(ui.qid, QD, runOrg(key), rosterForRun(civ()));
      p.id = 'a_' + ui.qid + '_' + Math.random().toString(16).slice(2, 8);
      delete p.world;   // not the city's run of this question
      p.archive = { key, qid: ui.qid, hash: QD.hash };
      await simulate(p);
    }
    saveRun({ key, qid: ui.qid, hash: QD.hash, at: Date.now(), p });
    if (!keepLog) ui.log = [];
  } catch (e) {
    console.error(e);
    ui.note = '这次没跑起来，再试一次';
  }
  ui.busy = false;
  render(true);
}

// --- the chat -------------------------------------------------------------------------------------
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
// questions about who it is and how it works need no run; anything about the question does
const ABOUT = /你是谁|介绍|你好|您好|嗨|hello|^hi\b|负责|做什么|干什么|干嘛|怎么下单|公式|规矩|规则/i;

/** Who you are talking to: { name, avatar, sub, hello } (a post of yours, or an institution). */
function speaker(key, run) {
  const c = civ();
  if (isMine(key)) {
    const org = orgOf(key);
    if (!org) return { name: key, avatar: '?', sub: '', hello: '' };
    const body = org.body;
    const posId = Object.keys(body.positions).find((id) => body.positions[id].label === ui.post);
    const duty = Object.values(body.actions).filter((a) => a.executable_by.includes(posId)).map((a) => a.label);
    const rules = Object.values(body.checks).filter((k) => k.enabled !== false && duty.includes((body.actions[k.on] || {}).label)).map((k) => k.message);
    return {
      name: `${org.name} · ${ui.post}`, avatar: ui.post.slice(0, 1), mine: true,
      sub: duty.length ? `负责：${duty.join('、')}` : '这一版没有分到动作',
      duty, rules,
      hello: `我是${org.name}的「${ui.post}」${duty.length ? `，负责${duty.join('、')}` : ''}。我按组织写死的规矩做事${rules.length ? `，比如「${rules[0]}」` : ''}。`
        + (run ? '这道题已经推演过了，可以问我这一版里做了什么、为什么。' : '想问这道题的话直接问，我先把它推演一遍再回答。'),
    };
  }
  const r = c.roster.find((x) => x.id === key) || { name: key, f: 'fund' };
  const F = FORMULAS[r.f] || { name: '', rule: '' };
  const parent = r.parent ? (c.roster.find((x) => x.id === r.parent) || { name: r.parent }).name : '';
  const end = run ? dayPositions(run.p, 20)[key] : null;
  return {
    name: r.name, avatar: r.name.slice(0, 1), F, dead: !!r.died, died: r.died,
    sub: `公式「${F.name}」 · ${F.rule}`,
    hello: r.died ? `${r.name}已在第 ${r.died} 期清盘离场，不再参与新的推演。`
      : `你好，我是${r.name}${parent ? `，${parent}的后代` : r.outsider ? '，外来者' : ''}。我只按一个公式下单：${F.rule}。`
        + (end && !end.out ? `这道题到第 20 天，我${end.text}。想问什么都可以。` : '想问这道题的话直接问，我先把它推演一遍再回答。'),
  };
}

/** Answers that need no run: who it is, what it does, which rules bind it. */
function aboutAnswer(sp, q) {
  if (sp.mine) {
    if (/规矩|规则/.test(q)) return sp.rules.length ? `管着我的规矩：${sp.rules.map((x) => `「${x}」`).join('、')}。这些是写死的，我说了不算。` : '没有哪条规矩直接管我这一步，但整条流程的检查我也得过。';
    return `${sp.sub}。每一步都要过组织写死的规矩，推演时哪天被拦下，我都会照实说。`;
  }
  if (/公式|怎么下单|规矩|规则/.test(q)) return `我只有一个公式：${sp.F.rule}。不看别的，公式说怎么做就怎么做。`;
  return `${sp.name}，城里的一家 AI 机构。我的打法叫「${sp.F.name}」：${sp.F.rule}。每期开奖后按盈亏结算本金，跌破清盘线 ${RULES.windUp} 就出局。`;
}

async function ask(text) {
  const q = String(text || '').trim();
  if (!q || ui.typing || ui.busy) return;
  const key = ui.key;
  ui.log.push({ role: 'me', text: q });
  ui.typing = true; ui.typingNote = '';
  render(true);
  let run = runFor(key, ui.qid);
  if (!run && !ABOUT.test(q)) {
    ui.typingNote = '先把这道题推演一遍…';
    render(true);
    await runQuestion(false, true);
    run = runFor(key, ui.qid);
  }
  const who = isMine(key) ? 'pos:' + ui.post : key;
  const reply = run ? answer(run.p, who, q) : aboutAnswer(speaker(key, null), q);
  ui.typingNote = '';
  render(true);
  await wait(350 + Math.min(900, reply.length * 6));
  if (ui.key !== key) return;   // switched to another organisation meanwhile
  ui.typing = false;
  ui.log.push({ role: 'it', text: reply });
  ui.log = ui.log.slice(-16);
  render(true);
}

function resultView(key, run) {
  const p = run.p;
  const bins = shortBins(p);
  const pct = p.sim.dist.map((x) => r0(x * 100));
  const top = argmax(pct);
  const bars = el('div', { class: 'ar-bars' }, bins.map((b, i) => el('div', { class: 'ar-bar' + (i === top ? ' top' : '') },
    el('span', {}, b), el('i', {}, el('b', { style: `width:${pct[i]}%` })), el('em', {}, pct[i] + '%'))));
  let focus, moments;
  if (isMine(key)) {
    const lines = p.sim.days.flatMap((d) => (d.chain || []).map((x) => [d, x]));
    const blocked = lines.filter(([, x]) => x.blocked);
    focus = `最看好「${bins[p.sim.heavy]}」${blocked.length ? `，${blocked.length} 步被规矩拦下` : '，每一步都在规矩里'}`;
    moments = [...blocked, ...lines.filter(([d, x]) => !x.blocked && d.shock)].slice(0, 3)
      .map(([d, x]) => el('li', { class: x.blocked ? 'blocked' : '' }, el('b', {}, `D${d.day}`), `${x.who}：${x.text}`));
  } else {
    const end = dayPositions(p, 20)[key];
    focus = end ? (end.out ? '这一版没有参与' : `第 20 天${end.text}`) : '';
    moments = Array.from({ length: 20 }, (_, i) => [i + 1, dayPositions(p, i + 1)[key]]).filter(([, x]) => x && !x.quiet && !x.out).slice(-3)
      .map(([d, x]) => el('li', {}, el('b', {}, `D${d}`), x.text));
  }
  return el('div', { class: 'ar-result' },
    el('span', { class: 'ar-src' }, run.from === 'city' ? '城里的推演结果' : run.from === 'sealed' ? `已封存的那一版 · 第 ${(p.sim && p.sim.version) || 1} 版` : `档案馆推演 · 第 ${(p.sim && p.sim.version) || 1} 版`),
    bars,
    el('p', { class: 'ar-focus' }, focus),
    moments.length ? el('ol', { class: 'ar-moments' }, moments) : null);
}

// --- 封存 · 拆封 (your organisations only) -----------------------------------------------------------
// The same 四层签字 as the city's 封存台 (period.js sealChecks): four layers signed, by more than
// one model vendor. The envelope counts for that organisation's own record (档案 · 我的), never
// for the city's 演化: city and company each keep their own evolution.
const daysLeft = (due) => Math.max(0, Math.ceil((new Date(due + 'T00:00:00').getTime() - Date.now()) / 86400000));
const refreshPage = () => { const app = window.dcApp; if (app && app.setState) app.setState({}); };

async function sealRun(key, run) {
  const p = run.p;
  if (!sealChecks(p).every((x) => x.ok) || sealedFor(key, ui.qid)) return;
  await seal(p);
  savePeriod(p);
  // the working copy is now the envelope
  try { localStorage.setItem(RUNS_KEY, JSON.stringify(loadRuns().filter((x) => !(x.key === key && x.qid === p.archive.qid && x.hash === p.archive.hash)))); } catch (e) { /* ignore */ }
  ui.sealOpen = false;
  render(true);
  refreshPage();   // the 信封墙 and the file's record read the periods
}

function sealDesk(key, run) {
  const p = run.p;
  const checks = sealChecks(p);
  const ok = checks.every((x) => x.ok);
  const signed = p.seal.signatures.filter((x) => x.signed);
  const keep = () => { saveRun({ key, qid: ui.qid, hash: p.archive.hash, at: Date.now(), p }); render(true); };
  return el('div', { class: 'ar-seal' },
    el('div', { class: 'ar-seal-h' }, el('b', {}, '四层签字'), el('span', {}, `${signed.length} / 4 层 · 签齐、来自不同厂商才能锁`)),
    p.seal.signatures.map((sg) => {
      const L = LAYERS.find((l) => l.id === sg.layer);
      return el('div', { class: 'ar-sig' + (sg.signed ? ' on' : '') },
        el('span', { class: 'ar-sig-l' }, el('b', {}, `${L.label}层`), el('small', {}, L.desc)),
        el('select', { class: 'ar-sel', 'aria-label': `${L.label}层用哪家模型签`, onchange: (e) => { sg.vendor = e.target.value; keep(); } },
          VENDORS.map((v) => el('option', { value: v, selected: v === sg.vendor ? true : null }, v))),
        el('button', { type: 'button', class: 'ar-sig-b', onclick: () => { sg.signed = !sg.signed; keep(); } }, sg.signed ? '撤回' : '签字'));
    }),
    el('div', { class: 'ar-gates' }, checks.map((x) => el('div', { class: 'ar-gate ' + (x.ok ? 'ok' : 'no') },
      el('i', {}, x.ok ? '✓' : '✕'), el('span', {}, x.text, !x.ok ? el('small', {}, x.why) : null)))),
    el('div', { class: 'ar-row' },
      !ok ? el('button', { type: 'button', class: 'nte-pill w sm', onclick: () => { p.seal.signatures.forEach((sg, i) => { sg.signed = true; sg.vendor = VENDORS[i]; }); keep(); } }, '演示：四家不同厂商各签一层') : null,
      el('button', { type: 'button', class: 'nte-pill y sm', disabled: !ok, onclick: () => sealRun(key, run) }, ok ? '锁进保险箱' : '条件不满足，按不下去')));
}

/** The envelope this organisation sealed for the question: locked until its day, then its result. */
function sealedCard(env) {
  const open = !!env.settle;
  const bins = shortBins(env);
  const left = daysLeft(env.topic.due);
  return el('div', { class: 'ar-env' + (open ? ' open' : '') },
    el('div', { class: 'ar-env-h' }, el('b', {}, open ? '已开奖' : '已锁进保险箱'),
      el('span', { class: 'nte-chip ' + (open ? (env.settle.hit ? 'y' : 'r') : '') }, open ? (env.settle.hit ? '猜中' : '没猜中') : `${env.topic.due.slice(5).replace('-', '/')} 当众打开`)),
    open ? el('span', { class: 'ar-env-r' }, `落在「${bins[env.settle.actual]}」 · AI 准确度 ${accOf(env.settle.scores.brier)}`)
      : el('span', { class: 'ar-env-r' }, left ? `还有 ${left} 天到期 · 到期在信封墙里拆封核对` : '已经到期，可以在信封墙里拆封核对'),
    el('span', { class: 'ar-env-k' }, '防伪码'),
    el('span', { class: 'ar-env-hash' }, env.envelope.hash.slice(0, 32) + '…'),
    el('a', { class: 'nte-pill w sm', href: `#report-${env.id}` }, open ? '看开奖报告 ↑' : '去信封墙看这个信封 ↑'));
}

const SEND_ICON = '<svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><path d="M10 16V4M4.5 9.5 10 4l5.5 5.5" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';

function sealBlock(key, mine, run) {
  if (!mine) return run ? [el('p', { class: 'ar-empty' }, '城里机构的战绩算在城里的文明演化里，档案馆只推演、提问，不封存。')] : [];
  const env = sealedFor(key, ui.qid);
  if (env) return [sealedCard(env), run && run.from === 'archive' ? el('p', { class: 'ar-empty' }, '这道题已经封存过一个信封，重新推演只是试算，不能再封存。') : null];
  if (!run || run.from !== 'archive') return run ? [el('p', { class: 'ar-empty' }, '这是城里的推演结果。想锁进你组织自己的保险箱，先在档案馆推演一遍。')] : [];
  return ui.sealOpen ? [sealDesk(key, run)]
    : [el('button', { type: 'button', class: 'nte-pill y sm ar-seal-go', onclick: () => { ui.sealOpen = true; render(true); } }, '满意，锁进保险箱'),
      el('p', { class: 'ar-empty' }, '每个组织每道题只能封存一次。封存后到期拆封核对，成绩只算进这个组织自己的战绩，不进城里的文明演化。')];
}

function render(force) {
  const slot = document.getElementById('lite-ask');
  const key = window.LiteArchiveSel;
  if (!slot || !key) return;
  if (key !== ui.key) { ui.key = key; ui.log = []; ui.note = ''; ui.post = ''; ui.typing = false; ui.sealOpen = false; force = true; }
  const env0 = sealedFor(key, ui.qid);
  const stamp = env0 ? env0.id + (env0.settle ? 's' : '') : '';
  if (stamp !== ui.stamp) { ui.stamp = stamp; force = true; }
  if (!force && slot.childElementCount) return;
  const c = civ();
  const mine = isMine(key);
  const org = mine ? orgOf(key) : null;
  const QS = periodQs();
  if (!QS[ui.qid]) ui.qid = Object.keys(QS)[0];
  const posts = org ? Object.values(org.body.positions).sort((a, b) => b.rank - a.rank).map((x) => x.label) : [];
  if (mine && !posts.includes(ui.post)) ui.post = posts[0] || '';
  const sp0 = speaker(key, null);
  const run = sp0.dead ? null : runFor(key, ui.qid);
  const sp = speaker(key, run);
  const orgName = org ? org.name : sp.name;
  const who = mine ? 'pos:' + ui.post : key;

  // left: the question and its run
  const side = el('div', { class: 'ar-side' },
    el('h3', {}, `第 ${c.period} 期的题`),
    sp.dead ? el('p', { class: 'ar-dead' }, `已在第 ${sp.died} 期清盘，不再参与新的推演。`) : [
      el('div', { class: 'ar-qs', role: 'group', 'aria-label': '选一道题' }, Object.entries(QS).map(([qid, q], i) => el('button', {
        type: 'button', class: 'ar-q' + (qid === ui.qid ? ' on' : ''), 'aria-pressed': qid === ui.qid ? 'true' : 'false',
        onclick: () => { if (qid === ui.qid) return; ui.qid = qid; ui.log = []; ui.sealOpen = false; render(true); },
      }, el('small', {}, `Q${i + 1}`), el('span', {}, q.title)))),
      el('div', { class: 'ar-row' },
        el('button', { type: 'button', class: 'nte-pill y sm', disabled: ui.busy, onclick: () => runQuestion(false) }, ui.busy ? '推演中…' : run ? '重新推演' : '推演这道题'),
        run && run.from === 'archive' ? el('button', { type: 'button', class: 'nte-pill w sm', disabled: ui.busy, onclick: () => runQuestion(true) }, '再跑一版') : null),
      ui.note ? el('p', { class: 'ar-dead' }, ui.note) : null,
      run ? resultView(key, run) : el('p', { class: 'ar-empty' }, '还没推演。直接提问也行，需要时会先推演一遍。'),
      ...sealBlock(key, mine, run),
    ]);

  // right: the chat
  const avatar = (txt, cls) => el('span', { class: 'ar-ava ' + cls, 'aria-hidden': 'true' }, txt);
  const itCls = mine ? 'pk' : 'y';
  const bubble = (m) => (m.role === 'me'
    ? el('div', { class: 'ar-msg me' }, el('p', {}, m.text))
    : el('div', { class: 'ar-msg it' }, avatar(sp.avatar, itCls), el('p', {}, m.text)));
  const thread = el('div', { class: 'ar-thread', 'aria-live': 'polite' },
    el('div', { class: 'ar-msg it' }, avatar(sp.avatar, itCls), el('p', {}, sp.hello)),
    ui.log.map(bubble),
    ui.typing ? el('div', { class: 'ar-msg it typing' }, avatar(sp.avatar, itCls), el('p', {}, ui.typingNote ? el('em', {}, ui.typingNote) : null, el('i'), el('i'), el('i'))) : null);
  const chips = sp.dead ? [] : run ? askList(run.p, who) : mine ? ['你负责什么？', '哪些规矩管着你？', '这道题你怎么看？'] : ['你是谁？', '你怎么下单？', '这道题你押哪个？'];
  const input = el('input', { type: 'text', class: 'ar-input', placeholder: sp.dead ? '它已经清盘离场' : `给${mine ? '「' + ui.post + '」' : sp.name}发消息…`, disabled: sp.dead, 'aria-label': '你的问题', enterkeyhint: 'send' });
  const sendBtn = el('button', { type: 'button', class: 'ar-send', 'aria-label': '发送', disabled: sp.dead || ui.typing || ui.busy });
  sendBtn.innerHTML = SEND_ICON;
  const send = () => { const v = input.value; input.value = ''; ask(v); };
  sendBtn.addEventListener('click', send);
  input.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.isComposing) send(); });
  const chat = el('div', { class: 'ar-chat' },
    el('div', { class: 'ar-chat-h' },
      avatar(sp.avatar, itCls + ' lg'),
      el('div', { class: 'ar-chat-id' }, el('b', {}, sp.name), el('span', {}, sp.sub)),
      mine && posts.length > 1 ? el('div', { class: 'ar-posts', role: 'tablist', 'aria-label': '问哪个岗位' }, posts.map((pl) => el('button', {
        type: 'button', role: 'tab', class: 'ar-post' + (pl === ui.post ? ' on' : ''), 'aria-selected': pl === ui.post ? 'true' : 'false',
        onclick: () => { if (pl === ui.post) return; ui.post = pl; ui.log = []; ui.typing = false; render(true); },
      }, pl))) : null),
    thread,
    chips.length ? el('div', { class: 'ar-chips' }, chips.map((q) => el('button', { type: 'button', class: 'ar-chip', disabled: ui.typing || ui.busy, onclick: () => ask(q) }, q))) : null,
    el('div', { class: 'ar-composer' + (sp.dead ? ' off' : '') }, input, sendBtn),
    el('span', { class: 'ar-foot' }, '回答都来自这道题的推演数据：每天的仓位、读到的消息、被哪条规矩拦下。'));

  // keep what was being typed and the focus across re-renders
  const prev = slot.querySelector('.ar-input');
  const draft = prev ? prev.value : '';
  const hadFocus = prev && document.activeElement === prev;
  slot.className = 'ar-panel';
  slot.replaceChildren(
    el('div', { class: 'ar-head' }, el('span', { class: 'nte-tab' }, el('i', { 'aria-hidden': 'true' }, '◆'), '提问 · 推演'), el('h2', {}, `和「${orgName}」聊聊这期的题`)),
    el('div', { class: 'ar-cols' }, side, chat));
  input.value = draft;
  if (hadFocus) input.focus();
  thread.scrollTop = thread.scrollHeight;
}

function start() {
  const app = window.dcApp;
  // the first render ran before this module: render again with the real organisations
  if (app && app.setState) app.setState({});
  render(true);
}
document.addEventListener('dc:render', () => render(false));
window.addEventListener('hashchange', () => { const app = window.dcApp; const m = location.hash.match(/org=([^&]+)/); if (app && m) app.setState({ sel: decodeURIComponent(m[1]) }); });
if (window.dcApp) start(); else document.addEventListener('dc:render', start, { once: true });
