"""
Stage 0: Stakeholder expansion.

Takes a short prediction requirement (e.g. "Predict the economic impact of
Taylor Swift's Eras Tour in Singapore") and asks the LLM to produce a
structured markdown document enumerating 200-300 specific stakeholders
organized into 10-15 categories. That expanded document then gets fed
into Stage 1 (ontology extraction) so the knowledge graph has far more
entities than a bare prompt would produce.

Why we don't try for literal 1500-2000 in one call:
- Token limits (a 2000-entity list blows past 8k output tokens)
- Repetition: the LLM produces near-duplicates past ~300
- Zep will dedupe to ~100-200 unique entities anyway

If a caller really wants more, they can loop and concatenate — see the
`expand_in_batches` function near the bottom.
"""

from __future__ import annotations

from typing import Optional

from ..utils.llm_client import LLMClient
from ..utils.logger import get_logger

logger = get_logger('mirofish.stakeholder_expander')


SYSTEM_PROMPT = (
    "You are a senior research analyst preparing a stakeholder map for a "
    "quantitative economic prediction. Your output feeds a knowledge graph "
    "builder, so every stakeholder you list must be specific and named "
    "(not a vague abstraction)."
)


USER_PROMPT_TEMPLATE = """\
# Task

Expand the prediction scenario below into a rich stakeholder map. Your
output should be a valid markdown document of approximately 2000-3000 words
that enumerates the specific people, companies, government agencies, venues,
platforms, geographic places, and demographic groups whose decisions will
shape the outcome of this prediction.

# Scenario

{requirement}

{context_section}

# Required structure

## 1. Overview
One paragraph summarizing the scenario and the stakeholder landscape.

## 2. Stakeholder categories
10-15 "## Category Name" sections. Each section contains a short intro
(1-2 sentences) followed by a bulleted list of 15-25 SPECIFIC stakeholders.

For each bullet, use this format:
- **Name** (Role / Type) — 1-sentence description of what they do and
  what decisions they make that affect the prediction.

Good examples of specific stakeholders:
- **Marina Bay Sands (MBS)** (Integrated Resort) — 2,560-room hotel; sets
  room rates for concert weekends, decides whether to run Swiftie packages.
- **Trip.com** (OTA platform) — Aggregates SEA booking data; releases
  pre/post surge statistics that drive media coverage.
- **STB (Singapore Tourism Board)** (Government agency) — Negotiates
  exclusivity deals with tour promoters, publishes arrival statistics.

Bad examples (DO NOT produce these):
- "Hotels" (too generic)
- "Tourists" (too generic)
- "The government" (too generic)

# Coverage requirements

Cover AT LEAST these categories where relevant:
- Direct event participants (performers, organizers, venues)
- Government and regulatory bodies
- Major private-sector companies (by industry)
- Media outlets and distribution platforms
- Platforms and marketplaces (booking, social, payment)
- Demographic/consumer segments (specific countries/cities, fan clubs)
- Infrastructure operators (transport, utilities)
- Adjacent industries affected by spillover
- Financial institutions and analysts
- International comparables and competitors

Target total: 200-300 specific named stakeholders across all categories.
Prefer real named entities over generic types. Return ONLY the markdown
document, no preamble.
"""


def _fetch_real_world_seed(requirement: str) -> str:
    """Run one Tavily search before the LLM expansion so the model has
    REAL organization names / studies / news to anchor against, instead
    of inventing 'ResearchFirm #1' style placeholders.

    This is the single highest-leverage place to inject real data in
    the whole pipeline — every downstream stage (ontology, profiles,
    simulation, report) inherits the stakeholder names produced here,
    so getting them grounded in reality at this step pulls the rest of
    the run with it.

    Returns a pre-formatted markdown context block, or empty string
    when Tavily isn't configured / errors out. Failure is silent — we
    fall back to the LLM-only path automatically.
    """
    try:
        from .web_search import is_configured, search, format_results_for_llm
    except Exception as e:
        logger.warning(f"web_search import failed: {e}")
        return ""
    if not is_configured():
        return ""
    try:
        # Tavily handles natural-language queries well — just hand it
        # the scenario directly. Trim to avoid sending a wall of text
        # the user might have pasted into the scenario box.
        q = requirement.strip()[:300]
        payload = search(
            q,
            max_results=6,
            search_depth="advanced",  # extra credit, much better recall
            include_answer=True,
            stage="stakeholder",
        )
    except Exception as e:
        logger.warning(f"stakeholder seed search failed: {e}")
        return ""
    if not payload.get("results"):
        return ""
    rendered = format_results_for_llm(
        payload,
        header="Real-world context retrieved via web search",
    )
    # Per-call logging removed — every search now records to a thread-local
    # buffer in web_search.py, dumped as a single summary block when the
    # run finishes. Keeps the per-section log clean and gives one
    # auditable artifact instead of N scattered lines.
    return rendered


def expand_requirement(
    requirement: str,
    extra_context: Optional[str] = None,
    *,
    temperature: float = 0.4,
    max_tokens: int = 8000,
) -> str:
    """
    Ask the LLM to produce a rich stakeholder map markdown document.

    Args:
        requirement: The user's prediction brief (required).
        extra_context: Optional additional context (e.g. an uploaded doc's
                       text) to steer the expansion.
        temperature: LLM sampling temperature. Moderate temp = some
                     creativity for enumerating stakeholders without going
                     wild.
        max_tokens: Upper bound on output tokens. 8000 ≈ 2500-3500 words.

    Returns:
        A markdown document ready to hand off to Stage 1 (ontology).
    """
    # Seed the prompt with real-world search results so the LLM picks
    # real organization names. This is appended into the existing
    # `{context_section}` slot — the prompt template already tells the
    # model "use this as additional context".
    seed = _fetch_real_world_seed(requirement)
    ctx_section = ""
    if extra_context and extra_context.strip():
        trimmed = extra_context.strip()[:6000]
        ctx_section = f"# Additional context provided by the user\n\n{trimmed}\n"
    if seed:
        ctx_section += (
            "\n# Real-world background (use these specific organizations, "
            "studies, and news sources as named references whenever they "
            "fit — do NOT invent fake research firms or government bodies "
            "when a real one is available below)\n\n"
            + seed + "\n"
        )

    user_prompt = USER_PROMPT_TEMPLATE.format(
        requirement=requirement.strip(),
        context_section=ctx_section,
    )

    client = LLMClient()
    logger.info(
        f"expanding stakeholder map for requirement ({len(requirement)} chars, "
        f"{len(extra_context or '')} chars context)"
    )
    reply = client.chat(
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temperature,
        max_tokens=max_tokens,
    )
    logger.info(f"stakeholder expansion produced {len(reply)} chars")
    return reply


def expand_parallel(
    requirement: str,
    extra_context: Optional[str] = None,
) -> str:
    """
    High-throughput stakeholder expansion using multiple LLM endpoints in
    parallel. Each axis is sent to a different endpoint from the LLM pool
    concurrently, producing 800-1500 stakeholders total (vs ~300 from a
    single call).

    The results are concatenated and the single-call overview is prepended
    so downstream Stage 1 has a rich, diverse entity corpus.

    Same code path for smoke-test and production runs — the earlier
    smoke_test branch (4 axes, halved tokens) was removed to keep
    behaviour predictable across configurations.
    """
    import concurrent.futures
    from ..utils.llm_pool import get_pool

    pool = get_pool()

    # 10 axes — each produces 40-80 stakeholders = 400-800 total.
    axes = [
        "government bodies, regulators, and policy-makers",
        "major private companies in the most directly affected industries",
        "media outlets, news agencies, and broadcast platforms",
        "booking platforms, OTAs, and travel technology companies",
        "social media platforms, KOLs, and influencers",
        "demographic segments: tourists by country of origin (name specific nationalities, cities, fan clubs)",
        "infrastructure operators: airports, transit, utilities, telecoms",
        "hospitality: hotels, restaurants, F&B chains, nightlife venues (name specific brands)",
        "financial institutions, payment processors, analysts, and rating agencies",
        "adjacent industries: retail, luxury, insurance, real estate, and international comparables",
    ]
    # max_tokens trimmed from 4000 → 3000: each axis returned ~50
    # bullets at ~50 tokens/bullet ≈ 2500 tokens of actual content.
    # The extra 1000 tokens of headroom was just generation-time tax
    # (LLM output is the bottleneck) without producing meaningful
    # additional bullets.
    max_tokens_per_axis = 3000
    target_bullets_hint = "40-80"
    target_floor_hint = "50"

    ctx_snippet = ""
    if extra_context and extra_context.strip():
        ctx_snippet = extra_context.strip()[:3000]

    # One web search up front — shared across all axes. Each parallel
    # LLM call sees the SAME grounding context so the 10 axes naming
    # things consistently and pick real organizations. A single search
    # call costs 1 Tavily credit; doing it per-axis would be 10× the
    # spend with diminishing returns.
    seed_snippet = _fetch_real_world_seed(requirement)
    if seed_snippet:
        # Truncate so it doesn't crowd out the per-axis instruction
        seed_snippet = seed_snippet[:4000]

    def run_axis(axis: str) -> str:
        ep = pool.next()
        client = ep.create_client()
        user_msg = (
            f"Focus specifically on stakeholders in this category: **{axis}**.\n\n"
            f"Scenario: {requirement}\n\n"
        )
        if ctx_snippet:
            user_msg += f"Additional context:\n{ctx_snippet}\n\n"
        if seed_snippet:
            user_msg += (
                "Real-world background — use these named organizations / "
                "studies / news sources whenever they fit this axis. Do "
                "NOT invent fake names when a real one is available:\n\n"
                + seed_snippet + "\n\n"
            )
        user_msg += (
            f"Return a markdown section with {target_bullets_hint} SPECIFIC NAMED stakeholders "
            "using this bullet format:\n"
            "- **Name** (Role / Type) — 1-sentence description\n\n"
            "Be as specific as possible — use real company names, real agency "
            "names, real venue names. DO NOT use generic labels like 'hotels' "
            f"or 'tourists'. Target at least {target_floor_hint} bullets."
        )
        try:
            response = client.chat.completions.create(
                model=ep.model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.5,
                max_tokens=max_tokens_per_axis,
            )
            content = response.choices[0].message.content or ""
            # Strip <think> blocks from reasoning models
            import re
            content = re.sub(r'<think>[\s\S]*?</think>', '', content).strip()
            return content
        except Exception as e:
            logger.warning(f"expand_parallel axis '{axis}' failed on {ep.name}: {e}")
            return ""

    logger.info(
        f"expand_parallel: launching {len(axes)} axes across "
        f"{pool.size} endpoint(s)"
    )

    parts = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(axes)) as executor:
        futures = {
            executor.submit(run_axis, axis): axis
            for axis in axes
        }
        for future in concurrent.futures.as_completed(futures):
            axis = futures[future]
            try:
                result = future.result()
                if result:
                    parts.append(f"## {axis.split(':')[0].strip().title()}\n\n{result}")
            except Exception as e:
                logger.warning(f"expand_parallel axis failed: {e}")

    combined = "\n\n---\n\n".join(parts)
    bullet_count = combined.count('\n- ')
    logger.info(f"expand_parallel produced {len(combined)} chars, ~{bullet_count} bullets")
    return combined
