# 体验与叙事缺口 · 执行计划（2026-07-13）

> 背景：管线功能已通（分类→确认卡→动态轴→部门边界 agent→深度模拟→报告→benchmark），
> 但"外人看不懂、优势看不见"。本文档是逐条可执行的修复清单，按优先级排序。
> 运行成本高，每项先做静态验证，能合并进一次真实运行验收的合并。

## P0-1 确认卡叙事层（别人看不懂）
现状：Decision core / World roster 两块有标签了，但仍是术语。
改法：
- 卡片顶部加一句话产品叙事："LokaWorld 先圈定【谁决定结果】，再招募【整个世界】，
  然后让他们真实互动 N 轮" + 三步小图标（框定 → 扩张 → 模拟）。
- 每块右上角加 "?" tooltip，内容用类比（主演名单 / 群演招募方向）。
- Confirm & run 按钮下方预告接下来会看到什么（"接下来 2 分钟你会看到世界被搭建出来"）。
文件：src/screens/input.js（确认卡 markup）。

## P0-2 模拟过程要"看见优势"（决策核心在过程里隐身）
现状：时间线只有 topic_classified 一行提到结构；agent 生成有部门分节，但
"决策核心 vs 生态"的对比没有视觉表达；扩展轴在图谱里对应的是干系人环
（## 标题），但轴标题太长且用户认不出它就是轴。
改法：
- 时间线 stakeholder 阶段：每完成一条轴发一个事件行"AXIS 03 · Aviation ecosystem
  → 62 named stakeholders"（workflow_nodes 的 _parse_stakeholders 处按轴计数）。
- KG 内环节点（stakeholder roles）显示轴短名：generate_axes 提示词要求每条轴
  给 "ShortName: 详细描述（示例名）" 格式，## 标题取 ShortName（≤4 词）。
  frontend _liveAccToGraphData 的 role 节点即自动变短名。
- 决策核心的 agent 簇加视觉强调：department 在确认结构里的 → 节点描边橙色
  （agents.js buildKgFromCustomGraph 传 confirmed dept 名单，比对 a.department）。
文件：backend stakeholder_expander（轴格式）、workflow_nodes（轴完成事件）、
src/screens/agents.js（核心簇高亮）、live_timeline.js（AXIS 行）。

## P0-3 图谱回看一致性（已修一半）
已修：时间线加了不封顶归档 `_run_<id>.timeline.jsonl`，cursor=0 的回放走归档
（内存缓冲 5000 条丢头导致回看缺块的根因）。
待验收：跑一次 150×10，完成后对比模拟中/回看后的节点数（kg-node-count 应一致）。
注意：旧 run 没有归档文件，回看仍走截断缓冲，属预期。

## P1-4 主演/群演结果融合的可见化
机制（已实现，未展示）：主演部门 staff 和群演在同一个 OASIS 世界互动——
发帖/评论/关注互相影响；报告聚合全体行动，组织角度另有部门层级汇总指令。
改法：报告增加"Decision core positions"独立章节渲染（表格：部门×立场×依据行动数），
数据源 04c_actions.json 按 department 聚合；chart_aggregator 出一张
"核心部门态度演化"折线（轮次×部门情感）。
文件：report_agent（章节指令已有，需结构化输出）、chart_aggregator、report.js。

## P1-5 Benchmark 报告可读性（"一堆文字谁会看"）
改法（不重跑，纯渲染）：
- 报告 modal 顶部加 stat 条：从 forecast/verdict 提取 3-4 个大数字
  （预测值 / 真实值 / 误差 / 置信度校准）。
- 章节改手风琴（默认只展开 Executive Summary，其余点开）。
- Scenario Analysis 章节若含 牛/基/熊 三情景，解析成三列卡片。
- Process 标签的流水线回放加每步计数（150 agents / 10 rounds 已有，
  补 stakeholder 数、实体数——需 arena 采集时从 status/meta 带出，下轮跑生效）。
文件：src/screens/report-view.js、benchmark.js。

## P2-6 其他积压
- 案例 3/4 二选一题区分度低 → 下一批案例全部数值化 + 训练截止后事件。
- panel 引擎（org_panel/org_builder/templates）仅存于 arena 兼容路径，
  深度模式稳定后评估删除。
- ontology 类型菜单话题化已上线，验证多话题类型漂移是否消失。
