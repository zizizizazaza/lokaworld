# 报告质量问题清单

来源：以专业读者身份通读 `proj_cc6d47ab28fd`（China Retirement Age，7 章 / 11,984 词），
并对 `backend/uploads/projects/` 下全部 79 份报告 / 512 章做量化比对。

每条给出**证据**（可复现的量化结果）、**性质**（代码 bug / prompt 问题 / 审计问题）与**状态**。
按"最伤可信度"排序，不是按修复难度。

| # | 问题 | 性质 | 状态 |
|---|---|---|---|
| 1 | 第 2 章开头印着模型的规划笔记 | 代码 bug | **已修** |
| 2 | 执行摘要旗舰瀑布图算术错误 | 审计漏检 | **已修** |
| 3 | 样本量 39 vs 100 自相矛盾 | 数字注入 | **已修** |
| 4 | 声称用了 CGE / 投入产出法，实际没有 | prompt | **已修** |
| 5 | "U-shaped" 用词与数据相反 | prompt / 审计 | **已修** |
| 6 | 冗余约 35–40% | prompt + 代码 bug | **已修** |
| 7 | 章节标题过长，且与结论矛盾 | prompt + 校验 | **已修** |
| 8 | 模拟引语署名方式不统一，含具名机构 | prompt / 合规 | **已修** |
| 9 | prompt 指令标题漏进正文（**这一类反复出现**） | 代码 bug（我引入） | **已修** |

---

## 1. 第 2 章开头印着模型的规划笔记 —— 代码 bug

读者打开 Methodology 一章，看到的第一行是：

```
1. Real-world baselines: IMF projected savings rate decline from 28% (2024) to 14% (2050); ...
2. Rich agent interview data covering: generational divide in response, ...
3. The locked number table with all the key metrics.

Let me construct the methodology chapter with the Calibration section, exhibits, tables, and agent quotes.

Key points to cover:
- Definition of "response" — net of substitution, no-reform counterfactual
- The three methodologies: Input-Output analysis, CGE modelling, Monte Carlo simulation
- Calibration section (mandatory)
- Population evidence statement (mandatory)
- Charts: actionmix is expected

Let me write this now.This chapter defines how "response" is measured in this simulation — ...
```

**为什么这条排第一**：它不只是"脏"。它向读者暴露了 `Calibration section (mandatory)` 和
`Charts: actionmix is expected` —— 读者由此得知校准声明是清单必填项、图表是被指定的，
于是后面每章结尾那句"本报告未经外部校准"从**诚实**变成了**走流程**。

**这是既有清洗逻辑漏掉的第三种形态。** 前两种（`_cut_first_person_preamble` /
`_cut_preamble_at_restated_title`，见 report_agent.py）都假设叙述块从第一人称句开头。
这次两个原因叠加：

- **A. 叙述块不从第一人称开头。** 前三段是编号清单（`1. Real-world baselines:` …），
  `_narrates_in_first_person` 对第 0 段返回 False，循环立即停止，整块放行。
- **B. 最后一段是融合段。** `Let me write this now.This chapter defines how …` ——
  最后一句叙述与正文第一句同段，且**中间没有空格**。段落级切割无法分开。

**量化**：`(?<![A-Z.])\.(?=[A-Z][a-z])`（句号后紧跟大写词，且前一字符不是句号/大写 ——
排除省略号与 `U.S.` 式缩写）在 512 章中命中 **1 处，零误报**，正是这道融合缝。

---

## 2. 执行摘要旗舰瀑布图算术错误 —— 审计漏检

`100 − 6.5 − 5 = 88.5`，但图上总计与正文都写 **82.5**，差 6 个点。正文还逐项复述了算式：

> "the gross labor supply effect is 100, minus the substitution of younger workers (−6.5)
> and the elderly care burden (−5), yielding a net gain of approximately 82.5 —
> falling within the 80–85% range."

看起来是为了让结果落进 80–85% 区间而写死了总计，反而让明摆着的加减法对不上。
这是全篇视觉权重最高的一张图。

同类问题在第 5 章表格重现：Base 情景 substitution `−5~−8` + elder-care `−4~−6`
合计 `−9~−14`，但同一行 "Net fiscal gain vs gross" 写 `−15~−20%`。

**讽刺之处**：一致性审计这次报了 82 条 high，其中 81 条自己写着 "No change needed"，
却漏掉了执行摘要里对不上的加减法。审计在逐条核对"数字与 fact sheet 是否一致"，
**不检查报告内部的算术**。

### 修复（已完成）

瀑布图是结构化 JSON，收尾栏在定义上就等于前面各栏之和 —— **这是唯一一种不需要模型
就能判定对错的图**。新增 `_waterfall_arithmetic_errors()`（report_agent.py），
接成第三条硬性门禁，与 web_search / figure 两条同构，重试上限 2 次。

全量实测：**512 章含 9 张瀑布图，3 张算术不成立**，除本例外还有两张更严重的：

```
25 −8 −7 +10 = 20，  收尾栏写 4
25 −7.5 −5 +12.5 = 25，收尾栏写 4
```

**没有选择"自动把合计算对"**：本例的总计是为了落进别处声称的 80–85% 区间而写死的，
自动重算会默默认可错误的那一边（究竟是分项错还是合计错，只有模型知道）。
门禁把两种可能都摆给模型，并要求**同时**改 exhibit 与正文里复述该算式的文字。

容差 `max(0.5, 2%)`，容忍分项四舍五入；形状歧义时一律跳过（无收尾合计、多个
`isTotal`、非数值分项、少于 3 栏）。

---

## 3. 样本量 39 vs 100 自相矛盾 —— 数字注入

同一章（Methodology）内：

- 正文：`each of the 100 simulated agents`
- 图表出处：`Simulation, 100 agents, 2 rounds; 1,000 Monte Carlo draws`
- 同章后半：`39 simulated people were generated`

全篇 `39 simulated` 出现 12 次、`100 agents` 出现 4 次。

相关：第 5 章写 `index rises from 1.0 (counterfactual) to 0.9–1.1` ——
从 1.0"上升"到 0.9，语义不成立。

### 根因（已查明）：不是模型编的，是 prompt 给了两个互相矛盾的强制数字

追到底，三个数字**全部真实，只是各自数的东西不同**：

| 数字 | 含义 | 来源 |
|---|---|---|
| **39** | `anchor_layer='population'` —— 从 UN WPP 微观数据抽样的**模拟公众**，39 条全部带 `sampled_from` | population 层 |
| **57** | `anchor_layer='role'` —— 部委 / 工会 / 研究机构等**机构角色 agent** | 世界构建层 |
| **96** | 39 + 57，**实际生成的 agent 总数**（`03d_profiles.json: count=96`） | profile 生成 |
| **100** | `dag.agent_count`，**请求的目标数**，本次没跑满 | 工作流 DAG |

两条指令各自强制一个数字，且都没说自己数的是什么：

- 运行规模指令（report_agent.py）注入 `agent 数量:100`，措辞是"硬性事实，不得改写、必须逐字使用"
- POPULATION EVIDENCE 指令（population_stats.py rule 6）是 **MANDATORY**，
  要求陈述 "how many people were simulated" —— 而 population_md 里是 39

模型**同时服从了两条**，于是读者看到"100 simulated agents"和"39 simulated people"并列。

### 修复（已完成）

**3a — 送实际值而非目标值**（workflow_nodes.py）：报告 kickoff 改为从 `03d_profiles.json`
读实际 count（96），取不到才回退到 `ctx.agent_count`。原指令自己写着"模拟规模是可被读者
核对的事实，写错等同于伪造方法学"，却喂了个差 4 的数。不一致时会打日志。

**3b — 让两个数字的口径可区分**（report_agent.py）：规模指令改为
`agent 总数:N(机构/角色 agent 与模拟公众相加的总量)`，并显式声明它与下文
POPULATION EVIDENCE 的 `simulated people` **不是同一个数、后者是前者的子集**，
要求每次出现都让读者看出数的是哪一类（`N simulated agents` /
`M of them are the simulated public drawn from ...`）。

---

## 4. 声称用了 CGE / 投入产出法，实际没有 —— prompt

第 2 章称研究建立在三套方法上：**Input-Output 分析 + CGE 一般均衡建模 + 1,000 次蒙特卡洛**。
但全篇没有任何投入产出表、任何 CGE 的部门/要素结果、任何蒙特卡洛分布图；
底层是 **39 个模拟个体、跑 2 轮**。

这是报告里**唯一可被证伪**的段落。报告在别处其实相当诚实（明说未校准、明说子群只能看方向），
这段声称把那份诚实抵消掉了。

且同一章内**说了两遍**：一次散文、一次结尾的 "Methodology configuration summary"
项目符号，措辞几乎逐字相同。

### 根因（已查明）：同样不是模型编的，是 prompt 让它写的

本次配置 `economic_models = ["io","cge","mc"]` —— **用户在 input.js 表单里勾的**。
`_build_config_hints`（report_agent.py）把它注入方法论章，原措辞是：

> `Cite and briefly explain how the following economic methodologies **inform the
> analysis** … explain in 1 sentence each **which aspect of the findings they underpin**.`

非方法论章更糟：`When a quantitative claim is made, you **may attribute it to one of
these methodologies** (e.g. 'per the Input-Output estimate')` —— 直接教模型把数字
归因给没跑过的方法。代码注释自己用的词是 "name-dropped"。

**范围比单份报告大**：全量扫描发现虚构执行细节出现在 **7 章 / 4 份报告**
（`10,000 draws`、`1,000 stochastic draws`、`solves for equilibrium`）——
凡是勾了 economic_models 的报告都中招。

### 修复（已完成，方案 A）

**prompt 改为"分析视角"而非"执行过的方法"**：措辞从"这些方法支撑了哪部分发现"
改成"这个视角让我们看见什么"，并显式禁止四类表述 —— 抽样次数、求解器语言、
未产出的表格矩阵、把具体数字归因给某方法；同时告诉模型**真实引擎**是
agent-based 模拟加综合，让它有真东西可归因。

**加一条薄的确定性兜底** `_fabricated_method_claims()`，只查两种可判定的形态：

- 抽样/迭代次数与求解语言（`\d+ draws`、`solves for equilibrium`）—— 任何运行都没有
- `economic_models` 为空却点名 CGE / Monte Carlo / DSGE / VAR —— 无中生有

再往下就是词表打地鼠。**这条本质是 prompt 的诚实性问题，不是可判定问题** ——
兜底只覆盖最硬的两种，不宣称能根治。

---

## 5. "U-shaped" 用词与数据相反 —— prompt / 审计

| 年龄段 | LFPR 变化 |
|---|---|
| 55–59 | +2 ~ +4 |
| **60–64** | **+3 ~ +6** ← 峰值 |
| 65–69 | +1 ~ +2 |

中间最高 = **倒 U（∩）**，不是 U（∪）。报告自己在同一句里写
`U-shaped response … peaking at 60–64` —— U 形不会在中间达到峰值。
`U-shaped` 全篇出现 6 次，且出现在章节标题、执行摘要与图表标题上。

### 修复（已完成）

这条能做成**自包含的确定性检查**：形状词出现在 exhibit 标题里，而该 exhibit
自己的 series 就是判据 —— 不需要解析散文。全量扫描：形状词只出现在 6 章
（全在这一份报告），其中 2 个 exhibit 标题带形状词，两个的中间分组都是最高。

新增 `_shape_claim_errors()`，用区间**中点**判定实际形状（`U-shaped` 要求内部最低，
`inverted U` / `hump-shaped` 要求内部最高）。

**并且：区间重叠时禁用任何形状词。** 这两张图的区间是重叠的
（55–59 [2,4]、60–64 [3,6]、65–69 [1,2]），加上 39 人样本，说它呈任何形状
都是过度断言 —— 把 "U" 改成 "倒 U" 只是把一个错的强断言换成一个对的强断言，
数据撑不起任何一个。所以拒收信息要求改成直述
（`the largest increase is in the 60–64 band`），并要求本章标题、正文、图表标题里
**每一处**一起改。

歧义形状一律跳过：无 lo/hi 的 spec（scenario_range / timeseries 没有单一排序）、
少于 3 个分组、非数值区间。

---

## 6. 冗余约 35–40% —— prompt

免责声明与核心数字的重复次数（共 7 章）：

| 重复内容 | 次数 |
|---|---|
| "本报告未经外部校准"整段 | **6**（几乎逐字相同） |
| `16 weighted UN WPP records / 39 simulated people` | **8** |
| `directional only` | 6 |
| LFPR `+3 to +6` | **12** |
| 储蓄率 `−1 to −3` | **11** |
| 支持率 `40–60%` | **10** |

另有三层结构性冗余：

1. **每张图后都跟一段用文字复述该图的话**
   （"This waterfall chart decomposes…" / "This interval chart visually presents…" /
   "The action-mix chart shows…" / "The industry chart above shows…"）。
   图已画出，再念一遍是纯重复。应只保留"所以呢"式解读，不复述数值。
2. **第 3 章与第 4 章大面积重叠** —— 第 3 章已把 LFPR 分段、储蓄机制、支持率分化、
   代际负担指数全讲完，第 4 章又讲一遍同样四件事、引用同样数字。
   读者读完第 3 章会以为核心发现已经给过。
3. **小结段过剩** —— 执行摘要本身 1,406 词已是完整复述，第 3/4/5 章各自还有
   1–2 个 "The bottom line for this chapter" / "What this means for an individual household"。
   同一组结论至少被告知五遍。

### 根因（已查明）：最大的一块是明确的 bug —— 校准要求写了两遍

`_build_config_hints` 里有一段**只注入方法论章**的校准指令，它上面的注释写着：
"作为共用规则第 6 条不起作用……所以单独注入、只给拥有它的那一章，让它没有竞争。"

**但共用规则 6 从来没被删掉。** 它还在 `SECTION_SYSTEM_PROMPT_TEMPLATE` 里，
**每一章都能看到**，措辞是"搜不到 Calibration = **本章不合格**"。
每章都读到这句，于是每章都照抄那段免责声明 —— 6/7 章的重复由此而来。

population 声明同理：`SECTION_DIRECTIVE` rule 6 措辞是
`MANDATORY in a methodology or limitations section`，本意已限定范围，
但这段指令**注入每一章**，模型看到 MANDATORY 就每章都写，出现 8 次。

加粗泛滥也有出处：章节清单里写着 `本章至少 3 处 **粗体** 强调` ——
下限式要求乘以 7 章。

### 修复（已完成）

| 子问题 | 改法 |
|---|---|
| 校准声明 ×6 | **删掉共用规则 6**，换成"本章只写本章的事"，只保留方法论章的独立注入 |
| population 声明 ×8 | 拆出 `PROVENANCE_DIRECTIVE`，只注入方法论/局限章；共用块里改为明确禁止复述 |
| 加粗泛滥 | `至少 3 处` → **`不超过 5 处`**，且只加粗数字与结论 |
| 图后复述图 | 清单加一条：图后最多一句，写它**意味着什么**，不写它**显示了什么** |

**改动前基线**（84 份报告，供下次跑完对比）：

```
校准声明/份      中位 0  最大 7
样本来源提及/份   中位 0  最大 14
加粗/章          中位 23  最大 54
```

中位数为 0 是因为多数旧报告跑在这些指令加入之前；**最大值才是这次要压下去的**。

---

## 7. 章节标题过长，且与结论矛盾 —— prompt

> "Core Findings — Labor supply rises but with a U-shaped age response;
> savings increase most among 50-59 year-olds, while support is highest among
> urban, educated, and higher-income households"

30 词、三个分句。目录里无法扫读，页面上折成三行。

**更严重的是它传达了错误信息**：标题说 `savings increase most among 50-59`，
但报告的核心发现是**储蓄率下降 1–3 个点**，50–59 岁上升只是内部结构差异。
只看标题的读者会得到与结论相反的印象。

另：执行摘要第一句在自我介绍（"This chapter is the **executive summary** of the entire report"），
标题已经写着了。且第 1 章英文明显比其余各章生硬（"a mixed bag"、"The core conclusion is:"），
像从中文直译，与第 2–7 章流畅的顾问式英文不在一个水准。

### 根因（已查明）：规划器只要求"是结论"，从未限制长度

`PLAN_SYSTEM_PROMPT` 反复强调 title 必须是 action title（一句结论/洞察），
方向是对的 —— 但**全篇没有一处限制长度**。于是模型把整章三个发现全塞进标题。

**标题说反话是塞太多的直接后果**：为了并列三件事，每件都被压缩到失去限定词，
而限定词恰恰是它成立的条件。

### 修复（已完成）

**prompt 加两条硬约束**（规则 3b / 3c）：一个标题只说一个结论、破折号后 ≤15 词；
限定词必须留在标题里，放不下就换一个更干净的结论。两条都配了本报告的真实反例。

**加确定性校验** `_overlong_outline_titles()`，与既有的 `_bare_outline_titles()`
同构，大纲生成后不合格就退回重新规划（最多 3 次）。

判据经 512 个真实标题标定：**结论小句中位 8 词、92% 已在 15 词内**，所以门槛只打尾部。

**中途修掉一次自己造的误伤**：最初"含分号 / while 就拦"会误杀 3 个短而好的标题 ——
`Reform Gains Fade for Older Workers, While Younger Households See Net Benefits`（12 词）
这种对比**本身就是发现**。改成"长度超限 **或** 串了 ≥3 个结论"后，
512 个标题拦下 36 个（7%），三处误伤全部放行，目标标题仍被拦下。

---

## 8. 模拟引语署名方式不统一，含具名机构 —— prompt / 合规

同一份报告里至少四种署名格式：

```
[SIM] A policy designer (simulated interview): "…"
[SIM] An older worker (ages 50–60) in the simulation: "…"
[SIM] Ministry of Human Resources and Social Security, Director of Pension Policy Division: "…"
[SIM] All-China Federation of Trade Unions, Deputy Director: "…"
```

后两种**没有 "(simulated)" 标注**，读起来像真的采访了人社部养老保险司司长。
`[SIM]` 前缀在页面上渲染成一个小标签，读者未必会把它与"虚构人物"联系起来。

建议统一格式，且机构+职位的组合要么一律加 "(simulated)"，要么改为泛化角色
（"a pension-policy official"）。一份会被转发的报告里，具名机构的虚构引语有风险。

### 根因（已查明）：规则只强制徽章，从没要求署名本身带标记

引用规则（report_agent.py 第 3 条）只写了"每个引用块第一行必须以 `[SIM]` / `[WEB]` 开头"。
底下的正确示例其实给了对的写法（`某地方政府代表（采访自模拟）`），但
**规则正文从未把它列为要求**，而且示例是中文、输出是英文，模型不会照抄。

**全量实测（84 份报告，710 条引语）：79% 的署名不带任何标记**，
其中大量点名真实机构与职位：

```
The Singapore Tourism Board's Director of Event Marketing and Partnerships stated
An economic strategist from EDB stated
The STB Manager for Visitor Impact Analysis countered
```

### 修复（已完成）

**选择了确定性改写而不是拒收门禁** —— 这条与瀑布图不同：插入标记是纯机械操作，
不存在"哪一边错了"的判断，也改不动引语含义；而 79% 的命中率做成门禁会疯狂重试。

新增 `_mark_simulated_speakers()`，挂在与前几条清洗同一处（生成时 + 存盘时）：

- 能解析出 `署名: "引语"` 结构的，在署名里补 `(simulated)`
- 署名以引述动词结尾时，标记插在动词**前**（`from EDB (simulated) stated:`），读起来更顺
- **完全没有署名的引语（占 25%）一律不动** —— 编造一个署名比只有徽章更糟
- 已带任意写法标记的（`(interviewed in the simulation)` / `(simulation interview)` /
  `（采访自模拟）`）跳过，不重复标注

同时把要求写进 prompt 正文并换成英文示例，让新报告原生就对，改写器只作兜底。

**全量验证**：710 条中改写 383 条，署名带标记 **21% → 75%**，
**零异常** —— 没有触碰任何非 `[SIM]` 行，没有改动任何一条引语正文。
剩余 25% 是无署名引语，按设计保持原样。

---

## 9. prompt 指令标题漏进正文 —— 代码 bug（我引入的）

一份交付的报告里，第 2 章正文直接印着：

```
[Methodology configuration] The reader selected three analytical lenses for
interpreting these results. **Input-Output analysis** makes visible…
```

`[Methodology configuration]` 是 prompt 里的指令标题。**87 份报告里第一次出现**，
且就在 #4 修复之后的那一份 —— 我把那段指令从两句祈使句改写成了一大段解释性散文
（"These are ANALYTICAL LENSES the reader asked the analysis to be read through…"），
**读起来像正文的指令就会被当成正文抄走**。

### 这不是新问题，是同一个家族的第七次

| 泄漏形态 | 当时加的补丁 |
|---|---|
| `<tool_call>{...}</tool_call>` | `_has_react_scaffolding` |
| "I now have both real-world CBO data… Let me write the Executive Summary now." | `_is_unfinished_preamble` |
| 复述章节标题当接缝 | `_cut_preamble_at_restated_title` |
| 第一人称叙述开场 | `_cut_first_person_preamble` |
| 编号清单开头 + 无空格融合缝 | 窗口扫描 + `_FUSED_SEAM_RE` |
| `(mandatory)` / `actionmix is expected` | 无（靠上面几条顺带） |
| **`[Methodology configuration]`** | **无** |

底层都是同一件事：**模型把给它的指令当成了要产出的内容。**
而上面每个补丁都是**闭集** —— 只认已经见过的形状，新形态必漏。

### 修复（已完成）

**核心是换判据来源：不认形状，改用 prompt 自身。**

`_prompt_directive_labels()` 从**运行时组装完成**的 section prompt 里现抽所有行首
`[...]` 指令标题，`_prompt_label_echoes()` 检查正文是否出现它们。

关键在"现抽"而非写死清单 —— 以后任何人加一条 `[新指令]`，**不用碰检测器就自动受保护**。
这是它与前六个补丁的本质区别：**开集 vs 闭集**，也是唯一能跳出打地鼠循环的性质。

三层：

1. **prompt 通则**：方括号标签是给你的指令，绝不能进正文；正文里唯一合法的方括号是
   `[SIM]` / `[WEB]` / `[[exhibit]]` / `[[chart:xxx]]`
2. **门禁**：并入既有的"站不住的断言"那条（同属改措辞、不需重新检索，共用重试额度）
3. **兜底剥离**：重试用尽仍残留时，只去掉标签 token，保留后面的正文

同时把 `_LENS_RULES` 从散文改回祈使句 —— 治近因。

**验证**：从真实 prompt 抽出 6 个标签（含当天新加的两个）；
扫 87 份报告**命中 1 份、零误报**；剥离后正文完好。

### 边界（必须说清）

它只挡**带标签**的泄漏。像 "Let me write the final answer now" 这种模型自己生成、
prompt 里根本不存在的叙述，标签检查抓不到，仍需现有的形状检测器。

**所以这不是根治**，是把七分之一的形态换成了一整类（所有带标签的指令，含未来新增的）。

---

## 10. 标题长度规则会开火，但从来修不好（已修）

### 证据

规则本身没坏 —— 它每次都正确识别出违规标题。坏的是**修复形状**。
翻 docker 日志里 6 次真实运行：

| 运行 | attempt 1 | attempt 2 | 落地结果 |
|---|---|---|---|
| 03:45 | 2 违规 | **3 违规** | 带违规发布 |
| 04:06 | 4 违规 | 2 违规 | 带违规发布 |
| 04:57 | 5 违规 | 5 违规 | 带违规发布 |
| 07:38 | 1 违规 | 1 违规（**标题一字未改**） | 带违规发布 |
| 11:36 | 6 违规 | 5 违规 | 带违规发布 |

**6 次 0 成功**，每份报告白烧 2 次额外 LLM 调用。

### 两个根因

**1. 修复形状错了。** 它让模型**重新生成整个 outline**。修 A 可以弄坏 B ——
03:45 那次从 2 个违规变成 3 个，重试让报告更糟。

**2. 提示自相矛盾。** 旧 nudge 同时要求"破折号后 ≤15 词"和"限定词必须留在标题里"。
对一个真有三个结论的发现，两条不可能同时满足，于是模型选择什么都不改
（07:38 两次返回逐字节相同的标题）。

### 校准也错了

量 528 个已发布标题的结论小句词数：

```
≤15 词  90%      15 恰好是 p90
16-18    5%      ← 这段绝大多数是干净的单结论标题
20+      3%      ← 真正的堆叠：三个结论串一起，UI 还会截断
```

被 15 词误伤的真实例子：
`Core Findings — Job is the only milestone where the youngest and oldest diverge by more than 10 points`
—— 16 词、单一结论、"more than 10 points" 就是结论本身。拦它只换来一次无效重试。

### 修复

1. **上限 15 → 20**（p96）。`joins >= 2` 那条不动 —— 它才是拦"三结论堆叠"的，
   所以放宽词数不会让 30 词那个反例过关。
2. **改成定点修复**：`_shorten_title_prompt` + `_apply_title_repairs`，
   只把违规标题送去改写，好标题物理上不可能被碰到。
   修复结果**必须自己通过规则**才采纳，否则保留原标题
   —— 原标题至少出自有完整上下文的那次 outline 调用。
3. 修复失败只记 warning，不阻塞报告 —— 标题长只是观感问题。

**重新量**：命中率 9% → 3.2%，剩下 18 个全是 21–29 词的真堆叠，
22 个干净标题不再触发无效重试。

---

## 11. 把不重叠的区间说成"一致"（已确认，未修 —— 无可靠判据）

### 证据

`proj_73a9f266ea5c` 第四章：

> The Central Bank Governor independently **corroborates** this, estimating that
> for every 10% increase in energy prices, margins compress by **1.5–2.5 pp** …
> which, scaled to the 30% shock, yields **4.5–7.5 pp**, **broadly consistent
> with** the Ministry of Industry and Trade's estimate.

MoIT 的数是 **150–250 bp = 1.5–2.5 pp**。和 4.5–7.5 pp **完全不重叠，差 3 倍**，
报告却连说了两次"一致"。专业读者一眼能看出来。

### 为什么没修

试着做了检测器，量完精度不敢上线：

- 粗版（同窗口内任意两个区间不重叠）：92 份里命中 23 处，**14 处误报**
- 收窄到同量纲（pp/bp 可换算，% 排除）：命中 9 处，人工核对**只有 2 处是真错**

**精度 2/9。** 上线等于每拦一个真错误杀四个好段落。

根因是语言层面的：英文里 `consistent with` 绝大多数时候接的是**定性判断**
—— "consistent with the sectoral concentration"、"consistent with a labor market
that has not yet recovered"、"consistent with 'uneven across cohorts'"。
区分"和这个**数**一致"与"和这个**意思**一致"超出正则能力。

其中一处误报甚至是好文笔：`proj_fe6849e9` 写 "broadly consistent with this path
—but our model is more conservative"，它自己就承认了差异。

### 结论

这个错是**读**出来的，不是规则查出来的。已确认存在、已量化不可检测，
**留作已知问题**。要治需要换手段（针对性 LLM 校验调用），
但目前没有证据表明那样做的精度会更好。
