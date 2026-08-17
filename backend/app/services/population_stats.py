"""Weighted subgroup statistics over the anchored population.

Why this module exists: the pipeline has always *intended* to answer "who wins
and who loses by income group" (the CBO method), but nothing computed it — the
report inferred subgroup claims from raw agent text. Two things now make a real
computation possible, and necessary:

  1. Agents are drawn from real records, so a subgroup actually means something.
  2. Allocation is stratified, so agent COUNTS are deliberately not
     proportional to the population. Counting agents now over-states the
     over-sampled thin strata. Every subgroup figure must be weighted.

The other half of the job is refusing to answer. A subgroup of 17 agents
carries a +/-23pp confidence interval; quoting "62%" off that denominator is
not a finding, it is noise with a decimal point. `subgroup_table` marks which
subgroups are reportable and the report must honour it.
"""
from __future__ import annotations

import logging
import os
import math
from typing import Any, Callable, Dict, Iterable, List, Optional

logger = logging.getLogger(__name__)

# Minimum agents in a subgroup before a point estimate may be quoted. At n=30 a
# 50% proportion still carries about +/-18pp, so this is a floor for "worth
# mentioning", not a promise of precision — always publish the interval too.
# Agents a subgroup needs before its share is quoted as a figure rather than a
# direction. Set low enough that ordinary runs still produce per-group numbers;
# precision is communicated by the interval carried on every row (ci95_worst),
# which stays honest whatever this threshold is — at n=10 that interval is
# roughly +/-31pp, and the table says so on the row itself.
try:
    MIN_REPORTABLE_N = max(1, int(os.getenv("LOKA_MIN_REPORTABLE_N", "10")))
except (TypeError, ValueError):
    MIN_REPORTABLE_N = 10

Z95 = 1.959964

# Axes the report breaks findings down by, coarsest-useful first. These are the
# derived reporting groups (see population_pack._COARSE_MAPS), not the fine
# source categories — the fine ones stay in the persona but are too many to
# split a fixed agent budget across.
DEFAULT_REPORT_DIMS = ["income_group", "age_group", "education_group",
                       "region", "employment_group", "ethnicity_group",
                       # Attitude axes, present only when the attitude pool was
                       # chosen. Listed after the demographic ones so a
                       # demographic run's table is unchanged, and filtered by
                       # what the pool actually carries, so nothing appears for
                       # a pool that has no such column.
                       "party_id", "political_view", "religion", "happiness",
                       "financial_satisfaction", "social_trust",
                       "confidence_government", "redistribution_view"]


SECTION_DIRECTIVE = """\
## POPULATION EVIDENCE — the only admissible basis for demographic claims

The simulated public was drawn from real statistical microdata. The table below
is the COMPUTED composition of that sample. It, not your reading of what agents
said, is the evidence for any statement about a demographic group.

{population_md}

RULES — these override any impression formed from agent dialogue:
1. Quote a subgroup number ONLY where reportable = yes. Use the weighted share,
   never an agent count, and give the interval alongside the figure.
2. Where reportable = no, state direction only ("lower-income households lean
   against"), never a percentage, and say the sample was too small to quantify.
3. A group listed as NOT REPRESENTED drew no agents. Do not describe it at all;
   name it as a limitation instead.
4. When you cite the population basis, use the source and vintage exactly as
   given. Do not round the record count or invent a margin of error.
5. Quoting one agent is an illustration, never evidence of a group's position.
6. Where the sample came from and how large it is belongs to ONE chapter. The
   instructions below say whether it is this one: if rule 7 appears, write it
   here and write it fully; if it does not, do not restate it at all. Stating
   it in every chapter is what turned a provenance note into boilerplate.
"""

# Rule 6 used to live in the block above and read "MANDATORY in a methodology or
# limitations section". Every section sees that block, and a rule stamped
# MANDATORY gets obeyed wherever it is read: the provenance sentence landed in 8
# places across one 7-chapter report. Split out and injected only into the
# chapter that owns it, the way the calibration requirement already is.
# Used when NOTHING anchored the population. The directive below orders the
# chapter to name a source and shows two real ones as examples — with no source
# to name, a run on a generic "Host Country" obeyed by inventing one, writing
# "drawn from US PUMS" into a report that never touched US data. An instruction
# that cannot be satisfied truthfully gets satisfied untruthfully, so the
# unanchored case needs its own wording rather than the same one minus a value.
PROVENANCE_DIRECTIVE_UNANCHORED = """\
7. THIS CHAPTER IS THE ONE RULE 6 MEANS. There is NO statistical source for
   this run: no population dataset covered the topic, so every demographic
   distribution was invented by the model. State that once, plainly, in this
   chapter — that the simulated public is not drawn from any survey or census,
   that its composition is an assumption rather than an observation, and that
   no subgroup figure in this report should be read as a measurement.
   Do NOT name a dataset. Not "US PUMS", not "UN WPP", not "census data", not
   any source you have seen in other reports — naming one here would be a
   fabrication, and this instruction exists because that has happened.
"""

PROVENANCE_DIRECTIVE = """\
7. THIS CHAPTER IS THE ONE RULE 6 MEANS. State once, in one sentence,
   where the simulated public came from, how many people were simulated, and
   that subgroup findings below the reporting threshold are directional only.
   A reader must be able to judge the weight of every demographic claim in this
   report from that sentence. No other chapter restates it — say it once, here,
   properly.
   Name the source exactly as the Basis line names it ("UN WPP", "US PUMS").
   Do NOT add a year, a vintage, an edition or a country code to it: asking for
   the vintage here produced "UN WPP 2024 UAE data (2024 vintage, …)", with the
   year printed twice and an internal identifier in reader-facing prose.
"""


def render_markdown(summary: Dict[str, Any]) -> str:
    """Render the computed stats as the compact table the report prompt gets.

    Markdown rather than raw JSON: it costs fewer tokens, and the model is far
    likelier to copy a figure correctly out of a table than out of nested JSON.
    """
    if not summary or not summary.get("anchored_agents"):
        return ("No population-anchored agents in this run. Do NOT make any "
                "quantitative claim about demographic groups.")
    prov = summary.get("provenance") or {}
    lines: List[str] = []
    if prov.get("anchored"):
        # The survey's NAME, not its internal id, and no vintage. Handing the
        # model "un_wpp_2024:ARE (2024)" produced "drawn from UN WPP 2024 UAE
        # data (2024 vintage, …)" — the year printed twice and the country code
        # smuggled into reader-facing prose. `reference_year` stays in the
        # provenance record and the fact sheet for anyone who needs it.
        # Derive rather than string-split when the key is absent: provenance
        # records written before source_label existed are still on disk and
        # still get re-rendered, and "un_wpp_2024" in prose is the very thing
        # this change removes.
        _src = prov.get("source_label")
        if not _src:
            try:
                from .population_pack import source_label as _label
                _src = _label(prov.get("source_id"))
            except Exception:  # noqa: BLE001
                _src = None
        _src = _src or "the population pack"
        lines.append(
            f"**Basis**: {prov.get('records'):,} weighted records sampled from "
            f"{_src}, {prov.get('scope')}. {summary['anchored_agents']} "
            f"simulated people were drawn from it. Name the source as "
            f"\"{_src}\" — do NOT append a year or a country code to it.")
        if prov.get("tier") == "structural":
            lines.append(
                f"**PARTIAL ANCHORING**: only "
                f"{', '.join(prov.get('observed_dimensions') or [])} are "
                f"observed for {prov.get('country') or 'this country'}. Every "
                f"other dimension below is model-estimated — state that "
                f"explicitly wherever you use one, and never call it sourced.")
    else:
        lines.append(
            "**Basis**: NO statistical source — demographics were estimated by "
            "a model. Treat every subgroup statement as unverified and say so.")
    lines.append("")
    # Outside the group-table block on purpose. A group that constrains nothing
    # has no population share, which is exactly what makes `partitions` false
    # and skips that block — so a warning written inside it could never reach
    # the one report that needs it. This must fire whenever the world model
    # named a group the data cannot distinguish, table or no table.
    nominal = prov.get("unconstrained_groups") or []
    if nominal:
        lines.append(
            f"**GROUPS THE DATA CANNOT DISTINGUISH**: {', '.join(nominal)} name "
            f"an attribute this population source does not hold. Their members "
            f"were drawn from the whole population, so any difference between "
            f"them is an artefact of the simulation, NOT an observed difference "
            f"between real groups. Do not report a figure for these groups or "
            f"contrast them with each other; where the topic turns on that "
            f"split, say plainly that the available data could not distinguish "
            f"them and name it as a limitation.")
        lines.append("")

    groups = summary.get("groups") or []
    # Only usable when the world model's groups actually PARTITION the public
    # along a demographic axis. Some topics split it conceptually instead
    # ("Fuel-Exposed Households" vs "Grocery-Exposed Households") — those
    # overlap, carry no population share, and telling the report to weight by
    # a column of blanks is worse than not offering the split at all.
    shares = [g.get("population_share") for g in groups]
    partitions = (len(groups) > 1 and all(s is not None for s in shares)
                  and 0.9 <= sum(shares) <= 1.1)
    if partitions:
        lines.append("### by public group — USE THIS SPLIT")
        lines.append(
            "These are the groups this topic is actually about, and the split "
            "your findings must be reported in. `population share` is what "
            "each group is worth in the real population — combine per-group "
            "figures with it, NEVER with the agent counts, which are allocated "
            "per group and say nothing about population weight.")
        lines.append("| group | agents | population share | 95% interval | reportable |")
        lines.append("|---|---|---|---|---|")
        for g in groups:
            share = ("—" if g["population_share"] is None
                     else f"{g['population_share']*100:.1f}%")
            lines.append(
                f"| {g['group']} | {g['n']} | {share} | "
                f"±{g['ci95_worst']*100:.1f}pp | "
                f"{'yes' if g['reportable'] else 'NO — direction only'} |")
        lines.append("")
    # Which dimensions are actually observed. A partially anchored population
    # (e.g. UN age x sex for a non-US country, everything else estimated) must
    # not present its estimated dimensions in a table headed "evidence" — that
    # is precisely how an invented income split acquires false authority.
    observed = set(prov.get("observed_dimensions") or [])
    for base in list(observed):
        observed.add(f"{base}_group")     # coarse groups inherit their source
    for dim, rows in (summary.get("dimensions") or {}).items():
        if not rows:
            continue
        if observed:
            tag = ("OBSERVED — from the source above"
                   if dim in observed else
                   "MODEL-ESTIMATED — no statistical source; do NOT present "
                   "these splits as sourced, and say they are estimated")
            lines.append(f"### {dim}  ({tag})")
        else:
            lines.append(f"### {dim}")
        lines.append("| group | weighted share | agents | 95% interval | reportable |")
        lines.append("|---|---|---|---|---|")
        for r in rows:
            lines.append(
                f"| {r['value']} | {r['weighted_share']*100:.1f}% | {r['n']} | "
                f"±{r['ci95_worst']*100:.1f}pp | "
                f"{'yes' if r['reportable'] else 'NO — direction only'} |")
        for gap in (summary.get("coverage_gaps") or {}).get(dim, []):
            lines.append(
                f"| {gap['value']} | — | 0 | — | **NOT REPRESENTED** "
                f"({gap['population_share']*100:.1f}% of the population) |")
        lines.append("")
    return "\n".join(lines)


def build_frame(profiles: Iterable[Any]) -> List[Dict[str, Any]]:
    """Population frame: one row per population-anchored agent.

    Accepts profile dicts or objects. Role-anchored agents (institutions,
    named decision-makers) are excluded — they are not a demographic sample
    and must never be counted into a population share.
    """
    def get(p, k, default=None):
        return (p.get(k, default) if isinstance(p, dict)
                else getattr(p, k, default))

    frame: List[Dict[str, Any]] = []
    for p in profiles or []:
        if get(p, "anchor_layer") != "population":
            continue
        seg = get(p, "segment") or {}
        if not isinstance(seg, dict) or not seg:
            continue
        try:
            w = float(get(p, "weight", 1.0) or 1.0)
        except (TypeError, ValueError):
            w = 1.0
        try:
            gs = get(p, "group_population_share")
            gs = float(gs) if gs is not None else None
        except (TypeError, ValueError):
            gs = None
        frame.append({
            "agent_id": get(p, "user_id", get(p, "id")),
            "segment": {str(k): str(v) for k, v in seg.items()},
            "weight": w,
            "group": get(p, "group") or get(p, "institution"),
            "group_population_share": gs,
            "provenance": get(p, "provenance"),
        })
    return frame


def group_table(frame: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One row per public group the world model created.

    Preferred over the preset demographic bands whenever it exists: the world
    model splits the public along whatever axis the topic is about, so its
    groups match the question — and usually the ground truth a backtest is
    scored against — while the preset bands do not. Reporting only in preset
    bands forces the report to re-bucket, which is how it ends up ignoring the
    computed table and going back to summarising agent dialogue.

    `population_share` is the group's real weight, NOT its agent count: nodes
    get similar agent allocations regardless of how many people they stand for,
    so overall figures must be combined using this column.
    """
    buckets: Dict[str, Dict[str, Any]] = {}
    for row in frame:
        name = row.get("group")
        if not name:
            continue
        b = buckets.setdefault(str(name), {"n": 0, "share": None})
        b["n"] += 1
        if b["share"] is None and row.get("group_population_share") is not None:
            b["share"] = row["group_population_share"]
    out = [{"group": k,
            "n": v["n"],
            "population_share": v["share"],
            "ci95_worst": round(_ci95(0.5, v["n"]), 6),
            "reportable": v["n"] >= MIN_REPORTABLE_N}
           for k, v in buckets.items()]
    out.sort(key=lambda r: (-(r["population_share"] or 0), -r["n"]))
    return out


def _ci95(p: float, n: int) -> float:
    """Half-width of the 95% CI for a proportion (normal approximation)."""
    if n <= 0:
        return float("nan")
    return Z95 * math.sqrt(max(p * (1.0 - p), 0.0) / n)


def subgroup_table(frame: List[Dict[str, Any]], dim: str) -> List[Dict[str, Any]]:
    """Composition of the simulated population along one dimension.

    `share` is WEIGHTED (what the population actually looks like); `n` is the
    unweighted agent count (what the statistics rest on). Those two differ
    under stratification and both belong in the report — the first is the
    claim, the second is its credibility.
    """
    acc: Dict[str, Dict[str, float]] = {}
    total_w = 0.0
    for row in frame:
        v = row["segment"].get(dim)
        if v is None:
            continue
        b = acc.setdefault(v, {"n": 0, "w": 0.0})
        b["n"] += 1
        b["w"] += row["weight"]
        total_w += row["weight"]
    if total_w <= 0:
        return []
    out = []
    for value, b in acc.items():
        n = int(b["n"])
        out.append({
            "value": value,
            "n": n,
            "weighted_share": round(b["w"] / total_w, 6),
            # Worst-case CI at this n (p=0.5) — the precision ceiling for any
            # proportion quoted about this subgroup.
            "ci95_worst": round(_ci95(0.5, n), 6),
            "reportable": n >= MIN_REPORTABLE_N,
        })
    return sorted(out, key=lambda r: -r["weighted_share"])


def weighted_rate(frame: List[Dict[str, Any]], dim: str,
                  predicate: Callable[[Dict[str, Any]], Optional[bool]]
                  ) -> List[Dict[str, Any]]:
    """Per-subgroup weighted rate of a yes/no outcome.

    `predicate(row) -> True | False | None`; None means "no signal for this
    agent" and drops it from both numerator and denominator rather than
    counting as a No. Returns rate, its CI, the denominator, and whether the
    subgroup may be quoted at all.
    """
    acc: Dict[str, Dict[str, float]] = {}
    for row in frame:
        v = row["segment"].get(dim)
        if v is None:
            continue
        hit = predicate(row)
        if hit is None:
            continue
        b = acc.setdefault(v, {"n": 0, "w": 0.0, "wy": 0.0})
        b["n"] += 1
        b["w"] += row["weight"]
        if hit:
            b["wy"] += row["weight"]
    out = []
    for value, b in acc.items():
        n = int(b["n"])
        rate = (b["wy"] / b["w"]) if b["w"] > 0 else 0.0
        out.append({
            "value": value,
            "n": n,
            "rate": round(rate, 6),
            "ci95": round(_ci95(rate, n), 6),
            "reportable": n >= MIN_REPORTABLE_N,
        })
    return sorted(out, key=lambda r: -r["rate"])


def coverage_gaps(frame: List[Dict[str, Any]], dim: str,
                  truth: Dict[str, float]) -> List[Dict[str, Any]]:
    """Population groups that drew zero agents on this dimension.

    Distinct from a thin subgroup: a thin one can still be reported as
    directional, an ABSENT one cannot be reported at all, and no amount of
    reweighting recovers it. Silence here is the dangerous case — a group
    holding a fifth of the population would simply never appear.
    """
    seen = {row["segment"].get(dim) for row in frame}
    return [{"value": v, "population_share": round(s, 4)}
            for v, s in sorted(truth.items(), key=lambda x: -x[1])
            if v not in seen]


def summarize(frame: List[Dict[str, Any]], dims: Optional[List[str]] = None,
              truth: Optional[Dict[str, Dict[str, float]]] = None
              ) -> Dict[str, Any]:
    """Report-ready summary: composition per dimension plus an explicit list of
    subgroups that are too thin to quote. Persist this next to the run so the
    report writes from computed numbers instead of reading agent prose."""
    if not frame:
        return {"anchored_agents": 0, "dimensions": {}, "not_reportable": [],
                "guidance": "No population-anchored agents in this run; do not "
                            "state demographic subgroup findings."}
    if dims is None:
        # Report on the coarse groups by default. The fine dimensions stay in
        # the personas (and in the frame) but splitting a fixed agent budget
        # across their many small categories yields cells too thin to quote.
        present = {k for row in frame for k in row["segment"]}
        coarse = [d for d in DEFAULT_REPORT_DIMS if d in present]
        dims = coarse or sorted(present)
    tables = {d: subgroup_table(frame, d) for d in dims}
    thin = [{"dimension": d, "value": r["value"], "n": r["n"]}
            for d, rows in tables.items() for r in rows if not r["reportable"]]
    # Per dimension: how many agents this run would need for every one of its
    # subgroups to clear the reporting bar. Surfaced so an under-powered run is
    # visible as such instead of quietly producing unquotable numbers.
    feasibility = {}
    for d, rows in tables.items():
        if not rows:
            continue
        feasibility[d] = {
            "subgroups": len(rows),
            "smallest_n": min(r["n"] for r in rows),
            "agents_needed": len(rows) * MIN_REPORTABLE_N,
            "sufficient": all(r["reportable"] for r in rows),
        }
    gaps = {d: coverage_gaps(frame, d, (truth or {}).get(d) or {})
            for d in dims if (truth or {}).get(d)}
    gaps = {d: g for d, g in gaps.items() if g}
    return {
        "groups": group_table(frame),
        "anchored_agents": len(frame),
        "min_reportable_n": MIN_REPORTABLE_N,
        "dimensions": tables,
        "not_reportable": thin,
        "coverage_gaps": gaps,
        "feasibility": feasibility,
        "guidance": (
            "Shares are weighted; agent counts are not proportional to the "
            "population because allocation is stratified — never quote a raw "
            "agent count as a population share. For any subgroup with "
            f"reportable=false (n < {MIN_REPORTABLE_N}), give direction only, "
            "never a point estimate, and say the sample was too small. "
            "A group listed under coverage_gaps drew NO agents at all: it must "
            "not be characterised from this simulation, and its absence should "
            "be stated as a limitation — the weighted shares above are "
            "conditional on the groups that were modelled."),
    }
