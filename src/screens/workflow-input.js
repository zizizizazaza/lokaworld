// Workflow Input (M1) — question + mode + agent count + rounds + a
// client-side rough time estimate. On submit, call POST /api/workflow/plan
// and navigate to the preview screen with the returned DAG.
//
// This screen sits outside the demo 5-step navbar (demo path is preserved
// intact). Landing's "Build Custom Workflow" CTA routes here.

import { planWorkflow } from '../lib/workflow_client.js';

const MODE_COPY = {
  sandbox: {
    title: 'Sandbox',
    blurb: 'Fully automated. Agents discuss, vote, and pick. No human or community involvement.',
    badgeColor: 'blue',
  },
  community: {
    title: 'Community',
    blurb: 'Decision points posted to Moltbook for community upvote. Falls back to agent majority on timeout.',
    badgeColor: 'orange',
  },
  user: {
    title: 'User-in-the-loop',
    blurb: 'You pick which decision points to own. Agents + community produce candidates; you make the final call.',
    badgeColor: 'purple',
  },
};

function roughEstimate(agentCount, maxRounds, mode) {
  // Crude client-side pre-plan estimate so the user isn't staring at a
  // blank "time unknown" field. The Manager Agent's returned DAG has the
  // authoritative total_est_minutes; we show this until /plan returns.
  const base = 15;  // ontology + graph + report overhead
  const simMin = 0.002 * agentCount + 0.08 * maxRounds;
  const modePenalty = mode === 'community' ? 10 : mode === 'user' ? 5 : 0;
  return Math.round(base + simMin + modePenalty);
}

export function createWorkflowInput(onPlanned) {
  const el = document.createElement('div');
  el.className = 'screen input-screen';
  el.id = 'screen-workflow-input';

  el.innerHTML = `
    <div class="input-screen__container" style="grid-template-columns: 1fr;">
      <div class="input-screen__main anim-fade-up" style="max-width: 840px; margin: 0 auto;">
        <div style="display:flex;align-items:center;gap:10px;margin-bottom:16px;">
          <span class="badge badge--purple">M1 · Workflow Planner</span>
          <span style="font-size:12px;color:var(--text-secondary);">Manager Agent will design a custom workflow for your question</span>
        </div>

        <h2 class="input-screen__heading">What do you want to investigate?</h2>
        <textarea
          class="input-screen__textarea"
          id="wf-question"
          placeholder="e.g., How would a new high-speed rail connecting Shenzhen and Hong Kong affect cross-border labor mobility and property prices in the Greater Bay Area?"
        ></textarea>

        <!-- MODE SELECTOR -->
        <div style="margin-top:24px;">
          <div style="font-size:12px;text-transform:uppercase;letter-spacing:0.08em;color:var(--text-secondary);margin-bottom:10px;">Run mode</div>
          <div id="wf-modes" style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;">
            ${Object.entries(MODE_COPY).map(([key, copy]) => `
              <button type="button" class="wf-mode-card" data-mode="${key}" style="
                text-align:left;padding:14px;border:1px solid var(--border);border-radius:10px;
                background:var(--bg-subtle);cursor:pointer;transition:all 150ms;
              ">
                <div style="display:flex;align-items:center;gap:8px;margin-bottom:6px;">
                  <span class="badge badge--${copy.badgeColor}">${copy.title}</span>
                </div>
                <div style="font-size:12px;color:var(--text-secondary);line-height:1.5;">${copy.blurb}</div>
              </button>
            `).join('')}
          </div>
        </div>

        <!-- PARAMETERS -->
        <div class="advanced-panel" style="margin-top:20px;border:1px solid var(--border);border-radius:10px;padding:14px 16px;">
          <div class="advanced-panel__grid" style="display:grid;grid-template-columns:1fr 1fr;gap:16px;">
            <div class="advanced-param">
              <div class="advanced-param__header">
                <span class="advanced-param__label">Agent population</span>
                <span class="advanced-param__value mono" id="wf-val-agents">2,000</span>
              </div>
              <input type="range" min="100" max="10000" value="2000" step="100" id="wf-slider-agents" style="width:100%;" />
              <div class="advanced-param__hint">Number of OASIS agents to simulate</div>
            </div>

            <div class="advanced-param">
              <div class="advanced-param__header">
                <span class="advanced-param__label">Simulation rounds</span>
                <span class="advanced-param__value mono" id="wf-val-rounds">40</span>
              </div>
              <input type="range" min="10" max="200" value="40" step="5" id="wf-slider-rounds" style="width:100%;" />
              <div class="advanced-param__hint">More rounds = more precise, longer runtime</div>
            </div>
          </div>
        </div>

        <!-- TIME ESTIMATE -->
        <div style="margin-top:18px;padding:14px 16px;border:1px solid var(--border);border-radius:10px;background:var(--bg-subtle);display:flex;align-items:center;justify-content:space-between;">
          <div>
            <div style="font-size:12px;color:var(--text-secondary);text-transform:uppercase;letter-spacing:0.08em;">Rough estimate</div>
            <div style="font-size:24px;font-weight:700;margin-top:4px;"><span id="wf-est-min">—</span> <span style="font-size:13px;font-weight:500;color:var(--text-secondary);">minutes</span></div>
          </div>
          <div style="font-size:11px;color:var(--text-muted);max-width:280px;text-align:right;line-height:1.5;">
            Final estimate comes from the Manager Agent after it plans the workflow.
            Community-vote wait time is out-of-band.
          </div>
        </div>

        <!-- ACTION -->
        <div class="input-screen__actions" style="margin-top:24px;">
          <button class="btn btn--primary btn--lg" id="wf-btn-plan">Plan Workflow →</button>
          <button class="btn btn--ghost btn--lg" id="wf-btn-back" style="margin-left:8px;">← Back</button>
        </div>

        <div id="wf-error" style="display:none;margin-top:14px;padding:10px;background:#fee;border:1px solid #fcc;border-radius:6px;font-size:12px;color:#900;"></div>
        <div id="wf-planning" style="display:none;margin-top:14px;padding:12px;background:var(--bg-subtle);border:1px solid var(--border);border-radius:8px;font-size:13px;color:var(--text-secondary);">
          <span class="mono">Manager Agent is planning…</span> This usually takes 5–15 seconds.
        </div>
      </div>
    </div>
  `;

  // ------- State ------------
  let mode = 'sandbox';
  let agentCount = 2000;
  let maxRounds = 40;

  const qEl = el.querySelector('#wf-question');
  const valAgents = el.querySelector('#wf-val-agents');
  const valRounds = el.querySelector('#wf-val-rounds');
  const estEl = el.querySelector('#wf-est-min');
  const errEl = el.querySelector('#wf-error');
  const planningEl = el.querySelector('#wf-planning');
  const planBtn = el.querySelector('#wf-btn-plan');

  function updateEst() {
    estEl.textContent = roughEstimate(agentCount, maxRounds, mode);
  }
  updateEst();

  // Mode cards
  const modeCards = el.querySelectorAll('.wf-mode-card');
  function selectMode(next) {
    mode = next;
    modeCards.forEach(c => {
      const active = c.dataset.mode === next;
      c.style.borderColor = active ? 'var(--blue)' : 'var(--border)';
      c.style.background = active ? 'var(--blue-dim)' : 'var(--bg-subtle)';
    });
    updateEst();
  }
  modeCards.forEach(c => c.addEventListener('click', () => selectMode(c.dataset.mode)));
  selectMode('sandbox');

  // Sliders
  el.querySelector('#wf-slider-agents').addEventListener('input', (e) => {
    agentCount = parseInt(e.target.value, 10);
    valAgents.textContent = agentCount.toLocaleString();
    updateEst();
  });
  el.querySelector('#wf-slider-rounds').addEventListener('input', (e) => {
    maxRounds = parseInt(e.target.value, 10);
    valRounds.textContent = String(maxRounds);
    updateEst();
  });

  // Back — go to landing
  el.querySelector('#wf-btn-back').addEventListener('click', () => {
    window.dispatchEvent(new CustomEvent('loka:workflow-back'));
  });

  // Plan
  planBtn.addEventListener('click', async () => {
    const question = qEl.value.trim();
    if (!question) {
      errEl.style.display = 'block';
      errEl.textContent = 'Please describe what you want to investigate.';
      return;
    }

    errEl.style.display = 'none';
    planningEl.style.display = 'block';
    planBtn.disabled = true;
    planBtn.textContent = 'Planning…';

    try {
      const dag = await planWorkflow({
        question, mode,
        agentCount, maxRounds,
      });
      planningEl.style.display = 'none';
      planBtn.disabled = false;
      planBtn.textContent = 'Plan Workflow →';
      onPlanned && onPlanned(dag);
    } catch (err) {
      planningEl.style.display = 'none';
      planBtn.disabled = false;
      planBtn.textContent = 'Plan Workflow →';
      errEl.style.display = 'block';
      errEl.textContent = `Planning failed: ${err.message}`;
    }
  });

  return el;
}
