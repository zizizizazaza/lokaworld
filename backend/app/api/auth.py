"""
Auth endpoints — minimal because Privy does the heavy lifting on the
frontend. Backend just verifies tokens (via the @login_required decorator
on protected endpoints) and exposes a "who am I" endpoint for the
frontend to bootstrap.
"""

from __future__ import annotations

import os
import re
from datetime import datetime

from flask import Blueprint, g, jsonify, request

from ..db import session_scope
from ..models_db import User
from ..utils.auth import login_required
from ..utils.logger import get_logger

logger = get_logger("mirofish.auth_api")

auth_bp = Blueprint("auth", __name__)

# Conservative email shape check — defense in depth, the frontend already
# normalises via Privy. Not a full RFC validator, just rejects obvious
# junk so we don't store "<script>" or empty strings as emails.
_EMAIL_RE = re.compile(r"^[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+$")


@auth_bp.route("/me", methods=["GET"])
@login_required
def auth_me():
    """Return the current user's profile. Frontend calls this once after
    login to confirm the token is valid + show the user's email in the
    nav bar.

    Response:
        { success: true, data: { id, email, created_at, last_login_at } }
    """
    with session_scope() as s:
        u = s.get(User, g.user_id)
        if u is None:
            # Shouldn't happen — login_required upserts the row — but
            # synthesize a minimal response so the frontend can proceed.
            return jsonify({
                "success": True,
                "data": {
                    "id": g.user_id,
                    "email": getattr(g, "user_email", None),
                    "created_at": None,
                    "last_login_at": None,
                },
            })
        return jsonify({
            "success": True,
            "data": {
                "id": u.id,
                "email": u.email,
                "created_at": u.created_at.isoformat() if u.created_at else None,
                "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
            },
        })


@auth_bp.route("/sync_profile", methods=["POST"])
@login_required
def auth_sync_profile():
    """Save login profile on the backend User row (email, OAuth handle).

    Google → email column; Twitter → meta.handle + meta.display_name.
    Also keeps /sync_email working for older clients.
    """
    body = request.get_json(silent=True) or {}
    email = (body.get("email") or "").strip().lower()
    display_name = (body.get("display_name") or "").strip()
    login_method = (body.get("login_method") or "").strip().lower()
    handle = (body.get("handle") or "").strip().lstrip("@")

    if email and (not _EMAIL_RE.match(email) or len(email) > 320):
        email = ""

    if not email and not handle and not display_name:
        return jsonify({
            "success": False,
            "error": "nothing to sync",
        }), 400

    try:
        with session_scope() as s:
            u = s.get(User, g.user_id)
            if u is None:
                u = User(id=g.user_id, email=email or None,
                         last_login_at=datetime.utcnow())
                s.add(u)
            elif email:
                u.email = email

            meta = dict(u.meta or {})
            if display_name:
                meta["display_name"] = display_name[:200]
            if login_method:
                meta["login_method"] = login_method[:32]
            if handle:
                meta["handle"] = handle[:64]
            u.meta = meta or None

        logger.info(
            f"synced profile for {g.user_id[:24]}… "
            f"method={login_method or '?'} email={'yes' if email else 'no'} "
            f"handle={'yes' if handle else 'no'}"
        )
        return jsonify({
            "success": True,
            "data": {
                "email": email or None,
                "display_name": display_name or None,
                "login_method": login_method or None,
                "handle": handle or None,
            },
        })
    except Exception as e:
        logger.error(f"sync_profile failed: {e}", exc_info=True)
        return jsonify({"success": False, "error": str(e)}), 500


@auth_bp.route("/sync_email", methods=["POST"])
@login_required
def auth_sync_email():
    """Save the user's email on the backend User row.

    Why this endpoint exists: Privy's access-token JWT does NOT carry
    the user's email — that lives only in the identity_token or has to
    be fetched from Privy's user API with the app secret. Both options
    are heavier than necessary. Since the frontend already has the
    email (the user typed it to receive the OTP), it can hand it to us
    cheaply right after login. This unblocks completion emails for
    every user without us having to call Privy ourselves.

    Body: { "email": "user@example.com" }
    """
    body = request.get_json(silent=True) or {}
    email = (body.get("email") or "").strip().lower()
    if not email or not _EMAIL_RE.match(email) or len(email) > 320:
        return jsonify({
            "success": False,
            "error": "invalid email",
        }), 400
    try:
        with session_scope() as s:
            u = s.get(User, g.user_id)
            if u is None:
                # login_required already upserts the row, but be defensive
                u = User(id=g.user_id, email=email,
                         last_login_at=datetime.utcnow())
                s.add(u)
            else:
                u.email = email
        logger.info(f"synced email for {g.user_id[:24]}…")
        return jsonify({"success": True, "data": {"email": email}})
    except Exception as e:
        logger.error(f"sync_email failed: {e}", exc_info=True)
        return jsonify({"success": False, "error": str(e)}), 500


# ──────────────────────────────────────────────────────────────────────
# Invite-code gate — one-time redemption, approval bound to the USER.
#
# A code is consumed on first redemption (invite_codes.redeemed_by flips
# NULL → the user's Privy DID) and the user is marked approved in
# users.meta.invite_redeemed. From then on the gate checks the USER, not
# a per-request header — so approval survives device / browser / cache
# changes and each code works exactly once.
#
# Bootstrapping codes: comma-separated INVITE_CODES env is treated as a
# SEED of codes that get auto-created (unredeemed) on startup. It is NOT
# a shared passphrase anymore — once someone redeems one, it's spent.
# Additional codes can be inserted straight into the invite_codes table.
#
# Disabled gate: when the invite_codes table is empty AND no INVITE_CODES
# seed is configured, every authenticated request passes (dev / internal).
# ──────────────────────────────────────────────────────────────────────

_APPROVED_META_KEY = "invite_redeemed"


def seed_invite_codes() -> None:
    """Insert any INVITE_CODES env entries as unredeemed rows (idempotent).
    Called once at startup after the tables exist."""
    raw = (os.environ.get("INVITE_CODES") or "").strip()
    if not raw:
        return
    codes = {c.strip().lower() for c in raw.split(",") if c.strip()}
    if not codes:
        return
    try:
        from ..models_db import InviteCode
        with session_scope() as s:
            for code in codes:
                if s.get(InviteCode, code) is None:
                    s.add(InviteCode(code=code, note="seeded from INVITE_CODES env"))
        logger.info(f"invite: seeded {len(codes)} code(s) from env")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"invite seed skipped: {e}")


def invite_gate_enabled() -> bool:
    """True if the invite gate is active: any code exists in the table OR
    an INVITE_CODES seed is configured. When False, all gated endpoints
    let requests through (dev / internal-only deployments)."""
    if (os.environ.get("INVITE_CODES") or "").strip():
        return True
    try:
        from sqlalchemy import select, func
        from ..models_db import InviteCode
        with session_scope() as s:
            return (s.execute(select(func.count()).select_from(InviteCode))
                    .scalar_one() or 0) > 0
    except Exception as e:  # noqa: BLE001
        logger.warning(f"invite_gate_enabled check failed (treating as off): {e}")
        return False


def user_is_approved(user_id: str) -> bool:
    """Has this user already redeemed a code? Approval lives on the user
    row, so it's independent of the current request's headers/device."""
    if not user_id:
        return False
    try:
        with session_scope() as s:
            u = s.get(User, user_id)
            return bool(u and (u.meta or {}).get(_APPROVED_META_KEY))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"user_is_approved check failed: {e}")
        return False


def _shared_invite_codes() -> set:
    """Codes from the INVITE_CODES env list. These are REUSABLE shared
    passphrases — any number of users may redeem them, and they are never
    consumed (redeemed_by is not touched). Codes that exist ONLY in the
    invite_codes table (inserted directly, not seeded from env) remain
    one-time — see redeem_invite_for_user."""
    raw = (os.environ.get("INVITE_CODES") or "").strip()
    return {c.strip().lower() for c in raw.split(",") if c.strip()}


def _approve_user(s, user_id: str, code: str) -> None:
    """Mark the user approved in users.meta within an open session."""
    u = s.get(User, user_id)
    if u is None:
        u = User(id=user_id, last_login_at=datetime.utcnow())
        s.add(u)
    meta = dict(u.meta or {})
    meta[_APPROVED_META_KEY] = True
    meta["invite_code"] = code
    u.meta = meta


def redeem_invite_for_user(user_id: str, code: str) -> bool:
    """Approve this user for a valid code. Returns True on success, and is
    idempotent for an already-approved user.

    Two kinds of code:
      1. SHARED (in the INVITE_CODES env list) — reusable passphrase. Any
         number of users may redeem it; it is NEVER consumed. This is the
         default for the beta gate (e.g. loka-beta works for everyone).
      2. ONE-TIME (present only in the invite_codes table, inserted directly
         and NOT in the env list) — consumed on first redemption via the
         `WHERE redeemed_by IS NULL` race guard.

    False when the code matches neither, or a one-time code is already spent."""
    if not user_id:
        return False
    # Already approved → nothing to do.
    if user_is_approved(user_id):
        return True
    code = (code or "").strip().lower()
    if not code:
        return False
    try:
        # 1) Shared reusable code — approve without consuming anything.
        if code in _shared_invite_codes():
            with session_scope() as s:
                _approve_user(s, user_id, code)
            logger.info(f"invite (shared) approved {user_id[:24]}… via {code[:8]}…")
            return True
        # 2) One-time code — consume an unredeemed row atomically.
        from sqlalchemy import update
        from ..models_db import InviteCode
        with session_scope() as s:
            res = s.execute(
                update(InviteCode)
                .where(InviteCode.code == code,
                       InviteCode.redeemed_by.is_(None))
                .values(redeemed_by=user_id, redeemed_at=datetime.utcnow())
            )
            if res.rowcount != 1:
                return False  # missing, or already redeemed by someone else
            _approve_user(s, user_id, code)
        logger.info(f"invite (one-time) redeemed: {code[:8]}… by {user_id[:24]}…")
        return True
    except Exception as e:  # noqa: BLE001
        logger.error(f"redeem_invite_for_user failed: {e}", exc_info=True)
        return False


@auth_bp.route("/check-invite", methods=["POST"])
@login_required
def auth_check_invite():
    """Redeem an invite code for the current user (or confirm they're
    already approved). A SHARED env code (INVITE_CODES) approves the user
    without being consumed — reusable across users; a one-time table code
    is consumed on first use. Either way the user is marked approved for good.

    Returns:
      { success: true, data: { valid: bool, approved: bool } }

    `approved` is the durable state the frontend should trust; `valid`
    mirrors it for the modal's immediate feedback.
    """
    from ..utils.rate_limit import (
        check_rate_limit,
        client_ip,
        enforce_rate_limit,
        rate_limit_response,
        record_hit,
    )

    body = request.get_json(silent=True) or {}
    code = (body.get("code") or "").strip()

    # Empty-code probe (frontend checking approval state): gentle rate cap.
    if not code:
        rl = enforce_rate_limit("invite_probe", limit=30, window_sec=60, by="user_or_ip")
        if rl is not None:
            return rl
        approved = user_is_approved(g.user_id)
        return jsonify({"success": True,
                        "data": {"valid": approved, "approved": approved}})

    if user_is_approved(g.user_id):
        return jsonify({"success": True,
                        "data": {"valid": True, "approved": True}})

    # Anti-brute-force gate for actual code redemption attempts:
    # max 5 failed guesses per 5 minutes per user AND per IP.
    uid_bucket = f"invite_fail:u:{g.user_id}"
    ip_bucket = f"invite_fail:ip:{client_ip()}"
    for bucket in (uid_bucket, ip_bucket):
        ok, retry = check_rate_limit(bucket, limit=5, window_sec=300, consume=False)
        if not ok:
            return rate_limit_response(
                retry,
                "Too many invalid invite code attempts. Please wait a few minutes and try again.",
            )

    ok = redeem_invite_for_user(g.user_id, code)
    if not ok:
        record_hit(uid_bucket, window_sec=300)
        record_hit(ip_bucket, window_sec=300)
    return jsonify({"success": True,
                    "data": {"valid": ok, "approved": ok}})
