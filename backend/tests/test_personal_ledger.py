"""Money at the horizon = cash (compounding) + assets − debts.

The engine's closed forms are checked against an independent month-by-month
simulation written here, on the rent-vs-buy question that exposed the gap:
the house was never counted (its "value at the end" event was dropped at the
horizon), the mortgage balance did not exist and kept money earned nothing.
"""

import math
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND / "app" / "services" / "personal"))

import decision_model as dm  # noqa: E402
import generic_engine as ge  # noqa: E402


def P(pid, v, lo=None, hi=None, kind="money"):
    return {"id": pid, "label": pid, "kind": kind, "value": v, "low": v if lo is None else lo,
            "high": v if hi is None else hi, "used": True}


def rent_buy(**over):
    m = {
        "horizon_months": 60, "currency": "CNY", "lang": "zh",
        "options": [{"id": "buy", "label": "买房"}, {"id": "rent", "label": "租房"}],
        "dimensions": [{"id": "net_worth", "label": "净资产", "kind": "money", "weight": 5, "better": "higher"}],
        "params": {p["id"]: p for p in [
            P("savings", 800_000), P("salary", 25_000), P("down", 900_000), P("price", 3_000_000),
            P("loan", 2_100_000), P("pay", 12_000), P("rate", 0.035, kind="ratio"),
            P("growth", 0.02, kind="ratio"), P("rent", 5_000), P("ret", 0.03, kind="ratio")]},
        "shared": {"upfront": "savings", "monthly": "salary"},
        "baseline": {"buy": {"net_worth": {"upfront": "-down", "monthly": None}},
                     "rent": {"net_worth": {"monthly": "-rent", "upfront": None}}},
        "events": [],
        "cash_return": "ret",
        "holdings": [
            {"id": "home", "label": "房子", "option": "buy", "type": "asset", "dimension": "net_worth",
             "value": "price", "growth": "growth", "start_month": 0},
            {"id": "mortgage", "label": "房贷", "option": "buy", "type": "loan", "dimension": "net_worth",
             "principal": "loan", "rate": "rate", "payment": "pay", "term_months": None, "cash": False,
             "start_month": 0}],
    }
    m.update(over)
    return m


def by_hand(option, H=60, ret=0.03):
    """Month by month, nothing clever: monthly compounding of the cash pot."""
    g = (1 + ret) ** (1 / 12)
    cash = 800_000 - (900_000 if option == "buy" else 0)
    bal = 2_100_000
    for _ in range(H):
        cash = cash * g + 25_000 - (12_000 if option == "buy" else 5_000)
        if option == "buy":
            bal = bal * (1 + 0.035 / 12) - 12_000
    if option == "buy":
        return cash + 3_000_000 * 1.02 ** (H / 12) - bal
    return cash


def test_ledger_matches_a_month_by_month_hand_calculation():
    r = ge.run_model(rent_buy(), sims=50, with_flips=False, variants=[])
    for o in ("buy", "rent"):
        got = r["per_option"][o]["dims"]["net_worth"]["mean"]
        want = by_hand(o)
        assert abs(got - want) / want < 0.005, (o, got, want)    # continuous vs monthly compounding
    parts = r["per_option"]["buy"]["money_parts"]
    assert parts["assets"] > 3_000_000 and 1_650_000 < parts["debts"] < 1_780_000
    assert r["per_option"]["rent"]["money_parts"]["debts"] == 0


def test_without_returns_or_holdings_money_is_plain_cash_flow():
    m = rent_buy(cash_return=None, holdings=[])
    r = ge.run_model(m, sims=20, with_flips=False, variants=[])
    assert r["per_option"]["rent"]["dims"]["net_worth"]["mean"] == 800_000 + 60 * (25_000 - 5_000)
    assert r["per_option"]["buy"]["dims"]["net_worth"]["mean"] == 800_000 - 900_000 + 60 * 25_000


def test_loan_schedule_annuity_and_early_payoff():
    pay, paid, bal = ge.loan_schedule(2_100_000, 0.035, None, 360, 60)
    i = 0.035 / 12
    assert abs(pay - 2_100_000 * i / (1 - (1 + i) ** -360)) < 1e-6
    want = 2_100_000 * (1 + i) ** 60 - pay * ((1 + i) ** 60 - 1) / i
    assert abs(bal - want) < 1e-3 and paid == 60
    # a big payment clears the loan before the horizon: payments stop, nothing owed
    pay, paid, bal = ge.loan_schedule(100_000, 0.05, 10_000, None, 60)
    assert bal == 0 and 10 < paid < 11
    # interest-free with a term
    pay, paid, bal = ge.loan_schedule(120_000, 0.0, None, 24, 12)
    assert pay == 5_000 and bal == 60_000


def test_cash_loan_brings_money_in_and_is_owed_back():
    m = rent_buy(holdings=[{"id": "sl", "label": "助学贷款", "option": "rent", "type": "loan",
                            "dimension": "net_worth", "principal": "loan", "rate": "rate", "payment": None,
                            "term_months": 120.0, "cash": True, "start_month": 0}], cash_return=None)
    r = ge.run_model(m, sims=10, with_flips=False, variants=[])
    base = 800_000 + 60 * 20_000
    pay, _, bal = ge.loan_schedule(2_100_000, 0.035, None, 120, 60)
    want = base + 2_100_000 - pay * 60 - bal
    assert abs(r["per_option"]["rent"]["dims"]["net_worth"]["mean"] - want) < 1


def test_an_event_at_the_horizon_still_counts():
    m = rent_buy(cash_return=None, holdings=[],
                 events=[{"id": "bonus", "label": "年终奖", "option": "rent", "prob": 1.0, "window": [60.0, 60.0],
                          "effects": [{"dimension": "net_worth", "once": 100_000.0}], "switch_to": None}])
    r = ge.run_model(m, sims=10, with_flips=False, variants=[])
    assert r["per_option"]["rent"]["dims"]["net_worth"]["mean"] == 800_000 + 60 * 20_000 + 100_000


def test_closed_form_check_stays_close_with_uncertainty():
    m = rent_buy()
    m["params"]["growth"].update(low=-0.02, high=0.05)
    m["params"]["ret"].update(low=0.01, high=0.05)
    r = ge.run_model(m, sims=4000, with_flips=False, variants=[])
    for o in ("buy", "rent"):
        c = r["check"][o]
        assert abs(c["money_mean_mc"] - c["money_mean_analytic"]) / abs(c["money_mean_analytic"]) < 0.01


# ── building the model: validation and the code checks ──────────────────────

def _intake():
    return {"lang": "zh", "currency": "CNY", "summary": "买房还是租房", "horizon_years": 5,
            "options": [{"id": "o1", "label": "买房"}, {"id": "o2", "label": "租房"}],
            "dimensions": [{"id": "money", "label": "五年后净资产", "kind": "money", "weight": 5, "better": "higher"}],
            "inputs": [{"id": "mortgage_payment", "label": "月供", "value": 12000, "unit": "money_per_month", "stated": True},
                       {"id": "investment_return", "label": "理财年化收益率", "value": None, "unit": "ratio", "stated": False}],
            "variants": []}


def _raw(**over):
    raw = {
        "horizon_months": 60,
        "params": [
            {"id": "savings", "label": "存款", "kind": "money", "value": 800000},
            {"id": "salary", "label": "月薪", "kind": "money", "value": 25000},
            {"id": "down_payment", "label": "首付", "kind": "money", "value": 900000},
            {"id": "home_price", "label": "房价", "kind": "money", "value": 3000000},
            {"id": "loan_amount", "label": "贷款本金", "kind": "money", "value": 2100000},
            {"id": "mortgage_rate", "label": "房贷利率", "kind": "ratio", "value": 0.035, "low": 0.03, "high": 0.045},
            {"id": "home_growth", "label": "房价年涨幅", "kind": "ratio", "value": 0.02, "low": -0.03, "high": 0.05},
            {"id": "investment_return", "label": "理财年化收益率", "kind": "ratio", "value": 0.03, "low": 0.01, "high": 0.05},
            {"id": "rent", "label": "月租", "kind": "money", "value": 5000},
            {"id": "p_job", "label": "失业概率", "kind": "prob", "value": 0.1, "low": 0.05, "high": 0.2},
            {"id": "job_loss", "label": "失业损失", "kind": "money", "value": 100000, "low": 50000, "high": 200000}],
        "shared": {"upfront": "savings", "monthly": "salary"},
        "baseline": [{"option": "o1", "dimension": "money", "upfront": "-down_payment", "monthly": "-mortgage_payment"},
                     {"option": "o2", "dimension": "money", "monthly": "-rent"}],
        "events": [{"id": "job", "label": "失业", "option": "all", "prob": "p_job", "window": [1, 60],
                    "effects": [{"dimension": "money", "once": "-job_loss"}]}],
        "cash_return": "investment_return",
        "holdings": [{"id": "home", "label": "房子", "option": "o1", "type": "asset", "value": "home_price",
                      "growth": "home_growth"},
                     {"id": "mortgage", "label": "房贷", "option": "o1", "type": "loan", "principal": "loan_amount",
                      "rate": "mortgage_rate", "payment": "mortgage_payment"}],
    }
    raw.update(over)
    return raw


def _codes(model, it):
    return {i["code"] for i in dm.soft_check_items(model, it)}


def test_validate_keeps_holdings_and_removes_a_payment_counted_twice():
    it = _intake()
    model, notes = dm.validate_model(_raw(), it)
    assert model["cash_return"] == "investment_return"
    assert [h["type"] for h in model["holdings"]] == ["asset", "loan"]
    assert model["baseline"]["o1"]["money"]["monthly"] is None          # the loan pays it now
    assert any("removed" in n for n in notes)
    assert model["params"]["mortgage_payment"]["used"] and model["params"]["home_price"]["used"]
    assert _codes(model, it) == set()                                    # a clean model passes every check
    r = ge.run_model(model, sims=500, with_flips=False, variants=[])
    assert r["per_option"]["o1"]["money_parts"]["debts"] > 1_500_000


def test_checks_catch_the_ways_the_ledger_goes_wrong():
    it = _intake()
    # the shape the failing run had: end values as certain events at the horizon, no holdings, no return
    bad = _raw(holdings=[], cash_return=None)
    bad["params"].append({"id": "home_value_5y", "label": "五年后房产价值", "kind": "money", "value": 3300000})
    bad["events"].append({"id": "home_value", "label": "五年后房产价值实现", "option": "o1", "prob": 1,
                          "window": [60, 60], "effects": [{"dimension": "money", "once": "home_value_5y"}]})
    model, _ = dm.validate_model(bad, it)
    codes = _codes(model, it)
    assert {"terminal_event", "asset_missing", "loan_missing", "no_cash_return", "unused_input"} <= codes
    # a loan without interest, and a principal that is not price − down payment
    worse = _raw()
    worse["holdings"][1]["rate"] = None
    worse["params"][4]["value"] = 1_000_000
    model, _ = dm.validate_model(worse, it)
    assert {"loan_no_rate", "loan_principal_mismatch"} <= _codes(model, it)


def test_problem_texts_exist_for_every_ledger_code():
    for code in ("terminal_event", "asset_missing", "loan_missing", "loan_no_rate",
                 "loan_principal_mismatch", "no_cash_return"):
        assert "{label}" not in dm.problem_text({"code": code, "label": "x"}, "zh")
        assert dm.PROBLEM_TEXT.get(code)


# ── several amounts in one place: nothing silently dropped ─────────────────

def test_expressions_lists_and_duplicate_entries_all_add_up():
    it = _intake()
    raw = _raw()
    raw["params"].append({"id": "living_cost", "label": "生活费", "kind": "money", "value": 6000})
    # what the model actually wrote: an expression, and the option split over two entries
    raw["baseline"] = [{"option": "o1", "dimension": "money", "upfront": "-down_payment", "monthly": "-living_cost"},
                       {"option": "o2", "dimension": "money", "monthly": "-rent-living_cost"}]
    model, _ = dm.validate_model(raw, it)
    assert model["baseline"]["o2"]["money"]["monthly"] == ["-rent", "-living_cost"]
    raw["baseline"] = [{"option": "o1", "dimension": "money", "upfront": "-down_payment", "monthly": "-living_cost"},
                       {"option": "o2", "dimension": "money", "monthly": "-living_cost"},
                       {"option": "o2", "dimension": "money", "monthly": "-rent"}]
    model2, _ = dm.validate_model(raw, it)
    assert sorted(model2["baseline"]["o2"]["money"]["monthly"]) == ["-living_cost", "-rent"]
    assert model2["params"]["living_cost"]["used"] and model2["params"]["rent"]["used"]
    r = ge.run_model(dict(model2, cash_return=None, holdings=[], events=[]), sims=5, with_flips=False, variants=[])
    assert r["per_option"]["o2"]["dims"]["money"]["mean"] == 800_000 + 60 * (25_000 - 6_000 - 5_000)
    # an unknown term is not guessed
    assert dm._ref("-rent-nonsense", model2["params"]) is None


def test_a_loan_payment_inside_a_list_is_removed_only_from_that_list():
    raw = _raw()
    raw["params"].append({"id": "living_cost", "label": "生活费", "kind": "money", "value": 6000})
    raw["baseline"][0]["monthly"] = ["-mortgage_payment", "-living_cost"]
    model, _ = dm.validate_model(raw, _intake())
    assert model["baseline"]["o1"]["money"]["monthly"] == "-living_cost"


def test_checks_catch_the_first_failed_run():
    """No loan, salary re-added by events, job loss as monthly_to 0 on a shared salary."""
    it = _intake()
    raw = _raw(holdings=[{"id": "home", "label": "房产", "option": "o1", "type": "asset", "value": "home_price",
                          "growth": "home_growth"},
                         {"id": "mortgage", "label": "房贷", "option": "o1", "type": "loan", "rate": "mortgage_rate",
                          "payment": "mortgage_payment"}])           # no principal → dropped
    raw["baseline"][0]["monthly"] = None
    raw["events"] = [
        {"id": "job_loss", "label": "失业", "option": "all", "prob": "p_job", "window": [0, 60],
         "effects": [{"dimension": "money", "monthly": "salary", "monthly_to": 0}]},
        {"id": "raise", "label": "薪资增长", "option": "all", "prob": 0.7, "window": [12, 60],
         "effects": [{"dimension": "money", "monthly": "salary"}]}]
    model, _ = dm.validate_model(raw, it)
    codes = _codes(model, it)
    assert {"ambiguous_effect", "income_double", "monthly_to_shared"} <= codes
    # the loan without a principal is completed by the code (price − down payment), not dropped
    loan = next(h for h in model["holdings"] if h["type"] == "loan")
    assert loan["principal"] == ["home_price", "-down_payment"]
    # a study path that later "becomes" a salary is NOT flagged
    ok = _raw()
    ok["params"].append({"id": "new_salary", "label": "毕业后月薪", "kind": "money", "value": 40000})
    ok["events"].append({"id": "grad", "label": "毕业就业", "option": "o2", "prob": 0.9, "window": [24, 30],
                         "effects": [{"dimension": "money", "monthly_to": "new_salary"}]})
    model, _ = dm.validate_model(ok, it)
    assert "monthly_to_shared" not in _codes(model, it)


# ── follow-ups: an event that can only happen after another ────────────────

def _job_model(after):
    m = rent_buy(cash_return=None, holdings=[], baseline={"buy": {"net_worth": {"monthly": None, "upfront": None}},
                                                          "rent": {"net_worth": {"monthly": None, "upfront": None}}})
    m["params"]["p_loss"] = P("p_loss", 0.2, kind="prob")
    m["params"]["new_pay"] = P("new_pay", 20_000)
    m["events"] = [
        {"id": "loss", "label": "失业", "option": "all", "prob": "p_loss", "window": [0.0, 30.0],
         "effects": [{"dimension": "net_worth", "monthly": "-salary"}], "switch_to": None},
        {"id": "rehire", "label": "再就业", "option": "all", "prob": 1.0, "window": [3.0, 6.0],
         "effects": [{"dimension": "net_worth", "monthly": "new_pay"}], "switch_to": None, "after": after}]
    return m


def test_a_follow_up_only_happens_after_its_trigger():
    r = ge.run_model(_job_model("loss"), sims=4000, with_flips=False, variants=[])
    po = r["per_option"]["rent"]
    assert abs(po["event_rates"]["rehire"] - po["event_rates"]["loss"]) < 0.02    # rehired only if laid off
    assert 0.15 < po["event_rates"]["loss"] < 0.25
    # without "after" everybody gets the second salary — the bug in the run
    r2 = ge.run_model(_job_model(None), sims=500, with_flips=False, variants=[])
    assert r2["per_option"]["rent"]["event_rates"]["rehire"] > 0.99
    assert r2["per_option"]["rent"]["dims"]["net_worth"]["mean"] > po["dims"]["net_worth"]["mean"] + 300_000
    # closed form follows the dependency
    c = r["check"]["rent"]
    assert abs(c["money_mean_mc"] - c["money_mean_analytic"]) / c["money_mean_analytic"] < 0.01


def test_after_is_validated_and_certain_events_are_flagged():
    it = _intake()
    raw = _raw()
    raw["params"] += [{"id": "new_pay", "label": "再就业月薪", "kind": "money", "value": 20000}]
    raw["events"].append({"id": "rehire", "label": "再就业", "option": "all", "prob": 1, "window": [1, 60],
                          "effects": [{"dimension": "money", "monthly": "new_pay"}]})
    model, _ = dm.validate_model(raw, it)
    assert "certain_event" in _codes(model, it)
    raw["events"][-1].update(after="job", window=[2, 8])
    model, _ = dm.validate_model(raw, it)
    assert model["events"][-1]["after"] == "job" and "certain_event" not in _codes(model, it)
    raw["events"][-1]["after"] = "nonexistent"
    model, probs = dm.validate_model(raw, it)
    assert model["events"][-1]["after"] is None and any("after" in p for p in probs)


# ── exclusive outcomes: exactly one of them ────────────────────────────────

def _grad_model(group):
    m = rent_buy(cash_return=None, holdings=[], horizon_months=120,
                 baseline={"buy": {"net_worth": {"monthly": None, "upfront": None}},
                           "rent": {"net_worth": {"monthly": None, "upfront": None}}},
                 shared={"upfront": None, "monthly": None})
    m["params"]["p_job"] = P("p_job", 0.8, 0.6, 0.9, kind="prob")
    m["params"]["good"] = P("good", 40_000)
    m["params"]["poor"] = P("poor", 10_000)
    m["events"] = [
        {"id": "job", "label": "找到好工作", "option": "rent", "prob": "p_job", "window": [24.0, 24.0],
         "effects": [{"dimension": "net_worth", "monthly_to": "good"}], "switch_to": None, "group": group},
        {"id": "no_job", "label": "没找到", "option": "rent", "prob": [1.0, "-p_job"], "window": [24.0, 30.0],
         "effects": [{"dimension": "net_worth", "monthly_to": "poor"}], "switch_to": None, "group": group}]
    return m


def test_exclusive_outcomes_never_both_never_neither():
    r = ge.run_model(_grad_model("after_degree"), sims=3000, with_flips=False, variants=[])
    rates = r["per_option"]["rent"]["event_rates"]
    assert abs(rates["job"] + rates["no_job"] - 1.0) < 1e-9
    assert r["per_option"]["rent"]["dims"]["net_worth"]["p10"] > 0        # nobody is left with no income
    # independent draws (the bug): some lives get neither → zero income for years
    r2 = ge.run_model(_grad_model(None), sims=3000, with_flips=False, variants=[])
    assert r2["per_option"]["rent"]["dims"]["net_worth"]["p10"] == 0


def test_complementary_probabilities_are_grouped_automatically():
    raw = _raw()
    raw["params"] += [{"id": "good_pay", "label": "好工作月薪", "kind": "money", "value": 40000},
                      {"id": "poor_pay", "label": "差工作月薪", "kind": "money", "value": 10000},
                      {"id": "p_good", "label": "找到好工作概率", "kind": "prob", "value": 0.7, "low": 0.5, "high": 0.8}]
    raw["events"] += [
        {"id": "good", "label": "好工作", "option": "o2", "prob": "p_good", "window": [24, 24],
         "effects": [{"dimension": "money", "monthly": "good_pay"}]},
        {"id": "poor", "label": "差工作", "option": "o2", "prob": "1-p_good", "window": [24, 30],
         "effects": [{"dimension": "money", "monthly": "poor_pay"}]}]
    model, notes = dm.validate_model(raw, _intake())
    ev = {e["id"]: e for e in model["events"]}
    assert ev["good"]["group"] and ev["good"]["group"] == ev["poor"]["group"]
    assert ev["poor"]["prob"] == [1.0, "-p_good"]
    assert any("grouped" in n for n in notes)


def test_job_loss_that_replaces_rent_is_flagged():
    raw = _raw()
    raw["params"].append({"id": "income_loss", "label": "失业收入损失", "kind": "money", "value": 15000})
    raw["events"].append({"id": "jl", "label": "失业", "option": "all", "prob": "p_job", "window": [1, 60],
                          "effects": [{"dimension": "money", "monthly_to": "-income_loss"}]})
    model, _ = dm.validate_model(raw, _intake())
    assert "monthly_to_shared" in _codes(model, _intake())



def test_borrowing_the_full_price_is_corrected_by_code():
    raw = _raw()
    raw["holdings"][1]["principal"] = "home_price"           # what the model kept writing
    model, notes = dm.validate_model(raw, _intake())
    loan = next(h for h in model["holdings"] if h["type"] == "loan")
    assert loan["principal"] == ["home_price", "-down_payment"]
    assert any("price − down payment" in n for n in notes)
    assert "loan_principal_mismatch" not in _codes(model, _intake())
    r = ge.run_model(model, sims=300, with_flips=False, variants=[])
    assert r["per_option"]["o1"]["money_parts"]["debts"] < 2_100_000
    # a loan for something else (no down payment on that path) is left alone
    raw2 = _raw()
    raw2["baseline"][0]["upfront"] = None
    raw2["holdings"][1]["principal"] = "home_price"
    model2, _ = dm.validate_model(raw2, _intake())
    assert next(h for h in model2["holdings"] if h["type"] == "loan")["principal"] == "home_price"


def test_checks_survive_probabilities_written_as_one_minus_p():
    raw = _raw()
    raw["events"].append({"id": "no_job", "label": "没失业", "option": "all", "prob": "1-p_job", "window": [1, 60],
                          "effects": [{"dimension": "money", "once": "job_loss"}]})
    model, _ = dm.validate_model(raw, _intake())
    assert isinstance(dm.soft_check_items(model, _intake()), list)        # the run that crashed on this
    broken = dict(model, events=[dict(model["events"][0], window=None)])
    assert dm.soft_check_items(broken, _intake()) == []                   # a check bug never kills a run
