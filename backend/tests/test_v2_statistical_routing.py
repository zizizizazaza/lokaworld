"""Deterministic end-to-end retrieval, statistical routing and publication checks."""
from concurrent.futures import ThreadPoolExecutor
import importlib
import json
import logging
from pathlib import Path
import sqlite3
import sys
import time
import types

import pytest


ns = "_v2_stats"
for suffix in ("", ".services", ".utils", ".utils.logger"):
    package = types.ModuleType(ns + suffix)
    package.__path__ = [str(Path(__file__).resolve().parents[1] / "app" / suffix.strip("."))]
    sys.modules[package.__name__] = package
sys.modules[ns + ".utils.logger"].get_logger = logging.getLogger
engine = importlib.import_module(ns + ".services.v2_engine")
publication = importlib.import_module(ns + ".services.v2_publication")
ev = engine.v2_evidence
quantify = engine.run_v2_quant_stage
YEAR = ev.datetime.now(ev.timezone.utc).year - 1


@pytest.fixture(autouse=True)
def isolate(monkeypatch, tmp_path):
    monkeypatch.setenv("LOKA_V2_CACHE_PATH", str(tmp_path / "baselines.db"))
    monkeypatch.setenv("LOKA_V2_CACHE_HOURS", "24")
    monkeypatch.setenv("LOKA_V2_SEARCH_LIMIT", "3")
    monkeypatch.delenv("LOKA_BENCHMARK_NO_LEAK", raising=False)


class Provider:
    def __init__(self):
        self.calls = []
        self.quotes = [f"{YEAR}年青松学院12个月留存率为80%", f"青松学院在{YEAR}年跟踪学员12个月，实际留存率达到82%"]
        self.domains = ["study.example.org", "independent.edu.cn"]
        self.values = [80, 82]
        self.unit = "%"
        self.origin = ""
        self.scope = ["青松学院", "青松学院"]

    def search(self, q, limit):
        self.calls.append("search")
        return dict(provider="deepseek", results=[
            dict(title="观察研究", url=f"https://{domain}/sample/{i}", content=self.origin + self.quotes[i])
            for i, domain in enumerate(self.domains)])

    def llm(self, system, message):
        if "queries" in system:
            self.calls.append("plan")
            return json.dumps(dict(queries=[dict(q="independent observations " + word)
                                            for word in ("alpha", "beta", "gamma", "delta")]))
        if "anchors" in system:
            self.calls.append("extract")
            return json.dumps(dict(anchors=[dict(hit=i+1, role="context", metric_zh="观察值",
                metric_en="observed", scope_zh=self.scope[i], scope_en="Campus", value=v, unit=self.unit,
                quote=self.quotes[i], as_of=getattr(self, "observed", str(YEAR)), origin=self.origin) for i, v in enumerate(self.values)]))
        self.calls.append("world")
        return '{"baseline_anchors":{"status":"ok","anchors":[{"value":99}]}}'

    def world(self, question="青松学院未来留存表现如何？", horizon="12m", countries=None, **overrides):
        slots = dict(target="青松学院", metric="留存率", event="维持现状")
        slots.update(overrides)
        return engine.build_v2_world(question, slots=slots, time_horizon=horizon, countries=countries,
                                     llm_fn=self.llm, search_fn=self.search)


def test_rate_and_publications_use_matching_sources():
    provider = Provider()
    world = provider.world()
    result = quantify(world)
    assert result["metric"]["tier"] == "direct" and result["headline_formatted"] == "81%"
    assert result["used_anchor_ids"] == ["S1", "S2"]
    assert result["models_used"] == ["benchmark_median"]
    assert provider.calls == ["plan", "search", "search", "search", "extract", "world"]
    panels = {lang: dict(quotes=[], debates=[]) for lang in ("zh", "en")}
    for pack in publication.build_publications(world, result, {}, {}, panels, None, parallel=False):
        assert pack["stat"] == "81%" and pack["metric"]["tier"] == "direct"
        assert pack["article"]["sources"] == pack["report6"]["sec2_metrics"]["sources"]
        assert "S1" in str(pack["article"]["sources"]) and "S2" in str(pack["article"]["sources"])


@pytest.mark.parametrize("case", ["subdomain", "duplicate", "syndicated", "conflict", "wrong_period",
                                  "different_scope", "different_country", "other_product", "old", "shock",
                                  "unrelated_measure", "lower_bound", "one_source", "wrong_outcome"])
def test_no_false_promotion(case):
    p = Provider()
    kwargs = {}
    if case == "subdomain":
        p.domains = ["one.media.co.uk", "two.media.co.uk"]
    elif case == "duplicate":
        p.quotes[1], p.values[1] = p.quotes[0], 80
    elif case == "syndicated":
        p.origin = "同一调查中心"
    elif case == "conflict":
        p.quotes[1], p.values[1] = p.quotes[1].replace("82%", "60%"), 60
    elif case == "wrong_period":
        p.quotes[1] = p.quotes[1].replace("12个月", "6个月")
    elif case == "different_scope":
        p.scope[1] = "其他校区"
    elif case == "different_country":
        kwargs["countries"] = ["英国"]
    elif case == "other_product":
        p.quotes[1] = p.quotes[1].replace("青松学院", "绿叶学院")
    elif case == "old":
        p.quotes[1] = p.quotes[1].replace(str(YEAR), "2010")
    elif case == "shock":
        kwargs["event"] = "关闭全部校区"
    elif case == "unrelated_measure":
        p.quotes[1] = p.quotes[1].replace("留存率", "通过率")
    elif case == "lower_bound":
        p.quotes[1] = p.quotes[1].replace("达到", "超过")
    elif case == "one_source":
        p.domains.pop()
    elif case == "wrong_outcome":
        kwargs["metric"] = "留存率变化"
    world = p.world(**kwargs)
    data = quantify(world)
    assert data["metric"]["tier"] != "direct"
    assert not data["used_anchor_ids"]
    if case == "conflict":
        assert not ev.for_model(world)
        assert "冲突" in str(publication._reference_data(world, data, "zh"))


@pytest.mark.parametrize("dated", [True, False])
def test_price_keeps_monthly_unit(dated):
    p = Provider()
    p.quotes = ["Lime Studio subscription plan costs $35 per month", "Monthly billing option for Lime Studio $37/month"]
    p.observed = ev.datetime.now(ev.timezone.utc).date().isoformat()
    if dated:
        p.quotes = [p.observed + " " + s for s in p.quotes]
    p.values = [35, 37]
    p.scope = ["Lime Studio"] * 2
    p.unit = "USD/month"
    world = p.world("monthly fee", target="Lime Studio", metric="monthly fee USD", horizon="1m")
    q = quantify(world)
    if not dated:
        assert q["metric"]["tier"] != "direct" and not q["used_anchor_ids"]
        return
    assert q["headline_formatted"] == "36 USD/month"
    assert q["metric"]["unit"] == "USD/month"
    assert q["metric"]["tier"] == "direct"


def test_cache_hit_isolated_and_revalidated(tmp_path):
    p = Provider()
    cold = p.world()["baseline_anchors"]
    warm = p.world()["baseline_anchors"]
    assert cold["cache"] == "miss" and warm["cache"] == "hit"
    assert warm["anchors"] == cold["anchors"] and warm["retrieved_at"] == cold["retrieved_at"]
    assert warm["calls"] == {"llm": 0, "search": 0} and p.calls.count("plan") == 1
    with sqlite3.connect(tmp_path / "baselines.db") as db:
        assert "未来留存" not in db.execute("SELECT content FROM history").fetchone()[0]
        db.execute("UPDATE history SET expiry=0")
    assert p.world()["baseline_anchors"]["cache"] == "miss"
    with sqlite3.connect(tmp_path / "baselines.db") as db:
        assert db.execute("SELECT count(*) FROM history").fetchone()[0] == 2
        db.execute("UPDATE history SET content='bad'")
    assert p.world()["baseline_anchors"]["cache"] == "miss"
    for opts in (dict(countries=["US"]), dict(horizon="6m"), dict(event="突然停课"), dict(metric="通过率")):
        assert p.world(**opts)["baseline_anchors"]["cache"] == "miss"


def test_concurrent_requests_and_budget(monkeypatch):
    monkeypatch.setenv("LOKA_V2_SEARCH_LIMIT", "1")
    p = Provider()
    search = p.search
    def slow(*args):
        time.sleep(.1)
        return search(*args)
    p.search = slow
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: p.world()["baseline_anchors"], range(4)))
    assert p.calls.count("search") == p.calls.count("plan") == p.calls.count("extract") == 1
    assert [r["cache"] for r in results].count("hit") == 3
    monkeypatch.setenv("LOKA_V2_SEARCH_LIMIT", "0")
    assert p.world()["baseline_anchors"]["status"] == "disabled"
    monkeypatch.setenv("LOKA_V2_SEARCH_LIMIT", "1")
    monkeypatch.setenv("LOKA_BENCHMARK_NO_LEAK", "1")
    assert p.world()["baseline_anchors"]["status"] == "disabled"
    assert p.calls.count("plan") == 1


def test_failure_not_stored_or_retried(monkeypatch):
    p = Provider()
    original = p.search
    p.search = lambda *_: dict(error="timeout")
    assert p.world()["baseline_anchors"]["status"] == "unavailable"
    p.search = original
    assert p.world()["baseline_anchors"]["cache"] == "miss"
    monkeypatch.setenv("LOKA_V2_CACHE_HOURS", "0")
    assert p.world()["baseline_anchors"]["cache"] == "off"
    assert p.calls.count("plan") == 3


@pytest.mark.parametrize("k", [0, 20, 100])
def test_sample_wilson_no_external_calls(k):
    p = Provider()
    world = p.world(cohort=dict(metric="retention", horizon="1y", trials=100, successes=k))
    q = quantify(world)
    assert q["models_used"] == ["wilson"] and q["headline_num"] == k
    lo, hi = q["statistics"]["interval"]
    assert 0 <= lo <= k <= hi <= 100
    if k == 20:
        assert (lo, hi) == (13.34, 28.88)
    assert p.calls == ["world"]


def test_natural_language_observations():
    p = Provider()
    world = p.world("过去12个月留存率为36/120，未来12个月的留存率如何？")
    assert quantify(world)["headline_formatted"] == "30%"
    world = p.world("过去8个月月收入USD依次为100,110,120,130,140,150,160,170，之后如何？",
                    metric="月收入USD", horizon="1m")
    assert quantify(world)["headline_num"] == 180
    assert p.calls == ["world", "world"]


@pytest.mark.parametrize("text,rate", [
    ("过去90天，样本量为200，退款率为2.5%", 2.5),
    ("In the past 90 days sample size 100, refund rate was 18%", 18),
    ("过去90天，样本量为100，退款率为2.5%", None),
    ("过去90天，样本量为100，退款率为2%，退货率为3%", None),
    ("过去90天，样本量为80，退款率为25%，计划改变规则", None),
    ("过去90天，样本量为100，注册率为20%", None),
    ("过去30天，样本量为100，退款率为2%", None),
])
def test_rate_and_explicit_denominator_require_exact_matching_observations(text, rate):
    p = Provider()
    q = quantify(p.world(text, event=text, metric="退款率", horizon="90d"))
    assert q["headline_num"] == rate
    if rate is not None:
        assert p.calls == ["world"] and q["metric"]["basis"] == "sample"
        assert "精确值" in q["statistics"]["zh"][0]


def test_new_batch_range_is_not_the_wilson_rate_interval():
    w = Provider().world(cohort=dict(metric="retention", horizon="12m", trials=120, successes=45))
    q = quantify(w)
    assert q["statistics"]["interval"] == [29.35, 46.42]
    assert q["statistics"]["predictive_interval"] == [31, 60]
    panels = {lang: dict(quotes=[], debates=[]) for lang in ("zh", "en")}
    zh, en = publication.build_publications(w, q, {}, {}, panels, lambda *_: json.dumps(
        dict(decision="历史样本中…人，结果满足…的比例。", stop="任何一个对象不再留存就停止。")), parallel=False)
    for lang, pack in (("zh", zh), ("en", en)):
        text = publication.markdown(pack, lang)
        assert "31–60" in text and "…" not in text
        assert "31–60" in pack["report6"]["sec6_resolution"]["rows"][-1]["value"]
        assert all("%" not in row["weight"] for row in pack["report6"]["sec4_matrix"]["rows"])
    assert "按情景假设" not in zh["insight"]


@pytest.mark.parametrize("k,n", [(0, 40), (40, 40), (200, 400), (20, 10000), (1, 10001)])
def test_predictive_count_bounds_and_work_limit(k, n):
    stats = quantify(Provider().world(cohort=dict(metric="retention", horizon="12m",
                                                   trials=n, successes=k)))["statistics"]
    if n > 10000:
        assert "predictive_interval" not in stats
    else:
        lo, hi = stats["predictive_interval"]
        assert 0 <= lo <= k <= hi <= n


@pytest.mark.parametrize("k,n,window", [(20, 0, "1y"), (35, 30, "1y"), (20, 30, "6m"), (2, 20, "1y"),
                                        (1.1, 30, "12m"), (True, 120, "12m")])
def test_invalid_cohort_is_never_silently_replaced(k, n, window):
    q = quantify(Provider().world(cohort=dict(metric="retention", horizon=window, trials=n, successes=k)))
    assert q["metric"]["tier"] == "qualitative"


@pytest.mark.parametrize("values,method,expected", [
    ([50]*10, "persistence", 50),
    (list(range(20, 32)), "linear_trend", 33),
    ([10, 1000]*6, "persistence", 1000),
    ([10, 1000, 100]*4, None, None),
    ([10, None]*6, None, None),
    ([10, 12], None, None),
])
def test_rolling_selection(values, method, expected):
    p = Provider()
    label = "Monthly revenue USD"
    world = p.world("forecast monthly revenue", metric=label, horizon="2m",
                    history=dict(metric=label, unit="USD/month", frequency="monthly", values=values))
    q = quantify(world)
    assert q["headline_num"] == expected
    if method:
        assert p.calls == ["world"] and q["models_used"] == [method] and q["statistics"]["folds"] >= 4
    else:
        assert q["metric"]["tier"] != "direct"



def test_days_and_calendar_months_are_not_equivalent():
    p = Provider()
    one = p.world("过去30天历史样本中，120人中有45人通过，下一批通过率如何？", metric="通过率", horizon="30d")
    assert quantify(one)["headline_formatted"] == "37.5%"
    other = p.world("过去30天历史样本中，120人中有45人通过，下一批通过率如何？", metric="通过率", horizon="1m")
    assert quantify(other)["metric"]["tier"] == "qualitative"


def test_multi_cohort_all_or_none():
    p = Provider()
    plans = [dict(label=name, cohort=dict(metric="pass", period="2025-05", horizon="30d", successes=k, trials=100))
             for name, k in (("North", 72), ("South", 65))]
    world = p.world(target="North vs South", metric="pass rate", horizon="30d", plans=plans)
    q = quantify(world)
    assert q["models_used"] == ["wilson"] and q["metric"]["tier"] == "direct"
    assert [b["val"] for b in q["bars_numeric"]] == ["72%", "65%"]
    assert p.calls == ["world"]
    for key, value in (("metric", "retention"), ("horizon", "1m"), ("period", "2025-06"), ("trials", 5)):
        original = world["plans"][0]["cohort"]
        world["plans"][0]["cohort"] = dict(original, **{key:value})
        assert quantify(world)["metric"]["tier"] == "qualitative"
        world["plans"][0]["cohort"] = original


def test_multilingual_single_publisher_is_only_a_listing():
    p = Provider()
    p.domains = ["docs.example.org", "help.example.org"]
    p.quotes = ["Lime Studio 每月费用为 20 美元", "Lime Studio US$20 / 月"]
    p.values = [20, 20]
    p.scope = ["Lime Studio"] * 2
    p.unit = "USD/month"
    q = quantify(p.world("monthly fee", target="Lime Studio", metric="monthly fee USD", horizon="1m"))
    assert q["metric"]["tier"] == "conditional"
    assert q["headline_num"] is None and q["headline_formatted"] == "20 USD/month"
    assert q["used_anchor_ids"] == ["S1"]


def test_corrupt_cache_and_cancellation(monkeypatch, tmp_path):
    p = Provider()
    (tmp_path / "baselines.db").write_bytes(b"not a database")
    assert p.world()["baseline_anchors"]["cache"] == "unavailable"
    assert p.calls.count("plan") == 1
    cache = ev.cache.History(tmp_path / "cancel.db", 90)
    def cancel():
        raise ValueError("cancel")
    with pytest.raises(ValueError, match="cancel"):
        ev.cache.cached(cache, "test", pytest.fail, cancel)


def test_explicit_change_disables_extrapolation():
    p = Provider()
    world = p.world(cohort=dict(metric="retention", horizon="12m", trials=200, successes=20),
                    event="全部门店关闭")
    assert quantify(world)["metric"]["tier"] == "qualitative"



def test_truncated_annual_prices_do_not_count():
    hit = dict(hit=1, text="Lime Studio $35/month (billed annually)", url="https://example.org/rate",
               title="Lime Studio", date="", plan_id="", unit="")
    c = dict(hit=1, role="context", unit="USD/month", quote="Lime Studio $35/month", value=35,
             metric_zh="月费", metric_en="Monthly fee", scope_zh="Lime Studio", scope_en="Lime Studio")
    assert not ev.validate([hit], [c], YEAR)


def test_partial_search_cannot_promote_or_populate_history():
    p = Provider()
    original = p.search
    p.search = lambda q, limit: dict(error="timeout") if "beta" in q else original(q, limit)
    for _ in range(2):
        w = p.world()
        assert w["baseline_anchors"]["error_count"] == 1
        assert quantify(w)["metric"]["tier"] == "qualitative"
    assert p.calls.count("plan") == 2


def test_mixed_metrics_do_not_become_a_single_rate():
    p = Provider()
    w = p.world(metric="转化率与留存率", cohort=dict(metric="conversion", successes=25, trials=100, horizon="1y"))
    assert quantify(w)["metric"]["tier"] == "qualitative"


@pytest.mark.parametrize("topic,label,horizon,rate", [
    ("过去90天，200笔订单中有8笔退款，预测退款率", "退款率", "90d", 4),
    ("过去3个月，300名学员中有240人完成，预测完成率", "完成率", "3m", 80),
    ("If over the last 4 weeks 40 out of 100 users repurchased, predict repurchase rate in 4 weeks?",
     "repurchase rate", "4w", 40),
    ("In the past 6 months among 500 applicants, 250 were approved. Next batch?", "approval rate", "6m", 50),
    ("历史样本中，100人中有40人通过，预测下批30天通过率", "通过率", "30d", None),
    ("过去30天，100人中有40人通过，200人中有80人通过", "通过率", "30d", None),
    ("过去30天，100人中有40人通过，预测退款率", "退款率", "30d", None),
    ("过去30天，100人中有40人通过，计划下调门槛", "通过率", "30d", None),
])
def test_new_cohorts_without_search(topic, label, horizon, rate):
    p = Provider()
    q = quantify(p.world(topic, metric=label, horizon=horizon, event=topic))
    assert q["headline_num"] == rate
    if rate is not None:
        assert q["models_used"] == ["wilson"] and p.calls == ["world"]


def test_public_counts_require_two_groups_and_revalidation():
    p = Provider()
    p.quotes = [f"{YEAR}年青松学院12个月内，200名学员中有160人完成",
                f"青松学院{YEAR}年跟踪12个月，100人中有81人完成"]
    original = p.llm
    def counts(system, message):
        obj = json.loads(original(system, message))
        for a in obj.get("anchors", []):
            a.update(role="cohort_counts", value=999, unit="bogus")
        return json.dumps(obj)
    p.llm = counts
    w = p.world(metric="完成率")
    q = quantify(w)
    assert q["models_used"] == ["benchmark_median"] and q["headline_num"] == 80.5
    assert "160 / 200" in str(publication._reference_data(w, q, "zh"))
    comparison = q["comparison"]
    assert comparison["method"] == "source_sensitivity"
    assert comparison["threshold_pct"] == 80.5
    values = [row["above"] for row in comparison["cases"]]
    assert len(values) == 2 and min(values) < .5 < max(values)
    w["baseline_anchors"]["anchors"][1]["counts"][0] = 999
    assert quantify(w)["metric"]["tier"] == "qualitative"
    p.domains.pop()
    assert quantify(p.world("单个样本", metric="完成率"))["metric"]["tier"] == "qualitative"


def test_yearly_seasonality_selected_by_rolling_errors():
    p = Provider()
    label = "Monthly revenue USD"
    observations = [55, 101, 87, 93, 80, 50, 130, 300, 42, 10, 77, 34]*3
    q = quantify(p.world("Next quarter", metric=label, horizon="3m",
                         history=dict(metric=label, frequency="monthly", unit="USD/month", values=observations)))
    assert q["models_used"] == ["seasonal_naive"] and q["headline_num"] == 87
    assert q["statistics"]["mae"]["seasonal_naive"] == 0 and p.calls == ["world"]


@pytest.mark.parametrize("metric,unit", [("月订单量", "orders"), ("Monthly visits", "visits"),
                                         ("月申请量", "applications"), ("月新增用户数", "users"),
                                         ("Monthly units sold", "units")])
def test_monthly_volume_uses_backtest_not_search(metric, unit):
    p = Provider()
    event = f"过去8个月{metric}依次为10,20,30,40,50,60,70,80"
    world = p.world("如果" + event + "，预测下个月", event=event, metric=metric, horizon="1m")
    q = quantify(world)
    assert p.calls == ["world"]
    assert q["models_used"] == ["linear_trend"]
    assert q["headline_formatted"] == f"90 {unit}/month"
    assert publication._facts(world, q, "zh")[1] == q["headline_formatted"]
    for invalid in (event + "%", event + "万", event + ".8", event + "，改为线下"):
        assert quantify(p.world(invalid, metric=metric, event=invalid, horizon="1m"))["metric"]["tier"] != "direct"


@pytest.mark.parametrize("metric,event", [("激活率", "个账户中有40个账户激活"),
    ("离职率", "名员工中有40名员工离职"), ("复诊率", "名患者中有40名患者复诊"),
    ("取消率", "笔订单中有40笔订单取消"), ("注册率", "人中有40人注册")])
def test_matched_events_and_planning_counts(metric, event):
    p = Provider()
    text = "过去90天100" + event
    q = quantify(p.world(text, metric=metric, event=text, horizon="90d"))
    assert q["headline_formatted"] == "40%" and p.calls == ["world"]
    assert "期望数量" in q["statistics"]["zh"][1]


def test_cancelling_policy_is_not_a_stationary_cancellation_rate():
    event = "过去90天100笔订单中有40笔订单取消，现在取消退款政策"
    assert quantify(Provider().world(event, metric="取消率", event=event, horizon="90d"))["metric"]["tier"] != "direct"


def test_weekly_constraints_cache_only_safe_rewrites():
    def key(event, hours=7, country="CN", year=2026):
        spec = dict(event=event, plans=[{"id":"x", "label":"摄影"}], constraints={"weekly_hours": hours})
        return ev.cache.key_for(ev._plain("如果" + event + "，预测结果"), spec, [country], "6m", year)
    original = key("我拿出 $900 每周兼职 7h 做副业")
    equivalent = "我拿出 $900 做副业，每周兼职 7 小时"
    assert key(equivalent) == original
    assert all(k != original for k in [key(equivalent, country="FR"), key(equivalent, year=2027),
        key(equivalent, hours=9), key(equivalent.replace("900", "990")), key(equivalent+"仅限周末")])
    assert key("摄影每周兼职 7h 设计") != key("摄影设计每周兼职 7h")


def test_placeholders_are_not_observations():
    world = dict(insts=[dict(name="Council", w="unknown", d="N/A", p=[["deadline", "unknown"]])])
    row = publication._matrix(world, "en")[2][0]
    assert all(row.values()) and "unknown" not in str(row)
    assert row["constraints"] == "Constraints unconfirmed"


def test_meter_thread_safety():
    meter = engine.Meter()
    response = types.SimpleNamespace(usage=types.SimpleNamespace(
        prompt_tokens=24, prompt_cache_hit_tokens=10, completion_tokens=15), content="secret")
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _: meter.record("model", response), range(30)))
    meter.record("model", None)
    assert meter.snapshot() == dict(requests=31, failures=1, unmetered=0, models={"model": 31},
                                    cached_prompt_tokens=300, prompt_tokens=720, completion_tokens=450)
