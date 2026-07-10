"""Unit tests for llm_adapter persona upper-layer generation (mock LLM)."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "services"))
import llm_adapter as la  # noqa: E402
import population_models as pm  # noqa: E402


def _demos(n):
    return [pm.Demographics(age_band="25-34", gender="female", region="CA") for _ in range(n)]


def _good_llm(system, user):
    return ('{"big_five": {"openness": 0.7, "neuroticism": 0.3}, '
            '"values": ["family", "security"], '
            '"media_diet": {"tiktok": 2.0, "news": 0.5}, '
            '"decision_style": "cautious", "narrative": "我是一名教师…"}')


def test_generate_uppers_parsed_and_aligned():
    ups = la.generate_persona_uppers(_demos(3), complete_fn=_good_llm)
    assert len(ups) == 3
    u = ups[0]
    assert isinstance(u["psychographics"], pm.Psychographics)
    assert u["psychographics"].big_five["openness"] == 0.7
    assert u["psychographics"].values == ["family", "security"]
    assert isinstance(u["behavior"], pm.BehaviorProfile)
    assert u["behavior"].media_diet["tiktok"] == 2.0
    assert u["narrative"].startswith("我是一名教师")


def test_generate_uppers_failure_safe():
    def boom(system, user):
        raise RuntimeError("model down")
    ups = la.generate_persona_uppers(_demos(2), complete_fn=boom)
    assert len(ups) == 2
    assert ups[0]["narrative"] == "" and ups[0]["psychographics"].big_five == {}


def test_generate_uppers_tolerates_garbage():
    ups = la.generate_persona_uppers(_demos(1), complete_fn=lambda s, u: "no json here")
    assert ups[0]["psychographics"].values == []      # parsed to empty, no crash


def test_complete_for_binds_model():
    # fake OpenAI-style client that records the model it was called with
    calls = {}

    class _Resp:
        class choices:
            class _c:
                class message:
                    content = "hi"
            _c = _c
        choices = [type("m", (), {"message": type("x", (), {"content": "hi"})})()]

    class _Client:
        class chat:
            class completions:
                @staticmethod
                def create(model, messages, **kw):
                    calls["model"] = model
                    return type("R", (), {"choices": [
                        type("c", (), {"message": type("m", (), {"content": "ok"})})()]})()

    fn = la.complete_for("gpt-5.4", client_factory=lambda: _Client())
    out = fn("sys", "user")
    assert out == "ok" and calls["model"] == "gpt-5.4"

    fn2 = la.complete_for("grok-4.3-fast", client_factory=lambda: _Client())
    fn2("s", "u")
    assert calls["model"] == "grok-4.3-fast"


def test_upper_hook_integrates_with_build_population():
    import population_builder as pb
    marg = {"age": {"25-34": 1.0}, "gender": {"female": 1.0}}
    personas, _ = pb.build_population(
        marg, 4, upper_layer_fn=lambda demos: la.generate_persona_uppers(demos, complete_fn=_good_llm)
    )
    assert all(p.narrative.startswith("我是一名教师") for p in personas)
    assert all(p.psychographics.big_five["openness"] == 0.7 for p in personas)
