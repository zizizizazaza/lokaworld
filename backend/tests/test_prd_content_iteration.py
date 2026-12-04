"""Tests for the 4 PRD upgrades (2026-12-04):
1. Report Winners vs. Losers attribution (generic + repeat_attempt)
2. Realism & Market-Friction Guardrails + Phase-by-phase Failure Timeline
3. Same-starting-point Multi-Strategy 3-4 Options Comparison Matrix
4. Group Mode simulation_run OOM guard, failed-status handling, retry & salvage
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_PERSONAL_DIR = _ROOT / "app" / "services" / "personal"
if str(_PERSONAL_DIR) not in sys.path:
    sys.path.insert(0, str(_PERSONAL_DIR))
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import code_builder as cb  # noqa: E402
import decision_engine as de  # noqa: E402
import decision_model as dm  # noqa: E402
import generic_engine as ge  # noqa: E402
import life_agents as la  # noqa: E402
import report_lint as rl  # noqa: E402
import report_v2 as rv2  # noqa: E402


def _make_startup_like_generic_model(lang: str = "zh", horizon_months: int = 12, n_options: int = 2):
    """Build a declarative generic model with positive/negative events, switch, and uncertain params."""
    if n_options == 2:
        options = [
            {"id": "o1", "label": "全职做 AI 产品" if lang == "zh" else "Build AI app full-time"},
            {"id": "o2", "label": "继续打工拿年薪" if lang == "zh" else "Keep salaried job"},
        ]
    else:
        options = [
            {"id": "o1", "label": "一次性买断制" if lang == "zh" else "One-time purchase"},
            {"id": "o2", "label": "月度订阅 SaaS" if lang == "zh" else "Monthly SaaS"},
            {"id": "o3", "label": "垂直 B2B 高客单" if lang == "zh" else "Niche B2B"},
            {"id": "o4", "label": "兼职先验证" if lang == "zh" else "Validate part-time"},
        ]

    params = {
        "savings": {
            "id": "savings", "label": "启动存款" if lang == "zh" else "Starting savings",
            "kind": "money", "value": 300000.0, "low": 300000.0, "high": 300000.0,
            "source_kind": "user", "used": True,
        },
        "burn": {
            "id": "burn", "label": "每月生活成本" if lang == "zh" else "Monthly living burn",
            "kind": "money", "value": 15000.0, "low": 12000.0, "high": 20000.0,
            "source_kind": "model_estimate", "used": True,
        },
        "salary": {
            "id": "salary", "label": "在职月薪" if lang == "zh" else "Monthly salary",
            "kind": "money", "value": 30000.0, "low": 28000.0, "high": 34000.0,
            "source_kind": "user", "used": True,
        },
        "mrr_gain": {
            "id": "mrr_gain", "label": "跑通后月净收入" if lang == "zh" else "Post-PMF monthly revenue",
            "kind": "money", "value": 55000.0, "low": 25000.0, "high": 120000.0,
            "source_kind": "model_estimate", "used": True,
        },
        "p_pmf": {
            "id": "p_pmf", "label": "产品跑出自然增长概率" if lang == "zh" else "Organic PMF probability",
            "kind": "prob", "value": 0.45, "low": 0.25, "high": 0.70,
            "source_kind": "model_estimate", "used": True,
        },
        "p_cac_spike": {
            "id": "p_cac_spike", "label": "获客成本飙升概率" if lang == "zh" else "CAC spike probability",
            "kind": "prob", "value": 0.35, "low": 0.20, "high": 0.55,
            "source_kind": "model_estimate", "used": True,
        },
        "p_quit": {
            "id": "p_quit", "label": "现金紧张中途止损概率" if lang == "zh" else "Cash crunch early stop prob",
            "kind": "prob", "value": 0.25, "low": 0.15, "high": 0.40,
            "source_kind": "model_estimate", "used": True,
        },
        "cac_loss": {
            "id": "cac_loss", "label": "获客投放损耗" if lang == "zh" else "Acquisition spend loss",
            "kind": "money", "value": 90000.0, "low": 50000.0, "high": 140000.0,
            "source_kind": "model_estimate", "used": True,
        },
        "b2b_deal": {
            "id": "b2b_deal", "label": "B2B 客户月均回款" if lang == "zh" else "B2B monthly deal flow",
            "kind": "money", "value": 42000.0, "low": 15000.0, "high": 85000.0,
            "source_kind": "model_estimate", "used": True,
        },
        "side_rev": {
            "id": "side_rev", "label": "兼职产品月副业收入" if lang == "zh" else "Part-time side revenue",
            "kind": "money", "value": 12000.0, "low": 4000.0, "high": 28000.0,
            "source_kind": "model_estimate", "used": True,
        },
    }

    baseline = {
        "o1": {"money": {"monthly": "-burn", "upfront": -30000.0}},
        "o2": {"money": {"monthly": ["salary", "-burn"] if n_options == 2 else "-burn", "upfront": 0.0}},
    }
    if n_options == 4:
        baseline["o2"] = {"money": {"monthly": "-burn", "upfront": -15000.0}}
        baseline["o3"] = {"money": {"monthly": "-burn", "upfront": -25000.0}}
        baseline["o4"] = {"money": {"monthly": ["salary", "-burn", "side_rev"], "upfront": -5000.0}}

    events = [
        {
            "id": "ev_pmf",
            "label": "产品跑出 PMF 与自然增长" if lang == "zh" else "Product hits organic PMF",
            "option": "o1",
            "prob": "p_pmf",
            "window": [2, min(8, horizon_months)],
            "effects": [{"dimension": "money", "monthly": "mrr_gain"}],
            "switch_to": None, "after": None, "group": None,
        },
        {
            "id": "ev_cac",
            "label": "获客成本飙升且转化不及预期" if lang == "zh" else "CAC spikes with weak conversion",
            "option": "o1",
            "prob": "p_cac_spike",
            "window": [1, min(6, horizon_months)],
            "effects": [{"dimension": "money", "once": "-cac_loss"}],
            "switch_to": None, "after": None, "group": None,
        },
        {
            "id": "ev_stop",
            "label": "现金流承压被迫中途止损" if lang == "zh" else "Cash pressure forces early stop",
            "option": "o1",
            "prob": "p_quit",
            "window": [4, min(10, horizon_months)],
            "effects": [{"dimension": "money", "once": -40000.0}],
            "switch_to": "o2" if n_options == 2 else "o4",
            "after": None, "group": None,
        },
    ]
    if n_options == 4:
        events.extend([
            {
                "id": "ev_saas_grow",
                "label": "订阅复购率达标进入复利" if lang == "zh" else "SaaS retention compounds",
                "option": "o2",
                "prob": "p_pmf",
                "window": [3, min(10, horizon_months)],
                "effects": [{"dimension": "money", "monthly": "mrr_gain"}],
                "switch_to": None, "after": None, "group": None,
            },
            {
                "id": "ev_b2b_land",
                "label": "签下首批付费 B2B 标杆客户" if lang == "zh" else "Lands anchor B2B customers",
                "option": "o3",
                "prob": "p_pmf",
                "window": [2, min(9, horizon_months)],
                "effects": [{"dimension": "money", "monthly": "b2b_deal"}],
                "switch_to": None, "after": None, "group": None,
            },
        ])

    return {
        "template": "generic",
        "lang": lang,
        "currency": "CNY" if lang == "zh" else "USD",
        "summary": "AI 小应用商业化策略推演" if lang == "zh" else "AI app monetization decision",
        "horizon_months": horizon_months,
        "options": options,
        "dimensions": [{"id": "money", "label": "期末净资产" if lang == "zh" else "Ending net worth",
                        "kind": "money", "weight": 5, "better": "higher"}],
        "params": params,
        "comparison_mode": "weighted",
        "shared": {"upfront": "savings", "monthly": None},
        "baseline": baseline,
        "events": events,
        "holdings": [],
        "cash_return": None,
        "variants": [{"key": "v1", "label": "获客概率提升" if lang == "zh" else "Higher PMF odds",
                      "change": {"p_pmf": 0.65}}],
    }


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_req1_and_req2b_winners_vs_losers_and_failure_timeline(lang):
    model = _make_startup_like_generic_model(lang=lang, horizon_months=12, n_options=2)
    res = ge.run_model(model, sims=1500, seed=42, with_flips=True)

    # Req 1: Attribution exists and accurately identifies positive vs negative events
    attr = res.get("attribution")
    assert attr is not None
    focus = attr["focus_option"]
    info = attr["per_option"][focus]
    assert info["n_total"] == 1500
    assert info["n_winners"] > 0 and info["n_losers"] > 0
    assert len(info["success_factors"]) >= 1
    assert len(info["failure_drivers"]) >= 1

    o1_attr = attr["per_option"]["o1"]
    succ_ids = {x["id"] for x in o1_attr["success_factors"]}
    fail_ids = {x["id"] for x in o1_attr["failure_drivers"]}
    assert succ_ids.isdisjoint(fail_ids), f"Success & failure factors overlap: {succ_ids & fail_ids}"
    ev_by_id = {e["id"]: e for e in o1_attr["events"]}
    assert ev_by_id["ev_pmf"]["rate_win"] > ev_by_id["ev_pmf"]["rate_lose"]
    assert ev_by_id["ev_cac"]["rate_lose"] > ev_by_id["ev_cac"]["rate_win"]
    assert len(o1_attr["watersheds"]) >= 1

    # Req 2b: Failure Timeline breaks down M1-3 / M4-6 / M7-12
    ft = res.get("failure_timeline")
    assert ft is not None
    o1_ft = ft["per_option"]["o1"]
    assert [p["label_zh"] for p in o1_ft["phases"]] == ["M1–3", "M4–6", "M7–12"]
    assert o1_ft["total_fail_rate"] > 0.1
    assert any(p["top_causes"] for p in o1_ft["phases"])

    # Report renders cleanly and passes report_lint with zero issues
    intake = {"lang": lang, "template": "generic", "summary": model["summary"]}
    world = {"summary": "test world", "nodes": []}
    rep = rv2.build_generic_report("test", intake, world, {"model": model}, None, res, use_llm=False)
    md = rep["markdown"]
    if lang == "zh":
        assert "成败分层归因（Winners vs. Losers）" in md
        assert "死亡谷时间线" in md
        assert "M1–3" in md and "M4–6" in md and "M7–12" in md
    else:
        assert "Winners vs. Losers Attribution" in md
        assert "Failure Timeline" in md
        assert "M1–3" in md and "M4–6" in md and "M7–12" in md
    issues = rl.lint_report(md, model=model, lang=lang, render=False)
    assert issues == [], f"report_lint failed for lang={lang}: {issues}"


def test_positive_event_only_model_still_produces_failure_timeline():
    model = _make_startup_like_generic_model(lang="zh", horizon_months=12, n_options=2)
    # Keep ONLY positive breakout event (no adverse event, no switch, savings > 12*burn)
    model["events"] = [e for e in model["events"] if e["id"] == "ev_pmf"]
    res = ge.run_model(model, sims=1000, seed=123, with_flips=False)
    ft = res.get("failure_timeline")
    assert ft is not None
    o1_ft = ft["per_option"]["o1"]
    assert o1_ft["total_fail_rate"] > 0.1
    assert any(p["top_causes"] for p in o1_ft["phases"])
    intake = {"lang": "zh", "template": "generic", "summary": model["summary"]}
    rep = rv2.build_generic_report("test", intake, {"summary": "w", "nodes": []}, {"model": model}, None, res, use_llm=False)
    assert "死亡谷时间线" in rep["markdown"]
    assert "窗口期内未达成" in rep["markdown"]
    assert rl.lint_report(rep["markdown"], model=model, lang="zh", render=False) == []


def test_req1_and_req2b_startup_repeat_attempt_template():
    prof = de.Profile(age=38, prior_failures=3, savings=36000, monthly_burn=4000,
                      offer_salary=150000, attempt_months=18, horizon_years=5, currency="USD")
    assm = de.Assumptions()
    res = de.run_decision(prof, assm, sims=2000, seed=7)
    assert "attribution" in res and "failure_timeline" in res
    assert res["attribution"]["n_total"] == 2000
    assert len(res["failure_timeline"]["phases"]) == 4  # M1-3, M4-6, M7-12, M13-18

    intake = {
        "template": "repeat_attempt",
        "profile_info": {"lang": "zh", "summary": "创业 vs 接 Offer", "profile": res["profile"]},
    }
    rep = rv2.build_startup_report("test", intake, {"summary": "w", "nodes": []}, {}, None, res, use_llm=False)
    assert "成败分层归因（Winners vs. Losers）" in rep["markdown"]
    assert "死亡谷时间线" in rep["markdown"]
    issues = rl.lint_report(rep["markdown"], model=None, lang="zh", render=False)
    assert issues == [], f"startup report_lint failed: {issues}"


def test_req2a_realism_guardrails_present_in_prompts():
    for prompt in (
        la._cast_sys("zh"),
        la._group_sys("zh"),
        la._agent_sys("en"),
        dm._model_sys("zh"),
        cb._sys("zh"),
    ):
        assert "REALISM & MARKET FRICTION" in prompt
    assert "quiet quitting" in la._group_sys("en").lower() or "quiet-quit" in la._cast_sys("en").lower()


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_req3_multi_strategy_4_options_matrix_and_lint(lang):
    assert "MULTI-STRATEGY MODE" in dm._intake_sys(lang)
    model = _make_startup_like_generic_model(lang=lang, horizon_months=12, n_options=4)
    res = ge.run_model(model, sims=1200, seed=99, with_flips=True)
    assert len(res["options"]) == 4
    assert len(res["ranking"]) == 4

    intake = {"lang": lang, "template": "generic", "summary": model["summary"]}
    rep = rv2.build_generic_report("test", intake, {"summary": "w", "nodes": []}, {"model": model}, None, res, use_llm=False)
    md = rep["markdown"]
    if lang == "zh":
        assert "多策略横向对比矩阵" in md
    else:
        assert "Multi-Strategy Comparison Matrix" in md
    assert "#1" in md and "#4" in md
    issues = rl.lint_report(md, model=model, lang=lang, render=False)
    assert issues == [], f"4-option report_lint failed ({lang}): {issues}"


def _load_workflow_nodes():
    """Import workflow_nodes.py without triggering app/__init__.py's optional openai import."""
    import importlib.util
    import logging
    import types

    # Provide lightweight package stubs only when openai is absent in the local test env
    try:
        import app.services.workflow_nodes as wn
        return wn
    except ModuleNotFoundError:
        pass

    pkg_app = types.ModuleType("app")
    pkg_app.__path__ = [str(_ROOT / "app")]
    pkg_services = types.ModuleType("app.services")
    pkg_services.__path__ = [str(_ROOT / "app" / "services")]
    pkg_utils = types.ModuleType("app.utils")
    pkg_utils.__path__ = [str(_ROOT / "app" / "utils")]
    mod_logger = types.ModuleType("app.utils.logger")
    mod_logger.get_logger = lambda name="test": logging.getLogger(name)
    mod_locale = types.ModuleType("app.utils.locale")
    mod_locale.get_locale = lambda: "en"
    mod_locale.set_locale = lambda _l: None
    mod_locale.t = lambda key, **kw: key
    pkg_models = types.ModuleType("app.models")
    pkg_models.__path__ = [str(_ROOT / "app" / "models")]
    mod_openai = types.ModuleType("openai")
    mod_openai.OpenAI = object
    mod_wf = types.ModuleType("app.models.workflow")
    mod_wf.WorkflowNode = object
    mod_wf.WorkflowDAG = object

    stubs = {
        "openai": mod_openai,
        "app": pkg_app,
        "app.services": pkg_services,
        "app.utils": pkg_utils,
        "app.utils.logger": mod_logger,
        "app.utils.locale": mod_locale,
        "app.models": pkg_models,
        "app.models.workflow": mod_wf,
    }
    saved_mods = {k: sys.modules.get(k) for k in stubs}
    try:
        sys.modules.update(stubs)
        spec = importlib.util.spec_from_file_location(
            "app.services.workflow_nodes",
            str(_ROOT / "app" / "services" / "workflow_nodes.py"),
        )
        mod = importlib.util.module_from_spec(spec)
        sys.modules["app.services.workflow_nodes"] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        for k, prev in saved_mods.items():
            if prev is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = prev
        sys.modules.pop("app.services.workflow_nodes", None)


def test_req4_sim_platform_memory_auto_guard(tmp_path, monkeypatch):
    wn = _load_workflow_nodes()

    ctx = SimpleNamespace(agent_count=150, run_dir=tmp_path)

    # Explicit env override wins
    monkeypatch.setenv("SIM_PLATFORM", "parallel")
    assert wn._resolve_sim_platform(ctx) == "parallel"
    monkeypatch.setenv("SIM_PLATFORM", "reddit")
    assert wn._resolve_sim_platform(ctx) == "reddit"

    # Auto mode: 150 agents on 15 GB host -> twitter single-platform to prevent OOM
    monkeypatch.delenv("SIM_PLATFORM", raising=False)
    with patch.object(wn, "_host_memory_gb", return_value=(15.0, 9.5)):
        assert wn._resolve_sim_platform(ctx) == "twitter"

    # Auto mode: low available RAM (< 8 GB) even with 30 agents -> twitter
    ctx_small = SimpleNamespace(agent_count=30, run_dir=tmp_path)
    with patch.object(wn, "_host_memory_gb", return_value=(32.0, 5.5)):
        assert wn._resolve_sim_platform(ctx_small) == "twitter"

    # Auto mode: plenty of RAM & small agent count -> parallel
    with patch.object(wn, "_host_memory_gb", return_value=(32.0, 22.0)):
        assert wn._resolve_sim_platform(ctx_small) == "parallel"


def test_req4_handle_simulation_run_retries_parallel_failure_and_salvages_partial(tmp_path, monkeypatch):
    wn = _load_workflow_nodes()

    # Case A: parallel fails on round 2 -> automatically retries in twitter mode and completes
    monkeypatch.setenv("SIM_PLATFORM", "parallel")
    starts = []
    poll_seq = iter([
        {"data": {"runner_status": "running", "current_round": 2, "total_rounds": 10}},
        {"data": {"runner_status": "failed", "current_round": 2, "total_rounds": 10, "error": "进程退出码: -9 [OOM_KILLED / SIGKILL]"}},
        {"data": {"runner_status": "completed", "current_round": 10, "total_rounds": 10, "total_actions_count": 40}},
    ])
    saved = {}

    class DummyCtx:
        simulation_id = "sim_test_1"
        max_rounds = 10
        poll_interval = 0.01
        agent_count = 120
        run_dir = tmp_path

        def check_cancel(self):
            pass

        def emit(self, *_a, **_kw):
            pass

        def emit_event(self, *_a, **_kw):
            pass

        def save(self, name, payload):
            saved[name] = payload

        def post_json(self, path, body):
            starts.append(body["platform"])
            return {"success": True, "data": {"platform": body["platform"]}}

        def get(self, path, params=None):
            if path.endswith("/run-status"):
                return next(poll_seq)
            if path.endswith("/actions"):
                return {"success": True, "data": {"actions": []}}
            return {"success": True, "data": {}}

    node = SimpleNamespace(id="simulation_run")
    with patch.object(wn, "_run_baseline_sim"):
        wn.handle_simulation_run(DummyCtx(), node)
    assert starts == ["parallel", "twitter"]
    assert saved["04b_run_status_final.json"]["runner_status"] == "completed"

    # Case B: single-platform fails late at round 6/10 with recorded actions -> salvages cleanly
    monkeypatch.setenv("SIM_PLATFORM", "twitter")
    saved.clear()
    poll_seq2 = iter([
        {"data": {"runner_status": "running", "current_round": 6, "total_rounds": 10, "total_actions_count": 180}},
        {"data": {"runner_status": "failed", "current_round": 6, "total_rounds": 10, "total_actions_count": 180, "error": "killed"}},
    ])

    class SalvageCtx(DummyCtx):
        def get(self, path, params=None):
            if path.endswith("/run-status"):
                return next(poll_seq2)
            if path.endswith("/actions"):
                return {"success": True, "data": {"actions": []}}
            return {"success": True, "data": {}}

    with patch.object(wn, "_run_baseline_sim"):
        wn.handle_simulation_run(SalvageCtx(), node)
    assert saved["04b_run_status_final.json"].get("salvaged") is True
    assert saved["04b_run_status_final.json"].get("salvaged_at_round") == 6
