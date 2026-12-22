"""Decision comparisons computed from the solver's evidence, without an LLM."""
from __future__ import annotations

import math
import re
from datetime import date

from .v2_metrics import RATES, number, plan_id
from .v2_crosscheck import window


def parse_groups(text, span):
    """A full, dated observation block. Never associate numbers with options by position."""
    if len(text) > 2000:
        return
    m = re.fullmatch(
        r"(?:历史|同期|historical\s+)?((?:19|20)\d\d(?:-(?:0[1-9]|1[0-2]))?)年?\s*[, ]?\s*"
        r"([1-9]\d{0,2})\s*(天|周|个月|年|days?|weeks?|months?|years?)\s*"
        r"([^:,;]{2,35}?)\s*:\s*(.{1,1500})", text, re.I)
    if not m:
        return
    period, length, unit, label, block = m.groups()
    horizon = length + {"天":"d", "周":"w", "个月":"m", "年":"y"}.get(unit, unit[0].lower())
    if span and window(horizon) != window(span):
        return
    keys = [key for key, pattern in RATES.items() if re.fullmatch(pattern, label, re.I)]
    if len(keys) != 1:
        return
    plans = []
    for item in re.split(r"[,;、]", block):
        row = re.fullmatch(r"([\w .+&-]{1,48}?)\s*[:=]?\s+(\d{1,10})\s*/\s*(\d{1,10})", item.strip())
        if not row:
            return
        name, k, n = row.groups()
        if re.fullmatch(r"[ .+&0-9-]+", name) or re.search(
                r"失访|未跟踪|合计|总计|预计|假设|约$|至少|超过|目标|missing|total|expected|target|about|approx",
                name, re.I):
            return
        plans.append(dict(label=name.strip(), cohort=dict(metric=keys[0], period=period, horizon=horizon,
                                                         successes=int(k), trials=int(n))))
    if 2 <= len(plans) <= 12 and len({plan_id(p["label"]) for p in plans}) == len(plans):
        return dict(event=period, target=" vs ".join(p["label"] for p in plans),
                    plans=plans, metric=label), span or horizon


def observed_period(period):
    # A period labels a completed observation, not the forecast date.
    return period < date.today().isoformat()[:len(period)]


def group_comparison(groups, rows, seed):
    """Compare latent cohort rates, keeping observed rates separate. Pool exchangeable draws."""
    import numpy as np
    draws = 32768
    rng = np.random.default_rng(seed)
    labels = {r["id"]: r["label"] for r in rows}
    ids = sorted(groups)
    counts = [(groups[k]["successes"], groups[k]["trials"]) for k in ids]
    samples = np.array([rng.beta(k + .5, n - k + .5, draws) for k, n in counts])
    top, bottom = samples.max(axis=0), samples.min(axis=0)
    estimates, pairs = [], []
    cn, en = [], []
    for i, key in enumerate(ids):
        peers = [j for j, count in enumerate(counts) if count == counts[i]]
        s = samples[peers]
        hi, lo = float((s == top).mean()), float((s == bottom).mean())
        estimates.append(dict(id=key, highest=hi, lowest=lo, gap_to_high_pp=float((top-s).mean()*100),
                              gap_to_low_pp=float((s-bottom).mean()*100)))
        name = labels[key]
        cn.append(f"{name} 最高 {hi:.1%}、最低 {lo:.1%}")
        en.append(f"{name} highest {hi:.1%}, lowest {lo:.1%}")
        for j in range(i):
            delta = 100 * (samples[i] - samples[j])
            p = .5 if counts[j] == counts[i] else float((delta > 0).mean())
            bounds = np.quantile(delta, [.025, .975]).tolist()
            pairs.append(dict(left=key, right=ids[j], greater=p, interval_pp=bounds))
    zh = "假设各组独立、入组标准与环境不变，用 Jeffreys 先验抽样 32,768 次。各组真实比例排在最高或最低的后验概率为 " + "，".join(cn) + "。"
    eng = "Assuming independent groups and stable eligibility and conditions, 32,768 Jeffreys posterior draws give these odds for the underlying rates. " + ". ".join(en) + "."
    if len(ids) == 2:
        low, high = pairs[0]["interval_pp"]
        names = [labels[k] for k in ids]
        zh += f" {names[1]} 减去 {names[0]} 的比例差，95% 可信区间为 {low:.2f} 至 {high:.2f} 个百分点。"
        eng += f" The 95% credible interval for {names[1]} minus {names[0]} is {low:.2f} to {high:.2f} percentage points."
    return dict(method="group_posterior", draws=draws, estimates=estimates, pairs=pairs,
                zh=zh+"观察差异不能证明因果。样本重叠时需改做配对分析。",
                en=eng+" Differences do not establish causality. Overlapping samples require a paired analysis.")


def paired_returns(plans, paths, currency):
    """Pair before sorting. A tie is not a strict win. Compare to abstaining as well."""
    import numpy as np
    nets = np.asarray(paths, dtype=float)
    best = np.maximum(0, nets.max(axis=0))
    rows, pairs = [], []
    for i, plan in enumerate(plans):
        x = nets[i]
        rows.append(dict(id=plan["id"], mean=float(x.mean()), regret=float((best-x).mean()),
                         profitable_first=float(((x == best) & (x > 0)).mean())))
        for j in range(i):
            d = x - nets[j]
            pairs.append(dict(left=plan["id"], right=plans[j]["id"], win=float((d>0).mean()),
                              tie=float((d==0).mean()), loss=float((d<0).mean()),
                              median_gap=float(np.median(d)), mean_gap=float(d.mean())))
    zh = "按同一次模拟比较净收益，允许暂不投入且收益为零。"
    en = "Compare net returns on the same draws, including the option to abstain for zero."
    order = sorted(range(len(rows)), key=lambda i: (-rows[i]["mean"], rows[i]["id"]))
    a, b = order[:2]
    name, rival = plans[a]["label"], plans[b]["label"]
    diff = nets[a] - nets[b]
    gap = float(diff.mean())
    se = float(diff.std(ddof=1)/math.sqrt(len(diff)))
    if rows[a]["mean"] <= 0:
        zh += "没有方案的模拟平均净收益为正。若只看平均收益，先不投入。"
        en += "No simulated mean is positive. Abstaining is at least as good on mean return."
    elif gap <= max(.005, 2*se):
        zh += "前两名的平均净收益差不足以区分，先复核关键成本再选。"
        en += "The top two mean returns are too close to distinguish. Check costs before choosing."
    else:
        buffer = min(rows[a]["mean"], gap)
        zh += (f"{name} 平均净收益为 {rows[a]['mean']:,.2f} {currency}，比 {rival} 高 {gap:,.2f} {currency}。"
               f"若仅该方案额外固定支出超过约 {buffer:,.2f} {currency}，按平均收益就应改选或暂缓。")
        en += (f" {name} averages {rows[a]['mean']:,.2f} {currency}, ahead of {rival} by {gap:,.2f} {currency}."
               f" An extra fixed cost above about {buffer:,.2f} {currency} for this option alone would favor switching or abstaining on mean return.")
    if len(rows) == 2 and gap > max(.005, 2*se):
        zh += f" {name} 严格超过 {rival} 的路径占 {(diff>0).mean():.1%}，打平占 {(diff==0).mean():.1%}。"
        en += f" {name} strictly beats {rival} in {(diff>0).mean():.1%} of draws and ties in {(diff==0).mean():.1%}."
    return dict(method="paired_returns", estimates=rows, pairs=pairs, abstain_regret=float(best.mean()),
                mean_gap_se=se, zh=zh, en=en)


def _batch(stats, target):
    from .v2_metrics import RATE_EVENTS
    event = RATE_EVENTS[target][0]
    # A discrete predictive tail for a planning decision, not the latent success rate.
    try:
        from scipy.stats import betabinom
    except ImportError:
        return
    k, n = stats["successes"], stats["trials"]
    model = betabinom(n, k+.5, n-k+.5)
    at_least = float(model.sf(k-1))
    limit = int(model.ppf(.9))
    opposite = int(betabinom.ppf(.9, n, n-k+.5, k+.5))
    # Separate marginal service levels, not a simultaneous 90% prediction region.
    return dict(method="predictive_tail", threshold=k, at_least=at_least, p90=limit, other_p90=opposite,
                zh=f"同等条件下，下批 {n} 个样本中至少有 {k} 个{event}的概率约为 {at_least:.1%}。若只为已{event}的一组预留资源，可按 {limit} 个准备。若只为未{event}的一组安排支持，可按 {opposite} 个准备。两个上限分别覆盖约九成情形，不能相加。",
                en=f"For another {n} under unchanged conditions, the model gives a {at_least:.1%} chance of at least {k} events. For roughly 90% coverage, plan for {limit} events or, if supporting the opposite group, {opposite} non-events. These separate limits do not add up.")


def _pilot(count):
    # Pre-register a fixed sample size, Bonferroni family-wise one-sided error <= 5%.
    tests = []
    for floor in (.1, .05):
        n = math.ceil(math.log(.05/count) / math.log1p(-floor))
        tests.append(dict(min_rate=floor, trials=n, zero_upper=-math.expm1(math.log(.05/count)/n)))
    a, b = tests
    return dict(method="pilot_design", tests=tests, options=count,
                zh=f"试卖前先选一个最低可接受的付费率。以 {count} 个方案为例，若底线是 10%，每个方案各接触 {a['trials']} 位合格客户。若是 5%，则各需 {b['trials']} 位。选定一档再开始，等付款期结束。某方案若零成交，就有理由暂停它。假设每次接触独立、条件稳定，所有方案合计误停风险不超过 5%。这是试验设计，实际付费率仍未知。",
                en=f"Choose a minimum viable payment rate before testing {count} options. Contact {a['trials']} qualified prospects per option for a 10% floor or {b['trials']} for 5%. Pick one design in advance and wait for the payment window to close. Pause any option with zero sales. With independent, stable trials the family-wide risk of pausing a viable option is at most 5%. Actual rates are unknown.")


def _capacity():
    from .v2_mobility import _RATES
    # Compare the same service tolerance at every supply level, not a prior over shocks.
    levels = [dict(growth_pct=r, required_pct=round(.95*(100+r)-100, 2)) for r in _RATES]
    # The middle case is already covered in the scenario. Compare the endpoints.
    start, end = levels[0], levels[-1]
    cn = f"从 {start['growth_pct']}% 升至 {end['growth_pct']}% 时，订单增幅底线从 {start['required_pct']:+g}% 升至 {end['required_pct']:+g}%"
    en = ", ".join(f"{x['required_pct']:+g}% at +{x['growth_pct']}% capacity" for x in (start, end))
    return dict(method="service_floor", thresholds=levels,
                zh=f"沿用这一容忍度，运力增幅{cn}。如果实测订单增幅低于对应门槛，就要重算排班。这条线无法预测失业概率。",
                en=f"At the same tolerance, required demand growth is {en}. Review shifts if comparable demand falls short. This illustrative tolerance cannot predict job losses.")


def _sources(cohorts, cutoff):
    """A sensitivity analysis over comparable data sources, never pool unknown overlap."""
    from scipy.special import betaincc
    if len(cohorts) < 2 or not 0 < cutoff < 100:
        return
    cases = []
    for row in cohorts:
        k, n = row["successes"], row["trials"]
        if not (30 <= n <= 10**9 and 0 <= k <= n):
            return
        probability = float(betaincc(k + .5, n - k + .5, cutoff/100))
        cases.append(dict(source=row["id"], above=probability))
    values = [c["above"] for c in cases]
    low, high = min(values), max(values)
    return dict(method="source_sensitivity", threshold_pct=cutoff, cases=cases,
                zh=f"以本次来源中位数 {cutoff:g}% 为参照。在各自条件延续的假设下，给每个来源分别使用 Jeffreys 先验，真实比例高于该参照的后验概率从 {low:.1%} 到 {high:.1%}。来源可能重叠，未合并人数。此比较只检验结果对来源的依赖，不能预测个人成败。",
                en=f"Against the observed median of {cutoff:g}%, separate Jeffreys posteriors give a {low:.1%} to {high:.1%} chance that the underlying rate exceeds this reference under unchanged conditions. Potentially overlapping cohorts stay separate. This measures source sensitivity, not personal odds.")


def attach(spec, result):
    stats = result.get("statistics") or {}
    plans = spec.get("plans") or []
    if result.get("comparison"):
        return
    if stats.get("cohorts") and result.get("models_used") == ["benchmark_median"]:
        decision = _sources(stats["cohorts"], result["headline_num"])
    elif stats.get("groups"):
        decision = group_comparison(stats["groups"], result["bars_numeric"], result["seed"])
    elif stats.get("predictive_interval") and stats.get("predictive_size") == stats.get("trials"):
        decision = _batch(stats, result["metric"]["target"])
    elif result.get("scenario_type") == "cash" and 2 <= len(plans) <= 12:
        decision = _pilot(len(plans))
    elif result.get("scenario_type") == "capacity":
        decision = _capacity()
    else:
        return
    if decision:
        result["comparison"] = decision


def sales_envelope(spec, result, plans):
    """Bound rank and profit under supplied input intervals. No density over unknown costs."""
    import numpy as np
    from .v2_decisions import sales_inputs
    metric = result["metric"]
    keys = ("opportunities", "capacity", "unit_contribution", "fixed_cost")
    ends = [[], []]
    varies = False
    for p in plans:
        obs = p.get("sales") or {}
        if not isinstance(obs, dict) or "unit_contribution" not in obs or "order_threshold" in obs:
            return
        if any(key in obs for key in ("unit_price", "channel", "acquisition_cost", "fulfillment_cost",
                                       "other_variable_cost", "paid_receipts", "acquisition_spend",
                                       "delivery_spend", "other_spend")):
            return
        for side in (0, 1):
            selected = dict(obs)
            for key in keys:
                pair = obs.get(key)
                if not isinstance(pair, list):
                    continue
                if (len(pair) != 2 or any(number(v) is None for v in pair)
                        or number(pair[0]) > number(pair[1])):
                    return
                varies = True
                selected[key] = pair[1-side if key == "fixed_cost" else side]
            ends[side].append(dict(p, sales=selected))
    if not varies:
        return
    data = [sales_inputs(spec, metric, rows) for rows in ends]
    if not all(data):
        return
    inputs = list(zip(data[0][0], data[1][0]))
    draws = 24000
    rng = np.random.default_rng(result["seed"])
    pessimistic, optimistic = [], []
    for low, high in inputs:
        n, k, future, cap, margin, fixed = low
        rates = rng.beta(k+.5, n-k+.5, draws)
        base = rng.binomial(future, rates)
        extra = rng.binomial(high[2]-future, rates)
        pessimistic.append(np.round(np.minimum(base, cap)*margin-fixed, 2))
        optimistic.append(np.round(np.minimum(base+extra, high[3])*high[4]-high[5], 2))

    def first(i, x, others):
        rivals = [y for j,y in enumerate(others) if j != i]
        if not rivals:
            return 1.
        shared = 1 + np.sum([x == y for y in rivals], axis=0)
        return float(((x >= np.max(rivals, axis=0)) / shared).mean())

    rows = []
    for i, p in enumerate(plans):
        low, high = pessimistic[i], optimistic[i]
        rows.append(dict(id=p["id"], label=p["label"],
                         rank=[first(i,low,optimistic), first(i,high,pessimistic)],
                         positive=[float((low>0).mean()),float((high>0).mean())],
                         mean_net=[float(low.mean()),float(high.mean())]))
    target = metric["target"]
    label_zh = "净收益第一概率" if target == "rank" else "盈利概率"
    label_en = "chance of highest net return" if target == "rank" else "chance of profit"
    # Each bound belongs to a specific option. Never take the midpoint as a headline.
    leaders = [i for i, row in enumerate(rows) if len(rows)>1 and
               row[target][0] > max(other[target][1] for j,other in enumerate(rows) if i!=j) + .02]
    scenario, reasons = {}, {}
    for lang in ("zh", "en"):
        def t(a,b):
            return a if lang=="zh" else b
        cases, workings = [], []
        for row, (low, high), p in zip(rows, inputs, plans):
            lo, hi = row[target]
            currency = metric["currency"]
            n,k = low[:2]
            name = row["label"]
            def span(index):
                vals = sorted([low[index], high[index]])
                return f"{vals[0]:,}–{vals[1]:,}" if vals[0]!=vals[1] else f"{vals[0]:,}"
            workings.append(t(
                f"{name} 历史成交 {k}/{n}，未来机会 {span(2)}，产能 {span(3)}，每单净贡献 {span(4)} {currency}，固定成本 {span(5)} {currency}。",
                f"{name} sold {k}/{n}. Opportunities {span(2)}, capacity {span(3)}, contribution {span(4)} {currency}, overhead {span(5)} {currency}."))
            cases.append(t(f"{name} 的{label_zh}约为 {lo:.1%}–{hi:.1%}。",
                           f"{name} has a {lo:.1%}–{hi:.1%} {label_en}."))
        notes = t("按历史成交更新各自的付费率，假设机会独立、条件延续。用 Jeffreys 先验模拟 24,000 次。分别把本方案放在不利端、其他方案放在有利端，再反向测试。并列均分第一，打平不算盈利。各区间不代表置信度，不能相加。",
                  "24,000 draws with a Jeffreys prior assume independent trials under stable conditions. Test each option at its worst against the others at their best, then reverse. Ties split first place. Breaking even is not profit. These ranges are not confidence intervals and do not add up.")
        reasons[lang] = notes
        if leaders:
            winner = plans[leaders[0]]
            name = winner.get("label_"+lang) or winner["label"]
            decision = t(f"在给定范围内，{name} 的模拟概率下限比其他方案上限至少高两个百分点。先小规模复核。",
                         f"Within these bounds, the simulated floor for {name} exceeds all rival ceilings by at least two percentage points. Pilot first.")
        else:
            decision = t("当前范围不足以锁定唯一优选。先用实付记录缩小区间，再复算。",
                         "The bounds do not identify a clear choice. Narrow them with actual payments and retest.")
        stop = t("若机会、产能或成本超出给定范围，暂停沿用这次比较。",
                 "Recalculate if volume, capacity or costs leave their stated bounds.")
        summary = t("在给定经营范围内，","Under the stated operating bounds, ")+" ".join(cases)
        stat = t("分方案区间","By option") if len(rows)>1 else f"{rows[0][target][0]:.1%}–{rows[0][target][1]:.1%}"
        scenario[lang] = dict(stat=stat, summary=summary, cases=cases, workings=workings,
                              action=decision, decision=decision, stop=stop, article=summary+" "+notes+" "+decision, sources=[])
    metric.update(requested_zh=metric["label_zh"], requested_en=metric["label_en"],
                  requested_kind=metric["kind"], requested_unit=metric["unit"], kind="range",
                  tier="conditional", status="conditional", reason_zh=reasons["zh"],
                  reason_en=reasons["en"])
    result.update(scenario=scenario, scenario_type="sales_envelope", models_used=["sales_envelope"],
                  headline_formatted=scenario["zh"]["stat"], used_anchor_ids=[],
                  comparison=dict(method="sales_envelope", estimates=rows, draws=draws,
                                  leader=rows[leaders[0]]["id"] if leaders else None))
    return result
