"""Unit & API security tests for v22 AI natural-language parsing and
4-block Simulation Blueprint drafting."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import types

import pytest

_BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)


class _DummyModule(types.ModuleType):
    def __getattr__(self, name):
        cls = type(name, (), {})
        setattr(self, name, cls)
        return cls


def _stub_missing_optional_sdks():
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


_stub_missing_optional_sdks()

from app.services.v2_blueprint_ai import (  # noqa: E402
    _normalize_shares,
    draft_simulation_blueprint,
    parse_natural_question,
)


# ---------------------------------------------------------------------------
# 1. parse_natural_question unit tests
# ---------------------------------------------------------------------------


def test_parse_natural_question_llm_chinese_pet_shop():
    captured = {}

    def fake_llm(system: str, user: str) -> str:
        captured["system"] = system
        captured["user"] = user
        return json.dumps({
            "scope": "personal",
            "slots": {
                "event": "在杭州拿 20 万预算开一家社区宠物店",
                "target": "社区宠物洗护与寄养店",
                "metric": "12 个月净现金流与回本周期",
                "horizon": "12 个月",
            },
            "summary": "评估 20 万预算在杭州开社区宠物店一年内能否回本。",
        }, ensure_ascii=False)

    res = parse_natural_question("我想在杭州开一家社区宠物店，20万预算一年能回本吗？", lang="zh", llm_fn=fake_llm)
    assert res["scope"] == "personal"
    assert set(res["slots"].keys()) == {"event", "target", "metric", "horizon"}
    assert "杭州" in res["slots"]["event"]
    assert "宠物" in res["slots"]["target"]
    assert res["slots"]["horizon"] == "12 个月"
    assert res["summary"]
    assert "杭州" in captured["user"]


def test_parse_natural_question_llm_markdown_fence_and_world_scope():
    def fake_llm(_system: str, _user: str) -> str:
        return (
            "<think>reasoning tokens</think>\n```json\n"
            + json.dumps({
                "scope": "world",
                "slots": {
                    "event": "EU imposes 35% carbon border tariff on imported steel",
                    "target": "EU automakers vs Asian steel exporters",
                    "metric": "gross margin shift & supply rerouting",
                    "horizon": "18 months",
                },
                "summary": "Estimate how a 35% EU steel carbon tariff reshapes margins.",
            })
            + "\n```"
        )

    res = parse_natural_question("If the EU puts a 35% carbon tariff on steel, who gets hurt?", lang="en", llm_fn=fake_llm)
    assert res["scope"] == "world"
    assert res["slots"]["horizon"] == "18 months"
    assert "steel" in res["slots"]["event"].lower()
    assert res["summary"]


def test_parse_natural_question_deterministic_fallback_on_error():
    def broken_llm(_system: str, _user: str) -> str:
        raise RuntimeError("upstream timeout")

    res = parse_natural_question("我想在杭州开一家社区宠物店，20万预算一年能回本吗？", lang="zh", llm_fn=broken_llm)
    assert res["scope"] == "personal"
    assert res["slots"]["event"]
    assert res["slots"]["target"]
    assert res["slots"]["metric"]
    assert res["slots"]["horizon"] == "12 个月"
    assert "宠物店" in res["slots"]["event"]
    assert res["summary"]


# ---------------------------------------------------------------------------
# 2. draft_simulation_blueprint unit tests
# ---------------------------------------------------------------------------


def test_draft_blueprint_personal_pet_shop_and_share_normalization():
    def fake_llm(_system: str, _user: str) -> str:
        return json.dumps({
            "assumptions": [
                {"label": "初始开店投入", "val": "20 万元", "note": "含转让费、基础装修与首批货品"},
                {"label": "社区商铺月租", "val": "8,000–12,000 元", "note": "杭州主城成熟小区底商 60 平左右"},
                {"label": "洗护平均客单价", "val": "85–130 元", "note": "按中小型犬猫洗澡美容加权"},
                {"label": "次卡复购周期", "val": "25–35 天", "note": "决定老客稳定现金流底盘"},
            ],
            "audiences": [
                {"name": "小区高频养宠家庭", "share": 33, "desc": "看重步行 10 分钟内送洗与门店卫生", "tags": ["月洗 1–2 次", "重口碑"]},
                {"name": "周边连锁宠物店与医院", "share": 33, "desc": "通过团购低价券截流新客", "tags": ["低价团购", "供应链强"]},
                {"name": "电商猫粮比价党", "share": 33, "desc": "只来洗护不买高毛利主粮，挤压零售利润", "tags": ["只买服务", "对商品比价"]},
            ],
            "factors": [
                {"on": True, "name": "12 个月现金流回本进度", "desc": "扣除房租人力后何时单月转正"},
                {"on": True, "name": "美容师招聘与流失风险", "desc": "核心技师离职会直接带走熟客"},
                {"on": True, "name": "旺季寄养与洗护承载上限", "desc": "节假日满负荷但平日闲置问题"},
                {"on": False, "name": "主粮零食零售毛利占比", "desc": "能否抵消线下房租压力"},
            ],
            "rule": {
                "win": "12 个月内稳定实现月净利 ≥1.5 万元且 14 个月内回本",
                "lose": "连续 4 个月单月亏损超 1 万元或办卡复购率低于 25%",
            },
            "rulePresets": [
                {"label": "稳健保本优先", "win": "前 6 个月做到单月盈亏平衡", "lose": "备用金消耗超 50%"},
                {"label": "重服务高客单", "win": "会员储值贡献超 60% 流水", "lose": "客单价被迫卷到 60 元以下"},
            ],
        }, ensure_ascii=False)

    bp = draft_simulation_blueprint(
        question="在杭州开社区宠物店，20万预算一年能回本吗？",
        scope="personal",
        slots={"event": "杭州开社区宠物店", "target": "社区宠物洗护寄养", "metric": "回本周期", "horizon": "12 个月"},
        lang="zh",
        llm_fn=fake_llm,
    )

    assert len(bp["assumptions"]) == 4
    assert any("宠物" in a["note"] or "商铺" in a["label"] or "洗护" in a["label"] for a in bp["assumptions"])
    assert 3 <= len(bp["audiences"]) <= 4
    # 33 + 33 + 33 = 99 must be strictly normalized to sum == 100
    assert sum(a["share"] for a in bp["audiences"]) == 100
    assert all(isinstance(a["share"], int) and a["share"] >= 5 for a in bp["audiences"])
    assert all(len(a["tags"]) == 2 for a in bp["audiences"])
    assert 3 <= len(bp["factors"]) <= 4
    assert all(isinstance(f["on"], bool) for f in bp["factors"])
    assert bp["rule"]["win"] and bp["rule"]["lose"]
    assert len(bp["rulePresets"]) == 2

    # Ensure zero SaaS preset leakage
    serialized = json.dumps(bp, ensure_ascii=False)
    for banned in ("$5,000", "Micro-SaaS", "牙科", "15 小时"):
        assert banned not in serialized


def test_draft_blueprint_world_scope_generates_levers():
    def fake_llm(_system: str, _user: str) -> str:
        return json.dumps({
            "assumptions": [
                {"label": "Tariff rate", "val": "35%", "note": "Applied to imported steel"},
                {"label": "Pass-through ratio", "val": "65%", "note": "Share passed to OEMs"},
                {"label": "Domestic spare capacity", "val": "12%", "note": "Near-term EU mill headroom"},
                {"label": "Lead time to reroute", "val": "4–6 months", "note": "Supplier qualification lag"},
            ],
            "audiences": [
                {"name": "EU domestic mills", "share": 50, "desc": "Gain pricing power", "tags": ["Margin up", "Cap limited"]},
                {"name": "EU automakers", "share": 40, "desc": "Face higher BOM costs", "tags": ["Cost squeeze", "Long contracts"]},
                {"name": "Asian exporters", "share": 30, "desc": "Reroute or discount", "tags": ["Export hit", "Re-routing"]},
                {"name": "Trade regulators", "share": 20, "desc": "Enforce carbon reporting", "tags": ["CBAM", "Anti-dumping"]},
            ],
            "levers": [
                {"on": True, "name": "Strict CBAM audit enforcement", "val": "100% check", "desc": "Closes transshipment loopholes"},
                {"on": False, "name": "Temporary automaker rebate", "val": "-10% duty", "desc": "Softens BOM shock for 2 quarters"},
                {"on": False, "name": "Retaliatory export tariffs", "val": "+20%", "desc": "Hits EU machinery exports"},
            ],
            "rule": {
                "win": "Rank sectors by 18-month operating margin shift",
                "lose": "If steel prices rise <3%, tariff shock is absorbed",
            },
            "rulePresets": [
                {"label": "Auto margin focus", "win": "Measure per-vehicle BOM increase", "lose": "BOM rises <$120/car"},
                {"label": "Trade diversion", "win": "Track share of imports rerouted via third hubs", "lose": "Rerouting stays <10%"},
            ],
        })

    bp = draft_simulation_blueprint(
        question="EU imposes 35% carbon tariff on imported steel",
        scope="world",
        lang="en",
        llm_fn=fake_llm,
    )
    assert len(bp["assumptions"]) == 4
    assert len(bp["audiences"]) == 4
    assert sum(a["share"] for a in bp["audiences"]) == 100
    assert 3 <= len(bp["levers"]) <= 4
    assert all("val" in lv and isinstance(lv["on"], bool) for lv in bp["levers"])
    assert len(bp["rulePresets"]) == 2


def test_draft_blueprint_fallback_custom_topic_never_leaks_saas_presets():
    def broken_llm(_system: str, _user: str) -> str:
        raise RuntimeError("offline")

    bp = draft_simulation_blueprint(
        question="杭州开社区宠物店，20万预算一年能回本吗？",
        scope="personal",
        slots={"event": "杭州开社区宠物店", "target": "社区宠物店", "metric": "回本周期", "horizon": "12 个月"},
        lang="zh",
        llm_fn=broken_llm,
    )
    assert len(bp["assumptions"]) == 4
    assert sum(a["share"] for a in bp["audiences"]) == 100
    assert 3 <= len(bp["factors"]) <= 4
    assert len(bp["rulePresets"]) == 2

    serialized = json.dumps(bp, ensure_ascii=False)
    assert "20万" in serialized or "社区宠物店" in serialized
    for banned in ("$5,000", "Micro-SaaS", "SMB 定制", "15 小时", "牙科"):
        assert banned not in serialized


@pytest.mark.parametrize(
    "raw_shares",
    [
        [0, 0, 0],
        [33.3, 33.3, 33.3],
        ["45%", "45%", "45%"],
        [98, 1, 1],
        [50, 40, 30, 20],
        [None, "bad", 10],
    ],
)
def test_normalize_shares_always_sums_to_100(raw_shares):
    items = [{"name": f"G{i}", "share": s} for i, s in enumerate(raw_shares)]
    norm = _normalize_shares(items)
    assert sum(x["share"] for x in norm) == 100
    assert all(isinstance(x["share"], int) and x["share"] >= 5 for x in norm)


# ---------------------------------------------------------------------------
# 3. Flask API endpoints & security gates in workflow.py
# ---------------------------------------------------------------------------


@pytest.fixture
def wf_client(monkeypatch, tmp_path):
    _stub_missing_optional_sdks()

    db_file = tmp_path / "wf_bp_test.sqlite3"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("ALLOW_ANON", "0")
    monkeypatch.setenv("INVITE_CODES", "LOKA-BP-TEST-2026")
    monkeypatch.delenv("EXPOSE_ERROR_DETAILS", raising=False)

    import app.db as db_mod
    monkeypatch.setattr(db_mod, "_engine", None)
    monkeypatch.setattr(db_mod, "_SessionLocal", None)

    import app.utils.auth as auth_mod
    monkeypatch.setattr(auth_mod, "ALLOW_ANON", False)
    monkeypatch.setattr(
        auth_mod,
        "verify_privy_token",
        lambda _tok: {"sub": "did:privy:bp_user", "linked_accounts": []},
    )

    import app.utils.rate_limit as rl_mod
    rl_mod.reset_rate_limits()

    from app import create_app
    flask_app = create_app()
    flask_app.config["DEBUG"] = False
    flask_app.config["TESTING"] = False

    from app.db import session_scope
    from app.models_db import User
    with session_scope() as s:
        s.add(User(id="did:privy:bp_user", email="bp@example.com"))

    return flask_app.test_client()


def test_workflow_blueprint_endpoints_enforce_auth_invite_and_work(wf_client, monkeypatch):
    # 1. Unauthenticated requests MUST be blocked with 401 (@login_required)
    assert wf_client.post("/api/workflow/parse-nl", json={"text": "杭州开社区宠物店"}).status_code == 401
    assert wf_client.post("/api/workflow/draft-blueprint", json={"question": "杭州开社区宠物店"}).status_code == 401

    headers = {"Authorization": "Bearer valid-jwt-bp-user"}

    # 2. Authenticated without invite MUST be blocked with 403 invite_required
    r_inv1 = wf_client.post("/api/workflow/parse-nl", json={"text": "杭州开社区宠物店"}, headers=headers)
    assert r_inv1.status_code == 403
    assert (r_inv1.get_json() or {}).get("code") == "invite_required"

    r_inv2 = wf_client.post("/api/workflow/draft-blueprint", json={"question": "杭州开社区宠物店"}, headers=headers)
    assert r_inv2.status_code == 403
    assert (r_inv2.get_json() or {}).get("code") == "invite_required"

    # 3. Redeem invite code
    redeem = wf_client.post("/api/auth/check-invite", json={"code": "LOKA-BP-TEST-2026"}, headers=headers)
    assert redeem.status_code == 200
    assert redeem.get_json()["data"]["approved"] is True

    # 4. Missing required body params return 400
    assert wf_client.post("/api/workflow/parse-nl", json={}, headers=headers).status_code == 400
    assert wf_client.post("/api/workflow/draft-blueprint", json={}, headers=headers).status_code == 400

    # 5. Mock LLM resolver to ensure fast deterministic 200 responses
    import app.services.v2_blueprint_ai as bp_mod
    monkeypatch.setattr(bp_mod, "_resolve_llm_fn", lambda *a, **kw: None)

    r_parse = wf_client.post(
        "/api/workflow/parse-nl",
        json={"text": "我想在杭州开一家社区宠物店，20万预算一年能回本吗？", "lang": "zh"},
        headers=headers,
    )
    assert r_parse.status_code == 200
    parse_body = r_parse.get_json()
    assert parse_body["success"] is True
    assert parse_body["data"]["scope"] == "personal"
    assert set(parse_body["data"]["slots"].keys()) == {"event", "target", "metric", "horizon"}

    r_draft = wf_client.post(
        "/api/workflow/draft-blueprint",
        json={
            "question": "在杭州开社区宠物店，20万预算一年能回本吗？",
            "scope": "personal",
            "slots": parse_body["data"]["slots"],
            "lang": "zh",
        },
        headers=headers,
    )
    assert r_draft.status_code == 200
    draft_body = r_draft.get_json()
    assert draft_body["success"] is True
    bp_data = draft_body["data"]
    assert len(bp_data["assumptions"]) == 4
    assert sum(a["share"] for a in bp_data["audiences"]) == 100
    assert len(bp_data["factors"]) >= 3
    assert len(bp_data["rulePresets"]) == 2


def test_horizon_utils_supports_hours_and_parse_nl_preserves_long_constraints():
    from app.services import v2_blueprint_ai as bp
    from app.services.horizon_utils import normalize_horizon, parse_horizon
    assert normalize_horizon("2h", strict=True) == "2h"
    assert normalize_horizon("2 hours", strict=True) == "2h"
    assert normalize_horizon("0h", strict=True) is None
    assert normalize_horizon("1000h", strict=True) is None
    meta = parse_horizon("2h")
    assert meta["code"] == "2h" and meta["unit"] == "h" and meta["chart_unit"] == "Hour"

    long_prompt = (
        "邻居找我做72个餐包，周五晚上7点整来取。我只有一台烤箱，傍晚5点第一盘能进炉，"
        "一盘最多18个，烤22分钟，换盘要5分钟，晾25分钟。2小时内能全接吗？"
    )
    stub = lambda _s, _u: json.dumps({
        "scope": "personal",
        "slots": {
            "event": "单烤箱17:00开烤72个餐包，每盘18个、烤22分钟、换盘5分钟、出炉晾25分钟，19:00取货",
            "target": "72个餐包排产方案",
            "metric": "最大可交付量与最早开烤时间",
            "horizon": "2 小时",
        },
        "summary": "评估单烤箱两小时内能否完成72个餐包并算出最早开烤时间。",
    }, ensure_ascii=False)
    parsed = bp.parse_natural_question(long_prompt, lang="zh", llm_fn=stub)
    assert "每盘18个" in parsed["slots"]["event"] and "晾25分钟" in parsed["slots"]["event"]
    assert parsed["slots"]["horizon"] == "2 小时"

