#!/usr/bin/env python3
"""Render Sim28 Dual Covers (1200x1600):
  - Cover A: Clean Editorial Dark Charcoal + Gold (matches Sim20/23/26/27 authority, zero cheesy lab glow)
  - Cover B: Copy of Warm Swiss Editorial Magazine Front Page (01_cover_a.png) for dark-vs-light PK.
"""
import os
import shutil
from playwright.sync_api import sync_playwright

OUT_DIR = "/Users/zzz/Downloads/loka-world-x-ops/videos/sim28"
OUT_A = os.path.join(OUT_DIR, "cover_sim28_xhs_a_3x4.png")
OUT_B = os.path.join(OUT_DIR, "cover_sim28_xhs_b_pk_3x4.png")
XHS_LIGHT = "/Users/zzz/Downloads/loka-world-x-ops/xhs-growth/deliverables/2026-12-24-ai-10yr-180-lives/01_cover_a.png"
W, H = 1200, 1600


def build_cover_a() -> str:
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: {W}px; height: {H}px; overflow: hidden;
      background: #121211;
      font-family: "PingFang SC", "Hiragino Sans GB", -apple-system, sans-serif;
      color: #F7F4EC;
    }}
    #canvas {{
      position: relative; width: {W}px; height: {H}px; padding: 72px 66px 56px;
      display: flex; flex-direction: column;
      background:
        radial-gradient(ellipse 80% 45% at 50% 18%, rgba(228,198,135,0.12), transparent 70%),
        linear-gradient(rgba(255,255,255,0.025) 1px, transparent 1px),
        linear-gradient(90deg, rgba(255,255,255,0.025) 1px, transparent 1px),
        #121211;
      background-size: auto, 48px 48px, 48px 48px, auto;
    }}
    .top {{ display: flex; justify-content: space-between; font-family: "SF Mono", Menlo, sans-serif; font-size: 20px; font-weight: 700; color: #E4C687; letter-spacing: 1px; padding-bottom: 18px; border-bottom: 1px solid rgba(228,198,135,0.34); }}
    .head {{ margin-top: 54px; text-align: center; }}
    .head h1 {{ font-family: "Songti SC", "STSong", Georgia, serif; font-size: 86px; font-weight: 900; line-height: 1.16; color: #FFFFFF; letter-spacing: 1px; }}
    .head h2 {{ margin-top: 16px; font-family: "Songti SC", "STSong", Georgia, serif; font-size: 74px; font-weight: 900; line-height: 1.16; color: #F3D37A; }}
    .rule {{ width: 180px; height: 3px; background: linear-gradient(90deg, rgba(243,211,122,0), #F3D37A, rgba(243,211,122,0)); margin: 28px auto; }}
    .sub {{ font-size: 28px; color: rgba(247,244,236,0.88); font-weight: 600; }}
    .shock-pair {{ margin-top: 72px; display: grid; grid-template-columns: 1fr 1fr; gap: 24px; }}
    .mid-strip {{ margin-top: 32px; background: rgba(255,255,255,0.045); border: 1px solid rgba(243,211,122,0.28); border-radius: 20px; padding: 26px 32px; display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; text-align: center; }}
    .ms-item b {{ font-family: Georgia, "Songti SC", serif; font-size: 38px; color: #7DD3B0; display: block; }}
    .ms-item b.w {{ color: #F7F4EC; }} .ms-item b.r {{ color: #F08578; }}
    .ms-item span {{ font-size: 20px; color: rgba(247,244,236,0.72); margin-top: 6px; display: block; }}
    .scard {{ background: rgba(255,255,255,0.05); border: 1.5px solid rgba(255,255,255,0.14); border-radius: 24px; padding: 38px 30px; text-align: center; }}
    .scard.red {{ border-top: 5px solid #E88B84; }} .scard.gold {{ border-top: 5px solid #F3D37A; }}
    .s-tag {{ font-family: "SF Mono", Menlo, sans-serif; font-size: 19px; font-weight: 700; color: rgba(247,244,236,0.62); letter-spacing: 1px; }}
    .s-num {{ font-family: Georgia, "Songti SC", serif; font-size: 92px; font-weight: 900; margin-top: 14px; line-height: 1.05; }}
    .s-num.r {{ color: #F08578; }} .s-num.g {{ color: #F3D37A; }}
    .s-desc {{ margin-top: 16px; font-size: 26px; font-weight: 700; color: #F7F4EC; line-height: 1.4; }}
    .s-sub {{ margin-top: 8px; font-size: 21px; color: rgba(247,244,236,0.70); }}
    .arch-card {{ margin-top: auto; background: rgba(24,22,19,0.92); border: 1.5px solid rgba(243,211,122,0.44); border-radius: 24px; padding: 26px 28px; }}
    .ak {{ font-family: "SF Mono", Menlo, "PingFang SC", sans-serif; font-size: 20px; font-weight: 700; color: #F3D37A; letter-spacing: 1px; margin-bottom: 16px; }}
    .ag {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }}
    .ab {{ background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.12); border-radius: 16px; padding: 16px; }}
    .ab b {{ font-family: "Songti SC", Georgia, serif; font-size: 26px; color: #F3D37A; display: block; margin-bottom: 6px; }}
    .ab span {{ font-size: 19px; color: rgba(247,244,236,0.82); line-height: 1.42; }}
    .disc {{ margin-top: 22px; text-align: center; font-size: 18px; color: rgba(247,244,236,0.52); }}
    </style></head><body><div id="canvas">
      <div class="top"><span>LOKA WORLD · 2026–2036</span><span>108,000 + 36,000 RUNS</span></div>
      <div class="head">
        <h1>AI模拟10万次未来10年</h1>
        <h2>180种活法谁最先返贫？</h2>
        <div class="rule"></div>
        <div class="sub">无 AI 常态 → AI 加速洗牌 → 城际与家底双反转</div>
      </div>
      <div class="shock-pair">
        <div class="scard red">
          <div class="s-tag">观望不用 AI 的白领</div>
          <div class="s-num r">-33名</div>
          <div class="s-desc">同岗差出 56 个身位</div>
          <div class="s-sub">追风口烧试错比不动更亏</div>
        </div>
        <div class="scard gold">
          <div class="s-tag">80万起步踩错死穴</div>
          <div class="s-num g">215万</div>
          <div class="s-desc">反被负 3 万寒门甩开</div>
          <div class="s-sub">高杠杆+月光 55.8% 返贫</div>
        </div>
      </div>
      <div class="mid-strip">
        <div class="ms-item"><b class="w">96.5万</b><span>全社会10年中位净资产</span></div>
        <div class="ms-item"><b>275.9万</b><span>稳赢#1 · 0%返贫</span></div>
        <div class="ms-item"><b class="r">58.7%</b><span>全职创业真实返贫率</span></div>
      </div>
      <div class="arch-card">
        <div class="ak">透明实验架构 · 严格 t=0 净资产零作弊</div>
        <div class="ag">
          <div class="ab"><b>4 开关 180 种人</b><span>底盘×AI×杠杆×结余，120 个月逐月现金流。</span></div>
          <div class="ab"><b>3 轮递进对照</b><span>无 AI / AI 加速 / 现实家底与一二三线。</span></div>
          <div class="ab"><b>方差与死穴拆解</b><span>买房首付等额抵消，含法拍折价与高息贷。</span></div>
        </div>
      </div>
      <div class="disc">固定种子 20262036 · 人民币实算 · 仅供参考，不构成投资或职业建议</div>
    </div></body></html>"""


def main():
    ha = os.path.join(OUT_DIR, "_cover_a.html")
    open(ha, "w", encoding="utf-8").write(build_cover_a())
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True, args=["--disable-gpu", "--disable-dev-shm-usage", "--use-gl=angle", "--use-angle=swiftshader"])
        page = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        page.goto(f"file://{ha}")
        page.wait_for_timeout(150)
        page.screenshot(path=OUT_A)
        b.close()
    os.remove(ha)
    if os.path.exists(XHS_LIGHT):
        shutil.copyfile(XHS_LIGHT, OUT_B)
    print("SIM28 COVERS DONE ->", OUT_A, OUT_B)


if __name__ == "__main__":
    main()
