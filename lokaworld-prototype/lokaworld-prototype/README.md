# LokaWorld 模拟文明 · 交互原型源码

## 目录
- pages/01B-world-iceblue.dc.html  世界首页（冰蓝，主方案）
- pages/05-exchange.dc.html        LOKA 交易所（模拟盘）
- pages/02-org-archive.dc.html     组织档案
- pages/03-create.dc.html          创造页
- pages/01A-world-acid.dc.html     世界首页（酸性风格，备选）
- pages/04-share-poster.dc.html    分享海报（酸性风格）
- assets/city-isometric.svg        等距城市插画（独立 SVG）
- assets/city_generator.py         生成城市插画的 Python 脚本

## 注意
.dc.html 是设计画布的组件格式，依赖画布运行时（support.js），
用了 {{变量}}、<sc-for>、<sc-if> 等模板语法，不能直接在浏览器里双击打开。
可作为前端开发的参考：结构、样式、交互逻辑（每个文件底部的 Component 类）都在里面。

页面中的价格、人口、居民等均为示例数据，带 [金额]、[N] 的为占位符。
