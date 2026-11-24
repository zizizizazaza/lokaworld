"""
pipeline.py — the four personal-decision steps as plain functions.

Used by the workflow handlers (workflow_nodes.handle_*personal*) and by the
standalone runner (backend/scripts/run_personal_case.py), so both paths run
exactly the same code. No Flask, no ctx — inputs in, JSON-able dicts out.

    profile_info = resolve_profile(question, given, complete_fn)
    world        = self_world.build_self_world(question, profile_info, complete_fn)
    assm_info    = assumptions.build_assumptions(question, profile_info, world, complete_fn, search_fn)
    results      = run_engine(profile_info, assm_info, sims=..., cancel_check=...)
    report       = decision_report.build_report(question, profile_info, world, assm_info, results, complete_fn)
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional

try:
    from . import person_profile as pf
    from . import decision_engine as de
except ImportError:  # standalone (tests / scripts with the folder on sys.path)
    import person_profile as pf  # type: ignore
    import decision_engine as de  # type: ignore

CompleteFn = Callable[[str, str], str]

# Artifact file names inside the run / project directory.
F_PROFILE = "00_personal_profile.json"
F_WORLD = "00_self_world.json"
F_ASSUMPTIONS = "02_decision_assumptions.json"
F_DECISION = "06_decision.json"


def resolve_profile(question: str, given: Optional[Dict[str, Any]] = None,
                    complete_fn: Optional[CompleteFn] = None) -> Dict[str, Any]:
    """The profile the user confirmed on the profile card wins. Without one
    (API / script call), extract it from the question text."""
    if isinstance(given, dict) and given:
        return pf.normalize(given, question)
    return pf.extract_profile(question, complete_fn)


class MissingProfileError(ValueError):
    """The question (and the profile card) did not give a number the engine
    cannot run without. Raised instead of quietly substituting a default —
    a report about a different person than the one asked about is worse than
    no report."""


def engine_inputs(profile_info: Dict[str, Any], assm_info: Dict[str, Any]):
    prof = dict(profile_info.get("profile") or {})
    for k, v in (assm_info.get("filled_profile") or {}).items():
        if prof.get(k) is None:
            prof[k] = v
    still = [f for f in pf.REQUIRED if prof.get(f) is None]
    if still:
        raise MissingProfileError(
            "personal profile is missing required fields: " + ", ".join(still)
            + " — state them in the question or fill them on the profile card")
    clean = {k: v for k, v in prof.items() if v is not None}
    profile = de.profile_from_dict(clean)
    assm = de.assumptions_from_dict(assm_info.get("engine") or {})
    return profile, assm


def run_engine(profile_info: Dict[str, Any], assm_info: Dict[str, Any], *,
               sims: int = de.DEFAULT_SIMS, seed: int = de.DEFAULT_SEED,
               max_attempt: Optional[int] = None,
               cancel_check=None) -> Dict[str, Any]:
    profile, assm = engine_inputs(profile_info, assm_info)
    if max_attempt is None:
        max_attempt = profile.prior_failures + 6
    variants = []
    for v in profile_info.get("variants") or []:
        change = {k: val for k, val in (v.get("profile") or {}).items() if val is not None}
        if change:
            variants.append({"key": v.get("key"), "label": v.get("label"), "profile": change})
    res = de.run_decision(profile, assm, variants=variants, sims=sims, seed=seed,
                          max_attempt=max_attempt, cancel_check=cancel_check)
    res["filled_profile"] = assm_info.get("filled_profile") or {}
    return res
