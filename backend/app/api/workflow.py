"""
Workflow planning endpoints (M1).

Routes (mounted at /api/workflow):
    POST /api/workflow/plan      — Manager Agent plans a DAG for a question
    POST /api/workflow/refine    — apply a user instruction to an existing DAG
    GET  /api/workflow/<id>      — retrieve a cached DAG (if we've planned it
                                    in this process)

M1 deliberately does not include /run — execution is M2.

DAGs are cached in-process by workflow_id so the frontend's "refine"
step doesn't need to round-trip the full DAG. A production deployment
would use redis/sqlite; for a single-process self-hosted tool the
in-memory dict is fine and expires on restart.
"""

from __future__ import annotations

import threading
from typing import Dict

from flask import g, jsonify, request
from pydantic import ValidationError

from . import workflow_bp
from ..config import Config
from ..models.workflow import WorkflowDAG
from ..services.workflow_planner import plan_workflow, plan_personal_dag, plan_v2_dag, refine_workflow
from ..services.workflow_executor import (
    _LIVE_STATUSES,
    start_run,
    reserve_run,
    discard_reserved_run,
    keep_alive,
    read_run_status,
    read_run_timeline,
    resolve_decision,
    request_cancel,
)
from ..utils.auth import login_required
from ..utils.locale import get_locale
from ..utils.logger import get_logger

logger = get_logger("mirofish.api.workflow")

_DAG_CACHE: Dict[str, WorkflowDAG] = {}
_CACHE_LOCK = threading.Lock()


def _invite_gate_response():
    """Shared invite gate for the Studio entry endpoints (intake-triage,
    analyze-topic, analyze-personal, plan, refine, run)."""
    from ..utils.auth import require_invite_or_403
    return require_invite_or_403()


def _workflow_rate_limit(scope: str = "workflow_llm", limit: int = 20):
    from ..utils.auth import is_admin_request, is_internal_request
    from ..utils.rate_limit import enforce_rate_limit
    if is_internal_request() or is_admin_request():
        return None
    return enforce_rate_limit(scope, limit=limit, window_sec=60, by="user_and_ip")


# Shared-disk sidecar for the DAG cache. /plan and /run can land on different
# gunicorn workers; the in-process dict can't cross that boundary, and the
# client-provided `dag` body is only a best-effort fallback. Persisting every
# planned DAG under uploads/_dags/ lets any worker rehydrate on cache miss.
def _dag_store_dir():
    from pathlib import Path
    d = Path(__file__).resolve().parents[2] / "uploads" / "_dags"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _persist_dag(dag: WorkflowDAG) -> None:
    try:
        if not _is_safe_id(str(dag.workflow_id or "")):
            logger.warning(f"refused to persist dag with unsafe id: {dag.workflow_id!r}")
            return
        root = _dag_store_dir().resolve()
        target = (root / f"{dag.workflow_id}.json").resolve()
        if target.parent != root:
            logger.warning(f"refused to persist dag outside store: {dag.workflow_id!r}")
            return
        target.write_text(dag.model_dump_json(), encoding="utf-8")
    except Exception as e:  # noqa: BLE001 — persistence is best-effort
        logger.warning(f"could not persist dag {dag.workflow_id}: {e}")


def _load_dag(workflow_id: str):
    if not _is_safe_id(str(workflow_id or "")):
        return None
    root = _dag_store_dir().resolve()
    path = (root / f"{workflow_id}.json").resolve()
    if path.parent != root or not path.is_file():
        return None
    try:
        return WorkflowDAG.model_validate_json(path.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"could not load persisted dag {workflow_id}: {e}")
        return None


def _cache_get_dag(workflow_id: str):
    """Cache lookup with shared-disk fallback (multi-worker safe)."""
    with _CACHE_LOCK:
        dag = _DAG_CACHE.get(workflow_id)
    if dag is None:
        dag = _load_dag(workflow_id)
        if dag is not None:
            with _CACHE_LOCK:
                _DAG_CACHE[dag.workflow_id] = dag
    return dag


def _concurrent_run_block(user_id: str, exclude_run_id: str = None):
    """Return a 429 concurrent_run_blocked response tuple if `user_id` already
    has a running Project row, else None. `exclude_run_id` skips the caller's
    OWN reserved run (so /run doesn't 429 on the row /plan just reserved for it).

    One in-progress run per user: each spends real LLM tokens + a long-lived
    daemon thread, so a second parallel run is almost always a misclick. The
    slot is claimed at reservation (eager /plan) and re-checked at /run.
    Best-effort — a DB error returns None (don't hard-block on infra hiccups).
    """
    try:
        from ..db import session_scope
        from ..models_db import Project
        with session_scope() as s:
            q = s.query(Project).filter(
                Project.owner_id == user_id,
                Project.status == 'running',
            )
            if exclude_run_id:
                q = q.filter(Project.run_id != exclude_run_id)
            existing = q.order_by(Project.created_at.desc()).first()
            if existing is not None:
                return jsonify({
                    "success": False,
                    "code": "concurrent_run_blocked",
                    "error": "You already have a run in progress. "
                             "Cancel it or wait for it to finish.",
                    "active_run_id": existing.run_id,
                    "active_project_id": existing.id,
                }), 429
    except Exception as e:
        logger.warning(f"concurrency check skipped (db error): {e}")
    return None


@workflow_bp.route("/plan", methods=["POST"])
@login_required
def workflow_plan():
    """
    Body (JSON):
      question:          str, required
      mode:              "sandbox" | "community" | "user"   (default "sandbox")
      agent_count:       int in [10, 10000]                 (default 2000)
      max_rounds:        int in [5, 500]                    (default 40)
      time_horizon:      "1w" | "2w" | "4w" | "12w" | "52w" (default "4w")
      confidence_level:  80 | 90 | 95 | 99                  (default 80)

    Returns:
      { success: true, data: { ...dag, total_est_minutes } }
    """
    try:
        # Invite gate (per-user, persistent). Defense in depth — the entry
        # endpoints already gate, but /plan can be hit directly.
        gated = _invite_gate_response()
        if gated is not None:
            return gated
        rl = _workflow_rate_limit("workflow_llm", limit=20)
        if rl is not None:
            return rl
        from ..utils.auth import check_daily_run_quota_or_429
        quota_block = check_daily_run_quota_or_429(getattr(g, "user_id", None))
        if quota_block is not None:
            return quota_block

        body = request.get_json(silent=True) or {}
        question = (body.get("question") or "").strip()
        if not question:
            return jsonify({"success": False,
                            "error": "question is required"}), 400

        mode = body.get("mode") or "sandbox"
        if mode not in ("sandbox", "community", "user"):
            return jsonify({"success": False,
                            "error": f"invalid mode: {mode}"}), 400

        # 经济模拟 / 个人决策 / Loka World 2.0 (v2) — the user's explicit choice
        # in the UI. Personal and V2 runs get fixed pure-Python DAGs and never
        # touch the economic Manager Agent planner.
        sim_kind = str(body.get("sim_kind") or "economic").lower().strip()
        if sim_kind not in ("economic", "personal", "v2"):
            return jsonify({"success": False,
                            "error": f"invalid sim_kind: {sim_kind}"}), 400
        if sim_kind == "personal":
            return _plan_personal(question, mode, body)
        if sim_kind == "v2":
            return _plan_v2(question, mode, body)

        agent_count = int(body.get("agent_count") or 2000)
        max_rounds = int(body.get("max_rounds") or 40)

        from ..services.horizon_utils import normalize_horizon
        raw_horizon = body.get("time_horizon") or "4w"
        time_horizon = normalize_horizon(raw_horizon, strict=True)
        if not time_horizon:
            return jsonify({"success": False,
                            "error": f"invalid time_horizon: {raw_horizon} (expected e.g. 4w, 12w, 6m, 52w, 3y, 5y, 10y, 20y)"}), 400

        try:
            confidence_level = int(body.get("confidence_level") or 80)
        except (TypeError, ValueError):
            confidence_level = 80
        if confidence_level not in (80, 90, 95, 99):
            return jsonify({"success": False,
                            "error": f"invalid confidence_level: {confidence_level}"}), 400

        scenario_mode = (body.get("scenario_mode")
                         or Config.DEFAULT_SCENARIO_MODE).lower()
        if scenario_mode not in Config.SCENARIO_MODES:
            scenario_mode = Config.DEFAULT_SCENARIO_MODE

        economic_models = body.get("economic_models") or []
        if not isinstance(economic_models, list):
            economic_models = []
        # Sanitize: keep only short string keys from a known set.
        _ALLOWED_MODELS = {"io", "cge", "mc", "dsge", "var"}
        economic_models = [
            str(m).lower()[:8] for m in economic_models
            if str(m).lower() in _ALLOWED_MODELS
        ]

        analysis_focus = body.get("analysis_focus") or []
        if not isinstance(analysis_focus, list):
            analysis_focus = []
        # Sanitize: keep only known focus dimension keys (must match the
        # chips' data-val in input.js).
        _ALLOWED_FOCUS = {"economic", "risk", "strategy", "social",
                          "markets", "stakeholders", "policy"}
        analysis_focus = [
            str(f).lower()[:16] for f in analysis_focus
            if str(f).lower() in _ALLOWED_FOCUS
        ]

        # Optional uploaded-document text. Frontend extracts it via
        # /api/project/extract-doc-text and forwards the result here.
        # Capped at 20k chars defensively — stakeholder_expander will
        # trim further to its own prompt budget. Anything bigger is
        # almost certainly noise the LLM can't use anyway.
        doc_text = body.get("doc_text") or ""
        if not isinstance(doc_text, str):
            doc_text = ""
        doc_text = doc_text.strip()[:20000] or None

        # Eager reservation: Studio sets eager_run so the run's placeholder
        # Project row + one-run slot are created NOW, before the (slow) planning
        # LLM call — so the dashboard shows the run and a mid-plan reattach can
        # find it, instead of the "invisible until /run" window. /run reuses this
        # run_id. Legacy callers (no eager_run) behave exactly as before.
        eager_run = bool(body.get("eager_run"))
        reserved_run_id = None
        if eager_run and g.user_id:
            blocked = _concurrent_run_block(g.user_id)
            if blocked is not None:
                return blocked
            reserved_run_id = reserve_run(g.user_id, question)

        try:
            # Planning can outlast reconcile's 120s heartbeat grace — one LLM
            # attempt alone has been measured at ~40s, and the planner retries
            # up to three times. Without a beat running here the reserved row
            # gets healed to "interrupted" mid-plan.
            with keep_alive(reserved_run_id):
                dag = plan_workflow(
                    question=question, mode=mode,
                    agent_count=agent_count, max_rounds=max_rounds,
                    time_horizon=time_horizon,
                    confidence_level=confidence_level,
                    scenario_mode=scenario_mode,
                    economic_models=economic_models,
                    analysis_focus=analysis_focus,
                )
        except Exception:
            # Planning failed before the run ever started — undo the eager
            # reservation so it doesn't linger as a phantom 'running' row.
            if reserved_run_id:
                discard_reserved_run(reserved_run_id)
            raise
        # plan_workflow doesn't take doc_text directly (the planner only
        # needs the question), but we want it available at run time. So
        # stamp it onto the DAG after planning. The DAG is what
        # workflow_executor reads in start_run() to build NodeContext.
        if doc_text:
            dag.doc_text = doc_text

        # User-confirmed topic analysis (angle + edited structure) from the
        # Scenario page's confirm step — rides the DAG into the run.
        _ta = body.get("topic_analysis")
        if isinstance(_ta, dict) and _ta:
            dag.topic_analysis = _ta

        # Report audience — the studio's "Who's asking?" answer. Display/
        # framing only (ReportAgent); never touches simulation structure.
        _aud = str(body.get("audience") or "").lower().strip()
        if _aud in ("individual", "organization"):
            dag.audience = _aud

        # Specific reader seat (studio Step 3) — free text, so no enum check;
        # just trim and cap so a pasted essay can't bloat the DAG/prompt.
        _persp = str(body.get("perspective") or "").strip()
        if _persp:
            dag.perspective = _persp[:300]

        with _CACHE_LOCK:
            _DAG_CACHE[dag.workflow_id] = dag
        _persist_dag(dag)

        data = dag.to_public_dict()
        # Hand the reserved run_id back so the client can pass it to /run
        # (which reuses the row) — kept OUT of the cached DAG object above so
        # the DAG schema stays clean.
        if reserved_run_id:
            data["run_id"] = reserved_run_id
        return jsonify({"success": True, "data": data})
    except ValidationError as e:
        logger.warning(f"plan validation failed: {e}")
        return jsonify({"success": False, "error": str(e)}), 400
    except Exception as e:
        logger.error(f"plan failed: {e}", exc_info=True)
        return jsonify({"success": False, "error": str(e)}), 500


def _plan_personal(question: str, mode: str, body: dict):
    """/plan for sim_kind == "personal". Same eager-reservation contract as the
    economic path so Studio's plan → run handshake is identical."""
    from ..services.personal import person_profile as _pp
    from ..services.personal import decision_model as _dm
    given = body.get("personal_profile")
    profile = None
    if isinstance(given, dict) and given:
        if given.get("kind") == "safety":
            profile = given                          # the run stops on it, with the message
        elif given.get("template") or given.get("inputs"):
            profile = _dm.normalize_card(given, question)     # v2 decision card
        else:
            profile = _pp.normalize(given, question)          # v1 startup profile

    reserved_run_id = None
    if bool(body.get("eager_run")) and g.user_id:
        blocked = _concurrent_run_block(g.user_id)
        if blocked is not None:
            return blocked
        reserved_run_id = reserve_run(g.user_id, question)
    try:
        dag = plan_personal_dag(question, mode=mode, personal_profile=profile)
    except Exception:
        if reserved_run_id:
            discard_reserved_run(reserved_run_id)
        raise
    with _CACHE_LOCK:
        _DAG_CACHE[dag.workflow_id] = dag
    _persist_dag(dag)
    data = dag.to_public_dict()
    if reserved_run_id:
        data["run_id"] = reserved_run_id
    return jsonify({"success": True, "data": data})


def _plan_v2(question: str, mode: str, body: dict):
    """/plan for sim_kind == "v2" (Loka World 2.0 pure-Python 4-node DAG).
    Preserves the exact same eager-reservation and concurrency contract."""
    from ..services.horizon_utils import normalize_horizon

    try:
        agent_count = max(10, min(500, int(body.get("agent_count") or 100)))
    except (TypeError, ValueError):
        agent_count = 100
    try:
        max_rounds = max(2, min(24, int(body.get("max_rounds") or 6)))
    except (TypeError, ValueError):
        max_rounds = 6

    raw_horizon = body.get("time_horizon") or "12w"
    time_horizon = normalize_horizon(raw_horizon, strict=True)
    if not time_horizon:
        return jsonify({
            "success": False,
            "error": f"invalid time_horizon: {raw_horizon} (expected e.g. 4w, 12w, 6m, 52w, 3y)",
        }), 400

    raw_models = body.get("economic_models") or []
    if not isinstance(raw_models, list):
        raw_models = []
    _ALLOWED_MODELS = {"io", "cge", "mc", "dsge", "var"}
    economic_models = [
        str(m).lower()[:8] for m in raw_models
        if str(m).lower() in _ALLOWED_MODELS
    ]

    scope = str(body.get("scope") or "world").lower().strip()
    if scope not in ("personal", "org", "world"):
        scope = "world"

    raw_slots = body.get("slots")
    slots = raw_slots if isinstance(raw_slots, dict) else None
    seed_label = str(body.get("seed_label") or "").strip()[:200]

    doc_text = body.get("doc_text") or ""
    if not isinstance(doc_text, str):
        doc_text = ""
    doc_text = doc_text.strip()[:20000] or None

    raw_ta = body.get("topic_analysis")
    topic_analysis = raw_ta if isinstance(raw_ta, dict) and raw_ta else None

    video_ratio = str(body.get("video_ratio") or "16:9").strip()
    if video_ratio not in ("16:9", "9:16", "1:1"):
        video_ratio = "16:9"
    sub_lang = str(body.get("sub_lang") or "bi").strip().lower()
    if sub_lang not in ("bi", "zh", "en"):
        sub_lang = "bi"

    reserved_run_id = None
    if bool(body.get("eager_run")) and g.user_id:
        blocked = _concurrent_run_block(g.user_id)
        if blocked is not None:
            return blocked
        reserved_run_id = reserve_run(g.user_id, question)
    try:
        dag = plan_v2_dag(
            question=question,
            mode=mode,
            agent_count=agent_count,
            max_rounds=max_rounds,
            time_horizon=time_horizon,
            economic_models=economic_models,
            scope=scope,
            slots=slots,
            seed_label=seed_label,
            doc_text=doc_text,
            topic_analysis=topic_analysis,
            video_ratio=video_ratio,
            sub_lang=sub_lang,
        )
    except Exception:
        if reserved_run_id:
            discard_reserved_run(reserved_run_id)
        raise

    with _CACHE_LOCK:
        _DAG_CACHE[dag.workflow_id] = dag
    _persist_dag(dag)
    data = dag.to_public_dict()
    if reserved_run_id:
        data["run_id"] = reserved_run_id
    return jsonify({"success": True, "data": data})


@workflow_bp.route("/analyze-personal", methods=["POST"])
@login_required
def workflow_analyze_personal():
    """Personal-decision counterpart of /analyze-topic: structure ANY personal
    question for the decision card (services/personal/decision_model.analyze).

    Body: {question}
    Returns: {kind: "decision"|"safety", template, lang, summary, options[],
              inputs[], dimensions[], variants[], currency, horizon_years, sim,
              missing[], message (safety only), profile (startup template only)}"""
    gated = _invite_gate_response()
    if gated is not None:
        return gated
    rl = _workflow_rate_limit("workflow_llm", limit=20)
    if rl is not None:
        return rl
    body = request.get_json(silent=True) or {}
    question = (body.get("question") or "").strip()
    force_mode = (body.get("force_mode") or "").strip() or None
    force_submode = (body.get("force_submode") or "").strip() or None
    if not question:
        return jsonify({"success": False, "error": "question is required"}), 400
    try:
        from ..services.personal import decision_model as _dm
        from ..services.llm_adapter import complete as _complete
        info = _dm.analyze(
            question,
            lambda s, u: _complete(s, u, temperature=0.1, max_tokens=2800),
            force_mode=force_mode,
            force_submode=force_submode,
        )
        return jsonify({"success": True, "data": info})
    except Exception as e:  # noqa: BLE001
        logger.error(f"analyze-personal failed: {e}", exc_info=True)
        return jsonify({"success": False, "error": str(e)}), 500


@workflow_bp.route("/refine", methods=["POST"])
@login_required
def workflow_refine():
    """
    Apply a user's free-text instruction to an existing DAG.

    Body (JSON):
      workflow_id:  str, required — returned by /plan
      instruction:  str, required — e.g. "skip the ontology step and
                    run simulation directly from the question"

    Returns:
      { success: true, data: { dag: {...}, diff: ["added: ...", ...] } }
    """
    try:
        gated = _invite_gate_response()
        if gated is not None:
            return gated
        rl = _workflow_rate_limit("workflow_llm", limit=20)
        if rl is not None:
            return rl
        body = request.get_json(silent=True) or {}
        workflow_id = (body.get("workflow_id") or "").strip()
        instruction = (body.get("instruction") or "").strip()
        if not workflow_id or not instruction:
            return jsonify({
                "success": False,
                "error": "workflow_id and instruction are required",
            }), 400

        dag = _cache_get_dag(workflow_id)
        if dag is None:
            return jsonify({
                "success": False,
                "error": "workflow not found — re-plan or POST full DAG",
            }), 404

        if getattr(dag, "sim_kind", "economic") in ("personal", "v2"):
            # refine re-plans with the economic Manager Agent prompt, which
            # would turn a fixed personal/v2 DAG back into a macro simulation.
            return jsonify({
                "success": False,
                "error": f"{dag.sim_kind} workflows have a fixed plan and cannot be refined",
            }), 400

        new_dag, diff = refine_workflow(dag, instruction)

        with _CACHE_LOCK:
            _DAG_CACHE[new_dag.workflow_id] = new_dag
        _persist_dag(new_dag)

        return jsonify({"success": True, "data": {
            "dag": new_dag.to_public_dict(),
            "diff": diff,
        }})
    except Exception as e:
        logger.error(f"refine failed: {e}", exc_info=True)
        return jsonify({"success": False, "error": str(e)}), 500


# Static POST paths MUST be registered before "/<workflow_id>" — otherwise a
# POST to /intake-triage matches the variable rule and Flask returns 405
# (method not allowed on GET-only), which is what the Studio proxy showed.
def _parse_intake_body():
    """Shared body parsing for intake-triage JSON + SSE endpoints."""
    body = request.get_json(silent=True) or {}
    message = (body.get("message") or "").strip()
    if not message:
        return None, None, (jsonify({"success": False, "error": "message is required"}), 400)
    raw_history = body.get("history") or []
    history = []
    if isinstance(raw_history, list):
        for m in raw_history[-12:]:
            if not isinstance(m, dict):
                continue
            role = (m.get("role") or "").strip().lower()
            content = (m.get("content") or "").strip()
            if role in ("user", "assistant") and content:
                history.append({"role": role, "content": content})
    return message, history, None


@workflow_bp.route("/intake-triage", methods=["POST"])
@login_required
def workflow_intake_triage():
    """Studio entry router (non-stream JSON). Prefer /intake-triage/stream."""
    gated = _invite_gate_response()
    if gated is not None:
        return gated
    rl = _workflow_rate_limit("workflow_intake", limit=25)
    if rl is not None:
        return rl
    message, history, err = _parse_intake_body()
    if err is not None:
        return err
    try:
        from ..services.intake_triage import triage_intake
        result = triage_intake(message, history=history)
        return jsonify({"success": True, "data": result})
    except Exception as e:  # noqa: BLE001
        logger.error(f"intake-triage failed: {e}", exc_info=True)
        return jsonify({"success": False, "error": str(e)}), 500


@workflow_bp.route("/intake-triage/stream", methods=["POST"])
@login_required
def workflow_intake_triage_stream():
    """Studio entry router — SSE typewriter stream.

    Body: { message: str, history?: [{role, content}, ...] }

    Events (`data: <json>`):
      {"delta": "..."}                                      — reply chunk
      {"reset": true, "delta": "..."}                       — replace bubble
      {"done": true, "intent", "reply", "scenario"}         — final
      {"error": "..."}                                      — fatal
    """
    from flask import Response, stream_with_context
    import json as _json

    gated = _invite_gate_response()
    if gated is not None:
        return gated
    rl = _workflow_rate_limit("workflow_intake", limit=25)
    if rl is not None:
        return rl
    message, history, err = _parse_intake_body()
    if err is not None:
        return err

    def event_stream():
        try:
            from ..services.intake_triage import iter_triage_intake
            for ev in iter_triage_intake(message, history=history):
                yield f"data: {_json.dumps(ev, ensure_ascii=False)}\n\n"
        except Exception as e:  # noqa: BLE001
            logger.error(f"intake-triage stream failed: {e}", exc_info=True)
            from flask import current_app
            err_msg = str(e) if current_app.debug else "Intake request failed"
            yield f"data: {_json.dumps({'error': err_msg})}\n\n"

    headers = {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",
        "Connection": "keep-alive",
    }
    return Response(stream_with_context(event_stream()), headers=headers)


@workflow_bp.route("/analyze-topic", methods=["POST"])
@login_required
def workflow_analyze_topic():
    """Pre-run classification + proposed structure, shown on the Scenario page
    for the user to edit (add/remove/rename units) before starting the run."""
    gated = _invite_gate_response()
    if gated is not None:
        return gated
    rl = _workflow_rate_limit("workflow_llm", limit=20)
    if rl is not None:
        return rl
    body = request.get_json(silent=True) or {}
    question = (body.get("question") or "").strip()
    if not question:
        return jsonify({"success": False, "error": "question is required"}), 400
    try:
        from ..services.scoping import analyze_topic, propose_structure
        from ..services.stakeholder_expander import generate_axes
        analysis = analyze_topic(question) or {}
        angle = analysis.get("suggested_angle") or "population"
        structure = propose_structure(question, angle,
                                      marginals=analysis.get("marginals"))
        # Expansion-axes preview (each line = title + example names) — the
        # user can delete/add axes on the confirm card; edited axes ride the
        # DAG and replace run-time axis generation verbatim. axis_owners[i]
        # names the core org that influences axes[i] ("" = none) — display-
        # only linkage for Step 2's subordination tree, never sent to the DAG.
        axes_res = generate_axes(question, angle=angle, structure=structure,
                                 return_owners=True)
        axes, axis_owners = axes_res if axes_res else ([], [])
        # Suggest a default time horizon dynamically from the topic's horizon_weeks
        # (supports arbitrary <N>d / <N>w / <N>m / <N>y up to 50y instead of
        # truncating onto a fixed preset list).
        from ..services.horizon_utils import horizon_from_weeks
        time_horizon = horizon_from_weeks(analysis.get("horizon_weeks"))
        # ── Geography anchor ──────────────────────────────────────────────
        # analyze_topic() ALWAYS returns a `countries` key (it is in scoping's
        # default dict, kept there deliberately so the anchor survives a failed
        # world build). This endpoint used to drop it from the response — so it
        # never reached the frontend, never rode the DAG, and the report layer
        # had no idea which country the run was about. Measured: 60/60 shipped
        # runs had NO `countries` in 00_topic_analysis.json.
        #
        # The cost of that gap: a shipped Abu Dhabi DRG run (proj_a19a9b1c1e4f)
        # calibrated itself against CMS / Medicare / AHA and printed
        # "AED 10,000 vs USD 10,000 — 0% deviation (currency-adjusted)".
        countries = [str(c).strip() for c in (analysis.get("countries") or [])
                     if str(c).strip()]
        # The question text often names no country while the structure the user
        # is about to CONFIRM does ("Abu Dhabi Department of Health"). Read the
        # country back off those institutions — the strongest signal available,
        # because the user sees and edits this exact list. infer_* filters on
        # kind == "institution", so stamp that on; it answers null for generic
        # names (Ministry of Finance), which is the correct, expected outcome.
        if not countries and structure:
            try:
                from ..services.world_builder import infer_country_from_institutions
                guess = infer_country_from_institutions(
                    [{"name": s.get("name"), "kind": "institution"}
                     for s in structure
                     if isinstance(s, dict) and str(s.get("name") or "").strip()])
                if guess:
                    countries = [guess]
                    logger.info(f"analyze-topic: question named no country; "
                                f"confirmed structure implies {guess}")
            except Exception as e:  # noqa: BLE001
                logger.warning(f"analyze-topic country inference skipped: {e}")
        return jsonify({"success": True, "data": {
            "angle": angle,
            "summary": analysis.get("summary", ""),
            "marginals": analysis.get("marginals") or {},
            "structure": structure,
            "axes": axes,
            "axis_owners": axis_owners,
            "time_horizon": time_horizon,
            "countries": countries,
        }})
    except Exception as e:  # noqa: BLE001
        logger.error(f"analyze-topic failed: {e}", exc_info=True)
        return jsonify({"success": False, "error": str(e)}), 500


@workflow_bp.route("/parse-nl", methods=["POST"])
@login_required
def workflow_parse_nl():
    """Parse a free-form natural-language question into v22 structured slots."""
    gated = _invite_gate_response()
    if gated is not None:
        return gated
    rl = _workflow_rate_limit("workflow_llm", limit=20)
    if rl is not None:
        return rl
    body = request.get_json(silent=True) or {}
    text = (body.get("text") or "").strip()
    if not text:
        return jsonify({"success": False, "error": "text is required"}), 400
    lang = str(body.get("lang") or "zh").strip().lower()
    lang = "en" if lang == "en" else "zh"
    try:
        from ..services.v2_blueprint_ai import parse_natural_question
        result = parse_natural_question(text=text[:1000], lang=lang)
        return jsonify({"success": True, "data": result})
    except Exception as e:  # noqa: BLE001
        logger.error(f"parse-nl failed: {e}", exc_info=True)
        return jsonify({"success": False, "error": str(e)}), 500


@workflow_bp.route("/draft-blueprint", methods=["POST"])
@login_required
def workflow_draft_blueprint():
    """Draft all 4 blocks of the v22 Simulation Blueprint tailored to a question."""
    gated = _invite_gate_response()
    if gated is not None:
        return gated
    rl = _workflow_rate_limit("workflow_llm", limit=20)
    if rl is not None:
        return rl
    body = request.get_json(silent=True) or {}
    question = (body.get("question") or "").strip()
    if not question:
        return jsonify({"success": False, "error": "question is required"}), 400
    scope = str(body.get("scope") or "personal").strip().lower()
    if scope not in ("personal", "world", "org"):
        scope = "personal"
    slots = body.get("slots") if isinstance(body.get("slots"), dict) else None
    lang = str(body.get("lang") or "zh").strip().lower()
    lang = "en" if lang == "en" else "zh"
    doc_text = body.get("doc_text") or ""
    if not isinstance(doc_text, str):
        doc_text = ""
    doc_text = doc_text.strip()[:8000]
    try:
        from ..services.v2_blueprint_ai import draft_simulation_blueprint
        result = draft_simulation_blueprint(
            question=question[:1000],
            scope=scope,
            slots=slots,
            lang=lang,
            doc_text=doc_text,
        )
        return jsonify({"success": True, "data": result})
    except Exception as e:  # noqa: BLE001
        logger.error(f"draft-blueprint failed: {e}", exc_info=True)
        return jsonify({"success": False, "error": str(e)}), 500


@workflow_bp.route("/<workflow_id>", methods=["GET"])
@login_required
def workflow_get(workflow_id: str):
    """Retrieve a cached DAG by id. Mostly a debugging helper for M1."""
    if not _is_safe_id(workflow_id):
        return jsonify({"success": False, "error": "invalid workflow_id"}), 400
    dag = _cache_get_dag(workflow_id)
    if dag is None:
        return jsonify({"success": False, "error": "not found"}), 404
    return jsonify({"success": True, "data": dag.to_public_dict()})


# ------------------------------------------------------------------- M2: execution


@workflow_bp.route("/run", methods=["POST"])
@login_required
def workflow_run():
    """
    Start execution of a previously-planned workflow.

    Body (JSON):
      workflow_id:  str, required
      dag:          object, optional — full WorkflowDAG from /plan. If
                    provided, used as a fallback when the server's
                    in-process _DAG_CACHE doesn't have workflow_id
                    (e.g. after a redeploy / worker restart). The
                    frontend keeps a localStorage copy of the last
                    planned DAG and should send it here to avoid the
                    "workflow not found, re-plan" dead-end.
      decision_owner_overrides: object, optional — {node_id: bool}
                    map of per-decision ownership overrides (user mode
                    only). Lets the user opt in/out of individual
                    decision points without re-planning the DAG.

    Returns immediately with a run_id; poll /run/<run_id>/status.

    As of M3, user mode pauses at decision points where user_owns=True.
    Sandbox and community modes auto-resolve via agent majority.
    (Community-mode Moltbook posting lands in M4.)
    """
    try:
        # Same invite gate as /plan — defense in depth so a client that
        # already has a workflow_id (from a stale localStorage cache)
        # can't skip approval by hitting /run directly.
        gated = _invite_gate_response()
        if gated is not None:
            return gated
        rl = _workflow_rate_limit("workflow_run", limit=10)
        if rl is not None:
            return rl
        from ..utils.auth import check_daily_run_quota_or_429
        quota_block = check_daily_run_quota_or_429(getattr(g, "user_id", None))
        if quota_block is not None:
            return quota_block

        body = request.get_json(silent=True) or {}
        workflow_id = (body.get("workflow_id") or "").strip()
        if not workflow_id:
            return jsonify({"success": False,
                            "error": "workflow_id is required"}), 400

        overrides = body.get("decision_owner_overrides") or {}
        if not isinstance(overrides, dict):
            return jsonify({
                "success": False,
                "error": "decision_owner_overrides must be an object",
            }), 400

        # Reserved run_id from an eager /plan (Studio). When present, /run
        # REUSES that placeholder row instead of creating a new one, and the
        # concurrency check must ignore it (else /run 429s on its own reserved
        # row). Legacy callers omit it and create the row here in start_run.
        reserved_run_id = (body.get("run_id") or "").strip() or None

        # Concurrency cap: one in-progress run per user (see helper). Excludes
        # the caller's own reserved run so an eager-planned run isn't blocked by
        # the very row /plan created for it.
        blocked = _concurrent_run_block(g.user_id, exclude_run_id=reserved_run_id)
        if blocked is not None:
            return blocked

        # Try cache (with shared-disk fallback) first; then the
        # caller-provided dag body.
        dag = _cache_get_dag(workflow_id)
        if dag is None:
            raw_dag = body.get("dag")
            if raw_dag:
                try:
                    dag = WorkflowDAG.model_validate(raw_dag)
                    # Re-seed cache so downstream calls (refine / future
                    # runs of same workflow) hit cache.
                    with _CACHE_LOCK:
                        _DAG_CACHE[dag.workflow_id] = dag
                    logger.info(
                        f"workflow {workflow_id} rehydrated from request body "
                        f"(cache miss after worker restart)"
                    )
                except ValidationError as e:
                    return jsonify({
                        "success": False,
                        "error": f"dag body failed validation: {e}",
                    }), 400
            else:
                return jsonify({
                    "success": False,
                    "error": "workflow not found — re-run /plan first, "
                             "or include the full 'dag' in request body",
                }), 404

        run_id = start_run(dag, decision_owner_overrides=overrides,
                           owner_user_id=g.user_id,
                           run_id=reserved_run_id,
                           locale=get_locale())
        logger.info(f"started run {run_id} for workflow {workflow_id} "
                    f"(overrides={len(overrides)} owner={g.user_id[:24]}...)")
        return jsonify({"success": True, "data": {
            "run_id": run_id,
            "workflow_id": workflow_id,
            "node_count": len(dag.nodes),
        }})
    except Exception as e:
        logger.error(f"run failed: {e}", exc_info=True)
        return jsonify({"success": False, "error": str(e)}), 500


def _is_safe_id(value: str) -> bool:
    """Reject empty strings or path-traversal tokens in URL ID segments."""
    if not value or len(value) > 128:
        return False
    return "/" not in value and "\\" not in value and ".." not in value and value not in (".", "..")


def _check_run_ownership_or_403(run_id: str):
    """Verify the authenticated user owns `run_id` (admins/internal bypass)."""
    from ..utils.auth import is_admin_request, is_internal_request
    if is_internal_request() or is_admin_request():
        return None
    try:
        from ..db import session_scope
        from ..models_db import Project
        with session_scope() as s:
            row = (
                s.query(Project)
                .filter(Project.run_id == run_id)
                .order_by(Project.created_at.desc())
                .first()
            )
            if row is None or row.owner_id is None:
                return None
            if row.owner_id != getattr(g, "user_id", None):
                return jsonify({"success": False, "error": "not your run"}), 403
    except Exception as e:  # noqa: BLE001
        logger.warning(f"run ownership check failed for {run_id}: {e}")
        return jsonify({"success": False, "error": "authorization check unavailable"}), 503
    return None


@workflow_bp.route("/run/<run_id>/status", methods=["GET"])
@login_required
def workflow_run_status(run_id: str):
    """Poll the current status of a workflow run.

    The response includes the overall 0..100 progress as well as per-node
    details (which nodes have completed, which is currently executing).
    If status == "awaiting_decision", `pending_decision` is populated
    with the options + agent votes for the frontend to show.
    """
    if not _is_safe_id(run_id):
        return jsonify({"success": False, "error": "invalid run_id"}), 400
    guard = _check_run_ownership_or_403(run_id)
    if guard is not None:
        return guard
    status = read_run_status(run_id)
    if status is None:
        return jsonify({"success": False, "error": "run not found"}), 404
    return jsonify({"success": True, "data": status})


# ----------------------------------------- Mid-run artifact serving (live render)

import json as _json  # local import to avoid touching top-level imports
from pathlib import Path as _Path


def _read_run_artifact(run_id: str, filename: str):
    """Try to find a run's intermediate artifact JSON. Looks in:
      1. uploads/projects/_run_<id>/  (run still in progress)
      2. uploads/projects/<project_id>/  (run completed; need project_id from status)
    Returns parsed JSON dict, or None if not found.
    """
    if not _is_safe_id(run_id):
        return None
    uploads = (_Path(__file__).resolve().parents[2] / "uploads" / "projects").resolve()

    # 1) in-progress tmp dir
    tmp_path = (uploads / f"_run_{run_id}" / filename).resolve()
    if uploads in tmp_path.parents and tmp_path.exists():
        try:
            return _json.loads(tmp_path.read_text(encoding="utf-8"))
        except Exception:
            return None

    # 2) completed project dir — look up project_id from status file
    status = read_run_status(run_id)
    project_id = (status or {}).get("project_id")
    if project_id and _is_safe_id(str(project_id)):
        proj_path = (uploads / str(project_id) / filename).resolve()
        if uploads in proj_path.parents and proj_path.exists():
            try:
                return _json.loads(proj_path.read_text(encoding="utf-8"))
            except Exception:
                return None

    return None


def _run_dir(run_id: str):
    """The directory a run is writing into RIGHT NOW, or wrote into.

    Same two-place lookup as _read_run_artifact, hoisted out because the trace
    needs the directory rather than one parsed file. Order matters: the
    in-progress dir first, because the executor only renames `_run_<id>` onto
    `<project_id>` when the last node closes.
    """
    if not _is_safe_id(run_id):
        return None
    uploads = (_Path(__file__).resolve().parents[2] / "uploads" / "projects").resolve()
    tmp = (uploads / f"_run_{run_id}").resolve()
    if tmp.parent == uploads and tmp.exists():
        return tmp
    status = read_run_status(run_id)
    pid = (status or {}).get("project_id")
    if pid and _is_safe_id(str(pid)):
        d = (uploads / str(pid)).resolve()
        if d.parent == uploads and d.exists():
            return d
    return None


@workflow_bp.route("/run/<run_id>/trace", methods=["GET"])
@login_required
def workflow_run_trace(run_id: str):
    """Tail a run's observability trace while the run is happening.

    Keyed on run_id and NOT on project_id, which is the whole point: a project
    id is minted part-way through, by world_building, so for the first two
    stages of every run there is no project to key on. The project-scoped
    endpoint in api/project.py serves the same file after the fact, for a run
    opened from history.

    Deliberately NOT server-sent events: gunicorn runs `--workers 1
    --threads 8` (backend/Dockerfile), so every open stream would hold one of
    the eight threads the whole backend has for as long as somebody watched.

    Auth is login-only. The trace carries prompts, which quote the customer's
    uploaded material, so it is not exposed to share-token readers the way the
    report and /data are.
    """
    if not _is_safe_id(run_id):
        return jsonify({"success": False, "error": "invalid run_id"}), 400
    guard = _check_run_ownership_or_403(run_id)
    if guard is not None:
        return guard
    from ..utils import trace as _trace
    d = _run_dir(run_id)
    if d is None or not (d / _trace.TRACE_NAME).exists():
        # Normal for a run that has not written its first event yet, and for
        # every run made before the instrumentation landed. 200 with an empty
        # page rather than 404 — the client renders a state, not an error.
        return jsonify({"success": True, "events": [], "next": 0,
                        "done": False, "instrumented": False})
    try:
        after = max(0, int(request.args.get("after", 0)))
    except (TypeError, ValueError):
        after = 0
    events, nxt, _eof = _trace.read_after(d, after)
    status = read_run_status(run_id) or {}
    return jsonify({
        "success": True,
        "events": events,
        "next": nxt,
        # Inverse of the live set rather than a list of terminal names: a new
        # terminal state added later would silently keep the client polling
        # forever, whereas a new LIVE state is already handled here.
        "done": bool(status) and status.get("status") not in _LIVE_STATUSES,
        "instrumented": True,
    })


@workflow_bp.route("/run/<run_id>/trace/blob", methods=["GET"])
@login_required
def workflow_run_trace_blob(run_id: str):
    """One prompt or response that was too long to inline in its event.

    Events keep a 220-character preview plus an (off, len) reference; the full
    text is fetched only when somebody opens that event, which is what keeps
    the once-a-second poll cheap.
    """
    if not _is_safe_id(run_id):
        return jsonify({"success": False, "error": "invalid run_id"}), 400
    guard = _check_run_ownership_or_403(run_id)
    if guard is not None:
        return guard
    from ..utils import trace as _trace
    d = _run_dir(run_id)
    if d is None:
        return jsonify({"success": False, "error": "run not found"}), 404
    try:
        off = max(0, int(request.args.get("off", 0)))
        ln = max(0, int(request.args.get("len", 0)))
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "bad range"}), 400
    return jsonify({"success": True, "text": _trace.read_blob(d, off, ln)})


@workflow_bp.route("/run/<run_id>/graph", methods=["GET"])
@login_required
def workflow_run_graph(run_id: str):
    """Return the run's graph data (02b_graph_data.json) as soon as the
    entity_extraction node has produced it. Used by the frontend to
    swap the agents-screen canvas KG from Taylor-Swift mock to the
    real ontology-derived graph mid-run, without waiting for the whole
    workflow to finish.

    Returns 200 with {"data": <graphData>} when available, else 404.
    """
    if not _is_safe_id(run_id):
        return jsonify({"success": False, "error": "invalid run_id"}), 400
    guard = _check_run_ownership_or_403(run_id)
    if guard is not None:
        return guard
    data = _read_run_artifact(run_id, "02b_graph_data.json")
    if data is None:
        return jsonify({"success": False, "error": "graph not ready yet"}), 404
    return jsonify({"success": True, "data": data})


@workflow_bp.route("/run/<run_id>/entities", methods=["GET"])
@login_required
def workflow_run_entities(run_id: str):
    """Same idea — return 02_entities.json once entity_extraction is done.
    Useful for sidebar lists on the simulation screen."""
    if not _is_safe_id(run_id):
        return jsonify({"success": False, "error": "invalid run_id"}), 400
    guard = _check_run_ownership_or_403(run_id)
    if guard is not None:
        return guard
    data = _read_run_artifact(run_id, "02_entities.json")
    if data is None:
        return jsonify({"success": False, "error": "entities not ready yet"}), 404
    return jsonify({"success": True, "data": data})


def _share_grants_run(run_id: str) -> bool:
    """True if the request's ?share=<token> is a valid COMPLETED-project share
    token whose project owns this run_id (the shared report's own run). Lets an
    anonymous shared viewer read that run's timeline read-only — the same trust
    boundary as the /data + report.pdf share reads."""
    raw = (request.args.get("share") or "").strip()
    if not raw or len(raw) < 12 or len(raw) > 80:
        return False
    try:
        from ..db import session_scope
        from ..models_db import Project
        with session_scope() as s:
            p = (s.query(Project)
                  .filter(Project.share_token == raw)
                  .first())
            return bool(p and p.status == "completed" and p.run_id == run_id)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"share-run resolve failed: {e}")
        return False


@workflow_bp.route("/run/<run_id>/timeline", methods=["GET"])
def workflow_run_timeline(run_id: str):
    """Return timeline events appended after `cursor` (default 0).

    The frontend polls this endpoint every ~2s with the highest event id
    it has already consumed; only newer events are returned. Each event:
        { id, t (sec since run start), node_id, type, data }

    Event types the simulation page renders:
      - node_started / node_completed / node_failed
      - stakeholder_added       (data: {name, role, summary})
      - ontology_entity_type    (data: {name, color})
      - ontology_relation_type  (data: {from, to, label})
      - agent_spawned           (data: {id, name, type, parent_role})
      - round_progress          (data: {round, total})
      - round_action            (data: {agent_id, action, target_id?, sentiment?})
      - log                     (data: {message, level?})

    Returns 404 if the run is unknown (never started or already evicted).
    """
    if not _is_safe_id(run_id):
        return jsonify({"success": False, "error": "invalid run_id"}), 400
    # Dual-auth: a share token for the completed project that owns this run
    # (read-only shared viewer) OR the normal login. Mirrors project /data.
    if not _share_grants_run(run_id):
        from ..utils.auth import _verify_or_401
        guard = _verify_or_401()
        if guard is not None:
            return guard
        own_guard = _check_run_ownership_or_403(run_id)
        if own_guard is not None:
            return own_guard
    try:
        cursor = int(request.args.get("cursor", "0") or "0")
    except (TypeError, ValueError):
        cursor = 0
    payload = read_run_timeline(run_id, cursor=cursor)
    if payload is None:
        return jsonify({"success": False, "error": "run not found"}), 404
    return jsonify({"success": True, "data": payload})


# ------------------------------------------------------------------- M3: decisions


@workflow_bp.route("/run/<run_id>/decision", methods=["GET"])
@login_required
def workflow_run_decision_get(run_id: str):
    """Fetch the current pending decision (if any).

    Thin wrapper over the status endpoint — returns just the decision
    payload so the frontend's decision panel doesn't have to parse
    around run-state fields.
    """
    if not _is_safe_id(run_id):
        return jsonify({"success": False, "error": "invalid run_id"}), 400
    guard = _check_run_ownership_or_403(run_id)
    if guard is not None:
        return guard
    status = read_run_status(run_id)
    if status is None:
        return jsonify({"success": False, "error": "run not found"}), 404
    if status.get("status") != "awaiting_decision":
        return jsonify({"success": True, "data": None})
    return jsonify({"success": True, "data": status.get("pending_decision")})


@workflow_bp.route("/run/<run_id>/decision", methods=["POST"])
@login_required
def workflow_run_decision_post(run_id: str):
    """Resolve the current pending decision with the user's choice.

    Body (JSON):
      node_id: str, required — must match the pending decision's node
      choice:  str, required — one of the option ids (A, B, C, ...)
    """
    if not _is_safe_id(run_id):
        return jsonify({"success": False, "error": "invalid run_id"}), 400
    guard = _check_run_ownership_or_403(run_id)
    if guard is not None:
        return guard
    try:
        body = request.get_json(silent=True) or {}
        node_id = (body.get("node_id") or "").strip()
        choice = (body.get("choice") or "").strip().upper()
        if not node_id or not choice:
            return jsonify({
                "success": False,
                "error": "node_id and choice are required",
            }), 400

        ok = resolve_decision(run_id, node_id, choice)
        if not ok:
            return jsonify({
                "success": False,
                "error": "no matching pending decision — run may have "
                         "moved on, timed out, or never paused here",
            }), 409
        return jsonify({"success": True, "data": {
            "run_id": run_id, "node_id": node_id, "choice": choice,
        }})
    except Exception as e:
        logger.error(f"decision resolve failed: {e}", exc_info=True)
        return jsonify({"success": False, "error": str(e)}), 500


def _mark_project_cancelled_now(run_id: str, owner_user_id: str) -> bool:
    """Flip this user's running Project row for `run_id` to 'cancelled'
    IMMEDIATELY, without waiting for the worker to reach its next cooperative
    checkpoint.

    Cooperative cancel stops the worker thread at a safe point (between nodes /
    section iterations), which can be tens of seconds mid-node — until then the
    DB row stays 'running', so the dashboard keeps the card in "Cancelling…"
    and the one-run-per-account slot stays blocked. Flipping the row here makes
    the cancel land instantly from the user's point of view; the worker still
    unwinds in the background (kills the sim subprocess, drops resources) and
    _promote_project_row guards against a late completion resurrecting this row.

    Matched by run_id (not the placeholder id) so it works whether the row is
    still the `run_<id>` placeholder or already promoted. Best-effort — returns
    True if a row was flipped; the worker's own terminal write is the backstop.
    """
    try:
        from datetime import datetime
        from ..db import session_scope
        from ..models_db import Project
        flipped = 0
        with session_scope() as s:
            rows = s.query(Project).filter(
                Project.run_id == run_id,
                Project.owner_id == owner_user_id,
                Project.status == 'running',
            ).all()
            for row in rows:
                row.status = 'cancelled'
                row.error = row.error or 'cancelled by user'
                if row.finished_at is None:
                    row.finished_at = datetime.utcnow()
                flipped += 1
        return flipped > 0
    except Exception as e:
        logger.warning(f"immediate cancel DB flip skipped for {run_id}: {e}")
        return False


@workflow_bp.route("/run/<run_id>/cancel", methods=["POST"])
@login_required
def workflow_run_cancel(run_id: str):
    """Cooperative cancel for an in-progress run.

    Cancel is "stop within seconds-to-minutes" rather than instant —
    Python daemon threads can't be force-killed, so the worker has to
    reach a safe checkpoint (between nodes, between section iterations)
    before unwinding. An in-flight LLM HTTP call has to finish first.

    Returns:
      200 + {ok: True}   — flag set, status will flip to 'cancelled'
                           on the next status poll (typically <60s)
      404 / 403 / 409    — run not found, not yours, or already terminal
    """
    try:
        result = request_cancel(run_id, g.user_id)
        if result.get("ok"):
            # Flip the DB row to 'cancelled' NOW so the dashboard drops the run
            # from "In progress" and the concurrency slot frees at once — the
            # worker unwinds cooperatively in the background (see helper docs).
            cancelled_now = _mark_project_cancelled_now(run_id, g.user_id)
            return jsonify({"success": True, "data": {
                "run_id": run_id, "cancelled": cancelled_now,
            }})
        reason = result.get("reason") or "unknown"
        if reason == "run_not_found":
            # In-memory state lost (backend restart) but the DB row may
            # still say status=running, which would permanently block the
            # user's concurrency slot. If we can find a matching row owned
            # by this user, flip it to failed so they're unblocked. The
            # actual worker thread is already dead in this case.
            try:
                from datetime import datetime
                from ..db import session_scope
                from ..models_db import Project
                with session_scope() as s:
                    row = s.query(Project).filter(
                        Project.run_id == run_id,
                        Project.owner_id == g.user_id,
                        Project.status == 'running',
                    ).first()
                    if row is not None:
                        row.status = 'cancelled'
                        row.error = 'cancelled (worker state lost after restart)'
                        row.finished_at = datetime.utcnow()
                        return jsonify({"success": True, "data": {
                            "run_id": run_id, "recovered": True,
                        }})
            except Exception as e:
                logger.warning(f"orphan-row recovery skipped: {e}")
            return jsonify({"success": False, "error": "run not found"}), 404
        if reason == "forbidden":
            return jsonify({"success": False, "error": "not your run"}), 403
        # already_completed / already_failed / already_cancelled
        return jsonify({
            "success": False,
            "code": reason,
            "error": f"cannot cancel — run is {reason.replace('already_', '')}",
        }), 409
    except Exception as e:
        logger.error(f"cancel failed: {e}", exc_info=True)
        return jsonify({"success": False, "error": str(e)}), 500
