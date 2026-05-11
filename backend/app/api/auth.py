"""
Auth endpoints — minimal because Privy does the heavy lifting on the
frontend. Backend just verifies tokens (via the @login_required decorator
on protected endpoints) and exposes a "who am I" endpoint for the
frontend to bootstrap.
"""

from __future__ import annotations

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
