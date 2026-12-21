"""
Manager Agent — plans and refines a WorkflowDAG for a user's question.

M1 scope: plan + refine only. Execution is M2.

Design:
  - plan_workflow:   question + mode + agent_count + max_rounds → DAG
  - refine_workflow: DAG + user instruction (free text) → modified DAG + diff

The Manager Agent runs on whatever LLM is configured via .env
(LLM_BASE_URL + LLM_MODEL_NAME — currently DeepSeek deepseek-v4-flash). Output
is strictly JSON; invalid JSON triggers up to MAX_RETRIES retries with a
repair hint appended to the next prompt.

The prompt gives the model a description of each available tool and a
few-shot "default" DAG so it has something to fall back to when the
question is fuzzy.
"""

from __future__ import annotations

import json
import os
import uuid
from typing import Any, Dict, List, Tuple

from pydantic import ValidationError

from ..config import Config
from ..models.workflow import (
    AVAILABLE_TOOLS,
    DecisionPoint,
    RunMode,
    WorkflowDAG,
    WorkflowNode,
)
from ..utils.llm_client import LLMClient
from ..utils.logger import get_logger

logger = get_logger("mirofish.workflow_planner")

MAX_PLAN_RETRIES = 3


# Human-readable tool descriptions shown to the Manager Agent so it knows
# when to use each one. Keep these concise — the model's context budget
# matters less than whether it picks the right tool.
TOOL_DOCS: Dict[str, str] = {
    "stakeholder_expansion": "Expand the question into a list of relevant "
        "stakeholder groups (e.g. 'fans', 'local vendors', 'airlines'). "
        "Usually the first step for any question involving multiple actors.",
    "ontology_generation": "Build a domain ontology (entity types, "
        "relations, attributes) that structures the knowledge graph.",
    "graph_construction": "Populate a Zep knowledge graph from the "
        "ontology and source documents. Produces graph_id.",
    "entity_extraction": "Extract concrete named entities from the "
        "populated graph. Produces a flat entity list.",
    "profile_generation": "Generate OASIS agent profiles (persona, goals, "
        "behaviors) from the entity list. One profile per simulated agent.",
    "simulation_run": "Run the OASIS multi-agent social-media simulation "
        "for N rounds. Produces actions.jsonl.",
    "chart_aggregation": "Aggregate the simulation actions into analytical "
        "charts (heatmap, sentiment, industry flows, etc.).",
    "report_generation": "Generate the final markdown report using a "
        "reflection-based Report Agent.",
}


# Map UI horizon code → human label used in Manager Agent prompt and
# eventually in the report / chart axes.
TIME_HORIZON_LABELS = {
    "1w":  "1 week (very short term, hour-by-hour granularity reasonable)",
    "2w":  "2 weeks (short term, daily-to-weekly aggregation)",
    "4w":  "4 weeks / 1 month (default)",
    "12w": "12 weeks / 1 quarter (medium term)",
    "52w": "52 weeks / 1 year (long term, annualized analysis)",
    "3y":  "3 years (multi-year stepped state evolution, annual carry-over)",
    "5y":  "5 years (multi-year stepped state evolution, compounding second-order feedback)",
    "10y": "10 years (decade-scale structural transformation, biennial state steps)",
}


# The Manager Agent's base system prompt. The schema section is filled in
# at call time from pydantic so it stays in sync with the actual model.
def _build_system_prompt(mode: RunMode, agent_count: int, max_rounds: int,
                          time_horizon: str = "4w",
                          confidence_level: int = 80) -> str:
    tool_list = "\n".join(f"  - {k}: {v}" for k, v in TOOL_DOCS.items())
    from .horizon_utils import parse_horizon
    horizon_desc = TIME_HORIZON_LABELS.get(time_horizon) or parse_horizon(time_horizon)["label"]
    return f"""You are Loka's Manager Agent. Given a user question, you produce a
WorkflowDAG — a plan for answering that question with multi-agent simulation.

Available tools (each corresponds to a node with type="tool"):
{tool_list}

Node types:
  - "tool": wraps one of the tools above. Set the `tool` field.
  - "single-agent": one LLM call (e.g. summarizing, extracting intent).
  - "multi-agent": multiple agents discuss and produce 2-5 candidate options.
    ONLY multi-agent nodes may have a decision_point.

Run mode: "{mode}"
  - sandbox: no human/community involvement. Don't add decision_points.
  - community: at most 2 decision_points — community votes resolve them.
  - user: up to 3 decision_points — user picks which to participate in.

Agent population: {agent_count} (for simulation_run)
Simulation rounds: {max_rounds} (for simulation_run)
Forecast horizon: {time_horizon} — {horizon_desc}.
  Frame node descriptions in terms appropriate to this window. e.g. for
  "1w" think about hourly events, for "52w" think about quarterly trends.
Confidence level: {confidence_level}% — bake this into chart_aggregation
  and report_generation nodes' descriptions when relevant. Higher
  confidence (95/99) implies wider intervals and more hedged conclusions.

Output STRICT JSON matching this schema:
{{
  "question": "...",
  "mode": "{mode}",
  "agent_count": {agent_count},
  "max_rounds": {max_rounds},
  "nodes": [
    {{
      "id": "snake_case_id",
      "name": "Short title",
      "description": "What this node does (<=300 chars)",
      "type": "tool" | "single-agent" | "multi-agent",
      "tool": "ontology_generation" | ... | null,
      "inputs": ["thing_from_earlier_node"],
      "produces": ["thing_later_nodes_can_use"],
      "decision_point": null | {{
        "question": "Which option best ...?",
        "max_options": 5,
        "timeout_sec": 300,
        "user_owns": true
      }},
      "est_minutes": 3
    }}
  ],
  "edges": [["node_a_id", "node_b_id"], ...]
}}

Rules:
  1. Use snake_case node ids.
  2. Edges must reference existing node ids. A linear pipeline is just
     consecutive pairs.
  3. Every edge (a, b) means "b consumes what a produced".
  4. decision_point is ONLY allowed on multi-agent nodes.
  5. Respect the mode's cap on decision_points:
       - sandbox:   0 (never add one)
       - community: AT MOST 2 (Moltbook rate-limits posts to 1 per 30
                    min; more than 2 decisions per run would stall for
                    hours. If you would need more, pick the 1-2 most
                    consequential and let the rest auto-resolve as
                    tool/single-agent nodes.)
       - user:      up to 3
  6. user_owns (in decision_point): only meaningful in user mode. Default to
     true so the user will be asked; set to false if the decision is minor
     enough that it can auto-resolve by agent majority. In sandbox/community
     modes this flag is ignored.
  7. Keep names short (a few words) and descriptions to a couple of sentences.
     A preference, not a limit — a longer description is accepted, and the
     description is the brief the node's agent actually works from, so say what
     the node must do rather than truncating to hit a length.
  8. The default linear DAG for complex multi-stakeholder questions is:
     stakeholders → ontology → graph_construction → entity_extraction →
     profiles → simulation → charts → report (8 nodes). The Zep knowledge
     graph is a core product surface (the live graph the user watches) —
     include graph_construction + entity_extraction BY DEFAULT. Only omit
     them when the deployment has no Zep key (the runtime will tell you).
     You may skip steps or reorder if the question doesn't need them —
     EXCEPT where rule 9 forbids it.
  9. HARD TOOL PREREQUISITES. These are not style preferences; a plan that
     breaks one is rejected and you will be asked to replan. Each required
     node must be an ANCESTOR of the node that needs it, not merely present
     somewhere in the graph.
       - report_generation  requires profile_generation AND simulation_run
       - simulation_run     requires profile_generation
       - chart_aggregation  requires simulation_run
       - profile_generation requires ontology_generation
       - entity_extraction  requires graph_construction
     Why: profile_generation is the node that creates the simulation, and
     report_generation reads that simulation's action log. A report node with
     no simulation behind it has nothing to write about and fails at run time.
     If the question genuinely needs no social simulation, that is fine —
     but then do NOT emit a report_generation node either. Answer with
     single-agent / multi-agent analysis nodes and end there.
  10. Emit ONLY the JSON object, no prose before or after."""


def _default_linear_dag(question: str, mode: RunMode,
                         agent_count: int, max_rounds: int,
                         time_horizon: str = "4w",
                         confidence_level: int = 80) -> Dict[str, Any]:
    """Fallback DAG when the Manager Agent keeps producing invalid JSON.
    Mirrors the existing pipeline_runner stages so behavior doesn't
    regress. Also used in the system prompt as a grounding example."""
    return {
        "question": question,
        "mode": mode,
        "agent_count": agent_count,
        "max_rounds": max_rounds,
        "time_horizon": time_horizon,
        "confidence_level": confidence_level,
        "nodes": [
            {"id": "build_world", "name": "Build the World",
             "description": "Instantiate the ontology into the concrete social system behind the topic — institutions, groups, transmission channels, and the influence graph — before generating any agent.",
             "type": "tool", "tool": "world_building",
             "inputs": ["ontology"], "produces": ["world"],
             "decision_point": None, "est_minutes": 1},
            {"id": "stakeholders", "name": "Stakeholder expansion",
             "description": "Identify the groups of actors relevant to the question.",
             "type": "tool", "tool": "stakeholder_expansion",
             "inputs": ["question"], "produces": ["stakeholders"],
             "decision_point": None, "est_minutes": 2},
            {"id": "ontology", "name": "Ontology generation",
             "description": "Derive the entity types and relations that structure the domain.",
             "type": "tool", "tool": "ontology_generation",
             "inputs": ["stakeholders"], "produces": ["ontology"],
             "decision_point": None, "est_minutes": 3},
            {"id": "profiles", "name": "Agent profile generation",
             "description": f"Create {agent_count} OASIS agent profiles from the world's population — each agent bound to an influence-graph node (no Zep graph required).",
             "type": "tool", "tool": "profile_generation",
             "inputs": ["world"], "produces": ["profiles"],
             "decision_point": None, "est_minutes": 5},
            {"id": "simulation", "name": "Simulation run",
             "description": f"Run {max_rounds} rounds of OASIS multi-agent simulation.",
             "type": "tool", "tool": "simulation_run",
             "inputs": ["profiles"], "produces": ["actions"],
             "decision_point": None, "est_minutes": 15},
            {"id": "charts", "name": "Chart aggregation",
             "description": "Aggregate simulation actions into analytical charts.",
             "type": "tool", "tool": "chart_aggregation",
             "inputs": ["actions"], "produces": ["charts"],
             "decision_point": None, "est_minutes": 1},
            {"id": "report", "name": "Report generation",
             "description": "Produce the final markdown report.",
             "type": "tool", "tool": "report_generation",
             "inputs": ["actions", "charts"], "produces": ["report"],
             "decision_point": None, "est_minutes": 3},
        ],
        "edges": [
            # stakeholders → ontology → build_world → profiles → …
            # build_world runs AFTER ontology so it instantiates the ontology
            # (ontology → world) and reuses the project ontology set up.
            ["stakeholders", "ontology"],
            ["ontology", "build_world"],
            ["build_world", "profiles"],
            ["profiles", "simulation"],
            ["simulation", "charts"],
            ["charts", "report"],
        ],
    }


def _new_workflow_id() -> str:
    return "wf_" + uuid.uuid4().hex[:12]


def _prepend_build_world(payload: Dict[str, Any]) -> None:
    """Force a `build_world` node into every DAG — whether the plan was
    LLM-generated or the default. The LLM planner doesn't know about the
    world-building tool, so without this the 'Build the World' stage silently
    never runs. Idempotent: skips if one is already present.

    Placement: build_world runs RIGHT AFTER ontology_generation when that stage
    exists, so it can consume the ontology (ontology → world) and reuse the
    project ontology_generation already set up. If there's no ontology stage it
    falls back to running first."""
    nodes = payload.get("nodes") or []
    if any(isinstance(n, dict) and n.get("tool") == "world_building" for n in nodes):
        return
    edges = [list(e) for e in (payload.get("edges") or [])
             if isinstance(e, (list, tuple)) and len(e) == 2]
    bw = {
        "id": "build_world", "name": "Build the World",
        "description": "Reconstruct the social system behind the topic — "
                       "institutions, groups, transmission channels, and the "
                       "influence graph — before generating any agent.",
        "type": "tool", "tool": "world_building",
        "inputs": ["question"], "produces": ["world"],
        "decision_point": None, "est_minutes": 1,
    }
    # Anchor: splice build_world RIGHT AFTER the last document-processing stage
    # that exists, so it can consume that stage's output as grounding:
    #   entity_extraction (Zep pulled real doc entities) > graph_construction >
    #   ontology_generation. When Zep is enabled, this puts build_world after
    #   entity_extraction so the world is grounded in the extracted entities.
    #   When Zep is skipped, _drop_zep_stages (which runs next) removes those two
    #   stages and bridges — collapsing this back to ontology → build_world.
    _by_tool = {}
    for n in nodes:
        if isinstance(n, dict) and n.get("tool"):
            _by_tool.setdefault(n["tool"], n.get("id"))
    anchor = (_by_tool.get("entity_extraction") or _by_tool.get("graph_construction")
              or _by_tool.get("ontology_generation"))
    if anchor:
        # Splice build_world between the anchor and its successors:
        #   anchor → build_world → (former successors)
        succ = [(a, b) for a, b in edges if a == anchor]
        rest = [[a, b] for a, b in edges if a != anchor]
        payload["nodes"] = nodes + [bw]
        payload["edges"] = (rest + [[anchor, "build_world"]]
                            + [["build_world", b] for _, b in succ])
    else:
        node_ids = [n.get("id") for n in nodes if isinstance(n, dict) and n.get("id")]
        targets = {b for _, b in edges}
        entries = [nid for nid in node_ids if nid not in targets] or node_ids[:1]
        payload["nodes"] = [bw] + nodes
        payload["edges"] = [["build_world", nid] for nid in entries] + edges


def _drop_zep_stages(payload: Dict[str, Any]) -> None:
    """When LOKA_SKIP_ZEP is set, remove ONLY the slow Zep-cloud graph stages
    (graph_construction + entity_extraction) and reconnect edges around them.
    These two are the ~40-min bottleneck.

    ontology_generation is deliberately KEPT: it's a fast local LLM step that
    also does essential project setup (mints project_id, stores the requirement
    and extracted text) which everything downstream depends on. build_world then
    consumes that ontology to construct the world. Off by default."""
    import os as _os
    if (_os.environ.get("LOKA_SKIP_ZEP") or "").lower() not in ("1", "true", "yes"):
        return
    nodes = payload.get("nodes") or []
    edges = [tuple(e) for e in (payload.get("edges") or [])
             if isinstance(e, (list, tuple)) and len(e) == 2]
    drop = {n.get("id") for n in nodes if isinstance(n, dict)
            and n.get("tool") in ("graph_construction", "entity_extraction")}
    if not drop:
        return
    succs: Dict[str, list] = {}
    for a, b in edges:
        succs.setdefault(a, []).append(b)

    def _nearest_kept(x: str, seen: set) -> set:
        """Nearest non-dropped descendants of x, tunnelling through dropped
        nodes (handles chains like graph→entity→profiles)."""
        if x not in drop:
            return {x}
        out: set = set()
        for nxt in succs.get(x, []):
            if nxt in seen:
                continue
            seen.add(nxt)
            out |= _nearest_kept(nxt, seen)
        return out

    new_edges: list = []
    for a, b in edges:
        if a in drop:
            continue                     # a's outgoing gets bridged via its own predecessors
        for tgt in _nearest_kept(b, set()):
            if [a, tgt] not in new_edges:
                new_edges.append([a, tgt])
    payload["nodes"] = [n for n in nodes
                        if not (isinstance(n, dict) and n.get("id") in drop)]
    payload["edges"] = new_edges


def _parse_and_validate(raw: Dict[str, Any], workflow_id: str) -> WorkflowDAG:
    """Coerce the raw LLM output dict into a WorkflowDAG, raising
    ValidationError if it's malformed."""
    payload = dict(raw)
    payload["workflow_id"] = workflow_id
    _prepend_build_world(payload)
    _drop_zep_stages(payload)
    dag = WorkflowDAG.model_validate(payload)
    dag = _strip_zep_nodes_without_key(dag)
    return _fix_dependencies(dag)


def _strip_zep_nodes_without_key(dag: WorkflowDAG) -> WorkflowDAG:
    """Deterministically enforce the lite path when there is no Zep key.

    The system prompt asks the planner to omit graph_construction on keyless
    deployments (RUNTIME NOTE), but that is advisory — the LLM sometimes
    plans the node anyway, and it can only fail at runtime (/api/graph/build
    500s without a key). Dropping graph_construction here leaves any
    entity_extraction orphaned; _fix_dependencies drops and rewires that.
    """
    if (os.environ.get("ZEP_API_KEY") or "").strip():
        return dag
    doomed = {n.id for n in dag.nodes if n.tool == "graph_construction"}
    if not doomed:
        return dag
    logger.warning(
        f"no ZEP_API_KEY — dropping graph node(s) {sorted(doomed)} from the "
        f"planned DAG (lite mode)."
    )
    return _drop_and_rewire(dag, doomed)


def _fix_dependencies(dag: WorkflowDAG) -> WorkflowDAG:
    """Repair cross-node dependencies the Pydantic schema can't catch.

    entity_extraction consumes the graph_id that graph_construction produces
    (workflow_nodes.handle_entity_extraction requires ctx.graph_id). The LLM
    planner sometimes emits entity_extraction WITHOUT a preceding
    graph_construction — which used to blow the whole run up at runtime
    ("entity_extraction requires graph_id"). The node handler now degrades
    gracefully, but a dangling entity_extraction node is dead weight in the
    timeline, so drop it here and rewire its edges so the DAG stays connected.
    """
    tools = {n.id: n.tool for n in dag.nodes}
    has_graph_build = any(t == "graph_construction" for t in tools.values())
    if has_graph_build:
        return dag
    orphan_ids = {nid for nid, t in tools.items() if t == "entity_extraction"}
    if not orphan_ids:
        return dag

    logger.warning(
        f"planner emitted entity_extraction without graph_construction "
        f"({sorted(orphan_ids)}); dropping the orphan node(s) and rewiring."
    )
    return _drop_and_rewire(dag, orphan_ids)


def _drop_and_rewire(dag: WorkflowDAG, drop_ids: set) -> WorkflowDAG:
    """Remove nodes from the DAG, bridging predecessors to successors.

    For each dropped node O, connect every predecessor P (edge P->O) to
    every successor S (edge O->S) so the chain isn't broken, then drop all
    edges touching O and O itself.
    """
    kept_nodes = [n for n in dag.nodes if n.id not in drop_ids]
    new_edges: list = []
    for o in drop_ids:
        preds = [a for (a, b) in dag.edges if b == o and a not in drop_ids]
        succs = [b for (a, b) in dag.edges if a == o and b not in drop_ids]
        for p in preds:
            for s in succs:
                new_edges.append((p, s))
    # Keep edges that don't touch any dropped node, plus the bridged ones.
    for (a, b) in dag.edges:
        if a in drop_ids or b in drop_ids:
            continue
        new_edges.append((a, b))
    # De-dup while preserving order.
    seen = set()
    deduped = []
    for e in new_edges:
        key = tuple(e)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(e)

    return dag.model_copy(update={"nodes": kept_nodes, "edges": deduped})


def plan_workflow(
    question: str,
    mode: RunMode = "sandbox",
    agent_count: int = 2000,
    max_rounds: int = 40,
    *,
    time_horizon: str = "4w",
    confidence_level: int = 80,
    scenario_mode: str = Config.DEFAULT_SCENARIO_MODE,
    economic_models: list | None = None,
    analysis_focus: list | None = None,
    llm: LLMClient | None = None,
) -> WorkflowDAG:
    """Ask the Manager Agent to plan a workflow for `question`.

    Retries on invalid JSON or schema-validation failure. If all retries
    fail, falls back to the default linear DAG so the caller always gets
    something runnable.

    `time_horizon` and `confidence_level` are passed through to the DAG
    so downstream nodes (chart_aggregator, ReportAgent) can read them.
    `scenario_mode` controls how many outcome paths the report narrates;
    `economic_models` is a list of methodology hints (e.g. ["io","cge"])
    that ReportAgent will reference in its methodology section.
    """
    economic_models = list(economic_models or [])
    analysis_focus = list(analysis_focus or [])
    client = llm or LLMClient()
    system = _build_system_prompt(mode, agent_count, max_rounds,
                                    time_horizon=time_horizon,
                                    confidence_level=confidence_level)
    # Zep availability check — graph nodes are default-on, but a deployment
    # without a key must not plan nodes that can only fail.
    import os as _os
    if not (_os.environ.get("ZEP_API_KEY") or "").strip():
        system += ("\nRUNTIME NOTE: this deployment has NO Zep key — OMIT "
                   "graph_construction and entity_extraction from the DAG.")
    # Append the new hints as a short addendum so existing prompt text
    # stays unchanged. Keeps the planner's deterministic schema-output
    # behaviour while feeding the additional context.
    # Against the constant, not a literal — a hardcoded "dual" here would
    # invert when the default moved, appending a scenario addendum to every
    # ordinary plan and omitting it from the one case that needs it.
    if (scenario_mode != Config.DEFAULT_SCENARIO_MODE
            or economic_models or analysis_focus):
        addendum = ["\n\nAdditional planning context:"]
        if scenario_mode == "single":
            addendum.append("  - Scenario mode: SINGLE — describe one most-likely outcome path only.")
        elif scenario_mode == "triple":
            addendum.append("  - Scenario mode: TRIPLE — narrate Bull / Base / Bear paths in Scenario Analysis.")
        else:
            addendum.append("  - Scenario mode: DUAL — narrate optimistic + pessimistic paths.")
        if economic_models:
            _names = {
                "io": "Input-Output", "cge": "CGE",
                "mc": "Monte Carlo", "dsge": "DSGE", "var": "VAR / Bayesian VAR",
            }
            human = ", ".join(_names.get(m, m.upper()) for m in economic_models)
            addendum.append(f"  - Economic models requested: {human}. "
                            f"ReportAgent will reference these methodologies "
                            f"in the methodology section.")
        if analysis_focus:
            _focus_names = {
                "economic": "Economic impact", "risk": "Risk & resilience",
                "strategy": "Strategy & decisions", "social": "Social & distribution",
                "markets": "Markets & capital", "stakeholders": "Stakeholder behavior",
                "policy": "Policy & regulation",
            }
            human = ", ".join(_focus_names.get(f, f) for f in analysis_focus)
            addendum.append(f"  - Analysis focus: {human}. Weight the workflow "
                            f"and report toward these dimensions — the simulation "
                            f"topics and report sections should emphasise them.")
        system = system + "\n".join(addendum)
    user = f"Question: {question.strip()}\n\nProduce the WorkflowDAG JSON now."

    workflow_id = _new_workflow_id()
    last_error: str | None = None
    last_raw: str | None = None

    for attempt in range(1, MAX_PLAN_RETRIES + 1):
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        if last_error:
            # The rejected output goes back as an assistant turn. Without it the
            # retry was two consecutive user messages, the second one saying
            # "your previous output failed validation" about something that was
            # nowhere in the conversation — these calls are stateless. A model
            # once answered that literally ("I don't have access to previous
            # outputs... in this conversation") and burned the whole attempt on
            # a clarifying question. Given the actual text, it has something to
            # repair rather than a phantom to guess at.
            if last_raw:
                messages.append({"role": "assistant", "content": last_raw})
                messages.append({
                    "role": "user",
                    "content": f"That output failed validation:\n{last_error}\n"
                               f"Return the corrected JSON object only — no prose.",
                })
            else:
                messages.append({
                    "role": "user",
                    "content": f"A previous attempt at this task failed with: "
                               f"{last_error}\nAvoid that. Return the JSON "
                               f"object only — no prose.",
                })
        try:
            raw = client.chat_json(messages=messages, temperature=0.4,
                                    max_tokens=4096)
            try:
                last_raw = json.dumps(raw, ensure_ascii=False)[:6000]
            except Exception:  # noqa: BLE001
                last_raw = None
            # Force the user-specified horizon/confidence onto the DAG
            # rather than trusting whatever the LLM included — those are
            # strictly user inputs, not part of the planning decision.
            raw["time_horizon"] = time_horizon
            raw["confidence_level"] = confidence_level
            # Same logic for new fields — these are user inputs, not
            # planning decisions, so we overwrite whatever the LLM put.
            raw["scenario_mode"] = scenario_mode
            raw["economic_models"] = economic_models
            raw["analysis_focus"] = analysis_focus
            dag = _parse_and_validate(raw, workflow_id)
            logger.info(f"planned workflow {workflow_id} on attempt {attempt} "
                        f"({len(dag.nodes)} nodes, est {dag.total_est_minutes}m)")
            return dag
        except (ValueError, ValidationError) as e:
            last_error = str(e)[:500]
            logger.warning(
                f"plan attempt {attempt}/{MAX_PLAN_RETRIES} failed: {last_error}"
            )

    logger.error(f"all {MAX_PLAN_RETRIES} plan attempts failed; using default DAG")
    default = _default_linear_dag(question, mode, agent_count, max_rounds,
                                    time_horizon=time_horizon,
                                    confidence_level=confidence_level)
    default["scenario_mode"] = scenario_mode
    default["economic_models"] = economic_models
    default["analysis_focus"] = analysis_focus
    return _parse_and_validate(default, workflow_id)


def plan_personal_dag(question: str, *, mode: RunMode = "sandbox",
                      personal_profile: dict | None = None) -> WorkflowDAG:
    """The fixed DAG for a personal-decision run (sim_kind == "personal").

    No Manager Agent, no LLM: the steps are always the same four, and running
    the economic planner here is exactly how a personal question used to end up
    as a macro simulation. Built directly with model_validate, so none of the
    economic post-processing (_prepend_build_world, Zep stage pruning) applies.
    agent_count / max_rounds are schema placeholders — nothing reads them."""
    from .personal.decision_model import clamp_sim

    nodes = [
        {"id": "self_world", "name": "Build the person's world", "type": "tool",
         "tool": "self_world_building", "est_minutes": 1, "produces": ["self_world"],
         "description": "Read the person's profile from the question (or the confirmed "
                        "profile card) and reconstruct the small world around them: "
                        "people, organisations, market and the variables that move "
                        "their odds."},
        {"id": "assumptions", "name": "Set the assumptions", "type": "tool",
         "tool": "decision_assumptions", "est_minutes": 1, "produces": ["assumptions"],
         "description": "Base rates and payoffs the model runs on, each with a range "
                        "and a source (web search when available, else model estimate)."},
        {"id": "agents", "name": "Agents play it out", "type": "tool",
         "tool": "life_agents", "est_minutes": 3, "produces": ["life_agents"],
         "description": "The person and the people / organisations around them act "
                        "round by round in storylines drawn from the model; their "
                        "typed choices move the assumptions within their ranges."},
        {"id": "engine", "name": "Simulate parallel lives", "type": "tool",
         "tool": "decision_engine", "est_minutes": 1, "produces": ["decision"],
         "description": "Monte Carlo: 10,000 lives per option and per what-if, "
                        "flip points and the closed-form check."},
        {"id": "report", "name": "Write the decision report", "type": "tool",
         "tool": "decision_report", "est_minutes": 1, "produces": ["report"],
         "description": "Conditional conclusion, outcomes per option, what reverses "
                        "it, the agents' storylines and what-ifs. Every number from code."},
    ]
    sim = (personal_profile or {}).get("sim") if isinstance(personal_profile, dict) else None
    sim = sim if isinstance(sim, dict) else {}
    return WorkflowDAG.model_validate({
        "workflow_id": _new_workflow_id(),
        "question": question,
        "mode": mode,
        "agent_count": clamp_sim(sim)["agents"],
        "max_rounds": max(1, min(8, int(sim.get("rounds") or 6))),
        "sim_kind": "personal",
        "personal_profile": personal_profile or None,
        "nodes": nodes,
        "edges": [["self_world", "assumptions"], ["assumptions", "agents"],
                  ["agents", "engine"], ["engine", "report"]],
    })


def plan_v2_dag(
    question: str,
    mode: RunMode = "sandbox",
    agent_count: int = 100,
    max_rounds: int = 6,
    time_horizon: str = "12w",
    economic_models: list | None = None,
    scope: str = "world",
    slots: dict | None = None,
    seed_label: str = "",
    doc_text: str | None = None,
    topic_analysis: dict | None = None,
    video_ratio: str = "16:9",
    sub_lang: str = "bi",
) -> WorkflowDAG:
    """Fixed 4-node pure-Python DAG for Loka World 2.0 (sim_kind == 'v2').

    Zero LLM planning wait, zero OASIS dependency:
      v2_world_setup -> v2_quant_models -> v2_agent_sim -> v2_verdict_report
    """
    from .horizon_utils import normalize_horizon

    norm_horizon = normalize_horizon(time_horizon or "12w", default="12w", strict=False) or "12w"
    clamped_agents = max(10, min(500, int(agent_count or 100)))
    clamped_rounds = max(2, min(24, int(max_rounds or 6)))
    clean_models = [
        str(m).lower().strip()
        for m in (economic_models or [])
        if str(m).lower().strip() in ("io", "cge", "mc", "dsge", "var")
    ]
    if not clean_models:
        clean_models = ["io", "cge"]
    clean_scope = str(scope or "world").lower().strip()
    if clean_scope not in ("personal", "org", "world"):
        clean_scope = "world"

    models_txt = ", ".join(m.upper() for m in clean_models)
    nodes = [
        {
            "id": "v2_world",
            "name": "Build V2 World Model",
            "description": "Extract core institutions, affected cohorts, candidate plans, and causal parameters grounded in the scenario and reference materials.",
            "type": "tool",
            "tool": "v2_world_setup",
            "inputs": ["question"],
            "produces": ["v2_world"],
            "decision_point": None,
            "est_minutes": 1,
        },
        {
            "id": "v2_quant",
            "name": "Quantitative Economic Solvers",
            "description": f"Run pure-Python numerical solvers ({models_txt}), 5-level buffer sensitivity grid (0%-100%), and round-by-round equilibrium trajectory.",
            "type": "tool",
            "tool": "v2_quant_models",
            "inputs": ["v2_world"],
            "produces": ["v2_quant"],
            "decision_point": None,
            "est_minutes": 1,
        },
        {
            "id": "v2_sim",
            "name": "Multi-Agent Sandbox",
            "description": f"Spawn {clamped_agents} stakeholder agents and run {clamped_rounds} rounds of concurrent bilingual debates anchored to quantitative round KPIs.",
            "type": "tool",
            "tool": "v2_agent_sim",
            "inputs": ["v2_world", "v2_quant"],
            "produces": ["v2_trajectory", "actions"],
            "decision_point": None,
            "est_minutes": 1,
        },
        {
            "id": "v2_report",
            "name": "Bilingual Verdict & 6-Section Report",
            "description": "Synthesize the bilingual (ZH + EN) V2 verdict, 6-section structured report, storyboard scenes, and publication copy grounded in solver outputs.",
            "type": "tool",
            "tool": "v2_verdict_report",
            "inputs": ["v2_world", "v2_quant", "v2_trajectory"],
            "produces": ["report", "verdict"],
            "decision_point": None,
            "est_minutes": 1,
        },
    ]

    return WorkflowDAG.model_validate({
        "workflow_id": _new_workflow_id(),
        "question": question,
        "mode": mode,
        "agent_count": clamped_agents,
        "max_rounds": clamped_rounds,
        "time_horizon": norm_horizon,
        "economic_models": clean_models,
        "doc_text": doc_text or None,
        "topic_analysis": topic_analysis or None,
        "sim_kind": "v2",
        "scope": clean_scope,
        "slots": slots if isinstance(slots, dict) else None,
        "seed_label": (seed_label or "").strip()[:200] or None,
        "video_ratio": (video_ratio or "16:9").strip(),
        "sub_lang": (sub_lang or "bi").strip(),
        "nodes": nodes,
        "edges": [
            ["v2_world", "v2_quant"],
            ["v2_quant", "v2_sim"],
            ["v2_sim", "v2_report"],
        ],
    })


def refine_workflow(
    dag: WorkflowDAG,
    instruction: str,
    *,
    llm: LLMClient | None = None,
) -> Tuple[WorkflowDAG, List[str]]:
    """Apply a user's free-text instruction to an existing DAG.

    Returns (new_dag, diff_lines) where diff_lines is a human-readable
    summary of what changed — computed by comparing node ids before/after,
    not produced by the LLM (to avoid hallucination).
    """
    client = llm or LLMClient()
    mode = dag.mode

    system = _build_system_prompt(mode, dag.agent_count, dag.max_rounds)
    user = (
        f"Existing workflow (JSON):\n{dag.model_dump_json(indent=2)}\n\n"
        f"User instruction: {instruction.strip()}\n\n"
        f"Apply the instruction and output the full updated WorkflowDAG JSON. "
        f"Keep existing node ids where possible; only change what the "
        f"instruction asks for. Output JSON only."
    )

    last_error: str | None = None
    for attempt in range(1, MAX_PLAN_RETRIES + 1):
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        if last_error:
            messages.append({
                "role": "user",
                "content": f"Your previous output failed validation: {last_error}\n"
                           f"Please output corrected JSON only.",
            })
        try:
            raw = client.chat_json(messages=messages, temperature=0.3,
                                    max_tokens=4096)
            new_dag = _parse_and_validate(raw, dag.workflow_id)
            diff = _diff_dags(dag, new_dag)
            logger.info(f"refined workflow {dag.workflow_id} on attempt {attempt} "
                        f"({len(diff)} changes)")
            return new_dag, diff
        except (ValueError, ValidationError) as e:
            last_error = str(e)[:500]
            logger.warning(
                f"refine attempt {attempt}/{MAX_PLAN_RETRIES} failed: {last_error}"
            )

    raise RuntimeError(
        f"refine_workflow failed after {MAX_PLAN_RETRIES} attempts: {last_error}"
    )


def _diff_dags(old: WorkflowDAG, new: WorkflowDAG) -> List[str]:
    """Produce a short, human-readable summary of changes between two DAGs.
    Intentionally simple — precise diffing can come later."""
    old_ids = {n.id for n in old.nodes}
    new_ids = {n.id for n in new.nodes}
    added = new_ids - old_ids
    removed = old_ids - new_ids
    kept = old_ids & new_ids

    diff: List[str] = []
    for nid in sorted(removed):
        diff.append(f"removed: {nid}")
    for nid in sorted(added):
        node = next(n for n in new.nodes if n.id == nid)
        diff.append(f"added: {nid} ({node.name})")
    for nid in sorted(kept):
        o = next(n for n in old.nodes if n.id == nid)
        n = next(n for n in new.nodes if n.id == nid)
        if o.model_dump() != n.model_dump():
            diff.append(f"modified: {nid}")
    return diff
