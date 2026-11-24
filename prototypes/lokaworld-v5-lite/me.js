// 我的: the three tabs (我的局 · 组织 · 邀请, also reachable as me.html#runs / #org / #invite),
// the overview plate and the 我的局 list. 组织 is me-orgs.js, 邀请 is me-invites.js.

import { loadRuns, won, MODE, RUNS_KEY } from './runs.js';
import { myOrgs } from './ontology.js';
import { allRecords, onChange } from './invites.js';

const TABS = ['runs', 'org', 'invite'];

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

function when(ts) {
  const t = new Date(ts);
  const p = (n) => String(n).padStart(2, '0');
  return `${p(t.getMonth() + 1)}/${p(t.getDate())} ${p(t.getHours())}:${p(t.getMinutes())}`;
}

// --- tabs ---------------------------------------------------------------------------------
function show(tab, focus) {
  if (!TABS.includes(tab)) tab = 'runs';
  TABS.forEach((t) => {
    const on = t === tab;
    const b = document.getElementById('t-' + t);
    b.setAttribute('aria-selected', on ? 'true' : 'false');
    b.tabIndex = on ? 0 : -1;
    document.getElementById('p-' + t).hidden = !on;
    if (on && focus) b.focus();
  });
}
document.querySelectorAll('.me-tabs [role=tab]').forEach((b) => {
  b.addEventListener('click', () => { history.replaceState(null, '', '#' + b.dataset.tab); show(b.dataset.tab); });
  b.addEventListener('keydown', (e) => {
    const i = TABS.indexOf(b.dataset.tab);
    const d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
    if (!d) return;
    e.preventDefault();
    const next = TABS[(i + d + TABS.length) % TABS.length];
    history.replaceState(null, '', '#' + next);
    show(next, true);
  });
});
const fromHash = () => show(location.hash.slice(1));
window.addEventListener('hashchange', fromHash);
fromHash();

// --- overview plate -----------------------------------------------------------------------
function renderStats() {
  const runs = loadRuns();
  const sent = allRecords().filter((r) => r.live).length;
  const stats = [
    ['玩过的局', runs.length],
    ['赢下的局', runs.filter(won).length],
    ['我的组织', myOrgs().length],
    ['发出的挑战', sent],
  ];
  document.getElementById('me-stats').replaceChildren(...stats.map(([k, v]) => el('div', {}, el('dt', {}, k), el('dd', { class: 'r-num' }, v))));
}

// --- 我的局 ---------------------------------------------------------------------------------
function renderRuns() {
  const pane = document.getElementById('p-runs');
  const runs = loadRuns().slice().sort((a, b) => b.at - a.at);
  if (!runs.length) {
    pane.replaceChildren(el('div', { class: 'r-card pg-empty' },
      el('div', { class: 'pg-empty-n' }, el('b', {}, '0'), el('small', {}, 'GAMES')),
      el('div', { class: 'pg-empty-t' },
        el('b', {}, '还没玩过一局'),
        el('p', {}, '选一个剧本，当央行把经济救回来，或者当冲击让它崩得最快。你玩的每一局都会记在这里：哪个剧本、什么结局、用了几周。')),
      el('div', { class: 'pg-empty-a' },
        el('a', { class: 'r-btn r-y', href: 'map.html' }, '去模拟开一局 →'),
        el('a', { class: 'r-btn r-k', href: 'posts.html' }, '看别人怎么玩'))));
    return;
  }
  pane.replaceChildren(el('div', { class: 'r-card me-runs' },
    el('div', { class: 'me-runs-h' }, el('h2', { class: 'r-h' }, '我的局'), el('span', { class: 'pg-sub' }, `${runs.length} 局 · 赢下 ${runs.filter(won).length} 局`)),
    el('ol', { class: 'me-run-list' }, runs.map((r) => el('li', { class: 'me-run' + (won(r) ? ' win' : '') },
      el('span', { class: 'me-run-when' }, when(r.at)),
      el('span', { class: 'me-run-mode ' + r.mode }, MODE[r.mode] || r.mode),
      el('span', { class: 'me-run-t' }, el('b', {}, r.title || r.scenario), r.org ? el('small', {}, r.orgSurvived ? '带着组织 · 活下来了' : '带着组织 · 倒下了') : null),
      el('span', { class: 'me-run-end' }, r.ending),
      el('span', { class: 'me-run-w r-num' }, `${r.weeks} 周`))))));
}

function render() { renderStats(); renderRuns(); }
render();
onChange(renderStats);
window.addEventListener('storage', (e) => { if (e.key === RUNS_KEY || /^loka\.lite\./.test(e.key || '')) render(); });
