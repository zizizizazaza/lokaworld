"""
Survey API (Phase 1).

Run a parallel "AI interview" over a stored population and read aggregated
results.

    POST /api/survey/run            {population_id, questions[], conditions?, sample_size?, survey_id?}
    GET  /api/survey/<id>/results   weighted distributions / CI / condition compare
    GET  /api/survey/<id>/responses ?offset&limit  (paged raw answers)

The LLM call is resolved from app config key `SURVEY_LLM_CALL` (a callable
`(system, user) -> str`); tests inject a mock. In the real app it is wired to
the LLMPool. If unavailable, /run returns 503 rather than crashing.
`POPULATION_BASE` / `SURVEY_BASE` config keys override storage roots.
"""

from __future__ import annotations

import uuid

from flask import Blueprint, Response, current_app, jsonify, request

try:  # in-app
    from ..services import population_store as store
    from ..services import survey_aggregator as agg
    from ..services import population_builder as pb
    from ..services.survey_engine import Survey, run_survey
    from ..services.population_models import GeoScope
except ImportError:  # standalone (tests)
    import population_store as store
    import survey_aggregator as agg
    import population_builder as pb
    from survey_engine import Survey, run_survey
    from population_models import GeoScope

survey_bp = Blueprint("survey", __name__)


def _pop_base():
    return current_app.config.get("POPULATION_BASE")


def _survey_base():
    return current_app.config.get("SURVEY_BASE") or current_app.config.get("POPULATION_BASE")


def _resolve_llm_call():
    """Mock/real LLM call from config, else the LLMPool-backed adapter, else None."""
    fn = current_app.config.get("SURVEY_LLM_CALL")
    if fn is not None:
        return fn
    import os
    # No credentials configured → signal 503 rather than silently blank answers.
    if not (os.environ.get("LLM_API_KEY") or os.environ.get("LLM_POOL_ENDPOINTS")):
        return None
    try:
        from ..services.llm_adapter import survey_llm_call
    except ImportError:
        try:
            from llm_adapter import survey_llm_call
        except ImportError:
            return None
    return survey_llm_call


@survey_bp.route("/run", methods=["POST"])
def run():
    body = request.get_json(force=True, silent=True) or {}
    population_id = body.get("population_id")
    questions = body.get("questions")
    if not population_id or not questions:
        return jsonify({"success": False, "error": "population_id and questions required"}), 400

    try:
        personas, _ = store.load_population(population_id, base=_pop_base())
    except FileNotFoundError:
        return jsonify({"success": False, "error": f"population not found: {population_id}"}), 404

    llm_call = _resolve_llm_call()
    if llm_call is None:
        return jsonify({"success": False, "error": "no LLM available (set SURVEY_LLM_CALL or LLMPool keys)"}), 503

    survey_id = body.get("survey_id") or f"sv-{uuid.uuid4().hex[:8]}"
    try:
        survey = Survey(survey_id=survey_id, population_id=population_id,
                        questions=questions, conditions=body.get("conditions"),
                        sample_size=body.get("sample_size"))
    except Exception as e:  # bad question schema
        return jsonify({"success": False, "error": f"invalid survey: {e}"}), 400

    responses = run_survey(survey, personas, llm_call,
                           rng_seed=int(body.get("rng_seed", 0)))
    store.save_survey(survey_id, responses,
                      meta={"population_id": population_id, "survey": survey.model_dump()},
                      base=_survey_base())
    return jsonify({"success": True,
                    "data": {"survey_id": survey_id, "n_responses": len(responses)}})


@survey_bp.route("/stream", methods=["GET"])
def stream():
    """SSE: build a calibrated population from marginals, run the poll with live
    progress, then aggregate — so the population path shows its process too.

    Query: topic, marginals(JSON), question, options(JSON), size.
    """
    import json
    import queue
    import threading

    llm_call = _resolve_llm_call()
    if llm_call is None:
        return jsonify({"success": False, "error": "no LLM available (set LLM_API_KEY)"}), 503

    topic = (request.args.get("topic") or "").strip()
    try:
        marginals = json.loads(request.args.get("marginals") or "{}")
    except (ValueError, TypeError):
        marginals = {}
    try:
        options = json.loads(request.args.get("options") or "[]")
    except (ValueError, TypeError):
        options = []
    question = (request.args.get("question") or "").strip() or f"关于「{topic}」，你的选择是？"
    if not (isinstance(options, list) and len(options) >= 2):
        return jsonify({"success": False, "error": "need >=2 poll options"}), 400
    if not marginals:
        return jsonify({"success": False, "error": "need marginals (run analyze first)"}), 400
    size = max(20, min(int(request.args.get("size", 300)), 1000))

    q: "queue.Queue" = queue.Queue()

    def worker():
        try:
            q.put({"type": "start", "size": size})
            personas, _ = pb.build_population(marginals, size, population_id="stream")
            q.put({"type": "built", "n": len(personas), "axes": list(marginals.keys())})
            survey = Survey(survey_id="stream", population_id="stream", questions=[{
                "qid": "q1", "type": "single_choice", "text": question,
                "options": options, "context": topic}])
            responses = run_survey(survey, personas, llm_call,
                                   progress_cb=lambda ev: q.put({"type": "progress", **ev}))
            summary = agg.summarize(survey, responses, personas=personas)
            q.put({"type": "done", "summary": summary, "n": len(responses),
                   "question": question, "options": options})
        except Exception as e:  # noqa: BLE001
            q.put({"type": "error", "error": str(e)})
        q.put(None)

    threading.Thread(target=worker, daemon=True).start()

    def gen():
        while True:
            ev = q.get()
            if ev is None:
                break
            yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"

    return Response(gen(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def _load_survey_and_pop(survey_id):
    responses = store.load_survey_responses(survey_id, base=_survey_base())
    import json
    manifest = json.loads(
        (store.survey_dir(survey_id, _survey_base()) / "manifest.json").read_text(encoding="utf-8"))
    survey = Survey.model_validate(manifest["survey"])
    personas, geo = [], None
    try:
        personas, pop_manifest = store.load_population(manifest.get("population_id", ""), base=_pop_base())
        if pop_manifest.get("geo"):
            geo = GeoScope.model_validate(pop_manifest["geo"])
    except (FileNotFoundError, KeyError):
        pass
    return responses, survey, personas, geo


@survey_bp.route("/<survey_id>/results", methods=["GET"])
def results(survey_id):
    try:
        responses, survey, personas, geo = _load_survey_and_pop(survey_id)
    except FileNotFoundError:
        return jsonify({"success": False, "error": "not found"}), 404
    summary = agg.summarize(survey, responses, personas=personas or None, geo_scope=geo)
    if survey.conditions:
        for q in survey.questions:
            if q.type in ("single_choice", "multi_choice"):
                summary["questions"][q.qid]["conditions"] = agg.compare_conditions(
                    responses, q.qid, options=q.options)
    return jsonify({"success": True, "data": summary})


@survey_bp.route("/<survey_id>/responses", methods=["GET"])
def responses(survey_id):
    try:
        rs = store.load_survey_responses(survey_id, base=_survey_base())
    except FileNotFoundError:
        return jsonify({"success": False, "error": "not found"}), 404
    offset = max(0, request.args.get("offset", 0, type=int))
    limit = min(500, max(1, request.args.get("limit", 50, type=int)))
    return jsonify({"success": True,
                    "data": {"total": len(rs), "offset": offset, "limit": limit,
                             "responses": [r.model_dump() for r in rs[offset:offset + limit]]}})
