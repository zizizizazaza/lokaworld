"""Unit tests for the personal-decision Monte-Carlo engine.

The engine is the only source of numbers in the personal decision report, so
these pin down: (1) the simulation agrees with the closed-form answers it can
be checked against, (2) the input changes move the result the way they must
(more evidence of failure → lower odds; more savings → longer runway;
a past small success → higher odds), (3) the same seed gives the same answer.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "services" / "personal"))

import decision_engine as de  # noqa: E402

SIMS = 20_000


def _case(**over):
    p = de.Profile(age=38, prior_failures=4, savings=40_000, monthly_burn=4_000,
                   offer_salary=150_000, attempt_months=18, horizon_years=10)
    for k, v in over.items():
        setattr(p, k, v)
    return p


def test_posterior_mean_is_beta_bernoulli_update():
    a = de.Assumptions(base_success_rate=0.12, prior_strength=4.0)
    # a0 = 0.48, b0 = 3.52; four failures → b = 7.52
    assert math.isclose(de.posterior_mean(a, 4), 0.48 / 8.0, rel_tol=1e-9)
    assert math.isclose(de.posterior_mean(a, 0), 0.12, rel_tol=1e-9)
    # half-weighted success raises the mean
    assert de.posterior_mean(a, 4, 0.5) > de.posterior_mean(a, 4)


def test_mc_matches_analytic_success_probability():
    a = de.Assumptions()
    for prof in (_case(), _case(savings=80_000), _case(savings=500_000),
                 _case(prior_failures=0), _case(prior_successes=1)):
        r = de.simulate_attempt(prof, a, sims=SIMS, seed=7)
        assert abs(r["p_success_mc"] - r["p_success_analytic"]) < 0.006, (
            prof, r["p_success_mc"], r["p_success_analytic"])
        lo, hi = r["p_success_ci95"]
        assert lo <= r["p_success_analytic"] + 0.003 and r["p_success_analytic"] - 0.003 <= hi


def test_runway_truncates_attempt():
    a = de.Assumptions()
    short = de.simulate_attempt(_case(savings=40_000), a, sims=SIMS, seed=1)
    long_ = de.simulate_attempt(_case(savings=200_000), a, sims=SIMS, seed=1)
    assert de.runway_months(_case()) == 10.0
    assert short["p_ran_out"] > 0.9          # 10-month runway, 18-month attempt
    assert long_["p_ran_out"] == 0.0          # 50-month runway covers it
    assert long_["p_success_mc"] > short["p_success_mc"]


def test_more_failures_lowers_odds_monotonically():
    ledger = de.attempt_ledger(_case(), de.Assumptions(), max_attempt=9,
                               sims=SIMS, seed=3)
    post = [r["posterior_theta_mean"] for r in ledger]
    ana = [r["p_success_analytic"] for r in ledger]
    assert [r["attempt"] for r in ledger] == [5, 6, 7, 8, 9]
    assert all(x > y for x, y in zip(post, post[1:]))
    assert all(x > y for x, y in zip(ana, ana[1:]))
    # costs accumulate linearly per attempt
    assert math.isclose(ledger[1]["cumulative_cash_burned"],
                        2 * ledger[0]["cash_burned_if_fail"])


def test_stop_after_threshold():
    rows = [{"attempt": 5, "try_beats_job": True}, {"attempt": 6, "try_beats_job": True},
            {"attempt": 7, "try_beats_job": False}, {"attempt": 8, "try_beats_job": True}]
    assert de.stop_after(rows) == 6
    assert de.stop_after([{"attempt": 5, "try_beats_job": False}]) is None


def test_big_payoff_flips_the_decision():
    prof = _case(savings=400_000)
    poor = de.Assumptions(success_value_median=300_000, success_value_p90=900_000)
    rich = de.Assumptions(success_value_median=40_000_000, success_value_p90=120_000_000)
    assert de.simulate_attempt(prof, poor, sims=5000)["ev_gap"] < 0
    assert de.simulate_attempt(prof, rich, sims=5000)["ev_gap"] > 0


def test_breakeven_value_is_consistent():
    """Setting the mean success value to the reported break-even value makes
    the expected gap ≈ 0 (the relation is linear in E[V])."""
    prof = _case(savings=120_000)
    a = de.Assumptions()
    r = de.simulate_attempt(prof, a, sims=SIMS, seed=11)
    be = r["breakeven_mean_success_value"]
    assert be and be > 0
    # rescale the log-normal so its mean equals `be` (keep the same spread)
    scale = be / de.lognormal_mean(a.success_value_median, a.success_value_p90)
    a2 = de.Assumptions(success_value_median=a.success_value_median * scale,
                        success_value_p90=a.success_value_p90 * scale)
    r2 = de.simulate_attempt(prof, a2, sims=SIMS, seed=11)
    assert abs(r2["ev_gap"]) < 0.02 * r2["ev_job"]


def test_same_seed_is_reproducible_and_variants_use_it():
    a = de.Assumptions()
    r1 = de.run_decision(_case(), a, sims=3000, seed=5, max_attempt=6,
                         variants=[{"key": "x2", "profile": {"savings": 80_000}}])
    r2 = de.run_decision(_case(), a, sims=3000, seed=5, max_attempt=6,
                         variants=[{"key": "x2", "profile": {"savings": 80_000}}])
    assert r1["headline"]["p_success_mc"] == r2["headline"]["p_success_mc"]
    assert r1["variants"][0]["p_success"] == r2["variants"][0]["p_success"]
    # doubling savings doubles the runway → about doubles the odds here
    assert r1["variants"][0]["runway_months"] == 20.0
    assert r1["variants"][0]["p_success"] > r1["headline"]["p_success_mc"]


def test_run_decision_shapes_are_json_ready():
    import json
    r = de.run_decision(_case(), de.Assumptions(), sims=2000, max_attempt=6)
    json.dumps(r)                     # no dataclasses / tuples / inf leak
    assert set(r["outcome_mix"]) == {"success", "ran_out", "failed_full_term"}
    assert math.isclose(sum(r["outcome_mix"].values()), 1.0, abs_tol=1e-9)
    assert math.isclose(sum(r["histogram"]["shares"]), 1.0, abs_tol=1e-9)
    assert len(r["job_path_quarterly"]) == 10 * 12 // 3 + 1
    kinds = {x["outcome"] for x in r["representatives"]}
    assert "success" in kinds and "ran_out" in kinds


def test_dict_coercion_clamps_and_accepts_value_objects():
    p = de.profile_from_dict({"age": "38", "savings": {"value": 40000, "source": "user"},
                              "prior_failures": -3, "attempt_months": 999})
    assert p.age == 38 and p.savings == 40000 and p.prior_failures == 0
    assert p.attempt_months == 120
    a = de.assumptions_from_dict({"base_success_rate": 5, "success_value_median": 100,
                                  "success_value_p90": 50,
                                  "market_regimes": [{"name": "cold", "prob": 1, "multiplier": 0.5}]})
    assert a.base_success_rate == 0.6
    assert a.success_value_p90 > a.success_value_median
    assert a.market_regimes == [("cold", 1.0, 0.5)]
