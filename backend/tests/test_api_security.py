"""Security regression tests for API authentication, authorization (IDOR),
share-token scoping, error/traceback sanitization, and path-traversal defences."""

import importlib.util
import os
import sys
import types

import pytest

# Ensure backend/ is importable as top-level `app`
_BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)


class _DummyModule(types.ModuleType):
    def __getattr__(self, name):
        cls = type(name, (), {})
        setattr(self, name, cls)
        return cls


def _stub_missing_optional_sdks():
    """Allow importing the Flask app on dev machines that don't have heavy
    runtime SDKs (openai, zep_cloud, fitz) installed outside Docker."""
    for mod_name in (
        "openai",
        "zep_cloud",
        "zep_cloud.client",
        "zep_cloud.types",
        "zep_cloud.external_clients",
        "zep_cloud.external_clients.ontology",
        "fitz",
    ):
        top = mod_name.split(".")[0]
        if mod_name not in sys.modules and (
            top in sys.modules or importlib.util.find_spec(top) is None
        ):
            sys.modules[mod_name] = _DummyModule(mod_name)


@pytest.fixture
def app_ctx(monkeypatch, tmp_path):
    """Create a production-mode Flask app backed by a temporary SQLite DB."""
    _stub_missing_optional_sdks()

    db_file = tmp_path / "sec_test.sqlite3"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("ALLOW_ANON", "0")
    monkeypatch.setenv("ADMIN_TOKEN", "test-admin-secret-token")
    monkeypatch.delenv("EXPOSE_ERROR_DETAILS", raising=False)

    # Reset SQLAlchemy engine singleton so it binds to our temp SQLite DB
    import app.db as db_mod
    monkeypatch.setattr(db_mod, "_engine", None)
    monkeypatch.setattr(db_mod, "_SessionLocal", None)

    import app.utils.auth as auth_mod
    monkeypatch.setattr(auth_mod, "ALLOW_ANON", False)

    from app import create_app

    flask_app = create_app()
    flask_app.config["DEBUG"] = False
    flask_app.config["TESTING"] = False
    flask_app.config["PROPAGATE_EXCEPTIONS"] = False

    # Synthetic 500 endpoints mimicking legacy handlers returning tracebacks
    @flask_app.route("/api/_test_boom_json", methods=["GET"])
    def _test_boom_json():
        from flask import jsonify
        return jsonify({
            "success": False,
            "error": "secret postgres password leaked in error",
            "traceback": "Traceback (most recent call last):\n  File '/app/secret.py'",
        }), 500

    @flask_app.route("/api/_test_boom_exc", methods=["GET"])
    def _test_boom_exc():
        raise RuntimeError("raw unhandled secret exception")

    # Seed two users & two projects in SQLite
    from app.db import session_scope
    from app.models_db import Project, User
    with session_scope() as s:
        s.add(User(id="did:privy:user_a", email="a@example.com"))
        s.add(User(id="did:privy:user_b", email="b@example.com"))
        s.add(Project(
            id="proj_owner_a",
            owner_id="did:privy:user_a",
            title="User A Private Report",
            status="completed",
            share_token="valid_share_token_for_proj_owner_a_12345",
            run_id="run_owner_a",
        ))
        s.add(Project(
            id="proj_owner_b",
            owner_id="did:privy:user_b",
            title="User B Private Report",
            status="completed",
            run_id="run_owner_b",
        ))

    return flask_app


@pytest.fixture
def client(app_ctx):
    return app_ctx.test_client()


@pytest.mark.parametrize(
    "method,path,expected",
    [
        # /api/graph/* — strictly internal/admin
        ("GET", "/api/graph/project/list?limit=200", 403),
        ("GET", "/api/graph/project/proj_123", 403),
        ("DELETE", "/api/graph/project/proj_123", 403),
        ("POST", "/api/graph/ontology/generate", 403),
        ("POST", "/api/graph/build", 403),
        ("GET", "/api/graph/data/graph_123", 403),
        # /api/report/* — strictly internal/admin
        ("GET", "/api/report/list", 403),
        ("POST", "/api/report/generate", 403),
        ("GET", "/api/report/report_123/agent-log", 403),
        ("GET", "/api/report/report_123/download", 403),
        ("DELETE", "/api/report/report_123", 403),
        # /api/simulation/* — writes & sensitive reads are internal/admin
        ("POST", "/api/simulation/create", 403),
        ("POST", "/api/simulation/prepare", 403),
        ("POST", "/api/simulation/prepare/status", 403),
        ("POST", "/api/simulation/start", 403),
        ("POST", "/api/simulation/stop", 403),
        ("GET", "/api/simulation/history?limit=500", 403),
        ("GET", "/api/simulation/sim_123/config", 403),
        ("GET", "/api/simulation/script/run_parallel_simulation.py/download", 403),
        ("POST", "/api/simulation/interview", 403),
        # /api/simulation/* — frontend read routes require project_id + auth
        ("GET", "/api/simulation/list", 400),
        ("GET", "/api/simulation/list?project_id=proj_owner_a", 401),
        ("GET", "/api/simulation/sim_123/actions", 401),
        ("GET", "/api/simulation/sim_123/profiles", 401),
        # /api/chat/* — requires login
        ("POST", "/api/chat", 401),
        ("POST", "/api/chat/stream", 401),
        # /api/panel/* — requires internal/admin
        ("POST", "/api/panel/run", 403),
        # /api/workflow/* — previously missing auth on refine & get
        ("POST", "/api/workflow/refine", 401),
        ("GET", "/api/workflow/wf_123", 401),
        # /api/project/* — report_md was previously unauthenticated
        ("GET", "/api/project/proj_owner_a/report_md", 401),
        ("GET", "/api/project/proj_owner_a/data", 401),
        ("GET", "/api/project/proj_owner_a/trace", 401),
        ("GET", "/api/project/proj_owner_a/report.pdf", 401),
    ],
)
def test_unauthenticated_endpoints_blocked(client, method, path, expected):
    resp = client.open(path, method=method, json={} if method == "POST" else None)
    assert resp.status_code == expected, (
        f"{method} {path} returned {resp.status_code}: {resp.get_data(as_text=True)}"
    )


def test_internal_secret_allows_internal_endpoints(client):
    from app.utils.auth import internal_auth_headers

    headers = internal_auth_headers()
    r1 = client.get("/api/graph/project/list?limit=1", headers=headers)
    assert r1.status_code == 200
    r2 = client.get("/api/simulation/list?limit=1", headers=headers)
    assert r2.status_code == 200
    r3 = client.get("/api/report/list?limit=1", headers=headers)
    assert r3.status_code == 200


def test_admin_token_allows_internal_and_panel_endpoints(client):
    headers = {"X-Admin-Token": "test-admin-secret-token"}
    r1 = client.get("/api/graph/project/list?limit=1", headers=headers)
    assert r1.status_code == 200
    # Panel rejects missing topic with 400 (proving it passed auth gate)
    r2 = client.post("/api/panel/run", json={}, headers=headers)
    assert r2.status_code == 400


def test_share_token_scoping_and_trace_blocked(client):
    tok = "valid_share_token_for_proj_owner_a_12345"

    # Matching project passes auth (404 because no files on disk in test, NOT 401/403)
    r_ok = client.get(f"/api/project/proj_owner_a/report_md?share={tok}")
    assert r_ok.status_code == 404

    r_sim_ok = client.get(f"/api/simulation/list?project_id=proj_owner_a&share={tok}")
    assert r_sim_ok.status_code == 200

    # Mismatched project must be rejected with 403
    r_bad = client.get(f"/api/project/proj_owner_b/report_md?share={tok}")
    assert r_bad.status_code == 403

    r_sim_bad = client.get(f"/api/simulation/list?project_id=proj_owner_b&share={tok}")
    assert r_sim_bad.status_code == 403

    # /trace is ALWAYS login-only even with a valid share token
    r_trace = client.get(f"/api/project/proj_owner_a/trace?share={tok}")
    assert r_trace.status_code == 401


def test_cross_user_idor_blocked(client, monkeypatch):
    import app.utils.auth as auth_mod

    # Mock Privy verification to authenticate as user_b
    monkeypatch.setattr(
        auth_mod,
        "verify_privy_token",
        lambda _tok: {"sub": "did:privy:user_b", "linked_accounts": []},
    )
    headers = {"Authorization": "Bearer fake-valid-jwt-for-user-b"}

    # user_b must NOT access user_a's project or run
    assert client.get("/api/project/proj_owner_a/data", headers=headers).status_code == 403
    assert client.get("/api/project/proj_owner_a/report_md", headers=headers).status_code == 403
    assert client.get("/api/project/proj_owner_a/trace", headers=headers).status_code == 403
    assert client.get("/api/project/proj_owner_a/chat", headers=headers).status_code == 403
    assert client.get("/api/simulation/list?project_id=proj_owner_a", headers=headers).status_code == 403
    assert client.get("/api/workflow/run/run_owner_a/status", headers=headers).status_code == 403

    # user_b CAN access their own project (404 no files yet, not 403)
    assert client.get("/api/project/proj_owner_b/report_md", headers=headers).status_code == 404
    assert client.get("/api/simulation/list?project_id=proj_owner_b", headers=headers).status_code == 200


def test_500_sanitizes_traceback_and_error_details(client):
    r1 = client.get("/api/_test_boom_json")
    assert r1.status_code == 500
    body1 = r1.get_json()
    assert "traceback" not in body1
    assert body1["error"] == "Internal server error"
    assert r1.headers.get("X-Content-Type-Options") == "nosniff"
    assert r1.headers.get("X-Frame-Options") == "DENY"

    r2 = client.get("/api/_test_boom_exc")
    assert r2.status_code == 500
    body2 = r2.get_json()
    assert "traceback" not in body2
    assert body2["error"] == "Internal server error"
    assert "secret" not in r2.get_data(as_text=True)


def test_project_dir_rejects_traversal_and_does_not_mkdir(client):
    from app.api.project import _uploads_dir

    headers = {"X-Admin-Token": "test-admin-secret-token"}
    nonexistent = "proj_nonexistent_probe_xyz987"
    target_dir = _uploads_dir() / nonexistent
    assert not target_dir.exists()

    r = client.get(f"/api/project/{nonexistent}/report_md", headers=headers)
    assert r.status_code == 404
    # Read-only lookup must NOT create an empty directory on disk
    assert not target_dir.exists()
