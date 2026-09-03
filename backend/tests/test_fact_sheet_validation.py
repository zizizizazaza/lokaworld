"""The fact sheet's validator must not reject sheets that are actually right.

Two failures discard the sheet, and a discarded sheet means every chapter
invents its own numbers. Measured in the logs: the sheet failed validation on
SEVEN consecutive shipped runs, so numeric locking was off for all of them. The
World Cup report that came out of the last one states its headline net GDP lift
as 0.3-0.4% cumulative in the Executive Summary and as 1.8% in year 2 plus 3.4%
in year 3 in the Scenario chapter — a thirteen-fold self-contradiction that the
locking mechanism exists to prevent.

Both rejections were the validator's fault, not the model's:

  * Ordering demanded bear < base < bull, which assumes every scenario quantity
    is benefit-shaped. A credit contraction, a tariff's damage and a cost
    overrun are all LARGER in the bear case, so the model produced bear > base
    > bull correctly and was told it was wrong.
  * Metric cross-checks matched on the substring "gdp" or "total", so ASEAN-5's
    entire GDP (3,600bn) was compared against that scenario's GDP contribution
    (27.5bn), and a steel market's total trade value against the tariff's
    impact. Those are denominators, not numerators.

Every case below is transcribed from a real failure in the backend log.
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

from app.services.report_fact_sheet import (  # noqa: E402
    _monotonic,
    validate_fact_sheet,
)


def _sheet(scenarios=None, metrics=None, currency="USD billion"):
    # The sheet must carry >=5 metrics to pass the shape rules, which are not
    # what these tests are about. Padding is in a non-currency unit so it never
    # reaches the metric/scenario cross-check.
    pad = [{"key": f"filler_rate_{i}", "label": f"Filler {i}", "value": 10 + i,
            "unit": "percent", "source": "MODELED"} for i in range(5)]
    return {
        "topic_kind": "economic",
        "currency_unit": currency,
        "metrics": (metrics or []) + pad,
        "baseline_facts": [],
        "scenarios": scenarios or {},
    }


def _scen(bear, base, bull, gdp=None):
    """Three scenarios with a consistent multiplier and optional gdp figures."""
    out = {}
    for name, total in (("bear", bear), ("base", base), ("bull", bull)):
        s = {"direct": total / 2, "indirect": total / 2, "total": total,
             "multiplier": 2}
        if gdp:
            s["gdp_contribution"] = gdp[name]
        out[name] = s
    return out


def _ordering_errors(errs):
    return [e for e in errs if "monotonic" in e or "ordered" in e]


def _conflict_errors(errs):
    return [e for e in errs if "conflicts with" in e]


class TestLossShapedScenariosAreValid:
    """bear > base > bull is correct whenever the quantity measures damage."""

    @pytest.mark.parametrize("bear,base,bull", [
        (425, 325, 240),      # total_credit_supply_reduction
        (35, 30, 25),         # multiplier case
        (15, 12.25, 9.5),     # steel tariff impact
        (500, 400, 240),
    ])
    def test_descending_totals_pass(self, bear, base, bull):
        errs = validate_fact_sheet(_sheet(_scen(bear, base, bull)))
        assert not _ordering_errors(errs), errs

    @pytest.mark.parametrize("bear,base,bull", [
        (225, 175, 125),      # gdp_contribution, descending
        (30, 25, 20),
    ])
    def test_descending_gdp_passes(self, bear, base, bull):
        gdp = {"bear": bear, "base": base, "bull": bull}
        errs = validate_fact_sheet(
            _sheet(_scen(bear * 2, base * 2, bull * 2, gdp=gdp)))
        assert not _ordering_errors(errs), errs

    def test_benefit_shaped_still_passes(self):
        errs = validate_fact_sheet(_sheet(_scen(10, 20, 30)))
        assert not _ordering_errors(errs), errs


class TestRealDisorderIsStillCaught:
    """Relaxing the direction must not relax the invariant."""

    def test_base_above_both_ends(self):
        # Shipped verbatim: bear=20, base=35.45, bull=35.
        gdp = {"bear": 20, "base": 35.45, "bull": 35}
        errs = validate_fact_sheet(_sheet(_scen(40, 71, 70, gdp=gdp)))
        assert _ordering_errors(errs)

    def test_base_below_both_ends(self):
        assert _ordering_errors(validate_fact_sheet(_sheet(_scen(20, 5, 30))))

    @pytest.mark.parametrize("vals,ok", [
        ({"bear": 1, "base": 2, "bull": 3}, True),
        ({"bear": 3, "base": 2, "bull": 1}, True),
        ({"bear": 1, "base": 3, "bull": 2}, False),
        ({"bear": 2, "base": 1, "bull": 3}, False),
        ({"bear": 1, "base": 1, "bull": 1}, False),   # flat is not ordered
        ({"bear": 1, "base": 1, "bull": 2}, False),
    ])
    def test_the_monotonic_helper(self, vals, ok):
        assert _monotonic(vals) is ok


class TestLevelsAreNotComparedToEffects:
    """A stock and a flow share no canon, so a gap between them is not a
    contradiction the model can resolve."""

    @pytest.mark.parametrize("key,value", [
        ("asean5_gdp", 3600),                    # a region's whole GDP
        ("total_market_value", 650),             # market size
        ("total_annual_steel_trade_value", 30),  # trade volume
        ("national_gdp", 21000),
        ("total_population", 340),
    ])
    def test_a_level_metric_is_skipped(self, key, value):
        fs = _sheet(_scen(20, 27.5, 35, gdp={"bear": 20, "base": 27.5, "bull": 35}),
                    metrics=[{"key": key, "label": key, "value": value,
                              "unit": "USD billion", "source": "WEB"}])
        assert not _conflict_errors(validate_fact_sheet(fs))

    @pytest.mark.parametrize("key,value", [
        ("total_gdp_impact", 35.45),        # vs base gdp 27.5 → 23% apart
        ("total_economic_impact", 10.75),   # vs base total 27.5
        ("gdp_contribution", 35),
        ("net_gdp_lift", 40),
    ])
    def test_an_effect_metric_is_still_checked(self, key, value):
        fs = _sheet(_scen(20, 27.5, 35, gdp={"bear": 20, "base": 27.5, "bull": 35}),
                    metrics=[{"key": key, "label": key, "value": value,
                              "unit": "USD billion", "source": "MODELED"}])
        assert _conflict_errors(validate_fact_sheet(fs)), \
            f"{key} names an effect and must still be cross-checked"

    def test_an_agreeing_effect_metric_passes(self):
        fs = _sheet(_scen(20, 27.5, 35, gdp={"bear": 20, "base": 27.5, "bull": 35}),
                    metrics=[{"key": "total_gdp_impact", "label": "x",
                              "value": 27.5, "unit": "USD billion",
                              "source": "MODELED"}])
        assert not _conflict_errors(validate_fact_sheet(fs))

    def test_a_different_unit_is_still_skipped(self):
        # Pre-existing behaviour, unchanged.
        fs = _sheet(_scen(20, 27.5, 35),
                    metrics=[{"key": "total_attendance_impact", "label": "x",
                              "value": 5_000_000, "unit": "people",
                              "source": "MODELED"}])
        assert not _conflict_errors(validate_fact_sheet(fs))


class TestTheSevenShippedFailures:
    """Each of these discarded a fact sheet on a real run. None may recur."""

    def test_credit_supply_run(self):
        fs = _sheet(_scen(425, 325, 240,
                          gdp={"bear": 225, "base": 175, "bull": 125}),
                    metrics=[{"key": "total_credit_supply_reduction",
                              "label": "x", "value": 325,
                              "unit": "USD billion", "source": "MODELED",
                              "primary_input": True}])
        assert validate_fact_sheet(fs) == []

    def test_asean5_run(self):
        fs = _sheet(_scen(20, 27.5, 35,
                          gdp={"bear": 20, "base": 27.5, "bull": 35}),
                    metrics=[{"key": "asean5_gdp", "label": "ASEAN-5 GDP",
                              "value": 3600, "unit": "USD billion",
                              "source": "WEB"}])
        assert validate_fact_sheet(fs) == []

    def test_steel_tariff_run(self):
        fs = _sheet(_scen(15, 12.25, 9.5,
                          gdp={"bear": 1.6, "base": 1.15, "bull": 0.75}),
                    metrics=[{"key": "total_annual_steel_trade_value",
                              "label": "x", "value": 30,
                              "unit": "USD billion", "source": "WEB"}])
        assert validate_fact_sheet(fs) == []

    def test_market_value_run(self):
        fs = _sheet(_scen(30, 37.5, 45,
                          gdp={"bear": 22, "base": 27.5, "bull": 33}),
                    metrics=[{"key": "total_market_value", "label": "x",
                              "value": 650, "unit": "USD billion",
                              "source": "WEB"}])
        assert validate_fact_sheet(fs) == []
