"""Dissent coverage of a stakeholder map.

Grounded in one production run (_RUN_CA242848D7FB) whose map for a luxury
demand forecast returned LVMH, Kering, Richemont, their consultancies and
their customers. Every unit but one forecast growth for China, the single
dissenting research desk (0% to −2%) was averaged out of the published
+4%..+12% range, and the outturn was −19%.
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

from app.services.stakeholder_expander import (  # noqa: E402
    DEFAULT_AXES,
    DISSENT_AXIS,
    audit_dissent_coverage,
    ensure_dissent_axis,
)

# The 12 axes a real project had confirmed on the Step-2 card. Used verbatim by
# the workflow, which is why a generation-prompt requirement never reached it.
_CONFIRMED_VALUE_CHAIN_AXES = [
    "Luxury conglomerates: LVMH, Kering, Richemont, Hermès",
    "Regional retail networks: Saks, Selfridges, Galeries Lafayette",
    "Consultancies and research: Bain, McKinsey, Deloitte",
    "Government bodies: Chinese Ministry of Commerce, US Commerce",
    "Central banks: Federal Reserve, ECB, People's Bank of China",
    "Media outlets: Business of Fashion, WWD, Jing Daily",
    "E-commerce platforms: Tmall Luxury Pavilion, Farfetch, Mytheresa",
    "Demographic segments: high-net-worth consumers by region",
    "Logistics and duty-free: DFS, Dufry, airport concessions",
    "Adjacent industries: hospitality, fine dining, private aviation",
    "International comparables: Japan, South Korea, Middle East markets",
    "Financial institutions: institutional equity research desks",
]

# The map that actually shipped: nothing but the sector's own value chain.
_VALUE_CHAIN_ONLY = """
## Luxury conglomerates
- **LVMH Moët Hennessy Louis Vuitton SE** (Conglomerate) — sets pricing.
- **Kering SA** (Conglomerate) — Gucci, Saint Laurent portfolio.
- **Richemont Group** (Conglomerate) — watches and jewellery.
## Advisers
- **Bain & Company Luxury Practice** (Consultancy) — publishes the annual study.
- **McKinsey & Company Fashion & Luxury Practice** (Consultancy) — advises brands.
## Retail
- **Luxury Retail Networks** (Retail) — Saks, Selfridges, Galeries Lafayette.
## Customers
- **High-Net-Worth & Affluent Consumers** (Segment) — the buyers.
"""

_WITH_DISSENT = _VALUE_CHAIN_ONLY + """
## Adversarial vantage points
- **Muddy Waters Research** (Short seller) — publishes bear cases on listed brands.
- **China property analyst desks** (Real estate analyst) — track the household
  balance sheet channel that drives discretionary spend.
- **National Bureau of Statistics of China** (Independent statistical) — publishes
  retail sales and the consumer confidence index.
"""


class TestAuditDissentCoverage:
    def test_value_chain_only_map_is_flagged(self):
        got = audit_dissent_coverage(_VALUE_CHAIN_ONLY)
        assert got["consensus_bound"] is True
        assert got["dissent_hits"] == 0

    def test_map_with_adversarial_axis_passes(self):
        got = audit_dissent_coverage(_WITH_DISSENT)
        assert got["consensus_bound"] is False
        assert got["dissent_hits"] >= 3

    def test_sentiment_words_are_not_dissent(self):
        # an insider being cautious is still an insider — must not count
        txt = ("- **LVMH** (Conglomerate) — management is cautious and bearish "
               "about the outlook, warning of a pessimistic downturn.")
        assert audit_dissent_coverage(txt)["dissent_hits"] == 0

    def test_scenario_block_is_not_dissent(self):
        # every report carries one of these; it fooled the first version of the
        # marker list and reported dissent on a run that had none
        txt = ("Bull case (+5-7%) hinges on wealth effect persistence; base "
               "case (+3-5%) assumes normalization; bear case (+0-2%) triggers "
               "on geopolitical shock. Consumer balance sheet analysis informs "
               "the downside.")
        assert audit_dissent_coverage(txt)["dissent_hits"] == 0

    def test_upstream_constraint_counts(self):
        for phrase in ("property analyst", "housing analyst",
                       "interconnection queue", "refining analyst"):
            assert audit_dissent_coverage(f"- **X** ({phrase}) — y")["dissent_hits"] >= 1

    def test_markers_are_reported_for_the_log_line(self):
        got = audit_dissent_coverage(_WITH_DISSENT)
        assert "short seller" in got["markers_found"]
        assert isinstance(got["markers_found"], list)

    def test_empty_and_none(self):
        for v in ("", None):
            got = audit_dissent_coverage(v)
            assert got["dissent_hits"] == 0 and got["consensus_bound"] is True

    def test_case_insensitive(self):
        assert audit_dissent_coverage("SHORT SELLER research")["dissent_hits"] >= 1


class TestDefaultAxes:
    def test_default_axes_now_carry_an_adversarial_axis(self):
        # the fallback path must not be consensus-bound either
        assert audit_dissent_coverage("\n".join(DEFAULT_AXES))["consensus_bound"] is False

    def test_default_axes_kept_their_original_coverage(self):
        joined = "\n".join(DEFAULT_AXES).lower()
        for kept in ("government bodies", "media outlets", "infrastructure",
                     "financial institutions"):
            assert kept in joined


class TestEnsureDissentAxis:
    def test_confirmed_value_chain_set_gets_one_appended(self):
        """The bypass this exists for: axes confirmed on the Step-2 card are
        used verbatim, so nothing in the generation prompt can reach them."""
        assert audit_dissent_coverage(
            "\n".join(_CONFIRMED_VALUE_CHAIN_AXES))["dissent_hits"] == 0
        axes, appended = ensure_dissent_axis(_CONFIRMED_VALUE_CHAIN_AXES)
        assert appended is True
        assert len(axes) == 13
        assert axes[-1] == DISSENT_AXIS
        assert audit_dissent_coverage("\n".join(axes))["dissent_hits"] >= 1

    def test_original_axes_are_never_reordered_or_dropped(self):
        axes, _ = ensure_dissent_axis(_CONFIRMED_VALUE_CHAIN_AXES)
        assert axes[:12] == _CONFIRMED_VALUE_CHAIN_AXES

    def test_set_that_already_has_dissent_is_left_alone(self):
        src = _CONFIRMED_VALUE_CHAIN_AXES + [
            "Bear-side research: short sellers covering listed luxury names"]
        axes, appended = ensure_dissent_axis(src)
        assert appended is False and axes == src

    def test_default_axes_need_no_append(self):
        axes, appended = ensure_dissent_axis(DEFAULT_AXES)
        assert appended is False and len(axes) == len(DEFAULT_AXES)

    def test_blank_entries_dropped_and_still_appended(self):
        axes, appended = ensure_dissent_axis(["a", "", "  ", "b"])
        assert appended is True and axes[:2] == ["a", "b"] and len(axes) == 3

    def test_empty_and_none(self):
        for v in ([], None):
            axes, appended = ensure_dissent_axis(v)
            assert appended is True and axes == [DISSENT_AXIS]
