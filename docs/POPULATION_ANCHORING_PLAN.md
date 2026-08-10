# 人口锚定 · 执行计划（2026-08-10）

> 背景：对标境瞳科技（Renlab）的「芥子人群底座」后，我们最硬的一条差距是——
> **他们有数据资产，我们只有 prompt**。我们的人群分布是 LLM 在
> [scoping.py:42](../backend/app/services/scoping.py#L42) 里"DESIGN"出来的，来源不可追溯、
> 无法对账。这条欠账我们自己在 [simulation-methods.md](../simulation-methods.md) 里已经列为
> P0（"成本低、收益大，建议第一个做"），拖了一个月。
>
> 本文档是逐条可执行的落地方案，供决策。**尚未动任何代码。**

---

## 〇、一句话

把 agent 的人口学属性从「LLM 编的边际分布 + 独立抽样」换成
「真实微观样本/普查数据 + 联合分布抽样 + 来源可追溯」，
先做**2 国深度 + 全球浅覆盖**，不追 100 国。

---

## 一、现状：三个必须先修的结构错误

接真数据之前必须先修，否则真数据会被这三条抵消掉。

### 1-A 独立边际抽样 ≠ 真人（最要命）

[population_from_world.py:245](../backend/app/services/population_from_world.py#L245)
对每个维度**独立**加权抽样：

```python
for dim, buckets in marginals.items():
    ...  # 每个维度各抽各的
```

后果：哪怕每个维度的边际都换成真数据，**联合分布仍然是错的**。会造出
"22 岁 × 博士 × 收入前 5% × 已退休"这种统计上不存在的人。
年龄、教育、收入、职业之间的相关性被完全丢弃。

而"分人群结论"（谁接受、谁反感）恰恰全部依赖联合分布正确。
边际对了但人是假的，等于白接。

### 1-B age 有两个互相打架的来源

同一个 agent 会同时拿到两个年龄：

- [population_from_world.py:312](../backend/app/services/population_from_world.py#L312)
  `_age_for()` 用 crc32 + role 关键词猜一个具体年龄（如 `47`）
- [population_from_world.py:304](../backend/app/services/population_from_world.py#L304)
  `seg = _sample_segment(...)` 可能又抽出一个年龄分桶（如 `"18-24"`）

两者互不知情。接了真 marginals 之后这个矛盾会直接暴露在 persona 卡片上。

### 1-C 锚定覆盖面只有一半，且没有标注

[population_from_world.py:304](../backend/app/services/population_from_world.py#L304)
只有 `kind == "public"` 的 agent 抽 segment。而
[`_KIND_WEIGHT`](../backend/app/services/population_from_world.py#L46) 是
`public 4.0 / group 2.0 / institution 1.0` —— 大约只有一半 agent 有人口学根基。

这本身**是合理的**（机构代表本来就不该按人口抽样），问题在于报告里说
"代表目标人群"时没有标清分母。需要显式区分「人口锚定层」和「机构角色层」。

### 1-D 附带：Provenance 定义了从没用过

[population_models.py:181](../backend/app/services/population_models.py#L181)
定义了 `Provenance(sampled_from, gen_model, schema_version)`，但真实管线
`build_population()` 产出的是裸 dict，没有任何来源标记。

这正是境瞳强调的"来源可追溯 / 实测与推算分账"。接真数据时必须一并补上，
否则我们无法回答客户"这个数字从哪来"。

---

## 二、目标形态

直接采用境瞳的分层叙事——**这个分层本身就是可信度加分**。他们文档里专门
强调"不用 100 国覆盖暗示 100 国都完成了数字孪生"，我们照做。

| 层级 | 覆盖 | 内容 | 数据来源类型 |
|---|---|---|---|
| **深度建成** | 2 国（美 + 中） | 联合分布抽样、真实微观记录、态度变量 | 微观样本 |
| **浅覆盖** | 全球 ~200 国 | age × sex 结构、国家级宏观指标 | 普查边际 |
| **态度覆盖** | ~90 国 | 价值观、信任、政治倾向、生活满意度 | 跨国社会调查 |

对比：境瞳是 5 国深度 + 95 国态度，1352 万原型人。我们小两个数量级，
但**口径同样干净**——这是能站住的说法。

---

## 三、数据源与连通性实测

以下连通性为 2026-08-10 从开发机（国内网络）实测结果。

### Tier A · 微观样本（可直接抽真人匿名记录，最优）

| 源 | 覆盖 | 许可 | 本机连通 |
|---|---|---|---|
| **US Census PUMS** | 美国 ~300 万条/年；age/sex/edu/income/occupation/PUMA | 美国联邦政府作品，**公有领域** | ✗ 403（需境外拉取） |
| **IPUMS International** | 100+ 国哈莫化普查微观数据 | 注册免费，**禁止再分发** ⚠️ | ✓ 200 |
| **CFPS**（北大 中国家庭追踪调查） | 中国家庭面板 | 学术注册，商用待确认 ⚠️ | ✓ 200 |
| **CGSS**（人大 中国综合社会调查） | 中国 人口学 + 态度 | 学术注册，商用待确认 ⚠️ | ✗ 不通 |

> 注：CGSS 由**人大**主持，境瞳是人大系团队——他们的中国态度层大概率就是 CGSS。

### Tier B · 结构边际（今天就能下）

| 源 | 内容 | 许可 | 本机连通 |
|---|---|---|---|
| **UN WPP 2024** | 全球所有国家 age × sex，CSV 直下 | 开放授权，标注来源即可 | ✓ 200（3.9s） |
| **World Bank WDI API** | 国家级收入/教育/城镇化等指标 | 开放授权 | ✓ 200（0.34s） |
| **国家统计局** data.stats.gov.cn | 中国分省 age/edu/income | 公开发布 | ✓ 200 |
| Eurostat / UK Nomis | 欧洲普查表 | 开放授权 | ✗ TLS 不通 |

### Tier C · 态度层

| 源 | 覆盖 | 状态 |
|---|---|---|
| **WVS Wave 7** | ~90 国：价值观 / 信任 / 政治倾向 / 生活满意度 | ✗ 本机不通，需注册 |
| ISSP (GESIS) / Pew Global Attitudes | 补充 | ✗ 403 |
| Afrobarometer / Latinobarómetro / Asian Barometer | 区域补充 | 未测 |

> WVS 的四个标准维度**正是**境瞳文档列出的那四个（价值观、信任、政治倾向、
> 生活满意度）。可以基本确定他们的态度层就是 WVS。

---

## 四、许可红线（需法务确认后再动手）

这一节是**开工前必须先拍板的**，写错了是合规事故不是技术债。

1. **IPUMS International 禁止再分发。** 不能把 IPUMS 记录打包成产品资产。
   合规路径是：*微观样本 → 估计联合分布 → 生成合成人 → 只分发合成人*。
   境瞳文档里"合成展开"三个字就是这个意思，且他们明写"不对应可识别个人"。
2. **US Census PUMS 是公有领域**，可商用可再分发。零风险，优先级最高。
3. **WVS / CGSS / CFPS 均为学术授权**，商业产品用途需单独确认。
   在确认之前，**这三个源只用于内部验证，不进产品交付路径。**
4. 我们自己也需要一份对外的数据边界声明（对标境瞳文档第 8 节）——
   "客户数据不进通用训练 / 不回流公共底座 / 不服务竞品"。
   这份文档目前**完全缺失**，工程量为零，建议同期补。

---

## 五、架构：vendored data pack，不做运行时 API 调用

**理由有二**：(1) 实测证明运行时依赖 census.gov 在国内直接挂；
(2) 运行时 API 让结果不可复现，与我们 benchmark 的可对账叙事冲突。

```
backend/data/population/
  MANIFEST.json              # 每个文件：来源 URL / 下载日期 / 许可 / 口径年份
  us/
    joint.parquet            # 抽样用联合分布（或合成记录）
    marginals.json           # 校验用边际
    attitudes.json
  cn/
    ...
  _global/
    wpp2024_age_sex.csv      # 全球浅覆盖底座
    wdi_country_indicators.csv

scripts/build_population_pack.py   # 一次性构建，境外机器跑
```

**职责下移**：把 [scoping.py:42](../backend/app/services/scoping.py#L42) 的
"**DESIGN** population marginals" 降级为"**选**国家 / 选维度"。
新增 resolver 查 pack；查不到才回退现有 LLM 路径，
**并强制打上 `source: "LLM_ESTIMATED"` 标记**。

> 关键原则：**降级必须可见**。现在的问题不是 LLM 估计本身，
> 而是估计值和真值在下游长得一模一样，没人分得清。

---

## 六、分阶段执行

### P0-1 修三个结构 bug（不依赖任何外部数据）
- `_sample_segment` 改为联合分布抽样接口（先保留 LLM 边际作为退化输入）
- 合并 age 双源：segment 有年龄时以 segment 为准，`_age_for` 仅作 fallback
- agent 上增加 `anchor_layer: "population" | "role"` 标记锚定层
- 填充 `Provenance.sampled_from`
- 文件：`population_from_world.py`、`population_models.py`
- 工作量：**0.5 天**。可立即开始，与数据获取并行。

### P0-2 data pack 骨架 + 全球浅覆盖
- `MANIFEST.json` 格式定稿 + `build_population_pack.py` 骨架
- 落地 UN WPP（全球 age×sex）+ World Bank WDI —— **今天就能下**
- 文件：新增 `backend/data/population/`、`scripts/build_population_pack.py`
- 工作量：**1–2 天**

### P0-3 美国深度层
- 境外机器拉 US Census PUMS → 构建联合分布 → vendor 进 pack
- 接通联合抽样路径，跑一次端到端验证
- 工作量：**2–3 天**（含数据拉取等待）

### P0-4 resolver 接入
- scoping 职责下移；resolver 查 pack；退化路径打 `LLM_ESTIMATED` 标记
- 报告层展示数据来源与口径年份
- 文件：`scoping.py`、`workflow_nodes.py`（marginals 注入处 ~L2253）
- 工作量：**1–2 天**

### P1-5 中国深度层
- 国家统计局分省结构 + CFPS（**待许可确认**）
- 工作量：**2–3 天**

### P1-6 态度层
- WVS Wave 7（**待许可确认**）→ 映射到 persona 的
  `institutional_trust` / `social_trust` / `political_lean`
  （[population_models.py:153](../backend/app/services/population_models.py#L153) 已有字段，
  目前全靠 LLM 生成）
- 工作量：**2–3 天**

### P2-7 对外可见性
- 报告与 persona 卡片展示来源标签、口径年份、缺失留空
- 数据边界与安全声明文档（对标境瞳第 8 节）
- 工作量：**1–2 天**

**合计：单人 2–3 周**可交付「2 国深度 + 全球浅覆盖」的诚实版本。

---

## 七、验收标准（可量化）

1. **联合分布正确性**：抽 1000 个 US public agent，其
   age × education × income 三维交叉表与 PUMS 真实交叉表的
   总变差距离 < 0.05。（当前独立抽样预计 > 0.3）
2. **零静默降级**：任何一个 agent 的人口学字段都能回答"来源是什么"，
   `LLM_ESTIMATED` 与真实抽样在数据里可区分、在 UI 上可见。
3. **可复现**：同一 topic + 同一 pack 版本 → 同一批 agent（已有 seed 机制，需保持）。
4. **口径可申报**：报告能自动写出"人口结构来源：US Census PUMS 2023，
   口径年份 2023"这一行。
5. **不编造**：pack 里没有的维度留空，不由 LLM 补齐。

---

## 八、风险

| 风险 | 影响 | 缓解 |
|---|---|---|
| WVS / CGSS / CFPS 商用许可谈不下来 | 态度层做不成，只剩结构层 | 先做美国（公有领域），态度层降级为内部验证用 |
| 国内网络拉不到主要源 | 阻塞 P0-3 | vendored pack 架构本身就是缓解；需一台境外机器 |
| pack 体积过大不适合进 git | 仓库膨胀 | 超过 100MB 走对象存储 / docker volume，MANIFEST 进仓库 |
| 联合分布抽样改动影响既有 benchmark 复现 | benchmark 结论受影响 | 旧 run 用旧路径，新 pack 版本号写进 run 元数据 |

---

## 九、需要拍板的四件事

1. **深度建成先做哪 2 国？** 建议美国 + 中国。美国数据零许可风险，
   中国是主要客户市场。
2. **是否走 IPUMS 路径？** 走 → 覆盖 100+ 国但必须只分发合成人；
   不走 → 只用公有领域源，覆盖窄但零合规风险。**建议先不走，P1 再评估。**
3. **学术授权源（WVS/CGSS/CFPS）能否进商业产品？** 需法务确认。
   在确认前这三个源只做内部验证。
4. **境外拉数机器**：需要一台能访问 census.gov / worldvaluessurvey.org 的机器
   跑一次 `build_population_pack.py`。用现有部署机还是临时开一台？

---

## 十、明确不做

- 不追 100 国深度建成。分层叙事比虚假覆盖更有说服力。
- 不做运行时 API 调用。
- 不改机构/行业 agent 的生成逻辑——它们本来就不该按人口抽样。
- 不在这一期做客户专属校准层（那是另一条 P2 线）。

---

*v1 · 2026-08-10 · 待确认后开工*
