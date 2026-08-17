"""A model turn becomes a chapter only by passing the acceptance gates.

Production leak: chapter 4 of a shipped report was the model's planning turn —
"I now have both rich simulation data … Let me write the final answer now."
It survived because the ReACT loop had TWO acceptance paths with unequal rigour:

  * a reply carrying "Final Answer:" ran five gates (enough tool calls, a
    web_search citation, at least one figure block, not a refusal, ends like a
    finished sentence);
  * a reply carrying NO marker took a shortcut that ran one gate and then
    adopted the text verbatim.

The plan happened to arrive without a marker, so it took the ungated path. The
fix routes both through the same gates, which means a plan is now rejected on
STRUCTURE (it has no figure, no citation) rather than on its wording — the
tests below therefore use plans that share no vocabulary with the phrasing
heuristic, because phrasing must not be what saves us.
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

from app.services import report_agent as ra  # noqa: E402

# A chapter that passes every structural gate: has a figure block, a [WEB]
# citation, and ends on a finished sentence. Deliberately arrives WITHOUT a
# "Final Answer:" marker — the shortcut's legitimate use case.
GOOD_CHAPTER = (
    "**Pricing power rises across the merged entity's core segments.** "
    "Post-merger HHI reaches 2,840, above the 2,500 threshold.\n\n"
    "> [WEB] FTC/DOJ Merger Guidelines (ftc.gov): markets above 2,500 are "
    "highly concentrated.\n\n"
    '[[exhibit]]{"type":"comparison","title":"HHI before and after",'
    '"values":[2100,2840]}[[/exhibit]]\n\n'
    "The regulatory response remains the swing factor for the eighteen-month "
    "outlook."
)

# The real leak, verbatim in shape.
PLAN_WITH_ANNOUNCEMENT = (
    "I now have both rich simulation data from regulators and real-world "
    "regulatory grounding.\n\n"
    "The key elements I have:\n\n"
    "1. **Simulation data**: Interviews with FTC Chair, DOJ AAG\n"
    "2. **Real-world data**: FTC/DOJ merger guidelines (HHI 2,500)\n\n"
    "Let me write the final answer now."
)

# Same failure, reworded to dodge the phrasing heuristic entirely — no
# "let me write", no "here is the chapter", no Chinese announcement.
PLAN_REWORDED = (
    "Both strands of evidence are in hand: regulator interviews on one side, "
    "published merger guidelines on the other.\n\n"
    "Structure to use:\n\n"
    "- Core finding: pricing power rises\n"
    "- Supply chains tighten\n"
    "- Calibration subsection\n\n"
    "Time to put this together."
)

# A plan that makes no announcement at all — just an outline that stops.
PLAN_SILENT = (
    "Evidence inventory:\n\n"
    "- Regulator interviews across eight agencies\n"
    "- HSR filing thresholds and the 30-day initial review period\n"
    "- HHI arithmetic for the combined entity\n\n"
    "Planned subsections: core finding, supply chains, regulatory swing "
    "factor, calibration."
)


class _ScriptedLLM:
    """Returns queued replies in order; records how many turns were consumed."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = 0

    def chat(self, messages, **kw):
        self.calls += 1
        return self.replies.pop(0) if self.replies else GOOD_CHAPTER


def _agent(replies):
    """ReportAgent shell carrying only what _generate_section_react touches.

    Built with __new__ so the real __init__ (Zep, LLM pool, fact sheet) is not
    required. That means this list mirrors the method's `self.*` surface and has
    to grow with it — a new attribute shows up here as AttributeError, not as a
    silent pass. Regenerate with:
        grep -o 'self\\.[a-z_]*' <the method body> | sort -u
    """
    a = ra.ReportAgent.__new__(ra.ReportAgent)
    a.llm = _ScriptedLLM(replies)
    # 0 tool calls required → min_tool_calls is 0, so the tool-count gate
    # passes and the figure/citation gates are what decide the outcome.
    a.MAX_TOOL_CALLS_PER_SECTION = 0
    a.tools = {}
    a.report_logger = None
    a.fact_sheet_md = ""
    a.population_md = None
    a.simulation_requirement = "Will the merger raise consumer prices?"
    a.user_doc = ""
    a.audience = "investors"
    a.perspective = "analyst"
    a.analysis_focus = ""
    a.economic_models = []
    a.scenario_mode = ""
    a.agent_count = 10
    a.max_rounds = 3
    return a


def _run(agent):
    section = ra.ReportSection(title="Core Findings — pricing power rises")
    outline = ra.ReportOutline(title="T", summary="S", sections=[section])
    return agent._generate_section_react(
        section=section, outline=outline, previous_sections=[], section_index=4)


@pytest.fixture(autouse=True)
def _no_web_search_gate(monkeypatch):
    """Isolate the figure gate: pretend Tavily isn't configured."""
    ws = types.ModuleType("app.services.web_search")
    ws.is_configured = lambda: False
    monkeypatch.setitem(sys.modules, "app.services.web_search", ws)


class TestPlansAreRejectedOnStructure:
    @pytest.mark.parametrize("plan,label", [
        (PLAN_WITH_ANNOUNCEMENT, "announces itself"),
        (PLAN_REWORDED, "reworded to dodge the phrase list"),
        (PLAN_SILENT, "no announcement at all"),
    ])
    def test_plan_never_becomes_the_chapter(self, plan, label):
        agent = _agent([plan, GOOD_CHAPTER])
        out = _run(agent)
        assert plan.split("\n")[0] not in out, f"plan ({label}) shipped as chapter"
        assert "Pricing power rises" in out
        assert agent.llm.calls >= 2, "the plan was accepted without a retry"

    def test_a_plan_that_repeats_still_never_ships(self):
        # Three plans in a row: the loop must not settle for any of them.
        # This is the case the figure gate alone missed — it stops pushing back
        # after _MAX_FIGURE_RETRIES, so the third plan used to be adopted.
        agent = _agent([PLAN_REWORDED, PLAN_SILENT, PLAN_REWORDED, GOOD_CHAPTER])
        out = _run(agent)
        assert "Time to put this together" not in out
        assert "Planned subsections" not in out
        assert "Pricing power rises" in out

    def test_a_model_that_only_ever_plans_terminates(self):
        # Worst case: every turn including the clean rewrite is a plan. There
        # is no chapter to be had, so SOMETHING ships — but the loop must end
        # rather than spin, and it must not hang the report.
        agent = _agent([PLAN_SILENT] * 12)
        out = _run(agent)
        assert isinstance(out, str) and out
        assert agent.llm.calls <= 8, "the loop kept retrying past its budget"


BROKEN_WATERFALL = (
    "**The fiscal gain is real but smaller than the gross effect.**\n\n"
    "> [WEB] CBO (cbo.gov): the gross effect is the starting point.\n\n"
    '[[exhibit]]{"type":"waterfall","title":"Net gain","series":['
    '{"label":"Gross","delta":100},{"label":"Substitution","delta":-6.5},'
    '{"label":"Elder care","delta":-5},'
    '{"label":"Net (Base)","value":82.5,"isTotal":true}]}[[/exhibit]]\n\n'
    "The chart decomposes the gain: 100 less 6.5 and 5, yielding 82.5."
)

FIXED_WATERFALL = BROKEN_WATERFALL.replace("82.5", "88.5")


class TestWaterfallMustAddUp:
    def test_broken_waterfall_is_rejected_and_the_fix_ships(self):
        agent = _agent([BROKEN_WATERFALL, FIXED_WATERFALL])
        out = _run(agent)
        assert "88.5" in out and "82.5" not in out
        assert agent.llm.calls >= 2, "the broken chart was accepted as-is"

    def test_a_correct_waterfall_is_accepted_first_try(self):
        agent = _agent([FIXED_WATERFALL])
        out = _run(agent)
        assert "88.5" in out
        assert agent.llm.calls == 1, "a correct chart should not be re-requested"

    def test_retries_are_capped_so_a_stubborn_model_cannot_hang_the_run(self):
        agent = _agent([BROKEN_WATERFALL] * 10)
        out = _run(agent)
        assert isinstance(out, str) and out
        assert agent.llm.calls <= 8, "the loop kept retrying past its budget"


BAD_CLAIM_CHAPTER = (
    "**The response is age-graded.**\n\n"
    "> [WEB] ILO (ilostat.ilo.org): participation for ages 60-64 is ~30%.\n\n"
    '[[exhibit]]{"type":"comparison","title":"Response is U-shaped, peaking at 60-64",'
    '"series":[{"label":"55-59","lo":2,"hi":4},{"label":"60-64","lo":3,"hi":6},'
    '{"label":"65-69","lo":1,"hi":2}]}[[/exhibit]]\n\n'
    "Each scenario is the central tendency of 1,000 stochastic draws."
)

GOOD_CLAIM_CHAPTER = (
    "**The response is age-graded.**\n\n"
    "> [WEB] ILO (ilostat.ilo.org): participation for ages 60-64 is ~30%.\n\n"
    '[[exhibit]]{"type":"comparison","title":"Largest increase is in the 60-64 band",'
    '"series":[{"label":"55-59","lo":2,"hi":4},{"label":"60-64","lo":3,"hi":6},'
    '{"label":"65-69","lo":1,"hi":2}]}[[/exhibit]]\n\n'
    "Uncertainty is expressed as scenario ranges drawn from the simulation."
)


class TestUnsupportedClaimsAreRejected:
    def test_shape_word_and_invented_draws_are_both_rejected(self):
        agent = _agent([BAD_CLAIM_CHAPTER, GOOD_CLAIM_CHAPTER])
        out = _run(agent)
        assert "U-shaped" not in out and "stochastic draws" not in out
        assert "Largest increase is in the 60-64 band" in out
        assert agent.llm.calls >= 2, "the unsupported claims were accepted"

    def test_a_clean_chapter_is_accepted_first_try(self):
        agent = _agent([GOOD_CLAIM_CHAPTER])
        out = _run(agent)
        assert "Largest increase" in out
        assert agent.llm.calls == 1

    def test_retries_are_capped(self):
        agent = _agent([BAD_CLAIM_CHAPTER] * 10)
        out = _run(agent)
        assert isinstance(out, str) and out
        assert agent.llm.calls <= 8, "the loop kept retrying past its budget"


class TestLegitimateShortcutStillWorks:
    def test_markerless_chapter_with_a_figure_is_accepted_first_try(self):
        agent = _agent([GOOD_CHAPTER])
        out = _run(agent)
        assert "Pricing power rises" in out and "[[exhibit]]" in out
        assert agent.llm.calls == 1, "a valid chapter should not be re-requested"

    def test_marked_chapter_is_accepted_and_the_marker_is_stripped(self):
        agent = _agent([f"Final Answer:\n{GOOD_CHAPTER}"])
        out = _run(agent)
        assert out.startswith("**Pricing power rises")
        assert agent.llm.calls == 1
