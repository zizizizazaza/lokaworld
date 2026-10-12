// The 一期 flow inside the city. The city (world.html) already runs a short
// version — 开始推演 → 锁进保险箱 → 开奖 on the question card; this file gives each
// step its full content, in the city:
//
//   map      your organisation's HQ (its daily decision floats above it while the
//            AI run the 20 days, red when its own rules block a step) and the
//            保险箱 the envelopes fly into
//   推演台    side panel: the 20 days down the left, the selected day's five steps,
//            then the 200 runs averaging into the four odds (market side: exchange-sim.js)
//   封存台    replaces the card's 锁进保险箱 step: four layer signatures — not all four,
//            or one vendor, and the seal won't go — then a 「已锁进保险箱」 result popup
//   开奖      after the city's 开奖: the six checks tick through, then 「核对通过」 or
//            「第 N 步失败」 (the full report is in 档案馆: org-vault.js + settle-view.js)
//   保险箱    a quick look at the envelopes (the full wall is in 档案馆)
//
// Data and rules live in period.js (one period per city question, same numbers as
// the card). build.mjs exposes the card's questions as window.LiteQS, asks
// window.LiteLink for the envelope hash it shows, and adds two empty slots this
// file fills: #lite-qlink on the card and #lite-map on the map.

import {
  LAYERS, VENDORS, DAYS, PATHS, VERIFY_STEPS, loadPeriods, savePeriod, getPeriod, deletePeriod,
  availableOrgs, simulate, reroll, useVersion, sealChecks, seal, verify, worldPeriod, toUserQ,
} from './period.js';
import {
  ORGS, ORG_BY_KEY, FORMULAS, INST_DEFAULT, SIZES, dayPositions, divergence, mapActs, arcLinks, oddsAt,
  challengeOptions, versionDelta, askList, answer, formulaOf, shortBins, rosterOf, orgIn,
} from './sandbox.js';
import {
  civ, resetCiv, dayOf, stops as civStops, era as civEra, evolved, finished, miles as civMiles, questions as civQuestions,
  rosterForRun, snapshotAt, aliveOf, plotOf, PLOTS, CROWD, evolve as civEvolve, advance as civAdvance, formulaBoard, summary as civSummary,
  RULES, MAX_PERIOD, START_DAY, END_DAY, cityIdx, syncUserOrgs, reenter, isUser, instAlive,
} from './civ.js';
import { fingerprint } from './ontology.js';
import { BINS, QUESTIONS, setResult, resetPeriod, setPeriodQuestions } from './state.js';
import { stepsList, ceremony, failText, acc as accOf } from './settle-view.js';

const ORG_KEY = 'loka.lite.activeOrg.v1';
const RANK_W = { idle: 0, sim: 1, done: 2, sealed: 3, settled: 4 };
const rankP = (p) => (p.settle ? 4 : p.envelope ? 3 : p.sim ? 2 : 0);
// map positions (% of the city camera), in the 规则 · ontology quarter
const HQ = { l: 45.5, t: 87 };
const VAULT = { l: 34.5, t: 85 };   // clear of the question card's corner down to 1280 px wide
const BIN_COLORS = ['#8C939B', '#5DA9D6', '#FFD60A', '#FF8A5B'];
// the arcs on the map during a run (arcLinks): the news chain in ink, KOL's relay orange,
// the 散户 arriving late red, institutions trading at the 交易所 blue
const ARC_KIND = {
  report: { text: '出报告', col: '#111214', ink: '#FFFFFF' },
  news: { text: '消息', col: '#111214', ink: '#FFFFFF' },
  relay: { text: '转发', col: '#FF9F1C', ink: '#111214' },
  crowd: { text: '散户跟进', col: '#E8352A', ink: '#FFFFFF' },
  trade: { text: '下单', col: '#2E7FA6', ink: '#FFFFFF' },
  other: { text: '', col: '#111214', ink: '#FFFFFF' },
};

const comp = () => window.dcApp;
const say = (m) => { const a = comp(); if (a && a.say) a.say(m); };
const activeOrgId = () => { try { return localStorage.getItem(ORG_KEY) || ''; } catch (e) { return ''; } };
function activeOrg() {
  const orgs = availableOrgs();
  return orgs.find((o) => o.ontology_id === activeOrgId()) || orgs[0];
}
const pct = (x) => Math.round(x * 100) + '%';
const acc = accOf;
const daysLeft = (due) => Math.max(0, Math.ceil((new Date(due + 'T00:00:00').getTime() - Date.now()) / 86400000));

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
const SVGNS = 'http://www.w3.org/2000/svg';
function sv(tag, attrs = {}, ...kids) {
  const e = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  kids.flat().forEach((k) => k != null && e.append(k.nodeType ? k : document.createTextNode(String(k))));
  return e;
}

// --- current question ---------------------------------------------------------------------
// the city asks for the period many times per frame: parse storage only when it changed
let pcache = { raw: undefined, list: [] };
function periodsCached() {
  let raw = null;
  try { raw = localStorage.getItem('loka.lite.periods.v1'); } catch (e) { /* ignore */ }
  if (raw !== pcache.raw) pcache = { raw, list: loadPeriods() };
  return pcache.list;
}
const mirrorOf = (qid, QD) => periodsCached().find((p) => p.world && p.world.qid === qid && p.world.hash === QD.hash) || null;
const binsOf = (QD) => (QD.bins || BINS).map((b) => b.replace(/（.*）$/, ''));
function current() {
  const app = comp();
  const QS = window.LiteQS;
  if (!app || !QS) return null;
  const st = app.state;
  const qid = QS[st.qSel] ? st.qSel : 'q1';
  const QD = QS[qid];
  const qa = (st.Q || {})[qid] || {};
  return { app, st, qid, QD, ws: qa.stage || 'idle', day: qa.day || 0, p: mirrorOf(qid, QD) };
}

const mirrorFor = (qid) => { const QD = (window.LiteQS || {})[qid]; return QD ? mirrorOf(qid, QD) : null; };
window.LiteLink = {
  // 文明演化 (civ.js): the period's questions, the 文明日 timeline and its labels
  questions() { return civQuestions(civ()); },
  periodNo() { return civ().period; },
  stops() { return civStops(civ()); },
  era(d) { return civEra(d); },
  /** how built-up the city looks on 文明日 d (world.html's own 14 stops) */
  cityIdx(d) { return cityIdx(d); },
  miles() { return civMiles(civ()); },
  periodLabel() {
    const cv = civ();
    const app = comp();
    const n = civStops(cv).length;
    const di = app ? app.state.dayIdx : undefined;
    // a stop in the past on the timeline: say which moment it is
    if (di !== undefined && di < n - 1) return di === 0 ? '开局' : `第 ${di} 期结束`;
    return `第 ${cv.period} 期${evolved(cv) ? ' · 已演化' : ''}`;
  },
  /** map point of an institution that isn't one of the city's own nine (descendants, newcomers) */
  pt(k) {
    if (CROWD[k]) return CROWD[k];
    const r = civ().roster.find((x) => x.id === k); if (!r) return null; const pl = plotOf(r.plot); return pl ? [pl.l, pl.t] : null;
  },
  envHash(qid) { const p = mirrorFor(qid); return p && p.envelope ? p.envelope.hash : ''; },
  /** the card's numbers = this period's current version (and its settlement, once opened) */
  override(qid, QD) {
    const p = mirrorOf(qid, QD);
    if (!p || !p.sim) return null;
    const o = { pf: oddsAt(p, 20) };
    if (p.settle) { o.brier = p.settle.scores.brier.toFixed(2); o.cons = p.settle.scores.consensus.toFixed(2); o.hit = p.settle.hit; }
    return o;
  },
  /** card + exchange-board odds for the city's day (the run on days 1–19, the version's result after) */
  odds(qid, day, stage) {
    const p = mirrorFor(qid);
    if (!p || !p.sim || stage === 'idle') return null;
    return oddsAt(p, stage === 'sim' ? Math.max(1, day) : 20);
  },
  /** ③ on the map: what a few institutions did that day, each by its own formula */
  acts(qid, day) { const p = mirrorFor(qid); return p && p.sim && day > 0 ? mapActs(p, Math.min(day, DAYS)) : null; },
  /** ② on the map: who passed what to whom that day, from the run (null = the city's own) */
  links(qid, day) { const p = mirrorFor(qid); return p && p.sim && day > 0 ? arcLinks(p, Math.min(day, DAYS)) : null; },
  /** what passes along an arc, by its ends (arcLinks' cases): its tag and colour */
  arcKind(a, b) {
    if (a === 'LAB') return b === 'PRESS' ? ARC_KIND.report : ARC_KIND.news;
    if (a === 'PRESS') return ARC_KIND.relay;
    if (/^R\d$/.test(a)) return ARC_KIND.crowd;
    if (b === 'EXC') return ARC_KIND.trade;
    return ARC_KIND.other;
  },
  /** an arc's control point: bowed out from the straight line, to its upper side (to the left when it runs straight down) */
  arcCtrl(p, q) {
    const dx = q[0] - p[0], dy = q[1] - p[1];
    const len = Math.hypot(dx, dy) || 1;
    let nx = -dy / len, ny = dx / len;
    if (ny > 0) { nx = -nx; ny = -ny; }
    const k = Math.min(9, len * 0.22);
    return [(p[0] + q[0]) / 2 + nx * k, (p[1] + q[1]) / 2 + ny * k];
  },
  /** one tag per kind of arc shown, at the middle of its first arc (the same curve as world.html's arcOf) */
  arcTags(links, pt) {
    const seen = new Set();
    return links.map(([a, b]) => {
      const k = window.LiteLink.arcKind(a, b);
      if (!k.text || seen.has(k.text)) return null;
      seen.add(k.text);
      const p = pt(a), q = pt(b);
      const [mx, my] = window.LiteLink.arcCtrl(p, q);
      const x = (p[0] + 2 * mx + q[0]) / 4, y = (p[1] + 2 * my + q[1]) / 4;
      return { text: k.text, style: `left:${x.toFixed(2)}%;top:${y.toFixed(2)}%;background:${k.col};color:${k.ink}` };
    }).filter(Boolean);
  },
  /** after 开奖 a built-in question can still be run (and rerun) as long as it isn't sealed */
  canRun(qid) { const p = mirrorFor(qid); return !p || !p.envelope; },
  /** an institution's position on its chip and card */
  fav(k) {
    const c = current();
    if (!c || !c.p || !c.p.sim) return null;
    const x = dayPositions(c.p, c.ws === 'sim' ? Math.max(1, c.day) : 20)[k];
    return x ? x.text : null;
  },
};

const pending = new Set();
async function ensureMirror(qid, QD) {
  let p = mirrorOf(qid, QD);
  if (p || pending.has(qid + QD.hash)) return p;
  pending.add(qid + QD.hash);
  p = await worldPeriod(qid, QD, activeOrg(), rosterForRun(civ()));
  savePeriod(p);
  pending.delete(qid + QD.hash);
  return p;
}
function setStage(qid, stage) {
  const app = comp();
  const Q = { ...(app.state.Q || {}) };
  Q[qid] = { ...(Q[qid] || {}), stage, day: 20 };
  app.setState({ Q });
}

// --- city → period ------------------------------------------------------------------------
let busy = false;
async function pushFromCity() {
  const app = comp();
  const QS = window.LiteQS;
  if (!app || !QS || busy) return;
  busy = true;
  try {
    const st = app.state;
    const Q = st.Q || {};
    let touched = false;
    for (const qid of Object.keys(QS)) {
      const QD = QS[qid];
      const ws = (Q[qid] || {}).stage || 'idle';
      if (qid !== (st.qSel || 'q1') && ws === 'idle') continue;
      const p = await ensureMirror(qid, QD);
      if (!p) continue;
      const r = RANK_W[ws];
      let changed = false;
      if (r >= 1 && !p.sim) { await simulate(p); changed = true; }
      if (r >= 3 && !p.envelope) {   // sealed some other way (e.g. 开奖 caught up): four vendors sign
        p.seal.signatures = LAYERS.map((l, i) => ({ layer: l.id, vendor: VENDORS[i], signed: true }));
        await seal(p); changed = true;
      }
      if (r >= 4 && !p.settle) {
        const res = await verify(p);
        if (!res.failAt) { p.settle = { ...res, settled_at: new Date().toISOString() }; p.stage = 'settled'; } else p.lastFail = { failAt: res.failAt, steps: res.steps };
        changed = true;
        if (qid === (st.qSel || 'q1')) { const id = p.id; queueMicrotask(() => openPanel('settle', id)); }
      }
      if (changed) { savePeriod(p); touched = true; }
    }
    if (touched) { app.setState({}); renderMap(); }
  } finally { busy = false; }
}

// --- period → city (reload, other tabs, #q=…) ------------------------------------------------
async function pullIntoCity() {
  const app = comp();
  if (!app) return;
  const st = app.state;
  const patch = {};
  const raw = location.hash.replace(/^#/, '');
  const hp = new URLSearchParams(raw.includes('=') ? raw : '');
  // envelopes a company sealed in the archive (archive-link.js) are that company's own, not 「你出的题」
  const wp = hp.get('p') ? getPeriod(hp.get('p')) : null;
  const wantP = wp && !wp.archive ? wp : null;
  if (!st.userQ || (wantP && (!wantP.world || wantP.world.qid === 'q4') && st.userQ.hash !== (wantP.world ? wantP.world.hash : wantP.topic.hash))) {
    const src = wantP || loadPeriods().find((p) => !p.archive && p.topic.locked_at && (!p.world || p.world.qid === 'q4'));
    if (src) {
      const uq = await toUserQ(src);
      if (!src.world) { src.world = { qid: 'q4', hash: uq.hash }; src.worldQ = uq; savePeriod(src); }
      patch.userQ = uq;
    }
  }
  const QS = { ...(window.LiteQS || {}) };
  if (patch.userQ) QS.q4 = patch.userQ;
  const Q = { ...(st.Q || {}) };
  let qChanged = false;
  if (patch.userQ && st.userQ && st.userQ.hash !== patch.userQ.hash) { delete Q.q4; qChanged = true; }
  for (const qid of Object.keys(QS)) {
    const p = mirrorOf(qid, QS[qid]);
    if (!p) continue;
    const cur = Q[qid] || {};
    const ws = cur.stage || 'idle';
    if (ws === 'sim') continue;
    const pr = rankP(p);
    if (pr > RANK_W[ws]) {
      Q[qid] = { ...cur, stage: ['idle', 'sim', 'done', 'sealed', 'settled'][pr], day: 20 };
      const n = qid.slice(1);
      if (pr === 4 && QUESTIONS[n]) setResult(n, BINS[QUESTIONS[n].actual]);
      qChanged = true;
    }
  }
  if (qChanged) { patch.Q = Q; patch.guideOff = true; }
  if (hp.get('q') && hp.get('q') !== st.qSel) { patch.qSel = hp.get('q'); patch.qMin = false; }
  if (Object.keys(patch).length) app.setState(patch);
  if (raw === 'vault') openPanel('vault');
}

// --- the card slot ------------------------------------------------------------------------
function renderSlot() {
  const slot = document.getElementById('lite-qlink');
  const c = current();
  if (!slot || !c) return;
  const { qid, QD, ws, p } = c;
  const key = [qid, QD.hash, ws, ws === 'sim' ? Math.floor(c.day / 4) : '', p ? p.id + rankP(p) + p.org.ontology_id + 'v' + (p.sim ? p.sim.version : 0) + '/' + (p.versions || []).length : '-', activeOrgId()].join('|');
  if (slot.dataset.key === key) return;
  slot.dataset.key = key;

  const orgs = availableOrgs();
  const locked = ws !== 'idle' || (p && p.sim);
  const org = p ? p.org : activeOrg();
  const orgRow = el('div', { class: 'lq-org' },
    el('span', { class: 'lq-k' }, '参与推演'),
    locked
      ? el('b', {}, org.name)
      : el('select', { 'aria-label': '用哪个组织参与推演', onchange: async (e) => {
        try { localStorage.setItem(ORG_KEY, e.target.value); } catch (err) { /* ignore */ }
        if (p) deletePeriod(p.id);
        await ensureMirror(qid, QD);
        slot.dataset.key = '';
        renderSlot(); renderMap();
      } }, orgs.map((o) => el('option', { value: o.ontology_id, selected: o.ontology_id === org.ontology_id ? true : null }, o.name))),
    p ? el('code', { title: '组织指纹：这个组织规矩的唯一编号，规矩改一个字，编号就全变' }, '指纹 ' + p.org.fingerprint) : null,
    p ? el('span', { class: 'lq-hint' }, '规矩的唯一编号，改一个字就变') : null,
    !orgs.some((o) => !o.demo) ? el('a', { href: 'create-org.html' }, '建自己的组织 →') : null);

  const go = {
    idle: null,
    sim: ['打开推演台 →', () => openPanel('sim')],
    done: ['打开推演台 →', () => openPanel('sim')],
    sealed: ['看信封 · 保险箱 →', () => openPanel('vault')],
    settled: ['看拆封核对 →', () => { const m = mirrorOf(qid, QD); if (m) openPanel('settle', m.id); }],
  }[ws];
  const link = go ? el('button', { type: 'button', class: 'lq-go', onclick: go[1] }, go[0]) : el('span', { class: 'lq-k' }, '点「开始」，看城里的 AI 们怎么演这道题');
  slot.replaceChildren(...[orgRow, versionBlock(c), link].filter(Boolean));
}

// 第 N 版 / 比上一版 / 分歧度 / 质疑 · 补充 — the sandbox loop on the card
function versionBlock(c) {
  const { p, ws } = c;
  if (!p || !p.sim || ws === 'idle') return null;
  const vs = p.versions || [];
  const cur = p.sim.version || 1;
  const open = ws === 'done';
  const delta = versionDelta(p);
  const dv = ws === 'sim' ? divergence(p, Math.max(1, c.day)) : divergence(p, 20);
  return el('div', { class: 'lq-ver' },
    el('div', { class: 'lq-ver-h' },
      el('span', { class: 'lq-k' }, ws === 'sim' ? '推演中' : RANK_W[ws] >= 3 ? '锁进去的是' : '当前版本'),
      vs.length > 1 && open
        ? el('span', { class: 'lq-vs', role: 'group', 'aria-label': '版本' }, vs.map((v) => el('button', { type: 'button', class: v.n === cur ? 'on' : '', 'aria-pressed': v.n === cur ? 'true' : 'false', onclick: async () => { if (v.n === cur) return; const pp = getPeriod(p.id); await useVersion(pp, v.n); savePeriod(pp); c.app.setState({}); say(`切回第 ${v.n} 版`); } }, `v${v.n}`)))
        : el('b', {}, `第 ${cur} 版`),
      dv ? el('span', { class: 'lq-dv' + (dv.v >= 0.5 ? ' hi' : '') }, `分歧度 ${dv.pct}% · ${dv.label}`) : null),
    delta && ws !== 'sim' ? el('div', { class: 'lq-delta' }, (vs.find((v) => v.n === cur) || {}).reroll
      ? `比第 ${delta.from} 版（只换了随机种子）：${delta.moves.length ? delta.text : '几乎没变，说明结论不是运气'}`
      : `比第 ${delta.from} 版：${delta.text}`) : null,
    (p.sim.assumptions || []).length ? el('div', { class: 'lq-asm' }, '前提假设：' + p.sim.assumptions.map((a) => a.text).join('；')) : null,
    open ? el('div', { class: 'lq-loop' },
      el('button', { type: 'button', class: 'lq-q', onclick: () => openPanel('challenge') }, '不满意：质疑 / 补充'),
      el('button', { type: 'button', class: 'lq-q ghost', title: '前提不变，换一组随机数再跑 200 次', onclick: doReroll }, '随便重开'),
      el('span', { class: 'lq-k' }, '满意就点下面的「锁进保险箱」')) : null);
}

// --- the map layer: HQ + 保险箱 ------------------------------------------------------------
function renderMap() {
  const layer = document.getElementById('lite-map');
  const c = current();
  if (!layer || !c) return;
  const { p, ws, day } = c;
  const org = p ? p.org : activeOrg();
  const sealedN = loadPeriods().filter((x) => x.world && x.envelope).length;
  let bubble = null;
  if (p && p.sim && ws === 'sim' && day > 0) {
    const d = p.sim.days[Math.min(day, DAYS) - 1];
    const blocked = d && d.chain.find((x) => x.blocked);
    const line = blocked || (d && d.chain[0]);
    if (line) bubble = { blocked: !!blocked, day: d.day, who: `${line.who} · ${line.act}`, text: line.text };
  }
  const open = ui.kind === 'sim' || ui.kind === 'org';
  const dv = p && p.sim && ws !== 'idle' ? divergence(p, ws === 'sim' ? Math.max(1, day) : 20) : null;
  const sel = c.st.selOrg || '';
  const cv = civ();
  syncUserOrgs(cv, availableOrgs());
  const vs = viewStop(c);
  const hq = hqPos(org);
  const users = cv.roster.filter(isUser).map((r) => r.id + (r.died || '') + Math.round(r.capital)).join(',');
  const key = [org.ontology_id, org.name, ws, day, sealedN, bubble ? bubble.blocked : '', open, ui.kind === 'vault', dv ? dv.pct : '', p && p.sim ? p.sim.version : 0, sel, cv.period, cv.history.length, vs.i, users].join('|');
  if (layer.dataset.key === key) return;
  layer.dataset.key = key;
  const lockSvg = sv('svg', { viewBox: '0 0 16 18', width: 12, height: 13, 'aria-hidden': 'true' }, sv('rect', { x: 2, y: 8, width: 12, height: 9, rx: 1.5, fill: '#111214' }), sv('path', { d: 'M4.5 8 V5.5 a3.5 3.5 0 0 1 7 0 V8', fill: 'none', stroke: '#111214', 'stroke-width': 2 }));
  layer.replaceChildren(...[
    // printed on the model, like 异环's CITY TYCOON: across the sky and on the base plate
    el('span', { class: 'lk-print sky', 'aria-hidden': 'true' }, 'CIVILIZATION'),
    el('span', { class: 'lk-print ground', 'aria-hidden': 'true' }, 'LOKA SANDBOX', el('small', {}, `NEVER STOP SIMULATING · 沙盘 · 第 ${cv.period} 期`)),
    ...orgMarkers(c, sel),
    ...userMarkers(c, org, open),
    bubble ? el('div', { class: 'lk-bubble nte-paper' + (bubble.blocked ? ' blocked' : ''), style: `left:${hq.l}%;top:${hq.t}%` },
      el('span', { class: 'lk-bub-h' }, el('b', {}, `D${bubble.day}`), bubble.who, bubble.blocked ? el('span', { class: 'nte-chip r' }, '被规矩拦下') : null),
      el('span', { class: 'lk-bub-t' }, bubble.text)) : null,
    dv ? el('div', { class: 'lk-dv' + (dv.v >= 0.5 ? ' hi' : ''), style: 'left:50%;top:52%', title: '参与者之间的意见有多分散' }, el('b', {}, `分歧度 ${dv.pct}%`), dv.label) : null,
    el('span', { class: 'nte-ring' + (ui.kind === 'vault' ? ' pk' : ''), id: 'lk-vault-ring', style: `left:${VAULT.l}%;top:${VAULT.t}%`, 'aria-hidden': 'true' }),
    el('button', { type: 'button', class: 'lk-mark', id: 'lk-vault', style: `left:${VAULT.l}%;top:${VAULT.t}%`, 'aria-label': `保险箱，里面有 ${sealedN} 个信封`, onclick: () => openPanel('vault') },
      el('span', { class: 'nte-tag' + (ui.kind === 'vault' ? ' on' : '') }, el('i', { 'aria-hidden': 'true' }, lockSvg), el('span', {}, el('b', {}, '保险箱'), el('small', {}, sealedN ? `${sealedN} 个信封 · 开奖才打开` : '还没有信封')))),
  ].filter(Boolean));
}

/** Which timeline stop the city shows: i, and whether that is a stop in the past. */
function viewStop(c) {
  const n = civStops(civ()).length;
  const di = c.st.dayIdx;
  const i = di === undefined || di >= n ? n - 1 : di;
  return { i, replay: i < n - 1 };
}

/**
 * ③ on the map: each institution as a rooftop marker (like 异环's 大亨等级 — big italic
 * name, a small line, yellow rings on the roof). While a question runs the line under the
 * name is its position by its own formula; otherwise its capital. 文明演化 adds a capital
 * bar, the period's profit after 演化, ruins of the ones wound up and a NEW tag on
 * descendants and newcomers. A stop in the past on the timeline shows that period's city.
 */
function orgMarkers(c, sel) {
  const cv = civ();
  const vs = viewStop(c);
  const last = cv.history[cv.history.length - 1] || null;
  const snap = vs.replay ? snapshotAt(cv, vs.i) : { list: cv.roster, period: cv.history.length, h: last };
  const justEvolved = !vs.replay && evolved(cv);
  const showPnl = !!snap.h && (vs.replay || justEvolved);
  const { p, ws, day } = c;
  const live = !vs.replay && !justEvolved && p && p.sim && ws !== 'idle';
  const d = ws === 'sim' ? Math.max(1, day) : 20;
  const pos = live ? dayPositions(p, d) : {};
  const acting = live && ws === 'sim' ? new Set(mapActs(p, d).map(([k]) => k)) : new Set();
  const list = snap.list.filter((r) => !isUser(r) && (!r.died || r.died === snap.period));
  const top = Math.max(RULES.start, ...instAlive(snap.list).map((r) => r.capital));
  const nameOf = (id) => (snap.list.find((x) => x.id === id) || { name: id }).name;
  // empty plots, the way civ.js fills them (freePlot): any plot no living institution holds.
  // 演化 puts newcomers and descendants here, so say so while they stand empty.
  const held = new Set(list.map((r) => r.plot));
  const lots = PLOTS.filter((pl) => !held.has(pl.id)).map((pl) => el('span', { class: 'lk-lot', style: `left:${pl.l}%;top:${pl.t}%`, 'aria-hidden': 'true' },
    el('b', {}, '空地'), el('small', {}, '演化时新机构入驻')));
  return [...lots, ...list.map((r) => {
    const pl = plotOf(r.plot);
    const x = pos[r.id];
    const dead = !!r.died;
    const isNew = !dead && r.born > 0 && r.born === snap.period;
    const state = dead ? 'dead' : !live || !x ? 'idle' : x.out ? 'out' : acting.has(r.id) ? 'act' : x.quiet ? 'quiet' : 'on';
    const pn = showPnl ? snap.h.pnl[r.id] : null;
    // between runs the line says how it plays (追涨 / 唱空 / 跟风 …), plus its capital once that has moved
    const style = (FORMULAS[r.f] || {}).name || '';
    const cap = Math.round(r.capital);
    const line = dead ? `已清盘 · 第 ${r.died} 期` : x ? x.text : live ? '观望' : cap !== RULES.start ? `${style} · 资金 ${cap}` : style;
    return el('button', {
      type: 'button', class: `lk-org ${state}${sel === r.id ? ' sel' : ''}${isNew ? ' new' : ''}`, style: `left:${pl.l}%;top:${pl.t}%`,
      'aria-label': `${r.name}：${line}`,
      onclick: () => {
        // the city's own nine open their card (with 问它); everyone else, and any stop in the past, the side panel
        if (!vs.replay && !dead && ORG_BY_KEY[r.id]) { const app = comp(); app.setState({ selOrg: sel === r.id ? '' : r.id, sel: '', creating: false, connecting: false, manual: false }); }
        else openPanel('ask', r.id);
      },
    },
    el('span', { class: 'lk-org-rings', 'aria-hidden': 'true' }, el('i'), el('i'), el('i')),
    el('span', { class: 'lk-org-tag' },
      el('b', {}, r.name, isNew ? el('i', { class: 'lk-new' }, 'NEW') : null),
      el('small', {}, r.parent ? kin(nameOf(r.parent)) : r.outsider ? `外来者 · ${r.en}` : `LOKA · ${r.en}`),
      el('em', {}, line),
      dead ? null : el('span', { class: 'lk-cap', title: `资金 ${r.capital}` }, el('i', { style: `width:${Math.max(4, Math.min(100, (r.capital / top) * 100))}%` }))),
    pn ? el('span', { class: 'lk-pnl ' + (pn > 0 ? 'up' : 'down') }, (pn > 0 ? '+' : '') + Math.round(pn)) : null);
  })];
}

/** Where the organisation running this question stands (its plot in the 规矩区). */
function hqPos(org) {
  const r = org && civ().roster.find((x) => x.id === 'U:' + org.ontology_id);
  const pl = r && r.plot ? plotOf(r.plot) : null;
  return pl || HQ;
}

/**
 * Your organisations on the map, one plot each: name, capital, this period's profit after
 * 演化. The one running the question on the card gets the ring and the decision bubble;
 * click another to let it run this question instead (or to bring a wound-up one back).
 */
function userMarkers(c, org, open) {
  const cv = civ();
  const vs = viewStop(c);
  const last = cv.history[cv.history.length - 1] || null;
  const snap = vs.replay ? snapshotAt(cv, vs.i) : { list: cv.roster, period: cv.history.length, h: last };
  const showPnl = !!snap.h && (vs.replay || evolved(cv));
  const { ws, day } = c;
  return snap.list.filter((r) => isUser(r) && r.plot && (!r.died || r.died === snap.period || !vs.replay)).flatMap((r) => {
    const pl = plotOf(r.plot);
    const me = org && r.ontology_id === org.ontology_id && !vs.replay;
    const dead = !!r.died;
    const pn = showPnl ? snap.h.pnl[r.id] : null;
    const line = dead ? `已清盘 · 第 ${r.died} 期` : me ? (ws === 'sim' ? `推演中 · 第 ${day} 天` : '参与这道题') : '你的组织';
    return [
      me ? el('span', { class: 'nte-ring' + (ws === 'sim' ? ' live' : '') + (open ? ' pk' : ''), style: `left:${pl.l}%;top:${pl.t}%`, 'aria-hidden': 'true' }) : null,
      el('button', {
        type: 'button', class: 'lk-mark lk-user' + (me ? ' me' : '') + (dead ? ' dead' : ''), style: `left:${pl.l}%;top:${pl.t}%`,
        'aria-label': `你的组织：${r.name}，${line}，资金 ${Math.round(r.capital)}`,
        onclick: () => { if (me && !dead) openPanel(ws === 'idle' ? 'org' : 'sim'); else openPanel('ask', r.id); },
      },
      el('span', { class: 'nte-tag' + (me && open ? ' on' : '') }, el('i', { 'aria-hidden': 'true' }, '◆'),
        el('span', {}, el('b', {}, r.name), el('small', {}, `${line} · 资金 ${Math.round(r.capital)}`))),
      pn ? el('span', { class: 'lk-pnl ' + (pn > 0 ? 'up' : 'down') }, (pn > 0 ? '+' : '') + Math.round(pn)) : null),
    ].filter(Boolean);
  });
}

/** Let another of your organisations run the question on the card (only before it starts). */
async function useOrgHere(ontologyId) {
  const c = current();
  if (!c) return;
  if (c.ws !== 'idle' || (c.p && c.p.sim)) { say('这道题已经开始推演，参与的组织不能换了；下一道题再换'); return; }
  try { localStorage.setItem(ORG_KEY, ontologyId); } catch (e) { /* ignore */ }
  if (c.p) deletePeriod(c.p.id);
  await ensureMirror(c.qid, c.QD);
  const slot = document.getElementById('lite-qlink');
  if (slot) slot.dataset.key = '';
  closePanel();
  renderSlot(); renderMap();
  say('换好了：这道题由它来推演');
}

function flyEnvelope() {
  const layer = document.getElementById('lite-map');
  if (!layer) return;
  const c = current();
  const hq = hqPos(c && c.p ? c.p.org : activeOrg());
  const env = el('span', { class: 'lk-env', style: `left:${hq.l}%;top:${hq.t - 4}%`, 'aria-hidden': 'true' });
  layer.append(env);
  requestAnimationFrame(() => requestAnimationFrame(() => { env.style.left = VAULT.l + '%'; env.style.top = (VAULT.t - 4) + '%'; env.style.transform = 'scale(.6)'; }));
  setTimeout(() => { env.remove(); const v = document.getElementById('lk-vault-ring'); if (v) { v.classList.remove('glow'); void v.offsetWidth; v.classList.add('glow'); } }, 1200);
}

// --- HUD: big next-step button (bottom right), like 大亨等级 ----------
const ctaEl = el('div', { class: 'lk-cta-wrap' });
document.body.append(ctaEl);

/** The one next step for the question on the card, as a big orange button. */
function renderCta() {
  const c = current();
  if (!c) return;
  const { p, ws, qid, day } = c;
  const click = (sel) => () => { const b = document.querySelector(sel); if (b) b.click(); };
  let step = {
    idle: ['开始推演', 'START', click('[data-guide="g-q"]')],
    sim: [`推演中 ${day}/20`, 'RUNNING · 点开看推演台', () => openPanel('sim')],
    done: ['锁进保险箱', 'SEAL', () => openPanel('seal')],
    sealed: c.st.settled ? ['看保险箱', 'NEXT PERIOD', () => openPanel('vault')] : ['快进开奖', 'OPEN', click('[data-guide="g-ff"]')],
    settled: ['看开奖报告', 'REPORT', () => { if (p) location.href = `org.html#report-${p.id}`; }],
  }[ws];
  const cv = civ();
  let sub = ws === 'done' ? ['不满意？质疑 / 补充', () => openPanel('challenge')] : null;
  const civStep = !!(c.st.settled || evolved(cv));
  ctaEl.classList.toggle('civ', civStep);   // phones keep only this button (演化 / 下一期)
  if (civStep) {
    // 文明演化: once this period is opened, settle it and move the city on
    step = !evolved(cv) ? ['演化', `EVOLVE · 结算第 ${cv.period} 期`, () => doEvolve(true)]
      : finished(cv) ? ['文明报告', `REPORT · 第 ${dayOf(cv)} 天`, () => openPanel('civreport')]
        : [`进入第 ${cv.period + 1} 期`, `NEXT · 文明第 ${dayOf(cv)} 天`, () => advancePeriod()];
    sub = evolved(cv) ? ['看这一期的演化', () => openPanel('evolve')] : p && p.settle ? ['看开奖报告', () => { location.href = `org.html#report-${p.id}`; }] : null;
  }
  const hidden = !!ui.kind || !step || !!(c.st.launch || c.st.selOrg) || viewStop(c).replay || ff.busy;
  const key = [ws, day, qid, hidden, demo.step, cv.period, cv.history.length, c.st.settled].join('|');
  if (ctaEl.dataset.key === key) return;
  ctaEl.dataset.key = key;
  if (hidden || demo.step >= 0) { ctaEl.replaceChildren(); return; }
  ctaEl.replaceChildren(...[
    sub ? el('button', { type: 'button', class: 'lk-cta-sub', onclick: sub[1] }, sub[0]) : null,
    el('button', { type: 'button', class: 'lk-cta' + (ws === 'sim' ? ' busy' : ''), onclick: step[2] },
      el('span', { class: 'lk-cta-bg', 'aria-hidden': 'true' }, 'CIVILIZATION'),
      el('b', {}, step[0]),
      el('small', {}, step[1]))].filter(Boolean));
}

// --- panels -------------------------------------------------------------------------------
const layerEl = el('div', { class: 'lk-layer' });
document.body.append(layerEl);
const ui = { kind: null, pid: null, selDay: null, conv: null, convTimer: null, verify: null, closedSim: {}, runId: 0, draft: null, draftOrg: null, noteText: '', noteBin: null, chat: {} };

function closePanel() {
  if (ui.kind === 'sim') { const c = current(); if (c && c.p) ui.closedSim[c.p.id] = true; }
  if (cancelCeremony) { cancelCeremony(); cancelCeremony = null; }
  ui.kind = null; ui.pid = null; ui.verify = null; ui.runId++;
  clearInterval(ui.convTimer); ui.conv = null;
  layerEl.replaceChildren();
  rendered = '';
  renderMap();
  renderCta();
  if (location.hash === '#vault') history.replaceState(null, '', location.pathname + location.search);
}
function openPanel(kind, pid) {
  ui.kind = kind; ui.pid = pid || null; ui.selDay = null; ui.verify = null; ui.runId++; ui.openedAt = Date.now();
  const c = current();
  ui.simKey = c ? c.qid + c.ws + c.day + (c.p ? rankP(c.p) : '') : '';
  renderPanel();
  if (kind === 'settle') runCeremony();
  renderMap();
  renderCta();
  const x = layerEl.querySelector('.nte-close');
  if (x) x.focus({ preventScroll: true });
}
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && ui.kind) closePanel(); });

const head = (tab, title, extra) => el('div', { class: 'lk-head' },
  el('div', { class: 'lk-head-l' }, el('span', { class: 'nte-tab' }, el('i', { 'aria-hidden': 'true' }, '◆'), tab), el('h2', { class: 'lk-title', id: 'lk-title' }, title)),
  extra || null,
  el('button', { type: 'button', class: 'nte-close', 'aria-label': '关闭', onclick: closePanel }, '✕'));
const side = (...kids) => el('section', { class: 'lk-panel side nte-panel', 'data-mark': 'LOKA WORLD', role: 'dialog', 'aria-labelledby': 'lk-title' }, ...kids);
const modal = (narrow, ...kids) => [el('div', { class: 'lk-scrim', onclick: closePanel }), el('section', { class: 'lk-panel modal nte-panel' + (narrow ? ' narrow' : ''), 'data-mark': 'LOKA WORLD', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'lk-title' }, ...kids)];

let rendered = '';
function renderPanel() {
  if (!ui.kind) return;
  const fn = { sim: panelSim, challenge: panelChallenge, ask: panelAsk, seal: panelSeal, sealed: panelSealed, settle: panelSettle, settled: panelSettled, vault: panelVault, org: panelOrg, evolve: panelEvolve, civreport: panelCivReport }[ui.kind];
  const out = fn();
  if (!out) { if (ui.kind) closePanel(); return; }
  const scroll = layerEl.querySelector('.lk-sim-main') || layerEl.querySelector('.lk-body');
  // (within the first moments of opening the content may still arrive — let that one animate in)
  const same = rendered === ui.kind && !!layerEl.firstChild && Date.now() - ui.openedAt > 450;
  const top = scroll && same ? scroll.scrollTop : 0;
  // a refresh of the panel already on screen must not replay its entrance animation
  if (same) [].concat(out).forEach((n) => n.classList.add('still'));
  layerEl.replaceChildren(...[].concat(out));
  rendered = ui.kind;
  const nb = layerEl.querySelector('.lk-sim-main') || layerEl.querySelector('.lk-body');
  if (nb) nb.scrollTop = top;
  // keep the selected day in view in the 推演台's day list
  const list = layerEl.querySelector('.lk-days');
  const cur = list && list.querySelector('.nte-day.cur');
  if (cur) {
    const horiz = list.scrollWidth > list.clientWidth + 2;
    if (horiz) list.scrollLeft = cur.offsetLeft - list.clientWidth / 2 + cur.offsetWidth / 2;
    else list.scrollTop = cur.offsetTop - list.clientHeight / 2 + cur.offsetHeight / 2;
  }
}

// 推演台 ----------------------------------------------------------------------------------
function panelSim() {
  const c = current();
  const waiting = (t) => side(head('推演台', t), el('div', { class: 'lk-body' }, el('p', { class: 'lk-sub' }, '点题目卡上的「开始」，城里的 AI 们就开始推演。')));
  if (!c || !c.p || !c.p.sim) return waiting('准备中…');
  const { p, ws, day, QD, qid } = c;
  const sim = p.sim;
  const bins = binsOf(QD);
  const running = ws === 'sim';
  const upto = running ? Math.max(1, day) : (RANK_W[ws] >= 2 ? DAYS : 0);
  if (!upto) return waiting(QD.title);
  const sel = Math.min(ui.selDay || upto, upto);
  const d = sim.days[sel - 1];
  const doneSim = !running;

  // after day 20: the 200 runs average out, once
  if (doneSim && ui.conv == null && !p.convPlayed) {
    ui.conv = 0;
    const run = ui.runId;
    ui.convTimer = setInterval(() => {
      if (run !== ui.runId) { clearInterval(ui.convTimer); return; }
      ui.conv++;
      if (ui.conv >= sim.converge.length) { clearInterval(ui.convTimer); p.convPlayed = true; savePeriod(p); ui.conv = null; }
      renderPanel();
    }, 90);
  }
  const k = ui.conv != null ? Math.max(1, ui.conv) : sim.converge.length;
  const dist = sim.converge[k - 1] || sim.dist;
  const topI = dist.indexOf(Math.max(...dist));

  // left: the 20 days, like 都市大亨's 等级 1–7
  const days = el('div', { class: 'nte-days lk-days', role: 'group', 'aria-label': '交易日' }, sim.days.map((x) => {
    const past = x.day <= upto;
    const blk = x.chain.some((y) => y.blocked);
    return el('button', {
      type: 'button', class: 'nte-day' + (x.day === sel ? ' cur' : '') + (past ? '' : ' future'), disabled: past ? null : true,
      'aria-current': x.day === sel ? 'true' : null, 'aria-label': `第 ${x.day} 天${x.shock ? '，有新消息' : ''}${blk ? '，规矩拦下了一步' : ''}`,
      onclick: () => { ui.selDay = x.day; renderPanel(); },
    }, el('span', {}, '第'), el('b', {}, x.day), el('span', {}, '天'),
      past && (x.shock || blk) ? el('i', { class: 'news' + (blk ? ' block' : '') }) : (past && x.day < upto ? el('i', { class: 'ok' }, '✓') : null));
  }));

  const blocked = d.chain.find((x) => x.blocked);
  const row = (n, t, body, cls) => el('div', { class: 'nte-row' + (cls ? ' ' + cls : '') },
    el('span', { class: 'nte-num' }, el('b', {}, n), el('small', {}, 'step')), el('div', {}, el('div', { class: 't' }, t), body));
  const pos = dayPositions(p, sel);
  const dOdds = oddsAt(p, sel);
  const dDv = divergence(p, sel);
  const rows = el('div', { class: 'lk-steps' },
    row(1, '消息进来', el('div', { class: 'd' }, d.shock ? [`「${d.shock}」 · 先到 ${d.arrived.join('、') || '—'}`, d.added ? el('span', { class: 'nte-chip pk lk-added' }, '你补充的假设') : null] : (d.arrived.length ? `前几天的消息今天才传到 ${d.arrived.join('、')}` : '没有新消息'))),
    row(2, '研究机构出报告、大 V 转述', el('div', { class: 'd' }, d.info.length ? d.info.map((x) => el('div', {}, x)) : '安静的一天')),
    row(3, '各家决策', el('div', {},
      el('div', { class: 'lk-k' }, '机构级 · 一个公式出仓位（点一家问它）'),
      el('div', { class: 'lk-insts' }, ORGS.map((o) => el('button', { type: 'button', class: 'lk-inst' + (pos[o.k] && pos[o.k].quiet ? ' q' : ''), onclick: () => openPanel('ask', o.k), title: o.rule }, el('b', {}, o.name), pos[o.k] ? pos[o.k].text : ''))),
      el('div', { class: 'lk-k lk-posrow' }, `拆到岗位 · ${p.org.name}（点一个岗位问它）`,
        Object.values(p.org.body.positions).map((x, i, all) => [el('button', { type: 'button', class: 'lk-pos', onclick: () => openPanel('ask', 'pos:' + x.label) }, x.label), i < all.length - 1 ? el('span', { 'aria-hidden': 'true' }, '→') : null]).flat()),
      el('div', { class: 'lk-chain' }, d.chain.filter((x, i) => i === 0 || x.blocked || /押第/.test(x.text)).map((x) => el('div', { class: x.blocked ? 'blk' : '' }, el('b', {}, `${x.who} · ${x.act}`), x.text)))), blocked ? 'fail' : 'cur'),
    row(4, '汇总', el('div', { class: 'd' }, el('div', {}, dOdds.map((v, i) => `${bins[i]} ${v}%`).join(' / ')), el('div', { class: 'lk-dvline' + (dDv.v >= 0.5 ? ' hi' : '') }, `分歧度 ${dDv.pct}% · ${dDv.label}`))));

  const top = el('div', { class: 'lk-sim-top' },
    el('span', { class: 'nte-num lk-bignum' }, el('b', {}, sel), el('small', {}, `day / ${DAYS} · v${sim.version || 1}`)),
    el('div', { class: 'lk-sim-tt' }, el('div', { class: 'lk-sim-title' }, `第 ${sel} 天`), el('div', { class: 'lk-sub' }, blocked ? '规矩拦下了一步' : d.shock ? '有新消息' : '平静的一天')),
    running ? el('span', { class: 'nte-chip pk' }, '推演中') : el('span', { class: 'nte-chip g' }, '20 天跑完'));

  const xlink = /^q[123]$/.test(qid) ? el('a', { class: 'nte-pill ghost sm', href: `exchange.html#q=${qid}` }, '去交易所看价格走势 →') : null;
  const foot = running
    ? el('div', { class: 'lk-sim-foot' },
      el('div', { class: 'lk-row' }, el('span', { class: 'lk-sub' }, '20 天跑完后，再把整段重演 200 遍取平均'), el('b', { class: 'lk-mono' }, `${day} / ${DAYS}`)),
      el('div', { class: 'nte-bar' }, el('i', { style: `width:${(day / DAYS) * 100}%` })))
    : el('div', { class: 'lk-sim-foot' },
      el('div', { class: 'lk-row' },
        el('span', { class: 'nte-num' }, el('b', {}, Math.min(PATHS, k * 10)), el('small', {}, `runs / ${PATHS}`)),
        el('span', { class: 'lk-sub', style: 'text-align:right' }, ui.conv != null ? '重演中…' : `第 ${sim.version || 1} 版的结论 · 分歧度 ${divergence(p, 20).pct}%（${divergence(p, 20).label}）· ${p.org.name}押得最重：${bins[sim.heavy]}`)),
      el('div', { class: 'nte-bar' }, el('i', { style: `width:${(k / sim.converge.length) * 100}%` })),
      el('div', { class: 'nte-dist' }, dist.map((v, i) => el('div', { class: 'r' + (i === topI ? ' top' : '') }, el('span', {}, bins[i]),
        el('span', { class: 'track' }, el('span', { class: 'fill', style: `width:${v * 100}%` }), ui.conv == null ? el('span', { class: 'err', style: `left:${Math.max(0, v - sim.error) * 100}%;width:${sim.error * 200}%` }) : null),
        el('b', {}, pct(v))))),
      el('div', { class: 'lk-row', style: 'justify-content:flex-end' }, xlink,
        ws === 'done' && ui.conv == null ? el('button', { type: 'button', class: 'nte-pill ghost sm', onclick: () => openPanel('challenge') }, '不满意：质疑 / 补充') : null,
        ws === 'done' && ui.conv == null ? el('button', { type: 'button', class: 'nte-pill y', onclick: () => openPanel('seal') }, '满意，锁进保险箱 →') : null));

  return side(head('推演台', QD.title),
    el('div', { class: 'lk-body lk-sim' }, days, el('div', { class: 'lk-sim-main' }, top, rows)),
    foot);
}

// 质疑 / 补充 ---------------------------------------------------------------------------------
// The sandbox's 「不满意」 branch: push back on the news, add what was missed, turn the KOL
// relay up or down, swap the organisation — then rerun the city as the next version.
const sameNews = (a, day) => (a.kind === 'weight' || a.kind === 'drop') && a.day === day;
function setNews(day, a) {
  ui.draft = ui.draft.filter((x) => !sameNews(x, day));
  if (a) ui.draft.push(a);
  renderPanel();
}
function toggleDraft(a) {
  const i = ui.draft.findIndex((x) => x.kind === a.kind && x.text === a.text);
  if (i >= 0) ui.draft.splice(i, 1);
  else {
    if (a.kind === 'kol') ui.draft = ui.draft.filter((x) => x.kind !== 'kol');
    ui.draft.push(a);
  }
  renderPanel();
}

const moveOf = (day) => ui.draft.find((a) => a.kind === 'move' && a.day === day);
function setMove(n, to) {
  ui.draft = ui.draft.filter((x) => !(x.kind === 'move' && x.day === n.day));
  if (to !== n.day) ui.draft.push({ kind: 'move', day: n.day, to, text: `「${n.text}」改成第 ${to} 天${to < n.day ? '就' : '才'}到` });
  renderPanel();
}
const ownOf = (k) => { const c = current(); const r = c && c.p ? orgIn(c.p, k) : null; return r ? { f: r.f, size: r.size == null ? 1 : r.size, name: r.name } : { f: INST_DEFAULT[k] || 'fund', size: 1, name: k }; };
const instOf = (k) => { const a = ui.draft.find((x) => x.kind === 'inst' && x.k === k); const own = ownOf(k); return a ? { f: a.f || own.f, size: a.size } : { f: own.f, size: own.size }; };
function setInst(k, f, size) {
  ui.draft = ui.draft.filter((x) => !(x.kind === 'inst' && x.k === k));
  const own = ownOf(k);
  if (f !== own.f || size !== own.size) {
    const name = own.name;
    const bits = [f !== own.f ? `改用「${FORMULAS[f].name}」` : '', size !== own.size ? (size > 1 ? '重仓' : size > 0 && size < 1 ? '轻仓' : '正常仓位') : ''].filter(Boolean);
    ui.draft.push({ kind: 'inst', k, f, size, text: size === 0 ? `${name}：这一版不参与` : `${name}：${bits.join('、')}` });
  }
  renderPanel();
}

/** 随便重开: the same assumptions, another random seed, another 200 runs. */
async function doReroll() {
  const c = current();
  if (!c || !c.p || !c.p.sim) return;
  const p = getPeriod(c.p.id);
  ui.draft = null; ui.draftOrg = null;
  await reroll(p);
  savePeriod(p);
  closePanel();
  replayCity(c.qid);
  say(`第 ${p.sim.version} 版：前提不变，换了一组随机数重开`);
}

function panelChallenge() {
  const c = current();
  if (!c || !c.p || !c.p.sim) return null;
  const { p } = c;
  if (!ui.draft) ui.draft = JSON.parse(JSON.stringify(p.assumptions || []));
  if (!ui.draftOrg) ui.draftOrg = p.org.ontology_id;
  const opt = challengeOptions(p);
  const bins = shortBins(p);
  const odds = oddsAt(p, 20);
  const dv = divergence(p, 20);
  const next = ((p.versions || []).length) + 1;
  const newsState = (day) => { const x = ui.draft.find((a) => sameNews(a, day)); return !x ? 'as' : x.kind === 'drop' ? 'drop' : x.factor > 1 ? 'up' : 'down'; };
  const seg = (on, label, fn) => el('button', { type: 'button', class: 'lk-seg' + (on ? ' on' : ''), 'aria-pressed': on ? 'true' : 'false', onclick: fn }, label);
  const orgs = availableOrgs();
  const kol = (ui.draft.find((a) => a.kind === 'kol') || { gain: 1 }).gain;
  const changed = JSON.stringify(ui.draft) !== JSON.stringify(p.sim.assumptions || []) || ui.draftOrg !== p.org.ontology_id;

  return modal(false,
    el('div', { class: 'nte-sheet' },
      el('div', { class: 'nte-sheet-h' },
        el('div', { class: 'nte-sheet-tt' }, el('h2', { class: 'lk-title', id: 'lk-title' }, '质疑 / 补充'), el('span', { class: 'lk-sub' }, `改了前提，城里按新的假设重跑一遍，得到第 ${next} 版；两版的结论可以并排比`)),
        el('span', { class: 'nte-badge' }, el('b', {}, `v${p.sim.version || 1}`), el('small', {}, '当前版本'))),
      el('button', { type: 'button', class: 'nte-close nte-sheet-x', 'aria-label': '关闭', onclick: closePanel }, '✕'),
      el('div', { class: 'lk-body nte-sheet-b' },
        el('div', { class: 'lk-cnow' }, el('span', { class: 'lk-k' }, `第 ${p.sim.version || 1} 版的结论`), el('b', {}, odds.map((v, i) => `${bins[i]} ${v}%`).join(' · ')), el('span', { class: 'lk-dvline' + (dv.v >= 0.5 ? ' hi' : '') }, `分歧度 ${dv.pct}% · ${dv.label}`)),
        el('div', { class: 'lk-csec' }, el('h3', {}, '质疑：这些消息看得对吗？'),
          opt.news.map((n) => el('div', { class: 'nte-row lk-crow' },
            el('span', { class: 'nte-num' }, el('b', {}, n.day), el('small', {}, 'day')),
            el('div', {}, el('div', { class: 't' }, n.text),
              el('div', { class: 'd lk-when' }, '第',
                el('select', { class: 'nte-sel lk-day', 'aria-label': '这条消息第几天到', onchange: (e) => setMove(n, +e.target.value) },
                  Array.from({ length: 19 }, (_, i) => i + 1).map((d) => el('option', { value: d, selected: d === ((moveOf(n.day) || {}).to || n.day) ? true : null }, d))),
                `天到 · 指向「${n.bin}」`)),
            el('span', { class: 'lk-segs' },
              seg(newsState(n.day) === 'up', '更看重', () => setNews(n.day, newsState(n.day) === 'up' ? null : n.heavier)),
              seg(newsState(n.day) === 'down', '看轻点', () => setNews(n.day, newsState(n.day) === 'down' ? null : n.lighter)),
              seg(newsState(n.day) === 'drop', '不可信', () => setNews(n.day, newsState(n.day) === 'drop' ? null : n.drop)))))),
        el('div', { class: 'lk-csec' }, el('h3', {}, '补充：漏了什么？'),
          el('div', { class: 'lk-chips' }, opt.add.map((a) => seg(ui.draft.some((x) => x.text === a.text), a.text.replace(/^补充：/, ''), () => toggleDraft(a)))),
          el('div', { class: 'lk-note' },
            el('input', { type: 'text', class: 'lk-in', placeholder: '自己写一句，比如：下个月有大厂发布会', value: ui.noteText, oninput: (e) => { ui.noteText = e.target.value; } }),
            el('span', { class: 'lk-chips' }, bins.map((b, i) => seg(ui.noteBin === i, b, () => { ui.noteBin = i; renderPanel(); }))),
            el('button', { type: 'button', class: 'nte-pill w sm', onclick: () => { const t = (ui.noteText || '').trim(); if (!t || ui.noteBin == null) { say('写一句话，再选它指向哪个选项'); return; } ui.draft.push(opt.note(t, ui.noteBin)); ui.noteText = ''; ui.noteBin = null; renderPanel(); } }, '加上'))),
        el('div', { class: 'lk-csec' }, el('h3', {}, '随便改'),
          el('div', { class: 'lk-crow2' }, el('span', { class: 'lk-k' }, 'KOL 的影响力'),
            el('span', { class: 'lk-segs' },
              seg(kol < 1, '调低', () => toggleDraft(opt.kol[0])),
              seg(kol === 1, '原样', () => { ui.draft = ui.draft.filter((x) => x.kind !== 'kol'); renderPanel(); }),
              seg(kol > 1, '调高', () => toggleDraft(opt.kol[1])))),
          el('div', { class: 'lk-crow2' }, el('span', { class: 'lk-k' }, '参与推演的组织'),
            el('select', { class: 'nte-sel', onchange: (e) => { ui.draftOrg = e.target.value; renderPanel(); } }, orgs.map((o) => el('option', { value: o.ontology_id, selected: o.ontology_id === ui.draftOrg ? true : null }, o.name))))),
        el('div', { class: 'lk-csec' }, el('h3', {}, '随便改 · 机构怎么下单'),
          el('p', { class: 'lk-sub' }, '每家机构只用一个公式出仓位。换个公式、加减仓位，或者让它这一版不参与。'),
          el('div', { class: 'lk-irows' }, rosterOf(p).map((o) => {
            const cur = instOf(o.id);
            const own = ownOf(o.id);
            return el('div', { class: 'lk-irow' + (cur.size === 0 ? ' out' : '') },
              el('b', {}, o.name),
              el('select', { class: 'nte-sel', 'aria-label': `${o.name}用什么公式`, disabled: cur.size === 0 ? true : null, title: FORMULAS[cur.f].rule, onchange: (e) => setInst(o.id, e.target.value, cur.size) },
                Object.entries(FORMULAS).map(([id, F]) => el('option', { value: id, selected: id === cur.f ? true : null }, F.name + (id === own.f ? '（原样）' : '')))),
              el('span', { class: 'lk-segs', role: 'group', 'aria-label': `${o.name}的仓位` }, SIZES.map(([v, l]) => seg(cur.size === v, v === own.size && v !== 0 ? '原样' : v === 1 ? '正常' : l, () => setInst(o.id, cur.f, v)))));
          }))),
        el('div', { class: 'lk-csec' }, el('h3', {}, `第 ${next} 版会带上的前提假设`),
          ui.draft.length ? el('div', { class: 'lk-chips' }, ui.draft.map((a, i) => el('span', { class: 'nte-chip pk lk-asm' }, a.text, el('button', { type: 'button', 'aria-label': '去掉这条', onclick: () => { ui.draft.splice(i, 1); renderPanel(); } }, '✕'))))
            : el('p', { class: 'lk-sub' }, '还没有。没有任何假设就是原样推演。'))),
      el('div', { class: 'nte-sheet-f' },
        el('button', { type: 'button', class: 'nte-pill ghost-d sm', onclick: () => { ui.draft = null; ui.draftOrg = null; closePanel(); } }, '算了'),
        el('button', { type: 'button', class: 'nte-pill ghost-d sm', title: '前提不变，换一组随机数再跑 200 次', onclick: doReroll }, '原样随便重开'),
        el('button', { type: 'button', class: 'nte-pill y', disabled: changed ? null : true, onclick: rerun }, changed ? `按这些假设重开 · 第 ${next} 版` : '还没改任何东西'))));
}

/** Rerun the period with the draft as its assumptions, and replay the 20 days in the city. */
async function rerun() {
  const c = current();
  if (!c || !c.p) return;
  const p = getPeriod(c.p.id);
  p.assumptions = ui.draft || [];
  if (ui.draftOrg && ui.draftOrg !== p.org.ontology_id) {
    const o = availableOrgs().find((x) => x.ontology_id === ui.draftOrg);
    if (o) {
      const body = JSON.parse(JSON.stringify(o.body));
      p.org = { ontology_id: o.ontology_id, name: o.name, version: o.version || 'v1', fingerprint: (await fingerprint(body)).short, body, demo: !!o.demo };
      try { localStorage.setItem(ORG_KEY, o.ontology_id); } catch (e) { /* ignore */ }
    }
  }
  ui.draft = null; ui.draftOrg = null;
  await simulate(p);
  savePeriod(p);
  closePanel();
  replayCity(c.qid);
  say(`第 ${p.sim.version} 版：按新的前提假设，城里重新推演一遍`);
}
function replayCity(qid) {
  const app = comp();
  const Q = { ...(app.state.Q || {}) };
  Q[qid] = { ...(Q[qid] || {}), stage: 'idle', day: 0 };
  app.setState({ Q, qSel: qid });
  setTimeout(() => {
    const b = document.querySelector('[data-guide="g-q"]');
    if (b) b.click();
    // the city refuses a rerun once another question has been opened — then skip the replay
    setTimeout(() => { const cc = current(); if (cc && cc.qid === qid && cc.ws === 'idle') setStage(qid, 'done'); }, 400);
  }, 120);
}

// 跟角色聊天 ---------------------------------------------------------------------------------
// who = an institution key (BANK …) or 'pos:<post>' in your organisation. Answers come from
// this version's run (sandbox.js answer) — canned wording, no model behind it.
function chatBlock(p, who, where) {
  const log = ui.chat[who] || (ui.chat[who] = []);
  const ask = (q, typed) => {
    log.push({ q, a: answer(p, who, q) });
    renderPanel(); renderAskSlot(true);
    if (typed) { const i = document.querySelector(`.lk-chat-in[data-where="${where}"] input`); if (i) i.focus({ preventScroll: true }); }
  };
  return el('div', { class: 'lk-chat' },
    log.length ? el('div', { class: 'lk-chat-log' }, log.slice(where === 'slot' ? -4 : -6).flatMap((m) => [el('div', { class: 'lk-msg me' }, m.q), el('div', { class: 'lk-msg it' }, m.a)])) : null,
    el('div', { class: 'lk-chips' }, askList(p, who).map((q) => el('button', { type: 'button', class: 'lk-seg', onclick: () => ask(q) }, q))),
    el('form', { class: 'lk-chat-in', 'data-where': where, onsubmit: (e) => { e.preventDefault(); const q = e.target.querySelector('input').value.trim(); if (q) ask(q, true); } },
      el('input', { type: 'text', class: 'lk-in', maxlength: '60', placeholder: '随便问，比如：你第 8 天在干嘛？', 'aria-label': '想问它什么' }),
      el('button', { type: 'submit', class: 'nte-pill y sm' }, '问')));
}

function panelAsk() {
  const c = current();
  const who = ui.pid;
  if (!c || !who) return null;
  const p = c.p;
  if (who.startsWith('pos:')) {
    if (!p || !p.sim) return side(head('问岗位', '还没开始推演'), el('div', { class: 'lk-body' }, el('p', { class: 'lk-sub' }, '点题目卡上的「开始」，推演跑起来以后就能问。')));
    return side(head('问岗位', `${p.org.name} · ${who.slice(4)}`),
      el('div', { class: 'lk-body' },
        el('p', { class: 'lk-sub' }, `你的组织里的一个岗位。它按组织写死的规矩做事，回答来自第 ${p.sim.version || 1} 版的推演。`),
        chatBlock(p, who, 'panel'),
        el('button', { type: 'button', class: 'nte-pill ghost sm', style: 'align-self:flex-start', onclick: () => openPanel('sim') }, '← 回推演台')));
  }
  // an institution: who it is in the civilisation, then (if it is in this question's run) questions
  const cv = civ();
  const r = cv.roster.find((x) => x.id === who) || (p && orgIn(p, who)) || null;
  if (!r) return null;
  if (isUser(r)) {
    const book = cv.history.filter((h) => r.id in h.pnl).map((h) => `第 ${h.period} 期 ${h.pnl[r.id] > 0 ? '+' : ''}${Math.round(h.pnl[r.id])}`);
    const running = p && p.org && p.org.ontology_id === r.ontology_id;
    return side(head(r.died ? '已清盘的组织' : '你的组织', r.name),
      el('div', { class: 'lk-body' },
        el('div', { class: 'lk-civcard' },
          el('div', { class: 'lk-civrow' }, el('span', { class: 'lk-k' }, '怎么下单'), el('b', {}, '押自己岗位链判断最重的那一档。规矩里盯着不可撤销动作（下注、对外发言…）的检查越多，押得越轻：仓位 = 1.5 − 0.25 × 检查数，最低 0.5')),
          el('div', { class: 'lk-civrow' }, el('span', { class: 'lk-k' }, '资金'), el('b', {}, r.died ? `清盘时 ${Math.round(r.capital)}（低于 ${RULES.windUp}）` : String(Math.round(r.capital)))),
          el('div', { class: 'lk-civrow' }, el('span', { class: 'lk-k' }, '入场'), el('b', {}, `第 ${r.born || 1} 期${(r.joins || 1) > 1 ? ` · 第 ${r.joins} 次入场` : ''}`)),
          book.length ? el('div', { class: 'lk-civrow' }, el('span', { class: 'lk-k' }, '每期盈亏'), el('b', {}, book.join(' · '))) : null),
        el('p', { class: 'lk-sub' }, r.died ? '它亏到资金低于 40，已经离场。重新入场会带 100 资金回到城里，之前的成绩留在文明史里。'
          : running ? '这道题由它在推演。每期演化时，它和城里的机构一样按开奖结果结算；资金低于 40 也会清盘。'
            : '它在城里有一块地，每期演化都跟着结算。题目卡上还没开始推演的题，可以换它来推演。'),
        r.died ? el('button', { type: 'button', class: 'nte-pill y', style: 'align-self:flex-start', onclick: () => { reenter(civ(), r.id); closePanel(); renderMap(); say(`${r.name}带着 100 资金重新入场`); } }, '重新入场（资金 100）')
          : !running ? el('button', { type: 'button', class: 'nte-pill y', style: 'align-self:flex-start', onclick: () => useOrgHere(r.ontology_id) }, '让它推演这道题') : null));
  }
  const nameOf = (id) => (cv.roster.find((x) => x.id === id) || { name: id }).name;
  const book = cv.history.filter((h) => who in h.pnl).map((h) => `第 ${h.period} 期 ${h.pnl[who] > 0 ? '+' : ''}${Math.round(h.pnl[who])}`);
  const inRun = p && p.sim && orgIn(p, who);
  const F = inRun ? formulaOf(p, who) : { rule: (FORMULAS[r.f] || FORMULAS.fund).rule, size: r.size };
  return side(head(r.died ? '已清盘的机构' : '问机构', r.name),
    el('div', { class: 'lk-body' },
      el('div', { class: 'lk-civcard' },
        el('div', { class: 'lk-civrow' }, el('span', { class: 'lk-k' }, '来历'),
          el('b', {}, r.parent ? `${kin(nameOf(r.parent))} · 第 ${r.gen} 代（第 ${r.born} 期诞生）` : r.outsider ? `外来者（第 ${r.born} 期入场）` : '第 1 期就在城里')),
        r.mutation ? el('div', { class: 'lk-civrow' }, el('span', { class: 'lk-k' }, '变异'), el('b', {}, r.mutation)) : null,
        el('div', { class: 'lk-civrow' }, el('span', { class: 'lk-k' }, '公式'), el('b', {}, `${(FORMULAS[r.f] || FORMULAS.fund).name}：${F.rule}`)),
        el('div', { class: 'lk-civrow' }, el('span', { class: 'lk-k' }, '资金'), el('b', {}, r.died ? `清盘时 ${Math.round(r.capital)}（低于 ${RULES.windUp}）` : String(Math.round(r.capital)))),
        book.length ? el('div', { class: 'lk-civrow' }, el('span', { class: 'lk-k' }, '每期盈亏'), el('b', {}, book.join(' · '))) : null),
      inRun ? chatBlock(p, who, 'panel')
        : el('p', { class: 'lk-sub' }, r.died ? '它已经离场，不能再问了。' : p && p.sim ? '它是这一期开奖后才入场的，下一期的推演里才能问它。' : '这道题开始推演后才能问它。'),
      ui.kind === 'ask' && p && p.sim && c.ws !== 'idle' ? el('button', { type: 'button', class: 'nte-pill ghost sm', style: 'align-self:flex-start', onclick: () => openPanel('sim') }, '← 回推演台') : null));
}

/** The city's own AI-org card gets the same questions (slot #lite-ask). */
function renderAskSlot(force) {
  const slot = document.getElementById('lite-ask');
  const c = current();
  if (!slot || !c) return;
  const k = c.st.selOrg;
  const key = [k, c.p && c.p.sim ? c.p.sim.version : 0, (ui.chat[k] || []).length].join('|');
  if (!force && slot.dataset.key === key) return;
  slot.dataset.key = key;
  if (!k || !ORG_BY_KEY[k]) { slot.replaceChildren(); return; }
  // its file in the archive, where any of this period's questions can be run and asked about
  const file = el('a', { class: 'lk-ask-file', href: `org.html#org=${encodeURIComponent(k)}` }, '去档案馆看它的档案 · 提问推演 →');
  if (!c.p || !c.p.sim) { slot.replaceChildren(el('div', { class: 'lk-ask-h' }, '问它', el('small', {}, '这道题开始推演后才能问')), file); return; }
  if (!orgIn(c.p, k)) { slot.replaceChildren(el('div', { class: 'lk-ask-h' }, '问它', el('small', {}, '它已经清盘离场')), file); return; }
  slot.replaceChildren(el('div', { class: 'lk-ask-h' }, `问它 · ${formulaOf(c.p, k).rule}`), chatBlock(c.p, k, 'slot'), file);
}

// 封存台 ----------------------------------------------------------------------------------
async function sealNow(p, qid) {
  await seal(p);
  savePeriod(p);
  setStage(qid, 'sealed');
  renderMap();
  openPanel('sealed', p.id);
}
function finishSeal() { closePanel(); flyEnvelope(); say('已锁进保险箱：对外只公开一串防伪码，开奖日当众打开'); }

// Laid out like 异环's 权益查看: a round badge with the count, signed layers as orange bars,
// unsigned ones as dark locked rows. The seal button stays dead until both checks pass.
const LOCK_PATH = 'M4.5 8 V5.5 a3.5 3.5 0 0 1 7 0 V8';
const lockIcon = (fill = '#111214', size = 14) => sv('svg', { viewBox: '0 0 16 18', width: size, height: size + 2, 'aria-hidden': 'true' },
  sv('rect', { x: 2, y: 8, width: 12, height: 9, rx: 1.5, fill }), sv('path', { d: LOCK_PATH, fill: 'none', stroke: fill, 'stroke-width': 2 }));

function panelSeal() {
  const c = current();
  if (!c || !c.p || !c.p.sim) return null;
  const { p, QD, qid } = c;
  if (p.envelope) { queueMicrotask(() => openPanel('sealed', p.id)); return null; }
  const bins = binsOf(QD);
  const checks = sealChecks(p);
  const ok = checks.every((x) => x.ok);
  const signed = p.seal.signatures.filter((x) => x.signed);
  const oneVendor = signed.length > 1 && new Set(signed.map((x) => x.vendor)).size === 1;
  const doSeal = () => sealNow(p, qid);

  const sigRows = p.seal.signatures.map((sg) => {
    const L = LAYERS.find((l) => l.id === sg.layer);
    const vendorSel = el('select', { class: 'nte-sel', 'aria-label': `${L.label}层用哪家模型签`, onchange: (e) => { sg.vendor = e.target.value; savePeriod(p); renderPanel(); } },
      VENDORS.map((v) => el('option', { value: v, selected: v === sg.vendor ? true : null }, v)));
    if (!sg.signed) {
      return el('div', { class: 'nte-perk' },
        el('span', { class: 'nte-perk-l' }, el('b', {}, `${L.label}层`), el('small', {}, L.desc)),
        el('span', { class: 'nte-perk-r' }, vendorSel,
          el('button', { type: 'button', class: 'nte-pill w sm', onclick: () => { sg.signed = true; savePeriod(p); renderPanel(); } }, '签字'),
          el('i', { class: 'nte-lock' }, lockIcon('#FFFFFF', 11))));
    }
    return el('div', { class: 'nte-perk on' + (oneVendor ? ' warn' : '') },
      el('span', { class: 'nte-perk-l' }, el('b', {}, `${L.label}层 · 已签`), el('small', {}, L.desc)),
      el('span', { class: 'nte-perk-r' }, vendorSel,
        el('button', { type: 'button', class: 'nte-pill ghost-d sm', onclick: () => { sg.signed = false; savePeriod(p); renderPanel(); } }, '撤回')));
  });

  const five = [
    ['四个选项的可能性（概率树）', bins.map((b, i) => `${b} ${pct(p.sim.dist[i])}`).join(' · ') + `（重演 ${PATHS} 遍，可能偏差 ±${(p.sim.error * 100).toFixed(1)}%）`],
    ['推理链', p.sim.reasoning.slice(0, 2).join('；')],
    ['什么情况算判断作废', (p.presetData || {}).falsify || ''],
    ['组织指纹（规矩的唯一编号）', `${p.org.fingerprint} · ${p.org.name}`],
    ['前提假设版本', `第 ${p.sim.version || 1} 版 · ` + ((p.sim.assumptions || []).length ? p.sim.assumptions.map((a) => a.text).join('；') : '没有额外假设，原样推演')],
  ];

  return modal(true,
    el('div', { class: 'nte-sheet' },
      el('div', { class: 'nte-sheet-h' },
        el('div', { class: 'nte-sheet-tt' }, el('h2', { class: 'lk-title', id: 'lk-title' }, '四层签字'), el('span', { class: 'lk-sub' }, '签齐四层、来自不同厂商，才能锁进保险箱')),
        el('span', { class: 'nte-badge' + (ok ? ' ok' : '') }, el('b', {}, signed.length), el('small', {}, '/ 4 层'))),
      el('button', { type: 'button', class: 'nte-close nte-sheet-x', 'aria-label': '关闭', onclick: closePanel }, '✕'),
      el('div', { class: 'lk-body nte-sheet-b' },
        el('div', { class: 'nte-perks' }, sigRows),
        el('div', { class: 'nte-gates' }, checks.map((x) => el('div', { class: 'nte-gate ' + (x.ok ? 'ok' : 'no') },
          el('i', {}, x.ok ? '✓' : '✕'),
          el('span', {}, el('b', {}, x.text), !x.ok ? el('small', {}, x.why) : null, x.orgRule ? el('small', { class: 'org' }, `你组织的规矩里也写着：「${x.orgRule}」`) : null)))),
        el('details', { class: 'nte-fold' },
          el('summary', {}, '信封里装这五样', el('span', { class: 'lk-sub' }, '锁好以后全部加密，开奖前谁都看不到')),
          el('div', { class: 'nte-five' }, five.map(([t, v], i) => el('div', { class: 'nte-row' },
            el('span', { class: 'nte-num' }, el('b', {}, i + 1), el('small', {}, 'item')),
            el('div', {}, el('div', { class: 't' }, t), el('div', { class: 'd' + (i === 3 ? ' lk-mono' : '') }, v))))))),
      el('div', { class: 'nte-sheet-f' },
        !ok ? el('button', { type: 'button', class: 'nte-pill ghost-d sm', onclick: () => { p.seal.signatures.forEach((sg, i) => { sg.signed = true; sg.vendor = VENDORS[i]; }); savePeriod(p); renderPanel(); } }, '演示：四家不同厂商各签一层') : el('span', { class: 'lk-sub' }, '条件都满足了'),
        el('button', { type: 'button', class: 'nte-pill y', onclick: doSeal, disabled: ok ? null : true }, ok ? '锁进保险箱' : '条件不满足，按不下去'))));
}

// 结果窗 (like 异环's 觉醒成功): badge, the one public fact, a dark band with the title
function panelSealed() {
  const p = getPeriod(ui.pid);
  if (!p || !p.envelope) return null;
  const e = p.envelope;
  const done = finishSeal;
  return [el('div', { class: 'lk-scrim', onclick: done }), el('section', { class: 'nte-result', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'lk-title' },
    el('span', { class: 'nte-result-badge' }, lockIcon('#FFD60A', 20), el('small', {}, 'SEALED')),
    el('div', { class: 'nte-result-card' },
      el('span', { class: 'lk-sub' }, '对外只公开这一串防伪码 · 内容改一个字，防伪码就全变'),
      el('span', { class: 'nte-hash' }, e.hash),
      el('span', { class: 'nte-result-meta' },
        e.content.signatures.map((x) => el('span', { class: 'nte-chip' }, `${x.layer} · ${x.vendor}`)),
        el('span', { class: 'nte-chip y' }, `${p.topic.due.slice(5).replace('-', '/')} 当众打开`))),
    el('div', { class: 'nte-band' }, el('h2', { id: 'lk-title' }, '已锁进保险箱')),
    el('div', { class: 'nte-result-f' },
      el('a', { class: 'nte-pill ghost-d sm', href: 'org.html#vault' }, '去档案馆看信封墙 →'),
      el('button', { type: 'button', class: 'nte-pill w', onclick: done }, '确认')))];
}

// 开奖 · 拆封核对 -------------------------------------------------------------------------
// The city shows the moment: the six checks tick through, then a result popup
// (PASS / FAIL at step N, the three accuracy numbers). The full 开奖报告 is in 档案馆.
let cancelCeremony = null;
function runCeremony() {
  if (cancelCeremony) cancelCeremony();
  const p = getPeriod(ui.pid);
  if (!p || !p.envelope) return;
  const run = ui.runId;
  cancelCeremony = ceremony(p, (v) => {
    if (run !== ui.runId) return;
    ui.verify = v;
    if (v.done) { setTimeout(() => { if (run === ui.runId) { ui.kind = 'settled'; renderPanel(); } }, 650); }
    renderPanel();
  });
}

function panelSettle() {
  const p = getPeriod(ui.pid);
  if (!p || !p.envelope) return null;
  const v = ui.verify;
  const at = v ? v.i : 0;
  const passed = v ? v.res.steps.slice(0, at).filter((x) => x.ok).length : 0;
  return modal(true,
    el('div', { class: 'nte-sheet' },
      el('div', { class: 'nte-sheet-h' },
        el('div', { class: 'nte-sheet-tt' }, el('h2', { class: 'lk-title', id: 'lk-title' }, '开奖 · 拆封核对'), el('span', { class: 'lk-sub' }, p.topic.question)),
        el('span', { class: 'nte-badge' + (v && v.done && !v.res.failAt ? ' ok' : '') }, el('b', {}, passed), el('small', {}, '/ 6 步'))),
      el('button', { type: 'button', class: 'nte-close nte-sheet-x', 'aria-label': '关闭', onclick: closePanel }, '✕'),
      el('div', { class: 'lk-body nte-sheet-b' },
        el('div', { class: 'sv-term' }, el('b', {}, '一键核对'), ` · ${p.topic.due.slice(0, 4)} 年 ${Number(p.topic.due.slice(5, 7))} 月这一期`),
        el('p', { class: 'lk-sub' }, '开奖日公布钥匙，任何人都能用同一个核对工具把整条记录从头查一遍。'),
        stepsList(v && v.res, at, !(v && v.done)))));
}

function panelSettled() {
  const p = getPeriod(ui.pid);
  const v = ui.verify;
  if (!p || !v || !v.done) return null;
  const res = v.res;
  const failed = res.failAt > 0;
  const bins = (p.topic.bins || []).map((b) => b.replace(/（.*）$/, ''));
  const done = () => closePanel();
  const again = () => { ui.kind = 'settle'; ui.verify = null; ui.runId++; renderPanel(); runCeremony(); };
  return [el('div', { class: 'lk-scrim', onclick: done }), el('section', { class: 'nte-result', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'lk-title' },
    el('span', { class: 'nte-result-badge' + (failed ? ' fail' : '') }, el('b', { class: 'sv-badge-t' }, failed ? '✕' : '✓'), el('small', {}, failed ? 'FAIL' : 'PASS')),
    el('div', { class: 'nte-result-card' },
      failed
        ? [el('span', { class: 'lk-sub' }, `第 ${res.failAt} 步：${VERIFY_STEPS[res.failAt - 1]}`), el('span', { class: 'sv-fail-d' }, res.steps[res.failAt - 1].detail), el('span', { class: 'lk-sub' }, failText(res.failAt))]
        : [el('span', { class: 'lk-sub' }, `实际结果：${bins[res.actual]} · ${res.hit ? 'AI 猜中了' : 'AI 没猜中'}`),
          el('div', { class: 'sv-trio' },
            el('div', { class: 'me' }, el('b', {}, acc(res.scores.brier)), el('small', {}, 'AI 准确度')),
            el('div', {}, el('b', {}, acc(res.scores.consensus)), el('small', {}, '大众')),
            el('div', {}, el('b', {}, acc(res.scores.lazy)), el('small', {}, '瞎猜')))]),
    el('div', { class: 'nte-band' + (failed ? ' fail' : '') }, el('h2', { id: 'lk-title' }, failed ? `第 ${res.failAt} 步失败` : '核对通过')),
    el('div', { class: 'nte-result-f' },
      el('a', { class: 'nte-pill ghost-d sm', href: `org.html#report-${p.id}` }, failed ? '去档案馆看哪里不对 →' : '去档案馆看开奖报告 →'),
      failed ? el('button', { type: 'button', class: 'nte-pill ghost-d sm', onclick: again }, '再核对一次') : null,
      el('button', { type: 'button', class: 'nte-pill w', onclick: done }, '确认')))];
}

// 信封墙 (the city's quick look; the full wall is in 档案馆) ------------------------------------
function envTile(p, onclick) {
  const open = !!p.settle;
  const state = open ? (p.settle.hit ? ['猜中', 'y'] : ['没猜中', 'r']) : ['锁着', ''];
  return el('button', { type: 'button', class: 'nte-env' + (open ? ' open' : ''), onclick, 'aria-label': open ? p.topic.question : `锁着的信封 ${p.envelope.hash.slice(0, 8)}` },
    el('span', { class: 'nte-env-art', 'aria-hidden': 'true' }, open ? null : el('i', { class: 'nte-env-lock' }, lockIcon('#111214', 12))),
    el('span', { class: 'nte-chip ' + state[1] }, state[0]),
    el('b', {}, open ? p.topic.question : '内容加密中'),
    el('span', { class: 'lk-mono' }, p.envelope.hash.slice(0, 16) + '…'));
}
function panelVault() {
  const list = loadPeriods().filter((p) => p.world && p.envelope);
  return side(
    head('保险箱', `${list.length} 个信封`),
    el('div', { class: 'lk-body' },
      el('p', { class: 'lk-sub' }, '锁进来的答案只露出一串防伪码。开奖日当众打开，任何人都能按同样步骤核对。'),
      list.length ? el('div', { class: 'nte-envs' }, list.map((p) => envTile(p, () => (p.settle ? openPanel('settle', p.id) : say(`${daysLeft(p.topic.due)} 天后开奖，到时当众打开`)))))
        : el('div', { class: 'lk-empty' }, '还没有信封。在题目卡上点「开始」，推演完把答案锁进来。'),
      el('a', { class: 'nte-pill ghost sm', href: 'org.html#vault', style: 'align-self:flex-start' }, '在档案馆看完整信封墙 →')));
}

// 你的组织 ----------------------------------------------------------------------------------
function panelOrg() {
  const org = activeOrg();
  const body = org.body || {};
  const pos = Object.values(body.positions || {});
  const checks = Object.values(body.checks || {}).filter((x) => x.enabled !== false);
  return side(
    head('你的组织', org.name),
    el('div', { class: 'lk-body' },
      el('p', { class: 'lk-sub' }, '它在城里和别的 AI 组织一起推演。每一步都按它自己写死的规矩走，规矩不让做的事，当天就会被拦下。'),
      el('div', { class: 'lk-sec' }, el('h3', {}, `岗位 · ${pos.length}`), el('p', {}, pos.map((x) => x.label).join(' → '))),
      el('div', { class: 'lk-sec' }, el('h3', {}, `写死的规矩 · ${checks.length}`), el('ul', { class: 'lk-chain' }, checks.map((x) => el('li', {}, x.message)))),
      el('div', { class: 'lk-sec' }, el('h3', {}, '问岗位'), el('div', { class: 'lk-chips' }, pos.map((x) => el('button', { type: 'button', class: 'lk-seg', onclick: () => openPanel('ask', 'pos:' + x.label) }, x.label))), el('p', { class: 'lk-sub' }, '推演跑起来以后，可以问每个岗位为什么这么判断、哪天被规矩拦下。')),
      org.fingerprint ? el('p', { class: 'lk-mono' }, '指纹 ' + org.fingerprint) : null,
      el('a', { class: 'lk-btn g sm', href: 'create-org.html', style: 'align-self:flex-start' }, '换一个 / 再建一个组织')));
}

// --- 文明演化: 演化 → next period, fast-forward, the 文明报告 -----------------------------------------
const ff = { busy: false };
const toastEl = el('div', { class: 'lk-civtoast', role: 'status', 'aria-live': 'polite', hidden: true });
document.body.append(toastEl);
let toastTimer = 0;
function toast(h, extra) {
  if (!h) return;
  const name = (id) => (h.snapshot.find((r) => r.id === id) || { name: id }).name;
  toastEl.hidden = false;
  toastEl.replaceChildren(
    el('span', { class: 'lk-ct-day' }, el('b', {}, h.day), el('small', {}, `第 ${h.period} 期 · ${civEra(h.day)}`)),
    el('span', { class: 'lk-ct-t' },
      el('b', {}, `AI 准确度 ${h.acc} · 大众 ${h.crowd}`),
      el('span', {}, [h.died.length ? `${h.died.map(name).join('、')}清盘` : '', h.born.length ? `${h.born.map(name).join('、')}入场` : ''].filter(Boolean).join(' · ') || '没有机构清盘，也没有新机构'),
      extra ? el('small', {}, extra) : null));
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toastEl.hidden = true; }, 2600);
}

/**
 * This period's questions, straight from civ.js — right after 进入下一期 the city has not
 * rendered yet, so window.LiteQS can still hold the last period's.
 */
function periodQS() {
  const app = comp();
  const own = civQuestions(civ());
  const QS = own ? { ...own } : Object.fromEntries(Object.entries(window.LiteQS || {}).filter(([k]) => k !== 'q4'));
  if (app && app.state.userQ) QS.q4 = app.state.userQ;
  return QS;
}

/** The opened questions of this period → 演化 (civ.js). */
function doEvolve(show) {
  const cv = civ();
  const QS = periodQS();
  const ps = Object.keys(QS).map((qid) => mirrorOf(qid, QS[qid])).filter((x) => x && x.settle);
  const bodies = Object.fromEntries(availableOrgs().map((o) => [o.ontology_id, o.body]));
  syncUserOrgs(cv, availableOrgs());
  const h = civEvolve(cv, ps, bodies);
  if (!h) { say('这一期还没有开奖的题：先把至少一道题锁进保险箱，再开奖'); return null; }
  const app = comp();
  if (app) app.setState({ dayIdx: 999 });
  renderMap(); renderCta();
  if (show) openPanel('evolve');
  return h;
}

/** Next period: the city's question card starts over with the period's own three questions. */
function advancePeriod(silent) {
  const cv = civ();
  if (!civAdvance(cv)) return false;
  ui.advancing = true;
  setTimeout(() => { ui.advancing = false; }, 3000);
  resetPeriod();
  setPeriodQuestions(cv.period);
  closePanel();
  const app = comp();
  app.setState({ settled: false, Q: {}, qSel: 'q1', sealOpen: false, attrOpen: false, userQ: null, flash: false, pBets: {}, betsToday: 0, dayIdx: 999, qMin: false, selOrg: '', civP: cv.period });
  if (!silent) say(`第 ${cv.period} 期开始：文明第 ${dayOf(cv)} 天，城里现在有 ${aliveOf(cv.roster).length} 家机构`);
  return true;
}

/** Every question of this period run, sealed (four vendors) and opened without the ceremonies. */
async function settleAllQuietly() {
  const app = comp();
  const QS = periodQS();
  const Q = { ...(app.state.Q || {}) };
  for (const qid of Object.keys(QS)) {
    const p = await ensureMirror(qid, QS[qid]);
    if (!p) continue;
    if (!p.sim) await simulate(p);
    if (!p.envelope) { p.seal.signatures = LAYERS.map((l, i) => ({ layer: l.id, vendor: VENDORS[i], signed: true })); await seal(p); }
    if (!p.settle) { const res = await verify(p); if (!res.failAt) { p.settle = { ...res, settled_at: new Date().toISOString() }; p.stage = 'settled'; } }
    savePeriod(p);
    Q[qid] = { ...(Q[qid] || {}), stage: p.settle ? 'settled' : 'sealed', day: 20 };
  }
  app.setState({ settled: true, Q });
}

/** 快进一期: run, seal and open what is left of this period, 演化, into the next one. */
async function ffPeriod() {
  const c = current();
  if (!c) return null;
  if (Object.values(c.st.Q || {}).some((q) => q.stage === 'sim')) { say('有题正在推演，等它跑完再快进'); return null; }
  const cv = civ();
  if (finished(cv)) return null;
  if (!evolved(cv)) { await settleAllQuietly(); await new Promise((ok) => setTimeout(ok, 60)); }
  const h = doEvolve(false);
  if (!h) return null;
  toast(h);
  if (!finished(civ())) advancePeriod(true);
  return h;
}
async function ffRun(toEnd) {
  if (ff.busy) return;
  ff.busy = true;
  closePanel();
  renderCta();
  try {
    do {
      const h = await ffPeriod();
      if (!h) break;
      await new Promise((ok) => setTimeout(ok, toEnd ? 1500 : 400));
    } while (toEnd && !finished(civ()));
  } finally { ff.busy = false; renderCta(); }
  if (toEnd && finished(civ())) openPanel('civreport');
}
document.addEventListener('click', (e) => {
  const t = e.target.closest && e.target.closest('.lite-ff');
  if (t) ffRun(t.dataset.to === 'end');
});

/** Full reset (tray 「重置演示」 or the demo): back to 第 1 期, 文明第 40 天. */
function resetCivilisation() {
  loadPeriods().filter((p) => p.id.startsWith('w_')).forEach((p) => deletePeriod(p.id));
  resetCiv();
  setPeriodQuestions(1);
}

/** 「X 的后代」, with a space after a name that ends in a Latin letter (「早期 VC 的后代」). */
const kin = (name) => `${name}${/[A-Za-z0-9]$/.test(name) ? ' ' : ''}的后代`;

const sparkPath = (vals, w, h, lo, hi) => vals.map((v, i) => `${i ? 'L' : 'M'} ${(vals.length === 1 ? w / 2 : (i / (vals.length - 1)) * w).toFixed(1)} ${(h - ((v - lo) / (hi - lo)) * h).toFixed(1)}`).join(' ');
/** AI and the crowd, one point per period. */
function accChart(hist, w = 520, h = 120) {
  const ai = hist.map((x) => x.acc);
  const cr = hist.map((x) => x.crowd);
  const lo = Math.min(40, ...ai, ...cr) - 2;
  const hi = Math.max(80, ...ai, ...cr) + 2;
  return el('figure', { class: 'lk-acc' },
    sv('svg', { viewBox: `-8 -8 ${w + 16} ${h + 16}`, role: 'img', 'aria-label': `每期 AI 准确度 ${ai.join('、')}，大众 ${cr.join('、')}` },
      sv('line', { x1: 0, x2: w, y1: h - ((50 - lo) / (hi - lo)) * h, y2: h - ((50 - lo) / (hi - lo)) * h, class: 'g' }),
      sv('path', { d: sparkPath(cr, w, h, lo, hi), class: 'cr' }),
      sv('path', { d: sparkPath(ai, w, h, lo, hi), class: 'ai' }),
      ...ai.map((v, i) => sv('circle', { cx: ai.length === 1 ? w / 2 : (i / (ai.length - 1)) * w, cy: h - ((v - lo) / (hi - lo)) * h, r: 4, class: 'ai' }))),
    el('figcaption', {}, el('span', { class: 'ai' }, 'AI 准确度'), el('span', { class: 'cr' }, '大众'), el('span', {}, '虚线 = 50（瞎猜）')));
}

function panelEvolve() {
  const cv = civ();
  const h = cv.history[cv.history.length - 1];
  if (!h) return null;
  const snapBefore = cv.history.length > 1 ? cv.history[cv.history.length - 2].snapshot : cv.start;
  const name = (id) => (h.snapshot.find((r) => r.id === id) || { name: id }).name;
  const rows = Object.keys(h.pnl).map((id) => ({ r: h.snapshot.find((x) => x.id === id), before: (snapBefore.find((x) => x.id === id) || { capital: RULES.start }).capital, pnl: h.pnl[id], ret: h.ret[id] }))
    .filter((x) => x.r).sort((a, b) => b.ret - a.ret);
  const best = rows.filter((x) => !isUser(x.r))[0];
  const from = cv.history.length > 1 ? cv.history[cv.history.length - 2].day : START_DAY;
  return modal(false,
    el('div', { class: 'nte-sheet' },
      el('div', { class: 'nte-sheet-h' },
        el('div', { class: 'nte-sheet-tt' }, el('h2', { class: 'lk-title', id: 'lk-title' }, `第 ${h.period} 期演化`),
          el('span', { class: 'lk-sub' }, `按开奖结果给每家机构结算：资金低于 ${RULES.windUp} 清盘；收益最高且 ≥ +${Math.round(RULES.spawnAt * 100)}% 的复制出后代；少于 ${RULES.minAlive} 家时外来者入场`)),
        el('span', { class: 'nte-badge' }, el('b', {}, h.day), el('small', {}, `从第 ${from} 天`))),
      el('button', { type: 'button', class: 'nte-close nte-sheet-x', 'aria-label': '关闭', onclick: closePanel }, '✕'),
      el('div', { class: 'lk-body nte-sheet-b' },
        el('div', { class: 'lk-cnow' }, el('span', { class: 'lk-k' }, `${civEra(h.day)} · 本期 ${h.questions.length} 道题`), el('b', {}, `AI 准确度 ${h.acc} · 大众 ${h.crowd}`),
          el('span', { class: 'lk-dvline' + (h.acc >= h.crowd ? '' : ' hi') }, h.acc > h.crowd ? 'AI 比大众准' : h.acc === h.crowd ? '和大众一样' : 'AI 不如大众')),
        el('div', { class: 'lk-csec' }, el('h3', {}, '本期的题'),
          h.questions.map((q) => el('div', { class: 'nte-row lk-evq' }, el('div', {}, el('div', { class: 't' }, q.title), el('div', { class: 'd' }, `开出「${q.actual}」· AI 觉得最可能「${q.top}」`)),
            el('span', { class: 'nte-chip' + (q.hit ? ' y' : '') }, `AI ${q.ai} · 大众 ${q.crowd}`)))),
        el('div', { class: 'lk-csec' }, el('h3', {}, '各家结算'),
          el('div', { class: 'lk-evrows' }, rows.map((x) => el('div', { class: 'lk-evrow' + (x.r.died === h.period ? ' dead' : '') + (x === best && x.ret >= RULES.spawnAt * 100 ? ' best' : '') },
            el('b', {}, x.r.name),
            el('span', { class: 'lk-k' + (isUser(x.r) ? ' lk-mine' : '') }, isUser(x.r) ? '你的组织' : FORMULAS[x.r.f].name),
            el('span', { class: 'lk-evbar' }, el('i', { style: `width:${Math.min(100, (x.r.capital / Math.max(...rows.map((y) => y.r.capital), RULES.start)) * 100)}%` })),
            el('span', { class: 'lk-evnum' }, `${Math.round(x.before)} → ${Math.round(x.r.capital)}`),
            el('em', { class: x.pnl >= 0 ? 'up' : 'down' }, `${x.ret > 0 ? '+' : ''}${x.ret}%`),
            x.r.died === h.period ? el('span', { class: 'nte-chip r' }, '清盘') : null)))),
        el('div', { class: 'lk-csec' }, el('h3', {}, '新入场'),
          h.born.length ? h.born.map((id) => { const r = h.snapshot.find((x) => x.id === id); return el('div', { class: 'nte-row lk-evq' }, el('div', {}, el('div', { class: 't' }, r.name, el('i', { class: 'lk-new' }, 'NEW')), el('div', { class: 'd' }, r.parent ? `${kin(name(r.parent))}：${r.mutation}` : `外来者：用「${FORMULAS[r.f].name}」下单，资金 ${r.capital}`))); })
            : el('p', { class: 'lk-sub' }, best && best.ret < RULES.spawnAt * 100 ? `最好的${best.r.name}只赚了 ${best.ret}%，不到 +${Math.round(RULES.spawnAt * 100)}%，这一期没有后代。` : '城里没有空地块了。'))),
      el('div', { class: 'nte-sheet-f' },
        el('a', { class: 'nte-pill ghost-d sm', href: 'org.html#civ' }, '档案馆 · 文明史 →'),
        finished(cv) ? el('button', { type: 'button', class: 'nte-pill y', onclick: () => openPanel('civreport') }, `看 ${h.day} 天文明报告`)
          : [el('button', { type: 'button', class: 'nte-pill ghost-d sm', onclick: () => { closePanel(); advancePeriod(true); ffRun(true); } }, `快进到第 ${END_DAY} 天`),
            el('button', { type: 'button', class: 'nte-pill y', onclick: () => advancePeriod() }, `进入第 ${h.period + 1} 期 →`)])));
}

function panelCivReport() {
  const cv = civ();
  if (!cv.history.length) return null;
  const sm = civSummary(cv);
  const board = formulaBoard(cv);
  const maxAbs = Math.max(1, ...board.map((x) => Math.abs(x.pnl)));
  const gone = cv.roster.filter((r) => r.died).sort((a, b) => a.died - b.died);
  const kids = cv.roster.filter((r) => r.born > 0);
  const nameOf = (id) => (cv.roster.find((x) => x.id === id) || { name: id }).name;
  const better = sm.acc.filter((v, i) => v > sm.crowd[i]).length;
  return modal(false,
    el('div', { class: 'nte-sheet' },
      el('div', { class: 'nte-sheet-h' },
        el('div', { class: 'nte-sheet-tt' }, el('h2', { class: 'lk-title', id: 'lk-title' }, `${sm.day} 天文明报告`),
          el('span', { class: 'lk-sub' }, `${sm.periods} 期 · ${sm.periods * 3} 道题。城市怎么变，全部由每期的开奖结果按固定规则算出来（结果是演示用的预设）`)),
        el('span', { class: 'nte-badge' }, el('b', {}, sm.day), el('small', {}, civEra(sm.day)))),
      el('button', { type: 'button', class: 'nte-close nte-sheet-x', 'aria-label': '关闭', onclick: closePanel }, '✕'),
      el('div', { class: 'lk-body nte-sheet-b' },
        el('div', { class: 'lk-civstats' },
          [['开局', `${sm.startN} 家`], ['现在', `${sm.aliveN} 家`], ['清盘', `${sm.diedN} 家`], ['诞生', `${sm.bornN} 家`]].map(([k, v]) => el('div', {}, el('small', {}, k), el('b', {}, v)))),
        el('div', { class: 'lk-csec' }, el('h3', {}, '有没有变准'),
          accChart(cv.history),
          el('p', { class: 'lk-sub' }, `${sm.periods} 期里，AI 有 ${better} 期比大众准。曲线是多少就画多少，没有为了好看去挑结果。`)),
        el('div', { class: 'lk-csec' }, el('h3', {}, '哪种公式活得最好（累计盈亏）'),
          el('div', { class: 'lk-evrows' }, board.map((x) => el('div', { class: 'lk-fbrow' },
            el('b', {}, x.name), el('span', { class: 'lk-fbbar' + (x.pnl < 0 ? ' neg' : '') }, el('i', { style: `width:${(Math.abs(x.pnl) / maxAbs) * 100}%` })), el('em', { class: x.pnl >= 0 ? 'up' : 'down' }, `${x.pnl > 0 ? '+' : ''}${Math.round(x.pnl)}`))))),
        sm.users.length ? el('div', { class: 'lk-csec' }, el('h3', {}, '你的组织'),
          el('p', { class: 'lk-sub' }, sm.users.map((r) => `${r.name}：${r.died ? `第 ${r.died} 期清盘` : `资金 ${Math.round(r.capital)}`}${(r.joins || 1) > 1 ? `（第 ${r.joins} 次入场）` : ''}`).join(' · '))) : null,
        el('div', { class: 'lk-csec' }, el('h3', {}, `从第 ${START_DAY} 天活到现在`),
          el('p', { class: 'lk-sub' }, sm.founders.length ? sm.founders.map((r) => `${r.name}（${Math.round(r.capital)}）`).join('、') : '一家都没有：开局的九家全都离场了。')),
        el('div', { class: 'lk-csec' }, el('h3', {}, '离场的'),
          el('p', { class: 'lk-sub' }, gone.length ? gone.map((r) => `第 ${r.died} 期 ${r.name}`).join(' · ') : '没有机构清盘。')),
        el('div', { class: 'lk-csec' }, el('h3', {}, '诞生的'),
          el('p', { class: 'lk-sub' }, kids.length ? kids.map((r) => `第 ${r.born} 期 ${r.name}${r.parent ? `（${kin(nameOf(r.parent))}）` : '（外来者）'}`).join(' · ') : '没有新机构。'))),
      el('div', { class: 'nte-sheet-f' },
        el('a', { class: 'nte-pill ghost-d sm', href: 'org.html#civ' }, '档案馆 · 文明史 →'),
        el('button', { type: 'button', class: 'nte-pill y', onclick: closePanel }, '回到城里'))));
}

// --- the card's 锁进保险箱 goes through the 封存台 -----------------------------------------------
window.addEventListener('click', (e) => {
  const b = e.target.closest && e.target.closest('[data-guide="g-seal"]');
  if (!b) return;
  e.stopPropagation(); e.preventDefault();
  const c = current();
  if (!c) return;
  (async () => {
    const p = await ensureMirror(c.qid, c.QD);
    if (p && !p.sim) { await simulate(p); savePeriod(p); }
    openPanel('seal');
  })();
}, true);


// --- 一键演示 ------------------------------------------------------------------------------
// One button (top bar, next to 建组织) runs the whole period for an audience: reset the
// demo, 推演 the first question, sign the four layers one by one and lock the answer in
// the 保险箱, fast-forward to 开奖 and tick through the six checks. Every step goes
// through the same functions a person's clicks use; a caption bar says what is
// happening and 停止 hands control back at any point.
const DEMO_STEPS = ['推演', '质疑重跑', '锁进保险箱', '开奖', '核对', '演化', `快进到第 ${END_DAY} 天`];
const demo = { run: 0, step: -1, text: '', done: false };
const demoBar = el('div', { class: 'lk-demo', role: 'status', 'aria-live': 'polite', hidden: true });
document.body.append(demoBar);

function renderDemo() {
  renderCta();
  if (demo.step < 0) { demoBar.hidden = true; return; }
  demoBar.hidden = false;
  demoBar.replaceChildren(...[
    el('span', { class: 'nte-tab' }, el('i', { 'aria-hidden': 'true' }, '▶'), '一键演示'),
    el('ol', { class: 'lk-demo-steps' }, DEMO_STEPS.map((t, i) => el('li', { class: i < demo.step || demo.done ? 'ok' : i === demo.step ? 'cur' : '' }, el('b', {}, i + 1), t))),
    el('span', { class: 'lk-demo-t' }, demo.text),
    demo.done
      ? [el('a', { class: 'nte-pill y sm', href: 'org.html#civ' }, '去档案馆看文明史 →'), el('button', { type: 'button', class: 'nte-pill ghost sm', onclick: startDemo }, '再演示一次'), el('button', { type: 'button', class: 'nte-close lk-demo-x', 'aria-label': '关闭', onclick: stopDemo }, '✕')]
      : el('button', { type: 'button', class: 'nte-pill w sm', onclick: stopDemo }, '停止')].flat());
}
function stopDemo() { demo.run++; demo.step = -1; demo.done = false; renderDemo(); }

class DemoStopped extends Error {}
function startDemo() {
  const run = ++demo.run;
  const alive = () => { if (run !== demo.run) throw new DemoStopped(); };
  const wait = (ms) => new Promise((ok) => setTimeout(ok, ms)).then(alive);
  const until = async (fn, ms = 40000) => { const t0 = Date.now(); while (!fn()) { if (Date.now() - t0 > ms) throw new DemoStopped(); await wait(150); } };
  const say_ = (step, text) => { demo.step = step; demo.text = text; demo.done = false; renderDemo(); };
  const app = comp();
  if (!app) return;

  (async () => {
    // a clean city: the demo always starts from 第 1 题, nothing run yet
    closePanel();
    say_(0, `先把城市重置到文明第 ${START_DAY} 天，从第 1 期第 1 道题开始`);
    resetCivilisation();
    resetPeriod();
    app.setState({ settled: false, pBets: {}, swapped: {}, plotSel: '', guideClicked: true, guideOff: true, betsToday: 0, Q: {}, qSel: 'q1', sealOpen: false, attrOpen: false, userQ: null, qMin: false, rel: false, drawer: '', chat: false, connecting: false, launch: false, dayIdx: 999, selOrg: '' });
    await wait(900);

    // 1 推演
    say_(0, '城里的 AI 们开始推演：20 个交易日，消息先到机构，再被 KOL 放大，最后才传到散户');
    await until(() => document.querySelector('[data-guide="g-q"]'));
    ui.closedSim = {};
    document.querySelector('[data-guide="g-q"]').click();
    await until(() => current() && current().ws === 'sim');
    await until(() => current().ws === 'done');
    say_(0, '20 天跑完，再把整段重演 200 遍取平均，四个选项的可能性出来了');
    if (ui.kind !== 'sim') openPanel('sim');
    await until(() => { const c = current(); return c.p && c.p.convPlayed; });
    await wait(1600);

    // 2 质疑 / 补充 → 第 2 版 (the sandbox loop)
    say_(1, '不满意？质疑一条消息、补充一条漏掉的，按新的前提假设让城里重跑一遍');
    openPanel('challenge');
    await wait(1200);
    {
      const p1 = current().p;
      const opt = challengeOptions(p1);
      const odds1 = oddsAt(p1, 20);
      const topBin = shortBins(p1)[odds1.indexOf(Math.max(...odds1))];
      const second = odds1.map((v, i) => [v, i]).sort((a, b) => b[0] - a[0])[1][1];
      ui.draft = [(opt.news.find((n) => n.bin === topBin) || opt.news[0]).lighter];
      renderPanel();
      await wait(1300);
      ui.draft.push(opt.add[second]);
      renderPanel();
      await wait(1600);
    }
    await rerun();
    await until(() => current().ws === 'sim');
    say_(1, '第 2 版：同样的城市、同样的随机种子，只改了前提假设');
    await until(() => current().ws === 'done');
    openPanel('sim');
    await until(() => { const c = current(); return c.p && c.p.convPlayed; });
    { const dl = versionDelta(current().p); say_(1, `第 2 版的结论出来了：比第 1 版 ${dl ? dl.text : '几乎没变'}，满意了就锁进保险箱`); }
    await wait(2400);

    // 3 锁进保险箱: four layers, four different vendors, one by one
    const c = current();
    say_(2, '四位审签人各签一层，而且必须来自不同的模型厂商');
    openPanel('seal');
    await wait(900);
    const sigs = c.p.seal.signatures;
    sigs.forEach((sg) => { sg.signed = false; });
    renderPanel();
    for (let i = 0; i < sigs.length; i++) {
      await wait(650);
      sigs[i].signed = true;
      sigs[i].vendor = VENDORS[i];
      savePeriod(c.p);
      renderPanel();
    }
    await wait(1000);
    say_(2, '签齐了，锁进保险箱：信封里写明用的是第 2 版和它的前提假设');
    await sealNow(c.p, c.qid);
    await wait(2600);
    finishSeal();
    await wait(1800);

    // 3 开奖
    say_(3, '快进到开奖日：公布钥匙，当众打开信封');
    await until(() => document.querySelector('[data-guide="g-ff"]'));
    document.querySelector('[data-guide="g-ff"]').click();
    await until(() => ui.kind === 'settle');

    // 4 核对
    say_(4, '任何人都能按同样的 6 步把整条记录核对一遍');
    await until(() => ui.kind === 'settled');
    await wait(2600);

    // 6 演化: the city settles the period and moves on
    say_(5, '演化：按开奖结果给城里每家机构结算，亏光的清盘，赚最多的复制出后代');
    closePanel();
    await settleAllQuietly();
    await wait(400);
    doEvolve(true);
    await wait(5200);

    // 7 快进 to 第 240 天
    say_(6, `快进：每一期都推演、封存、开奖、演化，一直到文明第 ${END_DAY} 天`);
    closePanel();
    advancePeriod(true);
    await ffRun(true);
    await until(() => ui.kind === 'civreport', 120000);
    demo.step = 6; demo.done = true; demo.text = `演示完成：${dayOf(civ())} 天里，城里的机构换了一批；每一步都由开奖结果算出来`;
    renderDemo();
  })().catch((e) => { if (!(e instanceof DemoStopped)) { console.error(e); stopDemo(); } });
}
document.addEventListener('click', (e) => { if (e.target.closest && e.target.closest('.lite-demo-btn')) startDemo(); });

// --- the city's entrance wipe ---------------------------------------------------------------
// The bands sit paused off screen (lite.css) until the page has painted and gone idle: a
// band sweeping over the city while its first render is still landing can leave stale
// black slivers in the bottom-left corner. Once the wipe is gone, the stage gets one
// imperceptible opacity nudge so the whole screen is recomposited and nothing lingers.
const wipeSeen = new WeakSet();
const afterFrames = (fn) => requestAnimationFrame(() => requestAnimationFrame(fn));
const whenIdle = (fn) => (window.requestIdleCallback ? requestIdleCallback(fn, { timeout: 600 }) : setTimeout(fn, 200));
function repaintStage() {
  const s = document.querySelector('[data-groot]');
  if (!s) return;
  s.style.opacity = '0.999';
  afterFrames(() => { s.style.opacity = ''; });
}
function finishWipe(w) {
  if (w.hasAttribute('data-lite-done')) return;
  w.setAttribute('data-lite-done', '');
  afterFrames(repaintStage);
}
function retireWipes() {
  document.querySelectorAll('.n-wipe:not([data-lite-done])').forEach((w) => {
    if (wipeSeen.has(w)) return;
    wipeSeen.add(w);
    afterFrames(() => whenIdle(() => {
      w.setAttribute('data-lite-go', '');
      setTimeout(() => finishWipe(w), 1600);
    }));
  });
}
retireWipes();
document.addEventListener('dc:render', retireWipes);
// back from a background tab: a wipe that was already sweeping is stale, drop it
document.addEventListener('visibilitychange', () => { if (!document.hidden) document.querySelectorAll('.n-wipe[data-lite-go]').forEach(finishWipe); });

// --- wiring -------------------------------------------------------------------------------
let pulled = false;
let lastWs = '';
function onRender() {
  if (!window.LiteQS) return;
  if (!pulled) { pulled = true; pullIntoCity(); }
  renderSlot();
  renderMap();
  renderAskSlot();
  renderCta();
  pushFromCity();
  const c = current();
  if (!c) return;
  // the 推演台 opens by itself when a run starts (unless you closed it during this run)
  const wsKey = c.qid + c.ws;
  if (wsKey !== lastWs) {
    lastWs = wsKey;
    // the 推演台 no longer opens by itself: the city plays the run, the deck is the record
  }
  // the city re-renders on every clock tick; the 推演台 only needs to follow the day
  if (ui.kind === 'sim') { const k = c.qid + c.ws + c.day + (c.p ? rankP(c.p) : ''); if (k !== ui.simKey) { ui.simKey = k; renderPanel(); } }
}
document.addEventListener('dc:render', onRender);
// the period moved on somewhere else (the map page, another tab): the card starts over with
// the new period's questions instead of showing the last period's stages
document.addEventListener('dc:render', () => {
  const app = comp();
  if (!app) return;
  const n = civ().period;
  if (app.state.civP === n) return;
  if (app.state.civP === undefined || ui.advancing) { app.setState({ civP: n }); return; }
  // not a 重置演示: keep the civilisation (the sawSettled reset below checks this flag)
  ui.advancing = true;
  setTimeout(() => { ui.advancing = false; }, 3000);
  app.setState({ civP: n, settled: false, Q: {}, qSel: 'q1', sealOpen: false, attrOpen: false, userQ: null, dayIdx: 999, selOrg: '' });
});
// 新手引导: skipped or finished once → remembered (build.mjs reads it back on load and on 重置演示)
document.addEventListener('dc:render', () => {
  const app = comp();
  if (!app || !app.state.guideOff) return;
  try { if (localStorage.getItem('loka.lite.guideOff.v1') !== '1') localStorage.setItem('loka.lite.guideOff.v1', '1'); } catch (e) { /* private mode */ }
});
window.addEventListener('hashchange', () => pullIntoCity());
window.addEventListener('storage', (e) => { if (e.key === 'loka.lite.periods.v1') { pullIntoCity(); const s = document.getElementById('lite-qlink'); if (s) s.dataset.key = ''; renderSlot(); renderMap(); } });
let sawSettled = false;
document.addEventListener('dc:render', () => {
  const app = comp();
  if (!app) return;
  if (app.state.settled) sawSettled = true;
  else if (sawSettled && !app.state.userQ && !Object.keys(app.state.Q || {}).length) {
    sawSettled = false;
    if (ui.advancing) { ui.advancing = false; return; }   // 进入下一期, not a reset
    resetCivilisation();
    app.setState({ dayIdx: 999 });
    closePanel(); renderMap();
  }
});
if (comp()) onRender();
