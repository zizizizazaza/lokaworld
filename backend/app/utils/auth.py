"""
Privy JWT verification + Flask auth middleware.

Privy issues short-lived access tokens signed with ES256. The public key
lives at https://auth.privy.io/api/v1/apps/<APP_ID>/jwks.json. We fetch
it once on first verification, cache in-process, and verify each request.

Token payload (the bits we care about):
    {
      "sub": "did:privy:cm...",       // user DID — our user_id
      "iss": "privy.io",
      "aud": "<your_app_id>",
      "iat": ...,
      "exp": ...,
      "linked_accounts": [...]        // optional, includes email
    }

Frontend sends `Authorization: Bearer <token>` on every authenticated
request. Endpoints decorated with `@login_required` enforce this; the
verified user is attached to `flask.g.user_id`.

Dev escape hatch: if `ALLOW_ANON=1` and there's no auth header, requests
get a stable anonymous user_id `anon:<remote_addr>`. Production should
NEVER set ALLOW_ANON.
"""

from __future__ import annotations

import hmac
import os
import secrets
import time
from functools import wraps
from typing import Any, Dict, Optional

import jwt
import requests
from flask import g, jsonify, request

from .logger import get_logger

logger = get_logger("mirofish.auth")


PRIVY_APP_ID = os.environ.get("PRIVY_APP_ID", "").strip()
PRIVY_JWKS_URL = (
    os.environ.get("PRIVY_VERIFICATION_KEY_URL", "").strip()
    or (f"https://auth.privy.io/api/v1/apps/{PRIVY_APP_ID}/jwks.json"
        if PRIVY_APP_ID else "")
)
ALLOW_ANON = os.environ.get("ALLOW_ANON", "0") == "1"


# In-process JWKS cache. Privy keys rotate rarely; we refresh every 6h
# and on key-not-found-by-kid as a fallback.
_jwks_cache: Dict[str, Any] = {"keys_by_kid": {}, "fetched_at": 0.0}
_JWKS_TTL_SEC = 6 * 3600


def _fetch_jwks(force: bool = False) -> Dict[str, Any]:
    """Fetch + cache Privy's JWKS. Returns dict keyed by `kid`."""
    if not PRIVY_JWKS_URL:
        raise RuntimeError("PRIVY_APP_ID not configured")

    now = time.time()
    if (not force
            and _jwks_cache["keys_by_kid"]
            and now - _jwks_cache["fetched_at"] < _JWKS_TTL_SEC):
        return _jwks_cache["keys_by_kid"]

    logger.info(f"fetching JWKS from {PRIVY_JWKS_URL}")
    resp = requests.get(PRIVY_JWKS_URL, timeout=8)
    resp.raise_for_status()
    payload = resp.json()
    keys_by_kid: Dict[str, Any] = {}
    for k in payload.get("keys", []):
        kid = k.get("kid")
        if kid:
            # PyJWT can convert a JWK dict to a key object via algorithms.
            # We do that lazily on first verify call.
            keys_by_kid[kid] = k
    _jwks_cache["keys_by_kid"] = keys_by_kid
    _jwks_cache["fetched_at"] = now
    return keys_by_kid


def _key_for_kid(kid: str):
    """Return a PyJWT-compatible key for a given JWKS kid. Refresh JWKS
    once if kid is unknown (covers post-rotation case)."""
    keys = _fetch_jwks()
    if kid not in keys:
        keys = _fetch_jwks(force=True)
    jwk = keys.get(kid)
    if jwk is None:
        raise ValueError(f"unknown JWKS kid {kid}")
    # Convert JWK dict → cryptography public key
    from jwt.algorithms import ECAlgorithm, RSAAlgorithm
    kty = jwk.get("kty")
    if kty == "EC":
        return ECAlgorithm.from_jwk(jwk)
    if kty == "RSA":
        return RSAAlgorithm.from_jwk(jwk)
    raise ValueError(f"unsupported kty: {kty}")


def verify_privy_token(token: str) -> Dict[str, Any]:
    """Verify a Privy access token. Returns the decoded claims dict.
    Raises jwt.exceptions on bad/expired tokens."""
    if not token:
        raise ValueError("empty token")
    if not PRIVY_APP_ID:
        raise RuntimeError("PRIVY_APP_ID not configured on backend")

    # Pull `kid` from the unverified header to pick the right JWKS key
    header = jwt.get_unverified_header(token)
    kid = header.get("kid")
    if not kid:
        raise ValueError("token missing kid header")
    key = _key_for_kid(kid)

    # Privy uses ES256; pass it explicitly so PyJWT doesn't fall back to
    # alg from the token (header-confusion attack vector).
    claims = jwt.decode(
        token,
        key=key,
        algorithms=["ES256"],
        audience=PRIVY_APP_ID,
        issuer="privy.io",
    )
    return claims


def _extract_email_from_claims(claims: Dict[str, Any]) -> Optional[str]:
    """Pull the user's primary email out of the linked_accounts array if
    present. Privy embeds linked accounts as a JSON-encoded string in
    some token shapes — handle both."""
    la = claims.get("linked_accounts")
    if isinstance(la, str):
        try:
            import json
            la = json.loads(la)
        except Exception:
            la = []
    if not isinstance(la, list):
        return None
    for acc in la:
        if not isinstance(acc, dict):
            continue
        if acc.get("type") == "email" and acc.get("address"):
            return acc["address"]
    return None


def _ensure_user(user_id: str, email: Optional[str]) -> None:
    """Upsert the user row. Called on every authenticated request so a
    new Privy user gets a row created on first hit. Cheap (single
    SELECT + maybe INSERT)."""
    from datetime import datetime
    from ..db import session_scope
    from ..models_db import User
    with session_scope() as s:
        u = s.get(User, user_id)
        if u is None:
            u = User(id=user_id, email=email, last_login_at=datetime.utcnow())
            s.add(u)
        else:
            # Refresh email if it changed (user re-linked it) and bump
            # last_login_at so the dashboard can show "active 5m ago".
            if email and email != u.email:
                u.email = email
            u.last_login_at = datetime.utcnow()


def _verify_or_401():
    """Run the Privy verification flow once and either populate g.user_*
    (returning None) or return a 401 Response. Extracted so endpoints
    that need conditional auth (e.g. `?share=<token>` bypass) can call
    it inline instead of being decorated.

    Returns:
      None      — request is authenticated, g.user_id is set
      Response  — request is rejected, caller should `return` it
    """
    auth_header = request.headers.get("Authorization", "")
    token = ""
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()

    if not token:
        if ALLOW_ANON:
            g.user_id = f"anon:{request.remote_addr or 'local'}"
            g.user_email = None
            _ensure_user(g.user_id, None)
            return None
        return jsonify({
            "success": False,
            "error": "authentication required",
            "code": "auth_missing",
        }), 401

    try:
        claims = verify_privy_token(token)
    except jwt.ExpiredSignatureError:
        return jsonify({
            "success": False, "error": "token expired",
            "code": "auth_expired",
        }), 401
    except Exception as e:
        logger.warning(f"token verification failed: {e}")
        return jsonify({
            "success": False, "error": "invalid token",
            "code": "auth_invalid",
        }), 401

    user_id = claims.get("sub")
    if not user_id:
        return jsonify({"success": False, "error": "token missing sub"}), 401

    email = _extract_email_from_claims(claims)
    g.user_id = user_id
    g.user_email = email
    try:
        _ensure_user(user_id, email)
    except Exception as e:
        logger.error(f"_ensure_user failed: {e}", exc_info=True)
    return None


def login_required(fn):
    """Decorator: 401 if no valid Privy token. On success, sets
    `g.user_id` (str) and `g.user_email` (str|None) for the handler."""

    @wraps(fn)
    def wrapped(*args, **kwargs):
        guard = _verify_or_401()
        if guard is not None:
            return guard
        return fn(*args, **kwargs)

    return wrapped


def get_current_user_id() -> Optional[str]:
    """Return the verified user_id for the current request, or None."""
    return getattr(g, "user_id", None)


# ──────────────────────────────────────────────────────────────────────
# Admin gate — token-based access to the read-only analytics console.
#
# A single shared secret `ADMIN_TOKEN` (set in .env) guards every
# /api/admin/* endpoint. The frontend collects it from a gate prompt on
# the #admin route and sends it as the `X-Admin-Token` header on each
# admin request. Access is independent of Privy login — the token alone
# authorizes.
#
# Fail closed: if ADMIN_TOKEN is not configured on the server, admin
# access is DENIED (no dev-open fallback — this is a privileged surface).
# ──────────────────────────────────────────────────────────────────────


def admin_token_configured() -> bool:
    """True when ADMIN_TOKEN is set on the server."""
    return bool((os.environ.get("ADMIN_TOKEN") or "").strip())


def check_admin_token(provided: Optional[str]) -> bool:
    """Constant-time compare the provided token against ADMIN_TOKEN.
    Returns False when the server has no token configured (fail closed)."""
    expected = (os.environ.get("ADMIN_TOKEN") or "").strip()
    provided = (provided or "").strip()
    if not expected or not provided:
        return False
    return hmac.compare_digest(provided, expected)


def admin_required(fn):
    """Decorator: 403 unless the request carries a valid X-Admin-Token.
    Independent of Privy login — the token alone authorizes admin access.
    Rate-limits repeated failed token attempts per IP (10 failures / 15 min)
    to prevent online brute-forcing of ADMIN_TOKEN."""

    @wraps(fn)
    def wrapped(*args, **kwargs):
        from .rate_limit import (
            check_rate_limit,
            client_ip,
            rate_limit_response,
            record_hit,
        )
        fail_bucket = f"admin_auth_fail:ip:{client_ip()}"
        ok, retry = check_rate_limit(
            fail_bucket, limit=10, window_sec=900, consume=False
        )
        if not ok:
            return rate_limit_response(
                retry, "Too many failed admin authentication attempts."
            )

        if not check_admin_token(request.headers.get("X-Admin-Token", "")):
            record_hit(fail_bucket, window_sec=900)
            code = "admin_token_required" if admin_token_configured() else "admin_not_configured"
            return jsonify({
                "success": False,
                "error": "admin access denied",
                "code": code,
            }), 403
        return fn(*args, **kwargs)

    return wrapped


# ──────────────────────────────────────────────────────────────────────
# Internal service-to-service secret + shared authorization helpers.
#
# Backend orchestration (pipeline_runner.py, workflow_nodes.py) self-calls
# the lower-level MiroFish endpoints (/api/graph/*, /api/simulation/*,
# /api/report/*) over localhost. We MUST NOT trust remote_addr alone
# (reverse proxies on the same host also present 127.0.0.1), so internal
# calls carry a process-scoped cryptographic `X-Internal-Secret` header.
# Multi-worker deployments can share a fixed value via INTERNAL_API_SECRET.
# ──────────────────────────────────────────────────────────────────────

_PROCESS_INTERNAL_SECRET = secrets.token_urlsafe(32)


def get_internal_secret() -> str:
    """Return the active internal API secret (env override or process-random)."""
    return (os.environ.get("INTERNAL_API_SECRET") or "").strip() or _PROCESS_INTERNAL_SECRET


def internal_auth_headers() -> Dict[str, str]:
    """Headers to attach to internal backend self-HTTP calls."""
    return {"X-Internal-Secret": get_internal_secret()}


def is_internal_request() -> bool:
    """True when the request carries the matching X-Internal-Secret header."""
    provided = (request.headers.get("X-Internal-Secret") or "").strip()
    if not provided:
        return False
    return hmac.compare_digest(provided, get_internal_secret())


def is_admin_request() -> bool:
    """True when the request carries a valid X-Admin-Token header."""
    return check_admin_token(request.headers.get("X-Admin-Token", ""))


def internal_or_admin_guard():
    """Return None if the request is an internal self-call or carries a valid
    admin token; otherwise return a 403 Flask response tuple."""
    if request.method == "OPTIONS":
        return None
    if is_internal_request() or is_admin_request():
        return None
    return jsonify({
        "success": False,
        "error": "forbidden",
        "code": "internal_only",
    }), 403


def internal_or_admin_required(fn):
    """Decorator: 403 unless the request is internal or carries X-Admin-Token."""

    @wraps(fn)
    def wrapped(*args, **kwargs):
        guard = internal_or_admin_guard()
        if guard is not None:
            return guard
        return fn(*args, **kwargs)

    return wrapped


def resolve_share_token_project_id() -> Optional[str]:
    """If the request carries a valid share token (via `?share=<token>` or
    `X-Share-Token` header) matching a completed project, stash
    `g.share_project_id` and return that project's id. Otherwise None."""
    raw = (
        request.args.get("share")
        or request.headers.get("X-Share-Token")
        or ""
    ).strip()
    if not raw or len(raw) < 12 or len(raw) > 80:
        return None
    try:
        from ..db import session_scope
        from ..models_db import Project
        with session_scope() as s:
            p = (
                s.query(Project)
                .filter(Project.share_token == raw)
                .first()
            )
            if p is None or p.status != "completed":
                return None
            g.share_project_id = p.id
            return p.id
    except Exception as e:
        logger.warning(f"share-token resolve failed: {e}")
        return None


def check_project_ownership_or_403(project_id: str):
    """Verify the currently-authenticated user (`g.user_id`) owns `project_id`.

    Returns None if allowed (owner matches, admin/internal caller, or legacy
    project with owner_id NULL / no DB row), else a 403 response tuple.
    """
    if is_internal_request() or is_admin_request():
        return None
    try:
        from ..db import session_scope
        from ..models_db import Project
        with session_scope() as s:
            p = s.get(Project, project_id)
            if p is None:
                p = s.get(Project, f"run_{project_id}")
            if p is None or p.owner_id is None:
                return None
            user_id = getattr(g, "user_id", None)
            if p.owner_id != user_id:
                return jsonify({
                    "success": False,
                    "error": "you don't own this project",
                    "code": "forbidden",
                }), 403
    except Exception as e:
        logger.warning(f"project ownership check failed for {project_id}: {e}")
        return jsonify({
            "success": False,
            "error": "authorization check unavailable",
            "code": "auth_check_failed",
        }), 503
    return None


def verify_project_access(
    project_id: str,
    *,
    allow_share: bool = False,
    require_owner: bool = True,
):
    """Unified authorization check for project-scoped endpoints.

    - Internal self-calls & valid admin tokens: always allowed.
    - If `allow_share` is True and a valid share token is supplied: must match
      `project_id` (else 403).
    - Otherwise: requires a valid Privy login (`_verify_or_401`), plus
      ownership check when `require_owner` is True.

    Returns None if authorized, else a Flask (response, status) tuple.
    """
    if request.method == "OPTIONS":
        return None
    if is_internal_request() or is_admin_request():
        return None

    if allow_share:
        share_pid = resolve_share_token_project_id()
        if share_pid:
            if share_pid != project_id:
                return jsonify({
                    "success": False,
                    "error": "share token does not match this project",
                    "code": "share_mismatch",
                }), 403
            return None

    guard = _verify_or_401()
    if guard is not None:
        return guard
    if require_owner:
        return check_project_ownership_or_403(project_id)
    return None


def require_invite_or_403():
    """Enforce per-user invite approval (when the invite gate is enabled).

    Internal self-calls and admin requests bypass the gate. Otherwise, the
    authenticated user (`g.user_id`) MUST have already redeemed an invite
    code (`users.meta.invite_redeemed == True`).

    Returns None when approved (or gate disabled), else a 403 response tuple
    with `code: "invite_required"` so the frontend opens the invite modal.
    """
    if request.method == "OPTIONS":
        return None
    if is_internal_request() or is_admin_request():
        return None
    from ..api.auth import invite_gate_enabled, user_is_approved
    if not invite_gate_enabled():
        return None
    user_id = getattr(g, "user_id", None)
    if user_is_approved(user_id):
        return None
    logger.info(
        f"invite gate: rejected {str(user_id or 'unknown')[:24]}… "
        f"on {request.method} {request.path} (no redeemed invite)"
    )
    return jsonify({
        "success": False,
        "code": "invite_required",
        "error": "A valid invite code is required to use LokaWorld.",
    }), 403


def invite_required(fn):
    """Decorator: require both a valid login AND a redeemed invite code.
    Internal/admin callers bypass both checks."""

    @wraps(fn)
    def wrapped(*args, **kwargs):
        if request.method == "OPTIONS":
            return fn(*args, **kwargs)
        if not (is_internal_request() or is_admin_request()):
            guard = _verify_or_401()
            if guard is not None:
                return guard
            inv_guard = require_invite_or_403()
            if inv_guard is not None:
                return inv_guard
        return fn(*args, **kwargs)

    return wrapped


def check_daily_run_quota_or_429(user_id: Optional[str]):
    """Optional per-user 24h run quota controlled by `DAILY_RUN_LIMIT` env.

    Default is 0 (disabled) so existing deployments aren't surprised; set
    `DAILY_RUN_LIMIT=10` in `.env` to cap each user to 10 runs per 24h.
    """
    if is_internal_request() or is_admin_request():
        return None
    raw = (os.environ.get("DAILY_RUN_LIMIT") or "").strip()
    try:
        cap = int(raw) if raw else 0
    except ValueError:
        cap = 0
    if cap <= 0 or not user_id:
        return None
    try:
        from datetime import datetime, timedelta
        from sqlalchemy import func, select
        from ..db import session_scope
        from ..models_db import Project

        since = datetime.utcnow() - timedelta(hours=24)
        with session_scope() as s:
            count = s.execute(
                select(func.count())
                .select_from(Project)
                .where(
                    Project.owner_id == user_id,
                    Project.created_at >= since,
                )
            ).scalar_one() or 0
        if count >= cap:
            return jsonify({
                "success": False,
                "code": "daily_quota_exceeded",
                "error": f"Daily run limit reached ({cap} runs per 24 hours). Please try again later.",
            }), 429
    except Exception as e:
        logger.warning(f"daily run quota check skipped: {e}")
    return None
