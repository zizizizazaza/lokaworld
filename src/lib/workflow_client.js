// workflow_client.js — frontend helpers for the /api/workflow endpoints.
//
// M1 scope: plan + refine. /run is M2.
//
//   POST /api/workflow/plan    -> Manager Agent plans a DAG
//   POST /api/workflow/refine  -> apply user instruction to existing DAG
//   GET  /api/workflow/<id>    -> retrieve cached DAG

/**
 * @param {object} opts
 * @param {string} opts.question      required
 * @param {"sandbox"|"community"|"user"} [opts.mode="sandbox"]
 * @param {number} [opts.agentCount=2000]
 * @param {number} [opts.maxRounds=40]
 * @returns {Promise<object>} WorkflowDAG (with total_est_minutes)
 */
export async function planWorkflow({
  question,
  mode = 'sandbox',
  agentCount = 2000,
  maxRounds = 40,
}) {
  const res = await fetch('/api/workflow/plan', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      question,
      mode,
      agent_count: agentCount,
      max_rounds: maxRounds,
    }),
  });
  if (!res.ok) throw new Error(`planWorkflow ${res.status}`);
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
  const res = await fetch('/api/workflow/refine', {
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
export async function runWorkflow(workflowId, { decisionOwnerOverrides = {}, dag = null } = {}) {
  const payload = {
    workflow_id: workflowId,
    decision_owner_overrides: decisionOwnerOverrides,
  };
  if (dag) payload.dag = dag;

  const res = await fetch('/api/workflow/run', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    let errMsg = `runWorkflow ${res.status}`;
    try {
      const body = await res.json();
      if (body && body.error) errMsg = body.error;
    } catch {}
    const err = new Error(errMsg);
    err.status = res.status;
    err.recoverable = (res.status === 404 || res.status === 400);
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
 * @param {string} runId
 * @param {(status: object) => void} onUpdate
 * @param {object} [opts]
 * @param {number} [opts.intervalMs=2000]
 * @param {AbortSignal} [opts.signal]
 */
export async function pollRun(runId, onUpdate, { intervalMs = 2000, signal } = {}) {
  while (true) {
    if (signal && signal.aborted) throw new Error('aborted');
    const res = await fetch(`/api/workflow/run/${runId}/status`);
    if (!res.ok) throw new Error(`pollRun ${res.status}`);
    const body = await res.json();
    if (!body.success) throw new Error(body.error || 'status failed');
    const status = body.data;
    onUpdate && onUpdate(status);
    if (status.status === 'completed') return status;
    if (status.status === 'failed') {
      const err = new Error(status.error || 'workflow failed');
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
  const res = await fetch(`/api/workflow/run/${runId}/graph`);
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
  const res = await fetch(`/api/workflow/run/${runId}/timeline?cursor=${cursor}`);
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
  const res = await fetch(`/api/workflow/run/${runId}/decision`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ node_id: nodeId, choice }),
  });
  if (!res.ok) throw new Error(`resolveDecision ${res.status}`);
  const body = await res.json();
  if (!body.success) throw new Error(body.error || 'resolveDecision failed');
  return body.data;
}
