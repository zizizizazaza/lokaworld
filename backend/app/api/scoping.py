"""
Scoping API (Phase 1.5) — drive the wizard: analyze a topic, then build a
confirmed SimulationScope (angle / geo / org tree / engine).

    POST /api/scoping/analyze  {topic}
        → {summary, scale, domains, suggested_angle, suggested_geo_level, needs_population}
    POST /api/scoping/build    {topic, angle, geo?, attach_population?, population_spec?,
                                engine?, org_user_edits?, analysis?}
        → SimulationScope
    POST /api/scoping/scope    {topic}   # analyze + draft in one hop

LLM hooks resolve from app config (`SCOPING_ANALYZE_FN`, `SCOPING_ORG_EXTEND_FN`)
for tests; otherwise the LLM adapter (degrades to safe defaults / template-only
without keys).
"""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

try:  # in-app
    from ..services import scoping as sc
    from ..services.population_models import GeoScope
except ImportError:  # standalone (tests)
    import scoping as sc
    from population_models import GeoScope

scoping_bp = Blueprint("scoping", __name__)


def _analyze_fn():
    return current_app.config.get("SCOPING_ANALYZE_FN")


def _org_extend_fn():
    return current_app.config.get("SCOPING_ORG_EXTEND_FN")


@scoping_bp.route("/analyze", methods=["POST"])
def analyze():
    body = request.get_json(force=True, silent=True) or {}
    topic = (body.get("topic") or "").strip()
    if not topic:
        return jsonify({"success": False, "error": "topic required"}), 400
    return jsonify({"success": True,
                    "data": sc.analyze_topic(topic, analyze_fn=_analyze_fn())})


def _build_from_body(body):
    topic = (body.get("topic") or "").strip()
    angle = sc.resolve_angle(body.get("angle"))
    geo = None
    if body.get("geo"):
        geo = GeoScope.model_validate(body["geo"])
    return sc.build_scope(
        topic, angle,
        analysis=body.get("analysis"),
        geo=geo,
        attach_population=bool(body.get("attach_population", False)),
        population_spec=body.get("population_spec"),
        engine=body.get("engine"),
        org_extend_fn=_org_extend_fn(),
        org_user_edits=body.get("org_user_edits"),
    )


@scoping_bp.route("/build", methods=["POST"])
def build():
    body = request.get_json(force=True, silent=True) or {}
    if not (body.get("topic") or "").strip():
        return jsonify({"success": False, "error": "topic required"}), 400
    try:
        scope = _build_from_body(body)
    except Exception as e:  # bad geo / payload
        return jsonify({"success": False, "error": f"invalid scope: {e}"}), 400
    return jsonify({"success": True, "data": scope.model_dump()})


@scoping_bp.route("/scope", methods=["POST"])
def scope():
    body = request.get_json(force=True, silent=True) or {}
    topic = (body.get("topic") or "").strip()
    if not topic:
        return jsonify({"success": False, "error": "topic required"}), 400
    out = sc.scope_from_topic(topic, analyze_fn=_analyze_fn(),
                              org_extend_fn=_org_extend_fn())
    return jsonify({"success": True,
                    "data": {"analysis": out["analysis"],
                             "scope": out["scope"].model_dump()}})
