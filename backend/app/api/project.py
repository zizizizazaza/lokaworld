"""
Project-level orchestration endpoints.

These endpoints wrap the full MiroFish pipeline (ontology → graph → simulation
→ report) into a single call so the frontend can trigger a complete analysis
without having to chain the five underlying services itself.

Routes (mounted at /api/project via chat_bp equivalent registration):
    POST /api/project/run            — start a new analysis, returns {project_id}
    GET  /api/project/<id>/status    — poll pipeline progress
    GET  /api/project/<id>/data      — fetch the frontend-ready result bundle
    GET  /api/project/<id>/report_md — fetch the raw markdown report
"""

import json
import os
import re
import threading
import time
import uuid
from pathlib import Path
from flask import abort, g, jsonify, request, send_file

from . import project_bp
from ..config import Config
from ..services.pipeline_runner import run_full_pipeline
from ..services import chart_aggregator, data_adapter
from ..utils.auth import (
    check_daily_run_quota_or_429,
    login_required,
    require_invite_or_403,
    resolve_share_token_project_id,
    verify_project_access,
)
from ..utils.logger import get_logger
from ..utils.rate_limit import enforce_rate_limit

logger = get_logger('mirofish.project')


# In-memory registry of pipeline tasks. For M1 this is enough; a production
# deployment would use sqlite or redis so state survives restarts.
# Key: project_id (the one returned by the ontology endpoint, not the
# opaque task key we hand out before the pipeline starts).
_RUNS: dict = {}
_RUNS_LOCK = threading.Lock()

# Temporary map from client-facing run_id -> real project_id once known.
# Needed because we return a run_id immediately, before ontology completes.
_RUN_TO_PROJECT: dict = {}


def _uploads_dir() -> Path:
    root = Path(__file__).resolve().parents[2] / "uploads" / "projects"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _project_dir(project_id: str, *, create: bool = True) -> Path:
    pid = (project_id or "").strip()
    if not pid or len(pid) > 128 or "/" in pid or "\\" in pid or ".." in pid or pid in (".", ".."):
        abort(400, description="invalid project_id")
    root = _uploads_dir().resolve()
    d = (root / pid).resolve()
    if d.parent != root:
        abort(400, description="invalid project_id")
    if create:
        d.mkdir(parents=True, exist_ok=True)
    return d


def _status_path(run_id: str) -> Path:
    """Per-run status file. We write this every time progress changes so
    the status endpoint can be served by reading a file instead of racing
    with the worker thread."""
    rid = (run_id or "").strip()
    if not rid or len(rid) > 128 or "/" in rid or "\\" in rid or ".." in rid or rid in (".", ".."):
        abort(400, description="invalid run_id")
    root = _uploads_dir().resolve()
    p = (root / f"_run_{rid}.status.json").resolve()
    if p.parent != root:
        abort(400, description="invalid run_id")
    return p


def _write_status(run_id: str, status: dict) -> None:
    path = _status_path(run_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(status, ensure_ascii=False, indent=2),
                    encoding="utf-8")


def _read_status(run_id: str) -> dict:
    path = _status_path(run_id)
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _worker(run_id: str, doc_path: Path, requirement: str,
            project_name: str, max_rounds: int):
    """Background thread that actually runs the pipeline."""
    tmp_dir = _uploads_dir() / f"_run_{run_id}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    state = {
        "run_id": run_id,
        "status": "running",
        "stage": "ontology",
        "progress": 0,
        "message": "Starting pipeline...",
        "project_id": None,
        "started_at": time.time(),
    }
    _write_status(run_id, state)

    def on_progress(stage: str, pct: int, msg: str):
        state["stage"] = stage
        state["progress"] = pct
        state["message"] = msg
        _write_status(run_id, state)

    result = run_full_pipeline(
        doc_path=doc_path,
        requirement=requirement,
        project_name=project_name,
        output_dir=tmp_dir,
        progress_callback=on_progress,
        max_rounds=max_rounds,
    )

    if result.error:
        state["status"] = "failed"
        state["error"] = result.error
        state["finished_at"] = time.time()
        _write_status(run_id, state)
        logger.error(f"pipeline {run_id} failed: {result.error}")
        return

    # On success, move the tmp run dir to the project's real home
    # (keyed by project_id so multiple runs on the same project don't stomp).
    project_id = result.project_id or run_id
    final_dir = _project_dir(project_id)
    for item in tmp_dir.iterdir():
        target = final_dir / item.name
        if target.exists():
            if target.is_dir():
                import shutil
                shutil.rmtree(target)
            else:
                target.unlink()
        item.rename(target)
    tmp_dir.rmdir()

    state["status"] = "completed"
    state["project_id"] = project_id
    state["graph_id"] = result.graph_id
    state["simulation_id"] = result.simulation_id
    state["report_id"] = result.report_id
    state["progress"] = 100
    state["stage"] = "done"
    state["message"] = "Analysis complete"
    state["finished_at"] = time.time()
    _write_status(run_id, state)

    with _RUNS_LOCK:
        _RUN_TO_PROJECT[run_id] = project_id

    logger.info(f"pipeline {run_id} completed -> project {project_id}")


def _slim_agents(rec):
    """The agent record minus the per-member round log (thousands of entries
    with 200 agents) — the Studio rebuilds Agents/Discussion from roster and
    actions; the log already went into the report."""
    if not isinstance(rec, dict):
        return rec
    out = dict(rec)
    out["storylines"] = [{k: v for k, v in s.items() if k != "log"} for s in rec.get("storylines") or []]
    return out


def _check_project_ownership(project_id: str):
    """Return None if current user owns the project, else a Flask
    response tuple to short-circuit the handler.

    Anonymous projects (owner_id NULL) are accessible to anyone — this
    keeps legacy data viewable. New runs always have an owner."""
    try:
        from ..db import session_scope
        from ..models_db import Project
        with session_scope() as s:
            p = s.get(Project, project_id)
            # Also check the placeholder id (in-flight runs have id=run_<...>)
            if p is None:
                p = s.get(Project, f"run_{project_id}")
            if p is None:
                # No DB row → legacy / pre-account project. Allow.
                return None
            if p.owner_id is None:
                return None
            user_id = getattr(g, "user_id", None)
            if p.owner_id != user_id:
                return jsonify({
                    "success": False,
                    "error": "you don't own this project",
                }), 403
    except Exception as e:
        logger.warning(f"_check_project_ownership failed: {e}")
    return None


@project_bp.route('/run', methods=['POST'])
@login_required
def project_run():
    """
    Kick off a new pipeline run.

    Accepts multipart/form-data OR application/json:
        requirement (str, required) — prediction brief
        doc_text    (str, optional) — document content as text
        project_name (str, optional)
        max_rounds  (int, optional, default 30)
        files[]     (multipart only, optional) — upload document files

    Returns:
        {success: true, data: {run_id: "..."}}
    """
    try:
        inv_guard = require_invite_or_403()
        if inv_guard is not None:
            return inv_guard
        rl = enforce_rate_limit("project_run", limit=10, window_sec=60, by="user_and_ip")
        if rl is not None:
            return rl
        from .workflow import _concurrent_run_block
        conc = _concurrent_run_block(getattr(g, "user_id", None))
        if conc is not None:
            return conc
        quota_block = check_daily_run_quota_or_429(getattr(g, "user_id", None))
        if quota_block is not None:
            return quota_block
        if request.content_type and 'multipart' in request.content_type:
            requirement = request.form.get('requirement', '').strip()
            project_name = request.form.get('project_name', 'Untitled Analysis').strip()
            max_rounds = int(request.form.get('max_rounds', 30))
            doc_text = request.form.get('doc_text', '').strip()
            uploaded = request.files.getlist('files')
        else:
            body = request.get_json() or {}
            requirement = (body.get('requirement') or '').strip()
            project_name = (body.get('project_name') or 'Untitled Analysis').strip()
            max_rounds = int(body.get('max_rounds') or 30)
            doc_text = (body.get('doc_text') or '').strip()
            uploaded = []

        if not requirement:
            return jsonify({"success": False, "error": "requirement is required"}), 400

        run_id = uuid.uuid4().hex[:12]
        tmp_dir = _uploads_dir() / f"_run_{run_id}"
        tmp_dir.mkdir(parents=True, exist_ok=True)

        # Resolve the "input document" — either an uploaded file or a
        # markdown file synthesized from doc_text + requirement.
        if uploaded:
            first = uploaded[0]
            raw_name = (first.filename or "input.md").strip()
            # Reject path traversal and non-document extensions before saving.
            if "/" in raw_name or "\\" in raw_name or ".." in raw_name:
                return jsonify({"success": False, "error": "invalid filename"}), 400
            base_name = os.path.basename(raw_name.replace("\\", "/")).lstrip(".")
            ext = os.path.splitext(base_name)[1].lower()
            if not base_name or (ext and ext not in _EXTRACT_ALLOWED_EXTS):
                return jsonify({
                    "success": False,
                    "error": f"unsupported file type '{ext}'",
                }), 400
            safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", base_name).lstrip(".") or "input.md"
            tmp_root = tmp_dir.resolve()
            doc_path = (tmp_root / safe_name).resolve()
            if doc_path.parent != tmp_root:
                return jsonify({"success": False, "error": "invalid filename"}), 400
            first.save(str(doc_path))
        else:
            doc_path = tmp_dir / "input.md"
            synthesized = doc_text or (
                f"# Analysis Brief\n\n"
                f"## Prediction Requirement\n{requirement}\n\n"
                f"## Context\nNo additional context provided. "
                f"Please derive the knowledge graph structure directly "
                f"from the prediction requirement above."
            )
            doc_path.write_text(synthesized, encoding="utf-8")

        # Seed initial status so /status returns something immediately
        _write_status(run_id, {
            "run_id": run_id,
            "status": "running",
            "stage": "ontology",
            "progress": 0,
            "message": "Queued...",
            "started_at": time.time(),
        })

        thread = threading.Thread(
            target=_worker,
            args=(run_id, doc_path, requirement, project_name, max_rounds),
            daemon=True,
        )
        thread.start()

        return jsonify({"success": True, "data": {"run_id": run_id}})

    except Exception as e:
        logger.error(f"project_run failed: {e}", exc_info=True)
        return jsonify({"success": False, "error": str(e)}), 500


# Allowed upload mime/extension list — kept tight on purpose. Anything
# outside this set never reaches the parser dispatcher below.
_EXTRACT_ALLOWED_EXTS = {".pdf", ".csv", ".xlsx", ".xls", ".json",
                         ".txt", ".md", ".markdown"}
# Cap the text we'll return so a single 500MB PDF doesn't blow up the
# subsequent /workflow/plan request body. Stakeholder_expander only
# trims to ~6000 chars anyway; keeping the round-trip lean here too.
_EXTRACT_TEXT_CAP = 30_000


def _extract_pdf_text(file_bytes: bytes, max_chars: int) -> str:
    """Use PyMuPDF (fitz) — already in requirements for the report-PDF
    pipeline. Walk pages until we hit max_chars."""
    import fitz  # PyMuPDF
    out = []
    total = 0
    with fitz.open(stream=file_bytes, filetype="pdf") as doc:
        for page in doc:
            t = page.get_text() or ""
            out.append(t)
            total += len(t)
            if total >= max_chars:
                break
    return "".join(out)[:max_chars]


def _extract_csv_text(file_bytes: bytes, max_chars: int) -> str:
    """Decode as text (charset-normalizer handles non-utf8) and return
    raw CSV — the LLM reads it fine without re-formatting."""
    import csv as _csv
    import io
    from charset_normalizer import from_bytes
    detected = from_bytes(file_bytes).best()
    text = str(detected) if detected else file_bytes.decode("utf-8",
                                                            errors="replace")
    # Re-emit through csv to normalise quoting + drop noise like BOMs.
    out_lines = []
    total = 0
    reader = _csv.reader(io.StringIO(text))
    for row in reader:
        line = " | ".join(c.strip() for c in row if c.strip())
        if not line:
            continue
        out_lines.append(line)
        total += len(line) + 1
        if total >= max_chars:
            break
    return "\n".join(out_lines)[:max_chars]


def _extract_xlsx_text(file_bytes: bytes, max_chars: int) -> str:
    """openpyxl for .xlsx. .xls (old binary) isn't supported here — we
    advertise XLSX in the frontend accept list anyway."""
    import io
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(file_bytes),
                       read_only=True, data_only=True)
    parts = []
    total = 0
    for sheet in wb.worksheets:
        parts.append(f"## Sheet: {sheet.title}")
        for row in sheet.iter_rows(values_only=True):
            cells = [str(c) for c in row if c is not None]
            if not cells:
                continue
            line = " | ".join(cells)
            parts.append(line)
            total += len(line) + 1
            if total >= max_chars:
                break
        if total >= max_chars:
            break
    return "\n".join(parts)[:max_chars]


def _extract_json_text(file_bytes: bytes, max_chars: int) -> str:
    """Pretty-print so the LLM sees structure, not a single mega-line."""
    import json as _json
    try:
        data = _json.loads(file_bytes.decode("utf-8", errors="replace"))
    except Exception:
        # Not valid JSON — just return the raw text.
        return file_bytes.decode("utf-8", errors="replace")[:max_chars]
    return _json.dumps(data, indent=2, ensure_ascii=False)[:max_chars]


def _extract_plain_text(file_bytes: bytes, max_chars: int) -> str:
    from charset_normalizer import from_bytes
    detected = from_bytes(file_bytes).best()
    text = str(detected) if detected else file_bytes.decode("utf-8",
                                                            errors="replace")
    return text[:max_chars]


@project_bp.route('/extract-doc-text', methods=['POST'])
@login_required
def project_extract_doc_text():
    """
    Extract plain text from an uploaded document so the Scenario page
    can ground its stakeholder expansion in the user's actual data.

    Multipart form-data:
      file: required, the document blob (PDF / CSV / XLSX / JSON /
            TXT / MD). Max 50MB (enforced by Flask's MAX_CONTENT_LENGTH).

    Returns:
      { success: true, data: {
          text:     str   (capped at 30k chars),
          filename: str   (echoed back so the frontend can label it),
          format:   str   ('pdf' | 'csv' | 'xlsx' | 'json' | 'text'),
          length:   int   (final char count after caps)
      } }

    The extracted TEXT comes back in the response body; the user's plan
    call carries it forward via the `doc_text` field on /api/workflow/plan.

    The original file IS archived to disk (see below) under
    uploads/user_files/<uid>/<date>/ for audit + product analytics. There
    is no auto-purge — retention is an ops-level decision.
    """
    inv_guard = require_invite_or_403()
    if inv_guard is not None:
        return inv_guard
    rl = enforce_rate_limit("extract_doc", limit=15, window_sec=60, by="user_and_ip")
    if rl is not None:
        return rl
    import os
    if "file" not in request.files:
        return jsonify({
            "success": False,
            "error": "file is required (multipart form-data, field 'file')",
        }), 400
    f = request.files["file"]
    filename = (f.filename or "").strip()
    if not filename:
        return jsonify({"success": False, "error": "missing filename"}), 400
    ext = os.path.splitext(filename)[1].lower()
    if ext not in _EXTRACT_ALLOWED_EXTS:
        return jsonify({
            "success": False,
            "error": f"unsupported file type '{ext}'. Allowed: "
                     f"PDF, CSV, XLSX, JSON, TXT, MD.",
        }), 400

    blob = f.read()
    if not blob:
        return jsonify({"success": False, "error": "file is empty"}), 400

    try:
        if ext == ".pdf":
            text = _extract_pdf_text(blob, _EXTRACT_TEXT_CAP)
            fmt = "pdf"
        elif ext == ".csv":
            text = _extract_csv_text(blob, _EXTRACT_TEXT_CAP)
            fmt = "csv"
        elif ext in (".xlsx", ".xls"):
            text = _extract_xlsx_text(blob, _EXTRACT_TEXT_CAP)
            fmt = "xlsx"
        elif ext == ".json":
            text = _extract_json_text(blob, _EXTRACT_TEXT_CAP)
            fmt = "json"
        else:
            text = _extract_plain_text(blob, _EXTRACT_TEXT_CAP)
            fmt = "text"
    except Exception as e:
        logger.warning(f"doc extraction failed for {filename}: {e}")
        return jsonify({
            "success": False,
            "error": f"could not parse the file: {e}",
        }), 422

    text = (text or "").strip()

    # Archive the original file under user_files/<uid>/<YYYY-MM-DD>/.
    # This gives admins an audit trail without coupling to the project
    # lifecycle — a user who uploads + then closes the tab still leaves
    # a trace, useful for product analytics + abuse monitoring. The
    # archive path is stable + sortable: SSH and `ls user_files/<uid>/`
    # shows the user's history by date. We do not cap or auto-purge —
    # that's an ops-level decision the team will make separately.
    archive_rel_path = None
    try:
        from datetime import datetime
        from pathlib import Path
        # Sanitise the filename so a user uploading "../../etc/passwd"
        # can't break out of the archive directory. Drop everything
        # except basename + replace any unsafe chars / leading dots.
        safe_name = re.sub(
            r"[^A-Za-z0-9._-]",
            "_",
            os.path.basename(filename.replace("\\", "/")),
        ).lstrip(".") or "upload.bin"
        uid = (getattr(g, "user_id", None) or "anon").replace("/", "_")
        # Path-traversal defence: replace any path separators in the uid
        # (some DIDs contain ':') with underscores.
        uid_safe = re.sub(r"[^A-Za-z0-9._-]", "_", uid)[:128]
        date_dir = datetime.utcnow().strftime("%Y-%m-%d")
        ts = datetime.utcnow().strftime("%H%M%S")
        archive_root = (
            Path(__file__).resolve().parents[2]
            / "uploads" / "user_files" / uid_safe / date_dir
        ).resolve()
        archive_root.mkdir(parents=True, exist_ok=True)
        archive_path = (archive_root / f"{ts}_{safe_name}").resolve()
        if archive_path.parent != archive_root:
            raise ValueError("archive path escaped root")
        archive_path.write_bytes(blob)
        archive_rel_path = str(
            archive_path.relative_to(archive_path.parents[3])
        ).replace("\\", "/")
    except Exception as e:
        # Archival failure should NOT break the extraction response —
        # the user's plan can still proceed with the text in memory.
        logger.warning(f"upload archive failed for {filename}: {e}")

    logger.info(
        f"extracted {len(text)} chars from {filename} (format={fmt}) "
        f"for {getattr(g, 'user_id', '?')[:24]}… "
        f"archived={archive_rel_path or 'NO'}"
    )
    return jsonify({"success": True, "data": {
        "text": text,
        "filename": filename,
        "format": fmt,
        "length": len(text),
        # Path is informational — frontend doesn't use it, but it
        # surfaces in the debug logs / API consumer logs.
        "archive_path": archive_rel_path,
    }})


@project_bp.route('/extract-url', methods=['POST'])
@login_required
def project_extract_url():
    """Extract readable text from a public URL, X/Tweet, or Polymarket event (SSRF-safe)."""
    inv_guard = require_invite_or_403()
    if inv_guard is not None:
        return inv_guard
    rl = enforce_rate_limit("extract_url", limit=20, window_sec=60, by="user_and_ip")
    if rl is not None:
        return rl

    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"success": False, "error": "invalid JSON body"}), 400
    url = body.get("url")
    if not isinstance(url, str) or not url.strip():
        return jsonify({"success": False, "error": "url is required"}), 400

    from ..services.url_extractor import extract_url_content
    try:
        result = extract_url_content(url)
    except ValueError as e:
        return jsonify({"success": False, "error": str(e)}), 400
    except RuntimeError as e:
        return jsonify({"success": False, "error": str(e)}), 502
    return jsonify({"success": True, "data": result})


@project_bp.route('/<run_id>/status', methods=['GET'])
@login_required
def project_status(run_id: str):
    """
    Poll a pipeline run's current progress.

    Returns the full status dict, including stage name, 0..100 progress,
    current message, and (when completed) project_id + report_id.
    """
    status = _read_status(run_id)
    if not status:
        return jsonify({"success": False, "error": "run not found"}), 404
    return jsonify({"success": True, "data": status})


@project_bp.route('/<project_id>/share', methods=['POST'])
@login_required
def project_share_mint(project_id: str):
    """Create-or-rotate a read-only share token for a completed project.

    Authn: owner only — any user can mint a token for THEIR projects,
    not anyone else's. (Anonymous-owned projects can't be shared.)

    Returns the full URL the user should copy. The frontend turns this
    into a clipboard write + a "share modal" with a Revoke option.
    Calling twice rotates the token, invalidating any old link.
    """
    import os
    import secrets
    from ..db import session_scope
    from ..models_db import Project
    try:
        with session_scope() as s:
            p = s.get(Project, project_id)
            if p is None:
                return jsonify({"success": False, "error": "project not found"}), 404
            if p.owner_id != g.user_id:
                return jsonify({"success": False, "error": "not your project"}), 403
            if p.status != "completed":
                return jsonify({
                    "success": False,
                    "error": "only completed projects can be shared",
                    "code": "not_completed",
                }), 409
            # 32 random bytes = ~43 url-safe chars. Plenty of entropy
            # against brute force; even if someone scrapes a token
            # they can only read THIS one report.
            token = secrets.token_urlsafe(32)
            p.share_token = token
        base = os.environ.get("APP_BASE_URL", "").strip().rstrip("/") \
            or "http://localhost:5173"
        # `project=` lives in the hash (not the query) so the existing
        # hash-routing in main.js picks it up; the token sits in the
        # query so it survives clipboard pastes that strip fragments.
        # Route shared links into the Studio workbench view (not the legacy
        # #report page). Older #report links still resolve — main.js's
        # share boot routes any shared link to Studio regardless of hash.
        share_url = f"{base}/?share={token}#studio?project={project_id}"
        return jsonify({"success": True, "data": {
            "token": token,
            "url": share_url,
            "project_id": project_id,
        }})
    except Exception as e:
        logger.error(f"share mint failed: {e}", exc_info=True)
        return jsonify({"success": False, "error": str(e)}), 500


@project_bp.route('/<project_id>/share', methods=['DELETE'])
@login_required
def project_share_revoke(project_id: str):
    """Revoke a previously-minted share token. Any old link 404s after
    this call (the token clears, lookup misses)."""
    from ..db import session_scope
    from ..models_db import Project
    try:
        with session_scope() as s:
            p = s.get(Project, project_id)
            if p is None:
                return jsonify({"success": False, "error": "project not found"}), 404
            if p.owner_id != g.user_id:
                return jsonify({"success": False, "error": "not your project"}), 403
            p.share_token = None
        return jsonify({"success": True, "data": {"project_id": project_id}})
    except Exception as e:
        logger.error(f"share revoke failed: {e}", exc_info=True)
        return jsonify({"success": False, "error": str(e)}), 500


@project_bp.route('/<project_id>/legacy-token', methods=['GET'])
def project_legacy_token(project_id: str):
    """Hand out a project's share token to an UNAUTHENTICATED caller — but
    only for the closed set of projects flagged `legacy_public`.

    Why this exists
    ---------------
    Completion emails sent before the share-token change link to
    `/#studio?project=<id>`, which requires a Privy sign-in. That sign-in
    cannot finish inside a mail client's in-app browser: the PKCE verifier
    is held in sessionStorage and does not survive the hand-off to the
    system browser, so the callback throws and the app re-opens the login
    modal. Those messages are already delivered and cannot be edited, so
    the only way their links open at all is to let the project id alone
    authorise the read.

    What it deliberately does NOT do
    --------------------------------
    * It does not work for any project without `legacy_public` — new runs
      carry a real token in the email and must never fall back to this.
    * It does not work for a project that is not `completed`.
    * It mints nothing. If a flagged project somehow has no token, the
      answer is "no", not "here is a fresh one" — this endpoint is not an
      unauthenticated token factory.

    Turning the flag off (per project, or `UPDATE projects SET
    legacy_public = false`) makes those links stop opening again.
    """
    from ..db import session_scope
    from ..models_db import Project
    try:
        with session_scope() as s:
            p = s.get(Project, project_id)
            # One shape of "no" for every rejection: a caller probing ids
            # should not be able to tell "exists but not public" from
            # "does not exist".
            if (p is None or not p.legacy_public
                    or p.status != "completed" or not p.share_token):
                return jsonify({"success": False, "error": "not available"}), 404
            return jsonify({"success": True, "data": {"token": p.share_token}})
    except Exception as e:
        logger.error(f"legacy token lookup failed: {e}", exc_info=True)
        return jsonify({"success": False, "error": "not available"}), 404


@project_bp.route('/<project_id>/share', methods=['GET'])
@login_required
def project_share_get(project_id: str):
    """Fetch the current share state — whether a token exists, and the
    full URL if so. Used by the Report page when first opening the
    Share modal so users see existing links instead of getting a fresh
    token on every click."""
    import os
    from ..db import session_scope
    from ..models_db import Project
    try:
        with session_scope() as s:
            p = s.get(Project, project_id)
            if p is None:
                return jsonify({"success": False, "error": "project not found"}), 404
            if p.owner_id != g.user_id:
                return jsonify({"success": False, "error": "not your project"}), 403
            token = p.share_token
        if not token:
            return jsonify({"success": True, "data": {"shared": False}})
        base = os.environ.get("APP_BASE_URL", "").strip().rstrip("/") \
            or "http://localhost:5173"
        return jsonify({"success": True, "data": {
            "shared": True,
            "token": token,
            "url": f"{base}/?share={token}#studio?project={project_id}",
        }})
    except Exception as e:
        logger.error(f"share get failed: {e}", exc_info=True)
        return jsonify({"success": False, "error": str(e)}), 500


def _accept_share_or_login():
    """Backward-compatible wrapper around auth.resolve_share_token_project_id."""
    return resolve_share_token_project_id()


@project_bp.route('/<project_id>/data', methods=['GET'])
def project_data(project_id: str):
    """
    Fetch the assembled result bundle for a completed project.

    Reads the snapshot JSON files from uploads/projects/<id>/, runs them
    through the chart_aggregator + data_adapter services, and returns a
    fully frontend-ready bundle keyed by screen:

        {
            project_id, requirement,
            agents:     { entityTypes, agentCategories, behaviorChain, kgLogMessages, graphData },
            simulation: { simulationPosts, metricsTimeline, metricsBaseline, chatResponses },
            analytics:  { heatmap, gdp, industry, flow, sentiment },
            report:     { title, abstract, sections, references, risks, ... },
            raw:        { ... pointers to file names if the frontend needs originals }
        }
    """
    guard = verify_project_access(project_id, allow_share=True, require_owner=True)
    if guard is not None:
        return guard
    d = _project_dir(project_id, create=False)
    if not d.exists() or not any(d.iterdir()):
        return jsonify({"success": False, "error": "project has no data yet"}), 404

    def load_json(name: str):
        p = d / name
        if not p.exists():
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return None

    def load_actions_jsonl() -> list:
        p = d / "04e_actions.jsonl"
        if not p.exists():
            return []
        actions = []
        with open(p, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        actions.append(json.loads(line))
                    except Exception:
                        continue
        return actions

    entities = load_json("02_entities.json")
    graph_data = load_json("02b_graph_data.json")
    profiles = load_json("03d_profiles.json")
    actions = load_actions_jsonl()

    # Fall back to actions.json if the JSONL is missing
    if not actions:
        fallback = load_json("04c_actions.json") or {}
        if isinstance(fallback, dict):
            actions = (
                fallback.get("all_actions")
                or fallback.get("actions")
                or fallback.get("data")
                or []
            )
        elif isinstance(fallback, list):
            actions = fallback

    md_path = d / "05c_report.md"
    report_md = md_path.read_text(encoding="utf-8") if md_path.exists() else ""
    report_json = load_json("05b_report.json") or {}

    project_meta = load_json("01b_project.json") or {}
    # World-model runs don't write 01b_project.json — the question lives on
    # the persisted DAG. Without this fallback restored sessions lost their
    # scenario text (empty Config box, no scenario bubble).
    workflow_dag = load_json("01_workflow_dag.json") or {}
    requirement = (
        project_meta.get("simulation_requirement")
        or project_meta.get("requirement")
        or workflow_dag.get("question")
        or ""
    )
    captured_at = project_meta.get("created_at") or ""
    sim_id = project_meta.get("simulation_id") or ""

    meta = {
        "project_id": project_id,
        "captured_at": captured_at,
        "simulation_id": sim_id,
    }

    # Load scenario-specific chart keywords if the pipeline produced them
    # during Stage 0. If missing, chart_aggregator falls back to the baked
    # Taylor / Singapore defaults.
    custom_keywords = load_json("_keywords.json") or {}

    # Run all the adaptations
    agents_payload = data_adapter.build_agents_payload(
        entities=entities,
        graph_data=graph_data,
        profiles=profiles,
        actions=actions,
        requirement=requirement,
    )
    simulation_payload = data_adapter.build_simulation_payload(
        actions=actions,
        profiles=profiles,
        report_md=report_md,
    )
    # Read user's horizon/confidence from the project metadata if the
    # workflow saved it (new DAG path does); fall back to defaults so
    # legacy projects don't break. (workflow_dag loaded above.)
    project_time_horizon = (
        project_meta.get("time_horizon")
        or workflow_dag.get("time_horizon")
        or "4w"
    )
    project_confidence = (
        project_meta.get("confidence_level")
        or workflow_dag.get("confidence_level")
        or 80
    )
    project_scenario_mode = (
        project_meta.get("scenario_mode")
        or workflow_dag.get("scenario_mode")
        or Config.DEFAULT_SCENARIO_MODE
    )
    # Confirmed decision-core hierarchy (Step-0 classification) — flatten its
    # unit + sub-unit names so the department roll-up knows which departments
    # ARE the decision core. Missing / person-level runs → empty list, which
    # makes aggregate_department_positions fall back to "all departments".
    topic_analysis = load_json("00_topic_analysis.json") or {}
    core_depts = []
    for _u in (topic_analysis.get("structure") or []):
        if isinstance(_u, dict):
            if _u.get("name"):
                core_depts.append(str(_u["name"]))
            for _c in (_u.get("children") or []):
                if _c:
                    core_depts.append(str(_c))

    analytics_payload = chart_aggregator.aggregate_all(
        actions,
        custom_keywords=custom_keywords,
        time_horizon=str(project_time_horizon),
        confidence_level=int(project_confidence),
        scenario_mode=str(project_scenario_mode),
        profiles=profiles,
        core_depts=core_depts,
    )
    # Load stepped multi-year world state + deterministic calculation ledger
    # (if present) for P2 Executive Timeline Summary card at top of report.
    world_state_data = load_json("04h_world_state.json")
    ledger_data = None
    try:
        _rep_id = (report_json or {}).get("report_id") if isinstance(report_json, dict) else None
        if _rep_id:
            from ..services.report_agent import ReportManager as _RM
            _lp = Path(_RM._get_report_folder(_rep_id)) / "calculation_ledger.json"
            if _lp.exists():
                ledger_data = json.loads(_lp.read_text(encoding="utf-8"))
    except Exception:
        ledger_data = None

    report_payload = data_adapter.build_report_payload(
        report_md=report_md,
        requirement=requirement,
        meta=meta,
        report_json=report_json,
        world_state=world_state_data if isinstance(world_state_data, dict) else None,
        actions=actions,
        profiles=profiles,
        ledger=ledger_data if isinstance(ledger_data, dict) else None,
        time_horizon=str(project_time_horizon),
    )

    # Expose profile count at the top level so the simulation screen's
    # _loadProject can populate the "agents" stat even on the lite path
    # where agentCategories ends up empty (no entity_extraction → no
    # entities to bucket).
    profile_count = 0
    if isinstance(profiles, dict):
        for k in ("profiles", "agents", "data"):
            if isinstance(profiles.get(k), list):
                profile_count = len(profiles[k])
                break
    elif isinstance(profiles, list):
        profile_count = len(profiles)

    # run_id lets the frontend replay the persisted timeline on project load
    # (right-panel report sections / workflow steps, and rebuilding the full
    # live-run graph beyond the stored Zep entity layer). None when the
    # project predates run_id tracking or the DB is unavailable; the frontend
    # simply skips the replay in that case.
    run_id_for_replay = None
    is_public = False
    views_count = 0
    likes_count = 0
    remix_count = 0
    author_handle = "@loka_user"
    try:
        from ..db import session_scope
        from ..models_db import Project
        with session_scope() as s:
            prow = s.get(Project, project_id)
            if prow is not None:
                run_id_for_replay = prow.run_id
                prow_meta = prow.meta if isinstance(prow.meta, dict) else {}
                is_public = bool(prow_meta.get("is_public") is True)
                views_count = max(0, int(prow_meta.get("views_count") or 0))
                likes_count = max(0, int(prow_meta.get("likes_count") or 0))
                remix_count = max(0, int(prow_meta.get("remix_count") or 0))
                raw_author = prow_meta.get("author_handle")
                if isinstance(raw_author, str) and raw_author.strip():
                    a_str = raw_author.strip()
                    if "@" in a_str[1:]:
                        a_str = "@" + a_str.lstrip("@").split("@", 1)[0]
                    if not a_str.lower().lstrip("@").startswith("did:"):
                        author_handle = a_str if a_str.startswith("@") else f"@{a_str}"
                if request.args.get("count_view", "1") != "0":
                    try:
                        views_count += 1
                        new_meta = dict(prow_meta)
                        new_meta["views_count"] = views_count
                        prow.meta = new_meta
                    except Exception as ve:
                        logger.warning(f"project_data: views_count increment failed for {project_id}: {ve}")
    except Exception as e:
        logger.warning(f"project_data: run_id lookup failed for {project_id}: {e}")

    # (chat history is served by its own endpoints below — kept out of the
    # main bundle so a long Q&A log never bloats the restore payload.)
    # The run's REAL configuration (from the persisted DAG, project meta
    # overriding where present) — restored sessions apply this so the Config
    # tab shows what the run actually used instead of fresh defaults.
    run_config = {
        "agent_count": project_meta.get("agent_count") or workflow_dag.get("agent_count"),
        "max_rounds": project_meta.get("max_rounds") or workflow_dag.get("max_rounds"),
        "time_horizon": project_time_horizon,
        "confidence_level": project_confidence,
        "scenario_mode": project_scenario_mode,
        "economic_models": workflow_dag.get("economic_models") or [],
        "analysis_focus": workflow_dag.get("analysis_focus") or [],
        "audience": workflow_dag.get("audience") or "",
        "perspective": workflow_dag.get("perspective") or "",
        # 经济模拟 / 个人决策 — the frontend picks the report layout from this.
        "sim_kind": workflow_dag.get("sim_kind") or "economic",
    }

    # Personal-decision runs: the engine output (every number in the report),
    # the confirmed profile and the assumptions, for the decision view and for
    # restoring the profile card. Absent on economic runs.
    decision_payload = None
    if run_config["sim_kind"] == "personal":
        decision_payload = {
            "intake": load_json("00_decision_intake.json"),
            "profile": load_json("00_personal_profile.json"),
            "world": load_json("00_self_world.json"),
            "assumptions": load_json("02_decision_assumptions.json"),
            "agents": _slim_agents(load_json("07_life_agents.json")),
            "results": load_json("06_decision.json"),
        }

    # Deterministic V2 verdict bundle (cached to 05f_verdict.json; zero LLM calls)
    v2_verdict = None
    try:
        from ..services.verdict_extractor import ensure_v2_verdict
        from ..services.publication_view import project_view
        v2_verdict = ensure_v2_verdict(
            d,
            project_id,
            report_md=report_md,
            report_payload=report_payload,
            requirement=requirement,
            profiles=profiles,
            actions=actions,
            decision_payload=decision_payload,
        )
        v2_verdict = project_view(v2_verdict)
    except Exception as e:
        logger.warning(f"project_data: v2_verdict extraction failed for {project_id}: {e}")

    return jsonify({
        "success": True,
        "data": {
            "project_id": project_id,
            "run_id": run_id_for_replay,
            "requirement": requirement,
            "config": run_config,
            "agents": agents_payload,
            "simulation": simulation_payload,
            "analytics": analytics_payload,
            "report": report_payload,
            "report_markdown": report_md,
            "profileCount": profile_count,
            "decision": decision_payload,
            "v2_verdict": v2_verdict,
            "is_public": is_public,
            "published": is_public,
            "views": views_count,
            "likes": likes_count,
            "remixes": remix_count,
            "author": author_handle,
            "debate_likes": _read_debate_likes(d),
            "chat_messages": _read_chat_messages(d),
        }
    })


@project_bp.route('/<project_id>/report_md', methods=['GET'])
def project_report_md(project_id: str):
    """Raw markdown report, suitable for download."""
    guard = verify_project_access(project_id, allow_share=True, require_owner=True)
    if guard is not None:
        return guard
    md_path = _project_dir(project_id, create=False) / "05c_report.md"
    if not md_path.exists():
        return jsonify({"success": False, "error": "no report yet"}), 404
    return send_file(md_path, mimetype='text/markdown', as_attachment=False)


@project_bp.route('/<project_id>/trace', methods=['GET'])
def project_trace(project_id: str):
    """Tail the run's observability trace from a byte offset.

    The observatory polls this about once a second while a run is happening.
    Byte offsets rather than page numbers: the reader seeks straight to where
    it left off, so the cost of a poll stays flat as the file grows for half an
    hour. `next` is what the caller sends back as `after`; `done` says the run
    has finished writing, at which point the client can stop polling and the
    same file replays as a finished trace.

    Deliberately NOT server-sent events: this app runs gunicorn with
    `--workers 1 --threads 8`, so every open SSE stream would hold one of the
    eight threads the whole backend has for as long as somebody watched.

    Auth is login-only. The trace carries prompts, which quote the customer's
    uploaded material, so it is not exposed to share-token readers the way the
    report and /data are.
    """
    guard = verify_project_access(project_id, allow_share=False, require_owner=True)
    if guard is not None:
        return guard

    d = _project_dir(project_id, create=False)
    from ..utils import trace as _trace
    if not (d / _trace.TRACE_NAME).exists():
        # No trace is the normal state for every run made before the
        # instrumentation landed. 200 with an empty page, not 404: the client
        # should render "not recorded for this run", not an error.
        return jsonify({"success": True, "events": [], "next": 0,
                        "done": True, "instrumented": False})

    try:
        after = max(0, int(request.args.get('after', 0)))
    except (TypeError, ValueError):
        after = 0
    events, nxt, _ = _trace.read_after(d, after)
    # "Has the run stopped writing?" — the client needs this to stop polling.
    status = {}
    try:
        sp = d / "04d_run_status_detail.json"
        if sp.exists():
            status = json.loads(sp.read_text(encoding="utf-8-sig", errors="replace"))
    except (OSError, ValueError):
        status = {}
    return jsonify({
        "success": True,
        "events": events,
        "next": nxt,
        # A finished run stops the poll loop. `completed_at` is what the run
        # writes when the last node closes.
        "done": bool(status.get("completed_at")) or (d / "05c_report.md").exists(),
        "instrumented": True,
    })


@project_bp.route('/<project_id>/trace/blob', methods=['GET'])
def project_trace_blob(project_id: str):
    """Fetch one string that was too long to inline in an event.

    Events keep a 220-character preview and a (off, len) reference; the full
    prompt or response is fetched only when someone opens that event. That is
    what keeps the once-a-second poll cheap.
    """
    guard = verify_project_access(project_id, allow_share=False, require_owner=True)
    if guard is not None:
        return guard
    try:
        off = max(0, int(request.args.get('off', 0)))
        ln = max(0, int(request.args.get('len', 0)))
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "bad range"}), 400
    from ..utils import trace as _trace
    return jsonify({"success": True,
                    "text": _trace.read_blob(_project_dir(project_id, create=False), off, ln)})


@project_bp.route('/<project_id>/report.pdf', methods=['GET'])
def project_report_pdf(project_id: str):
    """Pre-generated (or lazily generated once) vector PDF of the report.

    The workflow's report node writes 05d_report.pdf at completion; older
    projects get it generated on first download and cached. 503 means the
    server-side renderer is unavailable — the frontend falls back to its
    client-side html2canvas exporter.
    """
    # Same dual auth as /data: share-token readers may download the PDF too.
    guard = verify_project_access(project_id, allow_share=True, require_owner=True)
    if guard is not None:
        return guard
    d = _project_dir(project_id, create=False)
    if not (d / "05c_report.md").exists():
        return jsonify({"success": False, "error": "no report yet"}), 404
    from ..services.report_pdf import ensure_report_pdf, report_pdf_filename
    lang = "en" if request.args.get("lang") == "en" else "zh"
    pdf = ensure_report_pdf(d, lang=lang)
    if not pdf:
        return jsonify({"success": False,
                        "error": "pdf renderer unavailable"}), 503
    return send_file(pdf, mimetype='application/pdf', as_attachment=True,
                     download_name=report_pdf_filename(d, lang=lang))


def _parse_video_request_options(body: dict):
    """Extract optional aspect ('16:9'|'9:16'), sub_lang ('bi'|'zh'|'en'), voice, and bonus_quotes (<=6 dicts)."""
    raw_aspect = body.get("aspect")
    aspect = None
    if isinstance(raw_aspect, str) and raw_aspect.strip() in ("16:9", "9:16"):
        aspect = raw_aspect.strip()

    raw_sub = body.get("sub_lang")
    sub_lang = None
    if isinstance(raw_sub, str) and raw_sub.strip().lower() in ("bi", "zh", "en"):
        sub_lang = raw_sub.strip().lower()

    raw_voice = body.get("voice")
    voice = None
    if isinstance(raw_voice, str) and raw_voice.strip().lower() in ("male_calm", "female_warm", "male_anchor", "female_bright"):
        voice = raw_voice.strip().lower()

    raw_bonus = body.get("bonus_quotes")
    bonus_quotes = None
    if isinstance(raw_bonus, list):
        filtered = [q for q in raw_bonus if isinstance(q, dict)][:6]
        if filtered:
            bonus_quotes = filtered

    return aspect, sub_lang, bonus_quotes, voice


@project_bp.route('/<project_id>/report/video/script', methods=['GET', 'POST'])
def project_report_video_script(project_id: str):
    """Step 1: generate, read, or save an editable storyboard script (~1:30)."""
    guard = verify_project_access(project_id, allow_share=False, require_owner=True)
    if guard is not None:
        return guard
    inv_guard = require_invite_or_403()
    if inv_guard is not None:
        return inv_guard
    if request.method == 'POST':
        rl = enforce_rate_limit("video_script", limit=10, window_sec=60, by="user_and_ip")
        if rl is not None:
            return rl
    d = _project_dir(project_id, create=False)
    if not (d / "05c_report.md").exists():
        return jsonify({"success": False, "error": "no report yet"}), 404
    from ..services.report_video import (
        ensure_script, load_saved_script, rewrite_script, save_script,
    )
    if request.method == 'GET':
        saved = load_saved_script(d)
        return jsonify({"success": True, "data": saved})
    body = request.get_json(silent=True) or {}
    aspect, sub_lang, bonus_quotes, _voice = _parse_video_request_options(body)
    instruction = str(body.get("instruction") or "").strip()
    tone = str(body.get("tone") or "").strip()
    if body.get("action") == "rewrite" or instruction or tone:
        try:
            sb = rewrite_script(
                d,
                instruction=instruction,
                tone=tone,
                aspect=aspect,
                sub_lang=sub_lang,
                bonus_quotes=bonus_quotes,
                storyboard=body.get("storyboard") if isinstance(body.get("storyboard"), dict) else None,
            )
            return jsonify({"success": True, "data": sb})
        except Exception as e:
            return jsonify({"success": False, "error": str(e)[:300]}), 500
    if isinstance(body.get("storyboard"), dict):
        try:
            sb_in = dict(body["storyboard"])
            if aspect is not None:
                sb_in["aspect"] = aspect
            if sub_lang is not None:
                sb_in["sub_lang"] = sub_lang
            if bonus_quotes is not None:
                sb_in["bonus_quotes"] = bonus_quotes
            saved = save_script(d, sb_in)
            return jsonify({"success": True, "data": saved})
        except ValueError as e:
            return jsonify({"success": False, "error": str(e)}), 400
    force = bool(body.get("force")) or request.args.get("force") == "1"
    try:
        sb = ensure_script(
            d,
            force=force,
            aspect=aspect or "16:9",
            sub_lang=sub_lang or "bi",
            bonus_quotes=bonus_quotes,
        )
        return jsonify({"success": True, "data": sb})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)[:300]}), 500


@project_bp.route('/<project_id>/report/video', methods=['POST'])
def project_report_video_start(project_id: str):
    """Step 2: kick off (or return cached/running) async explainer video render from script."""
    guard = verify_project_access(project_id, allow_share=False, require_owner=True)
    if guard is not None:
        return guard
    inv_guard = require_invite_or_403()
    if inv_guard is not None:
        return inv_guard
    rl = enforce_rate_limit("video_start", limit=5, window_sec=60, by="user_and_ip")
    if rl is not None:
        return rl
    d = _project_dir(project_id, create=False)
    if not (d / "05c_report.md").exists():
        return jsonify({"success": False, "error": "no report yet"}), 404
    body = request.get_json(silent=True) or {}
    aspect, sub_lang, bonus_quotes, voice = _parse_video_request_options(body)
    force = bool(body.get("force")) or request.args.get("force") == "1"
    storyboard = body.get("storyboard") if isinstance(body.get("storyboard"), dict) else None
    from ..services.report_video import start_video_job
    try:
        state = start_video_job(
            project_id,
            d,
            force=force,
            storyboard=storyboard,
            aspect=aspect,
            sub_lang=sub_lang,
            voice=voice,
            bonus_quotes=bonus_quotes,
        )
    except ValueError as e:
        return jsonify({"success": False, "error": str(e)}), 400
    if state.get("status") == "error" and state.get("stage") == "Unavailable":
        return jsonify({"success": False, "data": state, "error": state.get("error")}), 503
    return jsonify({"success": True, "data": state})


@project_bp.route('/<project_id>/report/video/status', methods=['GET'])
def project_report_video_status(project_id: str):
    """Poll explainer video generation progress / availability."""
    guard = verify_project_access(project_id, allow_share=True, require_owner=True)
    if guard is not None:
        return guard
    d = _project_dir(project_id, create=False)
    if not (d / "05c_report.md").exists():
        return jsonify({"success": False, "error": "no report yet"}), 404
    from ..services.report_video import get_video_status
    return jsonify({"success": True, "data": get_video_status(project_id, d)})


@project_bp.route('/<project_id>/report.mp4', methods=['GET'])
def project_report_video_file(project_id: str):
    """Stream or download the generated explainer video (05e_report.mp4)."""
    guard = verify_project_access(project_id, allow_share=True, require_owner=True)
    if guard is not None:
        return guard
    d = _project_dir(project_id, create=False)
    from ..services.report_video import VIDEO_FILENAME, report_video_filename
    mp4 = d / VIDEO_FILENAME
    if not mp4.exists():
        return jsonify({"success": False, "error": "video not generated yet"}), 404
    download = request.args.get("download") == "1"
    return send_file(
        mp4,
        mimetype='video/mp4',
        as_attachment=download,
        download_name=report_video_filename(d),
        conditional=True,
    )


@project_bp.route('/<project_id>/social-card/<card_type>.png', methods=['GET'])
def project_social_card_png(project_id: str, card_type: str):
    """Render and serve an editorial social media card PNG (x_summary, x_twodoors, xhs_cover)."""
    guard = verify_project_access(project_id, allow_share=True, require_owner=True)
    if guard is not None:
        return guard
    rl = enforce_rate_limit("social_card", limit=30, window_sec=60, by="ip")
    if rl is not None:
        return rl

    from ..services.social_cards import VALID_CARD_TYPES, render_social_card_png

    ctype = (card_type or "").strip().lower()
    if ctype not in VALID_CARD_TYPES:
        return jsonify({
            "success": False,
            "error": f"invalid card_type '{card_type}', expected one of {', '.join(VALID_CARD_TYPES)}",
        }), 400

    raw_lang = (request.args.get("lang") or "zh").strip().lower()
    lang = "en" if raw_lang == "en" else "zh"
    force = request.args.get("force") == "1"
    download = request.args.get("download") != "0"

    d = _project_dir(project_id, create=False)
    if not d.exists() or not d.is_dir():
        return jsonify({"success": False, "error": "project not found"}), 404

    try:
        png_path = render_social_card_png(
            d,
            project_id,
            ctype,
            lang=lang,
            force=force,
        )
    except ValueError as e:
        return jsonify({"success": False, "error": str(e)}), 400
    except RuntimeError as e:
        logger.warning(f"social_card renderer unavailable for {project_id}/{ctype}: {e}")
        return jsonify({"success": False, "error": str(e)}), 503
    except Exception as e:
        logger.error(f"social_card render failed for {project_id}/{ctype}: {e}", exc_info=True)
        return jsonify({"success": False, "error": "failed to render social card"}), 500

    return send_file(
        png_path,
        mimetype="image/png",
        as_attachment=download,
        download_name=f"loka-{project_id[:12]}-{ctype}-{lang}.png",
    )


# ── Ask-the-model chat history ──────────────────────────────────────────
# The post-report Q&A used to live only in the page's memory and vanished
# on refresh. It persists next to the project's other artifacts as
# chat_history.json: GET replays it on session restore, POST appends one
# question/answer round. Backend-side cap keeps the file bounded.
_CHAT_FILE = "chat_history.json"
_CHAT_MAX_MESSAGES = 100   # = 50 Q&A rounds
_DEBATE_LIKES_FILE = "debate_likes.json"
_DEBATE_LIKES_MAX_KEYS = 200
_DEBATE_LIKES_MAX_KEY_LEN = 80
_DEBATE_LIKES_LOCK = threading.Lock()


def _read_debate_likes(d: Path) -> dict:
    p = d / _DEBATE_LIKES_FILE
    if not p.exists():
        return {}
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        counts = raw.get("counts") if isinstance(raw, dict) else None
        if not isinstance(counts, dict):
            return {}
        return {
            str(k)[:_DEBATE_LIKES_MAX_KEY_LEN]: max(0, int(v))
            for k, v in list(counts.items())[:_DEBATE_LIKES_MAX_KEYS]
            if isinstance(k, str) and k.strip() and isinstance(v, (int, float))
        }
    except Exception:
        return {}


@project_bp.route('/<project_id>/debate-like', methods=['POST'])
def project_debate_like(project_id: str):
    """Persist resonance like counts for roundtable debate messages."""
    guard = verify_project_access(project_id, allow_share=True, require_owner=True)
    if guard is not None:
        return guard
    rl = enforce_rate_limit("debate_like", limit=60, window_sec=60, by="ip")
    if rl is not None:
        return rl

    d = _project_dir(project_id, create=False)
    if not d.exists():
        return jsonify({"success": False, "error": "project not found"}), 404

    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"success": False, "error": "invalid JSON body"}), 400

    raw_key = body.get("key")
    if not isinstance(raw_key, str) or not raw_key.strip():
        return jsonify({"success": False, "error": "key is required"}), 400
    key = raw_key.strip()
    if len(key) > _DEBATE_LIKES_MAX_KEY_LEN:
        return jsonify({
            "success": False,
            "error": f"key exceeds max length of {_DEBATE_LIKES_MAX_KEY_LEN}",
        }), 400

    raw_delta = body.get("delta", 1)
    if raw_delta in (1, "1", None):
        delta = 1
    elif raw_delta in (-1, "-1"):
        delta = -1
    else:
        return jsonify({"success": False, "error": "delta must be 1 or -1"}), 400

    with _DEBATE_LIKES_LOCK:
        counts = _read_debate_likes(d)
        if key not in counts and len(counts) >= _DEBATE_LIKES_MAX_KEYS:
            return jsonify({"success": False, "error": "debate likes key limit reached"}), 400
        new_val = max(0, int(counts.get(key) or 0) + delta)
        counts[key] = new_val
        (d / _DEBATE_LIKES_FILE).write_text(
            json.dumps({"counts": counts}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return jsonify({
        "success": True,
        "data": {
            "key": key,
            "count": new_val,
            "counts": counts,
        },
    })


def _read_chat_messages(d: Path) -> list:
    p = d / _CHAT_FILE
    if not p.exists():
        return []
    try:
        return (json.loads(p.read_text(encoding="utf-8")) or {}).get("messages") or []
    except Exception:
        return []


@project_bp.route('/<project_id>/chat', methods=['GET'])
def get_project_chat(project_id: str):
    # Same dual auth as /data: share-token readers may replay the chat too.
    guard = verify_project_access(project_id, allow_share=True, require_owner=True)
    if guard is not None:
        return guard
    return jsonify({"success": True,
                    "data": {"messages": _read_chat_messages(_project_dir(project_id, create=False))}})


@project_bp.route('/<project_id>/chat', methods=['POST'])
@login_required
def append_project_chat(project_id: str):
    guard = verify_project_access(project_id, allow_share=False, require_owner=True)
    if guard is not None:
        return guard
    inv_guard = require_invite_or_403()
    if inv_guard is not None:
        return inv_guard
    rl = enforce_rate_limit("project_chat", limit=30, window_sec=60, by="user_and_ip")
    if rl is not None:
        return rl
    d = _project_dir(project_id, create=False)
    if not d.exists():
        return jsonify({"success": False, "error": "project not found"}), 404
    body = request.get_json(silent=True) or {}
    question = str(body.get("question") or "").strip()[:4000]
    answer = str(body.get("answer") or "").strip()[:20000]
    if not question or not answer:
        return jsonify({"success": False,
                        "error": "question and answer are required"}), 400
    from datetime import datetime as _dt
    ts = _dt.now().isoformat(timespec="seconds")
    messages = _read_chat_messages(d)
    messages.append({"role": "user", "content": question, "ts": ts})
    messages.append({"role": "assistant", "content": answer, "ts": ts})
    messages = messages[-_CHAT_MAX_MESSAGES:]
    (d / _CHAT_FILE).write_text(
        json.dumps({"messages": messages}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return jsonify({"success": True, "data": {"count": len(messages)}})


@project_bp.route('/<project_id>', methods=['DELETE'])
@login_required
def project_delete(project_id: str):
    """Permanently delete a project the current user owns: the DB row and
    the on-disk artifact directory. Irreversible — the frontend confirms
    before calling. Legacy filesystem-only projects (no DB row) are not
    deletable through the API (they're also not listed)."""
    try:
        from ..db import session_scope
        from ..models_db import Project
        with session_scope() as s:
            row = s.get(Project, project_id)
            if row is None or row.owner_id != g.user_id:
                return jsonify({"success": False,
                                "error": "project not found"}), 404
            s.delete(row)
    except Exception as e:
        logger.warning(f"project_delete DB failed for {project_id}: {e}")
        return jsonify({"success": False, "error": "delete failed"}), 500
    d = _project_dir(project_id, create=False)
    try:
        if d.exists():
            import shutil
            shutil.rmtree(d)
    except Exception as e:
        # DB row is gone (it no longer lists); leftover files are only a
        # disk-space nuisance, not a correctness problem.
        logger.warning(f"project_delete dir removal failed for {project_id}: {e}")
    return jsonify({"success": True, "data": {"project_id": project_id}})


@project_bp.route('/list', methods=['GET'])
@login_required
def project_list():
    """
    Enumerate the current user's projects.

    Returns the list sorted by most-recent first. Each entry contains just
    enough metadata for a "recent projects" UI:
        { project_id, created_at, size_kb, has_report, title?, requirement? }

    Filters by owner_id (current user) using the Postgres `projects` table.
    Falls back to filesystem scan only for projects that haven't been
    indexed yet (legacy/in-flight). The DB is the source of truth.
    """
    # Pull this user's project ids from DB
    try:
        from ..db import session_scope
        from ..models_db import Project
        from sqlalchemy import select
        with session_scope() as s:
            owned_ids = set(
                s.execute(
                    select(Project.id).where(Project.owner_id == g.user_id)
                ).scalars().all()
            )
    except Exception as e:
        logger.warning(f"project_list DB lookup failed: {e}")
        owned_ids = set()

    root = _uploads_dir()
    if not root.exists():
        return jsonify({"success": True, "data": []})

    projects = []
    for entry in root.iterdir():
        # Skip transient _run_<id>/ scratch dirs and status files
        if not entry.is_dir() or entry.name.startswith("_"):
            continue
        # Only include this user's projects (filesystem-only legacy
        # projects are hidden — re-running creates DB-tracked ones).
        if entry.name not in owned_ids:
            continue

        md_path = entry / "05c_report.md"
        proj_meta_path = entry / "01b_project.json"

        title = None
        requirement = None
        if proj_meta_path.exists():
            try:
                meta = json.loads(proj_meta_path.read_text(encoding="utf-8"))
                title = meta.get("name") or meta.get("project_name")
                requirement = (
                    meta.get("simulation_requirement")
                    or meta.get("requirement")
                )
            except Exception:
                pass
        # World-model runs don't write 01b_project.json — the question
        # lives on the persisted DAG (same fallback as /data).
        if not requirement:
            dag_path = entry / "01_workflow_dag.json"
            if dag_path.exists():
                try:
                    requirement = (json.loads(
                        dag_path.read_text(encoding="utf-8")) or {}).get("question")
                except Exception:
                    pass

        # Fallback: pull the first H1 from the report markdown as title
        if not title and md_path.exists():
            try:
                md = md_path.read_text(encoding="utf-8")
                first_line = md.lstrip("#").split("\n", 1)[0].strip()
                if first_line:
                    title = first_line[:80]
            except Exception:
                pass

        try:
            mtime = entry.stat().st_mtime
        except Exception:
            mtime = 0
        # NOTE: no per-project directory size anymore. Computing it walked
        # every file of every project (entry.rglob) — 7-15s per /list call on
        # a Docker bind mount — and nothing in the frontend ever read size_kb.

        projects.append({
            "project_id": entry.name,
            "title": title or entry.name,
            "requirement": (requirement or "")[:200] if requirement else None,
            "created_at": mtime,
            "has_report": md_path.exists(),
        })

    projects.sort(key=lambda p: p["created_at"], reverse=True)
    return jsonify({"success": True, "data": projects})
