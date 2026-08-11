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

# How many agents a node gets, relative to others of its kind. Institutions are
# a handful of named decision-makers; the public is many. Channels get none.
_KIND_WEIGHT = {"institution": 1.0, "group": 2.0, "public": 4.0, "channel": 0.0}
_KIND_MIN = {"institution": 2, "group": 2, "public": 3}

# Representative role ladders per node kind, cycled to fill a node's slots so a
# single institution reads as an org (decider + researcher + executor + voice),
# not four clones.
# English labels — the product's output language is English-only; the old
# Chinese ladder surfaced verbatim on every non-refined persona card
# (决策层(副职) under "Singapore Changi Airport").
_ROLE_LADDER = {
    "institution": ["Deputy Director", "Research & Policy", "Operations Lead", "Spokesperson"],
    "group": ["Executive / Lead", "Frontline Operations", "Finance & Risk", "Marketing & Sales"],
    "public": ["Individual", "Affected Household", "Retail Participant", "Industry Worker"],
}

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
    """Names of the nodes that feed INTO this node on the influence graph — who
    this agent reacts to. Includes channels (the signals it watches)."""
    ups = []
    for e in edges:
        if e.get("to") == node_id:
            src = nodes_by_id.get(e.get("from"))
            if src and src["name"] not in ups:
                ups.append(src["name"])
    return ups[:5]


def _allocate(nodes: List[Dict], target_count: int) -> Dict[str, int]:
    """Distribute target_count agents across (non-channel) nodes by kind weight,
    with a per-kind minimum so every node in the world gets a voice."""
    actors = [n for n in nodes if n.get("kind") != "channel"]
    if not actors:
        return {}
    weights = {n["id"]: _KIND_WEIGHT.get(n.get("kind"), 1.0) for n in actors}
    total_w = sum(weights.values()) or 1.0
    alloc: Dict[str, int] = {}
    for n in actors:
        share = target_count * weights[n["id"]] / total_w
        alloc[n["id"]] = max(_KIND_MIN.get(n.get("kind"), 2), int(round(share)))
    return alloc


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
    recs = population.get("records") or []
    dims = [str(d) for d in (population.get("dims") or [])]
    if not recs or not dims:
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
    return {"dims": dims, "records": recs, "cum": cum, "total": total,
            "source_id": str(population.get("source_id") or "population")}


def _draw_record(sampler: Dict[str, Any], seed_key: str) -> Tuple[Dict[str, str], str]:
    """Draw ONE whole person from the record pool, weight-proportional and
    deterministic in seed_key. Returns (segment, provenance)."""
    x = (zlib.crc32(seed_key.encode("utf-8")) % 1000000) / 1000000.0 * sampler["total"]
    i = min(bisect.bisect_right(sampler["cum"], x), len(sampler["records"]) - 1)
    values = sampler["records"][i].get("v") or []
    seg = {d: str(v) for d, v in zip(sampler["dims"], values) if v is not None}
    return seg, f"{sampler['source_id']}#{i}"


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
    """Anchor one 'public' agent to a person. Prefers a real sampled record
    (joint distribution intact); falls back to marginals, tagged as estimated.
    Returns ({}, "") when there is nothing to sample from → old behaviour."""
    if sampler:
        return _draw_record(sampler, seed_key)
    return _draw_from_marginals(marginals, seed_key)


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
                     refine: bool = False) -> List[Dict[str, Any]]:
    """Turn a world model into a list of agent seeds (organization-first).

    Deterministic — no LLM needed; the existing profile generator can still add
    persona flavour on top. What this adds is the STRUCTURE: each agent bound to
    a node, with objective/constraint/knowledge/influence, an information
    boundary, and its upstream listeners from the influence graph.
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
                    f"({len(sampler['records'])} weighted records, "
                    f"dims={sampler['dims']})")
    elif marg:
        logger.warning("build_population: no population pack — falling back to "
                       f"{LLM_ESTIMATED} marginals (joint distribution NOT "
                       f"preserved); dims={list(marg.keys())}")

    agents: List[Dict[str, Any]] = []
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
        ladder = _ROLE_LADDER.get(n.get("kind"), ["Member"])
        country = _country_for(n, world)
        # 'public' agents are anchored to a real person so the sim runs on a
        # microcosm of the actual population — the fuel behind credible
        # per-segment findings. Institutions/groups are role-anchored instead:
        # they are named decision-makers, not a demographic sample.
        for i in range(count):
            role = ladder[i % len(ladder)]
            seed = f"{n['id']}#{i}"
            is_public = n.get("kind") == "public"
            seg, sampled_from = _sample_person(sampler, marg, seed) if is_public else ({}, "")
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
    logger.info(f"build_population: {len(agents)} agents across "
                f"{len([n for n in nodes if n.get('kind') != 'channel'])} nodes "
                f"(target {target_count})")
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
