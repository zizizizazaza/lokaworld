"""Unit tests for the English-only output guard in report_agent.

The product rule is "the report is English, unconditionally", but the pipeline's
control scaffolding is still partly Chinese and a Chinese-native model (DeepSeek)
answers in the language it was last addressed in. Prompt directives alone are
therefore probabilistic; this guard is the deterministic part, so its bail-out
conditions matter as much as its happy path — a chapter with mangled tables or
vanished figures is worse than a Chinese one.
"""

import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Stub heavyweight transitive deps (openai / zep_cloud) app/__init__ pulls in.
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

EN = ("The 50bp cut is a genuine positive for ASEAN-5 equities, but the "
      "dispersion across currencies is the more actionable signal. Watch "
      "whether Bank Indonesia confirms a cut within two months.")
ZH = ("本章节的核心方法论目标是在模拟中隔离美联储降息这一单一冲击对东盟五国"
      "股票与跨境资本流动的影响。我们采用三重方法：反事实基线、操作化指标"
      "定义、以及校准锚点。所有数字均为情景估计。")
EXHIBIT = '[[exhibit]]{"type":"bar","title":"Equity band","values":[3,12]}[[/exhibit]]'


# ── detection thresholds ──────────────────────────────────────────

class TestDetection:
    def test_english_text_needs_nothing(self):
        assert ra._cjk_count(EN) == 0
        assert ra._needs_english_repair(EN) is False

    def test_chinese_prose_is_flagged(self):
        assert ra._needs_english_repair(ZH) is True

    def test_empty_text_is_not_flagged(self):
        assert ra._needs_english_repair("") is False
        assert ra._needs_english_repair(None) is False

    def test_a_stray_glyph_in_a_long_chapter_is_flagged(self):
        # This used to be tolerated on the theory that a lone CJK character
        # might be a transliterated proper noun. It shipped, mid-sentence, in
        # an Abu Dhabi report: "the organisational roll-up线索." — two
        # characters fused to an English word, 0.005% of the chapter, under
        # both of the old bars, so the guard never ran.
        #
        # The proper-noun worry does not survive the rule: even a real Chinese
        # institution name is meant to be rendered in English here, so
        # translating that paragraph is right either way. And it is cheap now
        # — the repair chunks by paragraph and skips the ones already English.
        assert ra._needs_english_repair(EN * 20 + "（渝）") is True
        assert ra._needs_english_repair("the organisational roll-up线索.") is True

    def test_short_chinese_run_is_flagged(self):
        assert ra._needs_english_repair("Summary: 本章分析降息影响") is True


# ── figure-block protection ───────────────────────────────────────

class TestProtectBlocks:
    def test_round_trip_is_lossless(self):
        text = f"Intro para.\n\n{EXHIBIT}\n\nOutro para. [[chart:trend_line]]"
        masked, blocks = ra._protect_blocks(text)
        assert len(blocks) == 2
        assert "[[exhibit]]" not in masked and "[[chart:" not in masked
        assert ra._restore_blocks(masked, blocks) == text

    def test_text_without_blocks_is_untouched(self):
        masked, blocks = ra._protect_blocks(EN)
        assert masked == EN and blocks == []


# ── the guard itself ──────────────────────────────────────────────

class _FakeLLM:
    """Records calls; returns whatever the test queued."""

    def __init__(self, reply="", json_reply=None, raises=False):
        self.reply, self.json_reply, self.raises = reply, json_reply, raises
        self.calls = []

    def chat(self, messages, **kw):
        self.calls.append(messages)
        if self.raises:
            raise RuntimeError("upstream 502")
        return self.reply

    def chat_json(self, messages, **kw):
        self.calls.append(messages)
        if self.raises:
            raise RuntimeError("upstream 502")
        return self.json_reply


def _agent(llm):
    """A ReportAgent shell with just the attribute _enforce_english touches."""
    agent = ra.ReportAgent.__new__(ra.ReportAgent)
    agent.llm = llm
    return agent


class TestEnforceEnglish:
    def test_english_chapter_skips_the_llm_entirely(self):
        llm = _FakeLLM(reply="should not be used")
        assert _agent(llm)._enforce_english(EN, "Ch 1") == EN
        assert llm.calls == []

    def test_chinese_chapter_is_replaced_by_the_translation(self):
        llm = _FakeLLM(reply=EN)
        assert _agent(llm)._enforce_english(ZH, "Ch 2") == EN
        assert len(llm.calls) == 1

    def test_figures_survive_the_round_trip(self):
        chapter = f"{ZH}\n\n{EXHIBIT}\n\n[[chart:trend_line]]"
        # Translator returns English prose plus both placeholders intact.
        masked, _ = ra._protect_blocks(chapter)
        translated = masked.replace(ZH, EN)
        out = _agent(_FakeLLM(reply=translated))._enforce_english(chapter, "Ch 3")
        assert EXHIBIT in out and "[[chart:trend_line]]" in out
        assert ra._cjk_count(out) == 0

    def test_dropped_figure_placeholder_never_costs_the_figure(self):
        # The invariant is the FIGURE, not byte-equality: a chapter with a
        # vanished exhibit is a silent defect, worse than visible Chinese.
        # The chunk pass rejects this reply and keeps its own text; the
        # fragment salvage may then clear the prose CJK, but it masks blocks
        # first, so the exhibit comes back byte-for-byte either way.
        chapter = f"{ZH}\n\n{EXHIBIT}"
        # Translator "helpfully" removed the placeholder it didn't understand.
        out = _agent(_FakeLLM(reply=EN))._enforce_english(chapter, "Ch 4")
        assert EXHIBIT in out

    def test_truncated_translation_keeps_the_original(self):
        out = _agent(_FakeLLM(reply="The"))._enforce_english(ZH * 4, "Ch 5")
        assert out == ZH * 4

    def test_empty_translation_keeps_the_original(self):
        assert _agent(_FakeLLM(reply=""))._enforce_english(ZH, "Ch 6") == ZH

    def test_translation_that_is_still_chinese_keeps_the_original(self):
        # Padded so it clears the length bar and is rejected on CJK count alone.
        assert _agent(_FakeLLM(reply=ZH + ZH))._enforce_english(ZH, "Ch 7") == ZH

    def test_llm_failure_keeps_the_original(self):
        assert _agent(_FakeLLM(raises=True))._enforce_english(ZH, "Ch 8") == ZH


class TestExhibitTranslation:
    def test_chinese_labels_are_translated_and_revalidated(self):
        block = '[[exhibit]]{"type":"bar","title":"股票区间"}[[/exhibit]]'
        llm = _FakeLLM(json_reply={"type": "bar", "title": "Equity band"})
        out = _agent(llm)._translate_exhibit_block(block)
        assert "Equity band" in out and out.startswith("[[exhibit]]")
        assert ra._cjk_count(out) == 0

    def test_english_block_is_left_alone(self):
        llm = _FakeLLM(json_reply={"type": "bar"})
        assert _agent(llm)._translate_exhibit_block(EXHIBIT) == EXHIBIT
        assert llm.calls == []

    @pytest.mark.parametrize("bad", [None, {"title": "no type key"}, "not a dict"])
    def test_unusable_translation_keeps_the_original_block(self, bad):
        block = '[[exhibit]]{"type":"bar","title":"股票区间"}[[/exhibit]]'
        assert _agent(_FakeLLM(json_reply=bad))._translate_exhibit_block(block) == block

    def test_llm_failure_keeps_the_original_block(self):
        block = '[[exhibit]]{"type":"bar","title":"股票区间"}[[/exhibit]]'
        assert _agent(_FakeLLM(raises=True))._translate_exhibit_block(block) == block


# ── the prompt-side fixes ─────────────────────────────────────────

def test_date_directive_is_english_regardless_of_locale(monkeypatch):
    # It sits immediately before the English-only directive in the section
    # system prompt; a Chinese version was the last thing the model read.
    monkeypatch.setattr(ra, "get_locale", lambda: "zh")
    assert ra._cjk_count(ra._current_date_directive()) == 0
    monkeypatch.setattr(ra, "get_locale", lambda: "en")
    assert ra._cjk_count(ra._current_date_directive()) == 0
