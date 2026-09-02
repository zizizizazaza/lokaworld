# 报告质量问题清单 · 第二轮（2026-09）

来源：领导实跑 `proj_a19a9b1c1e4f` / run `94995b7740af`
（DRG 住院付费下高成本手术的经济可行性，阿布扎比，100 agent / 20 轮 / 6 章 / 10,410 词）。

方法：拉取该运行的 share bundle（242 KB）与运行时间线（712 个事件）逐层回溯，
并与 `backend/uploads/` 下 **68 份一致性审计、77 份世界模型、近 60 份报告**做量化横比。

配套第一轮 [report-quality-issues.md](report-quality-issues.md)（2026-07，基于 `proj_cc6d47ab28fd`）。
本轮四条**均为第一轮未覆盖的新类别**，其中第 3 条与第一轮第 6 条（"冗余 35–40%，已修"）相关但不同：
那次修的是章内重复，这次是**全文没有篇幅预算**。

每条给出**证据**（可复现的量化结果）、**性质**（代码 bug / prompt 问题 / 数据未打通 / 产品口径）与**修复方案**。
按"最伤可信度"排序，不按修复难度。

| # | 问题 | 性质 | 状态 |
|---|---|---|---|
| 1 | 报告层不知道国家 —— 校准锚 5 行全是美国 | 数据未打通 + 产品口径 | **已修** |
| 2 | 数字自相矛盾 —— 审计查出来了，修复率 3.7% | 审计闸门 | **已修** |
| 3 | 篇幅 10,410 词 —— prompt 只有下限没有上限 | prompt + 缺代码闸门 | **已修** |
| 4 | 世界图节点带中文后缀 | 代码 bug（硬编码） | **已修** |
| 5 | 未触发但仍在的两颗雷 | 代码 bug | **已修** |

> **修复批次 2026-09-01（dev 分支，未提交）。** 后端测试 **981 passed**，五条全部落地。

---

## 1. 报告层不知道国家 —— 校准锚 5 行全是美国

### 现象

**模拟本身完全正确。** 世界模型 117 个节点全是阿联酋的：
`Abu Dhabi Department of Health (DoH)`、`Reem Hospital (private hospital system)`、
`Major UAE Health Insurers / Payers`、`UAE Healthcare Professional Associations
(e.g., Emirates Medical Association)`，99 份 agent 档案，货币单位一路 AED。

**漂移全部发生在报告的校准表里。** Methodology 一章那张 Calibration 表，5 行锚点全是美国的：

| 模型值 | 报告拿来对标的"观测值" | 报告自评偏差 |
|---|---|---|
| DRG base rate **AED** 10,000/case | Medicare IPPS base rate **USD** 10,000/case (FY2024) | **0%（proxy, currency-adjusted）** |
| 人力占比 60% | CMS FY2026 wage index 66% | −9% |
| 药品占比 8% | AHA Costs of Caring | 0% |
| 平均住院日 5.2 天 | **MS-DRG 253**（美国联邦公报 FY2023） | 0% |
| 药品成本增速 13.6% | AHA 2025 | 0% |

第一行是最伤的：**AED 10,000 ≈ USD 2,723**，把两者记成"0% 偏差，已做汇率调整"，
等于整份报告的货币基准是一个美元数字换了个 AED 标签。
报告随后所有 AED 金额（DRG payment 30,000 / variable cost 72,000 / CM −42,000）都建在这个假等式上。

全文词频：`CMS` 18 次、`Medicare` 7 次、`MS-DRG` 3 次、`US` 4 次，而 `UAE` **1 次**。

### 性质：三个断点，不是一个

**断点 A —— 地理信息从来没进过 `requirement`。**

时间线第 2 个事件（`t=0.02s`，节点 `stakeholder_expansion`）就带着阿布扎比，
而且标着 **`"confirmed_by_user": true`** —— 用户明确确认过：

```json
{"angle":"institution", "confirmed_by_user":true, "structure":[
  {"name":"Abu Dhabi Department of Health (DoH)", "mandate":"regulator / reimbursement framework"},
  {"name":"Reem Hospital / Abu Dhabi private hospital system", "mandate":"provider"},
  {"name":"Major UAE health insurers / payers", "mandate":"reimbursement & utilization management"}]}
```

但同一事件的 `summary` 是：

> "Under DRG-based reimbursement, high-cost inpatient procedures' economic viability
> hinges on the gap between fixed DRG payments and variable costs, with thresholds
> where providers shift behavior as labor, drug, and utilization pressures mount."

**一个地名都没有。** `ctx.requirement` 同样没有。
地理只活在 `structure[].name` 这些机构名里 —— 而报告层拿到的是 `requirement`。

**断点 B —— `countries` 算出来了，在 API 边界被扔掉。**

[scoping.py:100](../backend/app/services/scoping.py#L100) 的 default 里就有 `"countries": []`，
注释写得很清楚 —— 设计意图完全正确：

```python
# Carried all the way to population_pack.resolve(): it decides
# whether agents are anchored to real microdata or to
# LLM-estimated marginals. Kept here (not only on the world) so
# the anchor survives a failed world build.
"countries": []}
```

[第 120 行](../backend/app/services/scoping.py#L120) 也会把 LLM 返回值合进去，
所以 `analyze_topic()` **必定**返回一个 `countries` 键。

丢在 [workflow.py:485](../backend/app/api/workflow.py#L485) —— `/analyze-topic` 的响应白名单：

```python
return jsonify({"success": True, "data": {
    "angle", "summary", "marginals", "structure", "axes", "axis_owners", "time_horizon"
}})   # ← countries 不在里面
```

**量化**：本地 60 次运行的 `00_topic_analysis.json`，`countries` 字段 **60/60 全部 MISSING**。
它进不了前端、上不了 DAG、落不到 `ctx`。

**断点 C —— 报告层完全没有国家参数。**

- [`handle_report_generation`](../backend/app/services/workflow_nodes.py#L1953) 读了 `00_world.json`，
  但**只掏 `key_variables` 一个字段**，从不读 `countries`。
- `"countries"` 这个词在 [report_fact_sheet.py](../backend/app/services/report_fact_sheet.py)
  和 [report.py](../backend/app/api/report.py) 里**一次都没出现过**。
- [`build_fact_sheet()`](../backend/app/services/report_fact_sheet.py#L675) 签名里没有国家参数。
- [`collect_web_context()`](../backend/app/services/report_fact_sheet.py#L485) 只吃 `requirement`。
- [`_QUERY_PLAN_SYSTEM`](../backend/app/services/report_fact_sheet.py#L476) 没有任何国别约束。

于是搜 "DRG base rate" 出来的是被美国 Medicare 主导的语料，fact sheet 照单全收。

### 修复（已完成）：五步

| | 做什么 | 位置 | 状态 |
|---|---|---|---|
| **A** | `/analyze-topic` 响应白名单加 `countries`，随 DAG 落到 `ctx` | [workflow.py](../backend/app/api/workflow.py#L485) + [studio.js](../src/screens/studio.js) | ✅ |
| **B** | `handle_world_building` 在保存世界的同时写 `ctx.countries`（**世界层终值优先，step-0 兜底**） | [workflow_nodes.py](../backend/app/services/workflow_nodes.py) + [workflow_executor.py](../backend/app/services/workflow_executor.py) | ✅ |
| **C** | 用**用户确认过的 structure** 反推国家：`infer_country_from_institutions()` 提到 step 0 | [world_builder.py:410](../backend/app/services/world_builder.py#L410) | ✅ |
| **D** | **代码级闸门**：跨币种零偏差（见下） | [report_agent.py](../backend/app/services/report_agent.py) | ✅ |
| **E** | 查不到当地基准时输出"代理指标"，不输出假的 0% | [report_fact_sheet.py](../backend/app/services/report_fact_sheet.py) | ✅ |

**A 有个坑值得记下来**：只改后端不够。`studio.js` 是**逐字段重建** `topicAnalysis`
对象再发给 `/plan` 的，不是把 `analyzeTopic` 的返回整个透传 —— 任何没在那里点名的字段
都会在上 DAG 之前被丢掉。`countries` 当初就是这么消失的。以后往 analysis 加字段，
**两处都要加**。

**报告层不再读 `00_world.json`**：`handle_report_generation` 改从 `ctx.world` /
`ctx.countries` 取值（文件读取降级为 resume 场景的兜底）。文件本身保留 ——
OASIS 子进程和跑完之后的 Observatory 拿不到内存，它是跨进程契约和归档产物，
但**活跃路径上不再有人读它**。

**D 落地形态**：`_cross_currency_calibration_errors()` —— 扫描表格行，
当同一行里出现两种不同货币代码、数字却相差 ≤3%（说明根本没换算），
且该行声称偏差 ≤5% 时，拒收并要求重写。
实测：在那份出事的报告上**精确命中 1 次**（就是 `AED 10,000 | USD 10,000 | 0%` 那行），
在本地 120 份历史报告上**误报 0 次**。

**E 落地形态**：fact sheet 的 `baseline_facts` 新增 `jurisdiction` 与 `is_proxy` 字段，
`render_fact_sheet_md` 把代理行渲染成 `United States — PROXY, not this country's own`，
随每一个章节 prompt 下发。system prompt 新增第 8 条「JURISDICTION HONESTY」，
明令禁止两件事：把外国数字当本国观测值、以及跨币种声称零偏差。

**C 是最强的一环。** 它用的是用户**亲手确认过**的东西（`confirmed_by_user: true`），
不是 LLM 从题面猜的。`infer_country_from_institutions()` 已经存在且正是干这个的，
之前只当人口池的末端兜底用 —— 提前到 step 0 即可。

**D 是唯一确定性的一环。** A / B / C / E 都是概率性的（改数据流、改 prompt，
模型仍可能不听），只有 D 是代码判定。它接在
[report_agent.py](../backend/app/services/report_agent.py) 既有的瀑布图算术校验、
shape-claim 校验旁边 —— 那套拒收-重写机制已经跑通，复用即可。

### 能给的保证 / 给不了的保证

**这一段务必与业务方对齐，避免期望错位。**

- ✅ **能保证**：美国数字不会再**无声地**冒充本地基准 ——
  要么被替换成本地数据，要么明确标注为"美国代理指标，偏差不可量化"。
- ✅ **能保证**：`AED 10,000 = USD 10,000, 0% 偏差` 这类跨币种造假被代码拦死，不依赖模型听话。
- ❌ **给不了**：报告里彻底不出现美国数字。
  有些题目（DRG 就是典型）全球公开基准本来就是美国的。
  **引用并标明是代理指标，才是专业报告的正确做法**（PIIE、CBO 皆如此）；
  硬造一个阿联酋数字比引用一个标注清楚的美国数字更糟。

一句话：**把"错"降级成"标注清楚的近似"。**

> **E 的产品口径（已按建议实现，可反转）**：查不到当地基准时，
> **输出标注为代理指标的数字**，而不是干脆不给数字。
> 理由：没有任何校准锚的报告在可信度上更弱，标注清楚的代理是行业惯例（PIIE / CBO 皆如此）。
> 若业务方希望改成"无当地基准就不给数字"，改动点是
> `_FACT_SHEET_SYSTEM` 第 8 条 —— 把"emit the proxy with is_proxy true"
> 换成"omit the fact"，其余管线不动。

---

## 2. 数字自相矛盾 —— 审计查出来了，修复率 3.7%

### 证据 A：本次运行的四处硬冲突

**① 基线自相矛盾（最严重）。** Methodology 章锁死：

> DRG payment per case = 10,000 × 1.2 × 2.5 = **AED 30,000**
> Variable cost per case = labor 45,000 + drugs 12,000 + devices 15,000 = **AED 72,000**
> **Baseline CM/case = 30,000 − 72,000 = −AED 42,000 per case (negative)**
> "at the locked baseline, high-cost inpatient procedures are **structurally loss-making**"

Situation Assessment 章的**标题**却是：

> "Baseline viability is **positive for 70%** of high-cost DRGs"

同一份报告，同一个基线。报告自己也察觉了，补了句
"The 70% figure is a portfolio statistic, not a per-procedure one" —— 但圆不上：
它列出的四个科室里三个是负的。

**② 科室区间与可行率对不上。**
肿瘤科 CM 区间 `−42,000 ~ −30,000`，标注 "~55% viable"；
神经外科 `−55,000 ~ −40,000`，标注 "~40% viable"。
区间整段为负，不可能有 40–55% 的 DRG 可行。

**③ 同一个量在两张图里符号翻转。**
Exhibit 1 心内科 `−18,000 ~ −5,000`；Exhibit 3 心内科 headroom `−5,000 ~ +18,000`。上下界被镜像。

**④ 阈值百分比算错。**

> "reimbursement threshold of AED 75,000/case (**66% buffer** above the AED 30,000 DRG payment)"

75,000 相对 30,000 是 **+150%**，不是 66%。

### 证据 B：全量审计 —— 问题被查到了，但没被修

扫描 `backend/uploads/reports/*/consistency_audit.json` 全部 68 份：

```
68 份报告，68 份都有问题 | 共 2,809 条 | 每份中位数 44 条
按类型（含重复）fact_sheet_conflict 1816 · cross_section_conflict 721 · arithmetic_error 223 · implausible_value 44
按严重度 high 2483 · medium 299 · low 27
自动修复 applied 仅 104 条 = 3.7%
```

**每份报告平均带着 44 处已知数字矛盾发货**，其中 2,483 处系统自评 high。
> ⚠️ **这个数字后来被证明虚高。** 见文末「验证记录」：其中 79% 是模型自我复读的重复项，
> 另有一批是 suggestion 写着 "No issue." 的非缺陷。去噪后真实值是 **2,892 → 513**，
> 每份中位数约 **9 条**，不是 44。原始诊断保留原文，不回改，以便对照。

修复率卡在 [`apply_audit_autofix`](../backend/app/services/report_fact_sheet.py#L935) 的三道闸门：

| 跳过原因 | 条数 | 根因 |
|---|---|---|
| `skipped_no_anchor` | 1,206 | 要求引语 ≥20 字符且全文**恰好出现一次**；审计 LLM 会转述，锚不上 |
| `skipped`（类型不可修） | 882 | `_AUTOFIXABLE_TYPES` 只含 `arithmetic_error` / `fact_sheet_conflict` —— **721 条跨章节冲突压根不在列表里** |
| `skipped_no_number_change` | 487 | 重写后数字签名未变 |

而且这 2,809 条 findings **没有任何出口** —— 躺在 `consistency_audit.json` 里，前端不读，用户看不到。

### 证据 C：医疗类话题比经济类少一层保护

医疗系统属于非经济话题，fact sheet 的 `topic_kind` 判为 `"other"`。
[`validate_fact_sheet`](../backend/app/services/report_fact_sheet.py#L288) 在 `scenarios` 缺失时**直接 return**：

```python
if not isinstance(scen, dict):
    # Non-economic topics may legitimately have no scenario economics
    if topic_kind == "economic":
        errors.append("scenarios missing — required for economic topics ...")
    return errors      # ← 后面全部代码级算术校验被跳过
```

被跳过的包括 `direct + indirect ≈ total`、`multiplier = total / direct`、`bear ≤ base ≤ bull`。
**经济类话题至少有这层硬校验兜着，医疗类一层都没有。**

### 修复（部分已完成）

**1. 锚点匹配 —— 已修，但原因和我最初判断的不一样。**

原假设是"审计 LLM 的转述差在空白与标点"。**这个假设是错的。**
在全部 68 份审计、2,464 条可修 findings 上实测四种归一化：

| 匹配方式 | 唯一锚定 | 占比 |
|---|---|---|
| 精确匹配（原实现） | 750 | 30.4% |
| + 空白归一化 | 750 | 30.4% ← **一条都没救回来** |
| **+ 忽略加粗标记** | **1,040** | **42.2%** ← 真凶 |
| + 大小写不敏感 | 1,181 | 47.9% |

真正的原因是 **markdown 加粗标记**：审计 LLM 引用的是它**读到**的文字，
所以正文里的 `**SGD 756–1,232 million**` 到了 findings 里就是
`SGD 756–1,232 million`，`str.count()` 返回 0。

`_anchor_pattern()` 现在允许 `*` 出现在任意两个字符之间、大小写不敏感，
空白仍然归一（免费，且原理上正确，尽管这里一条没救回）。
正则建在**原文**上，所以 match span 可直接用于替换 —— 归一化文档会打乱所有偏移量。
替换也从 `str.replace(quote, ...)` 改成**按 span 切片**：引语与正文不逐字节相同时，
`replace()` 会静默失败却仍把 issue 标成 `applied`。

**2. `cross_section_conflict` 纳入 `_AUTOFIXABLE_TYPES` —— 已修。**
唯一锚点规则保证只改"全文仅出现一次"的引语，audit 的 `suggestion` 指明哪个值是对的，
与另外两个类型依赖的是同一份契约。

**两项合计的实测效果**（重放全部 68 份审计的确定性闸门）：

```
可进入 autofix 的 findings：525 → 1,181   （18.7% → 42.0%，解锁 656 条）
```

> 这是**确定性闸门的上限**，不是承诺 656 条都能修好 ——
> 后面还有 LLM 重写和数字签名校验两道关。重放不含 LLM。

**3. 非经济话题补校验 —— 已修。**
`validate_fact_sheet` 的早退现在只跳过**情景相关**的检查。
新增 `_range_errors()`：任何 `[low, high]` 值都校验 `low <= high`，
metrics 与 baseline_facts 都过，**所有 topic_kind 都跑**。
（这条顺带补上了一个对所有话题都存在的空洞：`_midpoint()` 取平均、从不看顺序，
所以 `[550, 400]` 一直能通过校验并进入每一个章节 prompt。）

**4. 报告内部一致性 —— 已修，但做法和原计划不同。**

原计划是"扩展瀑布图闸门到正文显式算式"。**先量了三种模式，两种被数据否掉：**

| 候选检测器 | 全语料实测 | 决定 |
|---|---|---|
| 正文显式算式（`a × b = c`） | 120 份报告仅 108 处，且单位/区间/百分比混杂 | **不做** —— 解析器复杂、误报风险高、收益低 |
| 声明式百分比关系（`75,000（比 30,000 高 66%）`） | **0 次** | **不做** —— 没有证据基础，会是死代码 |
| **跨图表同名/配对系列矛盾** | 结构化 JSON，零歧义 | **做了** |

先确认一件事：审计**本来就在查** `arithmetic_error` 和 `cross_section_conflict`
（2,809 条里 944 条属于这两类）。问题一直是"修不掉"，不是"查不到"。
所以这里该补的是审计**确定性地漏掉**的东西。

新增 `exhibit_contradictions()`，两条规则：

- **同名同单位系列** —— 抓到的是**百分比 vs 小数**的 100 倍量级错误：
  同一个 `share of eligible households`，一张图 `[12, 18]`，另一张 `[0.12, 0.18]`。
  这个 LLM 审计当时**没报**。
- **配对图表的同一行** —— 标签差一个限定词时（`Cardiology` vs `Cardiology headroom`），
  单靠模糊匹配是猜；证据来自**其他行**：两张图同单位、且至少两行**逐字节相同**，
  就证明它们画的是同一张表，那么不一致的那行就是错的。
  这正是领导那份报告的 ③：两张 `AED per case` 图，
  Orthopedics / Oncology / Neurosurgery 三行完全相同，只有 Cardiology
  `[-18000, -5000]` vs `[-5000, 18000]` —— 上下界被镜像。

一个判据上的坑：这两个区间在 `-5000` 处**恰好相切**，
"完全不重叠"的写法会判它们兼容而放行。改成按**重叠占窄区间的比例** < 5% 判定。

发现物用审计自己的 issue 结构发出，直接汇入现有的 autofix 与落盘路径；
**故意不带 quote** —— 缺陷跨两个 JSON 块，没有逐字span，
autofix 会以 `skipped_no_anchor` 跳过并交给人，而不是把猜测改进某一张图。
LLM 审计整体失败时，这些确定性发现仍然返回，不会报成"审计干净"。

实测：本地 47 份带图表的报告命中 1 份（2 条，都是真的 100x 错误），
领导那份命中 1 条（Cardiology），**误报 0**。

另外给审计 prompt 加了 **QUOTE FIDELITY** 一节，明令引语必须连同 `**` 一起逐字节复制、
不许省略号拼接 —— 与前面的锚点正则互补。

**5. 审计结果给出口 —— 已修。**

`Report` 新增 `quality_audit` 字段（**只有计数，没有引语**），
经 `to_dict()` → `05b_report.json` → `build_report_payload` → 前端 bundle，
在 Studio 报告页 Evidence 之后渲染成一节「Numeric consistency audit」：

```
Defects found                     44
High severity                     39
Corrected automatically           12
Remaining, flagged for review     27
```

不放引语是刻意的：那是审计员的工作笔记，已修的缺陷被脱离上下文引用会被当成现存问题。

> **顺带修掉一个既有崩溃**：`build_report_payload` 里
> `report_json.get("outline", {}).get("title")` —— `Report.to_dict()` 在没有大纲时
> 会写 `"outline": None`，而 `dict.get(key, default)` **对存在但为 None 的键不回退**，
> 于是整个 bundle 直接 AttributeError。这跟同一函数里 references 那段注释
> 记录过的是同一个坑。

---

## 3. 篇幅 10,410 词 —— prompt 只有下限没有上限

### 证据：逐章实测

| 章节 | 词数 | 字符 | 表格行 | Exhibit | 引用 |
|---|---|---|---|---|---|
| Executive Summary | **1,357** | 10,511 | 5 | 1 | 2 |
| Methodology & Key Metric Construction | 1,740 | 12,579 | 12 | 1 | 3 |
| Situation Assessment | 1,780 | 13,141 | 11 | 1 | 6 |
| Core Findings | 1,453 | 11,261 | 10 | 1 | 3 |
| Scenario Analysis | **2,343** | 18,247 | **35** | 1 | 6 |
| Implications & Trade-offs | 1,737 | 12,857 | 7 | 1 | 4 |
| **合计** | **10,410** | **78,860** | **80** | 6 | 24 |

不是孤例：最近 25 次运行的中位数是 **71,686 字符 / 9,800 词 / 7 章**，区间 49k–87k 字符。

### 性质：全是"至少"，没有"至多"

[report_agent.py:2605](../backend/app/services/report_agent.py#L2605) 的写作清单：

```
- [ ] 本章至少 1 个 [[exhibit]]（系统强制执行 — HARD CHECK）
- [ ] 本章至少 1 个 markdown 表格
- [ ] 本章至少 2 处 > 引用 Agent 原话
- 每个章节至少包含 2 类视觉元素
- 总共 4–7 个章节
```

全文搜遍，**没有任何一处对章节或全文的字数上限**。
仅有的三个上限是标题 ≤15 词、坐标轴标签 ≤24 字符、粗体 ≤5 处 —— 都是局部格式，管不住篇幅。
模型满足"至少"从来都很慷慨：Scenario Analysis 一章 35 行表格就是这么来的。

### 预算（口径：**叙述层，不含附录**）

| 章节 | 现在 | 建议 | 硬上限 |
|---|---|---|---|
| Executive Summary | 1,357 | **400–500** | 550 |
| Methodology | 1,740 | **600–800** | 900 |
| Situation Assessment | 1,780 | **700–900** | 1,000 |
| Core Findings | 1,453 | **700–900** | 1,000 |
| Scenario Analysis | 2,343 | **800–1,000** | 1,100 |
| Implications | 1,737 | **700–900** | 1,000 |
| **全文（叙述层）** | **10,410 词 / 78,860 字符** | **4,500–5,500 词 / 34,000–41,000 字符** | **6,000 词** |

**依据：**

- **阅读时间。** 10,410 词按 250 wpm 是 **42 分钟**。本次 perspective 写的是
  "CFO / finance leadership" —— CFO 不会给屏幕上一份报告 42 分钟。5,000 词是 20 分钟。
- **对标。** [reference-reports.md](../reference-reports.md) 的标杆里，
  Fed FEDS notes 正文约 5–7k 词，CBO 55410 正文层同带。
  PIIE wp25-13 看着 40 多页，大头是表与附录，叙述层并不比这厚。
  **我们现在是把附录的体量写成了正文。**
- **执行摘要是重灾区。** 1,357 词 = 4~5 屏。
  执行摘要的定义就是"只读这一段也能决策"，它应该是**一屏**。单这一项就能砍 900 词。

### 修复（已完成）：光写进 prompt 不管用，配了三件事

1. **"至少"改成配额** —— `1–2 个 exhibit`、`1–2 个表格（每表 ≤6 数据行）`、
   `2–3 处引用`、`2–3 类视觉元素`，上下都封死。大纲 prompt 也加了全文预算，
   并点明"7 章各写满上限就已经超出全文预算，5–6 章通常更好"。
2. **代码级长度闸** —— `_section_word_cap()` + `_prose_word_count()`，
   接在既有的 web_search / figure / waterfall / claim 门禁**之后**（放最后是刻意的：
   上面每一条都是"写错了"，这一条只是"写长了"，压缩绝不能抢占纠错的重试次数）。
   超限触发**一轮** condense，prompt 明确列出该删什么（图后复述、重复表述、
   铺垫句、超 6 行的表格）和**不许删什么**（数字、图表、引用、结论）。
   统计口径：排除 `[[exhibit]]` 块内的 JSON，**表格里的字计入** ——
   否则把正文搬进表格就能过关。
3. **模型看到的数字 = 闸门执行的数字** —— 预算写进 system prompt 末尾的
   「本章篇幅预算」，与门禁取自同一个 `_section_word_cap()`。

**回放验证**（拿出事的那份报告跑新闸门）：

```
Executive Summary      1305 词 / 上限  550  -> 拒收压缩
Methodology            1694 词 / 上限 1000  -> 拒收压缩
Situation Assessment   1719 词 / 上限 1000  -> 拒收压缩
Core Findings          1406 词 / 上限 1000  -> 拒收压缩
Scenario Analysis      2303 词 / 上限 1100  -> 拒收压缩
Implications           1667 词 / 上限 1000  -> 拒收压缩
合计（叙述层）        10094 词
```

六章全部会被拦下。按 condense 目标（上限 ×0.85）压完约 **4,800 词**，
正好落在 4,500–5,500 的预算内。

**仍需注意**：校准表、provenance、口径说明这些**可信度资产**不该被删。
condense prompt 已明令"不要靠删数字/删图/删引用达标"，但把它们**下沉为附录**
这件事还没做 —— 目前它们仍占用叙述层预算。这是砍长度最可能误伤可信度的地方，
下次跑完要专门看一眼。

---

## 4. 世界图节点带中文后缀 —— 代码 bug

### 证据

[workflow_nodes.py:1272](../backend/app/services/workflow_nodes.py#L1272)：

```python
nodes.append({
    "id": hid, "name": n.get("name"), "labels": labels, "core": auth >= 4,
    "summary": f"{n.get('role') or ''} · 权威{auth} 影响力{n.get('influence')}",
})
```

硬编码中文，拼在**每一个**世界图节点的 summary 上。用户在 Causal Graph 看到的是：

> **Abu Dhabi Department of Health (DoH)**
> Sets DRG base rates, severity weights, and reimbursement rules… **· 权威5 影响力5**

**量化**：整个 share bundle 的中文字符共 90 个，
**100% 集中在 `agents.graphData.nodes[].summary`**。`report_markdown` 里中文字符为 **0**。

### 为什么是 100% 命中，不是偶发

Zep 已关闭，`handle_graph_construction` 不会产出真实图谱，
所以图谱**永远**走 `_synthesize_graph_from_world()` 这条合成路径
（节点 id 带 `w:` 前缀，本次即 `w:doh`、`w:reem_hospital`）。
中文后缀正好在这个函数里 —— **每一次运行都有**。

### 修复（已完成）

改成 `Authority {auth} · Influence {infl}`。顺带把 `influence` 也补了 `or 0` 兜底 ——
原写法在字段缺失时会渲染出字面量 `影响力None`。

---

## 5. 未触发但仍在的两颗雷

本次运行没炸，但机制仍在，随时会复现。

### 5.1 采访提问仍带中文前缀

[simulation.py:26](../backend/app/api/simulation.py#L26)：

```python
INTERVIEW_PROMPT_PREFIX = "结合你的人设、所有的过往记忆与行动，不调用任何工具直接用文本回复我："
```

在三个调用点被拼到每一次 agent 采访提问的最前面：
[2293](../backend/app/api/simulation.py#L2293) / [2431](../backend/app/api/simulation.py#L2431) / [2535](../backend/app/api/simulation.py#L2535)。

DeepSeek 跟着最近一条用户消息的语言走 → agent 用中文回答 → `[SIM]` 引语是中文 →
章节写手看到满屏中文工具输出 → **整章用中文写** → 用中文语境的机构词
（"卫生部门"而不是该国真实的 Ministry of Health）。

[zep_tools.py:1586](../backend/app/services/zep_tools.py#L1586) 的同名前缀**已经改成英文**，
还专门写了 `7. Write ALL answers in ENGLISH`。
commit `1991aea`（"unify all generated output to English unconditionally"）改了那一处，
**漏了 API 层这一处**，而 API 层的中文前缀拼在最外面。

**历史证据**：`proj_0ad8923a078a`（新加坡 / Taylor Swift）的 `05c_report.md`
含"卫生部门"，出现在 `[SIM]` 采访引语与其下的表格中。

### 5.2 英译兜底会被 max_tokens 截断，然后原样发出

[report_agent.py:4088](../backend/app/services/report_agent.py#L4088) 有"检测到中文就整章回译"的兜底，
但 `max_tokens=8192`，且 [4111 行](../backend/app/services/report_agent.py#L4111) 规定
"译文短于原文一半 → 判定被截断 → 原样发出"。

整章一万多字符正好触发截断 —— **越是整章中文的越修不了**。

**量化**：近 60 份报告中 **5 份正文带中文**（最严重两份 4,776 / 4,326 个中文字符），
**1 份图表 JSON 带中文**（exhibit 块被 `_PROTECTED_BLOCK_RE` 保护，翻译器根本不碰）。

### 修复（已完成）

- **5.1**：API 层前缀换成英文，与 zep_tools 版本对齐（虚构框架声明 + 不调工具 +
  `Write your answer in ENGLISH`）。
  查证补充：`zep_tools` 是**直接调 `SimulationRunner`**、不走这三个 HTTP 端点的，
  所以报告链路当时没被这个前缀污染 —— 但 API 路径会，雷是实的。

- **5.2**：改成**分块回译**，不是加大 `max_tokens`。
  `max_tokens` 是模型侧上限，加大无效 —— 一整章 10k+ 字符**物理上回不来**，
  于是必然触发截断守卫、原样发出中文。守卫是对的，请求本身不可能完成。
  现在 `_split_for_english_repair()` 按空行切成 ≤6,000 字符的块
  （只在空行处切，表格/列表/占位符绝不会被腰斩；单段超长时整段返回，
  宁可留一段中文也不能切坏整章的 markdown），逐块翻译，
  **三道守卫下沉到块级** —— 某块翻车只损失那一段，不再让整章回退。
  已英文的块直接跳过，不浪费调用。

---

## 附：修复顺序与验证方法

**已完成**（2026-09-01，dev 分支，未提交，后端 **981 passed**）：
#4 → #5.1 → #5.2 → #1 A–E → #3 → #2 全部五项。

改动文件：

```
backend/app/api/workflow.py                 A：countries 进 /analyze-topic 响应 + 从结构反推
backend/app/api/report.py                   countries 进 ReportAgent
backend/app/api/simulation.py               5.1：中文采访前缀 → 英文
backend/app/services/workflow_nodes.py      #4 中文后缀；ctx.countries；报告层不再读世界文件
backend/app/services/workflow_executor.py   B：step-0 兜底 seed
backend/app/services/report_fact_sheet.py   E：jurisdiction/is_proxy；#2 锚点+类型+range 校验
backend/app/services/report_agent.py        D：跨币种闸门；#3 篇幅预算；5.2 分块回译
src/screens/studio.js                       A：countries 进 topicAnalysis（关键的第二处）
backend/app/services/data_adapter.py         #5：quality_audit 进 bundle；顺带修 outline=None 崩溃
src/lib/project_client.js                   #5：qualityAudit 进前端 report 对象
backend/tests/test_report_calibration_guards.py   新增 25 项
backend/tests/test_report_fact_sheet.py           更新 + 新增 3 项
backend/tests/test_unsourced_population_claim.py  解除对源码标点的脆弱断言
```

**验证方法**：同一场景 pre/post 对跑，用并行 read agent 做 diff。
关键指标：

- **#1**：报告内 `CMS`/`Medicare` 出现次数；每条 baseline_fact 是否带 `jurisdiction`；
  校准表里跨币种的行是否写成 `not quantifiable` 或已换算
- **#2**：`consistency_audit.json` 的 high 级条数与 `applied` 比例
  （确定性闸门上限已由 18.7% → 42.0%，实际 applied 率看 LLM 重写通过多少）
- **#3**：逐章词数是否落进预算表；日志里 `over the N cap (condense pass spent)`
  的告警条数应接近 0
- **#4 / #5**：report + bundle 全量中文字符数应为 **0**；
  日志里 `English repair kept N/M chunk(s) untranslated` 应为空

---

## 验证记录

两轮真机验证，每轮都改出了新东西。**没有一轮是"跑一次确认通过"** —— 都是修完再暴露下一层。

| | 领导原始 `proj_a19a9b1c1e4f` | 验证 1 `proj_1f6a97f4da7a` | 验证 2 `proj_2727b3d58a61` |
|---|---|---|---|
| 全文词数（叙述层） | 10,410 | 8,436 | **6,445** |
| 执行摘要 | 1,357 | 775 | **670**（上限 550） |
| 表格行数 | 80 | 34 | 39 |
| 全链路中文字符 | 90 | **0** | **0** |
| 审计条数 | 44（中位） | 64 | **19 → 11** |
| 其中不重复 | — | **1** | **19** |
| 能锚定 | — | **0** | **18/19** |
| autofix 成功 | 3.7%（历史） | 1/64 = 1.6% | **9/19 = 47%** |
| `quality_audit` 到前端 | 无此功能 | `null`（bug） | **✅** |

> 两次验证都是**美国**场景（`countries: ['United States']`，structure 全是 CMS / MedPAC / CBO / AHA，
> 人口池 `us_pums_2023_5yr`）。所以报告引用 CMS 数据是**正确的**，不是缺陷 ——
> **问题 1 的跨国漂移这两轮都没被触发，仍未获得真机验证。**
> 要验它必须跑一个 structure 是非美国机构的场景。

### 验证 1 暴露的三件事（已修）

1. **`get_report()` 逐字段重建 `Report`，丢掉新字段。**
   `meta.json` 里 `quality_audit` 完全正确，但 `GET /api/report/<id>` 返回的是重建对象 → 前端拿到 `null`。
   **这和 `studio.js` 重建 `topicAnalysis` 丢掉 `countries` 是同一个坑，一天内撞了两次。**
   两处都加了注释警告：往这两个类加字段，**重建处也必须加**。

2. **审计 79% 是重复的。** 全量复查 69 份：2,873 条 → 去重后 601 条。
   一次运行 64 条里只有 5 个不同 problem、1 条引语 —— 模型自我复读。
   **所以本文档最初写的"每份 44 处矛盾"是被复读放大的数字。**
   而且 autofix 每份要在重复项上白烧 60 多次 LLM 调用。已加 `_dedupe_issues()`。

3. **6/7 章走 `reached max iterations, forcing generation`，绕过全部验收闸门。**
   这是最严重的一条：篇幅看起来"被无视"，其实是根本没被问到 ——
   web_search / figure / waterfall / claim / 跨币种**全部**在这条路径上失效。
   我新加的跨币种闸门在这种运行上永远不会触发。
   已加**强制出口 salvage 补救**（只跑不需要新研究的两项：篇幅 + 跨币种），
   并让压缩重试不再吃掉最后两次迭代（否则等于拿"长"换"完全不受检"）。

### 验证 2 暴露的三件事（已修）

1. **salvage 触发了但几乎不压缩**：1154→1149、1319→1291、650→**650**。
   原因是它复用了章节自己的 system prompt —— 那份 prompt 的职责是让章节**更丰富**
   （至少 1 图 / 1–2 表 / 2–3 引语 / 2–3 类视觉元素 + 整套写作指南），
   拿它去要求"砍掉 20%"是让模型自相矛盾，模型的解法就是**什么都不做**。
   改成专用的 `_CONDENSE_SYSTEM`（单一职责 + 明说字数是被测量的硬要求），最多两轮，
   第二轮把上一轮的实测词数回灌给模型。

2. **验收逻辑有 bug（我引入的）**：`or` 分支让"一个字没减"也判成 applied ——
   650→650 那次就是这么过的。改成必须减少 ≥5%，或确实修掉了跨币种缺陷。

3. **8/19 条 finding 根本不是缺陷**，suggestion 全是 `"No issue."`，
   problem 写着 "This matches the fact sheet. No conflict."。
   既有的 `_NO_CHANGE_SUGGESTION_RE` 只认 "no change needed / none / n/a"，漏了这种写法，
   于是它们被当成 high 级缺陷计数、各烧一次 autofix 调用 ——
   **而且现在这个数字要展示给读者看，等于告诉客户"19 处数字缺陷"而实际是 11 处。**
   已扩展正则并在审计阶段直接过滤。

   全语料实测：**2,892 条 → 513 条真实缺陷（去掉 82% 的虚高）**。

### 验证 3–5（越南 / 阿布扎比场景）

**问题 1 彻底验证通过。** 两个地区、两个领域，各跑两次：

| | 领导原始（阿布扎比） | 阿布扎比复跑 | 越南 |
|---|---|---|---|
| CMS / Medicare / MS-DRG | 18 / 7 / 3 | **0** | **0** |
| 本地指称 | `Abu Dhabi` 3 | `Abu Dhabi` 19、`AED` 93 | `Vietnam` 15–24 |
| baseline_facts 带 jurisdiction | 无此字段 | 4/4 | 6/6、9/9 |
| 跨币种零偏差行 | 1 | 0 | 0 |

越南那次的 baseline_facts 是真的本地数据（MOIT 电价 2,204 VND/kWh、22kV 峰谷 3,398 / 1,190、WRI 制造业 GDP 占比），不是贴标签的美国数字。

**两条从未跑通的路径首次触发：**
- `is_proxy: true` 第一次出现（`us_tariff_impact`，明写 "used as proxy"）—— E 的产品口径验证完毕；
- `exhibit_contradictions()` 在生产环境首次命中（`shift-production trigger` 一张图 2500、另一张 2800），**这是 LLM 审计漏掉、代码抓住的缺陷**。

**审计噪声清理生效**：19 条（8 条 "No issue."）→ 现在每次 1–11 条，全部不重复、全部可锚定、0 条噪声。

### 篇幅：结案

轨迹 **10,410 → 8,436 → 6,445 → 6,144 → 6,952 → 6,898 → 5,902**（−43%），首次落进 6,000 硬上限。

**结论：这个模型不会删自己写过的字。** 四种设计、四轮验证：

| 做法 | 效果 |
|---|---|
| 对话内压缩重试 | 一次 −18%，其余 ~0 |
| 专用压缩 prompt（整章） | 0–2% |
| 只看散文 + 遮蔽 + 数字目标 | 1–5% |
| 以上任一 + 第二轮 | **恒为 0** |

最后一次它拿到的指令是"你有 1,089 词，删掉 453"，它删了 **11 个**；最终一轮三次全是 0（1129→1129、1156→1156、682→682）。

**有效的是写之前给预算：**
- 执行摘要在写时预算下 1,357 → 664；
- 唯一拿到强制出口新预算指令的章节：963 / 上限 1,100，达标。

所以后置压缩机制**已整体删除**（`_CONDENSE_SYSTEM` + `_protect_for_condense`，约 3,900 字符），强制出口的 salvage 收窄为**只修跨币种缺陷**——那是可信度问题，不是篇幅问题。长度改由三处写时约束负责：章节 prompt、ReACT 循环里的"重写"式拒收、`_react_force_final_msg()`。

**还修了一个我自己的预算算术错误**：分章上限在 7 章时之和为 6,650，超过全文 6,000 硬上限 —— 两个预算自相矛盾，模型不可能同时满足。章节数已收到 5–6 章（6 章 = 5,650，装得下），并把这个算术写进 prompt。这一项是 6,898 → 5,902 的主要来源。

### 仍未收敛

- **篇幅还差最后一段**：5,902 vs 目标 4,500–5,500，超 7%。执行摘要 699 / 550 是比例上最差的。
  再往下要么给 Methodology 更实际的额度（它要装校准表 + provenance + 口径定义），
  要么接受 ~5,900。**不建议再动压缩机制。**
- 迭代预算：`.env` 的 `REPORT_AGENT_MAX_TOOL_CALLS=3` → `max_iterations=6`，
  而 `min_tool_calls=3` 吃掉前三次，**五道闸门只能抢剩下的 1–2 个槽位**。
  长度闸门尚可（写时约束已接管），受伤的是 figure / waterfall / claim / 跨币种这四道正确性闸门。
  建议调回默认 5，代价是每份报告多 3–5 分钟。

---

*v2 · 2026-09 · 诊断基于 `proj_a19a9b1c1e4f` / run `94995b7740af`；
验证基于 `proj_1f6a97f4da7a`、`proj_2727b3d58a61`；
横比语料 69 份审计 / 77 份世界模型 / 120 份报告*
