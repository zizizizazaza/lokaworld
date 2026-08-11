# Loka 部署指南：Vercel（前端）+ Render（后端）

> 零域名、零成本（Vercel Hobby + Render Free）的最小部署路径。
> 适合演示、PR preview、小规模 internal 用户。
> 升级路径在文末。

## 架构

```
GitHub (LAW1223/lokafish)
   ├──→ Vercel 自动 build → https://lokafish-xxx.vercel.app
   │                          │
   │                          │  /api/* 透明代理（vercel.json rewrite）
   │                          ↓
   └──→ Render 自动 build → https://loka-backend.onrender.com
                              │
                              ├─ Flask + gunicorn
                              ├─ Persistent disk → /app/backend/uploads
                              └─ 出站调用 DeepSeek / Zep / Moltbook
```

数据流：浏览器 → Vercel CDN → Vercel 边缘代理 → Render → 外部 LLM。
**前端不需要知道后端 URL**（rewrite 在 Vercel 边缘做掉，浏览器视角同源）。

---

## Step 1 — 部署后端到 Render

**1.1 注册 + 链接 GitHub**

1. https://render.com → Sign up with GitHub
2. 授权访问 `LAW1223/lokafish`

**1.2 用 Blueprint 部署（推荐）**

仓库根有 [`render.yaml`](../render.yaml)，IaC 部署：

1. Dashboard → **New** → **Blueprint**
2. 选 `LAW1223/lokafish` 仓库
3. Render 读 `render.yaml`，自动创建 web service + persistent disk
4. **手动设三个 secret**（render.yaml 里 `sync: false` 的）：
   - `LLM_API_KEY` = `sk-...`（DeepSeek platform key）
   - `ZEP_API_KEY` = `z_1dW...`
   - `MOLTBOOK_API_KEY` = `moltbook_sk_...`
5. 点 **Apply** → Render 开始 build（5-10 分钟）

**1.3 验证后端**

部署完成后 Render 会给一个 URL，例如 `https://loka-backend-xxxx.onrender.com`（free tier 可能有随机后缀）。

```bash
# 健康检查
curl https://loka-backend.onrender.com/health
# 期望: {"status":"ok","service":"MiroFish Backend"}

# 跑一个 plan
curl -X POST https://loka-backend.onrender.com/api/workflow/plan \
  -H 'Content-Type: application/json' \
  -d '{"question":"test scenario","mode":"sandbox","agent_count":100,"max_rounds":10}'
# 期望: {"success":true,"data":{"workflow_id":"wf_...","nodes":[...],"total_est_minutes":...}}
```

如果 plan 返回 200 + 合理 DAG，后端 OK。

**1.4 ⚠️ 把后端真实 URL 写回 `vercel.json`**

如果你的 Render URL 不是 `loka-backend.onrender.com`（free tier 经常带后缀），改 [`vercel.json`](../vercel.json) 第 9 行 `destination`：
```json
"destination": "https://你的-render-url.onrender.com/api/:path*"
```
推 main → Vercel 自动 redeploy。

---

## Step 2 — 部署前端到 Vercel

**2.1 GitHub 集成（推荐）**

1. https://vercel.com/new
2. **Import Git Repository** → 选 `LAW1223/lokafish`
3. 配置（Vite 自动检测，其它都默认）：
   - **Project Name**: `lokafish`
   - **Framework Preset**: `Vite`
   - **Root Directory**: 留空（根目录）
   - **Build Command**: `npm run build`（默认）
   - **Output Directory**: `dist`（默认）
   - **Install Command**: `npm install`（默认）
4. **Environment Variables**: 不需要加（rewrite 在 vercel.json 里写死了 backend URL）
5. **Deploy** → 3 分钟拿到 `https://lokafish-xxxx.vercel.app`

**2.2 验证全链路**

浏览器打开 `https://lokafish-xxxx.vercel.app`：
- Landing 页正常
- 点 **Start Prediction** → 输入问题 → **Generate plan**
- 思考流动画 + plan 渲染（说明 `/api/workflow/plan` 通了）
- F12 → Network → `/api/workflow/plan` 返回 200

如果 plan 卡住或 500：
- F12 看请求 URL（应该是 `https://lokafish-xxxx.vercel.app/api/workflow/plan`，**同源**）
- Render dashboard → loka-backend → Logs 看后端日志
- Render 后端可能在冷启动（free tier 15 min 不用就 sleep，第一次唤醒 ~30s）

---

## Step 3 — 后续运维

### 自动部署
- 推 `main` → Vercel + Render 都自动 build deploy
- PR 推上 → Vercel 自动给 preview URL（不影响生产）

### 看日志
- Vercel: Project → Deployments → 点某个 deploy → Logs
- Render: Service → Logs（实时流）

### 回滚
- Vercel: Deployments → 点旧版 → Promote to Production
- Render: Events → Manual Deploy → 选旧 commit

### 改环境变量
- Render: Environment → 改完点 Save → 自动重启
- Vercel: Settings → Environment Variables → 改完要 redeploy 触发

### Render free tier 唤醒
后端 15 分钟无请求会 sleep，演示前先：
```bash
curl https://loka-backend.onrender.com/health
# 等 30 秒返回，之后就一直热的
```

或者写个 cron 每 14 分钟 ping 一次（uptimerobot.com 免费）。

---

## 已知限制

| 限制 | 原因 | 缓解 |
|---|---|---|
| Render free tier sleep | 15 分钟 idle 自动 sleep | 升 Starter $7/mo（永不 sleep）|
| 512 MB RAM 不够跑 OASIS 2000 agents | free 内存上限 | 升 Standard $25/mo（2GB）；或保持 demo 规模 `TARGET_AGENT_COUNT=500` |
| 1 GB persistent disk | free 磁盘上限 | 升 Standard 后可挂 10+ GB |
| Render free 区域少 | free 仅 Oregon | 升后可选 Frankfurt / Singapore 等 |
| Vercel rewrite 计入函数调用 | 100k/月限额 | 100k 够 ~1 万次 plan；需要更多升 Pro |

## 升级路径

**演示阶段（现在）**：
- Vercel Hobby + Render Free = $0/月
- 限制：跑不了大 OASIS、后端会 sleep

**早期产品（5-10 个用户）**：
- Vercel Hobby + Render Starter ($7/月)
- 永不 sleep，512 MB 够，OASIS 限规模

**正式产品（100+ 用户）**：
- Vercel Pro ($20/月) + Render Standard ($25/月) = $45/月
- 2 GB RAM 跑全规模 OASIS
- 多 region

**进一步规模化**：迁到 Fly.io / 自托管 K8s（参考 [phase-4-operations.md](../docs/dev/phases/phase-4-operations.md) 的 Cloud Hosted Stack）

---

## 故障排查

### Render build 失败
- Logs 第一条：`COPY locales/ /app/locales/` 失败 → `rootDir` 不是仓库根（render.yaml 已设 `rootDir: .`，应该没问题）
- `pip install` 超时 → camel-oasis 依赖很多，耐心等；free 实例慢

### 前端打开白屏
- F12 Console 看 JS 错
- 大概率是 `vercel.json` 的 `destination` 写错了 backend URL

### Plan 一直转圈
- F12 → Network → `/api/workflow/plan` 看 status code
- 如果 504：Render 在冷启动，等 30s 再点
- 如果 500：Render Logs 看异常（多半是 LLM_API_KEY 没配 / DeepSeek 限流）

### Workflow 跑到 OOM
- Render Logs 看到 `Killed`
- 把 `TARGET_AGENT_COUNT` 调到 200，或升 Standard plan
