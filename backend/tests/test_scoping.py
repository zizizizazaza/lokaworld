"""Unit tests for the scoping service (Phase 1.5)."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "services"))
import scoping as sc  # noqa: E402
import population_models as pm  # noqa: E402


def _analyze_gov(system, user):
    return ('分析如下：{"summary":"碳税政策影响","scale":"large",'
            '"domains":["财政","能源"],"suggested_angle":"government",'
            '"suggested_geo_level":"country","needs_population":true}')


# ── analyze_topic ─────────────────────────────────────────────

def test_analyze_parses_llm():
    a = sc.analyze_topic("对某国征收碳税", analyze_fn=_analyze_gov)
    assert a["suggested_angle"] == "government"
    assert a["scale"] == "large" and "能源" in a["domains"]


def test_analyze_defaults_without_llm():
    a = sc.analyze_topic("任意话题", analyze_fn=lambda s, u: "not json")
    assert a["suggested_angle"] == "population"       # safe fallback
    assert a["summary"] == "任意话题"


def test_resolve_angle():
    assert sc.resolve_angle("government") == pm.Angle.GOVERNMENT
    assert sc.resolve_angle("garbage") == pm.Angle.POPULATION


# ── build_scope ───────────────────────────────────────────────

def test_build_scope_government_has_org_tree():
    scope = sc.build_scope("碳税", pm.Angle.GOVERNMENT, attach_population=True)
    assert scope.requires_org_tree() and scope.org_tree is not None
    assert any(n.name == "财政部" for n in scope.org_tree.nodes)
    assert scope.engine == "both"                     # org default
    assert scope.requires_population()                 # attach_population


def test_build_scope_population_no_org_tree():
    scope = sc.build_scope("大选民调", pm.Angle.POPULATION)
    assert scope.org_tree is None
    assert scope.engine == "survey"
    assert scope.requires_population()


def test_build_scope_org_extend_and_edits():
    def extend(angle, topic, existing):
        return [{"node_id": "tax", "level": 2, "kind": "department",
                 "name": "税政司", "parent_id": "mof"}]
    scope = sc.build_scope("碳税", pm.Angle.GOVERNMENT,
                           org_extend_fn=extend,
                           org_user_edits={"remove": ["moj"]})
    ids = {n.node_id for n in scope.org_tree.nodes}
    assert "tax" in ids and "moj" not in ids


# ── scope_from_topic end-to-end (mock analysis) ───────────────

def test_scope_from_topic_uses_suggested_angle():
    out = sc.scope_from_topic("对某国征收碳税", analyze_fn=_analyze_gov)
    assert out["scope"].angle == pm.Angle.GOVERNMENT
    assert out["scope"].org_tree is not None
    assert out["analysis"]["scale"] == "large"
