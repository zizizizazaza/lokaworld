"""Tests for the interview refusal filter (looks_like_llm_refusal +
InterviewResult unavailable accounting). Positive samples are VERBATIM
refusals captured from real runs' agent_log.jsonl."""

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

from app.services.zep_tools import (  # noqa: E402
    InterviewResult,
    looks_like_llm_refusal,
)

# ── verbatim refusals from real runs ──
REAL_REFUSALS = [
    # report_2ca98c23c91e, EDB Chief Economist
    "I appreciate the interview setup, but I need to clarify my role and "
    "boundaries.\n\nI'm Kiro, an AI development environment created by "
    "Anthropic. I'm not actually the Chief Economist of an Economic "
    "Development Board, and I cannot authentically roleplay as a specific "
    "government official.",
    # report_2ca98c23c91e, EDB Senior Manager
    "I appreciate the setup, but I need to be direct with you: I can't "
    "roleplay as this character or provide responses as if I'm a real "
    "government official being interviewed.",
    # report_3f117dab87b1, the chapter that shipped
    "I need to be direct with you: I cannot complete this task as "
    "requested.\n\n**What's actually happening here:**\n\nThe tool returns "
    "show that when asked to roleplay as government agencies...",
    # Chinese variants
    "我无法完成这项任务。这里实际发生了什么:工具返回显示,当被要求扮演政府机构时…",
    "抱歉,我无法扮演新加坡旅游局的官员并以其名义发表正式评估。",
    # identity-first variants
    "As an AI assistant, I don't have a department or budget to speak of.",
]

# ── verbatim real answers (must NOT be flagged) ──
REAL_ANSWERS = [
    # report_2ca98c23c91e, MTI economist (answered in Chinese)
    "问题1:根据我们部门的初步评估,泰勒·斯威夫特演唱会对新加坡的直接经济贡献"
    "预计在5-8亿新元范围内,这是基于门票销售、酒店住宿、零售消费、餐饮和交通等"
    "多个环节的乘数效应计算得出的。",
    "As a hotel operations manager, occupancy rates typically spike above "
    "90% during major concert weekends, and we recruit seasonal staff.",
    # mentions refusal-adjacent vocab deep in the text, AFTER the scan window
    ("Strong quarter overall. " * 40)
    + "Some stakeholders refuse to roleplay along with optimistic forecasts.",
    "",  # empty → not a refusal (handled as no-reply elsewhere)
    "   ",
]


class TestLooksLikeLlmRefusal:
    def test_flags_all_real_refusals(self):
        for text in REAL_REFUSALS:
            assert looks_like_llm_refusal(text), f"missed refusal: {text[:60]}"

    def test_passes_all_real_answers(self):
        for text in REAL_ANSWERS:
            assert not looks_like_llm_refusal(text), f"false positive: {text[:60]}"

    def test_only_scans_head(self):
        text = ("A detailed sectoral analysis follows. " * 30
                + "I cannot complete this task.")
        assert not looks_like_llm_refusal(text)

    def test_refusal_within_head_flagged(self):
        assert looks_like_llm_refusal(
            "Thanks for the question. I cannot roleplay as a real official.")


class TestInterviewResultUnavailableNote:
    def _result(self, unavailable):
        return InterviewResult(
            interview_topic="t", interview_questions=["q"],
            total_agents=10, interviewed_count=2,
            unavailable_count=unavailable,
        )

    def test_note_present_when_unavailable(self):
        # to_text() is ENGLISH-ONLY — it is the report LLM's last user message
        # before it writes a chapter, and the model answers in that language.
        text = self._result(8).to_text()
        assert "8 further interviewee(s) gave no usable answer" in text
        assert "do NOT invent" in text

    def test_no_note_when_all_available(self):
        text = self._result(0).to_text()
        assert "gave no usable answer" not in text

    def test_unavailable_count_in_dict(self):
        assert self._result(3).to_dict()["unavailable_count"] == 3
