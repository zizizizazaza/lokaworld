"""Agent selection, refusal framing and ReAct-scaffolding stripping.

Every case here is taken from one production run (_RUN_23F0293C5783), where
five interview calls polled 48 agents, 28 refused, and two of the five
selections silently degraded to "the first N profiles" — who all worked for
the same organisation.
"""
import sys
import types
from pathlib import Path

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
    _is_unfinished_preamble,
    _strip_react_scaffolding,
)
from app.services.zep_tools import ZepToolsService as ZepTools  # noqa: E402


def _profiles():
    """Profile order as generated: org by org, Fed first — which is exactly
    what made `range(0, max_agents)` pathological."""
    fed = [f"U.S. Federal Reserve·{r}" for r in
           ("Chair", "Vice Chair", "Governor", "Senior Economist - Consumer Spending",
            "Economist - Retail Markets", "Senior Analyst - Luxury Goods Sector",
            "Research Specialist - Consumer Behavior", "Data Analyst - Purchasing Power",
            "Associate", "Assistant")]
    pboc = [f"People's Bank of China·{r}" for r in
            ("Governor", "Senior Analyst - Luxury Market", "Economist")]
    lvmh = [f"Luxury Conglomerates (LVMH, Kering, Hermès, Richemont, etc.)·{r}"
            for r in ("Executive / Lead 1", "Finance & Risk 1", "Marketing & Sales 1")]
    shoppers = [f"Affluent Consumers·Individual {i}" for i in (1, 2, 3)]
    return [{"name": n} for n in fed + pboc + lvmh + shoppers]


class TestSalvageIndices:
    def test_recovers_the_real_production_payload(self):
        # verbatim shape that failed json parsing: valid array, essay beside it
        raw = ('LLM返回的JSON格式无效: {\n'
               '  "selected_indices": [0, 11, 22, 6, 17, 28, 110, 132, 154, 88],\n'
               '  "reasoning": "为了全面揭示...\n\n**货币政策决策层**\n- 指数0：美联储主席"\n}')
        got = ZepTools._salvage_indices(raw, n_profiles=200, max_agents=10)
        assert got == [0, 11, 22, 6, 17, 28, 110, 132, 154, 88]

    def test_drops_out_of_range_and_duplicates(self):
        raw = '{"selected_indices": [3, 3, 999, -1, 5]}'
        assert ZepTools._salvage_indices(raw, n_profiles=10, max_agents=10) == [3, 5]

    def test_respects_max_agents(self):
        raw = '{"selected_indices": [1,2,3,4,5,6,7,8]}'
        assert ZepTools._salvage_indices(raw, 20, 3) == [1, 2, 3]

    def test_nothing_to_salvage(self):
        assert ZepTools._salvage_indices("total garbage", 10, 5) == []
        assert ZepTools._salvage_indices("", 10, 5) == []
        assert ZepTools._salvage_indices(None, 10, 5) == []


class TestOrgSpread:
    def test_old_fallback_would_have_picked_one_org_only(self):
        p = _profiles()
        assert len({ZepTools._agent_org(x) for x in p[:10]}) == 1  # the bug

    def test_new_fallback_spreads_across_orgs(self):
        picked = ZepTools._spread_across_orgs(_profiles(), 8)
        orgs = {ZepTools._agent_org(_profiles()[i]) for i in picked}
        assert len(picked) == 8
        assert len(orgs) == 4, f"expected all four orgs, got {orgs}"

    def test_takes_seconds_only_after_every_org_has_one(self):
        p = _profiles()
        picked = ZepTools._spread_across_orgs(p, 4)
        assert len({ZepTools._agent_org(p[i]) for i in picked}) == 4

    def test_more_agents_than_profiles(self):
        p = _profiles()
        assert len(ZepTools._spread_across_orgs(p, 500)) == len(p)

    def test_org_parsed_from_separator(self):
        assert ZepTools._agent_org({"name": "U.S. Federal Reserve·Chair"}) \
            == "U.S. Federal Reserve"

    def test_org_falls_back_to_department(self):
        assert ZepTools._agent_org({"name": "Someone", "department": "Treasury"}) \
            == "Treasury"

    def test_empty_profile_does_not_raise(self):
        assert ZepTools._agent_org({}) == "unknown"


class TestStripReactScaffolding:
    def test_strips_the_production_leak(self):
        raw = (
            "Thought\n"
            "I've now exhausted my 3 tool calls:\n"
            "interview_agents — returned declining responses but with some "
            "substantive fragments\n"
            "web_search (attempt 1) — no results\n"
            "I will now output Final Answer with the chapter.\n"
            "Final Answer:\n"
            "Market contraction in China presents a fundamentally different "
            "growth profile than the global baseline, reshaping the "
            "distribution of luxury spending across regions and segments.")
        out = _strip_react_scaffolding(raw)
        assert out.startswith("Market contraction in China")
        assert "exhausted my 3 tool calls" not in out
        assert "web_search" not in out

    def test_uses_the_last_marker_not_the_first(self):
        raw = ("Thought\nI will now output Final Answer soon.\n"
               "Final Answer:\n" + "The chapter body. " * 20)
        assert _strip_react_scaffolding(raw).startswith("The chapter body.")

    def test_leading_thought_block_without_marker(self):
        raw = "Thought:\n" + "Real chapter prose that is long enough to keep. " * 20
        out = _strip_react_scaffolding(raw)
        assert out.startswith("Real chapter prose")

    def test_clean_content_is_untouched(self):
        raw = "A perfectly normal chapter opening sentence, with no scaffolding."
        assert _strip_react_scaffolding(raw) == raw

    def test_never_returns_empty(self):
        # marker present but nothing after it → keep what came before
        raw = "Some preamble text here.\nFinal Answer:\n   "
        assert _strip_react_scaffolding(raw).strip()

    def test_marker_inside_prose_is_not_a_marker(self):
        # a sentence mentioning the phrase must not truncate the chapter
        raw = ("The committee reviewed the Final Answer submitted by staff "
               "and asked for revisions to the methodology section.")
        assert _strip_react_scaffolding(raw) == raw

    def test_tool_call_blocks_still_stripped(self):
        raw = ('<tool_call>{"name": "web_search"}</tool_call>\n'
               "Chapter prose follows here.")
        out = _strip_react_scaffolding(raw)
        assert "tool_call" not in out and out.startswith("Chapter prose")

    def test_empty_input(self):
        assert _strip_react_scaffolding("") == ""
        assert _strip_react_scaffolding(None) is None


class TestUnfinishedPreamble:
    """A turn that ANNOUNCES the chapter is a plan, not the chapter.

    Production leak: chapter 4 of a shipped report was the model's planning
    turn verbatim — no <tool_call>, no "Final Answer" marker, ordinary prose
    opening, so every existing guard passed it through.
    """

    LEAK = (
        "I now have both rich simulation data from regulators and real-world "
        "regulatory grounding. Let me synthesize the Core Findings section.\n\n"
        "The key elements I have:\n\n"
        "1. **Simulation data**: Interviews with FTC Chair, DOJ AAG\n"
        "2. **Real-world data**: FTC/DOJ merger guidelines (HHI 2,500)\n\n"
        "I need to structure this as:\n\n"
        "- Core finding: pricing power rises\n"
        "- Calibration section\n\n"
        "Let me write the final answer now."
    )

    def test_the_production_leak_is_caught(self):
        assert _is_unfinished_preamble(self.LEAK) is True

    def test_real_chapter_saying_let_me_be_concrete_is_not_caught(self):
        # The tail anchor is what keeps this precise: mid-body "let me …"
        # phrasing is ordinary analyst prose.
        raw = ("**Pricing power rises.** Post-merger HHI reaches 2,840. [SIM]\n\n"
               "Let me be concrete about what that means for buyers: a 4-6% "
               "price increase over eighteen months.\n\n"
               "The regulatory response remains the swing factor.")
        assert _is_unfinished_preamble(raw) is False

    def test_here_is_the_chapter_signoff_is_caught(self):
        assert _is_unfinished_preamble("Plan noted.\n\nBelow is the chapter:") is True

    def test_chinese_announcement_is_caught(self):
        assert _is_unfinished_preamble("资料已齐备。\n\n现在我开始撰写本章。") is True

    def test_a_chapter_ending_on_a_conclusion_is_not_caught(self):
        raw = ("The asymmetry is the opportunity, but the cap on the rally is "
               "real and the simulation's clearest warning is against assuming "
               "the cut translates into uniform regional strength.")
        assert _is_unfinished_preamble(raw) is False

    def test_empty_input(self):
        assert _is_unfinished_preamble("") is False
        assert _is_unfinished_preamble(None) is False
