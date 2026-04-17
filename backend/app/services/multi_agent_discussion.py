"""
Multi-agent discussion core (M3).

A multi-agent node generates 2-5 candidate options (each with a short
rationale) and has N agents vote on them. Both the options and the
agent votes are first-class artifacts consumed downstream:

  - sandbox mode: executor auto-picks the agent majority winner
  - community mode: executor posts options to Moltbook (M4); agent votes
    remain as the tie-breaker if community times out
  - user mode: executor pauses and the user sees options + agent votes +
    rationales before picking

The shapes here are the ones serialized into run status files and
consumed by the frontend decision panel.
"""

from __future__ import annotations

import json
import re
import uuid
from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from ..utils.llm_client import LLMClient
from ..utils.logger import get_logger

logger = get_logger("mirofish.multi_agent")

# Distinct "perspectives" that become the voting agents. Ordered so the
# first N are used when a node wants fewer voters. Chosen to cover the
# typical economic-simulation framings Loka handles; the Manager Agent
# can override in the node description.
DEFAULT_AGENT_ROLES = [
    "economist",
    "policy analyst",
    "industry insider",
    "skeptic",
    "historical-pattern researcher",
]

# How many agents vote by default. Kept small so a decision costs
# ~5 LLM calls (1 option-gen + 4 votes) rather than 10+.
DEFAULT_VOTER_COUNT = 4


@dataclass
class Option:
    """One candidate the agents can vote on."""
    id: str              # "A", "B", "C", ... (used as vote payload)
    name: str            # short, <= 60 chars
    rationale: str       # <= 200 chars


@dataclass
class AgentVote:
    agent_id: str        # "economist" etc.
    choice: str          # one of the Option ids
    rationale: str       # <= 200 chars, why that option


@dataclass
class DiscussionResult:
    """Everything a decision_point needs to resolve, serialized to JSON
    for both the status file (frontend reads) and the future Moltbook
    post body."""
    node_id: str
    question: str
    options: List[Option]
    agent_votes: List[AgentVote]
    agent_majority_choice: str      # Option.id with most votes (ties → first)
    vote_counts: Dict[str, int]     # {option_id: count}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id": self.node_id,
            "question": self.question,
            "options": [asdict(o) for o in self.options],
            "agent_votes": [asdict(v) for v in self.agent_votes],
            "agent_majority_choice": self.agent_majority_choice,
            "vote_counts": self.vote_counts,
        }


# -------------------------------------------------------------- Option generation


def _clean_json(raw: str) -> Any:
    """Robust JSON extraction — strips markdown fences and trailing text."""
    s = raw.strip()
    s = re.sub(r'^```(?:json)?\s*\n?', '', s, flags=re.IGNORECASE)
    s = re.sub(r'\n?```\s*$', '', s)
    # Pull the first {...} or [...] block if there's surrounding prose
    m = re.search(r'(\{[\s\S]*\}|\[[\s\S]*\])', s)
    if m:
        s = m.group(1)
    return json.loads(s)


def _generate_options(
    *,
    question: str,
    node_task: str,
    max_options: int,
    llm: LLMClient,
) -> List[Option]:
    """Ask one LLM to produce 2..max_options distinct candidates with
    short rationales. Retries on parse failure up to 3 times."""
    system = (
        "You are a proposal-generator for a Loka multi-agent decision "
        "point. Produce distinct, non-overlapping candidate options "
        "that address the task. Each option must have a short name "
        "(<=60 chars) and a rationale (<=200 chars). Always output "
        "JSON only."
    )
    user = (
        f"Question: {question}\n\n"
        f"Decision task: {node_task}\n\n"
        f"Produce 2 to {max_options} options as a JSON array:\n"
        f'[{{"name": "...", "rationale": "..."}}, ...]\n'
        f"No more than {max_options}. No fewer than 2. Distinct. "
        f"Output JSON only."
    )

    last_err: Optional[str] = None
    for attempt in range(1, 4):
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        if last_err:
            messages.append({
                "role": "user",
                "content": f"Previous output was invalid ({last_err}). "
                           f"Output just the JSON array now.",
            })
        try:
            raw = llm.chat(messages, temperature=0.7, max_tokens=1500)
            parsed = _clean_json(raw)
            if not isinstance(parsed, list) or len(parsed) < 2:
                raise ValueError("expected a JSON array of >=2 items")
            options: List[Option] = []
            for i, item in enumerate(parsed[:max_options]):
                name = str(item.get("name", "")).strip()[:60]
                rationale = str(item.get("rationale", "")).strip()[:200]
                if not name:
                    raise ValueError(f"option {i} missing name")
                options.append(Option(
                    id=chr(ord("A") + i),
                    name=name,
                    rationale=rationale,
                ))
            if len(options) < 2:
                raise ValueError("need at least 2 options")
            return options
        except Exception as e:
            last_err = str(e)[:200]
            logger.warning(f"option generation attempt {attempt} failed: {last_err}")

    # All retries failed — fall back to a minimal 2-option set so the
    # workflow doesn't deadlock.
    logger.error(f"option generation failed after 3 attempts: {last_err}; using fallback pair")
    return [
        Option(id="A", name="Proceed with default approach",
               rationale="Use the Manager Agent's default plan without modification."),
        Option(id="B", name="Skip this decision",
               rationale="Bypass this node and move on; the workflow will "
                         "fill in best-effort defaults downstream."),
    ]


# ---------------------------------------------------------------- Agent voting


def _collect_vote(
    *,
    role: str,
    question: str,
    node_task: str,
    options: List[Option],
    llm: LLMClient,
) -> AgentVote:
    """Ask one LLM acting as `role` to pick an Option id + give a
    one-sentence rationale. Retries once on parse failure, then
    falls back to the first option."""
    options_text = "\n".join(
        f"{o.id}. {o.name} — {o.rationale}" for o in options
    )
    valid_ids = [o.id for o in options]

    system = (
        f"You are a {role} on a Loka panel evaluating candidates for a "
        f"decision point. Pick the single best option and justify "
        f"briefly. Output strict JSON only."
    )
    user = (
        f"Question: {question}\n\nDecision task: {node_task}\n\n"
        f"Options:\n{options_text}\n\n"
        f"Return: {{\"choice\": \"A|B|C|...\", \"rationale\": \"<=200 chars\"}}\n"
        f"Your choice MUST be one of: {', '.join(valid_ids)}."
    )

    for attempt in range(1, 3):
        try:
            raw = llm.chat_json(
                [{"role": "system", "content": system},
                 {"role": "user", "content": user}],
                temperature=0.4, max_tokens=400,
            )
            choice = str(raw.get("choice", "")).strip().upper()
            rationale = str(raw.get("rationale", "")).strip()[:200]
            if choice not in valid_ids:
                raise ValueError(f"choice {choice!r} not in {valid_ids}")
            return AgentVote(
                agent_id=role,
                choice=choice,
                rationale=rationale or "(no rationale provided)",
            )
        except Exception as e:
            logger.warning(f"vote from {role} attempt {attempt} failed: {e}")

    # Fallback: abstain-equivalent — vote for the first option so the
    # counting still works. Mark the rationale clearly.
    return AgentVote(
        agent_id=role,
        choice=valid_ids[0],
        rationale="(LLM vote failed; defaulted to first option)",
    )


# ---------------------------------------------------------------- Public API


def run_discussion(
    *,
    node_id: str,
    question: str,
    node_task: str,
    max_options: int = 5,
    voter_count: int = DEFAULT_VOTER_COUNT,
    llm: Optional[LLMClient] = None,
) -> DiscussionResult:
    """Run a full multi-agent discussion round.

    Returns a DiscussionResult regardless of individual LLM failures —
    the function guarantees at least 2 options and exactly `voter_count`
    votes (fallbacks are transparent in the vote rationales).

    This function is pure compute (no HTTP, no pause). The pause/resume
    logic in user mode lives in the executor, which consumes this
    result.
    """
    client = llm or LLMClient()

    options = _generate_options(
        question=question,
        node_task=node_task,
        max_options=max_options,
        llm=client,
    )

    voter_count = max(1, min(voter_count, len(DEFAULT_AGENT_ROLES)))
    roles = DEFAULT_AGENT_ROLES[:voter_count]
    votes = [
        _collect_vote(
            role=role,
            question=question,
            node_task=node_task,
            options=options,
            llm=client,
        )
        for role in roles
    ]

    counts = Counter(v.choice for v in votes)
    # Majority = highest count; tie-break by option order (A beats B beats C)
    best_option_id = max(
        (o.id for o in options),
        key=lambda oid: (counts.get(oid, 0), -ord(oid)),
    )

    return DiscussionResult(
        node_id=node_id,
        question=question,
        options=options,
        agent_votes=votes,
        agent_majority_choice=best_option_id,
        vote_counts=dict(counts),
    )


def discussion_id() -> str:
    """Short opaque id for log correlation."""
    return "disc_" + uuid.uuid4().hex[:8]
