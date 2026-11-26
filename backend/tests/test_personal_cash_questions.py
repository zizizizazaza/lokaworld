"""Regression coverage for binding cash questions through to the report."""

import json
import sys
from pathlib import Path

from pytest import approx


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "services" / "personal"))

import code_builder as cb
import decision_model as dm
import generic_engine as ge
import model_code as mc
import pipeline_v2 as p2
import report_v2 as rv


QUESTION = (
    "一位产品经理比较未来24个月。方案A：现在辞职读两年全日制MBA。方案B：继续工作。"
    "起始可用存款60万元。方案A在24个月内没有工资，学费和生活费合计80万元、按月均匀支付，"
    "不借款，没有家人资助或其他收入。方案B每月税后工资3.5万元、生活费1万元，24个月不加薪。"
    "两个方案都不计利息、投资收益或其他收支。"
    "请分别回答：正常情况下，方案A到第几个月月底现金余额为零、何时起无法支付，24个月共差多少钱？"
    "方案B第24个月末现金有多少？再试算学校开学时一次性减免20万元学费，除此之外条件不变，"
    "方案A能否付完整个两年，期末现金还剩多少？"
)


def _card():
    return {
        "kind": "decision", "currency": "CNY", "horizon_years": 2,
        "options": [{"label": "辞职读MBA"}, {"label": "继续工作"}],
        "dimensions": [{"id": "money", "label": "净财富", "kind": "money", "weight": 5}],
        "inputs": [
            {"id": "savings", "label": "起始存款", "value": 600000, "stated": True,
             "unit": "money", "q": "起始可用存款60万元"},
            {"id": "total_cost", "label": "学费和生活费合计", "value": 800000, "stated": True,
             "unit": "money", "q": "学费和生活费合计80万元"},
            {"id": "tuition_waiver", "label": "一次性学费减免", "value": 0, "stated": True, "unit": "money"},
            {"id": "monthly_salary", "label": "每月税后工资", "value": 35000, "stated": True,
             "unit": "money_per_month", "q": "每月税后工资3.5万元"},
            {"id": "monthly_cost", "label": "每月生活费", "value": 10000, "stated": True,
             "unit": "money_per_month", "q": "生活费1万元"},
        ],
        "variants": [{"key": "waiver", "label": "减免20万", "q": "学校开学时一次性减免20万元学费",
                      "change": {"tuition_waiver": 200000}}],
        "answer_requests": [
            {"kind": "threshold", "q": "方案A到第几个月月底现金余额为零"},
            {"kind": "threshold", "q": "何时起无法支付"},
            {"kind": "what_if", "q": "学校开学时一次性减免20万元学费"},
            {"kind": "what_if", "q": "方案A能否付完整个两年，期末现金还剩多少"},
        ],
        "cash_plan": {
            "opening_input": "savings",
            "complete_q": "两个方案都不计利息、投资收益或其他收支",
            "zero_return_q": "两个方案都不计利息、投资收益",
            "paths": {
                "o1": [{"input": "total_cost", "direction": "out", "timing": "spread",
                        "q": "方案A在24个月内没有工资，学费和生活费合计80万元、按月均匀支付"},
                       {"input": "tuition_waiver", "direction": "in", "timing": "once",
                        "month": 0, "q": "学校开学时一次性减免20万元学费"}],
                "o2": [{"input": "monthly_salary", "direction": "in", "timing": "monthly",
                        "q": "方案B每月税后工资3.5万元"},
                       {"input": "monthly_cost", "direction": "out", "timing": "monthly",
                        "q": "生活费1万元"}],
            },
        },
    }


def test_live_regression_cash_questions_use_the_confirmed_schedule():
    card = dm.analyze(QUESTION, lambda *_: json.dumps(_card(), ensure_ascii=False))
    for variant in card["variants"]:
        variant["confirmed"] = True
    intake = p2.resolve_intake(QUESTION, card)
    assert intake["zero_cash_return"] and intake["cash_plan"]
    assert [q["kind"] for q in intake["answer_requests"]] == [
        "cash_zero_month", "cash_first_missed", "cash_unpaid", "cash_end", "cash_can_pay", "cash_end",
    ]

    def unexpected_call(*_):
        raise AssertionError("confirmed cash schedule should proceed directly to the ledger")

    info = p2.build_inputs(QUESTION, intake, {}, unexpected_call)
    assert info["model"]["fixed_cash_schedule"]
    assert all(p["low"] == p["high"] for p in info["params"].values())
    assert len(info["model"]["variants"]) == 1
    # Older clients can still send a second label for the same change.
    info["model"]["variants"].append({**info["model"]["variants"][0], "key": "duplicate", "label": "另一个名称"})
    result = p2.run_any_engine(intake, info, sims=100)
    assert len(result["variants"]) == 1
    answers = {(a["request_kind"], a.get("variant_key")): a["values"] for a in result["answers"] if a["how"] == "cash"}
    assert answers["cash_zero_month", None]["o1"]["p50"] == 18
    assert answers["cash_first_missed", None]["o1"]["p50"] == 19
    assert answers["cash_unpaid", None]["o1"]["p50"] == 200000
    assert answers["cash_end", None] == {
        "o2": {"models": 1, "share": 1, "p10": 1200000, "p50": 1200000, "p90": 1200000, "exact": True},
    }
    assert answers["cash_can_pay", "waiver"]["o1"]["probability"] == 1
    assert answers["cash_end", "waiver"]["o1"]["p50"] == 0

    report = rv.build_any_report(QUESTION, intake, {}, info, None, result, use_llm=False)["markdown"]
    for phrase in ("首次月末现金为零出现在 第 18 个月", "第 19 个月 首次无法足额付款", "待付缺口为 20 万元", "第 24 月末现金为 120 万元",
                   "能按时付清截至第 24 月的全部应付款", "第 24 月末现金为 0 元"):
        assert phrase in report
    assert "第 10–90 百分位为 120 万元" not in report


def test_running_out_can_still_be_observed_when_the_balance_recovers():
    led = mc.Ledger(6, cash_return=0.12)
    led.savings(100)
    led.cash(-150, at=1)
    led.cash(100, at=3)
    early, late = (led.cash_status({1, 4})[str(month)] for month in (1, 4))
    assert early["cash_first_missed"] == late["cash_first_missed"] == 1
    assert not early["cash_can_pay"] and not late["cash_can_pay"]
    assert early["cash_end"] == late["cash_unpaid"] == 0
    assert early["cash_unpaid"] == approx(49.05, abs=0.01)
    assert late["cash_end"] > 50


def test_true_tipping_point_and_cash_timing_remain_distinct():
    q = "买房和租房，房价涨到多少时买房才划算？买房后第几个月存款见底？买房后现金最低剩多少？"
    options = [{"id": "o1", "label": "买房"}, {"id": "o2", "label": "租房"}]
    requests = dm.answer_requests(q, options=options)
    assert [r["kind"] for r in requests] == ["threshold", "cash_zero_month", "cash_min"]
    assert [r["options"] for r in requests[1:]] == [["o1"], ["o1"]]


def test_zero_return_is_fixed_even_on_a_generated_cash_model():
    question = "两个方案都不计利息。方案A第12个月末现金有多少？"
    intake = dm.normalize_card({
        "options": [{"label": "存着"}, {"label": "花掉"}],
        "dimensions": [{"id": "money", "label": "净财富", "kind": "money"}],
        "horizon_years": 1,
    }, question)
    code = """def path(life, option):
        led = life.ledger(cash_return=life.p("rate"))
        led.savings(10000)
        if option == "o2":
            led.cash(-100)
        return {"money": led}
"""
    raw = {"params": [{"id": "rate", "kind": "ratio", "value": 0.15, "low": 0.05, "high": 0.25}]}
    model, errors = cb.assemble(raw, code, intake, [])
    assert not errors
    result = ge.run_model(model, sims=12, with_flips=False, variants=[])
    values = next(a["values"]["o1"] for a in result["answers"] if a["how"] == "cash")
    assert values["p10"] == values["p50"] == values["p90"] == 10000


def test_short_cash_budget_can_be_compiled_for_a_different_decision():
    question = (
        "Compare the next 6 months. I have $600 in cash. "
        "Option A spends $200 a month. Option B spends $50 a month. "
        "Both options earn no interest and have no other cash flows. "
        "When will option A miss a payment? How much cash is left in option B?"
    )
    card = {
        "options": [{"label": "Higher commitment"}, {"label": "Lower commitment"}],
        "dimensions": [{"id": "money", "label": "Wealth", "kind": "money"}],
        "inputs": [
            {"id": "cash", "label": "Opening cash", "unit": "money", "value": 600, "stated": True, "q": "$600 in cash"},
            {"id": "higher_cost", "label": "Larger payment", "unit": "money_per_month", "value": 200,
             "stated": True, "q": "Option A spends $200 a month"},
            {"id": "lower_cost", "label": "Smaller payment", "unit": "money_per_month", "value": 50,
             "stated": True, "q": "Option B spends $50 a month"},
        ],
        "cash_plan": {
            "opening_input": "cash", "complete_q": "no other cash flows", "zero_return_q": "no interest",
            "paths": {
                "o1": [{"input": "higher_cost", "timing": "monthly", "direction": "out", "q": "Option A spends $200 a month"}],
                "o2": [{"input": "lower_cost", "timing": "monthly", "direction": "out", "q": "Option B spends $50 a month"}],
            },
        },
    }
    intake = dm.normalize_card(card, question)
    model = cb.build_cash_schedule(intake)
    result = ge.run_model(model)
    details = {a["request_kind"]: a["values"] for a in result["answers"] if a["how"] == "cash"}
    assert result["horizon_months"] == 6
    assert details["cash_first_missed"]["o1"]["p50"] == 4
    assert details["cash_end"]["o2"]["p50"] == 300
    assert result["variants"] == []
    assert len(ge.prepare_storylines(model)) == 2
    assert "cash_plan" not in dm.normalize_card({**intake, "horizon_years": 1}, question)


def test_a_noncash_what_if_exposes_the_outcome_even_if_the_winner_stays_the_same():
    question = "搬去外地还是原地办公？如果公司批准远程，结果会怎样？"
    intake = dm.normalize_card({
        "options": [{"label": "搬去外地"}, {"label": "原地办公"}],
        "dimensions": [{"id": "quality", "label": "生活便利", "kind": "score"}],
        "inputs": [{"id": "remote", "label": "获批远程", "unit": "ratio", "value": 0, "stated": True}],
        "variants": [{"key": "remote_allowed", "label": "批准远程", "q": "如果公司批准远程",
                      "confirmed": True, "change": {"remote": 1}}],
    }, question)
    request = intake["answer_requests"][0]
    assert request["kind"] == "what_if"
    raw = {"answers": [{"q": request["q"], "request": request["id"], "how": "what_if",
                        "label": "批准远程", "change": {"remote": 1}}]}
    code = """def path(life, option):
    return {"quality": 8 if option == "o1" else 3 + life.p("remote")}
"""
    model, errors = cb.assemble(raw, code, intake, [])
    assert not errors
    result = ge.run_model(model, sims=30, with_flips=False)
    answer = next(a for a in result["answers"] if a["how"] == "what_if")
    assert answer["best"] == result["best"] == "o1"
    assert answer["medians"]["o2"]["quality"] > answer["base_medians"]["o2"]["quality"]
    assert "生活便利的中位数变化" in rv._answer_text(answer, result, model, rv.Fmt("zh"))


def test_code_model_keeps_cash_option_scope():
    question = "方案A第6个月末现金有多少？两个方案都不计利息。比较未来6个月。"
    card = {
        "options": [{"label": "接单"}, {"label": "不接单"}],
        "dimensions": [{"id": "money", "label": "净财富", "kind": "money"}],
    }
    intake = dm.normalize_card(card, question)
    reply = """```json
{"params": []}
```
```python
def path(life, option):
    led = life.ledger()
    led.savings(10000)
    if option == "o1":
        led.cash(5000, at=6)
    return {"money": led}
```"""
    model = cb.build_code_model(question, intake, "", "", [], lambda *_: reply)
    result = ge.run_model(model, sims=10, with_flips=False)
    answer = next(a for a in result["answers"] if a["how"] == "cash")
    assert model["horizon_months"] == 6
    assert answer["options"] == ["o1"]
    assert {o: stats["p50"] for o, stats in answer["values"].items()} == {"o1": 15000}


def _freelance_setup():
    facts = (
        "比较未来6个月。我手头有10000元现金。方案A接单，第1个月末需付设备款15000元，"
        "客户在第3个月末支付20000元，允许先欠后补。方案B不接单。两个方案都不计利息或其他收支。"
    )
    quote = "如果客户改在第1个月初支付"
    card = {
        "currency": "CNY", "horizon_years": 1,
        "options": [{"label": "接单"}, {"label": "不接单"}],
        "dimensions": [{"id": "money", "label": "期末余额", "kind": "money"}],
        "inputs": [
            {"id": "opening", "label": "起始现金", "unit": "money", "value": 10000,
             "stated": True, "q": "我手头有10000元现金"},
            {"id": "gear", "label": "设备款", "unit": "money", "value": 15000,
             "stated": True, "q": "设备款15000元"},
            {"id": "fee", "label": "客户款", "unit": "money", "value": 20000,
             "stated": True, "q": "支付20000元"},
            {"id": "paid_at", "label": "客户到账时间", "unit": "months", "value": 3,
             "stated": True, "q": "第3个月末"},
        ],
        "cash_plan": {
            "opening_input": "opening", "complete_q": "不计利息或其他收支", "zero_return_q": "不计利息",
            "paths": {
                "o1": [
                    {"input": "gear", "direction": "out", "timing": "once", "month": 1,
                     "q": "方案A接单，第1个月末需付设备款15000元"},
                    {"input": "fee", "direction": "in", "timing": "once", "month": 3,
                     "at_input": "paid_at", "q": "客户在第3个月末支付20000元"},
                ],
                "o2": [],
            },
        },
    }
    return facts, quote, card


def test_open_ended_cash_budget_reports_first_gap_and_end_balance():
    facts, _, card = _freelance_setup()
    question = facts + "我该怎么选？"
    intake = dm.analyze(question, lambda *_: json.dumps(card))
    info = p2.build_inputs(question, p2.resolve_intake(question, intake), {}, None)
    result = p2.run_any_engine(intake, info, sims=100)
    assert result["fixed_cash_schedule"] and result["horizon_months"] == 6
    assert result["cash_overview"]["cash_first_gap"]["values"]["o1"]["p50"] == 5000
    assert result["cash_overview"]["cash_first_missed"]["values"]["o1"]["p50"] == 1
    assert {o: s["p50"] for o, s in result["cash_overview"]["cash_end"]["values"].items()} == {
        "o1": 15000, "o2": 10000}
    report = rv.build_any_report(question, intake, {}, info, None, result, use_llm=False)
    assert "第 1 个月首次无法足额付款，当时缺 5,000 元" in report["summary"]
    assert "多留 5,000 元现金" in report["summary"]


def test_payment_date_scenario_can_avoid_a_shortfall_without_changing_ending_cash():
    facts, quote, card = _freelance_setup()
    question = facts + "方案A第几个月首次欠付，当时差多少钱？" + quote + "，方案A能否付完？"
    card["variants"] = [{"key": "early", "label": "提前到账", "q": quote, "change": {"paid_at": 1}}]
    intake = dm.analyze(question, lambda *_: json.dumps(card))
    assert intake["variants"][0]["change"] == {"paid_at": 0}
    intake["variants"][0]["confirmed"] = True
    model = cb.build_cash_schedule(p2.resolve_intake(question, intake))
    result = ge.run_model(model)
    gap, pay = (next(a for a in result["answers"] if a.get("request_kind") == kind)
                for kind in ("cash_unpaid", "cash_can_pay"))
    assert gap["at_first_miss"] and gap["values"]["o1"]["p50"] == 5000
    assert pay["variant_key"] == "early" and pay["values"]["o1"]["probability"] == 1
    assert result["variants"][0]["cash_overview"]["cash_end"]["values"]["o1"]["p50"] == 15000
