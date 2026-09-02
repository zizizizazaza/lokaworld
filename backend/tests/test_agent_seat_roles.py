"""Agents must be staffed with roles that belong to their institution.

The complaint: a Middle East simulation whose people read as an American org
chart. Institution NAMES were fixed first; the seats inside them were not.

Measured across 10 shipped runs before this: 826 of 938 agents (88%) carried a
title from a hardcoded four-item ladder — an Indonesian hospital-reimbursement
simulation staffed with "Marketing & Sales" and "Retail Participant" seats. A
marketing seat decides nothing about an INA-CBG tariff.

The seats now come from the world model, which knows the institution, the
country and the topic. The ladder remains only as a fallback, and every agent
drawn from it is counted.
"""

import sys
import types
from pathlib import Path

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

from app.services import population_from_world as pfw  # noqa: E402
from app.services.world_builder import _validate  # noqa: E402


def _world(nodes):
    return {"summary": "s", "nodes": nodes,
            "edges": [{"from": nodes[0]["id"], "to": nodes[1]["id"],
                       "mechanism": "m", "strength": 3}]}


def _node(nid, name, kind="institution", **extra):
    n = {"id": nid, "name": name, "kind": kind, "category": "government",
         "role": "r", "authority": 3, "influence": 3}
    n.update(extra)
    return n


class TestWorldCarriesSeats:
    def test_seats_survive_validation(self):
        w = _validate(_world([
            _node("bpjs", "BPJS Kesehatan",
                  seats=["Head of INA-CBG Tariff Unit",
                         "Actuarial Analyst - Provider Payment"]),
            _node("moh", "Ministry of Health (Kemenkes)"),
            _node("hosp", "Private hospital", kind="group"),
            _node("pub", "BPJS-insured inpatients", kind="public"),
        ]))
        assert w is not None
        by_id = {n["id"]: n for n in w["nodes"]}
        assert by_id["bpjs"]["seats"] == ["Head of INA-CBG Tariff Unit",
                                          "Actuarial Analyst - Provider Payment"]
        # A node that named none gets an empty list, not a missing key.
        assert by_id["moh"]["seats"] == []

    def test_duplicate_seats_are_collapsed(self):
        w = _validate(_world([
            _node("a", "A", seats=["Deputy Director", "deputy  director",
                                   "Head of Tariffs"]),
            _node("b", "B"), _node("c", "C"), _node("d", "D"),
        ]))
        assert len(w["nodes"][0]["seats"]) == 2

    def test_seat_list_is_bounded(self):
        w = _validate(_world([
            _node("a", "A", seats=[f"Title {i}" for i in range(20)]),
            _node("b", "B"), _node("c", "C"), _node("d", "D"),
        ]))
        assert len(w["nodes"][0]["seats"]) == 6

    def test_non_string_seats_are_dropped(self):
        w = _validate(_world([
            _node("a", "A", seats=["Real Title", None, "", 42, "  "]),
            _node("b", "B"), _node("c", "C"), _node("d", "D"),
        ]))
        assert w["nodes"][0]["seats"] == ["Real Title", "42"]


class TestGenericRoleShare:
    def test_counts_ladder_roles(self):
        agents = [{"role": "Marketing & Sales"}, {"role": "Retail Participant"},
                  {"role": "Head of INA-CBG Tariff Unit"},
                  {"role": "Chief Financial Officer"}]
        assert pfw.generic_role_share(agents) == 0.5

    def test_reads_either_field_name(self):
        # `role` on a population record, `profession` on a generated profile.
        assert pfw.generic_role_share([{"profession": "Frontline Operations"}]) == 1.0
        assert pfw.generic_role_share([{"role": "Frontline Operations"}]) == 1.0

    def test_real_titles_score_zero(self):
        assert pfw.generic_role_share([
            {"role": "Director General of Health Services"},
            {"role": "Revenue Cycle Manager"},
            {"role": "BPJS-insured inpatient"}]) == 0.0

    def test_degenerate_input(self):
        assert pfw.generic_role_share([]) == 0.0
        assert pfw.generic_role_share(None) == 0.0

    def test_every_ladder_entry_is_recognised(self):
        # If the ladder grows, the counter must grow with it — otherwise the
        # fallback rate silently under-reports.
        for kind, roles in pfw._ROLE_LADDER.items():
            for r in roles:
                assert pfw.generic_role_share([{"role": r}]) == 1.0, (kind, r)
