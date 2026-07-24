# Loka 报告图表词汇表 & 报告输出改造方案

> 目标:让每篇模拟报告都能自带**麦肯锡级别**的专业图表——图表数据结构化、带区间/单位/来源、由后端产出,前端零手工。

---

## 一、报告现在是怎么输出的?(现状梳理)

后端 `backend/app/services/report_agent.py` + `chart_aggregator.py`,三段式:

1. **规划(plan_outline + `PLAN_SYSTEM_PROMPT`)**
   - LLM 产出一个**固定 6 章模板**的大纲:Executive Summary / Situation Assessment / Core Findings / Scenario Analysis / Risk Register / Decision-relevant Implications——**顺序、章节名都写死在 prompt 里**。
   - 每章带 `role`(strategist/analyst/…)和 `expected_charts`(从 **7 个通用图表 ID** 里选 0–3 个)。
   - ⚠️ **标题为什么都像**:模板强制用这 6 个英文基名,prompt 只要求"后面加场景后缀"(如 `Executive Summary: 泰勒演唱会…`),基名不变 → 所有报告标题看起来雷同。

2. **写章节(_generate_section_react + `CHART_PLACEHOLDER_GUIDANCE`)**
   - LLM 逐章写正文,并插入 `[[chart:xxx]]` 占位符(xxx ∈ 那 7 个 ID)。
   - 报告的**具体决策数字**(如"新增地方税 1.8–3.2 亿""bull/base/bear 区间""各板块 9–13 亿")只写进**正文/表格**,从未被结构化保存。

3. **图表数据(chart_aggregator.py)**
   - 那 7 个图(gdp/industry/flow/heatmap/sentiment/actionmix/topvoices)是**对模拟 action 流做确定性聚合**得来的**通用遥测**:
     - `industry` = action 文本里的行业关键词计数;`sentiment` = 按回合的情绪打分;`flow` = 来源国饼图……
   - 它们是"模拟过程的通用指标",**不是报告在讲的那些决策数字**。

### ➜ 症结
> 我们的图看着简陋,是因为 `[[chart:xxx]]` 只能选 7 个**通用遥测图**(行业关键词计数、按回合情绪),**和报告真正的结论数字脱节**。麦肯锡那种"一图对比多个真实指标 + 区间 + 增量箭头"的图,需要**报告自己的数字**作为结构化数据——而现在这些数字被丢在正文里,没进图表管线。

---

## 二、图表词汇表(Chart Vocabulary)

统一信封(每个图表都是一个 exhibit 对象):

```jsonc
{
  "id": "wc-fiscal-gap",                 // 唯一 id
  "type": "comparison_gap",              // ← 取自下表
  "title": "新增地方税不足以覆盖公共成本", // 一句结论(= 图的标题,麦肯锡式)
  "subtitle": "真正新增收据 vs 增量公共主办成本",
  "unit": "USD million",
  "baseline": "vs 无锦标赛 2026 反事实",   // 口径/基线(可选)
  "source": "Loka 多智能体模拟 (496 agents · 10 rounds)",
  "series": [ /* 见各类型 data 形状 */ ],
  "annotations": [ /* 可选:增量、参考线、缺口箭头 */ ]
}
```

**诚实纪律(适用所有图):** 只用模拟算出/推导的数字;不确定就给 `[lo, hi]` 区间;每图必带 `source`;模拟没产出的量 → 不画;柱高可用区间中点,但标签必须显示完整区间,不虚构点值。

### 核心集(优先实现;★ = 已在前端落地)

| type | 用途 | data 形状 | 麦肯锡参照 |
|---|---|---|---|
| `timeseries` ★ | 指标随回合/时间的轨迹,多序列(±面积、终值标注、增量箭头 +76%) | `[{name, points:[{x,y}], area?}]` | Capex 折线 |
| `scenario_range` ★ | Bull/Base/Bear × 多指标,带概率 | `[{name, byScenario:[{scenario,lo,hi,prob}]}]` | 情景对比柱 |
| `range_bars` ★ | 各类别下限–上限浮动柱 | `[{label, lo, hi, primary?}]` | 区间柱 |
| `comparison_gap` ★ | 2–3 条对比柱 + 缺口/差额标注 | `[{label, lo, hi, primary?}]` + `annotations:[{gap}]` | Capex 缺口 +76% |
| `ranked_bars` ★ | 排序横向柱,每柱**双标签**(值 + 次指标%) | `[{label, value, secondary}]` | 双标签柱 |
| `distribution_line` ★ | 单指标随回合分布(±峰谷/均值标注) | `[{x, y}]` + `markers:[max,min,avg]` | 情绪曲线 |
| `grouped_bars` | 多类别 × 多序列簇状柱,每柱标值 | `[{name, byCategory:[{cat,value,label?}]}]` | 职业转移(US vs EU) |
| `waterfall` | 从总量逐项加减到净值 | `[{label, delta, isTotal?}]` | 毛活动→扣除→净留存 |
| `diverging_bars` | 以 0 为中心的正负柱 | `[{label, value}]` | 净财政 −3.7 亿~+2000 万 |

### 扩展集(丰富度储备;按场景启用)

| type | 用途 | 备注 |
|---|---|---|
| `dumbbell` | 每类别两点 + 连线(基线 vs 情景差距) | 比双柱更清爽 |
| `small_multiples` | 同一图按实体重复的小倍数网格 + 汇总 | 跨部门/跨情景;麦肯锡 8 国失业图 |
| `bubble_scatter` | 气泡散点(x,y,尺寸,颜色) | 利益相关方 影响×暴露;麦肯锡地缘散点 |
| `risk_matrix` | 概率 × 影响 网格散点,气泡=风险 | 风险清单专用,决策相关性高 |
| `stacked_bar` | 构成占比(直接/间接) | 节制用 |
| `heatmap` | 地理/矩阵热力 | 仅地理场景 |
| `donut` | 份额(来源/流向) | 节制用,能用柱就别用饼 |
| `flow_sankey` | 资金/需求流向 | 复杂,可选 |

### 章节 → 推荐图表(不再"每章都硬塞 gdp")

| 章节 | 首选 | 备选 |
|---|---|---|
| Executive Summary | `comparison_gap` / `timeseries` | `scenario_range` |
| Situation Assessment | `range_bars`(板块) / `bubble_scatter`(相关方) | `heatmap` |
| Core Findings | `ranked_bars`(双标签) / `waterfall` | `grouped_bars` |
| Scenario Analysis | `scenario_range` | `timeseries` |
| Risk Register | `risk_matrix` | `distribution_line` |
| Decision Implications | `comparison_gap` / `diverging_bars` | `dumbbell` |

---

## 三、Prompt / 输出该怎么改

分两层,**结构不变(6 章骨架是合理的),但让图表数据被结构化产出**。

### 改动 1 — 规划 prompt(`PLAN_SYSTEM_PROMPT`)
1. **修标题雷同**:要求每章标题是**该场景专属的一句结论**,而非"基名 + 后缀"。保留 6 章*类型*作为 `role`/元数据,但可见标题应像麦肯锡图标题那样具体(例:把"Situation Assessment"写成"公共成本主要落在地方,收益却跨层级分散")。
2. **`expected_charts` → `expected_exhibits`**:从新词汇表里选 type(见上),而不是 7 个遥测 ID。

### 改动 2 — 章节 prompt(`CHART_PLACEHOLDER_GUIDANCE`)
把 `[[chart:xxx]]`(只引用通用遥测)升级为**结构化 exhibit 产出**:
- 每个**量化结论**,除了写进正文,**同时吐出一个 exhibit JSON 块**:

  ```
  [[exhibit]]
  { "type": "scenario_range", "title": "…", "unit": "USD million",
    "source": "…", "series": [ … 真实数字 … ] }
  [[/exhibit]]
  ```
- 数字必须来自该 agent 手里的模拟结果/表格;沿用诚实纪律(区间、来源、不编)。
- 通用遥测图(gdp/sentiment 等)保留为**上下文补充**,但**决策图用结构化 exhibit**。

### 改动 3 — 后端装配 + 前端渲染
- 后端解析 `[[exhibit]]…[[/exhibit]]` JSON,挂到该 section,并汇总进报告 JSON 的 `exhibits`(与现有 `analytics` 并存)。
- 前端:**优先渲染后端结构化 exhibit;缺失则回退到现在手填的 analytics**。前端已实现的渲染器:`timeseries / scenario_range / range_bars / comparison_gap / ranked_bars / distribution_line`,其余按词汇表逐步补。

### 收益
- 任何案例生成的报告 **自带专业图表数据**,前端零手工。
- 报告重跑,图表**自动跟随**、且不会因手填旧数而失真。
- 标题不再雷同。

---

## 四、落地顺序(建议)
1. 定稿本词汇表(本文件)。
2. 前端补齐核心集渲染器(grouped_bars / waterfall / diverging_bars / risk_matrix)。
3. 改 `PLAN_SYSTEM_PROMPT`(标题 + expected_exhibits)。
4. 改 `CHART_PLACEHOLDER_GUIDANCE`(结构化 exhibit 产出 + 诚实纪律)。
5. 后端装配 exhibit → 报告 JSON;前端"优先 exhibit,回退 analytics"。
6. 跑 1 篇验证 → 全量。
