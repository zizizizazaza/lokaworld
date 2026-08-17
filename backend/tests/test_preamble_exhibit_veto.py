"""A bare `[[exhibit]]` in narration must not protect that narration.

Issue #1 again — the model's planning notes printed as the chapter — reaching
production through a hole in the fix for it. Shipped chapter 7:

    Now I'll write the "Implications for Decision-Makers" chapter with the
    organizational roll-up required by the report structure. The chapter must:

    1. Aggregate positions per ministry (bottom-up: sub-unit → department → …)
    …
    5. Include at least one [[exhibit]], one markdown table, and 2+ agent quotes
    6. Include the expected chart: topvoices

    Let me structure this around the core tension: …

The first paragraph was cut correctly. Then the numbered list tripped
`_carries_chapter_evidence` — because item 5 contains the literal string
`[[exhibit]]` — and that veto exists to STOP the scan on the belief the chapter
proper has begun. So the scan stopped, the list and the "Let me structure this"
paragraph both survived, and the chapter opened on "1. Aggregate positions per
ministry".

The veto's docstring anticipated this class and handled it only for BACKTICKED
mentions ("requires at least 2 `[SIM]` quoted references"). Nothing obliges the
model to use backticks, and here it did not.

Discriminator, measured over 105 shipped reports: 194 exhibit markers are
followed by their JSON payload, exactly 1 is not, and that one is itself leaked
narration. [SIM]/[WEB] are deliberately left alone — 268 of them sit inline in
real prose against 1630 in blockquotes, so requiring a blockquote would discard
real citations.
"""

import re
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
    _carries_chapter_evidence as carries,
    _cut_first_person_preamble as cut,
)

_BODY = "Real chapter prose continues for long enough to clear the floor. " * 20

# The shipped chapter 7, verbatim in shape.
SHIPPED = f'''Now I'll write the "Implications for Decision-Makers" chapter with the organizational roll-up required by the report structure. The chapter must:

1. Aggregate positions per ministry (bottom-up: sub-unit -> department -> whole organization)
2. Present each unit's stance with evidence from simulation actions
3. Explicitly name where units diverge and why
4. Use the locked numbers from the fact sheet
5. Include at least one [[exhibit]], one markdown table, and 2+ agent quotes
6. Include the expected chart: topvoices

Let me structure this around the core tension: net GDP lift justifies hosting, but the fiscal burden falls on the national government.

---

**The decision-relevant bottom line:** the net GDP lift of USD 38-48 billion justifies hosting on macroeconomic grounds.

{_BODY}'''


class TestTheShippedChapter:
    def test_the_planning_notes_are_gone(self):
        out = cut(SHIPPED)
        for leak in ("Now I'll write", "Let me structure",
                     "Aggregate positions", "The chapter must"):
            assert leak not in out, f"{leak!r} survived"

    def test_the_chapter_opens_on_its_own_first_sentence(self):
        assert cut(SHIPPED).strip().startswith("**The decision-relevant bottom line:**")

    def test_the_real_body_is_intact(self):
        out = cut(SHIPPED)
        assert "USD 38-48 billion" in out
        assert len(out) > 1000

    def test_the_leading_rule_goes_with_it(self):
        # The "---" divider belonged to the preamble, not the chapter.
        assert not cut(SHIPPED).strip().startswith("---")


class TestTheDiscriminator:
    def test_a_bare_marker_is_not_evidence(self):
        assert not carries("5. Include at least one [[exhibit]], one table")

    def test_a_marker_with_its_payload_is_evidence(self):
        assert carries('[[exhibit]]\n{"type":"comparison","title":"x"}')

    def test_whitespace_between_marker_and_payload_is_fine(self):
        assert carries('[[exhibit]]\n\n   {"type":"bar"}')

    def test_a_named_exhibit_with_payload_still_counts(self):
        assert carries('[[exhibit:margins]]\n{"type":"waterfall"}')

    @pytest.mark.parametrize("text", [
        "I need to include: - At least 1 [[exhibit]] (HARD CHECK)",
        "The chapter requires one [[exhibit]] and a table.",
        "Remember to add [[exhibit]] somewhere in this section.",
    ])
    def test_narration_naming_the_requirement(self, text):
        assert not carries(text)


class TestNothingElseWasLoosened:
    @pytest.mark.parametrize("text", [
        '[[chart:topvoices]]',
        '[[chart: actionmix]]',
        '[SIM] The EDB Director said: "the window is short"',
        '[WEB] Per Fortune Business Insights, default risks rose',
        '> [SIM] A Finance Ministry economist (simulated): "the gross numbers"',
        '> An ordinary blockquote',
    ])
    def test_still_evidence(self, text):
        assert carries(text), f"{text!r} stopped counting as evidence"

    def test_a_backticked_mention_is_still_excluded(self):
        # The original narrow fix, unchanged.
        assert not carries("requires at least 2 `[SIM]` quoted references")

    def test_a_real_exhibit_survives_a_preamble_cut(self):
        text = ('I have the data. Let me write this chapter now.\n\n'
                '[[exhibit]]\n{"type":"comparison","title":"Ministries diverge"}\n\n'
                'This chapter examines the divergence. ' + _BODY)
        out = cut(text)
        assert "[[exhibit]]" in out and "Ministries diverge" in out

    def test_prose_opening_with_a_citation_is_untouched(self):
        text = ('[SIM] The Finance Director set the frame: "debt service is the '
                'binding constraint."\n\n' + _BODY)
        assert cut(text) == text


class TestTheCorpusIsUnaffected:
    """The rule changed zero of 697 shipped sections when measured. Spot-check
    the shapes that measurement covered so a future tightening cannot quietly
    start eating them."""

    @pytest.mark.parametrize("text", [
        "## Situation Assessment — The event is a 3-year shock.\n\nKey figures follow.",
        "This chapter measures pass-through. The estimate is 40-70%.",
        "**Calibration**\n\n| Model | Observed |\n|---|---|\n| 5 | 6 |",
    ])
    def test_ordinary_openings_are_left_alone(self, text):
        assert cut(text + "\n\n" + _BODY) == text + "\n\n" + _BODY
