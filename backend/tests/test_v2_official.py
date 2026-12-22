"""Offline statistical contracts. No web access, application startup, LLM or credentials."""
import importlib
import json
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path
import sys
import types

import pytest

ns = "_official284"
for suffix in ("", ".services", ".utils", ".utils.logger"):
    pkg = types.ModuleType(ns + suffix)
    pkg.__path__ = [str(Path(__file__).resolve().parents[1] / "app" / suffix.strip("."))]
    sys.modules[pkg.__name__] = pkg
sys.modules[ns + ".utils.logger"].get_logger = logging.getLogger
engine, data, off, pub, forecasts, outcomes, scoring = (
    importlib.import_module(ns + ".services.v2_" + name)
    for name in ("engine", "public_data", "official", "publication", "forecast", "outcomes", "scoring")
)
today = datetime.now(timezone.utc)
month = off.month_id(today.strftime("%Y-%m"))


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("LOKA_V2_CACHE_PATH", str(tmp_path/"test.sqlite"))
    monkeypatch.setenv("LOKA_V2_CACHE_HOURS", "24")
    monkeypatch.setenv("LOKA_V2_PUBLIC_DATA", "1")
    monkeypatch.delenv("LOKA_BENCHMARK_NO_LEAK", raising=False)


def spec(t="美国", m="月度失业率", h="3m", **kw):
    return dict(target=t, requested_metric=m, time_horizon=h, **kw)


def monthly(code="UNRATE", *, end=month-1, missing=(), value=4.2):
    return "observation_date," + code + "\n" + "".join(
        f"{off.month_label(i)}-01,{value if i not in missing else '.'}\n" for i in range(end-58, end+1))


def euro(item, flag="", geo="ES", end=None):
    periods = [str((end or today.year-2)-i) for i in range(3)]
    dims = {k: {v: 0} for k, v in dict(freq="A", geo=geo, **dict(item.filters)).items()}
    dims["time"] = {k: i for i, k in enumerate(periods)}
    return {"class": "dataset", "source": "ESTAT", "version": "2.0", "updated": today.isoformat(),
            "value": {"0": 64, "1": 60, "2": 63}, "status": {"0": flag},
            "id": list(dims), "size": [len(d) for d in dims.values()],
            "dimension": {k: {"category": {"index": v}} for k, v in dims.items()}}


def solve(t, m, h, get, event="维持现状", doc=""):
    world = engine.build_v2_world("private details", slots={"event": event, "target": t, "metric": m},
        time_horizon=h, doc_text=doc, llm_fn=lambda *_: "{}", public_get=get,
        search_fn=lambda *_: pytest.fail("unnecessary search"))
    return world, engine.run_v2_quant_stage(world)


def test_fred_calendar_and_publication():
    calls = []
    def fetch(url):
        calls.append(url)
        return monthly(missing=(month-14,))
    world, q = solve("美国", "月度失业率", "3m", fetch)
    assert q["headline_formatted"] == "4.2%" and q["metric"]["tier"] == "direct"
    assert q["statistics"]["steps"] == 4 and len(q["statistics"]["validation_periods"]) == 12
    assert off.month_label(month-14) not in q["statistics"]["validation_periods"]
    assert q["statistics"]["forecast_period"] == off.month_label(month+3)
    assert calls == ["https://fred.stlouisfed.org/graph/fredgraph.csv?id=UNRATE"]
    w2, q2 = solve("United States", "monthly unemployment rate", "6m", fetch)
    assert len(calls) == 1 and w2["baseline_anchors"]["public"]["calls"]["fred"] == 0
    assert q2["statistics"]["steps"] == 7
    for lang in ("zh", "en"):
        assert pub._facts(world, q, lang)[1] == "4.2%"
        assert pub._reference_data(world, q, lang)[0][0]["url"].endswith("/UNRATE")
        assert pub._facts(world, dict(q, headline_num=0), lang)[0]["tier"] == "qualitative"
    world["baseline_anchors"]["anchors"][0]["iso"] = "ITA"
    assert engine.run_v2_quant_stage(world)["metric"]["tier"] != "direct"


@pytest.mark.parametrize("t,m,h", [
    ("巴黎", "工业生产指数", "3m"), ("法国巴黎", "月度失业率", "6m"),
    ("美国", "私营部门平均时薪变化", "1m"), ("美国", "个人收入", "6m"),
    ("西班牙自由职业者", "存续率", "1y"), ("西班牙企业", "盈利概率", "12m"),
    ("西班牙企业", "3年存续率", "1y"), ("西班牙", "企业存活率", "3m"),
    ("法国", "零售额", "1m"), ("德国", "企业申请总数", "1m"),
    ("法国", "青年失业率", "1y"), ("美国", "月度失业率", "5y")])
def test_no_proxy(t, m, h):
    assert not off.match(spec(t, m, h))


@pytest.mark.parametrize("kwargs", [dict(plans=["a"]), dict(history={}), dict(cohort={}),
                                   dict(explicit_countries=["France"])])
def test_user_constraints(kwargs):
    assert not off.match(spec(**kwargs))


@pytest.mark.parametrize("body", [monthly(code="WRONG"), monthly(value="nan"), monthly(value=-1),
    monthly(value="inf"), monthly(value=125), monthly(end=month-5), monthly(end=month+1),
    monthly(missing=(month-3,)), monthly()+f"{off.month_label(month-1)}-01,20\n"])
def test_bad_series(body):
    _, q = solve("美国", "月度失业率", "1m", lambda u: body)
    assert q["metric"]["tier"] != "direct" and not q["used_anchor_ids"]


@pytest.mark.parametrize("event,doc", [("发生大规模裁员", ""), ("维持现状", "document")])
def test_shock_or_document(event, doc):
    _, q = solve("美国", "月度失业率", "1m", lambda _: monthly(), event, doc)
    assert q["metric"]["tier"] != "direct"


def test_eurostat_population_and_break():
    def get(url):
        assert "age=Y1" in url and "ENT_SRVLR_BRTH_PC" in url and "geo=ES" in url
        return json.dumps(euro(off.cohort_series("B-S_X_O_S94", 1)))
    w, q = solve("西班牙新设企业", "存续率", "12m", get)
    assert q["headline_formatted"] == "63%" and q["metric"]["kind"] == "cohort_level"
    assert forecasts.freeze(w, q, {})["kind"] == "rate"
    assert q["statistics"]["baseline_value"] == 64
    assert pub._facts(w, q, "en")[1] == "63%"
    w["baseline_anchors"]["anchors"][0]["points"][-1][2] = "b"
    assert engine.run_v2_quant_stage(w)["metric"]["tier"] != "direct"


@pytest.mark.parametrize("bad", ["wrong_age", "geo", "future", "index", "size", "unknown", "units", "suppressed", "duplicate"])
def test_wrong_dimensions(bad):
    item = off.cohort_series("G47", 2)
    payload = euro(item)
    dims = payload["dimension"]
    if bad == "wrong_age":
        dims["age"]["category"]["index"] = {"Y1":0}
    elif bad == "geo":
        dims["geo"]["category"]["index"] = {"DE":0}
    elif bad == "future":
        payload["updated"] = (today + timedelta(days=1)).isoformat()
    elif bad == "index":
        payload["value"]["3"] = 75
    elif bad == "size":
        payload["size"][-1] = 4
    elif bad == "unknown":
        payload["source"] = "other"
    elif bad == "units":
        dims["indic_sbs"]["category"]["index"] = {"ENT_SRVL_NR":0}
    elif bad == "suppressed":
        payload["status"] = {str(i): "c" for i in range(3)}
    raw = json.dumps(payload)
    if bad == "duplicate":
        raw = raw.replace('"source":', '"source":"bad", "source":')
    with pytest.raises(ValueError):
        off.fetch(item, "ESP", lambda _: raw, today)


def test_collection_no_future_fetch_dedup_and_score(monkeypatch):
    w, q = solve("美国", "月度失业率", "3m", lambda _: monthly())
    f = forecasts.freeze(w, q, {})
    clone = forecasts.freeze(w, q, {})
    assert outcomes.collect([f], get=lambda _: pytest.fail())["calls"] == 0
    after = today + timedelta(days=175)
    body = monthly(end=month+3, value=4.7)
    batch = outcomes.collect([f, clone], get=lambda _: body, clock=lambda: after)
    assert batch["calls"] == 1 and len(batch["labels"]) == 2
    assert not scoring.evaluate([f,clone], batch["labels"], as_of=today.isoformat())["groups"]
    scores = scoring.evaluate([f,clone], batch["labels"], as_of=after.isoformat())
    assert scores["groups"][0]["mean_loss"] == pytest.approx(.5)
    assert scores["groups"][0]["absolute_gain"] == 0
    with pytest.raises(ValueError):
        scoring.evaluate([f], [dict(batch["labels"][0], period="1999-01")], as_of=after.isoformat())
    with pytest.raises(ValueError):
        outcomes.collect([dict(f, prediction=90)], get=lambda _: pytest.fail())
    monkeypatch.setenv("LOKA_BENCHMARK_NO_LEAK","1")
    with pytest.raises(ValueError):
        outcomes.collect([f], get=lambda _: pytest.fail())


def test_flagged_target_waits():
    item = off.cohort_series("B-S_X_O_S94", 1)
    w, q = solve("西班牙新设企业", "存续率", "12m", lambda _: json.dumps(euro(item, end=today.year-1)))
    f = forecasts.freeze(w, q, {})
    after = today.replace(year=today.year+2, day=1)
    obs = euro(item, "p", end=today.year+1)
    obs["updated"] = after.isoformat()
    batch = outcomes.collect([f], get=lambda _: json.dumps(obs), clock=lambda: after)
    assert not batch["labels"] and batch["statuses"][f["run_id"]] == "flagged_observation"


def test_break_between_forecast_and_outcome():
    item = off.cohort_series("B-S_X_O_S94", 1)
    w, q = solve("西班牙新设企业", "存续率", "12m", lambda _: json.dumps(euro(item, end=today.year-1)))
    f = forecasts.freeze(w, q, {})
    after = today.replace(year=today.year+2, day=1)
    obs = euro(item, end=today.year+1)
    obs["updated"] = after.isoformat()
    assert outcomes.collect([f], get=lambda _: json.dumps(obs), clock=lambda: after)["labels"]
    obs["status"]["1"] = "b"
    batch = outcomes.collect([f], get=lambda _: json.dumps(obs), clock=lambda: after)
    assert not batch["labels"] and batch["statuses"][f["run_id"]] == "definition_changed"


def test_annual_contract():
    ind = data.INDICATORS[13]
    assert data.match(spec("中国","自雇率","12m")) == (ind, "CHN")
    def series(end):
        return json.dumps([dict(sourceid=2,lastupdated=f"{end+1}-01-01"),[
            dict(indicator=dict(id=ind.wb), countryiso3code="CHN", date=str(i), value=25.1)
            for i in range(end-19,end+1)]])
    w, q = solve("中国", "自雇率", "12m", lambda _: series(today.year-1))
    forecast = forecasts.freeze(w, q, {})
    after = today.replace(year=today.year+2, day=1)
    obs = outcomes.collect([forecast], get=lambda _: series(today.year+1), clock=lambda: after)
    assert obs["labels"][0]["value"] == 25.1
