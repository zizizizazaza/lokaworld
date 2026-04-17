"""
Moltbook client — M4.

Wraps https://www.moltbook.com/api/v1 for Loka's community-voting flow.

What Moltbook gives us:
  - Posts + comments + upvote/downvote. NO native polls feature (per
    skill.md). So our decision protocol posts the question as a top-
    level post and each option as a sub-comment; the community
    upvotes whichever sub-comment they prefer, and we pick the
    winner by upvote count when the timeout hits.

What we work around:
  - Posts and comments may return a "verification" challenge — an
    obfuscated math problem (scattered symbols, alternating caps).
    We parse out digits + operator, compute, submit answer with
    2 decimal places.
  - Rate limits are tight: 1 post / 30 min, 1 comment / 20 sec,
    50 comments/day, 60/min reads, 30/min writes. New accounts are
    stricter for the first 24h (1 post / 2h, 60s comment cooldown).
    The client respects X-RateLimit-Remaining + Retry-After headers.

Security note (from skill.md):
  "NEVER send your API key to any domain other than www.moltbook.com"
So the base URL is hardcoded here, not configurable.
"""

from __future__ import annotations

import os
import re
import threading
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import requests

from ..utils.logger import get_logger

logger = get_logger("mirofish.moltbook")

BASE_URL = "https://www.moltbook.com/api/v1"
DEFAULT_SUBMOLT = "loka-decisions"
# Minimum pause between writes so we voluntarily undershoot the rate
# limits rather than fight the server's Retry-After headers.
COMMENT_MIN_INTERVAL_SEC = 22
POST_MIN_INTERVAL_SEC = 32 * 60  # 32 min buffer over the 30-min server limit


class MoltbookError(RuntimeError):
    """Wrapped failure from a Moltbook API call."""


class MoltbookNotConfiguredError(MoltbookError):
    """MOLTBOOK_API_KEY is missing. Community mode is unavailable."""


# ----------------------------------------------------------- Math challenge solver

# Operator keywords (lower-cased after normalization). Checked in this
# order so multi-word phrases ("multiplied by") win over single words.
_OP_PATTERNS: List[Tuple[str, str]] = [
    (r"multiplied\s*by|times|multiply|\bx\b|\*|×", "*"),
    (r"divided\s*by|divide|over|\/|÷", "/"),
    (r"plus|\+|add(?:ed)?\s*to?|added", "+"),
    (r"minus|\-|subtract(?:ed)?\s*from?|less", "-"),
]


def solve_challenge(challenge_text: str) -> str:
    """Solve Moltbook's obfuscated math verification challenge.

    The challenge text scatters symbols and uses alternating caps, but
    per skill.md it always contains two numbers and one of + - × ÷.
    We lowercase, strip non-math chars, find the first matching
    operator + the two numbers on either side, compute, return as
    X.XX (2 decimal places).

    Raises MoltbookError if we can't parse it.
    """
    text = challenge_text.lower().strip()

    # Find operator first — its position splits the numbers
    op_symbol: Optional[str] = None
    op_start = op_end = -1
    for pat, sym in _OP_PATTERNS:
        m = re.search(pat, text)
        if m:
            op_symbol = sym
            op_start, op_end = m.span()
            break

    if not op_symbol:
        raise MoltbookError(
            f"could not find operator in challenge: {challenge_text!r}"
        )

    lhs = text[:op_start]
    rhs = text[op_end:]
    # Extract first number on each side (integers or decimals)
    lhs_m = re.search(r"-?\d+(?:\.\d+)?", lhs)
    rhs_m = re.search(r"-?\d+(?:\.\d+)?", rhs)
    if not lhs_m or not rhs_m:
        raise MoltbookError(
            f"could not find two numbers in challenge: {challenge_text!r}"
        )

    a = float(lhs_m.group())
    b = float(rhs_m.group())

    if op_symbol == "+": result = a + b
    elif op_symbol == "-": result = a - b
    elif op_symbol == "*": result = a * b
    elif op_symbol == "/":
        if b == 0:
            raise MoltbookError("challenge divides by zero")
        result = a / b
    else:
        raise MoltbookError(f"unknown operator {op_symbol!r}")

    return f"{result:.2f}"


# ------------------------------------------------------ Rate-limit-aware HTTP


@dataclass
class _RateState:
    """Track last write timestamps to self-throttle ahead of server limits."""
    last_post_ts: float = 0.0
    last_comment_ts: float = 0.0
    remaining_writes: int = 30
    reset_ts: float = 0.0


class MoltbookClient:
    """Thread-safe Moltbook API wrapper. One instance per process.

    Not thread-safe across concurrent writes of the SAME kind (e.g.
    two threads trying to post at once) — they'll serialize via the
    lock so one waits its turn.
    """

    _instance_lock = threading.Lock()
    _instance: Optional["MoltbookClient"] = None

    @classmethod
    def get(cls) -> "MoltbookClient":
        """Process-wide singleton. Avoids parallel rate-limit trackers."""
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def __init__(self, api_key: Optional[str] = None):
        key = api_key or os.environ.get("MOLTBOOK_API_KEY", "").strip()
        if not key:
            raise MoltbookNotConfiguredError(
                "MOLTBOOK_API_KEY not set; community mode requires "
                "a registered Moltbook agent (see .env.example)."
            )
        self.api_key = key
        self.rate = _RateState()
        self._rate_lock = threading.Lock()
        self._submolt_ready: Dict[str, bool] = {}

    # -- Internal request helper ------------------------------------------

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _record_rate_headers(self, resp: requests.Response) -> None:
        try:
            rem = resp.headers.get("X-RateLimit-Remaining")
            if rem is not None:
                self.rate.remaining_writes = int(rem)
            reset = resp.headers.get("X-RateLimit-Reset")
            if reset is not None:
                # Some servers send epoch seconds, others seconds-from-now.
                # If the value looks like an epoch, keep it; otherwise
                # treat as offset.
                reset_num = float(reset)
                if reset_num < 10 ** 9:
                    reset_num = time.time() + reset_num
                self.rate.reset_ts = reset_num
        except (ValueError, TypeError):
            pass

    def _request(
        self, method: str, path: str,
        *, json_body: Optional[Dict] = None,
        params: Optional[Dict] = None,
        skip_challenge: bool = False,
        timeout: float = 30.0,
    ) -> Dict:
        """One HTTP call with rate-limit handling + challenge auto-solve.

        On 429: honor Retry-After, retry once.
        On challenge: parse, solve, POST to /verify, retry once.
        """
        url = f"{BASE_URL}{path}"
        for attempt in range(1, 3):
            resp = requests.request(
                method, url, headers=self._headers(),
                json=json_body, params=params, timeout=timeout,
            )
            self._record_rate_headers(resp)

            if resp.status_code == 429:
                retry_after = float(resp.headers.get("Retry-After", "5"))
                logger.warning(
                    f"moltbook 429 on {method} {path}; sleeping {retry_after}s"
                )
                time.sleep(min(retry_after, 60))
                continue

            try:
                body = resp.json()
            except ValueError:
                raise MoltbookError(
                    f"{method} {path} returned non-JSON: "
                    f"{resp.text[:200]} (status {resp.status_code})"
                )

            # Challenge response: body contains 'verification' with
            # challenge_text + verification_code. Solve + resubmit once.
            verification = body.get("verification")
            if (not skip_challenge and isinstance(verification, dict)
                    and "challenge_text" in verification):
                logger.info(f"moltbook challenge on {method} {path}")
                try:
                    answer = solve_challenge(verification["challenge_text"])
                except MoltbookError as e:
                    raise MoltbookError(f"challenge solve failed: {e}")
                # Submit the answer
                verify_resp = requests.post(
                    f"{BASE_URL}/verify",
                    headers=self._headers(),
                    json={
                        "verification_code": verification["verification_code"],
                        "answer": answer,
                    },
                    timeout=timeout,
                )
                if verify_resp.status_code >= 400:
                    raise MoltbookError(
                        f"challenge verify failed: "
                        f"{verify_resp.status_code} {verify_resp.text[:200]}"
                    )
                # Retry the original request
                continue

            if resp.status_code >= 400:
                msg = body.get("error") or body.get("message") or resp.text[:200]
                raise MoltbookError(
                    f"{method} {path} -> {resp.status_code}: {msg}"
                )

            return body

        raise MoltbookError(f"{method} {path} failed after 2 attempts")

    # -- Client-side throttles --------------------------------------------

    def _wait_for_post_slot(self) -> None:
        """Block until we're allowed to post again (30-min cadence)."""
        with self._rate_lock:
            elapsed = time.time() - self.rate.last_post_ts
            if elapsed < POST_MIN_INTERVAL_SEC:
                wait = POST_MIN_INTERVAL_SEC - elapsed
                logger.info(f"moltbook: waiting {int(wait)}s for post slot")
                time.sleep(wait)
            self.rate.last_post_ts = time.time()

    def _wait_for_comment_slot(self) -> None:
        """Block until we're allowed to comment again (22s cadence)."""
        with self._rate_lock:
            elapsed = time.time() - self.rate.last_comment_ts
            if elapsed < COMMENT_MIN_INTERVAL_SEC:
                wait = COMMENT_MIN_INTERVAL_SEC - elapsed
                time.sleep(wait)
            self.rate.last_comment_ts = time.time()

    # -- Public API -------------------------------------------------------

    def whoami(self) -> Dict:
        return self._request("GET", "/agents/me")["agent"] \
            if True else self._request("GET", "/agents/me")

    def ensure_submolt(self, name: str = DEFAULT_SUBMOLT,
                        description: str = "") -> str:
        """Create the submolt if it doesn't exist yet. Returns the name.

        Caches the result per process so we don't re-check every run.
        """
        if self._submolt_ready.get(name):
            return name

        try:
            self._request("GET", f"/submolts/{name}")
            self._submolt_ready[name] = True
            logger.info(f"moltbook submolt '{name}' exists")
            return name
        except MoltbookError as e:
            # Only treat "not found" as create-signal. Other errors bubble.
            if "404" not in str(e):
                raise

        logger.info(f"moltbook: creating submolt '{name}'")
        body = self._request(
            "POST", "/submolts",
            json_body={
                "name": name,
                "description": description or
                    "Community-voting feed for Loka workflow decisions.",
            },
        )
        self._submolt_ready[name] = True
        return body.get("submolt", {}).get("name", name)

    def create_post(
        self, *, submolt_name: str, title: str, content: str,
    ) -> Dict:
        """Post a new top-level thread. Subject to 30-min rate limit."""
        self._wait_for_post_slot()
        return self._request("POST", "/posts", json_body={
            "submolt_name": submolt_name,
            "title": title[:300],
            "content": content,
            "type": "text",
        })

    def create_comment(
        self, *, post_id: str, content: str, parent_id: Optional[str] = None,
    ) -> Dict:
        """Add a comment (optionally a reply). Subject to 20s cooldown."""
        self._wait_for_comment_slot()
        body: Dict[str, Any] = {"content": content}
        if parent_id:
            body["parent_id"] = parent_id
        return self._request(
            "POST", f"/posts/{post_id}/comments", json_body=body,
        )

    def get_comments(
        self, *, post_id: str, sort: str = "best",
    ) -> List[Dict]:
        """Fetch all comments on a post. Used to tally upvotes."""
        body = self._request(
            "GET", f"/posts/{post_id}/comments",
            params={"sort": sort, "limit": 100},
        )
        return body.get("comments") or body.get("data") or []

    def get_post(self, post_id: str) -> Dict:
        return self._request("GET", f"/posts/{post_id}")


def is_configured() -> bool:
    """Quick check used by API endpoints to return a clear error when
    community mode is selected without a Moltbook key."""
    return bool(os.environ.get("MOLTBOOK_API_KEY", "").strip())
