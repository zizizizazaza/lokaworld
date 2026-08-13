"""A round must never come back empty.

An empty round costs a full round's budget and returns zero content, so the
fallback has to fail towards "someone posts at an odd hour" rather than towards
"nobody posts". Three layers, and all three are load-bearing:

  1. advance the clock to an hour that has anyone online;
  2. if no hour does, ignore active_hours for that round;
  3. if the activity_level coin flip selects nobody, take the most active few.

Shipped defect that motivated layer 1: SIM_START_HOUR is hardcoded to 8 with the
comment "agent active_hours are generally 8-23". Those hours are LLM-generated
per topic — a UK-banking run produced 9-18, so hour 8 had 0 of 204 agents online
and a two-round run yielded one round of content. Layer 3 is not theoretical
either: 10 agents at activity_level 0.1 select nobody about a third of the time.
"""

import random
from pathlib import Path

import pytest

DEFAULT_HOURS = list(range(8, 23))

_SCRIPT = (Path(__file__).resolve().parents[1]
           / "scripts" / "run_twitter_simulation.py")


class TestTheRealScriptCarriesAllThreeLayers:
    """The tests below mirror the logic to sweep it cheaply; these assert the
    mirror still has an original. Without them, deleting a layer from the
    script leaves a green suite.
    """

    def test_layer_1_the_clock_advances(self):
        src = _SCRIPT.read_text(encoding="utf-8")
        assert "def _shift_to_populated_hour" in src
        assert "self._shift_to_populated_hour(simulated_hour)" in src, \
            "the helper exists but the main loop never calls it"

    def test_layer_2_active_hours_can_be_dropped(self):
        src = _SCRIPT.read_text(encoding="utf-8")
        assert "in_hours = list(agent_configs)" in src

    def test_layer_3_the_coin_flip_has_a_floor(self):
        src = _SCRIPT.read_text(encoding="utf-8")
        assert "reverse=True)[:max(1, target_count)]" in src


def shift_to_populated_hour(hour, cfgs):
    """Mirror of SimulationRunner._shift_to_populated_hour."""
    if not cfgs:
        return hour
    for step in range(24):
        h = (hour + step) % 24
        if any(h in (c.get("active_hours") or DEFAULT_HOURS) for c in cfgs):
            return h
    return hour


def select(hour, cfgs, target=5, boost=()):
    """Mirror of the candidate selection, including both fallbacks."""
    def lv(c):
        v = c.get("activity_level", 0.5)
        return min(1.0, v * 1.6) if c.get("node_id") in boost else v

    in_hours = [c for c in cfgs
                if hour in (c.get("active_hours") or DEFAULT_HOURS)]
    if not in_hours:                                   # layer 2
        in_hours = list(cfgs)
    cand = [c["agent_id"] for c in in_hours if random.random() < lv(c)]
    if not cand:                                       # layer 3
        cand = [c["agent_id"]
                for c in sorted(in_hours, key=lv, reverse=True)[:max(1, target)]]
    return random.sample(cand, min(target, len(cand))) if cand else []


def _agents(n, hours, activity=0.5):
    return [{"agent_id": i, "active_hours": list(hours),
             "activity_level": activity} for i in range(n)]


# The shipped shape: nobody online at hour 8.
BANKING = _agents(204, range(9, 19))


class TestClockAdvances:
    def test_the_shipped_dead_hour_is_skipped(self):
        assert shift_to_populated_hour(8, BANKING) == 9

    def test_an_hour_that_works_is_left_alone(self):
        assert shift_to_populated_hour(10, BANKING) == 10

    def test_it_wraps_past_midnight(self):
        assert shift_to_populated_hour(22, BANKING) == 9

    def test_every_start_hour_lands_somewhere_populated(self):
        for h in range(24):
            landed = shift_to_populated_hour(h, BANKING)
            assert any(landed in c["active_hours"] for c in BANKING)

    def test_no_agents_at_all_returns_the_hour_unchanged(self):
        assert shift_to_populated_hour(3, []) == 3


class TestNeverEmpty:
    def test_every_start_hour_over_eight_rounds(self):
        # The invariant, swept: 24 starts x 8 rounds.
        random.seed(20260813)
        for start in range(24):
            for r in range(8):
                h = shift_to_populated_hour((start + r) % 24, BANKING)
                assert select(h, BANKING, target=51), \
                    f"empty round at start={start} r={r} hour={h}"

    def test_agents_with_no_active_hours_at_all(self):
        # Layer 2: the clock can find nothing, so the clock gets dropped.
        random.seed(1)
        cfgs = _agents(20, [])
        for c in cfgs:
            c["active_hours"] = []
        assert select(3, cfgs, target=5)

    def test_a_tiny_pool_with_low_activity(self):
        # Layer 3: 10 x 0.1 picks nobody about a third of the time.
        for seed in range(30):
            random.seed(seed)
            assert select(10, _agents(10, range(8, 23), activity=0.1), target=5)

    def test_a_single_agent_still_acts(self):
        random.seed(2)
        assert len(select(10, _agents(1, range(8, 23), activity=0.01))) == 1

    def test_a_trough_hour_still_yields_someone(self):
        # 12:00 in the shipped config had 5 of 204 online.
        cfgs = _agents(199, range(9, 12)) + _agents(5, [12])
        for i, c in enumerate(cfgs):
            c["agent_id"] = i
        random.seed(3)
        assert select(12, cfgs, target=51)


class TestClockSemanticsUnchanged:
    def test_a_trough_is_not_disguised_as_a_peak(self):
        # Shifting only moves the hour; it must not widen who is online.
        cfgs = _agents(199, range(9, 12)) + _agents(5, [12])
        for i, c in enumerate(cfgs):
            c["agent_id"] = i
        online = [c for c in cfgs if 12 in c["active_hours"]]
        assert len(online) == 5
        random.seed(4)
        assert len(select(12, cfgs, target=51)) <= 5

    def test_downstream_boost_still_applies(self):
        cfgs = _agents(200, range(9, 19), activity=0.5)
        for c in cfgs:
            c["node_id"] = "up" if c["agent_id"] < 100 else "down"
        random.seed(5)
        plain = len([i for i in select(10, cfgs, target=200) if i >= 100])
        random.seed(5)
        boosted = len([i for i in select(10, cfgs, target=200, boost={"down"})
                       if i >= 100])
        assert boosted > plain
