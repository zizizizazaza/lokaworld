"""Offline V2 regression checks. No provider, credentials or live projects needed."""
import importlib
import json
import logging
from pathlib import Path
import sys
import types

import pytest

def _offline_engine():
    # Avoid importing the Flask app, its SDKs or environment credentials.
    namespace = "_v2_offline"
    for suffix in ("", ".services", ".utils", ".utils.logger"):
        name = namespace + suffix
        module = types.ModuleType(name)
        module.__path__ = [str(Path(__file__).resolve().parents[1] / "app" / suffix.strip("."))]
        sys.modules[name] = module
    sys.modules[namespace + ".utils.logger"].get_logger = logging.getLogger
    return importlib.import_module(namespace + ".services.v2_engine")


engine = _offline_engine()
build_v2_world = engine.build_v2_world
run_v2_quant_stage = engine.run_v2_quant_stage
run_v2_agent_simulation = engine.run_v2_agent_simulation
run_economic_models = engine.econ_models.run_economic_models


def scenario(metric, plans=None, *, scope="personal", raw=None, **slots):
    inputs = dict(event="I put $5,000 & 15 hrs/wk into a side business",
                  target="Micro-SaaS vs templates vs SMB custom", metric=metric)
    inputs.update(slots)
    if plans is not None:
        inputs["plans"] = plans
    world = build_v2_world("If " + inputs["event"] + ", predict " + inputs["target"], scope, inputs,
                           time_horizon="12m", llm_fn=lambda *_: json.dumps(raw or {}))
    result = run_v2_quant_stage(world, ["io", "cge", "mc"])
    return world, result


def option(label, gross, cost, risk=0.0):
    return dict(label=label, base_return=gross, cost=cost, risk=risk, conversion=.2, currency="USD")


@pytest.mark.parametrize(("target", "event"), [
    ("Micro-SaaS vs templates vs SMB custom", "I put $5,000 & 15 hrs/wk into a side business"),
    ("Micro-SaaS、模板与 SMB 定制", "我拿出 $5,000 每周兼职 15h 做副业"),
])
def test_a44bf8a0_missing_parameters_are_not_invented(target, event):
    world, res = scenario("胜率对比", target=target, event=event, raw=dict(
        shock_magnitude=-.26, primary_metric_en="Change in survival",
        plans=[option("Micro-SaaS", 123, 0), option("Channel", 89, 5)]))
    assert len(world["plans"]) == 3
    assert all({"id", "label"} <= set(plan) <= {"id", "label", "label_zh", "label_en"} for plan in world["plans"])
    assert world["constraints"] == dict(weekly_hours=15, total_hours=780, currency="USD", budget=5000)
    assert res["metric"]["status"] == res["metric"]["tier"] == "conditional"
    assert res["metric"]["requested_kind"] == "rank_probability"
    assert res["metric"]["kind"] == "range"
    assert res["headline_num"] is None and res["headline_formatted"] == "$42–417"
    for lang, details in res["scenario"].items():
        assert details["sources"] == res["used_anchor_ids"] == [] and len(details["cases"]) == 3
        assert "$209" in details["cases"][1]
        assert "780" in str(details["workings"]) and "123" not in str(details)
        assert all(name not in str(details) for name in ("Upwork", "Notion", "Wave Pro"))
    assert res["models_used"] == res["bars_numeric"] == res["sensitivity_grid"] == []


def test_conditionals_respond_to_budget_time_and_currency():
    _, result = scenario("win rate", event="I put $2,400 into a side business")
    assert result["headline_formatted"] == "$20–200"
    assert "$100" in result["scenario"]["en"]["cases"][1]
    _, yuan = scenario("胜率", event="拿出预算6000元做副业", target="直播还是开店")
    assert yuan["headline_formatted"] == "¥50–500"
    assert yuan["scenario"]["zh"]["sources"] == []
    assert "美元" not in str(yuan["scenario"])
    _, no = scenario("win rate", event="I invest $5,000 in shares", target="A vs B")
    assert no["metric"]["tier"] == "qualitative" and not no["headline_formatted"]


def test_partial_plans_do_not_overwrite_actual_spending():
    _, result = scenario("win rate", [dict(label="A", cost=500), dict(label="B")])
    assert result["metric"]["tier"] == "qualitative"
    assert "scenario" not in result


def _price(plan, sid="S1", **overrides):
    row = dict(id=sid, verified=True, eligible=True, role="unit_price",
               value=24, unit="USD/item", plan_id=plan["id"],
               source="https://example.org/offer/" + sid, title="Reference offer")
    row.update(overrides)
    return row


def test_quoted_options_are_dynamic_partial_and_order_independent():
    world, _ = scenario("win rate", target="Teapots vs pottery class vs repairs")
    a, b, c = world["plans"]
    anchors = [_price(c, "S3", value=100, unit="USD/project"), _price(a),
               _price(b, "S2", value=1, unit="CNY/item")]
    world["baseline_anchors"] = dict(status="ok", anchors=anchors)
    result = run_v2_quant_stage(world)
    assert result["used_anchor_ids"] == ["S1", "S3"]
    for lang, detail in result["scenario"].items():
        assert len(detail["sources"]) == 2
        for case in detail["cases"]:
            assert "Teapots [S1]" in case and "repairs [S3]" in case and "pottery" not in case
        assert all(x in detail["cases"][1] for x in ("105 ", "$20", "25 ", "$0"))
        assert "$24/item" in detail["article"] and "$100/project" in detail["article"]
        assert "CNY" not in str(detail)
    world["plans"].reverse()
    anchors.reverse()
    assert result["scenario"] == run_v2_quant_stage(world)["scenario"]


@pytest.mark.parametrize("changes", [
    dict(verified=False), dict(eligible=False), dict(plan_id="different"), dict(role="context"),
    dict(unit="orders/day"), dict(unit="USD"), dict(value=0), dict(value=-10), dict(value=float("inf")),
    dict(source="javascript:alert(1)"), dict(id="S1 attack"), dict(value=True),
])
def test_ignore_unusable_price_anchors(changes):
    world, original = scenario("win rate")
    world["baseline_anchors"] = dict(status="ok", anchors=[_price(world["plans"][0], **changes)])
    assert run_v2_quant_stage(world) == original


@pytest.mark.parametrize("status", ["empty", "unverified", "disabled", "unavailable"])
def test_skip_stale_observations_when_retrieval_did_not_succeed(status):
    world, original = scenario("win rate")
    world["baseline_anchors"] = dict(status=status, anchors=[_price(world["plans"][0])])
    assert run_v2_quant_stage(world) == original


def test_duplicate_ids_and_zero_hours_reject_unjustified_volume():
    world, _ = scenario("win rate")
    a, b, c = world["plans"]
    world["constraints"].update(weekly_hours=0, total_hours=0)
    world["baseline_anchors"] = dict(status="ok", anchors=[
        _price(a), _price(b), _price(c, "S2", value=52, unit="USD/hour"),
    ])
    result = run_v2_quant_stage(world)
    assert result["used_anchor_ids"] == []  # Legacy hourly row has no seller checks.
    assert "billable hours" not in result["scenario"]["en"]["cases"][0]


def test_hours_and_catchup_follow_budget_and_window():
    _, q = scenario("win rate", event="I put $1,560 and 10 hrs/wk into a side business", target="Baking vs Tutoring")
    data = q["scenario"]["en"]
    assert "$3 per delivery hour" in data["decision"] and "$87 per month" in data["decision"]
    assert "$3" in data["article"] and "260 hours" in str(data["workings"])


def test_same_plan_different_products_are_alternatives_not_an_average():
    world, _ = scenario("win rate", target="Books vs Prints")
    a = world["plans"][0]
    world["baseline_anchors"] = dict(status="ok", anchors=[
        _price(a, "S3", value=10, check="single", peer_ids=["S3"]),
        _price(a, "S2", value=50, check="single", peer_ids=["S2"])])
    q = run_v2_quant_stage(world)
    assert q["used_anchor_ids"] == ["S2", "S3"]
    assert "250 items" in q["scenario"]["en"]["article"] and "50 items" in q["scenario"]["en"]["article"]
    assert "$30/item" not in q["scenario"]["en"]["article"]


def test_trial_price_to_capacity_and_cached_annual_contract():
    w, _ = scenario("win rate", target="Classes vs Kits", event="I put $1,560 and 10 hrs/wk into a side business")
    a, b = w["plans"]
    w["baseline_anchors"] = dict(status="ok", anchors=[
        _price(a, "S1", value=30, unit="USD/month", scope_zh="按年计费"),
        _price(b, "S2", value=15)])
    q = run_v2_quant_stage(w)
    assert q["used_anchor_ids"] == ["S2"]
    text = " ".join(q["scenario"]["en"]["workings"])
    assert "52 items" in text and "5 hours" in text and "$195" in text
    assert "No matched price for Classes" in text


def test_non_delivery_workload_preserves_total_contribution_rule():
    _, q = scenario("岗位存活率", scope="world", target="维修工", event="平台新增维修工，订单竞争增加")
    zh = q["scenario"]["zh"]
    assert "单笔贡献持平" in zh["stop"] and "总贡献低于固定支出" in zh["stop"]
    assert "4.8%" in str(zh["workings"]) and "骑手" not in zh["article"]


def test_one_matching_yuan_quote_keeps_its_original_currency():
    world, _ = scenario("净收益", event="预算6000元做副业", target="家庭烘焙还是教练课程")
    world["baseline_anchors"] = dict(status="ok", anchors=[
        _price(world["plans"][0], unit="CNY/item", value=38.5),
        _price(world["plans"][1], "S2", unit="USD/hour"),
    ])
    result = run_v2_quant_stage(world)
    assert result["used_anchor_ids"] == ["S1"]
    assert "家庭烘焙 [S1] 需 78 件，净额 ¥3" in result["scenario"]["zh"]["cases"][1]
    assert "$" not in str(result["scenario"])


def test_taxi_slots_keep_original_question_and_prioritize_local_inputs():
    _, result = scenario("12 个月存活率", scope="world", target="外卖骑手与出租车司机",
                         event="一线城市出租车一夜全换 Robotaxi", daily_orders=30000, active_riders=1500)
    assert result["metric"]["tier"] == "conditional" and result["metric"]["requested_zh"] == "12 个月存活率"
    assert result["headline_num"] is None and result["headline_formatted"] == "4.8–16.7%"
    assert "3,000" in result["scenario"]["zh"]["cases"][1]
    assert not result["scenario"]["en"]["sources"]


def test_339e2199_preserve_cohorts_no_false_survival_rate():
    raw = dict(cohorts=[dict(name=f"Group {i}", weight=w) for i, w in enumerate([.35, .40, .15, .10])])
    world, res = scenario("Percentage change in survival rate", scope="world", raw=raw,
                          target="drivers and riders", event="Robotaxi overnight replacement")
    assert not world["plans"]
    assert [c["w"] for c in world["cohorts"]] == ["35%", "40%", "15%", "10%"]
    assert res["metric"]["target"] == "survival" and res["headline_num"] is None


def test_order_and_sensitivity_baseline():
    plans = [option("A", 120, 40, .4), option("B", 50, 30, .4), option("C", 80, 70, .5)]
    w, a = scenario("Probability of ranking first by net return", plans)
    _, b = scenario("净收益排名第一的概率", plans[::-1])
    assert a["plan_comparison"] == b["plan_comparison"]
    assert a["metric"]["tier"] == "direct" and "scenario" not in a
    assert set(p["id"] for p in w["plans"]) == set(b["id"] for b in a["bars_numeric"])
    assert a["models_used"] == ["mc"]
    assert sum(p["rank_prob"] for p in a["plan_comparison"]) == pytest.approx(1)
    assert a["sensitivity_grid"][0]["headline_num"] == a["headline_num"]
    assert a["sensitivity_grid"][0]["formatted_val"] == a["headline_formatted"]
    assert a["sensitivity_grid"][-1]["headline_num"] < a["headline_num"]


@pytest.mark.parametrize("metric", ["累计正现金流概率", "净收益排名第一的概率"])
def test_sensitivity_compares_candidates_from_same_draws(metric):
    plans = [option("a", 650, 500, .15), option("b", 490, 500, .15), option("c", 400, 500, .15)]
    _, baseline = scenario(metric, plans)
    assert not baseline["sensitivity_grid"][0]["overtaken"]
    end = baseline["sensitivity_grid"][-1]
    _, changed = scenario(metric, [dict(plans[0], cost=1000), *plans[1:]])
    assert end["overtaken"]
    assert end["values_by_plan"] == {b["id"]: b["raw_num"] for b in changed["bars_numeric"]}
    assert changed["headline_formatted"] in end["note_zh"]
    assert end["formatted_val"] in end["note_en"]


# A cross-domain matrix guards against interpreting a number in the event
# (e.g. a tax change) as the requested result. No missing input is fabricated.
@pytest.mark.parametrize("event,subject", [
    ("出租车一夜被无人车替代", "转岗司机"),
    ("对进口零件加征15%关税", "汽车制造商"),
    ("本地影院改为订阅制", "独立影院"),
    ("开放远程教学", "职业培训机构"),
    ("拨款500万元建设社区球场", "社区体育俱乐部"),
    ("限制短租房源", "家庭旅馆"),
    ("推出AI伴侣", "婚恋平台"),
    ("The platform doubles its API price", "Software vendors"),
    ("Annual drought insurance costs rise 40%", "Coffee farms"),
    ("The port closes for 90 days", "Regional freight companies"),
])
@pytest.mark.parametrize("metric,kind", [
    ("存活率", "probability"), ("达标概率", "probability"),
    ("年收入（美元）", "amount"), ("回本时间", "duration"),
    ("用户评分", "score"), ("output change", "change_pct"),
    ("price change", "change_pct"), ("positive cumulative cash flow probability", "probability"),
    ("How will participants adapt?", "qualitative"), ("人群行为如何演变", "qualitative"),
])
def test_cross_domain_no_unearned_numbers(event, subject, metric, kind):
    inputs = dict(event=event, target=subject, metric=metric)
    world = build_v2_world(f"{event} · {subject} · {metric}", "world", inputs,
                           time_horizon="12m", llm_fn=lambda *_: '{"shock_magnitude": -0.26}')
    result = run_v2_quant_stage(world)
    assert result["metric"]["kind"] == kind
    assert result["metric"]["status"] == "insufficient"
    assert result["headline_num"] is None
    assert not result["bars_numeric"] and not result["sensitivity_grid"]


@pytest.mark.parametrize(("gross", "cost", "probability"), [(0, 50, 0), (0, 0, 0), (50, 0, 100)])
def test_ranking_is_distinct_from_positive_cashflow(gross, cost, probability):
    plans = [option(name, gross, cost) for name in ("A", "B", "C")]
    _, rank = scenario("win rate", plans)
    _, positive = scenario("Probability of positive cumulative cash flow", plans)
    assert rank["mc"]["winning_plan"] is None
    assert len(rank["headline_ids"]) == 3
    assert all(r["rank_prob"] == pytest.approx(1/3) for r in rank["plan_comparison"])
    assert all(b["raw_num"] == probability for b in positive["bars_numeric"])


def test_net_currency_payback_and_monthly_distinctions():
    plans = [option("A", 100, 0), option("B", 0, 40)]
    _, net = scenario("累计净现金流", plans)
    assert net["headline_formatted"] == "$100"
    assert [b["val"] for b in net["bars_numeric"]] == ["$100", "-$40"]
    for p in plans:
        p["monthly_cashflows"] = [-100] + [25] * 11
    _, payback = scenario("多久回本", plans)
    assert payback["headline_formatted"] == "5 mo"
    _, monthly = scenario("第12个月单月正现金流概率", plans)
    assert monthly["headline_num"] is None
    plans[0]["currency"] = "CNY"
    _, mixed = scenario("累计净现金流", plans)
    assert mixed["headline_num"] is None


@pytest.mark.parametrize("metric", ["胜率变化", "正现金流概率提升多少个百分点", "Change in win rate",
                                    "monthly net cash flow", "每月净收益", "Monthly positive cash flow probability",
                                    "月度胜率", "净收益提高", "decrease in net return"])
def test_totals_do_not_answer_deltas_or_monthly_questions(metric):
    _, result = scenario(metric, [option("A", 100, 0), option("B", 0, 40)])
    assert result["metric"]["status"] == "insufficient"
    assert result["headline_num"] is None


@pytest.mark.parametrize(("question", "kind"), [
    ("How will marriage change?", "qualitative"), ("How many months?", "duration"),
    ("用户评分", "score"), ("美元价格", "amount"), ("达标概率", "probability"),
])
def test_no_macro_fallback_for_unrelated_outcomes(question, kind):
    result = run_economic_models(dict(primary_metric_label=question, shock_magnitude=-.25, shock_unit="%"))
    assert result["metric"]["kind"] == kind
    assert result["models_used"] == [] and result["headline_formatted"] == ""


def test_explicit_macro_target_and_zero_shock():
    sectors = [dict(name=n, weight=.5, exposure=e, elasticity=1, adaptation_speed=.5)
               for n, e in [("transport", -.7), ("energy", .5)]]
    result = run_economic_models(dict(sectors=sectors, target="transport", primary_metric_label="output change",
                                      shock_magnitude=0, shock_unit="%"))
    assert result["headline_num"] == 0 and result["bars_numeric"][0]["label"] == "transport"


def test_nonfinancial_win_rate_avoids_money_ranking():
    _, result = scenario("win rate", event="Tennis final", target="A vs B")
    assert result["metric"]["target"] == "event"
    assert "net return" not in result["metric"]["label_en"]


def test_agent_discussion_has_no_invented_round_numbers(tmp_path):
    world, res = scenario("累计正现金流概率", [option("A", 50, 45), option("B", 40, 65)])
    prompts = []

    def fake(system, user):
        prompts.append(user)
        return json.dumps(dict(actions=[dict(agent_id=0, content_zh="我认为这个变化将达到-26%，应该验证。",
                                              content_en="This outcome should be -26% according to my estimate.")]))

    run_v2_agent_simulation(tmp_path, world["question"], "personal", world, res,
                            agent_count=12, max_rounds=2, llm_fn=fake)
    assert all("positive_prob" in p and "pressure index" not in p for p in prompts)
    actions = (tmp_path / "04e_actions.jsonl").read_text("utf8")
    assert "-26%" not in actions and "压力指数" not in actions
