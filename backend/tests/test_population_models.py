"""Unit tests for population_models (Phase 1 schema).

Imports the module in isolation (it only needs pydantic + stdlib), so it runs
without the Flask/camel/Zep app stack.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "services"))
import population_models as pm  # noqa: E402


# ── Angle ─────────────────────────────────────────────────────

def test_angle_org_vs_population():
    assert pm.Angle.POPULATION.is_organization is False
    for a in (pm.Angle.COMPANY, pm.Angle.GOVERNMENT, pm.Angle.INSTITUTION):
        assert a.is_organization is True


# ── GeoScope ──────────────────────────────────────────────────

def _us_geo():
    return pm.GeoScope(
        root_level="country", rollup="electoral",
        units=[
            pm.GeoUnit(geo_id="US", level="country", name="United States"),
            pm.GeoUnit(geo_id="US-CA", level="state", name="California",
                       parent_id="US", electoral_weight=54),
            pm.GeoUnit(geo_id="US-TX", level="state", name="Texas",
                       parent_id="US", electoral_weight=40),
            pm.GeoUnit(geo_id="US-CA-D12", level="district", name="CA-12",
                       parent_id="US-CA"),
        ],
    )


def test_geo_children_and_leaves():
    g = _us_geo()
    assert {u.geo_id for u in g.children_of("US")} == {"US-CA", "US-TX"}
    leaves = {u.geo_id for u in g.leaves()}
    assert leaves == {"US-CA-D12", "US-TX"}     # CA has a child, TX doesn't
    assert g.rollup == "electoral"


# ── OrgTree ───────────────────────────────────────────────────

def _gov_tree():
    return pm.OrgTree(
        tree_id="t1", angle=pm.Angle.GOVERNMENT,
        nodes=[
            pm.OrgNode(node_id="root", level=0, kind="angle_root", name="Government"),
            pm.OrgNode(node_id="mof", level=1, kind="ministry", name="Finance",
                       parent_id="root", source="template"),
            pm.OrgNode(node_id="tax", level=2, kind="department", name="Tax Policy",
                       parent_id="mof", source="llm", agent_count=20,
                       stance_hint="fiscally cautious"),
        ],
    )


def test_org_tree_leaves_depth_source():
    t = _gov_tree()
    assert [n.node_id for n in t.leaves()] == ["tax"]
    assert t.max_depth() == 2
    tax = next(n for n in t.nodes if n.node_id == "tax")
    assert tax.source == "llm" and tax.stance_hint == "fiscally cautious"


# ── SyntheticPersona ──────────────────────────────────────────

def test_persona_roundtrip_and_geo_org_aware():
    p = pm.SyntheticPersona(
        persona_id="p1", geo_id="US-CA", org_node_id=None, weight=1.3,
        demographics=pm.Demographics(age_band="25-34", gender="female",
                                     region="California", income_band="mid"),
        psychographics=pm.Psychographics(big_five={"openness": 0.7}),
        narrative="I'm a 29-year-old teacher in LA…",
        provenance=pm.Provenance(sampled_from="pop-ca-5000", gen_model="qwen3-max"),
    )
    dumped = p.model_dump()
    back = pm.SyntheticPersona.model_validate(dumped)
    assert back.geo_id == "US-CA" and back.weight == 1.3
    assert back.demographics.age_band == "25-34"
    assert back.provenance.schema_version == "0.1"


# ── SimulationScope ───────────────────────────────────────────

def test_scope_structure_requirements():
    pop = pm.SimulationScope(topic="US election", angle=pm.Angle.POPULATION)
    assert pop.requires_population() and not pop.requires_org_tree()

    gov = pm.SimulationScope(topic="carbon tax", angle=pm.Angle.GOVERNMENT)
    assert gov.requires_org_tree() and not gov.requires_population()

    gov_plus = pm.SimulationScope(topic="carbon tax", angle=pm.Angle.GOVERNMENT,
                                  attach_population=True)
    # org decision + citizen reaction → needs BOTH structures
    assert gov_plus.requires_org_tree() and gov_plus.requires_population()
