"""Conditional V2 calculations. Only supplied constraints and eligible evidence
can set the scale. Stress-test levels are assumptions, never observations.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from statistics import median
import re
from urllib.parse import parse_qsl, urlsplit

from .v2_metrics import number


def localize_options(plans):
    """Keep user labels intact. Accept optional translations without guessing by product."""
    for plan in plans:
        for key in ("label_zh", "label_en"):
            if key in plan:
                label = str(plan[key] or "").strip()
                if label:
                    plan[key] = label
                else:
                    del plan[key]


def calculation_anchors(spec):
    """Do not compute from context, stale partial results, or unresolved citations."""
    from .v2_crosscheck import billing_conflict
    bundle = spec.get("baseline_anchors")
    if not isinstance(bundle, dict) or bundle.get("status") != "ok":
        return []
    rows = bundle.get("anchors")
    if not isinstance(rows, list):
        return []
    accepted, seen, collisions = [], set(), set()
    for row in rows:
        if not isinstance(row, dict) or not row.get("id"):
            continue
        aid = row["id"]
        if not isinstance(aid, str) or not re.fullmatch(r"S\d{1,4}", aid):
            continue
        if aid in seen:
            collisions.add(aid)
        seen.add(aid)
        if (billing_conflict(row) or row.get("verified") is not True or row.get("eligible") is not True
                or row.get("freshness") in ("stale", "invalid")):
            continue
        if row.get("role") not in ("unit_price", "daily_orders", "active_workers"):
            continue
        value = number(row.get("value"))
        if not isinstance(row.get("value"), (int, float)) or value is None or value <= 0:
            continue
        try:
            url = urlsplit(str(row.get("source") or ""))
            if (url.scheme != "https" or not url.hostname or "@" in url.netloc or url.port not in (None, 443)
                    or not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", url.hostname)
                    or url.hostname.endswith((".local", ".internal", ".localhost"))
                    or any(re.search(r"token|secret|signature|auth|session|password|api[_-]?key", key, re.I)
                           for key, _ in parse_qsl(url.query))):
                continue
        except ValueError:
            continue
        accepted.append(row)
    return sorted((r for r in accepted if r["id"] not in collisions), key=lambda r: r["id"])


def references(rows):
    by_url = {}
    for row in rows:
        url = row["source"]
        by_url.setdefault(url, dict(title=row.get("title") or urlsplit(url).hostname, url=url))
    return list(by_url.values())


# Only offers billed on a well-defined, repeatable unit are convertible to volume.
_UNITS = {
    "month": ("个付费客户月", "paid account-months"),
    "year": ("个付费客户年", "paid account-years"),
    "item": ("件", "items"),
    "hour": ("个计费小时", "billable hours"),
    "order": ("单", "orders"),
    "session": ("场", "sessions"),
    "project": ("个项目", "projects"),
    "day": ("个计费日", "billable days"),
    "ticket": ("张票", "tickets"),
    "seat": ("个席位", "seats"),
    "unit": ("个销售单位", "sales units"),
}


def _offers(spec, plans, currency):
    from .v2_evidence import offer_matches
    # Join on stable plan identity, never the displayed position, title or search rank.
    by_id = {p["id"]: p for p in plans if p.get("id")}
    grouped = {}
    for a in calculation_anchors(spec):
        if a["role"] != "unit_price" or not isinstance(a.get("plan_id"), str):
            continue
        plan = by_id.get(a["plan_id"])
        code, _, unit = str(a.get("unit") or "").partition("/")
        if plan and currency == code and unit in _UNITS and offer_matches(spec, a):
            grouped.setdefault(plan["id"], []).append((a, unit))
    offers = []
    for pid, group in grouped.items():
        if len({unit for _, unit in group}) != 1:
            continue
        unit = group[0][1]
        sample = [a for a, _ in group]
        if unit == "hour":
            from .v2_crosscheck import comparable_hours
            sample = comparable_hours(sample, spec)
            if not sample:
                continue
            groups = [sample]
        else:
            items = {}
            for a in sample:
                peers = tuple(sorted(a.get("peer_ids") or [a["id"]]))
                if a["id"] in peers and a.get("check") != "conflict":
                    items.setdefault(peers, []).append(a)
            groups = items.values()
        for item in groups:
            prices = [Decimal(str(a["value"])) for a in item]
            offers.append((by_id[pid], item, unit, median(prices)))
    return offers


def _ceil(value):
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def _money(value):
    return f"{value:,.2f}".removesuffix(".00")


def operating_budget(spec):
    return bool(re.search(
        r"副业|创业|做生意|开店|经营|开办|开设|试卖|摆摊|销售|卖货|运营预算|启动资金|"
        r"side (?:hustle|business)|(?:start|open|launch|run)(?:ing)? (?:a |an |my )?(?:business|shop|store|company|venture)|"
        r"operating budget|startup|start-up|selling|commercial project",
        f"{spec.get('event', '')} {spec.get('question', '')}", re.I
    ))


def _cash_threshold(spec, metric):
    """Where outcome data are missing, compute required receipts at stated spending levels."""
    if metric.get("target") not in ("rank", "positive", "net", "payback"):
        return None
    plans = spec.get("plans") or []
    c = spec.get("constraints") or {}
    budget = number(c.get("budget"))
    currency = c.get("currency")
    if (not budget or budget < 1 or currency not in ("CNY", "USD", "EUR", "GBP", "HKD", "JPY")
            or metric.get("currency") != currency or spec.get("scope") not in ("personal", "org")):
        return None
    # Respect user-supplied economics, including zero costs. Never substitute a budget.
    if any((p.get("currency") and p["currency"] != currency) or
           any(k in p for k in ("cost", "base_return", "conversion", "risk", "monthly_cashflows", "sales"))
           for p in plans):
        return None
    offers = _offers(spec, plans, currency)
    q = f"{spec.get('event', '')} {spec.get('question', '')}"
    # Portfolio capital, borrowed principal and personal savings are not operating costs.
    if re.search(r"炒股|股票|债券|基金|定投|还贷|投资组合|\b(?:shares|stocks|bonds|portfolio|loans?|debt)\b", q, re.I):
        return None
    if not offers and not operating_budget(spec):
        return None
    h = re.fullmatch(r"([1-9]\d{0,2})([my])", metric.get("horizon", ""))
    if not h:
        return None
    months = int(h[1]) * (12 if h[2] == "y" else 1)
    b = Decimal(str(budget)).quantize(Decimal(".01"))
    symbol = {"USD": "$", "CNY": "¥", "EUR": "€", "GBP": "£"}.get(currency, currency + " ")
    hours = number(c.get("total_hours"))
    weekly = number(c.get("weekly_hours"))
    levels = []
    for pct in (10, 50, 100):
        spend = (b * pct / 100).quantize(Decimal(".01"))
        levels.append((pct, spend, _ceil(spend / months)))
    lo, mid, hi = (level[2] for level in levels)
    span = f"{symbol}{lo:,}–{hi:,}" if lo != hi else f"{symbol}{lo:,}"
    anchors = [a for _, sample, _, _ in offers for a in sample]
    from .v2_commerce import fee_test
    channel = fee_test(spec, levels[1][1], months, offers)
    if channel:
        anchors.append(channel[0])
    scenario = {}
    for lang in ("zh", "en"):
        zh = lang == "zh"

        def t(cn, en):
            return cn if zh else en

        def label(plan):
            return plan.get("label_" + lang) or plan["label"]

        def cited(plan, sample):
            return label(plan) + " " + " ".join(f"[{a['id']}]" for a in sample)

        def quote(offer):
            plan, sample, unit, price = offer
            amount = f"{price:,f}" if price.as_tuple().exponent < -2 else _money(price)
            prefix = cited(plan, sample)
            if len(sample) > 1:
                rates = [a["value"] for a in sample]
                span = f"{symbol}{min(rates):g}–{max(rates):g}/{unit}"
                prefix += t(f" 样本报价 {span}，中位数", f" listed range {span}, median")
            else:
                prefix += t(" 单条挂牌示例", " single listing")
            return f"{prefix} {symbol}{amount}/{unit}"

        def volume(offer, spend, with_price=False):
            plan, sample, unit, price = offer
            n = _ceil(spend / price)
            qty = f"{n:,} {_UNITS[unit][0 if zh else 1]}"
            net = n * price - spend
            head = quote(offer) if with_price else cited(plan, sample)
            line = t(f"{head} 需 {qty}，净额 {symbol}{_money(net)}", f"{head} takes {qty}, leaving {symbol}{_money(net)}")
            if with_price and unit == "month":
                line = t(f"{head} 需 {qty}。若每位客户都付满 {months} 个月，至少需要 {_ceil(Decimal(n) / months):,} 位客户",
                         f"{head} takes {qty}. If each pays for all {months} months, that requires at least {_ceil(Decimal(n) / months):,} customers")
            if unit == "hour" and hours is not None and hours >= 0:
                line += (t("（超出全部可用工时）", " (exceeds available hours)") if n > hours else
                         t(f"（占可用工时 {n / hours:.1%}）", f" ({n / hours:.1%} of available time)"))
            return line + t("。", ".")

        total = symbol + _money(b)
        summary = t(f"若 {months} 个月花掉 {total} 预算的 10%～100%，月均回款需约 {span} 才能回本。花一半时约需 {symbol}{mid:,}/月。",
                    f"Spending 10% to 100% of {total} over {months} months requires about {span} in monthly receipts to break even. At half the budget, aim for {symbol}{mid:,}/month.")
        workings = [
            t(f"以 {total} 为支出上限。期间总支出除以 {months} 个月，向上取整到整元，得到月均回本线。回款按退款后、扣平台费前计算，支出包含手续费、获客、交付和维护，个人时间另算。",
              f"Divide total outlay by {months} months and round up to whole currency units. Use receipts after refunds and before fees. Include fees, acquisition, fulfillment and maintenance in spending. Track unpaid time separately."),
            t("三档支出均为假设，未赋予发生概率。实际回款等于支出时刚好打平。",
              "All three spending levels are hypothetical, with no assigned probabilities. Receipts equal to spending mean break-even."),
        ]
        if hours is not None and hours >= 0:
            time = t(f"可用工时上限为 {hours:g} 小时，月均约 {hours/months:.1f} 小时。获客、返工和售后都要占用工时。",
                     f"At most {hours:g} hours are available, about {hours/months:.1f} per month. Prospecting, revisions and support take time.")
            if weekly is not None and weekly > 0:
                time = t(f"按每周 {weekly:g} 小时，", f"The weekly limit is {weekly:g} hours. ") + time
            workings.append(time)
        if offers:
            workings += [quote(o) for o in offers]
            if any(unit == "month" for _, _, unit, _ in offers):
                workings.append(t("一个客户付费一个月记作一个客户月。续费可以累积客户月，不能把客户月直接当作客户人数。",
                                  "Each paid month from one account counts once. Renewals add account-months without adding new customers."))
            missing = sorted(label(p) for p in plans if not any(o[0]["id"] == p["id"] for o in offers))
            if missing:
                workings.append(t(f"{'、'.join(missing)} 没有匹配的报价。可用计划支出除以试卖实收单价，向上取整得到最低销量。",
                                  f"No matched price for {', '.join(missing)}. Divide planned spending by receipts per trial sale and round up for minimum volume."))
            if len(offers) > len({p["id"] for p, *_ in offers}):
                workings.append(t("同一方案下的不同产品分别试算，各自独立覆盖同一笔支出，所需销量不能相加。",
                                  "Each product example covers the same spending separately. Do not sum the volumes."))
            if any(len(sample) > 1 for _, sample, _, _ in offers):
                workings.append(t("这些报价只用于试算。来自同一平台的不同卖家算多个样本，仍只算一组来源。中位数不代表市场成交价。",
                                  "Different sellers on one platform supply multiple examples but only one source group. The median is illustrative, not a realized market price."))
            workings.append(t("只展示有匹配报价且币种相同的方案。每项单独计算，假设按报价全额收到款项，期间支出不随销量改变。"
                              "所需总量为总支出除以单价后向上取整，净额为总量乘以单价再减总支出。报价不能证明有客户会购买。",
                              "Each matched price in the same currency is tested separately. Assume full collection and unchanged spending. "
                              "Round outlay divided by price up to a whole unit. Net cash equals those units times price less outlay. Quoted prices cannot establish demand."))
        else:
            workings.append(t("没有适用的同币种单价，只计算回款门槛。请用实际到手单价和可交付数量验证。",
                              "Without a matching price in the same currency, only the receipts threshold is available. Check it against actual prices and feasible volume."))
        cases = []
        for pct, spend, monthly in levels:
            detail = t(f"假设花掉 {pct}% 预算，共 {symbol}{_money(spend)}，月均需收约 {symbol}{monthly:,}。",
                       f"Assume {pct}% of the budget is spent, {symbol}{_money(spend)} total. Break-even takes about {symbol}{monthly:,} per month.")
            if hours is not None and hours > 0:
                per_hour = (spend / Decimal(str(hours))).quantize(Decimal(".01"), rounding=ROUND_CEILING)
                detail += t(f"即使用足全部工时，每小时也要平均收回 {symbol}{_money(per_hour)}。",
                            f" Even using every available hour, receipts must average {symbol}{_money(per_hour)} per hour.")
            cases.append(t("", " ").join([detail, *(volume(o, spend) for o in offers)]))
        decision = t("先用小额试卖核对实际到账和工时，再决定是否增加支出。签约额和试用人数都不能当作回款。",
                     "Check actual payments and hours on a small paid trial before raising the spending cap. Contracts and trials alone do not fund expansion.")
        middle = symbol + _money(levels[1][1])
        article = t(f"手上的 {total} 不必一次花完。假设先花一半，要在 {months} 个月收回 {middle}，平均每月得有约 {symbol}{mid:,} 到账。",
                    f"Suppose you spend half of the {total} available. Recovering {middle} in {months} months takes about {symbol}{mid:,} in monthly receipts.")
        # Dual of the price-to-volume calculation. Even options without a listed
        # price can test their own delivery schedule against the same outlay.
        stop = t("比较同等投入下各方案的累计回款减实际支出。若可交付量乘实收单价仍低于待回收金额，先缩小范围或降低支出，再复测。",
                 "Compare cash surpluses at equal effort. If feasible volume times receipts per unit falls short of the unrecovered cost, reduce scope or cost before testing again.")
        if months >= 3:
            slow = months // 3
            price_floor = (levels[1][1] / slow).quantize(Decimal(".01"), rounding=ROUND_CEILING)
            boundary = t(f"若只能每季度收款一次，{months} 个月内按 {slow} 次结算，平均每次至少要收 {symbol}{_money(price_floor)}。",
                         f"With one payment per completed quarter, {slow} payments in {months} months must average at least {symbol}{_money(price_floor)}.")
            workings.append(t(f"同样支出 {middle}，每月收款一次需要每次约 {symbol}{mid:,}。", f"At {middle} in costs, one payment per month needs about {symbol}{mid:,}. ") + boundary)
            if not hours or offers:
                article += t("", " ") + boundary
        if hours and hours > 0:
            # Hold outlay fixed. Only hours that can generate receipts enter the denominator.
            required = (levels[1][1] / (Decimal(str(hours)) / 2)).quantize(Decimal(".01"), rounding=ROUND_CEILING)
            rate = symbol + _money(required)
            workings.append(t(f"假设只花一半预算，且获客、管理与售后占去一半时间，剩余 {hours/2:g} 小时平均每小时需收回至少 {rate}（向上取到分）。这是回款门槛，尚未给自己的时间计薪。",
                              f"At half the budget, if acquisition, admin and support take half the time, the remaining {hours/2:g} hours must generate {rate} per hour on average, rounded up to cents. This excludes pay for your own time."))
            decision = t(f"用相同的总工时试做各方案，单独记下实际回款、现金支出和交付工时。按半预算、半工时的假设，优先复测每交付小时回款达到 {rate} 且回款减支出较高的方案。若获客耗时超过一半，按实际剩余工时重算，达不到新门槛就暂停追加支出。",
                         f"Give each option the same time. Record receipts, outlay and delivery hours. Under the half-budget, half-time assumption, retest options reaching {rate} per delivery hour and favor the larger cash surplus. If overhead takes more than half the time, recalculate using remaining hours and pause spending below that threshold.")
            article += t(f"再留一半时间找客户和做售后，交付时每小时平均要收回约 {rate}。试卖时把退款扣掉，再看这个速度能否持续。",
                         f" Set aside half your time for sales and support and each delivery hour needs to bring in about {rate}. Check whether you can sustain that pace after refunds.")
            for offer in offers:
                plan, sample, unit, price = offer
                if unit == "hour":
                    continue
                units = _ceil(levels[1][1] / price)
                allowance = (Decimal(str(hours)) * 30 / units).to_integral_value(rounding=ROUND_FLOOR)
                name = cited(plan, sample)
                qty = f"{units:,} {_UNITS[unit][0 if zh else 1]}"
                limit = t(f"{allowance:,} 分钟" if allowance else "不到 1 分钟",
                          f"{allowance:,} minutes" if allowance else "less than one minute")
                if allowance >= 60:
                    whole, minutes = divmod(int(allowance), 60)
                    limit = t(f"{whole} 小时", f"{whole} hours")
                    if minutes:
                        limit += t(f" {minutes} 分钟", f" {minutes} minutes")
                workings.append(t(f"{name} 按报价回本需 {qty}。分摊 {hours/2:g} 小时后，每单位交付时间上限约为 {limit}，含前期制作。",
                                  f"{name} needs {qty} at the quoted price. Spreading {hours/2:g} hours across those units allows about {limit} each, including setup."))
        if months > 1:
            delay = max(1, months // 4)
            catch_up = _ceil(levels[1][1] / (months - delay))
            decision += t(f"若前 {delay} 个月没有回款，仍按半预算支出，余下 {months-delay} 个月月均需约 {symbol}{catch_up:,}。若已确认的需求达不到这个速度，先缩减支出或交付范围。",
                          f" With no receipts for {delay} month(s), recovering half the budget takes about {symbol}{catch_up:,} per month over the remaining {months-delay} month(s). Reduce scope or spending if confirmed demand cannot sustain that pace.")
        if offers:
            article += t("下面的例子各自按挂牌价全额回款，假设总支出不变。", " Each listing below assumes full collection and unchanged spending, independently. ")
            article += t("", " ").join(volume(o, levels[1][1], with_price=True) for o in offers)
        action = t("先用相同的时间分别报价，写清价格和交付范围。没人付款时，先换报价或缩小交付范围。有回款后，用回款减去现金支出，再除以包括获客和售后在内的总工时。优先复测每小时结余较高、能重复交付的方案。",
                   "Offer a defined deliverable at a stated price to buyers you can reach in equal time. Without paid demand, test offers before committing to a route. Retest repeatable work with higher cash surplus per hour including sales and support.")
        if len(plans) < 2:
            action = t("先用小额试单记录实际回款、支出和总工时，再按能重复交付的数量判断能否回本。",
                       "Track receipts, outlay and total hours on a paid trial. Check whether repeatable volume covers costs.")
            stop = t("若可交付量乘实收单价不足以收回剩余支出，先降低成本或调整报价。",
                     "If feasible volume at the realized price cannot recover remaining costs, reduce costs or adjust the offer.")
        if hours and hours > 0 and not offers:
            from .v2_decisions import cash_frontier
            frontier = cash_frontier(levels[1][1], hours, months, symbol, zh)
            if frontier:
                decision += " " + frontier
                article += " " + frontier
        if channel:
            workings.insert(1, channel[2][lang])
            article += " " + channel[2][lang]
        scenario[lang] = dict(stat=span, summary=summary, workings=workings, cases=cases, action=action, stop=stop,
                              decision=decision, article=article, sources=references(anchors))
        if channel:
            scenario[lang]["fee_explanation"] = channel[2][lang]
    return dict(**({"commerce_test": channel[1]} if channel else {}), label_zh="月均回本所需回款", label_en="Monthly receipts to break even",
                reason_zh="缺少可核实的销量、成本或波动记录，先计算回本门槛，无法据此估计收益排名或成功概率。",
                reason_en="Sales, cost or volatility evidence is incomplete. Break-even thresholds do not establish return rankings or probabilities.",
                unit=currency + "/month", scenario=scenario, used_anchor_ids=[a["id"] for a in anchors])


def _single_listing(spec, metric):
    """An isolated listing is a budget illustration, not a verified market price."""
    if metric["target"] != "unit_price" or "history" in spec or "cohort" in spec:
        return
    from .v2_crosscheck import compatible_observations
    rows = compatible_observations(spec)
    if len(rows) != 1:
        return
    row = rows[0]
    amount = f"{row['value']:,.2f}".rstrip("0").rstrip(".") + " " + row["unit"]
    reason_zh = "没有足够的同口径来源交叉验证价格，仅按一条挂牌价演示。"
    reason_en = "Comparable sources were insufficient. This illustration uses one advertised price."
    zh = f"若挂牌价维持不变，按 [{row['id']}] 的报价估算，每个计费单位为 {amount}。"
    en = f"If the listed rate holds, [{row['id']}] implies {amount} per billing unit."
    scenario = {}
    for lang, summary, reason, check in (
            ("zh", zh, reason_zh, "核对实际结算页的币种、计费周期、税费和折扣到期时间。"),
            ("en", en, reason_en, "Check currency, billing period, tax and discount expiry at checkout.")):
        scenario[lang] = dict(stat=amount, summary=summary, workings=[reason], cases=[summary],
                              decision=check, article=summary + " " + reason, sources=references(rows))
    return dict(label_zh="挂牌价示例", label_en="Example listing", unit=row["unit"],
                reason_zh=reason_zh, reason_en=reason_en, scenario=scenario, used_anchor_ids=[row["id"]])


def apply_evidence_tier(spec, result):
    metric = result["metric"]
    result.setdefault("used_anchor_ids", [])
    if result.get("scenario_type") == "sales_envelope":
        return result
    if metric["status"] != "insufficient":
        metric["tier"] = "direct"
        return result
    from .v2_mobility import mobility_scenario
    from .v2_commerce import ad_scenario
    from .v2_discovery import cost_case
    floor = cost_case(spec) if spec.get("explicit_costs") else None
    if spec.get("explicit_costs") and not floor:
        metric.update(tier="qualitative", reason_zh="单笔贡献不足以覆盖固定成本，或成本口径需要复核。",
                      reason_en="Contribution cannot cover overhead, or the stated costs need verification.")
        return result
    alternative = (floor or ad_scenario(spec) or _cash_threshold(spec, metric)
                   or mobility_scenario(spec, metric) or _single_listing(spec, metric))
    if not alternative:
        metric["tier"] = "qualitative"
        return result
    result["used_anchor_ids"] = alternative.pop("used_anchor_ids", [])
    result["scenario_type"] = alternative.pop("scenario_type", "cash")
    scenario = alternative.pop("scenario")
    if "commerce_test" in alternative:
        result["commerce_test"] = alternative.pop("commerce_test")
    metric.update(requested_zh=metric["label_zh"], requested_en=metric["label_en"],
                  requested_kind=metric["kind"], requested_unit=metric["unit"],
                  kind="range", status="conditional", tier="conditional", **alternative)
    result.update(scenario=scenario, headline_formatted=scenario["zh"]["stat"],
                  primary_metric_label=metric["label_zh"], models_used=[])
    return result
