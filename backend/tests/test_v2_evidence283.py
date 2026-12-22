"""V2.8.3 evidence gates. No live providers, application bootstrap or database."""
from datetime import datetime, timezone
import importlib
import itertools
import json
from pathlib import Path
import sys
import types

import pytest


pkg = types.ModuleType("_evidence283")
pkg.__path__ = [str(Path(__file__).resolve().parents[1] / "app" / "services")]
sys.modules[pkg.__name__] = pkg
ev = importlib.import_module(pkg.__name__ + ".v2_evidence")
cross = ev.cross
YEAR = datetime.now(timezone.utc).year - 1
SPEC = dict(event="status quo", target="Frost", requested_metric="completion rate",
            metric=dict(kind="probability", target="completion", horizon="90d"))


def observation(quote, i=1, prefix="", suffix="", domain="example.org", purpose="baseline"):
    hit = dict(hit=i, date="", url=f"https://{domain}/survey", title="Frost",
               text=ev._plain(prefix + quote + suffix), plan_id="", unit="", purpose=purpose)
    candidate = dict(hit=i, role="cohort_counts", as_of=str(YEAR), quote=quote,
                     metric_en="Completion", metric_zh="完成情况", scope_en="Frost", scope_zh="项目")
    return hit, candidate


def review(records):
    hits, candidates = zip(*records)
    anchors = ev.validate(hits, candidates, YEAR + 1, SPEC)
    bundle = ev._review(dict(anchors=anchors, status="ok"), SPEC, [])
    return dict(SPEC, baseline_anchors=bundle)


@pytest.mark.parametrize("prefix,suffix", [
    ("入组150人，完成回访100人，", ""),
    ("150人入组，100人完成随访。", ""),
    ("入组0人。", ""),
    ("Initial cohort of 160, follow-up sample of 100. ", ""),
    ("150 students enrolled, 100 followed up. ", ""),
    ("150 participants enrolled, 100 completed follow-up. ", ""),
    ("n = 0. ", ""),
    ("样本量为500人。", ""),
    ("仅统计成功回访人群。", ""),
    ("Among respondents only, ", ""),
    ("", "，另有20人失访"),
    ("", " with attrition of 12%"),
    ("", " (imputed)"),
    ("", "为估算值"),
])
def test_qualifications_cannot_be_trimmed(prefix, suffix):
    q = f"{YEAR}年跟踪90天，100名学员中有75人完成"
    spec = review([observation(q, prefix=prefix, suffix=suffix)])
    assert not spec["baseline_anchors"]["anchors"]
    assert not cross.sample_counts(prefix + q + suffix, "completion")


def test_cohort_fields_come_only_from_observation():
    q = f"{YEAR}年3月12日跟踪90天，100名学员中有75人完成"
    hit, candidate = observation(q, prefix="入组100人，完成随访100人，无失访。")
    candidate.update(enrolled=5000, origin="made up study", value=100, study_keys=["fabricated"])
    spec = review([(hit, candidate)])
    row, = spec["baseline_anchors"]["anchors"]
    assert row["cohort"] == dict(outcome="completion", enrolled=100, followed=100, sample_size=None,
                                 risk="", denominator=100, events=75, entity="person",
                                 basis="counts", window=[["days", 90]])
    assert not row["study_keys"] and not row["origin"]
    assert row["evidence_role"] == "historical_rate" and row["value"] == 75
    assert not row["eligible"]


def test_percent_must_agree_with_explicit_counts_to_reported_precision():
    text = f"{YEAR}年90天内，300名学员中有200人完成，完成率"
    for pct, accepted in [(66.7, True), (66.5, False)]:
        hit, candidate = observation(f"{text}{pct}%")
        spec = review([(hit, dict(candidate, role="context", unit="%", value=pct))])
        assert bool(spec["baseline_anchors"]["anchors"]) is accepted


def test_counts_with_inconsistent_units_cannot_form_a_rate():
    assert not cross.sample_counts("200名用户中有42笔退款", "refund")
    assert cross.sample_counts("200笔订单中有42笔退款", "refund") == (42, 200)
    left = observation(f"{YEAR}年90天内，200笔订单中有150笔完成")
    right = observation(f"Frost {YEAR} survey: 76 of 100 participants completed in 90 days",
                        i=2, domain="second.edu")
    spec = review([left, right])
    assert not cross.compatible_observations(spec)
    assert not ev.for_model(spec)


def test_source_keys_propagate_transitively_without_provider_names():
    records = [
        observation(f"{YEAR}年90天内，200名学员中有150人完成", prefix="DOI:10.1234/March-A "),
        observation(f"After 90 days, 76 of 100 students completed in {YEAR}",
                    i=2, domain="report.edu", suffix=" NCT12345678"),
        observation(f"Survey {YEAR}: among 300 users, 222 completed in 90 days",
                    i=3, domain="dataset.net", prefix="10.1234/march-a NCT12345678 "),
    ]
    for order in itertools.permutations(records):
        spec = review(order)
        assert len(cross.compatible_observations(spec)) == 1
        assert len(ev.for_model(spec)) == 1
        assert all(row["check"] == "single" for row in spec["baseline_anchors"]["anchors"])


def test_independent_cohorts_do_not_pool_denominators():
    a = observation(f"{YEAR}年90天内，200名学员中有150人完成", prefix="DOI:10.1234/March-B ")
    b = observation(f"After 90 days, 76 of 100 students completed in {YEAR}",
                    i=2, domain="report.edu", suffix=" NCT12345678")
    spec = review([a, b])
    rows = cross.compatible_observations(spec)
    assert [row["counts"] for row in rows] == [[150, 200], [76, 100]]
    assert all(row["eligible"] and row["cohort"]["followed"] is None for row in rows)


def test_recent_context_is_never_a_second_baseline():
    rows = []
    for i, (domain, purpose, q) in enumerate([
        ("survey.org", "baseline", f"Frost {YEAR} 90-day completion rate 70%"),
        ("brief.edu", "recent", f"{YEAR}年90天完成率70%")], start=1):
        hit, c = observation(q, i=i, domain=domain, purpose=purpose)
        rows.append((hit, dict(c, role="context", value=70, unit="%")))
    spec = review(rows)
    assert len(cross.compatible_observations(spec)) == 1
    assert [row["evidence_role"] for row in ev.for_model(spec)] == ["historical_rate", "recent_context"]
    assert all(not row["eligible"] for row in ev.for_model(spec))


def test_single_query_budget_with_cache_and_vintage_urls(monkeypatch, tmp_path):
    monkeypatch.setenv("LOKA_V2_CACHE_PATH", str(tmp_path / "history.db"))
    monkeypatch.setenv("LOKA_V2_CACHE_HOURS", "24")
    monkeypatch.setenv("LOKA_V2_SEARCH_LIMIT", "1")
    monkeypatch.delenv("LOKA_BENCHMARK_NO_LEAK", raising=False)
    calls = []

    def llm(prompt, message):
        if "queries" in prompt:
            calls.append("plan")
            return json.dumps(dict(queries=[dict(q="changes", purpose="recent"),
                                            dict(q="followed participants"), dict(q="FOLLOWED  participants")]))
        calls.append("extract")
        assert len(json.loads(message)["hits"]) == 2
        return json.dumps(dict(anchors=[observation(f"{YEAR}年90天内，200名学员中有150人完成")[1]]))

    def search(q, limit):
        calls.append(q)
        return [dict(url="https://survey.org/results?year=" + str(y) + suffix, title="Frost",
                     content=f"{y}年90天内，200名学员中有150人完成")
                for y, suffix in [(YEAR, ""), (YEAR, "&utm_medium=source"), (YEAR-1, "")]]

    def retrieve():
        return ev.retrieve_baseline("completion?", SPEC, [], "90d", YEAR+1, llm, search, None)

    cold, warm = retrieve(), retrieve()
    assert calls == ["plan", "followed participants", "extract"]
    assert cold["calls"] == dict(llm=2, search=1)
    assert warm["calls"] == dict(llm=0, search=0)
    assert warm["anchors"] == cold["anchors"] and warm["cache"] == "hit"
