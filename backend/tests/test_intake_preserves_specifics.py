"""The intake rewrite must not smooth away what the user actually said.

Production failure: a user asked about a Middle East hospital under DRG. The
scenario that reached the pipeline read "Under a DRG-based hospital
reimbursement system, how does the economic viability of high-cost inpatient
procedures change…" — no geography at all. The world model still found Abu
Dhabi from the structure the user confirmed, so the SIMULATION was Middle
Eastern while the REPORT, written from this text, came out American.

The loss was silent. Nothing downstream keeps the original message, so a
detail the rewrite drops is gone for the whole run.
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

from app.services.intake_triage import (  # noqa: E402
    _normalize, dropped_specifics,
)

# The real case, reconstructed.
USER = ("I want to look at hospitals in the Middle East, specifically Abu Dhabi, "
        "under a DRG-based reimbursement system. How does viability of high-cost "
        "inpatient procedures change as labour costs and drug prices move? "
        "Report in AED.")
REWRITTEN = ("Under a DRG-based hospital reimbursement system, how does the "
             "economic viability of high-cost inpatient procedures change as "
             "labor costs, drug prices, length of stay, case severity, and "
             "utilization change?")


class TestDetection:
    def test_catches_the_production_loss(self):
        lost = dropped_specifics(USER, REWRITTEN)
        assert "Abu Dhabi" in lost
        assert any("Middle East" in t for t in lost)
        assert "AED" in lost

    def test_reports_each_loss_once(self):
        # "Middle East" and "the Middle East" are one loss, not two.
        lost = dropped_specifics(USER, REWRITTEN)
        assert sum(1 for t in lost if "middle east" in t.lower()) == 1

    def test_quiet_when_everything_survived(self):
        assert dropped_specifics(USER, USER) == []

    def test_quiet_on_chitchat(self):
        assert dropped_specifics("hi there", "hi there") == []
        assert dropped_specifics("what can you do", "") == []

    def test_case_insensitive_survival(self):
        # A rewrite may change casing; that is not a loss.
        assert dropped_specifics("Look at ABU DHABI hospitals",
                                 "hospitals in abu dhabi") == []

    def test_degenerate_input(self):
        assert dropped_specifics("", "x") == []
        assert dropped_specifics("x", "") == []


class TestRestoration:
    def test_normalize_appends_what_was_dropped(self):
        out = _normalize({"intent": "ready_scenario", "reply": "",
                          "scenario": REWRITTEN}, USER)
        assert out["intent"] == "ready_scenario"
        assert "Abu Dhabi" in out["scenario"]
        assert "AED" in out["scenario"]
        # The original sentence is left intact; the detail is appended.
        assert out["scenario"].startswith(REWRITTEN[:40])

    def test_untouched_when_nothing_was_lost(self):
        out = _normalize({"intent": "ready_scenario", "reply": "",
                          "scenario": USER}, USER)
        assert out["scenario"] == USER
        assert "Context the user specified" not in out["scenario"]

    def test_meta_chat_is_not_touched(self):
        out = _normalize({"intent": "meta_chat", "reply": "Hi!",
                          "scenario": ""}, "hello")
        assert out["intent"] == "meta_chat"
        assert out["scenario"] == ""

    def test_empty_scenario_falls_back_to_the_user_text(self):
        out = _normalize({"intent": "ready_scenario", "reply": "",
                          "scenario": ""}, USER)
        assert out["scenario"] == USER.strip()
