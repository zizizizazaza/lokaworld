"""Run trace: append-only event log the observatory tails while a run happens.

LIVES IN utils, NOT services
----------------------------
It is imported by llm_client, which every part of the system depends on.
`app/services/__init__.py` eagerly imports a dozen modules, several of which
import llm_client — so importing trace from services would close a cycle.
This module deliberately depends on nothing but the standard library so it can
be imported from anywhere, including inside the simulation subprocess.

WHY A FILE AND NOT A QUEUE
--------------------------
The simulation runs in a SUBPROCESS (simulation_runner spawns it with Popen)
and hands results back by writing into the run directory — that is how
04e_actions.jsonl already works. Events follow the same road: the subprocess
appends, the web process tails. Adding a broker so one module can stream would
cost more to operate than the module is worth.

WHY TAIL-POLLING AND NOT SSE
----------------------------
backend/Dockerfile runs gunicorn with `--workers 1 --threads 8`. An SSE
connection holds a thread for as long as someone is watching, so three open
observatories would take three of the eight threads the whole app has. Events
in the simulation stage land every 2-9 seconds, so a one-second tail poll is
indistinguishable from a push and costs nothing while nobody is looking.

TWO FILES
---------
  06_trace.jsonl   one event per line, ~200B, safe to tail
  06_trace.blob    prompts and responses in full, addressed by (off, len)

Splitting them is what keeps the tail cheap: a prompt is often several KB, and
inlining it would mean re-reading megabytes to find the newest few events.

WRITES MUST NEVER BREAK A RUN
-----------------------------
Every public function here swallows its own errors. Observability that can
abort a simulation is worse than no observability, and this code runs inside
the hot path of every LLM call in the system.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

TRACE_NAME = "06_trace.jsonl"
BLOB_NAME = "06_trace.blob"

# Cap what one event may inline. Anything longer goes to the blob and is
# referenced; the tail stays small enough to poll every second.
_INLINE_MAX = 220

_lock = threading.Lock()
_seq = {"n": 0}


def _run_dir() -> Optional[Path]:
    """Where the current run writes its artefacts.

    Read from the environment rather than passed down: the LLM client is called
    from sixteen places across two processes, and threading a directory through
    all of them to serve one feature would be a worse trade than an env var the
    runner already has to set.
    """
    d = os.environ.get("LOKA_RUN_DIR")
    if not d:
        return None
    try:
        p = Path(d)
        return p if p.is_dir() else None
    except OSError:
        return None


def _next_id() -> str:
    with _lock:
        _seq["n"] += 1
        return f"e{_seq['n']:05d}"


def _blob_put(run: Path, text: str) -> Optional[Dict[str, int]]:
    """Append a long string to the blob, returning where it landed."""
    if not text:
        return None
    data = text.encode("utf-8")
    try:
        with open(run / BLOB_NAME, "ab") as fh:
            off = fh.tell()
            fh.write(data)
        return {"off": off, "len": len(data)}
    except OSError:
        return None


def _shrink(run: Path, value: Any) -> Any:
    """Move oversized strings out of the event and leave a reference behind."""
    if isinstance(value, str) and len(value) > _INLINE_MAX:
        ref = _blob_put(run, value)
        out = {"_": value[:_INLINE_MAX] + "…"}
        if ref:
            out["ref"] = ref
        return out
    if isinstance(value, dict):
        return {k: _shrink(run, v) for k, v in value.items()}
    if isinstance(value, list):
        return [_shrink(run, v) for v in value[:40]]
    return value


def emit(kind: str, name: str, *, parent: Optional[str] = None,
         agent: Optional[Any] = None, rnd: Optional[int] = None,
         ms: Optional[float] = None, ok: bool = True,
         data: Optional[Dict[str, Any]] = None) -> Optional[str]:
    """Append one event. Returns its id, or None if tracing is off.

    Never raises. A run that dies because its telemetry failed is a far worse
    outcome than a run with a gap in its telemetry.
    """
    run = _run_dir()
    if run is None:
        return None
    try:
        ev: Dict[str, Any] = {
            "id": _next_id(), "t": round(time.time(), 3), "k": kind, "n": name, "ok": ok,
        }
        if parent:
            ev["p"] = parent
        if agent is not None:
            ev["ag"] = agent
        if rnd is not None:
            ev["r"] = rnd
        if ms is not None:
            ev["ms"] = int(ms)
        if data:
            ev["d"] = _shrink(run, data)
        line = json.dumps(ev, ensure_ascii=False, separators=(",", ":")) + "\n"
        # Append in one write. O_APPEND makes a single write atomic for the
        # sizes here, so a reader tailing the file never sees a half line even
        # while the subprocess and the parent both write.
        with open(run / TRACE_NAME, "a", encoding="utf-8") as fh:
            fh.write(line)
        return ev["id"]
    except Exception:                                   # noqa: BLE001
        return None


class span:
    """Context manager that times a block and emits one event when it closes.

    Usage:
        with trace.span("node", "Build Economic Ontology", data={...}) as s:
            ...
            s.data["entities"] = 116
    """

    def __init__(self, kind: str, name: str, **kw: Any) -> None:
        self.kind = kind
        self.name = name
        self.kw = kw
        self.data: Dict[str, Any] = dict(kw.pop("data", None) or {})
        self.t0 = 0.0
        self.id: Optional[str] = None

    def __enter__(self) -> "span":
        self.t0 = time.time()
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.id = emit(
            self.kind, self.name,
            ms=(time.time() - self.t0) * 1000.0,
            ok=exc_type is None,
            data=self.data,
            **self.kw,
        )
        return False        # never swallow the caller's exception


def read_after(run_dir: Path, offset: int = 0, limit_bytes: int = 512_000):
    """Tail the trace from a byte offset. Returns (events, next_offset, eof).

    Byte offsets rather than line counts: the reader can seek straight to where
    it left off without parsing everything before it, which is what makes a
    one-second poll cheap on a file that grows for half an hour.
    """
    path = Path(run_dir) / TRACE_NAME
    events, nxt = [], int(offset or 0)
    try:
        size = path.stat().st_size
    except OSError:
        return events, nxt, True
    if nxt >= size:
        return events, nxt, False
    try:
        with open(path, "rb") as fh:
            fh.seek(nxt)
            chunk = fh.read(limit_bytes)
    except OSError:
        return events, nxt, False
    # A partial trailing line means the writer is mid-append. Stop before it and
    # pick it up next poll rather than dropping or half-parsing it.
    cut = chunk.rfind(b"\n")
    if cut < 0:
        return events, nxt, False
    for raw in chunk[:cut].split(b"\n"):
        if not raw.strip():
            continue
        try:
            events.append(json.loads(raw.decode("utf-8", "replace")))
        except ValueError:
            continue
    return events, nxt + cut + 1, False


def read_blob(run_dir: Path, off: int, length: int) -> str:
    """Fetch one inlined-out string. Bounded by the caller's own length."""
    try:
        with open(Path(run_dir) / BLOB_NAME, "rb") as fh:
            fh.seek(int(off))
            return fh.read(min(int(length), 2_000_000)).decode("utf-8", "replace")
    except OSError:
        return ""
