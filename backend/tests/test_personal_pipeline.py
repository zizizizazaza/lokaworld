"""Personal-decision mode wiring: profile extraction, report guards, the fixed
DAG, the four workflow handlers end to end (LLM stubbed), and the /plan,
/refine and /analyze-personal endpoints.

openai / zep_cloud are not installed on every dev host; they are stubbed so the
real app modules import. Nothing here calls a network."""

import importlib.abc
import importlib.machinery
import json
import re
import sys
import types
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


class _Stub(types.ModuleType):
    __path__ = []

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return type(name, (Exception,), {})


class _StubFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def __init__(self, tops):
        self.tops = tops

    def find_spec(self, name, path, target=None):
        if name.split(".")[0] in self.tops:
            return importlib.machinery.ModuleSpec(name, self)
        return None

    def create_module(self, spec):
        return _Stub(spec.name)

    def exec_module(self, module):
        pass


def _absent(top):
    if top in sys.modules:          # another test module already stubbed it
        return False
    try:
        return importlib.util.find_spec(top) is None
    except ValueError:
        return False


_missing = {t for t in ("openai", "zep_cloud", "jwt") if _absent(t)}
if _missing:
    sys.meta_path.insert(0, _StubFinder(_missing))

from app.services.personal import person_profile as pf          # noqa: E402
from app.services.personal import decision_report as dr         # noqa: E402
from app.services.personal import pipeline as pp                # noqa: E402
from app.services import workflow_nodes as wn                   # noqa: E402
from app.services.workflow_planner import plan_personal_dag     # noqa: E402
from app.models.workflow import WorkflowDAG                     # noqa: E402

Q = ("主角：38 岁，做过 4 个产品都没做起来，存款还剩 4 万美元，手上有一份年薪 15 万的录用通知。"
     "岔路：再花 18 个月做第 5 个，还是接下这份工作。")

PROFILE_JSON = json.dumps({
    "summary": "38岁，第5次创业还是接工作", "age": 38, "prior_failures": 4,
    "prior_successes": 0, "savings": 40000, "monthly_burn": None,
    "offer_salary": 150000, "attempt_months": 18, "horizon_years": None,
    "currency": "USD", "option_try": "做第5个", "option_safe": "接工作",
    "variants": []}, ensure_ascii=False)

WORLD_JSON = json.dumps({
    "summary": "一个人的岔路", "nodes": [
        {"id": "self", "name": "主角", "kind": "self", "role": "决策者", "influence": 5},
        {"id": "employer", "name": "录用公司", "kind": "organization", "role": "年薪", "influence": 4},
        {"id": "market", "name": "目标市场", "kind": "market", "role": "需求", "influence": 4},
        {"id": "funding", "name": "融资环境", "kind": "channel", "role": "冷热", "influence": 3}],
    "edges": [{"from": "funding", "to": "self", "mechanism": "钱", "strength": 3},
              {"from": "employer", "to": "self", "mechanism": "offer", "strength": 4}],
    "key_variables": ["跑道"], "risks": ["家庭"]}, ensure_ascii=False)

ASSM_JSON = json.dumps({"params": {
    "base_success_rate": {"value": 0.15, "low": 0.08, "high": 0.25, "source": "model estimate",
                          "rationale": "经验"},
    "monthly_burn": {"value": 4500, "low": 3500, "high": 6000, "source": "model estimate"}},
    "market_regimes": [{"name": "冷", "prob": 0.3, "multiplier": 0.6},
                       {"name": "常", "prob": 0.5, "multiplier": 1.0},
                       {"name": "热", "prob": 0.2, "multiplier": 1.4}]}, ensure_ascii=False)

NARRATIVE_JSON = json.dumps({
    "framing": "钱只够撑 8.9 个月，这是结论的关键。成功一次要值 9999 万美元。",
    "stories": {"success": "你做成了。", "ran_out": "你的钱烧完了。"},
    "world_note": "录用公司最重要。"}, ensure_ascii=False)


INTAKE_JSON = json.dumps({"kind": "decision", "template": "repeat_attempt", "summary": "第5次还是接工作",
                          "options": [{"label": "做第5个"}, {"label": "接工作"}], "inputs": [], "dimensions": []},
                         ensure_ascii=False)

CAST_JSON = json.dumps({
    "protagonist": {"name": "主角", "persona": "连续创业者",
                    "choices": [{"id": "push", "label": "继续推进", "effects": {"monthly_burn": -0.5}},
                                {"id": "wait", "label": "观望", "effects": {}}]},
    "agents": [{"id": "investor", "name": "天使投资人", "node": "funding", "kind": "organization",
                "persona": "看重数据", "choices": [{"id": "invest", "label": "投资", "effects": {"base_success_rate": 1}},
                                                   {"id": "pass", "label": "不投", "effects": {"base_success_rate": -1}}]},
               {"id": "recruiter", "name": "录用公司HR", "node": "employer", "kind": "organization",
                "persona": "想招人", "choices": [{"id": "hold", "label": "保留offer", "effects": {"reemploy_salary_factor": 1}},
                                                 {"id": "wait", "label": "观望", "effects": {}}]}]},
    ensure_ascii=False)


def fake_llm(system, user):
    if "You read a PERSONAL DECISION question" in system:
        return INTAKE_JSON
    if "You cast the AGENTS" in system:
        return CAST_JSON
    if "You create the individual MEMBERS" in system:
        return '{"members": []}'                      # → role-name fallback members
    if "You play the MEMBERS" in system:
        ids = re.findall(r"^- (\S+?): ", user, flags=re.M)
        investor = "天使投资人" in user.split("\n")[0]
        return json.dumps({"members": [
            {"id": i, "choice": "invest" if investor else "wait",
             "probs": {"invest": 0.8, "pass": 0.2} if investor else {"wait": 1},
             "say": "数据还行，先投一点。" if investor else "再看看。"} for i in ids]}, ensure_ascii=False)
    if "You play ONE role" in system:
        return '{"choice": "push", "probs": {"push": 1}, "say": "继续。"}'
    if "You write short prose for a personal decision report" in system:
        return '{"framing": "", "stories": {"A": "你撑了一阵。"}, "world_note": ""}'
    if "extract a structured profile" in system:
        return PROFILE_JSON
    if "WORLD BUILDER" in system:
        return WORLD_JSON
    if "ASSUMPTIONS" in system:
        return ASSM_JSON
    if "connective prose" in system:
        return NARRATIVE_JSON
    raise AssertionError("unexpected prompt: " + system[:80])


# ───────────────────────────────────────────────────────────── profile ──

def test_extract_profile_copies_numbers_and_lists_missing():
    info = pf.extract_profile(Q, fake_llm)
    assert info["lang"] == "zh"
    p = info["profile"]
    assert (p["age"], p["prior_failures"], p["savings"], p["offer_salary"], p["attempt_months"]) == \
        (38, 4, 40000, 150000, 18)
    assert p["horizon_years"] == 10                 # default when unstated
    assert info["missing"] == ["monthly_burn"]
    assert "monthly_burn" not in info["provided"]
    keys = [v["key"] for v in info["variants"]]
    assert keys == ["small_success", "double_savings"]
    assert info["variants"][1]["profile"]["savings"] == 80000


def test_extract_profile_never_invents_on_llm_failure():
    def broken(s, u):
        raise RuntimeError("down")
    info = pf.extract_profile(Q, broken)
    assert set(info["missing"]) == set(pf.REQUIRED)


def test_normalize_keeps_user_variants_and_provided():
    info = pf.normalize({"profile": {"savings": 1, "prior_failures": 2, "offer_salary": 3,
                                     "attempt_months": 4, "monthly_burn": 5},
                         "provided": ["savings"],
                         "variants": [{"key": "k", "label": "L", "profile": {"savings": 9, "bogus": 1}}]},
                        "q")
    assert info["provided"] == ["savings"] and info["missing"] == []
    assert info["variants"] == [{"key": "k", "label": "L", "profile": {"savings": 9.0}}]


# ────────────────────────────────────────────────────────────── report ──

def test_narrative_audit_strips_invented_numbers():
    allowed = {"8.9"}
    t = "钱只够撑 8.9 个月。成功一次要值 9999 万美元。"
    assert dr._bad_numbers(t, allowed) == ["9999"]
    assert dr._strip_bad_sentences(t, allowed) == "钱只够撑 8.9 个月。"


def test_protect_cjk_quotes_leaves_exhibits_alone():
    md = '他说“真实成功率”和"中文引号"。\n[[exhibit]]{"type":"comparison","series":[{"label":"做成了"}]}[[/exhibit]]'
    out = dr.protect_cjk_quotes(md)
    assert "「真实成功率」" in out and "「中文引号」" in out
    assert '{"label":"做成了"}' in out


def test_missing_profile_raises_instead_of_defaulting():
    info = pf.normalize({}, Q)
    with pytest.raises(pp.MissingProfileError):
        pp.engine_inputs(info, {"engine": {}, "filled_profile": {}})


# ─────────────────────────────────────────────────────────── DAG model ──

def test_personal_dag_is_fixed_and_valid():
    dag = plan_personal_dag(Q, personal_profile={"profile": {"savings": 1}})
    assert dag.sim_kind == "personal"
    assert [n.tool for n in dag.nodes] == ["self_world_building", "decision_assumptions", "life_agents",
                                           "decision_engine", "decision_report"]
    assert dag.edges == [("self_world", "assumptions"), ("assumptions", "agents"),
                         ("agents", "engine"), ("engine", "report")]
    # round-trips the way /run rehydrates a DAG from the request body
    again = WorkflowDAG.model_validate(dag.model_dump())
    assert again.sim_kind == "personal" and again.personal_profile == {"profile": {"savings": 1}}


def test_old_dags_default_to_economic():
    dag = WorkflowDAG.model_validate({
        "workflow_id": "wf_x", "question": "q", "mode": "sandbox", "agent_count": 5,
        "max_rounds": 1, "nodes": [{"id": "a", "name": "a", "description": "d",
                                    "type": "single-agent"}]})
    assert dag.sim_kind == "economic" and dag.personal_profile is None


# ──────────────────────────────────────────────────────────── handlers ──

def _ctx(tmp_path, profile=None):
    ctx = wn.NodeContext(run_dir=tmp_path, requirement=Q, backend_url="http://x",
                         agent_count=5, max_rounds=1)
    ctx.sim_kind = "personal"
    ctx.personal_profile = profile
    ctx.project_id = "proj_test"            # skip ProjectManager (writes to uploads)
    events = []
    ctx.emit_event_cb = lambda t, d, n=None: events.append((t, d))
    return ctx, events


@pytest.fixture
def stub_llm(monkeypatch):
    monkeypatch.setattr(wn, "_personal_llm", lambda mt, temp: fake_llm)
    from app.services.personal import decision_report as _dr
    monkeypatch.setattr(_dr, "write_narrative", _dr.write_narrative)  # real audit path
    from app.services import web_search
    monkeypatch.setattr(web_search, "is_configured", lambda: False)
    # keep the engine fast in tests
    from app.services.personal import pipeline_v2 as p2
    real = p2.run_any_engine
    monkeypatch.setattr(p2, "run_any_engine", lambda *a, **k: real(*a, **{**k, "sims": 2000}))


def test_handlers_run_end_to_end(tmp_path, stub_llm, monkeypatch):
    # decision_report's own LLM default is replaced by the handler's complete_fn
    ctx, events = _ctx(tmp_path)          # no card → the question is analyzed
    dag = plan_personal_dag(Q)
    for node in dag.nodes:
        wn.dispatch_node(ctx, node)

    for f in (pp.F_PROFILE, pp.F_WORLD, pp.F_ASSUMPTIONS, pp.F_DECISION, "00_decision_intake.json",
              "07_life_agents.json", "05c_report.md", "05b_report.json"):
        assert (tmp_path / f).exists(), f
    types_ = [t for t, _ in events]
    order = ["personal_profile", "self_world_built", "assumptions_ready", "agents_total",
             "agent_spawned", "round_action", "round_progress", "agents_done", "decision_ready", "report_ready"]
    assert [t for t in order if t in types_] == order
    assert [t for t in types_ if t in ("personal_profile", "self_world_built", "assumptions_ready",
                                      "agents_done", "decision_ready", "report_ready")] ==         ["personal_profile", "self_world_built", "assumptions_ready", "agents_done", "decision_ready", "report_ready"]
    rec = json.loads((tmp_path / "07_life_agents.json").read_text(encoding="utf-8"))
    assert rec["stats"]["calls"] > 0 and rec["stats"]["failed"] == 0
    # the investor mostly invests → the base success rate moved up, inside its range
    cal = rec["calibration"]["base_success_rate"]
    assert cal["before"] < cal["after"] <= cal["high"]
    res = json.loads((tmp_path / pp.F_DECISION).read_text(encoding="utf-8"))
    # estimated (4500, range 3500-6000), then pushed down by the protagonist's
    # "keep pushing" choice — inside the range, and still flagged as filled
    assert 3500 <= res["profile"]["monthly_burn"] < 4500
    assert res["filled_profile"] == {"monthly_burn": res["profile"]["monthly_burn"]}
    md = (tmp_path / "05c_report.md").read_text(encoding="utf-8")
    assert "9999" not in md                                 # invented number cut
    assert "个月" in md
    assert md.count("[[exhibit]]") >= 4
    assert "Agent 推演" in md and "天使投资人" in md
    assert ctx.report_markdown == md

    # the frontend payload keeps every exhibit (Chinese labels included)
    from app.services import data_adapter
    payload = data_adapter.build_report_payload(report_md=md, requirement=Q,
                                                report_json={"outline": {"title": "t"}})
    n_ex = sum(s["body"].count('class="inline-exhibit"') for s in payload["sections"])
    assert n_ex == md.count("[[exhibit]]")
    assert len(payload["sections"]) == 9


def test_handler_stops_on_missing_required_fields(tmp_path, stub_llm):
    ctx, _ = _ctx(tmp_path, profile={"profile": {"age": 38}})
    node = plan_personal_dag(Q).nodes[0]
    with pytest.raises(pp.MissingProfileError) as e:
        wn.dispatch_node(ctx, node)
    assert "savings" in str(e.value)


def test_confirmed_profile_card_wins_over_extraction(tmp_path, stub_llm):
    card = {"profile": {"age": 50, "prior_failures": 1, "savings": 300000, "monthly_burn": 5000,
                        "offer_salary": 200000, "attempt_months": 12},
            "provided": ["age", "prior_failures", "savings", "monthly_burn", "offer_salary",
                         "attempt_months"]}
    ctx, _ = _ctx(tmp_path, profile=card)
    wn.dispatch_node(ctx, plan_personal_dag(Q).nodes[0])
    info = json.loads((tmp_path / pp.F_PROFILE).read_text(encoding="utf-8"))
    assert info["profile"]["age"] == 50 and info["missing"] == []


# ──────────────────────────────────────────────────────────────── API ──

def _stub_db_if_old_sqlalchemy():
    """Hosts with SQLAlchemy < 2 cannot import app.db (DeclarativeBase). The
    endpoints tested here never touch the DB (no eager_run), so stand-ins are
    enough; inside the Docker image the real modules import."""
    try:
        from sqlalchemy.orm import DeclarativeBase  # noqa: F401
        return
    except ImportError:
        pass
    for name in ("app.db", "app.models_db"):
        sys.modules.setdefault(name, _Stub(name))


@pytest.fixture
def client(monkeypatch):
    _stub_db_if_old_sqlalchemy()
    from flask import Flask, g
    from app.utils import auth as uauth
    from app.api import auth as api_auth
    from app.api import workflow as wapi

    def _ok():
        g.user_id = "user_test"
        g.user_email = None
        return None
    monkeypatch.setattr(uauth, "_verify_or_401", _ok)
    monkeypatch.setattr(api_auth, "invite_gate_enabled", lambda: False)
    monkeypatch.setattr(wapi, "_persist_dag", lambda dag: None)
    from app.services import llm_adapter
    monkeypatch.setattr(llm_adapter, "complete", lambda s, u, **k: fake_llm(s, u))
    app = Flask(__name__)
    app.register_blueprint(wapi.workflow_bp, url_prefix="/api/workflow")
    return app.test_client()


def test_api_plan_personal_returns_fixed_dag(client):
    r = client.post("/api/workflow/plan", json={
        "question": Q, "sim_kind": "personal",
        "personal_profile": {"profile": {"savings": 40000, "prior_failures": 4}}})
    assert r.status_code == 200, r.get_json()
    d = r.get_json()["data"]
    assert d["sim_kind"] == "personal"
    assert [n["tool"] for n in d["nodes"]][0] == "self_world_building"
    assert d["personal_profile"]["profile"]["savings"] == 40000


def test_api_plan_keeps_a_v2_generic_card(client):
    card = {"kind": "decision", "template": "generic", "lang": "zh", "summary": "MBA?",
            "options": [{"id": "o1", "label": "读"}, {"id": "o2", "label": "不读"}],
            "inputs": [{"id": "salary", "label": "月薪", "value": 35000, "unit": "money_per_month", "stated": True}],
            "dimensions": [{"id": "money", "label": "钱", "kind": "money", "weight": 3}],
            "variants": [], "currency": "CNY", "sim": {"agents": 6, "rounds": 4, "storylines": 2}}
    r = client.post("/api/workflow/plan", json={"question": Q, "sim_kind": "personal", "personal_profile": card})
    assert r.status_code == 200, r.get_json()
    d = r.get_json()["data"]
    pp_ = d["personal_profile"]
    assert pp_["template"] == "generic" and pp_["inputs"][0]["value"] == 35000
    assert pp_["sim"] == {"agents": 6, "rounds": 4, "storylines": 2}
    assert d["agent_count"] == 6 and d["max_rounds"] == 4
    # and the run's first node accepts it (no startup-profile fields required)
    from app.services.personal import pipeline_v2 as p2
    assert p2.resolve_intake(Q, pp_)["template"] == "generic"


def test_api_plan_rejects_unknown_sim_kind(client):
    r = client.post("/api/workflow/plan", json={"question": Q, "sim_kind": "astrology"})
    assert r.status_code == 400


def test_api_refine_refuses_personal(client):
    wf = client.post("/api/workflow/plan", json={"question": Q, "sim_kind": "personal"}) \
        .get_json()["data"]["workflow_id"]
    r = client.post("/api/workflow/refine", json={"workflow_id": wf, "instruction": "add OASIS"})
    assert r.status_code == 400


def test_api_analyze_personal(client):
    r = client.post("/api/workflow/analyze-personal", json={"question": Q})
    assert r.status_code == 200
    d = r.get_json()["data"]
    assert d["kind"] == "decision" and d["template"] == "repeat_attempt"
    sav = next(i for i in d["inputs"] if i["id"] == "savings")
    assert sav["value"] == 40000 and sav["required"]
    burn = next(i for i in d["inputs"] if i["id"] == "monthly_burn")
    assert burn["value"] is None and burn["estimate_if_empty"] and d["missing"] == []
