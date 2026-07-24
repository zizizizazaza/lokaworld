# Loka 经济模拟调研:标杆报告 + 方法总结 + 管线改进建议

2026-07 · 内部调研文档

**背景**:当前 use-case 报告被反馈"太泛、太宏观、太主观"。本文回答三个问题:①专业的经济模拟报告长什么样(标杆清单);②它们用了什么方法;③Loka 的模拟管线应该补什么。

---

# 第一部分 · 标杆报告清单

## A. 咨询公司 / 研究机构的经济模拟报告(传统方法)

| # | 报告 | 机构 / 模型 | 看什么(值得学的点) | 链接 |
|---|---|---|---|---|
| 1 ★ | The Global Economic Effects of Trump's 2025 Tariffs(2025.6) | PIIE · G-Cubed(DSGE×CGE 混合,5,000+ 方程) | 冲击矩阵(关税增幅按"国家×部门"定量);结果=相对无冲击基线的逐年百分比偏离(2025–35);固定 6 指标面板逐国重复;只深钻最受伤 2 部门(产出/劳动需求/价格);贸易转移二阶表;5 命名情景;风险溢价 75bp 校准到实测美元贬 5% | https://www.piie.com/sites/default/files/2025-06/wp25-13.pdf(dashboard: https://www.piie.com/blogs/realtime-economics/2025/global-trade-war-update) |
| 2 ★ | Paying More and Buying Less: 2025 Tariffs and U.S. Household Spending | 美联储 FEDS · 交易级微观数据 + 情绪调查 | 高/低关税暴露品类对比识别因果;传导率 15–20%、价格 +1–2%、支出 −4%;分收入组;标题即结论的写法范本 | https://www.federalreserve.gov/econres/feds/paying-more-and-buying-less-2025-tariffs-and-us-household-spending.htm |
| 3 ★ | Effects on Employment and Family Income of Increasing the Federal Minimum Wage | CBO · 微观模拟(真实家庭样本 + 弹性分布抽样) | 赢家/输家对账(130 万脱贫 vs 130 万失业同框);不确定性用"三分之二概率区间 0–370 万"表达 | https://www.cbo.gov/publication/55410(2014 版 PDF: https://www.cbo.gov/sites/default/files/cbofiles/attachments/44995-MinimumWage.pdf) |
| 4 ★ | Economic, Social and Environmental Impact of Expo 2020 Dubai | EY · 投入产出 / GVA + FTE job-years | 单锚指标(GVA AED 154.9B)拆三阶段(25.2%/12.7%/62.1%)+ 前三部门;FTE job-year 严格定义;对比 2019 旧预测 +26% 并解释原因;可审计微观计数(87.9% 垃圾分流、717,004 tCO2e) | https://assets.ctfassets.net/r2cfrvo3y08m/61q3Qb9e8tu6aJvHaejh1K/41270e726e945ce8088910e65a7ba107/EY_report_ENG.pdf |
| 5 ★ | The Economic Contribution of UNSW | Deloitte Access Economics · DAE-RIOM 投入产出 | 四域分解每域一锚数($2.8b/$3.4b/$5:$1 ROI/韧性);direct($1.5b)与 indirect($430m)显式拆分;地理拆分(NSW vs 全国);保守口径声明(不含 induced 防重复计算);个体级溢价(年薪 +$32,800、一生 +$1.5M) | https://www.unsw.edu.au/content/dam/pdfs/unsw-adobe-websites/about-us/reports-publications/2022-12-DAE-UNSW-Economic-Contribution-Final-Report.pdf |
| 6 | USMCA 贸易协定经济影响(2019) | USITC · economy-wide CGE | 政府级政策模拟范本;三档收益权重(0.5/0.25/0.0)做敏感性 | https://ustr.gov/sites/default/files/files/agreements/FTA/USMCA/USMCA%20EIR.pdf |
| 7 | 牛津大学经济影响(2021) | Oxford Economics · 投入产出+乘数 | direct/indirect/induced 三层拆解的标准做法 | https://www.ox.ac.uk/sites/files/oxford/Economic%20impact%20of%20the%20University%20of%20Oxford%202021.pdf |
| 8 | FIFA World Cup 2026 社会经济影响 | FIFA-WTO / OpenEconomics · 投入产出 | 分国/分城市拆分;Loka 世界杯 case 数据源 | https://digitalhub.fifa.com/m/152f754a8e1b3727/original/FIFA-World-Cup-2026-Socioeconomic-impact-analysis.pdf |
| 9 | COVID-19 全球宏观影响·七情景(2020) | Brookings(McKibbin) · G-Cubed | 大冲击的多情景组织方式 | https://www.brookings.edu/wp-content/uploads/2020/03/20200302_COVID19.pdf |
| 10 | Brexit 对生产率的长期影响 | OBR · 13 项研究综合 | 中心估计(−4%)+ 同行区间的表达;Loka Brexit case 口径来源 | https://obr.uk/forecasts-in-depth/the-economy-forecast/brexit-analysis/ |
| 11 | bp 经济影响·方法说明 | Oxford Economics | 独立"方法框(Method Box)"的样子 | https://www.bp.com/content/dam/bp/country-sites/en_gb/united-kingdom/home/reports/oemethodology.pdf |

★ = 已逐页拆解,精华收录进第二、三部分。

## B. 竞品 / 同类用 Agent 做的模拟(能读到结果的)

> 注:全市场没有公开的"agent 生成的报告交付物"——下列全部是人写的(EY 案例文章、研究者论文),不是 agent 自己产出的报告。Loka 公开的 use-case 报告页将是市场上唯一的 agent 生成报告标本。

| # | 案例 | 类型(谁写的) | 看什么 | 链接 |
|---|---|---|---|---|
| 1 | Aaru 复现 EY 2025 全球财富报告 | EY 员工写的客户案例文章(非 agent 产出) | Aaru 最硬数据点:原版调研 3,600 投资者×30+ 市场,agent 1 天复现、相关性 90%+;分歧处 agent 更准——继承人留用顾问率问卷自称 82%、模拟 43%,真实接近 43%("说的≠做的") | https://www.ey.com/en_us/insights/wealth-asset-management/how-ai-simulation-accelerates-growth-in-wealth-and-asset-management |
| 2 | EconAgent(ACL 2024) | 研究者论文 | 学术上最像我们:LLM agent 决定工作/消费→失业率/通胀/产出动态,含税收利率政策实验 | 论文 https://arxiv.org/abs/2310.10436 · 代码 https://github.com/tsinghua-fib-lab/ACL24-EconAgent |
| 3 | SimCity | 研究者论文 | 家庭/企业/央行/政府四类 LLM agent 经济模拟结果 | https://openreview.net/pdf?id=HPwxZPrVLa |
| 4 | Synthetic Founders(2025) | 研究者论文 | 30 合成创始人 + 5 投资人 persona 的完整模拟研究工作流 | https://arxiv.org/pdf/2509.02605 |

## C. 一句话定位

- Aaru 证明了"agent 逼近真人 + 用真实结果验证"能卖($1B 估值),但只做民意/受众,不出经济报告;
- Abel 证明了"因果+区间+抗漂移"的专业话术成立,但不公开案例;
- 传统机构(PIIE/CBO/EY/Deloitte)定义了"专业报告"的规格,但慢、贵、不灵活;
- **"用 agent 做出 PIIE 规格的经济影响报告"这个位置目前是空的——这就是 Loka 的机会。**

---

# 第二部分 · 标杆报告的调研方法拆解

传统报告的方法就六套,且每份报告都是几套叠着用:

**1. 结构化模型模拟(发动机)**
CGE 一般均衡(USITC)、DSGE×CGE 混合(PIIE G-Cubed)、投入产出/乘数(EY/Oxford/Deloitte)。模型是发动机,但发动机本身不产生数据。

**2. 微观模拟(CBO 看家本领)**
从真实家庭微观数据(CPS 人口调查)出发,对每个家庭逐一应用政策规则;失业概率从文献弹性分布中蒙特卡洛抽样 → 所以能说"三分之二概率落在 0–370 万"。这是"130 万脱贫 vs 130 万失业"这种分布式结论的来源。

**3. 准实验识别(美联储)**
不建模型,用真实交易数据做对照:高关税暴露品类 vs 低暴露品类,对比价格与支出分化 → 传导率 15–20% 是量出来的,不是模拟出来的。

**4. 问卷/调研**
美联储的关税情绪调查(把"嘴上担心"和"实际消费"挂钩)、EY 的 3,600 名投资者问卷、EY 世博的游客调研 + 学术顾问委员会框架、Deloitte 的雇主满意度调查。注意:问卷从来不是结论主体,只负责两件事——给模型喂行为参数、解释机制。

**5. 行政/市场数据(校准与验证的锚)**
海关税收、税表(IRS Form 990)、国民账户、扫描仪零售数据、债券收益率与汇率(PIIE 拿实测美元贬 5% 反推校准风险溢价 75bp)。

**6. 文献综合(OBR)**
Brexit −4% 是 13 项独立研究的均值;用同行分布当自己的置信区间。

---

# 第三部分 · 经济模拟方法全景(10 种)

**1. 投入产出 / 乘数分析(IO)** — Leontief 表,直接/间接/诱发三层效应。强:部门可加总、透明;弱:线性、无价格与行为反应。代表:EY、Oxford、IMPLAN/REMI。

**2. CGE 可计算一般均衡** — IO 表 + 行为方程 + 价格出清。强:有替代反应、部门一致;弱:均衡假设强、对弹性敏感。代表:USITC、GTAP。

**3. DSGE(及 DSGE×CGE 混合)** — 微观基础 + 跨期优化 + 随机冲击。强:动态路径 + 金融变量(汇率、收益率);弱:结构假设重。代表:各国央行、PIIE G-Cubed。

**4. 宏观计量模型** — 从历史时间序列估计行为方程,不强加均衡。强:贴数据、适合预测。代表:Oxford GEM、E3ME、FRB/US。

**5. 微观模拟** — 真实微观样本 + 逐个体应用政策规则。强:分布效应(谁赢谁输)无可替代;弱:行为响应靠外部弹性。代表:CBO、TAXSIM。

**6. 蒙特卡洛 / 随机模拟** — 关键参数从分布抽样跑 N 次,输出结果分布 → 概率区间。所有严肃模型的不确定性包装层。

**7. 准实验因果识别** — DiD、事件研究、合成控制。不是模拟,而是给模拟喂"真值参数"和做验证锚。代表:美联储关税研究。

**8. Agent-Based Model(ABM / LLM-agent)** — 异质主体 + 局部交互 → 宏观涌现。强:机制表达力最强(传染、级联、临界点);弱:校准与验证是公认软肋。代表:央行金融稳定 ABM;LLM-agent(EconAgent/OASIS/Aaru/Loka)是它的新一代。

**9. 系统动力学** — 存量-流量 + 反馈回路,适合资源/产能/延迟主导的长周期问题。

**10. 引力模型 / VAR 局部投影** — 贸易流量标配;从数据估计脉冲响应,常当"模型外验证"。

**行业惯例:没有人只用一种。**
PIIE = DSGE×CGE + 市场数据校准;CBO = 微观模拟 + 蒙特卡洛 + 文献弹性;EY = IO + 问卷。

**专业 = 四件套:发动机(模型)+ 燃料(真实微观数据)+ 校准(准实验/市场锚点)+ 不确定性包装(蒙特卡洛)。Loka 目前只有发动机。**

---

# 第四部分 · Loka 管线改进建议(按管线阶段)

**A. Agent 画像生成阶段 → 借「微观模拟」**
人口锚定:agent 画像不再自由生成,而是按真实人口分布抽样(年龄×收入×职业×地区,来源:人口普查/CPS/统计年鉴),让 2,000 个 agent 成为目标人群的缩样。这正是 Aaru 的做法;也是"分收入组结论"可信的前提。成本低、收益大。

**B. 世界构建阶段(KG/环境)→ 借「IO 表」**
部门账本约束:环境里挂一张粗粒度投入产出表(10–20 个部门,用公开 IO 表),agent 行为按部门归集,总量过会计一致性检查。治"部门数字乱飘、加总对不上"。

**C. 模拟运行阶段 → 借「DSGE 基线实践」+「蒙特卡洛」**
1. 双跑制:每个 case 跑两遍——无冲击基线 + 有冲击情景,报告只报偏离(现在只跑一遍,说不清"相对于什么")。
2. 多种子跑批:同一情景换随机种子跑 N 次(N=5–10 即可),输出分布 → "三分之二概率区间"从此有来源。
3. 情景树:bull/base/bear 作为三组参数分别跑,而不是事后在报告里手写。

**D. 汇总/出数阶段 → 借「准实验 + 校准」**
1. 弹性对表:从 agent 行为反推关键弹性(价格传导率、就业弹性),与文献/准实验值对表,偏差大则标注或重校准。
2. 校准锚点 ≥1:每个 case 至少一个参数钉到真实观测(PIIE:风险溢价 ↔ 实测美元贬值)。
3. 敏感性开关:选 1 个最关键假设 ±X% 重跑,报告"结果对 X 最敏感"。

**E. 报告生成阶段** — 由报告规范(report-spec)覆盖:冲击定义表、基线声明、六指标宏观面板、部门深钻、分布层、二阶效应表、情景+概率区间、校准/回测、方法框;每个数字带六要素(值+单位+毛/净+时间窗+情景+相对基线)。

**F. 验证层(横跨全管线)→ 借「回测」**
样本外回测协议:选模型知识截止后的真实事件,同管线预测 → 与实际对比 → 误差公开(Benchmark 页已有雏形)。这是打"通用 LLM 记忆≠预测"的唯一硬证据。

**优先级**

- P0:A 人口锚定 + C1 双跑制 — 成本最低,直接治"主观/泛";所有结论立刻有"相对什么基线、代表什么人群"两个支点
- P1:C2 多种子概率区间 + D2 校准锚点 — 报告从"点估计"升级为"区间+锚定",专业感质变
- P2:B 部门账本 + D1 弹性对表 — 工程量较大,但部门数字从此可加总、可对表
- P3:F 回测协议产品化 — 护城河,配合 Benchmark 页持续积累

---

文档整理:2026-07 · 基于 PIIE wp25-13 / Fed FEDS 2026-035 / CBO 55410 / EY Expo 2020 / DAE-UNSW 五份报告逐页拆解,及 CGE/DSGE/ABM/微观模拟方法通识
