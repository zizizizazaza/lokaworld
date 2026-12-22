"""Bind V2 questions to explicit options, units and evidence before choosing a solver.

The scenario model can identify options. It cannot supply missing financial inputs.
Cash inputs refer to the stated horizon, or use monthly_cashflows for a schedule.
"""
from __future__ import annotations

import hashlib
import math
import re

from .horizon_utils import normalize_horizon

# Shared vocabulary for routing, historical counts and public-source validation.
# The event is the numerator, never inferred from an unrelated ratio.
RATE_EVENTS = {
    "conversion": ("转化", "converted"),
    "retention": ("留存", "retained"),
    "churn": ("流失", "churned"),
    "pass": ("通过", "passed"),
    "renewal": ("续费", "renewed"),
    "survival": ("存活", "survived"),
    "completion": ("完成", "completed"),
    "refund": ("退款", "refunded"),
    "return": ("退货", "returned"),
    "approval": ("获批", "approved"),
    "admission": ("录取", "admitted"),
    "repurchase": ("复购", "repurchased"),
    "attendance": ("出勤", "attended"),
    "success": ("成功", "succeeded"),
    "cancellation": ("取消", "cancelled"),
    "activation": ("激活", "activated"),
    "registration": ("注册", "registered"),
    "resignation": ("离职", "resigned"),
    "repeat_visit": ("复诊", "returned for follow-up"),
}
RATE_LABELS = {key: cn + "率" for key, (cn, _) in RATE_EVENTS.items()}
RATES = {key: label + "|" + key + " rate" for key, label in RATE_LABELS.items()}
RATES["survival"] += "|生存率"
RATES["return"] = r"退货率|(?:product|merchandise|order) return rate"
RATES["repeat_visit"] = r"复诊率|follow[- ]up rate"

# Monthly flows only. Stocks, cumulative totals, percentage changes and
# monetary series must never be interpreted as counts.
COUNT_METRICS = {
    "orders": ("月订单量", "Monthly orders", r"(?:每|单)?月订单(?:量|数)|monthly (?:order count|orders)"),
    "visits": ("月访问量", "Monthly visits", r"(?:每|单)?月访问(?:量|次数)|monthly visits"),
    "users": ("月新增用户数", "Monthly new users", r"(?:每|单)?月新增用户(?:数|量)?|monthly new users"),
    "applications": ("月申请量", "Monthly applications", r"(?:每|单)?月申请(?:量|数)|monthly applications"),
    "units": ("月销量", "Monthly units sold", r"(?:每|单)?月销量|monthly units sold"),
}


def number(raw):
    if isinstance(raw, bool):
        return None
    try:
        x = float(raw)
    except (ValueError, TypeError, OverflowError):
        return None
    return x if math.isfinite(x) and abs(x) < 1e18 else None


def plan_id(label):
    normalized = " ".join(str(label).casefold().split())
    return "plan_" + hashlib.sha256(normalized.encode()).hexdigest()[:16]


def options(entries):
    """Stable IDs and all-or-nothing financial inputs. Preserve legitimate zeroes."""
    out = {}
    for raw in entries:
        obj = raw if isinstance(raw, dict) else {"label": raw}
        label = str(obj.get("label") or obj.get("name") or obj.get("value") or "").strip()
        if not label:
            continue
        pid = plan_id(label)
        row = out.setdefault(pid, {"id": pid, "label": label})
        if "sales" in obj:
            sales = obj["sales"] if isinstance(obj["sales"], dict) else {}
            row["sales"] = {k: sales[k] for k in ("horizon", "comparable", "as_of", "trials", "paid",
                            "opportunities", "capacity", "unit_contribution", "fixed_cost", "order_threshold",
                            "unit_price", "channel", "acquisition_cost", "fulfillment_cost", "other_variable_cost",
                            "paid_receipts", "acquisition_spend", "delivery_spend", "other_spend") if k in sales}
        if isinstance(obj.get("cohort"), dict):
            row["cohort"] = {k: obj["cohort"][k] for k in ("metric", "trials", "successes", "horizon", "period")
                             if k in obj["cohort"]}
        for key in ("base_return", "cost", "risk", "conversion", "monthly_cashflows", "currency"):
            if key in obj:
                row[key] = obj[key]
    return list(out.values())


def extract_plans(question, scope, slots):
    slots = slots or {}
    entries = []
    for keys in (("planA", "plan_a", "optionA", "option_a"), ("planB", "plan_b", "optionB", "option_b", "pathB")):
        entries.append(next((slots[k] for k in keys if slots.get(k)), ""))
    if not entries[0] and entries[1]:
        entries[0] = slots.get("target")
    for key in ("plans", "extraPlans", "extra_plans"):
        if isinstance(slots.get(key), list):
            entries.extend(slots[key])
    plans = options(entries)
    if len(plans) >= 2:
        return plans

    target = str(slots.get("target") or "").strip()
    text = target or question
    if not target:
        # Strip composer framing, retaining spaces in e.g. "SMB custom".
        text = re.split(r"\bpredict\s+|预测|[：:]", text, flags=re.I)[-1]
        text = re.split(r"\s+on\s+|的(?:胜率|正现金流|利润)|[，；;]", text, flags=re.I)[0]
    is_choice = scope in ("personal", "org") or re.search(
        r"胜率|哪(?:个|一|种)|\b(?:win|choose|options?|plans?)\b", str(slots.get("metric") or question), re.I)
    separators = r"\s+vs\.?\s+|还是|对比|\s+versus\s+"
    if is_choice:
        separators += r"|、|或(?:者)?|\s+or\s+"
        if "、" in text or "胜率" in str(slots.get("metric")):
            separators += r"|与"
        if re.search(r",\s*(?:or|and)\s+", text, re.I):
            separators += r"|,\s*(?:(?:or|and)\s+)?(?!\d)"
    parts = [s.strip(" ，,。？?!.") for s in re.split(separators, text, flags=re.I)]
    return options(parts) if len(parts) > 1 else plans


def constraints(question, slots, horizon):
    event = str(slots.get("event") or question)
    result = {}
    weekly = re.search(
        r"(?:每周|每星期)\s*(?:兼职|投入|有|可投入)?\s*(\d+(?:\.\d+)?)\s*(?:小时|h)"
        r"|(\d+(?:\.\d+)?)\s*(?:小时|hours?|hrs?|h)\s*(?:/|每|per|a)\s*(?:周|week|wk|w)", event, re.I)
    hours = number(slots.get("weekly_hours"))
    if weekly and hours is None:
        hours = number(weekly[1] or weekly[2])
    if hours is not None and 0 <= hours <= 168:
        compact = normalize_horizon(horizon)
        periods = {"y": 52, "m": 52 / 12, "w": 1, "d": 1 / 7}
        result.update(weekly_hours=hours, total_hours=round(hours * int(compact[:-1]) * periods[compact[-1]], 2))
    budget = number(slots.get("budget"))
    currency = str(slots.get("currency") or "").upper()
    # A product price or a market target is not a spending limit.
    if budget is None and re.search(r"预算|拿出|资金|副业|budget|\bput\b|side (?:business|hustle)|invest\b", event, re.I):
        matches = re.findall(r"([$¥￥]|USD|CNY)\s*(\d+(?:,\d{3})*(?:\.\d+)?)\s*([kK万]?)", event, re.I)
        if len(matches) == 2:
            tagged = re.findall(r"(?:广告预算|投放预算|ad budget|ad spend)\s*[:：为]?\s*([$¥￥]|USD|CNY)\s*(\d+(?:,\d{3})*(?:\.\d+)?)\s*([kK万]?)", event, re.I)
            if len(tagged) == 1 and re.search(r"投放前单笔贡献|获客前每单贡献|contribution before ads", event, re.I):
                matches = tagged
        if len(matches) == 1:
            prefix, raw, scale = matches[0]
            budget = number(raw.replace(",", ""))
            if budget is not None:
                budget *= {"k": 1000, "万": 10000}.get(scale.lower(), 1)
            currency = "USD" if prefix.upper() in ("USD", "$") else "CNY"
        else:
            match = re.search(r"(?:预算|资金|拿出)\s*(\d+(?:\.\d+)?)\s*(万?)\s*(美元|元|人民币)", event)
            if match and number(match[1]) is not None:
                budget = float(match[1]) * (10000 if match[2] else 1)
                currency = "USD" if match[3] == "美元" else "CNY"
    if budget is not None and budget >= 0:
        result["budget"] = budget
    if currency:
        result["currency"] = currency
    if currency == "USD":
        contribution = re.findall(r"(?:投放前单笔贡献|获客前每单贡献|contribution before ads)\s*[:：为]?\s*(?:USD|\$)\s*(\d+(?:\.\d{1,2})?)(?![\d.,kK万~-])", event, re.I)
        if len(contribution) == 1 and 0 < (number(contribution[0]) or 0) <= 1e8:
            result["pre_ad_contribution"] = float(contribution[0])
    return result


def metric_for(spec):
    """Classify the requested outcome, not the event that triggered the question."""
    declared = spec.get("metric") if isinstance(spec.get("metric"), dict) else {}
    plans = spec.get("plans") or []
    label = str(spec.get("requested_metric") or spec.get("primary_metric_label")
                or declared.get("label_en") or declared.get("label_zh") or "").strip()
    text = label or str(spec.get("question") or "")
    currency = (spec.get("constraints") or {}).get("currency") or spec.get("currency")
    horizon = str(spec.get("time_horizon") or "")
    if re.search(r"\$|美元|(?<![a-z])USD(?![a-z])", label, re.I):
        currency = "USD"
    elif re.search(r"人民币|[¥￥]|(?<![a-z])CNY(?![a-z])|(?<![美欧日澳加港新])元", label, re.I):
        currency = "CNY"
    currencies = {str(p.get("currency")).upper() for p in plans if isinstance(p, dict) and p.get("currency")}
    if not currency and len(currencies) == 1:
        currency = next(iter(currencies))

    def has(pattern):
        return re.search(pattern, text, re.I)

    count_unit = next((key for key, (_, _, pattern) in COUNT_METRICS.items() if re.fullmatch(pattern, label, re.I)), None)
    target = "unknown"
    monthly = bool(has(r"单月|当月|末月|每月|月度|monthly|per month|final month|month \d+ alone"))
    delta = bool(has(r"变化|变动|提高|提升|下降|降低|降幅|增幅|差值|增长|百分点|\b(?:change|delta|increase|decrease|percentage points?)\b"))
    financial = bool(currency or any(isinstance(p, dict) and "base_return" in p for p in plans)
                     or re.search(r"净收|利润|副业|创业|现金流|投资|net return|profit|business|side hustle|cash\s*flow",
                                  f"{text} {spec.get('question', '')}", re.I))
    if has(r"胜率|概率|存活率|生存率|win[ -]?rate|probability|survival rate|正现金流|positive cash\s*flow") and delta:
        kind, target = "change_pct", "probability_change"
        unit = "pp" if has(r"百分点|percentage points?") else "%"
        zh, en = ("存活率变化", "Change in survival rate") if has(r"存活率|生存率|survival") else ("概率变化", "Change in probability")
        if has(r"存活率|生存率|survival"):
            target = "survival"
    elif has(r"正现金流|现金流(?:为正|转正)|positive (?:cumulative )?(?:net )?cash\s*flow|cash\s*flow positive|盈利概率|probability of profit"):
        kind, unit, target = "probability", "%", "monthly_positive" if monthly else "positive"
        zh, en = ("月度净现金流为正的概率", "Positive monthly net cash flow probability") if monthly else (
            "累计净现金流为正的概率", "Positive cumulative net cash flow probability")
    elif has(r"存活率|生存率|survival"):
        kind = "change_pct" if has(r"变化|change|下降|增幅") else "probability"
        unit, target = "%", "survival"
        zh, en = ("存活率变化", "Change in survival rate") if kind == "change_pct" else ("存活率", "Survival rate")
    elif has(r"胜率|排名第一|谁赢|谁主沉浮|win[ -]?rate|rank(?:ing)? first|most profitable|\bwins?\b") or (
            plans and spec.get("scope") == "org" and "requested_metric" not in spec):
        if financial and not monthly and not delta:
            kind, unit, target = "rank_probability", "%", "rank"
            zh, en = "净收益排名第一的概率", "Probability of highest net return"
        else:
            kind, unit, target = "probability", "%", "event"
            zh, en = "获胜概率", "Probability of winning"
    elif not delta and any(has(pattern) for pattern in RATES.values()):
        kind, unit = "probability", "%"
        target = next(key for key, pattern in RATES.items() if has(pattern))
        zh, en = RATE_LABELS[target], "Follow-up rate" if target == "repeat_visit" else target.title() + " rate"
    elif has(r"概率|几率|可能性|成功率|probability|odds|likelihood|chance"):
        kind, unit = "probability", "%"
        zh, en = "目标达成概率", "Probability of reaching the target"
    elif has(r"回本|多久|几个月|时长|how (?:long|many months)|payback|months to|duration"):
        kind, unit = "duration", "months"
        target = "payback" if has(r"回本|payback|break.?even") else "unknown"
        zh, en = ("回本时间", "Payback period") if target == "payback" else ("所需时长", "Time required")
    elif has(r"评分|分数|score"):
        kind, unit = "score", "pt"
        zh, en = "评分", "Score"
    elif has(r"百分比|增幅|降幅|增长率|percentage|pct|%|产出变化|价格变化|时薪变化|(?:price|output|wage) change|change in (?:price|output|wage)"):
        kind, unit = "change_pct", "%"
        target = "price" if has(r"价格|工资|时薪|price|pay|wage") else "output" if has(r"产出|output|production") else "unknown"
        zh, en = "相对基准的变化", "Change vs baseline"
    elif count_unit:
        kind, unit, target = "count", count_unit + "/month", "monthly_count"
        zh, en, _ = COUNT_METRICS[count_unit]
    elif not delta and has(r"单价|价格|售价|时薪|月租|月费|\bprice\b|hourly rate|monthly fee"):
        kind, unit, target = "amount", str(currency or ""), "unit_price"
        zh, en = "参考单价", "Reference price"
    elif has(r"现金流|净收|盈利|利润|金额|价格|时薪|工资|收入|美元|人民币|cash\s*flow|net return|earn|profit|price|pay|wage|income|revenue|USD|CNY|\$"):
        kind, unit = "amount", str(currency or "")
        if not monthly and not delta and has(r"净现金流|净收益|利润|net (?:cash|return|income)|profit|cumulative cash\s*flow"):
            target = "net"
        zh, en = ("累计净收益", "Cumulative net return") if target == "net" else ("金额", "Amount")
    else:
        kind, unit = "qualitative", ""
        zh, en = "情景分析", "Scenario analysis"
    if label and target not in ("rank", "positive", "monthly_positive"):
        if label.isascii():
            en = label
        else:
            zh = label
    return {"kind": kind, "target": target, "label_zh": zh, "label_en": en, "unit": unit,
            "horizon": horizon, "currency": currency or "", "status": "insufficient",
            "reason_zh": "", "reason_en": "", **declared}
