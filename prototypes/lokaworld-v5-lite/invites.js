// Invite records for the lite prototype — no backend, so they live in this
// browser's localStorage. share.js writes a record when you copy a link or
// "模拟朋友打开"; the friend's landing view (another tab, same browser) marks it
// opened / joined; me-invites.js reads it. Example records are bundled so the
// 我的 · 邀请 tab is never empty; live ones are flagged so the UI can tell them apart.

const KEY = 'loka.lite.invites.v1';
export const REWARD = { friend: 50, inviter: 20, dailyCap: 5 };
const FRIEND_NAMES = ['雨晴', '大卫', '阿树', 'Momo', '小北', '可可', '阿杰', 'Lily'];

function read() {
  try {
    const raw = localStorage.getItem(KEY);
    const v = raw ? JSON.parse(raw) : [];
    return Array.isArray(v) ? v : [];
  } catch (e) { return []; }
}

function write(list) {
  try { localStorage.setItem(KEY, JSON.stringify(list)); } catch (e) { /* private mode etc. */ }
}

export function newId() {
  return Math.random().toString(36).slice(2, 8);
}

const today = () => new Date().toISOString().slice(0, 10);

/** Create or refresh the record behind a share link. */
export function saveSent({ id, q, title, side, mode, name }) {
  const list = read();
  const i = list.findIndex((r) => r.id === id);
  const rec = { ...(i >= 0 ? list[i] : { opens: 0, friend: null, reward: 0 }), id, q, title, side, mode, name, at: Date.now() };
  if (i >= 0) list[i] = rec; else list.unshift(rec);
  write(list);
}

export function markOpened(id) {
  const list = read();
  const r = list.find((x) => x.id === id);
  if (!r) return;
  r.opens = (r.opens || 0) + 1;
  write(list);
}

/** Friend picked a side from the landing view: first prediction → inviter reward (capped per day). */
export function markJoined(id, side) {
  const list = read();
  const r = list.find((x) => x.id === id);
  if (!r || r.friend) return;
  const rewardedToday = list.filter((x) => x.friend && x.reward > 0 && x.friend.day === today()).length;
  const name = FRIEND_NAMES[list.filter((x) => x.friend).length % FRIEND_NAMES.length];
  r.friend = { name, side, at: Date.now(), day: today() };
  r.reward = rewardedToday < REWARD.dailyCap ? REWARD.inviter : 0;
  write(list);
}

export function clearLive() { write([]); }

export function onChange(fn) {
  window.addEventListener('storage', (e) => { if (e.key === KEY) fn(); });
}

/** Live records first, then the bundled examples. */
export function allRecords() {
  return [...read().map((r) => ({ ...r, live: true })), ...EXAMPLES];
}

const day = (s) => new Date(s).getTime();

// Bundled examples: one level of reward only; second-degree joins are shown but earn nothing.
const EXAMPLES = [
  { id: 'ex1', example: true, q: '1', title: 'AI Agent 这个月还会更火吗？', side: '小涨', mode: 'dare', name: '我', at: day('2026-10-06T20:14:00'), opens: 3,
    friend: { name: '阿诺', side: '小跌', at: day('2026-10-06T20:31:00') }, reward: 20,
    children: [{ name: 'Leo', joined: true }, { name: '安安', joined: false }] },
  { id: 'ex2', example: true, q: '2', title: 'AI 机房缺电，卖电的 Bloom Energy 这个月股价会涨吗？', side: '大涨', mode: 'join', name: '我', at: day('2026-10-05T12:02:00'), opens: 1,
    friend: { name: 'Kai', side: '大涨', at: day('2026-10-05T13:40:00') }, reward: 20,
    children: [{ name: '小满', joined: true }] },
  { id: 'ex3', example: true, q: '3', title: 'USDC（一种稳定币）这个月会变多还是变少？', side: '小涨', mode: 'join', name: '我', at: day('2026-10-04T09:30:00'), opens: 2,
    friend: null, reward: 0, children: [] },
  { id: 'ex4', example: true, q: '2', title: 'AI 机房缺电，卖电的 Bloom Energy 这个月股价会涨吗？', side: '大涨', mode: 'dare', name: '我', at: day('2026-10-03T22:10:00'), opens: 0,
    friend: null, reward: 0, children: [] },
];
