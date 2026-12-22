"""Compare like observations, conservatively collapsing mirrors and shared attribution."""
from collections import defaultdict
from difflib import SequenceMatcher
import re
from statistics import median
from urllib.parse import urlsplit

from .v2_metrics import number


RATES = {
    "conversion": r"转化率|conversion rate",
    "retention": r"留存率|retention rate",
    "survival": r"存活率|生存率|survival rate",
    "renewal": r"续费率|renewal rate",
    "churn": r"流失率|churn rate",
    "pass": r"通过率|pass rate",
}
_UNCERTAIN = re.compile(
    r"预计|预测|假设|计划|目标|同比|环比|至少|不超过|高达|超过|以上|以下|至多|最高|最低|起价|促销|起售|超\s*\d|"
    r"projected|forecast|expected|estimated to|at least|up to|more than|less than|starting at|starts? at|"
    r"\d\s*[%$¥]?\s*[-~–至]\s*[$¥]?\d+\s*%|percentage points|个百分点", re.I)


def _norm(text):
    return re.sub(r"[\W_]+", "", str(text or "").casefold())


def _publisher(url):
    # This is a conservative host-family heuristic, not proof of editorial independence.
    parts = (urlsplit(url).hostname or "").split(".")
    size = 3 if len(parts) > 2 and len(parts[-1]) == 2 and parts[-2] in (
        "co", "com", "net", "ac", "org", "edu", "go", "gov", "ne") else 2
    return ".".join(parts[-size:])


def _similar(a, b):
    if a["publisher"] == b["publisher"]:
        return True
    if a.get("origin") and _norm(a["origin"]) == _norm(b.get("origin")):
        return True
    left, right = (_norm(r["quote"]) for r in (a, b))
    return (left == right or min(len(left), len(right)) >= 18 and
            (left in right or right in left or SequenceMatcher(None, left, right).ratio() >= .90))


def price_unit(spec):
    metric = spec.get("metric") or {}
    text = str(spec.get("requested_metric") or spec.get("question") or "")
    unit = ("hour" if re.search(r"时薪|每小时|hourly|per hour|/hour", text, re.I)
            else "month" if re.search(r"月费|月租|每月|monthly|per month|/month", text, re.I)
            else "item")
    return f"{metric.get('currency')}/{unit}"


def _months(raw):
    m = re.fullmatch(r"(\d{1,3})([my])", str(raw))
    return int(m[1]) * (12 if m[2] == "y" else 1) if m else 0


def window(raw):
    """Day-based cohorts and calendar-month cohorts have distinct denominators."""
    m = re.fullmatch(r"(\d{1,3})([dw])", str(raw))
    if m:
        return "days", int(m[1]) * (7 if m[2] == "w" else 1)
    return "months", _months(raw)


def periods(text):
    spans = re.findall(r"(?<!\d)(\d+)\s*[- ]?\s*(个月|月|年|天|日|周|days?\b|weeks?\b|months?\b|years?\b)", text, re.I)
    units = {"个月": "m", "月": "m", "年": "y", "天": "d", "日": "d", "周": "w"}
    return [window(n + units.get(unit, unit[0].lower())) for n, unit in spans if len(n) <= 3]


def benchmark(spec):
    """Only stationary, single-population questions can use public levels as a forecast."""
    metric = spec.get("metric") or {}
    target = metric.get("target")
    subject = str(spec.get("target") or "").strip()
    event = str(spec.get("event") or "").strip()
    unit, length = window(metric.get("horizon"))
    if (spec.get("plans") or not 2 <= len(_norm(subject)) <= 80
            or not 1 <= length <= (12 if unit == "months" else 366)
            or spec.get("shock_magnitude") is not None or spec.get("has_doc_grounding")):
        return
    if event and not re.fullmatch(
            r"维持现状|条件不变|保持不变|现状延续|按历史水平|基准情景|无变化|维持当前趋势|延续当前趋势|"
            r"其他条件不变|保持现状|status quo|unchanged|business as usual|no change|current trends continue",
            event, re.I):
        return
    if sum(bool(re.search(pattern, str(spec.get("requested_metric") or ""), re.I))
           for pattern in RATES.values()) > 1:
        return
    if target in RATES and metric.get("kind") == "probability":
        return target
    if target == "unit_price" and metric.get("currency") in ("USD", "CNY"):
        return target


def matches(row, spec, countries):
    target = benchmark(spec)
    if not target or row["role"] != "context":
        return False
    quote = row["quote"]
    raw = quote + " " + row["title"]
    subject = _norm(spec["target"])
    if subject not in _norm(raw) or _UNCERTAIN.search(quote):
        return False
    if countries and not all(_norm(country) in _norm(raw) for country in countries):
        return False
    if target == "unit_price":
        return (row["unit"] == price_unit(spec) and row["value"] > 0
                and len(re.findall(r"[$¥]\s*\d|\d\s*(?:美元|元|USD|CNY)", quote, re.I)) <= 1
                and not re.search(r"trial|promotion|discount|per seat|per user|/user|/seat|每人|按年|年付|首月|试用", quote, re.I))
    # A percentage must have an observation year and an explicit matching cohort window.
    horizon = window(spec["metric"]["horizon"])
    return bool(row["unit"] == "%" and row["as_of"] and periods(quote) == [horizon]
                and sum(bool(re.search(pattern, quote, re.I)) for pattern in RATES.values()) == 1
                and re.search(RATES[target], quote, re.I)
                and len(re.findall(r"\d+(?:\.\d+)?\s*%", quote)) == 1)


def compare(rows, spec, countries):
    """Attach evidence quality before any solver sees a record. Do not cherry-pick agreeing pairs."""
    groups = defaultdict(list)
    for row in rows:
        row["publisher"] = _publisher(row["source"])
        row["benchmark"] = benchmark(spec) if matches(row, spec, countries) else ""
        # Match exact population and vintage. A subscription and a per-seat fee
        # or a different plan cannot corroborate one another.
        key = (row["role"], row["plan_id"], row["unit"], row["as_of"],
               _norm(row["scope_zh"]), row["benchmark"] or row["plan_id"] or _norm(row["metric_zh"]))
        groups[key].append(row)
    checks = []
    for group in groups.values():
        independent = []
        for row in group:
            if not any(_similar(row, other) for other in independent):
                independent.append(row)
        values = [r["value"] for r in group]
        center = median(values)
        span = max(values) - min(values)
        # These are disagreement gates, not confidence intervals.
        tolerance = min(5, center * .25) if group[0]["unit"] == "%" else center * .20
        if span > tolerance + 1e-9:
            state = "conflict"
        elif len(independent) >= 2:
            state = "corroborated"
        else:
            state = "single"
        ids = [r["id"] for r in independent]
        for row in group:
            row.update(check=state, peer_ids=ids)
            if state == "conflict" or row["id"] not in ids:
                row["eligible"] = False
            if row["benchmark"] and state == "corroborated" and row["id"] in ids:
                row["eligible"] = True
        checks.append(dict(status=state, ids=[r["id"] for r in group],
                           distinct_ids=ids, spread=round(span, 6), unit=group[0]["unit"]))
    # An illustrative offer remains one real listing per plan. Prefer corroborated examples.
    plans = set()
    for row in sorted(rows, key=lambda r: r["check"] != "corroborated"):
        if row["role"] == "unit_price" and row["eligible"]:
            if row["plan_id"] in plans:
                row["eligible"] = False
            plans.add(row["plan_id"])
    return checks


def compatible_observations(spec):
    """Recheck the exact group, matching IDs and domain families before a direct estimate."""
    bundle = spec.get("baseline_anchors") or {}
    if bundle.get("status") != "ok" or bundle.get("error_count") or not benchmark(spec):
        return []
    rows = [dict(r) for r in bundle.get("anchors", []) if isinstance(r, dict) and r.get("benchmark")]
    if (not rows or any(not re.fullmatch(r"S\d{1,4}", str(r.get("id"))) for r in rows)
            or len({r.get("id") for r in rows}) != len(rows)):
        return []
    from .v2_evidence import _source, _supported
    for row in rows:
        if (row.get("verified") is not True or not isinstance(row.get("source"), str)
                or not _source(row["source"]) or row.get("check") not in ("single", "corroborated")
                or number(row.get("value")) is None or not isinstance(row["value"], (float, int))
                or not all(isinstance(row.get(k), str) for k in
                           ("title", "quote", "as_of", "unit", "scope_zh", "metric_zh", "role", "plan_id"))
                or not matches(row, spec, bundle.get("countries") or [])
                or not _supported(row["quote"], row["role"], row["value"], row["unit"])):
            return []
    checks = compare(rows, spec, bundle.get("countries") or [])
    if any(check["status"] == "conflict" for check in checks):
        return []
    if len(checks) != 1:
        # Identical prices across multiple labels are still just an illustration.
        if benchmark(spec) == "unit_price" and len({r["value"] for r in rows}) == 1:
            return rows[:1]
        return []
    return [r for r in rows if r["id"] in checks[0]["distinct_ids"]]
