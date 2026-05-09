# Scenario 屏控件接通状态与规划

**最后更新**: 2026-05-08
**对应文件**: [src/screens/input.js](../src/screens/input.js)

---

## 当前接通状态总表

| # | 控件 | 接通后端 | 实际去向 | 改了有效果吗？ |
|---|---|:---:|---|:---:|
| 1 | **Your scenario** 文本框 | ✅ 真 | → `/api/workflow/plan` 的 `question` 字段 | ✅ |
| 2 | Starters 右侧 5 个示例 | ✅ 半真 | 点击只是把文本填进 textarea | ✅ |
| 3 | Time horizon (1w/2w/4w/12w/52w) | ⚠️ **本次接通** | → Manager Agent prompt + `time_horizon` DAG 字段 | ✅ |
| 4 | Confidence level (80/90/95/99%) | ⚠️ **本次接通** | → chart_aggregator 区间宽度系数 | ✅ |
| 5 | ☑ Auto-collect public data | ❌ 装饰 | 后端无 web search / RAG 路径 | ❌ |
| 6 | ☐ Upload my own data | ⚠️ **本次接通** | → `startPipelineMultipart` (multipart upload) | ✅ |
| 7 | **Simulation rounds** 滑块 | ✅ 真 | → `max_rounds` → simulation 节点 | ✅ |
| 8 | **Agent population** 滑块 | ✅ 真 | → `agent_count` → profile_generation 节点 | ✅ |
| 9 | Scenario mode (Single/Dual/Triple) | ❌ 装饰 | 仅切换 CSS class | ❌ |
| 10 | Economic models 5 个 chip | ❌ 装饰 | 仅 toggle CSS class | ❌ |
| 11 | Geographic scope | ❌ 静态文本 | HTML 写死 "Singapore + spillover" | ❌ |
| 12 | **Generate plan** 按钮 | ✅ 真 | 触发整个 plan 流程 | ✅ |

---

## 8 个假控件的产品意图与实现规划

按工程量排序。**1-3 已在本轮实现**，4-5 中等工作量，6-8 重型工程。

---

### 🟢 1. Time horizon（时间范围）

**控件**: select，5 个选项 `1w / 2w / 4w / 12w / 52w`
**当前**: ❌→ ✅ 本轮接通
**意图**: 告诉系统这次预测要看多远的未来。

**怎么用**:
- 影响 simulation 跑多少 round（4 周 ≈ 30 round；52 周 ≈ 365 round）
- 让 ReportAgent 在标题/摘要里写 "4-week outlook" 或 "annual forecast"
- chart_aggregator 横轴 label 用真实时间单位（"Week 1, Week 2..."）而不是 "R1, R2..."

**实现**:
- 前端 `onSubmit` 多带 `timeHorizon: "4w"` 参数
- 后端 `/api/workflow/plan` body schema 加 `time_horizon` 字段
- Manager Agent prompt 增加一条 "respect this time horizon" 规则
- chart_aggregator 接收 `time_horizon`，调整 bucket 标签

---

### 🟢 2. Confidence level（置信度）

**控件**: select，4 个选项 `80% / 90% / 95% / 99%`
**当前**: ❌→ ✅ 本轮接通
**意图**: 报告里数据区间的置信宽度。

**怎么用**:
- 现在 chart_aggregator 区间宽度写死 ±10%
- 应该让 80% → ±15%、99% → ±35% 之类的映射（基于 z-score 的简化版）
- Report 里 "GDP 增幅 1.2-2.5%" 这种区间宽度由 confidence 决定

**实现**:
- 前端 `onSubmit` 多带 `confidenceLevel: 80`
- 后端 chart_aggregator 接收 `confidence_level`，调整 `scale` / 区间系数
- ReportAgent prompt 也告知 confidence，让文字描述匹配

> **注**: 严肃实现需要 Monte Carlo 真实抽样分布。本轮做的是简化版（线性映射），先让控件不假装假数据。

---

### 🟢 3. Upload my own data（上传文件）

**控件**: checkbox + drop zone
**当前**: ❌→ ✅ 本轮接通
**意图**: 用户上传 PDF/CSV/XLSX 给 LLM 做 grounding（RAG 雏形）。

**怎么用**:
- 后端 [project_client.js startPipelineMultipart](../src/lib/project_client.js#L52-L67) 已存在，支持 multipart upload
- Stage 1 (ontology_generation) 把上传的文档当输入语料用
- Manager Agent 看到上传数据后会规划"基于用户文档"的 ontology 抽取

**实现**:
- 复用现有 `startPipelineMultipart`
- Scenario 屏 file input 真接上去
- 上传后展示文件名 + 大小，可删除
- 校验文件类型/大小（PDF/CSV/XLSX/JSON, ≤50MB）

> **注意**: 后端这条路径是 `/api/project/run` (老版 pipeline)，**不是** `/api/workflow/plan`（新版 DAG）。
> 当前实现：上传文件时走老路径；不上传时走新路径。

---

### 🟡 4. Auto-collect public data（自动抓取公开数据）

**控件**: checkbox（默认勾选）
**当前**: ❌ 装饰
**意图**: 让 agent 在 simulation 之前先抓真实公开数据（新闻、社交平台、维基、统计局），把这些事实塞进 agent 记忆，让讨论"贴近现实"而不是凭空。

**怎么用**:
- 在 stakeholder_expansion 之前加一个 `data_collection` 节点
- 调 web search API（Brave / Tavily / SerpAPI / Bing）+ news API（NewsAPI / RSS feeds）
- 收集到的 chunks 注入 stakeholder_expansion 和 profile_generation 的 LLM prompt
- 报告里增加 "References" 段落引用真实来源 URL

**实现**:
- 选一个 search API 提供商
- 写 collector 服务（参考现有 services/ 目录结构）
- 改 DAG: 在 stakeholder_expansion 前插入 data_collection 节点
- Manager Agent prompt 加上 "如果用户启用 auto_collect，规划时先放 data_collection 节点"

**预估**: 2-3 天（含 API 选型、key 申请、写 collector、改 prompt、测试）

---

### 🟡 5. Geographic scope（地理范围）

**控件**: 现在是写死的静态文本 "Singapore — primary; Malaysia · Indonesia ... — spillover"
**当前**: ❌ 静态文本，不是控件
**意图**: 让用户选 primary 区域 + spillover 区域，影响 simulation 用哪些国家/城市的人口画像。

**怎么用**:
- AMPLIFY_SEGMENTS（[oasis_profile_generator.py:857](../backend/app/services/oasis_profile_generator.py#L857)）现在写死 SG/MY/ID/TH/PH
- 应该按用户选择动态组装
- chart_aggregator 的 country/heatmap 关键词也按这个
- ReportAgent 的"Geographic Impact"段落使用真实选区

**实现**:
- 前端：把静态文本换成多选（primary 单选 + spillover 多选）
- 后端：`agent_count` 旁边加 `regions: { primary: 'SG', spillover: ['MY', 'ID'] }`
- AMPLIFY_SEGMENTS 改成动态生成（country code → 文化标签映射查表）
- keyword_extractor LLM 提示考虑用户选区

**预估**: 2-3 天

---

### 🔴 6. Scenario mode（情景模式：Single / Dual / Triple）

**控件**: 三选一 segmented control
**当前**: ❌ 装饰，仅切换 CSS class
**意图**: 让系统并行跑多条假设线（乐观/悲观/基准），最后报告做对比。

**怎么用**:
- **Single** = 1 条 simulation（现状）
- **Dual** = 2 条 simulation，外部条件不同（"如果 Fed 降息 vs 不降"）
- **Triple** = 加一个 base case

报告里 "Scenario Analysis" 章节用真实 simulation 数据对比，而不是 LLM 凭空写的"乐观情景"。

**实现**:
- 让 workflow_executor 支持 N 条并行 sim
- 每条 sim 有不同的"假设变量"（前端要让用户输入这些假设）
- chart_aggregator 输出每个 scenario 的独立分析
- ReportAgent prompt 改成"对比 N 个 scenario"

**成本警告**:
- N 套 OASIS 进程并行 → 内存翻 N 倍
- N 倍 LLM token 消耗
- 单进程 gunicorn 不能很好支持，需要先做横向扩展

**预估**: 1-2 周

---

### 🔴 7. Economic models（经济建模工具：IO / CGE / Monte Carlo / DSGE / VAR）

**控件**: 5 个 chip 多选
**当前**: ❌ 装饰，仅 toggle CSS class
**意图**: 把 agent 仿真行为聚合成宏观经济量化结果。

**5 种工具科普**:

| 工具 | 全称 | 学科水准 | 用途 |
|---|---|---|---|
| **Input-Output** | 投入产出表 | 本科级 | 算行业间联动（类似简单乘数） |
| **CGE** | Computable General Equilibrium | 硕博级 | 一般均衡建模，世行/IMF 用 |
| **Monte Carlo** | 抽样模拟 | 通用 | n=10,000 次抽样算置信区间 |
| **DSGE** | Dynamic Stochastic GE | 博士级 | 动态随机一般均衡，央行用 |
| **VAR / Bayesian** | Vector AutoRegression | 博士级 | 计量经济学时间序列 |

**怎么用**:
- agent 行为输出消费支出、投资意愿等微观信号
- 用 IO/CGE 把微观信号映射到 GDP / 行业产值
- Monte Carlo 在参数上抽样产生置信区间
- 报告生成时调用对应模型

**实现**:
- 这些都是博士级别建模工具
- Open-source 库参考: PYIO-MRIO（IO）、Sequential CGE、PyMC（贝叶斯）、Dynare（DSGE，Octave/MATLAB）
- 需要专业经济学背景对接到 agent 数据
- **最贵的一项** —— 不建议非投研团队碰

**预估**: 2-4 周（每种工具 1 周起）

---

### 🟡 8. Confidence level (严肃版，配合 Monte Carlo)

**控件**: 同 #2
**意图**: 不是简单 ±X%，而是从抽样分布算 80/90/95/99 分位。
**实现**: 依赖 #7 的 Monte Carlo 落地。本轮做简化版，等 Monte Carlo 真实做好后回头升级。

---

## 本轮（2026-05-08）实现细节

### 数据流

```
┌─────────────────────┐
│  Scenario 屏 input  │
│                     │
│ scenario (text)     │  ✅ 已有
│ agentCount (slider) │  ✅ 已有
│ maxRounds (slider)  │  ✅ 已有
│ timeHorizon (sel)   │  🆕 本轮
│ confidenceLevel(sel)│  🆕 本轮
│ uploadedFile (File) │  🆕 本轮
└──────────┬──────────┘
           │
           ▼
┌──────────────────────────────────┐
│ if (uploadedFile)                │
│   → /api/project/run multipart   │  老 pipeline，已有
│   带上 file + 其他参数            │
│ else                             │
│   → /api/workflow/plan JSON      │  新 DAG，已有
│   带上 time_horizon, confidence  │
└──────────────────────────────────┘
```

### 路由分叉

| 用户行为 | 走哪条路 |
|---|---|
| 不上传文件 → Generate plan | 新 DAG: `/api/workflow/plan` → `/api/workflow/run` |
| 上传文件 → Generate plan | 老 pipeline: `/api/project/run` (multipart) |

老 pipeline 直接跑 6 阶段流水线，没有 plan/run 拆分；新 DAG 有 Manager Agent 规划阶段。
两条路径最终都生成 `project_id`，前端显示一致。

### 修改清单

**前端**:
- [src/screens/input.js](../src/screens/input.js) — 读取 horizon / confidence / 上传文件，传给 onSubmit
- [src/main.js](../src/main.js) — `onSubmit` 接收新参数，分支选择路径
- [src/screens/plan.js](../src/screens/plan.js) — 接收新参数透传给 plan API
- [src/lib/workflow_client.js](../src/lib/workflow_client.js) — `planWorkflow` 接受 time_horizon, confidence_level

**后端**:
- [backend/app/api/workflow.py](../backend/app/api/workflow.py) `/plan` endpoint 接收 time_horizon / confidence_level
- [backend/app/services/workflow_planner.py](../backend/app/services/workflow_planner.py) — Manager Agent prompt 加 horizon/confidence
- [backend/app/services/chart_aggregator.py](../backend/app/services/chart_aggregator.py) — 用 confidence 调宽度，用 horizon 调横轴
