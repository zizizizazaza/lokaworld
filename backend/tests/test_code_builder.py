"""The model as code: draft → run → fix → behaviour tests → review → fallback."""

import json
import sys
from copy import deepcopy
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND / "app" / "services" / "personal"))

import code_builder as cb  # noqa: E402
import decision_model as dm  # noqa: E402
import generic_engine as ge  # noqa: E402


def intake():
    return {"lang": "zh", "currency": "CNY", "summary": "买房还是租房", "horizon_years": 5,
            "options": [{"id": "o1", "label": "买房"}, {"id": "o2", "label": "租房"}],
            "dimensions": [{"id": "money", "label": "净资产", "kind": "money", "weight": 5, "better": "higher"},
                           {"id": "stress", "label": "压力", "kind": "score", "weight": 3, "better": "lower"}],
            "inputs": [{"id": "salary", "label": "月薪", "value": 25000, "unit": "money_per_month", "stated": True},
                       {"id": "rent", "label": "月租", "value": 5000, "unit": "money_per_month", "stated": True}],
            "variants": []}


PARAMS = [
    {"id": "savings", "label": "存款", "kind": "money", "role": "asset", "per": "once", "value": 1000000},
    {"id": "salary", "label": "月薪", "kind": "money", "role": "income", "per": "month", "value": 25000},
    {"id": "rent", "label": "月租", "kind": "money", "role": "cost", "per": "month", "value": 5000},
    {"id": "price", "label": "房价", "kind": "money", "role": "asset", "per": "once", "value": 3000000},
    {"id": "down", "label": "首付", "kind": "money", "role": "cost", "per": "once", "value": 900000},
    {"id": "pay", "label": "月供", "kind": "money", "role": "cost", "per": "month", "value": 12000},
    {"id": "rate", "label": "房贷利率", "kind": "ratio", "role": "rate", "value": 0.035, "low": 0.03, "high": 0.045},
    {"id": "growth", "label": "房价涨幅", "kind": "ratio", "role": "rate", "value": 0.02, "low": -0.03, "high": 0.05},
    {"id": "ret", "label": "理财收益", "kind": "ratio", "role": "rate", "value": 0.03, "low": 0.01, "high": 0.05},
    {"id": "p_loss", "label": "失业概率", "kind": "prob", "role": "probability", "value": 0.15, "low": 0.05, "high": 0.3},
    {"id": "out", "label": "失业月数", "kind": "months", "role": "time", "value": 6, "low": 3, "high": 12},
    {"id": "s_buy", "label": "买房压力", "kind": "score", "role": "score", "value": 7, "low": 5.5, "high": 8.5},
    {"id": "s_rent", "label": "租房压力", "kind": "score", "role": "score", "value": 3, "low": 1.5, "high": 4.5},
]

GOOD = '''
def path(life, option):
    led = life.ledger(cash_return=life.p("ret"))
    led.cash(life.p("savings"))
    led.monthly(life.p("salary"))
    t = life.event("job_loss", life.p("p_loss"), 1, 48)
    if t is not None:
        led.monthly(-life.p("salary"), t, t + life.p("out"))
    if option == "o1":
        led.buy("房子", life.p("price"), life.p("down"), life.p("rate"), payment=life.p("pay"), growth=life.p("growth"))
        s = life.p("s_buy")
    else:
        led.monthly(-life.p("rent"))
        s = life.p("s_rent")
    return {"money": led, "stress": s + (1.5 if t is not None else 0)}
'''


def reply(code=GOOD, params=PARAMS, events=None, pre=""):
    ev = events if events is not None else [{"id": "job_loss", "label": "失业"}]
    return (pre + "```json\n" + json.dumps({"horizon_months": 60, "params": params, "events": ev}, ensure_ascii=False)
            + "\n```\n```python\n" + code + "\n```")


def build(replies):
    calls = []

    def llm(s, u):
        calls.append(s)
        return replies[min(len(calls) - 1, len(replies) - 1)]
    return cb.build_code_model("买房还是租房", intake(), "", "", [], llm), calls


def codes(model):
    return {i["code"] for i in cb.check_items(model, intake())}


def test_parse_reply_reads_both_blocks_and_fix_lines():
    obj, code, changes = cb.parse_reply(reply(pre="- 加上了失业\n- 改了利率\n"))
    assert obj["horizon_months"] == 60 and code.startswith("def path") and changes == ["加上了失业", "改了利率"]


def test_a_good_model_passes_every_behaviour_test():
    m, errs = cb.assemble(*cb.parse_reply(reply())[:2], intake(), [])
    assert errs == [] and m["kind"] == "code"
    assert codes(m) == set()
    r = ge.run_model(m, sims=800, with_flips=False, variants=[])
    assert r["per_option"]["o1"]["money_parts"]["debts"] > 1_500_000


def test_cash_check_distinguishes_a_bridge_loan_from_a_purchase_loan():
    params = [{**p, "value": 800000} if p["id"] == "savings" else p for p in PARAMS]
    issues = cb.check_items(_model(GOOD, params=params), intake())
    shortfall, = [i for i in issues if i["code"] == "cash_negative"]
    assert shortfall["option"] == "o1" and shortfall["share"] >= 0.25
    assert shortfall["typical_shortfall"] < 0
    bridge = GOOD.replace('        s = life.p("s_buy")',
                          '        led.loan("过桥贷", 200000, 0.04, term=60, cash=True)\n'
                          '        s = life.p("s_buy")')
    assert "cash_negative" not in codes(_model(bridge, params=params))


def test_review_prefers_resolving_the_cash_shortfall_even_with_more_minor_findings(monkeypatch):
    unresolved = {"code": "cash_negative", "label": "买房", "option": "o1", "msg": "cash runs out"}
    minor = {"code": "money_fixed", "label": "买房", "msg": "less variation"}
    before, after = reply(), reply(GOOD + "\n# resolved cash shortfall")
    monkeypatch.setattr(cb, "check_items", lambda m, _: [minor, minor] if "# resolved" in m["code"] else [unresolved])
    model, calls = build([before, after])
    assert "# resolved" in model["code"] and len(calls) <= 3
    assert all(i["code"] != "cash_negative" for i in model["open_problem_items"])


def test_report_answers_preserve_a_question_whose_what_if_has_no_effect():
    obj, code, _ = cb.parse_reply(reply())
    obj["answers"] = [{"q": "改了存款又怎样？", "how": "what_if", "label": "更多存款",
                       "change": {"savings": 1100000}}]
    code = code.replace('led.cash(life.p("savings"))', 'unused_savings = life.p("savings")')
    m, errs = cb.assemble(obj, code, intake(), [])
    assert not errs
    items = cb.check_items(m, intake())
    cb.tidy(m, items)
    res = ge.run_model(m, sims=300, with_flips=False)
    assert res["answers"][1]["how"] == "cannot"
    assert res["answers"][1]["q"] == "改了存款又怎样？"
    assert res["variants"] == []


def test_event_answer_requires_a_specific_pick_outcome():
    obj, code, _ = cb.parse_reply(reply())
    code = code.replace('    return {"money": led',
                        '    outcome = life.pick("job", {"found": 0.2, "missing": 0.8})\n'
                        '    return {"money": led')
    obj["answers"] = [{"q": "找到工作的概率？", "how": "event", "event": "job"}]
    model, errors = cb.assemble(obj, code, intake(), [])
    assert model is None and "job:found" in errors[0]
    obj["answers"][0]["event"] = "job:found"
    model, errors = cb.assemble(obj, code, intake(), [])
    assert not errors
    results = ge.run_model(model, sims=300, with_flips=False)
    assert 0.1 < results["answers"][1]["rate"]["o1"] < 0.3


def test_runtime_pick_outcomes_without_labels_are_sent_to_review():
    from report_v2 import Fmt, _g_costs

    code = GOOD.replace('    return {"money": led',
                        '    choices = {"mentor": 0.4, "solo": 0.6}\n'
                        '    life.pick("portfolio_route", choices)\n'
                        '    return {"money": led')
    events = [{"id": "job_loss", "label": "失业"},
              {"id": "portfolio_route", "label": "作品集进展"},
              {"id": "portfolio_route:mentor", "label": "作品集获得导师反馈"}]
    draft = reply(code=code, events=events)
    model, errors = cb.assemble(*cb.parse_reply(draft)[:2], intake(), [])
    assert not errors
    missing = {i["label"] for i in cb.check_items(model, intake()) if i["code"] == "event_undeclared"}
    assert missing == {"portfolio_route:solo"}
    result = ge.run_model(model, sims=60, with_flips=False, variants=[])
    report = _g_costs(result, model, Fmt("zh"))
    assert "作品集获得导师反馈" in report
    assert "portfolio_route" not in report and "未命名的模拟事件" not in report
    prompts = []
    fixed = reply(code=code, events=events + [{"id": "portfolio_route:solo", "label": "独立完成作品集"}])

    def llm(system, user):
        prompts.append(user)
        return draft if len(prompts) == 1 else fixed

    model = cb.build_code_model("买房还是租房", intake(), "", "", [], llm)
    assert "portfolio_route:solo" in prompts[1] and "reader-facing label" in prompts[1]
    labels = {e["id"]: e["label"] for e in model["events"]}
    assert labels["portfolio_route:solo"] == "独立完成作品集"
    assert "portfolio_route" not in labels


def test_risk_answers_include_readable_events_and_use_the_report_table_rates():
    from report_v2 import Fmt, _answer_text, _g_costs

    question = "现在养狗还是先不养？主要会遇到哪些风险？"
    requests = dm.answer_requests(question, [{"q": "主要会遇到哪些风险", "kind": "event"}])
    assert [r["kind"] for r in requests] == ["risks"]
    obj = {
        "events": [{"id": "job_loss", "label": "失业"},
                   {"id": "unexpected_expense", "label": "遇到大额医疗支出"}],
        "params": PARAMS,
        "answers": [{"request": "req1", "q": requests[0]["q"], "how": "risks",
                     "events": ["job_loss", "unexpected_expense"]}],
    }
    code = GOOD.replace('    return {"money": led', '    life.event("unexpected_expense", 0.3, 10, 50)\n'
                                                    '    return {"money": led')
    model, errors = cb.assemble(obj, code, {**intake(), "answer_requests": requests}, [])
    assert not errors
    result = ge.run_model(model, sims=100, with_flips=False, variants=[])
    risk = next(a for a in result["answers"] if a["how"] == "risks")
    assert risk["risks"][0]["rate"]["o1"] == result["per_option"]["o1"]["event_rates"]["job_loss"]
    f = Fmt("zh", "CNY")
    chapter_one = _answer_text(risk, result, model, f)
    chapter_two = _g_costs(result, model, f)
    assert all(name in chapter_one and name in chapter_two for name in ("失业", "遇到大额医疗支出"))
    assert "unexpected_expense" not in chapter_one
    specific = _answer_text({"how": "event", "event": "job_loss", "rate": {"o1": 0.3}}, result, model, f)
    assert "失业" in specific and "30" in specific


def test_extra_savings_uses_paired_simulation_results_in_both_chapters():
    from report_v2 import Fmt, _answer_text, _g_costs

    card = {**intake(), "dimensions": intake()["dimensions"][:1]}
    card["options"] = [{"id": "o1", "label": "搬回家"}, {"id": "o2", "label": "继续租房"}]
    card["answer_requests"] = dm.answer_requests("未来5年该租房还是搬回家？搬回家能多存多少钱？")
    req, = card["answer_requests"]
    assert req["kind"] == "money_difference"
    obj = {"events": [{"id": f"job:{k}", "label": label} for k, label in
                      (("strong", "收入大幅增加"), ("weak", "收入小幅增加"), ("flat", "收入持平"))],
           "answers": [{"q": req["q"], "request": req["id"], "how": "money_difference", "option": "o1"}]}
    code = '''
def path(life, option):
    led = life.ledger()
    outcome = life.pick("job", {"strong": 0.34, "weak": 0.33, "flat": 0.33})
    if outcome == "strong":
        led.cash(1000 if option == "o1" else 50)
    elif outcome == "weak":
        led.cash(100 if option == "o1" else 0)
    else:
        led.cash(10 if option == "o1" else 15)
    return {"money": led}
'''
    model, errors = cb.assemble(obj, code, card, [])
    assert not errors
    result = ge.run_model(model, sims=300, with_flips=False, variants=[])
    answer = next(a for a in result["answers"] if a["how"] == "money_difference")
    assert answer["values"] == {"p10": -5, "p50": 100, "p90": 950}
    marginal = result["per_option"]
    assert marginal["o1"]["dims"]["money"]["p50"] - marginal["o2"]["dims"]["money"]["p50"] == 85
    f = Fmt("zh", "CNY")
    sentence = _answer_text(answer, result, model, f)
    assert "中位数为 100" in sentence and sentence in _g_costs(result, model, f)


def test_confirmed_coverage_fraction_cannot_be_replaced_with_fewer_days():
    question = "要不要养狗？每个月出差8天。如果有朋友能替我照顾一半出差日，结论会变吗？"
    condition = "有朋友能替我照顾一半出差日"
    raw = {**intake(), "inputs": [
        {"id": "travel_days", "label": "每月出差天数", "unit": "count", "value": 8, "stated": True},
        {"id": "care_share", "label": "朋友分担照护比例", "unit": "ratio", "value": None},
    ], "variants": [{"key": "v1", "label": "朋友分担照护", "q": condition, "change": {"travel_days": 4},
                      "confirmed": True}]}
    unresolved = dm.normalize_card(raw, question)
    assert unresolved["variants"][0]["change"] == {}
    assert unresolved["answer_requests"][0]["pending_share"] == 0.5
    raw["variants"][0]["change"] = {"care_share": 0.5}
    card = dm.normalize_card(raw, question)
    assert card["inputs"][0]["value"] == 8
    req, = card["answer_requests"]
    assert req["confirmed_change"] == {"care_share": 0.5}
    obj = {"params": [{"id": "care_share", "kind": "ratio", "value": 0}],
           "answers": [{"request": req["id"], "q": req["q"], "how": "what_if", "change": {"travel_days": 4}}]}
    code = '''
def path(life, option):
    led = life.ledger()
    if option == "o1":
        led.monthly(-life.p("travel_days") * (1 - life.p("care_share")) * 50)
    return {"money": led, "stress": 3}
'''
    for intake_card in (unresolved, card):
        model, errors = cb.assemble(obj, code, intake_card, [])
        assert not errors and model["answers"][-1]["how"] == "cannot"
    obj["answers"][0]["change"] = {"care_share": 0.5}
    model, errors = cb.assemble(obj, code, card, [])
    assert not errors and model["answers"][-1]["how"] == "what_if"
    result = ge.run_model(model, sims=40, with_flips=False)
    scenario, = result["variants"]
    assert scenario["change"] == {"care_share": 0.5} and scenario["label"] == "朋友分担照护"


def test_confirmed_duration_retains_days_and_rejects_using_them_as_months():
    question = "要不要签长约？可提前30天通知终止。如果提前通知期改成90天，结论会变吗？"
    condition = "提前通知期改成90天"
    raw = {**intake(), "horizon_years": 1,
           "inputs": [{"id": "notice", "label": "提前通知期", "value": 30, "unit": "months", "stated": True}],
           "variants": [{"key": "v1", "q": condition, "label": "通知期改为90天", "change": {"notice": 3}}]}
    card = dm.normalize_card(raw, question)
    assert card["inputs"][0]["unit"] == "days"
    assert card["inputs"][0]["value"] == 30
    assert card["variants"][0]["change"] == {"notice": 90}
    card["variants"][0]["confirmed"] = True
    card = dm.normalize_card(card, question)
    req, = card["answer_requests"]
    assert req["confirmed_change"] == {"notice": 90}
    obj = {"answers": [{"q": req["q"], "request": req["id"], "how": "what_if", "change": {"notice": 90}}]}
    code = '''
def path(life, option):
    led = life.ledger()
    duration = life.p("notice")
    if option == "o1":
        led.monthly(1000, end=duration)
    return {"money": led, "stress": 4}
'''
    model, errors = cb.assemble(obj, code, card, [])
    assert not errors
    assert "confirmed_condition" in {i["code"] for i in cb.check_items(model, card)}
    model, errors = cb.assemble(obj, code.replace("end=duration", "end=duration / 30"), card, [])
    assert not errors
    assert "confirmed_condition" not in {i["code"] for i in cb.check_items(model, card)}
    result = ge.run_model(model, sims=20, with_flips=False)
    assert result["variants"][0]["change_params"]["notice"]["kind"] == "days"
    assert result["variants"][0]["per_option"]["o1"]["dims"]["money"]["p50"] == 3000


def test_shared_cost_condition_catches_option_specific_charge():
    question = "继续开旧车还是换车？两辆车的停车和保险先按一样。"
    card = dm.normalize_card(intake(), question)
    assert [item["subject"] for item in card["shared_conditions"]] == ["停车", "保险"]
    obj = {"params": [{"id": "insurance_fee", "label": "保险费", "kind": "money", "value": 200}]}
    code = '''
def path(life, option):
    led = life.ledger()
    if option == "o1":
        led.monthly(-life.p("insurance_fee"))
    return {"money": led, "stress": 4}
'''
    mismatch, errors = cb.assemble(obj, code, card, [])
    assert not errors
    assert any(i["code"] == "confirmed_condition" and i["label"] == "两辆车的停车和保险先按一样"
               for i in cb.check_items(mismatch, card))
    fixed = code.replace('    if option == "o1":\n        ', '    ')
    aligned, errors = cb.assemble(obj, fixed, card, [])
    assert not errors
    assert "confirmed_condition" not in {i["code"] for i in cb.check_items(aligned, card)}


def test_one_off_amount_preserves_frequency_from_the_question():
    question = "要不要换岗位？新岗位入职奖金一次性发20000元。"
    raw = {**intake(), "inputs": [{"id": "bonus", "label": "入职奖金", "value": 20000,
                                  "unit": "money_per_month", "stated": True, "q": "入职奖金一次性发20000元"}]}
    card = dm.normalize_card(raw, question)
    assert card["inputs"][0]["unit"] == "money" and card["inputs"][0]["frequency"] == "once"
    code = '''
def path(life, option):
    led = life.ledger()
    if option == "o1":
        led.monthly(life.p("bonus"))
    return {"money": led, "stress": 4}
'''
    model, errors = cb.assemble({}, code, card, [])
    assert not errors
    assert any(i["code"] == "confirmed_condition" and i["label"] == "入职奖金"
               for i in cb.check_items(model, card))


def test_typed_requests_cannot_be_replaced_by_probability_and_raw_spending():
    question = "下一次继续做还是停下？存款烧掉多少？试到第几次以后应该停？"
    card = {**intake(), "answer_requests": dm.answer_requests(question)}
    assert [r["kind"] for r in card["answer_requests"]] == ["savings_used", "ordinal_threshold"]
    obj, code, _ = cb.parse_reply(reply())
    obj["answers"] = [
        {"request": "req1", "q": "存款烧掉多少？", "how": "metric",
         "metric": "costs", "label": "总支出", "unit": "money"},
        {"request": "req2", "q": "试到第几次以后应该停？", "how": "threshold",
         "param": "p_loss", "low": 0.05, "high": 0.3},
    ]
    model, errs = cb.assemble(obj, code, card, [])
    assert not errs
    checked = [i for i in cb.check_items(model, card) if i["code"] == "answer_binding"]
    assert len(checked) == 2
    result = ge.run_model(model, sims=100, with_flips=False, variants=[])
    assert [a["how"] for a in result["answers"] if a.get("request")] == ["cannot", "cannot"]


def test_card_keeps_facts_and_user_edits_out_of_the_what_if():
    question = "要不要去香港读书？如果留港月薪只有 2 万港币，结果会怎样？"
    obj = {**intake(), "inputs": [
        {"id": "salary", "label": "留港月薪", "unit": "money_per_month", "value": 20000, "stated": True},
        {"id": "flip", "label": "月租涨到多少更合适", "unit": "money", "value": 7000},
    ], "variants": [{"label": "低薪", "change": {"salary": 20000}}]}
    card = dm.analyze(question, lambda *_: json.dumps(obj))
    salary, = card["inputs"]
    assert salary["id"] == "salary" and salary["value"] is None and not salary["stated"]
    assert card["variants"][0]["change"] == {"salary": 20000}
    fact = dm.normalize_card(obj, "现在留港月薪就是 20,000 港币。" + question)
    assert fact["inputs"][0]["value"] == 20000 and fact["inputs"][0]["stated"]
    obj["inputs"][0]["confirmed"] = True
    edited = dm.normalize_card(obj, question)
    assert edited["inputs"][0]["value"] == 20000 and edited["inputs"][0]["confirmed"]


def test_income_and_extra_savings_keep_their_metric_and_funding_requires_a_request():
    question = "我的每月总支出是 15000 元。继续试还是接工作？少拿多少工资？每年能多攒多少？"
    requests = dm.answer_requests(question, [
        {"q": "我的每月总支出是 15000 元", "kind": "spending"},
        {"q": "少拿多少工资", "kind": "spending"},
        {"q": "每年能多攒多少", "kind": "savings_used"},
    ])
    assert [r["kind"] for r in requests] == ["income_forgone", "metric"]
    proposed = [
        {"q": requests[0]["q"], "request": "req1", "how": "metric", "unit": "money", "funding": "spending"},
        {"q": requests[1]["q"], "request": "req2", "how": "metric", "unit": "money"},
        {"q": "五年总支出是多少", "how": "metric", "funding": "spending"},
        {"q": "用了多少存款", "how": "metric", "funding": "savings_used"},
    ]
    answers, issues = cb.bind_answer_requests(proposed, {}, {"answer_requests": requests})
    assert [a["how"] for a in answers] == ["cannot", "metric"]
    assert [i["label"] for i in issues] == [requests[0]["q"]]


def test_rent_threshold_accepts_a_price_range_and_rejects_a_probability():
    question = "在北京租房还是搬回家？月租涨到多少时搬回家更合适？"
    requests = dm.answer_requests(question)
    assert requests[0]["kind"] == "threshold"
    metric_question = question + "如果搬回家，一年大约能多存多少钱？"
    extra = dm.answer_requests(metric_question, variants=[{"label": "如果搬回家", "change": {"rent": 0}}])
    assert [r["kind"] for r in extra] == ["threshold", "metric"]
    obj, code, _ = cb.parse_reply(reply())
    card = {**intake(), "answer_requests": requests}
    obj["answers"] = [{"q": requests[0]["q"], "request": "req1", "how": "threshold",
                       "param": "rent", "low": 3000, "high": 10000}]
    model, errors = cb.assemble(obj, code, card, [])
    assert not errors and model["answers"][-1]["how"] == "threshold"
    obj["answers"][0].update(param="p_loss", low=0.05, high=0.3)
    model, errors = cb.assemble(obj, code, card, [])
    assert not errors and model["answers"][-1]["how"] == "cannot"


def test_midpoint_probe_keeps_a_fixed_business_trip_days_input_in_the_sweep():
    question = "养狗还是不养？出差多少天以后不适合养狗？"
    requests = dm.answer_requests(question)
    card = {**intake(), "answer_requests": requests,
            "inputs": [{"id": "trip_days", "label": "出差天数", "value": 8, "unit": "number", "stated": True}]}
    obj = {"params": [{"id": "trip_days", "label": "出差天数", "kind": "count", "value": 8}],
           "answers": [{"q": requests[0]["q"], "request": "req1", "how": "threshold",
                        "param": "trip_days", "low": 0, "high": 60}]}
    code = """
def path(life, option):
    led = life.ledger()
    days = life.p("trip_days")
    led.cash(1000 if option == "o1" else 500)
    return {"money": led, "stress": 8 if option == "o1" and days == 30 else 4}
"""
    model, errors = cb.assemble(obj, code, card, [])
    assert not errors and model["params"]["trip_days"]["kind"] == "count"
    assert model["answers"][-1]["axis_unit"] == "days"
    items = cb.check_items(model, card)
    assert not {"no_effect", "threshold_no_effect"} & {i["code"] for i in items}
    cb.tidy(model, items)
    result = ge.run_model(model, sims=40, with_flips=False)
    assert [p["x"] for p in result["answers"][-1]["points"]] == list(range(0, 61, 10))


def test_member_answers_align_by_request_and_use_the_same_what_if_cohort():
    card = {**intake(), "inputs": [], "dimensions": intake()["dimensions"][:1],
            "variants": [{"key": "intake_guess", "label": "朋友帮忙", "change": {"cost_help": 500}}],
            "answer_requests": [{"id": "req1", "q": "如果朋友能帮忙会怎样？", "kind": "what_if"},
                                {"id": "req2", "q": "一年能多攒多少？", "kind": "metric"}]}
    scenario, savings = card["answer_requests"]

    def make_model(pid, mid, advantage, metric_option, answer):
        obj = {"params": [{"id": pid, "label": "朋友帮忙节省的开销", "kind": "money", "value": 0}],
               "answers": [
                   {"q": scenario["q"], "request": "req1", "how": "what_if", "label": "朋友帮忙",
                    "change": {pid: 500}},
                   {"q": savings["q"], "request": "req2", "how": "metric", "unit": "money",
                    "label": "一年多攒的钱", "metric": mid},
               ] if answer else []}
        code = f"""
def path(life, option):
    led = life.ledger()
    led.cash({advantage} + life.p("{pid}") if option == "o1" else 200)
    if option == "{metric_option}":
        return {{"money": led, "{mid}": {advantage}}}
    return {{"money": led}}
"""
        model, errors = cb.assemble(obj, code, card, [])
        assert not errors
        return model

    primary = make_model("cost_help", "saved", 700, "o1", False)
    primary["members"] = [
        make_model("friend_care", "extra_cash", 0, "o2", True),
        make_model("boarding_rate", "more_saved", 100, "o1", True),
    ]
    result = ge.run_model(primary, sims=40, with_flips=False)
    answers = {a["request"]: a for a in result["answers"] if "request" in a}
    assert [v["key"] for v in result["variants"]] == ["req1"]
    assert result["per_option"]["o1"]["p_best"] == 1 / 3
    assert answers["req1"]["base_shares"] == {"o1": 0.0, "o2": 1.0}
    assert answers["req1"]["shares"] == {"o1": 1.0, "o2": 0.0}
    assert answers["req1"]["models_changed"] == 2 and answers["req1"]["matched_baseline"]
    values = answers["req2"]["values"]
    assert answers["req2"]["models"] == 2
    assert {o: (v["p50"], v["share"], v["models"]) for o, v in values.items()} == {
        "o1": (100, 1.0, 1), "o2": (0, 1.0, 1),
    }


def test_both_startup_what_ifs_keep_ids_and_use_each_members_parameters():
    question = ("主角：38 岁，做过 4 个产品都没做起来，存款还剩 4 万美元，手上有一份年薪 15 万的录用通知。人是虚构的。"
                "岔路：再花 18 个月做第 5 个，还是接下这份工作。模拟算两样东西：前 4 次都没成的人，第 5 次做成的那几遍占多少；"
                "每多试一次要付出什么：存款烧掉多少，少拿多少工资。结论写成条件：在这些假设下，试到第几次以后，继续的收益低于接工作。"
                "片尾改一个输入：同一个人，前面有过一次小成功，或者存款多一倍，结果怎么变。")
    card = {**intake(), "dimensions": intake()["dimensions"][:1],
            "inputs": [
                {"id": "prior_attempts", "label": "已尝试次数", "unit": "count", "value": 4, "stated": True},
                {"id": "savings", "label": "存款", "unit": "money", "value": 40000, "stated": True},
            ],
            "variants": [{"label": "前面有过一次小成功", "change": {"prior_attempts": 3}},
                         {"label": "存款多一倍", "change": {"savings": 80000}}]}
    card = dm.normalize_card(card, question)
    requests = [a for a in card["answer_requests"] if a["kind"] == "what_if"]
    assert [a["q"] for a in requests] == ["前面有过一次小成功", "存款多一倍"]
    assert requests == [a for a in dm.answer_requests(question) if a["kind"] == "what_if"]
    merged = [{"q": "前面有过一次小成功，或者存款多一倍，结果怎么变", "kind": "what_if"}]
    assert requests == [a for a in dm.answer_requests(question, merged, card["inputs"], card["variants"])
                        if a["kind"] == "what_if"]

    models = []
    for i in range(3):
        success, savings = f"success_{i}", f"cash_{i}"
        obj = {"params": [{"id": pid, "kind": "number", "value": 0} for pid in (success, savings)],
               "answers": [{"q": f"如果{req['q']}，结果怎么变", "how": "what_if", "change": {pid: 1}}
                           for req, pid in zip(requests, (success, savings))]}
        code = f'''
def path(life, option):
    led = life.ledger()
    led.cash(1000 + 900 * life.p("{success}") + 750 * life.p("{savings}") if option == "o1" else 1500)
    return {{"money": led}}
'''
        model, errors = cb.assemble(obj, code, card, [])
        assert not errors
        models.append(model)
    models[0]["members"] = models[1:]
    result = ge.run_model(models[0], sims=30, with_flips=False)
    variants = [a for a in result["answers"] if a["how"] == "what_if"]
    assert [a["request"] for a in variants] == [a["id"] for a in requests]
    assert all(a["models_changed"] == 3 and a["base_shares"]["o1"] == 0 and a["shares"]["o1"] == 1
               for a in variants)


def test_cost_check_accepts_earlier_paid_work_and_keeps_flagging_positive_costs():
    card = {**intake(), "inputs": []}
    obj = {"params": [{"id": "burn", "label": "月支出", "kind": "money", "role": "cost",
                       "per": "month", "value": 1600, "low": 800, "high": 2400}]}
    code = """
def path(life, option):
    led = life.ledger()
    led.savings(12000)
    if option == "o1":
        burn = life.p("burn")
        shortfall = led.runway(burn, 0, 30)
        stop = 30 if shortfall is None else max(0, shortfall - 1)
        led.monthly(-burn, 0, stop)
        led.monthly(20000, stop)
    else:
        led.monthly(20000)
    return {"money": led, "stress": 4}
"""
    model, errors = cb.assemble(obj, code, card, [])
    assert not errors
    assert cb._earlier_income_explains_gain(model, "money", "o1", "burn", 800, 2400)
    assert "cost_raises_money" not in {i["code"] for i in cb.check_items(model, card)}
    bad_code = code.replace("led.monthly(-burn, 0, stop)", "led.monthly(amount=burn)")
    bad_model, errors = cb.assemble(obj, bad_code, card, [])
    assert not errors
    assert "cost_raises_money" in {i["code"] for i in cb.check_items(bad_model, card)}


def test_partial_ensemble_records_failed_builds(monkeypatch, caplog):
    model, errors = cb.assemble(*cb.parse_reply(reply())[:2], intake(), [])
    assert not errors
    outcomes = iter([model, None, None])

    def build_member(*_):
        member = next(outcomes)
        if member is None:
            raise cb.CodeBuildError("invalid generated parameter")
        return member

    monkeypatch.setattr(dm, "use_code_model", lambda: True)
    monkeypatch.setattr(dm, "ensemble_size", lambda: 3)
    monkeypatch.setattr(cb, "build_code_model", build_member)
    built = dm.build_model("买房还是租房", intake(), complete_fn=lambda *_: "")
    assert built["ensemble_errors"] == ["invalid generated parameter"] * 2
    assert "built 1/3 code models" in caplog.text


def test_ordinal_threshold_and_funding_are_computed_for_the_requested_period():
    from report_v2 import Fmt, _answer_text

    question = "要不要继续做？每多试一次动用多少存款？试到第几次以后应该停？"
    inputs = [{"id": "activity_months", "label": "活动时长", "value": 8, "unit": "months", "stated": True}]
    card = {**intake(), "inputs": inputs, "answer_requests": dm.answer_requests(question, inputs=inputs)}
    assert card["answer_requests"][0]["duration_input"] == "activity_months"
    obj = {
        "horizon_months": 24,
        "params": [{"id": "attempts", "label": "此前次数", "kind": "count", "value": 4, "low": 0, "high": 14}],
        "answers": [
            {"q": "动用多少存款", "request": "req1", "how": "metric", "metric": "used", "funding": "savings_used"},
            {"q": "试到第几次以后应该停", "request": "req2", "how": "threshold",
             "param": "attempts", "low": 0, "high": 14, "count_basis": "ordinal"},
        ],
    }
    code = """
def path(life, option):
    led = life.ledger()
    led.savings(40000)
    if option == "o1":
        stop = 8
        led.monthly(-5500, 0, stop)
        led.loan("bridge", 4000, 0, term=20, at=stop, cash=True)
        led.monthly(8000, stop, 60)
        return {"money": led, "stress": 4 + 0.1 * life.p("attempts"),
                "used": led.funding("savings_used", 0, stop)}
    led.monthly(14000)
    return {"money": led, "stress": 1}
"""
    model, errors = cb.assemble(obj, code, card, [])
    assert not errors
    member_decl = deepcopy(obj)
    member_decl["params"][0].update(id="attempt_number", label="本次序号", value=5, low=1, high=15)
    member_decl["answers"][1].update(param="attempt_number", low=1, high=15)
    member, errors = cb.assemble(member_decl, code.replace('life.p("attempts")', '(life.p("attempt_number") - 1)'), card, [])
    assert not errors
    model["members"] = [member]
    result = ge.run_model(model, sims=100, with_flips=False, variants=[])
    _, metric, threshold = result["answers"]
    assert metric["values"]["o1"]["p50"] == 40000 and "o2" not in metric["values"]
    assert metric["funding_breakdown"]["o1"] == {"spending": 44000, "new_borrowing": 4000}
    assert [pt["x"] for pt in threshold["points"]] == list(range(15))
    assert threshold["models"] == 2
    report = _answer_text(threshold, result, model, Fmt("zh"))
    assert "第 1 次" in report and "第 15 次" in report
    wrong_code = code.replace('led.funding("savings_used", 0, stop)', "44000")
    model, errors = cb.assemble(obj, wrong_code, card, [])
    assert model is None and "must be led.funding('savings_used'" in errors[0]
    wrong_window = code.replace('led.funding("savings_used", 0, stop)', 'led.funding("savings_used", 0, life.months)')
    model, errors = cb.assemble(obj, wrong_window, card, [])
    assert model is None and "extends past the stated duration" in errors[0]


def test_funding_tracks_original_principal_separately_from_income_and_transfers():
    led = cb.mc.Ledger(12)
    led.savings(10000)
    led.invest("fund", 3000)
    led.monthly(-2000, 0, 6)
    led.monthly(1000, 0, 3)
    led.loan("existing debt", 12000, 0, term=120)
    assert led.funding_totals(0, 6) == {"spending": 12600, "savings_used": 7000, "new_borrowing": 0}
    assert led.funding_totals(3, 6) == {"spending": 6300, "savings_used": 3700, "new_borrowing": 0}


def test_code_that_fails_is_sent_back_with_the_error_and_fixed():
    broken = GOOD.replace('life.p("out")', 'life.p("months_out")')          # undeclared param
    crash = GOOD.replace('s = life.p("s_rent")', 's = life.p("s_rent") / 0')   # fails at run time
    m, calls = build([reply(code="def path(life, option):\n    return {", params=PARAMS),
                      reply(code=broken), reply(code=crash), reply()])
    assert m["code"].strip() == GOOD.strip()
    stages = [t for t in m["build_trace"] if "errors" in t]
    assert "syntax error" in stages[0]["errors"][0]
    assert "not declared" in stages[1]["errors"][0] and "months_out" in stages[1]["errors"][0]
    assert "ZeroDivisionError" in stages[2]["errors"][0]


def _model(code, params=PARAMS, events=None):
    m, errs = cb.assemble(*cb.parse_reply(reply(code=code, params=params, events=events))[:2], intake(), [])
    assert errs == [], errs
    return m


def test_behaviour_tests_catch_the_mistakes_we_kept_patching():
    # rent ADDED instead of subtracted
    assert "cost_raises_money" in codes(_model(GOOD.replace('led.monthly(-life.p("rent"))', 'led.monthly(life.p("rent"))')))
    # salary counted twice
    assert "counted_twice" in codes(_model(GOOD.replace('    led.monthly(life.p("salary"))\n',
                                                        '    led.monthly(life.p("salary"))\n    led.monthly(life.p("salary"))\n')))
    # an income that is subtracted
    assert "income_lowers_money" in codes(_model(GOOD.replace('    led.monthly(life.p("salary"))\n',
                                                              '    led.monthly(-life.p("salary"))\n')))
    # a param read but never used
    m = _model(GOOD.replace('    led.cash(life.p("savings"))\n', '    x = life.p("savings")\n'))
    assert "no_effect" in codes(m)
    # the person's rent never used
    m = _model(GOOD.replace('        led.monthly(-life.p("rent"))\n', '        pass\n'),
               params=[p for p in PARAMS if p["id"] != "rent"])
    assert "unused_input" in codes(m)
    # options never distinguished
    same = '''
def path(life, option):
    led = life.ledger()
    led.monthly(life.p("salary") - life.p("rent"))
    return {"money": led, "stress": life.p("s_rent")}
'''
    assert "options_identical" in codes(_model(same, params=[p for p in PARAMS if p["id"] in ("salary", "rent", "s_rent")],
                                               events=[]))
    # a key used in the code without a declared label
    assert "event_undeclared" in codes(_model(GOOD, events=[]))


def test_review_round_gets_the_findings_and_the_better_version_wins():
    bad = GOOD.replace('led.monthly(-life.p("rent"))', 'led.monthly(life.p("rent"))')
    m, calls = build([reply(code=bad), reply(code=bad), reply(pre="- 房租改成支出\n")])
    assert codes(m) == set() and m["review_changes"] == ["房租改成支出"]
    assert any("REVIEW" in s for s in calls)
    assert [t["problems"] for t in m["build_trace"] if "problems" in t][-1] == 0


def test_no_runnable_code_falls_back_to_the_json_builder():
    sys.path.insert(0, str(Path(__file__).parent))
    raw = {"horizon_months": 60,
           "params": [{"id": "salary", "label": "月薪", "kind": "money", "value": 25000},
                      {"id": "rent", "label": "月租", "kind": "money", "value": 5000},
                      {"id": "p", "label": "p", "kind": "prob", "value": 0.2, "low": 0.1, "high": 0.3},
                      {"id": "loss", "label": "损失", "kind": "money", "value": 1000, "low": 500, "high": 2000},
                      {"id": "s1", "label": "s1", "kind": "score", "value": 6, "low": 5, "high": 7},
                      {"id": "s2", "label": "s2", "kind": "score", "value": 4, "low": 3, "high": 5}],
           "shared": {"monthly": "salary"},
           "baseline": [{"option": "o1", "dimension": "money", "monthly": -12000},
                        {"option": "o2", "dimension": "money", "monthly": "-rent"},
                        {"option": "o1", "dimension": "stress", "level": "s1"},
                        {"option": "o2", "dimension": "stress", "level": "s2"}],
           "events": [{"id": "e", "label": "e", "option": "all", "prob": "p", "window": [1, 60],
                       "effects": [{"dimension": "money", "once": "-loss"}]}]}

    def llm(s, u):
        return "no code today" if "as code" in s else json.dumps(raw)
    m = dm.build_model("买房还是租房", intake(), None, llm, None)
    assert not m.get("code") and m["code_fallback"].startswith("the model code never ran")


def test_the_switch_turns_code_models_off(monkeypatch):
    monkeypatch.setenv("LOKA_PERSONAL_CODE_MODEL", "0")
    assert dm.use_code_model() is False


def test_existing_debt_must_be_on_the_ledger_and_math_is_available():
    params = PARAMS + [{"id": "old_debt", "label": "现有房贷余额", "kind": "money", "role": "debt", "per": "once",
                        "value": 1500000}]
    by_hand = GOOD.replace('    led.cash(life.p("savings"))\n',
                           '    led.cash(life.p("savings"))\n    led.monthly(-life.p("old_debt") * 0.005)\n')
    by_hand = by_hand.replace('        led.buy("房子", life.p("price"), life.p("down"), life.p("rate"), payment=life.p("pay"), growth=life.p("growth"))\n',
                              '        led.cash(-life.p("down"))\n        led.asset("房子", life.p("price"), life.p("growth"))\n'
                              '        led.monthly(-life.p("pay") - life.p("rate") * 0)\n')
    assert "debt_not_on_ledger" in codes(_model(by_hand, params=params))
    on_ledger = GOOD.replace('    led.cash(life.p("savings"))\n',
                             '    led.cash(life.p("savings"))\n    led.loan("现有房贷", life.p("old_debt"), 0.041, term=300)\n')
    assert "debt_not_on_ledger" not in codes(_model(on_ledger, params=params))
    fn, _ = cb.mc.compile_path("def path(life, option):\n    return {'x': log(exp(2.0)) + sqrt(4)}")
    assert fn(None, "o1")["x"] == 4.0


def test_no_effect_params_are_tidied_not_reported():
    m = _model(GOOD.replace('    led.cash(life.p("savings"))\n',
                            '    x = life.p("savings")\n    led.cash(1000000)\n'))
    items = cb.check_items(m, intake())
    assert "no_effect" in {i["code"] for i in items} and cb.reader_items(items) == []
    cb.tidy(m, items)
    assert m["params"]["savings"]["no_effect"] and not m["params"]["savings"]["used"]
    r = ge.run_model(m, sims=300)                  # sweeps skip it, the code still reads it
    assert all(f["param"] != "savings" for f in r["flips"])


def test_a_rejected_review_gets_one_retry():
    bad = GOOD.replace('led.monthly(-life.p("rent"))', 'led.monthly(life.p("rent"))')
    loop = "def path(life, option):\n    while True:\n        pass"
    m, calls = build([reply(code=bad), reply(code=bad), reply(code=loop), reply(pre="- 改好了\n")])
    assert codes(m) == set()
    assert any("While" in str(t.get("errors")) for t in m["build_trace"])
    assert m["review_changes"] == ["改好了"]          # the version after the retry won


def test_an_asset_nobody_paid_for_is_caught():
    two = '''
def path(life, option):
    led = life.ledger(cash_return=life.p("ret"))
    led.cash(life.p("savings"))
    led.monthly(life.p("salary"))
    if option == "o1":
        led.cash(-600000)                                   # prepay: less owed from month 0
        led.loan("房贷", 900000, life.p("rate"), term=300)
    else:
        led.loan("房贷", 1500000, life.p("rate"), term=300)
        led.ASSET("理财", 600000, growth=life.p("growth"))
    return {"money": led, "stress": life.p("s_rent")}
'''
    params = [p for p in PARAMS if p["id"] in ("savings", "salary", "rate", "growth", "ret", "s_rent")]
    bad = _model(two.replace("ASSET", "asset"), params=params, events=[])
    assert "money_from_nowhere" in codes(bad)
    good = _model(two.replace("ASSET", "invest"), params=params, events=[])
    assert "money_from_nowhere" not in codes(good)
    # buying a home with a loan is a swap at month 0, not free money
    assert "money_from_nowhere" not in codes(_model(GOOD))


def test_a_loan_taken_twice_is_caught_and_monthly_investing_adds_up():
    twice = '''
def path(life, option):
    led = life.ledger(cash_return=life.p("ret"))
    led.cash(life.p("savings"))
    led.monthly(life.p("salary") - life.p("rent"))
    led.loan("学贷", 45000, 0.068, term=120)
    if option == "o1":
        led.loan("学贷加速", 45000, 0.068, term=24)
    else:
        led.invest_monthly("指数基金", 1500, growth=life.p("growth"))
    return {"money": led, "stress": life.p("s_rent")}
'''
    params = [p for p in PARAMS if p["id"] in ("savings", "salary", "rent", "growth", "ret", "s_rent")]
    assert "money_from_nowhere" in codes(_model(twice, params=params, events=[]))
    right = twice.replace('    led.loan("学贷", 45000, 0.068, term=120)\n', '').replace(
        '        led.loan("学贷加速", 45000, 0.068, term=24)', '        led.loan("学贷", 45000, 0.068, term=24)').replace(
        '        led.invest_monthly', '        led.loan("学贷", 45000, 0.068, term=120)\n        led.invest_monthly')
    assert "money_from_nowhere" not in codes(_model(right, params=params, events=[]))
    # invest_monthly: cash given up at the cash return, fund grown at its own
    led = cb.mc.Ledger(120, 0.0).invest_monthly("f", 1000, growth=0.0)
    assert abs(led.net()) < 1e-6 and abs(led.a - 120_000) < 1e-6
    led = cb.mc.Ledger(120, 0.02).invest_monthly("f", 1000, growth=0.07)
    assert led.a > -led.c > 120_000
