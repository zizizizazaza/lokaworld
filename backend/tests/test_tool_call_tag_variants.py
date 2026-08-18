"""A pluralised tag must not throw the tool call away.

The parser required the closing tag to be exactly `</tool_call>`. The model
writes `</tool_calls>` often enough that 19% of every tool call it made was
silently discarded — measured over 2,348 shipped turns that contained one:
336 closed with the plural and 16 opened with it. The two tools lost most were
interview_agents (205) and web_search (128), which is why so many chapters
carry no [WEB] citation at all.

It also drove the preamble problem this file's neighbour tests: a dropped call
left the tool counter short, the loop asked for another, the model re-sent the
same block, it was dropped again, and the section burned its iterations
narrating about tools it believed it had already called.

Only the WRAPPER is tolerated. The JSON inside is still parsed strictly, so a
malformed call is rejected exactly as before — the change stops discarding
well-formed calls over a typo in their envelope.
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

import app.services.report_agent as R  # noqa: E402


@pytest.fixture(scope="module")
def agent():
    class _Bare(R.ReportAgent):
        def __init__(self):
            pass
    return _Bare()


CALL = '{"name": "web_search", "parameters": {"query": "steel tariff", "max_results": 5}}'


class TestTagVariants:
    @pytest.mark.parametrize("open_t,close_t", [
        ("<tool_call>", "</tool_call>"),      # already worked
        ("<tool_call>", "</tool_calls>"),     # 336 shipped turns
        ("<tool_calls>", "</tool_calls>"),    # 16 shipped turns
        ("<tool_calls>", "</tool_call>"),     # mixed
        ("<TOOL_CALL>", "</TOOL_CALL>"),      # case
    ])
    def test_every_combination_parses(self, agent, open_t, close_t):
        calls = agent._parse_tool_calls(f"{open_t}\n{CALL}\n{close_t}")
        assert len(calls) == 1
        assert calls[0]["name"] == "web_search"

    def test_prose_before_the_block_is_fine(self, agent):
        text = f"Let me search for grounding.\n\n<tool_call>\n{CALL}\n</tool_calls>"
        assert len(agent._parse_tool_calls(text)) == 1

    def test_two_calls_in_one_turn(self, agent):
        other = '{"name": "interview_agents", "parameters": {"interview_topic": "x"}}'
        text = (f"<tool_call>\n{CALL}\n</tool_calls>\n"
                f"<tool_call>\n{other}\n</tool_call>")
        names = [c["name"] for c in agent._parse_tool_calls(text)]
        assert names == ["web_search", "interview_agents"]


class TestTheJsonIsStillStrict:
    """Tolerating the envelope must not tolerate the contents."""

    @pytest.mark.parametrize("payload", [
        '{name: "web_search"}',            # unquoted key
        "{'name': 'web_search'}",          # single quotes
        "",                                # empty
        "not json at all",
    ])
    def test_bad_payloads_are_still_dropped(self, agent, payload):
        assert agent._parse_tool_calls(
            f"<tool_call>\n{payload}\n</tool_calls>") == []

    def test_no_tags_no_call(self, agent):
        assert agent._parse_tool_calls("The tariff lands on exporters.") == []


class TestScaffoldingHelpers:
    @pytest.mark.parametrize("text", [
        "<tool_call>\n{}\n</tool_call>",
        "<tool_call>\n{}\n</tool_calls>",
        "<tool_calls>\n{}\n</tool_calls>",
    ])
    def test_detected_as_scaffolding(self, text):
        assert R._has_react_scaffolding(text)

    @pytest.mark.parametrize("text", [
        "<tool_call>\n" + CALL + "\n</tool_calls>",
        "<tool_calls>\n" + CALL + "\n</tool_call>",
    ])
    def test_stripped_out_completely(self, text):
        assert "tool_call" not in R._strip_react_scaffolding(text).lower()

    def test_report_prose_is_untouched(self):
        prose = "The tariff lands on exporters, who absorb 60-70%."
        assert R._has_react_scaffolding(prose) is False
        assert R._strip_react_scaffolding(prose) == prose

    def test_a_block_is_removed_from_the_middle_of_prose(self):
        text = (f"Exporters absorb most of it.\n\n<tool_call>\n{CALL}\n"
                f"</tool_calls>\n\nImporters take the rest.")
        out = R._strip_react_scaffolding(text)
        assert "tool_call" not in out.lower()
        assert "Importers take the rest." in out


class TestTheSliceBoundary:
    """The conflict downgrade truncates a turn at its first tool call. It found
    the closing tag by literal, so a plural tag matched nothing and the
    conflicting Final Answer stayed in place."""

    def test_it_finds_either_tag(self):
        for close_t in ("</tool_call>", "</tool_calls>"):
            text = f"<tool_call>\n{CALL}\n{close_t}\nFinal Answer:\nbody"
            m = R._TOOL_CALL_CLOSE_RE.search(text)
            assert m and "Final Answer" not in text[:m.end()]

    def test_the_source_no_longer_hardcodes_the_tag(self):
        src = (Path(__file__).resolve().parents[1]
               / "app" / "services" / "report_agent.py").read_text(encoding="utf-8")
        assert "response.find('</tool_call>')" not in src
        assert "_TOOL_CALL_CLOSE_RE.search(response)" in src


class TestDeepSeekDelimiterLeak:
    """DeepSeek leaks its own function-call delimiter into the text.

    Shipped closing tags, counted over 2,371 tool-calling turns:
        </tool_call>            1969
        </tool_calls>            341
        </｜｜DSML｜｜tool_call>     33
        </｜｜DSML｜｜>              (bare — no tag name at all)
        (nothing)                 truncated turns

    Enumerating that list is why the parser now ignores the closing tag and
    reads the JSON payload instead.
    """

    J = ('{"name": "web_search", "parameters": '
         '{"query": "steel tariff", "max_results": 5}}')

    @pytest.mark.parametrize("closer", [
        "</tool_call>", "</tool_calls>", "</｜｜DSML｜｜tool_call>",
        "</｜｜DSML｜｜tool_calls>", "</｜｜DSML｜｜>", "",
    ])
    def test_every_shipped_closer(self, agent, closer):
        calls = agent._parse_tool_calls(
            "<tool_call>\n" + self.J + "\n" + closer)
        assert len(calls) == 1 and calls[0]["name"] == "web_search"

    def test_a_leaked_delimiter_in_the_opener(self, agent):
        calls = agent._parse_tool_calls(
            "<｜｜DSML｜｜tool_call>\n" + self.J + "\n</｜｜DSML｜｜>")
        assert len(calls) == 1

    def test_a_brace_inside_the_query_does_not_end_the_payload(self, agent):
        # The payload is read by balancing braces, so a brace in a search query
        # must not terminate it early — nor may an escaped quote.
        j = ('{"name": "web_search", "parameters": '
             '{"query": "set {a,b} and a quote \\" here", "max_results": 5}}')
        calls = agent._parse_tool_calls("<tool_call>\n" + j)
        assert len(calls) == 1
        assert "{a,b}" in calls[0]["parameters"]["query"]

    def test_prose_with_braces_is_not_a_call(self, agent):
        assert agent._parse_tool_calls("The set {a, b} is small.") == []

    def test_an_opener_not_followed_by_json(self, agent):
        assert agent._parse_tool_calls(
            "<tool_call>\nweb_search please\n</tool_call>") == []

    def test_the_scaffolding_stripper_handles_the_leak(self):
        text = "<｜｜DSML｜｜tool_call>\n" + self.J + "\n</｜｜DSML｜｜>"
        assert R._has_react_scaffolding(text)
        assert "DSML" not in R._strip_react_scaffolding(text)
