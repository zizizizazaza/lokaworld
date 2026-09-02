"""A report must not claim a statistical source the run never had.

This is the worst defect the pipeline can ship, because it manufactures
credibility rather than merely overstating: a reader told the simulated public
came from microdata weighs every subgroup number accordingly.

The prompt already opens with the fact, verbatim:

    **Basis**: NO statistical source — demographics were estimated by a model.
    Treat every subgroup statement as unverified and say so.

and two of three shipped runs still wrote "The simulated public in this run was
drawn from statistical microdata", inverting the single most important line in
the block. An instruction that explicit failing that often will not be fixed by
a firmer instruction, so it is a gate.

A likely accelerant: the country-neutral strata introduced for unanchored runs
are named income_quintile / settlement_type / employment_status, which read like
survey variables. The one run that got it right had only "region".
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
    _unsourced_population_claims as check,
)

UNSOURCED = ("**Basis**: NO statistical source — demographics were estimated "
             "by a model. Treat every subgroup statement as unverified.")
ANCHORED = ("**Basis**: 200,000 weighted records sampled from us_pums_2023_1yr "
            "(2023), persons aged 20+. 42 simulated people were drawn from it.")

# Verbatim from the two runs that got it wrong.
BAD_1 = ("**Population evidence and its limits** The simulated public component "
         "of this exercise was drawn from statistical microdata (source and "
         "vintage as locked in the fact sheet), with a subset of the agents.")
BAD_2 = ("**Population evidence and calibration** The simulated public in this "
         "run was drawn from statistical microdata (employment status, income "
         "quintile, and settlement type), with 98 simulated agents total.")
# Verbatim from the run that got it right.
GOOD = ("**Population evidence basis.** The simulated public was drawn from a "
        "model-estimated demographic composition (no statistical source; the "
        "subgroup shares below the reporting threshold are directional only).")


class TestTheShippedInversions:
    @pytest.mark.parametrize("text", [BAD_1, BAD_2])
    def test_both_are_caught(self, text):
        errs = check(text, UNSOURCED)
        assert len(errs) == 1
        assert "没有任何统计数据源" in errs[0]

    def test_the_honest_wording_passes(self):
        assert check(GOOD, UNSOURCED) == []

    def test_the_error_quotes_the_offending_phrase(self):
        assert "statistical microdata" in check(BAD_2, UNSOURCED)[0]


class TestOtherSourceClaims:
    @pytest.mark.parametrize("phrase", [
        "drawn from census data",
        "sampled from official statistics",
        "taken from the ACS",
        "derived from PUMS records",
        "constructed from microdata",
        "built from a population register",
        "drawn from UN population data",
        "sampled from statistical sources",
    ])
    def test_each_is_caught(self, phrase):
        assert check(f"The simulated public was {phrase} for this run.",
                     UNSOURCED)


class TestHonestWordingIsNotPunished:
    @pytest.mark.parametrize("text", [
        "The public was drawn from a model-estimated composition.",
        "Agents were drawn from estimated marginals, not from microdata.",
        "The public was drawn from synthetic demographics.",
        "Demographics were drawn from assumed distributions.",
        "There is no statistical source for these demographics.",
        "No census or microdata underpins the subgroup shares.",
        "The simulated public was drawn from LLM-estimated marginals.",
    ])
    def test_no_false_positive(self, text):
        assert check(text, UNSOURCED) == []


class TestAnchoredRunsAreUntouched:
    @pytest.mark.parametrize("text", [BAD_1, BAD_2,
                                      "Agents were drawn from census data."])
    def test_a_real_source_may_be_described(self, text):
        # When the run IS anchored, saying so is correct, not a defect.
        assert check(text, ANCHORED) == []

    def test_no_population_block_means_no_gate(self):
        assert check(BAD_2, None) == []
        assert check(BAD_2, "") == []

    def test_an_unrecognised_basis_line_does_not_fire(self):
        # Fail open: only the explicit "NO statistical source" line arms this.
        assert check(BAD_2, "**Basis**: something else entirely") == []


class TestDegenerateInput:
    @pytest.mark.parametrize("text", [None, "", "   "])
    def test_empty_text(self, text):
        assert check(text, UNSOURCED) == []

    def test_the_phrase_must_span_one_sentence(self):
        # A period between the verb and the source means they are not one claim.
        assert check("The public was drawn from the pool. Census data is "
                     "unavailable for this region.", UNSOURCED) == []


class TestTheGateIsWired:
    SRC = (Path(__file__).resolve().parents[1]
           / "app" / "services" / "report_agent.py")

    def test_it_joins_the_claim_gate(self):
        src = self.SRC.read_text(encoding="utf-8").replace("\r\n", "\n")
        assert "_unsourced_population_claims(\n" in src
        # Asserted on the ARGUMENT, not on the closing parens: the gate is a
        # growing sum of checks (the cross-currency calibration guard joined it
        # in 2026-09), so the punctuation after this call moves whenever another
        # term is appended. `self.population_md` is what actually matters — it is
        # what makes this check know whether a statistical source exists.
        assert "self.population_md)" in src
        assert "_claim_errors = (" in src

    def test_the_retry_says_what_to_write_instead(self):
        src = self.SRC.read_text(encoding="utf-8")
        assert "model-estimated" in src
        assert "income_quintile" in src, \
            "the retry should name the strata that mislead the model"
