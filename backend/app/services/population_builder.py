"""
Population Builder (Phase 1) — census-calibrated synthetic population.

Fits a joint distribution to target marginals via IPF/raking (pure Python, no
numpy/pandas dependency), samples N L1 hard-demographic personas from it, and
reports calibration error. Upper layers (L2 psychographics / L3 behavior / L4
narrative) are produced by an injected LLM generator — left as an optional hook
here so this module stays testable without an LLM.

See plan-lokaworld.md §3 (geography) and docs/AARU_LIKE_POPULATION_SIMULATION.md
§3.1 (deep persona schema + IPF).
"""

from __future__ import annotations

import random
from itertools import product
from typing import Callable, Dict, List, Optional, Tuple

try:  # in-app (package) import
    from .population_models import Demographics, Provenance, SyntheticPersona
except ImportError:  # standalone import (tests add services/ to sys.path)
    from population_models import Demographics, Provenance, SyntheticPersona


# Map marginal dimension names → Demographics fields (case-insensitive).
DIM_TO_FIELD: Dict[str, str] = {
    "age": "age_band", "age_band": "age_band",
    "gender": "gender", "sex": "gender",
    "region": "region",
    "education": "education", "edu": "education",
    "income": "income_band", "income_band": "income_band",
    "occupation": "occupation", "job": "occupation",
    "marital": "marital_status", "marital_status": "marital_status",
    "ethnicity": "ethnicity", "race": "ethnicity",
    "party": "party_or_seg", "segment": "party_or_seg", "party_or_seg": "party_or_seg",
    "party_lean": "party_or_seg", "partisanship": "party_or_seg",
    # Chinese axis-name aliases (analyze prompt is Chinese, so keys may be zh)
    "年龄": "age_band", "性别": "gender", "地区": "region", "区域": "region",
    "教育": "education", "学历": "education", "收入": "income_band",
    "职业": "occupation", "族裔": "ethnicity", "种族": "ethnicity",
    "党派": "party_or_seg", "党派倾向": "party_or_seg", "群体": "party_or_seg", "细分": "party_or_seg",
}

Marginals = Dict[str, Dict[str, float]]
Joint = Dict[Tuple[str, ...], float]
# (List[Demographics]) -> List[dict-of-upper-layer-fields], one per persona
UpperLayerFn = Callable[[List[Demographics]], List[Dict]]


# ─────────────────────────────────────────────
# IPF / raking
# ─────────────────────────────────────────────

def fit_ipf(
    marginals: Marginals,
    *,
    dims: Optional[List[str]] = None,
    seed_joint: Optional[Joint] = None,
    max_iter: int = 200,
    tol: float = 1e-5,
) -> Tuple[Joint, List[str]]:
    """
    Iterative Proportional Fitting. Returns (normalized joint, dim order).

    Seed: an explicit seed_joint (e.g. from a micro-sample) is raked toward the
    marginals; without one, the independent product of marginals is used (which
    already matches, so it converges immediately — the seed path is what makes
    IPF meaningful when real joint structure is known).
    """
    dims = dims or list(marginals.keys())
    cats = {d: list(marginals[d].keys()) for d in dims}
    cells = [tuple(c) for c in product(*[cats[d] for d in dims])]

    if seed_joint:
        joint: Joint = {c: max(seed_joint.get(c, 0.0), 1e-12) for c in cells}
    else:
        joint = {}
        for c in cells:
            p = 1.0
            for i, d in enumerate(dims):
                p *= marginals[d][c[i]]
            joint[c] = p or 1e-12

    def _normalize(j: Joint) -> None:
        s = sum(j.values()) or 1.0
        for c in j:
            j[c] /= s

    _normalize(joint)

    for _ in range(max_iter):
        for i, d in enumerate(dims):
            cur = {cat: 0.0 for cat in cats[d]}
            for c, v in joint.items():
                cur[c[i]] += v
            for c in cells:
                cat = c[i]
                if cur[cat] > 0:
                    joint[c] *= marginals[d][cat] / cur[cat]
        # convergence check across all dims
        max_err = 0.0
        for i, d in enumerate(dims):
            cur = {cat: 0.0 for cat in cats[d]}
            for c, v in joint.items():
                cur[c[i]] += v
            for cat in cats[d]:
                max_err = max(max_err, abs(cur[cat] - marginals[d][cat]))
        if max_err < tol:
            break

    _normalize(joint)
    return joint, dims


# ─────────────────────────────────────────────
# Sampling
# ─────────────────────────────────────────────

def _weighted_sample(cells: List[Tuple[str, ...]], weights: List[float],
                     n: int, rng: random.Random) -> List[Tuple[str, ...]]:
    # cumulative-weight sampling (rng.choices needs identical semantics but we
    # keep it explicit for reproducibility across Python versions)
    total = sum(weights)
    cum, acc = [], 0.0
    for w in weights:
        acc += w
        cum.append(acc)
    out = []
    for _ in range(n):
        r = rng.random() * total
        lo, hi = 0, len(cum) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if cum[mid] < r:
                lo = mid + 1
            else:
                hi = mid
        out.append(cells[lo])
    return out


def _make_demographics(cell: Tuple[str, ...], dims: List[str]) -> Demographics:
    fields: Dict[str, str] = {}
    for i, d in enumerate(dims):
        f = DIM_TO_FIELD.get(d.lower())
        if f:
            fields[f] = cell[i]
    fields.setdefault("age_band", "unknown")
    fields.setdefault("gender", "unknown")
    return Demographics(**fields)


def calibration_report(personas: List[SyntheticPersona],
                       marginals: Marginals) -> Dict[str, Dict[str, float]]:
    """Per-dimension max abs error between achieved and target marginals."""
    n = len(personas) or 1
    report: Dict[str, Dict[str, float]] = {}
    for d, target in marginals.items():
        field = DIM_TO_FIELD.get(d.lower())
        counts: Dict[str, float] = {cat: 0.0 for cat in target}
        for p in personas:
            val = getattr(p.demographics, field, None) if field else None
            if val in counts:
                counts[val] += 1
        achieved = {cat: counts[cat] / n for cat in target}
        max_err = max(abs(achieved[cat] - target[cat]) for cat in target)
        report[d] = {"max_abs_error": round(max_err, 4),
                     **{f"achieved_{cat}": round(achieved[cat], 4) for cat in target}}
    return report


# ─────────────────────────────────────────────
# Build
# ─────────────────────────────────────────────

def persona_distribution_report(personas: List[SyntheticPersona]) -> Dict[str, Any]:
    """
    Post-hoc check on generated upper layers (L2/L3): coverage + means, plus
    a `warnings` list flagging degenerate distributions (e.g. every persona
    got the same big-five value — a sign the LLM stopped varying).
    """
    n = len(personas) or 1
    dims = ["openness", "conscientiousness", "extraversion", "agreeableness", "neuroticism"]
    big_five_means: Dict[str, float] = {}
    for d in dims:
        vals = [p.psychographics.big_five.get(d) for p in personas
                if p.psychographics.big_five.get(d) is not None]
        if vals:
            big_five_means[d] = round(sum(vals) / len(vals), 3)

    lean: Dict[str, int] = {}
    for p in personas:
        k = p.psychographics.political_lean or "unknown"
        lean[k] = lean.get(k, 0) + 1

    narrative_fill = sum(1 for p in personas if p.narrative) / n
    values_cov = sum(1 for p in personas if p.psychographics.values) / n
    media_cov = sum(1 for p in personas if p.behavior.media_diet) / n

    warnings: List[str] = []
    if personas and not big_five_means:
        warnings.append("no big_five values generated (L2 empty)")
    for d, m in big_five_means.items():
        distinct = {round(p.psychographics.big_five.get(d, -1), 2) for p in personas}
        if len(distinct) == 1:
            warnings.append(f"big_five.{d} is constant across the population")
    if narrative_fill < 0.5:
        warnings.append(f"narrative fill rate low ({narrative_fill:.0%})")

    return {
        "n": len(personas),
        "big_five_means": big_five_means,
        "political_lean": lean,
        "coverage": {"narrative": round(narrative_fill, 3),
                     "values": round(values_cov, 3),
                     "media_diet": round(media_cov, 3)},
        "warnings": warnings,
    }


def build_population(
    marginals: Marginals,
    size: int,
    *,
    geo_id: Optional[str] = None,
    population_id: str = "pop",
    seed_joint: Optional[Joint] = None,
    rng_seed: int = 0,
    upper_layer_fn: Optional[UpperLayerFn] = None,
    gen_model: Optional[str] = None,
) -> Tuple[List[SyntheticPersona], Dict[str, Dict[str, float]]]:
    """
    Build `size` calibrated personas for one geographic unit.

    L1 (demographics) is sampled from the IPF-fitted joint. If `upper_layer_fn`
    is given, it fills L2/L3/L4 for the batch (LLM path); otherwise personas
    carry L1 only (fast, testable). Returns (personas, calibration_report).
    """
    joint, dims = fit_ipf(marginals, seed_joint=seed_joint)
    cells = list(joint.keys())
    weights = [joint[c] for c in cells]
    rng = random.Random(rng_seed)
    sampled = _weighted_sample(cells, weights, size, rng)

    prov = Provenance(sampled_from=population_id, gen_model=gen_model)
    personas: List[SyntheticPersona] = []
    for idx, cell in enumerate(sampled):
        personas.append(SyntheticPersona(
            persona_id=f"{population_id}-{idx:06d}",
            geo_id=geo_id,
            demographics=_make_demographics(cell, dims),
            provenance=prov.model_copy(),
        ))

    if upper_layer_fn is not None:
        uppers = upper_layer_fn([p.demographics for p in personas])
        for p, extra in zip(personas, uppers):
            for key, val in (extra or {}).items():
                if hasattr(p, key):
                    setattr(p, key, val)

    return personas, calibration_report(personas, marginals)
