# Loka 报告规范 v1 — 从「泛」到「窄而深」

> 基于对 5 份标杆报告的逐页拆解:PIIE《特朗普 2025 关税的全球经济效应》(G-Cubed)、
> 美联储 FEDS《Paying More and Buying Less》、CBO《最低工资 $15》、
> EY《Expo 2020 Dubai 影响评估》、Deloitte Access Economics《UNSW 经济贡献》。
> 结论:**专业感不来自选题,来自一套固定的"指标架构"** —— 把泛题目切成
> `冲击矩阵 × 地理 × 部门 × 人群 × 情景 × 逐年` 的数据立方体,并用真实观测校准。

---

## 一、五份标杆各自的精华(我们各取什么)

| 来源 | 取什么 | 具体做法 |
|---|---|---|
| **PIIE**(G-Cubed, 2025) | 冲击矩阵 + 基线偏离 + 部门深钻 | 关税增幅按「国家×部门」定量成表(中国能源 +65pp、加拿大耐用品 +8.5pp);全部结果 = 相对无冲击基线的**逐年百分比偏离**(2025–35);固定 6 指标面板逐国重复;只深钻**最受伤的 2 个部门**,每个部门给 产出/劳动需求/价格 三件套;二阶效应(贸易转移)单独成表;第 5 情景的 75bp 风险溢价**校准到实际观测的美元贬值 5%** |
| **美联储 FEDS**(2025) | 微观识别 + 家庭级数字 | 交易级数据,**高关税暴露品类 vs 低暴露品类**对比识别因果;传导率 15–20%、价格 +1–2%、支出 −4%;集中在中等收入家庭;机制用调查证据解释(转向必需品、品类内降级) |
| **CBO**(最低工资) | 赢家/输家对账 + 概率区间 | 不给单一总数:**130 万人脱贫 vs 130 万人失业**同时呈现;不确定性用"**三分之二概率区间 0–370 万**"表达,不是拍胸脯的点估计 |
| **EY**(Expo 2020) | 单锚指标 + 阶段/部门拆分 + 指标定义 | GVA 一个锚(AED 154.9B),拆三阶段(筹备 25.2% / 展期 12.7% / 遗产 62.1%)+ 前三部门(活动组织 75.5B / 建筑 31.9B / 酒店餐饮 23.1B);**FTE job-year 给出严格定义**;换算成"每年 3.5 万个 FTE";**对比 2019 年旧预测 +26% 并解释原因**(资产租赁 vs 出售模型) |
| **Deloitte**(UNSW) | 多域分解 + 口径声明 + 个体级溢价 | 四个贡献域,**每域一个锚数**($2.8b 运营 / $3.4b 毕业生 / $5:$1 研究 ROI / 韧性);direct($1.5b)与 indirect($430m)显式拆分;地理拆分(NSW $1.8b vs 全国 $2b);**保守口径声明**:"不含 induced 效应以避免重复计算"(脚注解释原因);个体级数字:本科毕业生年薪溢价 +$32,800、一生 +$1.5M(现值 $260K) |

**共同范式**:`命名的模型 + 明确的基线 + 分层的指标 + 命名的情景 + 区间化的不确定性 + 至少一个真实校准锚点`。

---

## 二、Loka 报告规范(章节结构)

每份 use-case 报告必须包含以下 9 个模块。**每个数字必须带:值 + 单位 + 毛/净口径 + 时间窗 + 所属情景 + 相对基线**,六要素缺一即视为"泛"。

### 0. 命题与结论(The Question → The Answer)
- 一句**锐利的可判定命题**(不是"影响如何",而是"谁承担、多少、多久")
- 结论 = 一句话 + **3–5 个锚数**(每域一个,Deloitte 式),每个锚数带情景与时间窗

### 1. 冲击定义表(Shock Table)★ 我们最缺
把政策/事件本身量化成矩阵:**谁 × 什么 × 多少 × 从何时起**,扣除豁免/例外。
例:不是"美国加关税",而是「中国能源 +65pp、USMCA 合规豁免、电子产品 carve-out、4/2 生效」。
冲击定不准,后面全部不可复算。

### 2. 基线声明(Baseline)
- 明确"无冲击反事实"是什么(哪年、什么增长路径、什么假设)
- **所有结果 = 相对基线的逐年偏离**(% 或 pp),不是水平值,不是"影响很大"

### 3. 宏观面板(固定 6 指标 × 每个受影响地理)
每个地理单元(国/城市/地区)重复同一组指标,可横向对比:
`GDP(% 偏离) · 就业(FTE) · 价格/CPI(pp) · 贸易或客流(%GDP 或量) · 投资/资本 · 财政收入`

### 4. 部门深钻(最受伤 2–3 个部门)
不撒胡椒面。选出受冲击最大的 2–3 个部门,每个给三件套:
**产出(%偏离) · 就业(% 或 FTE) · 价格(%)**,分情景。
(PIIE 只钻农业+耐用品制造;EY 只列前三部门。)

### 5. 分布层(谁赢谁输)★ 反"太宏观"的关键
- **赢家/输家对账**(CBO 式):X 万人受益 vs Y 万人受损,同框呈现
- **家庭/个体级数字**(Fed/Deloitte 式):$/户/年、% of income、个体溢价
- 按收入组(十分位或三分组)拆分,指出累退/累进性

### 6. 二阶效应(至少 1 个量化表)
替代、转移、挤出、漏损——选题目里最重要的一个,做成表(不是一句话带过)。
例:贸易转移去了哪些国家(占其 GDP 的 %)、支出挪去了哪些品类。

### 7. 情景与不确定性
- **3–5 个命名情景**(Bull/Base/Bear + 触发条件),**贯穿以上所有模块的数字**
- 不确定性用**概率区间**表达(CBO 式"三分之二概率落在 X–Y")
- **敏感性**:指出结果对哪个假设最敏感("结果的 80% 系于 X;X±10% → 结果 ±Y")

### 8. 校准与验证 ★ 我们对通用 LLM 的护城河
- **校准锚点 ≥1 个**:至少一个参数校准到真实观测(PIIE:风险溢价 75bp ↔ 实测美元贬值 5%)
- **回测**(适用时):模型知识截止之后 / 留出的真实事件,预测 vs 实际对比
- 引用必须带 URL(evidence 链)

### 9. 方法框(Method Box)
一段式声明,末尾出现:
- 命名引擎:multi-agent simulation(OASIS 血统)+ 结构化汇总
- 规模:agent 数、轮次、模拟时长(真实遥测,缺则不写)
- 数据源清单(带链接)
- **口径声明**(Deloitte 式):"本报告不含 XX 效应以避免重复计算;数字为保守估计"
- 指标定义表:FTE、GVA、pass-through 等术语的操作性定义

---

## 三、落地映射(谁负责哪块)

| 模块 | Prompt 要求(跑产品时) | 后端生成 | 前端展示 |
|---|---|---|---|
| 0 命题+锚数 | prompt 里给出可判定命题 | 报告 title/abstract | hero + 结论 + KPI 块(已有) |
| 1 冲击表 | 要求"quantify the shock as a matrix" | 章节 1 | 新:冲击表格组件 |
| 2 基线 | "state the no-X baseline; report deviations by year" | 各章节 | 图表 y 轴=偏离 |
| 3 宏观面板 | "fixed panel of 6 indicators per geography" | 章节 2–3 | 每地理一组小图 |
| 4 部门深钻 | "drill into the 2–3 hardest-hit sectors: output/employment/price" | 章节 3 | 部门三件套图 |
| 5 分布层 | "winners vs losers in counts; $/household by income group" | 章节 3–4 | 已有(关税分收入图) |
| 6 二阶效应 | "quantify one second-order effect as a table" | 章节 4 | 表格 |
| 7 情景 | "3 named scenarios threaded through ALL numbers + 2/3-chance intervals" | 章节 4 | 已有(情景图) |
| 8 校准/回测 | "calibrate ≥1 parameter to observed data; backtest where possible" | 章节 5 | Benchmark 页 + 案例内对比 |
| 9 方法框 | 模板固定 | 章节 6 | Method Box 组件 |

## 四、Prompt 附加模板(拼接到每个 use-case prompt 末尾)

```
Structure the analysis as follows. (1) Quantify the shock itself as a matrix
(who × what × how much × from when, net of exemptions). (2) State the no-shock
baseline and report every result as a year-by-year deviation from it. (3) For each
affected geography, report the same six-indicator panel: GDP, employment (FTE),
prices, trade/flows, investment, and fiscal revenue. (4) Drill into the 2–3
hardest-hit sectors with output, employment, and price effects. (5) Give the
distributional account: winners vs losers in counts, cost per household by income
group. (6) Quantify one second-order effect (substitution/diversion/crowding-out)
as a table. (7) Thread three named scenarios (bull/base/bear with trigger
conditions) through every number, express uncertainty as two-thirds-chance
intervals, and identify the single most sensitive assumption. (8) Calibrate at
least one parameter to an observed real-world data point and cite all sources
with URLs. (9) End with a method box: engine, agent count, rounds, data sources,
and a conservative-scope statement of what is excluded to avoid double counting.
```

---

*v1 · 2026-07 · 基于 PIIE wp25-13 / Fed FEDS 2026-035 / CBO 55410 / EY Expo 2020 / DAE-UNSW 逐页拆解*
