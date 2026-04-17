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
