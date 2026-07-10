"""Flask test-client tests for the org-panel API."""

import importlib.util
import os
import sys

_SERVICES = os.path.join(os.path.dirname(__file__), "..", "app", "services")
_API = os.path.join(os.path.dirname(__file__), "..", "app", "api")
sys.path.insert(0, _SERVICES)


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


panel_api = _load(os.path.join(_API, "panel.py"), "panel_api")

from flask import Flask  # noqa: E402


def _mock(system, user):
    if "各部门分析" in user:                       # synthesis
        return ('{"cross_cutting":"权衡","headline":{"summary":"积极","net_assessment":"positive",'
                '"confidence":0.7},"prediction":{"direction":"positive","confidence":0.7,"rationale":"r"}}')
    if "下级结论" in user:                          # org-sim head synthesis
        return '{"stance":"支持","rationale":"综合支持","confidence":0.6}'
    if "数组" in user:                             # org-sim staff generation
        return ('[{"role":"处长","narrative":"甲"},{"role":"科员","narrative":"乙"},'
                '{"role":"顾问","narrative":"丙"}]')
    if "你的立场是" in user:                        # org-sim stance survey
        return '{"choice":"支持","reason":"r"}'
    return ('{"perspective":"立场","impacts":[{"aspect":"经济","direction":"正","magnitude":"高",'
            '"rationale":"r"}],"risks":["r1"],"assessment":"判断","confidence":0.6}')


def _client(with_llm=True):
    app = Flask(__name__)
    if with_llm:
        app.config["PANEL_COMPLETE_FN"] = _mock
    app.register_blueprint(panel_api.panel_bp, url_prefix="/api/panel")
    return app.test_client()


def test_panel_run_government():
    r = _client().post("/api/panel/run", json={"topic": "卡塔尔办世界杯", "angle": "government"})
    assert r.status_code == 200
    data = r.get_json()["data"]
    assert len(data["dimensions"]) == 11         # 7 ministries + 4 sub-bureaus
    assert data["headline"]["net_assessment"] == "positive"
    assert "org_tree" in data and data["angle"] == "government"


def test_panel_run_with_dept_edits():
    r = _client().post("/api/panel/run", json={
        "topic": "碳税", "angle": "government",
        "org_user_edits": {"remove": ["cbank"]}})
    depts = {d["department"] for d in r.get_json()["data"]["dimensions"]}
    assert "央行" not in depts and "财政部" in depts


def test_panel_rejects_population_angle():
    r = _client().post("/api/panel/run", json={"topic": "x", "angle": "population"})
    assert r.status_code == 400


def test_panel_no_llm_503():
    r = _client(with_llm=False).post("/api/panel/run", json={"topic": "x", "angle": "government"})
    assert r.status_code == 503


def test_panel_simulate_government():
    r = _client().post("/api/panel/simulate",
                       json={"topic": "卡塔尔办世界杯", "angle": "government", "n": 3})
    assert r.status_code == 200
    data = r.get_json()["data"]
    assert len(data["departments"]) == 7
    assert data["overall"]["stance"] == "支持"     # root head synthesis
    assert data["n_per_leaf"] == 3 and "org_tree" in data


def test_simulate_rejects_population_angle():
    r = _client().post("/api/panel/simulate", json={"topic": "x", "angle": "population"})
    assert r.status_code == 400
