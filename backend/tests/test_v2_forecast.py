"""Publisher, frozen inputs and market extraction, offline only."""
from datetime import datetime, timezone
import importlib
import json
import sys
import types
from pathlib import Path

import pytest

package = types.ModuleType("_audit283")
package.__path__ = [str(Path(__file__).resolve().parents[1] / "app" / "services")]
sys.modules[package.__name__] = package
forecast = importlib.import_module("_audit283.v2_forecast")
scoring = importlib.import_module("_audit283.v2_scoring")
url = importlib.import_module("_audit283.url_extractor")
issued = datetime(2024, 1, 31, 12, tzinfo=timezone.utc)


def trial():
    world = dict(question="private", scope="personal", time_horizon="1m")
    quant = dict(metric=dict(kind="probability", tier="direct", basis="sample", target="completion", unit="%"),
                 headline_num=40, statistics=dict(successes=4, trials=10, interval=[12, 70],
                                                   predictive_size=10, predictive_interval=[1, 8]))
    return world, quant


def test_review_window_and_unscored_proxy():
    w, q = trial()
    assert forecast.target_time(issued, "1m").date().isoformat() == "2024-02-29"
    assert forecast.target_time(issued, "invalid") is None
    assert forecast.target_time(issued, "12m", 2026).date().isoformat() == "2026-12-31"
    q["metric"].update(kind="range", tier="conditional", requested_kind="probability")
    row = forecast.freeze(w, q, {}, issued=issued)
    assert row["prediction"] is None and row["requested_kind"] == "probability"
    assert scoring.evaluate([row])["rows"][0]["status"] == "conditional"


def test_publication_round_trip(tmp_path):
    w, q = trial()
    row = forecast.freeze(w, q, {}, issued=issued)
    assert row["interval"] == [10, 80] and row["expected_trials"] == 10
    path = forecast.archive(tmp_path, row)
    assert "private" not in path.read_text("utf8")
    assert forecast.archive(tmp_path, row) == path
    again = forecast.freeze(w, q, {}, issued=issued)
    assert forecast.archive(tmp_path, again) != path and again["spec_hash"] == row["spec_hash"]
    w["constraints"] = {"budget": 2}
    changed = forecast.freeze(w, q, {}, issued=issued, run_id=row["run_id"])
    assert changed["spec_hash"] != row["spec_hash"]
    with pytest.raises(ValueError, match="Conflicting"):
        forecast.archive(tmp_path, changed)
    with pytest.raises(ValueError, match="hash"):
        forecast.archive(tmp_path, dict(row, prediction=12))
    label = dict(run_id=row["run_id"], spec_hash=row["spec_hash"], resolution_id="first",
                 status="resolved", source="enrolment", unit="%", successes=6, trials=10,
                 retrieved_at="2024-03-03T00:00:00Z", published_at="2024-03-02T00:00:00Z")
    records = [json.loads(path.read_text(encoding="utf8"))]
    assert not scoring.evaluate(records, [label], as_of="2024-02-22T00:00:00Z")["groups"]
    group = scoring.evaluate(records, [label], as_of="2024-03-05T00:00:00Z")["groups"][0]
    assert group["mean_loss"] == 20 and group["coverage"] == 1


def test_no_future_evidence():
    w, q = trial()
    w["baseline_anchors"] = dict(anchors=[dict(id="A", retrieved_at="2024-03-01T00:00:00Z")])
    q["used_anchor_ids"] = ["A"]
    with pytest.raises(ValueError, match="future"):
        forecast.freeze(w, q, {}, issued=issued)


@pytest.mark.parametrize("labels,prices", [
    (["Up","up "],[.6,.4]), (["A","B"],[.3]), (["A","B"],[1.2,-.2]),
    (["A","B"],[True,0]), (["A","B"],["NaN",0]), (["A","B"],[0,"inf"]),
    (["A","B"],[0,{}]), (["A","B","C"],[.1,.7]), (["", "A"],[.3,.6])])
def test_invalid_quotes(labels, prices):
    assert url._market_quotes(dict(outcomes=labels, outcomePrices=prices)) == []


def test_market_identity_and_reverse_order(monkeypatch):
    m = dict(outcomes='["No", "Yes"]', outcomePrices=[.85,.15], clobTokenIds=["n","y"],
             resolutionSource="official", conditionId="abc", question="Forecast?")
    events = [dict(slug="other"), dict(slug="target", markets=[m, dict(m, outcomePrices=[-1,2])])]
    monkeypatch.setattr(url, "_safe_fetch", lambda *a, **k: ("", json.dumps(events).encode(), "application/json"))
    assert url._extract_polymarket("test", "missing") is None
    out = url._extract_polymarket("test", "target")
    assert "Yes: 15.0%" in out["text"] and "200.0%" not in out["text"]
    first, second = out["market_context"]
    assert first["conditionId"] == "abc" and first["quotes"][1]["token"] == "y"
    assert not second["quotes"] and not url._market_quotes(dict(m, clobTokenIds=["a", "a"]))
    assert len(url._market_quotes(dict(outcomes=["A","B","C"], outcomePrices=[0,.7,.3]))) == 3


def test_postgres_freeze(monkeypatch):
    import os
    uri = os.getenv("LOKA_TEST_POSTGRES")
    if not uri:
        pytest.skip("requires disposable PostgreSQL")
    from sqlalchemy import create_engine, select
    from uuid import uuid4
    app = types.ModuleType("_pg283")
    app.__path__ = [str(Path(__file__).resolve().parents[1] / "app")]
    sys.modules[app.__name__] = app
    reg = importlib.import_module("_pg283.v2_registry")
    db = create_engine(uri)
    name = "test_" + uuid4().hex
    with db.begin() as connection:
        connection.exec_driver_sql("CREATE SCHEMA " + name)
    engine = db.execution_options(schema_translate_map={None: name})
    monkeypatch.setattr(reg.db, "_engine", engine)
    monkeypatch.setenv("LOKA_V2_REGISTRY", "1")
    try:
        reg.db.Base.metadata.create_all(engine)
        row = forecast.freeze(*trial(), {}, issued=issued)
        assert reg.publish(row) and reg.publish(row)
        assert not reg.publish(dict(row, tier="failed"))
        with engine.connect() as connection:
            assert connection.scalars(select(reg.forecasts.c.snapshot)).all() == [row]
    finally:
        with db.begin() as connection:
            connection.exec_driver_sql("DROP SCHEMA " + name + " CASCADE")
        db.dispose()


def test_price_schedule_and_unknown_usage():
    usage = importlib.import_module("_audit283.v2_usage")
    example = dict(requests=1, failures=0, unmetered=0, models={"test": 1},
                   prompt_tokens=1000, cached_prompt_tokens=200, completion_tokens=300)
    rates = dict(version="example", currency="USD", per_search=0.1,
                 per_million={"test": dict(input=2, cached_input=1, output=4)})
    assert usage.estimate_cost({"panel": example}, 2, rates)["amount"] == pytest.approx(.203)
    assert usage.estimate_cost({"panel": example}, 2, {}) is None
    for change in (dict(failures=1), dict(unmetered=1), dict(models={"other": 1}),
                   dict(cached_prompt_tokens=1200)):
        assert usage.estimate_cost({"panel": dict(example, **change)}, 2, rates) is None


def test_failed_attempt_not_zero_cost(tmp_path):
    ctx = types.SimpleNamespace(artifacts={}, requirement="sensitive", scope="world",
                                time_horizon="12w", run_dir=tmp_path)
    failure = forecast.failure(ctx, "v2_world_setup")
    result = scoring.evaluate([failure])["summary"]
    assert result["tiers"]["failed"] == 1
    assert result["usage"]["requests"]["missing_runs"] == 1
    assert "sensitive" not in json.dumps(failure)


def test_single_batch_per_round_and_missing_turns(tmp_path):
    import logging
    for suffix in ("", ".services", ".utils", ".utils.logger"):
        pkg = types.ModuleType("_panel283" + suffix)
        pkg.__path__ = [str(Path(__file__).resolve().parents[1] / "app" / suffix.strip("."))]
        sys.modules[pkg.__name__] = pkg
    sys.modules["_panel283.utils.logger"].get_logger = logging.getLogger
    engine = importlib.import_module("_panel283.services.v2_engine")
    world = engine.build_v2_world("annual hiring", slots={"metric":"hiring"}, llm_fn=lambda *_: "{}")
    quant = engine.run_v2_quant_stage(world)
    calls = []
    def empty(*args):
        calls.append(args)
        return "{}"
    t = engine.run_v2_agent_simulation(tmp_path, "annual hiring", "world", world, quant,
                                       agent_count=100, max_rounds=3, llm_fn=empty)
    assert len(calls) == 3 and t["rounds"] == 3
    assert t["fallback_actions"] == t["total_actions"] == 30
