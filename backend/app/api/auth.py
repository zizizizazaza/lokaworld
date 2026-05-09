"""
Auth endpoints — minimal because Privy does the heavy lifting on the
frontend. Backend just verifies tokens (via the @login_required decorator
on protected endpoints) and exposes a "who am I" endpoint for the
frontend to bootstrap.
"""

from __future__ import annotations

from flask import Blueprint, g, jsonify

from ..db import session_scope
from ..models_db import User
from ..utils.auth import login_required

auth_bp = Blueprint("auth", __name__)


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
