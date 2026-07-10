"""Org-simulation tests: staff generation → per-leaf survey → roll-up (mock LLM)."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "services"))
import org_simulation as osim   # noqa: E402
import org_builder as ob        # noqa: E402
import population_models as pm  # noqa: E402


def _mock(system, user):
    if "各部门分析" in user:                                   # synthesis
        return ('{"cross_cutting":"权衡","headline":{"summary":"总体支持",'
                '"net_assessment":"positive","confidence":0.6},'
                '"prediction":{"direction":"positive","confidence":0.6,"rationale":"r"}}')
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
    assert staff[0].narrative == "我是甲"


def test_staff_fallback_when_llm_empty():
    node = pm.OrgNode(node_id="x", level=1, kind="ministry", name="某部")
    staff = osim.build_department_staff(node, 3, lambda s, u: "no json")
    assert len(staff) == 3                                     # still N generic members


def test_run_org_simulation_rolls_up():
    tree = ob.build_org_tree(pm.Angle.GOVERNMENT)             # 7 ministries
    rep = osim.run_org_simulation("卡塔尔办世界杯", tree, n=3,
                                  angle="government", complete_fn=_mock)
    assert len(rep["departments"]) == 7
    d0 = rep["departments"][0]
    assert d0["n"] == 3 and d0["distribution"]["支持"] == 1.0 and d0["stance"] == "支持"
    assert rep["overall"]["n_total"] == 21                    # 7 depts × 3 staff
    assert rep["overall"]["stance"] == "支持"
    assert rep["headline"]["net_assessment"] == "positive"
    assert rep["prediction"]["confidence"] == 0.6
    assert rep["n_per_leaf"] == 3
