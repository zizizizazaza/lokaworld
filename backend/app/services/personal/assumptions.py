"""
assumptions.py — the population-level parameters the decision engine runs on.

The user gives the person (savings, offer, attempts so far). Everything else the
engine needs — how often a typical founder's attempt works, how much one
failure says about the founder, what a success is worth, how the job market
treats someone coming back — is an ASSUMPTION. This step produces each one with
a value, a plausible range, and where it came from (a search result when web
search is configured, otherwise "model estimate"), so the report can show
exactly what the conclusion rests on.

It also fills profile fields the user did not give (typically monthly_burn),
flagged as assumed.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, List, Optional

CompleteFn = Callable[[str, str], str]
SearchFn = Callable[[str], Dict[str, Any]]
_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)

# name → (default value, low, high). Defaults are the engine's own defaults; they
# are what the run uses when the model gives nothing usable for a parameter.
DEFAULTS: Dict[str, tuple] = {
    "base_success_rate":      (0.12, 0.05, 0.25),
    "prior_strength":         (4.0, 2.0, 10.0),
    "success_weight":         (0.5, 0.25, 1.0),
    "success_value_median":   (3_000_000.0, 1_500_000.0, 8_000_000.0),
    "success_value_p90":      (12_000_000.0, 5_000_000.0, 50_000_000.0),
    "salary_growth":          (0.03, 0.0, 0.06),
    "reemploy_salary_factor": (0.92, 0.8, 1.0),
    "job_search_months_low":  (2, 1, 4),
    "job_search_months_high": (6, 3, 12),
}
DEFAULT_REGIMES = [
    {"name": "cold", "prob": 0.25, "multiplier": 0.6},
    {"name": "normal", "prob": 0.5, "multiplier": 1.0},
    {"name": "hot", "prob": 0.25, "multiplier": 1.4},
]

SEARCH_QUERIES = [
    "serial entrepreneur success rate after previous startup failures study",
    "repeat founder performance prior failure success rate research Gompers",
    "typical founder financial outcome startup exit median founder payout",
]


def _sys(lang: str) -> str:
    language = "Simplified Chinese" if lang == "zh" else "English"
    return (
        "You set the ASSUMPTIONS for a Monte-Carlo model of one person's decision: "
        "make one more attempt at a risky venture, or take a salaried job. You do "
        "not decide anything — you supply the population-level parameters, each "
        "with a range and an honest source.\n"
        "Parameters (definitions are exact — the model uses them literally):\n"
        "- base_success_rate: probability that ONE attempt by a typical founder of "
        "this kind succeeds — 'succeeds' = the venture ends up paying the founder at "
        "least what the salaried job would, or exits. Per attempt, before knowing "
        "anything about this founder.\n"
        "- prior_strength: how much evidence one attempt carries, as the "
        "concentration κ of a Beta prior (2 = founders differ a lot, each failure is "
        "very informative; 10 = founders are alike, failures mostly bad luck).\n"
        "- success_weight: how much a past 'small success' counts, 0-1, as a "
        "fraction of a full success.\n"
        "- success_value_median / success_value_p90: total money a success pays "
        "this founder over the evaluation horizon (salary-equivalent income + any "
        "exit proceeds), median and 90th percentile, in the profile's currency. "
        "Because 'success' is defined as paying at least what the job would, the "
        "median must sit ABOVE the job path's total pay over the horizon (given in "
        "the user message as job_path_total_pay).\n"
        "- salary_growth: yearly raise on the salaried path.\n"
        "- reemploy_salary_factor: salary when re-hired after a failed attempt, as "
        "a fraction of the salary the offer path would pay at that time.\n"
        "- job_search_months_low / _high: months without income looking for work "
        "after a failed attempt.\n"
        "- market_regimes: 3 states of the founder's market during the attempt, "
        "probabilities summing to 1, each multiplying the success rate.\n"
        "- monthly_burn: ONLY if the profile's monthly_burn is null — the person's "
        "plausible monthly living cost while not earning, given age/location cues.\n"
        "Return ONLY this JSON object:\n"
        "{\n"
        '  "params": {\n'
        '    "<name>": {"value": number, "low": number, "high": number,\n'
        '               "source": "[n] from the search results, or \\"model estimate\\"",\n'
        '               "rationale": "one short sentence"}\n'
        "    ... one entry per parameter above (monthly_burn only if needed)\n"
        "  },\n"
        '  "market_regimes": [{"name": "...", "prob": 0.25, "multiplier": 0.6}, ...]\n'
        "}\n"
        "RULES: cite a search result as [n] ONLY when that result actually supports "
        "the number; otherwise say model estimate. Do not inflate success odds to be "
        f"encouraging. Write rationale and regime names in {language}. No prose."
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


def _f(v: Any) -> Optional[float]:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x and abs(x) != float("inf") else None


def _job_total(profile_info: Dict[str, Any]) -> str:
    prof = profile_info.get("profile") or {}
    sal, yrs = _f(prof.get("offer_salary")), _f(prof.get("horizon_years")) or 10
    if not sal:
        return "unknown"
    return f"{sal * yrs:,.0f} {prof.get('currency') or 'USD'} ({yrs:g} years x {sal:,.0f})"


def gather_evidence(search_fn: Optional[SearchFn]) -> Dict[str, Any]:
    """Run the fixed queries; return the text block for the prompt and a
    numbered source list [{n, title, url}] the report cites."""
    if search_fn is None:
        return {"text": "", "sources": []}
    blocks, sources = [], []
    for q in SEARCH_QUERIES:
        try:
            res = search_fn(q) or {}
        except Exception:  # noqa: BLE001
            continue
        lines = [f'Search: "{q}"']
        if res.get("answer"):
            lines.append(f"Summary: {str(res['answer'])[:600]}")
        for r in (res.get("results") or [])[:4]:
            n = len(sources) + 1
            sources.append({"n": n, "title": str(r.get("title") or "")[:160],
                            "url": str(r.get("url") or "")})
            lines.append(f"[{n}] {r.get('title', '')} — {r.get('url', '')}\n"
                         f"    {str(r.get('content') or '')[:500]}")
        blocks.append("\n".join(lines))
    return {"text": "\n\n".join(blocks), "sources": sources}


def _clean_param(name: str, raw: Any, sources: List[Dict[str, Any]]) -> Dict[str, Any]:
    dv, dlo, dhi = DEFAULTS.get(name, (None, None, None))
    raw = raw if isinstance(raw, dict) else {"value": raw}
    val = _f(raw.get("value"))
    origin = "model"
    if val is None:
        if dv is None:
            return {"value": None, "low": None, "high": None, "source_kind": "default",
                    "citations": [], "rationale": ""}
        val, origin = dv, "default"
    lo = _f(raw.get("low"))
    hi = _f(raw.get("high"))
    lo = lo if lo is not None and lo <= val else (dlo if dlo is not None and dlo <= val else val)
    hi = hi if hi is not None and hi >= val else (dhi if dhi is not None and dhi >= val else val)
    src = str(raw.get("source") or "").strip()
    cites = sorted({int(n) for n in re.findall(r"\[(\d+)\]", src)
                    if 1 <= int(n) <= len(sources)})
    if origin == "default":
        src_kind = "default"
    elif cites:
        src_kind = "web"
    else:
        src_kind = "model_estimate"
    return {"value": val, "low": lo, "high": hi, "source_kind": src_kind,
            "citations": cites, "rationale": str(raw.get("rationale") or "")[:240]}


def build_assumptions(question: str, profile_info: Dict[str, Any],
                      world: Optional[Dict[str, Any]] = None,
                      complete_fn: Optional[CompleteFn] = None,
                      search_fn: Optional[SearchFn] = None) -> Dict[str, Any]:
    """→ {params: {name: {value, low, high, source_kind, citations, rationale}},
          market_regimes: [...], sources: [...], filled_profile: {field: value},
          engine: {flat dict for decision_engine.assumptions_from_dict}}"""
    lang = profile_info.get("lang") or "en"
    if complete_fn is None:
        try:
            from ..llm_adapter import complete as _c  # type: ignore
            complete_fn = lambda s, u: _c(s, u, temperature=0.2, max_tokens=3000)  # noqa: E731
        except ImportError:
            complete_fn = None
    ev = gather_evidence(search_fn)

    obj = None
    if complete_fn is not None:
        world_brief = ""
        if world:
            world_brief = json.dumps({"summary": world.get("summary"),
                                      "key_variables": world.get("key_variables"),
                                      "nodes": [n.get("name") for n in world.get("nodes", [])]},
                                     ensure_ascii=False)
        user = (f"Decision question:\n{question}\n\n"
                f"job_path_total_pay (offer salary over the horizon, before raises): "
                f"{_job_total(profile_info)}\n\n"
                f"Profile (null = not stated):\n"
                f"{json.dumps(profile_info.get('profile'), ensure_ascii=False)}\n\n"
                f"Person-centred world:\n{world_brief}\n\n"
                + (f"Search results:\n{ev['text']}\n\n" if ev["text"] else
                   "No web search results are available — every source is 'model estimate'.\n\n")
                + "Output the JSON object.")
        for _ in range(2):
            try:
                obj = _parse(complete_fn(_sys(lang), user))
            except Exception:  # noqa: BLE001
                obj = None
            if obj and isinstance(obj.get("params"), dict):
                break

    raw_params = (obj or {}).get("params") or {}
    params = {name: _clean_param(name, raw_params.get(name), ev["sources"])
              for name in DEFAULTS}

    regimes = []
    for r in (obj or {}).get("market_regimes") or []:
        if isinstance(r, dict):
            p, m = _f(r.get("prob")), _f(r.get("multiplier"))
            if p and p > 0 and m and 0 < m <= 5:
                regimes.append({"name": str(r.get("name") or "")[:40], "prob": p, "multiplier": m})
    if len(regimes) < 2:
        regimes = [dict(r) for r in DEFAULT_REGIMES]
    tot = sum(r["prob"] for r in regimes)
    for r in regimes:
        r["prob"] = r["prob"] / tot

    filled: Dict[str, Any] = {}
    prof = profile_info.get("profile") or {}
    if prof.get("monthly_burn") is None:
        mb = _clean_param("monthly_burn", raw_params.get("monthly_burn"), ev["sources"])
        if mb["value"] is None or mb["value"] <= 0:
            mb = {"value": 4000.0, "low": 3000.0, "high": 6000.0,
                  "source_kind": "default", "citations": [], "rationale": ""}
        params["monthly_burn"] = mb
        filled["monthly_burn"] = mb["value"]

    engine = {k: v["value"] for k, v in params.items() if k in DEFAULTS}
    engine["market_regimes"] = regimes
    return {"params": params, "market_regimes": regimes, "sources": ev["sources"],
            "filled_profile": filled, "engine": engine,
            "searched": bool(search_fn is not None)}
