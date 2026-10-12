// Builds the plain-language ("大白话") variant of the v5 world page.
//
//   node prototypes/lokaworld-v5-lite/build.mjs
//
// Reads the converted v5 pages from ../lokaworld-v5/, rewrites the world page's
// jargon (LMSR, Brier, 六要素, 封存上链, 四层归因, 清盘/变异, 押注 ...) into
// everyday words, moves the technical proof behind a "给懂行的人" fold and a
// separate trust.html, hooks in the distribution layer (share.js), and copies
// the other v5 pages unchanged so the nav works.
// Mechanics and state logic are untouched — only display strings change.
// Every replacement must match at least once, so upstream v5 edits that break
// a rule fail loudly instead of silently shipping half-translated copy.

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SRC = path.join(HERE, '..', 'lokaworld-v5');

// [from, to] pairs, applied in order with replaceAll. Specific sentences come
// first; the short global word swaps (押注 → 预测 ...) run last.
const RULES = [
  // --- page identity -------------------------------------------------------
  ['<title>世界 · AI 经济体 + 人下场</title>', '<title>世界 · 大白话版</title>'],

  // --- options: 四档 → 大跌 / 小跌 / 小涨 / 大涨 ------------------------------
  // (a let, so 「你出的题」 can bring its own four options — see world-link below)
  ["const BINL = ['跌超 4%', '跌 0–4%', '涨 0–4%', '涨超 4%']", "const BINL0 = ['大跌', '小跌', '小涨', '大涨']; let BINL = BINL0"],

  // --- world-link.js: the 一期 flow (推演台 / 封存台 / 拆封核对 / 保险箱) in the city ---------
  ['const QD = QS[qid];', 'const QD = QS[qid]; BINL = QD.bins || BINL0;'],
  ['if (st.userQ) QS.q4 = st.userQ;', 'if (st.userQ) QS.q4 = st.userQ; window.LiteQS = QS;'],
  ["qHash: '0x' + QD.hash.slice(0, 8) + '…', qHashFull: QD.hash + '…',",
   "qHash: '0x' + ((window.LiteLink && window.LiteLink.envHash(qid)) || QD.hash).slice(0, 8) + '…', qHashFull: ((window.LiteLink && window.LiteLink.envHash(qid)) || QD.hash),"],
  ['{{qFeed}}</span>', '{{qFeed}}</span><div data-dc-external="" id="lite-qlink" class="lite-qlink"></div>'],
  // --- 题目卡: many questions → a pager (‹ 2 / 12 ›) + the full list, instead of one tab per question ---
  ["<div role=\"tablist\" aria-label=\"题目\" style=\"display: flex; gap: 3px\"><sc-for list=\"{{qTabs}}\" as=\"x\" hint-placeholder-count=\"3\"><button type=\"button\" role=\"tab\" aria-selected=\"{{x.on}}\" aria-label=\"{{x.aria}}\" onClick=\"{{x.pick}}\" style=\"{{x.style}}\">{{x.label}}<span style=\"{{x.dot}}\"></span></button></sc-for></div>",
   "<div class=\"qn-pager\"><button type=\"button\" onClick=\"{{qPrev}}\" aria-label=\"上一道题\">‹</button><button type=\"button\" class=\"qn-all\" onClick=\"{{qListToggle}}\" aria-expanded=\"{{qListStr}}\" aria-label=\"查看全部题目\">{{qPos}}<span aria-hidden=\"true\">▾</span></button><button type=\"button\" onClick=\"{{qNext}}\" aria-label=\"下一道题\">›</button></div>"],
  ["<button type=\"button\" onClick=\"{{qCollapse}}\" aria-label=\"收起题目卡片\" style=\"width: 24px; height: 24px; border: 0; border-radius: 2px; background: rgba(255,255,255,.1); color: #FFFFFF; font: inherit; font-size: 14px; line-height: 1; cursor: pointer\">–</button>\n</div>",
   "<button type=\"button\" onClick=\"{{qCollapse}}\" aria-label=\"收起题目卡片\" style=\"width: 24px; height: 24px; border: 0; border-radius: 2px; background: rgba(255,255,255,.1); color: #FFFFFF; font: inherit; font-size: 14px; line-height: 1; cursor: pointer\">–</button>\n</div>\n<sc-if value=\"{{qListOn}}\" hint-placeholder-val=\"{{ false }}\"><ul class=\"qn-list\" aria-label=\"全部题目\"><sc-for list=\"{{qTabs}}\" as=\"x\" hint-placeholder-count=\"3\"><li><button type=\"button\" onClick=\"{{x.pick}}\" data-on=\"{{x.on}}\"><b>{{x.label}}</b><span class=\"qn-t\">{{x.title}}</span><span class=\"qn-s\" style=\"{{x.pill}}\">{{x.stage}}</span></button></li></sc-for></ul></sc-if>"],
  ["label: String(i + 1), aria: QS[id].mine ? '你出的题' : '题目 ' + (i + 1), on: on ? 'true' : 'false', pick: () => this.setState({ qSel: id }),",
   "label: String(i + 1), title: (QS[id].mine ? '【你出的题】' : '') + QS[id].title, stage: ({ idle: '待开始', sim: '推演中', done: '待锁定', sealed: '已锁定', settled: QS[id].hit ? '猜中' : '没猜中' })[sg], pill: 'background: ' + (sg === 'settled' ? (QS[id].hit ? '#FFD60A' : '#E8352A') : sg === 'sealed' ? '#8FCFEB' : sg === 'idle' ? '#E6E9EC' : '#111214') + '; color: ' + (sg === 'settled' && !QS[id].hit ? '#FFFFFF' : sg === 'sim' || sg === 'done' ? '#FFD60A' : '#111214'), aria: QS[id].mine ? '你出的题' : '题目 ' + (i + 1), on: on ? 'true' : 'false', pick: () => this.setState({ qSel: id, qList: false }),"],
  ["qTitle: (QD.mine ? '【你出的题】' : '') + QD.title,",
   "qPos: (Object.keys(QS).indexOf(qid) + 1) + ' / ' + Object.keys(QS).length, qPrev: () => { const ids = Object.keys(QS); this.setState({ qSel: ids[(ids.indexOf(qid) - 1 + ids.length) % ids.length], qList: false }); }, qNext: () => { const ids = Object.keys(QS); this.setState({ qSel: ids[(ids.indexOf(qid) + 1) % ids.length], qList: false }); }, qListOn: !!st.qList, qListStr: st.qList ? 'true' : 'false', qListToggle: () => this.setState({ qList: !st.qList }),\n      qTitle: (QD.mine ? '【你出的题】' : '') + QD.title,"],
  // --- 邀请 lives in the 工具 dock (share.js opens the sheet on click) ---
  ["<button type=\"button\" onClick=\"{{openConnect}}\" aria-pressed=\"{{connectingStr}}\" style=\"{{connBtnStyle}}\">接入 agent</button>",
   "<button type=\"button\" onClick=\"{{openConnect}}\" aria-pressed=\"{{connectingStr}}\" style=\"{{connBtnStyle}}\">接入 agent</button>\n<button type=\"button\" class=\"lite-dock-invite\">邀请好友<em>+20</em></button>"],
  // the map gets a layer world-link.js fills: your organisation's HQ and the 保险箱
  ['<div class="c-vig" aria-hidden="true"></div>', '<div data-dc-external="" id="lite-map" class="lk-map"></div><div class="c-vig" aria-hidden="true"></div>'],
  // a question you set yourself still runs after 开奖 (it goes into the next period); the three built-in ones don't
  ["if (qStage !== 'idle') return; if (st.settled) { this.say('本期已结算，重置演示后再试'); return; }", "if (qStage !== 'idle') return; if (st.settled && !QD.mine && !(window.LiteLink && window.LiteLink.canRun && window.LiteLink.canRun(qid))) { this.say('本期已结算，重置演示后再试'); return; }"],
  ["['跌>4', '跌0-4', '涨0-4', '涨>4']", "['大跌', '小跌', '小涨', '大涨']"],
  ['跌超 4% · 跌 0–4% · 涨 0–4% · 涨超 4%', '大跌（跌超 4%）· 小跌（0–4%）· 小涨（0–4%）· 大涨（涨超 4%）'],
  ['做市商报价 · LMSR', '大家觉得的可能性'],

  // --- question titles -----------------------------------------------------
  ['「AI Agent」一词本月搜索热度环比会怎么变？', 'AI Agent 这个月还会更火吗？'],
  ['AI 数据中心缺电，Bloom Energy 本月股价会怎么走？', 'AI 机房缺电，卖电的 Bloom Energy 这个月股价会涨吗？'],
  ['稳定币 USDC 本月流通量环比会怎么变？', 'USDC（一种稳定币）这个月会变多还是变少？'],

  // --- 六要素 → 规则 -------------------------------------------------------
  ["['名称', ", "['看什么', "],
  ["['数据源', ", "['数据从哪来', "],
  ["['取数规则', ", "['怎么算', "],
  ["['到期日', ", "['哪天开奖', "],
  ["['分档', ", "['四个选项', "],
  ["['理由', ", "['为啥问', "],
  ["'收起立项六要素 ▲'", "'收起规则 ▲'"],
  ["'查看立项六要素 ▼'", "'怎么算赢？▼'"],
  ['<button type="button" onClick="{{toggleSpec}}"', '<div class="lite-row"><button type="button" onClick="{{toggleSpec}}"'],
  ['>{{specLabel}}</button>', '>{{specLabel}}</button><a class="lite-trust" href="trust.html">为什么可信？</a></div>'],

  // --- the 20-day story: events read as characters talking -----------------
  ['题目已立项：六要素锁定，立项后不得修改。', '规则已锁定，开奖前谁都改不了。点下面的按钮，看 AI 们怎么判断。'],
  ['D1 冲击注入：一条新消息先到研究所和宏观基金，不做全局广播。', 'D1 来了条新消息，只有研究所和宏观基金先知道。'],
  ['D3 研究所发布报告：「Agent 热度将延续」。', 'D3 研究所出报告：「Agent 还会继续火。」'],
  ['D5 KOL 联盟二次传播，说法被夸大成「Agent 元年来了」。', 'D5 KOL 一转发，话就变成了：「Agent 元年来了！」'],
  ['D8 趋势基金追涨，重仓「涨超 4%」。', 'D8 趋势基金：「还会更火，我重仓大涨！」'],
  ['D10 散户簇最后才看到简化版消息，追热点那一群跟进。', 'D10 散户最后才刷到这条，追热点的那群人冲了进来。'],
  ['D12 做空者公开唱空：「热度已经到顶」。', 'D12 做空者唱反调：「已经到顶了，我赌大跌。」'],
  ['D15 套利基金认为价格偏离，反向挂单。', 'D15 套利基金：「你们想多了。」它反着下单。'],
  ['D18 做市商价差收窄，市场分歧变小。', 'D18 吵得差不多了，大家的看法越来越接近。'],
  ['D20 收盘：200 次模拟取均值，形成四档概率分布。', 'D20 收盘：把这 20 天重演 200 遍取平均，四个选项的可能性出来了。'],
  ['D1 冲击注入：一份「数据中心电力缺口」数据先到宏观基金。', 'D1 一份「机房缺电」的数据，宏观基金先拿到了。'],
  ['D3 研究所发布报告：「电，才是 AI 的下一个瓶颈」。', 'D3 研究所出报告：「电，才是 AI 下一个卡脖子的地方。」'],
  ['D6 KOL 联盟放大成「得电者得天下」，散户开始关注。', 'D6 KOL 喊成了「得电者得天下！」散户开始盯上它。'],
  ['D9 宏观基金加仓能源板块，押「涨超 4%」。', 'D9 宏观基金：「卖电的要涨，我押大涨！」'],
  ['D12 做空者认为估值过高，公开唱空。', 'D12 做空者：「太贵了，我不信。」'],
  ['D15 事件驱动基金等待季度订单公告。', 'D15 事件驱动基金按兵不动，等季度订单公布。'],
  ['D20 收盘：200 次模拟取均值，「涨超 4%」概率最高。', 'D20 收盘：重演 200 遍取平均，「大涨」的可能性最大。'],
  ['D1 冲击注入：降息预期的消息先到宏观基金和套利基金。', 'D1 「要降息了」的消息，宏观基金和套利基金先听到。'],
  ['D4 研究所认为「降息推动稳定币增发」。', 'D4 研究所：「一降息，稳定币就会变多。」'],
  ['D7 KOL 联盟：「稳定币要爆发了」。', 'D7 KOL：「稳定币要爆发了！」'],
  ['D11 散户簇定投那一群持续买入。', 'D11 定投的那群散户一直在买。'],
  ['D14 套利基金发现链上赎回在增加，但没有被多数人注意到。', 'D14 套利基金发现：其实换回美元的人在变多，但没人注意。'],
  ['D20 收盘：200 次模拟取均值，「涨 0–4%」概率最高。', 'D20 收盘：重演 200 遍取平均，「小涨」的可能性最大。'],
  ['你出的题已立项：六要素锁定，立项后不得修改。', '你出的题规则已锁定，开奖前谁都改不了。'],
  ['D1 冲击注入：相关消息先到研究所和宏观基金。', 'D1 相关消息，研究所和宏观基金先知道了。'],
  ['D4 研究所发布报告，给出自己的立场。', 'D4 研究所出报告，亮出了自己的看法。'],
  ['D7 KOL 联盟把报告简化、夸大后二次传播。', 'D7 KOL 把报告简化、夸大后转发了出去。'],
  ['D11 散户簇最后看到消息，追热点那一群跟进。', 'D11 散户最后才看到，追热点的那群人跟了进来。'],

  // --- phases on the banner become acts ------------------------------------
  ["'冲击注入 · 机构先知道'", "'第一幕 · 机构先知道'"],
  ["'信息层 · KOL 放大'", "'第二幕 · KOL 带节奏'"],
  ["'参与者决策 · 散户跟进'", "'第三幕 · 散户冲进来'"],
  ['交易与出清 · 做市商成交', '第四幕 · 收盘成交'],
  ['{{phaseName}} · 第 {{qDay}} / 20 交易日', '{{phaseName}} · 第 {{qDay}} / 20 天'],

  // --- question card buttons & status --------------------------------------
  ['▶ 让 AI 组织推演 20 个交易日', '▶ 开始：看 AI 们怎么判断'],
  ['<span>推演中 · 第 {{qDay}} / 20 交易日</span><span style="color: #6B737C">× 200 次独立模拟</span>', '<span>推演中 · 第 {{qDay}} / 20 天</span><span style="color: #6B737C">重演 200 遍取平均</span>'],
  ['封存上链 · 到期才公开', '锁进保险箱 · 开奖才打开'],
  ['<span>已封存 · 到期日 11/01 公布密钥</span>', '<span>已锁进保险箱 · 11/01 当众打开</span>'],
  ["{ idle: '待推演', sim: '推演中', done: '待封存', sealed: '已封存', settled: '已结算' }", "{ idle: '待开始', sim: '推演中', done: '待锁定', sealed: '已锁定', settled: '已开奖' }"],
  ["'已封存 '", "'已锁定 '"],
  ["'已结算 '", "'已开奖 '"],
  ['已封存：公开的只有哈希和时间戳，到期日当众拆开。', '答案已锁进保险箱，11/01 当众打开。'],
  ['推演完成：200 次模拟取均值，形成四档概率', '推演完成：四个选项的可能性已经算出来了'],
  ['本期已结算，重置演示后再试', '本期已开奖，重置演示后再试'],
  ['本期已结算，下期再押', '本期已开奖，下期再来'],
  ['你也来押 · 10 Flux', '你站哪边？· 10 Flux'],
  ['押中按赔率得 Flux，押错扣 10', '点上面的选项站队 · 猜错扣 10'],
  // the four option rows are the bet buttons (they used to be listed twice: odds rows, then a
  // row of four buttons); a row's click runs the old button's pick, so limits and toasts stay
  ['<div class="q-bin"><span style="{{b.ls}}">{{b.label}}</span>', '<button type="button" class="q-bin" onClick="{{b.pick}}" aria-pressed="{{b.on}}" aria-label="{{b.aria}}"><span style="{{b.ls}}">{{b.label}}</span>'],
  ['{{b.p}}%</span></div>', '{{b.p}}%</span></button>'],
  ['<div style="display: grid; grid-template-columns: repeat(4, 1fr); gap: 4px"><sc-for list="{{binBtns}}" as="x" hint-placeholder-count="4"><button type="button" onClick="{{x.pick}}" aria-pressed="{{x.on}}" style="{{x.style}}">{{x.label}}</button></sc-for></div>', ''],
  ['return { label: l, p: binsP[i], ls:', "return { label: l, p: binsP[i], pick: () => binBtns[i].pick(), on: myBin === i ? 'true' : 'false', aria: '选「' + l + '」· 10 Flux', ls:"],

  // --- city: ground district names, matching how the lite map groups the institutions
  // (sandbox.js ORGS ml / mt): the money right of the 交易所, the news left of it, the 散户
  // below, your organisations by the 保险箱 (规则 · ontology becomes 规矩区 here). The city's six
  // old quarters didn't line up with where anyone stood on this map.
  ['const distLabels = [{"code": "FIN", "name": "基金街", "l": 61.26, "t": 28.33, "tf": "translate(10px,-130%)"}, {"code": "IND", "name": "做空 · 事件", "l": 78.41, "t": 63.5, "tf": "translate(0,-50%)"}, {"code": "MED", "name": "KOL · 媒体", "l": 21.77, "t": 44.67, "tf": "translate(-100%,-50%)"}, {"code": "MKT", "name": "散户区", "l": 26.44, "t": 68.17, "tf": "translate(-100%,20%)"}, {"code": "GOV", "name": "规则 · ontology", "l": 35.28, "t": 76.67, "tf": "translate(0,30%)"}, {"code": "LAB", "name": "研究所", "l": 59.87, "t": 81.33, "tf": "translate(10%,0)"}]',
   'const distLabels = [{"code": "FIN", "name": "基金街", "l": 72.25, "t": 34, "tf": "translate(-50%,-50%)"}, {"code": "NEWS", "name": "消息区", "l": 41, "t": 53, "tf": "translate(-50%,-50%)"}, {"code": "MKT", "name": "散户区", "l": 52, "t": 77, "tf": "translate(-50%,0)"}, {"code": "GOV", "name": "规矩区", "l": 41.5, "t": 76, "tf": "translate(-50%,0)"}]'],

  // --- result: Brier → 准确度 (0–100, higher is better) ---------------------
  ['实际落档：{{rActual}}', '实际结果：{{rActual}}'],
  ["rHit: QD.hit ? '✓ 命中' : '✗ 未命中'", "rHit: QD.hit ? '✓ AI 猜对了' : '✗ AI 猜错了'"],
  // Brier ranges 0 (perfect) to 2 for four options; 准确度 = (1 − Brier/2) × 100.
  // Even-odds guessing (25% each) scores Brier 0.75 → 63.
  ['rBrier: QD.brier, rCons: QD.cons', 'rBrier: Math.round((1 - QD.brier / 2) * 100), rCons: Math.round((1 - QD.cons / 2) * 100)'],
  ['<span>Brier <strong', '<span>AI 准确度 <strong'],
  ['<span>共识基线 <strong', '<span>大众 <strong'],
  ['<span>天真基线 <strong class="c-syne" style="color: #FFFFFF; font-size: 14px">0.75</strong></span>', '<span>瞎猜 <strong class="c-syne" style="color: #FFFFFF; font-size: 14px">63</strong></span>'],
  ['三项全部满足：概率最高的档就是实际落档 · 押注最重的档就是实际落档 · Brier 优于共识基线', 'AI 觉得最可能的选项真的出现了，而且比大众猜得准。'],
  ['未满足：实际落档不是概率最高的档，Brier 也没有优于共识基线', 'AI 觉得最可能的选项没有出现，这次也没比大众猜得准。'],
  ['结算完成：判断命中，结果写入计分板，只增不删。', '开奖了：AI 猜对了，成绩记进排行榜，永远删不掉。'],
  ['结算完成：判断未命中，48 小时内发布归因报告。', '开奖了：AI 猜错了，48 小时内必须公开复盘。'],
  [' 做空者连续亏损被清盘，趋势基金变异出了新参与者。', ' 做空者连亏出局，趋势基金「复制」出了一个新选手。'],
  ["'查看计分板 →'", "'看排行榜 →'"],

  // --- seal modal: plain promise up front, proof folded ---------------------
  ['SEALED · 封存信封', 'LOCKED · 已锁进保险箱'],
  ['判断已封存，到期前任何人都看不到内容', 'AI 的答案已锁好：开奖前谁都看不到，也改不了'],
  ['{{s.layer}}层审签', '{{s.layer}}检查'],
  ['<div style="display: grid; grid-template-columns: 1fr 1fr; gap: 6px"><sc-for list="{{sigs}}"', '<details class="lite-tech"><summary>给懂行的人：怎么保证没被改过</summary><div style="display: grid; grid-template-columns: 1fr 1fr; gap: 6px"><sc-for list="{{sigs}}"'],
  ['<span>四个签字来自四家不同的模型供应商</span></div>', '<span>四个签字来自四家不同的模型供应商</span></div><a class="lite-trust" href="trust.html">完整说明：为什么可信 →</a></details>'],

  // --- attribution: say why, in one sentence ---------------------------------
  ['ATTRIBUTION · 48 小时内发布', '复盘 · 猜错 48 小时内必须公开'],
  ["[['行为', '参与者反应'], ['关系', '传导路径'], ['编排', '规则结构'], ['时序', '兑现时点']].map((l) => ({ k: l[0], v: l[1],",
   "[['行为', '反应过度了'], ['关系', '想错了谁影响谁'], ['编排', '内部规矩没执行好'], ['时序', '方向对，时间错']].map((l) => ({ k: ({ 行为: '情绪', 关系: '因果', 编排: '流程', 时序: '时机' })[l[0]], v: l[1],"],
  ['看「做空者」为什么被清盘 →', '做空者为什么出局了？→'],
  ['做空者押了「跌超 4%」，连续两期亏损，已被清盘', '做空者赌「大跌」，连亏两期，出局了'],
  ['误差归入时序层：它判断热度会在本月见顶回落，但回落发生在下个月。责任指向时序层审签人（供应商 D）。它的策略参数已存档；盈利最多的趋势基金参数变异后，生成了一个新参与者。',
   '它看对了方向，但看错了时间：它以为热度这个月就会回落，结果回落发生在下个月。它的打法已经存档；这期赚得最多的趋势基金被「复制」了一份，新选手接班。'],
  ['看这次为什么没命中（归因报告）→', '为什么猜错了？→'],
  ['这道题没有命中：AI 押「涨 0–4%」，实际「跌 0–4%」', 'AI 这次猜错了：它们以为「小涨」，结果是「小跌」'],
  ['误差归入关系层：研究所和宏观基金都认为“降息会推动稳定币增发”，但这条传导路径本月没有发生，链上赎回反而增加了。责任指向关系层审签人（供应商 B）。套利基金在第 14 天发现了赎回信号，它的决策权重将在下一期上调。',
   '研究所和宏观基金都以为「一降息，稳定币就会变多」，可这个月并没有发生，反而有更多人把 USDC 换回了美元。套利基金第 14 天就发现了苗头，下一期它说话的分量会更大。'],
  ['你出的这道题没有命中', '你出的这道题，AI 猜错了'],
  ['误差归入行为层：多数参与者对这条消息反应过度，KOL 放大后散户集中追向同一档。责任指向行为层审签人（供应商 A）。',
   '大多数 AI 对这条消息反应过度了：KOL 一放大，散户全挤到了同一个选项上。'],

  // --- 清盘 / 变异 / 跟投 ----------------------------------------------------
  ['第 1 期结算完成', '第 1 期开奖了'],
  ['AI 判断命中，做空者被清盘，盈利的趋势基金变异出了新参与者。你也可以下场：押注、跟投、发起自己的推演。',
   'AI 猜对了。做空者连亏出局，赚得最多的趋势基金「复制」出了一个新选手。你也来试试：站队、跟着某个 AI 买，或者推演你自己的事。'],
  ['趋势基金 → 变异', '趋势基金 → 复制出新选手'],
  ['盈利的趋势基金参数变异后，生成了一个新参与者', '赚得最多的趋势基金被「复制」了一份，新选手接班'],
  ['这个组织已清盘，不能跟投', '这个选手已经出局，不能跟着买'],
  [' · 已清盘', ' · 已出局'],
  ['已跟投：它押哪一档，你会收到提醒，确认后才下注', '已关注：它每次下单都会提醒你，你确认后才跟'],
  ['跟投它的判断', '跟着它买'],
  ['已取消跟投', '已取消跟随'],

  // --- guide ---------------------------------------------------------------
  ['看 AI 组织推演一道题', '看 AI 们怎么判断一道题'],
  ['这座城里的基金、研究所、KOL 和散户都是 AI。点这里，看它们用 20 个交易日把一道题推演成概率。', '这座城里的基金、研究所、KOL 和散户都是 AI，各有各的性格。点这里，看它们为这道题吵上 20 天。'],
  ['把判断封存上链', '把答案锁进保险箱'],
  ['推演结果形成了四档概率。现在封存：到期前谁都看不到内容，但谁都能验证它没被改过。', 'AI 们给出了答案。现在锁起来：开奖前谁都看不到，也谁都改不了。'],
  ['快进到结算日', '快进到开奖日'],
  ['到期当众拆开，对着真实数据算分。看看谁押对了、谁被清盘。', '当众打开，对照真实数据，看看谁猜对了、谁被淘汰出局。'],

  // --- asking a question (出题) ----------------------------------------------
  ['AI 组织推演后给你概率，到期按真实数据结算。', 'AI 们会算出每种结果的可能性，到期按真实数据开奖。'],
  ['下一步由研究所 RA 帮你把这句话改写成一道合格的题：六要素齐全，立项后不得修改。', '下一步，研究所会帮你把这句话改成一道规则清楚的题。提交后就不能再改了。'],
  ['立项检查 · 不通过就停在草稿', '规则检查 · 不通过就先存草稿'],
  ['我确认：立项后不得修改，到期按真实数据公开结算', '我确认：提交后不能改，到期按真实数据公开开奖'],
  ['分档互不重叠、覆盖所有可能', '四个选项不重叠，覆盖所有可能'],
  ['数据源必须公开可取', '数据必须公开，谁都能查到'],
  ['取数规则可被第三方独立复算', '怎么算写清楚，别人能照着算一遍'],
  ['让研究所起草六要素 →', '让研究所帮我写规则 →'],
  ['立项并提交 →', '提交这道题 →'],
  ['立项检查没有通过，题目停在草稿', '规则检查没通过，题目先存为草稿'],
  ['立项检查 →', '检查规则 →'],
  ['请先勾选：立项后不得修改', '请先勾选：提交后不能改'],
  ['全部通过，可以立项。', '全部通过，可以提交。'],
  ['已立项：你出的题进入本期公开题目，点「推演」看 AI 组织怎么算', '提交成功：你的题已进入本期题目，点「开始」看 AI 们怎么判断'],

  ["['', '一句话提问', '六要素', '立项检查']", "['', '一句话提问', '写规则', '检查规则']"],
  ['先让 AI 组织完成推演并封存至少一道题，才能结算', '先让 AI 们推演完，并把至少一道题锁进保险箱，才能开奖'],
  ['结算日：已封存的题目全部揭晓，未封存的题目本期不结算', '开奖日：锁好的题目全部揭晓，没锁的这期不算'],
  ['return /封存/.test(m) ?', 'return /封存|保险箱/.test(m) ?'],
  ['每期结算后执行再分配：亏损的基金清盘，盈利的基金参数变异生成新参与者。', '每期开奖后重新洗牌：亏钱的基金出局，赚钱的基金被「复制」出新选手。'],
  ["'再分配 · 变异生成'", "'重新洗牌 · 新选手'"],
  ["followLabel: fol ? '已跟投'", "followLabel: fol ? '已跟着它'"],
  ["short: '新参与者 · 趋势基金 v2'", "short: '新选手 · 趋势基金 v2'"],
  // map action tags: the label and the buy-detection regex must change together
  ["['ZERO', '押冷门 ' + BINL[3]]", "['ZERO', '博冷门 ' + BINL[3]]"],
  ['/买|追涨|加仓|定投|押冷门|套利/', '/买|追涨|加仓|定投|博冷门|套利/'],
  ["'押了 ' + bs + ' 块地", "'预测了 ' + bs + ' 块地"],
  ["'3 块地在推演 · 你押了 '", "'3 块地在推演 · 你预测了 '"],
  ['今日可押 <span', '今日还能预测 <span'],
  ['还没有人押这块地，第一个', '还没有人预测这块地，第一个'],
  ['你信任的人还没有押这块地', '你信任的人还没有表态'],
  ["' 押了成'", "' 看好'"],
  ["' 押了不成'", "' 不看好'"],
  ['问分身：要不要押咖啡车', '问分身：咖啡车能成吗'],
  ['老周也押了成。', '老周也看好。'],
  ['我只能给建议，押不押你自己定。', '我只能给建议，怎么选你自己定。'],

  // --- short global word swaps (押注 reads like gambling) --------------------
  ['押注', '预测'],
  ['押不成', '不看好'],
  ['押成', '看好'],
  ['押转', '转发站队'],
  ['押中', '猜中'],
  ['押错', '猜错'],
  ['你押了「', '你选了「'],
  ['已押「', '已选「'],
  // one word for "the day results come out", on both pages
  ['对账', '开奖'],
  // 建组织 button in the top bar, next to 出题 / 推演 (wrapped so the bar keeps its spacing)
  ['<button type="button" onClick="{{openLaunch}}" aria-pressed="{{launchStr}}" class="c-chrome"',
   '<div class="lite-top-actions"><button type="button" class="lite-org-btn lite-demo-btn" title="自动走完一遍：推演 → 锁进保险箱 → 开奖 → 核对"><i aria-hidden="true">▶</i><span>一键演示</span></button><a href="create-org.html" class="lite-org-btn">＋ 建组织</a><button type="button" onClick="{{openLaunch}}" aria-pressed="{{launchStr}}" class="c-chrome"'],
  ['white-space: nowrap">＋ 出题 / 推演</button>', 'white-space: nowrap">＋ 出题 / 推演</button></div>'],
  // and inside 出题 / 推演, step 1, under its two choices
  ['带着你的 AI 分身，推演一次合伙、一个判断或一段相处，押上你的承诺。</span></button>',
   '带着你的 AI 分身，推演一次合伙、一个判断或一段相处，押上你的承诺。</span></button><a href="create-org.html" style="display: block; padding: 10px 14px; border: 1px dashed rgba(20,24,30,.25); border-radius: 4px; font-size: 12px; color: #3E4248">想用自己的 AI 组织来跑？<strong style="color: #111214; font-style: italic">先建一个组织 →</strong></a>'],
  // (legacy creator panel, unreachable in v5; kept pointing somewhere sensible)
  // the launch panel's "更多设置，或创建一个组织" pointed at 我的 · 分身; split it (create-org.html is ours)
  ['<a href="me.html#twin" style="text-align: center; font-size: 12px; color: #5B5F66; padding: 6px">更多设置，或创建一个组织 →</a>',
   '<span style="display: flex; justify-content: center; gap: 14px; font-size: 12px; padding: 6px"><a href="me.html#twin" style="color: #5B5F66">分身设置 →</a><a href="create-org.html" style="color: #111214; font-weight: 900">创建一个组织 →</a></span>'],
  // the tray's legacy "我的仓位 100,000" becomes the Flux balance shared across pages (state.js)
  ['>我的仓位<', '>Flux 余额<'],
  ['totalFmt: fmtN(total),', 'totalFmt: window.LiteState ? window.LiteState.balanceText() : fmtN(total),'],
  ["pnlPct: (pnl >= 0 ? '+' : '') + pnl.toFixed(2) + '%',", "pnlPct: '',"],

  // --- new-user words (2026-10-10): no ontology / Brier / plot codes / trade abbreviations ---
  ["研究所 RA 已起草", "研究所已起草"],
  ["研究所 RA", "研究所"],
  ["趋势基金 CTA", "趋势基金"],
  ["量化 CTA", "量化"],
  ["风控、募资由 ontology 规则管", "风控、募资按写死的规矩管"],
  ["micro: res === 'locked' ? '' : 'L.O.K.A · PLOT-0' + p.id.slice(1) + ' · SIM×10,000',", "micro: res === 'locked' ? '' : '推演 1 万次',"],
  ["{ k: '累计 Brier', v: a[3] }", "{ k: '累计准确度', v: isNaN(Number(a[3])) ? a[3] : String(Math.round((1 - Number(a[3]) / 2) * 100)) }"],
  [">Flux 余额<", ">Flux 积分余额<"],
  ["带着你的 AI 分身，推演一次合伙、一个判断或一段相处，押上你的承诺。", "带着你的 AI 分身（照你的性格学出来的 AI：替你推演、陪你聊，但不替你做决定），推演一次合伙、一个判断或一段相处，押上你的承诺。"],

  // --- 只做文明模拟（题目推演）：人生推演那条线隐藏，不删 —— 开关见 CIV_ONLY ---
  ["lnChoose: !LN.mode, lnPub: LN.mode === 'pub',", "lnChoose: !LN.mode && !window.LiteCivOnly, lnPub: LN.mode === 'pub' || (!LN.mode && !!window.LiteCivOnly),"],
  ["lnStepName: !LN.mode ? '选择类型' : LN.mode === 'pub' ?", "lnStepName: (!LN.mode && !window.LiteCivOnly) ? '选择类型' : LN.mode !== 'self' ?"],
  ["(LN.mode === 'pub' ? (LN.pstep || 1)", "(LN.mode === 'pub' || (!LN.mode && window.LiteCivOnly) ? (LN.pstep || 1)"],
  ["plots: replaying ? [] : plots, pp,", "plots: (replaying || window.LiteCivOnly) ? [] : plots, pp,"],
  ["hasPlot: !replaying && !!sp0", "hasPlot: !window.LiteCivOnly && !replaying && !!sp0"],
  ["showTalk: !st.rel && !replaying,", "showTalk: !window.LiteCivOnly && !st.rel && !replaying,"],
  ["<button type=\"button\" onClick=\"{{toggleChat}}\" aria-pressed=\"{{chatOn}}\"", "<button type=\"button\" class=\"lite-life\" onClick=\"{{toggleChat}}\" aria-pressed=\"{{chatOn}}\""],
  ["<button type=\"button\" onClick=\"{{toggleRel}}\"", "<button type=\"button\" class=\"lite-life\" onClick=\"{{toggleRel}}\""],
  ["return { label: b.label, icon: b.icon,", "return { life: b.id === 'people' ? 'true' : 'false', label: b.label, icon: b.icon,"],
  ["<button type=\"button\" onClick=\"{{b.pick}}\" aria-pressed=\"{{b.on}}\" style=\"{{b.style}}\">{{b.label}}", "<button type=\"button\" data-life=\"{{b.life}}\" onClick=\"{{b.pick}}\" aria-pressed=\"{{b.on}}\" style=\"{{b.style}}\">{{b.label}}"],
  ["settleBig: st.settled ? hits + '/' + (myN || 0) : '23', settleUnit: st.settled ? '猜中' : '天', settleSub: st.settled ? '2 块地盖起新楼 · 1 块地释放' : '3 块地在推演 · 你预测了 ' + myN + ' 笔',", "settleBig: st.settled ? (window.LiteCivOnly ? Object.keys(QS).filter((i) => (QST[i] || {}).stage === 'settled' && QS[i].hit).length + '/' + Object.keys(QS).filter((i) => (QST[i] || {}).stage === 'settled').length : hits + '/' + (myN || 0)) : '23', settleUnit: st.settled ? (window.LiteCivOnly ? 'AI 猜中' : '猜中') : '天', settleSub: window.LiteCivOnly ? (st.settled ? '已锁进保险箱的题目全部揭晓' : '本期 ' + Object.keys(QS).length + ' 道题 · 已锁进保险箱 ' + Object.keys(QS).filter((i) => ['sealed', 'settled'].includes((QST[i] || {}).stage)).length + ' 道') : (st.settled ? '2 块地盖起新楼 · 1 块地释放' : '3 块地在推演 · 你预测了 ' + myN + ' 笔'),"],
  ["pBack: () => (pstep > 1 ? setLN({ pstep: pstep - 1 }) : setLN({ mode: undefined })),", "pBack: () => (pstep > 1 ? setLN({ pstep: pstep - 1 }) : (window.LiteCivOnly ? this.setState({ launch: false, ln: null }) : setLN({ mode: undefined }))),"],
  ["出题 / 推演", "出题"],

  // --- 第三阶段 · 沙盘：城市按推演数据演（sandbox.js），题目卡读当前版本 ---
  ["const QD = QS[qid]; BINL = QD.bins || BINL0;", "const QD = QS[qid]; BINL = QD.bins || BINL0; if (window.LiteLink && window.LiteLink.override) Object.assign(QD, window.LiteLink.override(qid, QD) || {});"],
  ["const binsP = (() => { if (qDay === 0) return [25, 25, 25, 25];", "const binsP = (() => { if (qDay === 0) return [25, 25, 25, 25]; const lo = window.LiteLink && window.LiteLink.odds ? window.LiteLink.odds(qid, qDay, qStage) : null; if (lo) return lo;"],
  ["const acts = (ACTS[qDay] || []).map(", "const acts = ((window.LiteLink && window.LiteLink.acts ? window.LiteLink.acts(qid, qDay) : null) || ACTS[qDay] || []).map("],
  ["price: (((st.Q || {})[st.qSel || 'q1'] || {}).day || 0) > 0 ? '押 ' + BINL[FAV[k]] : '待推演'", "price: (((st.Q || {})[st.qSel || 'q1'] || {}).day || 0) > 0 ? ((window.LiteLink && window.LiteLink.fav ? window.LiteLink.fav(k) : null) || '押 ' + BINL[FAV[k]]) : '待推演'"],
  ["bet: qd > 0 ? '押「' + BINL[FV[k]] + '」' : '待推演',", "bet: qd > 0 ? ((window.LiteLink && window.LiteLink.fav ? window.LiteLink.fav(k) : null) || '押「' + BINL[FV[k]] + '」') : '待推演',"],
  ["{{ao.bet}}</span></div>", "{{ao.bet}}</span></div><div data-dc-external=\"\" id=\"lite-ask\" class=\"lite-ask\"></div>"],
  ["锁进保险箱 · 开奖才打开", "满意，锁进保险箱"],
  // ② the arcs on the map come from the run: who passed what to whom that day (sandbox.js arcLinks)
  ["const arcs = PH.links.map(", "const arcs = ((window.LiteLink && window.LiteLink.links && window.LiteLink.links(qid, qDay)) || PH.links).map("],
  // each arc coloured by what passes along it (报告 / 消息 / 转发 / 散户跟进 / 下单), one tag per kind
  ["(l) => ({ d: arcOf(l[0], l[1]), col: PH.col, cls: 'q-arc ' + (qDay % 2 ? 'a' : 'b') }));",
   "(l) => ({ d: arcOf(l[0], l[1]), col: (window.LiteLink && window.LiteLink.arcKind) ? window.LiteLink.arcKind(l[0], l[1]).col : PH.col, cls: 'q-arc ' + (qDay % 2 ? 'a' : 'b'), l })); const arcTags = (window.LiteLink && window.LiteLink.arcTags) ? window.LiteLink.arcTags(arcs.map((a) => a.l), QPT) : [];"],
  // arcs bow out sideways from their own direction (world-link.js arcCtrl) instead of always
  // upward, so 研究所 → KOL (one above the other) doesn't hook up and back down
  ["const arcOf = (a, b) => { const p = QPT(a), q = QPT(b); const mx = (p[0] + q[0]) / 2, my = Math.min(p[1], q[1]) - 9; return",
   "const arcOf = (a, b) => { const p = QPT(a), q = QPT(b); const [mx, my] = (window.LiteLink && window.LiteLink.arcCtrl) ? window.LiteLink.arcCtrl(p, q) : [(p[0] + q[0]) / 2, Math.min(p[1], q[1]) - 9]; return"],
  ['</sc-for></svg><span class="{{ripCls}}"', '</sc-for></svg><sc-for list="{{arcTags}}" as="t" hint-placeholder-count="2"><span class="lite-arc-tag" style="{{t.style}}">{{t.text}}</span></sc-for><span class="{{ripCls}}"'],
  ['ripPos2: ripAt(SRC[1]), arcs, acts,', 'ripPos2: ripAt(SRC[1]), arcs, arcTags, acts,'],
  // descendants and newcomers aren't in the city's O table: their map point comes from civ.js;
  // so do the 散户 on the street (R1–R3), next to the 散户 marker
  ["const QPT = (k) => k === 'EXC' ? [50.2, 29] : k === 'R1' ? [26.4, 66] : k === 'R2' ? [34, 76] : k === 'R3' ? [21, 57] : [O[k][3], O[k][4]];",
   "const QPT = (k) => (/^(R[123]|EXC)$/.test(k) && window.LiteLink && window.LiteLink.pt && window.LiteLink.pt(k)) || (k === 'EXC' ? [50.2, 29] : k === 'R1' ? [26.4, 66] : k === 'R2' ? [34, 76] : k === 'R3' ? [21, 57] : O[k] ? [O[k][3], O[k][4]] : ((window.LiteLink && window.LiteLink.pt && window.LiteLink.pt(k)) || [50, 50]));"],
  // the nine stand where the lite map puts them (sandbox.js ORGS ml / mt, grouped by what they
  // do): the arcs, the day's action chips, the camera on 选中 and the focus glow all follow
  ["刚拿到第一笔授权收入。'] };",
   "刚拿到第一笔授权收入。'] }; { const LPT = (k) => (window.LiteLink && window.LiteLink.pt) ? window.LiteLink.pt(k) : null; Object.keys(O).forEach((k) => { const q = LPT(k); if (q) O[k] = [O[k][0], O[k][1], O[k][2], q[0], q[1], ...O[k].slice(5)]; }); }"],

  // --- 文明演化 (civ.js, docs/文明演化设计.md) -----------------------------------------------------
  // from 第 2 期 on the card's questions are the period's own
  ['if (st.userQ) QS.q4 = st.userQ; window.LiteQS = QS;',
   "{ const CQ = window.LiteLink && window.LiteLink.questions ? window.LiteLink.questions() : null; if (CQ) { Object.keys(QS).forEach((k) => { delete QS[k]; }); Object.assign(QS, JSON.parse(JSON.stringify(CQ))); } } if (st.userQ) QS.q4 = st.userQ; window.LiteQS = QS;"],
  // the 文明时间轴: one stop per period (文明第 1 / 20 / 40 … 天) instead of the city's 14 days of history
  ["const STOPS = [1, 3, 6, 9, 12, 15, 19, 23, 27, 30, 33, 36, 39, 41];",
   "const STOPS = (window.LiteLink && window.LiteLink.stops && window.LiteLink.stops()) || [1, 3, 6, 9, 12, 15, 19, 23, 27, 30, 33, 36, 39, 41];"],
  ["const dayIdx = st.dayIdx === undefined ? STOPS.length - 1 : st.dayIdx;",
   "const dayIdx = st.dayIdx === undefined || st.dayIdx >= STOPS.length ? STOPS.length - 1 : st.dayIdx;"],
  ["const posOf = (d) => ((d - 1) / 40 * 100).toFixed(2);",
   "const posOf = (d) => ((d - STOPS[0]) / Math.max(1, STOPS[STOPS.length - 1] - STOPS[0]) * 100).toFixed(2);"],
  // the city draws its buildings by timeline index; with one stop per period that would be an
  // empty 第 1 天 city — draw it as built up as its 文明日 says instead
  ['data-day="{{dayIdx}}"', 'data-day="{{cityIdx}}"'],
  ["const MILES = {", "const MILES = (window.LiteLink && window.LiteLink.miles && window.LiteLink.miles()) || {"],
  ["const eraName = dayNum <= 9 ? '聚落时代' : '城镇时代';",
   "const eraName = window.LiteLink && window.LiteLink.era ? window.LiteLink.era(dayNum) : (dayNum <= 9 ? '聚落时代' : '城镇时代');"],
  ["settleAct: settle, dayIdx, dayNum, dayTitle, eraName,",
   "settleAct: settle, dayIdx, dayNum, dayTitle, eraName, civN: (window.LiteLink && window.LiteLink.periodNo ? window.LiteLink.periodNo() : 1), cityIdx: (window.LiteLink && window.LiteLink.cityIdx ? window.LiteLink.cityIdx(dayNum) : dayIdx), civSub: (window.LiteLink && window.LiteLink.periodLabel ? window.LiteLink.periodLabel() : '世界时间'),"],
  ['文明第 {{dayNum}} 天 · 世界时间', '文明第 {{dayNum}} 天 · {{civSub}}'],
  ['本期题目 · 第 1 期', '本期题目 · 第 {{civN}} 期'],
  ['第 1 期开奖了', '第 {{civN}} 期开奖了'],
  // the city's made-up 第 1 期 story (做空者 out, 趋势基金 copied) gives way to the real 演化
  ["AI 猜对了。做空者连亏出局，赚得最多的趋势基金「复制」出了一个新选手。你也来试试：站队、跟着某个 AI 买，或者推演你自己的事。",
   "锁进保险箱的题已经开奖。下一步点右下角「演化」：按开奖结果给城里每家机构结算，亏光的清盘，赚得最多的复制出后代。"],
  ["(qid === 'q1' ? ' 做空者连亏出局，趋势基金「复制」出了一个新选手。' : '')", "''"],
  ["attrLabel: '做空者为什么出局了？→'", "attrLabel: ''"],
  // 新手引导: once skipped or finished it stays off (world-link.js remembers it), also after 重置演示
  ["this.state = { sel: '', district: ''", "this.state = { guideOff: (() => { try { return localStorage.getItem('loka.lite.guideOff.v1') === '1'; } catch (e) { return false; } })(), sel: '', district: ''"],
  ["guideClicked: false, guideOff: false,", "guideClicked: false, guideOff: (() => { try { return localStorage.getItem('loka.lite.guideOff.v1') === '1'; } catch (e) { return false; } })(),"],
  // 快进 in the 工具 drawer
  ["<button type=\"button\" class=\"lite-dock-invite\">邀请好友<em>+20</em></button>",
   "<button type=\"button\" class=\"lite-dock-invite\">邀请好友<em>+20</em></button>\n<button type=\"button\" class=\"lite-ff\" data-to=\"one\">快进一期<em>+20 天</em></button>\n<button type=\"button\" class=\"lite-ff\" data-to=\"end\">快进到第 240 天</button>"],
];

// 我的: two extra tabs whose bodies are empty slots — 组织 (me-orgs.js) and 邀请 (me-invites.js)
// (data-dc-external tells the runtime to leave the slot's children alone).
const ME_RULES = [
  ["if ((window.location.hash || '').indexOf('twin') >= 0) tab0 = 'twin';",
   "if ((window.location.hash || '').indexOf('twin') >= 0) tab0 = 'twin'; else if ((window.location.hash || '').indexOf('invite') >= 0) tab0 = 'inv'; else if ((window.location.hash || '').indexOf('org') >= 0) tab0 = 'org';"],
  ["[['rec', '履历'], ['twin', '分身'], ['ledger', '账本']]", "[['rec', '履历'], ['org', '组织'], ['twin', '分身'], ['ledger', '账本'], ['inv', '邀请']]"],
  ["isRec: rec, isTwin: st.meTab === 'twin'", "isRec: rec, isInv: st.meTab === 'inv', isOrg: st.meTab === 'org', isTwin: st.meTab === 'twin'"],
  ['privText: rec ?', "privText: st.meTab === 'org' ? '公开 · 组织的规矩和指纹谁都能核对' : st.meTab === 'inv' ? '私密 · 邀请记录只有你自己能看到' : rec ?"],
  ['<sc-if value="{{isTwin}}" hint-placeholder-val="{{ false }}">',
   '<sc-if value="{{isInv}}" hint-placeholder-val="{{ false }}"><div class="lite-inv" data-dc-external></div></sc-if>\n<sc-if value="{{isOrg}}" hint-placeholder-val="{{ false }}"><div class="lite-myorg" data-dc-external></div></sc-if>\n<sc-if value="{{isTwin}}" hint-placeholder-val="{{ false }}">'],

  // --- plain language, same vocabulary as the world page ---------------------
  // twin test-chat: the canned questions and the keyword routing must change together
  ["if (q.indexOf('押成') >= 0) return '这个我不能替你做。押注必须你本人确认，我只能把推演结果和你信任的人怎么押告诉你。';",
   "if (q.indexOf('帮我下单') >= 0) return '这个我不能替你做。每一笔预测都要你本人确认，我只能把推演结果和你信任的人怎么选告诉你。';"],
  ["if (q.indexOf('押') >= 0) return '推演 61% 成真，你信任的 Mira 在担保。按你' + (risk ? '偏冒险' : '偏谨慎') + '的习惯，我倾向押成，但最后你来定。';",
   "if (q.indexOf('看好') >= 0) return '推演 61% 成真，你信任的 Mira 在担保。按你' + (risk ? '偏冒险' : '偏谨慎') + '的习惯，我倾向看好，但最后你来定。';"],
  ["const asks = ['你会和小林合伙吗？', '这块地你会押吗？', '帮我押成']", "const asks = ['你会和小林合伙吗？', '这块地你看好吗？', '帮我下单看好']"],
  ['收到“帮我押成”的请求，已拒绝', '收到“帮我下单”的请求，已拒绝'],

  // identity
  ['@你 · 已在 Kartā 登记 · 加入第 9 天', '@你 · 身份已登记 · 加入第 9 天'],
  ['已在 Kartā 登记', '· 身份已登记'],

  // 履历: 厚度 → 信用分, levels and rights
  ['履历厚度', '信用分'],
  ['厚度 {{l.need}}', '信用分 {{l.need}}'],
  ["' · 厚度 '", "' · 信用分 '"],
  ['厚度怎么算：', '信用分怎么算：'],
  ['押过多少 × 对得多准 × 守不守约。押中加分，押错扣分；守约加得最多，违约扣得最重。', '预测过多少次 × 猜得多准 × 守不守约。猜中加分，猜错扣分；守约加得最多，违约扣得最重。'],
  ['哈希锁定：', '记录改不了：'],
  ['每次对账的结果都会生成一个哈希，写进履历后不能修改。', '每次开奖的结果都会生成一个数字指纹，写进履历后谁都改不了。'],
  ['只许分叉，不许合并：', '坏记录洗不掉：'],
  ['你可以开新的身份，但两段履历不能合并，坏记录不能被“洗掉”。', '你可以开新身份，但两段履历不能合并。'],
  ['只在 LOKA 网络有效：', '只在 LOKA 里有效：'],
  ['履历与你的 mitra 绑定，在 Kartā 登记。Flux不涉及真钱。', '履历绑定你的身份，带不走。Flux 不涉及真钱。'],
  ["[2, '观察者', 40, ['押转与换我']], [3, '押注者', 90, ['给别人授信']]", "[2, '观察者', 40, ['转发站队与换我']], [3, '预测者', 90, ['公开信任别人']]"],
  ["[7, '判例人', 420, ['参与起草城市判例']]", "[7, '立规人', 420, ['参与制定城市规则']]"],
  ['你担保的推演押中时，信任你的人会看到你的名字，履历也会跟着变厚。', '你担保的推演猜中时，信任你的人会看到你的名字，信用分也会跟着涨。'],
  ['已生成履历分享卡片：厚度 128 · 命中率 64% · 守约 12/12', '已生成履历分享卡片：信用分 128 · 猜中率 64% · 守约 12/12'],

  // 履历 records table
  ["'厚度', '哈希'", "'信用分', '指纹'"],
  ['我押上的承诺', '我许下的承诺'],
  ['押 AI 题目 · 「AI Agent」搜索热度', '预测 AI 题目 · 「AI Agent」搜索热度'],
  ['跟投 · 趋势基金 CTA', '跟着买 · 趋势基金 CTA'],
  ['待验证的押注会在对账日揭晓后写入哈希', '待开奖的预测会在开奖日揭晓后写入数字指纹'],
  ['记录写入后不可修改 · 只许分叉不许合并', '记录写入后谁都改不了 · 坏记录洗不掉'],

  // 分身 boundaries
  ['在你的圈子里推荐，必须挂你的名、带你的押', '在你的圈子里推荐，必须挂你的名、亮出你的选择'],
  ['替你押注', '替你下单'],
  ['替你授信', '替你决定信任谁'],
  ['3 人跟押', '3 人跟着选'],

  // 账本: scoreboard, verification
  ['计分板 · 只增不删', '成绩单 · 只增不删'],
  ['Brier 分越低越好 · 右边是共识基线', '准确度越高越好 · 斜杠右边是大众'],
  ['封存哈希', '锁定指纹'],
  ['实际落档', '实际结果'],
  ['Brier / 共识', 'AI 准确度 / 大众'],
  ['>归因<', '>为什么错<'],
  ["'0.47 / 0.58'", "'77 / 71'"],
  ["'0.57 / 0.61'", "'72 / 70'"],
  ["'0.73 / 0.66'", "'64 / 67'"],
  ["'✓ 命中'", "'✓ 猜对'"],
  ["'✗ 未命中'", "'✗ 猜错'"],
  ['关系层 · 供应商 B', '因果想错了'],
  ['学院阶段 · 公开题目', '公开题目'],
  ['已封存 · 哈希 3f2a91c0… · 11/01 结算 · 12 人押注', '已锁定 · 指纹 3f2a91c0… · 11/01 开奖 · 12 人预测'],
  ['用一句话提问，研究所 RA 帮你起草六要素，通过立项检查后进入本期公开题目。被押得越多，你的履历加分越多。', '用一句话提问，研究所帮你写好规则，检查通过后进入本期公开题目。预测的人越多，你的信用分加得越多。'],
  ['拉取链上承诺与双链时间戳', '从区块链上取回当初锁定的指纹和时间'],
  ['拉取 Arweave 密文，用已公布的密钥解密', '取回存档的原文，用开奖时公布的钥匙打开'],
  ['规范化 → 重算 SHA-256 → 与链上比对', '重新计算指纹，和链上的那份比一比'],
  ['独立重算组织指纹 → 与信封内的值比对', '检查 AI 组织的设定有没有被偷偷改过'],
  ['按立项锁定的数据源与取数规则重算落档', '按事先锁定的规则，用公开数据重算结果'],
  ['重算 Brier 分与两条基线', '重算 AI、大众和瞎猜的准确度'],
  ['封存格式、评分代码、锚定脚本和验证工具全部开源；模型权重、效用函数参数和组织结构内容不开源。', '锁定方式、打分方法和验证工具全部开源；AI 模型本身和组织的内部设定不开源。'],

  // options: same labels as the world page
  ["'涨 0–4%'", "'小涨'"],
  ["'涨超 4%'", "'大涨'"],
  ["'跌 0–4%'", "'小跌'"],

  // short global word swaps
  ['押注', '预测'],
  ['押不成', '不看好'],
  ['押成', '看好'],
  ['押中', '猜中'],
  ['押错', '猜错'],
  ['你押了', '你选了'],
  ['对账', '开奖'],
  ['待验证', '待开奖'],
  ['命中率', '猜中率'],
  ['授信', '信任'],

  // your real predictions (state.js → window.LiteState) on top of the example rows
  ["bets: [['10/08', '预测 AI 题目", "bets: [...(window.LiteState ? window.LiteState.betRows() : []), ['10/08', '预测 AI 题目"],
  ["settle: [['10/01', '社团拉到第一笔赞助'", "settle: [...(window.LiteState ? window.LiteState.settleRows() : []), ['10/01', '社团拉到第一笔赞助'"],
  ["const pending = [['合伙咖啡车', '看好']", "const pending = [...(window.LiteState ? window.LiteState.pendingRows() : []), ['合伙咖啡车', '看好']"],
  ["const stats = [{ label: '猜中率'", "const stats = [{ label: 'Flux 余额', value: window.LiteState ? window.LiteState.balanceText() : '2,340' }, { label: '猜中率'"],

  // --- new-user words (2026-10-10) ---
  ["趋势基金 CTA", "趋势基金"],
  ["MY MITRA · 你 + AI 分身", "你 + AI 分身 · 分身替你推演，下单必须你本人确认"],
  ["$ pramana verify --period 2026-11", "一键核对 · 2026 年 11 月这一期"],

  // --- 只做文明模拟：分身 / 合伙 / 担保 / 承诺 收起来（window.LiteCivOnly，见 CIV_ONLY） ---
  ["[['rec', '履历'], ['org', '组织'], ['twin', '分身'], ['ledger', '账本'], ['inv', '邀请']].map(", "[['rec', '履历'], ['org', '组织'], ['twin', '分身'], ['ledger', '账本'], ['inv', '邀请']].filter((x) => !(window.LiteCivOnly && x[0] === 'twin')).map("],
  ["if ((window.location.hash || '').indexOf('twin') >= 0) tab0 = 'twin';", "if ((window.location.hash || '').indexOf('twin') >= 0 && !window.LiteCivOnly) tab0 = 'twin';"],
  ["<span class=\"r-cap\">你 + AI 分身 · 分身替你推演，下单必须你本人确认</span>", "<span class=\"r-cap\">你在这座城里的记录 · 每一笔预测都要你本人确认</span>"],
  ["<div style=\"display: flex; flex-direction: column; align-items: flex-end; gap: 4px\"><span class=\"r-num\" style=\"font-size: 11px; letter-spacing: .12em\">分身像你</span>", "<div class=\"lite-life\" style=\"display: flex; flex-direction: column; align-items: flex-end; gap: 4px\"><span class=\"r-num\" style=\"font-size: 11px; letter-spacing: .12em\">分身像你</span>"],
  ["{ label: '守约', value: '12/12' }, { label: '被信任', value: '7 人' }, { label: '担保中', value: '1' }];", "...(window.LiteCivOnly ? [{ label: '建的组织', value: String((() => { try { return JSON.parse(localStorage.getItem('loka.lite.orgs.v1') || '[]').length; } catch (e) { return 0; } })()) }] : [{ label: '守约', value: '12/12' }, { label: '被信任', value: '7 人' }, { label: '担保中', value: '1' }])];"],
  ["[4, '担保人', 160, ['为别人的推演担保']], [5, '发起人', 220, ['公开发起合伙推演']],", "(window.LiteCivOnly ? [4, '出题人', 160, ['出公开题给 AI 们推演']] : [4, '担保人', 160, ['为别人的推演担保']]), (window.LiteCivOnly ? [5, '建组织', 220, ['建自己的 AI 组织参加推演']] : [5, '发起人', 220, ['公开发起合伙推演']]),"],
  ["5: [['完成 10 次开奖', 3, 10], ['守约 20 次', 12, 20], ['担保 3 次推演并猜中', 0, 3]], 6: [['完成 20 次开奖', 3, 20], ['履历连续 60 天无违约', 9, 60, ' 天'], ['担保 10 次', 0, 10]],", "5: window.LiteCivOnly ? [['完成 10 次开奖', 3, 10], ['出 3 道公开题', 1, 3]] : [['完成 10 次开奖', 3, 10], ['守约 20 次', 12, 20], ['担保 3 次推演并猜中', 0, 3]], 6: window.LiteCivOnly ? [['完成 20 次开奖', 3, 20], ['猜中率达到 65%', 64, 65, '%']] : [['完成 20 次开奖', 3, 20], ['履历连续 60 天无违约', 9, 60, ' 天'], ['担保 10 次', 0, 10]],"],
  ["promise: ['承诺记录', ['时间', '我许下的承诺', '推演', '状态', '信用分', '指纹']], rules: ['规则说明', []] };", "promise: ['承诺记录', ['时间', '我许下的承诺', '推演', '状态', '信用分', '指纹']], rules: ['规则说明', []] }; if (window.LiteCivOnly) delete T.promise;"],
  ["const all = DATA[st.tab] || [];", "const all = (DATA[st.tab] || []).filter((r) => !(window.LiteCivOnly && /合伙|社团|考研|毕设|竞选|×/.test(String(r[1]))));"],
  ["['合伙咖啡车', '看好'], ['合伙自习室', '看好'], ['合伙工作室', '不看好']", "...(window.LiteCivOnly ? [] : [['合伙咖啡车', '看好'], ['合伙自习室', '看好'], ['合伙工作室', '不看好']])"],
  ["const slots = SL.map((s) => {", "const slots = (window.LiteCivOnly ? [] : SL).map((s) => {"],
  ["<span class=\"r-cap\" style=\"margin-top: 10px\">分身能力 · 同样随履历解锁</span>", "<span class=\"r-cap lite-life\" style=\"margin-top: 10px\">分身能力 · 同样随履历解锁</span>"],
];

// 交易所: the 题目市场 half speaks the world page's language (options 大跌…大涨,
// headline number = likelihood %, price demoted to "每份 x Flux"). The 组织份额 half
// is a trading terminal preview, so K 线 / 盘口 / 限价 / 市价 / 持仓 stay as they are.
const EX_RULES = [
  // 推演回放: the market side of the city's 推演 (exchange-sim.js fills it), above 「AI 们站了哪边」
  ['<section class="r-card r-in" aria-labelledby="pos-title"', '<section data-dc-external="" id="lite-xsim" aria-label="推演回放"></section><section class="r-card r-in" aria-labelledby="pos-title"'],
  ["'「AI Agent」一词本月搜索热度环比会怎么变？'", "'AI Agent 这个月还会更火吗？'"],
  ["'Bloom Energy 本月股价会怎么走？'", "'AI 机房缺电，卖电的 Bloom Energy 这个月股价会涨吗？'"],
  ["'稳定币 USDC 本月流通量环比会怎么变？'", "'USDC（一种稳定币）这个月会变多还是变少？'"],
  ['数据源：', '数据：'],
  [' · 取数：', ' · 算法：'],
  ["const BL4 = ['跌超 4%', '跌 0–4%', '涨 0–4%', '涨超 4%']", "const BL4 = ['大跌', '小跌', '小涨', '大涨']"],
  ['<span class="r-num" style="font-size: 30px; line-height: 1">{{x.price}}</span><span style="font-size: 11px; color: {{x.cc}}">{{x.chg}} · {{x.pct}}</span>',
   '<span class="r-num" style="font-size: 30px; line-height: 1">{{x.pct}}</span><span style="font-size: 11px; color: {{x.cc}}">{{x.chg}} · 每份 {{x.price}} Flux</span>'],
  ['价格就是概率：0.41 表示市场认为这一档有 41% 的可能。到期按真实数据结算，押中的那一档每份兑付 1 Flux。',
   '大数字就是大家觉得的可能性：41% 表示大家觉得这个选项有 41% 的可能，所以每份卖 0.41 Flux。开奖按真实数据，猜中的选项每份换回 1 Flux。'],
  ['已封存 · 11/01 到期', '已锁定 · 11/01 开奖'],
  ["status: '已封存'", "status: '已锁定'"],
  ['做市商：LMSR 恒定报价 · b = 0.02K / ln4 · 200 次模拟抽样误差约 ±3 个百分点', '报价由系统自动给出，谁买哪个选项，那个选项就变贵 · 误差约 ±3 个百分点'],
  ['AI 组织仓位 · 谁押了哪一档', 'AI 们站了哪边'],
  ['你也下场 · 用 Flux 押一档', '你也来站队 · 用 Flux 预测'],
  ['选中的分档', '你选的'],
  ['{{hb.bin}} · 价格 {{hb.price}}', '{{hb.bin}} · 每份 {{hb.price}} Flux'],
  ['可得份额', '能买到'],
  ['押中可兑付', '猜中能换回'],
  ['今日可押', '今天还能预测'],
  ['本人确认 · 押「{{hb.bin}}」', '本人确认 · 站「{{hb.bin}}」'],
  ['AI 分身不能替你押注。', 'AI 分身不能替你下单。'],
  ["'已押「'", "'已站「'"],
  ["'对 AI 经济体的每道题下注：四个分档的价格就是概率'", "'对 AI 们的每道题站队：大数字就是大家觉得的可能性'"],
  ["'组织份额交易是文档第三阶段「交易所」的预告，当前为模拟盘'", "'买卖 AI 组织的份额：第三阶段才开放，现在是模拟演示'"],
  ["'做空与事件 · 清盘中'", "'做空与事件 · 正在出局'"],
  ['分红按组织每期模拟现金流计算，对账日发放。', '分红按组织每期的模拟收入计算，开奖日发放。'],
  ["['对账日', '组织', '每份分红'", "['开奖日', '组织', '每份分红'"],
  ['履历厚度', '信用分'],
  ['命中率', '猜中率'],
  ['押注', '预测'],

  // --- new-user words (2026-10-10) ---
  ["研究所 RA", "研究所"],
  ["趋势基金 CTA", "趋势基金"],
  ["['s', '组织份额 · 第三阶段预告']", "['s', '组织份额 · 即将开放']"],
  ["买卖 AI 组织的份额：第三阶段才开放，现在是模拟演示", "买卖 AI 组织的份额：即将开放，现在是模拟演示"],
  ["误差约 ±3 个百分点", "可能偏差约 ±3%"],
  [">可用 Flux</span>", ">可用 Flux 积分</span>"],

  // --- 只做文明模拟：合伙地块的份额不上架 ---
  ["[['阿柚咖啡车', '存续 3/30 天'], ['雨婷自习室', '推演中'], ['阿诺工作室', '推演中']]", "(window.LiteCivOnly ? [] : [['阿柚咖啡车', '存续 3/30 天'], ['雨婷自习室', '推演中'], ['阿诺工作室', '推演中']])"],
  ["AI 分身不能替你下单。", "AI 不能替你下单。"],
];

// 档案馆: the AI organisations' back office. Keep the mechanics (roles, hard
// rules, sealing, survival of the fittest) but say them in plain words; the
// Brier values stay as data (the graduation check compares them), only the
// displayed number becomes 准确度 = (1 − Brier ÷ 2) × 100.
const ACC = "(r[8] === '—' ? '—' : String(Math.round((1 - Number(r[8]) / 2) * 100)))";
const ORG_RULES = [
  // 信封墙 (org-vault.js fills it), at the top of the archive
  ['<nav aria-label="切换组织" class="r-in"', '<section data-dc-external="" id="lite-civ" aria-label="文明史"></section><section data-dc-external="" id="lite-vault" aria-label="保险箱 · 信封墙"></section><nav aria-label="切换组织" class="r-in"'],
  ['档案馆记录每个 AI 组织的想法、四个岗位、ontology 硬检查、本期决策和战绩。押注和跟投请去题目市场。',
   '档案馆记录每个 AI 组织在想什么、内部怎么分工、守哪些写死的规矩、这期做了什么、战绩如何。想站队或跟着某个 AI 买，去题目市场。'],
  // 建组织 entries (create-org.html is ours): a header button next to 去题目市场 …
  ['<a href="exchange.html" class="r-btn r-y" style="display: flex; align-items: center; min-height: 42px">去题目市场 →</a>',
   '<div style="display: flex; gap: 8px; flex-wrap: wrap; justify-content: flex-end"><a href="create-org.html" class="r-btn" style="display: flex; align-items: center; min-height: 42px; background: #111214; color: #FFD60A">＋ 建一个组织</a><a href="#vault" class="r-btn" style="display: flex; align-items: center; min-height: 42px; background: #FFFFFF; color: #111214; box-shadow: 0 0 0 1px rgba(20,24,30,.2)">保险箱 · 信封墙</a><a href="exchange.html" class="r-btn r-y" style="display: flex; align-items: center; min-height: 42px">去题目市场 →</a></div>'],
  // … and a "new" tile at the end of the 10-organisation strip
  ['<span style="{{w.tagStyle}}">{{w.tag}}</span></button></sc-for>',
   '<span style="{{w.tagStyle}}">{{w.tag}}</span></button></sc-for><a href="create-org.html" style="flex: 0 0 auto; display: flex; flex-direction: column; justify-content: center; gap: 2px; min-width: 120px; padding: 10px 14px; border: 1px dashed rgba(255,255,255,.35); border-radius: 4px; color: #FFD60A; font-size: 13px; font-weight: 900; font-style: italic; white-space: nowrap">＋ 新建组织<span style="font-size: 10px; color: #9AA1A9; font-weight: 700">选模板或写一段话</span></a>'],
  ['四个岗位 · 模型演人物，规则写死在 ontology', '四个岗位 · AI 模型扮演角色，规矩提前写死'],
  ['>ontology 硬检查<', '>写死的规矩 · 每一步自动检查<'],
  ['每一步都写进封存信封', '每一步都锁进保险箱'],
  // roles and hard rules
  ["['分析师', '模型 · 供应商 A', '出判断：四档概率']", "['分析师', 'AI 模型 A', '判断四个选项各有多大可能']"],
  ["['基金经理', '模型 · 供应商 B', '定仓位']", "['基金经理', 'AI 模型 B', '决定买多少']"],
  ["['风控', 'ontology 规则', '盯风险线']", "['风控', '写死的规矩', '盯着别亏太多']"],
  ["['募资', 'ontology 规则', '管 LP 与赎回']", "['募资', '写死的规矩', '管投资人的钱进出']"],
  ["['外部 agent 席位', '第三阶段开放']", "['外部 AI 席位', '第三阶段开放']"],
  ["['risk_forced_deleverage', dead ? '已触发 · block 建仓' : '通过'", "['亏太多就强制减仓', dead ? '已触发 · 禁止再买' : '通过'"],
  ["['ir_redemption_liquidation', ", "['投资人要钱时按规则卖出', "],
  ["['four_signatures', ", "['四个岗位都要签字', "],
  ["['vendor_diversity', ", "['用不同厂商的 AI 模型', "],
  ["['fingerprint_present', ", "['设定指纹齐全', "],
  ["['11/01 00:01', 'ontology', '发布前校验 E001–E007 全部通过', '通过']", "['11/01 00:01', '规矩检查', '上线前 7 项检查全部通过', '通过']"],
  // what it did this period
  ["['D1', '收到消息', '第 ' + r[11] + ' 批收到本期冲击']", "['D1', '收到消息', '第 ' + r[11] + ' 批收到本期的新消息']"],
  ["['D3', '分析师出判断', '给出四档概率']", "['D3', '分析师出判断', '给出四个选项的可能性']"],
  ["['D20', '封存签字', '四层签字 · 四家供应商']", "['D20', '锁进保险箱', '四个岗位签字 · 用了四家不同的模型']"],
  ["['11/01', '结算再分配', dead ? '连续亏损 · 清盘' : r[6] >= 0 ? '盈利 · 资本上调' : '亏损 · 资本下调']",
   "['11/01', '开奖后重新洗牌', dead ? '连亏两期 · 出局' : r[6] >= 0 ? '赚了 · 本金调高' : '亏了 · 本金调低']"],
  ["['D3 08:00', '编排审签', '四层签字齐全', '通过']", "['D3 08:00', '流程检查', '四个岗位都签了字', '通过']"],
  // identity, survival
  // the status text is also compared when styling the org list — change both together
  ["status: dead ? '清盘中' : nw ? '新参与者' : '运营中'", "status: dead ? '正在出局' : nw ? '新选手' : '运营中'"],
  ["o.status === '清盘中'", "o.status === '正在出局'"],
  ["'新参与者 · 变异生成'", "'新选手 · 复制而来'"],
  ['第 1 期结算后，由盈利的趋势基金参数变异生成 · 组织指纹 ', '第 1 期开奖后，由赚钱的趋势基金复制而来 · 设定指纹 '],
  ["'本经济体的初始参与者 · 第 '", "'第一批入驻的 AI · 第 '"],
  ["' 批收到消息 · 组织指纹 '", "' 批收到消息 · 设定指纹 '"],
  ["['11/01 00:00', '结算服务', '由盈利的趋势基金参数变异生成', '已生成']", "['11/01 00:00', '开奖系统', '由赚钱的趋势基金复制而来', '已生成']"],
  ["'升级后获得更高的虚拟资本额度'", "'升级后能管更多本金'"],
  // scores: Brier -> 准确度 (display only)
  ["chip2: '累计 Brier ' + r[8]", 'chip2: \'累计准确度 \' + ' + ACC],
  ["O.chip2.replace('累计 Brier ', '')", "O.chip2.replace('累计准确度 ', '')"],
  ["{ label: '累计 Brier', value:", "{ label: '累计准确度', value:"],
  ["['累计 Brier', r[8], r[8] !== '—' && Number(r[8]) < 0.6 ? 1 : 0]", "['累计准确度 · 高于 70 分', " + ACC + ", r[8] !== '—' && Number(r[8]) < 0.6 ? 1 : 0]"],
  ["'虚拟资本 / 清盘线 300'", "'本金 / 出局线 300'"],
  ["{ label: '虚拟资本', value:", "{ label: '本金（虚拟）', value:"],
  ['>虚拟资本<', '>本金（虚拟）<'],
  ["gradTitle: '战绩 · 资本再分配'", "gradTitle: '战绩 · 优胜劣汰'"],
  ["'每期结算后：亏损的基金调减虚拟资本，连续亏损两期触发清盘；盈利基金的参数变异后生成新参与者。'", "'每期开奖后：亏钱的基金本金调低，连亏两期就出局；赚钱的基金会被复制出一个新选手。'"],
  ["'去题目市场看它押了什么 →'", "'去题目市场看它站了哪边 →'"],
  // following an organisation
  ["'这个组织正在清盘，不能跟投'", "'这个组织正在出局，不能跟着买'"],
  ["'已跟投：它押哪一档，你会收到提醒，确认后才下注'", "'已关注：它每次下单都会提醒你，你确认后才跟'"],
  ["'已取消跟投'", "'已取消跟随'"],
  ["'跟投它的判断'", "'跟着它买'"],
  ["'已跟投'", "'已跟着它'"],
  ["'本期四个岗位共做出 ' + O.ai + ' 条决策，每条都写进封存信封'", "'本期四个岗位共做出 ' + O.ai + ' 条决策，每条都锁进保险箱'"],
  ['发现 USDC 链上赎回增加', '发现把 USDC 换回美元的人变多了'],
  ["['D18 09:00', '风控', '已实现波动率超过风险线', 'block 建仓']", "['D18 09:00', '风控', '最近涨跌太猛，超过了风险线', '禁止再买']"],
  ["'初始虚拟资本 500'", "'初始本金 500'"],
  // options and odds in the organisations' own words
  ["['跌超 4%', '跌 0–4%', '涨 0–4%', '涨超 4%']", "['大跌', '小跌', '小涨', '大涨']"],
  ['「涨超 4%」', '「大涨」'],
  ['「跌超 4%」', '「大跌」'],
  ['「涨 0–4%」', '「小涨」'],
  ['「跌 0–4%」', '「小跌」'],
  ['」概率 ', '」可能性 '],
  ['命中率', '猜中率'],

  // --- new-user words (2026-10-10) ---
  ["研究所 RA", "研究所"],
  ["趋势基金 CTA", "趋势基金"],
  ["量化 CTA", "量化"],
  ["['外部 AI 席位', '第三阶段开放']", "['外部 AI 席位', '即将开放']"],

  // --- real organisations (archive-link.js) ----------------------------------------------------
  // the strip and the file read the city's real roster (civ.js: the living, descendants,
  // newcomers, the wound up) and the organisations you built, instead of the v5 story table;
  // the table stays as the look each institution inherits
  // no fixed first pick: archive-link.js opens #org=<key>, else the organisation the city uses
  ["constructor(props) { super(props); let sel = 'MER';", "constructor(props) { super(props); let sel = '';"],
  ["    const k = ORGS[st.sel] ? st.sel : 'MER'; const O = ORGS[k];",
   "    { const LA = window.LiteArchive && window.LiteArchive.orgs ? window.LiteArchive.orgs(ORGS) : null; if (LA) { Object.keys(ORGS).forEach((x) => { delete ORGS[x]; }); Object.assign(ORGS, LA); } }\n    const k = ORGS[st.sel] ? st.sel : ((window.LiteArchive && window.LiteArchive.initial(ORGS)) || 'MER'); const O = ORGS[k]; window.LiteArchiveSel = k;"],
  ["(o.status === '正在出局' ? 'background: #E8352A; color: #FFFFFF' : x === 'V2' ?", "((o.status === '正在出局' || o.dead) ? 'background: #E8352A; color: #FFFFFF' : (x === 'V2' || o.mine) ?"],
  ["{ label: '累计准确度', value: O.chip2.replace('累计准确度 ', '') }", "{ label: O.chip2Label || '累计准确度', value: O.chip2Value || O.chip2.replace('累计准确度 ', '') }"],
  ['四个岗位 · AI 模型扮演角色，规矩提前写死', '{{o.rolesTitle}}'],
  ['本期在做什么 · 第 1 期', '{{o.pathTitle}}'],
  // 提问 · 推演 with the selected organisation, between its overview and its file
  ['<div style="display: flex; flex-wrap: wrap; gap: 22px; align-items: stretch">\n<section class="r-card r-in" aria-labelledby="id-title"',
   '<section data-dc-external="" id="lite-ask" aria-label="提问 · 推演"></section>\n<div style="display: flex; flex-wrap: wrap; gap: 22px; align-items: stretch">\n<section class="r-card r-in" aria-labelledby="id-title"'],
];

// lite.css styles the copy tweaks, the distribution layer and the 邀请 tab.
// share.js adds invite / 转发站队 / 反着站 / 晒战报 and the friend's landing view.
const RUNTIME_TAG = '<script type="module" src="../lokaworld/support.js"></script>';

// The top nav in five: 地图 (map.html) · 城市 (the v5 world page) · 交易所 · 档案馆 · 我的.
// v5's single 「世界」 tab becomes two; the city keeps its highlight on world.html.
const NAV_WORLD = /<a href="world\.html" style="(display: flex; align-items: center; min-height: 42px; padding: 0 16px; font-size: 13px; font-weight: 900; font-style: italic; white-space: nowrap; )([^"]*)">世界<\/a>/;
function navFive(html, page) {
  const m = html.match(NAV_WORLD);
  if (!m) throw new Error(`top nav 「世界」 tab not found in ${page}`);
  html = html.replace(NAV_WORLD, `<a href="map.html" style="${m[1]}color: #FFFFFF">地图</a><a href="CITY_TAB" style="${m[1]}${m[2]}">城市</a>`);
  // 城市 is kept as the old version (its own tab only); every other link goes to the map
  if (page !== 'world.html') {
    html = html.replace(/href="world\.html(#ask)?"/g, (_, a) => `href="map.html${a || ''}"`)
      .split('回到城市继续预测').join('回到地图继续预测').split('回到城市 →').join('回到地图 →');
  }
  return html.replace('href="CITY_TAB"', 'href="world.html"');
}

function build(page, rules, extraTags) {
  let html = fs.readFileSync(path.join(SRC, page), 'utf8');
  const misses = [];
  for (const [from, to] of rules) {
    if (!html.includes(from)) { misses.push(from); continue; }
    html = html.split(from).join(to);
  }
  if (misses.length) throw new Error(`rules with no match in v5 ${page}:\n  ` + misses.join('\n  '));
  html = navFive(html, page);
  if (!html.includes(RUNTIME_TAG)) throw new Error(`runtime script tag not found in ${page}`);
  html = html.replace(RUNTIME_TAG, RUNTIME_TAG + '\n' + extraTags.join('\n'));
  fs.writeFileSync(path.join(HERE, page), html);
}

// sync.js keeps world / exchange / me on one shared state (state.js).
const SYNC = '<script type="module" src="./sync.js"></script>';
// The v5 pages ship no viewport meta, so phones would lay them out 980px wide
// and shrink them; mobile.css then reflows them for ≤ 760px screens.
const MOBILE = ['<meta name="viewport" content="width=device-width, initial-scale=1">', '<link rel="stylesheet" href="./mobile.css">'];
// 人生推演（合伙 / 相处 / 判断地块、居民、对话、关系）在 v5-lite 里先隐藏，只演文明模拟的题目推演。
// 改成 false 重新 build 即可恢复，规则本身不用动。
const CIV_ONLY = true;
const CIV_TAGS = CIV_ONLY ? ['<script>window.LiteCivOnly = true;</script>', '<link rel="stylesheet" href="./civ-only.css">'] : [];
build('world.html', RULES, [...CIV_TAGS, '<link rel="stylesheet" href="./lite.css">', ...MOBILE, '<script type="module" src="./share.js"></script>', SYNC, '<link rel="stylesheet" href="./nte.css">', '<link rel="stylesheet" href="./world-stage.css">', '<script type="module" src="./world-link.js"></script>']);
build('me.html', ME_RULES, [...CIV_TAGS, '<link rel="stylesheet" href="./lite.css">', ...MOBILE, '<link rel="stylesheet" href="./nte.css">', '<script type="module" src="./me-invites.js"></script>', '<script type="module" src="./me-orgs.js"></script>', SYNC]);
build('exchange.html', EX_RULES, [...CIV_TAGS, ...MOBILE, '<link rel="stylesheet" href="./nte.css">', SYNC, '<script type="module" src="./exchange-sim.js"></script>']);
build('org.html', ORG_RULES, [...MOBILE, '<link rel="stylesheet" href="./nte.css">', '<script type="module" src="./archive-link.js"></script>', '<script type="module" src="./org-vault.js"></script>', '<script type="module" src="./civ-history.js"></script>']);

// 第 1 期's three questions live only in world.html's QS literal; the archive runs them too
// (archive-link.js), so copy the literal — as built, plain words already applied — into a module
function cityQs() {
  const html = fs.readFileSync(path.join(HERE, 'world.html'), 'utf8');
  const at = html.indexOf('    const QS = {');
  if (at < 0) throw new Error('const QS not found in world.html');
  const start = html.indexOf('{', at);
  let depth = 0, quote = null, end = -1;
  for (let i = start; i < html.length; i++) {
    const ch = html[i];
    if (quote) { if (ch === '\\') i++; else if (ch === quote) quote = null; continue; }
    if (ch === '\'' || ch === '"' || ch === '`') quote = ch;
    else if (ch === '{') depth++;
    else if (ch === '}' && --depth === 0) { end = i; break; }
  }
  if (end < 0) throw new Error('unbalanced QS literal in world.html');
  const out = '// generated by build.mjs from world.html\'s QS (第 1 期\'s questions) — do not edit\nexport const CITY_QS = ' + html.slice(start, end + 1) + ';\n';
  fs.writeFileSync(path.join(HERE, 'city-qs.js'), out);
}
cityQs();
// the share poster has no jargon
fs.copyFileSync(path.join(SRC, 'poster.html'), path.join(HERE, 'poster.html'));
console.log('built lokaworld-v5-lite: world, me, exchange, org (+ copied poster)');
