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

import json
import re
import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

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
    import zlib
    lo, hi = _PUBLIC_AGE_BAND if kind == "public" else (32, 55)
    r = (role or "").lower()
    for keys, band in _AGE_BANDS:
        if any(k in r for k in keys):
            lo, hi = band
            break
    h = zlib.crc32(seed_key.encode("utf-8"))
    return lo + (h % (hi - lo + 1))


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


def _sample_segment(marginals: Dict[str, Any], seed_key: str) -> Dict[str, str]:
    """Deterministically draw ONE demographic descriptor from the topic's real
    population marginals — an independent weighted pick per dimension
    (region/income/age-bracket/party/…), seeded by seed_key so runs are
    reproducible. This is what anchors a 'public' agent to the real population
    (a microcosm) instead of a generic persona. Returns {} when there are no
    usable marginals (→ old behaviour)."""
    import zlib
    if not isinstance(marginals, dict) or not marginals:
        return {}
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
    return seg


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
        # Real population marginals (carried on the world). 'public' agents draw
        # a demographic segment from these so the sim runs on a microcosm of the
        # actual population — the fuel behind credible per-segment findings.
        marg = world.get("marginals") or {}
        for i in range(count):
            role = ladder[i % len(ladder)]
            seg = _sample_segment(marg, f"{n['id']}#{i}") if n.get("kind") == "public" else {}
            agents.append({
                "id": f"{n['id']}__{i+1}",
                "name": f"{n['name']}·{role}" + (f" {i//len(ladder)+1}" if count > len(ladder) else ""),
                "node_id": n["id"],
                "institution": n["name"],
                "kind": n.get("kind"),
                "category": n.get("category"),
                "age": _age_for(f"{n['id']}#{i}", role, n.get("kind")),
                "country": country,
                "segment": seg,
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
    # Demographic profile (sampled from the real population marginals) — anchors
    # a 'public' agent to a real person so its reactions reflect that segment,
    # not a generic voice. Empty for institutions/groups → line omitted.
    seg = agent.get("segment") or {}
    seg_line = ""
    if isinstance(seg, dict) and seg:
        seg_line = ("Your demographic profile (drawn from the real population): "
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
