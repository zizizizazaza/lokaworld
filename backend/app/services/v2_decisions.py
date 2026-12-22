"""Decision boundaries from the same inputs and horizon used by the solver."""
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from datetime import date, datetime, timezone
import math

from .v2_metrics import number


# A simulated binary proportion has Monte Carlo standard error at most 5
# percentage points with 100 accepted, independent paths. This cutoff says
# nothing about the quality or size of the observational sample.
MIN_CONDITIONAL_DRAWS = 100


def paired_downside(best, shared_demand=None):
    """The maximum on each *original* path tells whether any option earned a profit."""
    n = len(best)
    losses = sum(1 for x in best if x < 0)
    no_profit = sum(1 for x in best if x <= 0)
    risk = dict(draws=n, all_loss_count=losses, no_profit_count=no_profit,
                all_loss_prob=losses/n, no_profit_prob=no_profit/n)
    zh = f"同一轮中没有任何方案盈利的情况有 {no_profit:,}/{n:,} 次（{no_profit/n:.1%}），其中 {losses:,} 次全部亏损。"
    en = f"No option was profitable in {no_profit:,}/{n:,} simulations ({no_profit/n:.1%}). All options lost money in {losses:,} of those simulations."
    if shared_demand is not None:
        weak = [x for x, z in zip(best, shared_demand, strict=True) if z < 0]
        hits = len(weak)
        subset = risk["negative_demand_shock"] = dict(hits=hits, status="insufficient")
        if hits >= MIN_CONDITIONAL_DRAWS:
            p = sum(1 for x in weak if x <= 0) / hits
            subset.update(status="ok", no_profit_prob=p)
            zh += f"只看共同需求冲击为负的 {hits:,} 次，所有方案都未盈利的比例为 {p:.1%}。"
            en += f"Among {hits:,} draws with a negative shared demand shock, none made a profit in {p:.1%} of draws."
    return dict(path_risk=risk, zh=[zh], en=[en])


def _order_condition(orders, net, best, ties, threshold, capacity):
    """Select once by fulfilled orders within the forecast period, without resampling."""
    import numpy as np
    if type(threshold) is not int or not 1 <= threshold <= 10**6:
        return dict(status="invalid")
    mask = orders >= threshold
    hits = int(mask.sum())
    event = dict(min_orders=threshold, hits=hits, draws=len(orders))
    if threshold > capacity:
        return dict(event, status="unreachable")
    if hits < MIN_CONDITIONAL_DRAWS:
        return dict(event, status="insufficient")
    selected = net[mask]
    return dict(event, status="ok", positive_prob=float(np.mean(selected > 0)),
                rank_prob=float(np.mean((selected == best[mask])/ties[mask])))


def _describe_orders(condition, label, compare):
    status = condition["status"]
    if status == "invalid":
        return (f"{label} 的交付门槛需为正整数且不超过一百万单，未做条件估计。",
                f"{label} needs an integer threshold from 1 to 1,000,000 orders for conditional estimates.")
    threshold, hits, draws = (condition[k] for k in ("min_orders", "hits", "draws"))
    if status == "unreachable":
        return (f"{label} 在当前机会数或产能下无法交付 {threshold:,} 单，建议先核实可交付上限。",
                f"{label} cannot fill {threshold:,} orders at current capacity or volume. Check the delivery limit first.")
    zh = f"{label} 在预测期内至少交付 {threshold:,} 单的模拟有 {hits:,}/{draws:,} 次。"
    en = f"{label} fulfilled at least {threshold:,} orders within the forecast period in {hits:,}/{draws:,} draws. "
    if status == "insufficient":
        return (zh + f"符合条件的模拟不足 {MIN_CONDITIONAL_DRAWS} 次，暂不估计条件概率。",
                en + f"Fewer than {MIN_CONDITIONAL_DRAWS} draws qualify for estimating conditional probabilities.")
    zh += f"在这些模拟中，盈利比例为 {condition['positive_prob']:.1%}"
    en += f"Among those draws, {condition['positive_prob']:.1%} earned a profit"
    if compare:
        zh += f"，并列均分后的首位占比为 {condition['rank_prob']:.1%}"
        en += f", with a {condition['rank_prob']:.1%} share of first place after splitting ties"
    return zh + "。", en + "."


def order_boundary(fixed, contribution, alternative=0, capacity=None):
    """For integer sales, distinguish ties, strictly winning, and infeasibility."""
    fixed, contribution, alternative = map(lambda v: Decimal(str(v)), (fixed, contribution, alternative))
    goal = fixed + alternative
    if contribution <= 0:
        return dict(status="nonpositive", minimum=0 if goal < 0 else None)
    ratio = goal / contribution
    minimum = max(0, int(ratio.to_integral_value(rounding=ROUND_FLOOR)) + 1)
    return dict(status="capacity" if capacity is not None and minimum > capacity else "ok",
                minimum=minimum, match_or_exceed=max(0, int(ratio.to_integral_value(rounding=ROUND_CEILING))),
                capacity=capacity)


def sales_inputs(spec, metric, plans):
    """Validate the whole choice set, including any endpoint used for stress tests."""
    target = metric["target"]
    if (target not in ("positive", "rank") or not metric.get("currency")
            or not (2 if target == "rank" else 1) <= len(plans) <= 12
            or spec.get("shock_magnitude") is not None or len({p["id"] for p in plans}) != len(plans)):
        return
    today = datetime.now(timezone.utc).date()
    from .v2_commerce import selected, unit_margin
    rates = selected(spec)
    economics = {}
    inputs = []
    for p in plans:
        obs = p.get("sales") or {}
        if (not isinstance(obs, dict) or p.get("currency") != metric["currency"]
                or obs.get("horizon") != metric["horizon"] or obs.get("comparable") is not True
                or any(k in p for k in ("base_return", "cost", "monthly_cashflows", "conversion", "risk"))):
            return
        try:
            observed = date.fromisoformat(obs["as_of"])
        except (ValueError, KeyError, TypeError):
            return
        if not 0 <= (today - observed).days <= 365:
            return
        n, k, future, capacity = [obs.get(key) for key in ("trials", "paid", "opportunities", "capacity")]
        if (any(type(x) is not int for x in (n, k, future, capacity))
                or not (30 <= n <= 10**7 and 0 <= k <= n and 1 <= future <= 10**6 and 0 <= capacity <= 10**6)):
            return
        margin, breakdown = unit_margin(obs, rates, k, metric["currency"])
        fixed = number(obs.get("fixed_cost"))
        if breakdown:
            economics[p["id"]] = breakdown
        if (margin is None or fixed is None or not (0 < margin <= 1e8 and 0 <= fixed <= 1e10)
                or round(margin, 2) != margin or round(fixed, 2) != fixed):
            return
        inputs.append((n, k, future, capacity, margin, fixed))

    return inputs, economics


def sales_paths(spec, result):
    """Use observed conversion counts and explicit forward volume, never infer sales from list prices."""
    import numpy as np
    from .econ_models import _present
    metric = result["metric"]
    target = metric["target"]
    plans = sorted(spec.get("plans") or [], key=lambda p: p["id"])
    values = sales_inputs(spec, metric, plans)
    if not values:
        from .v2_probability import sales_envelope
        return sales_envelope(spec, result, plans)
    inputs, economics = values
    trials = 12000
    rng = np.random.default_rng(result["seed"])
    nets, limits, fulfilled = [], [], []
    for n, k, future, capacity, margin, fixed in inputs:
        rates = rng.beta(k+.5, n-k+.5, trials)
        orders = np.minimum(capacity, rng.binomial(future, rates))
        fulfilled.append(orders)
        nets.append(np.round(orders * margin - fixed, 2))
        limits.append(order_boundary(fixed, margin, 0, min(future, capacity)))
    nets = np.stack(nets)
    best = np.max(nets, axis=0)
    ties = np.sum(nets == best, axis=0)
    rows, summaries = [], []
    stats = dict(zh=[], en=[], limits={}, draws=trials)
    if len(plans) > 1:
        stats.update(paired_downside(best))
        from .v2_probability import paired_returns
        result["comparison"] = paired_returns(plans, nets, metric["currency"])
    unit = metric["currency"]
    for i, (p, limit) in enumerate(zip(plans, limits)):
        n, k, future, capacity, margin, fixed = inputs[i]
        label, pid = p["label"], p["id"]
        stats["limits"][pid] = limit
        if pid in economics:
            terms = economics[pid]
            citation = f" [{terms['evidence']}]" if terms['evidence'] else ""
            basis = f"按 {k} 笔实收均摊" if terms["basis"] == "history" else "按单笔输入"
            method = f"Average over {k} payments" if terms["basis"] == "history" else "Per order"
            stats["zh"].append(f"{label} · {basis}（{unit}），单价 {terms['price']:g}，获客 {terms['acquisition']:g}，交付 {terms['delivery']:g}，其他变动支出 {terms['other']:g}，渠道费 {terms['fee']:g}{citation}。假设每单结账一次，费率与单位成本不变。")
            stats["en"].append(f"{label} · {method} ({unit}), price {terms['price']:g}, acquisition {terms['acquisition']:g}, delivery {terms['delivery']:g}, other variable cost {terms['other']:g}, checkout {terms['fee']:g}{citation}. One payment per order with unchanged fees and costs.")
            # At a specified capacity, allocate fixed costs across all feasible orders.
            volume = min(future, capacity)
            if volume > 0:
                cents = round((margin + terms["acquisition"]) * 100)
                ceiling = (cents - (round(fixed * 100) + volume - 1) // volume) / 100
                terms["max_volume"] = volume
                terms["acquisition_ceiling"] = ceiling
                if ceiling >= 0:
                    stats["zh"].append(f"{label} 就算做满 {volume} 单，平均每单获客支出也要控制在 {ceiling:,.2f} {unit} 以内才能回本。销量更少时需重新分摊固定成本。")
                    stats["en"].append(f"{label} can spend at most {ceiling:,.2f} {unit} on acquisition per order to break even at {volume} orders. Reallocate fixed costs if volume falls.")
                else:
                    stats["zh"].append(f"{label} 即使获客免费，做满 {volume} 单也无法回本。")
                    stats["en"].append(f"{label} cannot break even at {volume} orders even with free acquisition.")
        if "order_threshold" in p["sales"]:
            condition = _order_condition(fulfilled[i], nets[i], best, ties,
                                         p["sales"]["order_threshold"], min(future, capacity))
            stats.setdefault("conditions", {})[pid] = condition
            cn, en = _describe_orders(condition, label, len(plans) > 1)
            stats["zh"].append(cn)
            stats["en"].append(en)
        # Independent, identical inputs are exchangeable. Pool estimates to
        # avoid inventing a leader from Monte Carlo noise alone.
        peers = [j for j, item in enumerate(inputs) if item == inputs[i]]
        net = nets[peers]
        rank = float(np.mean((net == best)/ties))
        profit = float(np.mean(net > 0))
        loss = float(np.mean(net < 0))
        low, middle, high = map(float, np.quantile(net, [.1, .5, .9]))
        summaries.append(dict(id=pid, label=label, rank_prob=rank, positive_prob=profit, loss_prob=loss,
                              p10=low, median_outcome=middle, p90=high))
        rows.append(dict(id=pid, label=label, raw_num=round(100*(profit if target == "positive" else rank), 1)))
        bound = limit["minimum"]
        feasible = limit["status"] == "ok"
        stats["zh"].append(f"{label} · 过去 {n} 次机会中成交 {k} 次。预计有 {future} 次机会，最多交付 {capacity} 单。每单净贡献 {margin:g} {unit}，固定支出 {fixed:g} {unit}。至少成交 {bound} 单才盈利。"
                           + ("" if feasible else "受机会数或产能限制，当前不可达。") +
                           f"净收益中位数 {middle:,.2f} {unit}，第 10 至 90 百分位为 {low:,.2f} 至 {high:,.2f} {unit}。亏损概率 {loss:.1%}。")
        stats["en"].append(f"{label} · {k} sales in {n} past opportunities. Of {future} future opportunities at most {capacity} orders can be filled. At {margin:g} {unit} per order after variable costs and {fixed:g} {unit} fixed spending, profit requires {bound} sales. "
                           + ("" if feasible else "This is infeasible at current volume or capacity. ") +
                           f"Median net return {middle:,.2f} {unit}, 10th to 90th percentiles {low:,.2f} to {high:,.2f} {unit}. Loss probability {loss:.1%}.")
    if len(plans) >= 2:
        for i, p in enumerate(plans):
            _, _, future, capacity, margin, fixed = inputs[i]
            other = max(x["median_outcome"] for x in summaries if x["id"] != p["id"])
            bound = order_boundary(fixed, margin, other, min(future, capacity))
            bound["reference_median"] = other
            stats["limits"][p["id"]]["against_alternative"] = bound
            need = bound["minimum"]
            limited = bound["status"] == "capacity"
            stats["zh"].append(f"{p['label']} 若要超过其他方案中最高的模拟净收益中位数（{other:,.2f} {unit}），至少需要 {need} 单。"
                               + ("当前产能或机会数不足，应先调整成本或单笔贡献。" if limited else "这条线用于核对试单进度，不保证排名。"))
            stats["en"].append(f"{p['label']} needs at least {need} orders to beat the highest alternative median net return of {other:,.2f} {unit}. "
                               + ("This exceeds capacity or available opportunities." if limited else "Use this as a pilot target, not a guaranteed rank."))
    if economics:
        stats["unit_economics"] = economics
        result["used_anchor_ids"] = sorted({row["evidence"] for row in economics.values() if row["evidence"]})
    result.update(statistics=stats, models_used=["sales_posterior"], plan_comparison=summaries)
    return _present(result, rows,
                    "按各自历史成交样本和 Jeffreys 先验更新转化率，模拟 12,000 次。假设条件延续、各方案独立，机会数与成本固定。并列均分第一名，打平不算盈利。",
                    "12,000 beta-binomial draws use each sales history with a Jeffreys prior. Conditions are stable, options independent and volume and costs fixed. Ties split first place. Breaking even is not a profit.")


def cash_frontier(spend, hours, months, symbol, zh):
    """Reverse-solve an illustrative capacity constraint without estimating demand."""
    if not hours or hours <= 0 or spend <= 0:
        return ""
    def point(per_month):
        n = per_month * months
        amount = (spend / n).quantize(Decimal(".01"), rounding=ROUND_CEILING)
        minutes = math.floor(hours * 30 / n)
        if not minutes:
            return ""
        hh, mm = divmod(minutes, 60)
        duration = ((f"{hh} 小时" if zh else f"{hh} h") if hh else "")
        if mm:
            duration += (" " if hh else "") + (f"{mm} 分钟" if zh else f"{mm} min")
        return (f"每月收款 {per_month} 笔时，每笔平均至少 {symbol}{amount:,}，可用交付时间平均最多 {duration}" if zh
                else f"At {per_month} payments per month, each must average at least {symbol}{amount:,} with at most {duration} of delivery time per payment")
    a, b = point(1), point(4)
    if not a or not b:
        return ""
    if zh:
        return f"假设花半数预算、留一半时间交付，且总成本固定。{a}。{b}。用试单的实收和耗时核对这两条线，超过工时上限就缩小交付范围或提高报价。笔数只是测试条件。"
    return f"Assume half the budget is spent, half the time is available for delivery and total costs stay fixed. {a}. {b}. These are test volumes. Check actual receipts and time on a paid pilot before expanding."


def cost_boundary(result, plans):
    """The lowest tested cost increase at which another option strictly overtakes the leader."""
    from .econ_models import solve_monte_carlo
    grid = result.get("sensitivity_grid") or []
    if len(result.get("headline_ids", [])) != 1 or not grid:
        return
    pid = result["headline_ids"][0]
    key = "rank_prob" if result["metric"]["target"] == "rank" else "positive_prob"
    for prev, point in zip(grid, grid[1:]):
        if not point.get("overtaken"):
            continue
        lo, hi = prev["pct"], point["pct"]
        while hi-lo > 1:
            mid = (lo+hi)//2
            test = [dict(p, cost=p["cost"]*(1+mid/100)) if p["id"] == pid else p for p in plans]
            sim = solve_monte_carlo([], 0, test, seed=result["seed"])
            scores = {p["id"]: round(100*p[key], 1) for p in sim["plan_comparison"]}
            if max(scores.values()) > scores[pid]:
                hi = mid
            else:
                lo = mid
        name = next(p["label"] for p in plans if p["id"] == pid)
        return dict(id=pid, low=lo, high=hi,
                    zh=f"只改变 {name} 的支出并复用同一组模拟。增加 {lo}% 时尚未被超过，增加 {hi}% 时已有其他方案领先。若报价接近此区间，先核对成本和成交记录再做选择。这是模拟分界区间。",
                    en=f"With identical draws, {name} stays at least tied at a {lo}% cost increase but falls behind at {hi}%. Check quotes and conversion data near this simulated boundary before committing.")


def screen(names, bounds, model):
    """Screen *assumed* independent ranges, not a variance or probability estimate."""
    try:
        from SALib.sample.morris import sample
        from SALib.analyze.morris import analyze
    except ImportError:
        return
    problem = dict(num_vars=len(names), names=list(names), bounds=bounds)
    x = sample(problem, N=48, num_levels=4, seed=42)
    y = model(*x.T)
    sensitivity = analyze(problem, x, y, num_levels=4, num_resamples=64, seed=42)
    effects = [float(v) for v in sensitivity["mu_star"]]
    if all(math.isfinite(v) for v in effects) and max(effects) > 0:
        return dict(method="morris", bounds=dict(zip(names, bounds)), mu_star=dict(zip(names, effects)),
                    evaluations=len(y), seed=42)


def stress_test(spec, result):
    if result["metric"]["tier"] != "conditional":
        return
    c = spec.get("constraints") or {}
    h = number(c.get("total_hours"))
    b = number(c.get("budget"))
    metric = result["metric"]
    if metric["unit"].endswith("/month") and b and h and b > 0 and h > 0 and metric["target"] in ("positive","net","rank","payback"):
        test = screen(["spend", "delivery"], [[.1, 1.], [.25, .75]], lambda s, t: b*s/(h*t))
        if not test:
            return
        a, d = test["mu_star"].values()
        zh = f"试算花费预算的 10%–100%、交付占总工时的 25%–75%。用 Morris 方法分别改变两项，折算到各自整个范围，回本所需每小时回款的平均绝对影响分别为 {a:.2f} 和 {d:.2f} {c['currency']}。"
        en = f"Vary spending over 10–100% of budget and delivery time over 25–75% of hours. The Morris mean absolute effects on required hourly receipts are {a:.2f} and {d:.2f} {c['currency']} across those respective ranges."
    elif result.get("scenario_type") == "capacity":
        from .v2_mobility import _RATES
        low, _, high = _RATES
        test = screen(["demand", "capacity"], [[0., float(high)], [float(low), float(high)]],
                      lambda d, c: 100*((100+d)/(100+c)-1))
        if not test:
            return
        a, d = test["mu_star"].values()
        zh = f"假设订单增幅为 0%–{high}%，有效运力增幅为 {low}%–{high}%。按 Morris 方法分别改变两项，折算到各自整个范围，人均单量变化率受两项影响的平均绝对值为 {a:.2f} 和 {d:.2f} 个百分点。"
        en = f"Vary order growth over 0–{high}% and effective capacity growth over {low}–{high}%. The Morris mean absolute effects on the change in orders per worker are {a:.2f} and {d:.2f} percentage points across those respective ranges."
    else:
        return
    result["sensitivity_screen"] = dict(test, zh=zh+"两项独立变化，范围由情景设定，不能据此判断发生概率。",
                                       en=en+" Inputs vary independently over assumed ranges. These effects do not measure likelihood.")
