// Persistent participation config — lives in localStorage so a page
// refresh keeps the user's choices. Single-project scope for now;
// multi-project support can hang a project_id suffix later.

import {
  PARTICIPATION_MODES,
  getDefaultSelectedIds,
} from '../data/decision_points.js';

const STORAGE_KEY = 'loka:participation:v1';

const DEFAULT_CONFIG = {
  mode: PARTICIPATION_MODES.SANDBOX,
  selectedDecisionPoints: [],
  selectedPlanSteps: [2, 5, 6, 8], // Plan-step numbers the user wants to own in User mode.
  communityAsReference: false,  // User mode — also show community votes for reference
};

function read() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return { ...DEFAULT_CONFIG };
    const parsed = JSON.parse(raw);
    return { ...DEFAULT_CONFIG, ...parsed };
  } catch {
    return { ...DEFAULT_CONFIG };
  }
}

function write(cfg) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(cfg));
  } catch {
    /* quota / private-mode — silently drop */
  }
}

export function getConfig() {
  return read();
}

export function setMode(mode) {
  const cfg = read();
  cfg.mode = mode;
  // When switching into USER mode for the first time, pre-pick the defaults.
  if (mode === PARTICIPATION_MODES.USER && cfg.selectedDecisionPoints.length === 0) {
    cfg.selectedDecisionPoints = getDefaultSelectedIds();
  }
  write(cfg);
  return cfg;
}

export function toggleDecisionPoint(dpId) {
  const cfg = read();
  const set = new Set(cfg.selectedDecisionPoints);
  if (set.has(dpId)) set.delete(dpId);
  else set.add(dpId);
  cfg.selectedDecisionPoints = [...set];
  write(cfg);
  return cfg;
}

export function setSelectedDecisionPoints(ids) {
  const cfg = read();
  cfg.selectedDecisionPoints = [...ids];
  write(cfg);
  return cfg;
}

export function setCommunityAsReference(flag) {
  const cfg = read();
  cfg.communityAsReference = !!flag;
  write(cfg);
  return cfg;
}

export function togglePlanStep(stepNumber) {
  const cfg = read();
  const set = new Set(cfg.selectedPlanSteps || []);
  if (set.has(stepNumber)) set.delete(stepNumber);
  else set.add(stepNumber);
  cfg.selectedPlanSteps = [...set].sort((a, b) => a - b);
  write(cfg);
  return cfg;
}

export function setSelectedPlanSteps(stepNumbers) {
  const cfg = read();
  cfg.selectedPlanSteps = [...stepNumbers].sort((a, b) => a - b);
  write(cfg);
  return cfg;
}

// ── Current plan persistence ─────────────────────────────────────────────
// Saved by plan.js once a plan is generated so downstream screens
// (agents.js etc.) can read the 8-step breakdown without re-generating.
const PLAN_STORAGE_KEY = 'loka:currentPlan:v1';

export function setCurrentPlan(plan) {
  try {
    localStorage.setItem(PLAN_STORAGE_KEY, JSON.stringify(plan));
  } catch { /* ignore */ }
  return plan;
}

export function getCurrentPlan() {
  try {
    const raw = localStorage.getItem(PLAN_STORAGE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function resetConfig() {
  write({ ...DEFAULT_CONFIG });
  return read();
}

// ─── DAG cache (added back for backend integration) ─────────────────────
// Keeps the last planned WorkflowDAG in localStorage so navigating away
// from /plan and back doesn't trigger a re-plan. 30-min TTL avoids
// dragging stale DAGs past a backend redeploy (the backend's in-process
// _DAG_CACHE is wiped every restart).
const DAG_KEY    = 'loka:currentDag:v1';
const DAG_TTL_MS = 30 * 60 * 1000;

export function setCurrentDag(dag) {
  try {
    localStorage.setItem(DAG_KEY, JSON.stringify({ _t: Date.now(), dag }));
  } catch {}
  return dag;
}

export function getCurrentDag() {
  try {
    const raw = localStorage.getItem(DAG_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (parsed && parsed._t && parsed.dag) {
      if (Date.now() - parsed._t > DAG_TTL_MS) {
        localStorage.removeItem(DAG_KEY);
        return null;
      }
      return parsed.dag;
    }
    return parsed;
  } catch { return null; }
}

export function clearCurrentDag() {
  try { localStorage.removeItem(DAG_KEY); } catch {}
}

// ── Scenario text + tunables persistence ────────────────────────────────
// The Plan screen needs `scenarioText`, `agentCount`, `maxRounds`,
// `timeHorizon`, `confidenceLevel` to fire `/api/workflow/plan`. Without
// persistence, navigating away and clicking back to Plan loses these
// (closure variables in plan.js) and the request fires with empty
// question → 400 from the backend → user sees "stuck at 0%".
// Same 30-min TTL as DAG_KEY so we don't replay stale config across long
// sessions.
const SCENARIO_KEY = 'loka:currentScenario:v1';
const SCENARIO_TTL_MS = 30 * 60 * 1000;

export function setCurrentScenario({ text, agentCount, maxRounds, timeHorizon, confidenceLevel, scenarioMode, economicModels, docText }) {
  if (!text || !text.trim()) return null;
  const payload = {
    _t: Date.now(),
    text: text.trim(),
    agentCount: typeof agentCount === 'number' ? agentCount : 200,
    maxRounds: typeof maxRounds === 'number' ? maxRounds : 10,
    timeHorizon: timeHorizon || '4w',
    confidenceLevel: typeof confidenceLevel === 'number' ? confidenceLevel : 80,
    // New: scenario_mode ("single" | "dual" | "triple") + the user's
    // chosen economic methodologies. Plan/Run paths read these from
    // localStorage when the user navigates away and back so the same
    // configuration is replayed on /plan.
    scenarioMode: scenarioMode || 'dual',
    economicModels: Array.isArray(economicModels) ? economicModels : [],
    // Optional plain-text content extracted from the user's uploaded
    // file (Scenario page → /api/project/extract-doc-text). Capped at
    // ~30k chars by the backend; we just persist it here so Plan
    // re-hydrates correctly after a refresh.
    docText: typeof docText === 'string' ? docText : '',
  };
  try {
    localStorage.setItem(SCENARIO_KEY, JSON.stringify(payload));
  } catch {}
  return payload;
}

export function getCurrentScenario() {
  try {
    const raw = localStorage.getItem(SCENARIO_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || !parsed.text) return null;
    if (parsed._t && Date.now() - parsed._t > SCENARIO_TTL_MS) {
      localStorage.removeItem(SCENARIO_KEY);
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

export function clearCurrentScenario() {
  try { localStorage.removeItem(SCENARIO_KEY); } catch {}
}

// ── Per-case demo dataset ───────────────────────────────────────────────
// When a visitor clicks a use-case card on the landing page, we stash that
// case's full themed dataset here (scenario text, knowledge-graph nodes,
// report content, headline metrics). The flow screens read it via
// getDemoCase() in their demo fallback path (no projectId) so the whole
// walkthrough — input → KG → report — is themed to that case instead of
// the default Taylor Swift snapshot. Session-scoped: a normal visit never
// sees it, and it clears when the tab closes.
const DEMO_CASE_KEY = 'loka:demoCase:v1';

export function setDemoCase(demoCase) {
  try {
    if (!demoCase) { sessionStorage.removeItem(DEMO_CASE_KEY); return null; }
    sessionStorage.setItem(DEMO_CASE_KEY, JSON.stringify(demoCase));
  } catch {}
  return demoCase;
}

export function getDemoCase() {
  try {
    const raw = sessionStorage.getItem(DEMO_CASE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function clearDemoCase() {
  try { sessionStorage.removeItem(DEMO_CASE_KEY); } catch {}
}

// ── Active run persistence ──────────────────────────────────────────────
// When a run is in flight, we cache its run_id so a page refresh can
// re-attach to the still-running backend job instead of showing the
// 1000-node Taylor Swift mock. Cleared once the run reaches a terminal
// state (completed / failed) or after RUN_TTL_MS as a safety net.
const RUN_KEY = 'loka:activeRun:v1';
const RUN_TTL_MS = 2 * 60 * 60 * 1000; // 2h — enough for slow LLM runs

export function setActiveRun(runId, dag, v2Tier, publishPublic) {
  if (!runId) return;
  try {
    localStorage.setItem(RUN_KEY, JSON.stringify({
      _t: Date.now(),
      runId,
      // We stash the workflow_id too so re-attach can also recover the
      // DAG from the backend cache if needed.
      workflowId: (dag && dag.workflow_id) || null,
      v2Tier,
      publishPublic: publishPublic === true,
    }));
  } catch {}
}

export function getActiveRun() {
  try {
    const raw = localStorage.getItem(RUN_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || !parsed.runId) return null;
    if (parsed._t && Date.now() - parsed._t > RUN_TTL_MS) {
      localStorage.removeItem(RUN_KEY);
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

export function clearActiveRun() {
  try { localStorage.removeItem(RUN_KEY); } catch {}
}

/**
 * Build decision_owner_overrides for /api/workflow/run from the user's
 * mode + selected decision-point nodes. zizi's config uses
 * selectedDecisionPoints (array of node ids).
 */
export function buildOverridesForDag(dag) {
  const cfg = getConfig();
  if (!dag || cfg.mode !== PARTICIPATION_MODES.USER) return {};
  const overrides = {};
  const selected = new Set(cfg.selectedDecisionPoints || cfg.selectedNodeIds || []);
  (dag.nodes || []).forEach(n => {
    if (!n.decision_point) return;
    overrides[n.id] = selected.has(n.id);
  });
  return overrides;
}
