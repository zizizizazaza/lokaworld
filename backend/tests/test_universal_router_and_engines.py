"""End-to-end tests for the unified semantic router, synthetic survey engine,
and multi-round interactive sandbox engine (game / market / network)."""

import json
import re
import sys
from pathlib import Path

PERSONAL_DIR = Path(__file__).resolve().parents[1] / "app" / "services" / "personal"
if str(PERSONAL_DIR) not in sys.path:
    sys.path.insert(0, str(PERSONAL_DIR))

import decision_model as dm
import pipeline_v2 as p2
import report_v2 as rv
import router as rt
import experiment_engine as ee


def _assert_canonical_record(record):
    assert record["record_version"] == 2
    actors = {a["id"]: a for a in record["roster"]}
    assert len(actors) == len(record["roster"])
    assert all({"id", "name", "type", "role", "group", "record_profile"} <= a.keys() for a in actors.values())
    storylines = {s["key"] for s in record["storylines"]}
    actions = {a["id"]: a for a in record["actions"]}
    assert len(actions) == len(record["actions"])
    for action in actions.values():
        assert action["agent_id"] in actors and action["scenario_id"] in storylines
        if action["action_type"] == "CREATE_COMMENT":
            parent = actions[action["reply_to"]]
            assert parent["action_type"] == "CREATE_POST"
            assert parent["scenario_id"] == action["scenario_id"]


def test_router_heuristic_covers_all_modes():
    assert rt.route_question("我38岁创业失败4次，手头4万存款，有15万年薪offer，继续创业还是打工？")["mode"] == "personal"

    r_survey = rt.route_question("按一线城市人口结构生成500个虚拟用户，测他们对一款299元AI硬件的购买意愿、最高愿付价格和最大顾虑")
    assert r_survey["mode"] == "survey"

    r_game = rt.route_question("模拟两家外卖平台打补贴价格战，每轮各自决定降价或观望，10轮后市场份额和利润怎么变？")
    assert r_game["mode"] == "sandbox"
    assert r_game["submode"] == "game"

    r_market = rt.route_question("模拟高峰期500辆网约车和2000名乘客动态加价撮合与排队拥堵，跑8轮看成交价变化")
    assert r_market["mode"] == "sandbox"
    assert r_market["submode"] == "market"

    r_net = rt.route_question("模拟一条公关危机在1000人社交网络里由KOL转发扩散，7天后触达率和负面情绪如何变化？")
    assert r_net["mode"] == "sandbox"
    assert r_net["submode"] == "network"

    # Explicit force_mode override
    forced = rt.route_question("我38岁创业还是打工", force_mode="survey")
    assert forced["mode"] == "survey"
    assert forced["source"] == "forced"


def test_router_llm_semantic_classification():
    def fake_llm(sys_p: str, user_p: str) -> str:
        return json.dumps({
            "mode": "sandbox",
            "submode": "game",
            "confidence": 0.94,
            "reason": "两方企业多轮互动降价与份额博弈",
        }, ensure_ascii=False)

    res = rt.route_question("A和B两家咖啡连锁互相卷9块9优惠券，半年后谁先撑不住？", complete_fn=fake_llm)
    assert res["mode"] == "sandbox"
    assert res["submode"] == "game"
    assert res["source"] == "llm"


def test_survey_engine_end_to_end():
    q = "按一线城市人口结构生成120个虚拟用户，测他们对一款299元AI随身录音硬件的购买意愿、最高愿付价格和最大顾虑"
    intake = p2.resolve_intake(q, card=None, complete_fn=None)
    assert intake["template"] == "survey"
    assert intake["survey"]["sample_size"] == 120
    assert intake["survey"]["base_price"] == 299.0

    # User edits sample_size on intake card -> preserved through normalize_card
    intake["inputs"][0]["value"] = 100
    intake2 = dm.normalize_card(intake, q)
    assert intake2["survey"]["sample_size"] == 100

    info = p2.build_inputs(q, intake2, world={})
    assert info["template"] == "survey"
    assert len(info["plan"]["respondents"]) == 100

    progress = []
    rec = p2.run_agent_layer(q, intake2, {}, info, complete_fn=None, emit=lambda k, d: progress.append((k, d)))
    _assert_canonical_record(rec)
    assert len(rec["roster"]) == 100
    assert len(rec["responses"]) == 100
    assert any(k == "round_progress" for k, _ in progress)

    res = p2.run_any_engine(intake2, info, eval_rec=rec)
    assert res["template"] == "survey"
    assert res["overall"]["n"] == 100
    assert 0.0 <= res["overall"]["intent_rate"] <= 1.0
    assert len(res["price_curve"]) >= 4
    assert res["optimal_price"] is not None
    alternate = rec["scenario_responses"]["comparison"]
    assert [a["id"] for a in rec["responses"]] == [a["id"] for a in alternate]
    baseline, comparison = rec["storylines"]
    assert comparison["parent"] == baseline["key"]
    assert comparison["price"] != baseline["price"]
    base_scores = [a["intent"] for a in rec["responses"]]
    alternate_scores = [a["intent"] for a in alternate]
    assert base_scores != alternate_scores
    if comparison["price"] < baseline["price"]:
        assert all(a >= b for a, b in zip(alternate_scores, base_scores))
    else:
        assert all(a <= b for a, b in zip(alternate_scores, base_scores))
    assert res["repetitions"]["count"] == 200
    assert res["scenarios"][0]["metrics"][0]["value"] == res["overall"]["intent_rate"]
    assert all(a["source"] == "rule" for a in rec["actions"])

    rep = rv.build_any_report(q, intake2, {}, info, rec, res, complete_fn=None)
    md = rep["markdown"]
    assert "[[exhibit]]" in md
    assert "## 附录" in md
    assert "价格弹性" in md
    assert "200 次分层重抽样" in md


def test_sandbox_engine_all_three_submodes_end_to_end():
    cases = [
        ("game", "模拟两家外卖平台打补贴价格战，每轮各自决定降价或观望，6轮后份额和利润怎么变？"),
        ("market", "模拟100套房和300名买家竞价拍卖，跑6轮看出清价格和未满足需求"),
        ("network", "模拟一条公关危机在800人社交网络里由KOL转发，6天后触达率和负面情绪如何演化？"),
    ]
    for expected_sub, q in cases:
        intake = p2.resolve_intake(q, card=None, complete_fn=None)
        assert intake["template"] == "sandbox"
        assert intake["sandbox"]["submode"] == expected_sub

        info = p2.build_inputs(q, intake, world={})
        assert info["template"] == "sandbox"

        rec = p2.run_agent_layer(q, intake, {}, info, complete_fn=None)
        _assert_canonical_record(rec)
        assert len(rec["history"]) == intake["sandbox"]["rounds"] + 1

        res = p2.run_any_engine(intake, info, eval_rec=rec)
        assert res["template"] == "sandbox"
        assert res["submode"] == expected_sub
        if expected_sub == "game":
            fork = rec["storylines"][1]
            start = fork["fork_round"]
            alternate = rec["scenario_histories"][fork["key"]]
            assert alternate[:start] == rec["history"][:start]
            actor_id = fork["change"]["actor_id"]
            for entry in alternate[start:]:
                move = next(m for m in entry["moves"] if m["id"] == actor_id)
                assert move["subsidy"] == 0 and move["source"] == "scenario"
            assert alternate[-1]["metrics"] != rec["history"][-1]["metrics"]
            volume = info["plan"]["world_init"]["market_volume"]
            costs = {a["id"]: a["unit_cost"] for a in res["spec"]["actors"]}
            for previous, current in zip(alternate, alternate[1:]):
                for aid, metric in current["metrics"].items():
                    earned = round(volume * metric["share"] * (metric["price"] - metric["subsidy"] - costs[aid]), 1)
                    assert metric["round_profit"] == earned
                    assert metric["cash"] == round(previous["metrics"][aid]["cash"] + earned, 1)
            for story in res["scenarios"]:
                assert all(m["range"]["p10"] <= m["range"]["p90"] for m in story["metrics"] if "range" in m)
            assert res["repetitions"]["count"] == 200
            assert res["scenarios"] == p2.run_any_engine(intake, info, eval_rec=rec)["scenarios"]

        rep = rv.build_any_report(q, intake, {}, info, rec, res, complete_fn=None)
        md = rep["markdown"]
        assert "[[exhibit]]" in md
        assert '"type": "timeseries"' in md
        assert "## 附录" in md


def test_game_replies_keep_their_scenario_and_parent_round():
    q = "Run a price war over 6 rounds between two delivery platforms. Set the challenger subsidy to zero in round 3."
    intake = p2.resolve_intake(q, card=None, complete_fn=None)
    info = p2.build_inputs(q, intake, world={})
    actor_ids = [a["id"] for a in info["plan"]["spec"]["actors"]]

    def strategic_model(system, user):
        return json.dumps({"moves": [
            {"id": actor_id, "action": "subsidize", "subsidy_per_order": 2.5,
             "rationale": "Keep prices competitive.", "reply_to_actor_id": actor_ids[1 - i],
             "reply": "Your last offer makes it harder to hold our share."}
            for i, actor_id in enumerate(actor_ids)
        ]})

    rec = p2.run_agent_layer(q, intake, {}, info, complete_fn=strategic_model)
    _assert_canonical_record(rec)
    actions = {event["id"]: event for event in rec["actions"]}
    replies = [e for e in actions.values() if e["action_type"] == "CREATE_COMMENT"]
    assert {e["scenario_id"] for e in replies} == {"baseline", "subsidy"}
    for event in replies:
        parent = actions[event["reply_to"]]
        assert parent["action_type"] == "CREATE_POST"
        assert event["round_num"] == parent["round_num"] + 1
        assert event["scenario_id"] == parent["scenario_id"]
        assert event["agent_id"] != parent["agent_id"]


def test_experiment_reassigns_the_same_samples_before_debrief():
    q = "Run a controlled 2×2 blind screening experiment on candidate resumes, with 36 subjects and 6 independent evaluators."
    intake = p2.resolve_intake(q, card=None, complete_fn=None)
    assert intake["template"] == "experiment"
    intake["experiment"].update(n_subjects=36, n_evaluators=6, apps_per_subject=3,
                                stage1_quota=3, stage2_quota=1)
    info = p2.build_inputs(q, intake, world={})
    plan = info["plan"]

    def model(system, user):
        if system.startswith("Participants already submitted"):
            return json.dumps([{"reply_to": item["reply_to"], "text": "I weighed that signal differently."}
                               for item in json.loads(user)])
        options = [int(x) for x in re.findall(r"^#(\d+) ", user, flags=re.M)]
        return json.dumps({"stage1": options[:3], "stage2": options[:1], "reason": "I preferred the evidence."})

    rec = p2.run_agent_layer(q, intake, {}, info, complete_fn=model)
    _assert_canonical_record(rec)
    assert len(rec["replicated_screenings"]) == 2
    for replicate in rec["replicated_screenings"]:
        reassigned = ee._reassign_experiment(plan, replicate["seed"])
        assert reassigned["subjects"] == plan["subjects"]
        assert reassigned["evaluators"] != plan["evaluators"]
        for pool, decision in zip(reassigned["evaluators"], replicate["decisions"]):
            assert set(decision["stage2"]) <= set(decision["stage1"]) <= set(pool["applicant_ids"])
    assert any(e["source"] == "ai_debrief" for e in rec["actions"])
    res = p2.run_any_engine(intake, info, eval_rec=rec)
    assert res["repetitions"]["count"] == 3 and len(res["scenarios"]) == len(res["cells"])
    for scenario in res["scenarios"]:
        assert all(len(m["reruns"]) == 2 for m in scenario["metrics"])
    assert res["totals"]["applications"] == 36 * 3
    md = rv.build_any_report(q, intake, {}, info, rec, res)["markdown"]
    assert "3 independent assignment runs" in md


def test_price_survey_uses_requested_prices_and_product_experiment_uses_requested_roles():
    question = "调查120个虚拟用户对会议助手定价 ¥199 和 ¥149 的购买意愿"
    survey = p2.resolve_intake(question, complete_fn=None)
    assert survey["survey"]["base_price"] == 199
    assert survey["survey"]["comparison_price"] == 149

    question = "Compare thumbnails in a controlled shopping experiment."
    intake = ee.analyze_experiment(question, complete_fn=lambda *_: json.dumps({
        "domain": "product_choice",
        "subject_role": "Product listing",
        "evaluator_role": "Online shopper",
        "baseline_profile": "The same coffee maker listing",
        "n_subjects": 20,
        "n_evaluators": 5,
        "factors": [{"id": "thumbnail", "label": "Thumbnail", "levels": [
            {"id": "studio", "label": "Studio photo", "cue": "Product photographed on a white background"},
            {"id": "lifestyle", "label": "Lifestyle photo", "cue": "Product shown on a kitchen counter"},
        ]}],
    }))
    plan = ee.build_experiment_plan(question, intake)
    assert {e["persona"] for e in plan["evaluators"]} == {"Online shopper"}
    assert all("The same coffee maker listing" in s["card_line"] for s in plan["subjects"])


def test_report_model_can_select_facts_but_cannot_rewrite_them():
    prompts = []

    def fake_writer(sys_p: str, user_p: str) -> str:
        prompts.append(json.loads(user_p.split("\n\n")[-1]))
        return json.dumps({
            "highlight_ids": ["1", "不存在的证据"],
            "sec1_prose": "停补贴意味着维持原价并继续补贴2元。",
            "sec4_prose": "有人说过「这条原话是编造的」。",
        }, ensure_ascii=False)

    q = "模拟两家外卖平台打补贴价格战，每轮各自决定降价或观望，6轮后份额和利润怎么变？"
    intake = p2.resolve_intake(q, card=None, complete_fn=None)
    info = p2.build_inputs(q, intake, world={})
    rec = p2.run_agent_layer(q, intake, {}, info, complete_fn=None)
    res = p2.run_any_engine(intake, info, eval_rec=rec)
    rep = rv.build_any_report(q, intake, {}, info, rec, res, complete_fn=fake_writer)
    md = rep["markdown"]
    assert len(prompts) == 1
    assert prompts[0]["comparisons"]["1"]["scenario"] == res["scenarios"][1]["label"]
    assert prompts[0]["repetitions"] == res["repetitions"]
    assert res["scenarios"][1]["label"] in md
    assert "每个分支 200 次重复结算" in md
    assert "原策略情景中记录的角色出招理由" in md
    assert "继续补贴2元" not in md and "这条原话是编造的" not in md


def test_experiment_ranks_each_stage_separately_and_keeps_ties():
    rows = [{"label": "白底图", "applications": 54, "stage1_rate": 1 / 6, "stage2_rate": 4 / 54},
            {"label": "场景图", "applications": 54, "stage1_rate": 1 / 6, "stage2_rate": 2 / 54}]
    assert ee._stage_ranking(rows, 1, True) == "白底图、场景图的比率均为 16.67%，并列。"
    assert ee._stage_ranking(rows, 2, True) == "最高组为 白底图（7.41%），最低组为 场景图（3.70%）。"


def test_sandbox_rosters_expose_rich_kol_buyer_and_cohort_nodes():
    cases = [
        ("network", "模拟一条消费品公关危机在1000人社交网络里由20个核心KOL转发扩散，6天后触达率和负面情绪如何演化？", "kol:", "node:"),
        ("market", "模拟100套房和200名买家竞价拍卖，跑6轮看出清价格和未满足需求", "buyer:", None),
        ("game", "模拟两家外卖平台打补贴价格战，每轮各自决定降价或观望，6轮后份额和利润怎么变？", "cohort:", None),
    ]
    for sub, q, expected_prefix, extra_prefix in cases:
        intake = p2.resolve_intake(q, card=None, complete_fn=None)
        assert intake["sandbox"]["submode"] == sub
        info = p2.build_inputs(q, intake, world={})
        rec = p2.run_agent_layer(q, intake, {}, info, complete_fn=None)
        roster = rec["roster"]
        assert len(roster) >= 8, f"{sub} should expose rich nodes beyond bare strategic actors"
        assert all(m.get("group") for m in roster), f"{sub} every participant needs a group for role filter"
        assert all(m.get("type") != "Sandbox participant" for m in roster)
        core = [m for m in roster if m["id"].startswith("sandbox:")]
        assert core and all(m["record_profile"].get("is_core") is True for m in core)
        assert any(m["id"].startswith(expected_prefix) for m in roster)
        if extra_prefix:
            assert any(m["id"].startswith(extra_prefix) for m in roster)
        if sub == "network":
            kol_names = [m["name"] for m in roster if m["id"].startswith("kol:")]
            user_nodes = [m for m in roster if m["id"].startswith("node:")]
            assert len(kol_names) == intake["sandbox"]["network_params"]["kol_count"]
            assert len(set(kol_names)) == len(kol_names)
            assert len(kol_names) + len(user_nodes) == intake["sandbox"]["network_params"]["population"]
            assert rec["graph_meta"]["simulated_nodes"] == intake["sandbox"]["network_params"]["population"]
            assert rec["graph_meta"]["total_edges"] > 2000
            assert len(rec["kol_leaderboard"]) >= 5
            assert any(a["agent_id"].startswith("kol:") and a["action_type"] == "CREATE_POST" for a in rec["actions"])
            assert any(a["agent_id"].startswith("node:") and a["action_type"] == "CREATE_COMMENT" for a in rec["actions"])
            res = p2.run_any_engine(intake, info, eval_rec=rec)
            rep = rv.build_any_report(q, intake, {}, info, rec, res, complete_fn=None)
            assert "核心 KOL 节点实测扩散贡献" in rep["markdown"]



