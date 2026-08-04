# 首页 Use Case 案例制作流程

**最后更新**: 2026-08-04
**相关文件**:
- 报告正文(自动生成): [src/data/reports/](../src/data/reports/)
- 卡片标题/副标题/OUTPUT: [src/screens/landing.js](../src/screens/landing.js)
- 策展字段(Finding / KPI / 结论): [src/data/use_case_demos.js](../src/data/use_case_demos.js)
- 重建脚本: [scripts/rebuild_case.py](../scripts/rebuild_case.py)
- 核对脚本: [scripts/check_case_figures.mjs](../scripts/check_case_figures.mjs)
- 报告纪律(后端): [backend/app/services/report_agent.py](../backend/app/services/report_agent.py)

---

## 一句话概括

**一个案例 = 一次真实 run 的报告(自动生成)+ 一层手工策展文案(5 个面)。**
报告正文从生产 API 拉,策展文案手写。两边数字必须一致 —— 这是最容易出错的地方。

---

## Step 1 · 写 scenario

命题质量决定报告质量。领导反馈过"太泛太宽",下面每条都是针对那个问题。

### 硬性要求

| 要求 | 反例 → 正例 |
|---|---|
| **开头写世界和角色,不写指令** | "评估某政策的影响" → "Vancouver has hosted its seven matches… 各方正在决定什么" |
| **主体必须具名** | "某个主办城市" → "the City of Vancouver" |
| **点名决策席位** | 无 → "What the City of Vancouver Finance Department needs to know" |
| **给可判定阈值** | "影响有多大" → "36 个月内市级税收能否覆盖 CAD 320–338M" |
| **或反解阈值** | 猜一个补贴金额 → "这些税收最多能还得起多大一笔补贴" |
| **明令禁止混算** | "经济影响" → "gate revenue / 到达市府的税 / 联邦收入,三个池子分开报" |
| **拆分净增与转移** | "访客支出" → "只有境外访客净新增,本地居民是转移" |
| **已发生的事锚定实测** | 纯推演 → "世博已闭幕,对齐已公布客流并说明模型偏差" |
| **要求给概率** | "可能达成" → "达成 Vision 2030 目标的概率,并点名决定性变量" |

> **为什么开头要写世界而不是指令**:以"评估/分析某敏感议题"开头容易触发模型拒答。先把世界和各方的决策处境铺开,再问需要知道什么,通过率显著更高。

### 模板

```
<主体> <已发生/将发生的事实,含具体金额和时间>。<角色 A> 正在决定 <什么>;
<角色 B> 正在决定 <什么>;<角色 C> 承担 <什么后果>。Model how that plays out
over <时长>, against a <反事实基线的白话描述>。

What the <具名机构> needs to know: <可判定的阈值问题>,and the probability
that <二元结果> —— with the decisive driver named.

<禁止混算的池子清单>。<净增 vs 转移的拆分要求>。<已发生的事:锚定实测数据
并说明模型偏差>。
```

### 运行配置

**500 agents / 10 rounds / 对应时长 / 80% confidence / Triple scenario /
IO + CGE + Monte-Carlo / organization 视角 / 具名席位 / focus areas**

---

## Step 2 · 跑 run,拿 share 链接

在 <https://world.loka.inc> 跑完后分享,链接形如:

```
https://world.loka.inc/?share=<TOKEN>#studio?project=<PROJ_ID>
```

---

## Step 3 · 拉 payload

```bash
curl -s "https://world.loka.inc/api/project/<PROJ_ID>/data?share=<TOKEN>" -o payload.json
```

---

## Step 4 · 重建报告模块

```bash
python scripts/rebuild_case.py payload.json src/data/reports/<模块名>.js
```

脚本做三件事,每件都有原因:

| 行为 | 原因 |
|---|---|
| **保留** 旧模块的 `kg` | 线上 `graphData` 是 500+ 节点的 agent 图;页面要的是小的类型级图(运行时用 `densifyKG` 加密到 720) |
| **丢弃** `analytics` | 页面的 `analytics` 和 API 的**是两个不同的东西**:页面版含 `scenarios`/`sectors`/`fiscal` 等 API 从不输出的键,共有的 `sentiment` 形状也不同(API 是 `{timeline:[…]}`,页面要数组)。直接换会 `TypeError` 白屏 |
| **新增** `composition` | 从 run 自己的 agent 图谱推导(群组节点标签 + `群组·角色` 命名),供构成面板使用 |

> `rebuild_case.py` 生成的文件头有 `AUTO-GENERATED` 标注,**不要手改** —— 下次重建会覆盖。

> **注意**:后端本来有 `agentCategories` 字段就是给构成面板用的,但当前管线下一直是空的(`build_agent_categories()` 读 `02_entities.json`,而 `entity_extraction` 已不再输出该文件,代码注释称之为 "lite path")。所以改从图谱推导。

---

## Step 5 · 手工改策展文案(5 个面)

**这是最容易漏的一步。** 数字散布在 5 个不同位置,漏一个页面就会自相矛盾。

### 面 1 — 卡片 · `src/screens/landing.js` 的 `USE_CASES`

| 字段 | 约定 |
|---|---|
| `title` | **提问式**:`If <主体> <动作+金额>, <可判定问题>?` 不下结论 |
| `scenario` | 副标题。以 `For the <具名机构> —` 开头,说明测什么。**不要承诺报告里没有的内容** |
| `output` | 3 个关键数字,`·` 分隔 |
| `hidden: true` | 首页不显示(数据保留,随时可放回) |

### 面 2 — 主体字段 · `src/data/use_case_demos.js` 对应条目

| 字段 | 约定 |
|---|---|
| `heroFinding` | **第一句直接回答标题的问题**(`No — and not close.` / `Up to SGD 47–58M —`),再展开证据。结尾统一 `Figures are scenario estimates, not forecasts.` |
| `run` | `{ agents, rounds }` —— 必须用 payload 的 **`profileCount`**(实际实例化数),不是 `config.agent_count`(请求值)。两者会差几个(500→501、480→481、500→505) |
| `params.agentCount` | 同步 |
| `methodHeadline` / `methodNarrative` | 里面的 agent 数也要同步 |
| `outcome.metric` / `axisLabel` | 图表标题和轴标签 |
| `outcome.unit` | `pct` / `usdM` / `cadM` / `sgdM` / `hkdM` / `aedM` / `jpyB` / `k` |
| `outcome.estimates` | 图表条形。**选两个可对比的同单位量**,别混单位 |
| `outcome.kpis` | 3 个,每个带 `foot`(net · 时长 · vs 基线) |
| `outcome.conclusion` / `headline` / `exhibitNote` / `exhibitSource` | |
| `outcome.findings` | 3 条,`{ n, title, body }` |
| `outcome.details` | 3–4 条要点 |
| `outcome.distribution` | `winners` / `losers` |
| `hero` | 3 个大数字 |
| `chat` | 问答里的数字也要改 |

### 面 3 — 报告首章 KPI band · 同文件的 `CASE_KPIS`

底部独立的一张表,键是案例 id,结构是 `{ v, l, s }`(**不是** `outcome.kpis` 的 `{ value, label, sub }`)。
渲染时才挂到 `#ch-report[data-kpi]`,由 [case-magic.js](../src/screens/case-magic.js) 的 `initReportArchive` 注入。

> 这一层曾被漏掉两轮 —— 它不在案例条目内部,而且键名不同,常规搜索找不到。

### 面 4 — 报告内嵌手工图表 · 同文件的 `CASE_DATAVIZ`

手工写的 matrix / timeline / line / bar / pie。靠 `anchor` 字符串挂到报告正文的**具体句子**上。

> **换报告后大部分锚点会失效**(正文那句话不存在了),图表**静默不渲染**(不留空框)。
> 当前决定:失效就失效,不维护。报告本身自带 6–13 个真实数据表,信息密度够。
> 若要根治,应改为从 run 数据生成图表,而不是手写后靠字符串锚定。

### 面 5 — 隐藏/显示

`landing.js` 里加 `hidden: true`。当前首页保留 3 个:
**温哥华世界杯 (i:16)** / **香港稳定币 (i:6)** / **沙特 $20B (i:0)**。

---

## Step 6 · 核对与验收

```bash
node scripts/check_case_figures.mjs
```

把所有策展数字(卡片 OUTPUT / heroFinding / KPI / conclusion / findings / details /
distribution / hero)拿去对应报告正文比对,归一化格式差异后报告不一致项。**退出码 1 = 有矛盾。**

浏览器还要人工确认:

- [ ] Finding 标签是 `Finding` 而不是 `Result`(缺 `heroFinding` 才会退回 Result)
- [ ] hero 的 agents / rounds 与 `run` 一致
- [ ] 构成面板显示,总数 = `profileCount`
- [ ] Exhibit 图表标签不越界
- [ ] 报告正文无 `| --- |` 未渲染的管道表
- [ ] 引述块后面没有多余空白
- [ ] 窄屏轮播指示灯数量 = 可见卡片数

---

## 常见坑

| 症状 | 原因 |
|---|---|
| 页面白屏 | 换了 `analytics`(形状不兼容),或模板字符串里写了反引号 |
| hero 显示 `Result` 而非 `Finding` | 缺 `heroFinding`,退回显示卡片 `output` |
| KPI 和正文数字打架 | 漏改了 5 个面里的某一个,尤其 `CASE_KPIS` 和 `chat` |
| 副标题承诺了报告没有的发现 | 换 run 时只核了数字,没核**叙事性说法**(如"官方混算覆盖率")—— 这类句子不含数字,数字检查抓不到 |
| 构成面板每组数字都一样 | 正常。后端按层级均分配额(8 部门 × 18)。面板已改为只在类别行说明一次 |
| 手工图表消失 | `CASE_DATAVIZ` 锚点失效,见面 4 |
| agent 数对不上 | 用了 `config.agent_count` 而非 `profileCount` |

---

## 报告质量还受后端约束

`report_agent.py` 里有 **12 条章节纪律**约束模型输出,与 scenario 配合使用。当前包括:命名情景贯穿、
校准锚点(硬性)、数据表优先、主体锁定(硬性)、区间宽度要负责、头条数字必须给算式、
承担主体必须逐个枚举(硬性)、分析期限只能来自场景(硬性)等。

> 已知薄弱项:多数 run 的 Calibration 小节写的是"未做外部校准"。命题精准度已解决,
> **证据可信度尚未解决** —— 对外表述时注意区分"精准"和"准确"。
