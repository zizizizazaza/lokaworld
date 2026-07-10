"""API test: multi-geo build → survey → results roll up via stored GeoScope."""

import importlib.util
import os
import sys

_SERVICES = os.path.join(os.path.dirname(__file__), "..", "app", "services")
_API = os.path.join(os.path.dirname(__file__), "..", "app", "api")
sys.path.insert(0, _SERVICES)


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


population_api = _load(os.path.join(_API, "population.py"), "population_api")
survey_api = _load(os.path.join(_API, "survey.py"), "survey_api")

from flask import Flask  # noqa: E402

GEO = {"root_level": "country", "rollup": "electoral", "units": [
    {"geo_id": "US", "level": "country", "name": "US"},
    {"geo_id": "CA", "level": "state", "name": "California", "parent_id": "US", "electoral_weight": 54},
    {"geo_id": "TX", "level": "state", "name": "Texas", "parent_id": "US", "electoral_weight": 40},
]}
UNIT_MARGINALS = {
    "CA": {"age": {"18-24": 0.9, "65+": 0.1}, "gender": {"male": 0.5, "female": 0.5}},
    "TX": {"age": {"18-24": 0.1, "65+": 0.9}, "gender": {"male": 0.5, "female": 0.5}},
}
QUESTIONS = [{"qid": "vote", "type": "single_choice", "text": "投给谁？", "options": ["A党", "B党"]}]


def _age_llm(system, user):
    old = ("年龄段65+" in system)
    return '{"choice": "%s"}' % ("A党" if old else "B党")   # old→A, young→B


def _client(tmp_path):
    app = Flask(__name__)
    app.config["POPULATION_BASE"] = str(tmp_path)
    app.config["SURVEY_LLM_CALL"] = _age_llm
    app.register_blueprint(population_api.population_bp, url_prefix="/api/population")
    app.register_blueprint(survey_api.survey_bp, url_prefix="/api/survey")
    return app.test_client()


def test_build_geo_then_survey_rolls_up(tmp_path):
    c = _client(tmp_path)
    # sync multi-geo build (async defaults true → force false for a deterministic test)
    r = c.post("/api/population/build-geo", json={
        "geo": GEO, "unit_marginals": UNIT_MARGINALS,
        "population_id": "g1", "default_size": 60, "async": False,
    })
    assert r.status_code == 200 and r.get_json()["data"]["units"] == 2

    run = c.post("/api/survey/run", json={"population_id": "g1", "questions": QUESTIONS})
    sid = run.get_json()["data"]["survey_id"]

    res = c.get(f"/api/survey/{sid}/results").get_json()["data"]
    roll = res["questions"]["vote"]["geo_rollup"]       # present because pop stored the GeoScope
    assert roll["per_unit"]["CA"]["winner"] == "B党"     # CA young → B党
    assert roll["per_unit"]["TX"]["winner"] == "A党"     # TX old → A党
    assert roll["headline"] == {"B党": 54, "A党": 40}
    assert roll["leader"] == "B党"


def test_deep_build_without_llm_returns_503(tmp_path):
    c = _client(tmp_path)
    r = c.post("/api/population/build", json={
        "marginals": {"age": {"18-24": 1.0}, "gender": {"female": 1.0}},
        "size": 10, "deep": True,   # no POPULATION_COMPLETE_FN, no key → 503
    })
    assert r.status_code == 503
