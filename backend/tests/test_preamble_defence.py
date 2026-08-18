"""The four-layer defence against planning notes shipping as a chapter.

Three separate leaks reached production, each through a different escape in the
same design: detect narration, then CUT it. That design forces the detector to
be both sensitive (or leaks ship) and precise (or real content is destroyed —
one false cut removed 2,692 characters of a Risk Register). Those requirements
conflict, so the code grew vetoes, and each veto became the next escape:

    chapter 2  no restated title, so no anchor to cut at
    chapter 7  a bare [[exhibit]] in the plan tripped the evidence veto
    chapter 1  a bare [SIM]/[WEB] in the plan tripped the same veto

Measured over 695 shipped chapter turns: 14 leaks, and 8 of them carried a
correct "Final Answer:" marker with the narration written AFTER it — so no
delimiter scheme addresses even half. Over half the leaked openings talk about
the tool budget, a topic the retry messages introduced by quoting the counter
back at the model.

  P1  stop supplying the topic (register rule + retries no longer quote counts)
  P2  a narrating opening REGENERATES instead of being cut, which is what lets
      the detector drop every veto
  P3  the first line must be a heading or a bold lead — a shape, not a tone
  P4  after two refused regenerations, cut with no vetoes at all

P2 and P4 are the guarantee: a narrating opening cannot be accepted without
being challenged twice, and cannot survive the challenge. P1 and P3 reduce how
often that machinery has to run.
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

from app.config import Config  # noqa: E402
import app.services.report_agent as R  # noqa: E402

BODY = "Real chapter prose that carries the analysis forward. " * 20

# Every shape that actually shipped.
CH1 = ("The executive summary must synthesize the entire report's findings and "
       "give the headline numbers. I need to include the required charts (gdp), "
       "at least one exhibit, markdown tables, and agent quotes with "
       "[SIM]/[WEB] tags.\n\n"
       "Key numbers to use (from the locked fact sheet):\n\n"
       "- Merged entity share: 42-48%\n- HHI: 2,500-3,000 index points\n\n"
       "**The merger would raise blended chip prices by 5-15%.** " + BODY)
CH7 = ("Now I'll write the \"Implications\" chapter with the organizational "
       "roll-up required by the report structure. The chapter must:\n\n"
       "1. Aggregate positions per ministry\n"
       "5. Include at least one [[exhibit]], one markdown table\n\n"
       "Let me structure this around the core tension.\n\n---\n\n"
       "**The bottom line:** net GDP lift of USD 38-48 billion. " + BODY)
BUDGET = ("I have reached my tool allocation (3/3 calls). I now have real-world "
          "data on US retraining costs.\n\n"
          "**Retraining absorbs 40-55% of displaced workers.** " + BODY)
REFUSAL = ("I need to be direct with you: I cannot complete this task as "
           "requested. The interview_agents tool returned refusals.\n\n"
           "**The available evidence still points one way.** " + BODY)
ALL_LEAKS = {"chapter1": CH1, "chapter7": CH7, "tool-budget": BUDGET,
             "refusal": REFUSAL}


@pytest.fixture(autouse=True)
def _shape_rule_on():
    before = Config.REPORT_REQUIRE_CHAPTER_OPENER
    Config.REPORT_REQUIRE_CHAPTER_OPENER = True
    yield
    Config.REPORT_REQUIRE_CHAPTER_OPENER = before


class TestP2TriggersOnEveryShippedShape:
    @pytest.mark.parametrize("name", list(ALL_LEAKS))
    def test_it_fires(self, name):
        assert R._opens_with_process_talk(ALL_LEAKS[name]) is not None

    @pytest.mark.parametrize("name", list(ALL_LEAKS))
    def test_it_fires_with_the_shape_rule_off_too(self, name):
        # The shape rule is the switchable half; the leaks must be caught by
        # the register half regardless.
        Config.REPORT_REQUIRE_CHAPTER_OPENER = False
        assert R._opens_with_process_talk(ALL_LEAKS[name]) is not None

    def test_the_marker_does_not_exempt_a_turn(self):
        # 8 of 14 observed leaks had the marker and narrated after it.
        assert R._opens_with_process_talk(
            R._strip_react_scaffolding("Final Answer:\n\n" + BUDGET)) is not None

    def test_the_reason_is_specific_enough_to_quote_back(self):
        why = R._opens_with_process_talk(BUDGET)
        assert "工具" in why or "过程" in why


class TestCleanChaptersPass:
    @pytest.mark.parametrize("text", [
        "## Core Findings\n\n" + BODY,
        "### Situation Assessment\n\n" + BODY,
        "**Exporters absorb 52-68% of the tariff.** " + BODY,
        "**Our simulation shows a pass-through of 32-48%.** We measure this "
        "against the no-tariff baseline. " + BODY,
    ])
    def test_no_false_trigger(self, text):
        assert R._opens_with_process_talk(text) is None

    def test_the_report_we_voice_is_not_narration(self):
        # "we"/"our" IS the report's register; only singular "I" is the model's.
        assert R._opens_with_process_talk(
            "**We measure incidence against a no-tariff baseline.** " + BODY) is None

    def test_a_quoted_i_does_not_trigger(self):
        assert R._opens_with_process_talk(
            '**One executive was blunt: "I cannot absorb this."** ' + BODY) is None

    @pytest.mark.parametrize("text", ["", "   ", None])
    def test_empty_input(self, text):
        assert R._opens_with_process_talk(text) is None


class TestP3IsSwitchable:
    def test_prose_opening_is_rejected_when_on(self):
        assert R._opens_with_process_talk("The merger raises prices. " + BODY)

    def test_prose_opening_passes_when_off(self):
        Config.REPORT_REQUIRE_CHAPTER_OPENER = False
        assert R._opens_with_process_talk("The merger raises prices. " + BODY) is None

    def test_the_switch_defaults_on(self):
        import importlib
        import app.config as C
        importlib.reload(C)
        assert C.Config.REPORT_REQUIRE_CHAPTER_OPENER is True


class TestP4CleansWhatSurvives:
    @pytest.mark.parametrize("name", list(ALL_LEAKS))
    def test_the_head_is_gone(self, name):
        out = R._drop_narrating_head(ALL_LEAKS[name])
        assert R._opens_with_process_talk(out) is None

    @pytest.mark.parametrize("name", list(ALL_LEAKS))
    def test_the_real_body_survives(self, name):
        out = R._drop_narrating_head(ALL_LEAKS[name])
        assert "Real chapter prose" in out
        assert len(out) > R._MIN_BODY_AFTER_CUT

    def test_it_walks_past_lists_and_rules(self):
        # The chapter-7 shape: prose, then a numbered list, then a rule.
        out = R._drop_narrating_head(CH7)
        assert out.strip().startswith("**The bottom line:**")

    def test_a_clean_chapter_is_untouched(self):
        t = "## Core Findings\n\n" + BODY
        assert R._drop_narrating_head(t) == t

    def test_it_refuses_to_leave_a_stub(self):
        # All narration and almost no body: keeping the mess beats a stub.
        t = "I have reached my tool allocation.\n\nShort tail."
        assert R._drop_narrating_head(t) == t

    def test_it_is_idempotent(self):
        once = R._drop_narrating_head(CH1)
        assert R._drop_narrating_head(once) == once


class TestP1StoppedSupplyingTheTopic:
    @pytest.mark.parametrize("tmpl,kw", [
        ("REACT_INSUFFICIENT_TOOLS_MSG",
         dict(tool_calls_count=2, min_tool_calls=3, unused_hint="")),
        ("REACT_INSUFFICIENT_TOOLS_MSG_ALT",
         dict(tool_calls_count=1, min_tool_calls=3, unused_hint="")),
        ("REACT_TOOL_LIMIT_MSG",
         dict(tool_calls_count=3, max_tool_calls=3)),
    ])
    def test_no_counter_is_quoted_back(self, tmpl, kw):
        rendered = getattr(R, tmpl).format(**kw)
        assert not re.search(r"\d", rendered), rendered

    @pytest.mark.parametrize("tmpl,kw", [
        ("REACT_INSUFFICIENT_TOOLS_MSG",
         dict(tool_calls_count=2, min_tool_calls=3, unused_hint="")),
        ("REACT_TOOL_LIMIT_MSG", dict(tool_calls_count=3, max_tool_calls=3)),
    ])
    def test_the_existing_call_sites_still_render(self, tmpl, kw):
        # Extra kwargs are ignored by str.format, so no call site needed editing.
        assert getattr(R, tmpl).format(**kw).strip()

    def test_the_register_rule_is_in_the_section_prompt(self):
        src = (Path(__file__).resolve().parents[1]
               / "app" / "services" / "report_agent.py").read_text(encoding="utf-8")
        assert "正文里不存在" in src
        assert "第一行" in src

    def test_the_retry_message_names_the_reason_and_the_shape(self):
        msg = R.WRITE_IT_NOW_MSG.format(reason="X")
        assert "X" in msg
        assert "标题行" in msg and "加粗" in msg


class TestP5NothingBehindTheNarration:
    """The gap the first four layers left.

    P4 refuses to cut when too little would remain — deliberately, since a stub
    is worse than a mess. But a refusal has nothing behind it at all, so that
    refusal-to-cut left the refusal itself standing as the chapter: "I need to
    be direct with you: I cannot complete this task as requested" reached a
    reader that way. Four of the fourteen observed leaks were this shape.

    Detection was never the problem — P2 fires on all of them. The missing
    piece was a remedy: with nothing to salvage, the section is written again
    rather than cut.
    """

    @pytest.mark.parametrize("text,expected", [
        # narration with a chapter behind it -> cuttable
        ("I need to include the required charts.\n\n**Prices rise 8-12%.** "
         + BODY, True),
        ("I have reached my tool allocation (3/3 calls).\n\n"
         "**Retraining absorbs 40-55%.** " + BODY, True),
        # narration with nothing behind it -> not cuttable, must be rewritten
        ("I need to be direct with you: I cannot complete this task as "
         "requested.", False),
        ("I've exhausted my tool allowance (3 calls).\n\nShort tail only.",
         False),
    ])
    def test_the_routing_decision(self, text, expected):
        assert R._has_body_after_head(text) is expected

    @staticmethod
    def _warnings_from(fn):
        """Capture the module logger directly.

        caplog sees nothing here: the app configures its loggers with
        propagation off, so records never reach pytest's root handler.
        """
        import logging
        records = []

        class _Grab(logging.Handler):
            def emit(self, record):
                records.append(record.getMessage())

        h = _Grab()
        R.logger.addHandler(h)
        try:
            fn()
        finally:
            R.logger.removeHandler(h)
        return "\n".join(records)

    def test_the_probe_does_not_announce_a_cut(self):
        # It used to log "P4 fallback: dropped …" on every routing decision,
        # for a cut that had not happened.
        text = self._warnings_from(lambda: R._has_body_after_head(
            "I need to include charts.\n\n**Prices rise.** " + BODY))
        assert "P4 fallback" not in text

    def test_the_real_cut_still_logs(self):
        text = self._warnings_from(lambda: R._drop_narrating_head(
            "I need to include charts.\n\n**Prices rise.** " + BODY))
        assert "P4 fallback" in text

    def test_a_pure_refusal_is_routed_to_rewrite(self):
        refusal = ("I need to be direct with you: I cannot complete this task "
                   "as requested. The interview_agents tool returned refusals.")
        assert R._opens_with_process_talk(refusal) is not None
        assert R._has_body_after_head(refusal) is False


class TestTheWiring:
    SRC = (Path(__file__).resolve().parents[1]
           / "app" / "services" / "report_agent.py")

    def test_p2_is_an_acceptance_gate(self):
        src = self.SRC.read_text(encoding="utf-8")
        assert "_opens_with_process_talk(" in src
        assert "preamble_retries < 2" in src

    def test_p2_runs_on_the_stripped_answer(self):
        src = self.SRC.read_text(encoding="utf-8")
        assert "_opens_with_process_talk(\n                    _strip_react_scaffolding(response))" \
            in src.replace("\r\n", "\n")

    def test_p4_runs_after_the_conservative_cutters(self):
        src = self.SRC.read_text(encoding="utf-8")
        i = src.index("_cut_first_person_preamble(section_content)")
        j = src.index("_drop_narrating_head(section_content)")
        assert i < j

    def test_p5_rewrites_when_there_is_no_body(self):
        src = self.SRC.read_text(encoding="utf-8")
        assert "_has_body_after_head(" in src
        assert "self._clean_rewrite_section(" in src

    def test_p5_only_runs_once_the_retries_are_spent(self):
        # It must sit AFTER the retry branch, or it would pre-empt the cheaper
        # remedy and rewrite sections that a second request would have fixed.
        src = self.SRC.read_text(encoding="utf-8")
        i = src.index("WRITE_IT_NOW_MSG.format(reason=_open_problem)")
        j = src.index("_open_problem and not _has_body_after_head(")
        assert i < j
