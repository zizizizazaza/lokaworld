"""
Population / survey persistence (Phase 1).

Populations are reusable assets: build once, persist, reload for any number of
surveys. Layout mirrors the plan (§3.1.3) and Loka's existing file-first
convention under `uploads/`.

    uploads/populations/<pop_id>/
      ├─ manifest.json      # id, size, geo_ids, schema version, created_at, meta
      ├─ marginals.yaml     # target distributions (input)
      ├─ personas.jsonl     # one SyntheticPersona per line
      └─ calibration.json   # per-dimension achieved vs target error

    uploads/surveys/<survey_id>/
      ├─ manifest.json
      └─ responses.jsonl    # one SurveyResponse per line

Pure stdlib + pyyaml; `base_dir` is injectable so it is testable in a tmp dir.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

try:
    from .population_models import SyntheticPersona
    from .survey_engine import SurveyResponse
except ImportError:  # standalone (tests)
    from population_models import SyntheticPersona
    from survey_engine import SurveyResponse


def _default_base() -> Path:
    # backend/app/services/population_store.py → backend/uploads
    return Path(__file__).resolve().parents[2] / "uploads"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ─────────────────────────────────────────────
# Population
# ─────────────────────────────────────────────

def population_dir(pop_id: str, base: Optional[Path] = None) -> Path:
    return (Path(base) if base else _default_base()) / "populations" / pop_id


def save_population(
    pop_id: str,
    personas: List[SyntheticPersona],
    calibration: Optional[Dict[str, Any]] = None,
    *,
    marginals: Optional[Dict[str, Any]] = None,
    meta: Optional[Dict[str, Any]] = None,
    base: Optional[Path] = None,
) -> Path:
    d = population_dir(pop_id, base)
    d.mkdir(parents=True, exist_ok=True)

    with (d / "personas.jsonl").open("w", encoding="utf-8") as f:
        for p in personas:
            f.write(p.model_dump_json() + "\n")

    if calibration is not None:
        (d / "calibration.json").write_text(
            json.dumps(calibration, ensure_ascii=False, indent=2), encoding="utf-8")
    if marginals is not None:
        (d / "marginals.yaml").write_text(
            yaml.safe_dump(marginals, allow_unicode=True, sort_keys=False), encoding="utf-8")

    geo_ids = sorted({p.geo_id for p in personas if p.geo_id})
    manifest = {
        "population_id": pop_id,
        "size": len(personas),
        "geo_ids": geo_ids,
        "schema_version": personas[0].provenance.schema_version if personas else "0.1",
        "created_at": _now(),
        **(meta or {}),
    }
    (d / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return d


def load_population(pop_id: str, base: Optional[Path] = None
                    ) -> tuple[List[SyntheticPersona], Dict[str, Any]]:
    d = population_dir(pop_id, base)
    if not d.exists():
        raise FileNotFoundError(f"population not found: {pop_id}")
    personas: List[SyntheticPersona] = []
    with (d / "personas.jsonl").open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                personas.append(SyntheticPersona.model_validate_json(line))
    manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    return personas, manifest


def list_populations(base: Optional[Path] = None) -> List[Dict[str, Any]]:
    root = (Path(base) if base else _default_base()) / "populations"
    if not root.exists():
        return []
    out = []
    for d in sorted(root.iterdir()):
        mf = d / "manifest.json"
        if mf.is_file():
            try:
                out.append(json.loads(mf.read_text(encoding="utf-8")))
            except (ValueError, OSError):
                continue
    return out


# ─────────────────────────────────────────────
# Survey
# ─────────────────────────────────────────────

def survey_dir(survey_id: str, base: Optional[Path] = None) -> Path:
    return (Path(base) if base else _default_base()) / "surveys" / survey_id


def save_survey(
    survey_id: str,
    responses: List[SurveyResponse],
    *,
    meta: Optional[Dict[str, Any]] = None,
    base: Optional[Path] = None,
) -> Path:
    d = survey_dir(survey_id, base)
    d.mkdir(parents=True, exist_ok=True)
    with (d / "responses.jsonl").open("w", encoding="utf-8") as f:
        for r in responses:
            f.write(r.model_dump_json() + "\n")
    manifest = {
        "survey_id": survey_id,
        "n_responses": len(responses),
        "conditions": sorted({r.condition for r in responses if r.condition}),
        "created_at": _now(),
        **(meta or {}),
    }
    (d / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return d


def load_survey_responses(survey_id: str, base: Optional[Path] = None
                          ) -> List[SurveyResponse]:
    d = survey_dir(survey_id, base)
    if not d.exists():
        raise FileNotFoundError(f"survey not found: {survey_id}")
    out: List[SurveyResponse] = []
    with (d / "responses.jsonl").open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(SurveyResponse.model_validate_json(line))
    return out
