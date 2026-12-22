"""Versioned public annual, monthly and enterprise-cohort observations. Never persist question text or search snippets."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import logging

from sqlalchemy import Column, DateTime, ForeignKey, JSON, String, Table, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from . import db

log = logging.getLogger(__name__)
definition = Table("v2_metric_definition", db.Base.metadata,
    Column("key", String(180), primary_key=True), Column("unit", String(32), nullable=False),
    Column("label", String(120), nullable=False), Column("frequency", String(12), nullable=False))
observations = Table("v2_baseline_observation", db.Base.metadata,
    Column("id", String(64), primary_key=True),
    Column("definition", ForeignKey(definition.c.key), nullable=False),
    Column("series", String(256), nullable=False, index=True),
    Column("available_at", DateTime(timezone=True), nullable=False, index=True),
    Column("snapshot", JSON, nullable=False))
inputs = Table("v2_forecast_input", db.Base.metadata,
    Column("run", String(64), primary_key=True),
    Column("observation", ForeignKey(observations.c.id), primary_key=True),
    Column("as_of", DateTime(timezone=True), nullable=False),
    Column("decision", String(40), nullable=False),
    Column("solver", JSON, nullable=False))


forecasts = Table("v2_forecast_record", db.Base.metadata,
    Column("run_id", String(64), primary_key=True),
    Column("spec_hash", String(64), nullable=False, index=True),
    Column("issued_at", DateTime(timezone=True), nullable=False),
    Column("target_at", DateTime(timezone=True), index=True),
    Column("tier", String(24), nullable=False),
    Column("snapshot", JSON, nullable=False))


def publish(row):
    """Append the private audit record. The run artifact is authoritative if SQL is unavailable."""
    def save(conn):
        conn.execute(insert(forecasts).values(
            run_id=row["run_id"], spec_hash=row["spec_hash"], tier=row["tier"],
            issued_at=datetime.fromisoformat(row["issued_at"]),
            target_at=datetime.fromisoformat(row["target_at"]) if row.get("target_at") else None,
            snapshot=row).on_conflict_do_nothing())
        existing = conn.scalar(select(forecasts.c.snapshot).where(forecasts.c.run_id == row["run_id"]))
        if existing != row:
            raise ValueError("Forecast ID collision")
        return True
    return _run(save)


def _digest(key, data):
    payload = json.dumps([key, data], sort_keys=True, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def _enabled():
    return (db._engine is not None and db._engine.dialect.name == "postgresql"
            and os.getenv("LOKA_V2_REGISTRY", "1").lower() not in ("0", "off", "false"))


def _run(fn):
    if not _enabled():
        return
    try:
        with db._engine.begin() as conn:
            conn.exec_driver_sql("SET LOCAL statement_timeout = '1500ms'")
            return fn(conn)
    except (SQLAlchemyError, TypeError, ValueError, KeyError, OverflowError) as exc:
        log.warning("V2 public registry unavailable (%s)", type(exc).__name__)


def as_of(key, when, max_age=None):
    """Only versions already available by this instant. No live fallback for replay."""
    def read(conn):
        query = select(observations).where(observations.c.series == key, observations.c.available_at <= when)
        if max_age is not None:
            query = query.where(observations.c.available_at >= when - timedelta(hours=max_age))
        row = conn.execute(query.order_by(observations.c.available_at.desc(), observations.c.id.desc()).limit(1)).mappings().first()
        if row and _digest(key, row["snapshot"]) == row["id"]:
            return dict(row["snapshot"], observation_id=row["id"])
    return _run(read)


def store(key, ind, entry, source):
    """Called only after schema and date validation by a first-party provider adapter."""
    data = {field: entry[field] for field in
            ("provider", "iso", "origin", "unit", "points", "updated", "retrieved_at")}
    data["source"] = source
    frequency = getattr(ind, "frequency", "annual")
    if frequency == "annual":
        code = "annual-v1/" + data["provider"] + "/" + (ind.wb if data["provider"] == "wb" else ind.owid[0])
    else:
        data["code"] = ind.code
        code = "official-v1/" + data["provider"] + "/" + ind.code
    oid = _digest(key, data)
    def save(conn):
        conn.execute(insert(definition).values(key=code, unit=ind.unit, label=ind.en,
                                              frequency=frequency).on_conflict_do_nothing())
        conn.execute(insert(observations).values(id=oid, definition=code, series=key, snapshot=data,
                     available_at=datetime.fromisoformat(entry["retrieved_at"])).on_conflict_do_nothing())
        return oid
    return _run(save)


def record(run, world, result):
    from .services.v2_usage import RUNTIME
    bundle = world.get("baseline_anchors") or {}
    moment = datetime.now(timezone.utc)
    used = result.get("used_anchor_ids") or []
    def save(conn):
        for a in bundle.get("anchors", []):
            oid = a.get("observation_id")
            if not oid or a.get("role") not in ("annual", "monthly", "cohort"):
                continue
            decision = ("used" if a["id"] in used else "stale" if a.get("freshness") == "stale" else
                        a["check"] if a.get("check") in ("conflict", "shared") else "context")
            conn.execute(insert(inputs).values(run=run, observation=oid, as_of=moment, decision=decision,
                solver=dict(version=RUNTIME["rules"], seed=result.get("seed"),
                            models=result.get("models_used", []), tier=result["metric"]["tier"],
                            horizon=world.get("time_horizon"))).on_conflict_do_nothing())
    if any(a.get("observation_id") for a in bundle.get("anchors", [])):
        _run(save)
