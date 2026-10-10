// 档案馆 · 文明史 (docs/文明演化设计.md §6): how the city has changed, period by period —
// AI against the crowd, every period's events, the family tree of the institutions and
// which formulas have done best. Read-only; the data is civ.js's (loka.lite.civ.v1).
// build.mjs adds the empty slot (#lite-civ); org.html#civ scrolls to it.

import { civ, dayOf, era, formulaBoard, summary, aliveOf, RULES, START_DAY } from './civ.js';
import { FORMULAS } from './period.js';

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
const kin = (name) => `${name}${/[A-Za-z0-9]$/.test(name) ? ' ' : ''}的后代`;

/** AI and the crowd per period, with the period numbers underneath. */
function chart(hist) {
  const w = 640, h = 140;
  const ai = hist.map((x) => x.acc);
  const cr = hist.map((x) => x.crowd);
  const lo = Math.min(40, ...ai, ...cr) - 2, hi = Math.max(80, ...ai, ...cr) + 2;
  const X = (i) => (hist.length === 1 ? w / 2 : (i / (hist.length - 1)) * w);
  const Y = (v) => h - ((v - lo) / (hi - lo)) * h;
  const path = (vals) => vals.map((v, i) => `${i ? 'L' : 'M'} ${X(i).toFixed(1)} ${Y(v).toFixed(1)}`).join(' ');
  return el('figure', { class: 'lk-acc ch-acc' },
    sv('svg', { viewBox: `-14 -10 ${w + 28} ${h + 34}`, role: 'img', 'aria-label': `每期 AI 准确度 ${ai.join('、')}；大众 ${cr.join('、')}` },
      sv('line', { x1: 0, x2: w, y1: Y(50), y2: Y(50), class: 'g' }),
      sv('path', { d: path(cr), class: 'cr' }),
      sv('path', { d: path(ai), class: 'ai' }),
      ...ai.map((v, i) => sv('circle', { cx: X(i), cy: Y(v), r: 4, class: 'ai' })),
      ...hist.map((x, i) => { const t = sv('text', { x: X(i), y: h + 20, 'text-anchor': 'middle', class: 't' }); t.textContent = `${x.period}期`; return t; })),
    el('figcaption', {}, el('span', { class: 'ai' }, 'AI 准确度'), el('span', { class: 'cr' }, '大众'), el('span', {}, '虚线 = 50（瞎猜）')));
}

/** Family tree: the first nine and the newcomers as roots, descendants under their parent. */
function tree(c) {
  const all = c.roster;
  const kids = (id) => all.filter((r) => r.parent === id);
  const node = (r) => el('li', { class: 'ch-node' + (r.died ? ' dead' : '') },
    el('span', { class: 'ch-n' },
      el('b', {}, r.name),
      el('small', {}, r.kind === 'user' ? `你的组织${(r.joins || 1) > 1 ? ` · 第 ${r.joins} 次入场` : ''}` : `${FORMULAS[r.f].name}${r.size > 1 ? ' · 重仓' : r.size < 1 ? ' · 轻仓' : ''}`),
      r.died ? el('em', { class: 'down' }, `第 ${r.died} 期清盘`) : el('em', { class: 'up' }, `资金 ${Math.round(r.capital)}`),
      r.mutation ? el('small', { class: 'ch-mut' }, r.mutation) : null),
    kids(r.id).length ? el('ul', {}, kids(r.id).map(node)) : null);
  return el('ul', { class: 'ch-tree' }, all.filter((r) => !r.parent).map(node));
}

function render() {
  const slot = document.getElementById('lite-civ');
  if (!slot) return;
  const c = civ();
  const key = JSON.stringify([c.period, c.history.length]);
  if (slot.dataset.key === key && slot.firstChild) return;
  slot.dataset.key = key;
  const day = dayOf(c);
  const sm = summary(c);
  const head = el('div', { class: 'xs-head' },
    el('span', { class: 'nte-tab' }, el('i', { 'aria-hidden': 'true' }, '◆'), '文明史'),
    el('span', { class: 'xs-sub' }, `每过一期（20 个文明日），按开奖结果给城里每家机构结算：资金低于 ${RULES.windUp} 清盘，收益最高且 ≥ +${Math.round(RULES.spawnAt * 100)}% 的复制出后代，少于 ${RULES.minAlive} 家时外来者入场`),
    el('span', { class: 'ov-count' }, el('span', { class: 'nte-num' }, el('b', {}, day), el('small', {}, era(day))), el('span', { class: 'nte-num' }, el('b', {}, aliveOf(c.roster).length), el('small', {}, 'alive'))));
  if (!c.history.length) {
    slot.replaceChildren(el('div', { class: 'nte-panel ov', 'data-mark': 'CIVILIZATION' }, head,
      el('div', { class: 'xs-empty' },
        el('span', { class: 'nte-num' }, el('b', {}, START_DAY), el('small', {}, '文明日')),
        el('div', {}, el('b', {}, '文明刚开局'), el('div', { class: 'xs-sub' }, '第 1 期开奖并演化之后，这里会记下谁清盘、谁诞生、AI 有没有比大众准。')),
        el('a', { class: 'nte-pill y', href: 'world.html' }, '去世界推演第 1 期 →'))));
    return;
  }
  const board = formulaBoard(c);
  const maxAbs = Math.max(1, ...board.map((x) => Math.abs(x.pnl)));
  const nameIn = (h, id) => (h.snapshot.find((r) => r.id === id) || { name: id }).name;
  slot.replaceChildren(el('div', { class: 'nte-panel ov ch', 'data-mark': 'CIVILIZATION' }, head,
    el('div', { class: 'ch-body' },
      el('div', { class: 'lk-civstats' },
        [['开局', `${sm.startN} 家`], ['现在', `${sm.aliveN} 家`], ['清盘', `${sm.diedN} 家`], ['诞生', `${sm.bornN} 家`]].map(([k, v]) => el('div', {}, el('small', {}, k), el('b', {}, v)))),
      el('section', { class: 'ch-sec' }, el('h3', {}, '有没有变准'), chart(c.history),
        el('p', { class: 'xs-sub' }, `${sm.periods} 期里，AI 有 ${sm.acc.filter((v, i) => v > sm.crowd[i]).length} 期比大众准。曲线是多少就画多少。`)),
      el('section', { class: 'ch-sec' }, el('h3', {}, '大事记'),
        el('ol', { class: 'ch-log' }, c.history.slice().reverse().map((h) => el('li', {},
          el('span', { class: 'ch-day' }, el('b', {}, h.day), el('small', {}, `第 ${h.period} 期`)),
          el('div', { class: 'ch-ev' },
            el('div', { class: 'ch-qs' }, h.questions.map((q) => el('span', { class: 'nte-chip' + (q.hit ? ' y' : '') }, `${q.title.replace(/[？?]$/, '')} → ${q.actual}`))),
            el('div', { class: 'xs-sub' }, `AI 准确度 ${h.acc} · 大众 ${h.crowd}`),
            el('div', { class: 'ch-moves' },
              h.died.map((id) => el('span', { class: 'ch-tag down' }, `${nameIn(h, id)} 清盘`)),
              h.born.map((id) => { const r = h.snapshot.find((x) => x.id === id); return el('span', { class: 'ch-tag up' }, `${r.name} 入场${r.parent ? `（${kin(nameIn(h, r.parent))}）` : '（外来者）'}`); }),
              !h.died.length && !h.born.length ? el('span', { class: 'xs-sub' }, '没有机构清盘，也没有新机构') : null)))))),
      el('section', { class: 'ch-sec' }, el('h3', {}, '族谱'), tree(c)),
      el('section', { class: 'ch-sec' }, el('h3', {}, '哪种公式活得最好（累计盈亏）'),
        el('div', { class: 'lk-evrows' }, board.map((x) => el('div', { class: 'lk-fbrow' },
          el('b', {}, x.name), el('span', { class: 'lk-fbbar' + (x.pnl < 0 ? ' neg' : '') }, el('i', { style: `width:${(Math.abs(x.pnl) / maxAbs) * 100}%` })), el('em', { class: x.pnl >= 0 ? 'up' : 'down' }, `${x.pnl > 0 ? '+' : ''}${Math.round(x.pnl)}`))))),
      el('p', { class: 'xs-sub ch-note' }, '第 2 期起的题目和开奖结果是演示用的预设：每道题的结果按「一半大众的猜测 + 一半消息的指向」用固定种子抽出来，不是挑出来让 AI 显得准的。'))));
}

function scrollToCiv() {
  if (location.hash !== '#civ') return;
  const slot = document.getElementById('lite-civ');
  if (slot) slot.scrollIntoView({ behavior: 'smooth', block: 'start' });
}
document.addEventListener('dc:render', render);
window.addEventListener('storage', (e) => { if (e.key === 'loka.lite.civ.v1') { const s = document.getElementById('lite-civ'); if (s) s.dataset.key = ''; render(); } });
window.addEventListener('hashchange', scrollToCiv);
const start = () => { render(); setTimeout(scrollToCiv, 300); };
if (window.dcApp) start(); else document.addEventListener('dc:render', start, { once: true });
