"""Offline, synthetic commercial inputs. No application or external services."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import importlib
import logging
import sys
import types

import pytest

ns = "_commerce285"
for suffix in ("", ".services", ".utils", ".utils.logger"):
    pkg = types.ModuleType(ns + suffix)
    pkg.__path__ = [str(Path(__file__).resolve().parents[1] / "app" / suffix.strip("."))]
    sys.modules[ns + suffix] = pkg
sys.modules[ns + ".utils.logger"].get_logger = logging.getLogger
engine, com, pub, forecast = (importlib.import_module(ns + ".services.v2_" + name)
                            for name in ("engine", "commerce", "publication", "forecast"))
today = datetime.now(timezone.utc).date()
PADDLE = "<div>4% + 25¢ per Checkout transaction</div>"
GUMROAD = """For sales made on Gumroad's website, we charge a 8% + $0.40 fee.
Credit card processing (2.5% + $0.25)
(discovery sales via Gumroad.com) are subject to a flat 20% fee, which includes all processing fees.
Once your paid sales in a calendar month reach $12,000, new direct sales receive a discount."""


def study(year=today.year-1):
    return (f"sample of 3,000 US-based search advertising campaigns running between Apr 1, {year}, and "
            f"December 31, {year}. Averages are technically median figures. All currency values are posted in USD." +
            "".join(f"<table><tr><td>Business category</td><td>Average {key}</td></tr>"
                    f"<tr><td>Furniture</td><td>{value}</td></tr>"
                    f"<tr><td>Travel</td><td>{other}</td></tr></table>"
                    for key, value, other in [("CPC","$2","$3"),("CPL","$40","$30"),("CVR","7%","8%")]))


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("LOKA_V2_CACHE_PATH", str(tmp_path/"test.sqlite"))
    monkeypatch.setenv("LOKA_V2_CACHE_HOURS","24")
    monkeypatch.setenv("LOKA_V2_PUBLIC_DATA","1")
    monkeypatch.delenv("LOKA_BENCHMARK_NO_LEAK", raising=False)


def run(event, target, metric, fetch, **kwargs):
    slots = dict(event=event, target=target, metric=metric, **kwargs)
    w = engine.build_v2_world(" ".join([event,target,metric]), scope="personal", slots=slots,
                              time_horizon="12m", llm_fn=lambda *_:"{}", public_get=fetch)
    return w, engine.run_v2_quant_stage(w)


def test_campaigns_cache_and_reverse_threshold():
    calls=[]
    w,q=run("美国搜索广告预算 $1200，获客前每单贡献 $100","家具","线索量",
            lambda url: calls.append(url) or study())
    assert q["metric"]["tier"] == "conditional" and q["headline_formatted"] == "30 条线索"
    assert q["used_anchor_ids"] == ["S9111"]
    assert "12 笔" in q["scenario"]["zh"]["article"] and "40.0%" in q["scenario"]["zh"]["article"]
    assert calls == [com.URLS["search_ads"]]
    for lang in ("zh","en"):
        p=pub._pack(w,q,{},{},{},lang,{},{})
        sec = p["report6"]["sec2_metrics"]
        assert len(sec["sources"][0]["notes"]) == 3
        assert "WordStream" in str(sec)
    row=forecast.freeze(w,q,{})
    assert sum(r["used"] for r in row["evidence"]) == 1
    w2,q2=run("美国搜索广告预算 $900","旅游","点击量",lambda _: pytest.fail())
    assert q2["headline_formatted"] == "300 次点击" and w2["commerce"]["calls"]["search_ads"] == 0
    w2["commerce"]["anchors"][1]["value"] = 42
    assert not com.selected(w2)
    assert engine.run_v2_quant_stage(w2)["metric"]["tier"] != "conditional"


@pytest.mark.parametrize("event,target,metric",[
    ("中国搜索广告预算 $1200","家具","线索量"),
    ("美国搜索广告预算 ¥1200","家具","线索量"),
    ("美国搜索广告预算 $1200","家具","订单量"),
    ("美国搜索广告预算 $1200","家具与旅游","线索量"),
    ("美国搜索广告预算 $1200","未知行业","线索量"),
    ("美国搜索广告每月广告预算 $1200","家具","线索量"),
    ("美国广告预算 $1200","家具","线索量"),
    ("give us a search ad budget of $1200","travel","leads"),
    ("美国副业预算 $900","当地诊所","盈利概率"),
])
def test_scope_guard(event,target,metric):
    w,_ = run(event,target,metric,lambda _:pytest.fail())
    assert "commerce" not in w


@pytest.mark.parametrize("bad",[study(today.year-4), study(today.year+1), study().replace("USD","EUR"),
                                 study().replace("median","mean"),study().replace("$40","40%"),
                                 study().replace("7%","107%"), study()+study()])
def test_reject_unsupported(bad):
    w,q=run("美国搜索广告预算 $3000","家具","线索量",lambda _:bad)
    assert not q["used_anchor_ids"] and w["commerce"]["errors"] == ["search_ads"]


def test_channel_and_source_validation():
    w,q=run("数字产品副业预算 $1200","Gumroad","盈利概率",lambda _:GUMROAD)
    assert q["commerce_test"]["ticket"] == 56.6
    assert q["used_anchor_ids"] == ["S9102"]
    assert "10.5%" in q["scenario"]["zh"]["article"]
    w["commerce"]["anchors"][0]["terms"]["fixed"]=0
    assert "commerce_test" not in engine.run_v2_quant_stage(w)
    w,_=run("数字产品副业预算 $1200","Gumroad Discover","盈利概率",lambda _:pytest.fail())
    assert com.selected(w)["gumroad_discover"]["value"]==20
    w["commerce"]["anchors"][0]["retrieved_at"]=(datetime.now(timezone.utc)-timedelta(days=2)).isoformat()
    assert not com.selected(w)


def test_network_guard(monkeypatch):
    monkeypatch.setenv("LOKA_BENCHMARK_NO_LEAK","1")
    w,q=run("数字产品副业预算 $1200","Gumroad","盈利概率",lambda _:pytest.fail())
    assert "commerce" not in w and "commerce_test" not in q


def sale(label, **kw):
    s=dict(trials=100,paid=20,capacity=20,opportunities=80,comparable=True,as_of=today.isoformat(),
           fixed_cost=200,horizon="12m",paid_receipts=2000,acquisition_spend=800,delivery_spend=200,
           other_spend=0,channel="paddle")
    return dict(label=label,currency="USD",sales={**s,**kw})


def test_ledger_and_direct_margin():
    a,b=sale("a"),sale("b",unit_contribution=45.75)
    w,q=run("维持现状","a vs b","净收益排名第一的概率",lambda _:PADDLE,plans=[a,b])
    assert q["models_used"]==["sales_posterior"] and q["headline_num"]==50
    assert q["statistics"]["draws"]==12000 and q["used_anchor_ids"]==["S9101"]
    row=next(iter(q["statistics"]["unit_economics"].values()))
    assert (row["fee"],row["contribution"],row["acquisition"])==(4.25,45.75,40)
    assert row["max_volume"] == 20
    assert row["acquisition_ceiling"] == 100 - 10 - 4.25 - 200 / 20
    assert len(q["statistics"]["unit_economics"])==1
    w["commerce"]["anchors"][0]["source"]="https://example.com/"
    assert engine.run_v2_quant_stage(w)["metric"]["tier"]!="direct"


@pytest.mark.parametrize("invalid",[dict(channel="unknown"),dict(channel="gumroad_card"),dict(paid=0),
                                    dict(acquisition_spend=None),dict(other_spend=-1),dict(unit_price=100)])
def test_incomplete_costs(invalid):
    a=sale("a",**invalid)
    _,q=run("维持现状","a vs b","净收益排名第一的概率",lambda _:PADDLE,plans=[a,sale("b")])
    assert q["metric"]["tier"]!="direct" and not q["used_anchor_ids"]


def test_terms_change():
    with pytest.raises(ValueError):
        com.parse("paddle",PADDLE*2)
    with pytest.raises(ValueError):
        com.parse("gumroad",GUMROAD.replace("Credit card processing","VAT"))
