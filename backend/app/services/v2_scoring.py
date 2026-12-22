"""Offline, point-in-time scoring of frozen V2 runs against independently supplied labels.

One row per run. Baselines are embedded at issue time and compared only on paired rows.
No inference, network, or mutable app state is involved.
"""
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from hashlib import sha256
import json
from math import fsum, isclose, isfinite
from statistics import mean


VERSION = "v2.8.4-1"
KINDS = {"binary", "rate", "numeric", "date", "multiclass"}
TIERS = ("direct", "conditional", "qualitative", "failed")


def _text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing or invalid {field}")
    return value


def _instant(value):
    t = datetime.fromisoformat(_text(value, "timestamp"))
    if t.tzinfo is None:
        raise ValueError("Timestamps must include a timezone")
    return t.astimezone(timezone.utc)


def _number(x, lo=-float("inf"), hi=float("inf")):
    if type(x) not in (int, float) or not isfinite(x) or not lo <= x <= hi:
        raise ValueError(f"Expected finite number in [{lo}, {hi}]")
    return x


def _encoded(row):
    return json.dumps(row, sort_keys=True, allow_nan=False, separators=(",", ":"))


def _unique(rows, keys):
    """Reject conflicting reruns rather than letting file order choose the baseline."""
    seen = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Expected an object per record")
        key = tuple(_text(row.get(k), k) for k in keys)
        if "record_hash" in row:
            body = _encoded({k: v for k, v in row.items() if k != "record_hash"})
            if sha256(body.encode()).hexdigest() != row["record_hash"]:
                raise ValueError(f"Invalid record_hash for {key}")
        if key in seen:
            if _encoded(row) != _encoded(seen[key]):
                raise ValueError(f"Conflicting records for {key}")
        else:
            seen[key] = row
            yield row


def _value(kind, x):
    if kind == "date":
        return date.fromisoformat(_text(x, "date")).toordinal()
    if kind == "multiclass":
        if not isinstance(x, dict) or len(x) < 2:
            raise ValueError("Expected probabilities keyed by distinct outcome IDs")
        for key in x:
            _text(key, "outcome ID")
        if not isclose(fsum(_number(p, 0, 1) for p in x.values()), 1, abs_tol=1e-8):
            raise ValueError("Multiclass probabilities must sum to one")
        return x
    if kind in ("binary", "rate"):
        return _number(x, 0, 1 if kind == "binary" else 100)
    return _number(x)


def _actual(kind, label):
    value = label.get("value")
    if kind == "multiclass":
        return _text(value, "winning outcome ID")
    if kind == "binary" and _number(value) not in (0, 1):
        raise ValueError("A binary label must be 0 or 1")
    if kind == "rate" and ("trials" in label or "successes" in label):
        n, k = label.get("trials"), label.get("successes")
        if type(n) is not int or n < 1:
            raise ValueError("Expected positive integer trials")
        if "successes" in label:
            if type(k) is not int or not 0 <= k <= n:
                raise ValueError("Invalid successes")
            exact = 100 * k / n
            if value is not None and not isclose(_value(kind, value), exact, abs_tol=0.005):
                raise ValueError("Rate and counts disagree")
            return exact
    return _value(kind, value)


def _loss(kind, prediction, actual):
    if kind == "multiclass":
        if actual not in prediction:
            raise ValueError("Unknown winning outcome ID")
        return fsum((p - (key == actual)) ** 2 for key, p in prediction.items())
    if kind == "binary":
        return (prediction - actual) ** 2
    return _number(abs(prediction - actual))


def _first_label(forecast, labels, target, cutoff):
    """Lock the first visible final adjudication. A later revision cannot rewrite history."""
    choices = []
    for r in labels:
        if r.get("spec_hash") != forecast["spec_hash"]:
            raise ValueError("Resolution spec_hash mismatch")
        if r.get("status") == "pending":
            continue
        if r.get("status") not in ("resolved", "cancelled", "conflict", "unobservable"):
            raise ValueError("Unknown resolution status")
        fetched = _instant(r.get("retrieved_at"))
        if r.get("time_basis") == "first_seen":
            contract = forecast.get("resolution") or {}
            if (not contract or r.get("published_at") is not None or
                    any(r.get(k) != contract.get(field) for k, field in (
                        ("series_code", "code"), ("geography", "iso"), ("period", "period")))):
                raise ValueError("Unmatched public observation")
            published = fetched
        else:
            published = _instant(r.get("published_at"))
        if fetched < published:
            raise ValueError("Resolution retrieved before publication")
        if fetched > cutoff:
            continue
        _text(r.get("source"), "source")
        if r["status"] == "resolved" and (not target or published < target):
            raise ValueError("Resolution predates target or target undefined")
        choices.append((fetched, r["resolution_id"], r))
    if not choices:
        return None
    choices.sort()
    if len(choices) > 1 and choices[0][0] == choices[1][0]:
        raise ValueError("Ambiguous first resolution")
    return choices[0][2]


def _score(f, labels, cutoff):
    issued, as_of = _instant(f.get("issued_at")), _instant(f.get("as_of"))
    target = _instant(f["target_at"]) if f.get("target_at") is not None else None
    if as_of > issued or (target and target <= issued):
        raise ValueError("Expected as_of <= issued_at < target_at")
    if f.get("evidence_at") is not None and _instant(f["evidence_at"]) > as_of:
        raise ValueError("Evidence not available at forecast cutoff")
    tier, kind, unit = f.get("tier"), f.get("kind"), f.get("unit")
    if tier not in TIERS:
        raise ValueError("Unknown forecast tier")
    row = dict(run_id=f["run_id"], spec_hash=_text(f.get("spec_hash"), "spec_hash"),
               scope=_text(f.get("scope"), "scope"), tier=tier, kind=kind, unit=unit,
               metric_target=f.get("metric_target") or "", horizon=f.get("horizon") or "")
    if tier != "direct":
        return dict(row, status=tier)
    if kind not in KINDS:
        return dict(row, status="unsupported")
    if not isinstance(unit, str) or (kind == "rate" and unit != "%"):
        raise ValueError("Invalid forecast unit")
    if kind == "numeric":
        _text(unit, "numeric unit")
    p = _value(kind, f.get("prediction"))
    if kind == "rate" and f.get("expected_trials") is not None:
        if type(f["expected_trials"]) is not int or f["expected_trials"] <= 0:
            raise ValueError("Invalid expected_trials")
    baseline = None if f.get("baseline") is None else _value(kind, f["baseline"])
    if kind == "multiclass" and baseline is not None and p.keys() != baseline.keys():
        raise ValueError("Baseline outcomes mismatch")
    interval = f.get("interval")
    if interval is not None:
        if kind in ("binary", "multiclass") or not isinstance(interval, list) or len(interval) != 2:
            raise ValueError("Expected numeric, rate or date interval endpoints")
        lo, hi = (_value(kind, x) for x in interval)
        if lo > hi:
            raise ValueError("Reversed prediction interval")
    label = _first_label(f, labels, target, cutoff)
    if not label:
        return dict(row, status=("unknown_target" if not target else "pending" if cutoff < target else "awaiting_label"))
    row["resolution_id"] = label["resolution_id"]
    if label["status"] != "resolved":
        return dict(row, status=label["status"])
    if label.get("unit") != unit:
        raise ValueError("Resolution unit mismatch")
    y = _actual(kind, label)
    row.update(status="scored", loss=_loss(kind, p, y))
    if baseline is not None:
        row["baseline_loss"] = _loss(kind, baseline, y)
        row["gain"] = row["baseline_loss"] - row["loss"]
    if kind == "binary":
        row.update(probability=p, outcome=y)
    if kind == "rate":
        row["trials"] = label.get("trials")
    if interval is not None:
        if kind == "rate" and f.get("expected_trials") is not None and row["trials"] != f["expected_trials"]:
            row["interval_skipped"] = "batch_size_mismatch_or_unknown"
        else:
            row.update(interval_hit=lo <= y <= hi, width=_number(hi - lo))
    return row


def _group(key, rows):
    scope, kind, unit, metric, horizon = key
    paired = [r for r in rows if "gain" in r]
    result = dict(scope=scope, kind=kind, unit=unit, metric_target=metric, horizon=horizon,
                  scored=len(rows), paired=len(paired),
                  measure="brier" if kind in ("binary", "multiclass") else "mae",
                  loss_unit={"binary": "score", "multiclass": "score", "rate": "percentage_points",
                             "date": "days"}.get(kind, unit),
                  mean_loss=mean(r["loss"] for r in rows))
    if paired:
        result.update(paired_mean_loss=mean(r["loss"] for r in paired),
                      baseline_mean_loss=mean(r["baseline_loss"] for r in paired),
                      absolute_gain=mean(r["gain"] for r in paired))
    intervals = [r for r in rows if "interval_hit" in r]
    if intervals:
        result.update(interval_count=len(intervals), coverage=mean(r["interval_hit"] for r in intervals),
                      mean_width=mean(r["width"] for r in intervals))
    if kind == "binary":
        bins = defaultdict(list)
        for r in rows:
            bins[min(9, int(10 * r["probability"]))].append(r)
        result["calibration"] = [
            dict(lower=i / 10, upper=(i + 1) / 10, count=len(group),
                 mean_probability=mean(r["probability"] for r in group),
                 observed_rate=mean(r["outcome"] for r in group)) for i, group in sorted(bins.items())]
    if kind == "rate":
        known = [r for r in rows if r["trials"]]
        if known:
            n = sum(r["trials"] for r in known)
            result.update(trials=n, weighted_batches=len(known),
                          weighted_mae=fsum(r["trials"] * r["loss"] for r in known) / n)
    return result


def _summary(rows, runs):
    counts = Counter(r["tier"] for r in rows)
    usage = [runs[row["run_id"]].get("usage") or {} for row in rows]
    totals = {}
    for key in ("requests", "prompt_tokens", "cached_prompt_tokens", "completion_tokens", "search_calls"):
        values = [u.get(key) if key == "search_calls" else (u.get("chat") or {}).get(key) for u in usage]
        known = [v for v in values if type(v) is int and v >= 0]
        totals[key] = dict(total=sum(known) if known else None, missing_runs=len(rows) - len(known))
    return dict(runs=len(rows), distinct_specs=len({r["spec_hash"] for r in rows}), usage=totals,
                tiers={k: counts[k] for k in TIERS}, statuses=dict(Counter(r["status"] for r in rows)),
                direct_coverage=counts["direct"] / len(rows) if rows else None)


def evaluate(forecasts, resolutions=(), *, as_of=None):
    """Return a JSON-ready report at the given timezone-aware ISO timestamp (default now)."""
    cutoff = _instant(as_of) if as_of is not None else datetime.now(timezone.utc)
    runs = {f["run_id"]: f for f in _unique(forecasts, ("run_id",))}
    labels = defaultdict(list)
    for label in _unique(resolutions, ("run_id", "resolution_id")):
        if label["run_id"] not in runs:
            raise ValueError("Resolution references an unknown run")
        labels[label["run_id"]].append(label)
    rows, scopes, groups = [], defaultdict(list), defaultdict(list)
    for rid, f in sorted(runs.items()):
        if _instant(f.get("issued_at")) > cutoff:
            continue
        try:
            row = _score(f, labels[rid], cutoff)
        except ValueError as error:
            raise ValueError(f"Run {rid}: {error}") from error
        rows.append(row)
        scopes[row["scope"]].append(row)
        if row["status"] == "scored":
            groups[row["scope"], row["kind"], row["unit"], row["metric_target"], row["horizon"]].append(row)
    return dict(scorer_version=VERSION, as_of=cutoff.isoformat(), rows=rows, summary=_summary(rows, runs),
                by_scope={s: _summary(rs, runs) for s, rs in scopes.items()},
                groups=[_group(key, group) for key, group in sorted(groups.items())])
