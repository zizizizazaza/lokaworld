"""
Phase 1 end-to-end smoke test: population → survey → aggregation.

Ties the four core modules together with a demographic-driven mock LLM (older
voters lean A党, younger lean B党) and checks that persona attributes flow all
the way through to the aggregated / geo-rolled-up results. Fully runnable — no
real LLM, no Flask.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "services"))
import population_builder as pb   # noqa: E402
import survey_engine as se        # noqa: E402
import survey_aggregator as agg   # noqa: E402
import population_models as pm    # noqa: E402


# Two states with opposite age skews → opposite winners.
CA_MARGINALS = {"age": {"18-24": 0.40, "25-34": 0.40, "35-49": 0.10,
                        "50-64": 0.05, "65+": 0.05},
                "gender": {"male": 0.49, "female": 0.51}}
TX_MARGINALS = {"age": {"18-24": 0.05, "25-34": 0.05, "35-49": 0.10,
                        "50-64": 0.40, "65+": 0.40},
                "gender": {"male": 0.49, "female": 0.51}}


def _demo_llm(system, user):
    """Deterministic: decide by the age band embedded in the system prompt."""
    old = ("年龄段50-64" in system) or ("年龄段65+" in system)
    if "投给谁" in user:
        return '{"choice": "%s", "reason": "x"}' % ("A党" if old else "B党")
    if "支持" in user:
        return '{"value": %d, "reason": ""}' % (4 if old else 2)
    return '{"text": "ok", "sentiment": 0}'


def _survey():
    return se.Survey(survey_id="e2e", population_id="us", questions=[
        se.SurveyQuestion(qid="vote", type="single_choice",
                          text="大选你会投给谁？", options=["A党", "B党", "未决定"]),
        se.SurveyQuestion(qid="policy", type="likert", text="你支持这项政策吗？"),
    ])


def test_phase1_end_to_end():
    # ① build two calibrated state populations
    ca, ca_rep = pb.build_population(CA_MARGINALS, 400, geo_id="CA",
                                     population_id="ca", rng_seed=1)
    tx, tx_rep = pb.build_population(TX_MARGINALS, 400, geo_id="TX",
                                     population_id="tx", rng_seed=2)
    assert ca_rep["age"]["max_abs_error"] < 0.05
    personas = ca + tx
    assert len(personas) == 800

    # ② run one survey across both states
    responses = se.run_survey(_survey(), personas, _demo_llm)
    assert len(responses) == 800

    # ③ aggregate: national distribution
    dist = agg.weighted_choice_distribution(responses, "vote", options=["A党", "B党", "未决定"])
    assert abs(sum(dist.values()) - 1.0) < 1e-6
    assert dist["B党"] > 0 and dist["A党"] > 0

    # ④ crosstab by age reflects the demographic signal
    ct = agg.crosstab(responses, "vote", "age_band", personas=personas)
    assert ct["65+"]["A党"] == 1.0        # every old voter → A党
    assert ct["18-24"]["B党"] == 1.0       # every young voter → B党

    # ⑤ geo roll-up (electoral): CA younger→B党, TX older→A党
    geo = pm.GeoScope(root_level="country", rollup="electoral", units=[
        pm.GeoUnit(geo_id="US", level="country", name="US"),
        pm.GeoUnit(geo_id="CA", level="state", name="California", parent_id="US", electoral_weight=54),
        pm.GeoUnit(geo_id="TX", level="state", name="Texas", parent_id="US", electoral_weight=40),
    ])
    roll = agg.geo_rollup(responses, "vote", geo)
    assert roll["per_unit"]["CA"]["winner"] == "B党"
    assert roll["per_unit"]["TX"]["winner"] == "A党"
    assert roll["headline"] == {"B党": 54, "A党": 40}
    assert roll["leader"] == "B党"          # 54 > 40

    # ⑥ summarize convenience bundle
    summary = agg.summarize(_survey(), responses, personas=personas, geo_scope=geo)
    assert summary["n_responses"] == 800
    assert "distribution" in summary["questions"]["vote"]
    assert summary["questions"]["policy"]["mean"] is not None
