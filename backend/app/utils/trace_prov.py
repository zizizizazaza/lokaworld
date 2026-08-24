"""Where each persona attribute came from, and which ones the model invented.

This is the module behind the observatory's answer to two of the four questions
the screen exists for:

    "每一步走的哪个属性"        -> attrs_of()      -> agent_step.d.attrs_read
    "属性缺失时他会返回什么"    -> estimated_of()  -> fallback events

HONESTY CONSTRAINT
------------------
The screen's whole argument is that we do not overstate what we observe, so the
provenance here mirrors what the pipeline ACTUALLY does today. It was derived by
reading the code that writes each field, and it is deliberately unflattering:

  observed     sampled from the population pack against a published source
               (population_pack.py: only the pack's `dims` — the UN age x sex
               cross-tab — are observed; every other dimension it labels
               estimated, by its own design)
  from_graph   read out of the ontology / stakeholder graph, so it traces back
               to the source material rather than to a generation
  rule         computed by a rule from the org hierarchy — world_builder.py
               prompts for authority/influence as "formal power to DECIDE" and
               "actual sway over THIS topic", then the graph position weights
               them; not measured, but not invented either
  llm          written by the model, and therefore LLM_ESTIMATED

Institution agents — which is what these runs produce — carry almost NO observed
attributes, because an institution is not drawn from a person pool. So the
observed share on a real run is near zero. That is the true number.

WHAT THIS MODULE DOES NOT CLAIM
-------------------------------
It does not claim to know which attributes a particular decision happened to
consult. Nothing in the pipeline records that: the persona prompt carries the
whole profile, so every field the persona holds was available to every decision
it made. `attrs_read` therefore means "what this decision had in front of it,
and where each piece came from" — which is true and checkable.

build_demo_trace.py, which reconstructed a trace offline, additionally PICKED a
random subset per action to look more granular. That belongs in a demo builder
and must never reach a real run.
"""
from __future__ import annotations

from typing import Any, Dict, List

# Attribute -> provenance. Mirrors how each field is produced today; see the
# module docstring for where each was verified.
PROV: Dict[str, str] = {
    # straight off the graph / source material
    "country": "from_graph", "institution": "from_graph", "node_id": "from_graph",
    "kind": "from_graph", "category": "from_graph", "listens_to": "from_graph",
    "name": "from_graph", "department": "from_graph",
    # computed by a rule from the influence graph
    "authority": "rule", "influence": "rule", "knowledge": "rule",
    "activity_level": "rule", "age": "rule", "gender": "rule",
    # written by the model
    "role": "llm", "objective": "llm", "constraint": "llm",
    "information_boundary": "llm", "bio": "llm", "persona": "llm",
    "profession": "llm", "mbti": "llm", "interested_topics": "llm",
}

LABEL = {
    "observed": "Observed — population pack",
    "from_graph": "Ontology graph",
    "rule": "Rule-derived",
    "llm": "Model-estimated — LLM_ESTIMATED",
}

# Attributes an institution agent is EXPECTED to weigh but that the pipeline
# does not hold for it. The model supplies a value inside its reasoning and the
# result is tagged; these are the fallbacks the screen was built to expose.
# Names match the five the observatory plan calls out.
EXPECTED_MISSING = (
    "time_horizon", "political_capital", "risk_appetite",
    "public_pressure", "budget_ceiling",
)

_SKIP = {"id", "uuid", "user_id", "agent_id", "username", "avatar",
         "created_at", "updated_at", "_id"}
_MAX_VAL = 90


def _clip(v: Any) -> str:
    s = " ".join(str(v if v is not None else "").split())
    return s if len(s) <= _MAX_VAL else s[:_MAX_VAL - 1].rstrip() + "…"


def attrs_of(profile: Dict[str, Any], observed_dims=()) -> List[Dict[str, str]]:
    """[{k, v, src}] for every attribute this persona actually holds.

    `observed_dims` is population_pack's list of dimensions anchored to a
    published source for this run's country. A field named in it outranks the
    static map — that is the only case where a persona attribute is genuinely
    observed rather than derived or written.
    """
    if not isinstance(profile, dict):
        return []
    obs = {str(d).lower() for d in (observed_dims or ())}
    out = []
    for k, v in profile.items():
        key = str(k)
        if key in _SKIP or key.startswith("_"):
            continue
        if v in (None, "", [], {}):
            continue
        src = "observed" if key.lower() in obs else PROV.get(key, "llm")
        out.append({"k": key, "v": _clip(v), "src": src})
    return out


def estimated_of(profile: Dict[str, Any], observed_dims=()) -> List[str]:
    """The attribute names on this persona that the model wrote, not read."""
    return [a["k"] for a in attrs_of(profile, observed_dims) if a["src"] == "llm"]


def missing_of(profile: Dict[str, Any]) -> List[str]:
    """Expected attributes this persona does NOT hold.

    These are the real fallbacks: the agent needs a view on its own time horizon
    or budget ceiling to decide, the pipeline never gave it one, so the model
    supplies it inside the reasoning and the output carries LLM_ESTIMATED.
    """
    if not isinstance(profile, dict):
        return list(EXPECTED_MISSING)
    return [k for k in EXPECTED_MISSING if profile.get(k) in (None, "", [], {})]


def index_by_name(profiles) -> Dict[str, Dict[str, Any]]:
    """name -> profile, lowercased, first wins.

    The action log identifies an actor by `agent_name` only, so the join back to
    its attributes is by name.
    """
    idx: Dict[str, Dict[str, Any]] = {}
    for p in profiles or []:
        if not isinstance(p, dict):
            continue
        key = str(p.get("name") or p.get("username") or "").strip().lower()
        if key and key not in idx:
            idx[key] = p
    return idx
