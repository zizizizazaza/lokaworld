"""Pure-Python Quantitative Economic Models for Loka World 2.0.

Implements three real numerical solvers using ONLY the Python standard library
(`math`, `random`, `statistics`):

1. Input-Output (IO): Leontief technical coefficient matrix A with exact
   Gaussian elimination + partial pivoting solving (I - A) x = dy.
2. Computable General Equilibrium (CGE): Damped Walrasian supply-demand
   tâtonnement equilibrium solver with cross-sector labor/capacity spillovers.
3. Paired Monte Carlo trials on supplied option inputs.

If the requested measure is not identifiable, try a transparent stress test
before falling back to qualitative analysis.
"""

from __future__ import annotations

import math
import random
import statistics
from typing import Any, Dict, List, Optional

from .v2_metrics import metric_for, number, options, plan_id


# ---------------------------------------------------------------------------
# Formatting & normalization helpers
# ---------------------------------------------------------------------------

def format_metric_value(val: float, unit: str = "%") -> str:
    """Format a numerical metric cleanly according to its unit."""
    u = (unit or "%").strip()
    if u in ("%", "pct", "percent"):
        # val is expressed in percentage points (e.g. -31.2 -> "-31%")
        r = round(val, 1)
        sign = "+" if r > 0 else ("-" if r < 0 else "")
        av = abs(r)
        if abs(av - round(av)) < 0.05 or av >= 10:
            return f"{sign}{int(round(av))}%"
        return f"{sign}{av:.1f}%"

    if u in ("$", "USD", "usd"):
        sign = "+" if val > 0 else ("-" if val < 0 else "")
        av = abs(val)
        if av >= 1_000_000:
            return f"{sign}${av / 1_000_000:.2f}M"
        if av >= 10_000:
            return f"{sign}${av / 1_000:.1f}K"
        if av >= 1_000:
            return f"{sign}${av:,.0f}"
        return f"{sign}${av:.1f}"

    if u in ("x", "×", "X"):
        av = abs(val)
        return f"{av:.2f}×"

    if u in ("pt", "pts", "bp", "bps"):
        sign = "+" if val > 0 else ("-" if val < 0 else "")
        av = abs(val)
        return f"{sign}{av:.1f}{u}"

    sign = "+" if val > 0 else ("-" if val < 0 else "")
    return f"{sign}{abs(val):.1f}{u}"


def _safe_float(v: Any, default: float) -> float:
    try:
        f = float(v)
        if math.isnan(f) or math.isinf(f):
            return default
        return f
    except (TypeError, ValueError):
        return default


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _extract_sectors(spec):
    """Require explicit transmission assumptions; never generate missing sectors."""
    raw = spec.get("sectors")
    if raw is None and "requested_metric" not in spec:
        raw = spec.get("cohorts")
    if not isinstance(raw, list) or not 2 <= len(raw) <= 24:
        return []
    sectors = []
    for row in raw:
        if not isinstance(row, dict) or not row.get("name"):
            return []
        w, exp, elas, speed = (number(row.get(k)) for k in ("weight", "exposure", "elasticity", "adaptation_speed"))
        if None in (w, exp, elas, speed) or w <= 0 or abs(exp) > 1.5 or elas <= 0 or not 0 <= speed <= 1:
            return []
        sectors.append(dict(name=str(row["name"]), weight=w, exposure=exp, elasticity=elas,
                            adaptation_speed=speed, switching_friction=1 - speed, kind="cohort"))
    if len({s["name"] for s in sectors}) != len(sectors):
        return []
    total = sum(s["weight"] for s in sectors)
    for sector in sectors:
        sector["weight"] /= total
    return sorted(sectors, key=lambda s: s["name"])


def _extract_plans(spec):
    raw = spec.get("plans")
    return options(raw) if isinstance(raw, list) and len(raw) <= 12 else []


# ---------------------------------------------------------------------------
# 1. Input-Output (Leontief) Solver — Exact Gaussian Elimination w/ Pivoting
# ---------------------------------------------------------------------------

def _solve_linear_system(mat: List[List[float]], rhs: List[float]) -> List[float]:
    """Solve M * x = b via exact Gaussian elimination with partial pivoting."""
    n = len(rhs)
    if n == 0:
        return []
    # Build augmented matrix copy
    aug = [list(map(float, mat[i])) + [float(rhs[i])] for i in range(n)]

    for col in range(n):
        # Partial pivoting: find row with maximum absolute value in column `col`
        pivot_row = col
        max_val = abs(aug[col][col])
        for row in range(col + 1, n):
            v = abs(aug[row][col])
            if v > max_val:
                max_val = v
                pivot_row = row
        if max_val < 1e-12:
            # Strictly diagonally dominant (I - A) should never hit this,
            # but safeguard with tiny Tikhonov regularization.
            aug[col][col] = 1e-6
        elif pivot_row != col:
            aug[col], aug[pivot_row] = aug[pivot_row], aug[col]

        pivot = aug[col][col]
        for row in range(col + 1, n):
            factor = aug[row][col] / pivot
            if factor == 0.0:
                continue
            aug[row][col] = 0.0
            for k in range(col + 1, n + 1):
                aug[row][k] -= factor * aug[col][k]

    # Back-substitution
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        s = aug[i][n]
        for k in range(i + 1, n):
            s -= aug[i][k] * x[k]
        x[i] = s / aug[i][i]
    return x


def _build_io_matrix(
    sectors: List[Dict[str, Any]],
    spillover_scale: float = 1.0,
) -> List[List[float]]:
    """Construct an N x N Leontief technical coefficient matrix A with:
    - 0 <= A[i][j] < 1
    - Every column sum <= 0.78 (< 0.85), ensuring (I - A) is strictly
      diagonally dominant and always invertible.
    """
    n = len(sectors)
    A = [[0.0 for _ in range(n)] for _ in range(n)]

    for j in range(n):
        src = sectors[j]
        # Higher adaptation speed (lower switching friction) means displaced
        # resources/labor spill more intensely into linked sectors.
        outflow_propensity = 0.34 + 0.32 * src["adaptation_speed"]
        raw_col = [0.0] * n
        for i in range(n):
            dst = sectors[i]
            if i == j:
                # Intra-sector feedback loop
                raw_col[i] = 0.06 + 0.06 * dst["weight"]
            else:
                # Cross-sector coupling: larger target weight + higher elasticity
                # + closer index proximity increases spillover absorption.
                proximity = 1.0 / (1.0 + 0.45 * abs(i - j))
                receptivity = dst["weight"] * (0.65 + 0.35 * min(dst["elasticity"], 2.0))
                raw_col[i] = outflow_propensity * receptivity * proximity * spillover_scale

        col_sum = sum(raw_col)
        max_col_sum = 0.76  # strictly < 0.85
        scale = min(1.0, max_col_sum / col_sum) if col_sum > max_col_sum else 1.0
        for i in range(n):
            A[i][j] = round(_clamp(raw_col[i] * scale, 0.0, 0.75), 5)
    return A


def solve_input_output(
    sectors: List[Dict[str, Any]],
    shock_fraction: float,
    *,
    spillover_scale: float = 1.0,
    shock_attenuation: float = 1.0,
) -> Dict[str, Any]:
    """Solve (I - A) x = dy via exact Gaussian elimination with partial pivoting."""
    n = len(sectors)
    A = _build_io_matrix(sectors, spillover_scale=spillover_scale)
    I_minus_A = [
        [(1.0 if i == j else 0.0) - A[i][j] for j in range(n)]
        for i in range(n)
    ]

    # Direct exogenous shock vector dy (in fractional terms, e.g. -0.22)
    dy: List[float] = []
    for s in sectors:
        # Preserve shock direction modulated by sector exposure sign:
        # If shock is negative (-0.25) and exposure is negative (-0.9),
        # sector takes a negative hit (-0.225). If exposure is positive (+0.6),
        # sector benefits from the shock (+0.15).
        direction = -1.0 if s["exposure"] < 0 else 1.0
        if shock_fraction > 0:
            # Positive shock flips natural direction for positively exposed actors
            eff_sign = direction
        else:
            eff_sign = direction
        direct_val = abs(shock_fraction) * abs(s["exposure"]) * eff_sign * shock_attenuation
        dy.append(direct_val)

    x_total = _solve_linear_system(I_minus_A, dy)

    # Compute Leontief inverse columns to report exact output multipliers
    col_multipliers: List[float] = []
    for j in range(n):
        e_j = [1.0 if i == j else 0.0 for i in range(n)]
        col_l = _solve_linear_system(I_minus_A, e_j)
        col_multipliers.append(round(sum(col_l), 3))

    direct_effects: Dict[str, float] = {}
    indirect_spillovers: Dict[str, float] = {}
    total_effects: Dict[str, float] = {}
    sharpest = None
    sharpest_abs = -1.0

    for idx, s in enumerate(sectors):
        name = s["name"]
        d_pct = round(dy[idx] * 100.0, 2)
        t_pct = round(x_total[idx] * 100.0, 2)
        ind_pct = round((x_total[idx] - dy[idx]) * 100.0, 2)
        direct_effects[name] = d_pct
        indirect_spillovers[name] = ind_pct
        total_effects[name] = t_pct

        # Identify sharpest second-order spillover sector (prioritize indirect magnitude)
        score = abs(ind_pct) + 0.15 * abs(t_pct)
        if score > sharpest_abs:
            sharpest_abs = score
            sharpest = {
                "sector": name,
                "direct_pct": d_pct,
                "indirect_pct": ind_pct,
                "total_pct": t_pct,
                "formatted_total": format_metric_value(t_pct, "%"),
                "formatted_indirect": format_metric_value(ind_pct, "%"),
            }

    sum_direct = sum(abs(v) for v in dy)
    sum_total = sum(abs(v) for v in x_total)
    leontief_mult = round(sum_total / max(sum_direct, 1e-6), 3)

    # Headline IO impact: weighted total effect across negatively hit or primary sectors
    cohort_indices = [i for i, s in enumerate(sectors) if s["kind"] == "cohort"] or list(range(n))
    # Pick the most affected primary cohort as the headline anchor
    primary_idx = max(cohort_indices, key=lambda i: abs(x_total[i]))
    headline_pct = round(x_total[primary_idx] * 100.0, 2)

    return {
        "model": "io",
        "sector_names": [s["name"] for s in sectors],
        "matrix_a": [[round(v, 3) for v in row] for row in A],
        "column_multipliers": {sectors[i]["name"]: col_multipliers[i] for i in range(n)},
        "direct_effects": direct_effects,
        "indirect_spillovers": indirect_spillovers,
        "total_effects": total_effects,
        "leontief_multiplier": leontief_mult,
        "sharpest_spillover": sharpest,
        "primary_sector": sectors[primary_idx]["name"],
        "headline_pct": headline_pct,
    }


# ---------------------------------------------------------------------------
# 2. CGE (Walrasian General Equilibrium) Solver
# ---------------------------------------------------------------------------

def solve_cge(
    sectors: List[Dict[str, Any]],
    shock_fraction: float,
    *,
    spillover_scale: float = 1.0,
    shock_attenuation: float = 1.0,
    max_iter: int = 60,
    tol: float = 1e-4,
) -> Dict[str, Any]:
    """Walrasian supply-demand equilibrium solver via damped tâtonnement:

        p_{t+1} = p_t * (D(p_t) / S(p_t))^alpha

    Explicitly models labor/capacity displacement spilling from negatively
    shocked sectors into lower-friction adjacent sectors, expanding supply and
    compressing equilibrium wages/prices.
    """
    n = len(sectors)
    base_q = [max(0.05, s["weight"]) for s in sectors]
    eps_d = [_clamp(0.55 + 0.55 * s["elasticity"], 0.45, 2.2) for s in sectors]
    eps_s = [_clamp(0.35 + 0.40 * s["adaptation_speed"], 0.25, 1.35) for s in sectors]

    # Step 1: Direct demand & supply shifters from the exogenous shock
    delta_d = [0.0] * n
    delta_s = [0.0] * n
    displaced_pool = 0.0

    for i, s in enumerate(sectors):
        mag = abs(shock_fraction) * abs(s["exposure"]) * shock_attenuation
        if s["exposure"] < 0:
            # Negatively exposed sector experiences demand contraction or displacement
            delta_d[i] = -_clamp(mag * 0.72, 0.0, 0.65)
            # Displaced workers/capacity enter the cross-sector spillover pool
            displaced_pool += base_q[i] * mag * s["adaptation_speed"] * spillover_scale
        else:
            # Positively exposed sector (e.g., new tech / winning operator) expands demand & capacity
            delta_d[i] = _clamp(mag * 0.68, 0.0, 0.75)
            delta_s[i] = _clamp(mag * 0.22, 0.0, 0.45)

    # Step 2: Reallocate displaced labor/capacity into low-friction absorbing cohorts
    absorbers = [i for i, s in enumerate(sectors) if s["kind"] == "cohort"] or list(range(n))
    absorb_weights = [
        (sectors[i]["adaptation_speed"] ** 1.2) * (0.5 + 0.5 * sectors[i]["elasticity"])
        for i in absorbers
    ]
    total_aw = sum(absorb_weights) or 1.0
    for idx_pos, i in enumerate(absorbers):
        inflow = displaced_pool * (absorb_weights[idx_pos] / total_aw)
        # Supply surge relative to sector's baseline capacity
        delta_s[i] += _clamp(inflow / max(base_q[i], 0.05), 0.0, 0.85)

    # Cross-price substitution elasticities sigma_{ik} (small, bounded for stability)
    sigma = [[0.0 for _ in range(n)] for _ in range(n)]
    for i in range(n):
        for k in range(n):
            if i != k:
                sigma[i][k] = round(0.06 * sectors[k]["weight"] * spillover_scale, 5)

    # Step 3: Walrasian damped price iteration
    prices = [1.0] * n
    alpha = 0.28
    converged = False
    iters = 0
    max_excess = 1.0
    prev_excess = float("inf")

    for it in range(1, max_iter + 1):
        iters = it
        demands = [0.0] * n
        supplies = [0.0] * n
        excess_ratios = [0.0] * n

        for i in range(n):
            cross_term = 1.0
            for k in range(n):
                if k != i and sigma[i][k] > 0:
                    cross_term *= prices[k] ** sigma[i][k]
            d_i = base_q[i] * max(0.15, 1.0 + delta_d[i]) * (prices[i] ** (-eps_d[i])) * cross_term
            s_i = base_q[i] * max(0.15, 1.0 + delta_s[i]) * (prices[i] ** eps_s[i])
            demands[i] = max(1e-6, d_i)
            supplies[i] = max(1e-6, s_i)
            excess_ratios[i] = abs(demands[i] - supplies[i]) / max(supplies[i], 1e-6)

        max_excess = max(excess_ratios)
        if max_excess < tol:
            converged = True
            break

        # Adaptive damping if excess demand didn't decrease
        if max_excess > prev_excess:
            alpha = max(0.08, alpha * 0.72)
        prev_excess = max_excess

        new_prices = [1.0] * n
        for i in range(n):
            ratio = _clamp(demands[i] / supplies[i], 0.2, 5.0)
            new_prices[i] = _clamp(prices[i] * (ratio ** alpha), 0.18, 4.5)
        prices = new_prices

    # Final cleared quantities & revenue/margin shifts
    eq_prices: Dict[str, float] = {}
    price_changes_pct: Dict[str, float] = {}
    quantity_shifts_pct: Dict[str, float] = {}
    margin_shifts_pct: Dict[str, float] = {}

    for i, s in enumerate(sectors):
        name = s["name"]
        cross_term = 1.0
        for k in range(n):
            if k != i and sigma[i][k] > 0:
                cross_term *= prices[k] ** sigma[i][k]
        d_i = base_q[i] * max(0.15, 1.0 + delta_d[i]) * (prices[i] ** (-eps_d[i])) * cross_term
        s_i = base_q[i] * max(0.15, 1.0 + delta_s[i]) * (prices[i] ** eps_s[i])
        q_clear = 0.5 * (d_i + s_i)

        p_chg = (prices[i] - 1.0) * 100.0
        q_chg = (q_clear / base_q[i] - 1.0) * 100.0
        m_chg = ((prices[i] * q_clear) / base_q[i] - 1.0) * 100.0

        eq_prices[name] = round(prices[i], 4)
        price_changes_pct[name] = round(p_chg, 2)
        quantity_shifts_pct[name] = round(q_chg, 2)
        margin_shifts_pct[name] = round(m_chg, 2)

    cohort_indices = [i for i, s in enumerate(sectors) if s["kind"] == "cohort"] or list(range(n))
    primary_idx = max(cohort_indices, key=lambda i: abs(price_changes_pct[sectors[i]["name"]]))
    primary_name = sectors[primary_idx]["name"]
    headline_price_pct = price_changes_pct[primary_name]

    return {
        "model": "cge",
        "converged": converged,
        "iterations": iters,
        "max_excess_demand": round(max_excess, 6),
        "equilibrium_prices": eq_prices,
        "price_changes_pct": price_changes_pct,
        "quantity_shifts_pct": quantity_shifts_pct,
        "wage_or_margin_shifts_pct": margin_shifts_pct,
        "primary_sector": primary_name,
        "headline_price_shift_pct": headline_price_pct,
    }


# ---------------------------------------------------------------------------
# 3. Paired scenario sampling
# ---------------------------------------------------------------------------

def _percentile(values, q):
    position = (len(values) - 1) * q
    lo, hi = math.floor(position), math.ceil(position)
    return values[lo] + (values[hi] - values[lo]) * (position - lo)


def solve_monte_carlo(
    sectors: List[Dict[str, Any]],
    base_headline_pct: float,
    plans: List[Dict[str, Any]],
    *,
    trials: int = 1000,
    seed: int = 42,
    spillover_scale: float = 1.0,
    diagnostics: bool = False,
) -> Dict[str, Any]:
    """Paired draws, using the same demand shock across options and seeds per option.

    base_return is expected gross cash received at the given conversion rate, cost
    is total paid, both over the same horizon. Risk is a user-specified relative
    dispersion. A zero risk means no randomness. Ties share first place.
    """
    plans = sorted(plans, key=lambda p: str(p.get("id") or plan_id(p["label"])))
    shared = random.Random(seed)
    market = [shared.gauss(0, 1) for _ in range(trials)]
    paths = []
    for plan in plans:
        rng = random.Random(f"{seed}:{plan.get('id') or plan_id(plan['label'])}")
        risk = plan["risk"]
        conversion = plan["conversion"]
        nets = []
        for shared_draw in market:
            # Unit normal demand innovation with shared and idiosyncratic components.
            draw = (shared_draw + rng.gauss(0, 1)) / math.sqrt(2)
            rate = _clamp(conversion * (1 + risk * draw), 0, 1)
            receipts = plan["base_return"] * (rate / conversion)
            paid = plan["cost"] * max(0, 1 + risk * rng.gauss(0, 1))
            nets.append(round(receipts - paid, 2))
        paths.append(nets)

    wins = [0.0] * len(plans)
    maxima = []
    for values in zip(*paths):
        top = max(values)
        if diagnostics:
            maxima.append(top)
        tied = values.count(top)
        for i, val in enumerate(values):
            if val == top:
                wins[i] += 1 / tied

    rows = []
    if diagnostics and len(plans) > 1:
        from .v2_probability import paired_returns
        comparison = paired_returns(plans, paths, plans[0].get("currency") or "")
    for plan, series, wins_count in zip(plans, paths, wins):
        series.sort()
        rows.append({
            "id": plan.get("id") or plan_id(plan["label"]), "label": plan["label"],
            "win_rate": wins_count * 100 / trials,
            "rank_prob": wins_count / trials,
            "loss_prob": sum(v < 0 for v in series) / trials,
            "positive_prob": sum(v > 0 for v in series) / trials,
            "median_outcome": round(_percentile(series, .5), 2),
            "mean_outcome": round(statistics.fmean(series), 2),
            "p10": round(_percentile(series, .10), 2), "p90": round(_percentile(series, .90), 2),
        })
    rows.sort(key=lambda p: (-p["win_rate"], p["id"]))
    best = rows[0] if rows and (len(rows) == 1 or rows[0]["win_rate"] > rows[1]["win_rate"]) else None
    extra = {}
    if diagnostics and len(plans) > 1:
        from .v2_decisions import paired_downside
        demand = market if any(p["risk"] and p["base_return"] for p in plans) else None
        extra["statistics"] = paired_downside(maxima, demand)
        extra["comparison"] = comparison
    return {**extra, "model": "mc", "trials": trials, "seed": seed, "plan_comparison": rows,
            "winning_plan": best, "runner_up": rows[1] if best and len(rows) > 1 else None,
            **{k: best[key] if best else None for k, key in (
                ("p10", "p10"), ("p50", "median_outcome"), ("p90", "p90"), ("mean", "mean_outcome"))}}


def _display(value, metric):
    unit = metric["unit"]
    if metric["kind"] in ("probability", "rank_probability"):
        return f"{value:.1f}".removesuffix(".0") + "%"
    if metric["kind"] == "amount":
        symbol = {"USD": "$", "CNY": "¥", "EUR": "€"}.get(unit, unit + " ")
        return ("-" if value < 0 else "") + symbol + f"{abs(value):,.2f}".removesuffix(".00")
    if metric["kind"] == "duration":
        return f"{value:g} mo"
    return f"{value:+.2f}".removesuffix(".00") + "%"


def _empty(metric, rounds, seed):
    metric.update(status="insufficient",
                  reason_zh="缺少与目标匹配的基准数据或计算方法。请先明确可观察的结果和对照条件。",
                  reason_en="No grounded baseline or calculation for this outcome. Define a measurable result and a comparison first.")
    if metric["target"] in ("positive", "rank", "net"):
        metric.update(reason_zh="需要各方案同期实收、实付和统一币种。估计概率还需给出转化率和波动假设。预算不等于成本。",
                      reason_en="Provide receipts and spending in a common currency over the same period. For probabilities also specify conversion and volatility. A budget is not a cost.")
    if metric["target"] == "survival":
        metric.update(reason_zh="请先定义存活标准，提供各群体基期人数、期末仍达标人数及对照情景。不能从产出变化直接推出存活率。",
                      reason_en="Define survival and supply starting and qualifying end counts by group and a control scenario. Output changes cannot establish survival.")
    if metric["target"] == "probability_change":
        metric.update(reason_zh="请提供相同口径的基准概率和对照情景概率，并明确比较百分点还是相对变化。",
                      reason_en="Supply comparable baseline and alternative probabilities. Specify percentage points or relative change.")
    return dict(metric=metric, seed=seed, rounds=rounds, models_used=[], io=None, cge=None, mc=None,
                primary_metric_label=metric["label_zh"], headline_num=None, headline_formatted="",
                bars_numeric=[], plan_comparison=[], sensitivity_grid=[], round_trajectory=[],
                tone="muted", is_win_rate=False, sectors=[])


def _present(res, rows, reason_zh, reason_en, status="scenario"):
    """Rows contain comparable options only. Never pad charts with unrelated data."""
    metric = res["metric"]
    metric.update(status=status, reason_zh=reason_zh, reason_en=reason_en)
    lower_wins = metric["kind"] == "duration"
    rows.sort(key=lambda p: (p["raw_num"] if lower_wins else -p["raw_num"], p["id"]))
    max_abs = max(abs(r["raw_num"]) for r in rows) or 1
    prob = metric["kind"] in ("rank_probability", "probability")
    for row in rows:
        value = row["raw_num"]
        row.update(val=_display(value, metric),
                   pct=round(value if prob else abs(value) / max_abs * 100, 1),
                   tone="neg" if value < 0 else "blue" if value == rows[0]["raw_num"] else "muted")
    first = rows[0]
    res.update(headline_num=first["raw_num"], headline_formatted=first["val"], tone=first["tone"],
               bars_numeric=rows, is_win_rate=prob,
               headline_ids=[r["id"] for r in rows if r["val"] == first["val"]])
    if len(res["headline_ids"]) > 1:
        metric["reason_zh"] += " 有并列结果，无唯一第一名。"
        metric["reason_en"] += " Tied results, no unique leader."
    # These are discussion rounds, not interpolated measurements.
    res["round_trajectory"] = [
        dict(round=i, label=f"R{i}", metric_num=None, formatted_val="", turning_point=False)
        for i in range(1, res["rounds"] + 1)
    ]
    return res


def _cash_schedule(res, plans):
    metric = res["metric"]
    h = metric["horizon"]
    months = int(h[:-1]) * (12 if h.endswith("y") else 1) if h.endswith(("m", "y")) and h[:-1].isdigit() else 0
    if h == "52w":
        months = 12
    if not months or not metric["currency"]:
        return res
    rows = []
    for p in plans:
        values = p.get("monthly_cashflows")
        if not isinstance(values, list) or len(values) != months or any(number(x) is None for x in values):
            return res
        total, first = 0, None
        for i, amount in enumerate(values, 1):
            total += round(float(amount) * 100)
            if total >= 0 and first is None:
                first = i
        if metric["target"] == "payback" and (first is None or float(values[0]) >= 0):
            metric.update(reason_zh="无法统一比较回本时间，请核实初期支出以及期限内是否已回本。",
                          reason_en="Check initial spending and whether each option recovered its cost within the horizon.")
            return res
        rows.append(dict(id=p["id"], label=p["label"], raw_num=first if metric["target"] == "payback" else total / 100))
    res.update(models_used=["cashflow"])
    return _present(res, rows, "按所给月度净现金流逐月累加，回本月指累计额首次不小于零的月份。",
                    "Supplied monthly net flows are accumulated. Payback is the first nonnegative cumulative balance.", "computed")


def _compare(res, plans):
    metric = res["metric"]
    target = metric["target"]
    if not plans or (target == "rank" and len(plans) < 2):
        return res
    if any(p.get("currency") and str(p["currency"]).upper() != metric["currency"] for p in plans):
        return res
    if target in ("net", "payback") and any("monthly_cashflows" in p for p in plans):
        return _cash_schedule(res, plans)
    if target not in ("positive", "rank", "net"):
        return res
    for p in plans:
        for key in ("base_return", "cost"):
            p[key] = number(p.get(key))
            if p[key] is None or p[key] < 0:
                return res
    if target == "net":
        if not metric["currency"]:
            return res
        res.update(models_used=["cashflow"], plan_comparison=plans)
        rows = [dict(id=p["id"], label=p["label"], raw_num=round(p["base_return"] - p["cost"], 2)) for p in plans]
        return _present(res, rows, "同一期间实收减实付，未计入个人工时的机会成本。",
                        "Receipts less spending for the same period, excluding the opportunity cost of unpaid work.", "computed")

    for p in plans:
        p["risk"] = number(p.get("risk"))
        p["conversion"] = number(p.get("conversion"))
        if p["risk"] is None or not 0 <= p["risk"] <= 1 or not p["conversion"] or not 0 < p["conversion"] <= 1:
            return res

    key = "positive_prob" if target == "positive" else "rank_prob"
    mc = solve_monte_carlo([], 0, plans, seed=res["seed"], diagnostics=True)
    if "comparison" in mc:
        res["comparison"] = mc.pop("comparison")
    if "statistics" in mc:
        res["statistics"] = mc.pop("statistics")
    res.update(models_used=["mc"], mc=mc, plan_comparison=mc["plan_comparison"])
    rows = [dict(id=p["id"], label=p["label"], raw_num=round(100 * p[key], 1)) for p in mc["plan_comparison"]]
    zh, en = (("统计实收严格大于实付的路径比例，打平不计成功。", "Only receipts strictly above spending count as success.")
              if target == "positive" else
              ("比较同一路径净收益，并列均分第一名。全亏也可排第一。", "Compare paired net returns and split ties equally. Even a loss may rank first."))
    _present(res, rows, zh + "依据所给参数模拟 1,000 次，转化率含共同需求波动，支出独立波动。属于条件情景。",
             en + " 1,000 conditional trials use shared demand variation in conversion and independent spending shocks.")
    # Same draws and fixed headline option as baseline. Test increases in total cost only.
    leader = rows[0]
    if len(res["headline_ids"]) == 1 and next(p["cost"] for p in plans if p["id"] == leader["id"]) > 0:
        res.update(axis_label_zh=f"{leader['label']} 总支出增幅", axis_label_en=f"{leader['label']} spending increase")
        for pct in (0, 25, 50, 75, 100):
            value = leader["raw_num"]
            comparison = {r["id"]: r["raw_num"] for r in rows}
            if pct:
                amended = [dict(p, cost=p["cost"] * (1 + pct / 100)) if p["id"] == leader["id"] else p for p in plans]
                rerun = solve_monte_carlo([], 0, amended, seed=res["seed"])
                comparison = {p["id"]: round(p[key] * 100, 1) for p in rerun["plan_comparison"]}
                value = comparison[leader["id"]]
            # Compare within the same rerun. Ranking probabilities of the
            # unaffected plans can also move when the leader's costs rise.
            best = max(comparison.values())
            ahead = [r for r in rows if comparison[r["id"]] == best and best > value]
            zh_note = f"{leader['label']} 支出增加 {pct}%，其他假设不变。" if pct else "基准情景，所有方案维持原假设。"
            en_note = f"Spending on {leader['label']} rises by {pct}% with all other inputs held fixed." if pct else "Baseline with the original inputs."
            if ahead:
                names = ", ".join(r["label"] for r in ahead)
                zh_note += f"此时 {names} 为 {_display(best, metric)}，高于 {leader['label']} 的 {_display(value, metric)}。"
                en_note += f" The estimate for {names} is {_display(best, metric)}, above {_display(value, metric)} for {leader['label']}."
            res["sensitivity_grid"].append(dict(
                pct=pct, headline_num=value, formatted_val=_display(value, metric),
                values_by_plan=comparison, overtaken=bool(ahead), note_zh=zh_note, note_en=en_note))
        from .v2_decisions import cost_boundary
        boundary = cost_boundary(res, plans)
        if boundary:
            res["cost_boundary"] = boundary
    return res


def _solve_requested_metric(
    world_spec: Dict[str, Any],
    models: Optional[List[str]] = None,
    rounds: int = 6,
    seed: int = 42,
) -> Dict[str, Any]:
    spec = world_spec or {}
    metric = metric_for(spec)
    res = _empty(metric, max(2, min(24, rounds)), seed)
    raw_models = {str(m).lower() for m in (models or ["io", "cge"])}
    if spec.get("plans"):
        if any(isinstance(p, dict) and "sales" in p for p in spec["plans"]):
            from .v2_decisions import sales_paths
            plans = _extract_plans(spec)
            if len(plans) == len(spec["plans"]):
                sales_paths(dict(spec, plans=plans), res)
            return res
        _compare(res, _extract_plans(spec))
        # Legacy direct calls may request extra diagnostics alongside financial results.
        if "requested_metric" in spec or not res["bars_numeric"]:
            return res
    elif metric["target"] not in ("price", "output"):
        return res

    shock = number(spec.get("shock_magnitude"))
    if shock is None or spec.get("shock_unit", "%") != "%" or abs(shock) > 100:
        return res
    if abs(shock) > 1:
        shock /= 100
    sectors = _extract_sectors(spec)
    if not sectors:
        return res
    io = solve_input_output(sectors, shock) if "io" in raw_models else None
    cge = solve_cge(sectors, shock) if "cge" in raw_models else None
    res.update(io=io, cge=cge, sectors=sectors, shock_magnitude_fraction=shock, shock_unit="%")
    res["models_used"].extend(k for k in ("io", "cge") if res[k])
    if spec.get("plans"):
        return res
    if metric["target"] == "price" and cge and cge["converged"]:
        estimates = cge["price_changes_pct"]
    elif metric["target"] == "output" and io:
        estimates = io["total_effects"]
    else:
        return res
    rows = [dict(id=plan_id(k), label=k, raw_num=v) for k, v in estimates.items()]
    # A single headline must correspond to the actual target, not the largest effect.
    target = str(spec.get("target") or "")
    if target:
        rows = [r for r in rows if r["label"].casefold() == target.casefold()]
        if not rows:
            return res
    result = _present(res, rows, "按给定基准和行业传导假设测算各组相对变化。",
                      "Changes are relative to the supplied baseline under sector transmission assumptions.")
    if len(rows) > 1:
        result.update(headline_num=None, headline_formatted="", headline_ids=[])
    return result


def run_economic_models(world_spec, models=None, rounds=6, seed=42):
    """Prefer the requested measure. Never reinterpret a scenario range as a probability."""
    from .v2_scenarios import apply_evidence_tier
    from .v2_statistics import estimate
    result = _solve_requested_metric(world_spec, models=models, rounds=rounds, seed=seed)
    result = apply_evidence_tier(world_spec or {}, estimate(world_spec or {}, result))
    from .v2_probability import attach
    attach(world_spec or {}, result)
    return result
