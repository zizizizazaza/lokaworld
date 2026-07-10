"""
Media Diet pipeline (Phase 2) — give personas a time-varying information diet
so predictions become time-aware.

Three steps (plan-lokaworld.md §7 / AARU doc §3.4):
  1. fetch    — pull real news for the topic (default: web_search / Tavily,
                injectable so it's testable offline)
  2. distribute — each persona only "sees" news on channels in its media_diet
                (a real filter-bubble differential)
  3. update   — personas who saw ≥ min_items get a light LLM attitude update;
                the delta is written to persona.attitude[topic]. Cost-gated:
                personas who saw nothing are skipped.

Later surveys read persona.attitude, so the same population answers differently
before vs after an information shock.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, List, Optional

from pydantic import BaseModel, Field

try:
    from .population_models import SyntheticPersona
except ImportError:  # standalone (tests)
    from population_models import SyntheticPersona

# (persona, seen_items, topic) -> {"stance": float, "reason": str}
UpdateFn = Callable[[SyntheticPersona, List["NewsItem"], str], Dict[str, Any]]
_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


class NewsItem(BaseModel):
    news_id:  str
    title:    str
    content:  str = ""
    channel:  str = "news"          # tiktok / news / weibo / tv / ...
    stance:   float = 0.0           # -1..1 slant toward the topic
    date:     Optional[str] = None
    topics:   List[str] = Field(default_factory=list)


# ─────────────────────────────────────────────
# 1. fetch
# ─────────────────────────────────────────────

def fetch_news(topic: str, *, fetch_fn: Optional[Callable[[str], List[Dict]]] = None,
               max_items: int = 10) -> List[NewsItem]:
    """
    Fetch news for a topic. Default hits web_search (Tavily); injectable so
    tests pass canned items. Each raw dict → NewsItem (channel/stance optional).
    """
    if fetch_fn is None:
        def fetch_fn(q):  # noqa: E306
            try:
                from .web_search import search
            except ImportError:
                from web_search import search  # type: ignore
            res = search(q, max_results=max_items, stage="media_diet")
            return [{"news_id": r.get("url", f"n{i}"), "title": r.get("title", ""),
                     "content": r.get("content", ""), "channel": "news"}
                    for i, r in enumerate(res.get("results") or [])]
    out: List[NewsItem] = []
    for raw in (fetch_fn(topic) or [])[:max_items]:
        try:
            out.append(NewsItem.model_validate(raw))
        except Exception:
            continue
    return out


# ─────────────────────────────────────────────
# 2. distribute (channel-based filter bubble)
# ─────────────────────────────────────────────

def distribute(personas: List[SyntheticPersona],
               news: List[NewsItem]) -> Dict[str, List[str]]:
    """
    Return {persona_id: [news_id,...]} — a persona sees an item only if it
    consumes that item's channel (behavior.media_diet). Personas with no media
    diet see nothing (they're offline for this shock).
    """
    seen: Dict[str, List[str]] = {}
    for p in personas:
        channels = set(p.behavior.media_diet.keys())
        seen[p.persona_id] = [n.news_id for n in news if n.channel in channels]
    return seen


# ─────────────────────────────────────────────
# 3. attitude update
# ─────────────────────────────────────────────

_UPDATE_SYS = ("你要扮演给定的人。你今天看到了一些内容，请判断你对指定议题的态度。"
               "只输出 JSON，不要多余文字。")


def _default_update(persona: SyntheticPersona, items: List[NewsItem], topic: str) -> Dict[str, Any]:
    try:
        from .llm_adapter import complete
    except ImportError:
        from llm_adapter import complete  # type: ignore
    headlines = "；".join(i.title for i in items[:6])
    user = (f"你（{persona.narrative[:200] or persona.demographics.age_band}）今天看到："
            f"{headlines}\n就议题「{topic}」，输出 JSON："
            '{"stance": <-1到1>, "reason": "<不超过30字>"}')
    raw = complete(_UPDATE_SYS, user, temperature=0.3, max_tokens=200)
    m = _JSON_RE.search(raw or "")
    if not m:
        return {}
    try:
        obj = json.loads(m.group(0))
        return {"stance": float(obj.get("stance")), "reason": str(obj.get("reason", ""))} \
            if obj.get("stance") is not None else {}
    except (ValueError, TypeError):
        return {}


def update_attitudes(
    personas: List[SyntheticPersona],
    seen: Dict[str, List[str]],
    news_by_id: Dict[str, NewsItem],
    topic: str,
    *,
    update_fn: Optional[UpdateFn] = None,
    min_items: int = 1,
) -> int:
    """
    For each persona who saw ≥ min_items, update persona.attitude[topic]. Only
    those personas trigger an LLM call (cost control). Returns #updated.
    """
    fn = update_fn or _default_update
    updated = 0
    for p in personas:
        ids = seen.get(p.persona_id, [])
        if len(ids) < min_items:
            continue
        items = [news_by_id[i] for i in ids if i in news_by_id]
        try:
            delta = fn(p, items, topic)
        except Exception:
            delta = {}
        if delta:
            delta["seen"] = len(items)
            p.attitude[topic] = delta
            updated += 1
    return updated


def run_media_diet(
    personas: List[SyntheticPersona],
    topic: str,
    *,
    fetch_fn=None,
    update_fn: Optional[UpdateFn] = None,
    min_items: int = 1,
) -> Dict[str, Any]:
    """Convenience: fetch → distribute → update. Returns a summary."""
    news = fetch_news(topic, fetch_fn=fetch_fn)
    by_id = {n.news_id: n for n in news}
    seen = distribute(personas, news)
    n_updated = update_attitudes(personas, seen, by_id, topic,
                                 update_fn=update_fn, min_items=min_items)
    reached = sum(1 for ids in seen.values() if ids)
    return {"topic": topic, "news": len(news), "reached": reached, "updated": n_updated}
