"""A waterfall's closing bar must equal the sum of the bars before it.

This is the one figure whose correctness is decidable without asking a model,
and shipped reports got it wrong three times in nine attempts:

    100 −6.5 −5 = 88.5, closing bar printed 82.5   (Executive Summary, flagship)
    25 −8 −7 +10 = 20,  closing bar printed 4
    25 −7.5 −5 +12.5 = 25, closing bar printed 4

The first was bent to land inside an "80–85%" range asserted elsewhere in the
same paragraph, and the prose walked the reader through the same arithmetic.
The consistency audit never caught any of them: it compares report numbers with
the fact sheet, not the report with itself.
"""

import json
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

from app.services.report_agent import (  # noqa: E402
    _waterfall_arithmetic_errors,
)


def _block(series, **extra):
    spec = {"type": "waterfall", "title": "T", "series": series}
    spec.update(extra)
    return f"Prose before.\n\n[[exhibit]]\n{json.dumps(spec)}\n[[/exhibit]]\n\nProse after."


def _step(label, n, total=False):
    s = {"label": label, ("value" if total else "delta"): n}
    if total:
        s["isTotal"] = True
    return s


class TestBrokenArithmeticIsCaught:
    def test_the_shipped_executive_summary_chart(self):
        errs = _waterfall_arithmetic_errors(_block([
            _step("Gross labour-supply effect", 100),
            _step("Young-worker substitution", -6.5),
            _step("Elder-care burden", -5),
            _step("Net fiscal gain (Base)", 82.5, total=True),
        ]))
        assert len(errs) == 1
        assert "88.5" in errs[0] and "82.5" in errs[0]

    def test_a_total_off_by_five_times(self):
        errs = _waterfall_arithmetic_errors(_block([
            _step("Gross wage bill", 25),
            _step("Hours cut", -8),
            _step("Price pass-through", -7),
            _step("Transfer offset", 10),
            _step("Bottom-quintile net gain", 4, total=True),
        ]))
        assert len(errs) == 1 and "20" in errs[0]

    def test_every_broken_chart_in_a_section_is_reported(self):
        text = _block([_step("A", 10), _step("B", -2), _step("T", 3, total=True)]) \
            + "\n\n" + _block([_step("C", 50), _step("D", -5), _step("U", 9, total=True)])
        assert len(_waterfall_arithmetic_errors(text)) == 2


class TestCorrectChartsPass:
    def test_exact_match(self):
        assert _waterfall_arithmetic_errors(_block([
            _step("Gross", 100), _step("Sub", -6.5), _step("Care", -5),
            _step("Net", 88.5, total=True),
        ])) == []

    @pytest.mark.parametrize("stated", [88.0, 89.0, 88.5])
    def test_rounded_labels_are_tolerated(self, stated):
        # Steps are printed rounded, so the closing bar may be off by a hair.
        assert _waterfall_arithmetic_errors(_block([
            _step("Gross", 100), _step("Sub", -6.5), _step("Care", -5),
            _step("Net", stated, total=True),
        ])) == []

    def test_tolerance_scales_with_magnitude(self):
        # 2% of 10,000 is 200, so a 150 gap on a large chart is rounding.
        assert _waterfall_arithmetic_errors(_block([
            _step("Gross", 10000), _step("Leak", -1000),
            _step("Net", 9150, total=True),
        ])) == []
        assert _waterfall_arithmetic_errors(_block([
            _step("Gross", 10000), _step("Leak", -1000),
            _step("Net", 7000, total=True),
        ])) != []


class TestAmbiguousShapesAreSkipped:
    def test_no_closing_total_is_not_checked(self):
        assert _waterfall_arithmetic_errors(_block([
            _step("A", 10), _step("B", -2), _step("C", 3),
        ])) == []

    def test_multiple_totals_are_not_checked(self):
        # Opening balance + closing balance has no single unambiguous identity.
        assert _waterfall_arithmetic_errors(_block([
            _step("Opening", 100, total=True), _step("Move", -10),
            _step("Closing", 90, total=True),
        ])) == []

    def test_a_non_numeric_step_is_not_checked(self):
        assert _waterfall_arithmetic_errors(_block([
            _step("A", 10), {"label": "B", "delta": "n/a"},
            _step("T", 3, total=True),
        ])) == []

    def test_too_few_steps(self):
        assert _waterfall_arithmetic_errors(_block([
            _step("A", 10), _step("T", 99, total=True),
        ])) == []


class TestOtherContentIsIgnored:
    @pytest.mark.parametrize("text", [
        "", None,
        "Plain chapter prose with numbers 100, 6.5 and 82.5 in it.",
        "[[exhibit]]\n{not json at all}\n[[/exhibit]]",
        "[[chart:industry]]",
    ])
    def test_no_false_positives(self, text):
        assert _waterfall_arithmetic_errors(text) == []

    def test_other_exhibit_types_are_untouched(self):
        spec = {"type": "comparison", "title": "T",
                "series": [{"label": "A", "lo": 1, "hi": 2}]}
        assert _waterfall_arithmetic_errors(
            f"[[exhibit]]{json.dumps(spec)}[[/exhibit]]") == []
