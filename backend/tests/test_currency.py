"""Amounts keep their own currency; only net worth is counted in the main one."""

import random
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND / "app" / "services" / "personal"))

import code_builder as cb  # noqa: E402
import decision_model as dm  # noqa: E402
import generic_engine as ge  # noqa: E402
import model_code as mc  # noqa: E402
import report_v2 as rv  # noqa: E402


def intake():
    return {"lang": "zh", "currency": "CNY", "summary": "读香港硕士还是继续工作", "horizon_years": 5,
            "options": [{"id": "o1", "label": "读硕士"}, {"id": "o2", "label": "继续工作"}],
            "dimensions": [{"id": "money", "label": "净资产", "kind": "money", "weight": 5, "better": "higher"}],
            "inputs": [{"id": "salary", "label": "月薪", "value": 25000, "unit": "money_per_month", "stated": True},
                       {"id": "tuition", "label": "学费", "value": 200000, "unit": "money", "stated": True,
                        "currency": "HKD"}],
            "variants": []}


PARAMS = [
    {"id": "salary", "label": "月薪", "kind": "money", "role": "income", "per": "month", "value": 25000},
    {"id": "tuition", "label": "学费", "kind": "money", "role": "cost", "per": "once", "value": 200000},
    {"id": "hk_pay", "label": "留港月薪", "kind": "money", "role": "income", "per": "month", "currency": "HKD",
     "value": 40000, "low": 25000, "high": 60000},
    {"id": "fx_hkd", "label": "港币兑人民币", "kind": "fx", "currency": "HKD", "value": 0.92, "low": 0.86, "high": 0.96},
    {"id": "ret", "label": "理财收益", "kind": "ratio", "role": "rate", "value": 0.02, "low": 0.01, "high": 0.03},
]

CODE = '''
def path(life, option):
    led = life.ledger(cash_return=life.p("ret"))
    if option == "o1":
        led.cash(-life.p("tuition"))
        led.monthly(life.p("hk_pay"), 12)
    else:
        led.monthly(life.p("salary"))
    return {"money": led}
'''


def build(params=PARAMS, code=CODE, it=None):
    return cb.assemble({"horizon_months": 60, "params": params, "events": []}, code, it or intake(), [])


def test_stated_amounts_keep_their_currency_and_the_ledger_converts():
    model, errs = build()
    assert errs == [] and model["fx_links"] == {"tuition": "fx_hkd", "hk_pay": "fx_hkd"}
    assert model["params"]["tuition"]["currency"] == "HKD" and model["params"]["tuition"]["value"] == 200000
    assert "currency" not in model["params"]["salary"]
    fn = ge.compiled(model)
    draws = {"salary": 25000, "tuition": 200000, "hk_pay": 40000, "fx_hkd": 0.9, "ret": 0.0}
    r = mc.run_path(fn, model, "o1", draws, 1)
    assert abs(r["money"] - (-200000 * 0.9 + 40000 * 0.9 * 48)) < 1


def test_a_foreign_amount_without_a_rate_or_converted_by_hand_is_sent_back():
    _, errs = build([p for p in PARAMS if p["id"] != "fx_hkd"])
    assert any("fx_hkd" in e and "HKD" in e for e in errs)
    _, errs = build(code=CODE.replace('life.p("hk_pay")', 'life.p("hk_pay") * life.p("fx_hkd")'))
    assert any("exchange-rate" in e for e in errs)


def test_the_exchange_rate_is_uncertain_and_moves_net_worth():
    model, _ = build()
    lo = cb._means(model, {"fx_hkd": 0.86})["o1"]["money"]
    hi = cb._means(model, {"fx_hkd": 0.96})["o1"]["money"]
    assert hi > lo                                   # more yuan per HKD: the HK salary is worth more


def test_intake_keeps_a_stated_foreign_amount_and_drops_the_main_currency():
    raw = [{"id": "tuition", "label": "学费", "value": 200000, "unit": "money", "currency": "港币", "stated": True},
           {"id": "salary", "label": "月薪", "value": 25000, "unit": "money_per_month", "currency": "CNY", "stated": True},
           {"id": "age", "label": "年龄", "value": 30, "unit": "years", "currency": "HKD", "stated": True}]
    ins = dm._own_currency(dm._clean_inputs(raw, "zh"), "CNY")
    assert ins[0]["currency"] == "HKD" and "currency" not in ins[1] and "currency" not in ins[2]
    assert dm.norm_currency("美元") == "USD" and dm.norm_currency("rmb") == "CNY" and dm.norm_currency("xx") is None


def test_report_shows_each_amount_in_its_own_currency():
    f = rv.Fmt("zh", "CNY")
    assert rv.pval({"kind": "money", "currency": "HKD"}, 200000, f) == "20 万港币"
    assert rv.pval({"kind": "money"}, 200000, f) == "20 万元"
    assert rv.pval({"kind": "fx", "currency": "HKD"}, 0.92, f) == "1 港币 = 0.92 元"
    e = rv.Fmt("en", "CNY")
    assert rv.pval({"kind": "money", "currency": "HKD"}, 40000, e) == "HK$40,000"
    assert rv.pval({"kind": "fx", "currency": "HKD"}, 0.92, e) == "1 HKD = 0.92 CNY"


def test_json_models_convert_draws_in_the_engine():
    model = {"params": {"pay": {"low": 100, "value": 100, "high": 100}, "fx": {"low": 2, "value": 2, "high": 2}},
             "fx_links": {"pay": "fx"}, "events": [], "options": [], "dimensions": []}
    draws, _ = ge._draw_life(model, random.Random(1))
    assert draws["pay"] == 200


def test_exchange_rates_read_the_way_people_quote_them():
    f, e = rv.Fmt("zh", "CNY"), rv.Fmt("en", "USD")
    assert rv.prange({"kind": "fx", "currency": "HKD", "low": 0.88, "high": 0.96}, f) == "1 港币 = 0.88–0.96 元"
    jpy = {"kind": "fx", "currency": "JPY", "value": 1 / 150, "low": 1 / 170, "high": 1 / 130}
    assert rv.pval(jpy, jpy["value"], e) == "1 USD = 150 JPY"
    assert rv.prange(jpy, e) == "1 USD = 130–170 JPY"
    assert rv._shown_up(jpy, "above") is False          # more USD per JPY = fewer JPY per USD
    assert rv._shown_up({"kind": "money"}, "above") is True
