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
    audit_dissent_coverage,
)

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

    def test_upstream_constraint_counts(self):
        for phrase in ("property analyst", "household balance sheet",
                       "interconnection", "refining analyst"):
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
