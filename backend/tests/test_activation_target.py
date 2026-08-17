"""Per-round activation scales with the agent pool.

It used to be `random.uniform(5, 20) * multiplier` — an absolute count that
ignored pool size entirely, which made the agent-count setting a dead knob.
Measured across shipped runs: a 51-agent project had 94% of its population speak
over 10 rounds, while a 198-agent project had 6%. Growing the pool made
participation worse, because the numerator was pinned and the denominator was not.

The Discussion tab is the product's viewing surface — "200 agents" has to look
like 200 agents — so the count is now a share of the pool.

Deliberately uncapped. A ceiling of 40 was considered and rejected: it would put
a 2,000-agent run back at 2% participation, which is the defect being removed.
Cost is linear in pool x rate x rounds (~6s per agent, measured), and that is a
product decision to surface, not to hide behind a silent cap.
"""

import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(_SCRIPTS))


def _load():
    """Import the helper without dragging in camel/oasis.

    The simulation scripts exit at import time when camel is missing, so the
    function is read out of the source rather than imported.
    """
    import re
    import typing
    src = (_SCRIPTS / "run_parallel_simulation.py").read_text(encoding="utf-8")
    m = re.search(r"^ACTIVATION_RATE = .*?(?=\ndef get_active_agents_for_round)",
                  src, re.S | re.M)
    # The span covers whatever sits between the constant and the activation
    # function, so a neighbour added later comes along for the ride and its
    # annotations must resolve. Seeding the namespace with typing beats
    # re-tightening the regex every time the file grows a helper.
    ns = {n: getattr(typing, n) for n in
          ("Dict", "Any", "List", "Optional", "Tuple", "Set")}
    exec(compile(m.group(0), "activation", "exec"), ns)
    return ns["_activation_target"], ns["ACTIVATION_RATE"]


target, RATE = _load()


class TestScalesWithPool:
    def test_the_rate_is_the_agreed_quarter(self):
        assert RATE == 0.25

    @pytest.mark.parametrize("pool,expected", [
        (100, 25), (198, 49), (500, 125), (2000, 500),
    ])
    def test_proportional_above_the_floor(self, pool, expected):
        assert target(pool, RATE, 5, 1.0) == expected

    def test_growing_the_pool_grows_participation(self):
        # The property the old code broke: more agents must mean more voices.
        counts = [target(p, RATE, 5, 1.0) for p in (50, 100, 200, 400, 800)]
        assert counts == sorted(counts)
        assert counts[-1] > counts[0] * 10

    def test_participation_share_is_constant_not_shrinking(self):
        # 51 agents at 94% vs 198 at 6% was the shipped symptom.
        for pool in (100, 500, 2000):
            assert target(pool, RATE, 5, 1.0) / pool == pytest.approx(RATE, abs=0.01)

    def test_no_ceiling(self):
        # A cap would recreate the defect at scale — assert its absence.
        assert target(10_000, RATE, 5, 1.0) == 2500


class TestFloorProtectsSmallPools:
    @pytest.mark.parametrize("pool", [1, 8, 12, 20])
    def test_small_pool_is_never_silenced(self, pool):
        assert target(pool, RATE, 5, 1.0) >= 5

    def test_off_peak_cannot_zero_out_a_small_pool(self):
        # 12 agents x 25% x 0.3 rounds to 0; the floor has to catch it.
        assert target(12, RATE, 5, 0.3) == 5

    def test_a_configured_floor_is_honoured(self):
        assert target(20, RATE, 15, 1.0) == 15

    def test_floor_does_not_cap_a_large_pool(self):
        assert target(1000, RATE, 5, 1.0) == 250

    @pytest.mark.parametrize("bad", [0, None])
    def test_degenerate_floor_still_wakes_someone(self, bad):
        assert target(1, RATE, bad, 1.0) >= 1


class TestTimeOfDayStillApplies:
    def test_peak_raises_and_off_peak_lowers(self):
        base = target(198, RATE, 5, 1.0)
        assert target(198, RATE, 5, 1.5) > base > target(198, RATE, 5, 0.3)

    def test_multiplier_is_applied_to_the_proportional_figure(self):
        assert target(200, RATE, 5, 1.5) == 75


class TestConfiguredRate:
    @pytest.mark.parametrize("rate,expected", [
        (0.10, 20), (0.25, 50), (0.50, 100), (1.0, 200),
    ])
    def test_rate_is_tunable(self, rate, expected):
        assert target(200, rate, 5, 1.0) == expected
