"""
Community decision resolver (M4).

Given a DiscussionResult (from multi_agent_discussion.run_discussion),
post it to Moltbook as a voting thread and poll upvote counts until
either someone clearly wins or the timeout fires.

Protocol:
  1. Create main post in the `loka-decisions` submolt. Title describes
     the question, body links each option to a sub-comment id below.
  2. For each option, create a sub-comment with:
        "[A] <option name>
         Rationale: <rationale>
         Agent votes: N"
     Record the returned comment_id. This keeps one post (against the
     30-min post limit) regardless of option count.
  3. Poll /posts/<id>/comments every 30 seconds until timeout_sec
     elapses. Each tick, rebuild upvote counts per option.
  4. Resolve: the option whose sub-comment has the highest upvote
     count wins. If all are tied at 0 (or below the agent-majority's
     vote count), fall back to agent majority.

Returns a CommunityVotePayload suitable for merging into the run's
DiscussionResult before the frontend sees it.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Dict, List, Optional

from ..utils.logger import get_logger
from .moltbook_client import (
    DEFAULT_SUBMOLT,
    MoltbookClient,
    MoltbookError,
    MoltbookNotConfiguredError,
)
from .multi_agent_discussion import DiscussionResult

logger = get_logger("mirofish.moltbook_resolver")

POLL_INTERVAL_SEC = 30

# Progress callback: (int pct 0..100, str message)
StatusEmit = Callable[[int, str], None]


@dataclass
class CommunityVote:
    """What the Moltbook community did with one option."""
    option_id: str
    comment_id: str
    upvotes: int = 0
    downvotes: int = 0

    def net(self) -> int:
        return self.upvotes - self.downvotes


@dataclass
class CommunityResult:
    """Everything the frontend needs to show about a community vote."""
    post_id: str
    post_url: str
    votes: List[CommunityVote]
    winner_option_id: str
    source: str                        # "community" | "timeout-fallback"
    timeout_sec: int
    elapsed_sec: int
    message: str = ""                  # human-readable summary
    error: Optional[str] = None        # set when we had to fall back

    def to_dict(self) -> Dict[str, Any]:
        return {
            **asdict(self),
            "votes": [asdict(v) for v in self.votes],
        }


# ----------------------------------------------------------------- Post building


def _build_main_post(discussion: DiscussionResult, run_id: str) -> Dict[str, str]:
    """Title + body for the top-level thread."""
    title = f"Loka decision · {discussion.question[:200]} [run {run_id[:8]}]"
    body_lines = [
        discussion.question,
        "",
        f"_Run `{run_id}` · node `{discussion.node_id}`_",
        "",
        "**Options (upvote the sub-comment you support):**",
    ]
    for opt in discussion.options:
        body_lines.append(
            f"- **{opt.id}** · {opt.name} — {opt.rationale}"
        )
    body_lines.append("")
    body_lines.append(
        f"Agent panel majority: **{discussion.agent_majority_choice}** "
        f"({discussion.vote_counts.get(discussion.agent_majority_choice, 0)} "
        f"of {len(discussion.agent_votes)} votes)."
    )
    return {"title": title, "content": "\n".join(body_lines)}


def _build_option_comment(opt, vote_count: int) -> str:
    """One sub-comment per option. Upvoting THIS comment = voting for opt."""
    return (
        f"[{opt.id}] {opt.name}\n\n"
        f"Rationale: {opt.rationale}\n\n"
        f"Agent votes for this option: {vote_count}\n\n"
        f"↑ upvote this comment to support this option."
    )


# ------------------------------------------------------------------- Main entry


def resolve_community_decision(
    discussion: DiscussionResult,
    *,
    run_id: str,
    timeout_sec: int,
    submolt: str = DEFAULT_SUBMOLT,
    emit: Optional[StatusEmit] = None,
) -> CommunityResult:
    """Post to Moltbook, wait for votes, pick winner.

    NEVER raises on community-side failures — those become a CommunityResult
    with source="timeout-fallback" and error set. Only raises if the
    client isn't configured at all (which means we shouldn't have been
    called).
    """
    def say(pct: int, msg: str) -> None:
        logger.info(f"community[{run_id[:8]}:{discussion.node_id}] {msg}")
        if emit:
            emit(pct, msg)

    client = MoltbookClient.get()  # raises MoltbookNotConfiguredError if no key
    try:
        client.ensure_submolt(submolt)
    except MoltbookError as e:
        return _fallback(discussion, timeout_sec, 0,
                         f"submolt bootstrap failed: {e}")

    # 1. Main post
    say(5, "Posting decision thread to Moltbook…")
    start_ts = time.time()
    try:
        post_body = _build_main_post(discussion, run_id)
        post_resp = client.create_post(
            submolt_name=submolt,
            title=post_body["title"],
            content=post_body["content"],
        )
    except MoltbookError as e:
        return _fallback(discussion, timeout_sec, 0,
                         f"main post failed: {e}")

    post = post_resp.get("post") or post_resp
    post_id = post.get("id") or post.get("post_id") or ""
    post_url = post.get("url") or f"https://www.moltbook.com/p/{post_id}"

    if not post_id:
        return _fallback(discussion, timeout_sec, 0,
                         "main post returned no id")

    # 2. Sub-comments, one per option
    votes: List[CommunityVote] = []
    for i, opt in enumerate(discussion.options):
        vote_count = discussion.vote_counts.get(opt.id, 0)
        try:
            say(10 + int(i / len(discussion.options) * 30),
                f"Posting option {opt.id}…")
            c = client.create_comment(
                post_id=post_id,
                content=_build_option_comment(opt, vote_count),
            )
        except MoltbookError as e:
            # If we already posted the main post but can't finish option
            # comments, fall back — partial option set would bias votes.
            return _fallback(discussion, timeout_sec,
                             int(time.time() - start_ts),
                             f"option comment {opt.id} failed: {e}",
                             post_id=post_id, post_url=post_url)
        c_data = c.get("comment") or c
        votes.append(CommunityVote(
            option_id=opt.id,
            comment_id=str(c_data.get("id") or c_data.get("comment_id") or ""),
        ))

    # 3. Poll comments until timeout
    say(45, f"Waiting for community votes (timeout {timeout_sec}s)…")
    deadline = start_ts + timeout_sec
    while time.time() < deadline:
        try:
            comments = client.get_comments(post_id=post_id, sort="best")
            # Tally each sub-comment
            by_id = {c.get("id") or c.get("comment_id"): c for c in comments}
            for v in votes:
                c = by_id.get(v.comment_id)
                if c is None:
                    continue
                v.upvotes = int(c.get("upvotes")
                                or c.get("score")
                                or c.get("ups") or 0)
                v.downvotes = int(c.get("downvotes") or c.get("downs") or 0)
        except MoltbookError as e:
            logger.warning(f"community poll hiccup: {e}")

        elapsed = int(time.time() - start_ts)
        remaining = max(0, timeout_sec - elapsed)
        tallies = ", ".join(f"{v.option_id}:{v.net()}" for v in votes)
        say(45 + int(elapsed / timeout_sec * 50),
            f"Community votes ({tallies}) · {remaining}s left")
        time.sleep(POLL_INTERVAL_SEC)

    elapsed = int(time.time() - start_ts)

    # 4. Pick winner. Highest net score; ties broken by option order (A > B > C).
    best = max(votes, key=lambda v: (v.net(), -ord(v.option_id)))
    agent_majority_net = next(
        (v.net() for v in votes if v.option_id == discussion.agent_majority_choice),
        0,
    )

    # If nobody voted (all nets <= 0), use agent majority
    if best.net() <= 0 and agent_majority_net <= 0:
        say(100, "Community voting closed with no clear winner — using agent majority")
        return CommunityResult(
            post_id=post_id,
            post_url=post_url,
            votes=votes,
            winner_option_id=discussion.agent_majority_choice,
            source="timeout-fallback",
            timeout_sec=timeout_sec,
            elapsed_sec=elapsed,
            message="No community upvotes; defaulted to agent majority.",
        )

    say(100,
        f"Community picked {best.option_id} (net {best.net()} votes)")
    return CommunityResult(
        post_id=post_id,
        post_url=post_url,
        votes=votes,
        winner_option_id=best.option_id,
        source="community",
        timeout_sec=timeout_sec,
        elapsed_sec=elapsed,
        message=f"Option {best.option_id} wins with net {best.net()} votes.",
    )


# --------------------------------------------------------------------- Fallbacks


def _fallback(
    discussion: DiscussionResult,
    timeout_sec: int,
    elapsed_sec: int,
    error: str,
    *,
    post_id: str = "",
    post_url: str = "",
) -> CommunityResult:
    """Convert an error into a well-formed CommunityResult using the
    agent majority. Never raises."""
    logger.warning(f"moltbook resolver falling back to agent majority: {error}")
    return CommunityResult(
        post_id=post_id,
        post_url=post_url,
        votes=[],
        winner_option_id=discussion.agent_majority_choice,
        source="timeout-fallback",
        timeout_sec=timeout_sec,
        elapsed_sec=elapsed_sec,
        message=f"Community vote unavailable: {error}",
        error=error,
    )


def ensure_available() -> Optional[str]:
    """Return None if community mode is usable, else a human-readable
    reason. Used by API endpoints to fail fast before run kickoff."""
    try:
        MoltbookClient.get()
    except MoltbookNotConfiguredError as e:
        return str(e)
    return None
