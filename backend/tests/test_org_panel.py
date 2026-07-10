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
