# ForecastBench Metaculus Q2 机器人

**建议只采纳一次检索后分开看历史基准和近期变化的做法。** Loka V2.8.2 可以用现有证据和调用预算实现。上游五路预测共享材料、重复使用模型，五份输出不能算作五个独立来源。直接引入的上游模块为零。

本地只读核对 [318499e，2025-06-15](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/README.md#L1-L20)。以下次数按源码推算，未运行上游、安装依赖或发出付费请求。

## 实际运行路径

[定时工作流](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/.github/workflows/run-bot.yml#L3-L50) 每小时运行 `Bot/main.py`，随后尝试提交预测文本。它[默认开启提交和跳过已有预测](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/main.py#L19-L25)，[读取个人最新预测失败时按未做处理](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/main.py#L218-L246)。每题经 [forecaster.py](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/forecaster.py#L32-L39) 分派一次，入口把 `num_runs_per_question` 作为参数传入，却没有据此循环或取中位数。[生成评论摘要也在提交开关之前](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/main.py#L264-L309)，关闭提交仍会消耗模型调用。

以[二元题](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/binary.py#L48-L122) 为例，o3 分别规划历史和近期查询。第一轮只给历史材料，Claude 两路、o4-mini 一路、o3 两路各估一次。第二轮给相同的近期材料，再给每路一份初判，其中第 2、3 路交换初判。[数值题](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/numeric.py#L386-L428) 保留各自初判。这里可借鉴的是区分基础发生率与增量信息，并追踪修正理由。

## 一道二元题的调用量

假设完全遵循[历史模板](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/prompts.py#L58-L66)和[近期模板](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/prompts.py#L93-L107)，所有结果充足且无重试，按最深搜索路径计数。

| 环节 | 触发条件和工作量 |
| --- | --- |
| 主流程 | 两次规划、两轮各五次预测、一次评论摘要，共 13 次模型调用。 |
| 四条 Google 或 Google News 查询 | [Serper 每条请求 20 项，最多保留 12 个链接](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/search.py#L368-L413)。[每条最多选三篇，正文至少 100 个空白分隔词，截到 8,000 字符](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/search.py#L436-L484)，共增加最多 12 次 o3 摘要。 |
| 一条 Perplexity 查询 | [实际转到 Agent](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/search.py#L585-L624)。[最多七步，最后一步停止派发，每轮至多五条](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/search.py#L165-L272)，增加最多 7 次模型调用、30 次 Serper 查询。[直接拼正文](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/search.py#L504-L542)，无需逐篇摘要。 |
| 一条 Assistant 查询 | [AskNews 同时查最新与历史新闻](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/search.py#L98-L119)，两次请求。 |

合计可达 **32 次模型调用、34 次 Serper 查询、2 次 AskNews 请求、408 次 Bright Data 抓取**（34 × 12）。这些是模板情景值。外层解析器对匹配的查询逐条派发，没有总量上限。[o3 直接走个人账户的同步客户端](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/llm_calls.py#L156-L169)，[Claude 代理最多尝试七次](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/llm_calls.py#L24-L76)。异步任务数、逻辑调用数和实际账单应分别核算。

两个容易漏算的环节值得排除。[抓取器先为每个 URL 创建任务，完成后才按 URL 写入字典](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/FastContentExtractor.py#L129-L149)，重复链接已经消耗请求。Agent 把旧查询放回提示词，未强制过滤重复项。[Bright Data 返回 200 后先调用浏览器再检查正文长度](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/FastContentExtractor.py#L52-L76)，即使原文够长也会触发 Chromium。短文分支还会把字符串与整数比较，可能直接失败。

## 失败、聚合与校准

| 题型 | 真实行为及风险 |
| --- | --- |
| [二元](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/binary.py#L124-L153) | [取最后一个匹配百分数，截到 1–99](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/binary.py#L33-L38)，按 1、1、1、2、2 加权并除以 100。解析失败者退出分母，一票即可出值。全败返回空值，入口与 1 比较时报错。 |
| [多选](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/multiple_choice.py#L117-L137) | 每路先[截断再归一化](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/multiple_choice.py#L16-L31)，解析失败以均匀分布参与同权重表的平均。全败仍能生成看似有效的均匀预测。 |
| [数值](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/numeric.py#L430-L455) | 至少三条有效累积分布才按相同权重逐点平均，检查结果长度 201。[倒序分位点会被改成前值加微量](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/numeric.py#L67-L79)，可能掩盖生成错误。 |

这些处理限于已取得输出的解析阶段。o3 异常可中断整轮，[检索错误则可能作为材料拼回提示词](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/search.py#L629-L664)。普通检索可选的日期上界取结算日，Agent 查询未传上界。历史回放需要另设预测时点，排除当时尚未发布的信息。

该快照未见自动化单元测试套件。[benchmark.py](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/benchmark.py#L133-L141) 把已归一化的二元值再次除以 100，例如 0.60 变成 0.006。[模拟同伴得分](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/Bot/benchmark.py#L190-L275) 以社区概率计算期望，缺少实际结算结果，不能证明模型权重合理或预测已校准。

## Loka 落点与离线验收

- **直接沿用 Loka。** [世界构建](../../backend/app/services/v2_engine.py#L488-L513) 先试本地输入和公共数据，足够时跳过付费基线检索。[现有检索](../../backend/app/services/v2_evidence.py#L666-L715) 已有共享证据包，默认三查、最多四查，一次规划，有命中再批量抽取一次。只给下游传核验后的结构化字段。
- **需改造。** 在[同一次规划](../../backend/app/services/v2_evidence.py#L193-L282)中可选标记历史基准或近期变化，保留原有 `purpose` 含义和总配额。按来源 ID 记录两类证据对结论的影响。转载、同一发布者和口径冲突继续交给[跨源检查](../../backend/app/services/v2_crosscheck.py#L176-L216)。新近报道若无可比测量值，只作背景，不能改变统计估计。回放按预测时点隔离缓存，并用冻结快照拒收未来或日期不明的材料。
- **补足去重测试。** [现有搜索](../../backend/app/services/v2_evidence.py#L285-L321)去掉整个查询串后按路径去重。若同一统计接口用查询参数标记年份，历史和当期数据可能被误合并。建议为已知数据源保留年份、地区等业务参数，去掉跟踪参数。两条查询命中同一篇转载只计一次，两个观测年份应分别保留，且不能互相佐证。
- **验收调用量。** 扩展[现有并发和缓存测试](../../backend/tests/test_v2_statistical_routing.py#L150-L211)，用临时缓存和假供应商，在限一查时让四个同键请求并发，合计一次规划、一次搜索、一次抽取。缓存命中和本地直算的基线调用均为零，超时不补发。对照[分阶段用量](../../backend/app/services/v2_usage.py#L36-L43)与假供应商计数，检查面板、双语发布未追加检索或预测。
- **验收预测质量。** 加入全失败、重复转载、冲突数据和概率单位用例。[发布层](../../backend/app/services/v2_publication.py#L376-L403)使用百分数，60% 对应数值 60，离线评分仅转换一次为 0.60。以已结算二元题按时间留出，配对比较 Brier 分数、分桶实际频率和拒报率，防止只靠少报困难题改善得分。

**引入边界。** 上游采用 [AGPLv3，见第 13 条](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/LICENSE#L540-L551)。若考虑复制或托管修改版，先评估源码提供义务和授权兼容性。[依赖表](https://github.com/forecastingresearch/forecastbench_metaculus_forecasting_bot_q2/blob/318499e284fba07396550677b152c35f7e47f255/requirements.txt#L1-L15) 未锁版本，工作流还单独安装 Patchright 与 Chromium。建议按以上行为独立实现，不复制源码、提示词或比赛文本，不增加浏览器与外部供应商依赖。
