"""Overlong chapter titles are repaired in place, not re-prompted for.

The first design re-prompted for the WHOLE outline whenever any title ran long.
Measured on six shipped runs it fixed nothing: attempt 1 failed, attempt 2
failed, and attempt 3 shipped the violation regardless — 0/6, at the cost of two
extra LLM calls per report. Two failure modes drove that:

  * a rewrite that fixes title A may break title B. One run went 2 violations →
    3 across the retry.
  * the nudge contradicted itself — "fit in 15 words" AND "keep every qualifier".
    For a genuinely three-claim finding neither instruction can yield, and two
    runs returned a byte-identical title.

So the repair now takes only the offending titles, and a repair is refused
unless it actually passes. The limit also moved 15 → 20 after measuring 528
shipped clauses: 16-18 words is mostly clean single-claim work.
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
    _MAX_TITLE_CLAUSE_WORDS,
    _apply_title_repairs,
    _overlong_outline_titles,
    _shorten_title_prompt,
)


class _S:
    def __init__(self, title):
        self.title = title


def _flagged(title):
    return bool(_overlong_outline_titles([_S(title)]))


# Verbatim from shipped reports.
GOOD_16 = ("Core Findings — Job is the only milestone where the youngest and "
           "oldest diverge by more than 10 points")
GOOD_18 = ("Executive Summary — Energy shock cuts manufacturing margins by "
           "8–12%, lifts inflation 2–3 pts, and forces a central-bank trade-off")
STUFFED_25 = ("Core Findings — Labor supply rises but with a U-shaped age "
              "response; savings increase most among 50-59 year-olds, while "
              "support is highest among urban, educated households")
STUFFED_28 = ("Scenario Analysis — Bull (no job loss), Base (1.2M jobs lost), "
              "Bear (2.5M jobs lost): the net income gain flips negative for "
              "the bottom quintile in the bear case entirely")


class TestRecalibratedLimit:
    def test_the_limit_moved_to_twenty(self):
        assert _MAX_TITLE_CLAUSE_WORDS == 20

    def test_a_clean_sixteen_word_title_is_no_longer_flagged(self):
        # Single claim, and the "more than 10 points" qualifier is the finding.
        assert not _flagged(GOOD_16)

    def test_a_short_title_is_fine(self):
        assert not _flagged("Core Findings — Margins compress most in chemicals")

    def test_a_bare_title_with_no_clause_is_not_this_rule_s_job(self):
        assert not _flagged("Core Findings")

    def test_real_stuffing_is_still_caught_by_length(self):
        assert _flagged(STUFFED_28)

    def test_stuffing_is_caught_by_joins_even_under_the_word_cap(self):
        # This is why raising the cap is safe: two joins fails at any length.
        assert _flagged("Core Findings — A rises; B falls, while C holds")

    def test_the_thirty_word_regression_case_still_fails(self):
        # The title that motivated the rule: its middle clause stated the
        # opposite of the chapter's own finding.
        assert _flagged(STUFFED_25)

    def test_one_contrast_join_is_allowed(self):
        # "Reform gains fade for older workers, while younger households see
        # net benefits" — the contrast IS the finding.
        assert not _flagged("Executive Summary — Reform gains fade for older "
                            "workers, while younger households see net benefits")


class TestRepairsAreSpliced:
    def test_a_valid_repair_lands(self):
        s = _S(STUFFED_28)
        n = _apply_title_repairs(
            [s], [{"old": STUFFED_28,
                   "new": "Scenario Analysis — Net income gain flips negative "
                          "for the bottom quintile in the bear case"}])
        assert n == 1 and not _flagged(s.title)

    def test_other_sections_are_untouched(self):
        # The whole point: fixing one title cannot break another.
        good, bad = _S(GOOD_16), _S(STUFFED_28)
        _apply_title_repairs(
            [good, bad], [{"old": STUFFED_28,
                           "new": "Scenario Analysis — Gains flip negative in "
                                  "the bear case"}])
        assert good.title == GOOD_16

    def test_a_repair_that_still_violates_is_refused(self):
        s = _S(STUFFED_28)
        n = _apply_title_repairs([s], [{"old": STUFFED_28, "new": STUFFED_25}])
        assert n == 0 and s.title == STUFFED_28

    def test_dropping_the_type_word_is_refused(self):
        # The prefix is what the reader navigates by.
        s = _S(STUFFED_28)
        n = _apply_title_repairs(
            [s], [{"old": STUFFED_28, "new": "Gains flip negative in the bear case"}])
        assert n == 0 and s.title == STUFFED_28

    def test_a_changed_type_word_is_refused(self):
        s = _S(STUFFED_28)
        n = _apply_title_repairs(
            [s], [{"old": STUFFED_28,
                   "new": "Core Findings — Gains flip negative in the bear case"}])
        assert n == 0 and s.title == STUFFED_28

    def test_an_unknown_old_title_is_ignored(self):
        s = _S(GOOD_16)
        assert _apply_title_repairs(
            [s], [{"old": "Nothing like this", "new": "Core Findings — x"}]) == 0
        assert s.title == GOOD_16


class TestDegenerateRepairInput:
    @pytest.mark.parametrize("repairs", [None, [], [None], [{}],
                                         [{"old": "", "new": ""}],
                                         [{"old": STUFFED_28}],
                                         [{"new": "Core Findings — x"}]])
    def test_nothing_crashes_and_nothing_lands(self, repairs):
        s = _S(STUFFED_28)
        assert _apply_title_repairs([s], repairs) == 0
        assert s.title == STUFFED_28

    def test_no_sections(self):
        assert _apply_title_repairs([], [{"old": "a", "new": "b"}]) == 0


class TestRepairPrompt:
    def test_it_names_every_offender(self):
        p = _shorten_title_prompt([f"{STUFFED_28} — 结论小句 28 词", "X — 串了 3 个结论"])
        assert STUFFED_28 in p and "X — 串了 3 个结论" in p

    def test_it_carries_the_current_limit(self):
        assert str(_MAX_TITLE_CLAUSE_WORDS) in _shorten_title_prompt(["x"])

    def test_it_says_which_side_to_drop(self):
        # The old nudge demanded both brevity and every qualifier, so the model
        # changed nothing. The repair prompt has to break the tie.
        p = _shorten_title_prompt(["x"])
        assert "删掉次要结论" in p and "不要删限定词" in p

    def test_it_asks_for_the_old_new_shape(self):
        p = _shorten_title_prompt(["x"])
        assert '"old"' in p and '"new"' in p
