"""
Org-Panel analysis (the beyond-Aaru differentiator).

Aaru simulates demographic *people*. This module simulates an *organization*:
each department node analyzes a scenario ONLY from its own mandate, then a
synthesis pass aggregates the perspectives into a professional multi-dimensional
report with a machine-readable prediction block (benchmarkable against reality —
e.g. Qatar World Cup, which already happened).

    scenario + org_tree
        → analyze_departments   (one analyst agent per department, from mandate)
        → synthesize_report      (chief-analyst aggregation + net assessment)
        → {dimensions, cross_cutting, headline, prediction}

The LLM call is injectable (`complete_fn`) so it's unit-testable offline; the
default uses the LLM adapter.
"""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable, Dict, List, Optional

try:
    from .population_models import OrgTree
except ImportError:  # standalone (tests)
    from population_models import OrgTree

CompleteFn = Callable[[str, str], str]
_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def _default_complete() -> CompleteFn:
    try:
        from .llm_adapter import complete
    except ImportError:
        from llm_adapter import complete  # type: ignore
    return complete


def _parse(raw: str) -> Dict[str, Any]:
    m = _JSON_RE.search(raw or "")
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except (ValueError, TypeError):
        return {}


# ─────────────────────────────────────────────
# 1. per-department analysis
# ─────────────────────────────────────────────

def _dept_nodes(org_tree: OrgTree) -> List:
    return [n for n in org_tree.nodes if n.kind != "angle_root"]


def analyze_department(node, scenario: str, complete_fn: CompleteFn, lang: str = "zh") -> Dict[str, Any]:
    mandate = node.mandate or node.name
    if lang == "en":
        system = (
            f"You are the {node.name} department. Mandate: {mandate}.\n"
            "Analyze the scenario's impact ONLY from your department's mandate and viewpoint; "
            "do not comment on matters outside it. Be concrete, professional, and quantify where "
            "possible. Respond ONLY with JSON, every value in English."
        )
        if node.stance_hint:
            system += f" Your prior lean: {node.stance_hint}."
        user = (
            f"Scenario: {scenario}\nOutput JSON:\n"
            '{"perspective":"one-line stance",'
            '"impacts":[{"aspect":"","direction":"positive/negative/neutral","magnitude":"quantify if possible","rationale":""}],'
            '"risks":[""],"assessment":"department assessment (<=100 words)","confidence":0}'
        )
    else:
        system = (
            f"你是一个组织中的部门：{node.name}。你的职责范围：{mandate}。\n"
            "请【只从本部门的职责与视角】分析给定情景对你部门相关领域的影响，"
            "不要越界评论其他部门的事。务实、专业、尽量量化。只输出 JSON。"
        )
        if node.stance_hint:
            system += f" 你的既有立场倾向：{node.stance_hint}。"
        user = (
            f"情景：{scenario}\n输出 JSON：\n"
            '{"perspective":"本部门一句话立场",'
            '"impacts":[{"aspect":"","direction":"正/负/中性","magnitude":"尽量量化","rationale":""}],'
            '"risks":[""],"assessment":"本部门综合判断(100字内)","confidence":0}'
        )
    obj = {}
    try:
        obj = _parse(complete_fn(system, user))
    except Exception:
        obj = {}
    conf = obj.get("confidence")
    return {
        "node_id": node.node_id,
        "department": node.name,
        "mandate": mandate,
        "perspective": obj.get("perspective", ""),
        "impacts": obj.get("impacts") or [],
        "risks": obj.get("risks") or [],
        "assessment": obj.get("assessment", ""),
        "confidence": float(conf) if isinstance(conf, (int, float)) else None,
    }


def _dept_net(r: Dict[str, Any]) -> str:
    """Coarse per-department direction from its impact list (for streaming; zh/en)."""
    pos = neg = 0
    for imp in r.get("impacts", []):
        d = str(imp.get("direction", "")).lower()
        pos += ("正" in d) or ("pos" in d)
        neg += ("负" in d) or ("neg" in d)
    return "positive" if pos > neg else "negative" if neg > pos else "mixed"


def analyze_departments(scenario: str, org_tree: OrgTree, complete_fn: CompleteFn,
                        *, max_workers: int = 8, progress_cb=None, lang: str = "zh") -> List[Dict[str, Any]]:
    nodes = _dept_nodes(org_tree)
    if not nodes:
        return []
    results: List[Optional[Dict[str, Any]]] = [None] * len(nodes)
    with ThreadPoolExecutor(max_workers=max(1, min(max_workers, len(nodes)))) as pool:
        fut_to_i = {pool.submit(analyze_department, n, scenario, complete_fn, lang): i
                    for i, n in enumerate(nodes)}
        for fut in as_completed(fut_to_i):
            i = fut_to_i[fut]
            r = fut.result()
            results[i] = r
            if progress_cb:
                progress_cb({"type": "analysis", "department": r.get("department", ""),
                             "perspective": r.get("perspective") or r.get("assessment") or "",
                             "net": _dept_net(r)})
    return [r for r in results if r is not None]


# ─────────────────────────────────────────────
# 2. synthesis
# ─────────────────────────────────────────────

def synthesize_report(scenario: str, angle: Optional[str],
                      dept_analyses: List[Dict[str, Any]],
                      complete_fn: CompleteFn, lang: str = "zh") -> Dict[str, Any]:
    if lang == "en":
        system = (
            "You are the chief analyst. Below are per-department analyses, each from its own "
            "mandate. Synthesize a professional, multi-dimensional impact assessment covering all "
            "key aspects: name the cross-department trade-offs and tensions, give a net assessment "
            "(positive/mixed/negative) and overall confidence, and emit a machine-readable "
            "prediction block. Respond ONLY with JSON, every value in English."
        )
        user = (
            f"Scenario: {scenario}\nDepartment analyses: {json.dumps(dept_analyses, ensure_ascii=False)}\n"
            "Output JSON:\n"
            '{"cross_cutting":"cross-department synthesis (<=200 words)",'
            '"headline":{"summary":"one-line summary","net_assessment":"positive|mixed|negative","confidence":0},'
            '"prediction":{"direction":"","point_estimate":null,"unit":null,"ci_80":null,'
            '"confidence":0,"rationale":""}}'
        )
    else:
        system = (
            "你是首席分析师。下面是各部门从各自职责给出的分析。请综合成一份专业、"
            "多维度、覆盖所有关键方面的影响评估：指出跨部门的权衡与矛盾，给出净研判"
            "(positive/mixed/negative)与整体置信度，并输出一个机读 prediction 块。只输出 JSON。"
        )
        user = (
            f"情景：{scenario}\n各部门分析：{json.dumps(dept_analyses, ensure_ascii=False)}\n"
            "输出 JSON：\n"
            '{"cross_cutting":"跨部门权衡与综合研判(<=200字)",'
            '"headline":{"summary":"一句话总结","net_assessment":"positive|mixed|negative","confidence":0},'
            '"prediction":{"direction":"","point_estimate":null,"unit":null,"ci_80":null,'
            '"confidence":0,"rationale":""}}'
        )
    obj = {}
    try:
        obj = _parse(complete_fn(system, user))
    except Exception:
        obj = {}

    headline = obj.get("headline") or {}
    if not headline.get("net_assessment"):
        # fallback net assessment from department impact directions (zh/en)
        pos = neg = 0
        for d in dept_analyses:
            for imp in d.get("impacts", []):
                dirn = str(imp.get("direction", "")).lower()
                pos += ("正" in dirn) or ("pos" in dirn)
                neg += ("负" in dirn) or ("neg" in dirn)
        summary = (f"Synthesis of {len(dept_analyses)} department views" if lang == "en"
                   else f"综合 {len(dept_analyses)} 个部门视角")
        headline = {"summary": summary,
                    "net_assessment": "positive" if pos > neg else "negative" if neg > pos else "mixed",
                    "confidence": 0.5}
    return {
        "cross_cutting": obj.get("cross_cutting", ""),
        "headline": headline,
        "prediction": obj.get("prediction") or {},
    }


# ─────────────────────────────────────────────
# 3. orchestrate
# ─────────────────────────────────────────────

def run_org_panel(scenario: str, org_tree: OrgTree, *, angle: Optional[str] = None,
                  complete_fn: Optional[CompleteFn] = None, progress_cb=None,
                  lang: str = "zh") -> Dict[str, Any]:
    """
    Full org-panel run: per-department analysis → synthesis → report dict.
    `progress_cb(event)` streams readable progress: {"type":"start"} →
    {"type":"analysis", department, perspective, net} per dept →
    {"type":"synthesis"} before the chief-analyst pass. `lang` ('zh'|'en')
    picks the report language.
    """
    fn = complete_fn or _default_complete()
    if progress_cb:
        progress_cb({"type": "start", "departments": len(_dept_nodes(org_tree))})
    dimensions = analyze_departments(scenario, org_tree, fn, progress_cb=progress_cb, lang=lang)
    if progress_cb:
        progress_cb({"type": "synthesis"})
    synth = synthesize_report(scenario, angle, dimensions, fn, lang=lang)
    return {"scenario": scenario, "angle": angle,
            "dimensions": dimensions, **synth}
