// Arena (商学院) — front-end prototype, no backend.
//
// A newspaper, not a dashboard: FT / Economist texture, 538-style plain
// sentences before numbers, Kalshi-style market rows. Rules and white space
// separate content; the live stage is the only box. Sections:
//   要闻      front page — lead story + annotated chart, live stage, wire,
//             every open market, standings, recent settlements
//   盘口      one market — annotated chart, spec, the reader's own forecast
//             (scored like the AI), holdings, seals (recompute the hash);
//             a settled one shows its scorecard
//   组织      one organisation — NAV, the three roles, decision log, positions
//   结算档案  every settlement, append-only
//   方法与验证 the five layers, a page version of `pramana verify`, the
//             sealed envelope, scoring and calibration, the fingerprint
//   提问与推演 one entry for outside questions: a settleable one becomes a
//             new market (立项, locked on confirm); a "what if…" one runs
//             shock and control paths from a copy of "now" and compares them
//
// Everything runs on the in-browser mock world (lib/arena_engine.js) and is
// labelled as simulated. Product decisions behind it: docs/商学院方案修订.md.
//
// createArena({ onHome }) → HTMLElement. `#arena?view=market` opens a section.

import '../styles/arena.css';
import { createWorld, argmax, brier, fmtK, pct, sha256Hex, ontologyFingerprint } from '../lib/arena_engine.js';
import { TYPE_TINT, BIN_COLOR, BLUE, UP, DOWN, INK } from '../lib/arena_theme.js';
import { SHOCKS, MARKET_TEMPLATES, ONTOLOGY } from '../data/arena_seed.js';

// The newspaper faces are only needed here; load them when the screen is built.
const FONT_HREF = 'https://fonts.googleapis.com/css2?family=Newsreader:opsz,wght@6..72,400..700&family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&family=Noto+Serif+SC:wght@600;700&display=swap';
function ensureFonts() {
  if (document.querySelector('link[data-arena-fonts]')) return;
  const link = document.createElement('link');
  link.rel = 'stylesheet';
  link.href = FONT_HREF;
  link.dataset.arenaFonts = '1';
  document.head.appendChild(link);
}

const esc = (s) => String(s ?? '')
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const signed = (v, d = 1) => `${v >= 0 ? '+' : ''}${(v * 100).toFixed(d)}%`;
const tone = (v) => (v >= 0 ? UP : DOWN);
const int = (v) => Math.round(v).toLocaleString('en-US');

const VIEWS = [
  { key: 'world', label: '要闻' },
  { key: 'market', label: '盘口' },
  { key: 'org', label: '组织' },
  { key: 'archive', label: '结算档案' },
  { key: 'method', label: '如何验证' },
  { key: 'sim', label: '提问与推演' },
];
const SPEEDS = [
  { k: 0, label: '暂停' },
  { k: 1, label: '1×', ms: 2400, steps: 1 },
  { k: 10, label: '10×', ms: 240, steps: 1 },
];
const TAG = {
  NEWS: '新闻', REPORT: '研报', KOL: '喊话', TRADE: '成交', BLOCK: '拦截', DELEVER: '强平',
  LIQUIDATE: '清盘', SPAWN: '新生', SEAL: '封存', SETTLE: '揭晓', OPEN: '开盘',
};
const KICKER = { SETTLE: '揭晓', LIQUIDATE: '清盘', SPAWN: '新组织', DELEVER: '风控', NEWS: '市场消息', KOL: '舆论', REPORT: '研报', OPEN: '新盘口' };
const PRI = { SETTLE: 9, LIQUIDATE: 8, SPAWN: 7, DELEVER: 6, NEWS: 5, KOL: 5, OPEN: 4, REPORT: 4, SEAL: 3, BLOCK: 3, TRADE: 2 };
const PREFILL_DAYS = 141;
const SEND_ICON = '<svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 15.5V4.5M5 9.5l5-5 5 5"/></svg>';
const WORLD_SEED = 20260929;

function change(hist, days) {
  if (hist.length < 2) return 0;
  return hist.at(-1).v / hist[Math.max(0, hist.length - 1 - days)].v - 1;
}
function maxDrawdown(hist) {
  let peak = -Infinity;
  let dd = 0;
  for (const { v } of hist) { peak = Math.max(peak, v); dd = Math.max(dd, 1 - v / peak); }
  return dd;
}

// Seal-like emblem instead of initials: hatched ring in the type tint, one
// serif character. Placeholder until a designer sets the organisations' look.
function emblem(o, size = 34, dark = false) {
  const ink = dark ? '#F2F2F3' : INK;
  const fill = dark ? '#0A0D16' : 'var(--paper)';
  const ch = o.name.replace('散户 · ', '').slice(0, 1);
  return `<svg class="ar-emb" width="${size}" height="${size}" viewBox="0 0 40 40" aria-hidden="true">
    <defs><pattern id="arh-${o.type}" width="2.6" height="2.6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="2.6" stroke="${TYPE_TINT[o.type] || '#888'}" stroke-width="1"/></pattern></defs>
    <circle cx="20" cy="20" r="18.6" fill="url(#arh-${o.type})"/>
    <circle cx="20" cy="20" r="18.6" fill="none" stroke="${ink}" stroke-width="1"/>
    <circle cx="20" cy="20" r="12.8" style="fill:${fill}" stroke="${ink}" stroke-width="0.7"/>
    <text x="20" y="25" text-anchor="middle" font-family="Noto Serif SC, Songti SC, serif" font-weight="700" font-size="14" fill="${ink}">${esc(ch)}</text></svg>`;
}

// 538: one plain sentence before any number.
function sayMarket(m) {
  const p = m.prices;
  const i1 = argmax(p);
  const up = p[2] + p[3];
  const side = up >= 0.5 ? `偏向上涨（两档合计 ${pct(up)}）` : `偏向下跌（两档合计 ${pct(1 - up)}）`;
  if (p[i1] >= 0.6) return `AI 社会相当笃定：大概率「${m.bins[i1]}」。`;
  if (p[i1] >= 0.4) return `倾向「${m.bins[i1]}」，但仍有分歧；整体${side}。`;
  return `分歧很大，没有一档过四成；整体${side}。`;
}

// FT-style line chart as an SVG string: direct end labels (no legend), text
// annotations with leader lines, vertical markers (seals, settlement day).
function lineChart({
  W = 720, H = 270, L = 40, R = 124, T = 26, B = 30,
  x0, x1, yMin = 0, yMax = 1, yTicks = [0, 0.25, 0.5, 0.75, 1], yFmt = (v) => `${Math.round(v * 100)}`,
  series, notes = [], vlines = [], hlines = [], aria = '',
}) {
  const X = (t) => L + ((t - x0) / Math.max(1, x1 - x0)) * (W - L - R);
  const Y = (v) => T + (1 - (v - yMin) / Math.max(1e-9, yMax - yMin)) * (H - T - B);
  const mono = 'IBM Plex Mono, monospace';
  const sans = 'IBM Plex Sans, PingFang SC, sans-serif';
  const grid = yTicks.map((g, i) => `<line x1="${L}" x2="${W - R}" y1="${Y(g)}" y2="${Y(g)}" stroke="${i === 0 ? INK : '#DEDBD3'}" stroke-width="${i === 0 ? 1 : 0.8}"/><text x="${L - 6}" y="${Y(g) + 4}" text-anchor="end" font-size="11" fill="#6B6B72" font-family="${mono}">${yFmt(g)}</text>`).join('');
  const refs = hlines.map((h) => `<line x1="${L}" x2="${W - R}" y1="${Y(h.v)}" y2="${Y(h.v)}" stroke="#8A8A90" stroke-width="0.8" stroke-dasharray="2 3"/><text x="${W - R - 4}" y="${Y(h.v) - 5}" text-anchor="end" font-size="11" fill="#6B6B72" font-family="${sans}">${esc(h.label)}</text>`).join('');
  const marks = vlines.map((v) => `<line x1="${X(v.t)}" x2="${X(v.t)}" y1="${T - 6}" y2="${H - B}" stroke="${v.color || '#B5B2AA'}" stroke-width="1" stroke-dasharray="${v.dash || '3 3'}"/>${v.label ? `<text x="${X(v.t)}" y="${T - 10}" text-anchor="middle" font-size="11" fill="${v.color || '#6B6B72'}" font-family="${sans}">${esc(v.label)}</text>` : ''}`).join('');
  const lines = series.map((s) => `<polyline points="${s.points.map(([t, v]) => `${X(t).toFixed(1)},${Y(v).toFixed(1)}`).join(' ')}" fill="none" stroke="${s.color}" stroke-width="${s.width || 1.6}" stroke-linejoin="round"/>`).join('');
  const ends = series.filter((s) => s.label && s.points.length)
    .map((s) => ({ s, y: Y(s.points.at(-1)[1]), x: X(s.points.at(-1)[0]) }))
    .sort((a, b) => a.y - b.y);
  for (let k = 1; k < ends.length; k++) if (ends[k].y - ends[k - 1].y < 15) ends[k].y = ends[k - 1].y + 15;
  const labels = ends.map(({ s, x, y }) => `<text x="${x + 8}" y="${y + 4}" font-size="12" font-weight="${s.bold ? 600 : 400}" fill="${s.color}" font-family="${sans}">${esc(s.label)}</text>`).join('');
  // Notes that sit close together alternate above / below so their text never collides.
  let prev = null;
  const anns = [...notes].sort((a, b) => a.t - b.t).map((n, k) => {
    const px = X(n.t);
    const py = Y(n.v);
    let above = py > T + 76;
    if (prev && px - prev.px < 120 && prev.above === above) above = !above;
    prev = { px, above };
    const ty = above ? py - 44 : py + 34;
    const anchor = px > (W - R) * 0.68 ? 'end' : 'start';
    const tx = px + (anchor === 'end' ? -4 : 4);
    const body = n.text ? (n.text.length > 13 ? [n.text.slice(0, 13), n.text.slice(13, 26)] : [n.text]) : [];
    return `<circle cx="${px}" cy="${py}" r="3.2" style="fill:var(--paper)" stroke="${INK}" stroke-width="1.2"/>
      <line x1="${px}" y1="${py + (above ? -4 : 4)}" x2="${px}" y2="${ty + (above ? 6 : -14)}" stroke="${INK}" stroke-width="0.8"/>
      <text x="${tx}" y="${ty - 2}" text-anchor="${anchor}" font-size="12" fill="${INK}" font-family="${sans}"><tspan font-weight="600">${esc(n.title)}</tspan>${body.map((t, j) => `<tspan x="${tx}" dy="${j === 0 ? 14 : 13}">${esc(t)}</tspan>`).join('')}</text>`;
  }).join('');
  const axis = `<text x="${L}" y="${H - 9}" font-size="11" fill="#6B6B72" font-family="${mono}">第 ${x0} 天</text><text x="${W - R}" y="${H - 9}" text-anchor="end" font-size="11" fill="#6B6B72" font-family="${mono}">第 ${x1} 天</text>`;
  return `<svg class="ar-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(aria)}">${grid}${refs}${marks}${lines}${anns}${labels}${axis}</svg>`;
}

export function createArena({ onHome } = {}) {
  ensureFonts();
  const el = document.createElement('div');
  el.className = 'screen ar';

  const world = createWorld(WORLD_SEED);
  world.prefill(PREFILL_DAYS);

  const initialView = ((window.location.hash || '').match(/^#arena\?view=(\w+)/) || [])[1];
  const ui = {
    view: VIEWS.some((v) => v.key === initialView) || initialView === 'internal' ? initialView : 'world',
    marketId: null,
    orgId: null,
    speed: 1,
    timer: null,
    active: false,
    forecasts: {},           // marketId → { p, t, aiAtSubmit, you? }  (kept in memory only)
    draft: null,             // { market, raw[4] } while the reader drags the sliders
    sim: { mode: 'shock', shock: SHOCKS[0].key, rules: null, horizon: 15, paths: 12, running: false, done: 0, total: 0, result: null, results: [] },
    method: { sealN: null, tamper: false, run: null, shown: 0 },
    ask: { msgs: [], stage: 'idle', pending: null, spec: null, marketId: null, typing: false, bench: { items: [], active: null } },
    verify: null,
  };
  let lastEv = world.events[0]?.id ?? 0;
  ui.sim.rules = { maxMarketExposure: world.rules.maxMarketExposure, maxDrawdown: world.rules.maxDrawdown, liquidationLine: world.rules.liquidationLine };
  // Askers' markets, by the day they were opened — replayed into what-if
  // copies so a branch starts from exactly the world on screen.
  const customLog = [];
  function replayWorld(T) {
    const w = createWorld(WORLD_SEED);
    for (let i = 0; i < T; i++) {
      w.step();
      for (const c of customLog) if (c.tick === w.tick) w.openCustom(c.spec);
    }
    return w;
  }

  const alive = () => world.orgs.filter((o) => o.status === 'active').sort((a, b) => world.nav(b) - world.nav(a));
  const deadRecent = (n) => world.orgs.filter((o) => o.status !== 'active').sort((a, b) => b.diedTick - a.diedTick).slice(0, n);
  const orgById = (id) => world.orgs.find((o) => o.id === id);
  const navOf = (o) => (o.status === 'active' ? world.nav(o) : o.navHist.at(-1).v);
  const findMarket = (id) => {
    const m = world.markets.find((x) => x.id === id);
    if (m) return { kind: 'open', m };
    const a = world.archive.find((x) => x.id === id);
    return a ? { kind: 'settled', a } : null;
  };

  // ── headlines: what an editor would lead with ────────────────────────────

  function toHeadline(e) {
    const org = e.org && orgById(e.org);
    switch (e.type) {
      case 'SETTLE': {
        const a = world.archive.find((x) => x.id === e.market);
        if (!a) return { h: e.title, d: e.body };
        const p = pct(a.judged[a.outcome]);
        const d = a.hit
          ? `封存时 AI 社会给这一档 ${p}，判断对了。成绩${a.brier < a.naive ? '好过' : '不如'}“什么都不预测”的天真基线，${a.brier < a.consensus ? '也胜过' : '但输给了'}市场共识。`
          : `封存时 AI 社会只给这一档 ${p}，判断错了。复盘认为问题出在${a.attribution.layer}层：${a.attribution.text}。`;
        return { h: `${a.short}揭晓：落在「${a.bins[a.outcome]}」，${a.hit ? '判断命中' : '判断未命中'}`, d };
      }
      case 'LIQUIDATE': return { h: `${org ? org.name : ''}被清盘`, d: `${org ? org.typeLabel : ''}。${org ? org.obituary : ''}` };
      case 'SPAWN': return { h: `${org ? org.name : ''}入场，继承${org?.lineage || ''}的策略`, d: '盈利组织的策略参数经过变异，生成了一家新的参与者，带着 10 万 U 虚拟资本入场。' };
      case 'DELEVER': return { h: `${org ? org.name : ''}回撤过线，被风控强制减仓`, d: '编排员执行硬规则：回撤超过 25%，所有仓位减半。' };
      case 'NEWS': {
        const short = e.body.split(' · ')[0];
        const good = e.body.includes('利多');
        return { h: e.title, d: `对${short}是${good ? '利好' : '利空'}。宏观和事件驱动基金最先读到这条消息，散户要等 KOL 转述之后才会跟进。` };
      }
      default: return { h: e.title, d: e.body };
    }
  }
  const headline = { e: null, pri: -1, day: -99 };
  function updateHeadline(fresh) {
    for (const e of fresh) {
      const p = PRI[e.type] || 0;
      if (p < 4) continue;
      if (p >= headline.pri || world.tick - headline.day >= 3) Object.assign(headline, { e, pri: p, day: world.tick });
    }
  }
  { const e = world.events.find((x) => (PRI[x.type] || 0) >= 5); if (e) Object.assign(headline, { e, pri: PRI[e.type], day: world.tick }); }

  // ── chart builders ───────────────────────────────────────────────────────

  function newsNotes(m, hist, count) {
    const top = argmax(hist.at(-1).p);
    return world.events
      .filter((e) => e.type === 'NEWS' && e.market === m.id)
      .map((e) => {
        const at = hist.findIndex((r) => r.t === e.tick);
        if (at < 1) return null;
        return { e, at, d: hist[at].p[top] - hist[at - 1].p[top] };
      })
      .filter(Boolean)
      .sort((a, b) => Math.abs(b.d) - Math.abs(a.d))
      .slice(0, count)
      .map(({ e, at, d }) => ({ t: hist[at].t, v: hist[at].p[top], title: `第 ${e.tick} 天 · ${d >= 0 ? '+' : ''}${Math.round(d * 100)} 点`, text: e.title }));
  }
  function binSeries(bins, hist, top) {
    return bins.map((b, i) => ({
      points: hist.map((r) => [r.t, r.p[i]]), color: BIN_COLOR[i], width: i === top ? 2.6 : 1.5,
      label: `${b} ${pct(hist.at(-1).p[i])}`, bold: i === top,
    }));
  }
  // On a phone the same SVG is drawn on a narrower canvas so its text stays legible.
  const narrow = () => (body.clientWidth || window.innerWidth) < 600;
  function marketChart(m, { W = 720, H = 270, notes = 2 } = {}) {
    if (narrow()) { W = 420; H = Math.round(H * 0.95); notes = 1; }
    const top = argmax(m.prices);
    const vlines = [
      ...m.seals.map((s) => ({ t: s.tick, label: m.scored && m.scored.n === s.n ? '计分快照' : '' })),
      { t: m.expiry, label: `揭晓 · 第 ${m.expiry} 天`, color: BLUE },
    ];
    return lineChart({ W, H, R: narrow() ? 96 : 124, x0: m.hist[0].t, x1: Math.max(m.expiry, m.hist.at(-1).t), series: binSeries(m.bins, m.hist, top), notes: newsNotes(m, m.hist, notes), vlines, aria: `${m.title}四档概率走势` });
  }
  function settledChart(a) {
    const vlines = [
      ...(a.scoredSeal ? [{ t: a.scoredSeal.tick, label: '计分快照', color: BLUE, dash: '1 0' }] : []),
      { t: a.settleTick, label: '揭晓', color: INK },
    ];
    const n = narrow();
    return lineChart({ W: n ? 420 : 720, H: n ? 280 : 300, R: n ? 96 : 124, x0: a.hist[0].t, x1: a.settleTick, series: binSeries(a.bins, a.hist, a.outcome), notes: newsNotes(a, a.hist, n ? 1 : 2), vlines, aria: `${a.title}四档概率走势` });
  }
  function orgChart(o) {
    const pts = o.navHist.map((h) => [h.t, h.v]);
    const vals = pts.map((p) => p[1]).concat(o.initial);
    const lo = Math.min(...vals) * 0.92;
    const hi = Math.max(...vals) * 1.06;
    const step = (hi - lo) / 4;
    const notes = world.events
      .filter((e) => e.org === o.id && (e.type === 'DELEVER' || e.type === 'LIQUIDATE'))
      .slice(0, 3)
      .map((e) => {
        const h = o.navHist.find((x) => x.t >= e.tick) || o.navHist.at(-1);
        return { t: h.t, v: h.v, title: `第 ${e.tick} 天 · ${e.type === 'LIQUIDATE' ? '清盘' : '风控强平'}`, text: '' };
      });
    return lineChart({
      W: narrow() ? 420 : 720, H: 280, R: 40, x0: pts[0][0], x1: pts.at(-1)[0], yMin: lo, yMax: hi,
      yTicks: [0, 1, 2, 3, 4].map((k) => lo + k * step), yFmt: (v) => fmtK(v),
      series: [{ points: pts, color: INK, width: 2 }], hlines: [{ v: o.initial, label: `初始资本 ${fmtK(o.initial)} U` }], notes,
      aria: `${o.name}净值走势`,
    });
  }

  // ── shell ────────────────────────────────────────────────────────────────

  el.innerHTML = `
    <div class="ar-wrap">
      <header class="ar-mast">
        <div class="ar-mast__l">
          <button type="button" class="ar-home" data-act="home">← LokaWorld</button>
          <i class="ar-flag"></i>
          <span class="ar-proto">原型 · 模拟数据</span>
        </div>
        <div class="ar-title">商学院<small>THE AI SOCIETY LEDGER</small></div>
        <div class="ar-mast__r" data-slot="dateline"></div>
      </header>
      <nav class="ar-nav" data-slot="nav" aria-label="栏目"></nav>
      <main class="ar-body" data-slot="body"></main>
    </div>
    <div class="ar-toast" data-slot="toast" role="status" aria-live="polite"></div>`;
  const slot = (name) => el.querySelector(`[data-slot="${name}"]`);
  const fill = (name, html) => { const s = slot(name); if (s) s.innerHTML = html; };
  const body = slot('body');

  let toastTimer = null;
  function toast(msg) {
    const t = slot('toast');
    t.textContent = msg;
    t.classList.add('is-on');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove('is-on'), 2600);
  }

  function renderChrome() {
    fill('dateline', `
      <div><b>第 ${world.tick} 天</b> · GENESIS-01</div>
      <div>${world.markets.length} 个盘口交易中 · ${alive().length} 家组织在场</div>
      <div class="ar-speed">${SPEEDS.map((s) => `<button type="button" class="${ui.speed === s.k ? 'is-on' : ''}" data-act="speed" data-k="${s.k}">${s.label}</button>`).join('')}</div>`);
    fill('nav', VIEWS.map((v) => `<button type="button" class="${ui.view === v.key ? 'is-on' : ''}" data-act="view" data-view="${v.key}"${ui.view === v.key ? ' aria-current="page"' : ''}>${v.label}</button>`).join(''));
  }

  // ── 要闻: front page ─────────────────────────────────────────────────────

  const WORLD_HTML = `
    <div class="ar-front">
      <article>
        <div class="ar-lead" data-slot="lead"><div class="ar-kicker" data-slot="kicker"></div><h1 class="ar-h1" data-slot="h1"></h1><p class="ar-stand" data-slot="stand"></p></div>
        <div class="ar-byline" data-slot="byline"></div>
        <figure class="ar-fig" data-slot="fig"></figure>
      </article>
      <aside>
        <div class="ar-sec">现在进行<small data-slot="nowday"></small></div>
        <section class="ar-stage" data-slot="stage">
          <div class="ar-stage__meta" data-slot="smeta"></div>
          <div class="ar-stage__who" data-slot="who"></div>
          <div class="ar-talk" data-slot="talk"></div>
          <div data-slot="extra"></div>
          <div class="ar-stamp" data-slot="stamp"></div>
        </section>
        <ol class="ar-wire" data-slot="wire"></ol>
      </aside>
    </div>
    <section class="ar-row">
      <div class="ar-sec">盘口<small>价格 = AI 社会眼中的概率 · 你也可以给出自己的预测，揭晓后比谁更准</small></div>
      <div class="ar-markets" data-slot="markets"></div>
    </section>
    <section class="ar-row ar-two">
      <div><div class="ar-sec">战况<small>按净值排序 · U 为虚拟资本 · 点击查看组织</small></div><div class="ar-table-wrap"><table class="ar-table"><thead><tr><th>组织</th><th class="n">净值 U</th><th class="n">7 天</th><th class="n">累计</th></tr></thead><tbody data-slot="board"></tbody></table></div></div>
      <div><div class="ar-sec">结算档案<small>只增不删</small></div><ol class="ar-arc" data-slot="arc"></ol></div>
    </section>`;

  // the live stage — the only box on the page
  let stageMo = null;
  let holdUntil = -1;
  function pickMoment(fresh) {
    const big = [...fresh].reverse().find((e) => ['LIQUIDATE', 'SETTLE', 'SPAWN'].includes(e.type));
    if (big) return { kind: 'event', e: big };
    if (world.tick < holdUntil) return null;
    let best = null;
    for (const o of world.orgs) {
      if (o.status !== 'active') continue;
      for (const d of o.decisions) { if (d.t !== world.tick) break; if (!best || d.stake > best.d.stake) best = { o, d }; }
    }
    return best ? { kind: 'decision', ...best } : null;
  }
  function latestDecision() {
    let best = null;
    for (const o of alive()) for (const d of o.decisions.slice(0, 3)) if (!best || d.t > best.d.t || (d.t === best.d.t && d.stake > best.d.stake)) best = { o, d };
    return best ? { kind: 'decision', ...best } : null;
  }
  function showMoment(mo) {
    const stage = slot('stage');
    if (!stage || !mo) return;
    const talk = slot('talk');
    const stamp = slot('stamp');
    stage.classList.remove('is-verify');
    talk.classList.remove('is-in');
    stamp.classList.remove('is-in');
    fill('extra', '');
    let lines = [];
    let mark = '';
    let color = '#F2F2F3';
    if (mo.kind === 'decision') {
      const { o, d } = mo;
      fill('smeta', `<button type="button" class="ar-link" data-act="market" data-id="${d.market}">${d.market} · ${esc(d.short)}</button><span>第 ${d.t} 天</span>`);
      fill('who', `${emblem(o, 40, true)}<div><button type="button" class="ar-link ar-link--name" data-act="org" data-id="${o.id}">${esc(o.name)}</button><small>${esc(o.typeLabel)} · ${esc(o.persona)}</small></div>`);
      lines = [
        ['分析员', `${d.reason || ''}「${d.bin}」的概率我给 ${pct(d.analystP)}，市场只给 ${pct(d.price)}。`],
        ['Trader', `按凯利公式投入净值的 ${pct(d.f, 1)}，也就是 ${int(d.stake)} U 虚拟资本。`],
        ['编排员', d.verdict === 'pass' ? `仓位在规则之内，放行。价格随之从 ${pct(d.price)} 升到 ${pct(d.priceAfter)}。` : `不行：${d.rule}。`],
      ];
      mark = d.verdict === 'pass' ? '放行' : '拦截';
      color = d.verdict === 'pass' ? '#6EE7A0' : '#FF8A7A';
      holdUntil = world.tick + 2;
    } else {
      const e = mo.e;
      const o = e.org && orgById(e.org);
      const a = e.type === 'SETTLE' ? world.archive.find((x) => x.id === e.market) : null;
      if (a) stage.classList.add('is-verify');
      fill('smeta', `<span>${a ? `${a.id} · ${esc(a.short)} · 揭晓` : e.type === 'LIQUIDATE' ? '清盘' : '新组织入场'}</span><span>第 ${e.tick} 天</span>`);
      fill('who', o
        ? `${emblem(o, 40, true)}<div><button type="button" class="ar-link ar-link--name" data-act="org" data-id="${o.id}">${esc(o.name)}</button><small>${esc(o.typeLabel)}</small></div>`
        : `<div><button type="button" class="ar-link ar-link--name" data-act="market" data-id="${a ? a.id : ''}">${esc(a ? a.title : e.title)}</button></div>`);
      const hd = toHeadline(e);
      lines = [[a ? '结果' : e.type === 'LIQUIDATE' ? '清盘' : '入场', hd.h], ['详情', hd.d]];
      if (a && a.scoredSeal) fill('extra', `<div class="ar-hash">计分快照：第 ${a.scoredSeal.n} 号封存 · #${a.scoredSeal.hash}</div>`);
      mark = a ? (a.hit ? '命中' : '未中') : e.type === 'LIQUIDATE' ? '清盘' : '';
      color = e.type === 'LIQUIDATE' ? '#FF8A7A' : '#FFFFFF';
      holdUntil = world.tick + 3;
    }
    talk.innerHTML = lines.map(([who, text], i) => `<div style="transition-delay:${i * 0.55}s"><em>${esc(who)}</em><p>${esc(text)}</p></div>`).join('');
    stamp.textContent = mark;
    stamp.style.color = color;
    stamp.style.display = mark ? '' : 'none';
    requestAnimationFrame(() => requestAnimationFrame(() => { talk.classList.add('is-in'); stamp.classList.add('is-in'); }));
  }

  function updateWorld() {
    fill('nowday', `第 ${world.tick} 天`);
    const hl = headline.e ? toHeadline(headline.e) : { h: '', d: '' };
    const h1 = slot('h1');
    if (h1 && h1.textContent !== hl.h) {
      const lead = slot('lead');
      lead.classList.add('is-swap');
      setTimeout(() => {
        if (!slot('h1')) return;
        fill('kicker', headline.e ? esc(KICKER[headline.e.type] || '要闻') : '');
        slot('h1').textContent = hl.h;
        slot('stand').textContent = hl.d;
        fill('byline', headline.e ? `商学院编辑部 · 根据第 ${headline.e.tick} 天的盘面整理` : '');
        lead.classList.remove('is-swap');
      }, 300);
    }
    const f = [...world.markets].sort((a, b) => a.expiry - b.expiry)[0];
    if (f) {
      fill('fig', `<div class="ar-fig__t"><button type="button" class="ar-link" data-act="market" data-id="${f.id}">${esc(f.title)}</button>：四档概率走势</div>
        <div class="ar-fig__s">${esc(sayMarket(f))} 单位：%</div>
        ${marketChart(f)}
        <div class="ar-fig__src">来源：商学院内部市场（模拟）。价格每 5 天封存上链一次。</div>`);
    }

    const wire = world.events.filter((e) => ['NEWS', 'KOL', 'REPORT', 'SEAL', 'DELEVER', 'BLOCK'].includes(e.type)).slice(0, 6);
    const w = slot('wire');
    const key = wire.map((e) => e.id).join();
    if (w && w.dataset.key !== key) {
      w.dataset.key = key;
      w.innerHTML = wire.map((e) => `<li><time>${e.tick}</time><span><b>${TAG[e.type] || ''}</b>${esc(e.title)}</span></li>`).join('');
    }

    fill('markets', world.markets.map((m) => {
      const top = argmax(m.prices);
      return `<div class="ar-mk">
        <div class="ar-mk__meta">${m.id} · ${m.expiry - world.tick} 天后揭晓${m.asked ? ' · 出题方提交' : ''}</div>
        <button type="button" class="ar-mk__q" data-act="market" data-id="${m.id}">${esc(m.title)}</button>
        <div class="ar-mk__say">${esc(sayMarket(m))}</div>
        <div class="ar-mk__big">${Math.round(m.prices[top] * 100)}%<small>${esc(m.bins[top])}</small></div>
        <div class="ar-bins">${binRows(m)}</div>
        ${ui.forecasts[m.id]
          ? `<div class="ar-mk__mine">你的预测：「${esc(m.bins[argmax(ui.forecasts[m.id].p)])}」${pct(ui.forecasts[m.id].p[argmax(ui.forecasts[m.id].p)])}</div>`
          : `<button type="button" class="ar-mk__cta" data-act="market" data-id="${m.id}">给出你的预测 →</button>`}
      </div>`;
    }).join(''));

    fill('board', [...alive().slice(0, 9), ...deadRecent(2)].map(boardRow).join(''));
    fill('arc', world.archive.slice(0, 6).map((a) => `
      <li><button type="button" class="ar-link" data-act="market" data-id="${a.id}">${esc(a.title)}</button>
        <span>${a.id} · 落档「${esc(a.bins[a.outcome])}」 · Brier ${a.brier.toFixed(2)}（共识 ${a.consensus.toFixed(2)}）</span>
        <em style="color:${a.hit ? UP : DOWN}">${a.hit ? '命中' : `未中 · ${a.attribution.layer}`}</em></li>`).join(''));
  }

  function binRows(m) {
    const top = argmax(m.prices);
    return m.bins.map((b, i) => `
      <div class="ar-bin${i === top ? ' is-lead' : ''}">
        <span>${esc(b)}</span>
        <i><s style="width:${(m.prices[i] * 100).toFixed(1)}%;background:${BIN_COLOR[i]}"></s></i>
        <b>${pct(m.prices[i])}</b>
      </div>`).join('');
  }

  function boardRow(o) {
    const dead = o.status !== 'active';
    const v = navOf(o);
    const c = change(o.navHist, 7);
    const total = v / o.initial - 1;
    return `<tr class="is-link${dead ? ' is-dead' : ''}" data-act="org" data-id="${o.id}">
      <td><div class="ar-org">${emblem(o)}<div><b>${esc(o.name)}</b><small>${esc(o.typeLabel)}${dead ? ` · 第 ${o.diedTick} 天清盘` : ''}</small></div></div></td>
      <td class="n">${int(v)}</td>
      <td class="n" style="color:${dead ? '' : tone(c)}">${dead ? '—' : signed(c)}</td>
      <td class="n" style="color:${tone(total)}">${signed(total)}</td></tr>`;
  }

  // ── 盘口 ─────────────────────────────────────────────────────────────────

  function marketTabs() {
    return `<span>交易中</span>${world.markets.map((m) => `<button type="button" class="${m.id === ui.marketId ? 'is-on' : ''}" data-act="market" data-id="${m.id}">${esc(m.short)}</button>`).join('')}
      <span>已揭晓</span>${world.archive.slice(0, 5).map((a) => `<button type="button" class="${a.id === ui.marketId ? 'is-on' : ''}" data-act="market" data-id="${a.id}">${esc(a.short)} <em style="color:${a.hit ? UP : DOWN}">${a.hit ? '中' : '未中'}</em></button>`).join('')}`;
  }

  // An open market is laid out once; a tick refreshes only its live parts, so
  // the reader's forecast sliders are never re-rendered under the cursor.
  let marketKey = '';
  function renderMarket() {
    if (!ui.marketId || !findMarket(ui.marketId)) ui.marketId = world.markets[0]?.id;
    const found = findMarket(ui.marketId);
    if (!found) { body.innerHTML = '<p class="ar-muted">暂无盘口。</p>'; marketKey = ''; return; }
    const key = `${found.kind}:${ui.marketId}`;
    if (key !== marketKey || !body.querySelector('[data-mk-root]')) {
      marketKey = key;
      body.innerHTML = `<div class="ar-tabs" data-slot="mtabs"></div>${found.kind === 'open' ? openMarketShell(found.m) : settledHtml(found.a)}`;
      if (found.kind === 'open') renderForecast(found.m, true);
    }
    fill('mtabs', marketTabs());
    if (found.kind === 'open') updateOpenMarket(found.m);
  }

  function openMarketShell(m) {
    return `
      <div class="ar-detail" data-mk-root>
        <article>
          <div class="ar-kicker" data-slot="mkicker"></div>
          <h1 class="ar-h1 ar-h1--md">${esc(m.title)}</h1>
          <p class="ar-stand" data-slot="mstand"></p>
          <dl class="ar-spec">
            <div><dt>数据源</dt><dd>${esc(m.source)}</dd></div>
            <div><dt>取数规则</dt><dd>${esc(m.rule)}</dd></div>
            <div><dt>开盘 / 揭晓</dt><dd>第 ${m.openTick} 天 / 第 ${m.expiry} 天</dd></div>
            <div><dt>计分快照</dt><dd data-slot="mscored"></dd></div>
          </dl>
          <figure class="ar-fig">
            <div class="ar-fig__t">四档概率走势</div>
            <div class="ar-fig__s">虚线为每次封存，蓝线为揭晓日。单位：%</div>
            <div data-slot="mfig"></div>
            <div class="ar-fig__src">来源：商学院内部市场（模拟）。“人类市场”一栏为示意数据。</div>
          </figure>
          <div class="ar-sec">从仓位到概率<small>一群 AI 的持仓，怎样变成四档概率</small></div>
          <div data-slot="mflow"></div>
          <div class="ar-sec ar-sec--gap">谁持有什么<small>各组织的持仓市值 · U 为虚拟资本</small></div>
          <div class="ar-table-wrap"><table class="ar-table">
            <thead><tr><th>组织</th>${m.bins.map((b) => `<th class="n">${esc(b)}</th>`).join('')}<th class="n">合计</th></tr></thead>
            <tbody data-slot="mholders"></tbody>
          </table></div>
        </article>
        <aside>
          <div class="ar-sec">你的预测<small>和 AI 社会用同一把尺子比准确度</small></div>
          <div data-slot="mforecast"></div>
          <div class="ar-sec ar-sec--gap">人类市场对比<small>示意</small></div>
          <table class="ar-table ar-table--tight"><thead><tr><th>分档</th><th class="n">AI 社会</th><th class="n">人类市场</th></tr></thead><tbody data-slot="mhuman"></tbody></table>
          <div class="ar-sec ar-sec--gap">封存记录<small>每 5 天一次 · 对外只公开哈希</small></div>
          <ol class="ar-seals" data-slot="mseals"></ol>
        </aside>
      </div>`;
  }

  // 原方案 5.3 "把一群 AI 的仓位，变成一棵可封存的概率树", made visible:
  // net holdings → LMSR → four probabilities, and a waterfall of who moved the
  // leading bin (every price change comes from a trade, so it adds up exactly).
  function flowHtml(m) {
    const b = world.b;
    const ex = m.q.map((q) => Math.exp(q / b));
    const sum = ex.reduce((s, x) => s + x, 0);
    const top = argmax(m.prices);
    const rows = m.bins.map((bin, i) => `<tr class="${i === top ? 'is-lead' : ''}"><td>${esc(bin)}</td><td class="n">${int(m.q[i])}</td><td class="n">${(m.q[i] / b).toFixed(3)}</td><td class="n">${ex[i].toFixed(3)}</td><td class="n"><b>${pct(ex[i] / sum, 1)}</b></td></tr>`).join('');
    const contrib = Object.entries(m.impact)
      .map(([id, v]) => ({ o: orgById(id), d: v[top] }))
      .filter((x) => x.o && Math.abs(x.d) > 0.0005)
      .sort((a, c) => Math.abs(c.d) - Math.abs(a.d));
    const shown = contrib.slice(0, 6);
    const rest = contrib.slice(6).reduce((s, x) => s + x.d, 0);
    const steps = [...shown.map((x) => ({ label: x.o.name, d: x.d })), ...(Math.abs(rest) > 0.0005 ? [{ label: `其他 ${contrib.length - 6} 家`, d: rest }] : [])];
    return `
      <div class="ar-flow">
        <div>
          <p class="ar-flow__f">p<sub>i</sub> = e<sup>q<sub>i</sub>/b</sup> ÷ Σ e<sup>q<sub>j</sub>/b</sup>　·　b = ${int(b)}</p>
          <p class="ar-muted">q 是每一档被买走的净份数（所有组织加总，买入为正、卖出为负），b 是做市商的流动性参数：b 越大，同样的买单推动价格越少。</p>
          <table class="ar-table ar-table--tight">
            <thead><tr><th>分档</th><th class="n">净持仓 q</th><th class="n">q ÷ b</th><th class="n">e^(q÷b)</th><th class="n">概率</th></tr></thead>
            <tbody>${rows}</tbody>
          </table>
        </div>
        <div>
          <div class="ar-fig__t">「${esc(m.bins[top])}」从 25% 到 ${pct(m.prices[top], 1)}：是谁推动的</div>
          <div class="ar-fig__s">每家组织所有交易对这一档价格的累计影响，单位：百分点。加起来正好等于当前价格。</div>
          ${waterfall(steps, m.prices[top])}
        </div>
      </div>`;
  }

  function waterfall(steps, end) {
    const W = 460; const rowH = 26; const L = 118; const R = 70;
    const rows = [{ label: '开盘', a: 0, z: 0.25, kind: 'base' }];
    let run = 0.25;
    for (const s of steps) { rows.push({ label: s.label, a: run, z: run + s.d, d: s.d, kind: s.d >= 0 ? 'up' : 'down' }); run += s.d; }
    rows.push({ label: '现在', a: 0, z: end, kind: 'base' });
    const hi = Math.max(...rows.map((r) => Math.max(r.a, r.z)), 0.3);
    const X = (v) => L + (v / hi) * (W - L - R);
    const H = rows.length * rowH + 20;
    const body2 = rows.map((r, i) => {
      const y = 8 + i * rowH;
      const x0 = X(Math.min(r.a, r.z)); const x1 = X(Math.max(r.a, r.z));
      const fillC = r.kind === 'base' ? INK : r.kind === 'up' ? BLUE : '#C9C7C0';
      const val = r.kind === 'base' ? pct(r.z, 1) : `${r.d >= 0 ? '+' : ''}${(r.d * 100).toFixed(1)} 点`;
      return `<text x="${L - 8}" y="${y + 13}" text-anchor="end" font-size="12" fill="${INK}" font-family="IBM Plex Sans, PingFang SC, sans-serif">${esc(r.label)}</text>
        <rect x="${x0}" y="${y + 3}" width="${Math.max(1.5, x1 - x0)}" height="${rowH - 10}" fill="${fillC}"/>
        ${i < rows.length - 1 ? `<line x1="${X(r.z)}" x2="${X(r.z)}" y1="${y + rowH - 7}" y2="${y + rowH + 3}" stroke="#B5B2AA" stroke-width="0.8"/>` : ''}
        <text x="${x1 + 6}" y="${y + 13}" font-size="11.5" font-family="IBM Plex Mono, monospace" fill="${r.kind === 'down' ? '#6B6B72' : INK}">${val}</text>`;
    }).join('');
    return `<svg class="ar-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="价格来源的瀑布图">${body2}</svg>`;
  }

  function updateOpenMarket(m) {
    fill('mkicker', `${m.id} · 交易中 · ${m.expiry - world.tick} 天后揭晓${m.asked ? ' · 出题方提交' : ''}`);
    const stand = slot('mstand');
    if (stand) stand.textContent = sayMarket(m);
    fill('mscored', m.scored ? `第 ${m.scored.n} 号封存（第 ${m.scored.tick} 天）` : '开盘后第 2 次封存');
    fill('mfig', marketChart(m, { H: 320, notes: 3 }));
    fill('mflow', flowHtml(m));
    const holders = world.orgs
      .map((o) => ({ o, P: o.positions[m.id] }))
      .filter((x) => x.P && x.P.some((s) => s > 1))
      .map((x) => ({ ...x, value: x.P.reduce((s, sh, i) => s + Math.max(0, sh) * m.prices[i], 0) }))
      .sort((a, b) => b.value - a.value);
    fill('mholders', holders.slice(0, 12).map(({ o, P, value }) => `<tr class="is-link" data-act="org" data-id="${o.id}">
      <td><div class="ar-org">${emblem(o, 28)}<b>${esc(o.name)}</b></div></td>
      ${P.map((s, i) => `<td class="n">${s > 1 ? fmtK(s * m.prices[i]) : '—'}</td>`).join('')}
      <td class="n"><b>${fmtK(value)}</b></td></tr>`).join('') || '<tr><td colspan="6" class="ar-muted">暂无持仓</td></tr>');
    fill('mhuman', m.bins.map((b, i) => `<tr><td>${esc(b)}</td><td class="n">${pct(m.prices[i])}</td><td class="n">${pct(m.human[i])}</td></tr>`).join(''));
    fill('mseals', m.seals.slice().reverse().map((s) => `
      <li><div><b>第 ${s.n} 号</b><span>第 ${s.tick} 天${m.scored && m.scored.n === s.n ? ' · 计分快照' : ''}</span></div>
        <div class="ar-seals__p">${m.bins.map((b, i) => `<span><i style="background:${BIN_COLOR[i]}"></i>${pct(s.p[i])}</span>`).join('')}</div>
        <code>#${s.hash}</code>
        <div class="ar-seals__acts"><button type="button" class="ar-link" data-act="verify" data-k="${s.n}">复算哈希</button><button type="button" class="ar-link" data-act="seal-open" data-k="${s.n}">查看信封与六步验证 →</button></div>
        ${ui.verify && ui.verify.n === s.n ? `<span class="ar-verify" style="color:${ui.verify.ok ? UP : DOWN}">${ui.verify.ok ? '一致：内容未被改动' : '不一致'}</span>` : ''}
      </li>`).join('') || '<li class="ar-muted">首次封存还没到。</li>');
    if (ui.forecasts[m.id]) renderForecast(m);
  }

  // The reader's own forecast: four weights, normalised to 100%, locked on
  // submit, scored with the same Brier rule as the AI society when it settles.
  const norm = (raw) => { const s = raw.reduce((a, b) => a + b, 0); return raw.map((r) => (s ? r / s : 0.25)); };
  function renderForecast(m, fresh = false) {
    const fc = ui.forecasts[m.id];
    if (fc) {
      fill('mforecast', `
        <p class="ar-fc__done">第 ${fc.t} 天提交，已锁定。揭晓时按 Brier 分和 AI 社会比较，分数越低越准。</p>
        <table class="ar-table ar-table--tight"><thead><tr><th>分档</th><th class="n">你</th><th class="n">AI（提交时）</th><th class="n">AI（现在）</th></tr></thead>
          <tbody>${m.bins.map((b, i) => `<tr><td>${esc(b)}</td><td class="n"><b>${pct(fc.p[i])}</b></td><td class="n">${pct(fc.aiAtSubmit[i])}</td><td class="n">${pct(m.prices[i])}</td></tr>`).join('')}</tbody></table>`);
      return;
    }
    if (!fresh && slot('mforecast')?.querySelector('[data-fc]')) return;
    if (!ui.draft || ui.draft.market !== m.id) ui.draft = { market: m.id, raw: [25, 25, 25, 25] };
    const p = norm(ui.draft.raw);
    fill('mforecast', `
      <div class="ar-fc">${m.bins.map((b, i) => `
        <label class="ar-fc__row"><span>${esc(b)}</span>
          <input type="range" min="0" max="100" step="1" value="${ui.draft.raw[i]}" data-fc="${i}" aria-label="${esc(b)}的权重">
          <b data-fcp="${i}">${pct(p[i])}</b></label>`).join('')}</div>
      <p class="ar-muted">拖动滑块分配权重，四档会自动按比例凑成 100%。</p>
      <div class="ar-fc__actions">
        <button type="button" class="ar-link" data-act="fc-copy">填入 AI 社会现在的判断</button>
        <button type="button" class="ar-link" data-act="fc-reset">重置</button>
        <button type="button" class="ar-btn" data-act="fc-submit">提交预测</button>
      </div>`);
  }

  function settledHtml(a) {
    const fc = ui.forecasts[a.id];
    const check = (ok, text) => `<li style="color:${ok ? UP : DOWN}"><b>${ok ? '✓' : '✗'}</b>${text}</li>`;
    const hd = toHeadline({ type: 'SETTLE', market: a.id, title: '', body: '' });
    return `
      <div class="ar-detail" data-mk-root>
        <article>
          <div class="ar-kicker">${a.id} · 已揭晓 · 第 ${a.settleTick} 天</div>
          <h1 class="ar-h1 ar-h1--md">${esc(hd.h)}</h1>
          <p class="ar-stand">${esc(hd.d)}</p>
          <figure class="ar-fig">
            <div class="ar-fig__t">${esc(a.title)}：四档概率走势</div>
            <div class="ar-fig__s">蓝线为计分快照，黑线为揭晓日。单位：%</div>
            ${settledChart(a)}
          </figure>
        </article>
        <aside>
          <div class="ar-sec">结算<small>Brier 分越低越好</small></div>
          <div class="ar-score">
            <div><span>AI 社会</span><b style="color:${BLUE}">${a.brier.toFixed(3)}</b></div>
            <div><span>天真基线</span><b>${a.naive.toFixed(3)}</b></div>
            <div><span>市场共识（示意）</span><b>${a.consensus.toFixed(3)}</b></div>
          </div>
          <ul class="ar-checks">
            ${check(a.checks.topBin, '实际落档获得的概率为四档最高')}
            ${check(a.checks.heaviestBet, 'AI 组织持仓最重的分档即实际落档')}
            ${check(a.checks.beatsConsensus, 'Brier 分优于市场共识')}
          </ul>
          ${a.attribution ? `<div class="ar-attrib"><b>归因 · ${a.attribution.layer}层</b><p>${esc(a.attribution.text)}</p></div>` : ''}
          ${fc && fc.you != null ? `
            <div class="ar-sec ar-sec--gap">你的预测</div>
            <div class="ar-score ar-score--2">
              <div><span>你</span><b>${fc.you.toFixed(3)}</b></div>
              <div><span>AI 社会</span><b>${a.brier.toFixed(3)}</b></div>
            </div>
            <p class="ar-fc__done">${fc.you < a.brier ? '这一题你比 AI 社会更准。' : '这一题 AI 社会比你更准。'}你给落档「${esc(a.bins[a.outcome])}」的概率是 ${pct(fc.p[a.outcome])}。</p>` : ''}
          <div class="ar-sec ar-sec--gap">计分快照</div>
          ${a.scoredSeal ? `<div class="ar-seals__p">${a.bins.map((b, i) => `<span><i style="background:${BIN_COLOR[i]}"></i>${esc(b)} ${pct(a.judged[i])}</span>`).join('')}</div><code class="ar-code">第 ${a.scoredSeal.n} 号封存 · #${a.scoredSeal.hash}</code>` : '<p class="ar-muted">无</p>'}
        </aside>
      </div>`;
  }

  // The orchestrator's hard checks for one organisation: trigger, action,
  // whether it is active this period, and how often it fired.
  function checkRows(o) {
    const r = world.rules;
    const dead = o.status !== 'active';
    const trig = {
      exposure_cap: `单个盘口敞口将超过净值的 ${pct(r.maxMarketExposure)}`,
      risk_forced_deleverage: `已实现波动率超过风险线（本期以回撤超过 ${pct(r.maxDrawdown)} 衡量）`,
      liquidation_line: `净值跌破本金的 ${pct(r.liquidationLine)}`,
    };
    const fired = {
      exposure_cap: `${o.blocks} 次`,
      risk_forced_deleverage: `${o.delevers} 次`,
      liquidation_line: dead ? `第 ${o.diedTick} 天` : '0 次',
      fingerprint_present: `${world.seals.length} 次封存，全部通过`,
      two_baselines: `${world.archive.length} 次结算，全部通过`,
      assumption_changed: '0 次',
    };
    return ONTOLOGY.checks.map((c) => `<tr class="${c.enabled ? '' : 'is-off'}">
      <td><b>${esc(c.name)}</b><small><code>${c.id}</code></small></td>
      <td>${esc(trig[c.id] || c.trigger)}</td>
      <td>${esc(c.action)}</td>
      <td>${c.enabled ? '<span class="ar-on">生效中</span>' : `<span class="ar-off">本期未启用</span><small>${esc(c.why || '')}</small>`}</td>
      <td class="n">${c.enabled ? esc(fired[c.id] || '—') : '—'}</td></tr>`);
  }

  // ── 组织 ─────────────────────────────────────────────────────────────────

  function renderOrg() {
    const list = [...alive(), ...world.orgs.filter((o) => o.status !== 'active').sort((a, b) => b.diedTick - a.diedTick)];
    if (!ui.orgId || !orgById(ui.orgId)) ui.orgId = list[0].id;
    const o = orgById(ui.orgId);
    const dead = o.status !== 'active';
    const v = navOf(o);
    const d0 = o.decisions[0];
    const rows = Object.entries(o.positions)
      .map(([mid, P]) => ({ m: world.markets.find((x) => x.id === mid), P }))
      .filter((x) => x.m)
      .flatMap(({ m, P }) => P.map((s, i) => ({ m, i, s, value: s * m.prices[i] })).filter((r) => r.s > 1))
      .sort((a, b) => b.value - a.value);
    body.innerHTML = `
      <div class="ar-tabs">${list.map((x) => `<button type="button" class="${x.id === o.id ? 'is-on' : ''}${x.status !== 'active' ? ' is-dead' : ''}" data-act="org" data-id="${x.id}">${esc(x.name)}</button>`).join('')}</div>
      <div class="ar-detail">
        <article>
          <div class="ar-orghead">
            ${emblem(o, 72)}
            <div>
              <div class="ar-kicker">${o.id} · ${esc(o.typeLabel)} · ${dead ? `第 ${o.diedTick} 天清盘` : `第 ${o.bornTick} 天入场`}</div>
              <h1 class="ar-h1 ar-h1--md">${esc(o.name)}</h1>
              <p class="ar-stand">${esc(o.persona)}${o.lineage ? `。继承自${esc(o.lineage)}，参数经过变异` : ''}。</p>
            </div>
          </div>
          ${dead ? `<div class="ar-obit"><b>讣告</b><p>${esc(o.obituary)}</p></div>` : ''}
          <div class="ar-kpis">
            <div><span>净值</span><b>${int(v)} U</b></div>
            <div><span>累计</span><b style="color:${tone(v / o.initial - 1)}">${signed(v / o.initial - 1)}</b></div>
            <div><span>最大回撤</span><b style="color:${DOWN}">-${pct(maxDrawdown(o.navHist), 1)}</b></div>
            <div><span>存活</span><b>${(dead ? o.diedTick : world.tick) - o.bornTick} 天</b></div>
            <div><span>被拦截 / 强平</span><b>${o.blocks} / ${o.delevers}</b></div>
          </div>
          <figure class="ar-fig">
            <div class="ar-fig__t">净值走势</div>
            <div class="ar-fig__s">标注为风控强平与清盘的时刻。单位：U</div>
            ${orgChart(o)}
          </figure>
          <div class="ar-sec">三个岗位</div>
          <div class="ar-roles">
            <div><b>分析员</b><span>出判断 · 由模型扮演</span><p>${d0 ? `最近：${esc(d0.short)}「${esc(d0.bin)}」给出 ${pct(d0.analystP)}，市价 ${pct(d0.price)}。` : '暂无判断。'}</p></div>
            <div><b>Trader</b><span>定仓位 · 凯利公式 × ${o.params.kfrac}，任何人可复算</span><p>${d0 ? `f = (${pct(d0.analystP)} − ${pct(d0.price)}) ÷ (1 − ${pct(d0.price)}) × ${o.params.kfrac} = ${pct(d0.f, 1)}` : '—'}</p></div>
            <div><b>编排员</b><span>执行 ontology 硬规则，不用模型</span><p>单盘口 ≤ ${pct(world.rules.maxMarketExposure)} 净值；回撤 > ${pct(world.rules.maxDrawdown)} 仓位减半；净值 < ${pct(world.rules.liquidationLine)} 本金清盘。</p></div>
          </div>
          <div class="ar-sec">编排员的硬检查<small>这些“必须”“不得”不是纪律，是机器执行的检查</small></div>
          <div class="ar-table-wrap"><table class="ar-table ar-checks-t">
            <thead><tr><th>检查</th><th>触发条件</th><th>处置</th><th>状态</th><th class="n">触发</th></tr></thead>
            <tbody>${checkRows(o).join('')}</tbody>
          </table></div>
          <div class="ar-sec ar-sec--gap">当前持仓<small>现金 ${int(o.cash)} U</small></div>
          <div class="ar-table-wrap"><table class="ar-table">
            <thead><tr><th>盘口</th><th>分档</th><th class="n">份数</th><th class="n">市价</th><th class="n">市值 U</th></tr></thead>
            <tbody>${rows.map((r) => `<tr class="is-link" data-act="market" data-id="${r.m.id}"><td>${esc(r.m.short)}</td><td><i class="ar-dot" style="background:${BIN_COLOR[r.i]}"></i>${esc(r.m.bins[r.i])}</td><td class="n">${fmtK(r.s)}</td><td class="n">${pct(r.m.prices[r.i])}</td><td class="n"><b>${int(r.value)}</b></td></tr>`).join('') || `<tr><td colspan="5" class="ar-muted">${dead ? '已清盘，无持仓' : '空仓'}</td></tr>`}</tbody>
          </table></div>
        </article>
        <aside>
          <div class="ar-sec">决策记录<small>最近 ${Math.min(20, o.decisions.length)} 条</small></div>
          <ol class="ar-log">${o.decisions.slice(0, 20).map((x) => `
            <li>
              <div class="ar-log__h"><button type="button" class="ar-link" data-act="market" data-id="${x.market}">${esc(x.short)}「${esc(x.bin)}」</button><time>第 ${x.t} 天</time></div>
              ${x.reason ? `<p><em>理由</em>${esc(x.reason)}</p>` : ''}
              <p><em>分析员</em>概率 ${pct(x.analystP)}，市价 ${pct(x.price)}</p>
              <p><em>Trader</em>f = ${pct(x.f, 1)}，建仓 ${int(x.stake)} U</p>
              <p><em>编排员</em><span style="color:${x.verdict === 'pass' ? UP : DOWN}">${x.verdict === 'pass' ? `放行，价格 ${pct(x.price)} → ${pct(x.priceAfter)}` : `拦截：${esc(x.rule)}`}</span></p>
            </li>`).join('') || '<li class="ar-muted">暂无决策</li>'}</ol>
        </aside>
      </div>`;
  }

  // ── 结算档案 ─────────────────────────────────────────────────────────────

  function renderArchive() {
    const n = world.archive.length;
    const hits = world.archive.filter((a) => a.hit).length;
    const avg = (k) => (n ? world.archive.reduce((s, a) => s + a[k], 0) / n : 0);
    const mine = world.archive.filter((a) => ui.forecasts[a.id] && ui.forecasts[a.id].you != null);
    const mineAvg = (f) => mine.reduce((s, a) => s + f(a), 0) / Math.max(1, mine.length);
    body.innerHTML = `
      <div class="ar-lead ar-lead--page">
        <div class="ar-kicker">结算档案 · 只增不删</div>
        <h1 class="ar-h1 ar-h1--md">${n} 次揭晓，命中 ${hits} 次</h1>
        <p class="ar-stand">平均 Brier 分：AI 社会 ${avg('brier').toFixed(3)}，市场共识 ${avg('consensus').toFixed(3)}（示意），天真基线 ${avg('naive').toFixed(3)}；对数分 ${avg('log').toFixed(3)}。分数越低越好；命中要同时满足三项标准。</p>
        <button type="button" class="ar-link ar-link--blue" data-act="view" data-view="method">计分方法、校准图与验证 →</button>
        ${mine.length ? `<p class="ar-stand">你参与了 ${mine.length} 题，平均 Brier ${mineAvg((a) => ui.forecasts[a.id].you).toFixed(3)}；同样这些题，AI 社会是 ${mineAvg((a) => a.brier).toFixed(3)}。</p>` : ''}
      </div>
      <div class="ar-table-wrap"><table class="ar-table ar-table--arc">
        <thead><tr><th>盘口</th><th>揭晓</th><th>落档</th><th class="n">计分概率</th><th class="n">Brier</th><th class="n">对数分</th><th class="n">共识 Brier</th><th class="n">你</th><th>结果</th></tr></thead>
        <tbody>${world.archive.map((a) => `<tr class="is-link" data-act="market" data-id="${a.id}">
          <td><b>${esc(a.title)}</b><small>${a.id}</small></td><td>第 ${a.settleTick} 天</td><td>${esc(a.bins[a.outcome])}</td>
          <td class="n">${pct(a.judged[a.outcome])}</td><td class="n">${a.brier.toFixed(3)}</td><td class="n">${a.log.toFixed(3)}</td><td class="n">${a.consensus.toFixed(3)}</td><td class="n">${ui.forecasts[a.id]?.you != null ? ui.forecasts[a.id].you.toFixed(3) : '—'}</td>
          <td style="color:${a.hit ? UP : DOWN}">${a.hit ? '命中' : `未中 · ${a.attribution.layer}层`}</td></tr>`).join('')}</tbody>
      </table></div>`;
  }

  // ── 推演: what-if branch worlds ──────────────────────────────────────────
  //
  // The engine is deterministic, so replaying the main world's seed up to
  // "now" gives an exact copy. Each path reseeds from there; the shock arm and
  // the control arm share seed k (common random numbers), so the difference
  // between them is the shock and not luck. The main world, its seals and its
  // scores are untouched. This is the original plan's "run it hundreds of
  // times a day" (1.1 / 3.2), placed where it belongs: exploring futures.

  const HORIZONS = [10, 15, 20, 30];
  const PATHS = [8, 12, 24];
  const quant = (xs, q) => { const s = [...xs].sort((a, b) => a - b); return s[Math.min(s.length - 1, Math.max(0, Math.round(q * (s.length - 1))))]; };

  // Rule options for the "change the rules" mode (组织压力测试 / 私有分叉).
  const RULE_OPTS = [
    { key: 'maxMarketExposure', label: '单盘口上限', opts: [0.15, 0.3, 0.6], fmt: (v) => `净值的 ${pct(v)}` },
    { key: 'maxDrawdown', label: '回撤减仓线', opts: [0.15, 0.25, 0.4], fmt: (v) => `回撤 ${pct(v)}` },
    { key: 'liquidationLine', label: '清盘线', opts: [0.3, 0.5, 0.7], fmt: (v) => `本金的 ${pct(v)}` },
  ];
  const rulePatch = () => Object.fromEntries(RULE_OPTS.map((r) => [r.key, ui.sim.rules[r.key]]).filter(([k, v]) => v !== world.rules[k]));
  const describePatch = (patch) => RULE_OPTS.filter((r) => r.key in patch).map((r) => `${r.label}从 ${pct(world.rules[r.key])} 改成 ${pct(patch[r.key])}`).join('，');

  async function runSim() {
    if (ui.sim.running) return;
    const rulesMode = ui.sim.mode === 'rules';
    const patch = rulesMode ? rulePatch() : null;
    if (rulesMode && !Object.keys(patch).length) { toast('先改动至少一条规则'); return; }
    const shock = rulesMode ? { key: 'rules', title: `改规则：${describePatch(patch)}` } : SHOCKS.find((s) => s.key === ui.sim.shock);
    const T = world.tick;
    const H = ui.sim.horizon;
    const N = ui.sim.paths;
    const markets = world.markets.map((m) => ({ id: m.id, short: m.short, title: m.title, bins: m.bins, expiry: m.expiry, now: m.prices.slice() }));
    const orgs = alive().map((o) => ({ id: o.id, name: o.name, type: o.type, typeLabel: o.typeLabel, now: world.nav(o), o }));
    const blocksAtT = Object.fromEntries(world.orgs.map((o) => [o.id, o.blocks]));
    Object.assign(ui.sim, { running: true, done: 0, total: N * 2, result: null });
    renderSim();
    const t0 = performance.now();
    const runs = { ctrl: [], shock: [] };
    for (let k = 0; k < N; k++) {
      for (const arm of ['ctrl', 'shock']) {
        const w = replayWorld(T);
        w.reseed(7000 + k);
        if (arm === 'shock') { if (rulesMode) w.setRules(patch); else w.injectShock(shock); }
        const traj = {};
        for (let d = 0; d < H; d++) {
          w.step();
          for (const sm of markets) {
            const m = w.markets.find((x) => x.id === sm.id);
            const a = m ? null : w.archive.find((x) => x.id === sm.id);
            (traj[sm.id] ||= []).push(m ? m.prices.slice() : a ? a.final.slice() : sm.now);
          }
        }
        const navs = {};
        for (const so of orgs) {
          const o = w.orgs.find((x) => x.id === so.id);
          navs[so.id] = { nav: o.status === 'active' ? w.nav(o) : o.navHist.at(-1).v, dead: o.status !== 'active' };
        }
        // system-level outcomes for the rules mode
        const after = (type) => w.events.filter((e) => e.tick > T && e.type === type).length;
        const settled = w.archive.filter((a) => a.settleTick > T);
        let tv = 0; let tvN = 0;
        for (const sm of markets) {
          let prev = sm.now;
          for (const p of traj[sm.id]) { tv += p.reduce((acc, x, i) => acc + Math.abs(x - prev[i]), 0) / 2; tvN++; prev = p; }
        }
        const sys = {
          liq: after('LIQUIDATE'), delever: after('DELEVER'),
          blocks: w.orgs.reduce((acc, o) => acc + o.blocks - (blocksAtT[o.id] || 0), 0),
          vol: tvN ? tv / tvN : 0,
          brier: settled.length ? settled.reduce((acc, a) => acc + a.brier, 0) / settled.length : null,
          fp: w.fingerprint,
        };
        runs[arm].push({ traj, navs, sys });
        ui.sim.done++;
        const bar = slot('simbar');
        if (bar) bar.innerHTML = `正在推演：第 ${ui.sim.done} / ${ui.sim.total} 条路径<i style="width:${(ui.sim.done / ui.sim.total) * 100}%"></i>`;
        await new Promise((r) => setTimeout(r, 0));
      }
    }
    const mean = (arr) => arr.reduce((s, x) => s + x, 0) / arr.length;
    const perMarket = markets.map((sm) => {
      const end = (arm) => runs[arm].map((r) => r.traj[sm.id][H - 1]);
      const ctrl = [0, 1, 2, 3].map((i) => mean(end('ctrl').map((p) => p[i])));
      const hit = [0, 1, 2, 3].map((i) => mean(end('shock').map((p) => p[i])));
      const lo = [0, 1, 2, 3].map((i) => Math.min(...end('shock').map((p) => p[i])));
      const hi = [0, 1, 2, 3].map((i) => Math.max(...end('shock').map((p) => p[i])));
      const delta = hit.map((x, i) => x - ctrl[i]);
      const settlesIn = sm.expiry - T;
      return { ...sm, ctrl, hit, lo, hi, delta, settlesIn };
    });
    let best = null;
    for (const m of perMarket) {
      if (m.settlesIn <= 1) continue;
      m.delta.forEach((d, i) => { if (!best || Math.abs(d) > Math.abs(best.d)) best = { m, i, d }; });
    }
    const fanDays = best ? Math.max(2, Math.min(H, best.m.settlesIn)) : 0;
    const fan = best && ['ctrl', 'shock'].reduce((acc, arm) => {
      acc[arm] = Array.from({ length: fanDays }, (_, d) => {
        const xs = runs[arm].map((r) => r.traj[best.m.id][d][best.i]);
        return { lo: quant(xs, 0.1), mid: quant(xs, 0.5), hi: quant(xs, 0.9) };
      });
      return acc;
    }, {});
    const perOrg = orgs.map((so) => {
      const c = mean(runs.ctrl.map((r) => r.navs[so.id].nav));
      const s = mean(runs.shock.map((r) => r.navs[so.id].nav));
      const deadS = runs.shock.filter((r) => r.navs[so.id].dead).length / N;
      const deadC = runs.ctrl.filter((r) => r.navs[so.id].dead).length / N;
      return { ...so, ctrl: c, hit: s, diff: s / c - 1, deadS, deadC };
    }).sort((a, b) => b.diff - a.diff);
    const sysMean = (arm, k) => { const xs = runs[arm].map((r) => r.sys[k]).filter((x) => x != null); return xs.length ? mean(xs) : null; };
    const sys = rulesMode ? ['liq', 'delever', 'blocks', 'vol', 'brier'].reduce((acc, k) => ({ ...acc, [k]: { ctrl: sysMean('ctrl', k), hit: sysMean('shock', k) } }), {}) : null;
    ui.sim.result = {
      kind: rulesMode ? 'rules' : 'shock', shock, patch, sys,
      fpCtrl: runs.ctrl[0].sys.fp, fpNew: runs.shock[0].sys.fp,
      T, H, N, perMarket, best, fan, perOrg, ms: performance.now() - t0,
    };
    ui.sim.running = false;
    ui.sim.results.push(ui.sim.result);
    const rk = `r:${ui.sim.results.length - 1}`;
    benchOpen(rk, rulesMode ? '改规则推演' : `推演：${shock.title}`);
    ui.ask.msgs.push({ role: 'ai', bench: rk, text: `推演完成：${simConclusion(ui.sim.result).h}。完整结果在右侧工作台。` });
    if (ui.view === 'sim') renderSim();
  }

  function dumbbell(m, best) {
    const W = 360; const rowH = 30; const L = 76; const R = 96; const top = 8;
    const X = (p) => L + p * (W - L - R);
    const rows = m.bins.map((b, i) => {
      const y = top + i * rowH + 12;
      return `<text x="0" y="${y + 4}" font-size="12" fill="#3A3A3D" font-family="IBM Plex Sans, PingFang SC, sans-serif">${esc(b)}</text>
        <line x1="${L}" x2="${W - R}" y1="${y}" y2="${y}" stroke="#E9E7E1"/>
        <line x1="${X(m.lo[i])}" x2="${X(m.hi[i])}" y1="${y}" y2="${y}" stroke="${BLUE}" stroke-opacity="0.35" stroke-width="5" stroke-linecap="round"/>
        <line x1="${X(m.ctrl[i])}" x2="${X(m.hit[i])}" y1="${y}" y2="${y}" stroke="${INK}" stroke-width="1.2"/>
        <circle cx="${X(m.ctrl[i])}" cy="${y}" r="4.5" fill="#FFFFFF" stroke="${INK}" stroke-width="1.2"/>
        <circle cx="${X(m.hit[i])}" cy="${y}" r="4.5" fill="${BLUE}"/>
        <text x="${W}" y="${y + 4}" text-anchor="end" font-size="12" font-weight="${best && best.m.id === m.id && best.i === i ? 700 : 400}" font-family="IBM Plex Mono, monospace" fill="${Math.abs(m.delta[i]) < 0.02 ? '#6B6B72' : INK}">${pct(m.ctrl[i])} → ${pct(m.hit[i])}</text>`;
    }).join('');
    return `<svg class="ar-chart" viewBox="0 0 ${W} ${top + rowH * 4}" role="img" aria-label="${esc(m.title)}：对照组与冲击组">${rows}</svg>`;
  }

  function fanChart(r) {
    const { best, fan } = r;
    const H = fan.ctrl.length;
    const settles = best.m.settlesIn <= r.H;
    const W = 720; const Hh = 260; const L = 40; const R = 150; const T = 20; const B = 28;
    const X = (d) => L + (d / Math.max(1, H - 1)) * (W - L - R);
    const Y = (p) => T + (1 - p) * (Hh - T - B);
    const band = (arr) => `${arr.map((q, d) => `${X(d)},${Y(q.hi)}`).join(' ')} ${[...arr].reverse().map((q, d) => `${X(H - 1 - d)},${Y(q.lo)}`).join(' ')}`;
    const line = (arr) => arr.map((q, d) => `${X(d)},${Y(q.mid)}`).join(' ');
    const grid = [0, 0.25, 0.5, 0.75, 1].map((g, i) => `<line x1="${L}" x2="${W - R}" y1="${Y(g)}" y2="${Y(g)}" stroke="${i === 0 ? INK : '#DEDBD3'}" stroke-width="${i === 0 ? 1 : 0.8}"/><text x="${L - 6}" y="${Y(g) + 4}" text-anchor="end" font-size="11" fill="#6B6B72" font-family="IBM Plex Mono, monospace">${Math.round(g * 100)}</text>`).join('');
    const endC = fan.ctrl.at(-1).mid; const endS = fan.shock.at(-1).mid;
    let yc = Y(endC); let ys = Y(endS);
    if (Math.abs(yc - ys) < 15) { if (yc < ys) ys = yc + 15; else yc = ys + 15; }
    return `<svg class="ar-chart" viewBox="0 0 ${W} ${Hh}" role="img" aria-label="${esc(best.m.title)}「${esc(best.m.bins[best.i])}」的推演区间">
      ${grid}
      <polygon points="${band(fan.ctrl)}" fill="#8A8A90" fill-opacity="0.18"/>
      <polygon points="${band(fan.shock)}" fill="${BLUE}" fill-opacity="0.16"/>
      <polyline points="${line(fan.ctrl)}" fill="none" stroke="#6B6B72" stroke-width="1.6" stroke-dasharray="4 3"/>
      <polyline points="${line(fan.shock)}" fill="none" stroke="${BLUE}" stroke-width="2.4"/>
      <text x="${W - R + 8}" y="${yc + 4}" font-size="12" fill="#6B6B72" font-family="IBM Plex Sans, PingFang SC, sans-serif">对照组中位数 ${pct(endC)}</text>
      <text x="${W - R + 8}" y="${ys + 4}" font-size="12" font-weight="600" fill="${BLUE}" font-family="IBM Plex Sans, PingFang SC, sans-serif">冲击组中位数 ${pct(endS)}</text>
      <text x="${L}" y="${Hh - 9}" font-size="11" fill="#6B6B72" font-family="IBM Plex Mono, monospace">冲击后第 1 天</text>
      <text x="${W - R}" y="${Hh - 9}" text-anchor="end" font-size="11" fill="#6B6B72" font-family="IBM Plex Mono, monospace">第 ${H} 天${settles ? '（揭晓）' : ''}</text>
      ${settles ? `<line x1="${W - R}" x2="${W - R}" y1="${T - 6}" y2="${Hh - B}" stroke="${INK}" stroke-width="1"/><text x="${W - R}" y="${T - 9}" text-anchor="middle" font-size="11" fill="${INK}" font-family="IBM Plex Sans, PingFang SC, sans-serif">揭晓</text>` : ''}</svg>`;
  }

  function simConclusion(r) {
    if (r.kind === 'rules') {
      const s = r.sys;
      const n1 = (x) => (x == null ? '—' : x.toFixed(1));
      // A rule only bites when some organisation's state falls between the old
      // and the new line. When none did, say so plainly instead of a row of zeros.
      const same = ['liq', 'delever', 'blocks', 'vol'].every((k) => Math.abs((s[k].hit ?? 0) - (s[k].ctrl ?? 0)) < 1e-9)
        && r.perOrg.every((o) => Math.abs(o.diff) < 1e-6);
      if (same) {
        return {
          h: `${describePatch(r.patch)}：这 ${r.H} 天里新规则没有被触发`,
          d: `现在各组织的状况都没有落在新旧两条线之间：该被强平的回撤早已超过新的线，该清盘的也没有出现，所以两套规则下的走势完全一样。规则的指纹仍然变了（${r.fpCtrl.slice(0, 12)} → ${r.fpNew.slice(0, 12)}），但经济体的行为没变。可以试试收紧规则，或者把推演天数拉长。`,
          same: true,
        };
      }
      const vol = s.vol.ctrl ? (s.vol.hit / s.vol.ctrl - 1) : 0;
      return {
        h: `${describePatch(r.patch)}：清盘 ${n1(s.liq.ctrl)} → ${n1(s.liq.hit)} 家，强平 ${n1(s.delever.ctrl)} → ${n1(s.delever.hit)} 次`,
        d: `这是另一个平行经济体：规则一变，组织指纹就从 ${r.fpCtrl.slice(0, 12)} 变成了 ${r.fpNew.slice(0, 12)}。${r.H} 天里，编排员拦截 ${n1(s.blocks.ctrl)} → ${n1(s.blocks.hit)} 次，盘口每日波动${vol >= 0 ? '变大' : '变小'} ${Math.abs(Math.round(vol * 100))}%${s.brier.ctrl != null ? `，期内揭晓盘口的平均 Brier ${s.brier.ctrl.toFixed(3)} → ${s.brier.hit.toFixed(3)}` : ''}。`,
      };
    }
    const { shock, H, best, perOrg } = r;
    if (!best) return { h: `${shock.title}：${H} 天内各盘口没有明显变化`, d: '' };
    const m = best.m; const i = best.i;
    const gain = perOrg[0]; const loss = perOrg.at(-1);
    const liq = perOrg.filter((o) => o.deadS - o.deadC >= 0.25).sort((a, b) => b.deadS - a.deadS)[0];
    const days = Math.min(H, m.settlesIn);
    return {
      h: `${shock.title}：${m.short}「${m.bins[i]}」从 ${pct(m.ctrl[i])} ${best.d >= 0 ? '升到' : '降到'} ${pct(m.hit[i])}`,
      d: `假如这件事发生，${days} 天后${m.short}「${m.bins[i]}」的概率平均${best.d >= 0 ? '上升' : '下降'} ${Math.abs(Math.round(best.d * 100))} 个百分点。`
        + `受益最多的是${gain.name}（净值 ${signed(gain.diff)}），受损最重的是${loss.name}（${signed(loss.diff)}）`
        + `${liq ? `；${liq.name}在 ${pct(liq.deadS)} 的路径里被清盘` : ''}。`,
    };
  }

  // ── 提问: questions from outside, one entry for both kinds ──────────────
  //
  // Studio's pattern (a chat, then a confirm card), but routed by the kind of
  // question: one that can be settled against public data becomes a market
  // (the six elements of 立项, 原方案 3.1, locked on confirm); a "what if…"
  // question becomes a what-if run below. Prototype only — the "AI" is a
  // keyword matcher over templates; no model is called.

  const ASK_TOPICS = [
    { key: 'NVDA', re: /英伟达|NVDA|nvidia|财报/i, short: '英伟达', subject: '英伟达股价', source: '纳斯达克收盘价', unit: 'pct' },
    { key: 'UST', re: /美债|收益率|利率|FOMC|议息|国债/i, short: '美债收益率', subject: '10 年期美债收益率', source: '美国财政部每日收益率', unit: 'bp' },
    { key: 'H100', re: /H100|算力|租价|GPU|显卡/i, short: 'H100 租价', subject: 'H100 整机月均租价', source: '公开租赁报价指数（示意）', unit: 'pct' },
    { key: 'BTC', re: /比特币|BTC|bitcoin/i, short: '比特币', subject: '比特币价格', source: '主流交易所加权收盘价', unit: 'pct' },
    { key: 'GOLD', re: /黄金|金价|gold/i, short: '黄金', subject: '黄金现货价格', source: '伦敦金现货收盘价', unit: 'pct' },
    { key: 'OIL', re: /原油|石油|油价|布伦特/i, short: '原油', subject: '布伦特原油价格', source: 'ICE 布伦特结算价', unit: 'pct' },
  ];
  const RULES_RE = /规则|风控|回撤|清盘线|上限|放宽|收紧|压力测试/;
  const SHOCK_RE = { export: /出口|管制|禁运/, hike: /加息|降息|美联储/, chip: /自研|芯片/, halt: /交易所|提币/ };
  const HORIZON_CHOICES = [{ label: '2 周', days: 14 }, { label: '1 个月', days: 30 }, { label: '1 个季度', days: 60 }];
  const THRESH = { pct: [2, 4, 8], bp: [5, 10, 20] };
  const EXAMPLES = ['下个季度 H100 租价会不会跌？', '英伟达下次财报后一个月会涨吗？', '如果美联储意外加息 50bp 会怎样？', '如果出口管制明天升级呢？', '如果把风控放宽，会有更多组织爆仓吗？'];
  const GENERIC_NEWS = { up: ['相关利好消息出现', '行业数据好于预期', '主要参与者上调预期'], down: ['相关利空消息出现', '行业数据弱于预期', '主要参与者下调预期'] };
  const binsFor = (unit, th) => (unit === 'bp'
    ? [`降超 ${th}bp`, `降 0–${th}bp`, `升 0–${th}bp`, `升超 ${th}bp`]
    : [`跌超 ${th}%`, `跌 0–${th}%`, `涨 0–${th}%`, `涨超 ${th}%`]);
  const trimQ = (t) => t.replace(/[？?。！!\s]+$/, '');

  function draftSpec(text, topic, h) {
    const unit = topic ? topic.unit : 'pct';
    return {
      topicKey: topic ? topic.key : null, unit, th: unit === 'bp' ? 10 : 4, days: h.days,
      title: topic ? `${topic.subject}：${h.label}后相对立项日的${unit === 'bp' ? '变动' : '涨跌'}` : trimQ(text),
      source: topic ? topic.source : '',
      rule: topic ? `以${topic.source}为准，比较揭晓日与立项日（第 ${world.tick} 天）的数值` : '',
      reason: `出题方想知道：${trimQ(text)}。`,
    };
  }

  // `onShow` runs when the reply appears (after the typing beat), so the
  // workbench opens together with the message that announces it.
  function askReply(text, extra = {}, onShow = null) {
    ui.ask.typing = true;
    renderSim();
    setTimeout(() => {
      ui.ask.typing = false;
      ui.ask.msgs.push({ role: 'ai', text, ...extra });
      if (onShow) onShow();
      if (ui.view === 'sim') renderSim();
    }, 650);
  }

  // ── workbench: the right-hand panel, Studio-style ─────────────────────────
  // Every task the chat starts (a 立项 draft, a confirmed market, the what-if
  // settings, each what-if result) becomes a tab here; the chat only links to
  // it. Empty until the first task, so a fresh page stays a centred prompt.
  function benchOpen(key, label) {
    const b = ui.ask.bench;
    const hit = b.items.find((x) => x.key === key);
    if (hit) hit.label = label; else b.items.push({ key, label });
    b.active = key;
  }
  function benchDrop(key) {
    const b = ui.ask.bench;
    b.items = b.items.filter((x) => x.key !== key);
    if (b.active === key) b.active = b.items.at(-1)?.key || null;
  }

  function handleAsk(raw) {
    const text = String(raw || '').trim();
    if (!text || ui.ask.typing) return;
    const a = ui.ask;
    a.msgs.push({ role: 'user', text });
    if (/^(你好|您好|hi|hello|嗨)|你是谁|能做什么|怎么用/i.test(text)) {
      askReply('你可以问两种问题。一种是到期能用公开数据判断对错的，比如“下个季度 H100 租价会不会跌”，我会整理成一道题交给 AI 社会去预测、封存、到期打分；另一种是“如果……会怎样”，我会复制一份现在的世界去推演。');
      return;
    }
    if (RULES_RE.test(text)) {
      ui.sim.mode = 'rules';
      askReply('这是一个“改规则”的推演，也就是组织压力测试：复制一份现在的世界，换一套规则，和现行规则对比。右侧工作台已经切到“改规则”，选好要改的规则后点“开始推演”。',
        { bench: 'sim' }, () => benchOpen('sim', '推演设置'));
      return;
    }
    if (/^(如果|假如|要是|万一|假设)/.test(text) || /会怎样|会怎么样/.test(text)) {
      ui.sim.mode = 'shock';
      const key = Object.keys(SHOCK_RE).find((k) => SHOCK_RE[k].test(text));
      const sh = key && SHOCKS.find((s) => s.key === key);
      if (sh) ui.sim.shock = sh.key;
      askReply(sh
        ? `这是一个“如果……会怎样”的问题。它没有发生，没法到期结算，但可以推演：复制一份现在的世界，注入「${sh.title}」，快进跑很多条路径。右侧工作台已经选好了，确认天数和路径数后点“开始推演”。`
        : '这是一个“如果……会怎样”的问题，适合推演。目前支持右侧这几种假想事件，选一个再点“开始推演”。',
      { bench: 'sim' }, () => benchOpen('sim', '推演设置'));
      return;
    }
    const topic = ASK_TOPICS.find((t) => t.re.test(text));
    a.pending = { text, topic };
    a.stage = 'horizon';
    askReply(topic
      ? `这道题可以用「${topic.source}」来结算。还需要确认一件事：多久之后揭晓？`
      : '这道题我没找到现成的公开数据来结算，立项卡里需要你补上数据源和取数规则：没有明确的结算规则，到期就没法打分。先确认一下，多久之后揭晓？',
    { horizons: true });
  }

  function pickHorizon(i) {
    const a = ui.ask;
    if (a.stage !== 'horizon' || !a.pending) return;
    const h = HORIZON_CHOICES[i];
    a.msgs.push({ role: 'user', text: h.label });
    a.spec = draftSpec(a.pending.text, a.pending.topic, h);
    a.stage = 'card';
    askReply('好，立项卡已经在右侧工作台打开，六项都已填好。你可以修改；确认之后就会锁定，不能再改。', { bench: 'draft' }, () => benchOpen('draft', '立项卡（草稿）'));
  }

  function confirmAsk() {
    const d = ui.ask.spec;
    if (!d) return;
    const missing = [[d.title, '名称'], [d.source, '数据源'], [d.rule, '取数规则'], [d.reason, '理由']].filter(([v]) => !String(v || '').trim()).map(([, n]) => n);
    if (missing.length) { toast(`立项还缺：${missing.join('、')}`); return; }
    const topic = ASK_TOPICS.find((t) => t.key === d.topicKey);
    const tpl = MARKET_TEMPLATES.find((t) => t.key === d.topicKey);
    const spec = {
      key: d.topicKey || 'ASK', title: d.title.trim(), short: topic ? topic.short : d.title.trim().slice(0, 8),
      bins: binsFor(d.unit, d.th), source: d.source.trim(), rule: d.rule.trim(),
      up: tpl ? tpl.up : GENERIC_NEWS.up, down: tpl ? tpl.down : GENERIC_NEWS.down, days: d.days,
    };
    const m = world.openCustom(spec);
    customLog.push({ tick: world.tick, spec });
    Object.assign(ui.ask, { stage: 'done', marketId: m.id, spec: null, pending: null });
    benchDrop('draft');
    benchOpen(`m:${m.id}`, `${m.id} · ${m.short}`);
    ui.ask.msgs.push({ role: 'ai', text: `已立项：${m.id}。AI 组织从下一天开始读题、交易，每 5 天封存一次，第 ${m.expiry} 天揭晓。工作台里可以实时看它的概率走势。`, bench: `m:${m.id}` });
    renderSim();
  }

  function msgHtml(msg, i) {
    if (msg.role === 'user') return `<div class="ar-msg ar-msg--user"><p>${esc(msg.text)}</p></div>`;
    const last = i === ui.ask.msgs.length - 1;
    const chips = [];
    if (msg.horizons) chips.push(...HORIZON_CHOICES.map((h, k) => `<button type="button" class="ar-chip" data-act="ask-horizon" data-k="${k}" ${last && ui.ask.stage === 'horizon' ? '' : 'disabled'}>${h.label}</button>`));
    const item = msg.bench && ui.ask.bench.items.find((x) => x.key === msg.bench);
    if (item) chips.push(`<button type="button" class="ar-benchref${ui.ask.bench.active === item.key ? ' is-on' : ''}" data-act="bench" data-k="${item.key}"><i></i>工作台 · ${esc(item.label)}</button>`);
    return `<div class="ar-msg ar-msg--ai"><em>商学院</em><p>${esc(msg.text)}</p>${chips.length ? `<div class="ar-chips">${chips.join('')}</div>` : ''}</div>`;
  }

  function draftCardHtml() {
    const d = ui.ask.spec;
    if (!d) return '<p class="ar-muted">草稿已提交。</p>';
    return `
      <div class="ar-bench__h"><b>立项卡</b><span>六项缺一不可，立项后不得修改</span></div>
      <div class="ar-card">
        <label class="ar-field"><span>名称</span><input data-askf="title" value="${esc(d.title)}"></label>
        <label class="ar-field"><span>数据源</span><input data-askf="source" value="${esc(d.source)}" placeholder="到期用哪个公开数据来判断"></label>
        <label class="ar-field"><span>取数规则</span><textarea data-askf="rule" rows="2" placeholder="从数据源到结算值怎么算">${esc(d.rule)}</textarea></label>
        <div class="ar-field"><span>揭晓</span><div class="ar-simopt">${HORIZON_CHOICES.map((h) => `<button type="button" class="${d.days === h.days ? 'is-on' : ''}" data-act="ask-days" data-k="${h.days}">${h.label}</button>`).join('')}<em>第 ${world.tick + d.days} 天</em></div></div>
        <div class="ar-field"><span>分档</span><div class="ar-simopt">${THRESH[d.unit].map((t) => `<button type="button" class="${d.th === t ? 'is-on' : ''}" data-act="ask-th" data-k="${t}">${t}${d.unit === 'bp' ? 'bp' : '%'}</button>`).join('')}</div><small>${binsFor(d.unit, d.th).join(' · ')}</small></div>
        <label class="ar-field"><span>理由</span><textarea data-askf="reason" rows="2">${esc(d.reason)}</textarea></label>
        <div class="ar-card__foot"><span class="ar-muted">确认后锁定，交给 AI 社会预测</span><button type="button" class="ar-btn" data-act="ask-confirm">确认立项</button></div>
      </div>`;
  }

  function marketBenchHtml(id) {
    const f = findMarket(id);
    if (!f) return '';
    const m = f.kind === 'open' ? f.m : f.a;
    const head = `
      <div class="ar-bench__h"><b>${esc(m.title)}</b><span>${m.id} · ${f.kind === 'open' ? `交易中 · ${m.expiry - world.tick} 天后揭晓` : `第 ${f.a.settleTick} 天已揭晓`}</span></div>`;
    const lock = `
      <dl class="ar-lock ar-lock--grid">
        <div><dt>数据源</dt><dd>${esc(m.source)}</dd></div>
        <div><dt>分档</dt><dd>${m.bins.map(esc).join(' · ')}</dd></div>
        <div class="is-wide"><dt>取数规则</dt><dd>${esc(m.rule)}</dd></div>
      </dl>`;
    if (f.kind === 'settled') {
      const a = f.a;
      return `${head}
        <p class="ar-stand ar-stand--sm">落在「${esc(a.bins[a.outcome])}」，AI 社会${a.hit ? '判断命中' : '判断未命中'}，Brier ${a.brier.toFixed(3)}（天真 ${a.naive.toFixed(2)} · 共识 ${a.consensus.toFixed(3)}）。</p>
        ${settledChart(a)}${lock}
        <button type="button" class="ar-link" data-act="market" data-id="${m.id}">去盘口页看完整结算 →</button>`;
    }
    return `${head}
      <p class="ar-stand ar-stand--sm">${esc(sayMarket(m))}</p>
      <div class="ar-bins">${binRows(m)}</div>
      ${marketChart(m, { H: 260, notes: 1 })}
      <p class="ar-fc__done">已封存 ${m.seals.length} 次${m.seals.length ? ` · 最近一次 #${m.seals.at(-1).hash.slice(0, 16)}` : ' · 首次封存在开盘 5 天后'}</p>
      ${lock}
      <button type="button" class="ar-link" data-act="market" data-id="${m.id}">去盘口页看持仓与封存记录 →</button>`;
  }

  function simPanelHtml() {
    const s = ui.sim;
    const shock = SHOCKS.find((x) => x.key === s.shock);
    const rulesMode = s.mode === 'rules';
    const patch = rulePatch();
    const newFp = ontologyFingerprint({ ...ONTOLOGY, params: { ...world.rules, ...patch } });
    const modes = `<div class="ar-modes">
        <button type="button" class="${rulesMode ? '' : 'is-on'}" data-act="sim-mode" data-k="shock" ${s.running ? 'disabled' : ''}><b>假想事件</b><span>如果发生某件事，会怎样</span></button>
        <button type="button" class="${rulesMode ? 'is-on' : ''}" data-act="sim-mode" data-k="rules" ${s.running ? 'disabled' : ''}><b>改规则</b><span>如果规则不一样，这个经济体会怎样</span></button>
      </div>`;
    const body2 = rulesMode
      ? `<div class="ar-rules">${RULE_OPTS.map((r) => `
          <div class="ar-simopt"><span>${r.label}</span>${r.opts.map((v) => `<button type="button" class="${s.rules[r.key] === v ? 'is-on' : ''}" data-act="sim-rule" data-k="${r.key}" data-v="${v}" ${s.running ? 'disabled' : ''}>${r.fmt(v)}${world.rules[r.key] === v ? '（现行）' : ''}</button>`).join('')}</div>`).join('')}</div>
        <p class="ar-muted">${Object.keys(patch).length ? `${esc(describePatch(patch))}。新规则的组织指纹会是 <code>${newFp.slice(0, 16)}</code>（现行 <code>${world.fingerprint.slice(0, 16)}</code>）：改规则就是换一个平行经济体。` : '选一条规则改一下，对照组保持现行规则。'}</p>`
      : `<div class="ar-shocks ar-shocks--grid">${SHOCKS.map((x) => `
        <button type="button" class="ar-shock${x.key === s.shock ? ' is-on' : ''}" data-act="sim-shock" data-k="${x.key}" ${s.running ? 'disabled' : ''}>
          <b>${esc(x.title)}</b><span>${esc(x.desc)}</span></button>`).join('')}</div>`;
    return `
      <div class="ar-bench__h"><b>推演设置</b><span>分支世界 · 不影响主世界，不计分</span></div>
      ${modes}
      ${body2}
      <div class="ar-simopts">
        <div class="ar-simopt"><span>推演天数</span>${HORIZONS.map((h) => `<button type="button" class="${s.horizon === h ? 'is-on' : ''}" data-act="sim-h" data-k="${h}" ${s.running ? 'disabled' : ''}>${h} 天</button>`).join('')}</div>
        <div class="ar-simopt"><span>每组路径</span>${PATHS.map((n) => `<button type="button" class="${s.paths === n ? 'is-on' : ''}" data-act="sim-n" data-k="${n}" ${s.running ? 'disabled' : ''}>${n} 条</button>`).join('')}</div>
      </div>
      <p class="ar-muted">对照组和${rulesMode ? '新规则组' : '冲击组'}各跑这么多条，两组用同样的随机种子，差别只来自${rulesMode ? '规则' : '冲击'}。路径越多越稳，也越慢。</p>
      ${s.running
        ? `<div class="ar-simbar" data-slot="simbar">正在推演：第 ${s.done} / ${s.total} 条路径<i style="width:${(s.done / s.total) * 100}%"></i></div>`
        : `<button type="button" class="ar-btn ar-btn--wide" data-act="sim-run" ${rulesMode && !Object.keys(patch).length ? 'disabled' : ''}>${rulesMode ? '开始推演：新规则' : `开始推演：${esc(shock.title)}`}</button>`}`;
  }

  function rulesResultHtml(r) {
    const c = simConclusion(r);
    const s = r.sys;
    const row = (label, k, fmt, better) => {
      const a = s[k].ctrl; const b = s[k].hit;
      if (a == null || b == null) return `<tr><td>${label}</td><td class="n">—</td><td class="n">—</td><td class="n">—</td></tr>`;
      const d = b - a;
      const good = better === 'low' ? d < 0 : d > 0;
      return `<tr><td>${label}</td><td class="n">${fmt(a)}</td><td class="n"><b>${fmt(b)}</b></td><td class="n" style="color:${Math.abs(d) < 1e-9 ? '' : good ? UP : DOWN}">${d >= 0 ? '+' : ''}${fmt(d)}</td></tr>`;
    };
    return `
      <div class="ar-bench__h"><b>改规则推演</b><span>第 ${r.T} 天的世界 · ${r.N * 2} 条路径 × ${r.H} 天 · ${(r.ms / 1000).toFixed(1)} 秒</span></div>
      <h2 class="ar-h2">${esc(c.h)}</h2>
      <p class="ar-stand ar-stand--sm">${esc(c.d)}</p>
      <div class="ar-fps"><div><span>现行规则的指纹</span><code>${r.fpCtrl.slice(0, 16)}</code></div><div><span>新规则的指纹</span><code>${r.fpNew.slice(0, 16)}</code></div></div>
      <div class="ar-sec">整个经济体的变化<small>${r.N} 对路径的平均 · 对照组 = 现行规则</small></div>
      <table class="ar-table">
        <thead><tr><th></th><th class="n">现行规则</th><th class="n">新规则</th><th class="n">变化</th></tr></thead>
        <tbody>
          ${row('被清盘的组织（家）', 'liq', (x) => x.toFixed(1), 'low')}
          ${row('风控强平（次）', 'delever', (x) => x.toFixed(1), 'low')}
          ${row('编排员拦截（次）', 'blocks', (x) => x.toFixed(1), 'low')}
          ${row('盘口每日波动（百分点）', 'vol', (x) => (x * 100).toFixed(2), 'low')}
          ${row('期内揭晓盘口的 Brier', 'brier', (x) => x.toFixed(3), 'low')}
        </tbody>
      </table>
      <p class="ar-muted">${c.same ? '两组完全相同：新规则在这段时间里没有被触发。' : '绿色表示风险更低或判断更准，红色相反。'}</p>
      <div class="ar-sec">组织受到的影响<small>受益最多与受损最重的各 3 家 · U 为虚拟资本</small></div>
      <div class="ar-table-wrap"><table class="ar-table">
        <thead><tr><th>组织</th><th class="n">现行规则</th><th class="n">新规则</th><th class="n">差异</th><th class="n">清盘概率</th></tr></thead>
        <tbody>${(r.perOrg.length > 6 ? [...r.perOrg.slice(0, 3), ...r.perOrg.slice(-3)] : r.perOrg).map((o) => `<tr class="is-link" data-act="org" data-id="${o.id}">
          <td><div class="ar-org">${emblem(o.o, 28)}<div><b>${esc(o.name)}</b><small>${esc(o.typeLabel)}</small></div></div></td>
          <td class="n">${int(o.ctrl)}</td><td class="n">${int(o.hit)}</td>
          <td class="n" style="color:${Math.abs(o.diff) < 0.005 ? '' : tone(o.diff)}">${signed(o.diff)}</td>
          <td class="n" style="color:${o.deadS > o.deadC ? DOWN : ''}">${pct(o.deadS)}（现行 ${pct(o.deadC)}）</td></tr>`).join('')}</tbody>
      </table></div>
      <button type="button" class="ar-link" data-act="bench" data-k="sim">换一组规则再推演 →</button>`;
  }

  function simResultHtml(r) {
    if (r.kind === 'rules') return rulesResultHtml(r);
    const c = simConclusion(r);
    return `
      <div class="ar-bench__h"><b>推演结果</b><span>第 ${r.T} 天的世界 · ${r.N * 2} 条路径 × ${r.H} 天 · ${(r.ms / 1000).toFixed(1)} 秒</span></div>
      <h2 class="ar-h2">${esc(c.h)}</h2>
      <p class="ar-stand ar-stand--sm">${esc(c.d)}</p>
      ${r.best ? `<figure class="ar-fig">
        <div class="ar-fig__t">${esc(r.best.m.title)}：「${esc(r.best.m.bins[r.best.i])}」的概率区间</div>
        <div class="ar-fig__s">实线为中位数，色带为 80% 的路径落在的范围。灰色为对照组，蓝色为冲击组。单位：%</div>
        ${fanChart(r)}
      </figure>` : ''}
      <div class="ar-sec">各盘口的变化<small>空心 = 对照组，实心 = 冲击组，浅蓝 = 冲击组范围</small></div>
      <div class="ar-simgrid">${r.perMarket.map((m) => `
        <div class="ar-simgrid__m">
          <div class="ar-mk__meta">${m.id} · ${m.settlesIn <= 1 ? '推演开始时即揭晓，冲击来不及影响' : m.settlesIn < r.H ? `推演第 ${m.settlesIn} 天揭晓` : `${m.settlesIn} 天后揭晓`}</div>
          <div class="ar-simgrid__t">${esc(m.title)}</div>
          ${dumbbell(m, r.best)}
        </div>`).join('')}</div>
      <div class="ar-sec">组织受到的影响<small>受益最多与受损最重的各 3 家 · U 为虚拟资本</small></div>
      <div class="ar-table-wrap"><table class="ar-table">
        <thead><tr><th>组织</th><th class="n">对照组</th><th class="n">冲击组</th><th class="n">差异</th><th class="n">清盘概率</th></tr></thead>
        <tbody>${(r.perOrg.length > 6 ? [...r.perOrg.slice(0, 3), ...r.perOrg.slice(-3)] : r.perOrg).map((o) => `<tr class="is-link" data-act="org" data-id="${o.id}">
          <td><div class="ar-org">${emblem(o.o, 28)}<div><b>${esc(o.name)}</b><small>${esc(o.typeLabel)}</small></div></div></td>
          <td class="n">${int(o.ctrl)}</td><td class="n">${int(o.hit)}</td>
          <td class="n" style="color:${Math.abs(o.diff) < 0.005 ? '' : tone(o.diff)}">${signed(o.diff)}</td>
          <td class="n" style="color:${o.deadS > o.deadC ? DOWN : ''}">${pct(o.deadS)}${o.deadC ? `（对照 ${pct(o.deadC)}）` : ''}</td></tr>`).join('')}</tbody>
      </table></div>
      <button type="button" class="ar-link" data-act="bench" data-k="sim">换一个假想事件再推演 →</button>`;
  }

  function benchContent() {
    const k = ui.ask.bench.active;
    if (!k) return '';
    if (k === 'draft') return draftCardHtml();
    if (k === 'sim') return simPanelHtml();
    if (k.startsWith('m:')) return marketBenchHtml(k.slice(2));
    if (k.startsWith('r:')) { const r = ui.sim.results[Number(k.slice(2))]; return r ? simResultHtml(r) : ''; }
    return '';
  }
  function renderBench() {
    const b = ui.ask.bench;
    fill('benchtabs', b.items.map((x) => `<button type="button" class="${x.key === b.active ? 'is-on' : ''}" data-act="bench" data-k="${x.key}">${esc(x.label)}</button>`).join(''));
    fill('bench', benchContent());
  }
  // a tick refreshes only what moves: a confirmed market's live view
  function updateAskLive() {
    const k = ui.ask.bench.active;
    if (ui.view === 'sim' && k && k.startsWith('m:')) fill('bench', benchContent());
  }

  function renderSim() {
    const a = ui.ask;
    const box = el.querySelector('[data-slot="composer"] textarea');
    const draft = box?.value || '';
    const hadFocus = !!box && document.activeElement === box;
    const empty = !a.msgs.length && !a.typing;
    const split = a.bench.items.length > 0;
    const composer = `
      <form class="ar-composer" data-slot="composer">
        <textarea name="q" rows="1" aria-label="输入你的问题" placeholder="问一个关于未来的问题，比如：下个季度 H100 租价会不会跌？">${esc(draft)}</textarea>
        <div class="ar-composer__bar">
          <span class="ar-composer__hint" data-slot="askhint">${askHint(draft)}</span>
          <button type="submit" class="ar-send" aria-label="发送" ${draft.trim() && !a.typing ? '' : 'disabled'}>${SEND_ICON}</button>
        </div>
      </form>`;
    const examples = `<div class="ar-examples">${EXAMPLES.map((q) => `<button type="button" class="ar-chip" data-act="ask-example" data-q="${esc(q)}">${esc(q)}</button>`).join('')}</div>`;
    const chat = `
      <div class="ar-askpage__top"><span class="ar-kicker">提问与推演</span><button type="button" class="ar-link" data-act="ask-clear">新对话</button></div>
      <div class="ar-chat" data-slot="chat">
        ${a.msgs.map((msg, i) => msgHtml(msg, i)).join('')}
        ${a.typing ? '<div class="ar-msg ar-msg--ai"><em>商学院</em><p class="ar-typing"><i></i><i></i><i></i></p></div>' : ''}
      </div>
      <div class="ar-dock">${composer}<p class="ar-muted ar-askpage__note">演示版：回复由规则生成，尚未接入模型。</p></div>`;
    if (empty) {
      body.innerHTML = `<div class="ar-askpage ar-askpage--empty">
          <div class="ar-kicker">提问与推演</div>
          <h1 class="ar-h1 ar-h1--md">问商学院一个关于未来的问题</h1>
          <p class="ar-askpage__sub">能到期验证的问题会变成一道新题，交给 AI 社会预测、封存、打分；“如果……会怎样”的问题会转去推演。</p>
          ${composer}
          ${examples}
          <div class="ar-kinds">
            <div><b>能到期验证的问题</b><p>比如“下个季度 H100 租价会不会跌”。整理成一道题（立项），交给 AI 社会预测，定期封存，到期按真实数据打分。</p></div>
            <div><b>“如果……会怎样”</b><p>比如“如果美联储意外加息 50bp”。复制一份现在的世界，注入这个假想事件，快进跑很多条路径看结果。不计分。</p>
              <button type="button" class="ar-link" data-act="ask-mode-sim">直接选一个假想事件推演 →</button></div>
          </div>
          <p class="ar-muted ar-askpage__note">演示版：回复由规则生成，尚未接入模型。</p>
        </div>`;
    } else if (split) {
      body.innerHTML = `<div class="ar-askwrap">
          <section class="ar-askcol">${chat}</section>
          <aside class="ar-bench">
            <div class="ar-bench__tabs" data-slot="benchtabs"></div>
            <div class="ar-bench__body" data-slot="bench"></div>
          </aside>
        </div>`;
      renderBench();
    } else {
      body.innerHTML = `<div class="ar-askpage ar-askpage--chat">${chat}</div>`;
    }
    const ta = el.querySelector('[data-slot="composer"] textarea');
    if (ta) {
      autosize(ta);
      if (hadFocus || !empty) { ta.focus({ preventScroll: true }); ta.setSelectionRange(ta.value.length, ta.value.length); }
    }
    // the conversation scrolls inside its own pane (the page itself stays put)
    const c = slot('chat');
    if (c) c.scrollTop = c.scrollHeight;
  }

  // What the intake will do with the text so far — shown live under the box.
  function askHint(text) {
    const t = String(text || '').trim();
    if (!t) return 'Enter 发送 · Shift + Enter 换行';
    if (RULES_RE.test(t)) return '将转为推演：<b>改规则</b>';
    if (/^(如果|假如|要是|万一|假设)/.test(t) || /会怎样|会怎么样/.test(t)) {
      const key = Object.keys(SHOCK_RE).find((k) => SHOCK_RE[k].test(t));
      const sh = key && SHOCKS.find((x) => x.key === key);
      return `将转为推演${sh ? `：<b>${esc(sh.title)}</b>` : ''}`;
    }
    const topic = ASK_TOPICS.find((x) => x.re.test(t));
    return topic ? `将整理成一道可验证的题：<b>${esc(topic.short)}</b>` : '将整理成一道新题（需要补全数据源和规则）';
  }
  function autosize(ta) {
    ta.style.height = 'auto';
    ta.style.height = `${Math.min(ta.scrollHeight, 180)}px`;
  }

  // ── 如何验证 (external) and the internal comparison page ──────────────────
  //
  // External: a page version of the plan's `pramana verify` that really
  // recomputes the hash, the fingerprint and the scores (and fails if one digit
  // of the envelope is tampered with), the sealed envelope, scoring and
  // calibration, the rule fingerprint, what is and is not open.
  // Internal (#arena?view=internal, not in the nav): the plan's five layers
  // and how far the prototype goes, its trade-offs, what is missing, and the
  // ontology itself — which the plan keeps unpublished.

  const LAYERS = [
    { name: '接口层', does: '与出题方、外部参与者、结算网络对接', status: 'part', note: '出题方已演示（提问与推演）；外部参与者注册、结算网络未做' },
    { name: '封存结算层', does: '上链、算分、任何人可复算', status: 'part', note: '真实 SHA-256、完整封存信封、Brier / 对数分 / 两条基线 / 三项命中 / 校准、页面版验证；未上链、未加密存储' },
    { name: '市场层', does: '把一群 AI 的仓位变成可封存的概率', status: 'sim', note: 'LMSR 做市、逐日调度、记账、清盘与变异；纯直播单路径，推演里跑多路径' },
    { name: '模拟层', does: '每个 AI 的判断与偏差', status: 'sim', note: '按组织类型的公式代替大模型，理由链按类型模板生成；接入后由模型给出概率、仓位意向和理由链' },
    { name: '规矩层', does: '组织结构与硬性规则、组织指纹', status: 'part', note: '三岗位 ontology、原方案 7 条硬检查加 2 条补充（3 条本期未启用）、可复算的组织指纹、改规则推演；E001–E007 发布前校验未做' },
  ];
  const STATUS = { sim: ['原型已模拟', BLUE], part: ['部分完成', '#9C8436'], none: ['未做', '#8A8A90'] };

  function verifySteps(rec, tamper) {
    let json = rec.json;
    if (tamper) json = json.replace(/("bin_1":0\.)(\d)/, (all, head, d) => head + ((Number(d) + 1) % 10));
    const steps = [
      { s: 'sim', t: '取回公开的承诺和时间戳', d: `演示版：承诺保存在本站（正式版写入以太坊，并锚定到比特币）。承诺 #${rec.hash.slice(0, 16)}…，第 ${rec.tick} 天` },
      { s: 'sim', t: '取回信封原文', d: '演示版：原文直接公开（正式版加密存放，揭晓日公布密钥）' },
    ];
    const h = sha256Hex(json);
    if (h !== rec.hash) {
      steps.push({ s: 'fail', t: '用原文重新计算哈希，和承诺比对', d: `算出来是 #${h.slice(0, 16)}…，承诺是 #${rec.hash.slice(0, 16)}…：信封内容被改动过` });
      return { steps, ok: false, at: 3 };
    }
    steps.push({ s: 'pass', t: '用原文重新计算哈希，和承诺比对', d: `算出来是 #${h.slice(0, 16)}…，和承诺一致：内容没有被改过` });
    const payload = JSON.parse(json);
    const fp = ontologyFingerprint();
    if (payload.envelopes.some((e) => e.ontology_fingerprint !== fp)) {
      steps.push({ s: 'fail', t: '重新计算规则指纹，和信封里的比对', d: '指纹不一致：封存期间规则被修改过' });
      return { steps, ok: false, at: 4 };
    }
    steps.push({ s: 'pass', t: '重新计算规则指纹，和信封里的比对', d: `${fp.slice(0, 16)}，和 ${payload.envelopes.length} 个信封里的一致：封存期间规则没有被修改` });
    const settled = payload.envelopes.map((e) => world.archive.find((a) => a.id === e.topic_ref.id)).filter(Boolean);
    steps.push(settled.length
      ? { s: 'pass', t: '按立题时锁定的数据源和规则，确认真实结果', d: `${settled.map((a) => `${a.id} 落在「${a.bins[a.outcome]}」`).join('；')}（演示版：结算数据为模拟）` }
      : { s: 'skip', t: '按立题时锁定的数据源和规则，确认真实结果', d: '这次封存里的盘口都还没到揭晓日' });
    const scored = settled.filter((a) => a.scoredSeal && a.scoredSeal.n === payload.n);
    if (!scored.length) {
      steps.push({ s: 'skip', t: '重新计算分数和两条基线', d: '已揭晓的盘口都不是用这次封存打分的' });
      return { steps, ok: true };
    }
    const lines = [];
    for (const a of scored) {
      const env = payload.envelopes.find((e) => e.topic_ref.id === a.id);
      const p = [1, 2, 3, 4].map((k) => env.probability_tree[`bin_${k}`]);
      const b = brier(p, a.outcome);
      if (Math.abs(b - a.brier) > 0.001) {
        steps.push({ s: 'fail', t: '重新计算分数和两条基线', d: `${a.id}：算出来 ${b.toFixed(3)}，公布的是 ${a.brier.toFixed(3)}` });
        return { steps, ok: false, at: 6 };
      }
      lines.push(`${a.id}：Brier ${b.toFixed(3)}（公布 ${a.brier.toFixed(3)}），天真 ${a.naive.toFixed(3)}，共识 ${a.consensus.toFixed(3)}`);
    }
    steps.push({ s: 'pass', t: '重新计算分数和两条基线', d: lines.join('；') });
    return { steps, ok: true };
  }

  function runVerify() {
    const m = ui.method;
    const rec = world.seals.find((x) => x.n === m.sealN) || world.seals[0];
    if (!rec) return;
    m.sealN = rec.n;
    m.run = verifySteps(rec, m.tamper);
    m.shown = 0;
    renderMethod();
    const tickIn = () => {
      if (ui.view !== 'method' || !m.run) return;
      m.shown++;
      fill('verifyout', verifyOut());
      if (m.shown <= m.run.steps.length) setTimeout(tickIn, 320);
    };
    setTimeout(tickIn, 200);
  }

  function verifyOut() {
    const m = ui.method;
    if (!m.run) return '<p class="ar-muted">选一次封存，点“开始验证”。</p>';
    const tag = { pass: 'PASS', fail: 'FAIL', sim: '模拟', skip: '跳过' };
    const rows = m.run.steps.slice(0, m.shown).map((x, i) => `
      <li class="is-${x.s}"><span class="ar-verify__n">${'①②③④⑤⑥'[i]}</span><div><b>${esc(x.t)}</b><p>${esc(x.d)}</p></div><em>${tag[x.s]}</em></li>`).join('');
    const done = m.shown > m.run.steps.length;
    return `
      <div class="ar-cli"><code>$ pramana verify --seal ${m.sealN}${m.tamper ? '   # 信封里的一个数字被改过' : ''}</code></div>
      <ol class="ar-verify-steps">${rows}</ol>
      ${done ? `<div class="ar-verdict2 ${m.run.ok ? 'is-ok' : 'is-bad'}">${m.run.ok ? '通过：从承诺到打分，每一步都对得上' : `未通过：第 ${m.run.at} 步对不上，说明内容被改动过`}</div>` : ''}`;
  }

  // calibration: every bin of every settled market is one (stated probability, happened?) pair
  function calibration(entries, key) {
    const buckets = Array.from({ length: 10 }, () => ({ n: 0, p: 0, y: 0 }));
    let N = 0;
    for (const a of entries) {
      a[key].forEach((p, i) => {
        const bk = buckets[Math.min(9, Math.floor(p * 10))];
        bk.n++; bk.p += p; bk.y += i === a.outcome ? 1 : 0; N++;
      });
    }
    const ece = N ? buckets.reduce((s, bk) => s + (bk.n ? (bk.n / N) * Math.abs(bk.p / bk.n - bk.y / bk.n) : 0), 0) : 0;
    return { buckets, ece, N };
  }

  function reliabilityChart(ai, hum) {
    const S = 300; const L = 40; const T = 14; const pad = 26;
    const X = (v) => L + v * S; const Y = (v) => T + (1 - v) * S;
    const ticks = [0, 0.25, 0.5, 0.75, 1];
    const grid = ticks.map((g) => `<line x1="${X(0)}" x2="${X(1)}" y1="${Y(g)}" y2="${Y(g)}" stroke="#E6E4DE"/><line x1="${X(g)}" x2="${X(g)}" y1="${Y(0)}" y2="${Y(1)}" stroke="#E6E4DE"/>
      <text x="${L - 6}" y="${Y(g) + 4}" text-anchor="end" font-size="11" fill="#6B6B72" font-family="IBM Plex Mono, monospace">${Math.round(g * 100)}</text>
      <text x="${X(g)}" y="${Y(0) + 16}" text-anchor="middle" font-size="11" fill="#6B6B72" font-family="IBM Plex Mono, monospace">${Math.round(g * 100)}</text>`).join('');
    const dots = (c, color, hollow) => c.buckets.map((bk) => (bk.n ? `<circle cx="${X(bk.p / bk.n)}" cy="${Y(bk.y / bk.n)}" r="${Math.max(3, Math.min(11, 2 + Math.sqrt(bk.n) * 1.4))}" fill="${hollow ? '#FFFFFF' : color}" fill-opacity="${hollow ? 1 : 0.85}" stroke="${color}" stroke-width="1.3"/>` : '')).join('');
    return `<svg class="ar-chart" viewBox="0 0 ${L + S + 150} ${T + S + pad + 14}" role="img" aria-label="校准图：说的概率与实际发生的频率">
      ${grid}
      <line x1="${X(0)}" y1="${Y(0)}" x2="${X(1)}" y2="${Y(1)}" stroke="${INK}" stroke-width="1" stroke-dasharray="4 3"/>
      <text x="${X(0.62)}" y="${Y(0.7)}" font-size="11" fill="${INK}" transform="rotate(-45 ${X(0.62)} ${Y(0.7)})" font-family="IBM Plex Sans, PingFang SC, sans-serif">完美校准</text>
      ${dots(hum, '#8A8A90', true)}${dots(ai, BLUE, false)}
      <text x="${L}" y="${T + S + pad + 12}" font-size="11" fill="#6B6B72" font-family="IBM Plex Sans, PingFang SC, sans-serif">横轴：说的概率（%）  纵轴：实际发生的比例（%）</text>
      <circle cx="${L + S + 24}" cy="${T + 20}" r="6" fill="${BLUE}"/><text x="${L + S + 36}" y="${T + 24}" font-size="12" fill="${INK}" font-family="IBM Plex Sans, PingFang SC, sans-serif">AI 社会 ECE ${ai.ece.toFixed(3)}</text>
      <circle cx="${L + S + 24}" cy="${T + 44}" r="6" fill="#FFFFFF" stroke="#8A8A90" stroke-width="1.3"/><text x="${L + S + 36}" y="${T + 48}" font-size="12" fill="#6B6B72" font-family="IBM Plex Sans, PingFang SC, sans-serif">共识（示意）ECE ${hum.ece.toFixed(3)}</text>
      <text x="${L + S + 24}" y="${T + 76}" font-size="11" fill="#6B6B72" font-family="IBM Plex Sans, PingFang SC, sans-serif">圆越大，这个区间的样本越多</text>
    </svg>`;
  }

  // External page: written for someone who has never heard of the plan.
  function renderMethod() {
    const m = ui.method;
    const seals = world.seals.slice(0, 6);
    if (m.sealN == null && seals.length) m.sealN = seals[0].n;
    const rec = world.seals.find((x) => x.n === m.sealN) || seals[0];
    const payload = rec ? JSON.parse(rec.json) : null;
    const arc = world.archive;
    const n = arc.length;
    const avg = (k) => (n ? arc.reduce((s, a) => s + a[k], 0) / n : 0);
    const calAI = calibration(arc, 'judged');
    const calH = calibration(arc, 'human');
    body.innerHTML = `
      <div class="ar-lead ar-lead--page">
        <div class="ar-kicker">如何验证</div>
        <h1 class="ar-h1 ar-h1--md">不用相信我们，你可以自己验证</h1>
        <p class="ar-stand">每个判断在揭晓前就被锁定：我们只公开它的“指纹”（哈希值），到期再公开原文。任何人都可以拿原文重新计算，确认判断没有被事后改过，分数也没有算错。</p>
      </div>

      <section>
        <div class="ar-sec">三步看懂</div>
        <ol class="ar-howto">
          <li><b>锁定</b><p>AI 社会每 5 天把各盘口当时的概率打包成一个“信封”，算出它的哈希值并公开。改动信封里任何一个字，哈希值都会完全不同。</p></li>
          <li><b>揭晓</b><p>到了揭晓日，按立题时就锁定的数据源和规则取真实结果，同时公开信封原文。</p></li>
          <li><b>打分</b><p>用公开的公式给当时的判断打分，并和“不做预测”“跟着大多数人”两条基线比较。错了，公开写明错在哪里。</p></li>
        </ol>
      </section>

      <section class="ar-row ar-two">
        <div>
          <div class="ar-sec">亲手验证一次封存<small>一步一步复算，看每一步是否对得上</small></div>
          <div class="ar-verify-ctl">
            <div class="ar-simopt"><span>选择封存</span>${seals.map((x) => `<button type="button" class="${x.n === m.sealN ? 'is-on' : ''}" data-act="method-seal" data-k="${x.n}">第 ${x.n} 号</button>`).join('')}</div>
            <label class="ar-check"><input type="checkbox" data-act="method-tamper" ${m.tamper ? 'checked' : ''}> 篡改测试：偷偷改掉信封里的一个数字，看验证能不能发现</label>
            <button type="button" class="ar-btn" data-act="method-run">开始验证</button>
          </div>
          <div data-slot="verifyout">${verifyOut()}</div>
        </div>
        <div>
          <div class="ar-sec">信封里装了什么<small>第 ${rec ? rec.n : '—'} 号封存 · 第 ${rec ? rec.tick : '—'} 天</small></div>
          ${rec ? `<p class="ar-muted">揭晓前只公开下面这串哈希值；揭晓后公开原文。</p>
            <code class="ar-code">#${rec.hash}</code>
            <pre class="ar-json">${esc(JSON.stringify(payload.envelopes[0], null, 2))}</pre>
            <dl class="ar-defs ar-defs--sm">
              <div><dt>probability_tree</dt><dd>当时四档的概率。</dd></div>
              <div><dt>reasoning_chain</dt><dd>谁在押哪一档、最近是哪条消息推动了价格。</dd></div>
              <div><dt>falsification_condition</dt><dd>什么情况下这个判断作废。</dd></div>
              <div><dt>ontology_fingerprint</dt><dd>AI 组织当时所用规则的指纹，见下方“规则指纹”。</dd></div>
              <div><dt>sampling_error</dt><dd>为空：主世界只有一条和真实时间同步的时间线，没有多路径抽样。</dd></div>
            </dl>
            <p class="ar-muted">这次封存共 ${payload.envelopes.length} 个信封，上面是 ${esc(payload.envelopes[0].topic_ref.id)} 的那一个。</p>` : '<p class="ar-muted">还没有封存。</p>'}
        </div>
      </section>

      <section class="ar-row ar-two">
        <div>
          <div class="ar-sec">怎么打分<small>${n} 次揭晓的平均分 · 越低越好</small></div>
          <table class="ar-table">
            <thead><tr><th></th><th class="n">Brier 分</th><th class="n">对数分</th><th class="n">校准误差</th></tr></thead>
            <tbody>
              <tr><td><b>AI 社会</b></td><td class="n" style="color:${BLUE}"><b>${avg('brier').toFixed(3)}</b></td><td class="n" style="color:${BLUE}"><b>${avg('log').toFixed(3)}</b></td><td class="n" style="color:${BLUE}"><b>${calAI.ece.toFixed(3)}</b></td></tr>
              <tr><td>跟着大多数人（示意）</td><td class="n">${avg('consensus').toFixed(3)}</td><td class="n">${avg('consensusLog').toFixed(3)}</td><td class="n">${calH.ece.toFixed(3)}</td></tr>
              <tr><td>不做预测（四档各 25%）</td><td class="n">${avg('naive').toFixed(3)}</td><td class="n">${avg('naiveLog').toFixed(3)}</td><td class="n">—</td></tr>
            </tbody>
          </table>
          <dl class="ar-defs">
            <div><dt>Brier 分</dt><dd>四档概率与实际结果（落中的那档为 1，其余为 0）之差的平方和。0 最好，2 最差；什么都不预测、四档各给 25%，得 0.75。</dd></div>
            <div><dt>对数分</dt><dd>−ln（给实际结果的概率）。越是自信地押错，罚得越重；四档各 25% 得 1.386。</dd></div>
            <div><dt>命中</dt><dd>三条同时满足才算：实际结果是四档里概率最高的；AI 组织押得最重的正是这一档；Brier 分好过“跟着大多数人”。</dd></div>
            <div><dt>校准误差</dt><dd>把说过的所有概率分成 10 个区间，比较“说的”和“真实发生的”。说 70% 的事如果真有七成发生，就是校准得好；这个数越小越好。</dd></div>
          </dl>
        </div>
        <div>
          <div class="ar-sec">说的概率，准不准<small>累计 ${calAI.N} 个概率（每题四档）</small></div>
          ${n ? reliabilityChart(calAI, calH) : '<p class="ar-muted">还没有揭晓的盘口。</p>'}
          <p class="ar-muted">点越靠近对角虚线，说的概率越可信。揭晓次数越多，这张图越稳定。</p>
        </div>
      </section>

      <section class="ar-row ar-two">
        <div>
          <div class="ar-sec">规则指纹<small>证明规则在封存期间没被改过</small></div>
          <p class="ar-stand ar-stand--sm">当前指纹 <code class="ar-code ar-code--inline">${world.fingerprint.slice(0, 16)}</code>，每个信封都带着它的完整版本。</p>
          <ul class="ar-bullets">
            <li>AI 组织的岗位、权限和风控规则会一起算出一个指纹。改动任何一条规则，指纹就会变。</li>
            <li>揭晓时重新计算指纹，和信封里的对比，就能证明封存期间规则没有被偷偷修改。</li>
            <li>某个岗位换成另一家公司的模型，指纹不变：换人不换规矩。</li>
          </ul>
          <code class="ar-code">${world.fingerprint}</code>
        </div>
        <div>
          <div class="ar-sec">哪些公开，哪些不公开</div>
          <div class="ar-oss">
            <div><b>公开：为了让你能验证</b><p>信封格式、打分代码、上链脚本和验证工具都会开源（Apache-2.0），任何人都能自己跑一遍验证。</p></div>
            <div><b>不公开：为了不被照搬</b><p>模型权重、决策参数、组织结构的具体内容。你能验证我们没作弊，但不能直接复制我们的组织。</p></div>
          </div>
        </div>
      </section>`;
  }

  // Internal page (#arena?view=internal): not in the nav. Progress against
  // the original plan, the open questions, and the ontology itself — which
  // the plan says is not published.
  const GAPS = [
    { title: '前端还能补（模拟数据即可）', items: ['组织页展示岗位声明（axis、reward_type）', '每个交易日六步流程的展示', '推演结果显示抽样误差', '市场规则本身的展示（谁能开题、封存、发布结算）', 'E001–E007 发布前校验', '组织内部按岗位业绩调整决策权重（三轨再分配的第三轨）', '外部参与者注册（第三阶段，占位）'] },
    { title: '需要后端和真实模型', items: ['AI 组织真正调用大模型做判断', '真正的理由链与记忆摘要', '提问时用 LLM 把问题翻译成立项卡（可复用 Studio 的 intake_triage）', '推演中“冲击影响哪些盘口、多大”由模型判断', '接入真实新闻和结算数据源', '真正的归因分析（现在随机挑一层）', '持久化：刷新后世界、提问、预测、推演都会丢失', '多用户与观众预测排行', '单题成本与性能测试', '回测：AI 社会是否比单个大模型更准（AegeanBench）'] },
    { title: '需要外部设施或业务决策', items: ['以太坊主网写入、OpenTimestamps 锚定比特币', 'Arweave 加密存储与到期公布密钥', '四层审签与模型供应商多样性（MVP 暂缓）', '第三阶段交易所、AIUSD 清算与兑付（合规）', '真实的市场共识基线数据来源'] },
    { title: '待和 dongqi 确认', items: ['“概率树”是平的四档分布，还是有分支的条件概率树', '纯直播下计分用哪一次封存快照（现在是开盘后第 2 次）', '天真基线的具体定义（原方案：以上月观测值为中心的随机游走）', '风控规则用原方案的写法还是原型现在的写法', '做市商、研究机构、KOL 是否作为交易组织', '机构级参与者用效用函数，还是也走三岗位'] },
  ];

  function renderInternal() {
    body.innerHTML = `
      <div class="ar-lead ar-lead--page">
        <div class="ar-kicker">内部 · 不对外展示 · 仅可通过链接进入</div>
        <h1 class="ar-h1 ar-h1--md">原型与原方案第五节的对照</h1>
        <p class="ar-stand">五层架构各做到了哪一步、原型里为了先跑通做了哪些取舍、还缺什么。完整讨论见 docs/商学院方案修订.md。</p>
      </div>
      <section>
        <div class="ar-sec">五层架构的完成情况<small>自上而下；规矩层是地基</small></div>
        <ol class="ar-layers">${LAYERS.map((l, i) => `
          <li class="${i === LAYERS.length - 1 ? 'is-base' : ''}">
            <div><b>${l.name}</b><span>${l.does}</span></div>
            <p>${l.note}</p>
            <em style="color:${STATUS[l.status][1]};border-color:${STATUS[l.status][1]}">${STATUS[l.status][0]}</em>
          </li>`).join('')}</ol>
        <p class="ar-muted ar-layers__note">依赖关系（原方案）：市场层运行时读规矩层决定谁能做什么；封存层把它的指纹封进信封；结算层按它的检查决定结果能否发布。</p>
      </section>
      <section class="ar-row">
        <div class="ar-sec">原型里的取舍<small>为了先跑通，和原方案不一致的地方</small></div>
        <ul class="ar-bullets">
          <li><b>纯直播：</b>主世界单路径、与真实时间同步，所以封存信封里 <code>sampling_error</code> 为空；原方案的 200 条路径放进了推演。</li>
          <li><b>取消四层审签（MVP）：</b>信封里 <code>signatures</code> 为空，改为 <code>role_models</code> 记录各岗位用的模型。</li>
          <li><b>三岗位替代四岗位：</b>分析员、Trader、编排员；风控和募资并入编排员。</li>
          <li><b>LMSR 流动性：</b>b 取原方案公式的 5 倍（b = 0.02 × 5K ÷ ln4 = ${int(world.b)}），否则单笔交易推动价格过大。</li>
          <li><b>计分快照：</b>暂定开盘后第 2 次封存。</li>
          <li><b>上链与加密存储：</b>未做；验证页第 ①② 步标为演示版。</li>
        </ul>
      </section>
      <section class="ar-row">
        <div class="ar-sec">还缺什么</div>
        <div class="ar-gaps">${GAPS.map((g) => `<div><b>${g.title}</b><ul>${g.items.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div>`).join('')}</div>
      </section>
      <section class="ar-row">
        <div class="ar-sec">ontology 原文与指纹<small>原方案规定组织结构内容不开源，所以只放在内部页</small></div>
        <code class="ar-code">${world.fingerprint}</code>
        <pre class="ar-json">${esc(JSON.stringify(ONTOLOGY, null, 2))}</pre>
      </section>`;
  }

  // ── render & lifecycle ───────────────────────────────────────────────────

  function renderView() {
    renderChrome();
    if (ui.view === 'world') {
      body.innerHTML = WORLD_HTML;
      updateWorld();
      showMoment(stageMo || latestDecision());
    } else if (ui.view === 'sim') {
      renderSim();
    } else if (ui.view === 'method') {
      renderMethod();
    } else if (ui.view === 'internal') {
      renderInternal();
    } else {
      update();
    }
  }

  function update() {
    renderChrome();
    if (ui.view === 'world') updateWorld();
    else if (ui.view === 'market') renderMarket();
    else if (ui.view === 'org') renderOrg();
    else if (ui.view === 'archive') renderArchive();
    else if (ui.view === 'sim') updateAskLive();
  }

  function scoreForecasts() {
    for (const [id, f] of Object.entries(ui.forecasts)) {
      if (f.you != null) continue;
      const a = world.archive.find((x) => x.id === id);
      if (!a) continue;
      f.you = brier(f.p, a.outcome);
      toast(`${a.short}揭晓：你的 Brier ${f.you.toFixed(3)}，AI 社会 ${a.brier.toFixed(3)}，${f.you < a.brier ? '你更准' : 'AI 社会更准'}`);
    }
  }

  function tick() {
    const s = SPEEDS.find((x) => x.k === ui.speed);
    for (let i = 0; i < (s?.steps || 1); i++) world.step();
    const fresh = [];
    for (const e of world.events) { if (e.id <= lastEv) break; fresh.push(e); }
    if (world.events.length) lastEv = world.events[0].id;
    fresh.reverse();
    updateHeadline(fresh);
    const mo = pickMoment(fresh);
    if (mo) stageMo = mo;
    scoreForecasts();
    update();
    if (mo && ui.view === 'world') showMoment(mo);
  }

  function start() {
    stop();
    const s = SPEEDS.find((x) => x.k === ui.speed);
    if (s && s.ms) ui.timer = setInterval(tick, s.ms);
  }
  function stop() {
    if (ui.timer) clearInterval(ui.timer);
    ui.timer = null;
  }

  function go(view, patch = {}) {
    Object.assign(ui, patch);
    ui.view = view;
    renderView();
    window.scrollTo(0, 0);
  }

  el.addEventListener('click', (e) => {
    const t = e.target.closest('[data-act]');
    if (!t || !el.contains(t)) return;
    const { act, id, k } = t.dataset;
    switch (act) {
      case 'home': if (onHome) onHome(); break;
      case 'view': go(t.dataset.view); break;
      case 'market': go('market', { marketId: id, verify: null }); break;
      case 'org': go('org', { orgId: id }); break;
      case 'speed': ui.speed = Number(k); start(); renderChrome(); break;
      case 'fc-copy':
      case 'fc-reset': {
        const m = world.markets.find((x) => x.id === ui.marketId);
        if (!m) break;
        ui.draft = { market: m.id, raw: act === 'fc-copy' ? m.prices.map((x) => Math.round(x * 100)) : [25, 25, 25, 25] };
        renderForecast(m, true);
        break;
      }
      case 'fc-submit': {
        const m = world.markets.find((x) => x.id === ui.marketId);
        if (!m || !ui.draft || ui.draft.market !== m.id) break;
        ui.forecasts[m.id] = { p: norm(ui.draft.raw), t: world.tick, aiAtSubmit: m.prices.slice() };
        ui.draft = null;
        renderForecast(m);
        toast(`第 ${world.tick} 天的预测已锁定，揭晓后和 AI 社会比准确度`);
        break;
      }
      case 'verify': {
        const rec = world.seals.find((s) => s.n === Number(k));
        if (!rec) break;
        ui.verify = { n: rec.n, ok: sha256Hex(rec.json) === rec.hash };
        update();
        break;
      }
      case 'sim-shock': if (!ui.sim.running) { ui.sim.shock = k; renderSim(); } break;
      case 'sim-mode': if (!ui.sim.running) { ui.sim.mode = k; renderSim(); } break;
      case 'sim-rule': if (!ui.sim.running) { ui.sim.rules[k] = Number(t.dataset.v); renderSim(); } break;
      case 'ask-mode-sim': benchOpen('sim', '推演设置'); ui.ask.msgs.push({ role: 'ai', bench: 'sim', text: '推演设置已经在右侧工作台打开。选一个假想事件，确认天数和路径数，然后点“开始推演”。' }); renderSim(); break;
      case 'ask-clear': if (!ui.sim.running) { Object.assign(ui.ask, { msgs: [], stage: 'idle', pending: null, spec: null, marketId: null, typing: false, bench: { items: [], active: null } }); ui.sim.result = null; renderSim(); } break;
      case 'method-seal': ui.method.sealN = Number(k); ui.method.run = null; renderMethod(); break;
      case 'method-run': runVerify(); break;
      case 'seal-open': go('method', { method: { ...ui.method, sealN: Number(k), run: null } }); break;
      case 'bench': if (ui.ask.bench.items.some((x) => x.key === k)) { ui.ask.bench.active = k; renderSim(); } break;
      case 'ask-example': handleAsk(t.dataset.q); break;
      case 'ask-horizon': pickHorizon(Number(k)); break;
      case 'ask-days': if (ui.ask.spec) { ui.ask.spec.days = Number(k); renderSim(); } break;
      case 'ask-th': if (ui.ask.spec) { ui.ask.spec.th = Number(k); renderSim(); } break;
      case 'ask-confirm': confirmAsk(); break;
      case 'sim-h': if (!ui.sim.running) { ui.sim.horizon = Number(k); renderSim(); } break;
      case 'sim-n': if (!ui.sim.running) { ui.sim.paths = Number(k); renderSim(); } break;
      case 'sim-run': runSim(); break;
      default: break;
    }
  });

  // the chat composer and the front-page ask bar both feed the same intake
  el.addEventListener('submit', (e) => {
    const form = e.target;
    if (form.matches('[data-slot="composer"]')) {
      e.preventDefault();
      const input = form.querySelector('textarea');
      const q = input.value;
      input.value = '';
      handleAsk(q);
    }
  });
  // edits to the 立项 card are kept as the asker types (no re-render);
  // the composers update their hint, send button and height as you type
  el.addEventListener('input', (e) => {
    const f = e.target.closest('[data-askf]');
    if (f && ui.ask.spec) ui.ask.spec[f.dataset.askf] = f.value;
    const form = e.target.closest('[data-slot="composer"]');
    if (!form) return;
    const v = e.target.value || '';
    const send = form.querySelector('.ar-send');
    if (send) send.disabled = !v.trim() || ui.ask.typing;
    if (e.target.tagName === 'TEXTAREA') {
      autosize(e.target);
      const hint = form.querySelector('[data-slot="askhint"]');
      if (hint) hint.innerHTML = askHint(v);
    }
  });
  el.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter' || e.shiftKey || e.isComposing || e.keyCode === 229) return;
    const ta = e.target.closest('[data-slot="composer"] textarea');
    if (!ta) return;
    e.preventDefault();
    if (ta.value.trim() && !ui.ask.typing) ta.form.requestSubmit();
  });

  el.addEventListener('change', (e) => {
    if (e.target.matches('[data-act="method-tamper"]')) { ui.method.tamper = e.target.checked; ui.method.run = null; fill('verifyout', verifyOut()); }
  });

  // slider drags update the shown percentages in place, without a re-render
  el.addEventListener('input', (e) => {
    const t = e.target.closest('[data-fc]');
    if (!t || !ui.draft) return;
    ui.draft.raw[Number(t.dataset.fc)] = Number(t.value);
    const p = norm(ui.draft.raw);
    el.querySelectorAll('[data-fcp]').forEach((b) => { b.textContent = pct(p[Number(b.dataset.fcp)]); });
  });

  let rendered = false;
  el._onActivate = () => {
    ui.active = true;
    if (!rendered) { renderView(); rendered = true; } else update();
    start();
  };
  el._onDeactivate = () => {
    ui.active = false;
    stop();
  };

  return el;
}
