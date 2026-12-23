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
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import requests

from ..config import Config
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


def _raise_with_body(r, route: str) -> None:
    """raise_for_status(), but keep what the server said.

    Several internal endpoints return their real traceback in the response
    body — api/graph.py's handlers put it under "traceback" — and plain
    raise_for_status() discards it, leaving only "500 Server Error for url:
    ...". An ontology node once failed that way and the cause was
    unrecoverable from the logs: the answer had been in the 3.6 KB body that
    both ends threw away.
    """
    if r.status_code < 400:
        return
    detail = ""
    try:
        payload = r.json()
        if isinstance(payload, dict):
            detail = str(payload.get("error") or payload.get("message") or "")
            tb = payload.get("traceback")
            if tb:
                # Log the server's stack in full; keep the raised message short.
                logger.error(f"{route} -> {r.status_code}; remote traceback:\n{tb}")
    except Exception:  # noqa: BLE001
        detail = (r.text or "")[:800]
    if not detail:
        detail = (r.text or "")[:800]
    raise requests.HTTPError(
        f"{r.status_code} from {route}: {detail[:800]}", response=r
    )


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
    scenario_mode: str = Config.DEFAULT_SCENARIO_MODE
    economic_models: List[str] = field(default_factory=list)
    # Analysis-focus dimensions (e.g. ['economic', 'risk']) the user
    # emphasised. Consumed two ways: profile_generation appends them to the
    # simulation_requirement (steers agent topics), and report_generation
    # forwards them to ReportAgent (steers section emphasis).
    analysis_focus: List[str] = field(default_factory=list)
    # Report audience ('individual' | 'organization') — the studio's
    # "Who's asking?" answer. Forwarded to /api/report/generate only;
    # shapes framing and recommendations, never simulation structure.
    audience: Optional[str] = None
    # The specific reader seat (studio Step 3), free text — e.g. "An individual
    # affiliated with the Central Bank". Same path as `audience` above:
    # forwarded to /api/report/generate for framing only.
    perspective: Optional[str] = None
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
    # Batch A credibility upgrades:
    # - baseline_anchors: pre-simulation real-world RAG anchors + sub-dimension splits
    # - world_state: stepped multi-year world state trajectory written by OASIS runner
    baseline_anchors: Optional[Dict[str, Any]] = None
    world_state: Optional[Dict[str, Any]] = None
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
    # C1 baseline double-run (gated by LOKA_BASELINE_RUN): the transient no-event
    # counterfactual sim's harvested actions + aggregate. None on the default
    # (single-run) path. The main run's simulation_id is never touched.
    baseline_actions_path: Optional[str] = None
    baseline_analytics_path: Optional[str] = None
    report_id: Optional[str] = None
    report_markdown: Optional[str] = None
    population_id: Optional[str] = None
    survey_id: Optional[str] = None
    # Geography anchor for THIS run — the country/countries whose institutions
    # and population the topic concerns. Set by build_world from the finished
    # world model (the authoritative value: the world may refine or overrule
    # step-0's guess), with topic_analysis['countries'] as the fallback when
    # build_world did not run.
    #
    # Read it from HERE, never by re-parsing 00_world.json: that file exists for
    # the OASIS subprocess and the post-run Observatory, both of which are
    # outside this thread. Every in-process consumer should use ctx.
    #
    # Why it exists at all: without it the report layer never learned the run's
    # country, and a shipped Abu Dhabi hospital run calibrated itself against US
    # Medicare / CMS / AHA end to end.
    countries: List[str] = field(default_factory=list)

    # Optional specs for the population/survey tools, set by the DAG/executor.
    # A tool node is a graceful no-op when its spec is absent.
    population_spec: Optional[Dict[str, Any]] = None
    survey_spec: Optional[Dict[str, Any]] = None

    # Personal-decision runs (dag.sim_kind == "personal"). personal_profile is
    # the user-confirmed profile card, or None → extracted from the question.
    sim_kind: str = "economic"
    personal_profile: Optional[Dict[str, Any]] = None

    # Loka World 2.0 pure-Python runs (dag.sim_kind == "v2").
    scope: Optional[str] = None
    slots: Optional[Dict[str, Any]] = None
    seed_label: Optional[str] = None
    video_ratio: Optional[str] = None
    sub_lang: Optional[str] = None

    # Per-node id used by emit_event when the handler doesn't pass one;
    # set by dispatch_node before invoking each handler.
    _current_node_id: Optional[str] = None

    # Arbitrary artifacts keyed by produces-name (for single/multi-agent
    # nodes whose outputs aren't one of the structured fields above).
    artifacts: Dict[str, Any] = field(default_factory=dict)

    def emit(self, node_id: str, pct: int, msg: str) -> None:
        if self.progress:
            self.progress(node_id, pct, msg)

    def check_cancel(self) -> None:
        """Raise if the user requested cancel. Long-running handlers (the
        report-generation polling loop, multi-round simulations) call this
        between iterations so the Cancel button takes effect within seconds
        instead of waiting for the next inter-node checkpoint — which, during
        report generation, can be many minutes away. Raises the executor's
        _RunCancelled so the worker treats it as a clean cancel (not a node
        failure). Imported lazily to avoid a circular import at module load."""
        if self.is_cancelled is None:
            return
        try:
            cancelled = bool(self.is_cancelled())
        except Exception:
            return
        if not cancelled:
            return
        try:
            from .workflow_executor import _RunCancelled
            raise _RunCancelled()
        except ImportError:
            # Outside the executor (unit tests) — surface a plain signal.
            raise RuntimeError("run cancelled by user")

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
        """Forward the run's locale + internal service secret on every
        internal self-HTTP call so downstream endpoints authenticate the
        loopback call and emit messages in the same language."""
        from ..utils.auth import internal_auth_headers
        headers = internal_auth_headers()
        headers['Accept-Language'] = self.locale or 'zh'
        return headers

    def get(self, route: str, **kwargs) -> Dict:
        merged_headers = self._i18n_headers()
        if 'headers' in kwargs and isinstance(kwargs['headers'], dict):
            merged_headers.update(kwargs.pop('headers'))
        r = requests.get(f"{self.backend_url}{route}", timeout=120,
                         headers=merged_headers, **kwargs)
        _raise_with_body(r, route)
        return r.json()

    def post_json(self, route: str, body: Dict) -> Dict:
        r = requests.post(f"{self.backend_url}{route}", json=body, timeout=600,
                          headers=self._i18n_headers())
        _raise_with_body(r, route)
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

    # ── Step 0: topic classification (person / company / country / market) ──
    # The angle decides HOW this run is organised: which expansion axes are
    # generated (hierarchy core first for government/company topics), and how
    # group entities are amplified into agents downstream (topic-appropriate
    # demographic segments vs department staffing with mandate boundaries).
    # It routes the SAME pipeline — it never switches to a different system.
    topic_analysis = getattr(ctx, "topic_analysis", None) or {}
    if topic_analysis:
        # user confirmed (and possibly edited) the structure on the Scenario
        # page — trust it verbatim, no re-classification.
        if "suggested_angle" not in topic_analysis and topic_analysis.get("angle"):
            topic_analysis["suggested_angle"] = topic_analysis["angle"]
        ctx.save("00_topic_analysis.json", topic_analysis)
        ctx.emit_event("topic_classified", {
            "angle": topic_analysis.get("suggested_angle") or "population",
            "summary": topic_analysis.get("summary", ""),
            "structure": topic_analysis.get("structure") or [],
            "axes_count": len(topic_analysis.get("axes") or []),
            "confirmed_by_user": True,
        })
        logger.info(f"{node.id} using user-confirmed angle: "
                    f"{topic_analysis.get('suggested_angle')}")
    else:
      try:
        from .scoping import analyze_topic
        topic_analysis = analyze_topic(ctx.requirement) or {}
        ctx.topic_analysis = topic_analysis   # picked up by the sim + report nodes
        ctx.save("00_topic_analysis.json", topic_analysis)
        ctx.emit_event("topic_classified", {
            "angle": topic_analysis.get("suggested_angle") or "population",
            "summary": topic_analysis.get("summary", ""),
            "structure": topic_analysis.get("structure") or [],
        })
        logger.info(f"{node.id} topic angle: {topic_analysis.get('suggested_angle')}")
      except Exception as e:
        logger.warning(f"{node.id} topic classification failed (using defaults): {e}")

    ctx.check_cancel()   # bail before axis generation if the user cancelled
    # Topic-tailored expansion axes (fixes the hardcoded tourism-biased list;
    # for government/company topics the first axes ARE the org hierarchy).
    _axes = None
    # axis_owners[i] = the core org NAME that influences _axes[i] ("" = none).
    # Rides in from the confirm card so each axis_expanded event can echo its
    # owner — lets a mid-run reattach regroup the Step-2 card under the right
    # org instead of collapsing every group into a flat list.
    _owners = []
    _confirmed_axes = topic_analysis.get("axes")
    if isinstance(_confirmed_axes, list) and len(_confirmed_axes) >= 3:
        # user reviewed (and possibly edited) the axes on the confirm card —
        # use them verbatim, no re-generation
        _axes = [str(a) for a in _confirmed_axes if str(a).strip()]
        _raw_owners = topic_analysis.get("axis_owners")
        if isinstance(_raw_owners, list):
            # Re-align to the FILTERED axes: the filter above drops blank
            # entries, so zip against the same source list to keep indexes true.
            _owners = [
                str(_raw_owners[i]).strip() if i < len(_raw_owners) else ""
                for i, a in enumerate(_confirmed_axes) if str(a).strip()
            ]
        logger.info(f"{node.id} using {len(_axes)} user-confirmed axes "
                    f"({sum(1 for o in _owners if o)} with owner)")
    else:
        try:
            _axes = stakeholder_expander.generate_axes(
                ctx.requirement, angle=topic_analysis.get("suggested_angle"),
                structure=topic_analysis.get("structure"))
        except Exception as e:
            logger.warning(f"{node.id} axis generation failed, using DEFAULT_AXES: {e}")

    # Both branches converge here, which is the only place the guarantee can
    # hold: confirmed axes are used verbatim above, so a requirement expressed
    # in the generation prompt never reaches a project whose Step-2 card was
    # confirmed before that requirement existed. Without an adversarial axis
    # the map spans one industry's value chain and the simulation can only
    # rediscover that industry's consensus — a luxury-demand run returned
    # LVMH, Kering, Richemont, their consultancies and their customers, all but
    # one unit forecast growth, and the outturn was a 19-point contraction.
    # Gate: STAKEHOLDER_DISSENT_AXIS=0 to restore the old behaviour.
    if (os.environ.get("STAKEHOLDER_DISSENT_AXIS") or "1").strip().lower() \
            not in ("0", "false", "off", "no"):
        _axes, _appended = stakeholder_expander.ensure_dissent_axis(_axes)
        if _appended:
            logger.warning(
                f"{node.id}: axis set carried no adversarial vantage point; "
                f"appended one (now {len(_axes)} axes). The confirmed set spans "
                f"the sector's own value chain only.")
            if _owners:
                _owners = _owners + [""]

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

    ctx.check_cancel()   # bail before the ~60s parallel expansion if cancelled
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
        expanded_md, axis_stats = stakeholder_expander.expand_parallel(
            requirement=ctx.requirement,
            extra_context=_extra,
            axes=_axes,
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
        axis_stats = []

    path = ctx.run_dir / "_00_stakeholders.md"
    path.write_text(expanded_md, encoding="utf-8")
    ctx.save("_00_stakeholders_meta.json", {
        "char_count": len(expanded_md),
        "line_count": len(expanded_md.splitlines()),
        "axes_count": len(axis_stats),
    })
    ctx.doc_path = path

    # Emit one axis_expanded per REQUESTED axis (from expand_parallel's
    # ordered stats). Do NOT re-parse nested ## headers out of the LLM
    # markdown — that used to drop most groups (preview 12 → live 0/1).
    if not axis_stats:
        # Fallback path (expansion failed / empty): still surface the
        # requested axis names with 0 counts so the Studio card stays
        # aligned with the preview list.
        _requested = _axes or stakeholder_expander.DEFAULT_AXES
        axis_stats = [{
            "short_name": stakeholder_expander._axis_short_name(a) or str(a)[:40],
            "count": 0,
            "axis_line": str(a),
        } for a in _requested if str(a or "").strip()]

    for i, row in enumerate(axis_stats, start=1):
        short = (row.get("short_name") or "").strip()
        if not short:
            continue
        # _owners is index-aligned with the REQUESTED axes, and axis_stats is
        # built in that same order, so _owners[i-1] is this axis's owner. Empty
        # string when unassigned or when owners weren't supplied (regenerated
        # axes / older clients) — the frontend then falls back to its cache.
        owner = _owners[i - 1] if (i - 1) < len(_owners) else ""
        ctx.emit_event("axis_expanded", {
            "index": i,
            "short_name": short,
            "count": int(row.get("count") or 0),
            "owner": owner,
        })
        time.sleep(0.15)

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


def _count_axes_from_md(md: str):
    """Roll the expanded markdown up per axis for the timeline's AXIS rows.

    expand_parallel writes one `## ShortName` section per axis and joins them
    with `\\n---\\n`, so each `## ` heading marks a new axis and the `- ` bullets
    beneath it are its named stakeholders. Meta sections (Overview/Context/…)
    are skipped so they don't masquerade as axes. Returns
    [(short_name, bullet_count), …] in document (completion) order.
    """
    import re
    SKIP = {"overview", "context", "summary", "background",
            "introduction", "analysis brief", "prediction requirement"}
    out = []
    cur = None
    count = 0
    for line in md.splitlines():
        h = re.match(r"^#{2,3}\s+(.+?)\s*$", line)
        if h:
            if cur is not None:
                out.append((cur, count))
            title = h.group(1).strip()
            if title.lower().rstrip(":") in SKIP or len(title) > 80:
                cur = None
                count = 0
            else:
                cur = title
                count = 0
        elif cur is not None and re.match(r"^\s*[-*•]\s+", line):
            count += 1
    if cur is not None:
        out.append((cur, count))
    return [(s, c) for (s, c) in out if c > 0]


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
            headers=ctx._i18n_headers(),
        )
    _raise_with_body(r, "/api/graph/ontology/generate")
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
    # No Zep key → /api/graph/build can only 500, and raising here kills the
    # whole run. The planner already strips graph nodes on keyless
    # deployments, but a DAG can also arrive via the disk cache or a direct
    # POST — skip here as the last line of defense, the same lite-mode shape
    # as entity_extraction's no-graph_id skip. The live KG canvas is
    # event-driven and unaffected; downstream nodes are graph_id-optional.
    if not (os.environ.get("ZEP_API_KEY") or "").strip():
        logger.warning("graph_construction skipped: no ZEP_API_KEY (lite mode)")
        ctx.emit(node.id, 100, "Skipped — no Zep key (lite mode)")
        return
    if not ctx.project_id:
        raise RuntimeError("graph_construction requires project_id "
                           "(run ontology_generation first)")
    ctx.emit(node.id, 0, "Building knowledge graph...")

    build = ctx.post_json("/api/graph/build", {"project_id": ctx.project_id})
    if not build.get("success"):
        raise RuntimeError(f"graph build failed: {build.get('error')}")
    task_id = build["data"]["task_id"]

    while True:
        ctx.check_cancel()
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
    # entity_extraction enriches the graph produced by graph_construction.
    # If the DAG placed this node without a preceding graph_construction
    # (e.g. an LLM-planned DAG that emitted entity_extraction but skipped the
    # graph build — the lite path deliberately omits both), there's no graph
    # to extract from. Degrade gracefully rather than crashing the whole run:
    # skip the node, leaving downstream nodes (profile_generation) to run in
    # their graph_id-optional lite mode. Mirrors profile_generation's own
    # graph_id-optional handling below.
    if not ctx.graph_id:
        logger.warning(
            "entity_extraction skipped: no graph_id in context (DAG has no "
            "graph_construction before this node). Continuing without entity "
            "enrichment."
        )
        ctx.emit(node.id, 100,
                 "Skipped — no knowledge graph to extract entities from")
        return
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


def _profile_stable_id(p: dict, index: int) -> str:
    """Stable, unique id for one profile — the SINGLE source of truth for
    both the agent_spawned payload id AND the de-dup key.

    CRITICAL: OASIS profiles carry their identity in `user_id` / `username`,
    NOT `id` / `uuid`. When those were the only keys checked, every profile
    fell through to the `agent_{index}` fallback — and because `index` is a
    running counter that changes each poll, the SAME 200 profiles got a NEW
    key every time _stream_new_profiles ran. The de-dup set never matched, so
    the 200 real agents were re-emitted round after round until they hit the
    2400 CANVAS_NODE_CAP ceiling (the "200 agents → 2400 nodes" bug).
    Checking user_id/username first gives each profile one stable key.
    """
    if not isinstance(p, dict):
        return f"agent_{index}"
    return str(p.get("id") or p.get("uuid")
               or p.get("user_id") or p.get("username")
               or f"agent_{index}")


def _profile_to_agent_event(p: dict, index: int, batch_size: int,
                            actual_total: int) -> Optional[Dict[str, Any]]:
    """Map one raw profile dict to an `agent_spawned` event payload.

    Shared by the incremental (stream-as-generated) path in the prepare
    polling loop AND the final backfill sweep, so both emit identical node
    payloads. Returns None for non-dict input.
    """
    if not isinstance(p, dict):
        return None
    pid = _profile_stable_id(p, index)
    interests = p.get("interested_topics") or p.get("interests") or []
    if not isinstance(interests, list):
        interests = []
    name = (p.get("name") or p.get("display_name")
            or p.get("agent_name") or pid)
    # Recover the entity type. Lite-path profiles carry no explicit type field;
    # their type lives in the name as "<Type> #<N>" (e.g. "MediaOutlet #3",
    # "Person #1"). Without this every agent falls back to the generic "Agent",
    # which collapses the type-affinity grouping (all 200 in one bucket → no
    # edges) and makes every node the same colour. Derive from the name so
    # same-type agents cluster and colour correctly.
    derived_type = ""
    if isinstance(name, str) and " #" in name:
        head = name.split(" #", 1)[0].strip()
        if head:
            derived_type = head
    return {
        "id": pid,
        "name": name,
        "type": (p.get("type") or p.get("agent_type")
                 or p.get("category")
                 or p.get("source_entity_type")
                 or derived_type or "Agent"),
        "department": p.get("department") or "",
        "node_id": p.get("node_id") or "",
        "summary": (p.get("bio") or p.get("summary") or "")[:240],
        "persona": (p.get("persona") or "")[:600],
        "age": p.get("age"),
        "gender": p.get("gender"),
        "mbti": p.get("mbti"),
        "country": p.get("country"),
        "profession": p.get("profession"),
        "interests": [str(t)[:30] for t in interests[:5]],
        "batch": index // max(1, batch_size),
        "index": index,
        "of_total": actual_total,
    }


def _profile_event_id(p: dict, index: int) -> str:
    """The de-dup key for a profile — MUST match the event payload id exactly,
    so both delegate to _profile_stable_id."""
    return _profile_stable_id(p, index)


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
    # Frontend force-graph performance ceiling. Agents beyond this are still
    # fully simulated by OASIS; we just don't draw them individually. Defined
    # up top so both the incremental streamer and the final backfill see it.
    CANVAS_NODE_CAP = 2400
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
        # Steer agent topics toward the user's analysis-focus dimensions.
        # simulation.py appends these to the simulation_requirement, which
        # drives hot_topics / event config generation downstream.
        "analysis_focus": list(ctx.analysis_focus or []),
        # Step-0 classification: routes amplification — person topics get
        # topic-appropriate demographic segments (from marginals), org topics
        # get department staffing with hard mandate boundaries per persona.
        "topic_analysis": getattr(ctx, "topic_analysis", None),
    })
    if not prep.get("success"):
        raise RuntimeError(f"prepare failed: {prep.get('error')}")
    ctx.save("03b_prepare_kickoff.json", prep["data"])

    prep_task_id = prep["data"].get("task_id")
    already = (
        prep["data"].get("already_prepared")
        or prep["data"].get("status") == "ready"
    )
    # Incremental agent streaming: as each profile is written to disk during
    # prepare, emit its node so the canvas grows in lock-step with the
    # "Generating Agent Profiles: N/200" progress — instead of staying empty
    # until all profiles finish and then popping in at once. These are shared
    # with the final backfill sweep so a profile is only ever emitted once.
    #
    # The set lives on ctx, NOT as a function local: an LLM-planned DAG can
    # contain a SECOND node that re-enters this handler (e.g. dual-scenario
    # sims each preparing the simulation — "Preparation already complete").
    # A fresh local set on that second pass re-emitted every agent_spawned,
    # drawing the whole population twice (the "101 agents / 219 nodes" bug).
    emitted_agent_ids = getattr(ctx, "emitted_agent_ids", None)
    if emitted_agent_ids is None:
        emitted_agent_ids = set()
        ctx.emitted_agent_ids = emitted_agent_ids
    agent_emit_index = 0            # global running index across all waves
    agents_total_announced = False

    def _stream_new_profiles(final: bool = False):
        """Poll the realtime profiles file and emit any profiles we haven't
        emitted yet as agent_spawned events. Safe to call repeatedly."""
        nonlocal agent_emit_index, agents_total_announced
        try:
            rt = ctx.get(f"/api/simulation/{sim_id}/profiles/realtime")
        except Exception:
            return
        data = (rt or {}).get("data") or {}
        rows = data.get("profiles") or []
        if not isinstance(rows, list) or not rows:
            return
        # Announce the real target once we know it (drives "X of Y agents").
        if not agents_total_announced:
            target = max(len(rows),
                         data.get("total_expected") or 0,
                         ctx.agent_count or 0)
            ctx.emit_event("agents_total", {
                "actual": len(rows),
                "target": target,
                "shown": min(CANVAS_NODE_CAP, len(rows)),
            })
            agents_total_announced = True
        batch_size = max(8, (ctx.agent_count or len(rows)) // 15)
        for p in rows:
            if agent_emit_index >= CANVAS_NODE_CAP:
                break
            key = _profile_event_id(p, agent_emit_index)
            if key in emitted_agent_ids:
                continue
            ev = _profile_to_agent_event(p, agent_emit_index, batch_size,
                                         len(rows))
            if ev is None:
                continue
            emitted_agent_ids.add(key)
            ctx.emit_event("agent_spawned", ev)
            agent_emit_index += 1

    if not already:
        last_emitted_msg = ""
        last_emit_t = time.time()
        while True:
            ctx.check_cancel()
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

            # Stream any profiles written since the last poll onto the canvas
            # so nodes appear in lock-step with the "N/200" progress.
            _stream_new_profiles()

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

    # Backfill sweep. Most agents already streamed onto the canvas during the
    # prepare loop above (_stream_new_profiles). This final pass catches any
    # that were written after the last poll (or all of them, if prepare was
    # already 'ready' on first check and the loop never ran) — the dedup set
    # ensures nothing is drawn twice. Uses the same event mapping so streamed
    # and backfilled nodes are identical.
    if profiles_data:
        raw_profiles = (profiles_data.get("profiles")
                        or profiles_data.get("agents")
                        or profiles_data.get("data") or [])
        if isinstance(raw_profiles, list) and raw_profiles:
            actual_total = len(raw_profiles)
            target_total = max(actual_total, ctx.agent_count or 0)
            SHOW_CAP = min(CANVAS_NODE_CAP, actual_total)
            # If the incremental streamer never announced the headcount (e.g.
            # prepare was already ready, realtime file empty), announce now.
            if not agents_total_announced:
                ctx.emit_event("agents_total", {
                    "actual": actual_total,
                    "target": target_total,
                    "shown": min(SHOW_CAP, actual_total),
                })
                agents_total_announced = True
            batch_size = max(8, SHOW_CAP // 15)
            emitted_this_pass = 0
            for p in raw_profiles[:SHOW_CAP]:
                if agent_emit_index >= CANVAS_NODE_CAP:
                    break
                key = _profile_event_id(p, agent_emit_index)
                if key in emitted_agent_ids:
                    continue  # already streamed during prepare
                ev = _profile_to_agent_event(p, agent_emit_index, batch_size,
                                             actual_total)
                if ev is None:
                    continue
                emitted_agent_ids.add(key)
                ctx.emit_event("agent_spawned", ev)
                agent_emit_index += 1
                emitted_this_pass += 1
                # Pause between waves only for backfilled nodes so a big
                # final batch still animates in rather than popping at once.
                if emitted_this_pass % batch_size == 0:
                    time.sleep(0.15)

            # NOTE: agent↔agent edges are intentionally NOT synthesized here.
            # A synthetic hub-and-spoke/mesh backbone looked fake (a ring or a
            # star) and, worse, wasn't real. The live graph's agent edges come
            # from ACTUAL simulated interactions — the round_action events
            # (agent A follows/likes/comments on agent B) emitted during
            # handle_simulation_run carry agent_name + target_name, and the
            # frontend turns each into a real edge. Until agents interact, the
            # only edges are the true INSTANCE_OF links (agent → its type),
            # which keep new nodes from being isolated. Real data only.

    # ── Build the canvas graph_data (02b_graph_data.json) ──
    # The WORLD is the single knowledge graph. If a world exists we ALWAYS build
    # the graph from it (influence skeleton + agents on their nodes) and OVERWRITE
    # whatever entity_extraction may have written — even when Zep ran, its entities
    # only GROUND the world (upstream), they never draw a competing graph here.
    # Only when there is no world do we fall back: reuse Zep's 02b if present, else
    # synthesize the legacy 3-layer graph from profiles.
    world = getattr(ctx, "world", None)
    if not world:
        try:
            _wp = ctx.run_dir / "00_world.json"
            if _wp.exists():
                world = json.loads(_wp.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            world = None
    if profiles_data and world and world.get("nodes"):
        ctx.emit(node.id, 96, "Building canvas graph from the world…")
        synth = _synthesize_graph_from_world(world, profiles_data)
        if synth and synth.get("nodes"):
            ctx.save("02b_graph_data.json", synth)   # world wins, overwrite
    elif profiles_data and not (ctx.run_dir / "02b_graph_data.json").exists():
        ctx.emit(node.id, 96, "Building canvas graph from profiles...")
        ontology_types = _read_ontology_entity_types(ctx)
        ontology_edges = _read_ontology_edges(ctx)
        stakeholders = _read_stakeholders_for_graph(ctx)
        synth = _synthesize_graph_from_profiles(
            profiles_data,
            ontology_types=ontology_types,
            stakeholders=stakeholders,
            ontology_edges=ontology_edges,
        )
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


def _read_ontology_edges(ctx) -> list:
    """Return the ontology's relation edges as [{from, to, label}] between
    entity-type names, so the persisted graph carries the same type↔type
    relations the live view drew. Empty list if none / not found."""
    try:
        path = ctx.run_dir / "00_ontology.json"
        if not path.exists():
            return []
        import json
        onto = json.loads(path.read_text(encoding="utf-8"))
        root = onto.get("ontology") if isinstance(onto.get("ontology"), dict) else onto
        rels = (root.get("relation_types") or root.get("relations")
                or root.get("edges") or [])
        out = []
        for r in rels:
            if not isinstance(r, dict):
                continue
            frm = r.get("source") or r.get("from") or r.get("source_type")
            to = r.get("target") or r.get("to") or r.get("target_type")
            label = r.get("name") or r.get("label") or r.get("type") or "RELATES_TO"
            if frm and to:
                out.append({"from": frm, "to": to, "label": label})
        return out
    except Exception as e:
        logger.warning(f"_read_ontology_edges failed: {e}")
        return []


def _read_stakeholders_for_graph(ctx, max_count: int = 12) -> list:
    """Return [{name, summary}] for the stakeholder roles, mirroring the live
    view's inner ring. Parses the same _00_stakeholders.md the live stream
    read from. Empty list if not found."""
    try:
        path = ctx.run_dir / "_00_stakeholders.md"
        if not path.exists():
            return []
        md = path.read_text(encoding="utf-8")
        return _parse_stakeholders_from_md(md, max_count=max_count)
    except Exception as e:
        logger.warning(f"_read_stakeholders_for_graph failed: {e}")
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


def _synthesize_graph_from_world(world: dict, profiles_data,
                                 max_nodes: int = 2400) -> dict:
    """Build the SAVED graph_data (02b) from the WORLD, mirroring the live
    _liveAccToGraphData world branch — so a reloaded finished project shows the
    influence-graph skeleton with every agent hung on its node, not the legacy
    3-layer stakeholder/type synthesis. Agents attach to their node_id hub by
    construction; ones without a node_id (shouldn't happen on the world path)
    simply float, same as the live view."""
    if not isinstance(world, dict):
        return {"nodes": [], "edges": []}
    wnodes = world.get("nodes") or []
    wedges = world.get("edges") or []
    if not wnodes:
        return {"nodes": [], "edges": []}

    def _cap(s):
        s = str(s or "")
        return s[:1].upper() + s[1:]

    nodes, edges = [], []
    hub_ids = set()
    core_ids = set()
    for n in wnodes:
        hid = "w:" + str(n.get("id"))
        hub_ids.add(hid)
        auth = n.get("authority") or 0
        infl = n.get("influence") or 0
        kind = n.get("kind")
        labels = ["Channel"] if kind == "channel" else [_cap(n.get("category")), _cap(kind)]
        if auth >= 4:
            core_ids.add(hid)
        nodes.append({
            "id": hid, "name": n.get("name"), "labels": labels, "core": auth >= 4,
            # ENGLISH ONLY — this string is rendered verbatim in the Causal
            # Graph tab. It used to carry a hardcoded `· 权威N 影响力N` suffix,
            # which is the ONLY Chinese that reached a shipped English report's
            # UI (90/90 CJK chars in a shipped bundle came from here). With Zep
            # off this synthesized path builds EVERY run's graph, so the leak
            # was 100% of runs, not a fraction.
            "summary": f"{n.get('role') or ''} · Authority {auth} · Influence {infl}",
        })
    # name → hub, for a robust fallback when an agent has no node_id
    name_to_hub = {str(n.get("name", "")).strip().lower(): "w:" + str(n.get("id"))
                   for n in wnodes if n.get("name")}
    for e in wedges:
        s, t = "w:" + str(e.get("from")), "w:" + str(e.get("to"))
        if s in hub_ids and t in hub_ids:
            edges.append({"from": s, "to": t, "label": e.get("mechanism") or "influences"})

    raw = []
    if isinstance(profiles_data, dict):
        raw = (profiles_data.get("profiles") or profiles_data.get("agents")
               or profiles_data.get("data") or [])
    for i, p in enumerate(raw[:max_nodes]):
        if not isinstance(p, dict):
            continue
        name = (p.get("name") or p.get("display_name")
                or p.get("agent_name") or f"agent_{i}")
        nid = _profile_stable_id(p, i)
        node_id = p.get("node_id")
        hub = ("w:" + str(node_id)) if node_id and ("w:" + str(node_id)) in hub_ids else None
        if not hub:  # fallback: match by institution/department name
            dept = str(p.get("department") or p.get("institution") or "").strip().lower()
            if dept and dept in name_to_hub:
                hub = name_to_hub[dept]
        atype = (p.get("type") or p.get("agent_type") or p.get("category") or "Agent")
        nodes.append({
            "id": nid, "name": name, "labels": [atype, "Agent"],
            "core": (hub in core_ids) if hub else False,
            "summary": ((f"[{p.get('department')}] " if p.get("department") else "")
                        + (p.get("summary") or p.get("bio") or ""))[:200],
        })
        if hub:
            edges.append({"from": nid, "to": hub, "label": "belongs to"})
    return {"nodes": nodes, "edges": edges}


def _synthesize_graph_from_profiles(profiles_data, max_nodes: int = 2400,
                                     ontology_types: list = None,
                                     stakeholders: list = None,
                                     ontology_edges: list = None) -> dict:
    """Build a {nodes, edges} graph_data that MATCHES the live Simulation
    view, so reloading a finished project shows the same graph the user
    watched being built (not a smaller, differently-shaped synthesis).

    Node layers (mirrors src/screens/agents.js _liveAccToGraphData):
      1. stakeholder roles      id "role:<name>"   labels ["Stakeholder","Role"]
      2. ontology entity types  id "type:<name>"   labels ["EntityType"]
      3. agents (one per profile) id <stable id>   labels [<type>,"Agent"]

    Edges (same sources + priority as the live view):
      - ontology relation edges (type↔type)
      - INSTANCE_OF (agent → its type node)
      - AFFINITY weaving (same type / profession / country / shared interest),
        chunked hub-and-spoke so big groups don't become spiky stars.
    Real agent↔agent interaction edges are added later, in
    handle_simulation_run, once the simulation produces round_action events.

    max_nodes defaults to CANVAS_NODE_CAP-scale so we no longer truncate to
    120 (which was the root of the "live 222 vs reload 120" mismatch).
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
    stakeholders = stakeholders or []
    ontology_edges = ontology_edges or []

    nodes = []
    edges = []
    type_seen = set()

    # ── Layer 1: stakeholder roles (inner ring) ──
    for s in stakeholders:
        if not isinstance(s, dict):
            continue
        nm = s.get("name")
        if not nm:
            continue
        nodes.append({
            "id": f"role:{nm}",
            "name": nm,
            "labels": ["Stakeholder", "Role"],
            "summary": (s.get("summary") or "")[:200],
        })

    # ── Layer 2: ontology entity types (middle ring) ──
    for tname in ontology_types:
        if not tname or tname in type_seen:
            continue
        type_seen.add(tname)
        nodes.append({
            "id": f"type:{tname}",
            "name": tname,
            "labels": ["EntityType"],
            "summary": "",
        })

    # ── Layer 3: agents (outer ring) ── one node per profile, no 120 cap.
    profiles = raw_profiles[:max_nodes]
    agent_meta = []  # (nid, type, profession, country, first_interest)
    for i, p in enumerate(profiles):
        if not isinstance(p, dict):
            continue
        name = (p.get("name") or p.get("display_name")
                or p.get("agent_name") or f"agent_{i}")
        agent_type = (p.get("type") or p.get("agent_type")
                      or p.get("entity_type") or p.get("category")
                      # source_entity_type is the reliable one — profiles now
                      # carry it (to_reddit_format). Path-B role-style names
                      # ("Luxury Hotel Chain") can't be reverse-derived, so
                      # without this the agent falls back to "Entity" (all green).
                      or p.get("source_entity_type") or '')
        if not agent_type:
            agent_type = _derive_entity_type(name, ontology_types)
        if not agent_type:
            agent_type = "Entity"
        nid = _profile_stable_id(p, i)
        nodes.append({
            "id": nid,
            "name": name,
            # labels[0] drives the frontend colour → keep the specific type.
            "labels": [agent_type, "Agent"],
            "summary": (p.get("summary") or p.get("bio") or "")[:200],
        })
        interests = p.get("interested_topics") or p.get("interests") or []
        if not isinstance(interests, list):
            interests = []
        agent_meta.append((
            nid, agent_type, p.get("profession"), p.get("country"),
            (str(interests[0]) if interests else None),
        ))

    # ── Edges ──
    node_ids = {n["id"] for n in nodes}

    # (a) ontology type↔type relations
    for r in ontology_edges:
        s, t = f"type:{r.get('from')}", f"type:{r.get('to')}"
        if s in node_ids and t in node_ids:
            edges.append({"from": s, "to": t, "label": r.get("label") or "RELATES_TO"})

    # (b) INSTANCE_OF: agent → its type node (only if the type node exists)
    for (nid, atype, _prof, _ctry, _int) in agent_meta:
        tnode = f"type:{atype}"
        if tnode in node_ids:
            edges.append({"from": nid, "to": tnode, "label": "INSTANCE_OF"})

    # (c) AFFINITY weaving — mirror _liveAccToGraphData's weaveByKey so the
    # reloaded graph is a network, not a hollow shell. Dedup pairs; a pair is
    # only linked once regardless of how many attributes it shares.
    seen_pair = set()

    def _add(a, b, label):
        if not a or not b or a == b:
            return
        if a not in node_ids or b not in node_ids:
            return
        key = (a, b) if a < b else (b, a)
        if key in seen_pair:
            return
        seen_pair.add(key)
        edges.append({"from": a, "to": b, "label": label})

    CHUNK = 12

    def _weave(key_fn, label):
        groups = {}
        for meta in agent_meta:
            k = key_fn(meta)
            if not k:
                continue
            groups.setdefault(k, []).append(meta[0])
        for members in groups.values():
            if len(members) < 2:
                continue
            sub_hubs = []
            for i in range(0, len(members), CHUNK):
                chunk = members[i:i + CHUNK]
                hub = chunk[0]
                sub_hubs.append(hub)
                for m in chunk[1:]:
                    _add(hub, m, label)
            for i in range(1, len(sub_hubs)):
                _add(sub_hubs[i - 1], sub_hubs[i], label)

    _weave(lambda m: f"type:{m[1]}" if m[1] and m[1] != "Agent" else "", "same type")
    _weave(lambda m: f"prof:{m[2]}" if m[2] else "", "same profession")
    _weave(lambda m: f"country:{m[3]}" if m[3] else "", "same country")
    _weave(lambda m: f"topic:{m[4]}" if m[4] else "", "shared interest")

    return {"nodes": nodes, "edges": edges, "_synthesized": True}


def _run_baseline_sim(ctx: "NodeContext", node) -> None:
    """C1 · no-event counterfactual baseline (GATED by LOKA_BASELINE_RUN).

    Runs a SECOND, transient simulation in which the topic's event has NOT
    happened, so the report can express results as deviations from 'what would
    have happened anyway' — the single biggest cure for 'too subjective'.

    SAFETY: default-off gate + fully best-effort. ANY failure logs and returns,
    leaving the main (shock) run byte-for-byte unchanged. Never touches
    ctx.simulation_id — the baseline sim is create→prepare→run→harvest→shutdown,
    its id kept local. Cheaper by default (fewer rounds); keep agents equal so
    the deviation is comparable."""
    import os as _os
    if (_os.environ.get("LOKA_BASELINE_RUN") or "").lower() not in ("1", "true", "yes"):
        return
    try:
        b_agents = int(_os.environ.get("LOKA_BASELINE_AGENTS") or (ctx.agent_count or 100))
        b_rounds = int(_os.environ.get("LOKA_BASELINE_ROUNDS") or min(ctx.max_rounds or 8, 8))
    except (TypeError, ValueError):
        b_agents, b_rounds = (ctx.agent_count or 100), min(ctx.max_rounds or 8, 8)
    baseline_req = (
        "BASELINE COUNTERFACTUAL — simulate NORMAL conditions in which the "
        "following event has NOT occurred. Agents behave as in an ordinary "
        "period: no such shock, no related news, no reaction to it. This is the "
        "'what would have happened anyway' reference case:\n" + (ctx.requirement or "")
    )
    b_sim = None
    try:
        ctx.emit(node.id, 0, "Baseline (no-event) counterfactual run…")
        cr = ctx.post_json("/api/simulation/create", {
            "project_id": ctx.project_id, "enable_twitter": True,
            "enable_reddit": True, "graph_id": ctx.graph_id or "",
            "force_lite": not bool(ctx.graph_id)})
        if not cr.get("success"):
            return
        b_sim = cr["data"]["simulation_id"]
        pr = ctx.post_json("/api/simulation/prepare", {
            "simulation_id": b_sim, "use_llm_for_profiles": True,
            "target_agent_count": b_agents,
            "analysis_focus": list(ctx.analysis_focus or []),
            "topic_analysis": getattr(ctx, "topic_analysis", None),
            "requirement_override": baseline_req})
        if not pr.get("success"):
            return
        b_task = (pr.get("data") or {}).get("task_id")
        _dl = time.time() + 2400
        while time.time() < _dl:
            _sb = {"simulation_id": b_sim}
            if b_task:
                _sb["task_id"] = b_task
            _st = ctx.post_json("/api/simulation/prepare/status", _sb)
            _s = (_st.get("data") or {}).get("status")
            if _s in ("ready", "completed"):
                break
            if _s in ("failed", "error"):
                return
            time.sleep(ctx.poll_interval)
        sr = ctx.post_json("/api/simulation/start", {
            "simulation_id": b_sim, "platform": "parallel", "max_rounds": b_rounds})
        if not sr.get("success"):
            return
        _dl = time.time() + 3600
        while time.time() < _dl:
            _rs = ctx.get(f"/api/simulation/{b_sim}/run-status")
            _r = (_rs.get("data") or {}).get("runner_status", "idle")
            if _r in ("completed", "stopped", "finished"):
                break
            if _r == "error":
                return
            ctx.emit(node.id, 0, f"Baseline run · round {(_rs.get('data') or {}).get('current_round', 0)}/{b_rounds}")
            time.sleep(ctx.poll_interval)
        # Harvest the baseline action log
        _det = ctx.get(f"/api/simulation/{b_sim}/run-status/detail")
        acts = ((_det.get("data") or {}).get("all_actions")) or []
        if not acts:
            _a2 = ctx.get(f"/api/simulation/{b_sim}/actions", params={"limit": 10000})
            acts = ((_a2.get("data") or {}).get("actions")) or []
        _bp = ctx.run_dir / "04f_baseline_actions.jsonl"
        with open(_bp, "w", encoding="utf-8") as f:
            for a in acts:
                f.write(json.dumps(a, ensure_ascii=False) + "\n")
        ctx.baseline_actions_path = str(_bp)
        # Aggregate the baseline so the report can diff shock − baseline
        try:
            from .chart_aggregator import aggregate_all as _agg
            _ba = _agg(acts, time_horizon=getattr(ctx, "time_horizon", "4w"),
                       confidence_level=getattr(ctx, "confidence_level", 80))
            _gp = ctx.run_dir / "04g_baseline_analytics.json"
            ctx.save("04g_baseline_analytics.json", _ba)
            ctx.baseline_analytics_path = str(_gp)
        except Exception as _ae:  # noqa: BLE001
            logger.warning(f"{node.id} baseline aggregate skipped: {_ae}")
        logger.info(f"{node.id} baseline run: {len(acts)} actions harvested "
                    f"({b_agents} agents, {b_rounds} rounds)")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node.id} baseline run skipped (best-effort, main run "
                       f"unaffected): {e}")
    finally:
        if b_sim:
            try:
                from .simulation_runner import SimulationRunner
                SimulationRunner.shutdown_env(b_sim)
            except Exception:  # noqa: BLE001
                pass


def _host_memory_gb() -> tuple[Optional[float], Optional[float]]:
    """Return (mem_total_gb, mem_available_gb) on Linux via /proc/meminfo, else (None, None)."""
    try:
        if not os.path.exists("/proc/meminfo"):
            return None, None
        total_kb = avail_kb = None
        with open("/proc/meminfo", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemTotal:"):
                    total_kb = int(line.split()[1])
                elif line.startswith("MemAvailable:"):
                    avail_kb = int(line.split()[1])
                if total_kb is not None and avail_kb is not None:
                    break
        return (
            (total_kb / (1024 * 1024)) if total_kb else None,
            (avail_kb / (1024 * 1024)) if avail_kb else None,
        )
    except Exception:  # noqa: BLE001
        return None, None


def _resolve_sim_platform(ctx: NodeContext) -> str:
    """Choose OASIS platform mode safely for host RAM & agent scale.

    "parallel" runs Twitter + Reddit + TWO twhin-bert recsys models in one
    process (~10 GB peak RAM on 100-200 agents -> OOM kill on 15 GB hosts).
    When SIM_PLATFORM is unset or "auto", automatically downgrade to single-
    platform "twitter" (--twitter-only) if host memory is constrained or
    agent_count >= 100 on <= 20 GB RAM hosts. Explicit SIM_PLATFORM=twitter|
    reddit|parallel is always honoured.
    """
    raw = os.environ.get("SIM_PLATFORM", "auto").strip().lower()
    if raw in ("twitter", "reddit", "parallel"):
        return raw
    agent_count = int(getattr(ctx, "agent_count", 0) or 0)
    if agent_count <= 0:
        try:
            pf = ctx.run_dir / "03d_profiles.json"
            if pf.exists():
                loaded = json.loads(pf.read_text(encoding="utf-8"))
                agent_count = len(loaded) if isinstance(loaded, list) else len(loaded.get("profiles") or [])
        except Exception:  # noqa: BLE001
            agent_count = 0
    total_gb, avail_gb = _host_memory_gb()
    if avail_gb is not None and avail_gb < 8.0:
        logger.warning(
            f"SIM_PLATFORM=auto: MemAvailable={avail_gb:.1f}GB < 8GB — using "
            f"single-platform 'twitter' to prevent OOM (agents={agent_count})"
        )
        return "twitter"
    if agent_count >= 100 and (total_gb is None or total_gb <= 20.0):
        logger.warning(
            f"SIM_PLATFORM=auto: agents={agent_count} >= 100 on "
            f"{f'{total_gb:.1f}GB' if total_gb else 'unknown-RAM'} host — using "
            f"single-platform 'twitter' to prevent OOM"
        )
        return "twitter"
    return "parallel"


def handle_simulation_run(ctx: NodeContext, node: WorkflowNode) -> None:
    """Start the OASIS simulation and poll until it finishes."""
    if not ctx.simulation_id:
        raise RuntimeError("simulation_run requires simulation_id")
    # C1: optionally run a no-event baseline FIRST (gated + best-effort). This
    # sets ctx.baseline_* for the report to express deviations; on the default
    # path (gate off) it returns immediately and nothing below changes.
    _run_baseline_sim(ctx, node)
    # Reclaim memory from world-building / profile generation before spawning
    # the memory-heavy OASIS + torch/twhin-bert subprocess.
    import gc as _gc
    _gc.collect()
    ctx.emit(node.id, 0, f"Running {ctx.max_rounds} rounds...")

    # Queue mode at the global concurrency cap: when the runner answers
    # "Server busy" (all SIM_MAX_CONCURRENT slots taken), WAIT for a slot
    # instead of failing the run — the executor is already a long-lived
    # background thread. Grants are first-come-on-retry rather than strict
    # FIFO (fine at team scale); CANCEL RUN works while queued
    # (check_cancel); the wait is bounded by SIM_QUEUE_MAX_WAIT (default
    # 2h ≈ one full run ahead of us finishing).
    try:
        max_queue_wait = int(os.environ.get("SIM_QUEUE_MAX_WAIT", "7200"))
    except ValueError:
        max_queue_wait = 7200
    queue_poll = 20
    sim_platform = _resolve_sim_platform(ctx)
    retried_single_platform = False

    def _start_with_queue(platform_name: str) -> Dict[str, Any]:
        queued_for = 0
        while True:
            start_resp = ctx.post_json("/api/simulation/start", {
                "simulation_id": ctx.simulation_id,
                "platform": platform_name,
                "max_rounds": ctx.max_rounds,
            })
            if start_resp.get("success"):
                if queued_for > 0:
                    ctx.emit_event("sim_queued", {"cleared": True})
                return start_resp
            err = str(start_resp.get("error") or "")
            if "Server busy" not in err:
                raise RuntimeError(f"sim start failed: {err}")
            if queued_for >= max_queue_wait:
                raise RuntimeError(
                    f"sim start failed: waited {queued_for // 60} min in the "
                    f"queue without a simulation slot opening — {err}")
            if queued_for == 0:
                logger.info(f"{node.id} queued for a simulation slot: {err}")
            import re as _re
            _pm = _re.search(r"#(\d+)", err)
            position = int(_pm.group(1)) if _pm else 0
            pos_txt = f", position #{position}" if position else ""
            ctx.emit(node.id, 0,
                     f"Queued — waiting for a simulation slot{pos_txt} "
                     f"({queued_for // 60} min in queue)")
            ctx.emit_event("sim_queued", {
                "seconds": queued_for,
                "minutes": queued_for // 60,
                "position": position,
            })
            ctx.check_cancel()
            time.sleep(queue_poll)
            queued_for += queue_poll

    # P0-2 & P1-1: Patch pre-simulation baseline premise + stepped world-state
    # plan into simulation_config.json BEFORE launching OASIS, so Round 0 agents
    # receive calibrated baseline anchors and every subsequent round receives
    # hard-injected state carry-over (Year 1 → Year N).
    try:
        from .simulation_manager import SimulationManager as _SM
        from .baseline_rag import render_agent_premise as _render_premise
        from .world_state_machine import init_world_state as _init_ws
        _sim_dir = Path(_SM()._get_simulation_dir(ctx.simulation_id))
        _cfg_path = _sim_dir / "simulation_config.json"
        if _cfg_path.exists():
            _sim_cfg = json.loads(_cfg_path.read_text(encoding="utf-8"))
            _ba = getattr(ctx, "baseline_anchors", None)
            if not _ba:
                _ba_path = ctx.run_dir / "00b_baseline_anchors.json"
                if _ba_path.exists():
                    _ba = json.loads(_ba_path.read_text(encoding="utf-8"))
                    ctx.baseline_anchors = _ba
            _premise_txt = _render_premise(_ba) if _ba else ""
            if _premise_txt:
                _sim_cfg["baseline_premise"] = _premise_txt
            _kv: List[str] = []
            _w_obj = getattr(ctx, "world", None)
            if not _w_obj and (ctx.run_dir / "00_world.json").exists():
                _w_obj = json.loads((ctx.run_dir / "00_world.json").read_text(encoding="utf-8"))
            if isinstance(_w_obj, dict):
                _kv = [str(v) for v in (_w_obj.get("key_variables") or []) if str(v).strip()][:10]
            _ws_plan = _init_ws(
                ctx.requirement,
                key_variables=_kv,
                time_horizon=ctx.time_horizon or "4w",
                total_rounds=ctx.max_rounds,
                baseline_anchors=_ba,
            )
            _sim_cfg["world_state_plan"] = _ws_plan
            _cfg_path.write_text(
                json.dumps(_sim_cfg, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            logger.info(
                f"{node.id} patched simulation_config.json with "
                f"baseline_premise ({len(_premise_txt)} chars) and "
                f"world_state_plan ({_ws_plan.get('horizon_label')}, "
                f"{len(_ws_plan.get('variables') or [])} vars)"
            )
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node.id} world_state/baseline_premise patch skipped: {e}")

    start = _start_with_queue(sim_platform)
    ctx.save("04a_start.json", start["data"])

    # Map each agent's OASIS user_id → its influence-graph node_id, so the action
    # events below can carry node identity. The OASIS sim logs actions by integer
    # agent_id + a generic display name ("Organization #1"); without this join the
    # feed and the interaction graph lose the world identity and downstream can't
    # tie an edge back to its node (e.g. the benchmark's core↔ecosystem metric).
    id_to_node: Dict[Any, str] = {}
    id_to_name: Dict[Any, str] = {}
    name_to_id: Dict[str, Any] = {}
    try:
        _pf = ctx.get(f"/api/simulation/{ctx.simulation_id}/profiles")
        for _p in ((_pf.get("data") or {}).get("profiles") or []):
            if not isinstance(_p, dict):
                continue
            _uid = _p.get("user_id")
            if _uid is None:
                continue
            if _p.get("node_id"):
                id_to_node[_uid] = str(_p["node_id"])
            # The OASIS action log names agents generically ("Organization #1");
            # keep the profile's world identity so the feed shows the real actor.
            if _p.get("name"):
                id_to_name[_uid] = str(_p["name"])
        logger.info(f"{node.id} node identity map: {len(id_to_node)} agents → nodes")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node.id} node identity map skipped: {e}")

    # ── Attribute provenance, for agent_step / fallback ────────────────────
    #
    # The two questions this screen was built for and could not answer:
    # which attributes a decision consulted, and what happens when one is
    # missing. The action log names its actor but carries no attributes, so the
    # join is by name against the profiles this run wrote.
    #
    # Built ONCE here rather than per poll: the profile set does not change
    # while the simulation runs.
    _prov_idx, _obs_dims, _trace_mod = {}, (), None
    try:
        from ..utils import trace_prov as _tp
        from ..utils import trace as _trace_mod
        from ..utils.trace_summary import _as_list as _aslist
        import json as _json
        _pf = ctx.run_dir / "03d_profiles.json"
        _rows = _aslist(_json.loads(_pf.read_text(encoding="utf-8"))) if _pf.exists() else []
        if not _rows:
            _pp = ctx.run_dir / "00_population.json"
            _rows = _aslist(_json.loads(_pp.read_text(encoding="utf-8"))) if _pp.exists() else []
        _prov_idx = _tp.index_by_name(_rows)
        # _obs_dims stays empty. It is the list of dimensions the population
        # pack anchored to a published source, and these runs build INSTITUTION
        # agents, which are not drawn from a person pool — so nothing here is
        # `observed`, and saying so is the point rather than a shortcoming.
        # A person-level run would pass the pack's `dims` in here.
        logger.info(f"{node.id} attribute provenance: {len(_prov_idx)} personas indexed")
    except Exception as e:                                  # noqa: BLE001
        logger.warning(f"{node.id} attribute provenance unavailable: {e}")

    # Volume guard. The plan allows 2000 agents x 10 rounds; at ~200B an event
    # that is megabytes of trace. Real runs land in the low hundreds, so this
    # never fires in practice — it is a backstop, and it logs when it trips so
    # the gap is never silent.
    _STEP_CAP = 3000
    _steps_traced = 0
    _gaps_seen = set()

    last_round_emitted = -1
    last_action_offset = 0
    consecutive_poll_errors = 0
    while True:
        ctx.check_cancel()
        try:
            status = ctx.get(f"/api/simulation/{ctx.simulation_id}/run-status")
            sd = status["data"]
            consecutive_poll_errors = 0
        except Exception as poll_err:  # noqa: BLE001
            consecutive_poll_errors += 1
            if consecutive_poll_errors >= 5:
                raise RuntimeError(
                    f"simulation status polling failed {consecutive_poll_errors} "
                    f"times consecutively: {poll_err}"
                ) from poll_err
            logger.warning(
                f"{node.id} transient status poll error "
                f"({consecutive_poll_errors}/5): {poll_err}"
            )
            time.sleep(min(10.0, ctx.poll_interval * consecutive_poll_errors))
            continue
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

        # Pull ALL new actions since last poll and split them two ways:
        #   1. the feed (round_action) — capped at FEED_CAP per poll so the
        #      right-hand activity list stays readable, and
        #   2. the graph edges (interaction_edges) — EVERY action with a
        #      resolvable target becomes an edge, so the live canvas densifies
        #      round-by-round instead of staying a hollow sphere until the end.
        # The old limit=8 fed both from the same trickle → 15 edges total.
        FEED_CAP = 8
        POLL_ACTION_LIMIT = 2000  # cap per poll so one fetch can't be unbounded
        try:
            acts = ctx.get(
                f"/api/simulation/{ctx.simulation_id}/actions",
                params={"limit": POLL_ACTION_LIMIT, "offset": last_action_offset},
            )
            arr = ((acts.get("data") or {}).get("actions") or [])
            if arr:
                last_action_offset += len(arr)
                edge_batch = []
                for idx, a in enumerate(arr):
                    args = a.get("action_args") or {}
                    target_name = (args.get("post_author_name")
                                   or args.get("original_author_name")
                                   or args.get("target_user_name")
                                   or args.get("comment_author_name") or "")
                    # Learn this batch's name→id so a target (which only carries a
                    # name) can still be resolved to its node below.
                    if a.get("agent_name") and a.get("agent_id") is not None:
                        name_to_id[a["agent_name"]] = a["agent_id"]
                    # Feed: only the first FEED_CAP of this batch, so the
                    # activity list grows at a readable pace.
                    if idx < FEED_CAP:
                        # Pull the textual payload so the frontend can render
                        # 'X posted "Y"' instead of just 'X posted'. Different
                        # action types put content in different keys.
                        content = (args.get("content")
                                   or args.get("quote_content")
                                   or args.get("post_content")
                                   or args.get("original_content")
                                   or args.get("comment_content") or "")
                        ctx.emit_event("round_action", {
                            "agent_id": a.get("agent_id"),
                            "agent_name": id_to_name.get(a.get("agent_id")) or a.get("agent_name"),
                            "node_id": id_to_node.get(a.get("agent_id"), ""),
                            "action_type": a.get("action_type"),
                            "target_name": target_name,
                            "content": content[:280] if content else "",
                            "round": a.get("round_num", cur),
                            "timestamp": a.get("timestamp", ""),
                        })
                    # ── trace: this decision, and what it had in front of it ──
                    if _trace_mod is not None and _steps_traced < _STEP_CAP:
                        try:
                            _who = a.get("agent_name") or ""
                            _prof = _prov_idx.get(str(_who).strip().lower()) or {}
                            _attrs = _tp.attrs_of(_prof, _obs_dims) if _prof else []
                            _rnd = a.get("round_num", a.get("round", cur))
                            _sid = _trace_mod.emit(
                                "agent_step", a.get("action_type") or "ACTION",
                                agent=_who, rnd=_rnd,
                                data={"attrs_read": _attrs,
                                      "institution": _prof.get("institution"),
                                      "verb": (a.get("action_type") or "acted")
                                              .replace("_", " ").lower(),
                                      "excerpt": (args.get("content")
                                                  or args.get("quote_content") or "")[:120]})
                            _steps_traced += 1
                            # A fallback is per (persona, attribute), not per
                            # action: the model supplied the value once. Emitting
                            # it per decision would multiply one estimate into
                            # hundreds and inflate the very number this screen
                            # exists to report honestly.
                            for _miss in _tp.missing_of(_prof):
                                _key = (_who, _miss)
                                if _key in _gaps_seen:
                                    continue
                                _gaps_seen.add(_key)
                                _trace_mod.emit("fallback", _miss, parent=_sid,
                                            agent=_who, rnd=_rnd,
                                            data={"want": _miss,
                                                  "strategy": "model_estimate",
                                                  "tag": "LLM_ESTIMATED",
                                                  "note": "Not held for this agent. "
                                                          "Produced by the model and tagged so "
                                                          "the report can tell them apart."})
                        except Exception:                   # noqa: BLE001
                            pass
                    elif _steps_traced == _STEP_CAP:
                        _steps_traced += 1
                        logger.warning(f"{node.id} trace: agent_step capped at "
                                       f"{_STEP_CAP}; later decisions are not traced")

                    # Edges: every targeted interaction in the batch.
                    src = a.get("agent_name")
                    if src and target_name and src != target_name:
                        edge_batch.append({
                            "from_name": src, "to_name": target_name,
                            "from_node": id_to_node.get(a.get("agent_id"), ""),
                            "to_node": id_to_node.get(name_to_id.get(target_name), ""),
                            "relation": a.get("action_type") or "interacted",
                        })
                # Ship edges in chunks so the SSE payload stays small.
                for j in range(0, len(edge_batch), 100):
                    ctx.emit_event("interaction_edges", {
                        "edges": edge_batch[j:j + 100],
                    })
        except Exception as e:
            logger.warning(f"{node.id} action sample skipped: {e}")

        if runner in ("completed", "stopped", "finished"):
            ctx.save("04b_run_status_final.json", sd)
            break
        if runner in ("error", "failed"):
            err_msg = str(sd.get("error") or "")
            total_acts = int(sd.get("total_actions_count") or 0)
            has_usable_progress = (
                cur >= max(1, tot // 2) and (last_action_offset > 0 or total_acts > 0)
            )
            # If dual-platform parallel mode died (e.g. OOM SIGKILL -9) and we
            # have not yet retried in single-platform mode, retry once on
            # twitter-only (--twitter-only halves peak RAM).
            if sim_platform == "parallel" and not retried_single_platform:
                retried_single_platform = True
                sim_platform = "twitter"
                logger.warning(
                    f"{node.id} parallel simulation failed at round {cur}/{tot} "
                    f"({err_msg[:200]}) — retrying in single-platform 'twitter' mode"
                )
                ctx.emit(
                    node.id,
                    max(5, pct),
                    "Dual-platform simulation hit memory limit; retrying in single-platform mode...",
                )
                import gc as _gc
                _gc.collect()
                start = _start_with_queue(sim_platform)
                ctx.save("04a_start.json", start["data"])
                last_round_emitted = -1
                last_action_offset = 0
                time.sleep(ctx.poll_interval)
                continue
            # If the simulation already ran >= 50% of rounds and collected real
            # agent actions, salvage the partial run cleanly instead of losing
            # all completed work to a late-stage worker crash.
            if has_usable_progress:
                logger.warning(
                    f"{node.id} simulation runner exited with '{runner}' after "
                    f"round {cur}/{tot} ({max(last_action_offset, total_acts)} actions); "
                    f"salvaging completed rounds for downstream report"
                )
                sd_salvaged = {**sd, "salvaged": True, "salvaged_at_round": cur}
                ctx.save("04b_run_status_final.json", sd_salvaged)
                break
            raise RuntimeError(f"simulation runner {runner}: {sd}")
        time.sleep(ctx.poll_interval)

    # Persist actions for downstream nodes (chart_aggregation, report)
    try:
        actions = ctx.get(f"/api/simulation/{ctx.simulation_id}/actions",
                          params={"limit": 10000})
        if actions.get("success"):
            ctx.save("04c_actions.json", actions["data"])
            # ── Emit the FULL interaction graph as agent↔agent edges ──
            # The per-round round_action events above are capped at 8 per poll
            # (feed readability), so the live canvas only ever saw a handful of
            # edges — 200 nodes / 15 edges → a hollow sphere. Here we have the
            # complete action log, so extract EVERY real interaction (an action
            # with a resolvable target agent) into an edge and ship it. This is
            # what makes the graph an actual network: dedup'd A→B pairs from
            # real follow/like/comment/repost behaviour, no synthetic padding.
            try:
                all_acts = (actions["data"] or {}).get("actions") or []
                # Complete name→id from the full log so BOTH edge endpoints (the
                # target only carries a name) resolve to their node.
                for a in all_acts:
                    if a.get("agent_name") and a.get("agent_id") is not None:
                        name_to_id[a["agent_name"]] = a["agent_id"]
                seen_pairs = set()
                edge_batch = []
                for a in all_acts:
                    src = a.get("agent_name")
                    args = a.get("action_args") or {}
                    tgt = (args.get("post_author_name")
                           or args.get("original_author_name")
                           or args.get("target_user_name")
                           or args.get("comment_author_name") or "")
                    if not src or not tgt or src == tgt:
                        continue
                    key = tuple(sorted((src, tgt)))
                    if key in seen_pairs:
                        continue
                    seen_pairs.add(key)
                    edge_batch.append({
                        "from_name": src, "to_name": tgt,
                        "from_node": id_to_node.get(a.get("agent_id"), ""),
                        "to_node": id_to_node.get(name_to_id.get(tgt), ""),
                        "relation": a.get("action_type") or "interacted",
                    })
                # Ship in chunks so the SSE payload stays small.
                for j in range(0, len(edge_batch), 100):
                    ctx.emit_event("interaction_edges", {
                        "edges": edge_batch[j:j + 100],
                    })
                logger.info(
                    f"{node.id} emitted {len(edge_batch)} interaction edges "
                    f"from {len(all_acts)} actions"
                )
            except Exception as e:
                logger.warning(f"{node.id} interaction edge emit skipped: {e}")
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

    # Persist the stepped world_state.json evolved during OASIS rounds so the
    # report layer and Observatory can cite realized Year 1 → Year N trajectories.
    try:
        from .simulation_manager import SimulationManager as _SM2
        _ws_path = Path(_SM2()._get_simulation_dir(ctx.simulation_id)) / "world_state.json"
        if _ws_path.exists():
            _ws_data = json.loads(_ws_path.read_text(encoding="utf-8"))
            ctx.world_state = _ws_data
            ctx.save("04h_world_state.json", _ws_data)
            logger.info(
                f"{node.id} captured stepped world_state.json "
                f"({len(_ws_data.get('history') or [])} snapshots)"
            )
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node.id} world_state.json capture skipped: {e}")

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
    # Domain-adaptive KPI anchor: forward THIS topic's key variables (the
    # measurable quantities build_world identified — 利率/汇率 for an economic
    # topic, 掉粉率/情绪 for a public-opinion one). The report locks its KPI
    # panel to these so it reports the RIGHT metrics per domain instead of the
    # LLM guessing. Guarded: no world file → empty list → old behaviour.
    # Read the world from ctx, not from disk. build_world already published it
    # (ctx.world / ctx.countries) and we are on the same thread; 00_world.json
    # exists for the OASIS subprocess and the post-run Observatory, which are
    # not. Kept as a fallback for a resumed run whose ctx was rebuilt.
    _key_vars = []
    try:
        _w = getattr(ctx, "world", None)
        if not _w:
            _wp = ctx.run_dir / "00_world.json"
            if _wp.exists():
                _w = json.loads(_wp.read_text(encoding="utf-8"))
        if _w:
            _key_vars = [str(v) for v in (_w.get("key_variables") or []) if str(v).strip()][:12]
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node.id} key_variables load skipped: {e}")

    # Geography anchor. Without this the report has no idea which jurisdiction
    # it is writing about: its baseline web searches return whatever dominates
    # the literature (for DRG that is US Medicare), and the calibration table
    # ends up pinning an Abu Dhabi hospital to CMS FY2026 — the exact defect in
    # proj_a19a9b1c1e4f. Same fallback order as _key_vars above.
    _countries = list(getattr(ctx, "countries", None) or [])
    if not _countries:
        try:
            _w2 = getattr(ctx, "world", None)
            if _w2:
                _countries = [str(c).strip() for c in (_w2.get("countries") or [])
                              if str(c).strip()]
        except Exception:  # noqa: BLE001
            pass
    if _countries:
        logger.info(f"{node.id} report geography anchor: {_countries}")
    else:
        logger.warning(f"{node.id} NO geography anchor for the report — "
                       f"baseline facts will not be constrained to a country")

    # C1: if a no-event baseline was run, hand the report a compact summary so it
    # reports results as deviations from a REAL simulated baseline (not an
    # LLM-estimated one). Empty on the default path → report behaves as before.
    _baseline_summary = ""
    try:
        if getattr(ctx, "baseline_analytics_path", None):
            _ba = json.loads(Path(ctx.baseline_analytics_path).read_text(encoding="utf-8"))
            _stl = ((_ba.get("sentiment") or {}).get("timeline")) or []
            _scores = [p.get("score") for p in _stl if isinstance(p, dict) and p.get("score") is not None]
            _mix = _ba.get("actionmix") or {}
            _baseline_summary = json.dumps({
                "note": "no-event counterfactual baseline (simulated)",
                "sentiment_avg": round(sum(_scores) / len(_scores), 2) if _scores else None,
                "sentiment_points": len(_stl),
                "actionmix": _mix if isinstance(_mix, dict) else {},
            }, ensure_ascii=False)[:1500]
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node.id} baseline summary skipped: {e}")

    # Demographic evidence for the report: the computed composition of the
    # anchored public, with per-subgroup sample sizes, intervals and the groups
    # that drew nobody. Without it the report writes subgroup claims from agent
    # prose and cannot know a group had three members or none at all.
    _population_md = ""
    try:
        _pop_path = ctx.run_dir / "00_population_stats.json"
        if _pop_path.exists():
            from . import population_stats as _ps
            _population_md = _ps.render_markdown(
                json.loads(_pop_path.read_text(encoding="utf-8")))
            logger.info(f"{node.id} population evidence attached to report "
                        f"({len(_population_md)} chars)")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node.id} population evidence skipped: {e}")

    # The report prints this as "the real scale of this run — a hard fact a
    # reader can check". ctx.agent_count is the REQUESTED target, which a run
    # routinely misses (a 100-agent request produced 96 profiles, and the report
    # then told readers it had simulated 100). Send what was actually built.
    _actual_agents = ctx.agent_count
    try:
        _prof_path = ctx.run_dir / "03d_profiles.json"
        if _prof_path.exists():
            _pd = json.loads(_prof_path.read_text(encoding="utf-8"))
            _n = _pd.get("count") if isinstance(_pd, dict) else None
            if not _n and isinstance(_pd, dict):
                _n = len(_pd.get("profiles") or [])
            if _n:
                if _n != ctx.agent_count:
                    logger.info(f"{node.id} report scale: requested "
                                f"{ctx.agent_count}, actually built {_n}")
                _actual_agents = int(_n)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node.id} actual agent count unavailable: {e}")

    _baseline_anchors_payload = getattr(ctx, "baseline_anchors", None)
    if not _baseline_anchors_payload:
        try:
            _bap = ctx.run_dir / "00b_baseline_anchors.json"
            if _bap.exists():
                _baseline_anchors_payload = json.loads(_bap.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"{node.id} baseline_anchors load skipped: {e}")

    _world_state_payload = getattr(ctx, "world_state", None)
    if not _world_state_payload:
        try:
            _wsp = ctx.run_dir / "04h_world_state.json"
            if _wsp.exists():
                _world_state_payload = json.loads(_wsp.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"{node.id} world_state load skipped: {e}")

    rep = ctx.post_json("/api/report/generate",
                        {"simulation_id": ctx.simulation_id,
                         "agent_count": _actual_agents,
                         "max_rounds": ctx.max_rounds,
                         "scenario_mode": ctx.scenario_mode,
                         "economic_models": list(ctx.economic_models or []),
                         "analysis_focus": list(ctx.analysis_focus or []),
                         "audience": ctx.audience or "",
                         "perspective": ctx.perspective or "",
                         "key_variables": _key_vars,
                         "countries": _countries,
                         "baseline_summary": _baseline_summary,
                         "population_md": _population_md,
                         "baseline_anchors": _baseline_anchors_payload,
                         "world_state": _world_state_payload,
                         "time_horizon": ctx.time_horizon,
                         "confidence_level": ctx.confidence_level,
                         # Baseline anchor (B): forward the user's uploaded
                         # doc so the report cites their real figures and
                         # contrasts them with model-projected values.
                         "doc_text": ctx.doc_text or "",
                         # Step-0 classification: org-level topics make the
                         # report include a per-department bottom-up roll-up.
                         "topic_angle": (getattr(ctx, "topic_analysis", {}) or {}).get("suggested_angle") or ""})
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
        # Dedup signature for report_progress events (emit only on change).
        last_prog_sig = None
        from pathlib import Path as _Path
        from .report_agent import ReportManager as _RM
        while True:
            # Cancel checkpoint: report generation is the longest node
            # (minutes, 6 sections × 3-5 tool calls each). Check the user's
            # cancel flag every poll so Cancel takes effect within one poll
            # interval instead of waiting for the whole report to finish.
            ctx.check_cancel()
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

            # Structured progress for the Studio Distill card: overall %,
            # the section being written RIGHT NOW, done count and the
            # planned total (outline length). The section-file stream below
            # only ever surfaces FINISHED sections — without a total, the
            # card read "4/4 written" while two sections were still coming.
            try:
                if report_id:
                    _folder = _Path(_RM._get_report_folder(report_id))
                    _prog = {}
                    _pf = _folder / "progress.json"
                    if _pf.exists():
                        _prog = json.loads(_pf.read_text(encoding="utf-8"))
                    _total = 0
                    _of = _folder / "outline.json"
                    if _of.exists():
                        _outline = json.loads(_of.read_text(encoding="utf-8"))
                        _total = len(_outline.get("sections") or [])
                    _sig = (_prog.get("progress"), _prog.get("current_section"),
                            len(_prog.get("completed_sections") or []), _total)
                    if _sig != last_prog_sig:
                        last_prog_sig = _sig
                        ctx.emit_event("report_progress", {
                            "progress": _prog.get("progress", pct),
                            "current_section": _prog.get("current_section") or "",
                            "completed": len(_prog.get("completed_sections") or []),
                            "total_sections": _total,
                        }, node_id=node.id)
            except Exception as _e:  # noqa: BLE001
                logger.debug(f"report_progress emit skipped: {_e}")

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
            # Pre-generate the download PDF so the button is an instant file
            # transfer (the "paper site" model). Best-effort — a PDF failure
            # must never fail the run; the endpoint can lazily retry later.
            try:
                from .report_pdf import ensure_report_pdf
                ensure_report_pdf(ctx.run_dir)
            except Exception as e:  # noqa: BLE001
                logger.warning(f"report pdf pre-generation skipped: {e}")

    # The resident sim env's LAST consumer is the report agent's interview
    # tool. With the report written, that subprocess only holds ~1.5-2GB
    # (torch + recsys BERT + both platform envs) — 8 of these piled up and
    # OOM-killed new runs. Release it; on-disk artifacts are untouched.
    if ctx.simulation_id:
        try:
            from .simulation_runner import SimulationRunner
            SimulationRunner.shutdown_env(ctx.simulation_id)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"{node.id} env release skipped: {e}")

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


def handle_world_building(ctx: NodeContext, node: WorkflowNode) -> None:
    """Topic → World. Reconstruct the social SYSTEM (institutions / groups /
    transmission channels + a directed influence graph) BEFORE any agent, then
    seed an organization-first population from it. Produces 00_world.json and
    00_population.json and emits the world graph so the UI can show 'Build the
    World' up front. Runs upstream of everything; nothing downstream depends on
    it yet, so it can't break the existing pipeline."""
    ctx.emit(node.id, 0, "Building the world…")
    from . import world_builder, population_from_world

    ta = getattr(ctx, "topic_analysis", None)
    if not ta:
        try:
            from .scoping import analyze_topic
            ta = analyze_topic(ctx.requirement) or {}
            ctx.topic_analysis = ta
        except Exception as e:  # noqa: BLE001
            logger.warning(f"{node.id} topic analysis failed: {e}")
            ta = {}

    # Load the ontology the ontology_generation step just produced, so the world
    # INSTANTIATES it (ontology → world, per the design). None if that stage
    # didn't run (then we derive an ontology from the world as a fallback below).
    onto_in = None
    try:
        _op = ctx.run_dir / "00_ontology.json"
        if _op.exists():
            onto_in = json.loads(_op.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node.id} ontology load skipped: {e}")

    # Ground the world in the user's uploaded document. Two sources feed the SAME
    # single graph (build_world stays the only graph builder — nothing draws a
    # competing one):
    #   • real_entities: concrete names a heavier extractor (Zep) pulled from a
    #     long doc. When Zep is enabled, entity_extraction runs BEFORE build_world
    #     (see workflow_planner ordering) and leaves them in 02b_graph_data.json.
    #   • doc_text: the raw document text, for short/medium docs read in one shot.
    real_entities = None
    try:
        _gp = ctx.run_dir / "02b_graph_data.json"
        if _gp.exists():
            _gd = json.loads(_gp.read_text(encoding="utf-8"))
            _names = [n.get("name") for n in (_gd.get("nodes") or [])
                      if isinstance(n, dict) and n.get("name")
                      and not str(n.get("id", "")).startswith("w:")]  # skip our own world hubs
            real_entities = _names or None
            if real_entities:
                logger.info(f"{node.id} grounding world in {len(real_entities)} "
                            f"Zep-extracted entities from the document")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node.id} entity grounding skipped: {e}")

    # Resolve the pool BEFORE building the world, so the world model can be
    # told which attributes actually exist to split the public on. step-0
    # already names the countries, which is all resolve() needs — and a wrong
    # guess here costs nothing, since the pool is resolved again afterwards
    # from the world's own countries and that result is the one used.
    _vocab = None
    try:
        # Imported here as well as at the anchoring step below: this call site
        # runs earlier in the function, and the later `from . import
        # population_pack` binds the name only from its own line onward — so
        # touching it here read as an unassigned local and the vocabulary was
        # silently skipped on every run.
        from . import population_pack
        _txt = " ".join(str(x) for x in
                        (ctx.requirement, (ta or {}).get("summary")) if x)
        # `countries` is declared in the scoping prompt but this path returns a
        # structure payload that has never carried it, so reading it alone
        # resolved nothing — and resolving nothing produces an empty
        # vocabulary, no exception and no log line, which is how this stayed
        # invisible for a whole run. Fall back to naming the country from the
        # text itself.
        _cty = (ta or {}).get("countries") or population_pack.countries_in_text(_txt)
        _pre = population_pack.resolve(_cty, _txt)
        _vocab = population_pack.splittable_vocabulary(_pre)
        if _vocab:
            logger.info(f"{node.id} offering the world builder the "
                        f"{_pre.get('source_id')} vocabulary "
                        f"({len(_vocab.splitlines()) - 1} splittable attributes)")
        else:
            logger.warning(
                f"{node.id} no population vocabulary for the world builder "
                f"(countries={_cty or 'none found'}) — the public split will "
                f"not be constrained to attributes the data holds")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node.id} population vocabulary skipped: {e}")

    try:
        world = world_builder.build_world(
            ctx.requirement, ta, ontology=onto_in,
            doc_text=getattr(ctx, "doc_text", None), real_entities=real_entities,
            population_vocabulary=_vocab)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node.id} world build failed: {e}")
        ctx.emit(node.id, 100, "World step skipped")
        return

    # A structural fallback means the LLM world build failed and everything
    # downstream runs on a skeleton. That used to be visible only in the server
    # log while the run reported success and still produced a full report —
    # surface it on the timeline so a degraded run is recognisable as one.
    if world.get("_fallback"):
        logger.warning(f"{node.id} world build FELL BACK to the structural "
                       f"skeleton — domains/countries and the influence graph "
                       f"are not model-derived for this run")
        ctx.emit_event("world_degraded", {
            "reason": "The world model could not be built from the LLM reply; "
                      "a structural skeleton was used instead.",
            "impact": "Influence graph, domains and country scope are "
                      "approximate; population anchoring may be unavailable.",
        })

    # Anchor 'public' agents to real people. Two tiers, best first:
    #   1. A vendored record pool (US ACS PUMS …) — whole sampled persons, so
    #      the joint distribution (age x income x education) survives.
    #   2. LLM-designed marginals — independent per-dimension draws, which
    #      overstate rare combinations ~16x. Tagged LLM_ESTIMATED downstream.
    # Purely additive: with neither, agents are built exactly as before.
    try:
        from . import population_pack
        # The public nodes name the population being simulated, so they are the
        # first thing consulted — ahead of `countries`, which answers a
        # different question ("which countries does this system involve").
        # The two diverge whenever a foreign actor drives a domestic effect: a
        # shipped run on "the Fed cuts 50bp — trace the impact on ASEAN-5"
        # listed six countries, so resolve() saw a multi-country topic and gave
        # up, while the world held exactly one public node — "ASEAN-5
        # Households". The US was there because the Fed is the shock, not
        # because Americans were being simulated.
        _pub = [n.get("name") for n in (world.get("nodes") or [])
                if isinstance(n, dict) and n.get("kind") == "public"
                and n.get("name")]
        # Everything that says what is being asked, for the demographic-vs-
        # attitude pool choice. The poll wording matters most — "would you
        # support" is the clearest signal that the outcome is an opinion — but
        # it is often absent, so the requirement and summary back it up.
        _poll = (ta or {}).get("poll") or {}
        _topic_text = " ".join(str(x) for x in (
            ctx.requirement, (ta or {}).get("summary"),
            _poll.get("question"), " ".join(_poll.get("options") or []),
            " ".join(str(d) for d in ((ta or {}).get("domains") or [])),
        ) if x)

        _pool = None
        _scope = population_pack.scope_from_labels(_pub)
        if _scope:
            _pool = population_pack.resolve([_scope], _topic_text)
            if _pool:
                world["population_scope"] = _scope
                world["population_scope_from"] = "public_nodes"
                logger.info(f"{node.id} population scope {_scope} read from "
                            f"the public node(s) {_pub} (countries said "
                            f"{world.get('countries')})")
        if not _pool:
            _pool = population_pack.resolve(world.get("countries"), _topic_text)
        # `countries` and `nodes` come out of one LLM call and can disagree: a
        # run answering ["Regional (Generic)"] still built the world out of the
        # FCA and the CMA, which are British. Read the country back off the
        # institutions before giving up — otherwise the public is estimated
        # from nothing while UN data for that country sits unused.
        #
        # Only when nothing usable was named. 2+ countries is a deliberate
        # multi-country fallback (a US+China topic has no single population),
        # and that decision must not be overturned by an inference.
        if not _pool and population_pack.country_count(
                world.get("countries")) <= 1:
            _guess = world_builder.infer_country_from_institutions(
                world.get("nodes"))
            if _guess:
                _pool = population_pack.resolve([_guess], _topic_text)
                if _pool:
                    # Record it as the resolved scope, keeping the original
                    # label visible so the inference stays auditable.
                    world["countries_stated"] = world.get("countries")
                    world["countries"] = [_guess]
                    world["country_inferred_from"] = "institutions"
                    logger.info(
                        f"{node.id} countries {world['countries_stated']} named "
                        f"no usable country; institutions imply {_guess} — "
                        f"population anchored via the inferred scope")
                else:
                    logger.info(
                        f"{node.id} institutions imply {_guess}, but no pack "
                        f"covers it — staying LLM_ESTIMATED")
        if _pool:
            world["population"] = _pool
            world["population_provenance"] = population_pack.describe(_pool)
            logger.info(
                f"{node.id} population anchored to {_pool.get('source_id')} "
                f"({len(_pool.get('records') or []):,} sampled records, "
                f"vintage {_pool.get('reference_year')})")
            # Backstop for the vocabulary hint above: a public node whose name
            # matches nothing in the pool cannot narrow the draw, so its members
            # are a random slice of the whole population wearing that label.
            # Nothing downstream can tell — hence recording it, so the report
            # can qualify the group instead of presenting it as a real segment.
            _unmatched = population_pack.unconstrained_labels(
                _pool, [n.get("name") for n in (world.get("nodes") or [])
                        if isinstance(n, dict) and n.get("kind") == "public"])
            if _unmatched:
                world["population_unconstrained_groups"] = _unmatched
                world["population_provenance"]["unconstrained_groups"] = _unmatched
                logger.warning(
                    f"{node.id} public node(s) {_unmatched} match no value in "
                    f"{_pool.get('source_id')} — their members are drawn from "
                    f"the whole population, so the split is nominal")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node.id} population pack skipped: {e}")

    try:
        _marg = (ta or {}).get("marginals")
        if isinstance(_marg, dict) and _marg:
            world["marginals"] = _marg
        else:
            # No population-angle marginals from step-0 (this is a government /
            # company topic). But if the world has an AFFECTED PUBLIC node, give
            # it a real demographic distribution anyway — so population anchoring
            # (microsimulation) works for org/gov IMPACT topics too, not just
            # crowd-driven ones. This is where 'who wins / who loses by income
            # group' comes from — the CBO method, which is exactly what gov
            # impact reports need.
            _pub_labels = [n.get("name") for n in (world.get("nodes") or [])
                           if isinstance(n, dict) and n.get("kind") == "public" and n.get("name")]
            # Skip this LLM call entirely when a record pool already anchored
            # the public — the pool supersedes marginals, so generating them
            # would only cost a call and muddy the provenance.
            if _pub_labels and not world.get("population"):
                _pm = world_builder.public_marginals(
                    ctx.requirement, world.get("countries"), _pub_labels)
                if _pm:
                    world["marginals"] = _pm
                    logger.info(f"{node.id} generated public marginals "
                                f"{list(_pm.keys())} for affected public (org/gov topic)")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node.id} public marginals skipped: {e}")

    # Whatever tier supplied the demographics, record it. The report's method
    # box reads this, so an estimate can never be presented as an observation.
    if "population_provenance" not in world and world.get("marginals"):
        try:
            from . import population_pack as _pp
            world["population_provenance"] = _pp.describe(None)
            logger.info(f"{node.id} population NOT anchored — marginals are "
                        f"LLM_ESTIMATED (no pack covers "
                        f"{world.get('countries')})")
        except Exception:  # noqa: BLE001
            pass

    ctx.save("00_world.json", world)
    ctx.world = world
    # Publish the geography anchor to every downstream node IN MEMORY. The world
    # value wins over step-0's guess: the population block above may have
    # replaced `countries` outright (country_inferred_from == "institutions"),
    # and the world model itself is told to name the country whenever it puts a
    # nation-specific body in the graph.
    _ctry = [str(c).strip() for c in (world.get("countries") or []) if str(c).strip()]
    if _ctry:
        ctx.countries = _ctry
        logger.info(f"{node.id} geography anchor for this run: {_ctry}")
    else:
        logger.warning(f"{node.id} world named NO country — downstream "
                       f"calibration cannot be constrained to a jurisdiction")

    from ..models.project import ProjectManager
    # Project identity. ontology_generation normally mints project_id already;
    # only create one here as a fallback (that stage absent / failed), or
    # profile_generation fails with "requires project_id".
    if not ctx.project_id:
        try:
            _proj = ProjectManager.create_project(
                name=(ctx.requirement or "Workflow")[:60])
            _proj.simulation_requirement = ctx.requirement or ""
            _txt = "\n".join(filter(None, [
                ctx.requirement or "", world.get("summary", "")]))
            _proj.total_text_length = len(_txt)
            # Persist — get_project() reloads from project.json, so an in-memory
            # set is lost and prepare_simulation 400s with projectMissingRequirement.
            ProjectManager.save_project(_proj)
            ProjectManager.save_extracted_text(_proj.project_id, _txt or ctx.requirement or "topic")
            ctx.project_id = _proj.project_id
            logger.info(f"{node.id} created project {_proj.project_id} (world path, no ontology stage)")
        except Exception as e:  # noqa: BLE001
            logger.warning(f"{node.id} project creation failed: {e}")
    # Regardless of who created the project, drop the world into its exact dir so
    # the profile generator matches it by project_id (candidate #1) rather than
    # the ambiguous _run_* glob (which could pick a stale prior run).
    if ctx.project_id:
        try:
            _pdir = Path(ProjectManager._get_project_dir(ctx.project_id))
            _pdir.mkdir(parents=True, exist_ok=True)
            (_pdir / "00_world.json").write_text(
                json.dumps(world, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass

    # Only derive an ontology FROM the world when ontology_generation did NOT
    # produce one (fallback). When it did, keep the real ontology intact — the
    # world instantiates it — and don't re-emit (that handler already emitted).
    if not onto_in:
        try:
            onto = world_builder.world_to_ontology(world)
            ctx.save("00_ontology.json", {"ontology": onto})
            for t in onto.get("entity_types", []):
                ctx.emit_event("ontology_entity_type", {
                    "name": t.get("name", ""), "description": t.get("description", ""),
                })
                time.sleep(0.05)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"{node.id} derived ontology failed: {e}")

    try:
        # Stratify on the axis the report breaks findings down by, so thin
        # subgroups get a usable denominator instead of the ~17 agents pure
        # proportional allocation leaves them with. Weights undo the
        # over-sampling at aggregation time.
        _strat = world.get("stratify_by") or (
            "income_group" if world.get("population") else None)
        population = population_from_world.build_population(
            world, ctx.agent_count or 100, stratify_by=_strat)
        ctx.save("00_population.json", population)
        ctx.population = population
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node.id} population build failed: {e}")

    # Computed subgroup composition — the report must write demographic
    # findings from THIS, not from reading agent prose, and must honour its
    # `reportable` flags. Cheap, deterministic, no LLM.
    try:
        from . import population_stats
        _frame = population_stats.build_frame(ctx.population or [])
        if _frame:
            # True population shares from the pack, so the summary can name the
            # groups that drew NO agents — reweighting cannot recover those,
            # and without this they disappear from the report unremarked.
            _truth = {}
            _pool = world.get("population") or {}
            for _i, _d in enumerate(_pool.get("dims") or []):
                _acc, _tot = {}, 0.0
                for _r in _pool.get("records") or []:
                    _v = (_r.get("v") or [None])[_i] if _i < len(_r.get("v") or []) else None
                    if _v is None:
                        continue
                    _w = float(_r.get("w", 1.0) or 1.0)
                    _acc[_v] = _acc.get(_v, 0.0) + _w
                    _tot += _w
                if _tot > 0:
                    _truth[_d] = {k: v / _tot for k, v in _acc.items()}
            _summary = population_stats.summarize(_frame, truth=_truth)
            _summary["provenance"] = world.get("population_provenance")
            # Named to pair with 00_population.json and follow the stage-00
            # convention (no letter suffix); it also sorts right after it.
            ctx.save("00_population_stats.json", _summary)
            _thin = len(_summary.get("not_reportable") or [])
            logger.info(
                f"{node.id} population stats: {_summary['anchored_agents']} "
                f"anchored agents, {len(_summary['dimensions'])} dimensions, "
                f"{_thin} subgroup(s) below n={population_stats.MIN_REPORTABLE_N}")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node.id} population stats skipped: {e}")

    # P1-1: Pre-simulation real-world baseline RAG + composite capability
    # sub-dimension decomposition. Saved to 00b_baseline_anchors.json so both
    # OASIS Round 0 agents and the final ReportAgent share identical calibrated
    # baseline premises instead of inventing contradictory numbers.
    try:
        from .baseline_rag import build_pre_sim_baseline
        _baseline_anchors = build_pre_sim_baseline(
            ctx.requirement,
            countries=list(getattr(ctx, "countries", None) or []),
            time_horizon=ctx.time_horizon or "4w",
        )
        if _baseline_anchors:
            ctx.baseline_anchors = _baseline_anchors
            ctx.save("00b_baseline_anchors.json", _baseline_anchors)
            logger.info(
                f"{node.id} pre-sim baseline anchors ready: "
                f"{len(_baseline_anchors.get('anchors') or [])} anchors, "
                f"{len(_baseline_anchors.get('capability_decompositions') or [])} decompositions"
            )
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node.id} pre-sim baseline RAG skipped: {e}")

    core = world_builder.decision_core(world)
    ctx.emit_event("world_built", {
        "summary": world.get("summary", ""),
        "domains": world.get("domains", []),
        "countries": world.get("countries", []),
        "key_variables": world.get("key_variables", []),
        "decision_core": [n["name"] for n in core],
        "nodes": [{"id": n["id"], "name": n["name"], "kind": n["kind"],
                   "category": n["category"], "authority": n["authority"],
                   "influence": n["influence"]} for n in world.get("nodes", [])],
        "edges": [{"from": e["from"], "to": e["to"], "strength": e["strength"]}
                  for e in world.get("edges", [])],
    })
    n_core = len(core)
    n_chan = sum(1 for n in world.get("nodes", []) if n.get("kind") == "channel")
    ctx.emit(node.id, 100,
             f"World ready · {len(world.get('nodes', []))} nodes "
             f"({n_core} decision-core, {n_chan} channels), "
             f"{len(world.get('edges', []))} influence links")


# ─────────────────────────────────────────── personal decision (sim_kind) ──
#
# Four tool nodes, fixed order (workflow_planner.plan_personal_dag). The logic
# lives in services/personal/pipeline.py so the standalone runner
# (backend/scripts/run_personal_case.py) executes the same code. These
# handlers only move data between ctx, disk and the timeline.

def _personal_llm(max_tokens: int, temperature: float):
    from .llm_adapter import complete as _c
    return lambda s, u: _c(s, u, temperature=temperature, max_tokens=max_tokens)


def _personal_artifact(ctx: NodeContext, key: str, filename: str) -> Dict[str, Any]:
    """In-memory first (same run), then the run dir — so a handler still works
    if a node is re-dispatched on its own."""
    if key in ctx.artifacts and ctx.artifacts[key] is not None:
        return ctx.artifacts[key]
    p = ctx.run_dir / filename
    if p.exists():
        val = json.loads(p.read_text(encoding="utf-8"))
        ctx.artifacts[key] = val
        return val
    raise RuntimeError(f"{key} missing — the node that produces {filename} did not run")


def _personal_search_fn(node: WorkflowNode):
    try:
        from . import web_search
        if web_search.is_configured():
            def search_fn(q):
                res = web_search.search(q, max_results=4, stage="personal")
                if res.get("error"):
                    logger.warning(f"{node.id} public search failed")
                return res
            return search_fn
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node.id} web search unavailable: {e}")
    return None


def _agent_llm():
    """Cast and member creation are long calls; a role's batch of members
    (≤12 answers) is medium; the protagonist's turn is short."""
    cast = _personal_llm(4000, 0.4)
    members = _personal_llm(3000, 0.8)
    group = _personal_llm(2500, 0.7)
    turn = _personal_llm(400, 0.7)

    def route(s, u):
        if "You cast the AGENTS" in s:
            return cast(s, u)
        if "You create the individual MEMBERS" in s:
            return members(s, u)
        if "You play the MEMBERS" in s:
            return group(s, u)
        return turn(s, u)
    return route


def handle_self_world_building(ctx: NodeContext, node: WorkflowNode) -> None:
    from .personal import pipeline as pp
    from .personal import pipeline_v2 as p2
    from .personal import self_world as sw

    ctx.emit(node.id, 5, "Reading the decision")
    try:
        intake = p2.resolve_intake(ctx.requirement, ctx.personal_profile, _personal_llm(1800, 0.1))
    except p2.SafetyStop as e:
        ctx.emit_event("personal_safety", {"message": e.message})
        raise RuntimeError(e.message) from None
    ctx.save(p2.F_INTAKE, intake)
    ctx.artifacts["intake"] = intake
    ev = {k: intake.get(k) for k in ("template", "lang", "summary", "options", "inputs",
                                     "dimensions", "variants", "currency", "sim",
                                     "router_meta", "experiment", "survey", "sandbox")}
    if intake["template"] == "repeat_attempt":
        profile_info = intake["profile_info"]
        ctx.save(pp.F_PROFILE, profile_info)
        ctx.artifacts["personal_profile"] = profile_info
        ev.update({"profile": profile_info.get("profile"), "provided": profile_info.get("provided"),
                   "missing": profile_info.get("missing")})
        # monthly_burn may be estimated by the assumptions step; anything else
        # missing means the run would be about a made-up person — stop here.
        hard_missing = [f for f in profile_info.get("missing") or [] if f != "monthly_burn"]
        if hard_missing:
            ctx.emit_event("personal_profile", ev)
            raise pp.MissingProfileError(
                "personal profile is missing required fields: " + ", ".join(hard_missing)
                + " — state them in the question or fill them on the profile card")
    ctx.emit_event("personal_profile", ev)

    ctx.emit(node.id, 35, "Building the person-centred world")
    world = sw.build_self_world(ctx.requirement, p2.world_profile(intake), _personal_llm(2500, 0.3))
    ctx.save(pp.F_WORLD, world)
    ctx.artifacts["self_world"] = world
    ctx.emit_event("self_world_built", {
        "summary": world.get("summary", ""), "fallback": bool(world.get("fallback")),
        "key_variables": world.get("key_variables", []),
        "nodes": [{k: n.get(k) for k in ("id", "name", "kind", "role", "influence")}
                  for n in world.get("nodes", [])],
        "edges": [{k: e.get(k) for k in ("from", "to", "mechanism", "strength")}
                  for e in world.get("edges", [])],
    })

    if not ctx.project_id:
        try:
            from ..models.project import ProjectManager
            _proj = ProjectManager.create_project(name=(ctx.requirement or "Decision")[:60])
            _proj.simulation_requirement = ctx.requirement or ""
            _txt = "\n".join(filter(None, [ctx.requirement or "", world.get("summary", "")]))
            _proj.total_text_length = len(_txt)
            ProjectManager.save_project(_proj)
            ProjectManager.save_extracted_text(_proj.project_id, _txt or "decision")
            ctx.project_id = _proj.project_id
        except Exception as e:  # noqa: BLE001
            logger.warning(f"{node.id} project creation failed: {e}")
    ctx.emit(node.id, 100, f"World ready · {len(world.get('nodes', []))} nodes"
             f"{' (fallback)' if world.get('fallback') else ''}")


def _assumptions_event(info: Dict[str, Any]) -> Dict[str, Any]:
    params = {}
    for k, v in (info.get("params") or {}).items():
        if v.get("no_effect"):
            continue
        params[k] = {"value": v.get("value"), "low": v.get("low"), "high": v.get("high"),
                     "source_kind": v.get("source_kind"), "label": v.get("label"), "kind": v.get("kind"),
                     "before": v.get("value_before_agents"), "agent_adjusted": bool(v.get("agent_adjusted")),
                     **({"currency": v["currency"]} if v.get("currency") else {})}
    ev = {"template": info.get("template"), "params": params,
          "filled_profile": info.get("filled_profile"), "sources": len(info.get("sources") or [])}
    if info.get("template") == "generic":
        m = info["model"]
        ev.update({"horizon_months": m["horizon_months"],
                   "events": [{"id": e["id"], "label": e["label"], "option": e["option"]} for e in m["events"]],
                   "options": m["options"], "dimensions": m["dimensions"],
                   "models": 1 + len(m.get("members") or [])})
    return ev


def handle_decision_assumptions(ctx: NodeContext, node: WorkflowNode) -> None:
    from .personal import pipeline as pp
    from .personal import pipeline_v2 as p2

    intake = _personal_artifact(ctx, "intake", p2.F_INTAKE)
    world = _personal_artifact(ctx, "self_world", pp.F_WORLD)
    tmpl = intake["template"]
    generic = tmpl == "generic"
    if tmpl == "experiment":
        ctx.emit(node.id, 10, "Generating controlled factorial subjects & shuffled pools")
    elif tmpl == "survey":
        ctx.emit(node.id, 10, "Stratifying synthetic audience panel & quotas")
    elif tmpl == "sandbox":
        ctx.emit(node.id, 10, "Initializing interactive multi-round sandbox world")
    else:
        ctx.emit(node.id, 10, "Building the decision model" if generic else "Setting base rates and payoffs")
    info = p2.build_inputs(ctx.requirement, intake, world,
                           _personal_llm(6000, 0.2) if generic else _personal_llm(3000, 0.2),
                           _personal_search_fn(node))
    ctx.save(pp.F_ASSUMPTIONS, info)
    ctx.artifacts["assumptions"] = info
    ctx.emit_event("assumptions_ready", _assumptions_event(info))
    if tmpl == "experiment":
        pl = info["plan"]
        ctx.emit(node.id, 100,
                 f"Experiment pool ready · {len(pl['subjects']):,} subjects, "
                 f"{pl['n_cells']} cells, {pl['total_applications']:,} shuffled applications")
    elif tmpl == "survey":
        pl = info["plan"]
        ctx.emit(node.id, 100,
                 f"Synthetic panel ready · {len(pl['respondents']):,} respondents across "
                 f"{len(pl['spec']['segments'])} segments ({pl['n_batches']} batches)")
    elif tmpl == "sandbox":
        sp = info["plan"]["spec"]
        ctx.emit(node.id, 100,
                 f"Sandbox ready · {sp['submode']} mode, {len(sp['actors'])} actors, {sp['rounds']} rounds")
    elif generic:
        m = info["model"]
        k = 1 + len(m.get("members") or [])
        ctx.emit(node.id, 100, f"Decision model ready · {len(m['params'])} parameters, "
                               f"{len(m['events'])} events, {m['horizon_months']} months"
                               + (f" · {k} independent models" if k > 1 else ""))
    else:
        n_model = sum(1 for v in info["params"].values() if v.get("source_kind") != "default")
        ctx.emit(node.id, 100, f"Assumptions ready · {n_model}/{len(info['params'])} set for this case, "
                               f"{len(info.get('sources') or [])} sources")


def handle_life_agents(ctx: NodeContext, node: WorkflowNode) -> None:
    from .personal import pipeline as pp
    from .personal import pipeline_v2 as p2

    intake = _personal_artifact(ctx, "intake", p2.F_INTAKE)
    world = _personal_artifact(ctx, "self_world", pp.F_WORLD)
    info = _personal_artifact(ctx, "assumptions", pp.F_ASSUMPTIONS)
    cfg = intake.get("sim") or {}
    tmpl = intake["template"]
    is_exp = tmpl == "experiment"
    is_survey = tmpl == "survey"
    is_sandbox = tmpl == "sandbox"
    if is_exp:
        n_ev = len((info.get("plan") or {}).get("evaluators") or [])
        ctx.emit(node.id, 5, f"Running {n_ev} independent blind evaluators")
    elif is_survey:
        n_resp = len((info.get("plan") or {}).get("respondents") or [])
        ctx.emit(node.id, 5, f"Polling {n_resp:,} synthetic respondents")
    elif is_sandbox:
        n_r = ((info.get("plan") or {}).get("spec") or {}).get("rounds", 10)
        ctx.emit(node.id, 5, f"Running {n_r} interactive sandbox rounds")
    else:
        ctx.emit(node.id, 5, f"Casting {cfg.get('agents', 10)} agents")

    def emit(kind, data):
        ctx.emit_event(kind, data)
        if kind == "round_progress":
            if is_exp:
                lbl = f"Evaluators {data['round']}/{data['total']}"
            elif is_survey:
                lbl = f"Survey batches {data['round']}/{data['total']}"
            else:
                label = "Rounds settled" if is_sandbox and "scenario_round" in data else "Round"
                lbl = f"{label} {data['round']}/{data['total']}"
            ctx.emit(node.id, 10 + int(85 * data["round"] / max(1, data["total"])), lbl)

    llm_fn = _personal_llm(2400, 0.55) if (is_exp or is_survey or is_sandbox) else _agent_llm()
    rec = p2.run_agent_layer(ctx.requirement, intake, world, info, llm_fn,
                             emit=emit, cancel_check=ctx.check_cancel)
    ctx.save(p2.F_AGENTS, rec)
    if info.get("agent_calibrated"):
        ctx.save(pp.F_ASSUMPTIONS, info)
    ctx.artifacts["life_agents"] = rec
    ctx.artifacts["assumptions"] = info
    ctx.emit_event("agents_done", {
        "agents": len(rec.get("roster") or []), "storylines": len(rec.get("storylines") or []),
        "rounds": (rec.get("config") or {}).get("rounds") or (rec.get("stats") or {}).get("rounds"),
        "calls": rec["stats"]["calls"],
        "failed": rec["stats"]["failed"], "cast_fallback": rec.get("cast_fallback"),
        "calibration": {k: {kk: c[kk] for kk in ("label", "before", "after", "low", "high", "signal")}
                        for k, c in (rec.get("calibration") or {}).items()},
        "exploration": bool(rec.get("exploration")),
        "verification": rec.get("verification") or [],
    })
    if is_exp:
        ctx.emit(node.id, 100,
                 f"Evaluators done · {rec['stats'].get('llm_ok', 0)}/{rec['stats']['calls']} blind AI screenings")
    elif is_survey:
        ctx.emit(node.id, 100,
                 f"Survey done · {rec['stats'].get('llm_ok', 0)}/{rec['stats'].get('total_respondents', 0)} AI persona responses")
    elif is_sandbox:
        ctx.emit(node.id, 100,
                 f"Sandbox done · {rec['stats'].get('llm_ok', 0)}/{rec['stats']['rounds']} baseline rounds with AI decisions")
    else:
        action_count = (f"{len(rec.get('verification') or [])} checks to verify" if rec.get("exploration") else
                        f"{len(rec.get('calibration') or {})} assumptions moved")
        ctx.emit(node.id, 100, f"Agents done · {rec['stats']['calls']} turns, {action_count}")


def handle_decision_engine(ctx: NodeContext, node: WorkflowNode) -> None:
    from .personal import pipeline as pp
    from .personal import pipeline_v2 as p2

    intake = _personal_artifact(ctx, "intake", p2.F_INTAKE)
    info = _personal_artifact(ctx, "assumptions", pp.F_ASSUMPTIONS)
    if intake["template"] == "experiment":
        rec = _personal_artifact(ctx, "life_agents", p2.F_AGENTS)
        ctx.emit(node.id, 20, "Aggregating controlled experiment statistics")
        res = p2.run_any_engine(intake, info, cancel_check=ctx.check_cancel, eval_rec=rec)
        ctx.save(pp.F_DECISION, res)
        ctx.artifacts["decision"] = res
        tot = res["totals"]
        ctx.emit_event("decision_ready", {
            "template": "experiment",
            "totals": tot,
            "factors": [{"id": f["factor_id"], "label": f["label"]} for f in res["factor_tables"]],
            **{k: res[k] for k in ("scenarios", "repetitions") if k in res},
        })
        ctx.emit(node.id, 100,
                 f"Aggregated {tot['applications']:,} applications · {tot['stage1']:,} stage-1, {tot['stage2']:,} stage-2")
        return
    if intake["template"] == "survey":
        rec = _personal_artifact(ctx, "life_agents", p2.F_AGENTS)
        ctx.emit(node.id, 20, "Aggregating synthetic audience survey & elasticity")
        res = p2.run_any_engine(intake, info, cancel_check=ctx.check_cancel, eval_rec=rec)
        ctx.save(pp.F_DECISION, res)
        ctx.artifacts["decision"] = res
        ov = res["overall"]
        ctx.emit_event("decision_ready", {
            "template": "survey",
            "overall": ov,
            "optimal_price": res.get("optimal_price"),
            "currency": (res.get("spec") or {}).get("currency", "CNY"),
            "segments": [{"label": s["label"], "intent_rate": s["intent_rate"]} for s in res.get("segments") or []],
            **{k: res[k] for k in ("scenarios", "repetitions") if k in res},
        })
        ctx.emit(node.id, 100,
                 f"Aggregated {ov['n']:,} respondents · positive intent {ov['intent_rate'] * 100:.1f}%")
        return
    if intake["template"] == "sandbox":
        rec = _personal_artifact(ctx, "life_agents", p2.F_AGENTS)
        ctx.emit(node.id, 20, "Computing multi-round sandbox equilibrium & trajectories")
        res = p2.run_any_engine(intake, info, cancel_check=ctx.check_cancel, eval_rec=rec)
        ctx.save(pp.F_DECISION, res)
        ctx.artifacts["decision"] = res
        ctx.emit_event("decision_ready", {
            "template": "sandbox",
            "submode": res.get("submode"),
            "kpis": res.get("kpis") or {},
            "currency": (res.get("spec") or {}).get("currency", "CNY"),
            **{k: res[k] for k in ("scenarios", "repetitions") if k in res},
        })
        ctx.emit(node.id, 100,
                 f"Sandbox settled · {res.get('submode')} ({(res.get('kpis') or {}).get('rounds', 0)} rounds)")
        return

    fixed = (info.get("model") or {}).get("fixed_cash_schedule")
    ctx.emit(node.id, 10, "Calculating confirmed cash flows" if fixed else "Simulating parallel lives")
    res = p2.run_any_engine(intake, info, cancel_check=ctx.check_cancel)
    ctx.save(pp.F_DECISION, res)
    ctx.artifacts["decision"] = res
    if intake["template"] == "generic":
        ctx.emit_event("decision_ready", {
            "template": "generic", "best": res["best"], "runner_up": res.get("runner_up"),
            "options": res["options"],
            "p_best": {o: res["per_option"][o]["p_best"] for o in res["per_option"]},
            "flips": [{k: x.get(k) for k in ("param", "label", "kind", "currency", "value", "flip_at", "flip_direction")}
                      for x in (res.get("flips") or [])[:3]],
            "variants": [{"key": v.get("key"), "label": v.get("label"), "best": v.get("best")}
                         for v in res.get("variants") or []],
            "sims_total": res.get("sims_total") or res["sims"],
            "comparison": res.get("comparison"),
            "cash_overview": res.get("cash_overview"),
            **({"fixed_cash_schedule": True} if fixed else {}),
            **({"ensemble": {k: res["ensemble"][k] for k in ("n", "agree", "stable")}} if res.get("ensemble") else {}),
        })
        ctx.emit(node.id, 100, "Confirmed cash flows calculated" if fixed else
                 f"Simulated {res.get('sims_total') or res['sims']:,} lives")
        return
    h = res["headline"]
    ctx.emit_event("decision_ready", {
        "template": "repeat_attempt",
        "p_success": h["p_success_mc"], "p_success_analytic": h["p_success_analytic"],
        "runway_months": res["runway_months"], "ev_try": h["ev_try"], "ev_job": h["ev_job"],
        "stop_after": res["stop_after"], "outcome_mix": res["outcome_mix"],
        "variants": [{k: v.get(k) for k in ("key", "label", "p_success", "ev_gap", "stop_after")}
                     for v in res.get("variants") or []],
    })
    ctx.emit(node.id, 100, f"Simulated {h['sims']:,} lives · success {h['p_success_mc'] * 100:.1f}%")


def handle_decision_report(ctx: NodeContext, node: WorkflowNode) -> None:
    from .personal import pipeline as pp
    from .personal import pipeline_v2 as p2
    from .personal import report_v2 as rv

    intake = _personal_artifact(ctx, "intake", p2.F_INTAKE)
    world = _personal_artifact(ctx, "self_world", pp.F_WORLD)
    info = _personal_artifact(ctx, "assumptions", pp.F_ASSUMPTIONS)
    res = _personal_artifact(ctx, "decision", pp.F_DECISION)
    try:
        rec = _personal_artifact(ctx, "life_agents", p2.F_AGENTS)
    except RuntimeError:
        rec = None
    ctx.emit(node.id, 10, "Writing the decision report")
    rep = rv.build_any_report(ctx.requirement, intake, world, info, rec, res,
                              complete_fn=_personal_llm(3800, 0.45))
    if rec:
        ctx.save(p2.F_AGENTS, rec)            # storyline narratives added by the report
    md = rep["markdown"]
    # What a reader would see wrong (wide tables, stray **, swapped labels …).
    # Never blocks the report; logged and kept next to it for diagnosis.
    lint = []
    if intake["template"] not in ("experiment", "survey", "sandbox"):
        try:
            from .personal import report_lint as rl
            model = info.get("model") if intake["template"] == "generic" else None
            lint = rl.lint_report(md, model, intake.get("lang") or "en")
            if lint:
                logger.warning(f"{node.id} report lint: {rl.summary(lint)} — "
                               + "; ".join(f"[{i['code']}] {i['section']}: {i['msg']}" for i in lint[:6]))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"{node.id} report lint skipped: {e}")
    ctx.save("05b_report.json", {
        "outline": {"title": rep["title"], "summary": rep["summary"]},
        "markdown_content": md, "sim_kind": "personal", "template": intake["template"],
        "narrative_audit": rep["narrative_audit"], "lint": lint,
    })
    (ctx.run_dir / "05c_report.md").write_text(md, encoding="utf-8")
    ctx.report_markdown = md
    try:
        from .report_pdf import ensure_report_pdf
        ensure_report_pdf(ctx.run_dir)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node.id} report pdf pre-generation skipped: {e}")
    ctx.emit_event("report_ready", {"title": rep["title"], "summary": rep["summary"]})
    ctx.emit(node.id, 100, "Report ready")


# ─────────────────────────────────────────── Loka World 2.0 (sim_kind="v2") ──


def _v2_artifact(ctx: NodeContext, key: str, filename: str) -> Dict[str, Any]:
    if key in ctx.artifacts and ctx.artifacts[key] is not None:
        return ctx.artifacts[key]
    p = ctx.run_dir / filename
    if p.exists():
        val = json.loads(p.read_text(encoding="utf-8"))
        ctx.artifacts[key] = val
        return val
    raise RuntimeError(f"{key} missing — expected {filename} from upstream V2 node")


def _use_truth_ledger_v2() -> bool:
    """Feature gate for the 3-Stage Single-Truth-Ledger V2 engine.

    Default ON (`truth_ledger`). Set `LOKA_V2_ENGINE=legacy` to roll back
    instantly to the legacy v2_engine + verdict_extractor pipeline.
    """
    return (os.environ.get("LOKA_V2_ENGINE") or "truth_ledger").strip().lower() not in (
        "legacy", "v2_legacy", "old", "0", "false", "off",
    )


def _resolve_v2_lang(ctx: NodeContext) -> str:
    import re as _re
    if _re.search(r"[\u4e00-\u9fff]", ctx.requirement or ""):
        return "zh"
    return "en" if str(ctx.locale or "").lower().startswith("en") else "zh"


def _extract_v2_blueprint(ctx: NodeContext) -> Dict[str, Any]:
    """Assemble the structured Blueprint passed by V22 Screen 2 + slots."""
    ta = getattr(ctx, "topic_analysis", None)
    raw_bp = (ta.get("blueprint") if isinstance(ta, dict) else None)
    bp: Dict[str, Any] = dict(raw_bp) if isinstance(raw_bp, dict) else {}
    if ctx.slots and isinstance(ctx.slots, dict):
        for k in ("event", "target", "metric", "horizon", "pathB", "planA", "planB", "extraPlans", "currency", "plans"):
            if ctx.slots.get(k) and k not in bp:
                bp[k] = ctx.slots[k]
    if ctx.time_horizon and "time_horizon" not in bp:
        bp["time_horizon"] = ctx.time_horizon
    if ctx.scope and "scope" not in bp:
        bp["scope"] = ctx.scope
    return bp


def _mint_v2_project_id(ctx: NodeContext, node_id: str, summary: str = "") -> str:
    import uuid as _uuid
    if ctx.project_id:
        return ctx.project_id
    try:
        from ..models.project import ProjectManager
        _proj = ProjectManager.create_project(name=(ctx.requirement or "Loka V2")[:60])
        _proj.simulation_requirement = ctx.requirement or ""
        _txt = "\n".join(filter(None, [ctx.requirement or "", summary]))
        _proj.total_text_length = len(_txt)
        ProjectManager.save_project(_proj)
        ProjectManager.save_extracted_text(_proj.project_id, _txt or "v2")
        ctx.project_id = _proj.project_id
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node_id} ProjectManager create skipped, minting local id: {e}")
        ctx.project_id = f"proj_v2_{_uuid.uuid4().hex[:10]}"
    return ctx.project_id


def handle_v2_world_setup(ctx: NodeContext, node: WorkflowNode) -> None:
    """Stage 1 of sim_kind='v2': Truth Ledger dual-perspective research (or legacy world_spec)."""
    if _use_truth_ledger_v2():
        from . import v2_truth_ledger as tl

        lang = _resolve_v2_lang(ctx)
        scope = ctx.scope or "personal"
        bp = _extract_v2_blueprint(ctx)
        ctx.emit(
            node.id, 12,
            "正在双视角拆解问题与核算真账…" if lang == "zh" else "Running dual-perspective analysis & unit math...",
        )
        ctx.check_cancel()

        s1 = tl.run_stage1_research(
            question=ctx.requirement,
            scope=scope,
            blueprint=bp,
            doc_text=ctx.doc_text or "",
            llm_fn=tl.make_truth_llm_fn(max_tokens=6500),
            lang=lang,
            use_query_planner=True,
        )
        ctx.check_cancel()
        s1["blueprint"] = bp
        ctx.save("00_tl_stage1.json", s1)
        ctx.artifacts["tl_stage1"] = s1

        world_stub = {
            "engine": "truth_ledger",
            "question": ctx.requirement,
            "scope": scope,
            "lang": lang,
            "summary_zh": s1["proponent_memo"][:240],
            "summary_en": s1["proponent_memo"][:240],
            "web_sources": s1["sources"],
        }
        ctx.save("00_world.json", world_stub)
        ctx.artifacts["v2_world"] = world_stub
        _mint_v2_project_id(ctx, node.id, s1["proponent_memo"][:400])

        ctx.emit_event("world_built", {
            "engine": "truth_ledger",
            "summary": world_stub["summary_zh"],
            "scope": scope,
            "web_sources": len(s1["sources"]),
        })
        ctx.emit(
            node.id, 100,
            f"双视角研究完成 · {len(s1['sources'])} 条公开来源" if lang == "zh"
            else f"Dual-perspective research ready · {len(s1['sources'])} web sources",
        )
        return

    import uuid as _uuid
    from . import v2_engine

    ctx.emit(node.id, 10, "Checking public baselines and building the V2 world model...")
    ctx.check_cancel()

    # Step zero proposes countries, sometimes from invented example institutions.
    # Only explicit locations constrain public search. The full question (including
    # city names) stays in the cache key and the planner's context.
    countries = [c for c in getattr(ctx, "countries", None) or []
                 if c.casefold() in ctx.requirement.casefold()]
    world_spec = v2_engine.build_v2_world(
        question=ctx.requirement,
        scope=ctx.scope or "world",
        slots=ctx.slots or {},
        seed_label=ctx.seed_label or "",
        doc_text=ctx.doc_text,
        topic_analysis=getattr(ctx, "topic_analysis", None),
        economic_models=ctx.economic_models,
        agent_count=ctx.agent_count,
        max_rounds=ctx.max_rounds,
        time_horizon=ctx.time_horizon or "12w",
        countries=countries,
        cancel_check=ctx.check_cancel,
    )
    ctx.baseline_anchors = world_spec.get("baseline_anchors") or {}
    ctx.save("00b_baseline_anchors.json", ctx.baseline_anchors)
    ctx.save("00_world.json", world_spec)
    ctx.artifacts["v2_world"] = world_spec

    if not ctx.project_id:
        try:
            from ..models.project import ProjectManager
            _proj = ProjectManager.create_project(name=(ctx.requirement or "Loka V2")[:60])
            _proj.simulation_requirement = ctx.requirement or ""
            _txt = "\n".join(filter(None, [ctx.requirement or "", world_spec.get("summary_zh", "")]))
            _proj.total_text_length = len(_txt)
            ProjectManager.save_project(_proj)
            ProjectManager.save_extracted_text(_proj.project_id, _txt or "v2")
            ctx.project_id = _proj.project_id
        except Exception as e:  # noqa: BLE001
            logger.warning(f"{node.id} ProjectManager create skipped, minting local id: {e}")
            ctx.project_id = f"proj_v2_{_uuid.uuid4().hex[:10]}"

    ctx.emit_event("world_built", {
        "summary": world_spec.get("summary_zh", ""),
        "summary_en": world_spec.get("summary_en", ""),
        "scope": world_spec.get("scope", "world"),
        "category": world_spec.get("category", "world"),
        "due_date": world_spec.get("due_date", ""),
        "insts": world_spec.get("insts", []),
        "cohorts": world_spec.get("cohorts", []),
        "plans": world_spec.get("plans", []),
        "nodes": world_spec.get("nodes", []),
    })
    ctx.emit(
        node.id, 100,
        f"World ready · {len(world_spec.get('insts') or [])} institutions, "
        f"{len(world_spec.get('cohorts') or [])} cohorts",
    )


def handle_v2_quant_models(ctx: NodeContext, node: WorkflowNode) -> None:
    """Stage 2: Truth Ledger Synthesizer + AST math verification (or legacy quant stage)."""
    if _use_truth_ledger_v2():
        from . import v2_truth_ledger as tl

        s1 = _v2_artifact(ctx, "tl_stage1", "00_tl_stage1.json")
        lang = s1.get("lang") or _resolve_v2_lang(ctx)
        bp = s1.get("blueprint") or _extract_v2_blueprint(ctx)
        ctx.emit(
            node.id, 20,
            "正在合成单一真相账本并执行 Python 算式核验…" if lang == "zh" else "Synthesizing verified Truth Ledger & AST math checks...",
        )
        ctx.check_cancel()

        s2 = tl.run_stage2_ledger(
            stage1=s1,
            question=ctx.requirement,
            scope=ctx.scope or "personal",
            blueprint=bp,
            llm_fn=tl.make_truth_llm_fn(max_tokens=6500),
        )
        ctx.check_cancel()
        ledger = s2["ledger"]
        ctx.save("04b_truth_ledger.json", s2)
        ctx.artifacts["tl_stage2"] = s2

        verified_cnt = sum(1 for c in (ledger.get("calculations") or []) if c.get("verified"))
        quant_summary = {
            "engine": "truth_ledger",
            "models_used": ["truth_ledger", "ast_math"],
            "headline_formatted": ledger.get(f"headline_stat_{lang}") or ledger.get("headline_stat_zh", ""),
            "tone": ledger.get("tone", "blue"),
            "calculations": ledger.get("calculations") or [],
            "verified_count": verified_cnt,
            "sensitivity_axis": ledger.get(f"sensitivity_axis_{lang}"),
            "sensitivity_grid": ledger.get(f"sensitivity_{lang}") or [],
        }
        ctx.save("04b_econ_quant.json", quant_summary)
        ctx.artifacts["v2_quant"] = quant_summary

        ctx.emit_event("quant_ready", {
            "engine": "truth_ledger",
            "models_used": ["truth_ledger", "ast_math"],
            "headline_formatted": quant_summary["headline_formatted"],
            "tone": quant_summary["tone"],
            "verified_calculations": verified_cnt,
        })
        ctx.emit(
            node.id, 100,
            f"真相账本就绪 · {quant_summary['headline_formatted']}（{verified_cnt} 条算式已核验）" if lang == "zh"
            else f"Truth Ledger verified · {quant_summary['headline_formatted']} ({verified_cnt} checks)",
        )
        return

    from . import v2_engine

    world_spec = _v2_artifact(ctx, "v2_world", "00_world.json")
    ctx.emit(node.id, 15, "Checking the target metric and available inputs...")
    ctx.check_cancel()

    quant_result = v2_engine.run_v2_quant_stage(
        world_spec=world_spec,
        economic_models=ctx.economic_models,
        max_rounds=ctx.max_rounds,
    )
    if (world_spec.get("baseline_anchors") or {}).get("public"):
        from .. import v2_registry
        import uuid
        quant_result["forecast_run_id"] = uuid.uuid4().hex
        v2_registry.record(quant_result["forecast_run_id"], world_spec, quant_result)
    ctx.save("04b_econ_quant.json", quant_result)
    ctx.artifacts["v2_quant"] = quant_result

    models_str = " + ".join(m.upper() for m in (quant_result.get("models_used") or []))
    ctx.emit_event("quant_ready", {
        "metric": quant_result.get("metric"),
        "bars_numeric": quant_result.get("bars_numeric", []),
        "models_used": quant_result.get("models_used", []),
        "headline_formatted": quant_result.get("headline_formatted", ""),
        "headline_num": quant_result.get("headline_num"),
        "tone": quant_result.get("tone", "neg"),
        "sensitivity_grid": quant_result.get("sensitivity_grid", []),
        "round_trajectory": quant_result.get("round_trajectory", []),
    })
    if quant_result.get("scenario"):
        message = quant_result["scenario"]["en"]["summary"]
    elif quant_result.get("headline_formatted"):
        message = f"{models_str} · {quant_result['headline_formatted']}"
    elif quant_result.get("bars_numeric"):
        message = f"{models_str} · Separate estimates available for each group."
    else:
        message = "Insufficient inputs for a numerical estimate. Reviewing assumptions."
    ctx.emit(node.id, 100, message)


def handle_v2_agent_sim(ctx: NodeContext, node: WorkflowNode) -> None:
    """Stage 3 of sim_kind='v2': Parallel Editorial Writer + Stakeholder Roundtable (or legacy sim)."""
    if _use_truth_ledger_v2():
        from . import v2_truth_ledger as tl

        s1 = _v2_artifact(ctx, "tl_stage1", "00_tl_stage1.json")
        s2 = _v2_artifact(ctx, "tl_stage2", "04b_truth_ledger.json")
        lang = s1.get("lang") or _resolve_v2_lang(ctx)
        bp = s1.get("blueprint") or _extract_v2_blueprint(ctx)
        ctx.emit(
            node.id, 20,
            "正在并行撰写 6 章报告、独立长文与利益方圆桌辩论…" if lang == "zh"
            else "Writing 6-chapter report, editorial article & stakeholder roundtable in parallel...",
        )
        ctx.check_cancel()

        s3 = tl.run_stage3_writers(
            stage1=s1,
            ledger=s2["ledger"],
            question=ctx.requirement,
            blueprint=bp,
            llm_fn=tl.make_truth_llm_fn(max_tokens=6500),
            agent_count=ctx.agent_count,
            max_rounds=ctx.max_rounds,
        )
        ctx.check_cancel()
        ctx.save("04c_tl_stage3.json", s3)
        ctx.artifacts["tl_stage3"] = s3

        rt = s3["roundtable"]
        debates = rt.get(f"debates_{lang}") or []
        traj_stub = {
            "engine": "truth_ledger",
            "agent_count": ctx.agent_count,
            "rounds": ctx.max_rounds,
            "total_actions": len(debates),
            "overall_sentiment": rt.get("sent", [40, 25, 35]),
        }
        ctx.save("04c_v2_trajectory.json", traj_stub)
        ctx.artifacts["v2_trajectory"] = traj_stub

        ctx.emit_event("agents_done", {
            "agent_count": ctx.agent_count,
            "rounds": ctx.max_rounds,
            "total_actions": len(debates),
            "overall_sentiment": rt.get("sent", [40, 25, 35]),
        })
        ctx.emit(
            node.id, 100,
            f"长文与圆桌生成完成 · {len(debates)} 轮交锋" if lang == "zh"
            else f"Editorial & roundtable ready · {len(debates)} exchanges",
        )
        return

    from . import v2_engine

    world_spec = _v2_artifact(ctx, "v2_world", "00_world.json")
    quant_result = _v2_artifact(ctx, "v2_quant", "04b_econ_quant.json")

    def _emit_cb(event_type: str, data: Dict[str, Any]) -> None:
        if event_type == "progress":
            ctx.emit(node.id, int(data.get("pct") or 10), str(data.get("message") or ""))
        elif event_type == "round_progress":
            ctx.emit(node.id, int(data.get("pct") or 50), str(data.get("message") or ""))
            ctx.emit_event("round_progress", data)
        else:
            ctx.emit_event(event_type, data)

    trajectory = v2_engine.run_v2_agent_simulation(
        run_dir=ctx.run_dir,
        question=ctx.requirement,
        scope=ctx.scope or world_spec.get("scope") or "world",
        world_spec=world_spec,
        quant_result=quant_result,
        agent_count=ctx.agent_count,
        max_rounds=ctx.max_rounds,
        emit_cb=_emit_cb,
        cancel_check=ctx.check_cancel,
    )
    ctx.artifacts["v2_trajectory"] = trajectory
    ctx.emit_event("agents_done", {
        "agent_count": trajectory.get("agent_count", ctx.agent_count),
        "rounds": trajectory.get("rounds", ctx.max_rounds),
        "total_actions": trajectory.get("total_actions", 0),
        "overall_sentiment": trajectory.get("overall_sentiment", [33, 34, 33]),
    })
    ctx.emit(
        node.id, 100,
        f"Simulation complete · {trajectory.get('agent_count', ctx.agent_count)} agents, "
        f"{trajectory.get('total_actions', 0)} exchanges",
    )


def handle_v2_verdict_report(ctx: NodeContext, node: WorkflowNode) -> None:
    """Stage 4 of sim_kind='v2': Assemble 05f_verdict.json, 05c_report.md, 05b_report.json, and PDF."""
    if _use_truth_ledger_v2():
        from tempfile import NamedTemporaryFile
        from . import v2_truth_ledger as tl
        from . import verdict_extractor

        s1 = _v2_artifact(ctx, "tl_stage1", "00_tl_stage1.json")
        s2 = _v2_artifact(ctx, "tl_stage2", "04b_truth_ledger.json")
        s3 = _v2_artifact(ctx, "tl_stage3", "04c_tl_stage3.json")
        lang = s1.get("lang") or _resolve_v2_lang(ctx)
        ctx.emit(
            node.id, 25,
            "正在封装结构化结论、Markdown 与 PDF…" if lang == "zh" else "Finalizing verdict bundle, Markdown & PDF...",
        )
        ctx.check_cancel()

        project_id = ctx.project_id or ctx.run_dir.name
        engine_result = {
            "question": ctx.requirement,
            "scope": ctx.scope or "personal",
            "lang": lang,
            "agent_count": ctx.agent_count,
            "max_rounds": ctx.max_rounds,
            "due": s3["due"],
            "blueprint": s1.get("blueprint") or {},
            "slots": ctx.slots or {},
            "seed_label": ctx.seed_label or "",
            "research": {
                "proponent_memo": s1.get("proponent_memo", ""),
                "critic_memo": s1.get("critic_memo", ""),
                "web_sources": s1.get("sources") or [],
            },
            "ledger": s2["ledger"],
            "editorial": s3["editorial"],
            "roundtable": s3["roundtable"],
            "metrics": {
                "total_s": round(float(s1.get("stage1_s", 0)) + float(s2.get("stage2_s", 0)) + float(s3.get("stage3_s", 0)), 3),
                "stage1_s": s1.get("stage1_s", 0.0),
                "stage2_s": s2.get("stage2_s", 0.0),
                "stage3_s": s3.get("stage3_s", 0.0),
                "llm_calls": int(s1.get("llm_calls", 2)) + int(s2.get("llm_calls", 1)) + int(s3.get("llm_calls", 2)),
                "fallbacks": {
                    "stage2": bool(s2.get("stage2_fallback")),
                    "editorial": bool(s3.get("ed_fallback")),
                    "roundtable": bool(s3.get("rt_fallback")),
                },
            },
        }
        verdict = tl.truth_ledger_to_v2_verdict(engine_result, project_id=project_id)

        # Atomic write to 05f_verdict.json
        ctx.run_dir.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=ctx.run_dir, prefix=".verdict-", suffix=".tmp", delete=False) as handle:
            staged = Path(handle.name)
        try:
            staged.write_text(json.dumps(verdict, ensure_ascii=False, allow_nan=False, indent=2), encoding="utf-8")
            staged.replace(ctx.run_dir / verdict_extractor.CACHE_FILENAME)
        finally:
            staged.unlink(missing_ok=True)

        ctx.artifacts["v2_verdict"] = verdict
        ctx.emit(node.id, 70, "正在渲染报告 Markdown 与 PDF…" if lang == "zh" else "Rendering structured Markdown & PDF...")

        md_zh = verdict_extractor.render_v2_report_markdown(verdict, lang="zh")
        md_en = verdict_extractor.render_v2_report_markdown(verdict, lang="en")
        (ctx.run_dir / "05c_report.md").write_text(md_zh if lang == "zh" else md_en, encoding="utf-8")
        (ctx.run_dir / "05c_report.en.md").write_text(md_en, encoding="utf-8")
        ctx.save("05b_report.json", {
            "outline": {
                "title": verdict.get("title", ""),
                "summary": verdict.get("insight", ""),
            },
            "markdown_content": md_zh if lang == "zh" else md_en,
            "sim_kind": "v2",
            "engine": "truth_ledger",
            "content_version": 4,
            "version": 2,
            "models_used": verdict.get("models_used", ["truth_ledger", "ast_math"]),
            "video_ratio": ctx.video_ratio or "16:9",
            "sub_lang": ctx.sub_lang or "bi",
        })
        ctx.report_markdown = md_zh if lang == "zh" else md_en

        try:
            from .report_pdf import ensure_report_pdf
            ensure_report_pdf(ctx.run_dir)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"{node.id} report pdf pre-generation skipped: {e}")

        ctx.emit_event("report_ready", {
            "title": verdict.get("title", ""),
            "summary": verdict.get("insight", ""),
            "stat": verdict.get("stat", ""),
            "content_version": 4,
            "engine": "truth_ledger",
            "version": 2,
        })
        ctx.emit(node.id, 100, "推演结论与深度报告已就绪" if lang == "zh" else "Truth Ledger verdict & report ready")
        return

    from . import verdict_extractor

    world_spec = _v2_artifact(ctx, "v2_world", "00_world.json")
    quant_result = _v2_artifact(ctx, "v2_quant", "04b_econ_quant.json")
    trajectory = _v2_artifact(ctx, "v2_trajectory", "04c_v2_trajectory.json")
    actions = verdict_extractor._load_actions_from_dir(ctx.run_dir)

    ctx.emit(node.id, 15, "Writing the report and article from the same evidence...")
    ctx.check_cancel()

    project_id = ctx.project_id or ctx.run_dir.name
    verdict = verdict_extractor.generate_v2_verdict_llm(
        project_dir=ctx.run_dir,
        project_id=project_id,
        world_spec=world_spec,
        quant_result=quant_result,
        trajectory=trajectory,
        actions=actions,
        slots=ctx.slots or {},
        scope=ctx.scope or world_spec.get("scope") or "world",
    )
    ctx.check_cancel()
    if verdict.get("forecast_id"):
        from .. import v2_registry
        record = ctx.run_dir / "forecast_records" / (verdict["forecast_id"] + ".json")
        v2_registry.publish(json.loads(record.read_text(encoding="utf-8")))
    ctx.artifacts["v2_verdict"] = verdict
    ctx.emit(node.id, 75, "Rendering structured Markdown & PDF...")

    md = verdict_extractor.render_v2_report_markdown(verdict, lang="zh")
    (ctx.run_dir / "05c_report.md").write_text(md, encoding="utf-8")
    (ctx.run_dir / "05c_report.en.md").write_text(
        verdict_extractor.render_v2_report_markdown(verdict, lang="en"), encoding="utf-8"
    )
    ctx.save("05b_report.json", {
        "outline": {
            "title": verdict.get("title", ""),
            "summary": verdict.get("insight", ""),
        },
        "markdown_content": md,
        "sim_kind": "v2",
        "content_version": verdict.get("content_version", 2),
        "metric": quant_result.get("metric"),
        "version": 2,
        "models_used": verdict.get("models_used", []),
        "video_ratio": ctx.video_ratio or "16:9",
        "sub_lang": ctx.sub_lang or "bi",
    })
    ctx.report_markdown = md

    try:
        from .report_pdf import ensure_report_pdf
        ensure_report_pdf(ctx.run_dir)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{node.id} report pdf pre-generation skipped: {e}")

    ctx.emit_event("report_ready", {
        "title": verdict.get("title", ""),
        "summary": verdict.get("insight", ""),
        "stat": verdict.get("stat", ""),
        "content_version": verdict.get("content_version", 2),
        "metric": quant_result.get("metric"),
        "version": 2,
    })
    ctx.emit(node.id, 100, "Bilingual V2 verdict & report ready")


HANDLERS: Dict[str, Callable[[NodeContext, WorkflowNode], None]] = {
    "world_building":         handle_world_building,
    "stakeholder_expansion":  handle_stakeholder_expansion,
    "ontology_generation":    handle_ontology_generation,
    "graph_construction":     handle_graph_construction,
    "entity_extraction":      handle_entity_extraction,
    "profile_generation":     handle_profile_generation,
    "simulation_run":         handle_simulation_run,
    "chart_aggregation":      handle_chart_aggregation,
    "report_generation":      handle_report_generation,
    "self_world_building":    handle_self_world_building,
    "decision_assumptions":   handle_decision_assumptions,
    "life_agents":            handle_life_agents,
    "decision_engine":        handle_decision_engine,
    "decision_report":        handle_decision_report,
    "v2_world_setup":         handle_v2_world_setup,
    "v2_quant_models":        handle_v2_quant_models,
    "v2_agent_sim":           handle_v2_agent_sim,
    "v2_verdict_report":      handle_v2_verdict_report,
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
