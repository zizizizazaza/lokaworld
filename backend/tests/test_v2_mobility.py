"""Offline checks for supply-demand stress tests. All source data are fixtures."""
import importlib
from pathlib import Path
import sys
import types

import pytest


_ns = "_mobility_test_services"
_pkg = types.ModuleType(_ns)
_pkg.__path__ = [str(Path(__file__).resolve().parents[1] / "app" / "services")]
sys.modules[_ns] = _pkg
mobility_scenario = importlib.import_module(_ns + ".v2_mobility").mobility_scenario

ZH = "如果一线城市出租车一夜全换 Robotaxi，预测外卖骑手与出租车司机的职业存活率在12个月后会怎样？"
EN = "Robotaxis replace all taxis overnight. What happens to taxi drivers and food couriers' jobs?"
SERVICE = "More appliance repair workers join the platform. How will orders per worker change?"


def paired(topic="food delivery", **changes):
    common = dict(verified=True, eligible=True, pair_id="p1", source="https://example.org/sample",
                  scope_en="District B", as_of="2026-04-01", title=topic)
    units = dict(id="S1", value=15000, role="daily_orders", unit="orders/day", metric_en="Daily orders", **common)
    workers = dict(id="S2", value=600, role="active_workers", unit="workers", metric_en="Active workers", **common)
    workers.update(changes)
    return dict(status="ok", anchors=[workers, units])


@pytest.mark.parametrize("question", [ZH, EN, SERVICE])
def test_normalized_stress_test_without_local_data(question):
    result = mobility_scenario(dict(question=question), {})
    assert result["unit"] == "%" and "单量" in result["label_zh"]
    assert "存活率" in result["reason_zh"] and "job retention" in result["reason_en"]
    assert result["used_anchor_ids"] == []
    for scenario in result["scenario"].values():
        assert scenario["stat"] == "4.8–16.7%"
        assert scenario["stat"] in scenario["summary"]
        assert "1 − 1/(1 + g)" in str(scenario["workings"])
        assert "4.5%" in str(scenario["workings"]) and "1.10" in str(scenario["workings"])
        assert "9.1%" in scenario["cases"][1] and "9.1%" in scenario["article"]
        assert not scenario["sources"]
        assert "1,700" not in str(scenario) and "20,000" not in str(scenario)


@pytest.mark.parametrize("kwargs", [
    dict(question=ZH + "该商圈日均外卖3万单，活跃骑手约1500人。"),
    dict(question=EN + " The district has 30,000 daily orders and 1,500 active riders."),
    dict(question=EN, constraints={"daily_orders": 30000, "active_riders": 1500}),
    dict(question=ZH, daily_orders="30,000", active_riders=1500),
    dict(question=SERVICE, daily_orders=30000, active_workers=1500),
])
def test_supplied_data_take_priority(kwargs):
    result = mobility_scenario(dict(kwargs, baseline_anchors=paired()), {})
    assert result["used_anchor_ids"] == []
    for scenario in result["scenario"].values():
        assert not scenario["sources"]
        assert "30,000" in scenario["workings"][0] and "1,500" in scenario["workings"][0]
        assert "3,000" in scenario["cases"][1]


@pytest.mark.parametrize("question,topic", [(ZH, "外卖市场"), (EN, "food delivery"), (SERVICE, "appliance repair")])
def test_anchor_pair_in_one_market(question, topic):
    result = mobility_scenario(dict(question=question, baseline_anchors=paired(topic)), {})
    assert result["used_anchor_ids"] == ["S1", "S2"]
    for scenario in result["scenario"].values():
        assert len(scenario["sources"]) == 1
        assert "[S1]" in scenario["workings"][0] and "15,000" in scenario["workings"][0]
        assert "1,500" in scenario["cases"][1] and "22.73" in scenario["cases"][1]


@pytest.mark.parametrize("change", [
    dict(pair_id=""), dict(pair_id="p2"), dict(verified=False), dict(eligible=False),
    dict(source="https://example.org/different"), dict(scope_en="District A"), dict(as_of="2025-04-01"),
    dict(unit="hours"), dict(value=0), dict(value=True), dict(value=-5), dict(role="context"),
])
def test_do_not_divide_unrelated_or_invalid_counts(change):
    result = mobility_scenario(dict(question=ZH, baseline_anchors=paired(**change)), {})
    assert not result["used_anchor_ids"]
    assert "15,000" not in str(result) and "1,500" not in str(result)


def test_another_industry_cannot_reuse_rider_observations():
    result = mobility_scenario(dict(question=SERVICE, baseline_anchors=paired()), {})
    assert not result["used_anchor_ids"] and "15,000" not in str(result)


@pytest.mark.parametrize("question", [
    "Robotaxi operators' survival rates if every taxi is replaced overnight",
    "如果出租车全换 Robotaxi，司机就业率会如何变化？",
    "一夜全换Robotaxi会让出租车司机与外卖骑手的时薪变化多少？",
    "Will driverless taxis replace drivers? How does this affect vehicle maintenance?",
])
def test_unrelated_targets_do_not_get_delivery_numbers(question):
    assert mobility_scenario(dict(question=question, baseline_anchors=paired()), {}) is None


def test_ignore_partial_baseline_and_avoid_zero_division():
    result = mobility_scenario(dict(question=ZH, daily_orders=59000, active_riders=0, baseline_anchors=paired()), {})
    assert not result["used_anchor_ids"] and "59,000" not in str(result)
