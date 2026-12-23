"""Tests for Loka World 2.0 Backend Phase 1:
- Deterministic V2 verdict extraction & 05f_verdict.json caching
- Public Plaza feed privacy/security invariants (GET /api/plaza)
- Publish & remix attribution workflow (POST /api/plaza/<id>/publish)
- Public likes counter (POST /api/plaza/<id>/like)
- /api/project/<id>/data?share=<token> v2_verdict + is_public wiring
"""

import importlib.util
import json
import os
import sys
import types
from pathlib import Path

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


def _seed_project_files(proj_dir: Path, *, with_video_script: bool = False):
    proj_dir.mkdir(parents=True, exist_ok=True)

    (proj_dir / "01_workflow_dag.json").write_text(
        json.dumps(
            {
                "question": "If tier-1 cities replace all taxis with Robotaxis overnight, what happens to courier pay?",
                "agent_count": 4,
                "max_rounds": 3,
                "topic_analysis": {
                    "structure": [
                        {
                            "name": "Municipal Transport Bureau",
                            "mandate": "Regulates taxi medallions and autonomous fleet permits.",
                            "children": ["Licensing Division"],
                        }
                    ]
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    (proj_dir / "00_world.json").write_text(
        json.dumps(
            {
                "summary": "Overnight Robotaxi rollout displaces taxi drivers into food delivery, driving a -31% drop in courier hourly pay.",
                "domains": ["Autonomous Mobility", "AI", "Urban Labor Market"],
                "nodes": [
                    {
                        "id": "dot",
                        "name": "Municipal Transport Bureau",
                        "kind": "institution",
                        "category": "government",
                        "role": "Sets autonomous vehicle fleet caps and retraining levies.",
                        "authority": 5,
                        "influence": 5,
                        "seats": ["Director of Mobility Regulation"],
                    },
                    {
                        "id": "fleet_ops",
                        "name": "Robotaxi Fleet Operators",
                        "kind": "institution",
                        "category": "corporate",
                        "role": "Deploy autonomous fleets at $0.58/km marginal cost.",
                        "authority": 3,
                        "influence": 5,
                        "seats": ["VP Fleet Operations"],
                    },
                    {
                        "id": "couriers",
                        "name": "Food Delivery Couriers",
                        "kind": "group",
                        "category": "labor",
                        "role": "Absorb displaced drivers flooding delivery apps.",
                        "seats": ["Senior Courier"],
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    (proj_dir / "03d_profiles.json").write_text(
        json.dumps(
            {
                "count": 4,
                "profiles": [
                    {
                        "user_id": 0,
                        "name": "Robotaxi Fleet Operators·Lin Wei",
                        "department": "Robotaxi Fleet Operators",
                        "profession": "VP Fleet Operations",
                        "source_entity_type": "institution",
                        "bio": "Leads autonomous fleet expansion and pricing.",
                    },
                    {
                        "user_id": 1,
                        "name": "Food Delivery Couriers·Ajie",
                        "department": "Food Delivery Couriers",
                        "profession": "Senior Courier",
                        "source_entity_type": "group",
                        "bio": "8-year full-time delivery courier.",
                    },
                    {
                        "user_id": 2,
                        "name": "Municipal Transport Bureau·Prof Zhou",
                        "department": "Municipal Transport Bureau",
                        "profession": "Transport Policy Researcher",
                        "source_entity_type": "institution",
                        "bio": "Studies second-order labor market shocks.",
                    },
                    {
                        "user_id": 3,
                        "name": "Displaced Taxi Drivers·Driver Chen",
                        "department": "Displaced Taxi Drivers",
                        "profession": "Veteran Taxi Driver",
                        "source_entity_type": "group",
                        "bio": "Switched to delivery platforms after taxi revenue fell.",
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    actions = [
        {
            "action_type": "CREATE_POST",
            "agent_id": -1,
            "agent_name": "system",
            "round_num": 1,
            "action_args": {"post_id": 99, "content": "[SYSTEM] Simulation round 1 started."},
        },
        {
            "action_type": "CREATE_POST",
            "agent_id": 0,
            "agent_name": "Robotaxi Fleet Operators·Lin Wei",
            "round_num": 1,
            "action_args": {
                "post_id": 1,
                "content": "Marginal cost dropped to $0.58/km and fleet margins grew +29% with strong positive expansion in night-time mobility orders.",
            },
        },
        {
            "action_type": "QUOTE_POST",
            "agent_id": 1,
            "agent_name": "Food Delivery Couriers·Ajie",
            "round_num": 2,
            "action_args": {
                "new_post_id": 2,
                "quoted_id": 1,
                "original_content": "Marginal cost dropped...",
                "quote_content": "I oppose this unchecked rollout — I didn't get hit by a Robotaxi, I got hit by displaced drivers. Hourly pay dropped -31% and peak orders are squeezed badly.",
            },
        },
        {
            "action_type": "LIKE_POST",
            "agent_id": 3,
            "agent_name": "Displaced Taxi Drivers·Driver Chen",
            "round_num": 2,
            "action_args": {"post_id": 2},
        },
        {
            "action_type": "LIKE_POST",
            "agent_id": 2,
            "agent_name": "Municipal Transport Bureau·Prof Zhou",
            "round_num": 2,
            "action_args": {"post_id": 2},
        },
        {
            "action_type": "CREATE_COMMENT",
            "agent_id": 2,
            "agent_name": "Municipal Transport Bureau·Prof Zhou",
            "round_num": 3,
            "action_args": {
                "comment_id": 3,
                "content": "Both mobility efficiency and labor transition matter; a per-kilometer retraining levy balances innovation with workforce stability.",
            },
        },
        {
            "action_type": "DO_NOTHING",
            "agent_id": 3,
            "agent_name": "Displaced Taxi Drivers·Driver Chen",
            "round_num": 3,
            "action_args": {},
        },
    ]
    (proj_dir / "04e_actions.jsonl").write_text(
        "\n".join(json.dumps(a, ensure_ascii=False) for a in actions),
        encoding="utf-8",
    )

    report_md = """# Overnight Robotaxi Rollout: Second-Order Shock Hits Delivery Couriers

> Multi-agent simulation finds courier hourly pay drops -31% within 90 days as 64% of displaced taxi drivers flood delivery platforms.

## Executive Summary

The primary casualty of an overnight Robotaxi replacement is not legacy taxi fleets alone, but food delivery couriers whose hourly pay drops **-31%** as delivery supply surges **+38%**.

[[exhibit]]
{"type":"comparison","title":"Core 12-Month Impact Metrics","unit":"%","series":[{"label":"Courier Hourly Pay","value":-31},{"label":"Delivery Supply Surge","value":38},{"label":"Robotaxi Fleet Margin","value":29},{"label":"Taxi Driver Retention","value":-64}]}
[[/exhibit]]

## Transmission Mechanism

64% of displaced taxi drivers register on delivery apps within 90 days because switching friction is lowest. Dynamic dispatch algorithms cut per-order payouts once courier supply rises +38%.

## Policy Thresholds

A $0.15/km transition levy or capping quarterly fleet rollout at 15% narrows the courier hourly pay decline from -31% to -11%.
"""
    (proj_dir / "05c_report.md").write_text(report_md, encoding="utf-8")

    if with_video_script:
        (proj_dir / "05e_video_script.json").write_text(
            json.dumps(
                {
                    "title": "Robotaxi Second-Order Shock",
                    "scenes": [
                        {"title": "Scene 1 Hook", "sub": "Sub 1", "cap": "Narration 1", "dur": 9},
                        {"title": "Scene 2 Metric", "sub": "Sub 2", "cap": "Narration 2", "dur": 11},
                        {"title": "Scene 3 Quote", "sub": "Sub 3", "cap": "Narration 3", "dur": 10},
                        {"title": "Scene 4 Remix", "sub": "Sub 4", "cap": "Narration 4", "dur": 8},
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )


@pytest.fixture
def app_ctx(monkeypatch, tmp_path):
    """Create a production-mode Flask app backed by a temporary SQLite DB and temp projects dir."""
    _stub_missing_optional_sdks()

    db_file = tmp_path / "v2_test.sqlite3"
    uploads_projects = tmp_path / "uploads" / "projects"
    uploads_projects.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("ALLOW_ANON", "0")
    monkeypatch.setenv("ADMIN_TOKEN", "test-admin-secret-token")
    monkeypatch.delenv("INVITE_CODES", raising=False)
    monkeypatch.delenv("EXPOSE_ERROR_DETAILS", raising=False)

    import app.db as db_mod
    monkeypatch.setattr(db_mod, "_engine", None)
    monkeypatch.setattr(db_mod, "_SessionLocal", None)

    import app.utils.auth as auth_mod
    monkeypatch.setattr(auth_mod, "ALLOW_ANON", False)

    import app.utils.rate_limit as rl_mod
    rl_mod.reset_rate_limits()

    from app import create_app
    flask_app = create_app()
    flask_app.config["DEBUG"] = False
    flask_app.config["TESTING"] = False
    flask_app.config["PROPAGATE_EXCEPTIONS"] = False

    # Redirect project directory helpers to temp dir so tests never touch real repo uploads
    import app.api.project as project_api
    import app.api.plaza as plaza_api

    monkeypatch.setattr(project_api, "_uploads_dir", lambda: uploads_projects)

    def _tmp_safe_project_dir(pid: str):
        pid = (pid or "").strip()
        if not pid or "/" in pid or "\\" in pid or ".." in pid:
            return None
        d = (uploads_projects / pid).resolve()
        if d.parent != uploads_projects.resolve():
            return None
        return d

    monkeypatch.setattr(plaza_api, "_safe_project_dir", _tmp_safe_project_dir)

    # Seed project directories on disk
    _seed_project_files(uploads_projects / "proj_public_1")
    _seed_project_files(uploads_projects / "proj_private_shared")
    _seed_project_files(uploads_projects / "proj_owner_a_ready")
    _seed_project_files(uploads_projects / "proj_owner_b_remix")

    from app.db import session_scope
    from app.models_db import Project, User

    with session_scope() as s:
        s.add(User(id="did:privy:user_a", email="alice-secret@example.com"))
        s.add(User(id="did:privy:user_b", email="bob-secret@example.com"))

        # 1. Explicitly public completed project
        s.add(Project(
            id="proj_public_1",
            owner_id="did:privy:user_a",
            title="Public Robotaxi Study",
            scenario="Overnight Robotaxi rollout impact on urban delivery couriers.",
            status="completed",
            share_token="tok_public_1_abcdefghijklmnopqrstuvwxyz",
            meta={"is_public": True, "category": "tech", "likes_count": 3, "remix_count": 1},
        ))

        # 2. Private completed project WITH a share_token (must NEVER appear in Plaza!)
        s.add(Project(
            id="proj_private_shared",
            owner_id="did:privy:user_a",
            title="CONFIDENTIAL M&A Memo",
            scenario="Secret internal prompt that must never leak to Plaza.",
            status="completed",
            share_token="tok_private_shared_abcdefghijklmnopqrstuv",
            meta={"is_public": False},
        ))

        # 3. Private completed project with NO meta (must NEVER appear in Plaza!)
        s.add(Project(
            id="proj_owner_a_ready",
            owner_id="did:privy:user_a",
            title="User A Draft To Publish",
            scenario="Testing publish workflow from User A.",
            status="completed",
            share_token=None,
            meta=None,
        ))

        # 4. Running project marked is_public=True (must NEVER appear in Plaza until completed!)
        s.add(Project(
            id="proj_running_1",
            owner_id="did:privy:user_a",
            title="Still Running Project",
            scenario="Running scenario",
            status="running",
            meta={"is_public": True},
        ))

        # 5. User B completed project for remix test
        s.add(Project(
            id="proj_owner_b_remix",
            owner_id="did:privy:user_b",
            title="User B Remix Study",
            scenario="Remix of Robotaxi with 15% levy.",
            status="completed",
            share_token=None,
            meta=None,
        ))

    return flask_app, uploads_projects


@pytest.fixture
def client(app_ctx):
    flask_app, _ = app_ctx
    return flask_app.test_client()


def test_verdict_extractor_generates_v2_schema_and_caches(tmp_path):
    _stub_missing_optional_sdks()
    from app.services.verdict_extractor import CACHE_FILENAME, ensure_v2_verdict

    pdir = tmp_path / "proj_extract_1"
    _seed_project_files(pdir)

    verdict = ensure_v2_verdict(pdir, "proj_extract_1")

    assert verdict["id"] == "proj_extract_1"
    assert verdict["isReal"] is True
    assert verdict["cat"] in ("macro", "tech", "career", "finance", "creator")
    assert "Robotaxi" in verdict["title"]
    assert verdict["stat"] == "-31%"
    assert verdict["neg"] is True
    assert len(verdict["sub"]) > 20
    assert verdict["agents"] == 4
    assert verdict["rounds"] == 3

    # Bars
    assert 3 <= len(verdict["bars"]) <= 4
    for b in verdict["bars"]:
        assert set(b.keys()) == {"label", "val", "pct", "tone"}
        assert b["tone"] in ("neg", "pos", "neu")
        assert 15 <= b["pct"] <= 95

    # Institutions & Cohorts
    assert len(verdict["inst"]) >= 2
    for inst in verdict["inst"]:
        assert set(inst.keys()) == {"name", "role", "tag", "detail"}
    assert len(verdict["cohorts"]) >= 1
    for coh in verdict["cohorts"]:
        assert set(coh.keys()) == {"name", "count", "tag", "detail"}
        assert isinstance(coh["count"], int)

    # Quotes & Debate (system post & DO_NOTHING excluded; likes tallied)
    assert len(verdict["debate"]) == 3
    assert all("system" not in m["agent"].lower() for m in verdict["debate"])
    ajie_msgs = [m for m in verdict["debate"] if m["agent"] == "Ajie"]
    assert len(ajie_msgs) == 1
    assert ajie_msgs[0]["likes"] == 2
    assert ajie_msgs[0]["stance"] == "oppose"

    assert 3 <= len(verdict["quotes"]) <= 5
    for q in verdict["quotes"]:
        assert set(q.keys()) == {"role", "name", "stance", "text"}
        assert q["stance"] in ("oppose", "support", "neutral")

    # Replay
    assert isinstance(verdict["replay"], dict)
    assert len(verdict["replay"]["agents"]) == 4
    assert len(verdict["replay"]["rounds"]) == 3

    # Scenes & Copy
    assert len(verdict["scenes"]) == 4
    for sc in verdict["scenes"]:
        assert set(sc.keys()) == {"title", "sub", "cap", "dur"}
    assert set(verdict["copy"].keys()) == {"x", "xhs", "li"}
    assert "-31%" in verdict["copy"]["x"]

    # Cache file written and reused on subsequent calls
    cache_path = pdir / CACHE_FILENAME
    assert cache_path.exists()
    cached_obj = json.loads(cache_path.read_text(encoding="utf-8"))
    cached_obj["title"] = "CACHED_SENTINEL_TITLE"
    cache_path.write_text(json.dumps(cached_obj), encoding="utf-8")

    verdict_2 = ensure_v2_verdict(pdir, "proj_extract_1")
    assert verdict_2["title"] == "CACHED_SENTINEL_TITLE"


def test_verdict_extractor_reads_video_script_if_present(tmp_path):
    _stub_missing_optional_sdks()
    from app.services.verdict_extractor import ensure_v2_verdict

    pdir = tmp_path / "proj_extract_vid"
    _seed_project_files(pdir, with_video_script=True)

    verdict = ensure_v2_verdict(pdir, "proj_extract_vid")
    assert [s["title"] for s in verdict["scenes"]] == [
        "Scene 1 Hook",
        "Scene 2 Metric",
        "Scene 3 Quote",
        "Scene 4 Remix",
    ]
    assert verdict["scenes"][0]["dur"] == 9


def test_plaza_list_only_exposes_explicitly_public_completed_projects(client):
    resp = client.get("/api/plaza")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["success"] is True

    items = body["data"]
    ids = [it["id"] for it in items]
    assert ids == ["proj_public_1"]

    item = items[0]
    expected_keys = {
        "id", "title", "scenario", "category", "created_at", "share_token",
        "stat", "neg", "sub", "bars", "agents", "rounds", "likes",
        "remixes", "remixed_from", "views", "author", "scope", "due",
        "seed", "slots", "compare", "video_ready",
    }
    assert expected_keys.issubset(set(item.keys()))
    assert "owner_id" not in item
    assert "email" not in item
    assert item["stat"] == "-31%"
    assert item["neg"] is True
    assert item["agents"] == 4
    assert item["rounds"] == 3
    assert item["likes"] == 3
    assert item["remixes"] == 1
    assert item["share_token"] == "tok_public_1_abcdefghijklmnopqrstuvwxyz"

    # Privacy guarantee: no owner_id, email, private titles, or paths leaked anywhere
    raw = resp.get_data(as_text=True)
    assert "did:privy:" not in raw
    assert "alice-secret@example.com" not in raw
    assert "bob-secret@example.com" not in raw
    assert "CONFIDENTIAL M&A Memo" not in raw
    assert "proj_private_shared" not in raw
    assert "proj_running_1" not in raw
    assert "uploads" not in raw

    # Category filtering works
    r_match = client.get("/api/plaza?category=tech&limit=10")
    assert r_match.status_code == 200
    assert [i["id"] for i in r_match.get_json()["data"]] == ["proj_public_1"]

    r_miss = client.get("/api/plaza?category=creator")
    assert r_miss.status_code == 200
    assert r_miss.get_json()["data"] == []


def test_plaza_filters_out_unrated_and_historical_warning_cards_but_keeps_share_link(app_ctx):
    flask_app, uploads = app_ctx
    client = flask_app.test_client()
    from app.db import session_scope
    from app.models_db import Project

    # 1. Seed a v3 insufficient ("待验证") public project
    p_insuff = uploads / "proj_unrated_v3"
    p_insuff.mkdir(parents=True, exist_ok=True)
    (p_insuff / "05f_verdict.json").write_text(json.dumps({
        "id": "proj_unrated_v3", "version": 2, "content_version": 3, "isReal": True,
        "title": "旧版数据不足案例", "stat": "待验证",
        "metric": {"status": "insufficient", "tier": "qualitative", "kind": "amount"},
        "zh": {"title": "旧版数据不足案例", "stat": "待验证"},
        "en": {"title": "Old insufficient case", "stat": "Unrated"},
    }, ensure_ascii=False), encoding="utf-8")

    # 2. Seed a legacy negative-probability (historical_warning) public project
    p_hist = uploads / "proj_hist_warn"
    p_hist.mkdir(parents=True, exist_ok=True)
    (p_hist / "05f_verdict.json").write_text(json.dumps({
        "id": "proj_hist_warn", "version": 2, "isReal": True,
        "title": "副业胜率 -26%", "stat": "-26%",
        "zh": {"title": "副业胜率 -26%", "stat": "-26%"},
        "en": {"title": "Side hustle win rate", "stat": "-26%"},
    }, ensure_ascii=False), encoding="utf-8")

    with session_scope() as s:
        s.add(Project(
            id="proj_unrated_v3", owner_id="did:privy:user_a",
            title="旧版数据不足案例", scenario="insufficient test", status="completed",
            share_token="tok_unrated_v3_abcdefghijklmnopqrstuvwxyz",
            meta={"is_public": True, "category": "personal"},
        ))
        s.add(Project(
            id="proj_hist_warn", owner_id="did:privy:user_a",
            title="副业胜率 -26%", scenario="historical warning test", status="completed",
            share_token="tok_hist_warn_abcdefghijklmnopqrstuvwxyz",
            meta={"is_public": True, "category": "personal"},
        ))

    # Both hidden from public /api/plaza and /api/plaza/activity
    plaza_ids = [i["id"] for i in client.get("/api/plaza").get_json()["data"]]
    assert "proj_public_1" in plaza_ids
    assert "proj_unrated_v3" not in plaza_ids
    assert "proj_hist_warn" not in plaza_ids

    act_ids = [i["project_id"] for i in client.get("/api/plaza/activity").get_json()["data"]["items"]]
    assert "proj_unrated_v3" not in act_ids
    assert "proj_hist_warn" not in act_ids

    # Direct share link STILL works (historical data preserved)
    r_share = client.get("/api/project/proj_unrated_v3/data?share=tok_unrated_v3_abcdefghijklmnopqrstuvwxyz")
    assert r_share.status_code == 200
    assert r_share.get_json()["data"]["v2_verdict"]["stat"] == "待验证"


def test_plaza_video_duration_requires_rendered_mp4_and_valid_metadata(client, app_ctx):
    folder = app_ctx[1] / "proj_public_1"
    meta = folder / "05e_report_video.json"
    meta.write_text(json.dumps({"duration_s": 73.4, "path": "private-file"}), encoding="utf-8")
    def preview():
        return client.get("/api/plaza").get_json()["data"][0]
    assert "video_duration_s" not in preview()
    (folder / "05e_report.mp4").touch()
    item = preview()
    assert item["video_duration_s"] == 73.4 and "private-file" not in json.dumps(item)
    meta.write_text("invalid", encoding="utf-8")
    assert "video_duration_s" not in preview()


def test_plaza_publish_auth_invite_ownership_and_remix(client, monkeypatch):
    import app.utils.auth as auth_mod

    monkeypatch.setenv("INVITE_CODES", "LOKA-PLAZA-2026")

    # 1. Unauthenticated -> 401
    r_unauth = client.post("/api/plaza/proj_owner_a_ready/publish", json={"is_public": True})
    assert r_unauth.status_code == 401

    # Authenticate as user_a (not yet invited) -> 403 invite_required
    monkeypatch.setattr(
        auth_mod,
        "verify_privy_token",
        lambda tok: {"sub": "did:privy:user_a" if tok == "jwt-a" else "did:privy:user_b", "linked_accounts": []},
    )
    headers_a = {"Authorization": "Bearer jwt-a"}
    headers_b = {"Authorization": "Bearer jwt-b"}

    r_no_inv = client.post("/api/plaza/proj_owner_a_ready/publish", json={"is_public": True}, headers=headers_a)
    assert r_no_inv.status_code == 403
    assert r_no_inv.get_json()["code"] == "invite_required"

    # Redeem invite for user_a and user_b (use two distinct codes)
    monkeypatch.setenv("INVITE_CODES", "LOKA-PLAZA-A,LOKA-PLAZA-B")
    assert client.post("/api/auth/check-invite", json={"code": "LOKA-PLAZA-A"}, headers=headers_a).status_code == 200
    assert client.post("/api/auth/check-invite", json={"code": "LOKA-PLAZA-B"}, headers=headers_b).status_code == 200

    # 2. Cross-user publish attempt (user_b tries to publish user_a's project) -> 403
    r_idor = client.post("/api/plaza/proj_owner_a_ready/publish", json={"is_public": True}, headers=headers_b)
    assert r_idor.status_code == 403

    # 3. Running project -> 409
    r_run = client.post("/api/plaza/proj_running_1/publish", json={"is_public": True}, headers=headers_a)
    assert r_run.status_code == 409
    assert r_run.get_json()["code"] == "not_completed"

    # 4. Owner publishes completed project -> mints share_token & appears in Plaza
    r_pub = client.post(
        "/api/plaza/proj_owner_a_ready/publish",
        json={"is_public": True, "category": "macro", "slots": {"event": "Robotaxi rollout"}},
        headers=headers_a,
    )
    assert r_pub.status_code == 200
    pub_data = r_pub.get_json()["data"]
    assert pub_data["is_public"] is True
    assert pub_data["share_token"] and len(pub_data["share_token"]) >= 24
    assert pub_data["category"] == "macro"

    plaza_ids = [i["id"] for i in client.get("/api/plaza").get_json()["data"]]
    assert "proj_owner_a_ready" in plaza_ids

    # 5. User B publishes a remix referencing proj_public_1 -> increments proj_public_1 remixes
    r_remix = client.post(
        "/api/plaza/proj_owner_b_remix/publish",
        json={"is_public": True, "category": "tech", "remixed_from": "proj_public_1"},
        headers=headers_b,
    )
    assert r_remix.status_code == 200
    assert r_remix.get_json()["data"]["remixed_from"] == "proj_public_1"

    plaza_after = {i["id"]: i for i in client.get("/api/plaza").get_json()["data"]}
    assert plaza_after["proj_public_1"]["remixes"] == 2
    assert plaza_after["proj_owner_b_remix"]["remixed_from"] == "proj_public_1"

    # 6. Unpublish removes project from Plaza
    r_unpub = client.post(
        "/api/plaza/proj_owner_a_ready/publish",
        json={"is_public": False},
        headers=headers_a,
    )
    assert r_unpub.status_code == 200
    plaza_ids_after = [i["id"] for i in client.get("/api/plaza").get_json()["data"]]
    assert "proj_owner_a_ready" not in plaza_ids_after


def test_plaza_like_only_works_on_public_projects_and_clamps_zero(client):
    # Private project -> 404 (no existence leak)
    assert client.post("/api/plaza/proj_private_shared/like", json={"delta": 1}).status_code == 404
    # Running project -> 404
    assert client.post("/api/plaza/proj_running_1/like", json={"delta": 1}).status_code == 404
    # Non-existent project -> 404
    assert client.post("/api/plaza/proj_does_not_exist/like", json={"delta": 1}).status_code == 404

    # Public project starts at 3 likes
    r1 = client.post("/api/plaza/proj_public_1/like", json={"delta": 1})
    assert r1.status_code == 200
    assert r1.get_json()["data"] == {"project_id": "proj_public_1", "likes": 4}

    # Decrement repeatedly -> clamps at 0
    for expected in (3, 2, 1, 0, 0):
        rd = client.post("/api/plaza/proj_public_1/like", json={"delta": -1})
        assert rd.status_code == 200
        assert rd.get_json()["data"]["likes"] == expected


def test_project_data_share_includes_v2_verdict_and_is_public(client):
    tok = "tok_public_1_abcdefghijklmnopqrstuvwxyz"
    r = client.get(f"/api/project/proj_public_1/data?share={tok}")
    assert r.status_code == 200
    body = r.get_json()
    assert body["success"] is True

    data = body["data"]
    assert data["is_public"] is True
    assert isinstance(data["v2_verdict"], dict)
    assert data["v2_verdict"]["id"] == "proj_public_1"
    assert data["v2_verdict"]["isReal"] is True
    assert data["v2_verdict"]["stat"] == "-31%"
    assert data["v2_verdict"]["neg"] is True
    assert len(data["v2_verdict"]["bars"]) >= 3
    assert len(data["v2_verdict"]["scenes"]) == 4

    # Private shared project still works via share token, with is_public == False
    tok_priv = "tok_private_shared_abcdefghijklmnopqrstuv"
    r_priv = client.get(f"/api/project/proj_private_shared/data?share={tok_priv}")
    assert r_priv.status_code == 200
    assert r_priv.get_json()["data"]["is_public"] is False
    assert r_priv.get_json()["data"]["published"] is False
    assert isinstance(r_priv.get_json()["data"]["v2_verdict"], dict)


def test_econ_models_io_cge_mc_and_sensitivity():
    _stub_missing_optional_sdks()
    from app.services.econ_models import run_economic_models

    world_spec = {
        "scope": "org",
        "shock_magnitude": -0.30,
        "shock_unit": "%",
        "primary_metric_label": "Hourly Pay",
        "cohorts": [
            {"name": "Taxi Drivers", "weight": 0.38, "exposure": 0.9, "elasticity": 1.1, "adaptation_speed": 0.6},
            {"name": "Food Couriers", "weight": 0.34, "exposure": 0.75, "elasticity": 1.3, "adaptation_speed": 0.4},
            {"name": "Urban Households", "weight": 0.28, "exposure": 0.35, "elasticity": 0.8, "adaptation_speed": 0.8},
        ],
        "plans": [
            {"label": "Plan A: $29 Paywall", "base_return": 1.8, "cost": 0.2, "risk": 0.35, "conversion": 0.22},
            {"label": "Plan B: Free + Templates", "base_return": 1.4, "cost": 0.15, "risk": 0.20, "conversion": 0.40},
            {"label": "Plan C: Enterprise Cohort", "base_return": 2.1, "cost": 0.45, "risk": 0.50, "conversion": 0.15},
        ],
    }
    res = run_economic_models(world_spec, ["io", "cge", "mc"], rounds=6, seed=42)
    assert "io" in res and "cge" in res and "mc" in res
    assert res["io"]["leontief_multiplier"] >= 1.0
    assert res["cge"]["converged"] is True or res["cge"]["iterations"] > 0
    assert res["mc"]["trials"] == 1000
    assert res["mc"]["p10"] <= res["mc"]["p50"] <= res["mc"]["p90"]
    assert len(res["sensitivity_grid"]) == 5
    assert [p["pct"] for p in res["sensitivity_grid"]] == [0, 25, 50, 75, 100]
    assert len(res["round_trajectory"]) == 6


def test_v2_pure_python_pipeline_end_to_end(tmp_path):
    _stub_missing_optional_sdks()
    from app.services.v2_engine import build_v2_world, run_v2_quant_stage, run_v2_agent_simulation
    from app.services.verdict_extractor import generate_v2_verdict_llm, render_v2_report_markdown

    run_dir = tmp_path / "proj_v2_e2e"
    run_dir.mkdir(parents=True, exist_ok=True)
    world = build_v2_world(
        question="If tier-1 taxis turn into Robotaxis overnight, predict courier hourly pay in 12 months",
        scope="world",
        slots={"event": "Robotaxi takeover", "target": "Food couriers", "metric": "hourly pay", "horizon": "12 months"},
        seed_label="Reuters Waymo 250K",
        doc_text="Waymo weekly rides passed 250K.",
        topic_analysis=None,
        economic_models=["io", "cge", "mc"],
        agent_count=50,
        max_rounds=4,
        time_horizon="12m",
        llm_fn=lambda *_: "{}",
    )
    quant = run_v2_quant_stage(world, ["io", "cge", "mc"], max_rounds=4)
    traj = run_v2_agent_simulation(
        run_dir=run_dir,
        question="Robotaxi overnight takeover",
        scope="world",
        world_spec=world,
        quant_result=quant,
        agent_count=50,
        max_rounds=4,
        llm_fn=lambda *_: "{}",
    )
    assert (run_dir / "03d_profiles.json").exists()
    assert (run_dir / "04e_actions.jsonl").exists()
    assert (run_dir / "04c_v2_trajectory.json").exists()

    actions = [
        json.loads(line)
        for line in (run_dir / "04e_actions.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    verdict = generate_v2_verdict_llm(
        project_dir=run_dir,
        project_id="proj_v2_e2e",
        world_spec=world,
        quant_result=quant,
        trajectory=traj,
        actions=actions,
        llm_fn=lambda *_: "{}",
    )
    assert verdict["version"] >= 2
    assert "zh" in verdict and "en" in verdict
    for lang_key in ("zh", "en"):
        loc = verdict[lang_key]
        assert "report6" in loc
        assert 2 <= len(loc["report6"]["sec3_causal"]["steps"]) <= 5
        # No wage baseline was supplied. A policy curve or invented hourly pay
        # would imply a level of evidence this fixture does not contain.
        assert loc["metric"]["status"] == "insufficient"
        assert loc["report6"]["sec5_sensitivity"]["points"] == []
        assert not loc["bars"] and "%" not in loc["stat"]
        assert loc["article"]["sections"]
        assert loc["quotes"] or loc["debates"]
        assert "x" in loc["copy"] and "xhs" in loc["copy"] and "script" in loc["copy"]
    md_zh = render_v2_report_markdown(verdict, lang="zh")
    md_en = render_v2_report_markdown(verdict, lang="en")
    assert len(md_zh) > 200 and len(md_en) > 200


@pytest.mark.parametrize("has_inputs,with_fees", [(False,False), (True,False), (False,True)])
def test_v2_publication_workflow_to_exports(app_ctx, monkeypatch, has_inputs, with_fees):
    """Follow the composer slots through the workflow, cached reads, PDF and both media paths."""
    from app.services import workflow_nodes as nodes, v2_engine, report_pdf
    from app.services.editorial_video_42 import build_42_spec, build_42_storyboard, build_42_html
    from app.services.social_cards import VALID_CARD_TYPES, build_card_html

    flask_app, uploads = app_ctx
    client = flask_app.test_client()
    pid = "proj_public_1"
    directory = uploads / pid
    monkeypatch.setenv("LOKA_V2_ENGINE", "legacy")
    monkeypatch.setattr(v2_engine, "make_default_llm_fn", lambda **kwargs: None)
    monkeypatch.setattr(report_pdf, "ensure_report_pdf", lambda *a, **kw: None)
    from app.services import v2_commerce
    monkeypatch.setenv("LOKA_V2_PUBLIC_DATA", "1" if with_fees else "0")
    monkeypatch.setenv("LOKA_V2_CACHE_HOURS", "0")
    monkeypatch.setattr(v2_commerce, "_download", lambda url: "6% + 60¢ per Checkout transaction")
    slots = dict(event="I put $5,000 & 15 hrs/wk into a side business",
                 target="Micro-SaaS vs templates vs SMB custom", metric="positive cash flow probability",
                 horizon="12 months")
    if has_inputs:
        slots["plans"] = [dict(label=name, base_return=income, cost=500, risk=.15, conversion=.5, currency="USD")
                          for name, income in zip(slots["target"].split(" vs "), (400, 650, 490))]
    ctx = nodes.NodeContext(run_dir=directory, requirement="If I have $5,000, predict " + slots["target"],
                            backend_url="", agent_count=10, max_rounds=2, slots=slots,
                            sim_kind="v2", scope="personal", time_horizon="12m", project_id=pid)
    for node in ("v2_world_setup", "v2_quant_models", "v2_agent_sim", "v2_verdict_report"):
        nodes.HANDLERS[node](ctx, types.SimpleNamespace(id=node))
    quant = ctx.artifacts["v2_quant"]
    assert quant["metric"]["status"] == ("scenario" if has_inputs else "conditional")
    assert quant["metric"]["tier"] == ("direct" if has_inputs else "conditional")
    token = "tok_public_1_abcdefghijklmnopqrstuvwxyz"
    data = client.get(f"/api/project/{pid}/data?share={token}").get_json()["data"]["v2_verdict"]
    feed = client.get("/api/plaza").get_json()["data"][0]
    assert data["content_version"] == feed["content_version"] == 3
    assert data["metric"] == feed["metric"] == quant["metric"]
    assert feed["cohort_count"] == len(data["zh"]["cohorts"])
    assert feed["source_count"] == len(data["zh"]["report6"]["sec2_metrics"]["sources"])
    assert "report6" not in feed["zh"] and "cohorts" not in feed["zh"]
    for lang, filename in (("zh", "05c_report.md"), ("en", "05c_report.en.md")):
        pack = data[lang]
        assert pack["article"]["sections"] and "article" not in feed[lang]
        assert pack["stat"] == feed[lang]["stat"]
        if not has_inputs:
            assert pack["stat"] == "$42–417" and "$209" in pack["insight"]
            if with_fees:
                assert pack["report6"]["sec2_metrics"]["sources"][0]["url"] == v2_commerce.URLS["paddle"]
                assert "Paddle" in pack["report_markdown"] and "Paddle" in json.dumps(pack["article"])
            else:
                assert not pack["report6"]["sec2_metrics"]["sources"]
            assert json.loads((directory / "00b_baseline_anchors.json").read_text())["status"] == "disabled"
        assert pack["report_markdown"] == (directory / filename).read_text(encoding="utf-8")
        html = report_pdf._build_html(directory, lang=lang)
        assert pack["report6"]["sec6_resolution"]["title"] in html
        assert len(pack["bars"]) == (3 if has_inputs else 0)
        spec = build_42_spec(directory, sub_lang=lang)
        assert spec["meta"]["stat"] == pack["stat"]
        assert [b["val"] for b in spec["cards"]["verdict"]["bars"]] == [b["val"] for b in pack["bars"]]
        assert len(build_42_storyboard(directory, sub_lang=lang)["scenes"]) == 6
        timings = dict(total_duration=40, speech_end=39, segments=[
            dict(s, index=i + 1, start=4*i, end=4*i+3, duration=3) for i, s in enumerate(spec["segments"])
        ])
        video = build_42_html(spec, timings, sub_lang=lang, shot_uris={})
        assert pack["stat"] in video
        for card_type in VALID_CARD_TYPES:
            card, _, _ = build_card_html(card_type, data, lang=lang)
            assert "-26%" not in card
            for b in pack["bars"]:
                assert b["val"] in card
        assert "pressure index" not in video.lower() and "极端护盘" not in video
    assert report_pdf._report_sources(directory, "en")[1] != report_pdf._report_sources(directory, "zh")[1]


def test_v2_truth_ledger_workflow_to_exports(app_ctx, monkeypatch):
    """Verify default LOKA_V2_ENGINE=truth_ledger flows cleanly through all 4 workflow
    nodes, /api/project/<id>/data, /api/plaza, PDF HTML, 4.2 video, and social cards."""
    from app.services import workflow_nodes as nodes, v2_truth_ledger as tl, report_pdf
    from app.services.editorial_video_42 import build_42_spec, build_42_storyboard, build_42_html
    from app.services.social_cards import VALID_CARD_TYPES, build_card_html

    flask_app, uploads = app_ctx
    client = flask_app.test_client()
    pid = "proj_public_1"
    directory = uploads / pid
    monkeypatch.delenv("LOKA_V2_ENGINE", raising=False)
    monkeypatch.setenv("LOKA_V2_SEARCH_LIMIT", "0")
    monkeypatch.setattr(report_pdf, "ensure_report_pdf", lambda *a, **kw: None)

    def _stub_llm(system: str, user: str) -> str:
        if "Primary Analyst (Proponent)" in system:
            return "Option A = 300 * 29 * sum(0.9**k for k in range(6)) = $40,764.63 [user]; Option B = $26,100 [user]."
        if "Independent Critic" in system:
            return "Monthly retention below 71% flips the outcome [estimate]."
        if "Single-Truth-Ledger Synthesizer" in system:
            return json.dumps({
                "verdict_type": "compare",
                "title": "付费墙 vs 模板：6个月实收差",
                "title_en": "Paywall vs Templates: 6-Month Cash Delta",
                "headline_stat": "付费墙多收 $14,665",
                "headline_stat_en": "Paywall +$14,665",
                "metric_label": "6个月累计实收差额",
                "metric_label_en": "6-Month Cumulative Revenue Delta",
                "tone": "blue",
                "confidence_basis": "verified_math",
                "executive_verdict": "按精确几何续费核算，付费墙6个月累计实收 $40,764.63，模板 $26,100，净多收 $14,664.63。",
                "executive_verdict_en": "Paywall nets $40,764.63 vs $26,100 for templates (+$14,664.63).",
                "calculations": [
                    {"label": "付费墙6个月累计实收", "expr": "300 * 29 * sum(0.9**k for k in range(6))", "unit": "$"},
                    {"label": "模板6个月累计实收", "expr": "150 * 29 * 6", "unit": "$"},
                    {"label": "净差额", "expr": "300 * 29 * sum(0.9**k for k in range(6)) - 150 * 29 * 6", "unit": "$"},
                ],
                "assumptions": [{"label": "月续费率", "value": "90%", "source": "user"}],
                "bars": [
                    {"label": "付费墙方案", "val": "$40,765", "pct": 100, "tone": "blue"},
                    {"label": "模板方案", "val": "$26,100", "pct": 64, "tone": "amber"},
                ],
                "causal_steps": [
                    {"k": "01", "title": "首月锁定订阅基数", "desc": "首月300人实收$8,700。"},
                    {"k": "02", "title": "90%月留存滚出复利", "desc": "6个月累计1,406订阅人月。"},
                    {"k": "03", "title": "无新增导致末月收窄", "desc": "第6月单月优势缩至$787。"},
                    {"k": "04", "title": "保留漏斗是关键", "desc": "全量上墙会损伤新粉入口。"},
                ],
                "stakeholders": [
                    {"name": "核心付费粉丝", "weight_pct": 50, "role": "买单方", "behavior": "看重持续更新", "constraints": "预算敏感"},
                    {"name": "泛流量读者", "weight_pct": 30, "role": "漏斗入口", "behavior": "看免费内容", "constraints": "转化率低"},
                    {"name": "创作者本人", "weight_pct": 20, "role": "供给方", "behavior": "平衡现金与增长", "constraints": "每周产出上限"},
                ],
                "flip_thresholds": [
                    {"condition": "月续费率低于 71%", "outcome": "付费墙实收被模板反超"},
                    {"condition": "首月订阅低于 192 人", "outcome": "模板方案反超"},
                    {"condition": "模板月销升至 235 份", "outcome": "模板方案胜出"},
                ],
                "sensitivity_axis": "月续费率",
                "sensitivity": [
                    {"pct": 60, "val": "$20,762", "note": "落后模板"},
                    {"pct": 71, "val": "$26,100", "note": "打平阈值"},
                    {"pct": 80, "val": "$32,097", "note": "小幅领先"},
                    {"pct": 90, "val": "$40,765", "note": "基准情景"},
                    {"pct": 95, "val": "$46,089", "note": "高留存复利"},
                ],
                "action_plan": [
                    "本周先用10%深度内容试水付费墙转化率",
                    "同步上架$29模板追踪自然销量",
                    "第30天核对真实次月续费率是否高于75%",
                ],
                "sources": [],
            }, ensure_ascii=False)
        if "Editorial Writer" in system:
            return json.dumps({
                "report6": {
                    "sec1_summary": {"title": "核心裁决与边界", "lead": "付费墙6个月多收$14,665。", "paragraphs": ["精确算账结果明确。"]},
                    "sec2_metrics": {"title": "核算拆解", "lead": "$40,764.63 vs $26,100。", "paragraphs": ["公式已通过AST核验。"]},
                    "sec3_causal": {"title": "四步机制", "lead": "留存滚复利，无新增拖后腿。", "paragraphs": ["第6月单月优势收窄。"]},
                    "sec4_matrix": {"title": "参与方矩阵", "lead": "三类主体激励不同。", "paragraphs": ["核心粉丝决定续费。"]},
                    "sec5_sensitivity": {"title": "反转阈值", "lead": "71%月续费是分水岭。", "paragraphs": ["首月192人同样关键。"]},
                    "sec6_resolution": {"title": "本周行动清单", "lead": "先小规模测转化再锁墙。", "paragraphs": ["守住免费内容漏斗。"]},
                },
                "article": {
                    "title": "12万粉上付费墙能多赚$14,665，但先看清这两条生死线",
                    "lead": "账面上付费墙6个月领先模板整整$14,665，但真正决定你能不能拿到这笔钱的，不是单价，而是首月192人和71%续费率。",
                    "sections": [
                        {"h": "精确算账：$40,765 vs $26,100", "b": "按90%连续续费，付费墙6个月累计实收$40,764.63，模板稳定收$26,100。", "bullets": ["付费墙：$40,764.63", "模板：$26,100.00"]},
                        {"h": "两条反转红线：192人与71%", "b": "只要首月订阅跌破192人或续费率低于71%，模板方案就会直接反超。", "bullets": ["首月订阅 >= 192人", "月续费率 >= 71%"]},
                    ],
                    "hook": "这周先拿10%内容做付费墙小测，拿到真实次月续费率再拍板。",
                },
                "copy": {"x": "实算：$40,765 vs $26,100。", "xhs": "12万粉付费墙真账。", "linkedin": "Retention beats hype.", "script": "别拍脑袋估付费墙收入。"},
            }, ensure_ascii=False)
        if "Stakeholder Roundtable Writer" in system:
            return json.dumps({
                "sent": [56, 22, 22],
                "debates": [
                    {"n": "核心付费粉丝", "role": "买单方", "r": f"R{i+1}", "stance": "bull", "text": f"R{i+1}：内容过硬的话90%续费率撑得住$40,765。", "reply_to": ""}
                    for i in range(6)
                ],
                "quotes": [
                    {"name": "核心付费粉丝", "role": "买单方", "text": "前半年现金流确实领先。", "chips": ["第7个月呢？"], "reply": "看新增。"},
                    {"name": "泛流量读者", "role": "漏斗入口", "text": "锁70%我就取关了。", "chips": ["锁多少合适？"], "reply": "先锁10-30%。"},
                    {"name": "创作者本人", "role": "供给方", "text": "先测转化再全量上墙。", "chips": ["止损线？"], "reply": "续费低于71%停。"},
                ],
                "replay": [{"r": f"R{i+1}", "phase": f"阶段{i+1}", "v": "付费墙多收 $14,665", "d": "核对实收与留存。", "trigger": "创作者本人"} for i in range(6)],
            }, ensure_ascii=False)
        raise AssertionError(system[:60])

    monkeypatch.setattr(tl, "make_truth_llm_fn", lambda **kwargs: _stub_llm)
    slots = dict(event="12万粉70%内容改$29付费墙", target="付费墙 vs 模板", metric="6个月累计实收差额", horizon="6个月")
    ctx = nodes.NodeContext(
        run_dir=directory,
        requirement="如果我的12万粉账号把70%内容改$29付费墙 vs 每月卖150份$29模板，6个月实收差多少？",
        backend_url="",
        agent_count=100,
        max_rounds=6,
        slots=slots,
        sim_kind="v2",
        scope="personal",
        time_horizon="6m",
        project_id=pid,
    )
    for node_name in ("v2_world_setup", "v2_quant_models", "v2_agent_sim", "v2_verdict_report"):
        nodes.HANDLERS[node_name](ctx, types.SimpleNamespace(id=node_name))

    token = "tok_public_1_abcdefghijklmnopqrstuvwxyz"
    data = client.get(f"/api/project/{pid}/data?share={token}").get_json()["data"]["v2_verdict"]
    feed = client.get("/api/plaza").get_json()["data"][0]
    assert data["content_version"] == feed["content_version"] == 4
    assert data["stat"] == feed["stat"] == "付费墙多收 $14,665"
    assert feed["cohort_count"] == len(data["zh"]["cohorts"]) == 3
    assert data["zh"]["article"]["sections"]
    assert data["zh"]["report_markdown"] == (directory / "05c_report.md").read_text(encoding="utf-8")
    assert "40,764.6" in data["zh"]["report_markdown"]

    html = report_pdf._build_html(directory, lang="zh")
    assert html and "付费墙多收" in html

    spec = build_42_spec(directory, sub_lang="zh")
    assert spec["engine"] == "editorial_4.2" and len(spec["segments"]) >= 6
    assert len(build_42_storyboard(directory, sub_lang="zh")["scenes"]) == 6
    timings = dict(total_duration=40, speech_end=39, segments=[
        dict(s, index=i + 1, start=4 * i, end=4 * i + 3, duration=3) for i, s in enumerate(spec["segments"])
    ])
    video_html = build_42_html(spec, timings, sub_lang="zh", shot_uris={})
    assert "付费墙" in video_html
    for card_type in VALID_CARD_TYPES:
        card_html, w, h = build_card_html(card_type, data, lang="zh")
        assert w > 0 and h > 0 and "待验证" not in card_html


def test_backend_runtime_version(client):
    result = client.get("/api/health/v2")
    assert result.status_code == 200 and result.headers.get("Cache-Control") == "no-store"
    assert result.get_json() == dict(rules="v2.8.7", baseline_cache="baseline-v83", min_hourly_sellers=3)


def test_archived_probability_suppressed_without_changing_source():
    _stub_missing_optional_sdks()
    from app.services.publication_view import publication_view
    archived = dict(stat="-26%", title="Business comparison", bars=[{"val": "-31%"}],
                    en=dict(title="Side hustle win-rate showdown", stat="-26%",
                            report6={"sec1_summary": {"assumptions": {"target": "Positive cashflow probability"}}}))
    original = json.dumps(archived)
    preview = publication_view(archived)
    assert preview["historical_warning"] and preview["en"]["stat"] == "Unrated"
    assert preview["bars"] == [] and preview["en"]["report6"] == archived["en"]["report6"]
    assert json.dumps(archived) == original
    for title in ("Courier pay", "Change in survival rate", "Win rate change", "胜率变化", "留存率同比下降"):
        assert publication_view(dict(stat="-26%", title=title))["stat"] == "-26%"
    for title in ("原岗存活率 -32%", "One-year survival rate −18%"):
        result = publication_view(dict(stat="-26%", title=title))
        assert result["historical_warning"] and "%" not in result["title"]


def test_workflow_plan_v2_auth_invite_and_dag(client, monkeypatch):
    import app.utils.auth as auth_mod

    monkeypatch.setenv("INVITE_CODES", "LOKA-V2-PLAN")
    monkeypatch.setattr(
        auth_mod,
        "verify_privy_token",
        lambda tok: {"sub": "did:privy:user_a", "linked_accounts": []},
    )
    headers_a = {"Authorization": "Bearer jwt-a"}

    # Unauth -> 401
    assert client.post("/api/workflow/plan", json={"question": "Test", "sim_kind": "v2"}).status_code == 401
    # Without invite -> 403
    assert client.post("/api/workflow/plan", json={"question": "Test", "sim_kind": "v2"}, headers=headers_a).status_code == 403
    # Redeem invite -> 200 with 4-node pure-Python V2 DAG
    assert client.post("/api/auth/check-invite", json={"code": "LOKA-V2-PLAN"}, headers=headers_a).status_code == 200
    r = client.post(
        "/api/workflow/plan",
        json={
            "question": "Compare Plan A vs Plan B for $29 paywall",
            "sim_kind": "v2",
            "scope": "org",
            "agent_count": 50,
            "max_rounds": 4,
            "time_horizon": "6m",
            "economic_models": ["io", "cge", "mc"],
            "video_ratio": "9:16",
            "sub_lang": "bi",
        },
        headers=headers_a,
    )
    assert r.status_code == 200
    dag = r.get_json()["data"]
    assert dag["sim_kind"] == "v2"
    tools = [n["tool"] for n in dag["nodes"]]
    assert tools == ["v2_world_setup", "v2_quant_models", "v2_agent_sim", "v2_verdict_report"]


def test_url_extractor_ssrf_and_endpoint_guards(client, monkeypatch):
    import app.utils.auth as auth_mod
    from app.services.url_extractor import extract_url_content

    for bad_url in (
        "http://127.0.0.1:5003/health",
        "http://localhost/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/internal",
        "file:///etc/passwd",
        "ftp://example.com/a",
    ):
        with pytest.raises(ValueError):
            extract_url_content(bad_url)

    # Endpoint requires login + invite
    assert client.post("/api/project/extract-url", json={"url": "https://example.com"}).status_code == 401
    monkeypatch.setenv("INVITE_CODES", "LOKA-URL-OK")
    monkeypatch.setattr(
        auth_mod,
        "verify_privy_token",
        lambda tok: {"sub": "did:privy:user_a", "linked_accounts": []},
    )
    headers_a = {"Authorization": "Bearer jwt-a"}
    assert client.post("/api/project/extract-url", json={"url": "https://example.com"}, headers=headers_a).status_code == 403
    assert client.post("/api/auth/check-invite", json={"code": "LOKA-URL-OK"}, headers=headers_a).status_code == 200
    r_ssrf = client.post("/api/project/extract-url", json={"url": "http://127.0.0.1:5003/health"}, headers=headers_a)
    assert r_ssrf.status_code == 400


def test_plaza_activity_debate_likes_and_views(client):
    # 1. Plaza activity only exposes public completed runs
    r_act = client.get("/api/plaza/activity")
    assert r_act.status_code == 200
    act = r_act.get_json()["data"]
    assert act["total_public"] == 1
    assert len(act["items"]) >= 1
    assert act["items"][0]["project_id"] == "proj_public_1"
    assert "CONFIDENTIAL" not in r_act.get_data(as_text=True)

    # 2. Debate likes persist and clamp at 0
    tok = "tok_public_1_abcdefghijklmnopqrstuvwxyz"
    r_like1 = client.post(
        f"/api/project/proj_public_1/debate-like?share={tok}",
        json={"key": "msg-0", "delta": 1},
    )
    assert r_like1.status_code == 200
    assert r_like1.get_json()["data"]["count"] == 1

    r_like2 = client.post(
        f"/api/project/proj_public_1/debate-like?share={tok}",
        json={"key": "msg-0", "delta": -1},
    )
    assert r_like2.status_code == 200
    assert r_like2.get_json()["data"]["count"] == 0

    # 3. /data returns published == is_public, debate_likes, chat_messages, and increments views
    r_d1 = client.get(f"/api/project/proj_public_1/data?share={tok}")
    assert r_d1.status_code == 200
    d1 = r_d1.get_json()["data"]
    assert d1["is_public"] is True and d1["published"] is True
    assert d1["views"] >= 1
    assert isinstance(d1["debate_likes"], dict)
    assert isinstance(d1["chat_messages"], list)

    r_d2 = client.get(f"/api/project/proj_public_1/data?share={tok}")
    assert r_d2.get_json()["data"]["views"] == d1["views"] + 1


def test_video_aspect_and_sub_lang_support(tmp_path):
    _stub_missing_optional_sdks()
    from app.services.video_director import get_video_dimensions
    from app.services.report_video import _fallback_storyboard, sanitize_storyboard

    assert get_video_dimensions("16:9") == (1280, 720)
    assert get_video_dimensions("9:16") == (720, 1280)

    sb = _fallback_storyboard(
        "# Test Report\nCourier hourly pay drops -31% after overnight Robotaxi shift.",
        "Robotaxi Courier Pay Impact",
        "en",
        aspect="9:16",
        sub_lang="bi",
        bonus_quotes=[{"name": "Jay", "role": "Courier", "text": "Peak-hour pay dropped from 42 to 29."}],
    )
    cleaned = sanitize_storyboard(sb, fallback_title="Robotaxi Courier Pay Impact", aspect="9:16", sub_lang="bi")
    assert cleaned["aspect"] == "9:16"
    assert cleaned["sub_lang"] == "bi"
    assert len(cleaned["scenes"]) >= 3


def test_editorial_42_video_engine_and_subtitles(tmp_path):
    _stub_missing_optional_sdks()
    from app.services.editorial_video_42 import (
        build_42_html,
        build_42_spec,
        build_diorama_backdrops,
        generate_documentary_piano_bgm,
        split_short_subtitles,
    )

    pdir = tmp_path / "proj_v42"
    _seed_project_files(pdir)

    for aspect in ("9:16", "16:9"):
        backs = build_diorama_backdrops(aspect)
        assert set(backs.keys()) == {"s1", "s2", "s3", "s4", "s5", "s6"}
        spec = build_42_spec(
            pdir,
            aspect=aspect,
            sub_lang="bi",
            bonus_quotes=[{"name": "Jay", "role": "Courier", "text": "Peak pay dropped 31%."}],
        )
        assert len(spec["segments"]) >= 12
        assert all("—" not in seg["text"] for seg in spec["segments"])
        timings = {
            "total_duration": 60.0,
            "speech_end": 58.0,
            "segments": [
                {
                    "index": i + 1,
                    "scene": seg["scene"],
                    "text": seg["text"],
                    "text_alt": seg.get("text_alt", ""),
                    "start": i * 4.0,
                    "end": i * 4.0 + 3.6,
                    "duration": 3.6,
                }
                for i, seg in enumerate(spec["segments"])
            ],
        }
        subs = split_short_subtitles(timings["segments"], sub_lang="bi")
        assert len(subs) >= len(spec["segments"])
        html_doc = build_42_html(spec, timings, aspect=aspect, sub_lang="bi", shot_uris=backs)
        assert "#0E0E0D" in html_doc and "#E4C687" in html_doc

    bgm_wav = tmp_path / "bgm.wav"
    generate_documentary_piano_bgm(2.0, str(bgm_wav), seed_int=7)
    assert bgm_wav.exists() and bgm_wav.stat().st_size > 10000


def test_social_cards_html_and_endpoint_guards(client):
    from app.services.social_cards import VALID_CARD_TYPES, build_card_html

    sample_verdict = {
        "id": "proj_public_1",
        "agents": 100,
        "rounds": 6,
        "zh": {
            "title": "如果出租车一夜换 Robotaxi，外卖骑手时薪会先崩吗？",
            "stat": "-31%",
            "tone": "neg",
            "insight": "64% 退役司机涌入配送池，拉低骑手时薪 31%。",
            "bars": [
                {"label": "外卖骑手时薪", "val": "-31%", "pct": 82, "tone": "neg"},
                {"label": "车队毛利", "val": "+29%", "pct": 64, "tone": "blue"},
            ],
            "sent": [24, 18, 58],
        },
        "en": {
            "title": "If taxis turn into Robotaxis overnight, do couriers break first?",
            "stat": "-31%",
            "tone": "neg",
            "insight": "64% of displaced drivers flood delivery apps within 90 days.",
            "bars": [
                {"label": "Courier hourly pay", "val": "-31%", "pct": 82, "tone": "neg"},
                {"label": "Fleet margin", "val": "+29%", "pct": 64, "tone": "blue"},
            ],
            "sent": [24, 18, 58],
        },
    }
    for ct in VALID_CARD_TYPES:
        for lg in ("zh", "en"):
            html_doc, w, h = build_card_html(ct, sample_verdict, lang=lg)
            assert w > 0 and h > 0
            assert "—" not in html_doc
            if ct == "xhs_cover":
                assert "backdrop-filter" not in html_doc

    # Endpoint enforces auth (unauthenticated -> 401) and validates card_type (invalid -> 400)
    assert client.get("/api/project/proj_public_1/social-card/x_summary.png").status_code == 401
    tok = "tok_public_1_abcdefghijklmnopqrstuvwxyz"
    assert client.get(f"/api/project/proj_public_1/social-card/bad_type.png?share={tok}").status_code == 400


def test_v2_world_preserves_custom_cohorts_and_sums_100():
    from app.services.v2_engine import _deterministic_world_fallback, _normalize_world_spec, build_v2_world

    fallback = _deterministic_world_fallback(
        question="AI副业路线对比",
        scope="personal",
        slots={},
        seed_label="",
        doc_text=None,
        topic_analysis=None,
        time_horizon="12m",
    )
    raw = {
        "insts": [
            {"name": "AI平台方", "w": "35%", "d": "持续下调API价格", "weight": 0.35},
            {"name": "企业客户", "w": "35%", "d": "评估长期ROI", "weight": 0.35},
        ],
        "cohorts": [
            {"name": "独立开发者", "w": "30%", "d": "关注分发成本", "weight": 0.30},
            {"name": "中小商户", "w": "30%", "d": "重视交付周期", "weight": 0.30},
            {"name": "企业采购", "w": "30%", "d": "评估长期ROI", "weight": 0.30},
        ],
    }
    world = _normalize_world_spec(
        raw,
        fallback,
        question="AI副业路线对比",
        scope="personal",
        time_horizon="12m",
        custom_cohorts=["自由职业设计师"],
    )
    names = [c["name"] for c in world["cohorts"]]
    assert "自由职业设计师" in names
    total_pct = sum(int(str(c["w"]).rstrip("%")) for c in world["cohorts"])
    assert total_pct == 100
    assert abs(sum(float(c["weight"]) for c in world["cohorts"]) - 1.0) < 0.02

    # Also verify full build_v2_world() path with a stubbed LLM that omits the custom cohort
    world2 = build_v2_world(
        question="AI副业路线对比",
        scope="personal",
        topic_analysis={"custom_cohorts": ["自由职业设计师"]},
        time_horizon="12m",
        llm_fn=lambda sys, usr: json.dumps(raw, ensure_ascii=False),
    )
    assert "自由职业设计师" in [c["name"] for c in world2["cohorts"]]
    assert sum(int(str(c["w"]).rstrip("%")) for c in world2["cohorts"]) == 100


def test_en_agent_localization_and_word_boundary_clip():
    import re
    from app.services.v2_engine import _generate_agent_profiles, _smart_clip
    from app.services.verdict_extractor import _clean_text, _to_en_agent_name, _to_en_agent_role

    assert _to_en_agent_name("林建") == "Lin Jian"
    assert _to_en_agent_name("梁静") == "Liang Jing"
    assert _to_en_agent_name("周嘉") == "Zhou Jia"
    assert _to_en_agent_role("一线城市交通局负责人") == "Director"
    assert _to_en_agent_role("Robotaxi运营平台策略总监") == "Strategy Lead"

    # Never chop an English word mid-word ("platforms g" / "compressio")
    clipped = _clean_text("while Robotaxi operators and platforms gain strongly from fleet scale", 41)
    assert not clipped.endswith("g…")
    assert clipped.endswith("platforms…")
    clipped2 = _smart_clip("Generic template stores face 62% price compression quickly", 46)
    assert not clipped2.endswith("compressio")

    # Generated agents must carry clean ASCII name_en and role_en
    world = {
        "insts": [{"name": "交通局", "name_en": "Transit Bureau", "d": "监管", "d_en": "Regulator", "weight": 0.5, "exposure": 0.2}],
        "cohorts": [{"name": "外卖骑手", "name_en": "Delivery Riders", "d": "一线", "d_en": "Frontline", "weight": 0.5, "exposure": -0.6}],
    }
    profiles, _ = _generate_agent_profiles(world, 20, seed=42)
    for p in profiles:
        assert not re.search(r"[\u4e00-\u9fff]", p["name_en"]), p["name_en"]
        assert not re.search(r"[\u4e00-\u9fff]", p["role_en"]), p["role_en"]


def test_clean_text_strips_markdown_headings_and_marks_legacy_fallback():
    from app.services.verdict_extractor import _clean_text, _legacy_report6_and_langs

    assert _clean_text("## 1. Conclusion\nThe choice trades monthly cost against risk.", 120) == (
        "1. Conclusion The choice trades monthly cost against risk."
    )
    assert not _clean_text("### 2. Overview  Hello", 80).startswith("#")

    r6, _zh, _en = _legacy_report6_and_langs(
        title="Legacy decision",
        stat="-$3,312",
        neg=True,
        sub="The choice trades monthly cost against risk.",
        bars=[{"label": "AI all", "val": "+80%", "pct": 80, "neg": False}],
        inst=[],
        cohorts=[],
        quotes=[],
        debate=[],
        replay={"rounds": []},
        scenes=[],
        copy={},
        requirement="Should I buy AI code review?",
        workflow_dag={},
    )
    assert r6["is_legacy_fallback"] is True



