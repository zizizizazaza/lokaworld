"""
Tavily web search wrapper — grounds LokaWorld's LLM calls in real-world
data so report citations stop being "ResearchFirm #1" placeholders.

Why Tavily over the alternatives:
  - Tavily aggregates Google + Bing + DuckDuckGo and is purpose-built
    for LLM agents — results come pre-cleaned with `content`, `score`,
    and an optional `answer` summary, so no scraping step is needed.
  - Exa.ai's neural search shines for academic similarity but adds no
    value over keyword search for the business-analysis topics
    LokaWorld typically produces reports on.
  - ScrapeCreators is a social-media scraper, not a web search engine
    — useful later for "real Twitter vs simulated Twitter" comparison,
    but not for the factual citations we need now.

Usage points (in this codebase):
  - stakeholder_expander.py — one seed search before the LLM expand,
    so the LLM picks real organization names from a curated context
    instead of inventing "ResearchFirm #1"
  - report_agent.py — ReportAgent has a `web_search` tool the
    section-writing loop can call when it wants a real citation
  - chat (future) — same tool available so the user-facing chat can
    answer "what's the current US tariff on Chinese EVs" type
    questions that the closed simulation can't address

Fail mode:
  - When TAVILY_API_KEY is missing, search() returns an empty list and
    logs a one-line warning. Callers should treat empty as "no real
    data available, fall back to LLM knowledge". Never raises — search
    is enrichment, not core path.
"""
from __future__ import annotations

import os
import threading
from typing import Any, Dict, List, Optional

import requests

from ..utils.logger import get_logger

logger = get_logger("mirofish.web_search")

TAVILY_ENDPOINT = "https://api.tavily.com/search"


# Thread-local query history. Each workflow run executes on its own
# worker thread, so this naturally segregates per-run state without
# needing a run_id parameter threaded through every search() call.
# The worker grabs the accumulated list at end-of-run and dumps it
# as a single summary, then resets — keeping the in-flight log clean.
_thread_local = threading.local()


def _ensure_history():
    if not hasattr(_thread_local, "history"):
        _thread_local.history = []
    return _thread_local.history


def reset_session() -> None:
    """Called by _run_worker at start of run to clear any leftover
    history from a previous run that reused this thread."""
    _thread_local.history = []


def dump_session(run_id: str = "") -> Optional[str]:
    """Render the accumulated query history of the current thread as a
    single multi-line string ready to log. Returns None when no searches
    happened — callers can skip the log line entirely in that case.

    Also clears the buffer so subsequent runs on the same thread start
    fresh.
    """
    hist = getattr(_thread_local, "history", []) or []
    if not hist:
        return None
    lines: List[str] = []
    tag = f" {run_id}" if run_id else ""
    lines.append(
        f"[web_search summary]{tag}: {len(hist)} Tavily call(s) during this run"
    )
    for i, entry in enumerate(hist, start=1):
        q = entry.get("query", "")
        stage = entry.get("stage", "?")
        n = entry.get("n_results", 0)
        elapsed = entry.get("elapsed", 0.0)
        lines.append(
            f"  [{i}] stage={stage}  q={q!r}  → {n} results in {elapsed:.2f}s"
        )
        for j, r in enumerate(entry.get("top_results", []) or [], start=1):
            lines.append(
                f"      [{j}] {r.get('title','')[:80]} → {r.get('url','')}"
            )
    _thread_local.history = []
    return "\n".join(lines)


def _record(query: str, stage: str, payload: Dict[str, Any],
            elapsed: float) -> None:
    """Append one search outcome to the thread-local history. Keeps
    only the top 3 results to avoid runaway memory if some run does
    100+ searches."""
    hist = _ensure_history()
    top = []
    for r in (payload.get("results") or [])[:3]:
        top.append({
            "title": r.get("title", ""),
            "url": r.get("url", ""),
        })
    hist.append({
        "query": query,
        "stage": stage,
        "n_results": len(payload.get("results") or []),
        "elapsed": elapsed,
        "top_results": top,
    })


def _api_key() -> Optional[str]:
    key = os.environ.get("TAVILY_API_KEY", "").strip()
    return key or None


def is_configured() -> bool:
    """True if web search will actually hit Tavily. False = silent
    no-op mode (returns empty results). Callers can use this to skip
    enrichment paths up front without making a wasted call."""
    return _api_key() is not None


def search(query: str,
           *,
           max_results: int = 5,
           search_depth: str = "basic",
           include_answer: bool = True,
           include_domains: Optional[List[str]] = None,
           exclude_domains: Optional[List[str]] = None,
           timeout: float = 15.0,
           stage: str = "report") -> Dict[str, Any]:
    """Hit Tavily's /search endpoint and return a normalised result.

    Benchmark no-leak mode: when LOKA_BENCHMARK_NO_LEAK is set, EVERY live
    search returns empty so a historical backtest cannot pull
    post-analysis-date information into the run.

    Args:
      query:           Free-text search query, the same shape you'd type
                       into Google.
      max_results:     Up to 5 for basic, up to 10 for advanced.
      search_depth:    "basic" (1 credit, ~1.5s) for routine lookups,
                       "advanced" (2 credits, ~3s) when the LLM has
                       asked for deeper coverage of a niche topic.
      include_answer:  Ask Tavily to also synthesise a short answer
                       across the top results. Cheap (no extra credit)
                       and great for grounding the LLM.
      include_domains: Whitelist of domains to restrict to (e.g.
                       ["worldbank.org", "imf.org"] for macro queries).
      exclude_domains: Domains to filter out.
      timeout:         HTTP timeout. Defaults to 15s — Tavily usually
                       responds in 1-3s but we leave headroom for
                       cold-start on the user's first query of the day.

    Returns:
      {
        "query":   str (echoed back),
        "answer":  str | None (Tavily's synthesised summary),
        "results": [
          {
            "title": str,
            "url":   str,
            "content": str (LLM-friendly snippet, already cleaned),
            "score": float (0..1 relevance),
            "published_date": str | None,
          },
          ...
        ],
        "error":   str | None (only set on failure — empty results
                   come back with results=[] and no error)
      }
    """
    if (os.environ.get("LOKA_BENCHMARK_NO_LEAK") or "").lower() in ("1", "true", "yes"):
        logger.info("no-leak mode: web search blocked for %r", query[:60])
        return {"query": query, "results": [], "answer": ""}
    import time
    t0 = time.time()
    key = _api_key()
    if not key:
        logger.info("web_search skipped: TAVILY_API_KEY not set")
        return {"query": query, "answer": None, "results": [], "error": None}

    payload: Dict[str, Any] = {
        "api_key": key,
        "query": query,
        "search_depth": search_depth,
        "max_results": max_results,
        "include_answer": include_answer,
        "include_raw_content": False,
        "include_images": False,
    }
    if include_domains:
        payload["include_domains"] = include_domains
    if exclude_domains:
        payload["exclude_domains"] = exclude_domains

    try:
        r = requests.post(TAVILY_ENDPOINT, json=payload, timeout=timeout)
    except Exception as e:
        logger.warning(f"tavily request failed: {e}")
        err = {"query": query, "answer": None, "results": [], "error": str(e)}
        _record(query, stage, err, time.time() - t0)
        return err

    if r.status_code >= 400:
        logger.warning(
            f"tavily rejected query={query!r}: {r.status_code} {r.text[:300]}"
        )
        err = {
            "query": query, "answer": None, "results": [],
            "error": f"{r.status_code} {r.text[:200]}",
        }
        _record(query, stage, err, time.time() - t0)
        return err

    try:
        body = r.json()
    except Exception as e:
        logger.warning(f"tavily returned non-JSON: {e}")
        err = {"query": query, "answer": None, "results": [], "error": "parse"}
        _record(query, stage, err, time.time() - t0)
        return err

    results: List[Dict[str, Any]] = []
    for item in (body.get("results") or [])[:max_results]:
        if not isinstance(item, dict):
            continue
        results.append({
            "title": (item.get("title") or "").strip(),
            "url": (item.get("url") or "").strip(),
            "content": (item.get("content") or "").strip(),
            "score": float(item.get("score") or 0.0),
            "published_date": item.get("published_date"),
        })
    out = {
        "query": query,
        "answer": (body.get("answer") or "").strip() or None,
        "results": results,
        "error": None,
    }
    _record(query, stage, out, time.time() - t0)
    return out


def format_results_for_llm(payload: Dict[str, Any], *,
                           header: str = "Search results") -> str:
    """Render a search() return value into compact markdown the LLM
    can quote from directly. Output is plain text optimised for
    inclusion in a system / context prompt — no tables, no JSON, no
    HTML, since some downstream pipelines don't pass markdown through.

    The result line inlines the FULL url — not just the host — because the
    report LLM copies whatever citation shape it sees here into its prose. If
    we only show "(worldbank.org)" the model writes "(worldbank.org)"; if we
    show the full deep link it writes the deep link, which is what makes the
    frontend citation pills actually clickable to the source article.

    Example output:
        Search results for "ASEAN HSR economic impact":

        Summary: The Bangkok-Kuala Lumpur-Singapore corridor is
        projected to add 1.8-2.4% to regional GDP by 2030...

        [1] World Bank — 2024-08
            (cite as: World Bank 2024, https://worldbank.org/reports/asean-hsr-2024)
            Bangkok-KL Rail Corridor: Macroeconomic Impact Assessment.
            The corridor is estimated to lift cross-border trade by
            12-18% within 5 years of operation...

        [2] ASEAN Secretariat — 2024-05
            (cite as: ASEAN Secretariat, https://asean.org/statements/connectivity-2024)
            Joint Statement on Infrastructure Connectivity. Member
            states reaffirmed commitment to the 2030 rail integration
            target with revised cost estimates of $74B-$92B...
    """
    if not payload or (not payload.get("results") and not payload.get("answer")):
        return f"{header} for {payload.get('query', '')!r}: (no results)"

    lines = [f"{header} for \"{payload.get('query', '')}\":"]
    if payload.get("answer"):
        lines.append("")
        lines.append(f"Summary: {payload['answer']}")
    for i, r in enumerate(payload.get("results", []) or [], start=1):
        lines.append("")
        title = r.get("title", "(untitled)")
        date = r.get("published_date") or ""
        suffix = f" — {date}" if date else ""
        lines.append(f"[{i}] {title}{suffix}")
        # Give the LLM a ready-made citation string with the FULL url so it
        # copies the deep link verbatim into its prose / blockquotes.
        url = r.get("url") or ""
        if url:
            # Short publisher label from the host, e.g. "worldbank.org".
            host = url.split("/")[2] if "//" in url else ""
            label_bits = [title.split(" - ")[0].split(":")[0].strip()[:60]]
            if date:
                label_bits.append(date[:4])  # year only
            cite_label = ", ".join([b for b in label_bits if b]) or host
            lines.append(f"    (cite as: {cite_label}, {url})")
        snippet = (r.get("content") or "").replace("\n", " ").strip()
        if len(snippet) > 600:
            snippet = snippet[:600] + "…"
        if snippet:
            lines.append(f"    {snippet}")
    return "\n".join(lines)
