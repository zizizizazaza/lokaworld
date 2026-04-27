// Persistent participation config — lives in localStorage so a page
// refresh keeps the user's choices. Ported from peter-jim's version
// and simplified: no plan-steps (we use backend DAG node ids directly).
//
// Keys stored:
//   loka:participation:v1   — { mode, selectedNodeIds, communityAsReference }
//   loka:currentDag:v1      — last planned WorkflowDAG, so the plan screen
//                             can restore on navigation without re-planning

import { PARTICIPATION_MODES } from '../data/participation_meta.js';

const CONFIG_KEY = 'loka:participation:v1';
const DAG_KEY    = 'loka:currentDag:v1';

const DEFAULT_CONFIG = {
  mode: PARTICIPATION_MODES.SANDBOX,
  // Node ids the user wants to own (user mode). Empty => Manager Agent's
  // user_owns defaults apply.
  selectedNodeIds: [],
  // User mode only: if true, we also show community votes as reference
  // when the decision card opens. (Backend hook for this lands later —
  // M3 currently just renders whatever communityVotes we pass in.)
  communityAsReference: false,
};

function read() {
  try {
    const raw = localStorage.getItem(CONFIG_KEY);
    if (!raw) return { ...DEFAULT_CONFIG };
    return { ...DEFAULT_CONFIG, ...JSON.parse(raw) };
  } catch {
    return { ...DEFAULT_CONFIG };
  }
}

function write(cfg) {
  try {
    localStorage.setItem(CONFIG_KEY, JSON.stringify(cfg));
  } catch { /* quota / private-mode — silently drop */ }
}

export function getConfig() {
  return read();
}

export function setMode(mode) {
  const cfg = read();
  cfg.mode = mode;
  write(cfg);
  return cfg;
}

export function toggleNodeOwnership(nodeId) {
  const cfg = read();
  const set = new Set(cfg.selectedNodeIds);
  if (set.has(nodeId)) set.delete(nodeId);
  else set.add(nodeId);
  cfg.selectedNodeIds = [...set];
  write(cfg);
  return cfg;
}

export function setSelectedNodeIds(ids) {
  const cfg = read();
  cfg.selectedNodeIds = [...ids];
  write(cfg);
  return cfg;
}

export function setCommunityAsReference(flag) {
  const cfg = read();
  cfg.communityAsReference = !!flag;
  write(cfg);
  return cfg;
}

export function resetConfig() {
  write({ ...DEFAULT_CONFIG });
  return read();
}

// ─── Current DAG persistence ─────────────────────────────────────────────
// Cached DAGs expire after DAG_TTL_MS so stale entries from a previous
// backend deploy don't stick around forever (the in-process _DAG_CACHE
// on the backend is wiped on every restart, so a cached workflow_id
// older than the deploy is dead — we'd 404 on /run unless we re-plan).
const DAG_TTL_MS = 30 * 60 * 1000;  // 30 minutes

export function setCurrentDag(dag) {
  try {
    localStorage.setItem(DAG_KEY, JSON.stringify({
      _t: Date.now(),
      dag,
    }));
  } catch {}
  return dag;
}

export function getCurrentDag() {
  try {
    const raw = localStorage.getItem(DAG_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    // Back-compat: older format stored the DAG directly
    if (parsed && parsed._t && parsed.dag) {
      if (Date.now() - parsed._t > DAG_TTL_MS) {
        localStorage.removeItem(DAG_KEY);
        return null;
      }
      return parsed.dag;
    }
    return parsed;  // legacy shape
  } catch { return null; }
}

export function clearCurrentDag() {
  try { localStorage.removeItem(DAG_KEY); } catch {}
}

/**
 * Build the `decision_owner_overrides` map for /api/workflow/run.
 * - In user mode: each node_id in selectedNodeIds maps to true (user owns),
 *   and every other decision-point node maps to false.
 * - In other modes: empty (backend ignores these anyway).
 */
export function buildOverridesForDag(dag, cfg = read()) {
  if (!dag || cfg.mode !== PARTICIPATION_MODES.USER) return {};
  const overrides = {};
  const selected = new Set(cfg.selectedNodeIds);
  dag.nodes.forEach(n => {
    if (!n.decision_point) return;
    overrides[n.id] = selected.has(n.id);
  });
  return overrides;
}
