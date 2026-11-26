"""Use the personal decision entry points to verify original units and trade-offs."""

import json

import pytest

from test_personal_cash_questions import cb, dm, ge, p2, rv


def _run(question, card, code, *, drafts=None, variants=None, seed=67):
    card = dm.analyze(question, lambda *_: json.dumps(card))
    for v in card["variants"]:
        v["confirmed"] = True
    intake = p2.resolve_intake(question, card)
    draft = drafts or {}
    if not drafts:
        draft = {"answers": [
            {"how": "metric", "q": r["q"], "request": r["id"], "metric": intake["dimensions"][0]["id"]}
            if r["kind"] in ("metric", "spending") else
            {"how": "what_if", "q": r["q"], "request": r["id"], "label": r["variant_label"],
             "change": r["confirmed_change"]}
            for r in intake["answer_requests"]
        ]}
    model, errors = cb.assemble(draft, code, dm.monthly_intake(intake), [])
    assert not errors
    res = ge.run_model(model, sims=24, seed=seed, with_flips=False, variants=variants)
    return res, rv.build_any_report(
        question, intake, {}, {"model": model}, None, res, use_llm=False)["markdown"]


COMMUTE = (
    "方案A每周到岗3天，单程40分钟。方案B每周到岗4天，单程25分钟。"
    "方案C每周到岗2天，单程65分钟。"
)
MINUTES = {"id": "minutes", "kind": "measure", "unit": "分钟/周",
           "label": "每周通勤时间", "better": "lower", "fixed": True}
DAYS = {"id": "office_days", "kind": "measure", "unit": "天/周",
        "label": "每周到岗天数", "better": "lower", "fixed": True}
COMMUTE_CARD = {
    "options": [{"label": "A"}, {"label": "B"}, {"label": "C"}],
    "inputs": [{"id": "c_days", "label": "C每周到岗天数", "unit": "days", "value": 2,
                "stated": True, "q": "方案C每周到岗2天"}],
}
COMMUTE_CODE = """def path(life, option):
    days = 3 if option == "o1" else (4 if option == "o2" else life.p("c_days"))
    one_way = 40 if option == "o1" else (25 if option == "o2" else 65)
    return {"minutes": days * 2 * one_way, "office_days": days}
"""


def test_broad_commute_question_shows_time_and_office_days_as_tradeoffs():
    card = {**COMMUTE_CARD, "dimensions": [MINUTES, DAYS]}
    res, report = _run(COMMUTE + "我应该选哪种通勤方式？", card, COMMUTE_CODE)
    assert res["comparison"]["mode"] == "criteria"
    times, days = res["comparison"]["criteria"]
    assert times["values"] == {"o1": 240, "o2": 200, "o3": 260}
    assert times["leaders"] == ["o2"] and days["leaders"] == ["o3"]
    assert times["exact"] and days["exact"]
    assert "每周通勤时间方面，「B」领先" in report and "每周到岗天数方面，「C」领先" in report
    assert "综合最优的比例" not in report and "平均综合得分最高" not in report


def test_explicit_time_goal_and_scenario_use_the_same_original_number():
    question = COMMUTE + "只比较每周通勤时间。假如方案C每周只到岗1天，方案C的每周通勤时间是多少？"
    ask = "方案C的每周通勤时间是多少"
    card = {**COMMUTE_CARD, "dimensions": [{**MINUTES, "priority_q": "只比较每周通勤时间"}],
            "answer_requests": [{"q": ask, "kind": "metric"}],
            "variants": [{"key": "one_day", "label": "C到岗一天", "q": "假如方案C每周只到岗1天",
                          "change": {"c_days": 1}}]}
    res, report = _run(question, card, COMMUTE_CODE)
    assert res["best"] == "o2"
    assert res["variants"][0]["best"] == "o3"
    metric = next(a for a in res["answers"] if a["how"] == "metric")
    assert metric["variant_key"] == "one_day"
    assert {o: s["p50"] for o, s in metric["values"].items()} == {"o3": 130}
    assert "130 分钟/周" in report
    missing, _ = _run(question, card, COMMUTE_CODE, variants=[])
    assert not next(a for a in missing["answers"] if a["how"] == "metric").get("values")


@pytest.mark.parametrize(("question", "label", "direction", "code", "expected", "best"), [
    ("只比较24个月的实际支出。A先付18000元、每月100元，B每月900元。",
     "24个月总支出", "lower", "18000 + 100 * 24 if option == 'o1' else 900 * 24",
     {"o1": 20400, "o2": 21600}, "o1"),
    ("比较未来6个月。A前三个月月薪16000，后三个月月薪22000。B一直是月薪16000。怎么选？",
     "6个月工资总额", "higher", "16000 * 3 + 22000 * 3 if option == 'o1' else 16000 * 6",
     {"o1": 114000, "o2": 96000}, "o1"),
    ("养宠物有1200元的一次性支出，每月600元。另一方案还有4个月、每月450元的照护费。比较未来6个月。",
     "6个月养宠总支出", "lower", "1200 + 600 * 6 + (450 * 4 if option == 'o2' else 0)",
     {"o1": 4800, "o2": 6600}, "o1"),
])
def test_money_measures_keep_original_direction_and_include_scheduled_costs(question, label, direction, code, expected, best):
    card = {"currency": "CNY", "options": [{"label": "A"}, {"label": "B"}],
            "dimensions": [{"id": "amount", "label": label, "kind": "measure", "unit": "money",
                            "better": direction, "fixed": True}]}
    outcome, report = _run(question, card, f'def path(life, option):\n    return {{"amount": {code}}}')
    criterion = outcome["comparison"]["criteria"][0]
    assert criterion["values"] == expected and criterion["leaders"] == [best]
    assert criterion["exact"]
    assert label in report and "/10" not in rv._comparison_text(outcome["comparison"], outcome, rv.Fmt("zh", "CNY"))


def test_explicit_pet_spending_uses_the_same_cash_measure_as_the_comparison():
    ask = "方案B六个月总花费是多少"
    question = "养宠A一次性1200元，每月600元。方案B另有四个月每月450元照护费。" + ask + "？"
    card = {"currency": "CNY", "options": [{"label": "自行照护"}, {"label": "请人照护"}],
            "dimensions": [{"id": "amount", "label": "总花费", "kind": "measure", "unit": "money",
                            "better": "lower", "fixed": True, "measure_kind": "spending"}],
            "answer_requests": [{"kind": "spending", "q": ask}]}
    code = """def path(life, option):
    return {"amount": 1200 + 600 * 6 + (450 * 4 if option == "o2" else 0)}
"""
    res, report = _run(question, card, code)
    answer = next(a for a in res["answers"] if a["how"] == "metric")
    assert answer["values"]["o2"]["p50"] == res["comparison"]["criteria"][0]["values"]["o2"] == 6600
    assert set(answer["values"]) == {"o2"} and "6,600 元" in report


def test_fixed_measure_rejects_random_variation_inside_generated_code():
    intake = dm.normalize_card({**COMMUTE_CARD, "dimensions": [MINUTES]}, COMMUTE)
    code = COMMUTE_CODE.replace("days * 2 * one_way", 'days * 2 * one_way * life.uniform("traffic", 0.8, 1.2)')
    model, errors = cb.assemble({}, code, intake, [])
    assert model is None and "fixed measure 'minutes' varies across lives" in errors[0]


def test_disagreement_over_a_fixed_measure_does_not_turn_into_an_average():
    intake = dm.normalize_card({**COMMUTE_CARD, "dimensions": [MINUTES]}, COMMUTE)
    model, first = cb.assemble({}, COMMUTE_CODE, intake, [])
    member, second = cb.assemble({}, COMMUTE_CODE.replace("days * 2 * one_way", "days * one_way"), intake, [])
    assert not first and not second
    model["members"] = [member]
    res = ge.run_model(model, sims=20)
    assert res["comparison"]["criteria"] == [{"dimension": intake["dimensions"][0], "status": "inconsistent"}]
    assert "暂时无法比较" in rv.conclusion_generic(res, model, rv.Fmt("zh"))


def test_a_metric_can_be_computed_only_in_the_requested_scenario():
    condition = "如果方案B改为远程"
    ask = "方案B每月额外电费是多少"
    question = f"换办公室还是留在原处？{condition}，{ask}？"
    card = {
        "options": [{"label": "换办公室"}, {"label": "留下"}],
        "dimensions": [{"id": "comfort", "kind": "score", "label": "便利程度"}],
        "inputs": [{"id": "remote", "label": "远程模式", "unit": "count", "value": 0, "stated": True}],
        "answer_requests": [{"kind": "metric", "q": ask}],
        "variants": [{"key": "remote", "q": condition, "label": "远程模式", "change": {"remote": 1}}],
    }
    code = """def path(life, option):
    return {"comfort": 5, "power_cost": 120 if option == "o2" and life.p("remote") else None}
"""
    draft = {"answers": [{"q": ask, "how": "metric", "metric": "power_cost", "unit": "money", "label": "额外电费"}]}
    res, _ = _run(question, card, code, drafts=draft)
    answer = next(a for a in res["answers"] if a["how"] == "metric")
    assert answer["variant_key"] == "remote" and answer["values"]["o2"]["p50"] == 120
