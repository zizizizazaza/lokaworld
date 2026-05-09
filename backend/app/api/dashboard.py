"""
Dashboard endpoint — returns the current user's projects split into
"active" (running) and "completed" buckets so the frontend can render
two lists without doing the partitioning itself.
"""

from __future__ import annotations

from flask import Blueprint, g, jsonify
from sqlalchemy import select

from ..db import session_scope
from ..models_db import Project
from ..utils.auth import login_required

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("", methods=["GET"])
@login_required
def get_dashboard():
    """List the current user's projects, partitioned by status.

    Response:
        {
          success: true,
          data: {
            active: [
              { id, scenario, title, status, run_id, created_at, ... }
            ],
            completed: [...],
            failed: [...],
          }
        }

    Within each bucket, newest first.
    """
    with session_scope() as s:
        rows = s.execute(
            select(Project)
            .where(Project.owner_id == g.user_id)
            .order_by(Project.created_at.desc())
        ).scalars().all()

    # Backend stores datetimes as UTC-naive (datetime.utcnow /
    # datetime.utcfromtimestamp). Plain `.isoformat()` would produce
    # "2026-05-09T02:30:00" with no timezone marker, which JavaScript
    # then mis-interprets as LOCAL time — for users in UTC+8 every
    # timestamp ended up shifted 8 hours. Append "Z" so the frontend
    # parses them as UTC.
    def _utc_iso(dt):
        if dt is None:
            return None
        s = dt.isoformat()
        return s if s.endswith('Z') or '+' in s[10:] else s + 'Z'

    active, completed, failed = [], [], []
    for p in rows:
        item = {
            "id": p.id,
            "scenario": p.scenario,
            "title": p.title,
            "status": p.status,
            "run_id": p.run_id,
            "created_at": _utc_iso(p.created_at),
            "finished_at": _utc_iso(p.finished_at),
            "error": p.error,
        }
        if p.status == "running":
            active.append(item)
        elif p.status == "completed":
            completed.append(item)
        else:
            failed.append(item)

    return jsonify({
        "success": True,
        "data": {
            "active": active,
            "completed": completed,
            "failed": failed,
        },
    })
