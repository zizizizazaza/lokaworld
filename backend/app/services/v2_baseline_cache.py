"""Small local history of validated public V2 observations. No prompt or raw search storage."""
from contextlib import closing, contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time
import uuid
from unicodedata import normalize

VERSION = "baseline-v83"


def _event_key(subject, spec):
    """Normalize an explicit weekly time constraint, retaining all other context."""
    event = " ".join(normalize("NFKC", str(spec.get("event") or "")).split())
    weekly = (spec.get("constraints") or {}).get("weekly_hours")
    if not event or weekly is None or subject.count(event) != 1 or len(event) >= 80:
        return subject, event
    match = list(re.finditer(
        r"每(?:周|星期)\s*(兼职|投入|可投入|有)?\s*(\d+(?:\.\d+)?)\s*(?:小时|h(?![a-z]))", event, re.I))
    if len(match) != 1 or float(match[0][2]) != weekly:
        return subject, event
    m = match[0]
    # Do not reorder clauses referring to distinct plans or time periods.
    if re.search(r"仅|限于|分别|前期|后期|改为|从|超过|不到|至少|最多|不|或|各|每周|每星期", event[:m.start()] + event[m.end():]) or any(
            p["label"].casefold() in event.casefold() for p in spec.get("plans") or []):
        return subject, event
    rest = (event[:m.start()].rstrip(" ，,") + " " + event[m.end():].lstrip(" ，,")).strip()
    return subject.replace(event, "<event>"), [rest, m[1]]


_DEFAULT = Path(__file__).resolve().parents[2] / "uploads" / ".v2-cache" / "baselines.sqlite3"


def setting(name, default, limit):
    try:
        return max(0, min(limit, int(os.getenv(name, default))))
    except ValueError:
        return default


def key_for(subject, spec, countries, horizon, year):
    """Hash exact semantic inputs; do not share between different scenarios or time windows."""
    metric = spec.get("metric") or {}
    subject, event = _event_key(subject, spec)
    data = [VERSION, subject, spec.get("scope"), spec.get("target"), event,
            spec.get("requested_metric"), [metric.get(k) for k in ("kind", "target", "currency", "horizon", "unit")],
            spec.get("constraints"),
            spec.get("has_doc_grounding"), spec.get("shock_magnitude"), spec.get("shock_unit"),
            [p["id"] for p in spec.get("plans") or []], sorted({c.strip().casefold() for c in countries}), horizon, year]
    encoded = json.dumps(data, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(encoded.encode()).hexdigest()


class History:
    def __init__(self, path, ttl):
        self.path = Path(path)
        self.ttl = ttl

    @contextmanager
    def connection(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=1.5)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS history "
                       "(k TEXT, ts REAL, expiry REAL, content TEXT, checksum TEXT, PRIMARY KEY(k,ts))")
            db.execute("CREATE TABLE IF NOT EXISTS pending (k TEXT PRIMARY KEY, owner TEXT, expiry REAL)")
            yield db

    def get(self, key):
        now = time.time()
        with self.connection() as db:
            row = db.execute("SELECT ts,expiry,content,checksum FROM history WHERE k=? ORDER BY ts DESC LIMIT 1",
                             (key,)).fetchone()
        if not row or not row[0] <= now < min(row[1], row[0] + self.ttl):
            return None
        if hashlib.sha256(row[2].encode()).hexdigest() != row[3]:
            return None
        bundle = json.loads(row[2])
        if bundle.get("status") not in ("ok", "empty") or not isinstance(bundle.get("anchors"), list):
            return None
        return dict(bundle, cache="hit", age_seconds=int(now - row[0]), queries=[],
                    calls={"search": 0, "llm": 0})

    def save(self, key, bundle):
        # Never cache transport/LLM failures, partial responses or sensitive inputs.
        if bundle.get("error_count") or bundle["status"] not in ("ok", "empty"):
            return
        content = json.dumps({k: v for k, v in bundle.items() if k not in ("queries", "calls", "cache")},
                             ensure_ascii=False, allow_nan=False)
        now = time.time()
        expiry = now + (min(300, self.ttl) if bundle["status"] == "empty" else self.ttl)
        with self.connection() as db:
            db.execute("INSERT OR REPLACE INTO history VALUES(?,?,?,?,?)",
                       (key, now, expiry, content, hashlib.sha256(content.encode()).hexdigest()))
            db.execute("DELETE FROM history WHERE ts < ?", (now - 90 * 86400,))
            db.execute("DELETE FROM history WHERE rowid IN "
                       "(SELECT rowid FROM history WHERE k=? ORDER BY ts DESC LIMIT -1 OFFSET 8)", (key,))
            db.execute("DELETE FROM history WHERE rowid IN "
                       "(SELECT rowid FROM history ORDER BY ts DESC LIMIT -1 OFFSET 2048)")

    def claim(self, key, token):
        with self.connection() as db:
            now = time.time()
            db.execute("DELETE FROM pending WHERE expiry<=?", (now,))
            return db.execute("INSERT OR IGNORE INTO pending VALUES (?,?,?)",
                              (key, token, now + 180)).rowcount == 1

    def release(self, key, token):
        with self.connection() as db:
            db.execute("DELETE FROM pending WHERE k=? AND owner=?", (key, token))


_STORAGE_ERRORS = (OSError, sqlite3.Error, ValueError, TypeError, AttributeError)


def cached(history, key, fetch, cancel_check):
    if history is None:
        return dict(fetch(), cache="off")
    token, deadline = uuid.uuid4().hex, time.monotonic() + 45
    acquired = False
    try:
        while True:
            if cancel_check:
                cancel_check()
            try:
                hit = history.get(key)
                if hit:
                    return hit
                if history.claim(key, token):
                    acquired = True
                    hit = history.get(key)
                    if hit:
                        return hit
                    break
            except _STORAGE_ERRORS:
                return dict(fetch(), cache="unavailable")
            if time.monotonic() >= deadline:
                return dict(provider="deepseek", status="unavailable", cache="busy", anchors=[],
                            queries=[], web_hits_count=0, calls={"llm": 0, "search": 0})
            time.sleep(.15)
        bundle = fetch()
        try:
            history.save(key, bundle)
        except _STORAGE_ERRORS:
            return dict(bundle, cache="unavailable")
        return dict(bundle, cache="miss")
    finally:
        if acquired:
            try:
                history.release(key, token)
            except _STORAGE_ERRORS:
                pass


def for_request(pricing, injected):
    # Fixtures and custom providers never populate the production cache.
    path = os.getenv("LOKA_V2_CACHE_PATH")
    ttl = setting("LOKA_V2_CACHE_HOURS", 168, 720)
    if not ttl or (injected and not path):
        return None
    return History(path or _DEFAULT, min(ttl, 24 if pricing else 720) * 3600)
