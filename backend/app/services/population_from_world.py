"""
population_from_world.py — World → Population (organization-first).

Given a world model from world_builder, turn its NODES into agents. The point:
an agent is never a free-floating persona — it is a MEMBER of an institution /
group, carrying that node's objective, authority, influence, and — critically —
an information boundary (what it can and cannot know) plus who it listens to
(its upstream nodes on the influence graph). That is what keeps the simulation
from becoming 500 GPTs free-associating: every agent is playing a bounded
social role, not chatting.

Channel nodes (transmission variables like 汇率 / 美元指数) are NOT populated —
they carry effects along edges, they don't act. They only shape `listens_to`.

Each agent seed:
    {
      "id", "name",
      "node_id", "institution", "kind", "category",
      "role",
      "objective":   what this agent is trying to achieve,
      "constraint":  what limits it,
      "authority":   1-5 (formal power — inherited from node),
      "influence":   1-5 (sway over the outcome — inherited from node),
      "knowledge":   1-5 (how much of the macro picture it can reason about),
      "activity_level": 0..1  (influence → how often it acts in the sim),
      "information_boundary": one line — what it knows / doesn't,
      "listens_to":  [upstream node NAMES it reacts to, along the influence graph]
    }

These seeds feed the existing profile/simulation-config path; the new fields
(activity_level, information_boundary, listens_to) are what make the world drive
the sim without touching OASIS internals.
"""

from __future__ import annotations

import bisect
import json
import math
import re
import logging
import zlib
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# Schema of record for how a persona was produced. Imported defensively so this
# module still works when loaded outside the package (scripts / tests).
try:
    from .population_models import Provenance  # type: ignore
except ImportError:  # pragma: no cover - standalone import path
    try:
        from population_models import Provenance  # type: ignore
    except ImportError:
        Provenance = None  # type: ignore

# Marker used wherever a demographic came from LLM-designed marginals rather
# than a real sampled record. It must survive all the way into the report so a
# reader can tell an estimate from an observation.
LLM_ESTIMATED = "LLM_ESTIMATED"

# Must match scripts/build_pums_layer.py — the packed pool's cell encoding.
_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
_NULL_CHAR = "-"

# How many agents a node gets, relative to others of its kind. Institutions are
# a handful of named decision-makers; the public is many. Channels get none.
_KIND_WEIGHT = {"institution": 1.0, "group": 2.0, "public": 4.0, "channel": 0.0}
_KIND_MIN = {"institution": 2, "group": 2, "public": 3}

# FALLBACK role ladders, used only when the world model gave a node no `seats`.
#
# These are cycled to fill a node's slots so an institution reads as an org
# (decider + researcher + executor + voice) rather than four clones. They are
# also, unavoidably, a generic Western org chart — and measured across 10
# shipped runs they covered 826 of 938 agents (88%), which is how an Indonesian
# hospital-reimbursement simulation ended up staffed with "Marketing & Sales"
# and "Retail Participant" seats. A marketing seat decides nothing about an
# INA-CBG tariff.
#
# The real seats now come from the world model, which knows the institution,
# the country and the topic (see world_builder's `seats` field). This table is
# what remains when that is missing — keep it, but every agent drawn from it is
# counted and logged, because a high fallback rate means the world build is the
# thing to fix.
#
# English labels — the product's output language is English-only; the old
# Chinese ladder surfaced verbatim on every non-refined persona card
# (决策层(副职) under "Singapore Changi Airport").
_ROLE_LADDER = {
    "institution": ["Deputy Director", "Research & Policy", "Operations Lead", "Spokesperson"],
    "group": ["Executive / Lead", "Frontline Operations", "Finance & Risk", "Marketing & Sales"],
    "public": ["Individual", "Affected Household", "Retail Participant", "Industry Worker"],
}

# Flattened, for counting how much of a population came from the fallback.
_GENERIC_ROLES = frozenset(r for rs in _ROLE_LADDER.values() for r in rs)


def generic_role_share(agents: List[Dict[str, Any]]) -> float:
    """Fraction of agents whose job title is generic org-chart filler.

    The number to watch after a run: measured across 10 shipped runs before the
    world model supplied seats, it was 826/938 = 88%.
    """
    rows = [a for a in (agents or []) if isinstance(a, dict)]
    if not rows:
        return 0.0
    # `role` on a population record, `profession` on a generated profile —
    # the same value under two names at two layers.
    n = sum(1 for a in rows
            if str(a.get("role") or a.get("profession") or "") in _GENERIC_ROLES)
    return n / len(rows)

# Deterministic demographic texture (2026-07): world-derived members also get
# a plausible age (seniority-banded, stable per agent — same seed → same age
# on regeneration) and a country inferred from the world model. Display /
# persona texture only — none of it feeds simulation logic, and no LLM call.
_AGE_BANDS = (
    (("director", "chief", "executive", "lead", "head", "secretary", "deputy"), (44, 58)),
    (("spokesperson", "communication"), (35, 50)),
    (("research", "policy", "economist", "analyst", "finance", "risk"), (30, 45)),
    (("operations", "frontline", "marketing", "sales", "coordinator"), (26, 40)),
)
_PUBLIC_AGE_BAND = (22, 64)


def _age_for(seed_key: str, role: str, kind: str) -> int:
    """Fallback age from seniority alone — used ONLY when the agent has no
    sampled age band (institutions/groups, or a population with no age
    dimension). Note _PUBLIC_AGE_BAND caps at 64, so retirees can never appear
    here; that is exactly why a sampled band must win over this."""
    lo, hi = _PUBLIC_AGE_BAND if kind == "public" else (32, 55)
    r = (role or "").lower()
    for keys, band in _AGE_BANDS:
        if any(k in r for k in keys):
            lo, hi = band
            break
    h = zlib.crc32(seed_key.encode("utf-8"))
    return lo + (h % (hi - lo + 1))


# An age dimension can be named 'age', 'age_band', 'Age Group', 'age_bracket'…
# Word-boundary match so 'wage'/'average' never count as age dimensions.
_AGE_DIM_RE = re.compile(r"\bage\b")
_BAND_RANGE_RE = re.compile(r"(\d+)\s*(?:-|–|—|to)\s*(\d+)")
_BAND_OPEN_RE = re.compile(r"(\d+)\s*\+")
_BAND_UNDER_RE = re.compile(r"under\s*(\d+)", re.IGNORECASE)


def _segment_age_band(seg: Dict[str, str]) -> Optional[str]:
    """The sampled age band in a segment, whatever the dimension is called."""
    for k, v in (seg or {}).items():
        if _AGE_DIM_RE.search(str(k).replace("_", " ").lower()):
            return str(v)
    return None


def _age_from_band(band: str, seed_key: str) -> Optional[int]:
    """Turn a sampled age band into a concrete age, deterministically and
    WITHIN the band — so agent['age'] can never contradict the band shown in
    the persona prompt. Handles '25-34', '85+', 'Under 5'."""
    if not band:
        return None
    m = _BAND_RANGE_RE.search(band)
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
    elif _BAND_OPEN_RE.search(band):
        lo = int(_BAND_OPEN_RE.search(band).group(1))   # '85+' → 85..95
        hi = lo + 10
    elif _BAND_UNDER_RE.search(band):
        lo, hi = 0, max(0, int(_BAND_UNDER_RE.search(band).group(1)) - 1)
    else:
        return None
    if hi < lo:
        lo, hi = hi, lo
    return lo + (zlib.crc32(f"{seed_key}#age".encode("utf-8")) % (hi - lo + 1))


# Nodes that clearly span borders keep an empty country (honest unknown)
# rather than inheriting the topic's home country.
_GLOBAL_HINTS = ("international", "global", "foreign", "overseas",
                 "cross-border", "by origin")


def _country_for(node: Dict[str, Any], world: Dict[str, Any]) -> str:
    nm = str(node.get("name", "")).lower()
    if node.get("category") == "international" or any(k in nm for k in _GLOBAL_HINTS):
        return ""
    countries = world.get("countries") or []
    return str(countries[0]).strip() if countries else ""


def _clamp(x: int, lo: int = 1, hi: int = 5) -> int:
    return max(lo, min(hi, int(round(x))))


def _knowledge_for(node: Dict[str, Any]) -> int:
    # Deciders see the macro picture; the public sees mostly its own wallet.
    return _clamp(round((node.get("authority", 3) + node.get("influence", 3)) / 2))


def _info_boundary(node: Dict[str, Any], knowledge: int) -> str:
    kind = node.get("kind")
    if kind == "institution" and node.get("authority", 0) >= 4:
        return ("Sees the macro and policy picture plus internal departmental "
                "data; judges from institutional mandate and systemic stability.")
    if kind == "institution":
        return ("Knows their own institution's business and its industry's data; "
                "no visibility into higher authorities' internal intentions.")
    if kind == "group":
        return ("Familiar with their own industry's orders/costs/financing; no "
                "insight into central-bank internals or macro jargon.")
    if kind == "public":
        return ("Only knows what directly affects them (wages, mortgage, prices, "
                "personal investments); no grasp of macro policy detail and no "
                "access to official forward guidance.")
    return "Knows the information directly relevant to their own role."


def _objective_constraint(node: Dict[str, Any]) -> tuple:
    role = (node.get("role") or "").strip()
    name = node.get("name", "")
    kind = node.get("kind")
    obj = role or f"Protect {name}'s core interests on this topic"
    if kind == "institution" and node.get("authority", 0) >= 4:
        con = "Achieve policy objectives while avoiding systemic risks and side effects."
    elif kind == "institution":
        con = "Execute within superiors' policy constraints while controlling own risk exposure."
    elif kind == "group":
        con = "Sustain operations and cash flow under cost, competition and policy shifts."
    elif kind == "public":
        con = "Personal financial security under income and debt (e.g. mortgage) constraints."
    else:
        con = "Limited by their own resources and information."
    return obj, con


def _upstream_names(node_id: str, nodes_by_id: Dict[str, Dict], edges: List[Dict]) -> List[str]:
    """Names of the nodes that feed INTO this node — who this agent reacts to.

    Channel nodes are traversed THROUGH, not listed. A channel is a transmission
    variable ("Inflation Expectations", "Fuel Price Channel") and carries no
    agents, so naming it as an upstream gives the agent nobody to react to.
    Measured on a shipped run: 84 of 296 listens_to entries (28%) pointed at a
    node with zero agents, and the public node's upstreams resolved to 53 of 205
    agents — the `Fed → Inflation Expectations → Households` path was dead
    because the middle hop is unpopulated. Walking through the channel to the
    actors behind it is what that edge was drawn to express.

    Channels still shape the result: they decide WHICH actors end up upstream.
    """
    seen_nodes = {node_id}
    ups: List[str] = []

    def _walk(target: str, depth: int) -> None:
        if depth > 4:                      # cycle/really long chain guard
            return
        for e in edges:
            if e.get("to") != target:
                continue
            src_id = e.get("from")
            if not src_id or src_id in seen_nodes:
                continue
            seen_nodes.add(src_id)
            src = nodes_by_id.get(src_id)
            if not src:
                continue
            if src.get("kind") == "channel":
                _walk(src_id, depth + 1)   # transparent: keep going upstream
            elif src["name"] not in ups:
                ups.append(src["name"])

    _walk(node_id, 0)
    return ups[:5]


def _is_external_ecosystem_node(node: Dict[str, Any]) -> bool:
    """Identify external ecosystem / challenger / affected-public nodes (P1-2)."""
    if not isinstance(node, dict) or node.get("kind") == "channel":
        return False
    tier = str(node.get("ecosystem_tier") or "").strip().lower()
    if tier == "external":
        return True
    if tier == "incumbent":
        return False
    if node.get("kind") == "public":
        return True
    if int(node.get("authority") or 3) <= 2 and node.get("category") in ("market", "academic", "media", "public"):
        return True
    return False


def _allocate(
    nodes: List[Dict],
    target_count: int,
    *,
    min_external_share: float = 0.33,
) -> Dict[str, int]:
    """Distribute target_count agents across (non-channel) nodes by kind weight,
    with a per-kind minimum AND P1-2 anti-echo-chamber balancing guaranteeing
    at least ~33% (30%-40% target band) of seats go to external ecosystem nodes
    whenever both incumbent and external nodes exist."""
    actors = [n for n in nodes if n.get("kind") != "channel"]
    if not actors:
        return {}
    weights = {n["id"]: _KIND_WEIGHT.get(n.get("kind"), 1.0) for n in actors}
    total_w = sum(weights.values()) or 1.0
    alloc: Dict[str, int] = {}
    for n in actors:
        share = target_count * weights[n["id"]] / total_w
        alloc[n["id"]] = max(_KIND_MIN.get(n.get("kind"), 2), int(round(share)))

    # P1-2 Anti-Echo-Chamber seat rebalancing: if external ecosystem nodes exist
    # alongside incumbent nodes, enforce at least `min_external_share` of total
    # seats for external voices so debates do not collapse into an internal echo.
    ext_nodes = [n for n in actors if _is_external_ecosystem_node(n)]
    inc_nodes = [n for n in actors if not _is_external_ecosystem_node(n)]
    if ext_nodes and inc_nodes:
        total_seats = sum(alloc.values())
        ext_seats = sum(alloc[n["id"]] for n in ext_nodes)
        desired_ext = int(math.ceil(total_seats * min_external_share))
        if ext_seats < desired_ext:
            deficit = desired_ext - ext_seats
            # First redistribute surplus above per-kind floor from incumbent nodes
            inc_sorted = sorted(inc_nodes, key=lambda n: alloc[n["id"]], reverse=True)
            taken = 0
            while taken < deficit:
                progressed = False
                for n in inc_sorted:
                    floor = _KIND_MIN.get(n.get("kind"), 2)
                    if alloc[n["id"]] > floor and taken < deficit:
                        alloc[n["id"]] -= 1
                        taken += 1
                        progressed = True
                if not progressed:
                    break
            # Distribute full deficit across external nodes proportionally
            ext_sorted = sorted(ext_nodes, key=lambda n: n.get("influence", 3), reverse=True)
            for i in range(deficit):
                nid = ext_sorted[i % len(ext_sorted)]["id"]
                alloc[nid] += 1
            logger.info(
                f"population _allocate: rebalanced external ecosystem seats "
                f"{ext_seats} -> {sum(alloc[n['id']] for n in ext_nodes)}/{sum(alloc.values())} "
                f"({sum(alloc[n['id']] for n in ext_nodes) / max(1, sum(alloc.values())):.0%})"
            )

    return alloc


def ecosystem_share_stats(
    agents: List[Dict[str, Any]],
    world: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Audit what share of generated agents belong to the external ecosystem."""
    nodes_by_id = {n["id"]: n for n in ((world or {}).get("nodes") or []) if isinstance(n, dict) and n.get("id")}
    total = len(agents or [])
    ext = 0
    for a in (agents or []):
        node = nodes_by_id.get(a.get("node_id"))
        if node is not None:
            if _is_external_ecosystem_node(node):
                ext += 1
        elif a.get("kind") == "public" or int(a.get("authority") or 3) <= 2:
            ext += 1
    return {
        "total_agents": total,
        "external_agents": ext,
        "incumbent_agents": max(0, total - ext),
        "external_share": round(ext / float(total), 3) if total else 0.0,
    }


def _refine_institution_roles(world: Dict[str, Any], agents: List[Dict[str, Any]],
                              complete_fn=None, min_authority: int = 4) -> None:
    """For the DECISION-CORE institutions (authority ≥ min_authority), replace the
    generic role ladder with realistic, institution- and topic-specific job titles
    via ONE batched LLM call (e.g. 中国人民银行 → 副行长 / 货币政策司司长 / 研究局
    局长 / 新闻发言人). Everything else keeps the deterministic ladder. Any failure
    is a silent no-op — the ladder titles already assigned stand. Rewrites each
    affected agent's `role` and `name` in place."""
    nodes_by_id = {n["id"]: n for n in (world.get("nodes") or [])}
    by_node: Dict[str, List[Dict[str, Any]]] = {}
    for a in agents:
        n = nodes_by_id.get(a.get("node_id"))
        if n and n.get("kind") == "institution" and n.get("authority", 0) >= min_authority:
            by_node.setdefault(a["node_id"], []).append(a)
    if not by_node:
        return
    if complete_fn is None:
        try:
            from .llm_adapter import complete as complete_fn  # type: ignore
        except Exception:  # noqa: BLE001
            return
    topic = world.get("topic") or ""
    spec = [{"institution": nodes_by_id[nid]["name"],
             "role": nodes_by_id[nid].get("role", ""),
             "count": len(ags)} for nid, ags in by_node.items()]
    sys = (
        "You assign realistic internal JOB TITLES to the people an institution "
        "would field on a given topic. Return ONLY a JSON object mapping each "
        "institution name to an array of EXACTLY `count` concise, real position "
        "titles, IN ENGLISH (the product's output language — translate local "
        "titles), ordered senior→junior and "
        "spanning decision / policy-research / execution / spokesperson where it "
        "makes sense. No duplicates, titles only (no personal names)."
    )
    user = (f"Topic: {topic}\nInstitutions:\n"
            + json.dumps(spec, ensure_ascii=False)
            + "\nOutput ONLY the JSON object {institution: [titles...]}.")
    try:
        raw = complete_fn(sys, user) or ""
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        mapping = json.loads(m.group(0)) if m else {}
    except Exception as e:  # noqa: BLE001
        logger.warning(f"role refine skipped: {e}")
        return
    if not isinstance(mapping, dict):
        return
    refined = 0
    for nid, ags in by_node.items():
        inst = nodes_by_id[nid]["name"]
        titles = mapping.get(inst) or mapping.get(str(inst).strip())
        if not isinstance(titles, list):
            continue
        for i, a in enumerate(ags):
            if i < len(titles) and titles[i]:
                t = str(titles[i]).strip()[:40]
                a["role"] = t
                a["name"] = f"{inst}·{t}"
        refined += 1
    if refined:
        logger.info(f"refined real job titles for {refined} decision-core institutions")


def _build_sampler(population: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Prepare a weighted record pool for O(log n) draws.

    `population` is the vendored population pack for this topic:
        {"source_id": "us_pums_2023",
         "dims": ["age","sex","education","income","region"],
         "records": [{"w": 142.7, "v": ["35-44","F","Bachelor","$50-75k","Midwest"]}, …]}

    Each record is ONE real sampled person, so drawing a whole record preserves
    the joint distribution (age×income×education correlations) that per-dimension
    marginal draws destroy. Weights are the source's sampling weights, so a
    weight-proportional draw is self-weighting for simple aggregates.
    """
    if not isinstance(population, dict):
        return None
    dims = [str(d) for d in (population.get("dims") or [])]
    if not dims:
        return None
    base = {"dims": dims,
            "tier": str(population.get("tier") or "deep"),
            "source_id": str(population.get("source_id") or "population")}

    # Codes packed one character per cell (see scripts/build_pums_layer.py).
    # Rows are addressed by index and never materialised as Python objects,
    # which is what lets a ten-million-person pool cost ~170 MB instead of the
    # ~9 GB the same records would take as dicts.
    if population.get("format") == "packed_v2":
        # One string per column. Cell (row, col) is cols[col][row].
        n = int(population.get("n") or 0)
        data = population.get("column_data") or {}
        cols = [data.get(d) or "" for d in dims]
        if n <= 0 or any(len(c) < n for c in cols):
            return None
        base.update({"cols": cols, "codes": population.get("codes") or [],
                     "rows": None, "n": n, "uniform": True, "total": float(n)})
        return base

    if population.get("format") == "packed_v1":
        # Row-major: cell (row, col) is packed[row * len(dims) + col].
        n = int(population.get("n") or 0)
        packed = population.get("packed") or ""
        if n <= 0 or len(packed) < n * len(dims):
            return None
        base.update({"packed": packed, "codes": population.get("codes") or [],
                     "rows": None, "n": n, "uniform": True, "total": float(n)})
        return base

    recs = population.get("records") or []
    if not recs:
        return None
    cum: List[float] = []
    total = 0.0
    for r in recs:
        try:
            w = float(r.get("w", 1.0))
        except (TypeError, ValueError):
            w = 1.0
        total += max(w, 0.0)
        cum.append(total)
    if total <= 0:
        return None
    base.update({"records": recs, "cum": cum, "total": total,
                 "rows": None, "n": len(recs), "uniform": False})
    return base


def _row_count(sampler: Dict[str, Any]) -> int:
    rows = sampler.get("rows")
    return len(rows) if rows is not None else int(sampler.get("n") or 0)


def _abs_row(sampler: Dict[str, Any], i: int) -> int:
    """Position i within this (possibly filtered) sampler → absolute row."""
    rows = sampler.get("rows")
    return rows[i] if rows is not None else i


def _cell(sampler: Dict[str, Any], row: int, col: int) -> Optional[str]:
    """One decoded value, addressed by absolute row and column."""
    ch: Optional[str] = None
    if sampler.get("cols") is not None:
        ch = sampler["cols"][col][row]
    elif sampler.get("packed") is not None:
        ch = sampler["packed"][row * len(sampler["dims"]) + col]
    if ch is not None:
        if ch == _NULL_CHAR:
            return None
        idx = _ALPHABET.find(ch)
        column = sampler["codes"][col]
        return column[idx] if 0 <= idx < len(column) else None
    values = sampler["records"][row].get("v") or []
    v = values[col] if col < len(values) else None
    return None if v is None else str(v)


def _row_weight(sampler: Dict[str, Any], row: int) -> float:
    if sampler.get("uniform"):
        return 1.0
    try:
        return max(float(sampler["records"][row].get("w", 1.0)), 0.0)
    except (TypeError, ValueError):
        return 1.0


def _distinct(sampler: Dict[str, Any], col: int) -> set:
    """Every value a column can take. Free for a packed pool — that is exactly
    what its codebook is — and capped for the verbose one, where it means a
    scan."""
    if sampler.get("codes"):
        return {v for v in sampler["codes"][col] if v is not None}
    out = set()
    for row in range(min(_row_count(sampler), 2000)):
        v = _cell(sampler, _abs_row(sampler, row), col)
        if v is not None:
            out.add(v)
    return out


def _segment_at(sampler: Dict[str, Any], row: int) -> Dict[str, str]:
    seg: Dict[str, str] = {}
    for col, dim in enumerate(sampler["dims"]):
        v = _cell(sampler, row, col)
        if v is not None:
            seg[dim] = v
    return seg


def _draw_record(sampler: Dict[str, Any], seed_key: str) -> Tuple[Dict[str, str], str]:
    """Draw ONE whole person from the record pool, weight-proportional and
    deterministic in seed_key. Returns (segment, provenance)."""
    n = _row_count(sampler)
    if n <= 0:
        return {}, ""
    u = (zlib.crc32(seed_key.encode("utf-8")) % 1000000) / 1000000.0
    if sampler.get("uniform"):
        i = min(int(u * n), n - 1)          # equal weights → direct index
    else:
        i = min(bisect.bisect_right(sampler["cum"], u * sampler["total"]), n - 1)
    row = _abs_row(sampler, i)
    return _segment_at(sampler, row), f"{sampler['source_id']}#{row}"


def _draw_from_marginals(marginals: Dict[str, Any], seed_key: str) -> Tuple[Dict[str, str], str]:
    """DEGRADED fallback used when no population pack covers this topic: one
    independent weighted pick per dimension from LLM-designed marginals.

    Known limitation — this does NOT preserve the joint distribution. Drawing
    age and income independently overstates rare combinations (a 22-year-old
    earning $200k+ comes out ~10x too often) and flattens every real
    correlation to zero. That is why the result is tagged LLM_ESTIMATED: the
    estimate must stay distinguishable from a sampled record downstream.
    """
    if not isinstance(marginals, dict) or not marginals:
        return {}, ""
    seg: Dict[str, str] = {}
    for dim, buckets in marginals.items():
        if not isinstance(buckets, dict) or not buckets:
            continue
        items = [(str(k), float(v)) for k, v in buckets.items()
                 if isinstance(v, (int, float)) and float(v) > 0]
        if not items:
            continue
        total = sum(w for _, w in items) or 1.0
        # deterministic point in [0,total) from (seed_key, dim)
        x = (zlib.crc32(f"{seed_key}#{dim}".encode("utf-8")) % 100000) / 100000.0 * total
        acc, pick = 0.0, items[-1][0]
        for label, w in items:
            acc += w
            if x < acc:
                pick = label
                break
        seg[str(dim)] = pick
    return seg, (LLM_ESTIMATED if seg else "")


def _sample_person(sampler: Optional[Dict[str, Any]],
                   marginals: Dict[str, Any],
                   seed_key: str) -> Tuple[Dict[str, str], str]:
    """Anchor one 'public' agent to a person.

    Three outcomes, best first:
      - full record pool → every dimension observed, joint intact;
      - PARTIAL pool (e.g. UN age x sex for a non-US country) → those
        dimensions observed, the rest topped up from estimated marginals;
      - no pool → all dimensions estimated.
    The provenance string always names which happened, so a partly anchored
    persona is never mistaken for a fully sourced one.
    """
    if not sampler:
        return _draw_from_marginals(marginals, seed_key)
    seg, prov = _draw_record(sampler, seed_key)
    return _topup(seg, prov, sampler, marginals, seed_key)


def _topup(seg: Dict[str, str], prov: str, sampler: Dict[str, Any],
           marginals: Dict[str, Any], seed_key: str) -> Tuple[Dict[str, str], str]:
    """Fill the dimensions a PARTIAL pool does not observe, from estimated
    marginals, and record that in the provenance.

    Only partial pools qualify. A deep pool already covers every dimension it
    claims, and merging estimates into it would contradict observed values:
    marginals name the same concepts differently ('gender' vs 'sex'), so an
    agent could end up sexed Male by the census and Female by the estimate.

    Called from BOTH draw paths — a node-constrained draw needs the top-up just
    as much as an unconstrained one, and omitting it there once silently
    stripped every estimated dimension from a whole run.
    """
    if not seg or sampler.get("tier") != "structural":
        return seg, prov
    extra = {d: b for d, b in (marginals or {}).items()
             if d not in seg and not _covers(d, seg)}
    if not extra:
        return seg, prov
    more, _ = _draw_from_marginals(extra, seed_key)
    if more:
        seg = {**seg, **more}
        prov = f"{prov}+{LLM_ESTIMATED}({','.join(sorted(more))})"
    return seg, prov


# Different names the model uses for a concept the pool may already own.
_DIM_SYNONYMS = {
    "sex": ("gender", "sex"),
    "age": ("age", "age_band", "age_group", "age_bracket", "agegroup"),
}


def _covers(dim: str, seg: Dict[str, str]) -> bool:
    """True when `seg` already carries this concept under another name."""
    key = re.sub(r"[^a-z]+", "_", str(dim).lower()).strip("_")
    for owned, names in _DIM_SYNONYMS.items():
        if owned in seg and key in names:
            return True
    return False


def _stratify(sampler: Optional[Dict[str, Any]],
              dim: Optional[str]) -> Optional[Dict[str, Any]]:
    """Index the record pool by one dimension → per-stratum rows + true shares.

    The dimension should be whatever the report breaks results down by
    (income, region, …): that is the axis whose subgroups need a usable
    denominator. Records missing the dimension are excluded from the strata
    (never bucketed as 'unknown'), so shares stay defined over known values.
    """
    if not sampler or not dim or dim not in sampler["dims"]:
        return None
    col = sampler["dims"].index(dim)
    buckets: Dict[str, Dict[str, Any]] = {}
    total = 0.0
    for i in range(_row_count(sampler)):
        row = _abs_row(sampler, i)
        val = _cell(sampler, row, col)
        if val is None:
            continue
        w = _row_weight(sampler, row)
        if w <= 0:
            continue
        b = buckets.setdefault(val, {"rows": [], "cum": [], "weight": 0.0})
        b["rows"].append(row)
        b["weight"] += w
        b["cum"].append(b["weight"])
        total += w
    if not buckets or total <= 0:
        return None
    for b in buckets.values():
        b["share"] = b["weight"] / total
    return {"dim": dim, "buckets": buckets}


def _allocate_strata(shares: Dict[str, float], total: int,
                     floor: int) -> Dict[str, int]:
    """Minimum allocation with proportional remainder.

    Pure proportional allocation starves thin strata — a group holding 13% of
    the population gets ~17 agents out of 150, and a proportion measured on 17
    people carries a +/-23pp confidence interval, which cannot support a
    reported number. Each stratum therefore gets at least `floor` slots, and
    the remainder is split in proportion to true population share. The
    resulting over-sampling is corrected by the weights from _stratum_weights,
    so aggregates stay unbiased.
    """
    keys = [k for k in shares if shares[k] > 0]
    if total <= 0 or not keys:
        return {}
    floor = max(0, min(floor, total // len(keys)))
    fixed: Dict[str, int] = {}
    free = list(keys)
    remaining = total
    while free and floor > 0:
        denom = sum(shares[k] for k in free) or 1.0
        under = [k for k in free if remaining * shares[k] / denom < floor]
        if not under:
            break
        for k in under:
            fixed[k] = floor
            free.remove(k)
            remaining -= floor
        if remaining <= 0:
            break
    # Largest-remainder rounding so the parts sum to exactly `total`.
    out = dict(fixed)
    if free and remaining > 0:
        denom = sum(shares[k] for k in free) or 1.0
        exact = {k: remaining * shares[k] / denom for k in free}
        for k in free:
            out[k] = int(exact[k])
        left = remaining - sum(out[k] for k in free)
        for k in sorted(free, key=lambda x: exact[x] - int(exact[x]),
                        reverse=True)[:max(left, 0)]:
            out[k] += 1
    return {k: v for k, v in out.items() if v > 0}


def _stratum_weights(shares: Dict[str, float], alloc: Dict[str, int],
                     total: int) -> Dict[str, float]:
    """Design weight per stratum: true share / sampled share.

    Post-stratification, the textbook form. An over-sampled stratum gets a
    weight below 1 and an under-sampled one above 1, so weighted aggregates
    reproduce the real population regardless of how slots were allocated.
    Mean weight is 1 by construction.
    """
    return {k: (shares[k] / (n / total)) if n and total else 1.0
            for k, n in alloc.items()}


def _stratum_plan(strat: Dict[str, Any], total: int,
                  floor: int) -> List[Any]:
    """A deterministic, interleaved sequence of stratum labels of length
    `total`. Interleaved so strata do not clump into whichever node happens to
    be filled first."""
    shares = {k: b["share"] for k, b in strat["buckets"].items()}
    alloc = _allocate_strata(shares, total, floor)
    if not alloc:
        return []
    weights = _stratum_weights(shares, alloc, total)
    # Deterministic interleave: walk strata by descending remaining count.
    left = dict(alloc)
    plan: List[Any] = []
    while len(plan) < sum(alloc.values()):
        for k in sorted(left, key=lambda x: (-left[x], x)):
            if left[k] > 0:
                plan.append((k, weights[k]))
                left[k] -= 1
    return plan


def _draw_in_stratum(sampler: Dict[str, Any], strat: Dict[str, Any],
                     label: str, seed_key: str) -> Tuple[Dict[str, str], str]:
    """Draw one whole record from within a single stratum, weight-proportional
    and deterministic. Keeps the joint distribution intact *within* the
    stratum — stratification changes how many we take from each group, never
    what a person in that group looks like."""
    b = strat["buckets"].get(label)
    if not b or not b["rows"]:
        return _draw_record(sampler, seed_key)
    span = b["weight"]
    x = (zlib.crc32(seed_key.encode("utf-8")) % 1000000) / 1000000.0 * span
    i = min(bisect.bisect_right(b["cum"], x), len(b["rows"]) - 1)
    row = b["rows"][i]
    return _segment_at(sampler, row), f"{sampler['source_id']}#{row}"


# Phrases a world model uses for a public node, mapped to the pack value they
# mean. Without this, a node called "High-Income Households" draws from the
# whole population and ends up holding someone earning $15k — the persona then
# contradicts the group it is supposed to represent, and the report quotes it
# as that group's voice.
_NODE_HINTS: Dict[str, Dict[str, str]] = {
    "income_group": {
        "low income": "Low", "low-income": "Low", "lower income": "Low",
        "poor": "Low", "poorest": "Low", "lowest income": "Low",
        "minimum wage": "Low", "minimum-wage": "Low", "working poor": "Low",
        "low wage": "Low", "low-wage": "Low", "lower-wage": "Low",
        "hourly workers": "Low", "entry-level": "Low", "tipped workers": "Low",
        "lower-middle": "Lower-middle", "lower middle": "Lower-middle",
        "middle income": "Middle", "middle-income": "Middle",
        "middle class": "Middle", "middle-class": "Middle",
        "upper income": "Upper", "high income": "Upper", "high-income": "Upper",
        "affluent": "Upper", "wealthy": "Upper", "richest": "Upper",
        "top earners": "Upper", "high earners": "Upper",
    },
    "age_group": {
        "young": "18-34", "youth": "18-34", "young adults": "18-34",
        "millennial": "18-34", "gen z": "18-34", "students": "18-34",
        "middle-aged": "35-54", "middle aged": "35-54",
        "older workers": "55-64", "pre-retirement": "55-64",
        "senior": "65+", "seniors": "65+", "elderly": "65+",
        "retiree": "65+", "retirees": "65+", "pensioner": "65+",
    },
    "employment_group": {
        "unemployed": "Unemployed", "jobless": "Unemployed",
        "job seekers": "Unemployed",
        "workers": "Employed", "employees": "Employed", "employed": "Employed",
        "wage earners": "Employed", "labor force": "Employed",
        "not in labor force": "Not in labor force",
    },
    "region": {
        "northeast": "Northeast", "midwest": "Midwest",
        "south": "South", "southern": "South",
        "west": "West", "western": "West",
    },
}


_AGE_SPAN_RE = re.compile(r"(?<![\d.$])(\d{1,2})\s*(?:-|–|—|to)\s*(\d{1,3})(?![\d%])")
_AGE_OPEN_SPAN_RE = re.compile(r"(?<![\d.$])(\d{2})\s*\+")


def _age_span(name: str) -> Optional[Tuple[int, int]]:
    """The age range a node name states outright, if any.

    Only accepts plausible ages (0-120) so a node called 'Tier 1-3 suppliers'
    or '$25-50 basket' is not read as an age band.
    """
    m = _AGE_SPAN_RE.search(name)
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
        if 0 <= lo < hi <= 120:
            return lo, hi
    m = _AGE_OPEN_SPAN_RE.search(name)
    if m:
        lo = int(m.group(1))
        if 15 <= lo <= 100:
            return lo, 120
    return None


def _bands_in_span(sampler: Dict[str, Any], dim: str,
                   span: Tuple[int, int]) -> set:
    """Every value of `dim` whose own age band overlaps `span`."""
    col = sampler["dims"].index(dim)
    lo, hi = span
    out = set()
    for v in _distinct(sampler, col):
        b = _BAND_RANGE_RE.search(str(v))
        if b:
            blo, bhi = int(b.group(1)), int(b.group(2))
        elif _BAND_OPEN_RE.search(str(v)):
            blo, bhi = int(_BAND_OPEN_RE.search(str(v)).group(1)), 120
        else:
            continue
        if blo <= hi and lo <= bhi:      # ranges overlap
            out.add(str(v))
    return out


def _best_value_in(name: str, values: List[str]) -> Optional[str]:
    """The longest of `values` that appears as a whole word in `name`."""
    best = None
    for value in values:
        norm = re.sub(r"[^a-z0-9$%<>+-]+", " ", str(value).lower()).strip()
        if norm and re.search(
                rf"(?<![a-z0-9]){re.escape(norm)}(?![a-z0-9])", name) \
                and (best is None or len(norm) > len(best[1])):
            best = (value, norm)
    return best[0] if best else None


# (dimension, value) -> phrases that must ALSO appear before the value is
# allowed to constrain the draw. Keep this list short and evidence-driven: it
# exists for values whose everyday meaning collides with the column, not as a
# general-purpose confidence dial.
_NEEDS_QUALIFIER: Dict[Tuple[str, str], Tuple[str, ...]] = {
    ("state", "Washington"): ("washington state", "state of washington",
                              "western washington", "eastern washington"),
}


def _node_constraints(node_name: str, sampler: Optional[Dict[str, Any]]
                      ) -> Dict[str, Any]:
    """Demographic limits implied by a public node's own name.

    Longest phrase wins per dimension ('lower-middle income' must not match the
    'low income' rule), and a hint is only applied when the pack actually has
    that dimension AND that value — an unmatched name simply draws from the
    whole population, which is the safe default.
    """
    if not sampler or not node_name:
        return {}
    # '$', '<' and '%' survive normalisation. Stripping them turned the pool's
    # own label "$15k-35k" into "k k", so a node named exactly as the data
    # spells it matched nothing and drew from the whole population — the worst
    # case, because the name looks precise.
    name = " " + re.sub(r"[^a-z0-9$%<>+-]+", " ", str(node_name).lower()).strip() + " "
    dims = set(sampler["dims"])
    out: Dict[str, str] = {}
    for dim, hints in _NODE_HINTS.items():
        if dim not in dims:
            continue
        best = ""
        for phrase, value in hints.items():
            if f" {phrase} " in name and len(phrase) > len(best):
                best, out[dim] = phrase, value

    # Explicit age range in the name ("Younger Workers (ages 20-40)", "60+").
    # More reliable than any phrase list: the world model renames groups every
    # run ('young' one time, 'younger' the next) but when it states a range it
    # states it numerically. A range spanning several bands constrains to ALL
    # of them — narrowing 20-40 to a single band would misrepresent the group.
    # Read the span from the RAW name: normalisation strips '$', which is the
    # very character that tells "$25-50 goods" apart from "ages 25-50".
    span = _age_span(str(node_name))
    if span:
        for dim in ("age_group", "age"):
            if dim in dims and dim not in out:
                bands = _bands_in_span(sampler, dim, span)
                if bands:
                    out[dim] = bands if len(bands) > 1 else next(iter(bands))

    # Fallback: match the dimension's OWN values as words. The world model
    # invents node names freely ("Low-Wage Workers" one run, "Low-Income
    # Households" the next), so a fixed phrase table will always miss some;
    # this catches the cases where the value itself is in the name. Longest
    # value wins so 'Lower-middle' beats 'Low' on "lower-middle earners".
    for dim in dims:
        if dim in out:
            continue
        # Several dimensions share a value vocabulary — confidence_government,
        # confidence_business and confidence_press all take High/Some/Low. A
        # node named "…confidence in government" would otherwise pin all three,
        # narrowing the draw to people who happen to trust business and the
        # press equally. Only constrain a same-valued dimension when the name
        # actually refers to it.
        # Ambiguity is a property of the VALUE the name matched, not of the
        # dimension as a whole. party_id and religion both offer "Other", but
        # "Democrat households" is unambiguous and must not be made to prove
        # itself; "…Low confidence…" is ambiguous only because income_group
        # also offers "Low", and that is the case worth guarding.
        col_now = sampler["dims"].index(dim)
        matched = _best_value_in(name, _distinct(sampler, col_now))
        # Some values mean something else more often than they mean the column
        # they sit in. This product simulates policy, so a node called
        # "Washington lawmakers" is the federal government essentially every
        # time, not the 7.8 million people in Washington state — and pinning
        # them to the Pacific Northwest would be a silent, plausible-looking
        # wrong answer. The sibling check below cannot catch it: no other
        # dimension offers "Washington", so it reads as unambiguous.
        if matched and (dim, matched) in _NEEDS_QUALIFIER:
            if not any(f" {q} " in name for q in _NEEDS_QUALIFIER[(dim, matched)]):
                continue
        siblings = [] if not matched else [
            d for d in dims
            if d != dim and matched in _distinct(sampler,
                                                 sampler["dims"].index(d))]
        if siblings:
            # Score each candidate by how many of ITS OWN name-words the node
            # mentions, and keep only the best. Requiring merely "some word
            # matches" is not enough when the shared word is the dimension
            # family itself: 'confidence' appears in all three confidence_*
            # names, so "confidence in government" passed for business and
            # press too and pinned a respondent's view of all three at once.
            def score(d: str) -> int:
                return sum(1 for w in re.split(r"[^a-z]+", d)
                           if len(w) > 3 and f" {w}" in name)
            mine = score(dim)
            if mine == 0 or any(score(s) > mine for s in siblings):
                continue
        col = sampler["dims"].index(dim)
        values = _distinct(sampler, col)
        best = ""
        for value in values:
            # The WHOLE value must appear, not just one of its words. Matching
            # single tokens looked convenient and was wrong: 'High-Income
            # Households' hit the 'high' in 'High school or less' and would
            # have been restricted to people without a diploma. A trailing
            # partial is still allowed so 'Southern …' matches 'South'.
            norm = re.sub(r"[^a-z0-9$%<>+-]+", " ", value.lower()).strip()
            # Word-boundary match rather than a length floor. The floor of 4
            # was there to stop short values matching inside longer words, but
            # it also silently disqualified every 3-character value — 'Low' is
            # one, so "…with Low confidence in government" constrained nothing
            # while its High and Some siblings worked.
            if norm and re.search(
                    rf"(?<![a-z0-9]){re.escape(norm)}(?![a-z0-9])", name) \
                    and len(norm) > len(best):
                best = value
        if best:
            out[dim] = best
    return out


def _span_share(sampler: Dict[str, Any], span: Tuple[int, int]) -> Optional[float]:
    """Population share of an age range, apportioned within partly-covered bands.

    The pool stores age as a band, so a group like 18-29 covers all of 18-24
    and half of 25-34. Each band contributes in proportion to the years the
    range actually covers, which keeps sibling groups from overlapping and
    makes their shares sum to the whole population.
    """
    if "age" not in sampler["dims"]:
        return None
    col = sampler["dims"].index("age")
    lo, hi = span
    # Each distinct band's fractional overlap, computed once, then applied by
    # weight — a million-row pool has only a handful of bands.
    frac: Dict[str, float] = {}
    for v in _distinct(sampler, col):
        m = _BAND_RANGE_RE.search(str(v))
        if m:
            blo, bhi = int(m.group(1)), int(m.group(2))
        elif _BAND_OPEN_RE.search(str(v)):
            blo = int(_BAND_OPEN_RE.search(str(v)).group(1))
            bhi = blo + 10          # open-ended top band, treated as ~11 years
        else:
            continue
        overlap = min(hi, bhi) - max(lo, blo) + 1
        if overlap > 0:
            frac[v] = min(1.0, overlap / float(bhi - blo + 1))
    hit = total = 0.0
    for i in range(_row_count(sampler)):
        row = _abs_row(sampler, i)
        v = _cell(sampler, row, col)
        if v is None:
            continue
        w = _row_weight(sampler, row)
        total += w
        hit += w * frac.get(v, 0.0)
    return round(hit / total, 6) if total > 0 else None


def _constraint_share(sampler: Dict[str, Any],
                      constraints: Dict[str, Any],
                      span: Optional[Tuple[int, int]] = None) -> Optional[float]:
    """What share of the real population a node's constraint covers.

    A world model splits the public into groups of its own choosing ("Young
    Adults (18-29)", "Adults (50+)") and each gets a similar number of agents
    regardless of how many real people it stands for. Agent counts therefore
    carry no population weight, and combining per-group findings into an
    overall figure needs THIS number rather than the headcount.
    """
    if not sampler:
        return None
    # An explicit age range is measured against the FINE age bands with
    # year-weighted overlap. Matching whole coarse bands instead would
    # double-count: "Adults (30-49)" and "Adults (50+)" both touch the 35-54
    # band, and their shares summed to 132% of the population.
    if span:
        return _span_share(sampler, span)
    if not constraints:
        return None
    cols = {sampler["dims"].index(d): ({v} if isinstance(v, str) else set(v))
            for d, v in constraints.items()}
    hit = total = 0.0
    for i in range(_row_count(sampler)):
        row = _abs_row(sampler, i)
        w = _row_weight(sampler, row)
        total += w
        if all(_cell(sampler, row, c) in vs for c, vs in cols.items()):
            hit += w
    return round(hit / total, 6) if total > 0 else None


def _filtered_sampler(sampler: Dict[str, Any],
                      constraints: Dict[str, str]) -> Optional[Dict[str, Any]]:
    """A sampler restricted to records satisfying every constraint.

    Filtering rows (rather than post-editing a drawn persona) keeps the joint
    distribution intact inside the subgroup: a low-income record still carries
    the education, age and employment that really co-occur with low income.
    Returns None when the filter leaves too few records to sample from.
    """
    if not constraints:
        return sampler
    # A constraint is a single value OR a set of them: a node stating "ages
    # 20-40" legitimately spans two bands, and forcing it into one would
    # misdescribe the group it is named after.
    cols = {sampler["dims"].index(d): ({v} if isinstance(v, str) else set(v))
            for d, v in constraints.items()}
    # Keep row NUMBERS, never copies. A filtered view of a million-person pool
    # then costs a list of ints instead of a second copy of the data.
    rows: List[int] = []
    for i in range(_row_count(sampler)):
        row = _abs_row(sampler, i)
        if all(_cell(sampler, row, c) in vs for c, vs in cols.items()):
            rows.append(row)
    # Threshold scales with the pool: a large microdata pool needs a decent
    # subset to stay representative, but a structural pool is a small weighted
    # cross-tab where a single cell IS the correct answer.
    if len(rows) < (20 if _row_count(sampler) > 1000 else 1):
        return None
    out = dict(sampler)          # same data, different row selection
    out["rows"] = rows
    out["n"] = len(rows)
    if not sampler.get("uniform"):
        cum, total = [], 0.0
        for row in rows:
            total += _row_weight(sampler, row)
            cum.append(total)
        out["cum"], out["total"] = cum, total
    else:
        out["total"] = float(len(rows))
    return out


def _postratify(agents: List[Dict[str, Any]], sampler: Dict[str, Any],
                dim: str) -> None:
    """Set each anchored agent's weight to true share / realised share, in place.

    Done as a final pass rather than from the allocation plan, because node
    name constraints also change who ends up where. Whatever the mix of
    node-constrained and plan-allocated draws, weighting against what was
    ACTUALLY drawn is what keeps aggregates unbiased.
    """
    if dim not in sampler["dims"]:
        return
    col = sampler["dims"].index(dim)
    truth: Dict[str, float] = {}
    total = 0.0
    for i in range(_row_count(sampler)):
        row = _abs_row(sampler, i)
        v = _cell(sampler, row, col)
        if v is None:
            continue
        w = _row_weight(sampler, row)
        truth[v] = truth.get(v, 0.0) + w
        total += w
    if total <= 0:
        return
    pool = [a for a in agents if a.get("anchor_layer") == "population"]
    got: Dict[str, int] = {}
    for a in pool:
        v = (a.get("segment") or {}).get(dim)
        if v is not None:
            got[v] = got.get(v, 0) + 1
    n = sum(got.values())
    if not n:
        return
    for a in pool:
        v = (a.get("segment") or {}).get(dim)
        share = (got.get(v, 0) / n) if v is not None else 0.0
        a["weight"] = round((truth.get(v, 0.0) / total) / share, 6) if share else 1.0

    # Weighting can rebalance the groups that ARE present; it cannot conjure one
    # that drew nobody. When the world's public nodes miss a stratum entirely,
    # the weighted distribution is only correct CONDITIONAL on the modelled
    # groups — say so, or a 21%-of-population group vanishes silently.
    missing = {v: truth[v] / total for v in truth if v not in got}
    if missing:
        share_lost = sum(missing.values())
        logger.warning(
            f"population coverage gap on '{dim}': no agent drawn for "
            f"{sorted(missing)} — {share_lost:.1%} of the population is not "
            f"represented. Weighted shares are conditional on the modelled "
            f"groups; the world's public nodes do not span this dimension.")


def weighted_share(agents: List[Dict[str, Any]], dim: str, value: Any = None):
    """Weighted composition of the population-anchored agents.

    ALWAYS use this instead of counting agents when reporting a subgroup
    figure: with stratified allocation, a raw count over-represents the
    over-sampled strata. Returns a {value: share} dict, or a single share when
    `value` is given.
    """
    tot = 0.0
    acc: Dict[str, float] = {}
    for a in agents:
        if a.get("anchor_layer") != "population":
            continue
        v = (a.get("segment") or {}).get(dim)
        if v is None:
            continue
        w = float(a.get("weight") or 1.0)
        acc[str(v)] = acc.get(str(v), 0.0) + w
        tot += w
    if tot <= 0:
        return 0.0 if value is not None else {}
    if value is not None:
        return acc.get(str(value), 0.0) / tot
    return {k: v / tot for k, v in acc.items()}


def _provenance(sampled_from: str) -> Optional[Dict[str, Any]]:
    """Auditable trail for one persona's demographics, shaped by the
    Provenance model so it validates downstream. Either a real record id
    ('us_pums_2023#8412') or the LLM_ESTIMATED marker — never absent when a
    segment exists, so 'where did this number come from' is always answerable."""
    if not sampled_from:
        return None
    if Provenance is not None:
        return Provenance(sampled_from=sampled_from).model_dump()
    return {"sampled_from": sampled_from, "gen_model": None,
            "schema_version": "0.1"}


def build_population(world: Dict[str, Any],
                     target_count: int = 100,
                     complete_fn=None,
                     refine: bool = False,
                     stratify_by: Optional[str] = None,
                     min_per_stratum: int = 30) -> List[Dict[str, Any]]:
    """Turn a world model into a list of agent seeds (organization-first).

    Deterministic — no LLM needed; the existing profile generator can still add
    persona flavour on top. What this adds is the STRUCTURE: each agent bound to
    a node, with objective/constraint/knowledge/influence, an information
    boundary, and its upstream listeners from the influence graph.

    `stratify_by` names the dimension the report will break results down by.
    Public agents are then allocated with a floor per subgroup instead of
    purely proportionally, and each carries a `weight` that corrects the
    over-sampling — see _allocate_strata / _stratum_weights. Aggregate with
    weighted_share(), never with raw counts.
    """
    nodes = world.get("nodes") or []
    edges = world.get("edges") or []
    nodes_by_id = {n["id"]: n for n in nodes}
    alloc = _allocate(nodes, target_count)

    # Population anchoring source, resolved ONCE (cumulative weights are built
    # here, not per agent). A vendored population pack wins over LLM marginals.
    sampler = _build_sampler(world.get("population") or {})
    marg = world.get("marginals") or {}
    if sampler:
        logger.info(f"build_population: anchoring on {sampler['source_id']} "
                    f"({_row_count(sampler):,} weighted records, "
                    f"dims={sampler['dims']})")
    elif marg:
        logger.warning("build_population: no population pack — falling back to "
                       f"{LLM_ESTIMATED} marginals (joint distribution NOT "
                       f"preserved); dims={list(marg.keys())}")

    # Stratified allocation over the whole public population (not per node —
    # otherwise each node would independently under-fill the thin strata).
    strat = _stratify(sampler, stratify_by or world.get("stratify_by"))
    plan: List[Any] = []
    if strat:
        public_slots = sum(alloc.get(n["id"], 0) for n in nodes
                           if n.get("kind") == "public")
        plan = _stratum_plan(strat, public_slots, min_per_stratum)
        if plan:
            counts: Dict[str, int] = {}
            for label, _w in plan:
                counts[label] = counts.get(label, 0) + 1
            logger.info(
                f"build_population: stratified on '{strat['dim']}' — "
                f"{len(counts)} strata over {public_slots} public slots, "
                f"floor={min_per_stratum}, allocation={counts}")
            # Feasibility: strata count is bounded by the agent budget. Say so
            # loudly — a run that silently produces subgroups too thin to quote
            # looks successful and is not.
            thinnest = min(counts.values())
            if thinnest < min_per_stratum:
                needed = int(math.ceil(len(counts) * min_per_stratum
                                       / max(public_slots, 1) * target_count))
                logger.warning(
                    f"build_population: {len(counts)} strata x {min_per_stratum} "
                    f"needs {len(counts)*min_per_stratum} public agents but only "
                    f"{public_slots} are available (thinnest stratum = "
                    f"{thinnest}). Subgroup point estimates will NOT be "
                    f"reportable. Either raise agent_count to ~{needed}, or "
                    f"stratify on a coarser dimension.")
    plan_pos = 0

    agents: List[Dict[str, Any]] = []
    # Nodes the world model gave no seats for, so their agents are staffed from
    # the generic org-chart ladder. Reported after the loop: this number is the
    # honest measure of how much of the population is template filler.
    _ladder_fallbacks: List[str] = []
    for n in nodes:
        if n.get("kind") == "channel":
            continue
        count = alloc.get(n["id"], 0)
        if count <= 0:
            continue
        knowledge = _knowledge_for(n)
        info = _info_boundary(n, knowledge)
        obj, con = _objective_constraint(n)
        listens = _upstream_names(n["id"], nodes_by_id, edges)
        influence = _clamp(n.get("influence", 3))
        authority = _clamp(n.get("authority", 3), lo=0)
        # influence → how often this agent acts: deciders dominate discourse.
        activity = round(0.2 + (influence / 5.0) * 0.6, 3)
        # Seats the world model wrote for THIS node, in THIS country, on THIS
        # topic. Only fall back to the generic ladder when it gave none.
        _seats = [str(s).strip() for s in (n.get("seats") or []) if str(s).strip()]
        if _seats:
            ladder = _seats
        else:
            ladder = _ROLE_LADDER.get(n.get("kind"), ["Member"])
            _ladder_fallbacks.append(str(n.get("name") or n.get("id")))
        country = _country_for(n, world)
        # A public node often names the segment it represents ("Low-Income
        # Households"). Honour it: draw only from records that match, so the
        # node's members actually belong to the group it is named after.
        node_sampler = sampler
        node_share: Optional[float] = None
        if sampler and n.get("kind") == "public":
            cons = _node_constraints(n.get("name", ""), sampler)
            if cons:
                node_share = _constraint_share(
                    sampler, cons, _age_span(str(n.get("name", ""))))
                narrowed = _filtered_sampler(sampler, cons)
                if narrowed:
                    node_sampler = narrowed
                    logger.info(f"build_population: node '{n['name']}' "
                                f"constrained to {cons} "
                                f"({_row_count(narrowed):,} matching records)")
                else:
                    logger.warning(f"build_population: node '{n['name']}' implies "
                                   f"{cons} but too few matching records — "
                                   f"drawing from the full population instead")
        # 'public' agents are anchored to a real person so the sim runs on a
        # microcosm of the actual population — the fuel behind credible
        # per-segment findings. Institutions/groups are role-anchored instead:
        # they are named decision-makers, not a demographic sample.
        for i in range(count):
            role = ladder[i % len(ladder)]
            seed = f"{n['id']}#{i}"
            is_public = n.get("kind") == "public"
            weight = 1.0
            if not is_public:
                seg, sampled_from = {}, ""
            elif node_sampler is not sampler:
                # Node-constrained: its name already fixes the segment, so the
                # global stratum plan does not apply here.
                seg, sampled_from = _draw_record(node_sampler, seed)
                seg, sampled_from = _topup(seg, sampled_from, node_sampler,
                                           marg, seed)
            elif plan and plan_pos < len(plan):
                label, _w = plan[plan_pos]
                plan_pos += 1
                seg, sampled_from = _draw_in_stratum(sampler, strat, label, seed)
                seg, sampled_from = _topup(seg, sampled_from, sampler,
                                           marg, seed)
            else:
                seg, sampled_from = _sample_person(sampler, marg, seed)
            # Age has ONE source of truth: if a band was sampled, the concrete
            # age is drawn inside that band, so agent['age'] can never
            # contradict the band rendered into the persona prompt. Only when
            # no band exists do we fall back to the seniority guess.
            age = _age_from_band(_segment_age_band(seg) or "", seed) \
                or _age_for(seed, role, n.get("kind"))
            agents.append({
                "id": f"{n['id']}__{i+1}",
                "name": f"{n['name']}·{role}" + (f" {i//len(ladder)+1}" if count > len(ladder) else ""),
                "node_id": n["id"],
                "institution": n["name"],
                "kind": n.get("kind"),
                "category": n.get("category"),
                "age": age,
                "country": country,
                "segment": seg,
                # Which layer this agent's demographics come from — report code
                # must not describe role-anchored agents as "representative".
                "anchor_layer": "population" if seg else "role",
                # The world model's own partition of the public. Report by THIS
                # where it exists: it is the split the topic actually asks
                # about ("Adults 50+"), whereas the preset demographic bands
                # rarely line up with it and force the report to re-bucket.
                # `group_population_share` is what the group is worth in the
                # real population, since agent counts per node are arbitrary.
                "group": n["name"] if seg else None,
                "group_population_share": node_share if seg else None,
                # Design weight for aggregation. 1.0 under proportional
                # allocation; under stratification it undoes the over-sampling
                # of thin strata. Report code MUST use weighted_share().
                "weight": round(weight, 6),
                "provenance": _provenance(sampled_from),
                "role": role,
                "objective": obj,
                "constraint": con,
                "authority": authority,
                "influence": influence,
                "knowledge": knowledge,
                "activity_level": activity,
                "information_boundary": info,
                "listens_to": listens,
            })
    # Final post-stratification: whatever mix of node-constrained and
    # plan-allocated draws produced this population, weights are set from what
    # was actually drawn, so weighted aggregates reproduce the real population.
    strat_dim = stratify_by or world.get("stratify_by")
    if sampler and strat_dim:
        _postratify(agents, sampler, str(strat_dim))

    logger.info(f"build_population: {len(agents)} agents across "
                f"{len([n for n in nodes if n.get('kind') != 'channel'])} nodes "
                f"(target {target_count})")
    if _ladder_fallbacks:
        _tpl = sum(1 for a in agents
                   if str(a.get("role") or "") in _GENERIC_ROLES)
        logger.warning(
            f"build_population: {len(_ladder_fallbacks)} node(s) had no seats "
            f"from the world model, so {_tpl}/{len(agents)} agent(s) are staffed "
            f"from the generic org-chart ladder — "
            f"{', '.join(_ladder_fallbacks[:5])}"
            + (" …" if len(_ladder_fallbacks) > 5 else ""))
    if refine:
        _refine_institution_roles(world, agents, complete_fn)
    return agents


def _node_lookup(world: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """name(lowercased) → node, for matching sim configs back to world nodes."""
    return {str(n.get("name", "")).strip().lower(): n
            for n in (world.get("nodes") or []) if n.get("name")}


def graph_depths(world: Dict[str, Any]) -> Dict[str, int]:
    """Depth of each node from the shock's source(s) on the influence graph.

    Sources (depth 0) = high-authority deciders + any node with no incoming
    edge. Multi-source BFS along directed edges → each node's shortest distance
    downstream. Cycle-safe (each node visited once). Used to stagger when agents
    'come online' so the shock propagates upstream → downstream over rounds.
    """
    from collections import deque
    nodes = world.get("nodes") or []
    edges = world.get("edges") or []
    ids = [n["id"] for n in nodes]
    incoming = {i: 0 for i in ids}
    adj: Dict[str, List[str]] = {i: [] for i in ids}
    for e in edges:
        a, b = e.get("from"), e.get("to")
        if a in adj and b in incoming:
            adj[a].append(b)
            incoming[b] += 1
    auth = {n["id"]: n.get("authority", 0) for n in nodes}
    depth: Dict[str, int] = {}
    dq: deque = deque()
    for i in ids:
        if incoming[i] == 0 or auth.get(i, 0) >= 4:
            depth[i] = 0
            dq.append(i)
    while dq:
        u = dq.popleft()
        for v in adj[u]:
            if v not in depth:
                depth[v] = depth[u] + 1
                dq.append(v)
    for i in ids:
        depth.setdefault(i, 0)
    return depth


def apply_world_influence(configs: List[Any], world: Dict[str, Any]) -> List[Any]:
    """Make the influence graph drive the sim: for each agent config whose entity
    name matches a world node, override its activity_level and influence_weight
    from that node's influence, so the decision core dominates the discourse
    (a central bank posts far more than a household).

    Pure and DEFENSIVE: mutates in place, accepts config objects OR dicts, and is
    a strict no-op for any config that doesn't match a node — so wiring it in
    can never break a run that has no world or an unmatched agent. Returns the
    same list for convenience.
    """
    if not world or not configs:
        return configs
    nodes = _node_lookup(world)
    if not nodes:
        return configs
    depths = graph_depths(world)
    id_by_name = {str(n.get("name", "")).strip().lower(): n["id"]
                  for n in (world.get("nodes") or []) if n.get("name")}

    def _name(c):
        return (getattr(c, "entity_name", None) if not isinstance(c, dict)
                else c.get("entity_name")) or ""

    def _match(name: str) -> Optional[Dict[str, Any]]:
        low = name.strip().lower()
        if not low:
            return None
        if low in nodes:
            return nodes[low]
        # loose containment either way (staff names like "央行·研究" vs node "央行")
        for nm, node in nodes.items():
            if nm and (nm in low or low in nm):
                return node
        return None

    def _setv(c, k, v):
        if isinstance(c, dict):
            c[k] = v
        else:
            setattr(c, k, v)

    touched = 0
    for c in configs:
        node = _match(_name(c))
        if not node:
            continue
        influence = max(1, min(5, int(node.get("influence", 3))))
        activity = round(0.2 + (influence / 5.0) * 0.6, 3)   # influence 5 → 0.8
        # Propagation over rounds: upstream nodes are active from hour 0; deeper
        # (downstream) nodes come online later, so the shock flows upstream →
        # downstream across the simulated timeline. Onset capped at hour 8 so
        # downstream nodes still have most of the run to react.
        depth = depths.get(node["id"], 0)
        start = min(depth * 2, 8)
        _setv(c, "activity_level", activity)
        _setv(c, "influence_weight", float(influence))
        _setv(c, "active_hours", list(range(start, 24)))
        _setv(c, "node_id", node["id"])
        touched += 1
    if touched:
        logger.info(f"apply_world_influence: reweighted {touched}/{len(configs)} "
                    f"agent configs from the influence graph (activity + propagation onset)")
    return configs


def apply_world_persona(profiles: List[Any], world: Dict[str, Any]) -> List[Any]:
    """Bound each agent to its social role: prepend an information boundary + who
    it listens to (its upstream nodes on the influence graph) to the agent's
    persona, so it reasons as a member of an institution rather than a free
    AI voice. Matches profiles to world nodes by department/name.

    Pure and DEFENSIVE: mutates in place, handles profile dicts OR objects, and
    is a strict no-op for any profile that doesn't match a node — so wiring it
    in can never break a run without a world / with unmatched agents.
    """
    if not world or not profiles:
        return profiles
    nodes = _node_lookup(world)
    if not nodes:
        return profiles
    nodes_by_id = {n["id"]: n for n in (world.get("nodes") or [])}
    edges = world.get("edges") or []

    def _get(p, k):
        return (p.get(k) if isinstance(p, dict) else getattr(p, k, None))

    def _set(p, k, v):
        if isinstance(p, dict):
            p[k] = v
        else:
            setattr(p, k, v)

    def _match(p):
        for key in ("department", "name"):
            nm = str(_get(p, key) or "").strip().lower()
            if not nm:
                continue
            if nm in nodes:
                return nodes[nm]
            for k, node in nodes.items():
                if k and (k in nm or nm in k):
                    return node
        return None

    touched = 0
    for p in profiles:
        node = _match(p)
        if not node:
            continue
        boundary = _info_boundary(node, _knowledge_for(node))
        ups = _upstream_names(node["id"], nodes_by_id, edges)
        line = f"[SOCIAL ROLE] You belong to \"{node['name']}\". Information boundary: {boundary}"
        if ups:
            line += f" You mainly react to moves from upstream: {', '.join(ups)}."
        line += (" Speak only from this role and the information you actually "
                 "have; never discuss matters beyond your mandate or awareness. "
                 "Always write in ENGLISH.")
        persona = _get(p, "persona") or ""
        # idempotent — don't double-prepend on re-runs (either language's marker)
        if "[SOCIAL ROLE]" not in persona and "【社会角色】" not in persona:
            _set(p, "persona", f"{line}\n{persona}")
            touched += 1
    if touched:
        logger.info(f"apply_world_persona: bounded {touched}/{len(profiles)} personas")
    return profiles


def persona_prompt(agent: Dict[str, Any]) -> str:
    """Render an agent seed into a system-prompt fragment that BOUNDS its
    behaviour to its social role — the anti-'free-associating-AI' guard. Meant
    to be prepended to the persona the profile generator produces."""
    stars = lambda k: "★" * int(agent.get(k, 1))
    listens = ", ".join(agent.get("listens_to") or []) or "(no explicit upstream)"
    # Demographic profile — anchors a 'public' agent to a person so its
    # reactions reflect that segment, not a generic voice. Empty for
    # institutions/groups → line omitted. The wording tracks provenance: only
    # a real sampled record may be described as drawn from the population; an
    # LLM_ESTIMATED draw says so, so the prompt never overstates its grounding.
    seg = agent.get("segment") or {}
    seg_line = ""
    if isinstance(seg, dict) and seg:
        src = ((agent.get("provenance") or {}).get("sampled_from") or "")
        origin = ("a representative profile for this population"
                  if src == LLM_ESTIMATED else "drawn from the real population")
        seg_line = (f"Your demographic profile ({origin}): "
                    + ", ".join(f"{k}={v}" for k, v in seg.items())
                    + " — reason and react as this specific person would.\n")
    return (
        f"You are the {agent['role']} of \"{agent['institution']}\".\n"
        f"Objective: {agent['objective']}\n"
        f"Constraint: {agent['constraint']}\n"
        f"Authority {stars('authority')} · Influence {stars('influence')} · Knowledge {stars('knowledge')}\n"
        f"Information boundary: {agent['information_boundary']}\n"
        f"{seg_line}"
        f"You mainly react to moves from: {listens}\n"
        "Speak and act only from this social role and the information you "
        "actually have; never discuss matters beyond your mandate or "
        "awareness. Always write in ENGLISH."
    )
