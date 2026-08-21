# 观测台 · 设计与执行计划（v1 · 2026-08-17）

> 本文档供决策。**尚未动任何代码。**
>
> 定位：studio 的一个新 tab，**正式模块**，不是 demo，也不是内部调试面板。

---

## 〇、一句话

把仿真运行时真正发生的事——每次推理、每个被读取的属性、每次工具调用、
以及**属性缺失时走了哪条回退路径**——变成客户看得懂、并且能当作购买依据的证据。

---

## 一、为什么做（老板原话的拆解）

> "你怎么展示这套东西，全都是虚。"

这句话是需求的全部。客户凭什么相信我们在跑多智能体推理，而不是套了个壳调大模型？
现在拿不出证据。观测台就是那份证据，所以它有两个不同寻常的约束：

1. **它是卖点，不是工具。** 受众是买方的技术评估人，不是我们自己。
   界面必须让一个没读过我们代码的人在三十秒内看懂"这套东西确实在做事"。
2. **它必须暴露后端。** 前台展示得再好看都不算数——要给人看的恰恰是引擎内部。

老板点名要看的四件事：

| 原话 | 技术含义 |
|---|---|
| 推理过程 | 每次 LLM 调用的输入 / 输出 / 模型 / 耗时 / token |
| 每一步走的哪个属性 | Agent 决策时读了 authority / information_boundary / listens_to 里的哪几个 |
| 调用了哪些方法 | 工具调用、检索、人口池采样 |
| **没有这个属性他会返回什么** | 回退路径——见第四节，这条是差异化所在 |

---

## 二、现状盘点

### 已经有的

| 数据 | 落点 |
|---|---|
| Agent 动作流（谁 / 第几轮 / 做了什么 / 成败） | `04e_actions.jsonl` |
| 轮次进度、百分比 | `04d_run_status_detail.json` |
| Agent 属性表（authority / influence / information_boundary / listens_to） | `00_population.json` |
| 工作流 DAG | `01_workflow_dag.json` |
| 人物档案与 persona prompt | `03d_profiles.json` |

### 缺的（**主要工作量在这里**）

| 数据 | 现状 |
|---|---|
| **LLM 调用记录** | `llm_client.py` 里只有两行 `logger.warning`，一次调用都没留痕 |
| **属性来源标记** | agent 属性上没有任何"观测 / 估计"标记 |
| **工具 / 方法调用** | 完全没有 |
| **回退路径** | 完全没有 |
| **报告结论 → 产出它的 agent 与调用** | 链路是断的 |

**结论：这主要不是缺界面，是缺数据。**
直接照着 `04e_actions.jsonl` 做面板，客户看到的是若干条帖子加一个进度条——
恰好还是老板说的"虚"。

---

## 三、核心设计：事件模型（v2 · 界面验证后修订）

> **v1 → v2 变更说明**：v1 的模型是纸上推的一棵扁平 span 树。观测台界面先用
> 重建的 demo trace 做了出来，暴露出三处 v1 采不到、但界面必须消费的数据。
> **如果照 v1 埋点，采出来的数据这个界面用不了。** 以下是修订后的版本。

### 3.1 事件流（保留 v1，微调）

一条 trace = 一次运行。事件同构、扁平、用 `p` 串成树——这样才能**追加写、
断点续读、在子进程里产生**（见第五节）。

```jsonc
{
  "t": 1723800000.123,   // 时间戳
  "id": "ev_7f3a",
  "p":  "ev_7f39",       // 父事件
  "k":  "llm",           // 种类
  "n":  "chat_json",
  "ag": 9,               // agent_id，可空
  "r":  0,               // 轮次，可空
  "ms": 1234,
  "ok": true,
  "d":  { }              // 种类相关载荷
}
```

| `k` | `d` 关键字段 |
|---|---|
| `node` | node_id, 输入输出摘要 |
| `agent_step` | **`attrs_read`**（本次读了哪些属性及其来源） |
| `llm` | model, tin/tout, cost, **`input`/`output` 必须是对象不是字符串** |
| `tool` | tool, args, result 摘要 |
| `sample` | country, tier(deep/structural), observed[], estimated[] |
| `fallback` | want, strategy, tag=`LLM_ESTIMATED` |

**v2 修订**：`llm` 的 `input`/`output` 原计划存字符串。界面把它们渲染成结构化
JSON（`prompt / context / temperature / max_tokens / model`），对技术买家来说
看到真实请求体比看一段散文更有说服力。埋点时直接存对象。

### 3.2 【新增】阶段聚合 `stages[]`

v1 完全没有这一层，而它是界面的主干——观测台是围绕产品自己的 5 个阶段
（studio 顶部 `Task Progress N/5`）组织的，不是围绕 span 树。

```jsonc
{
  "i": 4, "slug": "simulate", "name": "Run the Simulation",
  "nodes": [{ "n": "Simulate Optimistic…", "ms": 8950 }],
  "calls": { "llm": 290, "tool": 88, "decisions": 290, "gaps": 142 },
  "inputs":  ["Personas + the world"],
  "outputs": [{ "f": "04e_actions.jsonl", "d": "每个机构每轮的每个决策", "kb": 238 }],
  "workstream": [ /* 见 3.3 */ ],
  "content":    [ /* 见 3.4 */ ]
}
```

`STAGES` 的定义必须和 `src/screens/studio.js` 里的那份**逐字一致**，否则两个
界面会在描述两条不同的流水线。

### 3.3 【新增】workstream —— 这一步按顺序做了什么

**界面最有价值的一栏，也是当前数据最少的一栏。** 它不是"产出了什么"（结果），
而是"做了什么"（过程）：

```jsonc
{ "t": 8.662, "kind": "selected",
  "title": "Governance Agent ranked organizations by causal control",
  "detail": "Reduced 116 candidates to 6 core institutions" }
```

事件分类法（**v1 完全没有**，界面已在用，含图例）：

| kind | 含义 |
|---|---|
| `reason` | 模型被要求做判断 |
| `tool` | 某个方法/查询执行了 |
| `selected` | 候选被收敛（n 个 → 保留 m 个） |
| `recovered` | 发现缺口、补上、并打标 |
| `state` | 产物落盘到运行目录 |

**这是 P1 的核心产出。** 现在 demo 里每站只有 3–4 条，全是从产物反推的；真埋点
之后才会有 `find_institutions() · 31 candidates returned` 这种粒度。

### 3.4 【新增】阶段产出内容 `content[]`

不是文件名和字节数（那是包装），是**里面的东西**：

```jsonc
{ "k": "Core organizations identified",
  "v": [{ "n": "Economic Development Board",
          "d": "Formulate and implement strategies to attract investments…" }] }
```

`n`/`d` 必须分成两个字段。早期版本用 `"名称 — 描述"` 一根字符串，界面无法分层
排版，六条并排就是一坨没有入口的灰字。

### 3.5 【新增】轮次聚合 `rounds[]`

`[{ "r": 9, "acts": 85, "gaps": 38, "calls": 85, "agents": 24 }]`

仿真站往下钻的第一层。

---

## 四、差异化：把"我们从不假装"变成实时可见

population pack 的第一条原则写着：

> Anything not sampled from a source is tagged `LLM_ESTIMATED` downstream
> and must stay distinguishable in the report.

**这条原则目前只活在文档里，没有落到运行时。**

观测台如果能做到——某个 agent 的年龄来自 UN WPP 真实交叉表、收入来自 ACS PUMS
真实个体记录、而"对稳定币的态度"是模型估计且已打标——那它就不只是"能看见过程"，
而是**实时证明了 population 页上那句话**。

界面上的落点：一个始终可见的**观测 / 估计配比**计数器。
这个数字是销售现场最有说服力的一秒钟，竞品的观测台顶多给你看一棵 trace 树。

> 注意反面：这个数字诚实的话通常不好看（大部分属性是估计的）。
> 但这正是 population 页已经选定的立场——**说实话本身就是卖点**。
> 不要为了数字好看去改口径，那会把唯一的差异化亲手拆掉。

---

## 五、埋点与传输

### 进程模型（决定了方案形态）

仿真跑在**独立子进程**里（`simulation_runner.py:221` 的 `subprocess.Popen`），
子进程靠往运行目录写文件把结果交回来（`actions.jsonl` 就是这么干的）。

所以观测事件必须走同一条路：**子进程追加写 JSONL，Web 进程尾读**。
不要引入消息队列——为一个模块加一个中间件不划算，而且 `actions.jsonl`
已经证明这条路可用。

### 埋点位置

| 位置 | 产出事件 | 改动量 |
|---|---|---|
| `utils/llm_client.py` | `llm` | **一个文件**。16 个调用方全部收在 `chat` / `chat_stream` / `chat_json` 三个方法里 |
| `services/population_pack.py` | `sample`, `fallback` | 中。tier 与 observed 集合它本来就知道，只是没往外吐 |
| `services/oasis_profile_generator.py` | `fallback` | 中。需要给每个属性盖来源戳 |
| agent 动作循环 | `agent_step`, `tool` | 大。需要显式记录"读了哪些属性" |

### 落盘

```
<run_dir>/06_trace.jsonl      追加式事件流，每行一个事件（约 200B）
<run_dir>/06_trace.blob       prompt / 响应全文，事件里存 offset+len 引用
```

拆两层是因为体积：prompt 动辄数 KB，塞进事件流会让尾读变慢。
事件流只留截断预览 + 引用，点开才按 offset 取全文。

### 接口

```
GET /api/project/<id>/trace?after=<byte_offset>
    → { events: [...], next: <offset>, done: bool }
```

尾读语义，和前端现有的 2 秒轮询（`pollRun` → `/api/workflow/run/<id>/status`）并行。
**不引入 SSE/WebSocket**：现有轮询已经在跑，加一条 channel 是纯增复杂度。

**副作用（正面）**：因为是文件，**回放是白送的**。
任何一个历史项目都能重新打开它的 trace ——销售演示时不必现场跑一次。

---

## 六、界面

tab 加在 `studio.js:4455` 的 `TABS` 数组里（加一项 + 一个 render 分支，机制现成）。

```
┌─ 顶部计数条 ──────────────────────────────────────────────┐
│  LLM 调用 1,284   token 3.1M   耗时 12m   观测/估计 31%/69% │
├───────────┬───────────────────────────────┬───────────────┤
│ 运行结构  │  事件流                       │  选中项详情   │
│           │                               │               │
│ 节点/轮次 │  按 agent 或按时间分组        │  prompt 全文  │
│ 可折叠    │  六种事件用形状区分           │  响应全文     │
│           │  回退事件高亮                 │  属性来源表   │
└───────────┴───────────────────────────────┴───────────────┘
```

设计要求（因为受众是买方而不是我们）：

- **默认不展示原始 JSON。** 日志观感等于"没做产品"。
- **六种事件必须一眼可分**，靠形状和位置，不靠颜色堆叠。
- **回退事件是主角**，不是异常。它证明系统知道自己不知道什么。
- 视觉语言沿用 studio 现有的（编辑式发丝线网格，不用圆角卡片和药丸）。

---

## 七、分期

| 期 | 内容 | 产出 |
|---|---|---|
| **P1** ✅ 已完成 | 事件模型 + `LLMClient` 埋点 + trace 接口 + tab 骨架（事件流 + 计数条） | 能看见推理过程；一个文件的埋点撬动 16 个调用方 |
| **P2** | `sample` / `fallback` + 属性来源戳 + 观测/估计配比 | **差异化成立**，销售可用 |
| **P3** | `agent_step.attrs_read` + `tool` | 老板四问全部覆盖 |
| **P4** | 报告结论 ↔ trace 双向跳转 | 从一句结论追到产出它的调用 |

P1+P2 是"能拿出去讲"的最小集合。P3 工作量最大（要改 agent 循环），P4 依赖前三期。

### P1 落地记录（2026-08-21）

| 件 | 文件 |
|---|---|
| trace 写入器（JSONL + blob 溢出 + 并发安全） | `backend/app/utils/trace.py` |
| `LLMClient.chat` 埋点 | `backend/app/utils/llm_client.py` |
| 阶段生命周期 + `LOKA_RUN_DIR` | `backend/app/services/workflow_executor.py` |
| 尾读接口 `GET /<pid>/trace?after=` + `/trace/blob` | `backend/app/api/project.py` |
| 轮询客户端（1s 活跃 / 4s 空闲退避） | `src/lib/trace_client.js` |
| 事件流 → 界面结构的折叠 `traceFromEvents()` | `src/components/observatory.js` |
| 实时/回放双数据源切换 | `src/screens/studio.js` |

**为什么按 `tool` 而不是 `node_id` 归站。** `WorkflowNode.id` 由 Manager Agent
每次运行现编（模型里只约束了 `^[a-z0-9_]+$`），同一个问题跑两次 id 就不一样；
`tool` 受 `AVAILABLE_TOOLS` 校验，是唯一稳定的把手。`LIVE_STAGES` 覆盖了全部 9
个工具，漏一个的后果是那一站整场停在 `queued` 且没有任何报错。

**四态取代了写死的 `complete`。** 站卡状态、进度条、聚焦徽章、Run health、
Pipeline N/5 原先全是常量。只要观测台指向一次进行中的运行，这些就全是假的。
现在一律由 `stage_start` / `stage_end.ok` 推出 `queued / running / complete /
failed`，其中 `failed` 这一态界面此前完全不存在。

同期删掉的三处"零值当事实"：实时流没有价格 → 不再打印 `$0.0000`；报告还没写出来
→ 不再说"0 sections"；进度条不再恒为 `width:100%`（running 用不定长扫动，因为
executor 只在节点结束时才报时长，中途没有诚实的百分比可填）。

**尚未接上：** 阶段产物内容 `content[]`（3.4 节）实时下为空——产物文件要等该阶段
写完才存在。回放态仍走 demo trace 的重建内容。

---

## 八、风险与待定

1. **体积**。配置允许到 2000 agents × 10 轮，最坏情况几万条事件。
   需要定上限与采样策略（建议：`llm` 事件全留，`agent_step` 超过阈值后按 agent 抽样）。
   实测现有项目 `actions.jsonl` 只有 20 行，真实规模远小于上限，但不能按现状设计。
2. **子进程崩溃时 trace 截断**。文件是追加写的，截断部分仍可读，但要在界面上明确
   标出"运行中断于此"，而不是让它看起来像正常结束。
3. **敏感信息**。prompt 全文里有客户上传材料的内容。分享链接（share token）下
   是否开放 trace，需要产品决定——**默认建议关闭**。
4. **待定：观测/估计配比的口径**。按属性数算，还是按被实际读取的属性次数算？
   两者数字差很多。建议按后者（更诚实），但要和老板确认对外怎么讲。

---

## 九、和 Langfuse 的关系

看过它 v3.82 的 trace 界面实物后的结论：**值得抄形状，不能拿来当观测台。**

### 值得抄的

| 它的做法 | 我们怎么用 |
|---|---|
| span 树（根节点 → retrieval → embedding/vector-store，各带耗时与子树成本汇总） | 验证了第三节事件模型的形状是对的：`p` 串树 + `ms` + token + cost |
| token 记法 `1301 → 291 (Σ 1592)` | 输入→输出，括号内子树合计。比分列两个数直观，直接采用 |
| `Release: <git sha>` 绑定一次运行到引擎提交 | **强烈建议采用**。"这份报告由 X 版本引擎产出"在客户 DD 场景里是硬证据 |

### 为什么它当不了那个观测台

**一、受众不对。** 它的界面满屏 trace id、JSON、`DEBUG` 标签、精确到小数点后六位的成本。
买方的技术评估人能读懂，但读完的结论是"他们接了一个标准可观测性厂商"，
不是"这套引擎在做别人做不了的事"。老板要的恰恰是后者。

**二、老板四问它答不了一半。**

| 要看的 | Langfuse |
|---|---|
| 推理过程 | ✅ 强项 |
| 调用了哪些方法 | ✅ span 即是 |
| **每一步走的哪个属性** | ❌ 非 LLM 概念，只能塞进 `metadata` 的 JSON |
| **属性缺失时返回什么** | ❌ 同上 |

后两问是**我们的领域概念**，不是通用 LLM 概念。塞进 `metadata` 当然存得下，
但存进去就是一坨要人自己读的 JSON，而不是界面上那个"观测 31% / 估计 69%"的计数器——
第四节说的差异化正是死在这一步。

**三、工程现实。** 自托管要拖 ClickHouse 那一套（我们现在是单机 docker compose）；
云版在欧美而服务器在国内，SDK 异步上报超时会静默丢数据。

### 结论

埋点自己做（反正全收在一个 `LLMClient` 里），观测台自己设计。
Langfuse 后续可作为**内部排障的旁路**接入，与产品路径无关。
