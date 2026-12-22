"""
Workflow executor (M2) — runs a WorkflowDAG node-by-node.

Responsibilities:
  - Topological sort of the DAG (raises on cycles)
  - Sequential dispatch to node handlers in workflow_nodes.py
  - Per-node status written to disk so the /run/<id>/status endpoint
    can be answered cheaply by reading a file
  - Final "project bundle" move: when execution succeeds, the temp run
    directory is renamed under uploads/projects/<project_id>/ so the
    existing /api/project/<id>/data endpoint can serve its result
    bundle exactly as it does for demo-path runs

Concurrency: M2 runs each workflow in a dedicated daemon thread. Many
workflows can run in parallel as long as the shared external services
(Zep, LLM pool, OASIS) can handle the load.

Decision-point pause/resume does NOT live here — that's M3. In sandbox
mode (the only mode M2 supports properly), multi-agent handlers
auto-resolve without pausing.
"""

from __future__ import annotations

import contextlib
import json
import os
import secrets
import threading
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


def _self_url() -> str:
    """Localhost URL for self-calls (handler → its own Flask).

    Reads PORT (Render / generic PaaS) or FLASK_PORT (legacy local).
    Re-evaluated on each call so env changes are picked up. Bind is
    always 127.0.0.1 — same container, no network hop.
    """
    port = os.environ.get('PORT') or os.environ.get('FLASK_PORT') or '5001'
    return f"http://127.0.0.1:{port}"

from ..models.workflow import WorkflowDAG, WorkflowNode
from ..utils.logger import get_logger
from .moltbook_client import MoltbookNotConfiguredError
from .moltbook_resolver import resolve_community_decision
from .multi_agent_discussion import DiscussionResult
from .run_signals import signals
from .workflow_nodes import NodeContext, dispatch_node
from ..utils import trace as _trace

logger = get_logger("mirofish.workflow_executor")


# --------------------------------------------------------------- Run registry


class _RunCancelled(Exception):
    """Internal sentinel raised by worker checkpoints when the user has
    asked to cancel the run. Caught by the top-level worker handler,
    which marks the run as cancelled and unwinds cleanly."""
    pass


@dataclass
class _RunState:
    run_id: str
    workflow_id: str
    # queued | running | awaiting_decision | awaiting_community | completed | failed | cancelled
    status: str = "queued"
    current_node_id: Optional[str] = None
    current_node_pct: int = 0
    current_message: str = ""
    nodes_done: List[str] = field(default_factory=list)
    nodes_failed: List[str] = field(default_factory=list)
    project_id: Optional[str] = None
    report_id: Optional[str] = None
    started_at: float = 0.0
    finished_at: Optional[float] = None
    error: Optional[str] = None
    # Cooperative cancel flag — request_cancel() flips this; the worker
    # checks at safe points (between nodes + at NodeContext.is_cancelled
    # call sites inside long-running handlers) and unwinds via
    # _RunCancelled. Python daemon threads cannot be force-killed, so
    # cancel is "stop within seconds-to-minutes", not instant.
    cancel_requested: bool = False
    # Audit: who asked for the cancel and when, so the dashboard /
    # /run/status response can show a clear "Cancelled by you at <time>".
    cancelled_by: Optional[str] = None
    cancelled_at: Optional[float] = None
    # Owner — duplicated from Project row so concurrency checks don't
    # need a DB hit when verifying "is this run yours to cancel?".
    owner_user_id: Optional[str] = None
    # Present only while status == "awaiting_decision". Holds the
    # DiscussionResult.to_dict() payload for the frontend to display.
    pending_decision: Optional[Dict[str, Any]] = None
    # Present only while status == "awaiting_community". Carries post_url,
    # live vote tally, and remaining time so the frontend shows a
    # sensible "voting in progress" banner.
    pending_community: Optional[Dict[str, Any]] = None
    # Every decision that's been resolved in this run, for audit. Each
    # entry: {node_id, question, choice, source, votes...}. Community-
    # resolved decisions additionally carry "community" with votes.
    resolved_decisions: List[Dict[str, Any]] = field(default_factory=list)

    # Progressive timeline events the frontend polls to render the
    # simulation page incrementally (no Taylor mock). Each event:
    #   {id: int (monotonic), t: float (sec since start), node_id: str,
    #    type: str, data: dict}
    # Event types: "node_started", "node_completed", "node_failed",
    # "stakeholder_added", "ontology_entity_type", "ontology_relation_type",
    # "agent_spawned", "round_progress", "round_action", "log".
    timeline_events: List[Dict[str, Any]] = field(default_factory=list)
    timeline_counter: int = 0

    def overall_progress(self, total_nodes: int) -> int:
        if total_nodes <= 0:
            return 0
        if self.status == "completed":
            return 100
        done = len(self.nodes_done)
        current = (self.current_node_pct / 100.0) if self.current_node_id else 0
        return min(99, int((done + current) / total_nodes * 100))


# In-process run state is module-level; the worker thread that owns a run is
# the only one with its _RunState. Multi-worker deployments are handled by the
# run_signals bus (file-backed by default, redis when REDIS_URL is set):
# status/timeline reads come from disk, and cancel/decision requests landing
# on a worker that does NOT own the run are published as signals which the
# owning worker's wait loops poll (~1s). Startup reconciliation uses signal
# heartbeats so one worker's restart can't mark another worker's live run as
# interrupted.
_RUNS: Dict[str, _RunState] = {}
_RUNS_LOCK = threading.Lock()

# M3: one Event per run that awaits the user's decision. Workflow thread
# blocks on event.wait(); the /decision POST handler sets it.
_RESUME_EVENTS: Dict[str, threading.Event] = {}
# node_id -> resolved choice (Option.id) for the current pending decision.
# Cleared after the executor consumes it.
_RESOLUTIONS: Dict[str, Dict[str, str]] = {}


def _uploads_dir() -> Path:
    root = Path(__file__).resolve().parents[2] / "uploads" / "projects"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _run_status_path(run_id: str) -> Path:
    return _uploads_dir() / f"_run_{run_id}.status.json"


def _write_status(state: _RunState, total_nodes: int) -> None:
    """Persist the run's current state to disk so the status endpoint
    is a cheap file read (and survives process crashes for inspection)."""
    payload = {
        "run_id": state.run_id,
        "workflow_id": state.workflow_id,
        "status": state.status,
        "current_node_id": state.current_node_id,
        "current_node_pct": state.current_node_pct,
        "message": state.current_message,
        "progress": state.overall_progress(total_nodes),
        "nodes_done": state.nodes_done,
        "nodes_failed": state.nodes_failed,
        "project_id": state.project_id,
        "report_id": state.report_id,
        "started_at": state.started_at,
        "finished_at": state.finished_at,
        "error": state.error,
        "pending_decision": state.pending_decision,
        "pending_community": state.pending_community,
        "resolved_decisions": state.resolved_decisions,
        "timeline_cursor": state.timeline_counter,
        # needed by non-owning workers to authorize cross-worker cancel
        "owner_user_id": getattr(state, "owner_user_id", None),
    }
    path = _run_status_path(state.run_id)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                    encoding="utf-8")


def _timeline_path(run_id: str) -> Path:
    return _uploads_dir() / f"_run_{run_id}.timeline.json"


def _write_timeline(state: _RunState) -> None:
    """Persist the timeline events list. Survives across worker restarts
    so the frontend can resume from cursor even after a redeploy."""
    path = _timeline_path(state.run_id)
    try:
        path.write_text(json.dumps({
            "events": state.timeline_events,
            "cursor": state.timeline_counter,
        }, ensure_ascii=False), encoding="utf-8")
    except Exception as e:
        logger.warning(f"timeline write failed for {state.run_id}: {e}")


def emit_run_event(run_id: str, event_type: str, data: Dict[str, Any],
                   node_id: Optional[str] = None) -> None:
    """Append a timeline event to the run's event buffer + persist.

    Thread-safe — handlers call this from worker threads while the
    timeline endpoint reads from the same buffer. Cap the buffer at
    a reasonable size to prevent unbounded growth on long sims.
    """
    MAX_EVENTS = 5000
    with _RUNS_LOCK:
        state = _RUNS.get(run_id)
        if state is None:
            return
        state.timeline_counter += 1
        evt = {
            "id": state.timeline_counter,
            "t": round(time.time() - state.started_at, 2),
            "node_id": node_id,
            "type": event_type,
            "data": data or {},
        }
        state.timeline_events.append(evt)
        if len(state.timeline_events) > MAX_EVENTS:
            # Drop oldest, but keep cursor monotonic so frontends with
            # an existing cursor still get the new tail
            state.timeline_events = state.timeline_events[-MAX_EVENTS:]
    _write_timeline(state)
    # Append-only UNCAPPED archive — long runs (150 agents x 10 rounds emit
    # >5000 events) overflow the capped buffer and silently lose the EARLY
    # stakeholder/ontology/agent events, which is exactly what a post-run
    # graph replay needs. The archive keeps everything.
    try:
        with (_uploads_dir() / f"_run_{run_id}.timeline.jsonl").open(
                "a", encoding="utf-8") as _af:
            _af.write(json.dumps(evt, ensure_ascii=False) + "\n")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"timeline archive append failed for {run_id}: {e}")


def read_run_timeline(run_id: str, cursor: int = 0) -> Optional[Dict[str, Any]]:
    """Return events with id > cursor, plus the latest cursor.
    In-memory first; disk fallback after restart."""
    # Full-replay requests (cursor=0) read the UNCAPPED archive so the
    # rebuilt graph matches what the live run showed — the in-memory buffer
    # keeps only the newest 5000 events.
    if cursor == 0:
        arch = _uploads_dir() / f"_run_{run_id}.timeline.jsonl"
        if arch.is_file():
            try:
                events = [json.loads(l) for l in
                          arch.read_text(encoding="utf-8").splitlines() if l]
                if events:
                    return {"events": events, "cursor": events[-1].get("id", 0)}
            except Exception as e:  # noqa: BLE001
                logger.warning(f"timeline archive read failed for {run_id}: {e}")

    with _RUNS_LOCK:
        state = _RUNS.get(run_id)
    if state is not None:
        events = [e for e in state.timeline_events if e["id"] > cursor]
        return {"events": events, "cursor": state.timeline_counter}

    # Fallback: read persisted file (worker may have died/restarted)
    path = _timeline_path(run_id)
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        events = [e for e in payload.get("events", [])
                  if e.get("id", 0) > cursor]
        return {"events": events, "cursor": payload.get("cursor", 0)}
    except Exception:
        return None


# ----------------------------------------------------- M3: pause/resume helpers


def pause_for_decision(
    run_id: str,
    total_nodes: int,
    discussion: DiscussionResult,
    timeout_sec: int,
) -> str:
    """Block the workflow thread until the user posts a resolution.

    Persists `discussion.to_dict()` into the run's pending_decision so
    the frontend can show options + agent votes. Returns the chosen
    Option.id; on timeout, falls back to the agent majority.
    """
    with _RUNS_LOCK:
        state = _RUNS.get(run_id)
        if state is None:
            raise RuntimeError(f"pause: run {run_id} not in registry")
        event = _RESUME_EVENTS.setdefault(run_id, threading.Event())
        _RESOLUTIONS.setdefault(run_id, {})
        event.clear()

    state.status = "awaiting_decision"
    state.pending_decision = discussion.to_dict()
    state.current_message = f"Waiting for decision on {discussion.node_id}…"
    _write_status(state, total_nodes)
    logger.info(f"run {run_id} pausing at node {discussion.node_id} "
                f"(options={[o.id for o in discussion.options]})")

    # Sliced wait: the local Event covers same-worker resolutions instantly;
    # each 1s slice also polls the cross-worker signal bus so a /decision or
    # /cancel that landed on ANOTHER gunicorn worker is honoured within ~1s.
    deadline = time.time() + timeout_sec
    resolved = False
    while time.time() < deadline:
        if event.wait(timeout=1.0):
            resolved = True
            break
        if signals().cancel_requested(run_id):
            state.cancel_requested = True
            break
        remote = signals().pop_resolution(run_id, discussion.node_id)
        if remote is not None:
            with _RUNS_LOCK:
                _RESOLUTIONS.setdefault(run_id, {})[discussion.node_id] = remote
            resolved = True
            break

    # If the wake-up was caused by request_cancel (not a real resolution),
    # raise so the worker's outer handler treats this as a clean cancel.
    if state.cancel_requested:
        raise _RunCancelled()

    with _RUNS_LOCK:
        choice = _RESOLUTIONS.get(run_id, {}).pop(discussion.node_id, None)
        source = "user"

    if not resolved or choice is None:
        choice = discussion.agent_majority_choice
        source = "timeout-fallback"
        logger.warning(f"run {run_id} node {discussion.node_id} timed out; "
                       f"using agent majority {choice}")

    # Record resolution + clear pending state
    state.resolved_decisions.append({
        "node_id": discussion.node_id,
        "question": discussion.question,
        "choice": choice,
        "source": source,
        "agent_majority_choice": discussion.agent_majority_choice,
        "vote_counts": discussion.vote_counts,
    })
    state.pending_decision = None
    state.status = "running"
    state.current_message = f"Resolved {discussion.node_id} = {choice} ({source})"
    _write_status(state, total_nodes)
    logger.info(f"run {run_id} resumed with choice={choice} source={source}")

    return choice


def request_cancel(run_id: str, owner_user_id: str, admin: bool = False) -> Dict[str, Any]:
    """Cooperative cancel: flip the run's cancel flag and unblock any
    decision wait. Returns a dict describing the outcome:

      {"ok": True}                — flag set, worker will stop at the
                                    next checkpoint (typically <60s)
      {"ok": False, "reason": ...} — already terminal, foreign owner,
                                    or run not in registry

    `admin=True` skips the ownership check so a privileged caller (the
    admin console) can cancel ANY user's run. Normal callers pass the
    owner's id and may only cancel their own runs.

    Why cooperative: Python threads can't be force-killed and in-flight
    LLM HTTP requests have no abort path, so cancel reaches a safe
    point between nodes / between section iterations rather than mid-
    HTTP call. Worst-case latency is one long LLM call (~60s).
    """
    with _RUNS_LOCK:
        state = _RUNS.get(run_id)
        if state is None:
            # Not this worker's run. If the on-disk status says it's live on
            # some other worker, publish the cancel on the signal bus — the
            # owning worker's wait loops / heartbeat poll pick it up in ~1s.
            status = read_run_status(run_id)
            if not status or status.get("status") not in _LIVE_STATUSES:
                return {"ok": False, "reason": "run_not_found"}
            owner = status.get("owner_user_id")
            if not admin and owner and owner != owner_user_id:
                return {"ok": False, "reason": "forbidden"}
            signals().request_cancel(run_id, owner_user_id)
            logger.info(f"run {run_id} cancel published to signal bus "
                        f"by {owner_user_id[:24]}… (run owned by another worker)")
            return {"ok": True}
        if not admin and state.owner_user_id and state.owner_user_id != owner_user_id:
            return {"ok": False, "reason": "forbidden"}
        if state.status in ("completed", "failed", "cancelled"):
            return {"ok": False, "reason": "already_" + state.status}
        state.cancel_requested = True
        state.cancelled_by = owner_user_id
        state.cancelled_at = time.time()
        # If the worker is currently blocking on a decision wait, kick
        # the event so it wakes up and notices cancel_requested.
        ev = _RESUME_EVENTS.get(run_id)
    if ev is not None:
        ev.set()
    logger.info(f"run {run_id} cancel requested by {owner_user_id[:24]}…")
    return {"ok": True}


def _check_cancel(state: _RunState) -> None:
    """Raise _RunCancelled if the user asked to stop this run. Called at
    safe points in the worker loop (between nodes, before section
    iterations) so the run unwinds cleanly without orphaning resources.
    Also polls the cross-worker signal bus so a cancel that landed on
    another gunicorn worker is honoured at the next safe point."""
    if not state.cancel_requested and signals().cancel_requested(state.run_id):
        state.cancel_requested = True
    if state.cancel_requested:
        raise _RunCancelled()


def resolve_decision(run_id: str, node_id: str, choice: str) -> bool:
    """Record a user's pick for the current pending decision. Returns
    True if the run was actually awaiting this node's decision."""
    with _RUNS_LOCK:
        state = _RUNS.get(run_id)
        if state is None:
            # Another worker owns the run — validate against the on-disk
            # pending decision, then publish the choice on the signal bus.
            status = read_run_status(run_id) or {}
            pd = status.get("pending_decision") or {}
            if (status.get("status") != "awaiting_decision"
                    or pd.get("node_id") != node_id):
                return False
            if choice not in [o.get("id") for o in pd.get("options", [])]:
                return False
            signals().set_resolution(run_id, node_id, choice)
            return True
        if state.status != "awaiting_decision":
            return False
        pd = state.pending_decision or {}
        if pd.get("node_id") != node_id:
            return False
        valid_ids = [o["id"] for o in pd.get("options", [])]
        if choice not in valid_ids:
            return False
        _RESOLUTIONS.setdefault(run_id, {})[node_id] = choice
        event = _RESUME_EVENTS.setdefault(run_id, threading.Event())
    event.set()
    return True


# ---------------------------------------- M4: community-mode resolver wrapper


def _resolve_community(
    run_id: str, total_nodes: int,
    discussion: DiscussionResult, timeout_sec: int,
):
    """Run the Moltbook resolver while exposing its live state via the
    run status file (pending_community). This lets the frontend show
    a banner with the Moltbook post URL and a live vote tally.

    Returns (winner_option_id, community_result_dict_or_None).
    """
    with _RUNS_LOCK:
        state = _RUNS.get(run_id)
        if state is None:
            raise RuntimeError(f"community: run {run_id} not in registry")

    state.status = "awaiting_community"
    state.pending_community = {
        "node_id": discussion.node_id,
        "question": discussion.question,
        "status": "posting",
        "post_url": "",
        "post_id": "",
        "votes": [],
        "timeout_sec": timeout_sec,
        "elapsed_sec": 0,
        "message": "Posting decision to Moltbook…",
    }
    state.current_message = f"Community voting on {discussion.node_id}…"
    _write_status(state, total_nodes)

    # Progress callback lets the resolver push live tallies into
    # pending_community. The resolver's own 0..100 pct is ignored —
    # the frontend derives visual progress from elapsed/timeout instead.
    def on_community(_pct: int, msg: str) -> None:
        if state.pending_community is None:
            return
        state.pending_community["message"] = msg
        state.current_message = msg
        _write_status(state, total_nodes)

    result = resolve_community_decision(
        discussion,
        run_id=run_id,
        timeout_sec=timeout_sec,
        emit=on_community,
    )

    # Record the full result and clear the pending-community banner
    state.resolved_decisions.append({
        "node_id": discussion.node_id,
        "question": discussion.question,
        "choice": result.winner_option_id,
        "source": result.source,
        "agent_majority_choice": discussion.agent_majority_choice,
        "vote_counts": discussion.vote_counts,
        "community": result.to_dict(),
    })
    state.pending_community = None
    state.status = "running"
    state.current_message = (
        f"Community resolved {discussion.node_id} = "
        f"{result.winner_option_id} ({result.source})"
    )
    _write_status(state, total_nodes)

    return result.winner_option_id, result.to_dict()


def read_run_status(run_id: str) -> Optional[Dict[str, Any]]:
    """Read a run's status dict from disk. Used by the status endpoint."""
    path = _run_status_path(run_id)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


# States that mean "the worker thread should still be alive". Anything in one
# of these on disk WITHOUT a matching in-memory _RUNS entry is an orphan — its
# worker died (process restart / crash) but the status file was frozen at its
# last write. The frontend would keep reattaching to it forever, so we heal it.
_LIVE_STATUSES = {"running", "queued", "planning",
                  "awaiting_decision", "awaiting_community"}

# Never heal a run younger than this, whatever its heartbeat says. A backstop
# for the gap between reserve_run() and start_run(): the row exists and is
# 'running', but no worker owns it yet, so the only thing standing between it
# and reconcile is a heartbeat. keep_alive() now covers the planning call, but
# any future pre-start step that nobody remembers to instrument would reopen
# the same hole — and the cost of being wrong in this direction is a real run
# killed mid-plan, against at most this many minutes of a dead run holding an
# owner's concurrency slot.
try:
    _MIN_ORPHAN_AGE_SEC = max(120, int(os.environ.get("RECONCILE_MIN_AGE_SEC", "600")))
except ValueError:
    _MIN_ORPHAN_AGE_SEC = 600

# What actually happened, as far as reconcile can tell. The old single string
# said "backend restarted; worker lost" for every case, which was wrong for the
# common one — nothing had restarted; the run was still being planned.
_ERR_NEVER_STARTED = ("run interrupted before it started — planning did not "
                      "finish. Nothing ran; safe to start again.")
_ERR_LOST_WORKER = ("run interrupted — the backend was replaced while this "
                    "run was in progress.")
_ERR_NO_OWNER = ("run interrupted — no worker was running it. Safe to start "
                 "again.")


def reconcile_orphan_runs(clear_heartbeats: bool = False) -> int:
    """Mark every on-disk run that LOOKS live but has no in-memory worker as
    'interrupted'. Returns the number healed.

    Called at app startup AND periodically (see start_periodic_reconcile).
    A run is an orphan when its status is live-looking but it is neither in this
    process's _RUNS nor backed by a fresh (<120s) heartbeat from another worker.

    clear_heartbeats: pass True ONLY from the single-worker startup call. The
    process just (re)started, so _RUNS is empty and EVERY persisted heartbeat is
    a ghost of the dead previous process — but a stale-but-recent one (written
    <120s before the restart) would make the heartbeat guard below skip the
    orphan for up to 2 minutes, which on a fast restart left the run frozen at
    'running' forever (reconcile only ran once). Wiping heartbeats first lets
    this pass heal those orphans immediately. Do NOT set this on the periodic
    call — by then live runs are heartbeating and must be preserved; the
    periodic pass instead relies on a dead run's heartbeat going naturally stale.
    """
    healed = 0
    if clear_heartbeats:
        try:
            n = signals().clear_all_heartbeats()
            if n:
                logger.info(f"reconcile: cleared {n} orphan heartbeat(s) at startup")
        except Exception as e:  # noqa: BLE001
            logger.warning(f"reconcile: clear_all_heartbeats skipped: {e}")
    try:
        uploads = _uploads_dir()
    except Exception:
        return 0
    for path in uploads.glob("_run_*.status.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if data.get("status") not in _LIVE_STATUSES:
            continue  # already terminal — leave it
        run_id = data.get("run_id") or ""
        with _RUNS_LOCK:
            alive = run_id in _RUNS
        if alive:
            continue  # a real worker owns this one — don't touch
        # Multi-worker guard: a fresh heartbeat on the signal bus means the
        # run is alive inside ANOTHER worker process — this worker just
        # (re)started and must not mark it interrupted.
        hb = signals().last_heartbeat(run_id)
        if hb is not None and (time.time() - hb) < 180:
            continue
        # Age floor — see _MIN_ORPHAN_AGE_SEC. reserve_run() writes one of these
        # files before the worker exists, so this pass races the planner too.
        started = data.get("started_at")
        if isinstance(started, (int, float)) and (time.time() - started) < _MIN_ORPHAN_AGE_SEC:
            continue
        # Orphan: freeze it as interrupted so it stops looking live.
        # A run with no workflow_id and no finished nodes never got past
        # planning; anything else was mid-flight when its worker vanished.
        never_started = not data.get("workflow_id") and not data.get("nodes_done")
        data["status"] = "interrupted"
        data["error"] = (data.get("error")
                         or (_ERR_NEVER_STARTED if never_started else _ERR_LOST_WORKER))
        if data.get("finished_at") is None:
            data["finished_at"] = time.time()
        try:
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                            encoding="utf-8")
            healed += 1
        except Exception:
            continue
        # Also heal the DB row. The concurrency gate ("one active run per
        # owner", /api/workflow/run → 429) reads Project.status — a placeholder
        # row stuck at 'running' after a worker died blocks that owner's every
        # future run forever, including benchmark arena runs.
        try:
            from datetime import datetime
            from ..db import session_scope
            from ..models_db import Project
            with session_scope() as s_db:
                for prow in s_db.query(Project).filter_by(
                        run_id=run_id, status="running").all():
                    prow.status = "failed"
                    prow.error = (prow.error
                                  or (_ERR_NEVER_STARTED if never_started
                                      else _ERR_LOST_WORKER))
                    # Stamp a finish time so the frontend doesn't render a
                    # terminal-but-unfinished row as still in-progress.
                    if prow.finished_at is None:
                        prow.finished_at = datetime.utcnow()
        except Exception as db_err:  # noqa: BLE001
            logger.warning(f"reconcile: could not heal Project row for "
                           f"{run_id}: {db_err}")
    # Second pass — DB-side. The file loop above only heals Project rows
    # whose status FILE still reads 'running'; rows whose file was healed by
    # an older build (before the DB-heal existed), or that never had a file,
    # stay 'running' in the DB forever — the dashboard keeps listing them as
    # active and the frontend reattaches to a ghost on every #studio entry.
    try:
        from datetime import datetime
        from ..db import session_scope
        from ..models_db import Project
        with session_scope() as s_db:
            now_utc = datetime.utcnow()
            for prow in s_db.query(Project).filter_by(status="running").all():
                rid = prow.run_id or ""
                with _RUNS_LOCK:
                    alive = rid in _RUNS
                if alive:
                    continue
                hb = signals().last_heartbeat(rid) if rid else None
                if hb is not None and (time.time() - hb) < 120:
                    continue
                # Age floor. This pass is the one that produced every false
                # positive we have on record: reserve_run() inserts the row as
                # 'running' before the worker exists, so between the seeded
                # heartbeat expiring at 120s and the next 90s sweep, a run still
                # being planned looked exactly like a dead one. Every wrongly
                # healed row in the DB died at 2:05–3:13 — squarely inside that
                # [120s, 210s] window and nowhere near a real interruption.
                # created_at is UTC-naive (datetime.utcnow), same as now_utc.
                created = prow.created_at
                if created is not None:
                    try:
                        if (now_utc - created).total_seconds() < _MIN_ORPHAN_AGE_SEC:
                            continue
                    except TypeError:
                        pass  # tz-aware row from an older build — don't guess
                prow.status = "failed"
                prow.error = prow.error or _ERR_NO_OWNER
                if prow.finished_at is None:
                    prow.finished_at = now_utc
                healed += 1
    except Exception as db_err:  # noqa: BLE001
        logger.warning(f"reconcile: DB running-row sweep skipped: {db_err}")
    if healed:
        logger.info(f"reconcile_orphan_runs: healed {healed} orphan run(s) "
                    f"to 'interrupted'")
    return healed


_reconcile_thread_started = False
_reconcile_thread_lock = threading.Lock()


def start_periodic_reconcile() -> None:
    """Run reconcile_orphan_runs() on a loop in a daemon thread.

    The one-shot startup reconcile can't catch a run whose heartbeat is still
    within the 120s window at boot (it looks live). This background pass
    re-checks every RECONCILE_INTERVAL_SEC (default 90s): a genuinely dead run
    is no longer heartbeating, so its heartbeat goes stale and the next pass
    heals it; a genuinely live run keeps heartbeating every 30s and is always
    preserved. Idempotent — starts at most one thread per process."""
    global _reconcile_thread_started
    with _reconcile_thread_lock:
        if _reconcile_thread_started:
            return
        _reconcile_thread_started = True
    try:
        interval = max(30, int(os.environ.get("RECONCILE_INTERVAL_SEC", "90")))
    except ValueError:
        interval = 90

    def _loop() -> None:
        while True:
            time.sleep(interval)
            try:
                # No clear_heartbeats here: live runs are heartbeating now and
                # must survive. Dead runs' heartbeats go stale on their own.
                reconcile_orphan_runs()
            except Exception as e:  # noqa: BLE001
                logger.warning(f"periodic reconcile pass failed: {e}")

    threading.Thread(target=_loop, name="reconcile-loop", daemon=True).start()
    logger.info(f"periodic reconcile started (every {interval}s)")


# ---------------------------------------------------------------- Topological sort


def _topological_order(dag: WorkflowDAG) -> List[WorkflowNode]:
    """Return nodes in a valid execution order. Raises on cycles.

    If the DAG has no edges (unusual), falls back to the declared node
    order — which the Manager Agent is prompted to emit in execution
    order anyway.
    """
    nodes_by_id: Dict[str, WorkflowNode] = {n.id: n for n in dag.nodes}

    if not dag.edges:
        return list(dag.nodes)

    indegree: Dict[str, int] = defaultdict(int)
    successors: Dict[str, List[str]] = defaultdict(list)
    for a, b in dag.edges:
        successors[a].append(b)
        indegree[b] += 1

    # Seed with nodes that have no incoming edges, preserving declared
    # order to keep the UX predictable
    queue = deque(n.id for n in dag.nodes if indegree[n.id] == 0)
    ordered: List[WorkflowNode] = []
    while queue:
        nid = queue.popleft()
        ordered.append(nodes_by_id[nid])
        for succ in successors[nid]:
            indegree[succ] -= 1
            if indegree[succ] == 0:
                queue.append(succ)

    if len(ordered) != len(dag.nodes):
        missing = set(nodes_by_id.keys()) - {n.id for n in ordered}
        raise RuntimeError(
            f"workflow has a cycle; unreached nodes: {missing}"
        )
    return ordered


# ---------------------------------------------------------------- Run orchestrator


def _new_run_id() -> str:
    return uuid.uuid4().hex[:12]


def _promote_project_row(run_id: str, project_id: str,
                          status: str,
                          finished_at: Optional[float] = None,
                          error: Optional[str] = None) -> None:
    """Update the placeholder Project row (id=`run_<run_id>`) created at
    start_run time:
      - rename id from `run_<run_id>` to the real `project_id`
      - set status (completed / failed)
      - set finished_at + error fields

    SQL primary keys can't be updated in-place via ORM; we copy fields
    to a new row with the new id, then delete the old. If no placeholder
    row exists (e.g. anonymous flow with ALLOW_ANON before user_id was
    set), we silently skip — there's nothing for the dashboard to track.
    """
    try:
        from datetime import datetime
        from ..db import session_scope
        from ..models_db import Project
    except Exception as e:
        logger.warning(f"_promote_project_row: DB modules not available: {e}")
        return

    placeholder_id = f"run_{run_id}"
    try:
        with session_scope() as s:
            placeholder = s.get(Project, placeholder_id)
            if placeholder is None:
                return  # no row to promote (dev/anon flow before fix)
            # The cancel endpoint flips the row to 'cancelled' the instant the
            # user clicks Cancel (see _mark_project_cancelled_now). If the
            # worker then finishes its final node before noticing the cancel
            # flag (narrow race) and calls this with status='completed'/'failed',
            # it must NOT resurrect the row — the user's cancel wins.
            if placeholder.status == 'cancelled' and status != 'cancelled':
                logger.info(f"_promote_project_row: {run_id} already cancelled "
                            f"— skipping late '{status}' promote")
                return
            owner = placeholder.owner_id
            scenario = placeholder.scenario
            title = placeholder.title
            run_id_val = placeholder.run_id

            # If id stayed the same (project_id == placeholder_id, e.g. a
            # failed run that never minted a real project_id), just
            # update in-place.
            if project_id == placeholder_id:
                placeholder.status = status
                placeholder.error = error
                if finished_at:
                    # utcfromtimestamp (NOT fromtimestamp) so finished_at
                    # uses the same UTC-naive convention as created_at
                    # (which uses datetime.utcnow). Mixing local and UTC
                    # made the dashboard show "8h ago" for runs that
                    # finished seconds ago in UTC+8 timezones.
                    placeholder.finished_at = datetime.utcfromtimestamp(finished_at)
                return

            # Otherwise: create new row, delete old. We commit between to
            # avoid violating any unique-id constraint.
            s.delete(placeholder)
            s.flush()
            new_row = Project(
                id=project_id,
                owner_id=owner,
                scenario=scenario,
                title=title,
                status=status,
                run_id=run_id_val,
                error=error,
                finished_at=datetime.utcfromtimestamp(finished_at) if finished_at else None,
            )
            s.add(new_row)
    except Exception as e:
        logger.warning(f"_promote_project_row failed for {run_id}: {e}")


def reserve_run(owner_user_id: str, question: str = "") -> str:
    """Pre-create a placeholder Project row (status='running') and mint its
    run_id BEFORE the (slow) DAG planning LLM call, so the dashboard shows the
    run and the one-run-per-account slot is held from the instant the user
    clicks Run — not only once /run fires. start_run(run_id=...) later REUSES
    this row instead of creating a new one.

    Seeds one heartbeat so the periodic reconcile's 120s grace covers the
    planning window (before start_run's heartbeat loop takes over); planning is
    normally well under that. Best-effort on the DB (mirrors start_run's
    placeholder insert). Returns the reserved run_id.
    """
    run_id = _new_run_id()
    try:
        from ..db import session_scope
        from ..models_db import Project
        with session_scope() as s:
            s.add(Project(
                id=f"run_{run_id}",       # placeholder id, renamed on promotion
                owner_id=owner_user_id,
                scenario=(question or "")[:500],
                title=(question or "")[:200],
                status="running",
                run_id=run_id,
            ))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"reserve_run: could not insert placeholder row: {e}")
    # Seed a status file too, so /run/<id>/status reports 'running' during the
    # planning gap (before start_run writes the real one). Without it, a fresh
    # reattach — which VERIFIES status=='running' via that endpoint — would find
    # no file (404) and drop the run even though the dashboard row exists.
    try:
        _run_status_path(run_id).write_text(json.dumps({
            "run_id": run_id, "workflow_id": None, "status": "running",
            "current_node_id": None, "current_node_pct": 0,
            "message": "Preparing your run…", "progress": 0,
            "nodes_done": [], "nodes_failed": [],
            "project_id": None, "report_id": None,
            "started_at": time.time(), "finished_at": None, "error": None,
            "pending_decision": None, "pending_community": None,
            "resolved_decisions": {}, "timeline_cursor": 0,
            "owner_user_id": owner_user_id,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"reserve_run: status seed failed: {e}")
    try:
        signals().heartbeat(run_id)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"reserve_run: heartbeat seed failed: {e}")
    return run_id


@contextlib.contextmanager
def keep_alive(run_id: Optional[str], every: float = 30.0):
    """Heartbeat `run_id` on a timer for the duration of the block.

    reserve_run() seeds exactly one heartbeat and start_run() only begins the
    real heartbeat loop once the worker thread exists. Everything in between —
    the Manager Agent's planning call, retries included — was covered by nothing
    but that single beat and reconcile's 120s grace. Planning slower than that
    got the run marked "interrupted" while it was still being planned, which is
    what the 2:05–3:13 cluster of failed runs in the DB all were.

    A timer rather than a beat between attempts: one slow LLM call can outlast
    the grace on its own, so the beat has to be independent of attempt
    boundaries. No-ops when run_id is falsy so non-eager callers can wrap
    unconditionally.
    """
    if not run_id:
        yield
        return
    stop = threading.Event()

    def _beat() -> None:
        while not stop.wait(every):
            try:
                signals().heartbeat(run_id)
            except Exception as e:  # noqa: BLE001
                logger.warning(f"keep_alive heartbeat failed for {run_id}: {e}")

    t = threading.Thread(target=_beat, name=f"keepalive-{run_id}", daemon=True)
    t.start()
    try:
        yield
    finally:
        stop.set()


def discard_reserved_run(run_id: str) -> None:
    """Undo reserve_run when planning fails before the run ever starts, so a
    reserved slot doesn't linger as a phantom 'running' row. Deletes the
    placeholder row (only if still 'running') and clears its signals."""
    try:
        from ..db import session_scope
        from ..models_db import Project
        with session_scope() as s:
            row = s.get(Project, f"run_{run_id}")
            if row is not None and row.status == "running":
                s.delete(row)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"discard_reserved_run failed for {run_id}: {e}")
    # Remove the seeded status file so reconcile doesn't later "heal" a phantom.
    try:
        p = _run_status_path(run_id)
        if p.exists():
            p.unlink()
    except Exception:  # noqa: BLE001
        pass
    try:
        signals().clear(run_id)
    except Exception:  # noqa: BLE001
        pass


def start_run(dag: WorkflowDAG, *,
              decision_owner_overrides: Optional[Dict[str, bool]] = None,
              backend_url: Optional[str] = None,
              poll_interval: float = 3.0,
              owner_user_id: Optional[str] = None,
              run_id: Optional[str] = None,
              locale: Optional[str] = None) -> str:
    """Kick off a workflow run in a background daemon thread. Returns
    the run_id immediately; the caller polls /run/<id>/status.

    decision_owner_overrides maps node_id -> user_owns (True/False) and
    lets the user opt in/out of individual decision points at run time
    without re-planning the DAG. Only applied in user mode; ignored
    otherwise.

    backend_url: handlers self-call this URL for /api/* endpoints.
    Defaults to http://127.0.0.1:$PORT (read from env at call time).
    On Render $PORT is 10000; locally 5001.

    owner_user_id: Privy DID of the user who started the run. Used to
    pre-create a Project row owned by them; the project_id from the
    final bundle promotion will update that row.
    """
    if backend_url is None:
        backend_url = _self_url()
    # A run_id passed in means /plan already reserved this run (placeholder row
    # + slot created eagerly, before planning). Reuse it and skip the row insert
    # below; otherwise mint a fresh one and create the row here as before.
    reused = bool(run_id)
    if not run_id:
        run_id = _new_run_id()
    state = _RunState(
        run_id=run_id,
        workflow_id=dag.workflow_id,
        status="queued",
        started_at=time.time(),
    )
    state.owner_user_id = owner_user_id  # set on dataclass dynamically
    with _RUNS_LOCK:
        _RUNS[run_id] = state

    # Seed an immediate status file so polling sees something right away
    _write_status(state, total_nodes=len(dag.nodes))

    # Heartbeat sidecar: lets other workers' startup reconciliation tell this
    # LIVE run apart from an orphan of a dead process, and picks up
    # cross-worker cancel signals even while the worker thread is deep inside
    # a long LLM call (which has no abort path of its own).
    def _heartbeat_loop() -> None:
        terminal = ("completed", "failed", "cancelled", "interrupted")
        try:
            signals().heartbeat(run_id)
        except Exception as hb_err:  # noqa: BLE001
            logger.warning(f"heartbeat init failed for {run_id}: {hb_err}")
        while state.status not in terminal:
            time.sleep(15)
            try:
                signals().heartbeat(run_id)
                if signals().cancel_requested(run_id) and not state.cancel_requested:
                    state.cancel_requested = True
                    with _RUNS_LOCK:
                        ev = _RESUME_EVENTS.get(run_id)
                    if ev is not None:
                        ev.set()
            except Exception as hb_err:  # noqa: BLE001
                logger.warning(f"heartbeat tick failed for {run_id}: {hb_err}")
        try:
            signals().clear(run_id)
        except Exception:  # noqa: BLE001
            pass

    threading.Thread(target=_heartbeat_loop, daemon=True).start()

    # Pre-create a placeholder Project row so the dashboard can show
    # "running" entries before the run finishes. The real project_id
    # gets minted when the executor renames the temp dir; we update the
    # row at that point. Using run_id as the temporary project id since
    # they're 1:1 until promotion. Skipped when `reused` — /plan's
    # reserve_run already created this row.
    if owner_user_id and not reused:
        try:
            from ..db import session_scope
            from ..models_db import Project
            with session_scope() as s:
                p = Project(
                    id=f"run_{run_id}",  # placeholder id, will be renamed
                    owner_id=owner_user_id,
                    scenario=(dag.question or "")[:500],
                    title=(dag.question or "")[:200],
                    status="running",
                    run_id=run_id,
                )
                s.add(p)
        except Exception as e:
            logger.warning(f"could not insert placeholder Project row: {e}")

    # Capture the request-time locale so the background thread emits
    # status messages (`t(...)`) in the SAME language the user sees in
    # the UI. Without this every workflow ran with the default 'zh'
    # locale, producing the Chinese strings ("[2/4] 生成Agent人设...")
    # that bled into the English UI.
    thread = threading.Thread(
        target=_run_worker,
        args=(run_id, dag, backend_url, poll_interval,
              decision_owner_overrides or {}, locale),
        daemon=True,
    )
    thread.start()
    return run_id


def _unmet_tool_prereqs(dag: WorkflowDAG, ordered) -> List[str]:
    """Tool prerequisites that the execution order does not satisfy.

    Uses the topological order rather than the raw edge list: that is the
    sequence nodes will actually run in, so "does the producer run before the
    consumer" is exactly the question being asked. The rule table lives on
    WorkflowDAG so the planner's validator and this check cannot drift apart.
    """
    from ..models.workflow import TOOL_PREREQS as prereqs
    if not prereqs:
        return []
    problems: List[str] = []
    seen_tools: set = set()
    for node in ordered:
        tool = getattr(node, "tool", None)
        for need in prereqs.get(tool or "", ()):
            if need not in seen_tools:
                problems.append(
                    f"node '{node.id}' needs a '{need}' node to run before it, "
                    f"and none does"
                )
        if tool:
            seen_tools.add(tool)
    return problems


def _run_worker(run_id: str, dag: WorkflowDAG,
                backend_url: str, poll_interval: float,
                decision_owner_overrides: Dict[str, bool],
                locale: Optional[str] = None) -> None:
    """Background thread body — actually executes the DAG."""
    # Re-activate the request's locale on this thread so every t(...)
    # call inside workflow_nodes / report_agent / zep_tools resolves to
    # the user's chosen language. Threading.local from the request
    # context doesn't propagate automatically.
    if locale:
        try:
            from ..utils.locale import set_locale
            set_locale(locale)
        except Exception as e:
            logger.warning(f"could not set locale for worker thread: {e}")

    with _RUNS_LOCK:
        state = _RUNS[run_id]
    total = len(dag.nodes)

    try:
        ordered = _topological_order(dag)
    except Exception as e:
        state.status = "failed"
        state.error = f"topological sort failed: {e}"
        state.finished_at = time.time()
        _write_status(state, total)
        logger.error(f"run {run_id} failed sort: {e}")
        return

    # Pre-flight. WorkflowDAG already rejects a plan whose tool prerequisites
    # are missing, but a DAG can also reach the executor from a cache, a
    # resumed run, or a hand-edited override — paths that never re-validate.
    # Checking here costs nothing and turns "died on the last node after eight
    # nodes of real work" into "failed in the first second".
    missing = _unmet_tool_prereqs(dag, ordered)
    if missing:
        state.status = "failed"
        state.error = "; ".join(missing)
        state.finished_at = time.time()
        _write_status(state, total)
        logger.error(f"run {run_id} failed pre-flight: {state.error}")
        return

    # Per-run scratch dir. After success we rename it to the project_id
    # so the existing /api/project/<id>/data endpoint can serve results.
    tmp_dir = _uploads_dir() / f"_run_{run_id}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    # Stash the full DAG (including time_horizon / confidence_level) so
    # /api/project/<id>/data can recover those user-input values when
    # re-rendering analytics for an old run.
    try:
        (tmp_dir / "01_workflow_dag.json").write_text(
            dag.model_dump_json(indent=2), encoding="utf-8"
        )
    except Exception as e:
        logger.warning(f"could not save workflow_dag.json: {e}")

    def on_progress(node_id: str, pct: int, msg: str) -> None:
        state.current_node_id = node_id
        state.current_node_pct = pct
        state.current_message = msg
        _write_status(state, total)

    def request_decision(discussion: DiscussionResult, timeout_sec: int) -> str:
        return pause_for_decision(run_id, total, discussion, timeout_sec)

    def resolve_community(discussion: DiscussionResult, timeout_sec: int):
        """M4: post to Moltbook, poll votes, return (winner_id, result_dict).
        Also flips run status to awaiting_community while voting is open so
        the frontend can show a banner + live tally."""
        try:
            # Attach a live-tally callback so the status file updates while
            # the resolver is polling upvotes.
            return _resolve_community(run_id, total, discussion, timeout_sec)
        except MoltbookNotConfiguredError as e:
            logger.warning(f"run {run_id} community mode unavailable: {e}")
            return discussion.agent_majority_choice, None

    def emit_event_cb(event_type: str, data: Dict[str, Any],
                      node_id: Optional[str] = None) -> None:
        emit_run_event(run_id, event_type, data, node_id)

    ctx = NodeContext(
        run_dir=tmp_dir,
        requirement=dag.question,
        backend_url=backend_url,
        agent_count=dag.agent_count,
        max_rounds=dag.max_rounds,
        mode=dag.mode,
        progress=on_progress,
        poll_interval=poll_interval,
        request_decision=request_decision,
        resolve_community=resolve_community,
        emit_event_cb=emit_event_cb,
        is_cancelled=lambda: state.cancel_requested,
        locale=locale,  # forwarded as Accept-Language on every /api/* call
        time_horizon=dag.time_horizon,
        confidence_level=dag.confidence_level,
        scenario_mode=getattr(dag, 'scenario_mode', 'dual'),
        economic_models=list(getattr(dag, 'economic_models', []) or []),
        analysis_focus=list(getattr(dag, 'analysis_focus', []) or []),
        doc_text=getattr(dag, 'doc_text', None),
        audience=getattr(dag, 'audience', None),
        perspective=getattr(dag, 'perspective', None),
    )
    # User-confirmed step-0 analysis (angle + edited hierarchy): the
    # stakeholder node trusts it instead of re-classifying.
    ctx.topic_analysis = getattr(dag, 'topic_analysis', None)
    # 经济模拟 / 个人决策 / Loka World 2.0 (v2). Personal runs carry the confirmed profile card.
    ctx.sim_kind = getattr(dag, 'sim_kind', None) or 'economic'
    ctx.personal_profile = getattr(dag, 'personal_profile', None)
    ctx.scope = getattr(dag, 'scope', None)
    ctx.slots = getattr(dag, 'slots', None)
    ctx.seed_label = getattr(dag, 'seed_label', None)
    ctx.video_ratio = getattr(dag, 'video_ratio', None)
    ctx.sub_lang = getattr(dag, 'sub_lang', None)
    # Seed the geography anchor from step 0 so it is available even when the
    # DAG has no build_world node. build_world overwrites this with the world's
    # own (authoritative) value when it runs — see handle_world_building.
    ctx.countries = [str(c).strip()
                     for c in ((ctx.topic_analysis or {}).get('countries') or [])
                     if str(c).strip()]

    # Apply per-node decision-owner overrides. We mutate the node specs
    # in-place because this DAG instance is scoped to this run — not the
    # cached one in api/workflow.py (Pydantic models default to deep
    # copies on validation, but start_run receives whatever the caller
    # passes). To be safe, clone the nodes before mutating.
    if decision_owner_overrides and dag.mode == "user":
        for node in ordered:
            if (node.decision_point is not None
                    and node.id in decision_owner_overrides):
                node.decision_point.user_owns = bool(
                    decision_owner_overrides[node.id]
                )

    state.status = "running"
    _write_status(state, total)

    # Reset the thread-local search counters so this run starts with
    # a clean slate. Daemon threads can be reused by the executor across
    # runs depending on the pool — without this reset, run N+1 might
    # inherit run N's stale entries.
    try:
        from .web_search import reset_session
        reset_session()
    except Exception:
        pass

    def _on_cancel_unwind(reason: str = "cancelled by user"):
        """Shared finaliser for cancel paths — keeps DB row, status file
        and timeline consistent so the frontend's status poll observes a
        clean terminal state."""
        # Kill the simulation subprocess if one is live for this run. Marking
        # the workflow 'cancelled' alone left the detached OASIS process (spawned
        # start_new_session) running in the background — burning ~GBs of RAM with
        # no worker to advance it. stop_simulation terminates its process group;
        # best-effort (raises if the sim isn't running / already gone).
        sim_id = getattr(ctx, "simulation_id", None)
        if sim_id:
            try:
                from .simulation_runner import SimulationRunner
                SimulationRunner.stop_simulation(sim_id)
                logger.info(f"run {run_id} cancel: stopped simulation {sim_id}")
            except Exception as e:  # noqa: BLE001
                logger.debug(f"run {run_id} cancel: stop_simulation skipped: {e}")
        state.status = "cancelled"
        state.error = reason
        state.finished_at = time.time()
        state.current_node_pct = 0
        state.current_message = reason
        emit_run_event(run_id, "run_cancelled", {
            "reason": reason,
            "cancelled_at": state.cancelled_at,
        }, node_id=state.current_node_id)
        _write_status(state, total)
        _promote_project_row(run_id, f"run_{run_id}", status="cancelled",
                             error=reason,
                             finished_at=state.finished_at)
        with _RUNS_LOCK:
            _RESUME_EVENTS.pop(run_id, None)
            _RESOLUTIONS.pop(run_id, None)
        logger.info(f"run {run_id} cancelled cleanly")

    def _release_sim(where: str = "") -> None:
        """Release this run's resident OASIS sim subprocess (idempotent).

        The sim is kept alive after its rounds so the report agent can
        interview agents; the report node frees it on the HAPPY path. But a run
        that FAILS (or throws) after the sim started never reached that release,
        leaving the ~1.5-2GB process alive — a 'zombie sim' that piles up across
        runs and OOMs small hosts. Call this on every terminal path so no run
        ever leaks it. No-op if there's no sim or it's already gone."""
        sim_id = getattr(ctx, "simulation_id", None)
        if not sim_id:
            return
        try:
            from .simulation_runner import SimulationRunner
            if SimulationRunner.shutdown_env(sim_id):
                logger.info(f"run {run_id} released sim {sim_id}"
                            + (f" ({where})" if where else ""))
        except Exception as e:  # noqa: BLE001
            logger.debug(f"run {run_id} sim release skipped: {e}")

    # Caller may cancel before the worker even gets here (very narrow
    # race window). Honour it immediately rather than running a node.
    if state.cancel_requested:
        _on_cancel_unwind()
        return

    # Run-level timing ledger so the post-run summary covers ALL nodes
    # (not just the report phase). Mirrors the per-section timing in
    # ReportAgent. Stored on state for /run/<id>/status to surface later.
    state.node_timings = []  # list of { node_id, name, seconds }
    _run_t0 = time.time()

    # Point the trace writer at this run's folder. An env var rather than a
    # threaded-through argument: the LLM client that emits most events is
    # imported by sixteen modules and also runs inside the simulation
    # subprocess, which inherits the environment for free. Set before the first
    # node so nothing that a node does goes unrecorded.
    try:
        os.environ["LOKA_RUN_DIR"] = str(tmp_dir)
        _trace.emit("run_start", dag.question or "run",
                    data={"nodes": len(ordered), "agents": dag.agent_count,
                          "rounds": dag.max_rounds, "mode": dag.mode})
    except Exception:                                   # noqa: BLE001
        pass

    for node in ordered:
        # Between-node cancel checkpoint. Catching here keeps the loop's
        # try/except boundary intact for normal node-failure handling.
        if state.cancel_requested:
            _on_cancel_unwind()
            return
        _node_t0 = time.time()
        try:
            logger.info(f"run {run_id} -> node {node.id} ({node.name})")
            on_progress(node.id, 0, f"Starting {node.name}")
            emit_run_event(run_id, "node_started", {
                "name": node.name,
                "tool": getattr(node, "tool", None) or getattr(node, "kind", ""),
                "description": getattr(node, "description", "") or "",
            }, node_id=node.id)
            _trace.emit("stage_start", node.name, data={
                "node_id": node.id,
                "tool": getattr(node, "tool", None) or getattr(node, "kind", ""),
                "inputs": list(getattr(node, "inputs", None) or []),
                "produces": list(getattr(node, "produces", None) or []),
                "desc": (getattr(node, "description", "") or "")[:200],
            })
            dispatch_node(ctx, node)
            # Surface the project id as soon as world_building mints it (it
            # used to appear in the status payload only at completion) — the
            # frontend needs it MID-RUN to fetch real profiles / discussion.
            if getattr(ctx, "project_id", None) and not state.project_id:
                state.project_id = ctx.project_id
            state.nodes_done.append(node.id)
            state.current_node_pct = 100
            _node_elapsed = round(time.time() - _node_t0, 2)
            # The artefact is at its most reachable right here: the node just
            # wrote it and tmp_dir has not been renamed onto the project dir
            # yet. Reading it from a poll instead would mean a second request
            # per stage against a directory that moves when the run ends.
            try:
                from ..utils.trace_summary import summarize as _summarize
                # node.id as well as the tool: a single-agent / multi-agent node
                # has no tool, and its artefact is named after the node, so the
                # id is the only handle on what it wrote.
                _content = _summarize(getattr(node, "tool", None), tmp_dir,
                                      node_id=node.id)
            except Exception:                           # noqa: BLE001
                _content = []
            _trace.emit("stage_end", node.name, ms=_node_elapsed * 1000.0,
                        data={"node_id": node.id,
                              "produces": list(getattr(node, "produces", None) or []),
                              "content": _content})
            state.node_timings.append({
                "node_id": node.id,
                "name": node.name,
                "seconds": _node_elapsed,
            })
            logger.info(
                f"[timing] run {run_id} node {node.id} "
                f"({node.name}) finished in {_node_elapsed}s"
            )
            emit_run_event(run_id, "node_completed", {
                "name": node.name,
            }, node_id=node.id)
            _write_status(state, total)
        except _RunCancelled:
            # Handler observed the cancel flag and bailed via the
            # NodeContext.is_cancelled callback. Treat as clean cancel
            # rather than node failure.
            _trace.emit("stage_end", node.name, ok=False,
                        ms=(time.time() - _node_t0) * 1000.0,
                        data={"node_id": node.id, "cancelled": True})
            _on_cancel_unwind()
            return
        except Exception as e:
            state.status = "failed"
            state.nodes_failed.append(node.id)
            stage = getattr(node, "tool", None)
            if stage in ("v2_world_setup", "v2_quant_models", "v2_agent_sim", "v2_verdict_report") and not ctx.artifacts.get("v2_verdict"):
                try:
                    from .v2_forecast import failure
                    from .. import v2_registry
                    v2_registry.publish(failure(ctx, stage))
                except Exception as audit_error:
                    logger.warning("Cannot record failed V2 attempt (%s)", type(audit_error).__name__)
            state.error = f"node {node.id} failed: {e}"
            state.finished_at = time.time()
            # Close the stage on the failure path too. Without this the
            # observatory leaves a dead step showing "running" forever, which
            # is the one thing this screen must never do.
            _trace.emit("stage_end", node.name, ok=False,
                        ms=(time.time() - _node_t0) * 1000.0,
                        data={"node_id": node.id, "error": str(e)[:300]})
            emit_run_event(run_id, "node_failed", {
                "name": node.name,
                "error": str(e),
            }, node_id=node.id)
            _write_status(state, total)
            logger.error(f"run {run_id} node {node.id} failed: {e}",
                         exc_info=True)
            # Mark the placeholder Project row as failed too
            _promote_project_row(run_id, f"run_{run_id}", status="failed",
                                 error=state.error,
                                 finished_at=state.finished_at)
            # A node failed AFTER the sim may have started (e.g. the report
            # node) — release the resident sim so a failed run never leaks it.
            _release_sim("node failure")
            return

    # Success: move tmp run dir to project_id home so /project/<id>/data works
    project_id = ctx.project_id or run_id
    final_dir = _uploads_dir() / project_id
    try:
        if final_dir.exists() and final_dir != tmp_dir:
            # Merge: move each child into the existing project dir,
            # overwriting if needed
            for item in tmp_dir.iterdir():
                target = final_dir / item.name
                if item.name == "forecast_records" and item.is_dir() and target.is_dir():
                    # A second publication must not erase earlier as-issued predictions.
                    from .v2_forecast import archive
                    for record in item.glob("*.json"):
                        archive(final_dir, json.loads(record.read_text(encoding="utf8")))
                        record.unlink()
                    item.rmdir()
                    continue
                if target.exists():
                    if target.is_dir():
                        import shutil
                        shutil.rmtree(target)
                    else:
                        target.unlink()
                item.rename(target)
            tmp_dir.rmdir()
        else:
            tmp_dir.rename(final_dir)
    except Exception as e:
        logger.warning(f"run {run_id} final dir move failed (run artifacts "
                       f"remain in tmp): {e}")

    state.status = "completed"
    state.project_id = project_id
    state.report_id = ctx.report_id
    state.current_node_id = None
    state.current_message = "Workflow complete"
    state.finished_at = time.time()
    _write_status(state, total)
    # Safety net: the report node frees the resident sim on the happy path;
    # release again here (idempotent) so completion never leaves it behind.
    _release_sim("completion")
    logger.info(f"run {run_id} completed -> project {project_id}")

    # Run-level timing summary — complements the per-section / per-tool
    # breakdown that ReportAgent already prints. Earlier the report-phase
    # summary said "TOTAL: 550s" but the actual run took ~14min because
    # stakeholder + ontology + profiles + simulation + charts weren't
    # measured. This block prints all of them.
    try:
        _run_elapsed = round(time.time() - _run_t0, 2)
        _lines = [f"[timing] run {run_id} breakdown:"]
        for nt in getattr(state, "node_timings", []) or []:
            _lines.append(
                f"  node {nt['node_id']} ({nt['name']}) = {nt['seconds']}s"
            )
        _lines.append(f"  RUN TOTAL: {_run_elapsed}s")
        logger.info("\n".join(_lines))
    except Exception as _te:
        logger.warning(f"could not print run timing summary: {_te}")

    # Log only timing, stage, status and counts for this thread's searches.
    try:
        from .web_search import dump_session
        summary = dump_session(run_id=run_id)
        if summary:
            logger.info(summary)
    except Exception as _se:
        logger.warning(f"could not print web_search summary: {_se}")

    # Promote the placeholder Project row (id=`run_<run_id>`) to the real
    # project_id so the dashboard reflects the final state. We can't
    # change a primary key in-place — instead, copy the placeholder's
    # owner/scenario into a new row with the real id, then delete the
    # placeholder.
    _promote_project_row(run_id, project_id, status="completed",
                         finished_at=state.finished_at)

    # Out-of-band completion notification. Fire-and-forget — if email
    # provider is misconfigured or transient-fails, the run is still
    # successful and the user can find it in their dashboard. Pulls
    # the user's email + (optional) existing share token from the DB.
    try:
        from datetime import datetime
        from ..db import session_scope
        from ..models_db import Project, User
        from .email_notify import send_run_completed_email
        with session_scope() as s:
            proj = s.get(Project, project_id)
            if proj is None or proj.notified_at is not None:
                # No row, or we already notified — skip. notified_at acts
                # as the de-dupe guard if the worker retries this block.
                pass
            else:
                user = s.get(User, proj.owner_id) if proj.owner_id else None
                # Mint the share token here if the project has none.
                #
                # The completion email's own link used to require a Privy
                # login, and that login cannot complete inside an email
                # client's in-app browser: the PKCE verifier lives in
                # sessionStorage, which does not survive the hand-off to the
                # system browser, so the sign-in throws "session expired" and
                # the app just re-opens the login modal. Reported from a phone
                # as "I log in and there is no report".
                #
                # A share link skips auth entirely (see lib/share_mode.js), so
                # it works in any browser or webview. Until now the token was
                # only ever minted by the admin endpoint, so a normal run had
                # share_token = None and the email fell back to the link that
                # cannot be opened.
                #
                # NOTE: this token is a bearer credential — whoever holds the
                # URL can read the report, with no account. That is the trade
                # being made deliberately so an emailed link opens on a phone.
                if not proj.share_token:
                    proj.share_token = secrets.token_urlsafe(32)
                    s.flush()
                ok = send_run_completed_email(
                    user_email=(user.email if user else None),
                    project_title=(proj.title or proj.scenario or ""),
                    project_id=project_id,
                    started_at=(
                        datetime.utcfromtimestamp(state.started_at)
                        if state.started_at else None
                    ),
                    finished_at=(
                        datetime.utcfromtimestamp(state.finished_at)
                        if state.finished_at else None
                    ),
                    share_token=proj.share_token,
                )
                if ok:
                    proj.notified_at = datetime.utcnow()
    except Exception as e:
        logger.warning(f"completion-email hook failed for {project_id}: {e}")

    # Clean up the resume event (the run is done, no future decisions)
    with _RUNS_LOCK:
        _RESUME_EVENTS.pop(run_id, None)
        _RESOLUTIONS.pop(run_id, None)
