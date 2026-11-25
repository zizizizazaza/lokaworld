"""Decision models written as code (model_code.py): safety, arithmetic, luck."""

import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND / "app" / "services" / "personal"))

import generic_engine as ge  # noqa: E402
import model_code as mc  # noqa: E402


def P(pid, v, lo=None, hi=None, kind="money"):
    return {"id": pid, "label": pid, "kind": kind, "value": v, "low": v if lo is None else lo,
            "high": v if hi is None else hi, "used": True}


RENT_BUY = '''
def path(life, option):
    led = life.ledger(cash_return=life.p("ret"))
    led.cash(life.p("savings"))
    led.monthly(life.p("salary"))
    if option == "buy":
        led.buy("房子", price=life.p("price"), down=life.p("down"), rate=life.p("rate"),
                payment=life.p("pay"), growth=life.p("growth"))
        stress = 7.0
    else:
        led.monthly(-life.p("rent"))
        stress = 3.0
    return {"net_worth": led, "stress": stress}
'''


def code_model(code=RENT_BUY, **over):
    m = {
        "template": "generic", "horizon_months": 60, "currency": "CNY", "lang": "zh", "code": code,
        "options": [{"id": "buy", "label": "买房"}, {"id": "rent", "label": "租房"}],
        "dimensions": [{"id": "net_worth", "label": "净资产", "kind": "money", "weight": 5, "better": "higher"},
                       {"id": "stress", "label": "压力", "kind": "score", "weight": 3, "better": "lower"}],
        "params": {p["id"]: p for p in [
            P("savings", 800_000), P("salary", 25_000), P("down", 900_000), P("price", 3_000_000),
            P("pay", 12_000), P("rate", 0.035, kind="ratio"), P("growth", 0.02, kind="ratio"),
            P("rent", 5_000), P("ret", 0.03, kind="ratio")]},
        "events": [],
    }
    m.update(over)
    return m


def by_hand(option, H=60, ret=0.03):
    g = (1 + ret) ** (1 / 12)
    cash = 800_000 - (900_000 if option == "buy" else 0)
    bal = 2_100_000
    for _ in range(H):
        cash = cash * g + 25_000 - (12_000 if option == "buy" else 5_000)
        if option == "buy":
            bal = bal * (1 + 0.035 / 12) - 12_000
    return cash + (3_000_000 * 1.02 ** (H / 12) - bal if option == "buy" else 0)


# ── safety ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("code,why", [
    ("import os\ndef path(life, option):\n    return {}", "exactly one function"),
    ("def path(life, option):\n    import os\n    return {}", "not allowed: Import"),
    ("def path(life, option):\n    return open('x')", "not allowed: open"),
    ("def path(life, option):\n    return ().__class__", "attribute not allowed"),
    ("def path(life, option):\n    while True:\n        pass", "not allowed: While"),
    ("def path(life, option):\n    f = lambda x: x\n    return {}", "not allowed: Lambda"),
    ("def path(life, option):\n    return life._draws", "attribute not allowed"),
    ("def path(life, option):\n    return eval('1')", "not allowed: eval"),
    ("def path(life, option):\n    for x in [1, 2]:\n        pass\n    return {}", "range"),
    ("def path(life, option):\n    k = 'savings'\n    return {'m': life.p(k)}", "quoted name"),
    ("def path(life, option):\n    return {'m': life.read('x')}", "unknown method"),
    ("def path(life, o):\n    return {}", "def path(life, option)"),
])
def test_unsafe_or_malformed_code_is_rejected(code, why):
    with pytest.raises(mc.CodeModelError) as e:
        mc.compile_path(code)
    msg = str(e.value)
    assert why.split(": ")[-1] in msg or why in msg, msg


def test_resource_bombs_are_stopped_at_run_time():
    for body in ("x = 10 ** 10 ** 10", "x = [0] * 1000000000", "x = 0\n    for i in range(10 ** 7):\n        x += 1"):
        fn, _ = mc.compile_path(f"def path(life, option):\n    {body}\n    return {{'net_worth': 0, 'stress': 0}}")
        with pytest.raises(mc.CodeModelError):
            mc.run_path(fn, code_model(), "buy", {}, 1)


def test_static_analysis_lists_params_and_events():
    code = ('def path(life, option):\n    t = life.event("job_loss", life.p("p"))\n'
            '    k = life.pick("after", {"good": 0.7, "poor": 0.3})\n    return {}')
    _, used = mc.compile_path(code)
    assert used["params"] == ["p"]
    assert used["events"] == ["job_loss", "after", "after:good", "after:poor"]
    assert used["pick_groups"] == ["after"]


# ── arithmetic: the toolkit, end to end through the engine ──────────────────

def test_code_model_matches_month_by_month_hand_calculation():
    r = ge.run_model(code_model(), sims=40, with_flips=False, variants=[])
    for o in ("buy", "rent"):
        got = r["per_option"][o]["dims"]["net_worth"]["mean"]
        assert abs(got - by_hand(o)) / by_hand(o) < 0.005, (o, got, by_hand(o))
    parts = r["per_option"]["buy"]["money_parts"]
    assert parts["assets"] > 3_000_000 and 1_650_000 < parts["debts"] < 1_780_000
    assert r["check"]["buy"]["money_mean_analytic"] is None


def test_code_and_json_models_agree_on_the_same_question():
    sys.path.insert(0, str(Path(__file__).parent))
    import test_personal_ledger as tl
    js = ge.run_model(tl.rent_buy(), sims=40, with_flips=False, variants=[])
    cd = ge.run_model(code_model(dimensions=[tl.rent_buy()["dimensions"][0]],
                                 code=RENT_BUY.replace(', "stress": stress', "")), sims=40, with_flips=False, variants=[])
    for o in ("buy", "rent"):
        a, b = js["per_option"][o]["dims"]["net_worth"]["mean"], cd["per_option"][o]["dims"]["net_worth"]["mean"]
        assert abs(a - b) < 1.0


# ── luck: the same for every option, every what-if, every sweep ────────────

LUCK = '''
def path(life, option):
    led = life.ledger()
    led.monthly(life.p("salary"))
    t = life.event("job_loss", life.p("p_loss"), 1, 48)
    if t is not None:
        led.monthly(-life.p("salary"), t, t + 6)
        t2 = life.event("rehire_bonus", 0.5, t + 6, t + 12)
        if t2 is not None:
            led.cash(10000, t2)
    k = life.pick("degree_result", {"good": 0.7, "poor": 0.3}, 24)
    if option == "buy":
        led.cash(5000 if k == "good" else 0)
    return {"net_worth": led, "stress": 5}
'''


def luck_model():
    m = code_model(code=LUCK)
    m["params"] = {p["id"]: p for p in [P("salary", 20_000), P("p_loss", 0.3, 0.1, 0.5, kind="prob")]}
    m["events"] = [{"id": "job_loss", "label": "失业"}, {"id": "rehire_bonus", "label": "再就业奖金"},
                   {"id": "degree_result:good", "label": "好结果"}, {"id": "degree_result:poor", "label": "差结果"}]
    return m


def test_every_option_sees_the_same_luck_and_followups_need_their_trigger():
    sim = ge._simulate(luck_model(), 3000, 7)
    both = sum(1 for l in sim["lives"] if ("job_loss" in l["buy"]["events"]) != ("job_loss" in l["rent"]["events"]))
    assert both == 0
    assert all("job_loss" in l["rent"]["events"] for l in sim["lives"] if "rehire_bonus" in l["rent"]["events"])
    rates = ge._summarise(luck_model(), sim, ge._norm_consts(luck_model(), sim["lives"]))["per_option"]["rent"]["event_rates"]
    assert 0.25 < rates["job_loss"] < 0.35
    assert abs(rates["degree_result:good"] + rates["degree_result:poor"] - 1.0) < 1e-9
    assert abs(rates["rehire_bonus"] - rates["job_loss"] * 0.5) < 0.03


def test_what_ifs_and_sweeps_reuse_the_same_lives():
    m = luck_model()
    a = ge._simulate(m, 500, 3)
    b = ge._simulate(m, 500, 3, fixed={"salary": 30_000})
    same = sum(1 for x, y in zip(a["lives"], b["lives"]) if x["rent"]["events"] == y["rent"]["events"])
    assert same == 500                                  # salary does not change anyone's luck


def test_full_run_with_flips_variants_and_storylines():
    m = code_model()
    m["params"]["growth"].update(low=-0.02, high=0.05)
    m["params"]["ret"].update(low=0.01, high=0.05)
    r = ge.run_model(m, sims=1500)
    assert r["flips"] and r["variants"] is not None
    picks = ge.prepare_storylines(luck_model(), 2, sims=300)
    assert len(picks) == 2 and all("timeline" in p for p in picks)
    assert all(ev["label"] in ("失业", "再就业奖金", "好结果", "差结果") for p in picks for ev in p["timeline"])


def test_storyline_uses_only_exact_reader_facing_event_labels():
    code = f'''
def path(life, option):
    location = {{"au": 1}}
    life.pick("next_region", location, 12)
    life.event("another_internal_key", 1, 1, 1)
    return {{"net_worth": life.ledger(), "stress": 5}}
'''
    m = code_model(code=code)
    m.update(lang="zh", events=[{"id": "next_region", "label": "毕业去向"},
                               {"id": "next_region:au", "label": "毕业后去澳大利亚"},
                               {"id": "another_internal_key", "label": "事件another_internal_key"}])
    story, = ge.prepare_storylines(m, 1, sims=10)
    assert [e["label"] for e in story["timeline"]] == ["毕业后去澳大利亚"]
    m["events"][1]["label"] = "next region · au"
    story, = ge.prepare_storylines(m, 1, sims=10)
    assert story["timeline"] == []


def test_model_bugs_surface_as_code_model_errors():
    m = code_model(code="def path(life, option):\n    return {'net_worth': life.p('nope'), 'stress': 1}")
    with pytest.raises(mc.CodeModelError, match="unknown parameter"):
        ge.run_model(m, sims=10, with_flips=False, variants=[])
    m = code_model(code="def path(life, option):\n    return {'net_worth': 1 / 0, 'stress': 1}")
    with pytest.raises(mc.CodeModelError, match="ZeroDivisionError"):
        ge.run_model(m, sims=10, with_flips=False, variants=[])
    m = code_model(code="def path(life, option):\n    return {'net_worth': 1}")
    with pytest.raises(mc.CodeModelError, match="did not return dimension 'stress'"):
        ge.run_model(m, sims=10, with_flips=False, variants=[])


def test_growing_monthly_amount_matches_a_month_by_month_loop():
    for ret, g, a, b in ((0.03, 0.05, 0, 120), (0.0, 0.03, 12, 60), (0.04, 0.04, 6, 90), (0.02, -0.1, 0, 48)):
        fast = mc.Ledger(120, ret).monthly(10_000, a, b, growth=g).net()
        slow = mc.Ledger(120, ret)
        for m in range(a, b):
            slow.cash(10_000 * (1 + g) ** ((m + 0.5 - a) / 12), at=m + 0.5)
        assert abs(fast - slow.net()) / abs(slow.net()) < 0.003, (ret, g, fast, slow.net())
    assert mc.Ledger(60, 0.0).monthly(1000, growth=0.0).net() == 60_000
