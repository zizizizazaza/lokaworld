"""Reports name the survey, not its internal id, and never its vintage twice.

`source_id` is an internal key that encodes the vintage and, for the UN layer,
the country as well — "un_wpp_2024:ARE". Handing that to the model, alongside a
directive asking for "source and vintage", produced this in a shipped report:

    drawn from UN WPP 2024 UAE data (2024 vintage, persons aged 20+)

The year appears twice and a country code has been turned into prose. The
vintage is still carried in `reference_year` and in the fact sheet for anyone
who needs it; it is the sentence that stops at the survey's name.
"""

import re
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
from app.services.population_stats import (  # noqa: E402
    PROVENANCE_DIRECTIVE,
    render_markdown,
)


class TestSourceLabel:
    @pytest.mark.parametrize("source_id,expected", [
        ("un_wpp_2024:ARE", "UN WPP"),
        ("un_wpp_2024:euro_area", "UN WPP"),
        ("un_wpp_2024", "UN WPP"),
        ("us_pums_2023_1yr", "US PUMS"),
        ("us_gss_2018_2024", "US GSS"),
        ("worldbank_wdi", "World Bank WDI"),
    ])
    def test_known_sources(self, source_id, expected):
        assert pp.source_label(source_id) == expected

    @pytest.mark.parametrize("source_id", [None, "", "   "])
    def test_nothing_to_label(self, source_id):
        assert pp.source_label(source_id) in (None, "")

    def test_an_unknown_source_still_reads_sensibly(self):
        # A source added to the pack tomorrow must not need a table entry.
        label = pp.source_label("statcan_lfs_2025_v2:CAN")
        assert "2025" not in label and "v2" not in label and "CAN" not in label

    @pytest.mark.parametrize("source_id", [
        "un_wpp_2024:ARE", "us_pums_2023_1yr", "us_gss_2018_2024",
        "statcan_lfs_2025_v2:CAN",
    ])
    def test_no_label_carries_a_year_or_country_code(self, source_id):
        import re
        label = pp.source_label(source_id)
        assert not re.search(r"\d{4}", label), f"{label} still has a vintage"
        assert ":" not in label


class TestDescribeExposesIt:
    @pytest.mark.parametrize("country,label", [
        (["United States"], "US PUMS"),
        (["United Arab Emirates"], "UN WPP"),
        (["Germany"], "UN WPP"),
        (["Euro Area"], "UN WPP"),
    ])
    def test_the_label_is_on_the_record(self, country, label):
        assert pp.describe(pp.resolve(country))["source_label"] == label

    def test_the_vintage_is_still_carried(self):
        # Dropped from prose, not from the data. Asserted as a shape rather
        # than one literal id: the pool was rebuilt from the 1-year file to the
        # 5-year one, and pinning the exact release turned a real regression
        # test into a rebuild alarm.
        d = pp.describe(pp.resolve(["United States"]))
        assert d["reference_year"] == 2023
        assert re.fullmatch(r"us_pums_\d{4}_\dyr", d["source_id"]), d["source_id"]

    def test_an_unanchored_run_has_no_label(self):
        assert "source_label" not in pp.describe(None)


def _summary(prov, n=18):
    return {"anchored_agents": n, "provenance": prov, "groups": [],
            "dimensions": {}}


class TestTheBasisLine:
    def test_it_names_the_survey(self):
        md = render_markdown(_summary({
            "anchored": True, "records": 16, "source_id": "un_wpp_2024:ARE",
            "source_label": "UN WPP", "reference_year": 2024,
            "scope": "persons aged 20+"}))
        assert "UN WPP" in md

    # ":" is deliberately absent: it appears in the "**Basis**:" heading, which
    # is markdown, not a leaked identifier.
    @pytest.mark.parametrize("bad", ["un_wpp_2024", "2024", "ARE", ":ARE"])
    def test_it_leaks_no_identifier_or_vintage(self, bad):
        md = render_markdown(_summary({
            "anchored": True, "records": 16, "source_id": "un_wpp_2024:ARE",
            "source_label": "UN WPP", "reference_year": 2024,
            "scope": "persons aged 20+"}))
        assert bad not in md

    def test_an_old_record_without_the_label_is_still_cleaned(self):
        # Provenance written before source_label existed is still on disk and
        # still gets re-rendered.
        md = render_markdown(_summary({
            "anchored": True, "records": 16, "source_id": "us_pums_2023_1yr",
            "reference_year": 2023, "scope": "persons aged 18+"}))
        assert "US PUMS" in md
        assert "us_pums_2023_1yr" not in md and "2023" not in md

    def test_it_tells_the_model_not_to_re_add_the_year(self):
        md = render_markdown(_summary({
            "anchored": True, "records": 16, "source_id": "un_wpp_2024:ARE",
            "source_label": "UN WPP", "reference_year": 2024,
            "scope": "persons aged 20+"}))
        assert "do NOT append a year" in md

    def test_an_unanchored_run_is_unchanged(self):
        md = render_markdown(_summary({
            "anchored": False, "source": "LLM_ESTIMATED"}))
        assert "NO statistical source" in md


class TestTheDirective:
    def test_it_no_longer_asks_for_a_vintage(self):
        assert "vintage above" not in PROVENANCE_DIRECTIVE

    def test_it_forbids_appending_one(self):
        assert "Do NOT add a year" in PROVENANCE_DIRECTIVE

    def test_it_still_requires_the_three_facts(self):
        for must in ("where the simulated public came from",
                     "how many people were simulated",
                     "directional only"):
            assert must in PROVENANCE_DIRECTIVE
