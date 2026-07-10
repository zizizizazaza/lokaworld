"""
Population API (Phase 1).

Build / inspect / list census-calibrated synthetic populations.

    POST /api/population/build         {marginals, size, geo_id?, population_id?, region?}
    GET  /api/population/<id>          manifest + calibration report
    GET  /api/population/<id>/personas ?offset&limit  (paged)
    GET  /api/population/list

Build is L1-only here (hard demographics, no LLM) so it runs without API keys;
the LLM upper-layer generation (L2-L4) and a subprocess path for large N are
wired in a later step. `POPULATION_BASE` in app config overrides the storage
root (used by tests).
"""

from __future__ import annotations

import json
import threading
import uuid

from flask import Blueprint, current_app, jsonify, request

try:  # in-app
    from ..services import population_store as store
    from ..services import population_service as ps
except ImportError:  # standalone (tests load this module by path)
    import population_store as store
    import population_service as ps

population_bp = Blueprint("population", __name__)


def _base():
    return current_app.config.get("POPULATION_BASE")


def _resolve_complete():
    """A (system,user)->str completion fn for deep persona generation, or None."""
    fn = current_app.config.get("POPULATION_COMPLETE_FN")
    if fn is not None:
        return fn
    import os
    if not (os.environ.get("LLM_API_KEY") or os.environ.get("LLM_POOL_ENDPOINTS")):
        return None
    try:
        from ..services.llm_adapter import complete
    except ImportError:
        try:
            from llm_adapter import complete
        except ImportError:
            return None
    return complete


def _run_async(fn, *args, **kwargs):
    threading.Thread(target=fn, args=args, kwargs=kwargs, daemon=True).start()


@population_bp.route("/build", methods=["POST"])
def build():
    body = request.get_json(force=True, silent=True) or {}
    marginals = body.get("marginals")
    if not marginals or not isinstance(marginals, dict):
        return jsonify({"success": False, "error": "marginals (dict) required"}), 400
    try:
        size = int(body.get("size", 1000))
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "size must be an int"}), 400

    pop_id = body.get("population_id") or f"pop-{uuid.uuid4().hex[:8]}"
    deep = bool(body.get("deep"))
    complete_fn = _resolve_complete() if deep else None
    if deep and complete_fn is None:
        return jsonify({"success": False,
                        "error": "deep=true needs an LLM (set LLM_API_KEY)"}), 503

    kwargs = dict(geo_id=body.get("geo_id"), deep=deep, complete_fn=complete_fn,
                  base=_base(), rng_seed=int(body.get("rng_seed", 0)),
                  meta={"region": body.get("region")})

    # Large / deep builds run in the background so the request returns fast.
    if bool(body.get("async")) or size > 1500 or deep:
        _run_async(ps.build_population_job, pop_id, marginals, size, **kwargs)
        return jsonify({"success": True,
                        "data": {"population_id": pop_id, "status": "building"}})

    result = ps.build_population_job(pop_id, marginals, size, **kwargs)
    if result.get("status") == "failed":
        return jsonify({"success": False, "error": result.get("error")}), 500
    _, manifest = store.load_population(pop_id, base=_base())
    return jsonify({"success": True, "data": {"population_id": pop_id, "manifest": manifest}})


@population_bp.route("/build-geo", methods=["POST"])
def build_geo():
    """Build one sub-population per GeoScope leaf, under a single population id."""
    body = request.get_json(force=True, silent=True) or {}
    geo = body.get("geo")
    unit_marginals = body.get("unit_marginals")
    if not geo or not isinstance(unit_marginals, dict) or not unit_marginals:
        return jsonify({"success": False, "error": "geo and unit_marginals required"}), 400

    pop_id = body.get("population_id") or f"pop-{uuid.uuid4().hex[:8]}"
    deep = bool(body.get("deep"))
    complete_fn = _resolve_complete() if deep else None
    if deep and complete_fn is None:
        return jsonify({"success": False, "error": "deep=true needs an LLM (set LLM_API_KEY)"}), 503

    kwargs = dict(sizes=body.get("sizes"), default_size=int(body.get("default_size", 500)),
                  deep=deep, complete_fn=complete_fn, base=_base(),
                  rng_seed=int(body.get("rng_seed", 0)))

    if bool(body.get("async", True)):   # multi-geo defaults to async (heavier)
        _run_async(ps.build_geo_population_job, pop_id, geo, unit_marginals, **kwargs)
        return jsonify({"success": True, "data": {"population_id": pop_id, "status": "building"}})

    result = ps.build_geo_population_job(pop_id, geo, unit_marginals, **kwargs)
    status = 200 if result.get("status") == "completed" else 500
    return jsonify({"success": result.get("status") == "completed", "data": result}), status


@population_bp.route("/<pop_id>", methods=["GET"])
def get_population(pop_id):
    try:
        _, manifest = store.load_population(pop_id, base=_base())
    except FileNotFoundError:
        return jsonify({"success": False, "error": "not found"}), 404
    calib_path = store.population_dir(pop_id, _base()) / "calibration.json"
    calibration = json.loads(calib_path.read_text(encoding="utf-8")) if calib_path.is_file() else {}
    return jsonify({"success": True, "data": {"manifest": manifest, "calibration": calibration}})


@population_bp.route("/<pop_id>/personas", methods=["GET"])
def get_personas(pop_id):
    try:
        personas, _ = store.load_population(pop_id, base=_base())
    except FileNotFoundError:
        return jsonify({"success": False, "error": "not found"}), 404
    offset = max(0, request.args.get("offset", 0, type=int))
    limit = min(500, max(1, request.args.get("limit", 50, type=int)))
    page = personas[offset:offset + limit]
    return jsonify({"success": True,
                    "data": {"total": len(personas), "offset": offset, "limit": limit,
                             "personas": [p.model_dump() for p in page]}})


@population_bp.route("/list", methods=["GET"])
def list_populations():
    return jsonify({"success": True, "data": store.list_populations(base=_base())})
