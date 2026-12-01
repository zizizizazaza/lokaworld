"""End-to-end tests for the unified semantic router, synthetic survey engine,
and multi-round interactive sandbox engine (game / market / network)."""

import json
import sys
from pathlib import Path

PERSONAL_DIR = Path(__file__).resolve().parents[1] / "app" / "services" / "personal"
if str(PERSONAL_DIR) not in sys.path:
    sys.path.insert(0, str(PERSONAL_DIR))

import decision_model as dm
import pipeline_v2 as p2
import report_v2 as rv
import router as rt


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
    assert len(rec["responses"]) == 100
    assert any(k == "round_progress" for k, _ in progress)

    res = p2.run_any_engine(intake2, info, eval_rec=rec)
    assert res["template"] == "survey"
    assert res["overall"]["n"] == 100
    assert 0.0 <= res["overall"]["intent_rate"] <= 1.0
    assert len(res["price_curve"]) >= 4
    assert res["optimal_price"] is not None

    rep = rv.build_any_report(q, intake2, {}, info, rec, res, complete_fn=None)
    md = rep["markdown"]
    assert "[[exhibit]]" in md
    assert "## 附录" in md
    assert "价格弹性" in md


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
        assert len(rec["history"]) == intake["sandbox"]["rounds"] + 1

        res = p2.run_any_engine(intake, info, eval_rec=rec)
        assert res["template"] == "sandbox"
        assert res["submode"] == expected_sub

        rep = rv.build_any_report(q, intake, {}, info, rec, res, complete_fn=None)
        md = rep["markdown"]
        assert "[[exhibit]]" in md
        assert '"type": "timeseries"' in md
        assert "## 附录" in md


def test_grounded_narrative_writer_enriches_all_5_sections():
    def fake_writer(sys_p: str, user_p: str) -> str:
        return json.dumps({
            "sec1_prose": "第一段深度结论解读：份额与利润的背离揭示了补贴战的边际收益递减规律。",
            "sec2_prose": "第二章演化分析：前期激进补贴迅速拉升了订单转移速度。",
            "sec3_prose": "第三章终局深读：守住毛利带的一方在现金流安全垫上占据明显优势。",
            "sec4_prose": "第四章摩擦复盘：当现金流承压后，双方均难以维持无限期补贴。",
            "sec5_prose": "- **设定止损线**：在补贴战前明确单单毛利底线。",
        }, ensure_ascii=False)

    q = "模拟两家外卖平台打补贴价格战，每轮各自决定降价或观望，6轮后份额和利润怎么变？"
    intake = p2.resolve_intake(q, card=None, complete_fn=None)
    info = p2.build_inputs(q, intake, world={})
    rec = p2.run_agent_layer(q, intake, {}, info, complete_fn=None)
    res = p2.run_any_engine(intake, info, eval_rec=rec)
    rep = rv.build_any_report(q, intake, {}, info, rec, res, complete_fn=fake_writer)
    md = rep["markdown"]
    assert "第一段深度结论解读" in md
    assert "第二章演化分析" in md
    assert "第三章终局深读" in md
    assert "第四章摩擦复盘" in md
    assert "设定止损线" in md

