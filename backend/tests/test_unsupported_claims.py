"""Claims a report cannot back: contradicted shape words, invented method detail.

Both come from one read of a shipped report, and both turned out to be broader
than that report:

  * "LFPR response is U-shaped, peaking at 60-64" titled a chart whose middle
    band was the HIGHEST — an inverted U, contradicted by its own subtitle.
  * "the central tendency of 1,000 stochastic draws" described a Monte Carlo run
    that never happened. Measured over 512 shipped sections, draw counts and
    solver language appear in 7 sections across 4 reports — every report that
    selected an analytical lens.

The pipeline runs an agent-based simulation and synthesises the result. There is
no sampler, no solver, no input-output table.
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
    _fabricated_method_claims,
    _shape_claim_errors,
)

LENSES = ["io", "cge", "mc"]


def _cmp(title, bands):
    """A `comparison` exhibit: bands is [(label, lo, hi), …]."""
    spec = {"type": "comparison", "title": title, "series": [
        {"label": l, "lo": lo, "hi": hi} for l, lo, hi in bands]}
    return f"Prose.\n\n[[exhibit]]{json.dumps(spec)}[[/exhibit]]\n\nMore prose."


class TestShapeClaims:
    def test_the_shipped_chart_is_rejected(self):
        # Verbatim from proj_cc6d47ab28fd's Executive Summary.
        errs = _shape_claim_errors(_cmp(
            "LFPR response is U-shaped, peaking at 60–64 not at the statutory margin",
            [("55–59", 2, 4), ("60–64", 3, 6), ("65–69", 1, 2)]))
        assert len(errs) == 1 and "U-shaped" in errs[0]

    def test_overlapping_bands_forbid_any_shape_word(self):
        # Correcting "U" to "inverted U" would swap one over-claim for another:
        # three overlapping intervals do not establish a shape at all.
        for word in ("U-shaped", "inverted U", "hump-shaped"):
            errs = _shape_claim_errors(_cmp(
                f"Response is {word}", [("a", 2, 4), ("b", 3, 6), ("c", 1, 2)]))
            assert len(errs) == 1, word
            assert "重叠" in errs[0]

    def test_separated_bands_with_the_wrong_word_are_rejected(self):
        # No overlap, so the shape IS resolved — and it is a peak, not a trough.
        errs = _shape_claim_errors(_cmp(
            "Clearly U-shaped", [("a", 1, 2), ("b", 8, 9), ("c", 3, 4)]))
        assert len(errs) == 1 and "倒 U" in errs[0]

    def test_separated_bands_with_the_right_word_pass(self):
        assert _shape_claim_errors(_cmp(
            "A genuine U-shape", [("a", 8, 9), ("b", 1, 2), ("c", 7, 8)])) == []
        assert _shape_claim_errors(_cmp(
            "An inverted U", [("a", 1, 2), ("b", 8, 9), ("c", 3, 4)])) == []

    def test_no_shape_word_is_never_checked(self):
        assert _shape_claim_errors(_cmp(
            "LFPR rises most in the 60-64 band",
            [("a", 2, 4), ("b", 3, 6), ("c", 1, 2)])) == []

    def test_specs_without_ordered_bands_are_skipped(self):
        # scenario_range carries name+data, not lo/hi — no single ordering.
        spec = {"type": "scenario_range", "title": "U-shaped thing",
                "series": [{"name": "Bull", "data": [[1, 2], [3, 4]]}]}
        assert _shape_claim_errors(f"[[exhibit]]{json.dumps(spec)}[[/exhibit]]") == []

    def test_too_few_bands_to_have_an_interior(self):
        assert _shape_claim_errors(_cmp(
            "U-shaped", [("a", 1, 2), ("b", 8, 9)])) == []

    @pytest.mark.parametrize("text", ["", None, "plain prose, no exhibit",
                                      "[[exhibit]]{broken json[[/exhibit]]"])
    def test_no_false_positives(self, text):
        assert _shape_claim_errors(text) == []


class TestFabricatedMethodDetail:
    @pytest.mark.parametrize("claim", [
        "each scenario is the central tendency of 1,000 stochastic draws",
        "we ran 10,000 draws over pension adequacy",
        "Monte Carlo runs: 500 per scenario",
        "the model solves for equilibrium wages across skill tiers",
    ])
    def test_execution_detail_is_rejected(self, claim):
        assert _fabricated_method_claims(claim, LENSES)

    @pytest.mark.parametrize("ok", [
        "An input-output lens makes the sectoral transmission visible.",
        "Read through a CGE lens, the wage channel is the one to watch.",
        "The simulation ran 39 simulated people over 2 rounds.",
        "Uncertainty is expressed as scenario ranges, not confidence intervals.",
    ])
    def test_lens_framing_without_execution_detail_passes(self, ok):
        assert _fabricated_method_claims(ok, LENSES) == []

    def test_naming_a_method_the_reader_never_selected(self):
        errs = _fabricated_method_claims(
            "Our CGE modelling shows the wage channel dominates.", [])
        assert len(errs) == 1 and "CGE" in errs[0]

    def test_the_same_sentence_is_fine_when_the_lens_was_selected(self):
        assert _fabricated_method_claims(
            "Read through a CGE lens, the wage channel dominates.", LENSES) == []

    @pytest.mark.parametrize("text", ["", None])
    def test_empty_input(self, text):
        assert _fabricated_method_claims(text, LENSES) == []
        assert _fabricated_method_claims(text, []) == []
