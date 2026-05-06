// DirectorPanel — narrative side panel that consumes loka:run-event
// events and shows what each workflow node is producing in real time.
//
// Mounted into document.body once when the agents screen first sets up
// a live run. Subscribes to:
//   loka:run-started   — reset, show panel
//   loka:run-event     — append a structured row per backend event
//   loka:run-completed — collapse to compact mode after 5s
//   loka:run-failed    — mark error
//
// Layout:
//   ┌───────────────────────────────┐
//   │ Live Director · 00:42         │
//   ├───────────────────────────────┤
//   │ ▼ Stakeholder map · 5 roles   │
//   │   • Tourists                  │
//   │   • Local merchants           │
//   │   • City officials            │
//   │ ▼ Ontology · 8 types, 12 rel  │
//   │ ▼ Spawning agents · 24/60     │
//   │ ⌛ Round 3 / 15 · running     │
//   └───────────────────────────────┘

const NODE_LABELS = {
  stakeholder_expansion: '👥 Stakeholder map',
  ontology_generation:  '🧬 Ontology',
  graph_construction:   '🌐 Knowledge graph',
  entity_extraction:    '🔎 Entity extraction',
  profile_generation:   '🤖 Spawning agents',
  simulation_run:       '🎬 Simulation',
  chart_aggregation:    '📊 Chart aggregation',
  report_generation:    '📝 Final report',
};

function nodeLabel(nodeId, fallback) {
  return NODE_LABELS[nodeId] || fallback || (nodeId || 'step');
}

function fmtTime(sec) {
  const s = Math.floor(sec || 0);
  const mm = String(Math.floor(s / 60)).padStart(2, '0');
  const ss = String(s % 60).padStart(2, '0');
  return `${mm}:${ss}`;
}

export function ensureDirectorPanel() {
  let panel = document.getElementById('loka-director-panel');
  if (panel) return panel;

  panel = document.createElement('aside');
  panel.id = 'loka-director-panel';
  panel.style.cssText = `
    position: fixed; right: 16px; bottom: 16px;
    width: 340px; max-height: 64vh;
    background: rgba(10,16,28,0.92);
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    color: #e2e8f0;
    border: 1px solid rgba(96,165,250,0.25);
    border-radius: 14px;
    box-shadow: 0 18px 48px rgba(0,0,0,0.45);
    z-index: 940;
    display: none;
    flex-direction: column;
    font-family: var(--font-sans, -apple-system, sans-serif);
    overflow: hidden;
  `;
  panel.innerHTML = `
    <header style="padding:12px 14px;border-bottom:1px solid rgba(96,165,250,0.18);display:flex;align-items:center;justify-content:space-between;background:linear-gradient(90deg,rgba(37,99,235,0.18),transparent);">
      <div style="display:flex;align-items:center;gap:8px;">
        <span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:#60A5FA;box-shadow:0 0 12px #60A5FA;animation:lokaPulse 1.4s ease-in-out infinite;"></span>
        <span style="font-size:11px;font-weight:700;letter-spacing:0.1em;text-transform:uppercase;color:#93c5fd;">Live Director</span>
      </div>
      <span id="ldp-clock" style="font-family:var(--font-mono, ui-monospace, Menlo, monospace);font-size:11px;color:#94a3b8;">00:00</span>
    </header>
    <div id="ldp-stream" style="flex:1;overflow-y:auto;padding:8px 6px 12px 6px;font-size:12px;line-height:1.45;"></div>
    <footer id="ldp-foot" style="padding:8px 14px;border-top:1px solid rgba(96,165,250,0.12);font-size:10px;color:#64748b;font-family:var(--font-mono, monospace);min-height:18px;">awaiting events…</footer>
    <style>
      @keyframes lokaPulse {
        0%,100% { opacity: 1; transform: scale(1); }
        50%     { opacity: 0.4; transform: scale(0.6); }
      }
      #loka-director-panel .ldp-section {
        margin: 4px 8px 8px 8px;
        border-radius: 10px;
        background: rgba(255,255,255,0.025);
        border: 1px solid rgba(255,255,255,0.06);
        overflow: hidden;
      }
      #loka-director-panel .ldp-section header {
        padding: 8px 10px;
        font-size: 11px;
        color: #cbd5e1;
        display: flex;
        align-items: center;
        justify-content: space-between;
        cursor: pointer;
        position: relative;
      }
      #loka-director-panel .ldp-section .ldp-progress {
        position: absolute; left: 0; bottom: 0; height: 2px;
        background: linear-gradient(90deg, transparent, #60A5FA, #93c5fd);
        width: 0%;
        transition: width 400ms ease;
        opacity: 0;
      }
      #loka-director-panel .ldp-section.ldp-current .ldp-progress { opacity: 1; }
      #loka-director-panel .ldp-section.ldp-current .ldp-progress.ldp-indet {
        width: 30% !important;
        background: linear-gradient(90deg, transparent, #60A5FA, transparent);
        animation: ldpIndet 1.4s ease-in-out infinite;
      }
      @keyframes ldpIndet {
        0%   { left: -30%; }
        100% { left: 100%; }
      }
      #loka-director-panel .ldp-section.ldp-done .ldp-progress {
        opacity: 0.45;
        background: #34D399;
        width: 100% !important;
        animation: none !important;
      }
      #loka-director-panel .ldp-section header .ldp-meta {
        font-family: var(--font-mono, monospace);
        font-size: 10px;
        color: #64748b;
      }
      #loka-director-panel .ldp-section ul {
        list-style: none; padding: 0 12px 8px 28px; margin: 0;
        max-height: 140px; overflow-y: auto;
      }
      #loka-director-panel .ldp-section ul li {
        padding: 2px 0; color: #94a3b8; font-size: 11px;
        opacity: 0; transform: translateX(-4px);
        animation: ldpFade .35s ease forwards;
      }
      #loka-director-panel .ldp-section.ldp-current header { color: #93c5fd; }
      #loka-director-panel .ldp-section.ldp-done header { color: #86efac; }
      #loka-director-panel .ldp-section.ldp-failed header { color: #fca5a5; }
      @keyframes ldpFade {
        to { opacity: 1; transform: translateX(0); }
      }
    </style>
  `;
  document.body.appendChild(panel);
  _wirePanel(panel);
  return panel;
}

// Internal state ───────────────────────────────────────────────────────
const _state = {
  startMs: 0,
  clockTimer: null,
  sections: new Map(),  // node_id -> { el, ulEl, headerEl, items: [], counts: {} }
  failed: false,
};

function _wirePanel(panel) {
  const stream = panel.querySelector('#ldp-stream');
  const foot = panel.querySelector('#ldp-foot');
  const clockEl = panel.querySelector('#ldp-clock');

  function startClock() {
    if (_state.clockTimer) clearInterval(_state.clockTimer);
    _state.clockTimer = setInterval(() => {
      clockEl.textContent = fmtTime((Date.now() - _state.startMs) / 1000);
    }, 500);
  }
  function stopClock() {
    if (_state.clockTimer) clearInterval(_state.clockTimer);
    _state.clockTimer = null;
  }

  function ensureSection(nodeId, label) {
    if (_state.sections.has(nodeId)) return _state.sections.get(nodeId);
    const wrap = document.createElement('div');
    wrap.className = 'ldp-section ldp-current';
    wrap.dataset.nodeId = nodeId;
    wrap.innerHTML = `
      <header>
        <span class="ldp-title">${label}</span>
        <span class="ldp-meta">…</span>
        <div class="ldp-progress ldp-indet"></div>
      </header>
      <ul></ul>
    `;
    const headerEl = wrap.querySelector('header');
    const ulEl = wrap.querySelector('ul');
    const barEl = wrap.querySelector('.ldp-progress');
    headerEl.addEventListener('click', () => {
      ulEl.style.display = (ulEl.style.display === 'none') ? '' : 'none';
    });
    stream.appendChild(wrap);
    stream.scrollTop = stream.scrollHeight;
    const sec = { el: wrap, headerEl, ulEl, barEl, items: [], counts: {} };
    _state.sections.set(nodeId, sec);
    return sec;
  }

  function setProgress(sec, pct) {
    if (!sec || !sec.barEl) return;
    if (pct == null) {
      sec.barEl.classList.add('ldp-indet');
      return;
    }
    sec.barEl.classList.remove('ldp-indet');
    sec.barEl.style.width = `${Math.max(0, Math.min(100, pct))}%`;
  }

  function appendItem(sec, text) {
    const li = document.createElement('li');
    li.textContent = text;
    sec.ulEl.appendChild(li);
    sec.items.push(text);
    if (sec.ulEl.children.length > 30) {
      // Cap visible items per section to keep panel light
      sec.ulEl.removeChild(sec.ulEl.firstChild);
    }
    sec.ulEl.scrollTop = sec.ulEl.scrollHeight;
  }

  function setMeta(sec, text) {
    const m = sec.headerEl.querySelector('.ldp-meta');
    if (m) m.textContent = text;
  }

  function markDone(nodeId) {
    const sec = _state.sections.get(nodeId);
    if (!sec) return;
    sec.el.classList.remove('ldp-current');
    sec.el.classList.add('ldp-done');
    setMeta(sec, '✓');
  }
  function markFailed(nodeId, err) {
    const sec = _state.sections.get(nodeId);
    if (!sec) return;
    sec.el.classList.remove('ldp-current');
    sec.el.classList.add('ldp-failed');
    setMeta(sec, `✗ ${err || 'failed'}`);
  }

  // External handlers ────────────────────────────────────────────────
  window.addEventListener('loka:run-started', (e) => {
    _state.startMs = Date.now();
    _state.failed = false;
    _state.sections.clear();
    stream.innerHTML = '';
    foot.textContent = `Run ${(e.detail || {}).runId || ''} starting…`;
    foot.style.color = '';
    panel.style.display = 'flex';
    startClock();
  });

  window.addEventListener('loka:run-event', (e) => {
    const evt = (e.detail || {}).event;
    if (!evt) return;
    const nid = evt.node_id || '_meta';
    const data = evt.data || {};

    switch (evt.type) {
      case 'node_started': {
        const sec = ensureSection(nid, nodeLabel(nid, data.name));
        setMeta(sec, '⏳');
        setProgress(sec, null);  // indeterminate while running
        foot.textContent = `▶ ${nodeLabel(nid, data.name)}`;
        break;
      }
      case 'node_completed': {
        const sec = _state.sections.get(nid);
        if (sec) setProgress(sec, 100);
        markDone(nid);
        break;
      }
      case 'node_failed': {
        markFailed(nid, data.error);
        _state.failed = true;
        foot.style.color = '#fca5a5';
        foot.textContent = `✗ ${nodeLabel(nid, data.name)} — ${data.error || 'failed'}`;
        break;
      }
      case 'stakeholder_added': {
        const sec = ensureSection(nid, nodeLabel(nid, 'Stakeholder map'));
        sec.counts.roles = (sec.counts.roles || 0) + 1;
        setMeta(sec, `${sec.counts.roles} roles`);
        appendItem(sec, `• ${data.name || 'Unnamed role'}`);
        break;
      }
      case 'ontology_entity_type': {
        const sec = ensureSection(nid, nodeLabel(nid, 'Ontology'));
        sec.counts.types = (sec.counts.types || 0) + 1;
        const rels = sec.counts.relations || 0;
        setMeta(sec, `${sec.counts.types} types · ${rels} rels`);
        appendItem(sec, `▸ ${data.name}`);
        break;
      }
      case 'ontology_relation_type': {
        const sec = ensureSection(nid, nodeLabel(nid, 'Ontology'));
        sec.counts.relations = (sec.counts.relations || 0) + 1;
        const types = sec.counts.types || 0;
        setMeta(sec, `${types} types · ${sec.counts.relations} rels`);
        if (data.from && data.to) {
          appendItem(sec, `${data.from} —[${data.label}]→ ${data.to}`);
        }
        break;
      }
      case 'agent_spawned': {
        const sec = ensureSection(nid, nodeLabel(nid, 'Spawning agents'));
        sec.counts.agents = (sec.counts.agents || 0) + 1;
        setMeta(sec, `${sec.counts.agents} agents`);
        // Only show first 20 to keep panel snappy
        if (sec.counts.agents <= 20) {
          appendItem(sec, `+ ${data.name} (${data.type || 'Agent'})`);
        } else if (sec.counts.agents === 21) {
          appendItem(sec, `… more spawning silently`);
        }
        break;
      }
      case 'round_progress': {
        const sec = ensureSection(nid, nodeLabel(nid, 'Simulation'));
        const r = data.round || 0;
        const t = data.total || '?';
        setMeta(sec, `round ${r}/${t}`);
        if (r > 0 && r % 5 === 0) appendItem(sec, `· round ${r} complete`);
        foot.textContent = `🎬 simulation round ${r}/${t}`;
        break;
      }
      case 'log': {
        if (data.message) {
          const sec = ensureSection(nid, nodeLabel(nid));
          appendItem(sec, data.message.slice(0, 120));
        }
        break;
      }
      default:
        break;
    }
  });

  // Pipe the executor's per-node progress (0..100) into the section's
  // determinate progress bar. The status update fires every ~2s from
  // pollRun, plus the round_progress timeline events for finer ticks
  // during simulation_run.
  window.addEventListener('loka:run-progress', (e) => {
    const status = (e.detail || {}).status;
    if (!status || !status.current_node_id) return;
    const sec = _state.sections.get(status.current_node_id);
    if (sec) {
      const pct = status.current_node_pct;
      if (typeof pct === 'number' && pct > 0) setProgress(sec, pct);
    }
  });

  window.addEventListener('loka:run-completed', () => {
    stopClock();
    foot.style.color = '#86efac';
    foot.textContent = '✓ Run complete — opening report';
    // Mark any still-current section as done
    for (const [nid, sec] of _state.sections) {
      if (sec.el.classList.contains('ldp-current')) {
        setProgress(sec, 100);
        markDone(nid);
      }
    }
    setTimeout(() => { panel.style.display = 'none'; }, 6000);
  });

  window.addEventListener('loka:run-failed', (e) => {
    stopClock();
    _state.failed = true;
    foot.style.color = '#fca5a5';
    foot.textContent = `✗ ${(e.detail || {}).error || 'Run failed'}`;
  });
}
