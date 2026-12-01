"""
pipeline_v2.py — any personal question, with the agent layer.

    intake   = resolve_intake(question, card)                  # decision_model card
    world    = self_world.build_self_world(question, world_profile(intake), fn)
    assm     = build_inputs(question, intake, world, fn, search_fn)
    agents   = run_agent_layer(question, intake, world, assm, fn)
    results  = run_any_engine(intake, assm)
    report   = report_v2.build_any_report(question, intake, world, assm, agents, results, fn)

Two templates: "repeat_attempt" keeps the specialised startup engine (v1);
"generic" runs a model built for the question. Same handlers, same files.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional

try:
    from . import decision_engine as de
    from . import decision_model as dm
    from . import experiment_engine as ee
    from . import survey_engine as se
    from . import sandbox_engine as sb
    from . import generic_engine as ge
    from . import life_agents as la
    from . import assumptions as asm
    from .pipeline import MissingProfileError, engine_inputs, run_engine
except ImportError:  # standalone
    import decision_engine as de  # type: ignore
    import decision_model as dm  # type: ignore
    import experiment_engine as ee  # type: ignore
    import survey_engine as se  # type: ignore
    import sandbox_engine as sb  # type: ignore
    import generic_engine as ge  # type: ignore
    import life_agents as la  # type: ignore
    import assumptions as asm  # type: ignore
    from pipeline import MissingProfileError, engine_inputs, run_engine  # type: ignore

CompleteFn = Callable[[str, str], str]

F_INTAKE = "00_decision_intake.json"
F_AGENTS = "07_life_agents.json"


class SafetyStop(RuntimeError):
    """The question touches someone's safety — no simulation."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def resolve_intake(question: str, card: Optional[Dict[str, Any]] = None,
                   complete_fn: Optional[CompleteFn] = None) -> Dict[str, Any]:
    """The card the user confirmed wins; without one, analyze the question.
    v1 cards (a bare startup profile) are still accepted."""
    if isinstance(card, dict) and card:
        if card.get("kind") == "safety":
            raise SafetyStop(card.get("message") or dm.safety_message(card.get("lang") or "en", None))
        if not card.get("template") and isinstance(card.get("profile"), dict):
            card = {"template": "repeat_attempt", "lang": card.get("lang"), "summary": card.get("summary"),
                    "profile_info": card, "sim": card.get("sim")}
        intake = dm.normalize_card(card, question)
    else:
        raw = dm.analyze(question, complete_fn)
        if raw.get("kind") == "safety":
            raise SafetyStop(raw.get("message") or "")
        intake = dm.normalize_card(raw, question)
    if intake["template"] == "generic" and len(intake.get("options") or []) < 2:
        raise MissingProfileError("the decision needs at least two options — name them in the "
                                  "question or on the card")
    return intake


def world_profile(intake: Dict[str, Any]) -> Dict[str, Any]:
    """What self_world.build_self_world reads as the 'profile'."""
    if intake["template"] == "repeat_attempt":
        return intake["profile_info"]
    return {"lang": intake["lang"], "summary": intake["summary"],
            "profile": {i["id"]: i["value"] for i in intake.get("inputs") or []},
            "options": intake.get("options")}


_STARTUP_MOVABLE = ("base_success_rate", "success_value_median", "salary_growth",
                    "reemploy_salary_factor", "job_search_months_low", "job_search_months_high",
                    "monthly_burn")


def startup_param_table(assm_info: Dict[str, Any], lang: str) -> Dict[str, Dict[str, Any]]:
    try:
        from .decision_report import _PARAM_LABEL
    except ImportError:
        from decision_report import _PARAM_LABEL  # type: ignore
    out = {}
    for k in _STARTUP_MOVABLE:
        p = (assm_info.get("params") or {}).get(k)
        if not p or p.get("value") is None:
            continue
        lo = p.get("low") if p.get("low") is not None else p["value"]
        hi = p.get("high") if p.get("high") is not None else p["value"]
        zl, el = _PARAM_LABEL.get(k, (k, k))
        out[k] = {"id": k, "label": zl if lang == "zh" else el, "value": float(p["value"]),
                  "low": float(lo), "high": float(hi), "kind": "number",
                  "source_kind": p.get("source_kind")}
    return out


def build_inputs(question: str, intake: Dict[str, Any], world: Dict[str, Any],
                 complete_fn: Optional[CompleteFn] = None, search_fn=None) -> Dict[str, Any]:
    """Dispatch plan/model construction by template: experiment, survey, sandbox, repeat_attempt, generic."""
    if intake["template"] == "experiment":
        plan = ee.build_experiment_plan(question, intake, world)
        return {"template": "experiment", "plan": plan, "params": {}, "sources": [], "searched": False, "filled_profile": {}}
    if intake["template"] == "survey":
        plan = se.build_survey_plan(question, intake, world)
        return {"template": "survey", "plan": plan, "params": {}, "sources": [], "searched": False, "filled_profile": {}}
    if intake["template"] == "sandbox":
        plan = sb.build_sandbox_plan(question, intake, world)
        return {"template": "sandbox", "plan": plan, "params": {}, "sources": [], "searched": False, "filled_profile": {}}
    if intake["template"] == "repeat_attempt":
        info = asm.build_assumptions(question, intake["profile_info"], world, complete_fn, search_fn)
        info["template"] = "repeat_attempt"
        return info
    model = dm.build_model(question, intake, world, complete_fn, search_fn)
    return {"template": "generic", "model": model, "params": model["params"],
            "sources": model.get("sources") or [], "searched": model.get("searched", False),
            "filled_profile": {k: v["value"] for k, v in model["params"].items() if v.get("estimated_input")}}


def _apply_startup_calibration(assm_info: Dict[str, Any], cal: Dict[str, Any]) -> None:
    params = assm_info["params"]
    for pid, c in cal.items():
        if pid in params:
            params[pid]["value_before_agents"] = params[pid]["value"]
            params[pid]["value"] = c["after"]
            params[pid]["agent_adjusted"] = True
    med = (params.get("success_value_median") or {}).get("value")
    p90 = (params.get("success_value_p90") or {}).get("value")
    if med and p90 and p90 < med * 1.5:
        params["success_value_p90"]["value"] = med * 1.5
    lo = (params.get("job_search_months_low") or {}).get("value")
    hi = (params.get("job_search_months_high") or {}).get("value")
    if lo is not None and hi is not None and hi < lo:
        params["job_search_months_high"]["value"] = lo
    eng = assm_info.get("engine") or {}
    for k in list(eng.keys()):
        if k in params and params[k].get("value") is not None:
            eng[k] = params[k]["value"]
    if "monthly_burn" in cal and "monthly_burn" in (assm_info.get("filled_profile") or {}):
        assm_info["filled_profile"]["monthly_burn"] = params["monthly_burn"]["value"]


def run_agent_layer(question: str, intake: Dict[str, Any], world: Dict[str, Any],
                    assm_info: Dict[str, Any], complete_fn: Optional[CompleteFn] = None, *,
                    emit=None, cancel_check=None) -> Dict[str, Any]:
    """Explore decisions along sample paths; run evaluators, synthetic respondents, or sandbox rounds."""
    if intake["template"] == "experiment":
        return ee.run_experiment_scenarios(
            question, intake, assm_info["plan"], complete_fn,
            emit=emit, cancel_check=cancel_check,
        )
    if intake["template"] == "survey":
        return se.run_survey_scenarios(
            question, intake, assm_info["plan"], complete_fn,
            emit=emit, cancel_check=cancel_check,
        )
    if intake["template"] == "sandbox":
        return sb.run_sandbox_rounds(
            question, intake, assm_info["plan"], complete_fn,
            emit=emit, cancel_check=cancel_check,
        )
    cfg = intake.get("sim") or dict(dm.DEFAULT_SIM)
    lang = intake["lang"]
    if intake["template"] == "repeat_attempt":
        prof_info = intake["profile_info"]
        profile, assm = engine_inputs(prof_info, assm_info)
        pre = de.run_decision(profile, assm, variants=None, sims=2000,
                              max_attempt=profile.prior_failures + 1, cancel_check=cancel_check)
        try_label = ((prof_info.get("options") or [{}])[0] or {}).get("label") or ""
        stories = la.startup_storylines(pre, pre["profile"], lang, cfg["rounds"], cfg["storylines"], path=try_label)
        table = startup_param_table(assm_info, lang)
        options = [{"id": f"o{i + 1}", "label": o.get("label")} for i, o in enumerate(prof_info.get("options") or [])]
    else:
        model = assm_info["model"]
        picks = ge.prepare_storylines(model, cfg["storylines"])
        stories = la.generic_storylines(model, picks, cfg["rounds"])
        table = {k: v for k, v in model["params"].items() if not v.get("no_effect")}
        options = model["options"]
    rec = la.run_agents(question, intake.get("summary") or question, lang, world, options, table,
                        stories, cfg, complete_fn, emit=emit, cancel_check=cancel_check,
                        explore=intake["template"] != "repeat_attempt")
    if intake["template"] == "repeat_attempt":
        _apply_startup_calibration(assm_info, rec["calibration"])
        assm_info["agent_calibrated"] = True
    return rec


def run_any_engine(intake: Dict[str, Any], assm_info: Dict[str, Any], *,
                   sims: int = de.DEFAULT_SIMS, cancel_check=None,
                   eval_rec: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if intake["template"] == "experiment":
        return ee.aggregate_experiment(intake, assm_info["plan"], eval_rec or {}, cancel_check=cancel_check)
    if intake["template"] == "survey":
        return se.aggregate_survey(intake, assm_info["plan"], eval_rec or {}, cancel_check=cancel_check)
    if intake["template"] == "sandbox":
        return sb.aggregate_sandbox(intake, assm_info["plan"], eval_rec or {}, cancel_check=cancel_check)
    if intake["template"] == "repeat_attempt":
        res = run_engine(intake["profile_info"], assm_info, sims=sims, cancel_check=cancel_check)
        res["template"] = "repeat_attempt"
        return res
    return ge.run_model(assm_info["model"], sims=sims, cancel_check=cancel_check)
