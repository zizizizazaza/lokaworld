// 我的 · 组织: the organisations you built (create-org.html), laid out like 异环's 名片
// screen — the selected organisation as a big card on the left, your organisations as a
// grid on the right, its 存活记录 below. An organisation's record is the games it was
// brought into (runs.js): how many it lived through, how many it died in.

import { myOrgs, TEMPLATES } from './ontology.js';
import { loadRuns } from './runs.js';

const ORG_KEY = 'loka.lite.activeOrg.v1';
const ui = { sel: null };
const activeId = () => { try { return localStorage.getItem(ORG_KEY) || ''; } catch (e) { return ''; } };
const clone = (x) => JSON.parse(JSON.stringify(x));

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

/** Your published organisations (each set of rules once), or the template fund as a preview. */
function orgList() {
  const seen = new Set();
  const mine = myOrgs().filter((o) => { const k = o.name + o.fingerprint; if (seen.has(k)) return false; seen.add(k); return true; })
    .map((o) => ({ ...o, body: o.body || clone((TEMPLATES.find((t) => t.id === o.template) || TEMPLATES[0]).body), demo: false }));
  if (mine.length) return mine;
  const fund = TEMPLATES.find((t) => t.id === 'tmpl_fund') || TEMPLATES[0];
  return [{ ontology_id: 'ont_demo', name: '演示基金（模板）', template: fund.id, body: clone(fund.body), demo: true }];
}

function recordOf(org) {
  const games = loadRuns().filter((r) => r.org === org.ontology_id);
  const lived = games.filter((r) => r.orgSurvived).length;
  return { games, lived, died: games.length - lived };
}

function bigCard(org, rec) {
  const body = org.body || {};
  const pos = Object.values(body.positions || {});
  const checks = Object.values(body.checks || {}).filter((c) => c.enabled !== false);
  const active = activeId() === org.ontology_id;
  return el('div', { class: 'mo-big' },
    el('div', { class: 'mo-big-h' },
      el('span', { class: 'mo-ava lg', 'aria-hidden': 'true' }, org.name.slice(0, 1)),
      el('div', { class: 'mo-big-tt' },
        el('b', {}, org.name),
        el('span', { class: 'lk-mono' }, org.fingerprint ? `指纹 ${org.fingerprint}` : '模板组织 · 发布后才有指纹'),
        el('span', { class: 'mo-hint' }, '指纹＝这个组织规矩的唯一编号，规矩改一个字就全变')),
      active ? el('span', { class: 'nte-chip pk' }, '下一局带它') : null),
    el('div', { class: 'mo-stats me-ostats' },
      [['参赛', rec.games.length, '局'], ['活下来', rec.lived, '局'], ['倒下', rec.died, '局']].map(([k, v, u], i) =>
        el('div', { class: 'mo-stat' + (i === 1 ? ' me' : '') }, el('span', {}, k), el('b', {}, v, el('small', {}, u))))),
    el('div', { class: 'mo-sec' }, el('span', { class: 'ov-k' }, `岗位 · ${pos.length}`), el('div', { class: 'mo-chips' }, pos.map((x) => el('span', { class: 'nte-chip' }, x.label)))),
    el('div', { class: 'mo-sec' }, el('span', { class: 'ov-k' }, `写死的规矩 · ${checks.length}`),
      el('ul', { class: 'mo-rules' }, checks.slice(0, 4).map((c) => el('li', {}, c.message)), checks.length > 4 ? el('li', { class: 'more' }, `还有 ${checks.length - 4} 条`) : null)),
    el('div', { class: 'mo-big-f' },
      org.demo ? el('a', { class: 'nte-pill y sm', href: 'create-org.html' }, '照着它建一个 →')
        : active ? el('a', { class: 'nte-pill y sm', href: 'map.html' }, '去模拟 →')
          : el('button', { type: 'button', class: 'nte-pill y sm', onclick: () => { try { localStorage.setItem(ORG_KEY, org.ontology_id); } catch (e) { /* ignore */ } render(); } }, '下一局带它进场')));
}

function gameRows(org, rec) {
  if (!rec.games.length) {
    return el('div', { class: 'xs-empty mo-empty' },
      el('span', { class: 'nte-num' }, el('b', {}, '0'), el('small', {}, 'games')),
      el('div', {}, el('b', {}, org.demo ? '这是模板，先建一个自己的组织' : '它还没进过剧本'),
        el('div', { class: 'xs-sub' }, '把组织带进任意剧本，冲击沿着供应和借贷传过来，看它能不能活下来。')));
  }
  return el('div', { class: 'mo-rows' }, rec.games.slice().sort((a, b) => b.at - a.at).map((r, i) =>
    el('div', { class: 'nte-row mo-row' + (r.orgSurvived ? '' : ' fail') },
      el('span', { class: 'nte-num' }, el('b', {}, rec.games.length - i), el('small', {}, 'game')),
      el('div', {}, el('div', { class: 't' }, r.title || r.scenario), el('div', { class: 'd' }, `结局：${r.ending} · ${r.weeks} 周`)),
      el('span', { class: 'mo-row-r' }, el('span', { class: 'nte-chip ' + (r.orgSurvived ? 'g' : 'r') }, r.orgSurvived ? '活下来了' : '倒下了')))));
}

function render() {
  const slot = document.querySelector('.lite-myorg');
  if (!slot) return;
  const list = orgList();
  const mine = list.filter((o) => !o.demo);
  if (!list.find((o) => o.ontology_id === ui.sel)) ui.sel = (list.find((o) => o.ontology_id === activeId()) || list[0]).ontology_id;
  const org = list.find((o) => o.ontology_id === ui.sel);
  const rec = recordOf(org);
  const all = mine.map(recordOf);

  slot.replaceChildren(el('div', { class: 'nte-panel mo', 'data-mark': 'MY ORGS' },
    el('div', { class: 'xs-head' },
      el('span', { class: 'nte-tab' }, el('i', { 'aria-hidden': 'true' }, '◆'), '我的组织'),
      el('span', { class: 'xs-sub' }, mine.length ? '你建的每个组织，进过的每一局，都记在这里' : '你还没建自己的组织，先看看模板长什么样'),
      el('a', { class: 'nte-pill y sm', href: 'create-org.html', style: 'margin-left:auto' }, '＋ 建一个组织')),
    el('div', { class: 'mo-body' },
      bigCard(org, rec),
      el('div', { class: 'mo-right' },
        el('div', { class: 'mo-grid', role: 'listbox', 'aria-label': '我的组织' },
          list.map((o) => {
            const on = o.ontology_id === ui.sel;
            const r = recordOf(o);
            return el('button', { type: 'button', role: 'option', 'aria-selected': on ? 'true' : 'false', class: 'mo-card' + (on ? ' cur' : ''), onclick: () => { ui.sel = o.ontology_id; render(); } },
              el('span', { class: 'mo-ava', 'aria-hidden': 'true' }, o.name.slice(0, 1)),
              el('span', { class: 'mo-card-b' }, el('b', {}, o.name), el('small', {}, r.games.length ? `${r.games.length} 局 · 活下来 ${r.lived}` : '还没进过剧本')),
              o.ontology_id === activeId() ? el('i', { class: 'mo-dot', title: '下一局带它' }) : null);
          }),
          el('a', { class: 'mo-card mo-new', href: 'create-org.html' }, el('span', { class: 'mo-ava', 'aria-hidden': 'true' }, '＋'), el('span', { class: 'mo-card-b' }, el('b', {}, '新建组织'), el('small', {}, '选模板或写一段话')))),
        el('div', { class: 'mo-sec' }, el('div', { class: 'sv-h' }, el('h3', {}, `${org.name} 的存活记录`)), gameRows(org, rec)))),
    el('div', { class: 'mo-profile' },
      el('span', { class: 'mo-ava', 'aria-hidden': 'true' }, '你'),
      el('b', {}, '@你'),
      el('span', {}, `建了 ${mine.length} 个组织 · 带进 ${all.reduce((n, r) => n + r.games.length, 0)} 局 · 活下来 ${all.reduce((n, r) => n + r.lived, 0)} 局`),
      el('span', { class: 'mo-profile-r' }, '组织的规矩和指纹公开可查，发布后谁也改不了'))));
}

window.addEventListener('storage', (e) => { if (/^loka\.lite\./.test(e.key || '')) render(); });
render();
