// 结算 views shared by the city (world-link.js: the 开奖 moment) and 档案馆
// (org-vault.js: the full 开奖报告). Layout follows 异环's 奖励预览: big italic numerals
// down the left, a capsule status on the right. Data comes from period.js verify().

import { VERIFY_STEPS, verify } from './period.js';
import { savePeriod } from './period.js';

export function el(tag, attrs = {}, ...kids) {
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

// the card shows 准确度 from a Brier rounded to two places; do the same so both read alike
export const acc = (brier) => Math.round((1 - Math.round(brier * 100) / 100 / 2) * 100);
const short = (b) => b.replace(/（.*）$/, '');
const STEP_EN = ['anchor', 'decrypt', 'hash', 'rules', 'data', 'score'];

/** The six checks. at = how many are shown; running = the next one is being checked. */
export function stepsList(res, at, running) {
  return el('div', { class: 'sv-steps' }, VERIFY_STEPS.map((t, i) => {
    const r = res && res.steps[i];
    const shown = !!r && i < at;
    const now = running && i === at;
    const cls = shown ? (r.ok ? ' ok' : ' fail') : now ? ' cur' : ' lock';
    return el('div', { class: 'nte-row sv-step' + cls },
      el('span', { class: 'nte-num' }, el('b', {}, i + 1), el('small', {}, STEP_EN[i])),
      el('div', {}, el('div', { class: 't' }, t), shown ? el('div', { class: 'd sv-mono' }, r.detail) : null),
      shown ? el('span', { class: 'nte-chip ' + (r.ok ? 'g' : 'r') }, r.ok ? '通过' : '失败')
        : now ? el('span', { class: 'nte-chip pk sv-pulse' }, '核对中')
          : el('span', { class: 'nte-chip' }, (res && res.failAt && i >= res.failAt) ? '未执行' : '待核对'));
  }));
}

export const failText = (n) => (n === 4 ? '锁好以后组织规矩被改过，指纹对不上，这期成绩不予公布。' : n === 3 ? '信封内容被改过，哈希对不上，这期成绩不予公布。' : `第 ${n} 步没通过，这期成绩不予公布。`);

/** Scores, the three-part hit test, 复盘 and the reallocation — the 开奖报告. */
export function reportView(p, res) {
  const bins = (p.topic.bins || []).map(short);
  const sc = res.scores;
  const rl = res.realloc;
  const parts = [];
  parts.push(el('div', { class: 'sv-sec' },
    el('div', { class: 'sv-h' }, el('h3', {}, '实际结果'), el('span', { class: 'nte-chip y sv-big-chip' }, bins[res.actual]), el('span', { class: 'sv-sub' }, `${p.topic.source || ''}`)),
    el('div', { class: 'sv-scores' },
      el('div', { class: 'sv-score me' }, el('span', {}, 'AI 准确度'), el('b', {}, acc(sc.brier)), el('small', {}, '满分 100')),
      el('div', { class: 'sv-score' }, el('span', {}, '大众'), el('b', {}, acc(sc.consensus)), el('small', {}, '大家平时怎么看')),
      el('div', { class: 'sv-score' }, el('span', {}, '瞎猜'), el('b', {}, acc(sc.lazy)), el('small', {}, '四个选项各猜 25%'))),
    el('span', { class: 'sv-sub' }, 'AI 要比大众准，才算有本事；比瞎猜还差，就说明它在乱猜。'),
    el('details', { class: 'nte-fold sv-geek' },
      el('summary', {}, '给懂行的人：分数怎么算'),
      el('div', { class: 'sv-geek-b' },
        el('p', {}, `主评分是 Brier 分（越低越准）：AI ${sc.brier.toFixed(3)} · 共识线 ${sc.consensus.toFixed(3)} · 懒人线 ${sc.lazy.toFixed(3)}。准确度 = (1 − Brier ÷ 2) × 100。`),
        el('p', {}, `辅助指标是对数分 ${sc.log.toFixed(3)}。结算必须同时报共识线和懒人线两条基线，缺一条成绩就不发布。`)))));
  parts.push(el('div', { class: 'sv-sec' },
    el('div', { class: 'sv-h' }, el('h3', {}, '算不算猜中'), el('span', { class: 'nte-chip ' + (res.hit ? 'y' : 'r') }, res.hit ? '猜中 · 三条全满足' : '没猜中')),
    el('div', { class: 'sv-hits' }, res.hits.map((x, i) => el('div', { class: 'nte-row' + (x.ok ? '' : ' fail') },
      el('span', { class: 'nte-num' }, el('b', {}, i + 1), el('small', {}, 'rule')),
      el('div', { class: 't' }, x.text),
      el('span', { class: 'nte-ok' + (x.ok ? '' : ' no') }, x.ok ? '✓' : '✕'))))));
  if (res.attribution) {
    const at = res.attribution;
    parts.push(el('div', { class: 'sv-sec' },
      el('div', { class: 'sv-h' }, el('h3', {}, '复盘'), el('span', { class: 'sv-sub' }, '没猜中，48 小时内必须公开：错在四层里的哪一层，签这一层的是谁')),
      el('div', { class: 'sv-attr' },
        el('div', { class: 'sv-attr-l' }, el('span', { class: 'sv-layer' }, at.layer.label), el('small', {}, `层 · ${at.layer.desc}`), el('span', { class: 'nte-chip' }, at.signer ? at.signer.vendor : '—')),
        el('div', {}, el('p', {}, at.why), el('p', { class: 'sv-fix' }, el('b', {}, '下期改什么 '), at.fix)))));
  }
  parts.push(el('div', { class: 'sv-sec' },
    el('div', { class: 'sv-h' }, el('h3', {}, `开奖后 · ${p.org.name}的调整`)),
    el('div', { class: 'sv-moves' },
      el('div', { class: 'sv-move' }, el('span', {}, '虚拟资本'), el('b', { class: rl.capital.delta >= 0 ? 'up' : 'down' }, `${rl.capital.delta >= 0 ? '+' : ''}${rl.capital.delta.toLocaleString()}`), el('small', {}, `现在 ${rl.capital.after.toLocaleString()}`)),
      el('div', { class: 'sv-move' }, el('span', {}, '岗位话语权'), el('div', { class: 'sv-weights' }, rl.weights.map((w) => el('div', {}, el('span', {}, w.label), el('b', { class: w.after >= w.before ? 'up' : 'down' }, `${w.before}→${w.after}%`))))),
      el('div', { class: 'sv-move' }, el('span', {}, '跟随权重'), el('small', { class: 'sv-follow' }, rl.follow)))));
  return el('div', { class: 'sv-report' }, parts);
}

/** Tamper switches + 再核对一次 (they only change this browser's demo data). */
export function tamperControls(p, rerun) {
  return el('div', { class: 'sv-sec sv-tamper' },
    el('div', { class: 'sv-h' }, el('h3', {}, '想看篡改会怎样'), el('span', { class: 'sv-sub' }, '打开一个开关，再核对一次')),
    el('label', { class: 'sv-switch' }, el('input', { type: 'checkbox', checked: p.tamper.rules ? true : null, onchange: (e) => { p.tamper.rules = e.target.checked; savePeriod(p); } }), el('span', {}, el('b', {}, '锁好以后偷偷改了一条组织规矩'), el('small', {}, '应在第 4 步失败'))),
    el('label', { class: 'sv-switch' }, el('input', { type: 'checkbox', checked: p.tamper.envelope ? true : null, onchange: (e) => { p.tamper.envelope = e.target.checked; savePeriod(p); } }), el('span', {}, el('b', {}, '偷偷改了信封里的数字'), el('small', {}, '应在第 3 步失败'))),
    el('button', { type: 'button', class: 'nte-pill w sm', onclick: rerun }, '再核对一次'));
}

/**
 * Run the six checks one by one. onTick({ i, res, done }) after each step. Saves the
 * result (or the failure) on the period. Returns a cancel function.
 */
export function ceremony(p, onTick, stepMs = 520) {
  let alive = true;
  (async () => {
    const res = await verify(p);
    if (!alive) return;
    let i = 0;
    onTick({ i, res, done: false });
    const step = () => {
      if (!alive) return;
      i++;
      const stop = res.failAt ? i >= res.failAt : i >= VERIFY_STEPS.length;
      if (stop) {
        if (!res.failAt) { p.settle = { ...res, settled_at: (p.settle && p.settle.settled_at) || new Date().toISOString() }; p.stage = 'settled'; delete p.lastFail; }
        else p.lastFail = { failAt: res.failAt, steps: res.steps };
        savePeriod(p);
        onTick({ i, res, done: true });
        return;
      }
      onTick({ i, res, done: false });
      setTimeout(step, stepMs);
    };
    setTimeout(step, stepMs);
  })();
  return () => { alive = false; };
}
