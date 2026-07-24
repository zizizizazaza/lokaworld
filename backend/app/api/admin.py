"""
Admin analytics endpoint — read-only, aggregate-only stats for the admin
console (users / runs / reports). No mutation, no per-user detail leaks
beyond what the console renders.

Access is guarded by @admin_required (see utils/auth.py): every request
must carry a valid `X-Admin-Token` header matching the server's ADMIN_TOKEN
env. If ADMIN_TOKEN is unset the console is disabled (fail closed).

Everything is aggregated in Python from small, filtered fetches so the
queries stay DB-agnostic (SQLite in dev, whatever in prod) — no reliance
on backend-specific date functions.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta

from flask import Blueprint, g, jsonify
from sqlalchemy import func, select

from ..db import session_scope
from ..models_db import InviteCode, Project, User
from ..utils.auth import admin_required
from ..utils.logger import get_logger

logger = get_logger("mirofish.admin")

admin_bp = Blueprint("admin", __name__)


def _utc_iso(dt):
    """Emit a UTC-marked ISO string. Backend stores naive UTC datetimes;
    append 'Z' so the frontend parses them as UTC (matches dashboard.py)."""
    if dt is None:
        return None
    s = dt.isoformat()
    return s if s.endswith("Z") or "+" in s[10:] else s + "Z"


def _pct(part: int, whole: int, ndigits: int = 1) -> float:
    """part/whole as a percentage, guarded against divide-by-zero."""
    if not whole:
        return 0.0
    return round(part / whole * 100, ndigits)


def _identity(owner_id, email, meta):
    """Resolve a display label + login method for a run/user owner.

    Privy hands us different fields per login method: email logins have an
    email; Google logins usually have an email too; X/Twitter logins have
    NO email — only a handle + display name (stored in users.meta by
    /auth/sync_profile). So "no email" != "anonymous"; only a missing
    owner (or an anon: dev id) is truly account-less.
    """
    meta = meta or {}
    method = (meta.get("login_method") or "").strip().lower() or None
    display_name = (meta.get("display_name") or "").strip()
    handle = (meta.get("handle") or "").strip()

    if email:
        label = email
    elif display_name:
        label = display_name
    elif handle:
        label = "@" + handle
    elif owner_id and not str(owner_id).startswith("anon:"):
        did = str(owner_id).split(":")[-1]           # drop the did:privy: prefix
        label = "user " + (did[:8] + "…" if len(did) > 8 else did)
    else:
        label = "anonymous"

    # Infer the method when sync_profile never recorded it explicitly.
    if not method:
        if handle:
            method = "twitter"
        elif email:
            method = "email"

    return {"label": label, "method": method}


@admin_bp.route("/access", methods=["GET"])
@admin_required
def admin_access():
    """Cheap probe the frontend calls to decide whether to show the admin
    menu entry. Reaching here at all means the caller passed the gate."""
    return jsonify({"success": True, "data": {"is_admin": True}})


@admin_bp.route("/share/<project_id>", methods=["POST"])
@admin_required
def admin_mint_share(project_id: str):
    """Mint-or-return a read-only share token for ANY completed project.

    Unlike the owner-scoped /api/project/<id>/share, an admin can share any
    user's completed report (that's the point of the console). Idempotent:
    reuses an existing token rather than rotating it, so previously-copied
    links keep working.
    """
    import secrets
    with session_scope() as s:
        p = s.get(Project, project_id)
        if p is None:
            return jsonify({"success": False, "error": "project not found"}), 404
        if p.status != "completed":
            return jsonify({
                "success": False,
                "error": "only completed reports can be shared",
                "code": "not_completed",
            }), 409
        if not p.share_token:
            p.share_token = secrets.token_urlsafe(32)
        token = p.share_token
    return jsonify({"success": True, "data": {"token": token, "project_id": project_id}})


@admin_bp.route("/runs/<run_id>/cancel", methods=["POST"])
@admin_required
def admin_cancel_run(run_id: str):
    """Cancel any user's in-progress run (admin override).

    Same cooperative-cancel mechanism as the owner-facing endpoint, but the
    ownership check is bypassed (admin=True). Flips the DB row to 'cancelled'
    immediately so it drops out of both the console and the owner's dashboard;
    the worker unwinds its compute in the background.
    """
    from datetime import datetime
    from ..services.workflow_executor import request_cancel

    # Find the project for this run (any owner) to know its current state.
    with session_scope() as s:
        row = (s.query(Project)
               .filter(Project.run_id == run_id)
               .order_by(Project.created_at.desc())
               .first())
        status = row.status if row else None
        owner = row.owner_id if row else None
    if row is None:
        return jsonify({"success": False, "error": "run not found"}), 404
    if status != "running":
        return jsonify({
            "success": False,
            "code": "not_running",
            "error": f"run is {status}",
        }), 409

    # Signal the worker to stop at its next safe checkpoint (admin override).
    try:
        request_cancel(run_id, "admin", admin=True)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"admin cancel signal failed for {run_id}: {e}")

    # Flip the row(s) now so the cancel lands instantly for everyone.
    flipped = 0
    with session_scope() as s:
        rows = (s.query(Project)
                .filter(Project.run_id == run_id, Project.status == "running")
                .all())
        for r in rows:
            r.status = "cancelled"
            r.error = r.error or "cancelled by admin"
            if r.finished_at is None:
                r.finished_at = datetime.utcnow()
            flipped += 1

    logger.info(f"admin cancelled run {run_id} (owner={str(owner)[:24]}, flipped={flipped})")
    return jsonify({"success": True, "data": {"run_id": run_id, "cancelled": flipped > 0}})


@admin_bp.route("/stats", methods=["GET"])
@admin_required
def admin_stats():
    """Aggregate platform stats for the admin console.

    Response shape (all counts are real; percentages are derived):
        {
          success: true,
          data: {
            users:   { total, new_7d, new_30d, active_7d, growth_7d_pct },
            runs:    { total, completed, running, failed, cancelled,
                       completion_rate, shared, new_7d, growth_7d_pct },
            reports: { total },
            invites: { total, redeemed, available },
            timeseries: {
              runs_per_day:     [{ date: 'MM-DD', count }],   # last 30d
              reports_per_month:[{ label: 'Jan', count }],    # last 6mo
            },
            recent_runs: [{ id, title, email, status, created_at }],  # 10
            generated_at: iso,
          }
        }
    """
    now = datetime.utcnow()
    d7 = now - timedelta(days=7)
    d14 = now - timedelta(days=14)
    d30 = now - timedelta(days=30)

    with session_scope() as s:
        # ── Users ──────────────────────────────────────────────
        users_total = s.execute(
            select(func.count()).select_from(User)
        ).scalar_one() or 0
        users_new_7d = s.execute(
            select(func.count()).select_from(User).where(User.created_at >= d7)
        ).scalar_one() or 0
        users_new_prev_7d = s.execute(
            select(func.count()).select_from(User)
            .where(User.created_at >= d14, User.created_at < d7)
        ).scalar_one() or 0
        users_new_30d = s.execute(
            select(func.count()).select_from(User).where(User.created_at >= d30)
        ).scalar_one() or 0
        users_active_7d = s.execute(
            select(func.count()).select_from(User)
            .where(User.last_login_at.is_not(None), User.last_login_at >= d7)
        ).scalar_one() or 0

        # ── Runs / projects (grouped by status) ────────────────
        status_rows = s.execute(
            select(Project.status, func.count()).group_by(Project.status)
        ).all()
        status_counts = {row[0]: row[1] for row in status_rows}
        runs_total = sum(status_counts.values())
        completed = status_counts.get("completed", 0)
        running = status_counts.get("running", 0)
        failed = status_counts.get("failed", 0)
        cancelled = status_counts.get("cancelled", 0)
        # "Everything that isn't completed or still running" reads as failed
        # in the UI's Failed bucket (matches dashboard.py's partitioning).
        failed_like = runs_total - completed - running

        runs_new_7d = s.execute(
            select(func.count()).select_from(Project).where(Project.created_at >= d7)
        ).scalar_one() or 0
        runs_new_prev_7d = s.execute(
            select(func.count()).select_from(Project)
            .where(Project.created_at >= d14, Project.created_at < d7)
        ).scalar_one() or 0
        shared = s.execute(
            select(func.count()).select_from(Project)
            .where(Project.share_token.is_not(None))
        ).scalar_one() or 0

        # ── Invite codes ───────────────────────────────────────
        invites_total = s.execute(
            select(func.count()).select_from(InviteCode)
        ).scalar_one() or 0
        invites_redeemed = s.execute(
            select(func.count()).select_from(InviteCode)
            .where(InviteCode.redeemed_by.is_not(None))
        ).scalar_one() or 0

        # ── Timeseries: runs per day (last 30d) ────────────────
        run_dates = s.execute(
            select(Project.created_at).where(Project.created_at >= d30)
        ).scalars().all()

        # ── Timeseries: new users per day (last 30d) ───────────
        user_dates = s.execute(
            select(User.created_at).where(User.created_at >= d30)
        ).scalars().all()

        # ── Timeseries: completed reports per month (last ~6mo) ─
        month_start = (now.replace(day=1) - timedelta(days=31 * 5)).replace(day=1)
        report_dates = s.execute(
            select(Project.created_at)
            .where(Project.status == "completed", Project.created_at >= month_start)
        ).scalars().all()

        # ── Recent runs (10 newest) with owner email ───────────
        recent = s.execute(
            select(
                Project.id, Project.title, Project.scenario,
                Project.status, Project.created_at, Project.finished_at,
                Project.error, Project.share_token, Project.run_id,
                Project.owner_id, User.email, User.meta,
            )
            .join(User, Project.owner_id == User.id, isouter=True)
            .order_by(Project.created_at.desc())
            .limit(500)   # full recent list; Dashboard slices to a short feed,
                          # Runs / Reports render all of it
        ).all()

        # ── Users tab: per-owner run counts + the full user list ──
        # Full roster (not just the newest few) so admins can find any user,
        # ordered by most-recent activity so returning users surface at the
        # top. Capped so a huge table can't blow up the payload; `truncated`
        # tells the frontend when the cap was hit.
        USERS_CAP = 500
        run_counts = dict(s.execute(
            select(Project.owner_id, func.count()).group_by(Project.owner_id)
        ).all())
        recent_user_rows = s.execute(
            select(User.id, User.email, User.created_at, User.last_login_at, User.meta)
            .order_by(func.coalesce(User.last_login_at, User.created_at).desc())
            .limit(USERS_CAP)
        ).all()

    # ── Derive: runs_per_day, 30 contiguous days (fill gaps) ───
    def _per_day(dates):
        counter = Counter(dt.date() for dt in dates if dt is not None)
        out = []
        for i in range(29, -1, -1):
            day = (now - timedelta(days=i)).date()
            out.append({"date": day.strftime("%m-%d"), "count": counter.get(day, 0)})
        return out

    runs_per_day = _per_day(run_dates)
    users_per_day = _per_day(user_dates)

    # ── Derive: reports_per_month, 6 contiguous months ─────────
    month_counter = Counter((dt.year, dt.month) for dt in report_dates if dt is not None)
    reports_per_month = []
    y, m = now.year, now.month
    months_back = []
    for _ in range(6):
        months_back.append((y, m))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    for (yy, mm) in reversed(months_back):
        label = datetime(yy, mm, 1).strftime("%b")
        reports_per_month.append({"label": label, "count": month_counter.get((yy, mm), 0)})

    recent_runs = []
    for r in recent:
        ident = _identity(r.owner_id, r.email, r.meta)
        recent_runs.append({
            "id": r.id,
            "title": r.title or (r.scenario or "")[:120] or "(untitled run)",
            "email": r.email,
            "user_label": ident["label"],
            "login_method": ident["method"],
            "status": r.status,
            "run_id": r.run_id,
            "created_at": _utc_iso(r.created_at),
            "finished_at": _utc_iso(r.finished_at),
            "error": r.error,
            "shared": bool(r.share_token),
            "share_token": r.share_token,
        })

    recent_users = []
    for u in recent_user_rows:
        ident = _identity(u.id, u.email, u.meta)
        recent_users.append({
            "id": u.id,
            "email": u.email,
            "user_label": ident["label"],
            "login_method": ident["method"],
            "created_at": _utc_iso(u.created_at),
            "last_login_at": _utc_iso(u.last_login_at),
            "run_count": run_counts.get(u.id, 0),
        })

    return jsonify({
        "success": True,
        "data": {
            "users": {
                "total": users_total,
                "new_7d": users_new_7d,
                "new_30d": users_new_30d,
                "active_7d": users_active_7d,
                "growth_7d_pct": _pct(users_new_7d - users_new_prev_7d,
                                      max(1, users_total - users_new_7d)),
            },
            "runs": {
                "total": runs_total,
                "completed": completed,
                "running": running,
                "failed": failed_like,
                "cancelled": cancelled,
                "completion_rate": _pct(completed, completed + failed_like),
                "shared": shared,
                "new_7d": runs_new_7d,
                "growth_7d_pct": _pct(runs_new_7d - runs_new_prev_7d,
                                      max(1, runs_total - runs_new_7d)),
            },
            "reports": {"total": completed},
            "invites": {
                "total": invites_total,
                "redeemed": invites_redeemed,
                "available": max(0, invites_total - invites_redeemed),
            },
            "timeseries": {
                "runs_per_day": runs_per_day,
                "users_per_day": users_per_day,
                "reports_per_month": reports_per_month,
            },
            "recent_runs": recent_runs,
            "recent_users": recent_users,
            "generated_at": _utc_iso(now),
        },
    })
