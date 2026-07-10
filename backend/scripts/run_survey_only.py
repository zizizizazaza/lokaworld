"""
Camel-free launcher for the population / survey / scoping subsystem.

Serves ONLY these blueprints on a bare Flask app, so you can run + test the
Aaru-style survey path without camel-oasis / Zep / Docker (Python 3.11 or 3.13).

    pip install flask openai pydantic pyyaml python-dotenv requests
    export LLM_API_KEY=... LLM_BASE_URL=... LLM_MODEL_NAME=...   # reuse AegeanBench key
    python backend/scripts/run_survey_only.py                    # serves :5001

Then:  bash backend/scripts/smoke_survey.sh
The blueprint modules are loaded by path so importing them does NOT pull the
camel-dependent app/api/__init__.
"""

import importlib.util
import os
import sys

from flask import Flask

_BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # .../backend
sys.path.insert(0, os.path.join(_BACKEND, "app", "services"))          # for dual-import fallback

# Load .env if present (LLM_API_KEY etc.), best-effort.
try:
    from dotenv import load_dotenv
    for _p in (os.path.join(_BACKEND, "..", ".env"), os.path.join(_BACKEND, ".env")):
        if os.path.exists(_p):
            load_dotenv(_p, override=False)
except Exception:
    pass


def _load(name, filename):
    path = os.path.join(_BACKEND, "app", "api", filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def create_survey_app() -> Flask:
    population = _load("population_api", "population.py")
    survey = _load("survey_api", "survey.py")
    scoping = _load("scoping_api", "scoping.py")

    app = Flask(__name__)
    app.register_blueprint(population.population_bp, url_prefix="/api/population")
    app.register_blueprint(survey.survey_bp, url_prefix="/api/survey")
    app.register_blueprint(scoping.scoping_bp, url_prefix="/api/scoping")

    @app.get("/api/v1/health")
    def health():
        return {"status": "ok", "mode": "survey-only",
                "llm_configured": bool(os.environ.get("LLM_API_KEY"))}

    return app


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5001"))
    print(f"survey-only backend on :{port}  (LLM_API_KEY set: {bool(os.environ.get('LLM_API_KEY'))})")
    create_survey_app().run(host="0.0.0.0", port=port)
