"""A named bloc is one well-defined population, so it gets real UN data.

The world model reaches for blocs deliberately. Asked to build a world for "a
sudden 30% spike in REGIONAL energy prices … across the region", it answered
["Euro Area"] and populated it with the ECB, Eurostat and the European
Commission — a coherent reading of a country-less prompt. Tier A and Tier B
both missed, because "Euro Area" has no ISO3, so a topic with a perfectly
well-defined 281-million-adult population fell back to LLM_ESTIMATED with zero
observed dimensions.

Membership is a hardcoded table, unlike the institution -> country inference
next door, and the difference is deliberate. Institution names are an open set
the world model invents fresh every run, so a table misses exactly the cases it
was added for. Bloc membership is closed, factual and slow-moving, and it has
to be exactly right: a wrong member silently corrupts the aggregate, and asking
a model whether Croatia is in the euro area (it is, since 2023) invites a
confident wrong answer nothing downstream would catch.
"""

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

EURO20 = ("AUT", "BEL", "HRV", "CYP", "EST", "FIN", "FRA", "DEU", "GRC", "IRL",
          "ITA", "LVA", "LTU", "LUX", "MLT", "NLD", "PRT", "SVK", "SVN", "ESP")


def _weight(pool):
    return sum(r["w"] for r in (pool or {}).get("records") or [])


class TestTheShippedCase:
    def test_euro_area_now_anchors(self):
        # What the world model actually answered on the country-less run.
        d = pp.describe(pp.resolve(["Euro Area"]))
        assert d["anchored"] is True
        assert d["observed_dimensions"] == ["age", "sex"]

    def test_the_other_spelling_reaches_the_same_pool(self):
        # Two runs of the same topic answered "Euro Area" and "Eurozone".
        a = pp.describe(pp.resolve(["Euro Area"]))
        b = pp.describe(pp.resolve(["Eurozone"]))
        assert a["source_id"] == b["source_id"]
        assert a["adults_represented"] == b["adults_represented"]

    @pytest.mark.parametrize("name", [
        "Euro Area", "euro area", "EUROZONE", "euro zone", "EMU",
        "European Union", "EU", "eu27", "ASEAN", "Nordic countries",
        "Scandinavia", "GCC", "Gulf Cooperation Council", "Mercosur",
    ])
    def test_the_names_a_model_would_write(self, name):
        assert pp.resolve([name]) is not None, name


class TestAggregationIsExact:
    def test_the_bloc_equals_the_sum_of_its_members(self):
        manual = sum(_weight(pp._structural_pool(iso)) for iso in EURO20)
        assert _weight(pp.resolve(["Euro Area"])) == pytest.approx(manual)

    def test_members_are_weighted_by_their_real_size(self):
        # Summing counts, not averaging shares — otherwise Malta and Germany
        # would carry equal weight and describe a country that doesn't exist.
        de = _weight(pp._structural_pool("DEU"))
        mt = _weight(pp._structural_pool("MLT"))
        assert de / mt > 100

    def test_the_eu_is_larger_than_the_euro_area(self):
        # 27 members vs 20, and the 7 extra must actually be in there.
        eu = pp.describe(pp.resolve(["European Union"]))
        ea = pp.describe(pp.resolve(["Euro Area"]))
        assert eu["member_count"] == 27 and ea["member_count"] == 20
        assert eu["adults_represented"] > ea["adults_represented"]

    def test_croatia_is_in_the_euro_area(self):
        # Joined 2023-01-01 — the exact fact a model would get wrong.
        assert "HRV" in pp.describe(pp.resolve(["Euro Area"]))["bloc_members"]

    def test_non_members_are_excluded(self):
        ea = pp.describe(pp.resolve(["Euro Area"]))["bloc_members"]
        for iso in ("GBR", "CHE", "NOR", "POL", "SWE", "DNK", "USA"):
            assert iso not in ea, f"{iso} is not in the euro area"

    def test_the_uk_is_not_in_the_eu(self):
        assert "GBR" not in pp.describe(pp.resolve(["EU"]))["bloc_members"]


class TestProvenanceSaysItIsAnAggregate:
    def test_the_member_count_is_reported(self):
        d = pp.describe(pp.resolve(["ASEAN"]))
        assert d["member_count"] == 10
        assert len(d["bloc_members"]) == 10

    def test_the_note_forbids_reading_it_as_one_member(self):
        # The pool is observed data, which is exactly why this matters: nothing
        # else stops "Germans are older" being read out of a bloc aggregate.
        note = pp.describe(pp.resolve(["Euro Area"]))["note"]
        assert "bloc as a whole" in note
        assert "individual member state" in note

    def test_the_note_still_limits_the_estimated_dimensions(self):
        note = pp.describe(pp.resolve(["Euro Area"]))["note"]
        assert "not" in note and "statistically sourced" in note

    def test_the_scope_states_the_coverage(self):
        scope = pp.describe(pp.resolve(["Euro Area"]))["scope"]
        assert "20 of 20 member states" in scope

    def test_a_single_country_carries_no_bloc_fields(self):
        d = pp.describe(pp.resolve(["Germany"]))
        assert "bloc_members" not in d
        assert "individual member state" not in d["note"]


class TestBlocsDoNotWidenWhatResolves:
    @pytest.mark.parametrize("countries", [
        ["United States", "China"],      # two places, deliberate fallback
        ["Regional (Generic)"],          # placeholder
        ["Global"],                      # not a place
        ["Wakanda Union"],               # invented
        [],
        None,
    ])
    def test_still_none(self, countries):
        assert pp.resolve(countries) is None

    @pytest.mark.parametrize("country,tier", [
        ("United States", "deep"),
        ("China", "structural"),
        ("Germany", "structural"),
        ("United Kingdom", "structural"),
    ])
    def test_single_countries_are_unaffected(self, country, tier):
        assert pp.describe(pp.resolve([country]))["tier"] == tier

    def test_a_country_is_not_shadowed_by_a_bloc_name(self):
        # "European Union" must not half-match some country, and vice versa.
        assert pp.describe(pp.resolve(["Germany"]))["source_id"] \
            == "un_wpp_2024:DEU"


class TestBlocsAreLocatable:
    def test_a_bloc_counts_as_a_real_place(self):
        # So the marginals prompt may use its regions instead of being pushed
        # to country-neutral strata.
        assert pp.locatable_country(["Euro Area"]) == "Euro Area"
        assert pp.locatable_country(["ASEAN"]) == "ASEAN"

    def test_a_placeholder_still_is_not(self):
        assert pp.locatable_country(["Regional (Generic)"]) is None
