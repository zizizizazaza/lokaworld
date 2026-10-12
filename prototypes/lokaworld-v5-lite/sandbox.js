// 沙盘 — stage 3 of the civilisation simulation, as the city plays it (the diagram's
// 「跑模拟文明」 box). Everything here is derived from one period's simulation in
// period.js, so the map, the question card, the 推演台 and the exchange all show the
// same thing:
//
//   ① 消息进来 ② 研究机构出报告、大 V 转述 ③ 各家决策 ④ 汇总
//   ③ has two kinds of participant: institutions decide with one formula each
//      (dayPositions), your organisation decides post by post (period.js orgChain)
//   ④ is the four odds plus 分歧度 — how far apart the participants are (divergence)
//
// and the loop around it: 质疑 / 补充 / 随便改 (challengeOptions → assumptions → rerun as a
// new version), 随便重开 (same assumptions, new random seed: period.js reroll) and talking
// to the city's roles (answer — canned wording picked by keywords, no model behind it).

import { FORMULAS, INST_DEFAULT, SIZES, DEFAULT_ROSTER, instConfig, pickBin } from './period.js';

// l / t: where each one stands in world.html's own O table (% of the camera);
// ml / mt: where it stands on the lite map, grouped by what it does — the money in the 基金街
// (right of the 交易所), the news in the 消息区 (研究所 → KOL, left of it), the 散户 below,
// so the arcs read 研究所 → KOL → 散户 → 交易所. world.html's O table follows these (build.mjs).
export const ORGS = [
  { k: 'BANK', name: '宏观基金', en: 'MACRO FUND', l: 50.0, t: 4.56, ml: 67.5, mt: 44, rule: '跟基本面：哪个选项现在最可能，就买哪个' },
  { k: 'MER', name: '趋势基金', en: 'TREND FUND', l: 56.58, t: 15.06, ml: 77, mt: 44, rule: '追涨：哪个选项涨得最快，就追哪个' },
  { k: 'AUR', name: '套利基金', en: 'ARBITRAGE', l: 43.25, t: 18.67, ml: 77, mt: 75, rule: '反向：哪个选项比大众预期贵得最多，就卖哪个' },
  { k: 'PRESS', name: 'KOL 联盟', en: 'KOL', l: 30.6, t: 32.72, ml: 41, mt: 62, rule: '转述：有新消息就放大转发，没有就不动' },
  { k: 'STAR', name: '做空者', en: 'SHORT SELLER', l: 68.88, t: 33.22, ml: 67.5, mt: 64, rule: '唱空：赌最热门的选项会落空' },
  { k: 'CAFE', name: '事件驱动基金', en: 'EVENT DRIVEN', l: 76.85, t: 49.61, ml: 67.5, mt: 75, rule: '只看消息：消息指向哪个选项，就买哪个' },
  { k: 'FARM', name: '散户', en: 'RETAIL', l: 71.22, t: 58.69, ml: 52, mt: 70, rule: '跟风：两天前 KOL 喊什么，今天就买什么' },
  { k: 'LAB', name: '研究所', en: 'RESEARCH', l: 58.14, t: 60.33, ml: 41, mt: 47, rule: '出报告：只在有消息的那天表态' },
  { k: 'ZERO', name: '早期 VC', en: 'EARLY VC', l: 49.48, t: 74.22, ml: 77, mt: 64, rule: '押冷门：赌两头最便宜的那个极端选项' },
];
export const ORG_BY_KEY = Object.fromEntries(ORGS.map((o) => [o.k, o]));

/**
 * The institutions a period ran with (文明演化: the roster changes from period to period —
 * some are wound up, descendants and newcomers join). Each entry: { id, base, name, en, f, size }.
 */
export function rosterOf(p) {
  return ((p && p.roster) || DEFAULT_ROSTER).map((r) => {
    const o = ORG_BY_KEY[r.base] || {};
    return { ...r, name: r.name || o.name || r.id, en: r.en || o.en || '' };
  });
}
export const orgIn = (p, id) => rosterOf(p).find((r) => r.id === id) || null;
const argmax = (v) => v.indexOf(Math.max(...v));
const pct = (x) => Math.round(x * 100);
export const shortBins = (p) => (p.topic.bins || ['大跌', '小跌', '小涨', '大涨']).map((b) => String(b).replace(/（.*）$/, ''));

/**
 * ③ institutions: what each one does on day d (1–20), by its one formula — the one 随便改
 * gave it in this version, if any. Returns { BANK: { bin, verb, text, quiet, out }, … };
 * quiet = it did nothing that day, out = it sits this version out.
 */
export function dayPositions(p, d) {
  const sim = p.sim;
  if (!sim || !sim.days.length) return {};
  const day = sim.days[Math.max(1, Math.min(d, sim.days.length)) - 1];
  const prev = d > 1 ? sim.days[d - 2].price : p.topic.consensus;
  // from day 20 the city shows this version's result (200 runs), not the one run
  const price = d >= 20 ? sim.dist : day.price;
  const bins = shortBins(p);
  const twoAgo = d > 2 ? sim.days[d - 3] : null;
  // percentages as the card shows them (whole numbers that add up to 100)
  const shown = oddsAt(p, d);
  const mkt = { price, prev, cons: p.topic.consensus, news: day.shockBin, news2: twoAgo ? twoAgo.shockBin : null };
  const cfg = instConfig(sim.assumptions, p.roster);
  return Object.fromEntries(rosterOf(p).map((o) => {
    const c = cfg[o.id];
    if (!c.size) return [o.id, { bin: null, verb: '不参与', quiet: true, out: true, text: '这一版不参与' }];
    const x = pickBin(c.f, mkt);
    return [o.id, { ...x, sign: FORMULAS[c.f].sign, pct: shown[x.bin], text: `${x.verb}「${bins[x.bin]}」${x.quiet ? '' : ' ' + shown[x.bin] + '%'}` }];
  }));
}

/** An institution's formula in this version: { f, size, name, rule, changed }. */
export function formulaOf(p, k) {
  const own = orgIn(p, k) || { f: INST_DEFAULT[k] || 'fund', size: 1 };
  const c = instConfig((p.sim && p.sim.assumptions) || [], p.roster)[k] || { f: own.f, size: own.size };
  const F = FORMULAS[c.f];
  return { ...c, name: F.name, rule: F.rule, changed: c.f !== own.f || c.size !== (own.size == null ? 1 : own.size) };
}
export { FORMULAS, INST_DEFAULT, SIZES };

/** The bin each participant is leaning to on day d — the 9 institutions plus your organisation. */
function leanings(p, d) {
  const pos = dayPositions(p, d);
  const day = p.sim.days[Math.max(1, Math.min(d, p.sim.days.length)) - 1];
  // short sellers and contrarians bet against an option, so they lean nowhere in particular
  const list = Object.values(pos).map((x) => (x.out || x.sign < 0 ? null : x.bin)).filter((x) => x != null);
  list.push(argmax(day.org));
  return list;
}

/** ④ 分歧度: share of participants not on the most popular option (0 = all agree). */
export function divergence(p, d = 20) {
  if (!p.sim) return null;
  const l = leanings(p, d);
  const counts = [0, 0, 0, 0];
  l.forEach((b) => { counts[b]++; });
  const v = 1 - Math.max(...counts) / l.length;
  const label = v >= 0.5 ? '分歧很大' : v >= 0.3 ? '有分歧' : '基本一致';
  return { v, pct: Math.round(v * 100), label, counts };
}

/** What the map shows over the institutions on day d: a few of them, not all nine at once. */
export function mapActs(p, d) {
  if (!p.sim || d < 1) return [];
  const pos = dayPositions(p, d);
  const day = p.sim.days[Math.min(d, p.sim.days.length) - 1];
  const order = day.shockBin != null ? ['LAB', 'PRESS', 'CAFE', 'MER'] : [['BANK', 'STAR'], ['MER', 'AUR'], ['FARM', 'ZERO'], ['AUR', 'BANK'], ['STAR', 'FARM']][d % 5];
  return order.filter((k) => pos[k] && !pos[k].quiet).map((k) => [k, pos[k].text]);
}

/**
 * ② on the map, from the run itself: who passed what to whom on day d.
 *   news today      研究所 → KOL (report), KOL → 散户 (relay; louder KOL = more of them),
 *                   研究所 → the institutions that traded on it
 *   news 2 days ago 散户 → 交易所 (they arrive late)
 *   any day         an institution that changed its position → 交易所
 * Node ids are world.html's: the O table keys, R1–R3 (散户 on the street), EXC (交易所).
 */
export function arcLinks(p, d) {
  if (!p.sim || d < 1) return [];
  const sim = p.sim;
  const day = sim.days[Math.min(d, sim.days.length) - 1];
  const pos = dayPositions(p, d);
  const prevPos = d > 1 ? dayPositions(p, d - 1) : {};
  const live = (k) => pos[k] && !pos[k].quiet;
  const gone = (k) => !pos[k] || pos[k].out;
  const L = [];
  if (day.shockBin != null) {
    if (live('LAB') && !gone('PRESS')) L.push(['LAB', 'PRESS']);
    if (live('PRESS')) {
      L.push(['PRESS', 'R1']);
      if (sim.kolGain >= 1) L.push(['PRESS', 'R2']);
      if (sim.kolGain > 1) L.push(['PRESS', 'R3']);
    }
    ['CAFE', 'MER', 'BANK'].forEach((k) => { if (live(k) && pos[k].bin === day.shockBin && !gone('LAB')) L.push(['LAB', k]); });
  }
  const two = d > 2 ? sim.days[d - 3] : null;
  if (two && two.shockBin != null && live('FARM')) L.push(['R1', 'EXC'], ['R2', 'EXC'], ['R3', 'EXC']);
  rosterOf(p).forEach(({ id }) => {
    if (id === 'LAB' || id === 'PRESS' || !live(id)) return;
    if (!prevPos[id] || prevPos[id].bin !== pos[id].bin) L.push([id, 'EXC']);
  });
  const seen = new Set();
  return L.filter(([a, b]) => { const k = a + b; if (seen.has(k)) return false; seen.add(k); return true; }).slice(0, 6);
}

/** Card / board odds for day d (whole numbers adding to 100): the run on 1–19, this version's result from 20. */
export function oddsAt(p, d) {
  if (!p.sim) return null;
  const v = d >= 20 ? p.sim.dist : p.sim.days[Math.max(1, d) - 1].price;
  const r = v.map((x) => Math.round(x * 100));
  r[argmax(r)] += 100 - r.reduce((a, b) => a + b, 0);
  return r;
}

// --- 质疑 / 补充 ---------------------------------------------------------------------------
/** The things you can push back on for this version, built from its own news. */
export function challengeOptions(p) {
  const bins = shortBins(p);
  const shocks = (p.sim ? p.sim.shocks : []).filter((sh) => !sh.added);
  const used = new Set((p.sim ? p.sim.shocks : []).map((sh) => sh.day));
  const freeDay = (from) => { for (let d = from; d < 20; d++) if (!used.has(d)) return d; return 19; };
  return {
    news: shocks.map((sh) => ({
      day: sh.day, text: sh.text, bin: bins[sh.bin],
      heavier: { kind: 'weight', day: sh.day, factor: 1.8, text: `「${sh.text}」被低估了，应该更看重` },
      lighter: { kind: 'weight', day: sh.day, factor: 0.4, text: `「${sh.text}」被高估了，应该看轻` },
      drop: { kind: 'drop', day: sh.day, text: `「${sh.text}」不可信，不该算进去` },
    })),
    add: bins.map((b, i) => ({ kind: 'add', day: freeDay(4 + i * 3), bin: i, s: 0.42, news: `出现一条指向「${b}」的新消息`, text: `补充：漏了一条指向「${b}」的消息` })),
    kol: [
      { kind: 'kol', gain: 0.4, text: 'KOL 的影响被高估了，调低' },
      { kind: 'kol', gain: 1.8, text: 'KOL 的影响被低估了，调高' },
    ],
    /** your own words: the option you think they missed, plus what you wrote */
    note: (text, bin) => ({ kind: 'add', day: freeDay(6), bin, s: 0.36, news: text, text: `补充：${text}（指向「${bins[bin]}」）` }),
  };
}

/** How v moved compared with the version before it, as plain words. */
export function versionDelta(p) {
  const vs = p.versions || [];
  const cur = vs.find((x) => x.n === (p.sim && p.sim.version));
  const prev = cur ? vs.filter((x) => x.n < cur.n).pop() : null;
  if (!cur || !prev) return null;
  const bins = shortBins(p);
  const d = cur.dist.map((x, i) => Math.round((x - prev.dist[i]) * 100));
  const moves = d.map((x, i) => [x, i]).filter(([x]) => Math.abs(x) >= 1).sort((a, b) => Math.abs(b[0]) - Math.abs(a[0])).slice(0, 2);
  return { from: prev.n, to: cur.n, text: moves.length ? moves.map(([x, i]) => `${bins[i]} ${x > 0 ? '+' : ''}${x}%`).join(' · ') : '几乎没变', moves };
}

// --- 跟角色聊天 ------------------------------------------------------------------------------
// Preset answers, picked by keywords in what you typed (or the chip you clicked); every
// number comes from this version's run. KOL 联盟 and 散户 talk in their own voice.
const VOICE = {
  PRESS: { hi: '家人们好！我是 KOL 联盟，消息到我这儿，散户两天后就知道了。', pre: '家人们，', fallback: '这个我不懂，我只负责把消息喊大声。' },
  FARM: { hi: '你好你好，我就是个散户，看 KOL 喊什么我就买什么。', pre: '说实话，', fallback: '这个我真不懂，我一般听 KOL 的。' },
};
const DAYQ = /第\s*(\d{1,2})\s*天|[dD]\s*(\d{1,2})\b/;

/** Questions you can ask an institution (k) or a post in your organisation ('pos:<label>'). */
export function askList(p, who) {
  const last = p.sim ? p.sim.shocks.filter((sh) => sh.day <= 20).pop() : null;
  if (who.startsWith('pos:')) {
    return ['你这期为什么这么判断？', '哪天被规矩拦下过？', '如果我不同意你呢？'];
  }
  const base = (orgIn(p, who) || {}).base;
  if (base === 'PRESS') return ['你今天在喊什么？', '散户真的听你的吗？', '你觉得谁会错？'];
  if (base === 'FARM') return ['你跟谁买的？', '你怕不怕亏？', last ? `第 ${last.day} 天那条消息你怎么看？` : '最近的消息你怎么看？'];
  return ['你这期押哪个？为什么？', last ? `第 ${last.day} 天那条消息你怎么看？` : '最近的消息你怎么看？', '你觉得谁会错？'];
}

export function answer(p, who, q) {
  const bins = shortBins(p);
  const sim = p.sim;
  const text = String(q || '').trim();
  if (!sim) return '还没开始推演，先点题目卡上的「开始」。';
  if (!text) return '想问什么？';
  if (who.startsWith('pos:')) return postAnswer(p, who.slice(4), text);
  const o = orgIn(p, who);
  if (!o) return '……';
  const v = VOICE[o.base] || { pre: '', fallback: '' };
  const kin = o.parent ? `我是${(orgIn(p, o.parent) || { name: o.parent }).name}的后代，` : o.outsider ? '我是外来者，' : '';
  const F = formulaOf(p, who);
  const end = dayPositions(p, 20)[who];
  const top = bins[argmax(sim.dist)];

  const dm = text.match(DAYQ);
  if (/你好|您好|嗨|^hi\b|hello|在吗/i.test(text) && !dm) return v.hi || `你好，我是${o.name}。我只用一个公式下单：${F.rule}。`;
  if (/你是谁|介绍|干什么|做什么|干嘛|来历|后代|祖先/.test(text) && !dm) return `${v.hi || `我是${o.name}。`}${kin}我的公式：${F.rule}${F.changed ? '（这一版被你改过）' : ''}。`;
  if (end.out) return '这一版我不参与——是你在「随便改」里把我拿掉的。想让我回来，就在质疑 / 补充里把我改回「原样」。';

  if (dm) {
    const d = Math.max(1, Math.min(20, +(dm[1] || dm[2])));
    const day = sim.days[d - 1];
    const x = dayPositions(p, d)[who];
    const news = sim.shocks.find((sh) => sh.day === d);
    return `第 ${d} 天${news ? `，消息是「${news.text}」` : '没有新消息'}。${v.pre}${x.quiet ? `跟我的公式没关系，我没动（${x.verb}）。` : `按我的公式，那天我${x.text}。`}当天大家觉得「${bins[argmax(day.price)]}」最可能。`;
  }
  if (/谁会错|风险|分歧|谁错|危险|泡沫/.test(text)) {
    const dv = divergence(p, 20);
    const b = o.base;
    return `${dv.label}（分歧度 ${dv.pct}%）。${b === 'STAR' ? `大家都挤在「${top}」，挤的地方最容易错。` : b === 'AUR' ? '谁追得最急谁就最贵，我专门站在他们对面。' : b === 'PRESS' ? '错不错不归我管，我只管喊得够不够响。' : b === 'FARM' ? '应该是我吧……我总比消息晚两天。' : '追热点的散户。他们总比消息晚两天。'}`;
  }
  if (o.base === 'PRESS' && /听|散户|影响|带节奏|音量/.test(text)) {
    const g = sim.kolGain || 1;
    return `${v.pre}我喊完大概两天，散户就冲进来了。${g > 1 ? `这一版你把我的音量调高了（×${g}），散户跟得更猛。` : g < 1 ? `这一版你把我的音量调低了（×${g}），没几个人听。` : '这一版我的音量是原样。'}`;
  }
  if (o.base === 'FARM' && /跟谁|听谁|为什么买|跟着/.test(text)) return `${v.pre}两天前 KOL 喊什么我就买什么。到第 20 天，我${end.text}。`;
  if (/怕|亏|赔|止损/.test(text)) return o.base === 'FARM' ? `${v.pre}怕啊。但大家都在买「${top}」，我不买心里更慌。` : `亏了就亏了，我的仓位是${F.size > 1 ? '重仓' : F.size < 1 ? '轻仓' : '正常仓位'}，公式说怎么做就怎么做。`;
  if (/消息|新闻|研报|报告|传言|喊什么|在喊/.test(text)) {
    const last = sim.shocks.filter((sh) => sh.day <= 20).pop();
    if (!last) return '这一版没什么新消息。';
    const pos = dayPositions(p, last.day)[who];
    return `「${last.text}」（第 ${last.day} 天）——${v.pre}${pos.quiet ? '跟我的公式没关系，我没动。' : `按我的公式，那天我${pos.text}。`}`;
  }
  if (/如果|假如|要是|换成|改成|不同意|质疑|改一下/.test(text)) return `可以啊。在题目卡上点「不满意：质疑 / 补充」，到「随便改 · 机构怎么下单」里，把我的公式换掉、加减仓位，或者干脆让我不参与，然后重跑一版比比看。`;
  if (/准不准|靠谱|可信|对不对|猜中|准吗/.test(text)) return `我只是一个公式（${F.rule}），准不准开奖才知道。开奖后每家的仓位都会算分。`;
  if (/为什么|理由|依据|怎么想|逻辑|公式|规则|规矩|怎么算/.test(text)) return `${v.pre}我的公式是「${F.rule}」${F.changed ? '（这一版被你改过）' : ''}。所以到第 20 天，我${end.text}。`;
  if (/押|买|卖|仓位|持仓|结论|看好|看空|站哪|选哪|哪个/.test(text)) return `${v.pre}到第 20 天，我${end.text}。理由就一条：${F.rule}。`;
  // the longest name first: 「趋势基金 II」 is not 「趋势基金」
  const other = rosterOf(p).filter((x) => x.id !== who).sort((a, b) => b.name.length - a.name.length)
    .find((x) => text.includes(x.name) || (x.base === 'PRESS' && /KOL|大V|大 V/i.test(text)));
  if (other) {
    const ox = dayPositions(p, 20)[other.id];
    return `${other.name}？${ox.out ? '它这一版没参与。' : `它${ox.text}，按它自己的公式「${formulaOf(p, other.id).rule}」。`}${o.base === 'AUR' || o.base === 'STAR' ? '我一般站在它对面。' : ''}`;
  }
  return `${v.fallback || '这个我答不上来，我只会按公式做事。'}可以问我：押哪个、为什么、第几天怎么看、谁会错。`;
}

/** A post in your organisation answers from the decision chain of this version. */
function postAnswer(p, label, text) {
  const bins = shortBins(p);
  const sim = p.sim;
  const lines = sim.days.map((d) => [d, d.chain.find((c) => c.who.split('、').includes(label))]).filter(([, c]) => c);
  if (/你好|您好|嗨|^hi\b|hello|你是谁|干什么|做什么|职责|介绍/i.test(text)) {
    const acts = [...new Set(lines.map(([, c]) => c.act))];
    return `我是${p.org.name}的「${label}」，${acts.length ? `负责：${acts.join('、')}` : '这一版没轮到我出手'}。我按组织写死的规矩做事。`;
  }
  if (/拦|规矩|规则|被挡|不让/.test(text)) {
    const b = lines.filter(([, c]) => c.blocked);
    return b.length ? `第 ${b.map(([d]) => d.day).join('、')} 天。${b[0][1].text.replace(/^被/, '那天被')}。这条是写死的，我说了不算。` : '这一版没有。我的每一步都在规矩允许的范围里。';
  }
  if (/不同意|质疑|反对|如果|假如/.test(text)) return '那就在题目卡上点「质疑 / 补充」，告诉我们哪里想错了。改了前提，城里会按新的假设再跑一版，两版的结论可以并排比。';
  const dm = text.match(DAYQ);
  if (dm) {
    const d = Math.max(1, Math.min(20, +(dm[1] || dm[2])));
    const row = lines.find(([x]) => x.day === d);
    return row ? `第 ${d} 天，「${row[1].act}」：${row[1].text}。` : `第 ${d} 天没轮到我。`;
  }
  const said = lines.filter(([d, c]) => d.shock && !c.blocked).slice(-2).map(([d, c]) => `第 ${d.day} 天${c.text}`);
  if (/为什么|判断|理由|结论|押|怎么想|依据/.test(text) || !text) return said.length ? `${said.join('；')}。综合下来，这一版押「${bins[sim.heavy]}」最重。` : `这一版我没碰到需要动手的事，按流程走完，结论是「${bins[sim.heavy]}」。`;
  return '这个超出我的岗位了。可以问我：为什么这么判断、哪天被规矩拦下、第几天做了什么。';
}
