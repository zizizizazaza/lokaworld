"""Unit tests for org_builder — template seed / LLM extend / caps / user edits."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "services"))
import org_builder as ob  # noqa: E402
import population_models as pm  # noqa: E402


# ── template seed ─────────────────────────────────────────────

def test_government_template_seed():
    t = ob.build_org_tree(pm.Angle.GOVERNMENT)
    names = {n.name for n in t.nodes}
    assert "政府" in names and "财政部" in names
    assert all(n.source == "template" for n in t.nodes)
    assert t.max_depth() == 2                                  # 部委→局
    assert t.angle == pm.Angle.GOVERNMENT


def test_company_and_institution_templates_load():
    assert any(n.name == "研发" for n in ob.build_org_tree(pm.Angle.COMPANY).nodes)
    assert any(n.name == "理事会" for n in ob.build_org_tree(pm.Angle.INSTITUTION).nodes)


# ── LLM extension ─────────────────────────────────────────────

def test_extend_fn_adds_topic_nodes():
    def extend(angle, topic, existing):
        return [{"node_id": "tax", "level": 2, "kind": "department",
                 "name": "税政司", "parent_id": "mof", "stance_hint": "fiscally cautious"}]
    t = ob.build_org_tree(pm.Angle.GOVERNMENT, topic="carbon tax", extend_fn=extend)
    tax = next(n for n in t.nodes if n.node_id == "tax")
    assert tax.source == "llm" and tax.level == 2 and tax.stance_hint == "fiscally cautious"
    assert t.max_depth() == 2


# ── caps ──────────────────────────────────────────────────────

def test_depth_cap_drops_too_deep_nodes():
    def extend(angle, topic, existing):
        return [{"node_id": "deep", "level": 9, "kind": "team", "name": "太深", "parent_id": "mof"}]
    t = ob.build_org_tree(pm.Angle.GOVERNMENT, extend_fn=extend)
    assert all(n.node_id != "deep" for n in t.nodes)     # level 9 > ORG_MAX_DEPTH


def test_node_count_cap():
    def extend(angle, topic, existing):
        return [{"node_id": f"x{i}", "level": 1, "kind": "department",
                 "name": f"n{i}", "parent_id": "root"} for i in range(200)]
    t = ob.build_org_tree(pm.Angle.GOVERNMENT, extend_fn=extend)
    assert len(t.nodes) <= pm.ORG_MAX_NODES


# ── user edits ────────────────────────────────────────────────

def test_user_edits_add_remove_rename():
    edits = {
        "remove": ["moj"],                       # drop 司法部
        "rename": {"mof": "财政与经济部"},
        "add": [{"node_id": "mine", "level": 1, "kind": "ministry",
                 "name": "自定义部", "parent_id": "root"}],
    }
    t = ob.build_org_tree(pm.Angle.GOVERNMENT, user_edits=edits)
    by_id = {n.node_id: n for n in t.nodes}
    assert "moj" not in by_id
    assert by_id["mof"].name == "财政与经济部"
    assert by_id["mine"].source == "user"


def test_root_cannot_be_removed():
    t = ob.build_org_tree(pm.Angle.GOVERNMENT, user_edits={"remove": ["root"]})
    assert any(n.node_id == "root" for n in t.nodes)


def test_select_relevant_subtree_prunes():
    tree = ob.build_org_tree(pm.Angle.GOVERNMENT)              # root + 7 ministries
    pruned = ob.select_relevant_subtree(
        "碳税", tree, select_fn=lambda scenario, cands: ["mof", "moe"])
    ids = {n.node_id for n in pruned.nodes}
    # relevant ministries + their sub-bureaus + root; unrelated ministries dropped
    assert ids == {"root", "mof", "mof_budget", "mof_tax", "moe", "moe_oil", "moe_power"}
    assert "mofa" not in ids and "cbank" not in ids


def test_select_via_llm_complete_fn():
    tree = ob.build_org_tree(pm.Angle.GOVERNMENT)
    pruned = ob.select_relevant_subtree(
        "外交事件", tree, complete_fn=lambda s, u: '相关部门：["mofa"]')
    assert {n.node_id for n in pruned.nodes} == {"root", "mofa"}


def test_select_empty_keeps_full_tree():
    tree = ob.build_org_tree(pm.Angle.GOVERNMENT)
    pruned = ob.select_relevant_subtree("x", tree, select_fn=lambda s, c: [])
    assert len(pruned.nodes) == len(tree.nodes)                # fallback: no prune-to-empty


def test_orphan_nodes_dropped():
    def extend(angle, topic, existing):
        return [{"node_id": "orphan", "level": 2, "kind": "team",
                 "name": "无父", "parent_id": "does_not_exist"}]
    t = ob.build_org_tree(pm.Angle.GOVERNMENT, extend_fn=extend)
    assert all(n.node_id != "orphan" for n in t.nodes)
