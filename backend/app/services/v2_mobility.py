"""Conditional workload changes when more providers compete for the same demand."""
from __future__ import annotations

import math
import re

from .v2_scenarios import calculation_anchors, references

# Stress cases, not observations. All absolute volumes require matched inputs.
_RATES = (5, 10, 20)
_DELIVERY = r"外卖|骑手|配送员|(?:food|meal) deliver(?:y|ies)|delivery (?:drivers?|riders?|workers?)|couriers?"
_SUPPLY = r"从业者|接单者|劳动者|工人|维修工|保洁员|技师|司机|新增人员|workers?|staff|drivers?|technicians?|cleaners?"
_DEMAND = r"订单|派单|接单|业务量|客单量|orders?|workload|jobs per"
_CHANGE = r"涌入|新增|进入|增加|扩大|扩张|翻倍|竞争|增长|转岗|转行|多了|抢单|入驻|influx|increase|extra|more|rise|enter|compete|competition|double|grow|join"
_JOB = r"存活|生存|留存|就业|失业|饭碗|生计|保住工作|surviv|jobs?|employment|livelihood|retention"


def _topic(text, outcome, metric):
    delivery = bool(re.search(_DELIVERY, text, re.I))
    displaced = (
        delivery
        and re.search(r"司机|驾驶员|\bdrivers?\b", re.sub(r"(?:food )?delivery drivers?|配送司机|外卖司机", "", text, flags=re.I), re.I)
        and re.search(r"robo[- ]?taxi|无人(?:驾驶)?(?:出租车|的士)|自动驾驶(?:出租车|的士)|(?:autonomous|self-driving|driverless)\s+(?:taxi|cab)", text, re.I)
        and re.search(r"替代|取代|替换|换成|全换|淘汰|一夜|转岗|转行|无人化|变成|replac|displac|swap|takeover|take over|turn into|become|overnight", text, re.I)
    )
    jobs = metric.get("target") == "survival" or re.search(_JOB, outcome, re.I)
    if displaced and jobs:
        return "displacement"
    if not re.search(_CHANGE, text, re.I) or not re.search(_SUPPLY + "|" + _DELIVERY, text, re.I):
        return None
    if not (jobs or re.search(_DEMAND, outcome, re.I)):
        return None
    if not re.search(_DEMAND, text, re.I) and not delivery:
        return None
    return "delivery" if delivery else "competition"


_COUNT = r"(?<![\d.,+-])(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s*(万|[kK]\b)?(?!\d)"
_ORDERS = (
    rf"(?:日均|每天|每日|日订单量)[外卖订单量为约有\s:：]*{_COUNT}\s*单",
    rf"(?:日订单量|日均(?:外卖)?订单量?)[为约有\s:：]*{_COUNT}(?![%％])",
    rf"{_COUNT}\s*(?:单|笔)(?:外卖)?(?:订单)?\s*(?:/天|每天|/日)",
    rf"{_COUNT}\s*(?:daily\s+)?(?:delivery\s+|food\s+)?orders?\s*(?:per day|a day|/day|daily)",
    rf"{_COUNT}\s*daily\s+(?:delivery\s+|food\s+)?orders?\b",
    rf"daily\s+(?:delivery\s+|food\s+)?orders?\s*(?:of|:|=|are)?\s*{_COUNT}",
)
_RIDERS = (
    rf"(?:原有|现有|目前有|活跃|基期)?\s*{_COUNT}\s*[位名个]?\s*(?:活跃)?(?:外卖|配送)?骑手",
    rf"(?:活跃|原有|现有)?(?:外卖|配送)?骑手(?:人数)?\s*(?:约有|有|为|约|共|[:：])?\s*{_COUNT}\s*[位名人个]",
    rf"{_COUNT}\s*(?:active\s+)?(?:food\s+)?(?:delivery\s+)?(?:riders|couriers)\b",
    rf"active\s+(?:delivery\s+)?(?:riders|couriers)\s*(?:of|:|=|are)?\s*{_COUNT}",
)


def _count(raw):
    if isinstance(raw, bool):
        return None
    try:
        value = float(str(raw).replace(",", ""))
    except (ValueError, OverflowError):
        return None
    return int(value) if value.is_integer() and 0 < value < 10**12 else None


def _from_text(text, patterns):
    values = set()
    for pattern in patterns:
        for match in re.finditer(pattern, text, re.I):
            before = text[max(0, match.start() - 24):match.start()]
            if re.search(r"(?:新增|增加|多出|额外|新来|新进|增加到|增长到|additional|extra|new|more than|over|超|超过)\s*$", before, re.I):
                continue
            digits, fraction, scale = match.groups()
            value = float(digits.replace(",", "") + (fraction or ""))
            count = _count(value * (10000 if scale == "万" else 1000 if scale else 1))
            if count:
                values.add(count)
    return values.pop() if len(values) == 1 else None


def _local(spec, text, delivery):
    # Don't mix figures from a local prompt and an external reference.
    for obj in (spec, spec.get("constraints"), spec.get("slots")):
        if not isinstance(obj, dict):
            continue
        worker_key = "active_riders" if delivery and "active_riders" in obj else "active_workers"
        orders = _count(obj.get("daily_orders"))
        workers = _count(obj.get(worker_key))
        if "daily_orders" in obj or worker_key in obj:
            return orders, workers
    if delivery:
        return _from_text(text, _ORDERS), _from_text(text, _RIDERS)
    return None, None


def _pair(spec, text, delivery):
    """Use one complete observation. A pair ID is scoped to one source and date."""
    orders, workers = _local(spec, text, delivery)
    if orders or workers:
        return (orders, workers, []) if orders and workers else (None, None, [])
    grouped = {}
    roles = {"daily_orders": "orders/day", "active_workers": "workers"}
    for row in calculation_anchors(spec):
        pair = row.get("pair_id")
        if not isinstance(pair, str) or not pair.strip() or row["role"] not in roles:
            continue
        if row.get("unit") != roles[row["role"]] or not _count(row["value"]):
            continue
        grouped.setdefault((row["source"], pair), []).append(row)

    for rows in grouped.values():
        if len(rows) != 2 or {r["role"] for r in rows} != set(roles):
            continue
        if any(str(rows[0].get(k) or "").strip().casefold() != str(rows[1].get(k) or "").strip().casefold()
               for k in ("as_of", "scope_zh", "scope_en")):
            continue
        # The upstream pairing proves the two records belong together. Check
        # the subject as well, e.g. food delivery vs. car repair on the same site.
        context = " ".join(str(r.get(k) or "") for r in rows
                           for k in ("metric_zh", "metric_en", "scope_zh", "scope_en", "title"))
        if delivery:
            if not re.search(_DELIVERY, context, re.I):
                continue
        else:
            if re.search(_DELIVERY, context, re.I):
                continue
            terms = set(re.findall(r"(?=([\u4e00-\u9fff]{2}))", text.casefold()))
            terms.update(re.findall(r"[a-z]{4,}", text.casefold()))
            terms -= {"订单", "供给", "需求", "新增", "服务", "有效", "从业", "工人", "增长", "接单", "工作", "活跃", "日均", "人数",
                      "daily", "orders", "workers", "worker", "more", "with", "what", "active", "providers", "growth", "demand", "capacity",
                      "market", "change", "will", "platform", "jobs", "number", "extra", "hours", "join", "business", "local"}
            if not any(t in context.casefold() for t in terms):
                continue
        by_role = {r["role"]: _count(r["value"]) for r in rows}
        return by_role["daily_orders"], by_role["active_workers"], rows
    return None, None, []


def _format(value):
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def _loss(pct):
    return 100 * pct / (100 + pct)


def mobility_scenario(spec, metric):
    text = " ".join(str(spec.get(k) or "") for k in ("question", "event", "target", "requested_metric"))
    mode = _topic(text, str(spec.get("requested_metric") or text), metric)
    if not mode:
        return None
    delivery = mode != "competition"
    orders, workers, anchors = _pair(spec, text, delivery)
    base = orders / workers if orders and workers else None
    if not base and not any(_local(spec, text, delivery)):
        for row in calculation_anchors(spec):
            if (row["role"] != "daily_orders" or row["unit"] != "orders/day" or not row.get("demand_only")
                    or row.get("pair_id") or not _count(row["value"])):
                continue
            quote = row.get("quote") or ""
            # Match the publisher's own heading if a short quotation omits
            # the sector. Exclude mixed populations and ride-hailing volumes.
            source_text = quote + " " + str(row.get("title") or "")
            relevant = ((re.search(r"外卖|餐饮配送|food delivery", source_text, re.I)
                         and not re.search(r"快递|网约车|出租车|parcel|ride.hail|taxi", source_text, re.I)) if delivery else
                        any(term in quote.casefold() for term in re.findall(r"[\u4e00-\u9fff]{4}|[a-z]{6,}", text.casefold())
                            if term not in {"workers", "orders", "platform", "increase", "supply", "demand"}))
            if relevant:
                orders, anchors = _count(row["value"]), [row]
                break
    stat = f"{_loss(_RATES[0]):.1f}–{_loss(_RATES[-1]):.1f}%"
    ids = [r["id"] for r in anchors]
    refs = " ".join(f"[{i}]" for i in ids)
    agent = "骑手" if delivery else "从业者"
    worker = "rider" if delivery else "provider"
    capacity = "有效运力" if delivery else "有效供给"
    zh_cases, en_cases = [], []
    for pct in _RATES:
        zh = f"假设{capacity}增加 {pct}%，人均可分单量下降 {_loss(pct):.1f}%。"
        en = f"With {pct}% more capacity, orders per {worker} fall {_loss(pct):.1f}%."
        if base is not None:
            per = _format(base / (1 + pct / 100))
            extra = math.ceil(orders * pct / 100)
            zh += f"人均每天可分 {per} 单。要维持原单量，每天至少需新增 {extra:,} 单。"
            en += f" This leaves {per} daily orders per {worker}. Holding the original average takes at least {extra:,} extra orders daily."
        elif orders:
            extra = math.ceil(orders * pct / 100)
            zh += f"按示例地区日单量估算，维持人均单量每天约需新增 {extra:,} 单。"
            en += f" In the example market, maintaining workload takes about {extra:,} extra daily orders."
        else:
            zh += f"订单也要增长 {pct}% 才能维持原人均单量。"
            en += f" Demand would have to rise {pct}% to preserve the initial average."
        zh_cases.append(zh)
        en_cases.append(en)
    zh_work, en_work = [], []
    if base is not None:
        source_zh = f"按同一来源同一范围的参考值 {refs}" if ids else "按题目提供的当地基数"
        source_en = f"Using paired figures from the same source {refs}" if ids else "Using the supplied local baseline"
        zh_work.append(f"{source_zh}，日均 {orders:,} 单，活跃{agent} {workers:,} 人。"
                       f"均分参考值为 {orders:,} ÷ {workers:,} ≈ {_format(base)} 单/人/天。实际派单和出勤存在差异。")
        en_work.append(f"{source_en}, {orders:,} orders per day ÷ {workers:,} active {worker}s ≈ {_format(base)} orders per {worker} daily. "
                       "Actual workloads vary with dispatch and attendance.")
    elif orders:
        zh_work.append(f"以 {refs} 的日均约 {orders:,} 单作换算示例。缺少同期活跃人数，无法计算当地人均单量。这个样本只说明需求增量的规模。")
        en_work.append(f"Use about {orders:,} daily orders from {refs} only to illustrate how much more demand would be needed. "
                       "No matching worker count is available to estimate orders per person.")
    else:
        zh_work.append(f"缺少同一范围和时期的订单与活跃{agent}数据，只按比例测算，不估计当地实际人数和单量。")
        en_work.append(f"Without comparable orders and active {worker} counts for one market and period, only proportional changes can be calculated.")
    zh_work.extend([
        f"假设需求不变、每名{agent}的工时和效率相同。设{capacity}增幅为 g，人均降幅为 1 − 1/(1 + g)。",
        "三档增幅均为压力测试假设，未经实测。若要维持原人均单量，新增订单至少要达到原订单量 × g。"])
    en_work.extend([
        f"Assume constant demand, hours and productivity per {worker}. For capacity growth g, the decline per {worker} is 1 − 1/(1 + g).",
        "The three capacity changes are stress assumptions, not observed growth rates. Maintaining the original average requires additional orders equal to baseline orders × g."])
    # At unchanged hours and fixed cost, workload times contribution per order
    # must cover fixed cost. Model a break-even boundary, never a worker count.
    low, mid, high = _RATES
    # A tolerable decline is a policy choice, separate from any forecast.
    required = (100 + mid) * (100 - low) / 100 - 100
    limit_zh = (f"举例把人均单量降幅上限定为 {low}%。若有效运力增加 {mid}%，"
                f"订单至少要增长 {required:g}% 才不越线。请用同一地区、同一时段的数据核对。")
    limit_en = (f"Suppose a {low}% drop in orders per worker is the most you can absorb. "
                f"If capacity grows {mid}%, orders must grow at least {required:g}%. Compare the same area and time window.")
    def change(demand):
        return 100 * (demand - mid) / (100 + mid)

    zh_work.append(f"若{capacity}增加 {mid}%，人均单量的变化为（1＋需求增幅）÷（1＋供给增幅）−1。需求增加 {low}% 时，人均仍少 {abs(change(low)):.1f}%；需求增加 {high}% 时，人均反而多 {change(high):.1f}%。")
    en_work.append(f"With capacity up {mid}%, the change per {worker} is (1 + demand growth) / (1 + supply growth) − 1. Demand growth of {low}% still cuts volume per person by {abs(change(low)):.1f}%. At {high}% demand growth, it rises by {change(high):.1f}%.")
    zh_work.append(f"把单笔到手收入减去每单变动成本，得到单笔贡献。若它为正且不变，固定支出也不变，需求持平、供给增加 {mid}% 时，原来的总贡献至少要达到固定支出的 {1+mid/100:.2f} 倍才能维持收支平衡。这条线无法说明有多少人会离开。")
    en_work.append(f"Subtract variable cost per order from take-home receipts per order. With that contribution positive and unchanged, fixed costs stable, demand flat and capacity up {mid}%, initial total contribution must cover at least {1+mid/100:.2f} times fixed costs to stay at break-even. This cannot identify how many people will leave.")
    if mode == "displacement":
        zh_work.append("只有假定所有人工驾驶岗位都被取消，原岗留存才按定义为零。司机转岗后的就业和收入要另行跟踪。")
        en_work.append("If every human driving position disappears, retention in the original role is zero by definition. Reemployment and income after a switch require separate follow-up.")
    follow_zh = "对离岗司机单独回访，记录再就业、收入恢复和退出情况。" if mode == "displacement" else ""
    follow_en = " Track reemployment, income recovery and exits for displaced drivers separately." if mode == "displacement" else ""
    # Restoring previous take-home contribution and covering fixed costs are
    # separate decisions. The latter also depends on the pre-shock surplus.
    zh_work.append(f"若需求不变、{capacity}增加 {mid}%，要保住原来的总贡献，单笔贡献就得提高 {mid}%。若需求也增加 {low}%，所需提升降到约 {(mid-low)/(100+low):.1%}。算法是供给倍数除以需求倍数再减 1。")
    en_work.append(f"To maintain previous total contribution with {mid}% more capacity, contribution per order must rise {mid}% at flat demand or about {(mid-low)/(100+low):.1%} if demand grows {low}%. Divide the supply multiplier by the demand multiplier and subtract one.")
    zh = dict(
        action=f"先看原有{agent}在相同工时内，单量乘单笔贡献能否覆盖固定支出。新进入者增加多少要单独核实。{follow_zh}",
        stop="单笔贡献持平也可能因单量减少而亏损。若同期总贡献低于固定支出，暂停追加固定投入；若已覆盖支出但仍低于原水平，先调整接单时段，再比较同等工时的净收入。",
        stat=stat, summary=f"需求不变、{capacity}增加 5% 至 20% 的假设情景下，{agent}人均可分单量下降 {stat}。实际收入还取决于工时、单价和成本。",
        workings=zh_work, cases=zh_cases,
        decision=f"在同一市场按周记录订单与实际工时。若工时增长快于订单，先比较各时段扣除变动成本后的每小时收入，再把工时移向回报更高的时段。若总贡献仍低于固定支出，暂停新增固定投入。{follow_zh}",
        article=f"新{agent}加入后，要多出多少订单才能让原来的{agent}维持接单量？假设{capacity}多了 10%，需求也要同步增长 10%。"
                f"如果订单原地不动，平均每人能分到的单量会少 {_loss(10):.1f}%。想判断能否维持生计，还得问他们干了多久、扣掉成本能带回多少钱。",
        sources=references(anchors))
    en = dict(
        action=f"Check whether orders times contribution per order still covers fixed costs for existing {worker}s at comparable hours. Measure actual entry separately.{follow_en}",
        stop="Stable pay per order can still leave a loss. Freeze new commitments if total contribution falls short of fixed costs. If costs are covered but the previous surplus has shrunk, test different shifts at equal hours.",
        stat=stat, summary=f"In hypothetical scenarios with flat demand and a 5% to 20% rise in effective capacity, orders per {worker} fall {stat}. "
                           "Take-home pay also depends on hours, rates and costs.",
        workings=en_work, cases=en_cases,
        decision=f"Track weekly orders and hours in the same market. If hours grow faster, compare hourly contributions across shifts and move toward better-paying shifts. Freeze new commitments if the total still falls short of fixed costs.{follow_en}",
        article=f"How much extra demand would protect the workload of existing {worker}s? Suppose capacity rises 10%. "
                f"Orders must grow 10% to keep pace. With demand flat the average {worker} gets {_loss(10):.1f}% fewer orders. "
                "To assess livelihoods, follow hours worked and cash left after expenses.",
        sources=references(anchors))
    zh["article"] += f"订单不涨时，每单扣掉变动成本后要多留 {mid}%，才能守住原来的总贡献。如果同期订单涨了 {high}%，人均单量就会转为增加 {change(high):.1f}%。"
    en["article"] += f" With flat demand, contribution per order must rise {mid}% to maintain total contribution. If orders instead grow {high}%, volume per person rises by {change(high):.1f}%."
    if mode == "displacement":
        zh["article"] = "出租车司机失去原岗，不等于外卖骑手就会少接单。要看有多少司机真的转做配送、跑了多少小时。" + zh["article"]
        en["article"] = "The link between taxi jobs and delivery orders depends on drivers actually switching to delivery and the hours they work. " + en["article"]
    zh["decision"] += limit_zh
    en["decision"] += " " + limit_en
    zh["article"] += limit_zh
    en["article"] += " " + limit_en
    if ids:
        extra = math.ceil(orders * 10 / 100)
        zh["article"] += f"以 {refs} 日均约 {orders:,} 单的样本为例，运力多出 10% 时，要维持原人均单量，每天就要多约 {extra:,} 单。"
        en["article"] += f" With about {orders:,} daily orders in the sample {refs}, 10% more capacity calls for about {extra:,} extra daily orders."
    return dict(
        label_zh=f"{agent}人均可分单量降幅（情景）", label_en=f"Decline in orders per {worker} (scenario)", unit="%",
        reason_zh="用人均可分单量衡量竞争压力。缺少职业跟踪数据，无法据此推算失业率或职业存活率。",
        reason_en=f"Orders per {worker} measure potential competition. Without worker follow-up data this cannot estimate unemployment or job retention.",
        scenario={"zh": zh, "en": en}, used_anchor_ids=ids, scenario_type="capacity")
