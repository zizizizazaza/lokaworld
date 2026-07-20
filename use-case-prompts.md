# Use Case Prompts — 权威口径改写版

12 个 use case 的选题 prompt，每条按四轴框定：**范围分层 / 时间三窗 / 指标栈 / 毛净分离**，并对标一份真实标杆研究。
`i` = 落地页卡片对应的 `USE_CASE_DEMOS` 索引。

**怎么用**：把每条 `Prompt` 里的英文整段贴到产品的选题输入里跑（线上 https://world.loka.cash/ 或本地后端 `POST /api/project/run {requirement:"..."}`）。跑完把 `project_id + 分享链接`（或导出的 `/data` JSON）发给我，我接线到前端。

---

## 1. 世界杯 (i:3)
**对标**：FIFA-WTO / OpenEconomics 投入产出研究（$40.9–80.1B、823K FTE）

**Prompt**
> Model the economic impact of the FIFA World Cup 2026 across the US, Canada & Mexico using an input-output framework. Report at three geographic levels (global, per host nation, per host city) and three horizons: (a) the one-off activity pulse during the tournament window, (b) the contribution to host-nation GDP *growth* in the quarters it lands in (Q2/Q3 2026), (c) the long-run effect. For each give the KPI stack — economic output, GDP value-added, full-time-equivalent employment, labour income, tax revenue — split by sector (tourism, hospitality, aviation, construction, media). Separate gross activity from net impact after displacement/substitution, and state where the net long-run effect approaches zero.

---

## 2. Swiftonomics / 泰勒·斯威夫特 (i:12)✅
**对标**：Bloomberg Economics（美国 +$4.3B GDP）、Common Sense Institute、酒店/旅游消费数据

**Prompt**
> Model the economic impact of a Taylor Swift Eras Tour concert run on its host cities, backtested against observed data. Report per-host-city and national totals across three horizons: the concert-week pulse, the quarter it falls in (contribution to real GDP and retail-sales growth, e.g. ~0.02–0.03%), and the durable/long-run effect. KPIs: tourism receipts, hotel occupancy and ADR, consumer/retail spend, FTE jobs, tax revenue — with the accommodation, F&B, and transport split. Distinguish gross spend from net, accounting for substitution of other local leisure spending and visitor displacement.

---

## 3. 主权 AI · 阿布扎比 $25B (i:7)
**对标**：UAE「AI→40% GDP by 2031」、MGX $100B、Stargate GW 级产能、数字战略 AED24B GDP + 5,000 岗

**Prompt**
> Model the impact of an emirate's $25B sovereign-AI buildout (hyperscale data centers, subsidized compute, a national AI fund) over three horizons: the buildout phase, the 2031 target year, and the long-run structural effect. KPIs: AI data-center capacity (GW), digital-economy share of non-oil GDP, high-skill jobs (direct/indirect/induced FTE), FDI, and total-factor-productivity uplift. Report gross vs net after accounting for power-grid crowd-out and imported-vs-local talent, and flag the binding constraint (talent density and power, not capital).

---

## 4. AI 数据中心 / 电力 (i:10)
**对标**：Goldman Sachs（2030 电力 +165%、US 31→66GW、capex）、IEA（945 TWh by 2030）

**Prompt**
> Model the 2026–2031 global AI data-center buildout. Report annually plus a 2030 milestone and a grid long-run view. KPIs: cumulative capex ($T), power demand (GW and TWh), data centers' share of peak grid demand (%), annual capacity additions (GW/yr), and occupancy. Break out hyperscaler vs colocation, and by region (US vs global). Separate gross demand from net grid impact after accounting for crowd-out of other users and electricity-price pass-through to households.

---

## 5. HK 稳定币 / Cyberport (i:6)
**对标**：HKMA Stablecoins Ordinance（2025-08 生效，36 份申请）、Standard Chartered $2T 市场预测

**Prompt**
> Model the impact of Hong Kong's Stablecoins Ordinance with Cyberport as anchor hub over three horizons: the licensing ramp (to 2027), a 3-year view, and the long-run cluster effect. KPIs: number of licensed issuers, HK-settled stablecoin transaction volume and regional market share (%), stablecoin-adjacent fintech FTE jobs in the cluster, co-located ecosystem firms (legal/custody/audit), and cross-border payment cost. Distinguish gross ecosystem growth from net, accounting for consolidation around anchors and compliance-cost crowd-out of smaller fintechs; flag HKMA licensing throughput as the binding constraint.

---

## 6. 关税 (i:9)
**对标**：美联储 FEDS "Paying More and Buying Less"、Tax Foundation（$1,000 / $700 每户）

**Prompt**
> Model who bears a new round of US import tariffs, using the Fed's real-time pass-through methodology. Report across horizons: the ~7-month pass-through lag, a 1–2 year view, and the long-run. KPIs: price pass-through (%), CPI effect (pp), cost per household ($/yr), household-spending reduction (%), tariff revenue raised ($), and GDP/employment drag — with a distribution split by income decile. Separate gross revenue raised from net welfare loss (deadweight + reallocation), and show that low-income households face the highest pass-through and largest welfare cost as a share of income.

---

## 7. GLP-1 / Ozempic (i:1) ✅
**对标**：Goldman Sachs（GDP +0.4% @30M users）、Cornell（食杂 −5.3% within 6mo）、Big Chalk（$6.5B）

**Prompt**
> Model the economic impact of mass GLP-1 weight-loss-drug adoption, backtested against observed grocery data. Report across horizons: the 6-month post-adoption spend shift, a 5-year at-scale view, and the long-run productivity effect. KPIs: grocery/food-spend change (%, with income split), calorie reduction (%), food-system sales decline ($B), and GDP uplift (%) decomposed into productivity gains and healthcare savings. Break out by food category (processed snacks vs fresh). Distinguish gross spending decline from net, since spend reallocates rather than disappears, and net healthcare savings against drug cost.

---

## 8. Brexit (i:11)✅
**对标**：OBR（长期生产率 −4%，13 项研究均值；贸易 −15%），对照 NIESR 5–6% / Goldman 8% / NBER 6–8%

**Prompt**
> Model the long-run effect of the UK–EU post-Brexit trade regime (TCA) relative to the counterfactual of remaining in the EU, following the OBR methodology. Primary horizon is long-run (15y), with the trajectory and near-term fiscal position shown. KPIs: long-run productivity/GDP (%), import and export volumes (%), business investment, and the fiscal impact (£bn), split by sector. Identify non-tariff barriers as the mechanism, and benchmark the central estimate (−4%) against the range from other bodies (NIESR 5–6%, Goldman 8%, NBER 6–8%).

---

## 9. 海湾多元化 $20B (i:0)
**对标**：IMF Article IV + Vision 2030（非油 GDP 占比目标 65% by 2030；非油实际 GDP +4.5%）

**Prompt**
> Model a Gulf economy's $20B non-oil diversification program over three horizons: the 5-year program window, the 2030 target year, and the long-run structural shift. KPIs: non-oil share of GDP (%), private-sector FTE jobs, employment multiplier, FDI (% of GDP, vs target), and non-oil sector growth — split by target sector (logistics, manufacturing, tourism). Separate gross gains from net after accounting for oil-rent displacement, Dutch-disease real-exchange drag, and import leakage; flag skilled-labour supply as the binding constraint.

---

## 10. 世博会 (i:2)
**对标**：EY「Expo 2020 Dubai」方法论（AED154.9B GVA、24.1M 访问、1,039,000 FTE job-years、三阶段）

**Prompt**
> Model the economic impact of hosting a year-long world expo using EY's direct/indirect/induced GVA methodology, across three blocks: a ~7-year build-up, the 6-month event, and a 10-year legacy period. KPIs: gross value added ($, by block), visitor volume, FTE job-years, and sector contribution (business services, construction, hospitality). Report legacy as a distinct share of total GVA (typically the majority), and distinguish gross activity from net after displacement and the realism of legacy conversion.

---

## 11. 十年居留签证 (i:4)
**对标**：UAE Golden Visa（2019 起，人才 / FDI / HNWI 流入）

**Prompt**
> Model a 10-year skilled-residency visa over a 5-year and a long-run demographic horizon. KPIs: net skilled inflow (per year), FDI unlocked ($, and the step-change once credible), HNWI/high-earner inflow, gateway-city housing demand and price pressure (%), and new business formation. Break out by talent category and sector. Distinguish gross inflow from net contribution after churn and local-labour/housing displacement, and flag visa-processing throughput as the real throttle.

---

## 12. 汇款 (i:8)
**对标**：World Bank Remittance Prices Worldwide（均值 6.36%，SDG 目标 3% by 2030）、IDB 走廊试点（6%→1.6–2.5%）

**Prompt**
> Model the impact of stablecoin rails cutting a remittance corridor's cost from ~6% toward under 1%, over a 3-year adoption horizon and a long-run view. KPIs: transfer cost (%), household income retained ($/yr), corridor volume migrated onto stablecoin rails (% share), and the GDP knock-on — conditional on local absorption. Distinguish gross fee savings from net GDP lift (spent locally vs re-dollarized offshore), and quantify the unbanked/last-mile exclusion that caps how much reaches recipients.

---

## 四轴口径清单（写任何新 prompt 都先过一遍）

1. **范围分层** — 别给一个总数：全球 → 分国 → 分城市/主体。
2. **时间三窗** — 一次性脉冲 / 落在哪个季度的增长贡献 / 长期效应（明确写是哪个）。
3. **指标栈** — 投入产出六件套：经济产出 · GDP 增加值 · FTE 就业 · 劳动收入 · 税收 · 社会收益（+ 行业拆分）。
4. **毛净分离** — gross 活动额 vs net（扣替代/挤出/漏损），点明长期净值。

## 参考来源
- FIFA-WTO / OpenEconomics — World Cup 2026 socioeconomic impact
- Morgan Stanley — 2026 World Cup economic impact
- Bloomberg Economics — Swiftonomics ($4.3B US)
- US Federal Reserve — "Paying More and Buying Less: 2025 Tariffs and U.S. Household Spending"；Tax Foundation
- Goldman Sachs — GLP-1 (GDP +0.4%)；Cornell — grocery −5.3%
- OBR — "The effect on productivity of leaving the EU" (−4%)
- Goldman Sachs — AI data-center power (+165% by 2030)；IEA — 945 TWh by 2030
- HKMA — Stablecoins Ordinance / issuer licences
- IMF — Saudi Arabia 2025 Article IV；Vision 2030
- EY — The economic impact of Expo 2020 Dubai
- World Bank — Remittance Prices Worldwide；IDB — stablecoin remittance pilots
