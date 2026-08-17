"""An unanchored population must not wear one country's administrative map.

A shipped country-less run ("a 30% spike in REGIONAL energy prices … across the
region") produced demographics split into South / West / Midwest / Northeast —
US Census divisions, on a topic naming no country. The provenance tag correctly
said "estimated", so nothing was presented as sourced; but the report still
carried one specific country's geography, and the run had already committed to
British institutions elsewhere. Three different countries were implied at once.

The cause is legible in the prompt: it suggested "region" as the first example
dimension, demanded "Fit the country's REAL population", and passed
"Regional (Generic)" as the country. A model asked for a real regional
breakdown of a country called "Regional (Generic)" has to pick some country's
regions.

So the country is now checked before it reaches the prompt: a real place gets
"fit this country's real population", a placeholder gets an explicit ban on
administrative geography and a list of country-neutral strata instead.
"""

import json
import sys
import types
from pathlib import Path

import pytest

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

from app.services import population_pack as pp  # noqa: E402
from app.services import world_builder as wb  # noqa: E402


def _capture(answer=None):
    """A complete_fn that records the prompts it was given."""
    seen = {}

    def fn(sys_p, user_p):
        seen["sys"] = sys_p
        seen["user"] = user_p
        return json.dumps(answer or {"income": {"low": 0.5, "high": 0.5}})
    return fn, seen


class TestLocatableCountry:
    @pytest.mark.parametrize("names,expect_real", [
        (["United Kingdom"], True),
        (["UK"], True),
        (["Germany"], True),
        (["China"], True),
        (["United States"], True),
        (["Regional (Generic)"], False),
        (["Global"], False),
        (["the region"], False),
        ([], False),
        (None, False),
        (["United States", "China"], False),   # two places, no single one
    ])
    def test_placeholders_are_not_places(self, names, expect_real):
        assert (pp.locatable_country(names) is not None) is expect_real

    def test_it_returns_a_canonical_name(self):
        assert pp.locatable_country(["UK"]) in ("United Kingdom", "us", "GBR")
        assert "German" in str(pp.locatable_country(["Germany"]))


class TestUnanchoredPromptBansGeography:
    def test_the_ban_is_stated(self):
        fn, seen = _capture()
        wb.public_marginals("energy shock", ["Regional (Generic)"],
                            ["Households"], fn)
        assert "MUST NOT use any country's administrative geography" in seen["sys"]

    def test_the_shipped_divisions_are_named_as_forbidden(self):
        # Naming the exact failure beats a general instruction.
        fn, seen = _capture()
        wb.public_marginals("energy shock", ["Regional (Generic)"],
                            ["Households"], fn)
        for w in ("South", "Midwest", "Northeast", "Länder", "provinces"):
            assert w in seen["sys"], f"{w} not named in the ban"

    def test_neutral_strata_are_offered_instead(self):
        fn, seen = _capture()
        wb.public_marginals("energy shock", None, ["Households"], fn)
        for w in ("urban", "rural", "income quintile", "age band"):
            assert w in seen["sys"]

    def test_region_is_no_longer_the_suggested_dimension(self):
        # It was first in the example list, which is what invited the divisions.
        fn, seen = _capture()
        wb.public_marginals("energy shock", ["Regional (Generic)"],
                            ["Households"], fn)
        assert "e.g. region /" not in seen["sys"]

    def test_the_placeholder_is_not_passed_off_as_a_country(self):
        fn, seen = _capture()
        wb.public_marginals("energy shock", ["Regional (Generic)"],
                            ["Households"], fn)
        assert "Regional (Generic)" not in seen["user"]
        assert "names no specific country" in seen["user"]


class TestRealCountryKeepsItsRegions:
    @pytest.mark.parametrize("country", ["Germany", "China", "United Kingdom"])
    def test_a_real_place_still_gets_its_own_geography(self, country):
        fn, seen = _capture()
        wb.public_marginals("pension reform", [country], ["Households"], fn)
        assert "MUST NOT" not in seen["sys"]
        assert "Fit the REAL population of this country" in seen["sys"]
        assert country.split()[-1] in seen["user"]

    def test_a_multi_country_topic_is_treated_as_unlocated(self):
        # No single population describes it, so no single country's map either.
        fn, seen = _capture()
        wb.public_marginals("trade war", ["United States", "China"],
                            ["Households"], fn)
        assert "MUST NOT use any country's administrative geography" in seen["sys"]

    def test_output_parsing_is_unchanged(self):
        fn, _ = _capture({"income": {"low": 0.6, "high": 0.4}})
        out = wb.public_marginals("t", ["Germany"], ["Households"], fn)
        assert out == {"income": {"low": 0.6, "high": 0.4}}


class TestWorldPromptCouplesCountryToInstitutions:
    """The root cause: the prompt told the model to name real institutions and,
    separately, to state the countries — with nothing tying the two together."""

    def test_the_coupling_rule_exists(self):
        assert "'countries' must AGREE with the institutions" in wb._WORLD_SYS

    def test_it_names_the_bodies_that_commit_a_country(self):
        for w in ("Financial Conduct Authority", "Bundesbank", "Federal Reserve"):
            assert w in wb._WORLD_SYS

    def test_it_covers_the_regional_wording_that_triggered_this(self):
        assert "regional" in wb._WORLD_SYS

    def test_staying_generic_is_still_allowed_but_must_be_consistent(self):
        # The rule must not force a country onto a genuinely generic world —
        # that would manufacture the very mismatch it exists to prevent.
        assert "the institutions must be generic too" in wb._WORLD_SYS

    def test_the_original_real_institutions_rule_survives(self):
        assert "Name REAL institutions/organizations where they exist" in wb._WORLD_SYS
