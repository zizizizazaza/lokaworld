#!/usr/bin/env python3
"""Render Sim28 XHS High-Density Editorial Magazine Carousel (8 PNGs, 1200x1600):
《AI模拟10万次未来10年：180种活法谁先返贫？》
Reads real numbers directly from /Users/zzz/Downloads/loka-world-x-ops/videos/sim28/sim28_real_data.json
"""
import json
import os
from playwright.sync_api import sync_playwright

DATA_PATH = "/Users/zzz/Downloads/loka-world-x-ops/videos/sim28/sim28_real_data.json"
OUT_DIR = "/Users/zzz/Downloads/loka-world-x-ops/xhs-growth/deliverables/2026-12-24-ai-10yr-180-lives"
W, H = 1200, 1600


def fmt_w(v: int) -> str:
    sign = "-" if v < 0 else ""
    av = abs(v) / 10000.0
    if av >= 100:
        return f"{sign}¥{av:.0f}万"
    return f"{sign}¥{av:.1f}万"


BASE_CSS = f"""
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {W}px; height: {H}px; overflow: hidden;
    background: #F6F2E9;
    font-family: "PingFang SC", "Hiragino Sans GB", -apple-system, sans-serif;
    color: #1A1916;
  }}
  .page {{
    position: relative; width: {W}px; height: {H}px;
    padding: 58px 76px 56px;
    display: flex; flex-direction: column;
    background:
      linear-gradient(rgba(26,25,22,0.032) 1px, transparent 1px),
      linear-gradient(90deg, rgba(26,25,22,0.032) 1px, transparent 1px),
      #F6F2E9;
    background-size: 40px 40px;
  }}
  .masthead {{
    display: flex; justify-content: space-between; align-items: center;
    padding-bottom: 18px; border-bottom: 1.5px solid #1A1916;
    font-family: "SF Mono", Menlo, "PingFang SC", sans-serif;
    font-size: 20px; font-weight: 700; letter-spacing: 0.8px; color: #2D2A24;
  }}
  .folio {{
    margin-top: auto; padding-top: 18px; border-top: 1px solid #C8C0B0;
    display: flex; justify-content: space-between; align-items: center;
    font-family: "SF Mono", Menlo, "PingFang SC", sans-serif;
    font-size: 18px; font-weight: 600; color: #6E675B; letter-spacing: 0.6px;
  }}
  .kicker {{
    margin-top: 34px; display: flex; align-items: baseline; gap: 14px;
    font-family: "SF Mono", Menlo, sans-serif; font-size: 20px; font-weight: 700;
    color: #0E6245; letter-spacing: 0.8px;
  }}
  .kicker .num {{ font-family: Georgia, serif; font-size: 40px; font-weight: 900; }}
  h2.title {{
    margin-top: 8px;
    font-family: "Songti SC", "STSong", Georgia, serif;
    font-size: 58px; font-weight: 900; line-height: 1.18; color: #161512;
  }}
  .sub {{
    margin-top: 12px; font-size: 24px; color: #5B5449; line-height: 1.45; font-weight: 500;
  }}
  .yen {{ font-family: "PingFang SC", sans-serif; font-weight: 700; }}
  .hl-y {{ background: linear-gradient(transparent 54%, #F4DD7A 54%, #F4DD7A 94%, transparent 94%); padding: 0 6px; }}
  .red {{ color: #B83320; }} .green {{ color: #0E6245; }} .amber {{ color: #9E5E06; }} .ink {{ color: #1A1916; }}
  .divider {{ height: 2px; background: #1A1916; margin: 24px 0; }}
  .thin-div {{ height: 1px; background: #D2CBB8; margin: 18px 0; }}
  .callout {{
    margin-top: 24px; padding: 20px 24px;
    border-left: 6px solid #0E6245; background: rgba(14,98,69,0.06);
    font-size: 24px; line-height: 1.5; color: #26231E; font-weight: 600;
  }}
  .callout.warn {{ border-left-color: #B83320; background: rgba(184,51,32,0.06); }}
  .note-foot {{ margin-top: 14px; font-size: 19px; color: #6E675B; line-height: 1.4; }}
"""


def build_cover_a(d: dict) -> str:
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><style>{BASE_CSS}
    .eyebrow {{ margin-top: 56px; font-family: "SF Mono", Menlo, sans-serif; font-size: 22px; font-weight: 700; letter-spacing: 1.5px; color: #B83320; }}
    .hero {{ margin-top: 20px; font-family: "Songti SC", "STSong", Georgia, serif; font-size: 98px; font-weight: 900; line-height: 1.15; color: #151411; }}
    .hero .hl {{ background: linear-gradient(transparent 56%, #F3DA72 56%, #F3DA72 95%, transparent 95%); padding: 0 8px; }}
    .pill-row {{ margin-top: 44px; display: flex; align-items: center; gap: 18px; }}
    .pill-row .line {{ flex: 1; height: 1.5px; background: #1A1916; }}
    .pill {{ background: #0E6245; color: #FFFDF8; padding: 14px 34px; border-radius: 99px; font-size: 26px; font-weight: 700; letter-spacing: 0.6px; }}
    .stats-grid {{ margin-top: 54px; display: grid; grid-template-columns: 1fr 1fr; border-top: 1.5px solid #C8C0B0; border-bottom: 1.5px solid #C8C0B0; }}
    .st-box {{ padding: 42px 26px 40px 4px; }}
    .st-box + .st-box {{ padding-left: 38px; border-left: 1.5px solid #C8C0B0; }}
    .st-tag {{ font-family: "SF Mono", Menlo, sans-serif; font-size: 19px; font-weight: 700; color: #6E675B; letter-spacing: 1px; margin-bottom: 14px; }}
    .st-num {{ font-family: Georgia, serif; font-size: 92px; font-weight: 900; line-height: 1.02; }}
    .st-num .u {{ font-family: "Songti SC", serif; font-size: 46px; margin-left: 6px; }}
    .st-head {{ margin-top: 16px; font-size: 32px; font-weight: 800; color: #161512; }}
    .st-desc {{ margin-top: 10px; font-size: 23px; color: #5C5549; line-height: 1.48; }}
    .cta-bar {{ margin-top: 54px; background: #171613; color: #FBF8F1; padding: 28px 34px; display: flex; justify-content: space-between; align-items: center; font-size: 27px; font-weight: 700; }}
    .cta-bar .arr {{ color: #F3DA72; font-size: 32px; }}
    </style></head><body><div class="page">
      <div class="masthead"><span>◉ LOKA LAB · 社会与财富实验</span><span>SIM 28 · DEC 24</span></div>
      <div class="eyebrow">108,000 MAIN RUNS + 36,000 CITY PAIRS · 2026–2036</div>
      <div class="hero">AI模拟10万次<br/>未来10年，<br/><span class="hl">谁先返贫？</span></div>
      <div class="pill-row"><div class="line"></div><div class="pill">180 种普通人活法 · 3 轮递进实测</div><div class="line"></div></div>
      <div class="stats-grid">
        <div class="st-box">
          <div class="st-tag">KEY FINDING 01 · AI WASH</div>
          <div class="st-num red">-33<span class="u">名</span></div>
          <div class="st-head">观望白领断崖暴跌</div>
          <div class="st-desc">同为普通执行白领<br/>用不用 AI 差出 56 个身位</div>
        </div>
        <div class="st-box">
          <div class="st-tag">KEY FINDING 02 · WEALTH FLIP</div>
          <div class="st-num ink">215<span class="u">万</span></div>
          <div class="st-head">80万被负3万反超</div>
          <div class="st-desc">殷实家庭踩中两个死穴<br/>55.8% 返贫败至负 2.5 万</div>
        </div>
      </div>
      <div class="cta-bar"><span>左滑看 180 种活法的完整榜单与 3 条保命公式</span><span class="arr">→</span></div>
      <div class="folio"><span>LOKA WORLD 10-YEAR AI EXPERIMENT</span><span>01 — 07</span></div>
    </div></body></html>"""


def build_cover_b() -> str:
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{ width: {W}px; height: {H}px; overflow: hidden; background: #141413; font-family: "PingFang SC", -apple-system, sans-serif; color: #F7F4EC; }}
    .wrap {{ width: {W}px; height: {H}px; padding: 66px 72px 54px; display: flex; flex-direction: column; }}
    .top {{ display: flex; justify-content: space-between; font-family: "SF Mono", Menlo, sans-serif; font-size: 20px; font-weight: 700; color: #E4C687; padding-bottom: 18px; border-bottom: 1px solid rgba(255,255,255,0.14); }}
    .hero {{ margin-top: 48px; text-align: center; }}
    .hero h1 {{ font-family: "Songti SC", Georgia, serif; font-size: 74px; font-weight: 900; line-height: 1.24; color: #FFFFFF; }}
    .hero h1 .g {{ color: #F3D37A; }}
    .hero p {{ margin-top: 18px; font-family: "SF Mono", Menlo, sans-serif; font-size: 21px; color: rgba(247,244,236,0.68); letter-spacing: 1px; }}
    .bento {{ margin-top: 52px; display: grid; grid-template-columns: 1fr 1fr; gap: 22px; flex: 1; max-height: 740px; }}
    .tile {{ background: #21201E; border: 1.5px solid rgba(255,255,255,0.12); border-radius: 26px; padding: 34px 30px; display: flex; flex-direction: column; justify-content: space-between; }}
    .tile.win {{ background: #0E3B2B; border-color: rgba(125,211,176,0.48); }}
    .t-en {{ font-family: "SF Mono", Menlo, sans-serif; font-size: 18px; font-weight: 700; color: rgba(247,244,236,0.58); letter-spacing: 0.8px; }}
    .t-name {{ font-size: 32px; font-weight: 800; color: #F7F4EC; margin-top: 8px; line-height: 1.28; }}
    .t-num {{ font-family: Georgia, "Songti SC", serif; font-size: 72px; font-weight: 900; margin-top: 18px; }}
    .t-num.r {{ color: #F08578; }} .t-num.y {{ color: #F3D37A; }} .t-num.g {{ color: #7DD3B0; }}
    .t-note {{ font-size: 22px; color: rgba(247,244,236,0.78); margin-top: 8px; }}
    .bar {{ margin-top: 40px; background: #F3D37A; color: #161512; border-radius: 18px; padding: 26px 34px; display: flex; justify-content: space-between; align-items: center; font-size: 28px; font-weight: 800; }}
    .foot {{ margin-top: auto; padding-top: 22px; display: flex; justify-content: space-between; font-family: "SF Mono", Menlo, sans-serif; font-size: 18px; color: rgba(247,244,236,0.45); }}
    </style></head><body><div class="wrap">
      <div class="top"><span>LOKA LAB · 108,000 SIMULATIONS</span><span>PK COVER B · 1/7</span></div>
      <div class="hero"><h1>AI模拟10万次未来10年：<br/><span class="g">180种活法谁先返贫？</span></h1><p>3 ROUNDS · 120 MONTHS · ZERO DOWN-PAYMENT CHEAT</p></div>
      <div class="bento">
        <div class="tile"><div><div class="t-en">NO AI → AI WASH</div><div class="t-name">观望不用AI白领</div></div><div><div class="t-num r">跌33名</div><div class="t-note">比用AI白领差出56个身位</div></div></div>
        <div class="tile"><div><div class="t-en">REALITY CHECK</div><div class="t-name">全职创业真实账</div></div><div><div class="t-num y">亏58.7%</div><div class="t-note">中位负2.2万，却占前1%全部</div></div></div>
        <div class="tile"><div><div class="t-en">80W VS -3W</div><div class="t-name">80万踩死穴败光</div></div><div><div class="t-num r">差215万</div><div class="t-note">高杠杆+月光55.8%返贫</div></div></div>
        <div class="tile win"><div><div class="t-en">RANK #1 WINNER</div><div class="t-name">主业+AI副业+复投</div></div><div><div class="t-num g">275.9万</div><div class="t-note">0%返贫 · 77.5%进前10%</div></div></div>
      </div>
      <div class="bar"><span>滑开看方差拆解、排名洗牌与 3 条保命公式</span><span>→</span></div>
      <div class="foot"><span>LOKA WORLD SIMULATION</span><span>01 — 07</span></div>
    </div></body></html>"""


def build_p2_rules() -> str:
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><style>{BASE_CSS}
    .grid4 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; margin-top: 26px; }}
    .sw-card {{ background: #FFFDF8; border: 1.5px solid #1A1916; border-radius: 14px; padding: 24px 26px; }}
    .sw-head {{ display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 14px; }}
    .sw-title {{ font-size: 28px; font-weight: 800; color: #161512; }}
    .sw-cnt {{ font-family: "SF Mono", Menlo, sans-serif; font-size: 20px; font-weight: 700; color: #0E6245; }}
    .tags {{ display: flex; flex-wrap: wrap; gap: 10px; }}
    .tag {{ background: #EFEADF; border: 1px solid #C8C0B0; padding: 8px 14px; border-radius: 8px; font-size: 21px; font-weight: 600; color: #26231E; }}
    .eq-bar {{ margin-top: 26px; background: #1A1916; color: #F7F4EC; padding: 22px 24px; border-radius: 12px; text-align: center; font-size: 25px; font-weight: 800; white-space: nowrap; }}
    .eq-bar span {{ color: #F3DA72; }}
    .rounds {{ margin-top: 26px; display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; }}
    .rd {{ border-top: 4px solid #0E6245; background: rgba(255,253,248,0.85); padding: 18px 18px; border-radius: 0 0 10px 10px; }}
    .rd.r2 {{ border-top-color: #B83320; }} .rd.r3 {{ border-top-color: #9E5E06; }}
    .rd b {{ font-size: 22px; display: block; margin-bottom: 6px; }}
    .rd span {{ font-size: 19px; color: #5B5449; line-height: 1.42; display: block; }}
    .hard-list {{ margin-top: 22px; font-size: 21px; color: #3D382F; line-height: 1.55; padding: 18px 22px; background: rgba(184,51,32,0.05); border: 1px solid rgba(184,51,32,0.25); border-radius: 10px; }}
    </style></head><body><div class="page">
      <div class="masthead"><span>◉ LOKA LAB · 社会与财富实验</span><span>PART 01 / 06</span></div>
      <div class="kicker"><span class="num">01</span><span>TRANSPARENT MODEL RULES</span></div>
      <h2 class="title">先把 4 个现实开关摆上桌</h2>
      <div class="sub">不靠感觉灌鸡汤，全部写进 120 个月逐月现金流代码，<b>t=0 严格同净资产</b>。</div>
      <div class="grid4">
        <div class="sw-card"><div class="sw-head"><span class="sw-title">① 职业底盘</span><span class="sw-cnt">5 档</span></div><div class="tags"><span class="tag">标准执行白领</span><span class="tag">专业/强人际</span><span class="tag">体制内/稳岗</span><span class="tag">主业+AI副业</span><span class="tag">全职创业</span></div></div>
        <div class="sw-card"><div class="sw-head"><span class="sw-title">② AI 应对方式</span><span class="sw-cnt">3 档</span></div><div class="tags"><span class="tag">观望不用AI</span><span class="tag">深度用AI提效</span><span class="tag">追风口烧试错</span></div></div>
        <div class="sw-card"><div class="sw-head"><span class="sw-title">③ 负债杠杆</span><span class="sw-cnt">3 档</span></div><div class="tags"><span class="tag">零负债租房</span><span class="tag">理性房贷 28%</span><span class="tag">高杠杆硬扛 54%</span></div></div>
        <div class="sw-card"><div class="sw-head"><span class="sw-title">④ 结余习惯</span><span class="sw-cnt">4 档</span></div><div class="tags"><span class="tag">月光透支</span><span class="tag">纯存保本</span><span class="tag">稳健定投</span><span class="tag">技能复投</span></div></div>
      </div>
      <div class="eq-bar">5 × 3 × 3 × 4 = <span>180 种普通人活法</span> · 跑满 <span>108,000 次</span>（另附 36,000 城际配对）</div>
      <div class="rounds">
        <div class="rd"><b>世界 A · 无 AI 常态</b><span>36,000 次公平 ¥10万起跑，测基线座次。</span></div>
        <div class="rd r2"><b>世界 B · AI 加速 10 年</b><span>36,000 次公平 ¥10万，叠加 AI 降薪裁员波。</span></div>
        <div class="rd r3"><b>世界 C · 家底+城际</b><span>36,000 次 -¥3万/10万/80万 + 一线/二三线。</span></div>
      </div>
      <div class="hard-list"><b>写进代码的硬现实（零作弊）：</b>房贷月供按各自收入挂钩，<b>首付记为等额垫资抵消</b>（租买第 0 月净资产完全相等）；高息消费贷年息 16.5% · 法拍折价 22% · <b>无个人破产一键清零</b> · 突发大病与裁员空窗。</div>
      <div class="folio"><span>01 / MODEL RULES · SEED 20262036</span><span>02 — 07</span></div>
    </div></body></html>"""


def build_p3_ai_shuffle(d: dict) -> str:
    drops = d["ai_shuffle_a_to_b"]["biggest_drops"][:3]
    rises = d["ai_shuffle_a_to_b"]["biggest_rises"][:3]
    by_ai = d["world_b_ai_wave"]["by_ai_mode"]
    drop_rows = "".join(
        f'<div class="sh-row"><div class="sh-name">{r["name"].replace("·", " · ")}</div>'
        f'<div class="sh-meta"><span>#{r["rank_no_ai"]} → #{r["rank_ai"]}</span><span class="badge r">{r["rank_delta"]}名</span></div></div>'
        for r in drops
    )
    rise_rows = "".join(
        f'<div class="sh-row"><div class="sh-name">{r["name"].replace("·", " · ")}</div>'
        f'<div class="sh-meta"><span>#{r["rank_no_ai"]} → #{r["rank_ai"]}</span><span class="badge g">+{r["rank_delta"]}名</span></div></div>'
        for r in rises
    )
    ai_bars = ""
    colors = ["#8D8576", "#0E6245", "#B83320"]
    max_nw = max(x["median_nw"] for x in by_ai)
    for idx, row in enumerate(by_ai):
        w = int(row["median_nw"] / max_nw * 100)
        ai_bars += f"""
        <div class="ab-row">
          <div class="ab-top"><b>{row['label']}</b><span>中位 {fmt_w(row['median_nw'])} · 返贫 {row['poor_pct']}% · 进前10% {row['top10_pct']}%</span></div>
          <div class="ab-track"><div class="ab-fill" style="width:{w}%; background:{colors[idx]};"></div></div>
        </div>"""
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><style>{BASE_CSS}
    .cols {{ display: grid; grid-template-columns: 1fr 1fr; gap: 24px; margin-top: 26px; }}
    .panel {{ background: #FFFDF8; border: 1.5px solid #1A1916; border-radius: 14px; padding: 24px; }}
    .p-head {{ font-size: 24px; font-weight: 800; padding-bottom: 12px; border-bottom: 2px solid #1A1916; margin-bottom: 10px; }}
    .p-head.r {{ color: #B83320; border-bottom-color: #B83320; }} .p-head.g {{ color: #0E6245; border-bottom-color: #0E6245; }}
    .sh-row {{ padding: 14px 0; border-bottom: 1px dotted #C8C0B0; }}
    .sh-row:last-child {{ border-bottom: none; }}
    .sh-name {{ font-size: 21px; font-weight: 700; color: #1A1916; line-height: 1.38; }}
    .sh-meta {{ margin-top: 8px; display: flex; justify-content: space-between; align-items: center; font-family: "SF Mono", Menlo, sans-serif; font-size: 20px; color: #5B5449; font-weight: 700; }}
    .badge {{ padding: 4px 12px; border-radius: 8px; color: #fff; font-size: 20px; font-weight: 800; }}
    .badge.r {{ background: #B83320; }} .badge.g {{ background: #0E6245; }}
    .ai-box {{ margin-top: 28px; background: #FFFDF8; border: 1.5px solid #1A1916; border-radius: 14px; padding: 24px 28px; }}
    .ab-row {{ margin-top: 18px; }}
    .ab-top {{ display: flex; justify-content: space-between; align-items: baseline; font-size: 22px; margin-bottom: 8px; }}
    .ab-top span {{ font-size: 20px; color: #5B5449; font-weight: 600; }}
    .ab-track {{ height: 22px; background: #EAE4D7; border-radius: 99px; overflow: hidden; }}
    .ab-fill {{ height: 100%; border-radius: 99px; }}
    </style></head><body><div class="page">
      <div class="masthead"><span>◉ LOKA LAB · 社会与财富实验</span><span>PART 02 / 06</span></div>
      <div class="kicker"><span class="num">02</span><span>AI SHOCK RANK SHUFFLE (A → B)</span></div>
      <h2 class="title">同是普通白领，差出 56 个身位</h2>
      <div class="sub">世界 A（无 AI 常态）→ 世界 B（2026–2036 AI 加速），同起点 ¥10万重排 180 种活法。</div>
      <div class="cols">
        <div class="panel"><div class="p-head r">▼ 暴跌最惨 Top 3</div>{drop_rows}</div>
        <div class="panel"><div class="p-head g">▲ 逆袭最猛 Top 3</div>{rise_rows}</div>
      </div>
      <div class="ai-box">
        <div class="p-head" style="margin-bottom:4px;">按「AI 应对方式」全社会汇总（世界 B · 36,000 次）</div>
        {ai_bars}
      </div>
      <div class="callout warn"><b>另一面防杠数据：</b>「追风口烧试错」中位仅 <span class="yen">¥</span>77.4万、返贫 16.8%，<b>比「观望不用 AI」（<span class="yen">¥</span>101.1万）还惨 <span class="yen">¥</span>23.7万</b>——焦虑乱买课比不动更亏。</div>
      <div class="folio"><span>02 / AI RANK SHUFFLE · WORLD A VS B</span><span>03 — 07</span></div>
    </div></body></html>"""


def build_p4_anova_engines(d: dict) -> str:
    av = d["world_b_ai_wave"]["anova_share_pct"]
    engines = d["world_b_ai_wave"]["by_engine"]
    av_items = [
        ("职业底盘", av["职业底盘"], "#1A1916"),
        ("交互与随机黑天鹅", av["交互与随机黑天鹅"], "#8D8576"),
        ("结余习惯", av["结余习惯"], "#0E6245"),
        ("AI 应对（单因子）", av["AI应对"], "#9E5E06"),
        ("负债杠杆", av["负债杠杆"], "#B83320"),
    ]
    av_html = "".join(
        f'<div class="av-row"><span class="av-lbl">{k}</span>'
        f'<div class="av-tr"><div class="av-fl" style="width:{v*1.9:.1f}%; background:{c};"></div></div>'
        f'<span class="av-val">{v}%</span></div>'
        for k, v, c in av_items
    )
    eng_rows = "".join(
        f'<tr><td><b>{e["label"]}</b></td><td>{fmt_w(e["median_nw"])}</td>'
        f'<td class="{"red" if e["poor_pct"]>20 else ("green" if e["poor_pct"]<1 else "ink")}"><b>{e["poor_pct"]}%</b></td>'
        f'<td>{e["top10_pct"]}%</td></tr>'
        for e in engines
    )
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><style>{BASE_CSS}
    .av-box {{ margin-top: 22px; background: #FFFDF8; border: 1.5px solid #1A1916; border-radius: 14px; padding: 24px 28px; }}
    .av-title {{ font-size: 24px; font-weight: 800; margin-bottom: 16px; }}
    .av-row {{ display: grid; grid-template-columns: 220px 1fr 84px; gap: 14px; align-items: center; margin-bottom: 14px; }}
    .av-row:last-child {{ margin-bottom: 0; }}
    .av-lbl {{ font-size: 22px; font-weight: 700; color: #26231E; }}
    .av-tr {{ height: 22px; background: #EAE4D7; border-radius: 6px; overflow: hidden; }}
    .av-fl {{ height: 100%; border-radius: 6px; max-width: 100%; }}
    .av-val {{ font-family: Georgia, serif; font-size: 26px; font-weight: 900; text-align: right; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 26px; background: #FFFDF8; border: 1.5px solid #1A1916; }}
    th {{ background: #1A1916; color: #F7F4EC; font-size: 21px; padding: 16px 18px; text-align: left; }}
    td {{ padding: 18px 18px; font-size: 23px; border-bottom: 1px solid #DDD6C6; }}
    tr:last-child td {{ border-bottom: none; }}
    </style></head><body><div class="page">
      <div class="masthead"><span>◉ LOKA LAB · 社会与财富实验</span><span>PART 03 / 06</span></div>
      <div class="kicker"><span class="num">03</span><span>VARIANCE &amp; ENGINE REALITY</span></div>
      <h2 class="title">谁决定了 10 年财富？</h2>
      <div class="sub">公平起点方差拆解（对数净资产）+ 5 大职业底盘的残酷代价。</div>
      <div class="av-box">
        <div class="av-title">世界 B 方差贡献拆解（加总 = 100%）· 世界 C 中「结余习惯」升至 10.9%</div>
        {av_html}
      </div>
      <table>
        <thead><tr><th>职业底盘</th><th>10年末中位</th><th>返贫率</th><th>进前10%概率</th></tr></thead>
        <tbody>{eng_rows}</tbody>
      </table>
      <div class="callout"><b>双重反常识：</b><br/>① 单靠“学 AI 工具”改不了命（单因子 2.4%），但<b>稳赢 Top 5 全部带「深度用 AI」</b>；<br/>② 创业中位负 2.2万、58.7% 返贫，但<b>全社会前 1%（≥<span class="yen">¥</span>673.8万）100% 来自创业爆发</b>——这就是幸存者偏差。</div>
      <div class="folio"><span>03 / ANOVA &amp; SURVIVORSHIP BIAS</span><span>04 — 07</span></div>
    </div></body></html>"""


def build_p5_bg_city(d: dict) -> str:
    bc = d["world_c_real_world"]["background_contrast"]
    cs = d["city_shuffle_tier1_vs_tier23"]
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><style>{BASE_CSS}
    .duo {{ display: grid; grid-template-columns: 1fr 1fr; gap: 22px; margin-top: 24px; }}
    .dcard {{ background: #FFFDF8; border: 1.5px solid #1A1916; border-radius: 14px; padding: 26px; }}
    .dcard.bad {{ border-top: 6px solid #B83320; }} .dcard.good {{ border-top: 6px solid #0E6245; }}
    .dt {{ font-family: "SF Mono", Menlo, sans-serif; font-size: 18px; font-weight: 700; color: #6E675B; }}
    .dh {{ font-size: 28px; font-weight: 800; margin-top: 8px; line-height: 1.3; }}
    .dn {{ font-family: Georgia, "Songti SC", serif; font-size: 62px; font-weight: 900; margin-top: 16px; }}
    .dd {{ font-size: 21px; color: #4A443A; line-height: 1.52; margin-top: 10px; }}
    .city-box {{ margin-top: 26px; background: #FFFDF8; border: 1.5px solid #1A1916; border-radius: 14px; padding: 24px 28px; }}
    .c-head {{ font-size: 25px; font-weight: 800; margin-bottom: 14px; padding-bottom: 10px; border-bottom: 1.5px solid #1A1916; }}
    .c-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }}
    .c-stat {{ padding: 16px 20px; background: #F1ECE1; border-radius: 10px; }}
    .c-stat b {{ font-size: 24px; display: block; }}
    .c-stat .v {{ font-family: Georgia, serif; font-size: 40px; font-weight: 900; margin-top: 6px; }}
    .shift-line {{ margin-top: 18px; font-size: 22px; line-height: 1.5; padding-top: 14px; border-top: 1px dotted #C8C0B0; }}
    </style></head><body><div class="page">
      <div class="masthead"><span>◉ LOKA LAB · 社会与财富实验</span><span>PART 04 / 06</span></div>
      <div class="kicker"><span class="num">04</span><span>FAMILY BACKGROUND &amp; CITY SHUFFLE</span></div>
      <h2 class="title">80万怎么输给负3万？</h2>
      <div class="sub" style="font-size:22px;">先认清现实：<b>80万起步进前10%概率 25.6%，是寒门（6.4%）的 {bc['rich_start_all']['top10_pct']/bc['poor_start_all']['top10_pct']:.1f} 倍</b>；但踩错死穴照样归零。</div>
      <div class="duo">
        <div class="dcard bad">
          <div class="dt">¥80万起步 · 踩高杠杆+月光</div>
          <div class="dh">富不过一代的死穴</div>
          <div class="dn red">-¥2.5万</div>
          <div class="dd">返贫率高达 <b>{bc['rich_bad_algo']['poor_pct']}%</b><br/>断供失信 <b>{bc['rich_bad_algo']['default_pct']}%</b><br/>（样本 {bc['rich_bad_algo']['count']} 次）</div>
        </div>
        <div class="dcard good">
          <div class="dt">-¥3万起步 · 用对4个开关</div>
          <div class="dh">寒门翻盘硬核算法</div>
          <div class="dn green">¥212.9万</div>
          <div class="dd"><b>0.0% 返贫</b> · 进前10% <b>{bc['poor_best_algo']['top10_pct']}%</b><br/>专业/人际+AI提效+零债+定投/复投<br/>（拉开 <b>215 万</b>）</div>
        </div>
      </div>
      <div class="city-box">
        <div class="c-head">城际大洗牌（纯配对 36,000 次 · 公平起点 ¥10万）</div>
        <div class="c-grid">
          <div class="c-stat"><b>一线城市（高薪高房租）</b><div class="v ink">{fmt_w(cs['tier1_median_rmb'])}</div><span style="font-size:19px;color:#5B5449;">返贫率 {cs['tier1_poor_pct']}%</span></div>
          <div class="c-stat"><b>二三线（低薪低成本）</b><div class="v amber">{fmt_w(cs['tier23_median_rmb'])}</div><span style="font-size:19px;color:#5B5449;">返贫率 {cs['tier23_poor_pct']}%</span></div>
        </div>
        <div class="shift-line">🔄 <b>最大反转：</b>「标准白领 + 观望不用 AI + 零负债」从一线撤回二三线，排名反而从 <b>#96 暴涨 37 名到 #59</b>——一线只奖励靠专业和 AI 放大的人。</div>
      </div>
      <div class="callout warn">原生家底在全社会对数财富方差里只占 <b>3.0%</b>，但它决定你容错几次；选错杠杆和消费习惯，80 万照样不够烧。</div>
      <div class="folio"><span>04 / WEALTH FLIP &amp; CITY SHUFFLE</span><span>05 — 07</span></div>
    </div></body></html>"""


def build_p6_top_traps(d: dict) -> str:
    top3 = d["world_b_ai_wave"]["top10"][:3]
    worst3 = d["world_b_ai_wave"]["worst10_poor"][:3]
    t_html = "".join(
        f'<div class="item good"><div class="rk">#{r["rank"]}</div><div class="bd"><b>{r["name"].replace("·", " · ")}</b>'
        f'<span>返贫 <em class="green">{r["poor_pct"]}%</em> · 进前10% <b>{r["top10_pct"]}%</b></span></div>'
        f'<div class="val green">{fmt_w(r["median_nw"])}</div></div>'
        for r in top3
    )
    w_html = "".join(
        f'<div class="item bad"><div class="rk r">死</div><div class="bd"><b>{r["name"].replace("·", " · ")}</b>'
        f'<span>返贫 <em class="red">{r["poor_pct"]}%</em> · 断供失信 <b>{r["default_pct"]}%</b></span></div>'
        f'<div class="val red">{fmt_w(r["median_nw"])}</div></div>'
        for r in worst3
    )
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><style>{BASE_CSS}
    .sec-lbl {{ margin-top: 26px; font-size: 24px; font-weight: 800; padding-bottom: 10px; border-bottom: 2px solid #1A1916; display: flex; justify-content: space-between; }}
    .sec-lbl.g {{ color: #0E6245; border-bottom-color: #0E6245; }} .sec-lbl.r {{ color: #B83320; border-bottom-color: #B83320; }}
    .item {{ margin-top: 14px; background: #FFFDF8; border: 1.5px solid #1A1916; border-radius: 12px; padding: 20px 22px; display: flex; align-items: center; gap: 18px; }}
    .item.good {{ border-left: 7px solid #0E6245; }} .item.bad {{ border-left: 7px solid #B83320; }}
    .rk {{ width: 58px; height: 58px; border-radius: 12px; background: #0E6245; color: #fff; font-family: Georgia, serif; font-size: 26px; font-weight: 900; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }}
    .rk.r {{ background: #B83320; font-family: "PingFang SC", sans-serif; }}
    .bd {{ flex: 1; }}
    .bd > b {{ display: block; font-size: 23px; color: #161512; line-height: 1.35; }}
    .bd > span {{ display: block; margin-top: 6px; font-size: 20px; color: #5B5449; }}
    .bd em {{ font-style: normal; font-weight: 800; }}
    .val {{ font-family: Georgia, "PingFang SC", serif; font-size: 36px; font-weight: 900; white-space: nowrap; }}
    </style></head><body><div class="page">
      <div class="masthead"><span>◉ LOKA LAB · 社会与财富实验</span><span>PART 05 / 06</span></div>
      <div class="kicker"><span class="num">05</span><span>SAVE THIS MATRIX</span></div>
      <h2 class="title">稳赢 Top 3 vs 死穴 Top 3</h2>
      <div class="sub">建议存相册，对着 4 个开关查一下自己站在哪一边（世界 B · 公平 ¥10万起点）。</div>
      <div class="sec-lbl g"><span>▲ 10 年稳赢 Top 3（全部零返贫）</span><span>10年末中位</span></div>
      {t_html}
      <div class="sec-lbl r" style="margin-top:34px;"><span>▼ 高返贫死穴 Top 3（沾满直接崩盘）</span><span>10年末中位</span></div>
      {w_html}
      <div class="note-foot">规律一眼看穿：稳赢前三全部锁定 <b>「深度用 AI 提效 + 技能复投」</b>；死穴前三全部踩满 <b>「全职创业 + 追风口 + 高杠杆」</b>。</div>
      <div class="folio"><span>05 / TOP 3 VS WORST 3 · SAVE FOR LATER</span><span>06 — 07</span></div>
    </div></body></html>"""


def build_p7_cta() -> str:
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><style>{BASE_CSS}
    .rule-card {{ margin-top: 22px; background: #FFFDF8; border: 1.5px solid #1A1916; border-radius: 14px; padding: 26px 28px; display: flex; gap: 22px; align-items: flex-start; }}
    .rnum {{ font-family: Georgia, serif; font-size: 48px; font-weight: 900; color: #0E6245; line-height: 1; flex-shrink: 0; }}
    .rbody > b {{ font-size: 30px; color: #161512; display: block; margin-bottom: 10px; }}
    .rbody > span {{ font-size: 23px; color: #4A443A; line-height: 1.54; display: block; }}
    .ticket {{ margin-top: 38px; background: #171613; color: #FBF8F1; border-radius: 16px; padding: 36px 38px; text-align: center; }}
    .ticket .k {{ font-family: "SF Mono", Menlo, sans-serif; font-size: 19px; color: #F3DA72; letter-spacing: 1.5px; margin-bottom: 14px; }}
    .ticket h3 {{ font-family: "Songti SC", Georgia, serif; font-size: 44px; font-weight: 900; line-height: 1.32; }}
    .ticket p {{ margin-top: 14px; font-size: 23px; color: rgba(251,248,241,0.82); }}
    </style></head><body><div class="page">
      <div class="masthead"><span>◉ LOKA LAB · 社会与财富实验</span><span>PART 06 / 06</span></div>
      <div class="kicker"><span class="num">06</span><span>3 SURVIVAL RULES</span></div>
      <h2 class="title">普通人可直接抄的 3 条公式</h2>
      <div class="rule-card"><div class="rnum">01</div><div class="rbody"><b>保底盘，别裸辞赌身家</b><span>「主业+AI副业」与「专业/强人际」返贫率仅 <b>0.2%</b>，全职创业高达 <b>58.7%</b>——先拿稳现金流再做增量。</span></div></div>
      <div class="rule-card"><div class="rnum">02</div><div class="rbody"><b>坚决避开三死穴</b><span>「月光透支 + 高杠杆硬扛 + 追风口烧试错」，只要占满就直接触发 <b>86%–92%</b> 断供返贫。</span></div></div>
      <div class="rule-card"><div class="rnum">03</div><div class="rbody"><b>把结余砸回自己身上</b><span>4 种结余习惯里，<b>技能复投</b>中位最高（<span class="yen">¥</span>136.5万）、进前 10% 概率最高（17.7%），跑赢纯存保本 <span class="yen">¥</span>28.7万。</span></div></div>
      <div class="ticket">
        <div class="k">CHECK YOUR 4 SWITCHES</div>
        <h3>4 个开关对一遍，<br/>你现在装的是哪一套？</h3>
        <p>转给正在纠结辞职、买房或换城市的朋友一起对对账<br/>（下期想测哪组条件，评论区丢过来）</p>
      </div>
      <div class="note-foot" style="text-align:center;">基于固定种子 20262036 · 108,000 次主实验 + 36,000 次城际配对模拟 · 仅供参考，不构成投资或职业建议</div>
      <div class="folio"><span>06 / 3 SURVIVAL RULES · END</span><span>07 — 07</span></div>
    </div></body></html>"""


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    d = json.loads(open(DATA_PATH, encoding="utf-8").read())
    pages = [
        ("01_cover_a.png", build_cover_a(d)),
        ("01_cover_b_pk.png", build_cover_b()),
        ("02_rules.png", build_p2_rules()),
        ("03_ai_shuffle.png", build_p3_ai_shuffle(d)),
        ("04_anova_engines.png", build_p4_anova_engines(d)),
        ("05_bg_city_flip.png", build_p5_bg_city(d)),
        ("06_top_vs_traps.png", build_p6_top_traps(d)),
        ("07_rules_cta.png", build_p7_cta()),
    ]
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True, args=["--disable-gpu", "--disable-dev-shm-usage", "--use-gl=angle", "--use-angle=swiftshader"])
        page = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        page.goto("about:blank")
        for fn, html in pages:
            hp = os.path.join(OUT_DIR, f"_{fn}.html")
            open(hp, "w", encoding="utf-8").write(html)
            page.goto(f"file://{hp}")
            page.wait_for_timeout(120)
            out_p = os.path.join(OUT_DIR, fn)
            page.screenshot(path=out_p)
            os.remove(hp)
            print(f"  Rendered {fn} ({os.path.getsize(out_p)//1024} KB)")
        b.close()
    print("SIM28_XHS_CAROUSEL_DONE")


if __name__ == "__main__":
    main()
