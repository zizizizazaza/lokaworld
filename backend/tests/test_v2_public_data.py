"""Offline contract tests, including the production world -> solver -> publication path."""
import importlib
import json
import logging
import sys
import types
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pytest

ns = "_v2_public"
for suffix in ("", ".services", ".utils", ".utils.logger"):
    pkg = types.ModuleType(ns + suffix)
    pkg.__path__ = [str(Path(__file__).resolve().parents[1] / "app" / suffix.strip("."))]
    sys.modules[pkg.__name__] = pkg
sys.modules[ns + ".utils.logger"].get_logger = logging.getLogger
engine = importlib.import_module(ns + ".services.v2_engine")
pub = importlib.import_module(ns + ".services.v2_publication")
data = importlib.import_module(ns + ".services.v2_public_data")
today = datetime.now(timezone.utc).date()
year = today.year
urban = data.INDICATORS[0]


@pytest.fixture(autouse=True)
def isolate(monkeypatch, tmp_path):
    monkeypatch.setenv("LOKA_V2_CACHE_PATH", str(tmp_path / "annual.db"))
    monkeypatch.setenv("LOKA_V2_CACHE_HOURS", "24")
    monkeypatch.setenv("LOKA_V2_PUBLIC_DATA", "1")
    monkeypatch.delenv("LOKA_BENCHMARK_NO_LEAK", raising=False)


class Annual:
    def __init__(self, defect=""):
        self.defect, self.calls = defect, []

    def get(self, url):
        self.calls.append(url)
        end = year - (4 if self.defect == "old" else 1)
        years = list(range(end-19, end+1))
        if self.defect == "gap":
            years.remove(end-1)
        if self.defect == "future":
            years.append(year+1)
        updated = (today + timedelta(days=int(self.defect == "bad_update"))).isoformat()
        iso = "DEU" if self.defect == "geo" else "FRA"
        def value(y):
            if self.defect == "bounds":
                return 102
            if self.defect == "unstable":
                return (y % 3) * 40
            return 60 + (y-end) * .3
        if "worldbank" in url:
            code = "SP.POP.TOTL" if self.defect == "metric" else urban.wb
            return json.dumps([dict(lastupdated=updated, sourceid="2"), [
                dict(indicator=dict(id=code), countryiso3code=iso, value=value(y), date=str(y))
                for y in years]])
        if "metadata" in url:
            c = dict(lastUpdated=updated, unit="days" if self.defect == "unit" else "%",
                     citationShort="United Nations (test)")
            return json.dumps(dict(chart=dict(originalChartUrl=data._page(urban, iso, "owid")), columns=dict(a=c)))
        return "Code,Year,Urban\n" + "".join(
            f"{iso},{y},{value(y)+int(self.defect == 'conflict')}\n" for y in years)

    def run(self, target="法国", metric="城镇化率", event="维持现状", horizon="12m", **kwargs):
        w = engine.build_v2_world(f"{event} {target} {metric}", slots=dict(target=target, metric=metric, event=event),
                                  time_horizon=horizon, public_get=self.get, llm_fn=lambda *_: "{}", **kwargs)
        return w, engine.run_v2_quant_stage(w)


def test_shared_upstream_cache_and_publication():
    api = Annual()
    def never(*args, **kwargs):
        pytest.fail("unexpected extra search")
    w, q = api.run(search_fn=never)
    assert len(api.calls) == 3 and q["headline_formatted"] == "60.6%"
    assert q["statistics"]["steps"] == 2 and q["statistics"]["folds"] == 6
    assert q["used_anchor_ids"] == ["S9001"]
    assert {a["check"] for a in w["baseline_anchors"]["anchors"]} == {"shared"}
    for lang in ("zh", "en"):
        refs, note, _ = pub._reference_data(w, q, lang)
        assert len(refs) == 2 and note and str(year-1) in str(refs)
        assert pub._facts(w, q, lang)[1] == "60.6%"
        modified = dict(q, headline_formatted="90%", headline_num=90)
        assert pub._facts(w, modified, lang)[0]["tier"] == "qualitative"
    w, q = api.run("France", "urbanization rate", "business as usual", search_fn=never)
    assert len(api.calls) == 3 and q["headline_formatted"] == "60.6%"
    assert w["baseline_anchors"]["public"]["calls"] == dict(wb=0, owid=0)
    w["baseline_anchors"]["anchors"][1]["points"][-2][1] += 3
    assert engine.run_v2_quant_stage(w)["metric"]["tier"] != "direct"


@pytest.mark.parametrize("defect", ["geo", "old", "gap", "conflict", "future", "bad_update", "bounds", "unstable"])
def test_reject_bad_annual(defect):
    w, q = Annual(defect).run()
    assert q["metric"]["tier"] != "direct" and not q["used_anchor_ids"]
    if defect in ("old", "conflict"):
        assert not engine.v2_evidence.for_model(w)


@pytest.mark.parametrize("defect,provider", [("metric", "wb"), ("unit", "owid")])
def test_partial_failure(defect, provider):
    w, q = Annual(defect).run()
    assert w["baseline_anchors"]["public"]["errors"] == [provider]
    assert q["metric"]["tier"] == "direct" and len(q["used_anchor_ids"]) == 1


@pytest.mark.parametrize("params", [dict(target="法国巴黎"), dict(metric="农村城镇化率"), dict(metric="城镇化率变化"),
                                    dict(countries=["Germany"]), dict(metric="德国城镇化率")])
def test_scope(params):
    api = Annual()
    w, q = api.run(**params)
    assert not api.calls and q["metric"]["tier"] != "direct"


@pytest.mark.parametrize("params", [dict(horizon="3m"), dict(event="加征关税"), dict(doc_text="private")])
def test_no_unsupported_extrapolation(params):
    w, q = Annual().run(**params)
    assert q["metric"]["tier"] != "direct"


@pytest.mark.parametrize("key,value", [("LOKA_BENCHMARK_NO_LEAK","1"), ("LOKA_V2_PUBLIC_DATA","0")])
def test_disabled(monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    api = Annual()
    api.run()
    assert not api.calls


def test_dates_and_expiry():
    price = dict(role="unit_price", unit="USD/month", as_of=today.isoformat())
    check = engine.v2_evidence.freshness
    assert check(price, today) == "dated"
    assert check(price, today + timedelta(days=8)) == "stale"
    assert check(dict(price, as_of="", published=today.isoformat()), today) == "undated"
    assert check(price, today - timedelta(days=1)) == "invalid"
