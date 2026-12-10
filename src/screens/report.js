// Report screen — LokaWorld Flow design (Stage 4, light)
// 3-column research-paper layout: TOC sidebar / serif document / chat sidebar.
//
// Content sourced from peter-jim's reference run (Taylor Swift Eras Tour
// Singapore — multi-agent world model simulation, ZH).

import { fetchProjectData, adaptReportForFrontend } from '../lib/project_client.js';
import { renderInlineChart, CHART_TITLES, hasChartData, renderExhibit } from '../components/inline-charts.js';
import { getDemoCase } from '../lib/participation_state.js';
import { enrichReport } from '../data/use_case_demos.js';
import { applyEvidence, renderEvidenceSummaryHtml } from '../lib/evidence.js';

const SECTIONS = [
  { id: 'rs-abstract', toc: 'Executive Brief' },
  { id: 'rs-1', toc: '1. Executive Summary' },
  { id: 'rs-2', toc: '2. Situation Assessment' },
  { id: 'rs-3', toc: '3. Core Findings' },
  { id: 'rs-4', toc: '4. Scenario Analysis' },
  { id: 'rs-5', toc: '5. Risk Register' },
  { id: 'rs-6', toc: '6. Recommendations' },
];

const CHAT_HEURISTICS = [
  {
    re: /summary|summarise|关键|核心|总结|key|finding/i,
    a: '核心发现：(1) 净 GDP 贡献保守估计 S$2.5–3.5 亿，远低于流传的 "10 亿" 总支出口径；(2) 酒店业是绝对受益主体，核心区 ADR +35%、入住率达 98%；(3) 樟宜机场国际抵港同比 +40%；(4) 经济效应呈"核心区高集中、外围低渗透"双速结构；(5) 基准情景下季度环比 GDP 贡献 0.1–0.3%。',
  },
  {
    re: /risk|风险|下行|担忧/i,
    a: '主要下行风险：① 极端天气/安全事件中断（概率中、影响高）；② 区域游客的替代效应（概率 >60%，可使净贡献缩水 30–50%）；③ 票务/官方周边收入外流海外（概率 >80%，本地留存被稀释 40%+）；④ 基层小微商户被排除在红利外（概率 >70%）。详见第 5 章风险登记表。',
  },
  {
    re: /actual|真实|实际|对比|history|历史/i,
    a: '与历史对标：基准情景参考了 2019 K-pop 演唱会数据（活动周 Tampines 小贩中心营业额 -7%）和 F1 夜赛对季度 GDP 0.1–0.3% 的贡献区间。Taylor Swift 巡演的国际客流强度高于 F1（樟宜国际抵港 +40% vs F1 时期 +18%），但替代效应风险也更显著。',
  },
  {
    re: /methodology|方法|仿真|simulation|framework/i,
    a: '仿真框架：基于 2,000 个 Agent（按新加坡 2023 人口普查 + HES 2022/23 收入分布抽样），运行 OASIS 多智能体交互引擎 120 轮（覆盖会前 2 周/会期 6 天/会后 2 周）。每个 Agent 携带 180 天传记记忆 + 15–50 节点社交图。Agent 行为聚合后送入投入产出 + Monte Carlo (n=10,000) 量化层。',
  },
  {
    re: /scenario|情景|乐观|悲观/i,
    a: '三情景对比：乐观（0.3–0.5% 季度 GDP，长程国际客 + 文化导览联动）、基准（0.1–0.3%，区域短途客为主）、悲观（< 0.05%，需求转移 + 运营中断）。差异核心在国际客流性质（净新增 vs 转移）、停留时长、本地嵌入深度。详见第 4 章。',
  },
  {
    re: /multiplier|乘数|spillover|溢出/i,
    a: '乘数系数（直接 → 间接）：酒店 1.3–1.5、航空 1.2–1.4、F&B 1.1–1.3、零售 1.0–1.2。空间衰减明显：核心区 3 公里内乘数 >1.3，外围社区跌至 1.0 附近，反映基层商户难以接入主流客流。',
  },
  {
    re: /hotel|酒店|住宿|adr/i,
    a: '酒店业是核心载体：滨海湾/乌节路核心区 ADR +35%、入住率达 98%。直接贡献 S$110–140M（占四大行业近一半）。但红利高度集中于国际连锁 + 高端精品酒店，本地民宿受益有限。Agent #124 数据 + traveltech_2 平台搜索量 +320% 共同验证。',
  },
  {
    re: /substitut|替代|挤出/i,
    a: '替代效应是基准 → 悲观情景的关键变量。当区域游客（雅加达、吉隆坡）将既有娱乐预算转移到 Taylor Swift 巡演时，并未创造净新增需求；本地居民因避堵减少市中心消费，进一步抵消。前期数据（2019 K-pop 演唱会 Tampines -7%）显示这种挤出效应可达营业额 7–10%。',
  },
];

const HERO_STATS = [
  { num: 'S$<em>2.5–3.5</em>亿', label: '净 GDP 贡献（保守估计）<br><span>区分总支出口径与本地价值留存</span>' },
  { num: '<em>+0.1–0.3</em>pp', label: '季度环比 GDP 贡献率<br><span>基准情景，对标 F1 夜赛历史</span>' },
  { num: '<em>+40</em>%', label: '樟宜机场国际抵港同比<br><span>演唱会三晚周末，宽体机频次显著上升</span>' },
];

export function createReport() {
  const el = document.createElement('div');
  el.className = 'screen flow-screen flow-screen--report';
  el.id = 'screen-report';

  const tocHtml = SECTIONS.map(s => `<li><a href="#${s.id}">${s.toc}</a></li>`).join('');
  const heroHtml = HERO_STATS.map(s => `
    <div class="report-doc__hs">
      <div class="report-doc__hs-num">${s.num}</div>
      <div class="report-doc__hs-lbl">${s.label}</div>
    </div>
  `).join('');

  el.innerHTML = `
    <style id="report-action-styles">
      /* Inline action toolbar — sits at the top of the report header
         so the Download / Cite / New-scenario buttons are visible at
         every viewport width (the sidebar version disappears below
         1180px). Scrolls with the page; the FAB stack below picks up
         once the header scrolls off. */
      .report-doc__top {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 16px;
        flex-wrap: wrap;
        margin-bottom: 18px;
      }
      .report-doc__top .report-doc__meta {
        margin-bottom: 0 !important;
        font-family: 'JetBrains Mono', monospace;
        font-size: 11px;
        color: #94a3b8;
        letter-spacing: 0.08em;
        text-transform: uppercase;
      }
      .report-doc__actions {
        display: flex;
        gap: 8px;
        flex-shrink: 0;
        flex-wrap: wrap;
      }
      .report-doc__action-btn {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 7px 14px;
        border-radius: 999px;
        border: 1px solid rgba(15,23,42,0.10);
        background: #ffffff;
        color: #0f172a;
        font-family: 'Inter Tight', system-ui, sans-serif;
        font-size: 12.5px;
        font-weight: 500;
        cursor: pointer;
        transition: border-color 0.15s ease,
                    box-shadow 0.15s ease,
                    transform 0.08s ease,
                    background 0.15s ease;
      }
      .report-doc__action-btn:hover {
        border-color: rgba(251,124,77,0.55);
        box-shadow: 0 1px 3px rgba(251,124,77,0.08);
      }
      .report-doc__action-btn:active {
        transform: translateY(1px);
      }
      .report-doc__action-btn--primary {
        background: linear-gradient(180deg, #fb7c4d 0%, #ea6a3c 100%);
        color: #ffffff;
        border-color: transparent;
        box-shadow: 0 1px 0 rgba(255,255,255,0.18) inset,
                    0 1px 3px rgba(234,106,60,0.22);
      }
      .report-doc__action-btn--primary:hover {
        background: linear-gradient(180deg, #ff8a5e 0%, #f87741 100%);
        border-color: transparent;
        box-shadow: 0 1px 0 rgba(255,255,255,0.20) inset,
                    0 2px 6px rgba(234,106,60,0.30);
      }
      .report-doc__action-btn svg {
        width: 13px; height: 13px;
        stroke-width: 1.8;
      }
      .report-doc__action-btn--copied {
        background: rgba(22,163,74,0.10);
        border-color: rgba(22,163,74,0.35);
        color: #15803d;
      }

      /* Floating action stack for scroll navigation. Anchored at the
         BOTTOM-LEFT of the viewport so it doesn't collide with the
         chat input pinned at the bottom-right of the chat panel (or,
         on narrow viewports, the stacked chat at the bottom of the
         page). TOC is the only thing on the left and it's usually
         short enough to leave the bottom-left corner empty.
         Appears once the user scrolls past the header. Each button is
         independently shown/hidden based on whether there's further
         room to scroll in that direction. */
      .report-fab-stack {
        position: fixed;
        bottom: 28px;
        left: 28px;
        display: flex;
        flex-direction: column;
        gap: 10px;
        z-index: 40;
        pointer-events: none;
      }
      .report-fab {
        position: relative;
        width: 48px;
        height: 48px;
        border-radius: 50%;
        background: #fb7c4d;
        border: 1px solid rgba(234,106,60,0.9);
        color: #ffffff;
        display: grid;
        place-items: center;
        cursor: pointer;
        box-shadow: 0 12px 28px rgba(251,124,77,0.45),
                    0 4px 10px rgba(15,23,42,0.18),
                    0 1px 0 rgba(255,255,255,0.25) inset;
        opacity: 0;
        transform: translateY(8px);
        transition: opacity 0.25s cubic-bezier(0.22,1,0.36,1),
                    transform 0.18s cubic-bezier(0.22,1,0.36,1),
                    background-color 0.15s ease,
                    box-shadow 0.18s ease;
        pointer-events: none;
      }
      .report-fab.is-visible {
        opacity: 1;
        transform: translateY(0);
        pointer-events: auto;
      }
      .report-fab:hover {
        background: #ea6a3c;
        transform: translateY(-2px);
        box-shadow: 0 16px 32px rgba(251,124,77,0.55),
                    0 6px 14px rgba(15,23,42,0.22),
                    0 1px 0 rgba(255,255,255,0.3) inset;
      }
      .report-fab:active {
        transform: translateY(0);
        box-shadow: 0 8px 18px rgba(251,124,77,0.4),
                    0 2px 6px rgba(15,23,42,0.15);
      }
      .report-fab svg {
        width: 20px; height: 20px;
        stroke-width: 2.2;
      }
      /* Tooltip label appears on hover so the affordance is obvious */
      .report-fab::after {
        content: attr(data-label);
        position: absolute;
        left: calc(100% + 12px);
        top: 50%;
        transform: translateY(-50%) translateX(-4px);
        background: #0f172a;
        color: #ffffff;
        font-family: 'Inter Tight', system-ui, sans-serif;
        font-size: 12px;
        font-weight: 500;
        letter-spacing: 0.01em;
        padding: 6px 10px;
        border-radius: 6px;
        white-space: nowrap;
        opacity: 0;
        pointer-events: none;
        transition: opacity 0.15s ease, transform 0.15s ease;
        box-shadow: 0 4px 12px rgba(15,23,42,0.18);
      }
      .report-fab:hover::after,
      .report-fab:focus-visible::after {
        opacity: 1;
        transform: translateY(-50%) translateX(0);
      }
      /* Subtle attention pulse on first appearance — runs twice then stops */
      @keyframes reportFabPulse {
        0%, 100% { box-shadow: 0 12px 28px rgba(251,124,77,0.45),
                               0 4px 10px rgba(15,23,42,0.18),
                               0 0 0 0 rgba(251,124,77,0.45); }
        50%      { box-shadow: 0 12px 28px rgba(251,124,77,0.45),
                               0 4px 10px rgba(15,23,42,0.18),
                               0 0 0 10px rgba(251,124,77,0); }
      }
      .report-fab.is-visible {
        animation: reportFabPulse 1.8s ease-out 2;
      }
      .report-fab:hover { animation: none; }
      /* Sidebar TOC actions block — now empty since the buttons live
         in the doc header. Hide the wrapper to avoid a blank rule. */
      #screen-report .report-toc__actions:empty { display: none; }

      /* Citation source badges — every blockquote in a section body
         carries a data-source attribute ("web" or "sim") that the
         backend's HTML post-processor stamps on. The badge sits on top
         of the existing blockquote styling (orange rule + serif italic)
         so the visual rhythm of the page doesn't change — it just adds
         a small pill that reads "Real-world source" or "Simulation".
         Reader can see at a glance which claims are grounded in real
         data vs which are inferences from the agent simulation. */
      #screen-report blockquote[data-source] {
        position: relative;
        padding-top: 30px !important;  /* room for the badge */
      }
      #screen-report blockquote[data-source]::before {
        position: absolute;
        top: 8px; left: 16px;
        display: inline-flex;
        align-items: center;
        gap: 5px;
        padding: 3px 9px 3px 7px;
        border-radius: 999px;
        font-family: 'Inter Tight', system-ui, sans-serif;
        font-size: 10.5px;
        font-weight: 600;
        font-style: normal;          /* override parent italic */
        letter-spacing: 0.04em;
        text-transform: uppercase;
        line-height: 1;
      }
      #screen-report blockquote[data-source="web"]::before {
        content: 'Real-world source';
        background: rgba(169,133,63,0.09);
        color: #8a6d2f;
        border: 1px solid rgba(169,133,63,0.32);
      }
      #screen-report blockquote[data-source="sim"]::before {
        content: 'Simulation';
        background: rgba(124,149,189,0.10);
        color: #4a5568;
        border: 1px solid rgba(124,149,189,0.34);
      }

      /* ── Evidence layer (A/B/C) ──────────────────────────────────────
         A. Inline citation pills — every "(mckinsey.com)" style citation
            becomes a small clickable blue chip so the grounding is visible
            in-line instead of vanishing into grey serif prose. */
      #screen-report .ev-cite {
        display: inline-flex;
        align-items: center;
        gap: 3px;
        margin: 0 1px;
        padding: 0.5px 7px 0.5px 5px;
        border-radius: 999px;
        background: rgba(169,133,63,0.09);
        border: 1px solid rgba(169,133,63,0.28);
        color: #8a6d2f !important;
        font-family: 'Inter Tight', system-ui, sans-serif;
        font-size: 0.78em;
        font-weight: 500;
        font-style: normal;
        line-height: 1.3;
        text-decoration: none;
        white-space: nowrap;
        vertical-align: baseline;
        transition: background 0.13s ease, border-color 0.13s ease, transform 0.08s ease;
      }
      #screen-report .ev-cite:hover {
        background: rgba(169,133,63,0.16);
        border-color: rgba(169,133,63,0.5);
      }
      #screen-report .ev-cite:active { transform: translateY(0.5px); }
      /* Deep-link citations (backfilled full article URL) read as solid +
         slightly bolder so they're visibly stronger than home-page-only
         domain citations. */
      #screen-report .ev-cite--deep {
        background: rgba(169,133,63,0.16);
        border-color: rgba(169,133,63,0.45);
        font-weight: 600;
      }
      #screen-report .ev-cite--deep:hover {
        background: rgba(169,133,63,0.24);
      }
      #screen-report .ev-cite__ico { font-size: 0.82em; line-height: 1; }
      #screen-report .ev-cite__txt {
        max-width: 240px;
        overflow: hidden;
        text-overflow: ellipsis;
      }

      /* B. Per-section evidence credit — one quiet editorial line under each
         h2 (matches the case-page treatment). evidence.js emits a "Sourced
         from N real-world references" sentence where only the figure (.ev-bar__n)
         is weighted, in gold. No box, no caps, no pills. */
      #screen-report .ev-bar {
        margin: -2px 0 20px;
      }
      #screen-report .ev-bar__text {
        font-family: 'Source Serif 4', Georgia, serif;
        font-style: italic;
        font-size: 14px;
        line-height: 1.5;
        color: #475569;
        letter-spacing: 0.005em;
      }
      #screen-report .ev-bar__n {
        font-style: normal;
        font-weight: 600;
        color: #a9853f;
        font-variant-numeric: tabular-nums;
        padding: 0 0.5px;
      }
      #screen-report .ev-bar__ico { display: none; }

      /* C. Evidence summary section (appended at end of report). */
      #screen-report .ev-sum__stats {
        display: grid;
        grid-template-columns: repeat(3, 1fr);
        gap: 12px;
        margin: 0 0 26px;
      }
      #screen-report .ev-sum__stat {
        padding: 18px 20px;
        border-radius: 10px;
        background: rgba(169,133,63,0.05);
        border: 1px solid rgba(169,133,63,0.18);
        text-align: center;
      }
      #screen-report .ev-sum__stat-num {
        font-family: 'Source Serif 4', Georgia, serif;
        font-size: 32px;
        line-height: 1;
        color: #8a6d2f;
        font-weight: 600;
      }
      #screen-report .ev-sum__stat-lbl {
        font-family: 'Inter Tight', system-ui, sans-serif;
        font-size: 12px;
        color: #64748b;
        margin-top: 8px;
        line-height: 1.35;
      }
      #screen-report .ev-sum__group { margin-bottom: 22px; }
      #screen-report .ev-sum__gh {
        display: flex;
        align-items: center;
        gap: 8px;
        font-family: 'Inter Tight', system-ui, sans-serif;
        font-size: 13px;
        font-weight: 600;
        letter-spacing: 0.02em;
        text-transform: uppercase;
        color: #334155;
        margin: 0 0 12px;
      }
      #screen-report .ev-sum__gh-ico { font-size: 15px; }
      #screen-report .ev-sum__list {
        list-style: none;
        margin: 0;
        padding: 0;
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
      }
      #screen-report .ev-sum__list--sim {
        flex-direction: column;
        gap: 10px;
      }
      #screen-report .ev-sum__row {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 6px 12px;
        border-radius: 999px;
        background: rgba(169,133,63,0.06);
        border: 1px solid rgba(169,133,63,0.22);
      }
      #screen-report .ev-sum__ico { font-size: 12px; line-height: 1; }
      #screen-report .ev-sum__link {
        display: inline-flex;
        align-items: center;
        gap: 7px;
        min-width: 0;
        font-family: 'Inter Tight', system-ui, sans-serif;
        font-size: 13px;
        font-weight: 500;
        color: #8a6d2f;
        text-decoration: none;
      }
      #screen-report .ev-sum__link:hover { text-decoration: underline; }
      /* Favicon — was unconstrained, so 64px source logos blew the pills apart.
         Pin to a small square, contained + rounded, like a source mark. */
      #screen-report .ev-sum__fav {
        flex: none;
        width: 16px;
        height: 16px;
        border-radius: 3px;
        object-fit: contain;
      }
      #screen-report .ev-sum__dom {
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
      }
      #screen-report .ev-sum__count {
        font-family: 'JetBrains Mono', monospace;
        font-size: 10.5px;
        color: #64748b;
      }
      #screen-report .ev-sum__simrow {
        padding: 2px 0 2px 18px;
        border-radius: 0;
        background: none;
        border-left: 0;
      }
      #screen-report .ev-sum__simtext {
        font-family: 'Source Serif 4', Georgia, serif;
        font-style: italic;
        font-size: 14px;
        line-height: 1.55;
        color: #1e293b;
      }
      #screen-report .ev-sum__simsec {
        font-family: 'JetBrains Mono', monospace;
        font-size: 10px;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        color: #4a5568;
        margin-top: 8px;
      }
      #screen-report .ev-sum__empty { color: #94a3b8; font-size: 13px; }
      @media (max-width: 560px) {
        #screen-report .ev-sum__stats { grid-template-columns: 1fr; }
      }
      /* On narrow screens shorten the badge label so it doesn't eat the
         quote's top line (no emoji — the desktop badge dropped them too). */
      @media (max-width: 540px) {
        #screen-report blockquote[data-source="web"]::before {
          content: 'Source';
          padding: 3px 8px;
        }
        #screen-report blockquote[data-source="sim"]::before {
          content: 'Sim';
          padding: 3px 8px;
        }
      }

      /* Narrow viewports: tighten the gutter and shrink the buttons
         a touch so they don't fight the smaller doc padding. Still
         bottom-left so they never cross paths with the chat input. */
      @media (max-width: 720px) {
        .report-fab-stack {
          bottom: 16px;
          left: 16px;
          gap: 8px;
        }
        .report-fab {
          width: 44px; height: 44px;
        }
        .report-fab::after { display: none; }
      }
      /* Phones: the 44px discs read as heavy next to body text — shrink to
         a lighter 36px with a smaller glyph and a softer shadow. */
      @media (max-width: 480px) {
        .report-fab-stack { bottom: 14px; left: 14px; gap: 8px; }
        .report-fab {
          width: 36px; height: 36px;
          box-shadow: 0 6px 16px rgba(251,124,77,0.38),
                      0 2px 6px rgba(15,23,42,0.14);
        }
        .report-fab svg { width: 16px; height: 16px; }
      }
      /* ── Report layout — responsive ────────────────────────────────────
         The shell is a 3-col grid (TOC · doc · chat). The old breakpoint
         targeted a stale class name (.report-layout) so it NEVER fired — on
         tablet/phone the 220px TOC + chat column stayed, squeezing the doc
         into a narrow strip (worst on shared links opened on mobile). These
         rules actually collapse it. */
      /* Tablet: drop the chat column; TOC + doc share the width. */
      @media (max-width: 1080px) {
        #screen-report .report-shell {
          grid-template-columns: 200px minmax(0, 1fr);
        }
        #screen-report .report-chat { display: none; }
      }
      /* Phone: single column — hide the TOC rail, let the doc go full-width,
         tighten the reading padding so prose isn't crushed. */
      @media (max-width: 760px) {
        #screen-report .report-shell {
          grid-template-columns: 1fr;
          padding-top: 12px;
        }
        #screen-report .report-toc { display: none; }
        #screen-report .report-doc {
          padding: 28px 20px 60px;
          border-left: 0;
          border-right: 0;
          font-size: 1rem;
        }
        #screen-report .report-doc__head { padding: 8px 0 24px; }
        /* Hero stats stack vertically instead of 3 cramped columns. */
        #screen-report .report-doc__hero-stats { grid-template-columns: 1fr; }
        #screen-report .report-doc__hs { border-right: 0; border-bottom: 1px solid rgba(0,0,0,0.06); }
        #screen-report .report-doc__hs:last-child { border-bottom: 0; }
        /* Section body padding was 32px 48px — far too wide for a phone. */
        #screen-report .report-section { padding-left: 0 !important; padding-right: 0 !important; }
        /* Action buttons wrap instead of overflowing off-screen. */
        #screen-report .report-doc__actions { flex-wrap: wrap; }
      }

      /* Share-link viewers don't have a session — strip every piece
         of chrome that implies "you can act on this report" so the
         page reads as a static, finished artifact. */
      body.loka-share-mode .flow-nav { display: none; }
      body.loka-share-mode #screen-report .report-chat { display: none; }
      body.loka-share-mode #screen-report .report-shell {
        grid-template-columns: 220px minmax(0, 1fr);
        padding-top: 56px;
      }
      /* Share mode on phone: same single-column collapse as the logged-in
         report. This rule needs the share-mode specificity to beat the 2-col
         rule above (which otherwise wins over the plain @media rule and leaves
         the 220px TOC squeezing the doc — the exact mobile-share breakage). */
      @media (max-width: 760px) {
        body.loka-share-mode #screen-report .report-shell {
          grid-template-columns: 1fr;
          padding-top: 8px;
        }
        body.loka-share-mode #screen-report .report-toc { display: none; }
      }
      /* Real DOM banner (injected by main.js) replaces the previous
         ::before pseudo-element. Need a real element so the left side
         can host a clickable logo that takes the share viewer to the
         marketing home — a discovery hook for visitors who landed
         here from a link a friend forwarded them. */
      .loka-share-banner {
        position: fixed; top: 0; left: 0; right: 0;
        z-index: 50;
        height: 48px;
        padding: 0 22px;
        display: flex; align-items: center; justify-content: space-between;
        gap: 16px;
        background: rgba(254,252,247,0.94);
        backdrop-filter: blur(10px);
        border-bottom: 1px solid rgba(15,23,42,0.06);
        font-family: 'Inter Tight', system-ui, sans-serif;
      }
      .loka-share-banner__home {
        display: inline-flex; align-items: center; gap: 10px;
        text-decoration: none; cursor: pointer;
        padding: 6px 10px; margin-left: -10px;
        border-radius: 8px;
        transition: background-color 0.15s ease;
      }
      .loka-share-banner__home:hover {
        background: rgba(15,23,42,0.04);
      }
      .loka-share-banner__logo {
        width: 22px; height: 22px;
        border-radius: 6px;
        background: linear-gradient(135deg, #fb7c4d 0%, #ea6a3c 100%);
        display: grid; place-items: center;
        color: #ffffff;
        font-family: 'Source Serif 4', Georgia, serif;
        font-style: italic;
        font-weight: 600;
        font-size: 14px;
        line-height: 1;
        box-shadow: 0 2px 6px rgba(251,124,77,0.30);
      }
      .loka-share-banner__brand {
        font-family: 'Source Serif 4', Georgia, serif;
        font-size: 15px;
        font-weight: 500;
        color: #0f172a;
        letter-spacing: -0.01em;
      }
      .loka-share-banner__brand em {
        color: #fb7c4d;
        font-style: italic;
      }
      .loka-share-banner__tag {
        font-size: 11px;
        font-weight: 500;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        color: rgba(15,23,42,0.5);
        display: inline-flex; align-items: center; gap: 8px;
      }
      .loka-share-banner__tag::before {
        content: '';
        width: 6px; height: 6px;
        border-radius: 50%;
        background: #fb7c4d;
        display: inline-block;
      }
      @media (max-width: 560px) {
        .loka-share-banner { padding: 0 14px; height: 44px; }
        .loka-share-banner__brand { display: none; }
        .loka-share-banner__tag { font-size: 10px; letter-spacing: 0.06em; }
      }
    </style>
    <div class="report-shell">
      <aside class="report-toc">
        <div class="report-toc__label">In this report</div>
        <ol class="report-toc__list" id="report-toc-list"></ol>
        <div class="report-toc__actions"></div>
      </aside>

            <article class="report-doc" id="report-doc">
        <div class="report-doc__empty" style="
             display:flex; flex-direction:column; align-items:center;
             justify-content:center; min-height:60vh;
             padding:64px 48px; text-align:center;
             font-family:'Inter Tight',system-ui,sans-serif;">
          <div aria-hidden="true" style="
               width:72px; height:72px; border-radius:50%;
               background:rgba(251,124,77,0.08);
               display:grid; place-items:center;
               margin-bottom:24px;">
            <svg width="32" height="32" viewBox="0 0 24 24" fill="none"
                 stroke="#fb7c4d" stroke-width="1.5"
                 stroke-linecap="round" stroke-linejoin="round">
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
              <polyline points="14 2 14 8 20 8"/>
              <line x1="9" y1="13" x2="15" y2="13"/>
              <line x1="9" y1="17" x2="13" y2="17"/>
            </svg>
          </div>
          <h2 style="font-family:'Source Serif 4',Georgia,serif;
                     font-weight:400; font-size:28px; line-height:1.2;
                     letter-spacing:-0.02em; color:#0f172a;
                     margin:0 0 12px;">
            No report selected.
          </h2>
          <p style="margin:0 0 28px; color:#64748b; font-size:15px;
                    line-height:1.55; max-width:440px;">
            Pick a completed analysis from your
            <strong style="color:#0f172a; font-weight:500;">Workbench</strong>
            to open its report here. Reports are user-scoped — only
            yours show up.
          </p>
          <div style="display:flex; gap:12px; flex-wrap:wrap;
                      justify-content:center;">
            <button type="button" id="btn-empty-go-workbench"
                    style="display:inline-flex; align-items:center; gap:8px;
                           padding:10px 18px; border-radius:999px;
                           background:#fb7c4d; color:#fff; border:none;
                           font-family:inherit; font-size:14px;
                           font-weight:500; cursor:pointer;
                           transition:background 0.15s;">
              Go to Workbench →
            </button>
            <button type="button" id="btn-empty-new-scenario"
                    style="display:inline-flex; align-items:center; gap:8px;
                           padding:10px 18px; border-radius:999px;
                           background:#fff; color:#0f172a;
                           border:1px solid rgba(0,0,0,0.12);
                           font-family:inherit; font-size:14px;
                           font-weight:500; cursor:pointer;
                           transition:border-color 0.15s;">
              + Start a new analysis
            </button>
          </div>
        </div>
      </article>

      <aside class="report-chat">
        <div class="report-chat__head">
          <div class="report-chat__title">Ask the model</div>
          <div class="report-chat__sub">Loka has read every line of this report.</div>
        </div>
        <div class="report-chat__body" id="report-chat-body">
          <div class="report-chat__msg">
            <div class="report-chat__avatar">L</div>
            <div class="report-chat__bubble">Hi — I'm Loka, the analyst behind this run. Ask me anything about this report: key findings, risks, scenario comparisons, methodology, comparisons against historical/real-world data — all fair game.</div>
          </div>
        </div>
        <div class="report-chat__suggest" id="report-chat-suggest">
          <button class="report-chat__sug">Summarise key findings</button>
          <button class="report-chat__sug">Main risks</button>
          <button class="report-chat__sug">Differences across the three scenarios</button>
          <button class="report-chat__sug">Explain the substitution effect</button>
        </div>
        <form class="report-chat__form" id="report-chat-form">
          <input type="text" class="report-chat__input" placeholder="Ask a question…" id="report-chat-input">
          <button type="submit" class="report-chat__send">→</button>
        </form>
      </aside>
    </div>
    <!-- Floating scroll-navigation cluster. Always in the DOM; each
         button toggles .is-visible based on scroll position + whether a
         report is loaded. Pure transform/opacity animations to keep
         scrolling on the GPU's hot path. -->
    <div class="report-fab-stack" id="report-fab-stack" aria-label="Report navigation">
      <button type="button" class="report-fab" id="report-fab-top"
              data-label="Jump to top"
              title="Jump to top" aria-label="Jump to top">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
             stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <polyline points="18 15 12 9 6 15"/>
        </svg>
      </button>
      <button type="button" class="report-fab" id="report-fab-bottom"
              data-label="Jump to bottom"
              title="Jump to bottom" aria-label="Jump to bottom">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
             stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <polyline points="6 9 12 15 18 9"/>
        </svg>
      </button>
    </div>
  `;

  // ── TOC scroll-spy ──
  const tocLinks = el.querySelectorAll('.report-toc__list a');
  function activateLink(id) {
    tocLinks.forEach(a => a.classList.toggle('is-active', a.getAttribute('href') === '#' + id));
  }
  tocLinks.forEach(a => {
    a.addEventListener('click', e => {
      e.preventDefault();
      const id = a.getAttribute('href').slice(1);
      const target = el.querySelector('#' + id);
      if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
      activateLink(id);
    });
  });
  activateLink(SECTIONS[0].id);

  // ── Chat ──
  const chatBody = el.querySelector('#report-chat-body');
  const chatForm = el.querySelector('#report-chat-form');
  const chatInput = el.querySelector('#report-chat-input');
  const sendBtn = el.querySelector('.report-chat__send');

  // Conversation history sent to /api/chat each turn (server is stateless).
  // Capped so old turns drop out before the request grows beyond LLM context.
  const MAX_HISTORY_TURNS = 16;
  const REPORT_CONTEXT_CHAR_BUDGET = 12000;
  const chatHistory = [];

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');
  }

  // Minimal markdown → HTML for chat bubbles. Handles ###/##/# headers,
  // **bold**, *italic*, `code`, blockquote, and unordered/ordered lists.
  // Escapes HTML first so model output can't inject script tags. Bot
  // replies and user messages both pass through this — user input rarely
  // contains markdown but if it does we render it consistently.
  function renderMarkdown(text) {
    if (!text) return '';
    let s = escapeHtml(String(text));

    // Code blocks ```...```
    s = s.replace(/```([\s\S]*?)```/g, (_, code) =>
      `<pre style="background:rgba(0,0,0,0.04);padding:8px 10px;border-radius:6px;font-size:12px;overflow-x:auto;margin:6px 0;"><code>${code.trim()}</code></pre>`
    );
    // Inline code
    s = s.replace(/`([^`\n]+)`/g, '<code style="background:rgba(0,0,0,0.05);padding:1px 5px;border-radius:3px;font-size:0.92em;">$1</code>');
    // Headers (process longest first)
    s = s.replace(/^###\s+(.+)$/gm, '<div style="font-weight:600;font-size:1em;margin:8px 0 4px;">$1</div>');
    s = s.replace(/^##\s+(.+)$/gm, '<div style="font-weight:600;font-size:1.05em;margin:10px 0 4px;">$1</div>');
    s = s.replace(/^#\s+(.+)$/gm, '<div style="font-weight:700;font-size:1.1em;margin:10px 0 6px;">$1</div>');
    // Bold / italic — bold first so **x** doesn't get eaten by italic
    s = s.replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>');
    s = s.replace(/(?<!\*)\*([^*\n]+)\*(?!\*)/g, '<em>$1</em>');
    // Blockquote
    s = s.replace(/^&gt;\s?(.+)$/gm,
      '<div style="border-left:3px solid #d1d5db;padding-left:10px;color:#475569;margin:4px 0;">$1</div>');
    // Lists: gather contiguous list lines and wrap in <ul>/<ol>
    const lines = s.split('\n');
    const out = [];
    let listKind = null; // 'ul' | 'ol' | null
    for (const line of lines) {
      const ulMatch = /^[-*]\s+(.+)$/.exec(line);
      const olMatch = /^\d+\.\s+(.+)$/.exec(line);
      if (ulMatch) {
        if (listKind !== 'ul') { if (listKind) out.push(`</${listKind}>`); out.push('<ul style="padding-left:20px;margin:4px 0;">'); listKind = 'ul'; }
        out.push(`<li style="margin:2px 0;">${ulMatch[1]}</li>`);
      } else if (olMatch) {
        if (listKind !== 'ol') { if (listKind) out.push(`</${listKind}>`); out.push('<ol style="padding-left:22px;margin:4px 0;">'); listKind = 'ol'; }
        out.push(`<li style="margin:2px 0;">${olMatch[1]}</li>`);
      } else {
        if (listKind) { out.push(`</${listKind}>`); listKind = null; }
        out.push(line);
      }
    }
    if (listKind) out.push(`</${listKind}>`);
    s = out.join('\n');
    // Convert remaining single newlines to <br>, but not inside our injected HTML blocks
    s = s.replace(/\n/g, '<br/>');
    // Tidy up: remove <br> right after closing block tags
    s = s.replace(/(<\/(?:div|ul|ol|pre|li)>)<br\/>/g, '$1');
    return s;
  }

  function pushMsg(text, who) {
    const msg = document.createElement('div');
    msg.className = 'report-chat__msg' + (who === 'user' ? ' report-chat__msg--user' : '');
    // User messages: keep them plain (no markdown) — short questions
    // shouldn't accidentally get markdownified. Bot replies: render
    // markdown so the LLM's **bold**, lists, headers come through.
    const rendered = who === 'user'
      ? escapeHtml(text).replace(/\n/g, '<br/>')
      : renderMarkdown(text);
    msg.innerHTML = `
      <div class="report-chat__avatar">${who === 'user' ? 'You' : 'L'}</div>
      <div class="report-chat__bubble">${rendered}</div>
    `;
    chatBody.appendChild(msg);
    chatBody.scrollTop = chatBody.scrollHeight;
    return msg;
  }

  function pushTyping() {
    const msg = document.createElement('div');
    msg.className = 'report-chat__msg report-chat__msg--typing';
    msg.innerHTML = `
      <div class="report-chat__avatar">L</div>
      <div class="report-chat__bubble"><span style="opacity:0.6;">…</span></div>
    `;
    chatBody.appendChild(msg);
    chatBody.scrollTop = chatBody.scrollHeight;
    return msg;
  }

  // Static heuristic fallback used only when there is no real project loaded
  // (the user is browsing the demo report). Once _loadProject has run we
  // route every turn through /api/chat with the report markdown as context.
  function localFallback(q) {
    // Per-case demo Q&A takes priority over the Taylor Swift heuristics.
    const table = (Array.isArray(el._demoChat) && el._demoChat.length) ? el._demoChat : CHAT_HEURISTICS;
    const hit = table.find(h => h.re.test(q));
    return hit ? hit.a : "I'm the demo assistant — ask me about the findings, risks, scenarios, or recommendations in this report.";
  }

  // Strip OASIS machine identifiers from any text before sending it to
  // the chat LLM as context. Mirrors data_adapter._strip_machine_ids on
  // the backend — the report markdown stored on `el._reportMarkdown` is
  // the RAW LLM output (not the sanitized HTML), so without this scrub
  // the chat LLM would happily copy `governmentagency_1_regionalmy_1_296`
  // tokens straight into its replies.
  const _ID_TYPE_MAP = {
    governmentagency: 'government agency', mediaoutlet: 'media outlet',
    transportoperator: 'transport operator', financialinstitution: 'financial sector',
    hospitalitybusiness: 'hospitality business', constructioncompany: 'construction company',
    socialmediainfluencer: 'social media influencer', travelplatform: 'travel platform',
    person: 'interviewee', organization: 'organization',
  };
  function stripMachineIds(text) {
    if (!text) return text;
    let s = String(text);
    // Drop "(type_..._N)" parenthetical citations entirely
    s = s.replace(
      /\s*[（(]\s*[a-zA-Z]+(?:_(?:local|regional[a-zA-Z]{2,4}))?(?:_\d+){1,3}\s*[)）]/gi,
      ''
    );
    // Replace bare ID tokens with role labels
    s = s.replace(
      /(?<![A-Za-z0-9_])([A-Za-z][a-zA-Z]+)(?:_\d+){1,2}(?:_(?:local|regional[a-zA-Z]{2,4}))?(?:_\d+){1,3}(?![A-Za-z0-9_])/gi,
      (match, prefix) => {
        const low = prefix.toLowerCase();
        for (const [key, label] of Object.entries(_ID_TYPE_MAP)) {
          if (low.startsWith(key)) return `[${label} representative]`;
        }
        return '[interviewee]';
      }
    );
    return s;
  }

  function _buildChatPayload(userText) {
    chatHistory.push({ role: 'user', content: userText });
    const trimmed = chatHistory.slice(-MAX_HISTORY_TURNS);
    const reportMd = stripMachineIds(el._reportMarkdown || '');
    const context = reportMd
      ? `Report title: ${el._reportTitle || 'Loka Analysis'}\n\nReport content (markdown, truncated):\n${reportMd.slice(0, REPORT_CONTEXT_CHAR_BUDGET)}`
      : '';
    const payload = {
      messages: trimmed,
      // Override the backend default system prompt so chat replies stay
      // grounded in the report and never echo any leftover machine IDs.
      // English-only — the previous override was Chinese ("回答用中文")
      // which conflicted with chat.py's locale directive and produced
      // Chinese replies in the otherwise English UI.
      system:
        'You are the Loka analysis assistant. Answer the user\'s questions ' +
        'strictly grounded in the report content provided below.\n\n' +
        'STRICT LANGUAGE RULE: respond ONLY in English. The reader does ' +
        'not read Chinese. If the report content contains Chinese quotes, ' +
        'translate them into English in your answer and present the English ' +
        'version only — do NOT include the original Chinese characters, ' +
        'even parenthetically.\n\n' +
        'Style: concise, factual, cite specific numbers from the report when ' +
        'relevant. If the report does not cover the asked aspect, say so ' +
        'plainly ("the report does not cover that aspect") instead of guessing.\n\n' +
        'Never echo machine identifiers of the form xxx_<digits>_xxx in your ' +
        'response. When referring to a stakeholder, use their role name ' +
        '(e.g. "Government Agency representative", "financial sector ' +
        'interviewee").',
    };
    if (context) payload.context = context;
    return payload;
  }

  // Stream chat replies via SSE so the user sees text appear token-by-token
  // rather than waiting 5-15s for the whole answer to materialize. Uses
  // fetch + ReadableStream because EventSource is GET-only (we need POST
  // to send the message history + report context).
  //
  // bubbleEl receives progressive markdown re-renders as deltas arrive.
  // We accumulate the raw text and re-render the full bubble each tick —
  // simpler than incremental DOM ops, fast enough for chat-pace text.
  async function streamBackendChat(userText, bubbleEl) {
    const payload = _buildChatPayload(userText);
    // Lazy-import to keep this screen module's load order sane
    const { authFetch } = await import('../lib/api.js');
    const res = await authFetch('/api/chat/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(`chat ${res.status}`);
    if (!res.body) throw new Error('chat: no response body to stream');

    const reader = res.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';
    let acc = '';
    let rafScheduled = false;

    const flush = () => {
      rafScheduled = false;
      bubbleEl.innerHTML = renderMarkdown(acc);
      // Auto-scroll only if user is already near the bottom — don't
      // yank them away if they scrolled up to read earlier content.
      const nearBottom = chatBody.scrollHeight - chatBody.scrollTop - chatBody.clientHeight < 120;
      if (nearBottom) chatBody.scrollTop = chatBody.scrollHeight;
    };
    const scheduleFlush = () => {
      if (rafScheduled) return;
      rafScheduled = true;
      requestAnimationFrame(flush);
    };

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      // SSE events are separated by blank lines (\n\n). Iterate event-by-event.
      let sep;
      while ((sep = buffer.indexOf('\n\n')) >= 0) {
        const event = buffer.slice(0, sep);
        buffer = buffer.slice(sep + 2);
        // Each event has `data: <json>` — possibly with multi-line data,
        // but our backend writes single-line.
        const dataLine = event.split('\n').find(l => l.startsWith('data: '));
        if (!dataLine) continue;
        let obj;
        try {
          obj = JSON.parse(dataLine.slice(6));
        } catch {
          continue;  // malformed event, skip
        }
        if (obj.error) throw new Error(obj.error);
        if (obj.delta) {
          acc += obj.delta;
          scheduleFlush();
        }
        if (obj.done) {
          // Final flush, even if rAF hasn't fired
          flush();
          chatHistory.push({ role: 'assistant', content: acc });
          return acc;
        }
      }
    }
    // Stream ended without explicit done event (e.g. server crashed mid-stream).
    flush();
    chatHistory.push({ role: 'assistant', content: acc });
    return acc;
  }

  const suggestEl = el.querySelector('#report-chat-suggest');

  async function ask(q) {
    pushMsg(q, 'user');
    if (suggestEl) suggestEl.style.display = 'none';
    chatInput.disabled = true;
    if (sendBtn) sendBtn.disabled = true;

    // Route through the real LLM whenever we have report text to ground on —
    // this is true for both backend projects (_projectId set) AND demo
    // walkthroughs (_loadDemoReport sets _reportMarkdown from the themed
    // case, no _projectId). /api/chat is stateless + unauthenticated, taking
    // only messages + context, so a demo report answers from its own real
    // content instead of the old "open one from your Workbench" dead-end.
    const haveReportContext = !!el._reportMarkdown;

    if (haveReportContext) {
      // Streaming path: create an empty bot bubble, then have the SSE
      // reader fill it incrementally.
      const botMsg = pushMsg('', 'bot');
      const bubbleEl = botMsg.querySelector('.report-chat__bubble');
      // Animated thinking indicator while we wait for the first delta.
      // Three staggered bouncing dots (`.report-chat__dot` + chatDotPulse
      // keyframes already live in style.css). The "正在分析报告…" label
      // tells the user we're not just idling on a network roundtrip but
      // also reasoning over the report context.
      bubbleEl.innerHTML = `
        <div style="display:flex;align-items:center;gap:10px;color:#94a3b8;font-size:0.88rem;">
          <span style="display:inline-flex;gap:4px;">
            <span class="report-chat__dot"></span>
            <span class="report-chat__dot"></span>
            <span class="report-chat__dot"></span>
          </span>
          <span class="ai-thinking-label" style="font-style:italic;">Reading the report…</span>
        </div>
      `;
      // Cycle the label so the user sees something change while LLM warms
      // up — beats a static string when first-token-latency is 2-5s.
      const labelEl = bubbleEl.querySelector('.ai-thinking-label');
      const labels = [
        'Reading the report…',
        'Searching relevant sections…',
        'Drafting an answer…',
      ];
      let lblIdx = 0;
      const labelTimer = setInterval(() => {
        lblIdx = (lblIdx + 1) % labels.length;
        if (labelEl && labelEl.isConnected) labelEl.textContent = labels[lblIdx];
      }, 1400);

      try {
        await streamBackendChat(q, bubbleEl);
      } catch (err) {
        console.warn('streaming chat failed:', err);
        bubbleEl.innerHTML = renderMarkdown(
          `Sorry, the model call failed: ${err.message}`
        );
      } finally {
        clearInterval(labelTimer);
        chatInput.disabled = false;
        if (sendBtn) sendBtn.disabled = false;
        chatInput.focus();
      }
      return;
    }

    // No-report-loaded path: don't pretend we can answer with the
    // hardcoded Taylor Swift CHAT_HEURISTICS table — that would
    // contradict the giant "No report selected" empty state on the
    // left. Instead return a single, polite redirect message that
    // points the user at the Workbench. Short fake delay (180ms) so
    // the typing indicator is briefly visible and the response
    // doesn't feel like a no-op.
    const typingEl = pushTyping();
    try {
      await new Promise(r => setTimeout(r, 180));
      typingEl.remove();
      pushMsg(
        "I haven't read any report yet — open one from your **Workbench** " +
        "and I'll answer questions grounded in its content (findings, " +
        "risks, scenarios, methodology, etc.).",
        'bot'
      );
    } catch (err) {
      console.warn('local chat redirect failed:', err);
      typingEl.remove();
      pushMsg(`Sorry, something went wrong: ${err.message}`, 'bot');
    } finally {
      chatInput.disabled = false;
      if (sendBtn) sendBtn.disabled = false;
      chatInput.focus();
    }
  }

  chatForm.addEventListener('submit', e => {
    e.preventDefault();
    const v = chatInput.value.trim();
    if (!v) return;
    chatInput.value = '';
    ask(v);
  });
  el.querySelectorAll('.report-chat__sug').forEach(btn => {
    btn.addEventListener('click', () => ask(btn.textContent));
  });

  // ── Real backend hook ────────────────────────────────────────────
  // When a workflow run completes, main.js calls this with the project_id.
  // We fetch the project's data bundle through adaptReportForFrontend()
  // so we get the consulting-template structure (pre-rendered HTML body
  // per section + references + risks) instead of re-parsing markdown.
  el._loadProject = async (projectId) => {
    if (!projectId) return;
    try {
      const data = await fetchProjectData(projectId);
      const adapted = adaptReportForFrontend(data);
      console.log('[report] loaded project', projectId, '— sections:',
        (adapted.sections || []).length, 'abstract len:',
        (adapted.abstract || '').length);

      const docEl = el.querySelector('.report-doc') || el.querySelector('.flow-doc');
      if (!docEl) return;

      // Inline styles bypass any inherited rules from the static template
      // (which assumed flat <p class="report-section__lead"> children).
      // Backend already pre-renders body to HTML (<p>, <table>, <ul>, <strong>, ...).
      // CRITICAL: opacity:1 + transform:none override the global
      // .report-section { opacity:0; transform:translateY(8px) } animation
      // base — that rule expects an IntersectionObserver / animation script
      // to add a .visible class to fade sections in. Our dynamically
      // inserted sections never get that class and would stay invisible.
      const SECTION_STYLE = 'padding:32px 48px;border-top:1px solid #e2e8f0;opacity:1;transform:none;';
      const H2_STYLE = "font-family:'Source Serif 4',serif;font-size:24px;margin:0 0 18px;color:#0f172a;font-weight:600;";
      const BODY_STYLE = "font-family:'Source Serif 4',serif;font-size:15px;line-height:1.75;color:#1e293b;";
      const NUM_STYLE = "font-family:'JetBrains Mono',monospace;font-size:13px;color:#c2a15a;margin-right:12px;letter-spacing:0.04em;";

      const sectionsHtml = (adapted.sections || []).map(s => `
        <section class="report-section" style="${SECTION_STYLE}">
          <h2 class="report-section__h" style="${H2_STYLE}">${s.num ? `<span class="report-section__num" style="${NUM_STYLE}">${/^\d$/.test(s.num) ? '0' + s.num : s.num}</span>` : ''}${s.title || ''}</h2>
          <div class="report-section__body" style="${BODY_STYLE}">${s.body || ''}</div>
        </section>
      `).join('');

      // Inline-only markdown renderer for short list items: bold (**x**)
      // and italic (*x*). Keeps the risk strings readable when the LLM
      // emits "**T+1日**: 封装环节情绪波动..." instead of just text.
      // Escapes HTML first so user content can't inject tags.
      const _esc = (s) => String(s)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;');
      const _inlineMd = (s) => _esc(s)
        .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
        .replace(/(^|[^*])\*([^*\n]+?)\*(?!\*)/g, '$1<em>$2</em>');

      const risksHtml = (adapted.risks && adapted.risks.length) ? `
        <section class="report-section" style="${SECTION_STYLE}">
          <h2 class="report-section__h" style="${H2_STYLE}">Risk Register</h2>
          <ul style="${BODY_STYLE}padding-left:24px;">
            ${adapted.risks.map(r => {
              const txt = typeof r === 'string' ? r : (r.body || r.title || JSON.stringify(r));
              return `<li style="margin:8px 0;">${_inlineMd(txt)}</li>`;
            }).join('')}
          </ul>
        </section>
      ` : '';

      // Filter out reference entries that ended up as empty placeholders
      // ("Captured from MiroFish backend on " with no date / "Simulation
      // ID:" with no value) — backend leaves the field blank when the
      // metadata key is absent, which renders as a dangling label.
      const _refHasValue = (r) => {
        const txt = typeof r === 'string' ? r : (r.text || r.title || '');
        const tail = txt.split(':').slice(1).join(':').trim();
        const tailWords = txt.split(/\s+/).filter(Boolean);
        // Heuristic: if the entry ends with a colon or with " on" / " ID"
        // (no value after), drop it. Otherwise keep.
        if (!txt.trim()) return false;
        if (txt.trim().endsWith(':')) return false;
        if (/\s(on|ID|=)\s*$/.test(txt)) return false;
        // "Foo: " with empty tail
        if (txt.includes(':') && !tail) return false;
        return true;
      };
      const filteredRefs = (adapted.references || []).filter(_refHasValue);
      // A lone "Project ID: …" / "Simulation ID: …" is report METADATA, not a
      // real external reference — it already appears in the header + Cite string.
      // If nothing but metadata survives the filter, the References section is an
      // empty shell (a formal heading over a single ID line), which reads as
      // "this report has no sources" and undercuts the real inline citations in
      // the prose. Drop the whole section in that case.
      const _isMetaRef = (r) => {
        const txt = typeof r === 'string' ? r : (r.text || r.title || '');
        return /^\s*(project|simulation|run|scenario)\s*id\s*:/i.test(txt);
      };
      const realRefs = filteredRefs.filter((r) => !_isMetaRef(r));
      const refsHtml = realRefs.length ? `
        <section class="report-section" style="${SECTION_STYLE}">
          <h2 class="report-section__h" style="${H2_STYLE}">References</h2>
          <ol style="${BODY_STYLE}padding-left:24px;">
            ${realRefs.map(r => {
              const txt = typeof r === 'string' ? r : (r.text || r.title || JSON.stringify(r));
              return `<li style="margin:6px 0;">${_inlineMd(txt)}</li>`;
            }).join('')}
          </ol>
        </section>
      ` : '';

      // ── Decision core positions ─────────────────────────────────────
      // Deterministic section built from the action log joined to profile
      // departments (analytics.department_positions), NOT from LLM prose — so
      // the "which unit pushed which way, backed by how many actions" table is
      // grounded in real simulation behaviour. Rendered only when the run had
      // department signal (org-angle topics); person-level runs skip it.
      const _deptPos = (data.analytics || {}).department_positions || {};
      const _deptRows = Array.isArray(_deptPos.rows) ? _deptPos.rows : [];
      const _STANCE_COLOR = {
        Supportive: '#0F7B6C', Opposed: '#dc2626', Mixed: '#c2a15a', Neutral: '#64748b',
      };
      const coreDeptsHtml = (_deptPos.has_data && _deptRows.length) ? `
        <section class="report-section" style="${SECTION_STYLE}">
          <h2 class="report-section__h" style="${H2_STYLE}">Decision Core Positions</h2>
          <div class="report-section__body" style="${BODY_STYLE}">
            <p style="margin:0 0 16px;">Where each decision-core unit landed once its staff and the wider world had interacted for the full run — stance inferred from the tone of that unit's actions, and the count of actions backing it.</p>
            <table class="report-data-table" style="width:100%;border-collapse:collapse;font-family:'Inter Tight',sans-serif;font-size:14px;margin:0 0 22px;">
              <thead>
                <tr style="border-bottom:2px solid #e2e8f0;text-align:left;">
                  <th style="padding:8px 10px;">Department</th>
                  <th style="padding:8px 10px;">Stance</th>
                  <th style="padding:8px 10px;text-align:right;">Supportive</th>
                  <th style="padding:8px 10px;text-align:right;">Opposed</th>
                  <th style="padding:8px 10px;text-align:right;">Actions</th>
                </tr>
              </thead>
              <tbody>
                ${_deptRows.map(r => `
                  <tr style="border-bottom:1px solid #eef2f7;">
                    <td style="padding:8px 10px;font-weight:600;">${_esc(r.department)}</td>
                    <td style="padding:8px 10px;"><span style="color:${_STANCE_COLOR[r.stance] || '#64748b'};font-weight:600;">${_esc(r.stance)}</span></td>
                    <td style="padding:8px 10px;text-align:right;font-family:'JetBrains Mono',monospace;">${r.pos}</td>
                    <td style="padding:8px 10px;text-align:right;font-family:'JetBrains Mono',monospace;">${r.neg}</td>
                    <td style="padding:8px 10px;text-align:right;font-family:'JetBrains Mono',monospace;">${r.total_actions}</td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
            <div class="inline-chart" data-chart="deptsentiment"></div>
          </div>
        </section>
      ` : '';

      // ── KPI band + BLUF (bottom-line-up-front) ──────────────────────
      // Surface the simulation's scale + the headline call before any prose,
      // consulting-report style. Each KPI renders only when its datum exists,
      // so lite runs degrade cleanly.
      const _an = data.analytics || {};
      const _sTl = (_an.sentiment && _an.sentiment.timeline) || [];
      const _kpis = [];
      const _agents = data.profileCount || (data.agents && data.agents.total) || 0;
      if (_agents) _kpis.push({ v: Number(_agents).toLocaleString(), k: 'Agents simulated' });
      if (_sTl.length) _kpis.push({ v: String(_sTl.length), k: 'Interaction rounds' });
      if (Array.isArray(_an.actionmix) && _an.actionmix.length) {
        const _tot = _an.actionmix.reduce((a, b) => a + (Number(b.value) || 0), 0);
        if (_tot) _kpis.push({ v: _tot.toLocaleString(), k: 'Agent actions' });
      }
      const _lastS = _sTl.length ? _sTl[_sTl.length - 1] : null;
      if (_lastS && _lastS.score != null) {
        _kpis.push({ v: `${Math.round(_lastS.score)}<span style="font-size:0.5em;color:#94a3b8;">/100</span>`, k: 'Crowd sentiment' });
      }
      const _shownKpis = _kpis.slice(0, 4);
      const kpiBandHtml = _shownKpis.length ? `
        <div class="report-doc__kpis" style="display:flex;flex-wrap:wrap;gap:0;border:1px solid #e2e8f0;border-radius:10px;margin-top:26px;overflow:hidden;">
          ${_shownKpis.map((s, i) => `
            <div style="flex:1 1 140px;min-width:130px;padding:18px 22px;${i < _shownKpis.length - 1 ? 'border-right:1px solid #e2e8f0;' : ''}">
              <div style="font-family:'Source Serif 4',serif;font-size:30px;line-height:1.05;color:#0f172a;font-weight:600;">${s.v}</div>
              <div style="font-family:'Inter Tight',sans-serif;font-size:12px;color:#64748b;margin-top:6px;letter-spacing:0.02em;">${s.k}</div>
            </div>`).join('')}
        </div>` : '';
      const blufHtml = adapted.abstract ? `
        <div class="report-doc__bluf" style="margin-top:24px;padding:16px 20px;border-left:4px solid #c2a15a;border-radius:0 10px 10px 0;background:#faf8f2;">
          <span style="display:block;font-family:'JetBrains Mono',monospace;font-size:11px;letter-spacing:0.08em;text-transform:uppercase;color:#a9853f;margin-bottom:8px;">Bottom line</span>
          <div style="${BODY_STYLE}font-style:normal;color:#1e293b;">${adapted.abstract}</div>
        </div>` : '';

      // ── P2: Executive Timeline Summary + Top-5 High-Conflict Verbatim Quotes ──
      // Scannable 10-second briefing at the top of Economic/social reports with
      // 1-click plain-text copy for external sharing (X / Slack / executive memo).
      const _execCard = adapted.executiveSummaryCard || null;
      const _execMilestones = (_execCard && Array.isArray(_execCard.milestones)) ? _execCard.milestones : [];
      const _execQuotes = (_execCard && Array.isArray(_execCard.conflict_quotes)) ? _execCard.conflict_quotes : [];
      const _trimPill = (str, maxLen = 28) => {
        const s = String(str || '').replace(/\s*\([^)]*\)\s*/g, ' ').replace(/\s+/g, ' ').trim();
        if (s.length <= maxLen) return s;
        const cut = s.slice(0, maxLen);
        const sp = cut.lastIndexOf(' ');
        return (sp >= 12 ? cut.slice(0, sp) : cut).trim() + '…';
      };
      const _stanceBadge = (stance) => {
        const s = String(stance || '');
        if (/pushback|risk/i.test(s)) return 'background:rgba(220,38,38,0.08);color:#b91c1c;border:1px solid rgba(220,38,38,0.22);';
        if (/pro-action|bull/i.test(s)) return 'background:rgba(15,123,108,0.09);color:#0f7b6c;border:1px solid rgba(15,123,108,0.22);';
        return 'background:rgba(194,161,90,0.12);color:#926c24;border:1px solid rgba(194,161,90,0.28);';
      };
      const execTimelineHtml = (_execMilestones.length || _execQuotes.length) ? `
        <section class="report-exec-timeline" id="report-exec-timeline" style="margin:0 48px 28px;padding:24px 26px;border:1px solid #e2e8f0;border-radius:12px;background:#fcfbf8;">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:16px;">
            <div>
              <div style="font-family:'JetBrains Mono',monospace;font-size:11px;letter-spacing:0.08em;text-transform:uppercase;color:#a9853f;">Executive Timeline Summary · ${_esc(_execCard.time_horizon || '')}</div>
              <div style="font-family:'Source Serif 4',serif;font-size:19px;font-weight:600;color:#0f172a;margin-top:2px;">Causal Milestones &amp; Sharpest Stakeholder Clashes</div>
            </div>
            <button type="button" class="report-doc__action-btn" id="btn-copy-exec-timeline" title="Copy plain-text Executive Timeline Summary">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <rect x="9" y="9" width="13" height="13" rx="2" ry="2"/>
                <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>
              </svg>
              <span>Copy Summary</span>
            </button>
          </div>
          ${_execMilestones.length ? `
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin-bottom:${_execQuotes.length ? '22px' : '0'};">
              ${_execMilestones.map((m, idx) => `
                <div style="padding:14px 15px;border:1px solid #e5e7eb;border-radius:9px;background:#ffffff;display:flex;flex-direction:column;gap:6px;">
                  <div style="display:flex;align-items:center;gap:6px;">
                    <span style="display:inline-flex;align-items:center;justify-content:center;width:20px;height:20px;border-radius:50%;background:#0f172a;color:#ffffff;font-family:'JetBrains Mono',monospace;font-size:10px;font-weight:600;flex-shrink:0;">${idx + 1}</span>
                    <span style="font-family:'JetBrains Mono',monospace;font-size:11px;font-weight:600;color:#475569;">${_esc(m.period)}</span>
                  </div>
                  <div style="font-family:'Inter Tight',sans-serif;font-size:13.5px;font-weight:600;color:#0f172a;line-height:1.35;">${_esc(m.headline)}</div>
                  ${m.detail ? `<div style="font-family:'Source Serif 4',serif;font-size:12.5px;color:#475569;line-height:1.45;">${_esc(m.detail)}</div>` : ''}
                  ${Array.isArray(m.metrics) && m.metrics.length ? `
                    <div style="display:flex;flex-wrap:wrap;gap:5px;margin-top:4px;">
                      ${m.metrics.slice(0, 2).map(mt => `
                        <span title="${_esc(mt.label)}" style="font-family:'JetBrains Mono',monospace;font-size:10.5px;padding:2px 7px;border-radius:999px;background:${mt.direction === 'down' ? 'rgba(220,38,38,0.08);color:#b91c1c' : mt.direction === 'up' ? 'rgba(15,123,108,0.09);color:#0f7b6c' : '#f1f5f9;color:#475569'};">${_esc(_trimPill(mt.label))}: ${_esc(mt.delta)}</span>
                      `).join('')}
                    </div>
                  ` : ''}
                </div>
              `).join('')}
            </div>
          ` : ''}
          ${_execQuotes.length ? `
            <div style="border-top:1px solid #e5e7eb;padding-top:16px;">
              <div style="font-family:'JetBrains Mono',monospace;font-size:11px;letter-spacing:0.06em;text-transform:uppercase;color:#64748b;margin-bottom:10px;">Top ${_execQuotes.length} High-Conflict Verbatim Agent Quotes</div>
              <div style="display:flex;flex-direction:column;gap:10px;">
                ${_execQuotes.map(q => `
                  <blockquote style="margin:0;padding:12px 15px;border-left:3px solid #fb7c4d;background:#ffffff;border-radius:0 8px 8px 0;border-top:1px solid #f1f5f9;border-right:1px solid #f1f5f9;border-bottom:1px solid #f1f5f9;">
                    <div style="font-family:'Source Serif 4',serif;font-size:13.5px;line-height:1.55;color:#1e293b;font-style:italic;">“${_esc(q.quote)}”</div>
                    <div style="display:flex;align-items:center;flex-wrap:wrap;gap:8px;margin-top:7px;font-family:'Inter Tight',sans-serif;font-size:11.5px;color:#64748b;">
                      <strong style="color:#0f172a;font-weight:600;">${_esc(q.agent_name)}</strong>
                      ${q.role && !String(q.agent_name || '').includes(q.role) ? `<span>· ${_esc(q.role)}</span>` : ''}
                      <span style="font-family:'JetBrains Mono',monospace;font-size:10.5px;color:#475569;">${_esc(q.period_label)}</span>
                      <span style="font-family:'JetBrains Mono',monospace;font-size:10px;padding:1px 7px;border-radius:999px;${_stanceBadge(q.stance)}">${_esc(q.stance)}</span>
                    </div>
                  </blockquote>
                `).join('')}
              </div>
            </div>
          ` : ''}
        </section>` : '';

      docEl.innerHTML = `
        <header class="report-doc__head" style="padding:48px 48px 32px;">
          <div class="report-doc__top">
            <div class="report-doc__meta">
              <span class="report-doc__class">${adapted.classification || 'CONFIDENTIAL'} · LIVE</span>
              <span class="report-doc__sep" style="margin:0 8px;">·</span>
              <span>${adapted.date || ''}</span>
              <span class="report-doc__sep" style="margin:0 8px;">·</span>
              <span>Project ${projectId}</span>
            </div>
            <div class="report-doc__actions" id="report-doc-actions">
              <button type="button" class="report-doc__action-btn report-doc__action-btn--primary"
                      id="btn-download-pdf-inline" title="Save the report as a PDF">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
                     stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
                  <polyline points="7 10 12 15 17 10"/>
                  <line x1="12" y1="15" x2="12" y2="3"/>
                </svg>
                <span>Download PDF</span>
              </button>
              <button type="button" class="report-doc__action-btn"
                      id="btn-share-inline" title="Get a read-only share link">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
                     stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <circle cx="18" cy="5" r="3"/>
                  <circle cx="6" cy="12" r="3"/>
                  <circle cx="18" cy="19" r="3"/>
                  <line x1="8.59" y1="13.51" x2="15.42" y2="17.49"/>
                  <line x1="15.41" y1="6.51" x2="8.59" y2="10.49"/>
                </svg>
                <span>Share</span>
              </button>
              <button type="button" class="report-doc__action-btn"
                      id="btn-cite-inline" title="Copy a citation string">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
                     stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M7 7h4v4H7zM13 7h4v4h-4z"/>
                  <path d="M7 13c0 2 0 4-2 4M13 13c0 2 0 4-2 4"/>
                </svg>
                <span>Cite</span>
              </button>
              <button type="button" class="report-doc__action-btn"
                      id="btn-restart-inline" title="Start a new analysis">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
                     stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <polyline points="23 4 23 10 17 10"/>
                  <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/>
                </svg>
                <span>New scenario</span>
              </button>
            </div>
          </div>
          <h1 class="report-doc__title" style="font-family:'Source Serif 4',serif;font-size:34px;line-height:1.25;margin:0 0 16px;color:#0f172a;">${adapted.title || 'Loka Analysis Report'}</h1>
          ${adapted.subtitle ? `<p class="report-doc__byline" style="font-family:'Source Serif 4',serif;font-size:18px;color:#475569;margin:0 0 20px;font-style:italic;"><span>${adapted.subtitle}</span></p>` : ''}
          ${blufHtml}
          ${kpiBandHtml}
        </header>
        ${execTimelineHtml}
        ${sectionsHtml}
        ${coreDeptsHtml}
        ${risksHtml}
        ${refsHtml}
        <footer class="report-doc__foot" style="padding:32px 48px;border-top:1px solid #e2e8f0;font-family:'JetBrains Mono',monospace;font-size:11px;color:#94a3b8;">
          <div>Generated by ${adapted.model || 'Loka'} · Project ${projectId}</div>
        </footer>
      `;

      // The inline action buttons just got rendered fresh — re-wire
      // them. Each one calls the same handler the old sidebar buttons
      // used. Idempotent (called every _loadProject), so safe to rerun.
      _wireDocActions();

      // Wire 1-click copy on the P2 Executive Timeline Summary card
      const copyTimelineBtn = docEl.querySelector('#btn-copy-exec-timeline');
      if (copyTimelineBtn && _execCard && _execCard.copy_text) {
        copyTimelineBtn.addEventListener('click', async () => {
          const span = copyTimelineBtn.querySelector('span');
          const prev = span ? span.textContent : 'Copy Summary';
          try {
            await navigator.clipboard.writeText(_execCard.copy_text);
            copyTimelineBtn.classList.add('report-doc__action-btn--copied');
            if (span) span.textContent = 'Copied ✓';
            setTimeout(() => {
              copyTimelineBtn.classList.remove('report-doc__action-btn--copied');
              if (span) span.textContent = prev;
            }, 1800);
          } catch (_) {
            if (span) span.textContent = 'Copy failed';
            setTimeout(() => { if (span) span.textContent = prev; }, 1400);
          }
        });
      }

      // Stash the markdown for the chat panel's RAG context
      el._reportMarkdown = data.report_markdown || data.report?.markdown_content || '';
      el._reportTitle = adapted.title || '';
      el._projectId = projectId;

      // Rebuild TOC from the real sections so the sidebar links match
      const tocList = el.querySelector('#report-toc-list');
      if (tocList && adapted.sections && adapted.sections.length) {
        tocList.innerHTML = adapted.sections.map((s, i) => {
          const id = `rs-real-${i}`;
          // Tag the section element with the matching id for scroll-spy
          const secs = docEl.querySelectorAll('.report-section');
          if (secs[i]) secs[i].id = id;
          return `<li><a href="#${id}">${s.num ? s.num + '. ' : ''}${s.title || ''}</a></li>`;
        }).join('');
      }

      // ── Hydrate inline-chart placeholders ─────────────────────────────
      // Backend emits `<div class="inline-chart" data-chart="gdp"></div>`
      // for each [[chart:xxx]] token. Without a canvas inside, the CSS
      // gives it a faint border/background — looks like an empty box.
      // Inject a canvas + caption and render via inline-charts.js using
      // the analytics payload that came alongside the report.
      const analytics = data.analytics || {};
      const chartHosts = docEl.querySelectorAll('.inline-chart[data-chart]');
      chartHosts.forEach(host => {
        const chartId = host.getAttribute('data-chart');
        if (!chartId) return;
        // Skip chart hosts whose data is empty. The LLM occasionally
        // emits [[chart:heatmap]] for single-city scenarios where the
        // backend's chart_aggregator produced no heatmap cells. Without
        // this guard, the user saw an awkward grey box with "No data"
        // text in the middle of an otherwise complete section. Hiding
        // the whole `.inline-chart` element makes the report read
        // cleanly — the LLM's mistake is invisible to the reader. We
        // also remove any sibling italic caption that immediately
        // follows the chart placeholder, since those captions only make
        // sense when the chart is actually there.
        if (!hasChartData(chartId, analytics)) {
          host.style.display = 'none';
          const next = host.nextElementSibling;
          if (next && next.tagName === 'P'
              && (next.textContent || '').trim().startsWith('*')) {
            next.style.display = 'none';
          }
          return;
        }
        const title = CHART_TITLES[chartId] || chartId.toUpperCase();
        host.innerHTML = `
          <div class="inline-chart__caption">${title}</div>
          <canvas class="inline-chart__canvas"></canvas>
        `;
        const canvas = host.querySelector('canvas');
        // Defer one frame so the canvas has its CSS-driven size before
        // setupDpr reads clientWidth/clientHeight.
        requestAnimationFrame(() => {
          try {
            renderInlineChart(chartId, canvas, analytics);
          } catch (e) {
            console.warn('renderInlineChart failed for', chartId, e);
          }
        });
      });

      // ── Hydrate structured EXHIBIT placeholders (Phase 2) ─────────────
      // Backend emits `<div class="inline-exhibit" data-exhibit='<json>'>` for
      // richer report-number charts (comparison / scenario_range / grouped_bars
      // / waterfall / timeseries). Rendered via inline-charts.renderExhibit in
      // the same MGI-blue style. Bad/empty spec → hide the placeholder.
      docEl.querySelectorAll('.inline-exhibit[data-exhibit]').forEach((host) => {
        let spec = null;
        try { spec = JSON.parse(host.getAttribute('data-exhibit')); } catch (e) { spec = null; }
        if (!spec || !spec.type) { host.style.display = 'none'; return; }
        const cap = spec.title ? `<div class="inline-chart__caption">${spec.title}</div>` : '';
        const sub = spec.subtitle ? `<div class="inline-chart__sub">${spec.subtitle}</div>` : '';
        host.innerHTML = cap + sub;
        requestAnimationFrame(() => {
          try { renderExhibit(host, spec); }
          catch (e) { console.warn('renderExhibit failed', e); }
        });
      });

      // ── Force readable table colors ─────────────────────────────────
      // Style.css line 2994 sets `.report-data-table td { color: var(--text-secondary) }`
      // which is the muted gray. Override per-cell to primary text so the
      // numbers in our reports are actually legible.
      docEl.querySelectorAll('.report-data-table td').forEach(td => {
        td.style.color = '#1e293b';
      });
      docEl.querySelectorAll('.report-data-table th').forEach(th => {
        th.style.color = '#0f172a';
      });

      // Evidence layer: highlight citations, per-section bars, summary section.
      _applyEvidence(docEl);
    } catch (err) {
      console.warn('report._loadProject failed:', err);
      // Fetch failed — don't leave the loading spinner spinning forever. Fall
      // back to the empty state so the user has a way out (Workbench / new run).
      if (el._showEmpty) el._showEmpty();
    }
  };

  // Themed demo renderer — drives the report from a per-use-case dataset
  // (src/data/use_case_demos.js) instead of the hardcoded Taylor sections or
  // a backend project. Same DOM/styles as the backend render so it looks
  // identical. Called by main.js when a use-case demo is active.
  el._loadDemoReport = (rd) => {
    if (!rd) return;
    const docEl = el.querySelector('.report-doc') || el.querySelector('.flow-doc');
    if (!docEl) return;

    const SECTION_STYLE = 'padding:32px 48px;border-top:1px solid #e2e8f0;opacity:1;transform:none;';
    const H2_STYLE = "font-family:'Source Serif 4',serif;font-size:24px;margin:0 0 18px;color:#0f172a;font-weight:600;";
    const BODY_STYLE = "font-family:'Source Serif 4',serif;font-size:15px;line-height:1.75;color:#1e293b;";
    const NUM_STYLE = "font-family:'JetBrains Mono',monospace;font-size:13px;color:#c2a15a;margin-right:12px;letter-spacing:0.04em;";

    const sectionsHtml = (rd.sections || []).map(s => `
      <section class="report-section" style="${SECTION_STYLE}">
        <h2 class="report-section__h" style="${H2_STYLE}">${s.num ? `<span class="report-section__num" style="${NUM_STYLE}">${/^\d$/.test(s.num) ? '0' + s.num : s.num}</span>` : ''}${s.title || ''}</h2>
        <div class="report-section__body" style="${BODY_STYLE}">${s.body || ''}</div>
      </section>
    `).join('');

    const heroHtml = (rd.hero && rd.hero.length) ? `
      <div class="report-doc__hero" style="display:grid;grid-template-columns:repeat(3,1fr);gap:0;border:1px solid #e2e8f0;border-radius:8px;margin-top:28px;overflow:hidden;">
        ${rd.hero.map((h, i) => `
          <div style="padding:22px 24px;${i < rd.hero.length - 1 ? 'border-right:1px solid #e2e8f0;' : ''}">
            <div style="font-family:'Source Serif 4',serif;font-size:30px;line-height:1.05;color:#0f172a;">${h.num}</div>
            <div style="font-family:'Inter Tight',sans-serif;font-size:13px;color:#334155;line-height:1.45;margin-top:8px;">${h.label}</div>
          </div>
        `).join('')}
      </div>
    ` : '';

    docEl.innerHTML = `
      <header class="report-doc__head" style="padding:48px 48px 32px;">
        <div class="report-doc__top">
          <div class="report-doc__meta">
            <span class="report-doc__class">${rd.classification || 'CONFIDENTIAL'} · DEMO</span>
            <span class="report-doc__sep" style="margin:0 8px;">·</span>
            <span>${rd.date || ''}</span>
          </div>
          <div class="report-doc__actions" id="report-doc-actions">
            <button type="button" class="report-doc__action-btn report-doc__action-btn--primary" id="btn-download-pdf-inline" title="Save as PDF">Download PDF</button>
            <button type="button" class="report-doc__action-btn" id="btn-restart-inline" title="New scenario">New scenario</button>
          </div>
        </div>
        <h1 class="report-doc__title" style="font-family:'Source Serif 4',serif;font-size:34px;line-height:1.25;margin:0 0 16px;color:#0f172a;">${rd.title || 'Loka Analysis Report'}</h1>
        ${rd.subtitle ? `<p class="report-doc__byline" style="font-family:'Source Serif 4',serif;font-size:18px;color:#475569;margin:0 0 20px;font-style:italic;"><span>${rd.subtitle}</span></p>` : ''}
        ${rd.abstract ? `<div class="report-doc__abstract" style="${BODY_STYLE}padding:2px 0 2px 22px;border-left:0;margin-top:24px;font-style:italic;color:#334155;">${rd.abstract}</div>` : ''}
        ${heroHtml}
      </header>
      ${sectionsHtml}
      <footer class="report-doc__foot" style="padding:32px 48px;border-top:1px solid #e2e8f0;font-family:'JetBrains Mono',monospace;font-size:11px;color:#94a3b8;">
        <div>Generated by ${rd.model || 'Loka'} · representative demo scenario</div>
      </footer>
    `;

    _wireDocActions();

    // Chat context: feed the themed report text + per-case Q&A heuristics so
    // the "Ask the model" panel answers about THIS case, not Taylor Swift.
    el._reportMarkdown = (rd.sections || []).map(s => `## ${s.title}\n${(s.body || '').replace(/<[^>]+>/g, ' ')}`).join('\n\n');
    el._reportTitle = rd.title || '';
    el._demoChat = Array.isArray(rd.chat) ? rd.chat : null;

    // Rebuild the TOC sidebar from the themed sections.
    const tocList = el.querySelector('#report-toc-list');
    if (tocList && rd.sections && rd.sections.length) {
      tocList.innerHTML = rd.sections.map((s, i) => {
        const id = `rs-demo-${i}`;
        const secs = docEl.querySelectorAll('.report-section');
        if (secs[i]) secs[i].id = id;
        return `<li><a href="#${id}">${s.num ? s.num + '. ' : ''}${s.title || ''}</a></li>`;
      }).join('');
    }

    // Evidence layer: highlight citations, per-section bars, summary section.
    _applyEvidence(docEl);
  };

  // Whenever the report screen is shown during a use-case demo, render the
  // themed report from the stored demo case — regardless of how/when the
  // user got here (clicking the Report step early, the conductor's timer,
  // a refresh). Without this, reaching the report before the conductor's
  // load fired showed the empty default template ("title + a few lines").
  el._onActivate = () => {
    if (el._projectId) return; // a real backend project is loaded — leave it
    // On a refresh with #report?project=xxx, main.js kicks off _loadProject on
    // the next tick (setTimeout 0). Until that async fetch resolves, the static
    // "No report selected." empty state would flash. If the URL names a project,
    // swap the empty state for a loading placeholder NOW (synchronously) so the
    // user never sees the misleading "no report" copy.
    const hasProjectInUrl = /[?&]project=/.test(window.location.hash || '');
    if (hasProjectInUrl && el._showLoading) { el._showLoading(); return; }
    try {
      const dc = getDemoCase && getDemoCase();
      if (dc && dc.report) {
        el._loadDemoReport({ ...enrichReport(dc), hero: dc.hero });
      }
    } catch (e) { console.warn('report demo activate failed:', e); }
  };

  // Replace the empty state with a quiet loading placeholder while the report
  // is being fetched (prevents the "No report selected." flash on refresh).
  el._showLoading = () => {
    const docEl = el.querySelector('.report-doc') || el.querySelector('.flow-doc');
    if (!docEl) return;
    docEl.innerHTML = `
      <div class="report-doc__loading" style="
           display:flex; flex-direction:column; align-items:center;
           justify-content:center; min-height:60vh; gap:18px;
           font-family:'Inter Tight',system-ui,sans-serif; color:#94a3b8;">
        <div aria-hidden="true" style="
             width:34px; height:34px; border-radius:50%;
             border:3px solid rgba(251,124,77,0.18);
             border-top-color:#fb7c4d; animation:report-spin 0.8s linear infinite;"></div>
        <div style="font-size:14px; letter-spacing:0.01em;">Loading report…</div>
      </div>
      <style>@keyframes report-spin{to{transform:rotate(360deg)}}
        @media (prefers-reduced-motion: reduce){.report-doc__loading div[aria-hidden]{animation:none}}
      </style>`;
  };

  // Snapshot the original empty-state markup so a failed load can restore it
  // (instead of leaving the loading spinner stuck).
  const _emptyStateHTML = (el.querySelector('.report-doc') || {}).innerHTML || '';
  el._showEmpty = () => {
    const docEl = el.querySelector('.report-doc') || el.querySelector('.flow-doc');
    if (docEl && _emptyStateHTML) {
      docEl.innerHTML = _emptyStateHTML;
      if (typeof _wireEmptyState === 'function') { try { _wireEmptyState(); } catch (e) {} }
    }
  };

  // Failure state hook — main.js calls this on loka:show-run-failed
  el._setRunFailed = (errorMsg) => {
    const docEl = el.querySelector('.report-doc') || el.querySelector('.flow-doc');
    if (!docEl) return;
    docEl.innerHTML = `
      <div style="padding: 80px 48px; text-align: center;">
        <div style="display:inline-block; width:64px; height:64px;
                    background:rgba(248,113,113,0.10); border-radius:50%;
                    border:1px solid rgba(248,113,113,0.4); display:flex;
                    align-items:center; justify-content:center; margin: 0 auto 18px;">
          <span style="color:#dc2626; font-size:28px;">⚠</span>
        </div>
        <h2 style="font-family: 'Source Serif 4', serif; font-size: 22px;
                   margin: 0 0 8px;">Run did not complete</h2>
        <p style="color:#64748b; font-size:13px; margin: 0 0 18px;">
          The workflow stopped before producing a report. No mock content
          is shown so you can see the real failure reason.
        </p>
        ${errorMsg ? `
          <pre style="display:inline-block; background:rgba(248,113,113,0.06);
                      border:1px solid rgba(248,113,113,0.18); color:#b91c1c;
                      padding:12px 16px; border-radius:8px; font-size:11px;
                      max-width:560px; text-align:left; white-space:pre-wrap;
                      word-break:break-word; margin: 0 auto;">${
            String(errorMsg).slice(0, 800)
          }</pre>` : ''}
      </div>
    `;
  };

  // Wire the empty-state buttons. main.js already listens for
  // loka:goto-scenario (Plan-screen back-link); we add a sibling
  // loka:goto-dashboard for the Workbench CTA. Using events here
  // keeps this screen module decoupled from main.js's navigation API.
  const _wireEmptyState = () => {
    const goWb = el.querySelector('#btn-empty-go-workbench');
    if (goWb) {
      goWb.addEventListener('click', () => {
        window.dispatchEvent(new CustomEvent('loka:goto-dashboard'));
      });
    }
    const newCta = el.querySelector('#btn-empty-new-scenario');
    if (newCta) {
      newCta.addEventListener('click', () => {
        window.dispatchEvent(new CustomEvent('loka:goto-scenario'));
      });
    }
  };
  _wireEmptyState();

  // ── Doc-action handlers ─────────────────────────────────────────────
  // The inline header buttons (#btn-download-pdf-inline / #btn-cite-inline
  // / #btn-restart-inline) live INSIDE the article body and get
  // re-rendered every time _loadProject runs, so wiring must be
  // idempotent. _wireDocActions is called both at mount time and from
  // _loadProject after the HTML is replaced.
  async function _doDownloadPdf(triggerBtn) {
    // Re-entrancy guard. The button's `disabled` attribute stops user clicks,
    // but NOT programmatic events (dispatchEvent, some AT/extensions, touch+
    // click double-fire), so a second call could start a whole parallel render.
    // A closure flag is the real lock — check it before any async work.
    if (_doDownloadPdf._busy) return;
    _doDownloadPdf._busy = true;
    const doc = el.querySelector('.report-doc');
    if (!doc) { _doDownloadPdf._busy = false; return; }
    // Fast path: the backend pre-generates a real vector PDF at report
    // completion (05d_report.pdf; older projects get it generated once on
    // first download) — instant transfer, selectable text. Any failure
    // (401 in share mode, 503 renderer unavailable, network) falls through
    // to the legacy client-side page-by-page rasterizer below.
    if (el._projectId) {
      const fastLabel = triggerBtn ? (triggerBtn.querySelector('span') || triggerBtn) : null;
      const fastPrev = fastLabel ? fastLabel.textContent : null;
      try {
        if (triggerBtn) triggerBtn.disabled = true;
        if (fastLabel) fastLabel.textContent = 'Preparing…';
        const { authFetch } = await import('../lib/api.js');
        const res = await authFetch(`/api/project/${encodeURIComponent(el._projectId)}/report.pdf`);
        if (res.ok) {
          const blob = await res.blob();
          const url = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = ((el._reportTitle || 'Loka Report')
            .replace(/[\\/:*?"<>|]+/g, '').slice(0, 80) || 'Loka Report') + '.pdf';
          document.body.appendChild(a);
          a.click();
          a.remove();
          setTimeout(() => URL.revokeObjectURL(url), 4000);
          if (fastLabel) {
            fastLabel.textContent = 'Downloaded';
            setTimeout(() => { fastLabel.textContent = fastPrev || 'Download PDF'; }, 1400);
          }
          if (triggerBtn) triggerBtn.disabled = false;
          _doDownloadPdf._busy = false;
          return;
        }
      } catch (_) { /* fall through to the client-side renderer */ }
      if (fastLabel && fastPrev) fastLabel.textContent = fastPrev;
      if (triggerBtn) triggerBtn.disabled = false;
    }
    // Lock the button + show a brief "generating" state so users
    // understand multi-page rendering takes a moment. Buttons with an
    // icon + <span> label only swap the span so the icon stays put.
    const labelEl = triggerBtn ? (triggerBtn.querySelector('span') || triggerBtn) : null;
    const prevLabel = labelEl ? labelEl.textContent : null;
    if (triggerBtn) {
      triggerBtn.disabled = true;
      triggerBtn.dataset.busy = '1';
      if (labelEl) labelEl.textContent = 'Generating PDF…';
    }
    // Hidden clone so we can strip on-screen-only chrome without
    // disturbing the live document the user is reading.
    const clone = doc.cloneNode(true);
    clone.querySelectorAll('details.report-appendix').forEach(appendix => { appendix.open = true; });
    clone.querySelectorAll(
      '.report-doc__actions, .report-doc__empty, .report-fab-stack'
    ).forEach(n => n.remove());
    // Drop cross-origin source favicons (Google/gstatic). They can't load
    // under CORS during capture, so they only taint the canvas, slow the
    // render, and spam the console with errors — the on-screen report keeps
    // them, this only affects the print clone.
    clone.querySelectorAll('img').forEach((img) => {
      const src = img.getAttribute('src') || '';
      if (/google\.com\/s2\/favicons|gstatic\.com\/faviconV2/.test(src)) img.remove();
    });
    // Drop inline charts from the PDF. They render onto a <canvas> at runtime;
    // cloneNode copies the element but NOT its drawn bitmap, so the clone's
    // charts are always blank — leaving an empty titled box. Remove the whole
    // .inline-chart plus any trailing italic caption (a <p> starting with "*")
    // that only makes sense next to a visible chart. (Mirrors the on-screen
    // empty-chart cleanup during hydration.)
    clone.querySelectorAll('.inline-chart').forEach((chart) => {
      const next = chart.nextElementSibling;
      if (next && next.tagName === 'P'
          && (next.textContent || '').trim().startsWith('*')) {
        next.remove();
      }
      chart.remove();
    });
    // Force a clean white surface for printing — the cream page
    // background reads as muddy gray once rasterized.
    clone.style.background = '#ffffff';
    clone.style.padding = '0';
    clone.style.maxWidth = '100%';
    clone.style.boxShadow = 'none';
    clone.style.border = 'none';
    // Off-screen mount so html2canvas can measure real layout. Kept on-screen
    // (left:0, opacity:0) rather than far off-screen — html2canvas can produce
    // a blank raster for elements parked at large negative offsets.
    const CONTENT_W = 794; // ~A4 width at 96dpi; matches the print column
    const stage = document.createElement('div');
    stage.style.cssText =
      'position:fixed;left:0;top:0;width:' + CONTENT_W + 'px;' +
      'background:#ffffff;z-index:-1;opacity:0;pointer-events:none;';
    stage.appendChild(clone);
    document.body.appendChild(stage);
    try {
      // Render page-by-page instead of html2pdf's single monolithic canvas.
      // WHY: html2pdf rasterizes the WHOLE document into one canvas at scale 2.
      // A long report (~22000px on screen → ~44000px+ canvas) exceeds the
      // browser's max canvas dimension; the over-limit canvas allocates blank,
      // toDataURL returns an empty image, and every PDF page comes out white —
      // the "blank PDF" bug. Slicing keeps each canvas to ~one page tall.
      const { default: html2canvas } = await import('html2canvas');
      const { jsPDF } = await import('jspdf');
      const filename = ((el._reportTitle || 'Loka Report')
        .replace(/[\\/:*?"<>|]+/g, '').slice(0, 80) || 'Loka Report') + '.pdf';

      const pdf = new jsPDF({ unit: 'pt', format: 'a4', compress: true });
      const pageW = pdf.internal.pageSize.getWidth();
      const pageH = pdf.internal.pageSize.getHeight();
      const MARGIN = 28; // ~10mm
      const usableW = pageW - MARGIN * 2;
      const usableH = pageH - MARGIN * 2;
      const pxPerPt = CONTENT_W / usableW;          // css px ⇄ pdf pt at our width
      const maxSliceHpx = Math.floor(usableH * pxPerPt); // most content one page holds
      const fullH = clone.scrollHeight;

      // Candidate cut lines = bottom edge of each block. Cutting on one of these
      // keeps a page break between blocks, never through a text line or chart.
      const cloneTop = clone.getBoundingClientRect().top;
      const breaks = new Set([fullH]);
      clone.querySelectorAll(
        'p, li, h1, h2, h3, h4, tr, .inline-chart, blockquote, figure, table, section, div'
      ).forEach((nd) => {
        if (nd.getClientRects().length === 0) return; // not rendered
        const b = Math.round(nd.getBoundingClientRect().bottom - cloneTop);
        if (b > 0 && b <= fullH) breaks.add(b);
      });
      const sortedBreaks = [...breaks].sort((a, b) => a - b);

      // Walk down the document: from y, take the LAST break that still fits in a
      // page; if a single block is taller than a page, hard-cut at the page
      // limit so we never loop forever.
      const slices = [];
      let y = 0, guard = 0;
      while (y < fullH - 1 && guard++ < 2000) {
        const limit = y + maxSliceHpx;
        let cut = -1;
        for (const b of sortedBreaks) { if (b > y && b <= limit) cut = b; }
        if (cut < 0) cut = Math.min(limit, fullH);
        slices.push([y, cut - y]);
        y = cut;
      }

      // Each page is a separate html2canvas pass (~1s each), and those passes
      // dominate total time (~97%). We can't make them much faster without
      // dropping render quality, so instead we surface live progress — a
      // "Rendering page i/N" label — so the wait reads as work-in-progress
      // rather than a frozen button. html2canvas blocks the main thread, so we
      // yield a frame before each pass to let the label actually repaint.
      const total = slices.length;
      for (let i = 0; i < total; i++) {
        const [sy, hpx] = slices[i];
        if (hpx <= 0) continue;
        if (labelEl) {
          labelEl.textContent = `Rendering ${i + 1}/${total}…`;
          // paint the label before the blocking capture below
          await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
        }
        // Capture only this vertical window of the clone into a one-page canvas.
        const canvas = await html2canvas(clone, {
          scale: 2,
          useCORS: true,
          backgroundColor: '#ffffff',
          windowWidth: CONTENT_W,
          width: CONTENT_W,
          height: hpx,
          y: sy,
          scrollY: -sy,
        });
        const img = canvas.toDataURL('image/jpeg', 0.92);
        if (i > 0) pdf.addPage();
        pdf.addImage(img, 'JPEG', MARGIN, MARGIN, usableW, hpx / pxPerPt);
      }
      if (labelEl) labelEl.textContent = 'Saving…';
      pdf.save(filename);
      if (labelEl) {
        labelEl.textContent = 'Downloaded';
        setTimeout(() => {
          if (!labelEl) return;
          labelEl.textContent = prevLabel || 'Download PDF';
        }, 1400);
      }
    } catch (err) {
      console.error('[report] pdf generation failed', err);
      if (labelEl) labelEl.textContent = 'PDF failed — retry?';
    } finally {
      stage.remove();
      if (triggerBtn) {
        triggerBtn.disabled = false;
        delete triggerBtn.dataset.busy;
      }
      _doDownloadPdf._busy = false;
    }
  }

  async function _doCite(triggerBtn) {
    const now = new Date();
    const yyyy = now.getFullYear();
    const date = now.toLocaleDateString('en-US',
      { year: 'numeric', month: 'long', day: 'numeric' });
    const title = el._reportTitle || 'Loka Analysis Report';
    const cite =
      `Loka Research (${yyyy}). ${title}. ` +
      `LokaWorld multi-agent simulation. ` +
      `Retrieved ${date}.`;
    try {
      await navigator.clipboard.writeText(cite);
      // Tactile confirmation on whichever button triggered the action.
      if (triggerBtn) {
        const orig = triggerBtn.querySelector('span');
        if (orig) {
          const txt = orig.textContent;
          orig.textContent = 'Copied';
          triggerBtn.classList.add('report-doc__action-btn--copied');
          setTimeout(() => {
            orig.textContent = txt;
            triggerBtn.classList.remove('report-doc__action-btn--copied');
          }, 1800);
        }
      }
    } catch (e) {
      window.prompt('Citation (Ctrl+C to copy):', cite);
    }
  }

  function _doRestart() {
    // "New scenario" — main.js's loka:new-analysis listener clears all
    // screen _animated flags + routes to Scenario, so the next plan
    // replays the full hero/planning animations from scratch instead
    // of bumping into a stale state from the run we're walking away from.
    window.dispatchEvent(new CustomEvent('loka:new-analysis'));
  }

  // ── Evidence layer (A + B + C) ───────────────────────────────────────
  // Shared by BOTH render paths (_loadProject / _loadDemoReport). Runs after
  // the doc HTML is in place: highlights inline citations into pills (A),
  // stamps a per-section evidence bar (B), and appends an "Evidence" summary
  // section + TOC entry aggregating every de-duped source (C). Idempotent —
  // the evidence.js helpers guard against double-application, and we drop any
  // previously-appended Evidence section before rebuilding.
  function _applyEvidence(docEl) {
    if (!docEl) return;
    try {
      // Clear a stale Evidence section if this doc is being re-rendered.
      const stale = docEl.querySelector('#report-evidence-section');
      if (stale) stale.remove();

      const ev = applyEvidence(docEl);
      if (!ev || (ev.totals.uniqueSources === 0 && ev.totals.simCitations === 0)) return;

      // (C) Append the Evidence summary as a final section so it prints in
      // the PDF and scroll-spies like any other section.
      const SECTION_STYLE = 'padding:32px 48px;border-top:1px solid #e2e8f0;opacity:1;transform:none;';
      const H2_STYLE = "font-family:'Source Serif 4',serif;font-size:24px;margin:0 0 8px;color:#0f172a;font-weight:600;";
      const evSection = document.createElement('section');
      evSection.className = 'report-section';
      evSection.id = 'report-evidence-section';
      evSection.setAttribute('style', SECTION_STYLE);
      evSection.innerHTML =
        `<h2 class="report-section__h" style="${H2_STYLE}">` +
        `<span class="report-section__num" style="font-family:'JetBrains Mono',monospace;font-size:13px;color:#c2a15a;margin-right:12px;letter-spacing:0.04em;">E</span>` +
        `Evidence &amp; Sources</h2>` +
        `<p style="font-family:'Source Serif 4',serif;font-size:14px;line-height:1.6;color:#64748b;margin:0 0 18px;">` +
        `Every claim in this report is grounded. Below is the de-duplicated list of ` +
        `real-world sources cited throughout, plus the simulation-derived evidence ` +
        `drawn directly from the multi-agent run.</p>` +
        renderEvidenceSummaryHtml(ev);
      // Insert before the footer if present, else append.
      const foot = docEl.querySelector('.report-doc__foot');
      if (foot) docEl.insertBefore(evSection, foot);
      else docEl.appendChild(evSection);

      // Add a TOC entry pointing at it.
      const tocList = el.querySelector('#report-toc-list');
      if (tocList && !tocList.querySelector('a[href="#report-evidence-section"]')) {
        const li = document.createElement('li');
        li.innerHTML = `<a href="#report-evidence-section">E. Evidence &amp; Sources</a>`;
        tocList.appendChild(li);
      }
    } catch (e) {
      console.warn('[report] evidence layer failed:', e);
    }
  }

  function _wireDocActions() {
    const pdfBtn = el.querySelector('#btn-download-pdf-inline');
    if (pdfBtn && !pdfBtn._wired) {
      pdfBtn._wired = true;
      pdfBtn.addEventListener('click', () => _doDownloadPdf(pdfBtn));
    }
    const cBtn = el.querySelector('#btn-cite-inline');
    if (cBtn && !cBtn._wired) {
      cBtn._wired = true;
      cBtn.addEventListener('click', () => _doCite(cBtn));
    }
    const rBtn = el.querySelector('#btn-restart-inline');
    if (rBtn && !rBtn._wired) {
      rBtn._wired = true;
      rBtn.addEventListener('click', _doRestart);
    }
    const sBtn = el.querySelector('#btn-share-inline');
    if (sBtn && !sBtn._wired) {
      sBtn._wired = true;
      sBtn.addEventListener('click', async () => {
        const { openShareModal } = await import('../components/share_modal.js');
        openShareModal({
          projectId: el._projectId || '',
          projectTitle: el._reportTitle || '',
        });
      });
    }
    // In share-link mode the viewer has no auth — hide owner-only
    // actions (Share itself, New scenario) so the page reads cleanly.
    import('../lib/share_mode.js').then(({ isShareMode }) => {
      if (!isShareMode()) return;
      [sBtn, rBtn].forEach(b => { if (b) b.style.display = 'none'; });
      // Also blank the navbar's workflow tabs — share readers can't
      // walk back into Scenario/Plan/Simulation flows.
      document.body.classList.add('loka-share-mode');
    });
    // Doc just got replaced/hydrated — re-check FAB visibility once
    // layout has settled (post-innerHTML the scrollHeight changes).
    setTimeout(() => _updateFabs && _updateFabs(), 0);
  }

  // ── Floating navigation FABs ────────────────────────────────────────
  // Top + Bottom scroll FABs at bottom-right. Each becomes visible
  // independently based on scroll distance so the user never sees a
  // pointless "jump to top" while already at the top, etc.
  const fabTop = el.querySelector('#report-fab-top');
  const fabBottom = el.querySelector('#report-fab-bottom');
  if (fabTop) {
    fabTop.addEventListener('click', () => {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    });
  }
  if (fabBottom) {
    fabBottom.addEventListener('click', () => {
      window.scrollTo({
        top: document.documentElement.scrollHeight,
        behavior: 'smooth',
      });
    });
  }

  // rAF-throttled scroll handler — flips per-FAB visibility. Memoized
  // last-state so we don't toggle classes when nothing changed.
  let _lastTopVisible = false;
  let _lastBottomVisible = false;
  let _scrollFrame = false;
  function _updateFabs() {
    _scrollFrame = false;
    const hasReport = !!el._reportMarkdown;
    const y = window.scrollY || window.pageYOffset || 0;
    const docH = document.documentElement.scrollHeight || 0;
    const winH = window.innerHeight || 0;
    const showTop = hasReport && y > 400;
    const showBottom = hasReport && (docH - winH - y) > 400;
    if (showTop !== _lastTopVisible) {
      _lastTopVisible = showTop;
      if (fabTop) fabTop.classList.toggle('is-visible', showTop);
    }
    if (showBottom !== _lastBottomVisible) {
      _lastBottomVisible = showBottom;
      if (fabBottom) fabBottom.classList.toggle('is-visible', showBottom);
    }
  }
  function _onScroll() {
    if (_scrollFrame) return;
    _scrollFrame = true;
    requestAnimationFrame(_updateFabs);
  }
  // Run once on mount so initial state is right (e.g. user loads page
  // already-scrolled via back/forward cache).
  _updateFabs();
  window.addEventListener('scroll', _onScroll, { passive: true });
  window.addEventListener('resize', _onScroll, { passive: true });

  return el;
}
