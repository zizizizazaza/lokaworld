"""A country's institutions must be named the way that country names them.

The complaint: a report about a foreign region calling its health regulator
something no local would recognise — institutions named from a generic
"Ministry of X" template rather than the real body. Shipped examples:

  * the UNITED STATES with a "Ministry of Finance" and a "Ministry of Energy"
    (Department of the Treasury, Department of Energy)
  * the PHILIPPINES with a "Ministry of Finance" (Department of Finance, DOF)
  * BRAZIL with a "National Statistics Office" (IBGE)
  * CHINA with a "Central Bank" (People's Bank of China)

Precision matters more than recall here: a false positive costs an extra
world-build call, so the checks only fire where the name is definitely wrong.
Brazil and China really do use ministries, and a placeholder setting really
should have generic institutions.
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

from app.services.world_builder import generic_institution_names as check  # noqa: E402


def world(countries, *names):
    return {"countries": list(countries),
            "nodes": [{"name": n, "kind": "institution"} for n in names]}


class TestCatchesRealDefects:
    def test_us_has_no_ministries(self):
        bad = check(world(["United States"], "Ministry of Finance",
                          "Ministry of Energy", "Federal Reserve"))
        assert set(bad) == {"Ministry of Finance", "Ministry of Energy"}

    def test_philippines_uses_departments(self):
        bad = check(world(["Philippines"], "Ministry of Finance",
                          "Bangko Sentral ng Pilipinas"))
        assert bad == ["Ministry of Finance"]

    def test_a_central_bank_always_has_a_real_name(self):
        assert check(world(["China"], "Central Bank")) == ["Central Bank"]
        assert check(world(["Brazil"], "National Statistics Office")) \
            == ["National Statistics Office"]


class TestDoesNotOverFire:
    def test_ministries_are_correct_in_most_of_the_world(self):
        # Brazil, China, Vietnam and the UAE all really do have ministries.
        assert check(world(["Brazil"], "Ministry of Finance",
                           "Ministry of Tourism")) == []
        assert check(world(["Vietnam"], "Ministry of Industry and Trade (MOIT)",
                           "Ministry of Finance")) == []
        assert check(world(["United Arab Emirates"],
                           "Ministry of Health and Prevention")) == []

    def test_placeholder_settings_should_be_generic(self):
        # "Country A" is not a place; generic institutions are the right answer
        # and flagging them would send every hypothetical world into a retry.
        for label in ("Country A", "Host Country", "Major Economy",
                      "Regional (Generic)", "Emerging Market A"):
            assert check(world([label], "Ministry of Finance",
                               "Central Bank")) == [], label

    def test_multi_country_topics_keep_collective_names(self):
        # "ASEAN-5 Finance Ministries" is the correct way to name a group.
        assert check(world(["United States", "Indonesia", "Thailand"],
                           "ASEAN-5 Finance Ministries")) == []

    def test_no_country_means_nothing_to_be_inconsistent_with(self):
        assert check(world([], "Ministry of Finance", "Central Bank")) == []

    def test_real_bodies_pass(self):
        assert check(world(["United States"], "Centers for Medicare & Medicaid "
                           "Services", "Congressional Budget Office")) == []

    def test_degenerate_input(self):
        assert check(None) == []
        assert check({}) == []
        assert check({"countries": ["United States"], "nodes": []}) == []

    def test_non_institution_nodes_are_ignored(self):
        w = {"countries": ["United States"],
             "nodes": [{"name": "Ministry of Finance", "kind": "group"},
                       {"name": "Households", "kind": "public"}]}
        assert check(w) == []
