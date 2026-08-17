"""Whose population is simulated is decided by the public nodes, not `countries`.

`countries` answers "which countries does this system involve". The pool has to
answer "whose population is being simulated". They diverge whenever a foreign
actor drives a domestic effect, which is most of macro.

Shipped: "The Fed cuts its policy rate by 50bp in September. Trace the six-month
impact on ASEAN-5 equities, currencies, and cross-border capital flows." The
world listed six countries — the US plus the five — so resolve() saw a
multi-country topic and correctly refused to pick one. But the world contained
exactly one public node, "ASEAN-5 Households". The US was in the list because
the Fed is the shock, not because Americans were being simulated. A perfectly
well-defined 349-million-adult population fell back to LLM_ESTIMATED.

Adding ASEAN-5 also exposed a latent bug in the alias index: _norm strips
digits, so "ASEAN-5" collapsed onto "ASEAN" and the later key overwrote the
earlier one. Adding ASEAN-5 broke ASEAN until _norm_bloc existed.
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


class TestTheShippedCase:
    def test_the_public_node_names_its_own_scope(self):
        assert pp.scope_from_labels(["ASEAN-5 Households"]) == "ASEAN-5"

    def test_the_countries_list_still_refuses_to_pick_one(self):
        # Unchanged, and correct: six countries have no single population.
        assert pp.resolve(["United States", "Indonesia", "Malaysia",
                           "Philippines", "Singapore", "Thailand"]) is None

    def test_the_scope_buys_real_data(self):
        d = pp.describe(pp.resolve([pp.scope_from_labels(["ASEAN-5 Households"])]))
        assert d["anchored"] is True
        assert d["observed_dimensions"] == ["age", "sex"]
        assert d["member_count"] == 5
        assert d["adults_represented"] > 300_000_000


class TestDigitsSurviveNormalisation:
    """_norm eats digits, which silently merged two different populations."""

    def test_asean_and_asean_5_are_different_pools(self):
        ten = pp.describe(pp.resolve(["ASEAN"]))
        five = pp.describe(pp.resolve(["ASEAN-5"]))
        assert ten["member_count"] == 10
        assert five["member_count"] == 5
        assert ten["adults_represented"] != five["adults_represented"]

    def test_asean_still_resolves_to_all_ten(self):
        # The regression that adding ASEAN-5 caused.
        assert pp.describe(pp.resolve(["ASEAN"]))["member_count"] == 10

    @pytest.mark.parametrize("name", ["ASEAN-5", "asean 5", "ASEAN5", "asean-5"])
    def test_the_spellings_a_model_would_write(self, name):
        assert pp.describe(pp.resolve([name]))["member_count"] == 5

    def test_asean_5_members_are_the_imf_five(self):
        m = set(pp.describe(pp.resolve(["ASEAN-5"]))["bloc_members"])
        assert m == {"IDN", "MYS", "PHL", "SGP", "THA"}

    def test_eu27_is_not_confused_with_a_country(self):
        assert pp.describe(pp.resolve(["EU27"]))["member_count"] == 27


class TestScopeReading:
    @pytest.mark.parametrize("labels,expected", [
        (["ASEAN-5 Households"], "ASEAN-5"),
        (["ASEAN Households"], "ASEAN"),
        (["Euro Area consumers"], "Euro Area"),
        (["Households in Germany"], "Germany"),
        (["Nordic households"], "Nordic countries"),
        (["ASEAN-5 Households", "ASEAN-5 Workers"], "ASEAN-5"),
    ])
    def test_a_place_inside_a_label_is_found(self, labels, expected):
        assert pp.scope_from_labels(labels) == expected

    def test_the_us_abbreviation_resolves_to_the_pack_key(self):
        assert pp.scope_from_labels(["U.S. Households"]) == "us"

    @pytest.mark.parametrize("labels", [
        ["Households"],
        ["The general public"],
        ["Business owners"],          # "us" must not fire inside "Business"
        ["Retail investors"],
        [],
        None,
        [""],
        [None],
    ])
    def test_a_generic_label_names_no_place(self, labels):
        assert pp.scope_from_labels(labels) is None

    def test_two_different_places_is_ambiguous(self):
        assert pp.scope_from_labels(["US Households", "Euro Area consumers"]) is None

    def test_one_named_and_one_unnamed_is_ambiguous(self):
        # "Chinese" is a demonym, absent from the index — so silence there is
        # not evidence, and anchoring the whole public to the US would be the
        # exact misrepresentation the multi-country fallback prevents.
        assert pp.scope_from_labels(["US Households", "Chinese Households"]) is None

    def test_longest_alias_wins(self):
        # "asean 5" must beat "asean" on the same text.
        assert pp.scope_from_labels(["ASEAN-5 Households"]) != "ASEAN"


class TestTheWiring:
    SRC = (Path(__file__).resolve().parents[1]
           / "app" / "services" / "workflow_nodes.py")

    def test_public_nodes_are_collected(self):
        src = self.SRC.read_text(encoding="utf-8")
        assert 'n.get("kind") == "public"' in src

    def test_the_scope_is_consulted_before_countries(self):
        # Matched loosely: resolve() has gained arguments before and will
        # again, and this test is about ORDER, not about a call signature.
        import re as _re
        src = self.SRC.read_text(encoding="utf-8")
        i = src.index("population_pack.scope_from_labels(_pub)")
        m = _re.search(r'population_pack\.resolve\(\s*world\.get\("countries"\)',
                       src)
        assert m, "no resolve() on world countries found"
        assert i < m.start(), "countries must not win over the public nodes"

    def test_the_countries_path_is_still_the_fallback(self):
        src = self.SRC.read_text(encoding="utf-8")
        assert 'if not _pool:\n            _pool = population_pack.resolve(' in src

    def test_the_scope_is_recorded_for_audit(self):
        src = self.SRC.read_text(encoding="utf-8")
        assert 'world["population_scope"]' in src
        assert 'world["population_scope_from"]' in src
