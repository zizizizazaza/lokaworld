// Dashboard — user's plans grouped by status. Editorial design that
// matches the rest of LokaWorld (Source Serif headlines, orange accent,
// soft shadows, ample whitespace).
//
// Structure:
//   Hero header (title + greeting)
//   Stats row (3 KPI cards: total / active / completed)
//   Active plans grid (cards with progress + meta)
//   Completed plans grid (cards with quick actions)
//   Failed (collapsed, only if any)
//
// Polls /api/dashboard every 5s to keep progress fresh.

import { authFetchJson } from '../lib/api.js';
import { getUser, getUserDisplay } from '../lib/auth.js';

export function createDashboard({ onNewAnalysis, onOpenSimulation, onOpenReport, onReattachRun } = {}) {
  // run_ids the user has clicked Cancel on but whose backend status hasn't
  // flipped to 'cancelled' yet (a cooperative cancel takes seconds-to-a-minute
  // — an in-flight LLM call must finish first). Tracked here so a refresh that
  // still sees the run as 'running' re-renders it in the "Cancelling…" state
  // instead of reverting to a live "Cancel" button (which read as "nothing
  // happened"). Cleared once the run leaves the active bucket.
  const _cancellingRuns = new Set();
  // Poll after a Cancel until the run leaves the active bucket. Keeps the card
  // in "Cancelling…" (via _cancellingRuns + _renderActiveCard) across refreshes
  // and moves it out on its own once the backend flips status — so the user
  // never has to manually refresh. Bounded so a stuck backend can't poll
  // forever; the server's periodic reconcile is the backstop.
  async function _pollCancelCleared(runId) {
    for (let i = 0; i < 40; i++) {          // ~2 min ceiling (40 × 3s)
      await new Promise((r) => setTimeout(r, 3000));
      if (!document.body.contains(el)) { _cancellingRuns.delete(runId); return; }
      try { await refresh(); } catch (_) { /* transient — keep polling */ }
      const stillActive = el.querySelector(
        `.plan-card__cancel-btn[data-run-id="${runId}"]`);
      if (!stillActive) { _cancellingRuns.delete(runId); return; }
    }
    _cancellingRuns.delete(runId);
  }
  const el = document.createElement('div');
  el.className = 'screen flow-screen flow-screen--dashboard';
  el.id = 'screen-dashboard';
  el.style.cssText = 'background:#faf8f4;min-height:100vh;width:100%;';

  el.innerHTML = `
    <!-- Decorative background — quiet single warmth, no big glow -->
    <div aria-hidden="true" style="position:fixed; pointer-events:none; z-index:0;
                                    top:-220px; right:-180px; width:520px; height:520px;
                                    border-radius:50%;
                                    background:radial-gradient(closest-side,
                                                rgba(37,71,244,0.07),
                                                rgba(37,71,244,0) 72%);"></div>

    <div class="dash-container" style="position:relative; z-index:1;
                max-width:1180px; margin:0 auto; padding:96px 32px 80px;
                font-family:'Inter Tight', system-ui, sans-serif; color:#1e293b;">

      <!-- ═══ Hero header ═══ -->
      <header class="dash-anim" style="--anim-d:0ms;
                     margin-bottom:36px; display:flex; align-items:flex-end;
                     justify-content:space-between; gap:24px; flex-wrap:wrap;">
        <div>
          <div style="display:inline-flex; align-items:center; gap:9px;
                      padding:4px 11px 4px 9px;
                      background:rgba(37,71,244,0.08);
                      border-radius:999px;
                      font-family:'JetBrains Mono', monospace; font-size:10px;
                      color:#c25a32; font-weight:600; letter-spacing:0.12em;
                      text-transform:uppercase; margin-bottom:18px;">
            <span style="display:inline-block; width:5px; height:5px;
                         border-radius:50%; background:#2547f4;
                         box-shadow:0 0 0 3px rgba(37,71,244,0.18);"></span>
            <span id="dash-pill-label">Profile</span>
          </div>
          <h1 style="font-family:'Source Serif 4', Georgia, serif; font-weight:400;
                     font-size:clamp(2rem, 4vw, 3rem); line-height:1.1;
                     letter-spacing:-0.02em; color:#0f172a; margin:0 0 8px;">
            Your <em style="font-style:italic; color:#2547f4;">analyses</em>,
            in one place.
          </h1>
          <p style="margin:0; color:#64748b; font-size:14.5px; line-height:1.55;"
             id="dash-greeting"></p>
        </div>
        <button type="button" id="dash-new" class="dash-btn-primary">
          + New analysis
        </button>
      </header>

      <!-- ═══ Stats strip — editorial hairline rule, no boxes ═══ -->
      <div id="dash-stats-wrap" class="dash-anim" data-loading="true" aria-busy="true"
           style="--anim-d:120ms; margin-bottom:56px;">
      <div id="dash-stats">
        <div class="stat" data-key="total">
          <div class="stat__label">Total analyses</div>
          <div class="stat__value" id="stat-total"><span class="stat__skeleton" aria-hidden="true"></span></div>
          <div class="stat__sub" id="stat-total-sub">…</div>
        </div>
        <div class="stat" data-key="active">
          <div class="stat__label">In progress</div>
          <div class="stat__value" id="stat-active"><span class="stat__skeleton" aria-hidden="true"></span></div>
          <div class="stat__sub" id="stat-active-sub">…</div>
        </div>
        <div class="stat" data-key="completed">
          <div class="stat__label">Completed</div>
          <div class="stat__value" id="stat-completed"><span class="stat__skeleton" aria-hidden="true"></span></div>
          <div class="stat__sub" id="stat-completed-sub">…</div>
        </div>
      </div>
      </div>

      <!-- ═══ Active section ═══ -->
      <section id="dash-active-section" style="display:none; margin-bottom:40px;">
        <div class="dash-section-header">
          <span class="dash-section-ico dash-section-ico--pulse" aria-hidden="true"></span>
          <h2 class="dash-section-title" id="dash-active-title">In progress</h2>
        </div>
        <div id="dash-active-list" class="dash-grid"></div>
      </section>

      <!-- ═══ Completed section ═══ -->
      <section id="dash-completed-section" style="display:none; margin-bottom:40px;">
        <div class="dash-section-header">
          <svg class="dash-section-svg" viewBox="0 0 20 20" fill="none" aria-hidden="true">
            <circle cx="10" cy="10" r="9" stroke="#16a34a" stroke-width="1.5"/>
            <path d="M6 10l2.5 2.5L14 7" stroke="#16a34a" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
          </svg>
          <h2 class="dash-section-title" id="dash-completed-title">Completed</h2>
        </div>
        <div id="dash-completed-list" class="dash-grid"></div>
      </section>

      <!-- ═══ Failed section ═══ -->
      <section id="dash-failed-section" style="display:none; margin-bottom:40px;">
        <div class="dash-section-header">
          <svg class="dash-section-svg" viewBox="0 0 20 20" fill="none" aria-hidden="true">
            <circle cx="10" cy="10" r="9" stroke="#dc2626" stroke-width="1.5"/>
            <path d="M7 7l6 6M13 7l-6 6" stroke="#dc2626" stroke-width="1.5" stroke-linecap="round"/>
          </svg>
          <h2 class="dash-section-title">Failed</h2>
        </div>
        <div id="dash-failed-list" class="dash-grid"></div>
      </section>

      <!-- ═══ Empty state ═══ -->
      <div id="dash-empty" style="display:none; padding:80px 20px;
           text-align:center; background:#fff;
           border:1px dashed rgba(0,0,0,0.12); border-radius:16px;">
        <div class="dash-empty__icon" aria-hidden="true">
          <svg width="48" height="48" viewBox="0 0 48 48" fill="none">
            <path d="M24 4l2.2 6.8H33l-5.4 3.9 2.1 6.5L24 17.4l-5.7 3.8 2.1-6.5L15 10.8h6.8L24 4z" fill="rgba(15,23,42,0.12)"/>
            <path d="M24 44l-6-18h12l-6 18z" fill="rgba(37,71,244,0.35)"/>
          </svg>
        </div>
        <h3 style="font-family:'Source Serif 4', Georgia, serif; font-weight:400;
                   font-size:22px; color:#0f172a; margin:0 0 6px;">
          Nothing here yet.
        </h3>
        <p style="margin:0 0 22px; color:#64748b; font-size:14px;">
          Start your first multi-agent simulation in about 8 minutes.
        </p>
        <button type="button" id="dash-empty-cta" class="dash-btn-primary dash-btn-primary--soft">
          + Start your first analysis
        </button>
      </div>

      <div id="dash-error" role="alert" style="display:none; padding:14px 16px;
           background:#fef2f2; border:1px solid #fecaca; color:#b91c1c;
           border-radius:8px; font-size:13px; margin-top:16px;"></div>
    </div>

    <!-- ═══ Stylesheet for dashboard cards ═══ -->
    <style>
      #screen-dashboard #dash-stats {
        display:grid; grid-template-columns:repeat(3, 1fr);
        border-top:1px solid rgba(15,23,42,0.09);
        border-bottom:1px solid rgba(15,23,42,0.09);
      }
      #screen-dashboard .stat {
        padding:24px 28px 22px;
        border-right:1px solid rgba(15,23,42,0.07);
        position:relative;
      }
      #screen-dashboard .stat:first-child { padding-left:0; }
      #screen-dashboard .stat:last-child  { padding-right:0; border-right:none; }
      #screen-dashboard .stat__label {
        font-size:10px; font-weight:600; color:#94a3b8;
        letter-spacing:0.14em; text-transform:uppercase; margin-bottom:14px;
        font-family:'JetBrains Mono', monospace;
      }
      #screen-dashboard .stat__value {
        font-family:'Source Serif 4', Georgia, serif; font-weight:400;
        font-size:46px; line-height:1; color:#0f172a; margin-bottom:10px;
        letter-spacing:-0.025em;
        font-feature-settings:'tnum' 1, 'lnum' 1;
        min-height:46px;
      }
      #screen-dashboard .stat__sub {
        font-size:11.5px; color:#64748b; line-height:1.4;
        font-family:'JetBrains Mono', monospace; letter-spacing:-0.005em;
      }
      #screen-dashboard #dash-stats-wrap[data-loading] .stat__sub {
        color: transparent;
        user-select: none;
      }
      #screen-dashboard .stat__skeleton {
        display:block; width:64%; height:38px;
        border-radius:4px;
        background: linear-gradient(90deg, #eef2f7 0%, #e3e9f0 50%, #eef2f7 100%);
        background-size: 200% 100%;
        animation: dashShimmer 1.1s ease-in-out infinite;
      }

      #screen-dashboard .dash-btn-primary {
        background: #1e3fd0;
        color: #fff;
        border: none;
        padding: 12px 22px;
        border-radius: 10px;
        font-size: 14px;
        font-weight: 600;
        cursor: pointer;
        font-family: inherit;
        box-shadow:
          inset 0 1px 0 rgba(255,255,255,0.18),
          inset 0 -1px 0 rgba(0,0,0,0.08),
          0 1px 2px rgba(15,23,42,0.06);
        transition: transform 0.12s cubic-bezier(0.16,1,0.3,1),
                    box-shadow 0.18s ease,
                    background 0.18s ease;
        letter-spacing: 0.005em;
      }
      #screen-dashboard .dash-btn-primary--soft {
        padding: 12px 24px;
      }
      #screen-dashboard .dash-btn-primary:focus-visible {
        outline: 2px solid #2547f4;
        outline-offset: 3px;
      }
      #screen-dashboard .dash-btn-primary:active {
        transform: translateY(0) scale(0.985);
      }

      #screen-dashboard .dash-section-svg {
        width: 16px;
        height: 16px;
        flex-shrink: 0;
      }
      #screen-dashboard .dash-section-ico--pulse {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background: #2547f4;
        flex-shrink: 0;
        animation: dashPulse 1.5s infinite;
      }

      #screen-dashboard .dash-empty__icon {
        margin-bottom: 14px;
        display: flex;
        justify-content: center;
        opacity: 0.85;
      }
      #screen-dashboard .dash-section-header {
        display:flex; align-items:center; gap:10px; margin-bottom:14px;
      }
      #screen-dashboard .dash-section-title {
        font-family:'Inter Tight', sans-serif; font-size:13px; font-weight:600;
        color:#475569; text-transform:uppercase; letter-spacing:0.08em; margin:0;
      }

      #screen-dashboard .dash-grid {
        display:grid; grid-template-columns:repeat(auto-fill, minmax(320px, 1fr));
        gap:14px;
      }

      #screen-dashboard .plan-card {
        background:#fff; padding:20px 22px; border-radius:14px;
        border:1px solid rgba(15,23,42,0.07); cursor:pointer;
        transition:border-color 0.18s ease,
                   transform 0.18s cubic-bezier(0.16,1,0.3,1),
                   box-shadow 0.18s ease;
        display:flex; flex-direction:column; gap:11px;
        position:relative;
        box-shadow: 0 1px 2px rgba(15,23,42,0.025);
        /* Grid/flex items default to min-width:auto, which refuses to shrink
           below their content's intrinsic width. The failed-card error line
           uses white-space:nowrap on a 200-char string, so without this the
           card is forced wider than its column and overflows the viewport
           (horizontal scroll). min-width:0 lets the card honor its grid track
           and lets the nowrap+ellipsis line truncate inside it. */
        min-width:0;
      }
      #screen-dashboard .plan-card::before {
        content:''; position:absolute; left:0; top:14px; bottom:14px;
        width:2px; border-radius:0 2px 2px 0;
        background:#2547f4;
        opacity:0;
        transform:scaleY(0.5);
        transform-origin:center;
        transition:opacity 0.2s ease, transform 0.25s cubic-bezier(0.16,1,0.3,1);
      }
      #screen-dashboard .plan-card:hover {
        border-color:rgba(15,23,42,0.14);
        transform:translateY(-2px);
        box-shadow:
          0 1px 2px rgba(15,23,42,0.03),
          0 12px 28px rgba(15,23,42,0.06);
      }
      #screen-dashboard .plan-card:hover::before {
        opacity:1; transform:scaleY(1);
      }
      #screen-dashboard .plan-card--active::before {
        opacity:0.55; transform:scaleY(1);
      }
      #screen-dashboard .plan-card--active {
        border-color:rgba(15,23,42,0.07);
      }
      #screen-dashboard .plan-card--failed { opacity:0.78; cursor:pointer; }
      #screen-dashboard .plan-card--failed:hover {
        opacity:1;
        border-color:rgba(248,113,113,0.45);
        box-shadow:0 8px 20px rgba(248,113,113,0.12);
      }

      #screen-dashboard .plan-card__meta {
        display:flex; align-items:center; gap:8px; flex-wrap:wrap;
        font-size:11px; color:#94a3b8;
      }
      #screen-dashboard .plan-card__status-running {
        display:inline-flex; align-items:center; gap:6px;
        font-size:11px; font-weight:600; color:#2547f4;
        text-transform:uppercase; letter-spacing:0.06em;
      }
      #screen-dashboard .plan-card__status-running::before {
        content:''; display:inline-block; width:6px; height:6px;
        border-radius:50%; background:#2547f4;
        animation: dashPulse 1.5s infinite;
      }
      #screen-dashboard .plan-card__status-completed {
        display:inline-flex; align-items:center; gap:6px;
        font-size:11px; font-weight:600; color:#16a34a;
        text-transform:uppercase; letter-spacing:0.06em;
      }
      #screen-dashboard .plan-card__status-completed::before { content:'✓'; }
      #screen-dashboard .plan-card__status-failed {
        display:inline-flex; align-items:center; gap:6px;
        font-size:11px; font-weight:600; color:#dc2626;
        text-transform:uppercase; letter-spacing:0.06em;
      }
      #screen-dashboard .plan-card__status-failed::before { content:'✗'; }

      #screen-dashboard .plan-card__title {
        font-family:'Source Serif 4', Georgia, serif; font-weight:500;
        font-size:16.5px; line-height:1.4; color:#0f172a;
        overflow:hidden; text-overflow:ellipsis;
        display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical;
        margin:0;
      }

      #screen-dashboard .plan-card__progress {
        height:5px; background:#f1f5f9; border-radius:3px; overflow:hidden;
      }
      #screen-dashboard .plan-card__progress-fill {
        height:100%; background:linear-gradient(90deg, #2547f4, #1e3fd0);
        transition:width 0.5s ease;
      }

      #screen-dashboard .plan-card__action {
        font-size:11.5px; color:#2547f4; font-weight:600;
        margin-top:2px; display:flex; align-items:center; justify-content:flex-end;
      }
      #screen-dashboard .plan-card__footer {
        display:flex; align-items:center; justify-content:space-between;
        gap:12px; margin-top:2px;
      }
      #screen-dashboard .plan-card__cancel-btn {
        display:inline-flex; align-items:center; gap:7px;
        padding:7px 14px;
        font-family:'Inter Tight', system-ui, sans-serif;
        font-size:11.5px; font-weight:600;
        letter-spacing:0.02em;
        color:#dc2626;
        background:rgba(220,38,38,0.08);
        border:1px solid rgba(220,38,38,0.35);
        border-radius:999px;
        cursor:pointer;
        box-shadow: 0 1px 2px rgba(220,38,38,0.10);
        transition: color 0.15s ease, border-color 0.15s ease,
                    background-color 0.15s ease,
                    box-shadow 0.15s ease, transform 0.12s ease;
      }
      #screen-dashboard .plan-card__cancel-btn:hover:not(:disabled) {
        color:#ffffff;
        background:#dc2626;
        border-color:#dc2626;
        box-shadow: 0 4px 12px rgba(220,38,38,0.32);
        transform:translateY(-1px);
      }
      #screen-dashboard .plan-card__cancel-btn:active:not(:disabled) {
        transform:translateY(0);
        box-shadow: 0 2px 6px rgba(220,38,38,0.24);
      }
      #screen-dashboard .plan-card__cancel-btn:disabled {
        opacity:0.55; cursor:progress;
      }
      #screen-dashboard .plan-card__cancel-btn svg {
        flex-shrink:0; stroke-width:2.4;
      }

      #screen-dashboard .dash-btn-primary:hover {
        transform: translateY(-1px);
        background: #2547f4;
        box-shadow:
          inset 0 1px 0 rgba(255,255,255,0.22),
          inset 0 -1px 0 rgba(0,0,0,0.08),
          0 6px 16px rgba(234,106,60,0.22);
      }

      @keyframes dashShimmer {
        0% { background-position: 200% 0; }
        100% { background-position: -200% 0; }
      }

      @keyframes dashPulse {
        0%,100% { opacity:1; transform:scale(1); }
        50%     { opacity:0.45; transform:scale(0.7); }
      }

      /* ═══ MOTION LAYER ═══ */
      /* Mount-time fade-up — gated by [data-mounted] on screen */
      #screen-dashboard .dash-anim {
        opacity:0;
        transform:translateY(14px);
        transition:opacity 0.7s cubic-bezier(0.16,1,0.3,1),
                   transform 0.75s cubic-bezier(0.16,1,0.3,1);
        transition-delay:var(--anim-d, 0ms);
      }
      #screen-dashboard[data-mounted] .dash-anim {
        opacity:1;
        transform:translateY(0);
      }

      /* Plan card stagger — only when data-enter is set (first render) */
      #screen-dashboard .plan-card[data-enter] {
        animation: dashCardEnter 0.55s cubic-bezier(0.16,1,0.3,1) backwards;
        animation-delay: calc(var(--i, 0) * 55ms);
      }
      @keyframes dashCardEnter {
        from { opacity:0; transform:translateY(10px); }
        to   { opacity:1; transform:translateY(0); }
      }

      /* Live progress sheen — running cards feel alive */
      #screen-dashboard .plan-card__progress {
        position:relative;
      }
      #screen-dashboard .plan-card__progress::after {
        content:''; position:absolute; inset:0;
        background:linear-gradient(90deg,
                    transparent 0%,
                    rgba(255,255,255,0.55) 50%,
                    transparent 100%);
        transform:translateX(-100%);
        animation: dashProgressSheen 2.4s ease-in-out infinite;
        pointer-events:none;
      }

      @keyframes dashProgressSheen {
        0%   { transform:translateX(-100%); }
        55%  { transform:translateX(120%); }
        100% { transform:translateX(120%); }
      }

      /* Stat number tick — soft pulse on value change */
      #screen-dashboard .stat__value.is-tick {
        animation: dashStatTick 0.5s cubic-bezier(0.16,1,0.3,1);
      }
      @keyframes dashStatTick {
        0%   { transform:translateY(0); }
        40%  { transform:translateY(-3px); opacity:0.85; }
        100% { transform:translateY(0); }
      }

      /* Section header reveal — soft entrance when section toggles visible */
      #screen-dashboard section[data-just-shown] {
        animation: dashFadeUp 0.55s cubic-bezier(0.16,1,0.3,1) backwards;
      }
      @keyframes dashFadeUp {
        from { opacity:0; transform:translateY(10px); }
        to   { opacity:1; transform:translateY(0); }
      }

      @media (prefers-reduced-motion: reduce) {
        #screen-dashboard .stat__skeleton { animation: none; }
        #screen-dashboard .dash-section-ico--pulse,
        #screen-dashboard .plan-card__status-running::before {
          animation: none !important;
        }
        #screen-dashboard .plan-card:hover { transform: none; }
        #screen-dashboard .dash-btn-primary:hover { transform: none; }
        #screen-dashboard .dash-anim {
          opacity:1 !important; transform:none !important;
          transition:none !important;
        }
        #screen-dashboard .plan-card[data-enter],
        #screen-dashboard section[data-just-shown],
        #screen-dashboard .stat__value.is-tick {
          animation: none !important;
        }
        #screen-dashboard .plan-card__progress::after {
          animation: none !important;
          opacity: 0 !important;
        }
      }

      @media (max-width: 720px) {
        /* The container's inline style sets padding:96px 32px 80px — a desktop
           frame that eats too much of a narrow screen on the sides. Pull the
           sides/bottom in for phones, but keep the TOP clearing the fixed
           .flow-nav (~60px tall, position:fixed) plus a little breathing room —
           otherwise the content scrolls UNDER the nav and the header looks like
           it slides up behind the bar. (Inline styles win, so !important.) */
        #screen-dashboard .dash-container {
          padding:72px 20px 64px !important;
        }

        #screen-dashboard #dash-stats {
          grid-template-columns:1fr !important;
          border-top:1px solid rgba(15,23,42,0.09);
        }
        #screen-dashboard .stat {
          padding:18px 0 !important;
          border-right:none !important;
          border-bottom:1px solid rgba(15,23,42,0.07);
        }
        #screen-dashboard .stat:last-child { border-bottom:none; }

        /* Report/plan cards: the base grid is minmax(320px, 1fr), so each
           column holds a 320px MINIMUM. On a phone the usable width (viewport
           minus the page's side padding) drops below 320px, and the card can't
           shrink under its minimum — so it overflows to the right and its edge
           (including "Open report") gets clipped. Collapse to a single
           full-width column so cards fit the screen. */
        #screen-dashboard .dash-grid {
          grid-template-columns:1fr !important;
        }

        /* Header stacks (flex-wrap already), but the primary button wraps to a
           cramped ~140px block floating under the title. Make the header CTA
           full-width — the standard phone pattern — so it reads as a deliberate
           action. (Scoped to the header so the centered empty-state CTA and
           modal buttons keep their intrinsic width.) */
        #screen-dashboard header.dash-anim { gap:18px; }
        #screen-dashboard header.dash-anim .dash-btn-primary {
          width:100%;
          text-align:center;
        }

        /* Tighten the hero title so it doesn't dominate the small screen. */
        #screen-dashboard header.dash-anim h1 {
          font-size:2rem !important;
        }
      }
    </style>
  `;

  const greeting = el.querySelector('#dash-greeting');
  const errorEl  = el.querySelector('#dash-error');

  function _esc(s) {
    return String(s || '')
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  function _formatRelative(iso) {
    if (!iso) return '';
    try {
      // Defensive: backend should now always emit UTC-marked ISO
      // strings ("2026-05-09T02:30:00Z" or "+00:00"), but if an older
      // endpoint emits a naive string it would be parsed as LOCAL by
      // `new Date(...)` — for users in UTC+8 this surfaced as
      // "8h ago" on runs that finished seconds ago. We force-treat any
      // un-marked string as UTC by appending "Z" before parsing.
      let s = String(iso);
      const hasTz = /Z$/i.test(s) || /[+\-]\d{2}:?\d{2}$/.test(s);
      if (!hasTz) s = s + 'Z';
      const t = new Date(s).getTime();
      const dt = Math.max(0, (Date.now() - t) / 1000);
      if (dt < 60)    return `${Math.round(dt)}s ago`;
      if (dt < 3600)  return `${Math.round(dt / 60)}m ago`;
      if (dt < 86400) return `${Math.round(dt / 3600)}h ago`;
      return new Date(s).toLocaleDateString();
    } catch { return ''; }
  }

  function _renderActiveCard(p, staggerIdx) {
    const enter = (typeof staggerIdx === 'number')
      ? ` data-enter style="--i:${staggerIdx};"` : '';
    // Cancel button lives inside the card. stopPropagation in its
    // click handler keeps the card's "View progress" navigation from
    // also firing when the user explicitly aims for Cancel.
    // If the user already hit Cancel on this run, keep it in the pending
    // "Cancelling…" state across refreshes until the backend status flips.
    const _isCancelling = p.run_id && _cancellingRuns.has(p.run_id);
    const cancelBtn = p.run_id ? `
      <button type="button" class="plan-card__cancel-btn"
              data-run-id="${_esc(p.run_id)}"
              data-project-title="${_esc(p.title || p.scenario || 'this run')}"
              title="Cancel this run"${_isCancelling ? ' disabled' : ''}>
        <svg width="11" height="11" viewBox="0 0 24 24" fill="none"
             stroke="currentColor" stroke-width="2.4" stroke-linecap="round"
             stroke-linejoin="round" aria-hidden="true">
          <rect x="6" y="6" width="12" height="12" rx="1.5"/>
        </svg>
        <span>${_isCancelling ? 'Cancelling…' : 'Cancel'}</span>
      </button>` : '';
    return `
      <div class="plan-card plan-card--active" data-project-id="${_esc(p.id)}"${enter}>
        <div class="plan-card__meta">
          <span class="plan-card__status-running">${_isCancelling ? 'Cancelling…' : 'Running'}</span>
          <span>·</span>
          <span>started ${_formatRelative(p.created_at)}</span>
        </div>
        <h3 class="plan-card__title">
          ${_esc(p.title || p.scenario || '(no title)')}
        </h3>
        <div class="plan-card__progress">
          <div class="plan-card__progress-fill"
               data-run-id="${_esc(p.run_id || '')}"
               style="width:5%;"></div>
        </div>
        <div class="plan-card__footer">
          ${cancelBtn}
          <div class="plan-card__action">View progress →</div>
        </div>
      </div>
    `;
  }

  function _renderCompletedCard(p, staggerIdx) {
    const enter = (typeof staggerIdx === 'number')
      ? ` data-enter style="--i:${staggerIdx};"` : '';
    return `
      <div class="plan-card plan-card--completed" data-project-id="${_esc(p.id)}"${enter}>
        <div class="plan-card__meta">
          <span class="plan-card__status-completed">Completed</span>
          <span>·</span>
          <span>${_formatRelative(p.finished_at || p.created_at)}</span>
        </div>
        <h3 class="plan-card__title">
          ${_esc(p.title || p.scenario || '(no title)')}
        </h3>
        <div class="plan-card__action">Open report →</div>
      </div>
    `;
  }

  function _renderFailedCard(p, staggerIdx) {
    const enter = (typeof staggerIdx === 'number')
      ? ` data-enter style="--i:${staggerIdx};"` : '';
    return `
      <div class="plan-card plan-card--failed"
           data-project-id="${_esc(p.id)}"
           title="Click to see the full error"${enter}>
        <div class="plan-card__meta">
          <span class="plan-card__status-failed">Failed</span>
          <span>·</span>
          <span>${_formatRelative(p.finished_at || p.created_at)}</span>
        </div>
        <h3 class="plan-card__title">
          ${_esc(p.title || p.scenario || '(no title)')}
        </h3>
        ${p.error ? `<div style="font-size:11.5px; color:#94a3b8;
                                 line-height:1.5; margin-top:2px;
                                 font-family:'JetBrains Mono', monospace;
                                 white-space:nowrap; overflow:hidden;
                                 text-overflow:ellipsis; max-width:100%;">
          ${_esc(p.error.slice(0, 200))}
        </div>` : ''}
        <div style="margin-top:10px; font-size:11px; color:#f87171;
                    font-family:'JetBrains Mono',monospace;">
          View full error →
        </div>
      </div>
    `;
  }

  // Track which stats already animated so we count-up only on first reveal,
  // and remember the previous value so we can do a soft pulse on change.
  const _statSeen = new Map();

  function _animateCount(node, from, to, duration = 650) {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      node.textContent = String(to);
      return;
    }
    const start = performance.now();
    const tick = (now) => {
      const t = Math.min(1, (now - start) / duration);
      // ease-out cubic
      const eased = 1 - Math.pow(1 - t, 3);
      node.textContent = String(Math.round(from + (to - from) * eased));
      if (t < 1) requestAnimationFrame(tick);
      else node.textContent = String(to);
    };
    requestAnimationFrame(tick);
  }

  function _setStat(idTotal, idSub, n, subText) {
    const valEl = el.querySelector(`#${idTotal}`);
    const subEl = el.querySelector(`#${idSub}`);
    if (valEl) {
      const prev = _statSeen.get(idTotal);
      if (typeof n === 'number') {
        if (prev === undefined) {
          // First reveal — count up from zero with the skeleton clearing.
          _animateCount(valEl, 0, n, 700);
        } else if (prev !== n) {
          // Subsequent change — short tick pulse + instant text update.
          valEl.textContent = String(n);
          valEl.classList.remove('is-tick');
          // Force reflow so the animation can replay.
          void valEl.offsetWidth;
          valEl.classList.add('is-tick');
        } else {
          valEl.textContent = String(n);
        }
        _statSeen.set(idTotal, n);
      } else {
        valEl.textContent = String(n);
      }
    }
    if (subEl) subEl.textContent = subText;
  }

  // Modal showing the full error blob from a failed run. Renders the
  // backend's `error` field (which is already a full JSON-serialized
  // payload from _promote_project_row) as preformatted text + the
  // human-readable bits at the top. Click outside / press Esc to close.
  function _showErrorModal(p) {
    const existing = document.getElementById('dash-error-modal');
    if (existing) existing.remove();

    let parsed = null;
    try {
      // The error is often a stringified Python dict. Try JSON first,
      // then a loose conversion of single quotes for display.
      parsed = JSON.parse(p.error);
    } catch {
      try { parsed = JSON.parse((p.error || '').replace(/'/g, '"')); }
      catch { parsed = null; }
    }
    const human = parsed
      ? (parsed.error || parsed.message || parsed.reason || '')
      : '';

    const overlay = document.createElement('div');
    overlay.id = 'dash-error-modal';
    overlay.style.cssText =
      'position:fixed; inset:0; z-index:9999;' +
      'background:rgba(15,23,42,0.55); backdrop-filter:blur(4px);' +
      'display:flex; align-items:center; justify-content:center;' +
      'padding:24px; animation: dashErrFade 0.18s ease;';
    overlay.innerHTML = `
      <div style="background:#fff; max-width:720px; width:100%;
                  max-height:80vh; display:flex; flex-direction:column;
                  border-radius:14px; box-shadow:0 24px 60px rgba(15,23,42,0.25);
                  overflow:hidden; font-family:Inter Tight,system-ui,sans-serif;">
        <div style="padding:18px 22px; border-bottom:1px solid rgba(15,23,42,0.08);
                    display:flex; align-items:center; gap:12px;">
          <span style="display:inline-grid; place-items:center;
                       width:28px; height:28px; border-radius:50%;
                       background:rgba(248,113,113,0.14); color:#dc2626;
                       font-size:14px; font-weight:600;">✗</span>
          <div style="flex:1; min-width:0;">
            <div style="font-family:Source Serif 4,serif; font-size:1.05rem;
                        font-weight:500; color:#0f172a;
                        white-space:nowrap; overflow:hidden;
                        text-overflow:ellipsis;">
              ${_esc(p.title || p.scenario || '(no title)')}
            </div>
            <div style="font-size:11.5px; color:#94a3b8;
                        font-family:JetBrains Mono,monospace; margin-top:2px;">
              ${_esc(p.id)} · failed ${_esc(_formatRelative(p.finished_at || p.created_at))}
            </div>
          </div>
          <button id="dash-err-close" type="button"
                  style="background:none; border:none; font-size:22px;
                         color:#94a3b8; cursor:pointer; padding:4px 10px;">×</button>
        </div>
        <div style="padding:18px 22px; overflow-y:auto;">
          ${human ? `<div style="margin-bottom:14px; padding:12px 14px;
                                 background:rgba(248,113,113,0.06);
                                 border:1px solid rgba(248,113,113,0.18);
                                 border-radius:8px; color:#991b1b;
                                 font-family:JetBrains Mono,monospace;
                                 font-size:13px; line-height:1.55;">
            ${_esc(human)}
          </div>` : ''}
          <div style="font-size:11px; color:#94a3b8; letter-spacing:0.1em;
                      text-transform:uppercase; margin-bottom:6px;">
            Raw error payload
          </div>
          <pre style="margin:0; padding:14px; background:#0f172a;
                      color:#e2e8f0; border-radius:8px;
                      font-size:11.5px; line-height:1.55;
                      font-family:JetBrains Mono,monospace;
                      white-space:pre-wrap; word-break:break-word;
                      max-height:380px; overflow-y:auto;">${_esc(p.error || '(no error payload)')}</pre>
        </div>
      </div>
    `;
    document.body.appendChild(overlay);

    const close = () => overlay.remove();
    overlay.querySelector('#dash-err-close').addEventListener('click', close);
    overlay.addEventListener('click', (e) => {
      if (e.target === overlay) close();
    });
    const onKey = (e) => {
      if (e.key === 'Escape') { close(); document.removeEventListener('keydown', onKey); }
    };
    document.addEventListener('keydown', onKey);
  }

  async function refresh() {
    try {
      const body = await authFetchJson('/api/dashboard');
      const data = body.data || {};
      const active = data.active || [];
      const completed = data.completed || [];
      const failed = data.failed || [];
      const total = active.length + completed.length + failed.length;

      // Stats row
      _setStat('stat-total',     'stat-total-sub',     total,
               total === 0 ? 'No runs yet' :
                 total === 1 ? '1 analysis tracked' : `${total} analyses tracked`);
      _setStat('stat-active',    'stat-active-sub',    active.length,
               active.length === 0 ? 'All clear' :
                 active.length === 1 ? '1 run in flight' : `${active.length} runs in flight`);
      _setStat('stat-completed', 'stat-completed-sub', completed.length,
               completed.length === 0 ? 'No reports yet' : 'Reports ready');

      const statsWrap = el.querySelector('#dash-stats-wrap');
      if (statsWrap) {
        statsWrap.removeAttribute('data-loading');
        statsWrap.setAttribute('aria-busy', 'false');
      }

      // Empty state
      el.querySelector('#dash-empty').style.display = total === 0 ? '' : 'none';

      // Helper: reveal a section with an entrance flicker. Only fires on
      // the first time the section becomes visible so the 5s polling
      // refresh stays calm (no jitter, no re-flashing cards).
      const _revealSection = (sec) => {
        const wasHidden = (sec.style.display === 'none');
        sec.style.display = '';
        if (wasHidden) {
          sec.removeAttribute('data-just-shown');
          void sec.offsetWidth;
          sec.setAttribute('data-just-shown', '');
          setTimeout(() => sec.removeAttribute('data-just-shown'), 700);
        }
      };

      // Active
      const activeSec = el.querySelector('#dash-active-section');
      const activeList = el.querySelector('#dash-active-list');
      if (active.length) {
        const firstRender = !_renderedSections.active;
        _revealSection(activeSec);
        el.querySelector('#dash-active-title').textContent =
          `In progress · ${active.length}`;
        activeList.innerHTML = active
          .map((p, i) => _renderActiveCard(p, firstRender ? i : undefined))
          .join('');
        _renderedSections.active = true;
      } else {
        activeSec.style.display = 'none';
        _renderedSections.active = false;
      }

      // Completed
      const completedSec = el.querySelector('#dash-completed-section');
      const completedList = el.querySelector('#dash-completed-list');
      if (completed.length) {
        const firstRender = !_renderedSections.completed;
        _revealSection(completedSec);
        el.querySelector('#dash-completed-title').textContent =
          `Completed · ${completed.length}`;
        completedList.innerHTML = completed
          .map((p, i) => _renderCompletedCard(p, firstRender ? i : undefined))
          .join('');
        _renderedSections.completed = true;
      } else {
        completedSec.style.display = 'none';
        _renderedSections.completed = false;
      }

      // Failed
      const failedSec = el.querySelector('#dash-failed-section');
      const failedList = el.querySelector('#dash-failed-list');
      if (failed.length) {
        const firstRender = !_renderedSections.failed;
        _revealSection(failedSec);
        failedList.innerHTML = failed
          .map((p, i) => _renderFailedCard(p, firstRender ? i : undefined))
          .join('');
        _renderedSections.failed = true;
      } else {
        failedSec.style.display = 'none';
        _renderedSections.failed = false;
      }

      // Card click handlers
      activeList.querySelectorAll('.plan-card').forEach(card => {
        card.addEventListener('click', () => {
          const pid = card.dataset.projectId;
          // Active cards are runs launched from Studio, so route BACK into
          // Studio — its _onActivate → reattachLiveRun() rebuilds the live
          // session (replays the timeline, resumes the pollers) exactly like
          // a mid-run refresh. The old path dispatched loka:reattach-run,
          // which navigates to the legacy #agents screen (screen 3) — NOT
          // where a Studio run shows its progress, so the click appeared to
          // do nothing / land on the wrong view.
          const fill = card.querySelector('.plan-card__progress-fill');
          const runId = fill && fill.dataset.runId;
          if (runId && onReattachRun) {
            onReattachRun(runId);
            return;
          }
          // No run_id (older DB rows) or no reattach handler — fall back to
          // the original finished-project load path.
          if (onOpenSimulation) onOpenSimulation(pid);
        });
      });
      // Per-card Cancel — same backend call as the in-Simulation button,
      // wrapped in the shared confirm modal so users get one consistent
      // destructive-action UX. stopPropagation so the card's click
      // (navigate-to-sim) doesn't also fire.
      activeList.querySelectorAll('.plan-card__cancel-btn').forEach(btn => {
        btn.addEventListener('click', async (e) => {
          e.stopPropagation();
          const runId = btn.dataset.runId;
          const projectTitle = btn.dataset.projectTitle || 'this run';
          if (!runId || btn.disabled) return;
          const [{ showConfirmModal }, { cancelWorkflowRun }] = await Promise.all([
            import('../components/confirm_modal.js'),
            import('../lib/workflow_client.js'),
          ]);
          const confirmed = await showConfirmModal({
            title: 'Cancel this simulation?',
            body:
              `"${projectTitle}" will be marked cancelled right away and ` +
              'freed from your in-progress list. Any work still in flight ' +
              'winds down in the background. This cannot be resumed.',
            confirmText: 'Cancel run',
            cancelText: 'Keep running',
            tone: 'danger',
            footnote: 'Run ID: ' + runId,
          });
          if (!confirmed) return;
          btn.disabled = true;
          _cancellingRuns.add(runId);   // survives refreshes (see _renderActiveCard)
          const labelEl = btn.querySelector('span');
          if (labelEl) labelEl.textContent = 'Cancelling…';
          try {
            await cancelWorkflowRun(runId);
            // The backend now flips the DB row to 'cancelled' synchronously on
            // cancel, so an immediate refresh drops the run from "In progress"
            // at once — no 3s poll wait. The worker still reaps the compute in
            // the background. If a stale/older backend left it 'running', fall
            // back to the cooperative poll so the card doesn't get stuck.
            await refresh();
            const stillActive = el.querySelector(
              `.plan-card__cancel-btn[data-run-id="${runId}"]`);
            if (stillActive) _pollCancelCleared(runId);
            else _cancellingRuns.delete(runId);
          } catch (err) {
            _cancellingRuns.delete(runId);
            btn.disabled = false;
            if (labelEl) labelEl.textContent = 'Cancel failed';
            console.warn('cancel from dashboard failed:', err);
          }
        });
      });
      completedList.querySelectorAll('.plan-card').forEach(card => {
        card.addEventListener('click', () => {
          const pid = card.dataset.projectId;
          if (onOpenReport) onOpenReport(pid);
        });
      });
      // Failed cards: open a lightweight modal with the full error.
      // The dashboard endpoint already returns p.error in full (no
      // truncation server-side), so we just look it up by project id.
      failedList.querySelectorAll('.plan-card--failed').forEach(card => {
        card.addEventListener('click', () => {
          const pid = card.dataset.projectId;
          const proj = (failed || []).find(x => x.id === pid);
          if (proj) _showErrorModal(proj);
        });
      });

      // Per-active-run progress fetch
      for (const p of active) {
        if (!p.run_id) continue;
        authFetchJson(`/api/workflow/run/${p.run_id}/status`)
          .then(s => {
            const fill = activeList.querySelector(
              `.plan-card__progress-fill[data-run-id="${p.run_id}"]`
            );
            if (fill && s.data) {
              fill.style.width = (s.data.progress || 0) + '%';
            }
          })
          .catch(() => {});
      }

      errorEl.style.display = 'none';
    } catch (err) {
      const statsWrap = el.querySelector('#dash-stats-wrap');
      if (statsWrap) {
        statsWrap.removeAttribute('data-loading');
        statsWrap.setAttribute('aria-busy', 'false');
      }
      _setStat('stat-total', 'stat-total-sub', '—', 'Unavailable');
      _setStat('stat-active', 'stat-active-sub', '—', '');
      _setStat('stat-completed', 'stat-completed-sub', '—', '');
      console.warn('dashboard refresh failed:', err);
      el.querySelector('#dash-empty').style.display = 'none';
      errorEl.textContent = `Failed to load dashboard: ${err.message}`;
      errorEl.style.display = 'block';
    }
  }

  // Header buttons
  el.querySelector('#dash-new').addEventListener('click', () => {
    if (onNewAnalysis) onNewAnalysis();
  });
  el.querySelector('#dash-empty-cta').addEventListener('click', () => {
    if (onNewAnalysis) onNewAnalysis();
  });

  // Greeting
  function _refreshGreeting() {
    const d = getUserDisplay(getUser());
    greeting.textContent = d.title
      ? `Welcome back, ${d.title}.`
      : 'Welcome back.';
  }
  _refreshGreeting();

  // Track whether each section has been rendered before, so we can scope
  // the per-card stagger entry animation to first reveal only and avoid
  // re-flashing cards every poll tick.
  const _renderedSections = { active: false, completed: false, failed: false };

  // Polling
  let pollTimer = null;
  function _stop() {
    if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
  }
  function _scheduleNext() {
    _stop();
    pollTimer = setTimeout(() => {
      if (!el.classList.contains('active')) return;
      refresh().finally(_scheduleNext);
    }, 5000);
  }

  el._onActivate = () => {
    _refreshGreeting();
    // Re-trigger mount fade-up each time the screen becomes active.
    // Reset stat counters so the count-up replays on re-entry.
    el.removeAttribute('data-mounted');
    _statSeen.clear();
    _renderedSections.active = false;
    _renderedSections.completed = false;
    _renderedSections.failed = false;
    requestAnimationFrame(() => requestAnimationFrame(() => {
      el.setAttribute('data-mounted', '');
    }));
    refresh().finally(_scheduleNext);
  };
  el._onDeactivate = () => {
    _stop();
  };

  return el;
}
