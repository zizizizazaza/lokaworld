"""Edge-driven propagation must exist in the platform that actually runs.

The world model's whole claim is that a shock travels its influence graph: last
round's actors boost this round's downstream nodes. That code lived only in
`run_parallel_simulation.py`. The twitter script's activation function did not
even have the `acted_nodes` parameter, and `.env` runs `SIM_PLATFORM=twitter` —
so on the real code path the graph's 17-22 edges had never once participated in
a calculation. Not "round 1 has no previous round": not implemented.

These tests pin the propagation arithmetic and assert both scripts carry it, so
the two copies cannot drift apart again silently.
"""

import random
import re
import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"

# Read lazily by name: passing the source text through parametrize puts the
# whole file into the test id, which overflows the 32767-char env var limit.
_SRC = {"twitter": "run_twitter_simulation.py",
        "parallel": "run_parallel_simulation.py"}


def _src(name):
    return (_SCRIPTS / _SRC[name]).read_text(encoding="utf-8")


class TestBothScriptsCarryPropagation:
    @pytest.mark.parametrize("name", list(_SRC))
    def test_activation_accepts_acted_nodes(self, name):
        assert "acted_nodes" in _src(name), \
            f"{name} lost the propagation parameter"

    @pytest.mark.parametrize("name", list(_SRC))
    def test_downstream_is_read_from_the_world_edges(self, name):
        src = _src(name)
        assert "world_edges" in src, f"{name} never consults the graph"
        # Match the arithmetic, not the variable name: the twitter script holds
        # the level in a local `lv` inside _boosted(), the parallel one in
        # `activity_level`. Both must clamp, or a 0.8 agent goes over 1.0.
        assert re.search(r"min\(1\.0,\s*\w+\s*\*\s*1\.6\)", src), \
            f"{name} lost the downstream boost"

    @pytest.mark.parametrize("name", list(_SRC))
    def test_main_loop_feeds_last_round_actors_forward(self, name):
        # Without this the parameter exists but is always empty — which is
        # exactly how the defect would come back.
        src = _src(name)
        assert "_acted_nodes = {" in src, f"{name} never updates acted_nodes"
        assert "_node_of" in src, f"{name} has no agent_id → node map"


def _propagate(edges, acted):
    """The downstream rule, mirrored from the scripts."""
    downstream = set()
    if acted:
        for e in edges or []:
            if e.get("from") in acted and e.get("to"):
                downstream.add(e["to"])
    return downstream


EDGES = [
    {"from": "fed", "to": "inflation_expectations"},
    {"from": "inflation_expectations", "to": "households"},
    {"from": "fuel_retailers", "to": "households"},
    {"from": "households", "to": "gallup"},
]


class TestDownstreamRule:
    def test_round_one_has_no_upstream_so_nothing_is_boosted(self):
        assert _propagate(EDGES, set()) == set()

    def test_actors_boost_their_direct_downstream(self):
        assert _propagate(EDGES, {"fed"}) == {"inflation_expectations"}

    def test_the_shock_advances_one_hop_per_round(self):
        r2 = _propagate(EDGES, {"fed"})
        r3 = _propagate(EDGES, r2)
        r4 = _propagate(EDGES, r3)
        assert r2 == {"inflation_expectations"}
        assert r3 == {"households"}
        assert r4 == {"gallup"}

    def test_several_actors_union_their_downstreams(self):
        assert _propagate(EDGES, {"inflation_expectations", "fuel_retailers"}) \
            == {"households"}

    def test_no_edges_means_no_propagation(self):
        assert _propagate([], {"fed"}) == set()

    def test_an_actor_with_no_outgoing_edge_boosts_nobody(self):
        assert _propagate(EDGES, {"gallup"}) == set()


def _target_boosted(activity, in_downstream):
    """The per-agent boost, mirrored from the scripts."""
    return min(1.0, activity * 1.6) if in_downstream else activity


class TestBoostArithmetic:
    def test_downstream_agents_get_1_6x(self):
        assert _target_boosted(0.5, True) == pytest.approx(0.8)

    def test_the_boost_is_clamped_at_one(self):
        assert _target_boosted(0.8, True) == 1.0

    def test_agents_off_the_path_are_untouched(self):
        assert _target_boosted(0.56, False) == 0.56

    def test_boost_actually_shifts_selection(self):
        # 200 agents at 0.5; boosting half of them should pull more of them in.
        random.seed(20260813)
        def trial(boosted):
            return sum(1 for _ in range(200)
                       if random.random() < _target_boosted(0.5, boosted))
        assert trial(True) > trial(False)
