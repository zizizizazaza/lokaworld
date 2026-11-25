"""The card shows each number in a unit (per month / per year / one-off); the
model must use it that way, and dimension labels carry no time span."""

import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND / "app" / "services" / "personal"))

import code_builder as cb  # noqa: E402
import decision_model as dm  # noqa: E402


def intake():
    return {"lang": "zh", "currency": "CNY", "summary": "去读书还是继续工作", "horizon_years": 5,
            "options": [{"id": "o1", "label": "读书"}, {"id": "o2", "label": "工作"}],
            "dimensions": [{"id": "money", "label": "净财富", "kind": "money", "weight": 5, "better": "higher"}],
            "inputs": [{"id": "salary", "label": "月薪", "value": 25000, "unit": "money_per_month", "stated": True},
                       {"id": "living", "label": "一年生活费", "value": None, "unit": "money_per_year", "stated": False},
                       {"id": "tuition", "label": "学费", "value": 200000, "unit": "money", "stated": True}],
            "variants": []}


PARAMS = [
    {"id": "salary", "label": "月薪", "kind": "money", "role": "income", "value": 25000},
    {"id": "living", "label": "一年生活费", "kind": "money", "role": "cost", "per": "month",
     "value": 108000, "low": 80000, "high": 140000},
    {"id": "tuition", "label": "学费", "kind": "money", "role": "cost", "value": 200000},
]


def code(living):
    return f'''
def path(life, option):
    led = life.ledger()
    if option == "o1":
        led.cash(-life.p("tuition"))
        led.monthly(-{living}, 0, 12)
        led.monthly(life.p("salary"), 12)
    else:
        led.monthly(life.p("salary"))
    return {{"money": led}}
'''


def codes(living):
    model, errs = cb.assemble({"horizon_months": 60, "params": PARAMS, "events": []}, code(living), intake(), [])
    assert errs == [], errs
    assert model["params"]["living"]["per"] == "year"          # the card's unit wins over the declaration
    return {i["code"] for i in cb.check_items(model, intake())}


def test_a_yearly_amount_used_as_monthly_is_sent_back():
    assert "wrong_unit" in codes('life.p("living")')
    assert "wrong_unit" not in codes('life.p("living") / 12')


def test_a_one_off_amount_used_monthly_is_sent_back():
    bad = code('life.p("living") / 12').replace('led.cash(-life.p("tuition"))', 'led.monthly(-life.p("tuition"), 0, 12)')
    model, _ = cb.assemble({"horizon_months": 60, "params": PARAMS, "events": []}, bad, intake(), [])
    assert "wrong_unit" in {i["code"] for i in cb.check_items(model, intake())}
    assert dm.problem_text({"code": "wrong_unit", "label": "学费"}, "zh").startswith("「学费」的单位用错了")


def test_labels_set_the_unit_and_dimensions_lose_their_time_span():
    ins = dm._clean_inputs([{"id": "a", "label": "香港一年生活费", "unit": "money", "value": None},
                            {"id": "b", "label": "香港一年制硕士学费", "unit": "money", "value": 200000},
                            {"id": "c", "label": "年薪", "unit": "money", "value": 300000}], "zh")
    assert [i["unit"] for i in ins] == ["money_per_year", "money", "money_per_year"]
    dims = dm._clean_dims([{"label": "一年后净财富", "kind": "money"}, {"label": "5-year career growth", "kind": "score"},
                           {"label": "职业发展（5年后）", "kind": "score"}], "zh")
    assert [d["label"] for d in dims] == ["净财富", "Career growth", "职业发展"]


def test_monthly_misuse_follows_aliases_and_accepts_a_division():
    per = {"living": "year", "tuition": "once", "salary": "month"}
    code = '''
def path(life, option):
    led = life.ledger()
    x = life.p("living")
    y = life.p("tuition") / 12
    led.monthly(-x)
    led.monthly(-y, 0, 12)
    led.monthly(life.p("salary"))
    led.invest_monthly("fund", life.p("tuition"))
    return {"money": led}
'''
    assert cb.monthly_misuse(code, per) == ["living", "tuition"]


def test_source_titles_cannot_inject_markdown():
    import report_v2 as rv
    assert rv._link_text("Stroke care. Significant at: ** 1% level, * 5% [x]") == "Stroke care. Significant at: 1% level, 5% x"


def test_a_unit_price_times_a_count_is_not_a_misuse():
    per = {"boarding_rate": "once", "living": "year"}
    code = '''
def path(life, option):
    led = life.ledger()
    days = life.p("days")
    monthly_boarding = days * life.p("boarding_rate")
    led.monthly(-monthly_boarding)
    led.monthly(-life.p("living") * 0.5)
    return {"money": led}
'''
    assert cb.monthly_misuse(code, per) == ["living"]          # yearly × a ratio is still yearly
