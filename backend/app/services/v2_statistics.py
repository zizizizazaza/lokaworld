"""Direct V2 estimates with explicit evidence, units and out-of-sample checks."""
import math
import re
from statistics import mean, median

from .v2_crosscheck import (RATES, compatible_observations, price_unit, _months, periods, window,
                            sample_counts, cohort_record)
from .v2_metrics import number, RATE_LABELS


def _result(res, method, value, display, zh, en, details, ids=()):
    basis = {"wilson": "sample", "benchmark_median": "benchmark"}.get(method, "history")
    res["metric"].update(status="scenario", basis=basis, reason_zh=zh, reason_en=en)
    res.update(headline_num=value, headline_formatted=display, models_used=[method],
               used_anchor_ids=list(ids), tone="blue", statistics=details)
    return res


def _predictive_counts(k, n, size):
    """Equal-tail beta-binomial quantiles with Jeffreys prior. Bound work per request."""
    if not 1 <= size <= 10000:
        return
    a, b = k + .5, n - k + .5
    try:
        from scipy.stats import betabinom
    except ImportError:
        pass  # Allow offline audits in minimal environments without scientific wheels.
    else:
        return [int(x) for x in betabinom.ppf([.025, .975], size, a, b)]
    # Neighboring PMF ratios avoid factorials. Normalize in log space.
    log_weights = [0.]
    for i in range(size):
        ratio = (size-i) * (a+i) / ((i+1) * (b+size-i-1))
        log_weights.append(log_weights[-1] + math.log(ratio))
    peak = max(log_weights)
    weights = [math.exp(x-peak) for x in log_weights]
    total = math.fsum(weights)
    bounds, acc = [], 0.
    for i, weight in enumerate(weights):
        acc += weight
        while len(bounds) < 2 and acc >= (.025, .975)[len(bounds)] * total:
            bounds.append(i)
    return bounds


def _rate_with_base(history, target):
    """Only accept an exact rate on an explicitly named denominator, without rounding."""
    base = r"(?:样本量|样本数|分母|sample size|n)\s*(?:为|是|of|was|[:：=])?\s*(\d{2,10})"
    expr = base + r"\s*[,，;；]\s*(?:" + RATES[target] + r")\s*(?:为|是|was|[:：=])?\s*(\d{1,3})(?:\.(\d{1,4}))?\s*[%％]"
    matches = re.findall(expr, history, re.I)
    if len(matches) != 1 or len(re.findall("[%％]", history)) != 1 or len(re.findall(base, history, re.I)) != 1:
        return
    n, whole, frac = matches[0]
    k, rem = divmod(int(n) * int(whole + frac), 100 * 10**len(frac))
    if not rem and 0 <= k <= int(n) <= 10**9:
        return k, int(n)


def _cohort(spec, res):
    metric = res["metric"]
    target = metric["target"]
    if metric["kind"] != "probability" or target not in RATES:
        return
    span = window(metric["horizon"])
    if not span[1]:
        return
    data = spec.get("cohort")
    reconstructed = False
    text = str(spec.get("question") or "")
    history = re.split(r"预测|下一批|未来|下批|,\s*predict\b|\bnext\b", text, maxsplit=1, flags=re.I)[0]
    # Also inspect the original event in case the question is a shortened title.
    event = str(spec.get("event") or "")
    records = [cohort_record(source, target, source) for source in dict.fromkeys((history, event)) if source]
    risk = next((r["risk"] for r in records if r["risk"]), None)
    if risk:
        metric.update(sample_risk=risk,
                      reason_zh="请核对原始入组数、完整跟踪人数和实际事件数。缺失记录、代理样本或估数不能直接代表整批结果。",
                      reason_en="Verify enrollment, completed follow-up and observed events. Missing outcomes, selective samples or estimates cannot establish a full-cohort rate.")
        return
    if data is None:
        # Only a clearly historical numerator/denominator for the requested event.
        # Do not infer successes from budgets, plan comparisons, or target percentages.
        # The English composer prefixes every event with "If", even historical data.
        text = re.sub(r"^If (?=(?:in the |over the )?(?:last|past|historical|previous)\b)", "", text, flags=re.I)
        if (not re.search(r"历史|过去|最近|上一批|上期|historical|previous cohort|\b(?:last|past)\b", text, re.I)
                or re.search(r"目标|希望|假如|增加|改为|调整|变为|至少|超过|不到|约\d|\b(?:if|target|increase|switch|about|over \d+ of|at least)\b", text, re.I)):
            return
        if set(periods(text)) != {span}:
            return
        counts = sample_counts(text, target)
        if span not in periods(history) or sample_counts(history, target) != counts:
            return
        if not counts and not re.search(r"/|中有|\bout of\b|四舍五入|rounded", text, re.I):
            counts = _rate_with_base(history, target)
            reconstructed = bool(counts)
        if not counts:
            return
        k, n = map(number, counts)
    elif (isinstance(data, dict) and data.get("metric") and data["metric"] in (target, spec.get("requested_metric"))
          and window(data.get("horizon")) == span):
        k, n = number(data.get("successes")), number(data.get("trials"))
    else:
        return
    if not (n and k is not None and n.is_integer() and k.is_integer() and 0 <= k <= n and 30 <= n <= 10**9):
        return
    if any(r[key] is not None and r[key] != n for r in records for key in ("enrolled", "followed")):
        metric.update(sample_risk="denominator",
                      reason_zh="所给分母与入组或随访人数不符。请按同一批次核对后再估计。",
                      reason_en="The denominator conflicts with enrollment or follow-up counts. Check that all counts refer to the same cohort.")
        return
    # Wilson score interval for independent Bernoulli observations.
    p = k / n
    try:
        from statsmodels.stats.proportion import proportion_confint
    except ImportError:
        z = 1.95996398454
        center = (p + z*z/(2*n)) / (1 + z*z/n)
        width = z * math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / (1 + z*z/n)
        lower, upper = center-width, center+width
    else:
        lower, upper = proportion_confint(int(k), int(n), method="wilson")
    lo, hi = round(max(0., float(lower))*100, 2), round(min(1., float(upper))*100, 2)
    display = f"{100*p:.2f}".rstrip("0").rstrip(".") + "%"
    details = dict(successes=int(k), trials=int(n), interval=[lo, hi],
                   count_source="exact_rate" if reconstructed else "structured" if data is not None else "observed_text",
                   zh=[f"同一观察期内，{int(k):,} ÷ {int(n):,} ≈ {display}。样本比例的 95% Wilson 区间为 {lo:g}%–{hi:g}%。"],
                   en=[f"{int(k):,} / {int(n):,} ≈ {display}. The 95% Wilson interval for the sample rate is {lo:g}%–{hi:g}%."])
    if reconstructed:
        details["zh"][0] += "按题中比例为精确值反推事件数。若比例经过取整，请以原始计数为准。"
        details["en"][0] += " This treats the supplied percentage as exact. Use the original counts if rounded."
    size = int(n)
    counts = _predictive_counts(int(k), size, size)
    cn_event = RATE_LABELS[target].removesuffix("率")
    details["zh"].append(f"若下一批仍有 {size:,} 个样本且条件不变，按历史{cn_event}率计算，{cn_event}的期望数量约为 {int(k):,}。")
    details["en"].append(f"For another {size:,} observations under unchanged conditions, the historical rate implies about {int(k):,} events.")
    if counts:
        lower, upper = counts
        details.update(predictive_interval=counts, predictive_size=size)
        details["zh"].append(f"同样规模下，下批实际{cn_event}数量的 95% 预测区间为 {lower:,}–{upper:,}。假设各样本独立且概率稳定，用 Jeffreys 先验的贝塔二项分布同时计入历史估计误差和新一批的随机波动。")
        details["en"].append(f"For that batch size the 95% predictive interval is {lower:,}–{upper:,} events. A beta-binomial model with a Jeffreys prior allows for estimation error and new sampling noise, assuming independent trials at an unchanged rate.")
    return _result(res, "wilson", float(display[:-1]), display,
                   "用历史样本频率估计相同条件下的比例。区间只反映独立抽样的不确定性，不能覆盖环境改变。",
                   "The historical rate assumes unchanged conditions. The interval describes sampling uncertainty only.",
                   details)


def _linear(values, ahead):
    xbar = (len(values) - 1) / 2
    ybar = mean(values)
    slope = sum((i-xbar)*(y-ybar) for i, y in enumerate(values)) / sum(
        (i-xbar)**2 for i in range(len(values)))
    return ybar + slope * (xbar + ahead)


def _ets(values, ahead):
    import numpy as np
    from statsforecast.models import AutoETS
    forecast = AutoETS(season_length=1, model="ZZN").forecast(np.asarray(values, dtype=float), h=ahead)
    value = float(forecast["mean"][-1])
    if not math.isfinite(value) or value < 0:
        raise ValueError("invalid ETS projection")
    return value


def _series(spec, res):
    metric = res["metric"]
    ahead = _months(metric["horizon"])
    count = metric["kind"] == "count" and metric["target"] == "monthly_count"
    if not 1 <= ahead <= 12 or not (count or (metric["kind"] == "amount" and metric["currency"])):
        return
    label = str(spec.get("requested_metric") or "")
    if (not count and metric["target"] != "unit_price" and not re.search(
            r"单月收入|月收入|月营收|月销售额|monthly (?:revenue|income|sales)", label, re.I)):
        return
    if re.search(r"累计|总额|增长|变化|涨幅|total|change|growth", label, re.I):
        return
    unit = price_unit(spec) if metric["target"] == "unit_price" else metric["currency"] + "/month"
    if count:
        unit = metric["unit"]
    data = spec.get("history")
    if data is None:
        # Accept one explicit series, not numbers scattered through the question.
        text = str(spec.get("event") or "")
        if not re.search(r"(?:过去|最近|last\s*)\s*\d+\s*(?:个月|months?)", text, re.I):
            text = str(spec.get("question") or "")
        if re.search(r"改为|调价|假设|如果|涨价|降价|\bif\b|switch", text, re.I):
            return
        match = re.search(r"(?:过去|最近|last\s*)\s*(\d+)\s*(?:个月|months?)\s*(?:的)?\s*"
                          + re.escape(label) + r"\s*(?:依次为|分别为|为|[:：])\s*"
                          r"([\d.]+(?:\s*[,，、]\s*[\d.]+){5,})(?=\s*(?:$|[。？！?]|[,，、](?!\s*\d)))", text, re.I)
        if not match or not label:
            return
        raw = re.split(r"[,，、]", match[2])
        if number(match[1]) != len(raw):
            return
    elif (isinstance(data, dict) and data.get("frequency") == "monthly" and data.get("unit") == unit
          and data.get("metric") == label and label):
        raw = data.get("values")
    else:
        return
    if not isinstance(raw, list) or not max(8, ahead*2 + 4) <= len(raw) <= 240:
        return
    series = [number(x) for x in raw]
    if any(x is None or x < 0 or x > 10**12 for x in series):
        return
    if count and any(not x.is_integer() for x in series):
        return
    # Same forecast horizon in each rolling-origin fold. Ties favor persistence.
    errors = {}
    models = {"persistence": lambda v, h: v[-1], "linear_trend": _linear}
    if len(series) >= 24 + ahead:
        models["seasonal_naive"] = lambda v, h: v[h-13]
    start = max(12 if "seasonal_naive" in models else 4, len(series)-ahead-11)
    for name, fn in models.items():
        errors[name] = [abs(fn(series[:i], ahead) - series[i+ahead-1])
                        for i in range(start, len(series)-ahead+1)]
    if len(errors["persistence"]) < 4:
        return
    mae = {k: mean(e) for k, e in errors.items()}
    # Fit only on prefixes, and reserve ETS for sufficiently long series. Do not
    # pay for fitting when a deterministic baseline already fits every fold.
    if start >= 24 and min(mae.values()) > 1e-8:
        try:
            ets_errors = [abs(_ets(series[:i], ahead)-series[i+ahead-1])
                          for i in range(start, len(series)-ahead+1)]
            ets_error = mean(ets_errors)
            if ets_error < min(mae.values()):
                projected = _ets(series, ahead)
                models["auto_ets"] = lambda *_: projected
            mae["auto_ets"] = ets_error
            errors["auto_ets"] = ets_errors
        except (ImportError, ValueError, ArithmeticError, RuntimeError):
            pass
    method = min(mae, key=mae.get)
    forecast = models[method](series, ahead)
    if forecast < 0 or mae[method] > .30 * mean(series):
        return
    value = round(forecast) if count else round(forecast, 2)
    metric["unit"] = unit
    folds = len(errors[method])
    details = dict(folds=folds, mae=mae, observations=len(series),
                   baseline_value=round(series[-1]) if count else round(series[-1], 2),
                   zh=[f"用最近 {len(series)} 个月的数据做 {folds} 次滚动回测，每次预测 {ahead} 个月后的单月值。"
                       f"沿用末值的平均绝对误差为 {mae['persistence']:,.2f}，线性趋势为 {mae['linear_trend']:,.2f}（{unit}）。"],
                   en=[f"{folds} rolling tests over {len(series)} months predicted the value {ahead} month(s) ahead. "
                       f"Mean absolute errors ({unit}): persistence {mae['persistence']:,.2f}, trend {mae['linear_trend']:,.2f}."])
    if "seasonal_naive" in mae:
        error = mae["seasonal_naive"]
        details["zh"].append(f"沿用去年同月数值的平均绝对误差为 {error:,.2f} {unit}。")
        details["en"].append(f"Reusing the same month last year had mean absolute error {error:,.2f} {unit}.")
    if "auto_ets" in mae:
        error = mae["auto_ets"]
        details["zh"].append(f"自动指数平滑在相同窗口的平均绝对误差为 {error:,.2f} {unit}。")
        details["en"].append(f"Automatic exponential smoothing averaged {error:,.2f} {unit} absolute error on the same windows.")
    display = f"{value:,} {unit}" if count else f"{value:,.2f} {unit}"
    err = mae[method]
    if err:
        lower, upper = max(0, value - err), value + err
        details["zh"].append(f"用所选方法的平均绝对误差上下浮动一次，规划参考范围为 {lower:,.2f}–{upper:,.2f} {unit}。这不是置信区间。若两端对应的行动不同，先保留调整余地。")
        details["en"].append(f"Adding and subtracting one mean absolute error gives a planning range of {lower:,.2f}–{upper:,.2f} {unit}, not a confidence interval. Keep commitments flexible if the endpoints imply different decisions.")
    return _result(res, method, value, display,
                   "采用回测平均绝对误差更小的模型，误差相同时沿用末值。假设历史规律延续，未推算突发事件的影响。",
                   "Lower backtest error selects the model, with persistence on ties. This assumes stable conditions.",
                   details)


def _benchmark(spec, res):
    rows = compatible_observations(spec)
    if any(r.get("freshness") in ("stale", "undated", "invalid") for r in rows):
        return
    if len(rows) < 2:
        return
    metric = res["metric"]
    values = [row["value"] for row in rows]
    value = round(median(values), 2)
    unit = rows[0]["unit"]
    if unit == "%" and not (0 <= min(values) <= max(values) <= 100):
        return
    metric["unit"] = unit
    def fmt(n):
        return f"{n:,.2f}".rstrip("0").rstrip(".") + (unit if unit == "%" else " " + unit)
    ids = [r["id"] for r in rows]
    refs = " ".join(f"[{sid}]" for sid in ids)
    details = dict(low=min(values), high=max(values), count=len(rows),
                   zh=[f"{refs} 共 {len(rows)} 个来源组，观测范围 {fmt(min(values))} 至 {fmt(max(values))}，取中位数 {fmt(value)}。该范围不代表置信区间。"],
                   en=[f"{refs} cover {len(rows)} source groups. The observations span {fmt(min(values))} to "
                       f"{fmt(max(values))}, with median {fmt(value)}. This is not a confidence interval."])
    if all(r.get("counts") for r in rows):
        from statsmodels.stats.proportion import proportion_confint
        details["cohorts"] = []
        for r in rows:
            k, n = r["counts"]
            lo, hi = [round(float(x)*100, 2) for x in proportion_confint(k, n, method="wilson")]
            details["cohorts"].append(dict(id=r["id"], successes=k, trials=n, interval=[lo, hi]))
            details["zh"].append(f"[{r['id']}] 观察期内 {n:,} 个样本有 {k:,} 个符合条件，该组 95% Wilson 区间为 {lo:g}%–{hi:g}%。")
            details["en"].append(f"[{r['id']}] {k:,} events in {n:,} eligible observations. The 95% Wilson interval is {lo:g}%–{hi:g}%.")
        details["zh"].append("各组可能有共同样本，分母不合并。只有入组资格、结果定义和跟踪时长均保持一致时才沿用历史比例。")
        details["en"].append("Cohorts may overlap, so denominators remain separate. Check eligibility, outcome definitions and follow-up duration before applying these rates.")
    return _result(res, "benchmark_median", value, fmt(value),
                   "假设同一市场和口径下的历史水平延续。不同来源可能共用上游数据，这个基准不能估计政策冲击或个人成功率。",
                   "This assumes a stable market and definition. Overlapping data sources remain possible. "
                   "The estimate does not measure an intervention or personal odds.", details, ids)


def _groups(spec, res):
    """Compare only fully specified cohorts observed over the same calendar period."""
    from .econ_models import _extract_plans, _present
    plans = _extract_plans(spec)
    if (len(plans) < 2 or len(plans) != len(spec["plans"]) or "cohort" in spec or "history" in spec
            or res["metric"]["target"] not in RATES):
        return res
    from .v2_probability import observed_period
    period = None
    rows = []
    details = {"zh": [], "en": [], "groups": {}}
    for plan in plans:
        group = plan.get("cohort") or {}
        observed = group.get("period")
        if (not isinstance(observed, str) or not re.fullmatch(r"(?:19|20)\d\d(?:-(?:0[1-9]|1[0-2]))?", observed)
                or not observed_period(observed) or period and observed != period):
            return res
        period = observed
        estimate = _cohort(dict(spec, cohort=group), {"metric": dict(res["metric"])})
        if not estimate:
            return res
        stats = estimate["statistics"]
        details["groups"][plan["id"]] = stats
        for lang in ("zh", "en"):
            details[lang].append(plan["label"] + " · " + period + " · " + stats[lang][0])
        rows.append(dict(id=plan["id"], label=plan["label"], raw_num=round(estimate["headline_num"], 1)))
    # Compare extreme rates without turning a difference into a causal effect.
    bands = list(details["groups"].values())
    separated = max(b["interval"][0] for b in bands) > min(b["interval"][1] for b in bands)
    details["zh"].append("至少两组的区间不重叠。扩大投入前，先用同样的入组标准复测差异。" if separated else
                         "各组区间有重叠，先用相同条件并行复测，避免只按样本比例排序。")
    details["en"].append("At least two intervals are disjoint. Retest with matched eligibility before scaling." if separated else
                         "Intervals overlap. Retest in parallel under matched conditions before acting on a ranking.")
    res["metric"]["basis"] = "sample"
    res.update(models_used=["wilson"], statistics=details)
    return _present(res, rows, "分别按同期历史样本估计各组比例。组间差异不能直接归因于方案，也不表示夺冠概率。",
                    "Each group uses its own matched historical sample. Differences do not imply causation or odds of winning.")


def estimate(spec, res):
    if (res["metric"]["status"] != "insufficient"
            or spec.get("shock_magnitude") is not None):
        return res
    if (spec.get("baseline_anchors") or {}).get("public"):
        if spec["baseline_anchors"]["public"].get("series_type"):
            from .v2_official import estimate as official
            return official(spec, res)
        # A national level must never silently turn into a snippet-based prediction.
        return _annual(spec, res) or res
    # A baseline extrapolation cannot estimate the effect of a changed policy.
    event = str(spec.get("event") or "")
    if res["metric"]["target"] == "cancellation" and sample_counts(event, "cancellation"):
        # An observed cancellation count is different from cancelling a policy.
        event = re.sub(r"(?<=\d)(?:笔订单|单|笔|人|份)?(?:已|被)?取消(?=[，。；,;\s]|$)", "", event)
        event = re.sub(r"取消率(?=\s*(?:为|是|[:：=])?\s*\d+\s*/)", "", event)
    if re.search(r"突然|改为|改变|替代|全换|加征|提价|降价|翻倍|关停|关闭|取消|裁员|上调|下调|"
                 r"\b(?:doubles?|switch(?:es)?|raises?|closes?|shuts?|replace[sd]?|cuts?)\b", event, re.I):
        return res
    label = str(spec.get("requested_metric") or "")
    if sum(bool(re.search(pattern, label, re.I)) for pattern in RATES.values()) > 1:
        return res
    stated = periods(label)
    if any(p != window(res["metric"]["horizon"]) for p in stated):
        return res
    if spec.get("plans"):
        return _groups(spec, res)
    if "cohort" in spec or "history" in spec:
        if "cohort" in spec and "history" in spec:
            return res
        return (_cohort(spec, res) if "cohort" in spec else _series(spec, res)) or res
    return _cohort(spec, res) or _series(spec, res) or _benchmark(spec, res) or res


def fit_annual(ind, values, ahead, *, diagnostics=None):
    """Fit on a contiguous training prefix only. No access to the test window."""
    if ahead < 1 or len(values) < 11 + ahead:
        return
    candidates = {"persistence": lambda x, h: x[-1], "linear_trend": _linear}
    errors = {}
    start = len(values) - ahead - 5
    recent = {}
    for name, model in candidates.items():
        folds = [abs(model(values[max(0, i-10):i], ahead)-values[i+ahead-1])
                 for i in range(start, len(values)-ahead+1)]
        errors[name] = mean(folds)
        recent[name] = mean(folds[-3:])
    method = min(errors, key=errors.get)
    prediction = candidates[method](values[-10:], ahead)
    err = errors[method]
    if (not ind.low <= prediction <= ind.high or
            err > .3 * mean(abs(v) for v in values) or
            (ind.unit == "%" and err > 5)):
        return
    value = round(prediction, 2) if ind.unit not in ("people", "tonnes") else round(prediction)
    if diagnostics is not None:
        diagnostics.update(baseline_value=round(values[-1], 2) if ind.unit not in ("people", "tonnes")
                           else round(values[-1]), recent_mae=recent, recent_folds=3,
                           recent_disagreement=recent[method] > min(recent.values()))
    return method, value, errors, len(values)-ahead-start+1


def _annual(spec, res):
    """Forecast the requested calendar year, accounting for the publication lag."""
    from .v2_public_data import eligible_series
    selected = eligible_series(spec)
    if not selected:
        rows = [r for r in spec["baseline_anchors"].get("anchors", []) if r.get("role") == "annual"]
        if not rows:
            reason = ("没有取得可核对的年度序列，请核对国家与指标或稍后重试。",
                      "No usable annual series was retrieved. Check the country and measure or try again later.")
        elif any(r.get("check") == "conflict" for r in rows):
            reason = ("来源间的历史数据不一致，请先核对统计定义与修订版本。",
                      "Sources disagree. Check definitions and revision dates before comparing.")
        elif all(r.get("freshness") == "stale" for r in rows):
            reason = ("最近的完整观测已超过两年，请补充同口径的近期年度数据。",
                      "The latest complete observation is over two years old. A more recent series is needed.")
        else:
            reason = ("全国年度序列只用于条件延续时的下一年度估计。请核对地域、时间跨度和条件是否改变。",
                      "Annual national data can only project the next year under stable conditions. Check geography, horizon and possible changes.")
        res["metric"].update(reason_zh=reason[0], reason_en=reason[1])
        return
    ind, row, year = selected
    points = row["points"]
    last = points[-1][0]
    ahead = year - last
    values = []
    for y, v in reversed(points):
        if y != last - len(values):
            break
        values.append(v)
    values.reverse()
    if len(values) < 11 + ahead:
        res["metric"].update(reason_zh="连续年度观测不足，无法做六次同跨度回测。请先核对缺失年份。",
                             reason_en="Too few consecutive years for six matched-horizon tests. Check for missing years.")
        return
    diagnostics = {}
    fitted = fit_annual(ind, values, ahead, diagnostics=diagnostics)
    if not fitted:
        res["metric"].update(reason_zh="历史回测误差过大或推算值超出合理范围。请核对近期结构变化和数据修订。",
                             reason_en="Backtest error is high or the estimate is out of range. Check for structural changes and revisions.")
        return
    method, value, errors, folds = fitted
    def fmt(x):
        return f"{x:,.2f}".rstrip("0").rstrip(".") + ("" if ind.unit == "%" else " ") + ind.unit
    ref, base = row["id"], fmt(row["value"])
    unit = "个百分点" if ind.unit == "%" else ind.unit
    en_unit = "percentage points" if ind.unit == "%" else ind.unit
    which = "沿用最近值" if method == "persistence" else "线性趋势"
    en_which = "last observed value" if method == "persistence" else "linear trend"
    metrics = dict(**diagnostics, folds=folds, observations=len(values), mae=errors, forecast_year=year,
                   last_year=last, steps=ahead,
                   zh=[f"[{ref}] 截至 {last} 年为 {base}。以 {len(values)} 个连续完整年度为基础，跨 {ahead} 年推算 {year} 年的年度值。",
                       f"用相同步长做 {folds} 次滚动回测，沿用最近值与线性趋势的平均绝对误差分别为 {errors['persistence']:,.3g} 和 {errors['linear_trend']:,.3g} {unit}。本次采用{which}。"],
                   en=[f"[{ref}] The {last} value was {base}. With {len(values)} consecutive years available, the {year} estimate looks {ahead} years ahead.",
                       f"Across {folds} rolling tests at this horizon, persistence and trend had mean absolute errors of {errors['persistence']:,.3g} and {errors['linear_trend']:,.3g} {en_unit}. Selected the {en_which}."])
    alternative = _linear(values[-10:], ahead) if method == "persistence" else values[-1]
    if ind.low <= alternative <= ind.high and fmt(alternative) != fmt(value):
        other = "线性趋势" if method == "persistence" else "沿用最近值"
        other_en = "linear trend" if method == "persistence" else "last value"
        a, b = map(fmt, sorted((value, alternative)))
        res["comparison"] = dict(method="annual_alternative", alternate=alternative,
            zh=f"作为对照，按{other}推算为 {fmt(alternative)}。若决策门槛落在 {a} 和 {b} 之间，选哪种模型会改变行动，建议等下一次同口径更新再做不可逆投入。这两个点只反映模型分歧。",
            en=f"The alternative ({other_en}) gives {fmt(alternative)}. A decision threshold between {a} and {b} makes the choice model-dependent. Check the next comparable release before committing. These estimates show model disagreement only.")
    recent = diagnostics["recent_mae"]
    metrics["zh"].append(f"单看最近三次回测，沿用最近值的平均绝对误差为 {recent['persistence']:,.3g} {unit}，线性趋势为 {recent['linear_trend']:,.3g} {unit}。"
                          + ("近期表现与整体选择不一致。若两种估计会导致不同决策，先核对最新数据再行动。" if diagnostics["recent_disagreement"] else ""))
    metrics["en"].append(f"Over the latest three tests, mean absolute errors were {recent['persistence']:,.3g} {en_unit} for persistence and {recent['linear_trend']:,.3g} {en_unit} for trend."
                          + (" Recent results favor the other model. Verify new observations if the choice affects the decision." if diagnostics["recent_disagreement"] else ""))
    res["metric"].update(kind="annual_level", target="annual", unit=ind.unit,
                         label_zh=f"{year} 年{ind.zh}", label_en=f"{year} {ind.en}")
    res["primary_metric_label"] = res["metric"]["label_zh"]
    return _result(res, method, value, fmt(value),
                   "假设原有条件延续。年度序列有发布滞后，回测使用当前版本的历史数据，无法估计新事件的影响。",
                   "Assumes stable conditions. Annual observations lag and backtests use today's data vintage. This does not estimate the impact of a new event.",
                   metrics, [ref])
