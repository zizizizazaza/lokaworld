# Polymarket Agents｜从事件链接提取可核对的市场参照

**建议只复用公开数据字段和事件到子市场的关系。** Loka 已具备从用户提交的链接读取事件的能力。最紧迫的工作是保留规则和报价的对应关系，判断用户的问题与该市场究竟能否比较。全市场检索、向量数据库、钱包和交易执行均不在建议接入范围。

## 读源码后可以省掉的工作

- [Gamma 客户端](https://github.com/Polymarket/agents/blob/081f2b5594c37edeb9d3780a778c084d5b6f2743/agents/polymarket/gamma.py#L8-L42)给出事件和市场两类入口，把价格和 token ID 从 JSON 字符串解出。它会就地修改输入，遇到异常打印原始对象，若供应端已经给数组，重复解码会失败。[事件读取分支](https://github.com/Polymarket/agents/blob/081f2b5594c37edeb9d3780a778c084d5b6f2743/agents/polymarket/gamma.py#L59-L120)在启用解析时调用 parse_event，同一类定义的方法名却是 parse_pydantic_event。该路径存在静态可见的接口不一致。
- [Market 模型](https://github.com/Polymarket/agents/blob/081f2b5594c37edeb9d3780a778c084d5b6f2743/agents/utils/objects.py#L104-L147)可借用 conditionId、resolutionSource、endDate、updatedAt、liquidity、closed 等字段。此类声明的是单数 outcome，接入时应核对复数 outcomes 的实际载荷。[当前公开接口说明](https://docs.polymarket.com/api-reference/markets/list-markets)和原始响应优先于历史 SDK 假设。业务应留存原始数据的摘要，禁止将原文写进无界错误日志。
- [全量翻页](https://github.com/Polymarket/agents/blob/081f2b5594c37edeb9d3780a778c084d5b6f2743/agents/polymarket/gamma.py#L135-L154)、[事件筛选和按 ID 逐一读取市场](https://github.com/Polymarket/agents/blob/081f2b5594c37edeb9d3780a778c084d5b6f2743/agents/application/executor.py#L125-L157)、[向量嵌入与本地持久化](https://github.com/Polymarket/agents/blob/081f2b5594c37edeb9d3780a778c084d5b6f2743/agents/connectors/chroma.py#L57-L126)适合探索大量候选，单个链接已有子市场时会产生不必要请求。[superforecast](https://github.com/Polymarket/agents/blob/081f2b5594c37edeb9d3780a778c084d5b6f2743/agents/application/executor.py#L53-L63)返回模型文本，这个函数自身不负责概率边界、判定规则校验或事后评分。
- [执行入口](https://github.com/Polymarket/agents/blob/081f2b5594c37edeb9d3780a778c084d5b6f2743/agents/application/trade.py#L9-L44)还会清理特定本地目录并启动交易流程。本轮未执行该入口。[测试文件](https://github.com/Polymarket/agents/blob/081f2b5594c37edeb9d3780a778c084d5b6f2743/tests/test.py#L13-L25)展示字符串操作，不能据此推断市场解析可用。仓库为 [MIT](https://github.com/Polymarket/agents/blob/081f2b5594c37edeb9d3780a778c084d5b6f2743/LICENSE.md#L1-L11)，[依赖表](https://github.com/Polymarket/agents/blob/081f2b5594c37edeb9d3780a778c084d5b6f2743/requirements.txt#L71-L165)锁定 NumPy 1.26.4、OpenAI 1.37.1 和 Web3，和 Loka [锁定的 NumPy 2.3.5](../../backend/uv.lock#L2050-L2051)不兼容。

## 现有 Loka 做对了什么，还缺什么

[现有解析](../../backend/app/services/url_extractor.py#L454-L549)用安全获取函数按 slug 读取事件，兼容字符串与数组，按索引把选项和报价配对，最多展示前 12 个子市场。它取返回列表首项，未显式核对 slug，事件描述被用作通用规则。返回对象主要是文本，难以复核单一市场的 ID、报价时点和规则。第 13 个市场可能才符合问题，不能因未展示就推断其不存在。

[ForecastBench 的对照实现](https://github.com/forecastingresearch/forecastbench/blob/3f9d98d010af437844093d357a304688f9ec7fee/src/sources/polymarket.py#L498-L532)按标签定位 Yes，再取同下标 token。它用集合判断是否二元，忽略了重复项。[价格历史处理](https://github.com/forecastingresearch/forecastbench/blob/3f9d98d010af437844093d357a304688f9ec7fee/src/sources/polymarket.py#L587-L639)还涉及午夜取样和日期平移。Loka 应记录 UTC 原始时刻与业务时区，按真实截止时刻取当时已知的最后一条价格，不能照搬日期平移。

| 离线输入 | 实际观察 | 建议行为 |
| --- | --- | --- |
| No、Yes 对应 0.8、0.2 | Loka 正确显示 No 80%、Yes 20%，ForecastBench 返回 Yes 索引 1 | 固化为回归用例，同时验证 token 顺序 |
| No、Yes、Yes | ForecastBench 单个二元辅助函数接受 | 严格校验恰有两个不同标签。多选另走明确的结果空间 |
| Yes、No 对应 1.2、−0.2 | Loka 生成 120.0% 和 −20.0% 的文本 | 整组丢弃，记录原因，不截断或强行归一化 |

以上是合成响应下的函数行为。没有观察到真实市场返回越界价格，也未证明该文本进入了最终裁决。规则不齐、同名不同地点、标签重复、非有限数、数组长度不等和报价过期均应加入回归测试。

## 建议增加一条只读证据路径

1. **解析**。沿用安全获取和链接白名单，核对事件 ID 与 slug。先对受限数量的原始市场做结构化匹配，再截取展示。发生截断时标记未穷尽。按 conditionId 和 outcome ID 形成键，保留 question、子市场描述、规则来源、关盘与判定时间、状态、流动性、原始报价时点、抓取时间和内容摘要。
2. **校验**。仅允许有限数值落在 0 到 1，检查标签唯一、价格与标签同长，有 token 时也必须同长并唯一。不可把 event.updatedAt 当作每个选项的报价时间。取不到可信时间、报价太旧或市场过薄时降为背景，时效和流动性阈值由历史偏差分布确定，先不设通用固定数。
3. **对齐**。主体、地区、指标定义、单位、阈值方向、等号边界、时间窗、时区、判定来源和取消条款逐项匹配。规则缺失就明确标注差异。例子是“年底前曾达到”和“年末当天达到”，即使数值门槛相同，两者也不能并列评分。
4. **使用与验收**。同题同刻的报价可以作为独立参照。若模型已读取价格，将该预测标记为含市场信息，另留未读价格的对照组。事件判定后再写标签。禁止将当前报价当作结果、成功样本或额外独立票数。已有链接只解析一次，匹配和拒报均由程序完成，额外 DeepSeek 请求预算为零。
