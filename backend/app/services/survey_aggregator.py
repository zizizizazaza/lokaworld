"""
Survey Aggregator (Phase 1) — turn raw survey responses into quantitative results.

  * weighted distributions / means (persona.weight → Horvitz–Thompson proportions)
  * bootstrap confidence intervals
  * stratified cross-tabs (by condition / geo / any demographic field)
  * geographic roll-up (leaf units → headline, winner-take-all electoral/seats)

Pure Python (random for bootstrap); no numpy dependency so it stays testable.
See plan-lokaworld.md §3 (geo roll-up) and AARU doc §3.3.

Honesty note: a bootstrap CI here reflects only SAMPLING variance of the
synthetic sample — NOT the model's systematic bias. Systematic bias is
corrected by the calibration loop (Phase 3), not by these intervals.
"""

from __future__ import annotations

import random
from typing import Any, Dict, List, Optional, Tuple

try:
    from .survey_engine import SurveyResponse
    from .population_models import GeoScope, SyntheticPersona
except ImportError:  # standalone (tests)
    from survey_engine import SurveyResponse
    from population_models import GeoScope, SyntheticPersona


# ─────────────────────────────────────────────
# helpers
# ─────────────────────────────────────────────

def _choice_pairs(responses: List[SurveyResponse], qid: str) -> List[Tuple[float, str]]:
    """(weight, choice) for responses that gave a single choice to qid."""
    out = []
    for r in responses:
        for a in r.answers:
            if a.qid == qid and a.choice is not None:
                out.append((r.weight, a.choice))
    return out


def _value_pairs(responses: List[SurveyResponse], qid: str) -> List[Tuple[float, float]]:
    out = []
    for r in responses:
        for a in r.answers:
            if a.qid == qid and a.value is not None:
                out.append((r.weight, float(a.value)))
    return out


def _weighted_dist(pairs: List[Tuple[float, str]]) -> Dict[str, float]:
    total = sum(w for w, _ in pairs) or 1.0
    dist: Dict[str, float] = {}
    for w, c in pairs:
        dist[c] = dist.get(c, 0.0) + w
    return {c: round(v / total, 4) for c, v in dist.items()}


# ─────────────────────────────────────────────
# distributions + CI
# ─────────────────────────────────────────────

def weighted_choice_distribution(responses, qid, *, options=None) -> Dict[str, float]:
    dist = _weighted_dist(_choice_pairs(responses, qid))
    if options:
        for o in options:
            dist.setdefault(o, 0.0)
    return dist


def weighted_mean(responses, qid) -> Optional[float]:
    pairs = _value_pairs(responses, qid)
    if not pairs:
        return None
    tw = sum(w for w, _ in pairs) or 1.0
    return round(sum(w * v for w, v in pairs) / tw, 4)


def bootstrap_ci_choice(responses, qid, option, *, B=500, seed=0, alpha=0.05):
    pairs = _choice_pairs(responses, qid)
    if not pairs:
        return (0.0, 0.0)
    rng = random.Random(seed)
    n = len(pairs)
    ests = []
    for _ in range(B):
        sample = [pairs[rng.randrange(n)] for _ in range(n)]
        tw = sum(w for w, _ in sample) or 1.0
        ests.append(sum(w for w, c in sample if c == option) / tw)
    ests.sort()
    lo = ests[int((alpha / 2) * B)]
    hi = ests[min(B - 1, int((1 - alpha / 2) * B))]
    return (round(lo, 4), round(hi, 4))


# ─────────────────────────────────────────────
# stratified cross-tabs
# ─────────────────────────────────────────────

def _group_key(resp: SurveyResponse, by: str,
               pmap: Optional[Dict[str, SyntheticPersona]]) -> Any:
    if by == "condition":
        return resp.condition
    if by == "geo_id":
        return resp.geo_id
    # demographic field via persona join
    if pmap is not None:
        p = pmap.get(resp.persona_id)
        if p is not None:
            return getattr(p.demographics, by, None)
    return None


def crosstab(responses, qid, by, *, options=None,
             personas: Optional[List[SyntheticPersona]] = None
             ) -> Dict[Any, Dict[str, float]]:
    """Weighted choice distribution of `qid` within each group of `by`."""
    pmap = {p.persona_id: p for p in personas} if personas else None
    groups: Dict[Any, List[SurveyResponse]] = {}
    for r in responses:
        groups.setdefault(_group_key(r, by, pmap), []).append(r)
    return {g: weighted_choice_distribution(rs, qid, options=options)
            for g, rs in groups.items()}


def compare_conditions(responses, qid, *, options=None) -> Dict[str, Any]:
    """Per-condition distribution + pairwise difference of each option."""
    per = crosstab(responses, qid, "condition", options=options)
    conds = [c for c in per.keys() if c is not None]
    diffs: Dict[str, Dict[str, float]] = {}
    if len(conds) == 2:
        a, b = conds
        keys = set(per[a]) | set(per[b])
        diffs[f"{a} - {b}"] = {k: round(per[a].get(k, 0.0) - per[b].get(k, 0.0), 4)
                               for k in keys}
    return {"per_condition": per, "diff": diffs}


# ─────────────────────────────────────────────
# geographic roll-up
# ─────────────────────────────────────────────

def geo_rollup(responses, qid, geo_scope: GeoScope) -> Dict[str, Any]:
    """
    Per geo unit: winning option by weighted distribution. Then roll up to a
    headline. For electoral/seats: winner-take-all — each unit's weight goes
    to its winner. For popular_vote: overall weighted distribution.
    """
    unit_weight = {u.geo_id: (u.electoral_weight or 0.0) for u in geo_scope.units}

    by_geo: Dict[str, List[SurveyResponse]] = {}
    for r in responses:
        if r.geo_id is not None:
            by_geo.setdefault(r.geo_id, []).append(r)

    per_unit: Dict[str, Any] = {}
    for gid, rs in by_geo.items():
        dist = weighted_choice_distribution(rs, qid)
        winner = max(dist, key=dist.get) if dist else None
        per_unit[gid] = {"winner": winner, "dist": dist,
                         "unit_weight": unit_weight.get(gid, 0.0)}

    if geo_scope.rollup == "popular_vote":
        headline = weighted_choice_distribution(responses, qid)
    else:  # electoral / seats — winner-take-all per unit
        headline = {}
        for gid, info in per_unit.items():
            w = info["unit_weight"]
            if info["winner"] is not None and w:
                headline[info["winner"]] = headline.get(info["winner"], 0.0) + w

    leader = max(headline, key=headline.get) if headline else None
    return {"mode": geo_scope.rollup, "per_unit": per_unit,
            "headline": headline, "leader": leader}


# ─────────────────────────────────────────────
# convenience summary
# ─────────────────────────────────────────────

def summarize(survey, responses, *, personas=None, geo_scope=None) -> Dict[str, Any]:
    out: Dict[str, Any] = {"survey_id": survey.survey_id, "n_responses": len(responses),
                           "questions": {}}
    for q in survey.questions:
        entry: Dict[str, Any] = {"type": q.type}
        if q.type in ("single_choice", "multi_choice"):
            entry["distribution"] = weighted_choice_distribution(responses, q.qid,
                                                                 options=q.options)
            entry["ci_80"] = {o: bootstrap_ci_choice(responses, q.qid, o, alpha=0.2)
                              for o in (q.options or entry["distribution"].keys())}
            if geo_scope is not None:
                entry["geo_rollup"] = geo_rollup(responses, q.qid, geo_scope)
        elif q.type in ("likert", "numeric"):
            entry["mean"] = weighted_mean(responses, q.qid)
        out["questions"][q.qid] = entry
    return out
