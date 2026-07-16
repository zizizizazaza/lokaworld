# Studio 后端接入 · 问题清单与进度追踪

> 背景:`#studio`(左右双栏单会话界面,前端原型见 `src/screens/studio.js`)已完成第一轮后端接入
> (commit `fb0b30b`:analyze-topic → plan → run → timeline 事件消费 → 完成态真实数据)。
> 本文件追踪接入后发现的遗留问题。**约定:每完成一项,把状态从 ⬜ 改为 ✅ 并附 commit。**
>
> 接入原则:**不改动 studio 的交互设计**——渲染函数不动,只通过 `*Now()` 数据源间接层
> 把 mock(SIM 剧本)换成真实数据;无真实 run 时自动回退 mock,离线 demo 不受影响。

---

## A 类:Studio 数据层(前端修,零交互改动)

| 状态 | # | 问题 | 根因 | 修法 |
|---|---|---|---|---|
| ✅ `98bd5db` | A1 | 因果图挤成一团大球,没有 simulation 页的星云感 | 引擎相同(kg-3d 力导),但只喂了 ~17 个世界枢纽,没挂 agent 层;节点尺寸映射偏大 | 消费 `agent_spawned.node_id`,把每个 agent 作为小节点(size 4-5)挂到所属世界枢纽,增量 `kgHandle.rebuild()`;缩小枢纽尺寸映射 |
| ✅ `68db7c1` | A2 | Step-2 卡/人口 Tab 群体卡的群体名与计数是 mock(342/79/81/116/66、Global IBs 等) | ① `axis_expanded`/`stakeholder_added` 事件未消费;② 她的 `ORG_AGENT_COUNT`/`SIM.step2` mock 常量;③ 上游 B2 导致 analyze-topic 返回空轴时保留了 mock 群体 | 事件驱动重建 `state.axes` 与计数并刷新她的 Step-2 卡;群体 agent 数改为按真实 faction 分组统计;analyze 返回空轴时清空 mock 群体(显示"运行时招募"占位) |
| ✅ `98bd5db` | A3 | 图谱 overlay 停留在 "Forming the world model…" 不翻转 | `worldOverlayHtml` 的翻转条件只看 stageIdx,没算 `LIVE.world` 已到达 | `world_built` 消费时翻转 overlay 文案为真实统计 |
| ✅ `68db7c1`+`e1784a4` | A4 | Discussion Tab:话题全堆 Round 0、54 个话题爆炸、回复数全 0(内容本身是真的) | v1 事件归组太粗:round 字段为 0/缺失;每条 post 动作都当新话题;回复按 target_name 匹配真实事件匹配不上 | 模拟结束后 Discussion 切 `GET /api/simulation/<sim_id>/posts` + `/comments` 渲染真实线程(simulation_id 经 `GET /api/simulation/list?project_id=` 查询);运行中保留现有粗粒度流 |
| ✅ `98bd5db` | A5 | 完成后聊天里的报告卡片是 mock 标题(美联储剧本)、总结气泡写 "Ran 150 agents"(实际 100) | ① `recordReport()` 仍从 SIM 常量取标题/统计;② 完成回调 `finish()` 把 `LIVE.active` 置 false 早于 `startRunSimDone()`,`agentTotalNow()` 回落 mock | 报告卡片读 `state.realReport` 的标题与真实统计;修完成顺序(先跑完成链再降 LIVE 旗) |
| ✅ `98bd5db` | A6 | Report Tab 不渲染 `[[chart:*]]` 图表和 Real-world sources 引用区 | 她的 `renderRealReport` 是最小实现:直接塞 HTML 正文,无图表管线、无 references 渲染(数据都在 bundle 里:`analytics` + `report.references`) | 复用 #report 页现成的 inline-charts 管线渲染占位符;补 references 区块 |
| ✅ `f4664bd` | A7 | 无会话历史:完成报告后刷新全丢;个人页 Open report 仍跳老 #report 页 | studio 每次进入都 `start()` 重置;dashboard 的 onOpenReport 路由到 screen 4 | ① `#studio?project=<id>` 触发 `restoreSession`:取项目 bundle + 用归档时间线(`fetchRunTimeline(run_id, 0)`)**瞬时回放**过同一个事件消费器,重建对话记录/图谱/人口/讨论/报告;② dashboard Open report 改跳 `goToScreen(9, {project})`(index 9 已在 PROJECT_SCREENS 白名单);无 run_id 的老项目降级为只读 Tab |
| ✅ `718110f` | A8 | 运行中的 run 刷新页面后不恢复(reattach) | 会话状态全在内存,studio 没有 reattach 机制(dashboard 的 active 卡片有 run_id 可用) | 进入 studio 时查 dashboard active 桶,有活跃 run 则回放已有事件(cursor=0)+ 恢复轮询;或 localStorage 存 run_id |

## B 类:后端(小修)

| 状态 | # | 问题 | 根因 | 归属/修法 |
|---|---|---|---|---|
| ✅ `98bd5db` | B1 | 报告中英混合:章节标题英文、正文中文 | `report_agent` 的章节正文有 `_strict_language_directive()`(跟随问题语言),但大纲规划 `plan_outline` 的提示词没有语言指令 | 我修(report 侧):plan_outline 补同一条语言指令 |
| ✅ `2563fd0` | B2 | `generate_axes` 对部分话题返回 0 条轴走兜底(后端日志反复出现 `generate_axes returned 0 axes — falling back`),导致 A2 的 mock 群体错配 | 同事的 `stakeholder_expander.generate_axes`,原因待查(可能是输出解析或提示词) | **转同事排查** |
| ✅ `2563fd0` | B3 | 人设卡 country 全是"中国"(新加坡话题也是) | `oasis_profile_generator` 里 country 缺省写死 `"中国"` 兜底 | 一行修:按世界节点地域填充或缺省留空;动手前和同事打招呼(他的人口代码) |

## C 类:交互/产品决策(需与前端同事对齐)

| 状态 | # | 问题 | 说明 |
|---|---|---|---|
| ✅ `9e61621` | C1 | Step 5(Distill)约 10 分钟空窗:右上显示 Stage 5 进行中,左栏没有任何过程卡 | 她的 mock 里 distill 是瞬时的,没设计过程卡。时间线有 `report_section_start/chunk/end` 事件(实测一次 run 215 条 chunk)可做"正在撰写第 N/6 章"流式过程卡——**新增卡片需她设计/同意** |
| ✅ `9e61621`(提问式) | C2 | 报告阶段追问(底部 composer)是假 resim:1.1 秒动画+mock 数字抖动 | **提问式**已确认可复用 #report 页 "Ask the model" 机制:`POST /api/chat/stream`(SSE,无状态,报告全文做 context)→ 抽共享模块 `src/lib/report_chat.js`,studio 左栏聊天流原生适配,~1-2 小时;**改假设式**("改成 12 周重跑")后端只有全量重跑,她 mock 承诺的"数字原地更新+高亮"无对应能力——需产品拍板。接入后对改假设类请求回复引导语,导向已接真的 Config"更新并重播" |
| ⬜ | C3 | composer 占位符里的 "inject an event"(中途注入事件)与 Config 页 assumptions 滑杆 | 后端完全没有对应能力。建议她先把 "inject an event" 从占位符文案中拿掉;assumptions 滑杆要么触发全量重跑要么隐藏——产品决策 |

---

## 建议执行顺序

1. **第一批(报告体验,用户最先看到):A5 + A6 + B1**
2. **第二批(图谱观感):A1 + A3**
3. **第三批(数据真实性):A2 + A4**
4. **并行转出:B2、B3 转同事;C1/C2/C3 拉上前端同事对齐一次**
5. **对齐后:C2 提问式接入(方案已验证可行)**

## 已完成的接入(背景参考)

- ✅ analyze-topic 后台并行调用,决策核心/轴替换 mock(交互无感)— `fb0b30b`
- ✅ Step 1 阻塞到 analyze-topic 落地才出现(模板组织不再冒充真实结构;30s 超时兜底 + 分析失败明示警告;startRealRun 仅在真分析/用户手改时携带 topic_analysis,否则后端自行分析;手改后 late 分析不再覆盖)— `f8b9897`
- ✅ Step 2 从属树接真实归属:generate_axes 同一次调用带出每轴 owner(确认过 structure 时输出对象形式,容错降级为空 owner),analyze-topic 响应加 axis_owners,前端按组织名映射回 `by`;axis_expanded 事件按确认轴快照携带归属——群体不再全堆 Unassigned(归属仅用于展示,DAG 仍收纯字符串轴)— `c9be45a`
- ✅ "Who's asking?"(个人/组织)接入真实管线:audience 走 analysis_focus 同款路径(plan → DAG → NodeContext → /api/report/generate → ReportAgent),每章节注入受众框架指令,recommendations/strategy/exec-summary 类章节最强(个人=敞口/时机/个人行动,组织=战略选项/政策杠杆/风险治理);不改模拟结构(angle 仍由话题分类决定)— `714abaa`
- ✅ Population 弹窗接真人设:懒加载 GET /api/simulation/<sid>/profiles 合并进 LIVE.agents(age/gender/MBTI/country/真 bio/2000字 persona/interested_topics);live 数据不再显示 Fed 模板四卡与 fallback chips(伪造内容同 DISC_OPINIONS 一律 gate),取数中显示加载态、到达后弹窗原地升级;机构账号 age 显示 —(虚拟年龄不冒充数据)— `bb79f91`
- ✅ Studio 主页着陆接真实数据(Ellie 新主页层合并后):Recents = 真实项目列表(list 的 requirement 回退 DAG question),点击行走 restoreSession + URL 盖章;Pin/Rename 走 localStorage,Delete 走新的 DELETE /api/project/<id>(所有权校验,删 DB 行 + 项目目录);左下角显示真实登录身份;mock jumpToComplete 回放移除 — `4ddafe7`
- ✅ Run → plan(携带用户编辑的 structure/axes)+ run;401/403/429 错误处理 — `fb0b30b`
- ✅ timeline 事件消费器(2s 游标轮询):agents_total / agent_spawned / world_built / round_progress / round_action / node_completed / node_failed — `fb0b30b`
- ✅ 完成态:project_id → loadRealData 填图谱/报告 Tab;人口/讨论 Tab 读 LIVE 数据 — `fb0b30b`
- ✅ 失败/取消状态化为聊天气泡并恢复确认卡 — `fb0b30b`
