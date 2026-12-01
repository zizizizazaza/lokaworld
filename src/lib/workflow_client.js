// workflow_client.js — frontend helpers for the /api/workflow endpoints.
//
// All requests go through `authFetch` so the user's Privy access token
// is attached automatically. Backend will 401 anonymous requests (unless
// ALLOW_ANON=1 is set on the backend, which is dev-only).
//
//   POST /api/workflow/intake-triage         -> Studio entry intent (JSON)
//   POST /api/workflow/intake-triage/stream  -> Studio entry intent (SSE typewriter)
//   POST /api/workflow/analyze-topic         -> pre-run topic classification
//   POST /api/workflow/plan           -> Manager Agent plans a DAG
//   POST /api/workflow/refine         -> apply user instruction to existing DAG
//   GET  /api/workflow/<id>           -> retrieve cached DAG

import { authFetch } from './api.js';
import { isShareMode, withShareToken } from './share_mode.js';

/**
 * Studio intake router (non-stream JSON). Prefer streamTriageIntake for UX.
 * @param {string} message
 * @param {{role: string, content: string}[]} [history]
 * @returns {Promise<{intent: 'ready_scenario'|'needs_clarify'|'meta_chat', reply: string, scenario: string}>}
 */
export async function triageIntake(message, history = []) {
  const res = await authFetch('/api/workflow/intake-triage', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message, history }),
  });
  if (!res.ok) throw new Error(`triageIntake ${res.status}`);
  const body = await res.json();
  if (!body.success) throw new Error(body.error || 'triageIntake failed');
  return body.data;
}

/**
 * Studio intake router — SSE typewriter stream.
 * `onText(accumulated)` fires per delta (full text so far).
 * Resolves with {intent, reply, scenario}.
 * @param {string} message
 * @param {{role: string, content: string}[]} [history]
 * @param {(acc: string) => void} [onText]
 */
export async function streamTriageIntake(message, history = [], onText) {
  const res = await authFetch('/api/workflow/intake-triage/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message, history }),
  });
  if (!res.ok) throw new Error(`streamTriageIntake ${res.status}`);
  if (!res.body) throw new Error('streamTriageIntake: no response body');

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let acc = '';
  let final = null;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop() || '';
    for (const line of lines) {
      const t = line.trim();
      if (!t.startsWith('data:')) continue;
      let ev;
      try { ev = JSON.parse(t.slice(5).trim()); } catch { continue; }
      if (ev.error && !ev.done) throw new Error(ev.error);
      if (ev.reset) {
        acc = ev.delta || '';
        try { onText && onText(acc); } catch { /* render must not kill stream */ }
        continue;
      }
      if (ev.delta) {
        acc += ev.delta;
        try { onText && onText(acc); } catch { /* render must not kill stream */ }
      }
      if (ev.done) {
        final = {
          intent: ev.intent || 'needs_clarify',
          reply: (ev.reply != null ? ev.reply : acc) || '',
          scenario: ev.scenario || '',
        };
      }
    }
  }
  if (!final) {
    final = { intent: 'needs_clarify', reply: acc, scenario: '' };
  }
  return final;
}

/**
 * Pre-run topic classification: angle + suggested decision-core structure +
 * expansion axes, shown for the user to edit before planning. Slowish
 * (10-15s, one LLM call) — kick it off in the background early.
 * @param {string} question
 * @returns {Promise<{angle, summary, marginals, structure, axes}>}
 */
export async function analyzeTopic(question) {
  const res = await authFetch('/api/workflow/analyze-topic', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question }),
  });
  if (!res.ok) throw new Error(`analyzeTopic ${res.status}`);
  const body = await res.json();
  if (!body.success) throw new Error(body.error || 'analyzeTopic failed');
  return body.data;
}

/**
 * Personal-decision counterpart of analyzeTopic: read the person's numbers
 * out of the question for the profile card. Never invents a number — fields
 * the question does not give come back null and are listed in `missing`.
 * @param {string} question
 * @returns {Promise<{lang, summary, profile, provided, missing, options, variants}>}
 */
export async function analyzePersonal(question, opts = {}) {
  const payload = { question };
  if (opts && opts.force_mode) payload.force_mode = opts.force_mode;
  if (opts && opts.force_submode) payload.force_submode = opts.force_submode;
  const res = await authFetch('/api/workflow/analyze-personal', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`analyzePersonal ${res.status}`);
  const body = await res.json();
  if (!body.success) throw new Error(body.error || 'analyzePersonal failed');
  return body.data;
}

/**
 * @param {object} opts
 * @param {string} opts.question      required
 * @param {"sandbox"|"community"|"user"} [opts.mode="sandbox"]
 * @param {"economic"|"personal"} [opts.simKind="economic"]  经济模拟 / 个人决策
 * @param {object} [opts.personalProfile]  confirmed profile card (personal only)
 * @param {number} [opts.agentCount=2000]
 * @param {number} [opts.maxRounds=40]
 * @returns {Promise<object>} WorkflowDAG (with total_est_minutes)
 */
export async function planWorkflow({
  question,
  mode = 'sandbox',
  agentCount = 2000,
  maxRounds = 40,
  timeHorizon = '4w',
  confidenceLevel = 80,
  scenarioMode = 'dual',
  economicModels = [],
  analysisFocus = [],
  audience = '',
  perspective = '',
  docText = '',
  topicAnalysis = null,
  eagerRun = false,
  simKind = 'economic',
  personalProfile = null,
}) {
  const payload = {
    question,
    mode,
    // 经济模拟 / 个人决策 — the user's explicit choice; the backend never
    // infers it. 'personal' gets a fixed 4-step plan with no OASIS.
    sim_kind: simKind === 'personal' ? 'personal' : 'economic',
    agent_count: agentCount,
    max_rounds: maxRounds,
    // Forecast window — Manager Agent uses this to set simulation
    // length expectations and ReportAgent labels its outputs accordingly.
    time_horizon: timeHorizon,
    // CI half-width preference — chart_aggregator widens GDP / industry
    // ranges proportionally (80→±15%, 99→±35%).
    confidence_level: confidenceLevel,
    // Scenario outcome count: "single" (1 path), "dual" (optimistic +
    // pessimistic), "triple" (Bull / Base / Bear). Drives chart line
    // count + report Scenario Analysis structure.
    scenario_mode: scenarioMode,
    // Methodology hint: array of model keys (io, cge, mc, dsge, var)
    // the user wants ReportAgent to ground its analysis in.
    economic_models: economicModels,
    // Analysis focus: array of dimension keys (economic, risk, strategy,
    // social, markets, stakeholder, policy) the user emphasised. Steers
    // report emphasis AND simulation topics.
    analysis_focus: analysisFocus,
  };
  // Report audience — the "Who's asking?" answer ('individual' |
  // 'organization'). Frames the report's narrative + recommendations for
  // the reader; never changes the simulation structure.
  if (audience) payload.audience = audience;
  // The SPECIFIC seat the reader occupies (studio Step 3, free text) — e.g.
  // "An individual affiliated with the Central Bank". Narrows `audience`
  // above; framing only, same as audience.
  if (perspective) payload.perspective = perspective;
  // User-confirmed step-0 classification + edited hierarchy — stamped on
  // the DAG so the stakeholder/profile nodes organise the run around it.
  if (topicAnalysis) payload.topic_analysis = topicAnalysis;
  if (simKind === 'personal' && personalProfile) payload.personal_profile = personalProfile;
  // Optional: extracted text from a user-uploaded document on the
  // Scenario page. Backend stamps it on the DAG so the
  // stakeholder_expansion node can use it as extra_context. Skipped
  // entirely when no upload — keeps the request body small.
  if (docText && docText.trim()) {
    payload.doc_text = docText.trim();
  }
  // Eager reservation (Studio): backend creates the run's placeholder row +
  // holds the one-run slot BEFORE planning, and returns its run_id in the
  // response so the caller can pass it to runWorkflow (which reuses the row).
  if (eagerRun) payload.eager_run = true;
  const res = await authFetch('/api/workflow/plan', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    // Surface the structured status/code (esp. 429 concurrent_run_blocked,
    // which an eager plan can now raise) so callers classify it like a /run
    // rejection instead of a generic error.
    let errMsg = `planWorkflow ${res.status}`;
    let errBody = null;
    try { errBody = await res.json(); if (errBody && errBody.error) errMsg = errBody.error; } catch {}
    const err = new Error(errMsg);
    err.status = res.status;
    if (res.status === 429 && errBody && errBody.code === 'concurrent_run_blocked') {
      err.code = 'concurrent_run_blocked';
      err.activeRunId = errBody.active_run_id;
      err.activeProjectId = errBody.active_project_id;
    }
    throw err;
  }
  const body = await res.json();
  if (!body.success) throw new Error(body.error || 'planWorkflow failed');
  return body.data;
}

/**
 * @param {object} opts
 * @param {string} opts.workflowId   returned by planWorkflow
 * @param {string} opts.instruction  free-text user instruction
 * @returns {Promise<{dag: object, diff: string[]}>}
 */
export async function refineWorkflow({ workflowId, instruction }) {
  const res = await authFetch('/api/workflow/refine', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      workflow_id: workflowId,
      instruction,
    }),
  });
  if (!res.ok) throw new Error(`refineWorkflow ${res.status}`);
  const body = await res.json();
  if (!body.success) throw new Error(body.error || 'refineWorkflow failed');
  return body.data;
}

/**
 * Start executing a planned workflow.
 * @param {string} workflowId
 * @param {object} [opts]
 * @param {Record<string, boolean>} [opts.decisionOwnerOverrides]
 *   Map of node_id -> user_owns. Only applied in user mode.
 * @param {object} [opts.dag]
 *   Optional full WorkflowDAG to send alongside workflow_id. Backend
 *   uses it as a fallback when its in-process _DAG_CACHE has been
 *   wiped (e.g. after a redeploy). Recommended: always pass the DAG
 *   the frontend has cached so Start Run never hits a 404.
 * @returns {Promise<{run_id: string, workflow_id: string, node_count: number}>}
 */
export async function runWorkflow(workflowId, { decisionOwnerOverrides = {}, dag = null, runId = null } = {}) {
  const payload = {
    workflow_id: workflowId,
    decision_owner_overrides: decisionOwnerOverrides,
  };
  if (dag) payload.dag = dag;
  // Reserved run_id from an eager plan → backend reuses that placeholder row
  // instead of creating a new one (and won't 429 on it in the concurrency gate).
  if (runId) payload.run_id = runId;

  const res = await authFetch('/api/workflow/run', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    let errMsg = `runWorkflow ${res.status}`;
    let body = null;
    try {
      body = await res.json();
      if (body && body.error) errMsg = body.error;
    } catch {}
    const err = new Error(errMsg);
    err.status = res.status;
    err.recoverable = (res.status === 404 || res.status === 400);
    // 429 with concurrent_run_blocked is NOT recoverable by replan —
    // surface the active run so the UI can deep-link the user back.
    if (res.status === 429 && body && body.code === 'concurrent_run_blocked') {
      err.code = 'concurrent_run_blocked';
      err.activeRunId = body.active_run_id;
      err.activeProjectId = body.active_project_id;
      err.recoverable = false;
    }
    throw err;
  }
  const body = await res.json();
  if (!body.success) throw new Error(body.error || 'runWorkflow failed');
  return body.data;
}

/**
 * Re-plan a workflow with the same question/mode/agent_count/max_rounds
 * and start a run. Used as auto-recovery when runWorkflow returns 404
 * (backend restart wiped the DAG cache) or 400 (cached DAG validation
 * failed, e.g. schema changed).
 *
 * @param {object} prevDag   the cached DAG that just failed
 * @param {object} runOpts   { decisionOwnerOverrides }
 * @returns {Promise<{run_id, workflow_id, node_count, dag}>}
 *          dag is the freshly re-planned DAG so caller can update its cache
 */
export async function replanAndRun(prevDag, { decisionOwnerOverrides = {} } = {}) {
  const fresh = await planWorkflow({
    question: prevDag.question,
    mode: prevDag.mode || 'sandbox',
    agentCount: prevDag.agent_count || 2000,
    maxRounds: prevDag.max_rounds || 40,
  });
  const startData = await runWorkflow(fresh.workflow_id, {
    decisionOwnerOverrides,
    dag: fresh,
  });
  return { ...startData, dag: fresh };
}

/**
 * Poll a workflow run until it reaches a terminal state.
 * Mirrors pollPipeline() in project_client.js.
 *
 * The status callback fires on every poll tick (not just changes), so
 * the caller can detect transitions into awaiting_decision and surface
 * a decision panel without the poll loop having to know about it.
 *
 * Tolerates transient errors:
 *   - 404 before the first successful poll = run still warming up
 *     (start_run writes the status file just before returning, but
 *     docker-volume sync or filesystem latency can race the first
 *     poll). Retry up to MAX_WARMUP_404 times.
 *   - 404 / 5xx / network errors after a successful poll = server
 *     blip. Retry up to MAX_TRANSIENT_FAILS consecutively before
 *     giving up.
 *
 * @param {string} runId
 * @param {(status: object) => void} onUpdate
 * @param {object} [opts]
 * @param {number} [opts.intervalMs=2000]
 * @param {AbortSignal} [opts.signal]
 */
export async function pollRun(runId, onUpdate, { intervalMs = 2000, signal } = {}) {
  const MAX_WARMUP_404 = 8;       // ~16s of grace for the status file to appear
  const MAX_TRANSIENT_FAILS = 5;  // ~10s of tolerance for mid-run blips
  let sawSuccess = false;
  let warmup404 = 0;
  let transientFails = 0;

  while (true) {
    if (signal && signal.aborted) throw new Error('aborted');

    let res;
    try {
      res = await authFetch(`/api/workflow/run/${runId}/status`);
    } catch (netErr) {
      // Network failure (offline, dns, etc.) — treat like transient
      if (!sawSuccess || ++transientFails >= MAX_TRANSIENT_FAILS) {
        throw new Error(`pollRun network: ${netErr.message}`);
      }
      await new Promise(r => setTimeout(r, intervalMs));
      continue;
    }

    if (!res.ok) {
      if (res.status === 404 && !sawSuccess) {
        if (++warmup404 > MAX_WARMUP_404) {
          throw new Error(`pollRun 404 (run never appeared after ${MAX_WARMUP_404} polls)`);
        }
        await new Promise(r => setTimeout(r, intervalMs));
        continue;
      }
      if (++transientFails >= MAX_TRANSIENT_FAILS) {
        throw new Error(`pollRun ${res.status}`);
      }
      await new Promise(r => setTimeout(r, intervalMs));
      continue;
    }

    const body = await res.json();
    if (!body.success) throw new Error(body.error || 'status failed');
    sawSuccess = true;
    transientFails = 0;
    const status = body.data;
    // A throwing callback must not kill the poll loop (or turn a completed
    // run into a rejected pollRun promise) — the UI's completion handling
    // is the callback's own responsibility.
    try { onUpdate && onUpdate(status); }
    catch (cbErr) { console.warn('[pollRun] onUpdate threw:', cbErr); }
    if (status.status === 'completed') return status;
    if (status.status === 'failed' || status.status === 'interrupted') {
      // 'interrupted' is terminal too (backend abandoned the run) — without
      // this case the loop below never breaks on it and polls the status
      // endpoint every intervalMs forever. Treat it like a failure.
      const err = new Error(status.error || `workflow ${status.status}`);
      err.nodeId = status.current_node_id;
      if (status.status === 'interrupted') err.interrupted = true;
      throw err;
    }
    if (status.status === 'cancelled') {
      const err = new Error(status.error || 'cancelled by user');
      err.cancelled = true;
      err.nodeId = status.current_node_id;
      throw err;
    }
    await new Promise(r => setTimeout(r, intervalMs));
  }
}

/**
 * Fetch the run's graph data (02b_graph_data.json) once the
 * entity_extraction node has produced it. Used by the live progress
 * UI on the agents screen to swap the canvas from Taylor-Swift mock
 * to real graph mid-run. Returns null on 404 (not ready yet).
 *
 * @param {string} runId
 * @returns {Promise<object|null>}
 */
export async function fetchRunGraph(runId) {
  const res = await authFetch(`/api/workflow/run/${runId}/graph`);
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`fetchRunGraph ${res.status}`);
  const body = await res.json();
  if (!body.success) return null;
  return body.data;
}

/**
 * Fetch new timeline events appended after `cursor`. Returns
 *   { events: [{id, t, node_id, type, data}], cursor }
 * The simulation page's progressive renderer polls this endpoint
 * (instead of the procedural Taylor mock) and dispatches one
 * `loka:run-event` CustomEvent per item.
 *
 * @param {string} runId
 * @param {number} [cursor=0]
 * @returns {Promise<{events: object[], cursor: number}|null>}
 */
export async function fetchRunTimeline(runId, cursor = 0) {
  const path = `/api/workflow/run/${runId}/timeline?cursor=${cursor}`;
  // Shared read-only viewers are anonymous — the timeline endpoint accepts
  // ?share=<token> for the completed project that owns this run. Use a plain
  // fetch with the token in the query (no Authorization header to send).
  const res = isShareMode()
    ? await fetch(withShareToken(path))
    : await authFetch(path);
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`fetchRunTimeline ${res.status}`);
  const body = await res.json();
  if (!body.success) return null;
  return body.data;
}

/**
 * Submit the user's chosen option for a paused run.
 * @param {string} runId
 * @param {string} nodeId
 * @param {string} choice   One of the option ids ("A", "B", ...)
 */
export async function resolveDecision(runId, nodeId, choice) {
  const res = await authFetch(`/api/workflow/run/${runId}/decision`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ node_id: nodeId, choice }),
  });
  if (!res.ok) throw new Error(`resolveDecision ${res.status}`);
  const body = await res.json();
  if (!body.success) throw new Error(body.error || 'resolveDecision failed');
  return body.data;
}

/**
 * Ask the backend to cancel an in-progress run. Cooperative — the
 * worker stops at its next safe checkpoint, typically within seconds
 * but worst case ~60s (an in-flight LLM call has to finish first).
 *
 * Throws on 404 (unknown run), 403 (not yours), or 409 (already
 * terminal). 200 means the cancel flag was set; poll status to observe
 * the eventual flip to `status === 'cancelled'`.
 *
 * @param {string} runId
 */
export async function cancelWorkflowRun(runId) {
  const res = await authFetch(`/api/workflow/run/${runId}/cancel`, {
    method: 'POST',
  });
  let body = null;
  try { body = await res.json(); } catch {}
  if (!res.ok || !(body && body.success)) {
    const err = new Error((body && body.error) || `cancelWorkflowRun ${res.status}`);
    err.status = res.status;
    err.code = body && body.code;
    throw err;
  }
  return body.data;
}
