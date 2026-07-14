"""Unit tests for report_fact_sheet — the numeric single-source-of-truth
pass. All LLM calls are stubbed; these tests cover the code-side arithmetic
validator, the retry loop, digest fallback, and audit shape handling."""

import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Stub heavyweight transitive deps (openai / zep_cloud) that app/__init__
# pulls in but this module never touches.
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

from app.services.report_fact_sheet import (  # noqa: E402
    audit_report_consistency,
    build_fact_sheet,
    extract_numeric_digest,
    render_fact_sheet_md,
    validate_fact_sheet,
)


def _good_sheet():
    return {
        "currency_unit": "SGD million",
        "metrics": [
            {"key": "attendance", "label": "Attendance", "value": [300, 360],
             "unit": "thousand", "source": "WEB", "note": "6 shows x 55k"},
            {"key": "ticket_revenue", "label": "Tickets", "value": [120, 150],
             "unit": "SGD million", "source": "MODELED", "note": ""},
            {"key": "hotel_revenue", "label": "Hotels", "value": [85, 110],
             "unit": "SGD million", "source": "MODELED", "note": ""},
            {"key": "fnb_revenue", "label": "F&B", "value": [45, 65],
             "unit": "SGD million", "source": "MODELED", "note": ""},
            {"key": "gst_rate", "label": "GST", "value": 9, "unit": "%",
             "source": "WEB", "note": "IRAS 2024"},
        ],
        "scenarios": {
            "bull": {"direct": [400, 500], "indirect": [500, 600],
                     "total": [900, 1100], "multiplier": [2.1, 2.3],
                     "probability": 0.25},
            "base": {"direct": [300, 400], "indirect": [350, 450],
                     "total": [650, 850], "multiplier": [2.0, 2.2],
                     "probability": 0.5},
            "bear": {"direct": [200, 250], "indirect": [200, 250],
                     "total": [400, 500], "multiplier": [1.9, 2.1],
                     "probability": 0.25},
        },
    }


class TestValidateFactSheet:
    def test_good_sheet_passes(self):
        assert validate_fact_sheet(_good_sheet()) == []

    def test_rejects_non_dict(self):
        assert validate_fact_sheet([]) != []

    def test_rejects_too_few_metrics(self):
        fs = _good_sheet()
        fs["metrics"] = fs["metrics"][:2]
        assert any("at least 5" in e for e in validate_fact_sheet(fs))

    def test_rejects_component_total_mismatch(self):
        fs = _good_sheet()
        fs["scenarios"]["base"]["total"] = [2000, 2200]  # ≠ direct+indirect
        errs = validate_fact_sheet(fs)
        assert any("must match within 10%" in e for e in errs)

    def test_rejects_bad_multiplier(self):
        fs = _good_sheet()
        fs["scenarios"]["base"]["multiplier"] = [5.0, 6.0]
        errs = validate_fact_sheet(fs)
        assert any("multiplier" in e for e in errs)

    def test_rejects_unordered_scenarios(self):
        fs = _good_sheet()
        # Make bear the biggest, keeping bear internally consistent
        fs["scenarios"]["bear"] = {
            "direct": [900, 1100], "indirect": [1000, 1200],
            "total": [1900, 2300], "multiplier": [2.0, 2.2],
            "probability": 0.25,
        }
        errs = validate_fact_sheet(fs)
        assert any("bear < base < bull" in e for e in errs)

    def test_rejects_bad_probability_sum(self):
        fs = _good_sheet()
        for s in fs["scenarios"].values():
            s["probability"] = 0.6  # sums to 1.8
        errs = validate_fact_sheet(fs)
        assert any("probabilities sum" in e for e in errs)

    def test_missing_scenarios(self):
        fs = _good_sheet()
        del fs["scenarios"]
        assert any("scenarios missing" in e for e in validate_fact_sheet(fs))


class TestRenderFactSheetMd:
    def test_renders_metrics_and_scenarios(self):
        md = render_fact_sheet_md(_good_sheet())
        assert "ticket_revenue" in md
        assert "120–150" in md
        assert "| bull |" in md and "| bear |" in md
        assert "SGD million" in md


class _StubLLM:
    """chat_json returns queued responses in order; chat returns a fixed str."""

    def __init__(self, json_responses=None, chat_response="- metric: 1"):
        self._json = list(json_responses or [])
        self._chat = chat_response
        self.json_calls = []
        self.chat_calls = []

    def chat_json(self, messages, temperature=0.3, **kw):
        self.json_calls.append(messages)
        if not self._json:
            raise RuntimeError("no queued response")
        return self._json.pop(0)

    def chat(self, messages, temperature=0.5, max_tokens=4096, **kw):
        self.chat_calls.append(messages)
        if isinstance(self._chat, Exception):
            raise self._chat
        return self._chat


class TestBuildFactSheet:
    def test_returns_valid_sheet_first_try(self):
        llm = _StubLLM(json_responses=[_good_sheet()])
        fs = build_fact_sheet(llm, "predict X", scenario_mode="dual")
        assert fs is not None
        assert len(llm.json_calls) == 1

    def test_retries_on_validation_failure_then_succeeds(self):
        bad = _good_sheet()
        bad["scenarios"]["base"]["total"] = [9999, 10000]
        llm = _StubLLM(json_responses=[bad, _good_sheet()])
        fs = build_fact_sheet(llm, "predict X")
        assert fs is not None
        assert len(llm.json_calls) == 2
        # The retry prompt must carry the specific validator errors
        retry_user = llm.json_calls[1][-1]["content"]
        assert "must match within 10%" in retry_user

    def test_gives_up_after_max_attempts(self):
        bad = _good_sheet()
        del bad["scenarios"]
        llm = _StubLLM(json_responses=[bad, bad])
        assert build_fact_sheet(llm, "predict X", max_attempts=2) is None

    def test_never_raises_on_llm_error(self):
        llm = _StubLLM(json_responses=[])  # raises inside
        assert build_fact_sheet(llm, "predict X") is None


class TestExtractNumericDigest:
    def test_returns_llm_digest(self):
        llm = _StubLLM(chat_response="- total: SGD 1.2B\n- jobs: 5000")
        d = extract_numeric_digest(llm, "Core Findings", "content " * 100)
        assert "SGD 1.2B" in d

    def test_falls_back_to_truncation_on_error(self):
        llm = _StubLLM()
        llm._chat = RuntimeError("boom")
        content = "x" * 5000
        d = extract_numeric_digest(llm, "Core Findings", content)
        assert d == content[:1500]

    def test_falls_back_on_empty_response(self):
        llm = _StubLLM(chat_response="")
        content = "y" * 5000
        assert extract_numeric_digest(llm, "t", content) == content[:1500]


class TestAuditReportConsistency:
    def test_returns_issue_list(self):
        issues = {"issues": [{"severity": "high", "type": "arithmetic_error",
                              "quote": "1+1=3", "problem": "wrong",
                              "suggestion": "1+1=2"}]}
        llm = _StubLLM(json_responses=[issues])
        out = audit_report_consistency(llm, "report text", "fact sheet md")
        assert out is not None and len(out["issues"]) == 1

    def test_none_on_bad_shape(self):
        llm = _StubLLM(json_responses=[{"nope": True}])
        assert audit_report_consistency(llm, "report", None) is None

    def test_none_on_llm_error(self):
        llm = _StubLLM(json_responses=[])
        assert audit_report_consistency(llm, "report", None) is None
