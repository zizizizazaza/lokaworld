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

import ast
import concurrent.futures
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
  "flow": "inflow" | "outflow",
  "currency_unit": "<e.g. SGD million>",
  "metrics": [
    {"key": "<snake_case id>", "label": "<short human label>",
     "value": <number or [low, high]>, "unit": "<unit>",
     "source": "WEB" | "MODELED" | "ASSUMED",
     "derived_from": "<formula over OTHER metric keys, when computed>",
     "primary_input": <true when a MODELED money figure is an input you
                       chose, NOT computed from other metrics>,
     "note": "<one line: where it comes from / what it assumes>"}
  ],
  "baseline_facts": [
    {"key": "<snake_case id>", "label": "<real-world reference fact>",
     "value": <number or [low, high]>, "unit": "<unit>",
     "jurisdiction": "<country this figure is actually FROM, or 'global'>",
     "is_proxy": <true when that jurisdiction is not the run's country>,
     "note": "<which provided search result confirms it>"}
  ],
  "bridges": [
    {"total_key": "<the metrics key this bridge adds up to>",
     "components": [
       {"label": "<short human label>", "delta": <SIGNED number>}
     ]}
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
1a. flow: which way the headline quantity moves for the actor the report
   is written for.
   * "inflow" — revenue, savings, economic impact, benefit. The default,
     and what the scenario fields below are shaped for.
   * "outflow" — a fiscal cost, a subsidy bill, an expenditure programme.
     Money LEAVING. When flow is "outflow": omit gdp_contribution and
     multiplier entirely — a subsidy is a transfer, not output, and a
     "multiplier on expenditure" is a different claim from the one those
     fields make — and remember that the BEAR case is the one with the
     LARGEST number, because a worse world costs more.
   Getting this wrong inverts the report. A shipped Egyptian bread-subsidy
   sheet filled gdp_contribution anyway, so the Bear case — the fiscal
   blow-out — came out with the HIGHEST "GDP contribution", telling the
   reader that overspending is the best outcome. A Japanese childcare sheet
   named its subsidy bill `direct_revenue_childcare_subsidy` while its own
   note said "annual fiscal cost", and the chapters then wrote about
   "direct revenue from the subsidy expansion".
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
8. UNITS MUST CARRY THEIR DENOMINATOR, AND THE ARITHMETIC MUST CLOSE.
   * A per-unit figure is written "<CCY> per <thing>" — "AED per case",
     "VND per kWh", "PHP per admission". Never a bare "AED" for something
     that is really a price per case: the unit is what tells a reader, and
     a machine, that it has to be multiplied before it becomes a total.
   * Whenever the sheet carries a per-unit price, it must ALSO carry the
     volume it applies to, as a count ("cases", "admissions", "kWh"). Price
     without volume cannot be checked against any total.
   * price x volume must land in the same magnitude as the revenue totals
     you state. If it does not, one of them is wrong — resolve it BEFORE
     you output, do not leave both on the sheet.
   * If the published headline figure is a BASE rate that gets multiplied
     by a weight, severity index or case-mix factor before anyone is
     actually paid, put BOTH on the sheet: the base rate (cite it), and the
     average amount actually paid per unit, with the factor stated in the
     note. A report that quotes a DRG base rate of AED 8,500 in one
     sentence and a DRG payment of AED 82,000 in the next, with nothing
     bridging them, has already lost the reader — this happened, twice.
9. LOCK THE QUANTITIES THE ARGUMENT ACTUALLY RUNS ON. The metrics above
   are inputs and outputs; a decision report argues with the quantities
   BETWEEN them — the threshold at which behaviour changes, the elasticity
   linking one driver to an outcome, the trigger a decision-maker watches.
   Those belong on this sheet too. If chapters will say "hospitals refuse
   above X" or "each 1% of wage growth costs Y", lock X and Y HERE.
   Anything not on the sheet is invented separately by every chapter, and
   they will not agree: one shipped report put the same refusal threshold
   at "negative contribution of AED 35,000" in the prose and at
   "AED 65,000-75,000" in its own chart, both correct in different frames,
   with the conversion stated nowhere.
   State each such quantity in ONE frame and name it: a threshold is
   either a ratio, or a currency amount, or a percentage — pick one, say
   which, and give the conversion in `note` if chapters will need another.

   LOCK EACH TRIGGER IN THE UNIT THE READER WILL WATCH. If the question
   asks "at what exchange rate / price / volume does X happen", the
   answer to THAT question is a metric on this sheet, with `derived_from`
   showing how it follows from the threshold — not something a chapter
   works out from the threshold in prose. A shipped Egyptian sheet locked
   the deficit-widening threshold as 15,000 EGP/tonne and stopped. The
   Executive Summary then derived the exchange-rate trigger itself and got
   "~EGP 52/USD"; the sheet's own numbers (baseline 250 x 48.5 = 12,125,
   sensitivity 250 EGP/tonne per 1 EGP/USD) put it at 60, and "52" went
   out seven times including a chapter title. Lock
     "fx_trigger_deficit_widening": 60, "unit": "EGP per USD",
     "derived_from": "deficit_threshold_egp_per_tonne / global_wheat_price"
   and the chapters can only quote it.

   BOTH SIDES OF EVERY SUBTRACTION GO ON THE SHEET. Viability reports run
   on "margin = revenue − cost", and locking only the revenue side is how
   this fails. One shipped sheet locked the payment side in four
   interlocking metrics — base rate, gap, marginal factor, average paid —
   and locked NOT ONE cost figure. The report then invented three that
   disagreed: an average payment of AED 27,000/case, a "fully loaded cost"
   of AED 26,700-33,000/case, and a marginal contribution of AED
   3,000-4,500/case. 27,000 − 29,850 is −2,850, not +3,750.
   So: if any chapter will state a margin or contribution per unit, this
   sheet carries the revenue per unit, the COST per unit, and the
   resulting margin — and the cost metric's key says WHICH cost it is
   (`variable_cost_per_case` vs `fully_loaded_cost_per_case`). A marginal
   contribution nets off VARIABLE cost; subtracting a fully loaded figure
   changes the sign and the conclusion. If the report needs both concepts,
   lock both, named separately, and say in `note` which one the margin
   uses.

   A PUBLISHED BASE RATE MUST REACH THE RATE YOU ACTUALLY USE. When the
   headline figure is a base plus a factor on the increment above it —
   base + factor x gap — that arithmetic has to land on the effective
   rate you lock, because the base is the CITED number and the effective
   rate is what every later ratio divides by. One shipped sheet locked
   base 8,500, gap 25,000 and factor 0.6, implying 23,500, beside an
   average payment of 52,000-65,000. The report then set three refusal
   thresholds — 18-25k, 35-45k, 45-55k — against that 52-65k band, so two
   of the three could never be reached, while the chapter argued refusal
   was imminent. If a case weight, severity index or add-on is what
   bridges the gap, that multiplier is itself a locked metric — put it on
   the sheet and say so in `note`.
10. JURISDICTION HONESTY. Every baseline_fact carries the country it is
   actually FROM, and is_proxy is true whenever that is not the country
   this run is about. A foreign figure may be used as a proxy — that is
   normal research practice when no in-country benchmark is published —
   but it must SAY it is one. Two things are forbidden outright:
   * presenting a foreign figure as if it were an in-country observation;
   * claiming a small or zero deviation between two figures denominated
     in DIFFERENT currencies. "AED 10,000 vs USD 10,000, 0% deviation
     (currency-adjusted)" is not a calibration, it is a 3.7x error with
     a reassuring label. Convert honestly or declare the deviation
     unquantifiable.
   If the searches produced NO in-country benchmark, that is a finding:
   emit the proxy with is_proxy true, or omit the fact. Never invent an
   in-country number to fill the gap.

11. THE KEY MUST SAY WHAT THE NOTE SAYS. Chapters are written from the
   metric key, not from your note. So a key that calls money coming in
   what the note calls money going out will be read the wrong way round
   for the whole report: `direct_revenue_childcare_subsidy` with the
   note "annual fiscal cost of the expanded allowance" produced a
   chapter about the revenue a subsidy generates. Money the subject
   pays out is a cost / expenditure / outlay in the key too.

12. ONE SHEET, ONE CURRENCY. Every money metric is denominated in the
   sheet's currency_unit. A metric that has to stay in another currency
   — a globally priced commodity, a figure only published in USD — is
   allowed, but its note must carry the conversion basis (the rate and
   its date), because later sections multiply these numbers together
   and a missing rate is a silent factor-of-fifty error.

13. LOCK THE BRIDGE, NOT JUST THE ANSWER. Any headline metric that is a
   NET of several pieces — a fiscal balance, a net benefit, a margin —
   gets an entry in "bridges": the signed components, and the metrics
   key they add up to. Every component carries its own sign: money in
   is positive, money out is negative. The components must sum EXACTLY
   to the value of that metric; a machine checks the sum.
   This exists because locking only the answer does not work. A shipped
   Japanese sheet locked municipal_fiscal_balance = -50 and left the
   pieces to the chapters. Five of six chapters rebuilt the bridge on
   their own and picked the opposite sign for one ¥100bn term, so their
   arithmetic came to -250 while every one of them still wrote the
   locked -50 beside it. One chapter's chart displayed -250 and its own
   prose said -50 three times; another wrote
   "capacity cost ¥250bn ... 400 - 100 - 300 - 50 = -50", substituting
   the answer for a component to make the line close.
   Ambiguous terms are the ones that break: decide ONCE here whether a
   leakage is a debit against gross or an item that never entered, and
   name it so the sign is obvious from the label ("substitution leakage
   (already excluded above)" vs "tax recovered from substitution").

14. IF YOU COMPUTED IT, SAY HOW. Any metric whose value you obtained by
   arithmetic on OTHER metrics on this sheet carries `derived_from`: the
   formula, written with those metrics' keys and + - * / ( ). A machine
   evaluates it against the values you locked, so it has to come out.
     "key": "annual_wheat_import_cost", "value": 190.6,
     "unit": "EGP billion",
     "derived_from": "annual_wheat_import_volume * global_wheat_price
                      * egp_usd_exchange_rate / 1e9"
   Leave it out only for a figure that is observed or assumed outright,
   never for one you worked out.
   This matters because a computed number and its inputs drift apart the
   moment nothing recomputes them. A shipped Egyptian sheet locked a
   baseline (98), a scenario span (100-150) and a "subsidy cost increase"
   of 0.3-25 percent — but (150-98)/98 is 53 percent, so the chapters
   quoted three different answers to the same question and the section
   heading a fourth. Percentage changes, totals, per-unit rates, net
   balances and shares are the usual carriers: if you divided, multiplied
   or netted anything to get a value, that value needs its formula.

15. EVERY MODELED MONEY FIGURE DECLARES WHAT IT IS. A metric with source
   MODELED and a currency unit carries exactly one of:
     "derived_from": "<formula>"      — you computed it from other metrics
     "primary_input": true            — you chose it as an input; nothing
                                        on the sheet produces it
   Neither is a rejection. This exists because "fiscal revenue" on a
   Chilean sheet was locked at CLP 3,350 bn with no formula; the sheet's
   own inputs (260,000 t × USD 13,000 × 950) give 3,211 bn — the
   producers' GROSS SALES — and the state's royalty share is 30–40% of
   that. One formula would have shown the three-fold slip before a word
   was written. Also: a value is a point or a range, never [x, x].
"""

_FACT_SHEET_USER = """\
Question the report must answer:
>>> {requirement} <<<

Time horizon: {time_horizon} | Scenario narration mode: {scenario_mode}
{geo_block}{user_doc_block}{web_block}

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


def _norm_unit(u: Any) -> str:
    """Unit string reduced to a comparable form: collapsed spaces, lowercase."""
    return re.sub(r"\s+", " ", str(u or "").strip().lower())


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


# ── Dimensional consistency ───────────────────────────────────────────
#
# The unit strings already state the arithmetic: "AED per case" x "cases" is
# "AED". Nothing checked it, so a sheet could lock a per-case tariff, a case
# count and a revenue total that are off by an order of magnitude from each
# other and pass every existing test — they are all internally consistent
# WITHIN their own block.
#
# Shipped example (proj_adf1661603cc, Abu Dhabi):
#     drg_tariff_rate               8500        AED per case   (WEB, from DOH)
#     total_annual_high_cost_cases  5000        cases
#     direct_revenue_high_cost      [250, 350]  AED million
# 8,500 x 5,000 = AED 42.5M against a stated 250-350M — 6-8x apart. The report
# then built its whole threshold scale (cost-to-tariff 0.85-1.15) on the 8,500
# denominator while quoting revenue from the other magnitude, and its one
# worked example used a third figure again (AED 52,000/case). A CFO checking
# 5,000 x 8,500 stops reading there.
_SCALE_WORDS = {
    "": 1.0, "thousand": 1e3, "k": 1e3, "million": 1e6, "mn": 1e6, "m": 1e6,
    "billion": 1e9, "bn": 1e9, "b": 1e9, "trillion": 1e12, "tn": 1e12,
}
# Leading currency code of a unit string: "AED per case", "BRL million", "USD".
_CCY_HEAD_RE = re.compile(
    r"^(USD|EUR|GBP|JPY|CNY|RMB|HKD|SGD|AED|SAR|QAR|KWD|BHD|OMR|INR|IDR|MYR|"
    r"THB|PHP|VND|KRW|TWD|AUD|NZD|CAD|CHF|SEK|NOK|DKK|PLN|TRY|RUB|BRL|MXN|"
    r"ZAR|ILS|EGP|NGN|KES|"
    # Added after a Chilean sheet slipped every currency check because CLP was
    # not on this list — a list that has to name the world, not the runs so far.
    r"CLP|ARS|COP|PEN|UYU|BOB|PYG|GTQ|DOP|MAD|TND|DZD|PKR|BDT|LKR|NPR|MMK|"
    r"KHR|LAK|MNT|UZS|KZT|UAH|GEL|AMD|AZN|GHS|TZS|UGX|ETB|RWF|XOF|XAF|MUR|"
    r"JOD|LBP|IQD|IRR)\b", re.I)

_CURRENCY_CODES = frozenset({
    "USD", "EUR", "GBP", "JPY", "CNY", "RMB", "HKD", "SGD", "AED", "SAR",
    "QAR", "KWD", "BHD", "OMR", "INR", "IDR", "MYR", "THB", "PHP", "VND",
    "KRW", "TWD", "AUD", "NZD", "CAD", "CHF", "SEK", "NOK", "DKK", "BRL",
    "MXN", "ZAR", "TRY", "NGN", "EGP", "PLN", "RUB",
    # Same additions as _CCY_HEAD_RE: CLP was absent when a Chilean sheet ran.
    "CLP", "ARS", "COP", "PEN", "UYU", "BOB", "PYG", "GTQ", "DOP", "MAD", "TND", "DZD", "PKR", "BDT", "LKR", "NPR", "MMK", "KHR", "LAK", "MNT", "UZS", "KZT", "UAH", "GEL", "AMD", "AZN", "GHS", "TZS", "UGX", "ETB", "RWF", "XOF", "XAF", "MUR", "JOD", "LBP", "IQD", "IRR",
})
# Only flag a gap this large. A legitimate model puts ancillary revenue, case
# weights, multipliers and second-order effects between a unit rate and a
# total. Measured on 64 shipped sheets: at 3x this reported two sheets whose
# gap was ~3.3x and legitimate; the real defect was 10x. Raised to 5x, which
# keeps the true positive and drops both.
_DIMENSION_TOL = 5.0

# A per-unit figure that is NOT the revenue-side price, and so is not expected
# to reconcile with a revenue total. Both false positives at the old tolerance
# were of this shape: "hospital_cost_per_case" x volume is not revenue, and
# "bpjs_refusal_tariff_threshold" is a trigger level rather than a price at
# all (its own range spanned 22x, i.e. the sheet did not know it either).
_NON_PRICE_KEY_RE = re.compile(
    r"threshold|_cost|cost_|wage|salary|expense|margin|billing|"
    r"subsid|penalt|deduct|copay|co_pay|out_of_pocket", re.I)

# price x volume is REVENUE, so only a revenue-shaped total is a fair
# comparison. An "impact" or "GDP contribution" figure legitimately sits a
# multiplier away from revenue — comparing against it reported a 6.7x gap on a
# sheet that was merely stating an economy-wide impact, which is not the same
# claim as "these cannot both hold".
_REVENUE_KEY_RE = re.compile(r"revenue|turnover|sales|billings?_total|receipts",
                             re.I)


# A key/label that names a per-unit price even when the unit string forgot to.
# The dimensional check reads units, and a sheet that writes "AED" instead of
# "AED per case" walks straight past it — which is exactly what happened on the
# rerun of the very sheet the check was built for: the tariff came back as a
# bare "AED", no count metric was emitted at all, and the check passed
# vacuously while the report still put AED 8,500 and AED 82,000-88,000 in the
# same sentence as the price of one case.
_RATE_KEY_RE = re.compile(
    r"(?:^|_)(?:tariff|base_?rate|unit_?price|price_?per|rate_?per|"
    r"per_?case|per_?unit|per_?patient|case_?rate|payment_?rate)(?:_|$)"
    r"|tariff|base rate|per case|per unit|per patient", re.I)


def _parse_unit(unit: Any) -> Optional[Dict[str, Any]]:
    """Structure a unit string: a currency rate, a currency amount, or a count.

    "AED per case"  -> rate,   ccy AED, scale 1,   per "case"
    "AED million"   -> amount, ccy AED, scale 1e6
    "cases"         -> count,  of "case"
    Anything else (index, ratio, days, percent, score) -> None, deliberately:
    those carry no arithmetic relationship this check can test.
    """
    u = re.sub(r"\s+", " ", str(unit or "")).strip()
    if not u:
        return None
    m = re.match(r"^([A-Za-z]{3})\s*(?:/|\bper\b)\s*(.+)$", u, re.I)
    if m and m.group(1).upper() in _CURRENCY_CODES:
        denom = re.sub(r"s$", "", m.group(2).strip().lower())
        return {"kind": "rate", "ccy": m.group(1).upper(), "scale": 1.0,
                "per": denom}
    m = re.match(r"^([A-Za-z]{3})(?:\s+(\w+))?$", u, re.I)
    if m and m.group(1).upper() in _CURRENCY_CODES:
        scale = _SCALE_WORDS.get((m.group(2) or "").lower())
        if scale is not None:
            return {"kind": "amount", "ccy": m.group(1).upper(), "scale": scale}
        return None
    # A volume, with or without a period qualifier. "cases per year" is the
    # natural way to write an annual count and the first version of this
    # parser did not recognise it — so a sheet that stated its volume that way
    # slipped past the check entirely, twice. The period is discarded on
    # purpose: the price it multiplies is per case, not per case-year, and the
    # revenue total is for the same period as the count.
    m = re.match(r"^(cases?|patients?|units?|admissions?|procedures?|visits?|"
                 r"households?|people|persons?|kWh|MWh|GWh|tonnes?|tons?)"
                 r"(?:\s*(?:/|\bper\b)\s*(?:year|month|quarter|annum|week|day))?$",
                 u, re.I)
    if m:
        return {"kind": "count", "of": re.sub(r"s$", "", m.group(1).lower())}
    return None


def dimensional_errors(fs: Dict[str, Any]) -> List[str]:
    """Per-unit rate x count that cannot reconcile with a stated total."""
    metrics = [m for m in (fs.get("metrics") or []) if isinstance(m, dict)]
    rates, counts, amounts = [], [], []
    # The single count on the sheet, if there is exactly one — used to give a
    # denominator to a rate whose unit string omitted it.
    _count_units = {_parse_unit(m.get("unit"))["of"] for m in metrics
                    if (_parse_unit(m.get("unit")) or {}).get("kind") == "count"}
    _sole_count = next(iter(_count_units)) if len(_count_units) == 1 else None
    for m in metrics:
        parsed = _parse_unit(m.get("unit"))
        mid = _midpoint(m.get("value"))
        if mid is None or mid <= 0:
            continue
        # Rescue a bare-currency metric whose NAME says it is a unit price.
        # Restricted to scale 1.0: "AED million" is a total however it is
        # named, and reading it as a per-case price would invent an error.
        if (parsed and parsed["kind"] == "amount" and parsed["scale"] == 1.0
                and _sole_count
                and _RATE_KEY_RE.search(f"{m.get('key') or ''} {m.get('label') or ''}")):
            parsed = {"kind": "rate", "ccy": parsed["ccy"], "scale": 1.0,
                      "per": _sole_count}
        if not parsed:
            continue
        row = (str(m.get("key") or ""), mid, parsed)
        {"rate": rates, "count": counts, "amount": amounts}[parsed["kind"]].append(row)
    if not (rates and counts and amounts):
        return []

    # Only the LARGEST rate per (currency, denominator) is tested. A sheet
    # legitimately carries secondary per-unit layers — an out-of-pocket
    # balance-billing band of AED 2,000-5,000/case sits beside a tariff of
    # AED 8,500/case — and those are not supposed to reconcile with total
    # revenue. Checking them all reported that add-on as a 24x error on the
    # very sheet whose real defect this exists to catch.
    primary: Dict[tuple, tuple] = {}
    for row in rates:
        if _NON_PRICE_KEY_RE.search(row[0]):
            continue                    # a cost / threshold, not the price
        key = (row[2]["ccy"], row[2]["per"])
        if key not in primary or row[1] > primary[key][1]:
            primary[key] = row

    errors: List[str] = []
    for r_key, r_val, r_u in primary.values():
        for c_key, c_val, c_u in counts:
            if c_u["of"] != r_u["per"]:
                continue
            implied = r_val * c_val          # in base currency units
            # Compare against the LARGEST same-currency total on the sheet:
            # if even that cannot be reached from the rate, the two magnitudes
            # are irreconcilable. Using the largest avoids flagging a small
            # sub-total that was never meant to equal rate x count.
            same_ccy = [(k, v * u["scale"]) for k, v, u in amounts
                        if u["ccy"] == r_u["ccy"] and _REVENUE_KEY_RE.search(k)]
            if not same_ccy:
                continue
            a_key, a_val = max(same_ccy, key=lambda kv: kv[1])
            if implied <= 0 or a_val <= 0:
                continue
            ratio = max(implied, a_val) / min(implied, a_val)
            if ratio > _DIMENSION_TOL:
                errors.append(
                    f"metrics.{r_key} ({r_val:,.0f} {r_u['ccy']}/{r_u['per']}) x "
                    f"metrics.{c_key} ({c_val:,.0f}) = {implied:,.0f} "
                    f"{r_u['ccy']}, but metrics.{a_key} states "
                    f"{a_val:,.0f} {r_u['ccy']} — {ratio:.0f}x apart. These "
                    f"describe the same system and cannot both hold. Either "
                    f"the per-{r_u['per']} figure is a BASE rate that must be "
                    f"multiplied by a weight/severity factor before it becomes "
                    f"the amount actually paid (say so, and state the average "
                    f"paid per {r_u['per']}), or the total is wrong. Fix one."
                )
                break                        # one report per rate is enough
    return errors


# ── Margin identity: payment - cost = contribution ────────────────────
#
# The identity every viability report runs on, and the one nothing checked.
# A shipped Abu Dhabi report put, in a single paragraph: payment AED
# 24,000-30,000/case, "fully loaded cost" AED 26,700-33,000/case, and a
# marginal contribution of AED 3,000-4,500/case. 27,000 - 29,850 = -2,850,
# not +3,750. For the contribution to be positive the cost basis has to be
# ~22,500-24,000 — a variable cost the report never states. Two different
# cost concepts, one subtraction, no announcement of the switch.
#
# None of it was on the fact sheet: the revenue side was locked in four
# interlocking metrics, the cost side in none. So each chapter invented its
# own and nothing could compare them.
_PAY_KEY_RE = re.compile(r"payment|tariff|reimbursement|revenue_per|price_per"
                         r"|rate_per|per_case_revenue", re.I)
_COST_KEY_RE = re.compile(r"cost", re.I)
_CONTRIB_KEY_RE = re.compile(r"contribution|net_margin_per|margin_per", re.I)
# Cost concepts that are NOT the one a marginal contribution subtracts.
_FULLY_LOADED_RE = re.compile(r"fully_?loaded|total_cost|full_cost|allocated",
                              re.I)
_MARGIN_IDENTITY_TOL = 0.20      # 20% of the payment — generous, catches sign


def margin_identity_errors(fs: Dict[str, Any]) -> List[str]:
    """payment - cost and the stated contribution must agree, per unit."""
    per_unit: Dict[tuple, Dict[str, List[tuple]]] = {}
    for m in (fs.get("metrics") or []):
        if not isinstance(m, dict):
            continue
        parsed = _parse_unit(m.get("unit"))
        mid = _midpoint(m.get("value"))
        if not parsed or parsed.get("kind") != "rate" or mid is None:
            continue
        key = str(m.get("key") or "")
        text = f"{key} {m.get('label') or ''}"
        if _CONTRIB_KEY_RE.search(text):
            role = "contribution"
        elif _COST_KEY_RE.search(text):
            # A fully-loaded figure is a different concept from the variable
            # cost a marginal contribution nets off — do not put them in the
            # same subtraction.
            role = "fully_loaded" if _FULLY_LOADED_RE.search(text) else "cost"
        elif _PAY_KEY_RE.search(text):
            role = "payment"
        else:
            continue
        slot = per_unit.setdefault((parsed["ccy"], parsed["per"]), {})
        slot.setdefault(role, []).append((key, mid))

    errors: List[str] = []
    for (ccy, per), roles in per_unit.items():
        pays, costs, contribs = (roles.get("payment") or [],
                                 roles.get("cost") or [],
                                 roles.get("contribution") or [])
        if not (pays and contribs):
            continue
        p_key, p_val = pays[0]
        c_key, c_val = contribs[0]
        if not costs:
            errors.append(
                f"metrics.{c_key} 是每{per}的贡献额（{c_val:,.0f} {ccy}），"
                f"metrics.{p_key} 是每{per}的收入（{p_val:,.0f} {ccy}），"
                f"但减法的另一边 —— 每{per}的成本 —— 不在表上。锁定它，"
                f"并在 key 或 label 里点明是可变成本还是完全成本：报告会"
                f"自己编一个，然后各章编的不一样。"
            )
            continue
        cost_key, cost_val = costs[0]
        implied = p_val - cost_val
        if abs(implied - c_val) > max(abs(p_val) * _MARGIN_IDENTITY_TOL, 1.0):
            errors.append(
                f"metrics.{p_key} ({p_val:,.0f}) − metrics.{cost_key} "
                f"({cost_val:,.0f}) = {implied:,.0f} {ccy}/{per}，但 "
                f"metrics.{c_key} 写的是 {c_val:,.0f}。"
                + (" 符号都相反 —— " if (implied < 0) != (c_val < 0) else " ")
                + f"要么成本口径不对（贡献额减的是**可变**成本，不是完全"
                  f"成本），要么其中一个数错了。若两种成本口径都要用，就"
                  f"把两个都锁进来并分别命名。"
            )
    return errors


# ── base + factor x increment = effective ─────────────────────────────
#
# The shape of every headline-rate-plus-modifier scheme: a published base, a
# factor that applies to the increment above it, and the amount actually paid.
# DRG is one instance (base rate + marginal factor x gap); tariff schedules
# with surcharges and tax rates with exemptions are the same algebra.
#
# It matters because the base is the CITED, verifiable number and the effective
# rate is the one every downstream figure divides by. When they drift apart
# nothing else can be right: one shipped sheet locked base 8,500, gap 25,000
# and factor 0.6 — implying 23,500 — beside an average payment of 52,000-65,000
# (2.5x), and the report then set three refusal thresholds (18-25k, 35-45k,
# 45-55k) against a payment band of 52-65k, so two of the three could never be
# reached. The chapter arguing that hospitals were about to refuse cases was
# built on a bridge that did not connect.
#
# Measured over the two shipped sheets that carry all four terms: the sound one
# lands at 1.15x (case mix legitimately lifts the average above the arithmetic
# midpoint), the broken one at 2.49x.
_BASE_RATE_KEY_RE = re.compile(r"base_?(?:rate|tariff|price|payment)", re.I)
_FACTOR_KEY_RE = re.compile(
    r"marginal|multiplier|_factor|coinsur|reimbursement_share", re.I)
_INCREMENT_KEY_RE = re.compile(r"_gap|increment|excess|above_base|uplift", re.I)
# The multiplier in the multiplicative form: base x weight = effective.
_WEIGHT_KEY_RE = re.compile(r"relative_weight|case_weight|drg_weight|_weight$"
                            r"|case_?mix", re.I)
_EFFECTIVE_KEY_RE = re.compile(
    r"average_.*payment|effective_.*(?:rate|payment|tariff)|actual_.*paid"
    r"|payment_per", re.I)
# Case mix lifts a real average above the arithmetic midpoint, so leave room —
# but not 2.5x of room.
# -- Metrics computed from other metrics -------------------------------
#
# Most numeric defects in this report family are one shape: a value that is a
# FUNCTION of other locked values, with nothing performing the function. Each
# one was closed by hand -- direct+indirect=total, multiplier=total/direct,
# payment-cost=contribution, rate bridges, rate x count = amount, signed
# bridges -- and every new subject invented a new one. An Egyptian sheet locked
# a baseline (98), a scenario span (100-150) and a "subsidy cost increase"
# (0.3-25 percent) that is simply (150-98)/98 = 53 percent, and no code did
# that division; the report went out with three different answers.
#
# Detection cannot close this. Measured on 74 sheets: keying off names
# (net/total/balance) fires on 72% and is mostly wrong -- "out_of_pocket
# balance billing" is a medical term, "attendance_total" a headcount. Keying
# off arithmetic (does this value equal a sum of others in the same unit?)
# fires on 78% and is mostly coincidence -- with three significant figures and
# a handful of metrics per unit, "bed_occupancy_rate = cardiac_cost_shortfall +
# stroke_cost_shortfall" lands inside 1% by chance.
#
# So the sheet declares and the code verifies. `derived_from` is an expression
# over other metric keys; this evaluates it and compares. One check, and every
# future identity arrives as data instead of another function here.
_DERIVED_TOL = 0.02          # 2% -- these are stated figures, not estimates
_DERIVED_MAX_NODES = 60


def _describe_gap(got: float, own: float) -> str:
    """How far a formula's result is from the value it claims to produce.

    A percentage hides the commonest mistake. A shipped Egyptian sheet wrote
    `volume_tonnes * 2000 / 150 / 1e9` for a cost it locked at 46.7 EGP
    billion: 2000 EGP per ardeb over 150 kg per ardeb is right, but nothing
    turns kilograms into tonnes, so the formula gives 0.0467 — and "差 100%"
    reads like a wrong figure, not a missing x1000. When the two differ by a
    clean power of ten, say so, and name the usual suspects.
    """
    k = _scale_gap_power(got, own)
    if k:
        return (f"差 {10 ** k:,} 倍 —— 像是单位换算漏了一步"
                f"（kg↔吨、million↔billion、%↔小数）")
    if own == 0 or got == 0:
        return f"差 {abs(got - own):g}"
    return f"差 {abs(got - own) / abs(own):.0%}"


def _scale_gap_power(got: float, own: float) -> int:
    """10^k by which a formula's result and its value differ — 0 if not a
    clean power of ten (within 5%). A clean power almost always means a unit
    step is missing from the FORMULA (kg→tonne, million→billion), so the value
    is the side to trust; any other ratio means the value was written by hand
    and the formula is the model's actual reasoning."""
    if own == 0 or got == 0:
        return 0
    import math
    ratio = abs(own / got)
    k = round(math.log10(ratio))
    if abs(k) >= 1 and abs(ratio / (10 ** k) - 1) <= 0.05:
        return abs(k)
    return 0


def repair_derived_metrics(fs: Dict[str, Any]) -> tuple:
    """Make every declared formula and its value agree, in code, before a
    single LLM retry is spent. Returns (fs, notes).

    A Brazilian sheet locked "PIX cost savings vs cards = 60–80 bps" with the
    formula (credit MDR − PIX cost) × 100; its own inputs give 225. The
    validator rejected it twice, the fallback then locked it as written, and
    "60–80 bps" became the report's title, repeated 27 times, while the body
    said "190–250 bps gross, not the headline 60–80 bps" and blamed the sheet.
    Four of that sheet's five formulas failed; every one was decidable here.

    Rule: inputs are facts, the derived figure is a conclusion — when they
    disagree, recompute the conclusion. The one exception is a clean power-of-
    ten gap, which is a missing unit step in the FORMULA (an Egyptian sheet
    wrote volume × 2000 / 150 / 1e9 for a value of 46.7 and got 0.0467): keep
    the value, flag the formula. Every change is written into the metric's
    `note`, so provenance shows what the model wrote and what replaced it.
    """
    metrics = [m for m in (fs.get("metrics") or []) if isinstance(m, dict)]
    values: Dict[str, float] = {}
    for m in metrics:
        v = _midpoint(m.get("value"))
        if v is not None and m.get("key"):
            values[str(m.get("key"))] = v
    notes: List[str] = []
    for m in metrics:
        expr = str(m.get("derived_from") or "").strip()
        own = _midpoint(m.get("value"))
        if not expr or own is None:
            continue
        key = str(m.get("key") or "?")
        try:
            got = _eval_derived(ast.parse(expr, mode="eval"),
                                {k: v for k, v in values.items() if k != key},
                                [_DERIVED_MAX_NODES])
        except (SyntaxError, ValueError):
            continue                     # validator reports these; nothing to recompute
        if abs(got - own) <= max(abs(own) * _DERIVED_TOL, 1e-9):
            continue
        old = m.get("value")
        # A formula that comes out at ZERO for a value the model stated as
        # clearly non-zero is not a wrong value to recompute — it is inputs
        # that cancel. One sheet locked subsidy_expenditure = 125 and
        # baseline_subsidy_expenditure = 125, so "(expenditure − baseline) /
        # baseline" made the report's headline cost increase 0.0% under a
        # devaluation shock. Leave the value; the validator's mismatch error
        # sends the model back to the inputs, which is where the defect is.
        if abs(got) <= 1e-9 and abs(own) > 1e-9:
            notes.append(f"{key}: formula gives 0 for a stated {own:g} — inputs cancel; "
                         f"not repaired, left for the validator")
            continue
        if _scale_gap_power(got, own):
            m["note"] = (str(m.get("note") or "").rstrip() +
                         f" [formula suspect: derived_from evaluates to {got:g}, "
                         f"a clean power of ten from the stated {own:g} — value kept, "
                         f"formula likely missing a unit step]").strip()
            notes.append(f"{key}: kept {own:g}, formula gives {got:g} (scale gap)")
            continue
        # The recomputed figure is a range only if its INPUTS are ranges:
        # evaluate the formula at every input's low end and again at its high
        # end. Preserving the model's old relative width around the new centre
        # manufactured a range nobody had asserted — an Egyptian sheet wrote
        # [1200, 3500] for 12,000 − 8,500, and the "repair" shipped
        # "EGP 1,787–5,213 per tonne" into the Executive Summary when the
        # inputs were both points and the answer was simply 3,500.
        lo_vals: Dict[str, float] = {}
        hi_vals: Dict[str, float] = {}
        for mm in metrics:
            kk = str(mm.get("key") or "")
            bb = _bounds(mm.get("value"))
            if kk and bb and kk != key:
                lo_vals[kk], hi_vals[kk] = bb
        try:
            g_lo = _eval_derived(ast.parse(expr, mode="eval"), lo_vals, [_DERIVED_MAX_NODES])
            g_hi = _eval_derived(ast.parse(expr, mode="eval"), hi_vals, [_DERIVED_MAX_NODES])
        except (SyntaxError, ValueError):
            g_lo = g_hi = got
        new = _tidy_number(got)
        prop_half = abs(g_hi - g_lo) / 2
        # Never let a repair WIDEN what the model asserted. Propagating wide
        # input ranges (fx 32–60 × wheat 250–350) turned one sheet's "deficit
        # threshold" into 8,000–21,000 EGP/tonne — a threshold spanning 2.6x is
        # not a threshold, and the chapters duly reported it as one. The
        # tighter of the two defensible widths wins: the propagated one, or
        # the model's own relative width recentred on the recomputed value.
        if isinstance(old, (list, tuple)) and len(old) == 2 and own:
            own_half = abs(float(old[1]) - float(old[0])) / 2 / abs(own) * abs(got)
            half = min(prop_half, own_half)
        else:
            # The model stated a POINT. A repair recentres it; it does not
            # hand back the inputs' spread as a new range — one run turned a
            # stated 60 EGP/USD into "[16.7, 43.3]" that way.
            half = 0.0
        if half > abs(got) * _DERIVED_TOL:
            m["value"] = [_tidy_number(got - half), _tidy_number(got + half)]
        else:
            m["value"] = new
        values[key] = new
        m["note"] = (str(m.get("note") or "").rstrip() +
                     f" [recomputed from derived_from: model wrote {old}, "
                     f"formula gives {got:g}]").strip()
        notes.append(f"{key}: {old} -> {m['value']} (formula {got:g})")
    return fs, notes

_ALLOWED_BINOPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)


def _eval_derived(node, values: Dict[str, float], budget: List[int]) -> float:
    """Evaluate one arithmetic node over locked metric values.

    Deliberately tiny: names, numbers, + - * / **, parentheses and unary minus.
    No calls, no attributes, no subscripts, no comprehensions -- the expression
    comes from a language model, so the grammar is the sandbox.
    """
    budget[0] -= 1
    if budget[0] < 0:
        raise ValueError("expression too large")
    if isinstance(node, ast.Expression):
        return _eval_derived(node.body, values, budget)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ValueError(f"not a number: {node.value!r}")
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id not in values:
            raise ValueError(f"unknown metric key '{node.id}'")
        return values[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        v = _eval_derived(node.operand, values, budget)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp) and isinstance(node.op, _ALLOWED_BINOPS):
        a = _eval_derived(node.left, values, budget)
        b = _eval_derived(node.right, values, budget)
        if isinstance(node.op, ast.Add):
            return a + b
        if isinstance(node.op, ast.Sub):
            return a - b
        if isinstance(node.op, ast.Mult):
            return a * b
        if isinstance(node.op, ast.Div):
            if b == 0:
                raise ValueError("division by zero")
            return a / b
        if abs(b) > 8:
            raise ValueError("exponent too large")
        return a ** b
    raise ValueError(f"{type(node).__name__} is not allowed in a formula")


def derived_metric_errors(fs: Dict[str, Any]) -> List[str]:
    """Metrics whose declared formula does not produce their own value."""
    metrics = [m for m in (fs.get("metrics") or []) if isinstance(m, dict)]
    values: Dict[str, float] = {}
    for m in metrics:
        v = _midpoint(m.get("value"))
        if v is not None and m.get("key"):
            values[str(m.get("key"))] = v
    formulas = {str(m.get("key")): str(m.get("derived_from") or "")
                for m in metrics if m.get("key") and m.get("derived_from")}

    errors: List[str] = []
    for m in metrics:
        expr = str(m.get("derived_from") or "").strip()
        if not expr:
            continue
        key = str(m.get("key") or "?")
        own = _midpoint(m.get("value"))
        if own is None:
            errors.append(f"metrics.{key}: derived_from 写了,但自己没有数值")
            continue
        if key in expr.split():
            pass                       # a self-reference is caught below anyway
        try:
            tree = ast.parse(expr, mode="eval")
            got = _eval_derived(tree, {k: v for k, v in values.items() if k != key},
                                [_DERIVED_MAX_NODES])
        except SyntaxError:
            errors.append(f"metrics.{key}: derived_from 不是一个可解析的"
                          f"算式：「{expr[:70]}」")
            continue
        except ValueError as e:
            errors.append(f"metrics.{key}: derived_from 算不了 —— {e}。"
                          f"只能用本表其它 metric 的 key 和 + - * / 。"
                          f"「{expr[:70]}」")
            continue
        # A formula that reduces to one of its own inputs locks nothing. An
        # Egyptian sheet defined threshold = price × fx and then
        # fx_trigger = threshold / price — so the "trigger" was the input fx
        # range (32–60) handed back, and the report announced a deficit
        # trigger "at EGP/USD 32–60", i.e. anywhere at all.
        # Inputs are followed one hop through the sheet's own formulas: the
        # Egyptian trigger was threshold / price where threshold = price × fx,
        # so the identity is with fx, which the trigger's formula never names.
        _direct = _formula_refs(expr)
        _inputs = set(_direct)
        for _r in _direct:
            _inputs |= _formula_refs(formulas.get(_r, ""))
        _inputs.discard(key)
        for ref in sorted(_inputs):
            rv = values.get(ref)
            if not (rv is not None and rv != 0
                    and abs(got - rv) <= abs(rv) * _DERIVED_TOL
                    and len(_direct) > 1):
                continue
            # Equal by value is not the same as equal by construction:
            # allocation × change% / 100 came out equal to change% because the
            # allocation happened to be 100, and this flagged a real formula
            # as a pass-through. So perturb every OTHER input and re-evaluate;
            # a genuine identity does not move, a genuine formula does.
            try:
                perturbed = {k: (v * 1.37 if k != ref else v)
                             for k, v in values.items() if k != key}
                got2 = _eval_derived(ast.parse(expr, mode="eval"), perturbed,
                                     [_DERIVED_MAX_NODES])
            except (SyntaxError, ValueError):
                continue
            if abs(got2 - rv) > abs(rv) * _DERIVED_TOL:
                continue                      # depends on the other inputs — fine
            if True:
                errors.append(
                    f"metrics.{key}: derived_from 「{expr[:60]}」 算出来就等于它的输入 "
                    f"{ref}（{rv:g}）—— 这个式子只是把一个输入原样递回来，什么都没锁。"
                    f"要么它本来就是 {ref}（删掉这条），要么式子写错了。")
                break
        if abs(got - own) > max(abs(own) * _DERIVED_TOL, 1e-9):
            errors.append(
                f"metrics.{key}: derived_from 「{expr[:60]}」 算出 {got:g},"
                f"但这个指标自己写的是 {own:g}。"
                f"{_describe_gap(got, own)}。"
                f"要么改值、要么改式子 —— 章节会同时引用这两个。")
    return errors


# -- The bridge that produces a net headline number ---------------------
#
# Locking the ANSWER is not enough. A shipped Japanese sheet locked
# municipal_fiscal_balance = -50 and left the pieces to the chapters. Five of
# the six chapters rebuilt the bridge themselves and chose the opposite sign
# for one 100bn term:
#
#   Methodology   -300 +400 +100 -250 = -50   (the only one that reached -50)
#   Exec Summary   400 -300 -250 -100 = -250  ... prose still said -50
#   Policy Shock   400 -100 -250 -300 = -250  ... chart totalled -50, so the
#                                                  chart did not even close
#   Core Findings  400 -300 -100 -250 = -250  ... prose still said -50
#   Implications   400 -100 -300  -50 = -50   ... the 250 capacity cost named
#                                                  one sentence earlier was
#                                                  replaced by the answer
#
# The reader saw one chart showing -250 in a section whose prose said -50
# three times. So the components get locked too, with their signs, and the
# chapters quote them instead of re-deriving them.
_BRIDGE_SUM_TOL = 0.005          # 0.5% -- these are stated figures, not models


def _formula_refs(expr: str) -> set:
    """Metric keys a derived_from expression reads."""
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        return set()
    return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}


def derived_cycle_errors(fs: Dict[str, Any]) -> List[str]:
    """Metrics that define each other.

    An Egyptian sheet locked
        subsidy_cost_per_tonne  = total_subsidy_cost / total_volume * 1e3
        total_subsidy_cost      = total_volume * subsidy_cost_per_tonne / 1e3
    Both formulas "hold" — trivially, because each is the other rearranged —
    and together they pin down nothing: any per-tonne figure at all would have
    passed. A derivation has to bottom out in a primary input somewhere. A
    cycle is unambiguous by construction, so this never misfires.
    """
    graph = {}
    for m in (fs.get("metrics") or []):
        if isinstance(m, dict) and m.get("key") and str(m.get("derived_from") or "").strip():
            graph[str(m["key"])] = _formula_refs(str(m["derived_from"]))
    errors: List[str] = []
    seen_cycles: set = set()

    def _walk(start: str, node: str, path: List[str]) -> None:
        for nxt in graph.get(node, ()):
            if nxt == start:
                cyc = tuple(sorted(path))
                if cyc not in seen_cycles:
                    seen_cycles.add(cyc)
                    errors.append(
                        f"derived_from 形成循环：{' → '.join(path + [start])}。"
                        f"互相定义的两个量什么都锁不住 —— 其中一个必须是 primary_input，"
                        f"或者从别的原始输入推出来。")
            elif nxt in graph and nxt not in path:
                _walk(start, nxt, path + [nxt])

    for k in graph:
        _walk(k, k, [k])
    return errors


def bridge_sum_errors(fs: Dict[str, Any]) -> List[str]:
    """Bridges whose signed components do not add up to the metric they name."""
    metrics = {str(m.get("key")): m for m in (fs.get("metrics") or [])
               if isinstance(m, dict)}
    errors: List[str] = []
    for b in (fs.get("bridges") or []):
        if not isinstance(b, dict):
            continue
        tk = str(b.get("total_key") or "")
        comps = b.get("components") or []
        if not tk:
            errors.append("bridges: total_key missing -- a bridge must name the "
                          "metrics key it adds up to")
            continue
        if tk not in metrics:
            errors.append(f"bridges.{tk}: no metric with this key. total_key "
                          f"must be one of: {', '.join(sorted(metrics)[:8])}")
            continue
        target = _midpoint(metrics[tk].get("value"))
        if target is None:
            errors.append(f"bridges.{tk}: metrics.{tk} has no numeric value")
            continue
        if len(comps) < 2:
            errors.append(f"bridges.{tk}: a bridge needs at least two components")
            continue
        acc = 0.0
        for c in comps:
            d = _midpoint(c.get("delta")) if isinstance(c, dict) else None
            if d is None:
                errors.append(f"bridges.{tk}: component "
                              f"'{(c or {}).get('label', '?')}' has no numeric delta")
                acc = None
                break
            acc += d
        if acc is None:
            continue
        # An unsigned bridge is the defect this check exists for: every
        # component positive cannot net out to a negative headline.
        if abs(acc - target) > max(abs(target) * _BRIDGE_SUM_TOL, 0.01):
            parts = " ".join(
                f"{_midpoint(c.get('delta')):+g}" for c in comps)
            errors.append(
                f"bridges.{tk}: components {parts} = {acc:g},"
                f"但 metrics.{tk} 锁的是 {target:g}。"
                f"差 {acc - target:+g}。每一项的符号必须写对"
                f"（钱进为正、钱出为负），并且加起来就是"
                f"那个数 —— 章节会直接拿这些分项画瀑布图。")
    return errors


_BRIDGE_TOL = 1.75


def rate_bridge_errors(fs: Dict[str, Any]) -> List[str]:
    """A published base rate that cannot reach the effective rate beside it."""
    base = factor = increment = effective = weight = None
    for m in (fs.get("metrics") or []):
        if not isinstance(m, dict):
            continue
        key = str(m.get("key") or "")
        val = _midpoint(m.get("value"))
        unit = str(m.get("unit") or "")
        if val is None:
            continue
        parsed = _parse_unit(unit)
        is_rate = bool(parsed and parsed.get("kind") == "rate")
        is_money = bool(parsed and parsed.get("kind") in ("rate", "amount"))
        if base is None and is_rate and _BASE_RATE_KEY_RE.search(key):
            base = (key, val)
        elif factor is None and _FACTOR_KEY_RE.search(key) and 0 < val <= 1:
            factor = (key, val)
        elif increment is None and is_money and _INCREMENT_KEY_RE.search(key):
            increment = (key, val)
        elif weight is None and _WEIGHT_KEY_RE.search(key) and val > 1:
            # A weight scales the base UP; a value <= 1 is a share, which the
            # additive branch already handles as `factor`.
            weight = (key, val)
        elif effective is None and is_rate and _EFFECTIVE_KEY_RE.search(key):
            effective = (key, val)
    # Multiplicative form: base x weight = effective. This is the standard DRG
    # formula (base rate x relative weight) and the one a sound sheet reaches
    # for once it is asked to show its bridge — 8,500 x 6.0 = 51,000, exactly.
    # Checking only the additive form left this shape unexamined.
    if base and weight and effective and not increment:
        implied = base[1] * weight[1]
        if implied > 0 and effective[1] > 0:
            ratio = max(implied, effective[1]) / min(implied, effective[1])
            if ratio > _BRIDGE_TOL:
                return [
                    f"metrics.{base[0]} ({base[1]:,.0f}) × metrics.{weight[0]} "
                    f"({weight[1]:g}) = {implied:,.0f}，但 "
                    f"metrics.{effective[0]} 写的是 {effective[1]:,.0f} —— "
                    f"差 {ratio:.1f} 倍。基准值是可核查的引用数字，实际值是"
                    f"后面每个比率的分母，两者之间必须走得通。"
                ]
        return []
    if not (base and factor and increment and effective):
        return []
    implied = base[1] + factor[1] * increment[1]
    if implied <= 0 or effective[1] <= 0:
        return []
    ratio = max(implied, effective[1]) / min(implied, effective[1])
    if ratio <= _BRIDGE_TOL:
        return []
    return [
        f"metrics.{base[0]} ({base[1]:,.0f}) + metrics.{factor[0]} "
        f"({factor[1]:g}) × metrics.{increment[0]} ({increment[1]:,.0f}) = "
        f"{implied:,.0f}，但 metrics.{effective[0]} 写的是 "
        f"{effective[1]:,.0f} —— 差 {ratio:.1f} 倍。基准值是可核查的引用数字，"
        f"实际值是后面每个比率的分母，两者之间必须走得通。要么修正实际值，"
        f"要么补上让它成立的那个量（病例权重、严重度系数、附加项），并把该量"
        f"也锁进表里。"
    ]


# ── A metric whose name contradicts its own note ─────────────────
#
# The model knows the right answer and writes it in `note`; the mistake is in
# the key beside it. Shipped in a Japanese childcare sheet:
#
#   key   direct_revenue_childcare_subsidy
#   note  "Annual fiscal COST of expanded allowance and nursery capacity"
#
# The chapters read the key, not the note, and duly wrote "direct revenue from
# the subsidy expansion" — a spending programme booked as income.
#
# Scope note: an earlier draft of this check also compared a metric's SIGN
# against its note ("value is -0.2 but the note says raises"). Measured on the
# corpus it was 1 true positive in 8 — notes describe a causal chain, and the
# cause carries its own direction ("reduction in elderly poverty due to HIGHER
# pensions"), which no regex can attach to the right clause. It is not here.
# Only the money-direction test below survived, because it reads two fields
# that must agree and nothing else.
# Deliberately narrow. Measured on the corpus, the obvious vocabulary is
# unusable in an economic report:
#   "spending"   one party's spending IS another's revenue — that is what a
#                multiplier is. "visitor spending on accommodation" sits under
#                tourism_revenue and is entirely correct.
#   bare "cost"  matches the adjective in "high-cost inpatient procedure",
#                which says nothing about which way the money moves.
#   "reimbursement", "payment", "cost recovery"
#                a transfer, revenue to whoever is receiving it.
# What is left are phrases that can only describe money leaving the subject.
_OUTFLOW_WORD_RE = re.compile(
    r"(?:fiscal cost|cost increase|annual cost of|total cost of|cost borne|"
    r"expenditure|outlay|subsidy bill|disburse\w*)", re.I)
_INFLOW_WORD_RE = re.compile(
    r"\b(?:revenue|receipts?|income|earnings|proceeds|takings)\b", re.I)


def name_note_conflicts(fs: Dict[str, Any]) -> List[str]:
    """Metrics whose key calls money income while their note calls it spending."""
    errors: List[str] = []
    for m in (fs.get("metrics") or []):
        if not isinstance(m, dict):
            continue
        key = str(m.get("key") or "")
        note = str(m.get("note") or "")
        if not note.strip():
            continue
        # Keys are snake_case and "_" is a word character, so \b never fires
        # inside direct_revenue_childcare_subsidy. Give the words edges first.
        key_words = key.replace("_", " ")
        key_in = bool(_INFLOW_WORD_RE.search(key_words))
        key_out = bool(_OUTFLOW_WORD_RE.search(key_words))
        note_in = bool(_INFLOW_WORD_RE.search(note))
        note_out = bool(_OUTFLOW_WORD_RE.search(note))
        # Only fire when the note is unambiguous — it names one direction and
        # not the other. A note that mentions both is describing a net figure
        # or a mechanism, and the key is not necessarily wrong.
        if key_in and not key_out and note_out and not note_in:
            errors.append(
                f"metrics.{key} 的名字说这是收入,但它自己的 note 说这是支出:"
                f"「{note[:90]}」。钱流出就叫 cost / expenditure / outlay,"
                f"叫 revenue 会让章节写出\"补贴带来的直接收入\"这种句子。")
        elif key_out and not key_in and note_in and not note_out:
            errors.append(
                f"metrics.{key} 的名字说这是成本,但它自己的 note 说这是收入:"
                f"「{note[:90]}」。改名字,不要改 note。")
    return errors


# ── One sheet, one currency ───────────────────────────────────────────
#
# `currency_unit` is the sheet's money. A metric priced in a different currency
# with nothing saying so is the same defect that started this whole exercise —
# a figure lifted from a foreign source and never converted — only hidden on
# the sheet rather than in a report table. A shipped Brazilian sheet declared
# `currency_unit: BRL million` and locked
# `average_chargeback_value: 94 USD`, straight out of a US study.
# Widened after an Egyptian sheet was flagged for a wheat price whose note read
# "Retained in USD as globally priced commodity; conversion to EGP uses
# egp_usd_exchange_rate" — exactly the disclosure the rule asks for, and this
# pattern matched neither "conversion" nor "exchange_rate".
_FOREIGN_OK_RE = re.compile(
    r"conver[st]|exchange[ _-]?rate|per USD|\bfx\b|proxy|globally[ -]priced|"
    r"world price|quoted in", re.I)


def sheet_currency_conflicts(fs: Dict[str, Any]) -> List[str]:
    """Metrics priced in a currency the sheet did not declare."""
    declared = _CCY_HEAD_RE.match(str(fs.get("currency_unit") or "").strip())
    if not declared:
        return []
    home = declared.group(1).upper()
    errors: List[str] = []
    for m in (fs.get("metrics") or []):
        if not isinstance(m, dict):
            continue
        unit = str(m.get("unit") or "").strip()
        hit = _CCY_HEAD_RE.match(unit)
        if not hit or hit.group(1).upper() == home:
            continue
        key = str(m.get("key") or "")
        note = str(m.get("note") or "")
        # An FX rate is *supposed* to name two currencies, and a figure whose
        # note explains the conversion is doing the right thing.
        if re.search(r"per\s+[A-Z]{3}\b", unit, re.I) or "rate" in key.lower():
            continue
        if _FOREIGN_OK_RE.search(note):
            continue
        errors.append(
            f"metrics.{key} 用的是 {hit.group(1).upper()},但本表的货币是 {home}"
            f"（currency_unit）。在 note 里写明换算依据（例如「48.5 {home}/"
            f"{hit.group(1).upper()}, 2025 年均价」）;确实不该换算的（全球定价的"
            f"大宗商品等）也要写明为什么保留原币种。一张表两种货币而不说明,"
            f"后面每一个乘到它头上的数都会差一个汇率。")
    return errors


def degenerate_range_errors(fs: Dict[str, Any]) -> List[str]:
    """Ranges whose two ends are the same number.

    `[3350, 3350]` is a point wearing range syntax, and it does not stay on the
    sheet: a Chilean report printed "CLP 3,350 billion/year (range: CLP
    3,350–3,350 billion)" in its Executive Summary. Nine such values sat on
    five of 74 shipped sheets. Never intended, so never a false positive.
    """
    errors: List[str] = []
    for m in (fs.get("metrics") or []):
        if not isinstance(m, dict):
            continue
        v = m.get("value")
        if isinstance(v, (list, tuple)) and len(v) == 2 and v[0] == v[1]:
            errors.append(
                f"metrics.{m.get('key')}: value 写成了区间 [{v[0]}, {v[0]}]，"
                f"两端相同。这是一个点值，直接写 {v[0]} —— 区间语法会原样漏进"
                f"正文（已发生：「range: CLP 3,350–3,350 billion」）。")
    return errors


def undeclared_modeled_money_errors(fs: Dict[str, Any]) -> List[str]:
    """MODELED money figures that say neither how they were computed nor that
    they were not.

    The Chilean sheet that motivated this locked "Annual fiscal revenue from
    lithium = CLP 3,350 bn" as MODELED with no formula. The sheet's own
    inputs give 260,000 t × USD 13,000 × 950 = CLP 3,211 bn — the producers'
    GROSS SALES — while the royalty the state actually receives is 30–40% of
    that, ~CLP 1,000–1,300 bn. A `derived_from` would have exposed the
    three-fold definitional slip on the spot; the model simply did not write
    one (1 formula on 16 metrics). Rule 14 asks; this makes it a condition.

    A modelled money figure is either computed from other locked values — then
    it carries `derived_from` — or it is a genuine input the model chose — then
    it says so with `primary_input: true`. Refusing to pick is the defect.
    """
    errors: List[str] = []
    for m in (fs.get("metrics") or []):
        if not isinstance(m, dict):
            continue
        if str(m.get("source") or "").strip().upper() != "MODELED":
            continue
        if not _CCY_HEAD_RE.match(str(m.get("unit") or "").strip()):
            continue
        if str(m.get("derived_from") or "").strip():
            continue
        if m.get("primary_input") is True:
            continue
        errors.append(
            f"metrics.{m.get('key')}: 这是一个 MODELED 的货币金额，但既没有 "
            f"derived_from 也没有 primary_input。二选一：它是从表内其它值算出来的"
            f"（写算式），还是你直接给定的输入（写 \"primary_input\": true）。"
            f"不选就是缺陷 —— 一张智利表把矿企毛销售额锁成了'财政收入'，差 3 倍，"
            f"带上算式当场就会暴露。")
    return errors


def _range_errors(entry: Dict[str, Any], where: str) -> List[str]:
    """Sanity checks that apply to any [low, high] value, on any topic kind.

    Nothing checked a locked range's own bounds before this: `_midpoint` averages
    the pair and never looks at their order, so `[550, 400]` passed validation and
    went into every section prompt as the authority chapters must quote. Reversed
    bounds then surface as prose that reads backwards ("between 550 and 400").

    Lives outside the scenarios branch on purpose — these are the only code-side
    numeric checks a non-economic sheet gets, and it used to get none.
    """
    out: List[str] = []
    v = entry.get("value")
    # Read the RAW pair. _bounds() normalises with min/max, so it can never
    # report a reversed range — checking through it would be a no-op.
    if not (isinstance(v, (list, tuple)) and len(v) == 2):
        return out
    try:
        lo, hi = float(v[0]), float(v[1])
    except (TypeError, ValueError):
        return out
    if lo > hi:
        out.append(f"{where} ('{entry.get('key')}') has value [{lo:g}, {hi:g}] — "
                   f"low bound exceeds high bound; write it as [low, high]")
    return out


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
            else:
                errors.extend(_range_errors(m, f"metrics[{i}]"))

    for i, b in enumerate(fs.get("baseline_facts") or []):
        if not isinstance(b, dict) or not b.get("key") or _midpoint(b.get("value")) is None:
            errors.append(f"baseline_facts[{i}] needs 'key' and a numeric 'value'")
        else:
            errors.extend(_range_errors(b, f"baseline_facts[{i}]"))

    # Cross-unit arithmetic. Runs for EVERY topic kind, before the scenario
    # branch returns — the units state a relationship whether or not the sheet
    # has bull/base/bear.
    errors.extend(dimensional_errors(fs))
    errors.extend(margin_identity_errors(fs))
    errors.extend(rate_bridge_errors(fs))
    errors.extend(derived_metric_errors(fs))
    errors.extend(derived_cycle_errors(fs))
    errors.extend(bridge_sum_errors(fs))
    errors.extend(name_note_conflicts(fs))
    errors.extend(sheet_currency_conflicts(fs))
    errors.extend(degenerate_range_errors(fs))
    errors.extend(undeclared_modeled_money_errors(fs))

    topic_kind = fs.get("topic_kind") or "economic"
    # Which way the headline quantity moves. An "outflow" sheet describes money
    # LEAVING (a subsidy bill, an expenditure programme), and two of the fields
    # below stop making sense: a transfer has no gdp_contribution and no
    # output multiplier. Filling them anyway is what made a shipped Egyptian
    # bread-subsidy report state its highest "GDP contribution" in the Bear
    # case — the fiscal blow-out reading as the best outcome.
    is_outflow = str(fs.get("flow") or "inflow").strip().lower() == "outflow"
    scen = fs.get("scenarios")
    if not isinstance(scen, dict):
        # Non-economic topics may legitimately have no scenario economics;
        # the metric locking + injection still applies.
        #
        # This early return used to skip EVERY code-side arithmetic check, so a
        # healthcare / policy / opinion topic (topic_kind "other", no scenarios)
        # had the weakest numeric locking in the product — strictly less than an
        # economic topic — which is exactly the class the DRG hospital run fell
        # into. The scenario-specific checks genuinely do not apply here, but
        # the metric-level ones above do, and they now run for every topic
        # before we return.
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
        if is_outflow and mult is not None:
            errors.append(
                f"scenarios.{name}: flow 是 outflow,不要填 multiplier —— "
                f"支出的\"乘数\"和这个字段表达的产出乘数不是一回事。")
        if mult is not None and direct > 0 and _rel_err(mult, total / direct) > 0.10:
            errors.append(
                f"scenarios.{name}: multiplier says {mult:g} but total/direct "
                f"= {total / direct:.2f} — must match within 10%"
            )
        if is_outflow and gdp is not None:
            errors.append(
                f"scenarios.{name}: flow 是 outflow（钱是流出的）,却填了 "
                f"gdp_contribution。支出本身不是 GDP 贡献 —— 而且 bear 花得"
                f"最多,这样填等于告诉读者\"多花钱是最好的结果\"。删掉这个字段。")
        elif topic_kind == "economic" and not is_outflow and gdp is None:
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

    # Monotonic is not enough: it must run the RIGHT WAY for the declared flow.
    # A Japanese childcare sheet declared flow "outflow" and then built the
    # scenarios out of gross tax contribution, so Bull carried the largest
    # number. The label and the data described opposite quantities, and the
    # chapter beneath them wrote "Only the Bull path clears the JPY 500bn cost
    # line" over a chart whose Base bar (550-700) also cleared it.
    #
    # Only when the sheet DECLARES a flow. Absent the field we assume inflow so
    # the gdp/multiplier rules keep their old behaviour, but that assumption is
    # ours, not the sheet's, and a hard error may not rest on it: plenty of
    # pre-`flow` sheets are cost-shaped (a credit-supply reduction, a tariff
    # bill) and correctly run bear-largest while saying nothing about flow.
    _declared_flow = (str(fs.get("flow") or "").strip().lower()
                      in ("inflow", "outflow"))
    if (_declared_flow and len(totals) == 3 and _monotonic(totals)
            and totals["bull"] != totals["bear"]):
        bear_is_larger = totals["bear"] > totals["bull"]
        if is_outflow and not bear_is_larger:
            errors.append(
                f"flow 声明的是 outflow（钱流出）,但 scenarios 是 bull 最大"
                f"（bull={totals['bull']:g} > bear={totals['bear']:g}）。花钱的"
                f"场景里 bear 才该最大。二选一:要么这些 total 量的其实是流入"
                f"（收入/贡献/税收）,把 flow 改成 inflow;要么它们真是支出,"
                f"把三档的方向倒过来。标签和数据必须描述同一个量。")
        elif not is_outflow and bear_is_larger:
            errors.append(
                f"flow 是 inflow（钱流入）,但 scenarios 是 bear 最大"
                f"（bear={totals['bear']:g} > bull={totals['bull']:g}）。收入类的"
                f"量,最坏的情况应该最小。如果这张表量的其实是成本/负担,"
                f"把 flow 改成 outflow。")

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
        # `jurisdiction` rides into every section prompt so the chapter writer
        # can see, per row, whether a figure is this country's or a stand-in.
        # A row marked PROXY must be introduced as one in the prose and must
        # never be printed in an "Observed value" column as though it were the
        # run's own jurisdiction.
        lines.append("| key | fact | value | unit | jurisdiction | note |")
        lines.append("|---|---|---|---|---|---|")
        for b in baseline:
            _j = str(b.get("jurisdiction") or "").strip() or "unstated"
            if b.get("is_proxy"):
                _j = f"{_j} — PROXY, not this country's own"
            lines.append(
                f"| {b.get('key', '')} | {b.get('label', '')} | {_fmt_value(b.get('value'))} "
                f"| {b.get('unit', '')} | {_j} | {b.get('note', '')} |"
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
Google search in the question's main language.

JURISDICTION: when the user message names the country this report is about,
every query MUST target that country by name. Searching the bare topic is
how a report about one country ends up calibrated against another's data —
"DRG base rate" returns US Medicare no matter who is asking, so ask for
"UAE DRG base rate" / "Abu Dhabi DoH DRG tariff" instead. Spend at most one
of your queries on the topic without a country, and only when a global or
cross-country benchmark is genuinely what a chapter will cite."""


def collect_web_context(requirement: str, llm=None,
                        countries: Optional[List[str]] = None) -> Optional[str]:
    """Grounding web searches for the fact-sheet pass. With an llm, one cheap
    call plans up to 3 baseline-fact queries (so baseline_facts can be
    web-verified); always includes a search on the question itself.

    `countries` is the run's jurisdiction, straight off the world model. It is
    prepended to the raw question search and handed to the query planner, so
    the baseline facts come from the right country. Without it the searches
    return whatever dominates the literature — which is how an Abu Dhabi
    hospital run got its five calibration anchors from CMS, AHA and the US
    Federal Register.

    Best-effort: any failure degrades to fewer/no results."""
    try:
        from .web_search import is_configured, search, format_results_for_llm
        if not is_configured():
            return None
        geo = " / ".join(str(c).strip() for c in (countries or []) if str(c).strip())
        base_q = (requirement or "")[:300]
        # Country first: search engines weight leading terms, and the whole
        # point is to outrank the literature's default jurisdiction.
        queries = [f"{geo} {base_q}"[:300] if geo else base_q]
        if llm is not None:
            try:
                _user = (requirement or "")[:1500]
                if geo:
                    _user = (f"Country this report is about: {geo}\n"
                             f"Every query must name it.\n\n{_user}")
                plan = llm.chat_json(
                    messages=[
                        {"role": "system", "content": _QUERY_PLAN_SYSTEM},
                        {"role": "user", "content": _user},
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



# Units in which a third decimal is noise, not information.
_BIG_MONEY_UNIT_RE = re.compile(r"(?:billion|million|\bbn\b|\bmn\b|trillion)", re.I)


def _tidy_number(x):
    """A locked figure at the precision a reader would write it: one decimal
    from 10 upward, three significant figures below. Absolute one-decimal
    rounding turned a recomputed 0.056 BRL million into 0.1 (a 78% change)
    and a repaired range into [0.0, 0.2], which then failed the very formula
    check that had produced it."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return x
    if isinstance(x, int):
        return x
    if x == 0:
        return 0.0
    if abs(x) >= 10:
        return round(x, 1)
    return float(f"{x:.3g}")


def _round_locked_money(fs):
    """Round modelled money figures in billion/million units to one decimal.

    `derived_from` made the model honest about its arithmetic, and honest
    arithmetic gives (2,308.5 + 1,026) x 3% = 100.035. The sheet locked it
    that way and the chapters copied it: "CLP 1,433.835 bn", "CLP 100.035
    billion" — six significant figures on a modelled estimate, five times in
    one Chilean report. No shipped sheet had a three-decimal billion before
    the formulas arrived. The formula check runs at 2%, so rounding to one
    decimal never breaks a derivation that held.
    """
    if not isinstance(fs, dict):
        return fs
    for m in (fs.get("metrics") or []):
        if not isinstance(m, dict):
            continue
        if str(m.get("source") or "").strip().upper() not in ("MODELED", "ASSUMED"):
            continue
        if not _BIG_MONEY_UNIT_RE.search(str(m.get("unit") or "")):
            continue
        v = m.get("value")
        if isinstance(v, float):
            m["value"] = _tidy_number(v)
        elif isinstance(v, list) and len(v) == 2:
            m["value"] = [_tidy_number(x) for x in v]
    return fs


def _is_structurally_usable(fs: Optional[Dict[str, Any]]) -> bool:
    """Whether a sheet can be rendered and quoted, whatever the validator says.

    The bar is deliberately low: everything downstream — render_fact_sheet_md,
    the per-section digests, the autofix baseline — needs a dict with some
    metrics in it and nothing more. Arithmetic the validator rejects still
    gives every chapter one set of numbers to quote, which is the point.
    """
    if not isinstance(fs, dict):
        return False
    metrics = fs.get("metrics")
    if not isinstance(metrics, list) or not metrics:
        return False
    if not any(isinstance(m, dict) and m.get("key") for m in metrics):
        return False
    try:
        render_fact_sheet_md(fs)
    except Exception:  # noqa: BLE001
        return False
    return True


def build_fact_sheet(
    llm,
    requirement: str,
    *,
    time_horizon: str = "4w",
    scenario_mode: str = Config.DEFAULT_SCENARIO_MODE,
    user_doc: Optional[str] = None,
    web_context: Optional[str] = None,
    key_variables: Optional[List[str]] = None,
    countries: Optional[List[str]] = None,
    baseline_summary: Optional[str] = None,
    unit_estimates: Optional[List[Dict[str, Any]]] = None,
    # Three, not two: with repair_derived_metrics settling the decidable
    # errors in code after each attempt, the third try is rarely reached —
    # and when it is, one more model pass is cheap next to locking a sheet
    # the fallback still had to flag.
    max_attempts: int = 3,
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

    # Jurisdiction. The question text frequently names no country while the
    # world model does ("Abu Dhabi Department of Health" among the institutions
    # but "Under a DRG-based hospital reimbursement system…" as the question),
    # so this is the ONLY place the sheet learns where it is.
    _geo = [str(c).strip() for c in (countries or []) if str(c).strip()][:5]
    if _geo:
        geo_block = (
            f"\nCOUNTRY THIS REPORT IS ABOUT: {' / '.join(_geo)}\n"
            f"Every metric, currency and institution belongs to it. A real-world "
            f"figure from anywhere else is a PROXY: set jurisdiction to where it "
            f"actually comes from and is_proxy to true (see rule 10). Do not "
            f"silently substitute another country's regulator, tariff schedule "
            f"or statistical agency for this one's.\n"
        )
    else:
        geo_block = (
            "\nCOUNTRY THIS REPORT IS ABOUT: not identified.\n"
            "Because no country is known you MUST NOT anchor to any single "
            "country's institutions or published rates as if they were this "
            "topic's own. Prefer global/cross-country benchmarks, and mark "
            "every baseline_fact with the jurisdiction it really comes from.\n"
        )

    messages = [
        {"role": "system", "content": _FACT_SHEET_SYSTEM},
        {"role": "user", "content": _FACT_SHEET_USER.format(
            requirement=(requirement or "").strip(),
            time_horizon=time_horizon,
            scenario_mode=scenario_mode,
            geo_block=geo_block,
            user_doc_block=user_doc_block,
            web_block=web_block,
        ) + kpi_block},
    ]
    # The best structurally-usable candidate seen, and why it was rejected.
    # Returning None costs the whole locking mechanism, which is a bigger
    # defect than anything the validator objects to — see the tail of this
    # function.
    last_fs: Optional[Dict[str, Any]] = None
    last_errors: List[str] = ["no attempt completed"]
    try:
        for attempt in range(1, max_attempts + 1):
            fs = llm.chat_json(messages=messages, temperature=0.2)
            if not isinstance(fs, dict):
                errors = ["response was not a JSON object"]
            else:
                errors = validate_fact_sheet(fs)
                if errors:
                    # Code first, model second. Anything a declared formula
                    # can settle is settled here, so the LLM retry — and the
                    # fallback after it — only ever see what code could not.
                    fs, _fixes = repair_derived_metrics(fs)
                    if _fixes:
                        logger.warning(f"fact sheet attempt {attempt}: repaired "
                                       f"{len(_fixes)} derived metric(s) in code "
                                       f"— {_fixes}")
                        errors = validate_fact_sheet(fs)
                if _is_structurally_usable(fs):
                    last_fs, last_errors = fs, errors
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
                    return _round_locked_money(fs)
                errors = soft
            logger.warning(f"fact sheet attempt {attempt} failed validation: {errors}")
            messages.append({"role": "assistant", "content": json.dumps(fs, ensure_ascii=False)})
            messages.append({"role": "user", "content": _RETRY_TEMPLATE.format(
                errors="\n".join(f"- {e}" for e in errors))})
    except Exception as e:
        logger.warning(f"fact sheet generation failed: {e}")
        last_errors = [f"{type(e).__name__}: {e}"]

    # Every attempt was rejected. Lock the last usable candidate anyway.
    #
    # Returning None here used to be the end of it, and it cost more than it
    # saved: 26 of 158 shipped reports (16%) went out with no fact sheet, which
    # means no locked numbers, no cross-section digests, no autofix baseline —
    # every chapter free to invent its own figures, exactly the condition this
    # whole mechanism exists to prevent. A sheet the validator dislikes still
    # gives all six chapters ONE set of numbers to quote.
    #
    # This is the same trade the soft checks above already make on their final
    # attempt; it was simply never extended to the hard ones.
    if _is_structurally_usable(last_fs):
        logger.error(
            f"fact sheet LOCKED WITH UNRESOLVED ERRORS after {max_attempts} "
            f"attempts — a flawed sheet still beats none, because without one "
            f"every section invents its own numbers. Unresolved: {last_errors}")
        return _round_locked_money(last_fs)
    logger.error(f"fact sheet unusable after {max_attempts} attempts, report "
                 f"will have NO numeric locking — last errors: {last_errors}")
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
An empty issues list is a valid answer.

QUOTE FIDELITY — this decides whether your finding can be acted on. `quote`
must be copied byte-for-byte out of the report, INCLUDING any markdown
emphasis markers around it. If the report reads `**SGD 756-1,232 million**`,
the quote is `**SGD 756-1,232 million**`, not `SGD 756-1,232 million`. Do not
tidy, re-wrap, shorten with "...", or splice two places together: a quote that
stitches passages from two chapters cannot be located and the finding is
discarded. If one span cannot show the defect, pick the single worst span and
explain the rest in `problem`."""


_EXHIBIT_SPEC_RE = re.compile(
    r"\[\[exhibit\]\]\s*(\{.*?\})\s*\[\[/exhibit\]\]", re.DOTALL | re.IGNORECASE)

# Two series carrying the SAME label in the SAME unit describe the same
# quantity. When their ranges cannot both be true, one figure is wrong — and
# unlike everything else in this module that is decidable without a model,
# because exhibits are structured JSON rather than prose.
#
# Two failure shapes are worth separating, because they read differently to
# whoever fixes them:
#   * scale — [12, 18] against [0.12, 0.18] for "share of eligible households".
#     A 100x error; one chart renders as percent, the other as a fraction.
#     Found in a shipped report, and the LLM audit did not flag it.
#   * sign / disjoint — a range wholly below zero against one wholly above,
#     e.g. cardiology contribution margin quoted as [-18000, -5000] in one
#     exhibit and [-5000, 18000] in another (bounds mirrored).
_SCALE_FACTORS = (100.0, 1000.0, 1e6)
_SCALE_TOL = 0.02


def _exhibit_specs(markdown: str) -> List[Dict[str, Any]]:
    """Every parseable exhibit spec, in document order.

    Returns each as {"unit", "title", "series": [(label, lo, hi)]}. A block
    that will not parse is skipped — that is the figure gate's problem, not
    this one's.
    """
    specs: List[Dict[str, Any]] = []
    for raw in _EXHIBIT_SPEC_RE.findall(markdown or ""):
        try:
            spec = json.loads(raw)
        except (ValueError, TypeError):
            continue
        if not isinstance(spec, dict):
            continue
        series = []
        for s in (spec.get("series") or []):
            if not isinstance(s, dict):
                continue
            label = str(s.get("label") or "").strip().lower()
            lo, hi = s.get("lo"), s.get("hi")
            if not label:
                continue
            if lo is None and hi is None:
                # A waterfall step carries `delta`, and its closing bar carries
                # `value`. Reading only lo/hi made every waterfall invisible
                # here: a Japanese report shipped three of them whose closing
                # bar was labelled "Net municipal balance" and valued -50, -50
                # and -250, and nothing said a word. Treat a step as a point
                # range so the same-label rule below sees it.
                pt = s.get("value") if s.get("isTotal") else s.get("delta")
                if isinstance(pt, (int, float)) and not isinstance(pt, bool):
                    series.append((label, float(pt), float(pt)))
                continue
            if not isinstance(lo, (int, float)) or isinstance(lo, bool):
                continue
            if not isinstance(hi, (int, float)) or isinstance(hi, bool):
                continue
            series.append((label, float(lo), float(hi)))
        if series:
            specs.append({
                "unit": str(spec.get("unit") or "").strip().lower(),
                "title": str(spec.get("title") or ""),
                "series": series,
            })
    return specs


def _series_ranges(markdown: str):
    """[(label, unit, lo, hi, chart_title)] over every parseable exhibit."""
    return [(lab, sp["unit"], lo, hi, sp["title"])
            for sp in _exhibit_specs(markdown)
            for lab, lo, hi in sp["series"]]


# How much longer one label may be than the other and still name the same row.
# "cardiology" vs "cardiology headroom" is 9 characters.
_LABEL_SUFFIX_SLACK = 24


# Two ranges that share only a sliver are contradictory in practice, not
# compatible. The shipped case: cardiology quoted as [-18000, -5000] against
# [-5000, 18000] — mirrored bounds that TOUCH at -5000, so a plain
# "do they overlap at all" test called them compatible and said nothing.
_OVERLAP_FRAC_TOL = 0.05


def _ranges_conflict(lo1: float, hi1: float, lo2: float, hi2: float) -> bool:
    """Whether two ranges are too disjoint to describe the same quantity."""
    overlap = min(hi1, hi2) - max(lo1, lo2)
    if overlap < 0:
        return True
    narrowest = min(hi1 - lo1, hi2 - lo2)
    if narrowest <= 0:
        # At least one is a point value: it must land inside the other.
        return overlap < 0
    return (overlap / narrowest) < _OVERLAP_FRAC_TOL


def _sign_convention_only(a: tuple, b: tuple) -> bool:
    """Whether two ranges differ only by which way the chart draws a cost.

    A waterfall draws a cost as a negative step; a bar chart beside it draws
    the same cost as a positive bar. Measured on the corpus, that is what most
    waterfall-vs-bar disagreements are — labor cost -6720 against labor cost
    +6720 — and it is a presentation convention, not a defect. Only flag when
    the MAGNITUDES actually disagree.
    """
    (lo1, hi1), (lo2, hi2) = a, b
    if (lo1 >= 0) == (lo2 >= 0) and (hi1 >= 0) == (hi2 >= 0):
        return False          # same side of zero — a genuine disagreement
    return not _ranges_conflict(lo1, hi1, -hi2, -lo2)


def _same_row(l1: str, l2: str) -> bool:
    """Whether two series labels name the same row of the same table."""
    a, b = l1.strip(), l2.strip()
    if a == b:
        return True
    return ((a.startswith(b) or b.startswith(a))
            and abs(len(a) - len(b)) <= _LABEL_SUFFIX_SLACK)


def _is_scale_error(a: tuple, b: tuple) -> Optional[float]:
    """The power-of-ten factor between two ranges, when that is what differs."""
    for f in _SCALE_FACTORS:
        for lo1, hi1, lo2, hi2 in ((a[0], a[1], b[0], b[1]), (b[0], b[1], a[0], a[1])):
            if lo2 == 0 and hi2 == 0:
                continue
            if (abs(lo1 - lo2 * f) <= abs(lo2 * f) * _SCALE_TOL
                    and abs(hi1 - hi2 * f) <= abs(hi2 * f) * _SCALE_TOL):
                return f
    return None


def exhibit_contradictions(full_markdown: str) -> List[Dict[str, Any]]:
    """Same-label, same-unit exhibit series that cannot both be true.

    Emitted in the audit's own issue shape so they flow through the existing
    autofix + persistence path untouched. Typed `cross_section_conflict`
    because that is what they are, and that type is now autofixable.
    """
    rows = _series_ranges(full_markdown)
    grouped: Dict[tuple, List[tuple]] = {}
    for label, unit, lo, hi, title in rows:
        grouped.setdefault((label, unit), []).append((lo, hi, title))

    issues: List[Dict[str, Any]] = []
    # Shared across BOTH rules below, so a contradiction the two would each
    # find is reported once.
    reported_pairs: set = set()
    for (label, unit), vals in grouped.items():
        for i in range(len(vals)):
            for j in range(i + 1, len(vals)):
                (lo1, hi1, t1), (lo2, hi2, t2) = vals[i], vals[j]
                if (lo1, hi1) == (lo2, hi2):
                    continue
                key = tuple(sorted([(lo1, hi1), (lo2, hi2)]))
                if key in reported_pairs:
                    continue
                if _sign_convention_only((lo1, hi1), (lo2, hi2)):
                    continue              # waterfall draws costs negative
                factor = _is_scale_error((lo1, hi1), (lo2, hi2))
                if factor is None and not _ranges_conflict(lo1, hi1, lo2, hi2):
                    continue              # ranges are compatible — not a defect
                reported_pairs.add(key)
                if factor is not None:
                    problem = (f"'{label}' is [{lo1:g}, {hi1:g}] in one exhibit and "
                               f"[{lo2:g}, {hi2:g}] in another — a {factor:g}x scale "
                               f"difference for the same unit ({unit or 'unstated'}); "
                               f"one of them is percent-vs-fraction")
                    suggestion = ("state both exhibits in the same scale as the unit "
                                  "says, and check which chart renders correctly")
                else:
                    problem = (f"'{label}' is [{lo1:g}, {hi1:g}] in one exhibit and "
                               f"[{lo2:g}, {hi2:g}] in another ({unit or 'unstated'}) "
                               f"— the ranges barely overlap, so they cannot both "
                               f"describe the same quantity")
                    suggestion = ("reconcile the two exhibits to one range, or "
                                  "rename one series so it is clear they measure "
                                  "different things")
                issues.append({
                    "severity": "high",
                    "type": "cross_section_conflict",
                    # No verbatim span exists for a defect that lives ACROSS two
                    # JSON blocks, so this deliberately carries no anchor: the
                    # autofix pass will skip it with `skipped_no_anchor` and it
                    # is reported for a human instead. Better a reported defect
                    # than a rewrite aimed at the wrong exhibit.
                    "quote": "",
                    "problem": problem,
                    "suggestion": suggestion,
                    "source": "deterministic:exhibit_contradiction",
                    "exhibits": [t1[:80], t2[:80]],
                })

    # ── Second rule: paired exhibits whose labels differ by a qualifier ──
    #
    # The rule above needs identical labels, and a report routinely re-plots
    # the same table under a qualified name: "Cardiology" in one exhibit,
    # "Cardiology headroom" in another. Matching labels loosely on its own
    # would be a guess (headroom really can be a different quantity), so the
    # proof comes from the OTHER rows instead: when two exhibits share a unit
    # and at least two of their aligned rows are byte-identical, they are the
    # same table, and a row that disagrees is an error rather than a different
    # measure.
    #
    # This is the shipped Abu Dhabi case: two "AED per case" exhibits whose
    # Orthopedics [8000, 22000], Oncology [-42000, -30000] and Neurosurgery
    # [-55000, -40000] rows match exactly, while Cardiology is [-18000, -5000]
    # in one and [-5000, 18000] in the other — the bounds were mirrored.
    specs = _exhibit_specs(full_markdown)
    for i in range(len(specs)):
        for j in range(i + 1, len(specs)):
            a, b = specs[i], specs[j]
            if not a["unit"] or a["unit"] != b["unit"]:
                continue
            identical, disagreeing = 0, []
            for la, lo1, hi1 in a["series"]:
                for lb, lo2, hi2 in b["series"]:
                    if not _same_row(la, lb):
                        continue
                    if (lo1, hi1) == (lo2, hi2):
                        identical += 1
                    elif _ranges_conflict(lo1, hi1, lo2, hi2):
                        disagreeing.append((la, lb, lo1, hi1, lo2, hi2))
                    break
            if identical < 2 or not disagreeing:
                continue
            for la, lb, lo1, hi1, lo2, hi2 in disagreeing:
                key = tuple(sorted([(lo1, hi1), (lo2, hi2)]))
                if key in reported_pairs:
                    continue
                reported_pairs.add(key)
                issues.append({
                    "severity": "high",
                    "type": "cross_section_conflict",
                    "quote": "",
                    "problem": (
                        f"'{la}' is [{lo1:g}, {hi1:g}] and '{lb}' is "
                        f"[{lo2:g}, {hi2:g}] ({a['unit']}) — these two exhibits "
                        f"agree exactly on {identical} other rows, so they plot "
                        f"the same table; these two ranges barely overlap and "
                        f"cannot both be right"
                    ),
                    "suggestion": ("decide which range is correct and make both "
                                   "exhibits agree; check for mirrored bounds "
                                   "(a sign flip on one end)"),
                    "source": "deterministic:paired_exhibit_row",
                    "exhibits": [a["title"][:80], b["title"][:80]],
                })
    return issues


def provenance_summary(fs: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Where every locked number came from, in a shape a reader can check.

    The sheet has carried a `source` tag per metric (WEB / MODELED / ASSUMED)
    since it was built, but that tag only ever reached the section PROMPT.
    Measured across 58 shipped sheets and 813 metrics: 79.5% MODELED, 15.4%
    WEB, 5.2% ASSUMED — and the words "MODELED" and "ASSUMED" appear ZERO
    times in the reports themselves. A reader had no way to tell an estimate
    from an observation.

    That is the honesty gap, not the estimate itself: a forward-looking
    simulation is mostly estimates, and PIIE and CBO reports say so plainly.
    What is not defensible is presenting both kinds identically.

    Returns None when there is no sheet, so callers stay optional.
    """
    if not isinstance(fs, dict):
        return None
    metrics = [m for m in (fs.get("metrics") or []) if isinstance(m, dict)]
    if not metrics:
        return None

    def _clean(v: Any, limit: int) -> str:
        return re.sub(r"\s+", " ", str(v or "")).strip()[:limit]

    counts = {"WEB": 0, "MODELED": 0, "ASSUMED": 0, "UNSTATED": 0}
    items: List[Dict[str, Any]] = []
    for m in metrics:
        src = str(m.get("source") or "").strip().upper()
        if src not in counts:
            src = "UNSTATED"
        counts[src] += 1
        items.append({
            "label": _clean(m.get("label") or m.get("key"), 90),
            "value": _fmt_value(m.get("value")),
            "unit": _clean(m.get("unit"), 30),
            "source": src,
            "note": _clean(m.get("note"), 220),
            # The formula a computed figure was locked with, so a reviewer
            # working from the API payload alone can see WHICH figures were
            # derived and check them — the raw fact_sheet.json never leaves
            # the server. Empty for observed / assumed figures.
            "derived_from": _clean(m.get("derived_from"), 160),
        })

    facts = [b for b in (fs.get("baseline_facts") or []) if isinstance(b, dict)]
    return {
        "metrics_total": len(metrics),
        "counts": counts,
        # The headline a reader needs: how much of this report is estimate.
        "external_share": round(counts["WEB"] / len(metrics), 3),
        "items": items,
        "baseline_facts": [{
            "label": _clean(b.get("label") or b.get("key"), 90),
            "value": _fmt_value(b.get("value")),
            "unit": _clean(b.get("unit"), 30),
            "jurisdiction": _clean(b.get("jurisdiction"), 60) or "unstated",
            "is_proxy": bool(b.get("is_proxy")),
            "note": _clean(b.get("note"), 220),
        } for b in facts],
        "currency_unit": _clean(fs.get("currency_unit"), 40),
    }


def _dedupe_issues(issues: List[Any]) -> List[Any]:
    """Collapse an audit's repeated findings, keeping the first of each.

    The audit model loops: measured across all 69 shipped audits, 2,873
    recorded issues carry only 601 distinct (quote, problem) pairs — **79%
    are duplicates**, and 40 of 69 audits are more than 30% duplicate. One
    run recorded 64 issues that were 5 distinct problems restated.

    Three things this fixes at once:
      * the counts stop being inflated (a real median of 9 defects per
        report, not 44);
      * the autofix pass stops spending an LLM call per duplicate — on that
        64-issue run it would have made 63 pointless calls;
      * whatever we show a reader is a defect count rather than a repetition
        count.
    """
    out, seen = [], set()
    for it in issues:
        if not isinstance(it, dict):
            continue
        key = (re.sub(r"\s+", " ", str(it.get("quote") or "")).strip()[:200],
               re.sub(r"\s+", " ", str(it.get("problem") or "")).strip()[:200])
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out


def _mark_anchorable(issues: List[Any], full_markdown: str) -> None:
    """Stamp each issue with whether its quote can actually be located.

    An audit finding whose quote is a PARAPHRASE cannot be acted on by
    anything — no matcher recovers a sentence that was never written. Seen in
    production: an audit quoted "the FY2026 IPPS final rule ... USD 40,397"
    where the report contains no "40,397" at all; the model had synthesised a
    sentence out of facts from several places.

    Recording it makes the difference visible in the artifact, so
    `skipped_no_anchor` stops conflating "we could not match the text" with
    "this text was never in the report".
    """
    for it in issues:
        if not isinstance(it, dict):
            continue
        q = str(it.get("quote") or "")
        if not q.strip():
            it["anchored"] = None          # deterministic findings carry no quote
            continue
        pat = _anchor_pattern(q)
        it["anchored"] = bool(pat and len(pat.findall(full_markdown)) == 1)


def exhibit_sign_conflicts(full_markdown: str,
                           fs: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Chart series drawn on the wrong side of zero from their locked metric.

    A Japanese sheet locked net_fiscal_return_per_municipality as [0, 50] with
    the note "positive when participation gains exceed costs", and three charts
    then drew a "Rural low-wage" bar at -30 to -5. The prose in two other
    sections still said "zero to 50 million", so the reader met the same
    quantity with and without a minus sign.

    Joined on the unit string, and ONLY when that unit names exactly one locked
    metric. Even so, matching on magnitude is hopeless — measured on the corpus
    it ran at 19%, because a component ("adults 18-29") and a sub-gap ("housing
    gap") share both the unit and the magnitude band of the aggregate they sit
    under. What they do not do is flip sign. Restricted to sign contradictions
    the same corpus gives 3 findings in 73 sheets, all three real.
    """
    if not isinstance(fs, dict):
        return []
    by_unit: Dict[str, List[tuple]] = {}
    for m in (fs.get("metrics") or []):
        if not isinstance(m, dict):
            continue
        b = _bounds(m.get("value"))
        if b is None:
            continue
        by_unit.setdefault(_norm_unit(m.get("unit")), []).append(
            (str(m.get("key") or ""), b))
    uniq = {u: v[0] for u, v in by_unit.items() if len(v) == 1 and u}

    issues: List[Dict[str, Any]] = []
    seen: set = set()
    for sp in _exhibit_specs(full_markdown):
        tgt = uniq.get(_norm_unit(sp.get("unit")))
        if not tgt:
            continue
        key, (lo, hi) = tgt
        for label, slo, shi in sp["series"]:
            if not ((lo >= 0 and shi < 0) or (hi <= 0 and slo > 0)):
                continue
            dedup = (key, label, slo, shi)
            if dedup in seen:
                continue
            seen.add(dedup)
            issues.append({
                "severity": "high",
                "type": "fact_sheet_conflict",
                "quote": "",
                "problem": (
                    f"chart series '{label}' is [{slo:g}, {shi:g}] but the "
                    f"locked metric {key} is [{lo:g}, {hi:g}] in the same unit "
                    f"({sp.get('unit') or 'unstated'}) — opposite sides of "
                    f"zero, so the chart and the sheet cannot both be right"),
                "suggestion": (
                    f"either widen {key} on the fact sheet so it admits the "
                    f"negative case, or redraw the series inside the locked "
                    f"range — the sign is the reader's whole takeaway"),
            })
    return issues


# ── Claim-level audit (extract, then verify) ─────────────────────────
#
# The single-pass audit asks the model to "find every defect" in a 6,000-word
# report and quote it. Measured over 2,690 shipped high-severity findings: 48%
# could not be anchored to the report, and of those 69% were paraphrases — the
# auditor rewrote the sentence it was pointing at. A finding that cannot be
# located cannot be fixed.
#
# VeriScore's ordering removes that failure by construction: extract claims
# sentence by sentence, carrying the verbatim sentence, THEN verify each claim
# against the sheet. Measured on three reports (566 claims): anchoring 100%,
# 18 true findings out of 21 flagged (86%), including defects the single pass
# had missed on the same reports (an out-of-range ¥80,000 quoted five times; a
# "150–190 bn is below 171.6 bn" comparison; a 30 × 50 = 1,500 stated as
# 2,500). Two-thirds of claims came back NOT_IN_SHEET — the sheet does not
# carry them, so nobody can check them — which is reported as coverage.
_CLAIM_STRIP_RE = re.compile(
    r"\[\[exhibit\]\].*?\[\[/exhibit\]\]|\[\[chart:[^\]]*\]\]", re.S)
_CLAIM_BATCH = 15          # was 25: one rambling `reason` per batch is enough to truncate 25
_CLAIM_SECTION_CHARS = 14000
_CLAIM_CROSS_MAX = 250

_CLAIM_CROSS_SYSTEM = """\
You check a consulting report's claims against EACH OTHER. Every claim below
was already checked against the fact sheet and not convicted; this pass finds
places where the chapters disagree among themselves.

Two kinds of finding:

1. "conflict" — two or more claims describe the SAME quantity for the SAME
   subject and give values that cannot all be true: different numbers,
   ranges that do not overlap, different dates for the same event, the same
   agent's threshold quoted at different levels. Group ALL the claims that
   state that quantity (including the ones that agree) so every occurrence
   can be fixed.
   - The SAME unit is not the same quantity; a range that CONTAINS the other
     value is not a conflict; different scenarios (Bull/Base/Bear) or
     different agents are different subjects.
   - Set "preferred" ONLY when one value is defensible from the fact sheet or
     from arithmetic the claims themselves state (e.g. 41,760 / 79,716 =
     52%, so 52% is preferred over 56%). If nothing settles it — two launch
     dates with no sheet entry — leave "preferred" empty.

2. "shares" — shares of one whole stated together that do not sum to ~100%
   (tolerance 2 points). One claim is enough. "preferred" is the corrected
   set when the components are stated, e.g. "52% / 35% / 13%".

Return JSON: {"conflicts": [{"kind": "conflict" | "shares",
"indices": [<claim indices>], "quantity": "<what is being stated>",
"values": ["<value as stated>", ...],
"subjects": ["<who or what each value belongs to: 'report' for the report's
own figure, else the scenario (Bull/Base/Bear), agency, agent or year it is
attributed to>", ...],
"preferred": "<value or ''>", "reason": "<one line>"}]}
`values` and `subjects` are parallel lists. Values attributed to different
subjects are NOT a conflict — the Finance Ministry's assumption against the
Central Bank's, or Bull against Bear — and will be discarded, so group by
subject, not by topic.
An empty list is a valid answer."""

_CLAIM_EXTRACT_SYSTEM = """\
You extract verifiable claims from one chapter of a consulting report,
sentence by sentence.

Return JSON: {"claims": [{"sentence": "<the EXACT sentence from the text,
copied verbatim, character for character — do not shorten, paraphrase or
fix it>", "claim": "<one self-contained factual statement the sentence makes,
with every number, unit and named quantity spelled out so it can be checked
on its own>"}]}

Rules:
- Only claims that carry a number, a range, a percentage, a comparison
  (above / below / exceeds / larger than / two-thirds), a probability, or a
  date.
- One sentence may yield several claims; a sentence with none yields nothing.
- Skip quoted speech from simulated agents (lines starting with ">").
- Table rows are sentences too: a row is one "sentence" (copied verbatim,
  pipes included). A row that shows a derivation beside a value — e.g.
  "| Working-capital benefit | 10,356 | 1.2M × 3.0% × (30/365) × 10.5% |" —
  yields the claim "10,356 equals 1.2M × 3.0% × (30/365) × 10.5%", so the
  arithmetic can be checked. A shipped table stated a formula that evaluates
  to 311 beside a value of 10,356 and nobody caught it.
- Shares of one whole stated together ("A is 56%, B 35%, C 14% of the gross
  benefit") yield one extra claim: "the shares 56%, 35% and 14% of the gross
  benefit sum to 100%".
- "sentence" MUST be a verbatim substring of the chapter. This matters more
  than completeness."""

_CLAIM_VERIFY_SYSTEM = """\
You check claims from a consulting report against the report's own locked
FACT SHEET — the single source of truth every chapter had to quote.

For each claim return one verdict:
- "SUPPORTED": the sheet states this value or relationship, or the claim
  follows from sheet values by arithmetic you can show.
- "CONTRADICTED": the sheet gives a DIFFERENT value for the SAME quantity; or
  the claim's own arithmetic over sheet values is wrong; or the claim asserts
  a comparison (below / above / two-thirds / five times) that the numbers do
  not satisfy.
- "NOT_IN_SHEET": the quantity is not on the sheet and cannot be derived
  from it.

Discipline:
- A rounding difference under 2% is SUPPORTED.
- The same amount in another currency is the same amount: EGP 98 billion
  against a sheet value of USD 2.05 billion at the sheet's exchange rate
  (~48) is SUPPORTED, not a conflict. Convert before you compare.
- A figure the report attributes to an external source ("USDA reports",
  "the OECD estimates", "FAO data show") is the source's number, not the
  report's. It is CONTRADICTED only when the sheet carries a WEB value for
  the same quantity that disagrees; against a MODELED sheet value it is
  NOT_IN_SHEET. Rewriting a cited statistic to match a model estimate would
  make the report misquote its source.
- The SAME unit is not the same quantity. An employment rate is not a labour
  force participation rate; net pay is not net benefit; a scenario's gross
  total is not its net balance. When the claim names a different quantity
  from the sheet's, the verdict is NOT_IN_SHEET, never CONTRADICTED.
- A range described as "below" X when the range straddles X is CONTRADICTED.
- A probability in words ("two-thirds") that does not match the sheet's
  probability is CONTRADICTED.
- For CONTRADICTED, `type` is "arithmetic_error" when the claim's own numbers
  do not compute, else "fact_sheet_conflict".

Return JSON: {"results": [{"i": <index>, "verdict": "...", "type": "...",
"sheet_value": "<what the sheet says, or ''>", "reason": "<one line>"}]}

`reason` is ONE sentence, at most 200 characters, stating the verdict's basis.
Do not deliberate inside it — no "but wait", no weighing of alternatives, no
restating the claim. One production batch wrote a 6,000-character reason,
overran the output limit, and every verdict in the batch was lost."""


_ADMITS_AGREEMENT_RE = re.compile(
    r"\b(?:is |are |values? )?consistent\b|not a conflict|no conflict|"
    r"different quantit(?:y|ies)|\bagree\b|\bagrees\b|equivalent", re.I)

_DIFFERENT_SUBJECTS_RE = re.compile(
    r"different (?:agents?|agenc(?:y|ies)|institutions?|ministr(?:y|ies)|units?|"
    r"organi[sz]ations?|actors?|stakeholders?)|"
    r"(?:across|among|between) (?:the )?(?:agents?|agenc(?:y|ies)|institutions?|"
    r"ministries|units)|"
    r"\bassumptions?\b", re.I)

_STATED_RANGE_RE = re.compile(
    r"(-?\d[\d,]*(?:\.\d+)?)\s*(?:[–\-]|to)\s*(-?\d[\d,]*(?:\.\d+)?)|(-?\d[\d,]*(?:\.\d+)?)")


def _stated_bounds(value: str) -> Optional[tuple]:
    """(lo, hi) of a value as the audit model stated it: '12,000',
    '8,000–21,000', '50 to 55', '0–25%'. None when no number is present."""
    m = _STATED_RANGE_RE.search(str(value or ""))
    if not m:
        return None
    try:
        if m.group(1) is not None:
            a, b = float(m.group(1).replace(",", "")), float(m.group(2).replace(",", ""))
            return (min(a, b), max(a, b))
        x = float(m.group(3).replace(",", ""))
        return (x, x)
    except ValueError:
        return None


def _values_disagree(values: List[str]) -> bool:
    """Whether a group of stated values holds a genuine disagreement.

    Two values disagree when their ranges do not overlap (a point inside a
    range, or '250' beside '250–350', is agreement). Values with no number
    fall back to plain string distinctness.
    """
    # "10–12 EGP bn" beside "−8.67 to +4.33 per million tonnes" is a total
    # beside a rate: the same topic in two units, not a disagreement. When
    # some values carry a per-unit qualifier and others do not, they are not
    # comparable and the group is dropped.
    # Likewise "27,600 per year" beside "2,300 per month": both are rates,
    # over different denominators. Compare the denominators, not just their
    # presence.
    denoms = []
    for v in values:
        m = re.search(r"(?:\bper\b|/)\s*(?:million\s+|thousand\s+)?"
                      r"(tonne|tonnes|t|mt|year|yr|annum|month|loaf|kg|capita|"
                      r"transaction|case|retailer|household|day|week)\b", str(v), re.I)
        denoms.append(m.group(1).lower().rstrip("s") if m else "")
    if len(set(denoms)) > 1:
        return False
    bounds = [b for b in (_stated_bounds(v) for v in values) if b]
    if len(bounds) >= 2:
        for i in range(len(bounds)):
            for j in range(i + 1, len(bounds)):
                if _ranges_conflict(*bounds[i], *bounds[j]):
                    return True
        return False
    return len({_norm_unit(v) for v in values}) >= 2


def _claim_sections(full_markdown: str) -> List[tuple]:
    """(title, prose) per chapter — exhibits, chart placeholders and quoted
    agent speech removed, since none of those is the chapter's own claim."""
    out: List[tuple] = []
    for part in re.split(r"(?m)^## ", full_markdown or "")[1:]:
        title, _, body = part.partition("\n")
        body = _CLAIM_STRIP_RE.sub("", body)
        body = "\n".join(l for l in body.split("\n") if not l.lstrip().startswith(">"))
        if body.strip():
            out.append((title.strip(), body.strip()))
    return out


def claim_audit(llm, full_markdown: str, fact_sheet_md: str,
                workers: int = 3) -> Optional[Dict[str, Any]]:
    """Extract every numeric claim with its source sentence, verify each
    against the sheet. Returns {"issues": [...], "coverage": {...}} in the
    audit's issue shape, or None when extraction produced nothing usable."""
    sections = _claim_sections(full_markdown)
    if not sections:
        return None

    def _extract(sec):
        title, body = sec
        try:
            obj = llm.chat_json(
                messages=[{"role": "system", "content": _CLAIM_EXTRACT_SYSTEM},
                          {"role": "user", "content":
                           f"CHAPTER TITLE: {title}\n\nCHAPTER:\n{body[:_CLAIM_SECTION_CHARS]}"}],
                temperature=0.0, max_tokens=8192)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"claim audit: extraction failed for '{title[:40]}': {e}")
            return []
        return [(title, c) for c in (obj.get("claims") or []) if isinstance(obj, dict)
                if isinstance(c, dict) and str(c.get("sentence") or "").strip()
                and str(c.get("claim") or "").strip()]

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        claims = [c for lst in ex.map(_extract, sections) for c in lst]
    if not claims:
        return None

    def _verify(batch, _depth=0):
        start, items = batch
        listing = "\n".join(f"[{start + j}] {c['claim']}" for j, (_, c) in enumerate(items))
        try:
            obj = llm.chat_json(
                messages=[{"role": "system", "content": _CLAIM_VERIFY_SYSTEM},
                          {"role": "user", "content":
                           f"FACT SHEET:\n{fact_sheet_md}\n\nCLAIMS:\n{listing}"}],
                temperature=0.0, max_tokens=8192)
        except Exception as e:  # noqa: BLE001
            # A batch that dies (truncated JSON, transport) costs every verdict
            # in it — 25 claims went UNVERIFIED in one run. Halve and retry
            # once; the failure is almost always output length.
            if len(items) > 4 and _depth < 1:
                logger.warning(f"claim audit: verification batch at {start} failed "
                               f"({str(e)[:80]}) — retrying as two halves")
                mid_ = len(items) // 2
                return (_verify((start, items[:mid_]), _depth + 1)
                        + _verify((start + mid_, items[mid_:]), _depth + 1))
            logger.warning(f"claim audit: verification batch at {start} failed: {e}")
            return []
        return [r for r in (obj.get("results") or []) if isinstance(obj, dict)
                if isinstance(r, dict) and "i" in r]

    batches = [(i, claims[i:i + _CLAIM_BATCH]) for i in range(0, len(claims), _CLAIM_BATCH)]
    verdicts: Dict[int, Dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        for res in ex.map(_verify, batches):
            for r in res:
                try:
                    verdicts[int(r["i"])] = r
                except (TypeError, ValueError):
                    continue

    counts = {"SUPPORTED": 0, "CONTRADICTED": 0, "NOT_IN_SHEET": 0, "UNVERIFIED": 0}
    issues: List[Dict[str, Any]] = []
    for i, (title, c) in enumerate(claims):
        v = verdicts.get(i)
        verdict = str((v or {}).get("verdict") or "UNVERIFIED").upper()
        counts[verdict if verdict in counts else "UNVERIFIED"] += 1
        if verdict != "CONTRADICTED":
            continue
        itype = str(v.get("type") or "fact_sheet_conflict")
        if itype not in ("arithmetic_error", "fact_sheet_conflict"):
            itype = "fact_sheet_conflict"
        sheet_value = str(v.get("sheet_value") or "").strip()
        issues.append({
            "severity": "high",
            "type": itype,
            "quote": str(c["sentence"]).strip()[:400],
            "problem": f"{c['claim']} — {v.get('reason') or 'contradicts the fact sheet'}",
            "suggestion": (f"Restate using the fact sheet: {sheet_value}" if sheet_value
                           else "Restate the figure so it matches the fact sheet"),
            "section": title[:80],
            "source": "claims:verify",
        })
    # Cross-section self-consistency over everything the sheet did not already
    # convict. Verifying against the sheet alone has a blind spot the older
    # single pass did not: two chapters can each sit inside a locked RANGE and
    # still contradict each other. A Brazilian report gave one retailer CFO's
    # steering threshold as 150–200, 210–230, 80–120 and 50–180 bps in four
    # places (sheet: 50–180), dated the same launch June 2025 and June 2026,
    # and put a chargeback share at 56% three times and 52% once. Only the
    # 210–230 fell outside the sheet, so only that one was flagged.
    cross_n = 0
    others = [(i, t, c) for i, (t, c) in enumerate(claims)
              if str((verdicts.get(i) or {}).get("verdict") or "").upper() != "CONTRADICTED"]
    if len(others) >= 2:
        listing = "\n".join(f"[{i}] ({t[:30]}) {c['claim']}" for i, t, c in others[:_CLAIM_CROSS_MAX])
        try:
            obj = llm.chat_json(
                messages=[{"role": "system", "content": _CLAIM_CROSS_SYSTEM},
                          {"role": "user", "content": f"FACT SHEET:\n{fact_sheet_md}\n\nCLAIMS:\n{listing}"}],
                temperature=0.0, max_tokens=8192)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"claim audit: cross-section pass failed: {e}")
            obj = {}
        by_index = {i: (t, c) for i, t, c in others}
        cross_issues: List[Dict[str, Any]] = []
        for conf in ((obj.get("conflicts") or []) if isinstance(obj, dict) else []):
            if not isinstance(conf, dict):
                continue
            idxs = [int(x) for x in (conf.get("indices") or []) if str(x).lstrip("-").isdigit()]
            idxs = [i for i in idxs if i in by_index]
            kind = conf.get("kind")
            values = [str(v).strip() for v in (conf.get("values") or []) if str(v).strip()][:8]
            quantity = str(conf.get("quantity") or "the same quantity")[:120]
            preferred = str(conf.get("preferred") or "").strip()
            if kind != "shares":
                # A conflict needs two stated values whose ranges do not
                # overlap. Reproduced on the run that produced 267 findings:
                # the model returned 17 groups over 185 indices — a 36-mention
                # "exchange-rate assumption" group, 10 groups whose values were
                # all identical ("30.9" four times), and "250" listed against
                # "250–350". Only 7 groups held a real disagreement, and even
                # those must not become one finding per mention.
                if len(idxs) < 2:
                    continue
                # The model sometimes returns a group and then concludes, in
                # its own reason, that it is fine: "consistent with 106–115",
                # "these are different quantities, not a conflict". Believe it.
                if _ADMITS_AGREEMENT_RE.search(str(conf.get("reason") or "")):
                    continue
                # The model groups by TOPIC: one reproduced group held the
                # Finance Ministry's 60 EGP/USD beside the Central Bank's 32,
                # another Bull's 250 beside Bear's 350. Those are different
                # subjects, not disagreements. The prompt now returns a
                # subject per value; a conflict must be between values that
                # share one. Without subjects, fall back to the model's own
                # wording ("for different agents", "assumption").
                subjects = [str(s or "").strip().lower()
                            for s in (conf.get("subjects") or [])]
                if subjects and len(subjects) == len(values):
                    by_subj: Dict[str, List[str]] = {}
                    for v, s in zip(values, subjects):
                        s = "report" if s in ("", "report", "baseline", "headline",
                                              "model", "the report", "overall") else s
                        by_subj.setdefault(s, []).append(v)
                    conflicting = [vs for vs in by_subj.values()
                                   if len(vs) >= 2 and _values_disagree(vs)]
                    if not conflicting:
                        continue
                    values = [v for vs in conflicting for v in vs]
                elif not _values_disagree(values) or _DIFFERENT_SUBJECTS_RE.search(
                        f"{conf.get('reason') or ''} {quantity}"):
                    continue
                # One finding per DISSENTING value, quoting up to three of the
                # sentences that state it — enough for autofix to land on the
                # occurrences, not enough to drown everything else.
                pn = _norm_unit(preferred) if preferred else ""
                chosen: List[int] = []
                for v in values:
                    vn = _norm_unit(v)
                    if pn and vn == pn:
                        continue
                    hits = [i for i in idxs if i not in chosen
                            and (vn in _norm_unit(by_index[i][1]["claim"])
                                 or vn in _norm_unit(by_index[i][1]["sentence"]))]
                    chosen.extend(hits[:2])
                # Four per group: a report whose theme is institutional
                # divergence legitimately carries a dozen "X's threshold"
                # groups, and 12 × 6 tripped the cap on a run where every
                # group was real.
                idxs = chosen[:4] or idxs[:2]
            elif not idxs:
                continue
            for i in idxs:
                t, c = by_index[i]
                cross_issues.append({
                    # Only a conflict with a defensible resolution is worth an
                    # automatic rewrite; the rest are reported, not fixed.
                    "severity": "high" if preferred else "medium",
                    "type": "arithmetic_error" if conf.get("kind") == "shares"
                            else "cross_section_conflict",
                    "quote": str(c["sentence"]).strip()[:400],
                    "problem": (f"{quantity}: stated as {' / '.join(values)} in different "
                                f"places — {conf.get('reason') or 'they cannot all be true'}"),
                    "suggestion": (f"State it consistently as {preferred}" if preferred
                                   else "Reconcile to one value across chapters; the fact "
                                        "sheet does not settle which"),
                    "section": t[:80],
                    "source": "claims:cross",
                })
        # A pass that convicts most of the report is not finding conflicts,
        # it is grouping. The single-pass audit's median was ~10 findings per
        # report; anything past this cap is treated as an unreliable pass and
        # dropped whole rather than flooding autofix with 200 medium issues.
        # With output bounded per group (≤6 sentences, ≤2 per dissenting
        # value), a legitimate report can carry 7–8 real conflict groups, i.e.
        # 40–50 findings; the cap only has to catch a pass that convicts the
        # whole report. Reproduced: 7 real groups on 268 claims = 56 findings.
        _cap = max(50, int(0.30 * len(claims)))
        if len(cross_issues) > _cap:
            _digest = sorted({(i["problem"].split(":")[0][:40]) for i in cross_issues})
            logger.warning(f"claim audit: cross-section pass returned "
                           f"{len(cross_issues)} findings on {len(claims)} claims "
                           f"(cap {_cap}) — discarded as unreliable; groups: {_digest[:12]}")
            cross_issues = []
        issues.extend(cross_issues)
        cross_n = len(cross_issues)
    total = len(claims)
    coverage = {
        "claims": total,
        "cross_conflicts": cross_n,
        "supported": counts["SUPPORTED"],
        "contradicted": counts["CONTRADICTED"],
        "not_in_sheet": counts["NOT_IN_SHEET"],
        "unverified": counts["UNVERIFIED"],
        # Share of the report's numeric claims the sheet can vouch for at all.
        "sheet_coverage": round((counts["SUPPORTED"] + counts["CONTRADICTED"]) / total, 3),
    }
    logger.info(f"claim audit: {total} claims over {len(sections)} chapters — "
                f"{counts['SUPPORTED']} supported, {counts['CONTRADICTED']} contradicted, "
                f"{counts['NOT_IN_SHEET']} not on the sheet "
                f"(coverage {coverage['sheet_coverage']:.0%})")
    return {"issues": issues, "coverage": coverage}


def audit_report_consistency(
    llm,
    full_markdown: str,
    fact_sheet_md: Optional[str],
    fact_sheet: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """One-pass numeric audit of the assembled report. Returns
    {"issues": [...]} or None on failure. Never raises.

    Findings come from two sources, merged: a deterministic pass over the
    exhibits (structured JSON, so it cannot be wrong and does not depend on
    the audit model noticing) and the LLM audit. The deterministic ones lead
    the list and survive an LLM audit that fails outright.
    """
    try:
        deterministic = (exhibit_contradictions(full_markdown)
                         + exhibit_sign_conflicts(full_markdown, fact_sheet))
        if deterministic:
            logger.info(f"consistency audit: {len(deterministic)} deterministic "
                        f"exhibit contradiction(s) before the LLM pass")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"exhibit contradiction scan skipped: {e}")
        deterministic = []
    fact_block = (
        f"FACT SHEET (locked source of truth):\n{fact_sheet_md}\n\n"
        if fact_sheet_md else
        "No fact sheet was available for this run — audit only for "
        "cross-section conflicts and arithmetic errors.\n\n"
    )
    # Claim-level audit first (extract with verbatim sentences, then verify).
    # Falls through to the single pass when it is switched off, when there is
    # no sheet to verify against, or when it produces nothing usable.
    # Gate: REPORT_CLAIM_AUDIT (default on); REPORT_CLAIM_AUDIT_WORKERS (3).
    if fact_sheet_md and env_on("REPORT_CLAIM_AUDIT"):
        try:
            _workers = int((os.environ.get("REPORT_CLAIM_AUDIT_WORKERS") or "3").strip() or 3)
        except ValueError:
            _workers = 3
        try:
            claimed = claim_audit(llm, full_markdown, fact_sheet_md, workers=_workers)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"claim audit failed, falling back to single pass: {e}")
            claimed = None
        if isinstance(claimed, dict) and isinstance(claimed.get("issues"), list):
            kept = [i for i in claimed["issues"] if not _is_non_finding(i)]
            result: Dict[str, Any] = {
                "issues": deterministic + _dedupe_issues(kept),
                "coverage": claimed.get("coverage"),
                "llm_audit": "claims",
            }
            _mark_anchorable(result["issues"], full_markdown)
            _unanchored = sum(1 for i in result["issues"] if i.get("anchored") is False)
            if _unanchored:
                logger.warning(f"claim audit: {_unanchored}/{len(result['issues'])} "
                               f"finding(s) did not anchor — sentence not found verbatim")
            return result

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
                _raw_n = len(result["issues"])
                # Drop the self-declared non-findings BEFORE anything counts or
                # tries to fix them — the audit routinely files "this matches
                # the fact sheet, no conflict" as a high-severity issue.
                _kept = [i for i in result["issues"] if not _is_non_finding(i)]
                _dropped = _raw_n - len(_kept)
                _llm_issues = _dedupe_issues(_kept)
                if _raw_n != len(_llm_issues):
                    logger.info(
                        f"consistency audit: {_raw_n} raw finding(s) -> "
                        f"{len(_llm_issues)} real ({_dropped} said 'no change "
                        f"needed', {len(_kept) - len(_llm_issues)} duplicates)")
                result["issues"] = deterministic + _llm_issues
                _mark_anchorable(result["issues"], full_markdown)
                _unanchored = sum(1 for i in result["issues"]
                                  if i.get("anchored") is False)
                if _unanchored:
                    logger.warning(
                        f"consistency audit: {_unanchored}/{len(result['issues'])} "
                        f"finding(s) quote text that is not in the report — those "
                        f"cannot be auto-fixed")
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
    # Both LLM attempts failed. The deterministic findings are still real and
    # cost nothing, so ship them rather than reporting a clean audit.
    if deterministic:
        logger.warning(f"consistency audit: LLM pass failed; returning "
                       f"{len(deterministic)} deterministic finding(s) only")
        return {"issues": deterministic, "llm_audit": "failed"}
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
# Issue types the autofix pass may rewrite.
#
# `cross_section_conflict` was excluded and is now included. Measured over 68
# shipped audits: 2,809 issues, of which 721 were cross-section conflicts — the
# second-largest class, and the one a reader trips over most easily ("10–30 bp"
# in the Executive Summary against "10–20 bp" everywhere else). Excluding it
# meant 721 issues could never be fixed no matter how good the anchor was.
#
# Safe to include because of the anchor rule below: we only rewrite a quote that
# occurs EXACTLY ONCE, and the audit's `suggestion` names which value is the
# correct one. That is the same contract the other two types already rely on.
_AUTOFIXABLE_TYPES = {"arithmetic_error", "fact_sheet_conflict",
                      "cross_section_conflict"}

# A sentence carrying a URL or naming a data source is quoting the world, not
# the model. Kept deliberately narrow: named institutions and explicit
# attribution verbs, so an ordinary modelled sentence never matches.
_CITED_SOURCE_RE = re.compile(
    r"https?://|\b(?:USDA|OECD|FAO|IMF|World Bank|Reuters|Bloomberg|Al Jazeera|"
    r"Xinhua|Ahram|Daily News Egypt|CaixaBank|Trading Economics|GAIN|ISPI|"
    r"Eurostat|IEA|BIS|ECB|Fed|Statista|CEIC|census|ministry data|official data)\b|"
    r"\b(?:according to|as reported by|reports? that|data show|estimates? that|"
    r"confirms? (?:that|the)|per (?:the )?[A-Z][\w-]+ (?:data|figures|report))",
    re.I)


def _anchor_pattern(quote: str) -> Optional["re.Pattern"]:
    """Regex matching `quote` in the report, tolerant of markdown emphasis.

    Exact string matching was the single biggest reason autofix did nothing:
    1,206 of 2,809 shipped findings skipped with `no_anchor`.

    Measured against all 68 shipped audits (2,464 high-severity autofixable
    findings with a usable quote), the cause is markdown emphasis, not
    paraphrase — the audit LLM quotes what it READ, so `**SGD 756–1,232
    million**` comes back as `SGD 756–1,232 million` and str.count() returns 0:

        exact match                       750  (30.4%)
        + whitespace normalisation        750  (30.4%)   <- no help at all
        + emphasis markers ignored      1,040  (42.2%)   <- the real cause
        + case-insensitive              1,181  (47.9%)

    So `*` is allowed to appear between any two characters and matching is
    case-insensitive. Whitespace runs are still normalised (free, and correct in
    principle even though it recovered nothing here). Everything else must match
    exactly, so a genuinely paraphrased quote still fails to anchor — which is
    what keeps a rewrite from landing on the wrong sentence.

    Returns a pattern over the ORIGINAL text, so match spans can be spliced
    directly; normalising the document instead would shift every offset.
    """
    q = re.sub(r"\s+", " ", (quote or "").strip()).replace("*", "")
    if not q:
        return None
    parts: List[str] = []
    for ch in q:
        parts.append(r"\*{0,3}")           # emphasis may open/close anywhere
        parts.append(r"\s+" if ch == " " else re.escape(ch))
    try:
        return re.compile("".join(parts), re.IGNORECASE)
    except re.error:
        return None

# The auditor routinely files a finding and then says, in the same breath, that
# nothing is wrong — "…which is consistent", suggestion "No change needed." It
# stamps those "high" all the same, so severity cannot filter them. Rewriting on
# such a finding is pure downside: across four shipped reports it burned 17 LLM
# calls and produced 14 byte-identical replacements. Believe the auditor and
# skip before spending the call.
# A "finding" whose own suggestion says nothing needs doing is not a finding.
#
# The audit reports these as high severity anyway: on a shipped run, 8 of 19
# issues carried `suggestion: "No issue."` with problem text like "This matches
# the fact sheet. No conflict." The old pattern only recognised "no change
# needed" / "none" / "n/a", so those 8 counted as defects, burned an autofix
# LLM call each, and — now that the count is shown to readers — would have told
# them the report had 19 numeric defects when it had 11.
_NO_CHANGE_SUGGESTION_RE = re.compile(
    r"^\s*(?:"
    r"no\s+(?:change|issue|conflict|discrepanc\w*|error|action|correction)s?"
    r"(?:\s+(?:needed|required|found|identified|necessary))?"
    r"|none|n/?a|ok|consistent|correct"
    r")\s*[.!]?\s*$", re.I)


def _is_non_finding(issue: Any) -> bool:
    """True when this entry cannot be acted on or says nothing needs doing."""
    if not isinstance(issue, dict):
        return True
    # An entry with neither a defect description nor a quote is an empty shell.
    # The audit emits these: one shipped run recorded a single issue whose
    # quote, problem AND suggestion were all null, and it was still counted as
    # "1 high-severity defect, 1 unresolved" on the report page — telling the
    # reader about a numeric defect that did not exist. A finding has to say
    # SOMETHING; `deterministic:` findings are exempt because they carry a
    # problem and deliberately no quote.
    has_problem = bool(str(issue.get("problem") or "").strip())
    has_quote = bool(str(issue.get("quote") or "").strip())
    if not has_problem and not has_quote:
        return True
    return bool(_NO_CHANGE_SUGGESTION_RE.match(str(issue.get("suggestion") or "")))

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


# A fragment that states a sum: "400 - 100 - 300 - 250 = -250". The last number
# is the result; everything before it is an input quoted from elsewhere.
_STATED_SUM_NUM_RE = re.compile(r"-?[\d][\d,]*(?:\.\d+)?")


def _autofix_alters_operands(before: str, after: str) -> bool:
    """Whether a rewrite changed the inputs of a stated sum instead of its result.

    Conservative by construction: it only speaks when both sides contain an
    "=" and the same count of numbers, so a rewrite that adds or removes a
    figure is left to the other guards. Measured over 182 applied autofixes in
    the corpus it fires once - on the rewrite that invented a component.
    """
    if "=" not in (before or "") or "=" not in (after or ""):
        return False
    def nums(t):
        out = []
        for x in _STATED_SUM_NUM_RE.findall(t or ""):
            try:
                out.append(float(x.replace(",", "")))
            except ValueError:
                pass
        return out
    b, a = nums(before), nums(after)
    if len(b) < 3 or len(b) != len(a):
        return False
    return sorted(b[:-1]) != sorted(a[:-1])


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
    # One sentence, several findings: the claim audit extracts more than one
    # claim from a sentence, so two verdicts can point at the same quote. Fixing
    # the first rewrites the sentence; the second then cannot find it and is
    # skipped as "no anchor" — 3 of 5 unresolved findings on one run were this.
    # Fold later findings into the first so a single rewrite addresses all of
    # them, and mark the folded ones so they are not counted as unresolved.
    _seen_quote: Dict[str, Dict[str, Any]] = {}
    for issue in issues:
        if not isinstance(issue, dict) or issue.get("severity") != "high":
            continue
        q = re.sub(r"\s+", " ", str(issue.get("quote") or "")).strip().lower()
        if len(q) < 20:
            continue
        first = _seen_quote.get(q)
        if first is None:
            _seen_quote[q] = issue
            continue
        first["problem"] = f"{first.get('problem') or ''} | ALSO: {issue.get('problem') or ''}"
        first["suggestion"] = f"{first.get('suggestion') or ''} | ALSO: {issue.get('suggestion') or ''}"
        issue["autofix"] = "merged_into_previous"
    for issue in issues:
        if issue.get("autofix") == "merged_into_previous":
            continue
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
            # Matched whitespace-insensitively — see _anchor_pattern.
            _pat = _anchor_pattern(quote)
            _hits = list(_pat.finditer(full_markdown)) if _pat else []
            if len(quote.strip()) < 20 or len(_hits) != 1:
                issue["autofix"] = "skipped_no_anchor"
                continue
            # The report's own wording at that spot, which may differ from the
            # audit's quote by whitespace. Everything downstream compares and
            # replaces against THIS, never against the quote.
            _hit = _hits[0]
            anchored = full_markdown[_hit.start():_hit.end()]
            # A sentence that cites an external source is that source's
            # number, and a fact_sheet_conflict against a MODELED estimate is
            # not a licence to change it. One run rewrote "the OECD estimates
            # USD 2.2 billion" to USD 2.05 billion, "4.7 million tonnes (FAO)"
            # to 4 million, and dropped the "from 5 piasters" of a documented
            # price hike — each time bending a cited fact to fit the model.
            # The finding stays visible; the sentence stays as cited. Judged
            # on the whole sentence around the anchor, since the citation
            # often sits in a parenthesis after the quoted span.
            _s0 = full_markdown.rfind("\n", 0, _hit.start()) + 1
            _s1 = full_markdown.find("\n", _hit.end())
            _sentence = full_markdown[_s0:(_s1 if _s1 != -1 else len(full_markdown))]
            if (issue.get("type") == "fact_sheet_conflict"
                    and _CITED_SOURCE_RE.search(_sentence)):
                issue["autofix"] = "skipped_cited_source"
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
                    or len(replacement) > max(4 * len(anchored), 400)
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
            if _numeric_signature(replacement) == _numeric_signature(anchored):
                issue["autofix"] = "skipped_no_number_change"
                continue
            # A stated sum may be corrected by changing the RESULT. It may not
            # be corrected by changing an INPUT, because the inputs are quoted
            # from elsewhere in the report and the sheet.
            #
            # This shipped. A Japanese chapter wrote
            #   "... capacity expansion costs ¥250 billion. Net municipal
            #    balance: ¥400bn - ¥100bn - ¥300bn - ¥250bn = -¥250bn"
            # which is correct arithmetic that disagreed with the locked -50.
            # The audit said "correct the total to -50 OR adjust the components
            # to sum to -50", and this pass took the second branch: it rewrote
            # the ¥250bn capacity cost — named in the sentence immediately
            # before — as ¥50bn, so the line read
            #   "¥400bn - ¥100bn - ¥300bn - ¥50bn = -¥50bn".
            # Balanced, agreeing with the sheet, and a fabricated input. The
            # real defect was the component signs, which belong in the sheet's
            # locked bridge, not in a 400-token rewrite of one sentence.
            if _autofix_alters_operands(anchored, replacement):
                issue["autofix"] = "skipped_operands_altered"
                logger.warning(
                    f"autofix refused: rewrite changed the inputs of a stated "
                    f"sum rather than its result — {anchored[:70]!r} -> "
                    f"{replacement[:70]!r}")
                continue
            # Splice by SPAN, not by str.replace(quote, ...): the quote may not
            # be byte-identical to the report (whitespace), and replace() would
            # then silently no-op while the issue was stamped "applied".
            full_markdown = (full_markdown[:_hit.start()] + replacement
                             + full_markdown[_hit.end():])
            issue["autofix"] = "applied"
            issue["replacement"] = replacement
        except Exception as e:
            logger.warning(f"autofix failed for issue "
                           f"'{str(issue.get('quote', ''))[:60]}': {e}")
            issue["autofix"] = "skipped_error"
    applied = sum(1 for i in issues if i.get("autofix") == "applied")
    logger.info(f"audit autofix: {applied}/{len(issues)} issue(s) applied")
    return full_markdown, issues
