// Plan Screen — Step 2 of 2.
//
// Route: landing → input (scenario text) → plan → agents/report.
//
// Two-column layout:
//   LEFT  — generated workflow DAG (one row per node). Decision nodes
//           get a "You decide" toggle in user mode, a "community vote"
//           badge in community mode, nothing in sandbox.
//   RIGHT — participation mode picker (component)
//
// Plan generation calls our real backend (/api/workflow/plan, Manager
// Agent on qwen-plus). Refine via prompt is kept as a compact input
// beneath the plan steps so M1 functionality isn't lost.
//
// Run starts the executor (/api/workflow/run) with
// decision_owner_overrides derived from the user's "You decide" toggles
// in user mode; empty in other modes.
//
// While a run is in flight, per-node status lights update from polled
// /run/<id>/status. When status hits "awaiting_decision", a modal
// decision-card opens. When status hits "awaiting_community", a banner
// shows the Moltbook post URL + live tally.

import {
  planWorkflow,
  refineWorkflow,
  runWorkflow,
  pollRun,
  resolveDecision,
} from '../lib/workflow_client.js';
import { createParticipationMode } from '../components/participation-mode.js';
import { createDecisionCard } from '../components/decision-card.js';
import {
  PARTICIPATION_MODES,
  buildDecisionCardData,
} from '../data/participation_meta.js';
import {
  getConfig,
  setSelectedNodeIds,
  setCurrentDag,
  getCurrentDag,
  buildOverridesForDag,
} from '../lib/participation_state.js';

// Node-type labels for the plan step badge.
const NODE_TYPE_LABEL = {
  'tool':         'Tool',
  'single-agent': 'Agent',
  'multi-agent':  'Multi-agent',
};

export function createPlan({ onBack } = {}) {
  const el = document.createElement('div');
  el.className = 'screen plan-screen';
  el.id = 'screen-plan';

  el.innerHTML = `
    <div class="plan-screen__container">
      <div class="plan-screen__main anim-fade-up">
        <div class="input-section-label" style="margin-top:0;">Step 2 of 2</div>
        <div class="plan-screen__heading-row">
          <h2 class="plan-screen__heading" id="plan-title">Generating plan…</h2>
          <button type="button" class="plan-screen__back-btn" id="btn-edit-question">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m12 19-7-7 7-7"/><path d="M19 12H5"/></svg>
            Edit question
          </button>
        </div>

        <!-- Generating animation -->
        <div class="plan-gen plan-gen--idle" id="plan-gen">
          <div class="plan-gen__head">
            <div class="plan-gen__pulse"></div>
            <div class="plan-gen__text">
              <span id="plan-gen-label">Waiting for scenario</span><span class="plan-gen__dots"><span>.</span><span>.</span><span>.</span></span>
            </div>
            <div class="plan-gen__progress">
              <div class="plan-gen__progress-bar" id="plan-gen-bar"></div>
            </div>
          </div>
        </div>

        <!-- Two-column layout -->
        <div class="plan-layout" id="plan-layout">
          <div class="plan-layout__left">
            <div class="plan-layout__section-head">
              <span class="input-section-label plan-screen__section-label plan-layout__label">Plan</span>
              <span class="mono" id="plan-meta-summary" style="font-size:11px;color:var(--text-secondary);"></span>
            </div>
            <ol class="plan-steps" id="plan-steps"></ol>

            <!-- Refine via prompt (M1 feature, compacted) -->
            <div class="plan-refine" id="plan-refine" hidden>
              <textarea id="plan-refine-input" placeholder="Refine with a prompt — e.g. 'skip ontology, go straight to simulation'" style="
                width:100%;min-height:54px;padding:8px 10px;font-size:12px;
                border:1px solid var(--border);border-radius:6px;background:var(--bg-primary);
                font-family:inherit;resize:vertical;
              "></textarea>
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:6px;">
                <div id="plan-refine-msg" style="font-size:11px;color:var(--text-secondary);"></div>
                <button type="button" class="btn btn--ghost btn--sm" id="btn-refine-plan">Apply refinement</button>
              </div>
            </div>
          </div>

          <div class="plan-layout__right">
            <div class="input-section-label plan-screen__section-label plan-layout__label">Participation</div>
            <div id="participation-mount"></div>
          </div>
        </div>

        <!-- Run controls row -->
        <div class="plan-run" id="plan-run" hidden>
          <div class="input-section-label plan-screen__section-label">Start</div>
          <div class="plan-screen__actions">
            <button class="btn btn--primary input-run-btn" id="btn-run-simulation">
              Start Run
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14"/><path d="m12 5 7 7-7 7"/></svg>
            </button>
            <div class="input-screen__actions-hint" id="plan-run-hint">Sandbox mode runs end-to-end without pausing.</div>
          </div>

          <!-- Run progress -->
          <div class="pipeline-progress" id="pipeline-progress" style="display:none;margin-top:24px;padding:20px;border:1px solid var(--border);border-radius:10px;background:var(--bg-subtle);">
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;">
              <div style="font-weight:600;font-size:14px;">Running workflow</div>
              <div class="mono" id="progress-pct" style="font-size:13px;color:var(--blue);">0%</div>
            </div>
            <div style="height:6px;background:var(--border);border-radius:4px;overflow:hidden;margin-bottom:14px;">
              <div id="progress-bar" style="height:100%;width:0%;background:var(--blue);transition:width 400ms ease;"></div>
            </div>
            <div id="progress-message" style="font-size:12px;color:var(--text-secondary);font-family:var(--font-mono);">Starting…</div>
            <div id="progress-error" style="display:none;margin-top:12px;padding:10px;background:#fee;border:1px solid #fcc;border-radius:6px;font-size:12px;color:#900;"></div>
          </div>

          <!-- Community banner (Moltbook voting in progress) -->
          <div id="community-banner" style="display:none;margin-top:16px;padding:14px 16px;border:1px solid var(--orange);border-radius:10px;background:var(--orange-dim);">
            <div style="display:flex;align-items:flex-start;gap:12px;">
              <div style="flex-shrink:0;width:28px;height:28px;border-radius:50%;background:var(--orange);color:white;display:flex;align-items:center;justify-content:center;font-size:14px;">🦞</div>
              <div style="flex:1;min-width:0;">
                <div style="font-weight:600;font-size:13px;color:var(--orange);margin-bottom:4px;">
                  Community voting on <code id="community-node" style="font-size:11px;"></code>
                </div>
                <div id="community-message" style="font-size:11.5px;color:var(--text-secondary);line-height:1.5;margin-bottom:8px;">—</div>
                <div id="community-tally" style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px;"></div>
                <a id="community-link" href="#" target="_blank" rel="noopener" style="font-size:11px;color:var(--orange);text-decoration:underline;">Open Moltbook post →</a>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Decision-card overlay (opens on awaiting_decision) -->
      <div class="decision-preview" id="decision-overlay" hidden>
        <div class="decision-preview__backdrop" data-action="close"></div>
        <div class="decision-preview__panel" style="max-width:720px;width:100%;max-height:85vh;overflow-y:auto;background:var(--bg);border:1px solid var(--border);border-radius:14px;padding:0;position:relative;">
          <button type="button" class="decision-preview__close" data-action="close" aria-label="Close" style="position:absolute;top:12px;right:12px;background:none;border:none;font-size:22px;cursor:pointer;color:var(--text-secondary);z-index:1;">×</button>
          <div id="decision-slot"></div>
        </div>
      </div>
    </div>
  `;

  // ---------- State ----------
  let currentScenario = '';
  let currentDag = null;
  let currentRunId = null;
  let isRunning = false;

  // ---------- DOM refs ----------
  const titleEl           = el.querySelector('#plan-title');
  const genEl             = el.querySelector('#plan-gen');
  const genLabel          = el.querySelector('#plan-gen-label');
  const genBar            = el.querySelector('#plan-gen-bar');
  const stepsEl           = el.querySelector('#plan-steps');
  const metaSummaryEl     = el.querySelector('#plan-meta-summary');
  const participationMount = el.querySelector('#participation-mount');
  const refineWrap        = el.querySelector('#plan-refine');
  const refineInput       = el.querySelector('#plan-refine-input');
  const refineBtn         = el.querySelector('#btn-refine-plan');
  const refineMsg         = el.querySelector('#plan-refine-msg');
  const runBlock          = el.querySelector('#plan-run');
  const runBtn            = el.querySelector('#btn-run-simulation');
  const runHint           = el.querySelector('#plan-run-hint');
  const progressEl        = el.querySelector('#pipeline-progress');
  const progressBar       = el.querySelector('#progress-bar');
  const progressPct       = el.querySelector('#progress-pct');
  const progressMsg       = el.querySelector('#progress-message');
  const progressErr       = el.querySelector('#progress-error');
  const communityBanner   = el.querySelector('#community-banner');
  const communityNode     = el.querySelector('#community-node');
  const communityMessage  = el.querySelector('#community-message');
  const communityTally    = el.querySelector('#community-tally');
  const communityLink     = el.querySelector('#community-link');
  const decisionOverlay   = el.querySelector('#decision-overlay');
  const decisionSlot      = el.querySelector('#decision-slot');
  const backBtn           = el.querySelector('#btn-edit-question');

  // ---------- Participation mode component ----------
  const participationEl = createParticipationMode({
    onChange: (cfg) => {
      renderPlan();  // re-render so badges/toggles reflect new mode
      updateRunHint(cfg);
    },
  });
  participationMount.appendChild(participationEl);

  // ---------- Back ----------
  backBtn.addEventListener('click', () => { onBack?.(); });

  // ---------- Plan generation / refinement ----------
  async function generatePlan(scenario) {
    currentScenario = scenario;
    titleEl.textContent = 'Generating plan…';
    genEl.classList.remove('plan-gen--idle');
    genLabel.textContent = 'Manager Agent planning';
    genBar.style.width = '30%';
    refineWrap.hidden = true;
    runBlock.hidden = true;
    stepsEl.innerHTML = '<li class="plan-step-skeleton" style="padding:20px;color:var(--text-muted);">Calling Manager Agent…</li>';

    try {
      const cfg = getConfig();
      const dag = await planWorkflow({
        question: scenario,
        mode: cfg.mode,
        agentCount: 2000,
        maxRounds: 40,
      });
      currentDag = dag;
      setCurrentDag(dag);
      genBar.style.width = '100%';
      setTimeout(() => { genEl.classList.add('plan-gen--done'); }, 300);

      titleEl.textContent = scenario.length > 80 ? scenario.slice(0, 80) + '…' : scenario;
      renderPlan();
      refineWrap.hidden = false;
      runBlock.hidden = false;
      updateRunHint(cfg);
    } catch (err) {
      titleEl.textContent = 'Planning failed';
      genLabel.textContent = `Error: ${err.message}`;
      genBar.style.width = '100%';
      stepsEl.innerHTML = '';
    }
  }

  refineBtn.addEventListener('click', async () => {
    const instruction = refineInput.value.trim();
    if (!instruction || !currentDag || isRunning) return;
    refineBtn.disabled = true;
    refineMsg.textContent = 'Applying…';
    try {
      const { dag, diff } = await refineWorkflow({
        workflowId: currentDag.workflow_id,
        instruction,
      });
      currentDag = dag;
      setCurrentDag(dag);
      renderPlan();
      refineInput.value = '';
      refineMsg.textContent = diff?.length
        ? `Changes: ${diff.join(', ')}`
        : 'Manager left the DAG unchanged.';
    } catch (err) {
      refineMsg.textContent = `Refine failed: ${err.message}`;
    }
    refineBtn.disabled = false;
  });

  // ---------- Rendering ----------
  function renderPlan() {
    if (!currentDag) return;
    const cfg = getConfig();
    const isUser = cfg.mode === PARTICIPATION_MODES.USER;
    const isCommunity = cfg.mode === PARTICIPATION_MODES.COMMUNITY;
    const selected = new Set(cfg.selectedNodeIds);

    stepsEl.className = 'plan-steps plan-steps--' + cfg.mode;
    stepsEl.innerHTML = '';

    const decisionCount = currentDag.nodes.filter(n => n.decision_point).length;
    metaSummaryEl.textContent = `${currentDag.nodes.length} nodes · ${currentDag.total_est_minutes || '?'}m est · ${decisionCount} decision ${decisionCount === 1 ? 'point' : 'points'}`;

    currentDag.nodes.forEach((node, i) => {
      const hasDecision = !!node.decision_point;
      // "user-owns" for this node = explicit in overrides OR default from DAG
      const defaultOwn = hasDecision && (node.decision_point.user_owns !== false);
      const isOwned = isUser && hasDecision && (selected.has(node.id) || (selected.size === 0 && defaultOwn));

      const li = document.createElement('li');
      li.className = 'plan-step'
        + (isUser && hasDecision ? ' plan-step--selectable' : '')
        + (isOwned ? ' plan-step--active' : '')
        + (isCommunity && hasDecision ? ' plan-step--community' : '');
      li.style.animationDelay = `${i * 40}ms`;

      const nodeTypeLabel = NODE_TYPE_LABEL[node.type] || 'Tool';
      const toolChip = node.tool
        ? `<span class="plan-step__tool-name">${node.tool}</span>`
        : '';

      // Right control: toggle in user mode (decision nodes only), badge otherwise
      let control = '';
      if (isUser && hasDecision) {
        control = `
          <label class="plan-step__switch" data-node-id="${node.id}">
            <input type="checkbox" class="plan-step__switch-input" ${isOwned ? 'checked' : ''} />
            <span class="plan-step__switch-track"><span class="plan-step__switch-knob"></span></span>
            <span class="plan-step__switch-label">${isOwned ? 'You decide' : 'Agent auto'}</span>
          </label>
        `;
      } else if (isCommunity && hasDecision) {
        control = '<span class="plan-step__badge plan-step__badge--community">community vote</span>';
      } else {
        control = `<span class="plan-step__time mono">~${node.est_minutes || '?'}m</span>`;
      }

      const ioRow = (node.inputs?.length || node.produces?.length) ? `
        <div class="plan-step__io-row">
          ${(node.inputs || []).map(x => `<span class="plan-step__io plan-step__io--in">in: <span class="mono">${x}</span></span>`).join('')}
          ${node.produces?.length ? `<span class="plan-step__arrow">→</span><span class="plan-step__io plan-step__io--out mono">${node.produces.join(', ')}</span>` : ''}
        </div>
      ` : '';

      li.innerHTML = `
        <div class="plan-step__lead"><div class="plan-step__num${isOwned ? ' plan-step__num--interactive' : ''}">${i + 1}</div></div>
        <div class="plan-step__body">
          <div class="plan-step__title-row">
            <div class="plan-step__title">${node.name}</div>
          </div>
          <div class="plan-step__tool">
            <span class="plan-step__tool-label">${nodeTypeLabel}</span>
            ${toolChip}
          </div>
          <div class="plan-step__desc">${node.description || ''}</div>
          ${ioRow}
        </div>
        ${control}
      `;
      stepsEl.appendChild(li);

      // Bind toggle handler (user mode, decision nodes only)
      if (isUser && hasDecision) {
        const input = li.querySelector('.plan-step__switch-input');
        input.addEventListener('change', () => {
          const set = new Set(getConfig().selectedNodeIds);
          // If user interacts, we switch from "default-driven" to "explicit list"
          if (set.size === 0) {
            // Seed from current defaults
            currentDag.nodes.forEach(n => {
              if (n.decision_point && n.decision_point.user_owns !== false) set.add(n.id);
            });
          }
          if (input.checked) set.add(node.id);
          else set.delete(node.id);
          setSelectedNodeIds([...set]);
          renderPlan();
        });
      }
    });
  }

  function updateRunHint(cfg) {
    const m = cfg.mode;
    if (m === PARTICIPATION_MODES.SANDBOX)
      runHint.textContent = 'Sandbox — agents decide everything, no pauses.';
    else if (m === PARTICIPATION_MODES.COMMUNITY)
      runHint.textContent = 'Community — decisions go to Moltbook (loka-decisions); agents fall back on timeout.';
    else
      runHint.textContent = 'User — pauses at your selected checkpoints. Toggle "You decide" above.';
  }

  // ---------- Run ----------
  runBtn.addEventListener('click', async () => {
    if (!currentDag || isRunning) return;
    isRunning = true;
    runBtn.disabled = true;
    runBtn.textContent = 'Running…';
    progressEl.style.display = 'block';
    progressErr.style.display = 'none';
    progressBar.style.width = '0%';
    progressPct.textContent = '0%';
    progressMsg.textContent = 'Starting…';

    const cfg = getConfig();
    const overrides = buildOverridesForDag(currentDag, cfg);

    try {
      const { run_id } = await runWorkflow(currentDag.workflow_id, {
        decisionOwnerOverrides: overrides,
      });
      currentRunId = run_id;
      const final = await pollRun(run_id, applyRunStatus, { intervalMs: 2000 });
      if (final.project_id) {
        progressMsg.textContent = '✓ Complete — opening report…';
        window.dispatchEvent(new CustomEvent('loka:navigate-to-report', {
          detail: { projectId: final.project_id },
        }));
      } else {
        progressMsg.textContent = '✓ Complete';
      }
      runBtn.textContent = 'Run again';
      runBtn.disabled = false;
      isRunning = false;
    } catch (err) {
      progressErr.style.display = 'block';
      progressErr.textContent = `Run failed: ${err.message}`;
      runBtn.textContent = 'Retry';
      runBtn.disabled = false;
      isRunning = false;
    }
  });

  // ---------- Status application during a run ----------
  function applyRunStatus(status) {
    progressBar.style.width = `${status.progress || 0}%`;
    progressPct.textContent = `${status.progress || 0}%`;
    progressMsg.textContent = status.message || '';

    // Highlight currently-executing node
    if (status.current_node_id) {
      stepsEl.querySelectorAll('.plan-step').forEach(li => {
        const name = li.querySelector('.plan-step__title');
        // We don't tag nodes with data-id in the render, so match by index.
      });
    }

    // Decision overlay
    if (status.status === 'awaiting_decision' && status.pending_decision) {
      openDecisionCard(status.pending_decision, status.pending_community);
    } else if (!decisionOverlay.hidden) {
      decisionOverlay.hidden = true;
    }

    // Community banner
    if (status.status === 'awaiting_community' && status.pending_community) {
      showCommunityBanner(status.pending_community);
    } else if (communityBanner.style.display !== 'none') {
      communityBanner.style.display = 'none';
    }
  }

  function openDecisionCard(pending, pendingCommunity) {
    if (!currentDag) return;
    // Find the node in our DAG to enrich metadata
    const idx = currentDag.nodes.findIndex(n => n.id === pending.node_id);
    const node = idx >= 0 ? currentDag.nodes[idx] : null;

    const dp = buildDecisionCardData({
      pendingDecision: pending,
      pendingCommunity,
      nodeMeta: {
        stage: idx + 1,
        stageName: node?.tool || node?.type || 'checkpoint',
        description: node?.description || '',
      },
    });

    const cfg = getConfig();
    const card = createDecisionCard(dp, {
      mode: 'user',
      communityAsReference: !!cfg.communityAsReference,
      onResolve: async ({ optionId }) => {
        decisionOverlay.hidden = true;
        try {
          await resolveDecision(currentRunId, pending.node_id, optionId);
        } catch (err) {
          progressErr.style.display = 'block';
          progressErr.textContent = `Submit failed: ${err.message}`;
        }
      },
      onSkip: async ({ optionId }) => {
        decisionOverlay.hidden = true;
        try {
          await resolveDecision(currentRunId, pending.node_id, optionId);
        } catch (err) {
          progressErr.style.display = 'block';
          progressErr.textContent = `Submit failed: ${err.message}`;
        }
      },
    });

    decisionSlot.innerHTML = '';
    decisionSlot.appendChild(card);
    decisionOverlay.hidden = false;
  }

  function showCommunityBanner(pending) {
    communityBanner.style.display = 'block';
    communityNode.textContent = pending.node_id || '—';
    communityMessage.textContent = pending.message || '—';
    communityLink.href = pending.post_url || '#';
    communityLink.style.display = pending.post_url ? 'inline' : 'none';
    const votes = pending.votes || [];
    communityTally.innerHTML = votes.length
      ? votes.map(v => `
          <span style="padding:3px 8px;border:1px solid var(--orange);border-radius:10px;background:var(--bg);font-size:10.5px;font-family:var(--font-mono);color:var(--orange);">
            ${v.option_id}: ${(v.upvotes || 0) - (v.downvotes || 0)}
          </span>
        `).join('')
      : `<span style="font-size:10.5px;color:var(--text-muted);">Waiting for votes…</span>`;
  }

  // Close decision overlay on backdrop/× click (but only before submit)
  decisionOverlay.addEventListener('click', (e) => {
    if (e.target.dataset?.action === 'close') {
      decisionOverlay.hidden = true;
    }
  });

  // ---------- Public API for main.js ----------
  el._setScenario = (scenario) => {
    if (!scenario) return;
    if (scenario === currentScenario && currentDag) return;  // already planned
    // Try restoring from localStorage first
    const cached = getCurrentDag();
    if (cached && cached.question === scenario) {
      currentDag = cached;
      titleEl.textContent = scenario.length > 80 ? scenario.slice(0, 80) + '…' : scenario;
      genEl.classList.add('plan-gen--done');
      renderPlan();
      refineWrap.hidden = false;
      runBlock.hidden = false;
      updateRunHint(getConfig());
      return;
    }
    generatePlan(scenario);
  };

  return el;
}
