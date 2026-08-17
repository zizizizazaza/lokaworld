"""A chapter title states one conclusion, with the qualifier that makes it true.

The planner is told to write McKinsey-style action titles and was never told how
long one may be, so a shipped chapter carried three findings in 25 words:

    Core Findings — Labor supply rises but with a U-shaped age response; savings
    increase most among 50-59 year-olds, while support is highest among urban,
    educated, and higher-income households

The middle clause states the OPPOSITE of the chapter's finding: the savings rate
falls 1-3pp, and the 50-59 rise is a compositional detail. That is what stuffing
costs — the qualifier is the first thing dropped to make room for finding number
two, and the qualifier was what made the claim true.

Calibrated against all 512 titles of 79 shipped reports: median conclusion clause
is 8 words and 92% are already within the bar, so this targets the tail.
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
    _bare_outline_titles,
    _overlong_outline_titles,
)


def _sec(title):
    return type("_S", (), {"title": title})


def _check(title):
    return _overlong_outline_titles([_sec(title)])


class TestStuffedTitlesAreRejected:
    def test_the_shipped_three_finding_title(self):
        errs = _check(
            "Core Findings — Labor supply rises but with a U-shaped age "
            "response; savings increase most among 50-59 year-olds, while "
            "support is highest among urban, educated, and higher-income "
            "households")
        assert len(errs) == 1 and "25 词" in errs[0]

    def test_three_claims_strung_together_even_when_short(self):
        errs = _check("Scenario Analysis — Bull holds; Base drifts; Bear breaks")
        assert len(errs) == 1 and "3 个结论" in errs[0]

    def test_long_clause_without_any_separator(self):
        # Length alone is enough — no semicolon or "while" needed. Rewritten
        # when the cap moved 15 → 20: the original example was 17 words, which
        # the recalibrated rule passes on purpose (16-18 is where the clean
        # single-claim titles live). The defect it stands for is a noun-pile
        # long enough that the UI truncates it.
        errs = _check(
            "Situation Assessment: The Policy Shock and the Households It Hits "
            "and Who Earns Between Seven and Twelve Dollars Today Across Every "
            "Region the Survey Reached")
        assert len(errs) == 1 and "超过" in errs[0]


class TestGoodTitlesPass:
    @pytest.mark.parametrize("title", [
        # All three are real shipped titles that an earlier, stricter rule
        # rejected. A single contrast IS often the finding.
        "Executive Summary — Reform Gains Fade for Older Workers, While "
        "Younger Households See Net Benefits",
        "Core Findings — Federal receipts surge and fade; provincial and "
        "municipal governments absorb structural shortfall",
        "Recommendations: Three-Pillar Action Plan – Maximize Economic Capture "
        "While Aligning Organizational Incentives",
        # The corrected form of the failing title.
        "Core Findings — The largest participation gain is in the 60-64 band",
        # A qualifier kept in place is exactly what we want to allow room for.
        "Core Findings — The savings rate falls, but the 50-59 cohort saves more",
    ])
    def test_not_rejected(self, title):
        assert _check(title) == []

    def test_a_title_with_no_conclusion_clause_is_not_this_check(self):
        # That is _bare_outline_titles' job; this one has nothing to measure.
        assert _check("Executive Summary") == []
        assert _bare_outline_titles([_sec("Executive Summary")]) != []

    def test_chinese_titles_are_measured_too(self):
        assert _check("Core Findings — 劳动供给的增量集中在 60-64 岁，而非新法定年龄边界") == []

    @pytest.mark.parametrize("title", ["", None, "—", "Core Findings —"])
    def test_degenerate_input(self, title):
        assert _check(title) == []


class TestBothChecksCoexist:
    def test_a_bare_title_is_not_also_flagged_as_overlong(self):
        assert _check("Methodology") == []

    def test_several_sections_are_reported_together(self):
        secs = [_sec("Core Findings — Bull holds; Base drifts; Bear breaks"),
                _sec("Executive Summary — a clean single conclusion here"),
                _sec("Implications — A; B; C")]
        assert len(_overlong_outline_titles(secs)) == 2
