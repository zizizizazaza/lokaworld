"""Unit tests for Studio intake triage (no live LLM)."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "services"))
import intake_triage as it  # noqa: E402


def test_ready_scenario_from_mock():
    def fake(system, user):
        assert "chitchat" in system or "thin intake" in system
        return '{"intent":"ready_scenario","reply":"","scenario":"Fed rate hike impact on China exports"}'

    out = it.triage_intake("what if the Fed hikes rates?", analyze_fn=fake)
    assert out["intent"] == "ready_scenario"
    assert "Fed" in out["scenario"]


def test_meta_chat_from_mock():
    def fake(system, user):
        return (
            '{"intent":"meta_chat","reply":"I simulate scenarios. '
            'Describe a policy or event.","scenario":""}'
        )

    out = it.triage_intake("hi", analyze_fn=fake)
    assert out["intent"] == "meta_chat"
    assert "simulate" in out["reply"].lower()
    assert out["scenario"] == ""


def test_clarify_remapped_to_ready():
    """Router must never hold users in needs_clarify — remap to ready."""
    msg = (
        "Predict the economic impact of Taylor Swift's Eras Tour concert "
        "series in Singapore. Analyze the effects on tourism, hospitality, "
        "aviation, local businesses, and overall GDP contribution."
    )

    def over_ask(system, user):
        return (
            '{"intent":"needs_clarify","reply":"Please narrow the scope — '
            'decision point or retrospective?","scenario":""}'
        )

    out = it.triage_intake(msg, analyze_fn=over_ask)
    assert out["intent"] == "ready_scenario"
    assert "Taylor Swift" in out["scenario"]
    assert out["reply"] == ""


def test_fallback_short_without_llm():
    def boom(system, user):
        raise RuntimeError("no llm")

    out = it.triage_intake("hi", analyze_fn=boom)
    assert out["intent"] == "meta_chat"
    assert out["reply"]


def test_fallback_long_without_llm():
    def boom(system, user):
        raise RuntimeError("no llm")

    msg = "Predict the economic impact of a US rate hike on Chinese exporters over 12 months"
    out = it.triage_intake(msg, analyze_fn=boom)
    assert out["intent"] == "ready_scenario"
    assert out["scenario"] == msg


def test_vague_non_chitchat_stays_ready():
    """Even a vague topic ask must pass through — never gate on quality."""
    def fake(system, user):
        return '{"intent":"ready_scenario","reply":"","scenario":"something about AI"}'

    out = it.triage_intake("something about AI", analyze_fn=fake)
    assert out["intent"] == "ready_scenario"
