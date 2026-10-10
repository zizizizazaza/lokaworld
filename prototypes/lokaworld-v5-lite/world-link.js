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
  availableOrgs, simulate, sealChecks, seal, verify, worldPeriod, toUserQ,
} from './period.js';
import { BINS, QUESTIONS, setResult, resetPeriod } from './state.js';
import { stepsList, ceremony, failText, acc as accOf } from './settle-view.js';

const ORG_KEY = 'loka.lite.activeOrg.v1';
const RANK_W = { idle: 0, sim: 1, done: 2, sealed: 3, settled: 4 };
const rankP = (p) => (p.settle ? 4 : p.envelope ? 3 : p.sim ? 2 : 0);
// map positions (% of the city camera), in the 规则 · ontology quarter
const HQ = { l: 45.5, t: 87 };
const VAULT = { l: 31.5, t: 80 };
const BIN_COLORS = ['#8C939B', '#5DA9D6', '#FFD60A', '#FF8A5B'];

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
const mirrorOf = (qid, QD) => loadPeriods().find((p) => p.world && p.world.qid === qid && p.world.hash === QD.hash) || null;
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

window.LiteLink = {
  envHash(qid) { const QS = window.LiteQS || {}; const QD = QS[qid]; const p = QD && mirrorOf(qid, QD); return p && p.envelope ? p.envelope.hash : ''; },
};

const pending = new Set();
async function ensureMirror(qid, QD) {
  let p = mirrorOf(qid, QD);
  if (p || pending.has(qid + QD.hash)) return p;
  pending.add(qid + QD.hash);
  p = await worldPeriod(qid, QD, activeOrg());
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
  const wantP = hp.get('p') ? getPeriod(hp.get('p')) : null;
  if (!st.userQ || (wantP && (!wantP.world || wantP.world.qid === 'q4') && st.userQ.hash !== (wantP.world ? wantP.world.hash : wantP.topic.hash))) {
    const src = wantP || loadPeriods().find((p) => p.topic.locked_at && (!p.world || p.world.qid === 'q4'));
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
  const key = [qid, QD.hash, ws, p ? p.id + rankP(p) + p.org.ontology_id : '-', activeOrgId()].join('|');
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
  const link = go ? el('button', { type: 'button', class: 'lq-go', onclick: go[1] }, go[0]) : el('span', { class: 'lq-k' }, '点「开始」后，推演台会显示你的组织每天怎么决策');
  slot.replaceChildren(orgRow, link);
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
  const key = [org.ontology_id, org.name, ws, day, sealedN, bubble ? bubble.blocked : '', open, ui.kind === 'vault'].join('|');
  if (layer.dataset.key === key) return;
  layer.dataset.key = key;
  const lockSvg = sv('svg', { viewBox: '0 0 16 18', width: 12, height: 13, 'aria-hidden': 'true' }, sv('rect', { x: 2, y: 8, width: 12, height: 9, rx: 1.5, fill: '#111214' }), sv('path', { d: 'M4.5 8 V5.5 a3.5 3.5 0 0 1 7 0 V8', fill: 'none', stroke: '#111214', 'stroke-width': 2 }));
  layer.replaceChildren(...[
    el('span', { class: 'nte-ring' + (ws === 'sim' ? ' live' : '') + (open ? ' pk' : ''), style: `left:${HQ.l}%;top:${HQ.t}%`, 'aria-hidden': 'true' }),
    el('button', { type: 'button', class: 'lk-mark', style: `left:${HQ.l}%;top:${HQ.t}%`, 'aria-label': `你的组织：${org.name}`, onclick: () => openPanel(ws === 'idle' ? 'org' : 'sim') },
      el('span', { class: 'nte-tag' + (open ? ' on' : '') }, el('i', { 'aria-hidden': 'true' }, '◆'), el('span', {}, el('b', {}, org.name), el('small', {}, ws === 'sim' ? `推演中 · 第 ${day} 天` : '你的组织 · 参与推演')))),
    bubble ? el('div', { class: 'lk-bubble nte-paper' + (bubble.blocked ? ' blocked' : ''), style: `left:${HQ.l}%;top:${HQ.t}%` },
      el('span', { class: 'lk-bub-h' }, el('b', {}, `D${bubble.day}`), bubble.who, bubble.blocked ? el('span', { class: 'nte-chip r' }, '被规矩拦下') : null),
      el('span', { class: 'lk-bub-t' }, bubble.text)) : null,
    el('span', { class: 'nte-ring' + (ui.kind === 'vault' ? ' pk' : ''), id: 'lk-vault-ring', style: `left:${VAULT.l}%;top:${VAULT.t}%`, 'aria-hidden': 'true' }),
    el('button', { type: 'button', class: 'lk-mark', id: 'lk-vault', style: `left:${VAULT.l}%;top:${VAULT.t}%`, 'aria-label': `保险箱，里面有 ${sealedN} 个信封`, onclick: () => openPanel('vault') },
      el('span', { class: 'nte-tag' + (ui.kind === 'vault' ? ' on' : '') }, el('i', { 'aria-hidden': 'true' }, lockSvg), el('span', {}, el('b', {}, '保险箱'), el('small', {}, sealedN ? `${sealedN} 个信封 · 开奖才打开` : '还没有信封')))),
  ].filter(Boolean));
}

function flyEnvelope() {
  const layer = document.getElementById('lite-map');
  if (!layer) return;
  const env = el('span', { class: 'lk-env', style: `left:${HQ.l}%;top:${HQ.t - 4}%`, 'aria-hidden': 'true' });
  layer.append(env);
  requestAnimationFrame(() => requestAnimationFrame(() => { env.style.left = VAULT.l + '%'; env.style.top = (VAULT.t - 4) + '%'; env.style.transform = 'scale(.6)'; }));
  setTimeout(() => { env.remove(); const v = document.getElementById('lk-vault-ring'); if (v) { v.classList.remove('glow'); void v.offsetWidth; v.classList.add('glow'); } }, 1200);
}

// --- panels -------------------------------------------------------------------------------
const layerEl = el('div', { class: 'lk-layer' });
document.body.append(layerEl);
const ui = { kind: null, pid: null, selDay: null, conv: null, convTimer: null, verify: null, closedSim: {}, runId: 0 };

function closePanel() {
  if (ui.kind === 'sim') { const c = current(); if (c && c.p) ui.closedSim[c.p.id] = true; }
  if (cancelCeremony) { cancelCeremony(); cancelCeremony = null; }
  ui.kind = null; ui.pid = null; ui.verify = null; ui.runId++;
  clearInterval(ui.convTimer); ui.conv = null;
  layerEl.replaceChildren();
  rendered = '';
  renderMap();
  if (location.hash === '#vault') history.replaceState(null, '', location.pathname + location.search);
}
function openPanel(kind, pid) {
  ui.kind = kind; ui.pid = pid || null; ui.selDay = null; ui.verify = null; ui.runId++; ui.openedAt = Date.now();
  const c = current();
  ui.simKey = c ? c.qid + c.ws + c.day + (c.p ? rankP(c.p) : '') : '';
  renderPanel();
  if (kind === 'settle') runCeremony();
  renderMap();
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
  const fn = { sim: panelSim, seal: panelSeal, sealed: panelSealed, settle: panelSettle, settled: panelSettled, vault: panelVault, org: panelOrg }[ui.kind];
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
  const rows = el('div', { class: 'lk-steps' },
    row(1, '消息来了', el('div', { class: 'd' }, d.shock ? `「${d.shock}」 · 先到 ${d.arrived.join('、') || '—'}` : (d.arrived.length ? `前几天的消息今天才传到 ${d.arrived.join('、')}` : '没有新消息'))),
    row(2, '研究所和 KOL', el('div', { class: 'd' }, d.info.length ? d.info.map((x) => el('div', {}, x)) : '安静的一天')),
    row(3, `${p.org.name} 内部决策`, el('div', { class: 'lk-chain' }, d.chain.filter((x, i) => i === 0 || x.blocked || /押第/.test(x.text)).map((x) => el('div', { class: x.blocked ? 'blk' : '' }, el('b', {}, `${x.who} · ${x.act}`), x.text))), blocked ? 'fail' : 'cur'),
    row(4, '成交', el('div', { class: 'd' }, `${d.volume} 手 · ` + d.price.map((v, i) => `${bins[i]} ${pct(v)}`).join(' / '))),
    row(5, '记账', el('div', { class: 'd' }, `${p.org.name}现在看：` + d.org.map((v, i) => `${bins[i]} ${pct(v)}`).join(' / '))));

  const top = el('div', { class: 'lk-sim-top' },
    el('span', { class: 'nte-num lk-bignum' }, el('b', {}, sel), el('small', {}, `day / ${DAYS}`)),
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
        el('span', { class: 'lk-sub', style: 'text-align:right' }, ui.conv != null ? '重演中…' : `可能偏差 ±${(sim.error * 100).toFixed(1)}% · ${p.org.name}押得最重：${bins[sim.heavy]}`)),
      el('div', { class: 'nte-bar' }, el('i', { style: `width:${(k / sim.converge.length) * 100}%` })),
      el('div', { class: 'nte-dist' }, dist.map((v, i) => el('div', { class: 'r' + (i === topI ? ' top' : '') }, el('span', {}, bins[i]),
        el('span', { class: 'track' }, el('span', { class: 'fill', style: `width:${v * 100}%` }), ui.conv == null ? el('span', { class: 'err', style: `left:${Math.max(0, v - sim.error) * 100}%;width:${sim.error * 200}%` }) : null),
        el('b', {}, pct(v))))),
      el('div', { class: 'lk-row', style: 'justify-content:flex-end' }, xlink, ws === 'done' && ui.conv == null ? el('button', { type: 'button', class: 'nte-pill y', onclick: () => openPanel('seal') }, '锁进保险箱 →') : null));

  return side(head('推演台', QD.title),
    el('div', { class: 'lk-body lk-sim' }, days, el('div', { class: 'lk-sim-main' }, top, rows)),
    foot);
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
    ['四个选项的可能性', bins.map((b, i) => `${b} ${pct(p.sim.dist[i])}`).join(' · ')],
    ['推理链', p.sim.reasoning.slice(0, 2).join('；')],
    ['什么情况算判断作废', (p.presetData || {}).falsify || ''],
    ['组织指纹（规矩的唯一编号）', `${p.org.fingerprint} · ${p.org.name}`],
    ['可能偏差', `±${(p.sim.error * 100).toFixed(1)}%（重演 ${PATHS} 遍取平均，难免有这么多偏差）`],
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
      org.fingerprint ? el('p', { class: 'lk-mono' }, '指纹 ' + org.fingerprint) : null,
      el('a', { class: 'lk-btn g sm', href: 'create-org.html', style: 'align-self:flex-start' }, '换一个 / 再建一个组织')));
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
const DEMO_STEPS = ['推演', '锁进保险箱', '开奖', '核对'];
const demo = { run: 0, step: -1, text: '', done: false };
const demoBar = el('div', { class: 'lk-demo', role: 'status', 'aria-live': 'polite', hidden: true });
document.body.append(demoBar);

function renderDemo() {
  if (demo.step < 0) { demoBar.hidden = true; return; }
  demoBar.hidden = false;
  demoBar.replaceChildren(...[
    el('span', { class: 'nte-tab' }, el('i', { 'aria-hidden': 'true' }, '▶'), '一键演示'),
    el('ol', { class: 'lk-demo-steps' }, DEMO_STEPS.map((t, i) => el('li', { class: i < demo.step || demo.done ? 'ok' : i === demo.step ? 'cur' : '' }, el('b', {}, i + 1), t))),
    el('span', { class: 'lk-demo-t' }, demo.text),
    demo.done
      ? [el('a', { class: 'nte-pill y sm', href: 'org.html#vault' }, '去档案馆看开奖报告 →'), el('button', { type: 'button', class: 'nte-pill ghost sm', onclick: startDemo }, '再演示一次'), el('button', { type: 'button', class: 'nte-close lk-demo-x', 'aria-label': '关闭', onclick: stopDemo }, '✕')]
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
    say_(0, '先把城市重置到开奖前，从第 1 道题开始');
    loadPeriods().filter((p) => p.id.startsWith('w_')).forEach((p) => deletePeriod(p.id));
    resetPeriod();
    app.setState({ settled: false, pBets: {}, swapped: {}, plotSel: '', guideClicked: true, guideOff: true, betsToday: 0, Q: {}, qSel: 'q1', sealOpen: false, attrOpen: false, userQ: null, qMin: false, rel: false, drawer: '', chat: false, connecting: false, launch: false, dayIdx: 13 });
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

    // 2 锁进保险箱: four layers, four different vendors, one by one
    const c = current();
    say_(1, '四位审签人各签一层，而且必须来自不同的模型厂商');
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
    say_(1, '签齐了，锁进保险箱：内容加密，对外只公开一串防伪码');
    await sealNow(c.p, c.qid);
    await wait(2600);
    finishSeal();
    await wait(1800);

    // 3 开奖
    say_(2, '快进到开奖日：公布钥匙，当众打开信封');
    await until(() => document.querySelector('[data-guide="g-ff"]'));
    document.querySelector('[data-guide="g-ff"]').click();
    await until(() => ui.kind === 'settle');

    // 4 核对
    say_(3, '任何人都能按同样的 6 步把整条记录核对一遍');
    await until(() => ui.kind === 'settled');
    demo.step = 3; demo.done = true; demo.text = '演示完成：答案锁定在开奖前，开奖后逐步核对，谁也改不了';
    renderDemo();
  })().catch((e) => { if (!(e instanceof DemoStopped)) { console.error(e); stopDemo(); } });
}
document.addEventListener('click', (e) => { if (e.target.closest && e.target.closest('.lite-demo-btn')) startDemo(); });

// --- the city's entrance wipe: always gone 1.6 s after it appears ---------------------------
const wipeSeen = new WeakSet();
function retireWipes() {
  document.querySelectorAll('.n-wipe:not([data-lite-done])').forEach((w) => {
    if (wipeSeen.has(w)) return;
    wipeSeen.add(w);
    setTimeout(() => w.setAttribute('data-lite-done', ''), 1600);
  });
}
retireWipes();
document.addEventListener('dc:render', retireWipes);
document.addEventListener('visibilitychange', () => { if (!document.hidden) document.querySelectorAll('.n-wipe').forEach((w) => { if (wipeSeen.has(w)) w.setAttribute('data-lite-done', ''); }); });

// --- wiring -------------------------------------------------------------------------------
let pulled = false;
let lastWs = '';
function onRender() {
  if (!window.LiteQS) return;
  if (!pulled) { pulled = true; pullIntoCity(); }
  renderSlot();
  renderMap();
  pushFromCity();
  const c = current();
  if (!c) return;
  // the 推演台 opens by itself when a run starts (unless you closed it during this run)
  const wsKey = c.qid + c.ws;
  if (wsKey !== lastWs) {
    lastWs = wsKey;
    if (c.ws === 'sim' && c.p && !ui.closedSim[c.p.id] && !ui.kind) openPanel('sim');
  }
  // the city re-renders on every clock tick; the 推演台 only needs to follow the day
  if (ui.kind === 'sim') { const k = c.qid + c.ws + c.day + (c.p ? rankP(c.p) : ''); if (k !== ui.simKey) { ui.simKey = k; renderPanel(); } }
}
document.addEventListener('dc:render', onRender);
window.addEventListener('hashchange', () => pullIntoCity());
window.addEventListener('storage', (e) => { if (e.key === 'loka.lite.periods.v1') { pullIntoCity(); const s = document.getElementById('lite-qlink'); if (s) s.dataset.key = ''; renderSlot(); renderMap(); } });
let sawSettled = false;
document.addEventListener('dc:render', () => {
  const app = comp();
  if (!app) return;
  if (app.state.settled) sawSettled = true;
  else if (sawSettled && !app.state.userQ && !Object.keys(app.state.Q || {}).length) {
    sawSettled = false;
    loadPeriods().filter((p) => p.id.startsWith('w_')).forEach((p) => deletePeriod(p.id));
    closePanel(); renderMap();
  }
});
if (comp()) onRender();
