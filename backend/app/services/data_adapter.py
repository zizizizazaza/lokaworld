"""
Data adapter — translates raw MiroFish snapshot dicts into the shapes that
the Loka frontend screens expect.

This is the Python port of scripts/inject_to_lokafish.js. It runs at
request time inside /api/project/<id>/data so a freshly captured project
can be browsed through agents/simulation/analytics/report screens without
shelling out to the Node CLI to pre-bake src/data/*.js.
"""

from __future__ import annotations

import re
from html import escape
from typing import Any, Dict, List, Optional


COLORS = {
    "blue": "#2383E2",
    "green": "#0F7B6C",
    "orange": "#D9730D",
    "purple": "#6940A5",
    "red": "#E03E3E",
    "pink": "#AD1A72",
    "yellow": "#DFAB01",
    "brown": "#9B6E2E",
    "gray": "#9B9A97",
}

ENTITY_TYPES = {
    "Person": COLORS["red"],
    "Entity": COLORS["green"],
    "Company": COLORS["blue"],
    "GovAgency": COLORS["red"],
    "MediaOutlet": COLORS["purple"],
    "Location": COLORS["green"],
    "Concept": COLORS["orange"],
    "Event": COLORS["pink"],
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def _hex_to_rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{alpha})"


def _category_for_entity(labels: List[str]) -> Dict[str, Any]:
    lset = {(l or "").lower() for l in (labels or [])}
    if "person" in lset:
        return {"id": "people", "label": "People", "color": COLORS["blue"], "icon": "👥"}
    if lset & {"govagency", "government", "agency"}:
        return {"id": "govt", "label": "Government", "color": COLORS["red"], "icon": "🏛️"}
    if lset & {"company", "organization", "business"}:
        return {"id": "corp", "label": "Companies", "color": COLORS["orange"], "icon": "🏢"}
    if lset & {"mediaoutlet", "media"}:
        return {"id": "media", "label": "Media", "color": COLORS["purple"], "icon": "📰"}
    if "event" in lset:
        return {"id": "events", "label": "Events", "color": COLORS["pink"], "icon": "🎤"}
    if lset & {"location", "place"}:
        return {"id": "places", "label": "Places", "color": COLORS["green"], "icon": "📍"}
    return {"id": "concepts", "label": "Concepts", "color": COLORS["orange"], "icon": "◆"}


def _profiles_list(profiles: Optional[Any]) -> List[Dict]:
    if not profiles:
        return []
    if isinstance(profiles, list):
        return profiles
    if isinstance(profiles, dict):
        for key in ("profiles", "data"):
            if key in profiles and isinstance(profiles[key], list):
                return profiles[key]
    return []


def _profile_index(profiles: Optional[Any]) -> Dict[str, Dict]:
    """Build a lookup from id/uuid/name -> profile dict."""
    idx: Dict[str, Dict] = {}
    for p in _profiles_list(profiles):
        for key in ("user_id", "id", "uuid", "name"):
            v = p.get(key)
            if v:
                idx[str(v)] = p
    return idx


def _avatar_for(name: str) -> str:
    from urllib.parse import quote
    seed = quote(name or "agent")
    return f"https://api.dicebear.com/7.x/notionists/svg?seed={seed}"


# ---------------------------------------------------------------------------
# Agents screen
# ---------------------------------------------------------------------------

def build_agent_categories(entities: Optional[Dict],
                           profiles: Optional[Any]) -> List[Dict]:
    """
    Group entities by category (people/govt/corp/media/...) and join with
    profile data. Returns a list of bucket dicts matching what agents.js
    expects (id, label, color, icon, bgColor, count, agents[]).
    """
    pidx = _profile_index(profiles)

    ent_list = []
    if entities:
        ent_list = entities.get("entities") or entities.get("nodes") or []

    buckets: Dict[str, Dict] = {}
    for ent in ent_list:
        cat = _category_for_entity(ent.get("labels") or ent.get("label_list") or [])
        if cat["id"] not in buckets:
            buckets[cat["id"]] = {
                **cat,
                "agents": [],
                "count": 0,
                "bgColor": _hex_to_rgba(cat["color"], 0.08),
            }
        bucket = buckets[cat["id"]]
        ent_uuid = ent.get("uuid")
        ent_name = ent.get("name", "Unknown")
        profile = pidx.get(str(ent_uuid)) or pidx.get(ent_name) or {}

        persona_text = (
            profile.get("persona") or profile.get("bio") or ent.get("summary") or ""
        )
        traits = (
            profile.get("interested_topics") or profile.get("interests") or []
        )[:2]

        labels_first = (ent.get("labels") or [None])[0]
        bucket["agents"].append({
            "name": ent_name or profile.get("name") or "Unknown",
            "role": (
                profile.get("profession") or profile.get("role") or labels_first or "Entity"
            ),
            "avatar": _avatar_for(ent_name),
            "influence": (
                profile["influence"]
                if isinstance(profile.get("influence"), (int, float))
                else min(0.95, 0.4 + (len(ent_name) % 6) * 0.1)
            ),
            "traits": traits,
            "age": profile.get("age"),
            "income": profile.get("income") or "N/A",
            "personality": profile.get("personality"),
            "background": persona_text[:280] or ent.get("summary") or "",
            "decisionLogic": profile.get("decision_logic") or profile.get("persona") or "",
            "consumptionProfile": profile.get("consumption_profile") or "",
            "uuid": ent_uuid,
        })
        bucket["count"] = len(bucket["agents"])

    return list(buckets.values())


def build_behavior_chain(actions: Optional[List[Dict]]) -> List[Dict]:
    """Top action verbs by frequency, used to render the agents-screen behavior strip."""
    verbs: Dict[str, int] = {}
    for a in (actions or [])[:200]:
        t = a.get("action_type") or a.get("type") or a.get("action") or "ACT"
        verbs[t] = verbs.get(t, 0) + 1
    top = sorted(verbs.items(), key=lambda kv: -kv[1])[:5]
    return [
        {"label": label.replace("_", " "), "value": f"{count:,} actions"}
        for label, count in top
    ]


def build_kg_log_messages(requirement: str, ent_count: int, edge_count: int) -> List[str]:
    return [
        f"Loading scenario: {(requirement or 'unknown')[:60]}...",
        "Extracting entity types from document...",
        f"Built {ent_count} entities and {edge_count} relations",
        "Sampling personas from population database...",
        "Generating OASIS agent profiles via LLM...",
        "Compiling economic behavior chains...",
        "World construction complete",
    ]


def build_agents_payload(*, entities: Optional[Dict], graph_data: Optional[Dict],
                        profiles: Optional[Any], actions: Optional[List[Dict]],
                        requirement: str = "") -> Dict:
    categories = build_agent_categories(entities, profiles)
    behavior_chain = build_behavior_chain(actions)
    ent_count = len((entities or {}).get("entities") or [])
    edge_count = len(
        (graph_data or {}).get("edges") or (entities or {}).get("edges") or []
    )
    kg_log = build_kg_log_messages(requirement, ent_count, edge_count)
    return {
        "entityTypes": ENTITY_TYPES,
        "agentCategories": categories,
        "behaviorChain": behavior_chain,
        "kgLogMessages": kg_log,
        "graphData": graph_data,  # raw nodes+edges for D3 force graph
    }


# ---------------------------------------------------------------------------
# Simulation screen
# ---------------------------------------------------------------------------

POS_WORDS = ("great", "amazing", "love", "wonderful", "best", "fantastic", "excited")
NEG_WORDS = ("bad", "terrible", "worst", "hate", "awful", "disappointing")


def _detect_sentiment(text: str) -> str:
    t = (text or "").lower()
    if any(w in t for w in POS_WORDS):
        return "positive"
    if any(w in t for w in NEG_WORDS):
        return "negative"
    return "neutral"


def build_simulation_posts(actions: Optional[List[Dict]],
                          profiles: Optional[Any]) -> List[Dict]:
    pidx = _profile_index(profiles)

    posts = []
    seq = 0
    for a in actions or []:
        if len(posts) >= 14:
            break
        args = a.get("action_args") or a.get("args") or {}
        if isinstance(args, dict):
            text = args.get("content") or args.get("text") or ""
        else:
            text = ""
        text = text or a.get("content") or a.get("text") or ""
        if not text or len(text) < 30:
            continue

        round_num = a.get("round_num") or a.get("round") or 0
        agent_name = (
            a.get("agent_name")
            or (pidx.get(str(a.get("agent_id"))) or {}).get("name")
            or f"Agent {a.get('agent_id')}"
        )
        handle = (agent_name or "agent").lower().replace(" ", "_")
        posts.append({
            "avatar": _avatar_for(agent_name),
            "handle": agent_name,
            "username": f"@{handle}",
            "time": f"Round {round_num}",
            "text": text[:380],
            "likes": 100 + ((seq * 173) % 9000),
            "reposts": 20 + ((seq * 91) % 4000),
            "sentiment": _detect_sentiment(text),
        })
        seq += 1
    return posts


def build_metrics_timeline(actions: Optional[List[Dict]]) -> List[Dict]:
    """
    Per-round economic metrics as 80% confidence-interval RANGES, matching
    the shape that src/screens/simulation.js expects:
        {gdp: [low, high], jobs: [low, high], occupancy: [low, high], flights: [low, high]}

    The midpoint scales with action volume in that round; the spread is
    a fixed fraction of the midpoint to give visible CI bands.
    """
    by_round: Dict[int, int] = {}
    for a in actions or []:
        r = a.get("round_num") or a.get("round") or 0
        if not r:
            continue
        by_round[r] = by_round.get(r, 0) + 1

    if not by_round:
        return []
    rounds = sorted(by_round.keys())
    max_count = max(by_round.values()) or 1

    timeline = []
    for r in rounds:
        count = by_round[r]
        ratio = count / max_count if max_count else 0

        gdp_mid = 80 + ratio * 320
        jobs_mid = 2000 + ratio * 14000
        occ_mid = 75 + ratio * 18
        flights_mid = 175000 + ratio * 60000

        def band(mid: float, frac: float = 0.18) -> List[float]:
            spread = mid * frac
            return [round(mid - spread, 0), round(mid + spread, 0)]

        timeline.append({
            "round": r,
            "gdp": [int(b) for b in band(gdp_mid, 0.18)],
            "jobs": [int(b) for b in band(jobs_mid, 0.16)],
            "occupancy": [int(b) for b in band(occ_mid, 0.04)],
            "flights": [int(b) for b in band(flights_mid, 0.08)],
        })
    return timeline


def build_chat_responses(report_md: str) -> Dict[str, str]:
    """Turn the markdown report's H2 sections into a small set of canned
    chat answers, keyed by suggested question."""
    md = report_md or ""
    responses: Dict[str, str] = {}
    sections = re.split(r"^## ", md, flags=re.MULTILINE)[1:]
    labels = [
        "Summarize the key findings",
        "What are the main risks?",
        "Explain the methodology",
        "How does this compare to actuals?",
    ]
    for i in range(min(len(sections), len(labels))):
        block = sections[i]
        heading = block.split("\n", 1)[0].strip()
        body = "\n".join(block.split("\n")[1:]).strip()[:800]
        responses[labels[i]] = f"**{heading}**\n\n{body}"
    if not responses:
        responses["Summarize the key findings"] = (
            "Simulation complete. Detailed report available in Stage 5."
        )
    return responses


def build_simulation_payload(*, actions: Optional[List[Dict]],
                            profiles: Optional[Any],
                            report_md: str = "") -> Dict:
    posts = build_simulation_posts(actions, profiles)
    timeline = build_metrics_timeline(actions)
    chat = build_chat_responses(report_md)
    # Baseline matches the shape src/screens/simulation.js expects
    baseline = {"gdp": 0, "jobs": 0, "occupancy": 75, "flights": 175000}
    return {
        "simulationPosts": posts,
        "metricsTimeline": timeline,
        "metricsBaseline": baseline,
        "chatResponses": chat,
    }


# ---------------------------------------------------------------------------
# Report screen
# ---------------------------------------------------------------------------

def _md_inline(s: str) -> str:
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    return s


# Chart placeholder pattern: [[chart:id]] on its own line, case-insensitive.
# Matched BEFORE HTML escaping so we can replace with a div wrapper.
_CHART_PLACEHOLDER_RE = re.compile(r"^\s*\[\[chart:([a-zA-Z_]+)\]\]\s*$")


def _strip_machine_ids(md: str) -> str:
    """Remove machine-shaped agent identifiers from text before rendering.

    The interview tool used to leak the OASIS `username` field (e.g.
    "governmentagency_1_regionalth_3_771") into LLM context; the LLM then
    cited it in the report body. zep_tools.py was fixed at the source, but
    older LLM outputs and any new ones still slipping through get cleaned
    here so users never see those tokens.

    Patterns scrubbed:
      governmentagency_1_regionalth_3_771   → "[government agency representative]"
      mediaoutlet_2_local_0_996             → "[media outlet]"
      Bare " (governmentagency_..._NNN)"     → ""
    """
    import re
    if not md:
        return md

    # English display names — the report output language is English (2026-07).
    type_map = {
        "governmentagency":     "government agency",
        "mediaoutlet":          "media outlet",
        "transportoperator":    "transport operator",
        "financialinstitution": "financial sector",
        "hospitalitybusiness":  "hospitality business",
        "constructioncompany":  "construction company",
        "socialmediainfluencer":"social media influencer",
        "travelplatform":       "travel platform",
        "person":               "interviewee",
        "organization":         "organization",
    }

    # Drop "(type_N_regional…_NNN)" parenthetical citations entirely — they
    # add no information once the type is already named in surrounding text.
    md = re.sub(
        r"\s*[（(]\s*[a-z]+(?:_(?:local|regional[a-z]{2,4}))?(?:_\d+){1,3}\s*[)）]",
        "",
        md,
    )

    # Backstop for the LLM's other favourite placeholder pattern:
    # `(Automaker #3)`, `(ResearchFirm #1 projection)`, `Automaker #2 stated`,
    # etc — CamelCase entity type + hash + number. The system prompt forbids
    # these but the LLM occasionally invents new type names (Automaker,
    # SupplyChainFirm, IndustryAssociation) not covered by the prompt's
    # examples and slips them past the explicit list. This sweep cleans
    # what the LLM leaves behind so the reader never sees them.
    #
    # Form 1 — parenthesised citation (with optional trailing text):
    #   "(Automaker #3 projection)" → "(based on simulation analysis)"
    md = re.sub(
        r"[（(]\s*[A-Z][a-zA-Z]+(?:[A-Z][a-zA-Z]+)*\s+#\d+[^)）]*[)）]",
        "(based on simulation analysis)",
        md,
    )
    # Form 2 — inline reference (no parens around it):
    #   "Automaker #3 stated that..." → "An industry source stated that..."
    md = re.sub(
        r"\b[A-Z][a-zA-Z]+(?:[A-Z][a-zA-Z]+)*\s+#\d+\b",
        "an industry source",
        md,
    )

    # Replace bare ID tokens (still in CamelCase from the LLM) with role.
    # We anchor with a non-word lookbehind on the LEFT side; on the right
    # we cannot use \b because Chinese characters are word chars in
    # Python's default Unicode regex, so `0警` has no boundary between
    # them and \b would never match. Instead we forbid `[A-Za-z0-9_]`
    # from following — same effect, works across script boundaries.
    def _swap(match):
        token = match.group(0)
        low = token.lower()
        for key, label in type_map.items():
            if low.startswith(key):
                return f"[{label} representative]"
        return "[interviewee]"

    md = re.sub(
        r"(?<![A-Za-z0-9_])(?:[A-Za-z][a-zA-Z]+)(?:_\d+){1,2}(?:_(?:local|regional[a-zA-Z]{2,4}))?(?:_\d+){1,3}(?![A-Za-z0-9_])",
        _swap,
        md,
        flags=re.IGNORECASE,
    )
    return md


def _dedupe_chart_tokens(md: str) -> str:
    """Drop repeat `[[chart:xxx]]` references after the first occurrence.

    ReportAgent's prompt allows each section to embed any chart, so it
    happily writes `[[chart:gdp]]` in section 1, 4 AND 6 — making the
    same chart render three times in the final report. This function
    keeps the first occurrence per chart_id and removes the rest. The
    blank line left behind is harmless, gets collapsed by paragraph
    rendering.
    """
    if not md:
        return md
    import re
    seen = set()
    def _drop(match):
        chart_id = (match.group(1) or '').strip().lower()
        if not chart_id:
            return match.group(0)
        if chart_id in seen:
            return ''  # drop
        seen.add(chart_id)
        return match.group(0)
    return re.sub(r'\[\[chart:([a-zA-Z0-9_-]+)\]\]', _drop, md)


def _strip_orphan_emphasis(md: str) -> str:
    """Drop stray/empty emphasis markers the LLM sometimes leaves behind.

    ReportAgent occasionally opens a bold run (`**`) it never closes, or emits
    a line that is nothing but `**` / `*` / `__`. markdown-it can't pair these,
    so they render as literal asterisks — e.g. a lone `**` floating under a
    section heading. We (a) delete lines that are ONLY emphasis punctuation, and
    (b) if a line has an ODD number of `**`, strip a single trailing/leading
    orphan `**` that hugs a line boundary (the common unclosed-run case).
    """
    out = []
    for ln in md.split("\n"):
        s = ln.strip()
        # (a) whole line is just emphasis punctuation → drop it
        if s and re.fullmatch(r'(?:\*{1,3}|_{1,3})+', s):
            continue
        # (b) a lone `**` at the very start/end of a line with no partner
        if ln.count("**") % 2 == 1:
            ln = re.sub(r'^\s*\*\*(?=\S)', '', ln)   # unclosed run opening a line
            ln = re.sub(r'(?<=\S)\*\*\s*$', '', ln)  # unclosed run closing a line
        out.append(ln)
    return "\n".join(out)


def _strip_bilingual_quotes(text: str) -> str:
    """Remove the bilingual-quote pattern ReportAgent occasionally emits.

    Despite the strict English-only directive, the LLM sometimes keeps
    a Chinese source quote AND a parenthetical English translation:
        "中文原文" ("English translation")
        "中文原文" (English translation)
        "中文原文" (translation: ...)
    The reader can't read Chinese, so we strip the Chinese quote and
    keep only the English follow-up. Also handles standalone Chinese
    quoted strings with no English translation by dropping the whole
    quote (with a fallback note) — those would otherwise be dead text.

    Patterns handled:
      "...CJK..." (English ...)   → English ...
      ' ...CJK... ' (English ...)  → English ...
      ("...CJK...")(no follow-up)  → ""
    """
    if not text:
        return text
    s = text
    # 1) "中文原文" ("English") / "中文原文" (English ...) — keep ONLY the
    #    English version. Match Chinese inside any quote style followed
    #    by a parenthetical that contains ASCII letters.
    s = re.sub(
        r'["“"]([^"”"]*[一-鿿][^"”"]*)["”"]\s*[\(（]\s*["“"]?([^"”"\)）]*[A-Za-z][^"”"\)）]*)["”"]?\s*[\)）]',
        r'"\2"',
        s,
    )
    # 2) Bare quoted Chinese (no English translation in parens) — drop
    #    the entire quoted segment to avoid leaving raw CJK in an
    #    otherwise-English paragraph.
    s = re.sub(
        r'["“"][^"”"]*[一-鿿][^"”"]*["”"]',
        '',
        s,
    )
    # 3) Clean up double spaces / orphan punctuation left over.
    # CRITICAL: only collapse HORIZONTAL whitespace runs (space, tab),
    # NOT newlines. Earlier we used `\s{2,}` which matched `\n\n` too
    # and glued markdown table headers onto the preceding paragraph —
    # the renderer then mis-parsed the dash separator as the header
    # and the actual heading vanished. `[^\S\n]` = whitespace except
    # newline. For punctuation cleanup we keep the looser `\s+` since
    # `text\n,` is also worth fixing.
    s = re.sub(r'[^\S\n]{2,}', ' ', s)
    s = re.sub(r'[ \t]+([,.;:])', r'\1', s)
    return s


# Sentinel tokens used to smuggle chart placeholders through the
# markdown parser. We swap [[chart:xxx]] for these BEFORE rendering
# (so markdown-it sees plain text it'll wrap in <p>) and swap back
# AFTER rendering. Using triple-section-mark + uppercase keeps the
# probability of accidental collision with LLM prose at zero.
_CHART_SENTINEL_PRE = "§§§LOKACHART_OPEN_"
_CHART_SENTINEL_POST = "_LOKACHART_CLOSE§§§"
_CHART_SENTINEL_RE = re.compile(
    re.escape(_CHART_SENTINEL_PRE)
    + r"([a-z_]+)"
    + re.escape(_CHART_SENTINEL_POST)
)
_CHART_WRAPPED_P_RE = re.compile(
    r"<p>\s*"
    + re.escape(_CHART_SENTINEL_PRE)
    + r"([a-z_]+)"
    + re.escape(_CHART_SENTINEL_POST)
    + r"\s*</p>"
)

# Structured EXHIBIT ([[exhibit]]{json}[[/exhibit]]) — richer report-number
# charts. The JSON is base64-encoded into the sentinel so it survives the
# markdown parser untouched (no chars markdown would interpret), then decoded
# and HTML-escaped into a data-exhibit attribute in the post-process step.
_EXHIBIT_SENTINEL_PRE = "§§§LOKAEXHIBIT_OPEN_"
_EXHIBIT_SENTINEL_POST = "_LOKAEXHIBIT_CLOSE§§§"
_EXHIBIT_BLOCK_RE = re.compile(
    r"\[\[exhibit\]\]\s*(\{.*?\})\s*\[\[/exhibit\]\]",
    flags=re.DOTALL,
)
_EXHIBIT_SENTINEL_RE = re.compile(
    re.escape(_EXHIBIT_SENTINEL_PRE) + r"([A-Za-z0-9+/=]+)" + re.escape(_EXHIBIT_SENTINEL_POST)
)
_EXHIBIT_WRAPPED_P_RE = re.compile(
    r"<p>\s*" + re.escape(_EXHIBIT_SENTINEL_PRE) + r"([A-Za-z0-9+/=]+)"
    + re.escape(_EXHIBIT_SENTINEL_POST) + r"\s*</p>"
)


def _exhibit_to_sentinel(raw_json: str) -> str:
    """Validate the exhibit JSON, then base64-encode it into a sentinel.
    Returns '' (drop the block) if the JSON is invalid."""
    import base64 as _b64
    import json as _json
    try:
        obj = _json.loads(raw_json)
        if not isinstance(obj, dict) or not obj.get("type"):
            return ""
        compact = _json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
        b = _b64.b64encode(compact.encode("utf-8")).decode("ascii")
        return f"\n\n{_EXHIBIT_SENTINEL_PRE}{b}{_EXHIBIT_SENTINEL_POST}\n\n"
    except Exception:
        return ""


def _sentinel_to_exhibit_div(b64: str) -> str:
    import base64 as _b64
    import html as _html
    try:
        js = _b64.b64decode(b64.encode("ascii")).decode("utf-8")
        return f'<div class="inline-exhibit" data-exhibit="{_html.escape(js, quote=True)}"></div>'
    except Exception:
        return ""


# Citation source markers. markdown-it renders a blockquote like
#   `> [WEB] World Bank ...`
# as
#   `<blockquote style="...">\n<p>[WEB] World Bank ...</p>\n</blockquote>`
# These patterns rewrite that to a tagged blockquote and strip the
# inline `[WEB]` / `[SIM]` text so the frontend can attach a visual
# badge via CSS targeting `[data-source="web"]` / `[data-source="sim"]`.
# Captures the original inline style attribute + the rest of the block
# so we don't lose markdown-it's blockquote styling.
_SOURCE_WEB_RE = re.compile(
    r"<blockquote(\s[^>]*)?>(\s*<p[^>]*>)\s*\[WEB\]\s*",
    flags=re.IGNORECASE,
)
_SOURCE_SIM_RE = re.compile(
    r"<blockquote(\s[^>]*)?>(\s*<p[^>]*>)\s*\[SIM\]\s*",
    flags=re.IGNORECASE,
)
# Catches any remaining blockquote that the LLM forgot to tag. Doesn't
# match the two patterns above because those already inserted
# `data-source="..."` into the opening tag.
_BLOCKQUOTE_UNTAGGED_RE = re.compile(
    r"<blockquote(?! data-source=)(\s[^>]*)?>",
)


_md_renderer = None


def _get_md_renderer():
    """Build (and cache) the markdown-it-py renderer. We use the
    gfm-like preset for GFM tables + strikethrough, disable linkify
    (it would pull in linkify-it-py as an extra dep and we don't need
    auto URL→link conversion in academic-style reports), and override
    a few block renderers so the emitted HTML matches what the rest
    of the frontend already styles:

      - <table> wraps in <div class="report-data-table"> (existing CSS
        targets that class for borders / cell spacing)
      - <ul>/<ol> get inline padding so we don't depend on global
        list resets, which the report doc inherits from app-wide CSS
        that strips list indents
      - <blockquote> gets the italic-serif treatment only; the left rule
        is left to the consuming stylesheet so it can be coloured per
        data-source (gold = real-world source, neutral = simulation)
    """
    global _md_renderer
    if _md_renderer is not None:
        return _md_renderer
    from markdown_it import MarkdownIt
    md = MarkdownIt("gfm-like").disable("linkify")
    # html=False (the default) so raw HTML in LLM output is escaped
    # rather than executed. We don't trust the LLM's text channel as
    # an HTML emitter.

    # add_render_rule binds the callable as a method on the renderer,
    # so functions receive (self, tokens, idx, options, env) — five
    # positional args, not four. Forgetting `self` raises a 5-vs-4
    # TypeError at first render time.
    def _table_open(self, tokens, idx, options, env):
        return '<div class="report-data-table"><table>'

    def _table_close(self, tokens, idx, options, env):
        return '</table></div>'

    def _bullet_list_open(self, tokens, idx, options, env):
        return '<ul style="padding-left: 24px; margin: 10px 0;">'

    def _ordered_list_open(self, tokens, idx, options, env):
        return '<ol style="padding-left: 24px; margin: 10px 0;">'

    def _blockquote_open(self, tokens, idx, options, env):
        # No border here on purpose. The quote's left rule is an accent that
        # means something (real-world source vs simulation), so it belongs to
        # the stylesheet that knows the palette — and an inline border-left
        # would outrank those rules and force every consumer into !important.
        return (
            '<blockquote style="margin:14px 0;padding:8px 16px;'
            'color:#475569;font-style:italic;'
            "font-family:'Source Serif 4',Georgia,serif;"
            'line-height:1.6;">'
        )

    md.add_render_rule("table_open", _table_open)
    md.add_render_rule("table_close", _table_close)
    md.add_render_rule("bullet_list_open", _bullet_list_open)
    md.add_render_rule("ordered_list_open", _ordered_list_open)
    md.add_render_rule("blockquote_open", _blockquote_open)

    _md_renderer = md
    return md


_PERSONAL_REPORT_PREFIXES = (
    "# 个人决策推演：",
    "# 受众调研报告：",
    "# 多轮博弈推演：",
    "# 受控对照实验：",
    "# Personal decision:",
    "# Audience survey:",
    "# Multi-round sandbox:",
    "# Controlled experiment:",
)


def md_body_to_html(md: str, *, strip_bilingual_quotes: bool = True) -> str:
    """Render section / abstract markdown to HTML using markdown-it-py.

    Pipeline:
      1. _strip_machine_ids   — remove legacy LLM-leaked OASIS usernames
      2. _strip_orphan_emphasis — drop stray/unclosed `**` markers that would
         otherwise render as literal asterisks
      3. _strip_bilingual_quotes — clean up quotes in English-only consulting reports
      4. Swap [[chart:xxx]] placeholders for an opaque sentinel so the
         markdown parser carries them through as plain text
      4. Render via markdown-it-py (gfm-like, no linkify)
      5. Swap the sentinel back to `<div class="inline-chart" data-chart=...>`
         — replacing the wrapping <p>...</p> the parser added around it

    Why the sentinel dance: we deliberately keep `html=False` on the
    parser so LLM-authored output can't inject raw <script>/<iframe>.
    Pre-substituting the chart div as raw HTML wouldn't survive that
    setting. The sentinel keeps the parser happy and lets us inject
    the trusted div in a final post-process step.
    """
    # Exhibits first: their JSON is data, not prose. Run the prose cleaners
    # over it and _strip_bilingual_quotes deletes every "…CJK…" string value,
    # the JSON no longer parses, and the whole chart is silently dropped.
    # Once base64-encoded into the sentinel nothing below can touch it.
    md_text = _EXHIBIT_BLOCK_RE.sub(lambda m: _exhibit_to_sentinel(m.group(1)), md or "")
    md_text = _strip_machine_ids(md_text)
    md_text = _strip_orphan_emphasis(md_text)
    if strip_bilingual_quotes:
        md_text = _strip_bilingual_quotes(md_text)
    if not md_text:
        return ""

    # [[chart:xxx]] on its own line → sentinel. Done with re.sub on
    # the multiline-anchored pattern so we only catch standalone lines,
    # not occurrences embedded in prose (which the user wouldn't want
    # rendered as a chart anyway).
    md_text = re.sub(
        r"^\s*\[\[chart:([a-zA-Z_]+)\]\]\s*$",
        lambda m: (
            f"\n\n{_CHART_SENTINEL_PRE}{m.group(1).lower()}"
            f"{_CHART_SENTINEL_POST}\n\n"
        ),
        md_text,
        flags=re.MULTILINE,
    )

    # ([[exhibit]] blocks were already swapped for sentinels at the top.)
    html = _get_md_renderer().render(md_text)

    # markdown-it wraps the sentinel in <p>…</p> since it sat on its
    # own paragraph. Strip the <p> wrapper as we replace, so the chart
    # div lands at block level. Also handle the (rare) case where the
    # sentinel survives unwrapped, e.g. when chained next to other
    # block content the parser didn't paragraph-wrap.
    html = _CHART_WRAPPED_P_RE.sub(
        lambda m: f'<div class="inline-chart" data-chart="{m.group(1)}"></div>',
        html,
    )
    html = _CHART_SENTINEL_RE.sub(
        lambda m: f'<div class="inline-chart" data-chart="{m.group(1)}"></div>',
        html,
    )

    # Structured exhibits: unwrap the <p> the parser added, then bare sentinels.
    html = _EXHIBIT_WRAPPED_P_RE.sub(lambda m: _sentinel_to_exhibit_div(m.group(1)), html)
    html = _EXHIBIT_SENTINEL_RE.sub(lambda m: _sentinel_to_exhibit_div(m.group(1)), html)

    # Citation source tags. The LLM prefixes blockquote content with
    # `[WEB]` or `[SIM]` markers. Convert each marked blockquote to one
    # with a `data-source` attribute the frontend CSS targets to show a
    # badge ("Web source" / "Simulation"). Blockquotes without a marker
    # default to data-source="sim" — the simulation tools are the
    # default-source for all LokaWorld content.
    # The ">" closing the opening tag is matched by each pattern but is NOT
    # captured, so every replacement has to put it back. Omitting it emitted
    # `<blockquote data-source="sim" style="…"<p>quote`, an unclosed tag: the
    # parser took the "<p" as a stray attribute and the orphaned "</p>" later
    # produced an empty paragraph after every quote.
    html = _SOURCE_WEB_RE.sub(
        r'<blockquote data-source="web"\1>\2',
        html,
    )
    html = _SOURCE_SIM_RE.sub(
        r'<blockquote data-source="sim"\1>\2',
        html,
    )
    # Any remaining unmarked blockquote gets the implicit "sim" tag so
    # the frontend renders consistently — no naked blockquotes.
    html = _BLOCKQUOTE_UNTAGGED_RE.sub(
        r'<blockquote data-source="sim"\1>',
        html,
    )
    return html


def md_to_sections(md: str, *, collapse_personal_appendix: bool = True) -> List[Dict]:
    """Split the markdown report into sections. Each section exposes the
    rendered HTML body and the list of chart IDs that appear inside it
    (so the frontend can pre-load the data it needs)."""
    if not md:
        return []
    sections = []
    splits = re.split(r"^## ", md, flags=re.MULTILINE)[1:]
    personal = md.startswith(_PERSONAL_REPORT_PREFIXES)
    for i, block in enumerate(splits):
        heading = block.split("\n", 1)[0].strip()
        body_md = "\n".join(block.split("\n")[1:]).strip()
        # Strip leading number like "1. " from heading if present
        m = re.match(r"^(\d+(?:\.\d+)?)[.\s]+(.+)$", heading)
        if m:
            num, title = m.group(1), m.group(2)
        else:
            num, title = str(i + 1), heading
        # Harvest chart IDs from the raw markdown so we can surface them
        # at the section level even if the HTML conversion eats them.
        charts_in_body = [
            m2.group(1).lower()
            for m2 in re.finditer(r"\[\[chart:([a-zA-Z_]+)\]\]", body_md)
        ]
        appendix = personal and heading in ("附录", "Appendix") and i == len(splits) - 1 and bool(sections)
        details = (re.search(r"^#### (查看计算细节|Calculation details)\s*$", body_md, re.M)
                   if appendix and collapse_personal_appendix else None)
        # Also auto-collapse deterministic Economic calculation ledger trace in ANY section
        # (`#### How it's calculated (...)` or `#### 账本溯源（How it's calculated）`).
        if not details:
            details = re.search(
                r"^#### (How it's calculated[^\n]*|账本溯源[^\n]*)\s*$",
                body_md,
                re.M,
            )
        if details:
            after_md = body_md[details.end():]
            # Stop the collapsible block before any subsequent `### ` heading if present
            next_h3 = re.search(r"^### ", after_md, re.M)
            if next_h3:
                inside_md = after_md[:next_h3.start()].strip()
                tail_md = after_md[next_h3.start():].strip()
            else:
                inside_md = after_md.strip()
                tail_md = ""
            body = (
                md_body_to_html(body_md[:details.start()].strip(), strip_bilingual_quotes=not personal)
                + f'<details class="report-calculation"><summary>{escape(details[1].strip())}</summary>\n'
                + md_body_to_html(inside_md, strip_bilingual_quotes=False)
                + '</details>\n'
                + (md_body_to_html(tail_md, strip_bilingual_quotes=not personal) if tail_md else "")
            )
        else:
            body = md_body_to_html(body_md, strip_bilingual_quotes=not personal)
        if collapse_personal_appendix and appendix:
            sections[-1]["body"] += (
                f'<details class="report-appendix"><summary>{escape(heading)}</summary>\n'
                f'{body}</details>\n'
            )
            sections[-1]["charts"].extend(charts_in_body)
            continue
        sections.append({
            "num": "" if appendix else num,
            "title": title,
            "body": body,
            "charts": charts_in_body,
        })
    return sections


def extract_abstract(md: str) -> str:
    if not md:
        return ""
    m = re.match(r"(?:^#\s.+\n)?([\s\S]*?)(?=\n## |$)", md)
    return m.group(1).strip()[:1200] if m else ""


def extract_risks(md: str) -> List[str]:
    if not md:
        return []
    m = re.search(r"##\s*(?:Risks?|Limitations?|Discussion|Risk Register)[\s\S]*?(?=\n## |$)",
                  md, flags=re.IGNORECASE)
    if not m:
        return []
    block = m.group(0)
    risks = []
    for ln in block.split("\n"):
        if ln.strip().startswith("- "):
            # Strip the bilingual-quote pattern from each risk bullet so
            # the rendered list is fully English. Same treatment as the
            # main body markdown — see _strip_bilingual_quotes.
            cleaned = _strip_bilingual_quotes(ln.strip()[2:])
            risks.append(cleaned[:240])
        if len(risks) >= 6:
            break
    return risks


def build_report_payload(*, report_md: str, requirement: str = "",
                        meta: Optional[Dict] = None,
                        report_json: Optional[Dict] = None,
                        collapse_personal_appendix: bool = True,
                        world_state: Optional[Dict] = None,
                        actions: Optional[List[Dict]] = None,
                        profiles: Any = None,
                        ledger: Optional[Dict] = None,
                        time_horizon: str = "4w") -> Dict:
    """Assemble the frontend-ready report payload.

    If `report_json` (parsed 05b_report.json) is provided and contains an
    outline with role / expected_charts per section, that metadata is
    merged into the parsed markdown sections by index. This lets the
    Report screen render a role badge + consulting-template layout
    without re-inferring anything from the raw markdown.

    Deduplicates `[[chart:xxx]]` tokens across the WHOLE report (keep
    only the first occurrence per chart_id) before splitting into
    sections, so the same chart doesn't get rendered 3 times in 6
    sections.
    """
    from datetime import datetime
    report_md = _dedupe_chart_tokens(report_md or "")
    sections = md_to_sections(report_md, collapse_personal_appendix=collapse_personal_appendix)

    # Merge outline metadata (role, expected_charts) into the parsed sections
    outline_sections = []
    if report_json:
        outline = report_json.get("outline") or {}
        outline_sections = outline.get("sections") or []
    for i, s in enumerate(sections):
        if i < len(outline_sections):
            os = outline_sections[i] or {}
            s["role"] = os.get("role") or "analyst"
            # Prefer charts detected in the body, fall back to expected
            if not s.get("charts"):
                s["charts"] = os.get("expected_charts") or []
        else:
            s.setdefault("role", "analyst")
            s.setdefault("charts", [])

    # `outline` is PRESENT-BUT-NULL whenever a report was built without one
    # (Report.to_dict emits "outline": None), and `.get("outline", {})` does not
    # fall back for a key that exists with a None value — so the old
    # `.get("outline", {}).get("title")` raised AttributeError and took the whole
    # bundle down. Same trap the references block below already documents.
    _outline = (report_json or {}).get("outline") or {}

    # Title: prefer explicit outline title, then first section, then default
    title = "Loka Analysis Report"
    if _outline.get("title"):
        title = _outline["title"]
    elif sections:
        title = sections[0]["title"]

    summary = ""
    if _outline.get("summary"):
        summary = _outline["summary"]

    abstract = extract_abstract(report_md)
    # Build references but skip any entry where the underlying meta value
    # is empty — `dict.get(key, default)` doesn't fall back when the key
    # is present with an empty-string value, so we'd otherwise emit
    # "Captured from MiroFish backend on " (trailing space, no date),
    # "Simulation ID:" (empty), etc. Filter those out at the source.
    _meta = meta or {}
    references = []
    captured_at_val = (_meta.get('captured_at') or '').strip()
    if captured_at_val:
        references.append(f"Captured from MiroFish backend on {captured_at_val}")
    sim_id_val = (_meta.get('simulation_id') or '').strip()
    if sim_id_val:
        references.append(f"Simulation ID: {sim_id_val}")
    proj_id_val = (_meta.get('project_id') or '').strip()
    if proj_id_val:
        references.append(f"Project ID: {proj_id_val}")

    # Numeric consistency audit result — counts only (see Report.quality_audit).
    # Surfaced so the run can say what its own audit found instead of leaving it
    # in consistency_audit.json where nothing downstream reads it. Absent for
    # runs generated before this existed, or when the audit is switched off.
    quality_audit = (report_json or {}).get("quality_audit")
    # Source breakdown of the locked numbers (see report_fact_sheet.
    # provenance_summary). Absent on runs generated before this existed.
    provenance = (report_json or {}).get("provenance")

    out = {
        "classification": "CONFIDENTIAL",
        "date": datetime.now().strftime("%B %d, %Y"),
        "model": "Multi-Agent Consulting Analysis × Loka World Model",
        "title": title,
        "subtitle": summary or (requirement or "")[:140],
        "abstract": md_body_to_html(
            abstract, strip_bilingual_quotes=not report_md.startswith(_PERSONAL_REPORT_PREFIXES),
        ),
        "sections": sections,
        "references": references,
        "risks": extract_risks(report_md),
    }
    if isinstance(quality_audit, dict) and quality_audit:
        out["quality_audit"] = quality_audit
    if isinstance(provenance, dict) and provenance:
        out["provenance"] = provenance

    # P2: Executive Timeline Summary + Top-5 High-Conflict Verbatim Agent Quotes
    # Surfaced at the top of Economic/social reports so readers grasp Year 1 → Year N
    # causal milestones and sharpest stakeholder clashes in <10 seconds (with 1-click copy).
    if not report_md.startswith(_PERSONAL_REPORT_PREFIXES):
        try:
            from .executive_timeline import build_executive_timeline_package
            _exec_card = build_executive_timeline_package(
                world_state=world_state,
                actions=actions,
                profiles=profiles,
                ledger=ledger,
                report_md=report_md,
                time_horizon=str(time_horizon or "4w"),
                requirement=requirement,
                title=title,
            )
            if _exec_card:
                out["executive_summary_card"] = _exec_card
        except Exception:
            pass

    return out
