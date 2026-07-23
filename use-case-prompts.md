# Use Case Prompts — 政府决策视角版

use case 的选题 prompt,**统一站在"给政府/监管者提供数据"的视角**重写(对标美联储 FEDS、PIIE、CBO、EY 那类为政策制定者服务的研究)。每条给 **英文 prompt + 中文 prompt**,并标注对标的真实标杆。
`i` = 落地页卡片对应的 `USE_CASE_DEMOS` 索引。

**当前落地页展示 9 个**(下方主列表);另有 **3 个已隐藏**(暂不展示,放文末附录,内容保留以备重新启用)。

**怎么用**:每次跑,**只需把某条 case 的英文整段**贴到产品选题输入里(线上 https://world.loka.cash/ 或本地后端 `POST /api/project/run {requirement:"..."}`)。跑完把 `project_id + 分享链接`(或 `/data` JSON)发我,我接线到前端。中文版仅供对齐理解,跑请用英文版。

> **⚠️ 语域/诚实/政府视角已在后端固定,无需手动贴。** 分析师语域、"证据非建议非预测"的定位、术语首次定义、只用真实数据等纪律,已写进后端报告生成的系统提示(`backend/app/services/report_agent.py`,commit `b2540e1`,已上 dev)——不管用户输入什么,后端都自动套。所以**用户只描述要研究什么(即下面的 case prompt),不用再写"请用内行语气"这类话**。下方「后端已固定的口径」仅供你了解后端会自动套什么,不用贴。

---

## 后端已固定的口径(仅供参考,无需手动贴)

> 以下已是后端 `report_agent.py` 的固定系统提示的一部分;这里留存文本,方便对齐"后端到底会自动套什么"。

- **人设**:经济模拟研究团队,为内行政策/经济读者提供决策证据(同行语域,非咨询 deck)。
- **语域**:面向内行,术语首次出现用一句话定义一次;不拆大白话、不用营销/新闻腔。
- **结论**:一律作为带区间和敏感性的**估计值**,不下判决、不作建议、不替读者决定。
- **定位**:一种新的 agent 模拟方法算出的**证据**;明确不是预测(forecast),不是"我们比你更懂"。
- **文献**:说明每条发现与既有文献是一致还是分歧,并引用真实来源。
- **诚实**:所有数字标注情景估计;绝不编造无出处数字;政府公共投入场景把"成本 vs 覆盖(净财政/回本)"作为核心口径。

对应英文(后端系统提示里的表述,便于核对):
> Write for an expert policy and economics audience; treat the reader as a peer. Define each technical term once on first use; no marketing/journalistic phrasing. Report results as estimates with ranges and sensitivities, not verdicts or advice. Position the output as decision-relevant evidence from a new agent-based simulation method — not a forecast, not a claim to out-perform the reader. Note agreement/divergence with the literature and cite it. Label figures as scenario estimates; never fabricate figures; for public-money cases, treat public cost vs coverage (net fiscal / payback) as a core lens.

---

## 政府视角五要素(写任何新 prompt 都先过一遍)

1. **政府关心什么** — 先点名:是**哪个政府/监管者**,关心什么。可能是一个**公共决策**(要不要出资办赛/建项目、定什么政策),也可能是一次**影响评估**(某项政策/建设**发生了**对它意味着什么——有 vs 没有)。研究是为这个视角提供数据。
2. **反事实基线** — 对照"无该政策/无该事件"的反事实,报告的是**相对基线的偏离**,不是绝对水平值。
3. **净新增 vs 位移** — 区分**真正新增**与"本来就会发生的 / 挤走了别处的"(替代、挤出、漏损)。
4. **持久 vs 一次性** — 区分**结构性持久变化**与**一次性脉冲**;明确长期净值。
5. **公共成本、回本与分布** — 凡政府要先掏钱的(办赛/建项目/补贴),先算**投入多少公共资金**,再看**收入能否覆盖**(净财政、覆盖率=收入÷成本、回本期),这必须是核心结论之一;最后谁受益、谁承担成本(按收入组/地区/部门拆)。**影响评估类**(如政策已落地)则重在"有 vs 没有"的净影响与分布。

**外加**:每个数字六要素(值 · 单位 · 毛/净 · 时间窗 · 情景 · 相对基线);口径保守,点明一次性 vs 持久;引用真实来源。

---

## 1. 世界杯 (i:16)
**对标**:FIFA-WTO / OpenEconomics 投入产出研究;美联储式净口径纪律
**政府关心**:主办城市/国家政府,要在开赛数年前决定是否申办、掏多少公共资金(场馆/安保/交通),并向纳税人交代。

**Prompt (EN)**
> Research this for a host-city / national government deciding whether to bid for and publicly fund the FIFA World Cup 2026, and what to promise taxpayers. Against a no-tournament 2026 counterfactual (report deviations, not levels), quantify: (1) **genuinely new tax receipts** to the public purse by host city/county, separating net-new from spending that would have happened anyway; (2) **net economic activity retained** after displacement and substitution (crowd-out of locals and regular tourists, labour pulled from other projects); (3) the **durable vs one-off** effect — the tournament-quarter GDP contribution by host nation AND the long-run effect once the event ends; (4) **jobs, durable vs temporary**; (5) **distribution** — which parts of the host city capture the gain vs who is displaced. Critically, quantify **how much public money the government must commit** (venue capex, security, transport, bid and hosting costs) and **whether the new tax and other public revenue covers it** — report the net fiscal position, the coverage ratio (public revenue ÷ public cost), and any payback period, as a core conclusion. State every figure with value, unit, gross/net, timeframe, scenario, and relative-to-baseline; be conservative and flag one-off pulse vs lasting change. Cite real sources (FIFA-WTO, host-city/county fiscal offices).

**Prompt (中文)**
> 站在一个要决定是否申办并动用公共资金举办 2026 世界杯、且要向纳税人交代的主办城市/国家政府的视角来研究。以"2026 年不办世界杯"为反事实基线(报告相对基线的偏离,不是绝对值),量化:(1)分主办城市/县的**真正新增税收**(公共收入),把净新增与"本来也会发生的支出"分开;(2)扣除位移与替代后**净留存的经济活动**(挤走本地人和常规游客、从其他工程抽走的劳动力);(3)**持久 vs 一次性**效应——分主办国的赛事季度 GDP 贡献,以及赛事结束后的长期效应;(4)**就业,持久 vs 临时**;(5)**分布**——城市里哪些部分拿到收益、谁被挤出。尤其要量化**政府必须投入多少公共资金**(场馆资本开支、安保、交通、申办与举办成本),以及**新增税收等公共收入能否覆盖这笔投入**——把净财政头寸、覆盖率(公共收入÷公共成本)、回本期作为核心结论之一。每个数字标注值、单位、毛/净、时间窗、情景、相对基线;口径保守,点明一次性脉冲 vs 持久变化。引用真实来源(FIFA-WTO、主办城市/县财政口径)。

---

## 2. Swiftonomics / 泰勒·斯威夫特巡演 (i:12)
**对标**:Bloomberg Economics(美国 +$4.3B GDP)、Common Sense Institute、酒店/旅游消费数据
**政府关心**:主办城市政府/旅游局,要不要花公共资源(补贴、警力、交通调度)去争取一站巡演,值不值。

**Prompt (EN)**
> Research this for a host-city government / tourism board deciding whether to compete for and support a Taylor Swift Eras Tour stop (incentives, policing, transit), backtested against observed data. Against a no-concert counterfactual, quantify per host city: (1) **genuinely new visitor spending and tax receipts**, separating net-new from local leisure spending that was merely diverted; (2) hotel occupancy and ADR uplift, and how much is **displaced** from other visitors/events; (3) the **one-off concert-week pulse vs any durable effect** on the quarter's GDP/retail-sales growth; (4) **temporary vs lasting jobs**; (5) **who captures it** (accommodation, F&B, transport vs businesses outside the venue radius). Quantify the **public cost the city commits** (incentives, policing, transit, road closures) and **whether the new tax receipts cover it** (net fiscal position and coverage ratio). Every figure with value, unit, gross/net, timeframe, scenario, relative-to-baseline; conservative, cite real sources (Bloomberg Economics, host-city tourism/fiscal data).

**Prompt (中文)**
> 站在一个要决定是否动用公共资源(补贴、警力、交通调度)去争取并支持一站泰勒·斯威夫特巡演的主办城市政府/旅游局视角研究,并用真实观测数据回测。以"不办这场演出"为反事实,分主办城市量化:(1)**真正新增的游客消费与税收**,把净新增与"只是被转移的本地休闲消费"分开;(2)酒店入住率与房价(ADR)的提升,以及其中多少是从其他游客/活动**位移**来的;(3)**一次性的演出周脉冲 vs 对当季 GDP/零售增长的任何持久效应**;(4)**临时 vs 长期就业**;(5)**谁拿到了**(住宿、餐饮、交通 vs 场馆辐射半径外的商户)。量化**城市投入的公共成本**(补贴、警力、交通、道路封闭),以及**新增税收能否覆盖**(净财政头寸与覆盖率)。每个数字六要素;口径保守,引用真实来源(Bloomberg Economics、主办城市旅游/财政数据)。

---

## 3. 主权 AI · 阿布扎比 $25B (i:7)
**对标**:UAE「AI→非油 GDP 大幅提升 by 2031」、MGX $100B、Stargate GW 级产能
**政府关心**:国家政府,要不要投入 $25B 主权资金搞 AI(数据中心、补贴算力、国家 AI 基金),这笔公共资本回报几何、能否回本、约束在哪。

**Prompt (EN)**
> Research this for a national government deciding whether to commit $25B of sovereign capital to an AI buildout (hyperscale data centers, subsidized compute, a national AI fund). Against a no-program counterfactual, quantify the return on public capital across the buildout phase, the 2031 target year, and the long-run structural effect: (1) **digital-economy share of non-oil GDP** gained; (2) **high-skill jobs** (direct/indirect/induced FTE), separating net-new from displaced/imported talent; (3) **FDI crowded in** vs crowded out; (4) total-factor-productivity uplift, durable vs one-off; (5) the **binding constraint** (talent density and power, not capital) and the **power-grid crowd-out** cost borne by other users. Report whether the public return (tax base, jobs, FDI) **covers the $25B and recurring subsidy** — net fiscal position, coverage ratio, and payback period, as a core conclusion. Every figure with value, unit, gross/net, timeframe, scenario, relative-to-baseline; conservative, cite real sources.

**Prompt (中文)**
> 站在一个要决定是否投入 $25B 主权资金搞 AI 建设(超大规模数据中心、补贴算力、国家 AI 基金)的国家政府视角研究。以"不实施该计划"为反事实,量化这笔公共资本在建设期、2031 目标年、长期结构效应三个窗口上的回报:(1)拉动的**数字经济占非油 GDP 份额**;(2)**高技能岗位**(直接/间接/诱发 FTE),把净新增与被位移的/进口的人才分开;(3)**挤入 vs 挤出的 FDI**;(4)全要素生产率提升,持久 vs 一次性;(5)**约束在哪**(人才密度与电力,而非资本)以及其他用电户承担的**电网挤出**成本。报告公共回报(税基、就业、FDI)**能否覆盖这 $25B 及持续补贴**——净财政头寸、覆盖率、回本期,作为核心结论之一。每个数字六要素;口径保守,引用真实来源。

---

## 4. HK 稳定币 / 数码港 Cyberport (i:6)
**对标**:HKMA Stablecoins Ordinance(2025-08 生效,36 份申请)、Standard Chartered $2T 市场预测
**政府关心**:香港政府正把数码港打造成稳定币/金融科技枢纽(想做数字金融的"硅谷")。政府关心的**不是怎么设计发牌制度,而是这个枢纽建起来能带来什么影响**——多少企业入驻、带来多少收益、吸引多少人才、创造多少岗位、能不能真正形成集群。

**Prompt (EN)**
> Research this for the Hong Kong government, which is building Cyberport into a stablecoin & fintech hub — a would-be regional "Silicon Valley" for digital finance. The question is **not how to design the licensing regime, but what this development actually brings the city**. Against a no-hub / status-quo counterfactual, across the ramp (to 2027), a 3-year view, and the long-run cluster effect, quantify: (1) **how many firms move in and co-locate** (licensed issuers plus the legal / custody / audit ecosystem), net-new vs merely relocated; (2) the **revenue and tax base** the cluster generates for the city; (3) **talent inflow** (fintech / crypto specialists), net-new vs displaced; (4) **jobs created**, durable vs one-off; (5) **HK-settled stablecoin volume and regional market share** captured vs ceded to other hubs; (6) whether it reaches **genuine agglomeration** (a self-sustaining cluster like Silicon Valley) or stays sub-scale — and the binding constraint (HKMA licensing throughput, talent depth). Every figure with value, unit, gross/net, timeframe, scenario, relative-to-baseline; conservative, cite real sources (HKMA, Standard Chartered).

**Prompt (中文)**
> 站在香港政府的视角研究——它正把数码港打造成稳定币与金融科技枢纽,一个想做数字金融"硅谷"的区域中心。问题**不是怎么设计发牌制度,而是这个枢纽建起来到底能给这座城市带来什么影响**。以"没有该枢纽/维持现状"为反事实,在爬坡期(至 2027)、3 年视角、长期集群效应三个窗口量化:(1)**有多少企业会入驻并同址集聚**(持牌发行机构 + 法律/托管/审计生态),净新增 vs 仅仅迁移过来;(2)集群为城市带来的**收益与税基**;(3)**人才流入**(金融科技/加密专才),净新增 vs 被位移;(4)**创造的岗位**,持久 vs 一次性;(5)**香港结算的稳定币交易量与区域市场份额**——抓住多少 vs 让给其他枢纽;(6)它能否达到**真正的集聚效应**(像硅谷那样自我强化的集群)还是长期不成规模——以及约束在哪(HKMA 发牌吞吐、人才厚度)。每个数字六要素;口径保守,引用真实来源(HKMA、渣打)。

---

## 5. 关税 (i:17)
**对标**:美联储 FEDS "Paying More and Buying Less"(传导 15–20%、支出降幅 3–4× 价格、低收入累退)、Tax Foundation
**政府关心**:联邦政府/贸易政策与财政制定者,要不要加/维持关税——谁承担、累退多少、财政收入 vs 福利损失。

**Prompt (EN)**
> Research this for the federal government / trade-and-fiscal policymakers deciding whether to impose or maintain a round of US import tariffs, using the Fed's real-time pass-through methodology. Against a no-tariff counterfactual, quantify: (1) **price pass-through** (%) and the CPI/household price effect; (2) **cost per household** ($/yr) and the household-spending reduction (%), **split by income decile**; (3) **tariff revenue raised** ($) vs the **net welfare loss** (deadweight + reallocation) — i.e. what the public treasury gains vs what households lose; (4) the **regressive incidence** — that low-income households face the highest pass-through and the largest welfare cost as a share of income; (5) any GDP/employment drag, durable vs transitional. Every figure with value, unit, gross/net, timeframe, scenario, relative-to-baseline; conservative, cite real sources (Federal Reserve FEDS, Tax Foundation).

**Prompt (中文)**
> 站在一个要决定是否加征或维持一轮美国进口关税的联邦政府/贸易与财政政策制定者视角研究,采用美联储的实时传导方法。以"不加关税"为反事实,量化:(1)**价格传导率**(%)及 CPI/家庭价格效应;(2)**每户成本**($/年)与家庭支出下降(%),**按收入十分位拆分**;(3)**征得的关税收入**($) vs **净福利损失**(无谓损失+再配置)——即公共财政得到的 vs 家庭损失的;(4)**累退归宿**——低收入家庭面临最高传导、承担占收入份额最大的福利成本;(5)任何 GDP/就业拖累,持久 vs 过渡性。每个数字六要素;口径保守,引用真实来源(美联储 FEDS、Tax Foundation)。

---

## 6. 海湾多元化 $20B (i:0)
**对标**:IMF Article IV + Vision 2030(非油 GDP 占比目标;非油实际 GDP +4.5%)
**政府关心**:海湾国家政府,要不要投入 $20B 搞非油多元化项目——公共项目的回报、能否达标、能否回本、约束在哪。

**Prompt (EN)**
> Research this for a Gulf government deciding whether to commit $20B to a non-oil diversification program, and how to defend it to fiscal authorities. Against a no-program counterfactual, across the 5-year program window, the 2030 target year, and the long-run structural shift, quantify: (1) **non-oil share of GDP** (%) gained vs the Vision-2030 target; (2) **private-sector jobs** (FTE) and the employment multiplier, net-new vs displaced; (3) **FDI** (% of GDP) crowded in; (4) non-oil sector growth by target sector (logistics, manufacturing, tourism), durable vs one-off; (5) net gains after **oil-rent displacement, Dutch-disease drag, and import leakage**, and the **binding constraint** (skilled-labour supply). Report whether the return **covers the $20B public outlay** — net fiscal position, coverage ratio, and payback period, as a core conclusion. Every figure with value, unit, gross/net, timeframe, scenario, relative-to-baseline; conservative, cite real sources (IMF Article IV, Vision 2030).

**Prompt (中文)**
> 站在一个要决定是否投入 $20B 搞非油多元化项目、并要向财政当局辩护的海湾国家政府视角研究。以"不实施该项目"为反事实,在 5 年项目窗、2030 目标年、长期结构转变三个窗口量化:(1)相对 Vision 2030 目标的**非油 GDP 份额**(%)增益;(2)**私营部门就业**(FTE)与就业乘数,净新增 vs 被位移;(3)挤入的 **FDI**(占 GDP %);(4)分目标部门(物流、制造、旅游)的非油增长,持久 vs 一次性;(5)扣除**油租位移、荷兰病拖累、进口漏损**后的净增益,以及**约束**(技能劳动力供给)。报告回报**能否覆盖这 $20B 公共支出**——净财政头寸、覆盖率、回本期,作为核心结论之一。每个数字六要素;口径保守,引用真实来源(IMF Article IV、Vision 2030)。

---

## 7. 世博会 (i:2)
**对标**:EY「Expo 2020 Dubai」方法论(AED154.9B GVA、1,039,000 FTE job-years、三阶段)
**政府关心**:主办城市/国家政府,要不要申办并公共出资办一届世博——遗产回报 vs 公共成本、能否回本、遗产转化的现实性。

**Prompt (EN)**
> Research this for a host-city / national government deciding whether to bid for and publicly fund a year-long world expo, using EY's direct/indirect/induced GVA methodology. Across a ~7-year build-up, the 6-month event, and a 10-year legacy period, quantify: (1) **gross value added** ($, by block) and the **legacy share** of total GVA (typically the majority) — and the **realism of legacy conversion** (do the venues get reused?); (2) visitor volume and **FTE job-years**, durable vs one-off; (3) sector contribution (business services, construction, hospitality); (4) net activity after **displacement** of other spending; (5) **how much public money is committed** to the site and infrastructure, and **whether the GVA-driven tax return covers it** — net fiscal position, coverage ratio, and payback period, as a core conclusion. Every figure with value, unit, gross/net, timeframe, scenario, relative-to-baseline; conservative, cite real sources (EY Expo 2020 Dubai).

**Prompt (中文)**
> 站在一个要决定是否申办并动用公共资金举办一届为期一年世博会的主办城市/国家政府视角研究,采用 EY 的直接/间接/诱发 GVA 方法。在约 7 年建设期、6 个月展期、10 年遗产期三段量化:(1)**增加值**(GVA,分段)与**遗产占总 GVA 份额**(通常占多数)——以及**遗产转化的现实性**(场馆真会被再利用吗?);(2)访客量与 **FTE 岗位·年**,持久 vs 一次性;(3)部门贡献(商务服务、建筑、酒店);(4)扣除对其他支出**位移**后的净活动;(5)对场址与基建**投入多少公共资金**,以及**GVA 带来的税收回报能否覆盖**——净财政头寸、覆盖率、回本期,作为核心结论之一。每个数字六要素;口径保守,引用真实来源(EY Expo 2020 Dubai)。

---

## 8. 十年居留签证 (i:4)
**对标**:UAE Golden Visa(2019 起,人才 / FDI / HNWI 流入)
**政府关心**:政府,要不要推出 10 年技能居留签证——净人才/资本流入 vs 对本地住房、劳动力的成本。

**Prompt (EN)**
> Research this for a government deciding whether to launch a 10-year skilled-residency visa, weighing the inflow it attracts against the cost to residents. Over a 5-year and a long-run demographic horizon, against a no-visa counterfactual, quantify: (1) **net skilled inflow** (per year) and **FDI unlocked** ($, and the step-change once the scheme is credible); (2) **HNWI/high-earner inflow** and new business formation; (3) the **cost borne by residents** — gateway-city housing demand and **rent/price pressure** (%); (4) net contribution after churn and **local-labour/housing displacement**, durable vs one-off; (5) the **binding constraint** (visa-processing throughput). Every figure with value, unit, gross/net, timeframe, scenario, relative-to-baseline; conservative, cite real sources (UAE Golden Visa).

**Prompt (中文)**
> 站在一个要决定是否推出 10 年技能居留签证、并权衡"吸引的流入"与"对本地居民的成本"的政府视角研究。在 5 年与长期人口两个窗口、以"不设该签证"为反事实量化:(1)**净技能流入**(每年)与**撬动的 FDI**($,以及制度可信后的阶跃);(2)**高净值/高收入人群流入**与新企业设立;(3)**居民承担的成本**——门户城市住房需求与**租金/房价压力**(%);(4)扣除流失与**本地劳动力/住房位移**后的净贡献,持久 vs 一次性;(5)**约束**(签证审批吞吐)。每个数字六要素;口径保守,引用真实来源(UAE Golden Visa)。

---

## 9. 汇款 (i:8)
**对标**:World Bank Remittance Prices Worldwide(均值 6.36%,SDG 目标 3% by 2030)、IDB 走廊试点(6%→1.6–2.5%)
**政府关心**:接收国政府,**不是决定要不要开放监管,而是评估"有了这条低成本汇款通道"对它的影响,以及"没有它"的对比**——家庭留存收入、走廊迁移、GDP 连带、普惠缺口。

**Prompt (EN)**
> Research this for a recipient-country government **assessing the impact** of low-cost stablecoin remittance rails that cut a corridor's cost from ~6% toward under 1% — **not whether to permit them, but what having the policy does relative to the counterfactual of not having it**. Over a 3-year adoption horizon and a long-run view, quantify: (1) **household income retained** ($/yr) and the transfer-cost reduction (%); (2) **corridor volume migrated** onto stablecoin rails (% share); (3) the **GDP knock-on**, conditional on local absorption — separating fee savings spent locally from savings re-dollarized offshore; (4) the **unbanked / last-mile exclusion** that caps how much reaches recipients; (5) the trade-off the policy creates for the state (household welfare vs financial-stability / de-dollarization exposure). Every figure with value, unit, gross/net, timeframe, scenario, relative-to-baseline; conservative, cite real sources (World Bank RPW, IDB pilots).

**Prompt (中文)**
> 站在接收国政府的视角研究——**不是决定要不要允许,而是评估"有了这条把汇款成本从约 6% 降到 1% 以下的稳定币通道"对它带来的影响,并与"没有它"的反事实对比**。在 3 年采用窗与长期视角量化:(1)**家庭留存收入**($/年)与转账成本下降(%);(2)**迁移到稳定币通道的走廊交易量**(% 份额);(3)**对 GDP 的连带效应**(取决于本地吸收)——把"在本地花掉的省下费用"与"离岸再美元化的部分"分开;(4)封顶实际到手金额的**无银行账户/最后一公里排斥**;(5)该政策给政府造成的权衡(家庭福利 vs 金融稳定/去美元化敞口)。每个数字六要素;口径保守,引用真实来源(World Bank RPW、IDB 试点)。

---

# 附录 · 已隐藏的 3 个(暂不展示)

> 内容保留,方便日后重新启用;当前落地页不展示。

## H1. AI 数据中心 / 电力 (i:15)
**对标**:Goldman Sachs(2030 电力 +165%、US 31→66GW)、IEA(945 TWh by 2030)
**政府关心**:政府/能源监管者,要不要招引数据中心、怎么规划电网与许可、家庭电价谁来兜。

**Prompt (EN)**
> Research this for a government / energy regulator deciding grid planning, data-center permitting, and who bears the cost of the 2026–2031 AI data-center buildout. Report annually plus a 2030 milestone and a grid long-run view: (1) **power demand** (GW and TWh) and data centers' **share of peak grid demand** (%); (2) **electricity-price pass-through to households** and the distributional burden; (3) grid capacity additions required (GW/yr) and the **crowd-out of other users**; (4) any local jobs/tax base gained, durable vs one-off; (5) the net position for ratepayers and the public. Separate gross data-center demand from net grid impact after crowd-out and price pass-through. Every figure with value, unit, gross/net, timeframe, scenario, relative-to-baseline; conservative, cite real sources (Goldman Sachs, IEA).

**Prompt (中文)**
> 站在一个要决定电网规划、数据中心许可、以及谁承担 2026–2031 AI 数据中心建设成本的政府/能源监管者视角研究。按年度报告,加一个 2030 里程碑和电网长期视角:(1)**电力需求**(GW 与 TWh)及数据中心占**电网峰值需求份额**(%);(2)**向家庭传导的电价**及其分布负担;(3)所需新增电网容量(GW/年)以及对**其他用电户的挤出**;(4)带来的本地就业/税基,持久 vs 一次性;(5)对缴费用户与公众的净头寸。把数据中心的毛需求与扣除挤出、电价传导后的净电网影响分开。每个数字六要素;口径保守,引用真实来源(Goldman Sachs、IEA)。

## H2. GLP-1 / Ozempic (i:14)
**对标**:Goldman Sachs(GDP +0.4% @30M users)、Cornell(食杂 −5.3% within 6mo)、Big Chalk($6.5B)
**政府关心**:政府/公共医疗支付方,要不要把 GLP-1 纳入医保/补贴——公共净财政(医疗省钱 vs 药费)与生产率、外溢。

**Prompt (EN)**
> Research this for a government / public health-payer deciding whether to subsidize or reimburse mass GLP-1 weight-loss-drug adoption, backtested against observed grocery data. Across the 6-month post-adoption shift, a 5-year at-scale view, and the long-run, quantify: (1) the **net public-payer position** — healthcare savings (reduced obesity-related spending) vs the drug cost the state bears; (2) **productivity/GDP uplift** (%), durable vs one-off; (3) **grocery/food-spend change** (%, with income split) and food-system sales decline ($B), separating reallocated spend from disappeared spend; (4) distribution by income and food category (processed vs fresh); (5) who bears the cost vs who benefits. Every figure with value, unit, gross/net, timeframe, scenario, relative-to-baseline; conservative, cite real sources (Goldman Sachs, Cornell).

**Prompt (中文)**
> 站在一个要决定是否补贴/报销大规模 GLP-1 减重药的政府/公共医疗支付方视角研究,并用真实食杂数据回测。在采用后 6 个月、5 年规模化、长期三个窗口量化:(1)**公共支付方净头寸**——医疗省钱(减少肥胖相关支出)vs 政府承担的药费;(2)**生产率/GDP 提升**(%),持久 vs 一次性;(3)**食杂/食品支出变化**(%,含收入拆分)与食品系统销售下降($B),把"被重新配置的支出"与"真正消失的支出"分开;(4)按收入和食品类别(加工品 vs 生鲜)的分布;(5)谁承担成本、谁受益。每个数字六要素;口径保守,引用真实来源(Goldman Sachs、Cornell)。

## H3. Brexit (i:13)
**对标**:OBR(长期生产率 −4%,13 项研究均值;贸易 −15%),对照 NIESR 5–6% / Goldman 8% / NBER 6–8%
**政府关心**:政府,评估既有贸易政策(脱欧 TCA)相对留欧的长期成本,为后续贸易/财政决策提供依据。

**Prompt (EN)**
> Research this for a government assessing the long-run cost of the UK–EU post-Brexit trade regime (TCA) relative to the counterfactual of remaining in the EU, following the OBR methodology, to inform trade and fiscal decisions. Primary horizon is long-run (15y), with the trajectory and near-term fiscal position shown. Quantify: (1) **long-run productivity/GDP** effect (%) vs the remain-in-EU counterfactual; (2) **import and export volumes** (%) and business investment, by sector; (3) the **fiscal impact** (£bn) to the public finances; (4) the mechanism (non-tariff barriers), durable vs transitional; (5) benchmark the central estimate (−4%) against the range from other bodies (NIESR 5–6%, Goldman 8%, NBER 6–8%). Every figure with value, unit, gross/net, timeframe, scenario, relative-to-baseline; conservative, cite real sources (OBR and the benchmark studies).

**Prompt (中文)**
> 站在一个要评估脱欧 TCA 贸易制度相对"留在欧盟"反事实的长期成本、以支撑后续贸易与财政决策的政府视角研究,遵循 OBR 方法。主时间窗为长期(15 年),同时展示轨迹与近期财政状况。量化:(1)相对"留欧"反事实的**长期生产率/GDP**效应(%);(2)**进出口量**(%)与企业投资,按部门;(3)对公共财政的**财政影响**(£bn);(4)机制(非关税壁垒),持久 vs 过渡性;(5)把中心估计(−4%)与其他机构区间(NIESR 5–6%、Goldman 8%、NBER 6–8%)对标。每个数字六要素;口径保守,引用真实来源(OBR 及各标杆研究)。

---

## 参考来源
- FIFA-WTO / OpenEconomics — World Cup 2026 socioeconomic impact;Morgan Stanley — 2026 World Cup
- Bloomberg Economics — Swiftonomics ($4.3B US);Common Sense Institute
- 美联储 FEDS — "Paying More and Buying Less: 2025 Tariffs and U.S. Household Spending";Tax Foundation
- Goldman Sachs — GLP-1 (GDP +0.4%);Cornell — grocery −5.3%
- Goldman Sachs — AI data-center power (+165% by 2030);IEA — 945 TWh by 2030
- OBR — "The effect on productivity of leaving the EU" (−4%);NIESR / NBER 对照
- HKMA — Stablecoins Ordinance / issuer licences;Standard Chartered
- IMF — Saudi Arabia Article IV;Vision 2030
- EY — The economic impact of Expo 2020 Dubai
- UAE — Golden Visa
- World Bank — Remittance Prices Worldwide;IDB — stablecoin remittance pilots

*v3 · 2026-07 · 政府视角(决策 或 影响评估);主列表 9 个 + 已隐藏 3 个附录*
