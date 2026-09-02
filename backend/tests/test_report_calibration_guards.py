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
    name_note_conflicts,
    sheet_currency_conflicts,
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
