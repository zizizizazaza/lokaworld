"""
Org-Panel API — run a multi-department analysis for an organization angle.

    POST /api/panel/run  {topic, angle, org_user_edits?}
        → builds the org tree (template + user edits), runs each department as
          an analyst from its mandate, synthesizes a professional multi-angle
          report with a machine-readable prediction block.

Needs an organization angle (government / company / institution) and an LLM
(config `PANEL_COMPLETE_FN` for tests, else the adapter → 503 without a key).
"""

from __future__ import annotations

from flask import Blueprint, Response, current_app, jsonify, request

try:  # in-app
    from ..services import org_builder as ob
    from ..services import org_panel as op
    from ..services.scoping import resolve_angle
    from ..utils.auth import internal_or_admin_guard as _panel_auth_guard
except ImportError:  # standalone (tests)
    import org_builder as ob
    import org_panel as op
    from scoping import resolve_angle
    _panel_auth_guard = None

panel_bp = Blueprint("panel", __name__)


@panel_bp.before_request
def _require_panel_auth():
    """Guard /api/panel/* in production (admin token or internal secret).

    Standalone unit tests (test_api_panel.py) load panel.py outside the
    app package or inject PANEL_COMPLETE_FN directly.
    """
    if _panel_auth_guard is None:
        return None
    if current_app.config.get("PANEL_COMPLETE_FN") is not None:
        return None
    return _panel_auth_guard()


def _resolve_complete(model=None):
    """Complete fn: test override → specific model (arena) → pool default → None."""
    fn = current_app.config.get("PANEL_COMPLETE_FN")
    if fn is not None:
        return fn
    import os
    if not (os.environ.get("LLM_API_KEY") or os.environ.get("LLM_POOL_ENDPOINTS")):
        return None
    try:
        from ..services import llm_adapter as la
    except ImportError:
        try:
            import llm_adapter as la
        except ImportError:
            return None
    return la.complete_for(model) if model else la.complete


@panel_bp.route("/run", methods=["POST"])
def run():
    body = request.get_json(force=True, silent=True) or {}
    topic = (body.get("topic") or "").strip()
    if not topic:
        return jsonify({"success": False, "error": "topic required"}), 400

    angle = resolve_angle(body.get("angle"))
    if not angle.is_organization:
        return jsonify({"success": False,
                        "error": "panel needs an organization angle "
                                 "(government/company/institution/market)"}), 400

    complete_fn = _resolve_complete(body.get("model"))
    if complete_fn is None:
        return jsonify({"success": False, "error": "no LLM available (set LLM_API_KEY)"}), 503

    org_tree = ob.build_org_tree(angle, topic=topic,
                                 user_edits=body.get("org_user_edits"))
    if body.get("locale"):   # country/industry-specific departments
        org_tree = ob.localize_org_tree(org_tree, body["locale"], complete_fn=complete_fn)
    if body.get("focus"):   # boundary: only scenario-relevant departments
        org_tree = ob.select_relevant_subtree(topic, org_tree, complete_fn=complete_fn)
    lang = "en" if str(body.get("lang", "")).lower().startswith("en") else "zh"
    report = op.run_org_panel(topic, org_tree, angle=angle.value, complete_fn=complete_fn, lang=lang,
                              gather_facts=bool(body.get("facts")),
                              hearing=bool(body.get("hearing")))
    report["org_tree"] = org_tree.model_dump()
    return jsonify({"success": True, "data": report})
