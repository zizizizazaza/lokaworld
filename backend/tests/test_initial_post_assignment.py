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


def _assign(posts, configs):
    gen = SimulationConfigGenerator.__new__(SimulationConfigGenerator)
    ev = EventConfig(initial_posts=[{"content": c, "poster_type": t}
                                    for c, t in posts],
                     scheduled_events=[], hot_topics=[], narrative_direction="")
    out = gen._assign_initial_post_agents(ev, configs)
    return [p["poster_agent_id"] for p in out.initial_posts]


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
