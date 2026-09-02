"""A per-unit rate times a count must reconcile with the stated total.

The unit strings already state the arithmetic — "AED per case" x "cases" is
"AED" — and nothing checked it. Every existing validator works WITHIN a block
(direct+indirect=total, multiplier=total/direct, bear<=base<=bull), so a sheet
could lock three figures that are an order of magnitude apart and pass them all.

Shipped example (proj_adf1661603cc, Abu Dhabi private hospitals):

    drg_tariff_rate               8500        AED per case   (WEB, from DOH)
    total_annual_high_cost_cases  5000        cases
    total_revenue_high_cost       [350, 500]  AED million

8,500 x 5,000 = AED 42.5M against a stated 425M — 10x apart. The report then
built its entire threshold scale (cost-to-tariff 0.85-1.15) on the 8,500
denominator while quoting revenue from the other magnitude, and its one worked
example used a third figure again (AED 52,000/case). A CFO who multiplies
5,000 x 8,500 stops reading there.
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

from app.services.report_fact_sheet import (  # noqa: E402
    _parse_unit, dimensional_errors, validate_fact_sheet,
)


def _m(key, value, unit):
    return {"key": key, "label": key, "value": value, "unit": unit,
            "source": "MODELED", "note": ""}


class TestUnitParsing:
    def test_currency_rate(self):
        u = _parse_unit("AED per case")
        assert u == {"kind": "rate", "ccy": "AED", "scale": 1.0, "per": "case"}
        assert _parse_unit("USD/patient")["per"] == "patient"

    def test_currency_amount_with_scale(self):
        assert _parse_unit("AED million") == {
            "kind": "amount", "ccy": "AED", "scale": 1e6}
        assert _parse_unit("IDR billion")["scale"] == 1e9
        assert _parse_unit("USD")["scale"] == 1.0

    def test_counts_are_singularised(self):
        assert _parse_unit("cases") == {"kind": "count", "of": "case"}
        assert _parse_unit("admissions")["of"] == "admission"

    def test_units_with_no_arithmetic_are_ignored(self):
        for u in ("index", "ratio", "days", "percent", "score",
                  "index (2019=100)", "", None):
            assert _parse_unit(u) is None, u

    def test_a_three_letter_word_is_not_a_currency(self):
        assert _parse_unit("day per case") is None


class TestDetection:
    SHIPPED = {"metrics": [
        _m("drg_tariff_rate", 8500, "AED per case"),
        _m("total_annual_high_cost_cases", 5000, "cases"),
        _m("total_revenue_high_cost", [350, 500], "AED million"),
    ]}

    def test_catches_the_shipped_defect(self):
        errs = dimensional_errors(self.SHIPPED)
        assert len(errs) == 1
        assert "10x apart" in errs[0]
        assert "drg_tariff_rate" in errs[0]

    def test_the_message_offers_the_real_fix(self):
        # In a DRG system the base rate is multiplied by a case weight before
        # it is what gets paid. The model has to say which figure is wrong.
        err = dimensional_errors(self.SHIPPED)[0]
        assert "BASE rate" in err and "weight" in err

    def test_wired_into_the_validator(self):
        fs = {"topic_kind": "other",
              "metrics": self.SHIPPED["metrics"] + [
                  _m("a", 1, "index"), _m("b", 2, "index")]}
        assert any("apart" in e for e in validate_fact_sheet(fs))

    def test_consistent_sheets_are_silent(self):
        assert dimensional_errors({"metrics": [
            _m("tariff", 85000, "AED per case"),
            _m("cases", 5000, "cases"),
            _m("revenue", [400, 450], "AED million"),
        ]}) == []


class TestPrecision:
    def test_secondary_per_unit_layers_are_not_flagged(self):
        # Balance billing of AED 2,000-5,000/case sits beside a tariff and is
        # not supposed to reconcile with total revenue. Checking every rate
        # reported this add-on as a 24x error on the very sheet whose real
        # defect this exists to catch.
        errs = dimensional_errors({"metrics": [
            _m("drg_tariff_rate", 85000, "AED per case"),
            _m("balance_billing", [2000, 5000], "AED per case"),
            _m("cases", 5000, "cases"),
            _m("revenue", [400, 450], "AED million"),
        ]})
        assert errs == []

    def test_a_modest_gap_is_left_alone(self):
        # Ancillary revenue, case weights and multipliers all sit legitimately
        # between a unit rate and a total. None of them move a figure 3x.
        assert dimensional_errors({"metrics": [
            _m("tariff", 85000, "AED per case"),
            _m("cases", 5000, "cases"),
            _m("revenue", 800, "AED million"),   # ~1.9x — a real model can do this
        ]}) == []

    def test_needs_all_three_ingredients(self):
        base = [_m("tariff", 8500, "AED per case"), _m("cases", 5000, "cases")]
        assert dimensional_errors({"metrics": base}) == []
        assert dimensional_errors({"metrics": base[:1] + [
            _m("revenue", 425, "AED million")]}) == []

    def test_mismatched_denominator_is_not_compared(self):
        assert dimensional_errors({"metrics": [
            _m("per_patient", 8500, "AED per patient"),
            _m("cases", 5000, "cases"),
            _m("revenue", 425, "AED million"),
        ]}) == []

    def test_different_currencies_do_not_cross(self):
        assert dimensional_errors({"metrics": [
            _m("tariff", 8500, "AED per case"),
            _m("cases", 5000, "cases"),
            _m("revenue", 425, "USD million"),
        ]}) == []

    def test_degenerate_input(self):
        assert dimensional_errors({}) == []
        assert dimensional_errors({"metrics": []}) == []
        assert dimensional_errors({"metrics": ["junk", None]}) == []
        assert dimensional_errors({"metrics": [
            _m("tariff", 0, "AED per case"), _m("cases", 5000, "cases"),
            _m("revenue", 425, "AED million")]}) == []


class TestBareCurrencyRescue:
    """A sheet that writes "AED" where it means "AED per case" must still be
    checked.

    The rerun of the very sheet this guard was built for came back with the
    tariff as a bare "AED" and no count metric at all — so the check passed
    vacuously while the report still put AED 8,500 and AED 82,000-88,000 in
    the same sentence as the price of one case. Reading the unit alone left
    the model an accidental way around the gate.
    """

    def test_a_rate_named_as_one_is_treated_as_one(self):
        errs = dimensional_errors({"metrics": [
            _m("drg_tariff_rate", 8500, "AED"),       # unit forgot "per case"
            _m("annual_cases", 5000, "cases"),
            _m("total_revenue", [350, 500], "AED million"),
        ]})
        assert len(errs) == 1 and "10x apart" in errs[0]

    def test_the_label_counts_too(self):
        errs = dimensional_errors({"metrics": [
            {"key": "x", "label": "Base rate per case", "value": 8500,
             "unit": "AED", "source": "WEB", "note": ""},
            _m("annual_cases", 5000, "cases"),
            _m("total_revenue", [350, 500], "AED million"),
        ]})
        assert len(errs) == 1

    def test_no_count_means_no_guess(self):
        # Without a volume there is nothing to multiply by, so stay silent
        # rather than invent a denominator.
        assert dimensional_errors({"metrics": [
            _m("drg_tariff_rate", 8500, "AED"),
            _m("total_revenue", 425, "AED million"),
        ]}) == []

    def test_two_different_counts_are_ambiguous(self):
        # Which volume does the price apply to? Unknowable — do not guess.
        assert dimensional_errors({"metrics": [
            _m("drg_tariff_rate", 8500, "AED"),
            _m("cases", 5000, "cases"),
            _m("visits", 20000, "visits"),
            _m("total_revenue", [350, 500], "AED million"),
        ]}) == []

    def test_a_scaled_amount_is_never_a_unit_price(self):
        # "AED million" is a total however it is named; reading it as a
        # per-case price would manufacture an error.
        assert dimensional_errors({"metrics": [
            _m("tariff_rate", 425, "AED million"),
            _m("annual_cases", 5000, "cases"),
            _m("total_revenue", 425, "AED million"),
        ]}) == []

    def test_an_ordinary_amount_is_not_rescued(self):
        # No rate-ish name -> stays an amount, no pairing, no error.
        assert dimensional_errors({"metrics": [
            _m("cash_reserve", 8500, "AED"),
            _m("annual_cases", 5000, "cases"),
            _m("total_revenue", [350, 500], "AED million"),
        ]}) == []


class TestVolumeUnitsWithAPeriod:
    """"cases per year" is the natural way to write an annual volume.

    The first parser only recognised a bare "cases", so a sheet that wrote the
    period slipped past the whole check — and did, on the rerun of the exact
    scenario this guard was built for. The check reported PASS while never
    having found a count to multiply by.
    """

    def test_period_qualified_counts_parse(self):
        for u, of in (("cases per year", "case"), ("admissions per month", "admission"),
                      ("cases/year", "case"), ("kWh per year", "kwh"),
                      ("visits per quarter", "visit"), ("tonnes", "tonne")):
            assert _parse_unit(u) == {"kind": "count", "of": of}, u

    def test_the_check_now_reaches_such_a_sheet(self):
        errs = dimensional_errors({"metrics": [
            _m("average_drg_tariff", 3500, "AED per case"),
            _m("procedure_volume", 130000, "cases per year"),
            _m("total_revenue", [4200, 4800], "AED million"),
        ]})
        assert len(errs) == 1 and "10x apart" in errs[0]

    def test_a_reconciling_sheet_passes_on_its_merits(self):
        # 35,000 x 130,000 = 4.55bn against a stated 4.5bn.
        assert dimensional_errors({"metrics": [
            _m("average_drg_tariff", [30000, 40000], "AED per case"),
            _m("procedure_volume", [120000, 140000], "cases per year"),
            _m("total_revenue", [4200, 4800], "AED million"),
        ]}) == []


class TestOnlyRevenueSidePrices:
    """Not every per-unit figure is the price, and not every total is revenue."""

    def test_a_cost_per_unit_is_not_the_price(self):
        # cost x volume is not revenue, and the gap between them is the margin.
        assert dimensional_errors({"metrics": [
            _m("hospital_cost_per_case", 12000, "USD per case"),
            _m("procedure_volume", 5000, "cases per year"),
            _m("total_revenue", [100, 300], "USD million"),
        ]}) == []

    def test_a_threshold_is_not_a_price(self):
        # A refusal trigger level, whose own range spanned 22x on the sheet
        # that produced it — the model did not know it either.
        assert dimensional_errors({"metrics": [
            _m("refusal_tariff_threshold", [4000000, 90000000], "IDR per case"),
            _m("referral_volume", [100000, 150000], "cases per year"),
            _m("total_revenue_impact", [1800, 2100], "IDR billion"),
        ]}) == []

    def test_impact_totals_are_not_compared_against_revenue(self):
        # An economy-wide impact sits a multiplier away from revenue by design.
        assert dimensional_errors({"metrics": [
            _m("drg_payment_rate", 6000, "USD per case"),
            _m("procedure_volume", 5000, "cases per year"),
            _m("total_annual_impact", [100, 300], "USD million"),
        ]}) == []

    def test_a_five_fold_gap_is_the_bar(self):
        # 3x gaps in the corpus were all legitimate; the real defect was 10x.
        near = dimensional_errors({"metrics": [
            _m("tariff", 30000, "AED per case"),
            _m("volume", 5000, "cases per year"),
            _m("total_revenue", 600, "AED million"),      # 4x
        ]})
        assert near == []
