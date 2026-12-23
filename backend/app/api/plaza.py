"""Public Plaza feed, activity ticker & publishing endpoints for Loka World 2.0.

Routes (mounted at /api/plaza):
    GET  /api/plaza                      — public feed of explicitly published projects
    GET  /api/plaza/activity             — public live activity feed (publish/remix/video)
    POST /api/plaza/<project_id>/publish — owner publishes/unpublishes a completed project
    POST /api/plaza/<project_id>/like    — increment/decrement likes on a public project

Privacy & security invariants:
    - GET /api/plaza and GET /api/plaza/activity ONLY return completed projects whose
      `meta["is_public"] is True`. Projects that merely have a `share_token` are NEVER
      listed unless explicitly published.
    - Never expose `owner_id`, `email`, raw prompts/uploads, or filesystem paths.
    - Publishing requires login + invite approval + ownership (or admin) and mints
      a `share_token` when `is_public=True` so viewers can load the report via
      `GET /api/project/<id>/data?share=<token>`.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import math
import re
import secrets
from pathlib import Path
from typing import Any, Dict, List, Optional

from flask import Blueprint, g, jsonify, request
from sqlalchemy import select

from ..db import session_scope
from ..models_db import Project, User
from ..services.verdict_extractor import ensure_v2_verdict
from ..services.publication_view import publication_view
from ..utils.auth import (
    is_admin_request,
    login_required,
    require_invite_or_403,
)
from ..utils.logger import get_logger
from ..utils.rate_limit import enforce_rate_limit

logger = get_logger("mirofish.plaza")

plaza_bp = Blueprint("plaza", __name__)

_VALID_SCOPES = {"personal", "org", "world"}
_HANDLE_SAFE_RE = re.compile(r"[^A-Za-z0-9_.-]")
_UNRATED_STATS = {"待验证", "unrated", "tbd", "n/a", "pending"}


def _is_unrated_plaza_verdict(verdict: Dict[str, Any]) -> bool:
    """Filter legacy/insufficient '待验证' / 'Unrated' cards out of public Plaza feeds
    while leaving direct share links intact."""
    if not isinstance(verdict, dict) or not verdict:
        return False
    if verdict.get("historical_warning"):
        return True
    metric = verdict.get("metric")
    if isinstance(metric, dict) and str(metric.get("status") or "").strip().lower() == "insufficient":
        return True
    for pack in (verdict, verdict.get("zh"), verdict.get("en")):
        if not isinstance(pack, dict):
            continue
        if str(pack.get("stat") or "").strip().lower() in _UNRATED_STATS:
            return True
    return False


def _utc_iso(dt) -> Optional[str]:
    if dt is None:
        return None
    s = dt.isoformat()
    return s if s.endswith("Z") or "+" in s[10:] else s + "Z"


def _sanitize_author_handle(raw: Any, *, fallback: str = "@loka_user") -> str:
    """Return a safe anonymized @handle — NEVER an email address or Privy DID."""
    if not isinstance(raw, str):
        return fallback
    s = raw.strip()
    if not s:
        return fallback
    # Strip email domain if someone passed an email address
    if "@" in s and not s.startswith("@"):
        s = s.split("@", 1)[0]
    elif s.startswith("@"):
        body = s[1:]
        if "@" in body:
            body = body.split("@", 1)[0]
        s = body
    # Never expose Privy DIDs
    if s.lower().startswith("did:"):
        return fallback
    cleaned = _HANDLE_SAFE_RE.sub("", s)[:16].strip("._-")
    if not cleaned:
        return fallback
    return f"@{cleaned}"


def _derive_author_handle(email: Optional[str], user_id: Optional[str]) -> str:
    """Auto-derive a safe anonymized handle from authenticated user email or hashed id."""
    if isinstance(email, str) and email.strip():
        prefix = email.strip().split("@", 1)[0]
        cleaned = _HANDLE_SAFE_RE.sub("", prefix)[:12].strip("._-")
        if cleaned:
            return f"@{cleaned}"
    if isinstance(user_id, str) and user_id.strip():
        digest = hashlib.sha256(user_id.encode("utf-8")).hexdigest()[:6]
        return f"@loka_{digest}"
    return "@loka_user"


def _video_metadata(pdir: Path) -> Dict[str, Any]:
    try:
        meta = json.loads((pdir / "05e_report_video.json").read_text(encoding="utf-8"))
        return meta if isinstance(meta, dict) else {}
    except (OSError, ValueError):
        return {}


def _video_meta_ts(pdir: Optional[Path]) -> Optional[float]:
    if pdir is None:
        return None
    mp4 = pdir / "05e_report.mp4"
    if not mp4.exists():
        return None
    gen_at = _video_metadata(pdir).get("generated_at")
    if type(gen_at) in (int, float) and gen_at > 0 and math.isfinite(gen_at):
        return float(gen_at)
    try:
        return float(mp4.stat().st_mtime)
    except Exception:
        return None


def _safe_project_dir(project_id: str) -> Optional[Path]:
    pid = (project_id or "").strip()
    if not pid or len(pid) > 128 or "/" in pid or "\\" in pid or ".." in pid or pid in (".", ".."):
        return None
    root = (Path(__file__).resolve().parents[2] / "uploads" / "projects").resolve()
    d = (root / pid).resolve()
    if d.parent != root:
        return None
    return d


def _is_valid_project_id(project_id: str) -> bool:
    pid = (project_id or "").strip()
    return bool(pid and len(pid) <= 128 and "/" not in pid and "\\" not in pid and ".." not in pid and pid not in (".", ".."))


def _comparison_counts(verdict: Dict[str, Any]) -> Dict[str, int]:
    """Only expose counts from a published report, never its participants or source details."""
    if (verdict.get("content_version") or 0) < 3 or verdict.get("historical_warning"):
        return {}
    pack = verdict.get("zh") or verdict.get("en") or verdict
    if not isinstance(pack, dict):
        return {}
    counts = {}
    cohorts = pack.get("cohorts")
    if isinstance(cohorts, list):
        counts["cohort_count"] = len(cohorts)
    report = pack.get("report6")
    metrics = report.get("sec2_metrics") if isinstance(report, dict) else None
    sources = metrics.get("sources") if isinstance(metrics, dict) else None
    if isinstance(sources, list):
        counts["source_count"] = len(sources)
    return counts


def _sanitize_slots(raw: Any) -> Optional[Dict[str, str]]:
    if not isinstance(raw, dict):
        return None
    out: Dict[str, str] = {}
    for k, v in list(raw.items())[:12]:
        ks = str(k or "").strip()[:32]
        vs = str(v or "").strip()[:200]
        if ks and vs:
            out[ks] = vs
    return out


@plaza_bp.route("", methods=["GET"], strict_slashes=False)
def list_plaza():
    """Return explicitly published, completed simulations for the public Plaza feed."""
    rl = enforce_rate_limit("plaza_list", limit=60, window_sec=60, by="ip")
    if rl is not None:
        return rl

    category_filter = (request.args.get("category") or "").strip().lower()
    if category_filter in ("all", ""):
        category_filter = ""

    raw_limit = request.args.get("limit", "30")
    try:
        limit = max(1, min(50, int(raw_limit)))
    except (TypeError, ValueError):
        limit = 30

    try:
        with session_scope() as s:
            rows = s.execute(
                select(Project)
                .where(Project.status == "completed")
                .order_by(Project.created_at.desc())
            ).scalars().all()

            public_rows = []
            for p in rows:
                meta = p.meta if isinstance(p.meta, dict) else {}
                # STRICT privacy gate: MUST be explicitly published with is_public === True
                if meta.get("is_public") is not True:
                    continue
                public_rows.append((
                    p.id,
                    p.title,
                    p.scenario,
                    p.created_at,
                    p.share_token,
                    dict(meta),
                ))
    except Exception as e:
        logger.error(f"plaza list query failed: {e}", exc_info=True)
        return jsonify({"success": False, "error": "failed to load plaza feed"}), 500

    items = []
    for pid, db_title, db_scenario, created_at, share_token, meta in public_rows:
        pdir = _safe_project_dir(pid)
        verdict: Dict[str, Any] = {}
        if pdir is not None and pdir.exists():
            try:
                verdict = publication_view(ensure_v2_verdict(pdir, pid))
            except Exception as e:
                logger.warning(f"plaza verdict extract failed for {pid}: {e}")
                verdict = {}

        if _is_unrated_plaza_verdict(verdict):
            continue

        cat = str(meta.get("category") or verdict.get("cat") or "macro").strip().lower()
        scope = str(meta.get("scope") or verdict.get("scope") or "world").strip().lower()
        verdict_cats = {
            str(c).strip().lower()
            for c in (verdict.get("cats") if isinstance(verdict.get("cats"), list) else [])
            if str(c).strip()
        }
        match_tags = {cat, scope} | verdict_cats
        if verdict.get("cat"):
            match_tags.add(str(verdict.get("cat")).strip().lower())
        if verdict.get("scope"):
            match_tags.add(str(verdict.get("scope")).strip().lower())

        if category_filter and category_filter not in match_tags:
            continue

        title = str(verdict.get("title") or db_title or "Untitled Simulation")[:160]
        sub = str(verdict.get("sub") or db_scenario or "")[:280]
        scenario_text = str(db_scenario or verdict.get("sub") or title)[:280]
        author = _sanitize_author_handle(meta.get("author_handle"), fallback="@loka_user")
        video_ready = bool(pdir is not None and (pdir / "05e_report.mp4").exists())
        seed = str(meta.get("seed") or verdict.get("seed") or "")[:280]
        slots = meta.get("slots") if isinstance(meta.get("slots"), dict) else verdict.get("slots")

        item: Dict[str, Any] = {
            "id": pid,
            "title": title,
            "scenario": scenario_text,
            "category": cat,
            "scope": scope,
            "created_at": _utc_iso(created_at),
            "share_token": share_token,
            "stat": str(verdict.get("stat") or "Verdict"),
            "neg": bool(verdict.get("neg", False)),
            "sub": sub,
            "bars": verdict.get("bars") if isinstance(verdict.get("bars"), list) else [],
            "agents": int(verdict.get("agents") or 0),
            "rounds": int(verdict.get("rounds") or 0),
            "likes": max(0, int(meta.get("likes_count") or 0)),
            "views": max(0, int(meta.get("views_count") or 0)),
            "remixes": max(0, int(meta.get("remix_count") or 0)),
            "remixed_from": meta.get("remixed_from"),
            "author": author,
            "due": verdict.get("due"),
            "seed": seed,
            "slots": slots,
            "compare": verdict.get("compare"),
            "video_ready": video_ready,
            **_comparison_counts(verdict),
        }
        if video_ready and pdir is not None:
            duration = _video_metadata(pdir).get("duration_s")
            if type(duration) in (int, float) and duration > 0 and math.isfinite(duration):
                item["video_duration_s"] = duration
        preview_keys = ("title", "stat", "tone", "neg", "insight", "bars", "compare", "seed",
                        "metric", "content_version", "historical_warning")
        for key in ("metric", "content_version", "historical_warning"):
            if key in verdict:
                item[key] = verdict[key]
        for lang in ("zh", "en"):
            if isinstance(verdict.get(lang), dict):
                item[lang] = {k: verdict[lang][k] for k in preview_keys if k in verdict[lang]}

        items.append(item)
        if len(items) >= limit:
            break

    return jsonify({"success": True, "data": items})


@plaza_bp.route("/activity", methods=["GET"])
def plaza_activity():
    """Return real-time public platform activity events (publish / remix / video)."""
    rl = enforce_rate_limit("plaza_activity", limit=60, window_sec=60, by="ip")
    if rl is not None:
        return rl

    try:
        with session_scope() as s:
            rows = s.execute(
                select(Project)
                .where(Project.status == "completed")
                .order_by(Project.created_at.desc())
            ).scalars().all()

            public_rows = []
            for p in rows:
                meta = p.meta if isinstance(p.meta, dict) else {}
                # STRICT privacy gate: MUST be explicitly published with is_public === True
                if meta.get("is_public") is not True:
                    continue
                public_rows.append((
                    p.id,
                    p.title,
                    p.created_at,
                    p.finished_at,
                    p.share_token,
                    dict(meta),
                ))
    except Exception as e:
        logger.error(f"plaza activity query failed: {e}", exc_info=True)
        return jsonify({"success": False, "error": "failed to load plaza activity"}), 500

    total_public = len(public_rows)
    total_videos = 0
    events: List[tuple] = []

    for pid, db_title, created_at, finished_at, share_token, meta in public_rows:
        pdir = _safe_project_dir(pid)
        vid_ts = _video_meta_ts(pdir)
        if vid_ts is not None:
            total_videos += 1

        # Only hydrate verdicts for the most recent candidates to keep endpoint fast
        if len(events) >= 36:
            continue

        verdict: Dict[str, Any] = {}
        if pdir is not None and pdir.exists():
            try:
                verdict = publication_view(ensure_v2_verdict(pdir, pid))
            except Exception:
                verdict = {}

        if _is_unrated_plaza_verdict(verdict):
            continue

        title = str(verdict.get("title") or db_title or "Untitled Simulation")[:160]
        stat = str(verdict.get("stat") or "Verdict")
        scope = str(meta.get("scope") or verdict.get("scope") or "world").strip().lower()
        author = _sanitize_author_handle(meta.get("author_handle"), fallback="@loka_user")

        base_dt = finished_at or created_at
        pub_iso = meta.get("published_at") if isinstance(meta.get("published_at"), str) else None
        if pub_iso:
            try:
                sort_ts = datetime.datetime.fromisoformat(pub_iso.replace("Z", "+00:00")).timestamp()
            except Exception:
                sort_ts = base_dt.timestamp() if base_dt else 0.0
            ev_iso = pub_iso
        else:
            sort_ts = base_dt.timestamp() if base_dt else 0.0
            ev_iso = _utc_iso(base_dt)

        ev_type = "remix" if meta.get("remixed_from") else "publish"
        events.append((
            sort_ts,
            {
                "type": ev_type,
                "project_id": pid,
                "share_token": share_token,
                "author": author,
                "title": title,
                "stat": stat,
                "scope": scope,
                "created_at": ev_iso,
            },
        ))

        if vid_ts is not None:
            vid_iso = datetime.datetime.fromtimestamp(vid_ts, tz=datetime.timezone.utc).isoformat().replace("+00:00", "Z")
            events.append((
                vid_ts,
                {
                    "type": "video",
                    "project_id": pid,
                    "share_token": share_token,
                    "author": author,
                    "title": title,
                    "stat": stat,
                    "scope": scope,
                    "created_at": vid_iso,
                },
            ))

    events.sort(key=lambda pair: pair[0], reverse=True)
    latest = [ev for _, ev in events[:12]]

    return jsonify({
        "success": True,
        "data": {
            "total_public": total_public,
            "total_videos": total_videos,
            "items": latest,
        },
    })


@plaza_bp.route("/<project_id>/publish", methods=["POST"])
@login_required
def publish_project(project_id: str):
    """Publish or unpublish a completed project to the public Plaza."""
    inv_guard = require_invite_or_403()
    if inv_guard is not None:
        return inv_guard

    rl = enforce_rate_limit(
        "plaza_publish", limit=20, window_sec=60, by="user_and_ip",
    )
    if rl is not None:
        return rl

    if not _is_valid_project_id(project_id):
        return jsonify({"success": False, "error": "invalid project_id"}), 400

    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"success": False, "error": "invalid JSON body"}), 400

    is_public = bool(body.get("is_public", True))
    raw_cat = body.get("category")
    category = str(raw_cat).strip().lower()[:32] if isinstance(raw_cat, str) and raw_cat.strip() else None
    raw_scope = body.get("scope")
    scope = str(raw_scope).strip().lower()[:32] if isinstance(raw_scope, str) and raw_scope.strip() else None
    raw_seed = body.get("seed")
    seed = str(raw_seed).strip()[:280] if isinstance(raw_seed, str) and raw_seed.strip() else None
    raw_author = body.get("author_handle")
    explicit_author = (
        _sanitize_author_handle(raw_author, fallback="")
        if isinstance(raw_author, str) and raw_author.strip()
        else ""
    )
    slots = _sanitize_slots(body.get("slots"))
    raw_remix = body.get("remixed_from")
    remixed_from = str(raw_remix).strip()[:64] if isinstance(raw_remix, str) and raw_remix.strip() else None

    try:
        with session_scope() as s:
            p = s.get(Project, project_id)
            if p is None:
                return jsonify({"success": False, "error": "project not found"}), 404

            if p.owner_id != getattr(g, "user_id", None) and not is_admin_request():
                return jsonify({
                    "success": False,
                    "error": "you don't own this project",
                    "code": "forbidden",
                }), 403

            if p.status != "completed":
                return jsonify({
                    "success": False,
                    "error": "only completed projects can be published to Plaza",
                    "code": "not_completed",
                }), 409

            new_meta = dict(p.meta or {})
            prev_remixed_from = new_meta.get("remixed_from")

            new_meta["is_public"] = is_public
            if category is not None:
                new_meta["category"] = category
            if scope is not None:
                new_meta["scope"] = scope
            if seed is not None:
                new_meta["seed"] = seed
            if slots is not None:
                new_meta["slots"] = slots

            if explicit_author:
                new_meta["author_handle"] = explicit_author
            elif not new_meta.get("author_handle"):
                email = getattr(g, "user_email", None)
                uid = getattr(g, "user_id", None) or p.owner_id
                if not email and uid:
                    u = s.get(User, uid)
                    if u is not None and u.email:
                        email = u.email
                new_meta["author_handle"] = _derive_author_handle(email, uid)

            if is_public:
                new_meta["published_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")

            if remixed_from is not None and remixed_from != project_id:
                src = s.get(Project, remixed_from)
                if (
                    src is not None
                    and src.status == "completed"
                    and isinstance(src.meta, dict)
                    and src.meta.get("is_public") is True
                ):
                    new_meta["remixed_from"] = remixed_from
                    if prev_remixed_from != remixed_from:
                        src_meta = dict(src.meta or {})
                        src_meta["remix_count"] = max(0, int(src_meta.get("remix_count") or 0)) + 1
                        src.meta = src_meta

            if is_public and not p.share_token:
                p.share_token = secrets.token_urlsafe(32)

            p.meta = new_meta

            resp_data = {
                "project_id": p.id,
                "is_public": is_public,
                "share_token": p.share_token,
                "category": new_meta.get("category"),
                "scope": new_meta.get("scope"),
                "seed": new_meta.get("seed"),
                "author": _sanitize_author_handle(new_meta.get("author_handle"), fallback="@loka_user"),
                "slots": new_meta.get("slots"),
                "remixed_from": new_meta.get("remixed_from"),
                "likes": max(0, int(new_meta.get("likes_count") or 0)),
                "views": max(0, int(new_meta.get("views_count") or 0)),
                "remixes": max(0, int(new_meta.get("remix_count") or 0)),
            }

        return jsonify({"success": True, "data": resp_data})
    except Exception as e:
        logger.error(f"plaza publish failed for {project_id}: {e}", exc_info=True)
        return jsonify({"success": False, "error": "publish failed"}), 500


@plaza_bp.route("/<project_id>/like", methods=["POST"])
def like_plaza_project(project_id: str):
    """Increment or decrement the like counter on a publicly published project."""
    rl = enforce_rate_limit("plaza_like", limit=30, window_sec=60, by="ip")
    if rl is not None:
        return rl

    if not _is_valid_project_id(project_id):
        return jsonify({"success": False, "error": "invalid project_id"}), 400

    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"success": False, "error": "invalid JSON body"}), 400

    raw_delta = body.get("delta", 1)
    if raw_delta in (1, "1", None):
        delta = 1
    elif raw_delta in (-1, "-1"):
        delta = -1
    else:
        return jsonify({"success": False, "error": "delta must be 1 or -1"}), 400

    try:
        with session_scope() as s:
            p = s.get(Project, project_id)
            meta = p.meta if (p is not None and isinstance(p.meta, dict)) else {}
            if p is None or p.status != "completed" or meta.get("is_public") is not True:
                return jsonify({"success": False, "error": "project not found"}), 404

            new_meta = dict(meta)
            likes = max(0, int(new_meta.get("likes_count") or 0) + delta)
            new_meta["likes_count"] = likes
            p.meta = new_meta

        return jsonify({
            "success": True,
            "data": {
                "project_id": project_id,
                "likes": likes,
            },
        })
    except Exception as e:
        logger.error(f"plaza like failed for {project_id}: {e}", exc_info=True)
        return jsonify({"success": False, "error": "like update failed"}), 500
