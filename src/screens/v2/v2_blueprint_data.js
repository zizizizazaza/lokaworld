// v2_blueprint_data.js — Dual-track NL rules & Scope-specific Blueprint presets (synced from prototype-v2 v22)

export const NL_EXAMPLES = {
  personal: {
    zh: ['我拿 3 万兼职做 AI 副业能赚到钱吗？', '今年该买房还是继续租房？', '辞掉大厂去做一人公司靠谱吗？'],
    en: ['Can I make money doing a $5K AI side hustle?', 'Should I buy a home now or keep renting?', 'Is quitting Big Tech for a solo startup worth it?']
  },
  org: {
    zh: ['我的 X 账号怎么冷启动涨粉最快？', '70% 内容改付费墙会不会掉粉？', 'AI 产品纯闭源还是留开源退路？'],
    en: ['How should our X account grow from zero fastest?', 'Will putting 70% of content behind a $29 paywall hurt?', 'Should our AI API stay closed or open-source a fallback?']
  },
  world: {
    zh: ['OpenAI 降价 50% 谁最先扛不住？', '美联储 Q1 降息 50bp 盘口 38% 合理吗？', '出租车全换 Robotaxi 外卖骑手会受影响吗？'],
    en: ['If frontier API prices drop 50%, who breaks first?', 'Is Polymarket pricing Fed Q1 50bp cut at 38% too low?', 'If taxis become Robotaxis overnight, do courier wages fall?']
  }
};

export const NL_PARSE_RULES = [
  {
    key: 'sideHustle',
    re: /副业|兼职|5000|3\s*万|5\s*万|side\s*hustle|smb|micro.?saas/i,
    scope: 'personal', caseId: 'LW-021',
    zh: { event: '我拿出 3万–5万 每周兼职 15h 做 AI 副业', target: 'Micro-SaaS、模板与 SMB 定制', metric: '净现金流与首单胜率', horizon: '12 个月' },
    en: { event: 'putting $3K–$5K & 15h/wk into an AI side hustle', target: 'Micro-SaaS, templates & SMB custom AI', metric: 'net cash flow & win odds', horizon: '12 months' }
  },
  {
    key: 'buyHome',
    re: /买房|租房|buy.*home|rent/i,
    scope: 'personal', caseId: 'LW-015',
    zh: { event: '手握 100 万首付决策', target: '立刻买房 vs 继续租房定投指数', metric: '5 年净资产差额', horizon: '5 年' },
    en: { event: 'holding a $150K down-payment fund', target: 'buying a home now vs renting + S&P 500', metric: '5-year net worth delta', horizon: '5 years' }
  },
  {
    key: 'quitJob',
    re: /辞职|裸辞|大厂|一人公司|quit|solo\s*startup/i,
    scope: 'personal', caseId: 'LW-021',
    zh: { event: '辞掉大厂主业带着 12 个月生活费创业', target: '一人公司 AI 定制 vs 留职做副业', metric: '现金流安全边际与收入', horizon: '18 个月' },
    en: { event: 'quitting Big Tech with 12 months runway', target: 'solo AI service vs staying part-time', metric: 'cash runway & income', horizon: '18 months' }
  },
  {
    key: 'xGrowth',
    re: /x\s*账号|推特|冷启动|涨粉|twitter|cold.?start/i,
    scope: 'org', caseId: 'LW-023',
    zh: { event: 'X 账号冷启动增长', target: '矩阵日更短视频', pathB: '买 20 位 KOL 转发', metric: '净增有效关注与获客成本', horizon: '90 天' },
    en: { event: 'X account cold-start growth', target: 'daily short-video matrix', pathB: '20 KOL repost buys', metric: 'net followers & CAC', horizon: '90 days' }
  },
  {
    key: 'paywall',
    re: /付费墙|掉粉|paywall|70%/i,
    scope: 'org', caseId: 'LW-019',
    zh: { event: '创作者月净收提升', target: '70% 内容改 $29 付费墙', pathB: '免费结论 + 付费模板', metric: '月净收与公域曝光', horizon: '6 个月' },
    en: { event: 'creator net MRR growth', target: '70% behind $29 paywall', pathB: 'free verdicts + paid templates', metric: 'net MRR & reach', horizon: '6 months' }
  },
  {
    key: 'apiOutage',
    re: /闭源|开源|api|open.?source|closed/i,
    scope: 'org', caseId: 'LW-017',
    zh: { event: 'AI 产品容灾与续费率', target: '纯闭源 API 架构', pathB: '预留 15% 开源回退链路', metric: '年续费率与毛利', horizon: '12 个月' },
    en: { event: 'AI product uptime & retention', target: 'closed API only', pathB: '15% open-weight fallback', metric: 'retention & margin', horizon: '12 months' }
  },
  {
    key: 'fedCut',
    re: /美联储|降息|fed|polymarket|50bp|盘口/i,
    scope: 'world', caseId: 'LW-027',
    zh: { event: '美联储 2027 Q1 降息 50bp（市场给 38%）', target: '200 位利率与宏观 Agent', metric: '模拟概率与盘口差值', horizon: '至 2027-03' },
    en: { event: 'Fed cuts 50bp in Q1 2027 (Polymarket 38%)', target: '200 macro & rates agents', metric: 'simulated odds gap (pt)', horizon: 'by Mar 2027' }
  },
  {
    key: 'apiPrice',
    re: /降价|openai|大模型|腰斩|slash|frontier/i,
    scope: 'world', caseId: 'LW-028',
    zh: { event: '前沿大模型 API 价格再腰斩 50%', target: '闭源大厂 vs AI 应用与算力', metric: '毛利率与存活占比', horizon: '12 个月' },
    en: { event: 'frontier API prices drop 50%', target: 'closed labs vs AI apps & infra', metric: 'gross margin & survival', horizon: '12 months' }
  },
  {
    key: 'robotaxi',
    re: /robotaxi|出租车|骑手|外卖|taxi|courier/i,
    scope: 'world', caseId: 'LW-024',
    zh: { event: '一线城市出租车一夜全换 Robotaxi', target: '外卖骑手与出租车司机', metric: '时薪变化与转岗率', horizon: '12 个月' },
    en: { event: 'taxis switch to Robotaxis overnight', target: 'delivery couriers & cab drivers', metric: 'hourly wage & shift rate', horizon: '12 months' }
  }
];

/* 4-block thick blueprints for all 12 CASES + 2 extra NL scenarios (bilingual) */
export const BLUEPRINT_DATA = {
  'LW-024': {
    zh: {
      audiences: [
        { name: '全职外卖骑手', share: 35, desc: '靠午晚高峰抢单维持现金流，对单价极其敏感', tags: ['现金垫 1.6 月', '日均 10.5h'] },
        { name: '传统出租车司机', share: 35, desc: '背负车贷或份子钱，被替代后 90 天内寻找转岗出口', tags: ['转岗外卖倾向高', '现金垫 2.4 月'] },
        { name: '无人车运营商与平台', share: 30, desc: '掌握定价与运力调度权，追求单城毛利转正', tags: ['压价 42%', '抽佣 18–22%'] }
      ],
      assumptions: [
        { label: '无人车边际成本', val: '$0.58/km', note: '显著低于人工网约车盈亏线' },
        { label: '司机 90 天转岗外卖比例', val: '55%–70%', note: '决定配送池运力溢出斜率' },
        { label: '夜间通勤降价幅度', val: '35%–45%', note: '拉动总订单量但压低客单' },
        { label: '政策过渡缓冲区', val: '0 个月', note: '测试“一夜替换”极端场景' }
      ],
      questions: [
        { type: 'single', text: '出租车流水跌破保本线后，你的第一选择是？', options: ['立刻兼职/转岗跑外卖', '改跑同城货运', '回老家或转其他服务业'] },
        { type: 'open', text: '时薪跌到多少元以下你会彻底退出配送平台？' },
        { type: 'single', text: '如果你是监管方，最先会采取哪项措施？', options: ['按公里征收转岗基金', '限制单季投放上限', '先放开观望 6 个月'] }
      ],
      rule: {
        win: '以 12 个月后全职外卖骑手中位时薪变化与总就业留存率作为核心裁决',
        lose: '若无平台运力饱和且骑手时薪跌幅 <5%，则“跨行业溢出崩溃”判断不成立'
      },
      rulePresets: [
        { label: '加上牌照配额税场景', win: '比较无税 vs 每公里 $0.15 转岗税下的骑手时薪差', lose: '征收后车队停投超 50% 判为过度干预' },
        { label: '只看夜间消费端受益', win: '以城市居民年度通勤总支出下降幅度排名', lose: '平均等车时间延长超 6 分钟则体验不达标' }
      ]
    },
    en: {
      audiences: [
        { name: 'Full-time food couriers', share: 35, desc: 'Depend on peak-hour dispatch rates; ultra-sensitive to per-order pay', tags: ['1.6m cash buffer', '10.5h/day'] },
        { name: 'Traditional cab drivers', share: 35, desc: 'Carry car loans or lease fees; pivot fast once earnings collapse', tags: ['High delivery spillover', '2.4m buffer'] },
        { name: 'AV fleets & platforms', share: 30, desc: 'Control fleet pricing and algorithmic dispatch payouts', tags: ['Fares -42%', 'Take rate 18–22%'] }
      ],
      assumptions: [
        { label: 'AV marginal cost', val: '$0.58/km', note: 'Well below human cab breakeven' },
        { label: '90-day cab→courier shift', val: '55%–70%', note: 'Drives delivery supply spike' },
        { label: 'Nighttime fare drop', val: '35%–45%', note: 'Expands trips, compresses ticket size' },
        { label: 'Policy transition buffer', val: '0 months', note: 'Tests overnight shock baseline' }
      ],
      questions: [
        { type: 'single', text: 'Once cab revenue falls below breakeven, what do you do first?', options: ['Switch to food delivery', 'Move to local freight', 'Leave gig driving'] },
        { type: 'open', text: 'At what hourly wage floor would you quit delivery apps completely?' },
        { type: 'single', text: 'As a city regulator, which policy comes first?', options: ['Per-km retraining levy', 'Cap quarterly rollout', 'Wait & observe 6m'] }
      ],
      rule: {
        win: 'Rank by median courier hourly wage change and workforce retention at month 12',
        lose: 'If courier wages fall <5%, the spillover collapse hypothesis fails'
      },
      rulePresets: [
        { label: 'Test per-km retraining tax', win: 'Compare no tax vs $0.15/km levy on courier pay', lose: 'Fleet halts >50% expansion marks over-regulation' },
        { label: 'Focus on rider savings', win: 'Measure annual household commute spending reduction', lose: 'Avg wait time +6 min fails UX threshold' }
      ]
    }
  },
  'LW-021': {
    zh: {
      audiences: [
        { name: '牙科/律所小老板', share: 40, desc: '预算 $1K–$5K，没时间学工具，只愿为“直接帮我省人”买单', tags: ['看重省时', '决策 7–14 天'] },
        { name: '独立开发者同行', share: 35, desc: '高度同质化，擅长用 AI 48 小时复刻模板与轻工具', tags: ['获客内卷', '冷启动慢'] },
        { name: 'SaaS 付费个人买家', share: 25, desc: '习惯比价与免费平替，对 0 粉丝新工具信任门槛高', tags: ['转化 <1%', '次月易流失'] }
      ],
      assumptions: [
        { label: '起步资金预算', val: '$5,000', note: '包含云服务、域名与小额测试广告' },
        { label: '每周可投入工时', val: '15 小时', note: '保留主业前提下的副业上限' },
        { label: 'SMB 定制客单价', val: '$1,500–$3,000', note: '按项目或月度维护收费' },
        { label: 'SaaS 月流失率', val: '8%–15%', note: '冷启动工具常见早期流失区间' }
      ],
      questions: [
        { type: 'single', text: '这 3 种产品形态，你最愿意为哪个掏钱？', options: ['SMB 定制交付（省人力）', 'Micro-SaaS 订阅工具', '数字模板合集'] },
        { type: 'open', text: '什么情况会让你在试聊后放弃付费或次月退订？' },
        { type: 'scale', text: '面对一个 0 粉丝新团队，你的首单信任意愿（1–10 分）？' }
      ],
      rule: {
        win: '按 12 个月累计净现金流与首单达成速度综合排名',
        lose: '连续 3 个月 0 收入，或周投入持续超过 15 小时即判为出局'
      },
      rulePresets: [
        { label: '优先最快见现金', win: '90 天内拿到第一笔 ≥$1,500 实收定金即胜出', lose: '60 天内 0 付费意向对话则砍掉' },
        { label: '长期复利优先', win: '第 12 个月 MRR ≥$3,000 且流失 <6%', lose: '获客成本超过 6 个月毛利回本线' }
      ]
    },
    en: {
      audiences: [
        { name: 'Dental / law SMB owners', share: 40, desc: 'Budget $1K–$5K; no time to learn software, pay for done-for-you', tags: ['ROI focused', '7–14d close'] },
        { name: 'Indie builder peers', share: 35, desc: 'Clone simple templates & micro-tools in 48 hours using AI', tags: ['Crowded niche', 'Slow cold start'] },
        { name: 'Solo SaaS buyers', share: 25, desc: 'Compare free alternatives; low trust for zero-audience apps', tags: ['<1% conv.', 'High early churn'] }
      ],
      assumptions: [
        { label: 'Starting budget', val: '$5,000', note: 'Hosting, tools & small test spend' },
        { label: 'Weekly time cap', val: '15 hrs/wk', note: 'Part-time alongside full-time job' },
        { label: 'SMB custom ticket', val: '$1,500–$3,000', note: 'Per project or retainer delivery' },
        { label: 'SaaS monthly churn', val: '8%–15%', note: 'Typical early-stage retention drag' }
      ],
      questions: [
        { type: 'single', text: 'Which of these 3 offers would you actually pay for today?', options: ['SMB custom AI setup', 'Micro-SaaS subscription', 'Digital template pack'] },
        { type: 'open', text: 'What is the #1 reason you would pass or cancel after month one?' },
        { type: 'scale', text: 'Trust level in buying from a zero-audience maker (1–10)?' }
      ],
      rule: {
        win: 'Rank by 12-month net cash flow and time-to-first-dollar',
        lose: 'Zero revenue for 3 straight months or >15 hrs/wk burn disqualifies'
      },
      rulePresets: [
        { label: 'Fastest cash first', win: 'Close first >=$1,500 paid deal within 90 days', lose: '0 qualified buyer calls by day 60' },
        { label: 'Compounding MRR', win: 'Hit $3K MRR by month 12 with <6% churn', lose: 'CAC payback exceeds 6 months' }
      ]
    }
  },
  'LW-019': {
    zh: {
      audiences: [
        { name: '死忠核心读者', share: 25, desc: '愿意为深度判断和省时工具持续付费', tags: ['占比约 20–25%', '复购高'] },
        { name: '公域路人粉', share: 55, desc: '主要刷免费结论和转发，遇付费墙大概率滑走', tags: ['决定传播率', '易掉取关'] },
        { name: '品牌/商单赞助方', share: 20, desc: '只看曝光量与互动率，决定 B 端保底收入', tags: ['依赖公域流量', '按 CPM 定价'] }
      ],
      assumptions: [
        { label: '当前粉丝基数', val: '12 万', note: '含 X / Newsletter 核心触达人群' },
        { label: '付费墙月费', val: '$29/月', note: '70% 深度内容转入付费区' },
        { label: '对照模板客单价', val: '$49/次', note: '结论保持免费，仅卖可复用工具' },
        { label: '商单月均占比', val: '35%', note: '曝光下跌超过 50% 会触发降价' }
      ],
      questions: [
        { type: 'single', text: '如果 70% 内容锁进 $29 付费墙，你会怎么做？', options: ['继续付费订阅', '取消关注找平替', '只看免费摘要'] },
        { type: 'single', text: '免费看结论 + 按需买 $49 模板，你更接受哪种？', options: ['更偏好按需买模板', '更偏好包月全看', '两边都不会付'] },
        { type: 'open', text: '什么样的内容价值会让你觉得月付 $29 非常划算？' }
      ],
      rule: {
        win: '按 6 个月总净收（订阅+模板+商单）与公域曝光保留率综合评判',
        lose: '公域曝光跌超 65% 且付费留存低于 15%，判为透支流量池'
      },
      rulePresets: [
        { label: '纯现金最大化', win: '6 个月累计净收入最高者胜出，忽略短期掉粉', lose: '总净收低于改造前基准线' },
        { label: '保住长期增长', win: '在月净收增长 ≥20% 同时维持月增粉 >3%', lose: '月自然新增跌超 50%' }
      ]
    },
    en: {
      audiences: [
        { name: 'Core super-fans', share: 25, desc: 'Will happily pay for deep frameworks & time-saving assets', tags: ['~20–25% share', 'High retention'] },
        { name: 'Casual feed readers', share: 55, desc: 'Scroll for free insights; bounce instantly at hard paywalls', tags: ['Drives reach', 'High churn'] },
        { name: 'Brand sponsors', share: 20, desc: 'Buy impressions and engagement; sensitive to reach drops', tags: ['CPM priced', 'Reach dependent'] }
      ],
      assumptions: [
        { label: 'Current audience', val: '120,000', note: 'Combined X & newsletter followers' },
        { label: 'Paywall price', val: '$29/mo', note: '70% of deep posts gated' },
        { label: 'Template offer', val: '$49 once', note: 'Verdicts stay free; sell playbooks' },
        { label: 'Sponsor revenue share', val: '35%', note: 'Reprices if reach drops >50%' }
      ],
      questions: [
        { type: 'single', text: 'If 70% of posts go behind a $29/mo paywall, you will…', options: ['Subscribe immediately', 'Unfollow for free rivals', 'Only read free previews'] },
        { type: 'single', text: 'Free verdicts + optional $49 template vs hard paywall?', options: ['Prefer free + templates', 'Prefer monthly pass', 'Pay for neither'] },
        { type: 'open', text: 'What makes a $29/mo creator subscription feel like a no-brainer?' }
      ],
      rule: {
        win: '6-month total net revenue (subs + templates + sponsors) & reach retention',
        lose: 'Reach drops >65% and paid retention <15% marks audience burn'
      },
      rulePresets: [
        { label: 'Max short-term cash', win: 'Highest 6m total net revenue wins regardless of reach', lose: 'Net revenue below pre-change baseline' },
        { label: 'Protect growth loop', win: '+20% net revenue while keeping >3% monthly follower growth', lose: 'Organic reach falls >50%' }
      ]
    }
  },
  'LW-017': {
    zh: {
      audiences: [
        { name: '重度依赖单 API 的 SaaS', share: 45, desc: '无本地回退模型，停服 72h 即引发退款与差评', tags: ['高杠杆', '现金垫 3–5 月'] },
        { name: '企业 B 端采购方', share: 35, desc: '要求 SLA >99.9%，故障超过 48h 触发违约审查', tags: ['重视容灾', '续费决策慢'] },
        { name: '开源模型与自建算力方', share: 20, desc: '故障窗口期迎来集中迁移与高溢价订单', tags: ['承接回退', '成本高 1.4x'] }
      ],
      assumptions: [
        { label: 'API 中断持续时长', val: '30 天', note: '测试极端单点依赖断裂冲击' },
        { label: '企业 SLA 容忍上限', val: '48 小时', note: '超时将触发月费退款与解约评估' },
        { label: '开源回退改造成本', val: '15% 研发工时', note: '提前预留可切换推理路由' },
        { label: '自建备胎溢价', val: '1.3x–1.6x', note: '短期算力与运维成本上升区间' }
      ],
      questions: [
        { type: 'single', text: '主云端 API 停服第 3 天，你作为付费客户会？', options: ['立刻申请退款并切竞品', '观望 1 周等恢复', '要求签署双活容灾赔付'] },
        { type: 'scale', text: '愿为“15% 开源回退保障”多付多少年费溢价（1–10 分）？' },
        { type: 'open', text: '团队在什么条件下才会真的投入工时搭多云容灾？' }
      ],
      rule: {
        win: '按 12 个月净续费率、违约退款额与综合毛利率比较',
        lose: '中断期间核心功能不可用超 72 小时且无备胎，直接判出局'
      },
      rulePresets: [
        { label: '极端保命优先', win: '中断 30 天内客户留存率 ≥70% 为胜', lose: '现金储备跌破 2 个月工资线' },
        { label: '正常年份算账', win: '假设故障概率 5%，期望年毛利更高者胜', lose: '容灾维护吃掉超 8% 净利润' }
      ]
    },
    en: {
      audiences: [
        { name: 'Single-API wrapper SaaS', share: 45, desc: 'No fallback router; 72h downtime triggers refund waves', tags: ['High fragility', '3–5m runway'] },
        { name: 'Enterprise buyers', share: 35, desc: 'Enforce 99.9% SLA; 48h outage opens contract exits', tags: ['SLA strict', 'Slow switch'] },
        { name: 'Open-weight infra labs', share: 20, desc: 'Absorb panic migrations at surge pricing', tags: ['Backup winner', '1.4x cost'] }
      ],
      assumptions: [
        { label: 'Outage duration', val: '30 days', note: 'Extreme single-vendor blackout' },
        { label: 'SLA breach limit', val: '48 hours', note: 'Triggers credits & churn reviews' },
        { label: 'Fallback build cost', val: '15% eng time', note: 'Pre-built open-weight routing' },
        { label: 'Self-host cost delta', val: '1.3x–1.6x', note: 'Short-term GPU & ops premium' }
      ],
      questions: [
        { type: 'single', text: 'On day 3 of a vendor API blackout, as a customer you…', options: ['Refund & switch rivals', 'Wait 1 week', 'Demand multi-cloud SLA'] },
        { type: 'scale', text: 'Willingness to pay extra for built-in fallback uptime (1–10)?' },
        { type: 'open', text: 'What pushes your team to actually ship multi-model failover?' }
      ],
      rule: {
        win: 'Compare 12-month net retention, SLA refunds & gross margin',
        lose: 'Downtime >72h without fallback disqualifies the architecture'
      },
      rulePresets: [
        { label: 'Survival first', win: 'Keep >=70% active customers during 30-day shock', lose: 'Runway drops under 2 months' },
        { label: 'Expected-value ROI', win: 'Higher risk-adjusted margin at 5% outage odds', lose: 'Failover overhead >8% of profit' }
      ]
    }
  },
  'LW-015': {
    zh: {
      audiences: [
        { name: '稳健理财派', share: 35, desc: '优先消除确定性高息负债，追求睡得着觉', tags: ['厌恶回撤', '重确定性'] },
        { name: '长期定投派', share: 40, desc: '看重 5–10 年复利，愿意承受短期 -15% 波动', tags: ['标普 500 锚点', '长周期'] },
        { name: '职业跃迁/Gap 派', share: 25, desc: '认为 25–35 岁最大资产是技能与喘息重启', tags: ['人力资本投资', '现金流断档风险'] }
      ],
      assumptions: [
        { label: '手头闲置资金', val: '$15,000', note: '扣除 3 个月应急金后的可支配款' },
        { label: '信用卡/消费贷年化', val: '18%–24%', note: '提前还掉等于无风险同收益' },
        { label: '标普 500 长期年化', val: '7%–10%', note: '含短期回撤波动，非保本收益' },
        { label: 'Gap 半年总消耗', val: '$9,000–$12,000', note: '取决于城市生活成本与医保' }
      ],
      questions: [
        { type: 'single', text: '这笔 $15,000 闲钱，你会首选哪种分配？', options: ['先还清高息债', '分批定投标普 500', '留作 Gap 半年生活费'] },
        { type: 'open', text: '如果市场短期跌 20% 或求职延后 3 个月，你会后悔哪个决定？' },
        { type: 'scale', text: '你当前对职业收入稳定性的把握（1–10 分）？' }
      ],
      rule: {
        win: '综合 3 年净资产期望值与最大心理/现金流回撤风险排名',
        lose: '应急金跌破 2 个月开销或新增高息透支直接判为失败'
      },
      rulePresets: [
        { label: '只算财务净值账', win: '3 年后确定性净资产最高者胜出', lose: '实际年化回报跑输高息债利率' },
        { label: '防爆雷安全优先', win: '最坏情景下不断裂现金流且睡得着', lose: '出现被迫低点割肉或借新债' }
      ]
    },
    en: {
      audiences: [
        { name: 'Debt-free pragmatists', share: 35, desc: 'Lock in guaranteed interest savings and peace of mind', tags: ['Low risk', 'Guaranteed ROI'] },
        { name: 'Index compounders', share: 40, desc: 'Focus on 5–10y compounding; tolerate -15% drawdowns', tags: ['S&P 500', 'Long horizon'] },
        { name: 'Career-pivot takers', share: 25, desc: 'Bet on skill upgrades & burnout recovery as top ROI', tags: ['Human capital', 'Income gap'] }
      ],
      assumptions: [
        { label: 'Available cash', val: '$15,000', note: 'After basic emergency reserve' },
        { label: 'High-interest debt APR', val: '18%–24%', note: 'Paying down = risk-free return' },
        { label: 'S&P 500 expected return', val: '7%–10%/yr', note: 'Volatile, not guaranteed' },
        { label: '6-month sabbatical burn', val: '$9K–$12K', note: 'City rent + healthcare dependent' }
      ],
      questions: [
        { type: 'single', text: 'How would you allocate this $15K first?', options: ['Pay off high-APR debt', 'DCA into S&P 500', 'Fund a 6m sabbatical'] },
        { type: 'open', text: 'Which choice hurts most if stocks drop 20% or job hunting takes +3m?' },
        { type: 'scale', text: 'Confidence in your core income stability over 12m (1–10)?' }
      ],
      rule: {
        win: 'Balance 3-year expected net worth against worst-case cash drawdown',
        lose: 'Emergency cash falling below 2 months burn fails the plan'
      },
      rulePresets: [
        { label: 'Pure net-worth math', win: 'Highest expected 3-year net worth wins', lose: 'Return trails debt APR' },
        { label: 'Downside protection', win: 'Zero forced selling or new debt in bear case', lose: 'Forced liquidation at market dip' }
      ]
    }
  },
  'LW-012': {
    zh: {
      audiences: [
        { name: '中低收入工薪家庭', share: 45, desc: '必需品支出占比高，关税上涨直接挤压季度储蓄', tags: ['弹性低', '高敏感'] },
        { name: '中高收入有房家庭', share: 35, desc: '锁住旧低息房贷者受影响小，新购房与换车承压', tags: ['资产缓冲', '耐用品推迟'] },
        { name: '零售进口商与企业', share: 20, desc: '决定将 15% 关税转嫁给终端消费者的比例', tags: ['成本传导', '毛利挤压'] }
      ],
      assumptions: [
        { label: '关税上调幅度', val: '15%', note: '覆盖主要进口消费品与中间品' },
        { label: '成本向终端转嫁率', val: '60%–75%', note: '零售商无法完全内部消化' },
        { label: '基准利率状态', val: '维持高位', note: '信用卡与车贷月供无缓解' },
        { label: '观察时间窗口', val: '90 天', note: '捕捉首轮涨价与消费缩减反应' }
      ],
      questions: [
        { type: 'single', text: '进口耐用品涨价 10% 后，家庭会先砍哪项开支？', options: ['推迟换车与大件家电', '减少外出餐饮娱乐', '动用储蓄维持现状'] },
        { type: 'open', text: '季度账单多出多少美元会让你开始缩减非必需订阅？' },
        { type: 'single', text: '作为零售商，你会承担多大比例的关税涨幅？', options: ['转嫁 70% 以上给买家', '对半吸收保份额', '先囤货推迟提价'] }
      ],
      rule: {
        win: '按 90 天后美国家庭季度可支配现金流中位变化与消费降级比例裁决',
        lose: '若零售商内部吸收 >80% 关税且通胀未抬升，则冲击判断失效'
      },
      rulePresets: [
        { label: '叠加减税对冲', win: '测算关税 - 退税净效应下的家庭现金流', lose: '低收入组储蓄率继续恶化' }
      ]
    },
    en: {
      audiences: [
        { name: 'Middle/lower-income households', share: 45, desc: 'Essentials consume most income; tariffs hit savings directly', tags: ['Low buffer', 'High sensitivity'] },
        { name: 'Upper-income homeowners', share: 35, desc: 'Fixed low mortgages cushion shock; durable goods delayed', tags: ['Asset cushion', 'Defer upgrades'] },
        { name: 'Retail importers', share: 20, desc: 'Decide how much of the 15% tariff passes to shoppers', tags: ['Pass-through', 'Margin squeeze'] }
      ],
      assumptions: [
        { label: 'Tariff hike', val: '15%', note: 'Broad imported consumer goods' },
        { label: 'Price pass-through', val: '60%–75%', note: 'Share passed to checkout prices' },
        { label: 'Fed rates', val: 'Hold flat', note: 'No relief on cards or auto loans' },
        { label: 'Window', val: '90 days', note: 'Captures initial repricing shock' }
      ],
      questions: [
        { type: 'single', text: 'When durables jump 10%, what gets cut first?', options: ['Delay cars/appliances', 'Cut dining & travel', 'Dip into savings'] },
        { type: 'open', text: 'What extra monthly bill triggers cutting discretionary subscriptions?' },
        { type: 'single', text: 'As a retailer, how much tariff do you pass through?', options: ['Pass >70% to buyers', 'Split 50/50', 'Front-load inventory'] }
      ],
      rule: {
        win: 'Measure median 90-day household disposable cash drop',
        lose: 'If retailers absorb >80% with flat CPI, shock thesis fails'
      },
      rulePresets: [
        { label: 'Offset with tax cut', win: 'Net cashflow after tariff vs tax rebate', lose: 'Bottom-half savings fall further' }
      ]
    }
  },
  'LW-026': {
    zh: {
      audiences: [
        { name: '机构 ETF 资金盘', share: 35, desc: '按季度再平衡与风控止盈，高位突破易引发获利回吐', tags: ['大额资金', '风控纪律'] },
        { name: '加密原生趋势散户', share: 40, desc: 'FOMO 情绪强，擅长追突破但也最易在高杠杆插针中爆仓', tags: ['高波动', '情绪驱动'] },
        { name: '长期定投配置者', share: 25, desc: '无视短期 20% 回调，只看持仓均价与 3 年夏普比', tags: ['低频纪律', '不加杠杆'] }
      ],
      assumptions: [
        { label: '触发事件价格', val: '$150,000', note: '30 天内快速放量突破关键整数关' },
        { label: '历史突破后回撤', val: '15%–28%', note: '过热资金率下的常见洗盘区间' },
        { label: '定投拆分期数', val: '12 周', note: '每周等额买入平滑进场均价' },
        { label: '测试投入金额', val: '$10,000', note: '不含额外合约杠杆' }
      ],
      questions: [
        { type: 'single', text: 'BTC 突破 $150K 当周，你的实际操作是？', options: ['立刻梭哈追突破', '拆 12 周分批定投', '先止盈等回撤'] },
        { type: 'open', text: '资金费率飙升到多少你会停止追高或减半仓位？' },
        { type: 'scale', text: '若买完 2 周回撤 -20%，你扛住不割肉的概率（1–10 分）？' }
      ],
      rule: {
        win: '按 12 个月风险调整后收益（收益率 ÷ 最大回撤）对比追高与定投',
        lose: '中途因情绪回撤 >25% 被迫割肉出场即判策略失效'
      },
      rulePresets: [
        { label: '只看绝对收益率', win: '12 个月期末净值最高者胜', lose: '回撤期间触发强平或清仓' }
      ]
    },
    en: {
      audiences: [
        { name: 'ETF & institutional desks', share: 35, desc: 'Rebalance on risk limits; often take profits into spikes', tags: ['Large flows', 'Disciplined'] },
        { name: 'Momentum retail', share: 40, desc: 'Chase breakouts aggressively; vulnerable to leverage flushes', tags: ['High beta', 'FOMO driven'] },
        { name: 'DCA allocators', share: 25, desc: 'Ignore -20% swings; optimize entry cost & 3y Sharpe', tags: ['No leverage', 'Rule based'] }
      ],
      assumptions: [
        { label: 'Breakout trigger', val: '$150,000', note: 'Fast move within 30 days' },
        { label: 'Post-break pullback', val: '15%–28%', note: 'Typical leverage reset zone' },
        { label: 'DCA schedule', val: '12 weeks', note: 'Equal weekly buys' },
        { label: 'Position size', val: '$10,000', note: 'Spot only, zero leverage' }
      ],
      questions: [
        { type: 'single', text: 'BTC clears $150K this week — what do you execute?', options: ['Lump-sum breakout buy', '12-week DCA', 'Trim & wait for dip'] },
        { type: 'open', text: 'What funding-rate or drawdown level forces you to pause buying?' },
        { type: 'scale', text: 'Odds you hold through a sudden -20% flush (1–10)?' }
      ],
      rule: {
        win: 'Compare 12-month risk-adjusted return (gain / max drawdown)',
        lose: 'Panic-selling at >25% drawdown disqualifies the strategy'
      },
      rulePresets: [
        { label: 'Pure total return', win: 'Highest 12m ending balance wins', lose: 'Forced liquidation during flush' }
      ]
    }
  },
  'LW-025': {
    zh: {
      audiences: [
        { name: '计算机应届毕业生', share: 40, desc: '面临校招 HC 骤减，纠结短期上岸稳妥还是硬啃 AI 栈', tags: ['焦虑度高', '现金垫 6 月'] },
        { name: '中小科技公司老板', share: 35, desc: '不愿培养纯新手，但高薪抢能用 AI 独立交付的复合型工程师', tags: ['要即战力', '重作品集'] },
        { name: '体制内/考公上岸派', share: 25, desc: '看重长期确定性，但忽视 1–2 年脱产备考的机会成本', tags: ['竞争极卷', '起薪稳'] }
      ],
      assumptions: [
        { label: '初级岗校招缩减', val: '60%–80%', note: '大厂优先用 AI 提效取代纯 CRUD' },
        { label: 'AI 全栈起薪区间', val: '$18K–$35K/年', note: '按国内折算亦体现作品集溢价' },
        { label: '考公平均上岸周期', val: '1.5–2 年', note: '热门岗位报录比常超 80:1' },
        { label: '观察回报周期', val: '3 年', note: '覆盖首次就业与第一次跳槽' }
      ],
      questions: [
        { type: 'single', text: '如果你是 2026 计算机应届生，你选哪条路？', options: ['冲 AI 全栈 + 真实作品集', '全职脱产考公上岸', '先接外包/实习保现金流'] },
        { type: 'open', text: '什么样的 AI 项目作品会让你作为老板立刻发 Offer？' },
        { type: 'scale', text: '你对未来 3 年岗位薪资弹性与可迁移性的重视程度（1–10）？' }
      ],
      rule: {
        win: '按 3 年累计收入、就业达成率与职业可迁移性综合评分',
        lose: '连续 12 个月既无 Offer 也未上岸，判为时间成本失控'
      },
      rulePresets: [
        { label: '最求稳妥底线', win: '2 年内获得稳定五险一金/正式岗概率最高者胜', lose: '脱产超 18 个月未上岸' }
      ]
    },
    en: {
      audiences: [
        { name: 'CS new grads', share: 40, desc: 'Entry roles vanish; weighing safe exam tracks vs AI building', tags: ['High anxiety', '6m runway'] },
        { name: 'Startup hiring leads', share: 35, desc: 'Skip raw juniors; pay up for AI-native full-stack shippers', tags: ['Portfolio first', 'Ship fast'] },
        { name: 'Civil-service candidates', share: 25, desc: 'Trade upside for stability; absorb 1–2y exam opportunity cost', tags: ['80:1 odds', 'Stable pay'] }
      ],
      assumptions: [
        { label: 'Junior HC reduction', val: '60%–80%', note: 'AI replaces routine CRUD roles' },
        { label: 'AI builder starting pay', val: 'Market +20%', note: 'Strong premium for shipped apps' },
        { label: 'Exam pass cycle', val: '1.5–2 yrs', note: 'High applicant-to-seat ratio' },
        { label: 'Evaluation horizon', val: '3 years', note: 'Captures first job + first jump' }
      ],
      questions: [
        { type: 'single', text: 'As a 2026 CS grad, which path do you pick?', options: ['AI full-stack + live portfolio', 'Full-time civil-service exam', 'Freelance/internship bridge'] },
        { type: 'open', text: 'What single shipped project convinces a startup lead to hire immediately?' },
        { type: 'scale', text: 'Importance of 3-year skill portability vs fixed stability (1–10)?' }
      ],
      rule: {
        win: 'Rank by 3-year cumulative income, placement rate & skill portability',
        lose: '12+ months with neither an offer nor exam pass fails'
      },
      rulePresets: [
        { label: 'Stability first', win: 'Highest odds of permanent role within 24m', lose: 'Unplaced >18 months' }
      ]
    }
  },
  'LW-023': {
    zh: {
      audiences: [
        { name: 'X 核心科技/AI 玩家', share: 45, desc: '喜欢看干货结论和硬核实测，讨厌硬广感转发', tags: ['留存主力', '高互动'] },
        { name: '短视频信息流路人', share: 35, desc: '容易被 3 秒强钩子吸引关注，但垂直度与复购偏低', tags: ['涨粉快', '易沉睡'] },
        { name: '被投放的腰部 KOL', share: 20, desc: '关注报价与内容贴合度，背书效应强但单次昂贵', tags: ['单次 $300–$800', '转化集中'] }
      ],
      assumptions: [
        { label: '90 天推广总预算', val: '$3,000–$6,000', note: '两种冷启动路径控制在同预算' },
        { label: 'KOL 单条转发成本', val: '$150–$300', note: '共 20 位腰部精准科技博主' },
        { label: '矩阵号日更产出', val: '3–5 条/天', note: '含剪辑、钩子改写与跨号分发' },
        { label: '有效粉丝定义', val: '30 天仍互动或回访', note: '剔除僵尸与纯吃瓜取关' }
      ],
      questions: [
        { type: 'single', text: '在 X 上刷到以下哪种内容，你更愿意点关注？', options: ['硬核模拟结论短视频', '常关注 KOL 推荐转发', '长篇复盘文字帖'] },
        { type: 'open', text: 'KOL 转发刚涨粉后，看到什么内容会让你立刻取关？' },
        { type: 'scale', text: '矩阵号日更内容带给你“重复感”的扣分程度（1–10 分）？' }
      ],
      rule: {
        win: '按 90 天净增有效关注数、单粉获取成本（CAC）与 30 天留存率综合裁决',
        lose: '单粉获取成本 >$2.50 或 30 天留存低于 20% 即判为低效烧钱'
      },
      rulePresets: [
        { label: '追求冷启动爆发', win: '前 30 天破 5,000 真实关注最快者胜', lose: '首月自然互动率 <1.2%' },
        { label: '严控单粉成本', win: '单有效粉成本最低且可规模复制者胜', lose: 'CAC 高于自然增长 3 倍' }
      ]
    },
    en: {
      audiences: [
        { name: 'AI / tech X regulars', share: 45, desc: 'Follow sharp data & demos; tune out obvious paid promos', tags: ['Core retention', 'High reply'] },
        { name: 'Short-video scrollers', share: 35, desc: 'Hooked by punchy 3s clips; lower vertical intent', tags: ['Fast volume', 'Soft retention'] },
        { name: 'Mid-tier KOLs', share: 20, desc: 'Bring instant trust when topic matches, pricey per blast', tags: ['$150–$300/post', 'Spike traffic'] }
      ],
      assumptions: [
        { label: '90-day budget', val: '$3K–$6K', note: 'Equal budget across both plans' },
        { label: 'KOL repost fee', val: '$150–$300', note: '20 niche tech accounts' },
        { label: 'Matrix clip cadence', val: '3–5 clips/day', note: 'Automated edits + hook variants' },
        { label: 'Valid follower bar', val: '30d active/visit', note: 'Filters dead or bounce follows' }
      ],
      questions: [
        { type: 'single', text: 'What makes you hit Follow on X fastest?', options: ['Punchy simulation clip', 'Trusted KOL repost', 'Deep breakdown thread'] },
        { type: 'open', text: 'After following via a KOL repost, what triggers an instant unfollow?' },
        { type: 'scale', text: 'How fast do repetitive matrix clips cause fatigue (1–10)?' }
      ],
      rule: {
        win: 'Rank by 90-day valid followers gained, CAC & 30-day retention',
        lose: 'CAC >$2.50 or 30d retention <20% fails the channel'
      },
      rulePresets: [
        { label: 'Fastest breakout', win: 'First to cross 5,000 real followers in 30d', lose: 'Engagement rate <1.2%' },
        { label: 'Strict CAC efficiency', win: 'Lowest repeatable valid-follower CAC', lose: 'CAC >3x organic baseline' }
      ]
    }
  },
  'LW-027': {
    zh: {
      audiences: [
        { name: '美联储鹰派/通胀观察员', share: 35, desc: '紧盯核心 CPI 与服务业粘性，认为 50bp 降息门槛极高', tags: ['看空激进降息', '数据驱动'] },
        { name: '宏观对冲/就业担忧派', share: 35, desc: '关注失业率跳升与信贷紧缩，押注被迫预防性大降息', tags: ['看多降息', '盯非农'] },
        { name: 'Polymarket 盘口交易员', share: 30, desc: '按赔率差额与流动性定价，警惕消息滞后与拥挤交易', tags: ['当前盘口 38%', '套利导向'] }
      ],
      assumptions: [
        { label: '当前 Polymarket 盘口', val: '38%', note: '2027 Q1 降息 50bp 的市场隐含概率' },
        { label: '核心 CPI 警戒线', val: '3.2%', note: '连续两月高于此线会大幅封死空间' },
        { label: '失业率触发阈值', val: '4.6%', note: '快速越线将迫使 Fed 转向大幅宽松' },
        { label: '结算截止日期', val: '2027-03-31', note: '以 FOMC 官方利率决议为准' }
      ],
      questions: [
        { type: 'single', text: '对照当前 38% 盘口，你认为真实发生概率在？', options: ['>50%（盘口明显低估）', '30%–45%（定价合理）', '<25%（盘口明显高估）'] },
        { type: 'open', text: '哪一份数据发布最可能让你在 24 小时内彻底反手改押注？' },
        { type: 'scale', text: '你对当前预测的把握程度（1–10 分）？' }
      ],
      rule: {
        win: '输出 200 位 Agent 聚合概率与 38% 盘口的真实差值（edge）及触发路径',
        lose: '若与盘口偏差 <5pt 则视为无明显错价，不建议出手'
      },
      rulePresets: [
        { label: '严格套利过滤', win: '模拟概率偏离盘口 ≥12pt 才给出强信号', lose: '偏差 <8pt 判为市场已充分定价' }
      ]
    },
    en: {
      audiences: [
        { name: 'Inflation hawks', share: 35, desc: 'Track core CPI & services stickiness; high bar for 50bp cut', tags: ['Hawkish', 'CPI focused'] },
        { name: 'Labor-market doves', share: 35, desc: 'Watch payroll cooling & credit stress; expect preventive cut', tags: ['Dovish', 'Jobs focused'] },
        { name: 'Polymarket traders', share: 30, desc: 'Price odds gaps & liquidity; fade crowded consensus moves', tags: ['Market 38%', 'Edge driven'] }
      ],
      assumptions: [
        { label: 'Polymarket odds', val: '38%', note: 'Implied probability for Q1 50bp cut' },
        { label: 'Core CPI red line', val: '3.2%', note: 'Two prints above blocks big cuts' },
        { label: 'Unemployment trigger', val: '4.6%', note: 'Fast breach forces Fed pivot' },
        { label: 'Resolution date', val: '2027-03-31', note: 'Official FOMC rate decision' }
      ],
      questions: [
        { type: 'single', text: 'Versus 38% market odds, where is true probability?', options: ['>50% (underpriced)', '30%–45% (fair)', '<25% (overpriced)'] },
        { type: 'open', text: 'Which single macro release would flip your position within 24h?' },
        { type: 'scale', text: 'Conviction in your probability estimate (1–10)?' }
      ],
      rule: {
        win: 'Report simulated probability vs 38% market odds gap (edge)',
        lose: 'Gap <5pt means efficiently priced — no trade signal'
      },
      rulePresets: [
        { label: 'Strict edge filter', win: 'Flag only if gap >=12pt vs market', lose: 'Gap <8pt = pass' }
      ]
    }
  },
  'LW-028': {
    zh: {
      audiences: [
        { name: '开源模型研发与社区', share: 40, desc: '依托高效蒸馏、合成数据与高频迭代逼近闭源前沿', tags: ['成本极低', '迭代快'] },
        { name: '闭源大厂研究团队', share: 35, desc: '掌握超大算力集群与独家 RL 数据，守住榜首溢价', tags: ['算力壁垒', '护城河'] },
        { name: 'Arena 盲测用户与盘口方', share: 25, desc: '依据真实对话体感与盘口 29% 赔率判断胜率', tags: ['当前盘口 29%', '口碑投票'] }
      ],
      assumptions: [
        { label: '当前 Polymarket 盘口', val: '29%', note: '2027 年中开源登顶 Arena 的隐含概率' },
        { label: '闭源领先时间窗口', val: '4–6 个月', note: '新旗舰发布到开源追平的平均间隔' },
        { label: '前沿推理降价速度', val: '年化 -50%', note: '缩小两者商用成本与普及差距' },
        { label: '判定榜单标准', val: 'Chatbot Arena 总榜', note: '2027-06-30 前任意一周居首' }
      ],
      questions: [
        { type: 'single', text: '2027 年中前，开源模型真能拿一次总榜第一吗？', options: ['能，且大概率超过 40%', '难，最多追到前三', '不可能，差距会被拉大'] },
        { type: 'open', text: '哪项变量（算力封锁/合成数据/盲测偏好）最容易扭转胜负？' },
        { type: 'scale', text: '对你而言，开源“够用 95%”与“登顶第 1”的商业差距（1–10 分）？' }
      ],
      rule: {
        win: '输出 200 位 Agent 聚合概率与 29% 盘口差值，定位关键领先窗口',
        lose: '若闭源新代际持续保持 >35 分 Elo 优势且盘口差 <5pt，则维持低估不成立'
      },
      rulePresets: [
        { label: '看商用渗透而非榜首', win: '改测开源模型在企业 API 调用量占比是否超 45%', lose: '低于 25% 判为 niche 工具' }
      ]
    },
    en: {
      audiences: [
        { name: 'Open-weight labs & community', share: 40, desc: 'Close gaps fast via distillation & synthetic post-training', tags: ['Lean cost', 'Rapid ships'] },
        { name: 'Closed frontier labs', share: 35, desc: 'Hold compute scale & proprietary RL data to defend #1', tags: ['Compute moat', 'Frontier lead'] },
        { name: 'Arena voters & traders', share: 25, desc: 'Vote blind chat quality; trade around 29% odds', tags: ['Market 29%', 'Blind Elo'] }
      ],
      assumptions: [
        { label: 'Polymarket odds', val: '29%', note: 'Open-weights #1 on Arena by mid-2027' },
        { label: 'Closed lead window', val: '4–6 months', note: 'Avg lag before open weights catch up' },
        { label: 'API price drop pace', val: '-50%/year', note: 'Compresses frontier moat' },
        { label: 'Resolution source', val: 'Arena overall #1', note: 'Any week before 2027-06-30' }
      ],
      questions: [
        { type: 'single', text: 'Will an open-weights model top Arena overall by mid-2027?', options: ['Yes (>40% true odds)', 'Close, top 3 only', 'No, gap widens'] },
        { type: 'open', text: 'Which factor swings this most: compute, synthetic data, or taste?' },
        { type: 'scale', text: 'Commercial gap between 95%-good vs #1 rank (1–10)?' }
      ],
      rule: {
        win: 'Compare simulated probability vs 29% Polymarket odds',
        lose: 'If closed labs stay >35 Elo ahead and gap <5pt, mispricing fails'
      },
      rulePresets: [
        { label: 'Measure API share instead', win: 'Track if open-weights exceed 45% of enterprise calls', lose: 'Under 25% stays niche' }
      ]
    }
  },
  'LW-029': {
    zh: {
      audiences: [
        { name: '机构获利了结盘', share: 35, desc: '逼近 $150K 关口执行风控减仓与看涨期权覆盖', tags: ['抛压集中', '季度结算'] },
        { name: 'ETF 持续净流入盘', share: 35, desc: '被动配置资金托底，缓冲短期剧烈抛压', tags: ['买盘承接', '节奏稳'] },
        { name: '期权与盘口做市商', share: 30, desc: '围绕 52% 盘口与 $150K 行权价做 Delta 对冲放大波动', tags: ['当前盘口 52%', '伽马挤压'] }
      ],
      assumptions: [
        { label: '当前 Polymarket 盘口', val: '52%', note: '本季收在 $150K 以上的隐含概率' },
        { label: '目标结算价位', val: '$150,000', note: '以季度末 UTC 23:59 现货收盘计' },
        { label: 'ETF 周均净流入', val: '$800M–$1.5B', note: '决定高位筹码承接厚度' },
        { label: '机构止盈挂单带', val: '$146K–$155K', note: '强阻力与 Gamma 对冲密集区' }
      ],
      questions: [
        { type: 'single', text: 'BTC 触及 $150K 附近，盘口 52% 是偏高还是偏低？', options: ['偏低（真实胜率 >60%）', '合理（48%–56%）', '偏高（真实胜率 <42%）'] },
        { type: 'open', text: '如果出现单周净流出 >$1B，你的判断会怎么改？' },
        { type: 'scale', text: '季度最后两周机构砸盘压价的风险评分（1–10 分）？' }
      ],
      rule: {
        win: '输出本季收盘 >$150K 的聚合概率与 52% 盘口偏差',
        lose: '偏差 <5pt 时视为盘口有效定价，不输出强偏离结论'
      },
      rulePresets: [
        { label: '看结算前最大回撤', win: '测算季度末前跌破 $125K 的尾部风险概率', lose: '回撤概率 >40% 则看空' }
      ]
    },
    en: {
      audiences: [
        { name: 'Profit-taking institutions', share: 35, desc: 'Trim exposure & sell calls into the $150K psychological wall', tags: ['Supply wall', 'Quarter end'] },
        { name: 'Passive ETF inflows', share: 35, desc: 'Steady allocation bids absorb dip selling', tags: ['Demand floor', 'Steady pace'] },
        { name: 'Options & market makers', share: 30, desc: 'Delta-hedge around $150K strikes, amplifying swings', tags: ['Market 52%', 'Gamma zone'] }
      ],
      assumptions: [
        { label: 'Polymarket odds', val: '52%', note: 'Quarter-end close above $150K' },
        { label: 'Target level', val: '$150,000', note: 'Spot UTC 23:59 quarter close' },
        { label: 'Weekly ETF inflow', val: '$800M–$1.5B', note: 'Absorbs overhead supply' },
        { label: 'Supply cluster', val: '$146K–$155K', note: 'Heavy limit sells & call walls' }
      ],
      questions: [
        { type: 'single', text: 'Is 52% market odds for closing >$150K mispriced?', options: ['Too low (>60%)', 'Fair (48%–56%)', 'Too high (<42%)'] },
        { type: 'open', text: 'How does your view flip after a $1B weekly ETF outflow?' },
        { type: 'scale', text: 'Risk of quarter-end institutional pin/dump (1–10)?' }
      ],
      rule: {
        win: 'Report simulated close >$150K probability vs 52% market odds',
        lose: 'Gap <5pt means no strong mispricing signal'
      },
      rulePresets: [
        { label: 'Check tail drawdown', win: 'Estimate odds of dipping below $125K first', lose: 'Tail risk >40% marks bearish' }
      ]
    }
  },
  'NL-BUYHOME': {
    zh: {
      audiences: [
        { name: '刚需自住/稳定派', share: 35, desc: '看重居住确定性与学区，愿用流动性换安稳', tags: ['自住 5 年+', '厌恶搬家'] },
        { name: '租房定投精算派', share: 40, desc: '紧盯租售比与房贷利率，把首付差额投入指数基金', tags: ['看机会成本', '保持灵活'] },
        { name: '银行与二手房中介', share: 25, desc: '掌握按揭成本、交易税费与挂牌议价真实折让', tags: ['摩擦成本 4–6%', '利率周期'] }
      ],
      assumptions: [
        { label: '可用首付现金', val: '100 万元', note: '不含装修与应急备用金' },
        { label: '房贷年化利率', val: '3.0%–3.5%', note: '30 年期等额本息基准' },
        { label: '房价年化涨幅假设', val: '-2% ~ +3%', note: '中性偏保守区间测算' },
        { label: '租售比与定投收益', val: '租 1.8% / 股 6%–8%', note: '比较 5 年净资产差额' }
      ],
      questions: [
        { type: 'single', text: '在当前利率与租售比下，你更倾向哪种方案？', options: ['立刻买房上车', '继续租房 + 定投指数', '再观望 12 个月'] },
        { type: 'open', text: '房价至少跌多少或年涨幅多少，才会让你立刻推翻当前选择？' },
        { type: 'scale', text: '未来 5 年工作城市不变动的确定性（1–10 分）？' }
      ],
      rule: {
        win: '按 5 年期末总净资产差额（扣除利息、税费、租金与交易摩擦）裁决',
        lose: '若首付掏空应急金导致现金流安全垫 <6 个月，判为高风险出局'
      },
      rulePresets: [
        { label: '乐观房价复苏测算', win: '将年化涨幅调至 +4%~+6% 重跑净资产差', lose: '指数定投仍跑赢买房净值' }
      ]
    },
    en: {
      audiences: [
        { name: 'Stability-first buyers', share: 35, desc: 'Value fixed housing & zero move stress over liquidity', tags: ['5y+ stay', 'Peace of mind'] },
        { name: 'Rent + index planners', share: 40, desc: 'Compare rent yield vs mortgage APR; invest down payment', tags: ['Liquidity', 'Compounding'] },
        { name: 'Lenders & agents', share: 25, desc: 'Factor 4–6% closing friction, property tax & maintenance', tags: ['Friction 4–6%', 'Rate cycle'] }
      ],
      assumptions: [
        { label: 'Down payment', val: '$150,000', note: 'Excludes emergency reserve' },
        { label: 'Mortgage APR', val: '5.8%–6.8%', note: '30-year fixed benchmark' },
        { label: 'Home price growth', val: '1%–4%/yr', note: 'Conservative baseline band' },
        { label: 'S&P 500 vs rent', val: '7% vs +3%/yr', note: '5-year net worth delta' }
      ],
      questions: [
        { type: 'single', text: 'At current rates and rent, what do you pick today?', options: ['Buy now', 'Rent + invest S&P 500', 'Wait 12 months'] },
        { type: 'open', text: 'What rate or home-price shift would immediately flip your decision?' },
        { type: 'scale', text: 'Certainty of staying in the same city for 5+ years (1–10)?' }
      ],
      rule: {
        win: 'Compare 5-year net worth after interest, taxes, maintenance & rent',
        lose: 'Cash reserve dipping below 6 months living burn disqualifies buying'
      },
      rulePresets: [
        { label: 'Rate-cut upside', win: 'Test refinancing down to 4.5% APR in year 2', lose: 'Rent + index still wins net worth' }
      ]
    }
  },
  'NL-QUITJOB': {
    zh: {
      audiences: [
        { name: 'SMB 付费企业客户', share: 40, desc: '不管你是否全职，只在意交付速度与能不能省人力', tags: ['客单 $2K+', '决策务实'] },
        { name: '裸辞创业过来人', share: 35, desc: '警惕前 6 个月无稳定现金流带来的心态变形与降价妥协', tags: ['重跑道', '防焦虑'] },
        { name: '大厂在职副业派', share: 25, desc: '用工资兜底试错，但受限于每天仅 2–3 小时碎片时间', tags: ['安全垫高', '推进较慢'] }
      ],
      assumptions: [
        { label: '生活费安全垫', val: '12 个月', note: '裸辞后不含营收的硬性可撑时长' },
        { label: '每月刚性生活开销', val: '$2,500–$3,500', note: '房租、医保与家庭基础支出' },
        { label: '留职副业每周工时', val: '15 小时', note: '不触发主业绩效风险的上限' },
        { label: '首单平均获客周期', val: '4–10 周', note: '0 粉丝冷启动真实均值' }
      ],
      questions: [
        { type: 'single', text: '带着 12 个月生活费，你更看好哪种启动方式？', options: ['立刻裸辞全职冲', '留职做副业跑到首单再辞', '先降薪去小团队学获客'] },
        { type: 'open', text: '收入低于开销几个月时，你会开始被迫接低价垃圾单？' },
        { type: 'scale', text: '你对连续 6 个月零收入的心理承受度（1–10 分）？' }
      ],
      rule: {
        win: '综合 18 个月累计收入、剩余安全垫与破产/返工概率排名',
        lose: '第 9 个月收入 < 月开销 60% 或安全垫跌破 3 个月判为出局'
      },
      rulePresets: [
        { label: '只拼最高年收入', win: '18 个月后月收入突破主业 1.5 倍概率最高者胜', lose: '被迫重新投简历找工作' }
      ]
    },
    en: {
      audiences: [
        { name: 'Paying SMB buyers', share: 40, desc: 'Care about delivery ROI, not whether you quit your day job', tags: ['$2K+ ticket', 'Pragmatic'] },
        { name: 'Former solo founders', share: 35, desc: 'Warn how burning runway fast forces cheap desperate deals', tags: ['Runway focus', 'Burnout guard'] },
        { name: 'Part-time builders', share: 25, desc: 'Salary covers risk, constrained to 15 focused hours/week', tags: ['Safe floor', 'Slower pace'] }
      ],
      assumptions: [
        { label: 'Living runway', val: '12 months', note: 'Cash cushion with zero revenue' },
        { label: 'Monthly burn', val: '$3,000–$4,000', note: 'Rent, health & essentials' },
        { label: 'Part-time cap', val: '15 hrs/wk', note: 'Sustainable alongside job' },
        { label: 'Time to first sale', val: '4–10 weeks', note: 'Cold-start zero-audience norm' }
      ],
      questions: [
        { type: 'single', text: 'With 12 months runway, which launch path wins?', options: ['Quit now & go all-in', 'Build part-time till first revenue', 'Join early startup first'] },
        { type: 'open', text: 'How many zero-revenue months before panic forces low-margin deals?' },
        { type: 'scale', text: 'Tolerance for 6 straight months of $0 income (1–10)?' }
      ],
      rule: {
        win: 'Rank by 18-month cumulative income, remaining runway & bust odds',
        lose: 'MRR <60% of burn by month 9 or runway <3m disqualifies'
      },
      rulePresets: [
        { label: 'Max upside focus', win: 'Highest odds of beating old salary 1.5x by month 18', lose: 'Forced back to job hunting' }
      ]
    }
  }
};

export const BP_SCOPE_EXTRA = {
  'LW-023': {
    zh: {
      plans: [
        { letter: 'A', name: '矩阵号日更短视频', tactic: '每日 3–5 条硬核结论切片，用 3 秒钩子吃公域流量', budget: '$3,000 / 90 天' },
        { letter: 'B', name: '买 20 位 KOL 转发', tactic: '集中采购腰部科技博主背书转发，换取首批种子粉', budget: '$4,500 / 一次性' }
      ]
    },
    en: {
      plans: [
        { letter: 'A', name: 'Daily short-video matrix', tactic: 'Ship 3–5 sharp clip hooks per day for organic feed reach', budget: '$3,000 / 90d' },
        { letter: 'B', name: '20 KOL repost buys', tactic: 'Buy curated niche-tech reposts to seed initial followers', budget: '$4,500 / burst' }
      ]
    }
  },
  'LW-019': {
    zh: {
      plans: [
        { letter: 'A', name: '70% 内容改 $29 付费墙', tactic: '把核心深度分析锁入包月订阅区，直接拉高 ARPU', budget: '预计曝光 -55%' },
        { letter: 'B', name: '免费结论 + $49 模板', tactic: '结论全免费维持转发盘，仅对可复用模板收费', budget: '模板制作 $800' }
      ]
    },
    en: {
      plans: [
        { letter: 'A', name: '70% behind $29 paywall', tactic: 'Gate deep posts behind monthly sub to raise ARPU fast', budget: 'Est. -55% reach' },
        { letter: 'B', name: 'Free verdicts + $49 kit', tactic: 'Keep conclusions free for shares, monetize playbooks', budget: '$800 build cost' }
      ]
    }
  },
  'LW-017': {
    zh: {
      plans: [
        { letter: 'A', name: '纯闭源 API 架构', tactic: '全量依赖单一头部云端 API，研发最轻但有单点停服风险', budget: '基准运维 1.0x' },
        { letter: 'B', name: '预留 15% 开源回退链路', tactic: '多模型路由 + 开源热备，断服时 10 分钟内自动切换', budget: '多花 15% 工时' }
      ],
      levers: [
        { on: true, name: '强制触发主 API 停服 30 天', val: '30 天', desc: '测试无备胎架构下的退款潮与续费率崩塌斜率' },
        { on: false, name: '企业大客户加装 SLA 赔付条款', val: '超 48h 赔 30%', desc: '检验违约金对中小 SaaS 现金垫的击穿速度' },
        { on: false, name: '开源备用模型算力临时涨价', val: '+40%', desc: '模拟全行业抢购备胎 GPU 时的成本挤压' }
      ]
    },
    en: {
      plans: [
        { letter: 'A', name: 'Closed API only', tactic: 'Lean single-vendor stack with zero failover overhead', budget: '1.0x baseline ops' },
        { letter: 'B', name: '15% open-weight fallback', tactic: 'Auto-route failover to open weights within 10 minutes', budget: '+15% eng time' }
      ],
      levers: [
        { on: true, name: 'Force 30-day vendor API outage', val: '30 days', desc: 'Stress-tests refund waves & churn on single-API apps' },
        { on: false, name: 'Enforce strict SLA refund clauses', val: '30% after 48h', desc: 'Measures cash-buffer burn across SaaS vendors' },
        { on: false, name: 'Surge pricing on backup GPUs', val: '+40%', desc: 'Simulates industry-wide failover compute crunch' }
      ]
    }
  },
  'LW-024': {
    zh: {
      levers: [
        { on: false, name: '按每公里征收转岗再培训基金', val: '$0.15/km', desc: '补贴被替代司机转岗，减缓配送池运力拥堵冲击' },
        { on: false, name: '限制 Robotaxi 单季投放增速', val: '≤15%/季', desc: '用时间换缓冲，观察老骑手时薪能否稳在 -11% 内' },
        { on: true, name: '夜间通勤价格补贴延续', val: '6 折起', desc: '加速抢占传统出租车与私家车夜行订单' }
      ]
    },
    en: {
      levers: [
        { on: false, name: 'Per-km driver retraining levy', val: '$0.15/km', desc: 'Funds displaced drivers and cushions delivery wage drop' },
        { on: false, name: 'Cap quarterly fleet expansion', val: '≤15%/qtr', desc: 'Slows rollout to test softening courier impact to -11%' },
        { on: true, name: 'Keep night-ride promo discounts', val: '40% off', desc: 'Accelerates shift away from cabs & second family cars' }
      ]
    }
  },
  'LW-012': {
    zh: {
      levers: [
        { on: true, name: '零售商将关税转嫁至终端售价', val: '70%', desc: '核心日用品涨价传导至家庭季度账单' },
        { on: false, name: '同步推出中产消费退税对冲', val: '$600/户', desc: '测算财政补贴能否抵消前 90 天现金流缺口' },
        { on: false, name: '美联储意外预防性降息 25bp', val: '-25bp', desc: '缓解信用卡与车贷月供压力' }
      ]
    },
    en: {
      levers: [
        { on: true, name: 'Retail tariff pass-through', val: '70%', desc: 'Shifts import duties directly onto checkout prices' },
        { on: false, name: 'Household rebate offset', val: '$600/hh', desc: 'Tests whether fiscal relief absorbs 90-day cash drag' },
        { on: false, name: 'Surprise 25bp Fed cut', val: '-25bp', desc: 'Lowers variable card & auto financing burden' }
      ]
    }
  },
  'LW-027': {
    zh: {
      oddsIdx: 0,
      levers: [
        { on: false, name: '核心 CPI 连续两月反弹越线', val: '>3.2%', desc: '封死 50bp 降息空间，鹰派阵营瞬间占优' },
        { on: true, name: '非农新增骤降且失业率抬升', val: '≥4.6%', desc: '推动市场押注美联储被迫预防性大降息' },
        { on: false, name: '盘口流动性遭遇大额获利了结', val: '-8pt 滑点', desc: '放大短期赔率波动并触发套利买盘' }
      ]
    },
    en: {
      oddsIdx: 0,
      levers: [
        { on: false, name: 'Core CPI rebounds for 2 prints', val: '>3.2%', desc: 'Blocks 50bp cut path and flips consensus hawkish' },
        { on: true, name: 'Payrolls crack & jobless jumps', val: '≥4.6%', desc: 'Forces market pricing toward a preventive big cut' },
        { on: false, name: 'Large liquidity profit-taking', val: '-8pt slip', desc: 'Widens short-term odds gap for arbitrage desks' }
      ]
    }
  },
  'LW-028': {
    zh: {
      oddsIdx: 0,
      levers: [
        { on: true, name: '合成数据与蒸馏效率再翻倍', val: '2x 追赶', desc: '缩短开源追平闭源旗舰的时间窗口至 3 个月' },
        { on: false, name: '前沿闭源算力出口/合规收紧', val: '高门槛', desc: '拉大算力护城河或抑制开源大模型训练规模' },
        { on: false, name: 'Arena 权重偏向长程代码与 Agent', val: '权重 +30%', desc: '放大工程落地体感对排名的拉动作用' }
      ]
    },
    en: {
      oddsIdx: 0,
      levers: [
        { on: true, name: 'Synthetic distillation doubles', val: '2x pace', desc: 'Cuts open-weight lag behind closed frontier to ~3m' },
        { on: false, name: 'Tighter compute / export curbs', val: 'High bar', desc: 'Slows open training clusters relative to incumbents' },
        { on: false, name: 'Arena boosts agentic coding wt', val: '+30% wt', desc: 'Shifts blind votes toward real engineering tasks' }
      ]
    }
  },
  'LW-029': {
    zh: {
      oddsIdx: 0,
      levers: [
        { on: true, name: '机构在 $146K–$155K 挂单止盈', val: '$1.8B 抛压', desc: '压制季度末收盘突破关口，放大高位换手' },
        { on: false, name: 'ETF 单周出现超预期净流出', val: '>$1B/周', desc: '抽干高位买盘承接，触发期权负伽马下跌' },
        { on: false, name: '主权/企业财库突发大额配置', val: '+$2.5B', desc: '一次性扫清阻力挂单并推升盘口胜率' }
      ]
    },
    en: {
      oddsIdx: 0,
      levers: [
        { on: true, name: 'Institutional TP wall $146K–$155K', val: '$1.8B sell', desc: 'Caps breakout attempts into quarter-end expiry' },
        { on: false, name: 'Surprise weekly ETF outflow', val: '>$1B/wk', desc: 'Drains bid depth and triggers negative gamma dip' },
        { on: false, name: 'Sovereign / treasury mega-buy', val: '+$2.5B', desc: 'Clears overhead asks and squeezes odds higher' }
      ]
    }
  },
  'LW-026': {
    zh: {
      factors: [
        { on: true, name: '突破后急跌回撤风险', desc: '高位插针 -20% 时的承受力与会不会割肉' },
        { on: true, name: '踏空主升浪的机会成本', desc: '分批买入可能拉高最终持仓均价' },
        { on: true, name: '资金费率与情绪过热', desc: '杠杆拥挤往往伴随短期剧烈洗盘' },
        { on: false, name: '3 年以上长期持有心态', desc: '忽略短期波动，只看周期大底与大顶' }
      ],
      levers: [
        { on: true, name: '突破后资金费率过热引发插针', val: '-20% 回撤', desc: '测试追高党与定投党在洗盘周的留存分化' },
        { on: false, name: '机构季度再平衡被动减仓', val: '-5% 权重', desc: '制造持续 2–3 周的高位抛压' }
      ]
    },
    en: {
      factors: [
        { on: true, name: 'Post-breakout drawdown risk', desc: 'Whether you survive a -20% flush without selling' },
        { on: true, name: 'Missing the upside wave', desc: 'DCA may raise your average entry cost' },
        { on: true, name: 'Overheated funding & crowd', desc: 'Crowded leverage often triggers sharp resets' },
        { on: false, name: '3+ year holding horizon', desc: 'Focus on cycle highs rather than weekly swings' }
      ],
      levers: [
        { on: true, name: 'Overheated funding flush', val: '-20% dip', desc: 'Tests panic selling across chase vs DCA cohorts' },
        { on: false, name: 'Quarter-end fund rebalance', val: '-5% trim', desc: 'Adds 2–3 weeks of systematic selling' }
      ]
    }
  },
  'LW-021': {
    zh: {
      factors: [
        { on: true, name: '首单回款速度', desc: '90 天内能不能拿到第一笔真金白银' },
        { on: true, name: '0 粉丝冷启动难度', desc: '没有流量底盘时获客阻力有多大' },
        { on: true, name: '被 AI 快速复制的风险', desc: '模板和轻工具容易上线两天就被抄' },
        { on: false, name: '长期复利潜力', desc: '前期慢，但跑顺后边际成本很低' }
      ]
    },
    en: {
      factors: [
        { on: true, name: 'Time to first paid order', desc: 'Odds of earning real revenue within 90 days' },
        { on: true, name: 'Zero-audience cold start', desc: 'How hard acquisition is without followers' },
        { on: true, name: 'Easy AI clone risk', desc: 'Templates & simple tools get copied in 48 hours' },
        { on: false, name: 'Long-term compounding', desc: 'Slow early, low marginal cost once proven' }
      ]
    }
  },
  'LW-015': {
    zh: {
      factors: [
        { on: true, name: '确定性利息节省', desc: '还清 18%–24% 高息债等于稳赚无风险收益' },
        { on: true, name: '3 年净资产增长空间', desc: '标普 500 复利收益与机会成本' },
        { on: true, name: '现金流安全垫', desc: '至少留出 3 个月应急生活费不紧绷' },
        { on: false, name: '身心恢复与转行重启', desc: 'Gap 半年带来的长期职业价值' }
      ]
    },
    en: {
      factors: [
        { on: true, name: 'Guaranteed interest saved', desc: 'Clearing 18%–24% debt locks in risk-free return' },
        { on: true, name: '3-year net worth upside', desc: 'S&P 500 compounding vs opportunity cost' },
        { on: true, name: 'Emergency cash buffer', desc: 'Keep at least 3 months of expenses liquid' },
        { on: false, name: 'Burnout recovery & reset', desc: 'Career upside of taking a 6-month sabbatical' }
      ]
    }
  },
  'LW-025': {
    zh: {
      factors: [
        { on: true, name: '2 年内稳定收入概率', desc: '避免长期空窗消耗积蓄与信心' },
        { on: true, name: '技能通用性与薪资上限', desc: 'AI 全栈作品集带来的跳槽溢价' },
        { on: true, name: '备考 1–2 年的机会成本', desc: '热门岗报录比极高且有落榜风险' },
        { on: false, name: '工作强度与稳定性', desc: '更看重长期确定性和生活节奏' }
      ]
    },
    en: {
      factors: [
        { on: true, name: 'Stable income within 2 yrs', desc: 'Avoid long unemployment gaps draining savings' },
        { on: true, name: 'Skill portability & pay cap', desc: 'Career upside from shipped AI projects' },
        { on: true, name: '1–2 yr exam opportunity cost', desc: 'High competition with risk of not passing' },
        { on: false, name: 'Work-life balance & security', desc: 'Value predictability over rapid salary growth' }
      ]
    }
  },
  'NL-BUYHOME': {
    zh: {
      factors: [
        { on: true, name: '5 年后总净资产差额', desc: '扣掉利息、租金与买卖税费后的净值对比' },
        { on: true, name: '月供对现金流的压力', desc: '不掏空应急金、不影响日常消费质量' },
        { on: true, name: '换城市或换工作的灵活性', desc: '房产变现慢且交易损耗约 4%–6%' },
        { on: false, name: '居住稳定与学区需求', desc: '不想频繁搬家或担心房东涨租' }
      ]
    },
    en: {
      factors: [
        { on: true, name: '5-year net worth delta', desc: 'Net wealth after mortgage interest, taxes & rent' },
        { on: true, name: 'Monthly cash-flow pressure', desc: 'Keep emergency reserves intact' },
        { on: true, name: 'Job & city flexibility', desc: 'Selling a home costs 4%–6% in friction' },
        { on: false, name: 'Housing & school stability', desc: 'Avoid moving stress or sudden rent hikes' }
      ]
    }
  },
  'NL-QUITJOB': {
    zh: {
      factors: [
        { on: true, name: '12 个月存款消耗速度', desc: '零收入期会不会让心态变形' },
        { on: true, name: '拿到首单前的试错成本', desc: '留职有工资兜底，裸辞时间更集中' },
        { on: true, name: '主业精力与副业冲突', desc: '每周 15 小时是否足够交付首单' },
        { on: false, name: '全职冲高收入上限', desc: 'All-in 能更快扩大客户规模' }
      ]
    },
    en: {
      factors: [
        { on: true, name: '12-month savings burn rate', desc: 'How zero revenue affects stress and decisions' },
        { on: true, name: 'Cost of finding first sale', desc: 'Salary covers risk vs full-time focus' },
        { on: true, name: 'Day-job energy conflict', desc: 'Whether 15 hrs/wk is enough to ship' },
        { on: false, name: 'All-in upside ceiling', desc: 'Full-time focus scales client deals faster' }
      ]
    }
  }
};

export const BP_SCOPE_COPY = {
  zh: {
    pill: { personal: '个人决策', org: '项目对比', world: '世界推演' },
    note: {
      personal: '按以下 4 项生成推演，点击即可修改',
      org: '对比多个方案在目标受众里的真实表现',
      world: '调好基础参数与开关变量，直接看连锁结果'
    },
    t: {
      personal: ['基础参数', '人群阵营', '考量因素', '判定标准'],
      org: ['对比方案', '人群阵营', '预算与测试问题', '判定标准'],
      world: ['基础参数', '人群阵营', '政策与变量开关', '判定标准']
    },
    s: {
      personal: ['改数字或填区间', '点击卡片可改详情', '勾选你在意的重点，可补充新因素', '告诉系统按什么算赢、什么情况放弃'],
      org: ['自动同步首页方案，可继续添加', '目标客户与渠道受众', '对齐预算，并设定要测的 2–3 个问题', '按什么指标判胜出，什么时候停投'],
      world: ['关键数字或市场盘口概率', '受影响各方与多空阵营', '打开或关闭干预措施与触发事件', '明确要观察的结果和无效边界']
    },
    winLbl: { personal: '主要看', org: '主要看', world: '主要看' },
    loseLbl: { personal: '放弃线', org: '停投线', world: '无效线' }
  },
  en: {
    pill: { personal: 'Personal', org: 'Project A/B', world: 'World Sim' },
    note: {
      personal: 'Edit any of the 4 blocks before running',
      org: 'Compare plans across your real audience',
      world: 'Tune key numbers and policy switches'
    },
    t: {
      personal: ['Basic numbers', 'Audience groups', 'Key factors', 'How to judge'],
      org: ['Plans to compare', 'Audience groups', 'Budget & poll', 'How to judge'],
      world: ['Basic numbers', 'Audience groups', 'Policy & event switches', 'How to judge']
    },
    s: {
      personal: ['Click any value to edit', 'Click a card to edit', 'Toggle what matters most to you', 'What counts as a win or a stop'],
      org: ['Synced from homepage — add more anytime', 'Target buyers & channel audience', 'Align budget, then set 2–3 poll questions', 'Metric that picks the winner & stop line'],
      world: ['Key ratios or live market odds', 'Affected stakeholders & factions', 'Toggle interventions or trigger events', 'Expected outcome & ignore threshold']
    },
    winLbl: { personal: 'Goal', org: 'Goal', world: 'Outcome' },
    loseLbl: { personal: 'Stop if', org: 'Stop if', world: 'Ignore if' }
  }
};

export const BP_TYPE_LABELS = {
  zh: { single: '单选', open: '追问', scale: '打分' },
  en: { single: 'Choice', open: 'Open Q', scale: 'Scale 1–10' }
};
