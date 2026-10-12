// Distribution layer for the plain-language v5 world page (prototype only).
//
// Adds, on top of the unchanged v5 component:
//   - an "邀请好友来站队" entry and share sheet: you must pick a side before
//     forwarding (转发站队), or dare a friend to take the opposite side (反着站);
//   - automatic prompts right after you pick a side and right after settlement
//     (晒战报 — the strongest moment to share);
//   - the friend's landing view: opening a share link skips onboarding and asks
//     "阿柚 站了「小涨」，你站哪边？" with one tap to join;
//   - one-level invite rewards copy (no multi-level referral, by design).
//
// It never touches component internals: it reads what the question card shows
// and drives the card's own buttons, so v5 updates don't break it. Nothing is
// sent anywhere — links only carry ?from=&q=&side=&mode=&i= for the landing view,
// and invite records stay in this browser (invites.js) for the 我的 · 邀请 tab.

import { REWARD, newId, saveSent, markOpened, markJoined } from './invites.js';

const BINS = ['大跌', '小跌', '小涨', '大涨'];
const OPPOSITE = { 大跌: '大涨', 小跌: '小涨', 小涨: '小跌', 大涨: '大跌' };

// --- reading and driving the v5 question card -------------------------------

function card() { return document.querySelector('.q-card'); }

// the card's words, one space between text nodes. Not innerText: that forces a layout on every
// read, and readCard runs every 500 ms — it was the biggest single cost of the city's first seconds
function textOf(node) {
  const w = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
  const out = [];
  for (let n = w.nextNode(); n; n = w.nextNode()) { const t = n.nodeValue.trim(); if (t) out.push(t); }
  return out.join(' ');
}

function readCard() {
  const c = card();
  if (!c) return null;
  const tab = [...c.querySelectorAll('[role="tab"]')].find((t) => t.getAttribute('aria-selected') === 'true');
  const odds = [...c.querySelectorAll('.q-bin')].map((b) => ({
    label: b.firstElementChild.textContent.trim(),
    p: parseInt(b.lastElementChild.textContent, 10) || 0,
  }));
  // the option rows are the bet buttons: label in the first cell, odds in the last
  const mineRow = c.querySelector('.q-bin[aria-pressed="true"]');
  const text = textOf(c);
  const settled = /实际结果：/.test(text);
  return {
    q: tab ? tab.textContent.trim() : '1',
    title: (c.querySelector('#q-title') || {}).textContent || '',
    odds,
    started: odds.some((o) => o.p !== 25),
    mine: mineRow ? mineRow.firstElementChild.textContent.trim() : null,
    settled,
    actual: settled ? (text.match(/实际结果：(\S+)/) || [])[1] : null,
    aiHit: /AI 猜对了/.test(text),
    aiScore: (text.match(/AI 准确度\s*(\d+)/) || [])[1] || null,
    myResult: (text.match(/你猜(中|错)了 · ([+-]\d+) Flux/) || []).slice(1),
  };
}

function pickSide(label) {
  const c = card();
  const b = c && [...c.querySelectorAll('.q-bin')].find((x) => x.firstElementChild.textContent.trim() === label);
  if (b) b.click();
  return !!b;
}

function selectQuestion(q) {
  const c = card();
  const t = c && [...c.querySelectorAll('[role="tab"]')].find((x) => x.textContent.trim() === String(q));
  if (t && t.getAttribute('aria-selected') !== 'true') t.click();
}

function skipGuide() {
  const b = [...document.querySelectorAll('button')].find((x) => x.textContent.trim() === '跳过引导');
  if (b) b.click();
}

const nextFrame = () => new Promise((r) => setTimeout(r, 120));

// --- tiny DOM helper ---------------------------------------------------------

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

// --- share links ---------------------------------------------------------------

function shareUrl({ name, q, side, mode, id }) {
  const u = new URL('world.html', location.href);
  u.search = '';
  u.hash = '';
  u.searchParams.set('from', name || '我');
  u.searchParams.set('q', q);
  if (side) u.searchParams.set('side', String(BINS.indexOf(side)));
  u.searchParams.set('mode', mode);
  if (id) u.searchParams.set('i', id);
  return u.toString();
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

// --- modal shell -----------------------------------------------------------------

let openModal = null;

function showModal(content, label) {
  closeModal();
  const box = h('div', { class: 'sh-modal', role: 'dialog', 'aria-modal': 'true', 'aria-label': label });
  const back = h('div', { class: 'sh-backdrop', onclick: (e) => { if (e.target === back) closeModal(); } }, box);
  box.append(content);
  document.body.append(back);
  openModal = back;
  const first = box.querySelector('button, input');
  if (first) first.focus();
  return box;
}

function closeModal() {
  if (openModal) { openModal.remove(); openModal = null; }
}

document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeModal(); });

// --- the shareable card preview ------------------------------------------------------

function oddsBars(st, highlight) {
  if (!st.started) return h('p', { class: 'sh-card-note' }, 'AI 们还没开始推演，来抢先站队');
  return h('div', { class: 'sh-bars' }, st.odds.map((o) => h('div', { class: 'sh-bar' + (o.label === highlight ? ' on' : '') },
    h('span', {}, o.label),
    h('i', {}, h('b', { style: 'width:' + o.p + '%' })),
    h('em', {}, o.p + '%'))));
}

function previewCard(st, name, mode) {
  const who = name || '我';
  if (st.settled) {
    const [hitWord, delta] = st.myResult;
    const headline = st.mine
      ? (hitWord === '中' ? `${who} 猜中了「${st.mine}」 ${delta} Flux` : `${who} 站了「${st.mine}」，这次没猜中`)
      : `开奖了：结果是「${st.actual}」`;
    return h('div', { class: 'sh-card' },
      h('span', { class: 'sh-card-kicker' }, '开奖战报 · LOKA 文明模拟'),
      h('strong', { class: 'sh-card-head' }, headline),
      h('p', { class: 'sh-card-q' }, st.title),
      h('p', { class: 'sh-card-note' }, `AI 这次${st.aiHit ? '猜对了' : '猜错了'}，准确度 ${st.aiScore || '—'} 分。你能比 AI 准吗？`),
      h('span', { class: 'sh-card-foot' }, '下一期题目已经开放 · 点链接来站队'));
  }
  const dare = mode === 'dare' && st.mine;
  return h('div', { class: 'sh-card' },
    h('span', { class: 'sh-card-kicker' }, dare ? '挑战 · 敢不敢反着站' : '邀请 · 你站哪边'),
    h('strong', { class: 'sh-card-head' }, dare ? `${who} 站「${st.mine}」，你敢站「${OPPOSITE[st.mine]}」吗？` : `${who} 站了「${st.mine}」`),
    h('p', { class: 'sh-card-q' }, st.title),
    oddsBars(st, st.mine),
    h('span', { class: 'sh-card-foot' }, '11/01 开奖 · 对错跟着名字一起公开'));
}

// --- share sheet -------------------------------------------------------------------

// One invite id per opened sheet; the record is only stored once the link is
// actually copied or opened.
const sheet = { name: '我', mode: 'join', id: null };

function openShare(preferMode) {
  if (preferMode) sheet.mode = preferMode;
  if (!openModal || !sheet.id) sheet.id = newId();
  const st = readCard();
  if (!st) { flash('先展开左侧的题目卡片'); return; }
  const body = h('div', { class: 'sh-body' });

  body.append(
    h('div', { class: 'sh-top' },
      h('span', { class: 'sh-kicker' }, st.settled ? '晒战报' : '分享 · 转发必须站队'),
      h('button', { type: 'button', class: 'sh-x', 'aria-label': '关闭', onclick: closeModal }, '×')));

  // 转发站队: no side, no forwarding (unless the question is already settled)
  if (!st.settled && !st.mine) {
    body.append(
      h('h2', { class: 'sh-h' }, '先站队，才能转发'),
      h('p', { class: 'sh-p' }, st.title),
      h('p', { class: 'sh-p sh-muted' }, '转发时要亮出立场：开奖后，你的名字会和对错一起被看见。'),
      h('div', { class: 'sh-sides' }, BINS.map((b) => h('button', {
        type: 'button', class: 'sh-side',
        onclick: async () => { seen.picks[st.q] = b; pickSide(b); await nextFrame(); openShare(); },
      }, b))));
    showModal(body, '分享');
    return;
  }

  if (!st.settled) {
    body.append(h('div', { class: 'sh-tabs', role: 'tablist' },
      [['join', '邀请朋友站队'], ['dare', '挑战朋友反着站']].map(([m, t]) => h('button', {
        type: 'button', role: 'tab', 'aria-selected': String(sheet.mode === m), class: 'sh-tab',
        onclick: () => { sheet.mode = m; openShare(); },
      }, t))));
  }

  const preview = h('div', { class: 'sh-preview' }, previewCard(st, sheet.name, st.settled ? 'join' : sheet.mode));
  const mode = st.settled ? 'brag' : sheet.mode;
  const link = () => shareUrl({ name: sheet.name, q: st.q, side: st.mine, mode, id: sheet.id });
  const remember = () => saveSent({ id: sheet.id, q: st.q, title: st.title, side: st.mine, mode, name: sheet.name });
  const linkBox = h('input', { class: 'sh-link', readonly: true, value: link(), 'aria-label': '分享链接' });
  const nameBox = h('input', {
    class: 'sh-name', value: sheet.name, maxlength: '8', 'aria-label': '署名',
    oninput: (e) => {
      sheet.name = e.target.value.trim() || '我';
      preview.replaceChildren(previewCard(st, sheet.name, st.settled ? 'join' : sheet.mode));
      linkBox.value = link();
    },
  });
  const copyBtn = h('button', {
    type: 'button', class: 'sh-primary',
    onclick: async () => { remember(); const ok = await copy(linkBox.value); copyBtn.textContent = ok ? '已复制 ✓' : '复制失败，请手动复制'; setTimeout(() => { copyBtn.textContent = '复制链接，发给朋友'; }, 1800); },
  }, '复制链接，发给朋友');

  body.append(
    preview,
    h('label', { class: 'sh-field' }, h('span', {}, '署名'), nameBox),
    h('div', { class: 'sh-linkrow' }, linkBox),
    h('div', { class: 'sh-actions' },
      copyBtn,
      h('button', { type: 'button', class: 'sh-ghost', onclick: () => { remember(); window.open(linkBox.value, '_blank', 'noopener'); } }, '模拟朋友打开 ↗')),
    h('p', { class: 'sh-reward' },
      `朋友点开链接、完成第一次预测后：朋友得新手 ${REWARD.friend} Flux，你得 +${REWARD.inviter} Flux。`,
      h('br'),
      `只算你直接邀请的人，不做多级分成；每天最多 ${REWARD.dailyCap} 人。`,
      h('br'),
      h('a', { class: 'sh-inline', href: 'me.html#invite' }, '查看我的邀请记录 →')));
  showModal(body, st.settled ? '晒战报' : '分享');
}

// --- friend's landing view ------------------------------------------------------------

async function landing(params) {
  const from = params.get('from');
  const who = !from || from === '我' ? '你的朋友' : from;
  const mode = params.get('mode') || 'join';
  const side = BINS[Number(params.get('side'))] || null;
  const q = params.get('q') || '1';
  const inviteId = params.get('i');
  if (inviteId) markOpened(inviteId);

  // wait for the page to come up, skip onboarding (and the black/yellow wipe it
  // plays — the wipe stays in the DOM and fades to opacity 0), then go to the question
  await settleIntoCity();
  selectQuestion(q);
  await nextFrame();
  const st = readCard();
  if (!st) return;

  const dareTarget = mode === 'dare' && side ? OPPOSITE[side] : null;
  const head = mode === 'brag'
    ? (side ? `${who} 站「${side}」猜中了，轮到你了` : `${who} 晒了战报，轮到你了`)
    : side ? (dareTarget ? `${who} 站「${side}」，赌你不敢站「${dareTarget}」` : `${who} 站了「${side}」`) : `${who} 邀请你来站队`;

  const body = h('div', { class: 'sh-body' },
    h('div', { class: 'sh-top' },
      h('span', { class: 'sh-kicker' }, '来自朋友的邀请'),
      h('button', { type: 'button', class: 'sh-x', 'aria-label': '关闭', onclick: closeModal }, '×')),
    h('h2', { class: 'sh-h' }, head),
    h('p', { class: 'sh-p' }, st.title),
    st.settled
      ? h('p', { class: 'sh-p sh-muted' }, `这道题已经开奖：结果是「${st.actual}」。下一期题目已经开放。`)
      : oddsBars(st, side),
    st.settled ? null : h('p', { class: 'sh-p sh-muted' }, '不用注册，点一下就能站队。11/01 开奖，结果出来提醒你。'),
    st.settled ? null : h('div', { class: 'sh-sides' }, BINS.map((b) => h('button', {
      type: 'button',
      class: 'sh-side' + (b === side ? ' friend' : '') + (b === dareTarget ? ' dare' : ''),
      onclick: async () => { seen.picks[st.q] = b; pickSide(b); if (inviteId) markJoined(inviteId, b); await nextFrame(); joined(b, side, who); },
    }, b, b === side ? h('small', {}, who === '你的朋友' ? '朋友' : who) : null, b === dareTarget ? h('small', {}, '反着站') : null))),
    h('button', { type: 'button', class: 'sh-ghost sh-block', onclick: closeModal }, '先随便看看'));
  showModal(body, '朋友的邀请');
}

function joined(mine, friendSide, who) {
  const same = friendSide && mine === friendSide;
  const verdict = !friendSide ? '' : same ? `你和${who}站在同一边。` : `你和${who}对着干，开奖见分晓。`;
  const body = h('div', { class: 'sh-body' },
    h('div', { class: 'sh-top' },
      h('span', { class: 'sh-kicker' }, '已站队 ✓'),
      h('button', { type: 'button', class: 'sh-x', 'aria-label': '关闭', onclick: closeModal }, '×')),
    h('h2', { class: 'sh-h' }, `你站了「${mine}」`),
    h('p', { class: 'sh-p' }, `${verdict}11/01 开奖，结果出来第一时间告诉你。`),
    h('div', { class: 'sh-gift' },
      h('strong', {}, `新手礼包 ${REWARD.friend} Flux`),
      h('span', {}, '注册后到账，开奖时用它领取结果（演示）')),
    h('div', { class: 'sh-actions' },
      h('button', { type: 'button', class: 'sh-primary', onclick: () => { closeModal(); flash(`演示：注册成功，${REWARD.friend} Flux 已到账`); } }, '注册，领取礼包'),
      h('button', { type: 'button', class: 'sh-ghost', onclick: () => openShare('join') }, '也拉别人来站队')));
  showModal(body, '已站队');
}

// --- prompts after picking a side and after settlement ------------------------------------

let promptEl = null;
let promptTimer = 0;

function prompt(text, actions) {
  if (promptEl) promptEl.remove();
  clearTimeout(promptTimer);
  promptEl = h('div', { class: 'sh-prompt', role: 'status' },
    h('span', {}, text),
    h('div', { class: 'sh-prompt-actions' }, actions.map(([label, fn, primary]) => h('button', {
      type: 'button', class: primary ? 'sh-primary sm' : 'sh-ghost sm',
      onclick: () => { promptEl.remove(); promptEl = null; fn(); },
    }, label))),
    h('button', { type: 'button', class: 'sh-x sm', 'aria-label': '关闭提示', onclick: () => { promptEl.remove(); promptEl = null; } }, '×'));
  document.body.append(promptEl);
  promptTimer = setTimeout(() => { if (promptEl) { promptEl.remove(); promptEl = null; } }, 9000);
}

function flash(text) { prompt(text, []); }

const seen = { picks: {}, settled: {} };
let quietUntil = 0;

function watch() {
  if (document.hidden) return;
  const st = readCard();
  if (!st || openModal || Date.now() < quietUntil) return;
  const key = st.q;
  if (st.settled) {
    if (!seen.settled[key]) {
      seen.settled[key] = true;
      const [hitWord, delta] = st.myResult;
      const line = st.mine ? (hitWord === '中' ? `开奖了：你猜中了 ${delta} Flux！` : '开奖了：这次没猜中。') : `开奖了：AI ${st.aiHit ? '猜对了' : '猜错了'}。`;
      prompt(line + ' 晒一下战报？', [['晒战报', () => openShare(), true]]);
    }
    return;
  }
  if (st.mine && seen.picks[key] !== st.mine) {
    seen.picks[key] = st.mine;
    prompt(`已站「${st.mine}」。拉朋友来站队？`, [
      ['邀请站队', () => openShare('join'), true],
      ['挑战反着站', () => openShare('dare'), false],
    ]);
  }
}

// --- boot -------------------------------------------------------------------------------

function boot() {
  // the entry is a button in the 工具 dock (build.mjs adds it); the page re-renders, so listen on the document
  document.addEventListener('click', (e) => { if (e.target.closest('.lite-dock-invite')) openShare(); });

  // remember the sides already picked before we started watching
  const st0 = readCard();
  if (st0 && st0.mine) seen.picks[st0.q] = st0.mine;

  const params = new URLSearchParams(location.search);
  if (params.has('from')) {
    quietUntil = Date.now() + 4000; // let the landing view come up before any prompt
    landing(params);
  } else if (params.has('invite')) {
    // arriving from 我的 · 邀请 → 去邀请: go straight to the share sheet
    quietUntil = Date.now() + 4000;
    settleIntoCity().then(() => openShare('join'));
  }
  setInterval(watch, 500);
}

// Skip onboarding and wait for the wipe it triggers to finish.
async function settleIntoCity() {
  for (let i = 0; i < 50 && !card(); i++) await nextFrame();
  await new Promise((r) => setTimeout(r, 900));
  skipGuide();
  await nextFrame();
  const wipeShowing = () => { const w = document.querySelector('.n-wipe'); return w && getComputedStyle(w).opacity !== '0'; };
  for (let i = 0; i < 30 && wipeShowing(); i++) await nextFrame();
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
else boot();
