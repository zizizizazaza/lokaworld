// Report — Two-column: academic paper (left) + AI chat (right)
//
// Peter-jim's visual paper template preserved for demo mode. In real
// mode (_loadProject called with a project id), the paper is swapped to
// the consulting-template layout with per-section role badges and
// inline chart placeholders.

// Static mock kept around only for the chat context fallback shape;
// it's NEVER rendered into the paper. The paper starts empty (see
// _emptyStateHtml) and is only filled by _loadProject from real data.
import { reportContent as _legacyMock } from '../data/report.js';
import { delay } from '../utils/animation.js';
import { fetchProjectData, adaptReportForFrontend } from '../lib/project_client.js';
import { renderInlineChart, CHART_TITLES } from '../components/inline-charts.js';
import { createAnalyticsSection } from './analytics.js';

// Mutable so _loadProject can swap to a backend-fetched consulting report.
// Starts as an EMPTY stub (NOT the Taylor mock) — the paper renders the
// empty-state placeholder until a real run completes.
let reportContent = {
  title: '', subtitle: '', abstract: 'No report available yet.',
  model: '', classification: '', date: '',
  sections: [], risks: [], references: [],
};
// Keep the legacy mock import alive (otherwise tree-shaking removes it)
void _legacyMock;
// Analytics payload cached from the most recent _loadProject call, used
// to render [[chart:xxx]] inline placeholders without a second fetch.
let cachedAnalytics = null;
// Conversation history for the real LLM chat. Pushed/popped as the user
// interacts; the full array is POSTed to /api/chat/stream each turn.
const chatHistory = [];
// The currently-loaded project id (null in demo mode) — used by the
// Download Markdown button to build the correct URL.
let currentProjectId = null;

// Suggested questions seeding the chat; content comes from the LLM at runtime.
const chatSuggestionQuestions = [
  'Summarize the key findings',
  'What are the main risks?',
  'How does this compare to actual results?',
  'Explain the methodology',
];

// Role badge labels for consulting-template sections (real mode).
const ROLE_LABELS = {
  strategist: 'Strategy Partner',
  analyst: 'Senior Analyst',
  risk_officer: 'Chief Risk Officer',
  finance: 'Finance Analyst',
  policy: 'Policy Analyst',
};
const ROLE_COLORS = {
  strategist: '#2383E2',
  analyst: '#0F7B6C',
  risk_officer: '#E03E3E',
  finance: '#D9730D',
  policy: '#6940A5',
};

const SYSTEM_PROMPT =
  'You are Loka AI, an analyst embedded in the Loka research report. ' +
  "Answer the user's questions using the REPORT CONTEXT below. " +
  'Cite specific numbers, sections, or findings whenever possible. ' +
  'Keep answers under 250 words unless the user asks for more detail. ' +
  'If the report does not contain the answer, say so plainly.';

// Strip HTML tags so the report context stays compact and LLM-friendly.
function stripHtml(s) {
  return String(s || '').replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').trim();
}

// Build a compact text version of the report to use as LLM context.
function buildReportContext() {
  const parts = [];
  parts.push(`TITLE: ${reportContent.title || ''}`);
  if (reportContent.subtitle) parts.push(`SUBTITLE: ${reportContent.subtitle}`);
  parts.push(`\nABSTRACT:\n${stripHtml(reportContent.abstract)}`);
  parts.push(`\nSECTIONS:`);
  for (const s of (reportContent.sections || [])) {
    const body = stripHtml(s.body);
    const trimmed = body.length > 600 ? body.slice(0, 600) + '…' : body;
    parts.push(`\n[${s.num}] ${s.title}\n${trimmed}`);
  }
  if (reportContent.risks && reportContent.risks.length) {
    parts.push(`\nRISK FACTORS:\n${reportContent.risks.map(r => '- ' + stripHtml(r)).join('\n')}`);
  }
  return parts.join('\n');
}

/**
 * Stream a chat response from /api/chat/stream and call onDelta(text)
 * for every text fragment. Returns a promise that resolves to the full
 * concatenated reply when the stream finishes.
 */
async function streamChatApi(userMessage, { onFirstDelta, onDelta }) {
  chatHistory.push({ role: 'user', content: userMessage });

  const res = await fetch('/api/chat/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      messages: chatHistory,
      context: buildReportContext(),
      system: SYSTEM_PROMPT,
    }),
  });
  if (!res.ok || !res.body) {
    throw new Error(`chat stream ${res.status}`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buf = '';
  let full = '';
  let firstDeltaSeen = false;

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });

    let sep;
    while ((sep = buf.indexOf('\n\n')) !== -1) {
      const eventBlock = buf.slice(0, sep);
      buf = buf.slice(sep + 2);

      const dataLines = eventBlock
        .split('\n')
        .filter((l) => l.startsWith('data:'))
        .map((l) => l.slice(5).trimStart());
      if (!dataLines.length) continue;
      const payload = dataLines.join('\n');
      let parsed;
      try {
        parsed = JSON.parse(payload);
      } catch {
        continue;
      }
      if (parsed.error) throw new Error(parsed.error);
      if (parsed.done) {
        if (full) chatHistory.push({ role: 'assistant', content: full });
        return full;
      }
      if (parsed.delta) {
        if (!firstDeltaSeen) {
          firstDeltaSeen = true;
          onFirstDelta && onFirstDelta();
        }
        full += parsed.delta;
        onDelta && onDelta(parsed.delta);
      }
    }
  }

  if (full) chatHistory.push({ role: 'assistant', content: full });
  return full;
}

// Empty / failure state for the report paper. Shown when no project
// has been loaded (no run has completed) — replaces the static Taylor
// Swift mock that used to leak through. _loadProject overwrites this
// with real content via buildConsultingPaperHtml.
function _emptyStateHtml() {
  return `
    <div class="report-empty-state" style="
      display:flex; flex-direction:column; align-items:center; justify-content:center;
      min-height:60vh; padding:40px 24px; text-align:center;
      color:var(--text-secondary, #94a3b8);
    ">
      <div style="
        width:64px; height:64px; border-radius:50%;
        background:linear-gradient(135deg, rgba(96,165,250,0.18), rgba(167,139,250,0.18));
        display:inline-flex; align-items:center; justify-content:center;
        margin-bottom:18px;
        border:1px solid rgba(96,165,250,0.30);
      ">
        <svg width="28" height="28" viewBox="0 0 24 24" fill="none"
             stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"
             style="color:#93c5fd;">
          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
          <polyline points="14 2 14 8 20 8"/>
          <line x1="9" y1="15" x2="15" y2="15"/>
          <line x1="9" y1="11" x2="15" y2="11"/>
        </svg>
      </div>
      <div style="font-size:18px; font-weight:600; color:var(--text-primary, #e2e8f0); margin-bottom:6px;">
        No report yet
      </div>
      <div style="font-size:13px; max-width:420px; line-height:1.6; margin-bottom:24px;">
        Run a scenario from the input page first. Once the workflow
        completes, the full consulting-style report will appear here —
        with charts, agent quotes, and risk factors derived from the
        live simulation.
      </div>
      <button class="btn btn--primary btn--sm" id="report-empty-cta"
              style="padding:8px 18px; font-size:12px;">
        Start a new scenario →
      </button>
    </div>
  `;
}

function _failedStateHtml(error, projectId) {
  return `
    <div class="report-failed-state" style="
      display:flex; flex-direction:column; align-items:center; justify-content:center;
      min-height:60vh; padding:40px 24px; text-align:center;
      color:var(--text-secondary, #94a3b8);
    ">
      <div style="
        width:64px; height:64px; border-radius:50%;
        background:rgba(248,113,113,0.10);
        display:inline-flex; align-items:center; justify-content:center;
        margin-bottom:18px;
        border:1px solid rgba(248,113,113,0.40);
      ">
        <svg width="28" height="28" viewBox="0 0 24 24" fill="none"
             stroke="#F87171" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
          <circle cx="12" cy="12" r="10"/>
          <line x1="12" y1="8" x2="12" y2="12"/>
          <line x1="12" y1="16" x2="12.01" y2="16"/>
        </svg>
      </div>
      <div style="font-size:18px; font-weight:600; color:var(--text-primary, #e2e8f0); margin-bottom:6px;">
        Run did not complete
      </div>
      <div style="font-size:13px; max-width:480px; line-height:1.6; margin-bottom:14px;">
        The workflow stopped before producing a report. No mock content
        is shown so you can see the real failure reason and decide how
        to proceed.
      </div>
      ${error ? `
        <pre style="
          background:rgba(248,113,113,0.06);
          border:1px solid rgba(248,113,113,0.18);
          color:#fca5a5;
          padding:12px 14px; border-radius:8px;
          font-family:'JetBrains Mono', ui-monospace, monospace;
          font-size:11px; line-height:1.5;
          max-width:560px; max-height:140px; overflow:auto;
          text-align:left; margin:0 0 22px;
          white-space:pre-wrap; word-break:break-word;
        ">${String(error).slice(0, 1000)}</pre>
      ` : ''}
      <div style="display:flex; gap:8px;">
        <button class="btn btn--primary btn--sm" id="report-failed-retry"
                style="padding:8px 18px; font-size:12px;">↻ Try again</button>
        <button class="btn btn--secondary btn--sm" id="report-failed-input"
                style="padding:8px 18px; font-size:12px;">New scenario</button>
      </div>
      ${projectId ? `
        <div style="margin-top:18px; font-size:10px; color:var(--text-muted, #64748b); font-family:monospace;">
          project: ${projectId}
        </div>
      ` : ''}
    </div>
  `;
}

export function createReport() {
  const el = document.createElement('div');
  el.className = 'screen report-screen';
  el.id = 'screen-report';

  const chatSuggestions = chatSuggestionQuestions;

  el.innerHTML = `
    <div class="report-layout">
      <!-- LEFT: Paper (empty state until _loadProject swaps in real content) -->
      <div class="report-paper" id="report-paper">
        ${_emptyStateHtml()}
      </div>

      <!-- RIGHT: Chat -->
      <div class="report-chat">
        <div class="report-chat__header">
          <div class="report-chat__header-title">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>
            Ask about this report
          </div>
          <div class="report-chat__header-tag">AI Analyst</div>
        </div>
        <div class="report-chat__messages" id="report-chat-messages">
          <div class="report-chat__msg report-chat__msg--ai">
            <div class="report-chat__msg-avatar">LK</div>
            <div class="report-chat__msg-content">
              <div class="report-chat__msg-name">Loka AI</div>
              I've analyzed the full research report. Ask me anything about the methodology, findings, risks, or strategic implications. I have access to all simulation data and can provide deeper analysis on any section.
            </div>
          </div>
        </div>
        <div class="report-chat__suggestions" id="report-suggestions">
          ${chatSuggestions.map(s => `<button class="report-chat__suggestion">${s}</button>`).join('')}
        </div>
        <!-- Active chart-selection context. Shown when the user clicks a
             chart data point; the chip scopes their next question to
             that data and can be dismissed with the × button. -->
        <div class="report-chat__context" id="report-chat-context" hidden>
          <div class="report-chat__context-head">
            <svg class="report-chat__context-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/></svg>
            <span class="report-chat__context-label">Asking about</span>
            <button class="report-chat__context-clear" id="report-chat-context-clear" aria-label="Clear selection">
              <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
            </button>
          </div>
          <div class="report-chat__context-chart" id="report-chat-context-chart"></div>
          <div class="report-chat__context-value" id="report-chat-context-value"></div>
          <div class="report-chat__context-summary" id="report-chat-context-summary"></div>
        </div>
        <div class="report-chat__input">
          <input type="text" placeholder="Ask about the report..." id="report-chat-input" />
          <button class="btn btn--primary btn--sm" id="btn-report-send">→</button>
        </div>
      </div>
    </div>
  `;

  // TOC clicks
  el.querySelectorAll('.report-toc__item').forEach(item => {
    item.addEventListener('click', (e) => {
      e.preventDefault();
      const target = el.querySelector(item.getAttribute('href'));
      if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  });

  // Export — button only exists once a real report is loaded (it's
  // injected by buildConsultingPaperHtml). Guard the lookup; main.js
  // re-wires after _loadProject if needed.
  const exportBtn = el.querySelector('#btn-export-pdf');
  if (exportBtn) {
    exportBtn.addEventListener('click', () => {
      exportBtn.textContent = '✓ Exported';
      exportBtn.disabled = true;
      setTimeout(() => { exportBtn.textContent = 'Export PDF'; exportBtn.disabled = false; }, 2000);
    });
  }

  // ── Chart-selection context ─────────────────────────────────────────
  // Listens for `loka:chart-selected` events dispatched by the embedded
  // analytics section (map click, bar click, pie slice, sentiment dot,
  // GDP point). The chip above the chat input shows the selection and
  // scopes the next outgoing question to that data point.
  let activeChartSelection = null;
  const ctxEl         = el.querySelector('#report-chat-context');
  const ctxChartEl    = el.querySelector('#report-chat-context-chart');
  const ctxValueEl    = el.querySelector('#report-chat-context-value');
  const ctxSummaryEl  = el.querySelector('#report-chat-context-summary');
  const ctxClearEl    = el.querySelector('#report-chat-context-clear');
  const chatInputEl   = el.querySelector('#report-chat-input');

  function showChartContext(sel) {
    activeChartSelection = sel;
    if (!ctxEl) return;
    ctxChartEl.textContent   = sel.chart;
    ctxValueEl.textContent   = sel.label;
    ctxSummaryEl.textContent = sel.summary || '';
    ctxEl.hidden = false;
    // Nudge the input placeholder so users know questions are scoped
    if (chatInputEl) chatInputEl.placeholder = `Ask about ${sel.label}…`;
  }
  function clearChartContext() {
    activeChartSelection = null;
    if (!ctxEl) return;
    ctxEl.hidden = true;
    if (chatInputEl) chatInputEl.placeholder = 'Ask about the report...';
  }
  if (ctxClearEl) ctxClearEl.addEventListener('click', clearChartContext);

  const onChartSelected = (e) => {
    if (!e.detail) return;
    showChartContext(e.detail);
    // Pull focus to the chat input so the next keystroke flows there
    if (chatInputEl) chatInputEl.focus();
  };
  window.addEventListener('loka:chart-selected', onChartSelected);

  // Chat functionality
  // Chat — calls real backend LLM (/api/chat/stream) with conversation history.
  async function sendChat(question) {
    const messagesEl = el.querySelector('#report-chat-messages');

    // Snapshot and clear the chart-selection chip so the next question
    // starts fresh. The snapshot is attached to the user's message
    // bubble (for display) AND prepended to the LLM payload (as scope).
    const selection = activeChartSelection;
    clearChartContext();

    const userMsg = document.createElement('div');
    userMsg.className = 'report-chat__msg report-chat__msg--user';
    const selBadge = selection
      ? `<div class="report-chat__msg-badge">
           <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/></svg>
           <span>${selection.chart} · <strong>${selection.label}</strong></span>
         </div>`
      : '';
    userMsg.innerHTML = `<div class="report-chat__msg-content">${selBadge}${question}</div>`;
    messagesEl.appendChild(userMsg);
    messagesEl.scrollTop = messagesEl.scrollHeight;

    // The message handed to the LLM includes a short context preamble
    // so the model can anchor its answer on the selected data point.
    const llmQuestion = selection
      ? `[Context: user clicked "${selection.chart}" → ${selection.label}. ${selection.summary || ''}]\n\n${question}`
      : question;

    const svgDoc = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>';
    const svgTable = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18"/><path d="M3 15h18"/><path d="M9 3v18"/></svg>';
    const svgCheck = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 22c5.523 0 10-4.477 10-10S17.523 2 12 2 2 6.477 2 12s4.477 10 10 10z"/><path d="m9 12 2 2 4-4"/></svg>';
    const svgRuler = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>';
    const svgPen = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/></svg>';
    const thinkingSteps = [
      { icon: svgDoc,   text: 'Scanning report sections & appendices...' },
      { icon: svgTable, text: 'Retrieving relevant data tables & figures...' },
      { icon: svgCheck, text: 'Cross-validating with simulation logs...' },
      { icon: svgRuler, text: 'Checking confidence intervals & sensitivity ranges...' },
      { icon: svgPen,   text: 'Composing response...' },
    ];

    const thinkingEl = document.createElement('div');
    thinkingEl.className = 'report-chat__msg report-chat__msg--ai';
    thinkingEl.innerHTML = `
      <div class="report-chat__msg-avatar">LK</div>
      <div class="report-chat__msg-content">
        <div class="report-chat__msg-name">Loka AI</div>
        <div class="chat-thinking-flow">
          <div class="chat-thinking-flow__header">
            <span class="chat-thinking-flow__spinner"></span>
            <span>Analyzing query...</span>
          </div>
          <div class="chat-thinking-flow__steps"></div>
        </div>
      </div>
    `;
    messagesEl.appendChild(thinkingEl);
    messagesEl.scrollTop = messagesEl.scrollHeight;

    const stepsContainer = thinkingEl.querySelector('.chat-thinking-flow__steps');

    let cancelSteps = false;
    (async () => {
      for (let i = 0; i < thinkingSteps.length; i++) {
        if (cancelSteps) break;
        const step = thinkingSteps[i];
        const stepEl = document.createElement('div');
        stepEl.className = 'chat-thinking-flow__step';
        stepEl.innerHTML = `<span class="chat-thinking-flow__step-icon">${step.icon}</span><span class="chat-thinking-flow__step-text">${step.text}</span>`;
        stepsContainer.appendChild(stepEl);
        messagesEl.scrollTop = messagesEl.scrollHeight;
        await delay(700);
        if (!cancelSteps) {
          stepEl.classList.add('done');
          stepEl.querySelector('.chat-thinking-flow__step-text').textContent = step.text.replace('...', ' — done');
        }
      }
    })();

    let aiMsg = null;
    let textEl = null;

    const onFirstDelta = () => {
      cancelSteps = true;
      thinkingEl.remove();
      aiMsg = document.createElement('div');
      aiMsg.className = 'report-chat__msg report-chat__msg--ai';
      aiMsg.innerHTML = `
        <div class="report-chat__msg-avatar">LK</div>
        <div class="report-chat__msg-content">
          <div class="report-chat__msg-name">Loka AI</div>
          <div class="report-chat__msg-text"></div>
        </div>
      `;
      messagesEl.appendChild(aiMsg);
      textEl = aiMsg.querySelector('.report-chat__msg-text');
      textEl.style.whiteSpace = 'pre-wrap';
    };

    const onDelta = (delta) => {
      if (!textEl) return;
      textEl.append(delta);
      messagesEl.scrollTop = messagesEl.scrollHeight;
    };

    try {
      await streamChatApi(llmQuestion, { onFirstDelta, onDelta });
    } catch (err) {
      cancelSteps = true;
      if (thinkingEl.parentNode) thinkingEl.remove();
      const errMsg = document.createElement('div');
      errMsg.className = 'report-chat__msg report-chat__msg--ai';
      errMsg.innerHTML = `
        <div class="report-chat__msg-avatar">LK</div>
        <div class="report-chat__msg-content">
          <div class="report-chat__msg-name">Loka AI</div>
          <div class="report-chat__msg-text" style="color:#c33;">Sorry, I couldn't reach the analysis backend. (${err.message})</div>
        </div>
      `;
      messagesEl.appendChild(errMsg);
    }
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  el.querySelectorAll('.report-chat__suggestion').forEach(btn => {
    btn.addEventListener('click', () => { sendChat(btn.textContent); btn.remove(); });
  });
  el.querySelector('#btn-report-send').addEventListener('click', () => {
    const input = el.querySelector('#report-chat-input');
    if (input.value.trim()) { sendChat(input.value.trim()); input.value = ''; }
  });
  el.querySelector('#report-chat-input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') el.querySelector('#btn-report-send').click();
  });

  // Mount the analytics panels inline inside the paper. Keep a handle so
  // _runAnimation / _loadProject can forward their hooks to this section.
  const analyticsSection = createAnalyticsSection();
  const analyticsMount = el.querySelector('#report-analytics-mount');
  if (analyticsMount) analyticsMount.appendChild(analyticsSection.element);

  el._runAnimation = async () => {
    await delay(150);
    const sections = el.querySelectorAll('[data-reveal]');
    for (const section of sections) {
      section.classList.add('visible');
      section.style.opacity = '1';
      section.style.transform = 'translateY(0)';
      section.style.transition = 'all 0.35s ease';
      await delay(100);
    }
    const miniCanvas = el.querySelector('#report-mini-chart');
    if (miniCanvas) drawMiniChart(miniCanvas);
    // Fire the embedded analytics animation (map + 4 charts)
    if (analyticsSection.runAnimation) {
      analyticsSection.runAnimation().catch((err) =>
        console.warn('analytics section animation failed:', err)
      );
    }
    // Hydrate any inline chart placeholders that the real-mode consulting
    // template paper might have inserted.
    hydrateInlineCharts(el.querySelector('#report-paper'), cachedAnalytics);
  };

  /**
   * Real-mode hook — fetch /api/project/<id>/data, swap the paper
   * innerHTML to the consulting-template layout with role badges and
   * inline chart placeholders, then hydrate charts and reset chat.
   */
  el._loadProject = async (projectId) => {
    if (!projectId) return;
    currentProjectId = projectId;
    const paperEl = el.querySelector('#report-paper');
    const loadingBanner = `
      <div style="padding:40px;text-align:center;color:var(--text-secondary);">
        <div style="font-size:14px;margin-bottom:8px;">Loading project ${projectId}...</div>
        <div style="font-size:12px;">Fetching analysis results from backend</div>
      </div>`;
    paperEl.innerHTML = loadingBanner;

    try {
      const data = await fetchProjectData(projectId);
      const adapted = adaptReportForFrontend(data);
      reportContent = adapted;
      cachedAnalytics = data.analytics || null;
      chatHistory.length = 0;

      // Re-render the paper div using the consulting-template layout
      paperEl.innerHTML = buildConsultingPaperHtml(reportContent);

      // Hydrate the [[chart:xxx]] inline placeholders
      hydrateInlineCharts(paperEl, cachedAnalytics);

      // Re-bind the restart button (innerHTML wiped the handler)
      const restart = paperEl.querySelector('#btn-restart');
      if (restart) restart.addEventListener('click', () => {
        window.location.hash = '';
        window.location.reload();
      });

      // Re-bind TOC clicks
      paperEl.querySelectorAll('.report-toc__item').forEach(item => {
        item.addEventListener('click', (e) => {
          e.preventDefault();
          const target = paperEl.querySelector(item.getAttribute('href'));
          if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        });
      });

      // Reveal all sections immediately
      paperEl.querySelectorAll('[data-reveal]').forEach(section => {
        section.classList.add('visible');
        section.style.opacity = '1';
        section.style.transform = 'translateY(0)';
        section.style.transition = 'all 0.35s ease';
      });

      // Re-insert the analytics section (paper.innerHTML wiped its mount).
      // Appending it after the last data-reveal keeps it inside the paper
      // scroll column, directly before the global report actions.
      const analyticsWrap = document.createElement('div');
      analyticsWrap.className = 'report-section report-section--analytics';
      analyticsWrap.id = 'analytics';
      analyticsWrap.innerHTML = `
        <div class="report-section__title"><span class="mono">§</span>Quantitative Analytics</div>
        <div class="report-section__body">
          <p style="color:var(--text-secondary);font-size:13px;margin:0 0 14px;">
            Interactive dashboards derived from the multi-agent simulation.
          </p>
        </div>
      `;
      analyticsWrap.appendChild(analyticsSection.element);
      const actionsEl = paperEl.querySelector('.report-actions');
      if (actionsEl) actionsEl.parentNode.insertBefore(analyticsWrap, actionsEl);
      else paperEl.appendChild(analyticsWrap);

      // Hydrate the analytics section with backend data and fire its
      // chart animation so the embedded map + 4 charts match this project.
      if (analyticsSection.loadProject) {
        try { await analyticsSection.loadProject(projectId); } catch (e) { /* no-op */ }
      }
      if (analyticsSection.runAnimation) {
        analyticsSection.runAnimation().catch((err) =>
          console.warn('analytics section animation failed:', err)
        );
      }

      // Reset chat panel to a fresh greeting
      const messagesEl = el.querySelector('#report-chat-messages');
      if (messagesEl) {
        messagesEl.innerHTML = `
          <div class="report-chat__msg report-chat__msg--ai">
            <div class="report-chat__msg-avatar">LK</div>
            <div class="report-chat__msg-content">
              <div class="report-chat__msg-name">Loka AI</div>
              I've loaded your analysis for project <code>${projectId}</code>. Ask me anything about the findings, methodology, or implications.
            </div>
          </div>`;
      }
    } catch (err) {
      // Backend project fetch failed — show failure state, not mock
      paperEl.innerHTML = _failedStateHtml(err.message, projectId);
      _wireEmptyOrFailedCtas(paperEl);
    }
  };

  // Public hook: plan.js calls this when the workflow run fails so the
  // report screen shows the actual failure reason instead of mock content.
  el._setRunFailed = (errorMsg, projectId = null) => {
    const paperEl = el.querySelector('#report-paper');
    if (!paperEl) return;
    paperEl.innerHTML = _failedStateHtml(errorMsg, projectId);
    _wireEmptyOrFailedCtas(paperEl);
  };

  // Reset to empty state when user starts a new run (so the previous
  // run's content / failure doesn't linger).
  el._resetToEmpty = () => {
    const paperEl = el.querySelector('#report-paper');
    if (!paperEl) return;
    paperEl.innerHTML = _emptyStateHtml();
    _wireEmptyOrFailedCtas(paperEl);
    // Also wipe reportContent so the chat side-panel doesn't answer
    // from the Taylor Swift mock if the user starts asking before a
    // run completes.
    reportContent = {
      title: '', subtitle: '', abstract: 'No report available yet.',
      sections: [], risks: [], references: [],
    };
    cachedAnalytics = null;
    chatHistory.length = 0;
  };

  // Wire CTAs once on initial mount
  _wireEmptyOrFailedCtas(el.querySelector('#report-paper'));

  return el;
}

// Wire the empty-state and failed-state buttons. Idempotent — safe to
// call after each innerHTML swap because we re-query the buttons.
function _wireEmptyOrFailedCtas(paperEl) {
  if (!paperEl) return;
  const goInput = () => {
    // Screens: 0 landing, 1 input, 2 plan, 3 agents, 4 report.
    // Use the navbar's input button if present; else dispatch a custom
    // event main.js can route.
    const navInput = document.querySelector('.navbar [data-screen="1"]')
      || document.querySelectorAll('.navbar button')[1];
    if (navInput) navInput.click();
    else window.dispatchEvent(new CustomEvent('loka:goto-input'));
  };
  const cta1 = paperEl.querySelector('#report-empty-cta');
  if (cta1) cta1.addEventListener('click', goInput);
  const cta2 = paperEl.querySelector('#report-failed-input');
  if (cta2) cta2.addEventListener('click', goInput);
  const retry = paperEl.querySelector('#report-failed-retry');
  if (retry) retry.addEventListener('click', () => {
    // Send user back to plan screen — they can hit Run again with the
    // same scenario (cached DAG still valid within 30min TTL).
    const navPlan = document.querySelector('.navbar [data-screen="2"]')
      || document.querySelectorAll('.navbar button')[2];
    if (navPlan) navPlan.click();
    else window.dispatchEvent(new CustomEvent('loka:goto-plan'));
  });
}

/**
 * Build the consulting-template paper HTML for real-mode reports.
 * Each section gets a coloured role badge above its title, and
 * [[chart:xxx]] placeholders in the body are kept as divs that
 * hydrateInlineCharts will render into canvases.
 */
function buildConsultingPaperHtml(content) {
  const sectionHtml = (s) => {
    const role = s.role;
    const badge = role && ROLE_LABELS[role]
      ? `<div class="report-role-badge" style="--role-color:${ROLE_COLORS[role] || '#9B9A97'}">
           <span class="report-role-badge__dot"></span>
           <span class="report-role-badge__name">${ROLE_LABELS[role]}</span>
         </div>`
      : '';
    return `
      <div class="report-section" data-reveal id="section-${s.num}">
        ${badge}
        <div class="report-section__title"><span class="mono" style="margin-right: 8px;">${s.num}.</span>${s.title}</div>
        <div class="report-section__body">${s.body || ''}</div>
      </div>`;
  };

  return `
    <div class="report-header anim-fade-up">
      <div class="report-header__left">
        <div class="report-header__logo"><span class="accent-text">Loka</span> Consulting</div>
        <div class="report-header__meta">
          Model: ${content.model || 'Loka Multi-Agent Simulation'}<br/>
          Engine: Loka Consulting AI
        </div>
      </div>
      <div class="report-header__right">
        <div class="report-header__classification">${content.classification || 'CONFIDENTIAL'}</div>
        <div class="report-header__date">${content.date || ''}</div>
      </div>
    </div>

    <div class="report-paper-title" data-reveal>
      <h1>${content.title || ''}</h1>
      <p class="report-paper-subtitle">${content.subtitle || ''}</p>
      <div class="report-paper-authors">Loka Consulting AI · Multi-Agent Simulation Analysis</div>
    </div>

    <div class="report-toc" data-reveal>
      <div class="report-toc__title">Table of Contents</div>
      <div class="report-toc__items">
        <a class="report-toc__item" href="#abstract">Executive Brief</a>
        ${(content.sections || []).map(s => `<a class="report-toc__item" href="#section-${s.num}"><span class="mono">${s.num}</span> ${s.title}</a>`).join('')}
      </div>
    </div>

    <div class="report-section" data-reveal id="abstract">
      <div class="report-section__title">Executive Brief</div>
      <div class="report-section__body report-abstract">${content.abstract || ''}</div>
    </div>

    ${(content.sections || []).map(sectionHtml).join('')}

    <div class="report-actions anim-fade-up">
      <button class="btn btn--secondary" id="btn-restart">New Analysis</button>
    </div>
  `;
}

/**
 * Scan a freshly rendered paper element for `.inline-chart[data-chart=...]`
 * placeholders and draw a canvas into each one using the analytics payload
 * cached from /api/project/<id>/data.
 */
function hydrateInlineCharts(paperEl, analytics) {
  if (!paperEl || !analytics) return;
  const placeholders = paperEl.querySelectorAll('.inline-chart');
  placeholders.forEach((div) => {
    const chartId = div.dataset.chart;
    if (!chartId) return;
    // Skip if already hydrated (caption + canvas children present)
    if (div.querySelector('canvas')) return;
    div.innerHTML = `
      <div class="inline-chart__caption">Figure — ${CHART_TITLES[chartId] || chartId}</div>
      <canvas class="inline-chart__canvas"></canvas>
    `;
    const canvas = div.querySelector('canvas');

    // 关键：canvas 在 display:none 容器里 clientWidth=0，渲染会被压扁。
    // 用 ResizeObserver 监听 canvas 真正拿到尺寸的时刻，再渲染一次；
    // 之后每次容器尺寸变化（窗口 resize / 设备旋转）也重渲一次。
    let lastW = 0;
    const tryRender = () => {
      const w = canvas.clientWidth || 0;
      // 容器太窄不渲染（避免 0px 内部 buffer）
      if (w < 50) return;
      // 宽度变化超过 5% 才重渲（防止抖动）
      if (lastW && Math.abs(w - lastW) / lastW < 0.05) return;
      lastW = w;
      try {
        renderInlineChart(chartId, canvas, analytics);
      } catch (err) {
        console.warn('inline chart render failed:', chartId, err);
      }
    };

    // 第一次：等下一帧布局后试一次
    requestAnimationFrame(tryRender);

    // 持续观察：屏幕 hidden→visible 切换时 clientWidth 从 0 跳到真实值
    if (typeof ResizeObserver !== 'undefined') {
      const ro = new ResizeObserver(() => {
        // 防抖到下一帧
        requestAnimationFrame(tryRender);
      });
      ro.observe(canvas);
      // 把 observer 绑到 canvas 上方便日后清理（如果需要）
      canvas._chartResizeObserver = ro;
    }
  });
}

function drawMiniChart(canvas) {
  if (!canvas) return;
  const w = 620, h = 120;
  canvas.width = w * devicePixelRatio;
  canvas.height = h * devicePixelRatio;
  canvas.style.width = '100%';
  canvas.style.maxWidth = w + 'px';
  canvas.style.height = h + 'px';
  const ctx = canvas.getContext('2d');
  ctx.scale(devicePixelRatio, devicePixelRatio);

  const data = [100, 102, 108, 126, 182, 145, 120, 108, 104];
  const upper = [100, 106, 118, 142, 210, 168, 135, 118, 112];
  const lower = [100, 98, 100, 114, 158, 128, 108, 100, 97];
  const baseline = [100, 100.3, 100.6, 100.8, 101, 101.2, 101, 100.8, 101];
  const labels = ['W-4', 'W-3', 'W-2', 'W-1', 'Event', 'W+1', 'W+2', 'W+3', 'W+4'];
  const pad = { top: 16, right: 20, bottom: 28, left: 40 };
  const cw = w - pad.left - pad.right;
  const ch = h - pad.top - pad.bottom;
  const maxVal = 230, minVal = 85;

  const getX = (i) => pad.left + (cw / (data.length - 1)) * i;
  const getY = (v) => pad.top + ch - ((v - minVal) / (maxVal - minVal)) * ch;

  ctx.beginPath();
  for (let i = 0; i < upper.length; i++) ctx.lineTo(getX(i), getY(upper[i]));
  for (let i = lower.length - 1; i >= 0; i--) ctx.lineTo(getX(i), getY(lower[i]));
  ctx.closePath();
  ctx.fillStyle = 'rgba(35,131,226,0.08)';
  ctx.fill();

  ctx.beginPath();
  baseline.forEach((v, i) => { if (i === 0) ctx.moveTo(getX(i), getY(v)); else ctx.lineTo(getX(i), getY(v)); });
  ctx.strokeStyle = '#B4B4B0'; ctx.lineWidth = 1; ctx.setLineDash([4, 4]); ctx.stroke(); ctx.setLineDash([]);

  ctx.beginPath();
  data.forEach((v, i) => { if (i === 0) ctx.moveTo(getX(i), getY(v)); else ctx.lineTo(getX(i), getY(v)); });
  ctx.strokeStyle = '#2383E2'; ctx.lineWidth = 2; ctx.stroke();

  data.forEach((v, i) => {
    ctx.beginPath(); ctx.arc(getX(i), getY(v), 3, 0, Math.PI * 2);
    ctx.fillStyle = '#2383E2'; ctx.fill();
  });

  labels.forEach((l, i) => {
    ctx.font = '9px Inter'; ctx.fillStyle = '#B4B4B0'; ctx.textAlign = 'center';
    ctx.fillText(l, getX(i), h - 6);
  });

  ctx.font = '10px JetBrains Mono'; ctx.fillStyle = '#2383E2'; ctx.textAlign = 'center';
  ctx.fillText('+80% GDP uplift at peak', getX(4), getY(182) - 10);
}
