"""Phase 2 deep-persona tests: richer L2/L3 parse + distribution post-check."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "services"))
import llm_adapter as la          # noqa: E402
import population_builder as pb   # noqa: E402
import population_models as pm    # noqa: E402


_RICH = ('{"big_five":{"openness":0.7,"conscientiousness":0.6,"extraversion":0.4,'
         '"agreeableness":0.5,"neuroticism":0.3},'
         '"values":["家庭","安全"],"life_goals":["买房","子女教育"],'
         '"political_lean":"center","institutional_trust":0.4,"social_trust":0.6,'
         '"openness_to_change":0.5,"media_diet":{"抖音":2.0,"新闻":0.5},'
         '"info_sources":["微信","电视"],"price_sensitivity":0.8,"brand_loyalty":0.3,'
         '"tech_adoption":"mainstream","purchase_frequency":"每周","decision_style":"谨慎",'
         '"narrative":"我是一名教师…"}')


def _demos(n):
    return [pm.Demographics(age_band="35-49", gender="female") for _ in range(n)]


def test_rich_upper_layers_parsed():
    u = la.generate_persona_uppers(_demos(1), complete_fn=lambda s, x: _RICH)[0]
    psy, beh = u["psychographics"], u["behavior"]
    assert psy.political_lean == "center" and psy.institutional_trust == 0.4
    assert psy.life_goals == ["买房", "子女教育"]
    assert beh.price_sensitivity == 0.8 and beh.tech_adoption == "mainstream"
    assert beh.info_sources == ["微信", "电视"]


def test_distribution_report_flags_constant_big_five():
    # every persona identical → constant big_five should warn
    personas, _ = pb.build_population(
        {"age": {"35-49": 1.0}, "gender": {"female": 1.0}}, 8,
        upper_layer_fn=lambda demos: la.generate_persona_uppers(demos, complete_fn=lambda s, x: _RICH),
    )
    rep = pb.persona_distribution_report(personas)
    assert rep["n"] == 8
    assert rep["big_five_means"]["openness"] == 0.7
    assert rep["coverage"]["narrative"] == 1.0
    assert rep["political_lean"]["center"] == 8
    assert any("constant" in w for w in rep["warnings"])   # identical personas flagged


def test_distribution_report_empty_l2_warns():
    personas, _ = pb.build_population(
        {"age": {"35-49": 1.0}, "gender": {"female": 1.0}}, 3)   # L1 only, no uppers
    rep = pb.persona_distribution_report(personas)
    assert "no big_five values generated (L2 empty)" in rep["warnings"]
