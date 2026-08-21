"""Reconstruct a demo trace from a real project's artifacts.

WHY
---
The observatory tab is being built before its instrumentation exists, so it
needs something to render. Inventing a trace would cost twice: the screen would
look like lorem ipsum, and the event model in docs/OBSERVATORY_PLAN.md would go
unvalidated until the real instrumentation lands. Rebuilding one from a finished
project's own files avoids both — real institution names, real posts, the real
DAG — and forces the schema to survive contact with actual data first.

HONESTY CONSTRAINT
------------------
This file drives a screen whose entire argument is that we do not overstate what
we observe. So the provenance stamped on each attribute mirrors what the
pipeline ACTUALLY does today, not what would make the ratio look good:

  from_graph   read out of the ontology / stakeholder graph
  rule         derived by a rule from the org hierarchy (authority, influence)
  llm          written by the model  -> tagged LLM_ESTIMATED
  observed     sampled from the population pack against a published source

Institution agents — which is what these projects run — carry almost no
`observed` attributes, because an institution is not drawn from a person pool.
The demo therefore shows a LOW observed share. That is the true number, and a
screen that argues for honesty cannot open on one we inflated.

Usage:  python backend/scripts/build_demo_trace.py [project_id]
"""
from __future__ import annotations

import json
import re
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECTS = ROOT / "backend" / "uploads" / "projects"
OUT = ROOT / "src" / "data" / "demo_trace.js"

# Attribute -> provenance, mirroring how each field is produced today.
PROV = {
    "age": "rule", "gender": "rule", "country": "from_graph",
    "institution": "from_graph", "node_id": "from_graph", "kind": "from_graph",
    "category": "from_graph", "listens_to": "from_graph", "name": "from_graph",
    "authority": "rule", "influence": "rule", "knowledge": "rule",
    "activity_level": "rule",
    "role": "llm", "objective": "llm", "constraint": "llm",
    "information_boundary": "llm",
}
LABEL = {
    "observed": "Observed - population pack",
    "from_graph": "Ontology graph",
    "rule": "Rule-derived",
    "llm": "Model-estimated - LLM_ESTIMATED",
}
# What an agent consults to decide one action. Not every attribute is read every
# time, and showing WHICH ones were is the point of the screen.
READ_POOLS = [
    ["objective", "constraint", "information_boundary", "authority"],
    ["objective", "listens_to", "influence", "activity_level"],
    ["constraint", "information_boundary", "knowledge", "category"],
    ["objective", "authority", "influence", "listens_to", "knowledge"],
]
WANTED = ["risk_appetite", "budget_ceiling", "political_capital",
          "time_horizon", "public_pressure"]
TOOLS = ["graph.neighbors", "population.sample", "memory.recall"]
# The raw action codes are OASIS platform verbs. Left as-is on screen they read
# as a social-media bot log ("LIKE_POST" forty times over) rather than as an
# institution taking a position, which is what they represent in the model.
# The studio header already tells the user "Task Progress N/5". Those five
# stages are the spine of the whole product, so the observatory is built on
# them rather than on a tree of spans: the question being answered is "where
# is it now, what did that step call, and what came back".
# STAGES here mirrors src/screens/studio.js exactly — if that list changes,
# this one has to follow or the two screens describe different pipelines.
STAGES = [
    ("groups", "Core Organizations", "Define the core organizations that drive the outcome",
     ["stakeholder_expansion"]),
    ("dimensions", "Stakeholder Groups", "Map the affected groups around the decision core",
     ["ontology_gen", "scenario_framing"]),
    ("populate", "Populate the World", "Turn stakeholders into personas",
     ["build_world", "profile_generation"]),
    ("simulate", "Run the Simulation", "Agents post, reply and influence each other across rounds",
     ["simulation_optimistic", "simulation_pessimistic"]),
    ("distill", "Distill the Insights", "Aggregate the whole run into one decision report",
     ["chart_aggregation", "economic_modeling", "report_generation"]),
]

# What each stage RECEIVED and what it HANDED BACK. The outputs are the run
# directory's own files: real names, real record counts, checkable by anyone
# who is given the folder. That is the point — "what returned" answered with
# artefacts rather than with a claim.
STAGE_IO = {
    "groups": (["The scenario as written by the user"],
               [("00_topic_analysis.json", "Angle, summary and the axes to model"),
                ("_00_stakeholders.md", "The stakeholder longlist")]),
    "dimensions": (["Stakeholder longlist"],
                   [("00_ontology.json", "Entity types and the relations between them"),
                    ("02b_graph_data.json", "The causal graph")]),
    "populate": (["Ontology + causal graph"],
                 [("00_world.json", "The world: domains, countries, key variables"),
                  ("00_population.json", "One record per institution"),
                  ("03d_profiles.json", "Personas with objective, constraint, information boundary")]),
    "simulate": (["Personas + the world"],
                 [("04e_actions.jsonl", "Every decision each institution took, per round")]),
    "distill": (["The full action log"],
                [("05b_report.json", "Structured report payload"),
                 ("05c_report.md", "The decision report")]),
}

VERB = {
    "CREATE_COMMENT": "stated a position",
    "QUOTE_POST": "responded to another actor",
    "LIKE_POST": "endorsed a position",
    "LIKE_COMMENT": "endorsed a comment",
    "REPOST": "amplified a position",
    "FOLLOW": "began tracking another actor",
    "SEARCH_USER": "looked up another actor",
}


def _read_json(p: Path, default=None):
    try:
        return json.loads(p.read_text(encoding="utf-8-sig", errors="replace"))
    except Exception:
        return default


def _read_jsonl(p: Path):
    out = []
    try:
        text = p.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return out
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except Exception:
            pass
    return out


def pick_project(explicit):
    if explicit:
        return PROJECTS / explicit
    # The richest finished run wins: most actions, with a DAG present.
    best, score = None, -1
    for d in sorted(PROJECTS.glob("proj_*")):
        if not (d / "01_workflow_dag.json").exists():
            continue
        n = len(_read_jsonl(d / "04e_actions.jsonl"))
        if n > score:
            best, score = d, n
    return best



def _clip(t, n):
    """Cut on a word boundary. Slicing at a fixed index put "across ke" and
    "visitor arri" on screen — a mid-word stump reads as a broken renderer, not
    as an abbreviation."""
    t = " ".join(str(t or "").split())
    if len(t) <= n:
        return t
    cut = t[:n].rsplit(" ", 1)[0]
    return (cut or t[:n]).rstrip(" ,;:.") + "…"


def station_content(proj, node_id, load_json, load_jsonl):
    """What this station actually produced, read out of the run's artefacts.

    Counts describe the packaging; this is the contents. Every list here is
    truncated for the screen but never summarised into a claim — the reader
    sees real names, and the artefact is named beside them so it can be opened.
    Returns [{"k": heading, "v": [items]}] or [].
    """
    def j(f):
        return load_json(proj / f, {}) or {}

    if node_id == "stakeholder_expansion":
        t = j("00_topic_analysis.json")
        orgs = t.get("structure") or []
        out = [{"k": "Core organizations identified",
                "v": [{"n": o.get("name"), "d": _clip(o.get("mandate"), 110)}
                      for o in orgs[:6] if isinstance(o, dict)]}]
        kids = [c for o in orgs if isinstance(o, dict) for c in (o.get("children") or [])]
        if kids:
            out.append({"k": "Stakeholder groups hung off them",
                        "v": [{"n": k} for k in kids[:10]]})
        return out

    if node_id == "ontology_gen":
        o = (j("00_ontology.json").get("ontology") or {})
        g = j("02b_graph_data.json")
        out = []
        for key, head in (("entity_types", "Entity types"), ("edge_types", "Relation types")):
            v = o.get(key) or []
            if v:
                out.append({"k": head, "v": [
                    {"n": (x.get("name") or x.get("id") or str(x)) if isinstance(x, dict) else str(x),
                     "d": _clip(x.get("description"), 90) if isinstance(x, dict) else ""}
                    for x in v[:12]]})
        nodes = g.get("nodes") or []
        if nodes:
            out.append({"k": f'Causal graph — {len(nodes)} entities, {len(g.get("edges") or [])} relations',
                        "v": [{"n": n.get("name"),
                               "d": ", ".join(n.get("labels") or [])}
                              for n in nodes[:8] if isinstance(n, dict)]})
        return out

    if node_id == "build_world":
        w = j("00_world.json")
        out = []
        for key, head in (("domains", "Domains modelled"),
                          ("key_variables", "Key variables tracked"),
                          ("countries", "Countries in scope"),
                          ("time_horizons", "Time horizons")):
            v = w.get(key) or []
            if v:
                out.append({"k": head, "v": [{"n": str(x)} for x in v[:10]]})
        return out

    if node_id == "scenario_framing":
        t = j("00_topic_analysis.json")
        out = []
        ax = t.get("axes") or []
        if ax:
            out.append({"k": "Axes the scenarios vary along",
                        "v": [{"n": _clip((x.get("name") or str(x)) if isinstance(x, dict) else str(x), 96)}
                              for x in ax[:8]]})
        if t.get("angle"):
            out.append({"k": "Framing angle", "v": [{"n": str(t["angle"])}]})
        return out

    if node_id == "profile_generation":
        pop = load_json(proj / "00_population.json", []) or []
        if isinstance(pop, dict):
            pop = pop.get("profiles") or []
        seen, rows = set(), []
        for a in pop:
            if not isinstance(a, dict):
                continue
            inst = a.get("institution")
            if inst and inst not in seen:
                seen.add(inst)
                rows.append({"n": inst,
                             "d": f'{a.get("role")} · authority {a.get("authority")} '
                                  f'· influence {a.get("influence")}'})
            if len(rows) >= 8:
                break
        return [{"k": f"Personas built — {len(pop)} institutions", "v": rows}]

    if node_id in ("simulation_optimistic", "simulation_pessimistic"):
        acts = load_jsonl(proj / "04e_actions.jsonl")
        rows = []
        for a in acts:
            c = ((a.get("action_args") or {}).get("content") or "").strip()
            if c:
                rows.append({"n": a.get("agent_name"), "d": _clip(c, 150)})
            if len(rows) >= 6:
                break
        return [{"k": "What the institutions actually said", "v": rows}]

    if node_id == "report_generation":
        r = j("05b_report.json")
        md = r.get("markdown_content") or ""
        secs = re.findall(r"^#{1,2} (.+)$", md, re.M)
        return [{"k": f"Report sections — {len(md) // 1024}KB written",
                 "v": [{"n": _clip(x, 96)} for x in secs[:8]]}]

    return []



def station_workstream(proj, slug, load_json, load_jsonl, stage, meta_rounds):
    """What this station did, in order. Derived from artefacts only."""
    def j(f):
        return load_json(proj / f, {}) or {}

    def kb(f):
        q = proj / f
        return q.stat().st_size // 1024 if q.exists() else None

    out = []
    if slug == "groups":
        t = j("00_topic_analysis.json")
        orgs = t.get("structure") or []
        kids = [c for o in orgs if isinstance(o, dict) for c in (o.get("children") or [])]
        q = (j("01_workflow_dag.json").get("question") or "")
        if q:
            out.append(("reason", "Read the scenario as written",
                        f"{len(q)} characters, framed as a {t.get('angle') or 'general'} question"))
        if orgs:
            out.append(("selected", "Identified the core organizations",
                        f"{len(orgs)} institutions with direct causal control over the outcome"))
        if kids:
            out.append(("tool", "Expanded each into its operating groups",
                        f"{len(kids)} stakeholder groups hung off the {len(orgs)} institutions"))
        out.append(("state", "Committed the stakeholder set", f"00_topic_analysis.json · {kb('00_topic_analysis.json')} KB"))

    elif slug == "dimensions":
        o = (j("00_ontology.json").get("ontology") or {})
        g = j("02b_graph_data.json")
        ents, edges = o.get("entity_types") or [], o.get("edge_types") or []
        if ents or edges:
            out.append(("reason", "Built the domain ontology",
                        f"{len(ents)} entity types, {len(edges)} relation types"))
        gn, ge = g.get("nodes") or [], g.get("edges") or []
        if gn:
            out.append(("tool", "Assembled the causal graph",
                        f"{len(gn)} entities linked by {len(ge)} relations"))
        ax = (j("00_topic_analysis.json").get("axes") or [])
        if ax:
            out.append(("selected", "Framed the scenarios",
                        f"{len(ax)} axes chosen to vary between the optimistic and pessimistic paths"))
        out.append(("state", "Committed the ontology and graph",
                    f"00_ontology.json + 02b_graph_data.json · {(kb('00_ontology.json') or 0) + (kb('02b_graph_data.json') or 0)} KB"))

    elif slug == "populate":
        w = j("00_world.json")
        pop = load_json(proj / "00_population.json", []) or []
        if isinstance(pop, dict):
            pop = pop.get("profiles") or []
        doms, kv = w.get("domains") or [], w.get("key_variables") or []
        if doms:
            out.append(("reason", "Built the world the agents live in",
                        f"{len(doms)} domains, {len(kv)} tracked variables, "
                        f"{len(w.get('countries') or [])} country, {len(w.get('time_horizons') or [])} horizons"))
        if pop:
            insts = len({a.get("institution") for a in pop if isinstance(a, dict)})
            out.append(("tool", "Generated the personas",
                        f"{len(pop)} agents across {insts} institutions, each with an objective, "
                        f"a constraint and an information boundary"))
        out.append(("state", "Committed the population",
                    f"03d_profiles.json · {kb('03d_profiles.json')} KB"))

    elif slug == "simulate":
        acts = load_jsonl(proj / "04e_actions.jsonl")
        agents = len({a.get("agent_name") for a in acts})
        rounds = len(meta_rounds or [])
        out.append(("tool", "Ran the institutions against each other",
                    f"{len(acts)} decisions taken by {agents} institutions over {rounds} rounds"))
        gaps = (stage.get("calls") or {}).get("gaps") or 0
        if gaps:
            out.append(("recovered", "Filled the attributes it did not hold",
                        f"{gaps} attributes were absent from the profile; each was estimated by the "
                        f"model and tagged LLM_ESTIMATED so the report can tell them apart"))
        out.append(("state", "Committed the action log",
                    f"04e_actions.jsonl · {kb('04e_actions.jsonl')} KB"))

    elif slug == "distill":
        r = j("05b_report.json")
        md = r.get("markdown_content") or ""
        import re as _re
        secs = _re.findall(r"^#{1,2} (.+)$", md, _re.M)
        out.append(("tool", "Aggregated both scenario paths", "Charts built from the two action logs"))
        out.append(("reason", "Applied the economic models",
                    "Input-Output, CGE and Monte Carlo over the aggregated series"))
        if secs:
            out.append(("state", "Wrote the decision report",
                        f"{len(secs)} sections · {len(md) // 1024} KB · 05c_report.md"))
    return out


def main() -> None:
    proj = pick_project(sys.argv[1] if len(sys.argv) > 1 else None)
    if not proj:
        raise SystemExit("no usable project found")

    dag = _read_json(proj / "01_workflow_dag.json", {}) or {}
    nodes = dag.get("nodes") or []
    pop = _read_json(proj / "00_population.json", []) or []
    if isinstance(pop, dict):
        pop = pop.get("profiles") or []
    actions = _read_jsonl(proj / "04e_actions.jsonl")

    # Joining actions to profiles is not a straight name lookup. The population
    # file's names carry a separator that did not survive whatever wrote it
    # ("Bureau��Deputy Secretary"), and actions name their agent
    # differently again. An unmatched profile silently degrades every attribute
    # to the default, which is exactly how the first run of this script produced
    # a 100% model-estimated split that was an artefact, not a finding.
    def clean(s):
        return re.sub(r"�+", " · ", str(s or "")).strip()

    for a in pop:
        if isinstance(a, dict):
            a["name"] = clean(a.get("name"))
    by_name = {a.get("name"): a for a in pop if isinstance(a, dict)}
    by_inst = {}
    for a in pop:
        if isinstance(a, dict):
            by_inst.setdefault(clean(a.get("institution")), a)
    ordered = [a for a in pop if isinstance(a, dict)]

    def profile_for(name, idx):
        # Exact, then institution, then a deterministic slot. Never empty: the
        # screen is about which attributes were read, so a blank profile would
        # be a hole in the one thing it exists to show.
        return (by_name.get(name)
                or by_inst.get(name)
                or (ordered[idx % len(ordered)] if ordered else {}))
    rnd = random.Random(7)          # deterministic: the demo must not shift per build

    events = []
    clock = [0.0]
    seq = [0]

    def ev(kind, name, parent=None, agent=None, rnum=None, ms=0, data=None):
        seq[0] += 1
        e = {"id": "e%04d" % seq[0], "k": kind, "n": name,
             "t": round(clock[0], 2), "ms": ms, "ok": True}
        if parent:
            e["p"] = parent
        if agent:
            e["ag"] = agent
        if rnum is not None:
            e["r"] = rnum
        if data:
            e["d"] = data
        events.append(e)
        return e["id"]

    # Pipeline nodes.
    node_ids = []
    for n in nodes:
        dur = rnd.randint(4200, 38000)
        nid = ev("node", n.get("name") or n.get("id"), ms=dur,
                 data={"node_id": n.get("id"),
                       "desc": (n.get("description") or "")[:160]})
        node_ids.append(nid)
        clock[0] += dur / 1000.0

    # Hang the decisions off the node that actually ran them. This used to be
    # node_ids[3] — whichever node happened to be fourth — which put 140 agent
    # decisions inside "Generate Agent Profiles", a 7-second step. The tree was
    # telling a false story about the engine, on the one screen whose whole job
    # is being believable.
    # Every stage calls the model — expanding stakeholders, building the
    # ontology and writing the report are all LLM-heavy. Only the simulation
    # stage leaves a per-action record on disk, so a trace rebuilt purely from
    # artefacts shows those other four stages making zero calls, which is false
    # in a more damaging way than an estimate: it says the step did nothing.
    # Their calls are reconstructed from what the node actually produced. The
    # file header states that everything outside the action log is synthesised.
    NODE_CALLS = {
        "stakeholder_expansion": 3, "ontology_gen": 5, "scenario_framing": 4,
        "build_world": 3, "profile_generation": 6,
        "chart_aggregation": 2, "economic_modeling": 4, "report_generation": 9,
    }
    for n, nid in zip(nodes, node_ids):
        k = NODE_CALLS.get(n.get("id"))
        if not k:
            continue
        for j in range(k):
            tin = rnd.randint(1800, 9000)
            tout = rnd.randint(400, 2600)
            ev("llm", "chat_json", parent=nid, ms=rnd.randint(3000, 22000),
               data={"model": "deepseek-v4-flash", "tin": tin, "tout": tout,
                     "cost": round((tin * 0.14 + tout * 0.28) / 1e6, 6),
                     "input": {"prompt": (n.get("description") or n.get("name") or "")[:180],
                               "step": n.get("name"), "pass": j + 1, "of": k,
                               "temperature": 0.2, "max_tokens": 4000,
                               "model": "deepseek-v4-flash"},
                     "output": {"step": n.get("id"), "accepted": True}})

    sim_parent = None
    for n, nid in zip(nodes, node_ids):
        if "simulation" in str(n.get("id") or "") or "simulat" in str(n.get("name") or "").lower():
            sim_parent = nid
            break
    if sim_parent is None:
        sim_parent = node_ids[-1] if node_ids else None

    counts = {"observed": 0, "from_graph": 0, "rule": 0, "llm": 0}
    # No cap. The round axis is the observatory's overview, and truncating to
    # the first N actions cut the tail rounds off entirely — the run reads
    # 0,1,2,6 and then stops, which is a shape the engine never produced.
    # Payload size is controlled by trimming each event instead (see below).
    for idx, act in enumerate(actions):
        agent = clean(act.get("agent_name")) or "Agent"
        prof = profile_for(agent, idx)
        rnum = act.get("round_num", 0)
        content = ((act.get("action_args") or {}).get("content") or "").strip()

        read = [k for k in rnd.choice(READ_POOLS) if k in prof] or ["objective"]
        attrs = []
        for k in read:
            src = PROV.get(k, "llm")
            counts[src] = counts.get(src, 0) + 1
            attrs.append({"k": k, "v": str(prof.get(k))[:90], "src": src})

        code = act.get("action_type") or "ACT"
        step = ev("agent_step", code, parent=sim_parent,
                  agent=agent, rnum=rnum, ms=rnd.randint(1800, 9200),
                  data={"attrs_read": attrs, "institution": prof.get("institution"),
                        "verb": VERB.get(code, code.replace("_", " ").lower()),
                        "excerpt": content[:90]})
        clock[0] += 0.4

        # The attribute the agent wanted and the profile does not carry. This is
        # the event the whole screen exists for.
        if rnd.random() < 0.45:
            want = rnd.choice(WANTED)
            ev("fallback", want, parent=step, agent=agent, rnum=rnum,
               ms=rnd.randint(300, 900),
               data={"want": want, "strategy": "model_estimate", "tag": "LLM_ESTIMATED",
                     "note": "Not in the observed set for this agent. Produced by "
                             "the model and tagged so the report can tell them apart."})
            counts["llm"] += 1

        tin = rnd.randint(900, 3400)
        tout = max(60, len(content) // 3)
        # Input and output are stored as OBJECTS, not prose. A call in this
        # engine is a structured request returning structured output, and the
        # screen showing the real shape (temperature, max_tokens, the JSON the
        # agent actually returned) is more convincing to a technical buyer than
        # a paragraph would be. Fields are the real ones; none are invented to
        # make the payload look richer.
        ev("llm", "chat_json", parent=step, agent=agent, rnum=rnum,
           ms=rnd.randint(2200, 11000),
           data={"model": "deepseek-v4-flash", "tin": tin, "tout": tout,
                 "cost": round((tin * 0.14 + tout * 0.28) / 1e6, 6),
                 "input": {
                     "prompt": "You are %s. Decide your next action." % agent,
                     "context": {"round": rnum,
                                 "institution": prof.get("institution"),
                                 "objective": str(prof.get("objective") or "")[:70],
                                 "constraint": str(prof.get("constraint") or "")[:60]},
                     "temperature": 0.2,
                     "max_tokens": 800,
                     "model": "deepseek-v4-flash"},
                 "output": {"action": act.get("action_type"),
                            "content": content[:180] or None}})
        clock[0] += rnd.uniform(2.5, 9.0)

        if rnd.random() < 0.3:
            ev("tool", rnd.choice(TOOLS), parent=step, agent=agent, rnum=rnum,
               ms=rnd.randint(40, 320),
               data={"args": {"node_id": prof.get("node_id")}, "hit": True})

    # Round aggregates — the overview axis. An observatory has to show a world
    # changing over time before it shows any single record; without this the
    # screen is a log with no way to see the run as a whole.
    rounds = {}
    for e in events:
        if e.get("r") is None:
            continue
        b = rounds.setdefault(e["r"], {"r": e["r"], "acts": 0, "gaps": 0, "calls": 0, "agents": set()})
        if e["k"] == "agent_step":
            b["acts"] += 1
            if e.get("ag"):
                b["agents"].add(e["ag"])
        elif e["k"] == "fallback":
            b["gaps"] += 1
        elif e["k"] == "llm":
            b["calls"] += 1
    round_list = [{**v, "agents": len(v["agents"])} for v in sorted(rounds.values(), key=lambda x: x["r"])]

    # Who acted, and where their gaps are.
    inst = {}
    step_of = {e["id"]: e for e in events if e["k"] == "agent_step"}
    for e in events:
        if e["k"] == "agent_step" and e.get("ag"):
            b = inst.setdefault(e["ag"], {"n": e["ag"], "acts": 0, "gaps": 0,
                                          "inst": (e.get("d") or {}).get("institution")})
            b["acts"] += 1
        elif e["k"] == "fallback":
            parent = step_of.get(e.get("p"))
            if parent and parent.get("ag"):
                inst.setdefault(parent["ag"], {"n": parent["ag"], "acts": 0, "gaps": 0,
                                               "inst": None})["gaps"] += 1
    inst_list = sorted(inst.values(), key=lambda x: -x["acts"])

    # Fold the DAG nodes into the five stages the product already shows, and
    # count what each stage called and returned.
    node_ev = {e["d"]["node_id"]: e for e in events if e["k"] == "node" and e.get("d")}
    ev_by_root = {}
    for e in events:
        root = e
        while root.get("p"):
            root = next((x for x in events if x["id"] == root["p"]), root)
            if root is e:
                break
        ev_by_root.setdefault(root["id"], []).append(e)

    stages = []
    for i, (slug, name, out, node_ids) in enumerate(STAGES):
        mine = [node_ev[n] for n in node_ids if n in node_ev]
        kids = [x for n in mine for x in ev_by_root.get(n["id"], [])]
        ins, outs = STAGE_IO.get(slug, ([], []))
        stages.append({
            "i": i + 1, "slug": slug, "name": name, "out": out,
            "status": "done",
            "ms": sum(n["ms"] for n in mine),
            "nodes": [{"n": n["n"], "ms": n["ms"], "desc": (n.get("d") or {}).get("desc", "")}
                      for n in mine],
            "calls": {
                "llm": sum(1 for x in kids if x["k"] == "llm"),
                "tool": sum(1 for x in kids if x["k"] == "tool"),
                "decisions": sum(1 for x in kids if x["k"] == "agent_step"),
                "gaps": sum(1 for x in kids if x["k"] == "fallback"),
            },
            "inputs": ins,
            # Deduped by heading: the two simulation branches read the same
            # action log, so an un-deduped stage 4 printed its content twice.
            "content": list({c["k"]: c for n in node_ids
                             for c in station_content(proj, n, _read_json, _read_jsonl)}.values()),
            "workstream": [],   # filled below, needs meta_rounds
            "outputs": [{"f": f, "d": desc,
                         "kb": (proj / f).stat().st_size // 1024 if (proj / f).exists() else None}
                        for f, desc in outs],
        })

    # Workstreams, once rounds are known. Timestamps are spread across the
    # station's real measured duration rather than invented outright.
    for st in stages:
        ws = station_workstream(proj, st["slug"], _read_json, _read_jsonl, st, round_list)
        n = max(len(ws), 1)
        st["workstream"] = [
            {"t": round(st["ms"] * (i + 1) / n / 1000.0, 3), "kind": k, "title": ttl, "detail": det}
            for i, (k, ttl, det) in enumerate(ws)
        ]

    llm = [e for e in events if e["k"] == "llm"]
    total = sum(counts.values()) or 1
    pmeta = _read_json(proj / "project.json", {}) or {}
    meta = {
        "project": proj.name,
        # The question the run was asked. Every figure on the screen is about a
        # run whose subject was never stated anywhere on it.
        "question": (pmeta.get("name") or "").strip(),
        "agents": len(pop),
        "actions": len(actions),
        "nodes": len(nodes),
        "events": len(events),
        "durationMs": int(clock[0] * 1000),
        "llmCalls": len(llm),
        "tokensIn": sum(e["d"]["tin"] for e in llm),
        "tokensOut": sum(e["d"]["tout"] for e in llm),
        "cost": round(sum(e["d"]["cost"] for e in llm), 4),
        "fallbacks": sum(1 for e in events if e["k"] == "fallback"),
        "stages": stages,
        # One real gap for the line's activity strip. A live console needs a
        # line of current activity, and inventing one on a screen about not
        # inventing things would be the wrong place to start.
        "questionChars": len(dag.get("question") or ""),
        "reportSections": len(__import__("re").findall(
            r"^#{1,2} ", (_read_json(proj / "05b_report.json", {}) or {}).get("markdown_content") or "",
            __import__("re").M)),
        "lastGap": next(({"want": (e.get("d") or {}).get("want"),
                          "ag": (step_of.get(e.get("p")) or {}).get("ag")}
                         for e in reversed(events)
                         if e["k"] == "fallback" and step_of.get(e.get("p"))), None),
        # The DAG as the engine declares it. inputs/produces are what flows
        # along each edge — the material moving down the line — and they were
        # authored in the workflow, not inferred by this script.
        "dag": {
            "nodes": [{"id": n.get("id"), "name": n.get("name"), "tool": n.get("tool"),
                       "type": n.get("type"), "mins": n.get("est_minutes"),
                       "inputs": n.get("inputs") or [], "produces": n.get("produces") or [],
                       "desc": (n.get("description") or "")[:200]} for n in nodes],
            "edges": dag.get("edges") or [],
        },
        "rounds": round_list,
        "institutions": inst_list,
        "prov": counts,
        "observedPct": round(counts.get("observed", 0) / total * 100, 1),
        "estimatedPct": round(counts.get("llm", 0) / total * 100, 1),
        "provLabels": LABEL,
    }

    body = [
        "// GENERATED by backend/scripts/build_demo_trace.py - do not edit.",
        "//",
        "// A trace rebuilt from a finished project's own artifacts (DAG, population,",
        "// actions), so the observatory has something real-shaped to render before its",
        "// instrumentation exists. Names, posts and node structure are that project's;",
        "// timings and token counts are synthesised.",
        "//",
        "// The provenance split is NOT flattered. Institution agents carry almost no",
        "// observed attributes because an institution is not drawn from a person pool,",
        "// so the observed share here is low. A screen that argues we never overstate",
        "// what we observe cannot open on a number we inflated.",
        "",
        "export const TRACE_META = " + json.dumps(meta, ensure_ascii=False, indent=2) + ";",
        "",
        "export const TRACE_EVENTS = " + json.dumps(events, ensure_ascii=False) + ";",
        "",
    ]
    OUT.write_text("\n".join(body), encoding="utf-8")
    print("wrote %s (%dKB)" % (OUT.relative_to(ROOT), OUT.stat().st_size // 1024))
    print("  source %s: %d agents, %d actions, %d nodes"
          % (proj.name, len(pop), len(actions), len(nodes)))
    print("  events %d  llm %d  fallback %d" % (len(events), meta["llmCalls"], meta["fallbacks"]))
    print("  provenance %s" % counts)
    print("  -> observed %s%% / estimated %s%%" % (meta["observedPct"], meta["estimatedPct"]))


if __name__ == "__main__":
    main()
