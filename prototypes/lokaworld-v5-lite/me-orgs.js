// 我的 · 组织 tab: the organisations you built (create-org.html) and how each one
// has done in the city, laid out like 异环's 名片 screen — the selected organisation
// as a big card on the left, your organisations as a grid on the right, its periods
// (推演 → 封存 → 开奖) below, and a profile bar along the bottom. The tab and the
// empty slot (.lite-myorg, data-dc-external) come from build.mjs; me.html#org opens it.

import { availableOrgs, loadPeriods } from './period.js';
import { preds, results, BINS } from './state.js';
import { acc } from './settle-view.js';

const ORG_KEY = 'loka.lite.activeOrg.v1';
const ui = { sel: null, key: '' };
const short = (b) => String(b || '').replace(/（.*）$/, '');
const activeId = () => { try { return localStorage.getItem(ORG_KEY) || ''; } catch (e) { return ''; } };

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

/** What one organisation has done: its periods and the totals the card shows. */
function recordOf(org) {
  const ps = loadPeriods().filter((p) => p.org && p.org.ontology_id === org.ontology_id && p.sim);
  const settled = ps.filter((p) => p.settle);
  const hits = settled.filter((p) => p.settle.hit).length;
  const avg = settled.length ? Math.round(settled.reduce((n, p) => n + acc(p.settle.scores.brier), 0) / settled.length) : null;
  return { ps, sealed: ps.filter((p) => p.envelope).length, settled: settled.length, hits, avg };
}

/** Your own pick on a city question (站队 on the card), if any. */
function myPick(p) {
  if (!p.world) return null;
  const q = p.world.qid.slice(1);
  const mine = preds().filter((x) => x.q === q && x.src === 'world').pop();
  if (!mine) return null;
  const r = results()[q];
  return { bin: mine.bin, state: r ? (r === mine.bin ? 'hit' : 'miss') : 'wait' };
}

function stageOf(p) {
  if (p.settle) return p.settle.hit ? ['猜中', 'y'] : ['没猜中', 'r'];
  if (p.lastFail) return [`核对失败 · 第 ${p.lastFail.failAt} 步`, 'r'];
  if (p.envelope) return ['已锁进保险箱', ''];
  return ['推演完 · 待锁定', 'pk'];
}

function bigCard(org, rec) {
  const body = org.body || {};
  const pos = Object.values(body.positions || {});
  const checks = Object.values(body.checks || {}).filter((c) => c.enabled !== false);
  const active = (activeId() || availableOrgs()[0].ontology_id) === org.ontology_id;
  return el('div', { class: 'mo-big' },
    el('div', { class: 'mo-big-h' },
      el('span', { class: 'mo-ava lg', 'aria-hidden': 'true' }, org.name.slice(0, 1)),
      el('div', { class: 'mo-big-tt' },
        el('b', {}, org.name),
        el('span', { class: 'lk-mono' }, org.fingerprint ? `指纹 ${org.fingerprint}` : '模板组织 · 发布后才有指纹'),
        el('span', { class: 'mo-hint' }, '指纹＝这个组织规矩的唯一编号，规矩改一个字就全变')),
      active ? el('span', { class: 'nte-chip pk' }, '城里正在用') : null),
    el('div', { class: 'mo-stats' },
      [['参与', rec.ps.length, '期'], ['开奖', rec.settled, '期'], ['猜中', rec.hits, '期'], ['平均准确度', rec.avg == null ? '—' : rec.avg, '']].map(([k, v, u]) =>
        el('div', { class: 'mo-stat' + (k === '平均准确度' ? ' me' : '') }, el('span', {}, k), el('b', {}, v, u ? el('small', {}, u) : null)))),
    el('div', { class: 'mo-sec' }, el('span', { class: 'ov-k' }, `岗位 · ${pos.length}`), el('div', { class: 'mo-chips' }, pos.map((x) => el('span', { class: 'nte-chip' }, x.label)))),
    el('div', { class: 'mo-sec' }, el('span', { class: 'ov-k' }, `写死的规矩 · ${checks.length}`),
      el('ul', { class: 'mo-rules' }, checks.slice(0, 4).map((c) => el('li', {}, c.message)), checks.length > 4 ? el('li', { class: 'more' }, `还有 ${checks.length - 4} 条`) : null)),
    el('div', { class: 'mo-big-f' },
      active ? el('a', { class: 'nte-pill y sm', href: 'world.html' }, '去城里看它推演 →')
        : el('button', { type: 'button', class: 'nte-pill y sm', onclick: () => { try { localStorage.setItem(ORG_KEY, org.ontology_id); } catch (e) { /* ignore */ } render(true); } }, '让它去城里推演'),
      el('a', { class: 'nte-pill ghost sm', href: `org.html#org=${encodeURIComponent('U:' + org.ontology_id)}` }, '看档案 · 提问推演 →'),
      el('a', { class: 'nte-pill ghost sm', href: 'org.html#vault' }, '看信封墙')));
}

function periodRows(rec) {
  if (!rec.ps.length) {
    return el('div', { class: 'xs-empty mo-empty' },
      el('span', { class: 'nte-num' }, el('b', {}, '0'), el('small', {}, 'periods')),
      el('div', {}, el('b', {}, '它还没在城里推演过'), el('div', { class: 'xs-sub' }, '在世界的题目卡上选它参与推演，点「开始」。')),
      el('a', { class: 'nte-pill y sm', href: 'world.html' }, '去世界 →'));
  }
  return el('div', { class: 'mo-rows' }, rec.ps.map((p, i) => {
    const st = stageOf(p);
    const pick = myPick(p);
    const bins = (p.topic.bins || BINS).map(short);
    return el('a', { class: 'nte-row mo-row' + (p.settle && p.settle.hit ? '' : p.settle || p.lastFail ? ' fail' : ''), href: p.envelope ? `org.html#report-${p.id}` : `world.html#q=${p.world ? p.world.qid : 'q1'}` },
      el('span', { class: 'nte-num' }, el('b', {}, rec.ps.length - i), el('small', {}, 'period')),
      el('div', {},
        el('div', { class: 't' }, p.topic.question),
        el('div', { class: 'd' }, `押得最重：${bins[p.sim.heavy]}`, p.settle ? ` · 实际：${bins[p.settle.actual]}` : '', p.archive ? ' · 在档案馆封存' : '',
          pick ? el('span', { class: 'mo-pick ' + pick.state }, `你站了「${pick.bin}」${pick.state === 'hit' ? ' · 猜对' : pick.state === 'miss' ? ' · 猜错' : ''}`) : null)),
      el('span', { class: 'mo-row-r' },
        p.settle ? el('span', { class: 'mo-acc' }, el('b', {}, acc(p.settle.scores.brier)), el('small', {}, '准确度')) : null,
        el('span', { class: 'nte-chip ' + st[1] }, st[0])));
  }));
}

function render(force) {
  const slot = document.querySelector('.lite-myorg');
  if (!slot) return;
  if (!slot.firstChild) force = true;
  const orgs = availableOrgs();
  const mine = orgs.filter((o) => !o.demo);
  const list = mine.length ? mine : orgs;
  if (!list.find((o) => o.ontology_id === ui.sel)) ui.sel = (list.find((o) => o.ontology_id === activeId()) || list[0]).ontology_id;
  const key = [ui.sel, activeId(), loadPeriods().map((p) => p.id + (p.envelope ? 'e' : '') + (p.settle ? 's' : '')).join(','), JSON.stringify(preds().length), JSON.stringify(results())].join('|');
  if (!force && key === ui.key) return;
  ui.key = key;

  const org = list.find((o) => o.ontology_id === ui.sel);
  const rec = recordOf(org);
  const all = list.map(recordOf);
  const totalP = all.reduce((n, r) => n + r.ps.length, 0);
  const totalHit = all.reduce((n, r) => n + r.hits, 0);

  slot.replaceChildren(el('div', { class: 'nte-panel mo', 'data-mark': 'MY ORGS' },
    el('div', { class: 'xs-head' },
      el('span', { class: 'nte-tab' }, el('i', { 'aria-hidden': 'true' }, '◆'), '我的组织'),
      el('span', { class: 'xs-sub' }, mine.length ? '你建的每个组织，在城里推演过的每一期，都记在这里' : '你还没建自己的组织，先用演示基金看看效果'),
      el('a', { class: 'nte-pill y sm', href: 'create-org.html', style: 'margin-left:auto' }, '＋ 建一个组织')),
    el('div', { class: 'mo-body' },
      bigCard(org, rec),
      el('div', { class: 'mo-right' },
        el('div', { class: 'mo-grid', role: 'listbox', 'aria-label': '我的组织' },
          list.map((o) => {
            const on = o.ontology_id === ui.sel;
            const r = recordOf(o);
            return el('button', { type: 'button', role: 'option', 'aria-selected': on ? 'true' : 'false', class: 'mo-card' + (on ? ' cur' : ''), onclick: () => { ui.sel = o.ontology_id; render(true); } },
              el('span', { class: 'mo-ava', 'aria-hidden': 'true' }, o.name.slice(0, 1)),
              el('span', { class: 'mo-card-b' }, el('b', {}, o.name), el('small', {}, r.ps.length ? `${r.ps.length} 期 · 猜中 ${r.hits}` : '还没参与过')),
              o.ontology_id === activeId() ? el('i', { class: 'mo-dot', title: '城里正在用' }) : null);
          }),
          el('a', { class: 'mo-card mo-new', href: 'create-org.html' }, el('span', { class: 'mo-ava', 'aria-hidden': 'true' }, '＋'), el('span', { class: 'mo-card-b' }, el('b', {}, '新建组织'), el('small', {}, '选模板或写一段话')))),
        el('div', { class: 'mo-sec' }, el('div', { class: 'sv-h' }, el('h3', {}, `${org.name} 的战绩`), el('span', { class: 'sv-sub' }, '点一行看那一期的开奖报告')), periodRows(rec)))),
    el('div', { class: 'mo-profile' },
      el('span', { class: 'mo-ava', 'aria-hidden': 'true' }, '你'),
      el('b', {}, '@你'),
      el('span', {}, `建了 ${mine.length} 个组织 · 参与 ${totalP} 期 · 猜中 ${totalHit} 期`),
      el('span', { class: 'mo-profile-r' }, '组织的规矩和指纹公开可查，每期的判断锁进保险箱后谁也改不了'))));
}

document.addEventListener('dc:render', () => render(false));
window.addEventListener('storage', (e) => { if (/^loka\.lite\./.test(e.key || '')) render(true); });
if (window.dcApp) render(true);
