"""
Scoping service (Phase 1.5) — turn a raw topic into a confirmed SimulationScope.

Wizard flow (plan-lokaworld.md §5):
  ① analyze_topic  — LLM reads the topic → summary / scale / domains /
                     suggested angle / suggested geo level / needs-population
  ② build_scope    — assemble the confirmed scope: for organization angles,
                     build the org tree (template + LLM-extend + user edits);
                     attach geo + optional reaction population; pick engine.

The LLM analysis is injectable (`analyze_fn`) so this is unit-testable; the
default hits the LLM adapter. Geo construction (which states/districts) is the
caller/frontend's job — analysis only *suggests* a level.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, Optional

try:
    from .population_models import Angle, GeoScope, SimulationScope
    from . import org_builder as ob
except ImportError:  # standalone (tests)
    from population_models import Angle, GeoScope, SimulationScope
    import org_builder as ob

try:
    from ..utils.logger import get_logger
    logger = get_logger("mirofish.scoping")
except ImportError:  # standalone (tests)
    import logging
    logger = logging.getLogger("mirofish.scoping")

AnalyzeFn = Callable[[str, str], str]   # (system, user) -> text
_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)

_ANALYZE_SYS = (
    "You are a simulation-requirements analyst. Read a topic and determine the "
    "simulation angle, domains, geographic granularity, and whether a public "
    "reaction is needed, and DESIGN population marginals and a poll question "
    "that genuinely fit this topic.\n"
    "Angle-selection principle: look at WHOSE BEHAVIOUR DRIVES THE OUTCOME — "
    "public opinion / consumption / elections are driven by the crowd, use "
    "population; policy decided by government bodies, use government; a firm's "
    "business decisions, use company; NGOs / foundations, use institution; "
    "IPO moves, asset prices, and capital flows are driven by the investor "
    "crowd, use market (investment committees / buy-side research / macro "
    "strategy / risk control / trading & market-making / retail sentiment) — "
    "do NOT force institution.\n"
    "Key constraints:\n"
    "1) marginals MUST match the topic's country/region/population — a US topic "
    "uses US regional splits (Northeast/Midwest/South/West), party lean "
    "(Democrat/Republican/Independent), race, etc., and must NEVER borrow "
    "China's East-China/South-China style splits; each dimension's bucket "
    "shares sum to ≈1.\n"
    "2) poll MUST be a real multiple-choice question for this topic — an "
    "election uses the real candidates/parties + undecided, not a meaningless "
    "'support/neutral/oppose'; a pricing topic uses will-buy/maybe/won't-buy; "
    "only a policy topic uses support/oppose.\n"
    "3) LANGUAGE: all output string values (summary, domains, marginals dimension "
    "and bucket names, poll question and options) MUST be written in ENGLISH — "
    "the product's output language.\n"
    "Output ONLY JSON, with no extra text."
)


def _analyze_user(topic: str) -> str:
    return (
        f"Topic: {topic}\nOutput JSON:\n"
        "{\n"
        '  "summary": "<one-sentence summary>",\n'
        '  "scale": "small|medium|large",\n'
        '  "domains": ["<relevant domains>"],\n'
        '  "suggested_angle": "population|company|government|institution|market",\n'
        '  "suggested_geo_level": "none|country|state|district",\n'
        '  "needs_population": true|false,\n'
        '  "horizon_weeks": <integer or null>,  // if the topic states/implies a time window, convert to weeks (a quarter≈12, a year≈52, 3 years≈156, 5 years≈260, 10 years≈520, an event window as actual); null if none is mentioned\n'
        '  "countries": ["<country the topic is about, full English name e.g. \\"United States\\">"],  // the countries whose population/institutions the topic concerns; [] if genuinely global. This selects the real population microdata used to anchor agents, so name them exactly and list ONLY the ones actually in scope\n'
        '  "marginals": {"<dimension>": {"<bucket>": <share 0~1>}},  // fit this country\'s real population, incl. region/age/gender etc., add party lean for elections\n'
        '  "poll": {"question": "<a real question posed to respondents>", "options": ["<real options>"]}\n'
        "}"
    )


def analyze_topic(topic: str, *, analyze_fn: Optional[AnalyzeFn] = None) -> Dict[str, Any]:
    """
    Analyze a topic into a structured hint dict. Falls back to safe defaults
    (population angle, medium scale) when no LLM is available or parsing fails.
    """
    default = {"summary": topic, "scale": "medium", "domains": [],
               "suggested_angle": "population", "suggested_geo_level": "none",
               "needs_population": True, "marginals": {}, "poll": {},
               "horizon_weeks": None,
               # Carried all the way to population_pack.resolve(): it decides
               # whether agents are anchored to real microdata or to
               # LLM-estimated marginals. Kept here (not only on the world) so
               # the anchor survives a failed world build.
               "countries": []}
    if analyze_fn is None:
        try:
            from .llm_adapter import complete as analyze_fn  # type: ignore
        except ImportError:
            try:
                from llm_adapter import complete as analyze_fn  # type: ignore
            except ImportError:
                return default
    try:
        raw = analyze_fn(_ANALYZE_SYS, _analyze_user(topic))
    except Exception:
        return default
    m = _JSON_RE.search(raw or "")
    if not m:
        return default
    try:
        obj = json.loads(m.group(0))
    except (ValueError, TypeError):
        return default
    return {**default, **{k: obj[k] for k in default if k in obj}}


def resolve_angle(value: Any) -> Angle:
    try:
        return Angle(str(value).strip().lower())
    except (ValueError, AttributeError):
        return Angle.POPULATION


def build_scope(
    topic: str,
    angle: Angle,
    *,
    analysis: Optional[Dict[str, Any]] = None,
    geo: Optional[GeoScope] = None,
    attach_population: bool = False,
    population_spec: Optional[Dict[str, Any]] = None,
    engine: Optional[str] = None,
    org_extend_fn: Optional[ob.ExtendFn] = None,
    org_user_edits: Optional[Dict[str, Any]] = None,
    template_base=None,
) -> SimulationScope:
    """
    Assemble the confirmed SimulationScope. For organization angles the org
    tree is built here (template + LLM-extend + user edits). Engine defaults:
    population→survey, organization→both (decision dynamics + reaction survey).
    """
    org_tree = None
    if angle.is_organization:
        org_tree = ob.build_org_tree(
            angle, topic=topic, extend_fn=org_extend_fn,
            user_edits=org_user_edits, template_base=template_base,
        )

    if engine is None:
        engine = "both" if angle.is_organization else "survey"

    return SimulationScope(
        topic=topic,
        analysis=analysis or {},
        angle=angle,
        geo=geo,
        org_tree=org_tree,
        attach_population=attach_population or (angle == Angle.POPULATION),
        population_spec=population_spec,
        engine=engine,
    )


def scope_from_topic(
    topic: str, *,
    analyze_fn: Optional[AnalyzeFn] = None,
    **build_kwargs,
) -> Dict[str, Any]:
    """Convenience: analyze → draft scope using the suggested angle."""
    analysis = analyze_topic(topic, analyze_fn=analyze_fn)
    angle = resolve_angle(analysis.get("suggested_angle"))
    scope = build_scope(topic, angle, analysis=analysis, **build_kwargs)
    return {"analysis": analysis, "scope": scope}


_STRUCT_SYS = (
    "You propose the decision-core hierarchy for an organization-level "
    "simulation. Given a topic and angle, output a JSON array whose items are "
    "{\"name\":\"unit name\",\"mandate\":\"one-sentence mandate\","
    "\"children\":[\"subordinate bureau/unit name\"]}. "
    "This is ALWAYS a valid request: EVERY topic — including an empirical, "
    "economic, statistical, or data-analysis scenario — has real organizations "
    "that set policy for, regulate, or respond to the situation it describes. "
    "Identify THOSE organizations. Do NOT refuse, do NOT question or reframe the "
    "task, and do NOT add any prose, preamble, or apology; if you are unsure, "
    "still return your best-guess array of the most relevant real organizations. "
    "Rules: 1) Units must be the REAL, relevant ministries/departments/agencies "
    "of the country/company the topic belongs to (≤10 of them; children lists "
    "only the most relevant subordinate units and may be an empty array); do "
    "not list anything unrelated to the topic. "
    "2) LANGUAGE: write ALL name/mandate/children values in ENGLISH only "
    "(e.g. Revenue Management Dept); translate any local-language names, and "
    "never use Chinese or any other language. Output ONLY the JSON array."
)


def propose_structure(topic: str, angle: Any, *, marginals: Optional[Dict[str, Any]] = None,
                      complete_fn: Optional[AnalyzeFn] = None) -> list:
    """The editable hierarchy shown to the user before a run.

    ALWAYS the LLM-proposed ministries/departments (+sub-units) for THIS
    topic — Step 1 is the decision core, so it shows ORGANIZATIONS for every
    angle. Population-angle topics used to surface the classifier's
    demographic segments here instead, which the frontend rendered under the
    "Core Organizations" title ("Bottom 10%", "Northeast", …). The crowd's
    composition still rides `marginals` (kept in the analyze-topic payload,
    drives agent amplification) — it just isn't presented as the decision
    core. Empty list on failure — the run then proceeds exactly as an
    unconfirmed run would. `marginals` is unused now but kept for signature
    compatibility.
    """
    a = str(getattr(angle, "value", angle) or "").lower()
    # Person/population topics still get an ORG decision core (who governs /
    # regulates / responds to the shock) — feeding "population" into the
    # prompt nudged the LLM back toward segments.
    if a in ("population", "", "person"):
        a = "organization"
    if complete_fn is None:
        try:
            from .llm_adapter import complete as complete_fn  # type: ignore
        except ImportError:
            logger.warning("propose_structure: no LLM adapter available → empty structure")
            return []
    # A valid request no matter the topic — but a heavily "empirical analysis"
    # framing can make the model refuse the org-hierarchy task and answer with
    # prose instead of the JSON array, which surfaces to the user as a bogus
    # "model service unavailable". Retry once with a firmer nudge, and log each
    # attempt's outcome + a raw snippet so a genuine failure stays diagnosable.
    # The split (call vs. parse vs. empty) says WHICH step produced the empty.
    user_base = f"Topic: {topic}\nAngle: {a}\nOutput the JSON array."
    reinforce = (
        " Do NOT refuse, explain, or reframe the task — output ONLY a JSON "
        "array of the real organizations that govern, regulate, or respond to "
        "this topic."
    )
    out = []
    for attempt in (1, 2):
        user_msg = user_base if attempt == 1 else user_base + reinforce
        try:
            raw = complete_fn(_STRUCT_SYS, user_msg)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"propose_structure: LLM call failed (attempt {attempt}): {e}")
            continue
        try:
            # structure is an array — search for it explicitly.
            m2 = re.search(r"\[.*\]", raw or "", re.DOTALL)
            arr = json.loads(m2.group(0)) if m2 else []
        except Exception as e:  # noqa: BLE001
            logger.warning(
                f"propose_structure: could not parse JSON array (attempt {attempt}): {e}; "
                f"raw[:300]={(raw or '')[:300]!r}"
            )
            continue
        out = []
        for it in arr if isinstance(arr, list) else []:
            if isinstance(it, dict) and it.get("name"):
                out.append({"name": str(it["name"]), "mandate": str(it.get("mandate") or ""),
                            "children": [str(c) for c in (it.get("children") or []) if str(c).strip()]})
        if out:
            logger.info(
                f"propose_structure: {len(out)} core org(s) proposed"
                + (f" (recovered on retry {attempt})" if attempt > 1 else "")
            )
            break
        logger.warning(
            f"propose_structure: LLM returned no usable orgs (attempt {attempt}); "
            f"parsed_type={type(arr).__name__} "
            f"len={len(arr) if isinstance(arr, list) else 'n/a'}; "
            f"raw[:300]={(raw or '')[:300]!r}"
        )
    return out[:12]
