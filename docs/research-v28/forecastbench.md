# ForecastBench｜让每次预测能按原问题验收

**首选复用题目冻结、按来源判定、同题基线与评分测试。** Loka 可用现有数据库和数学依赖实现这四项。外部排行榜、代理预测及云端同步可以独立留在评测环境。上游[代码许可为 MIT](https://github.com/forecastingresearch/forecastbench/blob/3f9d98d010af437844093d357a304688f9ec7fee/LICENSE#L1-L11)，[公开题库与结果](https://github.com/forecastingresearch/forecastbench-datasets)是另一份资源。本次只核对其入口，未下载题库，也未据此宣称适用于个人决策或取得任何排名。

## 从题目到评分的四个关键步骤

1. **封存题目**。[构造题集](https://github.com/forecastingresearch/forecastbench/blob/3f9d98d010af437844093d357a304688f9ec7fee/src/question_sampling/create_question_set.py#L64-L143)区分冻结时刻与预测截止，将预测时长展开为判定日期，保留冻结时点数值的解释。[采样](https://github.com/forecastingresearch/forecastbench/blob/3f9d98d010af437844093d357a304688f9ec7fee/src/question_sampling/create_question_set.py#L146-L246)还涉及来源配额与随机性。Loka 应保存实际入选题目、当时可见的证据和版本。只记录抽样种子无法找回后来被修订的历史序列。
2. **逐一确定判定时间**。[展开题目](https://github.com/forecastingresearch/forecastbench/blob/3f9d98d010af437844093d357a304688f9ec7fee/src/resolve/explode_question_set.py#L32-L78)把多个日期拆成多行，剔除今天及未来日期，组合问题还会枚举方向。k 个分量对应 2^k 种方向。Loka 只生成用户实际需要的复合条件。三选一方案可能同时成功，不能把它们自然解释为互斥结果。
3. **按来源判定**。[resolve_all](https://github.com/forecastingresearch/forecastbench/blob/3f9d98d010af437844093d357a304688f9ec7fee/src/resolve/resolve_all.py#L24-L109)验证输入，按来源取规则，缺题库或空结果会报错，随后剔除未决数据题和无标签记录。[Polymarket 适配器](https://github.com/forecastingresearch/forecastbench/blob/3f9d98d010af437844093d357a304688f9ec7fee/src/sources/polymarket.py#L654-L706)区分最新报价、关闭日期和已裁定结果，已裁定且未列为无效时才执行结果覆盖。Loka 需要保留未决、无效、源故障各自的数量和原因，防止只统计容易判定的题。
4. **对齐后比较**。[构造评分主键](https://github.com/forecastingresearch/forecastbench/blob/3f9d98d010af437844093d357a304688f9ec7fee/src/leaderboard/main.py#L809-L848)时，数据题包含期限，已决市场题按截止日、来源和 ID 识别。[缺失预测填补](https://github.com/forecastingresearch/forecastbench/blob/3f9d98d010af437844093d357a304688f9ec7fee/src/resolve/_impute.py#L15-L44)默认填 0.5 并标记，特定参照模型使用截止日或前一天的市场值。Loka 面向用户的拒报必须保留为空，可在单独的离线对照实验中明确声明填补策略。

## 哪些数学部件可以直接用

| 部件 | 源码含义 | Loka 用法 |
| --- | --- | --- |
| [二元 Brier](https://github.com/forecastingresearch/forecastbench/blob/3f9d98d010af437844093d357a304688f9ec7fee/src/leaderboard/main.py#L2429-L2440) | 逐题计算 (p−y)²，越低越好 | 入库前检查 p 有限且落在 0 到 1，y 只能为 0 或 1。先确定事件与截止时间 |
| [相对同伴分](https://github.com/forecastingresearch/forecastbench/blob/3f9d98d010af437844093d357a304688f9ec7fee/src/leaderboard/main.py#L2528-L2546) | 同题平均损失减本次损失 | 仅比较同一批参与者，模型数量变化会改变分数。不能替代概率校准 |
| [基线增益](https://github.com/forecastingresearch/forecastbench/blob/3f9d98d010af437844093d357a304688f9ec7fee/src/leaderboard/main.py#L2548-L2579) | 此实现取基线 Brier 减模型 Brier | 界面写“Brier 绝对改善”，正数更好。避免与常见的归一化技能分混淆 |
| [固定效应](https://github.com/forecastingresearch/forecastbench/blob/3f9d98d010af437844093d357a304688f9ec7fee/src/leaderboard/main.py#L2495-L2525)与[重采样](https://github.com/forecastingresearch/forecastbench/blob/3f9d98d010af437844093d357a304688f9ec7fee/src/leaderboard/main.py#L2736-L2775) | 处理题目难度、参与集合和抽样波动 | 先比较同题交集并报告缺失。数据充分后按事件族分组重采样，同题多次改写或重跑不能算独立证据 |

**实测反例**。取两个事件，预测分别为 0.8 和 0.3，结果为 1 和 0。执行上游两个评分函数得到 Brier 均值 0.065，相对每题 0.5 的基线改善 0.185。再给第一题额外写入一条 0.99 的基线，倒转行顺序后该题改善从 −0.0399 变为 +0.2100。原因是基线转字典后重复键只保留最后一行。这里特意给了非法重复输入，未发现上游正式榜单存在重复。Loka 应先校验每个题目版本、截止时刻、期限和基线版本只有一条有效预测，保留重跑版本并显式选择。可参考上游[正常输入的行序测试](https://github.com/forecastingresearch/forecastbench/blob/3f9d98d010af437844093d357a304688f9ec7fee/src/tests/unit/leaderboard/test_scoring.py#L59-L99)。

## Loka 现状与落地顺序

- [现有回测](../../backend/scripts/evaluate_v2.py#L51-L76)在同一份年度数据里隐藏最后两年再选模型，比较绝对误差和末值基线。它能查出误用标签的部分问题，无法证明训练年份当时发布的值与今天取到的修订值一致。样本截止之前可用的数据版本不足时应标记“修订后回测”。
- [现实数据登记](../../backend/app/v2_registry.py#L53-L95)已经按 available_at 选历史快照并校验内容摘要。available_at 当前来自 retrieved_at，表示系统最迟在此时已取得该版本。需要单列原始发布日期、修订日期和抓取时间。[工作流记录](../../backend/app/services/workflow_nodes.py#L3463-L3475)关联具备观测 ID 的输入。没有官方观测的题同样需要冻结预测、基线和拒报原因。
- **建议拆两条写入路径**。预测发布时封存题意、可见证据和结果；到期后向独立的判定表追加标签、来源、抓取时间及修订关系。回放过程关闭实时检索，读取不到当时版本就记录缺口。历史模型可能记得事件结局，历史题的端到端语言模型成绩应单列，线上冻结的未来题才用于检验真实泛化能力。
- **依赖选择**。[榜单依赖](https://github.com/forecastingresearch/forecastbench/blob/3f9d98d010af437844093d357a304688f9ec7fee/src/leaderboard/requirements.txt)包含 Google Cloud、pyfixest、PyArrow 和 Slack 等。本机 Python 3.11 无法完整解析该快照的[异常捕获语法](https://github.com/forecastingresearch/forecastbench/blob/3f9d98d010af437844093d357a304688f9ec7fee/src/sources/polymarket.py#L487-L494)。本轮单独提取并执行已审阅函数。生产先实现少量确定性公式和测试，后续排行榜放入独立任务。

**交付验收**。同题同版本重复入库必须报冲突或幂等返回。一个截止后才出现的修订不能影响原始结果。未到期、取消、来源冲突、明确拒报必须各有统计。先展示样本数、可判定比例、同题基线和误差，再决定是否值得引入复杂的排名算法。
