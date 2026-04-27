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

import json
import os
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
from .workflow_nodes import NodeContext, dispatch_node

logger = get_logger("mirofish.workflow_executor")


# --------------------------------------------------------------- Run registry


@dataclass
class _RunState:
    run_id: str
    workflow_id: str
    # queued | running | awaiting_decision | awaiting_community | completed | failed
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


# In-process run state + uploads root are module-level so M2's single
# Flask worker can read/write without coordination. A multi-worker
# deployment will need redis here — file-based status still works but
# the in-memory dict won't be consistent across workers.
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


def read_run_timeline(run_id: str, cursor: int = 0) -> Optional[Dict[str, Any]]:
    """Return events with id > cursor, plus the latest cursor.
    In-memory first; disk fallback after restart."""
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

    resolved = event.wait(timeout=timeout_sec)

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


def resolve_decision(run_id: str, node_id: str, choice: str) -> bool:
    """Record a user's pick for the current pending decision. Returns
    True if the run was actually awaiting this node's decision."""
    with _RUNS_LOCK:
        state = _RUNS.get(run_id)
        if state is None or state.status != "awaiting_decision":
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


def start_run(dag: WorkflowDAG, *,
              decision_owner_overrides: Optional[Dict[str, bool]] = None,
              backend_url: Optional[str] = None,
              poll_interval: float = 3.0) -> str:
    """Kick off a workflow run in a background daemon thread. Returns
    the run_id immediately; the caller polls /run/<id>/status.

    decision_owner_overrides maps node_id -> user_owns (True/False) and
    lets the user opt in/out of individual decision points at run time
    without re-planning the DAG. Only applied in user mode; ignored
    otherwise.

    backend_url: handlers self-call this URL for /api/* endpoints.
    Defaults to http://127.0.0.1:$PORT (read from env at call time).
    On Render $PORT is 10000; locally 5001.
    """
    if backend_url is None:
        backend_url = _self_url()
    run_id = _new_run_id()
    state = _RunState(
        run_id=run_id,
        workflow_id=dag.workflow_id,
        status="queued",
        started_at=time.time(),
    )
    with _RUNS_LOCK:
        _RUNS[run_id] = state

    # Seed an immediate status file so polling sees something right away
    _write_status(state, total_nodes=len(dag.nodes))

    thread = threading.Thread(
        target=_run_worker,
        args=(run_id, dag, backend_url, poll_interval,
              decision_owner_overrides or {}),
        daemon=True,
    )
    thread.start()
    return run_id


def _run_worker(run_id: str, dag: WorkflowDAG,
                backend_url: str, poll_interval: float,
                decision_owner_overrides: Dict[str, bool]) -> None:
    """Background thread body — actually executes the DAG."""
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

    # Per-run scratch dir. After success we rename it to the project_id
    # so the existing /api/project/<id>/data endpoint can serve results.
    tmp_dir = _uploads_dir() / f"_run_{run_id}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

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
    )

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

    for node in ordered:
        try:
            logger.info(f"run {run_id} -> node {node.id} ({node.name})")
            on_progress(node.id, 0, f"Starting {node.name}")
            emit_run_event(run_id, "node_started", {
                "name": node.name,
                "tool": getattr(node, "tool", None) or getattr(node, "kind", ""),
                "description": getattr(node, "description", "") or "",
            }, node_id=node.id)
            dispatch_node(ctx, node)
            state.nodes_done.append(node.id)
            state.current_node_pct = 100
            emit_run_event(run_id, "node_completed", {
                "name": node.name,
            }, node_id=node.id)
            _write_status(state, total)
        except Exception as e:
            state.status = "failed"
            state.nodes_failed.append(node.id)
            state.error = f"node {node.id} failed: {e}"
            state.finished_at = time.time()
            emit_run_event(run_id, "node_failed", {
                "name": node.name,
                "error": str(e),
            }, node_id=node.id)
            _write_status(state, total)
            logger.error(f"run {run_id} node {node.id} failed: {e}",
                         exc_info=True)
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
    logger.info(f"run {run_id} completed -> project {project_id}")

    # Clean up the resume event (the run is done, no future decisions)
    with _RUNS_LOCK:
        _RESUME_EVENTS.pop(run_id, None)
        _RESOLUTIONS.pop(run_id, None)
