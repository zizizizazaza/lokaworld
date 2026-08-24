"""What a finished stage actually produced, read straight off its artefacts.

The observatory's "World state" pane shows the slice of the world each stage
wrote. Counts describe the packaging; this is the contents — real entity and
institution names, so a reader can check them against the artefact rather than
take a number on trust.

Why here and not in the API layer: the file is at its most reachable the moment
the node closes, and the trace is already being written at that point. Reading
it later, from a poll, would mean either a second request per stage or a scan
of a directory that has since been renamed. This costs one read of a file the
executor just wrote.

Keyed on TOOL, because WorkflowNode.id is invented by the Manager Agent per run
while `tool` is validated against AVAILABLE_TOOLS (models/workflow.py). The one
exception is the fallback: a single-agent / multi-agent node has no tool at all,
and the only handle on its artefact is the node id it is named after.

WHICH NODE WRITES WHAT — the trap this module fell into twice
------------------------------------------------------------
An extractor must only read files that exist WHEN ITS OWN NODE CLOSES:

  02b_graph_data.json          entity_extraction   (runs AFTER ontology_generation,
                                                    so _ontology cannot read it)
  04g_baseline_analytics.json  simulation_run's counterfactual baseline, and only
                               when that baseline runs — short runs skip it, so
                               chart_aggregation cannot rely on it
  node_<id>.md / .json         the agent node itself

chart_aggregation writes nothing at all: its handler emits "Charts will be built
on demand" and returns, so its summary has to compute the series rather than read
them.

Every function here is total and silent: a missing or malformed artefact
returns [], because a summary that can abort a run is worse than no summary.
"""
import json
import re
from pathlib import Path

# Bounds. These are inline in an event that a browser polls once a second, so
# the whole point is that they stay small.
_ITEMS = 10
_DESC = 110
# Hard ceiling for anything that must stay a plain string. trace._shrink turns
# any string longer than its own _INLINE_MAX (220) into {_: preview, ref: {…}}
# and pushes the full text to the blob — correct for a prompt, wrong for a
# summary line, which then reached the UI as an object and rendered as
# "[object Object]". Stay under it.
_LEAD = 200


# Inline markdown, stripped. Every extractor funnels its text through _clip,
# so this is the one place that has to know: the model writes prose with
# `**bold**`, `[links](…)` and backticks in it, and a heading it decided to
# embolden arrives as `### **1. Bull Scenario …**`. Rendered raw, those markers
# read as a formatting bug in our screen rather than as the model's own syntax.
#
# Order matters. Pairs are resolved BEFORE truncation, so a clip that lands
# mid-emphasis cannot leave an orphan marker behind; the last rule sweeps any
# run that was unpaired in the source to begin with.
_MD = (
    (re.compile(r"`{3,}[^\n]*"), " "),                       # fences
    (re.compile(r"!\[([^\]]*)\]\([^)]*\)"), r"\1"),          # image -> alt text
    (re.compile(r"\[([^\]]+)\]\([^)]*\)"), r"\1"),           # link  -> link text
    (re.compile(r"(\*\*|__)(.+?)\1", re.S), r"\2"),          # bold
    (re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", re.S), r"\1"),
    (re.compile(r"`([^`]*)`"), r"\1"),                       # inline code
    (re.compile(r"^\s{0,3}#{1,6}\s*"), ""),                  # leading hashes
    (re.compile(r"^\s{0,3}>\s*"), ""),                       # blockquote marker
    (re.compile(r"[*_]{2,}"), ""),                           # orphan runs
)


def _demark(s):
    out = str(s or "")
    for rx, rep in _MD:
        out = rx.sub(rep, out)
    return out


def _clip(s, n=_DESC):
    s = " ".join(_demark(s).split())
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def _full(s):
    """Cleaned but NOT shortened.

    For a section body, where cutting at 150 characters loses the substance the
    reader opened the node for. Left long on purpose: trace._shrink moves any
    string past its inline cap to 06_trace.blob and leaves {_: preview, ref}
    behind, which the observatory renders as a preview plus a "show the full
    text" button. So the event stays small AND the whole thing stays reachable —
    the alternative was choosing between a truncated summary and a fat event.
    """
    return " ".join(_demark(s).split())


def _j(d: Path, name: str, dflt=None):
    p = d / name
    if not p.exists():
        return dflt if dflt is not None else {}
    try:
        return json.loads(p.read_text(encoding="utf-8-sig", errors="replace"))
    except (OSError, ValueError):
        return dflt if dflt is not None else {}


def _jsonl(d: Path, name: str, limit=200):
    p = d / name
    if not p.exists():
        return []
    rows = []
    try:
        with open(p, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    continue
                if len(rows) >= limit:
                    break
    except OSError:
        return []
    return rows


def _block(head, items):
    return {"k": head, "v": items} if items else None


def _dist(head, pairs, note=None):
    """A distribution: label + count, drawn as bars by the observatory.

    Counts are what turn "41 personas" from a claim into a shape — a reader can
    see the population is spread across ten institutions and six countries
    rather than being forty copies of one archetype. `t` tells the UI to render
    bars instead of a list.
    """
    rows = [{"n": str(k), "q": int(v)} for k, v in pairs if v]
    if not rows:
        return None
    # One category is not a distribution — a single full-width bar says nothing
    # a sentence does not say better, and it invites the reader to compare it
    # against nothing. Degrade to a plain row and keep the fact.
    if len(rows) == 1:
        out = {"k": head, "v": [{"n": rows[0]["n"],
                                 "d": f'{rows[0]["q"]} — all of them'}]}
        if note:
            out["note"] = note
        return out
    out = {"k": head, "t": "dist", "v": rows}
    if note:
        out["note"] = note
    return out


def _series(head, points, note=None):
    """An ordered series over time — rounds, not categories.

    Bars say "these are categories"; a line says "this changed". Round number is
    time, so activity-per-round is a line even though the numbers are counts.
    """
    rows = [{"n": str(k), "q": int(v)} for k, v in points]
    if not rows:
        return None
    out = {"k": head, "t": "area", "v": rows}
    if note:
        out["note"] = note
    return out


def _xy(head, points, ax, note=None):
    """Two measures per item — the one shape a bar cannot carry.

    authority x influence is the question "is power concentrated in a few
    institutions or spread across many", and no ranking of either axis alone
    answers it.
    """
    rows = [{"n": str(n), "x": float(x), "y": float(y)}
            for n, x, y in points if x is not None and y is not None]
    if not rows:
        return None
    out = {"k": head, "t": "xy", "v": rows, "ax": ax}
    if note:
        out["note"] = note
    return out


def _as_list(x):
    """03d_profiles.json has been written in several shapes over time."""
    if isinstance(x, list):
        return [p for p in x if isinstance(p, dict)]
    if isinstance(x, dict):
        for k in ("profiles", "agents", "data"):
            v = x.get(k)
            if isinstance(v, list):
                return [p for p in v if isinstance(p, dict)]
    return []


def _by_name(rows):
    idx = {}
    for r in rows:
        k = str(r.get("name") or r.get("username") or "").strip().lower()
        if k and k not in idx:
            idx[k] = r
    return idx


def _tally(values):
    """Counts, most common first. Plain dict rather than Counter so the module
    keeps its stdlib-only, import-nothing-heavy shape."""
    c = {}
    for v in values:
        if v in (None, "", []):
            continue
        c[v] = c.get(v, 0) + 1
    return sorted(c.items(), key=lambda kv: -kv[1])


def _labelled(rows):
    """[{label, value}] or {label: count} -> [(label, count)], biggest first.

    chart_aggregator returns the first shape for anything a chart plots directly
    (actionmix, topvoices); other places hand back a plain dict. Accept both
    rather than making the caller know which.
    """
    pairs = []
    try:
        if isinstance(rows, dict):
            pairs = [(str(k), int(v)) for k, v in rows.items() if v]
        elif isinstance(rows, list):
            for r in rows:
                if not isinstance(r, dict):
                    continue
                k = r.get("label") or r.get("name") or r.get("agent")
                v = r.get("value") if r.get("value") is not None else r.get("count")
                if k and v:
                    pairs.append((str(k), int(v)))
    except (TypeError, ValueError):
        return []
    return sorted(pairs, key=lambda kv: -kv[1])


# A line that is prose rather than structure. Bullets, numbered items, tables,
# quotes and headings are all structure — the old check missed numbered items,
# so "How it opens" happily quoted list item 1 of a policy-lever list.
_NOT_PROSE = re.compile(r"^\s*(?:[#>|*+-]|\d+[.)]\s|\[|!\[|```|---|===)")


def _lead_para(text):
    for ln in (text or "").splitlines():
        t = ln.strip()
        if t and not _NOT_PROSE.match(ln):
            return t
    return ""


def _md_sections(text):
    """[(heading, the whole body under it)] for a markdown document.

    Was "the first real line under it", which is why a 4KB document with five
    sections showed about 150 characters per section: everything after the
    opening line was dropped before it ever reached the trace. The body is now
    accumulated to the next heading and handed over whole — see _full for why
    that does not bloat the event.
    """
    out, head, prose, other = [], None, [], []

    def flush():
        if head is None:
            return
        # Prose wins. But a section that is ONLY a table or only a rule would
        # otherwise flush empty and show as a bare heading, so the skipped lines
        # come back as the fallback — a table row IS that section's substance
        # when there is nothing else in it.
        out.append((head, " ".join(prose or other).strip()))

    for ln in (text or "").splitlines():
        m = re.match(r"^#{1,3}\s+(.+?)\s*$", ln)
        if m:
            flush()
            head, prose[:], other[:] = m.group(1), [], []
            continue
        if head is None:
            continue
        t = ln.strip()
        if not t:
            continue
        if re.match(r"^\s*(?:```|---|===|\|)", ln):
            other.append(t)          # table row, fence or rule
            continue
        # A list marker only counts as one when whitespace follows it. Without
        # that, `**Chip Demand**: …` had its first asterisk eaten as a bullet,
        # which left `*Chip Demand**` — an unpaired emphasis _demark could no
        # longer resolve, so a stray `*` reached the screen.
        prose.append(re.sub(r"^\s*(?:[*+-]|\d+[.)])\s+", "", t))
    flush()
    return out


def _agent_node(d, node_id):
    """A single-agent / multi-agent node — the ones with no tool at all.

    They were showing an empty card because `_BY_TOOL` is keyed on tool and
    theirs is the empty string. But they DO write: handle_single_agent saves
    node_<id>.md and handle_multi_agent saves node_<id>.json, both named after
    the node, so the file is findable without guessing.
    """
    if not node_id:
        return []
    md = d / f"node_{node_id}.md"
    if md.exists():
        try:
            text = md.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return []
        out = []
        # Heading PLUS the first real line under it. Titles alone told a reader
        # that five scenarios exist and nothing about what any of them says —
        # the same shortfall _report already avoids by pairing each section with
        # a preview of its body.
        secs = _md_sections(text)
        if secs:
            out.append(_block(f"Sections — {len(secs)}, {len(text) // 1024}KB written",
                              [{"n": _clip(h, 110), "d": _full(body)}
                               for h, body in secs[:10]]))
            lead = _lead_para(text.split(secs[0][0])[0]) if secs else ""
        else:
            lead = _lead_para(text)
        # Only when there is prose BEFORE the first heading. Once every section
        # carries its own opening, repeating one of them up here is noise.
        if lead:
            out.append(_block("How it opens", [{"n": _clip(lead, _LEAD)}]))
        if not out:
            out.append(_block("Written", [
                {"n": f"node_{node_id}.md",
                 "d": f"{len(text) // 1024}KB of prose with no headings."}]))
        return out

    js = d / f"node_{node_id}.json"
    if js.exists():
        art = _j(d, f"node_{node_id}.json")
        if isinstance(art, dict):
            # A multi-agent node's artefact is a DECISION WITH A VOTE, and
            # listing its top-level keys ("options — 5 entries") threw away the
            # single most persuasive thing in the run: a panel of agents that
            # generated candidates, voted, and picked one for a stated reason.
            if art.get("options") and art.get("agent_votes") is not None:
                return _vote(art)
            rows = []
            for k, v in list(art.items())[:12]:
                if isinstance(v, (list, dict)):
                    rows.append({"n": k, "d": f"{len(v)} entries"})
                elif v not in (None, ""):
                    rows.append({"n": k, "d": _clip(v, _LEAD)})
            return [_block(f"Written — node_{node_id}.json", rows)]
    return []


def _opt_label(o, fallback=None):
    if isinstance(o, dict):
        return str(o.get("name") or o.get("title") or o.get("id") or fallback or "")
    return str(o if o is not None else (fallback or ""))


def _vote(art):
    """A multi-agent node: candidates, a vote, and what it settled on."""
    out = []

    # The decision first — it is the answer, and everything below is how it was
    # reached.
    ch = art.get("chosen") if isinstance(art.get("chosen"), dict) else {}
    if ch:
        row = {"n": _clip(ch.get("name"), 110)}
        if ch.get("rationale"):
            row["d"] = _clip(ch.get("rationale"), _LEAD)
        if ch.get("source"):
            row["s"] = f'decided by {ch["source"]}'
        out.append(_block("What it settled on", [row]))

    # The question IN FULL. Deliberately not clipped: trace._shrink moves
    # anything over its inline cap to the blob and leaves a {_, ref} behind, and
    # the observatory renders that as a preview with a "show full text" button.
    # A decision's question is exactly the thing worth reading whole.
    q = art.get("question")
    if q:
        out.append(_block("The question it was asked", [{"n": str(q)}]))

    # Candidates, each with why it was on the table.
    opts = [o for o in (art.get("options") or []) if o is not None]
    if opts:
        out.append(_block(f"Candidates — {len(opts)}", [
            {"n": _opt_label(o, f"Option {i + 1}"),
             "s": (o.get("id") if isinstance(o, dict) else None),
             "d": _clip(o.get("rationale") or o.get("description"), 150)
                  if isinstance(o, dict) else ""}
            for i, o in enumerate(opts[:8])]))

    # The tally, as a bar. This is the one number that says the panel actually
    # disagreed — or did not.
    by_id = {}
    for o in opts:
        if isinstance(o, dict) and o.get("id"):
            by_id[str(o["id"])] = _opt_label(o)
    counts = art.get("vote_counts")
    if isinstance(counts, dict) and counts:
        out.append(_dist("How the panel voted",
                         [(by_id.get(str(k), str(k)), v) for k, v in counts.items()],
                         note=(f'Majority: {by_id.get(str(art.get("agent_majority_choice")), art.get("agent_majority_choice"))}'
                               if art.get("agent_majority_choice") else None)))

    # Who voted for what, and why they said so.
    votes = [v for v in (art.get("agent_votes") or []) if isinstance(v, dict)]
    if votes:
        out.append(_block(f"Votes cast — {len(votes)}", [
            {"n": str(v.get("agent_name") or v.get("agent") or v.get("voter") or "Agent"),
             "s": by_id.get(str(v.get("option_id")), v.get("option_id")),
             "d": _clip(v.get("rationale") or v.get("reason") or v.get("comment"), 150)}
            for v in votes[:8]]))

    # Community resolution, when the run went out to Moltbook rather than
    # settling on the agent majority.
    com = art.get("community")
    if isinstance(com, dict) and com:
        out.append(_block("Community resolution", [
            {"n": str(k), "d": _clip(v, 150)}
            for k, v in list(com.items())[:6] if v not in (None, "", [], {})]))
    return out


def _stakeholders(d):
    """Stage 1 — the core organizations and the groups hung off each.

    00_topic_analysis.json: structure[] = [{name, mandate, children[]}].
    """
    t = _j(d, "00_topic_analysis.json")
    orgs = [o for o in (t.get("structure") or []) if isinstance(o, dict)]
    out = [_block(f"Core organizations — {len(orgs)}", [
        {"n": o.get("name"), "d": _clip(o.get("mandate"), 160),
         "c": [str(c) for c in (o.get("children") or [])[:3]]}
        for o in orgs[:6]])]
    ax = [x for x in (t.get("axes") or []) if x]
    out.append(_block(f"Analysis axes — {len(ax)}",
                      [{"n": _clip(str(x), 130)} for x in ax[:6]]))
    if t.get("summary"):
        out.append(_block("How the question was read",
                          [{"n": _clip(t["summary"], _LEAD)}]))
    if t.get("angle"):
        out.append(_block("Analysis lens", [{"n": str(t["angle"])}]))
    # The keyword pass decomposes the question into industries (and sometimes
    # map districts), each with the search terms that identify it. That is the
    # engine showing its working at a finer grain than "here are ten orgs", and
    # it was being written to disk and then thrown away.
    kw = _j(d, "_keywords.json")
    inds = [x for x in (kw.get("industries") or []) if isinstance(x, dict)]
    if inds:
        out.append(_block(f"Industries in scope — {len(inds)}", [
            {"n": x.get("label"),
             "c": [str(k) for k in (x.get("keywords") or [])[:6]]}
            for x in inds[:8]]))
    dsts = [x for x in (kw.get("districts") or []) if isinstance(x, dict)]
    if dsts:
        out.append(_block(f"Districts mapped — {len(dsts)}", [
            {"n": x.get("label"),
             "c": [str(k) for k in (x.get("keywords") or [])[:5]]}
            for x in dsts[:8]]))
    return out


def _ontology(d):
    """The SCHEMA the world is built on — declared types only, not the graph.

    entity_types[] carry their own attributes[]; those attribute names are
    exactly what a later agent reads, so they are worth showing as chips.
    """
    o = (_j(d, "00_ontology.json").get("ontology") or {})
    ents = [x for x in (o.get("entity_types") or []) if isinstance(x, dict)]
    edges = [x for x in (o.get("edge_types") or []) if isinstance(x, dict)]
    out = [
        _block(f"Entity types — {len(ents)}", [
            {"n": x.get("name") or x.get("id"), "d": _clip(x.get("description"), 130),
             "c": [a.get("name") for a in (x.get("attributes") or [])[:4]
                   if isinstance(a, dict) and a.get("name")]}
            for x in ents[:8]]),
        _block(f"Relation types — {len(edges)}", [
            {"n": x.get("name") or x.get("id"), "d": _clip(x.get("description"), 130)}
            for x in edges[:8]]),
    ]
    # NOTE: nothing here reads 02b_graph_data.json. That file is written by
    # handle_entity_extraction, which runs AFTER this node closes — so anything
    # graph-derived asked for here comes back empty, silently. The graph blocks
    # live in _graph, keyed to the tools that write it.
    return out


def _world(d):
    """Stage 3a — the scaffolding: what is modelled, over what horizon, and
    the influence graph the personas will be pinned to."""
    w = _j(d, "00_world.json")
    # The heading carries the TRUE total, because `v` below is truncated for the
    # screen. Anything reading a count off len(v) would under-report.
    out = [_block(f"{head} — {len(w.get(key) or [])}",
                  [{"n": _clip(str(x), 130)} for x in (w.get(key) or [])[:_ITEMS]])
           for key, head in (("domains", "Domains modelled"),
                             ("key_variables", "Key variables tracked"),
                             ("countries", "Countries in scope"),
                             ("time_horizons", "Time horizons"))]
    nodes = [n for n in (w.get("nodes") or []) if isinstance(n, dict)]
    if nodes:
        # authority / influence are the two numbers that decide how much weight
        # an institution carries once the simulation starts.
        out.append(_block(f"Institutions placed — {len(nodes)}", [
            {"n": n.get("name"), "s": n.get("category"),
             "d": _clip(n.get("role"), 150),
             "c": [f'authority {n.get("authority")}', f'influence {n.get("influence")}']}
            for n in nodes[:8]]))
        out.append(_dist("By category", _tally(n.get("category") for n in nodes)[:10]))

        def _num(v):
            try:
                return float(v)
            except (TypeError, ValueError):
                return None

        out.append(_xy(
            "Authority x influence",
            [(n.get("name"), _num(n.get("authority")), _num(n.get("influence")))
             for n in nodes],
            {"x": "authority", "y": "influence", "xmax": 5, "ymax": 5},
            note="Where the weight sits. Clustered top-right means a few "
                 "institutions decide; spread means the outcome is negotiated."))
    return out


def _profiles(d):
    """Stage 3b — the personas themselves.

    This is the richest artefact in the run and the observatory was showing one
    line of it. Each agent carries an objective, a constraint, an information
    boundary and who it listens to — the things that decide what it says later.
    """
    pop = _j(d, "00_population.json", [])
    if isinstance(pop, dict):
        pop = pop.get("profiles") or []
    people = [a for a in pop if isinstance(a, dict)]
    # 03d_profiles.json is the OASIS persona file — the same records the
    # Population tab enriches its cards from, except the tab fetches them from
    # /api/simulation/<id>/profiles. Reading the run directory instead means the
    # demographics survive a replay and cost no extra request, and the file is
    # already written by profile_generation.
    demo = _by_name(_as_list(_j(d, "03d_profiles.json", [])))

    def _demo(a):
        return demo.get(str(a.get("name") or "").strip().lower()) or {}

    rows = []
    for a in people[:8]:
        m = _demo(a)
        chips = [f'{k} {a.get(k)}' for k in ("authority", "influence", "knowledge")
                 if a.get(k) is not None]
        chips += [str(t) for t in (m.get("interested_topics") or [])[:3]]
        # institution first, then whatever the persona file actually holds. A
        # missing field is skipped rather than printed as an empty slot.
        line = [a.get("institution")] + [
            m.get(k) for k in ("age", "gender", "mbti", "country", "profession")]
        rows.append({"n": a.get("role") or a.get("name"),
                     "s": " · ".join(str(x) for x in line if x not in (None, "")),
                     "d": _clip(a.get("objective") or m.get("bio"), 170), "c": chips})
    out = [_block(f"Personas built — {len(people)}", rows)]

    # The shape of the population, not just a sample of it.
    out.append(_dist("By institution",
                     _tally(a.get("institution") for a in people)[:10]))
    out.append(_dist("By country",
                     _tally(_demo(a).get("country") for a in people)[:10],
                     note="From the persona file; blank where a persona carries no country."))
    out.append(_dist("By authority",
                     sorted(((f"authority {k}", v) for k, v in
                             _tally(a.get("authority") for a in people)),
                            key=lambda kv: kv[0], reverse=True)))
    # One worked example, in full. A reader who doubts the personas are real
    # wants to see every field of one of them, not a longer list of names.
    if people:
        a = people[0]
        out.append(_block(f'Every field of one persona — {a.get("name")}', [
            {"n": k.replace("_", " "), "d": _clip(a.get(k), 200)}
            for k in ("role", "objective", "constraint", "information_boundary",
                      "knowledge", "activity_level", "listens_to")
            if a.get(k) not in (None, "", [], {})]))
    return out


def _simulation(d):
    """Stage 4 — the debate. Who said what, in which round, and as what act.

    action_type distinguishes an original post from a quote of somebody else's,
    which is the difference between an opinion and a reaction to one.
    """
    rows = _jsonl(d, "04e_actions.jsonl", limit=400)
    posts, kinds, per_round, talkers = [], {}, {}, []
    for a in rows:
        t = a.get("action_type") or "ACTION"
        kinds[t] = kinds.get(t, 0) + 1
        # action_logger writes `round`; some older paths wrote `round_num`.
        # Reading only the latter is why the heading always said "1 round(s)"
        # no matter how many rounds the simulation actually ran.
        r = a.get("round") if a.get("round") is not None else a.get("round_num")
        if r is not None:
            per_round[r] = per_round.get(r, 0) + 1
        talkers.append(a.get("agent_name"))
        g = a.get("action_args") or {}
        txt = g.get("content") or g.get("quote_content") or g.get("original_content") or ""
        if txt:
            posts.append({"n": a.get("agent_name"),
                          "s": f'{t.replace("_", " ").lower()}'
                               + (f" · round {r}" if r is not None else ""),
                          "d": _clip(txt, 220)})
    out = [_block(f"What the institutions said — {len(rows)} actions across "
                  f"{len(per_round) or 1} round(s)", posts[:6])]
    out.append(_dist("Action mix",
                     [(k.replace("_", " ").lower(), v)
                      for k, v in sorted(kinds.items(), key=lambda x: -x[1])],
                     note="A quote or a comment is a reaction to somebody else; "
                          "a post is an opening position."))
    if per_round:
        out.append(_series("Activity per round",
                           sorted(per_round.items(), key=lambda kv: kv[0]),
                           note="Whether the debate built, held or died out."))
    out.append(_dist("Who spoke most", _tally(talkers)[:8]))
    return out


def _report(d):
    """Stage 5 — the report. outline{} is the structured form; markdown_content
    is the artefact a reader downloads."""
    r = _j(d, "05b_report.json")
    o = r.get("outline") or {}
    md = r.get("markdown_content") or ""
    secs = [x for x in (o.get("sections") or []) if isinstance(x, dict)]
    out = []
    if o.get("title"):
        out.append(_block("Report title", [{"n": _clip(o["title"], 200)}]))
    if o.get("summary"):
        out.append(_block("Summary it settled on", [{"n": _clip(o["summary"], _LEAD)}]))
    if secs:
        out.append(_block(f"Sections — {len(secs)}, {len(md) // 1024}KB written", [
            {"n": _clip(x.get("title") or x.get("heading") or f"Section {i + 1}", 110),
             "d": _full(x.get("content"))}
            for i, x in enumerate(secs[:8])]))
    elif md:
        out.append(_block(f"Sections — {len(md) // 1024}KB written",
                          [{"n": _clip(x, 110)} for x in re.findall(r"^#{1,2} (.+)$", md, re.M)[:8]]))

    # Where the report's evidence came from. ReportAgent requires every quoted
    # block to carry a source marker: [WEB] for a real-world citation (and the
    # prompt forces a URL with it), [SIM] for a quote lifted out of the
    # simulation's own action log. Counting them is the only honest answer to
    # "how much of this is outside reading and how much is our own run" — and
    # until now the observatory could not answer it at all.
    web = re.findall(r"\[WEB\][^\n]*", md)
    sim = re.findall(r"\[SIM\]", md)
    urls = re.findall(r"https?://([^\s/)\]]+)", md)
    if web or sim:
        rows = [
            {"n": f"{len(web)} external citations",
             "s": "[WEB] — real-world sources, each required to carry a URL"},
            {"n": f"{len(sim)} quotes from the run",
             "s": "[SIM] — lifted out of this run's own action log"},
        ]
        seen, hosts = set(), []
        for h in urls:
            h = h.lower().removeprefix("www.")
            if h not in seen:
                seen.add(h)
                hosts.append(h)
        if hosts:
            rows.append({"n": f"{len(hosts)} distinct domains cited",
                         "d": " · ".join(hosts[:10])})
        out.append(_block("Evidence it drew on", rows))
    return out


def _graph(d):
    """entity_extraction / graph_construction — the graph itself.

    Both tools had no extractor at all, which is why their cards said the
    summariser read nothing: not a gap in the run, a gap in this file.
    """
    g = _j(d, "02b_graph_data.json")
    nodes = [n for n in (g.get("nodes") or []) if isinstance(n, dict)]
    edges = [e for e in (g.get("edges") or []) if isinstance(e, dict)]
    if not nodes:
        return []
    # The ontology's DECLARED lists, so this node can say what was declared and
    # never used — the interesting half of "is this ontology real".
    o = (_j(d, "00_ontology.json").get("ontology") or {})
    ents_dec = [x for x in (o.get("entity_types") or []) if isinstance(x, dict)]
    rels_dec = [x for x in (o.get("edge_types") or []) if isinstance(x, dict)]

    out = [_block(f"Entities extracted — {len(nodes)}",
                  [{"n": n.get("name"), "s": ", ".join(n.get("labels") or []),
                    "d": _clip(n.get("summary") or n.get("description"), 150)}
                   for n in nodes[:10]])]

    labels = []
    for n in nodes:
        labels.extend(n.get("labels") or [])
    used = _tally(labels)
    out.append(_dist("Entities per type", used[:10],
                     note=(f"{len(nodes)} entities across "
                           f"{len({k for k, _ in used})} of {len(ents_dec)} declared types."
                           if ents_dec else None)))
    if ents_dec:
        idle = sorted({str(x.get("name") or x.get("id")) for x in ents_dec}
                      - {k for k, _ in used})
        if idle:
            out.append(_block(f"Declared but never instantiated — {len(idle)}",
                              [{"n": x} for x in idle[:8]]))

    if edges:
        kinds = _tally(e.get("name") or e.get("type") or e.get("label")
                       for e in edges)
        out.append(_dist("Relations per type", kinds[:10],
                         note=(f"{len(edges)} relations across {len(kinds)} of "
                               f"{len(rels_dec)} declared types."
                               if rels_dec else None)))
        # Degree — where the graph's weight actually sits. A list of names says
        # the graph exists; this says what it hangs off.
        name_of = {str(n.get("id")): n.get("name") for n in nodes if n.get("id")}
        deg = {}
        for e in edges:
            for side in (e.get("source") or e.get("from"),
                         e.get("target") or e.get("to")):
                if side:
                    deg[str(side)] = deg.get(str(side), 0) + 1
        top = sorted(deg.items(), key=lambda kv: -kv[1])[:8]
        if top:
            out.append(_dist("Most connected entities",
                             [(name_of.get(k, k), v) for k, v in top],
                             note="Relations touching each entity."))
        out.append(_block(f"Relations — {len(edges)}", [
            {"n": e.get("name") or e.get("type") or e.get("label"),
             "d": _clip(e.get("fact") or e.get("summary"), 150)}
            for e in edges[:8]]))
    if g.get("_partial"):
        out.append(_block("Note", [{"n": "Written mid-extraction — "
                                         "this is a partial snapshot."}]))
    return out


_CHART_NAMES = {
    "gdp": "GDP paths",
    "sentiment": "Sentiment timeline",
    "industry": "Industry impact",
    "flow": "Cross-border flow",
    "heatmap": "Spending heatmap",
    "actionmix": "Action mix",
    "topvoices": "Top voices",
    "department_positions": "Decision-core positions",
}


def _charts(d):
    """chart_aggregation — the analytics, computed the way the charts API does.

    This node saves NOTHING: its handler emits "Charts will be built on demand"
    and returns, because the series are aggregated lazily when the frontend asks
    for them. So there is no artefact to read, and the file the first version of
    this looked for (04g_baseline_analytics.json) belongs to the simulation
    node's counterfactual baseline, which short runs skip entirely.

    Running the same aggregation here gives the card the real series — computed
    from the same action log, by the same function, so the numbers cannot drift
    from what the charts show.
    """
    ba = _j(d, "04g_baseline_analytics.json")
    if not ba:
        acts = _jsonl(d, "04e_actions.jsonl", limit=4000)
        if not acts:
            return []
        try:
            # Imported HERE, not at module scope: app.services.__init__ eagerly
            # pulls in a dozen modules, and a top-level import would make this
            # utility depend on that whole graph. By the time a stage closes,
            # services are long since loaded, so the cost is nil.
            from ..services.chart_aggregator import aggregate_all
            ba = aggregate_all(acts, profiles=_j(d, "03d_profiles.json", []))
        except Exception:                                   # noqa: BLE001
            return [_block("Charts", [
                {"n": "Built on demand",
                 "d": f"This step aggregates the {len(acts)} logged actions when "
                      f"the report or the charts view asks for them; it writes no "
                      f"artefact of its own."}])]
    built, empty = [], []
    for key, label in _CHART_NAMES.items():
        v = ba.get(key)
        n = len(v) if isinstance(v, (list, dict)) else 0
        (built if n else empty).append({"n": label, "s": key,
                                        "d": f"{n} entries" if n else "no data"})
    out = [_block(f"Series built — {len(built)}", built)]
    if empty:
        # An empty series is a fact about the run: the action log carried nothing
        # those points could be built from. Worth showing as empty rather than
        # quietly omitting.
        out.append(_block(f"Came out empty — {len(empty)}", empty))
    # Both of these come back as [{label, value}] rather than {label: count} —
    # the aggregator's shape for anything a chart plots directly.
    out.append(_dist("Action mix behind the charts", _labelled(ba.get("actionmix"))))
    out.append(_dist("Top voices", _labelled(ba.get("topvoices"))))
    stl = ((ba.get("sentiment") or {}).get("timeline")) or []
    scores = [p.get("score") for p in stl
              if isinstance(p, dict) and p.get("score") is not None]
    if scores:
        out.append(_block("Sentiment", [
            {"n": f"average {round(sum(scores) / len(scores), 2)}",
             "d": f"across {len(stl)} points on the timeline"}]))
    return out


_BY_TOOL = {
    "stakeholder_expansion": _stakeholders,
    "ontology_generation": _ontology,
    "world_building": _world,
    "profile_generation": _profiles,
    "simulation_run": _simulation,
    "report_generation": _report,
    "entity_extraction": _graph,
    "graph_construction": _graph,
    "chart_aggregation": _charts,
}


def summarize(tool, run_dir, node_id=None):
    """[{k: heading, v: [{n, d}]}] for one finished stage. [] when unknown.

    `node_id` is what lets an agent node (no tool) still say what it wrote —
    its artefact is named after it.
    """
    if not run_dir:
        return []
    fn = _BY_TOOL.get(tool)
    try:
        # No tool means a single-agent / multi-agent node. Those were the cards
        # reading "the summariser read nothing" — not because the step produced
        # nothing, but because this table is keyed on a field they leave blank.
        if fn is None:
            return [b for b in _agent_node(Path(run_dir), node_id) if b]
        return [b for b in fn(Path(run_dir)) if b]
    except Exception:                                   # noqa: BLE001
        return []
