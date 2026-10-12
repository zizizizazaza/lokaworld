// 地球 Online — the civilisation on a map (map.html). A demo of the city's stage moved
// onto a map: the same data as world.html, so both pages show one civilisation.
//
//   institutions / your organisations → their headquarters city (civ.js roster)
//   this period's questions          → the place each one is about
//   positions while a question runs   → arcs from HQ to the question, by option
//   演化                               → capital, profit chips, ruins, descendants (dashed lineage)
//   timeline                          → 文明第 40 / 60 / … 天, each stop the city as it was
//
// Labels are HTML on top of the map; where places crowd they are pulled out to one side
// with leader lines (as in the 硅谷 AI 公司地图), recomputed on every camera move. The map
// UI follows 异环: 地图索引 on the right (region switch, category capsules, icon filter),
// a vertical zoom, this period's questions as cards along the bottom (车队挑战), the
// selected one as a poster on the left. Light by default; 夜间 is the 异环 black line art.

import { availableOrgs, simulate, seal, verify, worldPeriod, savePeriod, loadPeriods, deletePeriod, getPeriod, useVersion, LAYERS, VENDORS, FORMULAS } from './period.js';
import { dayPositions, oddsAt, shortBins, formulaOf, versionDelta } from './sandbox.js';
import {
  civ, dayOf, era, evolved, finished, stops as civStops, questions as civQuestions, rosterForRun, snapshotAt,
  aliveOf, isUser, instAlive, evolve, advance, syncUserOrgs, reenter, resetCiv, summary, formulaBoard, RULES, START_DAY, END_DAY,
} from './civ.js';
import { setPeriodQuestions, resetPeriod, setWorldPick, setResult, latest, balance, results, BINS as PICK_BINS } from './state.js';
import { FIRST_QS } from './map-questions.js';
import { createStage } from './map-stage.js';
import { createShare } from './map-share.js';
import { createGuide } from './map-guide.js';

// --- helpers -----------------------------------------------------------------------------------
const $ = (id) => document.getElementById(id);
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
const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));
const hash = (s) => { let h = 2166136261; for (const ch of s) h = Math.imul(h ^ ch.codePointAt(0), 16777619); return h >>> 0; };
const kin = (name) => `${name}${/[A-Za-z0-9]$/.test(name) ? ' ' : ''}的后代`;
const store = { get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* ignore */ } } };

// --- places ------------------------------------------------------------------------------------
const PLACES = {
  纽约: [-74.006, 40.713], 格林威治: [-73.628, 41.026], 波士顿: [-71.059, 42.360], 芝加哥: [-87.630, 41.878], 伦敦: [-0.128, 51.507],
  洛杉矶: [-118.244, 34.052], 首尔: [126.978, 37.567], 帕洛阿尔托: [-122.143, 37.442], 门洛帕克: [-122.182, 37.453],
  旧金山: [-122.419, 37.775], 圣何塞: [-121.886, 37.338], 圣克拉拉: [-121.955, 37.354], 库比蒂诺: [-122.032, 37.323], 山景城: [-122.084, 37.386], 洛斯加托斯: [-121.962, 37.236],
  香港: [114.169, 22.319], 东京: [139.692, 35.690], 迪拜: [55.271, 25.205], 苏黎世: [8.542, 47.377], 新加坡: [103.820, 1.352], 法兰克福: [8.682, 50.111], 悉尼: [151.209, -33.869], 多伦多: [-79.383, 43.653],
  上海: [121.474, 31.230], 深圳: [114.058, 22.543], 北京: [116.407, 39.904], 杭州: [120.155, 30.274],
  利雅得: [46.675, 24.714], 奥斯汀: [-97.743, 30.267], 新竹: [120.968, 24.814], 楚格: [8.517, 47.166], 圣地亚哥: [-70.669, -33.449], 雷德蒙德: [-122.122, 47.674],
  休斯敦: [-95.370, 29.760], 迈阿密: [-80.192, 25.762], 珀斯: [115.861, -31.951], 西雅图: [-122.332, 47.606], 圣萨尔瓦多: [-89.218, 13.693], 墨西哥城: [-99.133, 19.433],
  丹佛: [-104.990, 39.739], 圣保罗: [-46.633, -23.551],
};
// the city's nine institutions: where their headquarters are
const HQ = { BANK: '纽约', MER: '芝加哥', AUR: '伦敦', PRESS: '洛杉矶', STAR: '格林威治', CAFE: '波士顿', FARM: '首尔', LAB: '帕洛阿尔托', ZERO: '门洛帕克' };
const OUTSIDE = ['香港', '东京', '迪拜', '苏黎世', '新加坡', '法兰克福', '悉尼', '多伦多'];
const MINE = ['上海', '深圳', '北京', '杭州'];
// a question stands where it is about
const SITES = [[/AI Agent/, '旧金山'], [/Bloom/, '圣何塞'], [/USDC/, '纽约'], [/英伟达/, '圣克拉拉'], [/比特币/, '香港'], [/油价/, '利雅得'], [/特斯拉/, '奥斯汀'],
  [/黄金/, '伦敦'], [/ChatGPT/, '旧金山'], [/纳斯达克/, '纽约'], [/台积电/, '新竹'], [/以太坊/, '楚格'], [/苹果/, '库比蒂诺'], [/铜价/, '圣地亚哥'], [/Netflix/, '洛斯加托斯'],
  [/微软/, '雷德蒙德'], [/天然气/, '休斯敦'], [/Solana/, '迈阿密'], [/Meta/, '门洛帕克'], [/锂/, '珀斯'], [/AMD/, '圣克拉拉'], [/日元/, '东京'], [/亚马逊/, '西雅图'],
  [/USDT/, '圣萨尔瓦多'], [/谷歌/, '山景城'], [/白银/, '墨西哥城'], [/Coinbase/, '旧金山'], [/Palantir/, '丹佛'], [/咖啡/, '圣保罗']];
const SHORT1 = { q1: 'AI Agent 热度', q2: 'Bloom Energy 股价', q3: 'USDC 流通量' };
const siteOf = (QD) => { if (QD.site) return QD.site; const m = SITES.find(([re]) => re.test(QD.title)); return m ? m[1] : '纽约'; };
const specOf = (QD, k) => { const r = (QD.spec || []).find((x) => x[0] === k); return r ? r[1] : ''; };

// --- types (the index) ------------------------------------------------------------------------------
const TYPES = [
  { k: 'macro', name: '宏观 · 基本面', c: '#2E6BE6', f: ['fund'] },
  { k: 'trend', name: '趋势 · 动量', c: '#E8590C', f: ['trend'] },
  { k: 'hedge', name: '对冲 · 做空', c: '#D6336C', f: ['arb', 'short'] },
  { k: 'news', name: '消息 · 研究 · KOL', c: '#7048E8', f: ['relay', 'event', 'report'] },
  { k: 'retail', name: '散户 · 跟风', c: '#2B8A3E', f: ['follow'] },
  { k: 'tail', name: '冷门 · 早期 VC', c: '#0C8599', f: ['tail'] },
  { k: 'mine', name: '你的组织', c: '#111214' },
];
const SITE_TYPE = { k: 'site', name: '本期题目', c: '#FFD60A' };
const typeOf = (r) => (isUser(r) ? TYPES[6] : TYPES.find((t) => t.f && t.f.includes(r.f)) || TYPES[0]);
const BINS = ['大跌', '小跌', '小涨', '大涨'];
const BIN_C = ['#5F666E', '#2E8BC0', '#E0A800', '#E8590C'];

// --- themes: light (the v5 family) and night (the 异环 map: black, white line art) ---------------------
const THEMES = {
  light: { bg: '#F1F2F4', water: '#D3DEE8', coast: '#B4C2CF', waterway: '#C9D6E2', boundary: '#C3C8CE', label: '#8C939B', halo: '#F1F2F4', country: '#AEB4BA', sea: '#8FA3B6', road: '#E1E4E8', urban: '#E7E9EC', flowHalo: '#FFFFFF', mineDot: '#111214' },
  night: { bg: '#1B1D21', water: '#050506', coast: '#D9DDE2', waterway: '#1B1D21', boundary: '#2E3238', label: '#5F666E', halo: '#121316', country: '#4A5058', sea: '#3E4650', road: '#34383E', urban: '#1C1E22', flowHalo: '#0B0C0E', mineDot: '#FFD60A' },
};
let theme = document.documentElement.dataset.theme === 'night' ? 'night' : 'light';
const TH = () => THEMES[theme];

// --- state ---------------------------------------------------------------------------------------
const ORG_KEY = 'loka.lite.activeOrg.v1';
const ui = { sel: 'q1', run: null, view: null, panel: null, panelId: null, busy: false, camI: 0, items: [], toastT: 0, open: new Set(), hidden: new Set(), indexOpen: false, posterOpen: false };

// this period's questions: the city's three (or the period's own), plus the one you set (第 4 题)
const UQ_KEY = 'loka.lite.mapUserQ.v1';
let qsCache = { n: 0, raw: null, qs: null };
function QS() {
  const n = civ().period;
  const raw = store.get(UQ_KEY);
  if (qsCache.n !== n || qsCache.raw !== raw || !qsCache.qs) {
    const qs = JSON.parse(JSON.stringify(civQuestions(civ()) || FIRST_QS));
    let u = null;
    try { u = JSON.parse(raw || 'null'); } catch (e) { u = null; }
    if (u && u.period === n && u.qd) qs.q4 = u.qd;
    qsCache = { n, raw, qs };
  }
  return qsCache.qs;
}

/** 出题 → this period's 第 4 题, built the way the city builds a question you set. */
function submitQuestion(d) {
  const txt = d.title;
  let h = 7;
  for (let i = 0; i < txt.length; i++) h = (h * 31 + txt.charCodeAt(i)) >>> 0;
  const pf = [[14, 26, 38, 22], [20, 30, 28, 22], [12, 20, 30, 38], [30, 34, 22, 14]][h % 4];
  const top = pf.indexOf(Math.max(...pf));
  const actual = h % 3 === 0 ? (top + 1) % 4 : top;
  const hit = actual === top;
  const br = pf.reduce((a, x, i) => a + (x / 100 - (i === actual ? 1 : 0)) ** 2, 0);
  const m = SITES.find(([re]) => re.test(txt));
  const due = (civQuestions(civ()) || {}).q1 ? civQuestions(civ()).q1.due : '2026-11-01';
  const qd = {
    title: txt, short: d.name.replace(/\s*·\s*月度变动$/, '').slice(0, 12), pf, actual, hit, brier: br.toFixed(2), cons: (hit ? br + 0.06 : br - 0.05).toFixed(2),
    hash: (h.toString(16) + 'a3f9c0d1e2b47586').slice(0, 16), mine: true, bins: d.bins, site: m ? m[1] : '上海', due,
    spec: [['看什么', d.name], ['数据从哪来', d.src[0]], ['怎么算', d.src[1]], ['哪天开奖', String(due).slice(5).replace('-', '/')], ['四个选项', d.bins.join(' · ')], ['为啥问', d.why || '出题人未填写']],
    ev: [[0, '你出的题规则已锁定，开奖前谁都改不了。'], [1, 'D1 相关消息，研究所和宏观基金先知道了。'], [4, 'D4 研究所出报告，亮出了自己的看法。'], [7, 'D7 KOL 把报告简化、夸大后转发了出去。'], [11, 'D11 散户最后才看到，追热点的那群人跟了进来。'], [15, 'D15 套利基金：「你们想多了。」它反着下单。'], [20, 'D20 收盘：把这 20 天重演 200 遍取平均，四个选项的可能性出来了。']],
    attrLabel: '', aTitle: '', aLayer: hit ? '' : '行为', aText: hit ? '' : '大多数 AI 对这条消息反应过度了：KOL 一放大，散户全挤到了同一个选项上。',
  };
  store.set(UQ_KEY, JSON.stringify({ period: civ().period, qd }));
  ui.sel = 'q4';
  ui.posterOpen = true;
  map.flyTo({ center: PLACES[qd.site], zoom: Math.max(map.getZoom(), 3.4), duration: 900 });
  render();
  toastText('出题成功：你的题作为第 4 题进入本期，点「开始推演」看 AI 们怎么判断');
}

/** Opened questions settle your 站队 (state.js keeps the picks per question number). */
function markResults() {
  const done = results();
  Object.entries(QS()).forEach(([qid, QD]) => {
    const p = mirrorOf(qid, QD);
    const n = qid.slice(1);
    if (p && p.settle && !done[n]) { setResult(n, PICK_BINS[p.settle.actual]); if (latest(n) && share) setTimeout(() => share.afterSettle(qid), 900); }
  });
}

const shortOf = (qid, QD) => QD.short || SHORT1[qid] || QD.title;
let pcache = { raw: undefined, list: [] };
function periods() {
  const raw = store.get('loka.lite.periods.v1');
  if (raw !== pcache.raw) pcache = { raw, list: loadPeriods() };
  return pcache.list;
}
const mirrorOf = (qid, QD) => periods().find((p) => p.world && p.world.qid === qid && p.world.hash === QD.hash) || null;
function activeOrg() {
  const orgs = availableOrgs();
  const id = store.get(ORG_KEY) || '';
  return orgs.find((o) => o.ontology_id === id) || orgs[0];
}
async function ensureMirror(qid, QD) {
  let p = mirrorOf(qid, QD);
  if (p) return p;
  p = await worldPeriod(qid, QD, activeOrg(), rosterForRun(civ()));
  savePeriod(p);
  return p;
}
function stageOf(qid) {
  if (ui.run && ui.run.qid === qid) return 'sim';
  const QD = QS()[qid];
  const p = QD ? mirrorOf(qid, QD) : null;
  if (!p || !p.sim) return 'idle';
  return p.settle ? 'settled' : p.envelope ? 'sealed' : 'done';
}

/** Where an institution stands: its HQ city; descendants a little east of their parent. */
function placeOf(r, list, users, depth = 0) {
  if (isUser(r)) { const i = users.indexOf(r); return { ll: PLACES[MINE[i % MINE.length]], city: MINE[i % MINE.length] }; }
  if (r.parent && depth < 12) {
    const par = list.find((x) => x.id === r.parent);
    const b = par ? placeOf(par, list, users, depth + 1) : { ll: PLACES['纽约'], city: '纽约' };
    return { ll: [b.ll[0] + 1.3, b.ll[1] - 0.8], city: b.city };
  }
  if (r.outsider) { const c = OUTSIDE[hash(r.id) % OUTSIDE.length]; return { ll: PLACES[c], city: c }; }
  const c = HQ[r.base] || '纽约';
  return { ll: PLACES[c], city: c };
}

// --- the map -------------------------------------------------------------------------------------
const CAMS = [['全球', [-38, 30], 1.5], ['北美', [-98, 39], 3.1], ['湾区', [-122.1, 37.5], 8.3], ['美东', [-73.4, 41.3], 6.4], ['欧洲', [6, 49], 3.7], ['亚洲', [118, 28], 3.1]];
const narrow = innerWidth < 900;
const map = new maplibregl.Map({
  container: 'map',
  style: 'https://tiles.openfreemap.org/styles/positron',
  center: CAMS[0][1], zoom: CAMS[0][2] - (narrow ? 0.7 : 0), minZoom: 0.6, maxZoom: 11,
  attributionControl: { compact: true }, renderWorldCopies: false, dragRotate: false, pitchWithRotate: false,
  localIdeographFontFamily: '"PingFang SC", "Noto Sans SC", "Microsoft YaHei", sans-serif',
});
map.touchZoomRotate.disableRotation();
// one copy of the world, never narrower than the screen (no blank sides, no repeated continents)
const fitMinZoom = () => map.setMinZoom(Math.max(0, Math.log2(innerWidth / 512)));
fitMinZoom();
// 全球: frame the Americas to East Asia in the space between the left column and the index
const WORLD_BOUNDS = [[-128, 4], [142, 62]];
const worldPad = () => (innerWidth < 900 ? { top: 110, bottom: 190, left: 20, right: 20 } : { top: 120, bottom: 150, left: 120, right: 120 });
function frameWorld(duration = 0) { map.fitBounds(WORLD_BOUNDS, { padding: worldPad(), duration }); }
frameWorld();

// --- 入场: a loading cover while the tiles come in, then the city's black/yellow wipe, a
// camera fly-in from far out and the HUD sliding in. The full version once per session; on
// later visits only the wipe (the cover still hides the raw basemap while it loads).
const intro = (() => {
  const box = $('mp-intro');
  if (!box) return { done: Promise.resolve() };
  const quick = document.documentElement.classList.contains('mi-quick');
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const cv = civ();
  $('mi-day').textContent = `文明第 ${dayOf(cv)} 天 · 第 ${cv.period} 期 · ${era(dayOf(cv))}`;
  const lines = ['连接地图…', '载入城里的机构…', '对齐文明时钟…', '打开本期题目…'];
  let k = 0, pct = 0;
  const bar = $('mi-bar');
  const tick = setInterval(() => {
    pct = Math.min(88, pct + 6 + Math.random() * 10);
    bar.style.width = pct + '%';
    if (pct > (k + 1) * 22 && k < lines.length - 1) $('mi-s').textContent = lines[++k];
  }, 160);
  // start far out; the fly-in lands on the framed world
  const home = { center: map.getCenter(), zoom: map.getZoom() };
  if (!still) map.jumpTo({ center: [home.center.lng + 40, home.center.lat + 8], zoom: Math.max(map.getMinZoom(), home.zoom - 0.6) });
  const loaded = new Promise((ok) => { map.once('idle', ok); setTimeout(ok, 5000); });
  const minShow = new Promise((ok) => setTimeout(ok, quick || still ? 250 : 1300));
  const done = Promise.all([loaded, minShow]).then(() => new Promise((ok) => {
    clearInterval(tick);
    bar.style.width = '100%';
    $('mi-s').textContent = '进入地球 Online';
    try { sessionStorage.setItem('loka.lite.mapIntro', '1'); } catch (e) { /* ignore */ }
    setTimeout(() => {
      box.classList.add('go');                        // the wipe sweeps, the cover fades under it
      document.body.classList.add('mi-enter');        // the HUD slides in
      if (!still) map.flyTo({ center: home.center, zoom: home.zoom, duration: 1600, essential: true, curve: 1.2 });
      setTimeout(() => { box.remove(); ok(); }, still ? 200 : 1300);
      setTimeout(() => document.body.classList.remove('mi-enter'), 2200);
    }, quick || still ? 0 : 280);
  }));
  return { done };
})();
window.__map = map;
let ready = false;

function tuneBasemap() {
  const T = TH();
  const setP = (id, k, v) => { try { map.setPaintProperty(id, k, v); } catch (e) { /* ignore */ } };
  const setL = (id, k, v) => { try { map.setLayoutProperty(id, k, v); } catch (e) { /* ignore */ } };
  const zone = (id, lo) => { try { map.setLayerZoomRange(id, lo, 24); } catch (e) { /* ignore */ } };
  const zhFirst = ['let', 'z', ['to-string', ['get', 'name:zh']], ['let', 'i', ['index-of', ';', ['var', 'z']], ['case', ['>', ['var', 'i'], 0], ['slice', ['var', 'z'], 0, ['var', 'i']], ['var', 'z']]]];
  const zh = ['case', ['has', 'name:zh-Hans'], ['get', 'name:zh-Hans'], ['has', 'name:zh'], zhFirst, ['coalesce', ['get', 'name:latin'], ['get', 'name']]];
  for (const l of map.getStyle().layers) {
    const id = l.id;
    if (id === 'coast' || id === 'lineage' || /^flows/.test(id)) continue;
    if (l.type === 'background') setP(id, 'background-color', T.bg);
    else if (id === 'water' || (l.type === 'fill' && /water/.test(id))) setP(id, 'fill-color', T.water);
    // city blocks: the grey patches of 异环's map, only when close
    else if (l.type === 'fill' && /^landuse_residential|^landuse/.test(id)) { setL(id, 'visibility', 'visible'); setP(id, 'fill-color', T.urban); setP(id, 'fill-opacity', 1); zone(id, 6.5); }
    else if (/^(landcover|park|building|aeroway|road_area)/.test(id)) setL(id, 'visibility', 'none');
    // streets: thin line art, only when close
    else if (l.type === 'line' && /^(highway|road|tunnel|bridge)/.test(id)) { setL(id, 'visibility', 'visible'); setP(id, 'line-color', T.road); zone(id, 7.5); }
    else if (/^(railway)/.test(id)) setL(id, 'visibility', 'none');
    else if (/waterway/.test(id)) setP(id, 'line-color', T.waterway);
    else if (/^boundary/.test(id)) { setP(id, 'line-color', T.boundary); if (/disputed|_3|_4/.test(id)) setL(id, 'visibility', 'none'); }
    else if (l.type === 'symbol') {
      setL(id, 'text-field', zh);
      setP(id, 'text-color', T.label);
      setP(id, 'text-halo-color', T.halo); setP(id, 'text-halo-width', 1.2);
      if (/country/.test(id)) { setL(id, 'text-letter-spacing', 0.3); setP(id, 'text-color', T.country); zone(id, 3); }
      else if (/water_name|ocean|sea/.test(id)) setP(id, 'text-color', T.sea);
      else if (/place_city/.test(id)) zone(id, 5.5);
      else setL(id, 'visibility', 'none');
    }
  }
  if (map.getLayer('coast')) setP('coast', 'line-color', T.coast);
  if (map.getLayer('flows-halo')) setP('flows-halo', 'line-color', T.flowHalo);
}

map.on('style.load', () => {
  const firstSymbol = (map.getStyle().layers.find((l) => l.type === 'symbol') || {}).id;
  // coastline as line art (the 异环 look at night, a soft edge by day)
  try {
    // from zoom 2: further out the water polygons' edges along ±180° would show as seams
    map.addLayer({ id: 'coast', type: 'line', source: 'openmaptiles', 'source-layer': 'water', minzoom: 2, filter: ['!=', ['get', 'class'], 'river'], paint: { 'line-color': TH().coast, 'line-width': ['interpolate', ['linear'], ['zoom'], 2, 0.6, 8, 1.4] } }, firstSymbol);
  } catch (e) { /* the style has no openmaptiles source: no coastline */ }
  tuneBasemap();
  const empty = { type: 'FeatureCollection', features: [] };
  map.addSource('lineage', { type: 'geojson', data: empty });
  map.addSource('flows', { type: 'geojson', data: empty });
  map.addLayer({ id: 'lineage', type: 'line', source: 'lineage', paint: { 'line-color': '#FF3D8B', 'line-width': 1.4, 'line-dasharray': [2, 2], 'line-opacity': 0.7 } });
  map.addLayer({ id: 'flows-halo', type: 'line', source: 'flows', layout: { 'line-cap': 'round' }, paint: { 'line-color': TH().flowHalo, 'line-width': ['+', ['get', 'w'], 2.5], 'line-opacity': ['*', ['get', 'op'], 0.9] } });
  map.addLayer({ id: 'flows', type: 'line', source: 'flows', filter: ['==', ['get', 'short'], 0], layout: { 'line-cap': 'round' }, paint: { 'line-color': ['get', 'color'], 'line-width': ['get', 'w'], 'line-opacity': ['get', 'op'] } });
  map.addLayer({ id: 'flows-short', type: 'line', source: 'flows', filter: ['==', ['get', 'short'], 1], paint: { 'line-color': ['get', 'color'], 'line-width': ['get', 'w'], 'line-opacity': ['get', 'op'], 'line-dasharray': [1.5, 1.5] } });
  ready = true;
  render();
});
map.on('move', () => schedule());
map.on('moveend', () => { if (ui.indexOpen) renderIndex(); });
map.on('resize', () => { fitMinZoom(); ui.items.forEach((it) => { it.w = 0; }); schedule(); });

function setTheme(name) {
  theme = name;
  document.documentElement.dataset.theme = name === 'night' ? 'night' : '';
  if (name !== 'night') delete document.documentElement.dataset.theme;
  store.set('loka.lite.mapTheme', name);
  if (ready) tuneBasemap();
  render();
}

/**
 * A great-circle arc as a MultiLineString: one copy of the world is drawn, so a route
 * across the Pacific is cut at ±180° — it leaves at one edge and comes back at the other.
 */
function arc(a, b, n = 48) {
  const R = Math.PI / 180;
  const v = ([lng, lat]) => [Math.cos(lat * R) * Math.cos(lng * R), Math.cos(lat * R) * Math.sin(lng * R), Math.sin(lat * R)];
  const A = v(a), B = v(b);
  const d = Math.acos(Math.max(-1, Math.min(1, A[0] * B[0] + A[1] * B[1] + A[2] * B[2])));
  if (d < 1e-6) return { type: 'MultiLineString', coordinates: [[a, b]] };
  const pts = [];
  for (let i = 0; i <= n; i++) {
    const t = i / n;
    const s1 = Math.sin((1 - t) * d) / Math.sin(d), s2 = Math.sin(t * d) / Math.sin(d);
    const x = s1 * A[0] + s2 * B[0], y = s1 * A[1] + s2 * B[1], z = s1 * A[2] + s2 * B[2];
    pts.push([Math.atan2(y, x) / R, Math.atan2(z, Math.sqrt(x * x + y * y)) / R]);
  }
  const parts = [[pts[0]]];
  for (let i = 1; i < pts.length; i++) {
    const [x0, y0] = pts[i - 1];
    const [x1, y1] = pts[i];
    if (Math.abs(x1 - x0) > 180) {
      // crossing ±180: finish this part at the edge, start the next one at the other edge
      const edge = x0 > 0 ? 180 : -180;
      const x1u = x1 + (x0 > 0 ? 360 : -360);
      const f = (edge - x0) / (x1u - x0);
      const ym = y0 + (y1 - y0) * f;
      parts[parts.length - 1].push([edge, ym]);
      parts.push([[-edge, ym]]);
    }
    parts[parts.length - 1].push(pts[i]);
  }
  return { type: 'MultiLineString', coordinates: parts.filter((q) => q.length > 1) };
}

// --- render: labels, arcs, HUD ---------------------------------------------------------------------
function viewOf(cv) {
  const S = civStops(cv);
  const last = S.length - 1;
  const i = ui.view == null || ui.view >= last ? last : ui.view;
  return { S, i, replay: i < last };
}
/** Everything one render needs, computed once. */
function scene() {
  const cv = civ();
  const vw = viewOf(cv);
  const lastH = cv.history[cv.history.length - 1] || null;
  const snap = vw.replay ? snapshotAt(cv, vw.i) : { list: cv.roster, period: cv.history.length, h: lastH };
  const justEv = !vw.replay && evolved(cv);
  const qs = QS();
  const selQD = qs[ui.sel];
  const p = selQD ? mirrorOf(ui.sel, selQD) : null;
  const st = stageOf(ui.sel);
  const day = ui.run ? Math.max(1, ui.run.day) : 20;
  const live = !vw.replay && !justEv && p && p.sim && st !== 'idle';
  return { cv, vw, snap, justEv, qs, selQD, p, st, day, live, pos: live ? dayPositions(p, day) : {}, list: snap.list.filter((r) => !r.died || r.died === snap.period), users: snap.list.filter(isUser) };
}

function render() {
  markResults();
  const cv = civ();
  syncUserOrgs(cv, availableOrgs());
  const sc = scene();
  const { vw, snap, justEv, qs, selQD, p, st, live, pos, list, users } = sc;
  const showPnl = !!snap.h && (vw.replay || justEv);
  const top = Math.max(RULES.start, ...aliveOf(snap.list).map((r) => r.capital));
  const items = [];

  list.forEach((r) => {
    const T = typeOf(r);
    if (ui.hidden.has(T.k)) return;
    const at = placeOf(r, snap.list, users);
    const x = pos[r.id];
    const dead = !!r.died;
    const isNew = !dead && r.born > 0 && r.born === snap.period && !isUser(r);
    const pn = showPnl ? snap.h.pnl[r.id] : null;
    const state = dead ? 'dead' : !live || isUser(r) ? '' : !x ? 'dim' : x.out ? 'dim' : (x.quiet ? 'quiet' : 'act');
    const root = r.name.replace(/\s+[IVX]+$/, '');
    const roman = (r.name.match(/\s([IVX]+)$/) || [])[1];
    const parent = r.parent ? (snap.list.find((y) => y.id === r.parent) || { name: r.parent }).name : '';
    const line = isUser(r) ? `你的组织 · ${at.city}` : r.parent ? `${kin(parent)} · ${at.city}` : r.outsider ? `外来者 · ${at.city}` : `${at.city} · ${(FORMULAS[r.f] || FORMULAS.fund).name}`;
    const em = dead ? `已清盘 · 第 ${r.died} 期` : x && !x.out ? x.text : `资金 ${Math.round(r.capital)}`;
    const node = el('button', { type: 'button', class: `mk org ${isUser(r) ? 'mine ' : ''}${state}${isNew ? ' new' : ''}${ui.panel === 'org' && ui.panelId === r.id ? ' sel' : ''}`, style: `--c:${T.c === '#111214' && theme === 'night' ? '#FFD60A' : T.c}`, 'aria-label': `${r.name}：${em}`, onclick: () => openPanel('org', r.id) },
      el('span', { class: 'mk-badge', 'aria-hidden': 'true' }, isUser(r) ? '◆' : root.trim()[0], roman ? el('small', {}, roman) : null),
      el('span', { class: 'mk-txt' },
        el('b', {}, r.name, isNew ? el('i', { class: 'mk-new' }, 'NEW') : null),
        el('small', {}, line),
        el('em', {}, em),
        dead ? null : el('span', { class: 'mk-cap' }, el('i', { style: `width:${Math.max(4, Math.min(100, (r.capital / top) * 100))}%` }))),
      pn ? el('span', { class: 'mk-pnl ' + (pn > 0 ? 'up' : 'down') }, (pn > 0 ? '+' : '') + Math.round(pn)) : null);
    items.push({ id: r.id, ll: at.ll, el: node, color: isUser(r) ? TH().mineDot : T.c, kind: isUser(r) ? 'mine' : 'org', dead, act: state === 'act' });
  });

  if (!vw.replay && !ui.hidden.has('site')) {
    Object.entries(qs).forEach(([qid, QD], i) => {
      const s = stageOf(qid);
      const node = el('button', { type: 'button', class: `mk site ${s}${ui.sel === qid ? ' sel' : ''}`, 'aria-label': `第 ${i + 1} 题：${QD.title}，${stageLine(qid, QD, s)}`, onclick: () => selectQ(qid, true) },
        el('span', { class: 'mk-site' }, el('span', { class: 'mk-no' }, i + 1), el('span', {}, el('b', {}, shortOf(qid, QD)), ' ', el('em', {}, stageLine(qid, QD, s)))));
      items.push({ id: 'site:' + qid, ll: PLACES[siteOf(QD)], el: node, color: '#FFD60A', kind: 'site', stage: s, sel: ui.sel === qid });
    });
  }
  $('ov-labels').replaceChildren(...items.map((it) => it.el));
  ui.items = items;

  // positions as arcs, HQ → the selected question
  if (ready) {
    const feats = [];
    if (live && selQD && !ui.hidden.has('site')) {
      const site = PLACES[siteOf(selQD)];
      list.forEach((r) => {
        const x = pos[r.id];
        if (!x || x.quiet || x.out || isUser(r) || ui.hidden.has(typeOf(r).k)) return;
        const size = formulaOf(p, r.id).size || 1;
        feats.push({ type: 'Feature', properties: { color: BIN_C[x.bin], w: 1.2 + 1.3 * size, op: sc.st === 'sim' ? 0.9 : 0.55, short: x.sign < 0 ? 1 : 0 }, geometry: arc(placeOf(r, snap.list, users).ll, site) });
      });
      const me = users.find((u) => u.ontology_id === (p.org || {}).ontology_id && !u.died);
      if (me && p.sim && !ui.hidden.has('mine')) feats.push({ type: 'Feature', properties: { color: BIN_C[p.sim.heavy], w: 3, op: sc.st === 'sim' ? 0.95 : 0.6, short: 0 }, geometry: arc(placeOf(me, snap.list, users).ll, site) });
    }
    map.getSource('flows').setData({ type: 'FeatureCollection', features: feats });
    const lin = snap.list.filter((r) => r.parent && !r.died && !ui.hidden.has(typeOf(r).k)).map((r) => {
      const par = snap.list.find((x) => x.id === r.parent);
      return par ? { type: 'Feature', properties: {}, geometry: arc(placeOf(par, snap.list, users).ll, placeOf(r, snap.list, users).ll, 16) } : null;
    }).filter(Boolean);
    map.getSource('lineage').setData({ type: 'FeatureCollection', features: lin });
  }

  renderTitle(sc);
  renderTools();
  renderIndex(sc);
  renderPoster(sc);
  renderCards(sc);
  renderCta(sc);
  renderPanel();
  if (stage) stage.tick();
  schedule();
}

/** One line on a question: where it stands now. */
function stageLine(qid, QD, s) {
  const pp = mirrorOf(qid, QD);
  const bins = pp ? shortBins(pp) : BINS;
  if (s === 'sim') return `预演第 ${dayOf(civ()) + ui.run.day} 天`;
  if (s === 'done' || s === 'sealed') { const o = oddsAt(pp, 20); const b = o.indexOf(Math.max(...o)); return `${bins[b]} ${o[b]}% · ${s === 'done' ? '待锁定' : '已锁进保险箱'}`; }
  if (s === 'settled') return `开出「${bins[pp.settle.actual]}」· ${pp.settle.hit ? 'AI 猜中' : 'AI 没猜中'}`;
  return '待推演';
}

// --- label layout with leader lines -------------------------------------------------------------------
let raf = 0;
function schedule() { if (!raf) raf = requestAnimationFrame(() => { raf = 0; layout(); }); }
function layout() {
  const W = innerWidth, H = innerHeight;
  // far out, labels drop their second line and capital bar (one line each, like the 硅谷 map)
  const compact = map.getZoom() < 3.2;
  const box = $('ov-labels');
  if (box.classList.contains('compact') !== compact) { box.classList.toggle('compact', compact); ui.items.forEach((it) => { it.w = 0; }); }
  const svg = $('ov-svg');
  const pts = [];
  ui.items.forEach((it) => {
    if (!it.w) { it.w = it.el.offsetWidth; it.h = it.el.offsetHeight; }
    const q = map.project(it.ll);
    const on = q.x > -30 && q.x < W + 30 && q.y > -30 && q.y < H + 30;
    it.el.style.visibility = on ? '' : 'hidden';
    if (on) pts.push({ it, x: q.x, y: q.y });
  });
  // the HUD: labels keep out of it
  const zones = ['mp-title', 'mp-tools', 'mp-acts', 'mp-index', 'mp-poster', 'mp-cards', 'mp-cta', 'mp-panel']
    .map((id) => $(id)).filter((n) => n && n.childElementCount && n.getClientRects().length)   // fixed elements have no offsetParent
    .map((n) => n.getBoundingClientRect()).filter((r) => r.width && r.height)
    .map((r) => ({ x: r.left - 6, y: r.top - 6, w: r.width + 12, h: r.height + 12 }));
  const hits = (x, y, w, h) => zones.filter((z) => x < z.x + z.w && x + w > z.x && y < z.y + z.h && y + h > z.y).length;
  // clusters: points closer than R on screen share one column of labels
  const R = 46;
  const parent = pts.map((_, i) => i);
  const find = (i) => (parent[i] === i ? i : (parent[i] = find(parent[i])));
  for (let i = 0; i < pts.length; i++) for (let j = i + 1; j < pts.length; j++) if (Math.hypot(pts[i].x - pts[j].x, pts[i].y - pts[j].y) < R) parent[find(i)] = find(j);
  const groups = {};
  pts.forEach((p, i) => { (groups[find(i)] = groups[find(i)] || []).push(p); });
  const placed = [];
  const column = (g, side) => {
    const gap = 6;
    const cy = g.reduce((s, p) => s + p.y, 0) / g.length;
    const total = g.reduce((s, p) => s + p.it.h, 0) + gap * (g.length - 1);
    const pad = g.length === 1 ? 16 : 54;
    const edge = side === 'l' ? Math.min(...g.map((p) => p.x)) - pad : Math.max(...g.map((p) => p.x)) + pad;
    let y = g.length === 1 ? g[0].y - g[0].it.h / 2 : cy - total / 2;
    return g.map((p) => { const o = { p, side, lx: side === 'l' ? edge - p.it.w : edge, ly: y }; y += p.it.h + gap; return o; });
  };
  const cost = (col) => col.reduce((s, o) => s + hits(o.lx, o.ly, o.p.it.w, o.p.it.h) * 10 + (o.lx < 8 || o.lx + o.p.it.w > W - 8 ? 5 : 0), 0);
  Object.values(groups).forEach((g) => {
    g.sort((a, b) => a.y - b.y || a.x - b.x);
    const cx = g.reduce((s, p) => s + p.x, 0) / g.length;
    const first = g.length === 1 ? 'r' : cx < W / 2 ? 'l' : 'r';
    const a = column(g, first);
    const b = column(g, first === 'l' ? 'r' : 'l');
    placed.push(...(cost(b) < cost(a) ? b : a));
  });
  // push overlapping labels apart (top to bottom); a label still inside the HUD drops below it
  placed.sort((a, b) => a.ly - b.ly);
  for (let pass = 0; pass < 3; pass++) {
    for (let i = 0; i < placed.length; i++) {
      const b = placed[i];
      for (let j = 0; j < i; j++) {
        const a = placed[j];
        const ox = Math.min(a.lx + a.p.it.w, b.lx + b.p.it.w) - Math.max(a.lx, b.lx);
        const oy = Math.min(a.ly + a.p.it.h, b.ly + b.p.it.h) - Math.max(a.ly, b.ly);
        if (ox > 0 && oy > 0) b.ly = a.ly + a.p.it.h + 4;
      }
      zones.forEach((z) => {
        if (b.lx < z.x + z.w && b.lx + b.p.it.w > z.x && b.ly < z.y + z.h && b.ly + b.p.it.h > z.y) {
          const below = z.y + z.h + 2;
          if (below + b.p.it.h < H - 8 && below - b.ly < 160) b.ly = below;
          else b.lx = b.side === 'l' ? z.x + z.w + 2 : z.x - b.p.it.w - 2;
        }
      });
    }
  }
  const paths = [];
  placed.forEach((o) => {
    o.lx = Math.max(8, Math.min(W - o.p.it.w - 8, o.lx));
    o.ly = Math.max(8, Math.min(H - o.p.it.h - 8, o.ly));
    o.p.it.el.style.transform = `translate(${Math.round(o.lx)}px, ${Math.round(o.ly)}px)`;
    const ax = o.side === 'l' ? o.lx + o.p.it.w + 2 : o.lx - 2;
    const ay = o.ly + o.p.it.h / 2;
    const bx = o.side === 'l' ? ax + 10 : ax - 10;
    paths.push(`M${o.p.x.toFixed(1)} ${o.p.y.toFixed(1)}L${bx.toFixed(1)} ${ay.toFixed(1)}L${ax.toFixed(1)} ${ay.toFixed(1)}`);
  });
  const kids = [sv('path', { class: 'ld', d: paths.join('') })];
  placed.forEach(({ p: { it, x, y } }) => {
    if (it.kind === 'site') {
      if (it.stage === 'sealed' || it.stage === 'sim') kids.push(sv('circle', { class: 'ring', cx: x, cy: y, r: 8 }));
      if (it.sel) kids.push(sv('circle', { class: 'ring sel', cx: x, cy: y, r: 9 }));
      kids.push(sv('rect', { class: 'dot site', x: x - 5, y: y - 5, width: 10, height: 10, fill: '#FFD60A', transform: `rotate(45 ${x} ${y})` }));
    } else {
      if (it.act) kids.push(sv('circle', { class: 'ring', cx: x, cy: y, r: 7 }));
      kids.push(sv('circle', { class: 'dot' + (it.dead ? ' dead' : '') + (it.act ? ' act' : ''), cx: x, cy: y, r: it.kind === 'mine' ? 6 : 5, fill: it.color }));
    }
  });
  svg.replaceChildren(...kids);
}

// --- HUD -------------------------------------------------------------------------------------------------
function renderTitle({ cv, vw, snap }) {
  const d = vw.S[vw.i];
  const sub = vw.replay ? (vw.i === 0 ? '开局' : `第 ${vw.i} 期结束`) : `第 ${cv.period} 期${evolved(cv) ? ' · 已演化' : ''}`;
  // the numbers, as one line under the title (they were four cards)
  const inst = snap.list.filter((r) => !isUser(r));
  const upto = vw.replay ? vw.i : cv.history.length;
  const died = inst.filter((r) => r.died && r.died <= upto).length;
  const born = inst.filter((r) => r.born > 0 && r.born <= upto).length;
  const h = snap.h;
  $('mp-title').replaceChildren(
    el('div', { class: 'row' }, el('span', { class: 'num' }, d),
      el('div', { class: 'tt' }, el('b', {}, era(d)), el('span', {}, el('i', { 'aria-hidden': 'true' }), `地球 Online · 文明第 ${d} 天 · ${sub}`))),
    el('span', { class: 'stripe', 'aria-hidden': 'true' }),
    el('span', { class: 'stats' },
      el('b', {}, instAlive(snap.list).length), ' 家机构', el('i', {}, '·'),
      el('b', { class: 'pk' }, died), ' 清盘', el('i', {}, '·'),
      el('b', { class: 'gr' }, born), ' 诞生', el('i', {}, '·'),
      'AI 准确度 ', el('b', {}, h ? h.acc : '—'), h ? ` / 大众 ${h.crowd}` : ''));
}

/** Top right: 保险箱 · 重置 · 地图索引 (夜间 is inside the index). Next to the nav: 一键演示 · 出题 · 建组织. */
function renderTools() {
  const sealedN = loadPeriods().filter((x) => x.world && x.envelope).length;
  $('mp-tools').replaceChildren(...[
    el('button', { type: 'button', class: 'mp-tool', onclick: () => { ui.indexOpen = false; closePanel(false); stage.open('vault'); } }, '保险箱', el('em', {}, sealedN)),
    el('button', { type: 'button', class: 'mp-tool', title: '清空所有演示数据，回到文明第 40 天', onclick: () => { ui.resetAsk = true; render(); } }, '↺ 重置'),
    el('button', { type: 'button', class: 'mp-tool' + (ui.indexOpen ? ' on' : ''), 'aria-expanded': ui.indexOpen ? 'true' : 'false', onclick: () => { ui.indexOpen = !ui.indexOpen; render(); } }, '地图索引', el('i', { 'aria-hidden': 'true' }, ui.indexOpen ? '▴' : '▾')),
    ui.resetAsk ? el('div', { class: 'mp-reset', role: 'alertdialog', 'aria-label': '重置所有数据' },
      el('b', {}, '清空所有数据？'),
      el('p', {}, '推演、信封、开奖、文明演化、站队记录、你出的题和你建的组织都会删掉，回到文明第 40 天、第 1 期。夜间模式和「跳过引导」的设置保留。'),
      el('div', {}, el('button', { type: 'button', class: 'nte-pill ghost-d sm', onclick: () => { ui.resetAsk = false; render(); } }, '算了'),
        el('button', { type: 'button', class: 'nte-pill y sm', onclick: resetAll }, '清空，重新开始'))) : null].filter(Boolean));
  const busy = ui.busy || demo.step >= 0;
  $('mp-acts').replaceChildren(
    el('button', { type: 'button', class: 'mp-act demo', disabled: busy ? true : null, onclick: startDemo }, '▶ 一键演示'),
    el('button', { type: 'button', class: 'mp-act', disabled: busy || viewOf(civ()).replay ? true : null, onclick: () => { ui.indexOpen = false; closePanel(false); stage.open('launch'); } }, '＋ 出题'),
    el('a', { class: 'mp-act', href: './create-org.html' }, '建组织'),
    el('button', { type: 'button', class: 'mp-act', disabled: busy ? true : null, onclick: () => share.open('join', ui.sel) }, '邀请好友', el('em', {}, '+20')));
}

/** Every demo record (all loka.lite.* keys) except the two display settings; then start over. */
function resetAll() {
  const keep = new Set(['loka.lite.mapTheme', 'loka.lite.guideOff.v1', 'loka.lite.mapGuide.v1']);
  try {
    Object.keys(localStorage).filter((k) => k.startsWith('loka.lite.') && !keep.has(k)).forEach((k) => localStorage.removeItem(k));
    Object.keys(sessionStorage).filter((k) => k.startsWith('loka.lite.')).forEach((k) => sessionStorage.removeItem(k));
  } catch (e) { /* ignore */ }
  location.reload();
}

/** The selected question as a poster (异环 车队挑战's card), only when asked for; in the past, that period. */
function renderPoster({ cv, vw, qs, selQD, p, st, day }) {
  const box = $('mp-poster');
  const close = el('button', { type: 'button', 'aria-label': '收起', onclick: () => { ui.posterOpen = false; if (vw.replay) { ui.view = null; } render(); } }, '✕');
  if (vw.replay) {
    const h = cv.history[vw.i - 1];
    box.replaceChildren(el('div', { class: 'ph' }, vw.i === 0 ? '开局 · 还没有题' : `第 ${h.period} 期的题 · AI ${h.acc} · 大众 ${h.crowd}`, close),
      el('div', { class: 'pb' }, ...(h ? h.questions.map((q) => el('p', { class: 'note' }, el('b', {}, q.title), el('br'), `开出「${q.actual}」· AI 最看好「${q.top}」· AI ${q.ai} / 大众 ${q.crowd}`)) : [el('p', { class: 'note' }, '文明刚开局。')])));
    return;
  }
  if (!selQD || !ui.posterOpen) { box.replaceChildren(); return; }
  const n = Object.keys(qs).indexOf(ui.sel) + 1;
  const label = { idle: '待开始', sim: `推演中 · 第 ${day} 天`, done: '待锁定', sealed: '已锁进保险箱', settled: '已开奖' }[st];
  const bins = p ? shortBins(p) : (selQD.bins || BINS);
  const odds = p && p.sim && st !== 'idle' ? oddsAt(p, st === 'sim' ? day : 20) : null;
  const top = odds ? odds.indexOf(Math.max(...odds)) : -1;
  const actual = p && p.settle ? p.settle.actual : -1;
  box.replaceChildren(
    el('div', { class: 'ph' }, `第 ${n} 题 · ${label}`, close),
    el('div', { class: 'pb' },
      el('p', { class: 'pt' }, selQD.title),
      el('div', { class: 'spec' },
        el('span', {}, '看什么'), el('b', {}, specOf(selQD, '看什么') || shortOf(ui.sel, selQD)),
        el('span', {}, '哪天开奖'), el('b', {}, specOf(selQD, '哪天开奖') || '—'),
        el('span', {}, '落在'), el('b', {}, siteOf(selQD))),
      odds ? el('div', { class: 'odds' }, ...bins.map((b, i) => el('div', { class: 'orow' + (i === top ? ' top' : '') + (i === actual ? ' hit' : ''), style: `--c:${BIN_C[i]}` },
        el('span', {}, b), el('i', {}, el('b', { style: `width:${odds[i]}%` })), el('em', {}, `${odds[i]}%`)))) : null,
      posterOrg(p, st),
      posterVersions(p, st),
      posterPick(ui.sel, bins, st, actual),
      el('p', { class: 'note' }, st === 'idle' ? '点右下角「开始推演」，城里的机构会从各自总部往这里押注。' : actual >= 0 ? `开出「${bins[actual]}」。${p.settle.hit ? 'AI 猜中了。' : 'AI 没猜中。'}` : '右下角「打开推演台」看每一天的四步。', null)));
}

/** Who runs this question: pick an organisation before the run; after it, its name and fingerprint. */
function posterOrg(p, st) {
  const orgs = availableOrgs();
  if (st === 'idle' && !(p && p.sim)) {
    const cur = activeOrg();
    return el('label', { class: 'pp-org' }, el('span', {}, '参与推演'),
      el('select', { class: 'nte-sel', 'aria-label': '用哪个组织参与推演', onchange: (e) => useOrgHere(e.target.value) },
        orgs.map((o) => el('option', { value: o.ontology_id, selected: o.ontology_id === cur.ontology_id ? true : null }, o.name))),
      !orgs.some((o) => !o.demo) ? el('a', { href: './create-org.html' }, '建自己的 →') : null);
  }
  return p ? el('div', { class: 'pp-org' }, el('span', {}, '参与推演'), el('b', {}, p.org.name), el('code', { title: '组织指纹：规矩改一个字，编号就全变' }, p.org.fingerprint)) : null;
}

/** 第 N 版: after 质疑 / 重开, switch between versions and see what moved. */
function posterVersions(p, st) {
  if (!p || !p.sim || !(p.versions || []).length || st === 'idle' || st === 'sim') return null;
  const vs = p.versions;
  const cur = p.sim.version || 1;
  const delta = versionDelta(p);
  const reroll = (vs.find((v) => v.n === cur) || {}).reroll;
  return el('div', { class: 'pp-ver' },
    el('div', { class: 'pp-ver-h' }, el('span', {}, st === 'done' ? '当前版本' : '锁进去的是'),
      vs.length > 1 && st === 'done'
        ? el('span', { class: 'pp-vs', role: 'group', 'aria-label': '版本' }, vs.map((v) => el('button', { type: 'button', class: v.n === cur ? 'on' : '', 'aria-pressed': v.n === cur ? 'true' : 'false', onclick: async () => { if (v.n === cur) return; const pp = getPeriod(p.id); await useVersion(pp, v.n); savePeriod(pp); render(); toastText(`切回第 ${v.n} 版`); } }, `v${v.n}`)))
        : el('b', {}, `第 ${cur} 版`)),
    delta ? el('p', {}, reroll ? `比第 ${delta.from} 版（只换了随机种子）：${delta.moves.length ? delta.text : '几乎没变，说明结论不是运气'}` : `比第 ${delta.from} 版：${delta.text}`) : null,
    (p.sim.assumptions || []).length ? el('p', { class: 'mute' }, '前提假设：' + p.sim.assumptions.map((a) => a.text).join('；')) : null);
}

/** 站队: back one option with 10 Flux before 开奖 (one pick per question, changeable until then). */
function posterPick(qid, bins, st, actual) {
  const n = qid.slice(1);
  const mine = latest(n);
  const pick = mine ? PICK_BINS.indexOf(mine.bin) : -1;
  const open = st !== 'settled';
  const note = !mine ? (open ? '猜对按赔率拿 Flux，猜错扣 10' : '你这道题没站队')
    : !open ? (pick === actual ? `你猜中了 · +${mine.pay} Flux` : '你猜错了 · −10 Flux')
      : `你选了「${bins[pick]}」· 猜中得 ${mine.pay} Flux`;
  return el('div', { class: 'pp-pick' },
    el('div', { class: 'pp-pick-h' }, el('span', {}, '你也站个队'), el('em', {}, `余额 ${balance()} Flux`),
      el('button', { type: 'button', class: 'pp-share', onclick: () => share.open(open ? 'join' : null, qid) }, open ? '邀请好友站队 ↗' : '晒战报 ↗')),
    el('div', { class: 'pp-pick-b' }, bins.map((b, i) => el('button', {
      type: 'button', class: (i === pick ? 'on' : '') + (!open && i === actual ? ' hit' : ''), disabled: open ? null : true, 'aria-pressed': i === pick ? 'true' : 'false',
      onclick: () => { setWorldPick(n, PICK_BINS[i]); render(); share.afterPick(qid, i, bins); },
    }, b))),
    el('p', { class: 'mute' }, note));
}

/** Let another of your organisations run the selected question (only before it starts). */
function useOrgHere(ontologyId) {
  const QD = QS()[ui.sel];
  const p = QD ? mirrorOf(ui.sel, QD) : null;
  if (p && p.sim) { toastText('这道题已经开始推演，参与的组织不能换了'); return; }
  store.set(ORG_KEY, ontologyId);
  if (p) deletePeriod(p.id);
  render();
  const o = availableOrgs().find((x) => x.ontology_id === ontologyId);
  toastText(`这道题由「${o ? o.name : ''}」来推演`);
}

/** 地图索引 (异环), opened from the top right: region switch, category capsules (open to list, eye to filter), the demo's fast-forward. */
function renderIndex(sc0) {
  const box = $('mp-index');
  if (!ui.indexOpen) { box.replaceChildren(); return; }
  const sc = sc0 || scene();
  const { list, qs, vw, cv } = sc;
  const users = sc.users;
  const b = map.getBounds();
  const alive = list.filter((r) => !r.died);
  const inView = alive.filter((r) => b.contains(placeOf(r, sc.snap.list, users).ll)).length;
  const cam = CAMS[ui.camI];
  const go = (d) => {
    ui.camI = (ui.camI + d + CAMS.length) % CAMS.length;
    const c = CAMS[ui.camI];
    if (ui.camI === 0) frameWorld(1000); else map.flyTo({ center: c[1], zoom: c[2] - (narrow ? 0.7 : 0), duration: 1000 });
    renderIndex();
  };
  const cat = (t, entries) => {
    const open = ui.open.has(t.k);
    const off = ui.hidden.has(t.k);
    return el('div', { class: 'mp-cat' + (off ? ' off' : ''), style: `--c:${t.c === '#111214' ? '#FFD60A' : t.c}` },
      el('div', { class: 'mp-cat-h' },
        el('i', {}), el('span', {}, t.name), el('b', {}, entries.length),
        el('button', { type: 'button', 'aria-label': off ? `显示${t.name}` : `隐藏${t.name}`, title: '图标筛选', onclick: () => { if (off) ui.hidden.delete(t.k); else ui.hidden.add(t.k); render(); } }, off ? '◌' : '◉'),
        el('button', { type: 'button', 'aria-label': open ? '收起' : '展开', onclick: () => { if (open) ui.open.delete(t.k); else ui.open.add(t.k); renderIndex(); } }, open ? '▾' : '▸')),
      open && entries.length ? el('ul', {}, entries.map(([name, sub, act]) => el('li', {}, el('button', { type: 'button', onclick: act }, el('span', {}, name), el('em', {}, sub))))) : null);
  };
  const flyTo = (ll) => map.flyTo({ center: ll, zoom: Math.max(map.getZoom(), 4.5), duration: 900 });
  box.replaceChildren(
    el('div', { class: 'mp-ih' }, el('b', {}, '地图索引'),
      el('button', { type: 'button', class: 'mp-theme', onclick: () => setTheme(theme === 'night' ? 'light' : 'night') }, theme === 'night' ? '☀ 白天' : '☾ 夜间')),
    el('div', { class: 'mp-region' },
      el('button', { type: 'button', 'aria-label': '上一个区域', onclick: () => go(-1) }, '◀'), el('b', {}, cam[0]),
      el('button', { type: 'button', 'aria-label': '下一个区域', onclick: () => go(1) }, '▶')),
    el('p', { class: 'rs' }, vw.replay ? `回看第 ${vw.S[vw.i]} 天 · 视野内 ${inView} 家` : `视野内 ${inView} 家`),
    el('div', { class: 'il' }, ...TYPES.map((t) => cat(t, list.filter((r) => typeOf(r) === t).map((r) => {
      const at = placeOf(r, sc.snap.list, users);
      return [r.name, r.died ? '已清盘' : `${at.city} · ${Math.round(r.capital)}`, () => { flyTo(at.ll); openPanel('org', r.id); }];
    })))),
    el('div', { class: 'bins' }, ...BINS.map((bn, i) => el('span', { style: `--c:${BIN_C[i]}` }, el('i', {}), bn)), el('span', {}, '虚线 = 做空')),
    el('div', { class: 'ff' }, el('span', {}, '第一次来？'), el('button', { type: 'button', class: 'ghost', onclick: () => { ui.indexOpen = false; render(); guide.start(); } }, '重看新手引导')),
    !vw.replay && !finished(cv) && !ui.busy ? el('div', { class: 'ff' }, el('span', {}, '演示用'), el('button', { type: 'button', onclick: () => { ui.indexOpen = false; ffToEnd(); } }, `快进到第 ${END_DAY} 天 →`)) : null);
}

/** This period's questions along the bottom (异环 车队挑战's team row); the timeline joins once there is history. */
function renderCards({ vw, qs }) {
  const box = $('mp-cards');
  const tl = vw.S.length > 1 ? el('div', { class: 'mp-tl' },
    el('span', { class: 'lbl' }, '时间轴'),
    el('div', { class: 'track' }, ...vw.S.map((d, i) => el('button', { type: 'button', class: 'stop' + (i < vw.i ? ' past' : '') + (i === vw.i ? ' on' : ''), 'aria-label': `文明第 ${d} 天`, onclick: () => { ui.view = i; closePanel(false); render(); } }, el('span', {}, d))))) : null;
  if (vw.replay) { box.replaceChildren(...[tl].filter(Boolean)); return; }
  const ids = Object.keys(qs);
  const opened = ids.filter((q) => stageOf(q) === 'settled').length;
  const label = { idle: '待开始', sim: '推演中', done: '待锁定', sealed: '已锁定', settled: '已开奖' };
  box.replaceChildren(...[
    el('div', { class: 'mp-prog' }, el('b', {}, `${opened}/${ids.length}`), el('span', {}, '本期已开奖')),
    ...ids.map((qid, i) => {
      const QD = qs[qid];
      const s = stageOf(qid);
      const pp = mirrorOf(qid, QD);
      const odds = pp && pp.sim && s !== 'idle' ? oddsAt(pp, s === 'sim' ? Math.max(1, ui.run.day) : 20) : null;
      return el('button', { type: 'button', class: 'mp-card' + (ui.sel === qid ? ' sel' : ''), 'aria-expanded': ui.sel === qid && ui.posterOpen ? 'true' : 'false', onclick: () => selectQ(qid, true, true) },
        el('span', { class: 'ct' }, el('span', { class: 'no' }, i + 1), el('b', {}, shortOf(qid, QD))),
        el('span', { class: 'cs' }, el('span', {}, siteOf(QD)), el('span', { class: 'st ' + s }, s === 'sim' ? `预演 ${dayOf(civ()) + ui.run.day}` : label[s])),
        el('span', { class: 'bar', 'aria-hidden': 'true' }, ...(odds ? odds.map((v, j) => el('i', { style: `width:${v}%;background:${BIN_C[j]}` })) : [])));
    }),
    tl].filter(Boolean));
}

// --- the next step (big orange button) ------------------------------------------------------------------
function renderCta({ cv, vw }) {
  const box = $('mp-cta');
  if (ui.panel || (stage && stage.isOpen()) || demo.step >= 0) { box.replaceChildren(); return; }   // a panel has its own buttons
  if (ui.busy) { box.replaceChildren(el('button', { type: 'button', class: 'lk-cta busy' }, el('span', { class: 'lk-cta-bg', 'aria-hidden': 'true' }, 'EARTH'), el('b', {}, `快进中 · 第 ${dayOf(cv)} 天`), el('small', {}, 'FAST FORWARD'))); return; }
  let step;
  if (vw.replay) step = ['回到现在', 'BACK TO NOW', () => { ui.view = null; render(); }];
  else if (evolved(cv)) step = finished(cv) ? ['文明报告', `REPORT · 第 ${dayOf(cv)} 天`, () => openPanel('report')] : [`进入第 ${cv.period + 1} 期`, `NEXT · 文明第 ${dayOf(cv)} 天`, nextPeriod];
  else if (Object.keys(QS()).some((q) => stageOf(q) === 'settled')) step = ['演化', `EVOLVE · 结算第 ${cv.period} 期`, () => doEvolve(true)];
  else {
    const s = stageOf(ui.sel);
    const n = Object.keys(QS()).indexOf(ui.sel) + 1;
    step = {
      idle: ['开始推演', `START · 第 ${n} 题`, startRun],
      sim: [`推演中 ${ui.run ? ui.run.day : 0}/20`, 'RUNNING · 点开看推演台', () => stage.open('sim')],
      done: ['锁进保险箱', 'SEAL · 四层签字', () => stage.open('seal')],
      sealed: ['开奖', 'OPEN · 拆封核对', openSealed],
    }[s];
  }
  const subs = [];
  if (!vw.replay && evolved(cv)) subs.push(el('button', { type: 'button', class: 'lk-cta-sub', onclick: () => stage.open('evolve') }, '看这一期的演化'));
  const s0 = stageOf(ui.sel);
  if (!vw.replay && !evolved(cv) && s0 === 'done') subs.push(el('button', { type: 'button', class: 'lk-cta-sub', onclick: () => stage.open('challenge') }, '不满意？质疑 / 补充'));
  if (!vw.replay && !evolved(cv) && (s0 === 'done' || s0 === 'sealed')) subs.push(el('button', { type: 'button', class: 'lk-cta-sub light', onclick: () => stage.open('sim') }, '打开推演台'));
  box.replaceChildren(...subs, el('button', { type: 'button', class: 'lk-cta' + (step[2] ? '' : ' busy'), onclick: step[2] || null },
    el('span', { class: 'lk-cta-bg', 'aria-hidden': 'true' }, 'EARTH'), el('b', {}, step[0]), el('small', {}, step[1])));
}

// --- actions ---------------------------------------------------------------------------------------------
function selectQ(qid, fly, poster = true) {
  if (ui.run && ui.run.qid !== qid) { toastText('先等这道题推演完'); return; }
  if (poster) ui.posterOpen = ui.sel === qid ? !ui.posterOpen : true;
  ui.sel = qid;
  if (fly) { const QD = QS()[qid]; if (QD) map.flyTo({ center: PLACES[siteOf(QD)], zoom: Math.max(map.getZoom(), 3.4), duration: 900 }); }
  render();
}
let runTimer = 0;
async function startRun() {
  const qid = ui.sel;
  const QD = QS()[qid];
  const p = await ensureMirror(qid, QD);
  if (!p.sim) { await simulate(p); savePeriod(p); }
  ui.run = { qid, day: 0 };
  clearInterval(runTimer);
  runTimer = setInterval(() => {
    ui.run.day += 1;
    if (ui.run.day >= 20) { clearInterval(runTimer); ui.run = null; toastText('推演完成：20 天重演 200 遍取平均，四个选项的概率出来了'); }
    render();
  }, 380);
  render();
}
async function sealOne(p) {
  if (p.envelope) return;
  p.seal.signatures = LAYERS.map((l, i) => ({ layer: l.id, vendor: VENDORS[i], signed: true }));
  await seal(p);
  savePeriod(p);
}
/**
 * 开奖 by hand: the sealed questions are opened (the unsealed ones don't count this
 * period, as in the city); the selected one — or the first sealed — goes through the
 * 拆封核对 ceremony on screen, the others quietly.
 */
async function openSealed() {
  const sealedIds = Object.entries(QS()).filter(([qid, QD]) => { const p = mirrorOf(qid, QD); return p && p.envelope && !p.settle; }).map(([qid]) => qid);
  if (!sealedIds.length) { toastText('先把至少一道题锁进保险箱，才能开奖'); return; }
  const show = sealedIds.includes(ui.sel) ? ui.sel : sealedIds[0];
  for (const qid of sealedIds) {
    if (qid === show) continue;
    const p = mirrorOf(qid, QS()[qid]);
    const res = await verify(p);
    if (!res.failAt) { p.settle = { ...res, settled_at: new Date().toISOString() }; p.stage = 'settled'; savePeriod(p); }
  }
  ui.sel = show;
  ui.posterOpen = false;
  closePanel(false);
  stage.open('settle', mirrorOf(show, QS()[show]).id);
}

/** 开奖: every question of the period — the ones nobody ran are run and sealed on the way. */
async function openAll(quiet) {
  for (const [qid, QD] of Object.entries(QS())) {
    const p = await ensureMirror(qid, QD);
    if (!p.sim) await simulate(p);
    await sealOne(p);
    if (!p.settle) { const res = await verify(p); if (!res.failAt) { p.settle = { ...res, settled_at: new Date().toISOString() }; p.stage = 'settled'; } }
    savePeriod(p);
  }
  if (quiet !== true) toastText('开奖：信封当众打开，6 步核对通过');
  render();
}
function doEvolve(show = true) {
  const cv = civ();
  const ps = Object.entries(QS()).map(([qid, QD]) => mirrorOf(qid, QD)).filter((p) => p && p.settle);
  const bodies = Object.fromEntries(availableOrgs().map((o) => [o.ontology_id, o.body]));
  const h = evolve(cv, ps, bodies);
  if (!h) return null;
  ui.view = null;
  toastPeriod(h);
  if (show === true) stage.open('evolve');
  else render();
  return h;
}
function nextPeriod() {
  const cv = civ();
  if (!advance(cv)) return;
  resetPeriod();
  setPeriodQuestions(cv.period);
  qsCache = { n: 0, raw: null, qs: null };
  ui.sel = 'q1';
  ui.posterOpen = false;
  closePanel(false);
  render();
  toastText(`第 ${cv.period} 期开始：文明第 ${dayOf(cv)} 天，城里有 ${instAlive(cv.roster).length} 家机构`);
}
async function ffToEnd() {
  if (ui.busy || ui.run) return;
  ui.busy = true;
  ui.posterOpen = false;
  closePanel(false);
  render();
  try {
    while (!finished(civ())) {
      if (!evolved(civ())) { await openAll(true); doEvolve(false); }
      await sleep(1300);
      if (finished(civ())) break;
      nextPeriod();
      await sleep(250);
    }
  } finally { ui.busy = false; }
  openPanel('report');
}

// --- toast -----------------------------------------------------------------------------------------------
function toastShow(nodes) {
  const t = $('mp-toast');
  t.hidden = false;
  t.replaceChildren(...nodes);
  clearTimeout(ui.toastT);
  ui.toastT = setTimeout(() => { t.hidden = true; }, 2600);
}
const toastText = (s) => toastShow([el('span', { class: 'lk-ct-t' }, el('b', {}, s))]);
function toastPeriod(h) {
  const name = (id) => (h.snapshot.find((r) => r.id === id) || { name: id }).name;
  toastShow([el('span', { class: 'lk-ct-day' }, el('b', {}, h.day), el('small', {}, `第 ${h.period} 期 · ${era(h.day)}`)),
    el('span', { class: 'lk-ct-t' }, el('b', {}, `AI 准确度 ${h.acc} · 大众 ${h.crowd}`),
      el('span', {}, [h.died.length ? `${h.died.map(name).join('、')}清盘` : '', h.born.length ? `${h.born.map(name).join('、')}入场` : ''].filter(Boolean).join(' · ') || '没有机构清盘，也没有新机构'))]);
}

// --- side panels: an institution, a period's 演化, the report ----------------------------------------------
function openPanel(kind, id) { ui.indexOpen = false; if (stage && stage.isOpen()) stage.close(); ui.panel = kind; ui.panelId = id || null; render(); }
function closePanel(again = true) { ui.panel = null; ui.panelId = null; if (again) render(); }
const shell = (wide, kicker, title, sub, body, foot) => el('section', { class: 'mp-side nte-panel' + (wide ? ' wide' : ''), 'data-mark': 'EARTH ONLINE', role: 'dialog', 'aria-label': title },
  el('div', { class: 'hd' }, el('div', {}, el('span', { class: 'nte-tab' }, kicker), el('h2', {}, title), sub ? el('p', {}, sub) : null),
    el('button', { type: 'button', class: 'nte-close', 'aria-label': '关闭', onclick: () => closePanel() }, '✕')),
  el('div', { class: 'bd' }, body), foot ? el('div', { class: 'ft' }, foot) : null);
const row = (k, v) => el('div', { class: 'mp-row' }, el('span', {}, k), el('b', {}, v));

function renderPanel() {
  const box = $('mp-panel');
  if (!ui.panel) { box.replaceChildren(); return; }
  const cv = civ();
  if (ui.panel === 'org') {
    const r = cv.roster.find((x) => x.id === ui.panelId);
    if (!r) { box.replaceChildren(); return; }
    const users = cv.roster.filter(isUser);
    const at = placeOf(r, cv.roster, users);
    const book = cv.history.filter((h) => r.id in h.pnl).map((h) => `第 ${h.period} 期 ${h.pnl[r.id] > 0 ? '+' : ''}${Math.round(h.pnl[r.id])}`);
    const parent = r.parent ? (cv.roster.find((x) => x.id === r.parent) || { name: r.parent }).name : '';
    const QD = QS()[ui.sel];
    const p = QD ? mirrorOf(ui.sel, QD) : null;
    const x = p && p.sim && !isUser(r) ? dayPositions(p, ui.run ? Math.max(1, ui.run.day) : 20)[r.id] : null;
    box.replaceChildren(shell(false, typeOf(r).name, r.name, `${at.city}${r.died ? ` · 第 ${r.died} 期清盘` : ''}`, [
      el('div', { class: 'mp-rows' },
        row('来历', isUser(r) ? `你的组织 · 第 ${r.born || 1} 期入场${(r.joins || 1) > 1 ? ` · 第 ${r.joins} 次` : ''}` : r.parent ? `${kin(parent)} · 第 ${r.gen} 代（第 ${r.born} 期诞生）` : r.outsider ? `外来者（第 ${r.born} 期入场）` : '第 1 期就在城里'),
        r.mutation ? row('变异', r.mutation) : null,
        row('怎么下单', isUser(r) ? '押自己岗位链判断最重的那一档；规矩越严，押得越轻' : `${FORMULAS[r.f].name}：${FORMULAS[r.f].rule}${r.size > 1 ? '（重仓）' : r.size < 1 ? '（轻仓）' : ''}`),
        row('资金', r.died ? `清盘时 ${Math.round(r.capital)}（低于 ${RULES.windUp}）` : String(Math.round(r.capital))),
        x && !x.out ? row('这道题', x.text) : null,
        book.length ? row('每期盈亏', book.join(' · ')) : null),
      el('p', { class: 'mp-sub' }, isUser(r) ? '你的组织按自己写死的规矩推演；每期演化时和城里的机构一起结算，亏到 40 以下也会清盘。' : '机构级参与者：只用一个公式出仓位。每期演化时按开奖结果结算。')],
    [isUser(r) || r.died ? null : el('button', { type: 'button', class: 'nte-pill ghost-d sm', onclick: () => { closePanel(false); stage.open('ask', r.id); } }, '问它'),
      isUser(r) && r.died ? el('button', { type: 'button', class: 'nte-pill y sm', onclick: () => { reenter(civ(), r.id); render(); toastText(`${r.name}带着 100 资金重新入场`); } }, '重新入场（资金 100）') : null,
      isUser(r) && !r.died && r.ontology_id !== activeOrg().ontology_id && stageOf(ui.sel) === 'idle' ? el('button', { type: 'button', class: 'nte-pill ghost-d sm', onclick: () => useOrgHere(r.ontology_id) }, '让它推演这道题') : null, el('button', { type: 'button', class: 'nte-pill y sm', onclick: () => { map.flyTo({ center: at.ll, zoom: Math.max(map.getZoom(), 5), duration: 900 }); } }, '镜头飞过去')]));
    return;
  }
  if (ui.panel === 'report') {
    if (!cv.history.length) { box.replaceChildren(); return; }
    const sm = summary(cv);
    const board = formulaBoard(cv);
    const maxAbs = Math.max(1, ...board.map((x) => Math.abs(x.pnl)));
    const w = 440, hgt = 110;
    const lo = Math.min(40, ...sm.acc, ...sm.crowd) - 2, hi = Math.max(80, ...sm.acc, ...sm.crowd) + 2;
    const X = (i) => (sm.acc.length === 1 ? w / 2 : (i / (sm.acc.length - 1)) * w);
    const Y = (v) => hgt - ((v - lo) / (hi - lo)) * hgt;
    const path = (vals) => vals.map((v, i) => `${i ? 'L' : 'M'}${X(i).toFixed(1)} ${Y(v).toFixed(1)}`).join('');
    box.replaceChildren(shell(true, `${era(sm.day)} · 文明第 ${sm.day} 天`, `${sm.day} 天文明报告`, `${sm.periods} 期。城市怎么变，全部由每期的开奖结果按固定规则算出来（第 2 期起的结果是演示用预设）`, [
      el('div', { class: 'lk-civstats' }, [['开局', `${sm.startN} 家`], ['现在', `${sm.aliveN} 家`], ['清盘', `${sm.diedN} 家`], ['诞生', `${sm.bornN} 家`]].map(([k, v]) => el('div', {}, el('small', {}, k), el('b', {}, v)))),
      el('h3', {}, '有没有变准'),
      el('figure', { class: 'lk-acc' }, sv('svg', { viewBox: `-8 -8 ${w + 16} ${hgt + 16}`, role: 'img', 'aria-label': `AI ${sm.acc.join('、')}；大众 ${sm.crowd.join('、')}` },
        sv('line', { x1: 0, x2: w, y1: Y(50), y2: Y(50), class: 'g' }), sv('path', { d: path(sm.crowd), class: 'cr' }), sv('path', { d: path(sm.acc), class: 'ai' })),
      el('figcaption', {}, el('span', { class: 'ai' }, 'AI 准确度'), el('span', { class: 'cr' }, '大众'), el('span', {}, '虚线 = 50（瞎猜）'))),
      el('h3', {}, '哪种公式活得最好'),
      el('div', { class: 'lk-evrows' }, board.map((x) => el('div', { class: 'lk-fbrow' }, el('b', {}, x.name), el('span', { class: 'lk-fbbar' + (x.pnl < 0 ? ' neg' : '') }, el('i', { style: `width:${(Math.abs(x.pnl) / maxAbs) * 100}%` })), el('em', { class: x.pnl >= 0 ? 'up' : 'down' }, `${x.pnl > 0 ? '+' : ''}${Math.round(x.pnl)}`)))),
      el('h3', {}, `从第 ${START_DAY} 天活到现在`),
      el('p', { class: 'mp-sub' }, sm.founders.length ? sm.founders.map((r) => `${r.name}（${Math.round(r.capital)}）`).join('、') : '开局的机构全都离场了。')],
    [el('a', { class: 'nte-pill ghost-d sm', href: './org.html#civ' }, '档案馆 · 文明史 →'), el('button', { type: 'button', class: 'nte-pill y sm', onclick: () => { ui.view = 0; closePanel(); } }, `回看第 ${START_DAY} 天`)]));
  }
}

// --- 一键演示: the whole period on the map, then 200 days ----------------------------------------------
// Every step goes through the same functions a person's clicks use; a caption bar says
// what is happening, 停止 hands control back at any point.
const DEMO_STEPS = ['推演', '质疑重跑', '锁进保险箱', '开奖', '核对', '演化', `快进到第 ${END_DAY} 天`];
const demo = { run: 0, step: -1, text: '', done: false };
const demoBar = el('div', { class: 'lk-demo mp-demo', role: 'status', 'aria-live': 'polite', hidden: true });
document.body.append(demoBar);
function renderDemo() {
  document.body.classList.toggle('demo-on', demo.step >= 0);
  if (demo.step < 0) { demoBar.hidden = true; return; }
  demoBar.hidden = false;
  demoBar.replaceChildren(...[
    el('span', { class: 'nte-tab' }, el('i', { 'aria-hidden': 'true' }, '▶'), '一键演示'),
    el('ol', { class: 'lk-demo-steps' }, DEMO_STEPS.map((t, i) => el('li', { class: i < demo.step || demo.done ? 'ok' : i === demo.step ? 'cur' : '' }, el('b', {}, i + 1), t))),
    el('span', { class: 'lk-demo-t' }, demo.text),
    demo.done
      ? [el('a', { class: 'nte-pill y sm', href: './org.html#civ' }, '去档案馆看文明史 →'), el('button', { type: 'button', class: 'nte-pill ghost sm', onclick: startDemo }, '再演示一次'), el('button', { type: 'button', class: 'nte-close lk-demo-x', 'aria-label': '关闭', onclick: stopDemo }, '✕')]
      : el('button', { type: 'button', class: 'nte-pill w sm', onclick: stopDemo }, '停止')].flat());
}
function stopDemo() { demo.run++; demo.step = -1; demo.done = false; renderDemo(); render(); }
class DemoStopped extends Error {}
function startDemo() {
  const run = ++demo.run;
  const alive = () => { if (run !== demo.run) throw new DemoStopped(); };
  const wait = (ms) => sleep(ms).then(alive);
  const until = async (fn, ms = 60000) => { const t0 = Date.now(); while (!fn()) { if (Date.now() - t0 > ms) throw new DemoStopped(); await wait(150); } };
  const say = (step, text) => { demo.step = step; demo.text = text; demo.done = false; renderDemo(); render(); };
  (async () => {
    // a clean world: 第 1 期, 文明第 40 天 (your organisations stay)
    say(0, '先把世界重置到文明第 40 天，从第 1 期第 1 道题开始');
    guide.stop();
    stage.close(); closePanel(false);
    clearInterval(runTimer); ui.run = null; ui.busy = false;
    loadPeriods().filter((x) => x.id.startsWith('w_')).forEach((x) => deletePeriod(x.id));
    resetCiv(); resetPeriod(); setPeriodQuestions(1);
    try { localStorage.removeItem(UQ_KEY); } catch (e) { /* ignore */ }
    qsCache = { n: 0, raw: null, qs: null };
    ui.view = null; ui.sel = 'q1'; ui.posterOpen = false; ui.indexOpen = false;
    frameWorld(900);
    render();
    await wait(1400);

    // 1 推演
    say(0, '城里的 AI 们开始推演：消息先到机构，再被 KOL 放大，最后才传到散户');
    selectQ('q1', true, false);
    await wait(1000);
    await startRun();
    await wait(2600);
    stage.open('sim');
    await until(() => !ui.run);
    say(0, '20 天跑完，再把整段重演 200 遍取平均，四个选项的概率出来了');
    await until(() => stage.demo.convDone());
    await wait(1500);

    // 2 质疑 / 补充 → 第 2 版
    say(1, '不满意？看轻一条消息、补充一条漏掉的，按新的前提重跑一遍');
    stage.open('challenge');
    await wait(1100);
    stage.demo.challenge(false);
    await wait(1300);
    stage.demo.challenge(true);
    await wait(1600);
    await stage.demo.rerun();
    await wait(300);
    say(1, '第 2 版：同样的世界、同样的随机种子，只改了前提假设');
    await until(() => !ui.run);
    stage.open('sim');
    await until(() => stage.demo.convDone());
    { const c = mirrorOf('q1', QS().q1); const dl = c ? versionDelta(c) : null; say(1, `第 2 版的结论出来了：比第 1 版 ${dl ? dl.text : '几乎没变'}，满意了就锁进保险箱`); }
    await wait(2400);

    // 3 锁进保险箱: four layers, four vendors, one by one
    say(2, '四位审签人各签一层，而且必须来自不同的模型厂商');
    stage.open('seal');
    await wait(800);
    stage.demo.sign(-1);
    for (let i = 0; i < 4; i++) { await wait(650); stage.demo.sign(i); }
    await wait(1000);
    say(2, '签齐了，锁进保险箱：信封里写明用的是第 2 版和它的前提假设');
    await stage.demo.seal();
    await wait(2600);
    stage.close();
    await wait(800);

    // 4 开奖 · 5 核对
    say(3, '开奖日：公布钥匙，当众打开信封');
    await openSealed();
    await wait(1200);
    say(4, '任何人都能按同样的 6 步把整条记录核对一遍');
    await until(() => stage.kind() === 'settled');
    await wait(2600);
    stage.close();

    // 6 演化
    say(5, '演化：按开奖结果给每家机构结算，亏光的清盘，赚得最多的复制出后代');
    frameWorld(900);
    doEvolve(true);
    await wait(5200);
    stage.close();

    // 7 快进到第 240 天
    say(6, `快进：每一期都推演、封存、开奖、演化，一直到文明第 ${END_DAY} 天`);
    nextPeriod();
    await ffToEnd();
    alive();
    demo.step = 6; demo.done = true; demo.text = `演示完成：${dayOf(civ())} 天里，城里的机构换了一批；每一步都由开奖结果算出来`;
    renderDemo();
  })().catch((e) => { if (!(e instanceof DemoStopped)) { console.error(e); stopDemo(); } });
}

function replay(qid) {
  ui.sel = qid;
  ui.posterOpen = false;
  startRun();
}
const stage = createStage({
  current() {
    const qid = ui.sel;
    const QD = QS()[qid];
    if (!QD) return null;
    return { qid, QD, p: mirrorOf(qid, QD), ws: stageOf(qid), day: ui.run && ui.run.qid === qid ? ui.run.day : 20 };
  },
  say: (t) => toastText(t),
  changed: () => render(),
  onReplay: (qid) => replay(qid),
  onSealed: () => { toastText('已锁进保险箱：对外只公开一串防伪码，开奖日当众打开'); render(); },
  onSettled: () => render(),
  advance: () => nextPeriod(),
  fastForward: () => ffToEnd(),
  report: () => openPanel('report'),
  submitQuestion: (d) => submitQuestion(d),
});
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && ui.panel) closePanel(); });
window.addEventListener('storage', (e) => { if (/^loka\.lite\./.test(e.key || '')) { qsCache = { n: 0, raw: null, qs: null }; render(); } });
/** The selected (or given) question, as the share sheet needs it. */
function shareQuestion(qid) {
  const id = qid || ui.sel;
  const QD = QS()[id];
  if (!QD) return null;
  const p = mirrorOf(id, QD);
  const s0 = stageOf(id);
  const n = id.slice(1);
  const mine = latest(n);
  return {
    qid: id, n, title: QD.title, bins: p ? shortBins(p) : (QD.bins ? QD.bins.map((b) => String(b).replace(/（.*）$/, '')) : BINS),
    odds: p && p.sim && s0 !== 'idle' ? oddsAt(p, s0 === 'sim' && ui.run ? Math.max(1, ui.run.day) : 20) : null,
    mine: mine ? PICK_BINS.indexOf(mine.bin) : null, settled: s0 === 'settled', actual: p && p.settle ? p.settle.actual : null,
    aiHit: !!(p && p.settle && p.settle.hit), aiScore: p && p.settle ? Math.round((1 - Math.round(p.settle.scores.brier * 100) / 100 / 2) * 100) : null,
    pay: mine ? mine.pay : 0,
  };
}
const share = createShare({
  question: shareQuestion,
  pick: (qid, i) => { setWorldPick(qid.slice(1), PICK_BINS[i]); render(); },
  select: (qid) => { if (QS()[qid]) selectQ(qid, true, true); },
  busy: () => ui.busy || demo.step >= 0,
});
const guide = createGuide();

render();
{
  const params = new URLSearchParams(location.search);
  if (params.has('from')) intro.done.then(() => share.landing(params));   // a friend's link: no guide, straight to the question
  else if (params.has('invite')) setTimeout(() => share.open('join', ui.sel), 900);
  else if (/^#(q=|ask)/.test(location.hash)) intro.done.then(() => fromHash());
  else intro.done.then(() => guide.maybeStart());
}
/** Links from 交易所 / 档案馆 / 我的 / 建组织: #q=q2 opens that question, #ask opens 出题. */
function fromHash() {
  const h = location.hash;
  const q = (h.match(/^#q=(q\d)/) || [])[1];
  if (q && QS()[q]) { ui.posterOpen = false; selectQ(q, true, true); }
  else if (h === '#ask') { closePanel(false); stage.open('launch'); }
  else return;
  history.replaceState(null, '', location.pathname + location.search);
}
window.addEventListener('hashchange', fromHash);
