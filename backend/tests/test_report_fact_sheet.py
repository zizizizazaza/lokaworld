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
    apply_audit_autofix,
    audit_report_consistency,
    build_fact_sheet,
    extract_numeric_digest,
    render_fact_sheet_md,
    validate_fact_sheet,
)


def _good_sheet():
    return {
        "topic_kind": "economic",
        "currency_unit": "SGD million",
        "metrics": [
            {"key": "attendance", "label": "Attendance", "value": [300, 360],
             "unit": "thousand", "source": "WEB", "note": "6 shows x 55k"},
            {"key": "ticket_revenue", "label": "Tickets", "value": [120, 150],
             "unit": "SGD million", "source": "MODELED",
             "primary_input": True, "note": ""},
            {"key": "hotel_revenue", "label": "Hotels", "value": [85, 110],
             "unit": "SGD million", "source": "MODELED",
             "primary_input": True, "note": ""},
            {"key": "fnb_revenue", "label": "F&B", "value": [45, 65],
             "unit": "SGD million", "source": "MODELED",
             "primary_input": True, "note": ""},
            {"key": "gst_rate", "label": "GST", "value": 9, "unit": "%",
             "source": "WEB", "note": "IRAS 2024"},
        ],
        "baseline_facts": [
            {"key": "stadium_capacity", "label": "National Stadium capacity",
             "value": 55000, "unit": "seats", "note": "search result 1"},
        ],
        "scenarios": {
            "bull": {"direct": [400, 500], "indirect": [500, 600],
                     "total": [900, 1100], "multiplier": [2.1, 2.3],
                     "gdp_contribution": [600, 700], "probability": 0.25},
            "base": {"direct": [300, 400], "indirect": [350, 450],
                     "total": [650, 850], "multiplier": [2.0, 2.2],
                     "gdp_contribution": [400, 500], "probability": 0.5},
            "bear": {"direct": [200, 250], "indirect": [200, 250],
                     "total": [400, 500], "multiplier": [1.9, 2.1],
                     "gdp_contribution": [250, 300], "probability": 0.25},
        },
    }


def _outcome_sheet():
    """Non-economic topic: outcome-shaped scenarios."""
    fs = _good_sheet()
    fs["topic_kind"] = "other"
    fs["scenarios"] = {
        "bull": {"outcome": [0.7, 0.8], "probability": 0.3},
        "base": {"outcome": [0.5, 0.6], "probability": 0.5},
        "bear": {"outcome": [0.2, 0.3], "probability": 0.2},
    }
    return fs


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
        # bear=2100, base=750, bull=1000 — base sits BELOW both ends, which is
        # disorder in any direction. The rule was "bear < base < bull" until
        # that was found to reject loss-shaped topics (a credit contraction is
        # largest in the bear case), so it now demands monotonicity rather than
        # a direction; this case fails either way.
        fs = _good_sheet()
        fs["scenarios"]["bear"] = {
            "direct": [900, 1100], "indirect": [1000, 1200],
            "total": [1900, 2300], "multiplier": [2.0, 2.2],
            "probability": 0.25,
        }
        errs = validate_fact_sheet(fs)
        assert any("monotonically" in e for e in errs), errs

    def test_accepts_loss_shaped_scenarios(self):
        # bear > base > bull is correct whenever the quantity measures damage.
        # Seven consecutive shipped runs were rejected for exactly this and
        # generated with no numeric locking at all.
        fs = _good_sheet()
        fs["scenarios"]["bear"], fs["scenarios"]["bull"] = (
            fs["scenarios"]["bull"], fs["scenarios"]["bear"])
        fs["scenarios"]["bear"]["probability"] = 0.25
        fs["scenarios"]["bull"]["probability"] = 0.25
        errs = [e for e in validate_fact_sheet(fs) if "monotonic" in e]
        assert errs == []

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

    def test_economic_requires_gdp_contribution(self):
        fs = _good_sheet()
        del fs["scenarios"]["base"]["gdp_contribution"]
        errs = validate_fact_sheet(fs)
        assert any("gdp_contribution missing" in e for e in errs)

    def test_gdp_contribution_cannot_exceed_total(self):
        fs = _good_sheet()
        fs["scenarios"]["base"]["gdp_contribution"] = [900, 1000]  # > total
        errs = validate_fact_sheet(fs)
        assert any("exceeds" in e for e in errs)

    def test_gdp_contribution_must_be_ordered(self):
        fs = _good_sheet()
        fs["scenarios"]["bull"]["gdp_contribution"] = [200, 250]  # < bear's
        errs = validate_fact_sheet(fs)
        # bear=275, base=450, bull=225 — base above both ends.
        assert any("gdp_contribution must run monotonically" in e
                   for e in errs), errs

    def test_non_economic_topic_allows_missing_scenarios(self):
        fs = _good_sheet()
        fs["topic_kind"] = "other"
        del fs["scenarios"]
        assert validate_fact_sheet(fs) == []

    def test_outcome_shape_scenarios_pass(self):
        assert validate_fact_sheet(_outcome_sheet()) == []

    def test_outcome_shape_bad_probability_sum(self):
        fs = _outcome_sheet()
        for s in fs["scenarios"].values():
            s["probability"] = 0.6
        errs = validate_fact_sheet(fs)
        assert any("probabilities sum" in e for e in errs)

    def test_outcome_shape_requires_numeric_outcome(self):
        fs = _outcome_sheet()
        fs["scenarios"]["base"]["outcome"] = "high"
        errs = validate_fact_sheet(fs)
        assert any("outcome must be numeric" in e for e in errs)

    def test_bad_baseline_fact_rejected(self):
        fs = _good_sheet()
        fs["baseline_facts"] = [{"label": "no key or value"}]
        errs = validate_fact_sheet(fs)
        assert any("baseline_facts[0]" in e for e in errs)

    # ── headline vs base-scenario cross-checks ──
    # base scenario in _good_sheet: direct [300,400] indirect [350,450]
    # total [650,850] gdp [400,500]

    def test_headline_total_conflicting_with_base_rejected(self):
        fs = _good_sheet()
        fs["metrics"].append({
            "key": "total_economic_impact", "label": "Total impact",
            "value": [320, 400], "unit": "SGD million",
            "source": "WEB", "note": ""})  # mid 360 vs base.total mid 750
        errs = validate_fact_sheet(fs)
        assert any("total_economic_impact" in e and "scenarios.base.total" in e
                   for e in errs)

    def test_headline_total_matching_base_passes(self):
        fs = _good_sheet()
        fs["metrics"].append({
            "key": "total_economic_impact", "label": "Total impact",
            "value": [650, 850], "unit": "SGD million",
            "source": "MODELED", "primary_input": True, "note": ""})
        assert validate_fact_sheet(fs) == []

    def test_headline_direct_checked_against_base_direct(self):
        fs = _good_sheet()
        fs["metrics"].append({
            "key": "total_direct_impact", "label": "Direct",
            "value": [500, 600], "unit": "SGD million",
            "source": "MODELED", "note": ""})  # mid 550 vs base.direct mid 350
        errs = validate_fact_sheet(fs)
        assert any("scenarios.base.direct" in e for e in errs)

    def test_gdp_metric_checked_against_base_gdp(self):
        fs = _good_sheet()
        fs["metrics"].append({
            "key": "gdp_contribution", "label": "GDP value-add",
            "value": [160, 220], "unit": "SGD million",
            "source": "MODELED", "note": ""})  # mid 190 vs base gdp mid 450
        errs = validate_fact_sheet(fs)
        assert any("gdp_contribution" in e and "scenarios.base" in e
                   for e in errs)

    def test_non_currency_total_metric_not_cross_checked(self):
        fs = _good_sheet()
        fs["metrics"].append({
            "key": "total_attendance", "label": "Attendance",
            "value": [300000, 360000], "unit": "persons",
            "source": "MODELED", "note": ""})
        assert validate_fact_sheet(fs) == []


class TestRenderFactSheetMd:
    def test_renders_metrics_and_scenarios(self):
        md = render_fact_sheet_md(_good_sheet())
        assert "ticket_revenue" in md
        assert "120–150" in md
        assert "| bull |" in md and "| bear |" in md
        assert "SGD million" in md

    def test_renders_baseline_facts_and_gdp_column(self):
        md = render_fact_sheet_md(_good_sheet())
        assert "REAL-WORLD BASELINE FACTS" in md
        assert "stadium_capacity" in md
        assert "gdp_contribution" in md
        assert "600–700" in md

    def test_renders_outcome_shape(self):
        md = render_fact_sheet_md(_outcome_sheet())
        assert "| scenario | outcome | probability |" in md
        assert "0.5–0.6" in md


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
        # main call + note-arithmetic spot check (which errors on the empty
        # queue and is treated as "no findings")
        assert len(llm.json_calls) == 2

    def test_retries_on_validation_failure_then_succeeds(self):
        bad = _good_sheet()
        bad["scenarios"]["base"]["total"] = [9999, 10000]
        llm = _StubLLM(json_responses=[bad, _good_sheet()])
        fs = build_fact_sheet(llm, "predict X")
        assert fs is not None
        assert len(llm.json_calls) == 3  # attempt1 + attempt2 + note check
        # The retry prompt must carry the specific validator errors
        retry_user = llm.json_calls[1][-1]["content"]
        assert "must match within 10%" in retry_user

    def test_locks_a_flawed_sheet_rather_than_none(self):
        # Returning None costs the whole locking mechanism: no locked numbers,
        # no cross-section digests, no autofix baseline, every chapter free to
        # invent its own figures. It happened on 26 of 158 shipped reports. A
        # sheet the validator still objects to gives all six chapters ONE set
        # of numbers to quote, which is the entire point of having one.
        bad = _good_sheet()
        del bad["scenarios"]
        llm = _StubLLM(json_responses=[bad, bad])
        fs = build_fact_sheet(llm, "predict X", max_attempts=2)
        assert fs is not None
        assert fs["metrics"] == bad["metrics"]

    def test_a_sheet_with_no_usable_metrics_is_still_refused(self):
        # The bar is only that it can be rendered and quoted. Below that there
        # is nothing to lock and downstream code would read an empty sheet as
        # if it were authoritative.
        empty = _good_sheet()
        empty["metrics"] = []
        llm = _StubLLM(json_responses=[empty, empty])
        assert build_fact_sheet(llm, "predict X", max_attempts=2) is None

    def test_never_raises_on_llm_error(self):
        llm = _StubLLM(json_responses=[])  # raises inside
        assert build_fact_sheet(llm, "predict X") is None

    def test_note_arithmetic_mismatch_triggers_retry(self):
        # attempt1: valid sheet, note check flags a mismatch → retry;
        # attempt2: valid sheet, note check clean → accepted.
        llm = _StubLLM(json_responses=[
            _good_sheet(),
            {"mismatches": [{"key": "ticket_revenue",
                             "problem": "note says 60k x 2-2.5k but locked 120-150"}]},
            _good_sheet(),
            {"mismatches": []},
        ])
        fs = build_fact_sheet(llm, "predict X")
        assert fs is not None
        assert len(llm.json_calls) == 4
        retry_user = llm.json_calls[2][-1]["content"]
        assert "note arithmetic mismatch" in retry_user

    def test_note_mismatch_on_final_attempt_still_accepts_sheet(self):
        llm = _StubLLM(json_responses=[
            _good_sheet(),
            {"mismatches": [{"key": "a", "problem": "x"}]},
            _good_sheet(),
            {"mismatches": [{"key": "a", "problem": "x"}]},
        ])
        assert build_fact_sheet(llm, "predict X", max_attempts=2) is not None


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


_QUOTE = "the GDP contribution equals SGD 65-75M by our formula"
_DOC = f"Intro paragraph.\n\nAs computed, {_QUOTE}, which anchors the case.\n"


def _issue(**over):
    base = {"severity": "high", "type": "arithmetic_error", "quote": _QUOTE,
            "problem": "formula does not reproduce the stated result",
            "suggestion": "quote the locked 200-300M instead"}
    base.update(over)
    return base


class TestApplyAuditAutofix:
    def test_applies_high_severity_unique_quote(self):
        llm = _StubLLM(chat_response="the GDP contribution is SGD 200-300M (locked)")
        out, issues = apply_audit_autofix(
            llm, _DOC, {"issues": [_issue()]}, "fact sheet md")
        assert _QUOTE not in out
        assert "SGD 200-300M (locked)" in out
        assert issues[0]["autofix"] == "applied"

    def test_skips_medium_severity(self):
        llm = _StubLLM(chat_response="rewrite")
        out, issues = apply_audit_autofix(
            llm, _DOC, {"issues": [_issue(severity="medium")]}, None)
        assert out == _DOC
        assert issues[0]["autofix"] == "skipped"

    def test_fixes_cross_section_conflict(self):
        # 2026-09: cross_section_conflict became autofixable. It is the second-
        # largest class in shipped audits (721 of 2,809) and the one a reader
        # notices first — "10-30 bp" in the summary against "10-20 bp" in the
        # body. The unique-anchor rule is what makes it safe to rewrite.
        llm = _StubLLM(chat_response="the GDP contribution is SGD 200-300M (locked)")
        out, issues = apply_audit_autofix(
            llm, _DOC, {"issues": [_issue(type="cross_section_conflict")]}, None)
        assert _QUOTE not in out
        assert issues[0]["autofix"] == "applied"

    def test_skips_non_numeric_issue_types(self):
        llm = _StubLLM(chat_response="rewrite")
        out, issues = apply_audit_autofix(
            llm, _DOC, {"issues": [_issue(type="implausible_value")]}, None)
        assert out == _DOC
        assert issues[0]["autofix"] == "skipped"

    def test_anchors_through_markdown_emphasis(self):
        # THE dominant anchor failure in shipped audits. The audit LLM quotes
        # what it read, so bold markers are absent from its quote while the
        # report still carries them. Measured over 68 audits / 2,464 findings:
        # ignoring emphasis takes unique anchors from 30.4% to 42.2%.
        bolded = _DOC.replace("SGD 65-75M", "**SGD 65-75M**")
        llm = _StubLLM(chat_response="the GDP contribution is SGD 200-300M (locked)")
        out, issues = apply_audit_autofix(llm, bolded, {"issues": [_issue()]}, None)
        assert issues[0]["autofix"] == "applied"
        assert "SGD 200-300M (locked)" in out
        # The splice replaces the real span, markers included — no orphan `**`.
        assert "****" not in out

    def test_anchors_across_a_line_wrap(self):
        # The audit LLM re-emits a quote it read across a line wrap, so its
        # copy differs from the report by a newline-vs-space. Exact matching
        # skipped 1,206 of 2,809 shipped findings on exactly this.
        wrapped = _DOC.replace("GDP contribution equals", "GDP contribution\nequals")
        llm = _StubLLM(chat_response="the GDP contribution is SGD 200-300M (locked)")
        out, issues = apply_audit_autofix(llm, wrapped, {"issues": [_issue()]}, None)
        assert issues[0]["autofix"] == "applied"
        assert "SGD 200-300M (locked)" in out

    def test_skips_ambiguous_anchor(self):
        doc = _DOC + f"\nRepeated: {_QUOTE}.\n"
        llm = _StubLLM(chat_response="rewrite")
        out, issues = apply_audit_autofix(llm, doc, {"issues": [_issue()]}, None)
        assert out == doc
        assert issues[0]["autofix"] == "skipped_no_anchor"

    def test_skips_quote_not_in_document(self):
        llm = _StubLLM(chat_response="rewrite")
        out, issues = apply_audit_autofix(
            llm, _DOC, {"issues": [_issue(quote="totally absent quote text here")]},
            None)
        assert out == _DOC
        assert issues[0]["autofix"] == "skipped_no_anchor"

    def test_skips_degenerate_rewrite(self):
        llm = _StubLLM(chat_response="")
        out, issues = apply_audit_autofix(llm, _DOC, {"issues": [_issue()]}, None)
        assert out == _DOC
        assert issues[0]["autofix"] == "skipped_bad_rewrite"

    def test_llm_error_never_raises(self):
        llm = _StubLLM()
        llm._chat = RuntimeError("boom")
        out, issues = apply_audit_autofix(llm, _DOC, {"issues": [_issue()]}, None)
        assert out == _DOC
        assert issues[0]["autofix"] == "skipped_error"


class TestAutofixOnlyTouchesNumbers:
    """This pass fixes NUMBERS; anything else is unmandated editorial drift.

    One shipped report recorded 18 "applied" fixes of which 14 were byte-
    identical to the original and one quietly deleted information — "30 states
    and the District of Columbia" became "30 states" — on a finding whose own
    problem text said the original was consistent. Replayed across four
    reports, the two guards below take 35 applied rewrites down to 11, and
    every one of the 11 is a real numeric correction.
    """

    def test_believes_the_auditor_when_it_says_no_change_needed(self):
        # The auditor files these at severity "high" all the same, so severity
        # cannot filter them — and the call is skipped, not just the rewrite.
        llm = _StubLLM(chat_response="anything at all")
        out, issues = apply_audit_autofix(
            llm, _DOC, {"issues": [_issue(suggestion="No change needed.")]}, None)
        assert out == _DOC
        assert issues[0]["autofix"] == "skipped_no_change_needed"
        assert not llm.chat_calls, "should not spend a call on a benign finding"

    @pytest.mark.parametrize("suggestion", [
        "No change needed", "no change required.", "None", "N/A",
    ])
    def test_no_change_phrasings(self, suggestion):
        llm = _StubLLM(chat_response="rewrite")
        _, issues = apply_audit_autofix(
            llm, _DOC, {"issues": [_issue(suggestion=suggestion)]}, None)
        assert issues[0]["autofix"] == "skipped_no_change_needed"

    def test_identical_rewrite_is_not_applied(self):
        llm = _StubLLM(chat_response=_QUOTE)
        out, issues = apply_audit_autofix(llm, _DOC, {"issues": [_issue()]}, None)
        assert out == _DOC
        assert issues[0]["autofix"] == "skipped_no_number_change"

    def test_wording_only_rewrite_is_not_applied(self):
        # The real regression: same numbers, words removed. Blocking this is
        # the whole point — a "fix" that only deletes prose is not a fix.
        llm = _StubLLM(chat_response="the GDP contribution equals SGD 65-75M")
        out, issues = apply_audit_autofix(llm, _DOC, {"issues": [_issue()]}, None)
        assert out == _DOC
        assert issues[0]["autofix"] == "skipped_no_number_change"

    def test_a_real_number_change_still_applies(self):
        llm = _StubLLM(chat_response="the GDP contribution equals SGD 200-300M")
        out, issues = apply_audit_autofix(llm, _DOC, {"issues": [_issue()]}, None)
        assert "SGD 200-300M" in out
        assert issues[0]["autofix"] == "applied"

    def test_a_unit_only_correction_still_applies(self):
        # Numbers alone would call this unchanged, which would block a genuine
        # magnitude fix — hence the signature includes the unit word.
        doc = "Intro.\n\nThe programme costs about SGD 30.2 million a year.\n"
        llm = _StubLLM(chat_response="The programme costs about SGD 30.2 billion a year")
        out, issues = apply_audit_autofix(
            llm, doc,
            {"issues": [_issue(quote="The programme costs about SGD 30.2 million a year",
                               suggestion="fact sheet says billion")]},
            None)
        assert "30.2 billion" in out
        assert issues[0]["autofix"] == "applied"

    def test_percent_sign_counts_as_a_unit(self):
        doc = "Intro.\n\nPass-through reaches 0.3 percent of the index.\n"
        llm = _StubLLM(chat_response="Pass-through reaches 0.3% of the index")
        out, issues = apply_audit_autofix(
            llm, doc,
            {"issues": [_issue(quote="Pass-through reaches 0.3 percent of the index")]},
            None)
        # "percent" -> "%" is a real signature change, so it is allowed through;
        # the guard only blocks rewrites that touch no numeric token at all.
        assert issues[0]["autofix"] == "applied" and "0.3%" in out


class TestAuditNoiseFilters:
    """The audit's raw output is mostly noise (2026-09 measurements).

    Across all 69 shipped audits: 2,892 recorded issues collapse to 513 real
    ones — 533 are findings whose own suggestion says nothing needs doing, and
    the rest are the model restating the same finding. Both inflated the count
    we now show readers, and both burned an autofix LLM call each.
    """

    # A finding needs a `problem` to be a finding at all — see
    # test_drops_empty_shells below — so these carry one.
    @staticmethod
    def _issue(suggestion):
        return {"quote": "the total is SGD 65-75M",
                "problem": "conflicts with the fact sheet",
                "suggestion": suggestion}

    def test_drops_self_declared_non_findings(self):
        from app.services.report_fact_sheet import _is_non_finding
        for s in ("No issue.", "No conflict.", "No change needed", "none",
                  "N/A", "no discrepancy found", "OK", "consistent"):
            assert _is_non_finding(self._issue(s)), s

    def test_keeps_actionable_suggestions(self):
        from app.services.report_fact_sheet import _is_non_finding
        for s in ("Change to '10-20 basis points' to match the rest of the report.",
                  "Revise to 220,000-385,000 international visitors",
                  "No issue with the total, but the components must sum to it"):
            assert not _is_non_finding(self._issue(s)), s

    def test_drops_empty_shells(self):
        # A shipped run recorded ONE issue whose quote, problem and suggestion
        # were all null, and the report page told the reader it had 1 unresolved
        # high-severity numeric defect. 17 such shells exist across the corpus.
        from app.services.report_fact_sheet import _is_non_finding
        assert _is_non_finding({"quote": None, "problem": None,
                                "suggestion": None})
        assert _is_non_finding({"severity": "high", "type": "fact_sheet_conflict"})

    def test_keeps_deterministic_findings_that_have_no_quote(self):
        # exhibit_contradictions() emits no quote ON PURPOSE — the defect spans
        # two JSON blocks — but it always carries a problem.
        from app.services.report_fact_sheet import _is_non_finding
        assert not _is_non_finding({
            "quote": "", "problem": "'a' is [1, 2] in one exhibit and [9, 9] "
                                    "in another", "suggestion": "reconcile them",
            "source": "deterministic:exhibit_contradiction"})

    def test_dedupe_keeps_first_of_each(self):
        from app.services.report_fact_sheet import _dedupe_issues
        a = {"quote": "q1", "problem": "p1", "suggestion": "s1"}
        b = {"quote": "q1", "problem": "p1", "suggestion": "DIFFERENT"}
        c = {"quote": "q2", "problem": "p1", "suggestion": "s"}
        out = _dedupe_issues([a, b, c])
        assert len(out) == 2
        assert out[0]["suggestion"] == "s1"      # first wins

    def test_dedupe_ignores_whitespace_differences(self):
        from app.services.report_fact_sheet import _dedupe_issues
        assert len(_dedupe_issues([
            {"quote": "a  b", "problem": "x"},
            {"quote": "a\nb", "problem": "x"},
        ])) == 1

    def test_mark_anchorable_separates_missing_from_unmatched(self):
        from app.services.report_fact_sheet import _mark_anchorable
        doc = "The margin is **SGD 65-75M** in the base case, as computed above."
        issues = [
            {"quote": "The margin is SGD 65-75M in the base case"},   # present
            {"quote": "a sentence the report never contained at all"},  # invented
            {"quote": ""},                                             # deterministic
        ]
        _mark_anchorable(issues, doc)
        assert issues[0]["anchored"] is True
        assert issues[1]["anchored"] is False
        assert issues[2]["anchored"] is None
