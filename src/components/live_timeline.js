/**
 * Kimi-style live workflow timeline for #agents right panel.
 * Consumes the same `loka:run-event` payloads the backend writes to
 * /api/workflow/run/<id>/timeline (see workflow_executor.emit_run_event).
 */

let _stylesInjected = false;

const ACTION_VERBS = {
  CREATE_POST: 'posted',
  CREATE_COMMENT: 'commented',
  QUOTE_POST: 'quoted',
  REPOST: 'reposted',
  LIKE_POST: 'liked',
  LIKE_COMMENT: 'liked comment',
  DISLIKE_POST: 'disliked',
  DISLIKE_COMMENT: 'disliked comment',
  FOLLOW: 'followed',
  MUTE: 'muted',
  SEARCH_POSTS: 'searched',
  SEARCH_USER: 'searched user',
};

function esc(s) {
  return String(s ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

/** **bold** → <strong> (safe: escape first) */
function formatInlineMarkdown(s) {
  const t = esc(s);
  return t.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
}

/**
 * LLM responses sometimes pre-wrap entity names in markdown bold
 * (`**Marina Bay Sands**`). When we then template `Stakeholder **${name}**`
 * the name ends up doubly-wrapped (`Stakeholder ****Marina...****`) and
 * the regex above matches the outer pair only, leaving the inner
 * asterisks as visible literal characters. Strip a single matched
 * leading/trailing pair before formatting so re-wrapping is safe.
 */
function stripOuterBold(s) {
  if (typeof s !== 'string') return s;
  const trimmed = s.trim();
  const m = trimmed.match(/^\*\*(.+)\*\*$/s);
  return m ? m[1].trim() : trimmed;
}

/** Turn snake_case node ids into short titles for card headers. */
function humanizeNodeId(id) {
  if (!id || id === '_workflow') return 'Workflow';
  const s = String(id).replace(/_/g, ' ');
  return s.replace(/\b\w/g, (c) => c.toUpperCase());
}

function iconSvg(name) {
  const common = 'width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"';
  switch (name) {
    case 'play':
      return `<svg ${common}><polygon points="5 3 19 12 5 21 5 3"/></svg>`;
    case 'check':
      return `<svg ${common}><polyline points="20 6 9 17 4 12"/></svg>`;
    case 'x':
      return `<svg ${common}><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>`;
    case 'user':
      return `<svg ${common}><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>`;
    case 'box':
      return `<svg ${common}><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/></svg>`;
    case 'link':
      return `<svg ${common}><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>`;
    case 'users':
      return `<svg ${common}><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>`;
    case 'pulse':
      return `<svg ${common}><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>`;
    case 'file':
      return `<svg ${common}><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>`;
    case 'bubble':
      return `<svg ${common}><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>`;
    default:
      return `<svg ${common}><circle cx="12" cy="12" r="3"/></svg>`;
  }
}

function injectStylesOnce() {
  if (_stylesInjected) return;
  _stylesInjected = true;
  const s = document.createElement('style');
  s.id = 'live-timeline-styles';
  s.textContent = `
    .lt-root {
      display: none;
      flex-direction: column;
      flex: 1;
      min-height: 0;
      gap: 0;
    }
    .lt-root.is-visible { display: flex; }
    .lt-hint {
      font-family: 'Inter Tight', var(--font-sans, system-ui), sans-serif;
      font-size: 11px;
      color: var(--sim-muted, #94a3b8);
      padding: 10px 4px 14px;
      display: flex;
      align-items: center;
      gap: 8px;
      border-bottom: 1px dashed rgba(148,163,184,0.12);
      margin-bottom: 12px;
    }
    .lt-hint--pulse::before {
      content: '';
      width: 7px; height: 7px; border-radius: 50%;
      background: var(--sim-accent, #d97706);
      box-shadow: 0 0 10px var(--sim-accent, #d97706);
      animation: ltPulse 1.3s ease-in-out infinite;
    }
    @keyframes ltPulse {
      0%,100% { opacity: 1; transform: scale(1); }
      50% { opacity: 0.35; transform: scale(0.75); }
    }
    /* Entrance animations: transform only, no opacity. Elements are
       visible by default so a missed --pop class doesn't leave them
       hidden; the animation just adds a slight slide-in polish. */
    @keyframes ltCardPop {
      from { transform: translateY(14px) scale(0.985); }
      to { transform: translateY(0) scale(1); }
    }
    @keyframes ltRowPop {
      from { transform: translateX(-8px); }
      to { transform: translateX(0); }
    }
    @keyframes ltCompletePop {
      from { opacity: 0; transform: translateY(12px); }
      to { opacity: 1; transform: translateY(0); }
    }
    /* Persistent "AI is thinking" indicator at the bottom of the
       timeline. Shows users that the LLM is working during the long
       silent gap between node_started and the first stakeholder_added
       event (~30s) — without it the panel feels frozen. Sits OUTSIDE
       lt-scroll so it doesn't get scrolled out of view. */
    .lt-thinking {
      display: none;
      align-items: center;
      gap: 10px;
      padding: 10px 14px;
      margin: 0 14px 8px 14px;
      flex-shrink: 0;
      border-radius: 10px;
      background: linear-gradient(90deg,
        rgba(217,119,6,0.08) 0%,
        rgba(217,119,6,0.03) 50%,
        rgba(217,119,6,0.08) 100%);
      background-size: 200% 100%;
      border: 1px dashed rgba(217,119,6,0.22);
      font-family: 'JetBrains Mono', monospace;
      font-size: 11px;
      color: rgba(217,119,6,0.85);
      animation: ltThinkingShimmer 2.4s linear infinite;
    }
    .lt-thinking.is-visible { display: flex; }
    .lt-thinking__dots { display: inline-flex; gap: 4px; align-items: center; }
    .lt-thinking__dot {
      width: 6px; height: 6px; border-radius: 50%;
      background: rgba(217,119,6,0.85);
      animation: ltThinkingPulse 1.4s ease-in-out infinite;
    }
    .lt-thinking__dot:nth-child(2) { animation-delay: 0.2s; }
    .lt-thinking__dot:nth-child(3) { animation-delay: 0.4s; }
    .lt-thinking__label { flex: 1; min-width: 0; }
    .lt-thinking__elapsed {
      font-size: 10px;
      color: rgba(217,119,6,0.55);
      font-variant-numeric: tabular-nums;
    }
    @keyframes ltThinkingShimmer {
      0%   { background-position: 200% 0; }
      100% { background-position: -200% 0; }
    }
    @keyframes ltThinkingPulse {
      0%, 60%, 100% { opacity: 0.3; transform: scale(0.7); }
      30%           { opacity: 1;   transform: scale(1); }
    }
    .lt-scroll {
      flex: 1;
      min-height: 0;
      overflow-y: auto;
      overflow-x: hidden;
      padding-right: 6px;
      padding-left: 14px;
      display: flex;
      flex-direction: column;
      gap: 14px;
      position: relative;
    }
    /* Pin every direct child to its natural height. Without this, flex
       column children default to flex-shrink:1 and get squashed when
       total content exceeds the scroll container's height — that's what
       caused cards to collapse to just heads (rows shrunk to 0) and
       narrative strips to clip text mid-letter mid-demo. With shrink:0
       the children stay full size and overflow scrolls properly. */
    .lt-scroll > * { flex-shrink: 0; }
    .lt-scroll::before {
      content: '';
      position: absolute;
      left: 4px;
      top: 4px;
      bottom: 10px;
      width: 2px;
      border-radius: 2px;
      background: linear-gradient(180deg,
        rgba(217,119,6,0.55) 0%,
        rgba(217,119,6,0.12) 35%,
        rgba(148,163,184,0.1) 100%);
      pointer-events: none;
    }
    .lt-scroll::-webkit-scrollbar { width: 5px; }
    .lt-scroll::-webkit-scrollbar-thumb {
      background: rgba(217,119,6,0.25);
      border-radius: 99px;
    }
    .lt-strip {
      position: relative;
      display: flex;
      border-radius: 11px;
      border: 1px solid rgba(232,233,236,0.09);
      background: linear-gradient(145deg, rgba(22,24,30,0.95), rgba(12,13,18,0.78));
      box-shadow:
        0 1px 0 rgba(255,255,255,0.04) inset,
        0 10px 28px rgba(0,0,0,0.32);
      overflow: hidden;
      /* Default visible — see .lt-card / .lt-row note. Strips that lost
         their --visible class showed as empty pills between cards. */
      opacity: 1;
      transform: translateY(0);
      transition: opacity 0.4s cubic-bezier(0.22, 1, 0.36, 1), transform 0.4s cubic-bezier(0.22, 1, 0.36, 1);
    }
    .lt-strip--visible {
      opacity: 1;
      transform: translateY(0);
    }
    .lt-strip--muted { opacity: 0.92; }
    .lt-strip--muted.lt-strip--visible { opacity: 0.96; }
    .lt-strip__accent {
      width: 4px;
      flex-shrink: 0;
      background: linear-gradient(180deg, var(--sim-accent, #d97706), rgba(217,119,6,0.2));
    }
    .lt-strip--muted .lt-strip__accent { opacity: 0.65; }
    .lt-strip__body {
      flex: 1;
      min-width: 0;
      padding: 11px 14px 11px 12px;
    }
    .lt-narrative {
      font-family: 'Inter Tight', var(--font-sans, system-ui), sans-serif;
      font-size: 12.5px;
      line-height: 1.62;
      color: var(--sim-fg, #e8e9ec);
      margin: 0;
      padding: 0;
    }
    .lt-narrative strong {
      color: #fff;
      font-weight: 600;
      letter-spacing: -0.01em;
    }
    .lt-narrative--muted { color: var(--sim-muted, #94a3b8); font-size: 12px; }
    .lt-card {
      border: 1px solid rgba(232,233,236,0.1);
      border-radius: 12px;
      background: linear-gradient(165deg, rgba(20,22,28,0.92), rgba(12,14,18,0.82));
      overflow: hidden;
      box-shadow: 0 10px 32px rgba(0,0,0,0.28);
      /* Default to visible so a missed --pop class (e.g. tab hidden when
         raf2 was scheduled, or rapid event burst) doesn't leave the card
         permanently at opacity 0 — that produced thin "empty bar"
         artefacts between cards post-completion. The --pop class still
         animates from y:12px → y:0 for the entrance polish. */
      opacity: 1;
      transform: translateY(0);
    }
    .lt-card.lt-card--pop {
      animation: ltCardPop 0.48s cubic-bezier(0.22, 1, 0.36, 1) forwards;
    }
    .lt-card__head {
      display: flex; align-items: center; gap: 10px;
      padding: 11px 12px;
      border-bottom: 1px solid rgba(148,163,184,0.08);
      cursor: default;
      background: rgba(217,119,6,0.04);
    }
    .lt-card__icon {
      width: 28px; height: 28px;
      border-radius: 8px;
      background: rgba(217,119,6,0.14);
      color: var(--sim-accent, #d97706);
      display: grid; place-items: center;
      flex-shrink: 0;
      box-shadow: 0 0 14px rgba(217,119,6,0.12);
    }
    .lt-card__icon svg { display: block; }
    .lt-card__head-text {
      flex: 1;
      min-width: 0;
      font-size: 12px;
      font-weight: 600;
      color: #f1f5f9;
      line-height: 1.35;
      letter-spacing: -0.01em;
    }
    .lt-card__chev {
      color: rgba(217,119,6,0.55);
      font-size: 14px;
      font-weight: 300;
    }
    .lt-card__rows { padding: 2px 0 6px; }
    /* Swarm lives inside the active step card so users don't miss it below the card chrome */
    .lt-card__rows > .lt-swarm {
      margin: 4px 8px 10px;
    }
    .lt-row {
      display: flex;
      align-items: flex-start;
      gap: 10px;
      padding: 8px 12px;
      border-top: 1px solid rgba(148,163,184,0.06);
      /* Same fix as .lt-card: default visible so a stuck --pop class
         doesn't leave the row at opacity 0. Without this, rows that
         missed their pop window rendered as thin slivers (only their
         padding + bar visible), creating the "empty bar between cards"
         look the user reported post-completion. */
      opacity: 1;
    }
    .lt-row:first-child { border-top: none; }
    .lt-row:hover { background: rgba(255,255,255,0.025); }
    .lt-row.lt-row--pop {
      animation: ltRowPop 0.42s cubic-bezier(0.22, 1, 0.36, 1) forwards;
    }
    .lt-row__icon {
      color: rgba(217,119,6,0.85);
      flex-shrink: 0;
      margin-top: 1px;
    }
    .lt-row__body { flex: 1; min-width: 0; }
    .lt-row__primary {
      font-size: 11.5px;
      color: #e8e9ec;
      line-height: 1.48;
      word-break: break-word;
    }
    .lt-row__primary strong { color: #fff; font-weight: 600; }
    .lt-row__sub {
      font-size: 10.5px;
      color: #64748b;
      margin-top: 3px;
      line-height: 1.4;
    }
    .lt-row__bar {
      margin-top: 8px;
      height: 3px;
      border-radius: 99px;
      background: rgba(148,163,184,0.1);
      overflow: hidden;
    }
    .lt-row__bar-fill {
      height: 100%;
      border-radius: inherit;
      width: 0%;
      background: var(--sim-accent, #d97706);
      box-shadow: 0 0 12px rgba(217,119,6,0.35);
      transition: width 0.55s cubic-bezier(0.22, 1, 0.36, 1);
    }
    .lt-row__meta {
      font-size: 10px;
      color: #64748b;
      font-family: 'JetBrains Mono', ui-monospace, monospace;
      flex-shrink: 0;
      margin-left: 6px;
      align-self: center;
    }
    .lt-row--error .lt-row__primary { color: #fca5a5; }
    .lt-row--ok .lt-row__primary { color: #86efac; }
    .lt-swarm {
      border: 1px solid rgba(232,233,236,0.1);
      border-radius: 12px;
      background: linear-gradient(165deg, rgba(18,20,26,0.9), rgba(10,11,14,0.85));
      overflow: hidden;
      box-shadow: 0 10px 28px rgba(0,0,0,0.26);
      opacity: 0;
      transform: translateY(10px);
      animation: ltCardPop 0.45s cubic-bezier(0.22, 1, 0.36, 1) forwards;
    }
    .lt-swarm__head {
      display: flex; align-items: center; gap: 8px;
      padding: 10px 12px;
      font-size: 11px;
      font-weight: 600;
      color: #e8e9ec;
      border-bottom: 1px solid rgba(148,163,184,0.1);
      background: rgba(217,119,6,0.05);
    }
    .lt-swarm__head svg {
      color: var(--sim-accent, #d97706);
      flex-shrink: 0;
    }
    .lt-swarm__head span.sep { opacity: 0.4; margin: 0 4px; }
    .lt-swarm__count { color: #64748b; font-weight: 500; }
    .lt-swarm__list {
      max-height: 320px;
      overflow-y: auto;
      padding: 8px;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    /* Richer per-agent card: avatar + name + type + attribute chips
       (age/gender/MBTI/country) + profession + bio. Earlier this was a
       single grey one-liner — fine for a 200-agent swarm count, useless
       for inspecting WHO got generated in a small run. */
    .lt-swarm__item {
      display: flex;
      gap: 10px;
      border-radius: 8px;
      background: rgba(30,32,40,0.65);
      border: 1px solid rgba(148,163,184,0.07);
      padding: 9px 11px;
      animation: ltRowPop 0.35s ease both;
    }
    .lt-swarm__avatar {
      flex-shrink: 0;
      width: 28px; height: 28px; border-radius: 50%;
      display: grid; place-items: center;
      background: rgba(217,119,6,0.16);
      color: var(--sim-accent, #d97706);
      font-family: 'JetBrains Mono', monospace;
      font-size: 11px; font-weight: 700;
      letter-spacing: -0.5px;
      box-shadow: 0 0 8px rgba(217,119,6,0.12);
    }
    .lt-swarm__main { flex: 1; min-width: 0; }
    .lt-swarm__head-row {
      display: flex; align-items: baseline; gap: 6px;
      font-size: 11.5px; line-height: 1.3;
      flex-wrap: wrap;
    }
    .lt-swarm__name {
      color: #f1f5f9;
      font-weight: 600;
      letter-spacing: -0.01em;
    }
    .lt-swarm__type {
      font-family: 'JetBrains Mono', monospace;
      font-size: 9.5px;
      color: rgba(217,119,6,0.85);
      background: rgba(217,119,6,0.08);
      padding: 1px 5px;
      border-radius: 4px;
      letter-spacing: 0.02em;
    }
    .lt-swarm__chips {
      display: flex; flex-wrap: wrap; gap: 4px;
      margin-top: 5px;
    }
    .lt-swarm__dept {
      display: flex; align-items: center; gap: 8px;
      margin: 10px 0 4px; font-family: 'JetBrains Mono', monospace;
      font-size: 10px; letter-spacing: 0.06em; text-transform: uppercase;
      color: #7d96ff; white-space: nowrap;
    }
    .lt-swarm__dept::before, .lt-swarm__dept::after {
      content: ''; height: 1px; background: rgba(125,150,255,0.25); flex: 1;
    }
    .lt-swarm__chip--dept {
      color: #a8b9ff !important;
      background: rgba(37,71,244,0.16) !important;
      border: 1px solid rgba(37,71,244,0.35);
    }
    .lt-swarm__chip {
      font-family: 'JetBrains Mono', monospace;
      font-size: 9.5px;
      color: rgba(232,233,236,0.55);
      background: rgba(255,255,255,0.04);
      padding: 1px 6px;
      border-radius: 99px;
      border: 1px solid rgba(148,163,184,0.08);
    }
    .lt-swarm__job {
      margin-top: 5px;
      font-size: 10.5px;
      color: rgba(232,233,236,0.65);
      line-height: 1.35;
    }
    .lt-swarm__bio {
      margin-top: 4px;
      font-size: 10.5px;
      color: #94a3b8;
      line-height: 1.45;
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }
    .lt-swarm__interests {
      margin-top: 5px;
      font-size: 9.5px;
      color: rgba(232,233,236,0.42);
      font-family: 'JetBrains Mono', monospace;
      display: -webkit-box;
      -webkit-line-clamp: 1;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }
    .lt-complete {
      display: flex;
      align-items: flex-start;
      gap: 12px;
      padding: 15px 15px;
      border-radius: 12px;
      border: 1px solid rgba(217,119,6,0.22);
      background: linear-gradient(155deg, rgba(20,22,28,0.95), rgba(14,15,20,0.88));
      box-shadow: 0 12px 36px rgba(0,0,0,0.35);
      animation: ltCompletePop 0.5s cubic-bezier(0.22, 1, 0.36, 1) both;
    }
    .lt-complete__icon {
      width: 36px; height: 36px;
      border-radius: 10px;
      display: grid;
      place-items: center;
      font-size: 18px;
      flex-shrink: 0;
    }
    .lt-complete--ok {
      border-color: rgba(52,211,153,0.3);
    }
    .lt-complete--ok .lt-complete__icon {
      background: rgba(52,211,153,0.16);
      color: #34d399;
    }
    .lt-complete--err .lt-complete__icon {
      background: rgba(248,113,113,0.15);
      color: #f87171;
    }
    .lt-complete__title {
      font-size: 13px;
      font-weight: 600;
      color: #f8fafc;
    }
    .lt-complete__sub {
      font-size: 11px;
      color: #94a3b8;
      margin-top: 4px;
      line-height: 1.45;
    }
    .lt-stream-host {
      flex-shrink: 0;
      margin-top: 8px;
      max-height: 280px;
      overflow-y: auto;
    }
    .lt-stream-host:empty { display: none; }
  `;
  document.head.appendChild(s);
}

function raf2(fn) {
  requestAnimationFrame(() => requestAnimationFrame(fn));
}

/**
 * @param {HTMLElement} panelBody - `#sim-panel-body`
 */
export function mountLiveTimeline(panelBody) {
  injectStylesOnce();

  let root = panelBody.querySelector('#live-timeline');
  if (!root) {
    root = document.createElement('div');
    root.id = 'live-timeline';
    root.className = 'lt-root';
    root.innerHTML = `
      <div class="lt-scroll"></div>
      <div class="lt-thinking" id="lt-thinking" aria-live="polite">
        <span class="lt-thinking__dots" aria-hidden="true">
          <span class="lt-thinking__dot"></span>
          <span class="lt-thinking__dot"></span>
          <span class="lt-thinking__dot"></span>
        </span>
        <span class="lt-thinking__label">AI is thinking</span>
        <span class="lt-thinking__elapsed">0s</span>
      </div>
      <div class="lt-stream-host" id="live-timeline-stream"></div>
    `;
    panelBody.insertBefore(root, panelBody.firstChild);
  }

  const scroll = root.querySelector('.lt-scroll');
  const streamHost = root.querySelector('.lt-stream-host');
  const thinkingEl = root.querySelector('#lt-thinking');
  const thinkingLabel = thinkingEl.querySelector('.lt-thinking__label');
  const thinkingElapsed = thinkingEl.querySelector('.lt-thinking__elapsed');

  const nodeCards = new Map();
  let lastNodeId = null;
  let agentBurst = [];
  let agentBurstTimer = null;
  // Department grouping (org-angle runs): name→department for tagging
  // round_action rows, plus divider state so the swarm list renders agents
  // in sections per ministry/department instead of one flat stream.
  const agentDeptByName = new Map();
  let lastSwarmDept = null;   // department of the last appended card
  let seenAnyDept = false;    // population runs (no departments) skip dividers
  let swarmEl = null;
  let swarmCount = 0;
  /** Node id of the workflow card that should host `.lt-swarm` (profile_generation, etc.) */
  let swarmHostNodeId = null;

  // ── Thinking indicator state ──────────────────────────────────────
  // Shows a shimmering "AI is thinking" pill at the bottom of the panel
  // whenever the run is active, with a live elapsed-seconds counter and
  // a rotating context label that mirrors the latest workflow stage.
  // Hidden on run completion / failure so it doesn't linger.
  let thinkingActive = false;
  let thinkingStartedAt = 0;
  let thinkingTimer = null;
  let thinkingLabelText = 'AI is thinking';
  // Cycling reassurance phrases shown after the elapsed counter crosses
  // 5s — varies the wording so the user perceives forward motion even
  // when no new event has landed. Expanded list (was 4 phrases, felt
  // canned and repetitive on the long 30-90s LLM gaps) — these are
  // grouped roughly by the workflow phase they fit best, but they
  // rotate freely so any of them can show in any context.
  const THINKING_VARIANTS = [
    // Generic
    'AI is thinking',
    'Working on it',
    'Crunching the numbers',
    'Hold tight',
    // Reasoning / context
    'Reasoning over context',
    'Synthesising the inputs',
    'Connecting the dots',
    'Tracing relationships',
    'Cross-checking facts',
    // Generation / drafting
    'Drafting response',
    'Composing the analysis',
    'Sketching the argument',
    'Choosing the right framing',
    // Knowledge graph / data
    'Querying the knowledge graph',
    'Walking the entity graph',
    'Sampling agent memory',
    'Folding in fresh evidence',
    // Multi-agent
    'Listening to the agents',
    'Aggregating agent voices',
    'Weighing perspectives',
    // LLM specific
    'Calling the language model',
    'Streaming tokens',
    'Reading the response',
    // Polishing
    'Tightening the wording',
    'Polishing the section',
    'Reviewing for accuracy',
    // Encouraging on long waits
    'Almost there',
    'Just a moment longer',
    'Worth the wait',
  ];
  function _formatElapsed(ms) {
    const s = Math.max(0, Math.floor(ms / 1000));
    if (s < 60) return `${s}s`;
    return `${Math.floor(s / 60)}m${s % 60}s`;
  }
  function _tickThinking() {
    if (!thinkingActive) return;
    const elapsedMs = Date.now() - thinkingStartedAt;
    if (thinkingElapsed) thinkingElapsed.textContent = _formatElapsed(elapsedMs);
    // Rotate the reassurance phrase every 4s after the first 5s of
    // silence — keeps the pill from looking static during long waits.
    if (elapsedMs > 5000) {
      const idx = Math.floor((elapsedMs - 5000) / 4000) % THINKING_VARIANTS.length;
      const next = THINKING_VARIANTS[idx];
      if (thinkingLabel && thinkingLabel.textContent !== next + (thinkingLabelText !== 'AI is thinking' ? ` · ${thinkingLabelText}` : '')) {
        thinkingLabel.textContent = thinkingLabelText !== 'AI is thinking'
          ? `${next} · ${thinkingLabelText}`
          : next;
      }
    }
  }
  function startThinking(label) {
    thinkingActive = true;
    thinkingStartedAt = Date.now();
    thinkingLabelText = label || 'AI is thinking';
    if (thinkingLabel) thinkingLabel.textContent = thinkingLabelText;
    if (thinkingElapsed) thinkingElapsed.textContent = '0s';
    if (thinkingEl) thinkingEl.classList.add('is-visible');
    if (thinkingTimer) clearInterval(thinkingTimer);
    thinkingTimer = setInterval(_tickThinking, 1000);
  }
  function stopThinking() {
    thinkingActive = false;
    if (thinkingTimer) {
      clearInterval(thinkingTimer);
      thinkingTimer = null;
    }
    if (thinkingEl) thinkingEl.classList.remove('is-visible');
  }
  // Reset elapsed clock to 0 + optionally update label. Called on every
  // incoming event so the counter shows "time since last activity"
  // rather than "time since run started" — this is what users
  // intuitively want ("how long has it been silent?").
  function bumpThinking(label) {
    if (!thinkingActive) {
      startThinking(label || 'AI is thinking');
      return;
    }
    thinkingStartedAt = Date.now();
    if (label) {
      thinkingLabelText = label;
      if (thinkingLabel) thinkingLabel.textContent = label;
    }
    if (thinkingElapsed) thinkingElapsed.textContent = '0s';
  }

  function scrollToEnd() {
    scroll.scrollTop = scroll.scrollHeight;
  }

  function removeHint() {
    scroll.querySelectorAll('.lt-hint').forEach((h) => h.remove());
  }

  function cardHeadLabel(title, id) {
    const t = title != null && String(title).trim() !== '' ? String(title) : null;
    return esc(t || humanizeNodeId(id));
  }

  function ensureNodeCard(nodeId, title) {
    const id = nodeId || '_workflow';
    if (nodeCards.has(id)) return nodeCards.get(id);
    removeHint();
    const wrap = document.createElement('div');
    wrap.className = 'lt-card';
    wrap.dataset.nodeId = id;
    const head = document.createElement('div');
    head.className = 'lt-card__head';
    head.innerHTML = `
      <span class="lt-card__icon">${iconSvg('pulse')}</span>
      <span class="lt-card__head-text">${cardHeadLabel(title, id)}</span>
      <span class="lt-card__chev">›</span>
    `;
    const rows = document.createElement('div');
    rows.className = 'lt-card__rows';
    wrap.appendChild(head);
    wrap.appendChild(rows);
    scroll.appendChild(wrap);
    raf2(() => wrap.classList.add('lt-card--pop'));
    const obj = { wrap, rows, rowIndex: 0 };
    nodeCards.set(id, obj);
    scrollToEnd();
    return obj;
  }

  function addRow(nodeId, spec) {
    const { icon, primary, sub, meta, variant, progress } = spec;
    const card = ensureNodeCard(nodeId, null);

    const row = document.createElement('div');
    row.className = 'lt-row' + (variant === 'err' ? ' lt-row--error' : variant === 'ok' ? ' lt-row--ok' : '');

    const ic = document.createElement('div');
    ic.className = 'lt-row__icon';
    ic.innerHTML = iconSvg(icon);

    const body = document.createElement('div');
    body.className = 'lt-row__body';
    const p = document.createElement('div');
    p.className = 'lt-row__primary';
    p.innerHTML = formatInlineMarkdown(primary);
    body.appendChild(p);
    if (sub) {
      const su = document.createElement('div');
      su.className = 'lt-row__sub';
      su.textContent = sub;
      body.appendChild(su);
    }

    if (progress != null && Number.isFinite(progress) && progress >= 0) {
      const bar = document.createElement('div');
      bar.className = 'lt-row__bar';
      const fill = document.createElement('div');
      fill.className = 'lt-row__bar-fill';
      bar.appendChild(fill);
      body.appendChild(bar);
      const pct = Math.min(100, Math.max(0, progress * 100));
      raf2(() => { fill.style.width = `${pct}%`; });
    }

    row.appendChild(ic);
    row.appendChild(body);
    if (meta) {
      const m = document.createElement('span');
      m.className = 'lt-row__meta';
      m.textContent = meta;
      row.appendChild(m);
    }
    card.rows.appendChild(row);
    raf2(() => row.classList.add('lt-row--pop'));
    scrollToEnd();
    // Any non-narrative element breaks the consecutive-identical streak.
    _resetNarrativeDedup();
  }

  // Last narrative element + its raw text, used for dedup. Without
  // this the report agent's "Section 01 · 执行摘要 · tool 1/5" status
  // (which it re-emits on every LLM tool decision loop) stacks 5–10
  // identical strips back-to-back. Now we just bump a "× N" badge on
  // the existing strip when the same text repeats consecutively.
  let lastNarrativeEl = null;
  let lastNarrativeText = null;
  let lastNarrativeCount = 1;

  function appendNarrative(text, { muted } = {}) {
    if (!text) return;
    removeHint();
    // Also resets the thinking-elapsed counter — narratives are
    // typically loka:run-status pings every ~2s, so they're a strong
    // signal of "backend is alive".
    bumpThinking();

    // Dedup consecutive identical narratives — bump a badge instead of
    // appending a new strip. Reset on any non-narrative insertion (see
    // _resetNarrativeDedup calls from addRow / ensureSwarm / etc).
    if (lastNarrativeEl && lastNarrativeText === text) {
      lastNarrativeCount += 1;
      let badge = lastNarrativeEl.querySelector('.lt-narrative__count');
      if (!badge) {
        badge = document.createElement('span');
        badge.className = 'lt-narrative__count';
        badge.style.cssText =
          'margin-left:8px; padding:1px 7px; border-radius:99px;' +
          'background:rgba(217,119,6,0.18); color:#fbbf24;' +
          'font-family:JetBrains Mono,monospace; font-size:10px;' +
          'font-weight:600;';
        const para = lastNarrativeEl.querySelector('.lt-narrative');
        if (para) para.appendChild(badge);
      }
      badge.textContent = `× ${lastNarrativeCount}`;
      return;
    }

    const strip = document.createElement('div');
    strip.className = 'lt-strip' + (muted ? ' lt-strip--muted' : '');
    const accent = document.createElement('div');
    accent.className = 'lt-strip__accent';
    accent.setAttribute('aria-hidden', 'true');
    const bodyWrap = document.createElement('div');
    bodyWrap.className = 'lt-strip__body';
    const para = document.createElement('p');
    para.className = 'lt-narrative' + (muted ? ' lt-narrative--muted' : '');
    para.innerHTML = formatInlineMarkdown(text);
    bodyWrap.appendChild(para);
    strip.appendChild(accent);
    strip.appendChild(bodyWrap);
    scroll.appendChild(strip);
    scrollToEnd();
    raf2(() => strip.classList.add('lt-strip--visible'));

    lastNarrativeEl = strip;
    lastNarrativeText = text;
    lastNarrativeCount = 1;
  }

  function _resetNarrativeDedup() {
    lastNarrativeEl = null;
    lastNarrativeText = null;
    lastNarrativeCount = 1;
  }

  function ensureSwarm() {
    if (swarmEl) return swarmEl;
    removeHint();
    const wrap = document.createElement('div');
    wrap.className = 'lt-swarm';
    wrap.innerHTML = `
      <div class="lt-swarm__head">
        ${iconSvg('users')}
        <span>Agent swarm</span><span class="sep">|</span><span class="lt-swarm__count"><span class="lt-swarm__n">0</span> profiles</span>
      </div>
      <div class="lt-swarm__list"></div>
    `;
    let parent = scroll;
    if (swarmHostNodeId) {
      const card = nodeCards.get(swarmHostNodeId);
      if (card && card.rows) parent = card.rows;
    }
    parent.appendChild(wrap);
    swarmEl = wrap;
    swarmCount = 0;
    scrollToEnd();
    return wrap;
  }

  function flushAgentBurst() {
    agentBurstTimer = null;
    if (agentBurst.length === 0) return;
    const chunk = agentBurst.splice(0, agentBurst.length);
    const w = ensureSwarm();
    const list = w.querySelector('.lt-swarm__list');
    const nEl = w.querySelector('.lt-swarm__n');
    // Keep each department's staff together inside the burst (stable sort:
    // departments in first-seen order, unaffiliated agents last).
    if (chunk.some(it => it.department)) {
      seenAnyDept = true;
      const order = new Map();
      chunk.forEach(it => {
        const k = it.department || '\uffff';
        if (!order.has(k)) order.set(k, order.size);
      });
      chunk.sort((a, b) => order.get(a.department || '\uffff') - order.get(b.department || '\uffff'));
    }
    for (const item of chunk) {
      // Section divider whenever the department changes — the confirmed
      // hierarchy becomes visible sections in the spawn feed.
      const dept = item.department || '';
      if (seenAnyDept && dept !== lastSwarmDept) {
        const hdr = document.createElement('div');
        hdr.className = 'lt-swarm__dept';
        hdr.textContent = dept || 'Ecosystem · unaffiliated';
        list.appendChild(hdr);
        lastSwarmDept = dept;
      }
      swarmCount += 1;
      const div = document.createElement('div');
      div.className = 'lt-swarm__item';

      // Avatar = first 1-2 chars of the type, e.g. "Pe" for Person,
      // "Or" for Organization, "Fi" for FinancialAnalyst. Cheap visual
      // grouping cue that doesn't need a per-type color palette.
      const typeStr = String(item.type || 'Agent');
      const avatarChars = typeStr.replace(/[^A-Za-z]/g, '').slice(0, 2) || 'A';

      // Attribute chips (age / gender / MBTI / country). Skip any field
      // the backend didn't supply so we don't render empty pills.
      const chips = [];
      if (item.department) {
        chips.push(`<span class="lt-swarm__chip lt-swarm__chip--dept">${esc(item.department)}</span>`);
      }
      if (item.age != null && item.age !== '') {
        chips.push(`<span class="lt-swarm__chip">${esc(item.age)}y</span>`);
      }
      if (item.gender) {
        // Single-letter shorthand: M / F / O — keeps the chip tight
        const g = String(item.gender).toLowerCase();
        const gShort = g.startsWith('m') ? 'M' : g.startsWith('f') ? 'F' : (g[0] ? g[0].toUpperCase() : '?');
        chips.push(`<span class="lt-swarm__chip">${esc(gShort)}</span>`);
      }
      if (item.mbti) {
        chips.push(`<span class="lt-swarm__chip">${esc(String(item.mbti).toUpperCase())}</span>`);
      }
      if (item.country) {
        chips.push(`<span class="lt-swarm__chip">${esc(item.country)}</span>`);
      }
      const chipsHtml = chips.length
        ? `<div class="lt-swarm__chips">${chips.join('')}</div>` : '';

      const jobHtml = item.profession
        ? `<div class="lt-swarm__job">${esc(String(item.profession))}</div>` : '';

      const bioRaw = String(item.summary || item.persona || '');
      const bioHtml = bioRaw
        ? `<div class="lt-swarm__bio">${esc(bioRaw)}</div>` : '';

      const interests = Array.isArray(item.interests) ? item.interests : [];
      const interestsHtml = interests.length
        ? `<div class="lt-swarm__interests">· ${interests.map(t => esc(String(t))).join(' · ')}</div>` : '';

      div.innerHTML = `
        <div class="lt-swarm__avatar">${esc(avatarChars)}</div>
        <div class="lt-swarm__main">
          <div class="lt-swarm__head-row">
            <span class="lt-swarm__name">${esc(item.name || item.id)}</span>
            <span class="lt-swarm__type">${esc(typeStr)}</span>
          </div>
          ${chipsHtml}
          ${jobHtml}
          ${bioHtml}
          ${interestsHtml}
        </div>
      `;
      list.appendChild(div);
      while (list.children.length > 40) list.removeChild(list.firstChild);
    }
    if (nEl) nEl.textContent = String(swarmCount);
    scrollToEnd();
  }

  function scheduleAgentBurst(item) {
    agentBurst.push(item);
    if (agentBurstTimer) return;
    agentBurstTimer = setTimeout(flushAgentBurst, 320);
  }

  function reset() {
    scroll.innerHTML = '';
    streamHost.innerHTML = '';
    nodeCards.clear();
    lastNodeId = null;
    agentBurst = [];
    swarmEl = null;
    swarmCount = 0;
    swarmHostNodeId = null;
    _resetNarrativeDedup();
    // Kick off the thinking indicator immediately so the panel never
    // looks dead during the long initial LLM call before the first
    // stakeholder_added event arrives.
    startThinking('AI is thinking');
    if (agentBurstTimer) {
      clearTimeout(agentBurstTimer);
      agentBurstTimer = null;
    }
    const hint = document.createElement('div');
    hint.className = 'lt-hint lt-hint--pulse';
    hint.textContent = 'Connected · streaming workflow events';
    scroll.appendChild(hint);
    root.classList.remove('is-visible');
  }

  function show() {
    root.classList.add('is-visible');
  }

  function hide() {
    root.classList.remove('is-visible');
  }

  function complete(ok, message) {
    removeHint();
    stopThinking();
    const box = document.createElement('div');
    box.className = 'lt-complete ' + (ok ? 'lt-complete--ok' : 'lt-complete--err');
    box.innerHTML = `
      <div class="lt-complete__icon">${ok ? '✓' : '✕'}</div>
      <div>
        <div class="lt-complete__title">${ok ? 'Run complete' : 'Run failed'}</div>
        <div class="lt-complete__sub">${esc(message || (ok ? 'Opening report when ready.' : 'See message above.'))}</div>
      </div>
    `;
    scroll.appendChild(box);
    scrollToEnd();
  }

  /**
   * @param {object} evt - timeline event { type, node_id, data }
   */
  function consumeEvent(evt) {
    if (!evt || !evt.type) return;
    const d = evt.data || {};
    const nid = evt.node_id || lastNodeId || '_workflow';

    // Reset the "thinking" elapsed clock on every event — the user
    // wants to know "how long has it been silent", and an event of any
    // kind means the backend just produced output. Also pull the
    // current step name into the indicator label so the user sees
    // *what* the AI is currently thinking about.
    const stepLabel = d.name || evt.node_id || lastNodeId || null;
    bumpThinking(stepLabel ? `Working on ${stepLabel}` : 'AI is thinking');

    switch (evt.type) {
      case 'node_started': {
        lastNodeId = evt.node_id;
        const title = d.name || evt.node_id || 'Workflow step';
        ensureNodeCard(evt.node_id, title);
        const tool = d.tool ? ` · ${d.tool}` : '';
        addRow(evt.node_id, { icon: 'play', primary: `**Starting** ${d.name || evt.node_id}${tool}` });
        break;
      }
      case 'node_completed': {
        addRow(evt.node_id || lastNodeId, {
          icon: 'check',
          primary: `**Done** — ${d.name || evt.node_id || 'step'}`,
          variant: 'ok',
        });
        break;
      }
      case 'node_failed': {
        addRow(evt.node_id || lastNodeId, {
          icon: 'x',
          primary: `**Failed** — ${d.name || evt.node_id || 'step'}`,
          sub: d.error || '',
          variant: 'err',
        });
        break;
      }
      case 'world_built': {
        // "Build the World" — the reconstructed social system, shown before any
        // agent: decision core (upstream deciders), transmission channels, and
        // the influence graph size.
        const nodes = Array.isArray(d.nodes) ? d.nodes : [];
        const edges = Array.isArray(d.edges) ? d.edges : [];
        addRow(nid, {
          icon: 'box',
          primary: `**World built** · ${nodes.length} nodes / ${edges.length} influence links`,
          sub: (d.domains || []).slice(0, 6).join(' · '),
        });
        if ((d.decision_core || []).length) {
          addRow(nid, { icon: 'users', primary: `Decision core · **${(d.decision_core || []).join(' / ')}**` });
        }
        const chans = nodes.filter(n => n && n.kind === 'channel').map(n => n.name);
        if (chans.length) {
          addRow(nid, { icon: 'link', primary: `Transmission channels · ${chans.join(' · ')}` });
        }
        if ((d.key_variables || []).length) {
          addRow(nid, { icon: 'pulse', primary: `Key variables · ${(d.key_variables || []).slice(0, 8).join(' · ')}` });
        }
        break;
      }
      case 'axis_expanded': {
        // One row per expansion axis: "AXIS 03 · Aviation ecosystem → 62
        // named stakeholders". Makes the world-roster's breadth visible
        // instead of hiding behind the 12-item stakeholder cap below.
        const idx = String(d.index || 0).padStart(2, '0');
        const short = stripOuterBold(d.short_name || 'Axis');
        const cnt = Number(d.count) || 0;
        addRow(nid, {
          icon: 'users',
          primary: `AXIS ${idx} · **${short}**`,
          meta: `${cnt.toLocaleString()} named`,
        });
        break;
      }
      case 'stakeholder_added': {
        const name = stripOuterBold(d.name || '—');
        addRow(nid, {
          icon: 'user',
          primary: `Stakeholder **${name}**`,
          sub: stripOuterBold(d.summary || d.role || ''),
        });
        break;
      }
      case 'ontology_entity_type': {
        if (!d.name) break;
        addRow(nid, { icon: 'box', primary: `Entity type **${stripOuterBold(d.name)}**` });
        break;
      }
      case 'ontology_relation_type': {
        if (!d.from || !d.to) break;
        const lb = d.label || 'rel';
        addRow(nid, {
          icon: 'link',
          primary: `${d.from} **—[${lb}]→** ${d.to}`,
        });
        break;
      }
      case 'agents_total': {
        const target = d.target || d.actual || 0;
        const shown = d.shown ?? 0;
        addRow(nid, {
          icon: 'users',
          primary: `Targeting **${target.toLocaleString()}** agents`,
          sub: `${shown.toLocaleString()} shown on graph`,
        });
        break;
      }
      case 'agent_spawned': {
        // Forward the FULL enriched payload to the swarm renderer.
        // Earlier this stripped to just {id, name, type, summary} which
        // meant flushAgentBurst couldn't read age/mbti/country/etc and
        // every card came out as a plain one-liner regardless of what
        // the backend sent. Pass the whole d through so the chips +
        // profession + interests show up.
        if (!swarmHostNodeId && nid) swarmHostNodeId = nid;
        if (d.name && d.department) {
          agentDeptByName.set(String(d.name), String(d.department));
        }
        scheduleAgentBurst({
          id: d.id,
          name: d.name,
          department: d.department,
          type: d.type,
          summary: d.summary,
          persona: d.persona,
          age: d.age,
          gender: d.gender,
          mbti: d.mbti,
          country: d.country,
          profession: d.profession,
          interests: d.interests,
        });
        break;
      }
      case 'topic_classified': {
        // The step-0 frame: angle + the user-confirmed decision-core tree.
        // Without this case the event was silently dropped and the confirmed
        // hierarchy never appeared in the run's process output.
        const units = Array.isArray(d.structure) ? d.structure : [];
        const tree = units.map(u => {
          const kids = (u.children || []).length ? `（${u.children.join(' / ')}）` : '';
          return `${u.name}${kids}`;
        }).join(' · ');
        addRow(nid, {
          icon: 'users',
          primary: `Topic framed as **${d.angle || 'population'}**` +
                   (d.confirmed_by_user ? ' · structure confirmed by you' : ''),
          sub: (tree ? `Decision core: ${tree}` : '') +
               (d.summary ? `${tree ? ' — ' : ''}${d.summary}` : ''),
        });
        break;
      }
      case 'round_progress': {
        const t = d.total || 120;
        const r = d.round || 0;
        const frac = t ? r / t : 0;
        addRow(nid, {
          icon: 'pulse',
          primary: `Simulation **round ${r}** / ${t}`,
          progress: frac,
          meta: t ? `${Math.round(frac * 100)}%` : '',
        });
        break;
      }
      case 'round_action': {
        const verb = ACTION_VERBS[d.action_type] || d.action_type || 'acted';
        const an = d.agent_name || d.agent_id || 'Agent';
        // Department tag: actions read as "who (which unit) did what" so the
        // simulation feed itself shows the org structure at work.
        const dept = d.department || agentDeptByName.get(String(an)) || '';
        const tn = d.target_name ? ` ▸ ${d.target_name}` : '';
        const r = d.round != null ? `R${d.round}` : '';
        addRow(nid, {
          icon: 'bubble',
          primary: `**${an}**${dept ? ` \u00b7 ${dept}` : ''} ${verb}${tn}`,
          sub: d.content ? String(d.content).slice(0, 160) : '',
          meta: r,
        });
        break;
      }
      case 'log': {
        if (d.message) appendNarrative(d.message);
        break;
      }
      case 'report_section_start':
      case 'report_chunk':
      case 'report_section_end':
        break;
      default:
        addRow(nid, {
          icon: 'file',
          primary: evt.type,
          sub: JSON.stringify(d).slice(0, 200),
        });
    }
  }

  return {
    reset,
    show,
    hide,
    consumeEvent,
    appendNarrative,
    complete,
    getStreamHost: () => streamHost,
    rootEl: root,
  };
}
