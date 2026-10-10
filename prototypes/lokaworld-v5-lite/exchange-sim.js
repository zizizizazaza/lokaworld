// 交易所 · 推演回放 — the market side of a city question's 推演: one run's four
// prices over the 20 days, then the 200 runs averaging into the odds (with the
// sampling error and the crowd's consensus line). Same period data as the city's
// 推演台 (period.js, kept in step by world-link.js on world.html).
// build.mjs adds an empty slot (#lite-xsim, data-dc-external) under the quotes;
// exchange.html#q=q2 opens that question on 题目市场.

import { loadPeriods, DAYS, PATHS } from './period.js';

const BIN_COLORS = ['#8C939B', '#5DA9D6', '#FFD60A', '#FF8A5B'];
const BINS = ['大跌', '小跌', '小涨', '大涨'];
const pct = (x) => Math.round(x * 100) + '%';
const app = () => window.dcApp;
const ui = { selDay: null, conv: null, timer: null, key: '' };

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
  kids.flat().forEach((k) => k != null && e.append(k.nodeType ? k : document.createTextNode(String(k))));
  return e;
}

const periodFor = (qid) => loadPeriods().find((p) => p.world && p.world.qid === qid) || null;

function chart(p, bins) {
  const sim = p.sim;
  const W = 620, H = 200, L = 30, R = 10, T = 10, B = 26, maxY = 0.8;
  const x = (d) => L + (d / DAYS) * (W - L - R);
  const y = (v) => T + (1 - Math.min(v, maxY) / maxY) * (H - T - B);
  const sel = ui.selDay;
  return sv('svg', { viewBox: `0 0 ${W} ${H}`, class: 'xs-chart', role: 'img', 'aria-label': '其中一遍推演里四个选项的价格走势' },
    [0, 0.2, 0.4, 0.6, 0.8].map((v) => [sv('line', { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: 'rgba(255,255,255,.07)' }), sv('text', { x: 0, y: y(v) + 4, 'font-size': 10, fill: '#9AA1A9' }, Math.round(v * 100) + '%')]),
    sel ? sv('line', { x1: x(sel), x2: x(sel), y1: T, y2: H - B, stroke: '#FF3D8B', 'stroke-width': 1.5, 'stroke-dasharray': '3 3' }) : null,
    [0, 1, 2, 3].map((i) => sv('polyline', { points: sim.prices.map((pr, d) => `${x(d)},${y(pr[i])}`).join(' '), fill: 'none', stroke: BIN_COLORS[i], 'stroke-width': i === sim.heavy ? 3 : 2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' })),
    // news days along the bottom; red where the organisation's own rules blocked a step
    sim.days.filter((d) => d.shock || d.chain.some((c) => c.blocked)).map((d) => {
      const blocked = d.chain.some((c) => c.blocked);
      const g = sv('g', { class: 'xs-tick', tabindex: '0', role: 'button', 'aria-label': `第 ${d.day} 天：${d.shock || '规矩拦下了一步'}` },
        sv('circle', { cx: x(d.day), cy: H - B + 12, r: d.day === sel ? 7 : 5, fill: blocked ? '#FF5A5F' : '#FFD60A', stroke: d.day === sel ? '#FF3D8B' : 'none', 'stroke-width': 2 }));
      const pick = () => { ui.selDay = d.day; render(true); };
      g.addEventListener('click', pick);
      g.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(); } });
      return g;
    }));
}

function render(force) {
  const slot = document.getElementById('lite-xsim');
  const a = app();
  if (!slot || !a) return;
  if (!slot.firstChild) force = true;   // the slot is re-created when the 题目市场 tab comes back
  const qid = a.state.qsel || 'q1';
  const p = periodFor(qid);
  const key = [qid, p ? p.id + (p.sim ? 's' : '') + (p.envelope ? 'e' : '') : '-', ui.selDay, ui.conv].join('|');
  if (!force && key === ui.key) return;
  ui.key = key;

  if (!p || !p.sim) {
    slot.replaceChildren(el('div', { class: 'nte-panel xs', 'data-mark': 'REPLAY' },
      el('div', { class: 'xs-head' }, el('span', { class: 'nte-tab' }, el('i', { 'aria-hidden': 'true' }, '▶'), '推演回放'), el('span', { class: 'xs-sub' }, '城里的 AI 们推演 20 天，再重演 200 遍取平均')),
      el('div', { class: 'xs-empty' },
        el('span', { class: 'nte-num' }, el('b', {}, '0'), el('small', {}, `runs / ${PATHS}`)),
        el('div', {}, el('b', {}, '这道题还没在城里推演'), el('div', { class: 'xs-sub' }, '去世界里点「开始」，推演完这里会出现价格走势和 200 遍的平均结果。')),
        el('a', { class: 'nte-pill y', href: `world.html#q=${qid}` }, '去世界开始推演 →'))));
    return;
  }

  const sim = p.sim;
  // long labels like 大跌（跌超 4%） → 大跌 (the range is on the question card)
  const bins = (p.topic.bins || BINS).map((b) => b.replace(/（.*）$/, ''));
  if (ui.selDay == null) { const news = sim.days.filter((d) => d.shock); ui.selDay = news.length ? news[news.length - 1].day : DAYS; }
  const d = sim.days[ui.selDay - 1];
  const k = ui.conv != null ? Math.max(1, ui.conv) : sim.converge.length;
  const dist = sim.converge[k - 1] || sim.dist;
  const topI = dist.indexOf(Math.max(...dist));
  const blocked = d.chain.find((c) => c.blocked);

  const replay = () => {
    clearInterval(ui.timer);
    ui.conv = 0;
    ui.timer = setInterval(() => { ui.conv++; if (ui.conv >= sim.converge.length) { clearInterval(ui.timer); ui.conv = null; } render(true); }, 90);
  };

  slot.replaceChildren(el('div', { class: 'nte-panel xs', 'data-mark': 'REPLAY' },
    el('div', { class: 'xs-head' },
      el('span', { class: 'nte-tab' }, el('i', { 'aria-hidden': 'true' }, '▶'), '推演回放'),
      el('span', { class: 'xs-sub' }, `第 ${p.sim.version || 1} 版 · ${p.org.name} 和城里的 AI 们一起推演 · ${p.envelope ? '答案已锁进保险箱' : '还没锁进保险箱'}`),
      el('a', { class: 'nte-pill ghost sm', href: `world.html#q=${qid}` }, '在世界里看 →')),
    el('div', { class: 'xs-body' },
      el('div', { class: 'xs-left' },
        el('div', { class: 'xs-legend' }, el('span', { class: 'xs-k' }, '其中一遍的四档价格'), bins.map((b, i) => el('span', {}, el('i', { style: `background:${BIN_COLORS[i]}` }), b))),
        chart(p, bins),
        el('div', { class: 'nte-row' + (blocked ? ' fail' : ' cur') },
          el('span', { class: 'nte-num' }, el('b', {}, d.day), el('small', {}, 'day')),
          el('div', {}, el('div', { class: 't' }, d.shock ? `「${d.shock}」` : '没有新消息'),
            el('div', { class: 'd' }, blocked ? `${blocked.who} · ${blocked.act}：${blocked.text}` : `成交 ${d.volume} 手 · ${d.price.map((v, i) => `${bins[i]} ${pct(v)}`).join(' / ')}`)),
          blocked ? el('span', { class: 'nte-chip r' }, '被规矩拦下') : null),
        el('span', { class: 'xs-sub' }, '点下面的圆点看那一天：黄色是有新消息，红色是组织自己的规矩拦下了一步。')),
      el('div', { class: 'xs-right' },
        el('div', { class: 'xs-runs' },
          el('span', { class: 'nte-num' }, el('b', {}, Math.min(PATHS, k * 10)), el('small', {}, `runs / ${PATHS}`)),
          el('button', { type: 'button', class: 'nte-pill w sm', onclick: replay, disabled: ui.conv != null ? true : null }, ui.conv != null ? '重演中…' : '重播 200 遍')),
        el('div', { class: 'nte-bar' }, el('i', { style: `width:${(k / sim.converge.length) * 100}%` })),
        el('div', { class: 'nte-dist' }, dist.map((v, i) => el('div', { class: 'r' + (i === topI ? ' top' : '') }, el('span', {}, bins[i]),
          el('span', { class: 'track' }, el('span', { class: 'fill', style: `width:${v * 100}%` }),
            ui.conv == null ? el('span', { class: 'err', style: `left:${Math.max(0, v - sim.error) * 100}%;width:${sim.error * 200}%` }) : null,
            el('span', { class: 'cons', style: `left:${p.topic.consensus[i] * 100}%`, title: `大众 ${pct(p.topic.consensus[i])}` })),
          el('b', {}, pct(v))))),
        el('div', { class: 'xs-notes' },
          el('span', {}, el('i', { class: 'xs-sw w' }), `白框 = 可能偏差 ±${(sim.error * 100).toFixed(1)}%`),
          el('span', {}, el('i', { class: 'xs-sw pk' }), '粉线 = 大众怎么看')),
        el('div', { class: 'xs-heavy' }, el('span', {}, `${p.org.name}押得最重`), el('b', {}, bins[sim.heavy]))))));
}

// exchange.html#q=q2 → 题目市场 on that question
function fromHash() {
  const a = app();
  const q = new URLSearchParams(location.hash.replace(/^#/, '')).get('q');
  if (a && q && /^q[123]$/.test(q)) a.setState({ mk: 'q', qsel: q, qbin: undefined });
}

const start = () => { fromHash(); render(true); };
document.addEventListener('dc:render', () => render(false));
window.addEventListener('hashchange', fromHash);
window.addEventListener('storage', (e) => { if (e.key === 'loka.lite.periods.v1') render(true); });
if (app()) start(); else document.addEventListener('dc:render', start, { once: true });
