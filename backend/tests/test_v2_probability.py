"""Synthetic local verification for posterior probabilities, envelopes and reporting."""
import importlib
import json
import logging
import sys
import types
from datetime import date
from pathlib import Path

import numpy as np
import pytest

ns = "_probability287"
for suffix in ("", ".services", ".utils", ".utils.logger"):
    module = types.ModuleType(ns + suffix)
    module.__path__ = [str(Path(__file__).resolve().parents[1] / "app" / suffix.strip("."))]
    sys.modules[module.__name__] = module
sys.modules[ns + ".utils.logger"].get_logger = logging.getLogger
engine = importlib.import_module(ns + ".services.v2_engine")
prob = importlib.import_module(ns + ".services.v2_probability")
pub = importlib.import_module(ns + ".services.v2_publication")


def solve(text, **slots):
    world = engine.build_v2_world(text, scope="personal", slots=slots,
                                  llm_fn=lambda *_:"{}", search_fn=lambda *_:pytest.fail("unexpected search"))
    result = engine.run_v2_quant_stage(world)
    json.dumps(result, allow_nan=False)
    return world, result


def sales(name, paid=20, **kw):
    obs = dict(horizon="12m", comparable=True, as_of=date.today().isoformat(), trials=100, paid=paid,
               opportunities=100, capacity=50, unit_contribution=60, fixed_cost=300)
    obs.update(kw)
    return dict(label=name, currency="USD", sales=obs)


def compare(*plans, metric="净收益排名第一的概率"):
    return solve("Compare plans", plans=list(plans), metric=metric, horizon="12m")


@pytest.mark.parametrize("label", ["通过率","复购率","退货率","流失率","留存率","续费率","退款率","存活率"])
def test_raw_comparison(label):
    w,q = solve(f"2024年 30天{label}：甲 35/100，乙 26/100，丙 23/100")
    c = q["comparison"]
    assert c["method"] == "group_posterior" and len(c["pairs"]) == 3
    assert q["headline_formatted"] == "35%" and len(w["plans"]) == 3
    for key in ["highest", "lowest"]:
        assert sum(r[key] for r in c["estimates"]) == pytest.approx(1)
    assert max(c["estimates"], key=lambda r:r["highest"])["id"] == w["plans"][0]["id"]
    assert max(c["estimates"], key=lambda r:r["lowest"])["id"] == w["plans"][2]["id"]
    assert len(q["parameter_audit"]["parameters"]) == 3
    assert q["comparison"] == solve(f"2024年 30天{label}：丙 23/100，甲 35/100，乙 26/100")[1]["comparison"]


def test_equal_and_statistical_precision():
    w,q = solve("2024-03 30 day retention rate: Group A 33/60, Group B 33/60")
    assert q["comparison"]["pairs"][0]["greater"] == .5
    assert [r["highest"] for r in q["comparison"]["estimates"]] == [.5,.5]
    for pack in pub.build_publications(w,q,{}, {}, {"zh":{}, "en":{}},None,parallel=False):
        assert "50.0%" in str(pack["report6"]["sec5_sensitivity"])
    def confidence(m):
        _,q = solve(f"2024 30 day completion rate: East {6*m}/{10*m}, West {5*m}/{10*m}")
        return max(row["highest"] for row in q["comparison"]["estimates"])
    assert .5 < confidence(5) < confidence(100)


@pytest.mark.parametrize("text", [
    "2025 30天留存率：东区 21/70，西区 33/30", "2025 30天留存率：甲 10/29，乙 11/39",
    "2099-01 30 day completion rate: East 40/100, West 50/100",
    "2025 30天复购率：A 21/70，A 33/50", "2025 30天复购率：A 21/70，B 30/60，C 待查",
    "2025 30天留存率：A 10/70，B 30/60，失访 14 人",
])
def test_ambiguous_groups_do_not_rank(text):
    w = engine.build_v2_world(text,llm_fn=lambda *_:"{}")
    assert not engine.run_v2_quant_stage(w).get("comparison")


def test_paired_gap_including_wait_and_strict_ties():
    p = [dict(id="alpha",label="alpha"),dict(id="beta",label="beta")]
    result = prob.paired_returns(p, [[3,5,-4,1],[3,0,1,1]], "USD")
    pair = result["pairs"][0]
    assert pair["win"] == .25 and pair["loss"] == .25 and pair["tie"] == .5
    assert pair["mean_gap"] == 0 and result["abstain_regret"] == 2.5
    assert result["estimates"][0]["regret"] == 1.25
    _,q = compare(sales("X",capacity=0), sales("Y",capacity=0))
    assert q["comparison"]["pairs"][0]["tie"] == 1
    assert "先不投入" in q["comparison"]["zh"]


def test_profit_vs_being_first():
    _,q = compare(sales("A",capacity=1),sales("B",capacity=2))
    assert q["comparison"]["method"] == "paired_returns"
    assert max(r["rank_prob"] for r in q["plan_comparison"]) > .95
    assert all(r["positive_prob"]==0 for r in q["plan_comparison"])


def test_interval_envelope():
    a,b = sales("East",28,opportunities=[90,110]), sales("West",8,unit_contribution=[50,70])
    w,q = compare(a,b)
    c = q["comparison"]
    assert q["metric"]["tier"]=="conditional" and c["method"]=="sales_envelope"
    assert c["leader"] == w["plans"][0]["id"] and not q["bars_numeric"] and q["headline_num"] is None
    assert compare(b,a)[1]["comparison"] == c
    for r in c["estimates"]:
        for key in ["rank","positive"]:
            assert 0 <= r[key][0] <= r[key][1] <= 1
    pack = pub.build_publications(w,q,{}, {}, {lang:{"quotes":[]} for lang in ("zh","en")},None,parallel=False)
    assert "24,000" in pub.markdown(pack[0], "zh")
    assert "East" in pack[1]["insight"]
    _,wide = compare(a, sales("West",8,unit_contribution=[10,1000]))
    assert not wide["comparison"]["leader"]


def test_single_bound_matches_exact_predictive_probability():
    from scipy.stats import betabinom
    _,q = compare(sales("Shop",fixed_cost=[300,900]),metric="盈利概率")
    interval = q["comparison"]["estimates"][0]["positive"]
    expected = betabinom.sf([15,5],100,20.5,80.5)
    assert np.allclose(interval,expected,atol=.012)


@pytest.mark.parametrize("field,value", [
    ("opportunities",[200,120]),("capacity",[0,1.2]),("unit_contribution",[-5,5]),
    ("fixed_cost",[0,True]),("fixed_cost",[10,12,15]),("opportunities",[100,10**8]),
    ("unit_contribution",[1.001,5]),("trials", [100,1000]),("paid",[1,4]),
    ("opportunities", [50,"90"]),("as_of","2099-01-01"),("comparable",False)])
def test_invalid_range_fails_closed(field,value):
    a = sales("A",opportunities=[90,100])
    a["sales"][field]=value
    w = engine.build_v2_world("test",slots=dict(plans=[a,sales("B")],horizon="12m",
                              metric="净收益排名第一的概率"),llm_fn=lambda *_:"{}")
    assert "comparison" not in engine.run_v2_quant_stage(w)


@pytest.mark.parametrize("count",[2,3,7,12])
def test_fixed_trial_design_is_minimal(count):
    for t in prob._pilot(count)["tests"]:
        p,n = t["min_rate"],t["trials"]
        assert count*(1-p)**n <= .05 < count*(1-p)**(n-1)
        assert t["zero_upper"] <= p


def test_capacity_tolerance():
    for row in prob._capacity()["thresholds"]:
        assert (100+row["required_pct"])/(100+row["growth_pct"]) == pytest.approx(.95)


def test_batch_tail():
    from scipy.stats import betabinom
    w,q = solve("过去30天历史样本中，200人中有38人复购，预测下批30天内复购率")
    c = q["comparison"]
    assert c["threshold"] == 38
    dist = betabinom(200,38.5,162.5)
    assert c["at_least"] == pytest.approx(dist.sf(37))
    assert dist.cdf(c["p90"]-1) < .9 <= dist.cdf(c["p90"])
    other = betabinom(200,162.5,38.5)
    assert other.cdf(c["other_p90"]-1) < .9 <= other.cdf(c["other_p90"])



def test_existing_composer_event_requires_the_same_options_and_outcome():
    event = "2024年 30天通过率：甲 35/100，乙 26/100"
    slots = dict(event=event, target="甲 vs 乙", metric="通过率", horizon="30d")
    w,q = solve("模拟", **slots)
    assert w["event"] == event and q["comparison"]["method"] == "group_posterior"
    for change in (dict(target="甲 vs 丙"), dict(metric="退款率"), dict(horizon="12m")):
        w = engine.build_v2_world("模拟", slots=dict(slots, **change),llm_fn=lambda *_:"{}")
        assert not any(p.get("cohort") for p in w["plans"])


def test_single_report_omission_uses_local_fallback():
    draft = dict.fromkeys(("title","decision","stakeholders","mechanism","sensitivity","experiment","stop"),
                          "Compare the receipts against fixed costs before renewing the contract.")
    del draft["experiment"]
    assert pub._repair_fields(lambda *_:pytest.fail("unnecessary repair"), draft,"en","report",{}) == draft
