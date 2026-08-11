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

from typing import Any, Dict, Optional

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
- Bear-side and upstream-constraint analysts (see the dissent requirement below)

# Dissent requirement

At least 20 of your stakeholders must be actors whose reading of the same
evidence runs AGAINST the sector's own consensus, and who sit where they can
see the transmission channels the value chain cannot. Draw them from:

- Short sellers and bear-side sell-side research covering the sector
- Analysts of the UPSTREAM CONSTRAINT rather than of the sector itself —
  property and household-balance-sheet analysts for a consumption forecast,
  grid and interconnection analysts for a generation forecast, mining and
  refining analysts for a battery-demand forecast
- Independent statistical, survey and audit bodies outside the value chain
- Actors who profit if the sector's consensus turns out wrong: substitutes,
  competing asset classes, distressed-debt buyers

This is mandatory, not decorative. A stakeholder map drawn from one industry's
own value chain reproduces that industry's consensus, and the simulation can
then only rediscover it. In a production run forecasting luxury demand, the map
returned LVMH, Kering, Richemont, their consultancies and their customers:
every unit but one forecast growth, the single dissenting research desk was
averaged out of the published range, and the outturn was a 19-point contraction
that nobody in the room was positioned to see.

Target total: 200-300 specific named stakeholders across all categories.
Prefer real named entities over generic types. Return ONLY the markdown
document, no preamble.
"""


# Marks of a genuinely adversarial vantage point, as opposed to another link in
# the sector's own value chain. Deliberately not sentiment words ("bearish",
# "cautious") — a value-chain insider being cautious is still an insider.
#
# "bear case" and "balance sheet" were in this list and had to come out: every
# report carries a bull/base/bear scenario block, and value-chain insiders
# discuss balance sheets routinely, so both matched on runs with no dissenting
# actor at all. A marker has to name a POSITION nobody inside the value chain
# occupies.
_DISSENT_MARKERS = (
    "short seller", "short-seller", "short interest", "activist short",
    "bear-side research", "sell-side bear", "distressed debt", "distressed-debt",
    "property analyst", "real estate analyst", "housing analyst",
    "upstream constraint", "interconnection queue", "refining analyst",
    "mining analyst", "substitute good", "competing asset class",
    "independent survey", "independent statistical", "audit bureau",
    "statistics bureau", "national bureau of statistics", "credit bureau",
)

# Appended verbatim when a resolved axis set carries none of the markers above.
DISSENT_AXIS = (
    "Adversarial vantage points: actors who read the same evidence against the "
    "sector's consensus and sit where they can see the constraint the value "
    "chain cannot — short sellers and bear-side research, analysts of the "
    "upstream constraint rather than the sector itself (property and housing "
    "analysts for a consumption forecast, interconnection-queue analysts for a "
    "generation forecast, mining and refining analysts for a battery forecast), "
    "independent statistical and survey bodies outside the value chain, and "
    "holders of substitute goods or competing asset classes"
)


def ensure_dissent_axis(axes):
    """Guarantee one adversarial-vantage axis in a resolved axis set.

    Placed here rather than in the axis-generation prompt because a project
    whose axes were confirmed on the Step-2 card is used *verbatim, no
    re-generation* — so a prompt-side requirement never reaches it, and the
    stored value-chain-only set survives every redeploy. Returns
    (axes, appended) and never removes or reorders what the caller had.
    """
    kept = [str(a) for a in (axes or []) if str(a).strip()]
    if audit_dissent_coverage("\n".join(kept))["dissent_hits"] >= 1:
        return kept, False
    return kept + [DISSENT_AXIS], True


def audit_dissent_coverage(markdown: str) -> Dict[str, Any]:
    """How much of the map can see past the sector's own consensus.

    A stakeholder map built only from an industry's value chain can only
    rediscover that industry's view. One production run forecasting luxury
    demand drew LVMH, Kering, Richemont, their consultancies and their
    customers; all but one unit forecast growth and the outturn was a 19-point
    contraction. Reported, not enforced — the map is still usable, but a run
    with `dissent_hits` near zero should be read as consensus-bound.
    """
    low = (markdown or "").lower()
    hits = sorted({m for m in _DISSENT_MARKERS if m in low})
    return {
        "dissent_hits": len(hits),
        "markers_found": hits,
        "consensus_bound": len(hits) < 3,
    }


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
    _d = audit_dissent_coverage(reply)
    if _d["consensus_bound"]:
        logger.warning(
            f"stakeholder map looks consensus-bound: only {_d['dissent_hits']} "
            f"adversarial-vantage marker(s) {_d['markers_found']}. The "
            f"simulation drawn from it will tend to reproduce the sector's own "
            f"view rather than test it.")
    else:
        logger.info(f"stakeholder map dissent coverage: {_d['dissent_hits']} "
                    f"marker(s) {_d['markers_found']}")
    return reply


# The historical hardcoded axes (visibly tuned for mega-event/tourism topics —
# OTAs, hospitality, tourists-by-origin). Kept ONLY as the fallback when the
# per-topic axis generation fails; every real run should get tailored axes.
DEFAULT_AXES = [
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
    # Adversarial vantage points. Every other default axis is a link in the
    # value chain of the thing being forecast, so a map built from them can
    # only return that chain's consensus — see audit_dissent_coverage.
    "adversarial vantage points: short sellers and bear-side research, analysts "
    "of the upstream constraint rather than the sector itself (property and "
    "household-balance-sheet, grid and interconnection, mining and refining), "
    "independent statistical and survey bodies outside the value chain, and "
    "holders of substitutes or competing assets",
]

_AXES_SYS = (
    "You design the stakeholder-expansion axes for an agent-based simulation. "
    "Given a scenario and its analysis angle, output a JSON array of 8-12 axis "
    "descriptions (strings). Rules:\n"
    "- Every axis must be tailored to THIS scenario's country/industry/domain. "
    "Never emit generic tourism axes (OTAs, hotels) for a non-tourism topic.\n"
    "- angle=government: the FIRST TWO axes must cover (1) the specific ministries/"
    "agencies of the relevant government that own this topic — name real ones — and "
    "(2) their subordinate bureaus/departments. These become the decision core of "
    "the simulation.\n"
    "- angle=company: the first two axes must cover the company's internal "
    "departments (R&D, finance, legal, sales, operations, HR…) and its direct "
    "value chain (suppliers, key customers).\n"
    "- angle=market: the first axes must cover investor roles — institutional "
    "investment committees, buy-side research, trading desks, retail investors.\n"
    "- ALWAYS keep ecosystem axes: media outlets; financial institutions and "
    "analysts; the most affected industries; and one demographic-segments axis "
    "phrased for THIS topic (voters by state/party for an election; tourists by "
    "origin for a mega-event; customers by segment for a product).\n"
    "- ALWAYS include ONE axis of adversarial vantage points: actors who read "
    "the same evidence against the sector's consensus and sit where they can "
    "see the constraint the value chain cannot — short sellers and bear-side "
    "research, analysts of the UPSTREAM constraint rather than the sector "
    "itself (property and household-balance-sheet analysts for a consumption "
    "forecast; grid and interconnection analysts for a generation forecast; "
    "mining and refining for a battery forecast), independent statistical and "
    "survey bodies outside the value chain, and holders of substitutes or "
    "competing assets. Without it the axes span one industry's own value chain "
    "and the simulation can only rediscover that industry's consensus.\n"
    "- Each axis is one concrete line an LLM can list 40-80 NAMED stakeholders "
    "under, and MUST name 3-5 example stakeholders in parentheses.\n"
    "- FORMAT every axis as 'ShortName: detailed description (examples)'. The "
    "ShortName is a 2-4 word human label used as the axis title in the UI, so "
    "keep it punchy and specific — e.g. 'Commercial banks: banks exposed to the "
    "rate gap (ICBC, CCB, HSBC China...)' or 'Aviation ecosystem: airlines and "
    "airports serving the corridor (Singapore Airlines, Changi Airport...)'. "
    "Never let the ShortName exceed 4 words.\n"
    "- LANGUAGE: write every axis line (and any owner name) in ENGLISH only — "
    "translate local-language names; never use Chinese. This keeps owner names "
    "matching the English decision-core org names.\n"
    "Output ONLY the JSON array."
)


def generate_axes(requirement: str, angle: Optional[str] = None,
                  complete_fn=None, structure: Optional[list] = None,
                  return_owners: bool = False) -> Optional[list]:
    """Topic-tailored expansion axes (replaces the hardcoded tourism-biased
    list). Returns None on any failure so callers fall back to DEFAULT_AXES.

    With return_owners=True (the analyze-topic preview), returns a tuple
    (axes, owners): owners[i] is the name of the confirmed core org that most
    directly influences axes[i], or "" when unknown — display-only linkage for
    the Step-2 subordination tree. The axes list itself stays flat strings, so
    the DAG / expand_parallel contract is unchanged."""
    import json as _json
    import re as _re
    if complete_fn is None:
        try:
            from .llm_adapter import complete as complete_fn  # type: ignore
        except ImportError:
            return None
    struct_note = ""
    has_structure = bool(structure and isinstance(structure, list)
                         and isinstance(structure[0], dict)
                         and structure[0].get("mandate") is not None)
    if has_structure:
        import json as _j
        struct_note = ("\nThe user CONFIRMED this decision-core hierarchy — the "
                       "first axes MUST cover exactly these units and their "
                       f"sub-units (do not invent replacements):\n{_j.dumps(structure, ensure_ascii=False)}\n"
                       "Because a hierarchy is confirmed, output the array as "
                       "OBJECTS instead of plain strings: "
                       '{"axis": "ShortName: detailed description (examples)", '
                       '"owner": "<the confirmed core organization with the '
                       "most influence over this group — copy its name EXACTLY "
                       "from the hierarchy above>\"}. Every group has SOME "
                       "most-influential org: pick the closest one even for "
                       "ecosystem/market groups (investors → the economic or "
                       "finance authority; media → the communications ministry; "
                       "demographic segments → the agency whose mandate touches "
                       'them most). Use "" as owner only as a LAST RESORT when '
                       "truly none of the listed organizations plausibly "
                       "influences the group.\n")
    user = (f"Scenario: {requirement}\n"
            f"Analysis angle: {angle or 'unknown — infer from the scenario'}\n"
            f"{struct_note}"
            "Output the JSON array of axes now.")

    def _coerce_axes(parsed):
        """Accept the shapes LLMs actually emit: a plain string array, a
        {"axes": [...]} wrapper, or an array of OBJECTS (short/description/
        examples fields, or the {"axis", "owner"} form requested when a
        hierarchy is confirmed) recomposed back into 'Short: desc (examples)'
        lines. The old strings-only filter silently dropped object arrays to
        zero — the root cause of the recurring 'returned 0 axes' fallback.
        Returns (axes, owners), owners aligned with axes ("" = unassigned)."""
        if isinstance(parsed, dict):
            parsed = parsed.get("axes") or parsed.get("data") or parsed.get("items") or []
        out, owners = [], []
        for a in parsed if isinstance(parsed, list) else []:
            if isinstance(a, str) and a.strip():
                out.append(a.strip())
                owners.append("")
            elif isinstance(a, dict):
                owner = str(a.get("owner") or a.get("org")
                            or a.get("parent") or "").strip()
                # {"axis": "<already-composed line>"} — the shape we request
                # when a hierarchy is confirmed.
                full = a.get("axis")
                if isinstance(full, str) and full.strip() and ":" in full:
                    out.append(full.strip())
                    owners.append(owner)
                    continue
                short = str(a.get("short_name") or a.get("shortName") or a.get("short")
                            or a.get("name") or a.get("title") or a.get("axis") or "").strip()
                desc = str(a.get("description") or a.get("desc")
                           or a.get("detail") or a.get("text") or "").strip()
                eg = a.get("examples") or a.get("eg") or a.get("stakeholders") or ""
                if isinstance(eg, list):
                    eg = ", ".join(str(x) for x in eg if x)
                eg = str(eg).strip()
                line = f"{short}: {desc}" if short and desc else (short or desc)
                if eg:
                    line = f"{line} ({eg})"
                if line.strip():
                    out.append(line.strip())
                    owners.append(owner)
        return out, owners

    for attempt in (1, 2):
        raw = ""
        axes, owners = [], []
        try:
            raw = complete_fn(_AXES_SYS, user) or ""
            cleaned = _re.sub(r"```(?:json)?", "", raw)
            m = _re.search(r"\[.*\]", cleaned, _re.DOTALL)
            axes, owners = _coerce_axes(_json.loads(m.group(0) if m else cleaned))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"generate_axes attempt {attempt}/2 parse failed: {e} "
                           f"(raw head: {raw[:160]!r})")
        if len(axes) > 14:
            axes = axes[:12]   # over-eager model — keep the best-ranked dozen
            owners = owners[:12]
        if 4 <= len(axes) <= 14:
            logger.info(f"generate_axes ({angle or 'no-angle'}): {len(axes)} "
                        f"topic-tailored axes (attempt {attempt})")
            return (axes, owners) if return_owners else axes
        logger.warning(
            f"generate_axes attempt {attempt}/2 yielded {len(axes)} axes "
            f"(raw head: {raw[:160]!r}) — "
            + ("retrying with format reminder" if attempt == 1 else "falling back")
        )
        if has_structure:
            user += ('\n\nREMINDER: output ONLY a JSON array of 8-12 OBJECTS, '
                     'each {"axis": "ShortName: detailed description (example '
                     'stakeholders)", "owner": "<core org name or empty>"}. '
                     "No wrapper keys, no prose, no markdown fences.")
        else:
            user += ("\n\nREMINDER: output ONLY a JSON array of 8-12 STRINGS. Each "
                     "string is one axis formatted 'ShortName: detailed description "
                     "(example stakeholders)'. No objects, no wrapper keys, no prose, "
                     "no markdown fences.")
    return None


def _axis_short_name(axis_line: str) -> str:
    """Short label before the first ':' — kept as authored (no .title())."""
    s = str(axis_line or "")
    for sep in (":", "："):
        if sep in s:
            s = s.split(sep, 1)[0]
            break
    return s.strip()


def _count_bullets(text: str) -> int:
    import re
    return len(re.findall(r"^\s*[-*•]\s+", text or "", re.M))


def expand_parallel(
    requirement: str,
    extra_context: Optional[str] = None,
    axes: Optional[list] = None,
):
    """
    High-throughput stakeholder expansion using multiple LLM endpoints in
    parallel. Each axis is sent to a different endpoint from the LLM pool
    concurrently, producing 800-1500 stakeholders total (vs ~300 from a
    single call).

    `axes` should come from generate_axes() (topic + angle tailored, with the
    org-hierarchy core axes first for government/company topics); when None,
    the historical DEFAULT_AXES backstop the run.

    Returns (combined_markdown, axis_stats) where axis_stats is a list of
    {short_name, count, axis_line} in the SAME order as the requested axes.
    Studio emits one axis_expanded per entry so Step-2 counts match preview.
    """
    import concurrent.futures
    import re
    from ..utils.llm_pool import get_pool

    pool = get_pool()

    axes = axes or DEFAULT_AXES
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
            f"Focus specifically on stakeholders in this category: **{axis}**.\n"
            "If the category text NAMES specific stakeholders (e.g. in "
            "parentheses), every named one is REQUIRED — give each its own "
            "bullet first, then extend with more of the same kind. Never "
            "silently drop a named stakeholder.\n\n"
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
            f"or 'tourists'. Target at least {target_floor_hint} bullets.\n"
            "Do NOT add extra ## section headers — only the bullet list."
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
                extra_body=ep.extra_body,
            )
            content = response.choices[0].message.content or ""
            # Strip <think> blocks from reasoning models
            content = re.sub(r'<think>[\s\S]*?</think>', '', content).strip()
            return content
        except Exception as e:
            logger.warning(f"expand_parallel axis '{axis}' failed on {ep.name}: {e}")
            return ""

    logger.info(
        f"expand_parallel: launching {len(axes)} axes across "
        f"{pool.size} endpoint(s)"
    )

    # Collect by axis line first (as_completed is unordered), then rebuild
    # markdown + stats in the ORIGINAL request order so preview N == emit N.
    content_by_axis = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(axes)) as executor:
        futures = {
            executor.submit(run_axis, axis): axis
            for axis in axes
        }
        for future in concurrent.futures.as_completed(futures):
            axis = futures[future]
            try:
                content_by_axis[axis] = future.result() or ""
            except Exception as e:
                logger.warning(f"expand_parallel axis failed: {e}")
                content_by_axis[axis] = ""

    parts = []
    axis_stats = []
    for axis in axes:
        short = _axis_short_name(axis) or str(axis).strip()[:40]
        content = content_by_axis.get(axis, "")
        count = _count_bullets(content)
        axis_stats.append({
            "short_name": short,
            "count": count,
            "axis_line": str(axis),
        })
        if content:
            parts.append(f"## {short}\n\n{content}")

    combined = "\n\n---\n\n".join(parts)
    bullet_count = sum(a["count"] for a in axis_stats)
    logger.info(
        f"expand_parallel produced {len(combined)} chars, "
        f"~{bullet_count} bullets across {len(axis_stats)} axes "
        f"({sum(1 for a in axis_stats if a['count'])} non-empty)"
    )
    _d = audit_dissent_coverage(combined)
    if _d["consensus_bound"]:
        logger.warning(
            f"stakeholder map looks consensus-bound: only {_d['dissent_hits']} "
            f"adversarial-vantage marker(s) {_d['markers_found']}. The "
            f"simulation drawn from it will tend to reproduce the sector's own "
            f"view rather than test it.")
    else:
        logger.info(f"stakeholder map dissent coverage: {_d['dissent_hits']} "
                    f"marker(s) {_d['markers_found']}")
    return combined, axis_stats
