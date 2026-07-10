"""
Flask test-client tests for the population + survey API blueprints (Phase 1).

Loads the blueprint modules by path (bypassing api/__init__, which pulls the
camel-dependent app) and mounts them on a bare Flask app with an injected mock
LLM — so the HTTP layer is verified end-to-end without keys or camel.
"""

import importlib.util
import os
import sys

import pytest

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

MARGINALS = {"age": {"18-24": 0.5, "65+": 0.5}, "gender": {"male": 0.5, "female": 0.5}}
QUESTIONS = [
    {"qid": "vote", "type": "single_choice", "text": "大选投给谁？", "options": ["A党", "B党"]},
    {"qid": "pol", "type": "likert", "text": "你支持这项政策吗？"},
]


def _mock_llm(system, user):
    if "投给谁" in user:
        return '{"choice": "A党", "reason": "x"}'
    if "支持" in user:
        return '{"value": 4, "reason": ""}'
    return '{"text": "ok", "sentiment": 0}'


def _client(tmp_path, with_llm=True):
    app = Flask(__name__)
    app.config["POPULATION_BASE"] = str(tmp_path)
    if with_llm:
        app.config["SURVEY_LLM_CALL"] = _mock_llm
    app.register_blueprint(population_api.population_bp, url_prefix="/api/population")
    app.register_blueprint(survey_api.survey_bp, url_prefix="/api/survey")
    return app.test_client()


# ── population API ────────────────────────────────────────────

def test_build_get_personas_list(tmp_path):
    c = _client(tmp_path)
    r = c.post("/api/population/build",
               json={"marginals": MARGINALS, "size": 200, "geo_id": "US-CA",
                     "population_id": "ca", "region": "California"})
    assert r.status_code == 200 and r.get_json()["success"]
    assert r.get_json()["data"]["manifest"]["size"] == 200

    g = c.get("/api/population/ca").get_json()
    assert g["success"] and g["data"]["manifest"]["geo_ids"] == ["US-CA"]

    p = c.get("/api/population/ca/personas?limit=5").get_json()
    assert p["data"]["total"] == 200 and len(p["data"]["personas"]) == 5

    lst = c.get("/api/population/list").get_json()
    assert any(m["population_id"] == "ca" for m in lst["data"])


def test_build_requires_marginals(tmp_path):
    c = _client(tmp_path)
    r = c.post("/api/population/build", json={"size": 10})
    assert r.status_code == 400


def test_get_missing_population_404(tmp_path):
    c = _client(tmp_path)
    assert c.get("/api/population/nope").status_code == 404


# ── survey API ────────────────────────────────────────────────

def test_survey_run_results_responses(tmp_path):
    c = _client(tmp_path)
    c.post("/api/population/build",
           json={"marginals": MARGINALS, "size": 100, "population_id": "ca"})

    run = c.post("/api/survey/run",
                 json={"population_id": "ca", "questions": QUESTIONS, "survey_id": "sv1"})
    assert run.status_code == 200 and run.get_json()["data"]["n_responses"] == 100

    res = c.get("/api/survey/sv1/results").get_json()
    dist = res["data"]["questions"]["vote"]["distribution"]
    assert dist["A党"] == 1.0                     # mock always votes A党
    assert res["data"]["questions"]["pol"]["mean"] == 4.0

    resp = c.get("/api/survey/sv1/responses?limit=3").get_json()
    assert resp["data"]["total"] == 100 and len(resp["data"]["responses"]) == 3


def test_survey_missing_population_404(tmp_path):
    c = _client(tmp_path)
    r = c.post("/api/survey/run", json={"population_id": "ghost", "questions": QUESTIONS})
    assert r.status_code == 404


def test_survey_no_llm_returns_503(tmp_path):
    c = _client(tmp_path, with_llm=False)   # no SURVEY_LLM_CALL, no LLMPool available
    c.post("/api/population/build", json={"marginals": MARGINALS, "size": 10, "population_id": "ca"})
    r = c.post("/api/survey/run", json={"population_id": "ca", "questions": QUESTIONS})
    assert r.status_code == 503
