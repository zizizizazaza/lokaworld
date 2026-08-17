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

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
# BOTH runners, and that is the whole point of this class. The three layers
# were originally added to run_twitter_simulation.py alone, on the belief that
# `SIM_PLATFORM=twitter` meant it was the script that ran. It is not: the
# manager launches run_parallel_simulation.py, whose header prints "OASIS
# 双平台并行模拟". So the fix never executed. One shipped run then activated
# nobody — hour 8, 0 of 100 agents online — and delivered seed posts only,
# while a passing test suite asserted the guarantee held. A green suite that
# checks the wrong file is worse than no test.
_SRC = {"twitter": "run_twitter_simulation.py",
        "parallel": "run_parallel_simulation.py"}


def _src(name):
    return (_SCRIPTS / _SRC[name]).read_text(encoding="utf-8")


@pytest.mark.parametrize("name", list(_SRC))
class TestBothRunnersCarryAllThreeLayers:
    """The tests below mirror the logic to sweep it cheaply; these assert the
    mirror still has an original — in every script that can run.
    """

    def test_layer_1_the_clock_advances(self, name):
        src = _src(name)
        assert "shift_to_populated_hour" in src, \
            f"{name} cannot move its clock off a dead hour"
        # The helper existing is not enough — it has to be called on the hour
        # the loop actually uses.
        assert "shift_to_populated_hour(config, simulated_hour)" in src or \
               "self._shift_to_populated_hour(simulated_hour)" in src, \
            f"{name} has the helper but the main loop never calls it"

    def test_layer_2_active_hours_can_be_dropped(self, name):
        assert "in_hours = list(agent_configs)" in _src(name), \
            f"{name} returns an empty round when nobody is scheduled"

    def test_layer_3_the_coin_flip_has_a_floor(self, name):
        assert "reverse=True)[:max(1, target_count)]" in _src(name), \
            f"{name} returns an empty round when every coin flip misses"

    def test_the_start_hour_is_derived_not_guessed(self, name):
        src = _src(name)
        assert "start_hour" in src and "peak_hours" in src, \
            f"{name} has no derived start hour"
        assert "(SIM_START_HOUR + simulated_minutes" not in src, \
            f"{name} still starts the clock at the hardcoded constant"


DEFAULT_HOURS_ = list(range(8, 23))


def _pick_start(cfg):
    """Mirror of start_hour_for / _start_hour."""
    cfgs = cfg.get("agent_configs") or []
    if not cfgs:
        return 8
    online = {h: sum(1 for c in cfgs
                     if h in (c.get("active_hours") or DEFAULT_HOURS_))
              for h in range(24)}
    if not any(online.values()):
        return 8
    peaks = {h for h in (cfg.get("time_config") or {}).get("peak_hours") or []
             if isinstance(h, int) and 0 <= h <= 23}
    return max(range(24), key=lambda h: (online[h], h in peaks))


class TestTheStartHourIsDerived:
    """Guessing a start hour and patching the guess was the wrong shape. The
    config already says when its people are awake, and on six shipped configs
    hour 8 had 2x-10x fewer agents online than the derived hour."""

    def test_population_beats_a_declared_peak(self):
        """The regression this rule was rewritten for.

        peak_hours and active_hours are separate LLM fields and routinely
        disagree. A shipped config declared peaks of 19-22 while active_hours
        put 104 of 104 agents at 09:00-16:00 and only 7 at 19:00. Preferring
        the declared peak opened that run into a fifteenth of its own
        population, and it produced 16 actions where the previous run — with
        FEWER agents — produced 42.

        Online count is the binding constraint: peak_activity_multiplier
        scales target_count, which is only a cap. A 1.5x cap over 7 people
        still yields 7 people.
        """
        cfg = {"agent_configs": _agents(104, range(9, 17)) + _agents(7, [19]),
               "time_config": {"peak_hours": [19, 20, 21, 22]}}
        h = _pick_start(cfg)
        assert h != 19, "a declared peak must not beat 15x the population"
        assert 9 <= h <= 16

    def test_a_peak_hour_breaks_a_tie(self):
        # Same population at both hours → the declared peak is the tiebreak.
        cfg = {"agent_configs": _agents(40, [10, 19]),
               "time_config": {"peak_hours": [19, 20]}}
        assert _pick_start(cfg) == 19

    def test_a_peak_hour_nobody_is_awake_for_is_skipped(self):
        cfg = {"agent_configs": _agents(40, [9, 10]),
               "time_config": {"peak_hours": [21, 22]}}
        assert _pick_start(cfg) in (9, 10)

    def test_the_chosen_hour_is_never_worse_than_the_old_constant(self):
        # The whole point of deriving it.
        for hours, peaks in ((range(9, 17), [19, 20]), ([3], [21]),
                             (range(8, 23), []), ([0, 12], [12])):
            cfg = {"agent_configs": _agents(30, hours),
                   "time_config": {"peak_hours": peaks}}
            online = lambda h: sum(1 for c in cfg["agent_configs"]
                                   if h in c["active_hours"])
            assert online(_pick_start(cfg)) >= online(8)

    def test_without_peak_hours_the_busiest_hour_wins(self):
        cfg = {"agent_configs": _agents(10, [8]) + _agents(90, [14])}
        assert _pick_start(cfg) == 14

    def test_the_shipped_dead_hour_is_never_chosen(self):
        # 0 of 100 agents at hour 8 — the run that shipped seed posts only.
        cfg = {"agent_configs": _agents(100, range(9, 18)),
               "time_config": {"peak_hours": [9, 10, 11]}}
        assert _pick_start(cfg) != 8

    def test_the_chosen_hour_always_has_someone(self):
        for hours in (range(9, 18), [3], [0, 23], range(8, 23), [12]):
            cfg = {"agent_configs": _agents(20, hours)}
            h = _pick_start(cfg)
            assert any(h in c["active_hours"] for c in cfg["agent_configs"])

    @pytest.mark.parametrize("cfg", [
        {},
        {"agent_configs": []},
        {"agent_configs": [{"agent_id": 0, "active_hours": []}]},
    ])
    def test_degenerate_configs_fall_back(self, cfg):
        assert _pick_start(cfg) == 8

    def test_a_bad_peak_hours_value_does_not_crash(self):
        cfg = {"agent_configs": _agents(10, [14]),
               "time_config": {"peak_hours": ["9pm", None, 99, -1]}}
        assert _pick_start(cfg) == 14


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
