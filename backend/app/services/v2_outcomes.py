"""Resolve only explicit frozen public-series contracts. Never send the question or accept a URL."""
import csv
from datetime import datetime, timezone
import os
import re
import requests

from . import v2_public_data as annual
from . import v2_official as official
from .v2_forecast import digest
from .v2_scoring import _instant, _unique
from .v2_evidence import network_disabled


def _contract(row):
    rule = row["resolution"]
    provider, iso, code = rule["provider"], rule["iso"], rule["code"]
    if (not re.fullmatch("[A-Z]{3}", iso) or iso not in annual._countries().values()
            or iso != row["geography"] or rule["unit"] != row["unit"]):
        raise ValueError("Unmatched area or unit")
    target = _instant(row["target_at"])
    role = rule["role"]
    period = target.strftime("%Y-%m" if role == "monthly" else "%Y")
    if period != rule["period"] or row["output_kind"] != role + "_level":
        raise ValueError("Wrong period or measure")
    if role == "annual" and provider in ("wb", "owid"):
        items = [i for i in annual.INDICATORS if (i.wb if provider == "wb" else i.owid and i.owid[0]) == code]
        if not code or len(items) != 1 or row["metric_target"] != (items[0].wb or items[0].owid[0]):
            raise ValueError("Unknown annual series")
    else:
        items = [i for i in official.catalogue() if (i.provider, i.code, i.frequency) == (provider, code, role)]
        if len(items) != 1 or row["metric_target"] != code:
            raise ValueError("Unknown statistical series")
    if items[0].unit != rule["unit"] or row["kind"] != ("rate" if role == "cohort" else "numeric"):
        raise ValueError("Incompatible series")
    return items[0], provider, iso, period


def collect(forecasts, *, get=None, clock=None, budget=24):
    """One batch per invocation. The caller retains first captures across invocations."""
    if network_disabled() or os.getenv("LOKA_V2_PUBLIC_DATA", "1").lower() in ("0", "off", "false"):
        raise ValueError("Public downloads disabled")
    clock = clock or (lambda: datetime.now(timezone.utc))
    start = clock()
    calls, seen, labels, statuses = 0, {}, [], {}
    rows = list(_unique(forecasts, ("run_id",)))

    def counted(url):
        nonlocal calls
        if calls >= budget:
            raise ValueError("Request budget exhausted")
        calls += 1
        return (get or annual._download)(url)

    for row in rows:
        rid = row["run_id"]
        if not row.get("record_hash") or row.get("tier") != "direct" or not row.get("resolution"):
            statuses[rid] = "no_public_contract"
            continue
        if _instant(row["target_at"]) > start:
            statuses[rid] = "pending"
            continue
        item, provider, iso, period = _contract(row)
        key = (provider, iso, row["resolution"]["code"])
        if key not in seen:
            seen[key] = None
            try:
                if provider in ("wb", "owid"):
                    seen[key] = annual._fetch(item, iso, provider, counted, start.date())
                else:
                    seen[key] = official.fetch(item, iso, counted, start)
            except (ValueError, TypeError, KeyError, IndexError, OverflowError, AttributeError,
                    OSError, csv.Error, requests.RequestException):
                pass
        entry = seen[key]
        if not entry:
            statuses[rid] = "unavailable"
            continue
        if entry["origin"] != row["resolution"]["origin"]:
            statuses[rid] = "definition_changed"
            continue
        point = next((p for p in entry["points"] if str(p[0]) == period), None)
        if not point:
            statuses[rid] = "awaiting_label"
            continue
        if provider == "eurostat":
            last = row["resolution"]["last_observed"]
            if last >= period or entry["points"][0][0] > last or any(
                    last < t <= period and "b" in flag for t, _, flag in entry["points"]):
                statuses[rid] = "definition_changed"
                continue
        if len(point) > 2 and point[2]:
            statuses[rid] = "flagged_observation"
            continue
        # A dataset update time is not a per-observation release time.
        retrieved = clock().isoformat()
        label = dict(run_id=rid, spec_hash=row["spec_hash"], status="resolved",
                     value=point[1], unit=item.unit, source=annual._page(item, iso, provider),
                     series_code=key[2], geography=iso, period=period, dataset_updated=entry.get("updated"),
                     time_basis="first_seen", retrieved_at=retrieved)
        label["resolution_id"] = digest(label)
        labels.append(label)
        statuses[rid] = "resolved"
    return dict(calls=calls, statuses=statuses, labels=labels)
