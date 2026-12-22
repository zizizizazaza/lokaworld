"""Per-run V2 counters. Store provider usage, never requests or credentials."""
import os
import json
import math
from threading import Lock
from .v2_baseline_cache import VERSION

# Report what the running process loaded, not the source currently mounted on disk.
RUNTIME = {"rules": "v2.8.7", "baseline_cache": VERSION, "min_hourly_sellers": 3}


class Meter:
    def __init__(self):
        self.lock = Lock()
        self.counts = dict(requests=0, failures=0, unmetered=0, prompt_tokens=0,
                           cached_prompt_tokens=0, completion_tokens=0)
        self.models = {}

    def record(self, model, response):
        with self.lock:
            self.models[model] = self.models.get(model, 0) + 1
            self.counts["requests"] += 1
            if response is None:
                self.counts["failures"] += 1
                return
            usage = getattr(response, "usage", None)
            if not usage:
                self.counts["unmetered"] += 1
                return
            self.counts["prompt_tokens"] += usage.prompt_tokens or 0
            self.counts["completion_tokens"] += usage.completion_tokens or 0
            self.counts["cached_prompt_tokens"] += getattr(usage, "prompt_cache_hit_tokens", 0) or 0

    def snapshot(self):
        with self.lock:
            return dict(self.counts, models=dict(self.models))


def estimate_cost(stages, searches, prices):
    """Use a versioned local price schedule only. Never claim zero for unknown usage."""
    try:
        amount = 0.0
        if not prices.get("version") or not prices.get("currency"):
            return None

        def rate(item):
            if type(item) not in (int, float) or not math.isfinite(item) or item < 0:
                raise ValueError("Invalid rate")
            return item

        if searches:
            amount += searches * rate(prices["per_search"])
        for stage in stages.values():
            if not stage.get("requests"):
                continue
            models = stage.get("models") or {}
            if len(models) != 1 or stage["failures"] or stage["unmetered"]:
                return None
            model = next(iter(models))
            if models[model] != stage["requests"]:
                return None
            rates = prices["per_million"][model]
            hits = stage["cached_prompt_tokens"]
            misses = stage["prompt_tokens"] - hits
            if min(misses, hits, stage["completion_tokens"]) < 0:
                return None
            amount += (misses * rate(rates["input"]) + hits * rate(rates["cached_input"]) +
                       stage["completion_tokens"] * rate(rates["output"])) / 1_000_000
        if math.isfinite(amount):
            return dict(currency=prices["currency"], price_version=prices["version"], amount=round(amount, 8))
    except (KeyError, ValueError, ArithmeticError, TypeError, AttributeError):
        pass
    return None


def summary(world, trajectory, editorial):
    baseline = world.get("baseline_anchors") or {}
    stages = dict(world.get("usage") or {}, panel=trajectory.get("usage", {}), editorial=editorial)
    total = {key: sum(s.get(key, 0) for s in stages.values()) for key in Meter().counts}
    searches = (baseline.get("calls") or {}).get("search", 0)
    try:
        prices = json.loads(os.getenv("LOKA_V2_PRICING") or "{}")
    except ValueError:
        prices = {}
    return dict(runtime=RUNTIME, stages=stages, chat=total, estimated_cost=estimate_cost(stages, searches, prices),
                panel_actions=trajectory.get("total_actions"), fallback_actions=trajectory.get("fallback_actions"),
                search_calls=searches,
                retrieval=baseline.get("status"), cache=baseline.get("cache", "off"),
                public=baseline.get("public", {}), freshness=baseline.get("freshness", {}),
                commerce={k:v for k,v in (world.get("commerce") or {}).items() if k in ("calls", "errors", "cache")},
                age_seconds=baseline.get("age_seconds"), search_errors=baseline.get("error_count", 0))
