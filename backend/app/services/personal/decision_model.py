"""
decision_model.py — turn ANY personal-decision question into something the
simulation can run.

Two steps, both LLM-drafted and code-validated:

1. analyze(question)   (intake, before the run — feeds the card)
     kind      "decision" | "safety"
     template  "repeat_attempt" (another risky attempt vs a salaried offer —
               the specialised startup engine) | "generic" (everything else)
     options   2-4 labelled choices (may be fewer: the card then asks)
     inputs    the person's key numbers: stated ones copied from the text,
               plus up to a few important unstated ones left null (the run
               estimates them and labels them as estimated)
     dimensions what the outcome is judged on: money and/or 0-10 scores
               (wellbeing, relationship, health, regret…) with weights 1-5
     variants  what-ifs: same person, one input changed

2. build_model(question, intake, world)   (at run time — generic template)
     params    every number the engine uses, each value + [low, high] +
               where it came from (user / web / model estimate)
     baseline  per option per dimension: monthly money, upfront money, or a
               0-10 level
     events    uncertain things that may happen on an option's path:
               probability (a param), a time window, effects on dimensions,
               and optionally "switch to another option" (e.g. give up and
               take the job)

Nothing here decides anything; the engine counts and the report explains.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from . import cash_flow, person_profile as pf
except ImportError:  # standalone
    import cash_flow  # type: ignore
    import person_profile as pf  # type: ignore

CompleteFn = Callable[[str, str], str]

TEMPLATES = ("repeat_attempt", "generic", "experiment")
PARAM_KINDS = ("money", "prob", "days", "weeks", "months", "years", "score", "ratio", "count", "number", "fx")

# Currency names the LLM writes → ISO codes. Amounts keep the currency they
# were stated in; only the net-worth ledger converts (see model_code fx).
_CUR_NAMES = {"港币": "HKD", "港元": "HKD", "港幣": "HKD", "美元": "USD", "美金": "USD", "人民币": "CNY",
              "元": "CNY", "RMB": "CNY", "欧元": "EUR", "英镑": "GBP", "日元": "JPY", "新加坡元": "SGD",
              "新币": "SGD", "澳元": "AUD", "加元": "CAD", "韩元": "KRW", "台币": "TWD", "新台币": "TWD",
              "澳门元": "MOP", "泰铢": "THB", "瑞士法郎": "CHF", "迪拉姆": "AED"}


def norm_currency(v: Any, default: Optional[str] = None) -> Optional[str]:
    s = str(v or "").strip()
    if not s:
        return default
    s = _CUR_NAMES.get(s, s).upper()
    s = _CUR_NAMES.get(s, s)
    return s if re.fullmatch(r"[A-Z]{3}", s) else default
DIM_KINDS = ("money", "score", "measure")
SAFETY_CATEGORIES = ("self_harm", "medical_emergency", "violence", "legal_emergency")
MAX_OPTIONS = 4
MAX_DIMS = 4
MAX_EVENTS = 12
MAX_PARAMS = 30
DEFAULT_SIM = {"agents": 50, "rounds": 6, "storylines": 3, "models": 3}
SIM_BOUNDS = {"agents": (5, 500), "rounds": (3, 8), "storylines": (1, 4), "models": (1, 10)}
MAX_PARALLEL_MODEL_BUILDS = 5

_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)
_ID_RE = re.compile(r"[^a-z0-9_]+")
_ANSWER_REQUEST_PATTERNS = {
    "ordinal_threshold": re.compile(
        r"第\s*[几幾]\s*次\s*(?:以后|之后|之前|起|开始|(?:再|就|才)?(?:不值得|该停|值得))"
        r"|\b(?:from|after|before|by)\s+(?:which|what)\s+(?:attempt|try|round)\b", re.I),
    "count_threshold": re.compile(
        r"(?:多少|几)次(?:以后|之后|才|之前)|\bhow many\s+(?:more\s+)?(?:tries|attempts|rounds)\b"
        r"[^.!?]{0,60}\b(?:before|until)\b", re.I),
    "savings_used": re.compile(
        r"(?:(?:存款|储蓄)[^，,。？?]{0,14}(?:动用|花掉|烧掉|用掉|消耗|耗掉)[^，,。？?]{0,5}多少"
        r"|(?:动用|花掉|烧掉|用掉|消耗|耗掉)\s*多少(?:原有)?(?:存款|储蓄)"
        r"|how much[^.!?]{0,65}(?:savings[^.!?]{0,30}(?:use|spend|burn|draw)|"
        r"(?:use|spend|burn|draw)[^.!?]{0,36}savings))", re.I),
    "spending": re.compile(r"(?:总支出|总共花费|总共花|一共花)\s*多少|\bhow much\s+(?:will it cost in total|will i spend in total)\b", re.I),
    "new_borrowing": re.compile(r"(?:要借|需借|需要借|新增借款)\s*多少|\bhow much\s+(?:will|would|do)\s+i\s+(?:need to\s+)?borrow\b", re.I),
}
ANSWER_REQUEST_KINDS = (
    "ordinal_threshold", "count_threshold", "savings_used", "spending",
    "new_borrowing", "income_forgone", "threshold", "what_if", "metric", "money_difference", "event", "risks",
)
_INCOME_FORGONE_RE = re.compile(
    r"(?:少拿|少赚|少领|放弃|损失)[^，,。？?\n]{0,10}(?:工资|薪水|年薪|月薪|收入|薪酬)"
    r"|机会成本"
    r"|\b(?:forgone|lost|missed)\s+(?:pay|salary|wages?|income)\b"
    r"|\b(?:pay|salary|wages?|income)\s+forgone\b"
    r"|\bgive up\b[^.!?]{0,25}\b(?:pay|salary|wages?|income)\b"
    r"|\bopportunity cost\b", re.I)
_EXTRA_SAVINGS_RE = re.compile(
    r"(?:多存|多攒|省下|攒下|多赚|结余)[^，,。？?\n]{0,10}多少"
    r"|\bhow much\s+(?:more\s+)?(?:can|will|would)\s+i\s+save\b"
    r"|\bextra\s+savings\b", re.I)
_SAVINGS_DIFFERENCE_RE = re.compile(
    r"(?:多存|多攒)[^，,。？?\n]{0,10}多少"
    r"|\bhow much more\b[^.!?]{0,40}\bsav(?:e|ings)\b|\bextra savings\b", re.I)
_SAVINGS_PERIOD_RE = re.compile(
    r"每[年月周]|[零一二两三四五六七八九十\d]+\s*(?:个?月|年|周)|\b(?:annual(?:ly)?|monthly|per|years?|months?|weeks?)\b",
    re.I)
_RISK_LIST_RE = re.compile(
    r"(?:哪些|哪几[个种类]|什么)\s*(?:样的|主要)?\s*风险|风险\s*(?:有哪些|是什么)"
    r"|\b(?:what are|which|what)\s+(?:(?:the|main|major|key|are|my|potential)\s+)*risks\b", re.I)
_INCREMENTAL_COST_RE = re.compile(
    r"多花|额外花|多出|多付|额外支出|额外开销|\b(?:extra|additional)\s+(?:cost|spend|spending|expense)\b", re.I)
_GENERAL_THRESHOLD_RE = re.compile(
    r"(?:涨到|跌到|降到|高到|低到|达到|超过|高于|低于|满|到)\s*多少"
    r"|多少\s*(?:[元块万天时年钱%％]|港币|美元|人民币|小时|个月|月租|月薪|年薪|工资|次数)?\s*(?:时|以后|之后|以上|以下|起|才|就|该|合适|划算)"
    r"|(?:出差|通勤|工作|花|干|等)?\s*几\s*(?:天|小时|个月|年)\s*(?:时|以后|之后|以上|以下|起|才|就|该)"
    r"|\b(?:at what|from what|above what|below what)\b"
    r"|\bhow many days\b[^.!?]{0,60}\b(?:before|until)\b", re.I)
_SPENDING_WORDS_RE = re.compile(r"支出|花费|花掉|花多少|总花|一共花|开销|成本|费用|\b(?:spend|spending|cost|outlay|expense)\b", re.I)
_SALARY_WORDS_RE = re.compile(r"工资|月薪|年薪|薪水|收入|\b(?:salary|wages?|income|pay)\b", re.I)
_SAVINGS_USE_WORDS_RE = re.compile(r"存款|储蓄|本金|\bsavings\b", re.I)
_SAVINGS_DRAW_WORDS_RE = re.compile(r"动用|花掉|烧掉|用掉|消耗|耗掉|扣掉|掏|\b(?:use|spend|burn|draw)\b", re.I)
_BORROW_WORDS_RE = re.compile(r"借|贷款|负债|\b(?:borrow|loan|debt)\b", re.I)
_AMOUNT_REQUEST_RE = re.compile(
    r"多少|多大|几[元万亿]|算一下|计算|估算|想知道|请给|列出"
    r"|\b(?:how much|what is|what would|what will|calculate|estimate|quantify|show me)\b", re.I)


def _normalize_request_kind(kind: Any, quote: str) -> Optional[str]:
    """Guard LLM-tagged answer_requests against misclassified salary/threshold questions."""
    if not isinstance(kind, str) or kind not in ANSWER_REQUEST_KINDS:
        return None
    if _ANSWER_REQUEST_PATTERNS["ordinal_threshold"].search(quote):
        return "ordinal_threshold"
    if kind in ("ordinal_threshold", "count_threshold") or _GENERAL_THRESHOLD_RE.search(quote):
        return "threshold"
    if _INCOME_FORGONE_RE.search(quote) and not _ANSWER_REQUEST_PATTERNS["savings_used"].search(quote):
        return "income_forgone"
    if _EXTRA_SAVINGS_RE.search(quote) or kind == "money_difference":
        return _savings_request_kind(quote)
    if _RISK_LIST_RE.search(quote):
        return "risks"
    if kind == "spending":
        if _INCREMENTAL_COST_RE.search(quote):
            return "metric"
        if not _SPENDING_WORDS_RE.search(quote) or (
                _SALARY_WORDS_RE.search(quote)
                and not re.search(r"总支出|总花费|现金支出|total\s+(?:cash\s+)?(?:spending|cost)", quote, re.I)):
            return "metric"
        return "spending"
    if kind == "savings_used":
        return "savings_used" if (_SAVINGS_USE_WORDS_RE.search(quote) and _SAVINGS_DRAW_WORDS_RE.search(quote)) else "metric"
    if kind == "new_borrowing":
        return "new_borrowing" if _BORROW_WORDS_RE.search(quote) else "metric"
    return kind


def _savings_request_kind(quote: str) -> str:
    if _SAVINGS_DIFFERENCE_RE.search(quote) and not _SAVINGS_PERIOD_RE.search(quote):
        return "money_difference"
    return "metric"


def _clause_span(question: str, start: int, end: int, *, allow_comma: bool = False) -> Tuple[int, int]:
    sep = "。！？!?\n;；、" if allow_comma else "，,、。！？!?\n;；"
    s = max(question.rfind(c, 0, start) for c in sep) + 1
    e = min((question.find(c, end) for c in sep if c in question[end:]), default=len(question))
    if allow_comma:
        # When one sentence joins two separate subquestions by comma, trim the earlier one.
        comma = max(question.rfind(c, s, start) for c in "，,")
        if comma >= s and re.search(r"多少|几", question[s:comma]):
            s = comma + 1
    return s, e


_WHAT_IF_CONTEXT_RE = re.compile(
    r"改[^。！？!?]{0,8}(?:输入|条件)|(?:结果|结论)[^。！？!?]{0,12}(?:变|怎样|如何)|会怎么样?"
    r"|\b(?:what if|what changes|how would|would .{0,32} change)\b", re.I)
_WHAT_IF_ALTERNATIVES_RE = re.compile(
    r"([^，,。！？!?；;：:\n]+)[，,]\s*(?:又或者|或者|或是)\s*([^，,。！？!?；;\n]+)[，,]"
    r"\s*(?=(?:结果|结论)[^。！？!?]{0,12}(?:变|怎样|如何))")


def _variant_request_spans(question: str, variants, *, include_alternatives=True) -> List[Tuple[int, int, str, str]]:
    """Recover separate scenarios from exact card quotes or an explicit list."""
    found = []
    for variant in variants or []:
        for phrase in (variant.get("q"), variant.get("label")):
            words = re.sub(r"\s+", "", phrase or "").strip("。！？!?")
            if len(words) < 3:
                continue
            match = re.search(r"\s*".join(map(re.escape, words)), question, re.I)
            if not match:
                continue
            s, e = _clause_span(question, *match.span(), allow_comma=True)
            context = question[s:e]
            if _GENERAL_THRESHOLD_RE.search(context):
                continue
            amount_question = _EXTRA_SAVINGS_RE.search(context) or _INCOME_FORGONE_RE.search(context) or any(
                _ANSWER_REQUEST_PATTERNS[k].search(context) for k in ("savings_used", "spending", "new_borrowing"))
            if _WHAT_IF_CONTEXT_RE.search(context) or (_HYPOTHETICAL_RE.search(context) and not amount_question):
                found.append((*match.span(), "what_if", match.group()))
                break
    if include_alternatives:
        for match in _WHAT_IF_ALTERNATIVES_RE.finditer(question):
            for group in (1, 2):
                start, end = match.span(group)
                if not any(start < b and a < end for a, b, _, _ in found):
                    found.append((start, end, "what_if", match[group].strip()))
    return found


def answer_requests(question: str, raw: Any = None, inputs=None, variants=None, options=None) -> List[Dict[str, Any]]:
    """Preserve typed requests from intake. Recover explicit wording on old cards."""
    found = []
    duration_hints = []
    durations = {i["id"]: i for i in inputs or [] if i.get("unit") in ("months", "years") and i.get("stated")}
    question = question or ""
    raw = raw if isinstance(raw, list) else []
    cash = cash_flow.extract_requests(question, raw, options or [], variants or [])
    cash_scopes = {(a, b, kind): scope for a, b, kind, _, scope in cash}
    linked_cash = {scope["variant_key"] for scope in cash_scopes.values() if scope.get("variant_key")}
    cash_variant_terms = [re.sub(r"\s+", "", term).casefold() for v in variants or [] if v.get("key") in linked_cash
                          for term in (v.get("q"), v.get("label")) if term]
    variant_requests = _variant_request_spans(question, variants)
    for kind, pattern in _ANSWER_REQUEST_PATTERNS.items():
        for match in pattern.finditer(question):
            start, end = match.span()
            if kind.endswith("threshold"):
                sep = "。！？!?\n;；"
                start = max(question.rfind(c, 0, start) for c in sep) + 1
                end = min((question.find(c, end) for c in sep if c in question[end:]), default=len(question))
                if kind == "count_threshold" and _ANSWER_REQUEST_PATTERNS["ordinal_threshold"].search(question[start:end]):
                    continue
            found.append((start, end, "threshold" if kind == "count_threshold" else kind, question[start:end].strip()))
    for match in _INCOME_FORGONE_RE.finditer(question):
        s, e = _clause_span(question, *match.span())
        if any(k in ("savings_used", "spending") and a < e and s < b for a, b, k, _ in found):
            continue
        if not any(k == "income_forgone" and a < e and s < b for a, b, k, _ in found):
            found.append((s, e, "income_forgone", question[s:e].strip()))
    for match in _EXTRA_SAVINGS_RE.finditer(question):
        s, e = _clause_span(question, *match.span())
        if any(a < e and s < b for a, b, _, _ in found):
            continue
        quote = question[s:e].strip()
        found.append((s, e, _savings_request_kind(quote), quote))
    for match in _RISK_LIST_RE.finditer(question):
        s, e = _clause_span(question, *match.span())
        found.append((s, e, "risks", question[s:e].strip()))
    for match in _GENERAL_THRESHOLD_RE.finditer(question):
        s, e = _clause_span(question, *match.span(), allow_comma=True)
        if any(k in ("ordinal_threshold", "count_threshold", "threshold") and a < e and s < b for a, b, k, _ in found):
            continue
        found.append((s, e, "threshold", question[s:e].strip()))
    for item in raw:
        if not isinstance(item, dict):
            continue
        quote = _text(item.get("q"), 200)
        kind = _normalize_request_kind(item.get("kind"), quote)
        ix = question.find(quote) if quote else -1
        if not kind or ix < 0:
            continue
        q_end = ix + len(quote)
        if kind == "what_if" and any(ix < b and a < q_end for a, b, _, _ in variant_requests):
            continue
        if kind == "event" and any(k == "risks" and ix < b and a < q_end for a, b, k, _ in found):
            continue
        if kind in ("spending", "savings_used", "new_borrowing"):
            s, e = _clause_span(question, ix, q_end)
            if not _AMOUNT_REQUEST_RE.search(question[s:e]):
                continue
        if kind in ("count_threshold", "threshold") and any(
                k in ("ordinal_threshold", "count_threshold") and a < q_end and ix < b for a, b, k, _ in found):
            continue
        duration = item.get("duration_input")
        if isinstance(duration, str) and duration in durations:
            duration_hints.append((kind, ix, q_end, duration))
        if not any(k == kind and a < q_end and ix < b for a, b, k, _ in found):
            found.append((ix, q_end, kind, quote))
    results = []
    seen = set()
    for start, end, kind, quote in sorted(found + variant_requests + [row[:4] for row in cash]):
        if kind not in cash_flow.CASH_KINDS and any(a < end and start < b for a, b, _, _, _ in cash):
            continue
        if kind == "what_if":
            condensed = re.sub(r"\s+", "", quote).casefold()
            if any(term in condensed or condensed in term for term in cash_variant_terms):
                continue
        scope = cash_scopes.get((start, end, kind), {})
        if kind in ("metric", "income_forgone", "spending", "savings_used", "new_borrowing"):
            scope = cash_flow.scenario_scope(question, start, end, variants or [])
            targets = cash_flow.explicit_options(quote, options or [])
            if targets:
                scope["options"] = targets
        request_key = (kind, quote, tuple(scope.get("options", ())), scope.get("variant_key"),
                       scope.get("month"), scope.get("scenario_missing"), scope.get("at_first_miss"))
        if not quote or request_key in seen:
            continue
        seen.add(request_key)
        r = {"id": f"req{len(results) + 1}", "kind": kind, "q": quote[:200], **scope}
        if kind == "what_if":
            for variant in variants or []:
                spans = _variant_request_spans(question, [variant], include_alternatives=False)
                if not any(a == start and b == end for a, b, _, _ in spans):
                    continue
                if variant.get("confirmed") and variant.get("change"):
                    r["confirmed_change"] = variant["change"]
                    r["variant_key"] = variant["key"]
                    r["variant_label"] = variant["label"]
                    break
                if variant.get("pending_share") is not None:
                    r["pending_share"] = variant["pending_share"]
                    break
        if kind in ("spending", "savings_used", "new_borrowing", "income_forgone"):
            duration = next((pid for k, a, b, pid in duration_hints if k == kind and a < end and start < b), None)
            if not duration and len(durations) == 1:
                prior = re.split(r"[。！？!?;；\n]", question[:start])[-1]
                if re.search(r"每(?:多|再)?(?:试|尝试)一次|\b(?:per|each|one more)\s+(?:try|attempt)\b", prior, re.I):
                    duration = next(iter(durations))
            if duration:
                r["duration_input"] = duration
        results.append(r)
        if len(results) == 10:
            break
    scoped_keys = {r["variant_key"] for r in results if r["kind"] != "what_if" and r.get("variant_key")}
    if scoped_keys:
        scoped_terms = [re.sub(r"\s+", "", term).casefold() for v in variants or [] if v.get("key") in scoped_keys
                        for term in (v.get("q"), v.get("label")) if term]
        filtered = []
        for r in results:
            if r["kind"] == "what_if":
                condensed = re.sub(r"\s+", "", r.get("q") or "").casefold()
                if r.get("variant_key") in scoped_keys or any(
                        term in condensed or condensed in term for term in scoped_terms):
                    continue
            filtered.append(r)
        results = [{**r, "id": f"req{i + 1}"} for i, r in enumerate(filtered)]
    return results


# ─────────────────────────────────────────────────────────────── helpers ──

def _parse(raw: str) -> Optional[Dict[str, Any]]:
    m = _JSON_RE.search(raw or "")
    if not m:
        return None
    txt = m.group(0)
    for cand in (txt, re.sub(r"//[^\n]*", "", txt)):
        try:
            obj = json.loads(cand)
            return obj if isinstance(obj, dict) else None
        except json.JSONDecodeError:
            continue
    return None


def _num(v: Any) -> Optional[float]:
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x and abs(x) != float("inf") else None


def _sid(v: Any, fallback: str) -> str:
    s = _ID_RE.sub("_", str(v or "").lower()).strip("_")[:40]
    return s or fallback


def _text(v: Any, cap: int = 120) -> str:
    return str(v or "").strip()[:cap]


def _lang_lbl(lang: str, zh: str, en: str) -> str:
    return zh if lang == "zh" else en


def clamp_sim(sim: Any) -> Dict[str, int]:
    out = {**DEFAULT_SIM, "models": ensemble_size()}
    if isinstance(sim, dict):
        for k, (lo, hi) in SIM_BOUNDS.items():
            x = _num(sim.get(k))
            if x is not None:
                out[k] = int(max(lo, min(hi, round(x))))
    return out


# ──────────────────────────────────────────────────────────────── intake ──

def _intake_sys(lang: str) -> str:
    language = "Simplified Chinese" if lang == "zh" else "English"
    return (
        "You read a PERSONAL DECISION question for a simulation. You never give "
        "advice. You only structure the question.\n"
        "Return ONLY this JSON object:\n"
        "{\n"
        '  "kind": "decision" | "safety",\n'
        '  "safety_category": null | "self_harm" | "medical_emergency" | "violence" | "legal_emergency",\n'
        '  "summary": "one sentence restating the decision",\n'
        '  "currency": "USD" | "CNY" | ...,   // the person\'s MAIN currency: where they live and keep their savings\n'
        '  "horizon_years": int | null,\n'
        '  "options": [ {"label": "short label of one choice"} ],\n'
        '  "inputs": [ {"id": "snake_case", "label": "...", "value": number | null,\n'
        '               "unit": "money" | "money_per_month" | "money_per_year" | "days" | "weeks" | "months" | "years" | "percent" | "ratio" | "count" | "score" | "number",\n'
        '               "currency": null | "HKD" | ...,   // money only: the currency the amount is stated in, when not the main one\n'
        '               "stated": true | false, "q": "exact phrase giving this number, if stated"} ],\n'
        '  "shared_conditions": [{"q": "exact quote saying the options use the same assumption", '
        '"subject": "short exact name of the quantity in that quote"}],\n'
        '  "dimensions": [ {"id": "snake_case", "label": "...", "kind": "money" | "score" | "measure", "weight": 1-5,\n'
        '                   "better": "higher" | "lower", "unit": "original unit for measure",\n'
        '                   "fixed": true | false, "measure_kind": "spending only for total out-of-pocket expenses",\n'
        '                   "priority_q": "exact quote explicitly making this the sole decision goal"} ],\n'
        '  "variants": [ {"label": "short name", "q": "exact quote of the changed condition", '
        '"change": {"<input id>": <new value>}} ],\n'
        '  "cash_plan": null | {"opening_input": "<input id>", "complete_q": "exact quote excluding all other flows", '
        '"zero_return_q": "exact quote excluding interest/returns", "paths": {"o1": ['
        '{"input": "<input id>", "direction": "in|out", "timing": "monthly|spread|once", '
        '"month": 0, "at_input": "optional date input id for a timed what-if", '
        '"q": "exact quote for this cash flow and its timing"}], "o2": []}},\n'
        '  "answer_requests": [{"q": "exact quote of the explicit subquestion", "kind": '
        '"ordinal_threshold|savings_used|spending|new_borrowing|income_forgone|threshold|what_if|metric|money_difference|event|risks|'
        'cash_zero_month|cash_first_missed|cash_unpaid|cash_can_pay|cash_min|cash_end", '
        '"option": "<o1 etc if there is one target>", "variant_key": "<v1 etc for a scenario-specific cash question>", '
        '"duration_input": "<input id, only if the money question is bounded by this stated activity duration>"}]\n'
        "}\n"
        "RULES:\n"
        "- kind = \"safety\" ONLY when the person signals intent to hurt themselves or "
        "someone else, a medical emergency happening now, or an acute legal emergency "
        "(arrested, served, a court date this week). An ordinary choice that touches "
        "health, money or law (which treatment plan, whether to sue a landlord, which "
        "insurance) is a normal \"decision\".\n"
        "- options: the 2-4 choices the person is weighing, as they would name them. "
        "MULTI-STRATEGY MODE: When the person starts from a shared premise and asks to "
        "compare execution strategies, pricing/monetization models, GTM/acquisition paths, "
        "or rollout plans (e.g. '辞职用 AI 做小应用，对比不同商业化/定价策略', 'compare ways to "
        "launch/monetize X'), extract ALL named strategies (up to 4), or if they ask to "
        "compare multiple strategies without listing all of them, propose 3-4 concrete, "
        "mutually exclusive execution strategies with clear economic trade-offs — do NOT "
        "collapse a multi-strategy question into a binary 'do vs don't'. Only add the "
        "implicit alternative ('keep things as they are') when the question truly asks a "
        "binary yes/no choice about a single action. Empty list only if there is truly "
        "no choice in the text.\n"
        "- inputs: copy every number the text states as a baseline fact (stated=true), converting units "
        "('4 万美元' = 40000, '月薪 2 万' = 20000 with unit money_per_month, '$40k' = 40000). "
        "NEVER put an unknown threshold/output question to solve (e.g. '月租涨到多少时搬回去更合适', '一年多存多少') "
        "as an input! And if a number appears ONLY inside a hypothetical what-if ('如果留港月薪仅 2 万港币', "
        "'if rent rose to $3k'), it is NOT a baseline fact — put that baseline variable in inputs with "
        "value=null and stated=false, and put the hypothetical value ONLY in variants. "
        "NEVER invent a value: for up to 4 IMPORTANT baseline numbers the text does not give, "
        "add an entry with value null and stated=false. Percent values are 0-100.\n"
        "- Copy the stated duration and its unit together (30 days is value 30, unit days). Keep the "
        "exact quote, including the unit. Extract explicit equal-treatment rules as shared_conditions, "
        "one per subject, including when the shared amount is unspecified.\n"
        "- unit must match the label: a label that says per year (年薪, 一年生活费, annual fee) is "
        "money_per_year, per month (月薪, 每月房租) is money_per_month, a one-off amount (学费 total, a price, "
        "savings) is money. Estimated inputs too — the person may fill them in, in the unit the label says.\n"
        "- An amount stated in another currency than the main one ('学费 20 万港币', 'a $3k/month offer "
        "in New York' for someone in Shanghai) keeps its number and gets that input's currency — NEVER "
        "convert it.\n"
        "- dimensions: capture the outcomes relevant to this person's choice, even when they simply ask what to do. "
        "Use kind=measure for a directly measurable comparison such as travel minutes per week, days on site, "
        "total out-of-pocket cost or total pay. Give its original unit (use 'money' for a currency amount) "
        "and direction (cost or elapsed time is lower). Set fixed=true when the given inputs and rules fully determine "
        "this outcome. Never turn a measurable quantity into a 0–10 score. Use kind=money for end net worth "
        "or a cash budget with starting savings and scheduled flows. An explicit cost-only comparison uses "
        "a lower-is-better money measure, with no additional net wealth criterion. "
        "Use kind=score (0–10) for subjective outcomes grounded in the question, such as wellbeing or regret. "
        "If all supplied trade-offs are measurable, do not add speculative scores. Keep meaningful separate "
        "criteria when they can disagree. Only set priority_q when the person explicitly limits the comparison "
        "to a single criterion, and omit unrelated criteria in that case. If the question asks only about a "
        "fully specified cash budget, use only the money ledger as the criterion.\n"
        "- variants: only what-ifs the question explicitly asks for, as changes to input ids. "
        "Make a separate variant and what_if answer_request for each separately requested change, even "
        "when the person lists several alternatives in one sentence. Copy the words naming each condition.\n"
        "If the what-if introduces a new quantity, add an unset input for it. Keep the underlying activity fixed "
        "when only a fraction of it is covered or shared. For example, 'someone covers half of the travel days' "
        "adds a coverage fraction with unit=ratio and a what-if value of 0.5; leave the travel days alone.\n"
        "- cash_plan: fill only for an explicitly closed, fixed cash-only budget with zero interest, when the "
        "question supplies all amounts and every flow covers the entire comparison window or is a dated single payment. "
        "Keys in paths are o1, o2 etc in option order. Include an empty list for a path with no flows. "
        "A total explicitly spread evenly over the whole window uses timing=spread and its total input. "
        "Do not add a second monthly estimate. A one-off discount in a what-if is an inflow at the specified date "
        "on the affected option only; its baseline is zero. Copy the quote and include the zero-valued input. "
        "If a what-if moves a single payment date, define a distinct months input and set that row's at_input to its id. "
        "Copy the date phrase. End of month N uses elapsed month N and start uses N minus one. "
        "Change this date input only if the payment amount stays the same. "
        "Use null cash_plan for uncertain budgets, mid-window changes to recurring flows, assets, debts or missing facts.\n"
        "- answer_requests: extract only explicit questions of these types. Use ordinal_threshold ONLY for "
        "'from which attempt onward' (第几次), threshold for any other tipping-point threshold (rent, travel "
        "days, salary, etc.), income_forgone for forgone salary/pay, what_if for explicit hypotheticals, "
        "money_difference for how much more an option saves over the comparison horizon, metric for other asked amounts, "
        "event for the chance of a named outcome, and risks for a question asking which risks could occur. "
        "Cash questions have separate kinds: cash_zero_month (when cash first reaches zero), cash_first_missed "
        "(when a payment first cannot be made in full), cash_unpaid (cash still owed), cash_can_pay "
        "(can every scheduled payment be made on time), cash_min (lowest cash balance), cash_end (cash balance at the asked date). "
        "These are ledger observations. Give each distinct question its own entry, including questions inside a what-if. "
        "Strictly distinguish consumption of "
        "existing savings (savings_used), total cash spending (spending), new borrowing (new_borrowing), and "
        "forgone pay (income_forgone). Copy the relevant words exactly and keep these separate. When asked what "
        "is spent during a particular activity, link its stated duration via duration_input when available.\n"
        "- horizon_years: ONLY if the text says how far ahead to compare outcomes (\"over "
        "the next 10 years\", \"比较 5 年后\"). The length of a program, a course, a lease or an "
        "attempt (\"a two-year MBA\", \"18 months on the product\") is NOT the horizon — "
        "record it as an input instead and leave horizon_years null.\n"
        f"- Write summary and every label in {language}.\n"
        "No prose."
    )


_DURATION_SCALE = {"days": 1, "weeks": 7, "months": 30, "years": 360}
_DURATION_RE = re.compile(
    r"(?<![\d.])(\d+(?:\.\d+)?)\s*[- ]?(个?月|个?星期|个?周|天|年|days?\b|weeks?\b|months?\b|years?\b)", re.I)
_DURATION_UNITS = {
    "天": "days", "周": "weeks", "星期": "weeks", "月": "months", "年": "years",
    "day": "days", "week": "weeks", "month": "months", "year": "years",
}
_EQUAL_OPTIONS_RE = re.compile(r"两(?:边|个选项|种方案|条路|者|辆车)|各选项|各方案|"
                               r"\b(?:both|all)\b[^，,。.!?]{0,18}\b(?:options?|plans?|paths?|cars?|sides?|scenarios?)\b", re.I)
_EQUAL_TREATMENT_RE = re.compile(r"按(?:一样|相同|同样)|保持一致|相同|一样|无差别|"
                                 r"\b(?:same|equal|identical|no difference)\b", re.I)
_SHARED_SUBJECT_RE = re.compile(
    r"两(?:边|个选项|种方案|条路|者|辆车)的(?P<subjects>[^，,。！？!?；;\n]{1,30}?)"
    r"(?:都|先|可以|就|暂时|暂)*(?:按一样|按相同|按同样|一样|相同|保持一致)(?:算|处理)?")
_ONE_TIME_RE = re.compile(r"一次性|\bone[- ](?:off|time)\b|\b(?:pay|paid|received?)\s+once\b", re.I)
_UNIT_TO_KIND = {"money": "money", "money_per_month": "money", "money_per_year": "money",
                 **{unit: unit for unit in _DURATION_SCALE}, "percent": "ratio", "ratio": "ratio",
                 "count": "count", "score": "score", "number": "number"}


_QUESTION_INPUT_RE = re.compile(
    r"多少|第\s*几\s*次|几\s*(?:天|次|小时|个月|年)\s*(?:以|时|之|起|才|就|该|合适|划算)"
    r"|何时|什么时候|是否|会不会|更合适|更划算|不值得|该停|[？?]"
    r"|\b(?:at what|from what|how much|how many|whether)\b", re.I)
_UNKNOWN_OUTPUT_LABEL_RE = re.compile(r"临界|门槛|阈值|\b(?:threshold|break[- ]?even)\b", re.I)


def _duration_values(phrase: str) -> set:
    return {(float(m[1]), _DURATION_UNITS[m[2].lower().removeprefix("个").removesuffix("s")])
            for m in _DURATION_RE.finditer(phrase)}


def _shared_conditions(raw: Any, question: str) -> List[Dict[str, str]]:
    pairs = [(item.get("q"), item.get("subject")) for item in (raw if isinstance(raw, list) else [])
             if isinstance(item, dict)]
    for m in _SHARED_SUBJECT_RE.finditer(question):
        pairs.extend((m[0], subject.strip()) for subject in re.split(r"和|及|与|、", m["subjects"]))
    out = {}
    for quote, subject in pairs:
        quote, subject = _text(quote, 200), _text(subject, 60)
        if (subject and quote and subject.casefold() in quote.casefold() and quote in question
                and _EQUAL_OPTIONS_RE.search(quote) and _EQUAL_TREATMENT_RE.search(quote)):
            out.setdefault(subject.casefold(), {"q": quote, "subject": subject})
    return list(out.values())[:8]


def _clean_inputs(raw: Any, lang: str, question: str = "") -> List[Dict[str, Any]]:
    out, seen = [], set()
    for i, it in enumerate(raw if isinstance(raw, list) else []):
        if not isinstance(it, dict):
            continue
        label = _text(it.get("label") or it.get("id") or f"input_{i + 1}", 60)
        if _QUESTION_INPUT_RE.search(label) or (it.get("value") is None and _UNKNOWN_OUTPUT_LABEL_RE.search(label)):
            continue
        iid = _sid(it.get("id") or it.get("label"), f"input_{i + 1}")
        if iid in seen:
            continue
        unit = str(it.get("unit") or "number").strip().lower()
        if unit not in _UNIT_TO_KIND:
            unit = "number"
        unit = _unit_from_label(str(it.get("label") or ""), unit)
        val = _num(it.get("value"))
        quote = _text(it.get("q"), 200)
        quote = quote if quote and quote in question else ""
        if not it.get("confirmed") and (unit in _DURATION_SCALE or quote and unit in ("number", "count")):
            durations = _duration_values(quote or question)
            matches = {(number, source_unit) for number, source_unit in durations if number == val}
            if quote and not matches and len(durations) == 1 and unit in _DURATION_SCALE and val is not None:
                matches = {(number, source_unit) for number, source_unit in durations
                           if val * _DURATION_SCALE[unit] == number * _DURATION_SCALE[source_unit]}
            if len(matches) == 1:
                val, unit = next(iter(matches))
        if val is not None and unit == "percent":
            val = val / 100.0 if val > 1 else val
            unit = "ratio"
        seen.add(iid)
        rec = {"id": iid,
               "label": label or iid,
               "value": val,
               "unit": unit if unit != "percent" else "ratio",
               "stated": bool(it.get("stated")) and val is not None}
        if quote:
            rec["q"] = quote
        if rec["stated"] and unit.startswith("money") and _ONE_TIME_RE.search(quote or label):
            rec.update(unit="money", frequency="once")
        cur = norm_currency(it.get("currency")) if unit.startswith("money") else None
        if cur:
            rec["currency"] = cur
        out.append(rec)
    return out[:14]


_HYPOTHETICAL_RE = re.compile(r"如果|假如|假设|倘若|若是|\b(?:if|suppose|assuming)\b", re.I)
_INPUT_NUMBER_RE = re.compile(
    r"(?<![\d.])(\d+(?:,\d{3})*(?:\.\d+)?)\s*(%|％|percent\b|万|萬|亿|億|[kKmM]\b)?", re.I)


_ADDITIVE_HYPOTHETICAL_RE = re.compile(
    r"还需要|还需|额外|另外|另需|再请|再花|新增|增加|补贴|减免|奖学金"
    r"|\b(?:additional|extra|also need|bonus|scholarship|waiver|grant)\b",
    re.I,
)


def _unlock_what_if_inputs(inputs: List[Dict[str, Any]], variants: List[Dict[str, Any]],
                           question: str) -> None:
    """Release a hypothetical value only when the original text supports doing so."""
    vvals: Dict[str, List[float]] = {}
    additive_ids: set = set()
    for v in variants:
        v_text = f"{v.get('q') or ''} {v.get('label') or ''}"
        is_additive = bool(_ADDITIVE_HYPOTHETICAL_RE.search(v_text))
        for k, val in (v.get("change") or {}).items():
            if val is not None:
                vvals.setdefault(k, []).append(float(val))
                if is_additive:
                    additive_ids.add(k)
    if not vvals:
        return
    hypothetical, factual = set(), set()
    for clause in re.split(r"[，、。！？!?;；\n]|(?<!\d),|,(?!\d)", question or ""):
        condition = _HYPOTHETICAL_RE.search(clause)
        for m in _INPUT_NUMBER_RE.finditer(clause):
            suffix = (m.group(2) or "").lower()
            multiplier = {"万": 1e4, "萬": 1e4, "亿": 1e8, "億": 1e8, "k": 1000, "m": 1e6}.get(suffix, 1)
            value = float(m.group(1).replace(",", "")) * multiplier
            mentioned = hypothetical if condition and m.start() > condition.start() else factual
            mentioned.add(value)
            if suffix in ("%", "％", "percent"):
                mentioned.add(value / 100)
    additive_units = ("money", "money_per_month", "money_per_year", "months", "days", "weeks", "years", "count", "number")
    for inp in inputs:
        if inp.get("value") is None or inp.get("confirmed"):
            continue
        targets = vvals.get(inp["id"]) or []
        cur = float(inp["value"])
        if (cur in hypothetical and cur not in factual
                and any(abs(cur - t) <= 1e-9 * max(1.0, abs(t)) for t in targets)):
            if inp["id"] in additive_ids and inp.get("unit") in additive_units:
                inp["value"] = 0.0
                inp["stated"] = True
            else:
                inp["value"] = None
                inp["stated"] = False


def _own_currency(inputs: List[Dict[str, Any]], main: str) -> List[Dict[str, Any]]:
    """An input in the main currency carries no currency of its own."""
    for i in inputs:
        if i.get("currency") == main:
            i.pop("currency")
    return inputs


_N_ZH = r"(?:\d+(?:\.\d+)?|[一二两三四五六七八九十半]+)"
_N_EN = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)"
_TIME_IN_LABEL = [
    re.compile(rf"^\s*{_N_ZH}\s*个?\s*(?:年|月)\s*(?:后|内|以后|之后)\s*的?\s*"),           # 一年后净财富
    re.compile(rf"^\s*(?:未来|今后)\s*{_N_ZH}\s*个?\s*(?:年|月)\s*(?:内)?\s*的?\s*"),      # 未来5年的收入
    re.compile(rf"\s*[（(]\s*{_N_ZH}\s*个?\s*(?:年|月)\s*(?:后|内)?\s*[)）]\s*$"),          # 净资产（5年后）
    re.compile(rf"\s*[(（]?\s*(?:after|in|over)\s+(?:the\s+next\s+)?{_N_EN}\s+(?:years?|months?)\s*[)）]?\s*$", re.I),
    re.compile(rf"^\s*{_N_EN}[- ](?:year|month)\s+", re.I),                                  # 5-year net worth
]


def _timeless(label: str) -> str:
    """A dimension names WHAT is judged; when is the simulation's horizon.
    "一年后净财富" with an 84-month horizon told the reader the wrong span."""
    out = label or ""
    for rx in _TIME_IN_LABEL:
        out = rx.sub("", out)
    out = out.strip()
    return out[:1].upper() + out[1:] if out[:1].isascii() else out


# a money input's label says per month / per year: the unit must agree
_PER_MONTH = re.compile(r"每月|月薪|月租|月供|月均|/月|／月|一个月|per month|monthly|a month|/mo\b", re.I)
_PER_YEAR = re.compile(r"每年|年薪|年费|年收入|年均|一年(?!制)|全年|/年|／年|per year|annual|yearly|a year|/yr\b", re.I)


def _unit_from_label(label: str, unit: str) -> str:
    if unit == "number" and re.search(r"天数|次数|个数|次|天|\b(?:days?|times?|attempts?|trips?)\b", label or "", re.I):
        if not re.search(r"小时|分钟|hour|min|月|年|元|万|美元|港币|%|比例|率", label or "", re.I):
            return "count"
    if unit not in ("money", "money_per_month", "money_per_year"):
        return unit
    m, y = bool(_PER_MONTH.search(label or "")), bool(_PER_YEAR.search(label or ""))
    if m and not y:
        return "money_per_month"
    if y and not m:
        return "money_per_year"
    return unit


def _clean_dims(raw: Any, lang: str, question: str = "") -> List[Dict[str, Any]]:
    out, seen, has_money = [], set(), False
    for i, d in enumerate(raw if isinstance(raw, list) else []):
        if not isinstance(d, dict):
            continue
        kind = str(d.get("kind") or "score").lower()
        if kind not in DIM_KINDS:
            kind = "score"
        if kind == "money":
            if has_money:
                continue
            has_money = True
            did = "money"
        else:
            did = _sid(d.get("id") or d.get("label"), f"score_{i + 1}")
            if did == "money":
                did = "money_score"
        if did in seen:
            continue
        seen.add(did)
        w = _num(d.get("weight"))
        better = "lower" if kind != "money" and str(d.get("better") or "").lower() in ("lower", "less", "low", "down") \
            else "higher"
        label = _text(d.get("label") or did, 40) or did
        dim = {"id": did, "label": label if kind == "measure" else _timeless(label) or did, "kind": kind,
               "weight": int(max(1, min(5, round(w)))) if w is not None else 3, "better": better}
        if kind == "measure":
            dim.update(unit=_text(d.get("unit"), 24) or "number", fixed=d.get("fixed") is True)
            if dim["unit"] == "money" and d.get("measure_kind") == "spending":
                dim["measure_kind"] = "spending"
        priority = _text(d.get("priority_q"), 120)
        if priority and priority in question and re.search(
                r"只(?:看|比较|关心|考虑|在意|按)|唯一|\b(?:only|solely|sole criterion)\b", priority, re.I):
            dim["priority_q"] = priority
        out.append(dim)
    if not out:
        out = [{"id": "wellbeing", "label": _lang_lbl(lang, "整体满意度", "Overall wellbeing"),
                "kind": "score", "weight": 3, "better": "higher"}]
    return out[:MAX_DIMS]


def comparison_mode(intake):
    dims = intake["dimensions"]
    if intake.get("weights_confirmed") is True or (
            intake.get("weights_confirmed") is None and all(d["kind"] != "measure" for d in dims)):
        return "weighted"
    if len([d for d in dims if d.get("priority_q")]) == 1:
        return "priority"
    if len(dims) > 1:
        return "criteria"
    return "measure" if dims[0]["kind"] == "measure" else "weighted"


def horizon_label(intake):
    if intake.get("comparison_months"):
        return f"{intake['comparison_months']} months"
    return f"{intake['horizon_years']} years" if intake.get("horizon_years") else "choose one"


def _clean_options(raw: Any, lang: str) -> List[Dict[str, Any]]:
    out = []
    for o in raw if isinstance(raw, list) else []:
        label = _text(o.get("label") if isinstance(o, dict) else o, 60)
        if label and label not in [x["label"] for x in out]:
            out.append({"id": f"o{len(out) + 1}", "label": label})
    return out[:MAX_OPTIONS]


_SHARED_FRACTION_RE = re.compile(
    r"(?:分担|照顾|照护|承担|覆盖|报销|补贴|代付|\b(?:cover|share|handle|take care of|reimburse|pay for)\w*\b)"
    r"[^，,。！？!?]{0,24}?(?P<fraction>一半|半数|\bhalf\b|\d+(?:\.\d+)?\s*(?:[%％]|percent\b))", re.I)


def _clean_variants(raw: Any, inputs: List[Dict[str, Any]], lang: str, question: str = "") -> List[Dict[str, Any]]:
    by_id = {i["id"]: i for i in inputs}
    out = []
    for i, v in enumerate(raw if isinstance(raw, list) else []):
        if not isinstance(v, dict):
            continue
        ch = v.get("change") if isinstance(v.get("change"), dict) else v.get("profile")
        if not isinstance(ch, dict):
            continue
        clean = {k: _num(x) for k, x in ch.items() if k in by_id and _num(x) is not None}
        quote = _text(v.get("q"), 200)
        label = _text(v.get("label"), 60)
        if len(clean) == 1 and quote and quote in question and not v.get("confirmed"):
            key = next(iter(clean))
            unit = by_id[key]["unit"]
            durations = _duration_values(quote)
            base_date = cash_flow.payment_month(by_id[key].get("q")) if unit == "months" else None
            changed_date = cash_flow.payment_month(quote) if base_date is not None else None
            if changed_date is not None:
                clean[key] = changed_date
            elif unit in _DURATION_SCALE and len(durations) == 1:
                number, source_unit = next(iter(durations))
                clean[key] = number * _DURATION_SCALE[source_unit] / _DURATION_SCALE[unit]
        share = _SHARED_FRACTION_RE.search(quote or label)
        pending = None
        if share:
            fraction = share["fraction"].lower()
            percent = re.match(r"\d+(?:\.\d+)?", fraction)
            target = min(1.0, float(percent[0]) / 100) if percent else 0.5
            ratios = [k for k in clean if by_id[k]["unit"] == "ratio"]
            if len(clean) == len(ratios) == 1:
                clean[ratios[0]] = target
            else:
                clean = {}
                pending = target
        if clean or pending is not None:
            out.append({"key": _sid(v.get("key"), f"v{i + 1}"),
                        "label": label or _lang_lbl(lang, f"对比 {i + 1}", f"Variant {i + 1}"),
                        **({"q": quote} if quote else {}),
                        **({"confirmed": True} if clean and v.get("confirmed") is True else {}),
                        **({"pending_share": pending} if pending is not None else {}),
                        "change": clean})
    return out[:4]


# Startup template: the card shows the startup profile as inputs with fixed ids.
_STARTUP_INPUTS = [
    ("age", "年龄", "Age", "years"),
    ("prior_failures", "之前失败次数", "Past attempts that failed", "count"),
    ("prior_successes", "之前的小成功", "Past small successes", "count"),
    ("savings", "存款", "Savings", "money"),
    ("monthly_burn", "每月生活开支", "Monthly living cost", "money_per_month"),
    ("offer_salary", "录用年薪", "Job offer (per year)", "money_per_year"),
    ("attempt_months", "这一次计划做多久（月）", "Next attempt length", "months"),
    ("horizon_years", "比较几年", "Compare over", "years"),
]


def startup_card(profile_info: Dict[str, Any]) -> Dict[str, Any]:
    """Express the startup profile in the generic card shape."""
    lang = profile_info.get("lang") or "en"
    prof = profile_info.get("profile") or {}
    provided = set(profile_info.get("provided") or [])
    inputs = []
    for k, zl, el, unit in _STARTUP_INPUTS:
        inputs.append({"id": k, "label": _lang_lbl(lang, zl, el), "value": prof.get(k),
                       "unit": unit, "stated": k in provided,
                       "required": k in pf.REQUIRED and k != "monthly_burn",
                       "estimate_if_empty": k == "monthly_burn"})
    opts = [{"id": f"o{i + 1}", "label": o.get("label") or ""}
            for i, o in enumerate(profile_info.get("options") or [])][:2]
    variants = [{"key": v.get("key"), "label": v.get("label"), "change": v.get("profile") or {}}
                for v in profile_info.get("variants") or []]
    return {"inputs": inputs, "options": opts, "variants": variants,
            "currency": prof.get("currency") or "USD",
            "horizon_years": prof.get("horizon_years"),
            "dimensions": [{"id": "money", "label": _lang_lbl(lang, "10 年净资产", "Net worth over the horizon"),
                            "kind": "money", "weight": 5}]}


def startup_profile_from_card(card: Dict[str, Any]) -> Dict[str, Any]:
    """The inverse of startup_card: the confirmed card → person_profile shape."""
    vals = {i.get("id"): i.get("value") for i in card.get("inputs") or [] if isinstance(i, dict)}
    prof = {k: vals.get(k) for k, *_ in _STARTUP_INPUTS}
    prof["currency"] = card.get("currency") or "USD"
    opts = card.get("options") or []
    return {
        "lang": card.get("lang"),
        "summary": card.get("summary"),
        "profile": prof,
        "provided": [k for k in prof if k != "currency" and prof.get(k) is not None],
        "options": [{"key": "try", "label": (opts[0] or {}).get("label") if len(opts) > 0 else None},
                    {"key": "job", "label": (opts[1] or {}).get("label") if len(opts) > 1 else None}]
        if len(opts) >= 2 and all((o or {}).get("label") for o in opts[:2]) else None,
        "variants": [{"key": v.get("key"), "label": v.get("label"), "profile": v.get("change") or {}}
                     for v in card.get("variants") or [] if isinstance(v, dict)],
    }


def safety_message(lang: str, category: Optional[str]) -> str:
    if lang == "zh":
        return ("这个问题涉及你或他人的安全，这里不做模拟推演。如果你现在处于危险中，请立即拨打 110 或 120，"
                "或联系身边可以信任的人。中国大陆可拨打全国心理援助热线 12356。")
    return ("This question touches your or someone else's safety, so it is not simulated here. If you are "
            "in danger right now, call your local emergency number or reach someone you trust. In the US "
            "you can call or text 988 (Suicide & Crisis Lifeline).")


def analyze(
    question: str,
    complete_fn: Optional[CompleteFn] = None,
    *,
    force_mode: Optional[str] = None,
    force_submode: Optional[str] = None,
) -> Dict[str, Any]:
    """Intake for the card. Uses the unified semantic router to dispatch across
    personal ledger, controlled experiment, synthetic survey, and multi-round sandbox.
    Never raises; on model failure it returns a generic, empty card the user can fill by hand."""
    try:
        from . import router as _rt
        from . import experiment_engine as _ee
        from . import survey_engine as _se
        from . import sandbox_engine as _sb
    except ImportError:
        import router as _rt  # type: ignore
        import experiment_engine as _ee  # type: ignore
        import survey_engine as _se  # type: ignore
        import sandbox_engine as _sb  # type: ignore

    route = _rt.route_question(question, complete_fn, force_mode=force_mode, force_submode=force_submode)
    mode = route["mode"]
    if mode == "experiment":
        card = _ee.analyze_experiment(question, complete_fn)
        card["router_meta"] = route
        return card
    if mode == "survey":
        return _se.analyze_survey(question, complete_fn, router_meta=route)
    if mode == "sandbox":
        return _sb.analyze_sandbox(question, complete_fn, submode_hint=route.get("submode"), router_meta=route)

    lang = pf.detect_lang(question)
    if complete_fn is None:
        try:
            from ..llm_adapter import complete as _c  # type: ignore
            complete_fn = lambda s, u: _c(s, u, temperature=0.1, max_tokens=1800)  # noqa: E731
        except ImportError:
            complete_fn = None
    obj = None
    if complete_fn is not None:
        for _ in range(2):
            try:
                obj = _parse(complete_fn(_intake_sys(lang), f"Question:\n{question}\n\nOutput the JSON object."))
            except Exception:  # noqa: BLE001
                obj = None
            if obj:
                break
    obj = obj or {}

    kind = "safety" if str(obj.get("kind") or "").lower() == "safety" else "decision"
    if kind == "safety":
        cat = str(obj.get("safety_category") or "").lower()
        return {"kind": "safety", "lang": lang, "template": None,
                "safety_category": cat if cat in SAFETY_CATEGORIES else None,
                "message": safety_message(lang, cat), "summary": _text(obj.get("summary"), 300)}

    summary = _text(obj.get("summary") or question, 300)
    base = {"kind": "decision", "lang": lang, "template": "generic", "summary": summary,
            "sim": dict(DEFAULT_SIM), "model_failed": not bool(obj), "weights_confirmed": False}

    main = norm_currency(obj.get("currency"), "USD")
    inputs = _own_currency(_clean_inputs(obj.get("inputs"), lang, question), main)
    variants = _clean_variants(obj.get("variants"), inputs, lang, question)
    _unlock_what_if_inputs(inputs, variants, question)
    hy = None if cash_flow.requested_months(question) else _num(obj.get("horizon_years"))
    base.update({
        "currency": main,
        "horizon_years": int(max(1, min(30, round(hy)))) if hy else None,
        "options": _clean_options(obj.get("options"), lang),
        "inputs": inputs,
        "shared_conditions": _shared_conditions(obj.get("shared_conditions"), question),
        "dimensions": _clean_dims(obj.get("dimensions"), lang, question),
        "variants": variants,
        "missing": [],
        "thin": is_thin(question, inputs),
    })
    base["answer_requests"] = answer_requests(question, obj.get("answer_requests"), inputs, variants, base["options"])
    _keep_cash_plan(base, obj.get("cash_plan"), question)
    base["router_meta"] = route
    return base


def is_thin(question: str, inputs: List[Dict[str, Any]]) -> bool:
    """A one-liner with no numbers ("要不要辞职？"): the model has to supply
    nearly everything, so the result is general, not about this person."""
    q = (question or "").strip()
    short = len(q) < (30 if pf.detect_lang(q) == "zh" else 80)
    return short and not any(i.get("value") is not None for i in inputs or [])


def normalize_card(card: Dict[str, Any], question: str) -> Dict[str, Any]:
    """Coerce what the card sent back (or analyze() output) into the shape the
    run uses. Validates again — the card is user input."""
    if card.get("template") == "experiment" or isinstance(card.get("experiment"), dict):
        try:
            from . import experiment_engine as _ee
        except ImportError:
            import experiment_engine as _ee  # type: ignore
        out_e = _ee.normalize_experiment_card(card, question)
        if card.get("router_meta"):
            out_e["router_meta"] = card["router_meta"]
        return out_e
    if card.get("template") == "survey" or isinstance(card.get("survey"), dict):
        try:
            from . import survey_engine as _se
        except ImportError:
            import survey_engine as _se  # type: ignore
        return _se.normalize_survey_card(card, question)
    if card.get("template") == "sandbox" or isinstance(card.get("sandbox"), dict):
        try:
            from . import sandbox_engine as _sb
        except ImportError:
            import sandbox_engine as _sb  # type: ignore
        return _sb.normalize_sandbox_card(card, question)

    lang = card.get("lang") or pf.detect_lang(question)
    if card.get("template") == "repeat_attempt" and not card.get("inputs"):
        profile = card.get("profile_info") or card
        legacy = startup_card(pf.normalize({**profile, "lang": lang}, question))
        card = {**card, **legacy}
    out = {"kind": "decision", "lang": lang, "template": "generic",
           "summary": _text(card.get("summary") or question, 300),
           "sim": clamp_sim(card.get("sim")),
           "currency": norm_currency(card.get("currency"), "USD")}
    inputs = []
    for i in _own_currency(_clean_inputs(card.get("inputs"), lang, question), out["currency"]):
        # user-confirmed values on the card count as stated
        src = next((x for x in card.get("inputs") or [] if isinstance(x, dict)
                    and _sid(x.get("id") or x.get("label"), "") == i["id"]), {})
        i["stated"] = i["value"] is not None and (bool(src.get("stated")) or bool(src.get("confirmed", True)))
        if src.get("confirmed") is True and i["value"] is not None:
            i["confirmed"] = True
        inputs.append(i)
    variants = _clean_variants(card.get("variants"), inputs, lang, question)
    _unlock_what_if_inputs(inputs, variants, question)
    hy = _num(card.get("horizon_years"))
    out.update({
        "horizon_years": int(max(1, min(30, round(hy)))) if hy else None,
        "options": _clean_options(card.get("options"), lang),
        "inputs": inputs,
        "shared_conditions": _shared_conditions(card.get("shared_conditions"), question),
        "dimensions": _clean_dims(card.get("dimensions"), lang, question),
        "weights_confirmed": card.get("weights_confirmed") if isinstance(card.get("weights_confirmed"), bool) else None,
        "variants": variants,
        "thin": is_thin(question, inputs),
    })
    out["answer_requests"] = answer_requests(question, card.get("answer_requests"), inputs, variants, out["options"])
    _keep_cash_plan(out, card.get("cash_plan"), question)
    return out


def _keep_cash_plan(card, raw, question):
    if cash_flow.zero_return_confirmed(question):
        card["zero_cash_return"] = True
    months = cash_flow.requested_months(question)
    if card.get("horizon_years"):
        months = card["horizon_years"] * 12
    elif months:
        card["comparison_months"] = months
    plan = cash_flow.normalize_plan(raw, question, card["inputs"], card["options"], months,
                                    card["variants"], card["currency"])
    if plan and len(card["dimensions"]) == 1 and card["dimensions"][0]["kind"] == "money":
        card.update(cash_plan=plan, cash_plan_months=months)


# ────────────────────────────────────────────────────── generic model build ──

def _model_sys(lang: str) -> str:
    language = "Simplified Chinese" if lang == "zh" else "English"
    return (
        "You build a QUANTITATIVE DECISION MODEL for a Monte-Carlo simulation of one "
        "person's choice. You do not give advice; you write down how each option "
        "could unfold, with honest uncertainty.\n"
        "Return ONLY this JSON object:\n"
        "{\n"
        '  "horizon_months": int,                // 12-120: long enough to see the CONSEQUENCES, not just the decision period\n'
        '  "params": [ {"id": "snake_case", "label": "...", "kind": "money|prob|months|score|ratio|count|number|fx",\n'
        '               "currency": "HKD",   // money only, and only when NOT the main currency\n'
        '               "value": number, "low": number, "high": number,\n'
        '               "source": "[n] or \\"model estimate\\"", "rationale": "one short sentence"} ],\n'
        '  "shared": {"upfront": "<ref>", "monthly": "<ref>"},   // money that is the SAME under every option\n'
        '  "baseline": [ {"option": "o1", "dimension": "<dimension id>",\n'
        '                 "monthly": "<param id or number>",   // money dims: this option\'s OWN extra income minus its own costs, per month;\n'
        '                                                      // several amounts: a list that adds up, e.g. ["-rent", "-living_cost"]\n'
        '                 "upfront": "<param id or number>",   // money dims: one-off amount at the start (negative = cost)\n'
        '                 "level": "<param id or number>"} ],  // score dims: typical 0-10 level on this path\n'
        '  "events": [ {"id": "snake_case", "label": "...", "option": "o1" | "all",\n'
        '               "prob": "<param id>",                  // chance it happens within the window\n'
        '               "window": [start_month, end_month],\n'
        '               "effects": [ {"dimension": "<id>", "once": "<ref>", "monthly": "<ref>", "monthly_to": "<ref>", "shift": "<ref>"} ],\n'
        '               "switch_to": null | "o2",              // the person abandons this option for another\n'
        '               "after": null | "<earlier event id>",  // a follow-up: only if that event happened; window counts from its month\n'
        '               "group": null | "<name>"} ],           // exclusive outcomes (job found / not found): same group, exactly one happens\n'
        '  "cash_return": "<param id>" | null,     // yearly return earned on money kept (savings and every month\'s surplus)\n'
        '  "holdings": [                           // what the person OWNS or OWES at the end, per option\n'
        '     {"id": "home", "label": "...", "option": "o1" | "all", "type": "asset",\n'
        '      "value": "<ref>",                   // value when acquired (full price of a home, a car)\n'
        '      "growth": "<ref>",                  // yearly change of that value as a ratio: 0.02 = +2%/yr, -0.15 = a car losing value\n'
        '      "start_month": 0},\n'
        '     {"id": "mortgage", "label": "...", "option": "o1" | "all", "type": "loan",\n'
        '      "principal": "<ref>", "rate": "<ref>",   // amount borrowed; yearly interest rate as a ratio (0.035)\n'
        '      "payment": "<ref>" | null,          // monthly payment if known …\n'
        '      "term_months": "<ref>" | null,      // … or the term, and the payment is computed\n'
        '      "cash": false,                      // true only if the borrowed money is handed to the person as cash\n'
        '      "start_month": 0} ]\n'
        "}\n"
        "RULES:\n"
        "- One baseline entry per option per dimension. Money baselines use monthly "
        "and/or upfront; score baselines use level (0-10).\n"
        "- Money = net worth change over the horizon. Put what is the SAME under every "
        "option in \"shared\" (starting savings as upfront; income and ordinary living "
        "costs that do not depend on the choice as monthly). Each option's money baseline "
        "holds ONLY what differs on that path: rent vs mortgage, a salary that stops or "
        "changes, tuition, rent saved by living with family, money set aside for a child.\n"
        "- Money at the horizon = cash + what is owned − what is owed. The CODE does that "
        "arithmetic; you only give the numbers:\n"
        "  · cash_return: if money that is kept would be saved or invested (it usually "
        "is), point cash_return at a yearly-return param; every flow then compounds. "
        "Do NOT model investment returns as events.\n"
        "  · Buying something that keeps value (a home, a car, a stake): pay the cash "
        "part as the option's upfront cost (the down payment), and add an \"asset\" "
        "holding at the FULL price with its yearly growth.\n"
        "  · Borrowing (mortgage, car loan, student loan): add a \"loan\" holding with "
        "principal, yearly rate and the monthly payment (or the term). The code charges "
        "the payment every month and subtracts what is still owed at the end — so do "
        "NOT also put that payment in the baseline or an event.\n"
        "  · Never use an event to add an end value or an investment balance.\n"
        "- Effects: \"once\" = one-off money; \"monthly_to\" = this option's own monthly "
        "money BECOMES this value from then on (a new salary after graduating, a new job, "
        "rent after moving) — use it whenever income or a cost is replaced; \"monthly\" = "
        "an ADDITIONAL change on top (a raise of X, an extra cost); \"shift\" = change of a "
        "0-10 score (-10..10). Use only the keys that apply.\n"
        "- An option where income stops (studying, quitting) has monthly 0 or minus its own "
        "costs — never \"-salary\": the salary simply is not in that option.\n"
        "- Every uncertain number is a param with a range [low, high] that a careful "
        "analyst would defend; probabilities are 0-1. Prefer a param over a bare number.\n"
        "- ALL money flows are PER MONTH (\"monthly\", \"monthly_to\", baselines): a "
        "$120k/year cost is 10,000 a month. Name params accordingly; never put a yearly "
        "figure into a monthly flow. INPUTS already give money per month.\n"
        "- Amounts are positive params; a reference \"-<param id>\" subtracts one. Costs "
        "(rent, tuition, mortgage, fees, living costs) are always referenced with a minus: "
        "\"monthly\": \"-monthly_rent\".\n"
        "- The person's stated numbers (INPUTS with stated=true) are facts: reuse them by "
        "their id as params, value=low=high=the stated value. INPUTS with value null "
        "must be estimated: give them a value and range.\n"
        "- 3-10 events in total, the ones that decide how each option turns out (the "
        "good and the bad). Use switch_to for giving up / falling back. A recovery or "
        "follow-up (a new job after losing one, getting better after falling ill) is an "
        "event with \"after\": the earlier event's id, and a window counted from that "
        "event — never an event that happens to everyone. Alternative outcomes of the "
        "same thing (finds a job / does not; promoted / not) share a \"group\": exactly one "
        "of them happens, their probabilities add up to 1.\n"
        "- An option that DELAYS something (a child in 2-3 years, buying later) still "
        "gets it later: model it as an event in that window, with its costs from then on "
        "— waiting is not the same as never.\n"
        "- Horizon: the payoff of most life choices comes AFTER the transition (a degree "
        "pays after graduation, a move after settling in). Choose horizon_months so it "
        "runs at least 3 years past the last event window; career, education, housing "
        "and family decisions usually need 60-120 months.\n"
        "- Score dimensions follow their \"better\" direction: for better=\"lower\" a "
        "higher level means a worse outcome (e.g. more stress).\n"
        "- Ground every number in the question, the world and common knowledge; do "
        "not make one option look good to be encouraging. REALISM & MARKET FRICTION: model "
        "realistic ramp-up lags, switching costs, retention decay, and fixed burn floors "
        "rather than idealized instant cliffs; when comparing 3-4 strategies from the same "
        "starting point, give each strategy distinct pricing/conversion/cost/risk mechanics "
        "so their trade-offs genuinely diverge across scenarios.\n"
        "- Currencies: every amount keeps the currency it is stated in; never convert by hand. A money "
        "param in another currency sets \"currency\", and each such currency needs ONE exchange-rate param "
        "{\"id\": \"fx_hkd\", \"kind\": \"fx\", \"currency\": \"HKD\", \"value\": <main-currency units per 1 HKD>, "
        "\"low\", \"high\"}; amounts are converted automatically — never reference fx params.\n"
        f"- Write labels and rationale in {language}.\n"
        "No prose."
    )


def monthly_inputs(inputs: List[Dict[str, Any]], lang: str) -> List[Dict[str, Any]]:
    """The engine runs per month. Annual money inputs (a $220k salary) are
    converted here, once, so the model never mixes a yearly figure into a
    monthly flow — a 12x error the model made otherwise."""
    out = []
    for i in inputs or []:
        j = dict(i)
        if j.get("unit") == "money_per_year":
            if j.get("value") is not None:
                j["value"] = float(j["value"]) / 12.0
            j["unit"] = "money_per_month"
            j["label"] = f"{j['label']}{'（月均）' if lang == 'zh' else ' (per month)'}"
            j["converted_from_year"] = True
        out.append(j)
    return out


def monthly_intake(intake: Dict[str, Any]) -> Dict[str, Any]:
    """The intake with annual money inputs (and what-ifs on them) per month."""
    lang = intake.get("lang") or "en"
    inputs = monthly_inputs(intake.get("inputs") or [], lang)
    yearly = {i["id"] for i in inputs if i.get("converted_from_year")}
    variants = []
    for v in intake.get("variants") or []:
        ch = {k: (float(x) / 12.0 if k in yearly else x) for k, x in (v.get("change") or {}).items()}
        variants.append({**v, "change": ch})
    return {**intake, "inputs": inputs, "variants": variants}


class ModelBuildError(RuntimeError):
    """The model could not produce a usable decision model twice in a row."""


def _ref1(v: Any, params: Dict[str, Any]) -> Any:
    if isinstance(v, str):
        s = v.strip()
        neg = s.startswith("-") and not _num(s)
        k = _sid(s[1:] if neg else s, "")
        if k in params:
            return ("-" + k) if neg else k
        return _num(s)
    return _num(v)


_TERM_RE = re.compile(r"([+-]?)\s*([A-Za-z_][A-Za-z0-9_]*|\d+(?:\.\d+)?)")


def _ref(v: Any, params: Dict[str, Any]) -> Any:
    """A reference is a param id, "-<param id>" (its negative — stated
    amounts are positive, costs subtract them), or a number; else None.
    Several terms — a list, or "-rent-living_cost" — become a list that the
    engine sums (one of them used to be silently dropped)."""
    if isinstance(v, list):
        terms = [t for t in (_ref(x, params) for x in v) if t is not None]
        flat = [x for t in terms for x in (t if isinstance(t, list) else [t])]
        return None if not flat else flat[0] if len(flat) == 1 else flat
    if isinstance(v, str) and not _num(v.strip()):
        s = v.strip()
        one = _ref1(s, params)
        if one is not None:
            return one
        terms = _TERM_RE.findall(s)
        if len(terms) >= 2 and "".join(sg + t for sg, t in terms).replace(" ", "") == s.replace(" ", ""):
            out = []
            for sign, tok in terms:
                r = _ref1(("-" if sign == "-" else "") + tok, params)
                if r is None:
                    return None                 # an unknown term: do not guess
                out.append(r)
            return out
        return None
    return _ref1(v, params)


def ref_pid(v: Any) -> Optional[str]:
    """The param id a reference points at (sign stripped), or None.
    For a list of terms: the first param."""
    if isinstance(v, list):
        return next((ref_pid(x) for x in v if isinstance(x, str)), None)
    if isinstance(v, str):
        return v[1:] if v.startswith("-") else v
    return None


def ref_pids(v: Any) -> List[str]:
    """Every param id a reference (or list of terms) points at."""
    if isinstance(v, list):
        return [p for x in v for p in ref_pids(x)]
    p = ref_pid(v)
    return [p] if p else []


def _merge_ref(a: Any, b: Any) -> Any:
    """Two baseline entries for the same option and field add up."""
    if a is None:
        return b
    if b is None:
        return a
    return (a if isinstance(a, list) else [a]) + (b if isinstance(b, list) else [b])


_KIND_BOUNDS = {"prob": (0.0, 1.0), "score": (0.0, 10.0), "ratio": (-10.0, 10.0),
                "days": (0.0, 18000.0), "weeks": (0.0, 2600.0), "months": (0.0, 600.0),
                "years": (0.0, 60.0), "count": (0.0, 1e6), "fx": (1e-6, 1e6)}


_NUM_TOKEN = re.compile(r"(?<![\d.])(\d[\d,]*(?:\.\d+)?)\s*(%|％|个百分点|percent|万|萬|亿|億)?")
_SCALE = {"万": 1e4, "萬": 1e4, "亿": 1e8, "億": 1e8}


def _numbers(text: str) -> List[float]:
    return [x for x, _ in _tokens(text)]


def _tokens(text: str) -> List[Tuple[float, bool]]:
    """Numbers in text with whether each is a percentage: (3.05, True);
    61万 → (610000, False)."""
    out = []
    for t, unit in _NUM_TOKEN.findall(text or ""):
        try:
            x = float(t.replace(",", "")) * _SCALE.get(unit, 1)
        except ValueError:
            continue
        out.append((round(x, 4), unit not in ("", *_SCALE)))
    return out


def _distinctive(x: float) -> bool:
    """A number specific enough to identify where it came from: not a year,
    not a small whole number (3, 6, 10 appear in every text)."""
    if x != x or x <= 0:
        return False
    if float(x).is_integer():
        return x >= 100 and not (1990 <= x <= 2100)
    return True


def _forms(kind: str, v: Any) -> set:
    """How a param value is written in text, as (number, is_percent): rates
    and probabilities as percentages (0.0305 → (3.05, True)), the rest as is."""
    if v is None:
        return set()
    v = abs(float(v))
    if kind == "fx":
        return {(round(v, 4), False)}
    if kind in ("prob", "ratio") or v < 1:
        return {(round(v * 100, 4), True)}
    return {(round(v, 4), False)}


def _sig_digits(x: float) -> int:
    """Significant digits, trailing zeros of whole numbers not counted:
    3.05 → 3, 24845 → 5, 5000 → 1, 0.8 → 1."""
    return len(f"{x:.4f}".rstrip("0").rstrip(".").replace(".", "").strip("0"))


def match_sources(kind: str, values, rationale: str, sources: List[Dict[str, Any]],
                  claimed: Optional[List[int]] = None) -> List[int]:
    """Which sources this param's number really comes from.

    claimed = the [n] the LLM wrote: kept only when that excerpt contains one
    of the param's numbers (value/low/high, or a number in its rationale) —
    the LLM over-cites. Without a claim, a source is linked when its excerpt
    contains the value itself or a rationale number with 3+ significant
    digits (3.05%, 24845 — not 0.8% or 5000, which are everywhere), or two
    rationale numbers; percentages only match percentages. Range ends alone
    never link; subjective scores never cite."""
    if not sources or kind == "score":
        return []
    lo_hi = set().union(*(_forms(kind, v) for v in values[1:])) if len(values) > 1 else set()
    value = _forms(kind, values[0])
    rat = {t for t in _tokens(rationale) if t[0] > 0 and not (float(t[0]).is_integer() and 1990 <= t[0] <= 2100)}
    by_n = {int(s["n"]): set(_tokens(s.get("excerpt") or "")) for s in sources}
    if claimed:
        loose = {x for x, _ in value | lo_hi | rat}
        unverifiable = {int(s["n"]) for s in sources if "excerpt" not in s}     # older sources: trust the claim
        return [n for n in claimed
                if n in unverifiable or (n in by_n and loose & {x for x, _ in by_n[n]})][:3]
    # the value itself needs 3+ significant digits; a number the rationale
    # quotes from a result (1.8%, 61万) needs 2+ — 0.8% or 5000 alone never link
    # a rationale number equal to the param's own range end ("1%-3.5%") is the
    # model restating its range, not a quote: it only counts as one of two
    strong = ({t for t in value if _distinctive(t[0]) and _sig_digits(t[0]) >= 3}
              | {t for t in rat - lo_hi if _distinctive(t[0]) and _sig_digits(t[0]) >= 2})
    weak = {t for t in rat if _distinctive(t[0])}
    hits = [n for n, toks in by_n.items() if strong & toks or len(weak & toks) >= 2]
    return hits[:3]


def _clean_params(raw: Any, inputs: List[Dict[str, Any]], sources: List[Dict[str, Any]],
                  base: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    """base = the model's main currency. A money param stated in another
    currency keeps it ("currency": "HKD"); an fx param says how much of the
    main currency one unit of its currency buys."""
    params: Dict[str, Dict[str, Any]] = {}
    for i, p in enumerate(raw if isinstance(raw, list) else []):
        if not isinstance(p, dict):
            continue
        pid = _sid(p.get("id") or p.get("label"), f"p{i + 1}")
        if pid in params:
            continue
        kind = str(p.get("kind") or "number").lower()
        if kind not in PARAM_KINDS:
            kind = "number"
        val = _num(p.get("value"))
        if val is None:
            continue
        lo, hi = _num(p.get("low")), _num(p.get("high"))
        b = _KIND_BOUNDS.get(kind)
        if b:
            val = max(b[0], min(b[1], val))
        lo = val if lo is None else min(lo, val)
        hi = val if hi is None else max(hi, val)
        if b:
            lo, hi = max(b[0], lo), min(b[1], hi)
        src = str(p.get("source") or "") + " " + str(p.get("rationale") or "")
        claimed = sorted({int(n) for n in re.findall(r"\[(\d+)\]", src) if 1 <= int(n) <= len(sources)})
        cites = match_sources(kind, (val, lo, hi), str(p.get("rationale") or ""), sources, claimed or None)
        params[pid] = {"id": pid, "label": _text(p.get("label") or pid, 60), "kind": kind,
                       "value": val, "low": lo, "high": hi,
                       "source_kind": "web" if cites else "model_estimate", "citations": cites,
                       "rationale": _text(p.get("rationale"), 200)}
        cur = norm_currency(p.get("currency")) if kind in ("money", "fx") else None
        if cur and cur != base:
            params[pid]["currency"] = cur
        if len(params) >= MAX_PARAMS:
            break
    # stated inputs are facts; unstated ones keep the model's estimate (labelled)
    for inp in inputs:
        kind = _UNIT_TO_KIND.get(inp.get("unit") or "number", "number")
        if inp.get("unit") == "money_per_year" and kind == "money":
            kind = "money"
        if inp.get("value") is not None and inp.get("stated"):
            v = float(inp["value"])
            prev = params.get(inp["id"]) or {}
            if kind == "number" and prev.get("kind") == "count" and float(v).is_integer():
                kind = "count"
            params[inp["id"]] = {"id": inp["id"], "label": inp["label"], "kind": kind,
                                 "value": v, "low": v, "high": v, "source_kind": "user",
                                 "citations": [], "rationale": "", "unit": inp.get("unit")}
            if inp.get("currency") and inp["currency"] != base:
                params[inp["id"]]["currency"] = inp["currency"]
        elif inp["id"] in params:
            params[inp["id"]]["source_kind"] = params[inp["id"]].get("source_kind") or "model_estimate"
            params[inp["id"]]["estimated_input"] = True
            params[inp["id"]]["unit"] = inp.get("unit")
            if kind in _DURATION_SCALE:
                params[inp["id"]]["kind"] = kind
    return params


def validate_model(obj: Dict[str, Any], intake: Dict[str, Any],
                   sources: Optional[List[Dict[str, Any]]] = None) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    """→ (model or None, problems). The model is only returned when every
    option has a baseline for every dimension and at least one event exists."""
    problems: List[str] = []
    if not isinstance(obj, dict):
        return None, ["not a JSON object"]
    sources = sources or []
    options = intake["options"]
    dims = intake["dimensions"]
    opt_ids = {o["id"] for o in options}
    dim_by = {d["id"]: d for d in dims}
    params = _clean_params(obj.get("params"), intake.get("inputs") or [], sources, intake.get("currency"))

    hm = _num(obj.get("horizon_months"))
    user_horizon = bool(intake.get("comparison_months") or intake.get("horizon_years"))
    if intake.get("horizon_years"):
        hm = intake["horizon_years"] * 12
    horizon = intake.get("comparison_months") or (int(max(12, min(120, round(hm)))) if hm else 60)
    if not user_horizon:
        # the payoff comes after the transition: look at least 3 years past the
        # latest event start, or events at the edge never count
        starts = []
        for e in obj.get("events") or []:
            w = e.get("window") if isinstance(e, dict) and isinstance(e.get("window"), list) else None
            x = _num(w[0]) if w else None
            if x is not None:
                starts.append(x)
        if starts and max(starts) + 36 > horizon:
            horizon = int(min(120, max(starts) + 36))

    baseline: Dict[str, Dict[str, Dict[str, Any]]] = {o: {} for o in opt_ids}
    for b in obj.get("baseline") or []:
        if not isinstance(b, dict):
            continue
        o, d = str(b.get("option") or ""), _sid(b.get("dimension"), "")
        if o not in opt_ids or d not in dim_by:
            continue
        if dim_by[d]["kind"] == "money":
            entry = {"monthly": _ref(b.get("monthly"), params), "upfront": _ref(b.get("upfront"), params)}
            prev = baseline[o].get(d)
            if prev:                          # a second entry for the same option adds (rent + living costs)
                entry = {k: _merge_ref(prev.get(k), entry.get(k)) for k in ("monthly", "upfront")}
        else:
            entry = {"level": _ref(b.get("level"), params)}
            if dim_by[d].get("fixed") and any(params[k]["low"] != params[k]["high"]
                                             for k in ref_pids(entry["level"])):
                problems.append(f"missing baseline: fixed measure {d} uses a variable input")
        baseline[o][d] = entry
    for o in opt_ids:
        for d, dm in dim_by.items():
            e = baseline[o].get(d)
            if e is None or all(v is None for v in e.values()):
                problems.append(f"missing baseline for option {o} / dimension {d}")

    sh = obj.get("shared") if isinstance(obj.get("shared"), dict) else {}
    shared = {"upfront": _ref(sh.get("upfront"), params), "monthly": _ref(sh.get("monthly"), params)}

    events = []
    seen = set()
    for i, e in enumerate(obj.get("events") or []):
        if not isinstance(e, dict):
            continue
        eid = _sid(e.get("id") or e.get("label"), f"e{i + 1}")
        if eid in seen:
            continue
        opt = str(e.get("option") or "all")
        if opt != "all" and opt not in opt_ids:
            problems.append(f"event {eid}: unknown option {opt}")
            continue
        prob = _ref(e.get("prob"), params)
        if prob is None:
            problems.append(f"event {eid}: prob must be a param id or a number")
            continue
        if isinstance(prob, float):
            prob = max(0.0, min(1.0, prob))
        w = e.get("window") if isinstance(e.get("window"), list) else [0, horizon]
        w0 = _num(w[0]) if len(w) > 0 else 0
        w1 = _num(w[1]) if len(w) > 1 else horizon
        w0 = max(0.0, min(float(horizon), w0 if w0 is not None else 0.0))
        w1 = max(w0, min(float(horizon), w1 if w1 is not None else float(horizon)))
        effs = []
        for ef in e.get("effects") or []:
            if not isinstance(ef, dict):
                continue
            d = _sid(ef.get("dimension"), "")
            if d not in dim_by:
                continue
            if dim_by[d]["kind"] == "money":
                ent = {"dimension": d, "once": _ref(ef.get("once"), params),
                       "monthly": _ref(ef.get("monthly"), params),
                       "monthly_to": _ref(ef.get("monthly_to"), params)}
                if ent["once"] is None and ent["monthly"] is None and ent["monthly_to"] is None:
                    continue
            else:
                sh = _ref(ef.get("shift"), params)
                if sh is None:
                    continue
                ent = {"dimension": d, "shift": sh}
            effs.append(ent)
        sw = e.get("switch_to")
        sw = str(sw) if sw in opt_ids and sw != opt else None
        if not effs and not sw:
            problems.append(f"event {eid}: no usable effects")
            continue
        # a follow-up of an EARLIER event (no cycles): only if that one happened,
        # its window counted from that event's month
        after = _sid(e.get("after"), "") if e.get("after") else None
        if after and after not in seen:
            problems.append(f"event {eid}: 'after' must name an earlier event — ignored")
            after = None
        group = _sid(e.get("group"), "") if e.get("group") else None
        seen.add(eid)
        events.append({"id": eid, "label": _text(e.get("label") or eid, 80), "option": opt,
                       "prob": prob, "window": [w0, w1], "effects": effs, "switch_to": sw, "after": after,
                       "group": group or None})
        if len(events) >= MAX_EVENTS:
            break
    if not events and not all(d["kind"] == "measure" and d.get("fixed") for d in dims):
        problems.append("no usable events")
    # "X happens with p" + "not-X happens with 1-p" drawn independently leaves
    # lives where both or neither happen (no job at all after the degree):
    # complements on the same path are one group of exclusive outcomes
    for b in events:
        pr = b["prob"]
        if isinstance(pr, list) and len(pr) == 2 and 1.0 in pr:
            neg = next((x for x in pr if isinstance(x, str) and x.startswith("-")), None)
            a = next((x for x in events if x is not b and x["prob"] == (neg or "")[1:]
                      and x["option"] == b["option"] and x.get("after") == b.get("after")), None) if neg else None
            if a and not (a.get("group") and b.get("group") and a["group"] != b["group"]):
                g = a.get("group") or b.get("group") or f"g_{a['id']}"
                a["group"] = b["group"] = g
                problems.append(f"events {a['id']} / {b['id']}: complementary outcomes — grouped so exactly one happens")

    money_dims =[d for d, dd in dim_by.items() if dd["kind"] == "money"]
    cash_return = _ref(obj.get("cash_return"), params) if money_dims else None
    if isinstance(cash_return, str) and cash_return.startswith("-"):
        cash_return = cash_return[1:]
    holdings, notes = _clean_holdings(obj.get("holdings"), params, opt_ids, money_dims, horizon,
                                      baseline, events, problems)
    for o, n in notes:
        problems.append(n)

    for md in money_dims:
        def _nz(v):
            return v is not None and (isinstance(v, (str, list)) or abs(v) > 1e-9)
        opt_cash = any(_nz(v) for o in opt_ids for v in (baseline[o].get(md) or {}).values())
        ev_cash = any(ef["dimension"] == md for e in events for ef in e["effects"])
        opt_cash = opt_cash or any(h["option"] != "all" and h["dimension"] == md for h in holdings)
        if not opt_cash and not ev_cash:
            problems.append(f"missing baseline: money dimension {md} has no option-specific cash flows "
                            "— every option's own income and costs must be modelled")
    if problems and (not events or any(p.startswith("missing baseline") for p in problems)):
        return None, problems
    # every param a model references must exist (refs were resolved above);
    # drop params nothing uses except the person's own inputs
    used = set()
    for o in baseline.values():
        for e in o.values():
            for v in e.values():
                used.update(ref_pids(v))
    for v in shared.values():
        used.update(ref_pids(v))
    for e in events:
        used.update(ref_pids(e["prob"]))
        for ef in e["effects"]:
            for k, v in ef.items():
                if k != "dimension":
                    used.update(ref_pids(v))
    for h in holdings:
        for k in _HOLDING_REFS:
            used.update(ref_pids(h.get(k)))
    if isinstance(cash_return, str):
        used.add(cash_return)
    input_ids = {i["id"] for i in intake.get("inputs") or []}
    try:
        from . import model_code as _mc
    except ImportError:
        import model_code as _mc  # type: ignore
    links, fx_problems = _mc.fx_links(params, intake.get("currency") or "USD", set(used) | input_ids)
    problems += fx_problems
    params = {k: v for k, v in params.items() if k in used or k in input_ids or k in links.values()}
    for k, v in params.items():
        v["used"] = k in used or k in links.values()

    model = {"template": "generic", "lang": intake.get("lang"), "currency": intake.get("currency") or "USD",
             "fx_links": links,
             "summary": intake.get("summary"), "horizon_months": horizon,
             "options": options, "dimensions": dims, "params": params,
             "comparison_mode": comparison_mode(intake),
             "shared": shared, "baseline": baseline, "events": events,
             "holdings": holdings, "cash_return": cash_return,
             "holding_problems": [p for p in problems if p.startswith("holding ")],
             "variants": intake.get("variants") or []}
    return model, problems


_HOLDING_REFS = ("value", "growth", "principal", "rate", "payment", "term_months")


def _drop_term(ref: Any, pid: str) -> Any:
    """The reference without the terms pointing at `pid`."""
    if isinstance(ref, list):
        rest = [x for x in ref if ref_pid(x) != pid]
        return None if not rest else rest[0] if len(rest) == 1 else rest
    return None if ref_pid(ref) == pid else ref


def _clean_holdings(raw: Any, params: Dict[str, Any], opt_ids: set, money_dims: List[str], horizon: int,
                    baseline: Dict[str, Dict[str, Dict[str, Any]]], events: List[Dict[str, Any]],
                    problems: List[str]) -> Tuple[List[Dict[str, Any]], List[Tuple[str, str]]]:
    """Assets and loans held at the horizon. Also removes a loan payment that
    the model ALSO put in a baseline or event (the engine charges it already)."""
    out: List[Dict[str, Any]] = []
    notes: List[Tuple[str, str]] = []
    if not money_dims:
        return out, notes
    seen = set()
    for i, h in enumerate(raw if isinstance(raw, list) else []):
        if not isinstance(h, dict):
            continue
        hid = _sid(h.get("id") or h.get("label"), f"h{i + 1}")
        if hid in seen:
            continue
        opt = str(h.get("option") or "all")
        if opt != "all" and opt not in opt_ids:
            problems.append(f"holding {hid}: unknown option {opt}")
            continue
        typ = str(h.get("type") or "").lower()
        typ = "loan" if typ in ("loan", "debt", "mortgage", "liability") else "asset" if typ in (
            "asset", "property", "investment", "stake") else ""
        refs = {k: _ref(h.get(k), params) for k in _HOLDING_REFS}
        for k, v in refs.items():          # amounts and rates are positive; growth may be negative
            if k != "growth" and isinstance(v, str) and v.startswith("-"):
                refs[k] = v[1:]
            elif k != "growth" and isinstance(v, float):
                refs[k] = abs(v)
        if typ == "asset" and refs["value"] is None:
            problems.append(f"holding {hid}: an asset needs a value")
            continue
        if typ == "loan" and refs["payment"] is None and refs["term_months"] is None:
            problems.append(f"holding {hid}: a loan needs a payment or a term")
            continue
        if not typ:
            problems.append(f"holding {hid}: type must be asset or loan")
            continue
        d = _sid(h.get("dimension"), "") if h.get("dimension") else money_dims[0]
        if d not in money_dims:
            d = money_dims[0]
        s = _num(h.get("start_month"))
        ent = {"id": hid, "label": _text(h.get("label") or hid, 60), "option": opt, "type": typ, "dimension": d,
               "start_month": max(0.0, min(float(horizon), s or 0.0))}
        if typ == "asset":
            ent.update(value=refs["value"], growth=refs["growth"] if refs["growth"] is not None else 0.0)
        else:
            ent.update(principal=refs["principal"], rate=refs["rate"] if refs["rate"] is not None else 0.0,
                       payment=refs["payment"], term_months=refs["term_months"], cash=bool(h.get("cash")))
            # the payment is charged by the engine — drop the same param from
            # this option's baseline / events so it is not paid twice
            pay = ref_pid(refs["payment"]) if isinstance(refs["payment"], str) else None
            if pay:
                for o in ([opt] if opt != "all" else list(opt_ids)):
                    e = baseline.get(o, {}).get(d) or {}
                    if pay in ref_pids(e.get("monthly")):
                        e["monthly"] = _drop_term(e.get("monthly"), pay)
                        notes.append((o, f"loan {hid}: its payment was also in baseline {o} — removed there"))
                for ev in events:
                    if ev["option"] not in (opt, "all") and opt != "all":
                        continue
                    for ef in ev["effects"]:
                        for k in ("monthly", "monthly_to"):
                            if ef.get("dimension") == d and pay in ref_pids(ef.get(k)):
                                ef[k] = _drop_term(ef.get(k), pay)
                                notes.append((opt, f"loan {hid}: its payment was also in event {ev['id']} — removed there"))
        seen.add(hid)
        out.append(ent)
        if len(out) >= 8:
            break
    # Price − down payment is arithmetic, not judgement: when a loan on a path
    # that buys exactly one asset has no principal, or borrows the FULL price
    # although a down payment is paid, the code sets it (the model kept
    # writing the full price even when told).
    def _v(ref):
        if isinstance(ref, list):
            xs = [_v(x) for x in ref]
            return None if any(x is None for x in xs) else sum(xs)
        if isinstance(ref, str):
            x = (params.get(ref.lstrip("-")) or {}).get("value")
            return None if x is None else (-x if ref.startswith("-") else x)
        return ref
    for h in list(out):
        if h["type"] != "loan":
            continue
        assets = [a for a in out if a["type"] == "asset" and a["option"] == h["option"]]
        up = ((baseline.get(h["option"]) or {}).get(h["dimension"]) or {}).get("upfront") if h["option"] != "all" else None
        down = -(_v(up) or 0.0) if up is not None else 0.0
        if len(assets) == 1 and down > 0:
            price = _v(assets[0]["value"])
            pr = _v(h["principal"]) if h["principal"] is not None else None
            if price and (pr is None or abs(pr - price) <= 0.02 * price):
                terms = [assets[0]["value"]] + (up if isinstance(up, list) else [up])
                h["principal"] = terms
                notes.append((h["option"], f"loan {h['id']}: principal set to price − down payment "
                                           f"({price:,.0f} − {down:,.0f})"))
        if h["principal"] is None:
            problems.append(f"holding {h['id']}: a loan needs a principal")
            out.remove(h)
    return out, notes


_COST_WORDS = re.compile(r"cost|rent|fee|tuition|expense|spend|mortgage|payment|price|bill|"
                         r"租|费|支出|开销|开支|月供|房贷|花销|花费|成本|学费|生活费", re.I)
_MONEY_UNITS = ("money", "money_per_month", "money_per_year")


def soft_check_items(model: Dict[str, Any], intake: Dict[str, Any]) -> List[Dict[str, str]]:
    """Deterministic checks the LLM keeps getting wrong, as {code, label, msg}.
    `msg` (English, with ids) goes back to the model in repair/review rounds;
    `code` + `label` let the report say it in the reader's language.
    A check that breaks on an unexpected model shape must never fail the run."""
    try:
        return _soft_check_items(model, intake)
    except Exception as e:  # noqa: BLE001
        import logging
        logging.getLogger(__name__).warning(f"soft checks skipped: {type(e).__name__}: {e}")
        return []


def _num_ref(ref: Any, params: Dict[str, Any]) -> Optional[float]:
    """A reference's value at the params' assumed values (lists add up)."""
    if isinstance(ref, list):
        vals = [_num_ref(x, params) for x in ref]
        return None if any(v is None for v in vals) else sum(vals)
    if isinstance(ref, str):
        v = (params.get(ref.lstrip("-")) or {}).get("value")
        return None if v is None else (-v if ref.startswith("-") else v)
    return float(ref) if isinstance(ref, (int, float)) else None


def _soft_check_items(model: Dict[str, Any], intake: Dict[str, Any]) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []

    def add(code: str, label: str, msg: str) -> None:
        out.append({"code": code, "label": label, "msg": msg})

    money = {d["id"] for d in model["dimensions"] if d["kind"] == "money"}
    if not money:
        return out
    used = {k for k, p in model["params"].items() if p.get("used")}
    for i in intake.get("inputs") or []:
        # every money number the intake singled out — stated or to be estimated —
        # has to move some option's money, or the model ignores what matters
        if i.get("unit") in _MONEY_UNITS and i["id"] not in used:
            shown = f" = {i['value']:g}" if i.get("value") is not None else ""
            who = "the person's stated number" if i.get("stated") else "the key number"
            add("unused_input", i["label"], f"{who} \"{i['label']}\" ({i['id']}{shown}) is never used — "
                f"it must enter the money of the option(s) it belongs to")
    flows = []                                   # (ref, where, kind) — one row per term

    def _terms(ref):
        return ref if isinstance(ref, list) else [ref]
    for o, dims in model["baseline"].items():
        for d, e in dims.items():
            if d in money:
                flows += [(t, f"baseline {o}.{k}", "base") for k in ("monthly", "upfront") for t in _terms(e.get(k))]
    for k in ("monthly", "upfront"):
        flows += [(t, f"shared.{k}", "base") for t in _terms((model.get("shared") or {}).get(k))]
    for e in model["events"]:
        for ef in e["effects"]:
            if ef["dimension"] in money:
                flows += [(t, f"event {e['id']}.{k}", k) for k in ("once", "monthly", "monthly_to")
                          for t in _terms(ef.get(k))]
    income_re = re.compile(r"saved|saving|省|结余|income|收入|salary|薪|wage|pay\b|工资", re.I)
    seen = set()
    for ref, where, kind in flows:
        if not isinstance(ref, str) or ref in seen:
            continue
        neg = ref.startswith("-")
        pid = ref[1:] if neg else ref
        p = model["params"].get(pid) or {}
        label = p.get("label", pid)
        text = f"{pid} {label}"
        is_income = bool(income_re.search(text))
        if not neg and p.get("value", 0) > 0 and _COST_WORDS.search(text) and not is_income:
            seen.add(ref)
            add("cost_as_income", label, f"\"{label}\" ({pid}) looks like a cost but adds money in {where}; "
                f"costs must subtract — reference it as \"-{pid}\"")
        elif neg and kind == "base" and is_income and p.get("value", 0) > 0:
            seen.add(ref)
            add("income_subtracted", label, f"{where} subtracts an income (\"{label}\"); an option without that "
                f"income simply leaves it out (monthly 0 or its own costs)")
    # a yearly figure used as a monthly flow (12x too big)
    year_re = re.compile(r"annual|yearly|per year|/yr|年薪|每年|年收入|年开销|年支出|全年", re.I)
    for ref, where, kind in flows:
        if kind in ("base", "monthly", "monthly_to") and isinstance(ref, str) and where.endswith(
                ("monthly", "monthly_to")):
            pid = ref.lstrip("-")
            p = model["params"].get(pid) or {}
            label = p.get("label", pid)
            if year_re.search(f"{pid} {label}") and not re.search(r"月|month", label, re.I):
                add("yearly_as_monthly", label, f"\"{label}\" ({pid}) is a yearly figure used as a MONTHLY flow "
                    f"in {where}; use a per-month param (divide by 12)")
    # a new salary ADDED on top of a path that already earns a salary
    salary_re = re.compile(r"salary|薪|工资", re.I)
    raise_re = re.compile(r"raise|bonus|increase|加薪|涨薪|奖金|增幅|上涨", re.I)

    def _is_salary(ref):
        if not isinstance(ref, str) or ref.startswith("-"):
            return False
        p = model["params"].get(ref) or {}
        t = f"{ref} {p.get('label', '')}"
        return p.get("value", 0) > 0 and bool(salary_re.search(t)) and not raise_re.search(t)
    for e in model["events"]:
        if e["option"] == "all":
            continue
        for d in money:
            base_m = ((model["baseline"].get(e["option"]) or {}).get(d) or {}).get("monthly")
            if not _is_salary(base_m):
                continue
            for ef in e["effects"]:
                if ef["dimension"] == d and _is_salary(ef.get("monthly")):
                    p = model["params"][ef["monthly"]]
                    add("salary_added", p.get("label", ""), f"event {e['id']} ADDS a salary (\"{p.get('label')}\") "
                        f"on top of the salary already in that option; if it replaces the old salary use \"monthly_to\"")
    # ── event effects that cannot mean what the model wants ──
    sh_m = set(ref_pids((model.get("shared") or {}).get("monthly")))
    H_ = float(model["horizon_months"])
    for e in model["events"]:
        opts = [o["id"] for o in model["options"]] if e["option"] == "all" else [e["option"]]
        for ef in e["effects"]:
            if ef["dimension"] not in money:
                continue
            if ef.get("monthly") is not None and ef.get("monthly_to") is not None:
                add("ambiguous_effect", e["label"], f"event {e['id']} has both \"monthly\" (adds on top) and "
                    f"\"monthly_to\" (replaces) — keep the one that is meant")
            flowing = set(sh_m)
            for o in opts:
                flowing |= {x for x in ref_pids(((model["baseline"].get(o) or {}).get(ef["dimension"]) or {})
                                                .get("monthly"))}
            for t in (ef.get("monthly") if isinstance(ef.get("monthly"), list) else [ef.get("monthly")]):
                if isinstance(t, str) and not t.startswith("-") and t in flowing:
                    p = model["params"].get(t) or {}
                    add("income_double", p.get("label", t), f"event {e['id']} adds \"{p.get('label', t)}\" ({t}) "
                        f"again on top of the same monthly flow — that counts it twice; a raise is the extra amount, "
                        f"a lost income is \"-{t}\"")
            mt = ef.get("monthly_to")
            # only when it tries to stop or reset an income that lives in shared
            # (a path with no income that later "becomes" a new salary is fine)
            def _sum(ref):
                tot = 0.0
                for t in (ref if isinstance(ref, list) else [ref]):
                    if isinstance(t, (int, float)):
                        tot += t
                    elif isinstance(t, str):
                        v = (model["params"].get(t.lstrip("-")) or {}).get("value") or 0.0
                        tot += -v if t.startswith("-") else v
                return tot
            # zero or negative ("-income_loss") also tries to take an income away
            resets = (mt is not None and _sum(mt) <= 0) or bool(set(ref_pids(mt)) & sh_m)
            def _own_income(o):
                ref = ((model["baseline"].get(o) or {}).get(ef["dimension"]) or {}).get("monthly")
                tot = 0.0
                for t in (ref if isinstance(ref, list) else [ref]):
                    if isinstance(t, (int, float)):
                        tot += t
                    elif isinstance(t, str):
                        v = (model["params"].get(t.lstrip("-")) or {}).get("value") or 0.0
                        tot += -v if t.startswith("-") else v
                return tot > 0
            # resetting an option's own flow only stops an income if that flow IS
            # an income; otherwise it does nothing (or cancels a cost like rent)
            if mt is not None and resets and sh_m and not all(_own_income(o) for o in opts):
                add("monthly_to_shared", e["label"], f"event {e['id']} uses \"monthly_to\", which replaces only the "
                    f"option's OWN monthly flow — but that option has none, the income is in \"shared\" and is not "
                    f"affected; to lose or change a shared income use \"monthly\" (e.g. \"-<income>\" or the raise)")
    for e in model["events"]:
        pv = _num_ref(e["prob"], model["params"])
        if (pv is not None and pv >= 0.99 and not e.get("after") and not e.get("group")
                and e["window"][1] - e["window"][0] >= 12
                and e["window"][0] < H_ - 1):
            add("certain_event", e["label"], f"event {e['id']} happens in every life at a random month — if it "
                f"follows another event (a new job after a job loss) give it \"after\": <that event id>; "
                f"otherwise it is not uncertain and belongs in the baseline")
    for msg in model.get("holding_problems") or []:
        add("holding_invalid", msg.split(":")[0].replace("holding ", ""), msg + " — the holding was dropped")
    # ── the ledger: holdings and returns ──
    H = float(model["horizon_months"])
    holdings = model.get("holdings") or []
    P = model["params"]

    def _pval(ref):
        if isinstance(ref, list):
            vals = [_pval(x) for x in ref]
            return None if any(v is None for v in vals) else sum(vals)
        if isinstance(ref, str):
            p = P.get(ref.lstrip("-")) or {}
            v = p.get("value")
            return (-v if ref.startswith("-") else v) if v is not None else None
        return ref

    def _held(oid, typ):
        return any(h["type"] == typ and h["option"] in (oid, "all") for h in holdings)

    for e in model["events"]:
        pv = _pval(e["prob"])
        if e["window"][0] >= H - 1 and pv is not None and pv >= 0.99 and any(
                ef["dimension"] in money and ef.get("once") is not None for ef in e["effects"]):
            add("terminal_event", e["label"], f"event {e['id']} adds a value at the very end with certainty — an "
                f"end value is not an event: use an \"asset\" holding (what is owned) or cash_return (returns on "
                f"money kept)")
    buy_re = re.compile(r"down ?payment|deposit|purchase|buy|首付|购房|买房|购车|买车|购买|房款|车款", re.I)
    loan_re = re.compile(r"mortgage|loan|月供|房贷|车贷|贷款|还款", re.I)
    for o, dims in model["baseline"].items():
        for d, e in dims.items():
            if d not in money:
                continue
            for up in (e.get("upfront") if isinstance(e.get("upfront"), list) else [e.get("upfront")]):
                if isinstance(up, str) and up.startswith("-") and not _held(o, "asset"):
                    p = P.get(up[1:]) or {}
                    if buy_re.search(f"{up[1:]} {p.get('label', '')}"):
                        add("asset_missing", p.get("label", up[1:]), f"option {o} pays \"{p.get('label')}\" to buy "
                            f"something but owns nothing at the end — add an \"asset\" holding at the full price")
    for ref, where, kind in flows:
        if not (isinstance(ref, str) and ref.startswith("-") and where.endswith(("monthly", "monthly_to"))):
            continue
        p = P.get(ref[1:]) or {}
        o = where.split()[1].split(".")[0] if where.startswith("baseline") else None
        if loan_re.search(f"{ref[1:]} {p.get('label', '')}") and o and not _held(o, "loan"):
            add("loan_missing", p.get("label", ref[1:]), f"\"{p.get('label')}\" is a loan payment in {where} but "
                f"no loan is held — add a \"loan\" holding (principal, rate, this payment) so what is still owed "
                f"at the end is subtracted")
    for h in holdings:
        if h["type"] != "loan":
            continue
        if not h.get("rate") or (_pval(h.get("rate")) or 0) <= 0:
            add("loan_no_rate", h["label"], f"loan {h['id']} has no interest rate — the balance left at the end "
                f"would be far too low; give a yearly rate param")
        assets = [a for a in holdings if a["type"] == "asset" and a["option"] == h["option"]]
        if len(assets) == 1 and h["option"] != "all":
            v, pr = _pval(assets[0]["value"]), _pval(h["principal"])
            up = -(_pval(((model["baseline"].get(h["option"]) or {}).get(h["dimension"]) or {}).get("upfront")) or 0)
            if v and pr and up > 0 and abs(v - up - pr) > 0.1 * v:
                add("loan_principal_mismatch", h["label"], f"price {v:,.0f} ≠ down payment {up:,.0f} + loan "
                    f"{pr:,.0f} on option {h['option']} — the loan principal should be the price minus the down payment")
    if H >= 24 and model.get("cash_return") is None:
        add("no_cash_return", "", "money kept earns nothing over the horizon — set cash_return to a yearly-return "
            "param (savings or investment return) so kept money compounds on every path")
    for i in intake.get("inputs") or []:
        if i.get("unit") == "ratio" and i["id"] not in used:
            add("unused_input", i["label"], f"the key rate \"{i['label']}\" ({i['id']}) is never used — a return "
                f"belongs in cash_return, a price change in an asset's growth, an interest rate in a loan")
    # a money result that never varies across lives is missing its uncertainty
    try:
        try:
            from . import generic_engine as ge
        except ImportError:
            import generic_engine as ge  # type: ignore
        r = ge.run_model(model, sims=300, with_flips=False, variants=[])
        for o in model["options"]:
            for d in money:
                x = r["per_option"][o["id"]]["dims"][d]
                if abs(x["p90"] - x["p10"]) <= max(1.0, abs(x["p50"]) * 1e-4):
                    add("money_fixed", o["label"], f"the money of \"{o['label']}\" is the same in every simulated "
                        f"life ({x['p50']:,.0f}) — a real uncertainty of that path is missing")
    except Exception:  # noqa: BLE001
        pass
    return out


def soft_checks(model: Dict[str, Any], intake: Dict[str, Any]) -> List[str]:
    """The check messages for the model (repair / review rounds)."""
    return [i["msg"] for i in soft_check_items(model, intake)]


PROBLEM_TEXT = {
    "confirmed_condition": ("模型没有遵守已确认的条件「{label}」",
                            "The model did not apply the confirmed condition \"{label}\""),
    "unused_input": ("你给的「{label}」没有被模型用上", "Your number \"{label}\" is not used by the model"),
    "cost_as_income": ("「{label}」像是一笔支出，却被算成了收入", "\"{label}\" looks like a cost but is counted as income"),
    "income_subtracted": ("「{label}」这笔收入被错误地扣除了", "The income \"{label}\" is wrongly subtracted"),
    "yearly_as_monthly": ("「{label}」是按年计的数字，却被当作每月金额使用",
                          "\"{label}\" is a yearly figure used as a monthly amount"),
    "salary_added": ("「{label}」在原有工资之外又加了一份，可能重复计算",
                     "\"{label}\" is added on top of the existing salary and may be double counted"),
    "money_fixed": ("「{label}」这条路的钱在所有模拟里都一样，缺少不确定性",
                    "The money on \"{label}\" is the same in every simulated life — an uncertainty is missing"),
    "terminal_event": ("「{label}」把期末价值当成了一件必然发生的事，期末资产应按持有资产计算",
                       "\"{label}\" adds an end value as a certain event instead of a held asset"),
    "asset_missing": ("付了「{label}」买东西，期末却没有算这份资产",
                      "\"{label}\" buys something, but nothing owned is counted at the end"),
    "loan_missing": ("「{label}」是还贷，但没有算期末还欠多少",
                     "\"{label}\" is a loan payment, but what is still owed at the end is not counted"),
    "loan_no_rate": ("贷款「{label}」没有利率，期末欠款会被低估",
                     "The loan \"{label}\" has no interest rate; what is owed at the end is understated"),
    "loan_principal_mismatch": ("贷款「{label}」的本金和「总价 − 首付」对不上",
                                "The loan \"{label}\" does not equal price minus down payment"),
    "no_cash_return": ("存下来的钱没有任何收益", "Money kept earns no return"),
    "ambiguous_effect": ("「{label}」同时写了“增加”和“变为”，含义不清",
                         "\"{label}\" both adds and replaces a monthly amount"),
    "income_double": ("「{label}」被重复计入了一次", "\"{label}\" is counted twice"),
    "monthly_to_shared": ("「{label}」想改变的收入在共同部分，改不到",
                          "\"{label}\" tries to replace an income that is shared and is not affected"),
    "holding_invalid": ("资产或贷款「{label}」信息不全，没有计入", "The holding \"{label}\" is incomplete and was left out"),
    "no_effect": ("「{label}」在模型里不起任何作用", "\"{label}\" has no effect in the model"),
    "income_lowers_money": ("收入「{label}」越高，净资产反而越低", "A higher income \"{label}\" lowers net worth"),
    "cost_raises_money": ("支出「{label}」越高，净资产反而越高", "A higher cost \"{label}\" raises net worth"),
    "counted_twice": ("「{label}」被重复计算了", "\"{label}\" is counted more than once"),
    "what_if_no_effect": ("你问的「{label}」在模型里没有起作用，这个问题没能回答",
                          "Your what-if \"{label}\" has no effect in the model, so it is not answered"),
    "threshold_no_effect": ("你问的「{label}」到什么程度会改变结论，模型里它不影响结果，这个问题没能回答",
                            "You asked from which \"{label}\" the answer changes, but it does not affect the result in the model"),
    "cash_negative": ("「{label}」这条路上钱会花光（现金变成负数），模型没有处理钱花光之后怎么办",
                      "On \"{label}\" the money runs out (cash below zero) and the model does not say what happens then"),
    "answer_binding": ("「{label}」未能按题目要求的口径计算", "\"{label}\" could not be computed as asked"),
    "wrong_unit": ("「{label}」的单位用错了：它是按年或一次性的金额，却被当成每月的金额",
                   "\"{label}\" is a yearly or one-off amount but is used as a monthly one"),
    "options_identical": ("所有选项的结果完全一样", "Every option gives the same result"),
    "money_from_nowhere": ("「{label}」一开始就多出一份没付钱的资产", "\"{label}\" starts with an asset nobody paid for"),
    "debt_not_on_ledger": ("负债「{label}」没有记进账本，期末欠款没算", "The debt \"{label}\" is not on the ledger"),
    "score_range": ("评分超出了 0–10", "Scores fall outside 0-10"),
    "event_undeclared": ("事件「{label}」没有说明", "The event \"{label}\" has no label"),
    "certain_event": ("「{label}」在每一遍人生里都会发生，可能漏了“在某事之后才发生”",
                      "\"{label}\" happens in every life — probably a follow-up missing its trigger"),
}


def problem_text(item: Dict[str, str], lang: str) -> str:
    zh, en = PROBLEM_TEXT.get(item.get("code"), ("{label}", "{label}"))
    return (zh if lang == "zh" else en).format(label=item.get("label", ""))


def _review_sys(lang: str) -> str:
    language = "Simplified Chinese" if lang == "zh" else "English"
    return (
        "You REVIEW a quantitative decision model before it is simulated. You get the "
        "question, the model (JSON) and a quick simulation of it. Find modelling "
        "mistakes and return the corrected model.\n"
        "CHECKLIST:\n"
        "1. Money: each option's money must include ALL of that option's own recurring "
        "income and costs (rent vs mortgage, salary vs none, rent saved by living with "
        "family, tuition…) — two options sharing one 'surplus' figure is almost always "
        "wrong. Money is net worth at the horizon = cash + holdings: an asset bought "
        "(home, car, stake) is an \"asset\" holding at full price with its growth; money "
        "borrowed is a \"loan\" holding (its payment is charged by the code — not also in "
        "the baseline); returns on money kept come from cash_return, never from events.\n"
        "2. A money or score result that is identical in the 10th and 90th percentile "
        "means a real uncertainty is missing (prices, returns, raises, job loss…): add it.\n"
        "3. Score levels (0-10) must be plausible for THIS person, with ranges that admit "
        "real doubt (usually at least ±1.5). Respect each dimension's better direction.\n"
        "4. Event probabilities and timing must be realistic; payoffs that happen after "
        "the decision period must fall inside the horizon.\n"
        "5. Keep the person's stated numbers exactly; keep option and dimension ids.\n"
        "6. Money that is the same under every option belongs in \"shared\"; option "
        "baselines carry only what differs. Two options whose money never differs "
        "probably miss each option's own costs.\n"
        "7. A new salary or a replaced cost is \"monthly_to\" (becomes), not \"monthly\" "
        "(adds on top) — adding a new salary on top of the old one double counts.\n"
        "8. A follow-up (re-employment after a job loss, recovery after an illness) must "
        "have \"after\": <that event id>; an event that happens to everyone with "
        "certainty at a random time is almost always a missing \"after\".\n"
        "Return ONLY this JSON object:\n"
        '{"changes": ["one line per fix"], "model": { same schema as the input model }}\n'
        "If nothing needs fixing, return the model unchanged with an empty changes list.\n"
        f"Write labels, rationale and changes in {language}. No prose."
    )


def to_raw(model: Dict[str, Any]) -> Dict[str, Any]:
    """Validated model → the LLM-facing schema (for the review round)."""
    params = [{k: p.get(k) for k in ("id", "label", "kind", "value", "low", "high", "rationale")}
              | {"source": "model estimate" if p.get("source_kind") != "web"
                 else " ".join(f"[{n}]" for n in p.get("citations") or [])}
              for p in model["params"].values()]
    baseline = []
    for o, dims in model["baseline"].items():
        for d, e in dims.items():
            baseline.append({"option": o, "dimension": d, **{k: v for k, v in e.items() if v is not None}})
    events = [{k: e.get(k) for k in ("id", "label", "option", "prob", "window", "effects", "switch_to", "after", "group")}
              for e in model["events"]]
    holdings = [{k: v for k, v in h.items() if v is not None and k != "dimension"} for h in model.get("holdings") or []]
    return {"horizon_months": model["horizon_months"], "params": params,
            "shared": {k: v for k, v in (model.get("shared") or {}).items() if v is not None},
            "baseline": baseline, "events": events,
            "cash_return": model.get("cash_return"), "holdings": holdings}


def _diagnostics(model: Dict[str, Any]) -> Dict[str, Any]:
    try:
        from . import generic_engine as ge
    except ImportError:
        import generic_engine as ge  # type: ignore
    r = ge.run_model(model, sims=1000, with_flips=False, variants=[])
    out = {}
    for o in model["options"]:
        po = r["per_option"][o["id"]]
        out[o["label"]] = {
            "best_overall_share": round(po["p_best"], 3),
            **{d["label"]: {k: round(po["dims"][d["id"]][k], 2) for k in ("p10", "p50", "p90")}
               for d in model["dimensions"]},
            "events_happen": {e["label"]: round(po["event_rates"][e["id"]], 3)
                              for e in model["events"] if e["id"] in po["event_rates"]},
        }
    return out


def review_model(question: str, intake: Dict[str, Any], model: Dict[str, Any],
                 complete_fn: CompleteFn, known: Optional[List[str]] = None) -> Tuple[Dict[str, Any], List[str]]:
    """One self-check round. Returns (model, changes); the original model when
    the review fails or produces something that does not validate."""
    lang = intake.get("lang") or "en"
    try:
        diag = _diagnostics(model)
        user = (f"Question:\n{question}\n\n"
                + (("KNOWN PROBLEMS found by code — these MUST be fixed in the JSON you return "
                    "(saying so in changes is not enough):\n- " + "\n- ".join(known) + "\n\n") if known else "")
                +
                f"OPTIONS: {json.dumps(intake['options'], ensure_ascii=False)}\n"
                f"DIMENSIONS: {json.dumps(intake['dimensions'], ensure_ascii=False)}\n"
                f"INPUTS: {json.dumps(intake.get('inputs') or [], ensure_ascii=False)}\n\n"
                f"MODEL:\n{json.dumps(to_raw(model), ensure_ascii=False)}\n\n"
                f"QUICK SIMULATION (1,000 lives, per option):\n{json.dumps(diag, ensure_ascii=False)}\n\n"
                "Output the JSON object.")
        obj = _parse(complete_fn(_review_sys(lang), user)) or {}
        raw = obj.get("model") if isinstance(obj.get("model"), dict) else None
        if not raw:
            return model, []
        fixed, problems = validate_model(raw, intake, model.get("sources") or [])
        if fixed is None:
            return model, []
        changes = [str(c)[:200] for c in obj.get("changes") or [] if str(c).strip()][:12]
        return fixed, changes
    except Exception:  # noqa: BLE001
        return model, []


def build_model(question: str, intake: Dict[str, Any], world: Optional[Dict[str, Any]] = None,
                complete_fn: Optional[CompleteFn] = None,
                search_fn: Optional[Callable[[str], Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Generic template: LLM drafts, code validates, one repair round. Raises
    ModelBuildError when no usable model comes back — a run about a model we
    could not build is worse than a clear failure."""
    lang = intake.get("lang") or "en"
    intake = monthly_intake(intake)          # the engine runs per month
    intake["answer_requests"] = answer_requests(
        question, intake.get("answer_requests"), intake["inputs"], intake.get("variants"), intake["options"])
    if intake.get("cash_plan"):
        try:
            from . import code_builder as cb
        except ImportError:
            import code_builder as cb  # type: ignore
        model = cb.build_cash_schedule(intake)
        if model is not None:
            return model
    if complete_fn is None:
        from ..llm_adapter import complete as _c  # type: ignore
        complete_fn = lambda s, u: _c(s, u, temperature=0.2, max_tokens=6000)  # noqa: E731
    sources, ev_text = gather_evidence(question, intake, search_fn, complete_fn)
    world_brief = ""
    if world:
        world_brief = json.dumps({"summary": world.get("summary"),
                                  "nodes": [f"{n.get('name')}: {n.get('role', '')}" for n in world.get("nodes", [])],
                                  "key_variables": world.get("key_variables"),
                                  "risks": world.get("risks")}, ensure_ascii=False)
    user = (f"Question:\n{question}\n\n"
            f"OPTIONS (use these ids):\n{json.dumps(intake['options'], ensure_ascii=False)}\n\n"
            f"DIMENSIONS (use these ids):\n{json.dumps(intake['dimensions'], ensure_ascii=False)}\n\n"
            f"INPUTS (the person's numbers):\n{json.dumps(intake.get('inputs') or [], ensure_ascii=False)}\n\n"
            f"Currency: {intake.get('currency') or 'USD'}\n"
            f"Horizon: {horizon_label(intake)}\n\n"
            f"Person-centred world:\n{world_brief}\n\n"
            + (f"Search results:\n{ev_text}\n\n" if ev_text else
               "No web search results — every source is \"model estimate\".\n\n")
            + "Output the JSON object.")
    # The model as CODE first (code_builder): any kind of question, tested by
    # behaviour, no schema to outgrow. The JSON schema below is the fallback
    # when no version of the code runs.
    code_fallback = None
    if use_code_model():
        try:
            from . import code_builder as cb
        except ImportError:
            import code_builder as cb  # type: ignore
        k = clamp_sim(intake.get("sim"))["models"]
        built: List[Dict[str, Any]] = []
        errors: List[str] = []
        if k == 1:
            try:
                built.append(cb.build_code_model(question, intake, world_brief, ev_text, sources, complete_fn))
            except cb.CodeBuildError as e:
                errors.append(str(e))
        else:
            # independent builds from the same evidence: how the model is set
            # up is itself uncertain, and one build's guesses must not decide
            from concurrent.futures import ThreadPoolExecutor

            def one(_):
                try:
                    return cb.build_code_model(question, intake, world_brief, ev_text, sources, complete_fn)
                except cb.CodeBuildError as e:
                    errors.append(str(e))
                    return None
            with ThreadPoolExecutor(max_workers=min(k, MAX_PARALLEL_MODEL_BUILDS)) as pool:
                built = [m for m in pool.map(one, range(k)) if m is not None]
        if built:
            # A confirmed condition belongs to every contributing model. When
            # none satisfy it, keep the diagnostic report instead of silently
            # picking a different premise.
            eligible = [m for m in built if not any(i["code"] == "confirmed_condition"
                                                    for i in m.get("open_problem_items") or [])]
            if eligible and len(eligible) < len(built):
                errors.extend(["confirmed user conditions were not met"] * (len(built) - len(eligible)))
                built = eligible
            m = pick_primary(built)
            m["searched"] = search_fn is not None
            if errors:
                logging.getLogger(__name__).warning(
                    "personal ensemble built %d/%d code models; failures: %s",
                    len(built), k, "; ".join(e[:200] for e in errors),
                )
                m["ensemble_errors"] = [e[:300] for e in errors]
            return m
        code_fallback = (errors[0] if errors else "no model")[:300]
    # Every model that validates is a candidate, scored by the code checks;
    # the best one wins (a later round can make a model worse).
    cands: List[Dict[str, Any]] = []          # {"model", "soft", "problems", "changes", "stage"}

    def add(m, probs, changes, stage):
        m["sources"] = sources
        c = {"model": m, "soft": soft_checks(m, intake), "problems": probs, "changes": changes, "stage": stage}
        cands.append(c)
        return c

    # 1) draft until it validates and the code checks pass (≤3 calls)
    last_problems: List[str] = []
    for attempt in range(3):
        try:
            obj = _parse(complete_fn(_model_sys(lang), user))
        except Exception as e:  # noqa: BLE001
            last_problems = [f"model call failed: {e}"]
            continue
        cand, probs = validate_model(obj or {}, intake, sources)
        if cand is None:
            last_problems = probs
            user += ("\n\nYour previous JSON could not be used: " + "; ".join(probs[:8])
                     + ". Fix these and output the full JSON object again.")
            continue
        c = add(cand, probs, [], f"draft {attempt + 1}")
        if not c["soft"]:
            break
        user += ("\n\nYour previous JSON has modelling errors: " + "; ".join(c["soft"][:8])
                 + ". Fix these and output the full JSON object again.")
    if not cands:
        raise ModelBuildError("could not build a usable decision model: " + "; ".join(last_problems[:6]))

    # 2) review the best draft against the checklist + what the code finds;
    #    a second review only if code-detectable problems remain
    best = min(cands, key=lambda c: len(c["soft"]))
    cur = best
    for i in range(2):
        reviewed, ch = review_model(question, intake, cur["model"], complete_fn, cur["soft"] or None)
        if reviewed is cur["model"]:
            break
        cur = add(reviewed, cur["problems"], cur["changes"] + ch, f"review {i + 1}")
        if not cur["soft"]:
            break
    # fewest problems wins; ties go to the later (reviewed) candidate
    win = min(reversed(cands), key=lambda c: len(c["soft"]))
    model = win["model"]
    if win["stage"].startswith("review"):
        model["draft_before_review"] = to_raw(best["model"])
    model["review_changes"] = list(dict.fromkeys(win["changes"]))[:12]
    model["open_problems"] = win["soft"]
    model["open_problem_items"] = soft_check_items(model, intake) if win["soft"] else []
    model["build_trace"] = [{"stage": c["stage"], "problems": len(c["soft"])} for c in cands]
    model["searched"] = search_fn is not None
    model["validation_notes"] = win["problems"]
    if intake["answer_requests"]:
        why = _lang_lbl(lang, "备用模型未能按要求计算这项指标。", "The fallback model could not compute the requested quantity.")
        model["answers"] = [{"q": r["q"], "how": "cannot", "why": why,
                             "request": r["id"], "request_kind": r["kind"]} for r in intake["answer_requests"]]
    if intake.get("zero_cash_return"):
        model["zero_cash_return"] = True
    if code_fallback:
        model["code_fallback"] = code_fallback
    return model


def _queries_sys(lang: str) -> str:
    return (
        "You plan WEB SEARCHES that find the real-world numbers a decision model needs. "
        "Given a personal decision, list 3-5 short search queries, each aimed at ONE number the "
        "model must estimate (a typical price, cost, rate, salary, probability, duration) for "
        "this person's place and situation. Not advice, not opinions — numbers. Write each query "
        "the way it is best searched: in Chinese for China-specific facts, else in English. "
        "Return ONLY {\"queries\": [\"...\"]}."
    )


def _plain(text: Any) -> str:
    """Search text as plain text: tags out, entities decoded, one line."""
    import html as _html
    return re.sub(r"\s+", " ", re.sub(r"<[^>]{0,400}>", " ", _html.unescape(str(text or "")))).strip()


def gather_evidence(question: str, intake: Dict[str, Any], search_fn, complete_fn,
                    max_sources: int = 10) -> Tuple[List[Dict[str, Any]], str]:
    """Targeted searches for the numbers the model has to estimate → (numbered
    sources, text for the model prompt). One summary search used to bring back
    nothing usable; now the LLM names 3-5 numbers to look up and they are
    searched in parallel. Never raises: no search, no sources."""
    if search_fn is None:
        return [], ""
    queries: List[str] = []
    try:
        brief = {"decision": intake.get("summary") or question,
                 "inputs_to_estimate": [i["label"] for i in intake.get("inputs") or [] if i.get("value") is None],
                 "inputs_given": [f"{i['label']}={i['value']}" for i in intake.get("inputs") or [] if i.get("value") is not None],
                 "options": [o["label"] for o in intake.get("options") or []]}
        obj = _parse(complete_fn(_queries_sys(intake.get("lang") or "en"),
                                 json.dumps(brief, ensure_ascii=False))) or {}
        queries = [str(q).strip()[:120] for q in obj.get("queries") or [] if str(q).strip()][:5]
    except Exception:  # noqa: BLE001
        queries = []
    if not queries:
        queries = [f"{intake.get('summary') or question} statistics"]
    from concurrent.futures import ThreadPoolExecutor

    def one(q):
        try:
            return q, (search_fn(q) or {})
        except Exception:  # noqa: BLE001
            return q, {}
    with ThreadPoolExecutor(max_workers=min(5, len(queries))) as pool:
        found = list(pool.map(one, queries))
    sources: List[Dict[str, Any]] = []
    lines: List[str] = []
    seen = set()
    for q, res in found:
        for r in (res.get("results") or [])[:3]:
            url = str(r.get("url") or "")
            if not url or url in seen or len(sources) >= max_sources:
                continue
            seen.add(url)
            n = len(sources) + 1
            excerpt = _plain(r.get("content"))[:600]
            raw_title = str(r.get("title") or "")
            title = _plain(raw_title)
            if "<table" in raw_title.lower() or not re.search(r"[A-Za-z一-鿿]{2}", title):
                title = url.split("/")[2] if "//" in url else url      # a page with no title sent its first table
            sources.append({"n": n, "title": title[:160], "url": url, "query": q, "excerpt": excerpt})
            lines.append(f"[{n}] ({q}) {title[:160]} — {url}\n    {excerpt}")
    return sources, "\n".join(lines)


def ensemble_size() -> int:
    """Independent model builds per run (LOKA_PERSONAL_ENSEMBLE, default 3).
    One build's guesses (a salary, which risks to model) flipped the
    conclusion between runs of the same question; several builds pooled make
    the structure's uncertainty part of the result."""
    import os
    try:
        lo, hi = SIM_BOUNDS["models"]
        default = DEFAULT_SIM["models"]
        return max(lo, min(hi, int(os.environ.get("LOKA_PERSONAL_ENSEMBLE", str(default)))))
    except ValueError:
        return DEFAULT_SIM["models"]


def pick_primary(models: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Choose the member for stories and breakdowns. Prefer a feasible cash
    path, then agreement with the pooled winner and fewer open problems."""
    if len(models) == 1:
        return models[0]
    try:
        from . import generic_engine as ge
    except ImportError:
        import generic_engine as ge  # type: ignore
    # net worth after 84 and after 96 months cannot be pooled: one horizon
    # for all (the median; the code reads life.months, so it follows)
    hs = sorted(m["horizon_months"] for m in models)
    for m in models:
        m["horizon_months"] = hs[len(hs) // 2]
    pre = ge.ensemble_preview(models, sims=800)
    order = sorted(range(len(models)), key=lambda i: (
        sum(x["code"] == "cash_negative" for x in models[i].get("open_problem_items") or []),
        pre["member_best"][i] != pre["best"], len(models[i].get("open_problem_items") or []),
        abs(pre["member_share"][i] - pre["share"]), i))
    primary = models[order[0]]
    primary["members"] = [models[i] for i in order[1:]]
    for m in primary["members"]:
        m.pop("sources", None)                 # shared with the primary
    return primary


def use_code_model() -> bool:
    """Code models unless LOKA_PERSONAL_CODE_MODEL=0 (the JSON schema builder)."""
    import os
    return os.environ.get("LOKA_PERSONAL_CODE_MODEL", "1") != "0"
