"""Publish a versioned, append-only forecast without retaining private prompts in the ledger."""
import calendar
import hashlib
import json
import math
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from .horizon_utils import normalize_horizon
from .v2_usage import RUNTIME


def digest(data):
    canonical = json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def target_time(issued, horizon, annual_year=None):
    if annual_year:
        return datetime(int(annual_year), 12, 31, 23, 59, 59, tzinfo=timezone.utc)
    code = normalize_horizon(horizon, strict=True)
    if not code:
        return None
    n, unit = int(code[:-1]), code[-1]
    if unit in ("d", "w"):
        return issued + timedelta(days=n * (7 if unit == "w" else 1))
    years, month = divmod(issued.month - 1 + n * (12 if unit == "y" else 1), 12)
    year = issued.year + years
    return issued.replace(year=year, month=month+1, day=min(issued.day, calendar.monthrange(year, month+1)[1]))


def _finite(x):
    return type(x) in (float, int) and math.isfinite(x)


def _estimate(metric, quant, stats, world):
    """Do not score a proxy, selected option, or counterfactual as the requested outcome."""
    value = quant.get("headline_num")
    kind = metric.get("kind")
    unit = metric.get("unit", "")
    data = dict(kind="unsupported", unit=unit, prediction=None, baseline=None, interval=None)
    if metric.get("tier") != "direct" or not _finite(value) or quant.get("bars_numeric"):
        return data
    if kind == "probability" and 0 <= value <= 100 and metric.get("basis") == "sample":
        data.update(kind="rate", prediction=value, unit="%")
        size, bounds = stats.get("predictive_size"), stats.get("predictive_interval")
        if size and bounds:
            data.update(expected_trials=size, interval=[100 * x / size for x in bounds])
        if stats.get("trials"):
            data["baseline"] = 100 * stats["successes"] / stats["trials"]
    elif kind == "cohort_level":
        data.update(kind="rate", prediction=value, unit="%", baseline=stats.get("baseline_value"))
    elif kind == "probability" and metric.get("basis") == "benchmark":
        data.update(kind="rate", prediction=value, unit="%")
    elif kind in ("amount", "count", "annual_level", "monthly_level", "duration", "score", "change_pct") and unit:
        data.update(kind="numeric", prediction=value)
        base = stats.get("baseline_value")
        history = (world.get("history") or {}).get("values") or []
        if base is None and metric.get("basis") == "history" and history:
            base = history[-1]
        if _finite(base):
            data["baseline"] = base
    return data


def freeze(world, quant, usage, *, issued=None, run_id=None):
    issued = issued or datetime.now(timezone.utc)
    metric, stats = quant.get("metric") or {}, quant.get("statistics") or {}
    target = target_time(issued, world.get("time_horizon"), stats.get("forecast_year"))
    if metric.get("kind") == "monthly_level" and stats.get("forecast_period"):
        year, month = map(int, stats["forecast_period"].split("-"))
        target = datetime(year, month, calendar.monthrange(year, month)[1], 23, 59, 59, tzinfo=timezone.utc)
    original = {k: world.get(k) for k in ("scope", "question", "event", "target", "requested_metric",
                                         "time_horizon", "constraints", "cohort", "history", "explicit_countries")}
    original["plans"] = sorted([{k: v for k, v in plan.items() if k not in ("label_en", "label_zh")}
                                for plan in world.get("plans") or []], key=digest)
    for field in ("shock_magnitude", "shock_unit", "sectors", "active_riders", "active_workers", "daily_orders"):
        if field in world:
            original[field] = world[field]
    original["document_hash"] = world.get("document_hash")
    bundle = world.get("baseline_anchors") or {}
    refs = []
    times = []
    for a in [*(bundle.get("anchors") or []), *(world.get("commerce") or {}).get("anchors", [])]:
        used = a.get("id") in (quant.get("used_anchor_ids") or [])
        refs.append(dict(id=a.get("id"), version=a.get("observation_id") or digest(a), used=used))
        if used:
            stamp = a.get("retrieved_at") or bundle.get("retrieved_at")
            if stamp:
                try:
                    instant = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
                    if instant.tzinfo:
                        times.append(instant.astimezone(timezone.utc))
                except (ValueError, AttributeError):
                    pass
    row = dict(schema=1, run_id=run_id or uuid4().hex, spec_hash=digest(original),
               issued_at=issued.isoformat(), as_of=issued.isoformat(),
               target_at=target.isoformat() if target else None, scope=world.get("scope") or "world",
               tier=metric.get("tier", "qualitative"), requested_kind=metric.get("requested_kind", metric.get("kind")),
               requested_unit=metric.get("requested_unit", metric.get("unit")), metric_target=metric.get("target"),
               output_kind=metric.get("kind"), horizon=world.get("time_horizon"),
               solver=quant.get("models_used", []), seed=quant.get("seed"), version=RUNTIME["rules"],
               evidence=refs, input_run_id=quant.get("forecast_run_id"), usage=usage, result_hash=digest(quant),
               **_estimate(metric, quant, stats, world))
    if row["tier"] == "conditional":
        row["scenario_type"] = quant.get("scenario_type")
        row["proxy_display"] = quant.get("headline_formatted")
    if metric.get("kind") == "annual_level":
        from .v2_public_data import match
        found = match(world)
        if found:
            ind, iso = found
            row.update(metric_target=ind.wb or ind.owid[0], geography=iso)
    if metric.get("kind") in ("monthly_level", "cohort_level"):
        from .v2_official import match
        found = match(world)
        if found:
            ind, iso = found
            row.update(metric_target=ind.code, geography=iso)
    if metric.get("kind") in ("monthly_level", "cohort_level", "annual_level") and row["tier"] == "direct":
        inputs = [a for a in bundle["anchors"] if a.get("id") in quant["used_anchor_ids"]]
        if len(inputs) == 1 and found:
            a = inputs[0]
            provider = a["provider"]
            code = (ind.wb if provider == "wb" else ind.owid[0] if provider == "owid" else ind.code)
            row["resolution"] = dict(provider=provider, iso=iso, code=code, role=a["role"],
                                     period=stats.get("forecast_period") or str(stats["forecast_year"]),
                                     unit=ind.unit, origin=a["origin"], last_observed=a["as_of"])
    if times:
        row["evidence_at"] = max(times).isoformat()
        if max(times) > issued:
            raise ValueError("Forecast depends on evidence from the future")
    row["record_hash"] = digest(row)
    return row


def failure(ctx, stage):
    """Record a failed attempt without retaining prompts, exceptions or partial predictions."""
    world = ctx.artifacts.get("v2_world") or dict(question=ctx.requirement, scope=ctx.scope,
                                                 time_horizon=ctx.time_horizon)
    row = freeze(world, {"metric": {"tier": "failed"}}, {"failed_stage": stage})
    archive(ctx.run_dir, row)
    return row


def archive(folder, row):
    """Publish the fully written file atomically. No overwrite, including concurrent writers."""
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", row["run_id"]):
        raise ValueError("Invalid forecast run ID")
    if digest({k: v for k, v in row.items() if k != "record_hash"}) != row.get("record_hash"):
        raise ValueError("Invalid forecast record hash")
    directory = Path(folder) / "forecast_records"
    directory.mkdir(exist_ok=True)
    dest = directory / (row["run_id"] + ".json")
    with NamedTemporaryFile(dir=directory, delete=False) as handle:
        tmp = Path(handle.name)
    try:
        tmp.write_text(json.dumps(row, ensure_ascii=False, allow_nan=False, indent=2), encoding="utf8")
        try:
            os.link(tmp, dest)
        except FileExistsError:
            if json.loads(dest.read_text(encoding="utf8")) != row:
                raise ValueError("Conflicting forecast run ID")
    finally:
        tmp.unlink(missing_ok=True)
    return dest
