"""No live services are required to validate forecasting and scoring contracts."""
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
import sys

import pytest


BACKEND = Path(__file__).resolve().parents[1]
evaluate = runpy.run_path(str(BACKEND / "app/services/v2_scoring.py"))["evaluate"]
ISSUE = "2025-01-01T00:00:00Z"
DUE = "2025-02-01T00:00:00Z"
END = "2025-03-01T00:00:00Z"


def case(run="a", p=.8, y=1, kind="binary", unit="probability", baseline=.5):
    forecast = dict(run_id=run, spec_hash=run, scope="personal", issued_at=ISSUE, as_of=ISSUE,
                    target_at=DUE, tier="direct", kind=kind, unit=unit, prediction=p, baseline=baseline)
    label = dict(run_id=run, spec_hash=run, resolution_id="first", status="resolved", value=y, unit=unit,
                 source="independent test set", published_at=DUE, retrieved_at=DUE)
    return forecast, label


def report(*cases):
    return evaluate(*zip(*cases), as_of=END)


def test_paired_gain_and_end_bins():
    a = case()
    b = case("b", .3, 0)
    c = case("c", 1, 0, baseline=None)
    summary = report(a, b, c)
    assert summary == report(c, a, b, a)
    group, = summary["groups"]
    assert group["mean_loss"] == pytest.approx(1.13 / 3)
    assert group["paired_mean_loss"] == pytest.approx(.065)
    assert group["paired"] == 2 and group["absolute_gain"] == pytest.approx(.185)
    assert group["calibration"][-1] == dict(lower=.9, upper=1, count=1, mean_probability=1, observed_rate=0)


def test_duplicates_and_mutation():
    f, r = case()
    with pytest.raises(ValueError, match="Conflicting"):
        evaluate([f, dict(f, baseline=.99)])
    with pytest.raises(ValueError, match="Conflicting"):
        evaluate([f], [r, dict(r, value=0)])
    with pytest.raises(ValueError, match="Ambiguous"):
        evaluate([f], [dict(r, resolution_id="bad"), r])
    f["record_hash"] = sha256(json.dumps(f, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    assert report((f, r))["summary"]["runs"] == 1
    with pytest.raises(ValueError, match="record_hash"):
        evaluate([dict(f, prediction=.7)])


def test_availability_and_first_publication():
    f, r = case()
    r["retrieved_at"] = "2025-02-07T00:00:00Z"
    revision = dict(r, resolution_id="rev2", retrieved_at=END, value=0)
    assert evaluate([f], [r], as_of="2024-12-31T23:00:00Z")["summary"]["runs"] == 0
    assert evaluate([f], [r], as_of=ISSUE)["summary"]["statuses"] == {"pending": 1}
    assert evaluate([f], [r], as_of=DUE)["summary"]["statuses"] == {"awaiting_label": 1}
    entry, = evaluate([f], [revision, r], as_of=END)["rows"]
    assert entry["resolution_id"] == "first" and entry["outcome"] == 1


@pytest.mark.parametrize("change", [
    dict(prediction=True), dict(baseline=90), dict(prediction=float("nan")),
    dict(evidence_at=DUE), dict(as_of=DUE), dict(target_at=ISSUE), dict(as_of="2025-01-01"),
])
def test_bad_forecasts(change):
    f, r = case()
    with pytest.raises(ValueError):
        report((dict(f, **change), r))


@pytest.mark.parametrize("change", [
    dict(published_at=ISSUE), dict(retrieved_at=ISSUE), dict(value=.5), dict(value=True),
    dict(source=""), dict(spec_hash="wrong"), dict(unit="%"), dict(run_id="other"),
])
def test_bad_labels(change):
    f, r = case()
    with pytest.raises(ValueError):
        report((f, dict(r, **change)))


def test_abstentions_and_denominators():
    f, r = case()
    skipped = [dict(f, tier=t, run_id=t, prediction=None, target_at=None)
               for t in ("conditional", "qualitative", "failed")]
    result = evaluate([f, *skipped], [dict(r, status="cancelled")], as_of=END)
    assert not result["groups"]
    assert result["summary"]["direct_coverage"] == .25
    assert result["summary"]["statuses"] == dict(cancelled=1, conditional=1, qualitative=1, failed=1)
    assert evaluate([dict(f, target_at=None)])["rows"][0]["status"] == "unknown_target"


def test_usage_is_per_unique_run_and_missing_stays_unknown():
    f, _ = case()
    known = dict(f, usage={"chat": {"requests": 8}, "search_calls": 0})
    result = evaluate([known, known, dict(f, run_id="b")], as_of=END)["summary"]
    assert result["distinct_specs"] == 1 and result["runs"] == 2
    assert result["usage"]["requests"] == {"total": 8, "missing_runs": 1}
    assert result["usage"]["search_calls"] == {"total": 0, "missing_runs": 1}
    assert result["usage"]["prompt_tokens"] == {"total": None, "missing_runs": 2}


def test_separate_targets_and_horizons():
    pairs = [case(str(i), 20, 25, "rate", "%", None) for i in range(3)]
    pairs[0][0].update(horizon="1m", metric_target="pass")
    pairs[1][0].update(horizon="3m", metric_target="pass")
    pairs[2][0].update(horizon="3m", metric_target="renewal")
    assert len(report(*pairs)["groups"]) == 3


def test_rate_counts_intervals_and_population_weighted_error():
    fa, ra = case("a", 35, 40, "rate", "%", None)
    fb, rb = case("b", 10, 25, "rate", "%", None)
    fa.update(interval=[30, 40], expected_trials=100)
    fb.update(interval=[2, 20], expected_trials=100)
    ra.update(successes=40, trials=100)
    rb.update(successes=5, trials=20)
    group, = report((fa, ra), (fb, rb))["groups"]
    assert group["mean_loss"] == 10
    assert group["weighted_mae"] == pytest.approx((5 * 100 + 15 * 20) / 120)
    assert group["coverage"] == 1 and group["mean_width"] == 10 and group["interval_count"] == 1
    with pytest.raises(ValueError):
        report((fa, dict(ra, trials=12)))


def test_dates_and_units_never_pooled():
    cases = [
        case("a", "2025-01-27", "2025-01-30", "date", "date", "2025-01-25"),
        case("b", 101, 202, "numeric", "USD", None),
        case("c", 23, 25, "numeric", "days", None),
        case("d", 31, 40, "numeric", "%", None),
        case("e", 30, 42, "rate", "%", None),
        case("f", 110, 205, "numeric", "USD", None),
    ]
    cases[-1][0]["scope"] = "world"
    groups = report(*cases)["groups"]
    assert len(groups) == len(cases)
    dates, = [g for g in groups if g["kind"] == "date"]
    assert dates["mean_loss"] == 3 and dates["absolute_gain"] == 2


def test_exclusive_outcome_ids():
    f, r = case("a", {"X": .3, "Y": .7}, "Y", "multiclass", "class", {"Y": .5, "X": .5})
    group, = report((f, r))["groups"]
    assert group["mean_loss"] == pytest.approx(.18)
    assert group["absolute_gain"] == pytest.approx(.32)
    for bad in ({"Z": .8, "X": .2}, {"Y": .5, "X": .55}):
        with pytest.raises(ValueError):
            report((dict(f, baseline=bad), r))


def test_cli_json_and_jsonl(tmp_path):
    f, r = case()
    forecasts, labels = tmp_path / "runs.jsonl", tmp_path / "labels.json"
    forecasts.write_text(json.dumps(f) + "\n" + json.dumps(dict(f, run_id="b")), encoding="utf8")
    labels.write_text(json.dumps([r], indent=2), encoding="utf8")
    args = [sys.executable, "-I", "-B", str(BACKEND / "scripts/score_v2.py"), "--forecasts", str(forecasts),
            "--resolutions", str(labels), "--as-of", END]
    result = json.loads(subprocess.check_output(args, cwd=tmp_path))
    assert result["summary"]["statuses"] == {"scored": 1, "awaiting_label": 1}
    labels.write_text('{"run_id":"a","run_id":"a"}', encoding="utf8")
    failed = subprocess.run(args, capture_output=True)
    assert failed.returncode == 2 and b"Duplicate JSON object key" in failed.stderr
