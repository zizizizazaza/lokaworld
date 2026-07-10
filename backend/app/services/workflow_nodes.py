"""
Node handlers for the workflow executor (M2).

Each AVAILABLE_TOOL in models/workflow.py maps to one handler here. A
handler takes a NodeContext (mutable state carried between nodes) plus
the WorkflowNode spec, performs the work (usually by self-calling the
Flask endpoints already used by pipeline_runner), and mutates the
context so later nodes can consume its outputs.

This file deliberately duplicates some HTTP sequences from
pipeline_runner.py instead of refactoring pipeline_runner. Reason: the
demo path at /api/project/run is the most-tested entry point, and M2
is not the right time to refactor critical code. A later milestone can
collapse the two.

Single-agent and multi-agent node handlers are minimal in M2 — they run
a single LLM call each, using the node's description as the prompt and
persisting the output as an artifact. Decision points (which require
agent voting, a pause, and a resolver) land in M3.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import requests

from ..models.workflow import WorkflowNode
from ..utils.logger import get_logger
from .multi_agent_discussion import DiscussionResult, run_discussion

logger = get_logger("mirofish.workflow_nodes")

# Progress callback shape: (node_id, local_pct 0..100, message)
NodeProgress = Callable[[str, int, str], None]

# Signature: (DiscussionResult, timeout_sec) -> chosen Option.id
DecisionRequester = Callable[[DiscussionResult, int], str]

# Signature: (DiscussionResult, timeout_sec) -> (chosen Option.id, community_result_dict|None)
# community_result_dict carries votes/post_url/source for display.
CommunityResolver = Callable[
    [DiscussionResult, int], "tuple[str, Optional[Dict[str, Any]]]"
]


@dataclass
class NodeContext:
    """Shared state threaded through handlers.

    The fields in the "produces" section start as None and get populated
    as earlier nodes finish. Later nodes that list these in their
    `inputs` can rely on them being set (validated by the executor
    before dispatch).
    """
    run_dir: Path
    requirement: str
    backend_url: str
    agent_count: int
    max_rounds: int
    mode: str = "sandbox"            # sandbox | community | user
    doc_path: Optional[Path] = None  # expanded stakeholder md, if available
    progress: Optional[NodeProgress] = None
    poll_interval: float = 3.0
    # i18n locale to attach to internal HTTP calls (Accept-Language).
    # Each /api/* endpoint we call here spawns its OWN background thread
    # whose locale comes from this header — without it, those threads
    # default to 'zh' and emit Chinese status messages back to us even
    # when the originating run was English. Populated by the executor
    # from the request that started the run.
    locale: Optional[str] = None
    # User-configured display + methodology preferences. These flow
    # through to chart_aggregator (CI band width, x-axis label) and to
    # ReportAgent (Scenario Analysis structure, methodology references).
    time_horizon: Optional[str] = None
    confidence_level: Optional[int] = None
    scenario_mode: str = "dual"
    economic_models: List[str] = field(default_factory=list)
    # Plain-text content extracted from the user's uploaded document
    # (see /api/project/extract-doc-text). When non-empty, the
    # stakeholder_expansion node forwards it as extra_context to the
    # stakeholder_expander LLM call so the generated stakeholder map is
    # grounded in the user's actual data instead of being pure
    # inference from the scenario question alone.
    doc_text: Optional[str] = None
    # M3: callback the executor provides so the multi-agent handler can
    # pause the run and wait for a user decision. If None (e.g. the
    # handler is invoked outside the executor), handlers fall back to
    # agent majority without pausing.
    request_decision: Optional[DecisionRequester] = None
    # M4: callback that posts a decision to Moltbook, polls upvote counts,
    # and returns (winner option id, community_result_dict). Used in
    # community mode. If None (e.g. MOLTBOOK_API_KEY missing), community
    # mode degrades to agent majority silently.
    resolve_community: Optional[CommunityResolver] = None
    # Timeline event emitter (executor sets this). Handlers call
    # ctx.emit_event(type, data) at semantically meaningful moments
    # (stakeholder identified, ontology relation extracted, agent batch
    # spawned, simulation round action) so the frontend can render the
    # simulation page incrementally — no Taylor mock fallback.
    emit_event_cb: Optional[Callable[[str, Dict[str, Any], Optional[str]], None]] = None
    # Cancel checkpoint — long-running handlers (multi-round simulations,
    # report-section iteration loops) should call ctx.is_cancelled()
    # between iterations and raise/return if it's True so the user's
    # Cancel button stops the run within seconds instead of waiting for
    # the next inter-node checkpoint (which could be minutes away during
    # the longest section). None outside the executor (handlers invoked
    # in unit tests just keep going).
    is_cancelled: Optional[Callable[[], bool]] = None

    # Populated by handlers as they run
    project_id: Optional[str] = None
    graph_id: Optional[str] = None
    simulation_id: Optional[str] = None
    report_id: Optional[str] = None
    report_markdown: Optional[str] = None
    population_id: Optional[str] = None
    survey_id: Optional[str] = None

    # Optional specs for the population/survey tools, set by the DAG/executor.
    # A tool node is a graceful no-op when its spec is absent.
    population_spec: Optional[Dict[str, Any]] = None
    survey_spec: Optional[Dict[str, Any]] = None

    # Per-node id used by emit_event when the handler doesn't pass one;
    # set by dispatch_node before invoking each handler.
    _current_node_id: Optional[str] = None

    # Arbitrary artifacts keyed by produces-name (for single/multi-agent
    # nodes whose outputs aren't one of the structured fields above).
    artifacts: Dict[str, Any] = field(default_factory=dict)

    def emit(self, node_id: str, pct: int, msg: str) -> None:
        if self.progress:
            self.progress(node_id, pct, msg)

    def emit_event(self, event_type: str, data: Dict[str, Any],
                   node_id: Optional[str] = None) -> None:
        """Append a structured timeline event for the frontend's
        progressive renderer. Safe no-op when emit_event_cb isn't set
        (e.g. handlers invoked outside the executor)."""
        if self.emit_event_cb is None:
            return
        try:
            self.emit_event_cb(
                event_type, data or {},
                node_id or self._current_node_id,
            )
        except Exception as e:
            logger.warning(f"emit_event {event_type} dropped: {e}")

    def save(self, filename: str, content: Any) -> None:
        p = self.run_dir / filename
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, (dict, list)):
            p.write_text(json.dumps(content, ensure_ascii=False, indent=2),
                         encoding="utf-8")
        else:
            p.write_text(str(content), encoding="utf-8")

    def _i18n_headers(self) -> Dict[str, str]:
        """Forward the run's locale on every internal call so downstream
        endpoints' background threads emit messages in the same language
        the user sees."""
        return {'Accept-Language': self.locale or 'zh'}

    def get(self, route: str, **kwargs) -> Dict:
        merged_headers = self._i18n_headers()
        if 'headers' in kwargs and isinstance(kwargs['headers'], dict):
            merged_headers.update(kwargs.pop('headers'))
        r = requests.get(f"{self.backend_url}{route}", timeout=120,
                         headers=merged_headers, **kwargs)
        r.raise_for_status()
        return r.json()

    def post_json(self, route: str, body: Dict) -> Dict:
        r = requests.post(f"{self.backend_url}{route}", json=body, timeout=600,
                          headers=self._i18n_headers())
        r.raise_for_status()
        return r.json()


# ------------------------------------------------------------------ Tool handlers


def handle_stakeholder_expansion(ctx: NodeContext, node: WorkflowNode) -> None:
    """Expand the requirement into a rich stakeholder markdown doc.

    Mirrors pipeline_runner's Stage 0. If expansion fails, we fall back
    to synthesizing a minimal input doc so downstream nodes still have
    something to consume.

    Both smoke-test and production runs go through this same path —
    the earlier smoke-test branch (4 axes / shorter max_tokens / skipped
    keyword extractor) was removed for behaviour parity.
    """
    ctx.emit(node.id, 0, "Expanding stakeholder map...")
    from . import stakeholder_expander  # local import: heavy deps

    # Run the keyword extractor in PARALLEL with the stakeholder axes.
    # Sequentially these were ~60s + ~20s = ~80s; in parallel the
    # keyword call (~20s) finishes inside the axes' wait window so we
    # only pay the axes' time. The keyword extractor accepts an
    # optional stakeholder context but works fine without it (slightly
    # less scenario-specific keywords; chart_aggregator falls back
    # gracefully). Trading a small keyword-quality dip for ~20s
    # end-to-end is the right call.
    import concurrent.futures as _cf
    _kw_future = None
    _kw_executor = None
    try:
        from . import keyword_extractor
        _kw_executor = _cf.ThreadPoolExecutor(max_workers=1)
        _kw_future = _kw_executor.submit(
            keyword_extractor.extract_keywords,
            ctx.requirement,
            "",  # no stakeholder context — see comment above
        )
    except Exception as e:
        logger.warning(f"{node.id} keyword extractor schedule failed: {e}")

    try:
        # When the user uploaded a document on the Scenario page, its
        # extracted text rides in ctx.doc_text and gets injected here
        # as extra_context — the LLM uses it to ground the stakeholder
        # list in the user's actual data. Trim to ~6000 chars so we
        # don't blow past the prompt budget on huge spreadsheets.
        _extra = (ctx.doc_text or "").strip()
        if _extra:
            _extra = _extra[:6000]
            logger.info(
                f"{node.id} using uploaded doc_text ({len(_extra)} chars) "
                f"as stakeholder context"
            )
        expanded_md = stakeholder_expander.expand_parallel(
            requirement=ctx.requirement,
            extra_context=_extra,
        )
    except Exception as e:
        logger.warning(f"{node.id} stakeholder expansion failed: {e}; "
                       f"falling back to synthesized doc")
        expanded_md = (
            f"# Analysis Brief\n\n"
            f"## Prediction Requirement\n{ctx.requirement}\n\n"
            f"## Context\nStakeholder expansion failed; derive the graph "
            f"directly from the requirement above."
        )

    path = ctx.run_dir / "_00_stakeholders.md"
    path.write_text(expanded_md, encoding="utf-8")
    ctx.save("_00_stakeholders_meta.json", {
        "char_count": len(expanded_md),
        "line_count": len(expanded_md.splitlines()),
    })
    ctx.doc_path = path

    # Emit stakeholder events for the simulation page's L1 layer.
    # Parse the markdown for `## <Role>` headers (the expander emits one
    # section per stakeholder group). Cap at 12 to avoid swamping the UI.
    # 0.35s pacing gives a typewriter-like feel; the frontend's
    # event_pacer further throttles to ~150ms/item.
    for sh in _parse_stakeholders_from_md(expanded_md, max_count=12):
        ctx.emit_event("stakeholder_added", sh)
        time.sleep(0.35)

    # Collect the keyword extractor's result. By the time we reach here
    # the axes have already completed (typically 60s+) so the keyword
    # extractor (~20s) will almost always be done — we just block to
    # collect, no extra wait time in the common case.
    if _kw_future is not None:
        try:
            raw_kw = _kw_future.result(timeout=30)
            kw = keyword_extractor.normalize_keywords(raw_kw)
            if kw:
                ctx.save("_keywords.json", kw)
        except Exception as e:
            logger.warning(f"{node.id} keyword extraction skipped: {e}")
        finally:
            try:
                if _kw_executor is not None:
                    _kw_executor.shutdown(wait=False)
            except Exception:
                pass

    ctx.emit(node.id, 100, "Stakeholder map ready")


def _parse_stakeholders_from_md(md: str, max_count: int = 12):
    """Extract stakeholder entries from the expanded markdown.

    Handles both `## Heading` and `### Heading` levels — the expander
    is allowed to use either. Skips meta sections like 'Overview',
    'Context', 'Summary'. For each role, capture the next 1-2 lines of
    flavor text as a summary.
    """
    import re
    SKIP = {"overview", "context", "summary", "background",
            "introduction", "analysis brief", "prediction requirement"}
    lines = md.splitlines()
    out = []
    i = 0
    while i < len(lines) and len(out) < max_count:
        m = re.match(r"^(#{2,3})\s+(.+?)\s*$", lines[i])
        if m:
            title = m.group(2).strip()
            if title.lower().rstrip(":") not in SKIP and len(title) <= 80:
                # Grab next non-empty / non-header line as summary
                summary = ""
                for j in range(i + 1, min(i + 8, len(lines))):
                    s = lines[j].strip()
                    if not s or s.startswith("#"):
                        continue
                    summary = s.lstrip("-•* ").strip()[:200]
                    break
                out.append({
                    "name": title,
                    "summary": summary,
                })
        i += 1
    return out


def handle_ontology_generation(ctx: NodeContext, node: WorkflowNode) -> None:
    """Call /api/graph/ontology/generate with the stakeholder doc."""
    ctx.emit(node.id, 0, "Generating ontology...")

    # If stakeholder expansion ran, ctx.doc_path points at the expanded
    # doc. Otherwise synthesize a minimal doc inline.
    if ctx.doc_path is None or not ctx.doc_path.exists():
        fallback = ctx.run_dir / "_input_fallback.md"
        fallback.write_text(
            f"# Analysis Brief\n\n## Requirement\n{ctx.requirement}",
            encoding="utf-8",
        )
        ctx.doc_path = fallback

    with open(ctx.doc_path, "rb") as f:
        files = {"files": (ctx.doc_path.name, f, "application/octet-stream")}
        data = {
            "simulation_requirement": ctx.requirement,
            "project_name": ctx.requirement[:60] or "Workflow",
        }
        r = requests.post(
            f"{ctx.backend_url}/api/graph/ontology/generate",
            files=files, data=data, timeout=600,
        )
    r.raise_for_status()
    body = r.json()
    if not body.get("success"):
        raise RuntimeError(f"ontology generation failed: {body.get('error')}")

    onto = body["data"]
    ctx.save("00_ontology.json", onto)
    project_id = onto.get("project_id") or onto.get("projectId")
    if not project_id:
        raise RuntimeError("ontology response missing project_id")
    ctx.project_id = project_id

    # Emit ontology entity types + edge types so the L1 schema layer can
    # draw the abstract type-level graph (before any concrete agents
    # exist). Color each entity type so downstream agent_spawned events
    # can reuse the same hue for visual continuity.
    #
    # The API returns shape: {ontology: {entity_types: [], edge_types: []}, ...}
    # Old code looked at top-level keys → found nothing. Peel into the
    # nested 'ontology' key first, then fallback to top-level for safety.
    onto_root = onto.get("ontology") if isinstance(onto.get("ontology"), dict) else onto
    onto_entities = (onto_root.get("entity_types")
                     or onto_root.get("entities") or [])
    onto_edges = (onto_root.get("edge_types")
                  or onto_root.get("edges")
                  or onto_root.get("relations") or [])
    type_colors = ["#34D399", "#60A5FA", "#FBBF24", "#F472B6", "#A78BFA",
                   "#FB7185", "#22D3EE", "#FACC15", "#94A3B8", "#10B981"]
    for i, ent in enumerate(onto_entities[:10]):
        if not isinstance(ent, dict):
            continue
        ctx.emit_event("ontology_entity_type", {
            "name": ent.get("name") or ent.get("type") or f"Type_{i}",
            "description": (ent.get("description") or "")[:200],
            "color": type_colors[i % len(type_colors)],
        })
        time.sleep(0.25)  # paced emit so frontend renders one-by-one
    # Edge spec can carry one OR multiple (source, target) pairs in
    # source_targets — emit one ontology_relation_type event per pair.
    relation_count = 0
    for ed in onto_edges:
        if not isinstance(ed, dict):
            continue
        label = ed.get("name") or ed.get("label") or "RELATES_TO"
        pairs = ed.get("source_targets")
        if isinstance(pairs, list) and pairs:
            for pair in pairs:
                if not isinstance(pair, dict):
                    continue
                ctx.emit_event("ontology_relation_type", {
                    "from": pair.get("source") or "",
                    "to": pair.get("target") or "",
                    "label": label,
                })
                relation_count += 1
                time.sleep(0.18)
                if relation_count >= 24:
                    break
        else:
            ctx.emit_event("ontology_relation_type", {
                "from": ed.get("from") or ed.get("source") or "",
                "to": ed.get("to") or ed.get("target") or "",
                "label": label,
            })
            relation_count += 1
            time.sleep(0.18)
        if relation_count >= 24:
            break

    ctx.emit(node.id, 100, "Ontology extracted")


def handle_graph_construction(ctx: NodeContext, node: WorkflowNode) -> None:
    """Build the Zep knowledge graph from the ontology. Polls the task."""
    if not ctx.project_id:
        raise RuntimeError("graph_construction requires project_id "
                           "(run ontology_generation first)")
    ctx.emit(node.id, 0, "Building knowledge graph...")

    build = ctx.post_json("/api/graph/build", {"project_id": ctx.project_id})
    if not build.get("success"):
        raise RuntimeError(f"graph build failed: {build.get('error')}")
    task_id = build["data"]["task_id"]

    while True:
        task = ctx.get(f"/api/graph/task/{task_id}")
        td = task["data"]
        status = td.get("status")
        pct = td.get("progress", 0)
        msg = td.get("message", "")
        ctx.emit(node.id, pct, msg if msg else "Building knowledge graph...")
        if status == "completed":
            ctx.save("01_graph_build_task.json", td)
            break
        if status == "failed":
            raise RuntimeError(f"graph build task failed: {td}")
        time.sleep(ctx.poll_interval)

    proj = ctx.get(f"/api/graph/project/{ctx.project_id}")
    ctx.save("01b_project.json", proj["data"])
    graph_id = proj["data"].get("graph_id")
    if not graph_id:
        raise RuntimeError("project has no graph_id after build")
    ctx.graph_id = graph_id
    ctx.emit(node.id, 100, "Graph built")


def handle_entity_extraction(ctx: NodeContext, node: WorkflowNode) -> None:
    """Pull entities and raw graph data for later profile generation.

    Writes 02b_graph_data.json incrementally so the frontend's live KG
    canvas can show entities appearing in batches (instead of all-at-once
    at the end of the node). Two phases:

    1. Get the entities list, then write a "stub" graph_data with just
       nodes (no edges) in chunks. After each chunk, save and emit
       progress — frontend polling /api/workflow/run/<id>/graph will
       see the cumulative graph grow.
    2. Get the full graph_data (with edges) from Zep; overwrite
       02b_graph_data.json with the final version.
    """
    if not ctx.graph_id:
        raise RuntimeError("entity_extraction requires graph_id")
    ctx.emit(node.id, 5, "Fetching entities list...")

    ents = ctx.get(f"/api/simulation/entities/{ctx.graph_id}",
                   params={"enrich": "true"})
    if ents.get("success"):
        ctx.save("02_entities.json", ents["data"])

    entity_list = ((ents.get("data") or {}).get("entities") or [])
    total = len(entity_list)

    if total == 0:
        ctx.emit(node.id, 50, "No entities returned; skipping stub graph")
    else:
        # ── Phase 1: incremental stub graph (nodes only) ──
        # 切片大小：~8 个批次。最少 3 个一批，避免太小的图被切碎。
        chunk_size = max(3, (total + 7) // 8)
        cumulative_nodes = []
        for i in range(0, total, chunk_size):
            chunk = entity_list[i:i + chunk_size]
            for e in chunk:
                node_id = e.get("uuid") or e.get("name") or f"e_{i}"
                # Prefer the entity's specific labels (from ontology /
                # entity_extraction). Frontend's color picker reads
                # labels[0] — we want a specific type there, not the
                # generic "Entity" tag.
                ent_labels = e.get("labels") or []
                # Drop the generic "Entity" tag if a specific type is also
                # present (it's a Zep-side suffix, not the type).
                specific = [lbl for lbl in ent_labels if lbl != "Entity"]
                final_labels = specific or ent_labels or ["Entity"]
                cumulative_nodes.append({
                    "id": node_id,
                    "name": e.get("name") or node_id,
                    "labels": final_labels,
                    "summary": (e.get("summary") or "")[:200],
                })
            ctx.save("02b_graph_data.json", {
                "nodes": cumulative_nodes,
                "edges": [],
                "_partial": True,  # marker so frontend can know it's not final
            })
            done_count = i + len(chunk)
            pct = 10 + int(done_count / total * 65)
            ctx.emit(node.id, pct,
                     f"Extracted {done_count}/{total} entities")
            # 给前端 polling 一个窗口能拉到这批写入
            time.sleep(0.4)

    # ── Phase 2: full graph_data with edges ──
    ctx.emit(node.id, 80, "Loading edges from Zep...")
    try:
        gdata = ctx.get(f"/api/graph/data/{ctx.graph_id}")
        if gdata.get("success"):
            ctx.save("02b_graph_data.json", gdata["data"])
    except Exception as e:
        logger.warning(f"{node.id} graph data fetch skipped: {e}")

    ctx.emit(node.id, 100, "Entities + edges complete")


def handle_profile_generation(ctx: NodeContext, node: WorkflowNode) -> None:
    """Create an OASIS simulation and prepare agent profiles. Blocking.

    graph_id is OPTIONAL. When the default DAG skips graph_construction +
    entity_extraction (the lite path that avoids heavy Zep usage),
    profile generation runs LLM-only without Zep enrichment. The
    underlying oasis_profile_generator already handles graph_id=None
    gracefully (skips graph search, uses ontology + stakeholder text
    only).

    After profiles are generated, also synthesizes a minimal
    02b_graph_data.json from the profile names so the frontend's live
    KG canvas can still swap from Taylor mock to scenario-relevant
    nodes.
    """
    if not ctx.project_id:
        raise RuntimeError("profile_generation requires project_id "
                           "(run ontology_generation first)")
    ctx.emit(node.id, 0, "Creating simulation...")

    create_body = {
        "project_id": ctx.project_id,
        "enable_twitter": True,
        "enable_reddit": True,
        # Always send graph_id explicitly so /api/simulation/create
        # doesn't silently fall back to project.graph_id from a prior
        # full-path run (which would re-trigger Zep entity reads and
        # 405 here on the lite path). Empty string == lite path.
        "graph_id": ctx.graph_id or "",
        "force_lite": not bool(ctx.graph_id),
    }

    create = ctx.post_json("/api/simulation/create", create_body)
    if not create.get("success"):
        raise RuntimeError(f"sim create failed: {create.get('error')}")
    sim_id = create["data"]["simulation_id"]
    ctx.simulation_id = sim_id
    ctx.save("03a_create.json", create["data"])

    ctx.emit(node.id, 10, "Generating agent profiles...")
    from ..utils.llm_pool import get_pool
    pool = get_pool()
    prep = ctx.post_json("/api/simulation/prepare", {
        "simulation_id": sim_id,
        "use_llm_for_profiles": True,
        "parallel_profile_count": pool.suggested_parallel,
        "target_agent_count": ctx.agent_count,
    })
    if not prep.get("success"):
        raise RuntimeError(f"prepare failed: {prep.get('error')}")
    ctx.save("03b_prepare_kickoff.json", prep["data"])

    prep_task_id = prep["data"].get("task_id")
    already = (
        prep["data"].get("already_prepared")
        or prep["data"].get("status") == "ready"
    )
    if not already:
        last_emitted_msg = ""
        last_emit_t = time.time()
        while True:
            status_body = {"simulation_id": sim_id}
            if prep_task_id:
                status_body["task_id"] = prep_task_id
            status = ctx.post_json("/api/simulation/prepare/status",
                                    status_body)
            sd = status["data"]
            pct = sd.get("progress", 0)
            msg = sd.get("message", "")
            # Send the raw msg (no "Profiles:" prefix) to ctx.emit so
            # both this status path AND the emit_event log path below use
            # the SAME string. The frontend's appendNarrative dedup folds
            # consecutive identical text into a "× N" badge — but only if
            # the text matches byte-for-byte. With a prefix on one path
            # and no prefix on the other, dedup missed and the user saw
            # "Profiles: 开始准备..." stacked next to "开始准备...".
            ctx.emit(node.id, 10 + int(pct * 0.85),
                     msg if msg else "Generating profiles...")

            # Emit a timeline event when the message changes (e.g.
            # "Generating profiles" → "[1/7] 生成时间配置" → "[3/7]
            # 生成Agent配置 (1-15/50)") so the right panel shows life
            # during the long prepare phase. Without this the panel
            # goes silent for 1-2 minutes — feels like the run hung.
            # Also force-emit every 15s as a heartbeat in case the
            # message stays stable for too long.
            now = time.time()
            if msg and (msg != last_emitted_msg or now - last_emit_t > 15):
                ctx.emit_event("log", {
                    "message": msg,
                    "level": "info",
                }, node_id=node.id)
                last_emitted_msg = msg
                last_emit_t = now

            if sd.get("status") in ("ready", "completed"):
                ctx.save("03c_prepare_final.json", sd)
                break
            if sd.get("status") in ("failed", "error"):
                raise RuntimeError(f"prepare failed: {sd}")
            time.sleep(ctx.poll_interval)

    profiles_data = None
    try:
        profiles = ctx.get(f"/api/simulation/{sim_id}/profiles")
        if profiles.get("success"):
            profiles_data = profiles["data"]
            ctx.save("03d_profiles.json", profiles_data)
    except Exception as e:
        logger.warning(f"{node.id} profile fetch skipped: {e}")

    # Emit agent_spawned events. We cap at SHOW_CAP visible agents on
    # the canvas (the rest are still simulated by OASIS, just not drawn
    # individually). The 'agents_total' event broadcasts the real count
    # so the frontend can show 'X of Y agents' instead of just 'X'.
    SHOW_CAP = 120
    if profiles_data:
        raw_profiles = (profiles_data.get("profiles")
                        or profiles_data.get("agents")
                        or profiles_data.get("data") or [])
        if isinstance(raw_profiles, list):
            actual_total = len(raw_profiles)
            target_total = max(actual_total, ctx.agent_count or 0)
            # Tell the frontend the real headcount up-front so the meta
            # pill / cursor / stats bar can show 'spawning 60 / 2000…'
            ctx.emit_event("agents_total", {
                "actual": actual_total,
                "target": target_total,
                "shown": min(SHOW_CAP, actual_total),
            })
            for i, p in enumerate(raw_profiles[:SHOW_CAP]):
                if not isinstance(p, dict):
                    continue
                pid = str(p.get("id") or p.get("uuid") or f"agent_{i}")
                # Enriched payload — earlier this was just id/name/type/
                # summary so the right-panel card couldn't show what
                # actually got generated. Now we ship the structured
                # attributes (age / mbti / country / profession /
                # interests) plus a longer bio so the frontend can
                # render a readable persona card instead of a one-liner.
                interests = p.get("interested_topics") or p.get("interests") or []
                if not isinstance(interests, list):
                    interests = []
                ctx.emit_event("agent_spawned", {
                    "id": pid,
                    "name": (p.get("name") or p.get("display_name")
                             or p.get("agent_name") or pid),
                    "type": (p.get("type") or p.get("agent_type")
                             or p.get("category")
                             or p.get("source_entity_type") or "Agent"),
                    "summary": (p.get("bio") or p.get("summary") or "")[:240],
                    "persona": (p.get("persona") or "")[:600],
                    "age": p.get("age"),
                    "gender": p.get("gender"),
                    "mbti": p.get("mbti"),
                    "country": p.get("country"),
                    "profession": p.get("profession"),
                    "interests": [str(t)[:30] for t in interests[:5]],
                    "batch": i // 8,
                    "index": i,
                    "of_total": actual_total,
                })
                # Tiny pause every 8 agents so frontend poll catches the
                # batch as a wave instead of one giant write.
                if (i + 1) % 8 == 0:
                    time.sleep(0.15)

    # ── Synthesize a minimal graph_data so canvas can still swap ──
    # Lite path (no entity_extraction) means 02b_graph_data.json was
    # never written. Build one from the profile names so the agents-screen
    # canvas can switch from Taylor mock to scenario-relevant nodes.
    # Skip if entity_extraction already wrote a real one (full path).
    if profiles_data and not (ctx.run_dir / "02b_graph_data.json").exists():
        ctx.emit(node.id, 96, "Building canvas graph from profiles...")
        # Pass the ontology types so synthesis can label each profile with
        # its source entity type (e.g. "MediaOutlet") instead of falling to
        # a generic "Agent" / "Entity" — those collapse all colors to green
        # in the frontend KG renderer.
        ontology_types = _read_ontology_entity_types(ctx)
        synth = _synthesize_graph_from_profiles(profiles_data,
                                                 max_nodes=120,
                                                 ontology_types=ontology_types)
        if synth and synth.get("nodes"):
            ctx.save("02b_graph_data.json", synth)

    ctx.emit(node.id, 100, "Profiles ready")


def _read_ontology_entity_types(ctx) -> list:
    """Return the list of entity_type names emitted by ontology_generation.

    Falls back to [] if the ontology file isn't present yet (which would be
    unusual since profile_generation runs after ontology_generation).
    """
    try:
        path = ctx.run_dir / "00_ontology.json"
        if not path.exists():
            return []
        import json
        onto = json.loads(path.read_text(encoding="utf-8"))
        root = onto.get("ontology") if isinstance(onto.get("ontology"), dict) else onto
        ents = root.get("entity_types") or root.get("entities") or []
        names = []
        for e in ents:
            if isinstance(e, dict):
                n = e.get("name") or e.get("type")
                if n:
                    names.append(n)
        return names
    except Exception as e:
        logger.warning(f"_read_ontology_entity_types failed: {e}")
        return []


def _derive_entity_type(profile_name: str, ontology_types: list) -> str:
    """Best-effort map a profile's name back to its source entity type.

    Stub-path profiles are named like 'MediaOutlet #1' — the prefix before
    the ' #' suffix is the entity type. Otherwise we substring-match against
    the ontology's entity_types list (case-insensitive). Returns '' if no
    match found, so the caller can decide a fallback.
    """
    if not profile_name:
        return ''
    name = str(profile_name).strip()
    # Exact "Type #N" pattern
    if ' #' in name:
        head = name.split(' #', 1)[0].strip()
        if head:
            for t in ontology_types:
                if t.lower() == head.lower():
                    return t
            # Even if the head doesn't match the ontology list verbatim,
            # the head IS the type the stub generator used — trust it.
            return head
    # Substring fallback for non-stub names
    lname = name.lower()
    for t in ontology_types:
        if t and t.lower() in lname:
            return t
    return ''


def _synthesize_graph_from_profiles(profiles_data, max_nodes: int = 60,
                                     ontology_types: list = None) -> dict:
    """Build a {nodes, edges} graph_data from a profiles JSON payload.

    Used by the lite path when entity_extraction is skipped — the
    frontend's canvas KG swap mechanism reads 02b_graph_data.json and
    the user expects to see SOMETHING relevant to their scenario, not
    the Taylor mock.

    Strategy: each profile becomes a node labeled by its source entity
    type (recovered from the ontology + name pattern); edges connect
    nodes within the same type group (limited to keep the canvas clean).
    """
    if not isinstance(profiles_data, dict):
        return {"nodes": [], "edges": []}

    raw_profiles = (profiles_data.get("profiles")
                    or profiles_data.get("agents")
                    or profiles_data.get("data")
                    or [])
    if not isinstance(raw_profiles, list) or not raw_profiles:
        return {"nodes": [], "edges": []}

    ontology_types = ontology_types or []

    # Cap nodes for canvas readability
    profiles = raw_profiles[:max_nodes]
    nodes = []
    by_type = {}
    for i, p in enumerate(profiles):
        if not isinstance(p, dict):
            continue
        name = (p.get("name") or p.get("display_name")
                or p.get("agent_name") or f"agent_{i}")
        # Try in this order: explicit type field on the profile (rare), then
        # derive from name via ontology, then the legacy fallbacks.
        agent_type = (p.get("type") or p.get("agent_type")
                      or p.get("entity_type") or p.get("category") or '')
        if not agent_type:
            agent_type = _derive_entity_type(name, ontology_types)
        if not agent_type:
            agent_type = "Entity"  # last-resort fallback
        nid = str(p.get("id") or p.get("uuid") or f"p{i}")
        nodes.append({
            "id": nid,
            # Frontend's kg-3d.js / agents.js read labels[0] as the type
            # for color mapping — keep the specific type FIRST so each
            # group gets its own hue instead of all-green.
            "name": name,
            "labels": [agent_type],
            "summary": (p.get("summary") or p.get("bio") or "")[:200],
        })
        by_type.setdefault(agent_type, []).append(nid)

    # Topology: hub-and-spoke per type (one node = hub, others connect to
    # it) instead of a long chain. The previous chain layout produced
    # awkward straight lines once the force simulation settled. With the
    # hub pattern, each type forms a small cluster, and we add a few
    # cross-type edges so the whole graph stays visually connected.
    edges = []
    type_hubs = {}  # type_name → hub node id
    for type_name, ids in by_type.items():
        if not ids:
            continue
        hub = ids[0]
        type_hubs[type_name] = hub
        for nid in ids[1:]:
            edges.append({"from": hub, "to": nid, "label": "same_group"})

    # Cross-type connections: link hubs in a ring so the layout feels
    # cohesive instead of N disjoint clusters floating in space.
    hub_list = list(type_hubs.values())
    for i in range(len(hub_list)):
        nxt = hub_list[(i + 1) % len(hub_list)]
        if hub_list[i] != nxt:
            edges.append({
                "from": hub_list[i], "to": nxt, "label": "related_type",
            })

    return {"nodes": nodes, "edges": edges, "_synthesized": True}


def handle_simulation_run(ctx: NodeContext, node: WorkflowNode) -> None:
    """Start the OASIS simulation and poll until it finishes."""
    if not ctx.simulation_id:
        raise RuntimeError("simulation_run requires simulation_id")
    ctx.emit(node.id, 0, f"Running {ctx.max_rounds} rounds...")

    start = ctx.post_json("/api/simulation/start", {
        "simulation_id": ctx.simulation_id,
        "platform": "parallel",
        "max_rounds": ctx.max_rounds,
    })
    if not start.get("success"):
        raise RuntimeError(f"sim start failed: {start.get('error')}")
    ctx.save("04a_start.json", start["data"])

    last_round_emitted = -1
    last_action_offset = 0
    while True:
        status = ctx.get(f"/api/simulation/{ctx.simulation_id}/run-status")
        sd = status["data"]
        runner = sd.get("runner_status", "idle")
        cur = sd.get("current_round", 0)
        tot = sd.get("total_rounds", ctx.max_rounds) or ctx.max_rounds
        pct = min(99, int((cur / tot) * 100)) if tot > 0 else 0
        ctx.emit(node.id, pct, f"Round {cur}/{tot}")
        # Emit one round_progress event per advanced round so the L3
        # activity layer can pulse a wave of action edges per round.
        if cur > last_round_emitted:
            ctx.emit_event("round_progress", {
                "round": cur, "total": tot, "pct": pct,
            })
            last_round_emitted = cur

        # Sample the latest actions and emit per-action events so the
        # frontend can pulse real agent activity (instead of ambient
        # random pulses). Cap at 8 per poll to keep the timeline light.
        try:
            acts = ctx.get(
                f"/api/simulation/{ctx.simulation_id}/actions",
                params={"limit": 8, "offset": last_action_offset},
            )
            arr = ((acts.get("data") or {}).get("actions") or [])
            if arr:
                last_action_offset += len(arr)
                for a in arr:
                    args = a.get("action_args") or {}
                    target_name = (args.get("post_author_name")
                                   or args.get("original_author_name")
                                   or args.get("target_user_name")
                                   or args.get("comment_author_name") or "")
                    # Pull the textual payload of the action so the
                    # frontend can render 'X posted "Y"' instead of just
                    # 'X posted'. Different action types put content in
                    # different keys — try them in priority order.
                    content = (args.get("content")
                               or args.get("quote_content")
                               or args.get("post_content")
                               or args.get("original_content")
                               or args.get("comment_content") or "")
                    ctx.emit_event("round_action", {
                        "agent_id": a.get("agent_id"),
                        "agent_name": a.get("agent_name"),
                        "action_type": a.get("action_type"),
                        "target_name": target_name,
                        "content": content[:280] if content else "",
                        "round": a.get("round_num", cur),
                    })
        except Exception as e:
            logger.warning(f"{node.id} action sample skipped: {e}")

        if runner in ("completed", "stopped", "finished"):
            ctx.save("04b_run_status_final.json", sd)
            break
        if runner == "error":
            raise RuntimeError(f"simulation runner error: {sd}")
        time.sleep(ctx.poll_interval)

    # Persist actions for downstream nodes (chart_aggregation, report)
    try:
        actions = ctx.get(f"/api/simulation/{ctx.simulation_id}/actions",
                          params={"limit": 10000})
        if actions.get("success"):
            ctx.save("04c_actions.json", actions["data"])
    except Exception as e:
        logger.warning(f"{node.id} actions fetch skipped: {e}")
    try:
        detail = ctx.get(f"/api/simulation/{ctx.simulation_id}/run-status/detail")
        if detail.get("success"):
            ctx.save("04d_run_status_detail.json", detail["data"])
            all_actions = detail["data"].get("all_actions", [])
            jsonl_path = ctx.run_dir / "04e_actions.jsonl"
            with open(jsonl_path, "w", encoding="utf-8") as f:
                for a in all_actions:
                    f.write(json.dumps(a, ensure_ascii=False) + "\n")
    except Exception as e:
        logger.warning(f"{node.id} action detail skipped: {e}")

    ctx.emit(node.id, 100, "Simulation complete")


def handle_chart_aggregation(ctx: NodeContext, node: WorkflowNode) -> None:
    """Pure-python aggregation over the action log. No HTTP needed."""
    ctx.emit(node.id, 0, "Aggregating charts...")
    # The /api/project/<id>/data endpoint already does this on-demand, so
    # we don't need to precompute files here. Just mark done.
    # (The pipeline_runner doesn't precompute either — charts are built
    # lazily when the frontend fetches project data.)
    ctx.emit(node.id, 100, "Charts will be built on demand")


def handle_report_generation(ctx: NodeContext, node: WorkflowNode) -> None:
    """Generate the final consulting-template report via ReportAgent."""
    if not ctx.simulation_id:
        raise RuntimeError("report_generation requires simulation_id")
    ctx.emit(node.id, 0, "Starting report agent...")

    # Pass run config (agent_count + max_rounds + scenario controls)
    # so ReportAgent can:
    #   - flip to "smoke test" path for tiny configs (interview_agents
    #     tuning, fewer tool calls per section)
    #   - structure the Scenario Analysis section to match the user's
    #     chosen mode (single/dual/triple paths)
    #   - reference the user's requested economic models in methodology
    rep = ctx.post_json("/api/report/generate",
                        {"simulation_id": ctx.simulation_id,
                         "agent_count": ctx.agent_count,
                         "max_rounds": ctx.max_rounds,
                         "scenario_mode": ctx.scenario_mode,
                         "economic_models": list(ctx.economic_models or []),
                         "time_horizon": ctx.time_horizon,
                         "confidence_level": ctx.confidence_level,
                         # Baseline anchor (B): forward the user's uploaded
                         # doc so the report cites their real figures and
                         # contrasts them with model-projected values.
                         "doc_text": ctx.doc_text or ""})
    if not rep.get("success"):
        raise RuntimeError(f"report generate failed: {rep.get('error')}")
    bd = rep["data"]
    ctx.save("05a_report_kickoff.json", bd)

    if bd.get("already_generated"):
        report_id = bd["report_id"]
    else:
        task_id = bd.get("task_id")
        if not task_id:
            raise RuntimeError("report kickoff missing task_id")
        report_id = bd.get("report_id")
        last_emitted_msg = ""
        last_emit_t = time.time()
        # Stream completed report sections to the timeline as they're
        # written so the user sees real content scrolling by (Kimi-style)
        # instead of just status pings. Track which section files we've
        # already emitted so we don't repeat them every poll.
        emitted_sections: set = set()
        from pathlib import Path as _Path
        from .report_agent import ReportManager as _RM
        while True:
            ts = ctx.post_json("/api/report/generate/status",
                               {"task_id": task_id})
            td = ts["data"]
            pct = td.get("progress", 0)
            msg = td.get("message", "")
            # Same prefix-stripping fix as the profiles loop — keep this
            # status string identical to the emit_event log below so the
            # frontend dedup catches duplicates instead of stacking
            # "Report: X" next to "X" in the right panel.
            ctx.emit(node.id, pct, msg if msg else "Generating report...")

            # Emit timeline log events as the message changes (one per
            # section being written) so the right panel reflects progress
            # instead of going silent for 5+ minutes.
            now = time.time()
            if msg and (msg != last_emitted_msg or now - last_emit_t > 20):
                ctx.emit_event("log", {
                    "message": msg,
                    "level": "info",
                }, node_id=node.id)
                last_emitted_msg = msg
                last_emit_t = now

            # Scan for newly-written section markdown files. ReportAgent
            # saves each section as `section_NN.md` into the report's
            # folder once it finishes writing it. We chunk the content
            # into ~400-char fragments and emit each as a `report_chunk`
            # timeline event so the frontend can render them as a
            # streaming preview.
            try:
                folder = _RM._get_report_folder(report_id) if report_id else None
                if folder:
                    p = _Path(folder)
                    if p.exists():
                        for sec_file in sorted(p.glob("section_*.md")):
                            if sec_file.name in emitted_sections:
                                continue
                            content = sec_file.read_text(encoding="utf-8").strip()
                            if not content:
                                continue
                            emitted_sections.add(sec_file.name)
                            # Section header event (announces the new
                            # section before its body chunks arrive).
                            first_line = content.split("\n", 1)[0].lstrip("# ").strip()[:120]
                            ctx.emit_event("report_section_start", {
                                "section_file": sec_file.name,
                                "title": first_line or sec_file.name,
                            }, node_id=node.id)
                            # Chunk the body so the pacer can drip-feed
                            # it instead of dumping a 2KB wall of text.
                            CHUNK = 320
                            body = content[len(first_line):].lstrip("\n")
                            for i in range(0, len(body), CHUNK):
                                ctx.emit_event("report_chunk", {
                                    "section_file": sec_file.name,
                                    "text": body[i:i + CHUNK],
                                }, node_id=node.id)
                            ctx.emit_event("report_section_end", {
                                "section_file": sec_file.name,
                            }, node_id=node.id)
            except Exception as e:
                logger.warning(f"section streaming skipped: {e}")

            st = td.get("status")
            if st == "completed":
                report_id = (
                    td.get("report_id")
                    or td.get("metadata", {}).get("report_id")
                    or (td.get("result") or {}).get("report_id")
                    or report_id
                )
                break
            if st == "failed":
                raise RuntimeError(f"report task failed: {td}")
            time.sleep(ctx.poll_interval)

    ctx.report_id = report_id
    final = ctx.get(f"/api/report/{report_id}")
    if final.get("success"):
        ctx.save("05b_report.json", final["data"])
        md = final["data"].get("markdown_content", "")
        if md:
            (ctx.run_dir / "05c_report.md").write_text(md, encoding="utf-8")
            ctx.report_markdown = md

    ctx.emit(node.id, 100, "Report complete")


# --------------------------------------------------- Agent-style handlers (M2 stubs)


def handle_single_agent(ctx: NodeContext, node: WorkflowNode) -> None:
    """Generic single-LLM-call node. Uses the node's description as the
    prompt and stores the LLM response as a context artifact.

    Intentionally minimal in M2 — the intent is just "don't crash if
    the Manager Agent emits one of these".
    """
    from ..utils.llm_client import LLMClient
    ctx.emit(node.id, 0, f"Single agent: {node.name}")

    prompt = (
        f"You are an expert agent in a Loka workflow. The user's question is:\n"
        f"{ctx.requirement}\n\n"
        f"Your task (from the workflow plan):\n{node.description}\n\n"
        f"Produce a concise, well-structured response."
    )
    out = LLMClient().chat([{"role": "user", "content": prompt}],
                            temperature=0.5, max_tokens=2000)
    ctx.artifacts[node.id] = out
    ctx.save(f"node_{node.id}.md", out)
    ctx.emit(node.id, 100, "Done")


def handle_multi_agent(ctx: NodeContext, node: WorkflowNode) -> None:
    """Multi-agent discussion with optional decision-point pause (M3).

    Flow:
      1. Run a discussion (generate 2-5 options, each agent votes)
      2. If the node has a decision_point AND the mode requires a pause:
         - user mode + decision_point.user_owns == True → pause for user
         - community mode → would pause for Moltbook (deferred to M4;
           in M3 we treat community like sandbox: agent majority wins)
         - sandbox mode → agent majority, no pause
      3. Persist the full discussion + chosen option as an artifact so
         downstream nodes / the report can reference it
    """
    ctx.emit(node.id, 0, f"Multi-agent: {node.name}")

    max_options = node.decision_point.max_options if node.decision_point else 5

    ctx.emit(node.id, 10, "Generating candidate options…")
    discussion = run_discussion(
        node_id=node.id,
        question=ctx.requirement,
        node_task=node.description,
        max_options=max_options,
    )
    ctx.emit(node.id, 70,
             f"Agents voted ({len(discussion.agent_votes)} votes, "
             f"majority={discussion.agent_majority_choice})")

    # Decide how this node resolves
    has_decision = node.decision_point is not None
    timeout = node.decision_point.timeout_sec if has_decision else 300

    community_result: Optional[Dict[str, Any]] = None

    if (has_decision and ctx.mode == "user"
            and node.decision_point.user_owns
            and ctx.request_decision is not None):
        ctx.emit(node.id, 80, "Waiting for user decision…")
        chosen_id = ctx.request_decision(discussion, timeout)
        source = "user"
    elif (has_decision and ctx.mode == "community"
            and ctx.resolve_community is not None):
        ctx.emit(node.id, 80, "Posting to Moltbook & collecting votes…")
        chosen_id, community_result = ctx.resolve_community(discussion, timeout)
        source = (community_result or {}).get("source") or "community"
    else:
        chosen_id = discussion.agent_majority_choice
        source = "agent-majority"
        if has_decision and ctx.mode == "community":
            # Community mode requested but no resolver — e.g. MOLTBOOK_API_KEY
            # missing. Log so operators can tell from the run log.
            logger.info(
                f"{node.id} community-mode decision auto-resolved via "
                f"agent majority (moltbook unavailable)"
            )

    # Persist the full discussion + resolution for this node
    chosen_option = next(
        (o for o in discussion.options if o.id == chosen_id),
        discussion.options[0],
    )
    artifact = {
        **discussion.to_dict(),
        "chosen": {
            "id": chosen_option.id,
            "name": chosen_option.name,
            "rationale": chosen_option.rationale,
            "source": source,
        },
    }
    if community_result is not None:
        artifact["community"] = community_result
    ctx.artifacts[node.id] = artifact
    ctx.save(f"node_{node.id}.json", artifact)

    ctx.emit(node.id, 100,
             f"Resolved: {chosen_option.name} (via {source})")


# ------------------------------------------------------------------ Dispatch table


def handle_population_build(ctx: NodeContext, node: WorkflowNode) -> None:
    """Build a synthetic population (Aaru-style survey path). No-op if no spec."""
    spec = ctx.population_spec or {}
    has_geo = bool(spec.get("geo") and spec.get("unit_marginals"))
    if not spec.get("marginals") and not has_geo:
        ctx.emit(node.id, 100, "population_build skipped: no population_spec")
        return
    ctx.emit(node.id, 0, "Building synthetic population...")
    pop_id = spec.get("population_id") or f"{ctx.project_id or 'wf'}-pop"
    if has_geo:
        r = ctx.post_json("/api/population/build-geo", {
            "geo": spec["geo"], "unit_marginals": spec["unit_marginals"],
            "population_id": pop_id, "default_size": spec.get("default_size", 500),
            "deep": bool(spec.get("deep")), "async": False})
    else:
        r = ctx.post_json("/api/population/build", {
            "marginals": spec["marginals"], "size": spec.get("size", 1000),
            "geo_id": spec.get("geo_id"), "population_id": pop_id,
            "deep": bool(spec.get("deep"))})
    if not r.get("success"):
        raise RuntimeError(f"population build failed: {r.get('error')}")
    ctx.population_id = pop_id
    ctx.artifacts["population_id"] = pop_id
    ctx.emit(node.id, 100, f"Population {pop_id} ready")


def handle_survey_run(ctx: NodeContext, node: WorkflowNode) -> None:
    """Run a parallel survey over the built population. No-op if prerequisites absent."""
    spec = ctx.survey_spec or {}
    if not ctx.population_id or not spec.get("questions"):
        ctx.emit(node.id, 100, "survey_run skipped: need population + questions")
        return
    ctx.emit(node.id, 0, "Running survey...")
    r = ctx.post_json("/api/survey/run", {
        "population_id": ctx.population_id, "questions": spec["questions"],
        "conditions": spec.get("conditions"), "sample_size": spec.get("sample_size")})
    if not r.get("success"):
        raise RuntimeError(f"survey run failed: {r.get('error')}")
    ctx.survey_id = (r.get("data") or {}).get("survey_id")
    ctx.artifacts["survey_id"] = ctx.survey_id
    ctx.emit(node.id, 100, f"Survey {ctx.survey_id} done")


HANDLERS: Dict[str, Callable[[NodeContext, WorkflowNode], None]] = {
    "stakeholder_expansion":  handle_stakeholder_expansion,
    "ontology_generation":    handle_ontology_generation,
    "graph_construction":     handle_graph_construction,
    "entity_extraction":      handle_entity_extraction,
    "profile_generation":     handle_profile_generation,
    "simulation_run":         handle_simulation_run,
    "chart_aggregation":      handle_chart_aggregation,
    "report_generation":      handle_report_generation,
    "population_build":       handle_population_build,
    "survey_run":             handle_survey_run,
}


def dispatch_node(ctx: NodeContext, node: WorkflowNode) -> None:
    """Run one node. Raises on failure — the executor catches and records."""
    ctx._current_node_id = node.id
    try:
        if node.type == "tool":
            if not node.tool or node.tool not in HANDLERS:
                raise RuntimeError(
                    f"node {node.id} has unknown tool '{node.tool}'"
                )
            HANDLERS[node.tool](ctx, node)
        elif node.type == "single-agent":
            handle_single_agent(ctx, node)
        elif node.type == "multi-agent":
            handle_multi_agent(ctx, node)
        else:
            raise RuntimeError(f"node {node.id} has unknown type '{node.type}'")
    finally:
        ctx._current_node_id = None
