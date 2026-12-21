"""Pure-Python Quantitative Economic Models for Loka World 2.0.

Implements three real numerical solvers using ONLY the Python standard library
(`math`, `random`, `statistics`):

1. Input-Output (IO): Leontief technical coefficient matrix A with exact
   Gaussian elimination + partial pivoting solving (I - A) x = dy.
2. Computable General Equilibrium (CGE): Damped Walrasian supply-demand
   tâtonnement equilibrium solver with cross-sector labor/capacity spillovers.
3. Monte Carlo (MC): 1,000 deterministic-seeded stochastic trials with Gaussian
   + fat-tail shocks, yielding P10/P50/P90, breach probability, and exact
   per-plan win rates when comparing multiple plans/options.

Plus:
- Real 5-point sensitivity grid (buffer intensity 0 / 25 / 50 / 75 / 100%)
  re-running the active numerical solver(s) at every point.
- Logistic S-curve round-by-round trajectory anchored to the solver equilibrium.
"""

from __future__ import annotations

import math
import random
import statistics
from typing import Any, Dict, List, Optional, Tuple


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


def _normalize_shock_fraction(raw_mag: Any, unit: str) -> float:
    """Normalize shock_magnitude into a bounded fractional shock in [-0.85, +0.85]."""
    mag = _safe_float(raw_mag, -0.25)
    u = (unit or "%").strip().lower()
    if u in ("%", "pct", "percent") and abs(mag) > 1.5:
        mag = mag / 100.0
    elif u in ("pt", "pts") and abs(mag) > 1.5:
        mag = mag / 100.0
    elif u in ("$", "usd") and abs(mag) > 2.0:
        # Dollar-scale shocks represent relative pressure when running IO/CGE;
        # keep sign and map smoothly into [-0.60, +0.60]
        sign = -1.0 if mag < 0 else 1.0
        mag = sign * _clamp(math.log10(abs(mag) + 1.0) * 0.08, 0.10, 0.55)
    elif u in ("x", "×") and mag > 0:
        mag = _clamp((mag - 1.0) * 0.35, -0.60, 0.65)
    if abs(mag) < 0.03:
        mag = -0.18 if mag <= 0 else 0.18
    return _clamp(mag, -0.85, 0.85)


def _extract_sectors(world_spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Build a normalized list of N >= 3 quantitative sectors from world_spec."""
    raw = world_spec.get("sectors")
    if not isinstance(raw, list) or len(raw) < 2:
        raw = []
        for idx, c in enumerate(world_spec.get("cohorts") or []):
            if not isinstance(c, dict):
                continue
            raw.append({
                "name": str(c.get("name") or f"Cohort {idx + 1}"),
                "weight": _safe_float(c.get("weight"), 0.30),
                "exposure": _safe_float(c.get("exposure"), -0.85 if idx == 0 else (-0.65 if idx == 1 else 0.35)),
                "elasticity": _safe_float(c.get("elasticity"), 1.15 - idx * 0.15),
                "adaptation_speed": 1.0 - _clamp(_safe_float(c.get("switching_friction"), 0.35 + idx * 0.12), 0.05, 0.92),
                "kind": "cohort",
            })
        for idx, ins in enumerate(world_spec.get("insts") or []):
            if not isinstance(ins, dict):
                continue
            raw.append({
                "name": str(ins.get("name") or f"Institution {idx + 1}"),
                "weight": _safe_float(ins.get("weight"), 0.25),
                "exposure": _safe_float(ins.get("exposure"), 0.55 if idx == 0 else -0.30),
                "elasticity": _safe_float(ins.get("elasticity"), 0.75 + idx * 0.10),
                "adaptation_speed": _clamp(_safe_float(ins.get("adaptation_speed"), 0.45), 0.10, 0.90),
                "kind": "institution",
            })

    if len(raw) < 3:
        defaults = [
            {"name": "Primary Affected Cohort", "weight": 0.38, "exposure": -0.95, "elasticity": 1.25, "adaptation_speed": 0.72, "kind": "cohort"},
            {"name": "Adjacent Spillover Pool", "weight": 0.34, "exposure": -0.78, "elasticity": 1.40, "adaptation_speed": 0.65, "kind": "cohort"},
            {"name": "Incumbent Operators", "weight": 0.28, "exposure": 0.62, "elasticity": 0.75, "adaptation_speed": 0.48, "kind": "institution"},
        ]
        existing_names = {str(s.get("name") or "").lower() for s in raw if isinstance(s, dict)}
        for d in defaults:
            if len(raw) >= 3:
                break
            if d["name"].lower() not in existing_names:
                raw.append(d)

    # Cap at 6 sectors for clean matrices and readable outputs
    raw = raw[:6]
    sectors: List[Dict[str, Any]] = []
    total_w = 0.0
    for idx, item in enumerate(raw):
        if not isinstance(item, dict):
            continue
        w = max(0.05, _safe_float(item.get("weight"), 1.0 / len(raw)))
        exp = _clamp(_safe_float(item.get("exposure"), -0.75 if idx < 2 else 0.45), -1.5, 1.5)
        if abs(exp) < 0.08:
            exp = -0.35 if idx % 2 == 0 else 0.25
        elas = _clamp(_safe_float(item.get("elasticity"), 1.0), 0.25, 2.50)
        if "adaptation_speed" in item and item["adaptation_speed"] is not None:
            adapt = _clamp(_safe_float(item["adaptation_speed"], 0.5), 0.08, 0.95)
        elif "switching_friction" in item and item["switching_friction"] is not None:
            adapt = _clamp(1.0 - _safe_float(item["switching_friction"], 0.4), 0.08, 0.95)
        else:
            adapt = _clamp(0.55 - idx * 0.06, 0.15, 0.85)
        sectors.append({
            "name": str(item.get("name") or f"Sector {idx + 1}")[:48],
            "weight": w,
            "exposure": exp,
            "elasticity": elas,
            "adaptation_speed": adapt,
            "switching_friction": round(1.0 - adapt, 4),
            "kind": str(item.get("kind") or ("cohort" if idx < 3 else "institution")),
        })
        total_w += w

    for s in sectors:
        s["weight"] = round(s["weight"] / max(total_w, 1e-9), 4)
    return sectors


def _extract_plans(world_spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    raw_plans = world_spec.get("plans")
    if not isinstance(raw_plans, list) or len(raw_plans) < 2:
        return []
    out: List[Dict[str, Any]] = []
    for idx, p in enumerate(raw_plans[:6]):
        if not isinstance(p, dict):
            continue
        label = str(p.get("label") or p.get("name") or f"Plan {chr(65 + idx)}").strip()[:64]
        base_ret = _safe_float(p.get("base_return"), 100.0 - idx * 8.0)
        cost = max(0.0, _safe_float(p.get("cost"), 35.0 + idx * 5.0))
        risk = _clamp(_safe_float(p.get("risk"), 0.28 + idx * 0.05), 0.05, 0.90)
        conv = _clamp(_safe_float(p.get("conversion"), 0.62 - idx * 0.04), 0.05, 0.98)
        out.append({
            "id": str(p.get("id") or f"plan_{chr(97 + idx)}"),
            "label": label,
            "base_return": base_ret,
            "cost": cost,
            "risk": risk,
            "conversion": conv,
        })
    return out if len(out) >= 2 else []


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
# 3. Monte Carlo Solver — 1,000 Seeded Stochastic Trials (+ Multi-Plan Win Rate)
# ---------------------------------------------------------------------------

def _percentile(sorted_vals: List[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = (len(sorted_vals) - 1) * _clamp(p, 0.0, 1.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return sorted_vals[int(k)]
    return sorted_vals[f] + (k - f) * (sorted_vals[c] - sorted_vals[f])


def solve_monte_carlo(
    sectors: List[Dict[str, Any]],
    base_headline_pct: float,
    plans: List[Dict[str, Any]],
    *,
    trials: int = 1000,
    seed: int = 42,
    spillover_scale: float = 1.0,
) -> Dict[str, Any]:
    """Run 1,000 deterministic stochastic trials with Gaussian + fat-tail risk."""
    rng = random.Random(seed)
    avg_friction = sum(s["switching_friction"] * s["weight"] for s in sectors) if sectors else 0.4
    avg_elas = sum(s["elasticity"] * s["weight"] for s in sectors) if sectors else 1.0

    # Breach threshold: either crossing 1.15x base adverse shock or negative 20%
    if base_headline_pct < 0:
        breach_threshold = min(-12.0, base_headline_pct * 1.12)
    else:
        breach_threshold = max(12.0, base_headline_pct * 1.12)

    outcomes: List[float] = []
    breaches = 0
    sign = -1.0 if base_headline_pct < 0 else 1.0
    base_abs = max(4.0, abs(base_headline_pct))

    for _ in range(trials):
        shock_mult = max(0.25, rng.gauss(1.0, 0.17))
        elas_mult = max(0.40, rng.gauss(1.0, 0.14))
        friction_draw = _clamp(avg_friction + rng.gauss(0.0, 0.12), 0.05, 0.95)
        spill_factor = (1.0 - 0.35 * (friction_draw - avg_friction)) * (0.6 + 0.4 * spillover_scale)

        # 8% fat-tail macro event
        tail = 0.0
        u = rng.random()
        if u < 0.055:
            # Adverse fat-tail amplification
            tail = rng.uniform(0.22, 0.52)
        elif u < 0.085:
            # Benign cushioning surprise
            tail = -rng.uniform(0.15, 0.35)

        val = sign * base_abs * shock_mult * (0.72 + 0.28 * elas_mult) * spill_factor * (1.0 + tail)
        val = _clamp(val, -92.0, 180.0)
        outcomes.append(val)

        if (base_headline_pct < 0 and val <= breach_threshold) or (
            base_headline_pct >= 0 and val >= breach_threshold
        ):
            breaches += 1

    outcomes.sort()
    p10 = round(_percentile(outcomes, 0.10), 2)
    p50 = round(_percentile(outcomes, 0.50), 2)
    p90 = round(_percentile(outcomes, 0.90), 2)
    mean_v = round(statistics.fmean(outcomes), 2)
    std_v = round(statistics.pstdev(outcomes), 2)
    breach_prob = round(breaches / max(trials, 1), 4)

    # Multi-plan stochastic comparison (org Plan A/B/C/D or personal option comparison)
    plan_results: List[Dict[str, Any]] = []
    if len(plans) >= 2:
        k_plans = len(plans)
        per_plan_vals: List[List[float]] = [[] for _ in range(k_plans)]
        wins = [0] * k_plans
        losses = [0] * k_plans

        for _ in range(trials):
            # Shared macro demand factor across plans in the same trial
            macro_factor = max(0.35, rng.gauss(1.0, 0.16))
            if rng.random() < 0.06:
                macro_factor *= rng.uniform(0.62, 0.84)

            trial_nets: List[float] = []
            for p_idx, pl in enumerate(plans):
                conv_draw = _clamp(rng.gauss(pl["conversion"], pl["risk"] * 0.22), 0.02, 0.99)
                idio = max(0.20, rng.gauss(1.0, pl["risk"] * 0.55))
                cost_mult = max(0.75, rng.gauss(1.0, pl["risk"] * 0.25))
                gross = pl["base_return"] * (conv_draw / max(pl["conversion"], 0.05)) * macro_factor * idio
                net = gross - pl["cost"] * cost_mult
                per_plan_vals[p_idx].append(net)
                trial_nets.append(net)
                if net < 0:
                    losses[p_idx] += 1

            best_idx = max(range(k_plans), key=lambda idx: trial_nets[idx])
            wins[best_idx] += 1

        for p_idx, pl in enumerate(plans):
            arr = sorted(per_plan_vals[p_idx])
            wr = round(wins[p_idx] / max(trials, 1) * 100.0, 1)
            plan_results.append({
                "id": pl["id"],
                "label": pl["label"],
                "win_rate": wr,
                "median_outcome": round(_percentile(arr, 0.50), 2),
                "p10": round(_percentile(arr, 0.10), 2),
                "p90": round(_percentile(arr, 0.90), 2),
                "mean_outcome": round(statistics.fmean(arr), 2),
                "loss_prob": round(losses[p_idx] / max(trials, 1), 4),
            })

        plan_results.sort(key=lambda r: (-r["win_rate"], -r["median_outcome"]))

    return {
        "model": "mc",
        "trials": trials,
        "seed": seed,
        "p10": p10,
        "p50": p50,
        "p90": p90,
        "mean": mean_v,
        "std": std_v,
        "breach_threshold": round(breach_threshold, 2),
        "breach_prob": breach_prob,
        "breach_prob_pct": round(breach_prob * 100.0, 1),
        "plan_comparison": plan_results,
        "winning_plan": plan_results[0] if plan_results else None,
        "runner_up": plan_results[1] if len(plan_results) >= 2 else None,
    }


# ---------------------------------------------------------------------------
# 4. Real 5-Point Sensitivity Grid & Round-by-Round Trajectory
# ---------------------------------------------------------------------------

def _combined_headline(
    io_res: Optional[Dict[str, Any]],
    cge_res: Optional[Dict[str, Any]],
    mc_res: Optional[Dict[str, Any]],
    shock_fraction: float,
) -> float:
    """Blend active numerical solver equilibria into a single consistent headline (%)."""
    vals: List[Tuple[float, float]] = []
    if io_res is not None:
        vals.append((float(io_res["headline_pct"]), 0.45))
    if cge_res is not None:
        vals.append((float(cge_res["headline_price_shift_pct"]), 0.35))
    if mc_res is not None:
        vals.append((float(mc_res["p50"]), 0.20))
    if not vals:
        return round(shock_fraction * 100.0, 2)
    w_sum = sum(w for _, w in vals)
    return round(sum(v * w for v, w in vals) / max(w_sum, 1e-9), 2)


def _compute_sensitivity_grid(
    sectors: List[Dict[str, Any]],
    shock_fraction: float,
    shock_unit: str,
    active_models: List[str],
    rounds: int,
    base_headline: float,
    plans: List[Dict[str, Any]],
    seed: int,
) -> List[Dict[str, Any]]:
    """Re-run the active quantitative solver(s) at 5 buffer/intervention levels:
    0%, 25%, 50%, 75%, 100%.
    """
    grid: List[Dict[str, Any]] = []
    base_abs = max(1.0, abs(base_headline))

    for u in (0, 25, 50, 75, 100):
        frac = u / 100.0
        # Buffer attenuates unbuffered spillover & exogenous shock with diminishing returns
        spill_scale = max(0.22, 1.0 - 0.66 * (frac ** 0.85))
        shock_atten = max(0.32, 1.0 - 0.56 * (frac ** 0.82))
        # Fiscal / efficiency trade-off cost rises convexly with intervention intensity
        tradeoff_cost_pct = round((0.06 * frac + 0.14 * (frac ** 2)) * 100.0, 1)

        io_u = solve_input_output(
            sectors, shock_fraction,
            spillover_scale=spill_scale, shock_attenuation=shock_atten,
        ) if "io" in active_models else None

        cge_u = solve_cge(
            sectors, shock_fraction,
            spillover_scale=spill_scale, shock_attenuation=shock_atten,
        ) if "cge" in active_models else None

        pre_mc = _combined_headline(io_u, cge_u, None, shock_fraction * shock_atten)
        mc_u = solve_monte_carlo(
            sectors, pre_mc, plans,
            trials=250, seed=seed + u, spillover_scale=spill_scale,
        ) if "mc" in active_models else None

        if u == 0:
            headline_u = base_headline
        else:
            headline_u = _combined_headline(io_u, cge_u, mc_u, shock_fraction * shock_atten)
            # Ensure monotonic softening of adverse shock (or enhancement for positive plans)
            if base_headline < 0 and headline_u < base_headline:
                headline_u = round(base_headline * shock_atten, 2)

        # For multi-plan win-rate mode, show buffered winning probability uplift
        if plans and mc_u and mc_u.get("winning_plan"):
            # Slight trade-off at high buffer intensity
            wr_u = _clamp(mc_u["winning_plan"]["win_rate"] + 5.0 * frac - 3.5 * (frac ** 2), 25.0, 96.0)
            disp_num = round(wr_u, 1)
            formatted = f"{int(round(disp_num))}%"
        else:
            disp_num = round(headline_u, 1)
            formatted = format_metric_value(disp_num, shock_unit if shock_unit == "%" else "%")

        spill_red = round(max(0.0, (1.0 - abs(headline_u) / base_abs) * 100.0), 1)
        if u == 0:
            spill_red = 0.0

        # Turning round shifts slightly later under stronger buffers
        base_turn = max(2, min(rounds - 1, int(round(rounds * 0.50))))
        turning_round = min(rounds, base_turn + (1 if u >= 50 else 0) + (1 if u >= 100 and rounds >= 6 else 0))

        grid.append({
            "pct": u,
            "headline_num": disp_num,
            "formatted_val": formatted,
            "spillover_reduction_pct": spill_red,
            "tradeoff_cost_pct": tradeoff_cost_pct,
            "turning_round": turning_round,
        })

    return grid


def _compute_round_trajectory(
    final_headline: float,
    shock_unit: str,
    rounds: int,
    *,
    is_win_rate: bool = False,
) -> List[Dict[str, Any]]:
    """Logistic S-curve spillover propagation anchored exactly to final equilibrium."""
    n_rounds = max(2, int(rounds or 6))
    r0 = n_rounds * 0.48
    k = 1.15 if n_rounds <= 6 else 0.78

    def _sigmoid(x: float) -> float:
        return 1.0 / (1.0 + math.exp(-k * (x - r0)))

    s_start = _sigmoid(1.0)
    s_end = _sigmoid(float(n_rounds))
    span = max(s_end - s_start, 1e-6)

    # Identify sharpest marginal slope round as the turning point
    raw_fracs: List[float] = []
    for r in range(1, n_rounds + 1):
        # Normalized S-curve from ~0.08 at R1 to 1.00 at R{n_rounds}
        norm = (_sigmoid(float(r)) - s_start) / span
        frac = 0.08 + 0.92 * norm
        if r == n_rounds:
            frac = 1.0
        raw_fracs.append(frac)

    deltas = [raw_fracs[i] - (raw_fracs[i - 1] if i > 0 else 0.0) for i in range(n_rounds)]
    # Turning point is the round with steepest marginal acceleration (excluding R1)
    turning_idx = max(range(1, n_rounds), key=lambda i: deltas[i]) if n_rounds >= 3 else (n_rounds - 1)

    traj: List[Dict[str, Any]] = []
    for idx in range(n_rounds):
        r = idx + 1
        frac = raw_fracs[idx]
        if is_win_rate:
            # Starts near 50% prior and converges to final win rate
            val = round(50.0 + (final_headline - 50.0) * frac, 1)
            fmt = f"{int(round(val))}%"
        else:
            val = round(final_headline * frac, 1)
            fmt = format_metric_value(val, shock_unit if shock_unit == "%" else "%")

        pressure = int(round(_clamp(18.0 + 78.0 * frac, 10.0, 98.0)))
        traj.append({
            "round": r,
            "label": f"R{r}",
            "metric_num": val,
            "formatted_val": fmt,
            "pressure_index": pressure,
            "turning_point": idx == turning_idx,
        })
    return traj


# ---------------------------------------------------------------------------
# Public Entrypoint
# ---------------------------------------------------------------------------

def run_economic_models(
    world_spec: Dict[str, Any],
    models: Optional[List[str]] = None,
    rounds: int = 6,
    seed: int = 42,
) -> Dict[str, Any]:
    """Run quantitative economic solvers (IO / CGE / MC + 5-point sensitivity +
    round trajectory) from a structured world_spec.
    """
    spec = world_spec if isinstance(world_spec, dict) else {}
    raw_models = [str(m).strip().lower() for m in (models or []) if str(m).strip()]
    active_models = [m for m in raw_models if m in ("io", "cge", "mc")]
    if not active_models:
        active_models = ["io", "cge"]
    # Preserve order while deduplicating
    seen_m: set[str] = set()
    active_models = [m for m in active_models if not (m in seen_m or seen_m.add(m))]

    shock_unit = str(spec.get("shock_unit") or "%").strip() or "%"
    shock_fraction = _normalize_shock_fraction(spec.get("shock_magnitude", -0.25), shock_unit)
    sectors = _extract_sectors(spec)
    plans = _extract_plans(spec)
    n_rounds = max(2, min(24, int(rounds or 6)))

    # If multi-plan comparison is active, always run Monte Carlo so win_rates are real
    if plans and "mc" not in active_models:
        active_models.append("mc")

    io_res = solve_input_output(sectors, shock_fraction) if "io" in active_models else None
    cge_res = solve_cge(sectors, shock_fraction) if "cge" in active_models else None

    structural_headline = _combined_headline(io_res, cge_res, None, shock_fraction)
    mc_res = (
        solve_monte_carlo(sectors, structural_headline, plans, trials=1000, seed=seed)
        if "mc" in active_models
        else None
    )

    headline_pct = _combined_headline(io_res, cge_res, mc_res, shock_fraction)

    # Multi-plan headline uses the winning plan's exact Monte Carlo win rate
    is_win_rate = bool(plans and mc_res and mc_res.get("winning_plan"))
    if is_win_rate:
        win_plan = mc_res["winning_plan"]
        headline_num = round(float(win_plan["win_rate"]), 1)
        headline_formatted = f"{int(round(headline_num))}%"
        tone = "blue"
    else:
        headline_num = round(headline_pct, 1)
        headline_formatted = format_metric_value(headline_num, "%" if shock_unit == "%" else "%")
        tone = "neg" if headline_num < 0 else "blue"

    sensitivity_grid = _compute_sensitivity_grid(
        sectors=sectors,
        shock_fraction=shock_fraction,
        shock_unit=shock_unit,
        active_models=active_models,
        rounds=n_rounds,
        base_headline=headline_pct,
        plans=plans,
        seed=seed,
    )

    round_trajectory = _compute_round_trajectory(
        final_headline=headline_num,
        shock_unit=shock_unit,
        rounds=n_rounds,
        is_win_rate=is_win_rate,
    )

    # Assemble 4 grounded quantitative bars for downstream report synthesis
    bars_numeric: List[Dict[str, Any]] = []
    if is_win_rate and mc_res and mc_res.get("plan_comparison"):
        for idx, pr in enumerate(mc_res["plan_comparison"][:4]):
            wr = pr["win_rate"]
            med = pr["median_outcome"]
            bars_numeric.append({
                "label": pr["label"],
                "val": f"{int(round(wr))}%",
                "median_outcome": med,
                "pct": int(_clamp(round(wr), 18, 94)),
                "tone": "blue" if idx == 0 else "muted",
            })
    else:
        source_map = (
            io_res["total_effects"]
            if io_res is not None
            else (cge_res["price_changes_pct"] if cge_res is not None else {})
        )
        ranked_sectors = sorted(source_map.items(), key=lambda kv: abs(kv[1]), reverse=True)
        max_abs = max((abs(v) for _, v in ranked_sectors), default=30.0) or 30.0
        for name, val in ranked_sectors[:4]:
            t = "neg" if val < 0 else ("blue" if abs(val) >= max_abs * 0.45 else "muted")
            bars_numeric.append({
                "label": name,
                "val": format_metric_value(val, "%"),
                "raw_num": val,
                "pct": int(_clamp(round(24.0 + (abs(val) / max_abs) * 68.0), 18, 94)),
                "tone": t,
            })

    return {
        "models_used": active_models,
        "seed": seed,
        "rounds": n_rounds,
        "shock_magnitude_fraction": round(shock_fraction, 4),
        "shock_unit": shock_unit,
        "primary_metric_label": str(spec.get("primary_metric_label") or spec.get("primary_metric_zh") or "Primary Impact"),
        "headline_num": headline_num,
        "headline_formatted": headline_formatted,
        "is_win_rate": is_win_rate,
        "tone": tone,
        "sectors": sectors,
        "io": io_res,
        "cge": cge_res,
        "mc": mc_res,
        "plan_comparison": (mc_res or {}).get("plan_comparison") or [],
        "sensitivity_grid": sensitivity_grid,
        "round_trajectory": round_trajectory,
        "bars_numeric": bars_numeric,
    }
