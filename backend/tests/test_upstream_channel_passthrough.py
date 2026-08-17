"""`listens_to` must resolve to actors, not to transmission variables.

Channel nodes ("Inflation Expectations", "Fuel Price Channel") are the world
model's transmission variables — they carry effects along edges and, by design,
carry no agents. Naming one as an upstream therefore gives the agent nobody to
react to.

Measured on a shipped run: 84 of 296 listens_to entries (28%) pointed at a
zero-agent node, and the public node's upstreams resolved to 53 of 205 agents.
The `Fed → Inflation Expectations → Households` path was dead — the middle hop
is unpopulated — so the strength-3 edge expressing "monetary policy reaches
households" had no effect at all. Walking THROUGH the channel to the actors
behind it is what that edge was drawn to say.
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

from app.services.population_from_world import _upstream_names  # noqa: E402


def _world(nodes, edges):
    return ({n["id"]: n for n in nodes}, edges)


def _n(i, kind="institution"):
    return {"id": i, "name": i.replace("_", " ").title(), "kind": kind}


def _e(a, b):
    return {"from": a, "to": b, "strength": 3}


# The shipped shape: Fed and BLS reach households only through a channel.
NODES, EDGES = _world(
    [_n("fed"), _n("bls"), _n("aaa"),
     _n("inflation_expectations", "channel"),
     _n("fuel_price_channel", "channel"),
     _n("doe"), _n("fuel_retailers", "group"), _n("households", "public")],
    [_e("fed", "inflation_expectations"),
     _e("bls", "inflation_expectations"),
     _e("inflation_expectations", "households"),
     _e("doe", "fuel_price_channel"),
     _e("fuel_price_channel", "fuel_retailers"),
     _e("fuel_retailers", "households"),
     _e("aaa", "households")],
)


class TestChannelsAreTraversed:
    def test_the_shipped_dead_path_now_resolves(self):
        ups = _upstream_names("households", NODES, EDGES)
        assert "Fed" in ups and "Bls" in ups

    def test_no_channel_is_ever_named(self):
        for node_id in NODES:
            ups = _upstream_names(node_id, NODES, EDGES)
            assert "Inflation Expectations" not in ups
            assert "Fuel Price Channel" not in ups

    def test_direct_actors_are_still_listed(self):
        ups = _upstream_names("households", NODES, EDGES)
        assert "Fuel Retailers" in ups and "Aaa" in ups

    def test_a_chain_of_two_channels_is_traversed(self):
        nodes, edges = _world(
            [_n("source"), _n("c1", "channel"), _n("c2", "channel"), _n("sink")],
            [_e("source", "c1"), _e("c1", "c2"), _e("c2", "sink")])
        assert _upstream_names("sink", nodes, edges) == ["Source"]


class TestSafety:
    def test_a_cycle_terminates(self):
        nodes, edges = _world(
            [_n("a", "channel"), _n("b", "channel"), _n("actor")],
            [_e("a", "b"), _e("b", "a"), _e("a", "actor")])
        assert _upstream_names("actor", nodes, edges) == []

    def test_self_edge_terminates(self):
        nodes, edges = _world([_n("c", "channel"), _n("x")],
                             [_e("c", "c"), _e("c", "x")])
        assert _upstream_names("x", nodes, edges) == []

    def test_result_is_capped(self):
        many = [_n(f"src{i}") for i in range(12)] + [_n("sink")]
        edges = [_e(f"src{i}", "sink") for i in range(12)]
        nodes, edges = _world(many, edges)
        assert len(_upstream_names("sink", nodes, edges)) <= 5

    def test_no_upstream_at_all(self):
        assert _upstream_names("fed", NODES, EDGES) == []

    def test_unknown_node(self):
        assert _upstream_names("nope", NODES, EDGES) == []

    def test_edges_naming_missing_nodes_are_skipped(self):
        nodes, edges = _world([_n("sink")], [_e("ghost", "sink")])
        assert _upstream_names("sink", nodes, edges) == []


class TestNoDuplicates:
    def test_two_paths_to_the_same_actor_list_it_once(self):
        nodes, edges = _world(
            [_n("fed"), _n("c1", "channel"), _n("c2", "channel"), _n("sink")],
            [_e("fed", "c1"), _e("fed", "c2"),
             _e("c1", "sink"), _e("c2", "sink")])
        assert _upstream_names("sink", nodes, edges) == ["Fed"]
