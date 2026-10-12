// 文明演化 (docs/文明演化设计.md). The city's own clock and population across periods:
//
//   一期 = 20 个文明日. Each period's questions go through the five stages as before; once
//   they are opened (开奖), 演化 settles every institution's bets at the price the run
//   gave on day 20, winds up the ones that fell below 40, lets the best one (≥ +15%)
//   spawn a descendant with one thing mutated, and brings in a newcomer when fewer than
//   7 are left. Then the next period starts with the new roster.
//
// Everything is computed from the opened questions with a seed taken from the period and
// its results — the same results always grow the same city. State: localStorage
// loka.lite.civ.v1 = { period, roster, start, history }.

import { INST_DEFAULT, FORMULAS, orgBet } from './period.js';
import { ORGS, dayPositions, oddsAt, shortBins, formulaOf, rosterOf } from './sandbox.js';
import { MAX_PERIOD, periodQuestions } from './civ-topics.js';

export { MAX_PERIOD };
const KEY = 'loka.lite.civ.v1';
export const PERIOD_DAYS = 20;
// the civilisation opens on 文明第 40 天: the city already stands (world.html grows it over
// its first 41 days), and every period adds 20 → 10 periods later it is 第 240 天
export const START_DAY = 40;
export const END_DAY = START_DAY + MAX_PERIOD * PERIOD_DAYS;
export const RULES = { start: 100, stake: 0.1, windUp: 40, spawnAt: 0.15, spawnCapital: 50, minAlive: 7, maxAlive: 12 };

// where institutions stand: the nine of 第 1 期 (their rooftop markers) + three spare plots.
// P10 / P11 sit on the two empty foundations world.html draws (dashed lots in the 基金街 and
// by the 消息区), P12 in the 基金街 beside the dock tab; the map labels them 空地 while they are free.
export const PLOTS = [
  ...ORGS.map((o) => ({ id: 'P-' + o.k, l: o.ml || o.l, t: o.mt || o.t })),
  { id: 'P10', l: 61.2, t: 55 }, { id: 'P11', l: 39.9, t: 72.5 }, { id: 'P12', l: 77, t: 55 },
];
// the arcs' other ends: the 散户 out on the street (R1–R3: KOL → 散户 → 交易所), around the
// 散户 marker, and the 交易所 (EXC) on its roof — world.html's own point sits under the top bar
export const CROWD = { R1: [47, 75], R2: [55, 77.5], R3: [58, 72], EXC: [50.2, 39] };
// your organisations: one plot each in the 规矩区, by the 保险箱 (the first is the old HQ spot)
export const USER_PLOTS = [{ id: 'U1', l: 45.5, t: 87 }, { id: 'U2', l: 56.5, t: 88 }, { id: 'U3', l: 66.5, t: 86 }, { id: 'U4', l: 37, t: 92 }];
export const plotOf = (id) => PLOTS.find((x) => x.id === id) || USER_PLOTS.find((x) => x.id === id) || null;
export const isUser = (r) => r.kind === 'user';
const OUTSIDERS = [['新锐量化', 'NEW QUANT'], ['家族办公室', 'FAMILY OFFICE'], ['主权基金', 'SOVEREIGN FUND'], ['游资', 'HOT MONEY'], ['对冲基金', 'HEDGE FUND'], ['养老金', 'PENSION FUND'], ['做市商', 'MARKET MAKER'], ['天使投资人', 'ANGEL']];
const ROMAN = ['', 'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII'];

function rng(seed) {
  let a = seed >>> 0;
  return () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
const hashStr = (s) => { let h = 2166136261; for (const ch of s) h = Math.imul(h ^ ch.codePointAt(0), 16777619); return h >>> 0; };
const r1 = (x) => Math.round(x * 10) / 10;
const argmax = (v) => v.indexOf(Math.max(...v));
const accOf = (b) => Math.round((1 - Math.round(b * 100) / 100 / 2) * 100);   // as settle-view shows it
const copy = (x) => JSON.parse(JSON.stringify(x));

// --- state ------------------------------------------------------------------------------------
function fresh() {
  const roster = ORGS.map((o) => ({ id: o.k, base: o.k, name: o.name, en: o.en, f: INST_DEFAULT[o.k], size: 1, capital: RULES.start, gen: 1, parent: null, outsider: false, born: 0, died: null, plot: 'P-' + o.k }));
  return { v: 1, period: 1, roster, start: copy(roster), history: [] };
}
let cache = { raw: undefined, c: null };
/** The civilisation as stored (parsed again only when storage changed). */
export function civ() {
  let raw = null;
  try { raw = localStorage.getItem(KEY); } catch (e) { /* ignore */ }
  if (raw !== cache.raw || !cache.c) {
    let c = null;
    try { c = JSON.parse(raw || 'null'); } catch (e) { c = null; }
    c = c && c.v === 1 && Array.isArray(c.roster) ? c : fresh();
    // saved before the city opened on 第 40 天: move every period's day along
    c.history.forEach((h) => { h.day = START_DAY + h.period * PERIOD_DAYS; });
    cache = { raw, c };
  }
  return cache.c;
}
export function saveCiv(c) {
  const raw = JSON.stringify(c);
  try { localStorage.setItem(KEY, raw); } catch (e) { /* private mode */ }
  cache = { raw, c };
}
export function resetCiv() {
  try { localStorage.removeItem(KEY); } catch (e) { /* ignore */ }
  cache = { raw: undefined, c: null };
}

// --- clock --------------------------------------------------------------------------------------
/** 文明日: 40 at the start, + 20 for every period that has evolved. */
export const dayOf = (c) => START_DAY + c.history.length * PERIOD_DAYS;
/** The timeline: the start and the end of every evolved period. */
export const stops = (c) => [START_DAY, ...c.history.map((h) => h.day)];
export const era = (d) => (d < 20 ? '聚落时代' : d < 100 ? '城镇时代' : d < 200 ? '城市时代' : '都会时代');
/** world.html builds the city over its own 14 stops (days 1–41): how far along it is on day d. */
const CITY_STOPS = [1, 3, 6, 9, 12, 15, 19, 23, 27, 30, 33, 36, 39, 41];
export const cityIdx = (d) => Math.max(0, CITY_STOPS.filter((x) => x <= d).length - 1);
export const evolved = (c) => c.history.some((h) => h.period === c.period);
export const finished = (c) => c.period >= MAX_PERIOD && evolved(c);
/** One short line per stop on the timeline. */
export function miles(c) {
  const m = { [START_DAY]: '文明开局' };
  c.history.forEach((h) => {
    const name = (id) => (h.snapshot.find((r) => r.id === id) || { name: id }).name;
    m[h.day] = h.died.length ? `${name(h.died[0])}清盘` : h.born.length ? `${name(h.born[0])}诞生` : `第 ${h.period} 期`;
  });
  return m;
}

/** This period's questions (null in 第 1 期: the city's own three). */
let qcache = { n: 0, qs: null };
export function questions(c) {
  if (qcache.n !== c.period) qcache = { n: c.period, qs: periodQuestions(c.period) };
  return qcache.qs;
}

// --- roster ---------------------------------------------------------------------------------------
export const aliveOf = (list) => list.filter((r) => !r.died);
/** The city's institutions only (your organisations aside): what 清盘 / 复制 / 入场 count. */
export const instAlive = (list) => aliveOf(list).filter((r) => !isUser(r));
/** What a new period's runs take: the living institutions, without the book-keeping. */
export function rosterForRun(c) {
  return instAlive(c.roster).map(({ id, base, name, en, f, size, parent, outsider }) => ({ id, base, name, en, f, size, parent, outsider }));
}

/**
 * Every organisation you have (published ones and the demo template) has a seat in the
 * city: 100 capital, a plot in the 规矩区, and it wins or loses at 演化 like everyone else.
 * Returns true when the roster changed.
 */
export function syncUserOrgs(c, orgs) {
  let changed = false;
  orgs.forEach((o) => {
    const id = 'U:' + o.ontology_id;
    const r = c.roster.find((x) => x.id === id);
    if (r) { if (r.name !== o.name) { r.name = o.name; changed = true; } return; }
    const used = new Set(c.roster.filter(isUser).map((x) => x.plot));
    const pl = USER_PLOTS.find((x) => !used.has(x.id));
    c.roster.push({ id, kind: 'user', ontology_id: o.ontology_id, name: o.name, en: o.demo ? 'DEMO ORG' : 'YOUR ORG', demo: !!o.demo, f: null, size: 1, capital: RULES.start, gen: 1, parent: null, outsider: false, born: c.period, died: null, plot: pl ? pl.id : null, joins: 1 });
    changed = true;
  });
  if (changed) saveCiv(c);
  return changed;
}

/** A wound-up organisation of yours comes back with fresh capital. */
export function reenter(c, id) {
  const r = c.roster.find((x) => x.id === id && isUser(x) && x.died);
  if (!r) return false;
  r.died = null; r.capital = RULES.start; r.joins = (r.joins || 1) + 1; r.born = c.period;
  saveCiv(c);
  return true;
}
/** The roster at timeline stop i (0 = the start), and which period it closes (0 for the start). */
export function snapshotAt(c, i) {
  if (i <= 0 || !c.history.length) return { list: c.start, period: 0, h: null };
  const h = c.history[Math.min(i, c.history.length) - 1];
  return { list: h.snapshot, period: h.period, h };
}

// --- 演化 -----------------------------------------------------------------------------------------
/** An institution's bet on a question: its last position over the 20 days (none if it never acted). */
function betOf(p, id) {
  for (let d = 20; d >= 1; d--) {
    const x = dayPositions(p, d)[id];
    if (!x) return null;
    if (!x.quiet && !x.out) return { bin: x.bin, sign: x.sign };
  }
  return null;
}

/**
 * Settle the period: `ps` = its opened questions (period.js records with .sim and .settle).
 * Returns the history entry (or the existing one: evolving twice changes nothing).
 */
export function evolve(c, ps, bodies = {}) {
  const done = c.history.find((h) => h.period === c.period);
  if (done) return done;
  ps = ps.filter((p) => p.sim && p.settle);
  if (!ps.length) return null;
  const n = c.period;
  const alive = aliveOf(c.roster);
  const cap0 = Object.fromEntries(alive.map((r) => [r.id, r.capital]));
  const pnl = Object.fromEntries(alive.map((r) => [r.id, 0]));
  const trades = Object.fromEntries(alive.map((r) => [r.id, []]));

  ps.forEach((p) => {
    const actual = p.settle.actual;
    const odds = oddsAt(p, 20).map((x) => x / 100);
    const bins = shortBins(p);
    const bets = rosterOf(p).map(({ id }) => [id, betOf(p, id), formulaOf(p, id).size]);
    // your organisations bet by their own rules (period.js orgBet)
    alive.filter(isUser).forEach((r) => { const b = orgBet(p, bodies[r.ontology_id]); if (b) bets.push([r.id, b, b.size]); });
    bets.forEach(([id, bet, size]) => {
      if (!(id in cap0)) return;
      if (!bet || !size) return;
      const stake = cap0[id] * RULES.stake * size;
      const q = Math.min(0.97, Math.max(0.03, bet.sign > 0 ? odds[bet.bin] : 1 - odds[bet.bin]));
      const right = bet.sign > 0 ? actual === bet.bin : actual !== bet.bin;
      const win = right ? stake * (1 / q - 1) : -stake;
      pnl[id] += win;
      trades[id].push({ q: p.topic.question, bin: bins[bet.bin], short: bet.sign < 0, price: Math.round(q * 100), win: r1(win) });
    });
  });

  alive.forEach((r) => { r.capital = r1(r.capital + pnl[r.id]); });
  const ret = Object.fromEntries(alive.map((r) => [r.id, cap0[r.id] ? pnl[r.id] / cap0[r.id] : 0]));

  // 1 清盘
  const died = alive.filter((r) => r.capital < RULES.windUp).map((r) => { r.died = n; return r.id; });
  const used = new Set(instAlive(c.roster).map((r) => r.plot));
  const freePlot = () => { const pl = PLOTS.find((x) => !used.has(x.id)); if (pl) used.add(pl.id); return pl ? pl.id : null; };
  const r = rng(hashStr(`${n}|${ps.map((p) => p.id + ':' + p.settle.actual).join(',')}`));
  const born = [];

  // 2 复制变异: the best of the surviving institutions, if it made ≥ +15% (your
  //   organisations don't spawn: their rules are yours to change, not the city's)
  const best = instAlive(c.roster).sort((a, b) => ret[b.id] - ret[a.id])[0];
  if (best && ret[best.id] >= RULES.spawnAt && instAlive(c.roster).length < RULES.maxAlive) {
    const plot = freePlot();
    if (plot) {
      const gen = best.gen + 1;
      const root = best.name.replace(/\s+[IVX]+$/, '');
      let f = best.f, size = best.size, mutation;
      if (r() < 0.5) {
        const others = Object.keys(FORMULAS).filter((k) => k !== best.f);
        f = others[Math.floor(r() * others.length)];
        mutation = `公式从「${FORMULAS[best.f].name}」变成「${FORMULAS[f].name}」`;
      } else {
        const sizes = [0.5, 1, 2.5].filter((x) => x !== best.size);
        size = sizes[Math.floor(r() * sizes.length)];
        mutation = `仓位从${best.size > 1 ? '重仓' : best.size < 1 ? '轻仓' : '正常'}变成${size > 1 ? '重仓' : size < 1 ? '轻仓' : '正常'}`;
      }
      let id = `${best.base || best.id}-${n}`;
      while (c.roster.some((x) => x.id === id)) id += 'b';
      // a name nobody has had yet in this city (a wound-up 「趋势基金 II」 keeps its name)
      let g = gen;
      while (g < 12 && c.roster.some((x) => x.name === `${root} ${ROMAN[g]}`)) g++;
      c.roster.push({ id, base: best.base, name: `${root} ${ROMAN[g]}`, en: best.en, f, size, capital: RULES.spawnCapital, gen, parent: best.id, outsider: false, born: n, died: null, plot, mutation });
      born.push(id);
    }
  }

  // 3 新人入场
  while (instAlive(c.roster).length < RULES.minAlive) {
    const plot = freePlot();
    if (!plot) break;
    const taken = new Set(c.roster.map((x) => x.name));
    const pick = OUTSIDERS.find(([nm]) => !taken.has(nm)) || OUTSIDERS[Math.floor(r() * OUTSIDERS.length)];
    const keys = Object.keys(FORMULAS);
    const id = `X${n}${String.fromCharCode(97 + born.length)}`;
    c.roster.push({ id, base: null, name: taken.has(pick[0]) ? `${pick[0]} ${n}` : pick[0], en: pick[1], f: keys[Math.floor(r() * keys.length)], size: 1, capital: RULES.start, gen: 1, parent: null, outsider: true, born: n, died: null, plot });
    born.push(id);
  }

  const qs = ps.map((p) => ({
    id: p.id, title: p.topic.question, actual: shortBins(p)[p.settle.actual], top: shortBins(p)[argmax(p.sim.dist)],
    ai: accOf(p.settle.scores.brier), crowd: accOf(p.settle.scores.consensus), hit: !!p.settle.hit,
  }));
  const avg = (k) => Math.round(qs.reduce((s, q) => s + q[k], 0) / qs.length);
  const h = {
    period: n, day: START_DAY + n * PERIOD_DAYS, questions: qs, acc: avg('ai'), crowd: avg('crowd'),
    pnl: Object.fromEntries(Object.entries(pnl).map(([k, v]) => [k, r1(v)])),
    ret: Object.fromEntries(Object.entries(ret).map(([k, v]) => [k, Math.round(v * 1000) / 10])),
    trades, died, born, snapshot: copy(c.roster),
  };
  c.history.push(h);
  saveCiv(c);
  return h;
}

/** Into the next period (after 演化). */
export function advance(c) {
  if (!evolved(c) || c.period >= MAX_PERIOD) return false;
  c.period += 1;
  saveCiv(c);
  return true;
}

// --- reading the history ----------------------------------------------------------------------------
/** Cumulative result by formula over all periods (whoever traded with it at the time). */
export function formulaBoard(c) {
  const tot = {};
  c.history.forEach((h) => {
    Object.entries(h.pnl).forEach(([id, v]) => {
      const r = h.snapshot.find((x) => x.id === id);
      if (!r || isUser(r)) return;
      const k = r.f;
      tot[k] = tot[k] || { f: k, name: FORMULAS[k].name, pnl: 0, n: 0 };
      tot[k].pnl += v; tot[k].n += 1;
    });
  });
  return Object.values(tot).map((x) => ({ ...x, pnl: r1(x.pnl) })).sort((a, b) => b.pnl - a.pnl);
}

/** Headline numbers for the 文明报告. */
export function summary(c) {
  const all = c.roster.filter((r) => !isUser(r));
  const alive = aliveOf(all);
  const firstIds = new Set(c.start.map((r) => r.id));
  return {
    day: dayOf(c), periods: c.history.length, startN: c.start.length, aliveN: alive.length,
    diedN: all.filter((r) => r.died).length, bornN: all.filter((r) => r.born > 0).length,
    users: c.roster.filter(isUser),
    founders: alive.filter((r) => firstIds.has(r.id)),
    richest: alive.slice().sort((a, b) => b.capital - a.capital)[0] || null,
    oldestLine: alive.slice().sort((a, b) => b.gen - a.gen)[0] || null,
    acc: c.history.map((h) => h.acc), crowd: c.history.map((h) => h.crowd),
  };
}
