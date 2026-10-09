// 我的 · 邀请 tab for the lite prototype. The tab and an empty
// <div class="lite-inv" data-dc-external> slot are added by build.mjs; this
// script fills the slot whenever it appears, from the invite records that
// share.js keeps in localStorage (plus bundled examples, see invites.js).

import { REWARD, allRecords, clearLive, onChange } from './invites.js';

const OPPOSITE = { 大跌: '大涨', 小跌: '小涨', 小涨: '小跌', 大涨: '大跌' };
const MODE = { join: '邀请站队', dare: '挑战反着站', brag: '晒战报' };

function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const k of kids.flat()) if (k != null && k !== false) el.append(k.nodeType ? k : document.createTextNode(String(k)));
  return el;
}

function when(ts) {
  const d = Date.now() - ts;
  if (d < 60e3) return '刚刚';
  if (d < 3600e3) return Math.floor(d / 60e3) + ' 分钟前';
  const t = new Date(ts);
  const p = (n) => String(n).padStart(2, '0');
  return `${p(t.getMonth() + 1)}/${p(t.getDate())} ${p(t.getHours())}:${p(t.getMinutes())}`;
}

function status(r) {
  if (r.friend) {
    const accepted = r.mode === 'dare' && r.friend.side === OPPOSITE[r.side];
    return { text: `${r.friend.name} 站了「${r.friend.side}」${accepted ? ' · 接受挑战' : ''}`, cls: 'ok' };
  }
  if (r.opens > 0) return { text: '已打开 · 还没站队', cls: 'wait' };
  return { text: '还没打开', cls: 'idle' };
}

function reward(r) {
  if (r.friend) return r.reward > 0 ? { text: `+${r.reward} Flux`, cls: 'ok' } : { text: '今日奖励已满', cls: 'idle' };
  return { text: `首次预测后 +${REWARD.inviter}`, cls: 'idle' };
}

function render(slot) {
  const recs = allRecords();
  const joined = recs.filter((r) => r.friend);
  const second = recs.reduce((n, r) => n + (r.children || []).filter((c) => c.joined).length, 0);
  const flux = recs.reduce((n, r) => n + (r.reward || 0), 0);
  const today = new Date().toISOString().slice(0, 10);
  const rewardedToday = recs.filter((r) => r.live && r.friend && r.reward > 0 && r.friend.day === today).length;
  const hasLive = recs.some((r) => r.live);

  const stats = [
    ['已发出邀请', recs.length],
    ['朋友已站队', joined.length],
    ['邀请到账', flux + ' Flux'],
    ['今天还能奖励', Math.max(0, REWARD.dailyCap - rewardedToday) + ' 人'],
  ];

  const rows = recs.map((r) => {
    const s = status(r);
    const w = reward(r);
    return h('li', { class: 'inv-row' + (r.live ? ' live' : '') },
      h('span', { class: 'inv-when' }, when(r.at)),
      h('span', { class: 'inv-mode ' + r.mode }, MODE[r.mode] || r.mode),
      h('span', { class: 'inv-q' },
        h('strong', {}, r.title || '第 ' + r.q + ' 题'),
        h('em', {}, r.side ? `你站「${r.side}」` : ''),
        r.example ? h('i', { class: 'inv-ex' }, '示例') : null),
      h('span', { class: 'inv-status ' + s.cls }, s.text),
      h('span', { class: 'inv-reward ' + w.cls }, w.text));
  });

  const tree = h('ul', { class: 'inv-tree' },
    h('li', { class: 'root' }, h('span', { class: 'node me' }, '你'),
      h('ul', {}, joined.map((r) => h('li', {},
        h('span', { class: 'node' }, r.friend.name, h('small', {}, `${MODE[r.mode]} · +${r.reward || 0}`)),
        (r.children || []).length ? h('ul', {}, r.children.map((c) => h('li', {},
          h('span', { class: 'node second' + (c.joined ? '' : ' pending') }, c.name, h('small', {}, c.joined ? '二度 · 不分成' : '已打开'))))) : null)))));

  const pendingLinks = recs.filter((r) => !r.friend).length;

  slot.replaceChildren(
    h('div', { class: 'inv-plate' }, stats.map(([k, v]) => h('div', {}, h('span', {}, k), h('strong', { class: 'r-num' }, v)))),
    h('div', { class: 'inv-grid' },
      h('section', { class: 'r-card inv-list', 'aria-labelledby': 'inv-list-title' },
        h('div', { class: 'inv-head' },
          h('h2', { id: 'inv-list-title', class: 'r-h' }, '邀请记录'),
          h('a', { class: 'inv-cta', href: 'world.html?invite=1' }, '去邀请 →')),
        rows.length ? h('ul', { class: 'inv-rows' }, rows) : h('p', { class: 'inv-empty' }, '还没有邀请记录'),
        h('p', { class: 'inv-note' }, hasLive
          ? '带「示例」的是演示数据；其余是你在这台浏览器里发出的邀请。'
          : '下面都是示例。去城里站个队、复制链接或点「模拟朋友打开」，你的真实邀请就会出现在最上面。'),
        hasLive ? h('button', { type: 'button', class: 'inv-clear', onclick: () => { clearLive(); render(slot); } }, '清空我的演示记录') : null),
      h('aside', { class: 'inv-side' },
        h('section', { class: 'inv-graph', 'aria-labelledby': 'inv-graph-title' },
          h('div', { class: 'inv-head' },
            h('h2', { id: 'inv-graph-title', class: 'r-h', style: 'color: #FFD60A' }, '邀请关系'),
            h('span', { class: 'inv-k' }, '你的 K = ', h('strong', { class: 'r-num' }, String(joined.length)))),
          joined.length ? tree : h('p', { class: 'inv-empty dark' }, '还没有朋友站队'),
          h('p', { class: 'inv-graph-note' }, `你直接带来 ${joined.length} 人，他们又带来 ${second} 人（二度只展示，不分成）。还有 ${pendingLinks} 个链接在等朋友回应。`)),
        h('section', { class: 'r-card inv-rules', 'aria-labelledby': 'inv-rules-title' },
          h('h2', { id: 'inv-rules-title', class: 'r-h' }, '规则'),
          h('ul', {},
            h('li', {}, `朋友完成第一次预测，你得 +${REWARD.inviter} Flux，朋友得新手 ${REWARD.friend} Flux。只注册不算。`),
            h('li', {}, '只奖励你直接邀请的人，不做多级分成。'),
            h('li', {}, `每天最多奖励 ${REWARD.dailyCap} 人，防止刷号。`),
            h('li', {}, 'K 值 = 平均每个人带来几个新人。K 大于 1，城市就会自己长大。')),
          h('span', { class: 'inv-fine' }, 'Flux 是站内积分，不涉及真钱。')))));
}

function mount() {
  document.querySelectorAll('.lite-inv').forEach((slot) => { if (!slot.firstChild) render(slot); });
}

new MutationObserver(mount).observe(document.body, { childList: true, subtree: true });
onChange(() => document.querySelectorAll('.lite-inv').forEach(render));
mount();
