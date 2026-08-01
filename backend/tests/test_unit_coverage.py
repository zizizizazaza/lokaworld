"""Unit-coverage check: the locked headline must aggregate the run.

The two cases below are the production failures that motivated the check,
both scored against answers that are now known:

  * battery — units spanned 1,300-1,950 GWh, the sheet locked 1,300-1,450.
    The outturn (1,590) sat inside the units' range and outside the locked
    one. Intersection alone would have passed this, which is why the check
    tests the midpoints from both sides.
  * luxury  — the unit owning the China cell said +2 to +4 percent; the
    sheet locked +5 to +10.5, entirely above it.
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Same stubbing as test_report_fact_sheet: app/__init__ imports openai and
# zep_cloud transitively, neither of which this module touches.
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
    check_unit_coverage,
    unit_estimate_spans,
)


def _sheet(key, value):
    return {"metrics": [{"key": key, "label": key, "value": value,
                         "unit": "x", "source": "MODELED", "note": ""}]}


class TestSpans:
    def test_min_max_across_units(self):
        spans = unit_estimate_spans([
            {"metric": "total_2025", "unit_label": "policy", "value": [1800, 1950]},
            {"metric": "total_2025", "unit_label": "utilities", "value": [1350, 1450]},
            {"metric": "total_2025", "unit_label": "supply", "value": [1300, 1400]},
        ])
        s = spans["total_2025"]
        assert (s["low"], s["high"], s["n"]) == (1300.0, 1950.0, 3)
        assert s["low_unit"] == "supply" and s["high_unit"] == "policy"
        assert s["mid"] == 1625.0

    def test_scalar_and_range_mix(self):
        spans = unit_estimate_spans([
            {"metric": "k", "unit_label": "a", "value": 5},
            {"metric": "k", "unit_label": "b", "value": [1, 3]},
        ])
        assert (spans["k"]["low"], spans["k"]["high"]) == (1.0, 5.0)

    def test_junk_is_dropped(self):
        assert unit_estimate_spans([
            {"metric": "", "value": 1},
            {"metric": "k", "value": "not a number"},
            {"metric": "k"},
            "not a dict",
        ]) == {}

    def test_none_input(self):
        assert unit_estimate_spans(None) == {}


class TestCoverage:
    def test_battery_clipped_top_end_is_caught(self):
        spans = unit_estimate_spans([
            {"metric": "total_2025", "unit_label": "policy", "value": [1800, 1950]},
            {"metric": "total_2025", "unit_label": "utilities", "value": [1350, 1450]},
            {"metric": "total_2025", "unit_label": "supply", "value": [1300, 1400]},
        ])
        errors = check_unit_coverage(_sheet("total_2025", [1300, 1450]), spans)
        assert len(errors) == 1
        # locked midpoint 1375 IS inside 1300..1950, so it must be the second
        # arm — the locked range excluding the units' midpoint — that fires.
        assert "excludes the midpoint 1625" in errors[0]

    def test_luxury_locked_above_its_own_unit_is_caught(self):
        spans = unit_estimate_spans([
            {"metric": "china_2024", "unit_label": "China BU", "value": [2, 4]},
            {"metric": "china_2024", "unit_label": "corporate", "value": [3, 5]},
        ])
        errors = check_unit_coverage(_sheet("china_2024", [5, 10.5]), spans)
        assert len(errors) == 1
        assert "falls outside" in errors[0] and "China BU" in errors[0]

    def test_honest_aggregation_passes(self):
        spans = unit_estimate_spans([
            {"metric": "total_2025", "unit_label": "policy", "value": [1800, 1950]},
            {"metric": "total_2025", "unit_label": "utilities", "value": [1350, 1450]},
            {"metric": "total_2025", "unit_label": "supply", "value": [1300, 1400]},
        ])
        # spans the run: contains 1625, midpoint 1625 inside 1300..1950
        assert check_unit_coverage(_sheet("total_2025", [1300, 1950]), spans) == []

    def test_single_unit_is_not_a_spread(self):
        spans = unit_estimate_spans([
            {"metric": "k", "unit_label": "only", "value": [2, 4]},
        ])
        assert check_unit_coverage(_sheet("k", [50, 60]), spans) == []

    def test_metric_with_no_unit_position_is_untouched(self):
        spans = unit_estimate_spans([
            {"metric": "other", "unit_label": "a", "value": 1},
            {"metric": "other", "unit_label": "b", "value": 2},
        ])
        assert check_unit_coverage(_sheet("unpolled", [999, 1000]), spans) == []

    def test_no_spans_is_a_no_op(self):
        assert check_unit_coverage(_sheet("k", [1, 2]), {}) == []

    def test_negative_values_work(self):
        # the luxury case lives near zero and crosses it
        spans = unit_estimate_spans([
            {"metric": "g", "unit_label": "a", "value": [-19, -17]},
            {"metric": "g", "unit_label": "b", "value": [-5, 1]},
        ])
        assert check_unit_coverage(_sheet("g", [3, 5]), spans)          # above
        assert check_unit_coverage(_sheet("g", [-19, -12]), spans)      # clips
        assert check_unit_coverage(_sheet("g", [-19, 1]), spans) == []  # spans
