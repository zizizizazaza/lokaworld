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
from typing import Any, Dict, List, Optional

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
  "currency_unit": "<e.g. SGD million>",
  "metrics": [
    {"key": "<snake_case id>", "label": "<short human label>",
     "value": <number or [low, high]>, "unit": "<unit>",
     "source": "WEB" | "MODELED" | "ASSUMED",
     "note": "<one line: where it comes from / what it assumes>"}
  ],
  "scenarios": {
    "bull": {"direct": [low, high], "indirect": [low, high],
              "total": [low, high], "multiplier": [low, high],
              "probability": <0..1>},
    "base": { same fields },
    "bear": { same fields }
  }
}

Rules — violations get the sheet rejected by a machine validator:
1. 8-15 metrics covering everything chapters will need: headline total
   impact, per-sector direct revenue split, attendance/visitors, jobs,
   key baseline facts (capacity, tax rate, occupancy baseline). The
   sector direct-revenue metrics must sum (midpoints) to roughly the
   base-case "direct" range.
2. scenarios: all three of bull/base/bear, in the SAME unit as
   currency_unit. Arithmetic must hold IN EACH scenario:
   direct + indirect = total (midpoints within 10%), and
   multiplier = total / direct (midpoints within 10%).
   Totals must be ordered bear < base < bull. Probabilities sum to ~1.
3. source tags are honest: "WEB" only for facts in the provided search
   results (cite them in note); "MODELED" for your estimate;
   "ASSUMED" for pure working assumptions.
4. Use the language of the question for labels/notes; keys stay English.
5. Be conservative: plausible ranges beat impressive point values. Sanity-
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

    scen = fs.get("scenarios")
    if not isinstance(scen, dict):
        errors.append("scenarios missing — need bull/base/bear objects")
        return errors

    totals: Dict[str, float] = {}
    prob_sum = 0.0
    has_probs = True
    for name in ("bull", "base", "bear"):
        s = scen.get(name)
        if not isinstance(s, dict):
            errors.append(f"scenarios.{name} missing")
            continue
        direct = _midpoint(s.get("direct"))
        indirect = _midpoint(s.get("indirect"))
        total = _midpoint(s.get("total"))
        mult = _midpoint(s.get("multiplier"))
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
        p = s.get("probability")
        if isinstance(p, (int, float)) and not isinstance(p, bool):
            prob_sum += float(p)
        else:
            has_probs = False

    if len(totals) == 3 and not (totals["bear"] < totals["base"] < totals["bull"]):
        errors.append(
            f"scenario totals must be ordered bear < base < bull "
            f"(got bear={totals['bear']:g}, base={totals['base']:g}, bull={totals['bull']:g})"
        )
    if has_probs and prob_sum > 0 and not (0.8 <= prob_sum <= 1.2):
        errors.append(f"scenario probabilities sum to {prob_sum:.2f}, expected ~1.0")

    return errors


def render_fact_sheet_md(fs: Dict[str, Any]) -> str:
    """Compact markdown rendering, injected into every section prompt."""
    lines = [f"Currency unit: {fs.get('currency_unit', '(unspecified)')}", ""]
    lines.append("| key | metric | value | unit | source | note |")
    lines.append("|---|---|---|---|---|---|")
    for m in fs.get("metrics", []) or []:
        v = m.get("value")
        v_str = f"{v[0]:g}–{v[1]:g}" if isinstance(v, (list, tuple)) and len(v) == 2 else f"{v}"
        lines.append(
            f"| {m.get('key', '')} | {m.get('label', '')} | {v_str} "
            f"| {m.get('unit', '')} | {m.get('source', '')} | {m.get('note', '')} |"
        )
    scen = fs.get("scenarios") or {}
    if scen:
        lines.append("")
        lines.append("| scenario | direct | indirect | total | multiplier | probability |")
        lines.append("|---|---|---|---|---|---|")
        for name in ("bull", "base", "bear"):
            s = scen.get(name) or {}

            def rng(key):
                v = s.get(key)
                if isinstance(v, (list, tuple)) and len(v) == 2:
                    return f"{v[0]:g}–{v[1]:g}"
                return f"{v}" if v is not None else "—"

            lines.append(
                f"| {name} | {rng('direct')} | {rng('indirect')} | {rng('total')} "
                f"| {rng('multiplier')} | {s.get('probability', '—')} |"
            )
    return "\n".join(lines)


def collect_web_context(requirement: str) -> Optional[str]:
    """One grounding web search for the fact-sheet pass. Best-effort."""
    try:
        from .web_search import is_configured, search, format_results_for_llm
        if not is_configured():
            return None
        payload = search(
            (requirement or "")[:300], max_results=5, search_depth="basic",
            include_answer=True, stage="fact-sheet",
        )
        if payload.get("error"):
            return None
        return format_results_for_llm(payload, header="Baseline search results")
    except Exception as e:
        logger.warning(f"fact sheet web context skipped: {e}")
        return None


def build_fact_sheet(
    llm,
    requirement: str,
    *,
    time_horizon: str = "4w",
    scenario_mode: str = "dual",
    user_doc: Optional[str] = None,
    web_context: Optional[str] = None,
    max_attempts: int = 2,
) -> Optional[Dict[str, Any]]:
    """Generate + machine-validate the fact sheet. None on failure (report
    generation then proceeds without one, exactly the old behaviour)."""
    user_doc_block = (
        f"\nUser-provided baseline document (its real figures take priority):\n{user_doc[:3000]}\n"
        if user_doc else ""
    )
    web_block = f"\n{web_context}\n" if web_context else ""
    messages = [
        {"role": "system", "content": _FACT_SHEET_SYSTEM},
        {"role": "user", "content": _FACT_SHEET_USER.format(
            requirement=(requirement or "").strip(),
            time_horizon=time_horizon,
            scenario_mode=scenario_mode,
            user_doc_block=user_doc_block,
            web_block=web_block,
        )},
    ]
    try:
        for attempt in range(1, max_attempts + 1):
            fs = llm.chat_json(messages=messages, temperature=0.2)
            if not isinstance(fs, dict):
                errors = ["response was not a JSON object"]
            else:
                errors = validate_fact_sheet(fs)
            if not errors:
                logger.info(f"fact sheet locked on attempt {attempt} "
                            f"({len(fs.get('metrics', []))} metrics)")
                return fs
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
4. 情景章节的 bull/base/bear 数字必须逐项等于上表 scenarios 中的值。"""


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
    try:
        fact_block = (
            f"FACT SHEET (locked source of truth):\n{fact_sheet_md}\n\n"
            if fact_sheet_md else
            "No fact sheet was available for this run — audit only for "
            "cross-section conflicts and arithmetic errors.\n\n"
        )
        result = llm.chat_json(
            messages=[
                {"role": "system", "content": _AUDIT_SYSTEM},
                {"role": "user", "content": f"{fact_block}REPORT:\n{full_markdown[:90000]}"},
            ],
            temperature=0.1,
        )
        if isinstance(result, dict) and isinstance(result.get("issues"), list):
            return result
        logger.warning("consistency audit returned unexpected shape; discarding")
    except Exception as e:
        logger.warning(f"consistency audit failed: {e}")
    return None
