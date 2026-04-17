// Workflow Preview (M1+M2) — shows the Manager Agent's planned DAG and
// lets the user refine it via a prompt-based chat panel. M2 adds the
// "Start Run" button that kicks off execution and polls per-node status.
//
// Layout:
//   [ DAG node list with live status lights (left, main) ]  [ Refine chat panel (right) ]
//
// The hosting main.js calls `_setDag(dag)` whenever a new DAG arrives —
// either from the initial plan or after a refine call.

import { refineWorkflow, runWorkflow, pollRun } from '../lib/workflow_client.js';

const NODE_TYPE_BADGE = {
  'tool':         { label: 'Tool',        color: 'blue' },
  'single-agent': { label: 'Agent',       color: 'green' },
  'multi-agent':  { label: 'Multi-agent', color: 'purple' },
};

function renderDecisionBadge(decision) {
  if (!decision) return '';
  return `
    <span class="badge badge--orange" style="margin-left:8px;">
      Decision · ${decision.max_options}max · ${Math.round(decision.timeout_sec/60)}m
    </span>
  `;
}

// Node run-state values: 'pending' | 'running' | 'done' | 'failed'
function renderNode(node, index, runState = {}) {
  const type = NODE_TYPE_BADGE[node.type] || NODE_TYPE_BADGE['tool'];
  const toolTag = node.tool
    ? `<code style="font-size:11px;background:var(--bg-subtle);padding:2px 6px;border-radius:4px;">${node.tool}</code>`
    : '';

  const state = runState.state || 'pending';
  const pct   = typeof runState.pct === 'number' ? runState.pct : 0;
  const msg   = runState.msg || '';

  const stateColor = {
    pending: { bg: 'var(--blue-dim)', fg: 'var(--blue)', ring: 'var(--border)' },
    running: { bg: 'var(--orange-dim)', fg: 'var(--orange)', ring: 'var(--orange)' },
    done:    { bg: 'var(--green-dim)', fg: 'var(--green)', ring: 'var(--green)' },
    failed:  { bg: '#fee', fg: '#c00', ring: '#c00' },
  }[state];
  const stateIcon = { pending: String(index + 1), running: '●', done: '✓', failed: '✗' }[state];

  return `
    <div class="wf-node" data-node-id="${node.id}" style="
      display:flex;gap:14px;padding:14px 16px;
      border:1px solid ${stateColor.ring};border-radius:10px;
      background:var(--bg-subtle);margin-bottom:10px;align-items:flex-start;
      transition:border-color 200ms;
    ">
      <div style="flex-shrink:0;width:28px;height:28px;border-radius:50%;background:${stateColor.bg};color:${stateColor.fg};display:flex;align-items:center;justify-content:center;font-family:var(--font-mono);font-weight:700;font-size:12px;">
        ${stateIcon}
      </div>
      <div style="flex:1;min-width:0;">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span style="font-weight:600;font-size:14px;">${node.name}</span>
          <span class="badge badge--${type.color}">${type.label}</span>
          ${toolTag}
          ${renderDecisionBadge(node.decision_point)}
        </div>
        <div style="font-size:12px;color:var(--text-secondary);margin-top:6px;line-height:1.5;">${node.description}</div>
        ${node.inputs?.length || node.produces?.length ? `
          <div style="display:flex;gap:12px;margin-top:8px;font-size:11px;color:var(--text-muted);font-family:var(--font-mono);">
            ${node.inputs?.length ? `<span>in: ${node.inputs.join(', ')}</span>` : ''}
            ${node.produces?.length ? `<span>→ ${node.produces.join(', ')}</span>` : ''}
          </div>
        ` : ''}
        ${state === 'running' ? `
          <div style="margin-top:10px;">
            <div style="height:4px;background:var(--border);border-radius:3px;overflow:hidden;">
              <div style="height:100%;width:${pct}%;background:${stateColor.fg};transition:width 300ms ease;"></div>
            </div>
            ${msg ? `<div style="margin-top:6px;font-size:11px;color:var(--text-secondary);font-family:var(--font-mono);">${msg}</div>` : ''}
          </div>
        ` : ''}
      </div>
      <div style="flex-shrink:0;text-align:right;font-size:11px;color:var(--text-muted);font-family:var(--font-mono);">
        ~${node.est_minutes}m
      </div>
    </div>
  `;
}

export function createWorkflowPreview() {
  const el = document.createElement('div');
  el.className = 'screen';
  el.id = 'screen-workflow-preview';
  el.style.padding = '32px 24px';

  el.innerHTML = `
    <div style="max-width:1280px;margin:0 auto;">
      <div style="display:flex;align-items:baseline;justify-content:space-between;gap:20px;margin-bottom:24px;">
        <div>
          <div style="font-size:11px;text-transform:uppercase;letter-spacing:0.1em;color:var(--text-secondary);margin-bottom:4px;">
            Workflow plan
          </div>
          <h2 style="font-size:26px;font-weight:700;margin:0;" id="wf-preview-title">—</h2>
          <div style="margin-top:6px;font-size:13px;color:var(--text-secondary);" id="wf-preview-meta">—</div>
        </div>
        <div style="display:flex;gap:8px;align-items:center;">
          <button class="btn btn--ghost btn--sm" id="wf-preview-back">← Edit question</button>
          <button class="btn btn--primary btn--lg" id="wf-preview-run">
            Start Run →
          </button>
        </div>
      </div>

      <!-- OVERALL PROGRESS BAR (hidden until run starts) -->
      <div id="wf-preview-progress" style="display:none;margin-bottom:20px;padding:14px 16px;border:1px solid var(--border);border-radius:10px;background:var(--bg-subtle);">
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px;">
          <div style="font-size:12px;text-transform:uppercase;letter-spacing:0.08em;color:var(--text-secondary);">Run progress</div>
          <div class="mono" id="wf-progress-pct" style="font-size:13px;color:var(--accent);">0%</div>
        </div>
        <div style="height:6px;background:var(--border);border-radius:4px;overflow:hidden;">
          <div id="wf-progress-bar" style="height:100%;width:0%;background:var(--accent);transition:width 400ms ease;"></div>
        </div>
        <div id="wf-progress-msg" style="margin-top:10px;font-size:12px;color:var(--text-secondary);font-family:var(--font-mono);">Starting…</div>
      </div>

      <div style="display:grid;grid-template-columns:1fr 360px;gap:24px;">
        <!-- LEFT: DAG node list -->
        <div id="wf-preview-nodes">
          <div style="padding:40px;text-align:center;color:var(--text-muted);">No workflow yet.</div>
        </div>

        <!-- RIGHT: Refine panel -->
        <div style="position:sticky;top:24px;align-self:start;">
          <div style="border:1px solid var(--border);border-radius:10px;padding:16px;background:var(--bg-subtle);">
            <div style="font-weight:600;font-size:14px;margin-bottom:4px;">Refine with prompt</div>
            <div style="font-size:12px;color:var(--text-secondary);margin-bottom:12px;line-height:1.5;">
              Ask the Manager Agent to adjust the plan — e.g. "skip the ontology step", "add a decision point before simulation".
            </div>
            <textarea id="wf-refine-input" placeholder="Describe what to change…" style="
              width:100%;min-height:90px;padding:10px;font-size:13px;border:1px solid var(--border);
              border-radius:8px;background:var(--bg);resize:vertical;font-family:inherit;
            "></textarea>
            <button class="btn btn--primary btn--sm" id="wf-refine-btn" style="margin-top:10px;width:100%;">
              Apply refinement
            </button>

            <div id="wf-refine-status" style="display:none;margin-top:12px;font-size:12px;color:var(--text-secondary);">
              Applying…
            </div>
            <div id="wf-refine-error" style="display:none;margin-top:12px;padding:8px;background:#fee;border:1px solid #fcc;border-radius:6px;font-size:11px;color:#900;"></div>
            <div id="wf-refine-diff" style="display:none;margin-top:12px;padding:10px;border:1px solid var(--green);border-radius:6px;background:var(--green-dim);font-size:11px;color:var(--green);font-family:var(--font-mono);"></div>
          </div>
        </div>
      </div>
    </div>
  `;

  const nodesEl = el.querySelector('#wf-preview-nodes');
  const titleEl = el.querySelector('#wf-preview-title');
  const metaEl = el.querySelector('#wf-preview-meta');
  const backBtn = el.querySelector('#wf-preview-back');
  const runBtn = el.querySelector('#wf-preview-run');
  const refineInput = el.querySelector('#wf-refine-input');
  const refineBtn = el.querySelector('#wf-refine-btn');
  const refineStatus = el.querySelector('#wf-refine-status');
  const refineError = el.querySelector('#wf-refine-error');
  const refineDiff = el.querySelector('#wf-refine-diff');
  const progressWrap = el.querySelector('#wf-preview-progress');
  const progressBar = el.querySelector('#wf-progress-bar');
  const progressPct = el.querySelector('#wf-progress-pct');
  const progressMsg = el.querySelector('#wf-progress-msg');

  // Current DAG (mutable via _setDag / refine)
  let currentDag = null;
  // Per-node run state. Keyed by node.id: { state, pct, msg }
  let nodeRun = {};
  // True while a run is in flight — disables refine + re-run
  let isRunning = false;

  function render() {
    if (!currentDag) {
      nodesEl.innerHTML = `<div style="padding:40px;text-align:center;color:var(--text-muted);">No workflow yet.</div>`;
      titleEl.textContent = '—';
      metaEl.textContent = '—';
      return;
    }
    titleEl.textContent = currentDag.question;
    const modeBadge = `<span class="badge badge--${currentDag.mode === 'sandbox' ? 'blue' : currentDag.mode === 'community' ? 'orange' : 'purple'}">${currentDag.mode}</span>`;
    metaEl.innerHTML = `
      ${modeBadge}
      · <span class="mono">${currentDag.nodes.length}</span> nodes
      · <span class="mono">${currentDag.total_est_minutes}</span> min est
      · <span class="mono">${currentDag.agent_count.toLocaleString()}</span> agents
      · <span class="mono">${currentDag.max_rounds}</span> rounds
    `;
    nodesEl.innerHTML = currentDag.nodes
      .map((n, i) => renderNode(n, i, nodeRun[n.id] || { state: 'pending' }))
      .join('');
  }

  function resetRunState() {
    nodeRun = {};
    progressWrap.style.display = 'none';
    progressBar.style.width = '0%';
    progressPct.textContent = '0%';
    progressMsg.textContent = 'Starting…';
  }

  function applyStatus(status) {
    if (!currentDag) return;
    // Mark completed nodes
    (status.nodes_done || []).forEach(id => {
      nodeRun[id] = { state: 'done', pct: 100, msg: '' };
    });
    // Mark failed nodes
    (status.nodes_failed || []).forEach(id => {
      nodeRun[id] = { state: 'failed', pct: 0, msg: status.error || 'failed' };
    });
    // Mark the currently-executing one
    if (status.current_node_id) {
      nodeRun[status.current_node_id] = {
        state: status.status === 'failed' ? 'failed' : 'running',
        pct: status.current_node_pct || 0,
        msg: status.message || '',
      };
    }
    progressBar.style.width = `${status.progress || 0}%`;
    progressPct.textContent = `${status.progress || 0}%`;
    progressMsg.textContent = status.message || '';
    render();
  }

  el._setDag = (dag) => {
    currentDag = dag;
    resetRunState();
    refineDiff.style.display = 'none';
    render();
  };

  backBtn.addEventListener('click', () => {
    if (isRunning) return;
    window.dispatchEvent(new CustomEvent('loka:workflow-back-to-input'));
  });

  runBtn.addEventListener('click', async () => {
    if (!currentDag || isRunning) return;
    isRunning = true;
    runBtn.disabled = true;
    runBtn.textContent = 'Running…';
    refineBtn.disabled = true;
    backBtn.disabled = true;
    resetRunState();
    progressWrap.style.display = 'block';

    try {
      const { run_id } = await runWorkflow(currentDag.workflow_id);
      const final = await pollRun(run_id, applyStatus, { intervalMs: 2000 });

      // On success, offer navigation to the project data view
      if (final.project_id) {
        progressMsg.innerHTML = `✓ Complete — <a href="#agents?project=${encodeURIComponent(final.project_id)}" style="color:var(--blue);text-decoration:underline;">open results</a>`;
        window.dispatchEvent(new CustomEvent('loka:workflow-completed', {
          detail: { projectId: final.project_id },
        }));
      } else {
        progressMsg.textContent = '✓ Complete';
      }
      runBtn.textContent = 'Run Again';
      runBtn.disabled = false;
      refineBtn.disabled = false;
      backBtn.disabled = false;
      isRunning = false;
    } catch (err) {
      progressMsg.textContent = `✗ ${err.message}`;
      runBtn.textContent = 'Retry Run';
      runBtn.disabled = false;
      refineBtn.disabled = false;
      backBtn.disabled = false;
      isRunning = false;
    }
  });

  refineBtn.addEventListener('click', async () => {
    const instruction = refineInput.value.trim();
    if (!instruction || !currentDag) return;

    refineError.style.display = 'none';
    refineDiff.style.display = 'none';
    refineStatus.style.display = 'block';
    refineBtn.disabled = true;
    refineBtn.textContent = 'Applying…';

    try {
      const { dag, diff } = await refineWorkflow({
        workflowId: currentDag.workflow_id,
        instruction,
      });
      currentDag = dag;
      render();
      refineStatus.style.display = 'none';
      refineBtn.disabled = false;
      refineBtn.textContent = 'Apply refinement';
      refineInput.value = '';
      if (diff && diff.length) {
        refineDiff.style.display = 'block';
        refineDiff.textContent = `Changes:\n  ${diff.join('\n  ')}`;
      } else {
        refineDiff.style.display = 'block';
        refineDiff.textContent = 'No structural changes — model left the DAG as-is.';
      }
    } catch (err) {
      refineStatus.style.display = 'none';
      refineBtn.disabled = false;
      refineBtn.textContent = 'Apply refinement';
      refineError.style.display = 'block';
      refineError.textContent = `Refine failed: ${err.message}`;
    }
  });

  return el;
}
