"""Unit tests for survey_engine (Phase 1) — prompting/parsing/sampling/conditions."""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "services"))
import survey_engine as se  # noqa: E402
import population_models as pm  # noqa: E402


def _personas(n):
    out = []
    for i in range(n):
        out.append(pm.SyntheticPersona(
            persona_id=f"p{i}", geo_id="US-CA", weight=1.0 + i * 0.1,
            demographics=pm.Demographics(age_band="25-34", gender="female",
                                         region="California"),
            narrative=f"persona {i}",
        ))
    return out


def _survey(**kw):
    qs = [
        se.SurveyQuestion(qid="q1", type="single_choice",
                          text="你会投给谁？", options=["A党", "B党", "未决定"]),
        se.SurveyQuestion(qid="q2", type="likert", text="你支持这项政策吗？"),
        se.SurveyQuestion(qid="q3", type="open", text="为什么？"),
    ]
    return se.Survey(survey_id="s1", population_id="pop", questions=qs, **kw)


def _mock_llm(system, user):
    """Deterministic canned answers keyed by which question the user prompt is."""
    if "投给谁" in user:
        return '好的。{"choice": "B党", "reason": "更认同经济政策"}'
    if "支持这项政策" in user:
        return '{"value": 4, "reason": "总体支持"}'
    return '{"text": "我关心就业", "sentiment": 0.3, "reason": ""}'


# ── parsing ───────────────────────────────────────────────────

def test_parse_choice_likert_open():
    responses = se.run_survey(_survey(), _personas(1), _mock_llm)
    assert len(responses) == 1
    ans = {a.qid: a for a in responses[0].answers}
    assert ans["q1"].choice == "B党"           # matched against options
    assert ans["q2"].value == 4.0
    assert ans["q3"].text == "我关心就业" and ans["q3"].sentiment == 0.3
    assert responses[0].geo_id == "US-CA"


def test_choice_index_fallback():
    q = se.SurveyQuestion(qid="q", type="single_choice", text="?",
                          options=["A党", "B党", "未决定"])
    # model answered with a 1-based index instead of the option text
    a = se._parse_answer(q, '{"choice": "2"}')
    assert a.choice == "B党"


def test_malformed_json_is_safe():
    q = se.SurveyQuestion(qid="q", type="likert", text="?")
    a = se._parse_answer(q, "抱歉我不知道")     # no JSON at all
    assert a.value is None and a.qid == "q"


# ── run: coverage, sampling, conditions ───────────────────────

def test_run_covers_all_personas():
    responses = se.run_survey(_survey(), _personas(20), _mock_llm)
    assert len(responses) == 20
    assert {r.persona_id for r in responses} == {f"p{i}" for i in range(20)}
    assert all(len(r.answers) == 3 for r in responses)


def test_sample_size_subsets_deterministically():
    ps = _personas(50)
    r1 = se.run_survey(_survey(sample_size=10), ps, _mock_llm, rng_seed=1)
    r2 = se.run_survey(_survey(sample_size=10), ps, _mock_llm, rng_seed=1)
    assert len(r1) == 10
    assert [r.persona_id for r in r1] == [r.persona_id for r in r2]   # reproducible


def test_conditions_produce_one_response_each():
    responses = se.run_survey(
        _survey(conditions=["利好框架", "利空框架"]), _personas(5), _mock_llm
    )
    assert len(responses) == 10                       # 5 personas × 2 conditions
    assert {r.condition for r in responses} == {"利好框架", "利空框架"}


def test_failed_llm_call_does_not_abort():
    def boom(system, user):
        raise RuntimeError("model down")
    responses = se.run_survey(_survey(), _personas(3), boom)
    assert len(responses) == 3                        # still returns, blank answers
    assert all(a.choice is None and a.value is None for r in responses for a in r.answers)
