"""Unit tests for survey_aggregator (Phase 1) — weighting/CI/crosstab/geo-rollup."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "services"))
import survey_aggregator as agg  # noqa: E402
import survey_engine as se  # noqa: E402
import population_models as pm  # noqa: E402


def _resp(pid, choice, *, weight=1.0, geo=None, cond=None, qid="q1"):
    return se.SurveyResponse(
        persona_id=pid, weight=weight, geo_id=geo, condition=cond,
        answers=[se.Answer(qid=qid, choice=choice)],
    )


# ── weighted distribution ─────────────────────────────────────

def test_weighted_distribution_uses_weights():
    rs = [_resp("a", "A党", weight=1), _resp("b", "A党", weight=1),
          _resp("c", "B党", weight=2)]
    dist = agg.weighted_choice_distribution(rs, "q1", options=["A党", "B党", "未决定"])
    assert dist["A党"] == 0.5 and dist["B党"] == 0.5
    assert dist["未决定"] == 0.0            # option with zero support still listed


def test_weighted_mean_likert():
    rs = [se.SurveyResponse(persona_id="a", weight=1,
                            answers=[se.Answer(qid="q2", value=5)]),
          se.SurveyResponse(persona_id="b", weight=3,
                            answers=[se.Answer(qid="q2", value=1)])]
    assert agg.weighted_mean(rs, "q2") == 2.0    # (5*1 + 1*3)/4


# ── bootstrap CI ──────────────────────────────────────────────

def test_bootstrap_ci_bounds_sane():
    rs = [_resp(f"p{i}", "A党") for i in range(7)] + [_resp(f"q{i}", "B党") for i in range(3)]
    lo, hi = agg.bootstrap_ci_choice(rs, "q1", "A党", B=300, seed=1, alpha=0.2)
    assert 0.0 <= lo <= 0.7 <= hi <= 1.0     # point ~0.7 inside the interval


# ── crosstab + conditions ─────────────────────────────────────

def test_crosstab_by_geo():
    rs = [_resp("a", "A党", geo="CA"), _resp("b", "B党", geo="TX")]
    ct = agg.crosstab(rs, "q1", "geo_id")
    assert ct["CA"]["A党"] == 1.0 and ct["TX"]["B党"] == 1.0


def test_crosstab_by_demographic_join():
    rs = [_resp("a", "A党"), _resp("b", "B党")]
    personas = [
        pm.SyntheticPersona(persona_id="a", demographics=pm.Demographics(age_band="18-24", gender="m")),
        pm.SyntheticPersona(persona_id="b", demographics=pm.Demographics(age_band="65+", gender="f")),
    ]
    ct = agg.crosstab(rs, "q1", "age_band", personas=personas)
    assert ct["18-24"]["A党"] == 1.0 and ct["65+"]["B党"] == 1.0


def test_compare_conditions_diff():
    rs = [_resp("a", "支持", cond="利好"), _resp("b", "支持", cond="利好"),
          _resp("c", "支持", cond="利空"), _resp("d", "反对", cond="利空")]
    cmp = agg.compare_conditions(rs, "q1", options=["支持", "反对"])
    assert cmp["per_condition"]["利好"]["支持"] == 1.0
    assert cmp["per_condition"]["利空"]["支持"] == 0.5
    assert cmp["diff"]["利好 - 利空"]["支持"] == 0.5


# ── geographic roll-up ────────────────────────────────────────

def test_geo_rollup_electoral_winner_take_all():
    geo = pm.GeoScope(root_level="country", rollup="electoral", units=[
        pm.GeoUnit(geo_id="US", level="country", name="US"),
        pm.GeoUnit(geo_id="CA", level="state", name="California", parent_id="US", electoral_weight=54),
        pm.GeoUnit(geo_id="TX", level="state", name="Texas", parent_id="US", electoral_weight=40),
    ])
    rs = [
        _resp("c1", "A党", geo="CA"), _resp("c2", "A党", geo="CA"), _resp("c3", "B党", geo="CA"),
        _resp("t1", "B党", geo="TX"), _resp("t2", "B党", geo="TX"), _resp("t3", "A党", geo="TX"),
    ]
    out = agg.geo_rollup(rs, "q1", geo)
    assert out["per_unit"]["CA"]["winner"] == "A党"
    assert out["per_unit"]["TX"]["winner"] == "B党"
    assert out["headline"] == {"A党": 54, "B党": 40}   # winner-take-all electoral votes
    assert out["leader"] == "A党"
