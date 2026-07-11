"""Org-simulation tests: staff generation → per-leaf survey → roll-up (mock LLM)."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "services"))
import org_simulation as osim   # noqa: E402
import org_builder as ob        # noqa: E402
import population_models as pm  # noqa: E402


def _mock(system, user):
    if "下级结论" in user:                                      # head synthesis
        return '{"stance":"支持","rationale":"综合下级后支持","confidence":0.6}'
    if "数组" in user:                                          # staff generation
        return ('[{"role":"处长","seniority":"高","lean":"支持","narrative":"我是甲"},'
                '{"role":"科员","seniority":"中","lean":"中立","narrative":"我是乙"},'
                '{"role":"顾问","seniority":"低","lean":"反对","narrative":"我是丙"}]')
    return '{"choice":"支持","reason":"利大于弊"}'               # stance survey


def test_build_department_staff():
    node = pm.OrgNode(node_id="mof", level=1, kind="ministry", name="财政部",
                      mandate="财政预算")
    staff = osim.build_department_staff(node, 3, _mock)
    assert len(staff) == 3
    assert all(p.org_node_id == "mof" for p in staff)
    # narrative = LLM text + diversity-skeleton traits (seniority × risk), so the
    # survey persona always carries real, stated differences between staff
    assert staff[0].narrative.startswith("我是甲")
    assert "资深" in staff[0].narrative and "保守" in staff[0].narrative
    assert staff[0].narrative[3:] != staff[1].narrative[3:]   # different skeleton cells


def test_staff_fallback_when_llm_empty():
    node = pm.OrgNode(node_id="x", level=1, kind="ministry", name="某部")
    staff = osim.build_department_staff(node, 3, lambda s, u: "no json")
    assert len(staff) == 3                                     # still N generic members
    assert "保守" in staff[0].narrative                        # skeleton applied to fallbacks too


def test_run_org_simulation_rolls_up():
    tree = ob.build_org_tree(pm.Angle.GOVERNMENT)             # 7 ministries
    rep = osim.run_org_simulation("卡塔尔办世界杯", tree, n=3,
                                  angle="government", complete_fn=_mock)
    assert len(rep["departments"]) == 7                       # root's children (ministries)
    d0 = rep["departments"][0]                                # each ministry is a leaf here
    assert d0["n"] == 3 and d0["distribution"]["支持"] == 1.0 and d0["stance"] == "支持"
    assert rep["overall"]["stance"] == "支持"                  # root head synthesis
    assert rep["headline"]["net_assessment"] == "positive"
    assert rep["prediction"]["direction"] == "支持"
    assert rep["n_per_leaf"] == 3
    # 财政部 now has sub-bureaus → it's a synthesis node (per-level synthesis at depth)
    mof = next(d for d in rep["departments"] if d["name"] == "财政部")
    assert mof["kind"] == "synthesis" and len(mof["children"]) == 2 and mof["stance"] == "支持"


def test_progress_cb_emits_events():
    tree = ob.build_org_tree(pm.Angle.GOVERNMENT)
    events = []
    osim.run_org_simulation("话题", tree, n=2, angle="government",
                            complete_fn=_mock, progress_cb=events.append)
    types = [e["type"] for e in events]
    assert types[0] == "start"                       # start first
    assert "leaf" in types and "synthesis" in types  # per-department events streamed
    leaf_ev = next(e for e in events if e["type"] == "leaf")
    assert leaf_ev["name"] and leaf_ev["stance"] == "支持"
