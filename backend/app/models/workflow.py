"""
Workflow DAG models — the Manager Agent's output format.

A WorkflowDAG is a Manager Agent's plan for how to answer a specific
question. Nodes represent discrete stages (single-agent, multi-agent
discussion, or a call into an existing service like ontology/graph/
simulation). Edges encode dependency order.

Decision points sit on multi-agent nodes: when a multi-agent discussion
produces 2-5 candidate options, the node's resolver (determined by the
run mode — sandbox / community / user) picks one.

M1 scope: schema + planner only. Execution is M2.
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional, Tuple
from pydantic import BaseModel, Field, field_validator


# Tools the Manager Agent can reference. These map to existing services
# in backend/app/services/. When M2 builds the executor, each tool id
# becomes a function dispatch.
AVAILABLE_TOOLS = [
    "world_building",           # world_builder.py + population_from_world.py
    "stakeholder_expansion",    # stakeholder_expander.py
    "ontology_generation",      # ontology_generator.py
    "graph_construction",       # graph_builder.py
    "entity_extraction",        # zep_entity_reader.py
    "profile_generation",       # oasis_profile_generator.py
    "simulation_run",           # simulation_runner.py (OASIS)
    "chart_aggregation",        # chart_aggregator.py
    "report_generation",        # report_agent.py
    # Personal-decision mode (sim_kind == "personal"). Never offered to the
    # Manager Agent — the personal DAG is fixed (workflow_planner.plan_personal_dag).
    "self_world_building",      # personal/self_world.py
    "decision_assumptions",     # personal/assumptions.py | decision_model.py
    "life_agents",              # personal/life_agents.py (agents over engine storylines)
    "decision_engine",          # personal/decision_engine.py | generic_engine.py (Monte Carlo)
    "decision_report",          # personal/report_v2.py
    # Loka World 2.0 pure-Python pipeline (sim_kind == "v2"). Fixed 4-node DAG
    # (workflow_planner.plan_v2_dag), skips OASIS and legacy English ReportAgent.
    "v2_world_setup",           # v2_engine.build_v2_world
    "v2_quant_models",          # v2_engine.run_v2_quant_stage (econ_models.py)
    "v2_agent_sim",             # v2_engine.run_v2_agent_simulation
    "v2_verdict_report",        # verdict_extractor.generate_v2_verdict_llm
]

# Tools that belong to the personal pipeline only. The economic planner's tool
# menu filters these out so the Manager Agent never mixes the two.
PERSONAL_TOOLS = ("self_world_building", "decision_assumptions", "life_agents",
                  "decision_engine", "decision_report")

# Tools that belong to the Loka World 2.0 pure-Python pipeline only.
V2_TOOLS = ("v2_world_setup", "v2_quant_models", "v2_agent_sim", "v2_verdict_report")

# What kind of simulation a run is. "economic" is the original multi-agent
# pipeline; "personal" is one person's decision (fixed 4-node DAG, no OASIS);
# "v2" is the Loka World 2.0 pure-Python sandbox + quantitative + bilingual report DAG.
# Deliberately NOT `mode` (that is how decision points resolve) nor
# `scenario_mode` (outcome count) — both names are taken.
SimKind = Literal["economic", "personal", "v2"]

RunMode = Literal["sandbox", "community", "user"]
NodeType = Literal["single-agent", "multi-agent", "tool"]


class DecisionPoint(BaseModel):
    """A point in the workflow where the resolver (sandbox/community/user)
    picks one of the multi-agent's candidate options.

    Only attached to multi-agent nodes — tool nodes have no options to
    vote on; single-agent nodes produce a single output.
    """
    question: str = Field(..., description="Plain-language question the "
                          "voters will see, e.g. 'Which stakeholder set "
                          "best covers the scenario?'")
    max_options: int = Field(5, ge=2, le=5)
    timeout_sec: int = Field(300, ge=60, le=86400,
                             description="How long to wait for community "
                             "votes before falling back to agent majority. "
                             "Default 5 minutes.")
    user_owns: bool = Field(
        True,
        description="Only meaningful in user mode: if True, the run pauses "
                    "and waits for the user to pick. If False, the decision "
                    "auto-resolves by agent majority (useful when the user "
                    "wants to own *some* decisions but not all). In "
                    "sandbox/community modes this field is ignored.",
    )


class WorkflowNode(BaseModel):
    id: str = Field(..., pattern=r"^[a-z0-9_]+$")
    # No tight limit on either. These used to be max_length=80 / 300 and reject
    # on overflow, so one long sentence failed the whole plan, burned all three
    # planning attempts and dropped the run onto the generic default DAG.
    #
    # Neither limit was buying anything. The frontend already truncates for
    # display on its own (plan.js slices description to 220), and `description`
    # is handed to the agent as its task brief — cutting it at 300 deletes the
    # instructions the agent is supposed to follow, which is worse than a long
    # card. What remains below is a runaway guard, not a style rule: the brief
    # goes into a downstream prompt, so a pathological multi-KB output should
    # still be bounded before it gets there. In normal operation it never fires.
    name: str
    description: str
    type: NodeType
    tool: Optional[str] = Field(
        None,
        description="Required when type='tool'; must be one of AVAILABLE_TOOLS.",
    )
    inputs: List[str] = Field(default_factory=list)
    produces: List[str] = Field(default_factory=list)
    decision_point: Optional[DecisionPoint] = None
    est_minutes: int = Field(3, ge=1, le=120)

    @field_validator("name", "description", mode="before")
    @classmethod
    def _clamp_runaway(cls, v, info):
        """Bound pathological output. Set high enough never to fire normally."""
        limit = 200 if info.field_name == "name" else 4000
        if isinstance(v, str) and len(v) > limit:
            return v[:limit - 1].rstrip() + "…"
        return v

    @field_validator("tool")
    @classmethod
    def _tool_must_be_known(cls, v):
        if v is not None and v not in AVAILABLE_TOOLS:
            raise ValueError(
                f"unknown tool '{v}'. Valid tools: {AVAILABLE_TOOLS}"
            )
        return v


# Tool prerequisites, enforced at plan time rather than at run time.
# Everything a tool needs from an earlier node is state on NodeContext, and a
# DAG that never sets that state is schema-valid but impossible to execute —
# which is how a plan once reached report_generation with no simulation behind
# it and died on the last node after eight nodes of real work.
#
# Producer of each context field, by tool:
#   project_id     ← ontology_generation
#   simulation_id  ← profile_generation   (it calls /api/simulation/create)
#
# report_generation needs simulation_run as well as profile_generation: a
# simulation that was created but never run has an id and an empty action log,
# so the report would be written over nothing.
#
# Module-level, not a class attribute: pydantic v2 turns a leading-underscore
# class attribute into a ModelPrivateAttr, and the validator would read the
# descriptor instead of the dict. The executor imports this same table for its
# pre-flight check so the two cannot drift apart.
TOOL_PREREQS = {
    "report_generation":  ("profile_generation", "simulation_run"),
    "simulation_run":     ("profile_generation",),
    "chart_aggregation":  ("simulation_run",),
    "profile_generation": ("ontology_generation",),
    "entity_extraction":  ("graph_construction",),
    "life_agents":        ("decision_assumptions",),
    "decision_engine":    ("decision_assumptions",),
    "decision_report":    ("decision_engine",),
    "v2_quant_models":    ("v2_world_setup",),
    "v2_agent_sim":       ("v2_quant_models",),
    "v2_verdict_report":  ("v2_agent_sim",),
}


class WorkflowDAG(BaseModel):
    workflow_id: str
    question: str
    mode: RunMode
    # Lowered the floor so smoke tests can run cheap configs (5 agents,
    # 1 round). Below 5 agents the OASIS social graph degenerates; below
    # 1 round there's nothing to simulate. Use these for pipeline sanity
    # checks; production runs should stay ≥ 50 / ≥ 10.
    agent_count: int = Field(..., ge=5, le=10000)
    max_rounds: int = Field(..., ge=1, le=500)
    # Forecast window — passed to Manager Agent for sim-length context and
    # used by chart_aggregator to label time axes meaningfully (rounds
    # mapped to weeks). Defaults to "4w" so existing callers that don't
    # pass it keep working.
    time_horizon: str = Field(
        default="4w",
        pattern=r"^\d+[dwmy]$",
        description="Dynamic horizon token (<N><d|w|m|y>, e.g. 4w, 12w, 6m, 52w, 3y, 5y, 10y, 20y).",
    )
    # CI half-width preference. chart_aggregator widens GDP / industry
    # ranges proportionally: 80→±15%, 90→±22%, 95→±28%, 99→±35%.
    confidence_level: int = Field(
        default=80,
        ge=50, le=99,
        description="Preferred CI level (80/90/95/99). Used to widen "
                    "chart ranges and tune ReportAgent's hedging language.",
    )
    # Scenario outcome count. chart_aggregator emits 1/2/3 GDP lines
    # based on this, and ReportAgent's Scenario Analysis section
    # narrates the matching number of paths.
    scenario_mode: str = Field(
        default="dual",
        pattern=r"^(single|dual|triple)$",
        description="One of single/dual/triple. Drives report scenario "
                    "structure and chart line count.",
    )
    # Methodology models the user requested. ReportAgent references
    # these names in its Methodology section. Not a hard schema —
    # arbitrary strings allowed for future-proofing.
    economic_models: List[str] = Field(
        default_factory=list,
        description="Methodology hints (e.g. ['io', 'cge', 'mc']) "
                    "surfaced in the report's methodology section.",
    )
    # Analysis-focus dimensions the user emphasised on the Scenario page.
    # Steers report emphasis (ReportAgent) and simulation topics
    # (appended to simulation_requirement in profile_generation).
    analysis_focus: List[str] = Field(
        default_factory=list,
        description="Focus dimension keys (e.g. ['economic', 'risk']) "
                    "steering report emphasis and simulation topics.",
    )
    # Who the analysis is FOR (the studio's "Who's asking?" answer) —
    # 'individual' or 'organization'. Shapes the report's framing and its
    # recommendations (personal exposure/actions vs institutional strategy/
    # policy levers). Never changes the simulation structure: the topic's
    # angle decides that.
    audience: Optional[str] = Field(
        default=None,
        description="Report audience: 'individual' | 'organization'.",
    )
    # The SPECIFIC seat the reader occupies, free text, chosen in the studio's
    # Step 3 after the decision core exists — e.g. "Ministry of Finance —
    # controls budget allocation", "An individual affiliated with the Central
    # Bank", "An independent, outside perspective". `audience` above stays as
    # the coarse individual/organization split (kept for back-compat and for
    # the existing recommendation-framing hints); this carries the detail.
    # Free text on purpose: the reader's actual seat may not be one of the
    # generated core orgs at all, so an enum would lose it. Display/framing
    # only — never changes the simulation structure.
    perspective: Optional[str] = Field(
        default=None,
        description="Specific reader seat, free text (studio Step 3).",
    )
    # Optional document text the user uploaded on the Scenario page.
    # Extracted server-side via /api/project/extract-doc-text (PDF/CSV/
    # XLSX/JSON → plain text) and injected into stakeholder_expander's
    # extra_context so the LLM grounds its stakeholder list in the
    # user's actual data instead of inventing one from the question
    # alone. Kept on the DAG so workflow_executor can pass it down
    # through NodeContext to the stakeholder node at run time.
    doc_text: Optional[str] = Field(
        default=None,
        description="Pre-extracted text from a user-uploaded document, "
                    "used to ground stakeholder expansion.",
    )
    # Step-0 classification + the user-CONFIRMED structure from the Scenario
    # page ({angle, summary, marginals, structure}). Stamped on the DAG so the
    # executor forwards it to the stakeholder/profile nodes at run time.
    topic_analysis: Optional[dict] = Field(default=None)
    # Which pipeline this run is. Chosen by the user in the UI (经济模拟 /
    # 个人决策), never inferred. Defaults to "economic" so every existing DAG,
    # cached or on disk, keeps meaning what it meant.
    sim_kind: SimKind = Field(default="economic")
    # Personal runs only: the profile the user confirmed on the profile card
    # ({profile, provided, options, variants, lang, summary}). None → the
    # first personal node extracts it from the question.
    personal_profile: Optional[dict] = Field(default=None)
    # Loka World 2.0 (sim_kind == "v2") optional scenario metadata.
    scope: Optional[str] = None
    slots: Optional[Dict[str, Any]] = None
    seed_label: Optional[str] = None
    video_ratio: Optional[str] = None
    sub_lang: Optional[str] = None
    nodes: List[WorkflowNode]
    edges: List[Tuple[str, str]] = Field(
        default_factory=list,
        description="(from_id, to_id) dependency pairs. Used to order "
                    "execution. For a purely linear workflow this is "
                    "just consecutive pairs of nodes.",
    )

    @property
    def total_est_minutes(self) -> int:
        """Sum of node est_minutes. Decision-point wait time isn't
        included — it's out-of-band (community/user waits)."""
        return sum(n.est_minutes for n in self.nodes)

    @field_validator("nodes")
    @classmethod
    def _node_ids_unique(cls, v):
        ids = [n.id for n in v]
        if len(ids) != len(set(ids)):
            raise ValueError("node ids must be unique")
        return v

    @field_validator("edges")
    @classmethod
    def _edges_reference_nodes(cls, v, info):
        node_ids = {n.id for n in info.data.get("nodes", [])}
        for a, b in v:
            if a not in node_ids or b not in node_ids:
                raise ValueError(
                    f"edge ({a}, {b}) references unknown node"
                )
        return v

    @field_validator("edges")
    @classmethod
    def _tool_prereqs_present_upstream(cls, v, info):
        nodes = info.data.get("nodes", [])
        if not nodes:
            return v
        by_tool = {}
        for n in nodes:
            if n.tool:
                by_tool.setdefault(n.tool, []).append(n.id)

        # Ancestors of each node, from the edge list. Presence alone is not
        # enough — a producer sitting on a parallel branch that never reaches
        # the consumer leaves the same hole at run time.
        parents = {}
        for a, b in v:
            parents.setdefault(b, set()).add(a)

        def ancestors(start):
            seen, stack = set(), list(parents.get(start, ()))
            while stack:
                cur = stack.pop()
                if cur in seen:
                    continue
                seen.add(cur)
                stack.extend(parents.get(cur, ()))
            return seen

        for n in nodes:
            for need in TOOL_PREREQS.get(n.tool or "", ()):
                producers = by_tool.get(need, [])
                if not producers:
                    raise ValueError(
                        f"node '{n.id}' uses tool '{n.tool}', which requires a "
                        f"'{need}' node — none is present. Either add one "
                        f"upstream or drop the '{n.tool}' node."
                    )
                up = ancestors(n.id)
                if not any(p in up for p in producers):
                    raise ValueError(
                        f"node '{n.id}' uses tool '{n.tool}', which requires "
                        f"'{need}' to run before it. A '{need}' node exists "
                        f"({', '.join(producers)}) but is not upstream of "
                        f"'{n.id}' — add the missing edge."
                    )
        return v

    def to_public_dict(self) -> dict:
        """Serialize for the frontend. Includes computed total_est_minutes."""
        d = self.model_dump()
        d["total_est_minutes"] = self.total_est_minutes
        return d
