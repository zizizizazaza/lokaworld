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
import threading
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..models.workflow import WorkflowDAG, WorkflowNode
from ..utils.logger import get_logger
from .workflow_nodes import NodeContext, dispatch_node

logger = get_logger("mirofish.workflow_executor")


# --------------------------------------------------------------- Run registry


@dataclass
class _RunState:
    run_id: str
    workflow_id: str
    status: str = "queued"          # queued | running | completed | failed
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
    }
    path = _run_status_path(state.run_id)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                    encoding="utf-8")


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
              backend_url: str = "http://127.0.0.1:5001",
              poll_interval: float = 3.0) -> str:
    """Kick off a workflow run in a background daemon thread. Returns
    the run_id immediately; the caller polls /run/<id>/status."""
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
        args=(run_id, dag, backend_url, poll_interval),
        daemon=True,
    )
    thread.start()
    return run_id


def _run_worker(run_id: str, dag: WorkflowDAG,
                backend_url: str, poll_interval: float) -> None:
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

    ctx = NodeContext(
        run_dir=tmp_dir,
        requirement=dag.question,
        backend_url=backend_url,
        agent_count=dag.agent_count,
        max_rounds=dag.max_rounds,
        progress=on_progress,
        poll_interval=poll_interval,
    )

    state.status = "running"
    _write_status(state, total)

    for node in ordered:
        try:
            logger.info(f"run {run_id} -> node {node.id} ({node.name})")
            on_progress(node.id, 0, f"Starting {node.name}")
            dispatch_node(ctx, node)
            state.nodes_done.append(node.id)
            state.current_node_pct = 100
            _write_status(state, total)
        except Exception as e:
            state.status = "failed"
            state.nodes_failed.append(node.id)
            state.error = f"node {node.id} failed: {e}"
            state.finished_at = time.time()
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
