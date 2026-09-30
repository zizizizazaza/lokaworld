// Arena (商学院) prototype — seed data for the in-browser mock world.
//
// Everything here is ILLUSTRATIVE. Organisation names, headlines, market
// topics and the "human market" comparison are invented for the prototype and
// are labelled as such in the UI. Nothing here is a real forecast.

// Trading organisations. `type` selects the belief model in arena_engine.js;
// `params` are the knobs a later ontology would own (kfrac = fraction of Kelly
// the Trader stakes, threshold = minimum edge before it trades).
export const TRADERS = [
  { id: 'CTA-01', name: '狼群资本', type: 'trend', typeLabel: '趋势 CTA', persona: '看见涨就跟着买，看见跌就跟着卖', capital: 100000, params: { kfrac: 0.6, momentum: 3.2, threshold: 0.03 } },
  { id: 'CTA-02', name: '北岸动量', type: 'trend', typeLabel: '趋势 CTA', persona: '只做确认过的趋势，止损很快', capital: 100000, params: { kfrac: 0.4, momentum: 2.2, threshold: 0.035 } },
  { id: 'ARB-01', name: '均值回归实验室', type: 'arb', typeLabel: '统计套利', persona: '价格偏得离谱就反着买，等它回来', capital: 100000, params: { kfrac: 0.5, threshold: 0.03 } },
  { id: 'MAC-01', name: '长桥宏观', type: 'macro', typeLabel: '全球宏观', persona: '研究政策与行业，判断“这件事会往哪个方向传导”', capital: 100000, params: { kfrac: 0.5, noise: 0.35, threshold: 0.04 } },
  { id: 'MAC-02', name: '季风宏观', type: 'macro', typeLabel: '全球宏观', persona: '看大周期，仓位重、换手低', capital: 100000, params: { kfrac: 0.45, noise: 0.5, threshold: 0.05 } },
  { id: 'EVT-01', name: '事件视界', type: 'event', typeLabel: '事件驱动', persona: '新闻一出就动手，赌第一反应', capital: 100000, params: { kfrac: 0.55, threshold: 0.04 } },
  { id: 'VC-01', name: '远岸创投', type: 'vc', typeLabel: '早期 VC', persona: '专挑小概率、大回报的方向，不怕亏', capital: 100000, params: { kfrac: 0.3, threshold: 0.02 } },
  { id: 'SHT-01', name: '空头猎人', type: 'short', typeLabel: 'Activist Short', persona: '专挑共识里的漏洞，公开唱反调', capital: 100000, params: { kfrac: 0.5, threshold: 0.03 } },
  { id: 'RTL-01', name: '散户 · 追热点群', type: 'retail_hot', typeLabel: '散户簇', persona: '消息最晚知道，KOL 喊什么买什么', capital: 60000, params: { kfrac: 0.8, threshold: 0.03 } },
  { id: 'RTL-02', name: '散户 · 逆向群', type: 'retail_contra', typeLabel: '散户簇', persona: '别人贪婪我恐惧', capital: 60000, params: { kfrac: 0.5, threshold: 0.03 } },
  { id: 'RTL-03', name: '散户 · 定投群', type: 'retail_dca', typeLabel: '散户簇', persona: '每天小额跟研报买，从不卖', capital: 60000, params: { kfrac: 0.2, threshold: 0.01 } },
];

// Information layer — they publish, they do not trade.
export const RESEARCH = { id: 'RES-01', name: '灯塔研究所', typeLabel: '研究机构' };
export const KOLS = [
  { id: 'KOL-01', name: '硅谷老张', fans: '38.2 万' },
  { id: 'KOL-02', name: '宏观小王', fans: '12.6 万' },
  { id: 'KOL-03', name: '韭菜观察室', fans: '71.9 万' },
];
export const KOL_LINES = [
  '「{bin}」稳了，别犹豫！',
  '机构都在抢「{bin}」，再不上车就晚了',
  '我早就说过，{short}要「{bin}」',
  '「{bin}」？这次真的不一样',
];

// Markets rotate through these templates. `up` headlines push probability
// toward the upper bins, `down` toward the lower ones.
const PCT_BINS = ['跌超 4%', '跌 0–4%', '涨 0–4%', '涨超 4%'];
export const MARKET_TEMPLATES = [
  {
    key: 'NVDA', short: '英伟达财报', title: '英伟达财报后 20 个交易日股价涨跌', bins: PCT_BINS,
    source: '纳斯达克收盘价', rule: '财报次日收盘 vs 第 20 个交易日收盘',
    up: ['供应链：CoWoS 产能再上调', '三家云厂商上调资本开支指引', '新一代 GPU 出货节奏快于预期', '数据中心订单排到明年二季度'],
    down: ['出口管制细则传将收紧', '大客户自研芯片进度加快', '渠道库存上升，二手 GPU 走低', '期权市场显示多头过度拥挤'],
  },
  {
    key: 'UST', short: '美债收益率', title: 'FOMC 后一个月 10 年期美债收益率变动', bins: ['降超 10bp', '降 0–10bp', '升 0–10bp', '升超 10bp'],
    source: '美国财政部每日收益率', rule: '议息次日 vs 一个月后',
    up: ['非农大超预期', '核心通胀环比 0.4%', '财政部上调发债规模', '海外央行加息预期升温'],
    down: ['零售销售转负', '初请失业金升至年内高位', '联储官员暗示放缓缩表', '避险资金流入长债'],
  },
  {
    key: 'H100', short: 'H100 租价', title: 'H100 整机月均租价环比变动', bins: PCT_BINS,
    source: '公开租赁报价指数（示意）', rule: '本月均价 vs 上月均价',
    up: ['新一批训练集群招标启动', '云厂商 GPU 排队时间拉长', '推理需求激增，现货卡紧张'],
    down: ['新一代卡开始交付，旧卡让价', '多家算力租赁商降价抢客', '二手 H100 集中出货'],
  },
  {
    key: 'BTC', short: '比特币月线', title: '比特币月末收盘价 vs 月初', bins: PCT_BINS,
    source: '主流交易所加权收盘价', rule: '月末收盘 vs 月初开盘',
    up: ['现货 ETF 连续五日净流入', '大型机构公布增持', '链上长期持有者占比创新高'],
    down: ['交易所曝出安全事件', '监管收紧稳定币发行', '矿工集中抛售'],
  },
  {
    key: 'GOLD', short: '黄金月线', title: '黄金现货月度涨跌', bins: PCT_BINS,
    source: '伦敦金现货收盘价', rule: '月末 vs 月初',
    up: ['多国央行增持黄金', '地缘局势升温', '美元指数走弱'],
    down: ['实际利率上行', '避险情绪降温', '黄金 ETF 连续流出'],
  },
  {
    key: 'OIL', short: '原油月线', title: '布伦特原油月度涨跌', bins: PCT_BINS,
    source: 'ICE 布伦特结算价', rule: '月末 vs 月初',
    up: ['OPEC+ 宣布延长减产', '中东航运受阻', '美国原油库存大降'],
    down: ['全球需求预期下调', '美国产量创新高', '停火协议达成'],
  },
];

// Names handed to organisations born from a mutated winner.
export const NEW_ORG_NAMES = ['赤潮资本', '玄武动量', '白鹭宏观', '潮汐套利', '极光事件', '青石资本', '北辰资本', '远山宏观'];

// Attribution layers for a missed settlement (原方案 4.3).
export const ATTRIBUTION = [
  { layer: '行为', text: '参与者对新闻的反应强度估计过高，散户跟风放大了错误方向' },
  { layer: '关系', text: '传导路径判断有误：把「{news}」当成了主要驱动' },
  { layer: '编排', text: '风控规则过早强平，把仓位锁在了错误的一档' },
  { layer: '时序', text: '方向判断正确，但兑现时点晚于到期日' },
];

// The orchestrator's hard rules. Hashed into the organisation fingerprint that
// every seal carries, so a rule change shows up as a different fingerprint.
export const ONTOLOGY_RULES = {
  roles: ['分析员', 'Trader', '编排员'],
  maxMarketExposure: 0.3,   // one market may hold at most 30% of NAV
  maxDrawdown: 0.25,        // drawdown past 25% halves every position
  liquidationLine: 0.5,     // NAV under 50% of starting capital → liquidation
  sealEvery: 5,             // seal a snapshot every 5 simulated days
  scoredSealIndex: 1,       // the 2nd seal after a market opens is the one scored
};

// What-if shocks for 推演. `effects` = signed strength per market template
// (+ pushes toward the upper bins, − toward the lower). Hypothetical events;
// the numbers are the prototype's assumptions, not forecasts.
export const SHOCKS = [
  { key: 'export', title: '出口管制明天升级', desc: '高端 GPU 对部分地区的出口许可全面收紧。', effects: { NVDA: -1.3, H100: 0.7, BTC: -0.2 } },
  { key: 'hike', title: '美联储意外加息 50bp', desc: '市场普遍预期按兵不动，结果一次加息 50 个基点。', effects: { UST: 1.4, NVDA: -0.6, BTC: -0.9, GOLD: -0.6, OIL: -0.3 } },
  { key: 'chip', title: '头部云厂商宣布自研芯片量产', desc: '最大的 GPU 买家之一宣布自研加速芯片开始大规模部署。', effects: { NVDA: -1.1, H100: -0.8 } },
  { key: 'halt', title: '某大型交易所暂停提币', desc: '一家头部加密货币交易所突然暂停用户提币。', effects: { BTC: -1.5, GOLD: 0.4 } },
];

// The organisation ontology (原方案 5.1) as a document: roles with their axis
// and reward type, what each may do, which roles may not be combined, the
// hard checks the orchestrator runs, and who may open / seal / publish in the
// market itself. Its canonical SHA-256 is the fingerprint every seal carries,
// so changing any rule yields a different fingerprint. Who sits in a role
// (which model) is deliberately NOT part of it: swapping a vendor does not
// change the organisation.
export const ONTOLOGY = {
  version: 'v1',
  roles: [
    { id: 'analyst', name: '分析员', axis: 'judgment', reward_type: 'brier', actions: ['publish_distribution'] },
    { id: 'trader', name: 'Trader', axis: 'position', reward_type: 'pnl', actions: ['open_position', 'close_position'] },
    { id: 'orchestrator', name: '编排员', axis: 'rules', reward_type: 'none', actions: ['block', 'deleverage', 'liquidate', 'seal'] },
  ],
  incompatible: [['trader', 'orchestrator']],
  // 原方案 5.1 的 7 条硬检查, plus two the prototype adds (exposure cap,
  // liquidation line). `enabled: false` = declared but not active this period.
  checks: [
    { id: 'exposure_cap', name: '单盘口敞口上限', trigger: '单个盘口敞口将超过净值上限', action: '拦截建仓', enabled: true, extra: true },
    { id: 'risk_forced_deleverage', name: '风控强制减仓', trigger: '已实现波动率超过风险线（本期以回撤衡量）', action: '仓位减半', enabled: true },
    { id: 'ir_redemption_liquidation', name: '赎回清算', trigger: '赎回队列占比超过阈值', action: '拦截建仓', enabled: false, why: '本期没有外部 LP，不产生赎回' },
    { id: 'liquidation_line', name: '清盘线', trigger: '净值跌破本金的一定比例', action: '清盘，策略参数存档', enabled: true, extra: true },
    { id: 'four_signatures', name: '四层签字', trigger: '行为、关系、编排、时序四层签字不足四个', action: '拦截封存', enabled: false, why: '本期由规则自动审核，暂不设人工签字' },
    { id: 'vendor_diversity', name: '供应商多样性', trigger: '四个签字来自同一模型供应商', action: '拦截封存', enabled: false, why: '随四层签字一起启用' },
    { id: 'fingerprint_present', name: '指纹在场', trigger: '信封内组织指纹为空', action: '拦截封存', enabled: true },
    { id: 'two_baselines', name: '两条基线', trigger: '共识线或天真线缺一', action: '拦截发布结算', enabled: true },
    { id: 'assumption_changed', name: '假设变更', trigger: '前提假设版本变更', action: '允许，但记录，随下期封存一并公开', enabled: true },
  ],
  market_rules: { open: ['asker', 'house'], seal: ['orchestrator'], publish_settlement: ['orchestrator'] },
  params: ONTOLOGY_RULES,
};
