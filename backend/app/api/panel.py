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
    from ..services import org_simulation as osim
    from ..services.scoping import resolve_angle
except ImportError:  # standalone (tests)
    import org_builder as ob
    import org_panel as op
    import org_simulation as osim
    from scoping import resolve_angle

panel_bp = Blueprint("panel", __name__)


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


@panel_bp.route("/simulate", methods=["POST"])
def simulate():
    """Multi-agent org simulation: N staff per leaf → survey → roll up the tree."""
    body = request.get_json(force=True, silent=True) or {}
    topic = (body.get("topic") or "").strip()
    if not topic:
        return jsonify({"success": False, "error": "topic required"}), 400

    angle = resolve_angle(body.get("angle"))
    if not angle.is_organization:
        return jsonify({"success": False,
                        "error": "simulate needs an organization angle"}), 400

    complete_fn = _resolve_complete(body.get("model"))
    if complete_fn is None:
        return jsonify({"success": False, "error": "no LLM available (set LLM_API_KEY)"}), 503

    n = max(1, min(int(body.get("n", osim.DEFAULT_N)), 50))
    org_tree = ob.build_org_tree(angle, topic=topic, user_edits=body.get("org_user_edits"))
    if body.get("locale"):   # country/industry-specific departments
        org_tree = ob.localize_org_tree(org_tree, body["locale"], complete_fn=complete_fn)
    if body.get("focus"):   # boundary: only scenario-relevant departments simulate
        org_tree = ob.select_relevant_subtree(topic, org_tree, complete_fn=complete_fn)
    report = osim.run_org_simulation(topic, org_tree, n=n, angle=angle.value,
                                     complete_fn=complete_fn)
    report["org_tree"] = org_tree.model_dump()
    return jsonify({"success": True, "data": report})


@panel_bp.route("/simulate/stream", methods=["GET"])
def simulate_stream():
    """SSE: stream the org simulation process (per-department events) live.

    EventSource is GET-only, so params come via query string. The heavy work
    runs in a worker thread that pushes progress events onto a queue; the
    response generator drains the queue as `data:` SSE frames.
    """
    import json
    import queue
    import threading

    topic = (request.args.get("topic") or "").strip()
    if not topic:
        return jsonify({"success": False, "error": "topic required"}), 400
    angle = resolve_angle(request.args.get("angle"))
    if not angle.is_organization:
        return jsonify({"success": False, "error": "simulate needs an organization angle"}), 400
    complete_fn = _resolve_complete(request.args.get("model"))
    if complete_fn is None:
        return jsonify({"success": False, "error": "no LLM available (set LLM_API_KEY)"}), 503

    n = max(1, min(int(request.args.get("n", osim.DEFAULT_N)), 50))
    locale = request.args.get("locale") or None
    _flag = lambda k: (request.args.get(k) or "").lower() in ("1", "true", "yes")  # noqa: E731
    focus = _flag("focus")
    facts = _flag("facts")      # shared fact base for all departments
    hearing = _flag("hearing")  # cross-department revision round
    lang = "en" if str(request.args.get("lang", "")).lower().startswith("en") else "zh"
    _oe = request.args.get("org_user_edits")
    try:
        edits = json.loads(_oe) if _oe else None
    except (ValueError, TypeError):
        edits = None

    q: "queue.Queue" = queue.Queue()

    def worker():
        try:
            tree = ob.build_org_tree(angle, topic=topic, user_edits=edits)
            if locale:
                tree = ob.localize_org_tree(tree, locale, complete_fn=complete_fn)
            if focus:
                tree = ob.select_relevant_subtree(topic, tree, complete_fn=complete_fn)
            # analysis-report path: each department analyzes from its mandate →
            # chief-analyst synthesis → professional report (not a stance vote).
            report = op.run_org_panel(topic, tree, angle=angle.value,
                                      complete_fn=complete_fn, lang=lang,
                                      gather_facts=facts, hearing=hearing,
                                      progress_cb=lambda ev: q.put(ev))
            report["org_tree"] = tree.model_dump()
            q.put({"type": "done", "report": report})
        except Exception as e:  # noqa: BLE001
            q.put({"type": "error", "error": str(e)})
        q.put(None)

    threading.Thread(target=worker, daemon=True).start()

    def stream():
        while True:
            ev = q.get()
            if ev is None:
                break
            yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"

    return Response(stream(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
