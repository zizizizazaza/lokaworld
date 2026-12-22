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
# 0. shared fact base
# ─────────────────────────────────────────────
# Without this, every department "estimates" the same numbers from the same
# LLM prior and the apparent cross-department agreement is an illusion.
# The fact sheet makes the common ground explicit — real search data when a
# DeepSeek Search key is present, otherwise the model's own base rates clearly labelled
# as unverified — so disagreement comes from perspective, not data gaps.

def build_fact_sheet(scenario: str, complete_fn: CompleteFn, lang: str = "zh",
                     search_results: Optional[List[Dict[str, Any]]] = None) -> str:
    snippets = ""
    if search_results:
        lines = []
        for r in search_results[:8]:
            lines.append(f"- {r.get('title', '')}: {str(r.get('content', ''))[:300]} "
                         f"[{r.get('url', '')}]")
        snippets = "\n".join(lines)
    if lang == "en":
        system = (
            "You are a research assistant preparing a SHARED FACT SHEET that every department "
            "analyst will receive before analyzing a scenario. List 5-10 quantitative INPUT "
            "facts: capacities, official targets/plans, ticket/booking/registration data, "
            "historical analogies with numbers, base rates, key dates/prices.\n"
            "HARD RULES:\n"
            "1. NEVER include an estimate or forecast of the quantity the scenario asks about — "
            "that would anchor every analyst to one number and defeat the panel. Inputs only.\n"
            "2. One line per fact, ending with its source in parentheses — use the provided "
            "search snippets' URLs when they support a fact. Without snippet support, include "
            "ONLY widely reported official figures you are highly confident of, marked "
            "(unverified — treat as weak evidence). If unsure, omit: 4 solid facts beat 10 shaky ones.\n"
            "Facts only, no analysis, no conclusions. Plain text lines, no JSON."
        )
        user = (f"Scenario: {scenario}\n"
                + (f"Search snippets:\n{snippets}\n" if snippets else "")
                + "Write the fact sheet now.")
    else:
        system = (
            "你是研究助理，为所有部门分析员准备一份【共享事实清单】。列 5-10 条量化【输入项】："
            "容量/承载力、官方目标/规划、票务/预订/报名数据、带数字的历史类比、基准率、关键日期/价格。\n"
            "硬性规则：\n"
            "1. 绝对不要给出情景所问目标量本身的估计或预测——那会把所有分析员锚到同一个数字上，"
            "让专家组失去意义。只给输入项。\n"
            "2. 每条一行，行尾括号标注来源——有检索片段支持的用其 URL；没有检索支持时，"
            "只写你高度确信的、被广泛报道的官方数字，并标注（未经验证——按弱证据对待）。"
            "拿不准就不写：4 条扎实的事实胜过 10 条飘的。\n"
            "只给事实，不给分析和结论。输出纯文本行，不要 JSON。"
        )
        user = (f"情景：{scenario}\n"
                + (f"检索片段：\n{snippets}\n" if snippets else "")
                + "现在输出事实清单。")
    try:
        text = (complete_fn(system, user) or "").strip()
    except Exception:
        text = ""
    return text


def gather_shared_facts(scenario: str, complete_fn: CompleteFn, lang: str = "zh") -> str:
    """Use DeepSeek results when search is enabled."""
    results: List[Dict[str, Any]] = []
    try:
        try:
            from .web_search import search as _search
        except ImportError:
            from web_search import search as _search  # type: ignore
        payload = _search(scenario, max_results=5, stage="panel-facts") or {}
        results = payload.get("results") or []
    except Exception:
        results = []
    return build_fact_sheet(scenario, complete_fn, lang, search_results=results)


# ─────────────────────────────────────────────
# 1. per-department analysis
# ─────────────────────────────────────────────

def _dept_nodes(org_tree: OrgTree) -> List:
    return [n for n in org_tree.nodes if n.kind != "angle_root"]


def _facts_block(facts: Optional[str], lang: str) -> str:
    if not facts:
        return ""
    if lang == "en":
        return ("\nShared INPUT facts (identical for every department — capacities, official "
                "targets, precedents). Ground your reasoning in them, but the judgment is "
                "YOURS: weigh facts marked unverified as weak evidence, and never treat the "
                f"fact sheet itself as a forecast:\n{facts}\n")
    return ("\n共享输入事实（所有部门拿到的完全相同——容量、官方目标、历史先例）。"
            "用它们打底，但判断是你自己的：标注了未经验证的按弱证据对待，"
            f"绝不要把事实清单本身当成预测结论：\n{facts}\n")


def analyze_department(node, scenario: str, complete_fn: CompleteFn, lang: str = "zh",
                       facts: Optional[str] = None) -> Dict[str, Any]:
    # en runs use the English node name/mandate (templates are bilingual) so an
    # English report doesn't ship Chinese department headings.
    name = node.display_name(lang) if hasattr(node, "display_name") else node.name
    mandate = ((node.display_mandate(lang) if hasattr(node, "display_mandate") else node.mandate)
               or name)
    if lang == "en":
        system = (
            f"You are the {name} department. Mandate: {mandate}.\n"
            "Analyze the scenario's impact ONLY from your department's mandate and viewpoint; "
            "do not comment on matters outside it. Be concrete, professional, and quantify where "
            "possible. Respond ONLY with JSON, every value in English."
        )
        if node.stance_hint:
            system += f" Your prior lean: {node.stance_hint}."
        user = (
            f"Scenario: {scenario}\n{_facts_block(facts, lang)}Output JSON:\n"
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
            f"情景：{scenario}\n{_facts_block(facts, lang)}输出 JSON：\n"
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
        "department": name,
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
                        *, max_workers: int = 8, progress_cb=None, lang: str = "zh",
                        facts: Optional[str] = None) -> List[Dict[str, Any]]:
    nodes = _dept_nodes(org_tree)
    if not nodes:
        return []
    results: List[Optional[Dict[str, Any]]] = [None] * len(nodes)
    with ThreadPoolExecutor(max_workers=max(1, min(max_workers, len(nodes)))) as pool:
        fut_to_i = {pool.submit(analyze_department, n, scenario, complete_fn, lang, facts): i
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
# 1.5 cross-department hearing (one revision round)
# ─────────────────────────────────────────────
# Independent parallel analyses are an ensemble, not a simulation — departments
# never see each other. The hearing gives each department whose conclusion
# conflicts with others ONE look at the strongest opposing analyses, and a
# chance to revise or explicitly defend. Concessions and hold-outs are the
# information a plain ensemble can't produce. Cost: at most one extra call per
# conflicted department; skipped entirely when everyone already agrees.

def _brief(r: Dict[str, Any]) -> Dict[str, Any]:
    return {"department": r.get("department"), "perspective": r.get("perspective"),
            "assessment": r.get("assessment"), "net": _dept_net(r),
            "confidence": r.get("confidence")}


def revise_department(prior: Dict[str, Any], opposing: List[Dict[str, Any]], scenario: str,
                      complete_fn: CompleteFn, lang: str = "zh") -> Dict[str, Any]:
    if lang == "en":
        system = (
            f"You are the {prior.get('department')} department in a cross-department hearing. "
            "You have already submitted an analysis; below are analyses from departments whose "
            "conclusions CONFLICT with yours. Re-examine your position: you may hold, partially "
            "concede, or revise — but ONLY if their facts or logic actually persuade you. Never "
            "soften your view just to harmonize. Stay strictly within your own mandate. "
            "Respond ONLY with JSON in the same schema as before, plus a revision_note."
        )
        user = (
            f"Scenario: {scenario}\nYour prior analysis: {json.dumps(prior, ensure_ascii=False)}\n"
            f"Conflicting analyses: {json.dumps(opposing, ensure_ascii=False)}\n"
            "Output JSON:\n"
            '{"perspective":"one-line stance","impacts":[{"aspect":"","direction":"positive/negative/neutral","magnitude":"","rationale":""}],'
            '"risks":[""],"assessment":"<=100 words","confidence":0,'
            '"revision_note":"what you changed and why — or why you hold"}'
        )
    else:
        system = (
            f"你是「{prior.get('department')}」，正在参加跨部门听证。你已提交过一份分析；"
            "下面是与你结论【冲突】的其他部门的分析。请重新审视你的判断：可以坚持、部分让步或修正——"
            "但只有对方的事实或逻辑真正说服你时才改，绝不为了和谐而附和。仍然只从本部门职责发言。"
            "只输出 JSON，schema 与之前相同，外加 revision_note。"
        )
        user = (
            f"情景：{scenario}\n你此前的分析：{json.dumps(prior, ensure_ascii=False)}\n"
            f"冲突方分析：{json.dumps(opposing, ensure_ascii=False)}\n"
            "输出 JSON：\n"
            '{"perspective":"本部门一句话立场","impacts":[{"aspect":"","direction":"正/负/中性","magnitude":"","rationale":""}],'
            '"risks":[""],"assessment":"本部门综合判断(100字内)","confidence":0,'
            '"revision_note":"改了什么、为什么改——或为什么坚持"}'
        )
    obj = {}
    try:
        obj = _parse(complete_fn(system, user))
    except Exception:
        obj = {}
    if not obj.get("assessment") and not obj.get("perspective"):
        return prior  # unusable revision — keep the original
    conf = obj.get("confidence")
    # "revised" means the position actually MOVED — a department that heard
    # the opposition and held its ground is not a revision, and the process
    # view should not claim it was.
    changed = bool(
        (obj.get("perspective") and obj.get("perspective") != prior.get("perspective"))
        or (obj.get("assessment") and obj.get("assessment") != prior.get("assessment"))
    )
    revised = dict(prior)
    revised.update({
        "perspective": obj.get("perspective") or prior.get("perspective", ""),
        "impacts": obj.get("impacts") or prior.get("impacts") or [],
        "risks": obj.get("risks") or prior.get("risks") or [],
        "assessment": obj.get("assessment") or prior.get("assessment", ""),
        "confidence": float(conf) if isinstance(conf, (int, float)) else prior.get("confidence"),
        "revised": changed,
        "revision_note": obj.get("revision_note", ""),
    })
    return revised


def hearing_round(scenario: str, dept_analyses: List[Dict[str, Any]], complete_fn: CompleteFn,
                  *, max_workers: int = 8, progress_cb=None, lang: str = "zh",
                  max_opposing: int = 2) -> List[Dict[str, Any]]:
    """One revision round — ONLY for strict positive-vs-negative opposition.

    "mixed" does not count as a conflict: most departments have mixed impact
    lists, so treating any net difference as a conflict turns the hearing into
    a full second pass for every department — doubling cost and, worse,
    homogenizing the panel toward consensus (the exact groupthink the hearing
    exists to interrogate). A department is heard only when another department
    concluded the OPPOSITE direction.
    """
    nets = [_dept_net(r) for r in dept_analyses]
    if not ({"positive", "negative"} <= set(nets)):
        return dept_analyses   # no strict opposition anywhere — nothing to hear
    results = list(dept_analyses)

    def _oppose(i: int) -> List[Dict[str, Any]]:
        others = [(j, r) for j, r in enumerate(dept_analyses)
                  if j != i and {nets[j], nets[i]} == {"positive", "negative"}]
        others.sort(key=lambda t: -(t[1].get("confidence") or 0))
        return [_brief(r) for _, r in others[:max_opposing]]

    conflicted = [i for i in range(len(dept_analyses)) if _oppose(i)]
    with ThreadPoolExecutor(max_workers=max(1, min(max_workers, len(conflicted) or 1))) as pool:
        fut_to_i = {pool.submit(revise_department, dept_analyses[i], _oppose(i),
                                scenario, complete_fn, lang): i for i in conflicted}
        for fut in as_completed(fut_to_i):
            i = fut_to_i[fut]
            r = fut.result()
            results[i] = r
            if progress_cb:
                progress_cb({"type": "hearing", "department": r.get("department", ""),
                             "revised": bool(r.get("revised")),
                             "note": r.get("revision_note", "")})
    return results


# ─────────────────────────────────────────────
# 2. synthesis
# ─────────────────────────────────────────────

def synthesize_report(scenario: str, angle: Optional[str],
                      dept_analyses: List[Dict[str, Any]],
                      complete_fn: CompleteFn, lang: str = "zh") -> Dict[str, Any]:
    if lang == "en":
        system = (
            "You are the chief analyst writing an institutional-grade assessment (think a sell-side "
            "research note or a McKinsey memo). Below are per-department analyses, each written "
            "strictly from its own mandate. Synthesize them:\n"
            "- executive_summary: 120-200 words, standalone. State the verdict up front, then the "
            "2-3 decisive drivers WITH numbers taken from the department analyses, then the main "
            "risk to the call, then what evidence would change your mind.\n"
            "- key_findings: 3-5 crisp bullets, each a specific, quantified finding attributed to "
            "the department(s) it came from — not generic statements.\n"
            "- cross_cutting: <=200 words naming the cross-department trade-offs and tensions "
            "(where departments disagree, say who and why, and how you resolved it).\n"
            "- headline: a single sentence + net_assessment (positive|mixed|negative) + confidence.\n"
            "- prediction: machine-readable; rationale must cite the drivers behind the number.\n"
            "ANCHOR DISCIPLINE: identify the strongest external anchor in the analyses (official "
            "target/plan, ticket/booking data, closest historical analogy). If your point_estimate "
            "deviates from that anchor by more than ~20%, the rationale MUST name the specific "
            "binding constraint that justifies the gap (e.g. hard capacity limit with numbers). "
            "Never apply a generic contrarian discount to official figures.\n"
            "Never pad; every sentence must carry information. Respond ONLY with JSON, every value "
            "in English."
        )
        user = (
            f"Scenario: {scenario}\nDepartment analyses: {json.dumps(dept_analyses, ensure_ascii=False)}\n"
            "Output JSON:\n"
            '{"executive_summary":"120-200 word executive summary",'
            '"key_findings":["quantified finding (source department)"],'
            '"cross_cutting":"cross-department synthesis (<=200 words)",'
            '"headline":{"summary":"one-line summary","net_assessment":"positive|mixed|negative","confidence":0},'
            '"prediction":{"direction":"","point_estimate":null,"unit":null,"ci_80":null,'
            '"confidence":0,"rationale":""}}'
        )
    else:
        system = (
            "你是首席分析师，要产出一份机构级研判（对标券商研报/咨询公司备忘录的水准）。"
            "下面是各部门严格从自身职责给出的分析。请综合成：\n"
            "- executive_summary：120-200字，可独立成文。先给结论，再给2-3个决定性驱动因素"
            "（必须引用各部门分析中的具体数字），然后是对结论威胁最大的风险，最后说明什么"
            "证据会让你改变判断。\n"
            "- key_findings：3-5条要点，每条都是具体、量化、可溯源到部门的发现，不要空话。\n"
            "- cross_cutting：<=200字，指出跨部门的权衡与矛盾（哪些部门观点冲突、为什么、"
            "你如何裁决）。\n"
            "- headline：一句话总结 + 净研判(positive|mixed|negative) + 置信度。\n"
            "- prediction：机读预测块，rationale 必须说明数字背后的驱动因素。\n"
            "锚点纪律：先找出各部门分析中最强的外部锚（官方目标/规划、票务/预订数据、"
            "最接近的历史类比）。你的 point_estimate 偏离该锚超过约 20% 时，rationale 必须"
            "点名造成缺口的具体硬约束（比如带数字的容量上限），禁止对官方数字做无依据的"
            "逆向折扣。\n"
            "禁止凑字数，每句话都要有信息量。只输出 JSON。"
        )
        user = (
            f"情景：{scenario}\n各部门分析：{json.dumps(dept_analyses, ensure_ascii=False)}\n"
            "输出 JSON：\n"
            '{"executive_summary":"120-200字执行摘要",'
            '"key_findings":["量化发现（来源部门）"],'
            '"cross_cutting":"跨部门权衡与综合研判(<=200字)",'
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
        "executive_summary": obj.get("executive_summary", ""),
        "key_findings": obj.get("key_findings") or [],
        "cross_cutting": obj.get("cross_cutting", ""),
        "headline": headline,
        "prediction": obj.get("prediction") or {},
    }


# ─────────────────────────────────────────────
# 3. orchestrate
# ─────────────────────────────────────────────

def run_org_panel(scenario: str, org_tree: OrgTree, *, angle: Optional[str] = None,
                  complete_fn: Optional[CompleteFn] = None, progress_cb=None,
                  lang: str = "zh", facts: Optional[str] = None,
                  gather_facts: bool = False, hearing: bool = False) -> Dict[str, Any]:
    """
    Full org-panel run: [shared facts →] per-department analysis →
    [cross-department hearing →] synthesis → report dict.

    `facts` injects a prebuilt shared fact sheet; `gather_facts=True` builds one
    (grounded with DeepSeek results when available). `hearing=True` runs one revision round
    for departments whose net direction conflicts with others. Both default off
    so offline/mock callers keep the one-pass behaviour.

    `progress_cb(event)` streams readable progress: {"type":"start"} →
    [{"type":"facts"}] → {"type":"analysis", department, perspective, net} per
    dept → [{"type":"hearing", department, revised, note}] →
    {"type":"synthesis"} before the chief-analyst pass. `lang` ('zh'|'en')
    picks the report language.
    """
    fn = complete_fn or _default_complete()
    if progress_cb:
        progress_cb({"type": "start", "departments": len(_dept_nodes(org_tree))})
    if facts is None and gather_facts:
        facts = gather_shared_facts(scenario, fn, lang=lang)
        if progress_cb and facts:
            progress_cb({"type": "facts", "facts": facts})
    dimensions = analyze_departments(scenario, org_tree, fn, progress_cb=progress_cb,
                                     lang=lang, facts=facts)
    if hearing and len(dimensions) > 1:
        dimensions = hearing_round(scenario, dimensions, fn,
                                   progress_cb=progress_cb, lang=lang)
    if progress_cb:
        progress_cb({"type": "synthesis"})
    synth = synthesize_report(scenario, angle, dimensions, fn, lang=lang)
    out = {"scenario": scenario, "angle": angle, "dimensions": dimensions, **synth}
    if facts:
        out["fact_sheet"] = facts
    return out
