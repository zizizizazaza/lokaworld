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
import uuid

from flask import Blueprint, current_app, jsonify, request

try:  # in-app
    from ..services import population_builder as pb
    from ..services import population_store as store
except ImportError:  # standalone (tests load this module by path)
    import population_builder as pb
    import population_store as store

population_bp = Blueprint("population", __name__)


def _base():
    return current_app.config.get("POPULATION_BASE")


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
    personas, report = pb.build_population(
        marginals, size,
        geo_id=body.get("geo_id"),
        population_id=pop_id,
        rng_seed=int(body.get("rng_seed", 0)),
    )
    store.save_population(pop_id, personas, report, marginals=marginals,
                          meta={"region": body.get("region")}, base=_base())
    _, manifest = store.load_population(pop_id, base=_base())
    return jsonify({"success": True,
                    "data": {"population_id": pop_id, "manifest": manifest,
                             "calibration": report}})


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
