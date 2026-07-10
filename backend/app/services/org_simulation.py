"""
Org-Simulation — the real multi-agent version of the organization path.

Unlike org_panel (1 analyst per department), this populates each LEAF of the
org tree with N staff-member personas (officials of that department, varied by
role / seniority / lean), surveys them on the scenario, then rolls the results
UP the tree: members → (sub-units) → department → whole organization.

    org_tree + scenario
        → for each leaf: build N staff personas, survey their stance
        → roll up leaf distributions to top-level departments + overall
        → synthesize headline + prediction

Reuses build machinery: survey_engine.run_survey + survey_aggregator. The LLM
call is injectable (`complete_fn`) so it's unit-testable offline.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from .population_models import Demographics, OrgTree, Provenance, SyntheticPersona
    from .survey_engine import Answer, Survey, SurveyQuestion, SurveyResponse, run_survey
    from .survey_aggregator import weighted_choice_distribution
    from . import org_panel
except ImportError:  # standalone (tests)
    from population_models import Demographics, OrgTree, Provenance, SyntheticPersona
    from survey_engine import Answer, Survey, SurveyQuestion, SurveyResponse, run_survey
    from survey_aggregator import weighted_choice_distribution
    import org_panel

CompleteFn = Callable[[str, str], str]
_JSON_ARR_RE = re.compile(r"\[.*\]", re.DOTALL)
STANCE_OPTIONS = ["支持", "中立", "反对"]
DEFAULT_N = 3


def _default_complete() -> CompleteFn:
    try:
        from .llm_adapter import complete
    except ImportError:
        from llm_adapter import complete  # type: ignore
    return complete


# ─────────────────────────────────────────────
# staff persona generation (department members)
# ─────────────────────────────────────────────

def build_department_staff(node, n: int, complete_fn: CompleteFn) -> List[SyntheticPersona]:
    """Generate N distinct staff personas for a department (one LLM call)."""
    mandate = node.mandate or node.name
    system = (f"你为「{node.name}」（职责：{mandate}）生成 {n} 名有差异的在职人员画像："
              "不同职级、不同立场倾向，务实真实。只输出 JSON 数组。")
    user = ('输出 JSON 数组，每项：'
            '{"role":"岗位","seniority":"资历","lean":"立场倾向","narrative":"80字内第一人称自述"}')
    staff: List[SyntheticPersona] = []
    try:
        raw = complete_fn(system, user)
        m = _JSON_ARR_RE.search(raw or "")
        items = json.loads(m.group(0)) if m else []
    except Exception:
        items = []
    for i, it in enumerate(items[:n] if isinstance(items, list) else []):
        it = it if isinstance(it, dict) else {}
        staff.append(SyntheticPersona(
            persona_id=f"{node.node_id}-{i:02d}",
            org_node_id=node.node_id,
            demographics=Demographics(age_band="unknown", gender="unknown",
                                      occupation=it.get("role")),
            narrative=(it.get("narrative")
                       or f"{node.name}的{it.get('role','工作人员')}（{it.get('seniority','')}）"),
            provenance=Provenance(sampled_from=node.node_id, gen_model="org-sim"),
        ))
    # Fallback: if the LLM gave nothing, still create N generic members so the
    # simulation runs (degenerate but not empty).
    while len(staff) < n:
        i = len(staff)
        staff.append(SyntheticPersona(
            persona_id=f"{node.node_id}-{i:02d}", org_node_id=node.node_id,
            demographics=Demographics(age_band="unknown", gender="unknown"),
            narrative=f"{node.name}的工作人员{i}"))
    return staff


# ─────────────────────────────────────────────
# per-leaf simulation
# ─────────────────────────────────────────────

def _stance_survey(scenario: str, node_id: str) -> Survey:
    return Survey(survey_id=f"orgsim-{node_id}", population_id=node_id, questions=[
        SurveyQuestion(qid="stance", type="single_choice",
                       text=f"关于「{scenario}」，作为本部门一员，你的立场是？",
                       options=STANCE_OPTIONS, context=scenario)])


def simulate_leaf(node, scenario: str, n: int, complete_fn: CompleteFn
                  ) -> Tuple[Dict[str, Any], List[SurveyResponse]]:
    staff = build_department_staff(node, n, complete_fn)
    responses = run_survey(_stance_survey(scenario, node.node_id), staff, complete_fn)
    dist = weighted_choice_distribution(responses, "stance", options=STANCE_OPTIONS)
    stance = max(dist, key=dist.get) if dist else None
    views = []
    for r in responses:
        a = next((x for x in r.answers if x.qid == "stance"), None)
        if a:
            views.append({"who": (r.persona_id), "choice": a.choice, "reason": a.reason})
    return ({"node_id": node.node_id, "name": node.name, "n": len(responses),
             "distribution": dist, "stance": stance, "views": views}, responses)


# ─────────────────────────────────────────────
# roll-up
# ─────────────────────────────────────────────

def _top_department(node, by_id: Dict[str, Any]):
    """Walk up to the level-1 node (direct child of the angle_root)."""
    cur = node
    while cur.parent_id and cur.parent_id in by_id and by_id[cur.parent_id].kind != "angle_root":
        cur = by_id[cur.parent_id]
    return cur


def run_org_simulation(scenario: str, org_tree: OrgTree, *, n: int = DEFAULT_N,
                       angle: Optional[str] = None,
                       complete_fn: Optional[CompleteFn] = None) -> Dict[str, Any]:
    """Populate each leaf with N staff, simulate, roll up to departments + overall."""
    fn = complete_fn or _default_complete()
    by_id = {nd.node_id: nd for nd in org_tree.nodes}
    leaves = [l for l in org_tree.leaves() if l.kind != "angle_root"]

    all_responses: List[SurveyResponse] = []
    dept_pool: Dict[str, Dict[str, Any]] = {}   # dept node_id -> {name, responses, leaves}
    for leaf in leaves:
        summary, responses = simulate_leaf(leaf, scenario, n, fn)
        all_responses.extend(responses)
        dept = _top_department(leaf, by_id)
        slot = dept_pool.setdefault(dept.node_id, {"department": dept.name,
                                                    "node_id": dept.node_id,
                                                    "responses": [], "leaves": []})
        slot["responses"].extend(responses)
        slot["leaves"].append(summary)

    departments = []
    for slot in dept_pool.values():
        dist = weighted_choice_distribution(slot["responses"], "stance", options=STANCE_OPTIONS)
        departments.append({
            "department": slot["department"], "node_id": slot["node_id"],
            "n": len(slot["responses"]),
            "distribution": dist,
            "stance": max(dist, key=dist.get) if dist else None,
            "leaves": slot["leaves"],
        })

    overall_dist = weighted_choice_distribution(all_responses, "stance", options=STANCE_OPTIONS)
    overall = {"n_total": len(all_responses), "distribution": overall_dist,
               "stance": max(overall_dist, key=overall_dist.get) if overall_dist else None}

    # Synthesis reuses org_panel: feed each department's stance as a "perspective".
    dept_summaries = [{"department": d["department"], "mandate": "",
                       "perspective": f"{d['stance']}（{d['distribution']}）",
                       "impacts": [], "risks": [], "assessment": d["stance"],
                       "confidence": None} for d in departments]
    synth = org_panel.synthesize_report(scenario, angle, dept_summaries, fn)

    return {"scenario": scenario, "angle": angle, "n_per_leaf": n,
            "departments": departments, "overall": overall, **synth}
