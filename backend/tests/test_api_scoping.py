"""Flask test-client tests for the scoping API blueprint (Phase 1.5)."""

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


scoping_api = _load(os.path.join(_API, "scoping.py"), "scoping_api")

from flask import Flask  # noqa: E402


def _analyze_gov(system, user):
    return ('{"summary":"碳税","scale":"large","domains":["财政","能源"],'
            '"suggested_angle":"government","suggested_geo_level":"country",'
            '"needs_population":true}')


def _client(**config):
    app = Flask(__name__)
    for k, v in config.items():
        app.config[k] = v
    app.register_blueprint(scoping_api.scoping_bp, url_prefix="/api/scoping")
    return app.test_client()


def test_analyze():
    c = _client(SCOPING_ANALYZE_FN=_analyze_gov)
    r = c.post("/api/scoping/analyze", json={"topic": "对某国征收碳税"})
    assert r.status_code == 200
    assert r.get_json()["data"]["suggested_angle"] == "government"


def test_analyze_requires_topic():
    c = _client()
    assert c.post("/api/scoping/analyze", json={}).status_code == 400


def test_build_government_scope_with_edits():
    c = _client()
    r = c.post("/api/scoping/build", json={
        "topic": "碳税", "angle": "government",
        "org_user_edits": {"remove": ["moj"]}, "attach_population": True,
    })
    data = r.get_json()["data"]
    assert data["angle"] == "government"
    ids = {n["node_id"] for n in data["org_tree"]["nodes"]}
    assert "mof" in ids and "moj" not in ids
    assert data["engine"] == "both" and data["attach_population"] is True


def test_build_population_scope_with_geo():
    c = _client()
    geo = {"root_level": "country", "rollup": "electoral", "units": [
        {"geo_id": "US", "level": "country", "name": "US"},
        {"geo_id": "CA", "level": "state", "name": "California", "parent_id": "US",
         "electoral_weight": 54},
    ]}
    r = c.post("/api/scoping/build", json={"topic": "大选", "angle": "population", "geo": geo})
    data = r.get_json()["data"]
    assert data["org_tree"] is None and data["engine"] == "survey"
    assert data["geo"]["rollup"] == "electoral"


def test_scope_end_to_end():
    c = _client(SCOPING_ANALYZE_FN=_analyze_gov)
    r = c.post("/api/scoping/scope", json={"topic": "对某国征收碳税"})
    data = r.get_json()["data"]
    assert data["analysis"]["scale"] == "large"
    assert data["scope"]["angle"] == "government"
    assert data["scope"]["org_tree"] is not None
