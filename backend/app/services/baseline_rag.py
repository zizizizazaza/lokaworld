"""
Pre-Simulation Real-World Baseline RAG & Sub-Dimension Decomposition (P1-1).

Runs BEFORE simulation config / OASIS agent debate begins so every agent starts
from calibrated recent-12-month authoritative industry anchors instead of stale
LLM training-cutoff folklore, and breaks ambiguous composite variables (such as
"AI replacement rate") into verifiable sub-dimensions.

Outputs a JSON-serializable `baseline_anchors` dict saved as
`00b_baseline_anchors.json`, injected into:
  1. OASIS simulation config / Round 0 premise bulletin (shared reality for all agents)
  2. Report fact sheet (`web_context` + verified `baseline_facts`)
  3. Report opening `Baseline Assumptions` disclosure table
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

try:
    from ..utils.logger import get_logger
    logger = get_logger("mirofish.baseline_rag")
except ImportError:  # pragma: no cover - standalone import
    import logging
    logger = logging.getLogger("mirofish.baseline_rag")


LlmFn = Callable[[str, str], str]
SearchFn = Callable[[str, int], List[Dict[str, Any]]]

_JSON_OBJ_RE = re.compile(r"\{[\s\S]*\}")

_PLAN_SYSTEM = """\
You are a research librarian calibrating a multi-agent simulation BEFORE it runs.
Given a scenario question, target countries, and the current year, produce:
1. 2 to 4 concise web search queries targeting AUTHORITATIVE, RECENT (last 12 months)
   empirical baselines (e.g., BLS, DORA report, World Bank, IMF, Stack Overflow / GitHub /
   industry surveys, official filings). Always include the current or previous year.
2. Any ambiguous composite capability/impact variable implied by the scenario that MUST be
   decomposed into 3-4 verifiable sub-dimensions so agents do not conflate narrow task
   automation with end-to-end human replacement.

Return ONLY valid JSON:
{
  "queries": ["<search query 1>", "<search query 2>"],
  "composite_variables": ["<e.g. AI replacement rate for junior engineers>"]
}
"""

_SYNTH_SYSTEM = """\
You are calibrating the shared objective reality premise for a multi-agent simulation.
Synthesize the web search snippets below into structured, recent-12-month baseline anchors
and sub-dimension decompositions.

Rules:
- Cite ONLY figures present in the provided search snippets as `verified: true` with their
  source name and publication year. Never invent fake URLs or fake statistics.
- If a sub-dimension range is synthesized from industry consensus rather than an exact snippet
  number, mark `verified: false` and label it clearly as an industry-calibrated range.
- For composite capability metrics (e.g., AI automation/replacement), ALWAYS split into
  3-4 concrete sub-tasks (e.g., routine code generation vs. code review/architecture vs.
  production incident triage/cross-team delivery) with distinct realistic ranges for the
  stated `as_of_year`.
- Keep `shared_premise_brief` crisp (<= 160 words): agents will read it as ground truth.

Return ONLY valid JSON:
{
  "as_of_year": 2026,
  "anchors": [
    {
      "metric": "<concise metric name>",
      "value": "<numeric value or range with unit>",
      "year": 2025,
      "source": "<authoritative organization/report>",
      "scope": "<jurisdiction / cohort>",
      "verified": true
    }
  ],
  "capability_decompositions": [
    {
      "composite_metric": "<ambiguous umbrella metric>",
      "sub_dimensions": [
        {"name": "<sub-task>", "baseline_range": "<e.g. 65%-85%>", "note": "<brief boundary note>"}
      ]
    }
  ],
  "shared_premise_brief": "<concise shared ground-truth premise for all agents>"
}
"""


def _extract_json(text: str) -> Optional[Dict[str, Any]]:
    if not text:
        return None
    m = _JSON_OBJ_RE.search(text)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def _default_search_fn(query: str, max_results: int = 4) -> List[Dict[str, Any]]:
    try:
        from . import web_search as ws
        if not ws.is_configured():
            return []
        res = ws.search(query, max_results=max_results)
        return res if isinstance(res, list) else (res.get("results") or [])
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"baseline_rag web_search skipped: {exc}")
        return []


def _default_llm_fn() -> Optional[LlmFn]:
    try:
        from .llm_adapter import complete
        return lambda sys_p, usr_p: complete(sys_p, usr_p, temperature=0.2, max_tokens=1800)
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"baseline_rag llm_adapter unavailable: {exc}")
        return None


def _heuristic_decompositions(requirement: str, as_of_year: int) -> List[Dict[str, Any]]:
    """Topic-aware fallback decompositions when offline or LLM omits them."""
    low = (requirement or "").lower()
    out: List[Dict[str, Any]] = []

    if re.search(r"\b(ai|llm|copilot|agent)\b", low) and re.search(
        r"\b(engineer|developer|junior|coding|software|hiring|programmer)\b|程序员|工程师|初级",
        low,
    ):
        out.append({
            "composite_metric": f"AI replacement rate for junior engineering work ({as_of_year} calibration)",
            "sub_dimensions": [
                {
                    "name": "Boilerplate & scoped code generation",
                    "baseline_range": "65%–85%",
                    "note": f"High maturity in {as_of_year} coding agents for well-specified tickets and unit tests",
                },
                {
                    "name": "Code review, integration & system architecture alignment",
                    "baseline_range": "25%–45%",
                    "note": "Still requires experienced engineering judgment to prevent silent regressions and tech debt",
                },
                {
                    "name": "Production incident triage, on-call & cross-team delivery",
                    "baseline_range": "10%–25%",
                    "note": "Requires organizational context, accountability, and ambiguous root-cause diagnosis",
                },
                {
                    "name": "End-to-end unsupervised ownership (full headcount substitution)",
                    "baseline_range": "20%–35%",
                    "note": "Significantly lower than raw code-generation share due to review/triage bottlenecks",
                },
            ],
        })
    elif re.search(r"\b(tariff|tax|subsidy|rate cut|inflation|cpi|price)\b|关税|补贴|降息|通胀", low):
        out.append({
            "composite_metric": "Macro shock pass-through & adjustment rate",
            "sub_dimensions": [
                {"name": "Direct first-order price / cost pass-through", "baseline_range": "40%–70%", "note": "Immediate margin vs. consumer price split"},
                {"name": "Supply-chain / vendor substitution lag", "baseline_range": "6–18 months", "note": "Switching frictions delay full reallocation"},
                {"name": "Demand elasticity & volume offset", "baseline_range": "-15% to -35%", "note": "Higher prices compress unit volume"},
            ],
        })
    elif re.search(r"\b(btc|bitcoin|crypto|stablecoin|defi|miner)\b|比特币|稳定币|矿工", low):
        out.append({
            "composite_metric": "Market participant transmission channel",
            "sub_dimensions": [
                {"name": "Miner hashprice & break-even cost floor", "baseline_range": "Power + ASIC efficiency bound", "note": "Determines forced treasury liquidation"},
                {"name": "Institutional ETF / liquidity flow sensitivity", "baseline_range": "Macro rate & risk-on beta", "note": "Drives spot orderbook depth"},
                {"name": "On-chain protocol & developer adoption lag", "baseline_range": "2–6 quarters", "note": "Decoupled from short-term spot volatility"},
            ],
        })
    return out


def _heuristic_queries(requirement: str, countries: List[str], as_of_year: int) -> List[str]:
    clean = re.sub(r"\s+", " ", (requirement or "").strip())[:140]
    geo = " ".join(countries[:2]) if countries else ""
    yr = f"{as_of_year - 1} {as_of_year}"
    queries = [f"{clean} {geo} baseline statistics report {yr}".strip()]
    low = clean.lower()
    if re.search(r"\b(engineer|developer|junior|hiring|software)\b|程序员|工程师", low):
        queries.append(f"DORA report AI coding productivity junior developer hiring {yr}")
        queries.append(f"BLS software developer employment salary big tech {yr}")
    elif re.search(r"\b(btc|bitcoin|crypto)\b|比特币", low):
        queries.append(f"Bitcoin mining cost ETF inflows hashprice report {yr}")
    return queries[:3]


def build_pre_sim_baseline(
    requirement: str,
    *,
    countries: Optional[List[str]] = None,
    time_horizon: str = "4w",
    llm_fn: Optional[LlmFn] = None,
    search_fn: Optional[SearchFn] = None,
    current_year: Optional[int] = None,
    v2_spec: Optional[Dict[str, Any]] = None,
    cancel_check: Optional[Callable[[], None]] = None,
) -> Dict[str, Any]:
    """Build calibrated recent-12-month baseline anchors and sub-dimension splits.

    Always returns a valid dict (never raises) so simulation startup is never blocked.
    """
    as_of_year = int(current_year or datetime.utcnow().year)
    geo_list = [str(c).strip() for c in (countries or []) if str(c).strip()]
    if v2_spec is not None:
        # Keep free-form decompositions out of the V2 numeric solver. V2 binds
        # each observation to a retrieved excerpt before it can be used.
        from .v2_evidence import retrieve_baseline
        return retrieve_baseline(requirement, v2_spec, geo_list, time_horizon, as_of_year,
                                 llm_fn, search_fn, cancel_check)
    searcher = search_fn if search_fn is not None else _default_search_fn
    completer = llm_fn if llm_fn is not None else _default_llm_fn()

    queries: List[str] = []
    if completer is not None:
        try:
            plan_user = (
                f"CURRENT YEAR: {as_of_year}\n"
                f"FORECAST HORIZON: {time_horizon}\n"
                f"TARGET COUNTRIES: {', '.join(geo_list) if geo_list else 'Global'}\n"
                f"SCENARIO: {requirement}\n"
            )
            planned = _extract_json(completer(_PLAN_SYSTEM, plan_user))
            if planned and isinstance(planned.get("queries"), list):
                queries = [str(q).strip()[:160] for q in planned["queries"] if str(q).strip()][:4]
        except Exception as exc:  # noqa: BLE001
            logger.debug(f"baseline_rag query planning failed: {exc}")

    if not queries:
        queries = _heuristic_queries(requirement, geo_list, as_of_year)

    # Execute web searches (best-effort, deduplicated by URL/title)
    snippets: List[Dict[str, Any]] = []
    seen_keys = set()
    for q in queries[:4]:
        try:
            hits = searcher(q, 4) or []
            for h in hits[:4]:
                if not isinstance(h, dict):
                    continue
                title = str(h.get("title") or "")[:140]
                url = str(h.get("url") or h.get("href") or "")[:240]
                dedup_key = (url.strip().lower(), title.strip().lower())
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)
                snippets.append({
                    "query": q,
                    "title": title,
                    "url": url,
                    "snippet": str(h.get("snippet") or h.get("content") or h.get("body") or "")[:400],
                })
        except Exception as exc:  # noqa: BLE001
            logger.debug(f"baseline_rag search error for {q!r}: {exc}")

    result: Optional[Dict[str, Any]] = None
    if completer is not None and (snippets or requirement):
        try:
            synth_user = (
                f"CURRENT YEAR: {as_of_year}\n"
                f"FORECAST HORIZON: {time_horizon}\n"
                f"TARGET COUNTRIES: {', '.join(geo_list) if geo_list else 'Global'}\n"
                f"SCENARIO: {requirement}\n\n"
                f"RECENT WEB SEARCH SNIPPETS ({len(snippets)} results):\n"
                f"{json.dumps(snippets[:12], ensure_ascii=False)}\n"
            )
            parsed = _extract_json(completer(_SYNTH_SYSTEM, synth_user))
            if parsed:
                result = parsed
        except Exception as exc:  # noqa: BLE001
            logger.debug(f"baseline_rag synthesis failed: {exc}")

    anchors: List[Dict[str, Any]] = []
    decomps: List[Dict[str, Any]] = []
    shared_brief = ""

    if isinstance(result, dict):
        for a in (result.get("anchors") or [])[:8]:
            if not isinstance(a, dict) or not str(a.get("metric") or "").strip():
                continue
            anchors.append({
                "metric": str(a.get("metric")).strip()[:120],
                "value": str(a.get("value") or "").strip()[:80],
                "year": int(a.get("year") or as_of_year) if str(a.get("year") or "").isdigit() else as_of_year,
                "source": str(a.get("source") or "Industry calibration").strip()[:100],
                "scope": str(a.get("scope") or (", ".join(geo_list) or "Global")).strip()[:80],
                "verified": bool(a.get("verified")) and bool(snippets),
            })
        for d in (result.get("capability_decompositions") or [])[:4]:
            if not isinstance(d, dict) or not str(d.get("composite_metric") or "").strip():
                continue
            subs = []
            for s in (d.get("sub_dimensions") or [])[:5]:
                if isinstance(s, dict) and str(s.get("name") or "").strip():
                    subs.append({
                        "name": str(s.get("name")).strip()[:100],
                        "baseline_range": str(s.get("baseline_range") or "").strip()[:50],
                        "note": str(s.get("note") or "").strip()[:160],
                    })
            if subs:
                decomps.append({
                    "composite_metric": str(d["composite_metric"]).strip()[:120],
                    "sub_dimensions": subs,
                })
        shared_brief = str(result.get("shared_premise_brief") or "").strip()[:900]

    # Always ensure topic-aware sub-dimension decomposition exists for ambiguous metrics
    if not decomps:
        decomps = _heuristic_decompositions(requirement, as_of_year)

    # Extract raw web snippets into fallback anchors if search succeeded but LLM failed
    if not anchors and snippets:
        for sn in snippets[:4]:
            if sn.get("title") and sn.get("snippet"):
                anchors.append({
                    "metric": sn["title"][:90],
                    "value": sn["snippet"][:75],
                    "year": as_of_year,
                    "source": sn.get("url") or "Web search",
                    "scope": ", ".join(geo_list) or "Global",
                    "verified": True,
                })

    if not shared_brief:
        parts = [f"Calibrated {as_of_year} reality premise (horizon={time_horizon}):"]
        for a in anchors[:4]:
            parts.append(f"- {a['metric']}: {a['value']} ({a['source']}, {a['year']}).")
        for d in decomps[:2]:
            sub_str = "; ".join(f"{s['name']} ({s['baseline_range']})" for s in d["sub_dimensions"][:4])
            parts.append(f"- Decompose '{d['composite_metric']}' strictly into: {sub_str}.")
        shared_brief = " ".join(parts)

    return {
        "as_of_year": as_of_year,
        "horizon": time_horizon,
        "countries": geo_list,
        "queries": queries,
        "web_hits_count": len(snippets),
        "anchors": anchors,
        "capability_decompositions": decomps,
        "shared_premise_brief": shared_brief,
    }


def render_agent_premise(baseline: Optional[Dict[str, Any]]) -> str:
    """Compact shared ground-truth bulletin injected before Round 1 in OASIS."""
    if not isinstance(baseline, dict):
        return ""
    year = baseline.get("as_of_year") or datetime.utcnow().year
    lines = [f"[CALIBRATED {year} REAL-WORLD BASELINE — SHARED PREMISE FOR ALL PARTICIPANTS]"]
    brief = (baseline.get("shared_premise_brief") or "").strip()
    if brief:
        lines.append(brief)
    for a in (baseline.get("anchors") or [])[:5]:
        tag = "verified" if a.get("verified") else "industry-calibrated"
        lines.append(f"• {a['metric']}: {a['value']} ({a['source']}, {a['year']}, {tag})")
    for d in (baseline.get("capability_decompositions") or [])[:2]:
        lines.append(f"• Do NOT lump '{d['composite_metric']}' into a single vague percentage — separate by sub-task:")
        for s in (d.get("sub_dimensions") or [])[:4]:
            lines.append(f"  - {s['name']}: {s['baseline_range']} ({s['note']})")
    return "\n".join(lines)


def render_report_baseline_md(baseline: Optional[Dict[str, Any]], *, lang: str = "en") -> str:
    """Markdown disclosure block for the report opening + fact-sheet grounding."""
    if not isinstance(baseline, dict):
        return ""
    anchors = baseline.get("anchors") or []
    decomps = baseline.get("capability_decompositions") or []
    if not anchors and not decomps:
        return ""

    zh = str(lang or "").lower().startswith("zh")
    year = baseline.get("as_of_year") or datetime.utcnow().year
    lines: List[str] = []

    if zh:
        lines.append(f"### 已校准现实基线假设（Baseline Assumptions · {year} 口径）")
    else:
        lines.append(f"### Baseline Assumptions (Calibrated Real-World Anchors · {year})")

    if anchors:
        if zh:
            lines.append("| 基线指标 | 数值 / 区间 | 年份 | 来源与口径 | 验证状态 |")
            lines.append("| :--- | :--- | :---: | :--- | :---: |")
        else:
            lines.append("| Baseline Metric | Value / Range | Year | Source & Scope | Status |")
            lines.append("| :--- | :--- | :---: | :--- | :---: |")
        for a in anchors[:8]:
            status = ("已检索核实" if a.get("verified") else "行业校准区间") if zh else ("Web-verified" if a.get("verified") else "Calibrated range")
            src = f"{a.get('source', '—')} ({a.get('scope', 'Global')})"
            lines.append(f"| {a['metric']} | {a['value']} | {a.get('year', year)} | {src} | {status} |")

    if decomps:
        lines.append("")
        for d in decomps[:3]:
            if zh:
                lines.append(f"**核心能力子维度拆解 — {d['composite_metric']}**")
                lines.append("| 子维度 | 基线区间 | 边界说明 |")
                lines.append("| :--- | :---: | :--- |")
            else:
                lines.append(f"**Capability Sub-Dimension Decomposition — {d['composite_metric']}**")
                lines.append("| Sub-Dimension | Calibrated Range | Scope & Boundary |")
                lines.append("| :--- | :---: | :--- |")
            for s in d.get("sub_dimensions") or []:
                lines.append(f"| {s['name']} | {s['baseline_range']} | {s['note']} |")
            lines.append("")

    return "\n".join(lines).strip()
