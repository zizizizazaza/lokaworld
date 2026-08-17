"""
Report fact sheet — the single numeric source of truth for a report run.

Why this exists: report sections are generated as INDEPENDENT ReACT
conversations, each doing its own web searches, so every chapter used to
invent its own economics (three different "final answers" in one report,
tables whose multipliers don't match their own rows, GST quoted at two
different wrong rates). The fix has three parts, all in this module:

  1. build_fact_sheet()   — one pass BEFORE section generation that locks
     every headline quantity (totals, sector split, bull/base/bear, jobs)
     into a machine-checkable JSON sheet. Arithmetic is validated in CODE
     (bear ≤ base ≤ bull, direct + indirect ≈ total, multiplier = total /
     direct) and the LLM gets one retry with the specific errors. Every
     section prompt then carries the sheet with a hard "quote, don't
     invent" directive.
  2. extract_numeric_digest() — after each section completes, distil its
     numeric claims into a short digest. Later sections receive digests
     instead of the old first-4000-chars truncation, which cut off
     exactly the tables where the numbers lived.
  3. audit_report_consistency() — after assembly, one LLM pass that
     hunts cross-section contradictions / fact-sheet violations /
     arithmetic errors. Findings are PERSISTED, not auto-applied
     (consistency_audit.json) so we can measure precision before
     letting it rewrite prose.

Feature gates (both default ON): REPORT_FACT_SHEET, REPORT_CONSISTENCY_AUDIT.
Every entry point is best-effort: any failure returns None/fallback and the
report generation continues exactly as before.
"""

import json
import os
import re
from typing import Any, Dict, List, Optional

from ..config import Config
from ..utils.logger import get_logger

logger = get_logger('mirofish.report_fact_sheet')


def env_on(name: str, default: str = "1") -> bool:
    """Feature gate helper: '0'/'false'/'off' disable, anything else enables."""
    return (os.environ.get(name) or default).strip().lower() not in ("0", "false", "off", "no")


# ── Fact sheet construction ─────────────────────────────────────────

_FACT_SHEET_SYSTEM = """\
You are the numbers editor for a consulting report. Before any chapter is
written, you lock a FACT SHEET: the single source of truth every chapter
must quote. Chapters may not invent quantities that are not on this sheet.

Produce STRICT JSON only (no prose, no markdown fences) with this shape:

{
  "topic_kind": "economic" | "other",
  "currency_unit": "<e.g. SGD million>",
  "metrics": [
    {"key": "<snake_case id>", "label": "<short human label>",
     "value": <number or [low, high]>, "unit": "<unit>",
     "source": "WEB" | "MODELED" | "ASSUMED",
     "note": "<one line: where it comes from / what it assumes>"}
  ],
  "baseline_facts": [
    {"key": "<snake_case id>", "label": "<real-world reference fact>",
     "value": <number or [low, high]>, "unit": "<unit>",
     "note": "<which provided search result confirms it>"}
  ],
  "scenarios": {
    "bull": {"direct": [low, high], "indirect": [low, high],
              "total": [low, high], "multiplier": [low, high],
              "gdp_contribution": [low, high], "probability": <0..1>},
    "base": { same fields },
    "bear": { same fields }
  }
}

Rules — violations get the sheet rejected by a machine validator:
1. topic_kind: "economic" when the question asks for a quantitative
   economic/market forecast; "other" for non-economic questions (policy
   adoption, public opinion, election-style outcomes).
2. 8-15 metrics covering everything chapters will need: headline total
   impact, per-sector split, attendance/participants, jobs. The sector
   direct-revenue metrics must sum (midpoints) to roughly the base-case
   "direct" range.
3. baseline_facts: 0-8 REAL-WORLD reference numbers the report will cite
   (airport throughput, tax rates, venue capacity, host GDP size, ...).
   ONLY include a fact if the provided search results support it — cite
   which one in note. If the searches don't cover a fact, OMIT it; never
   fill baseline_facts from memory.
4. scenarios (REQUIRED when topic_kind is "economic"): all three of
   bull/base/bear, in the SAME unit as currency_unit. Arithmetic must
   hold IN EACH scenario: direct + indirect = total (midpoints within
   10%), multiplier = total / direct (midpoints within 10%), and
   gdp_contribution <= total (value-add can never exceed gross activity).
   Totals AND gdp_contribution ordered bear < base < bull. Probabilities
   sum to ~1. When topic_kind is "other", either omit scenarios or give
   each of bull/base/bear only {"outcome": <number or [low, high]>,
   "probability": <0..1>} in a unit named by a metrics entry.
5. source tags are honest: "WEB" only for facts in the provided search
   results (cite them in note); "MODELED" for your estimate;
   "ASSUMED" for pure working assumptions.
6. Write ALL labels/notes in ENGLISH regardless of the question's language
   (the product output language); keys stay English too. This is strict:
   any Chinese characters in the output are a defect — translate metric
   names into English, never keep or transliterate the original.
7. Be conservative: plausible ranges beat impressive point values. Sanity-
   check magnitudes (e.g. tickets = attendance x realistic average price).
"""

_FACT_SHEET_USER = """\
Question the report must answer:
>>> {requirement} <<<

Time horizon: {time_horizon} | Scenario narration mode: {scenario_mode}
{user_doc_block}{web_block}

Output the fact sheet JSON now.
"""

_RETRY_TEMPLATE = """\
Your fact sheet failed machine validation:
{errors}

Fix ONLY these problems and output the corrected strict JSON again.
"""


def _midpoint(v: Any) -> Optional[float]:
    """Numeric midpoint of a value that may be a number or [low, high]."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    if isinstance(v, (list, tuple)) and len(v) == 2:
        try:
            lo, hi = float(v[0]), float(v[1])
            return (lo + hi) / 2.0
        except (TypeError, ValueError):
            return None
    return None


def _rel_err(a: float, b: float) -> float:
    denom = max(abs(a), abs(b), 1e-9)
    return abs(a - b) / denom


def _monotonic(vals: Dict[str, float]) -> bool:
    """Do bear → base → bull run in one direction, with base between the ends?

    The old rule demanded bear < base < bull outright, which silently assumed
    every scenario quantity is benefit-shaped. Half of them are not: a credit
    contraction, a tariff's damage, a cost overrun all get LARGER in the bear
    case, so the model produced bear > base > bull — correctly — and the sheet
    was rejected. Measured on shipped runs, this rejection fired on seven
    consecutive reports, and since two failures discard the sheet entirely,
    every one of them generated with no numeric locking at all.

    What must actually hold is that base lies between the two ends. That still
    catches the real defect (`bear=20, base=35.45, bull=35` — a base outside
    its own span, seen in production) without taking a position on which
    direction is good news.
    """
    b, m, u = vals["bear"], vals["base"], vals["bull"]
    return (b < m < u) or (b > m > u)


# A metric is comparable to a scenario figure only when it denotes the EFFECT,
# not the level the effect lands on. Substring matching on "gdp"/"total" alone
# compared ASEAN-5's whole GDP (3,600bn) against that scenario's GDP
# contribution (27.5bn) and called it a conflict; likewise a steel market's
# total trade value against the tariff's impact. Both are the denominator, not
# the numerator. Requiring an effect word is a positive test, so anything
# ambiguous is skipped rather than wrongly rejected.
_EFFECT_KEY_RE = re.compile(
    r"impact|contribution|lift|uplift|effect|gain|boost|benefit|"
    r"reduction|loss|shortfall|drain|cost_increase|change|delta|"
    r"increase|decrease|swing|net_")


def _bounds(v: Any) -> Optional[tuple]:
    """(low, high) of a value that may be a number or [low, high]."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return (float(v), float(v))
    if isinstance(v, (list, tuple)) and len(v) == 2:
        try:
            lo, hi = float(v[0]), float(v[1])
            return (min(lo, hi), max(lo, hi))
        except (TypeError, ValueError):
            return None
    return None


def unit_estimate_spans(unit_estimates: Any) -> Dict[str, Dict[str, Any]]:
    """Lowest and highest value any single simulated unit put on each metric.

    Shape in:  [{"metric": "<key>", "unit_label": "...", "value": <n or [lo,hi]>}]
    Shape out: {"<key>": {"low": f, "high": f, "mid": f, "n": int,
                          "low_unit": str, "high_unit": str}}
    """
    spans: Dict[str, Dict[str, Any]] = {}
    for e in (unit_estimates or []):
        if not isinstance(e, dict):
            continue
        key = str(e.get("metric") or "").strip()
        b = _bounds(e.get("value"))
        if not key or b is None:
            continue
        label = str(e.get("unit_label") or "a unit").strip()[:60]
        s = spans.setdefault(key, {"low": b[0], "high": b[1], "n": 0,
                                   "low_unit": label, "high_unit": label})
        if b[0] < s["low"]:
            s["low"], s["low_unit"] = b[0], label
        if b[1] > s["high"]:
            s["high"], s["high_unit"] = b[1], label
        s["n"] += 1
    for s in spans.values():
        s["mid"] = (s["low"] + s["high"]) / 2.0
    return spans


def check_unit_coverage(fs: Dict[str, Any],
                        spans: Dict[str, Dict[str, Any]]) -> List[str]:
    """The locked headline must be an aggregation of the run, not a second
    independent guess.

    The fact sheet is built before any section runs and, until this check
    existed, never saw what the simulated units concluded — so nothing tied
    the two together. Both failure directions were observed against known
    answers: a total locked at 1,300-1,450 while units spanned 1,300-1,950
    (the outturn, 1,590, sat in the units' range and outside the published
    one), and a regional cell locked at 5 to 10.5 while the unit that owns
    that region said 2 to 4.

    Intersection alone is too weak — 1,300-1,450 does intersect 1,300-1,950
    and still drops the answer. So both must hold:
      * the locked midpoint sits inside the unit span, and
      * the locked range contains the unit span's midpoint.
    A single unit is not a spread, so n < 2 metrics are skipped.
    """
    errors: List[str] = []
    if not spans:
        return errors
    for m in (fs.get("metrics") or []):
        if not isinstance(m, dict):
            continue
        s = spans.get(str(m.get("key") or "").strip())
        if not s or s.get("n", 0) < 2:
            continue
        b = _bounds(m.get("value"))
        mid = _midpoint(m.get("value"))
        if b is None or mid is None:
            continue
        if not (s["low"] <= mid <= s["high"]):
            errors.append(
                f"metrics.{m.get('key')}: locked midpoint {mid:g} falls outside "
                f"the {s['n']} simulated units' range {s['low']:g}..{s['high']:g} "
                f"({s['low_unit']} lowest, {s['high_unit']} highest). The locked "
                f"value must aggregate what the run produced, not replace it.")
        elif not (b[0] <= s["mid"] <= b[1]):
            errors.append(
                f"metrics.{m.get('key')}: locked range {b[0]:g}..{b[1]:g} excludes "
                f"the midpoint {s['mid']:g} of the units' range "
                f"{s['low']:g}..{s['high']:g} — it clips one side of the run's "
                f"own spread. Widen it or justify the narrowing in the note.")
    return errors


def validate_fact_sheet(fs: Dict[str, Any]) -> List[str]:
    """Code-side arithmetic/shape checks. Returns [] when the sheet is sound."""
    errors: List[str] = []
    if not isinstance(fs, dict):
        return ["fact sheet is not a JSON object"]

    metrics = fs.get("metrics")
    if not isinstance(metrics, list) or len(metrics) < 5:
        errors.append("metrics must be a list with at least 5 entries")
    else:
        for i, m in enumerate(metrics):
            if not isinstance(m, dict) or not m.get("key") or _midpoint(m.get("value")) is None:
                errors.append(f"metrics[{i}] needs 'key' and a numeric 'value' (number or [low, high])")

    for i, b in enumerate(fs.get("baseline_facts") or []):
        if not isinstance(b, dict) or not b.get("key") or _midpoint(b.get("value")) is None:
            errors.append(f"baseline_facts[{i}] needs 'key' and a numeric 'value'")

    topic_kind = fs.get("topic_kind") or "economic"
    scen = fs.get("scenarios")
    if not isinstance(scen, dict):
        # Non-economic topics may legitimately have no scenario economics;
        # the metric locking + injection still applies.
        if topic_kind == "economic":
            errors.append("scenarios missing — required for economic topics "
                          "(bull/base/bear objects)")
        return errors

    # Outcome-shaped scenarios (non-economic): only ordering-free checks.
    is_outcome_shape = all(
        isinstance(scen.get(n), dict) and "direct" not in scen[n]
        for n in ("bull", "base", "bear") if scen.get(n) is not None
    ) and any("outcome" in (scen.get(n) or {}) for n in ("bull", "base", "bear"))

    totals: Dict[str, float] = {}
    gdps: Dict[str, float] = {}
    prob_sum = 0.0
    has_probs = True
    for name in ("bull", "base", "bear"):
        s = scen.get(name)
        if not isinstance(s, dict):
            errors.append(f"scenarios.{name} missing")
            continue
        p = s.get("probability")
        if isinstance(p, (int, float)) and not isinstance(p, bool):
            prob_sum += float(p)
        else:
            has_probs = False
        if is_outcome_shape:
            if _midpoint(s.get("outcome")) is None:
                errors.append(f"scenarios.{name}: outcome must be numeric")
            continue

        direct = _midpoint(s.get("direct"))
        indirect = _midpoint(s.get("indirect"))
        total = _midpoint(s.get("total"))
        mult = _midpoint(s.get("multiplier"))
        gdp = _midpoint(s.get("gdp_contribution"))
        if None in (direct, indirect, total):
            errors.append(f"scenarios.{name}: direct/indirect/total must be numeric")
            continue
        totals[name] = total
        if _rel_err(direct + indirect, total) > 0.10:
            errors.append(
                f"scenarios.{name}: direct({direct:g}) + indirect({indirect:g}) "
                f"= {direct + indirect:g} but total is {total:g} — must match within 10%"
            )
        if mult is not None and direct > 0 and _rel_err(mult, total / direct) > 0.10:
            errors.append(
                f"scenarios.{name}: multiplier says {mult:g} but total/direct "
                f"= {total / direct:.2f} — must match within 10%"
            )
        if topic_kind == "economic" and gdp is None:
            errors.append(f"scenarios.{name}: gdp_contribution missing — chapters "
                          f"WILL quote per-scenario GDP, so it must be locked here")
        if gdp is not None:
            gdps[name] = gdp
            if gdp > total * 1.02:
                errors.append(
                    f"scenarios.{name}: gdp_contribution({gdp:g}) exceeds "
                    f"total({total:g}) — value-add can never exceed gross activity"
                )

    if len(totals) == 3 and not _monotonic(totals):
        errors.append(
            f"scenario totals must run monotonically from bear through base to "
            f"bull — base cannot sit outside the bear/bull span "
            f"(got bear={totals['bear']:g}, base={totals['base']:g}, "
            f"bull={totals['bull']:g})"
        )

    # Cross-check headline metrics against the BASE scenario. Chapters quote
    # both interchangeably, so a sheet that locks total_economic_impact =
    # [320,400] while scenarios.base.total = [270,380] ships two conflicting
    # canons into the report (observed in production). Only metrics in the
    # sheet's own currency unit are compared — counts/percent metrics with
    # "total" in the key (e.g. total attendance) are not economics totals.
    base = scen.get("base")
    if isinstance(base, dict) and not is_outcome_shape and isinstance(metrics, list):
        currency = (fs.get("currency_unit") or "").strip().lower()
        base_of = {
            "direct": _midpoint(base.get("direct")),
            "indirect": _midpoint(base.get("indirect")),
            "total": _midpoint(base.get("total")),
            "gdp": _midpoint(base.get("gdp_contribution")),
        }
        for m in metrics:
            if not isinstance(m, dict):
                continue
            if (m.get("unit") or "").strip().lower() != currency or not currency:
                continue
            key = str(m.get("key") or "").lower()
            # Skip anything that does not name an effect: a stock or a level
            # shares no canon with a scenario figure, so a mismatch between
            # them is not a contradiction to resolve.
            if not _EFFECT_KEY_RE.search(key):
                continue
            if "gdp" in key:
                field = "gdp"
            elif "total" not in key:
                continue
            elif "direct" in key and "indirect" not in key:
                field = "direct"
            elif "indirect" in key:
                field = "indirect"
            else:
                field = "total"
            mid_metric = _midpoint(m.get("value"))
            mid_base = base_of.get(field)
            if mid_metric is None or mid_base is None or mid_base == 0:
                continue
            if _rel_err(mid_metric, mid_base) > 0.10:
                errors.append(
                    f"metrics.{m.get('key')} ({mid_metric:g}) conflicts with "
                    f"scenarios.base.{'gdp_contribution' if field == 'gdp' else field} "
                    f"({mid_base:g}) — chapters quote both, so they must agree "
                    f"within 10%; align one of them"
                )
    if len(gdps) == 3 and not _monotonic(gdps):
        errors.append(
            f"scenario gdp_contribution must run monotonically from bear "
            f"through base to bull "
            f"(got bear={gdps['bear']:g}, base={gdps['base']:g}, bull={gdps['bull']:g})"
        )
    if has_probs and prob_sum > 0 and not (0.8 <= prob_sum <= 1.2):
        errors.append(f"scenario probabilities sum to {prob_sum:.2f}, expected ~1.0")

    return errors


def _fmt_value(v: Any) -> str:
    if isinstance(v, (list, tuple)) and len(v) == 2:
        return f"{v[0]:g}–{v[1]:g}"
    return f"{v}" if v is not None else "—"


def render_fact_sheet_md(fs: Dict[str, Any]) -> str:
    """Compact markdown rendering, injected into every section prompt."""
    lines = [f"Currency unit: {fs.get('currency_unit', '(unspecified)')}", ""]
    lines.append("| key | metric | value | unit | source | note |")
    lines.append("|---|---|---|---|---|---|")
    for m in fs.get("metrics", []) or []:
        lines.append(
            f"| {m.get('key', '')} | {m.get('label', '')} | {_fmt_value(m.get('value'))} "
            f"| {m.get('unit', '')} | {m.get('source', '')} | {m.get('note', '')} |"
        )
    baseline = fs.get("baseline_facts") or []
    if baseline:
        lines.append("")
        lines.append("REAL-WORLD BASELINE FACTS (web-verified — the ONLY real-world "
                     "numbers the report may cite):")
        lines.append("| key | fact | value | unit | note |")
        lines.append("|---|---|---|---|---|")
        for b in baseline:
            lines.append(
                f"| {b.get('key', '')} | {b.get('label', '')} | {_fmt_value(b.get('value'))} "
                f"| {b.get('unit', '')} | {b.get('note', '')} |"
            )
    scen = fs.get("scenarios") or {}
    if scen:
        names = [n for n in ("bull", "base", "bear") if isinstance(scen.get(n), dict)]
        outcome_shape = names and all("direct" not in scen[n] for n in names)
        lines.append("")
        if outcome_shape:
            lines.append("| scenario | outcome | probability |")
            lines.append("|---|---|---|")
            for name in names:
                s = scen[name]
                lines.append(f"| {name} | {_fmt_value(s.get('outcome'))} "
                             f"| {s.get('probability', '—')} |")
        else:
            lines.append("| scenario | direct | indirect | total | multiplier "
                         "| gdp_contribution | probability |")
            lines.append("|---|---|---|---|---|---|---|")
            for name in names:
                s = scen[name]
                lines.append(
                    f"| {name} | {_fmt_value(s.get('direct'))} "
                    f"| {_fmt_value(s.get('indirect'))} | {_fmt_value(s.get('total'))} "
                    f"| {_fmt_value(s.get('multiplier'))} "
                    f"| {_fmt_value(s.get('gdp_contribution'))} "
                    f"| {s.get('probability', '—')} |"
                )
    return "\n".join(lines)


_QUERY_PLAN_SYSTEM = """\
A report is about to be written for the question below. List the REAL-WORLD
reference facts its chapters will inevitably cite as numbers (venue/airport
capacity, tax rates, host GDP size, market size, baseline statistics...).
Output STRICT JSON only: {"queries": ["<web search query>", ...]} —
1 to 3 queries, each targeting one verifiable baseline fact, phrased like a
Google search in the question's main language."""


def collect_web_context(requirement: str, llm=None) -> Optional[str]:
    """Grounding web searches for the fact-sheet pass. With an llm, one cheap
    call plans up to 3 baseline-fact queries (so baseline_facts can be
    web-verified); always includes a search on the question itself.
    Best-effort: any failure degrades to fewer/no results."""
    try:
        from .web_search import is_configured, search, format_results_for_llm
        if not is_configured():
            return None
        queries = [(requirement or "")[:300]]
        if llm is not None:
            try:
                plan = llm.chat_json(
                    messages=[
                        {"role": "system", "content": _QUERY_PLAN_SYSTEM},
                        {"role": "user", "content": (requirement or "")[:1500]},
                    ],
                    temperature=0.1,
                )
                extra = [q for q in (plan or {}).get("queries", [])
                         if isinstance(q, str) and q.strip()][:3]
                queries.extend(q.strip()[:200] for q in extra)
            except Exception as e:
                logger.warning(f"fact sheet query planning skipped: {e}")
        blocks = []
        for i, q in enumerate(queries):
            try:
                payload = search(q, max_results=5, search_depth="basic",
                                 include_answer=True, stage="fact-sheet")
                if not payload.get("error"):
                    blocks.append(format_results_for_llm(
                        payload, header=f"Baseline search results ({i + 1})"))
            except Exception as e:
                logger.warning(f"fact sheet search '{q[:60]}' failed: {e}")
        return "\n\n".join(blocks) or None
    except Exception as e:
        logger.warning(f"fact sheet web context skipped: {e}")
        return None


_UNIT_POLL_SYSTEM = """\
A report is about to lock its headline numbers for the question below. First
we poll the simulated organisation for what ITS OWN units think those numbers
are. List the interview topics that will surface a NUMBER from each distinct
unit — one topic per headline quantity the report must answer, phrased to ask
for a figure and its basis, not an opinion.
Output STRICT JSON only: {"topics": ["<interview topic>", ...]} — 1 to 4."""

_UNIT_DISTIL_SYSTEM = """\
Below are transcripts of simulated organisational units answering questions
about the quantities a report must forecast. Extract every NUMERIC position a
unit took on a headline quantity.

Output STRICT JSON only:
{"estimates": [{"metric": "<snake_case id, reused across units for the SAME
quantity>", "unit_label": "<which unit said it>", "value": <number or
[low, high]>, "unit": "<unit of measure>"}]}

Rules:
- The same quantity must get the same "metric" key across units, otherwise the
  spread cannot be computed. Two units disagreeing about 2025 total demand are
  two entries with one shared key.
- Only real numeric positions. Skip prose, confidence scores, probabilities
  and sensitivity coefficients — those are not forecasts of the quantity.
- Empty list if the transcripts contain no numeric positions."""


def collect_unit_estimates(ask_fn, requirement: str, llm=None,
                           max_agents: int = 8) -> Optional[List[Dict[str, Any]]]:
    """Poll the simulated units for their own numeric positions, BEFORE the
    fact sheet locks anything.

    ask_fn(topic: str, max_agents: int) -> str is the caller's interview
    facility (ReportAgent passes its `interview_agents` tool). Mirrors
    collect_web_context: best-effort, any failure returns None and the fact
    sheet is built exactly as it was before.

    Without this the fact sheet has the question, the user doc, the world
    model's key variables and web search — but nothing the run itself
    produced, so the headline is free to contradict the body. See
    check_unit_coverage for the two production failures that motivated it.
    """
    if not callable(ask_fn):
        return None
    try:
        topics = [(requirement or "")[:300]]
        if llm is not None:
            try:
                plan = llm.chat_json(
                    messages=[
                        {"role": "system", "content": _UNIT_POLL_SYSTEM},
                        {"role": "user", "content": (requirement or "")[:1500]},
                    ],
                    temperature=0.1,
                )
                extra = [q for q in (plan or {}).get("topics", [])
                         if isinstance(q, str) and q.strip()][:4]
                if extra:
                    topics = [q.strip()[:200] for q in extra]
            except Exception as e:
                logger.warning(f"unit-poll topic planning skipped: {e}")

        blocks = []
        for i, topic in enumerate(topics):
            try:
                text = ask_fn(topic, max_agents)
                if isinstance(text, str) and text.strip():
                    blocks.append(f"--- Unit poll {i + 1}: {topic}\n{text.strip()}")
            except Exception as e:
                logger.warning(f"unit poll '{topic[:60]}' failed: {e}")
        if not blocks:
            return None
        if llm is None:
            return None

        result = llm.chat_json(
            messages=[
                {"role": "system", "content": _UNIT_DISTIL_SYSTEM},
                {"role": "user", "content": "\n\n".join(blocks)[:20000]},
            ],
            temperature=0.1,
        )
        estimates = [e for e in (result or {}).get("estimates") or []
                     if isinstance(e, dict) and e.get("metric")
                     and _bounds(e.get("value")) is not None]
        logger.info(f"unit estimates collected: {len(estimates)} numeric "
                    f"positions from {len(blocks)} polls")
        return estimates or None
    except Exception as e:
        logger.warning(f"unit estimate collection skipped: {e}")
        return None


def render_unit_spans_block(spans: Dict[str, Dict[str, Any]]) -> str:
    """The units' own spread, injected into the fact-sheet prompt."""
    if not spans:
        return ""
    lines = ["\nWHAT THE SIMULATED UNITS THEMSELVES ESTIMATED — your locked "
             "values must aggregate these, not replace them. Reuse these "
             "metric keys where they match a metric you are locking:"]
    for key, s in spans.items():
        if s.get("n", 0) < 1:
            continue
        lines.append(
            f"  {key}: {s['low']:g} to {s['high']:g} across {s['n']} unit(s) "
            f"(lowest {s['low_unit']}, highest {s['high_unit']})")
    lines.append("A locked value whose midpoint falls outside a unit range, or "
                 "a locked range that clips one side of it, will be rejected.\n")
    return "\n".join(lines)


_NOTE_AUDIT_SYSTEM = """\
You audit the arithmetic INSIDE a fact sheet's notes. For each metric whose
note shows an explicit calculation (e.g. "6 shows x 55k capacity x 400-600
SGD average price"), recompute it (mind units/scales: k, thousand, million)
and compare with the metric's locked value range. Flag only mismatches
beyond ~15%. Notes without an explicit calculation are FINE — never flag
them. Output STRICT JSON only:
{"mismatches": [{"key": "<metric key>", "problem": "<note says A x B = C but
locked value is D — one of them is wrong>"}]}
Empty list when everything checks out."""


def _check_note_arithmetic(llm, fs: Dict[str, Any]) -> List[str]:
    """LLM spot-check: a note that SHOWS a formula must actually reproduce
    its locked value (production case: note said 60k x 2,000-2,500 SGD but
    the locked range was 160-220M — real product is 120-150M, and the report
    inherited the broken derivation). Best-effort: any failure returns []."""
    try:
        payload = json.dumps(
            {"currency_unit": fs.get("currency_unit"),
             "metrics": fs.get("metrics") or []},
            ensure_ascii=False)
        result = llm.chat_json(
            messages=[
                {"role": "system", "content": _NOTE_AUDIT_SYSTEM},
                {"role": "user", "content": payload[:15000]},
            ],
            temperature=0.1,
        )
        mismatches = (result or {}).get("mismatches") or []
        return [
            f"metrics.{m.get('key')}: note arithmetic mismatch — {m.get('problem')}"
            for m in mismatches if isinstance(m, dict) and m.get("key")
        ]
    except Exception as e:
        logger.warning(f"note-arithmetic spot check skipped: {e}")
        return []


def build_fact_sheet(
    llm,
    requirement: str,
    *,
    time_horizon: str = "4w",
    scenario_mode: str = Config.DEFAULT_SCENARIO_MODE,
    user_doc: Optional[str] = None,
    web_context: Optional[str] = None,
    key_variables: Optional[List[str]] = None,
    baseline_summary: Optional[str] = None,
    unit_estimates: Optional[List[Dict[str, Any]]] = None,
    max_attempts: int = 2,
) -> Optional[Dict[str, Any]]:
    """Generate + machine-validate the fact sheet. None on failure (report
    generation then proceeds without one, exactly the old behaviour).

    key_variables: this topic's measurable quantities from the world model.
    When present, the fact sheet is told to include each as a metric so the
    report's KPI panel is domain-adaptive (economic → 利率/汇率; public-opinion
    → 掉粉率/情绪) instead of the LLM inventing which metrics to report."""
    user_doc_block = (
        f"\nUser-provided baseline document (its real figures take priority):\n{user_doc[:3000]}\n"
        if user_doc else ""
    )
    web_block = f"\n{web_context}\n" if web_context else ""
    # Injected as extra user-prompt context (NOT a schema change) — soft-anchors
    # the KPI panel to the domain's real variables.
    kpi_block = ""
    _kv = [str(v).strip() for v in (key_variables or []) if str(v).strip()][:12]
    if _kv:
        kpi_block = (
            "\nKEY VARIABLES for this topic (from the world model — the KPI "
            "panel MUST cover these, giving a baseline value and a scenario "
            "value for each; they are the core metrics to track for this "
            "domain). Report every label in ENGLISH:\n"
            + ", ".join(_kv) + "\n"
        )
    # C1: a REAL no-event baseline sim ran — its aggregate is the baseline the
    # scenario is measured against. Tell the fact sheet to treat it as the
    # baseline reference (not an estimated one).
    if isinstance(baseline_summary, str) and baseline_summary.strip():
        kpi_block += (
            "\n[A real no-event counterfactual baseline simulation was run — "
            "report results as DEVIATIONS from it; do not invent an estimated "
            "baseline]\n"
            + baseline_summary.strip()[:1500] + "\n"
        )
    # The run's own numbers. Until this block existed the sheet was built from
    # the question, the user doc, the key variables and web search — nothing
    # the simulation produced — so the locked headline could contradict the
    # body freely. Gate: REPORT_UNIT_COVERAGE (default on).
    spans = (unit_estimate_spans(unit_estimates)
             if env_on("REPORT_UNIT_COVERAGE") else {})
    kpi_block += render_unit_spans_block(spans)

    messages = [
        {"role": "system", "content": _FACT_SHEET_SYSTEM},
        {"role": "user", "content": _FACT_SHEET_USER.format(
            requirement=(requirement or "").strip(),
            time_horizon=time_horizon,
            scenario_mode=scenario_mode,
            user_doc_block=user_doc_block,
            web_block=web_block,
        ) + kpi_block},
    ]
    try:
        for attempt in range(1, max_attempts + 1):
            fs = llm.chat_json(messages=messages, temperature=0.2)
            if not isinstance(fs, dict):
                errors = ["response was not a JSON object"]
            else:
                errors = validate_fact_sheet(fs)
            if not errors:
                # Shape and arithmetic are sound. The remaining two checks are
                # soft: they drive a retry but are ACCEPTED on the last attempt,
                # because a sheet that mildly violates one of them still beats
                # losing the locking mechanism altogether and letting every
                # section invent its own numbers again.
                soft = check_unit_coverage(fs, spans) + _check_note_arithmetic(llm, fs)
                if not soft or attempt >= max_attempts:
                    if soft:
                        logger.warning("fact sheet accepted with unresolved soft "
                                       f"checks on final attempt: {soft}")
                    logger.info(f"fact sheet locked on attempt {attempt} "
                                f"({len(fs.get('metrics', []))} metrics, "
                                f"{len(spans)} unit-covered)")
                    return fs
                errors = soft
            logger.warning(f"fact sheet attempt {attempt} failed validation: {errors}")
            messages.append({"role": "assistant", "content": json.dumps(fs, ensure_ascii=False)})
            messages.append({"role": "user", "content": _RETRY_TEMPLATE.format(
                errors="\n".join(f"- {e}" for e in errors))})
    except Exception as e:
        logger.warning(f"fact sheet generation failed, continuing without one: {e}")
    return None


# Injected into every section's system prompt when a fact sheet exists.
FACT_SHEET_SECTION_DIRECTIVE = """\
【数字事实表 — 本报告唯一的数字口径】
下表是本报告在开篇前锁定的数字事实表。它是全报告唯一合法的数字来源：

{fact_sheet_md}

数字纪律（违反视为错误输出）：
1. 章节中出现的每一个总量、区间、乘数、情景数字都必须与上表一致 —
   可以复述、换算（说明换算逻辑）或引用其区间内的值，但不得另造新口径。
2. 检索结果与上表冲突时：保留上表数字为准，可将差异作为洞察指出。
3. 表中没有的数字：要么明确标注为假设（并保持与表内量级自洽），
   要么不写。禁止为了行文气势发明新的精确数字。
4. 情景章节的 bull/base/bear 数字（含 gdp_contribution）必须逐项等于
   上表 scenarios 中的值。
5. 禁止编造推导算式。引用锁定值时直接引用；只有当算式的每个输入都
   来自上表、且乘除结果与你写出的结论真实相符时，才允许展示计算
   过程。为了"凑出"某个锁定值而逆向拼一条对不上的公式，是最严重
   的违规。
6. 现实世界的基线数字（机场吞吐量、税率、场馆容量、GDP 总量等）
   只准引用 REAL-WORLD BASELINE FACTS 表中的值；不在该表中的现实
   数字不要写出具体数值，用定性描述代替。"""


# ── Per-section numeric digest (Phase 2) ────────────────────────────

_DIGEST_SYSTEM = """\
You extract the numeric claims from one report chapter so later chapters
can stay consistent with it. Output a terse bullet list (max ~15 bullets,
max 600 characters total): each bullet = metric name + the exact value/range
+ unit as stated in the chapter. Include every table's key rows. Also list
the chapter's 1-2 non-numeric core conclusions as the final bullets.
No preamble, no commentary — bullets only, in the chapter's language."""


def extract_numeric_digest(llm, section_title: str, content: str) -> str:
    """Distil a finished section into a numbers-first digest for later
    sections' context. Falls back to a plain truncation on any failure."""
    try:
        digest = llm.chat(
            messages=[
                {"role": "system", "content": _DIGEST_SYSTEM},
                {"role": "user", "content": f"Chapter: {section_title}\n\n{content[:12000]}"},
            ],
            temperature=0.1,
            max_tokens=600,
        )
        digest = (digest or "").strip()
        if digest:
            return digest[:2500]
    except Exception as e:
        logger.warning(f"numeric digest failed for '{section_title}': {e}")
    # Fallback: head of the section (old behaviour, smaller cap).
    return content[:1500]


# ── Post-assembly consistency audit (Phase 3) ───────────────────────

_AUDIT_SYSTEM = """\
You are a merciless numbers auditor for a consulting report. You receive the
full report and its locked fact sheet. Find every quantitative defect:

- "fact_sheet_conflict": a number in the report contradicts the fact sheet
- "cross_section_conflict": the same metric appears with different values
  in different chapters
- "arithmetic_error": a table or computation that doesn't add up
  (components vs total, multiplier vs total/direct, price x volume)
- "implausible_value": a magnitude that fails a basic sanity check

Output STRICT JSON only:
{"issues": [
  {"severity": "high" | "medium" | "low",
   "type": "<one of the four above>",
   "quote": "<EXACT text copied from the report, <=200 chars>",
   "problem": "<one line: what is wrong>",
   "suggestion": "<one line: the corrected statement or value>"}
]}

Only report defects you can demonstrate from the text; no style feedback.
An empty issues list is a valid answer."""


def audit_report_consistency(
    llm,
    full_markdown: str,
    fact_sheet_md: Optional[str],
) -> Optional[Dict[str, Any]]:
    """One-pass numeric audit of the assembled report. Returns
    {"issues": [...]} or None on failure. Never raises."""
    fact_block = (
        f"FACT SHEET (locked source of truth):\n{fact_sheet_md}\n\n"
        if fact_sheet_md else
        "No fact sheet was available for this run — audit only for "
        "cross-section conflicts and arithmetic errors.\n\n"
    )
    user_msg = f"{fact_block}REPORT:\n{full_markdown[:90000]}"
    # Two attempts: audits with many findings + long quotes overran the old
    # 4096-token default and the truncated JSON failed to parse — twice the
    # whole audit stage silently skipped. Attempt 2 also tightens the ask so
    # the output physically fits.
    for attempt in (1, 2):
        try:
            result = llm.chat_json(
                messages=[
                    {"role": "system", "content": _AUDIT_SYSTEM},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.1,
                max_tokens=8192,
            )
            if isinstance(result, dict) and isinstance(result.get("issues"), list):
                return result
            logger.warning("consistency audit returned unexpected shape; "
                           f"attempt {attempt}/2")
        except Exception as e:
            logger.warning(f"consistency audit attempt {attempt}/2 failed: {e}")
        user_msg = (
            f"{fact_block}REPORT:\n{full_markdown[:90000]}\n\n"
            "NOTE: your previous output was invalid/truncated JSON. Output "
            "AT MOST the 10 most severe issues, keep every quote under 150 "
            "characters, and emit strict JSON only."
        )
    return None


# ── Audit auto-fix v1 (surgical quote replacement) ──────────────────

_AUTOFIX_SYSTEM = """\
You fix ONE quoted fragment of a report. You get the fragment, what is wrong
with it, a correction suggestion, and the locked fact sheet. Rewrite ONLY the
fragment: same language, same markdown style, minimal change, numbers taken
from the fact sheet (or removed if unavailable). Output ONLY the replacement
text — no quotes around it, no explanation, no preamble."""

# Only these issue types are mechanically safe to auto-fix: both are
# violations of a machine-checkable source of truth. cross_section_conflict
# and implausible_value need editorial judgement about WHICH statement is
# right, so they stay findings-only.
_AUTOFIXABLE_TYPES = {"arithmetic_error", "fact_sheet_conflict"}

# The auditor routinely files a finding and then says, in the same breath, that
# nothing is wrong — "…which is consistent", suggestion "No change needed." It
# stamps those "high" all the same, so severity cannot filter them. Rewriting on
# such a finding is pure downside: across four shipped reports it burned 17 LLM
# calls and produced 14 byte-identical replacements. Believe the auditor and
# skip before spending the call.
_NO_CHANGE_SUGGESTION_RE = re.compile(
    r"^\s*(?:no change (?:needed|required)|none|n/?a)\.?\s*$", re.I)

# Numeric signature of a fragment: the numbers AND the magnitude/unit words that
# give them meaning, so a pure unit correction ($30.2 million -> $30.2 billion)
# still registers as a change.
_NUM_SIGNATURE_RE = re.compile(
    r"-?\d[\d,]*\.?\d*"
    r"|\b(?:million|billion|trillion|thousand|percent|percentage\s+points?|pp|bps)\b"
    r"|%", re.I)


def _numeric_signature(text: str) -> list:
    return sorted(m.replace(",", "").lower()
                  for m in _NUM_SIGNATURE_RE.findall(text or ""))


def apply_audit_autofix(
    llm,
    full_markdown: str,
    audit: Dict[str, Any],
    fact_sheet_md: Optional[str],
) -> tuple:
    """Surgically rewrite high-severity audited defects whose quote appears
    EXACTLY ONCE in the report (unambiguous anchor). Returns
    (new_markdown, results) where results is the audit's issues list with an
    'autofix' outcome stamped on each. Never raises."""
    issues = list((audit or {}).get("issues") or [])
    for issue in issues:
        issue["autofix"] = "skipped"
        try:
            if issue.get("severity") != "high":
                continue
            if issue.get("type") not in _AUTOFIXABLE_TYPES:
                continue
            if _NO_CHANGE_SUGGESTION_RE.match(issue.get("suggestion") or ""):
                issue["autofix"] = "skipped_no_change_needed"
                continue
            quote = issue.get("quote") or ""
            # Anchor safety: long enough to be meaningful, present exactly
            # once so the replacement can't land on the wrong occurrence.
            if len(quote) < 20 or full_markdown.count(quote) != 1:
                issue["autofix"] = "skipped_no_anchor"
                continue
            replacement = llm.chat(
                messages=[
                    {"role": "system", "content": _AUTOFIX_SYSTEM},
                    {"role": "user", "content": (
                        f"FACT SHEET:\n{fact_sheet_md or '(none)'}\n\n"
                        f"FRAGMENT TO FIX:\n{quote}\n\n"
                        f"PROBLEM: {issue.get('problem', '')}\n"
                        f"SUGGESTION: {issue.get('suggestion', '')}"
                    )},
                ],
                temperature=0.1,
                max_tokens=400,
            )
            replacement = (replacement or "").strip().strip('"')
            # Reject rewrites that look degenerate: empty, exploded in size,
            # or carrying meta-text instead of prose.
            if (not replacement
                    or len(replacement) > max(4 * len(quote), 400)
                    or replacement.lower().startswith(("i ", "the fragment", "here is"))):
                issue["autofix"] = "skipped_bad_rewrite"
                continue
            # This pass exists to fix NUMBERS. A rewrite that leaves the numeric
            # signature untouched is not correcting a numeric defect — it is
            # unmandated editorial drift, and drift here silently rewrites
            # already-written prose. One shipped report had 18 "applied" fixes
            # of which this blocks 17: fourteen were byte-identical to the
            # original, and one quietly deleted information ("30 states and the
            # District of Columbia" -> "30 states") on a finding whose own
            # problem text said the original was consistent.
            if _numeric_signature(replacement) == _numeric_signature(quote):
                issue["autofix"] = "skipped_no_number_change"
                continue
            full_markdown = full_markdown.replace(quote, replacement, 1)
            issue["autofix"] = "applied"
            issue["replacement"] = replacement
        except Exception as e:
            logger.warning(f"autofix failed for issue "
                           f"'{str(issue.get('quote', ''))[:60]}': {e}")
            issue["autofix"] = "skipped_error"
    applied = sum(1 for i in issues if i.get("autofix") == "applied")
    logger.info(f"audit autofix: {applied}/{len(issues)} issue(s) applied")
    return full_markdown, issues
