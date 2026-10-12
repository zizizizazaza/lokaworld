// 档案馆 · 信封墙 — every envelope the city has locked into the 保险箱, laid out like
// 异环's 贴纸展示: the selected envelope as a big card on the left, the wall on the
// right, locked ones under a padlock until 开奖. Same period data as the city
// (period.js). build.mjs adds the empty slot (#lite-vault, data-dc-external);
// org.html#vault scrolls to it.
//
// Two walls: 城里 (the city's questions, opened from the world) and 公司组织 (envelopes your
// organisations sealed in the archive, archive-link.js; opened here when due). They never mix:
// the city's 演化 reads only its own, a company's envelopes count only for that company.

import { loadPeriods, getPeriod } from './period.js';
import { stepsList, reportView, tamperControls, ceremony, failText } from './settle-view.js';

const ui = { sel: null, key: '', run: null, cancel: null, src: null };
const md = (iso) => { const d = new Date(iso); return `${String(d.getMonth() + 1).padStart(2, '0')}/${String(d.getDate()).padStart(2, '0')} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`; };
const daysLeft = (due) => Math.max(0, Math.ceil((new Date(due + 'T00:00:00').getTime() - Date.now()) / 86400000));
const short = (b) => b.replace(/（.*）$/, '');
const LAYER_DESC = { 行为: '每个岗位的判断本身对不对', 关系: '谁听谁的、跟随权重', 编排: '岗位之间的流程和顺序', 时序: '消息谁先知道、晚到多久' };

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
const lockIcon = (fill, size) => {
  const s = document.createElementNS(NS, 'svg');
  s.setAttribute('viewBox', '0 0 16 18'); s.setAttribute('width', size); s.setAttribute('height', size + 2); s.setAttribute('aria-hidden', 'true');
  s.innerHTML = `<rect x="2" y="8" width="12" height="9" rx="1.5" fill="${fill}"></rect><path d="M4.5 8 V5.5 a3.5 3.5 0 0 1 7 0 V8" fill="none" stroke="${fill}" stroke-width="2"></path>`;
  return s;
};

const stateOf = (p) => (p.settle ? (p.settle.hit ? ['猜中', 'y'] : ['没猜中', 'r']) : ['锁着', '']);

function bigCard(p) {
  const open = !!p.settle;
  const st = stateOf(p);
  const bins = (p.topic.bins || []).map(short);
  return el('div', { class: 'ov-big' },
    el('div', { class: 'ov-big-art' + (open ? ' open' : '') },
      el('span', { class: 'nte-env-art lg', 'aria-hidden': 'true' }, open ? null : el('i', { class: 'nte-env-lock' }, lockIcon('#111214', 16))),
      el('span', { class: 'nte-chip ' + st[1] }, st[0])),
    el('div', { class: 'ov-big-b' },
      el('b', { class: 'ov-q' }, open ? p.topic.question : '内容加密中 · 开奖前谁都看不到'),
      el('span', { class: 'xs-sub' }, open ? `落在「${bins[p.settle.actual]}」 · AI 准确度 ${Math.round((1 - Math.round(p.settle.scores.brier * 100) / 100 / 2) * 100)}` : `${daysLeft(p.topic.due)} 天后（${p.topic.due}）当众打开`),
      el('span', { class: 'ov-k' }, '对外公开的防伪码'),
      el('span', { class: 'nte-hash' }, p.envelope.hash),
      el('span', { class: 'ov-k' }, '四层签字'),
      el('span', { class: 'ov-sigs' }, p.envelope.content.signatures.map((x) => el('span', { class: 'nte-chip', title: LAYER_DESC[x.layer] || '' }, `${x.layer} · ${x.vendor}`))),
      el('span', { class: 'ov-meta' }, '行为＝每个岗位的判断对不对 · 关系＝谁听谁的 · 编排＝流程和顺序 · 时序＝消息谁先知道'),
      el('span', { class: 'ov-k' }, '前提假设版本'),
      el('span', { class: 'ov-meta' }, `第 ${String(p.envelope.content.assumption_version || 'v1').replace('v', '')} 版 · ` + ((p.envelope.content.assumptions || []).length ? p.envelope.content.assumptions.join('；') : '没有额外假设，原样推演')),
      el('span', { class: 'ov-meta' }, `${p.org.name} · 组织指纹（规矩的唯一编号）${p.org.fingerprint} · 锁进保险箱于 ${md(p.envelope.sealed_at)}`)),
    el('div', { class: 'ov-big-f' },
      open || p.lastFail ? el('a', { class: 'nte-pill y sm', href: `#report-${p.id}` }, '看开奖报告 ↓') : (p.world ? el('a', { class: 'nte-pill w sm', href: `world.html#q=${p.world.qid}` }, '在世界里看这道题 →') : null),
      p.archive ? el('a', { class: 'nte-pill w sm', href: `#org=${encodeURIComponent(p.archive.key)}` }, `回到「${p.org.name}」的档案 →`) : null));
}

// 开奖报告 for the selected envelope: the six checks, PASS / FAIL, then the report.
// The tamper switches re-run the checks here (ui.run holds the live run).
function reportSection(p) {
  if (!p) return null;
  const live = ui.run && ui.run.id === p.id ? ui.run : null;
  const res = live ? live.res : (p.settle || (p.lastFail ? { failAt: p.lastFail.failAt, steps: p.lastFail.steps } : null));
  const rerun = () => {
    if (ui.cancel) ui.cancel();
    ui.run = { id: p.id, i: 0, res: null, done: false };
    render(true);
    ui.cancel = ceremony(getPeriod(p.id) || p, (v) => {
      ui.run = { id: p.id, ...v };
      render(true);
      // the file's record and the archive's chat read the opened envelope
      if (v.done && window.dcApp && window.dcApp.setState) window.dcApp.setState({});
    }, 420);
  };
  if (!res && !live && p.archive) {
    const left = daysLeft(p.topic.due);
    return el('div', { class: 'ov-report', id: `report-${p.id}` },
      el('div', { class: 'sv-h' }, el('h3', {}, '开奖报告'), el('span', { class: 'xs-sub' }, left ? `这个信封还锁着，${p.topic.due} 到期（还有 ${left} 天）。到期后在这里拆封，逐步核对、出成绩。` : '已经到期，可以拆封了：逐步核对防伪码、规矩指纹和结果，再出成绩。')),
      el('div', { class: 'ov-open' }, el('button', { type: 'button', class: 'nte-pill y', onclick: rerun }, left ? '演示：快进到开奖日，现在拆封' : '到期拆封')));
  }
  if (!res && !live) {
    return el('div', { class: 'ov-report', id: `report-${p.id}` },
      el('div', { class: 'sv-h' }, el('h3', {}, '开奖报告'), el('span', { class: 'xs-sub' }, '这个信封还锁着。开奖日（世界里的「快进到开奖日」）打开后，这里会出现逐步核对和成绩。')));
  }
  const at = live ? live.i : (res.failAt || 6);
  const done = !live || live.done;
  const failed = done && !!res && res.failAt > 0;
  return el('div', { class: 'ov-report', id: `report-${p.id}` },
    el('div', { class: 'sv-h' }, el('h3', {}, '开奖报告'), el('span', { class: 'xs-sub' }, p.topic.question)),
    el('div', { class: 'ov-report-grid' },
      el('div', { class: 'ov-report-l' },
        el('div', { class: 'sv-term' }, el('b', {}, '一键核对'), ` · ${p.topic.due.slice(0, 4)} 年 ${Number(p.topic.due.slice(5, 7))} 月这一期`, done && res && res.steps ? `  →  ${failed ? `没通过（第 ${res.failAt} 步）` : '全部通过'}` : ''),
        el('details', { class: 'nte-fold sv-geek' }, el('summary', {}, '给懂行的人：实际命令'), el('div', { class: 'sv-geek-b' }, el('code', {}, `pramana verify --period ${p.topic.due.slice(0, 7)}`), el('p', {}, '封存格式、评分代码、锚定脚本和这个验证工具都开源，谁都能自己跑一遍。'))),
        stepsList(res && res.steps ? res : null, at, !done),
        done ? el('div', { class: 'sv-verdict ' + (failed ? 'fail' : 'pass') }, el('b', {}, failed ? 'FAIL' : 'PASS'), el('span', {}, failed ? failText(res.failAt) : '整条链核对通过，下面的分数谁都能按同样步骤算出来。')) : null,
        done ? tamperControls(getPeriod(p.id) || p, rerun) : null),
      el('div', { class: 'ov-report-r' }, done && !failed && res && res.scores ? reportView(p, res)
        : el('div', { class: 'xs-sub sv-wait' }, failed ? '核对没通过，成绩不予公布。关掉篡改开关再核对一次。' : '核对中…'))));
}

function render(force) {
  const slot = document.getElementById('lite-vault');
  if (!slot) return;
  if (!slot.firstChild) force = true;
  const all = loadPeriods().filter((p) => p.envelope && (p.world || p.archive));
  const cityN = all.filter((p) => p.world).length;
  const orgN = all.filter((p) => p.archive).length;
  const want = all.find((p) => p.id === ui.sel);
  if (want) ui.src = want.archive ? 'org' : 'city';
  if (!ui.src) ui.src = cityN || !orgN ? 'city' : 'org';
  const list = all.filter((p) => (ui.src === 'org' ? p.archive : p.world));
  const key = all.map((p) => p.id + (p.settle ? 's' : '') + (p.lastFail ? 'f' : '')).join(',') + '|' + ui.src + '|' + ui.sel + '|' + (ui.run ? ui.run.i + String(ui.run.done) : '');
  if (!force && key === ui.key) return;
  ui.key = key;
  if (!list.find((p) => p.id === ui.sel)) ui.sel = list.length ? list[0].id : null;
  const sel = list.find((p) => p.id === ui.sel);
  const opened = list.filter((p) => p.settle).length;
  const report = sel ? reportSection(sel) : null;

  slot.replaceChildren(el('div', { class: 'nte-panel ov', 'data-mark': 'ENVELOPES' },
    el('div', { class: 'xs-head' },
      el('span', { class: 'nte-tab' }, el('i', { 'aria-hidden': 'true' }, lockIcon('#111214', 11)), '保险箱 · 信封墙'),
      el('span', { class: 'xs-sub' }, '每期 AI 的答案锁进来，只露出一串防伪码；开奖日当众打开，任何人都能按同样步骤核对'),
      el('span', { class: 'ov-src', role: 'tablist', 'aria-label': '哪面墙' }, [['city', `城里 · ${cityN}`], ['org', `公司组织 · ${orgN}`]].map(([k, t]) => el('button', {
        type: 'button', role: 'tab', class: 'ov-src-b' + (ui.src === k ? ' on' : ''), 'aria-selected': ui.src === k ? 'true' : 'false',
        onclick: () => { if (ui.src === k) return; ui.src = k; ui.sel = null; if (ui.cancel) ui.cancel(); ui.run = null; render(true); },
      }, t))),
      el('span', { class: 'ov-count' }, el('span', { class: 'nte-num' }, el('b', {}, list.length), el('small', {}, 'sealed')), el('span', { class: 'nte-num' }, el('b', {}, opened), el('small', {}, 'opened')))),
    list.length
      ? el('div', { class: 'ov-body' },
        bigCard(sel),
        el('div', { class: 'ov-grid', role: 'listbox', 'aria-label': '信封' }, list.map((p) => {
          const st = stateOf(p);
          const on = p.id === ui.sel;
          return el('button', {
            type: 'button', role: 'option', 'aria-selected': on ? 'true' : 'false', class: 'nte-env' + (on ? ' cur' : '') + (p.settle ? ' open' : ''),
            onclick: () => { ui.sel = p.id; if (ui.cancel) ui.cancel(); ui.run = null; render(true); },
          },
          el('span', { class: 'nte-env-art', 'aria-hidden': 'true' }, p.settle ? null : el('i', { class: 'nte-env-lock' }, lockIcon('#111214', 12))),
          el('span', { class: 'nte-chip ' + st[1] }, st[0]),
          el('b', {}, p.settle ? p.topic.question : '内容加密中'),
          p.archive ? el('small', { class: 'ov-who' }, p.org.name) : null,
          el('span', { class: 'lk-mono' }, p.envelope.hash.slice(0, 16) + '…'));
        })))
      : ui.src === 'org' ? el('div', { class: 'xs-empty' },
        el('span', { class: 'nte-num' }, el('b', {}, '0'), el('small', {}, 'sealed')),
        el('div', {}, el('b', {}, '公司组织还没有信封'), el('div', { class: 'xs-sub' }, '在下面选你建的组织，推演一道题，点「满意，锁进保险箱」，信封就会出现在这里。')),
        el('a', { class: 'nte-pill y', href: '#lite-ask' }, '去推演 ↓'))
      : el('div', { class: 'xs-empty' },
        el('span', { class: 'nte-num' }, el('b', {}, '0'), el('small', {}, 'sealed')),
        el('div', {}, el('b', {}, '保险箱还是空的'), el('div', { class: 'xs-sub' }, '去世界里让 AI 们推演一道题，推演完点「锁进保险箱」，信封就会出现在这里。')),
        el('a', { class: 'nte-pill y', href: 'world.html' }, '去世界开始推演 →')),
    list.length ? report : null));
}

function scrollToVault() {
  const m = location.hash.match(/^#report-(.+)$/);
  if (m) {
    if (ui.sel !== m[1]) { ui.sel = m[1]; ui.run = null; render(true); }
    const r = document.getElementById('report-' + m[1]);
    if (r) r.scrollIntoView({ behavior: 'smooth', block: 'start' });
    return;
  }
  if (location.hash !== '#vault') return;
  const s = document.getElementById('lite-vault');
  if (s) s.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

document.addEventListener('dc:render', () => render(false));
window.addEventListener('storage', (e) => { if (e.key === 'loka.lite.periods.v1') render(true); });
window.addEventListener('hashchange', scrollToVault);
const start = () => { render(true); setTimeout(scrollToVault, 300); };
if (window.dcApp) start(); else document.addEventListener('dc:render', start, { once: true });
