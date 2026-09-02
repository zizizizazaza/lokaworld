"""A published base rate must reach the effective rate locked beside it.

base + factor x increment = effective. DRG is one instance (base rate +
marginal factor x gap); tariff schedules with surcharges and tax rates with
exemptions are the same algebra.

It matters because the base is the CITED, verifiable number and the effective
rate is the denominator of every later ratio. A shipped sheet locked base
8,500, gap 25,000 and factor 0.6 — implying 23,500 — beside an average payment
of 52,000-65,000 (2.5x). The report then set three refusal thresholds
(18-25k, 35-45k, 45-55k) against a payment band of 52-65k, so two of the three
could never be reached, while the chapter argued refusal was imminent.

Measured over the two shipped sheets carrying all four terms: the sound one
lands at 1.15x (case mix legitimately lifts an average above the arithmetic
midpoint), the broken one at 2.49x.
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
    rate_bridge_errors, validate_fact_sheet,
)


def _m(key, value, unit):
    return {"key": key, "label": key, "value": value, "unit": unit,
            "source": "MODELED", "note": ""}


def _sheet(effective):
    return {"metrics": [
        _m("drg_tariff_base_rate", 8500, "AED per admission"),
        _m("drg_tariff_gap", 25000, "AED per admission"),
        _m("drg_tariff_marginal_factor", 0.6, "fraction"),
        _m("average_drg_payment_per_case", effective, "AED per admission"),
    ]}


class TestTheShippedDefect:
    def test_catches_the_broken_bridge(self):
        errs = rate_bridge_errors(_sheet([52000, 65000]))
        assert len(errs) == 1
        assert "2.5 倍" in errs[0]

    def test_the_message_names_what_would_close_the_gap(self):
        err = rate_bridge_errors(_sheet([52000, 65000]))[0]
        assert "病例权重" in err or "严重度" in err

    def test_the_sound_sheet_passes(self):
        # 8,500 + 0.6 x 25,000 = 23,500 against 24,000-30,000 -> 1.15x.
        assert rate_bridge_errors(_sheet([24000, 30000])) == []

    def test_wired_into_the_validator(self):
        fs = dict(_sheet([52000, 65000]))
        fs["topic_kind"] = "other"
        fs["metrics"] = fs["metrics"] + [_m("x", 1, "index"), _m("y", 2, "index")]
        assert any("倍" in e for e in validate_fact_sheet(fs))


class TestPrecision:
    def test_case_mix_headroom_is_allowed(self):
        # An average that sits 60% above the arithmetic midpoint is a real
        # case-mix effect, not a broken bridge.
        assert rate_bridge_errors(_sheet(37000)) == []

    def test_needs_all_four_terms(self):
        for drop in ("drg_tariff_base_rate", "drg_tariff_gap",
                     "drg_tariff_marginal_factor", "average_drg_payment_per_case"):
            fs = _sheet([52000, 65000])
            fs["metrics"] = [m for m in fs["metrics"] if m["key"] != drop]
            assert rate_bridge_errors(fs) == [], drop

    def test_a_factor_above_one_is_not_a_marginal_share(self):
        fs = _sheet([52000, 65000])
        for m in fs["metrics"]:
            if m["key"] == "drg_tariff_marginal_factor":
                m["value"] = 2.4
        assert rate_bridge_errors(fs) == []

    def test_a_non_currency_base_is_ignored(self):
        fs = _sheet([52000, 65000])
        for m in fs["metrics"]:
            if m["key"] == "drg_tariff_base_rate":
                m["unit"] = "index"
        assert rate_bridge_errors(fs) == []

    def test_degenerate_input(self):
        assert rate_bridge_errors({}) == []
        assert rate_bridge_errors({"metrics": []}) == []
        assert rate_bridge_errors({"metrics": ["junk", None]}) == []


class TestMultiplicativeForm:
    """base x weight = effective — the standard DRG formula.

    Checking only the additive form (base + factor x gap) left this shape
    unexamined: a sound sheet reached for it once the prompt asked it to show
    its bridge, and locked 8,500 x 6.0 = 51,000 exactly. The check passed, but
    vacuously — it had never looked.
    """

    @staticmethod
    def _sheet(effective, weight=6.0):
        return {"metrics": [
            _m("average_drg_base_rate", 8500, "AED per procedure"),
            _m("average_drg_relative_weight_high_cost", weight, "weight"),
            _m("average_drg_payment_per_case", effective, "AED per procedure"),
        ]}

    def test_an_exact_bridge_passes(self):
        assert rate_bridge_errors(self._sheet(51000)) == []

    def test_a_broken_multiplicative_bridge_is_caught(self):
        errs = rate_bridge_errors(self._sheet(120000))
        assert len(errs) == 1 and "×" in errs[0]

    def test_case_mix_headroom_still_allowed(self):
        # 51,000 implied against 80,000 stated is 1.57x — inside tolerance.
        assert rate_bridge_errors(self._sheet(80000)) == []

    def test_a_share_is_not_a_weight(self):
        # A value <= 1 scales DOWN and belongs to the additive branch as a
        # marginal factor; treating it as a weight would invert the check.
        assert rate_bridge_errors(self._sheet(51000, weight=0.6)) == []

    def test_needs_the_effective_rate(self):
        fs = self._sheet(51000)
        fs["metrics"] = fs["metrics"][:2]
        assert rate_bridge_errors(fs) == []
