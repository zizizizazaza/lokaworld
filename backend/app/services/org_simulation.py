"""
Org-Simulation — real multi-agent organization simulation with per-level synthesis.

    org_tree + scenario
      - LEAF node        : build N staff personas → survey their stance → distribution
      - non-leaf node    : a "负责人/head" agent reads its children's results + its
                           own mandate → this node's position (weighs, can differ
                           from the children — leadership synthesis, not averaging)
      - root             : top synthesis = the whole organization's position

Bottom-up: 成员 → 子架构 → 部门 → 顶层. Each node is bounded to its own mandate +
only sees its own subtree (no cross-boundary "瞎分析"). LLM call injectable.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from .population_models import Demographics, OrgTree, Provenance, SyntheticPersona
    from .survey_engine import Survey, SurveyQuestion, SurveyResponse, run_survey
    from .survey_aggregator import weighted_choice_distribution
except ImportError:  # standalone (tests)
    from population_models import Demographics, OrgTree, Provenance, SyntheticPersona
    from survey_engine import Survey, SurveyQuestion, SurveyResponse, run_survey
    from survey_aggregator import weighted_choice_distribution

CompleteFn = Callable[[str, str], str]
_JSON_ARR_RE = re.compile(r"\[.*\]", re.DOTALL)
_JSON_OBJ_RE = re.compile(r"\{.*\}", re.DOTALL)
STANCE_OPTIONS = ["支持", "中立", "反对"]
DEFAULT_N = 3


def _default_complete() -> CompleteFn:
    try:
        from .llm_adapter import complete
    except ImportError:
        from llm_adapter import complete  # type: ignore
    return complete


def _stance_to_net(stance: Optional[str]) -> str:
    return {"支持": "positive", "反对": "negative"}.get(stance, "mixed")


# ─────────────── leaf: N staff personas simulate ───────────────

# Deterministic diversity skeleton. N personas from one free-form prompt are
# near-clones of the same LLM prior — voting them is one call plus noise. The
# skeleton forces each slot onto a distinct (seniority × risk appetite) cell,
# so disagreement inside a department comes from real, stated differences.
_DIVERSITY_AXES = [
    {"seniority": "资深（15年以上，见过失败案例）", "risk": "保守，先问下行风险"},
    {"seniority": "中层（负责落地执行）",           "risk": "务实，关心可操作性"},
    {"seniority": "新人（入职1-3年，视角新）",       "risk": "积极，倾向抓住机会"},
    {"seniority": "资深（部门元老，握有话语权）",     "risk": "激进，敢于下重注"},
    {"seniority": "中层（跨部门协调背景）",           "risk": "中性，看证据说话"},
    {"seniority": "外聘顾问（行业老兵）",             "risk": "保守，警惕机构惯性"},
]


def _skeleton(n: int) -> List[Dict[str, str]]:
    return [_DIVERSITY_AXES[i % len(_DIVERSITY_AXES)] for i in range(n)]


def build_department_staff(node, n: int, complete_fn: CompleteFn) -> List[SyntheticPersona]:
    """Generate N staff personas for a department, one per diversity-skeleton slot."""
    mandate = node.mandate or node.name
    skeleton = _skeleton(n)
    skel_txt = "\n".join(f"{i+1}. 资历：{s['seniority']}；风险偏好：{s['risk']}"
                         for i, s in enumerate(skeleton))
    system = (f"你为「{node.name}」（职责：{mandate}）生成 {n} 名在职人员画像。"
              f"每人必须严格对应下面骨架的一条（顺序一致），画像间的差异要真实可信：\n{skel_txt}\n"
              "只输出 JSON 数组。")
    user = ('输出 JSON 数组，每项：'
            '{"role":"岗位","seniority":"资历","lean":"立场倾向","narrative":"80字内第一人称自述，'
            '要体现该条骨架的资历与风险偏好"}')
    staff: List[SyntheticPersona] = []
    try:
        m = _JSON_ARR_RE.search(complete_fn(system, user) or "")
        items = json.loads(m.group(0)) if m else []
    except Exception:
        items = []
    for i, it in enumerate(items[:n] if isinstance(items, list) else []):
        it = it if isinstance(it, dict) else {}
        sk = skeleton[i]
        narrative = it.get("narrative") or f"{node.name}的{it.get('role','工作人员')}（{it.get('seniority','')}）"
        # make the skeleton traits part of the persona the survey actually sees,
        # even when the LLM's narrative under-specifies them
        narrative += f"（{sk['seniority']}；{sk['risk']}）"
        staff.append(SyntheticPersona(
            persona_id=f"{node.node_id}-{i:02d}", org_node_id=node.node_id,
            demographics=Demographics(age_band="unknown", gender="unknown",
                                      occupation=it.get("role")),
            narrative=narrative,
            provenance=Provenance(sampled_from=node.node_id, gen_model="org-sim")))
    while len(staff) < n:  # fallback so the sim never runs empty — still diverse
        i = len(staff)
        sk = skeleton[i]
        staff.append(SyntheticPersona(
            persona_id=f"{node.node_id}-{i:02d}", org_node_id=node.node_id,
            demographics=Demographics(age_band="unknown", gender="unknown"),
            narrative=f"{node.name}的工作人员{i}（{sk['seniority']}；{sk['risk']}）"))
    return staff


def _stance_survey(scenario: str, node_id: str) -> Survey:
    return Survey(survey_id=f"orgsim-{node_id}", population_id=node_id, questions=[
        SurveyQuestion(qid="stance", type="single_choice",
                       text=f"关于「{scenario}」，作为本部门一员，你的立场是？",
                       options=STANCE_OPTIONS, context=scenario)])


def simulate_leaf(node, scenario: str, n: int, complete_fn: CompleteFn) -> Dict[str, Any]:
    staff = build_department_staff(node, n, complete_fn)
    responses = run_survey(_stance_survey(scenario, node.node_id), staff, complete_fn)
    dist = weighted_choice_distribution(responses, "stance", options=STANCE_OPTIONS)
    views = []
    for r in responses:
        a = next((x for x in r.answers if x.qid == "stance"), None)
        if a:
            views.append({"who": r.persona_id, "choice": a.choice, "reason": a.reason})
    return {"node_id": node.node_id, "name": node.name, "kind": "leaf", "n": len(responses),
            "distribution": dist, "stance": max(dist, key=dist.get) if dist else None,
            "views": views}


# ─────────────── non-leaf: head synthesis ───────────────

def synthesize_node(node, child_results: List[Dict[str, Any]], scenario: str,
                    complete_fn: CompleteFn) -> Dict[str, Any]:
    mandate = node.mandate or node.name
    briefs = [{"name": c["name"], "stance": c.get("stance"),
               "detail": c.get("distribution") or c.get("rationale")} for c in child_results]
    system = (f"你是「{node.name}」的负责人。职责：{mandate}。下面是你下级单位/成员的结论。"
              "请综合成本单位的立场——你要权衡，可与个别下级不同。只输出 JSON。")
    user = (f"情景：{scenario}\n下级结论：{json.dumps(briefs, ensure_ascii=False)}\n"
            '输出 JSON：{"stance":"支持/中立/反对","rationale":"<=60字","confidence":0}')
    obj = {}
    try:
        m = _JSON_OBJ_RE.search(complete_fn(system, user) or "")
        obj = json.loads(m.group(0)) if m else {}
    except Exception:
        obj = {}
    stance = obj.get("stance")
    if stance not in STANCE_OPTIONS:   # fallback: majority of children
        c = Counter(x.get("stance") for x in child_results if x.get("stance") in STANCE_OPTIONS)
        stance = c.most_common(1)[0][0] if c else None
    conf = obj.get("confidence")
    return {"node_id": node.node_id, "name": node.name, "kind": "synthesis",
            "stance": stance, "rationale": obj.get("rationale", ""),
            "confidence": float(conf) if isinstance(conf, (int, float)) else None,
            "children": child_results}


def _sim_node(node, org_tree: OrgTree, scenario: str, n: int, complete_fn: CompleteFn,
              progress_cb=None) -> Dict[str, Any]:
    children = org_tree.children_of(node.node_id)
    if not children:
        r = simulate_leaf(node, scenario, n, complete_fn)
        if progress_cb:
            progress_cb({"type": "leaf", "name": node.name, "stance": r["stance"],
                         "distribution": r["distribution"]})
        return r
    child_results = [_sim_node(c, org_tree, scenario, n, complete_fn, progress_cb)
                     for c in children]
    r = synthesize_node(node, child_results, scenario, complete_fn)
    if progress_cb and node.kind != "angle_root":
        progress_cb({"type": "synthesis", "name": node.name, "stance": r.get("stance")})
    return r


def run_org_simulation(scenario: str, org_tree: OrgTree, *, n: int = DEFAULT_N,
                       angle: Optional[str] = None,
                       complete_fn: Optional[CompleteFn] = None,
                       progress_cb=None) -> Dict[str, Any]:
    """
    Recursive bottom-up sim: leaves simulate, every upper level synthesizes.
    `progress_cb(event: dict)` is called as each department/level finishes, so
    the caller (e.g. an SSE endpoint) can stream the simulation process.
    """
    fn = complete_fn or _default_complete()
    roots = ([nd for nd in org_tree.nodes if nd.kind == "angle_root"]
             or [nd for nd in org_tree.nodes if nd.parent_id is None])
    if not roots:
        return {"scenario": scenario, "angle": angle, "n_per_leaf": n,
                "departments": [], "overall": {}, "headline": {}, "prediction": {}}
    leaf_total = len([l for l in org_tree.leaves() if l.kind != "angle_root"])
    if progress_cb:
        progress_cb({"type": "start", "leaves": leaf_total, "n_per_leaf": n})
    root_result = _sim_node(roots[0], org_tree, scenario, n, fn, progress_cb)
    departments = root_result.get("children", [])   # level-1 nodes
    stance = root_result.get("stance")
    conf = root_result.get("confidence")
    return {
        "scenario": scenario, "angle": angle, "n_per_leaf": n,
        "departments": departments,
        "overall": {"stance": stance, "rationale": root_result.get("rationale", ""),
                    "confidence": conf},
        "headline": {"summary": root_result.get("rationale", ""),
                     "net_assessment": _stance_to_net(stance), "confidence": conf},
        "prediction": {"direction": stance, "confidence": conf or 0,
                       "rationale": root_result.get("rationale", "")},
        "tree": root_result,
    }
