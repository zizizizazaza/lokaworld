"""Persistence round-trip tests for population_store (Phase 1)."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "services"))
import population_store as store  # noqa: E402
import population_builder as pb   # noqa: E402
import survey_engine as se        # noqa: E402
import population_models as pm    # noqa: E402


MARGINALS = {"age": {"18-24": 0.5, "65+": 0.5}, "gender": {"male": 0.5, "female": 0.5}}


def test_population_roundtrip(tmp_path):
    personas, report = pb.build_population(MARGINALS, 100, geo_id="US-CA",
                                           population_id="ca", rng_seed=3)
    store.save_population("ca", personas, report, marginals=MARGINALS,
                          meta={"region": "California"}, base=tmp_path)

    loaded, manifest = store.load_population("ca", base=tmp_path)
    assert len(loaded) == 100
    assert manifest["size"] == 100 and manifest["geo_ids"] == ["US-CA"]
    assert manifest["region"] == "California"
    # exact round-trip of persona payloads
    assert [p.model_dump() for p in loaded] == [p.model_dump() for p in personas]
    # calibration + marginals files written
    d = store.population_dir("ca", base=tmp_path)
    assert (d / "calibration.json").is_file()
    assert (d / "marginals.yaml").is_file()


def test_list_populations(tmp_path):
    p1, _ = pb.build_population(MARGINALS, 10, population_id="p1", rng_seed=1)
    p2, _ = pb.build_population(MARGINALS, 20, population_id="p2", rng_seed=2)
    store.save_population("p1", p1, base=tmp_path)
    store.save_population("p2", p2, base=tmp_path)
    listed = store.list_populations(base=tmp_path)
    assert {m["population_id"] for m in listed} == {"p1", "p2"}
    assert {m["size"] for m in listed} == {10, 20}


def test_survey_roundtrip(tmp_path):
    responses = [
        se.SurveyResponse(persona_id="a", weight=1.2, geo_id="CA", condition="c1",
                          answers=[se.Answer(qid="q1", choice="A党", reason="r")]),
        se.SurveyResponse(persona_id="b", weight=0.8, condition="c2",
                          answers=[se.Answer(qid="q1", choice="B党")]),
    ]
    store.save_survey("s1", responses, meta={"population_id": "ca"}, base=tmp_path)
    loaded = store.load_survey_responses("s1", base=tmp_path)
    assert [r.model_dump() for r in loaded] == [r.model_dump() for r in responses]


def test_missing_raises(tmp_path):
    import pytest
    with pytest.raises(FileNotFoundError):
        store.load_population("nope", base=tmp_path)
