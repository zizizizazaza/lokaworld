"""A simulated speaker says so in its own attribution, not just via the badge.

The `[SIM]` marker renders as a small chip and readers do not reliably read it
as "this person does not exist". Measured over the 710 quotes of 84 shipped
reports, 79% of attributions carried no marker, and many name a real
organisation and post:

    > [SIM] The Singapore Tourism Board's Director of Event Marketing and
      Partnerships stated: "…"

That reads exactly like a real interview, and a report that gets forwarded
carries the misreading outside the document.

Repaired rather than rejected: unlike a waterfall total there is no judgement
about which side is wrong, and inserting the marker cannot change what the quote
means. Validated over the whole corpus — 383 lines rewritten, marker coverage
21%→75%, zero non-[SIM] lines touched and zero quote bodies altered.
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

from app.services.report_agent import _mark_simulated_speakers  # noqa: E402


class TestUnmarkedAttributionsGetTheMarker:
    def test_named_institution_and_post(self):
        # The case with consequences: this reads as a real interview.
        out = _mark_simulated_speakers(
            '> [SIM] Ministry of Human Resources and Social Security, Director '
            'of Pension Policy Division: "The phased implementation must be '
            'responsive."')
        assert "Division (simulated):" in out
        assert "The phased implementation must be responsive." in out

    def test_marker_goes_before_a_trailing_reporting_verb(self):
        out = _mark_simulated_speakers(
            '> [SIM] An economic strategist from EDB stated: "We calculated '
            'the multiplier."')
        assert "from EDB (simulated) stated:" in out

    @pytest.mark.parametrize("verb", [
        "noted", "observed", "countered", "concluded", "warned", "elaborated",
    ])
    def test_the_verb_family(self, verb):
        out = _mark_simulated_speakers(f'> [SIM] The venue operator {verb}: "x y z."')
        assert f"operator (simulated) {verb}:" in out

    def test_plain_attribution_takes_the_marker_at_the_end(self):
        out = _mark_simulated_speakers('> [SIM] A retail employer executive: "I would cut hours."')
        assert "executive (simulated):" in out

    def test_the_quote_body_is_never_touched(self):
        body = ('"We resolved the transport dispute by demonstrating — with '
                'actual passenger models — that: capacity held."')
        out = _mark_simulated_speakers(f'> [SIM] A transport official: {body}')
        assert body in out


class TestAlreadyMarkedIsLeftAlone:
    @pytest.mark.parametrize("attribution", [
        "A central bank official (interviewed in the simulation)",
        "CBO deputy director (simulation interview)",
        "A policy analyst in the simulation",
        "An older worker, simulated",
        "某地方政府代表（采访自模拟）",
    ])
    def test_no_double_marking(self, attribution):
        line = f'> [SIM] {attribution}: "a quote here."'
        assert _mark_simulated_speakers(line) == line


class TestUnparseableLinesAreLeftAlone:
    def test_quote_with_no_attribution_gets_no_invented_one(self):
        # A quarter of shipped quotes look like this. Inventing a speaker would
        # be worse than the badge on its own.
        line = '> [SIM] "Our industry recorded a 35-45% revenue uplift."'
        assert _mark_simulated_speakers(line) == line

    def test_web_quotes_are_untouched(self):
        line = '> [WEB] World Bank (https://worldbank.org/x): "GDP rises 1.8%."'
        assert _mark_simulated_speakers(line) == line

    def test_ordinary_prose_is_untouched(self):
        text = ("The simulation shows a rise.\n\n"
                "**Bold claim:** the number is 12.\n\n"
                "| a | b |\n|---|---|\n| 1 | 2 |")
        assert _mark_simulated_speakers(text) == text

    @pytest.mark.parametrize("text", ["", None, "no sim marker at all"])
    def test_degenerate_input(self, text):
        assert _mark_simulated_speakers(text) == text


class TestWholeSection:
    def test_only_the_sim_lines_change(self):
        src = ("Opening prose about the finding.\n\n"
               '> [SIM] The EDB Director stated: "Tourism receipts rose."\n\n'
               "Middle prose citing 12 percent.\n\n"
               '> [WEB] ILO (https://ilostat.ilo.org): "LFPR is 30%."\n\n'
               '> [SIM] A worker (simulated): "I keep my budget tight."\n\n'
               "Closing prose.")
        out = _mark_simulated_speakers(src)
        assert "Director (simulated) stated:" in out
        for unchanged in ("Opening prose about the finding.",
                          "Middle prose citing 12 percent.",
                          '> [WEB] ILO (https://ilostat.ilo.org): "LFPR is 30%."',
                          '> [SIM] A worker (simulated): "I keep my budget tight."',
                          "Closing prose."):
            assert unchanged in out
        assert out.count("(simulated)") == 2
