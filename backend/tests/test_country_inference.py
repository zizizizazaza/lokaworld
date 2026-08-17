"""Read the country back off the institutions when the label doesn't name one.

The world model answers `countries` and builds `nodes` in the same call, and
they can disagree. A shipped run on "a 30% spike in REGIONAL energy prices …
across the region" answered ["Regional (Generic)"] — a fair reading of a
country-less prompt — then filled the world with the Financial Conduct
Authority, the Competition and Markets Authority and a National Statistics
Office. Those are British bodies. The label said nowhere; the world said
Britain.

The cost was the entire population layer: "Regional (Generic)" matches no alias
and yields no ISO3, so resolve() returned None, all 36 public agents were built
from LLM_ESTIMATED demographics with zero observed dimensions, and UN WPP data
for GBR sat in the pack unused.

A lookup table of institution → country is the wrong shape here: it only knows
the bodies someone already entered, while the world model invents new ones every
run. So the inference is a model call, and its answer is validated by resolve()
— a wrong or invented country simply fails to resolve and the run stays
estimated, exactly where it would have landed anyway.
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
from app.services.world_builder import (  # noqa: E402
    infer_country_from_institutions as infer,
)

# The institutions from the shipped run, verbatim.
SHIPPED = [
    "Ministry of Energy", "Central Bank", "Ministry of Finance",
    "National Statistics Office", "Competition and Markets Authority",
    "Ministry of Industry and Trade", "Energy Regulatory Commission",
    "Ministry of Economic Affairs", "Financial Conduct Authority",
    "Regional Development Bank",
]


def _nodes(names, kind="institution"):
    return [{"id": f"n{i}", "name": n, "kind": kind}
            for i, n in enumerate(names)]


def _fake(answer, capture=None):
    """A complete_fn returning `answer` as the model's country field."""
    def fn(sys_p, user_p):
        if capture is not None:
            capture.append((sys_p, user_p))
        return json.dumps({"country": answer})
    return fn


class TestTheShippedCase:
    def test_british_bodies_yield_the_uk(self):
        assert infer(_nodes(SHIPPED), _fake("United Kingdom")) == "United Kingdom"

    def test_the_uk_resolves_to_a_real_pool(self):
        # The whole point: the inferred name has to buy actual data.
        pool = pp.resolve(["United Kingdom"])
        assert pool is not None
        d = pp.describe(pool)
        assert d["anchored"] is True
        assert d["tier"] == "structural"
        assert d["observed_dimensions"] == ["age", "sex"]

    def test_the_stated_label_buys_nothing(self):
        # What actually shipped.
        assert pp.resolve(["Regional (Generic)"]) is None
        assert pp.describe(None)["source"] == "LLM_ESTIMATED"
        assert pp.describe(None)["observed_dimensions"] == []

    def test_only_institution_names_are_sent(self):
        cap = []
        infer(_nodes(SHIPPED) + _nodes(["Households"], kind="public"),
              _fake("United Kingdom", cap))
        _, user_p = cap[0]
        assert "Financial Conduct Authority" in user_p
        assert "Households" not in user_p


class TestNullIsTheSafeAnswer:
    def test_a_null_answer_infers_nothing(self):
        assert infer(_nodes(SHIPPED), _fake(None)) is None

    @pytest.mark.parametrize("word", ["null", "none", "N/A", "unknown",
                                      "generic", "Regional", "various",
                                      "multiple", ""])
    def test_non_country_words_are_refused(self, word):
        # A model ignoring the null instruction reaches for a word already in
        # the prompt rather than for a country.
        assert infer(_nodes(SHIPPED), _fake(word)) is None

    def test_the_prompt_says_null_is_expected(self):
        cap = []
        infer(_nodes(SHIPPED), _fake(None, cap))
        sys_p, _ = cap[0]
        assert "null" in sys_p.lower()
        assert "generic" in sys_p.lower()

    def test_an_invented_country_stays_estimated(self):
        # Validation lives downstream: infer() may return anything, resolve()
        # decides whether it buys data.
        guess = infer(_nodes(SHIPPED), _fake("Wakanda"))
        assert guess == "Wakanda"
        assert pp.resolve([guess]) is None


class TestNoInstitutionsNoCall:
    def test_no_nodes(self):
        assert infer(None, _fake("United Kingdom")) is None
        assert infer([], _fake("United Kingdom")) is None

    def test_only_public_and_group_nodes(self):
        nodes = _nodes(["Households"], kind="public") + \
            _nodes(["Energy Traders"], kind="group")
        assert infer(nodes, _fake("United Kingdom")) is None

    def test_the_model_is_not_called_without_institutions(self):
        cap = []
        infer(_nodes(["Households"], kind="public"), _fake("UK", cap))
        assert cap == []

    def test_nameless_nodes_are_skipped(self):
        assert infer([{"id": "a", "kind": "institution", "name": "  "},
                      {"id": "b", "kind": "institution"}],
                     _fake("United Kingdom")) is None


class TestMalformedModelOutput:
    @pytest.mark.parametrize("raw", ["", "not json", "{", "null", "[]",
                                     '{"countries": "UK"}', '{"country": 42}'])
    def test_garbage_infers_nothing(self, raw):
        assert infer(_nodes(SHIPPED), lambda s, u: raw) is None

    def test_prose_around_the_json_still_parses(self):
        assert infer(_nodes(SHIPPED),
                     lambda s, u: 'Sure!\n{"country": "United Kingdom"}\nDone.'
                     ) == "United Kingdom"

    def test_a_raising_model_infers_nothing(self):
        def boom(s, u):
            raise RuntimeError("api down")
        assert infer(_nodes(SHIPPED), boom) is None

    def test_no_complete_fn_available(self):
        assert infer(_nodes(SHIPPED), None) in (None, )


class TestTheGate:
    """Inference runs only when nothing usable was named — never to overturn a
    deliberate multi-country fallback."""

    def test_nothing_named(self):
        assert pp.country_count([]) == 0
        assert pp.country_count(None) == 0

    def test_a_placeholder_counts_as_one_unusable_name(self):
        assert pp.country_count(["Regional (Generic)"]) == 1

    def test_global_is_not_a_country(self):
        assert pp.country_count(["Global"]) == 0
        assert pp.country_count(["worldwide", "international"]) == 0

    def test_one_real_country(self):
        assert pp.country_count(["United Kingdom"]) == 1

    def test_aliases_of_one_country_collapse(self):
        assert pp.country_count(["US", "United States"]) == 1

    def test_two_countries_block_inference(self):
        # A US+China topic has no single population; resolve() returns None on
        # purpose and the gate must leave that alone.
        assert pp.country_count(["United States", "China"]) == 2
        assert pp.resolve(["United States", "China"]) is None


class TestTheWiringExists:
    """The tests above exercise the pieces; this asserts they are connected.
    Without it, deleting the call site leaves a green suite."""

    SRC = (Path(__file__).resolve().parents[1]
           / "app" / "services" / "workflow_nodes.py")

    def test_the_call_site_is_present(self):
        src = self.SRC.read_text(encoding="utf-8")
        assert "world_builder.infer_country_from_institutions(" in src

    def test_it_is_gated_on_the_country_count(self):
        src = self.SRC.read_text(encoding="utf-8")
        assert "population_pack.country_count(" in src

    def test_it_runs_only_after_resolve_fails(self):
        src = self.SRC.read_text(encoding="utf-8")
        assert "if not _pool and population_pack.country_count(" in src

    def test_the_inference_is_recorded_for_audit(self):
        src = self.SRC.read_text(encoding="utf-8")
        assert 'world["countries_stated"]' in src
        assert 'world["country_inferred_from"]' in src
