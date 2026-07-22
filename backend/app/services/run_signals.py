"""
Cross-worker run signal bus — cancel flags, decision resolutions, heartbeats.

WHY: each workflow run executes on a thread inside ONE worker process, but
control requests (POST /run/<id>/cancel, POST /run/<id>/decision) can land on
ANY worker once the deployment scales past a single gunicorn worker. The
in-memory registries in workflow_executor can't carry those signals across
process boundaries; this module can.

Backends (picked automatically):
  * FileSignals (default) — tiny JSON files under uploads/_signals/. The
    uploads dir is already the shared state store, so this gives correct
    multi-worker behaviour on a single host with zero new dependencies.
  * RedisSignals — used when REDIS_URL is set and the redis package imports.
    Needed for multi-host deployments; keys are TTL'd so nothing leaks.

The executor's blocking decision-wait polls this bus about once a second in
addition to its local threading.Event, so a signal published by another
worker is honoured within ~1s. Heartbeats let startup reconciliation tell
"run owned by another live worker" apart from "orphan of a dead process".
"""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Optional

try:
    from ..utils.logger import get_logger
except ImportError:  # standalone (tests)
    import logging

    def get_logger(name):
        return logging.getLogger(name)

logger = get_logger("mirofish.run_signals")

_TTL_SEC = 24 * 3600          # redis key lifetime — runs never last this long
_SAFE = re.compile(r"[^A-Za-z0-9_-]+")


def _slug(s: str) -> str:
    return _SAFE.sub("_", str(s))[:80]


class FileSignals:
    """Signal bus on the shared uploads volume. Correct for any number of
    workers on one host; each op is one small-file read/write."""

    def __init__(self, root: Optional[Path] = None) -> None:
        if root is None:
            root = (Path(__file__).resolve().parents[2] / "uploads" / "_signals")
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _p(self, run_id: str, kind: str) -> Path:
        return self.root / f"{_slug(run_id)}.{kind}.json"

    # cancel ---------------------------------------------------------------
    def request_cancel(self, run_id: str, by: str = "") -> None:
        self._p(run_id, "cancel").write_text(
            json.dumps({"by": by, "ts": time.time()}), encoding="utf-8")

    def cancel_requested(self, run_id: str) -> bool:
        return self._p(run_id, "cancel").exists()

    # decision resolutions ---------------------------------------------------
    def set_resolution(self, run_id: str, node_id: str, choice: str) -> None:
        self._p(run_id, f"res.{_slug(node_id)}").write_text(
            json.dumps({"choice": choice, "ts": time.time()}), encoding="utf-8")

    def pop_resolution(self, run_id: str, node_id: str) -> Optional[str]:
        p = self._p(run_id, f"res.{_slug(node_id)}")
        try:
            choice = json.loads(p.read_text(encoding="utf-8")).get("choice")
        except (OSError, ValueError):
            return None
        try:
            p.unlink()
        except OSError:
            pass
        return choice

    # heartbeat ----------------------------------------------------------------
    def heartbeat(self, run_id: str) -> None:
        try:
            self._p(run_id, "hb").write_text(str(time.time()), encoding="utf-8")
        except OSError as e:
            logger.warning(f"heartbeat write failed for {run_id}: {e}")

    def last_heartbeat(self, run_id: str) -> Optional[float]:
        p = self._p(run_id, "hb")
        try:
            return float(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    # lifecycle ------------------------------------------------------------------
    def clear(self, run_id: str) -> None:
        for p in self.root.glob(f"{_slug(run_id)}.*.json"):
            try:
                p.unlink()
            except OSError:
                pass

    def clear_all_heartbeats(self) -> int:
        """Delete every heartbeat file. Called ONCE at single-worker startup:
        the process just (re)started, so every persisted heartbeat is a ghost
        of a dead process — clearing them lets reconcile heal orphaned runs
        immediately instead of skipping them for the 120s the stale-but-recent
        heartbeat still looks 'live'. Returns the count removed."""
        n = 0
        for p in self.root.glob("*.hb.json"):
            try:
                p.unlink()
                n += 1
            except OSError:
                pass
        return n


class RedisSignals:
    """Signal bus on redis — for multi-host deployments. Same interface."""

    def __init__(self, url: str) -> None:
        import redis  # deferred so the package is only required when used
        self.r = redis.Redis.from_url(url, decode_responses=True,
                                      socket_timeout=3, socket_connect_timeout=3)

    def _k(self, run_id: str, kind: str) -> str:
        return f"loka:run:{_slug(run_id)}:{kind}"

    def request_cancel(self, run_id: str, by: str = "") -> None:
        self.r.set(self._k(run_id, "cancel"), by or "1", ex=_TTL_SEC)

    def cancel_requested(self, run_id: str) -> bool:
        return bool(self.r.exists(self._k(run_id, "cancel")))

    def set_resolution(self, run_id: str, node_id: str, choice: str) -> None:
        self.r.set(self._k(run_id, f"res:{_slug(node_id)}"), choice, ex=_TTL_SEC)

    def pop_resolution(self, run_id: str, node_id: str) -> Optional[str]:
        key = self._k(run_id, f"res:{_slug(node_id)}")
        pipe = self.r.pipeline()
        pipe.get(key)
        pipe.delete(key)
        val, _ = pipe.execute()
        return val

    def heartbeat(self, run_id: str) -> None:
        self.r.set(self._k(run_id, "hb"), str(time.time()), ex=_TTL_SEC)

    def last_heartbeat(self, run_id: str) -> Optional[float]:
        v = self.r.get(self._k(run_id, "hb"))
        try:
            return float(v) if v is not None else None
        except (TypeError, ValueError):
            return None

    def clear(self, run_id: str) -> None:
        keys = self.r.keys(self._k(run_id, "*"))
        if keys:
            self.r.delete(*keys)

    def clear_all_heartbeats(self) -> int:
        """Delete every run's heartbeat key. See FileSignals.clear_all_heartbeats.
        (Multi-host note: only safe to call at a coordinated full restart; this
        deployment is single-worker so startup == 'no live worker owns anything'.)"""
        keys = self.r.keys("loka:run:*:hb")
        if keys:
            return int(self.r.delete(*keys))
        return 0


_instance = None


def signals():
    """Singleton bus. REDIS_URL → redis backend; otherwise shared-file backend.
    Falls back to files (with a log line) if redis is configured but unusable,
    so a bad REDIS_URL degrades to single-host behaviour instead of crashing."""
    global _instance
    if _instance is None:
        url = (os.environ.get("REDIS_URL") or "").strip()
        if url:
            try:
                inst = RedisSignals(url)
                inst.r.ping()
                _instance = inst
                logger.info("run signal bus: redis")
            except Exception as e:  # noqa: BLE001
                logger.warning(f"REDIS_URL set but unusable ({e}); "
                               "falling back to file signal bus")
                _instance = FileSignals()
        else:
            _instance = FileSignals()
    return _instance


def reset_for_tests(instance=None) -> None:
    """Swap/clear the singleton (tests only)."""
    global _instance
    _instance = instance
