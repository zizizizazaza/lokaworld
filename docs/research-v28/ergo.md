# Ergo｜在同一批模拟里回答条件问题

**建议保留 Loka 的求解器，先复用 Ergo 的路径语义和测试样例。** 例如“若 A 至少成交 8 单，它盈利的概率是多少？”现有成交模拟已经生成所需样本。保留订单和净收益在同一次模拟中的对应关系，就能回答这个问题。无需再跑一次模型，也无需引入 Ergo 运行时。

本章静态核对 [oughtinc/ergo @ c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3](https://github.com/oughtinc/ergo/tree/c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3) 与 Loka V2.8.2，未安装或执行上游代码。Ergo 是将主观判断与概率模型结合的 Python 库，[README](https://github.com/oughtinc/ergo/blob/c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3/README.md#L3-L13) 明示已停止活跃开发。

## 上游调用链与可复用边界

**分布组合有两种不同含义。** [乘积测试](https://github.com/oughtinc/ergo/blob/c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3/tests/test_ppl.py#L4-L24) 在一次执行中从对数正态分布抽取规模、从 Beta 分布抽取比例，再用 `tag` 记录两者的乘积。[基础采样器](https://github.com/oughtinc/ergo/blob/c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3/ergo/distributions/base.py#L64-L94) 经 [sample、tag 和 tag_output](https://github.com/oughtinc/ergo/blob/c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3/ergo/ppl.py#L63-L107) 将命名变量和返回值写进轨迹。[run](https://github.com/oughtinc/ergo/blob/c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3/ergo/ppl.py#L153-L196) 每接受一条轨迹就增加一行，最终返回 DataFrame。保留行内对应关系才能计算联合事件。

另一种是从互斥情景中选一个。[LogisticMixture](https://github.com/oughtinc/ergo/blob/c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3/ergo/distributions/logistic_mixture.py#L18-L73) 先按权重选分量再抽样，累计分布为各分量 CDF 的加权和，通过二分反求分位数。可直接沿用混合公式和[极端权重测试思路](https://github.com/oughtinc/ergo/blob/c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3/tests/test_logistic.py#L258-L295)，不能把各情景的 P90 加权平均当成总体 P90。若以后要混合订单情景，应校验口径一致、权重有限非负且总和为 1，按离散累计概率首次达到目标值取分位数，保留零成交和产能上限的概率质量。缺少权重时仅分情景展示。

**共享变量靠显式复用。** [autoname](https://github.com/oughtinc/ergo/blob/c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3/ergo/ppl.py#L31-L57) 对同名采样点加后缀，重复命名不会共享结果。[mem 与 handle_mem](https://github.com/oughtinc/ergo/blob/c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3/ergo/ppl.py#L110-L131) 缓存同一函数和参数的结果，每次模型执行前清空。[测试](https://github.com/oughtinc/ergo/blob/c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3/tests/test_mem.py#L4-L49) 同时验证同一路径一致和跨路径变化。可直接移植这些断言。缓存注册表是全局对象，Loka 的 [Gunicorn 线程配置](../../backend/Dockerfile#L82-L87) 下应使用请求内变量，避免并发请求相互清空缓存。

**布尔筛选与拟合约束要分开。** [condition](https://github.com/oughtinc/ergo/blob/c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3/ergo/ppl.py#L81-L87) 将真假映射为 0 或负无穷。[run 的循环](https://github.com/oughtinc/ergo/blob/c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3/ergo/ppl.py#L164-L194) 丢弃后者，其他非零有限权重会抛出异常。它按接受数停止，未限制尝试次数，矛盾条件可导致无限循环。另一路 [IntervalCondition.loss](https://github.com/oughtinc/ergo/blob/c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3/ergo/conditions/interval.py#L21-L34) 计算区间质量与主观目标的加权平方误差，供 [from_conditions](https://github.com/oughtinc/ergo/blob/c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3/ergo/distributions/optimizable.py#L75-L123) 拟合分布，不能据此声称已观测到该事件。

这两条调用链也说明为何模型不能从“保守到乐观”的范围自行生成概率。[区间转分布](https://github.com/oughtinc/ergo/blob/c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3/ergo/distributions/base.py#L49-L71) 用 1.645 换算标准差，数值上对应中心 90% 区间，端点是第 5 和第 95 百分位。只有用户明确了区间含义和分布假设，才适合移植这组公式。不可把 Loka 的 P10、P90 或预算上下限直接代入对数正态模型。

## 对照 Loka 的三条概率路径

[run_v2_quant_stage](../../backend/app/services/v2_engine.py#L604-L625) 固定种子 42，经 [run_economic_models](../../backend/app/services/econ_models.py#L722-L728) 按目标求解、补充统计估计、划分证据等级。

| 路径 | 已有行为 | 接入决策 |
|---|---|---|
| 财务参数 | [_compare](../../backend/app/services/econ_models.py#L617-L645) 调用 [solve_monte_carlo](../../backend/app/services/econ_models.py#L453-L497)，1,000 条路径共享市场扰动，另加方案独立扰动。 | 已具备共享变量。若加条件统计，在各方案单独排序前按同一行筛选，排序后配对关系丢失。 |
| 历史成交 | [发现任一 sales 即分流](../../backend/app/services/econ_models.py#L674-L681)，[sales_paths](../../backend/app/services/v2_decisions.py#L22-L85) 验证同期、同币、可比性和样本量，再独立模拟 12,000 次转化率、订单和净收益。 | 保留独立假设。若要加入共同需求，需提供关联依据，并更新[独立性说明](../../backend/app/services/v2_decisions.py#L107-L110)。总成交数本身无法确定跨方案相关性。 |
| 群体比例 | [estimate](../../backend/app/services/v2_statistics.py#L326-L354) 在适用时进入 [_cohort](../../backend/app/services/v2_statistics.py#L94-L128)，报告历史比例和 Wilson 区间。另以 [Beta-binomial](../../backend/app/services/v2_statistics.py#L18-L42) 估计同规模下一批事件数区间。 | 不替换。Ergo 的 [BetaFromHits](https://github.com/oughtinc/ergo/blob/c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3/ergo/distributions/base.py#L74-L75) 给成功和失败各加 1，Loka 两条后验路径各加 0.5。0/30 时后验均值分别为 1/32 和 0.5/31，历史比例仍为 0。 |

## 建议的最小改造和验收

诊断回答的是同一预测期内满足某个条件的路径表现。例如筛出达到订单门槛的模拟，不能据此断言某种投放策略会提高盈利概率。若问题改为“本月已成交 8 单，年底会怎样”，还需要已消耗的机会数、剩余时间及产能等观测，直接用全年订单数筛选会混淆两个不同事件。

1. 在 [options 的 sales 白名单](../../backend/app/services/v2_metrics.py#L69-L89) 增加可选的整数成交门槛，绑定方案 ID 和同一预测期。第一版只接受“交付订单数至少为 K”，沿用原输入校验。保留截断后的订单向量，按 `orders_A >= K` 筛选，计算命中路径中 `net_A > 0` 的占比。若进一步比较排名，各方案共用该筛选结果，并列均分。条件指定 A 后，不再套用[相同参数方案合并](../../backend/app/services/v2_decisions.py#L75-L82)。
2. 固定总抽样预算，记录条件、命中数、总数和种子。门槛超过产能或机会数时标记不可达。可达但零命中时标记样本不足，两者均不输出 0% 的条件概率。仅作为补充诊断写入 `statistics`，由 [双语说明](../../backend/app/services/v2_publication.py#L460-L466) 展示。保留原主指标，[apply_evidence_tier](../../backend/app/services/v2_scenarios.py#L366-L385) 会把非 `insufficient` 的结果归为 `direct`，因此不能靠设置 `status=conditional` 给新结果降级。
3. 直接借用[两枚公平硬币](https://github.com/oughtinc/ergo/blob/c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3/tests/test_rejection.py#L4-L12)的事件定义。枚举四个等可能结果，至少一个正面时两者相同的条件概率应为 1/3。再沿用 [Loka 成交测试](../../backend/tests/test_v2_decisions.py#L23-L68) 的每单贡献 40、固定成本 400，注入订单序列 7、8、10、11。门槛为 8 时命中 3 条，仅 11 单盈利，应得 1/3。关闭条件后原排名、方案换序、零产能和无效输入测试均应保持通过。这些是验收预期，未执行新增测试。

**依赖与许可。** [上游依赖](https://github.com/oughtinc/ergo/blob/c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3/pyproject.toml#L7-L21) 固定 requests 2.21.0、SciPy 1.4.1、旧版 JAX 和特定 NumPyro 提交，与 [Loka 的 requests ≥2.31、SciPy ≥1.11](../../backend/requirements.txt#L64-L69) 无共同版本范围。没有建议原样导入的生产模块。若复制源码或实质性测试代码，按 [MIT 原文](https://github.com/oughtinc/ergo/blob/c46f4ebd73bc7115771f39dd99cbd32fa7a3bde3/LICENSE.md#L1-L21) 保留 Ought 的版权和许可声明。
