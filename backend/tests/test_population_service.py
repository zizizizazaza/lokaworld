"""Tests for population_service build jobs (deep / status / multi-geo)."""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "services"))
import population_service as psvc  # noqa: E402
import population_store as store   # noqa: E402


def _manifest(pop_id, base):
    return json.loads((store.population_dir(pop_id, base) / "manifest.json").read_text(encoding="utf-8"))


def test_build_job_completed(tmp_path):
    r = psvc.build_population_job(
        "p1", {"age": {"18-24": 1.0}, "gender": {"female": 1.0}}, 20, base=tmp_path)
    assert r["status"] == "completed" and r["size"] == 20
    personas, manifest = store.load_population("p1", base=tmp_path)
    assert len(personas) == 20 and manifest["status"] == "completed"


def test_build_job_deep_fills_narrative(tmp_path):
    def cfn(system, user):
        return '{"narrative":"我是测试小传","big_five":{"openness":0.6},"values":["家庭"]}'
    psvc.build_population_job(
        "p2", {"age": {"25-34": 1.0}, "gender": {"male": 1.0}}, 5,
        deep=True, complete_fn=cfn, base=tmp_path)
    personas, manifest = store.load_population("p2", base=tmp_path)
    assert all(p.narrative == "我是测试小传" for p in personas)
    assert all(p.psychographics.big_five["openness"] == 0.6 for p in personas)
    assert manifest["deep"] is True


def test_build_job_failure_sets_status(tmp_path):
    # non-numeric marginal makes IPF raise → job captures it as failed
    r = psvc.build_population_job("bad", {"age": {"x": "notnum"}}, 5, base=tmp_path)
    assert r["status"] == "failed" and "error" in r
    assert _manifest("bad", tmp_path)["status"] == "failed"


def test_geo_job_builds_per_leaf(tmp_path):
    geo = {"root_level": "country", "rollup": "electoral", "units": [
        {"geo_id": "US", "level": "country", "name": "US"},
        {"geo_id": "CA", "level": "state", "name": "California", "parent_id": "US", "electoral_weight": 54},
        {"geo_id": "TX", "level": "state", "name": "Texas", "parent_id": "US", "electoral_weight": 40},
    ]}
    um = {"CA": {"age": {"18-24": 1.0}, "gender": {"female": 1.0}},
          "TX": {"age": {"65+": 1.0}, "gender": {"male": 1.0}}}
    r = psvc.build_geo_population_job("g1", geo, um, default_size=10, base=tmp_path)
    assert r["status"] == "completed" and r["units"] == 2 and r["size"] == 20
    personas, manifest = store.load_population("g1", base=tmp_path)
    assert {p.geo_id for p in personas} == {"CA", "TX"}
    assert manifest["geo"]["rollup"] == "electoral"       # GeoScope persisted for roll-up
