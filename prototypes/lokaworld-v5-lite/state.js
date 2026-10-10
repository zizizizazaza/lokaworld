// Shared state for the lite pages, so 世界 / 交易所 / 我的 agree with each other
// and survive reloads: your predictions, the results once a question is
// settled, and one Flux balance. No backend — it lives in this browser's
// localStorage and other open tabs follow via the 'storage' event.
//
// A prediction is { id, q: '1'|'2'|'3', bin: '大跌'…'大涨', amt, pay, src, at }.
//   src 'world'    — 站队 on the city's question card (10 Flux, one per question;
//                    changing side before settlement just moves it)
//   src 'exchange' — a bet in 交易所 · 题目市场 (any amount, can repeat)
// Balance = START_FLUX − Σ amt + Σ pay of correct predictions + invite rewards.

import { allRecords } from './invites.js';
import { periodMeta } from './civ-topics.js';

const KEY = 'loka.lite.state.v1';
export const START_FLUX = 2340;
export const BINS = ['大跌', '小跌', '小涨', '大涨'];

// The three demo questions, as the v5 pages define them (pf = AI odds in %, actual = settled bin).
export const QUESTIONS = {
  1: { title: 'AI Agent 这个月还会更火吗？', short: '「AI Agent」搜索热度', pf: [12, 23, 41, 24], actual: 2 },
  2: { title: 'AI 机房缺电，卖电的 Bloom Energy 这个月股价会涨吗？', short: 'Bloom Energy 股价', pf: [18, 20, 27, 35], actual: 3 },
  3: { title: 'USDC（一种稳定币）这个月会变多还是变少？', short: 'USDC 流通量', pf: [10, 28, 38, 24], actual: 1 },
};
const FIRST = JSON.parse(JSON.stringify(QUESTIONS));

/**
 * 文明演化: from 第 2 期 on the three questions are the period's own (civ-topics.js). The
 * object is updated in place so every page that imported QUESTIONS sees the same period.
 */
export function setPeriodQuestions(n) {
  const next = periodMeta(n) || FIRST;
  Object.keys(QUESTIONS).forEach((k) => { delete QUESTIONS[k]; });
  Object.assign(QUESTIONS, JSON.parse(JSON.stringify(next)));
}
try { const c = JSON.parse(localStorage.getItem('loka.lite.civ.v1') || 'null'); if (c && c.period > 1) setPeriodQuestions(c.period); } catch (e) { /* first visit */ }

function read() {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) || 'null');
    return v && Array.isArray(v.preds) ? { preds: v.preds, results: v.results || {} } : { preds: [], results: {} };
  } catch (e) { return { preds: [], results: {} }; }
}

const listeners = new Set();
function write(s) {
  try { localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) { /* private mode */ }
  listeners.forEach((fn) => fn());
}

/** Run fn when the state changes in this tab or another one. */
export function onChange(fn) {
  listeners.add(fn);
  window.addEventListener('storage', (e) => { if (e.key === KEY || e.key === 'loka.lite.invites.v1') fn(); });
}

export const preds = () => read().preds;
export const results = () => read().results;

/** Shares bought with amt Flux at the AI odds — what a correct prediction pays back. */
export function payFor(q, bin, amt) {
  const p = (QUESTIONS[q] ? QUESTIONS[q].pf[BINS.indexOf(bin)] : 25) / 100;
  return Math.floor(amt / Math.max(0.02, p));
}

export function latest(q) {
  const list = preds().filter((p) => p.q === String(q));
  return list.length ? list[list.length - 1] : null;
}

export function setWorldPick(q, bin) {
  const s = read();
  q = String(q);
  const mine = s.preds.find((p) => p.q === q && p.src === 'world');
  if (mine) {
    if (mine.bin === bin) return;
    mine.bin = bin;
    mine.pay = payFor(q, bin, mine.amt);
    mine.at = Date.now();
  } else {
    s.preds.push({ id: Math.random().toString(36).slice(2, 8), q, bin, amt: 10, pay: payFor(q, bin, 10), src: 'world', at: Date.now() });
  }
  write(s);
}

export function addExchangeBet(q, bin, amt, pay) {
  const s = read();
  s.preds.push({ id: Math.random().toString(36).slice(2, 8), q: String(q), bin, amt, pay, src: 'exchange', at: Date.now() });
  write(s);
}

export function setResult(q, bin) {
  const s = read();
  if (s.results[String(q)] === bin) return;
  s.results[String(q)] = bin;
  write(s);
}

/** 重置演示 in the city starts the period over: predictions and results go. */
export function resetPeriod() { write({ preds: [], results: {} }); }

export function outcome(p, res = results()) {
  const r = res[p.q];
  if (!r) return null;
  return r === p.bin ? 'hit' : 'miss';
}

export function balance() {
  const s = read();
  const spent = s.preds.reduce((n, p) => n + p.amt, 0);
  const won = s.preds.reduce((n, p) => n + (outcome(p, s.results) === 'hit' ? p.pay : 0), 0);
  const invites = allRecords().filter((r) => r.live).reduce((n, r) => n + (r.reward || 0), 0);
  return START_FLUX - spent + won + invites;
}

const fmt = (n) => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
const md = (ts) => { const d = new Date(ts); return String(d.getMonth() + 1).padStart(2, '0') + '/' + String(d.getDate()).padStart(2, '0'); };

// Synchronous helpers for the 我的 page component (build.mjs wires them into its
// render code). Rows follow that page's shape: [date, what, choice, status, Δ信用分, fingerprint].
function row(p, res) {
  const o = outcome(p, res);
  const what = (p.src === 'exchange' ? '交易所 · ' : '城市 · ') + (QUESTIONS[p.q] ? QUESTIONS[p.q].short : '第 ' + p.q + ' 题');
  return [md(p.at), what, p.bin, o === 'hit' ? '猜中' : o === 'miss' ? '猜错' : '待开奖', o === 'hit' ? '+10' : o === 'miss' ? '-6' : '—', o ? '0x' + p.id + '…' + p.q + 'a' : '0x—'];
}

window.LiteState = {
  betRows() { const s = read(); return s.preds.slice().reverse().map((p) => row(p, s.results)); },
  settleRows() { const s = read(); return s.preds.filter((p) => s.results[p.q]).reverse().map((p) => row(p, s.results)); },
  pendingRows() { const s = read(); return s.preds.filter((p) => !s.results[p.q]).reverse().slice(0, 3).map((p) => [QUESTIONS[p.q] ? QUESTIONS[p.q].short : '第 ' + p.q + ' 题', p.bin]); },
  balanceText() { return fmt(balance()); },
};
