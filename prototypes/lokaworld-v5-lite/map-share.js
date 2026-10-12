// 地球 Online · 分发 (map.html): invite friends to back a side, dare them to take the
// opposite one, brag after 开奖 — and the friend's landing view when they open the link.
// The map's own take on share.js (which drives the city's question card): same rules —
// you must pick a side before forwarding, one-level rewards only, records in this
// browser (invites.js) so 我的 · 邀请 lists them. Links point back to map.html.

import { REWARD, newId, saveSent, markOpened, markJoined } from './invites.js';

const BINS = ['大跌', '小跌', '小涨', '大涨'];
const OPPOSITE = [3, 2, 1, 0];

function h(tag, attrs = {}, ...kids) {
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
async function copy(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch (e) { /* fall through */ }
  const ta = h('textarea', { style: 'position:fixed;left:-9999px' }, text);
  document.body.append(ta);
  ta.select();
  let ok = false;
  try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
  ta.remove();
  return ok;
}

/**
 * host: {
 *   question(qid?) → { qid, n, title, bins, odds|null, mine|null (index), settled, actual|null, aiHit, aiScore, pay } for
 *                    the selected question (or qid), null when there is none
 *   pick(qid, i)   — back option i with 10 Flux
 *   select(qid)    — show that question on the map
 *   busy()         — the demo or a fast-forward is running (no prompts then)
 * }
 */
export function createShare(host) {
  const layer = h('div', { class: 'ms-layer' });
  const promptEl = h('div', { class: 'ms-prompt', role: 'status', hidden: true });
  document.body.append(layer, promptEl);
  const sheet = { name: '我', mode: 'join', id: null, qid: null };
  let promptT = 0;

  function close() { layer.replaceChildren(); sheet.id = null; }
  function show(label, ...kids) {
    layer.replaceChildren(
      h('div', { class: 'lk-scrim', onclick: close }),
      h('section', { class: 'lk-panel modal narrow nte-panel ms-sheet', role: 'dialog', 'aria-modal': 'true', 'aria-label': label, 'data-mark': 'EARTH ONLINE' },
        h('button', { type: 'button', class: 'nte-close nte-sheet-x', 'aria-label': '关闭', onclick: close }, '✕'),
        ...kids));
    const f = layer.querySelector('.ms-body button, .ms-body input');
    if (f) f.focus({ preventScroll: true });
  }
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && layer.firstChild) close(); });

  const url = ({ name, qid, side, mode, id }) => {
    const u = new URL('map.html', location.href);
    u.search = ''; u.hash = '';
    u.searchParams.set('from', name || '我');
    u.searchParams.set('q', qid);
    if (side != null) u.searchParams.set('side', String(side));
    u.searchParams.set('mode', mode);
    if (id) u.searchParams.set('i', id);
    return u.toString();
  };

  const bars = (q, hi) => (q.odds
    ? h('div', { class: 'ms-bars' }, q.odds.map((p, i) => h('div', { class: 'ms-bar' + (i === hi ? ' on' : '') }, h('span', {}, q.bins[i]), h('i', {}, h('b', { style: `width:${p}%` })), h('em', {}, `${p}%`))))
    : h('p', { class: 'ms-note' }, 'AI 们还没开始推演，来抢先站队'));

  /** The card your friends see in the chat (the share preview). */
  function card(q, name, mode) {
    const who = name || '我';
    if (q.settled) {
      const hit = q.mine != null && q.mine === q.actual;
      return h('div', { class: 'ms-card' },
        h('span', { class: 'ms-kicker' }, '开奖战报 · 地球 Online'),
        h('strong', {}, q.mine != null ? (hit ? `${who} 猜中了「${q.bins[q.mine]}」 +${q.pay} Flux` : `${who} 站了「${q.bins[q.mine]}」，这次没猜中`) : `开奖了：结果是「${q.bins[q.actual]}」`),
        h('p', { class: 'ms-q' }, q.title),
        h('p', { class: 'ms-note' }, `AI 这次${q.aiHit ? '猜对了' : '猜错了'}，准确度 ${q.aiScore || '—'}。你能比 AI 准吗？`),
        h('span', { class: 'ms-foot' }, '下一期题目已经开放 · 点链接来站队'));
    }
    const dare = mode === 'dare' && q.mine != null;
    return h('div', { class: 'ms-card' },
      h('span', { class: 'ms-kicker' }, dare ? '挑战 · 敢不敢反着站' : '邀请 · 你站哪边'),
      h('strong', {}, dare ? `${who} 站「${q.bins[q.mine]}」，你敢站「${q.bins[OPPOSITE[q.mine]]}」吗？` : `${who} 站了「${q.bins[q.mine]}」`),
      h('p', { class: 'ms-q' }, q.title),
      bars(q, q.mine),
      h('span', { class: 'ms-foot' }, '开奖日当众打开 · 对错跟着名字一起公开'));
  }

  /** 分享: pick a side first (unless opened), then the link with your name. */
  function open(mode, qid) {
    if (mode) sheet.mode = mode;
    if (qid) sheet.qid = qid;
    const q = host.question(sheet.qid);
    if (!q) return;
    sheet.qid = q.qid;
    if (!sheet.id) sheet.id = newId();
    if (!q.settled && q.mine == null) {
      show('分享', h('div', { class: 'ms-body' },
        h('span', { class: 'nte-tab' }, '分享 · 转发必须站队'),
        h('h2', { class: 'ms-h' }, '先站队，才能转发'),
        h('p', { class: 'ms-q' }, q.title),
        h('p', { class: 'ms-note' }, '转发时要亮出立场：开奖后，你的名字会和对错一起被看见。'),
        h('div', { class: 'ms-sides' }, q.bins.map((b, i) => h('button', { type: 'button', onclick: () => { host.pick(q.qid, i); open(); } }, b)))));
      return;
    }
    const m = q.settled ? 'brag' : sheet.mode;
    const preview = h('div', { class: 'ms-preview' }, card(q, sheet.name, m));
    const link = () => url({ name: sheet.name, qid: q.qid, side: q.mine, mode: m, id: sheet.id });
    const remember = () => saveSent({ id: sheet.id, q: q.n, title: q.title, side: q.mine != null ? q.bins[q.mine] : null, mode: m, name: sheet.name });
    const box = h('input', { class: 'lk-in ms-link', readonly: true, value: link(), 'aria-label': '分享链接' });
    const btn = h('button', { type: 'button', class: 'nte-pill y', onclick: async () => { remember(); const ok = await copy(box.value); btn.textContent = ok ? '已复制 ✓' : '复制失败，请手动复制'; setTimeout(() => { btn.textContent = '复制链接，发给朋友'; }, 1800); } }, '复制链接，发给朋友');
    show(q.settled ? '晒战报' : '分享', h('div', { class: 'ms-body' },
      h('span', { class: 'nte-tab' }, q.settled ? '晒战报' : '分享'),
      q.settled ? null : h('div', { class: 'lk-segs ms-tabs', role: 'tablist' }, [['join', '邀请朋友站队'], ['dare', '挑战朋友反着站']].map(([k, t]) => h('button', { type: 'button', role: 'tab', class: 'lk-seg' + (sheet.mode === k ? ' on' : ''), 'aria-selected': String(sheet.mode === k), onclick: () => open(k) }, t))),
      preview,
      h('label', { class: 'ms-field' }, h('span', {}, '署名'), h('input', { class: 'lk-in', value: sheet.name, maxlength: '8', 'aria-label': '署名', oninput: (e) => { sheet.name = e.target.value.trim() || '我'; preview.replaceChildren(card(q, sheet.name, m)); box.value = link(); } })),
      box,
      h('div', { class: 'ms-actions' }, btn, h('button', { type: 'button', class: 'nte-pill ghost sm', onclick: () => { remember(); window.open(box.value, '_blank', 'noopener'); } }, '模拟朋友打开 ↗')),
      h('p', { class: 'ms-note' }, `朋友点开链接、完成第一次站队：朋友得新手 ${REWARD.friend} Flux，你得 +${REWARD.inviter} Flux。只算你直接邀请的人，每天最多 ${REWARD.dailyCap} 人。 `, h('a', { href: 'me.html#invite' }, '我的邀请记录 →'))));
  }

  /** The friend opens the link: who invited them, the question, one tap to back a side. */
  function landing(params) {
    const from = params.get('from');
    const who = !from || from === '我' ? '你的朋友' : from;
    const mode = params.get('mode') || 'join';
    const side = params.has('side') ? Number(params.get('side')) : null;
    const id = params.get('i');
    if (id) markOpened(id);
    const qid = params.get('q') || 'q1';
    host.select(qid);
    const q = host.question(qid);
    history.replaceState(null, '', location.pathname);
    if (!q) return;
    const dare = mode === 'dare' && side != null ? OPPOSITE[side] : null;
    const head = mode === 'brag' ? `${who} 晒了战报，轮到你了`
      : side != null ? (dare != null ? `${who} 站「${q.bins[side]}」，赌你不敢站「${q.bins[dare]}」` : `${who} 站了「${q.bins[side]}」`) : `${who} 邀请你来站队`;
    show('朋友的邀请', h('div', { class: 'ms-body' },
      h('span', { class: 'nte-tab' }, '来自朋友的邀请'),
      h('h2', { class: 'ms-h' }, head),
      h('p', { class: 'ms-q' }, q.title),
      q.settled ? h('p', { class: 'ms-note' }, `这道题已经开奖：结果是「${q.bins[q.actual]}」。下一期题目已经开放。`) : bars(q, side),
      q.settled ? null : h('p', { class: 'ms-note' }, '不用注册，点一下就能站队。开奖结果出来提醒你。'),
      q.settled ? null : h('div', { class: 'ms-sides' }, q.bins.map((b, i) => h('button', {
        type: 'button', class: (i === side ? 'friend' : '') + (i === dare ? ' dare' : ''),
        onclick: () => { host.pick(qid, i); if (id) markJoined(id, b); joined(qid, i, side, who); },
      }, b, i === side ? h('small', {}, who === '你的朋友' ? '朋友' : who) : null, i === dare ? h('small', {}, '反着站') : null))),
      h('button', { type: 'button', class: 'nte-pill ghost sm', onclick: close }, '先随便看看')));
  }
  function joined(qid, mine, side, who) {
    const q = host.question(qid);
    const verdict = side == null ? '' : side === mine ? `你和${who}站在同一边。` : `你和${who}对着干，开奖见分晓。`;
    show('已站队', h('div', { class: 'ms-body' },
      h('span', { class: 'nte-tab' }, '已站队 ✓'),
      h('h2', { class: 'ms-h' }, `你站了「${q.bins[mine]}」`),
      h('p', { class: 'ms-note' }, `${verdict}开奖结果出来第一时间告诉你。`),
      h('div', { class: 'ms-gift' }, h('b', {}, `新手礼包 ${REWARD.friend} Flux`), h('span', {}, '注册后到账（演示）')),
      h('div', { class: 'ms-actions' },
        h('button', { type: 'button', class: 'nte-pill y', onclick: () => { close(); tip(`演示：注册成功，${REWARD.friend} Flux 已到账`); } }, '注册，领取礼包'),
        h('button', { type: 'button', class: 'nte-pill ghost sm', onclick: () => open('join', qid) }, '也拉别人来站队'))));
  }

  // --- prompts: right after you back a side, right after 开奖 (the best moments to share) ---------
  function tip(text, actions = []) {
    clearTimeout(promptT);
    promptEl.hidden = false;
    promptEl.replaceChildren(h('span', {}, text),
      ...actions.map(([t, fn, y]) => h('button', { type: 'button', class: 'nte-pill sm ' + (y ? 'y' : 'ghost'), onclick: () => { promptEl.hidden = true; fn(); } }, t)),
      h('button', { type: 'button', class: 'ms-x', 'aria-label': '关闭提示', onclick: () => { promptEl.hidden = true; } }, '✕'));
    promptT = setTimeout(() => { promptEl.hidden = true; }, 9000);
  }
  function afterPick(qid, i, bins) {
    if (host.busy()) return;
    tip(`已站「${bins[i]}」。拉朋友来站队？`, [['邀请站队', () => open('join', qid), true], ['挑战反着站', () => open('dare', qid), false]]);
  }
  const bragged = new Set();
  function afterSettle(qid) {
    if (host.busy() || bragged.has(qid)) return;
    bragged.add(qid);
    const q = host.question(qid);
    if (!q || !q.settled) return;
    const line = q.mine != null ? (q.mine === q.actual ? `开奖了：你猜中了 +${q.pay} Flux！` : '开奖了：这次没猜中。') : `开奖了：AI ${q.aiHit ? '猜对了' : '猜错了'}。`;
    tip(line + ' 晒一下战报？', [['晒战报', () => open(null, qid), true]]);
  }

  return { open, landing, afterPick, afterSettle, isOpen: () => !!layer.firstChild };
}
