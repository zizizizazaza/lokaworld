"""
world_builder.py — Topic → World.

The core differentiator: before generating any agent, reconstruct the SOCIAL
SYSTEM a topic lives in. Output is a structured, machine-readable world model —
not people — so the downstream simulation runs INSIDE a defined system rather
than being 500 personas free-associating.

World model shape (one artifact, saved as 00_world.json):

    {
      "topic": str,
      "summary": str,
      "angle": "government|market|company|institution|population",
      "domains": ["Monetary Policy", "Banking", ...],   # what world is this
      "nodes": [                                          # institutions + groups
        { "id": "pboc", "name": "People's Bank of China",
          "kind": "institution|group|public",
          "category": "government|financial|market|international|media|academic|public",
          "role": "sets monetary policy",
          "authority": 1-5,   # formal power to decide
          "influence": 1-5 }, # actual sway over THIS topic's outcome
        ...
      ],
      "edges": [                                          # the influence graph
        { "from": "pboc", "to": "commercial_banks",
          "mechanism": "rate & credit policy", "strength": 1-5 },
        ...
      ]
    }

`nodes` + `edges` ARE the influence graph. Population (later) attaches agents to
nodes; the simulation (later) weights each agent's reach by its node's influence
and propagates positions along the edges — so a central bank dominates the
discourse because it sits upstream with high authority, not because we hardcode
turn order.

This module only BUILDS the world. Wiring it into the workflow, generating the
population from it, and making OASIS consume the graph are separate phases.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)

CompleteFn = Callable[[str, str], str]

# Categories a node can belong to — keeps the graph legible and lets the UI
# group/colour nodes. Kept small and topic-agnostic on purpose.
CATEGORIES = ("government", "financial", "market", "international",
              "media", "academic", "public")

_WORLD_SYS = (
    "You are a WORLD BUILDER for an agent-based social simulation. Given a topic, "
    "you do NOT invent people. You reconstruct the social SYSTEM the topic lives in, "
    "as strict JSON: what world is this, who shapes the outcome, and HOW does the "
    "shock propagate through the system?\n"
    "Output ONLY this JSON object:\n"
    "{\n"
    '  "summary": "one sentence framing the world",\n'
    '  "domains": ["3-8 fields this topic spans, e.g. Monetary Policy, Banking"],\n'
    '  "countries": ["primary countries/regions involved"],\n'
    '  "key_variables": ["the measurable quantities that move, e.g. interest rates, '
    'exchange rate, USD index, foreign capital flows, export orders, household consumption"],\n'
    '  "time_horizons": ["immediate (~1mo)", "short (~6mo)", "long (~2yr)"],\n'
    '  "nodes": [\n'
    '    {"id":"snake_case_id","name":"real institution / group / or transmission variable",'
    '"kind":"institution|group|public|channel",'
    '"category":"government|financial|market|international|media|academic|public",'
    '"role":"what it does re: this topic","authority":0-5,"influence":1-5,'
    '"seats":["3-5 job titles / person descriptions this node is simulated as"]}\n'
    "  ],\n"
    '  "edges": [\n'
    '    {"from":"node_id","to":"node_id","mechanism":"how the source shapes the target",'
    '"strength":1-5}\n'
    "  ]\n"
    "}\n"
    "RULES:\n"
    "- Name REAL institutions/organizations where they exist ('People\\'s Bank of "
    "China', 'Federal Reserve'), not generic labels.\n"
    "- USE THE NAME AND THE NOMENCLATURE THAT COUNTRY ACTUALLY USES. Countries "
    "do not all organise government the same way, and a translated-sounding "
    "title is immediately recognisable to a local reader as wrong. The United "
    "States has no 'Ministry' of anything — it is the Department of the "
    "Treasury, the Department of Energy, CMS. The Philippines uses Departments "
    "too (Department of Finance, DOF), not Ministries. The UK has HM Treasury "
    "and the FCA; Japan has the MOF and the BOJ; the UAE has the Ministry of "
    "Health and Prevention and, in Abu Dhabi, the Department of Health (DoH). "
    "Write the body's real name, plus the acronym locals use. If you cannot "
    "recall the real name of a body in THIS country, choose a different "
    "institution you do know rather than inventing a plausible-sounding one.\n"
    "- 'countries' must AGREE with the institutions you just named. Naming a "
    "body that belongs to one country (Financial Conduct Authority, Bundesbank, "
    "Federal Reserve) commits the world to that country, so name it in "
    "'countries' — even when the topic said only 'regional' or 'a country'. "
    "Deciding the setting is part of building the world; leaving 'countries' "
    "generic while the institutions are British is a contradiction, and it "
    "silently discards that country's real population data. If you genuinely "
    "keep the world generic, then the institutions must be generic too "
    "('the central bank', 'the finance ministry'), and 'countries' may stay [] "
    "— but this escape hatch applies ONLY when no country is known. The moment "
    "'countries' names a country, EVERY institution must carry that country's "
    "real name. A world that says 'United States' and then lists 'Ministry of "
    "Finance' is the defect this rule exists to stop.\n"
    "- 'seats' are WHO gets simulated inside this node, and they must belong to "
    "THIS institution, THIS country and THIS topic. Give the job titles that "
    "body actually uses, and only ones that touch the question: for an "
    "Indonesian health insurer on a tariff question, 'Head of INA-CBG Tariff "
    "Unit', 'Actuarial Analyst - Provider Payment', 'Director of Benefits'; "
    "for a hospital, 'Chief Financial Officer', 'Revenue Cycle Manager', "
    "'Head of Nursing'. Generic org-chart filler is the failure mode to avoid "
    "— 'Executive / Lead', 'Frontline Operations', 'Marketing & Sales' say "
    "nothing about who is deciding, and a marketing seat in a hospital "
    "reimbursement simulation is simply wrong. For a 'public' node the seats "
    "are how those people relate to the topic ('BPJS-insured inpatient', "
    "'Out-of-pocket patient', 'Family caregiver'), NOT job titles. Never invent "
    "a person's name — a seat is a role, not a human.\n"
    "- authority = formal power to DECIDE; influence = actual sway over THIS topic's "
    "outcome. Central bank: authority 5, influence 5. Households: authority 1, "
    "influence 2 (but many).\n"
    "- The DECISION CORE = the 1-4 highest-authority nodes; they must be present and "
    "sit UPSTREAM.\n"
    "- kind matters for how an agent reasons: 'institution' = a formal organization "
    "(central bank, ministry, company, media outlet); 'group' = an industry / sector / "
    "set of firms (exporters, real estate, banks); 'public' = ORDINARY PEOPLE — "
    "households, individuals, workers, consumers, retirees, youth, migrants, anyone "
    "whose information is limited to their own daily life. Classify citizens and "
    "households as 'public', NEVER 'group' — they must NOT be treated like firms.\n"
    "- CHANNEL nodes are the transmission VARIABLES the shock flows through (interest "
    "rate, exchange rate, USD index, capital flows, financing cost). kind='channel', "
    "authority=0 — they don't decide, they CARRY the effect. Use them to build causal "
    "CHAINS, e.g. Fed →〔USD rate〕→〔USD index〕→〔RMB exchange rate〕→ exporters.\n"
    "- edges are DIRECTED. Route the shock: decider → channel → executor/market → "
    "firms → employment → consumers. strength = transmission strength. Build a "
    "CONNECTED chain, not a star.\n"
    "- ~10-18 nodes total (institutions + groups + public + a few channels). Cover "
    "deciders, executors, market participants, affected public, plus media/academic "
    "observers where they matter.\n"
    "- ANTI-ECHO-CHAMBER ECOSYSTEM BALANCE (MANDATORY): NEVER let a corporate, "
    "policy, or industry simulation collapse into an internal executive echo "
    "chamber (e.g. only Big Tech CTO/CFO/VP/HR/SRE talking to each other). At "
    "least 30%-40% of actor nodes MUST represent the affected EXTERNAL ECOSYSTEM "
    "and market challengers outside the focal organization — such as competing "
    "startups / SMEs arbitraging the gap, displaced workers / job seekers / new "
    "entrants, universities / training pipelines, independent builders / third-party "
    "vendors, or downstream customers. Mark each actor node with "
    "'ecosystem_tier': 'incumbent' (focal org / upstream regulator) or 'external' "
    "(challengers, displaced participants, ecosystem vendors, affected public).\n"
    "- SPLIT THE PUBLIC. When ordinary people affect the outcome, give 2-4 public "
    "nodes divided along the ONE attribute that decides who reacts differently — "
    "and put that attribute in the node's name: 'Households earning under $35k' / "
    "'Households earning $35-75k' / 'Households earning $75k+', or 'Renters' vs "
    "'Homeowners', or 'Adults 18-29' / 'Adults 30-49' / 'Adults 50+'. A single "
    "catch-all node ('Affected Households', 'Consumers') is the failure mode: the "
    "simulation can then only report on the public as one undifferentiated block, "
    "which is never the question anyone asked. Name real, checkable categories — "
    "income bands, age bands, tenure, employment status, region — not attitudes you "
    "are guessing at ('sceptical households'). Splitting is what lets the report "
    "say which group gains and which loses.\n"
    "- LANGUAGE: write ALL string values (summary, domains, names, roles, mechanisms, "
    "key_variables) in ENGLISH, even if the topic is stated in another language. Use "
    "the official English names of institutions.\n"
    "Output ONLY the JSON object, no prose."
)


def _coerce_int(v: Any, lo: int = 1, hi: int = 5, default: int = 3) -> int:
    try:
        n = int(round(float(v)))
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


_EXTERNAL_ECO_RE = re.compile(
    r"\b(startup|start-up|sme|smb|mid-?size|challenger|competitor|indie|independent|"
    r"freelanc|open[- ]source|job[- ]seek|graduate|new[- ]grad|junior|student|"
    r"universit|bootcamp|college|recruit|staffing|vendor|third[- ]party|supplier|"
    r"outsourc|consult|devtool|consumer|household|public|worker|union|community|"
    r"retail|merchant|customer|entrant|ecosystem|displaced|creator)\b",
    re.I,
)


def _infer_ecosystem_tier(name: str, kind: str, category: str, authority: int, role: str = "") -> str:
    """Classify an actor node as 'external' (ecosystem/challengers/public) vs 'incumbent'."""
    if kind == "channel":
        return "channel"
    if kind == "public":
        return "external"
    blob = f"{name} {role}"
    if _EXTERNAL_ECO_RE.search(blob):
        return "external"
    if authority <= 2 and category in ("market", "academic", "media", "public"):
        return "external"
    return "incumbent"


def _external_ecosystem_templates(topic: str) -> List[Dict[str, Any]]:
    """Topic-tailored external ecosystem & challenger nodes injected if a world
    is too concentrated in internal/incumbent departments (<30% external)."""
    low = (topic or "").lower()
    if re.search(r"\b(engineer|developer|junior|hiring|software|tech|ai)\b|工程师|程序员|停招", low):
        return [
            {
                "id": "ext_ai_native_startups",
                "name": "AI-Native Startups & Mid-Market Challengers",
                "kind": "group",
                "category": "market",
                "role": "Opportunistically hire discounted junior/mid talent and ship leaner products to compete with incumbents",
                "authority": 2,
                "influence": 4,
                "ecosystem_tier": "external",
                "seats": ["Seed-Stage Startup CTO", "Series B VP of Engineering", "Mid-Market SaaS Founder", "AI-Native Product Lead"],
            },
            {
                "id": "ext_displaced_junior_engineers",
                "name": "Displaced Entry-Level Engineers & CS Graduates",
                "kind": "public",
                "category": "public",
                "role": "Affected job seekers pivoting to startups, indie products, freelance automation, or alternative careers",
                "authority": 1,
                "influence": 3,
                "ecosystem_tier": "external",
                "seats": ["Recent CS Graduate Job Seeker", "Laid-off Junior Developer", "Indie AI-App Builder", "Contract Full-Stack Freelancer"],
            },
            {
                "id": "ext_universities_training",
                "name": "Universities & Engineering Talent Pipelines",
                "kind": "institution",
                "category": "academic",
                "role": "Adjust computer science curricula, apprenticeship pathways, and enrollment in response to hiring shifts",
                "authority": 2,
                "influence": 3,
                "ecosystem_tier": "external",
                "seats": ["CS Department Chair", "University Career Placement Director", "Technical Bootcamp Founder"],
            },
            {
                "id": "ext_third_party_ai_vendors",
                "name": "Third-Party AI DevTool Vendors & Staffing Agencies",
                "kind": "group",
                "category": "market",
                "role": "Capture enterprise AI tooling spend and broker scarce senior/mid-level engineering talent",
                "authority": 2,
                "influence": 3,
                "ecosystem_tier": "external",
                "seats": ["AI Coding Platform Enterprise AE", "Executive Tech Recruiter", "Cloud Inference Pricing Lead"],
            },
        ]
    return [
        {
            "id": "ext_challenger_smes",
            "name": "Emerging Competitors & Challenger SMEs",
            "kind": "group",
            "category": "market",
            "role": "Exploit incumbent rigidities and capture displaced customers, talent, or niche market share",
            "authority": 2,
            "influence": 4,
            "ecosystem_tier": "external",
            "seats": ["Challenger Founder", "SME Operations Director", "Regional Market Competitor"],
        },
        {
            "id": "ext_affected_entrants_workers",
            "name": "Displaced Workers & Downstream Customers",
            "kind": "public",
            "category": "public",
            "role": "End participants absorbing price, employment, or access shocks and adapting via alternatives",
            "authority": 1,
            "influence": 3,
            "ecosystem_tier": "external",
            "seats": ["Affected Frontline Worker", "Price-Sensitive Customer", "Independent Contractor"],
        },
        {
            "id": "ext_ecosystem_vendors",
            "name": "Third-Party Ecosystem Vendors & Independent Analysts",
            "kind": "group",
            "category": "market",
            "role": "Supply substitute tools, infrastructure, or independent market pricing outside incumbent control",
            "authority": 2,
            "influence": 3,
            "ecosystem_tier": "external",
            "seats": ["Third-Party Platform Vendor", "Independent Industry Analyst", "Supply-Chain Broker"],
        },
    ]


def ensure_ecosystem_balance(
    world: Dict[str, Any],
    topic: str = "",
    *,
    min_external_share: float = 0.30,
) -> Dict[str, Any]:
    """P1-2 Anti-Echo-Chamber guard: ensure at least 30%-40% of actor nodes
    represent the external ecosystem/challengers outside the incumbent core."""
    if not isinstance(world, dict):
        return world
    nodes = list(world.get("nodes") or [])
    edges = list(world.get("edges") or [])

    # Ensure every actor node carries an explicit ecosystem_tier
    for n in nodes:
        if not isinstance(n, dict):
            continue
        if n.get("kind") == "channel":
            n["ecosystem_tier"] = "channel"
        elif n.get("ecosystem_tier") not in ("incumbent", "external"):
            n["ecosystem_tier"] = _infer_ecosystem_tier(
                str(n.get("name") or ""),
                str(n.get("kind") or "institution"),
                str(n.get("category") or "market"),
                int(n.get("authority") or 3),
                str(n.get("role") or ""),
            )

    actors = [n for n in nodes if isinstance(n, dict) and n.get("kind") != "channel"]
    if not actors:
        return world

    ext_nodes = [n for n in actors if n.get("ecosystem_tier") == "external"]
    inc_nodes = [n for n in actors if n.get("ecosystem_tier") != "external"]
    share = len(ext_nodes) / float(len(actors))
    rebalanced = False

    if share < min_external_share and inc_nodes:
        existing_ids = {n["id"] for n in nodes}
        existing_names = {str(n.get("name") or "").lower() for n in nodes}
        core_targets = sorted(inc_nodes, key=lambda x: x.get("authority", 0), reverse=True)[:2]
        templates = _external_ecosystem_templates(topic or str(world.get("topic") or ""))
        for tpl in templates:
            if (len(ext_nodes) / float(len(actors))) >= max(min_external_share, 0.33):
                break
            if tpl["id"] in existing_ids or tpl["name"].lower() in existing_names:
                continue
            new_node = dict(tpl)
            nodes.append(new_node)
            actors.append(new_node)
            ext_nodes.append(new_node)
            existing_ids.add(new_node["id"])
            rebalanced = True
            for ct in core_targets:
                edges.append({
                    "from": ct["id"],
                    "to": new_node["id"],
                    "mechanism": "market spillover & ecosystem reaction",
                    "strength": 4,
                })
                edges.append({
                    "from": new_node["id"],
                    "to": ct["id"],
                    "mechanism": "competitive pressure & talent/price feedback",
                    "strength": 3,
                })

    final_share = round(len(ext_nodes) / float(len(actors)), 3) if actors else 0.0
    world["nodes"] = nodes
    world["edges"] = edges
    world["ecosystem_balance"] = {
        "external_node_share": final_share,
        "external_count": len(ext_nodes),
        "incumbent_count": len(inc_nodes),
        "external_nodes": [n["name"] for n in ext_nodes],
        "incumbent_nodes": [n["name"] for n in inc_nodes],
        "rebalanced": rebalanced,
    }
    if rebalanced:
        logger.info(
            f"ecosystem_balance: rebalanced world to {final_share:.0%} external "
            f"({len(ext_nodes)} external / {len(inc_nodes)} incumbent)"
        )
    return world


def _validate(obj: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Coerce/clean an LLM world object; return None if it's unusable."""
    if not isinstance(obj, dict):
        return None
    raw_nodes = obj.get("nodes")
    if not isinstance(raw_nodes, list) or len(raw_nodes) < 4:
        return None

    nodes: List[Dict[str, Any]] = []
    seen_ids = set()
    for n in raw_nodes:
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or n.get("name") or "").strip()
        name = str(n.get("name") or nid).strip()
        if not nid or not name:
            continue
        # de-dup ids
        base = re.sub(r"\s+", "_", nid.lower())[:40] or "node"
        nid = base
        i = 2
        while nid in seen_ids:
            nid = f"{base}_{i}"
            i += 1
        seen_ids.add(nid)
        cat = str(n.get("category") or "").strip().lower()
        if cat not in CATEGORIES:
            cat = "market"
        kind = str(n.get("kind") or "").strip().lower()
        if kind not in ("institution", "group", "public", "channel"):
            kind = "institution"
        # channels carry the shock, they don't decide → authority floor is 0
        authority = _coerce_int(n.get("authority"), lo=0, default=(0 if kind == "channel" else 3))
        # Seats: who gets simulated inside this node. Optional — an older world
        # (or a model that omits it) leaves this empty and population_from_world
        # falls back to its generic ladder, which is exactly the behaviour this
        # field exists to replace. Deduplicated case-insensitively so a node
        # does not end up with "Deputy Director" three times.
        seats: List[str] = []
        _seen_seat = set()
        for s in (n.get("seats") or []):
            s = re.sub(r"\s+", " ", str(s or "")).strip()[:80]
            if s and s.lower() not in _seen_seat:
                _seen_seat.add(s.lower())
                seats.append(s)
        eco_tier = str(n.get("ecosystem_tier") or "").strip().lower()
        if eco_tier not in ("incumbent", "external"):
            eco_tier = _infer_ecosystem_tier(name, kind, cat, authority, str(n.get("role") or ""))
        nodes.append({
            "id": nid,
            "name": name[:80],
            "kind": kind,
            "category": cat,
            "role": str(n.get("role") or "")[:160],
            "authority": authority,
            "influence": _coerce_int(n.get("influence")),
            "ecosystem_tier": eco_tier,
            "seats": seats[:6],
        })
    if len(nodes) < 4:
        return None

    valid_ids = {n["id"] for n in nodes}
    # map any edge endpoint given by name → id
    name_to_id = {n["name"].strip().lower(): n["id"] for n in nodes}

    def _resolve(x: Any) -> Optional[str]:
        s = str(x or "").strip()
        if not s:
            return None
        low = re.sub(r"\s+", "_", s.lower())[:40]
        if low in valid_ids:
            return low
        return name_to_id.get(s.lower())

    edges: List[Dict[str, Any]] = []
    seen_pairs = set()
    for e in (obj.get("edges") or []):
        if not isinstance(e, dict):
            continue
        a, b = _resolve(e.get("from")), _resolve(e.get("to"))
        if not a or not b or a == b:
            continue
        key = (a, b)
        if key in seen_pairs:
            continue
        seen_pairs.add(key)
        edges.append({
            "from": a, "to": b,
            "mechanism": str(e.get("mechanism") or "")[:120],
            "strength": _coerce_int(e.get("strength")),
        })

    def _strlist(key, cap):
        return [str(x).strip() for x in (obj.get(key) or [])
                if isinstance(x, str) and str(x).strip()][:cap]

    return {
        "summary": str(obj.get("summary") or "")[:300],
        "domains": _strlist("domains", 8),
        "countries": _strlist("countries", 8),
        "key_variables": _strlist("key_variables", 12),
        "time_horizons": _strlist("time_horizons", 6),
        "nodes": nodes,
        "edges": edges,
    }


def _fallback_world(topic: str, analysis: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """No-LLM backstop: assemble a minimal world from the step-0 analysis
    (confirmed structure = decision-core institutions; axes = stakeholder
    groups). Edges are the obvious core→group links so the graph isn't empty."""
    analysis = analysis or {}
    nodes: List[Dict[str, Any]] = []
    seen = set()

    def _add(name, kind, cat, authority, influence, role=""):
        nid = re.sub(r"\s+", "_", str(name).strip().lower())[:40]
        if not nid or nid in seen:
            return None
        seen.add(nid)
        nodes.append({"id": nid, "name": str(name)[:80], "kind": kind,
                      "category": cat, "role": role[:160],
                      "authority": authority, "influence": influence})
        return nid

    core_ids = []
    for u in (analysis.get("structure") or []):
        if isinstance(u, dict) and u.get("name"):
            cid = _add(u["name"], "institution", "government", 5, 5, u.get("mandate", ""))
            if cid:
                core_ids.append(cid)
            for child in (u.get("children") or []):
                _add(child, "institution", "government", 4, 4)

    group_ids = []
    for ax in (analysis.get("axes") or []):
        short = str(ax).split(":")[0].split("（")[0].split("(")[0].strip()
        if short:
            gid = _add(short, "group", "market", 2, 3)
            if gid:
                group_ids.append(gid)

    # A population-angle world without a public node cannot anchor anyone: only
    # kind == 'public' agents draw a demographic record. The fallback used to
    # emit institutions and groups only, so a failed world build silently
    # disabled population anchoring for the whole run.
    angle = str(analysis.get("suggested_angle") or analysis.get("angle") or "")
    if angle == "population" or analysis.get("needs_population"):
        pid = _add("General public / households", "public", "public", 1, 4,
                   "The affected population whose reactions drive the outcome")
        if pid:
            group_ids.append(pid)

    edges = []
    for cid in core_ids:
        for gid in group_ids:
            edges.append({"from": cid, "to": gid, "mechanism": "policy → response", "strength": 3})

    return {
        "summary": analysis.get("summary") or topic,
        "domains": analysis.get("domains") or [],
        # Carry the country through: population_pack.resolve() reads this, and
        # a hardcoded [] meant the pack could never be selected on this path.
        "countries": [str(c) for c in (analysis.get("countries") or []) if str(c).strip()],
        "key_variables": [],
        "time_horizons": ["immediate (~1mo)", "short (~6mo)", "long (~2yr)"],
        "nodes": nodes,
        "edges": edges,
        "_fallback": True,
    }


def _ontology_hint(ontology: Optional[Dict[str, Any]]) -> str:
    """Render the ontology's entity/edge types as grounding context for the
    world prompt. Accepts either the raw ontology dict or one wrapped under an
    'ontology' key. Returns '' when there's nothing usable."""
    if not isinstance(ontology, dict):
        return ""
    root = ontology.get("ontology") if isinstance(ontology.get("ontology"), dict) else ontology
    ents = root.get("entity_types") or root.get("entities") or []
    edges = root.get("edge_types") or root.get("edges") or root.get("relations") or []
    def _names(items):
        out = []
        for it in items:
            if isinstance(it, dict):
                nm = it.get("name") or it.get("type") or it.get("label")
                if nm:
                    out.append(str(nm))
            elif it:
                out.append(str(it))
        return out
    en, ed = _names(ents), _names(edges)
    if not en and not ed:
        return ""
    parts = ["\nThis topic's ontology has already been generated. INSTANTIATE it —"
             " the world's nodes should be concrete instances of these entity types,"
             " and the influence edges should realise these relation types:"]
    if en:
        parts.append("Entity types: " + ", ".join(en[:30]))
    if ed:
        parts.append("Relation types: " + ", ".join(ed[:30]))
    return "\n".join(parts)


def public_marginals(topic: str,
                     countries: Optional[List[str]] = None,
                     public_labels: Optional[List[str]] = None,
                     complete_fn: Optional[CompleteFn] = None) -> Dict[str, Any]:
    """Generate demographic marginals for the PUBLIC AFFECTED by a topic — even
    when the topic isn't a 'population-angle' one.

    This is what makes population anchoring (microsimulation, the CBO method)
    work for GOVERNMENT / COMPANY impact topics: the decision is institutional,
    but the IMPACT lands on a public whose income/region/age distribution
    decides who wins and who loses. So whenever the world has an affected
    'public' node, we give it a real demographic distribution to sample from.

    Returns {dimension: {bucket: share}} (shares>0), or {} on failure."""
    if complete_fn is None:
        try:
            from .llm_adapter import complete as complete_fn  # type: ignore
        except ImportError:
            return {}
    if complete_fn is None:
        return {}
    # Does the topic name a real place, or only a placeholder? "Fit the
    # country's REAL population" is a coherent instruction for Germany and an
    # incoherent one for "Regional (Generic)" — and a model handed the second
    # still has to produce something, so it reaches for the country it has seen
    # most. A shipped country-less run came back with South / West / Midwest /
    # Northeast: US Census divisions, on a topic with no country at all. The
    # provenance tag said "estimated" and was believed, but the report still
    # wore one specific country's administrative geography.
    try:
        from . import population_pack as _pp
        located = _pp.locatable_country(countries)
    except Exception:  # noqa: BLE001
        located = None

    if located:
        cty = located
        scope = ("Fit the REAL population of this country. 'region' means that "
                 "country's own actual regions.")
    else:
        cty = "not identified — the topic names no specific country"
        scope = (
            "No country is known, so you MUST NOT use any country's "
            "administrative geography. Naming real divisions of a specific "
            "country (US Census regions such as South/Midwest/Northeast, "
            "English regions, German Länder, Chinese provinces) would dress an "
            "unanchored estimate as one country's real data. Use "
            "country-neutral strata instead: settlement type (urban / suburban "
            "/ rural), income quintile, age band, education level, employment "
            "status. Prefer dimensions the topic itself makes relevant."
        )
    who = "; ".join(str(p) for p in (public_labels or []) if str(p).strip()) or "the general public affected"
    sys = (
        "You design realistic demographic marginals for the PUBLIC affected by a "
        "topic. Output ONLY JSON of the form {\"dimension\": {\"bucket\": share}}, "
        "with 2-4 dimensions (e.g. income band / age band / settlement type), "
        "each bucket share in 0~1 and each dimension's shares summing to ≈1. "
        f"{scope} All dimension and bucket names in ENGLISH."
    )
    user = (f"Topic: {topic}\nCountry/region: {cty}\nAffected public: {who}\n"
            "Design demographic marginals for THIS affected public. Output ONLY the JSON object.")
    try:
        raw = complete_fn(sys, user) or ""
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        obj = json.loads(m.group(0)) if m else {}
        out: Dict[str, Any] = {}
        if isinstance(obj, dict):
            for dim, buckets in obj.items():
                if isinstance(buckets, dict) and buckets:
                    clean = {str(k): float(v) for k, v in buckets.items()
                             if isinstance(v, (int, float)) and float(v) > 0}
                    if clean:
                        out[str(dim)] = clean
        if out:
            logger.info(f"public_marginals: generated {list(out.keys())} for affected public")
        return out
    except Exception as e:  # noqa: BLE001
        logger.warning(f"public_marginals failed: {e}")
        return {}


# ── Institution nomenclature check ────────────────────────────────────
#
# The complaint this exists for: a report about a foreign country naming its
# institutions the way a translator would, not the way that country does. The
# reader recognises it instantly and stops trusting the rest.
#
# Two rules, both chosen for PRECISION over recall — a false positive costs an
# extra world-build call, so the checks only fire where the name is definitely
# wrong rather than merely suspicious.

# Bare templates that are NEVER a real body's name in any country: every
# central bank, statistics agency and revenue service has a proper name
# (People's Bank of China, IRS, ONS, Bangko Sentral ng Pilipinas). Deliberately
# excludes "Ministry of X" — that IS the correct English name in Brazil, China,
# Vietnam, the UAE and most of the world, so it is handled only by the
# _NO_MINISTRY_COUNTRIES rule below, where it is definitely wrong.
_BARE_INSTITUTION_TEMPLATES = frozenset({
    "central bank", "the central bank", "national bank", "reserve bank",
    "the reserve bank", "national statistics office", "national statistical office",
    "statistics office", "statistics bureau", "national audit office",
    "competition authority", "financial regulator", "tax authority",
    "revenue authority", "customs authority", "securities regulator",
    "energy regulator", "telecom regulator", "banking regulator",
})

# Countries whose executive departments are NOT called ministries. Naming a
# "Ministry of X" in any of these is wrong regardless of the X. Kept short and
# certain; a country absent from this list is simply not checked by this rule.
_NO_MINISTRY_COUNTRIES = frozenset({
    "united states", "united states of america", "usa", "us",
    "united kingdom", "uk", "great britain", "britain",
    "philippines", "the philippines",
    "canada", "australia", "new zealand", "ireland", "hong kong",
})

_MINISTRY_RE = re.compile(r"\bministr(?:y|ies)\b", re.I)


def generic_institution_names(world: Optional[Dict[str, Any]]) -> List[str]:
    """Institution names that do not match how this country names its bodies.

    Returns [] when the world names no country — the generic escape hatch is
    legitimate there, and there is nothing to be inconsistent with.
    """
    if not isinstance(world, dict):
        return []
    raw_countries = [str(c).strip() for c in (world.get("countries") or [])
                     if str(c).strip()]
    if not raw_countries:
        return []
    # Placeholder settings ("Country A", "Host Country", "Steeland",
    # "Regional (Generic)") are not places, and generic institutions are the
    # CORRECT answer for them. population_pack already knows how to tell a real
    # country from a label, so reuse that rather than keeping a second list.
    try:
        from . import population_pack as _pp
        if _pp.locatable_country(raw_countries) is None:
            return []
    except Exception:  # noqa: BLE001
        pass
    countries = [c.lower() for c in raw_countries]
    # The ministry rule needs ONE country. A multi-country topic legitimately
    # says things like "ASEAN-5 Finance Ministries", and there is no single
    # nomenclature to hold it to.
    no_ministry = (len(countries) == 1
                   and countries[0] in _NO_MINISTRY_COUNTRIES)
    bad: List[str] = []
    for n in (world.get("nodes") or []):
        if not isinstance(n, dict) or n.get("kind") != "institution":
            continue
        name = str(n.get("name") or "").strip()
        if not name:
            continue
        low = re.sub(r"\s+", " ", name).lower().strip(" .")
        if low in _BARE_INSTITUTION_TEMPLATES:
            bad.append(name)
        elif no_ministry and _MINISTRY_RE.search(name):
            bad.append(name)
    return bad


def infer_country_from_institutions(
        nodes: Optional[List[Dict[str, Any]]] = None,
        complete_fn: Optional[CompleteFn] = None) -> Optional[str]:
    """Read the country back off the institutions the world actually contains.

    The world model answers `countries` and builds `nodes` in one call, and the
    two can disagree. A shipped run on "a 30% spike in REGIONAL energy prices …
    across the region" answered `["Regional (Generic)"]` — an honest reading of
    a country-less prompt — and then populated the world with the Financial
    Conduct Authority, the Competition and Markets Authority and a National
    Statistics Office. Those are specifically British bodies, not generic ones.
    The label said nowhere; the world said Britain.

    That cost the whole population layer. "Regional (Generic)" matches no alias
    and yields no ISO3, so `resolve()` returned None and all 36 public agents
    were built from LLM_ESTIMATED demographics — zero observed dimensions —
    while UN WPP data for GBR sat in the pack unused.

    Asking a model rather than matching a name list is deliberate. A lookup
    table of institution → country only ever knows the bodies someone already
    entered; the world model invents new ones every run, so the table would
    miss exactly the cases it was added for. The answer is validated by
    `population_pack.resolve()` downstream, so a wrong or invented country name
    simply fails to resolve and the run stays estimated — the same place it
    would have landed without this call.

    Returns a country name, or None when the institutions are genuinely generic.
    """
    names = [str(n.get("name")).strip()
             for n in (nodes or [])
             if isinstance(n, dict) and n.get("kind") == "institution"
             and str(n.get("name") or "").strip()]
    if not names:
        return None
    if complete_fn is None:
        try:
            from .llm_adapter import complete as complete_fn  # type: ignore
        except ImportError:
            return None
    if complete_fn is None:
        return None

    sys_p = (
        "You identify which single country a set of institutions belongs to. "
        'Output ONLY JSON: {"country": "<English country name>"} or '
        '{"country": null}.\n'
        "Answer with a country ONLY when the names are specific to it — a real "
        "national body (e.g. 'Financial Conduct Authority' is the UK's; "
        "'Bundesbank' is Germany's). Generic titles that most countries have "
        "(Ministry of Finance, Central Bank, National Statistics Office) are "
        "NOT evidence on their own. If the set spans several countries, or is "
        "generic, answer null. Answering null is correct and expected; a wrong "
        "country is far worse than none."
    )
    user_p = ("Institutions in this world:\n"
              + "\n".join(f"- {n}" for n in names[:25])
              + "\n\nWhich single country are these specific to? Output ONLY "
                "the JSON object.")
    try:
        raw = complete_fn(sys_p, user_p) or ""
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        obj = json.loads(m.group(0)) if m else {}
        country = obj.get("country") if isinstance(obj, dict) else None
        if not isinstance(country, str) or not country.strip():
            return None
        country = country.strip()
        # A model that ignores the null instruction tends to reach for a word
        # already in the prompt rather than a country.
        if country.lower() in ("null", "none", "n/a", "unknown", "generic",
                               "regional", "various", "multiple"):
            return None
        return country
    except Exception as e:  # noqa: BLE001
        logger.warning(f"infer_country_from_institutions failed: {e}")
        return None


def _document_grounding(doc_text: Optional[str] = None,
                        real_entities: Optional[List[str]] = None) -> str:
    """Build the grounding block that ties the world to the user's uploaded data.

    Two sources, one channel — this is the single place external data enters the
    world (build_world stays the ONLY graph; nothing else draws a competing one):
      • real_entities — concrete names a heavier extractor (e.g. Zep) pulled from
        a long document; strongest signal, listed first.
      • doc_text — raw document text (truncated); used directly for short/medium
        documents the LLM can read in one shot.
    Returns '' when neither is present (topic-only run → generic world)."""
    parts: List[str] = []
    if real_entities:
        names = [str(e).strip() for e in real_entities if str(e).strip()]
        # de-dup preserving order
        seen = set()
        uniq = [n for n in names if not (n.lower() in seen or seen.add(n.lower()))]
        if uniq:
            parts.append(
                "\nThese REAL entities were extracted from the user's uploaded "
                "document. PREFER them as the world's nodes and route the influence "
                "edges through the relationships among them (add outside actors only "
                "if essential to the causal chain):\n" + ", ".join(uniq[:80]))
    if doc_text:
        txt = str(doc_text).strip()
        if txt:
            snippet = txt[:6000]
            parts.append(
                "\nThe user uploaded a document — GROUND the world in it: prefer the "
                "institutions, organizations and people actually named below as the "
                "world's nodes, and base influence edges on relationships it "
                "describes, rather than building a generic world from topic "
                "knowledge alone.\n--- DOCUMENT (verbatim) ---\n" + snippet
                + ("\n…(truncated)" if len(txt) > 6000 else "")
                + "\n--- END DOCUMENT ---")
    return "".join(parts)


def _parse_world_json(raw: str) -> Optional[Dict[str, Any]]:
    """Extract the world object from a model reply, surviving truncation.

    A greedy r"\\{.*\\}" match spans from the first brace to the LAST one in the
    string; when the reply is cut off mid-object that last brace belongs to an
    inner node, so the slice is malformed and the whole world is lost. Here we
    take the balanced object when there is one, and otherwise salvage the
    complete prefix (every node that finished writing) rather than discarding
    a nearly-complete world.
    """
    if not raw:
        return None
    start = raw.find("{")
    if start < 0:
        return None
    body = raw[start:]
    # Balanced scan — stop at the brace that closes the opening one.
    depth, in_str, esc = 0, False, False
    for i, ch in enumerate(body):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(body[:i + 1])
                except json.JSONDecodeError:
                    break
    try:
        from ..utils.llm_client import _salvage_truncated_json
    except ImportError:  # pragma: no cover - standalone import path
        return None
    obj = _salvage_truncated_json(body)
    if isinstance(obj, dict):
        logger.warning(f"build_world: reply was truncated ({len(raw)} chars); "
                       f"salvaged {len(obj.get('nodes') or [])} complete nodes")
        return obj
    return None


def build_world(topic: str,
                analysis: Optional[Dict[str, Any]] = None,
                complete_fn: Optional[CompleteFn] = None,
                ontology: Optional[Dict[str, Any]] = None,
                doc_text: Optional[str] = None,
                real_entities: Optional[List[str]] = None,
                population_vocabulary: Optional[str] = None) -> Dict[str, Any]:
    """Reconstruct the social world behind `topic`.

    `analysis` is the step-0 scoping output (angle / structure / axes / summary);
    it seeds the fallback and gives the LLM context. `ontology` is the schema
    produced by the ontology_generation step (entity_types / edge_types) — when
    present it grounds the world so the concrete institutions/groups/channels
    instantiate the ontology's types rather than being invented from scratch.
    `doc_text` is the plain text of the user's uploaded document — when present
    the world is GROUNDED in it: the LLM is told to prefer the real institutions,
    organizations and people actually named in the document as the world's nodes,
    and to base influence edges on relationships it describes, instead of building
    a generic world from topic knowledge alone. (This is the single grounding
    channel: a heavier extractor like Zep, for very long documents, would feed
    real entities in HERE rather than building a competing graph.)
    `complete_fn(system, user)` is injected for testability; defaults to the
    shared LLM adapter.

    Always returns a world dict (never None) — falls back to a structural world
    assembled from `analysis` if the LLM is unavailable or returns junk, so the
    pipeline never stalls.
    """
    analysis = analysis or {}
    if complete_fn is None:
        try:
            import functools
            from .llm_adapter import complete as _complete  # type: ignore
            # The world model is the LONGEST structured output in the pipeline
            # (dozens of nodes + an edge list). llm_adapter.complete defaults to
            # max_tokens=800, which was chosen for short persona/survey calls;
            # inheriting it here truncated the JSON mid-object at ~2.8-3.0k chars
            # and sent every complex topic down the structural fallback.
            complete_fn = functools.partial(_complete, max_tokens=8000)
        except ImportError:
            complete_fn = None

    angle = str(analysis.get("suggested_angle") or analysis.get("angle") or "population")

    if complete_fn is not None:
        ctx = ""
        if analysis.get("structure"):
            ctx += ("\nThe decision core is already confirmed — these MUST be the "
                    "high-authority upstream nodes:\n"
                    + json.dumps(analysis["structure"], ensure_ascii=False))
        _onto_ctx = _ontology_hint(ontology)
        if _onto_ctx:
            ctx += _onto_ctx
        _doc_ctx = _document_grounding(doc_text, real_entities)
        if _doc_ctx:
            ctx += _doc_ctx
        # The real attribute vocabulary of the population pool this topic will
        # be anchored to. Without it the model invents its own labels for the
        # public split ("below 80% AMI", "sceptical households") — sound
        # English that matches no column, so the node cannot narrow who is
        # drawn into it and the split becomes decorative.
        if population_vocabulary:
            ctx += ("\n" + population_vocabulary +
                    "\nName every public node after one of those values, using "
                    "the label verbatim (e.g. 'Households earning $15k-35k', "
                    "'Adults 65-74', 'Households with Low confidence in "
                    "government'). Do not split the public on any attribute "
                    "absent from that list, however relevant it seems — there "
                    "is no data behind it, so the group would be a name only.\n")
        user = (f"Topic: {topic}\nAnalysis angle: {angle}\n{ctx}\n"
                "Build the world now. Output ONLY the JSON object.")
        try:
            raw = complete_fn(_WORLD_SYS, user) or ""
            world = _validate(_parse_world_json(raw))
            # Generic-nomenclature retry. A world that names a country and then
            # fills itself with template ministries is wrong in a way a local
            # reader spots instantly — shipped examples: the UNITED STATES with
            # a "Ministry of Finance" and a "Ministry of Energy" (it is the
            # Department of the Treasury and the Department of Energy), and the
            # PHILIPPINES with a "Ministry of Finance" and a "Ministry of
            # Foreign Affairs" (both are Departments there). Measured over 14
            # shipped worlds, 6 of 10 Vietnamese institutions and 7 of 10
            # Philippine ones came out of the same generic template.
            #
            # One retry, naming the offenders. Best-effort: if the second world
            # is unusable the first still ships, because a world with awkward
            # institution names beats no world at all.
            if world:
                _bad = generic_institution_names(world)
                if _bad:
                    logger.warning(
                        f"build_world: {len(_bad)} institution(s) use generic "
                        f"nomenclature for {world.get('countries')}: "
                        f"{', '.join(_bad[:4])} — retrying once")
                    _retry_user = (
                        user + "\n\nYour previous world named the country "
                        f"{world.get('countries')} but used generic template "
                        "titles for these bodies:\n"
                        + "\n".join(f"- {n}" for n in _bad)
                        + "\nReplace each with the body that ACTUALLY holds that "
                        "remit in that country, under the name and acronym that "
                        "country uses. Keep everything else about the world the "
                        "same. Output ONLY the JSON object.")
                    try:
                        _w2 = _validate(_parse_world_json(
                            complete_fn(_WORLD_SYS, _retry_user) or ""))
                        if _w2 and len(generic_institution_names(_w2)) < len(_bad):
                            logger.info(
                                f"build_world: retry cut generic names "
                                f"{len(_bad)} -> {len(generic_institution_names(_w2))}")
                            world = _w2
                    except Exception as _e:  # noqa: BLE001
                        logger.warning(f"build_world nomenclature retry failed: {_e}")
        except Exception as e:  # noqa: BLE001
            logger.warning(f"build_world LLM step failed: {e} "
                           f"(raw output {len(raw) if 'raw' in dir() else 0} chars)")
            world = None
        if world:
            world["topic"] = topic
            world["angle"] = angle
            # Scoping already identified the country; don't lose the anchor just
            # because the world JSON omitted it.
            if not world.get("countries") and analysis.get("countries"):
                world["countries"] = [str(c) for c in analysis["countries"]
                                      if str(c).strip()]
            world = ensure_ecosystem_balance(world, topic)
            n_core = sum(1 for x in world["nodes"] if x["authority"] >= 4)
            logger.info(f"build_world: {len(world['nodes'])} nodes "
                        f"({n_core} decision-core), {len(world['edges'])} influence edges")
            return world

    logger.info("build_world: using structural fallback (no LLM / invalid output)")
    world = _fallback_world(topic, analysis)
    world["topic"] = topic
    world["angle"] = angle
    world = ensure_ecosystem_balance(world, topic)
    return world


def decision_core(world: Dict[str, Any], min_authority: int = 4) -> List[Dict[str, Any]]:
    """The upstream deciders — nodes whose formal authority clears the bar."""
    return [n for n in (world.get("nodes") or []) if n.get("authority", 0) >= min_authority]


# PRODUCT DECISION (2026-07): output is English-only — these bucket names
# surface in the KG legend, ontology entity types and agents' source_entity_type.
_CATEGORY_LABEL = {
    "government": "Government Agency", "financial": "Financial Institution",
    "market": "Market Participant", "international": "International Organization",
    "media": "Media", "academic": "Academia / Think Tank",
    "public": "Public",
}


def world_to_ontology(world: Dict[str, Any]) -> Dict[str, Any]:
    """Derive an ontology (entity_types + edge_types) FROM the world model, so
    the world is the single source of truth and the separate ontology step can
    be skipped. entity_types are the buckets that also colour the KG (decision
    core / transmission channels / each category); edge_types are the distinct
    influence mechanisms. Shape matches what consumers expect:
        {"entity_types": [{name, description, examples}], "edge_types": [{name}]}
    """
    nodes = world.get("nodes") or []
    edges = world.get("edges") or []
    ent: Dict[str, Dict[str, Any]] = {}
    for n in nodes:
        if n.get("kind") == "channel":
            key, desc = "Transmission Variable", "Variables the shock flows through (FX, rates, capital flows, etc.)"
        elif n.get("authority", 0) >= 4:
            key, desc = "Decision Core", "Upstream decision-making institutions that determine the outcome"
        else:
            key = _CATEGORY_LABEL.get(n.get("category"), n.get("category") or "Actor")
            desc = f"{key} · {n.get('role', '')}"[:120]
        slot = ent.setdefault(key, {"name": key, "description": desc, "examples": []})
        if len(slot["examples"]) < 5 and n.get("name"):
            slot["examples"].append(n["name"])
    seen, et = set(), []
    for e in edges:
        m = (str(e.get("mechanism") or "").strip()[:40]) or "influences"
        if m in seen:
            continue
        seen.add(m)
        et.append({"name": m})
        if len(et) >= 12:
            break
    return {"entity_types": list(ent.values()), "edge_types": et}
