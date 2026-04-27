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
  replanAndRun,
  pollRun,
  resolveDecision,
  fetchRunGraph,
  fetchRunTimeline,
} from '../lib/workflow_client.js';
import { paceEvent, flushEvents } from '../lib/event_pacer.js';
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
  clearCurrentDag,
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

        <!-- Generating animation: pulse + label + progress + streaming thought trace -->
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
          <ul class="plan-gen__trace" id="plan-gen-trace"></ul>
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
  const genTrace          = el.querySelector('#plan-gen-trace');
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

  // ---------- Hoist overlays to body so they display over any active screen ----
  // .screen has display:none when inactive, which hides everything inside
  // (even position:fixed children). Move these two to body so they keep
  // working when user navigates to agents/report screens during a run.
  if (decisionOverlay && decisionOverlay.parentNode !== document.body) {
    document.body.appendChild(decisionOverlay);
  }
  if (communityBanner && communityBanner.parentNode !== document.body) {
    // Banner was inline inside .plan-run; give it fixed positioning so
    // it floats over whichever screen is active.
    communityBanner.style.position = 'fixed';
    communityBanner.style.bottom = '20px';
    communityBanner.style.right = '20px';
    communityBanner.style.maxWidth = '420px';
    communityBanner.style.zIndex = '999';
    communityBanner.style.marginTop = '0';
    document.body.appendChild(communityBanner);
  }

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

  // Default skeleton count when we don't yet know how many nodes the
  // Manager Agent will produce. Picked to match the typical default DAG
  // (stakeholders → ontology → graph → entities → profiles → simulation
  // → charts → report = 8 nodes). The skeleton list is replaced wholesale
  // once the real DAG arrives — count mismatch is harmless.
  const SKELETON_NODE_COUNT = 8;

  // In-flight animation timer ids — cleared on cancel / new scenario.
  let _planGenTimers = [];
  function clearGenTimers() {
    _planGenTimers.forEach((t) => clearTimeout(t));
    _planGenTimers = [];
  }

  // Tunables passed from input screen via _setScenario; defaults match
  // the input screen's slider defaults so manual code paths still work.
  let currentAgentCount = 200;
  let currentMaxRounds  = 10;

  async function generatePlan(scenario) {
    currentScenario = scenario;
    titleEl.textContent = 'Generating plan…';
    genEl.classList.remove('plan-gen--idle', 'plan-gen--done');
    genEl.style.display = '';
    genLabel.textContent = 'Reading scenario';
    genBar.style.width = '0%';
    if (genTrace) genTrace.innerHTML = '';
    refineWrap.hidden = true;
    runBlock.hidden = true;

    // 1) 立刻渲染骨架行（让左列不空），让用户看到"plan 正在被填进来"
    renderPlanSkeletons(SKELETON_NODE_COUNT);

    // 2) 启动思考流动画（与 LLM 调用并行）
    runGenerationAnimation(scenario);

    // 3) 真正调后端
    try {
      const cfg = getConfig();
      // Tunables come from the input screen's sliders (currentAgentCount /
      // currentMaxRounds). Demo defaults: 200 × 10 = ~10-15 min end-to-end.
      const dag = await planWorkflow({
        question: scenario,
        mode: cfg.mode,
        agentCount: currentAgentCount,
        maxRounds: currentMaxRounds,
      });
      currentDag = dag;
      setCurrentDag(dag);

      // LLM 回来了，停动画 + 平滑切到真实节点
      finishGenerationAnimation();
      titleEl.textContent = scenario.length > 80 ? scenario.slice(0, 80) + '…' : scenario;
      renderPlan();
      refineWrap.hidden = false;
      runBlock.hidden = false;
      updateRunHint(cfg);
    } catch (err) {
      clearGenTimers();
      titleEl.textContent = 'Planning failed';
      genLabel.textContent = `Error: ${err.message}`;
      genBar.style.width = '100%';
      stepsEl.innerHTML = '';
    }
  }

  // ── 骨架行 + 思考流（参考 peter-jim/lokafish:loka-participation 的 plan.js）
  // 因为我们的 planWorkflow 是异步、节点结构未知，所以骨架按默认数量
  // 占位，思考流在 LLM 等待期间持续滚动；LLM 一回来就立即收尾、
  // 把骨架替换成真实节点列表。

  function renderPlanSkeletons(count) {
    stepsEl.innerHTML = '';
    for (let i = 0; i < count; i++) {
      const li = document.createElement('li');
      const isActive = (i === 0);
      li.className = isActive
        ? 'plan-step plan-step--skeleton plan-step--skeleton-active'
        : 'plan-step plan-step--skeleton';
      li.dataset.skeletonN = String(i + 1);
      li.innerHTML = `
        <div class="plan-step__lead">
          <div class="plan-step__num plan-step__num--skeleton">
            ${isActive ? '<span class="plan-step__spinner"></span>' : (i + 1)}
          </div>
        </div>
        <div class="plan-step__body">
          <div class="skeleton skeleton--title"></div>
          <div class="skeleton skeleton--line skeleton--line-a"></div>
          <div class="skeleton skeleton--line skeleton--line-b"></div>
        </div>
        <div class="skeleton skeleton--time"></div>
      `;
      stepsEl.appendChild(li);
    }
  }

  function runGenerationAnimation(scenario) {
    clearGenTimers();
    if (genTrace) genTrace.innerHTML = '';
    genBar.style.width = '0%';

    const bits = deriveScenarioBits(scenario);
    const stream = buildThoughtStream(bits);

    stream.forEach((s) => {
      _planGenTimers.push(setTimeout(() => {
        if (s.label) genLabel.textContent = s.label;
        if (typeof s.pct === 'number') genBar.style.width = `${s.pct}%`;

        if (genTrace && s.text) {
          const li = document.createElement('li');
          li.className = 'plan-gen__trace-item';
          li.innerHTML = `
            <span class="plan-gen__trace-dot"></span>
            <span class="plan-gen__trace-text">${escapeHtml(s.text)}</span>
          `;
          genTrace.appendChild(li);
          requestAnimationFrame(() => li.classList.add('is-visible'));
          genTrace.scrollTop = genTrace.scrollHeight;
          // 老的 trace 行变暗，让最新 2-3 条更突出
          const items = genTrace.querySelectorAll('.plan-gen__trace-item');
          items.forEach((n, idx) => {
            n.classList.toggle('is-settled', idx < items.length - 2);
          });
        }

        // 推进当前 active 骨架行（如果还没到真实节点回来）
        if (typeof s.advanceSkeleton === 'number') {
          advanceActiveSkeleton(s.advanceSkeleton);
        }
      }, s.at));
    });

    // 兜底：如果 LLM 还没回来动画就跑完了，进入"等大模型最后回来"循环
    const totalDuration = stream.length ? stream[stream.length - 1].at + 800 : 0;
    _planGenTimers.push(setTimeout(() => {
      if (genEl.classList.contains('plan-gen--done')) return;
      // 进入"持续等待"循环，每 2 秒插一条
      const waitMessages = [
        'Cross-checking against prior cases…',
        'Verifying ontology coverage…',
        'Tightening dependency edges…',
        'Almost ready — finalising estimates…',
        'Validating decision-point placement…',
      ];
      let i = 0;
      const tick = () => {
        if (genEl.classList.contains('plan-gen--done')) return;
        if (genTrace) {
          const li = document.createElement('li');
          li.className = 'plan-gen__trace-item';
          li.innerHTML = `
            <span class="plan-gen__trace-dot"></span>
            <span class="plan-gen__trace-text">${waitMessages[i % waitMessages.length]}</span>
          `;
          genTrace.appendChild(li);
          requestAnimationFrame(() => li.classList.add('is-visible'));
          genTrace.scrollTop = genTrace.scrollHeight;
          const items = genTrace.querySelectorAll('.plan-gen__trace-item');
          items.forEach((n, idx) => {
            n.classList.toggle('is-settled', idx < items.length - 2);
          });
        }
        // 进度条慢慢爬到 95% 但不到 100，留给真实回来时收尾
        const cur = parseInt(genBar.style.width || '0', 10);
        if (cur < 95) genBar.style.width = `${Math.min(95, cur + 2)}%`;
        i++;
        _planGenTimers.push(setTimeout(tick, 1800));
      };
      tick();
    }, totalDuration));
  }

  function advanceActiveSkeleton(targetIndex) {
    const rows = stepsEl.querySelectorAll('.plan-step--skeleton');
    rows.forEach((row, idx) => {
      const isActive = idx === targetIndex;
      row.classList.toggle('plan-step--skeleton-active', isActive);
      const numEl = row.querySelector('.plan-step__num');
      if (numEl) {
        numEl.innerHTML = isActive
          ? '<span class="plan-step__spinner"></span>'
          : String(idx + 1);
      }
    });
  }

  function finishGenerationAnimation() {
    clearGenTimers();
    genBar.style.width = '100%';
    genLabel.textContent = 'Plan ready';
    setTimeout(() => {
      genEl.classList.add('plan-gen--done');
      setTimeout(() => { genEl.style.display = 'none'; }, 350);
    }, 250);
  }

  // 抽取 scenario 里的关键词，让 trace 能反映用户输入而不是泛泛
  function deriveScenarioBits(scenario) {
    const raw = String(scenario || '').trim();
    const firstPhrase = raw.split(/[.。!?？\n]/)[0].slice(0, 80).trim();
    // 提取 nouns/named entities：英文 3+ 字母 词 OR CJK 2+ 字
    const tokens = raw.match(/[A-Za-z][A-Za-z0-9'-]{2,}|[一-鿿]{2,}/g) || [];
    const stop = new Set([
      'the','and','for','with','into','from','that','this','about',
      'have','will','should','could','when','what','where','which',
      '如何','怎么','怎样','我们','他们','是否','可以','应该','影响','分析',
    ]);
    const seen = new Set();
    const keywords = [];
    for (const t of tokens) {
      const k = t.toLowerCase();
      if (stop.has(k) || seen.has(k)) continue;
      seen.add(k);
      keywords.push(t);
      if (keywords.length >= 6) break;
    }
    return {
      firstPhrase: firstPhrase || raw.slice(0, 60),
      keywords: keywords.length ? keywords : [raw.slice(0, 20) || 'this scenario'],
      kw1: keywords[0] || 'this scenario',
      kw2: keywords[1] || keywords[0] || 'context',
      kw3: keywords[2] || keywords[1] || keywords[0] || 'related actors',
      kwList: keywords.slice(0, 3).join(', ') || 'the input',
    };
  }

  function buildThoughtStream(bits) {
    const { firstPhrase, kw1, kw2, kw3, kwList } = bits;
    const phases = [
      { label: 'Reading scenario', pct: 5, thoughts: [
        `Parsing prompt: "${truncate(firstPhrase, 50)}"`,
        `Key concepts: ${kwList}`,
        `Tagging tone, domain, time horizon`,
        `Locking in primary focus: ${kw1}`,
      ]},
      { label: 'Expanding stakeholders', pct: 25, thoughts: [
        `Fanning out from ${kw1} to adjacent actors`,
        `Mapping who is affected directly vs. indirectly`,
        `Grouping into coalitions: ${kw2}, ${kw3}`,
      ]},
      { label: 'Designing ontology', pct: 50, thoughts: [
        `Picking entity types relevant to ${kw1}`,
        `Proposing relations: influences, depends-on, blocks`,
        `Cross-checking against prior similar cases`,
      ]},
      { label: 'Selecting tools', pct: 70, thoughts: [
        `Choosing which agents to deploy`,
        `Estimating runtime per node`,
        `Routing decision points by participation mode`,
      ]},
      { label: 'Composing workflow', pct: 88, thoughts: [
        `Wiring node dependencies`,
        `Sanity-checking the DAG`,
        `Almost ready…`,
      ]},
    ];

    // 把 phases 平铺成 timeline 事件流。每个 phase 占大约 1.4-1.8 秒。
    const PHASE_DURATION = 1500;
    const events = [];
    let t = 0;
    phases.forEach((phase, phaseIdx) => {
      events.push({ at: t, label: phase.label, pct: phase.pct,
                    advanceSkeleton: Math.min(phaseIdx + 1, SKELETON_NODE_COUNT - 1) });
      const perThought = PHASE_DURATION / phase.thoughts.length;
      phase.thoughts.forEach((text, i) => {
        events.push({ at: t + perThought * i + 200, text });
      });
      t += PHASE_DURATION;
    });
    return events;
  }

  function truncate(s, n) {
    s = String(s || '');
    return s.length > n ? s.slice(0, n - 1) + '…' : s;
  }

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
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
    // 不再在 plan 屏显示进度条 —— 见 agents 屏的 live progress 面板
    progressEl.style.display = 'none';
    progressErr.style.display = 'none';
    // 重置中间产物推送追踪 —— 第二次跑要重新 fetch
    _pushedArtifacts.clear();

    const cfg = getConfig();
    const overrides = buildOverridesForDag(currentDag, cfg);

    try {
      // Auto-recovery: if backend was redeployed (DAG cache wiped) or
      // the cached DAG fails validation against a newer schema, replan
      // silently with the same scenario instead of dead-ending the user.
      let runStartData;
      try {
        runStartData = await runWorkflow(currentDag.workflow_id, {
          decisionOwnerOverrides: overrides,
          dag: currentDag,
        });
      } catch (err) {
        if (!err.recoverable) throw err;
        progressMsg.textContent = 'Backend restarted — re-planning…';
        clearCurrentDag();
        const fresh = await replanAndRun(currentDag, {
          decisionOwnerOverrides: overrides,
        });
        currentDag = fresh.dag;
        setCurrentDag(currentDag);
        renderPlan();
        runStartData = { run_id: fresh.run_id };
      }
      const run_id = runStartData.run_id;
      currentRunId = run_id;

      // 立刻通知 main.js 跳到 agents 屏，让用户在 simulation 屏看进度
      // dag 一并传过去，agents 屏的 live progress 需要它来标节点名
      window.dispatchEvent(new CustomEvent('loka:run-started', {
        detail: { runId: run_id, dag: currentDag },
      }));

      // 启动独立的 timeline 轮询循环（和 pollRun 并行）。每 ~1.5s 拉
      // 一次 /timeline?cursor=N，对每个新事件 dispatch loka:run-event。
      // agents.js 的 4 层渲染器消费这些事件来增量构建画布
      // （取代 Taylor mock）。在 run-completed/failed 时退出。
      _startTimelinePoll(run_id);

      // 在后台 poll，不 await —— 用户已经被切走了
      pollRun(run_id, applyRunStatus, { intervalMs: 2000 })
        .then((final) => {
          if (final.project_id) {
            window.dispatchEvent(new CustomEvent('loka:navigate-to-report', {
              detail: { projectId: final.project_id },
            }));
          }
          runBtn.textContent = 'Run again';
          runBtn.disabled = false;
          isRunning = false;
          window.dispatchEvent(new CustomEvent('loka:run-completed', {
            detail: { runId: run_id, status: final },
          }));
        })
        .catch((err) => {
          runBtn.textContent = 'Retry';
          runBtn.disabled = false;
          isRunning = false;
          window.dispatchEvent(new CustomEvent('loka:run-failed', {
            detail: { runId: run_id, error: err.message, nodeId: err.nodeId },
          }));
          // Navigate to report screen + show the real failure reason
          // instead of leaving the user on agents (or worse, falling
          // back to the Taylor mock if they manually click Report).
          window.dispatchEvent(new CustomEvent('loka:show-run-failed', {
            detail: { error: err.message, nodeId: err.nodeId, runId: run_id },
          }));
        });
    } catch (err) {
      progressErr.style.display = 'block';
      progressErr.textContent = `Run failed: ${err.message}`;
      runBtn.textContent = 'Retry';
      runBtn.disabled = false;
      isRunning = false;
    }
  });

  // ---------- Timeline polling (progressive simulation render) ----------
  // 独立于 pollRun 的轻量轮询循环。每个新 timeline event broadcast 成
  // window event，agents.js 的 4 层渲染器消费。
  let _timelinePollAbort = false;

  function _startTimelinePoll(runId) {
    _timelinePollAbort = false;
    let cursor = 0;
    let backoff = 1500;  // ms
    const stopOn = (e) => {
      if ((e.detail || {}).runId === runId) _timelinePollAbort = true;
    };
    window.addEventListener('loka:run-completed', stopOn, { once: true });
    window.addEventListener('loka:run-failed', stopOn, { once: true });

    const tick = async () => {
      if (_timelinePollAbort) return;
      try {
        const payload = await fetchRunTimeline(runId, cursor);
        if (payload && Array.isArray(payload.events)) {
          // Route through pacer so a 12-event batch drips out
          // one-by-one (~100ms apart) instead of dumping at once.
          for (const evt of payload.events) {
            paceEvent(evt);
          }
          cursor = Math.max(cursor, payload.cursor || cursor);
          backoff = payload.events.length > 0 ? 1200 : 2200;
        } else {
          backoff = Math.min(backoff + 500, 4000);
        }
      } catch (err) {
        console.warn('timeline poll failed:', err);
        backoff = Math.min(backoff + 1000, 5000);
      }
      if (!_timelinePollAbort) setTimeout(tick, backoff);
    };
    setTimeout(tick, 400);
  }

  // Drain pacer immediately on terminal events so the user sees the
  // final node_completed / round_action lines instead of them lingering
  // in the queue for ~100ms after the run is officially over.
  window.addEventListener('loka:run-completed', flushEvents);
  window.addEventListener('loka:run-failed', flushEvents);

  // ---------- Status application during a run ----------
  // 跟踪：哪些"中间产物"已经向 agents 屏 push 过（避免重复 fetch）
  const _pushedArtifacts = new Set();

  function applyRunStatus(status) {
    // 即使 plan 屏不在前台，也广播状态供 agents 屏的 live progress 消费
    window.dispatchEvent(new CustomEvent('loka:run-progress', {
      detail: { status, dag: currentDag, runId: currentRunId },
    }));

    // 轮询 graph 端点：触发条件取决于 DAG 走的是完整路径还是 lite 路径。
    //   - 完整路径（含 graph_construction + entity_extraction）：
    //     entity_extraction 完成时写 02b_graph_data.json
    //   - lite 路径（默认；跳过 Zep 重度调用）：
    //     profile_generation 完成时合成 02b_graph_data.json from profiles
    // 两条路径都让 profile_generation 之前 / 期间 / 之后持续 poll。
    const done = new Set(status.nodes_done || []);
    const cur  = status.current_node_id;
    const shouldPoll = currentRunId && (
      done.has('graph_construction') ||
      done.has('entity_extraction') ||
      cur === 'entity_extraction' ||
      cur === 'profile_generation' ||
      done.has('profile_generation')
    );
    const finalPulled = _pushedArtifacts.has('graph-final');

    if (shouldPoll && !finalPulled) {
      // 终态（profile_generation 完成）后再拉一次拿最终合成版，然后停
      if (done.has('profile_generation') || done.has('entity_extraction')) {
        _pushedArtifacts.add('graph-final');
      }
      fetchRunGraph(currentRunId)
        .then((graph) => {
          if (graph) {
            window.dispatchEvent(new CustomEvent('loka:run-graph-ready', {
              detail: { runId: currentRunId, graph },
            }));
          }
        })
        .catch((err) => console.warn('fetchRunGraph failed:', err));
    }

    // 下面这部分继续更新 plan 屏自己的 DOM（兜底：用户从 agents 切回 plan 时能看到）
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
  // Optional second arg: { agentCount, maxRounds } from the input screen
  // sliders. Falls back to demo defaults (200, 10) if not passed.
  el._setScenario = (scenario, params = {}) => {
    if (!scenario) return;
    if (typeof params.agentCount === 'number') currentAgentCount = params.agentCount;
    if (typeof params.maxRounds  === 'number') currentMaxRounds  = params.maxRounds;
    // If the user changed sliders for the same scenario, drop the
    // cached DAG so we re-plan with the new tunables.
    if (scenario === currentScenario && currentDag) {
      const sameSize = currentDag.agent_count === currentAgentCount
                    && currentDag.max_rounds === currentMaxRounds;
      if (sameSize) return;  // already planned with same tunables
      clearCurrentDag();
      currentDag = null;
    }
    // Try restoring from localStorage first
    const cached = getCurrentDag();
    if (cached && cached.question === scenario
        && cached.agent_count === currentAgentCount
        && cached.max_rounds === currentMaxRounds) {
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
