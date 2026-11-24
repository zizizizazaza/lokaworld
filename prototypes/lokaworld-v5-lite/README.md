# LOKA Civilization

LOKA 的文明模拟，纯前端 demo。下一步的方向是《瘟疫公司》式的经济沙盘加帖子：一个剧本是一个帖子，每个人玩的一局是一条回复。方案见 [docs/LokaWorld-经济沙盘与帖子-完整逻辑-v0.1.md](docs/LokaWorld-经济沙盘与帖子-完整逻辑-v0.1.md)。

- 没有后端，也没有 npm 运行时依赖。所有数据存在浏览器的 localStorage。
- 页面是原生 ES 模块，必须通过 http 打开，不能直接双击 html。

## 运行

```bash
npm install
npm run dev      # 开发服务器，打开终端里给出的地址
npm run build    # 打包到 dist/，可以直接部署到任何静态托管
```

不想装依赖的话，任何静态服务器都能跑，例如 `npx serve .`。

## 页面

| 导航 | 文件 | 现状 |
|---|---|---|
| 模拟 | `map.html` | 世界地图（地球 Online）。目前跑的还是旧的「题目推演 + 文明演化」流程，以后换成经济沙盘 |
| 帖子 | `posts.html` | 占位页 |
| 我的 | `me.html` | 我的局 / 组织 / 邀请，可用 `#runs`、`#org`、`#invite` 直接打开对应标签 |
| — | `create-org.html` | 建组织：岗位、规矩、发布后生成指纹 |

`index.html` 会自动跳到 `map.html`。

## 文件

| 文件 | 作用 |
|---|---|
| `map.js`、`map-stage.js`、`map-share.js`、`map-guide.js`、`map.css`、`world-stage.css` | 模拟页：地图、面板、分享、新手引导 |
| `period.js`、`civ.js`、`civ-topics.js`、`sandbox.js`、`map-questions.js`、`state.js`、`settle-view.js` | 旧的题目推演和文明演化逻辑。地图页还在用，沙盘引擎接上之后删掉 |
| `runs.js` | 「一局」的统一记录（`loka.lite.runs.v1`）：剧本、种子、行动序列、结局。复刻要靠它，目前还没有地方写入 |
| `me.js`、`me-orgs.js`、`me-invites.js`、`me.css` | 我的 |
| `create-org.js`、`ontology.js`、`builder.css` | 建组织 |
| `invites.js` | 邀请记录 |
| `page.css` | 帖子和我的共用的页头和基础样式 |
| `nte.css` | 异环风格的组件样式，规范见 [docs/异环风格UI规范.md](docs/异环风格UI规范.md) |

## localStorage

所有 key 都以 `loka.lite.` 开头。清空这些 key 就能回到初始状态；地图页的工具栏里也有「重置」按钮。

## 外部资源

- MapLibre GL 4.7.1（jsDelivr CDN）、openfreemap 地图瓦片
- Google Fonts：Archivo、Noto Sans SC

国内网络下 Google Fonts 基本加载不了，jsDelivr 也不稳定，页面会退回系统字体。正式部署前要换成国内镜像或自托管。

## 来历

从 [lokaworld](https://github.com/hetu-project/lokaworld) 仓库的 `prototypes/lokaworld-v5-lite` 拆出来，保留了 git 历史。拆分前的完整版本（城市、交易所、档案馆）在原仓库的 tag `v5-lite-final` 上。
