"""Offline decision, simulation, sensitivity and model-selection contracts."""
import importlib
import logging
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ns = "_decision282"
for suffix in ("", ".services", ".utils", ".utils.logger"):
    pkg = types.ModuleType(ns + suffix)
    pkg.__path__ = [str(Path(__file__).resolve().parents[1] / "app" / suffix.strip("."))]
    sys.modules[pkg.__name__] = pkg
sys.modules[ns + ".utils.logger"].get_logger = logging.getLogger
engine = importlib.import_module(ns + ".services.v2_engine")
pub = importlib.import_module(ns + ".services.v2_publication")
decisions = importlib.import_module(ns + ".services.v2_decisions")
today = datetime.now(timezone.utc).date()


def sales(label, k):
    return dict(label=label, currency="USD", sales=dict(trials=100, paid=k, capacity=20, fixed_cost=400,
                unit_contribution=40, opportunities=80, comparable=True, as_of=today.isoformat(), horizon="12m"))


def solve(plans, metric="净收益排名第一的概率"):
    world = engine.build_v2_world("A vs B", scope="personal", time_horizon="12m", llm_fn=lambda *_:"{}",
                                  slots=dict(event="维持现状", metric=metric, target="A vs B", plans=plans))
    return world, engine.run_v2_quant_stage(world)


def test_beta_binomial_decisions():
    a, b = sales("A", 22), sales("B", 8)
    w, q = solve([a,b])
    assert q["metric"]["tier"] == "direct" and q["models_used"] == ["sales_posterior"]
    assert q["bars_numeric"][0]["label"] == "A"
    assert q["bars_numeric"] == solve([b,a])[1]["bars_numeric"]
    assert sum(x["rank_prob"] for x in q["plan_comparison"]) == pytest.approx(1)
    for lang in ["zh", "en"]:
        assert pub._facts(w, q, lang)[1] == q["headline_formatted"]
    for row in q["plan_comparison"]:
        assert row["p10"] <= row["median_outcome"] <= row["p90"]
        assert row["loss_prob"] + row["positive_prob"] <= 1.000001
        assert q["statistics"]["limits"][row["id"]]["minimum"] == 11


def test_no_profitable_orders_even_if_ranked_first():
    a, b = sales("A", 100), sales("B", 100)
    for p in (a,b):
        p["sales"]["capacity"] = 0
    _, q = solve([a,b])
    assert q["headline_num"] == 50 and len(q["headline_ids"]) == 2
    _, q = solve([a,b], "盈利概率")
    assert q["headline_num"] == 0
    assert all(r["status"] == "capacity" for r in q["statistics"]["limits"].values())


@pytest.mark.parametrize("key,value", [
    ("paid", 101), ("paid", True), ("trials", 29), ("horizon", "2m"),
    ("opportunities", -1), ("capacity", 2.5), ("unit_contribution", 0),
    ("fixed_cost", float("nan")), ("comparable", False),
    ("as_of", (today+timedelta(days=1)).isoformat()), ("as_of", "2002-01-01")])
def test_no_simulation_with_invalid_sales(key, value):
    a = sales("A", 23)
    a["sales"][key] = value
    assert solve([a, sales("B", 4)])[1]["metric"]["tier"] != "direct"


def test_boundaries():
    assert decisions.order_boundary(115, 12.5, 10, 10) == dict(minimum=11, match_or_exceed=10,
                                                             status="capacity", capacity=10)
    assert decisions.order_boundary(0, 1, -20)["minimum"] == 0
    assert decisions.order_boundary(10, 0)["minimum"] is None
    assert decisions.order_boundary(10, -1)["status"] == "nonpositive"


def test_sales_thresholds_and_morris_are_local():
    w = engine.build_v2_world("兼职创业", scope="personal", time_horizon="12m", llm_fn=lambda *_:"{}",
        slots=dict(event="我用 $2400 每周兼职 10h 做副业", metric="净收益排名第一的概率",
                   target="A vs B", currency="USD"))
    # Explicitly set resource bounds independently of the input parser.
    w["constraints"].update(budget=2400, currency="USD", total_hours=520)
    q = engine.run_v2_quant_stage(w)
    assert q["metric"]["tier"] == "conditional"
    assert "$25.00" in q["scenario"]["zh"]["article"]
    assert "5 小时25 分钟" in q["scenario"]["zh"]["article"].replace("时 ", "时")
    assert q["sensitivity_screen"]["mu_star"]["spend"] > 0
    assert q["sensitivity_screen"] == engine.run_v2_quant_stage(w)["sensitivity_screen"]
    assert "sensitivity_screen" not in engine.run_v2_quant_stage(w, preview=True)


def test_overlapping_financial_assumptions_rejected():
    a = sales("A", 15)
    a.update(cost=50, base_return=900)
    assert solve([a,sales("B", 20)])[1]["metric"]["tier"] != "direct"


def test_ets_runs_on_same_rolling_windows():
    label = "Monthly orders"
    values = [50+i*2+(4*i%7) for i in range(48)]
    w = engine.build_v2_world("Next month", time_horizon="1m", llm_fn=lambda *_:"{}",
        slots=dict(event="status quo", target="store", metric=label,
                   history=dict(metric=label, frequency="monthly", unit="orders/month", values=values)))
    q = engine.run_v2_quant_stage(w)
    scores = q["statistics"]["mae"]
    assert "auto_ets" in scores and q["statistics"]["folds"] == 12
    assert scores[q["models_used"][0]] == min(scores.values())
    assert q["headline_num"] >= 0


def test_custom_service_cannot_use_a_product_price():
    ev = engine.v2_evidence
    spec = dict(plans=[dict(id="p", label="custom design")], metric={})
    row = dict(role="unit_price", plan_id="p", unit="USD/item", value=250,
               title="Premium downloadable theme", quote="$250 one time for one store",
               eligible=True, verified=True, id="S1", source="https://store.example.org/shop")
    assert not ev.compatible_offer(spec["plans"][0], row["unit"], "theme one time price")
    assert ev.offer_matches(spec, dict(row, quote="Bespoke design $250 per item"))
    assert not ev.offer_matches(spec, row)
    assert not ev._review(dict(status="ok", anchors=[dict(row)]), spec, [])["anchors"]
    scenarios = importlib.import_module(ns + ".services.v2_scenarios")
    spec["baseline_anchors"] = dict(status="ok", anchors=[row])
    assert not scenarios._offers(spec, spec["plans"], "USD")


def test_occupational_example_stays_conditional():
    w = engine.build_v2_world("如果新增运力，外卖骑手的存活率如何？", time_horizon="12m",
        slots=dict(event="新增运力", target="外卖骑手", metric="存活率"), llm_fn=lambda *_:"{}")
    q = engine.run_v2_quant_stage(w)
    assert q["metric"]["tier"] == "conditional"
    assert "4.5%" in q["scenario"]["zh"]["decision"]
    assert set(q["sensitivity_screen"]["mu_star"]) == {"demand","capacity"}


def test_postgres_version_replay(monkeypatch):
    """Opt-in on a disposable PostgreSQL database, with a private test schema."""
    import os
    import uuid
    url = os.getenv("LOKA_TEST_POSTGRES")
    if not url:
        pytest.skip("supply a disposable PostgreSQL URL")
    from sqlalchemy import create_engine, select, func
    db = importlib.import_module(ns + ".db")
    reg = importlib.import_module(ns + ".v2_registry")
    data = importlib.import_module(ns + ".services.v2_public_data")
    schema = "v282_" + uuid.uuid4().hex
    db_engine = create_engine(url)
    with db_engine.begin() as c:
        c.exec_driver_sql(f"CREATE SCHEMA {schema}")
    scoped = db_engine.execution_options(schema_translate_map={None: schema})
    monkeypatch.setattr(db, "_engine", scoped)
    monkeypatch.setenv("LOKA_V2_REGISTRY", "1")
    try:
        db.Base.metadata.create_all(scoped)
        source = data._page(data.INDICATORS[0], "CAN", "wb")
        raw = dict(provider="wb", iso="CAN", origin="UN WUP", unit="%", points=[[2024,56.0]],
                   updated="2025-03-01", retrieved_at="2025-04-01T00:00:00+00:00", private="PRIVATE")
        oid = reg.store("key",data.INDICATORS[0],raw,source)
        assert oid
        assert reg.store("key",data.INDICATORS[0],raw,source) == oid
        revised = dict(raw, retrieved_at="2025-06-01T00:00:00+00:00", points=[[2024,57.0]])
        assert reg.store("key",data.INDICATORS[0],revised,source) != oid
        now = datetime(2025,5,1,tzinfo=timezone.utc)
        before = reg.as_of("key",now)
        assert before["points"] == raw["points"] and "private" not in before
        assert reg.as_of("key",now,24) is None
        assert reg.as_of("key",now-timedelta(days=40)) is None
        assert reg.as_of("key",now+timedelta(days=40))["points"] == revised["points"]
        reg.record("run", dict(baseline_anchors=dict(anchors=[dict(before, role="annual", id="S9001")])),
                   dict(used_anchor_ids=["S9001"], metric=dict(tier="direct")))
        with scoped.connect() as conn:
            assert conn.scalar(select(func.count()).select_from(reg.observations)) == 2
            assert conn.scalar(select(reg.inputs.c.decision)) == "used"
        official = importlib.import_module(ns + ".services.v2_official")
        for ind, iso, period in [(official.MONTHLY[0], "USA", "2025-03"),
                                 (official.cohort_series("C", 2), "ESP", "2024")]:
            snapshot = dict(raw, provider=ind.provider, iso=iso, origin=ind.origin,
                            points=[[period, 42.0, ""]], updated=None)
            assert reg.store(ind.code, ind, snapshot, ind.page)
            saved = reg.as_of(ind.code, now)
            assert saved["points"] == snapshot["points"] and saved["code"] == ind.code
            assert "private" not in saved and saved["source"] == ind.page
    finally:
        with db_engine.begin() as c:
            c.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
        db_engine.dispose()


def test_identical_plans_are_exchangeable():
    w, q = solve([sales("left", 18), sales("right", 18)])
    assert q["headline_num"] == 50
    assert len(q["headline_ids"]) == 2
    assert len({p["median_outcome"] for p in q["plan_comparison"]}) == 1
    assert all("against_alternative" in v for v in q["statistics"]["limits"].values())


def test_cost_boundary_refines_the_first_crossing_without_new_random_draws():
    plans = [dict(label="A", currency="USD", cost=100, base_return=160, conversion=.2, risk=0),
             dict(label="B", currency="USD", cost=100, base_return=141, conversion=.2, risk=0)]
    _, q = solve(plans)
    assert q["cost_boundary"]["low"] == 19
    assert q["cost_boundary"]["high"] == 20
    assert q["sensitivity_grid"][1]["overtaken"]
