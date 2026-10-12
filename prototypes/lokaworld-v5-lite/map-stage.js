// The city's stage panels for 地球 Online (map.html): the day banner while a run plays,
// 推演台, 质疑 / 补充 (rerun, reroll), 问机构 / 问岗位, 四层签字 + 已锁进保险箱, 开奖 ·
// 拆封核对 + its result, and 第 N 期演化. Ported from world-link.js, which is bound to the
// city's page state; here the page is a host that says what is on screen (current()) and
// what to do after a step (onReplay, onSealed, onSettled, advance, fastForward, report).
// Same data, same rules, same styles (nte.css + world-stage.css).

import {
  LAYERS, VENDORS, DAYS, PATHS, VERIFY_STEPS, FORMULAS, SIZES, savePeriod, getPeriod, simulate, reroll, seal, sealChecks, availableOrgs, loadPeriods,
} from './period.js';
import {
  rosterOf, orgIn, dayPositions, divergence, oddsAt, challengeOptions, askList, answer, formulaOf, shortBins,
} from './sandbox.js';
import { civ, era, dayOf, RULES, START_DAY, END_DAY, finished, isUser } from './civ.js';
import { stepsList, ceremony, failText, acc } from './settle-view.js';
import { fingerprint } from './ontology.js';

const ORG_KEY = 'loka.lite.activeOrg.v1';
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
const NS = 'http://www.w3.org/2000/svg';
function sv(tag, attrs = {}, ...kids) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  kids.flat().forEach((k) => k != null && e.append(k));
  return e;
}
const pct = (x) => Math.round(x * 100) + '%';
const kin = (name) => `${name}${/[A-Za-z0-9]$/.test(name) ? ' ' : ''}的后代`;
const lockIcon = (fill = '#111214', size = 14) => sv('svg', { viewBox: '0 0 16 18', width: size, height: size + 2, 'aria-hidden': 'true' },
  sv('rect', { x: 2, y: 8, width: 12, height: 9, rx: 1.5, fill }), sv('path', { d: 'M4.5 8 V5.5 a3.5 3.5 0 0 1 7 0 V8', fill: 'none', stroke: fill, 'stroke-width': 2 }));

/** The four acts of a run, as the city names them. */
export const phaseOf = (d) => (d <= 3 ? '第一幕 · 机构先知道' : d <= 8 ? '第二幕 · KOL 带节奏' : d <= 14 ? '第三幕 · 散户冲进来' : '第四幕 · 收盘成交');

/**
 * host: {
 *   current() → { p, QD, qid, ws: idle|sim|done|sealed|settled, day } for the selected question
 *   say(text), changed()                      — a toast; re-render the page
 *   onReplay(qid)                             — the run was redone (rerun / reroll): play it again
 *   onSealed(p, qid), onSettled(p)            — after 已锁进保险箱 / after the 开奖 result
 *   advance(), fastForward(), report()        — the 演化 panel's buttons
 *   submitQuestion(qd)                        — 出题: a checked question joins this period
 * }
 */
export function createStage(host) {
  const layer = el('div', { class: 'lk-layer', id: 'mp-stage' });
  const banner = el('div', { class: 'mp-banner', role: 'status', 'aria-live': 'polite', hidden: true });
  document.body.append(banner, layer);
  const ui = { kind: null, pid: null, selDay: null, conv: null, convTimer: null, verify: null, runId: 0, draft: null, draftOrg: null, noteText: '', noteBin: null, chat: {}, openedAt: 0, simKey: '' };
  let cancelCeremony = null;
  let rendered = '';

  function close() {
    if (cancelCeremony) { cancelCeremony(); cancelCeremony = null; }
    ui.kind = null; ui.pid = null; ui.verify = null; ui.runId++;
    clearInterval(ui.convTimer); ui.conv = null;
    layer.replaceChildren();
    rendered = '';
    host.changed();
  }
  function open(kind, pid) {
    ui.kind = kind; ui.pid = pid || null; ui.selDay = null; ui.verify = null; ui.runId++; ui.openedAt = Date.now();
    const c = host.current();
    ui.simKey = c ? c.qid + c.ws + c.day : '';
    render();
    if (kind === 'settle') runCeremony();
    host.changed();
    const x = layer.querySelector('.nte-close');
    if (x) x.focus({ preventScroll: true });
  }
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && ui.kind) close(); });

  const head = (tab, title) => el('div', { class: 'lk-head' },
    el('div', { class: 'lk-head-l' }, el('span', { class: 'nte-tab' }, el('i', { 'aria-hidden': 'true' }, '◆'), tab), el('h2', { class: 'lk-title', id: 'lk-title' }, title)),
    el('button', { type: 'button', class: 'nte-close', 'aria-label': '关闭', onclick: close }, '✕'));
  const side = (...kids) => el('section', { class: 'lk-panel side nte-panel', 'data-mark': 'EARTH ONLINE', role: 'dialog', 'aria-labelledby': 'lk-title' }, ...kids);
  const modal = (narrow, ...kids) => [el('div', { class: 'lk-scrim', onclick: close }), el('section', { class: 'lk-panel modal nte-panel' + (narrow ? ' narrow' : ''), 'data-mark': 'EARTH ONLINE', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'lk-title' }, ...kids)];

  function render() {
    if (!ui.kind) return;
    const fn = { sim: panelSim, challenge: panelChallenge, ask: panelAsk, seal: panelSeal, sealed: panelSealed, settle: panelSettle, settled: panelSettled, evolve: panelEvolve, launch: panelLaunch, vault: panelVault }[ui.kind];
    const out = fn();
    if (!out) { close(); return; }
    const scroll = layer.querySelector('.md-body') || layer.querySelector('.lk-body');
    const same = rendered === ui.kind && !!layer.firstChild && Date.now() - ui.openedAt > 450;
    const top = scroll && same ? scroll.scrollTop : 0;
    if (same) [].concat(out).forEach((n) => n.classList.add('still'));
    layer.replaceChildren(...[].concat(out));
    rendered = ui.kind;
    const nb = layer.querySelector('.md-body') || layer.querySelector('.lk-body');
    if (nb) nb.scrollTop = top;
    const list = layer.querySelector('.lk-days');
    const cur = list && list.querySelector('.nte-day.cur');
    if (cur) {
      if (list.scrollWidth > list.clientWidth + 2) list.scrollLeft = cur.offsetLeft - list.clientWidth / 2 + cur.offsetWidth / 2;
      else list.scrollTop = cur.offsetTop - list.clientHeight / 2 + cur.offsetHeight / 2;
    }
  }

  /** The page re-renders on every day of a run: the 推演台 follows the day, the banner too. */
  function tick() {
    const c = host.current();
    renderBanner(c);
    if (ui.kind === 'sim' && c) { const k = c.qid + c.ws + c.day; if (k !== ui.simKey) { ui.simKey = k; render(); } }
  }

  // --- the day banner ---------------------------------------------------------------------------
  // The title (top left) is the civilisation's real day; a run is the AI rehearsing the 20
  // days from there to 开奖, so the banner counts in the same days: 文明第 120 天 + day 13 =
  // 预演第 133 天, tagged 沙盘预演 so nobody mistakes it for the city's clock.
  function renderBanner(c) {
    const on = c && c.ws === 'sim' && c.day > 0 && !ui.kind;
    banner.hidden = !on;
    if (!on) { banner.dataset.key = ''; return; }
    const key = c.qid + c.day;
    if (banner.dataset.key === key) return;
    banner.dataset.key = key;
    const ev = (c.QD.ev || []).filter((e) => e[0] <= c.day).pop();
    const day = c.p && c.p.sim ? c.p.sim.days[c.day - 1] : null;
    const text = ev && ev[0] > 0 ? ev[1].replace(/^D\d+\s*/, '') : (day && day.shock) || '消息还没传到城里';
    const civDay = dayOf(civ()) + c.day;
    banner.replaceChildren(
      el('span', { class: 'mp-banner-n' }, el('small', {}, '预演第'), el('b', { class: 'mp-banner-d' }, civDay), el('small', {}, '天')),
      el('span', { class: 'mp-banner-t' },
        el('small', {}, el('i', { class: 'mp-banner-tag' }, '沙盘预演'), `${phaseOf(c.day)} · 推演第 ${c.day} / ${DAYS} 天`),
        el('span', {}, text)));
  }

  // --- 推演台 ---------------------------------------------------------------------------------
  // The map's 推演台: the 20 days as one strip across the top (no list to scroll), the
  // selected day's four steps as a vertical timeline, the 200-run result as a compact
  // footer. One scroll area; numbers in 文明日 like the banner.
  const BIN_C = ['#8C939B', '#4FA3D9', '#FFD60A', '#FF8A3D'];
  function panelSim() {
    const c = host.current();
    const shell = (top, body, foot) => el('section', { class: 'lk-panel side nte-panel mp-deck', 'data-mark': 'EARTH ONLINE', role: 'dialog', 'aria-labelledby': 'lk-title' },
      el('div', { class: 'md-head' },
        el('div', {}, el('span', { class: 'nte-tab' }, el('i', { 'aria-hidden': 'true' }, '◆'), '推演台'),
          el('h2', { class: 'md-title', id: 'lk-title' }, c && c.QD ? c.QD.title : '推演台')),
        el('button', { type: 'button', class: 'nte-close', 'aria-label': '关闭', onclick: close }, '✕')),
      top, body, foot || null);
    if (!c || !c.p || !c.p.sim || c.ws === 'idle') return shell(null, el('div', { class: 'md-body' }, el('p', { class: 'md-empty' }, '点右下角「开始推演」，城里的 AI 们就开始推演。')));
    const { p, ws, day } = c;
    const sim = p.sim;
    const bins = shortBins(p);
    const base = dayOf(civ());
    const running = ws === 'sim';
    const upto = running ? Math.max(1, day) : DAYS;
    const sel = Math.min(ui.selDay || upto, upto);
    const d = sim.days[sel - 1];
    const blocked = d.chain.find((x) => x.blocked);

    // after day 20 the 200 runs average out, once
    if (!running && ui.conv == null && !p.convPlayed) {
      ui.conv = 0;
      const run = ui.runId;
      ui.convTimer = setInterval(() => {
        if (run !== ui.runId) { clearInterval(ui.convTimer); return; }
        ui.conv++;
        if (ui.conv >= sim.converge.length) { clearInterval(ui.convTimer); p.convPlayed = true; savePeriod(p); ui.conv = null; }
        render();
      }, 90);
    }

    // the 20 days, one strip
    const strip = el('div', { class: 'md-strip-w' },
      el('div', { class: 'md-strip-cap' },
        el('span', {}, `预演第 ${base + 1}–${base + DAYS} 天`),
        el('span', { class: 'md-legend' }, el('i', { class: 'n' }), '有消息', el('i', { class: 'b' }), '规矩拦下')),
      el('div', { class: 'md-strip', role: 'group', 'aria-label': '20 个推演日' }, sim.days.map((x) => {
        const past = x.day <= upto;
        const blk = x.chain.some((y) => y.blocked);
        return el('button', {
          type: 'button', class: 'md-cell' + (x.day === sel ? ' cur' : '') + (past ? '' : ' future') + (x.shock ? ' news' : '') + (blk ? ' blk' : ''),
          disabled: past ? null : true, 'aria-current': x.day === sel ? 'true' : null,
          'aria-label': `预演第 ${base + x.day} 天${x.shock ? '，有新消息' : ''}${blk ? '，规矩拦下了一步' : ''}`,
          onclick: () => { ui.selDay = x.day; render(); },
        }, x.day);
      })));

    const dayHead = el('div', { class: 'md-day' },
      el('span', { class: 'md-day-n' }, el('small', {}, '预演第'), el('b', {}, base + sel), el('small', {}, '天')),
      el('span', { class: 'md-day-t' }, el('b', {}, phaseOf(sel)), el('span', {}, `推演第 ${sel} / ${DAYS} 天 · 第 ${sim.version || 1} 版`)),
      el('span', { class: 'md-flag' + (blocked ? ' blk' : d.shock ? ' news' : '') }, blocked ? '规矩拦下' : d.shock ? '有新消息' : '平静'));

    const step = (n, title, body, cls) => el('section', { class: 'md-step' + (cls ? ' ' + cls : '') },
      el('span', { class: 'md-step-n', 'aria-hidden': 'true' }, n), el('div', { class: 'md-step-b' }, el('h4', {}, title), body));
    const pos = dayPositions(p, sel);
    const odds = oddsAt(p, sel);
    const dv = divergence(p, sel);
    const steps = el('div', { class: 'md-steps' },
      step(1, '消息进来', d.shock
        ? el('p', {}, el('b', {}, `「${d.shock}」`), ` 先到 ${d.arrived.join('、') || '—'}`, d.added ? el('span', { class: 'md-tag pk' }, '你补充的假设') : null)
        : el('p', { class: 'mute' }, d.arrived.length ? `前几天的消息今天才传到 ${d.arrived.join('、')}` : '没有新消息'), d.shock ? 'on' : ''),
      step(2, '研究机构出报告、大 V 转述', d.info.length ? el('div', { class: 'md-lines' }, d.info.map((x) => el('p', {}, x))) : el('p', { class: 'mute' }, '安静的一天'), d.info.length ? 'on' : ''),
      step(3, '各家决策', [
        el('p', { class: 'md-k' }, '机构 · 一个公式出仓位（点一家问它）'),
        el('div', { class: 'md-insts' }, rosterOf(p).map((o) => {
          const x = pos[o.id];
          return el('button', { type: 'button', class: 'md-inst' + (!x || x.quiet || x.out ? ' q' : ''), onclick: () => open('ask', o.id), title: formulaOf(p, o.id).rule },
            el('b', {}, o.name), el('span', {}, x ? x.text : '—'));
        })),
        el('p', { class: 'md-k' }, `${p.org.name} · 岗位链（点一个岗位问它）`),
        el('div', { class: 'md-posts' }, Object.values(p.org.body.positions).map((x, i, all) => [el('button', { type: 'button', class: 'md-post', onclick: () => open('ask', 'pos:' + x.label) }, x.label), i < all.length - 1 ? el('i', { 'aria-hidden': 'true' }, '→') : null]).flat()),
        el('div', { class: 'md-chain' }, d.chain.filter((x, i) => i === 0 || x.blocked || /押第/.test(x.text)).map((x) => el('p', { class: x.blocked ? 'blk' : '' }, el('b', {}, `${x.who} · ${x.act}`), x.text))),
      ], blocked ? 'blk' : 'on'),
      step(4, '汇总', [
        el('div', { class: 'md-odds', 'aria-label': odds.map((v, i) => `${bins[i]} ${v}%`).join('，') }, odds.map((v, i) => el('i', { style: `width:${v}%;background:${BIN_C[i]}` }))),
        el('div', { class: 'md-oddsl' }, odds.map((v, i) => el('span', {}, el('i', { style: `background:${BIN_C[i]}` }), `${bins[i]} `, el('b', {}, `${v}%`)))),
        el('p', { class: 'md-dv' + (dv.v >= 0.5 ? ' hi' : '') }, `分歧度 ${dv.pct}% · ${dv.label}`)], 'on'));

    let foot;
    if (running) {
      foot = el('div', { class: 'md-foot' },
        el('div', { class: 'md-foot-h' }, el('b', {}, `推演中 · 第 ${day} / ${DAYS} 天`), el('span', {}, '跑完后把这 20 天重演 200 遍取平均')),
        el('div', { class: 'md-prog' }, el('i', { style: `width:${(day / DAYS) * 100}%` })));
    } else {
      const k = ui.conv != null ? Math.max(1, ui.conv) : sim.converge.length;
      const dist = sim.converge[k - 1] || sim.dist;
      const topI = dist.indexOf(Math.max(...dist));
      const busy = ui.conv != null;
      foot = el('div', { class: 'md-foot' },
        el('div', { class: 'md-foot-h' },
          el('b', {}, busy ? `重演中 · ${Math.min(PATHS, k * 10)} / ${PATHS} 遍` : `第 ${sim.version || 1} 版的结论 · 重演 ${PATHS} 遍`),
          el('span', {}, busy ? '' : `误差 ±${(sim.error * 100).toFixed(1)}% · ${p.org.name}押得最重：${bins[sim.heavy]}`)),
        el('div', { class: 'md-dist' }, dist.map((v, i) => el('div', { class: 'md-drow' + (i === topI ? ' top' : '') },
          el('span', {}, bins[i]), el('span', { class: 'md-track' }, el('i', { style: `width:${v * 100}%` })), el('b', {}, pct(v))))),
        ws === 'done' && !busy ? el('div', { class: 'md-actions' },
          el('button', { type: 'button', class: 'nte-pill ghost sm', title: '前提不变，换一组随机数再跑 200 次', onclick: doReroll }, '随便重开'),
          el('button', { type: 'button', class: 'nte-pill ghost sm', onclick: () => open('challenge') }, '不满意：质疑 / 补充'),
          el('button', { type: 'button', class: 'nte-pill y', onclick: () => open('seal') }, '满意，锁进保险箱 →')) : null);
    }
    return shell(el('div', { class: 'md-top' }, strip, dayHead), el('div', { class: 'md-body' }, steps), foot);
  }

  // --- 质疑 / 补充 ---------------------------------------------------------------------------
  const sameNews = (a, day) => (a.kind === 'weight' || a.kind === 'drop') && a.day === day;
  const setNews = (day, a) => { ui.draft = ui.draft.filter((x) => !sameNews(x, day)); if (a) ui.draft.push(a); render(); };
  function toggleDraft(a) {
    const i = ui.draft.findIndex((x) => x.kind === a.kind && x.text === a.text);
    if (i >= 0) ui.draft.splice(i, 1);
    else { if (a.kind === 'kol') ui.draft = ui.draft.filter((x) => x.kind !== 'kol'); ui.draft.push(a); }
    render();
  }
  const moveOf = (day) => ui.draft.find((a) => a.kind === 'move' && a.day === day);
  function setMove(n, to) {
    ui.draft = ui.draft.filter((x) => !(x.kind === 'move' && x.day === n.day));
    if (to !== n.day) ui.draft.push({ kind: 'move', day: n.day, to, text: `「${n.text}」改成第 ${to} 天${to < n.day ? '就' : '才'}到` });
    render();
  }
  const ownOf = (k) => { const c = host.current(); const r = c && c.p ? orgIn(c.p, k) : null; return r ? { f: r.f, size: r.size == null ? 1 : r.size, name: r.name } : { f: 'fund', size: 1, name: k }; };
  const instOf = (k) => { const a = ui.draft.find((x) => x.kind === 'inst' && x.k === k); const own = ownOf(k); return a ? { f: a.f || own.f, size: a.size } : { f: own.f, size: own.size }; };
  function setInst(k, f, size) {
    ui.draft = ui.draft.filter((x) => !(x.kind === 'inst' && x.k === k));
    const own = ownOf(k);
    if (f !== own.f || size !== own.size) {
      const bits = [f !== own.f ? `改用「${FORMULAS[f].name}」` : '', size !== own.size ? (size > 1 ? '重仓' : size > 0 && size < 1 ? '轻仓' : '正常仓位') : ''].filter(Boolean);
      ui.draft.push({ kind: 'inst', k, f, size, text: size === 0 ? `${own.name}：这一版不参与` : `${own.name}：${bits.join('、')}` });
    }
    render();
  }
  async function doReroll() {
    const c = host.current();
    if (!c || !c.p || !c.p.sim) return;
    const p = getPeriod(c.p.id);
    ui.draft = null; ui.draftOrg = null;
    await reroll(p);
    savePeriod(p);
    close();
    host.onReplay(c.qid);
    host.say(`第 ${p.sim.version} 版：前提不变，换了一组随机数重开`);
  }
  async function rerun() {
    const c = host.current();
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
    close();
    host.onReplay(c.qid);
    host.say(`第 ${p.sim.version} 版：按新的前提假设，重新推演一遍`);
  }
  function panelChallenge() {
    const c = host.current();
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
          el('div', { class: 'nte-sheet-tt' }, el('h2', { class: 'lk-title', id: 'lk-title' }, '质疑 / 补充'), el('span', { class: 'lk-sub' }, `改了前提，按新的假设重跑一遍，得到第 ${next} 版；两版的结论可以并排比`)),
          el('span', { class: 'nte-badge' }, el('b', {}, `v${p.sim.version || 1}`), el('small', {}, '当前版本'))),
        el('button', { type: 'button', class: 'nte-close nte-sheet-x', 'aria-label': '关闭', onclick: close }, '✕'),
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
              el('span', { class: 'lk-chips' }, bins.map((b, i) => seg(ui.noteBin === i, b, () => { ui.noteBin = i; render(); }))),
              el('button', { type: 'button', class: 'nte-pill w sm', onclick: () => { const t = (ui.noteText || '').trim(); if (!t || ui.noteBin == null) { host.say('写一句话，再选它指向哪个选项'); return; } ui.draft.push(opt.note(t, ui.noteBin)); ui.noteText = ''; ui.noteBin = null; render(); } }, '加上'))),
          el('div', { class: 'lk-csec' }, el('h3', {}, '随便改'),
            el('div', { class: 'lk-crow2' }, el('span', { class: 'lk-k' }, 'KOL 的影响力'),
              el('span', { class: 'lk-segs' },
                seg(kol < 1, '调低', () => toggleDraft(opt.kol[0])),
                seg(kol === 1, '原样', () => { ui.draft = ui.draft.filter((x) => x.kind !== 'kol'); render(); }),
                seg(kol > 1, '调高', () => toggleDraft(opt.kol[1])))),
            el('div', { class: 'lk-crow2' }, el('span', { class: 'lk-k' }, '参与推演的组织'),
              el('select', { class: 'nte-sel', onchange: (e) => { ui.draftOrg = e.target.value; render(); } }, orgs.map((o) => el('option', { value: o.ontology_id, selected: o.ontology_id === ui.draftOrg ? true : null }, o.name))))),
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
            ui.draft.length ? el('div', { class: 'lk-chips' }, ui.draft.map((a, i) => el('span', { class: 'nte-chip pk lk-asm' }, a.text, el('button', { type: 'button', 'aria-label': '去掉这条', onclick: () => { ui.draft.splice(i, 1); render(); } }, '✕'))))
              : el('p', { class: 'lk-sub' }, '还没有。没有任何假设就是原样推演。'))),
        el('div', { class: 'nte-sheet-f' },
          el('button', { type: 'button', class: 'nte-pill ghost-d sm', onclick: () => { ui.draft = null; ui.draftOrg = null; close(); } }, '算了'),
          el('button', { type: 'button', class: 'nte-pill ghost-d sm', title: '前提不变，换一组随机数再跑 200 次', onclick: doReroll }, '原样随便重开'),
          el('button', { type: 'button', class: 'nte-pill y', disabled: changed ? null : true, onclick: rerun }, changed ? `按这些假设重开 · 第 ${next} 版` : '还没改任何东西'))));
  }

  // --- 问机构 / 问岗位 ---------------------------------------------------------------------------
  function chatBlock(p, who) {
    const log = ui.chat[who] || (ui.chat[who] = []);
    const ask = (q, typed) => {
      log.push({ q, a: answer(p, who, q) });
      render();
      if (typed) { const i = layer.querySelector('.lk-chat-in input'); if (i) i.focus({ preventScroll: true }); }
    };
    return el('div', { class: 'lk-chat' },
      log.length ? el('div', { class: 'lk-chat-log' }, log.slice(-6).flatMap((m) => [el('div', { class: 'lk-msg me' }, m.q), el('div', { class: 'lk-msg it' }, m.a)])) : null,
      el('div', { class: 'lk-chips' }, askList(p, who).map((q) => el('button', { type: 'button', class: 'lk-seg', onclick: () => ask(q) }, q))),
      el('form', { class: 'lk-chat-in', onsubmit: (e) => { e.preventDefault(); const q = e.target.querySelector('input').value.trim(); if (q) ask(q, true); } },
        el('input', { type: 'text', class: 'lk-in', maxlength: '60', placeholder: '随便问，比如：你第 8 天在干嘛？', 'aria-label': '想问它什么' }),
        el('button', { type: 'submit', class: 'nte-pill y sm' }, '问')));
  }
  function panelAsk() {
    const c = host.current();
    const who = ui.pid;
    if (!c || !who) return null;
    const p = c.p;
    const back = p && p.sim && c.ws !== 'idle' ? el('button', { type: 'button', class: 'nte-pill ghost sm', style: 'align-self:flex-start', onclick: () => open('sim') }, '← 回推演台') : null;
    if (who.startsWith('pos:')) {
      if (!p || !p.sim) return side(head('问岗位', '还没开始推演'), el('div', { class: 'lk-body' }, el('p', { class: 'lk-sub' }, '这道题开始推演后才能问。')));
      return side(head('问岗位', `${p.org.name} · ${who.slice(4)}`),
        el('div', { class: 'lk-body' }, el('p', { class: 'lk-sub' }, `你的组织里的一个岗位。它按组织写死的规矩做事，回答来自第 ${p.sim.version || 1} 版的推演。`), chatBlock(p, who), back));
    }
    const cv = civ();
    const r = cv.roster.find((x) => x.id === who) || (p && orgIn(p, who)) || null;
    if (!r || isUser(r)) return null;
    const nameOf = (id) => (cv.roster.find((x) => x.id === id) || { name: id }).name;
    const book = cv.history.filter((h) => who in h.pnl).map((h) => `第 ${h.period} 期 ${h.pnl[who] > 0 ? '+' : ''}${Math.round(h.pnl[who])}`);
    const inRun = p && p.sim && orgIn(p, who);
    const F = inRun ? formulaOf(p, who) : { rule: (FORMULAS[r.f] || FORMULAS.fund).rule };
    return side(head(r.died ? '已清盘的机构' : '问机构', r.name),
      el('div', { class: 'lk-body' },
        el('div', { class: 'lk-civcard' },
          el('div', { class: 'lk-civrow' }, el('span', { class: 'lk-k' }, '来历'), el('b', {}, r.parent ? `${kin(nameOf(r.parent))} · 第 ${r.gen} 代（第 ${r.born} 期诞生）` : r.outsider ? `外来者（第 ${r.born} 期入场）` : '第 1 期就在城里')),
          r.mutation ? el('div', { class: 'lk-civrow' }, el('span', { class: 'lk-k' }, '变异'), el('b', {}, r.mutation)) : null,
          el('div', { class: 'lk-civrow' }, el('span', { class: 'lk-k' }, '公式'), el('b', {}, `${(FORMULAS[r.f] || FORMULAS.fund).name}：${F.rule}`)),
          el('div', { class: 'lk-civrow' }, el('span', { class: 'lk-k' }, '资金'), el('b', {}, r.died ? `清盘时 ${Math.round(r.capital)}（低于 ${RULES.windUp}）` : String(Math.round(r.capital)))),
          book.length ? el('div', { class: 'lk-civrow' }, el('span', { class: 'lk-k' }, '每期盈亏'), el('b', {}, book.join(' · '))) : null),
        inRun ? chatBlock(p, who) : el('p', { class: 'lk-sub' }, r.died ? '它已经离场，不能再问了。' : p && p.sim ? '它是这一期开奖后才入场的，下一期的推演里才能问它。' : '这道题开始推演后才能问它。'),
        back));
  }

  // --- 四层签字 + 已锁进保险箱 --------------------------------------------------------------------
  function panelSeal() {
    const c = host.current();
    if (!c || !c.p || !c.p.sim) return null;
    const { p, qid } = c;
    if (p.envelope) { queueMicrotask(() => open('sealed', p.id)); return null; }
    const bins = shortBins(p);
    const checks = sealChecks(p);
    const ok = checks.every((x) => x.ok);
    const signed = p.seal.signatures.filter((x) => x.signed);
    const oneVendor = signed.length > 1 && new Set(signed.map((x) => x.vendor)).size === 1;
    const doSeal = () => sealNow(p);
    const sigRows = p.seal.signatures.map((sg) => {
      const L = LAYERS.find((l) => l.id === sg.layer);
      const vendorSel = el('select', { class: 'nte-sel', 'aria-label': `${L.label}层用哪家模型签`, onchange: (e) => { sg.vendor = e.target.value; savePeriod(p); render(); } },
        VENDORS.map((v) => el('option', { value: v, selected: v === sg.vendor ? true : null }, v)));
      if (!sg.signed) {
        return el('div', { class: 'nte-perk' },
          el('span', { class: 'nte-perk-l' }, el('b', {}, `${L.label}层`), el('small', {}, L.desc)),
          el('span', { class: 'nte-perk-r' }, vendorSel,
            el('button', { type: 'button', class: 'nte-pill w sm', onclick: () => { sg.signed = true; savePeriod(p); render(); } }, '签字'),
            el('i', { class: 'nte-lock' }, lockIcon('#FFFFFF', 11))));
      }
      return el('div', { class: 'nte-perk on' + (oneVendor ? ' warn' : '') },
        el('span', { class: 'nte-perk-l' }, el('b', {}, `${L.label}层 · 已签`), el('small', {}, L.desc)),
        el('span', { class: 'nte-perk-r' }, vendorSel,
          el('button', { type: 'button', class: 'nte-pill ghost-d sm', onclick: () => { sg.signed = false; savePeriod(p); render(); } }, '撤回')));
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
        el('button', { type: 'button', class: 'nte-close nte-sheet-x', 'aria-label': '关闭', onclick: close }, '✕'),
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
          !ok ? el('button', { type: 'button', class: 'nte-pill ghost-d sm', onclick: () => { p.seal.signatures.forEach((sg, i) => { sg.signed = true; sg.vendor = VENDORS[i]; }); savePeriod(p); render(); } }, '演示：四家不同厂商各签一层') : el('span', { class: 'lk-sub' }, '条件都满足了'),
          el('button', { type: 'button', class: 'nte-pill y', onclick: doSeal, disabled: ok ? null : true }, ok ? '锁进保险箱' : '条件不满足，按不下去'))));
  }
  async function sealNow(p) { await seal(p); savePeriod(p); open('sealed', p.id); }
  function panelSealed() {
    const p = getPeriod(ui.pid);
    if (!p || !p.envelope) return null;
    const e = p.envelope;
    const done = () => { close(); host.onSealed(p); };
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

  // --- 开奖 · 拆封核对 ------------------------------------------------------------------------------
  function runCeremony() {
    if (cancelCeremony) cancelCeremony();
    const p = getPeriod(ui.pid);
    if (!p || !p.envelope) return;
    const run = ui.runId;
    cancelCeremony = ceremony(p, (v) => {
      if (run !== ui.runId) return;
      ui.verify = v;
      if (v.done) setTimeout(() => { if (run === ui.runId) { ui.kind = 'settled'; render(); host.changed(); } }, 650);
      render();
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
        el('button', { type: 'button', class: 'nte-close nte-sheet-x', 'aria-label': '关闭', onclick: close }, '✕'),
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
    const bins = shortBins(p);
    const done = () => { close(); host.onSettled(p); };
    const again = () => { ui.kind = 'settle'; ui.verify = null; ui.runId++; render(); runCeremony(); };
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

  // --- 第 N 期演化 ------------------------------------------------------------------------------------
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
        el('button', { type: 'button', class: 'nte-close nte-sheet-x', 'aria-label': '关闭', onclick: close }, '✕'),
        el('div', { class: 'lk-body nte-sheet-b' },
          el('div', { class: 'lk-cnow' }, el('span', { class: 'lk-k' }, `${era(h.day)} · 本期 ${h.questions.length} 道题`), el('b', {}, `AI 准确度 ${h.acc} · 大众 ${h.crowd}`),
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
          finished(cv) ? el('button', { type: 'button', class: 'nte-pill y', onclick: () => { close(); host.report(); } }, `看 ${h.day} 天文明报告`)
            : [el('button', { type: 'button', class: 'nte-pill ghost-d sm', onclick: () => { close(); host.fastForward(); } }, `快进到第 ${END_DAY} 天`),
              el('button', { type: 'button', class: 'nte-pill y', onclick: () => { close(); host.advance(); } }, `进入第 ${h.period + 1} 期 →`)])));
  }

  // --- 出题 (the city's launch flow, three steps) ---------------------------------------------------
  // 1 写问题 (with ready-made examples, so nobody faces a blank box) → 2 定规则 (what is
  // measured, where the data comes from, the four options, why ask) → 3 校验 (E101–E105).
  // Submitted, it joins this period's questions as 第 4 题 and is locked: rules can't change.
  const PSRC = [['公开股票行情', '期末收盘价 ÷ 期初收盘价 − 1'], ['公开搜索指数', '本月日均值 ÷ 上月日均值 − 1'], ['链上公开数据', '月末数值 ÷ 上月末数值 − 1'], ['官方统计数据', '本期公布值 ÷ 上期公布值 − 1']];
  const PTPL = [['±4% 四档', ['跌超 4%', '跌 0–4%', '涨 0–4%', '涨超 4%'], ['大跌', '小跌', '小涨', '大涨']], ['±10% 四档', ['跌超 10%', '跌 0–10%', '涨 0–10%', '涨超 10%'], ['大跌', '小跌', '小涨', '大涨']]];
  const EXAMPLES = [['特斯拉下个月的股价会涨吗？', 0], ['比特币这个月会涨还是跌？', 2], ['「AI 眼镜」的搜索热度下个月还会涨吗？', 1], ['美国下个月的 CPI 同比会升还是降？', 3]];
  function panelLaunch() {
    const L = ui.ln || (ui.ln = { step: 1, q: '', src: 0, tpl: 0, why: '' });
    const set = (patch) => { Object.assign(L, patch); render(); };
    const q = L.q.trim();
    const name = L.name !== undefined ? L.name : q.replace(/[？?吗嘛呢]+$/g, '').replace(/^(请问|我想知道)/, '') + ' · 月度变动';
    const privateHit = /我和|我跟|我女朋友|我男朋友|我老婆|我老公|我同事/.test(q);
    const checks = [['E101', '数据必须公开，谁都能查到', true], ['E102', '怎么算写清楚，别人能照着算一遍', true], ['E103', '四个选项不重叠，覆盖所有可能', true], ['E104', '到期日留足推演时间', true], ['E105', '不涉及具体普通人的私事', !privateHit]];
    const allOk = checks.every((x) => x[2]);
    const seg = (on, label, fn) => el('button', { type: 'button', class: 'lk-seg' + (on ? ' on' : ''), 'aria-pressed': on ? 'true' : 'false', onclick: fn }, label);
    const steps = el('ol', { class: 'ml-steps' }, ['写问题', '定规则', '校验'].map((t, i) => el('li', { class: i + 1 === L.step ? 'cur' : i + 1 < L.step ? 'ok' : '' }, el('b', {}, i + 1), t)));
    let body;
    let next;
    if (L.step === 1) {
      body = [
        el('p', { class: 'lk-sub' }, '问一件到期能用公开数据核对的事。不知道问什么，就从下面挑一个改改。'),
        el('textarea', { class: 'ml-q', rows: '2', maxlength: '60', placeholder: '比如：英伟达下个月的股价会涨吗？', 'aria-label': '你的问题', oninput: (e) => { L.q = e.target.value; delete L.name; } }, L.q),
        el('div', { class: 'lk-chips' }, EXAMPLES.map(([t, src]) => seg(L.q === t, t, () => { delete L.name; set({ q: t, src }); })))];
      next = el('button', { type: 'button', class: 'nte-pill y', onclick: () => { if (!L.q.trim()) { host.say('先写一个问题'); return; } set({ step: 2 }); } }, '下一步：定规则 →');
    } else if (L.step === 2) {
      body = [
        el('div', { class: 'ml-grid' },
          el('label', {}, el('span', {}, '看什么'), el('input', { class: 'lk-in', value: name, oninput: (e) => { L.name = e.target.value; } })),
          el('label', {}, el('span', {}, '数据从哪来'), el('select', { class: 'nte-sel', onchange: (e) => set({ src: +e.target.value }) }, PSRC.map(([t], i) => el('option', { value: i, selected: i === L.src ? true : null }, t)))),
          el('div', { class: 'ml-row' }, el('span', {}, '怎么算'), el('b', {}, PSRC[L.src][1])),
          el('div', { class: 'ml-row' }, el('span', {}, '四个选项'), el('span', { class: 'lk-segs' }, PTPL.map(([t], i) => seg(L.tpl === i, t, () => set({ tpl: i }))))),
          el('div', { class: 'ml-row' }, el('span', {}, ''), el('b', {}, PTPL[L.tpl][1].join(' · '))),
          el('label', {}, el('span', {}, '为啥问'), el('input', { class: 'lk-in', value: L.why, placeholder: '选填：这道题想看清什么', oninput: (e) => { L.why = e.target.value; } })))];
      next = [el('button', { type: 'button', class: 'nte-pill ghost-d sm', onclick: () => set({ step: 1 }) }, '← 上一步'), el('button', { type: 'button', class: 'nte-pill y', onclick: () => set({ step: 3 }) }, '下一步：校验 →')];
    } else {
      body = [
        el('div', { class: 'lk-cnow' }, el('span', { class: 'lk-k' }, '你的题'), el('b', {}, q.replace(/[？?]+$/, '') + '？')),
        el('div', { class: 'nte-gates' }, checks.map(([code, t, ok]) => el('div', { class: 'nte-gate ' + (ok ? 'ok' : 'no') }, el('i', {}, ok ? '✓' : '✕'),
          el('span', {}, el('b', {}, `${code} · ${t}`), !ok ? el('small', {}, '问题里有具体的人，换成公开的事再出') : null)))),
        el('p', { class: 'lk-sub' }, '提交以后规则锁定，开奖前谁都改不了。它会作为第 4 题进入本期，落在地图上。')];
      next = [el('button', { type: 'button', class: 'nte-pill ghost-d sm', onclick: () => set({ step: 2 }) }, '← 上一步'),
        el('button', { type: 'button', class: 'nte-pill y', disabled: allOk ? null : true, onclick: () => {
          const tpl = PTPL[L.tpl];
          host.submitQuestion({ title: q.replace(/[？?]+$/, '') + '？', name: L.name !== undefined ? L.name : name, src: PSRC[L.src], bins: tpl[1], why: L.why.trim() });
          ui.ln = null; close();
        } }, allOk ? '提交出题' : '校验没通过')];
    }
    return modal(true,
      el('div', { class: 'nte-sheet' },
        el('div', { class: 'nte-sheet-h' },
          el('div', { class: 'nte-sheet-tt' }, el('h2', { class: 'lk-title', id: 'lk-title' }, '出题'), el('span', { class: 'lk-sub' }, '你出的题会进入本期，和城里的题一起推演、封存、开奖')),
          steps),
        el('button', { type: 'button', class: 'nte-close nte-sheet-x', 'aria-label': '关闭', onclick: close }, '✕'),
        el('div', { class: 'lk-body nte-sheet-b' }, body),
        el('div', { class: 'nte-sheet-f' }, next)));
  }

  // --- 保险箱: every envelope; an opened one replays its 拆封核对 -------------------------------------
  function panelVault() {
    const list = loadPeriods().filter((x) => x.world && x.envelope);
    const tile = (x) => {
      const opened = !!x.settle;
      const st = opened ? (x.settle.hit ? ['猜中', 'y'] : ['没猜中', 'r']) : ['锁着', ''];
      return el('button', { type: 'button', class: 'nte-env' + (opened ? ' open' : ''), onclick: () => (opened ? open('settle', x.id) : host.say(`${x.topic.due.slice(5).replace('-', '/')} 开奖，到时当众打开`)), 'aria-label': opened ? x.topic.question : `锁着的信封 ${x.envelope.hash.slice(0, 8)}` },
        el('span', { class: 'nte-env-art', 'aria-hidden': 'true' }, opened ? null : el('i', { class: 'nte-env-lock' }, lockIcon('#111214', 12))),
        el('span', { class: 'nte-chip ' + st[1] }, st[0]),
        el('b', {}, opened ? x.topic.question : '内容加密中'),
        el('span', { class: 'lk-mono' }, x.envelope.hash.slice(0, 16) + '…'));
    };
    return side(head('保险箱', `${list.length} 个信封`),
      el('div', { class: 'lk-body' },
        el('p', { class: 'lk-sub' }, '锁进来的答案只露出一串防伪码。开奖日当众打开，任何人都能按同样步骤核对。点开过的信封可以再核对一次。'),
        list.length ? el('div', { class: 'nte-envs' }, list.slice().reverse().map(tile)) : el('div', { class: 'lk-empty' }, '还没有信封。推演完一道题，锁进保险箱，信封就在这里。'),
        el('a', { class: 'nte-pill ghost sm', href: 'org.html#vault', style: 'align-self:flex-start' }, '在档案馆看完整信封墙 →')));
  }

  // --- what the map's 一键演示 drives (the same steps a person's clicks take) ---------------------------
  const demo = {
    /** 质疑 / 补充 filled in the city's way: the leading news counts less, one missing piece added */
    challenge(stepTwo) {
      const c = host.current();
      if (!c || !c.p || !c.p.sim) return;
      const opt = challengeOptions(c.p);
      const odds = oddsAt(c.p, 20);
      const bins = shortBins(c.p);
      const topBin = bins[odds.indexOf(Math.max(...odds))];
      const second = odds.map((v, i) => [v, i]).sort((a, b) => b[0] - a[0])[1][1];
      if (!stepTwo) ui.draft = [(opt.news.find((n) => n.bin === topBin) || opt.news[0]).lighter];
      else ui.draft.push(opt.add[second]);
      render();
    },
    rerun: () => rerun(),
    /** the four layers, unsigned first, then layer i by vendor i */
    sign(i) {
      const p = host.current().p;
      if (i < 0) p.seal.signatures.forEach((sg) => { sg.signed = false; });
      else { p.seal.signatures[i].signed = true; p.seal.signatures[i].vendor = VENDORS[i]; }
      savePeriod(p);
      render();
    },
    seal: () => sealNow(host.current().p),
    convDone: () => { const c = host.current(); return !!(c && c.p && c.p.convPlayed) && ui.conv == null; },
  };

  return { open, close, tick, demo, isOpen: () => !!ui.kind, kind: () => ui.kind };
}
