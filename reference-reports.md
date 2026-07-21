# 参考报告清单 — 经济模拟报告标杆

> 配套 [report-spec.md](report-spec.md) 使用。两类:①咨询公司/研究机构用传统方法(模型+调研+问卷)做的经济模拟报告;②竞品/同类用 AI Agent 做的模拟报告。
> ★ = 已逐页拆解,精华收录进 report-spec.md。

---

## 一、咨询公司 / 研究机构的经济模拟报告(传统方法)

| # | 报告 | 机构 / 模型 | 看什么 | 链接 |
|---|---|---|---|---|
| 1 ★ | **The Global Economic Effects of Trump's 2025 Tariffs**(2025.6) | PIIE · G-Cubed(DSGE×CGE 混合) | 冲击矩阵(国×部门关税增幅)、逐年基线偏离、固定 6 指标面板×每国、最受伤 2 部门深钻、贸易转移二阶表、5 命名情景、真实市场校准(75bp↔美元贬 5%) | [PDF](https://www.piie.com/sites/default/files/2025-06/wp25-13.pdf) · [结果 dashboard](https://www.piie.com/blogs/realtime-economics/2025/global-trade-war-update) |
| 2 ★ | **Paying More and Buying Less: 2025 Tariffs and U.S. Household Spending**(2026) | 美联储 FEDS · 交易级微观数据 | 高/低关税暴露品类对比识别因果;传导 15–20%、价格 +1–2%、支出 −4%;分收入组;机制用调查证据;标题=结论式写法的范本 | [报告页](https://www.federalreserve.gov/econres/feds/paying-more-and-buying-less-2025-tariffs-and-us-household-spending.htm) |
| 3 ★ | **The Effects on Employment and Family Income of Increasing the Federal Minimum Wage**($15) | CBO · 微观模拟(弹性分布抽样) | 赢家/输家对账(130 万脱贫 vs 130 万失业);不确定性用"三分之二概率区间 0–370 万";分家庭收入组 | [报告页](https://www.cbo.gov/publication/55410) · [2014 版 PDF](https://www.cbo.gov/sites/default/files/cbofiles/attachments/44995-MinimumWage.pdf) |
| 4 ★ | **Economic, Social and Environmental Impact of Expo 2020 Dubai**(2023) | EY · GVA + FTE job-years | 单锚指标(GVA AED 154.9B)×三阶段(25.2%/12.7%/62.1%)×前三部门;FTE job-year 严格定义;对比 2019 旧预测 +26% 并解释原因;可审计微观计数(87.9% 垃圾分流、717,004 tCO2e) | [PDF](https://assets.ctfassets.net/r2cfrvo3y08m/61q3Qb9e8tu6aJvHaejh1K/41270e726e945ce8088910e65a7ba107/EY_report_ENG.pdf) |
| 5 ★ | **The Economic Contribution of UNSW**(2022) | Deloitte Access Economics · DAE-RIOM 投入产出 | 四域分解每域一锚数($2.8b/$3.4b/$5:$1 ROI/韧性);direct($1.5b)/indirect($430m)显式拆分;地理拆分(NSW vs 全国);保守口径声明(不含 induced 防重复计算);个体级溢价(+$32,800/年、一生 +$1.5M) | [PDF](https://www.unsw.edu.au/content/dam/pdfs/unsw-adobe-websites/about-us/reports-publications/2022-12-DAE-UNSW-Economic-Contribution-Final-Report.pdf) |
| 6 | **USMCA 贸易协定经济影响**(2019) | USITC · economy-wide CGE | 政府级政策模拟范本;三档收益权重(0.5/0.25/0.0)做敏感性 | [PDF](https://ustr.gov/sites/default/files/files/agreements/FTA/USMCA/USMCA%20EIR.pdf) |
| 7 | **牛津大学经济影响**(2021) | Oxford Economics · 投入产出+乘数 | direct/indirect/induced 三层拆解的标准做法 | [PDF](https://www.ox.ac.uk/sites/files/oxford/Economic%20impact%20of%20the%20University%20of%20Oxford%202021.pdf) |
| 8 | **FIFA World Cup 2026 社会经济影响** | FIFA-WTO / OpenEconomics · 投入产出 | 我们世界杯 case 的数据源;分国/分城市拆分 | [PDF](https://digitalhub.fifa.com/m/152f754a8e1b3727/original/FIFA-World-Cup-2026-Socioeconomic-impact-analysis.pdf) |
| 9 | **COVID-19 全球宏观影响·七情景**(2020) | Brookings(McKibbin) · G-Cubed | 大冲击的多情景组织方式 | [PDF](https://www.brookings.edu/wp-content/uploads/2020/03/20200302_COVID19.pdf) |
| 10 | **Brexit 对生产率的长期影响** | OBR · 13 项研究综合 | 中心估计(−4%)+ 同行区间的表达方式;我们 Brexit case 的口径来源 | [分析页](https://obr.uk/forecasts-in-depth/the-economy-forecast/brexit-analysis/) |
| 11 | **bp 经济影响·方法说明** | Oxford Economics | 独立"方法框(Method Box)"长什么样 | [PDF](https://www.bp.com/content/dam/bp/country-sites/en_gb/united-kingdom/home/reports/oemethodology.pdf) |

## 二、竞品 / 同类用 Agent 做的模拟报告

> ⚠️ **关键事实(两层)**:
> ① 全市场**没有任何一份公开的"agent 生成的报告交付物"**——Aaru 的产出只私下交付客户(连 Heartland 的完整 PDF 都不放出),Abel 的 portfolio 反爬,学术界只发论文。
> ② 下面这些链接**全部是"人写的"**:要么是人写的关于 agent 模拟的案例文章(EY),要么是人写的描述 agent 系统的论文(EconAgent 等)。**没有一篇是 agent 自己生成的报告。**
> 换句话说:Loka 公开的 use-case 报告页,将是市场上**唯一公开的 agent 生成报告标本**——也因此它会被拿去和第一模块那些 PIIE 级的人写报告直接比,这就是 report-spec.md 存在的原因。

**能读到模拟结果的(注意:文章/论文本身是人写的):**

| # | 案例 | 类型(谁写的) | 看什么 | 链接 |
|---|---|---|---|---|
| 1 | **Aaru 复现 EY 2025 全球财富报告** | **EY 员工写的**客户案例文章(作者 Siniša Babucić 等,EY 财富条线)——不是 Aaru agent 的产出 | Aaru 最硬的 use case 数据点:原版调研 3,600 名投资者×30+ 市场,agent 1 天复现、相关性 90%+;分歧处 agent 更准——继承人留用顾问率,问卷自称 82%,模拟 43%,真实行为接近 43%("嘴上说的≠实际做的") | [EY 文章](https://www.ey.com/en_us/insights/wealth-asset-management/how-ai-simulation-accelerates-growth-in-wealth-and-asset-management) |
| 2 | **EconAgent**(ACL 2024) | **研究者写的论文**,描述其 agent 系统+实验——非系统产出 | agent 决定工作/消费→失业率/通胀/产出动态的实验结果图表;看"agent 宏观模拟的结果长什么样" | [论文](https://arxiv.org/abs/2310.10436) · [代码](https://github.com/tsinghua-fib-lab/ACL24-EconAgent) |
| 3 | **SimCity** | 研究者写的论文 | 家庭/企业/央行/政府四类 LLM agent 的经济模拟结果呈现 | [PDF](https://openreview.net/pdf?id=HPwxZPrVLa) |
| 4 | **Synthetic Founders**(2025) | 研究者写的论文 | 30 个合成创始人 persona + 5 个投资人 persona 的完整模拟研究工作流 | [arXiv](https://arxiv.org/pdf/2509.02605) |

**只有新闻/摘要页的(报告本体不公开):**

| # | 案例 | 类型 | 看什么 | 链接 |
|---|---|---|---|---|
| 5 | Taking the Pulse on AI(Heartland × Aaru,20 州×2,000 合成受访者,两期) | 栏目摘要页(**无完整 PDF**) | 结论式数字怎么对外传播(兴趣 34.4%→68.9%);注意它不公开方法与完整报告 | [摘要页](https://heartlandforward.org/pulse/taking-the-pulse-on-ai/) |
| 6 | Aaru 纽约初选预测(误差 371 票) | 新闻报道 | agent 预测被真实结果验证;注意 2024 总统大选它也押错(诚实参照) | [Semafor](https://www.semafor.com/article/11/04/2024/an-ai-polling-startup-polls-bots-predicts-harris-will-win) · [复盘](https://getcoai.com/news/this-startup-uses-ai-agents-to-predict-election-outcomes-better-than-humans/) |
| 7 | Abel(abel.ai)use-case portfolio | 产品页(反爬 403) | "因果传导+区间/概率"的定位话术;案例不公开 | [官网](https://abel.ai/) · [研究页](https://www.abel.ai/research/causal-driven-world-model) |

**背景/框架类(非 use case):**

| # | 资料 | 类型 | 链接 |
|---|---|---|---|
| 8 | OASIS(百万 agent 社交模拟;**我们引擎的血统**) | 框架论文 | [论文](https://arxiv.org/html/2411.11581v4) · [GitHub](https://github.com/camel-ai/oasis) |
| 9 | EconSimulacra(LLM agent 社会经济数字孪生) | 平台论文 | [arXiv](https://arxiv.org/pdf/2606.26883) |
| 10 | 生成式 AI 在经济模拟中的应用(日本央行研究室) | 央行评估 | [页面](https://www.boj.or.jp/en/research/wps_rev/lab/lab25e01.htm) |

## 三、关键背景论据

| 文献 | 结论 | 链接 |
|---|---|---|
| **The Memorization Problem: Can We Trust LLMs' Economic Forecasts?** | 通用 LLM 对训练数据覆盖期的"预测"不可信(记忆≠预测;prompt 限制无效,假截止线两侧准确率同为 97.6%)。唯一出路:只在知识截止之后做真实样本外评估 → **回测是我们对通用 LLM 的护城河** | [arXiv](https://arxiv.org/html/2504.14765) |
| ABM 校准/验证方法综述 | agent-based 模型被诟病的正是校准/验证薄弱;贝叶斯校准 + 微观数据直接校准是最严格路径 | [Springer](https://link.springer.com/article/10.1007/s10614-021-10191-w) |

## 四、一句话定位

- **Aaru** 证明了"agent 逼近真人 + 用真实结果验证"能卖($1B 估值),但只做民意/受众,不出经济报告;
- **Abel** 证明了"因果+区间+抗漂移"的专业话术成立,但不公开案例;
- **传统机构**(PIIE/CBO/EY/Deloitte)定义了"专业报告"的规格,但慢、贵、不灵活;
- **"用 agent 做出 PIIE 规格的经济影响报告"这个位置目前是空的 —— 这就是 Loka 的机会。**

*2026-07 整理 · 配套 report-spec.md*
