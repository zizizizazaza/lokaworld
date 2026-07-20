"""Org-panel tests: per-department analysis + synthesis (mock LLM)."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "services"))
import org_panel as op       # noqa: E402
import org_builder as ob     # noqa: E402
import population_models as pm  # noqa: E402


def _mock(system, user):
    if "各部门分析" in user:                       # synthesis call
        return ('{"cross_cutting":"跨部门存在权衡",'
                '"headline":{"summary":"总体积极但有争议","net_assessment":"positive","confidence":0.7},'
                '"prediction":{"direction":"positive","point_estimate":null,"ci_80":null,'
                '"confidence":0.7,"rationale":"综合判断"}}')
    return ('{"perspective":"本部门立场","impacts":[{"aspect":"经济","direction":"正",'
            '"magnitude":"约2200亿美元","rationale":"大规模投资"}],"risks":["赛后利用"],'
            '"assessment":"总体利大于弊","confidence":0.6}')


def test_analyze_department_parses():
    node = pm.OrgNode(node_id="mof", level=1, kind="ministry", name="财政部",
                      mandate="财政预算与投资")
    d = op.analyze_department(node, "办世界杯", _mock)
    assert d["department"] == "财政部" and d["mandate"] == "财政预算与投资"
    assert d["impacts"][0]["direction"] == "正" and d["confidence"] == 0.6


def test_run_org_panel_government_end_to_end():
    tree = ob.build_org_tree(pm.Angle.GOVERNMENT)     # 7 ministries + root
    report = op.run_org_panel("卡塔尔举办2022世界杯的影响", tree,
                              angle="government", complete_fn=_mock)
    assert len(report["dimensions"]) == 11            # 7 ministries + 4 sub-bureaus (root excluded)
    assert all(dim["perspective"] for dim in report["dimensions"])
    assert report["headline"]["net_assessment"] == "positive"
    assert report["prediction"]["confidence"] == 0.7
    assert report["cross_cutting"]


def test_synthesis_fallback_when_llm_empty():
    tree = ob.build_org_tree(pm.Angle.GOVERNMENT)
    # synth returns garbage → net_assessment falls back to impact-direction tally
    def half_mock(system, user):
        if "各部门分析" in user:
            return "not json"
        return '{"perspective":"p","impacts":[{"aspect":"x","direction":"正"}],"confidence":0.5}'
    report = op.run_org_panel("话题", tree, angle="government", complete_fn=half_mock)
    assert report["headline"]["net_assessment"] == "positive"   # all 正 → positive


def test_no_departments_returns_empty_dimensions():
    tree = pm.OrgTree(tree_id="t", angle=pm.Angle.GOVERNMENT,
                      nodes=[pm.OrgNode(node_id="root", level=0, kind="angle_root", name="政府")])
    report = op.run_org_panel("x", tree, angle="government", complete_fn=_mock)
    assert report["dimensions"] == []


# ── shared facts + cross-department hearing (new) ──────────────────────────

def test_facts_injected_into_department_prompt():
    node = pm.OrgNode(node_id="mof", level=1, kind="ministry", name="财政部",
                      mandate="财政预算与投资")
    seen = []
    def spy(system, user):
        seen.append(user)
        return _mock(system, user)
    op.analyze_department(node, "办世界杯", spy, facts="- 酒店房间约3万间（官方）")
    assert any("共享输入事实" in u and "酒店房间约3万间" in u for u in seen)


def test_run_org_panel_carries_fact_sheet():
    tree = ob.build_org_tree(pm.Angle.GOVERNMENT)
    report = op.run_org_panel("话题", tree, angle="government", complete_fn=_mock,
                              facts="- 基准事实X（来源Y）")
    assert report["fact_sheet"] == "- 基准事实X（来源Y）"


def test_hearing_round_revises_only_conflicted():
    analyses = [
        {"department": "A", "perspective": "看多", "assessment": "利大于弊",
         "impacts": [{"aspect": "x", "direction": "正"}], "risks": [], "confidence": 0.8},
        {"department": "B", "perspective": "看空", "assessment": "弊大于利",
         "impacts": [{"aspect": "y", "direction": "负"}], "risks": [], "confidence": 0.7},
        {"department": "C", "perspective": "看多", "assessment": "同样利大于弊",
         "impacts": [{"aspect": "z", "direction": "正"}], "risks": [], "confidence": 0.6},
    ]
    calls = []
    def revise_mock(system, user):
        calls.append(user)
        return ('{"perspective":"修订后立场","impacts":[{"aspect":"x","direction":"正"}],'
                '"risks":[],"assessment":"听证后修订","confidence":0.65,'
                '"revision_note":"对方数据说服了我一部分"}')
    events = []
    out = op.hearing_round("话题", analyses, revise_mock, progress_cb=events.append)
    assert len(out) == 3
    assert all(o.get("revised") for o in out)            # every dept had a conflicting peer
    assert all("冲突方分析" in u for u in calls)
    assert all(e["type"] == "hearing" for e in events) and len(events) == 3
    assert out[0]["revision_note"] == "对方数据说服了我一部分"


def test_hearing_skipped_when_unanimous():
    analyses = [
        {"department": "A", "impacts": [{"aspect": "x", "direction": "正"}], "confidence": 0.8},
        {"department": "B", "impacts": [{"aspect": "y", "direction": "正"}], "confidence": 0.7},
    ]
    def boom(system, user):
        raise AssertionError("no LLM call expected when all departments agree")
    out = op.hearing_round("话题", analyses, boom)
    assert out == analyses


def test_market_angle_template_loads():
    tree = ob.build_org_tree(pm.Angle.MARKET)
    names = {n.name for n in tree.nodes}
    assert "机构投委会" in names and "散户与舆情" in names
    assert pm.Angle.MARKET.is_organization is True


def test_en_run_uses_english_department_names():
    tree = ob.build_org_tree(pm.Angle.GOVERNMENT)
    mof = next(n for n in tree.nodes if n.node_id == "mof")
    d = op.analyze_department(mof, "topic", _mock, lang="en")
    assert d["department"] == "Ministry of Finance"
    assert "fiscal budget" in d["mandate"]
    # zh runs keep the Chinese name
    d_zh = op.analyze_department(mof, "话题", _mock, lang="zh")
    assert d_zh["department"] == "财政部"


def test_hearing_ignores_mixed_vs_positive():
    # mixed vs positive is NOT a conflict — without a strict positive/negative
    # split the hearing must not fire at all (no second pass, no consensus drift)
    analyses = [
        {"department": "A", "impacts": [{"aspect": "x", "direction": "正"}], "confidence": 0.8},
        {"department": "B", "impacts": [{"aspect": "y", "direction": "正"},
                                          {"aspect": "z", "direction": "负"}], "confidence": 0.7},  # mixed
    ]
    def boom(system, user):
        raise AssertionError("no hearing expected without strict pos-vs-neg opposition")
    assert op.hearing_round("话题", analyses, boom) == analyses


def test_hearing_revised_flag_requires_actual_change():
    analyses = [
        {"department": "A", "perspective": "看多", "assessment": "利大于弊",
         "impacts": [{"aspect": "x", "direction": "正"}], "risks": [], "confidence": 0.8},
        {"department": "B", "perspective": "看空", "assessment": "弊大于利",
         "impacts": [{"aspect": "y", "direction": "负"}], "risks": [], "confidence": 0.7},
    ]
    def hold_mock(system, user):
        # each department re-states its ORIGINAL position (holds its ground)
        prior = "看多" if "看多" in user.split("冲突方分析")[0] else "看空"
        assess = "利大于弊" if prior == "看多" else "弊大于利"
        return ('{"perspective":"' + prior + '","impacts":[],"risks":[],'
                '"assessment":"' + assess + '","confidence":0.8,'
                '"revision_note":"对方论据不足，维持原判"}')
    out = op.hearing_round("话题", analyses, hold_mock)
    assert all(not o.get("revised") for o in out)          # held ≠ revised
    assert all(o.get("revision_note") for o in out)        # but the note is kept
