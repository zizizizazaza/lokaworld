"""Several independently built models per question, pooled: the conclusion
no longer hangs on one build's guesses, and a split is reported as such."""

import copy
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(BACKEND / "app" / "services" / "personal"))

import code_builder as cb  # noqa: E402
import decision_model as dm  # noqa: E402
import generic_engine as ge  # noqa: E402
import pipeline_v2 as p2  # noqa: E402
import report_v2 as rv  # noqa: E402
import test_code_builder as tcb  # noqa: E402


def member(stress_buy=7.0, horizon=60):
    """stress_buy low enough → buying wins in this member."""
    params = copy.deepcopy(tcb.PARAMS)
    for p in params:
        if p["id"] == "s_buy":
            p.update(value=stress_buy, low=max(0.0, stress_buy - 1.5), high=min(10.0, stress_buy + 1.5))
    m, errs = cb.assemble(*cb.parse_reply(tcb.reply(params=params))[:2], tcb.intake(), [])
    assert errs == []
    m["horizon_months"] = horizon
    return m


def test_ensemble_size_from_env(monkeypatch):
    monkeypatch.delenv("LOKA_PERSONAL_ENSEMBLE", raising=False)
    assert dm.ensemble_size() == 3
    monkeypatch.setenv("LOKA_PERSONAL_ENSEMBLE", "1")
    assert dm.ensemble_size() == 1
    monkeypatch.setenv("LOKA_PERSONAL_ENSEMBLE", "20")
    assert dm.ensemble_size() == 10


def test_decision_card_model_count_reaches_builder(monkeypatch):
    monkeypatch.setenv("LOKA_PERSONAL_ENSEMBLE", "5")
    card = {**tcb.intake(), "sim": {"models": 10, "storylines": 2}}
    intake = p2.resolve_intake("买房还是租房？", card)
    assert intake["sim"]["models"] == 10 and intake["sim"]["storylines"] == 2
    monkeypatch.setattr(dm, "use_code_model", lambda: True)
    monkeypatch.setattr(cb, "build_code_model", lambda *a: {})
    monkeypatch.setattr(dm, "pick_primary", lambda members: {"built_count": len(members)})
    model = dm.build_model("买房还是租房？", intake, complete_fn=lambda *_: "")
    assert model["built_count"] == 10
    assert dm.clamp_sim({"models": 20})["models"] == 10
    assert dm.clamp_sim({"models": 0})["models"] == 1


def test_primary_agrees_with_the_pool_and_horizons_are_shared():
    r1, r2, odd = member(7.0, horizon=48), member(6.5, horizon=60), member(0.0, horizon=72)
    pre = ge.ensemble_preview([r1, r2, odd], sims=400)
    assert pre["member_best"] == ["o2", "o2", "o1"] and pre["best"] == "o2"
    prim = dm.pick_primary([odd, r1, r2])
    assert prim is not odd                                                   # the outlier is not the primary
    assert len(prim["members"]) == 2
    assert {m["horizon_months"] for m in [prim] + prim["members"]} == {60}


def test_pooled_result_and_agreement():
    a, b, c = member(7.0), member(6.5), member(0.0)
    a["members"] = [b, c]
    res = ge.run_model(a, sims=600, with_flips=False, variants=[])
    ens = res["ensemble"]
    assert ens["n"] == 3 and res["sims_total"] == 1800
    own = [m["p_best"][res["best"]] for m in ens["members"]]
    assert abs(res["per_option"][res["best"]]["p_best"] - sum(own) / 3) < 1e-9
    assert ens["agree"] == sum(1 for m in ens["members"] if m["best"] == res["best"])
    assert ens["stable"] is (ens["agree"] == 3)


def test_report_says_when_models_split():
    f = rv.Fmt("zh", "CNY")
    res = {"options": [{"id": "o1", "label": "买房"}, {"id": "o2", "label": "租房"}], "best": "o1", "runner_up": "o2",
           "per_option": {"o1": {"p_best": 0.58}, "o2": {"p_best": 0.42}}, "flips": [],
           "ensemble": {"n": 3, "agree": 2, "stable": False,
                        "members": [{"best": "o1"}, {"best": "o1"}, {"best": "o2"}]}}
    s = rv.conclusion_generic(res, {"params": {}}, f)
    assert "58.0%" in s and "不同建模假设下，领先方案有变化，各模型结果见附录。" in s
    assert "⚠" not in s and "很接近" not in s
    res["ensemble"].update(agree=3, stable=True, members=[{"best": "o1"}] * 3)
    res["per_option"]["o1"]["p_best"] = 0.7
    s = rv.conclusion_generic(res, {"params": {}}, f)
    assert s.endswith("3 个独立搭建的模型都得出这个结论。") and "整体更好" in s


def test_agent_moves_carry_to_other_members_in_proportion(monkeypatch):
    a, b = member(), member()
    b["params"]["rate"].update(low=0.02, high=0.06, value=0.04)
    a["members"] = [b]
    info = {"template": "generic", "model": a, "params": a["params"]}
    cal = {"rate": {"label": "房贷利率", "before": 0.035, "after": 0.0405, "low": 0.03, "high": 0.045, "signal": 0.5}}
    monkeypatch.setattr(p2.la, "run_agents", lambda *x, **k: {"calibration": cal})
    monkeypatch.setattr(p2.ge, "prepare_storylines", lambda m, n: [])
    monkeypatch.setattr(p2.la, "generic_storylines", lambda m, picks, r: [])
    intake = {**tcb.intake(), "template": "generic", "sim": {"agents": 5, "rounds": 3, "storylines": 1}}
    p2.run_agent_layer("q", intake, {"nodes": []}, info, None)
    assert a["params"]["rate"]["value"] == 0.0405
    assert abs(b["params"]["rate"]["value"] - (0.04 + 0.0055 / 0.015 * 0.04)) < 1e-9     # same share of its own range
