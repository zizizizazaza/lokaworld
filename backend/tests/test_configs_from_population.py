"""Behaviour configs must describe the agents the simulation actually runs.

Two pipelines were building two different populations, and only one reached
OASIS:

  * the world-model population — one entry per simulated agent, already carrying
    activity_level / influence / node_id, and the source of the profile file
    OASIS loads;
  * the document-entity configs — one per extracted entity, LLM-generated.

Measured on a shipped run: 205 agents against 50 entity configs, 3% name overlap
("Gallup Pollster" vs "U.S. Households"). Not the same people counted
differently — different populations. The activation loop iterates the configs, so
agents at index >= 50 could never be woken at all, and the 50 it did wake ran on
another population's parameters.

Rebuilding the configs from the population fixes both, costs no LLM call
(activity_level and influence are computed at population build), and takes
node_id coverage from 3/50 to 205/205 — which is what the world graph's
edge-driven propagation needs to match on.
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
    SimulationConfigGenerator,
)

build = SimulationConfigGenerator._configs_from_population


def _entity_cfg(i, node_id=None, **kw):
    return AgentActivityConfig(
        agent_id=i, entity_uuid=f"stub_{i}", entity_name=f"Entity {i}",
        entity_type="Organization", node_id=node_id, **kw)


def _member(name, node_id, **kw):
    return {"id": f"{node_id}__{name}", "name": name, "node_id": node_id,
            "kind": "public", **kw}


POP = [
    _member("Gallup·Deputy 1", "gallup", activity_level=0.8, influence=5),
    _member("Households·Retail 1", "households", activity_level=0.56, influence=3),
    _member("Households·Retail 2", "households", activity_level=0.56, influence=3),
    _member("Energy·Analyst 1", "energy", activity_level=0.6, influence=4),
]
ENTS = [_entity_cfg(0, "gallup", stance="supportive", posts_per_hour=0.3),
        _entity_cfg(1, None, stance="opposing", posts_per_hour=1.2)]


class TestEveryAgentGetsAConfig:
    def test_one_config_per_agent(self):
        out = build(ENTS, POP)
        assert len(out) == len(POP)

    def test_agent_id_is_the_pool_index(self):
        # OASIS keys agents by profile index; anything else silently drives the
        # wrong agent.
        assert [c.agent_id for c in build(ENTS, POP)] == [0, 1, 2, 3]

    def test_agents_beyond_the_entity_list_are_reachable(self):
        # The shipped defect: 205 agents, 50 configs, indices 50..204 unwakeable.
        big = [_member(f"a{i}", "households", activity_level=0.5, influence=3)
               for i in range(205)]
        out = build(ENTS, big)
        assert len(out) == 205 and out[-1].agent_id == 204

    def test_names_line_up_with_the_population(self):
        out = build(ENTS, POP)
        assert [c.entity_name for c in out] == [m["name"] for m in POP]


class TestPopulationNumbersWin:
    def test_activity_level_comes_from_the_member(self):
        out = build(ENTS, POP)
        assert [c.activity_level for c in out] == [0.8, 0.56, 0.56, 0.6]

    def test_influence_maps_the_1_to_5_scale_around_one(self):
        out = build(ENTS, POP)
        assert out[0].influence_weight == pytest.approx(5 / 3)
        assert out[1].influence_weight == pytest.approx(1.0)

    def test_activity_level_is_clamped(self):
        out = build(ENTS, [_member("x", "n", activity_level=4.2, influence=3)])
        assert out[0].activity_level == 1.0

    def test_missing_numbers_fall_back_to_the_donor(self):
        out = build([_entity_cfg(0, "gallup", activity_level=0.42)],
                    [_member("x", "gallup")])
        assert out[0].activity_level == 0.42


class TestNodeIdCoverage:
    def test_every_agent_carries_its_node(self):
        # 3/50 before; the world graph's propagation matches on this.
        out = build(ENTS, POP)
        assert all(c.node_id for c in out)
        assert [c.node_id for c in out] == [m["node_id"] for m in POP]


class TestDonorInheritance:
    def test_same_node_donor_is_preferred(self):
        out = build(ENTS, POP)
        assert out[0].stance == "supportive"   # gallup member ← gallup entity

    def test_unmatched_nodes_rotate_through_the_entity_list(self):
        # Neither "households" nor "energy" has a donor on its node; rotation
        # gives a plausible rhythm rather than one constant default.
        out = build(ENTS, POP)
        assert {out[1].posts_per_hour, out[2].posts_per_hour} <= {0.3, 1.2}

    def test_works_with_no_entity_configs_at_all(self):
        out = build([], POP)
        assert len(out) == 4
        assert out[0].entity_name == "Gallup·Deputy 1"
        assert out[0].activity_level == 0.8


class TestDegenerateInput:
    @pytest.mark.parametrize("pop", [None, []])
    def test_no_population_keeps_the_entity_configs(self, pop):
        assert build(ENTS, pop) is ENTS

    def test_a_blank_member_still_yields_a_config(self):
        out = build(ENTS, [None])
        assert len(out) == 1 and out[0].agent_id == 0
