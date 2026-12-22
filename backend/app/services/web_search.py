"""Shared DeepSeek web search for the backend and standalone report tools.

Logs and thread-local history omit queries, results, credentials and
upstream error messages.
"""
from __future__ import annotations

import html
import math
import os
import re
import threading
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlsplit

import requests

if __package__:
    from ..utils.logger import get_logger
else:  # CLI scripts import this module without loading Flask or the LLM SDK.
    from logging import getLogger as get_logger

logger = get_logger("mirofish.web_search")
DEEPSEEK_SEARCH_ENDPOINT = "https://api.deepseek.com/v1/tools/search"
_thread_local = threading.local()
_retry_after = 0.0
_COOLDOWN = 600.0
_STAGES = {"report", "report-section", "stakeholder", "fact-sheet", "panel-facts",
           "personal", "citation", "v2", "baseline", "v2-baseline"}


def reset_session() -> None:
    """Clear metrics when a worker thread is reused."""
    _thread_local.history = []


def dump_session(run_id: str = "") -> Optional[str]:
    """Drain this thread's metadata once, even after failures."""
    history = getattr(_thread_local, "history", [])
    if not history:
        return None
    reset_session()
    tag = f" {run_id}" if re.fullmatch(r"[\w:-]{1,96}", run_id or "") else ""
    lines = [f"[web_search summary]{tag}: {len(history)} search call(s) during this run"]
    for i, (stage, count, status, elapsed) in enumerate(history, 1):
        lines.append(f"  [{i}] stage={stage}  status={status}  → {count} results in {elapsed:.2f}s")
    return "\n".join(lines)


def _deepseek_key() -> Optional[str]:
    key = os.environ.get("DEEPSEEK_SEARCH_API_KEY", "").strip()
    if key:
        return key
    base = os.environ.get("LLM_BASE_URL", "").strip().lower()
    if re.fullmatch(r"https://api\.deepseek\.com(?::443)?(?:/v1)?/?", base):
        return os.environ.get("LLM_API_KEY", "").strip() or None
    return None


def _blocked() -> bool:
    return os.environ.get("LOKA_BENCHMARK_NO_LEAK", "").strip().lower() in {"1", "true", "yes", "on"}


def is_configured() -> bool:
    return not _blocked() and bool(_deepseek_key())


_TAG = re.compile(r"</?[a-zA-Z][^<>]{0,400}>")
_INLINE = re.compile(r"</?(?:em|strong|b|i|mark|span|a)(?:\s[^<>]{0,400})?>", re.I)
_WS = re.compile(r"\s+")


def strip_markup(text: str) -> str:
    return _WS.sub(" ", _TAG.sub(" ", html.unescape(text or ""))).strip()


def tidy_result(r: Dict[str, Any]) -> Dict[str, Any]:
    """Clean markup while preserving numbers and words split by highlighting."""
    raw_title = r.get("title") or ""
    title = strip_markup(raw_title)
    if "<table" in raw_title.lower() or not re.search(r"[A-Za-z一-鿿]{2}", title):
        url = r.get("url") or ""
        title = strip_markup(r.get("site_name") or "") or (url.split("/")[2] if "//" in url else url)
    r["title"] = title[:200]
    r["content"] = strip_markup(_INLINE.sub("", r.get("content") or ""))
    return r


def _result(item: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(item, dict):
        return None

    def text(name):
        value = item.get(name)
        return value.strip() if isinstance(value, str) else ""

    url = text("url")
    try:
        parts = urlsplit(url)
        if parts.scheme not in {"https", "http"} or not parts.hostname or parts.username or parts.password:
            return None
    except ValueError:
        return None
    try:
        score = float(item.get("rerank_score") or 0.0) / 3.0
    except (TypeError, ValueError, OverflowError):
        score = 0.0
    # Keep one continuous passage. Never splice the snippet and summary.
    return tidy_result({
        "title": text("title"), "url": url,
        "content": text("content") or text("summary") or text("snippet"),
        "score": max(0.0, min(1.0, score)) if math.isfinite(score) else 0.0,
        "published_date": text("date") or None,
        "site_name": text("site_name") or None, "authority": item.get("authority"),
    })


def search(query: str,
           *,
           max_results: int = 5,
           search_depth: str = "basic",
           include_answer: bool = True,
           include_domains: Optional[List[str]] = None,
           exclude_domains: Optional[List[str]] = None,
           timeout: float = 15.0,
           stage: str = "report") -> Dict[str, Any]:
    """Run one DeepSeek tool query, without redirect or provider fallback.

    search_depth and include_answer remain accepted for older callers.
    This endpoint supplies results only, without a synthesized answer.
    """
    global _retry_after
    start = time.monotonic()

    def finish(error=None, results=None):
        results = results or []
        if not hasattr(_thread_local, "history"):
            reset_session()
        _thread_local.history.append((stage if stage in _STAGES else "other", len(results),
                                      error or "ok", time.monotonic() - start))
        if error:
            # Only constant error names and numeric status codes reach this point.
            log = logger.info if error in {"no_leak", "not_configured", "cooldown"} else logger.warning
            log("DeepSeek search: %s", error)
        return {"query": query, "provider": "deepseek", "answer": "" if error == "no_leak" else None,
                "results": results, "error": f"deepseek: {error}" if error else None}

    if _blocked():
        return finish("no_leak")
    key = _deepseek_key()
    if not key:
        return finish("not_configured")
    if start < _retry_after:
        return finish("cooldown")
    if not isinstance(query, str) or not query.strip():
        return finish("empty_query")

    # Reserve room for domain filters inside the 128-character limit.
    suffix = ""
    if include_domains:
        suffix += " " + " OR ".join(f"site:{domain}" for domain in include_domains)
    if exclude_domains:
        suffix += " " + " ".join(f"-site:{domain}" for domain in exclude_domains)
    if len(suffix) >= 128:
        return finish("filters_too_long")
    try:
        count = max(1, min(50, int(max_results)))
    except (ValueError, TypeError, OverflowError):
        return finish("invalid_count")
    payload = {"query": query.strip()[:128 - len(suffix)].rstrip() + suffix, "count": count}
    try:
        response = requests.post(DEEPSEEK_SEARCH_ENDPOINT, json=payload, timeout=timeout,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                                 allow_redirects=False)
    except requests.Timeout:
        return finish("timeout")
    except Exception:
        return finish("request_failed")

    code = response.status_code
    if not 200 <= code < 300:
        if code in {401, 402, 403, 429}:
            _retry_after = time.monotonic() + _COOLDOWN
        return finish(f"http_{code}")
    try:
        body = response.json()
    except Exception:
        return finish("invalid_json")
    if not isinstance(body, dict) or body.get("error") or not isinstance(body.get("results"), list):
        return finish("invalid_response")

    results = []
    for item in body["results"]:
        normalized = _result(item)
        if normalized is not None:
            results.append(normalized)
            if len(results) == count:
                break
    if not results and body["results"]:
        return finish("invalid_results")
    return finish(results=results)


def format_results_for_llm(payload: Dict[str, Any], *,
                           header: str = "Search results") -> str:
    """Format contiguous excerpts with their full URLs for source matching."""
    if not payload or (not payload.get("results") and not payload.get("answer")):
        return f"{header}: (no results)"

    lines = [f"{header}:"]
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
        if snippet:
            # Preserve the whole search summary, bounding exceptionally large
            # documents to a verbatim prefix without inserting ellipses.
            lines.append(f"    {snippet[:2048]}")
    return "\n".join(lines)
