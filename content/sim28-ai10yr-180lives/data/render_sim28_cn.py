#!/usr/bin/env python3
"""Render Sim28 v1 (1080x1920, 20fps, 4-worker Chrome):
《AI模拟10万次未来10年：180种活法谁最先返贫？》
Clean editorial dark-charcoal + warm gold data cards (zero cheesy lab effects, zero green jacket)."""
import base64
import json
import multiprocessing as mp
import os
import re
import subprocess
import sys
from playwright.sync_api import sync_playwright

BASE_DIR = "/Users/zzz/Downloads/loka-world-x-ops/videos/sim28"
TIMINGS_PATH = os.path.join(BASE_DIR, "sim28_timings_v1_cn.json")
AUDIO_MASTER = os.path.join(BASE_DIR, "sim28_audio_master_v1_cn.wav")
DATA_PATH = os.path.join(BASE_DIR, "sim28_real_data.json")
OUT_MP4 = os.path.join(BASE_DIR, "loka_world_sim28_ai10yr_180lives_cn.mp4")

FPS = 20
W, H = 1080, 1920
WORKERS = 4

HIGHLIGHT_PATTERNS = [
    r"十万八千次|三万六千次|十万次|一百八十种|三个反直觉|两百一十五万|两百七十六万|二十六万|七十七万|二十三万|负两万二|负两万五|八十万|三万",
    r"三十三名|五十七名|九十名|二十三名|五十六个身位|三十七名|四成六|四成四|不到一成|近六成|九成二|百分百|百分之一|零点五|四倍|超过一半|两倍",
    r"职业底盘|AI应对|负债杠杆|结余习惯|深度用\s*AI|追风口|技能复投|全职创业|体制内|标准白领|观望不用",
    r"返贫|崩盘|暴跌|逆袭|幸存者偏差|方差拆解|黑天鹅|死穴|保命公式|高杠杆|月光",
    r"\d+(?:\.\d+)?\s*(?:万元|万|元|%|名|种|次|年|个月)?",
]
HIGHLIGHT_RE = re.compile("(" + "|".join(HIGHLIGHT_PATTERNS) + ")")
SPLIT_PROT_RE = re.compile(
    "("
    + "|".join(
        HIGHLIGHT_PATTERNS
        + [r"反直觉的结果|同一起跑线|乱买课比不动更亏|主业加\s*AI\s*副业|踩错两个习惯|严格同一起跑线|哪一套"]
    )
    + ")"
)


def _hard_split(p: str, limit: int = 17) -> list[str]:
    if len(p) <= limit:
        return [p]
    chunks, cur = [], p
    while len(cur) > limit:
        prot = [m.span() for m in SPLIT_PROT_RE.finditer(cur)]
        target = min(limit, max(5, len(cur) // 2 + 1))
        inside = lambda i: any(a < i < b for a, b in prot)
        cands = []
        for off in range(len(cur)):
            for d in (-off, off):
                i = target + d
                if 4 <= i <= len(cur) - 4 and i <= limit and not inside(i):
                    sc = abs(i - len(cur) / 2) - (4.0 if cur[i - 1] in "，、：的了和与在却而但到有把将或" else 0.0)
                    cands.append((sc, i))
        best = sorted(cands)[0][1] if cands else min(limit, len(cur) // 2)
        part = cur[:best].strip("，、： ")
        if part:
            chunks.append(part)
        cur = cur[best:].strip("，、： ")
    if cur:
        chunks.append(cur)
    return chunks


def split_short_subtitles(segments):
    subs = []
    for seg in segments:
        txt = seg["text"].strip()
        txt = txt.replace("手里八十万开局踩错两个习惯", "手里八十万开局，踩错两个习惯")
        txt = txt.replace("十年后居然被负债三万的穷人甩开两百一十五万", "十年后被负债三万穷人，甩开两百一十五万")
        txt = txt.replace("观望不用直接从五十七名跌到九十名", "观望不用AI，从五十七名跌到九十名")
        txt = txt.replace("但稳赢前五名全部同时锁定了深度用 AI 和技能复投", "但稳赢前五名，全锁定深度用AI和技能复投")
        txt = txt.replace("第一名主业加 AI 副业中位数两百七十六万", "第一名主业加AI副业，中位两百七十六万")
        txt = txt.replace("结余习惯和 AI 单因子加起来不到一成", "结余习惯，和AI单因子加起来不到一成")
        txt = txt.replace("八十万起步进前百分之十概率是寒门的四倍", "八十万起步，进前百分之十概率，是寒门四倍")
        txt = txt.replace("被用对算法的负债寒门甩开两百一十五万", "被用对算法的寒门，甩开两百一十五万")
        t0, t1 = float(seg["start"]), float(seg["end"])
        sentences = [sn.strip() for sn in re.split(r"[。；？！]+", txt) if sn.strip()]
        merged = []
        for sn in sentences:
            raw = [p.strip() for p in re.split(r"[，：、]+", sn) if p.strip()]
            sn_merged = []
            for p in raw:
                if sn_merged and len(sn_merged[-1]) + len(p) + 1 <= 14:
                    sn_merged[-1] += "，" + p
                else:
                    sn_merged.append(p)
            merged.extend(sn_merged)
        final = []
        for p in merged:
            final.extend(_hard_split(p, 17))
        ws = [max(1, len(p)) for p in final]
        tw = sum(ws)
        cur = t0
        for i, p in enumerate(final):
            nxt = t1 if i == len(final) - 1 else cur + (t1 - t0) * ws[i] / tw
            subs.append({
                "start": round(cur, 3),
                "end": round(nxt, 3),
                "text": p,
                "html": HIGHLIGHT_RE.sub(r'<span class="sub-pill">\1</span>', p),
            })
            cur = nxt
    return subs


def build_html(timings: dict, d: dict) -> str:
    segs = timings["segments"]
    subs = split_short_subtitles(segs)
    total_dur = float(timings["total_duration"])
    s = lambda i: float(segs[i]["start"])
    e = lambda i: float(segs[i]["end"])

    # 12 segments: 0-1 hook | 2-3 rules | 4-5 ai shuffle | 6-7 anova+top5 | 8 startup/gov | 9-10 bg+city | 11 rules+cta
    acts = {
        "rules": s(2) - 0.14,
        "shuffle": s(4) - 0.14,
        "anova": s(6) - 0.14,
        "engines": s(8) - 0.14,
        "flip": s(9) - 0.14,
        "cta": s(11) - 0.14,
    }
    chapters = [
        {"idx": 0, "label": "开局剧透",   "start": 0.0,            "end": acts["rules"],   "summary": "AI模拟10万次 · 暴跌33名 & 80万被负3万甩开215万"},
        {"idx": 1, "label": "规则开关",   "start": acts["rules"],  "end": acts["shuffle"], "summary": "4 开关 × 180 种活法 · t=0 严格同起点零作弊"},
        {"idx": 2, "label": "AI大洗牌",   "start": acts["shuffle"],"end": acts["anova"],   "summary": "观望白领跌 33 名 · 追风口比不动还少留 23.7 万"},
        {"idx": 3, "label": "方差与赢家", "start": acts["anova"],  "end": acts["engines"], "summary": "职业底盘占 46.2% · Top 5 全锁深度用AI+技能复投"},
        {"idx": 4, "label": "底盘与反转", "start": acts["engines"],"end": acts["cta"],     "summary": "创业 58.7% 返贫 vs 80万踩死穴败至负2.5万"},
        {"idx": 5, "label": "保命公式",   "start": acts["cta"],    "end": total_dur,       "summary": "稳底盘 · 避三死穴 · 结余砸回技能复投"},
    ]
    windows = [
        {"id": "c-hook",    "in": 0.0,           "out": e(1) + 0.12},
        {"id": "c-rules",   "in": s(2) - 0.08,   "out": e(3) + 0.14},
        {"id": "c-shuffle", "in": s(4) - 0.08,   "out": e(5) + 0.14},
        {"id": "c-anova",   "in": s(6) - 0.08,   "out": e(7) + 0.14},
        {"id": "c-engines", "in": s(8) - 0.08,   "out": e(8) + 0.14},
        {"id": "c-flip",    "in": s(9) - 0.08,   "out": e(10) + 0.14},
        {"id": "c-cta",     "in": s(11) - 0.08,  "out": total_dur + 0.5},
    ]
    payload = {
        "subs": subs,
        "windows": windows,
        "chapters": chapters,
        "beats": {"s1": s(1), "s5": s(5), "s7": s(7), "s10": s(10)},
    }
    yen = '<span style="font-family:\'PingFang SC\',sans-serif">¥</span>'

    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{ width: {W}px; height: {H}px; overflow: hidden; background: #10100F; font-family: "PingFang SC", "Hiragino Sans GB", -apple-system, sans-serif; color: #F7F4EC; }}
    #stage {{
      position: relative; width: {W}px; height: {H}px; overflow: hidden;
      background:
        radial-gradient(ellipse 85% 42% at 50% 14%, rgba(228,198,135,0.10), transparent 72%),
        linear-gradient(rgba(255,255,255,0.022) 1px, transparent 1px),
        linear-gradient(90deg, rgba(255,255,255,0.022) 1px, transparent 1px),
        #10100F;
      background-size: auto, 48px 48px, 48px 48px, auto;
    }}
    #disclaimer {{ position: absolute; top: 142px; left: 0; right: 0; text-align: center; font-size: 16px; color: rgba(247,244,236,0.56); z-index: 40; }}
    #top-progress {{ position: absolute; top: 180px; left: 48px; right: 48px; z-index: 38; display: flex; flex-direction: column; gap: 12px; }}
    .tp-grid {{ display: grid; grid-template-columns: repeat(6, 1fr); gap: 8px; }}
    .tp-seg {{ display: flex; flex-direction: column; gap: 7px; }}
    .tp-track {{ height: 3px; border-radius: 99px; background: rgba(247,244,236,0.18); overflow: hidden; }}
    .tp-fill {{ height: 100%; width: 0%; background: linear-gradient(90deg, #E4C687, #F5DFB0); }}
    .tp-lbl {{ font-size: 15px; font-weight: 600; text-align: center; white-space: nowrap; color: rgba(247,244,236,0.44); }}
    .tp-lbl.active {{ color: #F3D37A; font-weight: 700; }} .tp-lbl.done {{ color: rgba(247,244,236,0.82); }}
    #tp-summary-wrap {{ display: flex; justify-content: center; }}
    #tp-summary {{ padding: 8px 22px; border-radius: 99px; background: rgba(24,22,19,0.92); border: 1px solid rgba(228,198,135,0.40); font-size: 20px; font-weight: 600; color: #F5DFB0; white-space: nowrap; }}

    #card-stage {{ position: absolute; top: 300px; left: 52px; right: 52px; bottom: 520px; z-index: 20; display: flex; align-items: center; justify-content: center; }}
    .focus-card {{ width: 100%; max-height: 100%; overflow: hidden; background: rgba(20,19,17,0.96); border: 1px solid rgba(247,244,236,0.14); border-top: 3px solid #E4C687; border-radius: 24px; padding: 38px 40px; box-shadow: 0 28px 70px rgba(0,0,0,0.55); display: none; flex-direction: column; justify-content: center; }}
    .kicker {{ font-family: "SF Mono", Menlo, "PingFang SC", sans-serif; font-size: 19px; letter-spacing: 1px; color: #F3D37A; font-weight: 700; margin-bottom: 10px; }}
    .title {{ font-family: "Songti SC", "STSong", Georgia, serif; font-size: 48px; font-weight: 900; line-height: 1.2; color: #FFFFFF; margin-bottom: 24px; }}
    .sage {{ color: #7DD3B0; }} .gold {{ color: #F3D37A; }} .coral {{ color: #F08578; }} .dim {{ color: rgba(247,244,236,0.68); }}

    .hook-hero {{ text-align: center; padding: 12px 0; }}
    .hook-hero h1 {{ font-family: "Songti SC", Georgia, serif; font-size: 62px; font-weight: 900; line-height: 1.22; color: #fff; }}
    .hook-hero h1 span {{ color: #F3D37A; }}
    .hook-pair {{ margin-top: 36px; display: grid; grid-template-columns: 1fr 1fr; gap: 20px; transition: opacity 0.25s; }}
    .hp-box {{ background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.14); border-radius: 18px; padding: 28px 20px; text-align: center; }}
    .hp-box b {{ font-family: Georgia, "Songti SC", serif; font-size: 64px; font-weight: 900; display: block; line-height: 1.05; }}
    .hp-box span {{ font-size: 22px; color: rgba(247,244,236,0.86); display: block; margin-top: 10px; font-weight: 600; }}

    .sw-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
    .sw {{ background: rgba(255,255,255,0.045); border: 1px solid rgba(255,255,255,0.12); border-radius: 14px; padding: 20px; }}
    .sw h4 {{ font-size: 24px; color: #F3D37A; margin-bottom: 10px; }}
    .sw p {{ font-size: 20px; color: rgba(247,244,236,0.84); line-height: 1.48; }}
    .rule-foot {{ margin-top: 20px; background: rgba(125,211,176,0.09); border: 1px solid rgba(125,211,176,0.34); border-radius: 12px; padding: 16px 20px; font-size: 21px; color: #D7F5E8; text-align: center; }}

    .sh-cols {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }}
    .sh-p {{ background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.12); border-radius: 16px; padding: 22px; }}
    .sh-p h4 {{ font-size: 24px; margin-bottom: 14px; padding-bottom: 10px; border-bottom: 1px solid rgba(255,255,255,0.14); }}
    .sh-item {{ padding: 12px 0; border-bottom: 1px dotted rgba(255,255,255,0.14); }}
    .sh-item:last-child {{ border-bottom: none; }}
    .sh-item b {{ font-size: 21px; display: block; margin-bottom: 4px; }}
    .sh-item span {{ font-size: 20px; color: rgba(247,244,236,0.74); }}
    .trap-bar {{ margin-top: 20px; background: rgba(240,133,120,0.12); border: 1px solid rgba(240,133,120,0.44); border-radius: 12px; padding: 16px 20px; font-size: 22px; color: #FFD7D2; text-align: center; font-weight: 600; transition: opacity 0.2s; }}

    .av-row {{ display: grid; grid-template-columns: 200px 1fr 82px; gap: 14px; align-items: center; margin-bottom: 16px; }}
    .av-lbl {{ font-size: 22px; font-weight: 700; }}
    .av-tr {{ height: 22px; background: rgba(255,255,255,0.10); border-radius: 99px; overflow: hidden; }}
    .av-fl {{ height: 100%; border-radius: 99px; }}
    .av-v {{ font-family: Georgia, serif; font-size: 28px; font-weight: 800; text-align: right; }}
    .win-box {{ margin-top: 18px; background: rgba(14,59,43,0.72); border: 1.5px solid rgba(125,211,176,0.48); border-radius: 16px; padding: 20px 24px; }}
    .win-box > b {{ font-size: 24px; color: #7DD3B0; display: block; margin-bottom: 8px; }}
    .win-box > p {{ font-size: 21px; color: #F7F4EC; line-height: 1.48; }}

    .eng-tb {{ width: 100%; border-collapse: collapse; }}
    .eng-tb th {{ text-align: left; font-size: 20px; color: #F3D37A; padding: 14px 12px; border-bottom: 2px solid rgba(243,211,122,0.4); }}
    .eng-tb td {{ font-size: 24px; padding: 18px 12px; border-bottom: 1px solid rgba(255,255,255,0.10); }}
    .eng-tb tr:last-child td {{ border-bottom: none; }}

    .duo {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }}
    .dc {{ background: rgba(255,255,255,0.045); border: 1px solid rgba(255,255,255,0.14); border-radius: 18px; padding: 24px; text-align: center; }}
    .dc > b {{ font-family: Georgia, "Songti SC", serif; font-size: 54px; font-weight: 900; display: block; margin: 12px 0; }}
    .dc .t {{ font-size: 21px; color: rgba(247,244,236,0.82); line-height: 1.45; }}
    .city-strip {{ margin-top: 20px; background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.14); border-radius: 14px; padding: 20px 24px; font-size: 22px; line-height: 1.5; }}

    .rl {{ display: flex; gap: 20px; align-items: flex-start; padding: 20px 0; border-bottom: 1px solid rgba(255,255,255,0.12); }}
    .rl:last-of-type {{ border-bottom: none; }}
    .rl .n {{ font-family: Georgia, serif; font-size: 46px; font-weight: 900; color: #F3D37A; line-height: 1; }}
    .rl b {{ font-size: 29px; display: block; margin-bottom: 6px; }}
    .rl span {{ font-size: 22px; color: rgba(247,244,236,0.80); line-height: 1.45; }}
    .cta-q {{ margin-top: 24px; padding: 22px; border-radius: 16px; background: #F3D37A; color: #161512; text-align: center; font-size: 32px; font-weight: 900; font-family: "Songti SC", serif; }}

    #sub-wrap {{ position: absolute; bottom: 374px; left: 48px; right: 48px; z-index: 45; display: flex; justify-content: center; pointer-events: none; }}
    #sub-text {{ max-width: 984px; text-align: center; font-size: 44px; font-weight: 700; line-height: 1.32; color: #F7F4EC; text-shadow: 0 2px 4px rgba(0,0,0,0.96), 0 5px 16px rgba(0,0,0,0.92), -1px -1px 0 rgba(0,0,0,0.86), 1px -1px 0 rgba(0,0,0,0.86), -1px 1px 0 rgba(0,0,0,0.86), 1px 1px 0 rgba(0,0,0,0.86); }}
    .sub-pill {{ display: inline-block; padding: 0 9px; margin: 0 2px; border-radius: 8px; background: rgba(228,198,135,0.24); border-bottom: 3px solid #E4C687; color: #F5DFB0; }}
    </style></head><body><div id="stage">
      <div id="disclaimer">固定种子 20262036 · 108,000 次主实验 + 36,000 次城际配对 · 人民币实算 · 仅供参考</div>
      <div id="top-progress"><div class="tp-grid" id="tp-grid"></div><div id="tp-summary-wrap"><div id="tp-summary"></div></div></div>

      <div id="card-stage">
        <!-- 1. 前 10 秒生死线剧透 -->
        <div class="focus-card" id="c-hook">
          <div class="hook-hero">
            <div class="kicker">2026–2036 · 108,000 次模拟 + 36,000 城际配对</div>
            <h1>AI模拟10万次未来10年<br/><span>180种活法谁最先返贫？</span></h1>
          </div>
          <div class="hook-pair" id="hook-spoilers">
            <div class="hp-box" style="border-top:4px solid #F08578;">
              <b class="coral">-33名</b>
              <span>不用 AI 的普通白领暴跌</span>
            </div>
            <div class="hp-box" style="border-top:4px solid #F3D37A;">
              <b class="gold">215万</b>
              <span>80万踩死穴被负3万甩开</span>
            </div>
          </div>
        </div>

        <!-- 2. 4 开关透明规则 -->
        <div class="focus-card" id="c-rules">
          <div class="kicker">PART 01 · 透明底层规则 · 零白送首付作弊</div>
          <div class="title">4 个开关 = 180 种普通人活法</div>
          <div class="sw-grid">
            <div class="sw"><h4>① 职业底盘 (5档)</h4><p>标准白领 · 专业强人际<br/>体制内 · 主业+AI副业 · 创业</p></div>
            <div class="sw"><h4>② AI 应对 (3档)</h4><p>观望不用 AI<br/>深度用 AI 提效 · 追风口试错</p></div>
            <div class="sw"><h4>③ 负债杠杆 (3档)</h4><p>零负债租房<br/>理性房贷 28% · 高杠杆 54%</p></div>
            <div class="sw"><h4>④ 结余习惯 (4档)</h4><p>月光透支 · 纯存保本<br/>稳健定投 · 技能复投</p></div>
          </div>
          <div class="rule-foot">3 轮对照（无AI / AI加速 / 家底+城际）· <b>t=0 买房首付等额抵消，严守同一起跑线</b></div>
        </div>

        <!-- 3. AI 冲击排名大洗牌 -->
        <div class="focus-card" id="c-shuffle">
          <div class="kicker">PART 02 · 世界 A（无 AI）→ 世界 B（AI 加速 10 年）</div>
          <div class="title">同为普通白领，差出 56 个身位</div>
          <div class="sh-cols">
            <div class="sh-p">
              <h4 class="coral">▼ 暴跌最惨</h4>
              <div class="sh-item"><b>观望白领 · 零债 · 纯存</b><span class="coral">#57 → #90 (-33名)</span></div>
              <div class="sh-item"><b>观望白领 · 零债 · 定投</b><span class="coral">#48 → #78 (-30名)</span></div>
              <div class="sh-item"><b>十年少留净资产</b><span class="coral">{yen}26.4万</span></div>
            </div>
            <div class="sh-p">
              <h4 class="sage">▲ 逆袭最猛</h4>
              <div class="sh-item"><b>用AI白领 · 高杠杆 · 定投</b><span class="sage">#89 → #66 (+23名)</span></div>
              <div class="sh-item"><b>用AI白领 · 高杠杆 · 纯存</b><span class="sage">#92 → #74 (+18名)</span></div>
              <div class="sh-item"><b>十年多留净资产</b><span class="sage">+{yen}21.6万</span></div>
            </div>
          </div>
          <div class="trap-bar" id="shuffle-trap">另一面：追风口烧试错中位 {yen}77.4万，比观望不动（{yen}101.1万）还亏 {yen}23.7万</div>
        </div>

        <!-- 4. ANOVA 方差拆解 + Top 5 稳赢 -->
        <div class="focus-card" id="c-anova">
          <div class="kicker">PART 03 · ANOVA 方差拆解（世界 B · 公平起点）</div>
          <div class="title">谁决定了你 10 年后留多少钱？</div>
          <div class="av-row"><span class="av-lbl">职业底盘</span><div class="av-tr"><div class="av-fl" style="width:92%;background:#F7F4EC;"></div></div><span class="av-v">46.2%</span></div>
          <div class="av-row"><span class="av-lbl">交互与黑天鹅</span><div class="av-tr"><div class="av-fl" style="width:88%;background:#9C9588;"></div></div><span class="av-v">44.4%</span></div>
          <div class="av-row"><span class="av-lbl">结余习惯</span><div class="av-tr"><div class="av-fl" style="width:20%;background:#7DD3B0;"></div></div><span class="av-v sage">5.9%</span></div>
          <div class="av-row"><span class="av-lbl">AI 单因子</span><div class="av-tr"><div class="av-fl" style="width:10%;background:#F3D37A;"></div></div><span class="av-v gold">2.4%</span></div>
          <div class="av-row"><span class="av-lbl">负债杠杆</span><div class="av-tr"><div class="av-fl" style="width:5%;background:#F08578;"></div></div><span class="av-v coral">1.1%</span></div>
          <div class="win-box" id="anova-win">
            <b>稳赢 Top 5 全锁定：深度用 AI 提效 + 技能复投</b>
            <p>#1 主业+AI副业+理性房贷+技能复投：中位 <b>{yen}275.9万</b> · 0.0% 返贫 · 77.5% 进前 10%</p>
          </div>
        </div>

        <!-- 5. 创业幸存者偏差 vs 体制内 -->
        <div class="focus-card" id="c-engines">
          <div class="kicker">PART 04 · 5 大职业底盘 10 年真相</div>
          <div class="title">全职创业：58.7% 返贫，却占前 1% 全部</div>
          <table class="eng-tb">
            <thead><tr><th>职业底盘</th><th>中位净资产</th><th>返贫率</th><th>进前10%</th></tr></thead>
            <tbody>
              <tr><td><b>专业/强人际岗</b></td><td class="sage">{yen}171万</td><td class="sage">0.2%</td><td>22.2%</td></tr>
              <tr><td><b>主业+AI副业</b></td><td class="sage">{yen}124万</td><td class="sage">0.2%</td><td>15.2%</td></tr>
              <tr><td><b>标准执行白领</b></td><td>{yen}95.5万</td><td>2.4%</td><td>1.7%</td></tr>
              <tr><td><b>体制内/稳岗</b></td><td>{yen}92.1万</td><td class="sage"><b>0.0%</b></td><td class="gold">0.5%</td></tr>
              <tr><td><b>全职创业/个体</b></td><td class="coral">-{yen}2.2万</td><td class="coral"><b>58.7%</b></td><td>10.5%</td></tr>
            </tbody>
          </table>
          <div class="trap-bar" style="margin-top:24px; font-size:19.5px;">死穴叠加（追风口+高杠杆+月光）：<b>92.0%</b> 崩盘；但前 1%（≥{yen}673.8万）<b>100%</b> 来自创业爆发</div>
        </div>

        <!-- 6. 家底 & 城际双反转 -->
        <div class="focus-card" id="c-flip">
          <div class="kicker">PART 05 · 家底与城际双反转</div>
          <div class="title">80 万起步，怎么反被负 3 万甩开？</div>
          <div class="duo">
            <div class="dc" style="border-top:4px solid #F08578;">
              <span class="dim">80万踩高杠杆 + 月光</span>
              <b class="coral">-{yen}2.5万</b>
              <div class="t">55.8% 返贫 · 54.1% 断供<br/>(但 80万总体进前10%是寒门 4 倍)</div>
            </div>
            <div class="dc" style="border-top:4px solid #7DD3B0;">
              <span class="dim">-3万用对4个开关</span>
              <b class="sage">{yen}212.9万</b>
              <div class="t">0.0% 返贫 · 42.1% 进前 10%<br/>拉开整整 <b>215 万</b></div>
            </div>
          </div>
          <div class="city-strip" id="flip-city">
            <b>城际配对 3.6 万次：</b>一线中位 <b class="gold">{yen}117.6万</b> 近二三线（{yen}61.3万）两倍；<br/>
            但 <span class="sage">观望不用AI的零债白领</span> 撤回二三线，排名反而从 <b>#96 升 37 名到 #59</b>
          </div>
        </div>

        <!-- 7. 3 条保命公式 + 结尾互动 -->
        <div class="focus-card" id="c-cta">
          <div class="kicker">PART 06 · 108,000 次实测结论</div>
          <div class="title">普通人可直接抄的 3 条公式</div>
          <div class="rl"><div class="n">01</div><div><b>稳底盘，别裸辞赌身家</b><span>主业+AI副业与专业人际返贫仅 0.2%，创业高达 58.7%</span></div></div>
          <div class="rl"><div class="n">02</div><div><b>避开三死穴</b><span>月光透支 + 高杠杆硬扛 + 追风口烧试错，沾满 86%–92% 崩盘</span></div></div>
          <div class="rl"><div class="n">03</div><div><b>结余砸回技能复投</b><span>中位 {yen}136.5万（4 档最高），进前 10% 概率 17.7%</span></div></div>
          <div class="cta-q">4 个开关对一遍，你现在装的是哪一套？</div>
        </div>
      </div>

      <div id="sub-wrap"><div id="sub-text"></div></div>
    </div>
    <script>
    const PAYLOAD = {json.dumps(payload, ensure_ascii=False)};
    const CH = PAYLOAD.chapters, B = PAYLOAD.beats;
    const tpGrid = document.getElementById('tp-grid'), tpSummary = document.getElementById('tp-summary'), subText = document.getElementById('sub-text');
    const tpFills = [], tpLbls = [];
    for (let i = 0; i < CH.length; i++) {{
      const seg = document.createElement('div'); seg.className = 'tp-seg';
      seg.innerHTML = `<div class="tp-track"><div class="tp-fill"></div></div><div class="tp-lbl">${{CH[i].label}}</div>`;
      tpGrid.appendChild(seg); tpFills.push(seg.querySelector('.tp-fill')); tpLbls.push(seg.querySelector('.tp-lbl'));
    }}
    const clamp01 = x => Math.max(0, Math.min(1, x));
    const smooth = (a, b, x) => {{ const t = clamp01((x - a) / Math.max(0.001, b - a)); return t * t * (3 - 2 * t); }};
    window.renderFrame = function(t) {{
      let ci = 0;
      for (let i = 0; i < CH.length; i++) {{
        if (t >= CH[i].start) ci = i;
        tpFills[i].style.width = ((t >= CH[i].end ? 1 : (t > CH[i].start ? (t - CH[i].start) / Math.max(0.1, CH[i].end - CH[i].start) : 0)) * 100).toFixed(1) + '%';
      }}
      for (let i = 0; i < CH.length; i++) tpLbls[i].className = i < ci ? 'tp-lbl done' : (i === ci ? 'tp-lbl active' : 'tp-lbl');
      tpSummary.textContent = CH[ci].summary;

      let activeSub = null;
      for (let i = 0; i < PAYLOAD.subs.length; i++) if (t >= PAYLOAD.subs[i].start && t <= PAYLOAD.subs[i].end) {{ activeSub = PAYLOAD.subs[i]; break; }}
      subText.innerHTML = activeSub ? activeSub.html : '';

      for (let i = 0; i < PAYLOAD.windows.length; i++) {{
        const w = PAYLOAD.windows[i], el = document.getElementById(w.id);
        const vis = (t >= w.in && t <= w.out);
        el.style.display = vis ? 'flex' : 'none';
        if (vis) {{
          const fadeIn = (w.in === 0) ? 1 : smooth(w.in, w.in + 0.18, t);
          const fadeOut = (i === PAYLOAD.windows.length - 1) ? 1 : (1 - smooth(w.out - 0.18, w.out, t));
          el.style.opacity = Math.min(fadeIn, fadeOut).toFixed(3);
        }}
      }}
      document.getElementById('hook-spoilers').style.opacity = (t >= B.s1 - 0.25 ? 1 : 0.35).toString();
      document.getElementById('shuffle-trap').style.opacity = (t >= B.s5 - 0.15 ? 1 : 0.35).toString();
      document.getElementById('anova-win').style.opacity = (t >= B.s7 - 0.15 ? 1 : 0.35).toString();
      document.getElementById('flip-city').style.opacity = (t >= B.s10 - 0.15 ? 1 : 0.35).toString();
    }};
    </script></body></html>"""


def render_chunk(args):
    wid, hp, f0, f1, cp = args
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-vcodec", "mjpeg", "-r", str(FPS), "-i", "-",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", cp],
        stdin=subprocess.PIPE,
    )
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True, args=["--disable-gpu", "--disable-dev-shm-usage", "--use-gl=angle", "--use-angle=swiftshader"])
        page = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        page.goto(f"file://{hp}")
        page.wait_for_timeout(150)
        cdp = page.context.new_cdp_session(page)
        for fi in range(f0, f1):
            page.evaluate(f"window.renderFrame({(fi / FPS):.4f})")
            res = cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 88, "clip": {"x": 0, "y": 0, "width": W, "height": H, "scale": 1}})
            proc.stdin.write(base64.b64decode(res["data"]))
        b.close()
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"Worker {wid} failed")
    print(f"Worker {wid} done {f0}..{f1}", flush=True)
    return cp


def main():
    timings = json.loads(open(TIMINGS_PATH, encoding="utf-8").read())
    if len(sys.argv) > 1 and sys.argv[1] == "--dry-subs":
        subs = split_short_subtitles(timings["segments"])
        print(f"Total captions: {len(subs)}, over 17: {sum(1 for x in subs if len(x['text'])>17)}")
        for x in subs:
            print(f"[{x['start']:6.2f} -> {x['end']:6.2f}] ({len(x['text']):2d}ch) {x['text']}")
        return
    d = json.loads(open(DATA_PATH, encoding="utf-8").read())
    hp = os.path.join(BASE_DIR, "sim28_v1_cn_render.html")
    open(hp, "w", encoding="utf-8").write(build_html(timings, d))
    td = float(timings["total_duration"])
    nf = int(round(td * FPS))
    print(f"Rendering Sim28 v1 ({nf} frames, {td:.2f}s @ {FPS}fps)...", flush=True)
    step = (nf + WORKERS - 1) // WORKERS
    jobs, cps = [], []
    for i in range(WORKERS):
        f0, f1 = i * step, min(nf, (i + 1) * step)
        if f0 >= f1:
            continue
        cp = os.path.join(BASE_DIR, f"sim28_v1_chunk_{i}.mp4")
        cps.append(cp)
        jobs.append((i, hp, f0, f1, cp))
    with mp.Pool(processes=len(jobs)) as pool:
        pool.map(render_chunk, jobs)
    ct = os.path.join(BASE_DIR, "sim28_v1_concat.txt")
    open(ct, "w", encoding="utf-8").write("".join(f"file '{c}'\n" for c in cps))
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", ct, "-i", AUDIO_MASTER,
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", OUT_MP4],
        check=True,
    )
    for pth in cps + [ct]:
        if os.path.exists(pth):
            os.remove(pth)
    print(f"SIM28 VIDEO COMPLETE -> {OUT_MP4}", flush=True)


if __name__ == "__main__":
    main()
