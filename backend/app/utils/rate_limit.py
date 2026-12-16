"""Lightweight in-process sliding-window rate limiter.

Designed for single-worker gunicorn (`--workers 1 --threads 8`): uses a
thread-safe deque table with automatic stale-bucket pruning so memory stays
bounded without requiring Redis or extra third-party dependencies.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from functools import wraps
from typing import Deque, Dict, Optional, Tuple

from flask import g, jsonify, request

_LOCK = threading.Lock()
_BUCKETS: Dict[str, Deque[float]] = {}
_LAST_PRUNE = 0.0
_PRUNE_INTERVAL_SEC = 300.0


def client_ip() -> str:
    """Resolve the caller's IP address for rate-limit bucketing."""
    # Prefer X-Forwarded-For left-most client IP when behind Vercel/Nginx,
    # falling back to remote_addr. Authenticated endpoints also bucket by
    # g.user_id, so spoofing X-Forwarded-For cannot bypass per-user limits.
    xff = (request.headers.get("X-Forwarded-For") or "").strip()
    if xff:
        first = xff.split(",")[0].strip()
        if first:
            return first[:64]
    return (request.remote_addr or "unknown")[:64]


def _prune_locked(now: float) -> None:
    global _LAST_PRUNE
    if now - _LAST_PRUNE < _PRUNE_INTERVAL_SEC:
        return
    _LAST_PRUNE = now
    # Drop buckets whose most recent event is older than 1 hour.
    cutoff = now - 3600.0
    stale = [k for k, dq in _BUCKETS.items() if not dq or dq[-1] < cutoff]
    for k in stale:
        _BUCKETS.pop(k, None)


def check_rate_limit(
    bucket: str,
    *,
    limit: int,
    window_sec: int,
    consume: bool = True,
) -> Tuple[bool, int]:
    """Check (and optionally record) a hit in `bucket`.

    Returns `(allowed, retry_after_seconds)`.
    """
    now = time.monotonic()
    cutoff = now - float(window_sec)
    with _LOCK:
        _prune_locked(now)
        dq = _BUCKETS.get(bucket)
        if dq is None:
            dq = deque()
            _BUCKETS[bucket] = dq
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= limit:
            retry_after = max(1, int(window_sec - (now - dq[0])) + 1)
            return False, retry_after
        if consume:
            dq.append(now)
        return True, 0


def record_hit(bucket: str, *, window_sec: int) -> None:
    """Record a single event in `bucket` without blocking (used for failure
    counters such as invalid invite codes or invalid admin tokens)."""
    now = time.monotonic()
    cutoff = now - float(window_sec)
    with _LOCK:
        _prune_locked(now)
        dq = _BUCKETS.get(bucket)
        if dq is None:
            dq = deque()
            _BUCKETS[bucket] = dq
        while dq and dq[0] <= cutoff:
            dq.popleft()
        dq.append(now)


def rate_limit_response(
    retry_after: int,
    message: str = "Too many requests. Please try again later.",
):
    """Build a standard 429 JSON response with Retry-After header."""
    resp = jsonify({
        "success": False,
        "code": "rate_limited",
        "error": message,
        "retry_after": retry_after,
    })
    resp.status_code = 429
    resp.headers["Retry-After"] = str(retry_after)
    return resp


def enforce_rate_limit(
    scope: str,
    *,
    limit: int,
    window_sec: int,
    by: str = "user_or_ip",
    message: Optional[str] = None,
):
    """Inline guard: returns None if allowed, else a 429 Flask response.

    `by`:
      - "ip"          : bucket by client IP
      - "user"        : bucket by g.user_id (falls back to IP)
      - "user_or_ip"  : bucket by g.user_id when set, else client IP
      - "user_and_ip" : enforce BOTH per-user and per-IP buckets
    """
    if request.method == "OPTIONS":
        return None
    uid = getattr(g, "user_id", None)
    ip = client_ip()
    keys = []
    if by == "ip":
        keys.append(f"{scope}:ip:{ip}")
    elif by == "user_and_ip":
        if uid:
            keys.append(f"{scope}:u:{uid}")
        keys.append(f"{scope}:ip:{ip}")
    else:
        keys.append(f"{scope}:u:{uid}" if uid else f"{scope}:ip:{ip}")

    for k in keys:
        ok, retry = check_rate_limit(k, limit=limit, window_sec=window_sec)
        if not ok:
            return rate_limit_response(
                retry,
                message or "Too many requests. Please slow down and try again.",
            )
    return None


def rate_limited(
    scope: str,
    *,
    limit: int,
    window_sec: int,
    by: str = "user_or_ip",
    message: Optional[str] = None,
):
    """Decorator wrapper around `enforce_rate_limit`."""

    def decorator(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            guard = enforce_rate_limit(
                scope,
                limit=limit,
                window_sec=window_sec,
                by=by,
                message=message,
            )
            if guard is not None:
                return guard
            return fn(*args, **kwargs)

        return wrapped

    return decorator


def reset_rate_limits() -> None:
    """Clear all in-memory buckets (for unit tests)."""
    with _LOCK:
        _BUCKETS.clear()
