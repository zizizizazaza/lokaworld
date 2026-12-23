// studio_v2.js — Loka World 2.0 Result Studio Frontend Module
// Screen 1: Personal / World Mad-Libs Composer + Real File/URL Extraction
//           + Recommended Topics + Real Public Plaza & Live Activity Ticker
// Screen 2: AI Topic-Scoped Sandbox (Institutions & Cohorts) + Pure-Python V2 Simulation Controls
// Screen 3: 4 Streamlined Tabs — 结论与分发 (推文 4:5 Minimal White Poster + 文章 + 视频 4.2 Studio + Share Modal)
//           + 完整报告 (6-Section Structured Editorial Report + Real 5-Point Sensitivity + PDF)
//           + 圆桌争议 (Persisted Debate Likes + Real LLM Streaming Q&A + Chat Replay)
//           + 推演回放 (200-Agent Interactive Canvas Arena)

import './v2.css';
import { comparisonSetup, measures, sandboxRoles, scenarioPlan } from './comparison.js';
import { buildPublication, matrixView, isConditional, metricView, metricBasis, evidenceView, stripMdHeadingPrefix, sensitivityPoints } from './publication.js';
import { comparisonView, exampleCard, plazaCard, plazaFeed } from './plaza_card.js';
import {
  CATS,
  PRESETS,
  ORG_PRESETS,
  SEEDS,
  CASES,
  TIERS,
  AV_COLORS,
  I18N,
  SCOPE_COPY,
  TOPIC_POOL,
  SCOPE_DEFAULT_CASE,
  EN_PRESETS,
  EN_SEEDS,
  localizeCase,
} from './v2_data.js';
import {
  NL_EXAMPLES,
  NL_PARSE_RULES,
  BP_SCOPE_COPY,
} from './v2_blueprint_data.js';
import {
  buildBlueprint,
  getAudCounts,
  renderBlueprintSectionsHtml,
  formatBlueprintContextBlock,
} from './v2_blueprint.js';
import { createV2Arena } from './v2_arena.js';
import {
  slotsToQuestion,
  slotsToHorizon,
  fetchPlazaCases,
  fetchPlazaActivity,
  uploadSeedDocument,
  extractUrlContent,
  analyzeV2Scenario,
  parseNaturalQuestionApi,
  draftBlueprintApi,
  executeV2Simulation,
  cancelV2Run,
  reattachActiveV2Run,
  loadProjectAsV2Case,
  toggleProjectDebateLike,
  fetchProjectChat,
  saveProjectChat,
  streamAgentFollowUp,
  getVideoStatus,
  triggerVideoGeneration,
  fetchAuthorizedVideoBlobUrl,
  downloadSocialCard,
  downloadReportPdf,
  mintShareLink,
  publishToPlaza,
  togglePlazaLike,
  localizeAgentName,
  localizeAgentRole,
  cleanReplyTarget,
} from './v2_adapter.js';
import { markdownToHtml } from '../../lib/project_client.js';
import { encodeQrMatrix } from '../../lib/qrcode.js';
import { authFetch } from '../../lib/api.js';
import { isLoggedIn, getUser, getUserDisplay, logout } from '../../lib/auth.js';
import { openLoginModal } from '../../components/login_modal.js';
import { openInviteModal } from '../../components/invite_modal.js';
import { getShareToken } from '../../lib/share_mode.js';

function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, m => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]
  ));
}

function formatBytes(bytes) {
  if (!bytes && bytes !== 0) return '';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function looksLikeUrl(str) {
  const s = String(str || '').trim();
  if (/^https?:\/\/\S+/i.test(s)) return true;
  if (/^(www\.|x\.com\/|twitter\.com\/|polymarket\.com\/)/i.test(s)) return true;
  return false;
}

function normalizeUrlInput(str) {
  const s = String(str || '').trim();
  if (/^https?:\/\//i.test(s)) return s;
  return `https://${s}`;
}

function readUrlProjectAndShare() {
  try {
    const u = new URL(window.location.href);
    const hash = window.location.hash || '';
    const hashM = hash.match(/project=([^&]+)/);
    const projectId = (hashM && hashM[1] ? decodeURIComponent(hashM[1]) : null)
      || (u.searchParams.get('project') || '').trim()
      || null;
    const caseM = hash.match(/case=([^&]+)/);
    const caseId = (caseM && caseM[1] ? decodeURIComponent(caseM[1]) : null)
      || (u.searchParams.get('case') || '').trim()
      || null;
    const shareToken = (u.searchParams.get('share') || '').trim() || getShareToken() || null;
    return { projectId, caseId, shareToken };
  } catch {
    return { projectId: null, caseId: null, shareToken: null };
  }
}

export function createStudioV2({ onHome, onDashboard, onAdmin, onLegacy, onResearch } = {}) {
  const root = document.createElement('div');
  root.className = 'screen loka-v2-root';

  root.innerHTML = `
    <header class="topbar">
      <div class="topbar-left">
        <button type="button" class="brand" data-action="brand-home">
          <span class="brand-dot"></span>Loka World
        </button>
      </div>
      <div class="topbar-right">
        <button type="button" class="back-link hidden" data-ref="backLink" data-action="go-home">← 返回广场</button>
        <div class="lang-switch" aria-label="Language switch">
          <button type="button" class="lang-btn active" data-ref="langZh" data-action="set-lang" data-lang="zh">中文</button>
          <span class="lang-sep">/</span>
          <button type="button" class="lang-btn" data-ref="langEn" data-action="set-lang" data-lang="en">EN</button>
        </div>
        <div class="v2-auth-wrap" data-ref="authWrap"></div>
      </div>
    </header>

    <!-- ============ SCREEN 1: 3-SCOPE COMPOSER + TOPIC RECS + PLAZA ============ -->
    <main class="v2-screen" data-ref="screen1">
      <section class="hero">
        <h1 class="hero-title">
          What <span class="accent">if...?
            <svg class="hero-wave" viewBox="0 0 120 12" fill="none" aria-hidden="true">
              <path d="M2 8.5C22 3 44 10 66 5C86 1 102 9 118 4" stroke="#d97757" stroke-width="2.5" stroke-linecap="round"/>
            </svg>
          </span>
        </h1>

        <div class="scope-tabs" data-ref="scopeTabs" role="tablist" aria-label="Simulation Scope">
          <button type="button" class="scope-btn active" data-scope="personal" data-ref="scope-personal">个人</button>
          <button type="button" class="scope-btn hidden" data-scope="org" data-ref="scope-org">项目</button>
          <button type="button" class="scope-btn" data-scope="world" data-ref="scope-world">世界</button>
        </div>

        <div class="composer" data-ref="composer">
          <div class="composer-head">
            <div class="input-mode-switch" role="tablist" aria-label="Input Mode">
              <button type="button" class="im-btn active" data-ref="modeBtn-slots" data-input-mode="slots">精准填空</button>
              <button type="button" class="im-btn" data-ref="modeBtn-nl" data-input-mode="nl">说一句</button>
            </div>
            <span class="composer-head-hint" data-ref="composerHeadHint">下一步自动配好模拟人群、数字前提与考题</span>
          </div>

          <div class="nl-box hidden" data-ref="nlBox">
            <textarea class="nl-textarea" data-ref="nlInput" rows="2" placeholder="直接说一句你关心的话题（哪怕很宽泛），比如：我拿 3 万兼职做 AI 副业能赚到钱吗？"></textarea>
            <div class="nl-chips" data-ref="nlChips"></div>
            <div class="nl-bar">
              <span class="nl-hint" data-ref="nlHint">自动拆解进精准填空，下一步生成可修改的推演实验单</span>
              <button type="button" class="btn-primary" data-ref="btnNlParse" data-action="parse-nl">智能拆解填入 →</button>
            </div>
          </div>

          <div data-ref="slotsWrap">
          <div class="madlibs">
            <div class="madlibs-line" data-ref="mlLine1">
              <span class="ml-txt" data-ref="mlIf">如果</span>
              <span class="slot" data-ref="slot-event" data-slot="event">
                <input class="slot-input" data-ref="in-event" data-slot-input="event" type="text" placeholder="发生什么事件" />
                <div class="popover hidden" data-ref="pop-event"></div>
              </span>
              <span class="ml-txt" data-ref="mlComma">，</span>
            </div>
            <div class="madlibs-line" data-ref="mlLine2">
              <span class="ml-txt" data-ref="mlPredict">预测</span>
              <span class="slot" data-ref="slot-target" data-slot="target">
                <input class="slot-input" data-ref="in-target" data-slot-input="target" type="text" placeholder="具体对象或标的" />
                <div class="popover hidden" data-ref="pop-target"></div>
              </span>
              <span class="ml-vs hidden" data-ref="mlVs">VS</span>
              <span class="ml-txt" data-ref="mlOf">的</span>
              <span class="slot" data-ref="slot-metric" data-slot="metric">
                <input class="slot-input" data-ref="in-metric" data-slot-input="metric" type="text" placeholder="核心指标" />
                <div class="popover hidden" data-ref="pop-metric"></div>
              </span>
              <span class="ml-txt" data-ref="mlIn">在</span>
              <span class="slot" data-ref="slot-horizon" data-slot="horizon">
                <input class="slot-input" data-ref="in-horizon" data-slot-input="horizon" type="text" placeholder="多久" />
                <div class="popover hidden" data-ref="pop-horizon"></div>
              </span>
              <span class="ml-txt nowrap" data-ref="mlEnd">后会怎样？</span>
              <span class="ml-txt hidden" data-ref="mlPathBLbl">方案 B</span>
              <span class="slot hidden" data-ref="slot-pathB" data-slot="pathB">
                <input class="slot-input" data-ref="in-pathB" data-slot-input="pathB" type="text" placeholder="另一条方案" />
                <div class="popover hidden" data-ref="pop-pathB"></div>
              </span>
              <span class="extra-plans-wrap" data-ref="extraPlansWrap"></span>
              <button type="button" class="add-plan-btn hidden" data-ref="btnAddPlan" data-action="add-extra-plan">+ 添加方案</button>
            </div>
            <div class="madlibs-line hidden" data-ref="mlLine3"></div>
          </div>

          <!-- Org Scope Project Context Strip (Real PDF/Doc upload + Real URL/X/Polymarket extraction) -->
          <div class="org-ctx hidden" data-ref="orgCtx">
            <input type="file" data-ref="orgFileInput" multiple accept=".pdf,.md,.txt,.csv,.xlsx,.xls,.json" class="hidden" />
            <div class="org-ctx-head">
              <span class="org-ctx-title" data-ref="orgCtxTitle">项目背景（可选，越具体越准）</span>
              <div class="org-ctx-actions">
                <button type="button" class="ctx-btn accent" data-ref="btnOrgUpload" data-action="pick-org-file">↑ 上传文档</button>
                <button type="button" class="ctx-btn" data-ref="btnOrgNote" data-action="toggle-org-note">+ 贴链接 / 写现状</button>
                <button type="button" class="ctx-btn" data-ref="btnOrgDemo" data-action="load-demo-org">填入示例背景</button>
              </div>
            </div>
            <div class="org-ctx-chips" data-ref="orgCtxChips"></div>
            <div class="org-ctx-note-row hidden" data-ref="orgNoteRow">
              <input class="seed-url-input" data-ref="orgNoteInput" type="text" placeholder="粘贴官网/X/Polymarket 链接，或直接写一句现状（如：3K 粉 · 月预算 $2K）" />
              <button type="button" class="btn-text" data-ref="btnOrgNoteAdd" data-action="add-org-note">添加</button>
            </div>
          </div>

          <!-- Personal & World Scope Reality Seed Drawer (Real PDF/Doc upload + Real URL/X/Polymarket extraction) -->
          <div class="seed-drawer hidden" data-ref="seedDrawer">
            <div class="seed-upload-row" data-ref="seedDropZone">
              <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
                <input type="file" class="hidden" data-ref="seedFileInput" accept=".pdf,.txt,.md,.csv,.xlsx,.xls,.json" />
                <button type="button" class="seed-file-btn" data-action="pick-seed-file" data-ref="btnUploadDoc">上传 PDF / CSV / XLSX / MD</button>
                <span class="seed-file-hint" data-ref="seedUploadHint">支持拖拽或点击上传（自动提取文本注入推演）</span>
              </div>
            </div>
            <div class="seed-url-row">
              <input class="seed-url-input" data-ref="seedUrl" type="text" placeholder="粘贴新闻 URL、X 推文、Polymarket 链接或备注，回车抓取" />
              <button type="button" class="btn-text" data-ref="btnAttachUrl" data-action="attach-url">挂载</button>
            </div>
            <div class="seed-preset-list" data-ref="seedPresetList"></div>
          </div>

          <div class="composer-foot">
            <div data-ref="seedArea"></div>
            <div class="composer-foot-right">
              <button type="button" class="btn-primary" data-ref="btnEnterSandbox" data-action="enter-sandbox">生成推演方案 →</button>
            </div>
          </div>
          </div>
        </div>

        <!-- Recommended Topics + Shuffle -->
        <div class="topic-recs" data-ref="topicRecs">
          <div class="topic-head">
            <span class="topic-label" data-ref="topicLabel">推荐话题</span>
            <button type="button" class="topic-refresh" data-ref="btnRefreshTopic" data-action="refresh-topics">换一批</button>
          </div>
          <div class="topic-grid" data-ref="topicGrid"></div>
        </div>
      </section>

      <section class="plaza">
        <div class="plaza-head">
          <div class="plaza-title-row">
            <h2 data-ref="plazaHeading">热门模拟</h2>
            <span class="live-ticker" data-ref="liveTicker"><span class="live-dot"></span><span data-ref="liveTickerText"></span></span>
          </div>
          <nav class="tabs-underline" data-ref="catTabs" aria-label="案例分类"></nav>
        </div>
        <div class="grid-3" data-ref="plazaGrid"></div>
        <dialog class="run-compare" data-ref="runCompare" aria-labelledby="runCompareTitle"></dialog>
      </section>
    </main>

    <!-- ============ SCREEN 2: SCOPE-SPECIFIC AI-DRAFTED SIMULATION BLUEPRINT ============ -->
    <main class="v2-screen hidden" data-ref="screen2">
      <div class="sandbox">
        <div data-ref="bpMain">
          <div class="s2-head">
            <div class="bp-eyebrow-row">
              <span class="bp-scope-pill personal" data-ref="bpScopePill">个人决策</span>
              <span class="bp-eyebrow-note" data-ref="bpEyebrowNote">按以下 4 项生成推演，点击即可修改</span>
            </div>
            <div class="s2-title-row">
              <h2 class="s2-title" data-ref="s2Title"></h2>
              <button type="button" class="btn-text nowrap" data-ref="btnEditPrompt" data-action="go-home">← 修改问题</button>
            </div>
            <p class="s2-seed hidden" data-ref="s2Seed"></p>
          </div>

          <div data-ref="comparisonEditor"></div>

          <div class="s2-analyzing hidden" data-ref="s2Analyzing">
            <span class="v2-spinner"></span>
            <span data-ref="s2AnalyzingText">AI 正在拆解命题的核心机构与受影响群体…</span>
          </div>

          <div data-ref="bpBlocks"></div>
        </div>

        <aside class="controls">
          <div class="bp-side-summary">
            <div class="bp-side-sum-title" data-ref="bpSideSumTitle">实验单已就绪</div>
            <div class="bp-side-sum-meta num" data-ref="bpSideSumMeta">100 人 · 6 轮 · 4 项参数</div>
          </div>

          <div>
            <div class="ctrl-label">
              <span data-ref="lblTier">快捷规模</span>
              <span class="beta-badge" data-ref="betaBadge">内测邀请免费</span>
            </div>
            <div class="seg" data-ref="segTier">
              <button type="button" data-tier="fast">快速</button>
              <button type="button" class="active" data-tier="std">标准</button>
              <button type="button" data-tier="deep">深度</button>
            </div>

            <div class="ctrl-slider-block">
              <div class="ctrl-slider-head">
                <span data-ref="lblAgentsCount">Agent 数量</span>
                <span class="ctrl-slider-val num" data-ref="valAgents">100 人</span>
              </div>
              <input type="range" class="ctrl-range" data-ref="rangeAgents" min="20" max="500" step="10" value="100" />
            </div>

            <div class="ctrl-slider-block">
              <div class="ctrl-slider-head">
                <span data-ref="lblRoundsCount">推演轮次</span>
                <span class="ctrl-slider-val num" data-ref="valRounds">6 轮</span>
              </div>
              <input type="range" class="ctrl-range" data-ref="rangeRounds" min="2" max="12" step="1" value="6" />
            </div>
            <div class="ctrl-hint num" data-ref="tierHint" style="margin-top:8px;">100 位智能体 · 6 轮博弈</div>
          </div>

          <div>
            <div class="ctrl-label"><span data-ref="lblRatio">出片画幅</span></div>
            <div class="seg two" data-ref="segRatio">
              <button type="button" class="active" data-ratio="9:16">9:16 竖屏</button>
              <button type="button" data-ratio="16:9">16:9 横屏</button>
            </div>
            <div class="ctrl-hint" data-ref="ratioHint">4.2 原生 1080×1920 竖屏 · 同步支持 16:9 横屏</div>
          </div>

          <div>
            <button type="button" class="adv-btn" data-action="toggle-adv">
              <span data-ref="lblAdv">高级选项</span>
              <span data-ref="advArrow">▾</span>
            </button>
            <div class="adv-panel hidden" data-ref="advPanel">
              <div>
                <div class="ctrl-label"><span data-ref="lblSubLang">字幕语言</span></div>
                <div class="seg" data-ref="segLang">
                  <button type="button" class="active" data-sublang="bi">双语</button>
                  <button type="button" data-sublang="zh">中文</button>
                  <button type="button" data-sublang="en">English</button>
                </div>
              </div>
              <label class="chk-row" data-ref="publishSetting"><span data-ref="lblLedger">完成后发布到公开广场</span><input type="checkbox" checked data-ref="chkPublish" /></label>
            </div>
          </div>

          <div data-ref="comparisonPublish" class="hidden"></div>
          <div class="inline-progress hidden" data-ref="inlineProg">
            <div class="prog-head">
              <span class="prog-text" data-ref="progText">准备启动推演…</span>
              <span class="prog-pct num" data-ref="progPct">0%</span>
            </div>
            <div class="prog-track"><div class="prog-fill" data-ref="progFill"></div></div>
            <button type="button" class="btn-cancel-sim" data-ref="btnCancelRun" data-action="cancel-run">取消推演</button>
          </div>

          <div class="cost-line num" data-ref="costLine">内测邀请免费 · 预计 约 1 分钟</div>
          <div class="eta-note" data-ref="etaNote">纯 Python 多智能体推演，刷新页面可自动重连</div>
          <button type="button" class="btn-primary" data-ref="btnRun" data-action="run-sim" style="width:100%;">开始推演 →</button>
        </aside>
      </div>
    </main>

    <!-- ============ SCREEN 3: 4-TAB RESULT STUDIO ============ -->
    <main class="v2-screen hidden" data-ref="screen3">
      <div class="s3-loading hidden" data-ref="s3Loading">
        <span class="v2-spinner" style="width:22px;height:22px;border-width:2.5px;"></span>
        <div data-ref="s3LoadingText">正在加载真实推演结果…</div>
      </div>

      <div class="result" data-ref="resultWrap">
        <div class="r-head">
          <div class="r-head-main">
            <h2 class="r-title" data-ref="rTitle"></h2>
            <p class="r-question hidden" data-ref="rQuestion"></p>
          </div>
          <div class="r-head-actions">
            <button type="button" class="btn-text nowrap" data-action="remix-current">Remix ↗</button>
          </div>
        </div>

        <nav class="r-tabs" aria-label="结果视图" data-ref="rTabs">
          <button type="button" class="u-tab active" data-rtab="verdict" data-ref="rtab-verdict">结论与分发</button>
          <button type="button" class="u-tab" data-rtab="report" data-ref="rtab-report">完整报告</button>
          <button type="button" class="u-tab" data-rtab="debate" data-ref="rtab-debate">圆桌争议</button>
          <button type="button" class="u-tab" data-rtab="replay" data-ref="rtab-replay">推演回放</button>
        </nav>

        <!-- Tab 1: Verdict & Share (Posts / Article / Video) -->
        <section data-ref="tab-verdict">
          <div class="pub-subtabs" role="tablist" aria-label="发布类型" data-ref="pubSubtabs">
            <button type="button" class="pub-sub-btn active" data-pub="posts" data-ref="pubBtn-posts">推文</button>
            <button type="button" class="pub-sub-btn" data-pub="article" data-ref="pubBtn-article">文章</button>
            <button type="button" class="pub-sub-btn" data-pub="video" data-ref="pubBtn-video">视频</button>
          </div>

          <!-- Sub-view 1: Posts (Minimal Paper-White 4:5 Share Poster) -->
          <div data-ref="pub-posts">
            <div class="pub-posts-single">
              <div class="verdict-poster theme-light blue" data-ref="verdictPoster">
                <div class="vp-top-bar">
                  <span class="vp-brand-lockup">
                    <svg class="vp-px-logo" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
                      <rect x="0" y="0" width="6.5" height="6.5" rx="1"/>
                      <rect x="9.5" y="0" width="6.5" height="6.5" rx="1"/>
                      <rect x="0" y="9.5" width="6.5" height="6.5" rx="1"/>
                      <rect x="9.5" y="9.5" width="6.5" height="6.5" rx="1" opacity="0.35"/>
                    </svg>
                    <span class="vp-brand-name">LOKA WORLD</span>
                  </span>
                  <span class="vp-meta-txt num" data-ref="vpMeta"></span>
                </div>

                <h3 class="vp-q-title" data-ref="vpQTitle"></h3>

                <div class="vp-verdict-block">
                  <div class="vp-stat num" data-ref="vpStat"></div>
                  <div class="vp-metric" data-ref="vpMetric"></div>
                  <p class="vp-sub" data-ref="vpSub"></p>
                </div>

                <div class="vp-spark-wrap" data-ref="vpSpark"></div>

                <div class="vp-data-block">
                  <div class="vp-ratio-strip" data-ref="vpRatioStrip"></div>
                  <div class="vp-spec-grid" data-ref="vpSpecGrid"></div>
                </div>

                <div class="vp-cta-foot">
                  <div class="vp-cta-left">
                    <p class="vp-hook-cta" data-ref="vpHookCta">不服这个结论？扫码重跑推演</p>
                    <div class="vp-hook-meta" data-ref="vpHookMeta"></div>
                    <div class="vp-hook-url" data-ref="vpHookUrl">https://world.loka.global/l/LW-021</div>
                  </div>
                  <div class="vp-qr-box" data-ref="vpQrBox" aria-label="QR Code"></div>
                </div>
              </div>

              <div class="vp-actions-row">
                <div class="vp-actions">
                  <button type="button" class="btn-primary" data-ref="btnShareX" data-open-share="x" data-share-pub="posts">转发到 X</button>
                  <button type="button" class="btn-outline xhs" data-ref="btnShareXhs" data-open-share="xhs" data-share-pub="posts">转发到小红书</button>
                  <button type="button" class="btn-text" data-ref="btnDownloadPng" data-action="export-png">下载 4:5 PNG</button>
                  <button type="button" class="btn-text" data-ref="btnCopyLink" data-action="copy-link">复制链接</button>
                  <button type="button" class="btn-outline hidden" data-ref="btnPublishPlaza" data-action="publish-plaza">发布到广场</button>
                </div>
              </div>

              <div class="social-card-exports" data-ref="socialCardExports">
                <span class="sce-label" data-ref="lblExportCards">社媒一键出图</span>
                <div class="sce-btns">
                  <button type="button" class="sce-btn" data-export-card="x_summary" data-ref="btnCardXSummary">X 16:9 社论图</button>
                  <button type="button" class="sce-btn" data-export-card="x_twodoors" data-ref="btnCardXTwoDoors">4:3 双门对比图</button>
                  <button type="button" class="sce-btn" data-export-card="xhs_cover" data-ref="btnCardXhsCover">小红书 3:4 封面</button>
                </div>
              </div>
            </div>
          </div>

          <!-- Sub-view 2: Social Publish Article (Distinct from Full Report) -->
          <div class="hidden" data-ref="pub-article">
            <div class="pub-article-wrap">
              <article class="pub-article-card" data-ref="pubArticleCard"></article>
              <aside class="pub-article-aside">
                <h4 class="pub-aside-title" data-ref="paAsideTitle">社媒发布文章</h4>
                <p class="pub-aside-note" data-ref="paAsideNote">面向 X 长文、公众号与小红书的精炼传播稿；如需完整敏感性测试与推演方法论，请查看「完整报告」。</p>
                <button type="button" class="pa-report-link" data-ref="btnPaGoReport" data-action="go-report-tab">查看完整报告 →</button>
                <button type="button" class="btn-primary" data-ref="btnArtShareX" data-open-share="x" data-share-pub="article">转发到 X</button>
                <button type="button" class="btn-outline xhs" data-ref="btnArtShareXhs" data-open-share="xhs" data-share-pub="article">转发到小红书</button>
                <button type="button" class="btn-outline" data-ref="btnCopyArticle" data-action="copy-pub-article">复制文章全文</button>
                <button type="button" class="btn-text" data-ref="btnArtDlPng" data-action="export-png" style="align-self:flex-start;">下载结论图 PNG</button>
              </aside>
            </div>
          </div>

          <!-- Sub-view 3: Streamlined Single-Column 4.2 Video Studio -->
          <div class="hidden" data-ref="pub-video">
            <div class="pub-video-single">
              <div class="media-col">
                <div class="video-controls-bar">
                  <div class="media-head" style="gap:10px;">
                    <div class="video-head-stack">
                      <h4 style="margin:0;font-size:14px;font-weight:600;display:inline-flex;align-items:center;gap:8px;flex-wrap:wrap;">
                        <span data-ref="lblAutoVideo">自动短视频</span>
                        <span class="video-status-pill hidden" data-ref="videoStatusPill"></span>
                      </h4>
                      <span class="video-engine-badge" data-ref="videoEngineBadge">4.2 社论极简引擎 · 纪录片钢琴 BGM</span>
                    </div>
                  </div>
                  <div style="display:inline-flex;align-items:center;gap:14px;flex-wrap:wrap;">
                    <div class="ratio-switch">
                      <button type="button" class="active" data-ref="vr916" data-vratio="9:16">9:16 竖屏</button>
                      <button type="button" data-ref="vr169" data-vratio="16:9">16:9 横屏</button>
                    </div>
                    <div class="video-sublang-group">
                      <span data-ref="lblVideoSubLang">字幕</span>
                      <div class="video-sublang-switch" data-ref="videoSubLangSwitch">
                        <button type="button" class="active" data-vsublang="bi">双语</button>
                        <button type="button" data-vsublang="zh">中文</button>
                        <button type="button" data-vsublang="en">EN</button>
                      </div>
                    </div>
                    <div class="video-voice-group">
                      <span data-ref="lblVideoVoice">音色</span>
                      <select class="video-voice-select" data-ref="videoVoiceSelect" aria-label="Voiceover voice">
                        <option value="male_calm">沉稳男声（云希）</option>
                        <option value="female_warm">知性女声（晓晓）</option>
                        <option value="male_anchor">播音男声（云扬）</option>
                        <option value="female_bright">轻快女声（晓伊）</option>
                      </select>
                    </div>
                  </div>
                </div>

                <div class="video-shell">
                  <div class="video-stage" data-ref="vStage"></div>
                </div>

                <div class="video-gen-bar hidden" data-ref="videoGenBar">
                  <span data-ref="videoGenMsg"></span>
                  <div style="display:inline-flex;align-items:center;gap:8px;flex-wrap:wrap;">
                    <button type="button" class="btn-primary hidden" data-ref="btnDlMp4Ready" data-action="download-mp4" style="padding:6px 14px;font-size:12.5px;">下载 MP4</button>
                    <button type="button" class="btn-outline hidden" data-ref="btnGenVideo" data-action="generate-video" style="padding:6px 12px;font-size:12px;">重新生成 MP4</button>
                  </div>
                </div>

                <div class="vp-actions" style="margin-top:4px;justify-content:space-between;">
                  <div style="display:inline-flex;align-items:center;gap:10px;flex-wrap:wrap;">
                    <button type="button" class="btn-primary" data-ref="btnVidShareX" data-open-share="x" data-share-pub="video">转发到 X</button>
                    <button type="button" class="btn-outline xhs" data-ref="btnVidShareXhs" data-open-share="xhs" data-share-pub="video">转发到小红书</button>
                  </div>
                  <div class="sce-btns">
                    <button type="button" class="sce-btn" data-export-card="xhs_cover" data-ref="btnVideoCardXhs">小红书 3:4 封面</button>
                    <button type="button" class="sce-btn" data-export-card="x_summary" data-ref="btnVideoCardXSummary">X 16:9 社论图</button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        <!-- Tab 2: Full Report (6-Section Structured Editorial Report) -->
        <section class="hidden" data-ref="tab-report">
          <div class="report-layout">
            <aside class="report-toc">
              <div class="toc-label" data-ref="tocLabel">报告目录</div>
              <div data-ref="tocLinks" style="display:flex;flex-direction:column;gap:2px;"></div>
              <div class="toc-actions">
                <button type="button" class="toc-act-btn" data-ref="btnCopyMd" data-action="copy-md">复制 Markdown</button>
                <button type="button" class="toc-act-btn muted" data-ref="btnPrintPdf" data-action="download-pdf">下载 / 打印 PDF</button>
              </div>
            </aside>
            <article class="report-paper" data-ref="reportPaper"></article>
          </div>
        </section>

        <!-- Tab 3: Interactive Roundtable Debate -->
        <section class="hidden" data-ref="tab-debate">
          <div class="debate-layout">
            <div>
              <div class="debate-filter-bar" data-ref="debateFilterBar">
                <button type="button" class="df-tab active" data-df="all" data-ref="df-all">全部发言</button>
                <button type="button" class="df-tab" data-df="bull" data-ref="df-bull">受益 / 支持</button>
                <button type="button" class="df-tab" data-df="neutral" data-ref="df-neutral">中立 / 观察</button>
                <button type="button" class="df-tab" data-df="bear" data-ref="df-bear">受损 / 反对</button>
              </div>
              <div class="debate-stream" data-ref="debateList"></div>
            </div>

            <aside class="debate-side" data-ref="debateSide"></aside>
          </div>
        </section>

        <!-- Tab 4: 200-Agent Replay Arena -->
        <section class="hidden" data-ref="tab-replay">
          <div class="replay-arena">
            <div class="arena-card">
              <div class="arena-head">
                <span class="arena-phase num" data-ref="arenaPhase">Round 1 / 6</span>
                <div class="arena-stats num" data-ref="arenaStats">200 Agents</div>
              </div>
              <div class="arena-canvas-wrap">
                <canvas class="arena-canvas" data-ref="arenaCanvas"></canvas>
                <div class="agent-inspector" data-ref="agentInspector">点击或悬停任意小点，查看 TA 的互动关系</div>
              </div>
              <div class="arena-ctrl-bar">
                <div class="arena-btns">
                  <button type="button" class="arena-play-btn" data-ref="replayPlayBtn" data-action="arena-play">▶ 播放</button>
                  <button type="button" class="arena-icon-btn" data-action="arena-reset" title="Restart">↺</button>
                  <button type="button" class="arena-icon-btn num" data-ref="speedBtn" data-action="arena-speed">1×</button>
                </div>
                <div class="arena-scrub-wrap">
                  <input type="range" class="arena-range" data-ref="arenaScrub" min="0" max="5" step="0.01" value="0" />
                  <div class="arena-ticks" data-ref="arenaTicks"></div>
                </div>
                <div class="arena-metric-readout num" data-ref="arenaReadout">0%</div>
              </div>
            </div>

            <aside class="feed-card">
              <div class="feed-chart-box">
                <div class="feed-chart-head">
                  <span class="feed-chart-val num" data-ref="feedBigVal">0%</span>
                  <span class="feed-chart-lbl" data-ref="feedBigLbl">实时趋势</span>
                </div>
                <div data-ref="feedMiniSvg"></div>
              </div>
              <div class="feed-list" data-ref="feedList"></div>
            </aside>
          </div>
        </section>
      </div>
    </main>

    <!-- One-Click Share Modal -->
    <div class="share-modal-backdrop hidden" data-ref="shareModal">
      <div class="share-modal" role="dialog" aria-modal="true" aria-labelledby="v2SmTitle">
        <div class="sm-head">
          <h3 class="sm-title" id="v2SmTitle" data-ref="smTitle">转发到 X (Twitter)</h3>
          <div class="sm-head-right">
            <div class="sm-plat-switch">
              <button type="button" class="active" data-ref="smPlatX" data-share-plat="x">X (Twitter)</button>
              <button type="button" data-ref="smPlatXhs" data-share-plat="xhs">小红书</button>
            </div>
            <button type="button" class="sm-close" data-action="close-share-modal" aria-label="Close">×</button>
          </div>
        </div>

        <div class="sm-grid">
          <div class="sm-col">
            <div class="sm-field-lbl">
              <span data-ref="smTextLbl">已自动填充文案（可编辑）</span>
              <span class="num" data-ref="smCharCount">0</span>
            </div>
            <textarea class="sm-textarea" data-ref="shareModalText"></textarea>
            <p class="sm-tip-note" data-ref="smImgTip"></p>
          </div>

          <div class="sm-col">
            <div class="sm-field-lbl">
              <span data-ref="smImgLbl">已自动生成 4:5 结论图</span>
              <span class="num">1080×1350</span>
            </div>
            <div class="sm-img-card">
              <img data-ref="shareModalImg" alt="Verdict Poster" />
              <div class="sm-img-foot">
                <span data-ref="smCardExportsLbl">社媒高清配图</span>
                <span class="num">4:5 PNG</span>
              </div>
            </div>
            <div class="sm-dl-grid" data-ref="smDlGrid"></div>
          </div>
        </div>

        <div class="sm-foot">
          <button type="button" class="btn-text" data-ref="smCancelBtn" data-action="close-share-modal">取消</button>
          <button type="button" class="btn-primary" data-ref="smGoBtn" data-action="go-publish-platform">去 X 发推 ↗</button>
        </div>
      </div>
    </div>

    <div class="toast" data-ref="toast"></div>
  `;

  // Scoped ref helper
  const q = (ref) => root.querySelector(`[data-ref="${ref}"]`);

  const LANG_STORAGE_KEY = 'loka_ui_lang';
  const GEO_CACHE_KEY = 'loka_geo_lang';
  const getSavedManualLang = () => {
    try {
      const v = localStorage.getItem(LANG_STORAGE_KEY);
      return (v === 'zh' || v === 'en') ? v : null;
    } catch {
      return null;
    }
  };
  const getCachedGeoLang = () => {
    try {
      const v = sessionStorage.getItem(GEO_CACHE_KEY);
      return (v === 'zh' || v === 'en') ? v : null;
    } catch {
      return null;
    }
  };
  const initialLang = getSavedManualLang() || getCachedGeoLang() || 'zh';

  // Internal state
  const state = {
    uiLang: initialLang,
    geoLangChecked: Boolean(getSavedManualLang()),
    screen: 1,
    scope: 'personal',
    inputMode: 'slots',
    rawNlPrompt: '',
    nlRuleKey: '',
    parsingNl: false,
    blueprint: null,
    aiBlueprint: null,
    currentQuestion: '',
    agents: 100,
    rounds: 6,
    topicBatchIdx: 0,
    slots: { ...CASES[1].slots },
    extraPlans: [],
    seed: '',
    seedBadge: '',
    // Real attached context texts (combined into docText sent to backend)
    docTexts: [],
    orgContexts: [],
    remixedFrom: null,
    cat: 'all',
    plazaRealCases: [],
    comparisonOrigin: null,
    plazaActivity: [],
    active: CASES[1],
    // Screen 2 dynamic topic analysis
    analyzingTopic: false,
    analyzedInsts: null,
    analyzedCohorts: null,
    topicAnalysis: null,
    customCohorts: [],
    selectedRole: null,
    tier: 'std',
    ratio: '9:16',
    subLang: 'bi',
    videoVoice: 'male_calm',
    fromRun: false,
    // Running simulation state
    isSimRunning: false,
    activeRunId: null,
    pollAbort: null,
    // Screen 3 state
    rTab: 'verdict',
    pubType: 'posts',
    sharePlat: 'x',
    sharePubType: 'posts',
    shareTextTouched: false,
    copyTab: 'x',
    vRatio: '9:16',
    vScene: 0,
    vSec: 0,
    vPlaying: false,
    vTimer: null,
    realVideoUrl: null,
    realVideoBlobUrl: null,
    realVideoStatus: null,
    realVideoLoading: false,
    loadingProjectId: null,
    videoPollTimer: null,
    bonusPicked: {},
    bonusCustomQuotes: [],
    debateFilter: 'all',
    debateLikes: {},
    debateExtras: [],
    quoteHistories: {},
    panelHistory: [],
    sensValue: 0,
    likedIds: {},
    tickerIdx: 0,
    tickerTimer: null,
    userMenuOpen: false,
  };

  function tr(k) {
    return I18N[state.uiLang][k];
  }

  function scCopy() {
    return SCOPE_COPY[state.uiLang];
  }

  function lc(c) {
    const view = localizeCase(c, state.uiLang);
    if (!view?._isReal) return view;
    return {
      ...view,
      insight: stripMdHeadingPrefix(view.historical_warning || view.insight),
      bars: isConditional(view.metric) ? [] : view.bars,
    };
  }

  function allCases() {
    return [...state.plazaRealCases, ...CASES];
  }

  function findCaseById(id) {
    return allCases().find(c => c.id === id || c.projectId === id);
  }

  function buildCombinedDocText() {
    const chunks = [];
    (state.docTexts || []).forEach(item => {
      if (item && item.text && item.text.trim()) {
        const hdr = item.label ? `[${item.source || 'Source'}: ${item.label}]\n` : '';
        chunks.push(`${hdr}${item.text.trim()}`);
      }
    });
    if (state.scope === 'org') {
      (state.orgContexts || []).forEach(it => {
        if (it && it.text && it.text.trim()) {
          chunks.push(`[${it.source || it.type || 'Context'}: ${it.label}]\n${it.text.trim()}`);
        } else if (it && it.label) {
          chunks.push(`[Context] ${it.label}`);
        }
      });
    }
    return chunks.join('\n\n---\n\n').slice(0, 20000);
  }

  // Toast
  let toastTimer = null;
  function toast(msg) {
    const el = q('toast');
    if (!el) return;
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove('show'), 2400);
  }

  // Instantiate 200-agent arena
  const arena = createV2Arena({
    canvas: q('arenaCanvas'),
    inspector: q('agentInspector'),
    phase: q('arenaPhase'),
    stats: q('arenaStats'),
    playBtn: q('replayPlayBtn'),
    speedBtn: q('speedBtn'),
    scrub: q('arenaScrub'),
    ticks: q('arenaTicks'),
    readout: q('arenaReadout'),
    feedBigVal: q('feedBigVal'),
    feedBigLbl: q('feedBigLbl'),
    feedMiniSvg: q('feedMiniSvg'),
    feedList: q('feedList'),
    tabEl: q('tab-replay'),
    screenEl: q('screen3'),
  }, () => state.uiLang);

  /* ================= AUTH TOPBAR (Clean V2: extra links live inside avatar dropdown) ================= */
  function renderAuthBar() {
    const wrap = q('authWrap');
    if (!wrap) return;
    if (isLoggedIn()) {
      const disp = getUserDisplay(getUser());
      wrap.innerHTML = `
        <button type="button" class="v2-user-pill" data-action="toggle-user-menu" title="${esc(disp.title)}">
          <span class="v2-user-av">${esc(disp.avatarChar)}</span>
          <span class="v2-user-name">${esc(disp.label)}</span>
          <span class="v2-user-caret">▾</span>
        </button>
        <div class="v2-user-menu ${state.userMenuOpen ? '' : 'hidden'}" data-ref="userMenu">
          ${onResearch ? `<button type="button" class="v2-user-menu-item" data-action="nav-research">${esc(tr('navResearch'))}</button>` : ''}
          ${onDashboard ? `<button type="button" class="v2-user-menu-item" data-action="nav-dashboard">${esc(tr('navMyRuns'))}</button>` : ''}
          ${onLegacy ? `<button type="button" class="v2-user-menu-item" data-action="nav-legacy">${esc(tr('navClassic'))}</button>` : ''}
          <button type="button" class="v2-user-menu-item danger" data-action="do-logout">${esc(tr('signOut'))}</button>
        </div>
      `;
    } else {
      wrap.innerHTML = `<button type="button" class="v2-auth-btn" data-action="open-login">${esc(tr('signIn'))}</button>`;
    }
  }

  /* ================= MAD-LIBS 3-SCOPE ENGINE + DOM-MEASURED sizeSlot ================= */
  function sizeSlot(el) {
    if (!el) return;
    const v = el.value || el.placeholder || '';
    if (!window._slotMeasureEl) {
      const s = document.createElement('span');
      s.style.cssText = 'position:fixed;left:-9999px;top:-9999px;visibility:hidden;white-space:pre;pointer-events:none;';
      document.body.appendChild(s);
      window._slotMeasureEl = s;
    }
    const cs = getComputedStyle(el);
    const m = window._slotMeasureEl;
    m.style.fontFamily = cs.fontFamily;
    m.style.fontSize = cs.fontSize;
    m.style.fontWeight = cs.fontWeight;
    m.style.letterSpacing = cs.letterSpacing;
    m.textContent = v;
    const measured = Math.ceil(m.getBoundingClientRect().width);
    if (measured > 0) {
      el.style.width = `${Math.max(66, Math.min(560, measured + 16))}px`;
    } else {
      const w = [...v].reduce((a, ch) => a + (ch.charCodeAt(0) > 127 ? 1.0 : 0.52), 0);
      el.style.width = `${Math.max(66, Math.min(480, Math.round(w * 17.6) + 12))}px`;
    }
  }

  function renderExtraPlans() {
    const wrap = q('extraPlansWrap');
    const addBtn = q('btnAddPlan');
    if (!wrap) return;
    const sc = scCopy();
    const isOrg = state.scope === 'org';
    if (!isOrg) {
      wrap.innerHTML = '';
      addBtn?.classList.add('hidden');
      return;
    }
    wrap.innerHTML = (state.extraPlans || []).map((val, i) => {
      const letter = String.fromCharCode(67 + i);
      return `
        <span class="ml-txt">${esc(sc.orPlan)} ${letter}</span>
        <span class="slot" data-slot="extra-${i}">
          <input class="slot-input${(val || '').trim() ? '' : ' empty'}" data-ref="in-extra-${i}" data-extra-input="${i}" type="text" value="${esc(val || '')}" placeholder="${esc(sc.planPh)}" />
          <div class="popover hidden" data-ref="pop-extra-${i}"></div>
        </span>
        <button type="button" class="plan-del-btn" data-remove-extra="${i}" title="Remove">×</button>`;
    }).join('');
    (state.extraPlans || []).forEach((_, i) => {
      const el = q(`in-extra-${i}`);
      if (el) sizeSlot(el);
    });
    if (addBtn) {
      addBtn.textContent = sc.addPlan;
      addBtn.classList.toggle('hidden', state.extraPlans.length >= 2);
    }
  }

  function applyMadlibsLayout(scope) {
    const l1 = q('mlLine1');
    const l2 = q('mlLine2');
    const l3 = q('mlLine3');
    const mlIf = q('mlIf');
    const mlComma = q('mlComma');
    const mlPredict = q('mlPredict');
    const mlVs = q('mlVs');
    const mlPathBLbl = q('mlPathBLbl');
    const mlOf = q('mlOf');
    const mlIn = q('mlIn');
    const mlEnd = q('mlEnd');
    const sEvent = q('slot-event');
    const sTarget = q('slot-target');
    const sPathB = q('slot-pathB');
    const sMetric = q('slot-metric');
    const sHorizon = q('slot-horizon');
    const extraWrap = q('extraPlansWrap');
    const addBtn = q('btnAddPlan');
    if (!l1 || !l2 || !l3 || !sEvent || !sTarget || !sPathB || !sMetric || !sHorizon) return;

    let mlLine3Lead = q('mlLine3Lead');
    if (!mlLine3Lead) {
      mlLine3Lead = document.createElement('span');
      mlLine3Lead.className = 'ml-txt';
      mlLine3Lead.dataset.ref = 'mlLine3Lead';
    }

    const d = I18N[state.uiLang];
    const setPh = (ref, v) => { const el = q(ref); if (el) el.placeholder = v; };
    const en = state.uiLang === 'en';

    if (scope === 'org') {
      l3.classList.remove('hidden');
      mlVs.classList.remove('hidden');
      mlPathBLbl.classList.remove('hidden');
      sPathB.classList.remove('hidden');
      mlLine3Lead.classList.remove('hidden');
      if (en) {
        mlIf.textContent = 'My project goal is';
        mlComma.textContent = ',';
        mlPredict.textContent = 'if we run Plan A';
        mlVs.textContent = 'or';
        mlPathBLbl.textContent = 'Plan B';
        mlOf.textContent = ',';
        mlLine3Lead.textContent = 'predict';
        mlIn.textContent = 'in';
        mlEnd.textContent = '?';
        setPh('in-event', 'project goal');
        setPh('in-target', 'first path');
        setPh('in-pathB', 'alternative path');
        setPh('in-metric', 'key metric');
        setPh('in-horizon', 'horizon');
      } else {
        mlIf.textContent = '我的项目目标是';
        mlComma.textContent = '，';
        mlPredict.textContent = '如果用方案 A';
        mlVs.textContent = '或';
        mlPathBLbl.textContent = '方案 B';
        mlOf.textContent = '，';
        mlLine3Lead.textContent = '预测';
        mlIn.textContent = '在';
        mlEnd.textContent = '后会怎样？';
        setPh('in-event', '项目目标');
        setPh('in-target', '第一条方案');
        setPh('in-pathB', '对比方案');
        setPh('in-metric', '核心指标');
        setPh('in-horizon', '时间');
      }
      l1.replaceChildren(mlIf, sEvent, mlComma);
      l2.replaceChildren(mlPredict, sTarget, mlVs, mlPathBLbl, sPathB, ...(extraWrap ? [extraWrap] : []), ...(addBtn ? [addBtn] : []), mlOf);
      l3.replaceChildren(mlLine3Lead, sMetric, mlIn, sHorizon, mlEnd);
      mlVs.className = 'ml-txt';
      renderExtraPlans();
    } else {
      l3.classList.add('hidden');
      mlVs.classList.add('hidden');
      mlPathBLbl.classList.add('hidden');
      sPathB.classList.add('hidden');
      mlLine3Lead.classList.add('hidden');
      mlVs.className = 'ml-vs hidden';
      mlIf.textContent = d.mlIf;
      mlComma.textContent = d.mlComma;
      mlPredict.textContent = d.mlPredict;
      mlOf.textContent = d.mlOf;
      mlIn.textContent = d.mlIn;
      mlEnd.textContent = d.mlEnd;
      setPh('in-event', d.phEvent);
      setPh('in-target', d.phTarget);
      setPh('in-metric', d.phMetric);
      setPh('in-horizon', d.phHorizon);
      l1.replaceChildren(mlIf, sEvent, mlComma);
      l2.replaceChildren(mlPredict, sTarget, mlOf, sMetric, mlIn, sHorizon, mlEnd);
      l3.replaceChildren(mlVs, mlPathBLbl, sPathB, ...(extraWrap ? [extraWrap] : []), ...(addBtn ? [addBtn] : []), mlLine3Lead);
      renderExtraPlans();
    }
    if (scope === 'org') q('seedDrawer')?.classList.add('hidden');
  }

  function renderSeedArea() {
    const box = q('seedArea');
    if (!box) return;
    if (state.scope === 'org') {
      const n = (state.orgContexts || []).length;
      const msg = n > 0
        ? (state.uiLang === 'en' ? `${n} context item${n > 1 ? 's' : ''} attached` : `已附加 ${n} 项项目背景`)
        : (state.uiLang === 'en' ? 'Drop PDF / MD / TXT / CSV above for sharper results' : '支持拖拽 PDF / MD / TXT / CSV 到上方');
      box.innerHTML = `<span class="seed-hint-muted">${esc(msg)}</span>`;
      return;
    }
    if (state.seed) {
      const badge = state.seedBadge
        ? `<span class="ctx-source-badge ${esc(state.seedBadge.toLowerCase())}">${esc(state.seedBadge)}</span>`
        : '';
      box.innerHTML = `
        <div class="seed-active">
          ${badge}
          <button type="button" class="seed-action" data-action="toggle-seed-drawer">
            <span>${esc(tr('anchorPrefix'))}${esc(state.seed)}</span>
          </button>
          <button type="button" class="seed-x" data-action="clear-seed" title="Remove">×</button>
        </div>`;
    } else {
      box.innerHTML = `<button type="button" class="seed-action" data-action="toggle-seed-drawer">${esc(tr('addSeed'))}</button>`;
    }
  }

  function renderOrgCtx() {
    const box = q('orgCtx');
    if (!box) return;
    const show = state.scope === 'org';
    box.classList.toggle('hidden', !show);
    if (!show) return;
    const sc = scCopy();
    const setT = (ref, v) => { const el = q(ref); if (el) el.textContent = v; };
    setT('orgCtxTitle', sc.orgCtxTitle);
    setT('btnOrgUpload', sc.orgUpload);
    setT('btnOrgNote', sc.orgNoteBtn);
    setT('btnOrgDemo', sc.orgDemoBtn);
    setT('btnOrgNoteAdd', sc.orgNoteAdd);
    const noteInp = q('orgNoteInput');
    if (noteInp) noteInp.placeholder = sc.orgNotePh;
    const chips = q('orgCtxChips');
    if (chips) {
      chips.innerHTML = (state.orgContexts || []).map((it, i) => {
        const srcBadge = it.source
          ? `<span class="ctx-source-badge ${esc(String(it.source).toLowerCase())}">${esc(it.source)}</span>`
          : `<span>${it.type === 'file' ? '📄' : '🔗'}</span>`;
        const meta = it.meta ? `<span class="ctx-chip-meta">${esc(it.meta)}</span>` : '';
        return `<span class="ctx-chip" title="${esc(it.label)}">${srcBadge}<span class="ctx-chip-txt">${esc(it.label)}</span>${meta}<button type="button" class="ctx-chip-x" data-remove-org-ctx="${i}" aria-label="Remove">×</button></span>`;
      }).join('');
    }
    renderSeedArea();
  }

  function syncSlots(flash = false) {
    ['event', 'target', 'pathB', 'metric', 'horizon'].forEach(k => {
      const el = q(`in-${k}`);
      if (!el) return;
      el.value = state.slots[k] || '';
      el.classList.toggle('empty', !el.value.trim());
      sizeSlot(el);
      if (flash) {
        el.classList.remove('flash');
        void el.offsetWidth;
        el.classList.add('flash');
      }
    });
    renderSeedArea();
  }

  function closePops() {
    root.querySelectorAll('.popover').forEach(p => p.classList.add('hidden'));
  }

  function getPresetsForScope(k) {
    if (state.scope === 'org') return ORG_PRESETS[state.uiLang][k] || [];
    return (state.uiLang === 'en' ? EN_PRESETS : PRESETS)[k] || [];
  }

  function openPop(k) {
    closePops();
    const pop = q(`pop-${k}`);
    if (!pop) return;
    const list = getPresetsForScope(k);
    const tip = `<div class="pop-tip">${esc(scCopy().popTip)}</div>`;
    pop.innerHTML = tip + list.map((txt, i) => (
      `<button type="button" class="pop-opt" data-pop-slot="${k}" data-pop-idx="${i}">${esc(txt)}</button>`
    )).join('');
    pop.classList.remove('hidden');
  }

  function openExtraPlanPop(idx) {
    closePops();
    const pop = q(`pop-extra-${idx}`);
    if (!pop) return;
    const list = ORG_PRESETS[state.uiLang].extraPlans || [];
    const tip = `<div class="pop-tip">${esc(scCopy().popTip)}</div>`;
    pop.innerHTML = tip + list.map((txt, oi) => (
      `<button type="button" class="pop-opt" data-pop-extra="${idx}" data-pop-extra-opt="${oi}">${esc(txt)}</button>`
    )).join('');
    pop.classList.remove('hidden');
  }

  function setScope(scope) {
    if (scope === 'org') scope = 'world';
    if (!['personal', 'world'].includes(scope)) return;
    state.scope = scope;
    state.nlRuleKey = '';
    state.rawNlPrompt = '';
    state.blueprint = null;
    state.aiBlueprint = null;
    state.currentQuestion = '';
    state.topicBatchIdx = 0;
    state.extraPlans = [];
    root.querySelectorAll('[data-ref="scopeTabs"] .scope-btn').forEach(b => {
      b.classList.toggle('active', b.dataset.scope === scope);
    });
    const raw = CASES.find(c => c.id === SCOPE_DEFAULT_CASE[scope]) || CASES[0];
    const c = lc(raw);
    state.active = raw;
    state.slots = { ...c.slots };
    const hasCustomAttachment = (Array.isArray(state.docTexts) && state.docTexts.length > 0) || Boolean(state.seedBadge);
    if (!hasCustomAttachment) {
      state.seed = scope === 'personal' ? '' : (c.seed || '');
      state.seedBadge = '';
    }
    state.remixedFrom = null;
    applyMadlibsLayout(scope);
    renderOrgCtx();
    syncSlots(true);
    renderTopicRecs();
    renderNlChips();
  }

  /* ---- v22 Dual-Track Input (Structured Slots + Natural Language Smart Parse) ---- */
  function setInputMode(mode) {
    state.inputMode = mode === 'nl' ? 'nl' : 'slots';
    const isNl = state.inputMode === 'nl';
    q('modeBtn-slots')?.classList.toggle('active', !isNl);
    q('modeBtn-nl')?.classList.toggle('active', isNl);
    q('nlBox')?.classList.toggle('hidden', !isNl);
    q('slotsWrap')?.classList.toggle('hidden', isNl);
    if (isNl) {
      renderNlChips();
      const ta = q('nlInput');
      if (ta) setTimeout(() => ta.focus(), 40);
    }
  }

  function renderNlChips() {
    const box = q('nlChips');
    if (!box) return;
    const list = (NL_EXAMPLES[state.scope] || NL_EXAMPLES.personal)[state.uiLang] || [];
    box.innerHTML = list.map((txt, idx) => (
      `<button type="button" class="nl-chip" data-nl-example="${idx}">${esc(txt)}</button>`
    )).join('');
  }

  function pickNlExample(idx) {
    const list = (NL_EXAMPLES[state.scope] || NL_EXAMPLES.personal)[state.uiLang] || [];
    const txt = list[idx] || '';
    const ta = q('nlInput');
    if (ta) ta.value = txt;
  }

  async function parseNaturalInput(forcedText) {
    if (state.parsingNl) return;
    const ta = q('nlInput');
    const raw = String(forcedText != null ? forcedText : (ta ? ta.value : '')).trim();
    const isEn = state.uiLang === 'en';
    if (!raw) {
      toast(isEn ? 'Type a topic or click an example chip first' : '先输入一句关心的话题，或点下方示例');
      if (ta) ta.focus();
      return;
    }
    state.rawNlPrompt = raw;
    if (!(state.docTexts && state.docTexts.length)) {
      state.seed = '';
      state.seedBadge = '';
    }
    const hit = NL_PARSE_RULES.find(r => r.re.test(raw));
    let usedAi = false;

    const applyScopeUi = (targetScope) => {
      if (targetScope !== 'personal' && targetScope !== 'world') return;
      if (state.scope !== targetScope) {
        state.scope = targetScope;
        root.querySelectorAll('[data-ref="scopeTabs"] .scope-btn').forEach(b => b.classList.toggle('active', b.dataset.scope === targetScope));
        applyMadlibsLayout(targetScope);
        renderOrgCtx();
        renderTopicRecs();
      }
    };

    const applyLocalRegexParse = () => {
      const horMatch = raw.match(/(\d+\s*(?:小时|天|周|个月|月|年|hours?|hrs?|days?|weeks?|months?|years?))/i);
      const parts = raw.split(/还是|vs|VS|or|或者/);
      const ev = raw.replace(/[？?。!！]+$/, '').slice(0, 80);
      const tgt = parts.length > 1
        ? `${parts[0].trim().slice(-12)} vs ${parts[1].replace(/[？?。!！]+$/, '').trim().slice(0, 14)}`
        : (isEn ? 'two key competing options' : '核心方案 A vs B');
      state.slots = {
        ...state.slots,
        event: ev,
        target: tgt,
        metric: isEn ? 'net outcome & win odds' : '净收益与胜率对比',
        horizon: horMatch ? horMatch[1] : (isEn ? '12 months' : '12 个月'),
      };
    };

    if (hit) {
      state.nlRuleKey = hit.key;
      const targetScope = hit.scope === 'org' ? 'world' : hit.scope;
      applyScopeUi(targetScope);
      const rawCase = CASES.find(c => c.id === hit.caseId) || state.active;
      if (rawCase) state.active = rawCase;
      const payload = { ...(isEn ? hit.en : hit.zh) };
      if (payload.pathB) {
        payload.target = `${payload.target} vs ${payload.pathB}`;
        delete payload.pathB;
      }
      state.slots = { ...state.slots, ...payload };
    } else {
      state.nlRuleKey = '';
      if (isLoggedIn()) {
        const btn = q('btnNlParse');
        state.parsingNl = true;
        if (btn) {
          btn.disabled = true;
          btn.textContent = isEn ? 'Parsing…' : '正在 AI 拆解…';
        }
        try {
          const parsed = await parseNaturalQuestionApi(raw, state.uiLang);
          if (parsed && parsed.slots && typeof parsed.slots === 'object') {
            if (parsed.scope === 'personal' || parsed.scope === 'world') {
              applyScopeUi(parsed.scope);
            }
            applyLocalRegexParse();
            state.slots = {
              ...state.slots,
              event: String(parsed.slots.event || '').trim() || state.slots.event,
              target: String(parsed.slots.target || '').trim() || state.slots.target,
              metric: String(parsed.slots.metric || '').trim() || state.slots.metric,
              horizon: String(parsed.slots.horizon || '').trim() || state.slots.horizon,
            };
            usedAi = true;
          } else {
            applyLocalRegexParse();
          }
        } catch (err) {
          console.warn('[v2] parseNaturalQuestionApi fallback:', err);
          applyLocalRegexParse();
        } finally {
          state.parsingNl = false;
          if (btn) {
            btn.disabled = false;
            btn.textContent = state.uiLang === 'en' ? 'Smart-fill slots →' : '智能拆解填入 →';
          }
        }
      } else {
        applyLocalRegexParse();
      }
    }
    state.blueprint = null;
    state.aiBlueprint = null;
    state.currentQuestion = '';
    setInputMode('slots');
    syncSlots(true);
    toast(usedAi
      ? (isEn
          ? 'AI-parsed into slots — click "Build Simulation Plan →" to draft your blueprint'
          : '已通过 AI 拆解填入，点「生成推演方案 →」生成专属实验单')
      : (isEn
          ? 'Parsed into slots — click "Build Simulation Plan →" to review audience & numbers'
          : '已智能拆解填入，点「生成推演方案 →」查看人群与前提'));
  }

  function syncDualInputI18n() {
    const isEn = state.uiLang === 'en';
    const setT = (ref, v) => { const el = q(ref); if (el) el.textContent = v; };
    const setPh = (ref, v) => { const el = q(ref); if (el) el.placeholder = v; };
    setT('modeBtn-slots', isEn ? 'Structured' : '精准填空');
    setT('modeBtn-nl', isEn ? 'Say it' : '说一句');
    setT('composerHeadHint', isEn
      ? 'Next step auto-drafts audience, numbers & questions'
      : '下一步自动配好模拟人群、数字前提与考题');
    setPh('nlInput', isEn
      ? 'Type any question in plain English (broad is fine), e.g. Can I make money on a $5K AI side hustle?'
      : '直接说一句你关心的话题（哪怕很宽泛），比如：我拿 3 万兼职做 AI 副业能赚到钱吗？');
    setT('nlHint', isEn
      ? 'Auto-splits your question into structured slots to draft a full test plan'
      : '自动拆解进精准填空，下一步生成可修改的推演实验单');
    setT('btnNlParse', isEn ? 'Smart-fill slots →' : '智能拆解填入 →');
    renderNlChips();
  }

  function renderTopicRecs() {
    const grid = q('topicGrid');
    if (!grid) return;
    const sc = scCopy();
    const lbl = q('topicLabel');
    const btn = q('btnRefreshTopic');
    if (lbl) lbl.textContent = sc.topicLabel;
    if (btn) btn.textContent = sc.topicRefresh;
    const pool = (TOPIC_POOL[state.scope] || TOPIC_POOL.personal)[state.uiLang];
    const batch = pool[state.topicBatchIdx % pool.length];
    grid.innerHTML = batch.map((it, i) => `
      <button type="button" class="topic-card" data-pick-topic="${i}">
        <span class="topic-q">${esc(it.q)}</span>
        <span class="topic-arrow">↗</span>
      </button>
    `).join('');
  }

  function pickTopic(i) {
    const pool = (TOPIC_POOL[state.scope] || TOPIC_POOL.personal)[state.uiLang];
    const item = pool[state.topicBatchIdx % pool.length][i];
    if (!item) return;
    const raw = CASES.find(c => c.id === item.caseId) || CASES[0];
    state.nlRuleKey = '';
    state.rawNlPrompt = '';
    state.blueprint = null;
    state.aiBlueprint = null;
    state.currentQuestion = '';
    state.active = raw;
    state.slots = { ...item.slots };
    state.extraPlans = [];
    state.seed = item.seed || '';
    state.seedBadge = '';
    state.remixedFrom = null;
    setInputMode('slots');
    renderExtraPlans();
    syncSlots(true);
    window.scrollTo({ top: 0, behavior: 'smooth' });
    toast(scCopy().topicToast);
  }

  function renderSeedPresets() {
    const spEl = q('seedPresetList');
    if (!spEl) return;
    const list = state.uiLang === 'en' ? EN_SEEDS : SEEDS;
    spEl.innerHTML = list.map((s, i) => (
      `<button type="button" class="seed-preset-link" data-pick-seed="${i}">${esc(s.label)}</button>`
    )).join('');
  }

  /* ---- Real File Upload & Real URL / X / Polymarket Extraction (Both OrgCtx & Seed Drawer) ---- */
  async function handleSeedFileUpload(file) {
    if (!file) return;
    if (!isLoggedIn()) {
      openLoginModal();
      toast(tr('loginRequiredRun'));
      return;
    }
    const hint = q('seedUploadHint');
    if (hint) hint.textContent = `${tr('uploadingDoc')} (${file.name})`;
    try {
      const data = await uploadSeedDocument(file);
      const label = `${data.filename} (${Math.max(1, Math.round((data.length || 0) / 1000))}k chars)`;
      state.docTexts.push({ source: 'PDF', label: data.filename, text: data.text || '' });
      state.seed = label;
      state.seedBadge = String(data.format || 'DOC').toUpperCase().slice(0, 6);
      q('seedDrawer')?.classList.add('hidden');
      renderSeedArea();
      toast(`${tr('anchorPrefix')}${data.filename}`);
    } catch (err) {
      toast(`${tr('uploadFailed')}: ${err.message || err}`);
    } finally {
      if (hint) hint.textContent = tr('uploadHint');
      const fi = q('seedFileInput');
      if (fi) fi.value = '';
    }
  }

  async function handleOrgFilesUpload(fileList) {
    if (!fileList || !fileList.length) return;
    if (!isLoggedIn()) {
      openLoginModal();
      toast(tr('loginRequiredRun'));
      return;
    }
    const arr = Array.from(fileList);
    for (const file of arr) {
      toast(`${tr('uploadingDoc')} (${file.name})`);
      try {
        const data = await uploadSeedDocument(file);
        const charsK = Math.max(1, Math.round((data.length || 0) / 1000));
        state.orgContexts.push({
          type: 'file',
          source: String(data.format || 'PDF').toUpperCase().slice(0, 6),
          label: data.filename,
          meta: `${formatBytes(file.size)} · ${charsK}k chars`,
          text: data.text || '',
        });
        renderOrgCtx();
        toast(scCopy().orgCtxAdded(data.filename));
      } catch (err) {
        toast(`${tr('uploadFailed')}: ${err.message || err}`);
      }
    }
  }

  async function handleAttachSeedUrl() {
    const inp = q('seedUrl');
    const v = (inp ? inp.value : '').trim();
    if (!v) return;
    if (looksLikeUrl(v)) {
      if (!isLoggedIn()) {
        openLoginModal();
        toast(tr('loginRequiredUrl'));
        return;
      }
      const btn = q('btnAttachUrl');
      if (btn) { btn.disabled = true; btn.textContent = '…'; }
      toast(tr('extractingUrl'));
      try {
        const data = await extractUrlContent(normalizeUrlInput(v));
        const shortTitle = data.title.length > 48 ? `${data.title.slice(0, 48)}…` : data.title;
        state.docTexts.push({ source: data.source, label: data.title, text: data.text });
        state.seed = shortTitle;
        state.seedBadge = data.source;
        if (inp) inp.value = '';
        q('seedDrawer')?.classList.add('hidden');
        renderSeedArea();
        toast(`${data.source}: ${shortTitle}`);
      } catch (err) {
        toast(`${tr('urlExtractFailed')}: ${err.message || err}`);
      } finally {
        if (btn) { btn.disabled = false; btn.textContent = tr('attach'); }
      }
      return;
    }
    // Plain-text reality note
    const shortLabel = v.length > 44 ? `${v.slice(0, 44)}…` : v;
    state.docTexts.push({ source: 'Note', label: shortLabel, text: v });
    state.seed = shortLabel;
    state.seedBadge = 'Note';
    if (inp) inp.value = '';
    q('seedDrawer')?.classList.add('hidden');
    renderSeedArea();
    toast(tr('toastLink'));
  }

  async function handleAddOrgNoteOrUrl() {
    const inp = q('orgNoteInput');
    if (!inp) return;
    const v = inp.value.trim();
    if (!v) return;

    if (looksLikeUrl(v)) {
      if (!isLoggedIn()) {
        openLoginModal();
        toast(tr('loginRequiredUrl'));
        return;
      }
      const btn = q('btnOrgNoteAdd');
      if (btn) { btn.disabled = true; btn.textContent = '…'; }
      toast(tr('extractingUrl'));
      try {
        const data = await extractUrlContent(normalizeUrlInput(v));
        const shortTitle = data.title.length > 56 ? `${data.title.slice(0, 56)}…` : data.title;
        const charsK = Math.max(1, Math.round((data.length || 0) / 1000));
        state.orgContexts.push({
          type: 'url',
          source: data.source,
          label: shortTitle,
          meta: `${charsK}k chars`,
          text: data.text,
        });
        inp.value = '';
        q('orgNoteRow')?.classList.add('hidden');
        renderOrgCtx();
        toast(`${data.source}: ${shortTitle}`);
      } catch (err) {
        toast(`${tr('urlExtractFailed')}: ${err.message || err}`);
      } finally {
        if (btn) { btn.disabled = false; btn.textContent = scCopy().orgNoteAdd; }
      }
      return;
    }

    const label = v.length > 60 ? `${v.slice(0, 60)}…` : v;
    state.orgContexts.push({ type: 'note', source: 'Note', label, meta: '', text: v });
    inp.value = '';
    q('orgNoteRow')?.classList.add('hidden');
    renderOrgCtx();
    toast(scCopy().orgCtxAdded(label));
  }

  /* ================= SCREEN NAVIGATION ================= */
  function stopStoryboardPlay() {
    state.vPlaying = false;
    clearInterval(state.vTimer);
    state.vTimer = null;
    const b = q('playBtn');
    if (b) b.textContent = '▶';
  }

  function stopVideoPoll() {
    clearTimeout(state.videoPollTimer);
    state.videoPollTimer = null;
  }

  function revokeVideoBlob() {
    if (state.realVideoBlobUrl) {
      try { URL.revokeObjectURL(state.realVideoBlobUrl); } catch {}
      state.realVideoBlobUrl = null;
    }
  }

  function syncStudioUrl(projectId = null) {
    if (getShareToken()) return;
    try {
      const target = projectId
        ? `#studio?project=${encodeURIComponent(projectId)}`
        : '#studio';
      if (window.location.hash !== target || window.location.search) {
        history.replaceState({ screen: 9 }, '', `${window.location.pathname}${target}`);
      }
    } catch {}
  }

  function goScreen(n) {
    q('runCompare').close();
    const origin = state.comparisonOrigin;
    state.comparisonOrigin = null;
    closeShareModal();
    stopStoryboardPlay();
    stopVideoPoll();
    arena.stop();
    arena.stopLoop();
    state.screen = n;
    [1, 2, 3].forEach(i => q(`screen${i}`)?.classList.toggle('hidden', i !== n));
    q('backLink')?.classList.toggle('hidden', n === 1);
    if (n === 1) {
      q('backLink').textContent = tr('back');
      syncStudioUrl(null);
      renderPlaza();
      if (origin) {
        window.scrollTo({ top: origin.y, behavior: 'instant' });
        const trigger = q('plazaGrid').querySelector(`[data-plaza-group="${CSS.escape(origin.group)}"]`);
        trigger?.focus({ preventScroll: true });
        if (trigger) showRunComparison(origin.group, origin.selected);
        return;
      }
    }
    if (n === 2) renderSandbox();
    if (n === 3) {
      if (state.active && state.active._isReal && state.active.projectId) {
        syncStudioUrl(state.active.projectId);
      }
      renderResult();
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  /* ================= SCREEN 1: PLAZA + REAL ACTIVITY TICKER ================= */
  function renderCatTabs() {
    const el = q('catTabs');
    if (!el) return;
    el.innerHTML = CATS.filter(c => c.id !== 'org').map(c => (
      `<button type="button" class="u-tab ${state.cat === c.id ? 'active' : ''}" data-cat="${c.id}">${esc(tr('cats')[c.id])}</button>`
    )).join('');
  }

  function metricCaption(c) {
    return c.metric ? metricView(c, state.uiLang).caption : tr('kpiVerdict');
  }

  function plazaBar(chart) {
    if (!chart) return '';
    let fill;
    if (chart.type === 'interval') {
      fill = `<span style="left:${chart.from}%;right:${100 - chart.to}%"></span>`;
    } else if (chart.type === 'pair') {
      fill = chart.widths.map(width => `<span><i style="width:${width}%"></i></span>`).join('');
    } else {
      fill = `<span style="width:${chart.pct}%"></span>`;
    }
    return `<div class="tension-bar ${chart.type}" aria-hidden="true">${fill}</div>`;
  }

  function showRunComparison(group, selected) {
    const entry = plazaFeed(state.plazaRealCases, [], state.cat).find(x => x.item.projectId === group);
    if (!entry?.others?.length) return;
    const en = state.uiLang === 'en';
    const dialog = q('runCompare');
    const { rows, common, conditions, explanation, reason } = comparisonView([entry.item, ...entry.others].map(lc), state.uiLang);
    const first = rows[0];
    dialog.dataset.group = group;
    dialog.innerHTML = `
      <div class="run-panel">
        <header>
          <h2 id="runCompareTitle">${en ? 'Compare runs' : '同题对比'}</h2>
          <span>${en ? `${rows.length} runs` : `${rows.length} 次推演`}</span>
          <button type="button" data-close-compare aria-label="${en ? 'Close' : '关闭'}" autofocus>
            <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true"><path d="m5 5 10 10M15 5 5 15" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>
          </button>
        </header>
        <div class="run-list">
          <dl class="run-inputs">
            ${conditions.map(([label, value]) => `<dt>${esc(label)}</dt><dd>${esc(value)}</dd>`).join('')}
          </dl>
          ${common ? `<div class="run-common">
            <span>${esc(first.caption)}</span>
            <div>${en ? `All ${rows.length} runs` : `本组 ${rows.length} 次均为`} <strong class="num ${first.tone}">${esc(first.stat)}</strong></div>
            ${explanation ? `<p>${esc(explanation)}</p>` : ''}
            ${reason ? `<p class="run-limit">${esc(reason)}</p>` : ''}
          </div>` : ''}
          ${rows.map((row, i) => `
            <button type="button" class="run-entry" data-run-id="${esc(row.id)}" title="${en ? 'Open full report' : '查看完整报告'}">
              <span class="run-info">
                <span class="run-details num">${i === 0 ? `<b>${en ? 'Latest' : '最新'}</b> ` : ''}${esc(row.details)}
                  ${row.differences ? `<span class="run-difference">${esc(row.differences)}</span>` : ''}</span>
                <span class="run-title">${esc(row.title)}</span>
                ${common ? '' : `<span class="run-value"><strong class="num ${row.tone}">${esc(row.stat)}</strong> ${esc(row.caption)}</span>`}
                ${!explanation && row.insight ? `<span class="run-value">${esc(row.insight)}</span>` : ''}
              </span>
              <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><path d="m7 4 5 5-5 5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>
            </button>`).join('')}
        </div>
      </div>`;
    dialog.showModal();
    if (selected) dialog.querySelector(`[data-run-id="${CSS.escape(selected)}"]`)?.focus();
  }

  function renderPlaza() {
    const grid = q('plazaGrid');
    if (!grid) return;
    // Wait for the first feed response so late results don't displace a demo.
    const list = state.plazaLoaded
      ? plazaFeed(state.plazaRealCases, CASES, state.cat)
      : [];
    if (!list.length) {
      grid.textContent = state.plazaLoaded
        ? (state.uiLang === 'en' ? 'No public simulations here yet.' : '这里还没有公开推演。')
        : (state.uiLang === 'en' ? 'Loading public simulations…' : '正在加载公开推演…');
      return;
    }
    const en = state.uiLang === 'en';
    grid.innerHTML = list.map(({ item: raw, others }) => {
      const c = lc(raw);
      const liked = !!state.likedIds[c.id];
      const likeCount = (Number(c.likes) || 0) + (liked ? 1 : 0);
      const card = raw._isReal ? plazaCard(c, state.uiLang) : exampleCard(c, state.uiLang);
      const metaLeft = raw._isReal ? `${c.views ?? 0} ${tr('views')}`
        : en ? `${c.views} demo views` : `模拟浏览 ${c.views}`;
      const meta = others?.length ? `<button type="button" class="plaza-compare" data-plaza-group="${esc(raw.projectId)}" aria-haspopup="dialog">
        <svg width="15" height="15" viewBox="0 0 16 16" aria-hidden="true"><path d="m8 1 7 4-7 4-7-4zM1 8l7 4 7-4M1 11l7 4 7-4" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linejoin="round"/></svg>
        ${en ? `Compare ${others.length + 1}` : `对比 ${others.length + 1} 次`}
      </button>` : `<span class="dur num">${card.badge ? `<span class="plaza-demo">${esc(card.badge)}</span>` : ''}${esc(card.meta)}</span>`;
      return `
      <article class="card ${card.tone}" data-open-case="${esc(c.id)}">
        <h3 class="card-q" title="${esc(card.title)}">${esc(card.title)}</h3>
        <div class="card-verdict-row">
          <span class="stat-hero num" title="${esc(card.stat)}">${esc(card.stat)}</span>
          ${meta}
        </div>
        <div class="tension-wrap" title="${esc(card.hint || [card.left, card.right].filter(Boolean).join(' · '))}">
          <div class="tension-labels">
            <span class="left-lbl"><span>${esc(card.left)}</span>${card.leftValue ? esc(card.leftValue) : ''}</span>
            <span><span>${esc(card.right)}</span>${card.rightValue ? esc(card.rightValue) : ''}</span>
          </div>
          ${plazaBar(card.chart)}
        </div>
        <div class="card-foot">
          <span class="crowd-text num">${esc(metaLeft)}</span>
          <div class="card-ops">
            <button type="button" class="like-btn ${liked ? 'liked' : ''} num" data-like-case="${esc(c.id)}">▲ ${likeCount}</button>
            <button type="button" class="remix-link" data-remix-case="${esc(c.id)}">Remix ↗</button>
          </div>
        </div>
      </article>`;
    }).join('');
  }

  function currentTickerList() {
    if (Array.isArray(state.plazaActivity) && state.plazaActivity.length) {
      const items = state.plazaActivity
        .map(it => (state.uiLang === 'en' ? (it.en || it.zh) : (it.zh || it.en)))
        .filter(Boolean);
      if (state.uiLang === 'en') {
        const pureEn = items.filter(s => !/[\u4e00-\u9fff]/.test(s));
        if (pureEn.length) return pureEn;
        return [];
      }
      if (items.length) return items;
    }
    return [];
  }

  function startTicker() {
    clearInterval(state.tickerTimer);
    const el = q('liveTicker');
    const txt = q('liveTickerText');
    if (!el || !txt) return;
    const list = currentTickerList();
    el.classList.toggle('hidden', !list.length);
    if (!list.length) return;
    txt.textContent = list[state.tickerIdx % list.length] || '';
    state.tickerTimer = setInterval(() => {
      el.classList.add('fade');
      setTimeout(() => {
        const curList = currentTickerList();
        if (curList.length) {
          state.tickerIdx = (state.tickerIdx + 1) % curList.length;
          txt.textContent = curList[state.tickerIdx];
        }
        el.classList.remove('fade');
      }, 320);
    }, 4200);
  }

  function stopTicker() {
    clearInterval(state.tickerTimer);
    state.tickerTimer = null;
  }

  function hydratePersistedChatMessages(messages, caseObj) {
    if (!Array.isArray(messages) || !messages.length) return;
    const extras = [];
    for (let i = 0; i < messages.length; i++) {
      const m = messages[i];
      if (!m || m.role !== 'user') continue;
      const next = messages[i + 1];
      if (!next || next.role !== 'assistant') continue;
      const qTxt = String(m.content || '').trim();
      const aTxt = String(next.content || '').trim();
      if (!qTxt || !aTxt) continue;
      const target = m.target || next.target || (state.uiLang === 'en' ? 'Roundtable Panel' : '圆桌联席回应');
      extras.push({
        key: `saved-chat-${i}`,
        name: target,
        role: state.uiLang === 'en' ? 'Saved Q&A' : '历史追问记录',
        round: state.uiLang === 'en' ? 'Saved' : '已存档',
        stance: 'neutral',
        color: '#2563eb',
        isNew: false,
        ref: { name: state.uiLang === 'en' ? 'Moderator' : '主持人追问', text: qTxt.slice(0, 80) },
        text: aTxt,
        likes: Number(caseObj?.debateLikesMap?.[`saved-chat-${i}`]) || 0,
      });
      state.panelHistory.push({ role: 'user', content: qTxt }, { role: 'assistant', content: aTxt });
      i++;
    }
    if (extras.length) {
      state.debateExtras = extras;
    }
  }

  async function openCase(id) {
    const raw = findCaseById(id);
    if (!raw) return;
    state.nlRuleKey = '';
    state.rawNlPrompt = '';
    state.blueprint = null;
    state.aiBlueprint = null;
    state.currentQuestion = '';
    if (raw._isReal && raw.projectId) {
      await openRealProject(raw.projectId, raw.shareToken || null);
      return;
    }
    const c = lc(raw);
    state.active = raw;
    state.slots = { ...c.slots };
    state.seed = c.seed;
    state.seedBadge = '';
    state.docTexts = [];
    state.fromRun = false;
    state.rTab = 'verdict';
    state.pubType = 'posts';
    state.vScene = 0;
    state.vSec = 0;
    state.debateFilter = 'all';
    state.debateExtras = [];
    state.quoteHistories = {};
    state.panelHistory = [];
    state.bonusPicked = {};
    state.bonusCustomQuotes = [];
    state.sensValue = 0;
    state.realVideoUrl = null;
    state.realVideoStatus = null;
    revokeVideoBlob();
    if (state.uiLang === 'en') state.copyTab = 'x';
    goScreen(3);
  }

  async function openRealProject(projectId, shareToken = null, initialTab = 'verdict') {
    if (!projectId) return;
    if (state.loadingProjectId === projectId) return;
    state.loadingProjectId = projectId;
    state.rTab = initialTab;
    state.pubType = 'posts';
    state.vScene = 0;
    state.vSec = 0;
    state.debateFilter = 'all';
    state.debateExtras = [];
    state.quoteHistories = {};
    state.panelHistory = [];
    state.bonusPicked = {};
    state.bonusCustomQuotes = [];
    state.sensValue = 0;
    state.realVideoUrl = null;
    state.realVideoStatus = null;
    state.realVideoLoading = false;
    revokeVideoBlob();

    state.screen = 3;
    [1, 2, 3].forEach(i => q(`screen${i}`)?.classList.toggle('hidden', i !== 3));
    q('backLink')?.classList.remove('hidden');
    q('backLink').textContent = backLabel();
    q('s3Loading')?.classList.remove('hidden');
    const lt = q('s3LoadingText');
    if (lt) lt.textContent = tr('loadingProject');
    q('resultWrap')?.classList.add('hidden');

    try {
      const caseObj = await loadProjectAsV2Case(projectId, shareToken);
      if (state.loadingProjectId !== projectId) return;
      state.active = caseObj;
      state.slots = { ...caseObj.slots };
      state.seed = caseObj.seed;
      state.fromRun = false;

      // Hydrate persisted chat history from bundle or GET /api/project/<id>/chat
      let chatMsgs = Array.isArray(caseObj.chatMessages) ? caseObj.chatMessages : [];
      if (!chatMsgs.length) {
        chatMsgs = await fetchProjectChat(projectId, caseObj.shareToken || shareToken);
      }
      if (state.loadingProjectId !== projectId) return;
      hydratePersistedChatMessages(chatMsgs, caseObj);

      q('s3Loading')?.classList.add('hidden');
      q('resultWrap')?.classList.remove('hidden');
      syncStudioUrl(caseObj.projectId || projectId);
      renderResult();
      ensurePosterShareLink(caseObj);
      checkRealVideoStatus(caseObj);
    } catch (err) {
      if (state.loadingProjectId !== projectId) return;
      q('s3Loading')?.classList.add('hidden');
      q('resultWrap')?.classList.remove('hidden');
      toast(err.message || 'Failed to load simulation');
      goScreen(1);
    } finally {
      if (state.loadingProjectId === projectId) {
        state.loadingProjectId = null;
      }
    }
  }

  function remixCase(id) {
    const raw = findCaseById(id) || state.active;
    if (!raw) return;
    const c = lc(raw);
    const targetScope = (raw.scope === 'personal' || raw.scope === 'world')
      ? raw.scope
      : (raw.cats && raw.cats.includes('personal') ? 'personal' : 'world');

    state.scope = targetScope;
    state.nlRuleKey = '';
    state.rawNlPrompt = '';
    state.blueprint = null;
    state.aiBlueprint = null;
    state.currentQuestion = '';
    state.extraPlans = Array.isArray(c.slots?.extraPlans) ? [...c.slots.extraPlans] : [];
    root.querySelectorAll('[data-ref="scopeTabs"] .scope-btn').forEach(b => {
      b.classList.toggle('active', b.dataset.scope === targetScope);
    });
    applyMadlibsLayout(targetScope);
    renderOrgCtx();
    renderTopicRecs();

    state.active = raw;
    state.slots = { ...c.slots };
    state.seed = c.seed || '';
    state.seedBadge = '';
    state.docTexts = [];
    state.remixedFrom = raw._isReal && raw.projectId ? raw.projectId : null;
    syncSlots(true);
    window.scrollTo({ top: 0, behavior: 'smooth' });
    toast(tr('toastRemix'));
  }

  async function requireInviteV2() {
    try {
      const res = await authFetch('/api/auth/check-invite', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code: '' }),
      });
      const body = await res.json().catch(() => ({}));
      if (res.ok && body && body.data && body.data.approved) return true;
    } catch {
      // Probe failed — fall through to invite modal rather than bypass
    }
    try {
      const code = await openInviteModal();
      return Boolean(code);
    } catch {
      return false;
    }
  }

  function effectiveQuestion(extraPlansOverride, langOverride) {
    const rawNl = String(state.rawNlPrompt || '').trim();
    if (rawNl) return rawNl;
    return slotsToQuestion(state.slots, langOverride || state.uiLang, state.scope, extraPlansOverride ?? state.extraPlans);
  }

  /* ================= SCREEN 2: SANDBOX CONFIRMATION ================= */
  async function enterSandbox() {
    const req = state.scope === 'org'
      ? ['event', 'target', 'pathB', 'metric', 'horizon']
      : ['event', 'target', 'metric', 'horizon'];
    const miss = req.find(k => !(state.slots[k] || '').trim());
    if (miss) {
      const comp = q('composer');
      if (comp) {
        comp.classList.remove('shake');
        void comp.offsetWidth;
        comp.classList.add('shake');
      }
      q(`in-${miss}`)?.focus();
      toast(tr('toastFill'));
      return;
    }

    if (!isLoggedIn()) {
      state.pendingEnterSandbox = true;
      openLoginModal();
      return;
    }

    const invited = await requireInviteV2();
    if (!invited) return;

    const analysisId = state.analysisId = (state.analysisId || 0) + 1;
    state.resuming = false;
    state.customCohorts = [];
    state.selectedRole = null;
    state.analyzedInsts = null;
    state.analyzedCohorts = null;
    state.topicAnalysis = null;
    state.blueprint = null;
    state.aiBlueprint = null;
    const question = effectiveQuestion(state.extraPlans);
    state.currentQuestion = question;
    state.comparison = comparisonSetup(state.slots, state.scope);
    // The additional assumptions appear in public reports. Keep this control
    // visible during comparisons and restore the prior preference elsewhere.
    if (state.comparison) {
      state.previousPublish ??= q('chkPublish').checked;
      q('chkPublish').checked = false;
      q('comparisonPublish').append(q('publishSetting'));
    } else if (state.previousPublish != null) {
      q('advPanel').append(q('publishSetting'));
      q('chkPublish').checked = state.previousPublish;
      delete state.previousPublish;
    }
    q('comparisonPublish').classList.toggle('hidden', !state.comparison);
    q('comparisonEditor').replaceChildren();
    state.analyzingTopic = true;
    goScreen(2);

    if (isLoggedIn()) {
      const snapScope = state.scope;
      const snapLang = state.uiLang;
      const snapSlots = { ...state.slots };
      const snapDocText = buildCombinedDocText();

      const draftPromise = draftBlueprintApi({
        question,
        scope: snapScope,
        slots: snapSlots,
        lang: snapLang,
        docText: snapDocText,
      }).then((bpData) => {
        if (bpData && state.screen === 2 && analysisId === state.analysisId) {
          state.aiBlueprint = {
            question,
            scope: snapScope,
            lang: snapLang,
            data: bpData,
          };
          if (!state.blueprint || !state.blueprint.dirty) {
            buildBlueprint(state, { forceRebuild: false });
            renderBlueprintUI();
          }
        }
      }).catch((err) => {
        console.warn('[v2] draftBlueprintApi skipped:', err);
      });

      const analyzePromise = analyzeV2Scenario(question, snapLang).then((res) => {
        if (state.screen === 2 && analysisId === state.analysisId) {
          state.analyzedInsts = res.inst && res.inst.length ? res.inst : null;
          state.analyzedCohorts = res.cohorts && res.cohorts.length ? res.cohorts : null;
          state.topicAnalysis = res.rawAnalysis || null;
          if (!state.blueprint || !state.blueprint.dirty) {
            buildBlueprint(state, { forceRebuild: false, hydrateFromAnalysis: true });
          }
        }
      }).catch((err) => {
        console.warn('[v2] analyzeV2Scenario skipped:', err);
      });

      try {
        await Promise.allSettled([draftPromise, analyzePromise]);
      } finally {
        if (analysisId === state.analysisId) {
          state.analyzingTopic = false;
          if (state.screen === 2) renderSandbox();
        }
      }
    }
  }

  function currentSandboxRoles() {
    const extraPlansValid = (state.scope === 'org' && Array.isArray(state.extraPlans))
      ? state.extraPlans.map((v, i) => ({ letter: String.fromCharCode(67 + i), val: String(v || '').trim() })).filter(x => x.val)
      : [];
    const extraInsts = extraPlansValid.map(x => ({
      name: state.uiLang === 'en' ? `Plan ${x.letter}: ${x.val}` : `方案 ${x.letter}：${x.val}`,
      w: state.uiLang === 'en' ? 'Custom' : '自定义',
      d: state.uiLang === 'en' ? 'Added option evaluated alongside Plans A & B' : '已纳入多路径对照推演的自定义候选方案',
      p: state.uiLang === 'en'
        ? [['Option', `Plan ${x.letter}`], ['Metric', state.slots.metric], ['Status', 'Ready']]
        : [['路径', `方案 ${x.letter}`], ['核心指标', state.slots.metric], ['状态', '待对比推演']],
    }));
    return sandboxRoles(state, extraInsts);
  }

  function renderComparisonEditor() {
    const box = q('comparisonEditor');
    const setup = state.comparison;
    if (!setup || box.lang === state.uiLang && box.childElementCount) return;
    const previous = [...box.querySelectorAll('input')].map(input => input.value);
    const expanded = box.querySelector('details')?.open;
    const currency = box.querySelector('[data-currency]')?.value ?? setup.currency;
    const kind = box.querySelector('[data-measure]')?.value ?? setup.kind;
    const en = state.uiLang === 'en';
    const fields = [
      ['base_return', en ? 'Receipts' : '累计实收'],
      ['cost', en ? 'Spending' : '累计支出'],
      ['conversion', en ? 'Paid conversion (%)' : '付费转化率 (%)'],
      ['risk', en ? 'Volatility (%)' : '波动率 (%)'],
    ];
    box.lang = state.uiLang;
    box.innerHTML = `
      <div class="plan-config">
        <label>${en ? 'Compare by' : '比较指标'}
          <select data-measure>
            ${Object.entries(measures).map(([key, names]) => `<option value="${key}" ${kind === key ? 'selected' : ''}>${esc(names[state.uiLang])}</option>`).join('')}
          </select>
        </label>
        <p>${en ? 'You can leave these fields blank. Where possible, the report will show a range or threshold under stated assumptions. Otherwise, it will explain what to check next.' : '可以留空。条件允许时，报告会列出假设并估算区间或门槛。依据不足时，会说明还需要核实什么。'}</p>
        <details ${expanded ? 'open' : ''}>
          <summary>${en ? 'Add cash flow assumptions (optional)' : '补充现金流假设（可选）'}</summary>
          <p>${en ? 'Use totals over the full horizon. Receipts are expected payments at the stated conversion rate. Volatility is the relative standard deviation of conversion and spending.' : '填写整个周期的累计金额。实收按所填转化率估算，波动率是转化率及支出的相对标准差。'}</p>
          <label>${en ? 'Currency' : '币种'}
            <select data-currency>
              <option value="">${en ? 'Select currency' : '请选择'}</option>
              ${['USD', 'CNY', 'EUR', 'GBP', 'JPY', 'HKD'].map(code => `<option ${code === currency ? 'selected' : ''}>${code}</option>`).join('')}
            </select>
          </label>
          ${setup.labels.map(label => `<fieldset><legend>${esc(label)}</legend>
            ${fields.map(([key, name], i) => `<label>${name}
              <input type="number" data-assumption="${key}" step="any" min="${key === 'conversion' ? '0.000001' : '0'}" ${i > 1 ? 'max="100"' : ''}>
            </label>`).join('')}
          </fieldset>`).join('')}
        </details>
      </div>`;
    box.querySelectorAll('input').forEach((input, i) => { input.value = previous[i] || ''; });
    const syncMeasure = () => {
      const measure = box.querySelector('[data-measure]').value;
      state.slots.metric = measures[measure][state.uiLang];
      box.querySelector('.plan-config').classList.toggle('net-only', measure === 'net');
      q('s2Title').textContent = slotsToQuestion(state.slots, state.uiLang, state.scope, state.extraPlans);
      syncSlots(false);
    };
    box.querySelector('[data-measure]').addEventListener('change', syncMeasure);
    syncMeasure();
  }

  function readComparison() {
    const box = q('comparisonEditor');
    const netOnly = box.querySelector('[data-measure]').value === 'net';
    const currency = box.querySelector('[data-currency]');
    const plans = [];
    for (const [index, group] of [...box.querySelectorAll('fieldset')].entries()) {
      const inputs = {};
      for (const input of group.querySelectorAll('input')) {
        const key = input.dataset.assumption;
        if (netOnly && (key === 'risk' || key === 'conversion')) continue;
        if (!input.checkValidity()) {
          box.querySelector('details').open = true;
          input.reportValidity();
          return null;
        }
        inputs[key] = input.value;
      }
      if (!currency.value && Object.values(inputs).some(Boolean)) {
        box.querySelector('details').open = true;
        currency.focus();
        toast(state.uiLang === 'en' ? 'Choose a currency for all options.' : '请选择对比方案所用的币种。');
        return null;
      }
      plans.push(scenarioPlan(state.comparison.labels[index], currency.value, inputs));
    }
    return plans;
  }

  function syncScaleControlsUI() {
    const isEn = state.uiLang === 'en';
    const ag = Math.max(20, Math.min(500, Number(state.agents) || 100));
    const rd = Math.max(2, Math.min(12, Number(state.rounds) || 6));
    state.agents = ag;
    state.rounds = rd;

    const rAg = q('rangeAgents');
    const rRd = q('rangeRounds');
    if (rAg && Number(rAg.value) !== ag) rAg.value = ag;
    if (rRd && Number(rRd.value) !== rd) rRd.value = rd;

    const vAg = q('valAgents');
    const vRd = q('valRounds');
    if (vAg) vAg.textContent = isEn ? `${ag}` : `${ag} 人`;
    if (vRd) vRd.textContent = isEn ? `${rd} rds` : `${rd} 轮`;

    const lAg = q('lblAgentsCount');
    const lRd = q('lblRoundsCount');
    if (lAg) lAg.textContent = isEn ? 'Agents' : 'Agent 数量';
    if (lRd) lRd.textContent = isEn ? 'Rounds' : '推演轮次';

    const matchedTier = Object.keys(TIERS).find(k => TIERS[k].agents === ag && TIERS[k].rounds === rd) || '';
    root.querySelectorAll('[data-ref="segTier"] button').forEach(b => {
      b.classList.toggle('active', (!state.resuming || !!state.resumedTier) && b.dataset.tier === matchedTier);
    });

    const th = q('tierHint');
    if (th) {
      th.textContent = state.resuming && !state.resumedTier
        ? ''
        : (isEn
            ? `${ag} agents · ${rd} rounds${matchedTier ? '' : ' (custom)'}`
            : `${ag} 位智能体 · ${rd} 轮博弈${matchedTier ? '' : '（自定义）'}`);
    }
  }

  function isAwaitingAiBlueprint() {
    return Boolean(
      state.analyzingTopic
      && isLoggedIn()
      && !state.aiBlueprint
      && (!state.blueprint || !state.blueprint.dirty)
    );
  }

  function updateSideSummary() {
    const isEn = state.uiLang === 'en';
    const st = q('bpSideSumTitle');
    const sm = q('bpSideSumMeta');
    if (isAwaitingAiBlueprint()) {
      if (st) st.textContent = isEn ? 'Drafting your plan…' : '正在生成专属实验单…';
      if (sm) sm.textContent = isEn ? 'Tailoring parameters, cohorts & judging rules' : 'AI 正在匹配基础参数、人群阵营与判定标准';
      return;
    }
    const bp = buildBlueprint(state, { forceRebuild: false });
    const ag = Number(state.agents) || 100;
    const rd = Number(state.rounds) || 6;
    if (st) st.textContent = isEn ? 'Plan ready to run' : '实验单已就绪';
    if (!sm || !bp) return;
    if (bp.scope === 'org') {
      sm.textContent = isEn
        ? `${ag} agents · ${rd} rds · ${bp.plans.length} plans · ${bp.questions.length} polls`
        : `${ag} 人 · ${rd} 轮 · ${bp.plans.length} 套方案 · ${bp.questions.length} 道实测题`;
    } else if (bp.scope === 'world') {
      const onCount = (bp.levers || []).filter(l => l.on).length;
      sm.textContent = isEn
        ? `${ag} agents · ${rd} rds · ${bp.assumptions.length} params · ${onCount} active levers`
        : `${ag} 人 · ${rd} 轮 · ${bp.assumptions.length} 项参数 · 已启 ${onCount} 个开关`;
    } else {
      const fOn = (bp.factors || []).filter(f => f.on).length;
      sm.textContent = isEn
        ? `${ag} agents · ${rd} rds · ${bp.assumptions.length} nums · ${fOn} factors`
        : `${ag} 人 · ${rd} 轮 · ${bp.assumptions.length} 项参数 · 已选 ${fOn} 个因素`;
    }
  }

  function renderBlueprintUI() {
    const isEn = state.uiLang === 'en';
    const sc = BP_SCOPE_COPY[isEn ? 'en' : 'zh'] || BP_SCOPE_COPY.zh;
    const scope = state.scope || 'personal';

    const pill = q('bpScopePill');
    if (pill) {
      pill.className = `bp-scope-pill ${scope}`;
      pill.textContent = sc.pill[scope] || sc.pill.personal;
    }
    const note = q('bpEyebrowNote');
    if (note) note.textContent = sc.note[scope] || sc.note.personal;

    const blocks = q('bpBlocks');
    if (isAwaitingAiBlueprint()) {
      if (blocks) {
        const titles = sc.t[scope] || sc.t.personal;
        blocks.innerHTML = `
          <div class="bp-skeleton-wrap" aria-busy="true">
            ${titles.map((t, i) => `
              <section class="bp-section bp-skeleton-sec">
                <div class="bp-sec-head">
                  <div class="bp-sec-title-wrap">
                    <span class="bp-num">0${i + 1}</span>
                    <h3 class="bp-sec-title">${esc(t)}</h3>
                  </div>
                </div>
                <div class="bp-skel-grid ${i === 3 ? 'single' : ''}">
                  <div class="bp-skel-card"></div>
                  ${i === 3 ? '' : '<div class="bp-skel-card"></div>'}
                </div>
              </section>
            `).join('')}
          </div>`;
      }
      syncScaleControlsUI();
      updateSideSummary();
      return;
    }

    const bp = buildBlueprint(state, { forceRebuild: false, hydrateFromAnalysis: Boolean(state.analyzedCohorts || state.analyzedInsts) });
    if (blocks) {
      blocks.innerHTML = renderBlueprintSectionsHtml(bp, state, esc);
    }
    syncScaleControlsUI();
    updateSideSummary();
  }

  function renderSandbox() {
    renderComparisonEditor();
    const titleEl = q('s2Title');
    if (titleEl) {
      titleEl.textContent = state.resuming
        ? (state.uiLang === 'en' ? 'Simulation in progress' : '已重连正在进行的推演')
        : effectiveQuestion(state.extraPlans);
    }

    const sEl = q('s2Seed');
    if (sEl) {
      const orgCtxSummary = (state.scope === 'org' && state.orgContexts && state.orgContexts.length)
        ? state.orgContexts.map(x => x.label).join(' · ')
        : '';
      if (state.resuming) {
        sEl.classList.add('hidden');
      } else if (orgCtxSummary) {
        sEl.textContent = `${state.uiLang === 'en' ? 'Project context: ' : '项目背景：'}${orgCtxSummary}`;
        sEl.classList.remove('hidden');
      } else if (state.seed) {
        sEl.textContent = `${tr('anchorPrefix')}${state.seed}`;
        sEl.classList.remove('hidden');
      } else {
        sEl.classList.add('hidden');
      }
    }

    const anEl = q('s2Analyzing');
    if (anEl) {
      anEl.classList.toggle('hidden', !state.analyzingTopic);
      const txt = q('s2AnalyzingText');
      if (txt) txt.textContent = tr('analyzingTopic');
    }

    renderBlueprintUI();
    updateCostLine();
    syncSimRunUi();
  }

  function updateCostLine() {
    const ag = Number(state.agents) || 100;
    const rd = Number(state.rounds) || 6;
    const etaSec = Math.max(25, Math.round(ag * 0.28 + rd * 5.5));
    const etaText = state.uiLang === 'en'
      ? (etaSec < 60 ? `~${etaSec}s` : `~${Math.round(etaSec / 60 * 10) / 10} min`)
      : (etaSec < 60 ? `约 ${etaSec} 秒` : `约 ${(etaSec / 60).toFixed(1).replace(/\.0$/, '')} 分钟`);
    const cl = q('costLine');
    if (cl) {
      cl.textContent = tr('estCost')(etaText);
    }
    const en = q('etaNote');
    if (en) en.textContent = tr('etaNote');
  }

  function syncSimRunUi(pct = null, text = null) {
    const prog = q('inlineProg');
    const fill = q('progFill');
    const pctEl = q('progPct');
    const txtEl = q('progText');
    const btn = q('btnRun');
    if (prog) prog.classList.toggle('hidden', !state.isSimRunning);
    if (q('chkPublish')) q('chkPublish').disabled = state.isSimRunning;
    if (q('rangeAgents')) q('rangeAgents').disabled = state.isSimRunning;
    if (q('rangeRounds')) q('rangeRounds').disabled = state.isSimRunning;
    if (btn) {
      btn.disabled = state.isSimRunning || state.analyzingTopic;
      btn.textContent = tr('runBtn');
    }
    root.querySelectorAll('[data-tier], [data-bp-action]').forEach(b => {
      b.disabled = state.isSimRunning;
    });
    if (pct != null && fill) fill.style.width = `${Math.max(0, Math.min(100, pct))}%`;
    if (pct != null && pctEl) pctEl.textContent = `${Math.round(pct)}%`;
    if (text != null && txtEl) txtEl.textContent = text;
  }

  async function runRealSimulation() {
    if (state.isSimRunning || state.analyzingTopic) return;
    if (!isLoggedIn()) {
      openLoginModal();
      toast(tr('loginRequiredRun'));
      return;
    }
    const invited = await requireInviteV2();
    if (!invited) return;

    const extraPlansClean = (state.scope === 'org' ? state.extraPlans : [])
      .map(v => String(v || '').trim())
      .filter(Boolean);
    const question = effectiveQuestion(extraPlansClean);
    const timeHorizon = slotsToHorizon(state.slots);
    if (!timeHorizon) {
      toast(state.uiLang === 'en' ? 'Enter a time period such as 2 hours, 90 days, or 12 months.' : '请填写明确的时间范围，例如 2 小时、90 天或 12 个月。');
      return;
    }
    const models = [...root.querySelectorAll('[data-ref="advPanel"] input[data-model]:checked')]
      .map(el => el.dataset.model);
    const publishPublic = Boolean(q('chkPublish')?.checked);
    const bp = buildBlueprint(state, { forceRebuild: false });
    const bpAudiences = Array.isArray(bp?.audiences) && bp.audiences.length ? bp.audiences : [];
    const { cohorts } = currentSandboxRoles();
    const axes = bpAudiences.length
      ? bpAudiences.map(a => `${a.name}: ${a.desc}`)
      : cohorts.map(c => `${c.name}: ${c.d}`);
    const customCohortNames = bpAudiences.filter(a => a.custom).map(a => a.name).filter(Boolean);
    const baseDocText = buildCombinedDocText();
    const bpCtx = (bp && (bp.dirty || bp._hydratedFromAiBlueprint || state.rawNlPrompt))
      ? formatBlueprintContextBlock(bp, state)
      : '';
    const combinedDocText = [baseDocText, bpCtx].filter(Boolean).join('\n\n');
    const cleanSlots = { ...state.slots };
    if (state.scope === 'org') {
      cleanSlots.planA = cleanSlots.target || '';
      cleanSlots.planB = cleanSlots.pathB || '';
      if (extraPlansClean.length) cleanSlots.extraPlans = extraPlansClean;
    } else {
      delete cleanSlots.pathB;
      delete cleanSlots.planA;
      delete cleanSlots.planB;
      delete cleanSlots.extraPlans;
      if (state.comparison) {
        cleanSlots.plans = readComparison();
        if (!cleanSlots.plans) return;
        cleanSlots.currency = q('comparisonEditor').querySelector('[data-currency]').value;
      } else if (Array.isArray(cleanSlots.plans)) {
        // Never attach stale financial inputs to a newly edited question.
        delete cleanSlots.plans;
      }
    }
    const seedLabel = state.scope === 'org' && state.orgContexts.length
      ? state.orgContexts.map(x => x.label).join(' · ')
      : state.seed;
    const targetCategory = state.cat !== 'all' ? state.cat : state.scope;

    state.isSimRunning = true;
    state.activeRunId = null;
    if (state.pollAbort) state.pollAbort.abort();
    state.pollAbort = new AbortController();
    syncSimRunUi(4, state.uiLang === 'en' ? 'Preparing V2 simulation…' : '正在启动纯 Python 推演…');

    try {
      const caseObj = await executeV2Simulation(
        {
          question,
          scope: state.scope,
          timeHorizon,
          tier: state.tier,
          agentCount: state.agents,
          maxRounds: state.rounds,
          models: models.length ? models : ['IO', 'CGE'],
          topicAnalysis: state.topicAnalysis,
          axes,
          customCohorts: customCohortNames,
          blueprint: bp,
          docText: combinedDocText,
          publishPublic,
          category: targetCategory,
          slots: cleanSlots,
          seed: seedLabel,
          videoRatio: state.ratio,
          subLang: state.subLang,
          remixedFrom: state.remixedFrom,
        },
        {
          signal: state.pollAbort.signal,
          onRunStarted: (runId) => {
            state.activeRunId = runId;
          },
          onProgress: (pct, stageText, runId) => {
            if (runId) state.activeRunId = runId;
            syncSimRunUi(pct, stageText);
          },
        },
      );

      state.isSimRunning = false;
      state.activeRunId = null;
      state.remixedFrom = null;
      syncSimRunUi(100, 'Done');
      state.active = caseObj;
      state.fromRun = true;
      state.vRatio = state.ratio;
      state.rTab = 'verdict';
      state.vScene = 0;
      state.vSec = 0;
      state.debateFilter = 'all';
      state.debateExtras = [];
      state.quoteHistories = {};
      state.panelHistory = [];
      state.bonusPicked = {};
      state.bonusCustomQuotes = [];
      state.sensValue = 0;
      state.realVideoUrl = null;
      state.realVideoStatus = null;
      revokeVideoBlob();

      if (caseObj.published) {
        state.plazaRealCases = [caseObj, ...state.plazaRealCases.filter(x => x.projectId !== caseObj.projectId)];
      }
      goScreen(3);
      ensurePosterShareLink(caseObj);
      checkRealVideoStatus(caseObj);
    } catch (err) {
      state.isSimRunning = false;
      state.activeRunId = null;
      syncSimRunUi(0, '');
      if (err.message === 'aborted') return;
      if (err.cancelled) {
        toast(tr('toastCancelled'));
      } else if (err.code === 'concurrent_run_blocked' && err.activeRunId) {
        toast(state.uiLang === 'en'
          ? 'A simulation is already running — reconnecting…'
          : '已有运行中的推演，正在自动重连…');
        reattachRunIfAny();
      } else if (err.status === 403) {
        toast(state.uiLang === 'en' ? 'Invite code required to run simulations' : '启动推演需要内测邀请码');
      } else {
        toast(err.message || 'Simulation failed');
      }
    }
  }

  async function handleCancelRun() {
    if (!state.activeRunId) {
      if (state.pollAbort) state.pollAbort.abort();
      state.isSimRunning = false;
      syncSimRunUi(0, '');
      return;
    }
    const btn = q('btnCancelRun');
    if (btn) btn.textContent = tr('cancellingRun');
    try {
      await cancelV2Run(state.activeRunId);
      toast(tr('toastCancelled'));
    } catch (err) {
      toast(err.message || 'Could not cancel run');
    } finally {
      if (btn) btn.textContent = tr('cancelRun');
    }
  }

  async function reattachRunIfAny() {
    if (state.isSimRunning || !isLoggedIn()) return;
    if (state.pollAbort) state.pollAbort.abort();
    state.pollAbort = new AbortController();

    const attached = await reattachActiveV2Run({
      signal: state.pollAbort.signal,
      onProgress: (pct, stageText, runId) => {
        state.activeRunId = runId;
        state.isSimRunning = true;
        if (state.screen === 2) syncSimRunUi(pct, stageText);
      },
    });
    if (!attached) return;

    if (attached.status === 'completed' && attached.projectId) {
      if (state.screen !== 3) {
        openRealProject(attached.projectId);
      }
      return;
    }

    if (attached.promise) {
      state.comparison = null;
      q('comparisonEditor').replaceChildren();
      q('comparisonPublish').classList.add('hidden');
      state.analysisId = (state.analysisId || 0) + 1;
      state.analyzingTopic = false;
      state.resuming = true;
      q('advPanel').append(q('publishSetting'));
      q('chkPublish').checked = attached.publishPublic === true;
      delete state.previousPublish;
      state.resumedTier = Object.hasOwn(TIERS, attached.tier) ? attached.tier : null;
      if (state.resumedTier) state.tier = state.resumedTier;
      state.isSimRunning = true;
      state.activeRunId = attached.runId;
      if (state.screen === 1) goScreen(2);
      else renderSandbox();
      syncSimRunUi(attached.pct, attached.text);

      attached.promise.then((caseObj) => {
        state.resuming = false;
        state.isSimRunning = false;
        state.activeRunId = null;
        syncSimRunUi(100, '');
        state.active = caseObj;
        state.fromRun = true;
        goScreen(3);
        checkRealVideoStatus(caseObj);
      }).catch((err) => {
        state.resuming = false;
        state.isSimRunning = false;
        state.activeRunId = null;
        syncSimRunUi(0, '');
        if (state.screen === 2) goScreen(1);
        if (err.message !== 'aborted' && !err.cancelled) {
          toast(err.message || 'Simulation failed');
        }
      });
    }
  }

  /* ================= SCREEN 3: 4-TAB RESULT STUDIO ================= */
  let _statRollRaf = null;
  function animateStatRoll(el, finalStr) {
    if (!el) return;
    if (_statRollRaf) {
      cancelAnimationFrame(_statRollRaf);
      _statRollRaf = null;
    }
    const rawStr = String(finalStr || '');
    const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const m = rawStr.match(/^([^0-9-+]*)([-+]?)(\$?)(\d+(?:,\d{3})*(?:\.\d+)?)(.*)$/);
    if (reduced || !m) {
      el.textContent = rawStr;
      return;
    }
    const leadText = m[1];
    const sign = m[2];
    const currency = m[3];
    const numRaw = m[4];
    const suffix = m[5];
    const hasComma = numRaw.includes(',');
    const target = parseFloat(numRaw.replace(/,/g, ''));
    if (Number.isNaN(target)) {
      el.textContent = rawStr;
      return;
    }
    const decimals = (numRaw.split('.')[1] || '').length;
    const start = performance.now();
    const dur = 420;
    const tick = (now) => {
      const p = Math.min(1, (now - start) / dur);
      const eased = 1 - Math.pow(1 - p, 3);
      const val = target * eased;
      let cur = decimals > 0 ? val.toFixed(decimals) : String(Math.round(val));
      if (hasComma) {
        const parts = cur.split('.');
        parts[0] = Number(parts[0]).toLocaleString('en-US');
        cur = parts.join('.');
      }
      el.textContent = `${leadText}${sign}${currency}${cur}${suffix}`;
      if (p < 1) {
        _statRollRaf = requestAnimationFrame(tick);
      } else {
        el.textContent = rawStr;
        _statRollRaf = null;
      }
    };
    _statRollRaf = requestAnimationFrame(tick);
  }

  function getLiveShareUrl(raw) {
    const item = raw || state.active;
    const origin = (typeof window !== 'undefined' && window.location && /^https?:/i.test(window.location.origin))
      ? window.location.origin
      : 'https://world.loka.global';
    if (!item) return origin;
    if (item._isReal && item.projectId && item.shareToken) {
      return `${origin}/?share=${encodeURIComponent(item.shareToken)}#studio?project=${encodeURIComponent(item.projectId)}`;
    }
    if (item._isReal && item.projectId) {
      return `${origin}/#studio?project=${encodeURIComponent(item.projectId)}`;
    }
    return `${origin}/#studio?case=${encodeURIComponent(item.id || 'LW-021')}`;
  }

  function getDisplayShareUrl(raw) {
    const item = raw || state.active;
    if (!item) return 'world.loka.global';
    if (item._isReal && item.projectId && item.shareToken) {
      return `world.loka.global/?share=${String(item.shareToken).slice(0, 8)}…`;
    }
    if (item._isReal && item.projectId) {
      return `world.loka.global/#studio?project=${item.id || item.projectId}`;
    }
    return `world.loka.global/#studio?case=${item.id || 'LW-021'}`;
  }

  async function ensurePosterShareLink(caseObj) {
    if (!caseObj || !caseObj._isReal || !caseObj.projectId || caseObj.shareToken || !isLoggedIn()) return;
    if (caseObj._mintingShare) return;
    caseObj._mintingShare = true;
    try {
      const minted = await mintShareLink(caseObj.projectId);
      if (minted && minted.token) {
        caseObj.shareToken = minted.token;
        if (state.active && state.active.projectId === caseObj.projectId && state.screen === 3) {
          renderVerdictCard();
          if (state.pubType === 'article') renderPubArticle();
          const smModal = q('shareModal');
          if (smModal && !smModal.classList.contains('hidden')) {
            syncShareModalUI({ preserveText: state.shareTextTouched });
          }
        }
      }
    } catch {
      // Non-owner or offline: keep direct project URL cleanly
    } finally {
      caseObj._mintingShare = false;
    }
  }

  function extractReplaySeries(c) {
    if (c.historical_warning || c.content_version >= 3) return [];
    const rep = (c && Array.isArray(c.replay) && c.replay.length) ? c.replay : [];
    const nums = rep.map(item => {
      if (typeof item.metric_value === 'number' && !Number.isNaN(item.metric_value)) {
        return item.metric_value;
      }
      const m = String(item.v || '').replace(/,/g, '').match(/-?\d+(?:\.\d+)?/);
      return m ? parseFloat(m[0]) : null;
    });
    const validCount = nums.filter(n => n !== null && !Number.isNaN(n)).length;
    if (validCount >= Math.max(3, rep.length - 1)) {
      let last = 0;
      return nums.map(n => {
        if (n !== null && !Number.isNaN(n)) {
          last = n;
          return n;
        }
        return last;
      });
    }
    if (c?._isReal) return [];
    const fallback = c && c.tone === 'neg'
      ? [82, 74, 62, 48, 39, 34]
      : [22, 31, 44, 58, 65, 68];
    const n = rep.length || fallback.length;
    return Array.from({ length: n }, (_, i) => fallback[Math.min(fallback.length - 1, i)]);
  }

  function renderVerdictSparkSvg(c) {
    const rep = (c && Array.isArray(c.replay) && c.replay.length) ? c.replay : [];
    const vals = extractReplaySeries(c);
    if (vals.length < 2) return '';
    const W = 380;
    const H = 70;
    const pL = 8;
    const pR = 10;
    const pT = 16;
    const pB = 18;
    const min = Math.min(...vals);
    const max = Math.max(...vals);
    const span = (max - min) || 1;
    const pts = vals.map((v, i) => ({
      x: pL + (i / Math.max(1, vals.length - 1)) * (W - pL - pR),
      y: pT + (1 - (v - min) / span) * (H - pT - pB),
      lbl: rep[i] ? rep[i].r : `R${i + 1}`,
      valStr: rep[i] ? rep[i].v : String(v),
    }));
    const lineD = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
    const areaD = `${lineD} L${pts[pts.length - 1].x.toFixed(1)},${(H - pB).toFixed(1)} L${pts[0].x.toFixed(1)},${(H - pB).toFixed(1)} Z`;
    const isNeg = c.tone === 'neg';
    const stroke = isNeg ? '#c81e1e' : '#1d4ed8';
    const fillTop = isNeg ? 'rgba(200, 30, 30, 0.14)' : 'rgba(29, 78, 216, 0.14)';
    const pivotIdx = Math.min(pts.length - 1, Math.max(1, Math.floor((pts.length - 1) * 0.6)));
    const pv = pts[pivotIdx];
    const p0 = pts[0];
    const pEnd = pts[pts.length - 1];
    const safeId = String(c.id || 'x').replace(/[^a-zA-Z0-9_-]/g, '');
    const gid = `vpSparkG_${safeId}_${isNeg ? 'n' : 'b'}`;
    return `
      <svg class="vp-spark-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">
        <defs>
          <linearGradient id="${gid}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="${fillTop}" />
            <stop offset="100%" stop-color="rgba(248, 248, 246, 0)" />
          </linearGradient>
        </defs>
        <line x1="${pL}" y1="${H - pB}" x2="${W - pR}" y2="${H - pB}" stroke="rgba(17, 17, 17, 0.09)" stroke-width="1" />
        <line x1="${pv.x.toFixed(1)}" y1="${pT - 2}" x2="${pv.x.toFixed(1)}" y2="${H - pB}" stroke="rgba(217, 119, 87, 0.45)" stroke-width="1" stroke-dasharray="3 3" />
        <path d="${areaD}" fill="url(#${gid})" />
        <path d="${lineD}" fill="none" stroke="${stroke}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" />
        <circle cx="${pv.x.toFixed(1)}" cy="${pv.y.toFixed(1)}" r="3.4" fill="#d97757" stroke="#f8f8f6" stroke-width="1.5" />
        <circle cx="${pEnd.x.toFixed(1)}" cy="${pEnd.y.toFixed(1)}" r="3.6" fill="${stroke}" stroke="#f8f8f6" stroke-width="1.5" />
        <text x="${pv.x.toFixed(1)}" y="${Math.max(10, pv.y - 7).toFixed(1)}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#c25e3c">${esc(pv.lbl)}</text>
        <text x="${p0.x.toFixed(1)}" y="${H - 3}" text-anchor="start" font-size="9.5" fill="rgba(17, 17, 17, 0.50)">${esc(p0.lbl)} · ${esc(p0.valStr)}</text>
        <text x="${pEnd.x.toFixed(1)}" y="${H - 3}" text-anchor="end" font-size="9.5" font-weight="700" fill="#111111">${esc(pEnd.lbl)} · ${esc(pEnd.valStr)}</text>
      </svg>`;
  }

  function buildQrMatrix(seedStr) {
    return encodeQrMatrix(seedStr || 'https://world.loka.global');
  }

  function renderQrSvg(seedStr) {
    const m = buildQrMatrix(seedStr);
    const N = m.length;
    const qz = 2;
    const total = N + qz * 2;
    let rects = `<rect x="0" y="0" width="${total}" height="${total}" fill="#ffffff"/>`;
    for (let r = 0; r < N; r++) {
      for (let c = 0; c < N; c++) {
        if (m[r][c]) rects += `<rect x="${c + qz}" y="${r + qz}" width="1.02" height="1.02"/>`;
      }
    }
    return `<svg viewBox="0 0 ${total} ${total}" shape-rendering="crispEdges" fill="#111214" aria-label="QR Code">${rects}</svg>`;
  }

  function getPosterHookCopy(raw, isEn) {
    const c = lc(raw || state.active);
    const cats = (c && Array.isArray(c.cats)) ? c.cats : [];
    const isPoly = cats.includes('polymarket') || /polymarket/i.test((c && c.title) || '');
    const isOrg = (c && c.scope === 'org') || cats.includes('org') || cats.includes('project');
    let cta;
    if (c.metric?.status === 'insufficient') {
      cta = isEn ? 'Scan to refine the assumptions' : '扫码补充假设并重跑';
    } else if (isPoly) {
      cta = isEn ? 'Odds off? Scan to test your view' : '盘口高估还是低估？扫码重跑';
    } else if (isOrg) {
      cta = isEn ? 'Scan to run your own A/B sim' : '扫码重跑你的多路径推演';
    } else {
      cta = isEn ? 'Disagree? Scan to re-run this sim' : '不服这个结论？扫码重跑推演';
    }
    return {
      cta,
      url: getLiveShareUrl(raw || state.active),
      displayUrl: getDisplayShareUrl(raw || state.active),
    };
  }

  function computeMonolithShares(bars) {
    const list = (bars || []).slice(0, 4);
    if (!list.length) return [];
    const weights = list.map(b => Math.max(8, Number(b.pct) || 12));
    const sum = weights.reduce((a, b) => a + b, 0) || 1;
    const minW = list.length >= 4 ? 10 : 12;
    const shares = weights.map(w => Math.max(minW, Math.round((w / sum) * 100)));
    const diff = 100 - shares.reduce((a, b) => a + b, 0);
    if (diff !== 0) {
      let maxIdx = 0;
      shares.forEach((v, i) => { if (v > shares[maxIdx]) maxIdx = i; });
      shares[maxIdx] = Math.max(minW, shares[maxIdx] + diff);
    }
    return list.map((b, i) => ({
      label: b.label,
      val: String(b.val || ''),
      pct: shares[i],
      lead: i === 0,
    }));
  }

  function renderVerdictPoster() {
    const raw = state.active;
    const c = lc(raw);
    if (!c) return;
    const isEn = state.uiLang === 'en';
    const agents = c.agents || TIERS[state.tier]?.agents;

    const poster = q('verdictPoster');
    if (poster) {
      poster.className = `verdict-poster theme-light ${c.tone === 'neg' ? 'neg' : 'blue'}`;
    }
    const metaEl = q('vpMeta');
    if (metaEl) metaEl.textContent = `#${c.id} · ${agents} AGENTS`;
    const qTitle = q('vpQTitle');
    if (qTitle) qTitle.textContent = c.title;

    const stat = q('vpStat');
    if (stat) {
      stat.className = isConditional(c.metric) ? 'vp-stat num conditional' : 'vp-stat num';
      if (state.fromRun && !c.metric) {
        animateStatRoll(stat, c.stat);
      } else {
        stat.textContent = String(c.stat || '');
      }
    }

    q('vpMetric').textContent = c.metric && !c.historical_warning ? metricCaption(c) : '';
    const vpSub = q('vpSub');
    if (vpSub) vpSub.textContent = stripMdHeadingPrefix(c.insight || '');

    const vpSpark = q('vpSpark');
    if (vpSpark) {
      vpSpark.innerHTML = renderVerdictSparkSvg(c);
      vpSpark.classList.toggle('hidden', !vpSpark.innerHTML);
    }

    const segs = c.content_version >= 3 ? c.bars : computeMonolithShares(c.bars);
    const stripEl = q('vpRatioStrip');
    if (stripEl) {
      stripEl.classList.toggle('hidden', c.content_version >= 3 || !segs.length);
      stripEl.innerHTML = segs.map((seg, i) => (
        `<div class="vp-ratio-seg ${i === 0 ? 'lead' : `s${i}`}" style="flex-grow:${seg.pct};flex-basis:0;"></div>`
      )).join('');
    }

    const specEl = q('vpSpecGrid');
    if (specEl) {
      specEl.classList.toggle('cols-2', segs.length >= 4);
      specEl.innerHTML = segs.map(seg => `
        <div class="vp-spec-item ${seg.lead ? 'lead' : ''}">
          <span class="vp-spec-lbl" title="${esc(seg.label)}">${esc(seg.label)}</span>
          <span class="vp-spec-val num">${esc(seg.val)}</span>
        </div>
      `).join('');
    }

    const hk = getPosterHookCopy(raw, isEn);
    const hc = q('vpHookCta');
    if (hc) hc.textContent = hk.cta;
    const hm = q('vpHookMeta');
    if (hm) {
      const metaParts = [c.seed, c.due ? `${tr('duePrefix')} ${c.due}` : ''].filter(Boolean);
      hm.textContent = metaParts.join(' · ');
      hm.classList.toggle('hidden', !metaParts.length);
    }
    const hu = q('vpHookUrl');
    if (hu) hu.textContent = hk.displayUrl;
    const qrBox = q('vpQrBox');
    if (qrBox) qrBox.innerHTML = renderQrSvg(hk.url);
  }

  function renderResult() {
    const c = lc(state.active);
    if (!c) return;

    const rTitle = q('rTitle');
    if (rTitle) rTitle.textContent = c._isReal ? c.title : `${state.uiLang === 'en' ? 'Demo' : '示例'} · ${c.title}`;

    const rQ = q('rQuestion');
    if (rQ) {
      const rawQ = String(
        c.question
        || state.active?.question
        || c.rawBundle?.scenario
        || state.active?.rawBundle?.scenario
        || c.report6?.sec1_summary?.assumptions?.event
        || ''
      ).trim();
      const normTitle = String(c.title || '').replace(/\s+/g, '');
      const normQ = rawQ.replace(/\s+/g, '');
      if (rawQ && normQ && normQ !== normTitle && !normTitle.includes(normQ)) {
        const lbl = state.uiLang === 'en' ? 'Question: ' : '原问题：';
        rQ.innerHTML = `<span class="r-q-lbl">${esc(lbl)}</span>${esc(rawQ)}`;
        rQ.classList.remove('hidden');
      } else {
        rQ.textContent = '';
        rQ.classList.add('hidden');
      }
    }

    q('pubBtn-video')?.classList.toggle('hidden', Boolean(c.historical_warning));
    q('rtab-replay')?.classList.toggle('hidden', Boolean(c.historical_warning || !c.replay?.length));
    if (c.historical_warning && state.pubType === 'video') state.pubType = 'posts';
    if (state.rTab === 'replay' && (c.historical_warning || !c.replay?.length)) state.rTab = 'report';
    const pubBtn = q('btnPublishPlaza');
    if (pubBtn) {
      if (c._isReal && c.projectId && !getShareToken() && !c.historical_warning) {
        pubBtn.classList.remove('hidden');
        pubBtn.classList.toggle('published', Boolean(c.published));
        pubBtn.textContent = c.published ? tr('publishedPlaza') : tr('publishPlaza');
      } else {
        pubBtn.classList.add('hidden');
      }
    }

    renderVerdictPoster();
    renderPubArticle();
    renderReport();
    renderVideoTab();
    renderDebate();
    switchPubType(state.pubType || 'posts');
    switchRTab(state.rTab);
  }

  function switchPubType(type) {
    const next = (type === 'article' || type === 'video') ? type : 'posts';
    if (next !== 'video') stopStoryboardPlay();
    state.pubType = next;
    root.querySelectorAll('[data-ref="pubSubtabs"] .pub-sub-btn').forEach(b => {
      b.classList.toggle('active', b.dataset.pub === next);
    });
    ['posts', 'article', 'video'].forEach(k => {
      q(`pub-${k}`)?.classList.toggle('hidden', k !== next);
    });
    if (next === 'article') renderPubArticle();
    if (next === 'video') {
      renderVideoTab();
      if (state.active && state.active._isReal && state.active.projectId && !state.realVideoUrl && !state.realVideoLoading && !state.videoPollTimer) {
        checkRealVideoStatus(state.active);
      }
    }
  }

  function switchRTab(t) {
    const mapped = t === 'video' ? 'verdict' : t;
    if (mapped !== 'replay') {
      arena.stop();
      arena.stopLoop();
    }
    if (mapped !== 'verdict' || state.pubType !== 'video') {
      stopStoryboardPlay();
    }
    state.rTab = mapped;
    root.querySelectorAll('[data-ref="rTabs"] .u-tab').forEach(b => {
      b.classList.toggle('active', b.dataset.rtab === mapped);
    });
    ['verdict', 'report', 'debate', 'replay'].forEach(k => {
      q(`tab-${k}`)?.classList.toggle('hidden', k !== mapped);
    });
    if (t === 'video') {
      switchPubType('video');
    } else if (mapped === 'verdict' && state.pubType === 'article') {
      renderPubArticle();
    } else if (mapped === 'verdict' && state.pubType === 'video') {
      renderVideoTab();
    }
    if (mapped === 'replay') {
      requestAnimationFrame(() => arena.loadCase(state.active, { autoStartLoop: true }));
    }
  }

  function isLegacyDummyReport6(r6) {
    if (!r6 || typeof r6 !== 'object') return true;
    if (r6.is_legacy_fallback) return true;
    const s1 = String(r6.sec1_summary?.lead || '').trim();
    const s2 = String(r6.sec2_metrics?.lead || '').trim();
    const s3 = String(r6.sec3_causal?.lead || '').trim();
    const hasRepeatedStub = Boolean(s1 && s1 === s2 && s1 === s3);
    const rows = Array.isArray(r6.sec4_matrix?.rows) ? r6.sec4_matrix.rows : [];
    const hasGenericMatrix = rows.some(r => /Core Decision Makers|Affected Cohorts/i.test(String(r?.name || '')));
    const method = String(r6.sec6_resolution?.method || '');
    return Boolean(hasRepeatedStub && (hasGenericMatrix || method === 'Multi-agent simulation artifacts'));
  }

  function renderEvidence({ heading, notice, sources }) {
    if (!notice && !sources.length) return '';
    return `<aside class="rp-sources">
      <h4>${esc(heading)}</h4>
      ${notice ? `<div role="note">${esc(notice)}</div>` : ''}
      <ul>${sources.map(s => `<li>
        <a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.title)} ↗</a>
        ${s.title !== s.host ? `<span>${esc(s.host)}</span>` : ''}
        ${(s.notes || []).map(note => `<div>${esc(note)}</div>`).join('')}
      </li>`).join('')}</ul>
    </aside>`;
  }

  function buildPubArticleData(c) {
    const en = state.uiLang === 'en';
    const art = c && !c.historical_warning && c.article && typeof c.article === 'object' ? c.article : null;
    const rawSections = Array.isArray(art?.sections) ? art.sections : [];
    const sections = rawSections
      .filter(s => s && typeof s === 'object')
      .map(s => ({
        heading: String(s.heading ?? s.h ?? s.title ?? '').trim(),
        body: String(s.body ?? s.b ?? s.text ?? '').trim(),
        bullets: Array.isArray(s.bullets)
          ? s.bullets.map(x => String(x || '').trim()).filter(Boolean)
          : [],
      }))
      .filter(s => s.body || s.bullets.length);

    if (art && sections.length) {
      const title = stripMdHeadingPrefix(art.title || c.title);
      const lead = String(art.lead || '').trim();
      const hook = String(art.hook || art.closing || '').trim();
      const label = art.source === 'brief' ? (en ? 'BRIEF' : '简报') : (en ? 'ARTICLE' : '文章');
      const view = metricView(c, state.uiLang);
      const qualifier = view.conditional ? view.caption : '';
      const evidence = evidenceView(
        (art.sources || art.source_note) ? art : c.report6?.sec2_metrics,
        state.uiLang,
      );
      const plain = [
        title,
        qualifier,
        lead,
        ...sections.flatMap(s => [
          s.heading,
          s.body,
          s.bullets.length ? s.bullets.map(b => `• ${b}`).join('\n') : '',
        ]),
        hook,
        evidence.plain,
      ].filter(Boolean).join('\n\n');
      return {
        title,
        label,
        qualifier,
        lead,
        sections,
        hook,
        closing: hook,
        plain,
        evidence,
        authored: true,
      };
    }

    const pub = buildPublication(c, state.uiLang);
    return {
      ...pub,
      hook: pub.closing || '',
    };
  }

  function renderPubArticle() {
    const card = q('pubArticleCard');
    if (!card || !state.active) return;
    const c = lc(state.active);
    const en = state.uiLang === 'en';
    const { title, label, qualifier, lead, sections, hook, closing, authored, evidence } = buildPubArticleData(c);
    const tailHook = hook || closing;
    const image = c.historical_warning ? '' : renderVerdictDataUrl(state.active);
    const brief = authored && c.article?.source === 'brief';
    q('paAsideTitle').textContent = label;
    q('paAsideNote').textContent = brief
      ? (en ? 'This brief summarizes the available evidence. See the report for assumptions and limitations.' : '简报概括现有依据，完整报告列出了假设和局限。')
      : authored ? tr('paAsideNote') : c.historical_warning ||
        (en ? 'Read the full report for the original tables and context.' : '原始表格和上下文请见完整报告。');
    q('btnCopyArticle').textContent = brief ? (en ? 'Copy brief' : '复制简报')
      : authored ? tr('copyArticle') : (en ? 'Copy excerpt' : '复制摘录');
    const renderBodyParas = (body) => String(body || '')
      .split(/\n{2,}/)
      .map(p => p.trim())
      .filter(Boolean)
      .map(p => `<p>${esc(p)}</p>`)
      .join('');
    card.innerHTML = `
      <div class="pa-eyebrow">${esc(label)} · #${esc(c.id)}</div>
      <h3 class="pa-title">${esc(title)}</h3>
      ${qualifier ? `<p class="vp-metric">${esc(qualifier)}</p>` : ''}
      ${lead ? `<p class="pa-lead">${esc(lead)}</p>` : ''}
      ${image ? `<div class="pa-img-wrap"><img src="${image}" alt="${en ? 'Verdict summary poster' : '结论海报'}" /></div>` : ''}
      ${sections.map(s => `
        <div class="pa-sec">
          ${s.heading ? `<h5>${esc(s.heading)}</h5>` : ''}
          ${renderBodyParas(s.body)}
          ${Array.isArray(s.bullets) && s.bullets.length ? `<ul class="pa-steps">${s.bullets.map(b => `<li>${esc(b)}</li>`).join('')}</ul>` : ''}
        </div>`).join('')}
      ${tailHook ? `<div class="pa-hook">${esc(tailHook)}</div>` : ''}
      ${renderEvidence(evidence)}
    `;
  }

  async function copyPubArticle() {
    if (!state.active) return;
    const { plain } = buildPubArticleData(lc(state.active));
    try {
      await navigator.clipboard.writeText(plain);
      toast(tr('copiedArticle'));
    } catch {
      toast(state.uiLang === 'en' ? 'Could not copy. Select the text manually.' : '复制失败，请手动选择正文。');
    }
  }

  function buildShareText(plat, pubType) {
    const raw = state.active;
    const c = lc(raw);
    if (!c) return '';
    const url = getLiveShareUrl(raw);
    const isEn = state.uiLang === 'en';
    const hasCjk = (s) => /[\u4e00-\u9fff]/.test(String(s || ''));

    const withUrl = (body) => {
      const clean = String(body || '').trim();
      if (!clean) return url;
      if (clean.includes(url) || (!raw?._isReal && clean.includes(`world.loka.global/l/${c.id}`))) {
        return clean;
      }
      return `${clean}\n\n${url}`;
    };

    if (c.historical_warning) return withUrl(`${c.title}\n\n${c.historical_warning}`);
    if (pubType === 'article') {
      const { title, qualifier, lead, plain } = buildPubArticleData(c);
      return withUrl(plat === 'x' ? [title, qualifier, lead].filter(Boolean).join('\n\n') : plain);
    }

    if (isConditional(c.metric)) {
      const body = pubType === 'video' && plat !== 'x' && c.copy?.script ? c.copy.script : c.insight;
      return withUrl([c.title, metricCaption(c), body].filter(Boolean).join('\n\n'));
    }
    if (pubType === 'video') {
      const rawScript = c.copy?.script || '';
      const script = (rawScript && (!isEn || !hasCjk(rawScript)))
        ? rawScript
        : (c.scenes || []).map((s, i) => `[0${i + 1}] ${s.t} — ${s.c}`).join('\n');
      if (plat === 'x') {
        return `${c.title}\n\n${c.stat} · ${c.insight}\n\n${url}`;
      }
      return withUrl(`${c.title}\n\n${script}`);
    }

    // posts
    if (plat === 'xhs') {
      const rawXhs = c.copy?.xhs || '';
      if (rawXhs && (!isEn || !hasCjk(rawXhs))) {
        return withUrl(rawXhs);
      }
      const bullets = (c.bars || []).slice(0, 3).map(b => `• ${b.label}: ${b.val}`).join('\n');
      return withUrl(`${c.title}\n\n${c.stat} — ${c.insight}${bullets ? `\n\n${bullets}` : ''}`);
    }

    const rawX = c.copy?.x || '';
    if (rawX) return withUrl(rawX);
    return withUrl(`${c.title}\n\n${c.stat} · ${c.insight}`);
  }

  function updateShareCount() {
    const ta = q('shareModalText');
    const cnt = q('smCharCount');
    if (ta && cnt) cnt.textContent = `${ta.value.length} ${tr('smChars')}`;
  }

  function syncShareModalUI({ preserveText = false } = {}) {
    const plat = state.sharePlat === 'xhs' ? 'xhs' : 'x';
    const setT = (ref, v) => { const el = q(ref); if (el) el.textContent = v; };

    setT('smTitle', plat === 'x' ? tr('smTitleX') : tr('smTitleXhs'));
    q('smPlatX')?.classList.toggle('active', plat === 'x');
    q('smPlatXhs')?.classList.toggle('active', plat === 'xhs');
    setT('smPlatXhs', tr('smPlatXhs'));
    setT('smTextLbl', tr('smTextLbl'));
    setT('smImgLbl', tr('smImgLbl'));
    setT('smCardExportsLbl', tr('smCardExportsLbl'));
    setT('smImgTip', plat === 'x' ? tr('smTipX') : tr('smTipXhs'));
    setT('smCancelBtn', tr('smCancel'));
    setT('smGoBtn', plat === 'x' ? tr('smGoX') : tr('smGoXhs'));

    const ta = q('shareModalText');
    if (ta && !preserveText) {
      ta.value = buildShareText(plat, state.sharePubType);
      state.shareTextTouched = false;
    }
    updateShareCount();

    const img = q('shareModalImg');
    if (img && state.active) {
      img.src = renderVerdictDataUrl(state.active);
    }

    const dlGrid = q('smDlGrid');
    if (dlGrid) {
      const primaryCard = plat === 'x'
        ? { type: 'x_summary', label: tr('cardXSummary') }
        : { type: 'xhs_cover', label: tr('cardXhsCover') };
      dlGrid.innerHTML = `
        <button type="button" class="sce-btn" data-action="export-png">${esc(tr('smDlPoster'))}</button>
        <button type="button" class="sce-btn" data-export-card="${primaryCard.type}">${esc(primaryCard.label)}</button>
        <button type="button" class="sce-btn" data-export-card="x_twodoors">${esc(tr('cardXTwoDoors'))}</button>
      `;
    }
  }

  function openShareModal(plat, pubType) {
    state.sharePlat = plat === 'xhs' ? 'xhs' : 'x';
    state.sharePubType = pubType || state.pubType || 'posts';
    state.shareTextTouched = false;
    syncShareModalUI();
    q('shareModal')?.classList.remove('hidden');

    // If this is a real owned project without a share token yet, mint it cleanly in the background
    const raw = state.active;
    if (raw && raw._isReal && raw.projectId && !raw.shareToken && isLoggedIn()) {
      mintShareLink(raw.projectId).then((data) => {
        if (!data || !data.token || state.active !== raw) return;
        raw.shareToken = data.token;
        renderVerdictPoster();
        const modal = q('shareModal');
        if (modal && !modal.classList.contains('hidden')) {
          syncShareModalUI({ preserveText: state.shareTextTouched });
        }
      }).catch(() => {});
    }
  }

  function switchSharePlatform(plat) {
    state.sharePlat = plat === 'xhs' ? 'xhs' : 'x';
    state.shareTextTouched = false;
    syncShareModalUI();
  }

  function closeShareModal() {
    q('shareModal')?.classList.add('hidden');
  }

  async function goPublishPlatform() {
    const ta = q('shareModalText');
    const txt = ta ? ta.value : '';
    try { await navigator.clipboard.writeText(txt); } catch {}
    exportPng();
    if (state.sharePlat === 'xhs') {
      window.open('https://creator.xiaohongshu.com/publish/publish', '_blank', 'noopener,noreferrer');
      toast(tr('smToastXhs'));
    } else {
      const intentUrl = `https://twitter.com/intent/tweet?text=${encodeURIComponent(txt)}`;
      window.open(intentUrl, '_blank', 'noopener,noreferrer');
      toast(tr('smToastX'));
    }
    closeShareModal();
  }

  /* ---- Sub-view 3: Streamlined Single-Column 4.2 Video Studio ---- */
  function setVideoRatio(r) {
    state.vRatio = r;
    q('vr169')?.classList.toggle('active', r === '16:9');
    q('vr916')?.classList.toggle('active', r === '9:16');
    q('vStage')?.classList.toggle('vertical', r === '9:16');
  }

  function syncVideoSubLangButtons() {
    root.querySelectorAll('[data-ref="videoSubLangSwitch"] button').forEach(b => {
      b.classList.toggle('active', b.dataset.vsublang === state.subLang);
    });
  }

  function getSelectedBonusQuotes() {
    return (state.bonusCustomQuotes || [])
      .filter(it => state.bonusPicked[it.key])
      .map(it => ({ name: it.name, role: it.role, text: it.text }));
  }

  function renderVideoTab() {
    const c = lc(state.active);
    if (!c) return;
    const dlLabel = state.uiLang === 'en' ? 'Download MP4' : '下载 MP4';
    const dlBtn = q('btnDlMp4');
    const dlReadyBtn = q('btnDlMp4Ready');
    if (dlBtn) dlBtn.textContent = dlLabel;
    if (dlReadyBtn) dlReadyBtn.textContent = dlLabel;

    setVideoRatio(state.vRatio);
    syncVideoSubLangButtons();
    renderVideoArea();
  }

  function renderVideoArea() {
    const c = lc(state.active);
    const stage = q('vStage');
    const genBar = q('videoGenBar');
    const genMsg = q('videoGenMsg');
    const genBtn = q('btnGenVideo');
    const dlReadyBtn = q('btnDlMp4Ready');
    const pill = q('videoStatusPill');
    if (!stage || !c) return;

    const isEn = state.uiLang === 'en';
    const subLabels = {
      bi: isEn ? 'Bilingual Subtitles' : '双语字幕',
      zh: isEn ? 'Chinese Subtitles' : '中文字幕',
      en: isEn ? 'English Subtitles' : '英文字幕',
    };
    const subLbl = subLabels[state.subLang] || subLabels.bi;
    const ratioLbl = state.vRatio === '16:9'
      ? (isEn ? '16:9 Widescreen' : '16:9 横屏')
      : (isEn ? '9:16 Vertical' : '9:16 竖屏');

    const hasRealMp4 = Boolean(c._isReal && state.realVideoUrl);
    if (hasRealMp4) {
      stopStoryboardPlay();
      stage.classList.remove('is-cover', 'is-rendering');
      stage.classList.add('has-video');
      stage.innerHTML = `<video class="v2-real-video" controls playsinline src="${esc(state.realVideoUrl)}"></video>`;
      if (pill) {
        pill.textContent = tr('videoReady');
        pill.className = 'video-status-pill ready';
        pill.classList.remove('hidden');
      }
      genBar?.classList.remove('hidden');
      dlReadyBtn?.classList.remove('hidden');
      const canRegen = Boolean(c._isReal && c.projectId && !getShareToken() && isLoggedIn());
      const durVal = Number(state.realVideoStatus?.duration_s || 0);
      const durStr = durVal > 0 ? ` · ${Math.round(durVal)}s` : '';
      if (genMsg) {
        genMsg.textContent = isEn
          ? `4.2 MP4 ready · ${ratioLbl} · ${subLbl}${durStr}`
          : `4.2 解说视频已就绪 · ${ratioLbl} · ${subLbl}${durStr}`;
      }
      if (genBtn) {
        genBtn.classList.toggle('hidden', !canRegen);
        genBtn.disabled = false;
        genBtn.textContent = tr('regenRealVideo');
      }
      return;
    }

    // 4.2 Editorial Warm Obsidian Cinema Cover / Launcher / Live Render HUD
    stopStoryboardPlay();
    stage.classList.remove('has-video');
    stage.classList.add('is-cover');
    genBar?.classList.add('hidden');
    dlReadyBtn?.classList.add('hidden');

    const st = state.realVideoStatus;
    const isRendering = Boolean(
      c._isReal && c.projectId && !getShareToken() &&
      st && (st.status === 'running' || st.status === 'queued' || st.status === 'rendering')
    );
    const isError = Boolean(
      c._isReal && c.projectId && !getShareToken() &&
      st && st.status === 'error'
    );
    stage.classList.toggle('is-rendering', isRendering);

    const isNeg = c.tone === 'neg';
    const statClass = isNeg ? 'vc42-stat is-neg' : 'vc42-stat';
    const insightText = String(c.insight || c.sub || '').trim();
    const shortId = String(c.id || c.projectId || '').replace(/^proj_/i, '').slice(0, 8).toUpperCase();

    if (isRendering) {
      const pctNum = typeof st.progress === 'number' ? Math.max(3, Math.min(99, Math.round(st.progress))) : 8;
      const stageTxt = String(st.stage || (isEn ? 'Synthesizing voiceover & cinema frames…' : '正在合成旁白与 4.2 社论镜头…')).trim();
      if (pill) {
        pill.textContent = `${tr('videoRendering')} ${pctNum}%`;
        pill.className = 'video-status-pill';
        pill.classList.remove('hidden');
      }
      stage.innerHTML = `
        <div class="vc42-frame">
          <div class="vc42-top">
            <span class="vc42-brand">LOKA WORLD · 4.2 FILM</span>
            <span class="vc42-spec">${esc(ratioLbl)} · ${esc(subLbl)}</span>
          </div>
          <div class="vc42-render-hud">
            <div class="vc42-render-badge">
              <span class="vc42-pulse"></span>
              <span>${esc(isEn ? 'RENDERING IN PROGRESS' : '4.2 引擎后台渲染中')}</span>
            </div>
            <div class="vc42-render-pct num">${pctNum}%</div>
            <div class="vc42-progress-track">
              <div class="vc42-progress-fill" style="width:${pctNum}%;"></div>
            </div>
            <p class="vc42-render-stage">${esc(stageTxt)}</p>
            <p class="vc42-render-safe">${esc(isEn ? 'Running on server — refreshing or switching tabs will not interrupt rendering' : '任务运行在服务器后台 · 刷新页面或切到其他标签都不会中断')}</p>
          </div>
          <div class="vc42-foot">
            <span>#${esc(shortId)}</span>
            <span>${esc(c.title)}</span>
          </div>
        </div>
      `;
      return;
    }

    pill?.classList.add('hidden');
    let ctaHtml = '';
    if (c._isReal && c.projectId && state.realVideoLoading) {
      ctaHtml = `
        <div class="vc42-render-badge">
          <span class="vc42-pulse"></span>
          <span>${esc(isEn ? 'Loading rendered 4.2 MP4…' : '正在加载已生成的 4.2 视频 MP4…')}</span>
        </div>
      `;
    } else if (c._isReal && c.projectId && !getShareToken()) {
      const btnLabel = isError
        ? (isEn ? 'Retry 4.2 Editorial Video MP4' : '重新生成 4.2 解说视频 MP4')
        : (isEn ? 'Render 4.2 Editorial Video MP4' : '生成 4.2 解说视频 MP4');
      const errNote = isError
        ? `<p class="vc42-err">${esc(st.error || (isEn ? 'Last render failed, please retry.' : '上次渲染中断，点击重试'))}</p>`
        : '';
      const subNote = isEn
        ? 'AI voiceover · Documentary piano BGM · ~2–4 min (runs in background)'
        : 'AI 旁白配音 · 纪录片钢琴 BGM · 约 2–4 分钟（支持后台渲染）';
      ctaHtml = `
        ${errNote}
        <button type="button" class="vc42-cta" data-action="generate-video">
          <span class="vc42-cta-ico">▶</span>
          <span>${esc(btnLabel)}</span>
        </button>
        <p class="vc42-hint">${esc(subNote)}</p>
      `;
    } else if (c._isReal && getShareToken()) {
      ctaHtml = `
        <div class="vc42-readonly-pill">${esc(isEn ? 'The author has not rendered a video for this simulation yet.' : '作者尚未渲染该推演的解说视频')}</div>
      `;
    } else {
      ctaHtml = `
        <button type="button" class="vc42-cta is-outline" data-action="remix-current">
          <span>${esc(isEn ? 'Run Your Own Simulation & Render MP4 ↗' : '基于此案例运行推演并生成 MP4 ↗')}</span>
        </button>
        <p class="vc42-hint">${esc(isEn ? 'Showcase preview · Run a live simulation to render a custom 4.2 MP4' : '广场精选案例 · 运行你的专属推演即可一键渲染 4.2 真人解说 MP4')}</p>
      `;
    }

    stage.innerHTML = `
      <div class="vc42-frame">
        <div class="vc42-top">
          <span class="vc42-brand">LOKA WORLD · 4.2 EDITORIAL</span>
          <span class="vc42-spec">${esc(ratioLbl)} · ${esc(subLbl)}</span>
        </div>
        <div class="vc42-center">
          ${isConditional(c.metric) ? `<span class="vc42-measure">${esc(metricCaption(c))}</span>` : ''}
          <div class="${statClass} num${isConditional(c.metric) ? ' conditional' : ''}">${esc(c.stat)}</div>
          <h5 class="vc42-title">${esc(c.title)}</h5>
          ${insightText ? `<p class="vc42-insight">${esc(insightText)}</p>` : ''}
        </div>
        <div class="vc42-action-zone">
          ${ctaHtml}
        </div>
      </div>
    `;
  }

  function syncVideoVoiceSelectUI() {
    const sel = q('videoVoiceSelect');
    if (!sel) return;
    const isEn = state.uiLang === 'en';
    const labels = isEn
      ? {
          male_calm: 'Calm Male (Andrew)',
          female_warm: 'Warm Female (Ava)',
          male_anchor: 'Anchor Male (Brian)',
          female_bright: 'Bright Female (Emma)',
        }
      : {
          male_calm: '沉稳男声（云希）',
          female_warm: '知性女声（晓晓）',
          male_anchor: '播音男声（云扬）',
          female_bright: '轻快女声（晓伊）',
        };
    [...sel.options].forEach(opt => {
      if (labels[opt.value]) opt.textContent = labels[opt.value];
    });
    sel.value = state.videoVoice || 'male_calm';
    const lbl = q('lblVideoVoice');
    if (lbl) lbl.textContent = isEn ? 'Voice' : '音色';
  }

  async function checkRealVideoStatus(caseObj) {
    if (!caseObj || !caseObj._isReal || !caseObj.projectId || caseObj.historical_warning) return;
    stopVideoPoll();
    try {
      const st = await getVideoStatus(caseObj.projectId, caseObj.shareToken || null);
      if (!state.active || state.active.projectId !== caseObj.projectId || state.screen !== 3) return;
      state.realVideoStatus = st;
      if (st && st.voice_profile && !state.videoVoiceTouched) {
        state.videoVoice = st.voice_profile;
        syncVideoVoiceSelectUI();
      }
      if (st && (st.status === 'done' || st.status === 'ready' || st.status === 'completed' || st.has_video)) {
        if (!state.realVideoUrl && !state.realVideoLoading) {
          state.realVideoLoading = true;
          renderVideoArea();
          try {
            const url = await fetchAuthorizedVideoBlobUrl(caseObj.projectId, caseObj.shareToken || null);
            if (!state.active || state.active.projectId !== caseObj.projectId) {
              if (url.startsWith('blob:')) URL.revokeObjectURL(url);
              state.realVideoLoading = false;
              return;
            }
            revokeVideoBlob();
            if (url.startsWith('blob:')) state.realVideoBlobUrl = url;
            state.realVideoUrl = url;
            state.active.videoReady = true;
          } catch (e) {
            console.warn('[v2] video blob fetch failed:', e);
          } finally {
            state.realVideoLoading = false;
          }
        }
        renderVideoArea();
        return;
      }
      renderVideoArea();
      if (st && (st.status === 'running' || st.status === 'queued' || st.status === 'rendering')) {
        state.videoPollTimer = setTimeout(() => checkRealVideoStatus(caseObj), 3000);
      }
    } catch {
      state.realVideoLoading = false;
      renderVideoArea();
    }
  }

  async function handleGenerateVideo() {
    const c = state.active;
    if (!c || !c._isReal || !c.projectId) return;
    if (!isLoggedIn()) {
      openLoginModal();
      return;
    }
    const force = Boolean(state.realVideoUrl);
    revokeVideoBlob();
    state.realVideoUrl = null;
    state.realVideoStatus = { status: 'running', stage: 'Script & TTS…', progress: 5 };
    renderVideoArea();
    try {
      const st = await triggerVideoGeneration(c.projectId, {
        aspect: state.vRatio,
        subLang: state.subLang,
        voice: state.videoVoice || 'male_calm',
        bonusQuotes: getSelectedBonusQuotes(),
        force,
      });
      state.realVideoStatus = st || { status: 'running', progress: 10 };
      renderVideoArea();
      state.videoPollTimer = setTimeout(() => checkRealVideoStatus(c), 2500);
    } catch (err) {
      state.realVideoStatus = null;
      renderVideoArea();
      toast(err.message || 'Video generation failed');
    }
  }

  function toggleStoryboardPlay() {
    if (state.vPlaying) {
      stopStoryboardPlay();
      return;
    }
    const c = lc(state.active);
    const totalSec = Number(c.sec) || 45;
    if (state.vSec >= totalSec - 1) {
      state.vSec = 0;
      state.vScene = 0;
    }
    state.vPlaying = true;
    const b = q('playBtn');
    if (b) b.textContent = '❚❚';
    state.vTimer = setInterval(() => {
      state.vSec += 1;
      if (state.vSec >= totalSec) {
        state.vSec = totalSec;
        renderVideoArea();
        stopStoryboardPlay();
        return;
      }
      const nScenes = Math.max(1, (c.scenes || []).length);
      state.vScene = Math.min(nScenes - 1, Math.floor((state.vSec / totalSec) * nScenes));
      renderVideoArea();
    }, 420);
  }

  /* ---- Minimal Paper-White 4:5 Poster Renderer (1080×1350 Canvas) ---- */
  function renderVerdictDataUrl(raw) {
    const src = raw || state.active;
    const c = lc(src);
    if (!c) return '';
    const isEn = state.uiLang === 'en';
    const isNeg = c.tone === 'neg';
    const agents = c.agents || TIERS[state.tier]?.agents;
    const hk = getPosterHookCopy(src, isEn);
    const segs = c.content_version >= 3 ? c.bars : computeMonolithShares(c.bars);

    const P = {
      bg: '#f8f8f6',
      fg: '#111111',
      muted: 'rgba(17,17,17,0.56)',
      sub: 'rgba(17,17,17,0.78)',
      stat: isNeg ? '#c81e1e' : '#1d4ed8',
      segs: [isNeg ? '#c81e1e' : '#1d4ed8', '#cbd5e1', '#e2e8f0', '#e5e7eb'],
      leadVal: isNeg ? '#c81e1e' : '#1d4ed8',
      line: 'rgba(17,17,17,0.11)',
      border: '#e4e4df',
      qrBorder: '#e4e4df',
    };

    const W = 1080;
    const H = 1350;
    const padX = 76;
    const innerW = W - padX * 2;
    const cv = document.createElement('canvas');
    cv.width = W;
    cv.height = H;
    const ctx = cv.getContext('2d');

    const DISPLAY = '"Familjen Grotesk", "Plus Jakarta Sans", -apple-system, "PingFang SC", sans-serif';
    const BODY = '"Plus Jakarta Sans", -apple-system, "PingFang SC", "Hiragino Sans GB", sans-serif';
    const MONO = 'ui-monospace, SFMono-Regular, Menlo, monospace';

    // Clean solid paper-white surface
    ctx.fillStyle = P.bg;
    ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = P.border;
    ctx.lineWidth = 2;
    ctx.strokeRect(1, 1, W - 2, H - 2);

    // Minimal top bar: 2x2 pixel mark + LOKA WORLD | #ID · N AGENTS
    const px0 = padX;
    const py0 = 64;
    ctx.fillStyle = P.fg;
    canvasRoundRectPath(ctx, px0, py0, 11, 11, 2); ctx.fill();
    canvasRoundRectPath(ctx, px0 + 15, py0, 11, 11, 2); ctx.fill();
    canvasRoundRectPath(ctx, px0, py0 + 15, 11, 11, 2); ctx.fill();
    ctx.globalAlpha = 0.35;
    canvasRoundRectPath(ctx, px0 + 15, py0 + 15, 11, 11, 2); ctx.fill();
    ctx.globalAlpha = 1;

    ctx.textAlign = 'left';
    ctx.font = `800 22px ${BODY}`;
    ctx.fillText('LOKA WORLD', px0 + 42, py0 + 21);

    const metaStr = `#${c.id} · ${agents} AGENTS`;
    ctx.fillStyle = P.muted;
    ctx.font = `600 20px ${MONO}`;
    ctx.fillText(metaStr, W - padX - ctx.measureText(metaStr).width, py0 + 20);

    // Focus 1: Question title
    ctx.fillStyle = P.fg;
    ctx.font = `700 46px ${DISPLAY}`;
    const qLines = wrapCanvasLines(ctx, c.title, innerW, 3);
    qLines.forEach((ln, idx) => ctx.fillText(ln, padX, 192 + idx * 62));
    const qBottom = 192 + (Math.max(1, qLines.length) - 1) * 62 + 12;

    // Focus 2: Oversized verdict figure + single crisp takeaway
    const statStr = String(c.stat || '');
    if (c.metric && !c.historical_warning) {
      ctx.fillStyle = P.muted;
      ctx.font = `600 24px ${BODY}`;
      ctx.fillText(metricCaption(c), padX, qBottom + 42, innerW);
    }
    const statPx = statStr.length > 11 ? 86 : (statStr.length > 8 ? 106 : 132);
    const statBaseY = qBottom + 64 + statPx * 0.85;
    ctx.fillStyle = P.stat;
    ctx.font = `800 ${statPx}px ${DISPLAY}`;
    ctx.fillText(statStr, padX - 4, statBaseY, innerW);

    ctx.fillStyle = P.sub;
    ctx.font = `500 29px ${BODY}`;
    const insLines = wrapCanvasLines(ctx, stripMdHeadingPrefix(c.insight), innerW - 16, 3);
    const insStartY = statBaseY + 52;
    insLines.forEach((ln, idx) => ctx.fillText(ln, padX, insStartY + idx * 42));
    const verdictBottom = insStartY + (Math.max(1, insLines.length) - 1) * 42 + 16;

    // Focus 3: Micro trend sparkline + monolith ratio strip + open typography grid
    const divFootY = 1086;
    const isFour = segs.length >= 4;
    const specH = isFour ? 164 : 78;
    const dataBlockH = 24 + 34 + specH;

    // Draw clean micro sparkline if room permits
    const vals = extractReplaySeries(c);
    const sparkTop = verdictBottom + 28;
    const sparkH = 92;
    const minDataTop = sparkTop + sparkH + 34;
    const maxDataTop = divFootY - 46 - dataBlockH;
    const drawSpark = vals.length >= 2 && minDataTop <= maxDataTop + 18;
    if (drawSpark) {
      const sMin = Math.min(...vals);
      const sMax = Math.max(...vals);
      const sSpan = (sMax - sMin) || 1;
      const rep = Array.isArray(c.replay) ? c.replay : [];
      const sPts = vals.map((v, i) => ({
        x: padX + (i / Math.max(1, vals.length - 1)) * innerW,
        y: sparkTop + 14 + (1 - (v - sMin) / sSpan) * (sparkH - 36),
        lbl: rep[i]?.r || `R${i + 1}`,
        valStr: rep[i]?.v || String(v),
      }));
      const baseLineY = sparkTop + sparkH - 22;

      ctx.strokeStyle = 'rgba(17,17,17,0.09)';
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(padX, baseLineY);
      ctx.lineTo(W - padX, baseLineY);
      ctx.stroke();

      // Area fill
      const sGrad = ctx.createLinearGradient(0, sparkTop, 0, baseLineY);
      sGrad.addColorStop(0, isNeg ? 'rgba(200,30,30,0.14)' : 'rgba(29,78,216,0.14)');
      sGrad.addColorStop(1, 'rgba(248,248,246,0)');
      ctx.beginPath();
      sPts.forEach((p, i) => (i === 0 ? ctx.moveTo(p.x, p.y) : ctx.lineTo(p.x, p.y)));
      ctx.lineTo(sPts[sPts.length - 1].x, baseLineY);
      ctx.lineTo(sPts[0].x, baseLineY);
      ctx.closePath();
      ctx.fillStyle = sGrad;
      ctx.fill();

      // Stroke line
      ctx.beginPath();
      sPts.forEach((p, i) => (i === 0 ? ctx.moveTo(p.x, p.y) : ctx.lineTo(p.x, p.y)));
      ctx.strokeStyle = P.stat;
      ctx.lineWidth = 4;
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';
      ctx.stroke();

      // Pivot dot & end dot
      const pv = sPts[Math.min(sPts.length - 1, Math.max(1, Math.floor((sPts.length - 1) * 0.6)))];
      const pEnd = sPts[sPts.length - 1];
      ctx.beginPath();
      ctx.arc(pv.x, pv.y, 7, 0, Math.PI * 2);
      ctx.fillStyle = '#d97757';
      ctx.fill();
      ctx.beginPath();
      ctx.arc(pEnd.x, pEnd.y, 7.5, 0, Math.PI * 2);
      ctx.fillStyle = P.stat;
      ctx.fill();

      ctx.fillStyle = P.muted;
      ctx.font = `500 18px ${MONO}`;
      ctx.textAlign = 'left';
      ctx.fillText(`${sPts[0].lbl} · ${sPts[0].valStr}`, padX, sparkTop + sparkH);
      ctx.textAlign = 'right';
      ctx.fillStyle = P.fg;
      ctx.font = `700 18px ${MONO}`;
      ctx.fillText(`${pEnd.lbl} · ${pEnd.valStr}`, W - padX, sparkTop + sparkH);
      ctx.textAlign = 'left';
    }

    const dataTop = drawSpark
      ? Math.min(maxDataTop, minDataTop)
      : Math.max(verdictBottom + 44, Math.min(maxDataTop, verdictBottom + 64));

    let curX = padX;
    const segGap = 6;
    const totalGap = Math.max(0, segs.length - 1) * segGap;
    const availW = innerW - totalGap;
    if (!(c.content_version >= 3)) segs.forEach((seg, i) => {
      const isLast = i === segs.length - 1;
      const sw = isLast ? (padX + innerW - curX) : Math.round((seg.pct / 100) * availW);
      canvasRoundRectPath(ctx, curX, dataTop, Math.max(12, sw), 24, 4);
      ctx.fillStyle = P.segs[i] || P.segs[P.segs.length - 1];
      ctx.fill();
      curX += sw + segGap;
    });

    const cols = segs.length > 4 ? 3 : isFour ? 2 : Math.max(1, segs.length);
    const gGapX = isFour ? 44 : 28;
    const gGapY = 28;
    const cellW = (innerW - gGapX * (cols - 1)) / cols;
    const specStartY = dataTop + 24 + 34;
    segs.forEach((seg, i) => {
      const col = i % cols;
      const row = Math.floor(i / cols);
      const sx = padX + col * (cellW + gGapX);
      const sy = specStartY + row * (64 + gGapY);
      ctx.fillStyle = P.muted;
      ctx.font = `500 21px ${BODY}`;
      ctx.fillText(wrapCanvasLines(ctx, seg.label, cellW, 1)[0] || '', sx, sy + 20);
      ctx.fillStyle = seg.lead ? P.leadVal : P.fg;
      ctx.font = `700 30px ${DISPLAY}`;
      ctx.fillText(wrapCanvasLines(ctx, seg.val, cellW, 1)[0] || '', sx, sy + 58);
    });

    // Focus 4: Minimal footer (1px hairline + hook + anchor/date + URL | clean QR)
    ctx.strokeStyle = P.line;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(padX, divFootY);
    ctx.lineTo(W - padX, divFootY);
    ctx.stroke();

    const qrSize = 166;
    const qrPad = 11;
    const qrX = W - padX - qrSize;
    const qrY = divFootY + 48;
    const leftMaxW = qrX - padX - 40;

    ctx.fillStyle = P.fg;
    ctx.font = `700 31px ${DISPLAY}`;
    const ctaLines = wrapCanvasLines(ctx, hk.cta, leftMaxW, 2);
    const ctaY = ctaLines.length > 1 ? divFootY + 90 : divFootY + 104;
    ctaLines.forEach((ln, idx) => ctx.fillText(ln, padX, ctaY + idx * 40));

    const metaParts = [c.seed, c.due ? `${tr('duePrefix')} ${c.due}` : ''].filter(Boolean).join(' · ');
    let nextY = ctaY + (Math.max(1, ctaLines.length) - 1) * 40 + 38;
    if (metaParts) {
      ctx.fillStyle = P.muted;
      ctx.font = `500 20px ${BODY}`;
      ctx.fillText(wrapCanvasLines(ctx, metaParts, leftMaxW, 1)[0] || '', padX, nextY);
      nextY += 34;
    }

    ctx.fillStyle = P.muted;
    ctx.font = `500 21px ${MONO}`;
    ctx.fillText(wrapCanvasLines(ctx, hk.displayUrl, leftMaxW, 1)[0] || hk.displayUrl, padX, nextY);

    canvasRoundRectPath(ctx, qrX, qrY, qrSize, qrSize, 14);
    ctx.fillStyle = '#ffffff';
    ctx.fill();
    ctx.strokeStyle = P.qrBorder;
    ctx.lineWidth = 2;
    ctx.stroke();

    const mat = buildQrMatrix(hk.url);
    const qz = 2;
    const cell = (qrSize - qrPad * 2) / (mat.length + qz * 2);
    ctx.fillStyle = '#111111';
    for (let r = 0; r < mat.length; r++) {
      for (let col = 0; col < mat.length; col++) {
        if (mat[r][col]) {
          ctx.fillRect(qrX + qrPad + (col + qz) * cell, qrY + qrPad + (r + qz) * cell, cell + 0.35, cell + 0.35);
        }
      }
    }

    return cv.toDataURL('image/png');
  }

  function exportPng() {
    const c = lc(state.active);
    if (!c) return;
    const filename = `loka-world-${c.id}.png`;
    const a = document.createElement('a');
    a.download = filename;
    a.href = renderVerdictDataUrl(state.active);
    document.body.appendChild(a);
    a.click();
    a.remove();
    toast(state.uiLang === 'en' ? `Saved ${filename}` : `已下载 4:5 结论图 ${filename}`);
  }

  /* ---- Ellie's 3 Editorial Social Cards: High-Craft Canvas Fallback Renderer ---- */
  function canvasRoundRectPath(ctx, x, y, w, h, r) {
    const rad = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + rad, y);
    ctx.arcTo(x + w, y, x + w, y + h, rad);
    ctx.arcTo(x + w, y + h, x, y + h, rad);
    ctx.arcTo(x, y + h, x, y, rad);
    ctx.arcTo(x, y, x + w, y, rad);
    ctx.closePath();
  }

  function wrapCanvasLines(ctx, text, maxWidth, maxLines = 3) {
    const raw = String(text || '').replace(/\s+/g, ' ').trim();
    if (!raw) return [];
    // Tokenize keeping CJK characters individual and Latin words intact
    const tokens = raw.match(/[\u3000-\u9fff\uf900-\ufaff\uff00-\uffef]|[^\s\u3000-\u9fff\uf900-\ufaff\uff00-\uffef]+\s*|\s+/g) || [raw];
    const lines = [];
    let cur = '';
    for (let i = 0; i < tokens.length; i++) {
      const tok = tokens[i];
      const test = cur ? (cur + tok) : tok.trimStart();
      if (ctx.measureText(test).width <= maxWidth) {
        cur = test;
      } else {
        if (cur) lines.push(cur.trimEnd());
        cur = tok.trimStart();
        if (lines.length === maxLines - 1) {
          // Consume remaining tokens into final line with ellipsis if needed
          const rest = (cur + tokens.slice(i + 1).join('')).trim();
          let clipped = rest;
          if (ctx.measureText(clipped).width > maxWidth) {
            while (clipped.length > 1 && ctx.measureText(`${clipped}…`).width > maxWidth) {
              clipped = clipped.slice(0, -1);
            }
            clipped = `${clipped.trimEnd()}…`;
          }
          lines.push(clipped);
          return lines;
        }
      }
    }
    if (cur.trim()) lines.push(cur.trimEnd());
    return lines.slice(0, maxLines);
  }

  function drawWrappedText(ctx, text, x, y, maxWidth, lineHeight, maxLines = 3) {
    const lines = wrapCanvasLines(ctx, text, maxWidth, maxLines);
    lines.forEach((ln, idx) => {
      ctx.fillText(ln, x, y + idx * lineHeight);
    });
    return lines.length;
  }

  function pickTwoDoorsPayload(c, isEn) {
    const bars = Array.isArray(c.bars) ? c.bars : [];
    const insts = Array.isArray(c.insts) ? c.insts : [];
    const cohorts = Array.isArray(c.cohorts) ? c.cohorts : [];
    const sent = Array.isArray(c.sent) && c.sent.length === 3 ? c.sent : [40, 22, 38];
    const cmp = c.compare || { left: c.stat, right: '' };
    const hasPathB = Boolean(c.slots && c.slots.pathB);

    const negBars = bars.filter(b => b.tone === 'neg' || String(b.val || '').startsWith('-'));
    const posBars = bars.filter(b => b.tone !== 'neg' && !String(b.val || '').startsWith('-'));

    const isNegHero = c.tone === 'neg' || String(c.stat || '').trim().startsWith('-');
    const doorALabel = hasPathB
      ? `${isEn ? 'DOOR A' : '门 A'} · ${String(c.slots.target || '').slice(0, 22)}`
      : (isEn ? 'DOOR A · UNBUFFERED / RISK' : '门 A · 无缓冲 / 冲击路径');
    const doorBLabel = hasPathB
      ? `${isEn ? 'DOOR B' : '门 B'} · ${String(c.slots.pathB || '').slice(0, 22)}`
      : (isEn ? 'DOOR B · HEDGED / OPTIMAL' : '门 B · 缓冲对冲 / 破局路径');

    const doorAStat = isNegHero
      ? String(c.stat || '—')
      : String(negBars[0]?.val || `${sent[2]}%`);
    const doorASub = isNegHero
      ? (negBars[0]?.label || cmp.left || (isEn ? 'Primary shock metric' : '核心承压指标'))
      : (negBars[0]?.label || cmp.right || (isEn ? 'Downside risk cohort' : '受损 / 风险敞口'));

    const doorBStat = isNegHero
      ? String(posBars[0]?.val || '—')
      : String(c.stat || posBars[0]?.val || `${sent[0]}%`);
    const doorBSub = isNegHero
      ? (posBars[0]?.label || (isEn ? 'With 60% buffer / hedge' : '叠加 60% 缓冲干预后'))
      : (posBars[0]?.label || cmp.left || (isEn ? 'Winning / hedged path' : '占优 / 稳态路径'));

    const doorABullets = [
      negBars[0] ? `${negBars[0].label}: ${negBars[0].val}` : (c.insight || ''),
      negBars[1] ? `${negBars[1].label}: ${negBars[1].val}` : (cohorts[0] ? `${cohorts[0].name} — ${cohorts[0].d}` : ''),
      insts[0] ? `${insts[0].name} (${insts[0].w}): ${insts[0].d}` : (c.quotes?.[0]?.text || ''),
    ].filter(Boolean).slice(0, 3);

    const thresholdLine = c.report6?.sec5_sensitivity?.lead
      || c.report?.[3]?.b
      || c.insight
      || '';
    const doorBBullets = [
      posBars[0] ? `${posBars[0].label}: ${posBars[0].val}` : (isEn ? `Hedged outcome shifts toward ${doorBStat}` : `对冲干预后核心指标收敛至 ${doorBStat}`),
      posBars[1] ? `${posBars[1].label}: ${posBars[1].val}` : (insts[1] ? `${insts[1].name} (${insts[1].w}): ${insts[1].d}` : ''),
      cohorts[1] ? `${cohorts[1].name} — ${cohorts[1].d}` : thresholdLine,
    ].filter(Boolean).slice(0, 3);

    return {
      doorALabel,
      doorAStat,
      doorASub,
      doorABullets,
      doorBLabel,
      doorBStat,
      doorBSub,
      doorBBullets,
      thirdTakeaway: thresholdLine,
    };
  }

  function exportEditorialCardCanvas(cardType, c) {
    if (!c || c.metric || c.historical_warning) return null;
    const isEn = state.uiLang === 'en';
    const SERIF = '"Noto Serif SC", "Songti SC", "STSong", Georgia, "Times New Roman", serif';
    const SANS = '"Plus Jakarta Sans", -apple-system, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif';
    const DISPLAY = '"Familjen Grotesk", "Plus Jakarta Sans", -apple-system, "PingFang SC", sans-serif';

    const agents = c.agents || TIERS[state.tier]?.agents;
    const rounds = c.rounds || TIERS[state.tier]?.rounds;
    const bars = Array.isArray(c.bars) ? c.bars : [];
    const sent = Array.isArray(c.sent) && c.sent.length === 3 ? c.sent : [40, 22, 38];
    const replay = Array.isArray(c.replay) && c.replay.length ? c.replay : [{ r: 'R4', v: c.stat, d: c.insight }];
    const pivot = replay[Math.min(3, replay.length - 1)] || replay[0];
    const threshold = c.report6?.sec5_sensitivity?.lead || c.report?.[3]?.b || c.insight || '';
    const isNeg = c.tone === 'neg' || String(c.stat || '').trim().startsWith('-');

    const cv = document.createElement('canvas');
    const ctx = cv.getContext('2d');

    if (cardType === 'x_summary') {
      // 1600 x 900 — Warm Obsidian Editorial Summary
      cv.width = 1600;
      cv.height = 900;

      ctx.fillStyle = '#0E0E0D';
      ctx.fillRect(0, 0, 1600, 900);

      // Subtle warm editorial corner glow
      const glow = ctx.createRadialGradient(220, 120, 40, 220, 120, 760);
      glow.addColorStop(0, 'rgba(214, 178, 108, 0.11)');
      glow.addColorStop(1, 'rgba(14, 14, 13, 0)');
      ctx.fillStyle = glow;
      ctx.fillRect(0, 0, 1600, 900);

      // 4px top gradient bar
      const topGrad = ctx.createLinearGradient(0, 0, 1600, 0);
      topGrad.addColorStop(0, '#D6B472');
      topGrad.addColorStop(0.55, '#D97757');
      topGrad.addColorStop(1, '#6E9CD8');
      ctx.fillStyle = topGrad;
      ctx.fillRect(0, 0, 1600, 4);

      // Eyebrow header
      ctx.fillStyle = '#9C9488';
      ctx.font = `600 15px ${SANS}`;
      ctx.textAlign = 'left';
      ctx.fillText(isEn ? 'LOKA WORLD  ·  EDITORIAL SIMULATION BRIEF' : 'LOKA WORLD  ·  多智能体社论推演简报', 80, 56);
      ctx.textAlign = 'right';
      ctx.fillText(`#${c.id}  ·  ${agents} AGENTS  ·  ${rounds} ROUNDS`, 1520, 56);
      ctx.textAlign = 'left';

      // Champagne-gold serif title
      ctx.fillStyle = '#E8CF99';
      ctx.font = `700 40px ${SERIF}`;
      const titleLines = drawWrappedText(ctx, c.title, 80, 118, 1440, 54, 2);

      // Hairline divider under title
      const divY = titleLines > 1 ? 204 : 168;
      ctx.strokeStyle = 'rgba(245, 239, 228, 0.12)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(80, divY);
      ctx.lineTo(1520, divY);
      ctx.stroke();

      // Left column: hairline metric rows + split bar
      const colTop = divY + 34;
      const leftX = 80;
      const leftW = 696;
      ctx.fillStyle = '#D6B472';
      ctx.font = `700 13px ${SANS}`;
      ctx.fillText(isEn ? 'KEY METRIC SHIFTS' : '核心指标传导', leftX, colTop);

      const shownBars = bars.slice(0, 4);
      const rowStep = shownBars.length <= 3 ? 96 : 82;
      shownBars.forEach((b, i) => {
        const ry = colTop + 36 + i * rowStep;
        ctx.fillStyle = '#EAE4DA';
        ctx.font = `500 20px ${SANS}`;
        ctx.textAlign = 'left';
        const lbl = String(b.label || '');
        ctx.fillText(lbl.length > 26 ? `${lbl.slice(0, 25)}…` : lbl, leftX, ry, 460);

        const barNeg = b.tone === 'neg' || String(b.val || '').startsWith('-');
        ctx.fillStyle = barNeg ? '#E56353' : (b.tone === 'blue' ? '#79A8EA' : '#D6B472');
        ctx.font = `700 24px ${DISPLAY}`;
        ctx.textAlign = 'right';
        ctx.fillText(String(b.val || ''), leftX + leftW, ry, 210);
        ctx.textAlign = 'left';

        // Thin progress bar
        const pct = Math.max(6, Math.min(100, Number(b.pct) || 55));
        ctx.fillStyle = 'rgba(255, 255, 255, 0.08)';
        canvasRoundRectPath(ctx, leftX, ry + 14, leftW, 6, 3);
        ctx.fill();
        ctx.fillStyle = barNeg ? '#D84E3E' : (b.tone === 'blue' ? '#568CE0' : '#C9A45C');
        canvasRoundRectPath(ctx, leftX, ry + 14, Math.round((leftW * pct) / 100), 6, 3);
        ctx.fill();

        // Hairline separator
        if (i < shownBars.length - 1) {
          ctx.strokeStyle = 'rgba(245, 239, 228, 0.07)';
          ctx.beginPath();
          ctx.moveTo(leftX, ry + rowStep - 24);
          ctx.lineTo(leftX + leftW, ry + rowStep - 24);
          ctx.stroke();
        }
      });

      // Left bottom split bar
      const splitY = 648;
      const cmp = c.compare || { left: `${sent[0]}%`, right: `${sent[2]}%`, pct: sent[0] };
      ctx.fillStyle = '#9C9488';
      ctx.font = `600 13px ${SANS}`;
      ctx.fillText(isEn ? 'TENSION SPLIT' : '阵营张力对比', leftX, splitY);

      ctx.fillStyle = '#EAE4DA';
      ctx.font = `600 17px ${SANS}`;
      ctx.fillText(String(cmp.left || ''), leftX, splitY + 28, 340);
      ctx.textAlign = 'right';
      ctx.fillStyle = '#A8A095';
      ctx.fillText(String(cmp.right || ''), leftX + leftW, splitY + 28, 340);
      ctx.textAlign = 'left';

      const splitPct = Math.max(15, Math.min(85, Number(cmp.pct) || sent[0] || 60));
      const fillW = Math.round((leftW * splitPct) / 100);
      ctx.fillStyle = isNeg ? '#D84E3E' : '#568CE0';
      canvasRoundRectPath(ctx, leftX, splitY + 42, fillW - 3, 10, 5);
      ctx.fill();
      ctx.fillStyle = 'rgba(245, 239, 228, 0.16)';
      canvasRoundRectPath(ctx, leftX + fillW + 3, splitY + 42, leftW - fillW - 3, 10, 5);
      ctx.fill();

      // Right column: 2x2 Editorial Stat Cards
      const rightX = 824;
      const cardW = 336;
      const cardH = 216;
      const cardGap = 24;
      const firstQuote = c.quotes?.[0];
      const cards = [
        {
          kicker: isEn ? 'HEADLINE VERDICT' : '核心裁决',
          val: String(c.stat || '—'),
          valColor: isNeg ? '#E56353' : '#E8CF99',
          sub: c.insight || '',
          big: true,
        },
        {
          kicker: isEn ? 'TURNING POINT' : '关键拐点',
          val: `${pivot.r || 'R4'} · ${pivot.v || c.stat}`,
          valColor: '#79A8EA',
          sub: pivot.d || '',
          big: false,
        },
        {
          kicker: isEn ? 'SENTIMENT SPLIT' : '场内立场分布',
          val: `${sent[0]}% / ${sent[2]}%`,
          valColor: '#EAE4DA',
          sub: isEn
            ? `Bullish ${sent[0]}% · Neutral ${sent[1]}% · Bearish ${sent[2]}%`
            : `受益支持 ${sent[0]}% · 中立 ${sent[1]}% · 受损反对 ${sent[2]}%`,
          big: false,
        },
        {
          kicker: isEn ? 'SHARPEST VOICE' : '最尖锐原声',
          val: firstQuote ? firstQuote.name : `${agents} Agents`,
          valColor: '#D6B472',
          sub: firstQuote ? `${firstQuote.text}` : `${rounds} Rounds · ${c.seed}`,
          big: false,
          isQuote: Boolean(firstQuote),
        },
      ];

      cards.forEach((cd, idx) => {
        const col = idx % 2;
        const row = Math.floor(idx / 2);
        const cx = rightX + col * (cardW + cardGap);
        const cy = colTop - 4 + row * (cardH + cardGap);

        ctx.fillStyle = idx === 0 ? 'rgba(214, 180, 114, 0.06)' : 'rgba(255, 255, 255, 0.032)';
        canvasRoundRectPath(ctx, cx, cy, cardW, cardH, 14);
        ctx.fill();
        ctx.strokeStyle = idx === 0 ? 'rgba(214, 180, 114, 0.28)' : 'rgba(245, 239, 228, 0.11)';
        ctx.lineWidth = 1;
        ctx.stroke();

        ctx.fillStyle = '#9C9488';
        ctx.font = `700 12px ${SANS}`;
        ctx.fillText(cd.kicker, cx + 22, cy + 32);

        ctx.fillStyle = cd.valColor;
        const valSize = cd.big ? (cd.val.length > 9 ? 36 : 48) : (cd.isQuote ? 24 : 30);
        ctx.font = `700 ${valSize}px ${cd.isQuote ? SERIF : DISPLAY}`;
        ctx.fillText(cd.val, cx + 22, cy + (cd.big ? 92 : 78), cardW - 44);

        ctx.fillStyle = '#C9C2B8';
        ctx.font = `${cd.isQuote ? 'italic ' : ''}400 15.5px ${cd.isQuote ? SERIF : SANS}`;
        drawWrappedText(ctx, cd.sub, cx + 22, cy + (cd.big ? 126 : 112), cardW - 44, 23, 3);
      });

      // Bottom FLIP THRESHOLD bar
      const flipY = 740;
      ctx.fillStyle = 'rgba(214, 180, 114, 0.09)';
      canvasRoundRectPath(ctx, 80, flipY, 1440, 82, 12);
      ctx.fill();
      ctx.strokeStyle = 'rgba(214, 180, 114, 0.26)';
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.fillStyle = '#D6B472';
      canvasRoundRectPath(ctx, 80, flipY, 5, 82, 2);
      ctx.fill();

      ctx.fillStyle = '#D6B472';
      ctx.font = `700 13px ${SANS}`;
      ctx.fillText(isEn ? 'FLIP THRESHOLD' : 'FLIP THRESHOLD · 反转阈值', 106, flipY + 28);
      ctx.fillStyle = '#F3EDE2';
      ctx.font = `500 18px ${SANS}`;
      drawWrappedText(ctx, threshold, 106, flipY + 58, 1390, 24, 1);

      // Footer
      ctx.fillStyle = '#7A746B';
      ctx.font = `500 14px ${SANS}`;
      ctx.fillText(`${isEn ? 'Anchor' : '现实锚点'}: ${c.seed || 'Loka World'}`, 80, 864, 960);
      ctx.textAlign = 'right';
      ctx.fillStyle = '#D6B472';
      ctx.font = `700 16px ${DISPLAY}`;
      ctx.fillText('world.loka.global', 1520, 864);
      ctx.textAlign = 'left';
    } else if (cardType === 'x_twodoors') {
      // 1200 x 900 — Warm Ivory Symmetrical Two-Door Comparison
      cv.width = 1200;
      cv.height = 900;
      const td = pickTwoDoorsPayload(c, isEn);

      ctx.fillStyle = '#FAFAF8';
      ctx.fillRect(0, 0, 1200, 900);

      // Subtle paper border
      ctx.strokeStyle = 'rgba(20, 20, 19, 0.08)';
      ctx.lineWidth = 1.5;
      ctx.strokeRect(18, 18, 1164, 864);

      // Centered eyebrow
      ctx.textAlign = 'center';
      ctx.fillStyle = '#8C857B';
      ctx.font = `600 13px ${SANS}`;
      ctx.fillText(
        isEn
          ? `LOKA WORLD  ·  TWO-DOOR COMPARISON  ·  #${c.id}`
          : `LOKA WORLD  ·  双门决策对比  ·  #${c.id}`,
        600,
        56,
      );

      // Centered Serif Title
      ctx.fillStyle = '#141413';
      ctx.font = `700 33px ${SERIF}`;
      const tLines = drawWrappedText(ctx, c.title, 600, 104, 1020, 44, 2);

      // Centered subtitle
      ctx.fillStyle = '#57534E';
      ctx.font = `400 16.5px ${SANS}`;
      drawWrappedText(ctx, c.insight, 600, tLines > 1 ? 182 : 148, 960, 24, 1);
      ctx.textAlign = 'left';

      // Symmetrical Two Doors
      const doorY = 216;
      const doorW = 516;
      const doorH = 486;
      const doors = [
        {
          x: 64,
          barColor: '#C83E32',
          softBg: 'rgba(200, 62, 50, 0.06)',
          label: td.doorALabel,
          stat: td.doorAStat,
          sub: td.doorASub,
          bullets: td.doorABullets,
        },
        {
          x: 620,
          barColor: '#1E7A4A',
          softBg: 'rgba(30, 122, 74, 0.06)',
          label: td.doorBLabel,
          stat: td.doorBStat,
          sub: td.doorBSub,
          bullets: td.doorBBullets,
        },
      ];

      doors.forEach((d) => {
        // Card surface
        ctx.save();
        canvasRoundRectPath(ctx, d.x, doorY, doorW, doorH, 16);
        ctx.fillStyle = '#FFFFFF';
        ctx.fill();
        ctx.strokeStyle = 'rgba(20, 20, 19, 0.10)';
        ctx.lineWidth = 1.25;
        ctx.stroke();

        // Clipped 6px top color bar
        ctx.clip();
        ctx.fillStyle = d.barColor;
        ctx.fillRect(d.x, doorY, doorW, 6);
        ctx.restore();

        // Door kicker pill
        ctx.fillStyle = d.softBg;
        canvasRoundRectPath(ctx, d.x + 28, doorY + 28, doorW - 56, 32, 8);
        ctx.fill();
        ctx.fillStyle = d.barColor;
        ctx.font = `700 13px ${SANS}`;
        ctx.fillText(d.label, d.x + 42, doorY + 49, doorW - 84);

        // Giant headline stat
        ctx.fillStyle = d.barColor;
        const statFont = d.stat.length > 9 ? 46 : 62;
        ctx.font = `700 ${statFont}px ${DISPLAY}`;
        ctx.fillText(d.stat, d.x + 28, doorY + 144, doorW - 56);

        // Stat subline
        ctx.fillStyle = '#57534E';
        ctx.font = `500 16px ${SANS}`;
        drawWrappedText(ctx, d.sub, d.x + 28, doorY + 178, doorW - 56, 22, 1);

        // Hairline
        ctx.strokeStyle = 'rgba(20, 20, 19, 0.09)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(d.x + 28, doorY + 206);
        ctx.lineTo(d.x + doorW - 28, doorY + 206);
        ctx.stroke();

        // 3 editorial bullets
        let by = doorY + 244;
        d.bullets.forEach((bTxt) => {
          ctx.fillStyle = d.barColor;
          ctx.fillRect(d.x + 28, by - 11, 7, 7);
          ctx.fillStyle = '#242321';
          ctx.font = `400 16.5px ${SANS}`;
          const used = drawWrappedText(ctx, bTxt, d.x + 48, by, doorW - 76, 24, 2);
          by += Math.max(2, used) * 24 + 28;
        });
      });

      // Center VS Medallion
      ctx.beginPath();
      ctx.arc(600, doorY + doorH / 2, 24, 0, Math.PI * 2);
      ctx.fillStyle = '#FAFAF8';
      ctx.fill();
      ctx.strokeStyle = 'rgba(20, 20, 19, 0.16)';
      ctx.lineWidth = 1.5;
      ctx.stroke();
      ctx.textAlign = 'center';
      ctx.fillStyle = '#141413';
      ctx.font = `700 14px ${DISPLAY}`;
      ctx.fillText('VS', 600, doorY + doorH / 2 + 5);
      ctx.textAlign = 'left';

      // Bottom 3rd-takeaway dark editorial bar
      const tkY = 728;
      ctx.fillStyle = '#161513';
      canvasRoundRectPath(ctx, 64, tkY, 1072, 96, 14);
      ctx.fill();
      ctx.fillStyle = '#D6B472';
      canvasRoundRectPath(ctx, 64, tkY, 5, 96, 2);
      ctx.fill();

      ctx.fillStyle = '#D6B472';
      ctx.font = `700 12.5px ${SANS}`;
      ctx.fillText(isEn ? '3RD TAKEAWAY  ·  THE REAL PIVOT' : '第三结论  ·  破局阈值', 90, tkY + 28);
      ctx.fillStyle = '#F5EFE4';
      ctx.font = `500 16.5px ${SANS}`;
      drawWrappedText(ctx, td.thirdTakeaway, 90, tkY + 56, 1020, 24, 2);

      // Footer
      ctx.fillStyle = '#8C857B';
      ctx.font = `500 13.5px ${SANS}`;
      ctx.fillText(`${agents} Agents · ${rounds} Rounds · ${c.seed || 'Loka World'}`, 64, 860, 760);
      ctx.textAlign = 'right';
      ctx.fillStyle = '#141413';
      ctx.font = `700 15.5px ${DISPLAY}`;
      ctx.fillText('world.loka.global', 1136, 860);
      ctx.textAlign = 'left';
    } else {
      // xhs_cover: 1200 x 1600 — Deep Obsidian Warm Amber Cinema 3:4 Cover
      cv.width = 1200;
      cv.height = 1600;

      // Deep obsidian base
      const bgGrad = ctx.createLinearGradient(0, 0, 0, 1600);
      bgGrad.addColorStop(0, '#14110D');
      bgGrad.addColorStop(0.45, '#19140E');
      bgGrad.addColorStop(1, '#0B0B0A');
      ctx.fillStyle = bgGrad;
      ctx.fillRect(0, 0, 1200, 1600);

      // Warm amber cinema radial halo
      const halo = ctx.createRadialGradient(600, 480, 40, 600, 480, 680);
      halo.addColorStop(0, 'rgba(218, 164, 88, 0.26)');
      halo.addColorStop(0.5, 'rgba(182, 118, 58, 0.09)');
      halo.addColorStop(1, 'rgba(11, 11, 10, 0)');
      ctx.fillStyle = halo;
      ctx.fillRect(0, 0, 1200, 1600);

      // Top 6px gold bar
      const gTop = ctx.createLinearGradient(0, 0, 1200, 0);
      gTop.addColorStop(0, '#B98D49');
      gTop.addColorStop(0.5, '#EAD09C');
      gTop.addColorStop(1, '#B98D49');
      ctx.fillStyle = gTop;
      ctx.fillRect(0, 0, 1200, 6);

      // Subtle inner cinema frame hairline
      ctx.strokeStyle = 'rgba(214, 180, 114, 0.16)';
      ctx.lineWidth = 1;
      ctx.strokeRect(36, 36, 1128, 1528);

      // Masthead
      ctx.textAlign = 'center';
      ctx.fillStyle = '#D6B472';
      ctx.font = `700 18px ${SANS}`;
      ctx.fillText('LOKA WORLD  ·  EDITORIAL SIMULATION', 600, 110);

      // Small metadata pill
      const metaText = `#${c.id}  ·  ${agents} AGENTS  ·  ${rounds} ROUNDS`;
      ctx.font = `600 15px ${SANS}`;
      const pillW = Math.min(440, ctx.measureText(metaText).width + 44);
      ctx.fillStyle = 'rgba(214, 180, 114, 0.10)';
      canvasRoundRectPath(ctx, 600 - pillW / 2, 134, pillW, 34, 17);
      ctx.fill();
      ctx.strokeStyle = 'rgba(214, 180, 114, 0.28)';
      ctx.stroke();
      ctx.fillStyle = '#E6CFA0';
      ctx.fillText(metaText, 600, 156);

      // Hero Stat Callout
      ctx.fillStyle = isNeg ? '#EB6B5B' : '#EED196';
      const heroStatStr = String(c.stat || '');
      const statSz = heroStatStr.length > 9 ? 76 : 108;
      ctx.font = `700 ${statSz}px ${DISPLAY}`;
      ctx.fillText(heroStatStr, 600, 324, 1020);

      // Big centered 2-line serif title
      ctx.fillStyle = '#FAF6EE';
      const titleSz = String(c.title || '').length > 36 ? 54 : 64;
      ctx.font = `700 ${titleSz}px ${SERIF}`;
      const tLines = drawWrappedText(ctx, c.title, 600, 444, 980, titleSz * 1.34, 3);

      // Gold subtitle
      const subY = 444 + tLines * (titleSz * 1.34) + 34;
      ctx.fillStyle = '#DFBD7B';
      ctx.font = `500 28px ${SANS}`;
      const subLines = drawWrappedText(ctx, c.insight, 600, subY, 920, 44, 3);

      // Gold divider with center diamond
      const divY = Math.min(930, subY + subLines * 44 + 44);
      ctx.strokeStyle = '#D6B472';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(490, divY);
      ctx.lineTo(584, divY);
      ctx.moveTo(616, divY);
      ctx.lineTo(710, divY);
      ctx.stroke();
      ctx.save();
      ctx.translate(600, divY);
      ctx.rotate(Math.PI / 4);
      ctx.fillStyle = '#D6B472';
      ctx.fillRect(-5, -5, 10, 10);
      ctx.restore();

      // Sharpest voice quote pullout
      const q0 = c.quotes?.[0];
      if (q0 && q0.text) {
        const qY = divY + 64;
        ctx.fillStyle = '#CFC7BA';
        ctx.font = `italic 400 24px ${SERIF}`;
        const qLines = drawWrappedText(ctx, q0.text, 600, qY, 900, 38, 2);
        ctx.fillStyle = '#8F877B';
        ctx.font = `500 17px ${SANS}`;
        ctx.fillText(`— ${q0.name}${q0.role ? ` · ${q0.role}` : ''}`, 600, qY + qLines * 38 + 12);
      }

      // Bottom 3-column LOKA WORLD 模拟架构 card
      const archY = 1138;
      const archX = 76;
      const archW = 1048;
      const archH = 294;
      ctx.fillStyle = 'rgba(255, 255, 255, 0.038)';
      canvasRoundRectPath(ctx, archX, archY, archW, archH, 20);
      ctx.fill();
      ctx.strokeStyle = 'rgba(214, 180, 114, 0.30)';
      ctx.lineWidth = 1.25;
      ctx.stroke();

      ctx.fillStyle = '#D6B472';
      ctx.font = `700 18px ${SANS}`;
      ctx.fillText(isEn ? 'LOKA WORLD SIMULATION ARCHITECTURE' : 'LOKA WORLD 模拟架构', 600, archY + 46);

      ctx.strokeStyle = 'rgba(214, 180, 114, 0.16)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(archX + 32, archY + 70);
      ctx.lineTo(archX + archW - 32, archY + 70);
      ctx.stroke();

      const colW = archW / 3;
      const cols = [
        {
          val: `${agents}`,
          lbl: isEn ? 'Autonomous Agents' : '独立推演智能体',
          sub: isEn ? `${rounds} rounds · IO + CGE` : `${rounds} 轮博弈 · 量化耦合`,
        },
        {
          val: String(bars[0]?.val || c.stat),
          lbl: String(bars[0]?.label || (isEn ? 'Primary Shift' : '核心指标变化')),
          sub: isEn ? 'First-order verdict' : '核心一阶裁决',
        },
        {
          val: String(bars[1]?.val || `${sent[2]}%`),
          lbl: String(bars[1]?.label || (isEn ? 'Spillover Impact' : '二阶传导冲击')),
          sub: isEn ? 'Second-order effect' : '跨群体二阶效应',
        },
      ];

      cols.forEach((col, idx) => {
        const cx = archX + colW * idx + colW / 2;
        if (idx > 0) {
          ctx.strokeStyle = 'rgba(255, 255, 255, 0.09)';
          ctx.beginPath();
          ctx.moveTo(archX + colW * idx, archY + 96);
          ctx.lineTo(archX + colW * idx, archY + archH - 28);
          ctx.stroke();
        }
        ctx.fillStyle = idx === 0 ? '#E8CF99' : '#FAF6EE';
        const cValSz = col.val.length > 8 ? 34 : 46;
        ctx.font = `700 ${cValSz}px ${DISPLAY}`;
        ctx.fillText(col.val, cx, archY + 158, colW - 36);

        ctx.fillStyle = '#DDD5C8';
        ctx.font = `600 18px ${SANS}`;
        const shortLbl = col.lbl.length > 13 ? `${col.lbl.slice(0, 12)}…` : col.lbl;
        ctx.fillText(shortLbl, cx, archY + 206, colW - 36);

        ctx.fillStyle = '#8F877B';
        ctx.font = `400 15px ${SANS}`;
        ctx.fillText(col.sub, cx, archY + 242, colW - 36);
      });

      // Disclaimer & Domain
      ctx.fillStyle = '#7E776C';
      ctx.font = `400 16px ${SANS}`;
      ctx.fillText(
        isEn
          ? 'Multi-agent simulation for decision reference only · Not financial advice'
          : '基于多智能体博弈推演 · 仅供决策参考，不构成投资建议',
        600,
        1488,
      );
      ctx.fillStyle = '#D6B472';
      ctx.font = `700 22px ${DISPLAY}`;
      ctx.fillText('world.loka.global', 600, 1534);
      ctx.textAlign = 'left';
    }

    const outName = `loka-${c.id}-${cardType}.png`;
    const a = document.createElement('a');
    a.download = outName;
    a.href = cv.toDataURL('image/png');
    document.body.appendChild(a);
    a.click();
    a.remove();
    return outName;
  }

  async function handleExportSocialCard(cardType, triggerBtn = null) {
    const raw = state.active;
    const c = lc(raw);
    if (!c) return;
    const filename = `loka-${c.id}-${cardType}.png`;
    const prevText = triggerBtn ? triggerBtn.textContent : '';
    if (triggerBtn) {
      triggerBtn.disabled = true;
      triggerBtn.textContent = tr('cardRendering');
    }
    try {
      if (raw && raw._isReal && raw.projectId) {
        toast(tr('cardRendering'));
        try {
          await downloadSocialCard(raw.projectId, cardType, {
            lang: state.uiLang,
            shareToken: raw.shareToken || null,
            filename,
          });
          toast(filename);
          return;
        } catch (err) {
          if (c.metric || c.historical_warning) {
            toast(state.uiLang === 'en' ? 'This format is unavailable. Use the verdict PNG instead.' : '此格式暂不可用，请下载结论图 PNG。');
            return;
          }
          console.warn('[v2] backend social-card unavailable, falling back to Canvas:', err);
        }
      }
      const savedName = exportEditorialCardCanvas(cardType, c);
      if (savedName) toast(savedName);
    } finally {
      if (triggerBtn) {
        triggerBtn.disabled = false;
        triggerBtn.textContent = prevText;
      }
    }
  }

  async function handleCopyShareLink() {
    const c = state.active;
    if (!c) return;
    if (c._isReal && c.projectId) {
      try {
        if (c.shareToken) {
          const url = `${window.location.origin}/?share=${encodeURIComponent(c.shareToken)}#studio?project=${encodeURIComponent(c.projectId)}`;
          await navigator.clipboard.writeText(url);
          toast(tr('toastCopiedLink'));
          return;
        }
        if (isLoggedIn()) {
          const data = await mintShareLink(c.projectId);
          c.shareToken = data.token;
          renderVerdictPoster();
          const url = data.url || `${window.location.origin}/?share=${encodeURIComponent(data.token)}#studio?project=${encodeURIComponent(c.projectId)}`;
          await navigator.clipboard.writeText(url);
          toast(tr('toastCopiedLink'));
          return;
        }
      } catch (err) {
        toast(err.message || 'Share link failed');
        return;
      }
    }
    const fallbackUrl = `${window.location.origin}${window.location.pathname}#v2?case=${encodeURIComponent(c.id)}`;
    try { await navigator.clipboard.writeText(fallbackUrl); } catch {}
    toast(tr('toastCopiedLink'));
  }

  async function handlePublishToPlaza() {
    const c = state.active;
    if (!c || !c._isReal || !c.projectId || c.published) return;
    if (!isLoggedIn()) {
      openLoginModal();
      return;
    }
    try {
      const pubData = await publishToPlaza(c.projectId, {
        is_public: true,
        category: (c.cats && c.cats[0]) || c.scope || 'world',
        scope: c.scope || state.scope,
        slots: c.slots,
        seed: c.seed,
      });
      c.published = true;
      if (pubData && pubData.share_token && !c.shareToken) {
        c.shareToken = pubData.share_token;
      }
      state.plazaRealCases = [c, ...state.plazaRealCases.filter(x => x.projectId !== c.projectId)];
      renderResult();
      toast(tr('toastPublished'));
    } catch (err) {
      toast(err.message || 'Publish failed');
    }
  }

  /* ---- Quotes with Real LLM Streaming Follow-Up + Persisted /chat + Bonus Reel Hook ---- */
  function renderQuotes() {
    const c = lc(state.active);
    const grid = q('quotesGrid');
    if (!grid || !c) return;
    grid.innerHTML = (c.quotes || []).map((quo, i) => `
      <article class="q-card">
        <div class="q-author"><strong>${esc(quo.name)}</strong>${esc(quo.role)}</div>
        <p class="q-text">${esc(stripMdHeadingPrefix(quo.text))}</p>
        <button type="button" class="q-ask-btn" data-toggle-fu="${i}">${esc(tr('askBtn'))}</button>
        <div class="fu-area hidden" data-ref="fu-${i}">
          <div class="fu-chips">
            ${(quo.chips || []).map(ch => `<button type="button" class="fu-chip" data-ask-fu="${i}" data-fu-preset="${esc(ch)}">${esc(ch)}</button>`).join('')}
          </div>
          <div class="fu-row">
            <input data-ref="fui-${i}" data-fu-input="${i}" type="text" placeholder="${esc(tr('askPh'))}" />
            <button type="button" class="copy-btn" data-ask-fu="${i}">${esc(tr('askGo'))}</button>
          </div>
          <div class="fu-reply hidden" data-ref="fur-${i}"></div>
        </div>
      </article>
    `).join('');
  }

  async function askQuoteFollowUp(i, presetText) {
    const c = lc(state.active);
    const quo = (c.quotes || [])[i];
    if (!quo) return;
    const inp = q(`fui-${i}`);
    const qTxt = String(presetText || (inp ? inp.value : '') || '').trim();
    if (!qTxt) return;
    if (inp) inp.value = '';
    const out = q(`fur-${i}`);
    if (!out) return;
    out.classList.remove('hidden');
    out.classList.add('streaming');
    out.textContent = tr('thinking');

    let finalAnswer = '';
    if (isLoggedIn()) {
      try {
        if (!state.quoteHistories[i]) state.quoteHistories[i] = [];
        finalAnswer = await streamAgentFollowUp(
          state.active,
          {
            agentName: quo.name,
            agentRole: quo.role,
            question: qTxt,
            history: state.quoteHistories[i],
          },
          (acc) => {
            out.textContent = acc;
          },
        );
        if (state.active._isReal && state.active.projectId && finalAnswer) {
          saveProjectChat(state.active.projectId, {
            question: `@${quo.name} ${qTxt}`,
            answer: finalAnswer,
            target: quo.name,
            kind: 'quote_followup',
          });
        }
      } catch (err) {
        console.warn('[v2] streamAgentFollowUp fallback:', err);
      }
    }

    if (!finalAnswer) {
      finalAnswer = quo.reply || (state.uiLang === 'en' ? 'Sign in to ask live LLM follow-up questions.' : '登录后即可向角色发起实时 AI 追问。');
    }

    out.classList.remove('streaming');
    const bonusKey = `fu-${c.id}-${i}-${Date.now()}`;
    out.innerHTML = `${esc(finalAnswer)} <button type="button" class="copy-btn" style="margin-left:6px;" data-add-custom-bonus="${esc(bonusKey)}" data-bonus-name="${esc(quo.name)}" data-bonus-role="${esc(quo.role)}" data-bonus-text="${esc(finalAnswer)}">${esc(tr('addBonus'))}</button>`;
  }

  /* ---- Tab 4: Interactive Roundtable Debate (Persisted Likes + Persisted LLM Q&A) ---- */
  function buildDebateMessages(c) {
    const isEn = state.uiLang === 'en';
    const base = [];
    const qMap = {};
    (c.quotes || []).forEach((quo, idx) => { qMap[quo.name] = { ...quo, idx }; });
    const likesMap = (c._isReal && c.debateLikesMap) ? c.debateLikesMap : null;

    (c.debates || []).forEach((d, idx) => {
      let stance = d.stance || '';
      if (!['bull', 'bear', 'neutral'].includes(stance)) {
        stance = idx === 0 ? 'bull' : (idx === 1 ? 'bear' : (idx === (c.debates || []).length - 1 ? 'neutral' : (idx % 2 === 0 ? 'bear' : 'bull')));
      }
      const qInfo = qMap[d.n];
      const msgKey = d.key || `${c.id}-d-${idx}`;
      // For real projects: strictly use real persisted debate_likes (0 if unliked, ZERO fake counts!)
      const baseLikes = c._isReal
        ? Number((likesMap && likesMap[msgKey] != null) ? likesMap[msgKey] : 0)
        : (typeof d.likes === 'number' ? d.likes : (18 + ((idx * 13) % 41) + Math.round((Number(c.likes) || 0) / 12)));

      const dispName = localizeAgentName(d.n, isEn);
      const rawRole = d.role || (qInfo ? qInfo.role : (isEn
        ? (idx === 0 ? 'Platform / Strategy' : (idx === 1 ? 'Affected Cohort' : 'Industry Analyst'))
        : (idx === 0 ? '平台 / 策略方' : (idx === 1 ? '受影响方' : '行业观察员'))));
      const dispRole = localizeAgentRole(rawRole, isEn);

      const prevMsg = idx > 0 ? base[idx - 1] : null;
      const rawRefName = (d.ref && d.ref.name) ? d.ref.name : (d.reply_to || '');
      const cleanRefName = cleanReplyTarget(rawRefName, isEn, prevMsg ? prevMsg.name : '');
      const refOwner = cleanRefName ? base.find(b => b.name === cleanRefName) : null;
      const resolvedRef = cleanRefName
        ? {
            name: cleanRefName,
            text: (d.ref && d.ref.text) || (refOwner ? `${refOwner.text.slice(0, 32)}${refOwner.text.length > 32 ? '…' : ''}` : ''),
          }
        : (prevMsg ? { name: prevMsg.name, text: `${prevMsg.text.slice(0, 32)}${prevMsg.text.length > 32 ? '…' : ''}` } : null);

      base.push({
        key: msgKey,
        name: dispName,
        role: dispRole,
        round: d.r || `R${idx + 1}`,
        stance,
        color: AV_COLORS[idx % AV_COLORS.length],
        ref: resolvedRef,
        text: stripMdHeadingPrefix(String(d.text || '').replace(/^[“"]|[”"]$/g, '')),
        likes: baseLikes,
      });
    });

    (c.quotes || []).forEach((quo, idx) => {
      const qName = localizeAgentName(quo.name, isEn);
      if (!base.some(b => b.name === qName)) {
        const msgKey = `${c.id}-q-${idx}`;
        const baseLikes = c._isReal
          ? Number((likesMap && likesMap[msgKey] != null) ? likesMap[msgKey] : 0)
          : (27 + idx * 11);
        base.push({
          key: msgKey,
          name: qName,
          role: localizeAgentRole(quo.role, isEn),
          round: `R${Math.min(6, idx + 4)}`,
          stance: quo.stance || (idx === 0 ? 'bear' : (idx === 1 ? 'bull' : 'neutral')),
          color: AV_COLORS[(idx + 3) % AV_COLORS.length],
          ref: base.length ? { name: base[base.length - 1].name, text: base[base.length - 1].text.slice(0, 32) + '…' } : null,
          text: stripMdHeadingPrefix(String(quo.text || '').replace(/^[“"]|[”"]$/g, '')),
          likes: baseLikes,
        });
      }
    });
    return [...base, ...state.debateExtras];
  }

  function renderDebateList() {
    const c = lc(state.active);
    const sl = tr('stanceLbl');
    const all = buildDebateMessages(c);
    const shown = all.filter(m => state.debateFilter === 'all' || m.stance === state.debateFilter);
    const box = q('debateList');
    if (!box) return;
    if (!shown.length) {
      box.innerHTML = `<div style="padding:36px 0;color:var(--ink-3);font-size:13.5px;">${state.uiLang === 'en' ? 'No comments under this stance.' : '该立场下暂无发言，切换上方分类查看完整交锋。'}</div>`;
      return;
    }
    box.innerHTML = shown.map(m => {
      const liked = !!state.debateLikes[m.key];
      const initial = (m.name || 'A')[0];
      const count = m.likes + (liked ? 1 : 0);
      return `
      <article class="d-msg" data-dkey="${esc(m.key)}">
        <div class="d-av" style="background:${m.color}">${esc(initial)}</div>
        <div class="d-body">
          <div class="d-head">
            <strong>${esc(m.name)}</strong>
            <span>${esc(m.role)}</span>
            <span class="d-stance ${m.stance}">${esc(sl[m.stance] || m.stance)}</span>
            <span class="d-round num">${esc(m.round)}</span>
            ${m.isNew ? `<span class="d-new-mark">${esc(tr('justNow'))}</span>` : ''}
          </div>
          ${m.ref ? `<div class="d-quote-ref">${esc(tr('replyTo'))} @${esc(m.ref.name)}${m.ref.text ? `: "${esc(m.ref.text)}"` : ''}</div>` : ''}
          <p class="d-text" data-dtext="${esc(m.key)}">${esc(m.text)}</p>
          <div class="d-actions">
            <button type="button" class="d-act ${liked ? 'active' : ''} num" data-debate-like="${esc(m.key)}">${esc(tr('resonate'))} ${count}</button>
            <button type="button" class="d-act" data-debate-ask="${esc(m.name)}">${esc(tr('askHim'))}</button>
          </div>
        </div>
      </article>`;
    }).join('');
  }

  function renderDebate() {
    const c = lc(state.active);
    const [b, n, r] = c.sent || [];
    root.querySelectorAll('[data-ref="debateFilterBar"] .df-tab').forEach(btn => {
      btn.classList.toggle('active', btn.dataset.df === state.debateFilter);
    });
    renderDebateList();
    const side = q('debateSide');
    if (!side) return;
    const pivot = (c.replay && c.replay[3]) || (c.replay && c.replay[c.replay.length - 1]) || { r: 'R4', d: c.insight };
    const cmp = c.compare || { left: c.stat, right: '' };
      const cleanInsight = stripMdHeadingPrefix(c.insight);
    side.innerHTML = `
      ${c.sent?.length === 3 ? `<div>
        <h4 class="side-title">${esc(tr('sentTitle'))}</h4>
        <div class="sent-stats" style="margin-top:12px;">
          <div><div class="sent-stat-val blue num">${b}%</div><div class="sent-stat-lbl">${esc(tr('sentBull'))}</div></div>
          <div><div class="sent-stat-val muted num">${n}%</div><div class="sent-stat-lbl">${esc(tr('sentNeutral'))}</div></div>
          <div><div class="sent-stat-val red num">${r}%</div><div class="sent-stat-lbl">${esc(tr('sentBear'))}</div></div>
        </div>
        <div class="sent-bar">
          <div style="width:${b}%;background:var(--blue)"></div>
          <div style="width:${n}%;background:#d6d3d1"></div>
          <div style="width:${r}%;background:var(--red)"></div>
        </div>
      </div>` : ''}
      <div class="clash-list">
        <h4 class="side-title">${esc(tr('clashTitle'))}</h4>
        <div class="clash-item"><strong class="clash-head">${c.metric ? esc(metricCaption(c)) : `${esc(cmp.left)} vs ${esc(cmp.right)}`}</strong><p class="clash-body">${esc(cleanInsight)}</p></div>
        ${c._isReal ? '' : `<div class="clash-item"><strong class="clash-head">${esc(tr('pivotLbl'))} · ${esc(pivot.r)}</strong><p class="clash-body">${esc(stripMdHeadingPrefix(pivot.d))}</p></div>`}
      </div>
      <div class="mod-ask">
        <h4 class="side-title">${esc(tr('modAskTitle'))}</h4>
        <button type="button" class="mod-chip" data-mod-preset="${esc(tr('modQ1'))}">${esc(tr('modQ1'))}</button>
        <button type="button" class="mod-chip" data-mod-preset="${esc(tr('modQ2'))}">${esc(tr('modQ2'))}</button>
        <textarea class="mod-input" data-ref="modAskInput" placeholder="${esc(tr('modPh'))}"></textarea>
        <button type="button" class="btn-primary" style="width:100%;padding:8px 16px;" data-action="submit-mod">${esc(tr('modSend'))}</button>
      </div>
    `;
  }

  async function submitModQuestion(presetText) {
    const c = lc(state.active);
    const inp = q('modAskInput');
    const qTxt = String(presetText || (inp ? inp.value : '') || '').trim();
    if (!qTxt) return;
    if (inp) inp.value = '';

    const mentionM = qTxt.match(/^@([^\s]+)\s*(.*)$/);
    let targetName = 'Roundtable';
    let targetRole = state.uiLang === 'en' ? 'Multi-Agent Panel' : '圆桌多方代表';
    if (mentionM) {
      const mName = mentionM[1];
      const found = (c.quotes || []).find(quo => quo.name.toLowerCase() === mName.toLowerCase());
      targetName = found ? found.name : mName;
      targetRole = found ? found.role : (state.uiLang === 'en' ? 'Participant' : '参与角色');
    }

    state.debateFilter = 'all';
    root.querySelectorAll('[data-ref="debateFilterBar"] .df-tab').forEach(b => {
      b.classList.toggle('active', b.dataset.df === 'all');
    });

    const ts = Date.now();
    if (isLoggedIn()) {
      const msgKey = `live-${ts}`;
      const displayName = targetName === 'Roundtable'
        ? (state.uiLang === 'en' ? 'Roundtable Panel' : '圆桌联席回应')
        : targetName;
      const liveMsg = {
        key: msgKey,
        name: displayName,
        role: targetRole,
        round: state.uiLang === 'en' ? 'Live' : '现场',
        stance: 'neutral',
        color: '#2563eb',
        isNew: true,
        ref: { name: state.uiLang === 'en' ? 'Moderator' : '主持人追问', text: qTxt },
        text: tr('thinking'),
        likes: 0,
      };
      state.debateExtras.push(liveMsg);
      renderDebateList();
      q('debateList')?.lastElementChild?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });

      try {
        const answer = await streamAgentFollowUp(
          state.active,
          {
            agentName: targetName,
            agentRole: targetRole,
            question: qTxt,
            history: state.panelHistory,
          },
          (acc) => {
            liveMsg.text = acc;
            const pEl = root.querySelector(`[data-dtext="${msgKey}"]`);
            if (pEl) pEl.textContent = acc;
          },
        );
        liveMsg.text = answer;
        const pEl = root.querySelector(`[data-dtext="${msgKey}"]`);
        if (pEl) pEl.textContent = answer;
        if (state.active._isReal && state.active.projectId && answer) {
          saveProjectChat(state.active.projectId, {
            question: qTxt,
            answer,
            target: displayName,
            kind: 'roundtable',
          });
        }
        toast(tr('modToast'));
        return;
      } catch (err) {
        console.warn('[v2] roundtable stream fallback:', err);
        state.debateExtras.pop();
      }
    }

    // Showcase / logged-out fallback
    const qBull = (c.quotes && c.quotes[1]) || (c.quotes && c.quotes[0]);
    const qBear = (c.quotes && c.quotes[0]);
    if (qBear) {
      state.debateExtras.push({
        key: `ex-${ts}-1`,
        name: qBear.name,
        role: qBear.role,
        round: state.uiLang === 'en' ? 'Live' : '现场',
        stance: 'bear',
        color: '#dc2626',
        isNew: true,
        ref: { name: state.uiLang === 'en' ? 'Moderator' : '主持人追问', text: qTxt },
        text: String(qBear.reply || qBear.text).replace(/^[“"]|[”"]$/g, ''),
        likes: 0,
      });
    }
    if (qBull && qBull !== qBear) {
      state.debateExtras.push({
        key: `ex-${ts}-2`,
        name: qBull.name,
        role: qBull.role,
        round: state.uiLang === 'en' ? 'Live' : '现场',
        stance: 'bull',
        color: '#2563eb',
        isNew: true,
        ref: { name: qBear.name, text: `${String(qBear.reply || qBear.text).slice(0, 24)}…` },
        text: String(qBull.reply || qBull.text).replace(/^[“"]|[”"]$/g, ''),
        likes: 0,
      });
    }
    renderDebateList();
    toast(tr('modToast'));
    q('debateList')?.lastElementChild?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  /* ---- Tab 2: Article (Exact 6-Section Editorial Report for BOTH Real V2 & Showcase) ---- */
  function updateSens(val) {
    const points = sensitivityPoints(lc(state.active));
    if (!points.length || !q('sensVal')) return;
    state.sensValue = Math.min(points.length - 1, Math.max(0, Number(val) || 0));
    const point = points[state.sensValue];
    q('sensPct').textContent = point.axis;
    q('sensVal').textContent = point.value;
    q('sensNote').textContent = point.note;
    q('sensSlider')?.setAttribute('aria-valuetext', `${point.axis} · ${point.value}`);
  }

  function formatOrgTargetDisplay(c) {
    if (c.slots && c.slots.pathB) {
      const extrasSrc = (Array.isArray(c.slots.extraPlans) && c.slots.extraPlans.length)
        ? c.slots.extraPlans
        : (state.scope === 'org' ? state.extraPlans : []);
      const extras = (extrasSrc || [])
        .map((v, i) => ({ l: String.fromCharCode(67 + i), v: String(v || '').trim() }))
        .filter(x => x.v);
      return state.uiLang === 'en'
        ? [`Plan A "${c.slots.target}"`, `Plan B "${c.slots.pathB}"`, ...extras.map(x => `Plan ${x.l} "${x.v}"`)].join(' / ')
        : [`方案 A「${c.slots.target}」`, `方案 B「${c.slots.pathB}」`, ...extras.map(x => `方案 ${x.l}「${x.v}」`)].join(' / ');
    }
    return c.slots?.target || '';
  }

  function renderEconQuantBadge(eq) {
    if (!eq || typeof eq !== 'object') return '';
    const models = Array.isArray(eq.models_used)
      ? eq.models_used
      : (Array.isArray(eq.models) ? eq.models : (Array.isArray(eq.enabled_models) ? eq.enabled_models : []));
    if (!models.length) return '';
    const modelTags = models.map(m => String(m).toUpperCase()).join(' · ');
    const pieces = [];
    const ioMult = eq.io?.leontief_multiplier ?? eq.multiplier;
    if (ioMult != null) pieces.push(`IO ×${Number(ioMult).toFixed(2)}`);
    const cgeShift = eq.cge?.headline_price_shift_pct ?? eq.cge_delta;
    if (cgeShift != null) {
      const cgeStr = typeof cgeShift === 'number' ? `${cgeShift >= 0 ? '+' : ''}${cgeShift.toFixed(1)}%` : String(cgeShift);
      pieces.push(`CGE ${cgeStr}`);
    }
    const mcP10 = eq.mc?.p10 ?? eq.mc_p10;
    const mcP90 = eq.mc?.p90 ?? eq.mc_p90;
    if (mcP10 != null && mcP90 != null) {
      const fmtMc = v => (typeof v === 'number' ? `${v >= 0 ? '+' : ''}${v.toFixed(1)}%` : String(v));
      pieces.push(`MC P10–P90: ${fmtMc(mcP10)} ~ ${fmtMc(mcP90)}`);
    }
    if (eq.summary && !pieces.length) pieces.push(String(eq.summary).slice(0, 88));
    const lbl = state.uiLang === 'en' ? 'Quant Models' : '量化引擎';
    return `
      <div class="econ-quant-badge num">
        <strong>${esc(lbl)}: ${esc(modelTags)}</strong>
        ${pieces.length ? `<span>${esc(pieces.join(' · '))}</span>` : ''}
      </div>`;
  }

  function renderReport() {
    const c = lc(state.active);
    const paper = q('reportPaper');
    const tocWrap = q('tocLinks');
    if (!paper || !tocWrap || !c) return;

    const en = state.uiLang === 'en';
    const typed = c.content_version >= 3;
    const replayList = c.replay || [];
    const agentInfo = [
      c.agents && (en ? `${c.agents} agents` : `${c.agents} 位智能体`),
      c.rounds && (en ? `${c.rounds} rounds` : `${c.rounds} 轮`),
      c.due && `${tr('duePrefix')} ${c.due}`,
    ].filter(Boolean).join(' · ');
    const header = `
      <div class="rp-eyebrow">
        <span>LOKA RESEARCH · #${esc(c.id)}</span>
        <span class="num">${esc(agentInfo)}</span>
      </div>
      ${c.historical_warning ? `<p class="rp-notice" role="note">${esc(c.historical_warning)}</p>` : ''}`;
    const metricLabel = metricCaption(c);
    const measurement = metricView(c, state.uiLang);
    const basis = metricBasis(c.metric, state.uiLang);
    const kpis = `<div class="rp-kpis">
      <div><div class="rp-kpi-lbl">${esc(metricLabel)}</div><div class="rp-kpi-val ${esc(c.tone || 'blue')} num">${esc(c.stat)}</div></div>
      ${basis ? `<div><div class="rp-kpi-lbl">${en ? 'Basis' : '计算依据'}</div><div class="rp-kpi-val">${esc(basis)}</div></div>` : ''}
      ${!c.metric && c.sent?.length === 3 ? `<div><div class="rp-kpi-lbl">${esc(tr('kpiSent'))}</div><div class="rp-kpi-val num">${esc(c.sent[0])}% / ${esc(c.sent[2])}%</div></div>` : ''}
    </div>`;

    // Use full original markdown report for legacy projects that only have a generic fallback report6
    const r6 = c.report6 && typeof c.report6 === 'object' ? c.report6 : null;
    // Only the original report remains available for invalid archived estimates.
    q('btnCopyMd')?.classList.toggle('hidden', Boolean(c.historical_warning));
    q('btnPrintPdf')?.classList.toggle('hidden', Boolean(c.historical_warning));
    const isLegacyRawOnly = Boolean(
      !typed && c._isReal && isLegacyDummyReport6(r6) && ((c.rawReport && Array.isArray(c.rawReport.sections) && c.rawReport.sections.length) || c.rawMarkdown),
    );
    if (isLegacyRawOnly) {
      const sections = (c.rawReport && Array.isArray(c.rawReport.sections) && c.rawReport.sections.length)
        ? c.rawReport.sections
        : [{ num: '01', title: state.uiLang === 'en' ? 'Full Analysis' : '完整推演分析', body: markdownToHtml(c.rawMarkdown) }];

      const tocItems = [
        { id: 'rp-summary', label: state.uiLang === 'en' ? '00 Executive Verdict' : '00 核心裁决摘要' },
        ...sections.map((s, idx) => ({
          id: `rp-real-${idx}`,
          label: `${String(s.num || idx + 1).padStart(2, '0')} ${stripMdHeadingPrefix(s.title)}`,
        })),
      ];

      tocWrap.innerHTML = tocItems.map((it, idx) => (
        `<button type="button" class="toc-link ${idx === 0 ? 'active' : ''}" data-toc-target="${esc(it.id)}">${esc(it.label)}</button>`
      )).join('');

      paper.innerHTML = `
        ${header}
        <section class="rp-sec" data-rp-sec="rp-summary">
          <h3><small>00</small> ${esc(state.uiLang === 'en' ? 'Executive Verdict' : '核心裁决摘要')}</h3>
          <p class="rp-lead">${esc(stripMdHeadingPrefix(c.insight))}</p>
          ${kpis}
        </section>
        ${sections.map((s, idx) => `
          <section class="rp-sec" data-rp-sec="rp-real-${idx}">
            <h3><small>${esc(String(s.num || idx + 1).padStart(2, '0'))}</small> ${esc(stripMdHeadingPrefix(s.title))}</h3>
            <div class="rp-markdown-body">${/<[a-z][\s\S]*>/i.test(String(s.body || '')) ? s.body : markdownToHtml(String(s.body || ''))}</div>
          </section>
        `).join('')}
        <section class="rp-sec">
          <div style="margin-top:20px;display:flex;flex-wrap:wrap;gap:10px;align-items:center;">
            <button type="button" class="btn-primary" data-action="remix-current">${esc(tr('remixFromReport'))}</button>
            <button type="button" class="btn-outline ${c.historical_warning ? 'hidden' : ''}" data-action="copy-md">${esc(tr('copyMd'))}</button>
            <button type="button" class="btn-outline ${c.historical_warning ? 'hidden' : ''}" data-action="download-pdf">${esc(tr('printPdf'))}</button>
          </div>
        </section>
      `;
      return;
    }

    // Exact 6-Section Structured Editorial Report (BOTH real V2 report6 AND curated showcase cases!)
    const cl = tr('chainLabels');
    const chapters = [r6?.sec1_summary, r6?.sec2_metrics, r6?.sec3_causal, r6?.sec4_matrix, r6?.sec5_sensitivity, r6?.sec6_resolution];
    const sh = chapters.map((chapter, i) => chapter?.title || tr('secH')[i]);
    const prose = (i, fallback = '') => {
      const chapter = chapters[i];
      const lead = chapter?.lead || (typed ? '' : fallback);
      const body = Array.isArray(chapter?.paragraphs) ? chapter.paragraphs : [];
      return `${lead ? `<p class="rp-lead">${esc(lead)}</p>` : ''}
        ${body.filter(p => p && p !== lead).map(p => `<p class="rp-prose">${esc(p)}</p>`).join('')}`;
    };
    const th = tr('tblH');
    const tocList = chapters.map((chapter, i) => chapter?.title ? `0${i + 1} ${chapter.title}` : tr('toc')[i]);
    tocWrap.innerHTML = tocList.map((lbl, i) => (
      `<button type="button" class="toc-link ${i === 0 ? 'active' : ''}" data-toc-target="rp-${i + 1}">${esc(lbl)}</button>`
    )).join('');

    const rep = Array.isArray(c.report) && c.report.length >= 4
      ? c.report
      : [
          { t: '1', b: c.insight },
          { t: '2', b: '' },
          { t: '3', b: c.insight },
          { t: '4', b: '' },
        ];

    // Section 01: Executive Summary & Assumptions
    const sec1Lead = r6?.sec1_summary?.lead || r6?.sec1_summary?.text
      || `${rep[0].b} ${rep[1].b}`.trim() || c.insight;
    const rawAssump = r6?.sec1_summary?.assumptions;
    const metricRows = measurement.conditional ? [
      [en ? 'Requested measure' : '原问题指标', measurement.requested],
      [en ? 'Scenario metric' : '情景测算指标', measurement.label],
    ] : [[tr('aMetric'), rawAssump?.metric || c.slots?.metric || (c.bars?.[0]?.label || '')]];
    let sec1Assumptions;
    if (Array.isArray(rawAssump) && rawAssump.length) {
      sec1Assumptions = rawAssump;
    } else if (rawAssump && typeof rawAssump === 'object') {
      sec1Assumptions = [
        [typed ? (en ? 'Scenario' : '问题背景') : tr('aEvent'), rawAssump.event || c.slots?.event || c.title],
        [tr('aTarget'), rawAssump.target || formatOrgTargetDisplay(c)],
        ...metricRows,
        [tr('aHorizon'), rawAssump.horizon || c.slots?.horizon || ''],
      ];
    } else {
      sec1Assumptions = [
        [tr('aEvent'), c.slots?.event || c.title],
        [tr('aTarget'), formatOrgTargetDisplay(c)],
        ...metricRows,
        [tr('aHorizon'), c.slots?.horizon || ''],
        ...(state.scope === 'org' && state.orgContexts.length
          ? [[state.uiLang === 'en' ? 'Project Context' : '项目背景', state.orgContexts.map(x => x.label).join(' · ')]]
          : []),
      ];
    }

    // Append custom Simulation Blueprint rows when user ran with edited blueprint
    if (state.fromRun && state.blueprint && state.blueprint.dirty) {
      const bp = state.blueprint;
      const totalAg = Number(c.agents || state.agents) || 100;
      const { counts } = getAudCounts(bp.audiences, totalAg);
      const audLine = (bp.audiences || []).map((a, i) => `${a.name} (${counts[i]}${en ? '' : '人'})`).join(' · ');
      const numLine = (bp.assumptions || []).map(a => `${a.label}: ${a.val}`).join(' · ');
      const ruleLine = bp.rule ? `${bp.rule.win} ｜ ${en ? 'Fail: ' : '出局：'}${bp.rule.lose}` : '';
      if (numLine) sec1Assumptions.push([en ? 'Blueprint Numbers' : '基础参数', numLine]);
      if (audLine) sec1Assumptions.push([en ? 'Audience Groups' : '人群阵营', audLine]);
      if (bp.scope === 'world') {
        const activeLevers = (bp.levers || []).filter(l => l.on).map(l => `${l.name} (${l.val})`).join(' · ');
        if (activeLevers) sec1Assumptions.push([en ? 'Active Switches' : '已启政策/变量', activeLevers]);
      } else if (bp.scope === 'personal') {
        const activeFactors = (bp.factors || []).filter(f => f.on).map(f => f.name).join(' · ');
        if (activeFactors) sec1Assumptions.push([en ? 'Key Factors' : '考量因素', activeFactors]);
      }
      if (ruleLine) sec1Assumptions.push([en ? 'Judging Rule' : '判定标准', ruleLine]);
    }

    // Section 02: Key Metric Shifts + IO/CGE/MC quant methodology badge
    const sec2Lead = r6?.sec2_metrics?.lead || r6?.sec2_metrics?.summary || c.insight;
    const evidence = evidenceView(r6?.sec2_metrics, state.uiLang);
    const boundary = measurement.conditional && measurement.reason &&
      ![c.insight, sec1Lead, sec2Lead, ...(chapters[1]?.paragraphs || [])].some(text => String(text || '').includes(measurement.reason));
    const sec2Bars = measurement.conditional ? [] : (Array.isArray(r6?.sec2_metrics?.bars) && r6.sec2_metrics.bars.length)
      ? r6.sec2_metrics.bars
      : (c.bars || []);

    // Section 03: Second-Order Causal Chain (4-step .causal-flow)
    const sec3Lead = r6?.sec3_causal?.lead || r6?.sec3_causal?.summary || rep[2].b || c.insight;
    const rawSteps = Array.isArray(r6?.sec3_causal?.steps) && r6.sec3_causal.steps.length
      ? r6.sec3_causal.steps
      : (Array.isArray(r6?.sec3_causal) && r6.sec3_causal.length ? r6.sec3_causal : null);
    const chain = rawSteps
      ? rawSteps.map((st, idx) => ({
          k: st.k || st.stage || st.step || cl[idx] || `0${idx + 1}`,
          t: st.t || st.title || st.metric || '',
          d: st.d || st.desc || st.detail || '',
          cls: st.cls || '',
        }))
      : c._isReal ? [] : [
          { k: cl[0], t: (c.slots?.event || '').slice(0, state.uiLang === 'en' ? 18 : 14), d: replayList[0]?.d || '', cls: '' },
          { k: cl[1], t: tr('directEnd'), d: replayList[1]?.d || replayList[0]?.d || '', cls: '' },
          { k: cl[2], t: replayList[2]?.r, d: replayList[2]?.d || '', cls: '' },
          { k: cl[3], t: c.stat, d: replayList[replayList.length - 1]?.d || '', cls: 'final' },
        ];

    // Section 04: Stakeholder Differentiation Matrix (.rp-table)
    const rawMatrix = Array.isArray(r6?.sec4_matrix?.rows) && r6.sec4_matrix.rows.length
      ? r6.sec4_matrix.rows
      : (Array.isArray(r6?.sec4_matrix) && r6.sec4_matrix.length ? r6.sec4_matrix : null);
    const matrixRows = rawMatrix
      ? rawMatrix.map(row => ({
          name: row.name || row.stakeholder || '',
          w: row.w || row.weight || row.role || '',
          d: row.d || row.behavior || row.impact || '',
          meta: row.constraints || row.params || (Array.isArray(row.p) ? row.p.map(([k, v]) => `${k}: ${v}`).join(' · ') : ''),
        }))
      : [...(c.insts || []), ...(c.cohorts || [])].map(en => ({
          name: en.name,
          w: en.w,
          d: en.d,
          meta: state.uiLang === 'en'
            ? (Array.isArray(en.p) && en.p.length && c._isReal ? en.p.map(([k, v]) => `${k}: ${v}`).join(' · ') : `Calibrated to ${c.seed}`)
            : (en.p || []).map(([k, v]) => `${k}: ${v}`).join(' · '),
        }));

    const matrix = matrixView(matrixRows, state.uiLang);

    // Section 05: Sensitivity Test
    const sec5Lead = r6?.sec5_sensitivity?.lead || r6?.sec5_sensitivity?.summary || rep[3].b || '';
    const points = sensitivityPoints(c);
    const sensSliderLabel = r6?.sec5_sensitivity?.axis_label || tr('sensTitle');

    // Section 06: Verification & Source Ledger
    const sec6 = r6?.sec6_resolution || r6?.sec6_verification || null;
    const sec6Rows = Array.isArray(sec6?.rows) && sec6.rows.length
      ? sec6.rows.map(row => Array.isArray(row) ? row : [row.label, row.value])
      : typed ? [] : [
          [tr('resSeed'), sec6?.seed || c.seed],
          [tr('resId'), `#${c.id}${tr('resIdNote')}`],
          [tr('resDate'), sec6?.due || sec6?.resolve_date || c.due],
          [tr('resMethod'), sec6?.method || tr('resMethodDesc')],
        ];

    paper.innerHTML = `
      ${header}
      <section class="rp-sec" data-rp-sec="rp-1">
        <h3><small>01</small> ${esc(sh[0])}</h3>
        ${typed && c.insight && !chapters[0]?.lead ? `<p class="rp-lead">${esc(c.insight)}</p>` : ''}
        ${prose(0, sec1Lead)}
        ${kpis}
        <table class="rp-assumptions">
          ${sec1Assumptions.map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`).join('')}
        </table>
      </section>

      <section class="rp-sec" data-rp-sec="rp-2">
        <h3><small>02</small> ${esc(sh[1])}</h3>
        ${typed || c.historical_warning ? '' : renderEconQuantBadge(c.econQuant)}
        ${prose(1, sec2Lead)}
        ${boundary ? `<p class="rp-prose" role="note">${esc(measurement.reason)}</p>` : ''}
        ${renderEvidence(evidence)}
        <div class="bars">
          ${sec2Bars.map(b => `<div><div class="bar-head"><span>${esc(b.label)}</span><strong class="num">${esc(b.val)}</strong></div><div class="bar-track"><div class="bar-fill ${esc(b.tone || 'blue')}" style="width:${Math.max(0, Math.min(100, Number(b.pct) || 0))}%"></div></div></div>`).join('')}
        </div>
      </section>

      <section class="rp-sec" data-rp-sec="rp-3">
        <h3><small>03</small> ${esc(sh[2])}</h3>
        ${prose(2, sec3Lead)}
        <div class="causal-flow ${typed ? 'dynamic' : ''}">
          ${chain.map(st => `<div class="causal-step ${esc(st.cls)}"><div class="cs-num">${esc(st.k)}</div><div class="cs-title num">${esc(st.t)}</div><div class="cs-desc">${esc(st.d)}</div></div>`).join('')}
        </div>
      </section>

      <section class="rp-sec" data-rp-sec="rp-4">
        <h3><small>04</small> ${esc(sh[3])}</h3>
        ${prose(3)}
        <table class="rp-table ${matrix.rows.length ? '' : 'hidden'}">
          <thead><tr>${matrix.columns.map(i => `<th>${esc(th[i])}</th>`).join('')}</tr></thead>
          <tbody>
            ${matrix.rows.map(row => `<tr>${matrix.columns.map(i => `<td${i === 1 ? ' class="wt num"' : ''}>${esc(row[i])}</td>`).join('')}</tr>`).join('')}
          </tbody>
        </table>
      </section>

      <section class="rp-sec" data-rp-sec="rp-5">
        <h3><small>05</small> ${esc(sh[4])}</h3>
        ${prose(4, sec5Lead)}
        ${points.length ? `<div class="sens-wrap">
          <div class="sens-top"><span class="sens-label">${esc(sensSliderLabel)}</span><span class="sens-pct num" data-ref="sensPct"></span></div>
          ${points.length > 1 ? `<input type="range" class="sens-slider" data-ref="sensSlider" min="0" max="${points.length - 1}" step="1" value="${state.sensValue}" aria-label="${esc(sensSliderLabel)}" />
          <div class="sens-scale">${points.map(p => `<span>${esc(p.axis)}</span>`).join('')}</div>` : ''}
          <div class="sens-result" aria-live="polite"><div class="sens-val ${esc(c.tone || 'blue')} num" data-ref="sensVal"></div><div class="sens-note" data-ref="sensNote"></div></div>
        </div>` : ''}
      </section>

      <section class="rp-sec" data-rp-sec="rp-6">
        <h3><small>06</small> ${esc(sh[5])}</h3>
        ${prose(5)}
        <table class="rp-assumptions" style="margin-bottom:18px;">
          ${sec6Rows.map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`).join('')}
        </table>
        <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;">
          <button type="button" class="btn-primary" data-action="remix-current">${esc(tr('remixFromReport'))}</button>
          <button type="button" class="btn-outline ${c.historical_warning ? 'hidden' : ''}" data-action="copy-md">${esc(tr('copyMd'))}</button>
          <button type="button" class="btn-outline ${c.historical_warning ? 'hidden' : ''}" data-action="download-pdf">${esc(tr('printPdf'))}</button>
        </div>
      </section>
    `;
    updateSens(state.sensValue);
  }

  async function handleCopyReportMd() {
    const c = lc(state.active);
    if (!c) return;
    const sh = tr('secH');
    const r6 = c.report6 || null;
    if (c.historical_warning) {
      toast(c.historical_warning);
      return;
    }
    const md = c.report_markdown || ((c._isReal && isLegacyDummyReport6(r6) && c.rawMarkdown) ? c.rawMarkdown : [
      `# ${c.title}`,
      `> ID: #${c.id} | ${c.agents} Agents · ${c.rounds} Rounds | ${tr('duePrefix')}: ${c.due}`,
      `> ${tr('resSeed')}: ${c.seed}`,
      '',
      `## 01 ${sh[0]}`,
      `${c.stat} — ${r6?.sec1_summary?.lead || c.insight}`,
      '',
      `## 02 ${sh[1]}`,
      ...(c.bars || []).map(b => `- ${b.label}: **${b.val}**`),
      '',
      `## 03 ${sh[2]}`,
      r6?.sec3_causal?.lead || (c.report?.[2]?.b || c.insight),
      '',
      `## 04 ${sh[3]}`,
      ...[...(c.insts || []), ...(c.cohorts || [])].map(en => `- **${en.name}** (${en.w}): ${en.d}`),
      '',
      `## 05 ${sh[4]}`,
      r6?.sec5_sensitivity?.lead || (c.report?.[3]?.b || ''),
      '',
      `## 06 ${sh[5]}`,
      `- ${tr('resSeed')}: ${c.seed}`,
      `- ${tr('resDate')}: ${c.due}`,
    ].join('\n'));
    try {
      await navigator.clipboard.writeText(md);
      toast(tr('toastMd'));
    } catch {
      toast(state.uiLang === 'en' ? 'Could not copy the report.' : '报告复制失败。');
    }
  }

  async function handleDownloadPdf() {
    const c = state.active;
    if (c?.historical_warning) {
      toast(c.historical_warning);
      return;
    }
    if (c && c._isReal && c.projectId) {
      try {
        await downloadReportPdf(c.projectId, c.shareToken || null, `loka-${c.id}.pdf`, state.uiLang);
        return;
      } catch (err) {
        console.warn('[v2] real PDF download failed, falling back to print:', err);
      }
    }
    window.print();
  }

  /* ================= BILINGUAL i18n SYNC ================= */
  function backLabel() {
    return state.comparisonOrigin ? (state.uiLang === 'en' ? '← Back to comparison' : '← 返回同题对比') : tr('back');
  }

  function applyStaticI18n() {
    const d = I18N[state.uiLang];
    const sc = scCopy();
    const setT = (ref, v) => { const el = q(ref); if (el) el.textContent = v; };
    const setPh = (ref, v) => { const el = q(ref); if (el) el.placeholder = v; };

    setT('backLink', backLabel());
    setT('scope-personal', sc.tabs.personal);
    setT('scope-org', sc.tabs.org);
    setT('scope-world', sc.tabs.world);
    applyMadlibsLayout(state.scope);
    renderOrgCtx();
    renderTopicRecs();

    setT('btnUploadDoc', d.uploadDoc);
    setT('seedUploadHint', d.uploadHint);
    setPh('seedUrl', d.seedUrlPh);
    setT('btnAttachUrl', d.attach);
    setT('btnEnterSandbox', d.simulate);
    setT('plazaHeading', d.plazaHeading);
    syncDualInputI18n();
    syncScaleControlsUI();
    renderSeedPresets();

    setT('btnEditPrompt', d.editPrompt);
    const [k1, k2] = sc.kickers[state.scope] || sc.kickers.world;
    setT('kickerInst', k1);
    setT('kickerCohort', k2);
    setT('s2AnalyzingText', d.analyzingTopic);
    setPh('newCohortInput', d.newCohortPh);
    setT('btnAddCohort', d.addCohort);
    setT('lblTier', d.tierLbl);
    setT('betaBadge', d.betaFree);
    root.querySelectorAll('[data-ref="segTier"] button').forEach((b, i) => {
      if (d.tiers[i]) b.textContent = d.tiers[i];
    });
    setT('lblRatio', d.ratioLbl);
    const r916Btn = root.querySelector('[data-ref="segRatio"] [data-ratio="9:16"]');
    const r169Btn = root.querySelector('[data-ref="segRatio"] [data-ratio="16:9"]');
    if (r916Btn) r916Btn.textContent = d.r916;
    if (r169Btn) r169Btn.textContent = d.r169;
    setT('ratioHint', d.ratioHint);
    setT('vr916', d.r916);
    setT('vr169', d.r169);
    setT('lblAdv', d.advLbl);
    setT('lblSubLang', d.subLang);
    setT('lblVideoSubLang', d.subLang);
    const lBtns = root.querySelectorAll('[data-ref="segLang"] button');
    if (lBtns[0]) lBtns[0].textContent = d.bi;
    if (lBtns[1]) lBtns[1].textContent = d.zh;
    const vlBtns = root.querySelectorAll('[data-ref="videoSubLangSwitch"] button');
    if (vlBtns[0]) vlBtns[0].textContent = d.bi;
    if (vlBtns[1]) vlBtns[1].textContent = d.zh;
    syncVideoVoiceSelectUI();
    setT('lblIO', d.io);
    setT('lblCGE', d.cge);
    setT('lblMC', d.mc);
    setT('lblLedger', d.ledgerChk);
    setT('btnRun', d.runBtn);
    setT('btnCancelRun', d.cancelRun);

    setT('rtab-verdict', d.rtabs.verdict);
    setT('rtab-report', d.rtabs.report);
    setT('rtab-debate', d.rtabs.debate);
    setT('rtab-replay', d.rtabs.replay);
    setT('pubBtn-posts', d.pubPosts);
    setT('pubBtn-article', d.pubArticle);
    setT('pubBtn-video', d.pubVideo);
    setT('btnShareX', d.shareX);
    setT('btnShareXhs', d.shareXhs);
    setT('btnArtShareX', d.shareX);
    setT('btnArtShareXhs', d.shareXhs);
    setT('btnVidShareX', d.shareX);
    setT('btnVidShareXhs', d.shareXhs);
    setT('btnArtDlPng', d.dlVerdictPng);
    setT('btnPaGoReport', d.paGoReport);
    setT('btnDownloadPng', d.dlPng);
    setT('btnCopyLink', d.copyLink);
    setT('lblExportCards', d.exportCardsLbl);
    setT('btnCardXSummary', d.cardXSummary);
    setT('btnCardXTwoDoors', d.cardXTwoDoors);
    setT('btnCardXhsCover', d.cardXhsCover);
    setT('lblAutoVideo', d.autoVideo);
    setT('videoEngineBadge', d.videoEngineBadge);
    setT('btnVideoCardXhs', d.cardXhsCover);
    setT('btnVideoCardXSummary', d.cardXSummary);
    setT('df-all', d.dfAll);
    setT('df-bull', d.dfBull);
    setT('df-neutral', d.dfNeutral);
    setT('df-bear', d.dfBear);
    setT('tocLabel', d.tocLabel);
    setT('btnCopyMd', d.copyMd);
    setT('btnPrintPdf', d.printPdf);
    const tList = currentTickerList();
    q('liveTicker')?.classList.toggle('hidden', !tList.length);
    setT('liveTickerText', tList.length ? tList[state.tickerIdx % tList.length] : '');
    renderAuthBar();
    const smModal = q('shareModal');
    if (smModal && !smModal.classList.contains('hidden')) {
      syncShareModalUI({ preserveText: state.shareTextTouched });
    }
  }

  function setUiLang(lang, { persist = true } = {}) {
    if (lang !== 'zh' && lang !== 'en') return;
    if (persist) {
      try { localStorage.setItem(LANG_STORAGE_KEY, lang); } catch {}
      state.geoLangChecked = true;
    }
    const prev = state.uiLang;
    const prevCase = localizeCase(state.active, prev);
    state.uiLang = lang;
    q('langZh')?.classList.toggle('active', lang === 'zh');
    q('langEn')?.classList.toggle('active', lang === 'en');
    const nextCase = lc(state.active);
    if (state.nlRuleKey) {
      const hit = NL_PARSE_RULES.find(r => r.key === state.nlRuleKey);
      if (hit) {
        const payload = { ...(lang === 'en' ? hit.en : hit.zh) };
        if (payload.pathB) {
          payload.target = `${payload.target} vs ${payload.pathB}`;
          delete payload.pathB;
        }
        state.slots = { ...state.slots, ...payload };
      }
    } else if (state.screen !== 2 && prevCase && nextCase && state.slots.event === prevCase.slots.event) {
      state.slots = { ...nextCase.slots };
    }
    if (state.blueprint && !state.blueprint.dirty) {
      state.blueprint = null;
    }
    if (prevCase && nextCase && state.seed === prevCase.seed) {
      state.seed = nextCase.seed;
    }
    if (lang === 'en' && state.copyTab === 'xhs') state.copyTab = 'x';
    applyStaticI18n();
    syncSlots(false);
    renderCatTabs();
    renderPlaza();
    if (state.screen === 2) {
      renderSandbox();
      if (prev !== lang && isLoggedIn() && state.aiBlueprint && state.aiBlueprint.lang !== lang && (!state.blueprint || !state.blueprint.dirty)) {
        const refreshId = state.analysisId = (state.analysisId || 0) + 1;
        const nextQ = effectiveQuestion(state.extraPlans, lang);
        state.currentQuestion = nextQ;
        const snapScope = state.scope;
        draftBlueprintApi({
          question: nextQ,
          scope: snapScope,
          slots: { ...state.slots },
          lang,
          docText: buildCombinedDocText(),
        }).then((bpData) => {
          if (bpData && state.screen === 2 && refreshId === state.analysisId && state.uiLang === lang) {
            state.aiBlueprint = { question: nextQ, scope: snapScope, lang, data: bpData };
            if (!state.blueprint || !state.blueprint.dirty) {
              buildBlueprint(state, { forceRebuild: false });
              renderBlueprintUI();
            }
          }
        }).catch(() => {});
      }
    }
    if (state.screen === 3) {
      renderResult();
      if (state.rTab === 'replay') arena.loadCase(state.active, { autoStartLoop: true });
    }
  }

  async function detectGeoLangIfNeeded() {
    if (state.geoLangChecked || getSavedManualLang()) {
      state.geoLangChecked = true;
      return;
    }
    state.geoLangChecked = true;
    try {
      const res = await fetch('/api/geo', { cache: 'no-store' });
      if (!res.ok) return;
      const data = await res.json();
      const geoLang = (data && (data.lang === 'zh' || data.lang === 'en')) ? data.lang : null;
      if (!geoLang) return;
      try { sessionStorage.setItem(GEO_CACHE_KEY, geoLang); } catch {}
      // Re-check manual override in case the user toggled while /api/geo was in flight
      if (getSavedManualLang()) return;
      if (geoLang !== state.uiLang) {
        setUiLang(geoLang, { persist: false });
      }
    } catch {
      // Local dev or offline: keep default cleanly
    }
  }

  /* ================= DELEGATED EVENT LISTENERS ================= */
  root.addEventListener('click', (e) => {
    const t = e.target;

    if (state.userMenuOpen && !t.closest('[data-ref="authWrap"]')) {
      state.userMenuOpen = false;
      renderAuthBar();
    }
    if (!t.closest('.slot') && !t.closest('.add-plan-btn')) {
      closePops();
    }

    if (t === q('shareModal')) {
      closeShareModal();
      return;
    }
    const dialog = q('runCompare');
    if (dialog.open) {
      const row = t.closest('[data-run-id]');
      if (row) {
        const run = state.plazaRealCases.find(c => c.projectId === row.dataset.runId);
        if (!run) return;
        state.comparisonOrigin = { group: dialog.dataset.group, selected: run.projectId, y: window.scrollY };
        dialog.close();
        window.scrollTo({ top: 0, behavior: 'instant' });
        openRealProject(run.projectId, run.shareToken, 'report');
      } else if (t === dialog || t.closest('[data-close-compare]')) {
        dialog.close();
      }
      return;
    }

    // 1. Scope tab switching
    const scopeBtn = t.closest('[data-scope]');
    if (scopeBtn) {
      setScope(scopeBtn.dataset.scope);
      return;
    }

    // 2. Remove extra plan C/D
    const rmExtra = t.closest('[data-remove-extra]');
    if (rmExtra) {
      const idx = parseInt(rmExtra.dataset.removeExtra, 10);
      if (!Number.isNaN(idx)) {
        state.extraPlans.splice(idx, 1);
        renderExtraPlans();
      }
      return;
    }

    // 3. Remove Org Context chip
    const rmOrgCtx = t.closest('[data-remove-org-ctx]');
    if (rmOrgCtx) {
      const idx = parseInt(rmOrgCtx.dataset.removeOrgCtx, 10);
      if (!Number.isNaN(idx)) {
        state.orgContexts.splice(idx, 1);
        renderOrgCtx();
      }
      return;
    }

    // 4. Pick recommended topic
    const topicBtn = t.closest('[data-pick-topic]');
    if (topicBtn) {
      pickTopic(parseInt(topicBtn.dataset.pickTopic, 10));
      return;
    }

    // 5. Named actions
    const actEl = t.closest('[data-action]');
    if (actEl) {
      const act = actEl.dataset.action;
      if (act === 'brand-home') {
        if (onHome) {
          state.screen = 1;
          [1, 2, 3].forEach(i => q(`screen${i}`)?.classList.toggle('hidden', i !== 1));
          q('backLink')?.classList.add('hidden');
          onHome();
        } else {
          goScreen(1);
        }
        return;
      }
      if (act === 'go-home') {
        if (state.comparisonOrigin) state.loadingProjectId = null;
        goScreen(1);
        return;
      }
      if (act === 'nav-research') { state.userMenuOpen = false; onResearch && onResearch(); return; }
      if (act === 'nav-dashboard') { state.userMenuOpen = false; onDashboard && onDashboard(); return; }
      if (act === 'nav-legacy') { state.userMenuOpen = false; onLegacy && onLegacy(); return; }
      if (act === 'open-login') { openLoginModal(); return; }
      if (act === 'toggle-user-menu') {
        state.userMenuOpen = !state.userMenuOpen;
        renderAuthBar();
        return;
      }
      if (act === 'do-logout') {
        state.userMenuOpen = false;
        logout();
        renderAuthBar();
        return;
      }
      if (act === 'add-extra-plan') {
        if (state.scope !== 'org' || state.extraPlans.length >= 2) return;
        state.extraPlans.push('');
        const idx = state.extraPlans.length - 1;
        renderExtraPlans();
        const inp = q(`in-extra-${idx}`);
        if (inp) {
          inp.focus();
          openExtraPlanPop(idx);
        }
        return;
      }
      if (act === 'pick-org-file') { q('orgFileInput')?.click(); return; }
      if (act === 'toggle-org-note') {
        const row = q('orgNoteRow');
        if (row) {
          row.classList.toggle('hidden');
          if (!row.classList.contains('hidden')) q('orgNoteInput')?.focus();
        }
        return;
      }
      if (act === 'add-org-note') { handleAddOrgNoteOrUrl(); return; }
      if (act === 'load-demo-org') {
        const sc = scCopy();
        const existing = new Set(state.orgContexts.map(x => x.label));
        sc.orgDemoItems.forEach(it => {
          if (!existing.has(it.label)) state.orgContexts.push({ ...it });
        });
        renderOrgCtx();
        toast(sc.orgDemoToast);
        return;
      }
      if (act === 'toggle-seed-drawer') { q('seedDrawer')?.classList.toggle('hidden'); return; }
      if (act === 'clear-seed') {
        state.seed = '';
        state.seedBadge = '';
        state.docTexts = [];
        renderSeedArea();
        return;
      }
      if (act === 'pick-seed-file') { q('seedFileInput')?.click(); return; }
      if (act === 'attach-url') { handleAttachSeedUrl(); return; }
      if (act === 'refresh-topics') {
        state.topicBatchIdx = (state.topicBatchIdx + 1) % 2;
        renderTopicRecs();
        return;
      }
      if (act === 'parse-nl') { parseNaturalInput(); return; }
      if (act === 'enter-sandbox') { enterSandbox(); return; }
      if (act === 'add-cohort') {
        const inp = q('newCohortInput');
        const v = (inp ? inp.value : '').trim();
        if (!v) return;
        state.customCohorts.push({
          name: v,
          w: state.uiLang === 'en' ? 'Custom' : '新增',
          d: state.uiLang === 'en' ? 'Tracked independently in simulation' : '独立追踪此群体变化',
          p: [[state.uiLang === 'en' ? 'Source' : '来源', state.uiLang === 'en' ? 'Custom' : '自定义'], [state.uiLang === 'en' ? 'Metric' : '指标', state.slots.metric]],
        });
        if (inp) inp.value = '';
        const { cohorts } = currentSandboxRoles();
        state.selectedRole = `c-${cohorts.length - 1}`;
        renderSandbox();
        return;
      }
      if (act === 'toggle-adv') {
        const hidden = q('advPanel')?.classList.toggle('hidden');
        const arrow = q('advArrow');
        if (arrow) arrow.textContent = hidden ? '▾' : '▴';
        return;
      }
      if (act === 'run-sim') { runRealSimulation(); return; }
      if (act === 'cancel-run') { handleCancelRun(); return; }
      if (act === 'remix-current') {
        const id = state.active.id;
        state.comparisonOrigin = null;
        goScreen(1);
        setTimeout(() => remixCase(id), 140);
        return;
      }
      if (act === 'publish-plaza') { handlePublishToPlaza(); return; }
      if (act === 'export-png') { exportPng(); return; }
      if (act === 'copy-link') { handleCopyShareLink(); return; }
      if (act === 'copy-pub-article') { copyPubArticle(); return; }
      if (act === 'go-report-tab') { switchRTab('report'); return; }
      if (act === 'close-share-modal') { closeShareModal(); return; }
      if (act === 'go-publish-platform') { goPublishPlatform(); return; }
      if (act === 'toggle-vplay') { toggleStoryboardPlay(); return; }
      if (act === 'generate-video') { handleGenerateVideo(); return; }
      if (act === 'download-mp4') {
        if (state.realVideoUrl) {
          const a = document.createElement('a');
          a.href = state.realVideoUrl;
          a.download = `loka-${state.active.id}.mp4`;
          document.body.appendChild(a);
          a.click();
          a.remove();
        } else if (state.active._isReal && state.active.projectId) {
          handleGenerateVideo();
        } else {
          toast(tr('videoStoryboardHint'));
        }
        return;
      }
      if (act === 'submit-mod') { submitModQuestion(); return; }
      if (act === 'copy-md') { handleCopyReportMd(); return; }
      if (act === 'download-pdf') { handleDownloadPdf(); return; }
      if (act === 'arena-play') { arena.togglePlay(); return; }
      if (act === 'arena-reset') { arena.reset(); return; }
      if (act === 'arena-speed') { arena.toggleSpeed(); return; }
      if (act === 'set-lang') { setUiLang(actEl.dataset.lang); return; }
    }

    // 5b. Dual-track Input mode & NL example chips
    const modeBtn = t.closest('[data-input-mode]');
    if (modeBtn) {
      setInputMode(modeBtn.dataset.inputMode);
      return;
    }
    const nlChip = t.closest('[data-nl-example]');
    if (nlChip) {
      pickNlExample(parseInt(nlChip.dataset.nlExample, 10));
      return;
    }

    // 5c. Screen 2 Simulation Blueprint actions
    const bpActEl = t.closest('[data-bp-action]');
    if (bpActEl) {
      const bpAct = bpActEl.dataset.bpAction;
      const idx = parseInt(bpActEl.dataset.bpIdx, 10);
      const bp = buildBlueprint(state, { forceRebuild: false });
      const isEn = state.uiLang === 'en';
      if (bpAct === 'adj-aud-share') {
        e.stopPropagation();
        const delta = parseInt(bpActEl.dataset.bpDelta, 10) || 0;
        const cur = bp.audiences[idx];
        if (cur) {
          cur.share = Math.max(10, Math.min(80, (Number(cur.share) || 30) + delta));
          bp.dirty = true;
          renderBlueprintUI();
        }
        return;
      }
      if (bpAct === 'select-aud') {
        if (t.closest('.bp-aud-foot')) return;
        bp.selectedAudIdx = bp.selectedAudIdx === idx ? -1 : idx;
        renderBlueprintUI();
        return;
      }
      if (bpAct === 'remove-aud') {
        if (bp.audiences.length <= 1) {
          toast(isEn ? 'Keep at least 1 audience group' : '至少保留 1 类模拟人群');
          return;
        }
        bp.audiences.splice(idx, 1);
        bp.selectedAudIdx = -1;
        bp.dirty = true;
        renderBlueprintUI();
        return;
      }
      if (bpAct === 'add-aud') {
        const inp = q('newAudInput');
        const v = inp ? inp.value.trim() : '';
        if (!v) return;
        bp.audiences.push({
          name: v,
          share: 20,
          desc: isEn ? 'Added audience perspective tracked separately' : '已追加为独立受众分群参与本轮投票',
          tags: [isEn ? 'Custom' : '自定义'],
          custom: true,
        });
        bp.selectedAudIdx = bp.audiences.length - 1;
        bp.dirty = true;
        if (inp) inp.value = '';
        renderBlueprintUI();
        return;
      }
      if (bpAct === 'add-assump') {
        const lEl = q('newAssumpLabel');
        const vEl = q('newAssumpVal');
        const label = lEl ? lEl.value.trim() : '';
        const val = vEl ? vEl.value.trim() : '';
        if (!label || !val) {
          toast(isEn ? 'Enter both a name and a value' : '请同时填写前提名称和数值/区间');
          return;
        }
        bp.assumptions.push({
          label, val, origVal: val, edited: true, custom: true,
          note: isEn ? 'Custom premise added for this run' : '自定义新增前提，将直接传入推演账本',
        });
        bp.dirty = true;
        if (lEl) lEl.value = '';
        if (vEl) vEl.value = '';
        renderBlueprintUI();
        return;
      }
      if (bpAct === 'remove-assump') {
        if (bp.assumptions.length <= 2) return;
        bp.assumptions.splice(idx, 1);
        bp.dirty = true;
        renderBlueprintUI();
        return;
      }
      if (bpAct === 'reset-assumps') {
        buildBlueprint(state, { forceRebuild: true, hydrateFromAnalysis: Boolean(state.analyzedCohorts || state.analyzedInsts) });
        renderBlueprintUI();
        toast(isEn ? 'Reset to AI default plan' : '已恢复为 AI 默认实验单');
        return;
      }
      if (bpAct === 'toggle-factor') {
        if (bp.factors && bp.factors[idx]) {
          bp.factors[idx].on = !bp.factors[idx].on;
          bp.dirty = true;
          renderBlueprintUI();
        }
        return;
      }
      if (bpAct === 'add-factor') {
        const inp = q('newFactorInput');
        const v = inp ? inp.value.trim() : '';
        if (!v) return;
        if (!Array.isArray(bp.factors)) bp.factors = [];
        bp.factors.push({
          on: true,
          name: v,
          desc: isEn ? 'Custom factor weighted in this run' : '已加入本次推演重点权重',
        });
        bp.dirty = true;
        if (inp) inp.value = '';
        renderBlueprintUI();
        return;
      }
      if (bpAct === 'remove-factor') {
        if (!bp.factors || bp.factors.length <= 1) return;
        bp.factors.splice(idx, 1);
        bp.dirty = true;
        renderBlueprintUI();
        return;
      }
      if (bpAct === 'toggle-lever') {
        if (bp.levers && bp.levers[idx]) {
          bp.levers[idx].on = !bp.levers[idx].on;
          bp.dirty = true;
          renderBlueprintUI();
        }
        return;
      }
      if (bpAct === 'add-lever') {
        const nEl = q('newLeverName');
        const vEl = q('newLeverVal');
        const name = nEl ? nEl.value.trim() : '';
        const val = vEl ? vEl.value.trim() : '';
        if (!name) {
          toast(isEn ? 'Enter a policy or trigger name first' : '请先输入干预政策或催化变量名称');
          return;
        }
        bp.levers.push({
          on: true,
          name,
          val: val || (isEn ? 'Active' : '已触发'),
          desc: isEn ? 'Custom variable toggled on for this run' : '自定义变量，将在推演中实时生效',
        });
        bp.dirty = true;
        if (nEl) nEl.value = '';
        if (vEl) vEl.value = '';
        renderBlueprintUI();
        return;
      }
      if (bpAct === 'remove-lever') {
        if (!bp.levers || bp.levers.length <= 1) return;
        bp.levers.splice(idx, 1);
        bp.dirty = true;
        renderBlueprintUI();
        return;
      }
      if (bpAct === 'add-plan') {
        if (bp.plans.length >= 4) {
          toast(isEn ? 'Up to 4 plans supported (A–D)' : '最多同时对比 4 套方案（A–D）');
          return;
        }
        const letter = String.fromCharCode(65 + bp.plans.length);
        bp.plans.push({
          letter,
          name: isEn ? `Custom Plan ${letter}` : `新方案 ${letter}`,
          tactic: isEn ? 'Describe the key difference vs A & B' : '填写与方案 A/B 的核心打法差异',
          budget: isEn ? 'Equal budget' : '同预算测试',
        });
        bp.dirty = true;
        renderBlueprintUI();
        return;
      }
      if (bpAct === 'remove-plan') {
        if (bp.plans.length <= 2) return;
        bp.plans.splice(idx, 1);
        bp.plans.forEach((p, i) => { p.letter = String.fromCharCode(65 + i); });
        bp.dirty = true;
        renderBlueprintUI();
        return;
      }
      if (bpAct === 'cycle-q-type') {
        const qItem = bp.questions[idx];
        if (qItem) {
          const order = ['single', 'open', 'scale'];
          const next = order[(order.indexOf(qItem.type) + 1) % order.length];
          qItem.type = next;
          if (next === 'single' && (!qItem.options || !qItem.options.length)) {
            qItem.options = isEn ? ['Option A', 'Option B'] : ['选项 A', '选项 B'];
          }
          bp.dirty = true;
          renderBlueprintUI();
        }
        return;
      }
      if (bpAct === 'add-q') {
        bp.questions.push({
          type: 'open',
          text: isEn ? 'What hidden risk could invalidate the top option?' : '有哪些容易被忽略的风险会推翻第一名的方案？',
        });
        bp.dirty = true;
        renderBlueprintUI();
        return;
      }
      if (bpAct === 'remove-q') {
        if (bp.questions.length <= 1) return;
        bp.questions.splice(idx, 1);
        bp.dirty = true;
        renderBlueprintUI();
        return;
      }
      if (bpAct === 'remove-q-opt') {
        const oi = parseInt(bpActEl.dataset.bpOi, 10);
        const qItem = bp.questions[idx];
        if (qItem && Array.isArray(qItem.options) && qItem.options.length > 2) {
          qItem.options.splice(oi, 1);
          bp.dirty = true;
          renderBlueprintUI();
        }
        return;
      }
      if (bpAct === 'apply-rule-preset') {
        const p = bp.rulePresets && bp.rulePresets[idx];
        if (p) {
          bp.rule.win = p.win;
          bp.rule.lose = p.lose;
          bp.dirty = true;
          renderBlueprintUI();
          toast(isEn ? 'Evaluation rule updated' : '已切换输赢判定尺子');
        }
        return;
      }
    }

    // 6. Seed preset pick
    const seedBtn = t.closest('[data-pick-seed]');
    if (seedBtn) {
      const idx = parseInt(seedBtn.dataset.pickSeed, 10);
      const list = state.uiLang === 'en' ? EN_SEEDS : SEEDS;
      const s = list[idx];
      if (s) {
        if (s.slots.pathB && state.scope !== 'org') {
          state.scope = 'org';
          root.querySelectorAll('[data-ref="scopeTabs"] .scope-btn').forEach(b => b.classList.toggle('active', b.dataset.scope === 'org'));
          applyMadlibsLayout('org');
          renderOrgCtx();
          renderTopicRecs();
        }
        state.seed = s.label;
        state.seedBadge = '';
        state.docTexts = [];
        state.slots = { ...s.slots };
        q('seedDrawer')?.classList.add('hidden');
        syncSlots(true);
        toast(tr('toastSeed'));
      }
      return;
    }

    // 7. Plaza category tab
    const catBtn = t.closest('[data-cat]');
    if (catBtn) {
      state.cat = catBtn.dataset.cat;
      renderCatTabs();
      renderPlaza();
      return;
    }

    // 8. Plaza compare / like / remix / open card
    const groupBtn = t.closest('[data-plaza-group]');
    if (groupBtn) {
      showRunComparison(groupBtn.dataset.plazaGroup);
      return;
    }
    const likeBtn = t.closest('[data-like-case]');
    if (likeBtn) {
      e.stopPropagation();
      const id = likeBtn.dataset.likeCase;
      const next = !state.likedIds[id];
      state.likedIds[id] = next;
      renderPlaza();
      const target = findCaseById(id);
      if (target && target._isReal && target.projectId) {
        togglePlazaLike(target.projectId, next ? 1 : -1).catch(() => {});
      }
      return;
    }
    const remixBtn = t.closest('[data-remix-case]');
    if (remixBtn) {
      e.stopPropagation();
      remixCase(remixBtn.dataset.remixCase);
      return;
    }
    const cardEl = t.closest('[data-open-case]');
    if (cardEl) {
      openCase(cardEl.dataset.openCase);
      return;
    }

    // 9. Screen 2 role select & segmented controls
    const roleBtn = t.closest('[data-role]');
    if (roleBtn) {
      state.selectedRole = state.selectedRole === roleBtn.dataset.role ? null : roleBtn.dataset.role;
      renderSandbox();
      return;
    }
    const tierBtn = t.closest('[data-tier]');
    if (tierBtn) {
      state.tier = tierBtn.dataset.tier;
      if (TIERS[state.tier]) {
        state.agents = TIERS[state.tier].agents;
        state.rounds = TIERS[state.tier].rounds;
      }
      syncScaleControlsUI();
      updateCostLine();
      if (state.screen === 2) renderBlueprintUI();
      return;
    }
    const ratioBtn = t.closest('[data-ratio]');
    if (ratioBtn) {
      state.ratio = ratioBtn.dataset.ratio;
      root.querySelectorAll('[data-ref="segRatio"] button').forEach(b => b.classList.toggle('active', b.dataset.ratio === state.ratio));
      return;
    }
    const subBtn = t.closest('[data-sublang]');
    if (subBtn) {
      state.subLang = subBtn.dataset.sublang;
      root.querySelectorAll('[data-ref="segLang"] button').forEach(b => b.classList.toggle('active', b.dataset.sublang === state.subLang));
      syncVideoSubLangButtons();
      return;
    }

    // 10. Screen 3 tabs, pub sub-tabs, share modal triggers, social card exports, video controls
    const openShareBtn = t.closest('[data-open-share]');
    if (openShareBtn) {
      openShareModal(openShareBtn.dataset.openShare, openShareBtn.dataset.sharePub || state.pubType);
      return;
    }
    const sharePlatBtn = t.closest('[data-share-plat]');
    if (sharePlatBtn) {
      switchSharePlatform(sharePlatBtn.dataset.sharePlat);
      return;
    }
    const pubBtn = t.closest('[data-pub]');
    if (pubBtn) {
      switchPubType(pubBtn.dataset.pub);
      return;
    }
    const exportCardBtn = t.closest('[data-export-card]');
    if (exportCardBtn) {
      handleExportSocialCard(exportCardBtn.dataset.exportCard, exportCardBtn);
      return;
    }
    const rtabBtn = t.closest('[data-rtab]');
    if (rtabBtn) {
      switchRTab(rtabBtn.dataset.rtab);
      return;
    }
    const vrBtn = t.closest('[data-vratio]');
    if (vrBtn) {
      setVideoRatio(vrBtn.dataset.vratio);
      renderVideoArea();
      return;
    }
    const vSubBtn = t.closest('[data-vsublang]');
    if (vSubBtn) {
      state.subLang = vSubBtn.dataset.vsublang;
      syncVideoSubLangButtons();
      renderVideoArea();
      return;
    }
    const scrubber = t.closest('[data-ref="vScrubber"]');
    if (scrubber) {
      const rect = scrubber.getBoundingClientRect();
      const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / (rect.width || 1)));
      const c = lc(state.active);
      const totalSec = Number(c.sec) || 45;
      const nScenes = Math.max(1, (c.scenes || []).length);
      state.vSec = Math.round(ratio * totalSec);
      state.vScene = Math.min(nScenes - 1, Math.floor(ratio * nScenes));
      renderVideoArea();
      return;
    }

    // 11. Quote follow-ups
    const toggleFuBtn = t.closest('[data-toggle-fu]');
    if (toggleFuBtn) {
      q(`fu-${toggleFuBtn.dataset.toggleFu}`)?.classList.toggle('hidden');
      return;
    }
    const askFuBtn = t.closest('[data-ask-fu]');
    if (askFuBtn) {
      const idx = parseInt(askFuBtn.dataset.askFu, 10);
      askQuoteFollowUp(idx, askFuBtn.dataset.fuPreset || null);
      return;
    }

    // 12. Debate filter, persisted likes, follow-up, moderator presets
    const dfBtn = t.closest('[data-df]');
    if (dfBtn) {
      state.debateFilter = dfBtn.dataset.df;
      root.querySelectorAll('[data-ref="debateFilterBar"] .df-tab').forEach(b => b.classList.toggle('active', b.dataset.df === state.debateFilter));
      renderDebateList();
      return;
    }
    const dlBtn = t.closest('[data-debate-like]');
    if (dlBtn) {
      const key = dlBtn.dataset.debateLike;
      const next = !state.debateLikes[key];
      state.debateLikes[key] = next;
      renderDebateList();
      if (state.active && state.active._isReal && state.active.projectId) {
        toggleProjectDebateLike(state.active.projectId, key, next ? 1 : -1, state.active.shareToken || null)
          .then((res) => {
            if (!res) return;
            const serverCount = typeof res.count === 'number'
              ? res.count
              : (typeof res.likes === 'number' ? res.likes : null);
            if (serverCount != null) {
              if (!state.active.debateLikesMap) state.active.debateLikesMap = {};
              state.active.debateLikesMap[key] = Math.max(0, serverCount - (state.debateLikes[key] ? 1 : 0));
              renderDebateList();
            }
          })
          .catch(() => {});
      }
      return;
    }
    const daBtn = t.closest('[data-debate-ask]');
    if (daBtn) {
      const inp = q('modAskInput');
      if (inp) {
        inp.value = `@${daBtn.dataset.debateAsk} `;
        inp.focus();
        inp.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
      return;
    }
    const modPresetBtn = t.closest('[data-mod-preset]');
    if (modPresetBtn) {
      submitModQuestion(modPresetBtn.dataset.modPreset);
      return;
    }

    // 13. Report TOC jump
    const tocBtn = t.closest('[data-toc-target]');
    if (tocBtn) {
      const targetId = tocBtn.dataset.tocTarget;
      const secEl = root.querySelector(`[data-rp-sec="${targetId}"]`);
      if (secEl) secEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
      root.querySelectorAll('[data-ref="tocLinks"] .toc-link').forEach(b => {
        b.classList.toggle('active', b.dataset.tocTarget === targetId);
      });
    }
  });

  // Popover option mousedown (prevent blur before click)
  root.addEventListener('mousedown', (e) => {
    const opt = e.target.closest('[data-pop-slot]');
    if (opt) {
      e.preventDefault();
      const k = opt.dataset.popSlot;
      const idx = parseInt(opt.dataset.popIdx, 10);
      const list = getPresetsForScope(k);
      if (list && list[idx] != null) {
        state.slots[k] = list[idx];
        if (k === 'event' || k === 'target') state.rawNlPrompt = '';
        closePops();
        syncSlots(false);
      }
      return;
    }
    const exOpt = e.target.closest('[data-pop-extra]');
    if (exOpt) {
      e.preventDefault();
      const idx = parseInt(exOpt.dataset.popExtra, 10);
      const oi = parseInt(exOpt.dataset.popExtraOpt, 10);
      const list = ORG_PRESETS[state.uiLang].extraPlans || [];
      if (!Number.isNaN(idx) && list[oi] != null) {
        state.extraPlans[idx] = list[oi];
        closePops();
        renderExtraPlans();
      }
    }
  });

  // Focusin for Mad-Libs & Extra Plan popovers
  root.addEventListener('focusin', (e) => {
    const slotInp = e.target.closest('[data-slot-input]');
    if (slotInp) {
      openPop(slotInp.dataset.slotInput);
      return;
    }
    const exInp = e.target.closest('[data-extra-input]');
    if (exInp) {
      openExtraPlanPop(parseInt(exInp.dataset.extraInput, 10));
    }
  });

  // Input events (Mad-Libs slots, extra plans, sensitivity slider, arena scrubber)
  root.addEventListener('input', (e) => {
    const t = e.target;
    if (t.matches('[data-slot-input]')) {
      const k = t.dataset.slotInput;
      state.slots[k] = t.value;
      if (k === 'event' || k === 'target') state.rawNlPrompt = '';
      t.classList.toggle('empty', !t.value.trim());
      sizeSlot(t);
      return;
    }
    if (t.matches('[data-extra-input]')) {
      const idx = parseInt(t.dataset.extraInput, 10);
      if (!Number.isNaN(idx)) {
        state.extraPlans[idx] = t.value;
        t.classList.toggle('empty', !t.value.trim());
        sizeSlot(t);
      }
      return;
    }
    if (t.matches('[data-ref="rangeAgents"]')) {
      state.agents = Math.max(20, Math.min(500, Math.round(Number(t.value) / 10) * 10 || 100));
      syncScaleControlsUI();
      updateCostLine();
      if (state.screen === 2) renderBlueprintUI();
      return;
    }
    if (t.matches('[data-ref="rangeRounds"]')) {
      state.rounds = Math.max(2, Math.min(12, Math.round(Number(t.value)) || 6));
      syncScaleControlsUI();
      updateCostLine();
      updateSideSummary();
      return;
    }
    if (t.matches('[data-bp-input]')) {
      const kind = t.dataset.bpInput;
      const idx = parseInt(t.dataset.bpIdx, 10);
      const field = t.dataset.bpField;
      const bp = buildBlueprint(state, { forceRebuild: false });
      const isEn = state.uiLang === 'en';
      if (kind === 'assump-val' && bp.assumptions[idx]) {
        const a = bp.assumptions[idx];
        a.val = t.value;
        a.edited = (t.value.trim() !== String(a.origVal || '').trim());
        bp.dirty = true;
        const card = root.querySelector(`[data-bp-assump-card="${idx}"]`);
        if (card) {
          card.classList.toggle('edited', a.edited);
          const right = card.querySelector('.bp-assump-right');
          if (right) {
            right.innerHTML = `${a.isOdds ? `<span class="bp-odds-pill">${isEn ? 'Market Odds' : '盘口基准'}</span>` : ''}${a.edited ? `<span class="bp-edited-pill">${isEn ? 'Edited' : '已调'}</span>` : ''}${bp.assumptions.length > 2 ? `<button type="button" class="bp-x-btn" data-bp-action="remove-assump" data-bp-idx="${idx}" aria-label="Remove">×</button>` : ''}`;
          }
        }
        q('btnResetAssump')?.classList.toggle('hidden', !bp.assumptions.some(x => x.edited || x.custom));
      } else if (kind === 'aud-field' && bp.audiences[idx] && field) {
        bp.audiences[idx][field] = t.value;
        bp.dirty = true;
        const cards = root.querySelectorAll('[data-ref="bpAudGrid"] .bp-aud-card');
        if (cards[idx]) {
          const el = cards[idx].querySelector(field === 'name' ? '.bp-aud-name' : '.bp-aud-desc');
          if (el) el.textContent = t.value;
        }
      } else if (kind === 'factor-name' && bp.factors && bp.factors[idx]) {
        bp.factors[idx].name = t.value;
        bp.dirty = true;
      } else if (kind === 'lever-field' && bp.levers && bp.levers[idx] && field) {
        bp.levers[idx][field] = t.value;
        bp.dirty = true;
      } else if (kind === 'plan-field' && bp.plans && bp.plans[idx] && field) {
        bp.plans[idx][field] = t.value;
        bp.dirty = true;
      } else if (kind === 'q-text' && bp.questions && bp.questions[idx]) {
        bp.questions[idx].text = t.value;
        bp.dirty = true;
      } else if (kind === 'rule-field' && bp.rule && field) {
        bp.rule[field] = t.value;
        bp.dirty = true;
      }
      return;
    }
    if (t.matches('[data-ref="sensSlider"]')) {
      updateSens(t.value);
      return;
    }
    if (t.matches('[data-ref="shareModalText"]')) {
      state.shareTextTouched = true;
      updateShareCount();
      return;
    }
    if (t.matches('[data-ref="arenaScrub"]')) {
      arena.scrub(t.value);
    }
  });

  root.addEventListener('change', (e) => {
    const t = e.target;
    if (t.matches('[data-ref="videoVoiceSelect"]')) {
      state.videoVoice = t.value || 'male_calm';
      state.videoVoiceTouched = true;
      if (state.realVideoUrl) {
        toast(state.uiLang === 'en'
          ? 'Voice updated — click "Regenerate MP4" to apply'
          : '已切换音色，点击「重新生成 MP4」即可应用新音色');
      }
    }
  });

  // Real File upload change + drag & drop (Seed Drawer + Org Project Context)
  const seedFileInput = q('seedFileInput');
  if (seedFileInput) {
    seedFileInput.addEventListener('change', () => {
      const file = seedFileInput.files && seedFileInput.files[0];
      if (file) handleSeedFileUpload(file);
    });
  }
  const dropZone = q('seedDropZone');
  if (dropZone) {
    dropZone.addEventListener('dragover', (e) => {
      e.preventDefault();
      dropZone.classList.add('dragover');
    });
    dropZone.addEventListener('dragleave', () => dropZone.classList.remove('dragover'));
    dropZone.addEventListener('drop', (e) => {
      e.preventDefault();
      dropZone.classList.remove('dragover');
      const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
      if (file) handleSeedFileUpload(file);
    });
  }

  const orgFileInput = q('orgFileInput');
  if (orgFileInput) {
    orgFileInput.addEventListener('change', () => {
      if (orgFileInput.files && orgFileInput.files.length) {
        handleOrgFilesUpload(orgFileInput.files);
        orgFileInput.value = '';
      }
    });
  }
  const orgCtxZone = q('orgCtx');
  if (orgCtxZone) {
    orgCtxZone.addEventListener('dragover', (e) => {
      e.preventDefault();
      e.stopPropagation();
      orgCtxZone.classList.add('dragover');
    });
    orgCtxZone.addEventListener('dragleave', (e) => {
      e.preventDefault();
      e.stopPropagation();
      orgCtxZone.classList.remove('dragover');
    });
    orgCtxZone.addEventListener('drop', (e) => {
      e.preventDefault();
      e.stopPropagation();
      orgCtxZone.classList.remove('dragover');
      if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) {
        handleOrgFilesUpload(e.dataTransfer.files);
      }
    });
  }

  // Enter key shortcuts
  root.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter') return;
    const t = e.target;
    if (t.matches('[data-ref="nlInput"]') && !e.shiftKey) {
      e.preventDefault();
      parseNaturalInput();
      return;
    }
    if (t.matches('[data-ref="newAssumpVal"]')) {
      e.preventDefault();
      root.querySelector('[data-bp-action="add-assump"]')?.click();
      return;
    }
    if (t.matches('[data-ref="newAudInput"]')) {
      e.preventDefault();
      root.querySelector('[data-bp-action="add-aud"]')?.click();
      return;
    }
    if (t.matches('[data-ref="newFactorInput"]')) {
      e.preventDefault();
      root.querySelector('[data-bp-action="add-factor"]')?.click();
      return;
    }
    if (t.matches('[data-ref="newLeverVal"]')) {
      e.preventDefault();
      root.querySelector('[data-bp-action="add-lever"]')?.click();
      return;
    }
    if (t.matches('[data-bp-q-opt-add]')) {
      e.preventDefault();
      const idx = parseInt(t.dataset.bpQOptAdd, 10);
      const v = t.value.trim();
      if (v) {
        const bp = buildBlueprint(state, { forceRebuild: false });
        const qItem = bp.questions[idx];
        if (qItem) {
          if (!Array.isArray(qItem.options)) qItem.options = [];
          qItem.options.push(v);
          bp.dirty = true;
          t.value = '';
          renderBlueprintUI();
        }
      }
      return;
    }
    if (t.matches('[data-ref="seedUrl"]')) {
      e.preventDefault();
      handleAttachSeedUrl();
      return;
    }
    if (t.matches('[data-ref="orgNoteInput"]')) {
      e.preventDefault();
      handleAddOrgNoteOrUrl();
      return;
    }
    if (t.matches('[data-ref="newCohortInput"]')) {
      e.preventDefault();
      root.querySelector('[data-action="add-cohort"]')?.click();
      return;
    }
    if (t.matches('[data-fu-input]')) {
      e.preventDefault();
      askQuoteFollowUp(parseInt(t.dataset.fuInput, 10), null);
      return;
    }
    if (t.matches('[data-ref="modAskInput"]') && !e.shiftKey) {
      e.preventDefault();
      submitModQuestion();
    }
  });

  // Escape closes Share Modal when open
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      const modal = q('shareModal');
      if (modal && !modal.classList.contains('hidden')) {
        closeShareModal();
      }
    }
  });

  // React to auth changes from login_modal / logout
  const onAuthChanged = () => {
    renderAuthBar();
    if (isLoggedIn() && root.classList.contains('active')) {
      if (state.pendingEnterSandbox && state.screen === 1) {
        state.pendingEnterSandbox = false;
        enterSandbox();
        return;
      }
      reattachRunIfAny();
    } else if (!isLoggedIn()) {
      state.pendingEnterSandbox = false;
    }
  };
  window.addEventListener('loka:auth-changed', onAuthChanged);

  /* ================= LIFECYCLE HOOKS FOR main.js ================= */
  root._onActivate = async () => {
    applyStaticI18n();
    syncSlots(false);
    renderCatTabs();
    renderPlaza();
    startTicker();
    // Load live Plaza runs & live Activity asynchronously without blocking initial paint
    fetchPlazaCases().then((items) => {
      if (Array.isArray(items)) state.plazaRealCases = items;
    }).catch(() => {}).finally(() => {
      state.plazaLoaded = true;
      renderPlaza();
    });

    fetchPlazaActivity().then((items) => {
      if (Array.isArray(items) && items.length) {
        state.plazaActivity = items;
        state.tickerIdx = 0;
        startTicker();
      }
    }).catch(() => {});

    // Check URL for direct ?project= or ?case= or ?share= deep link
    const { projectId, caseId, shareToken } = readUrlProjectAndShare();
    if (projectId) {
      await openRealProject(projectId, shareToken);
      return;
    }
    if (caseId) {
      const matched = findCaseById(caseId);
      if (matched) {
        await openCase(matched.id);
        return;
      }
    }

    // Check for in-flight active run to resume polling seamlessly
    reattachRunIfAny();
  };

  root._onDeactivate = () => {
    q('runCompare').close();
    state.comparisonOrigin = null;
    closeShareModal();
    stopStoryboardPlay();
    stopVideoPoll();
    stopTicker();
    arena.stop();
    arena.stopLoop();
    if (state.pollAbort) {
      state.pollAbort.abort();
      state.pollAbort = null;
    }
    state.isSimRunning = false;
  };

  root._openProject = (projectId, shareToken = null) => openRealProject(projectId, shareToken);
  root._goHome = () => goScreen(1);

  // Initial static render with clean Personal scope default
  q('langZh')?.classList.toggle('active', state.uiLang === 'zh');
  q('langEn')?.classList.toggle('active', state.uiLang === 'en');
  setScope('personal');
  applyStaticI18n();
  syncSlots(false);
  renderCatTabs();
  renderPlaza();
  detectGeoLangIfNeeded();

  return root;
}
