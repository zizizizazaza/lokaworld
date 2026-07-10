"""
Population build jobs (Phase 1 finish) — orchestration on top of
population_builder + population_store.

Adds the three pieces the raw builder lacked:
  1. deep personas   — optionally fill L2/L3/L4 via the LLM adapter
  2. background jobs  — write status to the manifest so large builds can run
                        off-request (the API wraps these in a thread)
  3. multi-geo build  — build one sub-population per GeoScope leaf in a single
                        job, persisted under one population id (+ the GeoScope
                        stored so survey roll-up can use it)

All jobs are synchronous functions (testable directly); the API decides whether
to run them inline or in a thread.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

try:
    from .population_builder import build_population
    from .population_store import population_dir, save_population
    from .population_models import GeoScope
    from .llm_adapter import generate_persona_uppers
except ImportError:  # standalone (tests)
    from population_builder import build_population
    from population_store import population_dir, save_population
    from population_models import GeoScope
    from llm_adapter import generate_persona_uppers

CompleteFn = Callable[[str, str], str]


def set_status(pop_id: str, base: Optional[Path], status: str, **extra: Any) -> None:
    """Merge status fields into the population manifest (create dir if needed)."""
    d = population_dir(pop_id, base)
    d.mkdir(parents=True, exist_ok=True)
    p = d / "manifest.json"
    m: Dict[str, Any] = {}
    if p.is_file():
        try:
            m = json.loads(p.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            m = {}
    m.update({"population_id": pop_id, "status": status, **extra})
    p.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")


def _upper_fn(deep: bool, complete_fn: Optional[CompleteFn]):
    if deep and complete_fn is not None:
        return lambda demos: generate_persona_uppers(demos, complete_fn=complete_fn)
    return None


def build_population_job(
    pop_id: str,
    marginals: Dict[str, Dict[str, float]],
    size: int,
    *,
    geo_id: Optional[str] = None,
    deep: bool = False,
    complete_fn: Optional[CompleteFn] = None,
    base: Optional[Path] = None,
    rng_seed: int = 0,
    meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build + save one population, tracking status in the manifest."""
    set_status(pop_id, base, "building", size=size)
    try:
        personas, report = build_population(
            marginals, size, geo_id=geo_id, population_id=pop_id,
            rng_seed=rng_seed, upper_layer_fn=_upper_fn(deep, complete_fn),
        )
        save_population(pop_id, personas, report, marginals=marginals,
                        meta={**(meta or {}), "deep": bool(deep and complete_fn)}, base=base)
        set_status(pop_id, base, "completed")
        return {"population_id": pop_id, "status": "completed", "size": len(personas)}
    except Exception as e:  # noqa: BLE001
        set_status(pop_id, base, "failed", error=str(e))
        return {"population_id": pop_id, "status": "failed", "error": str(e)}


def build_geo_population_job(
    pop_id: str,
    geo: Any,                                   # GeoScope or dict
    unit_marginals: Dict[str, Dict[str, Dict[str, float]]],
    *,
    sizes: Optional[Dict[str, int]] = None,
    default_size: int = 500,
    deep: bool = False,
    complete_fn: Optional[CompleteFn] = None,
    base: Optional[Path] = None,
    rng_seed: int = 0,
) -> Dict[str, Any]:
    """
    Build one sub-population per GeoScope leaf (each with its own marginals),
    persisted together under `pop_id`. The GeoScope is stored in the manifest
    so survey aggregation can roll leaf results up to a headline.
    """
    scope = geo if isinstance(geo, GeoScope) else GeoScope.model_validate(geo)
    set_status(pop_id, base, "building")
    try:
        leaves = scope.leaves()
        all_personas: List[Any] = []
        reports: Dict[str, Any] = {}
        upper = _upper_fn(deep, complete_fn)
        for i, unit in enumerate(leaves):
            marg = unit_marginals.get(unit.geo_id)
            if not marg:
                continue
            n = (sizes or {}).get(unit.geo_id, default_size)
            ps, rep = build_population(
                marg, n, geo_id=unit.geo_id,
                population_id=f"{pop_id}:{unit.geo_id}",
                rng_seed=rng_seed + i, upper_layer_fn=upper,
            )
            all_personas.extend(ps)
            reports[unit.geo_id] = rep
            set_status(pop_id, base, "building",
                       progress=round((i + 1) / max(1, len(leaves)), 3))
        save_population(pop_id, all_personas, {"per_unit": reports},
                        meta={"geo": scope.model_dump(), "deep": bool(deep and complete_fn)},
                        base=base)
        set_status(pop_id, base, "completed")
        return {"population_id": pop_id, "status": "completed",
                "size": len(all_personas), "units": len(reports)}
    except Exception as e:  # noqa: BLE001
        set_status(pop_id, base, "failed", error=str(e))
        return {"population_id": pop_id, "status": "failed", "error": str(e)}
