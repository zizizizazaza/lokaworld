"""revenue - cost = margin, on the sheet, per unit.

The identity every viability report runs on, and the one nothing checked.

A shipped Abu Dhabi report put all of this in one paragraph: an average DRG
payment of AED 24,000-30,000 per case, a "fully loaded cost" of AED
26,700-33,000 per case, and a marginal contribution of AED 3,000-4,500 per
case. 27,000 - 29,850 = -2,850, not +3,750. For the contribution to be
positive the subtraction has to net off a VARIABLE cost of roughly
22,500-24,000 — a figure the report never states.

The cause was structural, not stylistic: the fact sheet locked the revenue
side in four interlocking metrics (base rate, gap, marginal factor, average
paid) and the cost side in none, so every chapter invented its own.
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
    margin_identity_errors, validate_fact_sheet,
)


def _m(key, value, unit="AED per case"):
    return {"key": key, "label": key, "value": value, "unit": unit,
            "source": "MODELED", "note": ""}


PAY = _m("average_drg_payment_per_case", [24000, 30000])
CONTRIB = _m("marginal_contribution_per_case", [3000, 4500])


class TestTheShippedDefect:
    def test_a_margin_with_no_cost_side_is_flagged(self):
        errs = margin_identity_errors({"metrics": [PAY, CONTRIB]})
        assert len(errs) == 1
        assert "不在表上" in errs[0]

    def test_a_cost_that_makes_the_margin_negative_is_flagged(self):
        errs = margin_identity_errors({"metrics": [
            PAY, _m("variable_cost_per_case", [26700, 33000]), CONTRIB]})
        assert len(errs) == 1
        assert "符号都相反" in errs[0]

    def test_the_message_names_the_likely_cause(self):
        errs = margin_identity_errors({"metrics": [
            PAY, _m("variable_cost_per_case", [26700, 33000]), CONTRIB]})
        assert "可变" in errs[0] and "完全" in errs[0]


class TestPrecision:
    def test_a_reconciling_sheet_is_silent(self):
        assert margin_identity_errors({"metrics": [
            PAY, _m("variable_cost_per_case", 23250), CONTRIB]}) == []

    def test_a_fully_loaded_figure_is_not_the_subtrahend(self):
        # It is a different cost concept; it may sit on the sheet beside the
        # variable cost without breaking the identity.
        assert margin_identity_errors({"metrics": [
            PAY,
            _m("fully_loaded_cost_per_case", [26700, 33000]),
            _m("variable_cost_per_case", 23250),
            CONTRIB]}) == []

    def test_fully_loaded_alone_still_asks_for_the_variable_cost(self):
        errs = margin_identity_errors({"metrics": [
            PAY, _m("fully_loaded_cost_per_case", 29850), CONTRIB]})
        assert len(errs) == 1 and "不在表上" in errs[0]

    def test_no_margin_metric_means_nothing_to_check(self):
        assert margin_identity_errors({"metrics": [
            PAY, _m("variable_cost_per_case", 23250)]}) == []

    def test_different_denominators_do_not_mix(self):
        assert margin_identity_errors({"metrics": [
            PAY,
            _m("variable_cost_per_patient", 23250, "AED per patient"),
            CONTRIB]}) != []          # the per-case margin still lacks its cost

    def test_different_currencies_do_not_mix(self):
        assert margin_identity_errors({"metrics": [
            _m("payment_per_case", 27000, "USD per case"),
            _m("variable_cost_per_case", 23250, "USD per case"),
            _m("contribution_per_case", 3750, "USD per case"),
        ]}) == []

    def test_tolerance_absorbs_rounding_not_sign(self):
        # 27,000 - 23,250 = 3,750; a stated 4,200 is within 20% of payment.
        assert margin_identity_errors({"metrics": [
            PAY, _m("variable_cost_per_case", 23250),
            _m("contribution_per_case", 4200)]}) == []

    def test_degenerate_input(self):
        assert margin_identity_errors({}) == []
        assert margin_identity_errors({"metrics": []}) == []
        assert margin_identity_errors({"metrics": ["junk", None]}) == []


class TestWiring:
    def test_runs_inside_the_validator(self):
        fs = {"topic_kind": "other", "metrics": [
            PAY, CONTRIB, _m("a", 1, "index"), _m("b", 2, "index"),
            _m("c", 3, "index")]}
        assert any("不在表上" in e for e in validate_fact_sheet(fs))
