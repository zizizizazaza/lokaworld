"""
self_world.py — the person-centred world model for a personal decision.

Same idea as world_builder (reconstruct the system before simulating), but the
system is ONE person's: the person at the centre, the people and organisations
around them, the market they would build in, and the variables that move their
odds. It feeds the assumptions step (what matters for this person) and the
report (who is in the picture), and it names the external factors the engine's
market regimes stand for.

Shape (saved as 00_self_world.json):
    {
      "summary": str,
      "nodes": [{"id", "name", "kind": "self|person|organization|market|channel",
                 "role": str, "influence": 1-5}],
      "edges": [{"from", "to", "mechanism", "strength": 1-5}],
      "key_variables": [str],          # what moves the outcome
      "risks": [str]                    # things that could go wrong outside the model
    }
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, List, Optional

CompleteFn = Callable[[str, str], str]
KINDS = ("self", "person", "organization", "market", "channel")
_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def _sys(lang: str) -> str:
    language = "Simplified Chinese" if lang == "zh" else "English"
    return (
        "You are a WORLD BUILDER for a personal-decision simulation. You do not "
        "give advice. You reconstruct the small world ONE person's decision lives "
        "in: the person at the centre, the people and organisations around them, "
        "the market they would operate in, and the variables that move their odds "
        "and their money.\n"
        "Return ONLY this JSON object:\n"
        "{\n"
        '  "summary": "one sentence framing this person\'s situation",\n'
        '  "nodes": [ {"id": "snake_case", "name": "...", '
        '"kind": "self|person|organization|market|channel", '
        '"role": "how it bears on the decision", "influence": 1-5} ],\n'
        '  "edges": [ {"from": "id", "to": "id", "mechanism": "how", "strength": 1-5} ],\n'
        '  "key_variables": ["the measurable things that move the outcome"],\n'
        '  "risks": ["things outside the numbers that could change the picture"]\n'
        "}\n"
        "RULES:\n"
        "- Exactly one node of kind 'self' with id 'self' — the person.\n"
        "- 6-12 nodes. 'person' = family, co-founders, mentors, former colleagues; "
        "'organization' = the employer making the offer, investors, customers, "
        "accelerators, banks; 'market' = the sector/segment the venture targets and "
        "the job market for their profile; 'channel' = variables that carry effects "
        "(funding climate, hiring demand for their role, interest rates, cost of living).\n"
        "- Use only facts in the question; where the question is silent, use "
        "generic roles ('the hiring company', 'a spouse or partner, if any') — "
        "never invent names, companies or numbers.\n"
        "- Every edge must end at or start from a node connected to 'self'; build "
        "chains (funding climate → investors → self), not a star of unrelated links.\n"
        f"- Write all string values in {language}.\n"
        "No prose."
    )


def _parse(raw: str) -> Optional[Dict[str, Any]]:
    m = _JSON_RE.search(raw or "")
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def _int(v: Any, lo: int = 1, hi: int = 5, default: int = 3) -> int:
    try:
        return max(lo, min(hi, int(round(float(v)))))
    except (TypeError, ValueError):
        return default


def validate(obj: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not isinstance(obj, dict) or not isinstance(obj.get("nodes"), list):
        return None
    nodes, seen = [], set()
    for n in obj["nodes"]:
        if not isinstance(n, dict):
            continue
        name = str(n.get("name") or n.get("id") or "").strip()
        nid = re.sub(r"[^a-z0-9_]+", "_", str(n.get("id") or name).lower()).strip("_")[:40]
        if not name or not nid:
            continue
        kind = str(n.get("kind") or "").lower().strip()
        if kind not in KINDS:
            kind = "organization"
        if kind == "self":
            nid = "self"
        base, i = nid, 2
        while nid in seen:
            if kind == "self":      # a second 'self' is a mistake — demote it
                kind = "person"
            nid = f"{base}_{i}"
            i += 1
        seen.add(nid)
        nodes.append({"id": nid, "name": name[:80], "kind": kind,
                      "role": str(n.get("role") or "")[:200],
                      "influence": _int(n.get("influence"))})
    if len(nodes) < 3:
        return None
    if not any(n["id"] == "self" for n in nodes):
        nodes.insert(0, {"id": "self", "name": "self", "kind": "self",
                         "role": "", "influence": 5})
        seen.add("self")
    by_name = {n["name"].lower(): n["id"] for n in nodes}

    def _res(x: Any) -> Optional[str]:
        s = str(x or "").strip()
        k = re.sub(r"[^a-z0-9_]+", "_", s.lower()).strip("_")[:40]
        return k if k in seen else by_name.get(s.lower())

    edges, pairs = [], set()
    for e in obj.get("edges") or []:
        if not isinstance(e, dict):
            continue
        a, b = _res(e.get("from")), _res(e.get("to"))
        if not a or not b or a == b or (a, b) in pairs:
            continue
        pairs.add((a, b))
        edges.append({"from": a, "to": b, "mechanism": str(e.get("mechanism") or "")[:160],
                      "strength": _int(e.get("strength"))})

    def _strs(key: str, cap: int) -> List[str]:
        return [str(x).strip()[:160] for x in (obj.get(key) or [])
                if isinstance(x, str) and x.strip()][:cap]

    return {"summary": str(obj.get("summary") or "")[:300], "nodes": nodes,
            "edges": edges, "key_variables": _strs("key_variables", 10),
            "risks": _strs("risks", 8)}


def fallback_world(profile_info: Dict[str, Any]) -> Dict[str, Any]:
    """No-LLM backstop built from the profile alone."""
    zh = profile_info.get("lang") == "zh"
    t = (lambda z, e: z if zh else e)
    summary = str(profile_info.get("summary") or "")
    if len(summary) > 120:
        summary = summary[:119].rstrip() + "…"
    nodes = [
        {"id": "self", "name": t("我", "The person"), "kind": "self",
         "role": t("做这个决定的人", "The one making the decision"), "influence": 5},
        {"id": "employer", "name": t("发出录用的公司", "The hiring company"),
         "kind": "organization", "role": t("提供稳定年薪", "Offers the salaried job"), "influence": 4},
        {"id": "family", "name": t("家人/伴侣", "Family / partner"), "kind": "person",
         "role": t("分担风险与生活开支", "Shares the risk and living costs"), "influence": 3},
        {"id": "investors", "name": t("投资人", "Investors"), "kind": "organization",
         "role": t("决定能否拿到外部资金延长时间", "Decide whether outside money extends the runway"),
         "influence": 3},
        {"id": "target_market", "name": t("目标市场", "Target market"), "kind": "market",
         "role": t("决定产品有没有需求", "Decides whether the product finds demand"), "influence": 4},
        {"id": "funding_climate", "name": t("融资环境", "Funding climate"), "kind": "channel",
         "role": t("冷热影响成功率", "Hot or cold, it moves the odds"), "influence": 3},
    ]
    edges = [
        {"from": "funding_climate", "to": "investors", "mechanism": t("资金松紧", "money supply"), "strength": 4},
        {"from": "investors", "to": "self", "mechanism": t("融资延长跑道", "funding extends runway"), "strength": 3},
        {"from": "target_market", "to": "self", "mechanism": t("需求决定成败", "demand decides success"), "strength": 5},
        {"from": "employer", "to": "self", "mechanism": t("录用通知的期限", "offer deadline"), "strength": 4},
        {"from": "family", "to": "self", "mechanism": t("生活开支与支持", "living costs and support"), "strength": 3},
    ]
    return {"summary": summary, "nodes": nodes, "edges": edges,
            "key_variables": [t("存款能撑几个月", "months of runway"),
                              t("单次尝试成功率", "per-attempt success rate"),
                              t("成功后的回报", "payoff if it works")],
            "risks": [], "fallback": True}


def build_self_world(question: str, profile_info: Dict[str, Any],
                     complete_fn: Optional[CompleteFn] = None) -> Dict[str, Any]:
    lang = profile_info.get("lang") or "en"
    if complete_fn is None:
        try:
            from ..llm_adapter import complete as _c  # type: ignore
            complete_fn = lambda s, u: _c(s, u, temperature=0.3, max_tokens=2500)  # noqa: E731
        except ImportError:
            complete_fn = None
    if complete_fn is not None:
        user = (f"Question:\n{question}\n\nStructured profile (from the question; "
                f"null = not stated):\n{json.dumps(profile_info.get('profile'), ensure_ascii=False)}\n\n"
                "Output the JSON object.")
        for _ in range(2):
            try:
                w = validate(_parse(complete_fn(_sys(lang), user)) or {})
            except Exception:  # noqa: BLE001
                w = None
            if w:
                w["fallback"] = False
                return w
    return fallback_world(profile_info)
