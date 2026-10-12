// 地球 Online · 新手引导 (map.html): six stops over the real UI — the clock, the
// institutions, the period's questions, the next-step button, the top-bar actions, the
// tools. A spotlight on each, a card beside it, 跳过 at any time. Seen once (finished or
// skipped) it stays off; 地图索引 has 「重看新手引导」.

const KEY = 'loka.lite.mapGuide.v1';
const STEPS = [
  ['#mp-title', '文明的时钟', '这是「地球 Online」的真实日期：文明第 40 天开局。每过一期加 20 天，城里的机构会赚钱、亏钱、清盘、诞生后代。'],
  ['.mk.org', '城里的机构', '每家机构都在自己的总部城市，只用一个公式下单。推演时它们从总部往题目所在地拉线押注，当天出手的会变粉。点一家能看它的来历，还能问它。'],
  ['#mp-cards', '本期的题', '每期 3 道题，开奖前锁定。点一张卡看题目详情：选哪个组织来推演、对比两个版本，你也可以自己站队押 10 Flux。'],
  ['#mp-cta .lk-cta', '下一步永远在这里', '开始推演 → 锁进保险箱 → 开奖 → 演化 → 进入下一期。推演中点它能打开推演台，看每一天的四步。'],
  ['#mp-acts', '自己动手', '「一键演示」把一整期自动走一遍，再快进 200 天；也可以自己出题、建组织，让你的组织进城参与输赢。'],
  ['#mp-tools', '工具', '保险箱里是锁好的信封；地图索引按区域和类别找机构，夜间模式也在里面；「重置」清空所有演示数据。'],
];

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
const seen = () => { try { return localStorage.getItem(KEY) === '1'; } catch (e) { return true; } };
const remember = () => { try { localStorage.setItem(KEY, '1'); } catch (e) { /* ignore */ } };

export function createGuide() {
  const root = h('div', { class: 'mg', role: 'dialog', 'aria-modal': 'true', 'aria-label': '新手引导', hidden: true });
  document.body.append(root);
  let i = -1;

  function place() {
    if (i < 0) return;
    const [sel, title, text] = STEPS[i];
    // the first visible match (institution labels off screen are hidden)
    const t = [...document.querySelectorAll(sel)].find((n) => n.getClientRects().length && getComputedStyle(n).visibility !== 'hidden');
    const r = t ? t.getBoundingClientRect() : { left: innerWidth / 2 - 1, top: innerHeight / 2 - 1, width: 2, height: 2 };
    const pad = 8;
    const hole = { x: r.left - pad, y: r.top - pad, w: r.width + pad * 2, h: r.height + pad * 2 };
    const W = Math.min(340, innerWidth - 24);
    const below = hole.y + hole.h + 12 + 170 < innerHeight;
    let x = Math.min(Math.max(12, hole.x + hole.w / 2 - W / 2), innerWidth - W - 12);
    let y = below ? hole.y + hole.h + 12 : Math.max(12, hole.y - 12 - 180);
    if (!below && hole.y < 200) { x = Math.min(innerWidth - W - 12, hole.x + hole.w + 12); y = Math.max(12, hole.y); }
    root.replaceChildren(
      h('div', { class: 'mg-hole', style: `left:${hole.x}px;top:${hole.y}px;width:${hole.w}px;height:${hole.h}px` }),
      h('div', { class: 'mg-card', style: `left:${x}px;top:${y}px;width:${W}px` },
        h('span', { class: 'mg-n' }, `${i + 1} / ${STEPS.length}`),
        h('b', {}, title),
        h('p', {}, text),
        h('div', { class: 'mg-f' },
          h('button', { type: 'button', class: 'nte-pill ghost-d sm', onclick: stop }, '跳过引导'),
          i > 0 ? h('button', { type: 'button', class: 'nte-pill ghost-d sm', onclick: () => go(i - 1) }, '上一步') : null,
          h('button', { type: 'button', class: 'nte-pill y sm', onclick: () => (i < STEPS.length - 1 ? go(i + 1) : stop()) }, i < STEPS.length - 1 ? '下一步' : '开始玩'))));
    const b = root.querySelector('.nte-pill.y');
    if (b) b.focus({ preventScroll: true });
  }
  function go(n) { i = n; root.hidden = false; place(); }
  function stop() { i = -1; root.hidden = true; root.replaceChildren(); remember(); }
  window.addEventListener('resize', place);
  document.addEventListener('keydown', (e) => { if (i >= 0 && e.key === 'Escape') stop(); });

  return {
    /** first visit only */
    maybeStart() { if (!seen()) setTimeout(() => { if (!seen()) go(0); }, 1600); },
    start: () => go(0),
    stop,
    active: () => i >= 0,
  };
}
