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

AnalyzeFn = Callable[[str, str], str]   # (system, user) -> text
_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)

_ANALYZE_SYS = (
    "你是模拟需求分析助手。阅读一个话题，判断它该从什么角度模拟、涉及哪些领域、"
    "地理粒度，以及是否需要模拟民众反应。只输出 JSON，不要多余文字。"
)


def _analyze_user(topic: str) -> str:
    return (
        f"话题：{topic}\n输出 JSON：\n"
        "{\n"
        '  "summary": "<一句话概括>",\n'
        '  "scale": "small|medium|large",\n'
        '  "domains": ["<相关领域>"],\n'
        '  "suggested_angle": "population|company|government|institution",\n'
        '  "suggested_geo_level": "none|country|state|district",\n'
        '  "needs_population": true|false\n'
        "}"
    )


def analyze_topic(topic: str, *, analyze_fn: Optional[AnalyzeFn] = None) -> Dict[str, Any]:
    """
    Analyze a topic into a structured hint dict. Falls back to safe defaults
    (population angle, medium scale) when no LLM is available or parsing fails.
    """
    default = {"summary": topic, "scale": "medium", "domains": [],
               "suggested_angle": "population", "suggested_geo_level": "none",
               "needs_population": True}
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
