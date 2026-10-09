// Keeps each lite page's component in step with the shared state (state.js).
// Loaded on world / exchange / me; picks its adapter from the page.
//
// It works through window.dcApp (the page component, exposed by support.js)
// and the 'dc:render' event, writing into the component's own state fields:
//   world:    Q[qid].bin / .stage / .day, settled   (the question card)
//   exchange: cash, qbets                           (题目市场 balance and bets)
//   me:       nothing — its render code reads window.LiteState (build.mjs)

import {
  BINS, QUESTIONS, preds, results, setWorldPick, addExchangeBet,
  setResult, resetPeriod, balance, onChange,
} from './state.js';

const app = () => window.dcApp;

// --- 世界 -------------------------------------------------------------------------
function world(comp) {
  let applying = false;
  let sawSettled = false;

  // shared state -> page: your 站队 on each question card, and settled questions.
  // Only city picks drive the card; 交易所 bets are separate bets (they show in
  // 交易所 and 我的, and count in the balance) — mirroring them onto the card would
  // read back as a new city pick.
  const apply = () => {
    const st = comp.state;
    const Q = { ...(st.Q || {}) };
    const res = results();
    let settled = !!st.settled;
    let changed = false;
    for (const q of Object.keys(QUESTIONS)) {
      const id = 'q' + q;
      const cur = Q[id] || {};
      const p = preds().find((x) => x.q === q && x.src === 'world');
      const patch = {};
      if (p && cur.bin !== BINS.indexOf(p.bin)) patch.bin = BINS.indexOf(p.bin);
      if (res[q] && cur.stage !== 'settled') { patch.stage = 'settled'; patch.day = 20; settled = true; }
      if (Object.keys(patch).length) { Q[id] = { ...cur, ...patch }; changed = true; }
    }
    if (!changed && settled === !!st.settled) return;
    applying = true;
    comp.setState({ Q, settled, guideOff: st.guideOff || settled });
    queueMicrotask(() => { applying = false; });
  };

  // page -> shared state: picks on the card, settlement, 重置演示
  document.addEventListener('dc:render', () => {
    if (applying) return;
    const st = comp.state;
    const Q = st.Q || {};
    if (sawSettled && !st.settled) { sawSettled = false; resetPeriod(); return; }
    if (st.settled) sawSettled = true;
    for (const q of Object.keys(QUESTIONS)) {
      const cur = Q['q' + q] || {};
      if (cur.bin !== undefined) {
        const mine = preds().find((p) => p.q === q && p.src === 'world');
        if (!mine || mine.bin !== BINS[cur.bin]) setWorldPick(q, BINS[cur.bin]);
      }
      if (st.settled && cur.stage === 'settled' && !results()[q]) setResult(q, BINS[QUESTIONS[q].actual]);
    }
  });

  onChange(() => { apply(); comp.setState({}); });
  apply();
  comp.setState({}); // re-render so the tray picks up the shared Flux balance
}

// --- 交易所 ------------------------------------------------------------------------
function exchange(comp) {
  let synced = 0; // how many qbets came from the shared state

  const apply = () => {
    const qbets = preds().map((p) => ({ q: '题目 ' + p.q, bin: p.bin, amt: p.amt, pay: p.pay }));
    synced = qbets.length;
    comp.setState({ cash: balance(), qbets });
  };

  document.addEventListener('dc:render', () => {
    const qb = comp.state.qbets || [];
    if (qb.length <= synced) return;
    const fresh = qb.slice(synced);
    synced = qb.length;
    for (const b of fresh) addExchangeBet(b.q.replace('题目 ', ''), b.bin, b.amt, b.pay);
  });

  onChange(apply);
  apply();
}

// --- 我的 ----------------------------------------------------------------------------
function me(comp) {
  const refresh = () => comp.setState({ liteRev: Date.now() });
  onChange(refresh);
  refresh();
}

const page = location.pathname.split('/').pop() || 'world.html';
const adapters = { 'world.html': world, 'exchange.html': exchange, 'me.html': me };
const start = () => { const comp = app(); const fn = adapters[page]; if (comp && fn) fn(comp); };
if (app()) start();
else document.addEventListener('dc:render', start, { once: true });
