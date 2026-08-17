"""Seed posts spread across agents instead of piling onto one.

A shipped run assigned all 10 initial posts to a single agent — `{agent_id 13:
10}` — so the Discussion tab opened with six consecutive posts from "Federal
Reserve", all stamped the same second. It reads as spam, and it wastes the
seeding: ten different voices were available.

The matched path already rotated. The fallback did not: when `poster_type` named
something no entity type matched, it took `sorted(..., key=influence)[0]` every
single time. Type names come from the LLM and rarely line up with the extracted
entity types, so the fallback is the common path, not the rare one.
"""

import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class _AutoStub(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return type(name, (Exception,), {})


for _name in ("openai", "zep_cloud", "zep_cloud.client",
              "zep_cloud.external_clients",
              "zep_cloud.external_clients.ontology",
              "zep_cloud.core", "zep_cloud.core.api_error"):
    sys.modules.setdefault(_name, _AutoStub(_name))

from app.services.simulation_config_generator import (  # noqa: E402
    AgentActivityConfig,
    EventConfig,
    SimulationConfigGenerator,
)


def _cfg(i, etype, influence=1.0):
    return AgentActivityConfig(
        agent_id=i, entity_uuid=f"u{i}", entity_name=f"E{i}",
        entity_type=etype, influence_weight=influence)


def _assign(posts, configs, world=None):
    gen = SimulationConfigGenerator.__new__(SimulationConfigGenerator)
    gen.world = world
    ev = EventConfig(initial_posts=[{"content": c, "poster_type": t}
                                    for c, t in posts],
                     scheduled_events=[], hot_topics=[], narrative_direction="")
    out = gen._assign_initial_post_agents(ev, configs)
    return [p["poster_agent_id"] for p in out.initial_posts]


# A world with three parallel entry chains, like the shipped one: monetary,
# fuel and grocery all reach households by different paths.
WORLD = {"nodes": [
    {"id": "federal_reserve", "name": "Federal Reserve System", "kind": "institution"},
    {"id": "bls", "name": "Bureau of Labor Statistics", "kind": "institution"},
    {"id": "usda", "name": "U.S. Department of Agriculture", "kind": "institution"},
    {"id": "fuel_retailers", "name": "Fuel Retailers", "kind": "group"},
    {"id": "households", "name": "U.S. Households", "kind": "public"},
]}


def _node_cfg(i, node_id, influence=1.0):
    return AgentActivityConfig(
        agent_id=i, entity_uuid=f"u{i}", entity_name=f"E{i}",
        entity_type="institution", node_id=node_id, influence_weight=influence)


# Five agents per node, and the federal_reserve ones carry the top influence —
# the shape that made influence-ordered rotation stay inside one node.
NODE_CONFIGS = (
    [_node_cfg(i, "federal_reserve", 1.67) for i in range(0, 5)]
    + [_node_cfg(i, "bls", 1.33) for i in range(5, 10)]
    + [_node_cfg(i, "usda", 1.0) for i in range(10, 15)]
    + [_node_cfg(i, "fuel_retailers", 1.0) for i in range(15, 20)]
    + [_node_cfg(i, "households", 1.33) for i in range(20, 25)]
)
_NODE_OF = {c.agent_id: c.node_id for c in NODE_CONFIGS}


class TestSeedsSpreadAcrossNodes:
    """Seed posts decide which graph nodes the shock starts from, so landing on
    five NODES matters far more than landing on five agents.

    Shipped symptom: five seeds (MediaOutlet / PollingOrganization / Person /
    ResearchInstitute) all landed on federal_reserve. Type matching missed
    entirely, and the influence-ordered fallback rotation stayed inside one node
    because influence is inherited per node — the eleven Fed agents sort
    adjacently. One of the graph's three entry chains was lit; the report's
    headline finding depended on the other two.
    """

    def test_institution_names_match_their_node(self):
        ids = _assign([("a", "Federal Reserve"), ("b", "Bureau of Labor Statistics"),
                       ("c", "U.S. Department of Agriculture")],
                      NODE_CONFIGS, WORLD)
        assert [_NODE_OF[i] for i in ids] == ["federal_reserve", "bls", "usda"]

    def test_partial_name_still_matches(self):
        ids = _assign([("a", "Federal Reserve System")], NODE_CONFIGS, WORLD)
        assert _NODE_OF[ids[0]] == "federal_reserve"

    def test_unmatched_types_spread_to_unseeded_nodes(self):
        # "Truck Driver" / "Community Food Bank" are roles the LLM invented that
        # the graph does not model — they must still light up a fresh chain.
        ids = _assign([("a", "Truck Driver"), ("b", "Community Food Bank"),
                       ("c", "Energy Information Administration")],
                      NODE_CONFIGS, WORLD)
        assert len({_NODE_OF[i] for i in ids}) == 3

    def test_five_seeds_reach_five_nodes(self):
        ids = _assign([(f"p{i}", "Unmatched Role") for i in range(5)],
                      NODE_CONFIGS, WORLD)
        assert len({_NODE_OF[i] for i in ids}) == 5

    def test_rotation_prefers_nodes_no_seed_has_taken(self):
        # A named match takes federal_reserve; the unmatched ones should go
        # elsewhere rather than piling onto it again.
        ids = _assign([("a", "Federal Reserve"), ("b", "Role X"), ("c", "Role Y")],
                      NODE_CONFIGS, WORLD)
        assert _NODE_OF[ids[0]] == "federal_reserve"
        assert "federal_reserve" not in {_NODE_OF[i] for i in ids[1:]}

    def test_more_seeds_than_nodes_wraps_without_crashing(self):
        ids = _assign([(f"p{i}", "Role") for i in range(9)], NODE_CONFIGS, WORLD)
        assert len(ids) == 9 and len({_NODE_OF[i] for i in ids}) == 5

    def test_no_world_falls_back_to_the_old_rotation(self):
        ids = _assign([(f"p{i}", "Role") for i in range(3)], NODE_CONFIGS, None)
        assert len(set(ids)) > 1


CONFIGS = [_cfg(0, "PollingFirm", 1.0), _cfg(1, "MediaOutlet", 3.0),
           _cfg(2, "Company", 2.0), _cfg(3, "Person", 1.5)]


class TestUnmatchedTypesRotate:
    def test_ten_unmatched_posts_do_not_all_land_on_one_agent(self):
        # The shipped symptom, verbatim in shape.
        ids = _assign([(f"post {i}", "CentralBank") for i in range(10)], CONFIGS)
        assert len(set(ids)) > 1, f"all seed posts went to {set(ids)}"

    def test_rotation_covers_every_agent_before_repeating(self):
        ids = _assign([(f"p{i}", "CentralBank") for i in range(4)], CONFIGS)
        assert sorted(ids) == [0, 1, 2, 3]

    def test_rotation_starts_from_the_most_influential(self):
        # Influence order still decides who seeds FIRST; it just stops deciding
        # who seeds every time.
        ids = _assign([("p", "CentralBank")], CONFIGS)
        assert ids == [1]          # influence 3.0

    def test_load_is_even_across_a_long_run(self):
        ids = _assign([(f"p{i}", "CentralBank") for i in range(12)], CONFIGS)
        counts = {i: ids.count(i) for i in range(4)}
        assert set(counts.values()) == {3}


class TestMatchedTypesStillWork:
    def test_a_matching_type_goes_to_that_type(self):
        assert _assign([("p", "MediaOutlet")], CONFIGS) == [1]

    def test_matched_and_unmatched_keep_separate_rotations(self):
        # Interleaving must not reset either counter: the two MediaOutlet posts
        # both go to the only MediaOutlet agent, while the two unmatched ones
        # advance through the influence order and land on different agents.
        ids = _assign([("a", "MediaOutlet"), ("b", "CentralBank"),
                       ("c", "MediaOutlet"), ("d", "CentralBank")], CONFIGS)
        assert ids[0] == ids[2] == 1           # only one MediaOutlet to cycle
        assert ids[1] != ids[3]                # unmatched bucket advanced


class TestDegenerateInput:
    def test_no_posts(self):
        assert _assign([], CONFIGS) == []

    def test_no_agents_falls_back_to_zero(self):
        assert _assign([("p", "Anything")], []) == [0]
