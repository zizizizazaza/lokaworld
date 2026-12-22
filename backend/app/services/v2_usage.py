"""Per-run V2 counters. Store provider usage, never requests or credentials."""
from threading import Lock
from .v2_baseline_cache import VERSION

# Report what the running process loaded, not the source currently mounted on disk.
RUNTIME = {"rules": "v2.7", "baseline_cache": VERSION, "min_hourly_sellers": 3}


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


def summary(world, trajectory, editorial):
    baseline = world.get("baseline_anchors") or {}
    stages = dict(world.get("usage") or {}, panel=trajectory.get("usage", {}), editorial=editorial)
    total = {key: sum(s.get(key, 0) for s in stages.values()) for key in Meter().counts}
    return dict(runtime=RUNTIME, stages=stages, chat=total, search_calls=(baseline.get("calls") or {}).get("search", 0),
                retrieval=baseline.get("status"), cache=baseline.get("cache", "off"),
                age_seconds=baseline.get("age_seconds"), search_errors=baseline.get("error_count", 0))
