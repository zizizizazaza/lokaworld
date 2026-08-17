"""Directive headers from the prompt must never reach the reader.

A shipped chapter opened a paragraph with `[Methodology configuration]` — the
literal header of an instruction block in its own system prompt. First occurrence
in 87 reports, and it arrived immediately after that directive was rewritten from
two imperative sentences into explanatory prose: instructions that read like
paragraphs get copied like paragraphs.

Why this check is shaped differently from the others in this suite: every earlier
leak of prompt material got a bespoke detector — tool-call blocks, planning
narration, restated titles, first-person openings, fused seams — each written
after a defect shipped and blind to the next shape. This one takes its evidence
from the assembled prompt itself, so a directive added tomorrow is covered
without touching any detector. It is an open set where the others are closed.

It does not replace them: narration the model invents ("Let me write the final
answer now") appears nowhere in the prompt, and only a shape-based check finds it.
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
    _prompt_directive_labels,
    _prompt_label_echoes,
    _strip_prompt_labels,
)

PROMPT = (
    "You write one chapter.\n\n"
    "[Methodology configuration] Name the lenses the reader selected.\n\n"
    "[Calibration — 本章必须交付的独立小节]\n输出一个三级标题。\n\n"
    "[本次运行的真实规模 — 硬性事实,不得改写]\n- agent 总数:96\n\n"
    "Cite quotes as [SIM] or [WEB].\n"
    "- [ ] 本章至少 1 个 [[exhibit]]\n"
)


class TestLabelExtraction:
    def test_finds_every_directive_header(self):
        labels = _prompt_directive_labels(PROMPT)
        assert "[Methodology configuration]" in labels
        assert "[Calibration — 本章必须交付的独立小节]" in labels
        assert "[本次运行的真实规模 — 硬性事实,不得改写]" in labels

    @pytest.mark.parametrize("not_a_directive", [
        "[SIM]", "[WEB]", "[ ]", "[[exhibit]]",
    ])
    def test_report_syntax_is_not_mistaken_for_a_directive(self, not_a_directive):
        assert not_a_directive not in _prompt_directive_labels(PROMPT)

    def test_a_directive_added_later_is_covered_without_code_changes(self):
        # The property that makes this an open set: no list to update.
        labels = _prompt_directive_labels(
            PROMPT + "\n[Some Future Directive] do a new thing.\n")
        assert "[Some Future Directive]" in labels

    def test_longest_first_so_nested_labels_strip_cleanly(self):
        labels = _prompt_directive_labels(PROMPT)
        assert labels == sorted(labels, key=len, reverse=True)

    @pytest.mark.parametrize("prompt", ["", None])
    def test_degenerate_prompt(self, prompt):
        assert _prompt_directive_labels(prompt) == []


class TestEchoDetection:
    def test_the_shipped_leak(self):
        body = ("| a | b |\n\n[Methodology configuration] The reader selected "
                "three analytical lenses.\n\nMore prose.")
        assert _prompt_label_echoes(
            body, _prompt_directive_labels(PROMPT)) == ["[Methodology configuration]"]

    def test_clean_body_with_report_brackets(self):
        body = ('Prose here.\n\n> [SIM] An official (simulated): "quote."\n\n'
                '> [WEB] ILO (https://x): "quote."\n\n[[chart:industry]]\n\n'
                '[[exhibit]]{"type":"waterfall"}[[/exhibit]]')
        assert _prompt_label_echoes(body, _prompt_directive_labels(PROMPT)) == []

    def test_several_leaks_are_all_reported(self):
        body = "[Methodology configuration] x\n\n[User baseline data] y"
        labels = _prompt_directive_labels(PROMPT + "\n[User baseline data] z\n")
        assert len(_prompt_label_echoes(body, labels)) == 2

    @pytest.mark.parametrize("text", ["", None])
    def test_degenerate_body(self, text):
        assert _prompt_label_echoes(text, ["[X]"]) == []


class TestStripping:
    def test_only_the_header_goes_the_content_stays(self):
        body = ("[Methodology configuration] The reader selected three lenses. "
                "**Input-Output analysis** makes the sectoral channel visible.")
        out = _strip_prompt_labels(body, ["[Methodology configuration]"])
        assert out.startswith("The reader selected three lenses.")
        assert "Input-Output analysis" in out
        assert "[" not in out.split("**")[0]

    def test_report_brackets_survive_stripping(self):
        body = '[Methodology configuration] x\n\n> [SIM] A worker (simulated): "y."'
        out = _strip_prompt_labels(body, ["[Methodology configuration]"])
        assert "[SIM]" in out and "[Methodology configuration]" not in out

    def test_nothing_to_strip(self):
        body = "Ordinary chapter prose."
        assert _strip_prompt_labels(body, ["[X]"]) == body

    @pytest.mark.parametrize("labels", [[], None])
    def test_no_labels(self, labels):
        assert _strip_prompt_labels("text", labels) == "text"
