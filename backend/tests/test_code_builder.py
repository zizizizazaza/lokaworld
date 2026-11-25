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
    assert "cash_negative" in codes(_model(GOOD, params=params))
    bridge = GOOD.replace('        s = life.p("s_buy")',
                          '        led.loan("过桥贷", 200000, 0.04, term=60, cash=True)\n'
                          '        s = life.p("s_buy")')
    assert "cash_negative" not in codes(_model(bridge, params=params))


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
