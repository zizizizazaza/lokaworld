"""Offline V2.8.3 path diagnostics. No application startup, API keys or service calls."""
import importlib
import logging
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest


ns = "_paths283"
for suffix in ("", ".services", ".utils", ".utils.logger"):
    pkg = types.ModuleType(ns + suffix)
    pkg.__path__ = [str(Path(__file__).resolve().parents[1] / "app" / suffix.strip("."))]
    sys.modules[pkg.__name__] = pkg
sys.modules[ns + ".utils.logger"].get_logger = logging.getLogger
engine = importlib.import_module(ns + ".services.v2_engine")
pub = importlib.import_module(ns + ".services.v2_publication")
decisions = importlib.import_module(ns + ".services.v2_decisions")
stats = importlib.import_module(ns + ".services.v2_statistics")


def test_paired_outcomes_use_the_original_order():
    # Same marginal profit rates. Pairing changes joint downside.
    a = np.tile([-1, -1, 1, 1], 100)
    for b, expected in [(a, .5), (np.roll(a, 1), .25), (-a, 0)]:
        best = np.maximum(a, b)
        risk = decisions.paired_downside(best, a)["path_risk"]
        assert risk["all_loss_prob"] == expected
        assert risk["negative_demand_shock"]["no_profit_prob"] == expected * 2
    assert decisions.paired_downside([0, 0])["path_risk"]["all_loss_prob"] == 0


def test_orders_select_one_path_subset_and_split_ties():
    orders = np.tile([7, 8, 10, 11], 100)
    net = orders * 40 - 400
    best = np.maximum(net, 0)
    ties = 1 + (net == 0)
    result = decisions._order_condition(orders, net, best, ties, 8, 12)
    assert result["hits"] == 300 and result["draws"] == 400
    assert result["positive_prob"] == pytest.approx(1/3)
    assert result["rank_prob"] == pytest.approx(.5)
    for k, expected in [(12, "insufficient"), (13, "unreachable"), (True, "invalid"), (1.5, "invalid")]:
        result = decisions._order_condition(orders, net, best, ties, k, 12)
        assert result["status"] == expected and "positive_prob" not in result
    sparse = decisions._order_condition(orders[:80], net[:80], best[:80], ties[:80], 8, 12)
    assert sparse["hits"] == 60 and "rank_prob" not in sparse


def solve(plans):
    w = engine.build_v2_world("Compare options", scope="personal", time_horizon="12m", llm_fn=lambda *_: "{}",
                              slots=dict(event="维持现状", target="A vs B", plans=plans, metric="净收益排名第一的概率"))
    return w, engine.run_v2_quant_stage(w)


def test_new_condition_does_not_change_forecast_or_pool_selected_options():
    history = dict(trials=100, paid=20, capacity=25, fixed_cost=400, unit_contribution=40,
                   opportunities=80, comparable=True, as_of=datetime.now(timezone.utc).date().isoformat(), horizon="12m")
    a, b = [dict(label=name, currency="EUR", sales=history.copy()) for name in ("A", "B")]
    _, base = solve([a, b])
    a["sales"]["order_threshold"] = 20
    w, q = solve([a, b])
    pid = next(r["id"] for r in q["plan_comparison"] if r["label"] == "A")
    assert q["bars_numeric"] == base["bars_numeric"]
    assert q["statistics"] == solve([b, a])[1]["statistics"]
    assert q["headline_num"] == 50
    condition = q["statistics"]["conditions"][pid]
    assert condition["positive_prob"] == 1 and .5 < condition["rank_prob"] < 1
    assert set(q["statistics"]["conditions"]) == {pid}
    for lang, phrase in [("zh", "至少交付 20 单"), ("en", "at least 20 orders")]:
        metric, display, *_ = pub._facts(w, q, lang)
        assert display == "50%"
        assert phrase in " ".join(pub._accounting(w, q, metric, lang))


def test_common_shock_diagnostic_reuses_draws_and_skips_fixed_inputs():
    plans = [dict(label=s, currency="USD", cost=100, base_return=100, conversion=.2, risk=.3)
             for s in ("A", "B")]
    w, q = solve(plans)
    risk = q["statistics"]["path_risk"]
    weak = risk["negative_demand_shock"]
    assert weak["status"] == "ok" and 0 < weak["hits"] < risk["draws"]
    assert weak["no_profit_prob"] > risk["no_profit_prob"]
    assert solve(plans[::-1])[1]["statistics"] == q["statistics"]
    _, fixed = solve([dict(p, risk=0) for p in plans])
    assert fixed["headline_num"] == 50
    assert fixed["statistics"]["path_risk"] == dict(draws=1000, all_loss_count=0, no_profit_count=1000,
                                                     all_loss_prob=0, no_profit_prob=1)


def test_annual_recent_error_is_diagnostic_only():
    ind = types.SimpleNamespace(low=0, high=100, unit="%")
    history = list(range(35, 55)) + [54, 54]
    before = stats.fit_annual(ind, history, 2)
    diagnostics = {}
    assert stats.fit_annual(ind, history, 2, diagnostics=diagnostics) == before
    assert diagnostics["baseline_value"] == 54
    assert diagnostics["recent_mae"]["persistence"] == pytest.approx(1)
    assert diagnostics["recent_folds"] == 3


@pytest.mark.parametrize("warning", ["另有失访", "仅统计应答者", "模拟数据", "分母不详",
                                    "入组120人，完成随访100人", "完成随访81人"])
def test_local_percentage_fallback_must_not_bypass_cohort_checks(warning):
    question = f"过去90天，样本量为100，退款率为15%，{warning}"
    w = engine.build_v2_world(question, time_horizon="90d", llm_fn=lambda *_: "{}",
                              slots=dict(event=question, target="下批用户", metric="退款率"))
    q = engine.run_v2_quant_stage(w)
    assert q["metric"]["tier"] != "direct" and q["metric"]["sample_risk"]
