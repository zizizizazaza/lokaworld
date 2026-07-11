"""
Population / organization simulation data models (Phase 1).

The typed foundation for the Aaru-style synthetic-population + organizational
hierarchy subsystem. Depends only on pydantic + stdlib so it can be imported
and unit-tested in isolation (no Flask / camel / Zep).

Layers:
  * Angle            — which actor structure to build (population vs org).
  * GeoUnit/GeoScope — hierarchical geography (country→state→district) with
                       roll-up weights (electoral votes / seats / population).
  * OrgNode          — organizational hierarchy tree (government / company /
                       institution), template+LLM+user sourced, auditable.
  * SyntheticPersona — 4-layer person schema (hard demographics → psychographics
                       → behavior → narrative), geo- and org-aware.
  * SimulationScope  — the confirmed output of the scoping wizard that drives
                       structure building + which engine to run.

See plan-lokaworld.md §2–§5 for the design rationale.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


# ─────────────────────────────────────────────
# Angle
# ─────────────────────────────────────────────

class Angle(str, Enum):
    """Primary actor structure to simulate."""
    POPULATION  = "population"    # demographic synthetic people (Aaru-style)
    COMPANY     = "company"       # enterprise org hierarchy
    GOVERNMENT  = "government"    # government ministry/agency hierarchy
    INSTITUTION = "institution"   # NGO / foundation / alliance
    MARKET      = "market"        # investor/market ecosystem — for questions whose
                                  # outcome is decided by investor behaviour (IPOs,
                                  # asset prices, capital flows), not by one org

    @property
    def is_organization(self) -> bool:
        return self in {Angle.COMPANY, Angle.GOVERNMENT, Angle.INSTITUTION, Angle.MARKET}


# ─────────────────────────────────────────────
# Geography
# ─────────────────────────────────────────────

GeoLevel = Literal["country", "state", "county", "district", "city", "custom"]


class GeoUnit(BaseModel):
    """One node in the geographic tree; may carry its own marginals + weight."""
    geo_id:           str
    level:            GeoLevel
    name:             str
    parent_id:        Optional[str]   = None
    marginals_ref:    Optional[str]   = None   # path/key to this unit's marginals
    electoral_weight: Optional[float] = None   # electoral votes / seats / pop weight


class GeoScope(BaseModel):
    """A geographic tree plus how leaf results roll up to a headline number."""
    root_level: GeoLevel = "country"
    units:      List[GeoUnit] = Field(default_factory=list)
    rollup:     Literal["popular_vote", "electoral", "seats", "none"] = "none"

    def children_of(self, geo_id: Optional[str]) -> List[GeoUnit]:
        return [u for u in self.units if u.parent_id == geo_id]

    def leaves(self) -> List[GeoUnit]:
        parents = {u.parent_id for u in self.units if u.parent_id is not None}
        return [u for u in self.units if u.geo_id not in parents]


# ─────────────────────────────────────────────
# Organization hierarchy
# ─────────────────────────────────────────────

OrgKind = Literal["angle_root", "ministry", "department", "division",
                  "organization", "team"]
NodeSource = Literal["template", "llm", "user"]

# Builder-enforced caps (documented here; enforced in org_builder, Phase 1.5).
ORG_MAX_DEPTH = 4
ORG_MAX_NODES = 60


class OrgNode(BaseModel):
    """
    One node in an organizational hierarchy. Leaves carry agent counts and/or
    an attached sub-population. `source` is kept for auditability (template
    seed vs LLM-extended vs user-edited).
    """
    node_id:           str
    level:             int
    kind:              OrgKind
    name:              str
    name_en:           Optional[str] = None   # English display name (en-language runs)
    parent_id:         Optional[str] = None
    source:            NodeSource    = "template"
    mandate:           Optional[str] = None   # 职责范围 → drives the analyst prompt
    mandate_en:        Optional[str] = None   # English mandate (en-language runs)
    stance_hint:       Optional[str] = None   # → agent hard-boundary persona
    agent_count:       Optional[int] = None   # leaf: how many agents
    sub_population_id: Optional[str] = None   # leaf: attached sub-population

    def display_name(self, lang: str = "zh") -> str:
        return (self.name_en or self.name) if lang == "en" else self.name

    def display_mandate(self, lang: str = "zh") -> Optional[str]:
        return (self.mandate_en or self.mandate) if lang == "en" else self.mandate


class OrgTree(BaseModel):
    """A flat list of OrgNodes forming a tree, rooted at the angle."""
    tree_id: str
    angle:   Angle
    nodes:   List[OrgNode] = Field(default_factory=list)

    def children_of(self, node_id: Optional[str]) -> List[OrgNode]:
        return [n for n in self.nodes if n.parent_id == node_id]

    def leaves(self) -> List[OrgNode]:
        parents = {n.parent_id for n in self.nodes if n.parent_id is not None}
        return [n for n in self.nodes if n.node_id not in parents]

    def max_depth(self) -> int:
        return max((n.level for n in self.nodes), default=0)


# ─────────────────────────────────────────────
# Synthetic persona (4-layer)
# ─────────────────────────────────────────────

class Demographics(BaseModel):
    """L1 — hard demographics, SAMPLED (never LLM-invented) to stay calibrated."""
    age_band:       str
    gender:         str
    region:         Optional[str] = None
    education:      Optional[str] = None
    income_band:    Optional[str] = None
    occupation:     Optional[str] = None
    marital_status: Optional[str] = None
    ethnicity:      Optional[str] = None
    party_or_seg:   Optional[str] = None   # party registration or consumer segment


class Psychographics(BaseModel):
    """L2 — LLM-generated conditioned on L1, distribution-checked. Deep schema."""
    big_five:            Dict[str, float] = Field(default_factory=dict)  # 5 dims, 0..1
    risk_appetite:       Optional[float]  = None
    values:              List[str]        = Field(default_factory=list)  # Schwartz-ish
    life_goals:          List[str]        = Field(default_factory=list)
    religiosity:         Optional[str]    = None
    political_axis:      Optional[Dict[str, float]] = None  # {econ: -0.3, social: 0.2}
    political_lean:      Optional[str]    = None  # left / center / right
    institutional_trust: Optional[float]  = None  # 0..1
    social_trust:        Optional[float]  = None  # 0..1
    openness_to_change:  Optional[float]  = None  # 0..1


class BehaviorProfile(BaseModel):
    """L3 — behavior & media, LLM-generated + rule-calibrated. Deep schema."""
    media_diet:        Dict[str, float] = Field(default_factory=dict)  # channel→hours
    info_sources:      List[str]        = Field(default_factory=list)
    shopping_channels: List[str]        = Field(default_factory=list)
    brand_leanings:    List[str]        = Field(default_factory=list)
    social_activity:   Optional[float]  = None
    decision_style:    Optional[str]    = None
    price_sensitivity: Optional[float]  = None  # 0..1
    brand_loyalty:     Optional[float]  = None  # 0..1
    tech_adoption:     Optional[str]    = None  # early / mainstream / late
    purchase_frequency: Optional[str]   = None


class Provenance(BaseModel):
    """Auditable trail: how this persona was produced."""
    sampled_from:   Optional[str] = None   # marginals / population id
    gen_model:      Optional[str] = None
    schema_version: str           = "0.1"


class SyntheticPersona(BaseModel):
    """A calibrated synthetic person; geo- and org-aware."""
    persona_id:     str
    geo_id:         Optional[str] = None   # which GeoUnit this person belongs to
    org_node_id:    Optional[str] = None   # which OrgNode (if org-attached population)
    weight:         float         = 1.0    # sampling weight for aggregation
    demographics:   Demographics
    psychographics: Psychographics = Field(default_factory=Psychographics)
    behavior:       BehaviorProfile = Field(default_factory=BehaviorProfile)
    narrative:      str            = ""    # L4 first-person bio (compiled from L1-L3)
    # topic -> {"stance": -1..1, "reason": str, "seen": int} — updated by the
    # media-diet pipeline as the persona consumes news over time.
    attitude:       Dict[str, Any] = Field(default_factory=dict)
    provenance:     Provenance     = Field(default_factory=Provenance)


# ─────────────────────────────────────────────
# Simulation scope (scoping-wizard output)
# ─────────────────────────────────────────────

class SimulationScope(BaseModel):
    """The confirmed plan that drives structure building + engine selection."""
    topic:              str
    analysis:           Dict[str, Any]     = Field(default_factory=dict)
    angle:              Angle
    geo:                Optional[GeoScope] = None
    org_tree:           Optional[OrgTree]  = None
    attach_population:  bool               = False
    population_spec:    Optional[Dict[str, Any]] = None
    engine:             Literal["survey", "oasis", "both"] = "survey"

    def requires_org_tree(self) -> bool:
        return self.angle.is_organization

    def requires_population(self) -> bool:
        return self.angle == Angle.POPULATION or self.attach_population
