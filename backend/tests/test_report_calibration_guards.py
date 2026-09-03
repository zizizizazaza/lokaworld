"""Unit tests for the deterministic report guards added 2026-09.

Two things the geography plumbing and the fact-sheet prompt rules cannot
guarantee on their own, because prompts are probabilistic:

  * a calibration row that never converted the currency, and
  * a chapter that blew its word budget.

Both are decidable in code, which is the point — they are the part of the
"no US number will silently pass as a local benchmark" promise that does not
depend on the model cooperating.

Source of the calibration case: proj_a19a9b1c1e4f, an Abu Dhabi hospital run
whose Methodology chapter pinned an AED baseline to the US Medicare IPPS rate
and called the gap 0%.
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

from app.services import report_agent as ra  # noqa: E402
from app.services.report_fact_sheet import (  # noqa: E402
    _autofix_alters_operands,
    bridge_sum_errors,
    degenerate_range_errors,
    derived_cycle_errors,
    derived_metric_errors,
    exhibit_contradictions,
    exhibit_sign_conflicts,
    name_note_conflicts,
    repair_derived_metrics,
    sheet_currency_conflicts,
    undeclared_modeled_money_errors,
    validate_fact_sheet,
)


class TestCrossCurrencyCalibration:
    # The exact row that shipped. AED 10,000 is about USD 2,723.
    SHIPPED = ("| DRG base rate AED 10,000/case | Medicare IPPS base rate "
               "USD 10,000/case (FY2024) | 0% (proxy, currency-adjusted) "
               "| https://www.cms.gov/x |")

    def test_catches_the_shipped_defect(self):
        errs = ra._cross_currency_calibration_errors(self.SHIPPED)
        assert len(errs) == 1
        assert "AED" in errs[0] and "USD" in errs[0]

    def test_reports_each_bad_row_once(self):
        errs = ra._cross_currency_calibration_errors(
            self.SHIPPED + "\n" + self.SHIPPED)
        assert len(errs) == 2

    def test_quiet_when_the_conversion_was_actually_done(self):
        assert not ra._cross_currency_calibration_errors(
            "| DRG base rate AED 10,000/case | Medicare IPPS USD 2,723/case | 0% | u |")

    def test_quiet_on_a_single_currency(self):
        assert not ra._cross_currency_calibration_errors(
            "| Labor share USD 60 | Observed USD 61 | 2% | u |")

    def test_quiet_on_near_parity_pairs(self):
        # EUR/USD is ~1.08, so an honest conversion leaves an 8% gap — well
        # outside the 3% "nobody converted this" tolerance.
        assert not ra._cross_currency_calibration_errors(
            "| Fee USD 100 | Observed EUR 92 | 1% | u |")

    def test_quiet_when_the_row_admits_the_gap(self):
        # Same unconverted numbers, but the row states the real deviation
        # instead of claiming they agree — nothing is being passed off.
        assert not ra._cross_currency_calibration_errors(
            "| Rate AED 10,000 | Rate USD 10,000 | 267% | u |")

    def test_quiet_without_a_deviation_claim(self):
        assert not ra._cross_currency_calibration_errors(
            "| Rate AED 10,000 | Rate USD 10,000 | not quantifiable | u |")

    def test_ignores_prose_and_separator_rows(self):
        assert not ra._cross_currency_calibration_errors(
            "AED 10,000 and USD 10,000 both appear here, 0%.")
        assert not ra._cross_currency_calibration_errors("|---|---|---|---|")


class TestSectionWordBudget:
    def test_executive_summary_gets_the_tightest_cap(self):
        # Overshot its cap by 27% at 550 — more than any other chapter — and is
        # the one where length hurts most, so it was tightened to 450.
        assert ra._section_word_cap("Executive Summary — X", 3) == 450
        # Index 0 is the fallback: the outline pins the summary to slot 1 but
        # does not guarantee the exact English wording.
        assert ra._section_word_cap("Overview", 0) == 450

    def test_methodology_is_not_squeezed(self):
        # The credibility spine carries the calibration table, the provenance
        # statement and the metric definitions. Cutting here would trade what
        # makes the numbers believable for a shorter document.
        assert ra._section_word_cap(
            "Methodology & Key Metric Construction — Y", 1) == 1000

    def test_scenario_analysis_gets_room_for_three_paths(self):
        assert ra._section_word_cap("Scenario Analysis — Y", 4) == 1000

    def test_other_sections_get_the_default(self):
        assert ra._section_word_cap("Core Findings — Z", 2) == 900

    def test_six_section_caps_fit_the_total_budget(self):
        # The arithmetic that forces 5-6 sections: the per-section caps must sum
        # to less than the 6,000 narrative ceiling, or the two budgets
        # contradict each other and no chapter can satisfy both.
        titles = [("Executive Summary", 0), ("Methodology & Key Metric", 1),
                  ("Situation Assessment", 2), ("Core Findings", 3),
                  ("Scenario Analysis", 4), ("Implications", 5)]
        assert sum(ra._section_word_cap(t, i) for t, i in titles) <= 5500

    def test_exhibit_json_is_not_reading_load(self):
        body = "alpha beta gamma"
        ex = ('[[exhibit]] {"type":"comparison","title":"delta epsilon zeta"} '
              '[[/exhibit]]')
        assert ra._prose_word_count(f"{body}\n{ex}") == 3
        assert ra._prose_word_count("aa [[chart:gdp]] bb") == 2

    def test_table_text_counts(self):
        # Excluding tables would let the budget be met by moving prose into
        # cells — a 35-row table is exactly what the budget exists to stop.
        assert ra._prose_word_count("| one | two |\n|---|---|\n| three | four |") == 4


class TestEnglishRepairChunking:
    def test_splits_on_blank_lines_only(self):
        para = "x" * 3000
        chunks = ra._split_for_english_repair("\n\n".join([para] * 4))
        assert len(chunks) > 1
        # No chunk may start or end mid-paragraph.
        for c in chunks:
            assert c.strip().startswith("x") and c.strip().endswith("x")

    def test_short_text_stays_whole(self):
        assert ra._split_for_english_repair("one para only") == ["one para only"]

    def test_an_oversized_paragraph_is_not_chopped(self):
        # Better to keep one Chinese paragraph than to corrupt the markdown of
        # the whole chapter by cutting mid-sentence.
        big = "y" * (ra._REPAIR_CHUNK_CHARS * 2)
        assert ra._split_for_english_repair(big) == [big]

    def test_protected_tokens_are_never_split(self):
        token = ra._PROTECT_TOKEN.format(0)
        text = "\n\n".join(["a" * 4000, f"before {token} after", "b" * 4000])
        chunks = ra._split_for_english_repair(text)
        assert sum(c.count(token) for c in chunks) == 1
        assert any(token in c and "before" in c and "after" in c for c in chunks)


class TestExhibitContradictions:
    """Deterministic cross-exhibit checks (issue #2, 2026-09).

    Exhibits are structured JSON, so a contradiction between two of them is
    decidable without a model — and the LLM audit demonstrably misses these:
    the 100x scale error below shipped in a real report the audit had passed.
    """

    from app.services import report_fact_sheet as rfs  # noqa: E402

    @staticmethod
    def _md(*specs):
        import json as _json
        return "\n\n".join(
            f"[[exhibit]]{_json.dumps(s, ensure_ascii=False)}[[/exhibit]]"
            for s in specs)

    def test_catches_percent_vs_fraction_scale_error(self):
        # The shipped case: the same share plotted as 12-18 and as 0.12-0.18.
        md = self._md(
            {"type": "comparison", "unit": "share of eligible households",
             "title": "A", "series": [{"label": "enrolled", "lo": 12, "hi": 18}]},
            {"type": "comparison", "unit": "share of eligible households",
             "title": "B", "series": [{"label": "enrolled", "lo": 0.12, "hi": 0.18}]})
        found = self.rfs.exhibit_contradictions(md)
        assert len(found) == 1
        assert "100x" in found[0]["problem"]
        assert found[0]["type"] == "cross_section_conflict"

    def test_catches_mirrored_bounds_via_paired_rows(self):
        # The shipped Abu Dhabi case. The labels differ by a qualifier, so the
        # proof is that three OTHER rows match exactly.
        a = {"type": "comparison", "unit": "AED per case", "title": "CM by dept",
             "series": [{"label": "Orthopedics", "lo": 8000, "hi": 22000},
                        {"label": "Cardiology", "lo": -18000, "hi": -5000},
                        {"label": "Oncology", "lo": -42000, "hi": -30000},
                        {"label": "Neurosurgery", "lo": -55000, "hi": -40000}]}
        b = {"type": "comparison", "unit": "AED per case", "title": "Headroom",
             "series": [{"label": "Orthopedics headroom", "lo": 8000, "hi": 22000},
                        {"label": "Cardiology headroom", "lo": -5000, "hi": 18000},
                        {"label": "Oncology headroom", "lo": -42000, "hi": -30000},
                        {"label": "Neurosurgery headroom", "lo": -55000, "hi": -40000}]}
        found = self.rfs.exhibit_contradictions(self._md(a, b))
        assert len(found) == 1
        assert "cardiology" in found[0]["problem"]
        # The evidence for treating the two charts as one table must be stated.
        assert "agree exactly on 3 other rows" in found[0]["problem"]

    def test_quiet_when_only_one_row_is_shared(self):
        # One matching row is not proof the two exhibits plot the same table,
        # so a differing row is a different measure, not a defect.
        a = {"unit": "x", "title": "A",
             "series": [{"label": "alpha", "lo": 1, "hi": 2},
                        {"label": "beta", "lo": 10, "hi": 20}]}
        b = {"unit": "x", "title": "B",
             "series": [{"label": "alpha ratio", "lo": 1, "hi": 2},
                        {"label": "beta ratio", "lo": 100, "hi": 200}]}
        assert self.rfs.exhibit_contradictions(self._md(a, b)) == []

    def test_quiet_on_overlapping_ranges(self):
        md = self._md(
            {"unit": "x", "title": "A", "series": [{"label": "a", "lo": 10, "hi": 20}]},
            {"unit": "x", "title": "B", "series": [{"label": "a", "lo": 15, "hi": 25}]})
        assert self.rfs.exhibit_contradictions(md) == []

    def test_quiet_across_different_units(self):
        md = self._md(
            {"unit": "usd", "title": "A", "series": [{"label": "a", "lo": 1, "hi": 2}]},
            {"unit": "percent", "title": "B", "series": [{"label": "a", "lo": 90, "hi": 95}]})
        assert self.rfs.exhibit_contradictions(md) == []

    def test_touching_ranges_are_a_conflict(self):
        # [-18000,-5000] vs [-5000,18000] share exactly one point. A plain
        # "do they overlap" test called these compatible and said nothing.
        assert self.rfs._ranges_conflict(-18000, -5000, -5000, 18000)
        assert not self.rfs._ranges_conflict(10, 20, 12, 25)

    def test_findings_carry_no_anchor_on_purpose(self):
        # A defect that lives ACROSS two JSON blocks has no verbatim span, so
        # autofix must skip it and report it to a human rather than rewrite a
        # guess into one of the two exhibits.
        md = self._md(
            {"unit": "x", "title": "A", "series": [{"label": "a", "lo": 1, "hi": 2}]},
            {"unit": "x", "title": "B", "series": [{"label": "a", "lo": 100, "hi": 200}]})
        found = self.rfs.exhibit_contradictions(md)
        assert found and found[0]["quote"] == ""

    def test_unparseable_exhibit_is_skipped_not_raised(self):
        assert self.rfs.exhibit_contradictions("[[exhibit]]{not json[[/exhibit]]") == []
        assert self.rfs.exhibit_contradictions("") == []


class TestExhibitAxisClaims:
    """An exhibit's caption must measure its axis in the axis's own unit.

    `unit` says what the axis means; `title` and `delta` are free text beside
    it, and nothing compared the two. A shipped chart plotted AED 30,000 /
    33,000 / 65,000 on an axis labelled "AED per case" and captioned it
    "Behavioral trigger points diverge by 8-20 pp across the system". The gap
    between AED 34,000 and AED 65,000 is not eight to twenty percentage points
    of anything.
    """

    @staticmethod
    def _ex(**spec):
        import json as _json
        base = {"type": "comparison", "unit": "AED per case",
                "series": [{"label": "a", "lo": 30000, "hi": 34000},
                           {"label": "b", "lo": 65000, "hi": 75000}]}
        base.update(spec)
        return f"[[exhibit]]{_json.dumps(base, ensure_ascii=False)}[[/exhibit]]"

    def test_catches_the_shipped_caption(self):
        errs = ra._exhibit_axis_claim_errors(self._ex(
            title="Behavioral trigger points diverge by 8–20 pp across the system",
            delta="Spread: 8–20 pp"))
        assert len(errs) == 1
        assert "AED per case" in errs[0]

    def test_checks_the_delta_field_too(self):
        assert ra._exhibit_axis_claim_errors(self._ex(
            title="Trigger points by unit", delta="Spread: 12 percentage points"))

    def test_a_percentage_that_is_not_about_the_spread_is_fine(self):
        # A caption may describe a change in percent while the axis is money.
        assert ra._exhibit_axis_claim_errors(self._ex(
            title="Revenue falls 12% under the Bear scenario",
            delta="−12% vs base")) == []

    def test_a_spread_stated_in_the_axis_unit_is_fine(self):
        assert ra._exhibit_axis_claim_errors(self._ex(
            title="Trigger points diverge by AED 31,000",
            delta="Spread: AED 31,000")) == []

    def test_percent_axes_are_not_checked(self):
        assert ra._exhibit_axis_claim_errors(self._ex(
            unit="percentage points",
            title="Margins diverge by 8–20 pp",
            series=[{"label": "a", "lo": 8, "hi": 12}])) == []

    def test_unparseable_or_absent_exhibits(self):
        assert ra._exhibit_axis_claim_errors("") == []
        assert ra._exhibit_axis_claim_errors("[[exhibit]]{not json[[/exhibit]]") == []
        assert ra._exhibit_axis_claim_errors("no exhibits here at all") == []

    def test_wired_into_the_claim_gate(self):
        src = (Path(__file__).resolve().parents[1]
               / "app" / "services" / "report_agent.py").read_text(encoding="utf-8")
        assert "_exhibit_axis_claim_errors(response)" in src


class TestTableMarkup:
    """Bold cannot span a table cell — the renderer prints the asterisks.

    Reached a client-facing PDF as:

        **Balance-billing
        trigger AED 55,000 Modeled
        threshold**

    from a row that opened `**` in cell 1 and closed it in cell 3. Decidable
    with no model: an odd `**` count in a cell is a marker with nowhere to
    close. Fires on 2 of 137 shipped reports, both genuinely broken.
    """

    def test_catches_bold_spanning_cells(self):
        row = ("| **Balance-billing trigger | AED 55,000 | Modeled threshold** "
               "| Raise balance billing |")
        errs = ra._table_markup_errors(row)
        assert len(errs) == 1 and "跨了单元格" in errs[0]

    def test_bold_inside_one_cell_is_fine(self):
        assert ra._table_markup_errors(
            "| **Balance-billing trigger** | AED 55,000 | **Modeled** |") == []

    def test_a_row_with_no_bold_is_fine(self):
        assert ra._table_markup_errors("| a | b | c |") == []

    def test_separator_rows_are_skipped(self):
        assert ra._table_markup_errors("|---|:--:|---|") == []

    def test_prose_asterisks_are_not_table_cells(self):
        assert ra._table_markup_errors(
            "**A bold sentence** that mentions | a pipe character.") == []

    def test_reports_at_most_three_examples(self):
        bad = "| **a | b | c** |\n" * 10
        assert len(ra._table_markup_errors(bad)) == 3

    def test_degenerate_input(self):
        assert ra._table_markup_errors("") == []
        assert ra._table_markup_errors(None) == []

    def test_wired_into_the_claim_gate(self):
        src = (Path(__file__).resolve().parents[1]
               / "app" / "services" / "report_agent.py").read_text(encoding="utf-8")
        assert "_table_markup_errors(response)" in src


# ---------------------------------------------------------------------------
# Flow direction, name-vs-note, and one-sheet-one-currency.
#
# Three defects that shipped to a reader, one per class. Each is written from
# the record that actually went out, so the test fails if the check is ever
# loosened back past it.
# ---------------------------------------------------------------------------
class TestFlowDirection:
    """An outflow programme must not be booked as GDP contribution."""

    def _sheet(self, **over):
        fs = {
            "currency_unit": "EGP million",
            "topic_kind": "economic",
            "flow": "outflow",
            "scenarios": {
                "bull": {"direct": 100, "indirect": 40, "total": 140,
                         "probability": 0.25},
                "base": {"direct": 150, "indirect": 60, "total": 210,
                         "probability": 0.5},
                "bear": {"direct": 200, "indirect": 80, "total": 280,
                         "probability": 0.25},
            },
        }
        fs.update(over)
        return fs

    def test_outflow_may_omit_gdp_contribution(self):
        # A bread subsidy has no GDP contribution to report. Before the flow
        # field existed the sheet was *required* to invent one.
        errs = validate_fact_sheet(self._sheet())
        assert not [e for e in errs if "gdp_contribution" in e], errs

    def test_outflow_filling_gdp_contribution_is_flagged(self):
        # The shipped Egyptian sheet: because Bear spends the most, it carried
        # the LARGEST "GDP contribution" — the report told the reader that
        # overspending on the subsidy was the best outcome.
        fs = self._sheet()
        for name, gdp in (("bull", 90), ("base", 140), ("bear", 190)):
            fs["scenarios"][name]["gdp_contribution"] = gdp
        errs = validate_fact_sheet(fs)
        assert [e for e in errs if "gdp_contribution" in e], errs

    def test_outflow_filling_multiplier_is_flagged(self):
        fs = self._sheet()
        fs["scenarios"]["base"]["multiplier"] = 1.6
        errs = validate_fact_sheet(fs)
        assert [e for e in errs if "multiplier" in e], errs

    def test_inflow_still_requires_gdp_contribution(self):
        fs = self._sheet(flow="inflow")
        errs = validate_fact_sheet(fs)
        assert [e for e in errs if "gdp_contribution" in e], errs


class TestNameNoteConflicts:
    """The key and the note must describe the same direction of money."""

    def test_subsidy_bill_named_revenue_is_flagged(self):
        # Shipped in a Japanese childcare sheet; the chapters then wrote about
        # "direct revenue from the subsidy expansion".
        fs = {"metrics": [{
            "key": "direct_revenue_childcare_subsidy",
            "value": [500, 700], "unit": "JPY billion",
            "note": "Annual fiscal cost of expanded allowance and nursery "
                    "capacity (base case)."}]}
        assert name_note_conflicts(fs)

    def test_tariff_cost_named_revenue_is_flagged(self):
        fs = {"metrics": [{
            "key": "direct_revenue_impact_vnd_billion", "value": 1200,
            "note": "Aggregate direct cost increase for manufacturers due "
                    "to tariff."}]}
        assert name_note_conflicts(fs)

    def test_visitor_spending_under_tourism_revenue_is_fine(self):
        # One party's spending is another's revenue — that is what a
        # multiplier is. An earlier draft flagged four sheets over this.
        fs = {"metrics": [{
            "key": "tourism_revenue", "value": 8000,
            "note": "Direct spending from visitors and event operations; "
                    "midpoint aligns with base direct scenario."}]}
        assert name_note_conflicts(fs) == []

    def test_high_cost_procedures_is_an_adjective_not_a_direction(self):
        # "high-cost inpatient procedure" says nothing about which way the
        # money moves; a bare \bcost\b match flagged four hospital sheets.
        fs = {"metrics": [{
            "key": "total_annual_bpjs_revenue", "value": 4200,
            "note": "Aggregate annual BPJS reimbursement for high-cost "
                    "inpatient procedures across private hospitals."}]}
        assert name_note_conflicts(fs) == []

    def test_cost_recovery_is_revenue(self):
        fs = {"metrics": [{
            "key": "government_license_revenue_year3", "value": 24,
            "note": "Assumed licensing fee HK$1-5M per issuer, regulatory "
                    "supervision cost recovery; 8-18 active issuers."}]}
        assert name_note_conflicts(fs) == []


class TestSheetCurrencyConflicts:
    """A metric in a currency the sheet did not declare must show its rate."""

    def test_foreign_currency_without_a_rate_is_flagged(self):
        # Shipped on a Brazilian sheet: a US-sourced chargeback value sitting
        # among BRL millions, with nothing saying it was USD-denominated.
        fs = {"currency_unit": "BRL million", "metrics": [{
            "key": "average_chargeback_value", "value": 94, "unit": "USD",
            "note": "Average chargeback value in Brazil is $94; from "
                    "ChargebackGurus and Chargeflow."}]}
        assert sheet_currency_conflicts(fs)

    def test_foreign_currency_with_a_stated_rate_is_fine(self):
        fs = {"currency_unit": "EGP million", "metrics": [{
            "key": "global_wheat_price", "value": 240, "unit": "USD per tonne",
            "note": "Globally priced commodity; converted at 48.5 EGP/USD "
                    "(2025 average) wherever it enters an EGP total."}]}
        assert sheet_currency_conflicts(fs) == []

    def test_home_currency_metrics_are_fine(self):
        fs = {"currency_unit": "BRL million", "metrics": [
            {"key": "acquirer_revenue_change", "value": [-300, -100],
             "unit": "BRL million", "note": "Base case."},
            {"key": "pix_fee_per_transaction", "value": 0.01,
             "unit": "BRL per transaction", "note": "Published fee."}]}
        assert sheet_currency_conflicts(fs) == []

    def test_an_fx_rate_may_name_two_currencies(self):
        fs = {"currency_unit": "EGP million", "metrics": [{
            "key": "exchange_rate", "value": 48.5, "unit": "EGP per USD",
            "note": "2025 average."}]}
        assert sheet_currency_conflicts(fs) == []


# ---------------------------------------------------------------------------
# The bridge behind a net headline number.
#
# A Japanese childcare report locked municipal_fiscal_balance = -50 and left
# the components to the chapters. Five of six rebuilt the bridge themselves and
# picked the opposite sign for one JPY 100bn term, so their arithmetic came to
# -250 while every one of them still printed the locked -50 beside it.
# ---------------------------------------------------------------------------
class TestBridgeSum:
    SHEET = {
        "metrics": [{"key": "municipal_fiscal_balance",
                     "label": "Municipal fiscal balance",
                     "value": -50, "unit": "JPY billion"}],
    }

    def _with(self, components):
        fs = dict(self.SHEET)
        fs["bridges"] = [{"total_key": "municipal_fiscal_balance",
                          "components": components}]
        return fs

    def test_a_signed_bridge_that_sums_to_the_metric_is_fine(self):
        fs = self._with([
            {"label": "Municipal allowance share", "delta": -300},
            {"label": "Recovered tax (new supply)", "delta": 400},
            {"label": "Tax recovered from substitution", "delta": 100},
            {"label": "Municipal capacity cost", "delta": -250}])
        assert bridge_sum_errors(fs) == []

    def test_the_shipped_sign_error_is_flagged(self):
        # The four chapters that read substitution as a debit reached -250.
        fs = self._with([
            {"label": "Municipal allowance share", "delta": -300},
            {"label": "Recovered tax (new supply)", "delta": 400},
            {"label": "Substitution leakage", "delta": -100},
            {"label": "Municipal capacity cost", "delta": -250}])
        errs = bridge_sum_errors(fs)
        assert errs and "-250" in errs[0]

    def test_an_unsigned_bridge_is_flagged(self):
        fs = self._with([
            {"label": "Municipal allowance share", "delta": 300},
            {"label": "Recovered tax", "delta": 400},
            {"label": "Capacity cost", "delta": 250}])
        assert bridge_sum_errors(fs)

    def test_a_bridge_naming_no_metric_is_flagged(self):
        fs = dict(self.SHEET)
        fs["bridges"] = [{"total_key": "not_a_key", "components": [
            {"label": "a", "delta": 1}, {"label": "b", "delta": -1}]}]
        assert bridge_sum_errors(fs)

    def test_no_bridges_is_not_an_error(self):
        assert bridge_sum_errors(self.SHEET) == []


class TestWaterfallsAreVisibleToTheContradictionCheck:
    """Waterfall steps carry delta/value, not lo/hi, and were being skipped."""

    THREE = (
        '[[exhibit]]\n'
        '{"type":"waterfall","title":"A","unit":"JPY billion","series":['
        '{"label":"Municipal allowance share","delta":-300},'
        '{"label":"Recovered tax","delta":400},'
        '{"label":"Tax recovered from substitution","delta":100},'
        '{"label":"Municipal capacity cost","delta":-250},'
        '{"label":"Net municipal balance","value":-50,"isTotal":true}]}\n'
        '[[/exhibit]]\n\n'
        '[[exhibit]]\n'
        '{"type":"waterfall","title":"B","unit":"JPY billion","series":['
        '{"label":"Recovered tax","delta":400},'
        '{"label":"Substitution leakage","delta":-100},'
        '{"label":"Municipal allowance share","delta":-300},'
        '{"label":"Municipal capacity cost","delta":-250},'
        '{"label":"Net municipal balance","value":-250,"isTotal":true}]}\n'
        '[[/exhibit]]\n')

    def test_two_charts_disagreeing_on_the_headline_is_reported(self):
        issues = exhibit_contradictions(self.THREE)
        assert any("net municipal balance" in i["problem"].lower()
                   for i in issues), issues

    def test_a_cost_drawn_negative_in_one_chart_and_positive_in_another_is_fine(self):
        # Measured on the corpus this was most of the new noise: labor cost
        # -6720 in a waterfall against labor cost +6720 in a bar chart.
        md = (
            '[[exhibit]]\n'
            '{"type":"waterfall","title":"A","unit":"usd per case","series":['
            '{"label":"Gross","delta":20000},'
            '{"label":"Labor cost","delta":-6720},'
            '{"label":"Net","value":13280,"isTotal":true}]}\n'
            '[[/exhibit]]\n\n'
            '[[exhibit]]\n'
            '{"type":"comparison","title":"B","unit":"usd per case","series":['
            '{"label":"Labor cost","lo":6720,"hi":6720}]}\n'
            '[[/exhibit]]\n')
        assert not [i for i in exhibit_contradictions(md)
                    if "labor cost" in i["problem"].lower()]

    def test_magnitudes_that_actually_disagree_still_report(self):
        md = self.THREE.replace('"value":-250', '"value":-900')
        assert exhibit_contradictions(md)


class TestForcedFinalWaterfallSalvage:
    """The forced-final path bypasses the ReACT gates, so it repairs in code."""

    BROKEN = ('[[exhibit]]\n{"type":"waterfall","title":"Municipal fiscal '
              'balance","unit":"JPY billion","series":['
              '{"label":"Municipal allowance share","delta":-300},'
              '{"label":"Recovered tax","delta":400},'
              '{"label":"Substitution leakage","delta":-100},'
              '{"label":"Capacity expansion cost","delta":-250},'
              '{"label":"Net municipal balance","value":-50,"isTotal":true}]}'
              '\n[[/exhibit]]')
    SHEET = {"metrics": [{"key": "municipal_fiscal_balance",
                          "label": "Municipal fiscal balance", "value": -50}],
             "bridges": [{"total_key": "municipal_fiscal_balance",
                          "components": [
                              {"label": "Municipal allowance share", "delta": -300},
                              {"label": "Recovered tax (new supply)", "delta": 400},
                              {"label": "Tax recovered from substitution", "delta": 100},
                              {"label": "Municipal capacity cost", "delta": -250}]}]}

    def test_a_locked_bridge_rebuilds_the_chart(self):
        out, notes = ra._repair_waterfalls_from_bridges(self.BROKEN, self.SHEET)
        assert ra._waterfall_arithmetic_errors(out) == []
        assert notes and "rebuilt" in notes[0]

    def test_without_a_bridge_the_chart_is_dropped_not_shipped(self):
        out, notes = ra._repair_waterfalls_from_bridges(self.BROKEN, {"metrics": []})
        assert ra._waterfall_arithmetic_errors(out) == []
        assert "[[exhibit]]" not in out
        assert notes and "dropped" in notes[0]

    def test_a_chart_that_closes_is_left_alone(self):
        good = self.BROKEN.replace('"value":-50', '"value":-250')
        out, notes = ra._repair_waterfalls_from_bridges(good, self.SHEET)
        assert out == good and notes == []


class TestAutofixMayNotInventOperands:
    """The autofix pass wrote this defect; it did not merely fail to catch it."""

    def test_the_shipped_rewrite_is_refused(self):
        # Correct arithmetic that disagreed with the sheet. The audit said
        # "correct the total OR adjust the components"; the rewrite falsified
        # the JPY 250bn capacity cost named one sentence earlier.
        assert _autofix_alters_operands(
            "Net municipal balance: 400bn - 100bn - 300bn - 250bn = -250bn",
            "Net municipal balance: 400bn - 100bn - 300bn - 50bn = -50bn")

    def test_correcting_the_result_is_allowed(self):
        assert not _autofix_alters_operands(
            "400 - 100 - 300 - 250 = -50", "400 - 100 - 300 - 250 = -250")

    def test_a_fragment_with_no_equation_is_not_this_guards_business(self):
        assert not _autofix_alters_operands(
            "capacity costs 250 billion", "capacity costs 300 billion")

    def test_a_rewrite_that_adds_a_term_is_left_to_other_guards(self):
        assert not _autofix_alters_operands("400 - 100 = 300",
                                            "400 - 100 - 50 = 250")


class TestCjkFragmentRepair:
    """The last resort when a whole-chapter retranslation changes nothing.

    A Japanese chapter shipped reading "the tax回流 covers the outlay". The
    chapter-level pass had run and logged
    `English repair did not reduce CJK (2 -> 2)`: the model returned a faithful
    copy, which passes every length and placeholder guard while leaving the two
    characters exactly where they were.
    """

    SHIPPED = ('> [SIM] A Ministry of Finance budget examiner (simulated): "If '
               'the slots land where the wages are, the tax\u56de\u6d41 covers '
               'the outlay. If they land where the waiting lists are longest '
               'on paper, we are subsidising a queue."')

    class _LLM:
        def __init__(self, mode):
            self.mode, self.calls = mode, []

        def chat(self, messages, **kw):
            frag = messages[-1]["content"]
            self.calls.append(frag)
            if self.mode == "ok":
                return frag.replace("\u56de\u6d41", " reflow")
            if self.mode == "still_cjk":
                return frag
            if self.mode == "runaway":
                return (frag.replace("\u56de\u6d41", " reflow")
                        + " and a great deal more invented text " * 12)
            raise RuntimeError("boom")

    def _run(self, mode):
        agent = ra.ReportAgent.__new__(ra.ReportAgent)
        agent.llm = self._LLM(mode)
        out = ra.ReportAgent._repair_cjk_fragments(agent, self.SHIPPED, "Scenario")
        return out, agent.llm

    def test_the_shipped_leak_is_cleared(self):
        out, llm = self._run("ok")
        assert ra._cjk_count(out) == 0
        assert "covers the outlay" in out
        assert len(llm.calls) == 1          # one clause, not the chapter

    def test_it_asks_about_one_clause_not_the_whole_section(self):
        _, llm = self._run("ok")
        assert len(llm.calls[0]) < len(self.SHIPPED)

    def test_a_reply_that_is_still_chinese_is_refused(self):
        out, _ = self._run("still_cjk")
        assert out == self.SHIPPED

    def test_a_reply_that_rewrites_the_surroundings_is_refused(self):
        # Guarding length is what stops a "translation" from becoming an edit.
        out, _ = self._run("runaway")
        assert out == self.SHIPPED

    def test_an_llm_error_leaves_the_text_alone(self):
        out, _ = self._run("boom")
        assert out == self.SHIPPED

    def test_text_with_no_cjk_costs_no_call(self):
        agent = ra.ReportAgent.__new__(ra.ReportAgent)
        agent.llm = self._LLM("ok")
        clean = "The tax reflow covers the outlay."
        assert ra.ReportAgent._repair_cjk_fragments(agent, clean, "S") == clean
        assert agent.llm.calls == []


class TestScenarioDirectionMatchesFlow:
    """Monotonic is not enough — it must run the right way for the flow.

    A Japanese childcare sheet declared flow "outflow" and then built the
    scenarios out of gross tax contribution, so Bull carried the largest
    number. The chapter beneath wrote "Only the Bull path clears the JPY 500bn
    cost line" over a chart whose Base bar (550-700) cleared it too.
    """

    def _sheet(self, flow, bull, base, bear):
        return {
            "topic_kind": "economic", "flow": flow, "currency_unit": "JPY billion",
            "scenarios": {
                "bull": {"direct": bull * 0.8, "indirect": bull * 0.2,
                         "total": bull, "probability": 0.25},
                "base": {"direct": base * 0.8, "indirect": base * 0.2,
                         "total": base, "probability": 0.5},
                "bear": {"direct": bear * 0.8, "indirect": bear * 0.2,
                         "total": bear, "probability": 0.25},
            },
        }

    def _dir_errors(self, fs):
        return [e for e in validate_fact_sheet(fs) if "flow" in e]

    def test_the_shipped_mismatch_is_flagged(self):
        fs = self._sheet("outflow", 825, 625, 425)
        assert self._dir_errors(fs)

    def test_an_outflow_running_bear_highest_is_fine(self):
        fs = self._sheet("outflow", 1150, 1400, 1650)
        assert self._dir_errors(fs) == []

    def test_an_inflow_running_bull_highest_is_fine(self):
        fs = self._sheet("inflow", 1650, 1400, 1150)
        fs["scenarios"]["bull"]["gdp_contribution"] = 1200
        fs["scenarios"]["base"]["gdp_contribution"] = 1000
        fs["scenarios"]["bear"]["gdp_contribution"] = 800
        assert self._dir_errors(fs) == []

    def test_an_inflow_running_bear_highest_is_flagged(self):
        fs = self._sheet("inflow", 725, 1075, 1450)
        assert self._dir_errors(fs)

    def test_flat_scenarios_are_not_a_direction_error(self):
        fs = self._sheet("outflow", 500, 500, 500)
        assert self._dir_errors(fs) == []

    def test_a_sheet_that_declares_no_flow_is_left_alone(self):
        # Pre-`flow` sheets are cost-shaped often enough (a credit-supply
        # reduction, a tariff bill) that assuming inflow and then raising a
        # hard error on that assumption would reject valid sheets.
        fs = self._sheet("inflow", 725, 1075, 1450)
        fs.pop("flow")
        assert self._dir_errors(fs) == []


class TestCjkInsideAnExhibit:
    """Masking protects figures from the prose rewrite — and hides their CJK.

    Three of four leaks in one shipped Japanese report were a counter word in
    a chart caption: `"delta":"Net fiscal gap -Y28万–-Y46万"`. The prose passes
    mask exhibit blocks, so no amount of prose repair could ever reach it.
    """

    BLOCK = ('[[exhibit]]{"type":"comparison","title":"Fiscal gap",'
             '"unit":"JPY 10,000 per mother-year",'
             '"delta":"Net fiscal gap \u221228\u4e07",'
             '"series":[{"label":"Local fiscal gain","lo":38,"hi":52}]}[[/exhibit]]')

    def _agent(self, block_reply):
        agent = ra.ReportAgent.__new__(ra.ReportAgent)

        class _LLM:
            calls = 0

            def chat(self, messages, **kw):
                return messages[-1]["content"]      # prose: nothing to do

            def chat_json(self, messages, **kw):
                _LLM.calls += 1
                return block_reply

        agent.llm = _LLM()
        return agent

    def test_the_exhibit_is_retried_and_cleared(self):
        agent = self._agent({"type": "comparison", "title": "Fiscal gap",
                             "unit": "JPY 10,000 per mother-year",
                             "delta": "Net fiscal gap -28",
                             "series": [{"label": "Local fiscal gain",
                                         "lo": 38, "hi": 52}]})
        out = ra.ReportAgent._repair_cjk_fragments(agent, self.BLOCK, "Ch")
        assert ra._cjk_count(out) == 0
        assert '"type"' in out and "Local fiscal gain" in out

    def test_an_unusable_reply_keeps_the_chart(self):
        # A dropped figure is a hole in the report; a Chinese caption is a
        # blemish. The block translator's own guard picks the blemish.
        agent = self._agent({"not": "an exhibit"})
        out = ra.ReportAgent._repair_cjk_fragments(agent, self.BLOCK, "Ch")
        assert out == self.BLOCK


class TestExhibitSignConflicts:
    """A chart drawn on the wrong side of zero from its locked metric.

    Shipped: net_fiscal_return_per_municipality locked [0, 50] with the note
    "positive when participation gains exceed costs", while three charts drew a
    "Rural low-wage" bar at -30 to -5 and the prose in two other sections still
    said "zero to 50 million".
    """

    SHEET = {"metrics": [
        {"key": "net_fiscal_return_per_municipality", "value": [0, 50],
         "unit": "JPY million per municipality per year", "source": "MODELED",
         "note": "positive when participation gains exceed costs"}]}

    def _md(self, lo, hi, label="Rural low-wage"):
        return ('[[exhibit]]{"type":"comparison","title":"Net fiscal return",'
                '"unit":"JPY million per municipality per year","series":['
                '{"label":"Urban high-wage","lo":10,"hi":50},'
                '{"label":"%s","lo":%s,"hi":%s}]}[[/exhibit]]' % (label, lo, hi))

    def test_the_shipped_sign_flip_is_reported(self):
        issues = exhibit_sign_conflicts(self._md(-30, -5), self.SHEET)
        assert len(issues) == 1
        assert "net_fiscal_return_per_municipality" in issues[0]["problem"]
        assert issues[0]["severity"] == "high"

    def test_a_series_inside_the_locked_range_is_fine(self):
        assert exhibit_sign_conflicts(self._md(5, 40), self.SHEET) == []

    def test_a_bigger_number_of_the_same_sign_is_not_this_checks_business(self):
        # Measured at 19% precision when magnitude counted: a component
        # ("adults 18-29" = 70-78 under a locked 12-point gap) shares the unit
        # and the band of the aggregate above it. Only sign is decisive.
        assert exhibit_sign_conflicts(self._md(70, 78), self.SHEET) == []

    def test_an_ambiguous_unit_is_skipped(self):
        fs = {"metrics": [
            dict(self.SHEET["metrics"][0]),
            {"key": "other_thing", "value": [-90, -60],
             "unit": "JPY million per municipality per year"}]}
        assert exhibit_sign_conflicts(self._md(-30, -5), fs) == []

    def test_no_fact_sheet_means_no_findings(self):
        assert exhibit_sign_conflicts(self._md(-30, -5), None) == []

    def test_the_same_series_in_three_charts_is_reported_once(self):
        md = "\n\n".join(self._md(-30, -5) for _ in range(3))
        assert len(exhibit_sign_conflicts(md, self.SHEET)) == 1


class TestFxRateRowsAreNotACrossCurrencyDefect:
    """An exchange rate is the one quantity that must name two currencies.

    A shipped Egyptian report was rejected over
        | EGP/USD 50.83 (end-2024) | EGP 50.83/USD (end-2024) | 0% | ... |
    where the model value and the observation are the same rate written with
    the slash in different places. The row is correct, so every rejection it
    caused spent a retry the section could never satisfy.
    """

    FX = ("| EGP/USD 50.83 (end-2024) | EGP 50.83/USD (end-2024) | 0% "
          "| Focus Economics |")

    def test_the_shipped_fx_row_is_allowed(self):
        assert ra._cross_currency_calibration_errors(self.FX) == []

    def test_per_spelled_out_is_allowed(self):
        row = ("| EGP 50.83 per USD (end-2024) | 50.83 EGP per USD | 0% "
               "| Focus Economics |")
        assert ra._cross_currency_calibration_errors(row) == []

    def test_the_real_defect_still_reports(self):
        # Two different quantities in two currencies, called equal. AED 10,000
        # is about USD 2,723 — a 3.7x error wearing a reassuring label.
        assert ra._cross_currency_calibration_errors(
            TestCrossCurrencyCalibration.SHIPPED)

    def test_an_fx_pair_does_not_excuse_a_third_currency(self):
        row = ("| EGP/USD 50.83 | GBP 50.83 vs EGP 50.83 | 0% | src |")
        assert ra._cross_currency_calibration_errors(row)


class TestHeadingsAreCheckedAgainstTheirChapter:
    """Titles are written before the chapters, so their figures are forecasts.

    An Egyptian report headed a section "Subsidy costs could rise by 35-60% by
    2027" directly above its own first sentence, "EGP 98 billion ... to EGP
    100-150 billion - a 2-53% increase". 98 -> 100 is +2%, 98 -> 150 is +53%,
    so the body was right and the title was a leftover guess from before any
    number was locked.
    """

    BODY = ("## x\n\nOur simulation shows the bread subsidy rising from EGP 98 "
            "billion (FY2024/25 baseline) to EGP 100-150 billion by 2027 — a "
            "2-53% increase across scenarios.\n")

    class _Sec:
        def __init__(self, title): self.title = title

    class _Outline:
        def __init__(self, titles):
            self.sections = [TestHeadingsAreCheckedAgainstTheirChapter._Sec(t)
                             for t in titles]

    def _agent(self, reply, bodies):
        agent = ra.ReportAgent.__new__(ra.ReportAgent)

        class _LLM:
            calls = 0

            def chat(self, messages, **kw):
                _LLM.calls += 1
                return reply

        agent.llm = _LLM()
        ra.ReportManager.get_generated_sections = staticmethod(
            lambda rid: [{"section_index": i + 1, "content": b}
                         for i, b in enumerate(bodies)])
        return agent

    def test_the_shipped_heading_is_rewritten(self):
        out = self._Outline(["Executive Summary — Subsidy costs could rise by "
                             "35-60% by 2027"])
        agent = self._agent("Executive Summary — Subsidy costs could rise by "
                            "2-53% by 2027", [self.BODY])
        assert agent._retitle_unsupported_headings(out, "r1") == 1
        assert "2-53%" in out.sections[0].title

    def test_a_supported_heading_costs_no_call(self):
        out = self._Outline(["Executive Summary — costs rise 2-53% by 2027"])
        agent = self._agent("should not be used", [self.BODY])
        assert agent._retitle_unsupported_headings(out, "r1") == 0
        assert agent.llm.calls == 0

    def test_a_heading_with_no_figures_is_skipped(self):
        out = self._Outline(["Core Findings — capacity binds before cash"])
        agent = self._agent("should not be used", [self.BODY])
        assert agent._retitle_unsupported_headings(out, "r1") == 0
        assert agent.llm.calls == 0

    def test_a_rewrite_that_is_still_unsupported_is_refused(self):
        out = self._Outline(["Exec — costs rise 35-60% by 2027"])
        original = out.sections[0].title
        agent = self._agent("Exec — costs rise 40-70% by 2027", [self.BODY])
        assert agent._retitle_unsupported_headings(out, "r1") == 0
        assert out.sections[0].title == original

    def test_thousands_separators_do_not_count_as_missing(self):
        out = self._Outline(["Core Findings — threshold at EGP 25,000/tonne"])
        agent = self._agent("should not be used",
                            ["## x\n\nThe threshold sits at EGP 25000 per tonne.\n"])
        assert agent._retitle_unsupported_headings(out, "r1") == 0
        assert agent.llm.calls == 0

    def test_an_llm_failure_leaves_the_title_alone(self):
        out = self._Outline(["Exec — costs rise 35-60% by 2027"])
        agent = ra.ReportAgent.__new__(ra.ReportAgent)

        class _Boom:
            def chat(self, *a, **k): raise RuntimeError("boom")

        agent.llm = _Boom()
        ra.ReportManager.get_generated_sections = staticmethod(
            lambda rid: [{"section_index": 1, "content": self.BODY}])
        assert agent._retitle_unsupported_headings(out, "r1") == 0
        assert "35-60%" in out.sections[0].title


class TestDerivedMetrics:
    """A metric computed from others must carry the formula, and it must hold.

    The Egyptian sheet that prompted this locked a baseline (98), a scenario
    span (100-150) and a "subsidy cost increase" of 0.3-25 percent. (150-98)/98
    is 53 percent. Nothing performed that division, so the report shipped four
    different answers: the heading said 35-60%, the body 2-53%, the sheet
    0.3-25%.
    """

    def _fs(self, extra):
        base = [
            {"key": "wheat_volume", "value": 12500000, "unit": "tonnes"},
            {"key": "wheat_price", "value": 300, "unit": "USD per tonne"},
            {"key": "fx", "value": 50.83, "unit": "EGP per USD"},
        ]
        return {"metrics": base + extra}

    def test_the_egyptian_import_cost_chain_verifies(self):
        fs = self._fs([{"key": "import_cost", "value": 190.6,
                        "unit": "EGP billion",
                        "derived_from": "wheat_volume * wheat_price * fx / 1e9"}])
        assert derived_metric_errors(fs) == []

    def test_a_formula_that_does_not_produce_its_own_value_is_flagged(self):
        fs = self._fs([{"key": "import_cost", "value": 250.6,
                        "unit": "EGP billion",
                        "derived_from": "wheat_volume * wheat_price * fx / 1e9"}])
        errs = derived_metric_errors(fs)
        assert errs and "import_cost" in errs[0]

    def test_the_shipped_percentage_defect_is_flagged(self):
        fs = {"metrics": [
            {"key": "baseline", "value": 98, "unit": "EGP billion"},
            {"key": "scenario_high", "value": 150, "unit": "EGP billion"},
            {"key": "cost_increase_pct", "value": [0.3, 25], "unit": "percent",
             "derived_from": "(scenario_high - baseline) / baseline * 100"}]}
        errs = derived_metric_errors(fs)
        assert errs and "53" in errs[0]

    def test_a_metric_with_no_formula_is_not_checked(self):
        assert derived_metric_errors(self._fs(
            [{"key": "import_cost", "value": 999, "unit": "EGP billion"}])) == []

    def test_an_unknown_key_is_reported_not_swallowed(self):
        fs = self._fs([{"key": "x", "value": 1, "unit": "EGP billion",
                        "derived_from": "wheat_volume * not_a_metric"}])
        errs = derived_metric_errors(fs)
        assert errs and "not_a_metric" in errs[0]

    def test_a_formula_may_not_call_anything(self):
        # The expression comes from a language model, so the grammar is the
        # sandbox: names, numbers and + - * / ** only.
        for expr in ("__import__('os').system('x')", "open('f').read()",
                     "wheat_volume.__class__", "[x for x in (1,2)]"):
            fs = self._fs([{"key": "x", "value": 1, "unit": "u",
                            "derived_from": expr}])
            assert derived_metric_errors(fs), expr

    def test_a_self_reference_cannot_satisfy_itself(self):
        fs = self._fs([{"key": "x", "value": 5, "unit": "u",
                        "derived_from": "x"}])
        errs = derived_metric_errors(fs)
        assert errs and "x" in errs[0]

    def test_division_by_zero_is_an_error_not_a_crash(self):
        fs = {"metrics": [
            {"key": "a", "value": 0, "unit": "u"},
            {"key": "b", "value": 5, "unit": "u", "derived_from": "b_num / a"},
            {"key": "b_num", "value": 10, "unit": "u"}]}
        assert derived_metric_errors(fs)

    def test_a_range_is_compared_on_its_midpoint(self):
        fs = {"metrics": [
            {"key": "lo_hi", "value": [90, 110], "unit": "u"},
            {"key": "double", "value": 200, "unit": "u",
             "derived_from": "lo_hi * 2"}]}
        assert derived_metric_errors(fs) == []


class TestProvenanceCarriesTheFormula:
    """A reviewer working from the API payload never sees fact_sheet.json.

    Without the formula in provenance there is no way to tell, from outside
    the server, which locked figures were computed and whether the model
    declared how — which is exactly the check that could not be done on the
    first Egyptian run after `derived_from` shipped.
    """

    def test_derived_from_reaches_provenance(self):
        from app.services.report_fact_sheet import provenance_summary
        fs = {"currency_unit": "EGP billion", "metrics": [
            {"key": "fx", "value": 48.5, "unit": "EGP per USD", "source": "WEB"},
            {"key": "price", "value": 250, "unit": "USD per tonne", "source": "WEB"},
            {"key": "cost_per_tonne", "value": 12125, "unit": "EGP per tonne",
             "source": "MODELED", "derived_from": "fx * price"}]}
        items = {i["label"]: i for i in provenance_summary(fs)["items"]}
        assert items["cost_per_tonne"]["derived_from"] == "fx * price"
        assert items["fx"]["derived_from"] == ""


class TestDerivedGapNamesUnitSlips:
    """A percentage hides the commonest formula mistake.

    The first Egyptian sheet to carry `derived_from` wrote
    `volume_tonnes * 2000 / 150 / 1e9` for a cost locked at 46.7 EGP billion.
    2000 EGP/ardeb over 150 kg/ardeb is right; nothing turns kg into tonnes,
    so the formula gives 0.0467. Reported as "差 100%" that reads like a wrong
    figure rather than a missing x1000.
    """

    def _errs(self, formula, own):
        return derived_metric_errors({"metrics": [
            {"key": "vol", "value": 3500000, "unit": "tonnes"},
            {"key": "cost", "value": own, "unit": "EGP billion",
             "derived_from": formula}]})

    def test_the_shipped_kg_tonne_slip_is_named_as_a_scale_error(self):
        errs = self._errs("vol * 2000 / 150 / 1e9", 46.7)
        assert errs and "1,000 倍" in errs[0] and "单位换算" in errs[0]

    def test_a_plain_mismatch_is_still_a_percentage(self):
        errs = self._errs("vol * 2000 / 150 * 1000 / 1e9", 60.0)
        assert errs and "%" in errs[0] and "倍" not in errs[0]

    def test_a_correct_formula_passes(self):
        assert self._errs("vol * 2000 / 150 * 1000 / 1e9", 46.7) == []


class TestDegenerateRanges:
    """[x, x] is a point wearing range syntax, and it leaks into prose."""

    def test_the_shipped_case_is_flagged(self):
        fs = {"metrics": [{"key": "fiscal_revenue", "value": [3350, 3350],
                           "unit": "CLP billion", "source": "MODELED"}]}
        errs = degenerate_range_errors(fs)
        assert errs and "3350" in errs[0]

    def test_a_real_range_and_a_point_are_fine(self):
        fs = {"metrics": [{"key": "a", "value": [3000, 4500]},
                          {"key": "b", "value": 3350}]}
        assert degenerate_range_errors(fs) == []


class TestModeledMoneyMustDeclareItself:
    """A MODELED money figure carries derived_from or primary_input: true.

    The Chilean sheet locked "fiscal revenue = CLP 3,350 bn" with neither.
    Its own inputs give 3,211 bn — gross sales, not the state's 30–40%
    royalty share. One formula would have exposed the three-fold slip.
    """

    def _m(self, **over):
        m = {"key": "fiscal_revenue", "value": 3350, "unit": "CLP billion",
             "source": "MODELED"}
        m.update(over)
        return {"metrics": [m]}

    def test_the_shipped_undeclared_figure_is_flagged(self):
        errs = undeclared_modeled_money_errors(self._m())
        assert errs and "fiscal_revenue" in errs[0]

    def test_a_formula_satisfies_it(self):
        assert undeclared_modeled_money_errors(
            self._m(derived_from="volume * price * royalty * fx / 1e9")) == []

    def test_declaring_a_primary_input_satisfies_it(self):
        assert undeclared_modeled_money_errors(self._m(primary_input=True)) == []

    def test_a_web_sourced_figure_is_not_asked(self):
        assert undeclared_modeled_money_errors(self._m(source="WEB")) == []

    def test_a_non_money_modeled_figure_is_not_asked(self):
        assert undeclared_modeled_money_errors(
            self._m(unit="percent")) == []

    def test_primary_input_must_be_the_boolean_true(self):
        # "true" as a string, 1, or "yes" is not a declaration.
        assert undeclared_modeled_money_errors(self._m(primary_input="true"))


class TestBoldMarkupOutsideTables:
    """A paragraph with an odd number of ** prints asterisks to the reader."""

    def test_the_shipped_stray_marker_is_flagged(self):
        text = ("**The royalty hike lifts gross revenue to CLP 3,350 billion, "
                "but the binding constraint is the net position — CLP "
                "2,700–4,000 billion** — and it is price-elastic, not "
                "royalty-protected.** Measured against the counterfactual…")
        assert ra._bold_markup_errors(text)

    def test_balanced_bold_is_fine(self):
        assert ra._bold_markup_errors(
            "**Headline.** Body with **two** bold runs.\n\nNext paragraph.") == []

    def test_a_lone_marker_line_is_flagged(self):
        assert ra._bold_markup_errors("Some text.\n\n**\n\nMore text.")

    def test_tables_and_headings_are_left_to_their_own_checks(self):
        text = "## **Odd heading\n\n| **a | b | c** |\n|---|---|---|"
        assert ra._bold_markup_errors(text) == []

    def test_exhibit_json_is_not_inspected(self):
        text = ('[[exhibit]]{"type":"comparison","title":"**x"}[[/exhibit]]\n\n'
                "Clean paragraph.")
        assert ra._bold_markup_errors(text) == []


class TestBareBoldHeadingLineIsStripped:
    """`**Executive Summary**` directly under the real heading — 147/951."""

    def test_the_shipped_duplicate_is_removed(self):
        body = "**Executive Summary**\n\n\n**The royalty hike lifts revenue.** More."
        out = ra.ReportManager._clean_section_content(
            body, "Executive Summary — Higher royalties lift net revenue")
        assert not out.lstrip().startswith("**Executive Summary**")
        assert "royalty hike" in out

    def test_a_bold_first_sentence_that_is_content_stays(self):
        body = "**The royalty hike lifts revenue.** More text follows here."
        out = ra.ReportManager._clean_section_content(
            body, "Executive Summary — Higher royalties lift net revenue")
        assert out.startswith("**The royalty hike lifts revenue.**")

    def test_a_label_unrelated_to_the_chapter_stays(self):
        body = "**Key caveat**\n\nThe model assumes constant volumes."
        out = ra.ReportManager._clean_section_content(
            body, "Core Findings — Fiscal revenue rises")
        assert out.startswith("**Key caveat**")


class TestFactSheetKeysStayOutOfProse:
    """Once formulas were written in keys, chapters started citing the keys.

    A Chilean report: "net position of CLP 1,383.8 billion (fact sheet,
    annual_fiscal_revenue_lithium_clp and regional_compensation_transfers_clp)"
    — five identifiers in the body, eight "(fact sheet, …)" citations.
    """

    FS = {"metrics": [{"key": "annual_fiscal_revenue_lithium_clp"},
                      {"key": "regional_compensation_transfers_clp"},
                      {"key": "royalty_rate_percent"}]}

    def test_the_shipped_citation_is_flagged(self):
        text = ("minus the CLP 50 billion transfer yields CLP 1,383.8 billion "
                "(fact sheet, annual_fiscal_revenue_lithium_clp and "
                "regional_compensation_transfers_clp).")
        errs = ra._fact_sheet_key_leaks(text, self.FS)
        assert errs and "annual_fiscal_revenue_lithium_clp" in errs[0]

    def test_an_unrelated_snake_case_tag_is_not_a_hit(self):
        # Source tags like un_wpp_2024 are not sheet keys.
        assert ra._fact_sheet_key_leaks(
            "Drawn from un_wpp_2024 microdata.", self.FS) == []

    def test_keys_inside_exhibits_tables_and_code_are_fine(self):
        text = ('[[exhibit]]{"type":"x","series":[{"label":"royalty_rate_percent"}]}'
                "[[/exhibit]]\n\n| royalty_rate_percent | 3 |\n|---|---|\n\n"
                "See `royalty_rate_percent`.")
        assert ra._fact_sheet_key_leaks(text, self.FS) == []

    def test_no_sheet_means_no_findings(self):
        assert ra._fact_sheet_key_leaks("annual_fiscal_revenue_lithium_clp", None) == []


class TestLockedMoneyIsRounded:
    """Honest arithmetic gives 100.035; the reader should not see it."""

    def _lock(self, sheet):
        from app.services.report_fact_sheet import _round_locked_money
        return _round_locked_money(sheet)

    def test_the_shipped_six_figure_values_are_rounded(self):
        fs = self._lock({"metrics": [
            {"key": "a", "value": 1433.835, "unit": "CLP billion", "source": "MODELED"},
            {"key": "b", "value": [100.035, 120.0375], "unit": "CLP billion",
             "source": "MODELED"}]})
        assert fs["metrics"][0]["value"] == 1433.8
        assert fs["metrics"][1]["value"] == [100.0, 120.0]

    def test_web_figures_and_small_units_are_left_alone(self):
        fs = self._lock({"metrics": [
            {"key": "fx", "value": 50.834, "unit": "EGP per USD", "source": "WEB"},
            {"key": "loaf", "value": 0.205, "unit": "EGP per loaf", "source": "MODELED"}]})
        assert fs["metrics"][0]["value"] == 50.834
        assert fs["metrics"][1]["value"] == 0.205

    def test_rounding_does_not_break_a_derivation_that_held(self):
        fs = {"metrics": [
            {"key": "sqm", "value": 2308.5, "unit": "CLP billion", "source": "MODELED",
             "primary_input": True},
            {"key": "alb", "value": 1026.0, "unit": "CLP billion", "source": "MODELED",
             "primary_input": True},
            {"key": "roy", "value": 100.035, "unit": "CLP billion", "source": "MODELED",
             "derived_from": "(sqm + alb) * 0.03"}]}
        assert derived_metric_errors(self._lock(fs)) == []


class TestDerivedMetricsAreRepairedInCode:
    """Inputs are facts; a derived figure that disagrees with them is redone.

    Brazil: "PIX cost savings vs cards = 60–80 bps" with formula
    (credit MDR − PIX cost) × 100 and inputs giving 225. Rejected twice, then
    locked as written by the fallback, then the report's title 27 times over.
    Egypt: a formula missing ×1000 (kg→tonne) beside a correct 46.7 — a clean
    power-of-ten gap, so the VALUE is the side to keep.
    """

    def _brazil(self):
        return {"metrics": [
            {"key": "mdr_credit", "value": [2.5, 3.0], "unit": "percent"},
            {"key": "pix_cost", "value": 0.5, "unit": "percent"},
            {"key": "savings_bps", "value": [60, 80], "unit": "basis points",
             "source": "MODELED", "note": "headline",
             "derived_from": "(mdr_credit - pix_cost) * 100"}]}

    def test_the_brazilian_headline_is_recomputed(self):
        fs, notes = repair_derived_metrics(self._brazil())
        v = fs["metrics"][2]["value"]
        assert isinstance(v, list) and abs(sum(v) / 2 - 225) < 1
        assert v[0] < v[1]                          # range width preserved
        assert "model wrote [60, 80]" in fs["metrics"][2]["note"]
        assert notes and "savings_bps" in notes[0]
        assert derived_metric_errors(fs) == []      # sheet now self-consistent

    def test_the_egyptian_unit_slip_keeps_the_value(self):
        fs = {"metrics": [
            {"key": "vol", "value": 3500000, "unit": "tonnes"},
            {"key": "cost", "value": 46.7, "unit": "EGP billion", "source": "MODELED",
             "derived_from": "vol * 2000 / 150 / 1e9"}]}
        fs, notes = repair_derived_metrics(fs)
        assert fs["metrics"][1]["value"] == 46.7
        assert "formula suspect" in fs["metrics"][1]["note"]
        assert notes and "kept" in notes[0]

    def test_a_formula_that_holds_changes_nothing(self):
        fs = {"metrics": [
            {"key": "a", "value": 2, "unit": "x"},
            {"key": "b", "value": 6, "unit": "x", "derived_from": "a * 3", "note": "n"}]}
        fs, notes = repair_derived_metrics(fs)
        assert fs["metrics"][1]["value"] == 6 and fs["metrics"][1]["note"] == "n"
        assert notes == []

    def test_an_unevaluable_formula_is_left_to_the_validator(self):
        fs = {"metrics": [{"key": "b", "value": 6, "unit": "x",
                           "derived_from": "no_such_key * 3"}]}
        fs2, notes = repair_derived_metrics(fs)
        assert fs2["metrics"][0]["value"] == 6 and notes == []


class TestBuildFactSheetRepairsBeforeRetrying:
    """A sheet the validator rejects only for a decidable formula gap is
    repaired in code and locked on the same attempt — no LLM retry, no
    fallback, no flawed headline."""

    def test_brazil_shape_locks_on_attempt_one(self):
        from app.services.report_fact_sheet import build_fact_sheet
        sheet = {"topic_kind": "other", "currency_unit": "BRL million", "metrics": [
            {"key": "mdr_credit", "value": [2.5, 3.0], "unit": "percent", "source": "WEB"},
            {"key": "pix_cost", "value": 0.5, "unit": "percent", "source": "WEB"},
            {"key": "savings_bps", "value": [60, 80], "unit": "basis points",
             "source": "MODELED", "derived_from": "(mdr_credit - pix_cost) * 100"},
            {"key": "vol", "value": [5, 20], "unit": "BRL million", "source": "MODELED",
             "primary_input": True},
            {"key": "days", "value": [30, 45], "unit": "days", "source": "MODELED"}],
            "baseline_facts": []}

        class _LLM:
            calls = 0

            def chat_json(self, messages, **kw):
                _LLM.calls += 1
                import copy
                return copy.deepcopy(sheet)

            def chat(self, messages, **kw):
                return "OK"

        fs = build_fact_sheet(_LLM(), "PIX Automático")
        assert fs is not None
        got = [m for m in fs["metrics"] if m["key"] == "savings_bps"][0]["value"]
        assert abs(sum(got) / 2 - 225) < 1
        assert _LLM.calls <= 2        # one sheet call (+ optional note audit), no retry


class TestForcedFinalMarkupAndKeyRepair:
    """What the gates catch on the normal path, this path repairs in code."""

    def test_the_brazilian_quadruple_star_is_folded(self):
        text = ("**The stacked advantage is 190–250 bps gross, not the headline "
                "60–80 bps.**** Three components compound.\n\nNext paragraph.")
        out, n = ra._repair_bold_markup(text)
        assert n == 1 and "****" not in out and ra._bold_markup_errors(out) == []

    def test_a_trailing_lone_marker_is_dropped(self):
        text = "**The 200–250 bps gap is real**, and every group knows it.**"
        out, n = ra._repair_bold_markup(text)
        assert n == 1 and out.endswith("knows it.") and out.count("**") == 2

    def test_balanced_text_and_exhibits_are_untouched(self):
        text = ('**Fine.** Body.\n\n[[exhibit]]{"type":"x","title":"**odd"}[[/exhibit]]')
        out, n = ra._repair_bold_markup(text)
        assert n == 0 and out == text

    FS = {"metrics": [
        {"key": "annual_fiscal_revenue_lithium_clp", "label": "Annual fiscal revenue from lithium"},
        {"key": "regional_compensation_transfers_clp", "label": "Regional compensation transfers"}]}

    def test_the_chilean_citation_becomes_labels(self):
        text = ("yields a net position of CLP 1,383.8 billion (fact sheet, "
                "annual_fiscal_revenue_lithium_clp and regional_compensation_transfers_clp) "
                "for the year.")
        out, n = ra._replace_leaked_keys(text, self.FS)
        assert n == 2 and "_clp" not in out and "(fact sheet" not in out
        assert out.startswith("yields a net position of CLP 1,383.8 billion for the year.")

    def test_code_and_tables_keep_their_keys(self):
        text = ("See `annual_fiscal_revenue_lithium_clp`.\n\n"
                "| annual_fiscal_revenue_lithium_clp | 1433.8 |\n|---|---|")
        out, n = ra._replace_leaked_keys(text, self.FS)
        assert n == 0 and out == text

    def test_a_citation_carrying_a_figure_is_kept(self):
        text = "royalty of 3% (fact sheet, 3% ad valorem) applies to annual_fiscal_revenue_lithium_clp."
        out, n = ra._replace_leaked_keys(text, self.FS)
        assert n == 1 and "(fact sheet, 3% ad valorem)" in out


class TestDerivedCycles:
    """Two metrics that define each other lock nothing."""

    def test_the_egyptian_pair_is_flagged(self):
        fs = {"metrics": [
            {"key": "total_volume", "value": 14.3, "unit": "million tonnes"},
            {"key": "per_tonne", "value": 12000, "unit": "EGP per tonne",
             "derived_from": "total_cost / total_volume * 1e3"},
            {"key": "total_cost", "value": 171.6, "unit": "EGP billion",
             "derived_from": "total_volume * per_tonne / 1e3"}]}
        errs = derived_cycle_errors(fs)
        assert len(errs) == 1 and "per_tonne" in errs[0] and "total_cost" in errs[0]

    def test_a_chain_that_bottoms_out_is_fine(self):
        fs = {"metrics": [
            {"key": "a", "value": 2, "unit": "u"},
            {"key": "b", "value": 4, "unit": "u", "derived_from": "a * 2"},
            {"key": "c", "value": 8, "unit": "u", "derived_from": "b * 2"}]}
        assert derived_cycle_errors(fs) == []

    def test_reported_once_regardless_of_entry_point(self):
        fs = {"metrics": [
            {"key": "x", "value": 1, "unit": "u", "derived_from": "y"},
            {"key": "y", "value": 1, "unit": "u", "derived_from": "z"},
            {"key": "z", "value": 1, "unit": "u", "derived_from": "x"}]}
        assert len(derived_cycle_errors(fs)) == 1


class TestRecomputedRangesComeFromTheInputs:
    """A repaired figure is a range only if its inputs are."""

    def test_point_inputs_give_a_point(self):
        # Egypt: model wrote [1200, 3500] for 12,000 − 8,500. The answer is
        # 3,500, not a manufactured [1787, 5213].
        fs = {"metrics": [
            {"key": "per_tonne", "value": 12000, "unit": "EGP per tonne"},
            {"key": "increase", "value": [1200, 3500], "unit": "EGP per tonne",
             "source": "MODELED", "derived_from": "per_tonne - 8500"}]}
        fs, _ = repair_derived_metrics(fs)
        assert fs["metrics"][1]["value"] == 3500

    def test_range_inputs_propagate(self):
        fs = {"metrics": [
            {"key": "mdr", "value": [2.5, 3.0], "unit": "percent"},
            {"key": "pix", "value": 0.5, "unit": "percent"},
            {"key": "bps", "value": [60, 80], "unit": "basis points",
             "source": "MODELED", "derived_from": "(mdr - pix) * 100"}]}
        fs, _ = repair_derived_metrics(fs)
        assert fs["metrics"][2]["value"] == [200.0, 250.0]


class TestCurrencyDisclosureWording:
    def test_the_egyptian_wheat_note_is_accepted(self):
        fs = {"currency_unit": "EGP billion", "metrics": [{
            "key": "global_wheat_price", "value": 250, "unit": "USD per tonne",
            "note": "Retained in USD as globally priced commodity; conversion to "
                    "EGP uses egp_usd_exchange_rate (50 EGP/USD)."}]}
        assert sheet_currency_conflicts(fs) == []


class TestClaimLevelAudit:
    """Extract claims with their verbatim sentence, then verify — so every
    finding anchors by construction. Measured on 566 claims: 100% anchored,
    18 of 21 flagged were real; the single pass anchored ~50% on the same
    class of report and had missed several of the 18."""

    REPORT = (
        "# T\n\n## Executive Summary — x\n\n"
        "The Bull path lands at EGP 150–190 billion, below the EGP 171.6 billion baseline.\n\n"
        "The programme covers 14.3 million tonnes of wheat.\n\n"
        "> [SIM] A minister (simulated): \"Above 70 we widen the deficit.\"\n\n"
        "## Core Findings — y\n\n"
        "Imports are 60–70% of supply.\n"
    )
    SHEET = "| total wheat volume | 14.3 | million tonnes |\n| imports | 10.8 | million tonnes |"

    class _LLM:
        def __init__(self):
            self.calls = []

        def chat_json(self, messages, **kw):
            sys_p = messages[0]["content"]
            user = messages[1]["content"]
            self.calls.append(sys_p[:30])
            if sys_p.startswith("You extract verifiable claims"):
                body = user.split("CHAPTER:\n", 1)[1]
                sents = [s.strip() for s in body.replace("\n\n", "\n").split("\n")
                         if s.strip() and any(ch.isdigit() for ch in s)]
                return {"claims": [{"sentence": s, "claim": "CLAIM: " + s} for s in sents]}
            if sys_p.startswith("You check claims"):
                idx = [int(m) for m in __import__("re").findall(r"\[(\d+)\]", user)]
                verdicts = ["CONTRADICTED", "SUPPORTED", "CONTRADICTED"]
                out = []
                for k, i in enumerate(idx):
                    v = verdicts[i % 3] if i < 3 else "NOT_IN_SHEET"
                    out.append({"i": i, "verdict": v, "type": "fact_sheet_conflict",
                                "sheet_value": "14.3 Mt" if v == "CONTRADICTED" else "",
                                "reason": "range straddles baseline" if i == 0 else "share is 75%"})
                return {"results": out}
            return {"issues": []}          # the old single-pass prompt

    def test_findings_quote_the_source_sentence_and_anchor(self, monkeypatch):
        from app.services.report_fact_sheet import audit_report_consistency
        monkeypatch.setenv("REPORT_CLAIM_AUDIT", "1")
        llm = self._LLM()
        out = audit_report_consistency(llm, self.REPORT, self.SHEET, fact_sheet={"metrics": []})
        assert out["llm_audit"] == "claims"
        assert out["coverage"]["claims"] == 3
        assert out["coverage"]["contradicted"] == 2 and out["coverage"]["supported"] == 1
        assert all(i["anchored"] is True for i in out["issues"])
        quotes = {i["quote"] for i in out["issues"]}
        assert "The Bull path lands at EGP 150–190 billion, below the EGP 171.6 billion baseline." in quotes
        assert "Imports are 60–70% of supply." in quotes
        assert all(i["severity"] == "high" and i["type"] == "fact_sheet_conflict" for i in out["issues"])

    def test_agent_quotes_are_not_extracted(self, monkeypatch):
        from app.services.report_fact_sheet import claim_audit
        monkeypatch.setenv("REPORT_CLAIM_AUDIT", "1")
        out = claim_audit(self._LLM(), self.REPORT, self.SHEET, workers=1)
        assert not any("Above 70" in i["quote"] for i in out["issues"])

    def test_switched_off_falls_back_to_single_pass(self, monkeypatch):
        from app.services.report_fact_sheet import audit_report_consistency
        monkeypatch.setenv("REPORT_CLAIM_AUDIT", "0")
        llm = self._LLM()
        out = audit_report_consistency(llm, self.REPORT, self.SHEET, fact_sheet={"metrics": []})
        assert out.get("llm_audit") != "claims"
        assert not any(c.startswith("You extract") for c in llm.calls)

    def test_no_sheet_means_single_pass(self, monkeypatch):
        from app.services.report_fact_sheet import audit_report_consistency
        monkeypatch.setenv("REPORT_CLAIM_AUDIT", "1")
        llm = self._LLM()
        out = audit_report_consistency(llm, self.REPORT, None, fact_sheet=None)
        assert not any(c.startswith("You extract") for c in llm.calls)
        assert out is not None

    def test_extraction_failure_falls_back_not_crashes(self, monkeypatch):
        from app.services.report_fact_sheet import audit_report_consistency

        class _Boom(self._LLM):
            def chat_json(self, messages, **kw):
                if messages[0]["content"].startswith("You extract"):
                    raise RuntimeError("boom")
                return super().chat_json(messages, **kw)

        monkeypatch.setenv("REPORT_CLAIM_AUDIT", "1")
        out = audit_report_consistency(_Boom(), self.REPORT, self.SHEET, fact_sheet={"metrics": []})
        assert out is not None and out.get("llm_audit") != "claims"


class TestClaimCrossSectionPass:
    """Claims that each pass the sheet can still contradict each other.

    A Brazilian report gave one CFO's steering threshold as 150–200, 210–230,
    80–120 and 50–180 bps (sheet range 50–180: only 210–230 was convicted),
    dated the same launch June 2025 and June 2026, and put a share at 56%
    three times and 52% once while the three shares summed to 105%.
    """

    REPORT = (
        "# T\n\n## Core Findings — a\n\n"
        "The retail CFO steers at 150–200 bps.\n\n"
        "Chargebacks are 56% of the gross benefit; MDR savings are 35%; working capital is 14%.\n\n"
        "## Implications — b\n\n"
        "The retail CFO steers at 80–120 bps.\n\n"
        "The retail CFO steers at 210–230 bps.\n"
    )
    SHEET = "| card steering threshold | 50–180 | basis points |"

    class _LLM:
        def __init__(self):
            self.cross_listing = ""

        def chat_json(self, messages, **kw):
            sys_p = messages[0]["content"]; user = messages[1]["content"]
            import re as _re
            if sys_p.startswith("You extract verifiable claims"):
                body = user.split("CHAPTER:\n", 1)[1]
                sents = [s.strip() for s in body.split("\n") if s.strip() and any(ch.isdigit() for ch in s)]
                return {"claims": [{"sentence": s, "claim": s} for s in sents]}
            if sys_p.startswith("You check claims"):
                idx = [int(m) for m in _re.findall(r"^\[(\d+)\]", user, _re.M)]
                # global index 3 is the 210–230 claim -> CONTRADICTED by the sheet
                return {"results": [{"i": i, "verdict": "CONTRADICTED" if i == 3 else
                                     ("NOT_IN_SHEET" if i == 1 else "SUPPORTED"),
                                     "type": "fact_sheet_conflict", "sheet_value": "50–180",
                                     "reason": "x"} for i in idx]}
            if sys_p.startswith("You check a consulting report's claims against EACH OTHER"):
                self.cross_listing = user
                return {"conflicts": [
                    {"kind": "conflict", "indices": [0, 2], "quantity": "retail CFO steering threshold",
                     "values": ["150–200 bps", "80–120 bps"], "preferred": "",
                     "reason": "non-overlapping ranges for the same agent"},
                    {"kind": "shares", "indices": [1], "quantity": "shares of gross benefit",
                     "values": ["56% / 35% / 14%"], "preferred": "52% / 35% / 13%",
                     "reason": "sum to 105%"}]}
            return {"issues": []}

    def _run(self):
        from app.services.report_fact_sheet import claim_audit
        llm = self._LLM()
        return claim_audit(llm, self.REPORT, self.SHEET, workers=1), llm

    def test_each_conflicting_sentence_becomes_its_own_finding(self):
        out, _ = self._run()
        cross = [i for i in out["issues"] if i["source"] == "claims:cross"
                 and i["type"] == "cross_section_conflict"]
        assert {i["quote"] for i in cross} == {"The retail CFO steers at 150–200 bps.",
                                                "The retail CFO steers at 80–120 bps."}
        # No defensible resolution -> reported, not auto-fixed.
        assert all(i["severity"] == "medium" for i in cross)

    def test_shares_over_100_are_an_arithmetic_error_with_a_fix(self):
        out, _ = self._run()
        sh = [i for i in out["issues"] if i["type"] == "arithmetic_error"]
        assert len(sh) == 1 and sh[0]["severity"] == "high"
        assert "52% / 35% / 13%" in sh[0]["suggestion"]
        assert sh[0]["quote"].startswith("Chargebacks are 56%")

    def test_sheet_convicted_claims_are_not_re_listed(self):
        out, llm = self._run()
        assert "210–230" not in llm.cross_listing          # already CONTRADICTED
        assert "[0]" in llm.cross_listing and "[2]" in llm.cross_listing
        assert out["coverage"]["cross_conflicts"] == 3

    def test_cross_pass_failure_keeps_the_sheet_findings(self):
        from app.services.report_fact_sheet import claim_audit

        class _Boom(self._LLM):
            def chat_json(self, messages, **kw):
                if messages[0]["content"].startswith("You check a consulting report's claims against EACH OTHER"):
                    raise RuntimeError("boom")
                return super().chat_json(messages, **kw)

        out = claim_audit(_Boom(), self.REPORT, self.SHEET, workers=1)
        assert [i for i in out["issues"] if i["source"] == "claims:verify"]
        assert out["coverage"]["cross_conflicts"] == 0


class TestCrossPassDiscipline:
    """The first production run turned 284 claims into 267 cross findings by
    listing every mention of a quantity as a conflict. Three rules fix that."""

    REPORT = ("# T\n\n## A — a\n\nThe CFO steers at 150 bps.\n\nThe CFO steers at 150 bps again.\n\n"
              "## B — b\n\nThe CFO steers at 80 bps.\n\nThe launch was in June 2025.\n")
    SHEET = "| steering | 50–180 | bps |"

    def _llm(self, conflicts):
        class _LLM:
            def chat_json(self, messages, **kw):
                sys_p = messages[0]["content"]; user = messages[1]["content"]
                import re as _re
                if sys_p.startswith("You extract verifiable claims"):
                    body = user.split("CHAPTER:\n", 1)[1]
                    sents = [s.strip() for s in body.split("\n") if s.strip() and any(ch.isdigit() for ch in s)]
                    return {"claims": [{"sentence": s, "claim": s} for s in sents]}
                if sys_p.startswith("You check claims"):
                    idx = [int(m) for m in _re.findall(r"^\[(\d+)\]", user, _re.M)]
                    return {"results": [{"i": i, "verdict": "NOT_IN_SHEET"} for i in idx]}
                if "against EACH OTHER" in sys_p:
                    return {"conflicts": conflicts}
                return {"issues": []}
        return _LLM()

    def _cross(self, conflicts):
        from app.services.report_fact_sheet import claim_audit
        out = claim_audit(self._llm(conflicts), self.REPORT, self.SHEET, workers=1)
        return [i for i in out["issues"] if i["source"] == "claims:cross"], out

    def test_a_group_with_one_value_is_not_a_conflict(self):
        cross, _ = self._cross([{"kind": "conflict", "indices": [0, 1],
                                 "quantity": "CFO threshold", "values": ["150 bps", "150 bps"],
                                 "preferred": "", "reason": "listed"}])
        assert cross == []

    def test_with_a_preferred_value_only_the_dissenting_sentences_are_flagged(self):
        cross, _ = self._cross([{"kind": "conflict", "indices": [0, 1, 2],
                                 "quantity": "CFO threshold", "values": ["150 bps", "80 bps"],
                                 "preferred": "150 bps", "reason": "sheet midpoint"}])
        assert [i["quote"] for i in cross] == ["The CFO steers at 80 bps."]
        assert cross[0]["severity"] == "high"

    def test_without_a_preferred_value_all_sides_are_reported_as_medium(self):
        cross, _ = self._cross([{"kind": "conflict", "indices": [0, 2],
                                 "quantity": "CFO threshold", "values": ["150 bps", "80 bps"],
                                 "preferred": "", "reason": "no basis"}])
        assert len(cross) == 2 and all(i["severity"] == "medium" for i in cross)

    def test_a_flood_is_discarded_whole(self):
        # 4 claims -> cap is max(30, 0) = 30; simulate a model that returns
        # 40 groups over the same two sentences.
        flood = [{"kind": "conflict", "indices": [0, 2], "quantity": f"q{k}",
                  "values": ["150 bps", "80 bps"], "preferred": "", "reason": "x"} for k in range(40)]
        cross, out = self._cross(flood)
        assert cross == [] and out["coverage"]["cross_conflicts"] == 0


class TestRepairNeverWidens:
    def test_wide_inputs_do_not_widen_a_narrow_threshold(self):
        # Egypt: threshold = price × fx with fx 32–60 and price 250–350 would
        # propagate to 8,000–21,000. The model asserted ±10%; keep that width
        # around the recomputed centre.
        fs = {"metrics": [
            {"key": "fx", "value": [32, 60], "unit": "EGP per USD"},
            {"key": "price", "value": [250, 350], "unit": "USD per tonne"},
            # Model wrote 16,000 ±10% — 16% off the 13,800 the inputs give, so
            # the repair runs; it must recentre without inheriting the ±47%
            # the input ranges would propagate.
            {"key": "threshold", "value": [14400, 17600], "unit": "EGP per tonne",
             "source": "MODELED", "derived_from": "price * fx"}]}
        fs, _ = repair_derived_metrics(fs)
        lo, hi = fs["metrics"][2]["value"]
        centre = 300 * 46            # 13,800 at the midpoints
        assert abs((lo + hi) / 2 - centre) < 20
        assert (hi - lo) / 2 <= centre * 0.10 + 20      # not the propagated ±47%


class TestIdentityFormulas:
    def test_a_formula_that_hands_back_an_input_is_flagged(self):
        fs = {"metrics": [
            {"key": "fx", "value": [32, 60], "unit": "EGP per USD"},
            {"key": "price", "value": 300, "unit": "USD per tonne"},
            {"key": "threshold", "value": 13800, "unit": "EGP per tonne", "derived_from": "price * fx"},
            {"key": "fx_trigger", "value": [32, 60], "unit": "EGP per USD",
             "derived_from": "threshold / price"}]}
        errs = derived_metric_errors(fs)
        assert any("fx_trigger" in e and "原样递回来" in e for e in errs)

    def test_a_genuine_derivation_is_not_an_identity(self):
        fs = {"metrics": [
            {"key": "a", "value": 2, "unit": "u"}, {"key": "b", "value": 3, "unit": "u"},
            {"key": "c", "value": 6, "unit": "u", "derived_from": "a * b"}]}
        assert derived_metric_errors(fs) == []


class TestCrossPassGroupsBecomeFewFindings:
    """Reproduced from the run that produced 267 findings: a 36-mention group
    over four values, a group of identical values, and '250' beside
    '250–350'. The fix is per-value, not per-mention."""

    def test_contained_ranges_are_agreement(self):
        from app.services.report_fact_sheet import _values_disagree
        assert not _values_disagree(["250", "250–350", "250–280"])
        assert not _values_disagree(["30.9", "30.9", "30.9"])
        assert _values_disagree(["12,000", "55,000", "8,000–21,000"])
        assert _values_disagree(["96–120", "125–140"])

    def test_a_large_group_yields_at_most_a_few_findings(self):
        from app.services.report_fact_sheet import claim_audit
        sents = [f"Agency {k} assumes an exchange rate of {v} EGP/USD in its model."
                 for k, v in enumerate(["30"] * 12 + ["60"] * 12 + ["32"] * 12)]
        report = "# T\n\n## A — a\n\n" + "\n\n".join(sents) + "\n"

        class _LLM:
            def chat_json(self, messages, **kw):
                sys_p = messages[0]["content"]; user = messages[1]["content"]
                import re as _re
                if sys_p.startswith("You extract verifiable claims"):
                    body = user.split("CHAPTER:\n", 1)[1]
                    ss = [s.strip() for s in body.split("\n") if s.strip()]
                    return {"claims": [{"sentence": s, "claim": s} for s in ss]}
                if sys_p.startswith("You check claims"):
                    idx = [int(m) for m in _re.findall(r"^\[(\d+)\]", user, _re.M)]
                    return {"results": [{"i": i, "verdict": "NOT_IN_SHEET"} for i in idx]}
                if "against EACH OTHER" in sys_p:
                    return {"conflicts": [{"kind": "conflict", "indices": list(range(36)),
                                           "quantity": "landed wheat cost per tonne",
                                           "values": ["30", "60", "32"], "preferred": "",
                                           "reason": "three values for the same quantity"}]}
                return {"issues": []}

        out = claim_audit(_LLM(), report, "| fx | 50 | EGP per USD |", workers=1)
        cross = [i for i in out["issues"] if i["source"] == "claims:cross"]
        assert 1 <= len(cross) <= 8
        assert out["coverage"]["cross_conflicts"] == len(cross)


class TestCrossPassBelievesTheModelAboutSubjects:
    """When the model's own reason says the values belong to different agents
    or are assumptions, the group is topic-grouping, not a conflict."""

    REPORT = ("# T\n\n## A — a\n\nThe Finance Ministry assumes 60 EGP/USD.\n\n"
              "The Central Bank assumes 32 EGP/USD.\n\n"
              "The deficit trigger is 12,000 EGP per tonne.\n\n"
              "The deficit trigger is 55,000 EGP per tonne.\n")

    def _llm(self):
        class _LLM:
            def chat_json(self, messages, **kw):
                sys_p = messages[0]["content"]; user = messages[1]["content"]
                import re as _re
                if sys_p.startswith("You extract verifiable claims"):
                    body = user.split("CHAPTER:\n", 1)[1]
                    ss = [s.strip() for s in body.split("\n") if s.strip()]
                    return {"claims": [{"sentence": s, "claim": s} for s in ss]}
                if sys_p.startswith("You check claims"):
                    idx = [int(m) for m in _re.findall(r"^\[(\d+)\]", user, _re.M)]
                    return {"results": [{"i": i, "verdict": "NOT_IN_SHEET"} for i in idx]}
                if "against EACH OTHER" in sys_p:
                    return {"conflicts": [
                        {"kind": "conflict", "indices": [0, 1], "quantity": "EGP/USD exchange rate",
                         "values": ["60", "32"], "subjects": ["Finance Ministry", "Central Bank"],
                         "preferred": "", "reason": "two agencies' working rates"},
                        {"kind": "conflict", "indices": [2, 3], "quantity": "deficit-widening trigger",
                         "values": ["12,000", "55,000"], "subjects": ["report", "report"],
                         "preferred": "", "reason": "Multiple conflicting values for the same trigger."}]}
                return {"issues": []}
        return _LLM()

    def test_agent_assumption_groups_are_dropped_and_real_conflicts_kept(self):
        from app.services.report_fact_sheet import claim_audit
        out = claim_audit(self._llm(), self.REPORT, "| x | 1 | u |", workers=1)
        cross = [i for i in out["issues"] if i["source"] == "claims:cross"]
        assert {i["quote"] for i in cross} == {"The deficit trigger is 12,000 EGP per tonne.",
                                                "The deficit trigger is 55,000 EGP per tonne."}


class TestCrossPassBelievesAnAdmissionOfAgreement:
    """Reproduced: the model returned Bull/Base/Bear groups whose own reason
    read "consistent with 106–115", and a 134-vs-98 group it called "different
    quantities, not a conflict". Those are not findings."""

    def test_groups_the_model_calls_consistent_are_dropped(self):
        from app.services.report_fact_sheet import claim_audit
        report = ("# T\n\n## A — a\n\nBull cost is EGP 106–115 billion.\n\n"
                  "Bull cost is 10–20% over the EGP 96 billion baseline.\n\n"
                  "The trigger is 12,000 EGP per tonne.\n\nThe trigger is 55,000 EGP per tonne.\n")

        class _LLM:
            def chat_json(self, messages, **kw):
                sys_p = messages[0]["content"]; user = messages[1]["content"]
                import re as _re
                if sys_p.startswith("You extract verifiable claims"):
                    body = user.split("CHAPTER:\n", 1)[1]
                    ss = [s.strip() for s in body.split("\n") if s.strip()]
                    return {"claims": [{"sentence": s, "claim": s} for s in ss]}
                if sys_p.startswith("You check claims"):
                    idx = [int(m) for m in _re.findall(r"^\[(\d+)\]", user, _re.M)]
                    return {"results": [{"i": i, "verdict": "NOT_IN_SHEET"} for i in idx]}
                if "against EACH OTHER" in sys_p:
                    return {"conflicts": [
                        {"kind": "conflict", "indices": [0, 1], "quantity": "Bull scenario cost",
                         "values": ["106–115", "10–20% over baseline (i.e. 105.6–115.2)"],
                         "subjects": ["report", "report"], "preferred": "",
                         "reason": "Claim 1's percentage implies 105.6–115.2, consistent with 106–115."},
                        {"kind": "conflict", "indices": [2, 3], "quantity": "deficit trigger",
                         "values": ["12,000", "55,000"], "subjects": ["report", "report"],
                         "preferred": "", "reason": "two values for the same trigger"}]}
                return {"issues": []}

        out = claim_audit(_LLM(), report, "| x | 1 | u |", workers=1)
        cross = [i for i in out["issues"] if i["source"] == "claims:cross"]
        assert {i["quote"] for i in cross} == {"The trigger is 12,000 EGP per tonne.",
                                                "The trigger is 55,000 EGP per tonne."}


class TestValuesInDifferentUnitsAreNotAConflict:
    def test_a_total_beside_a_per_unit_rate_is_dropped(self):
        from app.services.report_fact_sheet import _values_disagree
        assert not _values_disagree(["10–12", "−8.67 to +4.33 per million tonnes"])
        assert not _values_disagree(["27,600 per year", "2,300 per month"])
        assert _values_disagree(["10–12", "30–35"])


class TestIdentityCheckIsNotFooledByCoincidence:
    def test_allocation_of_98_times_change_is_a_real_formula(self):
        # 98 × 22.5 / 100 = 22.05, within 2% of the 22.5 input. Equal by value,
        # not by construction — perturbing the allocation moves the result.
        # This false positive burned all three attempts of a local run.
        fs = {"metrics": [
            {"key": "allocation", "value": 98, "unit": "EGP billion"},
            {"key": "change_pct", "value": [18, 27], "unit": "percent"},
            {"key": "increase", "value": [17.6, 26.5], "unit": "EGP billion",
             "derived_from": "allocation * change_pct / 100"}]}
        assert not any("原样递回来" in e for e in derived_metric_errors(fs))

    def test_a_true_pass_through_is_still_caught(self):
        fs = {"metrics": [
            {"key": "fx", "value": 50, "unit": "EGP per USD"},
            {"key": "price", "value": 300, "unit": "USD per tonne"},
            {"key": "threshold", "value": 15000, "unit": "EGP per tonne", "derived_from": "price * fx"},
            {"key": "fx_trigger", "value": 50, "unit": "EGP per USD", "derived_from": "threshold / price"}]}
        assert any("fx_trigger" in e and "原样递回来" in e for e in derived_metric_errors(fs))


class TestRepairKeepsAPointAPoint:
    def test_a_stated_point_is_recentred_not_widened(self):
        # threshold [5000, 13000] / price 300 propagates to [16.7, 43.3]; the
        # model stated a point (60), so the repair gives the point 30.
        fs = {"metrics": [
            {"key": "threshold", "value": [5000, 13000], "unit": "EGP per tonne"},
            {"key": "price", "value": 300, "unit": "USD per tonne"},
            {"key": "fx_trigger", "value": 60, "unit": "EGP per USD", "source": "MODELED",
             "derived_from": "threshold / price"}]}
        fs, _ = repair_derived_metrics(fs)
        assert fs["metrics"][2]["value"] == 30.0


class TestFindingsOnOneSentenceAreFoldedTogether:
    """Two claims from one sentence -> two findings on one quote. Fixing the
    first rewrites the sentence; the second used to be skipped as no-anchor."""

    def test_second_finding_on_the_same_quote_is_merged_not_orphaned(self):
        from app.services.report_fact_sheet import apply_audit_autofix
        q = "Our base case puts the bread line at EGP 98 billion within a total envelope of 130 billion."
        md = f"# T\n\n## A\n\n{q}\n\nOther text with 5 numbers.\n"
        audit = {"issues": [
            {"severity": "high", "type": "fact_sheet_conflict", "quote": q,
             "problem": "sheet says bread line is EGP 96 billion", "suggestion": "state EGP 96 billion"},
            {"severity": "high", "type": "fact_sheet_conflict", "quote": q,
             "problem": "sheet says total envelope is EGP 134 billion", "suggestion": "state 134 billion"}]}

        class _LLM:
            def chat(self, messages, **kw):
                return ("Our base case puts the bread line at EGP 96 billion within a total "
                        "envelope of 134 billion.")

        out_md, results = apply_audit_autofix(_LLM(), md, audit, "sheet")
        assert results[0]["autofix"] == "applied"
        assert results[1]["autofix"] == "merged_into_previous"
        assert "ALSO:" in results[0]["problem"]
        assert "EGP 96 billion" in out_md and "134 billion" in out_md


class TestRepairDoesNotZeroAStatedValue:
    def test_cancelling_inputs_are_left_to_the_validator(self):
        fs = {"metrics": [
            {"key": "spend", "value": 125, "unit": "EGP billion"},
            {"key": "baseline", "value": 125, "unit": "EGP billion"},
            {"key": "increase_pct", "value": [0.3, 25], "unit": "percent", "source": "MODELED",
             "derived_from": "(spend - baseline) / baseline * 100"}]}
        fs, notes = repair_derived_metrics(fs)
        assert fs["metrics"][2]["value"] == [0.3, 25]          # untouched
        assert notes and "inputs cancel" in notes[0]
        assert derived_metric_errors(fs)                       # still an error for the model to fix


class TestAutofixLeavesCitedFiguresAlone:
    """A fact_sheet_conflict against a cited real-world number is not a licence
    to change the citation. One run rewrote the OECD's USD 2.2 billion to the
    sheet's 2.05, FAO's 4.7 million tonnes to the sheet's 4, and dropped the
    documented 'from 5 piasters' — bending cited facts to fit the model."""

    class _LLM:
        def chat(self, messages, **kw):
            return "The OECD confirms the scale: the subsidy cost about USD 2.05 billion in 2024."

    def test_a_sentence_with_a_url_is_not_rewritten(self):
        from app.services.report_fact_sheet import apply_audit_autofix
        q = "The OECD confirms the scale: the baladi bread subsidy cost about USD 2.2 billion in 2024"
        md = f"# T\n\n## A\n\n{q} (OECD, https://www.oecd.org/x).\n\nMore text 1 2 3 4 5.\n"
        audit = {"issues": [{"severity": "high", "type": "fact_sheet_conflict", "quote": q,
                             "problem": "sheet says 2.05", "suggestion": "use 2.05"}]}
        out_md, results = apply_audit_autofix(self._LLM(), md, audit, "sheet")
        assert results[0]["autofix"] == "skipped_cited_source"
        assert "USD 2.2 billion" in out_md

    def test_a_named_source_without_a_url_is_also_kept(self):
        from app.services.report_fact_sheet import apply_audit_autofix
        q = "The real-world procurement data (4.7 million tonnes at EGP 2,500/ardeb) suggests the offset is costly"
        md = f"# T\n\n## A\n\n{q}, according to FAO.\n\nMore text 1 2 3 4 5.\n"
        audit = {"issues": [{"severity": "high", "type": "fact_sheet_conflict", "quote": q,
                             "problem": "sheet says 4 million", "suggestion": "use 4 million"}]}
        _, results = apply_audit_autofix(self._LLM(), md, audit, "sheet")
        assert results[0]["autofix"] == "skipped_cited_source"

    def test_an_uncited_modelled_sentence_is_still_fixed(self):
        from app.services.report_fact_sheet import apply_audit_autofix
        q = "The subsidy cost about USD 2.2 billion in the base case of our simulation"
        md = f"# T\n\n## A\n\n{q}.\n\nMore text 1 2 3 4 5.\n"
        audit = {"issues": [{"severity": "high", "type": "fact_sheet_conflict", "quote": q,
                             "problem": "sheet says 2.05", "suggestion": "use 2.05"}]}
        _, results = apply_audit_autofix(self._LLM(), md, audit, "sheet")
        assert results[0]["autofix"] == "applied"
