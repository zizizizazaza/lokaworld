"""
decision_engine.py — Monte-Carlo engine for one person's "keep trying vs take
the job" decision.

Pure Python (stdlib `random` / `math` only), no LLM, no I/O — every number in
the personal decision report comes from here, never from a model.

The model, in plain words
-------------------------
* The person has an unknown per-attempt success rate θ. Before any evidence θ
  follows Beta(a, b) with mean = `base_success_rate` and concentration
  κ = a + b = `prior_strength` (how much one attempt tells you about a founder).
  Every past failure adds 1 to b; a past success adds `success_weight` to a
  (a "small success" counts as a fractional success). That is the standard
  Beta-Bernoulli update, so the posterior after the evidence is closed-form.
* Each simulated life ("一遍") draws θ from that posterior and a market regime
  (cold / normal / hot) that scales θ for this attempt.
* The attempt lasts `attempt_months`. If it is going to succeed, the success
  arrives in a month drawn uniformly over the attempt. Living costs
  (`monthly_burn`) come out of savings; when savings run out before the
  success month, the person is forced to stop — the attempt fails for lack of
  runway, not lack of merit. Doubling savings lengthens the runway.
* On success the person receives `success_value`, a log-normal lump that
  stands for everything the venture pays them through the horizon (income +
  any exit), net of nothing — living costs are charged separately and equally
  on both paths.
* On failure they look for a job (`job_search_months` with no income) and get
  re-hired at `reemploy_salary_factor` × the salary they would have had.
* The job path: take the offer now, salary grows by `salary_growth` a year.
* Outcome per life = net worth at the horizon
      savings + all income − monthly_burn × horizon_months.

Two numbers have exact closed forms, which the engine reports next to the
Monte-Carlo estimate so the simulation can be checked:
    P(success this attempt) = E[θ] · E[market] · min(1, runway / attempt_months)
                              (θ capped at `theta_cap`, negligible below it)
    E[θ | evidence]         = (a + w·s) / (a + b + w·s + f)
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

DEFAULT_SIMS = 10_000
DEFAULT_SEED = 20261124
THETA_CAP = 0.95


# ─────────────────────────────────────────────────────────────── inputs ──

@dataclass
class Profile:
    """The person. Money in one currency (default USD), salaries per year."""
    age: int = 38
    prior_failures: int = 4
    prior_successes: int = 0          # count of past (small) successes
    savings: float = 40_000.0
    monthly_burn: float = 4_000.0     # personal living cost per month
    offer_salary: float = 150_000.0   # annual
    attempt_months: int = 18
    horizon_years: int = 10
    currency: str = "USD"


@dataclass
class Assumptions:
    """Population-level parameters (from the assumptions step, editable)."""
    base_success_rate: float = 0.12       # typical founder, per attempt
    prior_strength: float = 4.0           # κ = a + b
    success_weight: float = 0.5           # how much a "small success" counts
    success_value_median: float = 3_000_000.0
    success_value_p90: float = 12_000_000.0
    market_regimes: List[Tuple[str, float, float]] = field(default_factory=lambda: [
        ("cold", 0.25, 0.6), ("normal", 0.5, 1.0), ("hot", 0.25, 1.4)])
    salary_growth: float = 0.03           # per year
    reemploy_salary_factor: float = 0.92  # re-hire salary vs. today's offer path
    job_search_months_low: int = 2
    job_search_months_high: int = 6


# ─────────────────────────────────────────────────────────────── helpers ──

def beta_params(assm: Assumptions, failures: int, successes: float = 0.0
                ) -> Tuple[float, float]:
    """Posterior Beta(a, b) after `failures` failures and `successes`
    (already weighted) successes."""
    m = min(max(assm.base_success_rate, 1e-4), 0.9)
    k = max(assm.prior_strength, 0.5)
    a0, b0 = m * k, (1 - m) * k
    return a0 + successes, b0 + failures


def posterior_mean(assm: Assumptions, failures: int, successes: float = 0.0) -> float:
    a, b = beta_params(assm, failures, successes)
    return a / (a + b)


def runway_months(profile: Profile) -> float:
    if profile.monthly_burn <= 0:
        return float("inf")
    return max(profile.savings, 0.0) / profile.monthly_burn


def _market_mean(assm: Assumptions) -> float:
    tot = sum(p for _, p, _ in assm.market_regimes) or 1.0
    return sum(p * m for _, p, m in assm.market_regimes) / tot


def _pick_market(rng: random.Random, assm: Assumptions) -> Tuple[str, float]:
    tot = sum(p for _, p, _ in assm.market_regimes) or 1.0
    r = rng.random() * tot
    for name, p, mult in assm.market_regimes:
        r -= p
        if r <= 0:
            return name, mult
    name, _, mult = assm.market_regimes[-1]
    return name, mult


def _lognormal_params(median: float, p90: float) -> Tuple[float, float]:
    median = max(median, 1.0)
    p90 = max(p90, median * 1.01)
    mu = math.log(median)
    sigma = (math.log(p90) - mu) / 1.2815515655446004   # z(0.90)
    return mu, sigma


def lognormal_mean(median: float, p90: float) -> float:
    mu, sigma = _lognormal_params(median, p90)
    return math.exp(mu + sigma * sigma / 2)


def salary_income(annual: float, growth: float, start_month: int, end_month: int) -> float:
    """Total salary paid in months [start_month, end_month) where month 0 is
    'now' and the salary level grows once a year from month 0."""
    total = 0.0
    for m in range(max(start_month, 0), max(end_month, 0)):
        total += annual * ((1 + growth) ** (m // 12)) / 12.0
    return total


def analytic_success_prob(profile: Profile, assm: Assumptions,
                          failures: Optional[int] = None,
                          successes: Optional[float] = None) -> float:
    f = profile.prior_failures if failures is None else failures
    s = (profile.prior_successes * assm.success_weight) if successes is None else successes
    theta = posterior_mean(assm, f, s)
    # success_month is a whole month in 1..L, so only floor(runway) months count
    rw = runway_months(profile)
    frac = (min(1.0, math.floor(rw) / max(profile.attempt_months, 1))
            if math.isfinite(rw) else 1.0)
    return min(theta * _market_mean(assm), THETA_CAP) * frac


# ─────────────────────────────────────────────────────────── one life ──

def _simulate_life(rng: random.Random, profile: Profile, assm: Assumptions,
                   a: float, b: float, mu: float, sigma: float,
                   track: bool = False) -> Dict[str, Any]:
    H = profile.horizon_years * 12
    L = max(int(profile.attempt_months), 1)
    burn = profile.monthly_burn
    runway = runway_months(profile)

    theta = rng.betavariate(a, b)
    regime, mult = _pick_market(rng, assm)
    p = min(theta * mult, THETA_CAP)
    will_succeed = rng.random() < p
    success_month = rng.randint(1, L) if will_succeed else None
    # V and job-search length are drawn for every life (used or not) so the
    # random stream stays aligned across variants (common random numbers).
    value = math.exp(rng.gauss(mu, sigma))
    search = rng.randint(assm.job_search_months_low,
                         max(assm.job_search_months_high, assm.job_search_months_low))

    if will_succeed and success_month <= runway:
        outcome, months_in = "success", success_month
    elif runway < L and (not will_succeed or success_month > runway):
        outcome, months_in = "ran_out", int(math.floor(runway))
    else:
        outcome, months_in = "failed", L
    months_in = max(0, min(months_in, H))

    income = 0.0
    rehire_month = None
    if outcome == "success":
        income += value
    else:
        rehire_month = min(months_in + search, H)
        income += assm.reemploy_salary_factor * salary_income(
            profile.offer_salary, assm.salary_growth, rehire_month, H)
    wealth = profile.savings + income - burn * H
    savings_burned = min(profile.savings, burn * months_in)

    life = {
        "outcome": outcome, "regime": regime, "theta": theta,
        "months_in_attempt": months_in, "success_month": success_month,
        "rehire_month": rehire_month, "value": value if outcome == "success" else 0.0,
        "wealth": wealth, "savings_burned": savings_burned,
    }
    if track:
        life["path"] = _savings_path(profile, assm, outcome, months_in,
                                     rehire_month, value)
    return life


def _savings_path(profile: Profile, assm: Assumptions, outcome: str,
                  months_in: int, rehire_month: Optional[int], value: float
                  ) -> List[float]:
    """Month-by-month cash balance (for the representative-life chart)."""
    H = profile.horizon_years * 12
    bal = profile.savings
    out = [round(bal, 2)]
    for m in range(H):
        bal -= profile.monthly_burn
        if outcome == "success":
            if m + 1 == months_in:
                bal += value
        elif rehire_month is not None and m >= rehire_month:
            bal += assm.reemploy_salary_factor * profile.offer_salary * \
                ((1 + assm.salary_growth) ** (m // 12)) / 12.0
        out.append(round(bal, 2))
    return out


def job_path_wealth(profile: Profile, assm: Assumptions) -> float:
    H = profile.horizon_years * 12
    return (profile.savings
            + salary_income(profile.offer_salary, assm.salary_growth, 0, H)
            - profile.monthly_burn * H)


def job_path_series(profile: Profile, assm: Assumptions) -> List[float]:
    H = profile.horizon_years * 12
    bal = profile.savings
    out = [round(bal, 2)]
    for m in range(H):
        bal += profile.offer_salary * ((1 + assm.salary_growth) ** (m // 12)) / 12.0
        bal -= profile.monthly_burn
        out.append(round(bal, 2))
    return out


# ─────────────────────────────────────────────────────────── simulate ──

def _percentile(sorted_vals: Sequence[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    if lo == hi:
        return sorted_vals[int(k)]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo)


def simulate_attempt(profile: Profile, assm: Assumptions, *,
                     failures: Optional[int] = None,
                     sims: int = DEFAULT_SIMS, seed: int = DEFAULT_SEED,
                     keep_lives: bool = False,
                     cancel_check=None) -> Dict[str, Any]:
    """Run `sims` lives of 'try the next attempt now (then a job if it fails)'.

    `failures` overrides profile.prior_failures (used for the n-th attempt
    ladder). Returns summary stats; with keep_lives the raw lives too."""
    f = profile.prior_failures if failures is None else failures
    s = profile.prior_successes * assm.success_weight
    a, b = beta_params(assm, f, s)
    mu, sigma = _lognormal_params(assm.success_value_median, assm.success_value_p90)
    rng = random.Random(seed)

    lives = []
    n_success = n_ran_out = 0
    wealth = []
    wealth_no_value = 0.0   # Σ wealth with V removed → break-even payoff
    burned = 0.0
    for i in range(sims):
        if cancel_check is not None and i % 1000 == 0:
            cancel_check()
        life = _simulate_life(rng, profile, assm, a, b, mu, sigma)
        if life["outcome"] == "success":
            n_success += 1
            wealth_no_value += life["wealth"] - life["value"]
        else:
            if life["outcome"] == "ran_out":
                n_ran_out += 1
            wealth_no_value += life["wealth"]
        wealth.append(life["wealth"])
        burned += life["savings_burned"]
        if keep_lives:
            lives.append(life)

    p_hat = n_success / sims
    se = math.sqrt(max(p_hat * (1 - p_hat), 1e-12) / sims)
    ws = sorted(wealth)
    ev_try = sum(wealth) / sims
    ev_job = job_path_wealth(profile, assm)
    # E[wealth] is linear in E[V | success]: ev_try = base + p·E[V]. Solve for
    # the mean success value that makes trying break even with the job.
    base = wealth_no_value / sims
    breakeven_mean_value = ((ev_job - base) / p_hat) if p_hat > 0 else None

    out = {
        "failures_before": f,
        "posterior_theta_mean": a / (a + b),
        "p_success_mc": p_hat,
        "p_success_ci95": [max(0.0, p_hat - 1.96 * se), min(1.0, p_hat + 1.96 * se)],
        "p_success_analytic": analytic_success_prob(profile, assm, failures=f, successes=s),
        "p_ran_out": n_ran_out / sims,
        "ev_try": ev_try,
        "ev_job": ev_job,
        "ev_gap": ev_try - ev_job,
        "p_try_beats_job": sum(1 for w in wealth if w > ev_job) / sims,
        "wealth_p10": _percentile(ws, 0.10),
        "wealth_p50": _percentile(ws, 0.50),
        "wealth_p90": _percentile(ws, 0.90),
        "mean_savings_burned": burned / sims,
        "breakeven_mean_success_value": breakeven_mean_value,
        "mean_success_value": lognormal_mean(assm.success_value_median,
                                             assm.success_value_p90),
        "sims": sims,
        "seed": seed,
    }
    if keep_lives:
        out["_lives"] = lives
        out["_wealth_sorted"] = ws
    return out


def attempt_ledger(profile: Profile, assm: Assumptions, *, max_attempt: int = 10,
                   sims: int = DEFAULT_SIMS, seed: int = DEFAULT_SEED,
                   cancel_check=None) -> List[Dict[str, Any]]:
    """For the n-th attempt (n = prior_failures+1 … max_attempt): what one more
    try costs, and whether it beats taking the job at that point.

    Each rung assumes the person reaches attempt n with the same savings and the
    same offer available (they rebuilt the cushion in between) — so the only
    thing that changes from rung to rung is the evidence: one more failure."""
    rows = []
    L = profile.attempt_months
    rw = runway_months(profile)
    months_cost = int(min(L, math.floor(rw))) if math.isfinite(rw) else int(L)
    mean_search = (assm.job_search_months_low + max(assm.job_search_months_high,
                                                     assm.job_search_months_low)) / 2.0
    out_of_work = months_cost + mean_search
    first = profile.prior_failures + 1
    cum_burn = cum_forgone = 0.0
    for n in range(first, max(max_attempt, first) + 1):
        r = simulate_attempt(profile, assm, failures=n - 1, sims=sims, seed=seed,
                             cancel_check=cancel_check)
        burn_this = profile.monthly_burn * months_cost
        # Salary not earned while building + while looking for work afterwards.
        forgone_this = profile.offer_salary * out_of_work / 12.0
        cum_burn += burn_this
        cum_forgone += forgone_this
        rows.append({
            "attempt": n,
            "posterior_theta_mean": r["posterior_theta_mean"],
            "p_success": r["p_success_mc"],
            "p_success_analytic": r["p_success_analytic"],
            "savings_burned_if_fail": min(profile.savings, burn_this),
            "cash_burned_if_fail": burn_this,
            "months_out_of_work_if_fail": out_of_work,
            "forgone_salary_if_fail": forgone_this,
            # After re-hiring at a discount, the yearly pay gap that persists.
            "yearly_pay_gap_after_rehire": profile.offer_salary * (1 - assm.reemploy_salary_factor),
            "cumulative_cash_burned": cum_burn,
            "cumulative_forgone_salary": cum_forgone,
            "ev_try": r["ev_try"],
            "ev_job": r["ev_job"],
            "ev_gap": r["ev_gap"],
            "try_beats_job": r["ev_gap"] > 0,
            "breakeven_mean_success_value": r["breakeven_mean_success_value"],
        })
    return rows


def stop_after(ledger: List[Dict[str, Any]]) -> Optional[int]:
    """The last attempt number at which trying still beats the job in
    expectation. None if even the next attempt does not (→ stop now);
    the last rung's number if every rung beats the job (→ beyond the table)."""
    last = None
    for row in ledger:
        if row["try_beats_job"]:
            last = row["attempt"]
        else:
            break
    return last


def _histogram(wealth_sorted: Sequence[float], job_value: float, bins: int = 10
               ) -> Dict[str, Any]:
    """Bucket the try-path outcomes with edges from the 2nd to the 98th
    percentile (tails folded into the end buckets)."""
    lo = _percentile(wealth_sorted, 0.02)
    hi = _percentile(wealth_sorted, 0.98)
    lo = min(lo, job_value)
    hi = max(hi, job_value * 1.05)
    if hi <= lo:
        hi = lo + 1
    width = (hi - lo) / bins
    counts = [0] * bins
    for w in wealth_sorted:
        i = int((w - lo) / width)
        counts[min(max(i, 0), bins - 1)] += 1
    n = len(wealth_sorted) or 1
    return {
        "edges": [lo + i * width for i in range(bins + 1)],
        "shares": [c / n for c in counts],
        "job_value": job_value,
        "job_bin": min(max(int((job_value - lo) / width), 0), bins - 1),
    }


def _pick_representatives(lives: List[Dict[str, Any]]) -> List[Tuple[str, int]]:
    """One success, one ran-out-of-money, one failed-full-term — each the
    median member of its group by wealth, so the story is typical, not the
    extreme."""
    picks = []
    for kind in ("success", "ran_out", "failed"):
        idx = [i for i, l in enumerate(lives) if l["outcome"] == kind]
        if not idx:
            continue
        idx.sort(key=lambda i: lives[i]["wealth"])
        picks.append((kind, idx[len(idx) // 2]))
    return picks


def _startup_attribution_and_timeline(
    profile: Profile, lives: List[Dict[str, Any]]
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Compute Winners vs. Losers attribution and phase-by-phase failure timeline
    for the repeat_attempt startup simulation."""
    n = len(lives)
    winners = [l for l in lives if l["outcome"] == "success"]
    losers = [l for l in lives if l["outcome"] != "success"]
    n_win, n_lose = len(winners), len(losers)

    regime_stats = []
    for reg in ("hot", "normal", "cold"):
        in_reg = [l for l in lives if l["regime"] == reg]
        if not in_reg:
            continue
        reg_succ = sum(1 for l in in_reg if l["outcome"] == "success") / len(in_reg)
        w_share = sum(1 for l in winners if l["regime"] == reg) / n_win if n_win else 0.0
        l_share = sum(1 for l in losers if l["regime"] == reg) / n_lose if n_lose else 0.0
        regime_stats.append({
            "regime": reg,
            "success_rate": round(reg_succ, 4),
            "winner_share": round(w_share, 4),
            "loser_share": round(l_share, 4),
        })

    theta_win = sum(l["theta"] for l in winners) / n_win if n_win else 0.0
    theta_lose = sum(l["theta"] for l in losers) / n_lose if n_lose else 0.0
    ran_out_share = sum(1 for l in losers if l["outcome"] == "ran_out") / n_lose if n_lose else 0.0

    attribution = {
        "n_total": n,
        "n_winners": n_win,
        "n_losers": n_lose,
        "winner_share": round(n_win / n, 4) if n else 0.0,
        "loser_share": round(n_lose / n, 4) if n else 0.0,
        "theta_win_mean": round(theta_win, 4),
        "theta_lose_mean": round(theta_lose, 4),
        "ran_out_share_of_losers": round(ran_out_share, 4),
        "regimes": regime_stats,
    }

    L = max(int(profile.attempt_months), 1)
    if L <= 12:
        buckets = [(1, 3, "M1–3", "M1–3"), (4, 6, "M4–6", "M4–6"), (7, L, f"M7–{L}", f"M7–{L}")]
    else:
        buckets = [
            (1, 3, "M1–3", "M1–3"),
            (4, 6, "M4–6", "M4–6"),
            (7, 12, "M7–12", "M7–12"),
            (13, L, f"M13–{L}", f"M13–{L}"),
        ]
    phase_counts = [0] * len(buckets)
    phase_causes: List[Dict[Tuple[str, str], int]] = [{} for _ in buckets]
    for l in losers:
        m_fail = max(1, min(L, int(l["months_in_attempt"] or 1)))
        cause = (
            ("存款耗尽被迫中止", "Runway depleted (forced stop)")
            if l["outcome"] == "ran_out"
            else ("窗口期满仍未跑出 PMF", "Attempt window ended without breakout")
        )
        for idx, (lo, hi, _, _) in enumerate(buckets):
            if lo <= m_fail <= hi:
                phase_counts[idx] += 1
                phase_causes[idx][cause] = phase_causes[idx].get(cause, 0) + 1
                break

    phases = []
    for idx, (lo, hi, l_zh, l_en) in enumerate(buckets):
        cnt = phase_counts[idx]
        ranked = sorted(phase_causes[idx].items(), key=lambda kv: -kv[1])[:2]
        phases.append({
            "start_month": lo,
            "end_month": hi,
            "label_zh": l_zh,
            "label_en": l_en,
            "count": cnt,
            "share_of_all": round(cnt / n, 4) if n else 0.0,
            "share_of_fails": round(cnt / n_lose, 4) if n_lose else 0.0,
            "top_causes": [
                {
                    "label_zh": c_zh,
                    "label_en": c_en,
                    "share_in_phase": round(c_cnt / cnt, 4) if cnt else 0.0,
                    "share_of_all": round(c_cnt / n, 4) if n else 0.0,
                }
                for (c_zh, c_en), c_cnt in ranked
            ],
        })
    timeline = {
        "attempt_months": L,
        "n_total": n,
        "n_failed": n_lose,
        "total_fail_rate": round(n_lose / n, 4) if n else 0.0,
        "phases": phases,
    }
    return attribution, timeline


# ───────────────────────────────────────────────────────────── run all ──

def run_decision(profile: Profile, assm: Assumptions, *,
                 variants: Optional[List[Dict[str, Any]]] = None,
                 sims: int = DEFAULT_SIMS, seed: int = DEFAULT_SEED,
                 max_attempt: int = 10, cancel_check=None) -> Dict[str, Any]:
    """Everything the decision report needs, as plain JSON-able data.

    `variants`: [{"key", "label", "profile": {field: value}}] — each re-runs
    the headline numbers with the SAME seed so differences come from the
    input change, not from sampling noise."""
    head = simulate_attempt(profile, assm, sims=sims, seed=seed, keep_lives=True,
                            cancel_check=cancel_check)
    lives = head.pop("_lives")
    ws = head.pop("_wealth_sorted")
    attribution, failure_timeline = _startup_attribution_and_timeline(profile, lives)
    ledger = attempt_ledger(profile, assm, max_attempt=max_attempt, sims=sims,
                            seed=seed, cancel_check=cancel_check)
    stop = stop_after(ledger)

    reps = []
    for kind, i in _pick_representatives(lives):
        # Re-simulate the chosen life deterministically with its path tracked.
        l = lives[i]
        path = _savings_path(profile, assm, l["outcome"], l["months_in_attempt"],
                             l["rehire_month"], l["value"])
        reps.append({**{k: l[k] for k in ("outcome", "regime", "theta",
                                          "months_in_attempt", "success_month",
                                          "rehire_month", "value", "wealth",
                                          "savings_burned")},
                     "index": i, "path_quarterly": path[::3]})

    outcome_mix = {
        "success": head["p_success_mc"],
        "ran_out": head["p_ran_out"],
        "failed_full_term": max(0.0, 1 - head["p_success_mc"] - head["p_ran_out"]),
    }

    var_out = []
    for v in variants or []:
        p2 = Profile(**{**asdict(profile), **(v.get("profile") or {})})
        h2 = simulate_attempt(p2, assm, sims=sims, seed=seed, cancel_check=cancel_check)
        l2 = attempt_ledger(p2, assm, max_attempt=max_attempt, sims=sims, seed=seed,
                            cancel_check=cancel_check)
        var_out.append({
            "key": v.get("key"), "label": v.get("label") or v.get("key"),
            "change": v.get("profile") or {},
            "runway_months": runway_months(p2),
            "p_success": h2["p_success_mc"],
            "p_success_analytic": h2["p_success_analytic"],
            "p_ran_out": h2["p_ran_out"],
            "ev_try": h2["ev_try"], "ev_job": h2["ev_job"], "ev_gap": h2["ev_gap"],
            "p_try_beats_job": h2["p_try_beats_job"],
            "breakeven_mean_success_value": h2["breakeven_mean_success_value"],
            "stop_after": stop_after(l2),
            "ledger_max_attempt": l2[-1]["attempt"] if l2 else None,
        })

    return {
        "profile": asdict(profile),
        "assumptions": {**asdict(assm),
                        "market_regimes": [list(r) for r in assm.market_regimes]},
        "runway_months": runway_months(profile),
        "headline": head,
        "outcome_mix": outcome_mix,
        "attribution": attribution,
        "failure_timeline": failure_timeline,
        "ledger": ledger,
        "stop_after": stop,
        "ledger_max_attempt": ledger[-1]["attempt"] if ledger else None,
        "histogram": _histogram(ws, head["ev_job"]),
        "job_path_quarterly": job_path_series(profile, assm)[::3],
        "representatives": reps,
        "variants": var_out,
        "method": {
            "sims": sims, "seed": seed,
            "check": {
                "p_success_mc": head["p_success_mc"],
                "p_success_analytic": head["p_success_analytic"],
                "abs_diff": abs(head["p_success_mc"] - head["p_success_analytic"]),
            },
        },
    }


# ───────────────────────────────────────────────────── dict → dataclass ──

_PROFILE_BOUNDS = {
    "age": (16, 90), "prior_failures": (0, 30), "prior_successes": (0, 10),
    "savings": (0, 1e9), "monthly_burn": (0, 1e7), "offer_salary": (0, 1e8),
    "attempt_months": (1, 120), "horizon_years": (1, 40),
}
_ASSM_BOUNDS = {
    "base_success_rate": (0.005, 0.6), "prior_strength": (1.0, 50.0),
    "success_weight": (0.0, 1.0), "success_value_median": (1.0, 1e10),
    "success_value_p90": (1.0, 1e11), "salary_growth": (-0.1, 0.3),
    "reemploy_salary_factor": (0.3, 1.5), "job_search_months_low": (0, 36),
    "job_search_months_high": (0, 48),
}
_INT_FIELDS = {"age", "prior_failures", "prior_successes", "attempt_months",
               "horizon_years", "job_search_months_low", "job_search_months_high"}


def _num(v: Any) -> Optional[float]:
    if isinstance(v, dict):          # {value, low, high, source} shape
        v = v.get("value")
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _coerce(d: Dict[str, Any], bounds: Dict[str, Tuple[float, float]]) -> Dict[str, Any]:
    out = {}
    for k, (lo, hi) in bounds.items():
        x = _num((d or {}).get(k))
        if x is None:
            continue
        x = min(max(x, lo), hi)
        out[k] = int(round(x)) if k in _INT_FIELDS else x
    return out


def profile_from_dict(d: Dict[str, Any]) -> Profile:
    p = Profile(**_coerce(d, _PROFILE_BOUNDS))
    if isinstance((d or {}).get("currency"), str) and d["currency"].strip():
        p.currency = d["currency"].strip()[:8]
    return p


def assumptions_from_dict(d: Dict[str, Any]) -> Assumptions:
    a = Assumptions(**_coerce(d, _ASSM_BOUNDS))
    if a.success_value_p90 <= a.success_value_median:
        a.success_value_p90 = a.success_value_median * 3
    if a.job_search_months_high < a.job_search_months_low:
        a.job_search_months_high = a.job_search_months_low
    regimes = (d or {}).get("market_regimes")
    if isinstance(regimes, list):
        clean = []
        for r in regimes:
            try:
                if isinstance(r, dict):
                    name, p, m = r.get("name"), float(r.get("prob")), float(r.get("multiplier"))
                else:
                    name, p, m = r[0], float(r[1]), float(r[2])
                if p > 0 and 0 < m <= 5:
                    clean.append((str(name)[:40], p, m))
            except (TypeError, ValueError, IndexError, KeyError):
                continue
        if clean:
            a.market_regimes = clean
    return a
