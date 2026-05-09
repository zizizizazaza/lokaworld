6 个阶段详解
按 workflow_planner.py 默认 DAG 的顺序：

1. stakeholder_expansion — Identify Stakeholders（识别利益相关方）
做什么：把抽象的 scenario（"评估 BTC 未来"）展开成一组具体的利益相关方群体。

怎么做（stakeholder_expander.py）：

启动 10 个并行 LLM 调用（"axes" — 不同视角）
每个 axis 让 LLM 列出该角度的 stakeholder（如"金融机构 axis" → [JPMorgan, BlackRock, Coinbase...]）
合并去重，输出 stakeholder 列表
产出：[(name, summary), ...] 每个 stakeholder 一行描述

耗时：~1-2 分钟（10 个并行 LLM call，最慢的那个决定时间）

2. ontology_generation — Build Domain Ontology（构建本体）
做什么：从 stakeholder 列表抽象出领域本体（entity types + relations）。这是 KG 的"schema"。

怎么做（ontology_generator.py）：

用 1 次 LLM call，提示词："给定这些 stakeholder，归纳出 entity types 和它们之间的 relation types"
输出 JSON 结构：

{
  "entity_types": [
    {"name": "Exchange", "color": "#xxx", "description": "..."},
    {"name": "MiningPool", ...}
  ],
  "edge_types": [
    {"from": "Exchange", "to": "Regulator", "label": "REGULATED_BY"},
    ...
  ]
}
产出：00_ontology.json

耗时：~30-60 秒（1 次 LLM）

3. profile_generation — Generate Agent Profiles（生成 Agent 人设）
做什么：把抽象的"5 个 entity types" 实例化成N 个有血有肉的 agent profile。

怎么做（oasis_profile_generator.py）：

用 ontology entity types 作为模板（lite 路径用 stub 5 个 per type）
Amplification：把"Exchange" 模板放大成多个具体实例 ×AMPLIFY_SEGMENTS（不同国家 + 标签）
每个 agent 一次 LLM call 生成：bio + persona + 兴趣话题 + 性格 + 年龄 + 职业 + 国家
输出 200/20/任意数量的 OASIS Profile，符合 OASIS 仿真器的格式
产出：03d_profiles.json（含 N 个 profile）+ Reddit/Twitter 用户表

耗时：N agent × 单次 ~1s = agent_count × 1s（多 endpoint LLM Pool 时并行）

20 agent ~30s
200 agent ~3-4 分钟
4. simulation_run — Run Multi-Agent Simulation（多智能体仿真）
做什么：跑 OASIS 社交模拟器，让 agent 在 Twitter / Reddit 平台上交互 N 轮。

怎么做（scripts/run_parallel_simulation.py）：

起一个独立 Python 子进程跑 OASIS
每轮：每个 agent 看到自己 timeline，决定一个动作（发帖/评论/转发/点赞/关注/搜索...）
每个 agent 的决策 = 1 次 LLM call（基于 persona + 当前 timeline 上下文）
总 LLM call 数 = rounds × agents × 平均每轮活跃比例（约 0.3-0.5）
把所有动作按时间顺序写到 04e_actions.jsonl
产出：04e_actions.jsonl（一行一个动作 record）

耗时：最大可变成本

1 round × 5 agents = ~10-15 个动作 = ~1 分钟
10 round × 200 agents = ~600-1000 个动作 = ~10-20 分钟
100 round × 1000 agents = ~30000+ 动作 = 数小时
5. chart_aggregation — Aggregate Charts（图表聚合）
做什么：把 jsonl 里的几千条 action 用关键词匹配聚合成 5 张图的数据。

怎么做（chart_aggregator.py）：

GDP 图：每轮活动量 → 经济活跃度代理
Industry 图：动作文本里出现的行业关键词出现次数
Heatmap：地理位置关键词 × bucket
Flow 图：国家关键词流向
Sentiment 图：positive/negative 词频按轮统计
全部纯 Python 字符串处理，无 LLM 调用
产出：5 个 chart 的 JSON dict

耗时：< 5 秒（数据量大也最多十几秒）

6. report_generation — Compose Report（生成报告）
做什么：ReportAgent 写一份咨询风格的 6 节中文报告。

怎么做（report_agent.py）：

Stage 1：用 1 次 LLM call 设计报告大纲（6 节固定模板：Executive / Situation / Findings / Scenario / Risk / Recommendations）
Stage 2：每节用 ReAct 循环：
LLM 调用 4 个工具（quick_search / panorama_search / insight_forge / interview_agents）从 simulation 数据里捞证据
每节最多 5 次工具调用 + 最终生成段落
嵌入 [[chart:gdp]] 占位符
Stage 3：组装完整 markdown，存盘
产出：05c_report.md + 05b_report.json

耗时：~5-7 分钟（每节平均 1 分钟，6 节并行节省点时间）

时间分布速查
配置	Stages 1-3（setup）	Stage 4（sim）	Stages 5-6（output）	总计
5 agent × 1 round	~3 分钟	~30 秒	~5 分钟	~8.5 分钟
20 × 3	~3.5 分钟	~1 分钟	~5 分钟	~9.5 分钟
50 × 5	~4 分钟	~3 分钟	~5 分钟	~12 分钟
200 × 10（默认）	~5 分钟	~10 分钟	~6 分钟	~21 分钟
1000 × 50	~10 分钟	~50+ 分钟	~7 分钟	~70 分钟
现在你可以做的最快测试
rounds=1 / agents=5（拖滑块到最小）→ ~8 分钟跑完整 pipeline，验证：

✅ DAG 规划正确
✅ ontology 生成
✅ profile 数据结构
✅ simulation 能跑通（哪怕只有几个动作）
✅ 报告生成
❌ 不能验证：sentiment 时序、agent 行为涌现、群体共识
核心 setup（前 3 阶段）+ 报告（最后 1 阶段）几乎不可压缩 —— 大约 8 分钟是地板。再短得砍 setup 阶段（比如跳过 ontology），但那就破坏 pipeline 完整性了。

要不要我刷新浏览器自己拖到最小试一下？或者继续修别的？