// Arena (商学院) prototype — an in-browser mock world.
//
// One continuous world (纯直播): organisations trade every open market on each
// tick, prices come from an LMSR market maker, snapshots are sealed with a real
// SHA-256, markets settle against a hidden "truth" drawn when they open.
// Deterministic for a given seed so a refresh replays the same history.
//
// This is a stand-in for the backend. Beliefs are simple per-type formulas, not
// LLM calls; the point is to exercise the page with data shaped like the real
// thing (prices, positions, decisions, seals, settlements, liquidations).

import {
  TRADERS, RESEARCH, KOLS, KOL_LINES, MARKET_TEMPLATES,
  NEW_ORG_NAMES, ATTRIBUTION, ONTOLOGY_RULES as RULES, ONTOLOGY,
} from '../data/arena_seed.js';

const NB = 4;
const DIR = [-1, -0.4, 0.4, 1];          // how an "up" headline moves each bin
const OPEN_MARKETS = 4;

// ── maths ───────────────────────────────────────────────────────────────────

export function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function logSumExp(v) {
  const m = Math.max(...v);
  return m + Math.log(v.reduce((s, x) => s + Math.exp(x - m), 0));
}
export function lmsrCost(q, b) { return b * logSumExp(q.map((x) => x / b)); }
export function lmsrPrices(q, b) {
  const z = q.map((x) => x / b);
  const m = Math.max(...z);
  const e = z.map((x) => Math.exp(x - m));
  const s = e.reduce((acc, x) => acc + x, 0);
  return e.map((x) => x / s);
}
const softmax = (v) => lmsrPrices(v, 1);
export const argmax = (v) => v.reduce((bi, x, i) => (x > v[bi] ? i : bi), 0);
export const brier = (p, outcome) => p.reduce((s, x, i) => s + (x - (i === outcome ? 1 : 0)) ** 2, 0);
// Log score (原方案 5.4 的辅助分): −ln p(落档), lower is better; a flat 25% scores ln 4 ≈ 1.386.
export const logScore = (p, outcome) => -Math.log(Math.max(p[outcome], 1e-6));

// Canonical JSON, the prototype's stand-in for 原方案 5.1's normalisation: object
// keys sorted by code point at every level, numbers fixed to 6 decimals, no
// whitespace. Two parties serialising the same value get the same bytes, so
// anyone can recompute a hash or a fingerprint from the published content.
export function canonical(v) {
  if (Array.isArray(v)) return `[${v.map(canonical).join(',')}]`;
  if (v && typeof v === 'object') {
    return `{${Object.keys(v).sort().map((k) => `${JSON.stringify(k)}:${canonical(v[k])}`).join(',')}}`;
  }
  if (typeof v === 'number') return JSON.stringify(Number.isInteger(v) ? v : +v.toFixed(6));
  return JSON.stringify(v);
}
// Organisation fingerprint: SHA-256 of the canonical ontology; 64 hex on the
// envelope, the first 16 for display.
export const ontologyFingerprint = (doc = ONTOLOGY) => sha256Hex(canonical(doc));

// Synchronous SHA-256 (UTF-8 in, hex out) so seals are real hashes that anyone
// can recompute from the payload, even during the synchronous prefill.
const K256 = [
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
];
const ror = (x, n) => (x >>> n) | (x << (32 - n));
export function sha256Hex(str) {
  const bytes = new TextEncoder().encode(str);
  const len = bytes.length;
  const padded = ((len + 9 + 63) >> 6) << 6;
  const buf = new Uint8Array(padded);
  buf.set(bytes);
  buf[len] = 0x80;
  const dv = new DataView(buf.buffer);
  const bits = len * 8;
  dv.setUint32(padded - 8, Math.floor(bits / 2 ** 32));
  dv.setUint32(padded - 4, bits >>> 0);
  const h = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
  const w = new Uint32Array(64);
  for (let o = 0; o < padded; o += 64) {
    for (let i = 0; i < 16; i++) w[i] = dv.getUint32(o + i * 4);
    for (let i = 16; i < 64; i++) {
      const s0 = ror(w[i - 15], 7) ^ ror(w[i - 15], 18) ^ (w[i - 15] >>> 3);
      const s1 = ror(w[i - 2], 17) ^ ror(w[i - 2], 19) ^ (w[i - 2] >>> 10);
      w[i] = (w[i - 16] + s0 + w[i - 7] + s1) >>> 0;
    }
    let [a, b, c, d, e, f, g, hh] = h;
    for (let i = 0; i < 64; i++) {
      const t1 = (hh + (ror(e, 6) ^ ror(e, 11) ^ ror(e, 25)) + ((e & f) ^ (~e & g)) + K256[i] + w[i]) >>> 0;
      const t2 = ((ror(a, 2) ^ ror(a, 13) ^ ror(a, 22)) + ((a & b) ^ (a & c) ^ (b & c))) >>> 0;
      hh = g; g = f; f = e; e = (d + t1) >>> 0; d = c; c = b; b = a; a = (t1 + t2) >>> 0;
    }
    h[0] = (h[0] + a) >>> 0; h[1] = (h[1] + b) >>> 0; h[2] = (h[2] + c) >>> 0; h[3] = (h[3] + d) >>> 0;
    h[4] = (h[4] + e) >>> 0; h[5] = (h[5] + f) >>> 0; h[6] = (h[6] + g) >>> 0; h[7] = (h[7] + hh) >>> 0;
  }
  return h.map((x) => x.toString(16).padStart(8, '0')).join('');
}

// ── formatting shared with the screen ───────────────────────────────────────

export const fmtU = (v) => `${Math.round(v).toLocaleString('en-US')} U`;
export const fmtK = (v) => (Math.abs(v) >= 1e6 ? `${(v / 1e6).toFixed(2)}M` : Math.abs(v) >= 1e3 ? `${(v / 1e3).toFixed(1)}K` : `${Math.round(v)}`);
export const pct = (v, d = 0) => `${(v * 100).toFixed(d)}%`;

// ── the world ───────────────────────────────────────────────────────────────

export function createWorld(seed = 1) {
  // `let`, not `const`: a what-if branch replays the main world with the same
  // seed up to "now", then reseeds so each branch path diverges from there.
  let rand = mulberry32(seed);
  const gauss = () => {
    let u = 0;
    while (!u) u = rand();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * rand());
  };
  const pick = (arr) => arr[Math.floor(rand() * arr.length)];

  // Liquidity per the original design: b = 0.02K / ln4, i.e. the maker's
  // worst-case loss per market is 2% of K. With only ~11 traders, K = the raw
  // capital pool makes one trade move a bin by 20+ points, so the prototype
  // takes K as 5× the pool to keep prices readable.
  const POOL = TRADERS.reduce((s, t) => s + t.capital, 0);
  const B = (0.02 * POOL * 5) / Math.log(NB);

  // A copy, not the shared seed object: a "change the rules" what-if branch
  // edits its own world's rules without touching the main world.
  const R = { ...RULES };

  const w = {
    tick: 0,
    b: B,
    rules: R,
    fingerprint: null,        // set below, once sha256Hex is in scope
    orgs: [],
    markets: [],
    archive: [],
    events: [],
    seals: [],
    volume: [],
    researchView: {},
    _seq: 17,
    _tpl: 0,
    _ev: 0,
    _spawnAt: null,
    _newName: 0,
    _gen: 1,
    _volNow: 0,
  };

  function addEvent(type, title, body, extra = {}) {
    w.events.unshift({ id: ++w._ev, tick: w.tick, type, title, body, ...extra });
    if (w.events.length > 400) w.events.length = 400;
  }

  function makeOrg(def, extra = {}) {
    return {
      ...def,
      params: { ...def.params },
      cash: def.capital,
      initial: def.capital,
      positions: {},
      navHist: [{ t: w.tick, v: def.capital }],
      peak: def.capital,
      status: 'active',
      bornTick: w.tick,
      diedTick: null,
      blocks: 0,
      delevers: 0,
      decisions: [],
      cooldown: 0,
      lineage: null,
      obituary: null,
      ...extra,
    };
  }

  const marketById = (id) => w.markets.find((m) => m.id === id);
  const pos = (o, m) => (o.positions[m.id] ||= [0, 0, 0, 0]);

  function nav(o) {
    let v = o.cash;
    for (const mid of Object.keys(o.positions)) {
      const m = marketById(mid);
      if (!m) continue;
      o.positions[mid].forEach((s, i) => { v += s * m.prices[i]; });
    }
    return v;
  }

  // ── markets ───────────────────────────────────────────────────────────────

  function openMarket(expiryOverride, custom = null) {
    const tpl = custom || MARKET_TEMPLATES[w._tpl++ % MARKET_TEMPLATES.length];
    const weights = [0.2, 0.3, 0.3, 0.2];
    let r = rand();
    let truth = 0;
    while (truth < NB - 1 && r > weights[truth]) { r -= weights[truth]; truth++; }
    const target = [0, 1, 2, 3].map((i) => (i === truth ? 1.4 : Math.abs(i - truth) === 1 ? 0.45 : -0.3));
    const dur = expiryOverride ?? 24 + Math.floor(rand() * 13);
    const start = [0.25, 0.25, 0.25, 0.25];
    const m = {
      id: `M-${String(w._seq++).padStart(3, '0')}`,
      tpl, title: tpl.title, short: tpl.short, bins: tpl.bins, source: tpl.source, rule: tpl.rule,
      q: [0, 0, 0, 0], prices: start.slice(), s: [0, 0, 0, 0], hype: [0, 0, 0, 0],
      truth, target,
      // "Human market" comparison, ILLUSTRATIVE: a noisier read of the same truth.
      human: softmax(target.map((x) => 0.45 * x + 0.5 * gauss())),
      openTick: w.tick, expiry: w.tick + dur,
      hist: [{ t: w.tick, p: start.slice() }],
      seals: [], scored: null, lastNews: null, newsCount: 0, asked: !!custom,
      impact: {},             // orgId → how much its trades moved each bin's price
      newsLog: [],            // {tick, text, dir} — every headline this market saw
    };
    w.markets.push(m);
    addEvent('OPEN', `开盘 ${m.id} · ${m.short}`, `${custom ? '出题方提交的新题。' : ''}${m.title}。${dur} 天后揭晓，四档初始价各 25%。`, { market: m.id });
    return m;
  }

  function buy(o, m, i, spend) {
    const c0 = lmsrCost(m.q, B);
    let lo = 0;
    let hi = (spend / m.prices[i]) * 2 + 1;
    for (let k = 0; k < 32; k++) {
      const mid = (lo + hi) / 2;
      const q2 = m.q.slice();
      q2[i] += mid;
      if (lmsrCost(q2, B) - c0 > spend) hi = mid; else lo = mid;
    }
    m.q[i] += lo;
    const cost = lmsrCost(m.q, B) - c0;
    o.cash -= cost;
    pos(o, m)[i] += lo;
    reprice(o, m);
    w._volNow += cost;
    return { shares: lo, cost };
  }

  // Every price change comes from a trade, so crediting each trade's move to
  // the organisation that made it decomposes the price exactly:
  // 25% + Σ impacts = the current price, bin by bin.
  function reprice(o, m) {
    const before = m.prices;
    m.prices = lmsrPrices(m.q, B);
    const acc = (m.impact[o.id] ||= [0, 0, 0, 0]);
    m.prices.forEach((p, k) => { acc[k] += p - before[k]; });
  }

  function sell(o, m, i, shares) {
    const c0 = lmsrCost(m.q, B);
    m.q[i] -= shares;
    const proceeds = c0 - lmsrCost(m.q, B);
    o.cash += proceeds;
    pos(o, m)[i] -= shares;
    reprice(o, m);
    w._volNow += proceeds;
    return proceeds;
  }

  // ── the analyst: one belief model per organisation type ───────────────────

  function belief(o, m) {
    const p = m.prices;
    const base = p.map((x) => Math.log(Math.max(x, 1e-4)));
    const noise = (sd) => base.map(() => sd * gauss());
    const h = m.hist;
    let lg;
    switch (o.type) {
      case 'trend': {
        const past = h[Math.max(0, h.length - 4)].p;
        lg = base.map((b, i) => b + o.params.momentum * (p[i] - past[i]) * 10);
        break;
      }
      case 'arb': {
        const win = h.slice(-6);
        const ma = [0, 1, 2, 3].map((i) => win.reduce((s, x) => s + x.p[i], 0) / win.length);
        lg = base.map((b, i) => b + 6 * (ma[i] - p[i]) + 2.5 * (0.25 - p[i]));
        break;
      }
      case 'macro': {
        const n = noise(o.params.noise);
        lg = base.map((b, i) => 0.4 * b + m.s[i] + n[i]);
        break;
      }
      case 'event': {
        const n = noise(0.45);
        const shock = m.lastNews && m.lastNews.tick === w.tick ? m.lastNews.vec : [0, 0, 0, 0];
        lg = base.map((b, i) => 0.6 * b + 0.6 * m.s[i] + 1.6 * shock[i] + n[i]);
        break;
      }
      case 'vc':
        lg = base.map((b, i) => b + (p[i] < 0.14 ? 0.9 : 0));
        break;
      case 'short': {
        const top = argmax(p);
        lg = base.map((b, i) => b + (i === top && p[i] > 0.4 ? -1.3 : 0.15 * m.s[i]));
        break;
      }
      case 'retail_hot':
        lg = base.map((b, i) => b + 1.1 * m.hype[i]);
        break;
      case 'retail_contra':
        lg = base.map((b, i) => b - 0.7 * m.hype[i]);
        break;
      case 'retail_dca': {
        const v = w.researchView[m.id];
        lg = base.map((b, i) => b + (v === i ? 0.5 : 0));
        break;
      }
      default:
        lg = base;
    }
    return softmax(lg);
  }

  // The analyst's one-line why, in the voice of its type. Built from the same
  // state the belief model used, so the words match what drove the number.
  function reasonFor(o, m, i) {
    const bin = `「${m.bins[i]}」`;
    const h = m.hist;
    const news = m.newsLog.at(-1);
    switch (o.type) {
      case 'trend': {
        const past = h[Math.max(0, h.length - 4)].p[i];
        return `过去 3 天${bin}从 ${pct(past)} 走到 ${pct(m.prices[i])}，趋势还在，顺势加仓。`;
      }
      case 'arb': {
        const win = h.slice(-6);
        const ma = win.reduce((s, x) => s + x.p[i], 0) / win.length;
        return `${bin}现在 ${pct(m.prices[i])}，近 6 天均值 ${pct(ma)}，偏得太远，押它回归。`;
      }
      case 'macro':
        return news ? `综合近期消息，最近一条是「${news.text}」，基本面指向${bin}。` : `从基本面看，${bin}被低估了。`;
      case 'event':
        return news && news.tick === w.tick ? `今天的消息「${news.text}」直接影响${bin}，抢在别人前面动手。` : `没有新消息，按之前的判断在${bin}上小仓位试探。`;
      case 'vc':
        return `${bin}只有 ${pct(m.prices[i])}，赔率够高，押一个小概率大回报。`;
      case 'short': {
        const top = argmax(m.prices);
        return top === i ? `市场对${bin}的共识还不算过热，先跟着看。` : `共识过度集中在「${m.bins[top]}」（${pct(m.prices[top])}），反向押${bin}。`;
      }
      case 'retail_hot':
        return `KOL 都在喊${bin}，赶紧跟上。`;
      case 'retail_contra':
        return `大家都在追热点，我们反着来，押${bin}。`;
      case 'retail_dca':
        return `研究所最新研报看好${bin}，按计划小额定投。`;
      default:
        return `判断${bin}被低估。`;
    }
  }

  function pushDecision(o, d) {
    o.decisions.unshift(d);
    if (o.decisions.length > 40) o.decisions.length = 40;
  }

  // Analyst → Trader → Orchestrator for one organisation on one market.
  function act(o, m) {
    const q = belief(o, m);
    const P = pos(o, m);

    for (let j = 0; j < NB; j++) {
      if (P[j] > 1 && q[j] < m.prices[j] - 0.05) {
        const p0 = m.prices[j];
        const proceeds = sell(o, m, j, P[j] * 0.5);
        if (proceeds > 8000 && rand() < 0.4) {
          addEvent('TRADE', `${o.name} 卖出 ${m.short}「${m.bins[j]}」`,
            `回收 ${fmtU(proceeds)} · 价格 ${pct(p0)} → ${pct(m.prices[j])}`, { org: o.id, market: m.id });
        }
      }
    }

    const edge = q.map((x, i) => x - m.prices[i]);
    const i = argmax(edge);
    if (edge[i] < o.params.threshold) return;
    const price = m.prices[i];
    // Trader: Kelly for a contract bought at `price` with belief q[i],
    // f = (q − p) / (1 − p), scaled by the organisation's Kelly fraction.
    const f = (edge[i] / (1 - price)) * o.params.kfrac;
    const N = nav(o);
    let stake = o.type === 'retail_dca' ? 400 : f * N * 0.1;
    stake = Math.min(stake, o.cash * 0.9);
    if (stake < 150) return;

    const exposure = P.reduce((s, x, k) => s + x * m.prices[k], 0);
    const d = {
      t: w.tick, market: m.id, short: m.short, bin: m.bins[i],
      analystP: q[i], price, f, stake, verdict: 'pass', rule: null,
      reason: reasonFor(o, m, i),
    };
    if (exposure + stake > R.maxMarketExposure * N) {
      d.verdict = 'block';
      d.rule = `单盘口敞口将达 ${pct((exposure + stake) / N)}，超过 ${pct(R.maxMarketExposure)} 上限`;
      o.blocks++;
      pushDecision(o, d);
      if (rand() < 0.12) {
        addEvent('BLOCK', `编排员拦截 · ${o.name}`, `${m.short}「${m.bins[i]}」加仓 ${fmtU(stake)}：${d.rule}`, { org: o.id, market: m.id });
      }
      return;
    }
    const r = buy(o, m, i, stake);
    d.cost = r.cost;
    d.priceAfter = m.prices[i];
    pushDecision(o, d);
    if (r.cost >= 8000 && rand() < 0.45) {
      addEvent('TRADE', `${o.name} 买入 ${m.short}「${m.bins[i]}」`,
        `${fmtU(r.cost)} · 价格 ${pct(price)} → ${pct(m.prices[i])}`, { org: o.id, market: m.id });
    }
  }

  function closeAll(o) {
    for (const mid of Object.keys(o.positions)) {
      const m = marketById(mid);
      if (!m) continue;
      o.positions[mid].forEach((s, i) => { if (s > 0) sell(o, m, i, s); });
      delete o.positions[mid];
    }
  }

  // Orchestrator's portfolio-level rules, after the day's trading.
  function risk(o) {
    const N = nav(o);
    o.peak = Math.max(o.peak, N);
    if (N < o.initial * R.liquidationLine) {
      closeAll(o);
      o.status = 'liquidated';
      o.diedTick = w.tick;
      o.obituary = `存活 ${w.tick - o.bornTick} 天，峰值 ${fmtU(o.peak)}，清盘时净值 ${fmtU(o.cash)}。策略参数已存档。`;
      addEvent('LIQUIDATE', `清盘 · ${o.name}`, `${o.typeLabel}。${o.obituary}`, { org: o.id });
      w._spawnAt = w.tick + 6;
      return;
    }
    if (o.cooldown > 0) { o.cooldown--; return; }
    if (N < o.peak * (1 - R.maxDrawdown)) {
      for (const mid of Object.keys(o.positions)) {
        const m = marketById(mid);
        if (!m) continue;
        o.positions[mid].forEach((s, i) => { if (s > 0) sell(o, m, i, s * 0.5); });
      }
      o.cooldown = 15;
      o.delevers++;
      addEvent('DELEVER', `风控强平 · ${o.name}`, `回撤 ${pct(1 - N / o.peak)}，超过 ${pct(R.maxDrawdown)} 线，所有仓位减半。`, { org: o.id });
    }
  }

  function spawn() {
    const alive = w.orgs.filter((o) => o.status === 'active');
    if (!alive.length) return;
    const best = alive.reduce((a, o) => (nav(o) / o.initial > nav(a) / a.initial ? o : a));
    const jitter = () => 0.8 + rand() * 0.4;
    const params = Object.fromEntries(Object.entries(best.params).map(([k, v]) => [k, +(v * jitter()).toFixed(3)]));
    const name = NEW_ORG_NAMES[w._newName++ % NEW_ORG_NAMES.length];
    const def = {
      id: `GEN-${String(w._gen++).padStart(2, '0')}`, name, type: best.type, typeLabel: best.typeLabel,
      persona: `继承 ${best.name} 的策略，参数经过变异`, capital: 100000, params,
    };
    w.orgs.push(makeOrg(def, { lineage: best.name }));
    addEvent('SPAWN', `新生 · ${name}`, `源自 ${best.name}（${best.typeLabel}，收益 ${pct(nav(best) / best.initial - 1, 1)}），参数变异后入场，资本 ${fmtU(100000)}。`, { org: def.id });
  }

  // ── information layer: news, research, KOLs ───────────────────────────────

  function info() {
    for (const m of w.markets) {
      m.s = m.s.map((x, i) => x + 0.05 * (m.target[i] - x) + 0.06 * gauss());
      m.hype = m.hype.map((x) => x * 0.82);
      if (rand() < 0.3) {
        const truthDir = m.truth >= 2 ? 1 : -1;
        const dir = rand() < 0.62 ? truthDir : -truthDir;
        const str = 0.25 + rand() * 0.5;
        const vec = DIR.map((x) => x * dir * str);
        m.s = m.s.map((x, i) => x + vec[i] * 0.8);
        const text = pick(dir > 0 ? m.tpl.up : m.tpl.down);
        m.lastNews = { tick: w.tick, vec, text, dir };
        m.newsLog.push({ tick: w.tick, text, dir });
        m.newsCount++;
        addEvent('NEWS', text, `${m.short} · ${dir > 0 ? '利多' : '利空'}。首批送达：宏观、事件驱动基金；散户稍后经 KOL 获知。`, { market: m.id });
      }
    }
    if (w.markets.length && rand() < 0.28) {
      const m = pick(w.markets);
      const base = m.prices.map((x) => Math.log(Math.max(x, 1e-4)));
      const q = softmax(base.map((b, i) => 0.4 * b + m.s[i] + 0.25 * gauss()));
      const view = argmax(q);
      w.researchView[m.id] = view;
      addEvent('REPORT', `${RESEARCH.name} ·《${m.short}》`, `看好「${m.bins[view]}」，给出 ${pct(q[view])}。依据：近 ${m.newsCount} 条新闻与持仓结构。`, { market: m.id });
      if (rand() < 0.85) {
        const k = pick(KOLS);
        const line = pick(KOL_LINES).replace('{bin}', m.bins[view]).replace('{short}', m.short);
        m.hype[view] += 0.9 + rand() * 0.6;
        addEvent('KOL', `${k.name}：${line}`, `转述自${RESEARCH.name}，粉丝 ${k.fans}。追热点群开始关注「${m.bins[view]}」。`, { market: m.id });
      }
    }
  }

  // ── sealing & settlement ──────────────────────────────────────────────────

  // The reasoning chain an envelope carries: who holds the leading bin, who
  // bets against it, and the headline that moved it last. Built from state, so
  // it is deterministic and anyone replaying the world gets the same words.
  function reasoningChain(m) {
    const top = argmax(m.prices);
    const holders = w.orgs
      .map((o) => ({ o, P: o.positions[m.id] }))
      .filter((x) => x.P)
      .map(({ o, P }) => ({ o, lead: Math.max(0, P[top]) * m.prices[top], other: P.reduce((s, x, i) => (i === top ? s : s + Math.max(0, x) * m.prices[i]), 0) }));
    const pro = holders.filter((h) => h.lead > 500).sort((a, b) => b.lead - a.lead).slice(0, 2).map((h) => h.o.name);
    const con = holders.filter((h) => h.other > h.lead && h.other > 500).sort((a, b) => b.other - a.other).slice(0, 1).map((h) => h.o.name);
    const news = m.newsLog.at(-1);
    return `市场给「${m.bins[top]}」${pct(m.prices[top])}。`
      + `${pro.length ? `主要看多这一档的是${pro.join('、')}` : '这一档暂时没有集中持仓'}`
      + `${con.length ? `；${con[0]}押在其他档位` : ''}。`
      + `${news ? `最近一条推动价格的消息是「${news.text}」（第 ${news.tick} 天）。` : ''}`;
  }

  // 原方案 5.4 的封存信封, one per open market.
  function envelope(m) {
    return {
      topic_ref: { id: m.id, title: m.title, source: m.source, rule: m.rule, open_day: m.openTick, settle_day: m.expiry, bins: m.bins },
      probability_tree: Object.fromEntries(m.bins.map((b, i) => [`bin_${i + 1}`, +m.prices[i].toFixed(4)])),
      sampling_error: null,
      reasoning_chain: reasoningChain(m),
      assumption_version: 'v1',
      falsification_condition: `若揭晓前「${m.source}」停止发布或更改口径，本判断作废。`,
      ontology_fingerprint: w.fingerprint,
      signatures: [],
      role_models: { analyst: '模拟：按组织类型的公式', trader: '凯利公式', orchestrator: 'ontology 硬规则' },
    };
  }

  function seal() {
    if (!w.markets.length) return;
    const n = w.seals.length + 1;
    const payload = { n, day: w.tick, envelopes: w.markets.map(envelope) };
    const json = canonical(payload);
    const hash = sha256Hex(json);
    w.seals.unshift({ n, tick: w.tick, hash, json, markets: w.markets.map((m) => m.id) });
    for (const m of w.markets) {
      const rec = { n, tick: w.tick, hash, p: m.prices.slice() };
      m.seals.push(rec);
      if (m.seals.length === R.scoredSealIndex + 1) m.scored = rec;
    }
    addEvent('SEAL', `第 ${n} 号封存`, `${w.markets.length} 个盘口的封存信封 · 组织指纹 ${w.fingerprint.slice(0, 16)}`, { hash });
  }

  function settle(m) {
    const outcome = m.truth;
    const heldValue = [0, 0, 0, 0];
    for (const o of w.orgs) {
      const P = o.positions[m.id];
      if (!P) continue;
      P.forEach((s, i) => { heldValue[i] += Math.max(0, s) * m.prices[i]; });
      o.cash += P[outcome];
      delete o.positions[m.id];
    }
    const judged = (m.scored || m.seals.at(-1) || m.hist.at(-1)).p;
    const b = brier(judged, outcome);
    const naive = brier([0.25, 0.25, 0.25, 0.25], outcome);
    const consensus = brier(m.human, outcome);
    const heaviest = argmax(heldValue);
    const checks = {
      topBin: argmax(judged) === outcome,
      heaviestBet: heaviest === outcome,
      beatsConsensus: b < consensus,
    };
    const hit = checks.topBin && checks.heaviestBet && checks.beatsConsensus;
    let attribution = null;
    if (!hit) {
      const a = pick(ATTRIBUTION);
      attribution = { layer: a.layer, text: a.text.replace('{news}', m.lastNews ? m.lastNews.text : '早期新闻') };
    }
    const entry = {
      id: m.id, title: m.title, short: m.short, bins: m.bins, openTick: m.openTick, settleTick: w.tick,
      outcome, judged, final: m.prices.slice(), human: m.human, brier: b, naive, consensus,
      log: logScore(judged, outcome), naiveLog: logScore([0.25, 0.25, 0.25, 0.25], outcome), consensusLog: logScore(m.human, outcome),
      checks, hit, attribution, scoredSeal: m.scored, hist: m.hist, impact: m.impact, source: m.source, rule: m.rule,
    };
    w.archive.unshift(entry);
    addEvent('SETTLE', `揭晓 ${m.id} · ${m.short}`,
      `落档「${m.bins[outcome]}」。计分快照给这一档 ${pct(judged[outcome])}，Brier ${b.toFixed(3)}（天真 ${naive.toFixed(2)} · 共识 ${consensus.toFixed(3)}）。${hit ? '命中。' : `未命中，归因：${attribution.layer}层。`}`,
      { market: m.id });
    w.markets = w.markets.filter((x) => x !== m);
    delete w.researchView[m.id];
  }

  // ── one simulated day ─────────────────────────────────────────────────────

  function step() {
    w.tick++;
    w._volNow = 0;
    info();
    const alive = w.orgs.filter((o) => o.status === 'active');
    for (let i = alive.length - 1; i > 0; i--) {
      const j = Math.floor(rand() * (i + 1));
      [alive[i], alive[j]] = [alive[j], alive[i]];
    }
    for (const o of alive) for (const m of w.markets) if (w.tick < m.expiry) act(o, m);
    for (const o of alive) risk(o);
    for (const m of w.markets) m.hist.push({ t: w.tick, p: m.prices.slice() });
    for (const o of w.orgs) if (o.status === 'active') o.navHist.push({ t: w.tick, v: nav(o) });
    w.volume.push(w._volNow);
    if (w.volume.length > 400) w.volume.shift();
    if (w.tick % R.sealEvery === 0) seal();
    for (const m of [...w.markets]) if (w.tick >= m.expiry) settle(m);
    while (w.markets.length < OPEN_MARKETS) openMarket();
    if (w._spawnAt != null && w.tick >= w._spawnAt) { w._spawnAt = null; spawn(); }
  }

  w.fingerprint = ontologyFingerprint({ ...ONTOLOGY, params: { ...R } });
  TRADERS.forEach((d) => w.orgs.push(makeOrg(d)));
  for (let i = 0; i < OPEN_MARKETS; i++) openMarket(10 + i * 7);

  // What-if (推演): push a hypothetical event into the world. `effects` maps a
  // market template key to a signed strength (+ = toward the upper bins). It
  // moves the latent signal and the market's hidden target — in the branch
  // the event really happened — gives event-driven funds a same-day shock to
  // react to, and hands the KOLs something to amplify toward retail.
  function injectShock(shock) {
    for (const m of w.markets) {
      const eff = shock.effects[m.tpl.key];
      if (!eff) continue;
      const vec = DIR.map((x) => x * eff);
      m.s = m.s.map((x, i) => x + vec[i]);
      m.target = m.target.map((x, i) => x + vec[i] * 0.9);
      m.lastNews = { tick: w.tick + 1, vec, text: shock.title, dir: Math.sign(eff) };
      m.hype[eff > 0 ? 3 : 0] += Math.abs(eff);
    }
    addEvent('NEWS', `推演冲击：${shock.title}`, '分支世界 · 假想事件', {});
  }

  w.step = step;
  w.reseed = (s) => { rand = mulberry32(s); };
  // 组织压力测试 / 私有分叉 (原方案 5.1): change the rules — a new parallel
  // economy, so a new fingerprint.
  w.setRules = (patch) => {
    Object.assign(R, patch);
    w.fingerprint = ontologyFingerprint({ ...ONTOLOGY, params: { ...R } });
  };
  // A question submitted by an outside asker (原方案 1.2 模拟盘: 别人丢题目进来).
  // `spec` has the template fields (key, title, short, bins, source, rule,
  // up, down) plus `days` until it settles. Callers replaying the world for a
  // what-if must re-open it on the same day to stay identical.
  w.openCustom = (spec) => openMarket(spec.days, spec);
  w.injectShock = injectShock;
  w.nav = nav;
  w.belief = belief;
  w.marketById = marketById;
  w.prefill = (n) => { for (let i = 0; i < n; i++) step(); };
  w.volume24 = () => w.volume.slice(-24).reduce((s, x) => s + x, 0);
  return w;
}
