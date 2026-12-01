"""Personal-decision v2: any question (decision_model + generic_engine), the
agent layer (life_agents), safety stop, and a generic run through the real
workflow handlers with the LLM stubbed. No network."""

import importlib.abc
import importlib.machinery
import importlib.util
import json
import sys
import types
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


class _Stub(types.ModuleType):
    __path__ = []

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return type(name, (Exception,), {})


class _StubFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def __init__(self, tops):
        self.tops = tops

    def find_spec(self, name, path, target=None):
        if name.split(".")[0] in self.tops:
            return importlib.machinery.ModuleSpec(name, self)
        return None

    def create_module(self, spec):
        return _Stub(spec.name)

    def exec_module(self, module):
        pass


def _absent(top):
    if top in sys.modules:
        return False
    try:
        return importlib.util.find_spec(top) is None
    except ValueError:
        return False


_missing = {t for t in ("openai", "zep_cloud", "jwt") if _absent(t)}
if _missing:
    sys.meta_path.insert(0, _StubFinder(_missing))

from app.services.personal import decision_model as dm      # noqa: E402
from app.services.personal import generic_engine as ge      # noqa: E402
from app.services.personal import life_agents as la         # noqa: E402
from app.services.personal import pipeline_v2 as p2         # noqa: E402
from app.services import workflow_nodes as wn               # noqa: E402
from app.services.workflow_planner import plan_personal_dag  # noqa: E402

Q = "我 29 岁，月薪 3.5 万，存款 60 万。要不要辞职读两年全日制 MBA（总花费 80 万），还是继续工作争取升职？"


def P(pid, v, lo, hi, kind="money", used=True):
    return {"id": pid, "label": pid, "kind": kind, "value": v, "low": lo, "high": hi,
            "used": used, "source_kind": "model_estimate"}


def mba_model(**over):
    m = {
        "horizon_months": 60, "currency": "CNY", "lang": "zh",
        "options": [{"id": "o1", "label": "MBA"}, {"id": "o2", "label": "keep job"}],
        "dimensions": [{"id": "money", "label": "money", "kind": "money", "weight": 3, "better": "higher"},
                       {"id": "growth", "label": "growth", "kind": "score", "weight": 2, "better": "higher"}],
        "params": {
            "tuition": P("tuition", -400000, -450000, -350000),
            "salary_now": P("salary_now", 25000, 25000, 25000),
            "salary_after": P("salary_after", 38000, 28000, 50000),
            "p_good_job": P("p_good_job", 0.6, 0.4, 0.8, "prob"),
            "bonus_job": P("bonus_job", 8000, 3000, 12000),
            "lvl_mba": P("lvl_mba", 7, 6, 8, "score"), "lvl_stay": P("lvl_stay", 5, 4, 6, "score"),
            "p_layoff": P("p_layoff", 0.15, 0.05, 0.3, "prob"),
            "layoff_cost": P("layoff_cost", -150000, -250000, -80000),
        },
        "baseline": {"o1": {"money": {"monthly": None, "upfront": "tuition"}, "growth": {"level": "lvl_mba"}},
                     "o2": {"money": {"monthly": "salary_now", "upfront": None}, "growth": {"level": "lvl_stay"}}},
        "events": [
            {"id": "job_after", "label": "job after MBA", "option": "o1", "prob": 1.0, "window": [24, 24],
             "effects": [{"dimension": "money", "monthly": "salary_after"}], "switch_to": None},
            {"id": "good_job", "label": "better job", "option": "o1", "prob": "p_good_job", "window": [24, 30],
             "effects": [{"dimension": "money", "monthly": "bonus_job"}, {"dimension": "growth", "shift": 1}],
             "switch_to": None},
            {"id": "layoff", "label": "layoff", "option": "all", "prob": "p_layoff", "window": [0, 60],
             "effects": [{"dimension": "money", "once": "layoff_cost"}], "switch_to": None},
        ],
        "variants": [{"key": "cheap", "label": "cheaper", "change": {"tuition": -200000}}],
    }
    m.update(over)
    return m


# ─────────────────────────────────────────────────────────── generic engine ──

def test_engine_matches_closed_form_and_is_reproducible():
    m = mba_model()
    r1 = ge.run_model(m, sims=4000, with_flips=False)
    r2 = ge.run_model(m, sims=4000, with_flips=False)
    assert r1["per_option"]["o1"]["dims"]["money"]["mean"] == r2["per_option"]["o1"]["dims"]["money"]["mean"]
    for o in ("o1", "o2"):
        mc = r1["check"][o]["money_mean_mc"]
        an = r1["check"][o]["money_mean_analytic"]
        assert abs(mc - an) / abs(an) < 0.02, (o, mc, an)
    assert abs(sum(r1["per_option"][o]["p_best"] for o in ("o1", "o2")) - 1) < 1e-9


def test_a_what_if_changes_only_what_it_touches():
    """Common random numbers: fixing a parameter must not shift the random
    stream. Fixing a parameter at the value every life already draws (low ==
    high) must give exactly the base result, and fixing an unused one too."""
    m = mba_model(variants=[])
    m["params"]["unused"] = P("unused", 5, 1, 9, used=False)
    base = ge.run_model(m, sims=2000, with_flips=False, variants=[])
    same = ge.run_model(m, sims=2000, with_flips=False,
                        variants=[{"key": "s", "label": "s", "change": {"salary_now": 25000}},
                                  {"key": "u", "label": "u", "change": {"unused": 7}}])
    for v in same["variants"]:
        assert v["per_option"]["o1"]["p_best"] == base["per_option"]["o1"]["p_best"]
        assert v["per_option"]["o1"]["dims"]["money"]["mean"] == base["per_option"]["o1"]["dims"]["money"]["mean"]


def test_cheaper_variant_helps_the_option_it_touches():
    r = ge.run_model(mba_model(), sims=3000, with_flips=False)
    v = r["variants"][0]
    assert v["per_option"]["o1"]["utility_mean"] > r["per_option"]["o1"]["utility_mean"]


def test_lower_is_better_dimension_flips_the_comparison():
    m = mba_model()
    m["dimensions"] = [{"id": "growth", "label": "stress", "kind": "score", "weight": 1, "better": "higher"}]
    hi = ge.run_model(m, sims=2000, with_flips=False)
    m["dimensions"][0]["better"] = "lower"
    lo = ge.run_model(m, sims=2000, with_flips=False)
    assert hi["best"] == "o1" and lo["best"] == "o2"
    assert lo["per_option"]["o2"]["dims"]["growth"]["p_best"] > 0.9


def test_flip_point_found_inside_range():
    r = ge.run_model(mba_model(), sims=2000)
    fl = next(x for x in r["flips"] if x["param"] == "salary_after")
    assert fl["flip_at"] is not None and 28000 < fl["flip_at"] < 50000
    assert (fl["gap_low"] > 0) != (fl["gap_high"] > 0)


def test_switch_event_moves_the_path_onto_the_other_baseline():
    m = mba_model()
    m["events"].append({"id": "quit", "label": "drop out", "option": "o1", "prob": 1.0, "window": [6, 6],
                        "effects": [], "switch_to": "o2"})
    r = ge.run_model(m, sims=500, with_flips=False)
    po = r["per_option"]["o1"]
    assert po["switch_rate"] == 1.0
    assert po["event_rates"]["job_after"] == 0.0        # left the path before graduation
    assert r["check"]["o1"]["money_mean_analytic"] is None


def test_storylines_have_rounds_of_facts():
    m = mba_model()
    picks = ge.prepare_storylines(m, 3, sims=500)
    stories = la.generic_storylines(m, picks, 4)
    assert len(stories) == 3 and all(len(s["rounds"]) == 4 for s in stories)
    assert "MBA" in stories[0]["rounds"][0]["facts"][0]


# ─────────────────────────────────────────────────────────── model build ──

def _intake():
    return {"lang": "zh", "summary": "MBA?", "currency": "CNY", "horizon_years": None,
            "options": [{"id": "o1", "label": "读 MBA"}, {"id": "o2", "label": "继续工作"}],
            "dimensions": [{"id": "money", "label": "钱", "kind": "money", "weight": 3, "better": "higher"},
                           {"id": "stress", "label": "压力", "kind": "score", "weight": 2, "better": "lower"}],
            "inputs": [{"id": "salary_now", "label": "月薪", "value": 35000, "unit": "money_per_month", "stated": True},
                       {"id": "post_salary", "label": "MBA 后月薪", "value": None, "unit": "money_per_month", "stated": False}],
            "variants": []}


def _raw_model(**over):
    raw = {"horizon_months": 24,
           "params": [{"id": "salary_now", "label": "x", "kind": "money", "value": 1, "low": 0, "high": 2},
                      {"id": "post_salary", "label": "MBA 后月薪", "kind": "money", "value": 50000, "low": 40000, "high": 70000},
                      {"id": "fees", "label": "学费", "kind": "money", "value": -800000, "low": -900000, "high": -700000},
                      {"id": "p_job", "label": "找到工作", "kind": "prob", "value": 1.4, "low": 0.5, "high": 1.2},
                      {"id": "lvl", "label": "压力", "kind": "score", "value": 7, "low": 5, "high": 9}],
           "baseline": [{"option": "o1", "dimension": "money", "upfront": "fees"},
                        {"option": "o1", "dimension": "stress", "level": "lvl"},
                        {"option": "o2", "dimension": "money", "monthly": "salary_now"},
                        {"option": "o2", "dimension": "stress", "level": 4}],
           "events": [{"id": "job", "label": "毕业找到工作", "option": "o1", "prob": "p_job", "window": [24, 26],
                       "effects": [{"dimension": "money", "monthly": "post_salary"}]}]}
    raw.update(over)
    return raw


def test_validate_model_keeps_stated_inputs_and_extends_horizon():
    model, problems = dm.validate_model(_raw_model(), _intake())
    assert model is not None, problems
    p = model["params"]
    assert p["salary_now"]["value"] == 35000 and p["salary_now"]["low"] == p["salary_now"]["high"] == 35000
    assert p["salary_now"]["source_kind"] == "user"
    assert p["post_salary"]["estimated_input"]
    assert p["p_job"]["value"] == 1.0 and p["p_job"]["high"] <= 1.0      # probabilities clamped
    assert model["horizon_months"] >= 24 + 36                             # payoff after graduation counted


def test_validate_model_respects_a_stated_horizon():
    it = _intake()
    it["horizon_years"] = 3
    model, _ = dm.validate_model(_raw_model(), it)
    assert model["horizon_months"] == 36


def test_validate_model_rejects_missing_baselines():
    raw = _raw_model(baseline=[{"option": "o1", "dimension": "money", "upfront": "fees"}])
    model, problems = dm.validate_model(raw, _intake())
    assert model is None and any("missing baseline" in x for x in problems)


def test_shared_money_counts_once_per_option_and_cashless_money_is_rejected():
    m = mba_model(shared={"upfront": 600000.0, "monthly": None})
    r = ge.run_model(m, sims=1000, with_flips=False, variants=[])
    r0 = ge.run_model(mba_model(), sims=1000, with_flips=False, variants=[])
    for o in ("o1", "o2"):
        assert abs(r["per_option"][o]["dims"]["money"]["mean"] - r0["per_option"][o]["dims"]["money"]["mean"] - 600000) < 1
        assert abs(r["check"][o]["money_mean_analytic"] - r0["check"][o]["money_mean_analytic"] - 600000) < 1
    raw = _raw_model(baseline=[{"option": "o1", "dimension": "money", "monthly": 0},
                               {"option": "o1", "dimension": "stress", "level": "lvl"},
                               {"option": "o2", "dimension": "money", "monthly": None, "upfront": 0},
                               {"option": "o2", "dimension": "stress", "level": 4}],
                     events=[{"id": "x", "label": "x", "option": "o1", "prob": 0.5,
                              "effects": [{"dimension": "stress", "shift": 1}]}],
                     shared={"upfront": 600000})
    model, problems = dm.validate_model(raw, _intake())
    assert model is None and any("no option-specific cash flows" in p for p in problems)


def test_build_model_repairs_then_fails_loudly(monkeypatch):
    monkeypatch.setenv("LOKA_PERSONAL_CODE_MODEL", "0")      # the JSON schema builder
    calls = []

    def bad(s, u):
        calls.append(u)
        return "{}"
    with pytest.raises(dm.ModelBuildError):
        dm.build_model(Q, _intake(), None, bad)
    assert len(calls) == 3 and "could not be used" in calls[-1]


def test_review_round_replaces_the_draft_only_when_the_fix_validates():
    fixed = _raw_model()
    fixed["baseline"][2] = {"option": "o2", "dimension": "money", "monthly": "salary_now", "upfront": 100000}
    seen = []

    def llm(s, u):
        if "QUANTITATIVE DECISION MODEL" in s:
            return json.dumps(_raw_model(), ensure_ascii=False)
        seen.append(u)
        return json.dumps({"changes": ["加上了存款"], "model": fixed}, ensure_ascii=False)
    m = dm.build_model(Q, _intake(), None, llm)
    assert m["review_changes"] == ["加上了存款"] and m["baseline"]["o2"]["money"]["upfront"] == 100000.0
    assert "QUICK SIMULATION" in seen[0] and "draft_before_review" in m

    def llm_bad(s, u):
        return json.dumps(_raw_model(), ensure_ascii=False) if "QUANTITATIVE" in s else '{"model": {"events": []}}'
    m = dm.build_model(Q, _intake(), None, llm_bad)
    assert m["review_changes"] == [] and "draft_before_review" not in m


def test_soft_checks_catch_unused_stated_money_and_positive_costs():
    it = _intake()
    it["inputs"].append({"id": "monthly_rent", "label": "月租", "value": 5500, "unit": "money_per_month", "stated": True})
    raw = _raw_model()
    raw["params"].append({"id": "commute_cost", "label": "通勤费", "kind": "money", "value": 300, "low": 200, "high": 500})
    raw["baseline"][2] = {"option": "o2", "dimension": "money", "monthly": "commute_cost"}
    model, _ = dm.validate_model(raw, it)
    soft = dm.soft_checks(model, it)
    assert any("月租" in s and "never used" in s for s in soft)
    assert any("通勤费" in s and "cost" in s for s in soft)
    raw["baseline"][2] = {"option": "o2", "dimension": "money", "monthly": "-commute_cost"}
    raw["shared"] = {"monthly": "salary_now"}
    raw["baseline"].append({"option": "o1", "dimension": "money", "monthly": "-monthly_rent"})
    model, _ = dm.validate_model(raw, it)
    assert [i for i in dm.soft_check_items(model, it) if i["code"] != "no_cash_return"] == []
    # the minus reference subtracts in the engine and in the closed form
    r = ge.run_model(model, sims=500, with_flips=False, variants=[])
    assert r["check"]["o2"]["money_mean_analytic"] == pytest.approx(
        (35000 - (200 + 300 + 500) / 3) * model["horizon_months"], rel=1e-9)


def test_build_model_redrafts_on_soft_problems_and_keeps_a_valid_fallback(monkeypatch):
    monkeypatch.setenv("LOKA_PERSONAL_CODE_MODEL", "0")      # the JSON schema builder
    it = _intake()
    it["inputs"].append({"id": "monthly_rent", "label": "月租", "value": 5500, "unit": "money_per_month", "stated": True})
    calls = []

    def llm(s, u):
        calls.append(s[:20])
        if "QUANTITATIVE" in s:
            return json.dumps(_raw_model(), ensure_ascii=False) if len(calls) == 1 else "{}"
        return "{}"
    m = dm.build_model(Q, it, None, llm)
    assert m["open_problems"] and "月租" in m["open_problems"][0]


def test_yearly_inputs_become_monthly_and_yearly_flows_are_flagged():
    it = _intake()
    it["inputs"].append({"id": "offer", "label": "年薪", "value": 240000, "unit": "money_per_year", "stated": True})
    it["variants"] = [{"key": "v", "label": "更高", "change": {"offer": 360000}}]
    mi = dm.monthly_intake(it)
    off = next(i for i in mi["inputs"] if i["id"] == "offer")
    assert off["value"] == 20000 and off["unit"] == "money_per_month" and "月均" in off["label"]
    assert mi["variants"][0]["change"]["offer"] == 30000
    raw = _raw_model()
    raw["params"].append({"id": "annual_cost", "label": "每年开销", "kind": "money", "value": 120000, "low": 100000, "high": 140000})
    raw["shared"] = {"monthly": "-annual_cost"}
    model, _ = dm.validate_model(raw, it)
    assert any("yearly figure" in s for s in dm.soft_checks(model, it))


def test_thin_question_is_flagged():
    assert dm.is_thin("要不要辞职？", [])
    assert not dm.is_thin("要不要辞职？", [{"value": 30000}])
    assert not dm.is_thin(Q, [])


def test_intake_horizon_rule_and_dimension_direction_survive_normalize():
    card = dm.normalize_card({"template": "generic", "lang": "zh", "options": [{"label": "A"}, {"label": "B"}],
                              "inputs": [{"id": "rate", "label": "比例", "value": 40, "unit": "percent", "stated": True}],
                              "dimensions": [{"id": "regret", "label": "后悔", "kind": "score", "better": "lower"}],
                              "sim": {"agents": 999, "rounds": 0}}, Q)
    assert card["inputs"][0]["value"] == 0.4 and card["inputs"][0]["unit"] == "ratio"
    assert card["dimensions"][0]["better"] == "lower"
    assert card["sim"] == {"agents": 500, "rounds": 3, "storylines": 3, "models": dm.ensemble_size()}


# ─────────────────────────────────────────────────────────── agent layer ──

def _cast(n_recruiters=1):
    rec = [{"id": f"recruiters__{i + 1}", "name": f"招聘方{i + 1}", "persona": ""} for i in range(n_recruiters)] \
        if n_recruiters > 1 else [{"id": "recruiters", "name": "招聘方", "persona": ""}]
    return {"protagonist": {"name": "我", "persona": "",
                            "choices": [{"id": "go", "label": "坚持", "effects": {"p": 0.5}},
                                        {"id": "wait", "label": "观望", "effects": {}}]},
            "roles": [{"id": "a", "name": "伴侣", "kind": "person", "collective": False, "influence": 3,
                       "persona": "", "members": [{"id": "a", "name": "伴侣", "persona": ""}],
                       "choices": [{"id": "up", "label": "支持", "effects": {"p": 1.0, "fixed": 1.0}},
                                   {"id": "down", "label": "反对", "effects": {"p": -1.0}}]},
                      {"id": "recruiters", "name": "招聘方", "kind": "organization", "collective": True,
                       "influence": 3, "persona": "", "members": rec,
                       "choices": [{"id": "hire", "label": "给offer", "effects": {"p": -1.0}},
                                   {"id": "wait", "label": "观望", "effects": {}}]}]}


def _resp(agent_id, role_id, choice, label):
    return {"agent_id": agent_id, "role_id": role_id, "name": agent_id, "choice": choice,
            "choice_label": label, "probs": {choice: 1.0}, "say": ""}


def test_calibration_stays_inside_range_and_skips_fixed_params():
    params = {"p": {"label": "p", "value": 0.5, "low": 0.4, "high": 0.6},
              "fixed": {"label": "f", "value": 1.0, "low": 1.0, "high": 1.0}}
    stories = [{"label": "A", "weight": 1.0, "log": [
        {"label": "r1", "responses": [_resp("a", "a", "up", "支持")],
         "decision": {**_resp("protagonist", "protagonist", "go", "坚持")}}]}]
    cal = la.calibrate(params, _cast(), stories)
    assert "fixed" not in cal
    c = cal["p"]
    assert 0.5 < c["after"] <= 0.6 and c["drivers"]
    stories[0]["log"] *= 50                         # an all-out push cannot pass the bound
    assert la.calibrate(params, _cast(), stories)["p"]["after"] <= 0.6


def test_more_agent_decisions_move_an_assumption_further():
    params = {"p": {"label": "p", "value": 0.5, "low": 0.0, "high": 1.0}}

    def run(n_members, rounds):
        cast = _cast(n_members)
        log = [{"label": f"r{i}", "responses": [_resp(m["id"], "recruiters", "hire", "给offer")
                                                 for m in cast["roles"][1]["members"]]} for i in range(rounds)]
        return la.calibrate(params, cast, [{"label": "A", "weight": 1, "log": log}])["p"]
    few, many = run(2, 3), run(60, 6)
    assert few["signal"] == many["signal"] == -1.0           # everyone hires → p down, fully agreed
    assert 0.5 > few["after"] > many["after"] >= 0.05        # more evidence → further, never past 90%
    assert many["confidence"] > 0.9 > 0.1 > few["confidence"] > 0


def test_a_big_group_does_not_outvote_a_single_person():
    """The partner pushes p up; the recruiters push it down. With 1 recruiter
    or 40, the result is the same — a role counts once, by its influence."""
    params = {"p": {"label": "p", "value": 0.5, "low": 0.0, "high": 1.0}}

    def run(n):
        cast = _cast(n)
        resp = [_resp("a", "a", "up", "支持")] + [_resp(m["id"], "recruiters", "hire", "给offer")
                                                 for m in cast["roles"][1]["members"]]
        return la.calibrate(params, cast, [{"label": "A", "weight": 1, "log": [{"label": "r1", "responses": resp}]}])["p"]
    one, forty = run(1), run(40)
    assert one["signal"] == pytest.approx(0.0) and forty["signal"] == pytest.approx(0.0)
    assert forty["after"] == pytest.approx(one["after"])
    assert "40/40" in " ".join(d["agent"] for d in forty["drivers"])


def test_allocate_gives_extra_agents_to_collective_roles_by_influence():
    roles = [{"id": "spouse", "kind": "person", "collective": False, "influence": 5},
             {"id": "boss", "kind": "person", "collective": False, "influence": 4},
             {"id": "recruiters", "kind": "organization", "collective": True, "influence": 4},
             {"id": "customers", "kind": "market", "collective": True, "influence": 2}]
    a = la.allocate(roles, 49)
    assert sum(a.values()) == 49 and a["spouse"] == 1 and a["boss"] == 1
    assert a["recruiters"] > a["customers"] > 1
    small = la.allocate(roles, 2)
    assert small == {"spouse": 1, "boss": 1}
    # an abstract force marked collective still stays one voice
    roles.append({"id": "rates", "kind": "channel", "collective": True, "influence": 5})
    a = la.allocate(roles, 199)
    assert a["rates"] == 1 and sum(a.values()) == 199


def test_report_markdown_fixes():
    from app.services.personal import report_v2 as rv
    assert rv.fix_md("**决定结果的变量：**月薪") == "**决定结果的变量**：月薪"
    assert rv.fix_md("**模型之外的风险：**\n- a") == "**模型之外的风险：**\n- a"     # already renders, untouched
    assert rv.short_label("MBA毕业后6个月内找到满意工作概率") == "MBA毕业后6个…"


def test_auto_what_ifs_and_flip_shares_when_none_were_asked():
    m = mba_model(variants=[])
    m["lang"] = "zh"
    r = ge.run_model(m, sims=1500)
    assert r["variants_auto"] and len(r["variants"]) == 2
    assert all(v["auto"] and ("高" in v["label"] or "低" in v["label"]) for v in r["variants"])
    fl = r["flips"][0]
    assert 0.0 <= fl["share_low"] <= 1.0 and 0.0 <= fl["share_high"] <= 1.0
    # explicit empty list (internal diagnostics) → no what-ifs at all
    assert ge.run_model(m, sims=300, with_flips=False, variants=[])["variants"] == []


def test_outcomes_table_is_transposed_and_lower_is_better_tails_swap():
    import json, re
    from app.services.personal import report_v2 as rv
    m = mba_model(variants=[])
    m["lang"] = "zh"
    m["dimensions"][-1]["better"] = "lower"
    r = ge.run_model(m, sims=600, with_flips=False, variants=[])
    md = rv._g_outcomes(r, m, rv.Fmt("zh", "CNY"))
    rows = [l for l in md.splitlines() if l.startswith("|") and not l.startswith("|---")]
    assert all(l.count("|") == len(r["options"]) + 2 for l in rows)      # one column per option
    ex = [json.loads(x) for x in re.findall(r"\[\[exhibit\]\](\{.*?\})\[\[/exhibit\]\]", md)]
    d = m["dimensions"][-1]
    bars = next(e for e in ex if e.get("type") == "grouped_bars" and e["title"] == rv.dlabel(d, rv.Fmt("zh", "CNY")))
    worst = next(s for s in bars["series"] if s["name"] == "差的 10%")["data"]
    best = next(s for s in bars["series"] if s["name"] == "好的 10%")["data"]
    assert all(w >= b for w, b in zip(worst, best))                      # lower is better → worst is the high tail


def test_problem_text_reads_without_ids():
    item = {"code": "unused_input", "label": "月租", "msg": "the person's stated number \"月租\" (monthly_rent) ..."}
    assert dm.problem_text(item, "zh") == "你给的「月租」没有被模型用上"


def test_conclusion_distinguishes_average_from_frequency_of_winning():
    from app.services.personal import report_v2 as rv
    res = {"options": [{"id": "o1", "label": "读MBA"}, {"id": "o2", "label": "继续工作"}], "best": "o2",
           "runner_up": "o1", "flips": [],
           "per_option": {"o1": {"p_best": 0.522}, "o2": {"p_best": 0.478}}}
    s = rv.conclusion_generic(res, {"params": {}}, rv.Fmt("zh", "CNY"))
    assert "「继续工作」平均综合得分最高" in s and "「读MBA」领先的次数最多，占 52.2%" in s


def test_members_get_distinct_names_and_fallbacks():
    role = {"id": "rec", "name": "招聘方", "persona": "p"}
    ms = la.expand_members(role, 5, "zh", lambda s, u: '{"members": [{"name": "外企HR"}, {"name": "外企HR"}]}')
    assert len(ms) == 5 and len({m["name"] for m in ms}) == 5
    assert ms[0]["id"] == "rec__1" and ms[2]["name"].startswith("招聘方")
    assert la.expand_members(role, 1, "zh", None) == [{"id": "rec", "name": "招聘方", "persona": "p"}]


def test_rounds_batch_members_and_tag_replies_with_their_storyline_post():
    stories = [{"key": k, "label": f"故事线 {k}", "premise": "", "weight": 1.0,
                "rounds": [{"label": "第 1 阶段", "facts": [f"事实{k}"]}]} for k in "AB"]
    calls = []

    def llm(s, u):
        calls.append(s[:24])
        if "You play the MEMBERS" in s:
            if "伴侣" in u.split("\n")[0]:
                return _members_answer(u, {"up": 0.7, "down": 0.3}, "好")
            return _members_answer(u, {"hire": 1.0}, "来面试")
        return '{"choice": "go", "probs": {"go": 1}, "say": "走"}'
    cast = _cast(30)                                  # 30 recruiters → 3 batches per storyline
    out = la.run_rounds(Q, "MBA?", "zh", cast, stories, llm, max_workers=4)
    group_calls = sum(1 for c in calls if c.startswith("You play the MEMBERS"))
    assert group_calls == 2 * (1 + 3)                 # (partner + 3 recruiter batches) × 2 storylines
    assert out["stats"]["members_missing"] == 0
    posts = {a["action_args"]["content"][:60] for a in out["actions"] if a["action_type"] == "CREATE_POST"}
    assert len(posts) == 2
    for s in stories:
        rd = s["log"][0]
        assert len(rd["responses"]) == 31 and rd["decision"]["choice"] == "go"
        post = next(p for p in posts if s["label"] in p)
        mine = [a for a in out["actions"] if a["action_type"] == "CREATE_COMMENT"
                and a["action_args"]["post_content"] == post]
        assert len(mine) == 32                       # 31 agents + the protagonist, on THIS storyline


def test_bad_agent_output_falls_back_to_neutral_choice():
    pick = la._choose(None, _cast()["protagonist"]["choices"])
    assert pick["choice"] == "wait" and not pick["ok"]
    pick = la._choose({"choice": "nope", "probs": {"go": 3, "zzz": 1}}, _cast()["protagonist"]["choices"])
    assert pick["choice"] == "go" and pick["probs"] == {"go": 1.0}


# ─────────────────────────────────────────────────────────────── safety ──

def test_safety_question_never_simulates(tmp_path, monkeypatch):
    def llm(s, u):
        return '{"kind": "safety", "safety_category": "self_harm", "summary": "x"}'
    a = dm.analyze("我不想活了，要不要结束一切", llm)
    assert a["kind"] == "safety" and "12356" in a["message"]
    with pytest.raises(p2.SafetyStop):
        p2.resolve_intake("q", a)
    ctx = wn.NodeContext(run_dir=tmp_path, requirement="q", backend_url="http://x", agent_count=5, max_rounds=1)
    ctx.sim_kind, ctx.personal_profile, ctx.project_id = "personal", a, "proj_test"
    events = []
    ctx.emit_event_cb = lambda t, d, n=None: events.append((t, d))
    with pytest.raises(RuntimeError):
        wn.dispatch_node(ctx, plan_personal_dag("q").nodes[0])
    assert events and events[0][0] == "personal_safety"


def test_generic_card_needs_two_options():
    with pytest.raises(p2.MissingProfileError):
        p2.resolve_intake(Q, {"template": "generic", "lang": "zh", "options": [{"label": "only one"}]})


# ──────────────────────────────────────────── generic run through handlers ──

def test_run_summary_keeps_the_threshold_parameters_currency(tmp_path, monkeypatch):
    summary = {"best": "o1", "options": [], "sims": 10,
               "per_option": {"o1": {"p_best": 1}},
               "flips": [{"param": "salary", "kind": "money", "currency": "HKD", "flip_at": 35000}]}
    events = {}
    ctx = wn.NodeContext(run_dir=tmp_path, requirement="q", backend_url="http://x", agent_count=5, max_rounds=1)
    ctx.artifacts.update(intake={"template": "generic"}, assumptions={})
    ctx.emit_event_cb = lambda name, data, _node=None: events.update({name: data})
    monkeypatch.setattr(p2, "run_any_engine", lambda *args, **kwargs: summary)
    wn.handle_decision_engine(ctx, types.SimpleNamespace(id="decision_engine"))
    assert events["decision_ready"]["flips"][0]["currency"] == "HKD"


def test_method_explains_counts_and_collapses_calculation_details():
    from app.services.data_adapter import md_to_sections
    from app.services.personal import report_v2 as rv

    model = mba_model()
    model["review_changes"] = ["internal correction"]
    res = ge.run_model({**model, "members": [mba_model(), mba_model()]}, sims=100, with_flips=False, variants=[])
    body = rv._subsection(rv._g_assumptions(res, model, rv.Fmt("zh", "CNY")))
    assert "3 套模型，每套模拟 100 条情景，共 300 条" in body
    assert "内部" not in body and "修正了" not in body and "受限环境" not in body
    sections = md_to_sections(f"# 个人决策推演：测试\n\n## 1. 结论\n\n结果\n\n## 附录\n\n{body}")
    assert len(sections) == 1
    assert '<details class="report-calculation"><summary>查看计算细节</summary>' in sections[0]["body"]


WORLD = json.dumps({"summary": "MBA 岔路", "nodes": [
    {"id": "self", "name": "我", "kind": "self", "role": "", "influence": 5},
    {"id": "school", "name": "商学院", "kind": "organization", "role": "", "influence": 4},
    {"id": "boss", "name": "现任老板", "kind": "person", "role": "", "influence": 4},
    {"id": "market", "name": "就业市场", "kind": "market", "role": "", "influence": 3}], "edges": []},
    ensure_ascii=False)
CAST = json.dumps({
    "protagonist": {"name": "我", "persona": "PM", "choices": [{"id": "stay", "label": "坚持", "effects": {}}]},
    "agents": [{"id": "boss", "name": "现任老板", "kind": "person", "persona": "想留人",
                "choices": [{"id": "promote", "label": "给升职", "effects": {"p_job": -0.5}},
                            {"id": "wait", "label": "观望", "effects": {}}]},
               {"id": "school", "name": "商学院就业办", "kind": "organization", "persona": "",
                "choices": [{"id": "help", "label": "推荐", "effects": {"p_job": 1},
                             "verify": "向商学院就业办确认可参加哪些校招和实习。"}]}]}, ensure_ascii=False)


def _members_answer(user, probs, say):
    import re as _re
    ids = _re.findall(r"^- (\S+?): ", user, flags=_re.M)
    choice = max(probs, key=probs.get)
    return json.dumps({"members": [{"id": i, "choice": choice, "probs": probs, "say": say} for i in ids]},
                      ensure_ascii=False)


def generic_llm(s, u):
    if "WORLD BUILDER" in s:
        return WORLD
    if "QUANTITATIVE DECISION MODEL" in s:
        return json.dumps(_raw_model(), ensure_ascii=False)
    if "You cast the AGENTS" in s:
        return CAST
    if "You create the individual MEMBERS" in s:
        return '{"members": [{"name": "外企HR", "persona": "看重稳定"}, {"name": "创业公司CTO", "persona": "看重实操"}]}'
    if "You play the MEMBERS" in s:
        return _members_answer(u, {"help": 1} if "商学院" in u.split("\n")[0] else {"wait": 1},
                               "我们会推荐你。" if "商学院" in u.split("\n")[0] else "再说。")
    if "You play ONE role" in s:
        return '{"choice": "stay", "probs": {"stay": 1}, "say": "先这样。"}'
    if "You write short prose" in s:
        return '{"framing": "钱和压力在拉扯。", "stories": {"A": "你读了。"}, "world_note": "老板很关键。"}'
    raise AssertionError(s[:60])


def test_generic_run_through_handlers(tmp_path, monkeypatch):
    monkeypatch.setattr(wn, "_personal_llm", lambda mt, temp: generic_llm)
    from app.services import web_search
    monkeypatch.setattr(web_search, "is_configured", lambda: False)
    real = p2.run_any_engine
    monkeypatch.setattr(p2, "run_any_engine", lambda *a, **k: real(*a, **{**k, "sims": 1500}))
    card = dict(_intake(), template="generic", kind="decision", sim={"agents": 4, "rounds": 3, "storylines": 2})
    ctx = wn.NodeContext(run_dir=tmp_path, requirement=Q, backend_url="http://x", agent_count=5, max_rounds=1)
    ctx.sim_kind, ctx.personal_profile, ctx.project_id = "personal", card, "proj_test"
    events = []
    ctx.emit_event_cb = lambda t, d, n=None: events.append((t, d))
    for node in plan_personal_dag(Q, personal_profile=card).nodes:
        wn.dispatch_node(ctx, node)
    types_ = [t for t, _ in events]
    # 4 agents requested → raised to the minimum of 5: the person, the boss, and
    # 3 members of the school's careers office (the collective role)
    assert types_.count("round_progress") == 3 and types_.count("agent_spawned") == 5
    res = json.loads((tmp_path / "06_decision.json").read_text(encoding="utf-8"))
    assert res["template"] == "generic" and res["best"] in ("o1", "o2")
    assm = json.loads((tmp_path / "02_decision_assumptions.json").read_text(encoding="utf-8"))
    p_job = assm["model"]["params"]["p_job"]
    assert not p_job.get("agent_adjusted")
    roles = json.loads((tmp_path / "07_life_agents.json").read_text(encoding="utf-8"))
    assert roles["record_version"] == 2
    roster_ids = {a["id"] for a in roles["roster"]}
    posts = {a["id"]: a for a in roles["actions"] if a["action_type"] == "CREATE_POST"}
    assert all(a["agent_id"] in roster_ids for a in roles["actions"])
    assert all(posts[a["reply_to"]]["scenario_id"] == a["scenario_id"]
               for a in roles["actions"] if a["action_type"] == "CREATE_COMMENT")
    assert roles["exploration"] and roles["calibration"] == {}
    assert len({s["path"] for s in roles["storylines"]}) == 2
    assert roles["verification"][0]["check"] == "向商学院就业办确认可参加哪些校招和实习。"
    md = (tmp_path / "05c_report.md").read_text(encoding="utf-8")
    assert "（越低越好）" in md and "Agent 推演" in md and "🟢 你给的" in md
    from app.services import data_adapter
    payload = data_adapter.build_report_payload(report_md=md, requirement=Q, report_json={"outline": {"title": "t"}})
    assert [s["title"] for s in payload["sections"]] == [
        "结论", "各方案差在哪", "关键风险与情景变化", "推演中的现实摩擦", "做决定前，先核实什么",
    ]
    assert "故事线里的关键转折" not in payload["sections"][1]["body"]
    assert 'class="inline-exhibit"' in payload["sections"][1]["body"]
    assert 'class="inline-exhibit"' not in payload["sections"][0]["body"]
    assert 'class="inline-exhibit"' not in payload["sections"][2]["body"]
    assert "向商学院就业办确认可参加哪些校招和实习" in payload["sections"][-1]["body"]
    appendix = payload["sections"][-1]["body"].split('<details class="report-appendix"><summary>附录</summary>')[1]
    assert "Agent 推演" in appendix and "故事线里的关键转折" in appendix and "参数" in appendix and "</details>" in appendix
    from app.services import report_pdf
    print_html = report_pdf._build_html(tmp_path)
    assert "Agent 推演" in print_html and "<details" not in print_html
    n_ex = sum(s["body"].count('class="inline-exhibit"') for s in payload["sections"])
    assert n_ex == md.count("[[exhibit]]") >= 4


def test_personal_report_payload_preserves_saved_respondent_quotes():
    from app.services.data_adapter import build_report_payload

    quote = "199一个月，我得先算算能省多少人工。"
    body = f'## 4. 受访者原声\n\n- **`#20` 张婷**："{quote}"\n'
    appendix = f'## 附录\n\n#### 查看计算细节\n\n"{quote}"\n'
    for title in ("个人决策推演：定价调研", "Personal decision: Pricing survey"):
        payload = build_report_payload(report_md=f'# {title}\n\n"{quote}"\n\n{body}\n{appendix}')
        assert quote in payload["abstract"]
        assert payload["sections"][0]["body"].count(quote) == 2

    consulting = build_report_payload(report_md=f"# Market report\n\n{body}")
    assert quote not in consulting["sections"][0]["body"]


def test_computed_answers_are_rendered_in_the_first_section():
    from app.services.personal import report_v2 as rv

    m = mba_model()
    m["params"]["p_good_job"]["label"] = "找到好工作的概率"
    r = ge.run_model(m, sims=100, with_flips=False, variants=[])
    r["answers"] = [
        {"q": "继续工作还是去读书？", "how": "compare"},
        {"q": "新工作能找到吗？", "how": "event", "rate": {"o1": 0.0, "o2": 0.25}, "applies_to": ["o2"]},
        {"q": "少拿多少工资？", "how": "metric", "label": "放弃的工资", "unit": "money",
         "values": {"o2": {"p10": 200000, "p50": 225000, "p90": 250000}}},
        {"q": "从哪个概率起会翻转？", "how": "threshold", "param": "p_good_job",
         "points": [{"x": 0.2, "best": "o1"}, {"x": 0.4, "best": "o2"}]},
        {"q": "如果存款翻倍？", "how": "what_if", "best": "o1",
         "base_shares": {"o1": 0.6, "o2": 0.4}, "shares": {"o1": 0.7, "o2": 0.3}},
        {"q": "三十年后呢？", "how": "cannot", "why": "这次只模拟了题目指定的期限。"},
    ]
    from app.services import data_adapter
    report = rv.build_generic_report(Q, _intake(), {}, {"model": m}, None, r, use_llm=False)
    conclusion = data_adapter.md_to_sections(report["markdown"])[0]["body"]
    for expected in ("继续工作还是去读书？", "25.0%", "少拿多少工资？", "放弃的工资", "22.5 万元",
                     "20.0% 与 40.0% 之间", "60.0% → 70.0%", "这次只模拟了题目指定的期限。"):
        assert expected in conclusion
    assert "p_good_job" not in conclusion and "report-appendix" not in conclusion


def test_report_answers_the_cost_question_without_substituting_a_leaderboard():
    from app.services.data_adapter import md_to_sections
    from app.services.personal import report_v2 as rv

    question = "两个方案6个月内各花多少钱？"
    scenario_question = "加四个月照护后总花费是多少？"
    quote = "如果额外请四个月照护"
    model = mba_model(variants=[], open_problem_items=[{
        "code": "cash_negative", "option": "o1", "typical_shortfall": -5795,
    }])
    model["dimensions"][0]["label"] = "6个月总花费"
    result = ge.run_model(model, sims=20, with_flips=False, variants=[])
    result["answers"] = [
        {"q": "哪个方案整体更好？", "how": "compare"},
        {"q": question, "how": "compare"},
        {"q": scenario_question, "how": "compare"},
        {"q": question.rstrip("？"), "how": "cannot", "request": "req1",
         "request_kind": "spending", "why": "本次没有算出两个方案的6个月支出。"},
        {"q": question, "how": "cannot", "request_kind": "spending"},
        {"q": quote, "how": "what_if", "request": "req2", "request_kind": "what_if",
         "best": "o2", "base_shares": {"o1": 0, "o2": 1}, "shares": {"o1": 0, "o2": 1},
         "base_medians": {"o1": {"money": -5723}}, "medians": {"o1": {"money": -6992}}},
        {"q": scenario_question, "how": "cannot", "request": "req3", "request_kind": "spending"},
    ]
    report = rv.build_generic_report(question + quote + scenario_question, _intake(), {},
                                     {"model": model}, None, result, use_llm=False)
    sections = md_to_sections(report["markdown"])
    conclusion = sections[0]["body"]
    assert conclusion.count(question.rstrip("？")) == conclusion.count(scenario_question) == 1
    assert "本次没有算出两个方案的6个月支出。" == report["summary"]
    assert "哪个方案整体更好" not in conclusion and "5,795" not in conclusion
    assert "6,992" not in conclusion and "没有按所问的指标给出结果" in conclusion
    assert sections[1]["title"] == "这次比较用了哪些条件"
    assert sections[-1]["title"] == "做决定前，先核实什么"
    assert "期末净资产" in sections[-1]["body"].split("<details")[1]
    assert "先补算缺失的结果" in sections[-1]["body"].split("<details")[0]


def test_report_flags_a_payment_scenario_that_reuses_the_baseline_amount():
    from app.services.personal import report_v2 as rv

    model = {"params": {"payment": {"value": 20000, "source_kind": "user"}}}
    result = {
        "variants": [{"key": "v1", "keys": ["early"], "change": {"payment": 20000}}],
        "answers": [{"q": "提前到账能否付完", "how": "cash", "request": "req1",
                     "request_kind": "cash_can_pay", "variant_key": "early",
                     "values": {"o1": {"probability": 0}}}],
    }
    answers = rv._reader_answers(result)
    report = rv._g_conclusion(result, model, rv.Fmt("zh"), answers=answers, headline="", focused=True)
    assert "试算沿用了原条件" in report and "无法按时付清" not in report


def test_story_turns_use_one_recorded_event_or_choice_per_storyline():
    from app.services.personal import report_v2 as rv

    storylines = [
        {"label": "故事线 A", "path": "开店", "log": [
            {"label": "开业", "facts": ["选择了「开店」", "租约签妥"]},
            {"label": "试营", "facts": ["第 4 个月：钱不够，转向「工作」"],
             "decision": {"choice_label": "去找工作"}},
        ]},
        {"label": "故事线 B", "log": [
            {"label": "试营", "facts": [], "decision": {"choice_label": "继续"}},
            {"label": "复盘", "facts": [], "decision": {"choice_label": "缩减开销"}},
        ]},
        {"label": "故事线 C", "log": [
            {"label": "开始", "facts": ["选择了「工作」"], "decision": {"choice_label": "先观望", "ok": False}},
        ]},
    ]
    text = rv._story_turns({"storylines": storylines}, mba_model(), rv.Fmt("zh"))
    assert text.count("\n- ") == 3
    assert "第 4 个月：钱不够，转向「工作」" in text and "去找工作" in text
    assert "复盘，当事人改为「缩减开销」" in text and "没有可摘出的事件或行动变化" in text
    assert "租约签妥" not in text and "先观望" not in text


def test_cash_gap_in_member_models_qualifies_the_headline_and_next_checks():
    from app.services import data_adapter
    from app.services.personal import report_v2 as rv

    m = mba_model(variants=[])
    m["members"] = [mba_model(open_problem_items=[{"code": "cash_negative", "option": "o1",
                                                   "typical_shortfall": -190_000}]),
                    mba_model(open_problem_items=[{"code": "cash_negative", "label": "MBA",
                                                   "typical_shortfall": -215_000}])]
    r = ge.run_model(m, sims=60, with_flips=False, variants=[])
    report = rv.build_generic_report(Q, _intake(), {}, {"model": m}, None, r, use_llm=False)
    sections = data_adapter.md_to_sections(report["markdown"])
    assert "暂定结果" in sections[0]["body"] and "合并了 3 个模型" in sections[0]["body"]
    assert "「MBA」有 2 个模型" in sections[0]["body"] and "期末净资产和综合比较" in sections[0]["body"]
    assert "典型缺口约 19 万元–21.5 万元" in sections[0]["body"]
    assert "资金见底后的安排" in sections[-1]["body"] and "核实哪笔开支可以停" in sections[-1]["body"]


def test_spending_request_binds_without_funding_when_no_money_ledger_or_with_duration():
    from app.services.personal import code_builder as cb

    intake = {
        "lang": "zh",
        "options": [{"id": "o1", "label": "现在领养狗"}, {"id": "o2", "label": "这6个月先不养狗"}],
        "dimensions": [{"id": "cost_6m", "label": "6个月总花费", "kind": "measure", "unit": "money",
                        "better": "lower", "fixed": True, "measure_kind": "spending"}],
        "inputs": [{"id": "months", "label": "观察期", "unit": "months", "value": 6, "stated": True}],
        "answer_requests": [
            {"id": "req1", "kind": "spending", "q": "两个方案6个月内各花多少钱？", "duration_input": "months"},
        ],
    }
    params = {"months": {"id": "months", "kind": "months", "used": True, "value": 6, "low": 6, "high": 6}}
    cleaned, errs = cb.clean_answers([
        {"request": "req1", "q": "两个方案6个月内各花多少钱？", "how": "metric",
         "metric": "cost_6m", "unit": "money", "funding": "spending"},
    ], params, set(), intake)
    assert not errs
    bound, issues = cb.bind_answer_requests(cleaned, params, intake)
    assert not issues
    req1 = next(a for a in bound if a.get("request") == "req1")
    assert req1["how"] == "metric" and req1["metric"] == "cost_6m"


def test_scoped_spending_deduplicates_redundant_what_if_request():
    question = "两个方案6个月内各花多少钱？如果方案A还需要请人照护4个月，每月另外450元，方案A在这个情景的6个月总花费是多少？"
    variants = [{"key": "care", "label": "方案A请人照护4个月", "q": "如果方案A还需要请人照护4个月，每月另外450元",
                 "change": {"care_months": 4}, "confirmed": True}]
    options = [{"id": "o1", "label": "方案A：现在领养狗"}, {"id": "o2", "label": "方案B：这6个月先不养狗"}]
    raw = [
        {"q": "两个方案6个月内各花多少钱", "kind": "spending"},
        {"q": "方案A在这个情景的6个月总花费是多少", "kind": "spending"},
    ]
    reqs = dm.answer_requests(question, raw=raw, variants=variants, options=options)
    kinds = [r["kind"] for r in reqs]
    assert "what_if" not in kinds
    assert kinds == ["spending", "spending"]
    assert reqs[1].get("variant_key") == "care"


def test_hybrid_decision_keeps_headline_outcomes_and_checks():
    from app.services.data_adapter import md_to_sections
    from app.services.personal import report_v2 as rv

    m = mba_model()
    r = ge.run_model(m, sims=60, with_flips=True)
    r["answers"] = [
        {"q": "该辞职读MBA还是继续工作？", "how": "compare"},
        {"q": "两年少拿多少工资？", "how": "metric", "request": "req1", "request_kind": "income_forgone",
         "label": "放弃的工资", "unit": "money", "values": {"o1": {"p10": 180000, "p50": 200000, "p90": 220000}}},
        {"q": "如果奖学金减免一半呢？", "how": "what_if", "request": "req2", "request_kind": "what_if",
         "best": "o1", "base_shares": {"o1": 0.45, "o2": 0.55}, "shares": {"o1": 0.65, "o2": 0.35}},
    ]
    report = rv.build_generic_report(Q, _intake(), {}, {"model": m}, None, r, use_llm=False)
    sections = md_to_sections(report["markdown"])
    assert sections[0]["title"] == "结论"
    assert "该辞职读MBA还是继续工作？" in sections[0]["body"]
    assert "20 万元" in sections[0]["body"]
    assert "改动后「MBA」" in sections[0]["body"]
    assert "没有按所问的指标给出结果" not in sections[0]["body"]
    assert sections[1]["title"] == "各方案差在哪"
    assert 'class="inline-exhibit"' in sections[1]["body"]
    assert sections[-1]["title"] == "做决定前，先核实什么"
    assert "先补算缺失的结果" not in sections[-1]["body"]


def test_pure_cost_report_with_measure_dimension_shows_comparison_chart_and_checks():
    from app.services.data_adapter import md_to_sections
    from app.services.personal import code_builder as cb
    from app.services.personal import report_v2 as rv

    question = "两个方案6个月内各花多少钱？"
    card = {
        "currency": "CNY",
        "options": [{"label": "现在领养狗"}, {"label": "这6个月先不养狗"}],
        "dimensions": [{"id": "cost_6m", "label": "6个月总花费", "kind": "measure", "unit": "money",
                        "better": "lower", "fixed": True, "measure_kind": "spending"}],
        "inputs": [
            {"id": "adopt_fee", "label": "领养一次性费用", "value": 1200, "unit": "money", "stated": True},
            {"id": "monthly_cost", "label": "每月固定养狗费用", "value": 600, "unit": "money_per_month", "stated": True},
        ],
        "answer_requests": [{"kind": "spending", "q": "两个方案6个月内各花多少钱"}],
    }
    intake = dm.normalize_card(card, question)
    obj = {
        "horizon_months": 6,
        "params": [
            {"id": "adopt_fee", "label": "领养一次性费用", "kind": "money", "role": "cost", "per": "once", "value": 1200, "low": 1200, "high": 1200},
            {"id": "monthly_cost", "label": "每月固定养狗费用", "kind": "money", "role": "cost", "per": "month", "value": 600, "low": 600, "high": 600},
        ],
        "answers": [
            {"request": "req1", "q": "两个方案6个月内各花多少钱", "how": "metric", "metric": "cost_6m", "unit": "money"},
        ],
    }
    code = """def path(life, option):
    if option == "o1":
        return {"cost_6m": life.p("adopt_fee") + life.p("monthly_cost") * 6}
    return {"cost_6m": 0}
"""
    model, errs = cb.assemble(obj, code, intake, [])
    assert not errs
    res = ge.run_model(model, sims=30, with_flips=False)
    report = rv.build_generic_report(question, intake, {}, {"model": model}, None, res, use_llm=False)
    sections = md_to_sections(report["markdown"])
    assert "4,800 元" in sections[0]["body"]
    assert sections[1]["title"] == "各方案差在哪"
    assert 'class="inline-exhibit"' in sections[1]["body"]
    assert "领养一次性费用" in sections[1]["body"]
    assert [s["title"] for s in sections] == ["结论", "各方案差在哪", "做决定前，先核实什么"]
    assert "题目指定的情景已在结论中逐项列出" not in report["markdown"]


def test_additive_what_if_input_defaults_to_zero_in_baseline():
    question = "方案A现在领养狗，一次性1200元，每月600元；方案B先不养。如果方案A还需要请人照护4个月，每月另外450元，总花费是多少？"
    card = {
        "kind": "decision", "currency": "CNY",
        "options": [{"label": "现在领养狗"}, {"label": "先不养狗"}],
        "dimensions": [{"id": "cost", "label": "6个月总花费", "kind": "measure", "unit": "money", "better": "lower"}],
        "inputs": [
            {"id": "adopt_fee", "label": "领养一次性费用", "value": 1200, "unit": "money", "stated": True},
            {"id": "care_months", "label": "请人照护月数", "value": 4, "unit": "months", "stated": True},
        ],
        "variants": [{"key": "v1", "label": "方案A增加4个月照护",
                      "q": "如果方案A还需要请人照护4个月，每月另外450元", "change": {"care_months": 4}}],
    }
    intake = dm.normalize_card(card, question)
    care = next(i for i in intake["inputs"] if i["id"] == "care_months")
    assert care["value"] == 0.0 and care["stated"] is True
