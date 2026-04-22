// Participation mode metadata.
//
// Ported from peter-jim/lokafish (loka-participation branch) but stripped
// of hardcoded DECISION_POINTS / plan template — in Loka those come from
// the backend Manager Agent at runtime (POST /api/workflow/plan).
//
// The compute helpers (computeAgentConsensus / computeCommunityLeader)
// consume the shape the decision-card.js component expects, which we
// build at run time by adapting /api/workflow/run/<id>/status's
// pending_decision payload to that shape.

export const PARTICIPATION_MODES = {
  SANDBOX:   'sandbox',
  COMMUNITY: 'community',
  USER:      'user',
};

// SVG icons — stroke style, 20×20, weight 1.5, rounded caps/joins.
const ICON_SANDBOX = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18"/><path d="M9 21V9"/></svg>`;
const ICON_COMMUNITY = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="9" cy="7" r="3"/><circle cx="17" cy="7" r="3"/><path d="M1 21v-1a7 7 0 0 1 7-7h1"/><path d="M17 14a7 7 0 0 1 7 7v1"/><path d="M13 21v-1a4 4 0 0 0-4-4h-1"/></svg>`;
const ICON_USER = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2a5 5 0 1 1 0 10A5 5 0 0 1 12 2z"/><path d="M4 20a8 8 0 0 1 16 0"/><polyline points="9 12 11 14 15 10" transform="translate(0 9)"/></svg>`;

export const MODE_META = {
  [PARTICIPATION_MODES.SANDBOX]: {
    id: PARTICIPATION_MODES.SANDBOX,
    icon: ICON_SANDBOX,
    title: 'Sandbox',
    subtitle: 'AI-only, no human input',
    description: 'Agents decide everything. Fastest, fully reproducible.',
  },
  [PARTICIPATION_MODES.COMMUNITY]: {
    id: PARTICIPATION_MODES.COMMUNITY,
    icon: ICON_COMMUNITY,
    title: 'Community',
    subtitle: 'Moltbook crowd decides',
    description: 'Decisions posted to Moltbook; upvote winner wins.',
  },
  [PARTICIPATION_MODES.USER]: {
    id: PARTICIPATION_MODES.USER,
    icon: ICON_USER,
    title: 'User decision',
    subtitle: 'You control key checkpoints',
    description: 'Simulation pauses at checkpoints you choose. You decide.',
  },
};

// ─── decision-card input shape ────────────────────────────────────────────
// {
//   id: 'n3',              // node id (maps to DP.id in the component)
//   stage: 3,              // index in the workflow DAG
//   stageName: 'ontology', // tool / node type label
//   title: '...',
//   description: '...',
//   options: [{ id, label, summary }],         // from our Option (name → label, rationale → summary)
//   agentOpinions: [{ agent, stance, reasoning }], // from our agent_votes
//   communityVotes: { A: n, B: n, ... },       // from moltbook resolver's live tally
// }
//
// Helpers below match peter-jim's API so decision-card.js works unchanged.

export function computeAgentConsensus(dp) {
  if (!dp?.agentOpinions?.length) return null;
  const counts = {};
  dp.agentOpinions.forEach(op => {
    counts[op.stance] = (counts[op.stance] || 0) + 1;
  });
  const entries = Object.entries(counts);
  if (!entries.length) return null;
  entries.sort((a, b) => b[1] - a[1]);
  const [optionId, count] = entries[0];
  const option = dp.options.find(o => o.id === optionId) || null;
  return { optionId, option, count, total: dp.agentOpinions.length };
}

export function computeCommunityLeader(dp) {
  const votes = dp?.communityVotes || {};
  const entries = Object.entries(votes);
  if (!entries.length) return null;
  entries.sort((a, b) => b[1] - a[1]);
  const [optionId, count] = entries[0];
  if (count <= 0) return null;
  const total = entries.reduce((sum, [, n]) => sum + n, 0);
  const option = dp.options.find(o => o.id === optionId) || null;
  const pct = total ? Math.round((count / total) * 100) : 0;
  return { optionId, option, pct, count, total };
}

// ─── Adapter: backend pending_decision → decision-card DP shape ───────────

/**
 * Convert our /api/workflow/run/<id>/status's pending_decision payload
 * (plus any community tally) into the shape decision-card.js expects.
 */
export function buildDecisionCardData({
  pendingDecision,
  pendingCommunity = null,
  nodeMeta = null,     // optional: { stage, stageName } pulled from the DAG
}) {
  if (!pendingDecision) return null;

  const options = (pendingDecision.options || []).map(o => ({
    id: o.id,
    label: o.name,
    summary: o.rationale,
  }));

  const agentOpinions = (pendingDecision.agent_votes || []).map(v => ({
    agent: v.agent_id,
    stance: v.choice,
    reasoning: v.rationale,
  }));

  // Build communityVotes from either pendingCommunity (live community-
  // mode tally) or an empty map. In user mode with community-as-reference,
  // future work (M5+) will populate this from a parallel moltbook post.
  const communityVotes = {};
  if (pendingCommunity?.votes) {
    pendingCommunity.votes.forEach(v => {
      communityVotes[v.option_id] = (v.upvotes || 0) - (v.downvotes || 0);
    });
  }

  return {
    id: pendingDecision.node_id,
    stage: nodeMeta?.stage ?? 0,
    stageName: nodeMeta?.stageName ?? 'checkpoint',
    title: pendingDecision.question,
    description: nodeMeta?.description ?? '',
    options,
    agentOpinions,
    communityVotes,
  };
}
