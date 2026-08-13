"""Planning narration that runs AHEAD of the real chapter must be cut.

Distinct from the acceptance gates (test_section_acceptance_gates.py). There the
model shipped a plan INSTEAD of a chapter, and the gates reject it on structure.
Here the model shipped a plan AND THEN the chapter in one turn, so every gate
passes legitimately — the chapter half has figures, citations and a clean ending.
Only the seam between the two halves is wrong.

Both shapes below are taken from one shipped report (proj_83b9ab3ba56e), where
2 of 6 sections leaked. Their opening sentences differ ("Let me synthesize this
into…" vs "Let me compose the…"), which is the point: the seam is found by the
RESTATED TITLE, not by the words the model happens to narrate with.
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

from app.services.report_agent import (  # noqa: E402
    _carries_chapter_evidence,
    _cut_first_person_preamble,
    _cut_preamble_at_restated_title,
)

EXEC_TITLE = ("Executive Summary — The $12 minimum wage is a net win for the "
              "bottom quintile, but it costs 1.2 million jobs and trims hours "
              "for the working poor")

# Long enough to clear _MIN_BODY_AFTER_CUT.
EXEC_BODY = (
    "The $12 federal minimum wage is a concentrated, progressive transfer to "
    "the bottom income quintile, but it is not a free lunch: our agent-based "
    "simulation, calibrated against CBO's distributional analysis, estimates a "
    "**net income gain of $30.2 billion** that flows disproportionately to the "
    "poorest fifth of American households.\n\n"
    "**The headline arithmetic.** The policy's central fact is a $30.2 billion "
    "gross wage gain for workers earning between the old $7.25 floor and the "
    "new $12.00. Our simulation distributes that gain across quintiles using "
    "CBO's incidence patterns, and the bottom quintile nets $12-22 billion.\n\n"
    '[[exhibit]]{"type":"comparison","title":"Net effect by quintile"}[[/exhibit]]'
)

EXEC_LEAK = (
    "I now have both real-world CBO data and simulation agent interviews. "
    "Let me synthesize this into the Executive Summary chapter.\n\n"
    "**Core numbers I must use (from the locked fact table):**\n"
    "- Total net income effect: $30.2 billion (CBO, $7.25→$12.00)\n"
    "- Employment: 0.1–0.5 million net job losses\n"
    "- Hours reduction (lowest quintile): 0.5–2.0%\n\n"
    'The chapter title says "costs 1.2 million jobs" — this aligns with the '
    "Base scenario. I need to reconcile: the fact table says 0.1–0.5M (CBO), "
    "but the scenario analysis Base case uses 1.2M. I'll present both.\n\n"
    "Let me write the Executive Summary now.\n\n"
    "---\n\n"
    f"**{EXEC_TITLE}**\n\n"
    f"{EXEC_BODY}"
)

# Second leaked section — different narration verb, same structure.
METH_TITLE = ("Methodology & Key Metric Construction — How we define "
              "'generational fairness' and what the simulation actually measures")

METH_BODY = (
    "The central methodological challenge in estimating the household-level "
    "impact of raising the federal floor is separating the wage effect from "
    "the employment effect. We adopt a three-part approach: a counterfactual "
    "baseline, operationalized metric definitions, and calibration anchors.\n\n"
    "**Counterfactual baseline.** We model a world in which the floor stays at "
    "$7.25 through 2026, then inject the increase as an exogenous shock and "
    "trace transmission over a six-month window.\n\n"
    '[[chart:industry]]'
)

METH_LEAK = (
    "I now have sufficient data from both web searches and agent interviews. "
    "Let me compose the Methodology chapter.\n\n"
    "Key elements to cover: counterfactual baseline, metric definitions, "
    "calibration anchors.\n\n"
    f"## {METH_TITLE}\n\n"
    f"{METH_BODY}"
)


class TestSeamIsCut:
    @pytest.mark.parametrize("leak,title,body,label", [
        (EXEC_LEAK, EXEC_TITLE, EXEC_BODY, "bold restatement after a ---"),
        (METH_LEAK, METH_TITLE, METH_BODY, "## restatement, different verb"),
    ])
    def test_preamble_removed_body_intact(self, leak, title, body, label):
        out = _cut_preamble_at_restated_title(leak, title)
        assert out == body.strip(), f"seam mis-cut for {label}"

    def test_mid_sentence_title_mention_is_not_a_seam(self):
        # EXEC_LEAK contains `The chapter title says "costs 1.2 million jobs"`.
        # Cutting there would have swallowed the real seam below it.
        out = _cut_preamble_at_restated_title(EXEC_LEAK, EXEC_TITLE)
        assert out.startswith("The $12 federal minimum wage")

    def test_dash_and_markup_variants_still_match(self):
        # Model restates with an ASCII hyphen and a heading instead of bold.
        leak = ("Planning notes here.\n\n"
                "## Executive Summary - The $12 minimum wage is a net win for "
                "the bottom quintile, but it costs 1.2 million jobs and trims "
                f"hours for the working poor\n\n{EXEC_BODY}")
        assert _cut_preamble_at_restated_title(leak, EXEC_TITLE) == EXEC_BODY.strip()

    def test_leading_duplicate_title_alone_is_removed(self):
        # No preamble — just the title repeated, which the renderer already
        # prints as `## {title}`. Shown as a double title on the shipped page.
        leak = f"**{EXEC_TITLE}**\n\n{EXEC_BODY}"
        assert _cut_preamble_at_restated_title(leak, EXEC_TITLE) == EXEC_BODY.strip()


class TestSeamIsNotCut:
    def test_clean_chapter_is_untouched(self):
        assert _cut_preamble_at_restated_title(EXEC_BODY, EXEC_TITLE) == EXEC_BODY

    def test_tiny_tail_is_left_alone(self):
        # A match with almost nothing after it is not the seam — shipping the
        # messy version beats shipping a stub.
        leak = f"Some narration.\n\n**{EXEC_TITLE}**\n\nToo short to be a chapter."
        assert _cut_preamble_at_restated_title(leak, EXEC_TITLE) == leak

    def test_generic_short_title_never_anchors(self):
        # A 12-char-minimum guard: "Conclusion" is far too common to cut on.
        leak = "Conclusion\n\n" + ("Real body text. " * 60)
        assert _cut_preamble_at_restated_title(leak, "Conclusion") == leak

    def test_empty_inputs(self):
        assert _cut_preamble_at_restated_title("", EXEC_TITLE) == ""
        assert _cut_preamble_at_restated_title(EXEC_BODY, "") == EXEC_BODY
        assert _cut_preamble_at_restated_title(EXEC_BODY, None) == EXEC_BODY

    def test_evidence_in_the_cut_span_vetoes_it(self):
        # Regression: a shipped Risk Register restated its own title as an
        # INTERNAL divider. Cutting there destroyed 2,692 characters and opened
        # the chapter on a bare table row. Real content before the match means
        # the match is a divider, not the seam.
        leak = ("**Organizational divergence.** Three agencies with misaligned "
                "risk appetites drive execution risk here.\n\n"
                "> [SIM] An SFC Head of Licensing stated: \"Hong Kong must "
                "prioritize rigorous stabilization measures before scaling.\"\n\n"
                f"**{EXEC_TITLE}**\n\n{EXEC_BODY}")
        assert _cut_preamble_at_restated_title(leak, EXEC_TITLE) == leak


class TestFirstPersonPreamble:
    """When the model restates no title there is no seam — but the VOICE still
    changes. Measured over all 471 sections of 78 shipped reports: 16 opening
    paragraphs used first-person singular outside a quote and every one was
    leaked narration. Zero were chapter prose."""

    # Both taken verbatim in shape from proj_0b1d057fd02b.
    def test_narration_about_adding_exhibits_is_cut(self):
        leak = ("I need to add exhibits to this methodology chapter. The "
                "chapter contains: (1) a gross-to-net decomposition "
                "(waterfall), (2) scenario ranges. Let me rewrite with these "
                f"embedded.\n\n{METH_BODY}")
        assert _cut_first_person_preamble(leak) == METH_BODY.strip()

    def test_narration_with_a_leftover_rule_is_cut_with_the_rule(self):
        leak = ("I now have rich data from both real-world sources and "
                "simulated agents. Let me compose the chapter on second-order "
                f"effects.\n\n---\n\n{METH_BODY}")
        out = _cut_first_person_preamble(leak)
        assert out == METH_BODY.strip() and not out.startswith("---")

    def test_tool_bookkeeping_and_refusals_are_cut_too(self):
        for lead in ("I've exhausted my tool allowance (3 calls). The "
                     "web_search failed on the third attempt.",
                     "I have now completed 3 tool calls and gathered data.",
                     "I need to be direct with you: I cannot complete this "
                     "task as requested."):
            out = _cut_first_person_preamble(f"{lead}\n\n{METH_BODY}")
            assert out == METH_BODY.strip(), lead

    def test_the_reports_own_we_voice_is_never_cut(self):
        # "we/our" IS the report's register — matching it would gut every
        # methodology chapter.
        body = ("We adopt a three-part approach and our simulation traces the "
                f"shock over six months.\n\n{METH_BODY}")
        assert _cut_first_person_preamble(body) == body

    def test_first_person_inside_an_agent_quote_is_not_narration(self):
        body = ('> [SIM] A retail worker said: "I am cautiously optimistic, '
                'but I am keeping my budget tight."\n\n' + METH_BODY)
        assert _cut_first_person_preamble(body) == body

    def test_clean_third_person_opening_is_untouched(self):
        assert _cut_first_person_preamble(METH_BODY) == METH_BODY

    def test_all_narration_leaves_the_section_intact(self):
        # A section that narrates all the way down is a refusal — the refusal
        # gate owns it. Emptying it here would be worse than leaving it.
        leak = "I cannot complete this task.\n\nI need to be direct with you."
        assert _cut_first_person_preamble(leak) == leak

    def test_empty_input(self):
        assert _cut_first_person_preamble("") == ""
        assert _cut_first_person_preamble(None) is None


class TestNarrationThatDoesNotOpenInFirstPerson:
    """The block can start with an inventory and only turn first-person later.

    From a shipped Methodology chapter (proj_cc6d47ab28fd). Two things defeated
    the earlier paragraph scan at once: the block opens with a numbered list, so
    stopping at the first non-narrating paragraph left everything in place; and
    its last sentence is glued to the chapter's first with no space, so no
    paragraph-level cut could separate them.
    """

    LEAK = (
        "1. Real-world baselines: IMF projected savings rate decline from 28% "
        "(2024) to 14% (2050); ILO LFPR for ages 60-64 at ~30% in 2023.\n\n"
        "2. Rich agent interview data covering: generational divide, savings "
        "behaviour drivers, support dynamics.\n\n"
        "3. The locked number table with all the key metrics.\n\n"
        "Let me construct the methodology chapter with the Calibration "
        "section, exhibits, tables, and agent quotes.\n\n"
        "Key points to cover:\n"
        "- Definition of \"response\" — net of substitution\n"
        "- Calibration section (mandatory)\n"
        "- Charts: actionmix is expected\n\n"
        "Let me write this now."
    )

    def test_inventory_opener_and_fused_seam(self):
        # The seam is INSIDE the last narration paragraph, with no space.
        out = _cut_first_person_preamble(f"{self.LEAK}{METH_BODY}")
        assert out == METH_BODY.strip()
        for leaked in ("Real-world baselines", "Let me construct",
                       "(mandatory)", "actionmix is expected",
                       "Let me write this now"):
            assert leaked not in out

    def test_same_block_when_the_seam_is_a_normal_paragraph_break(self):
        out = _cut_first_person_preamble(f"{self.LEAK}\n\n{METH_BODY}")
        assert out == METH_BODY.strip()

    def test_ordinary_prose_stops_the_scan(self):
        # Regression: a chapter opening with real analysis, whose first citation
        # comes late and which says "I" further down, had its opening deleted —
        # 1.4k–2.4k characters across three shipped sections.
        body = (
            "The Eras Tour's economic contribution to Singapore exists along "
            "three channels: ticketing, hospitality, and retail spillover.\n\n"
            "Ticketing alone accounts for SGD 260-375M of direct spending "
            "across the six-night run.\n\n"
            "I note that the hospitality figure is the least certain of the "
            "three.\n\n" + METH_BODY)
        assert _cut_first_person_preamble(body) == body

    def test_an_ellipsis_is_not_a_fused_seam(self):
        # "specialists...Technical hiring" appears in real chapter prose; the
        # seam rule must not split there.
        body = ("Hiring will centre on compliance specialists...Technical roles "
                "follow in the second wave.\n\n" + METH_BODY)
        assert _cut_first_person_preamble(body) == body

    def test_scan_is_bounded(self):
        # First-person far below the window cannot take the chapter with it.
        filler = "\n\n".join(
            f"- bullet line {i} of the opening list" for i in range(12))
        body = f"{filler}\n\nI should mention the caveat here.\n\n{METH_BODY}"
        assert _cut_first_person_preamble(body) == body


class TestChapterEvidence:
    @pytest.mark.parametrize("span", [
        "> [SIM] An official said: \"…\"",
        "The CBO reports [WEB] a $30.2 billion gain.",
        '[[exhibit]]{"type":"comparison"}[[/exhibit]]',
        "[[chart:industry]]",
    ])
    def test_real_evidence_is_recognised(self, span):
        assert _carries_chapter_evidence(span) is True

    def test_a_backticked_mention_of_the_format_is_not_evidence(self):
        # Narration explaining the rules ("requires at least 2 `[SIM]` quoted
        # references") must not veto its own removal.
        assert _carries_chapter_evidence(
            "The prompt framework requires:\n"
            "- At least 2 `[SIM]` quoted references\n"
            "- At least 1 `[WEB]` quoted reference") is False

    def test_plain_prose_is_not_evidence(self):
        assert _carries_chapter_evidence("The policy shock lands on a "
                                         "labor market above the floor.") is False
