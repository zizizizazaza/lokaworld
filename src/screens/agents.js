// Agents screen — MiroFish-style Split Layout
// Left: Full-height live knowledge graph | Right: Live workflow timeline → Simulation feed
//
// This screen absorbs the former `simulation.js` screen — peter-jim merged
// "World Build" and "Simulation" into two phases of the same sandbox view.
//
// Backend hooks grafted on top (preserved from loka's M2/M3 work):
//   el._loadProject(projectId) — fetches /api/project/<id>/data and swaps
//     the mutable agent/sim data refs + rebuilds DOM in place.

import {
  agentCategories as staticAgentCategories,
  behaviorChain as staticBehaviorChain,
  entityTypes,
  kgLogMessages as staticKgLogMessages,
} from '../data/agents.js';
import {
  simulationPosts as staticSimulationPosts,
  metricsTimeline as staticMetricsTimeline,
  metricsBaseline as staticMetricsBaseline,
} from '../data/simulation.js';
import { createAgentModal } from '../components/agent-modal.js';
import { delay } from '../utils/animation.js';
import { fetchProjectData } from '../lib/project_client.js';
import { cancelWorkflowRun, fetchRunTimeline } from '../lib/workflow_client.js';
import { showConfirmModal } from '../components/confirm_modal.js';
import { mountLiveTimeline } from '../components/live_timeline.js';
import { runKimiTimelineDemo } from '../lib/kimi_timeline_demo.js';
import { getConfig, getCurrentPlan } from '../lib/participation_state.js';
import {
  DECISION_POINTS, PARTICIPATION_MODES,
  computeCommunityLeader, computeAgentConsensus,
  planStepsToDecisionPointIds,
  PLAN_STEP_TO_DP_IDS,
} from '../data/decision_points.js';

/** Preview Kimi-style timeline without backend: `#agents?demoTimeline=1` */
function _agentsKimiDemoFromHash() {
  const h = window.location.hash || '';
  const qi = h.indexOf('?');
  if (qi < 0) return false;
  const q = new URLSearchParams(h.slice(qi + 1));
  return q.get('demoTimeline') === '1' || q.get('demo') === 'kimi';
}

// Flag: set true by loka:run-started, false by completed/failed/loadProject.
// When true, _runAnimation short-circuits the mock — the right panel
// shows a Kimi-style live timeline fed by `loka:run-event`.
let progressiveRunActive = false;
// Flag: true from loka:run-planning until the run starts/ends. Guards the
// empty-state branch of _onActivate against a timing race — _onActivate
// awaits setupKG(), so main.js can fire run-planning DURING that await; when
// _onActivate resumes it must NOT fall through to "No simulation running".
let planningActive = false;

// Right-panel history replay (RIGHT PANEL ONLY — never touches the knowledge
// graph canvas). When a completed project is loaded, _replayRightPanelHistory
// re-renders its saved report-section / workflow-step events into the right
// panel so re-entry shows the generation story instead of a blank panel. The
// graph keeps using the already-loaded customGraphData, untouched.
//   _loadedRunId       — run_id behind the currently loaded project (or null)
//   _lastReplayedProject — dedupe so we don't replay on every tab switch
//   _replayToken       — bumped on each replay start; an in-flight async
//                        replay checks it and aborts if a newer load began
let _loadedRunId = null;
let _loadedProjectId = null;
let _lastReplayedProject = null;
let _replayToken = 0;

// Live accumulator — populated by loka:run-event for the KG canvas,
// sim-feed, and legacy hidden #stat-* fields. Reset per run.
let liveAcc = null;
function resetLiveAcc() {
  liveAcc = {
    stakeholders: [],          // {name, summary}
    ontologyTypes: new Map(),  // name → {description, color}
    ontologyEdges: [],         // {from, to, label}
    agentEdges: [],            // {from, to, relation} — real interaction edges, agent uuids
    agentEdgeKeys: new Set(),  // dedup key "uuidA|uuidB" (unordered) so repeat interactions don't stack
    agentByName: new Map(),    // agent name → `agent:${id}` uuid (for round_action targets)
    agentIds: new Set(),       // dedup: backend can emit agent_spawned twice for the same
                               // profile (a second sim node re-runs the prepare backfill
                               // with a fresh in-function dedup set) — without this every
                               // agent is drawn twice (the "101 agents / 219 nodes" bug)
    agents: [],                // {id, name, type, summary}
    coreDepts: new Set(),      // confirmed decision-core unit/dept names (lowercased) → orange highlight
    world: null,               // build_world influence graph {nodes, edges} → THE knowledge graph
    agentsActualTotal: 0,
    agentsTargetTotal: 0,
    rounds: 0,
    actions: 0,
  };
}

// The confirmed decision-core hierarchy arrives as [{name, children[]}]; flatten
// every unit + sub-unit name into liveAcc.coreDepts so an agent whose
// `department` matches (case-insensitively) can be flagged as core and drawn in
// the orange accent — making "decision core vs ecosystem" visible on the graph.
function _absorbCoreStructure(structure) {
  if (!liveAcc || !Array.isArray(structure)) return;
  for (const u of structure) {
    if (u && u.name) liveAcc.coreDepts.add(String(u.name).trim().toLowerCase());
    for (const c of (u && u.children) || []) {
      if (c) liveAcc.coreDepts.add(String(c).trim().toLowerCase());
    }
  }
}

const ACTION_LABELS = {
  CREATE_POST: 'posted',
  CREATE_COMMENT: 'commented on',
  QUOTE_POST: 'quoted',
  REPOST: 'reposted',
  LIKE_POST: 'liked',
  LIKE_COMMENT: 'liked comment by',
  DISLIKE_POST: 'disliked',
  DISLIKE_COMMENT: 'disliked comment by',
  FOLLOW: 'followed',
  MUTE: 'muted',
  SEARCH_POSTS: 'searched',
  SEARCH_USER: 'searched user',
};
const ACTION_COLOR = {
  CREATE_POST: '#34D399', CREATE_COMMENT: '#34D399', QUOTE_POST: '#34D399',
  REPOST: '#60A5FA', LIKE_POST: '#60A5FA', LIKE_COMMENT: '#60A5FA',
  FOLLOW: '#A78BFA',
  DISLIKE_POST: '#F87171', DISLIKE_COMMENT: '#F87171',
  MUTE: '#94A3B8',
};

// Convert liveAcc (stakeholders / ontology types / agents) into the
// {nodes, edges} shape buildKgFromCustomGraph expects. This is what
// makes the canvas reflect REAL run state instead of the procedural
// mock — the canvas grows with each timeline event.
function _liveAccToGraphData() {
  if (!liveAcc) return { nodes: [], edges: [] };

  // When the run built a world model, THAT influence graph IS the knowledge
  // graph: the world nodes are the skeleton (institutions / groups / public /
  // transmission channels, decision core highlighted, directed influence
  // edges), and every simulated agent hangs off ITS node so the 150-agent
  // crowd clusters around the structure that drives it (skeleton + flesh).
  if (liveAcc.world && (liveAcc.world.nodes || []).length) {
    const cap = (s) => { s = String(s || ''); return s.charAt(0).toUpperCase() + s.slice(1); };
    const wnodes = liveAcc.world.nodes.map((n) => ({
      uuid: 'w:' + n.id,
      name: n.name,
      labels: n.kind === 'channel' ? ['Channel'] : [cap(n.category), cap(n.kind)],
      summary: `${n.role || ''} · 权威${n.authority} 影响力${n.influence}`,
      core: (n.authority || 0) >= 4,
      _hub: true,
    }));
    const wedges = (liveAcc.world.edges || []).map((e) => ({
      source: 'w:' + e.from,
      target: 'w:' + e.to,
      relation: e.mechanism || 'influences',
    }));
    // Attach each agent to its world node. Agents generated from the world
    // carry an exact node_id, so the graph connects by construction; we keep a
    // fuzzy name match only as a fallback for legacy agents without node_id.
    const hubIds = new Set(liveAcc.world.nodes.map((n) => 'w:' + n.id));
    const nameToHub = new Map();
    liveAcc.world.nodes.forEach((n) => nameToHub.set(String(n.name).trim().toLowerCase(), 'w:' + n.id));
    const coreHubs = new Set(liveAcc.world.nodes.filter(n => (n.authority || 0) >= 4).map(n => 'w:' + n.id));
    const findHub = (dept) => {
      const d = String(dept || '').trim().toLowerCase();
      if (!d) return null;
      if (nameToHub.has(d)) return nameToHub.get(d);
      for (const [nm, hub] of nameToHub) {
        if (nm && (nm.includes(d) || d.includes(nm))) return hub;
      }
      return null;
    };
    const anodes = [];
    const aedges = [];
    liveAcc.agents.forEach((a) => {
      const byId = a.node_id ? 'w:' + a.node_id : null;
      const hub = (byId && hubIds.has(byId)) ? byId : findHub(a.department || a.institution);
      anodes.push({
        uuid: `agent:${a.id}`,
        name: a.name,
        labels: [a.type || 'Agent', 'Agent'],
        core: hub ? coreHubs.has(hub) : false,
        summary: (a.department ? `[${a.department}] ` : '') + (a.summary || ''),
      });
      if (hub) aedges.push({ source: `agent:${a.id}`, target: hub, relation: 'belongs to' });
    });
    return { nodes: [...wnodes, ...anodes], edges: [...wedges, ...aedges] };
  }

  const TYPE_PALETTE = ['#34D399', '#60A5FA', '#FBBF24', '#F472B6',
                         '#A78BFA', '#FB7185', '#22D3EE', '#FACC15',
                         '#94A3B8', '#10B981'];

  const nodes = [];
  // Inner ring: stakeholder roles
  liveAcc.stakeholders.forEach((s, i) => {
    nodes.push({
      uuid: `role:${s.name}`,
      name: s.name,
      labels: ['Stakeholder', 'Role'],
      summary: s.summary || '',
    });
  });
  // Middle ring: ontology entity types — color cycles through palette
  const typeColor = new Map();
  let ti = 0;
  for (const [tname, t] of liveAcc.ontologyTypes) {
    const color = TYPE_PALETTE[ti % TYPE_PALETTE.length];
    typeColor.set(tname, color);
    nodes.push({
      uuid: `type:${tname}`,
      name: tname,
      labels: ['EntityType'],
      summary: (t && t.description) || '',
    });
    ti++;
  }
  // Outer ring: agents — inherit their type's color via labels. Agents whose
  // department belongs to the CONFIRMED decision core carry `core: true` so the
  // renderer can pull the cluster into the orange accent (decision core vs
  // the rest of the ecosystem).
  const hasCore = liveAcc.coreDepts && liveAcc.coreDepts.size > 0;
  liveAcc.agents.forEach((a) => {
    const isCore = hasCore && a.department
      && liveAcc.coreDepts.has(String(a.department).trim().toLowerCase());
    nodes.push({
      uuid: `agent:${a.id}`,
      name: a.name,
      labels: isCore ? [a.type || 'Agent', 'Agent', 'CoreDept'] : [a.type || 'Agent', 'Agent'],
      core: !!isCore,
      summary: (a.department ? `[${a.department}] ` : '') + (a.summary || ''),
    });
  });

  // Edges
  const edges = [];
  // ontology relation type edges (between two type nodes)
  for (const r of liveAcc.ontologyEdges) {
    if (!r.from || !r.to) continue;
    edges.push({
      source: `type:${r.from}`,
      target: `type:${r.to}`,
      relation: r.label || 'RELATES_TO',
    });
  }
  // INSTANCE_OF — connect each agent to its type node (if type seen)
  liveAcc.agents.forEach((a) => {
    if (a.type && liveAcc.ontologyTypes.has(a.type)) {
      edges.push({
        source: `agent:${a.id}`,
        target: `type:${a.type}`,
        relation: 'INSTANCE_OF',
      });
    }
  });

  // agent↔agent edges from REAL simulated interactions (round_action:
  // A follows/likes/comments on B). Stored as {from, to} agent uuids by the
  // round_action handler, which resolves target_name → uuid at event time.
  // Dedup so repeat interactions between the same pair don't stack thousands
  // of parallel edges (which would blow up the force sim and the edge count).
  const agentIds = new Set(liveAcc.agents.map(a => `agent:${a.id}`));
  const seenPair = new Set();
  const addEdge = (a, b, relation) => {
    // Shared guard: skip self-loops, unknown endpoints, and duplicate pairs
    // (so a real interaction always wins over a later affinity edge for the
    // same pair, and no pair is drawn twice).
    if (!a || !b || a === b) return false;
    if (!agentIds.has(a) || !agentIds.has(b)) return false;
    const key = a < b ? `${a}|${b}` : `${b}|${a}`;
    if (seenPair.has(key)) return false;
    seenPair.add(key);
    edges.push({ source: a, target: b, relation });
    return true;
  };

  // 1) REAL interaction edges first (round_action) — highest priority.
  for (const e of liveAcc.agentEdges) {
    if (!e || !e.from || !e.to) continue;
    addEdge(e.from, e.to, e.relation || 'interacted with');
  }

  // 2) AFFINITY edges — weave the graph into a network using REAL profile
  // attributes. Nodes are all real agents; these edges are inferred from
  // shared type / profession / country / primary interest. Simulations tend
  // to produce mostly broadcast actions (few targeted interactions), so
  // without this the graph is a hollow sphere of isolated dots. Each
  // attribute group is linked hub-and-spoke, and large groups are chunked so
  // one hub doesn't become a giant spiky star — chunks form layered clusters,
  // and an agent's membership in several groups cross-links clusters into a
  // real mesh.
  const CHUNK = 12; // members per sub-hub before starting a new chunk
  const weaveByKey = (keyFn, relation) => {
    const groups = new Map(); // attr value → [agent uuid]
    for (const a of liveAcc.agents) {
      const k = keyFn(a);
      if (!k) continue;
      const uuid = `agent:${a.id}`;
      if (!groups.has(k)) groups.set(k, []);
      groups.get(k).push(uuid);
    }
    for (const members of groups.values()) {
      if (members.length < 2) continue; // a lone member has nothing to link to
      const subHubs = [];
      for (let i = 0; i < members.length; i += CHUNK) {
        const chunk = members.slice(i, i + CHUNK);
        const hub = chunk[0];
        subHubs.push(hub);
        for (let j = 1; j < chunk.length; j++) addEdge(hub, chunk[j], relation);
      }
      // Chain sub-hubs so a big group stays one connected cluster.
      for (let i = 1; i < subHubs.length; i++) addEdge(subHubs[i - 1], subHubs[i], relation);
    }
  };

  // Department clusters first — org-angle runs group staff around their
  // ministry/department so the confirmed hierarchy is VISIBLE in the graph.
  weaveByKey(a => a.department ? `dept:${a.department}` : '', 'same department');
  weaveByKey(a => a.type && a.type !== 'Agent' ? `type:${a.type}` : '', 'same type');
  weaveByKey(a => a.profession ? `prof:${a.profession}` : '', 'same profession');
  weaveByKey(a => a.country ? `country:${a.country}` : '', 'same country');
  weaveByKey(a => (a.interests && a.interests.length) ? `topic:${a.interests[0]}` : '', 'shared interest');

  return { nodes, edges };
}

function _escHtml(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

// Lazy-mount the report streaming pane inside `#live-timeline-stream` on first
// `report_section_start` event. Adds a one-time stylesheet for the
// streaming blocks (caret blink, pulse dot, indented body).
function _ensureReportStream(el) {
  if (el.querySelector('#report-stream')) return;
  const streamHost = el.querySelector('#live-timeline-stream');
  if (!streamHost) return;
  const wrap = document.createElement('div');
  wrap.id = 'report-stream';
  // No max-height / overflow:auto here — the outer .lt-scroll already
  // owns vertical scroll. Adding an inner scroller produced two visible
  // scrollbars stacked side-by-side and forced the user to scroll twice
  // (outer → inner) to read a streaming report section.
  wrap.style.cssText = [
    'margin-top:14px',
    'padding:12px 14px 14px',
    'background:rgba(15,23,42,0.65)',
    'border:1px solid rgba(96,165,250,0.18)',
    'border-radius:8px',
    'font-size:11px',
    'line-height:1.7',
    'color:#cbd5e1',
  ].join(';');
  streamHost.appendChild(wrap);
  // Inject stylesheet once
  if (!document.getElementById('report-stream-styles')) {
    const s = document.createElement('style');
    s.id = 'report-stream-styles';
    s.textContent = `
      .report-stream-block {
        margin: 8px 0 14px;
        padding: 8px 0;
        border-bottom: 1px dashed rgba(148,163,184,0.18);
      }
      .report-stream-block:last-child { border-bottom: none; }
      .report-stream-block__head {
        display: flex; align-items: center; gap: 8px;
        font-family: 'Inter Tight', sans-serif;
        font-size: 12px; font-weight: 600;
        color: #93c5fd; margin-bottom: 6px;
      }
      .report-stream-block__pulse {
        width: 7px; height: 7px; border-radius: 50%;
        background: #60a5fa;
        box-shadow: 0 0 6px #60a5fa;
        animation: reportStreamPulse 1.2s infinite;
      }
      .report-stream-block.is-active .report-stream-block__title { color: #fff; }
      .report-stream-block:not(.is-active) .report-stream-block__pulse {
        background: #34d399; box-shadow: none; animation: none;
      }
      .report-stream-block__caret {
        margin-left: 4px; color: #93c5fd;
        animation: reportStreamCaret 0.8s infinite;
      }
      .report-stream-block__body {
        white-space: pre-wrap;
        word-break: break-word;
        color: #cbd5e1;
        font-family: 'Source Serif 4', Georgia, serif;
        font-size: 12.5px; line-height: 1.7;
      }
      @keyframes reportStreamPulse {
        0%,100% { opacity: 1; transform: scale(1); }
        50%     { opacity: 0.4; transform: scale(0.7); }
      }
      @keyframes reportStreamCaret {
        0%,100% { opacity: 1; } 50% { opacity: 0; }
      }
    `;
    document.head.appendChild(s);
  }
}

// Re-render the bottom-left KG legend so it only shows entity types
// present on the canvas right now. The static template lists 5 default
// types; once a real project (or live run) populates the canvas we
// replace the legend with the actual type set so users don't see 17
// entries for a graph that only has 4.
function _renderLegend(el, presentTypes) {
  const legend = el.querySelector('#kg-legend');
  if (!legend) return;
  // Filter to types we have a color for (skip generic 'Agent', 'Stakeholder'
  // when we have something more specific). Order: known DARK_ENTITY_COLORS
  // keys first (in their definition order), then any unrecognized types
  // in alphabetical order.
  const known = Object.keys(DARK_ENTITY_COLORS);
  const present = new Set(presentTypes || []);
  // Drop generic catch-all labels if there's at least one specific type
  const hasSpecific = [...present].some(t => !['Entity', 'Agent', 'Stakeholder', 'Role', 'Node'].includes(t));
  if (hasSpecific) {
    ['Entity', 'Agent', 'Stakeholder', 'Role', 'Node'].forEach(g => present.delete(g));
  }
  const ordered = [];
  for (const t of known) if (present.has(t)) ordered.push(t);
  for (const t of [...present].sort()) {
    if (!ordered.includes(t)) ordered.push(t);
  }
  if (!ordered.length) {
    // Hide legend entirely when nothing is on canvas
    legend.style.display = 'none';
    return;
  }
  legend.style.display = '';
  legend.innerHTML = ordered.map(t => {
    const c = DARK_ENTITY_COLORS[t] || _hashColor(t);
    return `
      <span class="sandbox-legend-item">
        <span class="sandbox-legend-dot" style="background:${c}; color:${c};"></span>${t}
      </span>
    `;
  }).join('');
}

function _appendSimFeedAction(feedEl, action) {
  if (!feedEl) return;
  const init = feedEl.querySelector('.sim-feed__init');
  if (init) init.remove();
  const verb = ACTION_LABELS[action.action_type] || action.action_type || 'acted';
  const verbColor = ACTION_COLOR[action.action_type] || '#FBBF24';
  const escapeHtml = (s) => String(s || '')
    .replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const target = action.target_name
    ? ` <span style="color:#cbd5e1;">▸</span> <span style="color:#93c5fd;">${escapeHtml(action.target_name)}</span>`
    : '';
  const contentHtml = action.content
    ? `<div style="margin:6px 0 0 0; padding:8px 10px;
                   border-left:2px solid ${verbColor};
                   background:rgba(148,163,184,0.05);
                   border-radius:0 6px 6px 0;
                   color:#cbd5e1; font-size:12px; line-height:1.5;
                   font-style: italic;">${escapeHtml(action.content)}</div>` : '';
  const card = document.createElement('div');
  card.style.cssText = `
    padding:10px 12px;
    border-bottom:1px solid rgba(148,163,184,0.08);
    opacity:0; transform: translateY(4px);
    transition: opacity .3s ease, transform .3s ease;
  `;
  card.innerHTML = `
    <div style="display:flex; gap:8px; align-items:center; font-size:12px;">
      <span style="color:#e2e8f0; font-weight:600; max-width:140px;
                   overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">
        ${escapeHtml(action.agent_name || ('agent#' + action.agent_id))}
      </span>
      <span style="color:${verbColor}; font-size:11px;">${verb}</span>
      ${target}
      <span style="margin-left:auto; color:#64748b;
                   font-family:'JetBrains Mono', ui-monospace, monospace;
                   font-size:10px;">R${action.round != null ? action.round : '?'}</span>
    </div>
    ${contentHtml}
  `;
  feedEl.appendChild(card);
  requestAnimationFrame(() => {
    card.style.opacity = '1';
    card.style.transform = 'translateY(0)';
  });
  while (feedEl.children.length > 80) feedEl.removeChild(feedEl.firstChild);
  feedEl.scrollTop = feedEl.scrollHeight;
}

// Wipe the right-side sim-feed + legacy stats before a new live run.
function _resetRightPanelToLive(el) {
  const wipeEl = (sel, html) => {
    const e = el.querySelector(sel);
    if (e) e.innerHTML = html;
  };
  wipeEl('#sim-feed', `
    <div class="sim-feed__init">
      <div class="sim-feed__init-dot"></div>
      <span>Simulation will begin once agents are ready…</span>
    </div>
  `);
  ['#stat-nodes', '#stat-edges', '#stat-agents'].forEach(s => {
    const e = el.querySelector(s);
    if (e) e.textContent = '0';
  });
  ['#kg-node-count', '#kg-edge-count', '#kg-agent-count'].forEach(s => {
    const e = el.querySelector(s);
    if (e) e.textContent = '0';
  });
  const acc = el.querySelector('#stat-accuracy');
  if (acc) acc.textContent = '—';
  if (!progressiveRunActive) {
    const progFill = el.querySelector('#sim-progress-fill');
    const progLbl  = el.querySelector('#sim-progress-label');
    const progPct  = el.querySelector('#sim-progress-pct');
    if (progFill) progFill.style.width = '0%';
    if (progLbl)  progLbl.textContent  = 'Build progress';
    if (progPct)  progPct.textContent  = '0%';
  }
}

// Mutable refs — _loadProject swaps these to the real backend payload.
let agentCategories = staticAgentCategories;
let behaviorChain = staticBehaviorChain;
let kgLogMessages = staticKgLogMessages;
let simulationPosts = staticSimulationPosts;
let metricsTimeline = staticMetricsTimeline;
let metricsBaseline = staticMetricsBaseline;
// When a real project is loaded, this holds the raw Zep graph (nodes/edges)
// so the KG canvas can render user data instead of the procedural mock.
let customGraphData = null;

// Real node/edge/agent counts captured by _loadProject. Kept at module scope
// so _runAnimation's "Project loaded" narrative can use reliable numbers even
// when customGraphData was nulled out (timeline-replay path) or the header
// pills haven't been repainted yet on a re-entry. null until a project loads.
let _loadedCounts = null;

// Amplified agents carry a technical suffix "_<segment-tag>_<variant>" on their
// name (e.g. "RetailAndTransportCompany #1_local_0", "…#2_regional-MY_1") — the
// tag/variant come from oasis_profile_generator's demographic amplification.
// It's meaningless jargon to end users, so strip it for DISPLAY only. The
// underlying node id / raw name are untouched (they may be used as identifiers).
// Pattern: an underscore, then a segment tag (letters + optional "-XX" region
// code), then "_", then the numeric variant, at the END of the string.
export function prettifyAgentName(name) {
  if (!name) return name;
  return String(name).replace(/_[a-zA-Z]+(?:-[A-Za-z]{2,})?_\d+$/, '').trim();
}

/**
 * Convert a raw Zep graph_data payload into the shape the KG canvas loop
 * expects. Edges use the new {from, to, label} format. Positions are seeded
 * by hashing node names so layout is stable across reloads.
 */
function buildKgFromCustomGraph(graph, w, h, opts = {}) {
  const rawNodes = graph?.nodes || [];
  const rawEdges = graph?.edges || [];
  if (!rawNodes.length) return null;
  const maxNodes = Math.min(4000, Math.max(50, opts.maxNodes ?? 200));

  // The synthesized graph (lite path, no Zep) writes nodes with `id`,
  // not `uuid`, and labels degenerate to ['Agent', 'Entity']. The
  // helpers below recover specific type info from the node `name`
  // (e.g. "MediaOutlet #3" → "MediaOutlet") so colors aren't all green.
  const GENERIC_LABELS = new Set(['Agent', 'Entity', 'Node', 'Stakeholder']);
  const KNOWN_TYPES = [
    'MediaOutlet', 'GovernmentAgency', 'TransportOperator',
    'FinancialInstitution', 'HospitalityBusiness', 'HospitalityAsset', 'ConstructionCompany',
    'SocialMediaInfluencer', 'TravelPlatform', 'Organization', 'Person',
    'Company', 'GovAgency', 'Venue', 'Sector', 'Event', 'Policy', 'Asset',
  ];
  function deriveTypeFromName(name) {
    if (!name) return null;
    // Stub-path naming: "<Type> #<N>"
    if (name.includes(' #')) {
      const head = name.split(' #', 1)[0].trim();
      if (head) return head;
    }
    // Substring match against known types for non-stub names
    for (const t of KNOWN_TYPES) {
      if (name.includes(t)) return t;
    }
    return null;
  }
  function nodeId(n) {
    return n.uuid || n.id;
  }

  const pickColor = (node) => {
    const labels = node.labels || node.label_list || [];
    // Prefer specific (non-generic) labels first
    for (const l of labels) {
      if (GENERIC_LABELS.has(l)) continue;
      if (DARK_ENTITY_COLORS[l]) return DARK_ENTITY_COLORS[l];
      if (entityTypes && entityTypes[l]) return entityTypes[l];
    }
    // Recover from node name when labels are all generic
    const derived = deriveTypeFromName(node.name);
    if (derived) {
      if (DARK_ENTITY_COLORS[derived]) return DARK_ENTITY_COLORS[derived];
      if (entityTypes && entityTypes[derived]) return entityTypes[derived];
    }
    // Last resort: any label match (including generic 'Entity' = green)
    for (const l of labels) {
      if (DARK_ENTITY_COLORS[l]) return DARK_ENTITY_COLORS[l];
    }
    // Hash-based color so unknown but consistent types get a stable hue,
    // not a sea of identical grey nodes. Use the first non-generic label
    // (or the node name) as the seed so the same type keeps the same hue.
    const seed = labels.find(l => !GENERIC_LABELS.has(l)) || derived || node.name || '';
    return seed ? _hashColor(seed) : '#A6ADC8';
  };

  const hashSeed = (s) => {
    let h = 0;
    for (let i = 0; i < String(s).length; i++) {
      h = ((h << 5) - h + String(s).charCodeAt(i)) | 0;
    }
    return Math.abs(h);
  };
  const seeded = (s, salt = 0) => {
    const h = hashSeed(String(s) + ':' + salt);
    return (h % 10000) / 10000;
  };

  const degree = new Map();
  for (const e of rawEdges) {
    const s = e.source_uuid || e.source || e.from;
    const t = e.target_uuid || e.target || e.to;
    if (s) degree.set(s, (degree.get(s) || 0) + 1);
    if (t) degree.set(t, (degree.get(t) || 0) + 1);
  }
  const sortedNodes = [...rawNodes].sort((a, b) => {
    const da = degree.get(nodeId(a)) || 0;
    const db = degree.get(nodeId(b)) || 0;
    return db - da;
  });
  const kept = sortedNodes.slice(0, maxNodes);
  const keptIds = new Set(kept.map(n => nodeId(n)));

  const nodes = kept.map((n, i) => {
    const nid = nodeId(n);
    const deg = degree.get(nid) || 0;
    const isCore = i < 10;
    const size = isCore ? 18 - i * 0.6 : Math.max(4, Math.min(10, 4 + deg * 0.7));
    let x, y;
    if (isCore) {
      const angle = (i / 10) * Math.PI * 2;
      x = w * 0.5 + Math.cos(angle) * w * 0.18;
      y = h * 0.5 + Math.sin(angle) * h * 0.22;
    } else {
      const angle = seeded(nid, 1) * Math.PI * 2;
      const r = 0.25 + seeded(nid, 2) * 0.35;
      x = w * 0.5 + Math.cos(angle) * w * r;
      y = h * 0.5 + Math.sin(angle) * h * r;
    }
    // Compute the human-readable type once for both color and tooltip use
    const labels = n.labels || n.label_list || [];
    const specificLabel = labels.find(l => !GENERIC_LABELS.has(l));
    const typeLabel = specificLabel || deriveTypeFromName(n.name) || labels[0] || 'Entity';
    return {
      id: nid,
      // Keep the "#N" instance suffix (so instances stay distinguishable) but
      // strip the technical "_local_0" amplification jargon via
      // prettifyAgentName. Display-length truncation happens at render time
      // (kg-3d.js SpriteText caps at 26 chars); this only cleans the value.
      label: prettifyAgentName(n.name || 'Unknown'),
      size,
      color: pickColor(n),
      type: typeLabel,
      x: Math.max(14, Math.min(w - 14, x)),
      y: Math.max(14, Math.min(h - 14, y)),
      vx: 0, vy: 0,
      summary: n.summary || '',
      realEntity: true,
      // Confirmed decision-core member — renderer paints it in the orange
      // accent so the core cluster stands out from the ecosystem.
      core: !!(n.core || (n.labels || []).includes('CoreDept')),
    };
  });

  const edges = [];
  for (const e of rawEdges) {
    const s = e.source_uuid || e.source || e.from;
    const t = e.target_uuid || e.target || e.to;
    if (keptIds.has(s) && keptIds.has(t)) {
      edges.push({ from: s, to: t, label: e.relation || e.label || 'related to' });
    }
  }

  return { nodes, edges };
}

// ─── Node color palette (dark-theme optimized) ───────────────────────────
// Catppuccin Mocha — pastel-on-dark palette, perceptually balanced.
// Mirrors src/screens/kg-3d.js ENTITY_COLORS so the legend, the procedural
// mock and the real Zep render all agree on hue. Includes both short
// keys (Company / GovAgency) and the longer specific names the LLM
// often emits (FinancialInstitution / GovernmentAgency / etc) so we
// don't fall through to grey for common entity types.
const DARK_ENTITY_COLORS = {
  Person:               '#F38BA8', // pink
  Company:              '#89B4FA', // blue
  Entity:               '#A6E3A1', // green
  GovAgency:            '#CBA6F7', // mauve
  GovernmentAgency:     '#CBA6F7',
  MediaOutlet:          '#F9E2AF', // yellow
  FinancialInstitution: '#94E2D5', // teal
  TransportOperator:    '#74C7EC', // sapphire
  HospitalityBusiness:  '#FAB387', // peach
  HospitalityAsset:     '#FAB387',
  HospitalityBrand:     '#FAB387',
  LocalFan:             '#FACC15',
  Tourist:              '#FB923C',
  ConstructionCompany:  '#F2CDCD', // flamingo
  SocialMediaInfluencer:'#B4BEFE', // lavender
  TravelPlatform:       '#80E2D9', // cyan-ish
  Organization:         '#A6ADC8', // subtle blue-grey
  IndustryAnalyst:      '#FAB387',
  CorporateExecutive:   '#89B4FA',
  Stakeholder:          '#F38BA8', // treat raw stakeholders as people
  Role:                 '#F38BA8',
  // world_builder influence-graph node types (kind + category)
  Channel:              '#94A3B8', // transmission variable (汇率/美元指数…) — muted grey
  Government:           '#CBA6F7',
  Financial:            '#94E2D5',
  Market:               '#FAB387',
  International:        '#89B4FA',
  Media:                '#F9E2AF',
  Academic:             '#B4BEFE',
  Public:               '#F38BA8',
  Institution:          '#89B4FA',
  Group:                '#A6E3A1',
};

// Stable hash → color for any entity type not in the explicit map.
// Prevents the "everything that doesn't match falls to grey" effect
// while still keeping known types on their canonical colors.
const _PALETTE_FALLBACK = [
  '#F38BA8', '#89B4FA', '#A6E3A1', '#CBA6F7', '#F9E2AF',
  '#94E2D5', '#74C7EC', '#FAB387', '#F2CDCD', '#B4BEFE',
];
function _hashColor(s) {
  let h = 0;
  for (let i = 0; i < String(s).length; i++) {
    h = ((h << 5) - h + String(s).charCodeAt(i)) | 0;
  }
  return _PALETTE_FALLBACK[Math.abs(h) % _PALETTE_FALLBACK.length];
}

export function generateDenseKG(w, h) {
  const coreNodes = [
    { id: 'ts',       label: 'Taylor Swift',    size: 20, color: '#F87171', type: 'Person',      fx: 0.50, fy: 0.32 },
    { id: 'sg',       label: 'Singapore',        size: 18, color: '#34D399', type: 'Entity',      fx: 0.32, fy: 0.50 },
    { id: 'venue',    label: 'Nat. Stadium',     size: 14, color: '#34D399', type: 'Entity',      fx: 0.58, fy: 0.48 },
    { id: 'stb',      label: 'STB',              size: 12, color: '#A78BFA', type: 'GovAgency',   fx: 0.22, fy: 0.33 },
    { id: 'mti',      label: 'Min. Trade',       size: 11, color: '#A78BFA', type: 'GovAgency',   fx: 0.13, fy: 0.22 },
    { id: 'airlines', label: 'Singapore Air',    size: 13, color: '#60A5FA', type: 'Company',     fx: 0.72, fy: 0.50 },
    { id: 'mbs',      label: 'MBS Hotel',        size: 11, color: '#60A5FA', type: 'Company',     fx: 0.30, fy: 0.70 },
    { id: 'grab',     label: 'Grab',             size: 10, color: '#60A5FA', type: 'Company',     fx: 0.14, fy: 0.62 },
    { id: 'dbs',      label: 'DBS Bank',         size: 10, color: '#60A5FA', type: 'Company',     fx: 0.78, fy: 0.70 },
    { id: 'bloomberg',label: 'Bloomberg',        size: 10, color: '#FBBF24', type: 'MediaOutlet', fx: 0.84, fy: 0.26 },
    { id: 'changi',   label: 'Changi Airport',   size: 12, color: '#34D399', type: 'Entity',      fx: 0.68, fy: 0.33 },
    { id: 'fans',     label: 'Swifties / Fans',  size: 15, color: '#F87171', type: 'Person',      fx: 0.50, fy: 0.72 },
  ];

  // ── Semantically accurate core relationship edges ────────────────────────
  const coreEdges = [
    { from: 'ts',       to: 'venue',     label: 'performed at'        },
    { from: 'ts',       to: 'stb',       label: 'received S$3M grant' },
    { from: 'ts',       to: 'bloomberg', label: 'covered by'          },
    { from: 'ts',       to: 'changi',    label: 'arrived via'         },
    { from: 'ts',       to: 'fans',      label: 'performed for'       },
    { from: 'fans',     to: 'venue',     label: 'attended concerts'   },
    { from: 'fans',     to: 'mbs',       label: 'stayed at'           },
    { from: 'fans',     to: 'grab',      label: 'used for transport'  },
    { from: 'fans',     to: 'sg',        label: 'visited'             },
    { from: 'fans',     to: 'airlines',  label: 'flew in via'         },
    { from: 'venue',    to: 'sg',        label: 'located in'          },
    { from: 'venue',    to: 'stb',       label: 'co-funded by'        },
    { from: 'stb',      to: 'mti',       label: 'reports to'          },
    { from: 'stb',      to: 'sg',        label: 'promotes tourism'    },
    { from: 'stb',      to: 'bloomberg', label: 'press briefed'       },
    { from: 'airlines', to: 'changi',    label: 'hub at'              },
    { from: 'airlines', to: 'fans',      label: 'chartered flights'   },
    { from: 'mbs',      to: 'sg',        label: 'located in'          },
    { from: 'grab',     to: 'sg',        label: 'operates in'         },
    { from: 'dbs',      to: 'mbs',       label: 'banking partner'     },
    { from: 'dbs',      to: 'sg',        label: 'headquartered in'    },
    { from: 'changi',   to: 'sg',        label: 'gateway to'          },
    { from: 'bloomberg',to: 'sg',        label: 'reported on impact'  },
  ];

  // Mock-graph types are gated by `namesByType` below — DARK_ENTITY_COLORS
  // grew to 17 keys for the real-run color palette, but the demo only has
  // names prepared for the original 5 (Person/Company/Entity/GovAgency/
  // MediaOutlet). Restrict here so `namesByType[type].length` doesn't
  // crash on the new keys.
  const types  = ['Person', 'Company', 'Entity', 'GovAgency', 'MediaOutlet'];
  const colors = types.map(t => DARK_ENTITY_COLORS[t]);
  const clusterCenters = [
    { x:0.50, y:0.35 }, { x:0.25, y:0.55 }, { x:0.70, y:0.50 },
    { x:0.40, y:0.70 }, { x:0.15, y:0.40 }, { x:0.80, y:0.35 },
    { x:0.60, y:0.25 }, { x:0.35, y:0.85 }, { x:0.85, y:0.65 },
  ];

  // Real-sounding Singapore names per entity type
  const namesByType = {
    Person: [
      'Sarah Chen','Ahmad Ismail','Rachel Lim','Priya Sharma','David Park',
      'Jessica Wong','Tom Garcia','Mei Ling Yap','Ravi Kumar','Emily Johnson',
      'James Lee','Nurul Ain','Kevin Tan','Chloe Wang','Boon Huat Ong',
      'Siti Rahimah','Marcus Ho','Yukiko Tanaka','Liu Yang','Harish Nair',
      'Fiona Goh','Alicia Teo','Benedict Chua','Naomi Patel','Ethan Ng',
      'Suvarna Menon','Darren Lau','Karen Jiang','Vijay Balaji','Zoe Kwan',
      'Michelle Tan','Ryan Seah','Ananya Gupta','Benjamin Yeo','Wei Xin Lu',
    ],
    Company: [
      'Raffles Hotel','Pan Pacific SG','W Singapore','Mandarin Oriental',
      'Fairmont Singapore','Conrad Centennial','Four Seasons SG','Capella SG',
      'InterContinental SG','Grand Hyatt SG','Regent Singapore','Sofitel SG',
      'SIA Group','Grab Holdings','Sea Limited','Singtel','CapitaLand',
      'Genting SG','RWS Attractions','Gardens by the Bay','Universal Studios SG',
      'Klook SG','Trip.com Group','Shopee SG','Lazada SG','DFS Singapore',
      'Takashimaya SG','ION Orchard','Paragon Mall','VivoCity SG',
      'Odette Restaurant','Cut by Wolfgang Puck','Waku Ghin','PS.Cafe',
      'Burnt Ends SG','Candlenut','JAAN by Kirk Westaway','Tippling Club',
    ],
    Entity: [
      'National Stadium','Singapore Sports Hub','Marina Bay Sands Arena',
      'Suntec Convention Ctr','Esplanade Theatre','Gardens by the Bay',
      'Jewel Changi','Clarke Quay','Boat Quay','Sentosa Island',
      'Fort Canning Park','East Coast Park','Orchard Road','Marina Bay',
      'Bugis Street','Little India','Chinatown','Kampong Glam','Dempsey Hill',
      'One-North','Jurong Lake District','Punggol Digital District',
      'Tanjong Pagar','Raffles Place','Shenton Way','Paya Lebar Quarter',
      'Mapletree Business City','Alexandra Technopark','Science Park',
    ],
    GovAgency: [
      'STB','Ministry of Finance','Ministry of Culture',
      'Urban Redevelopment Auth','National Heritage Board','NEA Singapore',
      'Land Transport Auth','Immigration & Checkpoints',
      'Economic Development Bd','Infocomm Media Dev Auth','Enterprise SG',
      'Monetary Authority SG','Council for Estate Agencies','HDB Singapore',
      'SingHealth','NParks Singapore','CAAS Singapore',
    ],
    MediaOutlet: [
      'Bloomberg APAC','Reuters Singapore','CNA','Straits Times',
      'Business Times SG','The Edge Singapore','Nikkei Asia','Tech in Asia',
      'KrAsia','DealStreetAsia','Forbes Asia','FT Asia','WSJ Asia',
      'South China Morning Post','Jakarta Post','The Star Malaysia',
      'Vietnam Investment Review','Philippine Daily Inquirer','Bangkok Post',
    ],
  };

  // Relationship label: { coreNodeId → { satelliteType → edgeLabel } }
  const satelliteRelLabel = {
    ts:        { Person: 'fan of',          Company: 'merchandise partner', MediaOutlet: 'covered tour',    GovAgency: 'regulatory body',  Entity: 'tour stop' },
    sg:        { Person: 'resident of',     Company: 'operates in',         GovAgency: 'authority of',     Entity: 'district of',         MediaOutlet: 'reports on' },
    venue:     { Person: 'attended concert',Company: 'vendor at',           Entity: 'adjacent to',         GovAgency: 'regulated by',     MediaOutlet: 'reported at' },
    stb:       { Company: 'awarded grant',  GovAgency: 'coordinates with',  MediaOutlet: 'press briefed',  Person: 'consulted with',      Entity: 'promoted' },
    mti:       { GovAgency: 'supervised by',Company: 'policy target',       Person: 'civil servant of',    Entity: 'governs',             MediaOutlet: 'cited' },
    airlines:  { Person: 'flew as pax',     Company: 'codeshare with',      Entity: 'serves route to',     GovAgency: 'licensed by',      MediaOutlet: 'reported on' },
    mbs:       { Person: 'guest at',        Company: 'tenant of',           Entity: 'adjacent to',         GovAgency: 'licensed by',      MediaOutlet: 'featured' },
    grab:      { Person: 'customer of',     Company: 'partner of',          Entity: 'service area',        GovAgency: 'regulated by',     MediaOutlet: 'reported on' },
    dbs:       { Company: 'client of',      Person: 'account holder at',    Entity: 'sponsors',            GovAgency: 'regulated by',     MediaOutlet: 'reported on' },
    bloomberg: { Person: 'source for',      Company: 'covered by',          MediaOutlet: 'cited by',       GovAgency: 'quoted in',        Entity: 'reported on' },
    changi:    { Person: 'transited at',    Company: 'tenant at',           Entity: 'connects to',         GovAgency: 'managed by',       MediaOutlet: 'reported on' },
    fans:      { Person: 'fellow fan',      Company: 'spent at',            MediaOutlet: 'documented by',  Entity: 'visited',             GovAgency: 'facilitated by' },
  };

  const nodes = coreNodes.map(n => ({ ...n, x: n.fx * w, y: n.fy * h, vx: 0, vy: 0 }));

  // Demo graph size: was 1000 satellite nodes, which made the canvas
  // visibly lag on lower-end laptops and produced misleading stats
  // ("1012 nodes / 1236 edges") that don't match any real run config.
  // 300 still looks dense without tanking framerate.
  for (let i = 0; i < 300; i++) {
    const cluster = clusterCenters[i % clusterCenters.length];
    const typeIdx = i % types.length;
    const type    = types[typeIdx];
    const spread  = 0.12 + Math.random() * 0.08;
    const angle   = Math.random() * Math.PI * 2;
    const dist    = Math.random() * spread;
    const bx = Math.max(10, Math.min(w - 10, (cluster.x + Math.cos(angle) * dist) * w));
    const by = Math.max(10, Math.min(h - 10, (cluster.y + Math.sin(angle) * dist) * h));

    const pool  = namesByType[type];
    const label = pool[i % pool.length];

    nodes.push({
      id: `n${i}`,
      label,
      size:  1.5 + Math.random() * 2.5,
      color: colors[typeIdx],
      type,
      x: bx, y: by,
      baseX: bx, baseY: by,
      driftAmp:   4 + Math.random() * 10,
      driftFreqX: 0.18 + Math.random() * 0.28,
      driftFreqY: 0.14 + Math.random() * 0.22,
      driftPhaseX: Math.random() * Math.PI * 2,
      driftPhaseY: Math.random() * Math.PI * 2,
      vx: 0, vy: 0,
    });
  }

  // Start with the semantically accurate core edges
  const edges = [...coreEdges];

  // Satellite nodes — each connects to its nearest core node with a meaningful label
  for (let i = coreNodes.length; i < nodes.length; i++) {
    const n = nodes[i];
    let minDist = Infinity, nearestCore = 0;
    for (let j = 0; j < coreNodes.length; j++) {
      const dx = n.x - nodes[j].x, dy = n.y - nodes[j].y;
      const d = dx * dx + dy * dy;
      if (d < minDist) { minDist = d; nearestCore = j; }
    }
    const coreId  = nodes[nearestCore].id;
    const relMap  = satelliteRelLabel[coreId] || {};
    const edgeLbl = relMap[n.type] || 'related to';
    edges.push({ from: coreId, to: n.id, label: edgeLbl });

    // Optional extra peer-to-peer connections within proximity
    const conns = 1 + Math.floor(Math.random() * 2);
    for (let c = 0; c < conns; c++) {
      const j = coreNodes.length + Math.floor(Math.random() * (nodes.length - coreNodes.length));
      if (j !== i) {
        const dx = n.x - nodes[j].x, dy = n.y - nodes[j].y;
        if (dx * dx + dy * dy < (w * 0.15) ** 2) {
          edges.push({ from: n.id, to: nodes[j].id, label: 'connected to' });
        }
      }
    }
  }

  return { nodes, edges, coreEdges };
}

// ─── Main screen creator ─────────────────────────────────────────────────
export function createAgents(onComplete) {
  const el = document.createElement('div');
  el.className = 'screen sandbox-screen sim-v3';
  el.id = 'screen-agents';

  const totalAgents = agentCategories.reduce((sum, c) => sum + c.count, 0);
  const modal = createAgentModal();

  el.innerHTML = `
    <!-- LEFT: Knowledge Graph (canvas + chrome unchanged) -->
    <div class="sandbox-left" id="sandbox-left">
      <div class="sandbox-kg-wrap" id="kg-wrap">
        <canvas id="kg-canvas"></canvas>

        <!-- Empty state: shown when no run is active, no project is
             loaded, and no demo flag is set. Hidden by default; the
             entry-point logic (in _runAnimation) flips its visibility
             based on the same priority chain produceData() uses. -->
        <div id="sim-empty" style="display:none; position:absolute;
             inset:0; background:rgba(10,10,12,0.92);
             z-index:30;
             padding:64px 48px;
             flex-direction:column; align-items:center; justify-content:center;
             text-align:center;
             font-family:'Inter Tight',system-ui,sans-serif;">
          <div aria-hidden="true" style="
               width:72px; height:72px; border-radius:50%;
               background:rgba(251,124,77,0.10);
               display:grid; place-items:center;
               margin-bottom:24px;">
            <svg width="32" height="32" viewBox="0 0 24 24" fill="none"
                 stroke="#fb7c4d" stroke-width="1.5"
                 stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="10"/>
              <polyline points="12 6 12 12 16 14"/>
            </svg>
          </div>
          <h2 style="font-family:'Source Serif 4',Georgia,serif;
                     font-weight:400; font-size:28px; line-height:1.2;
                     letter-spacing:-0.02em; color:#e8e9ec;
                     margin:0 0 12px;">
            No simulation running.
          </h2>
          <p style="margin:0 0 28px; color:rgba(232,233,236,0.55);
                    font-size:15px; line-height:1.55; max-width:440px;">
            Start a new analysis from your
            <strong style="color:#e8e9ec; font-weight:500;">Scenario</strong>
            page, or jump back to your
            <strong style="color:#e8e9ec; font-weight:500;">Workbench</strong>
            to re-attach to a run that's already in progress.
          </p>
          <div style="display:flex; gap:12px; flex-wrap:wrap; justify-content:center;">
            <button type="button" id="btn-sim-empty-new"
                    style="display:inline-flex; align-items:center; gap:8px;
                           padding:10px 18px; border-radius:999px;
                           background:#fb7c4d; color:#fff; border:none;
                           font-family:inherit; font-size:14px;
                           font-weight:500; cursor:pointer;">
              + Start a new analysis
            </button>
            <button type="button" id="btn-sim-empty-wb"
                    style="display:inline-flex; align-items:center; gap:8px;
                           padding:10px 18px; border-radius:999px;
                           background:transparent; color:#e8e9ec;
                           border:1px solid rgba(232,233,236,0.22);
                           font-family:inherit; font-size:14px;
                           font-weight:500; cursor:pointer;">
              Go to Workbench →
            </button>
          </div>
        </div>

        <!-- Header (top-left) -->
        <div class="sandbox-kg-header">
          <div class="sandbox-kg-title">
            <span class="sandbox-kg-dot"></span>
            Knowledge Graph
          </div>
          <div class="sim-kg__phase" id="sim-kg-phase">Building world model<span style="opacity:0.5">…</span></div>
          <div class="sandbox-kg-controls">
            <button class="sandbox-ctrl-btn" id="kg-refresh-btn" title="Refresh Layout" style="display:none;">Refresh</button>
          </div>
        </div>

        <!-- Stats pills (top-right) -->
        <div class="sandbox-kg-stats" id="kg-stats">
          <span><b id="kg-node-count">0</b><span>nodes</span></span>
          <span class="sandbox-stats-sep">·</span>
          <span><b id="kg-edge-count">0</b><span>edges</span></span>
          <span><b id="kg-agent-count">0</b><span>agents</span></span>
        </div>

        <!-- Floating stacked controls (right side) -->
        <div class="sim-kg__controls">
          <button class="sim-kg__ctrl" id="kg-zoom-in" title="Zoom in">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
          </button>
          <button class="sim-kg__ctrl" id="kg-zoom-out" title="Zoom out">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="5" y1="12" x2="19" y2="12"/></svg>
          </button>
          <button class="sim-kg__ctrl" id="kg-reset" title="Reset">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 .49-3.51"/></svg>
          </button>
        </div>

        <!-- Legend bottom-left — populated dynamically by _renderLegend()
             with only the entity types actually present on the canvas.
             Static fallback so the slot has SOMETHING before live data
             arrives. -->
        <div class="sandbox-kg-legend" id="kg-legend">
          ${['Person', 'Company', 'Entity', 'GovAgency', 'MediaOutlet']
            .map(t => `
              <span class="sandbox-legend-item">
                <span class="sandbox-legend-dot" style="background:${DARK_ENTITY_COLORS[t]}; color:${DARK_ENTITY_COLORS[t]};"></span>${t}
              </span>
            `).join('')}
        </div>

        <!-- Hint bottom-right -->
        <div class="sandbox-kg-hint">click &amp; drag · scroll to zoom</div>
      </div>
    </div>

    <!-- RIGHT: sim panel ─────────────────────────────────────── -->
    <aside class="sandbox-right" id="sandbox-right">
      <header class="sim-panel__head">
        <div class="sim-panel__phase-tag" id="sim-phase-tag">Phase 1 — World construction</div>
        <h2 class="sim-panel__title" id="sim-panel-title">Building <em>digital sandbox</em></h2>
        <p class="sim-panel__sub" id="sim-panel-sub">Extracting entities, populating agent demographics, mapping behaviour chains. The graph on the left grows as we go.</p>
        <div class="sim-panel__progress">
          <div class="sim-panel__progress-fill" id="sim-progress-fill"></div>
        </div>
        <div class="sim-panel__progress-meta">
          <span id="sim-progress-label">Build progress</span>
          <span id="sim-progress-pct">0%</span>
        </div>
        <!-- Cancel button: hidden by default, shown while a live run is
             active (loka:run-started flips it on, completed/failed/cancelled
             flip it off). Cooperative cancel — backend stops within ~60s. -->
        <button type="button" id="sim-cancel-btn" class="sim-cancel-btn"
                style="display:none;" title="Stop this simulation">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none"
               stroke="currentColor" stroke-width="2" stroke-linecap="round"
               stroke-linejoin="round" aria-hidden="true">
            <rect x="6" y="6" width="12" height="12" rx="1.5"/>
          </svg>
          <span id="sim-cancel-label">Cancel run</span>
        </button>
      </header>

      <div class="sim-panel__body" id="sim-panel-body">
        <!-- Hidden: legacy #stat-* — live events + growth bridge still write here. -->
        <div class="sbp-stats-bar" id="sbp-stats-bar" style="display:none;">
          <div class="sbp-stat-val" id="stat-nodes">0</div>
          <div class="sbp-stat-val" id="stat-edges">0</div>
          <div class="sbp-stat-val" id="stat-agents">0</div>
          <div class="sbp-stat-val" id="stat-accuracy">—</div>
        </div>

        <!-- ══ PHASE 2: SIMULATION ══ -->
        <div id="phase-sim" style="display:none;">
          <div class="sim-metrics">
            <div class="sim-metric">
              <div class="sim-metric__label">Tourism receipts</div>
              <div class="sim-metric__value" id="metric-gdp">S$0M</div>
              <div class="sim-metric__delta is-up" id="metric-gdp-delta">Calculating…</div>
            </div>
            <div class="sim-metric">
              <div class="sim-metric__label">Temp. jobs</div>
              <div class="sim-metric__value" id="metric-jobs">0</div>
              <div class="sim-metric__delta is-up" id="metric-jobs-delta">Ramping</div>
            </div>
            <div class="sim-metric">
              <div class="sim-metric__label">Hotel occupancy</div>
              <div class="sim-metric__value" id="metric-occupancy">75%</div>
              <div class="sim-metric__delta" id="metric-occ-delta">Baseline</div>
            </div>
            <div class="sim-metric">
              <div class="sim-metric__label">Changi pax (wk)</div>
              <div class="sim-metric__value" id="metric-flights">175K</div>
              <div class="sim-metric__delta" id="metric-flights-delta">Monitoring</div>
            </div>
          </div>

          <div class="sim-feed-head">
            <span>Agent feed · live</span>
            <span><span id="round-counter">0</span>/120</span>
          </div>

          <!-- Decision gate (paused) -->
          <div class="sim-dp-gate" id="sim-dp-gate" style="display:none;"></div>

          <div id="sim-feed"></div>
        </div>
      </div>

      <!-- Footer controls -->
      <footer class="sim-controls">
        <button class="sim-control-btn sim-control-btn--ghost" id="btn-skip-sim" style="display:none;">Skip →</button>
        <div class="sim-speed" id="sim-speed-wrap" style="display:none;">
          <span>Speed</span>
          <input type="range" min="1" max="10" value="5" id="speed-slider"/>
          <span id="speed-label">5×</span>
        </div>
        <!-- Launch simulation: legacy two-phase entry (World Build → manual
             Launch → Phase 2). The current flow auto-runs plan→run, so this is
             never needed. Hidden (not deleted) — the 6 call sites that toggle
             its disabled/label state still resolve the element, no null guards
             needed. Remove display:none to bring it back. -->
        <button class="sim-control-btn sim-control-btn--primary" id="btn-start-sim" style="margin-left:auto;display:none;">Launch simulation →</button>
      </footer>
    </aside>
  `;

  const simPanelBody = el.querySelector('#sim-panel-body');
  const liveTimeline = mountLiveTimeline(simPanelBody);

  // ── Speed slider ──────────────────────────────────────────────────────
  el.querySelector('#speed-slider').addEventListener('input', (e) => {
    el.querySelector('#speed-label').textContent = e.target.value + '×';
  });

  // ── Skip simulation ───────────────────────────────────────────────────
  el.querySelector('#btn-skip-sim').addEventListener('click', onComplete);

  // ── Launch Simulation button → switch to Phase 2 ─────────────────────
  const launchBtn = el.querySelector('#btn-start-sim');
  // Initially disabled until phase 1 completes.
  launchBtn.disabled = true;
  launchBtn.style.opacity = '0.45';
  launchBtn.style.pointerEvents = 'none';
  launchBtn.addEventListener('click', () => {
    if (launchBtn.disabled) return;
    el._runSimulation();
  });

  // ── KG controls (zoom in / out / reset) ───────────────────────────────
  const refreshLegacy = el.querySelector('#kg-refresh-btn');
  if (refreshLegacy) refreshLegacy.addEventListener('click', () => { el._rebuildKG && el._rebuildKG(); });
  const resetBtn = el.querySelector('#kg-reset');
  if (resetBtn)  resetBtn.addEventListener('click', () => { el._resetKG ? el._resetKG() : (el._rebuildKG && el._rebuildKG()); });
  const zoomInBtn  = el.querySelector('#kg-zoom-in');
  const zoomOutBtn = el.querySelector('#kg-zoom-out');
  if (zoomInBtn)  zoomInBtn.addEventListener('click',  () => el._zoomKG && el._zoomKG(1.18));
  if (zoomOutBtn) zoomOutBtn.addEventListener('click', () => el._zoomKG && el._zoomKG(1/1.18));

  // ── Panel toggle button (collapse / expand right panel) ──────────────
  const leftPanel  = el.querySelector('.sandbox-left');
  const rightPanel = el.querySelector('#sandbox-right');
  const toggleBtn  = document.createElement('button');
  toggleBtn.className = 'sbp-panel-toggle';
  toggleBtn.title = 'Toggle panel';
  toggleBtn.innerHTML = `<svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="15 18 9 12 15 6"/></svg>`;
  leftPanel.appendChild(toggleBtn);
  let panelOpen = true;
  toggleBtn.addEventListener('click', () => {
    panelOpen = !panelOpen;
    rightPanel.classList.toggle('collapsed', !panelOpen);
    toggleBtn.innerHTML = panelOpen
      ? `<svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="15 18 9 12 15 6"/></svg>`
      : `<svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="9 18 15 12 9 6"/></svg>`;
  });

  // ── Stage tracker helper ─────────────────────────────────────────────────
  function updateStageTracker(activeStage) {
    el.querySelectorAll('.sim-stage-step').forEach(step => {
      const s = parseInt(step.dataset.stage);
      step.classList.toggle('completed', s < activeStage);
      step.classList.toggle('active', s === activeStage);
    });
    el.querySelectorAll('.sim-stage-line').forEach((line, i) => {
      line.classList.toggle('completed', i + 1 < activeStage);
    });
  }

  // Build an inverse lookup: DP-id → plan step number, titled from the
  // *current plan* so the paused-checkpoint card reads in the user's own
  // terms (no "DP-1", no "Stage 1 · Ontology" jargon).
  function buildDpContext(plan) {
    const byDpId = {};
    if (!plan) return byDpId;
    for (const [stepNStr, dpIds] of Object.entries(PLAN_STEP_TO_DP_IDS)) {
      const stepN = Number(stepNStr);
      const planStep = plan.steps.find(s => s.n === stepN);
      if (!planStep) continue;
      dpIds.forEach((id) => {
        byDpId[id] = { planStep };
      });
    }
    return byDpId;
  }

  // ── User decision gate ───────────────────────────────────────────────────
  //
  // Header uses plan-step vocabulary:
  //   "Checkpoint 2 of 4"  (ordinal within the user's selected gates)
  //   "Step 2 · Build US equity market ontology"  (plain plan step name)
  // No more "DP-X" / "Stage X · StageName" — the user never saw those terms.
  function showUserDecisionGate(dp, { ordinal, totalCheckpoints, planStep } = {}) {
    return new Promise(resolve => {
      const feedEl  = el.querySelector('#sim-feed');
      const gateEl  = el.querySelector('#sim-dp-gate');
      const consensus     = computeAgentConsensus(dp);
      const leader        = computeCommunityLeader(dp);
      const agentOption   = dp.options.find(o => o.id === consensus?.optionId);
      const communityOpt  = dp.options.find(o => o.id === leader?.optionId);
      // Voices from agents who share the consensus stance (up to 2)
      const agentVoices   = dp.agentOpinions.filter(a => a.stance === consensus?.optionId).slice(0, 2);

      const stepLabel = planStep
        ? `Step ${planStep.n} · ${planStep.title}`
        : `Step · ${dp.title}`;
      const ordLabel = (ordinal && totalCheckpoints)
        ? `Checkpoint ${ordinal} of ${totalCheckpoints}`
        : 'Checkpoint';

      gateEl.innerHTML = `
        <div class="sdg-header">
          <span class="sdg-badge">Paused · ${ordLabel}</span>
          <span class="sdg-stage-pill">${stepLabel}</span>
        </div>
        <div class="sdg-title">${dp.title}</div>
        <div class="sdg-desc">${dp.description}</div>

        <!-- ① Agent recommendation — single consensus answer + expandable detail -->
        <div class="sdg-section">
          <div class="sdg-section__label">
            <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="4"/><path d="M4 20a8 8 0 0 1 16 0"/></svg>
            What the agents recommend
            ${consensus ? `<span class="sdg-consensus-pill">${consensus.count} of ${consensus.total} agents</span>` : ''}
          </div>
          ${agentOption ? `
            <div class="sdg-answer">
              <div class="sdg-answer__label">${agentOption.label}</div>
              <div class="sdg-answer__summary">${agentOption.summary}</div>
              ${agentVoices.length ? `
                <div class="sdg-voices">
                  <div class="sdg-voices__intro">Why they picked this:</div>
                  ${agentVoices.map(v => `
                    <div class="sdg-voice">
                      <span class="sdg-voice__name">${v.agent}</span>
                      <span class="sdg-voice__text">"${v.reasoning}"</span>
                    </div>
                  `).join('')}
                </div>
              ` : ''}
            </div>
            <button class="sdg-view-btn" data-modal="agent">See all ${dp.agentOpinions.length} agent opinions
              <svg width="9" height="9" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 18 15 12 9 6"/></svg>
            </button>
          ` : '<div class="sdg-answer__summary">No consensus reached.</div>'}
        </div>

        <!-- ② Community result — single winning answer + expandable breakdown -->
        <div class="sdg-section">
          <div class="sdg-section__label">
            <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="9" cy="7" r="3"/><circle cx="17" cy="7" r="3"/><path d="M1 21v-1a7 7 0 0 1 7-7h1"/><path d="M17 14a7 7 0 0 1 7 7v1"/></svg>
            Community result
            ${leader ? `<span class="sdg-consensus-pill">${leader.pct}% · ${leader.votes} votes</span>` : ''}
          </div>
          ${communityOpt ? `
            <div class="sdg-answer">
              <div class="sdg-answer__label">${communityOpt.label}</div>
              <div class="sdg-answer__summary">${communityOpt.summary}</div>
            </div>
            <button class="sdg-view-btn" data-modal="community">Full breakdown
              <svg width="9" height="9" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 18 15 12 9 6"/></svg>
            </button>
          ` : ''}
        </div>

        <!-- ③ Your call — 3 choices; "Other" expands textarea -->
        <div class="sdg-section sdg-section--input">
          <div class="sdg-section__label">
            <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/></svg>
            Your call
          </div>
          <div class="sdg-choices">
            <button class="sdg-choice" data-choice="agent">
              <span class="sdg-choice__key">A</span>
              <div class="sdg-choice__body">
                <div class="sdg-choice__tag">Follow agents</div>
                <div class="sdg-choice__text">${agentOption?.label ?? '—'}</div>
              </div>
            </button>
            <button class="sdg-choice" data-choice="community">
              <span class="sdg-choice__key">B</span>
              <div class="sdg-choice__body">
                <div class="sdg-choice__tag">Follow community</div>
                <div class="sdg-choice__text">${communityOpt?.label ?? '—'}</div>
              </div>
            </button>
            <button class="sdg-choice" data-choice="other">
              <span class="sdg-choice__key">C</span>
              <div class="sdg-choice__body">
                <div class="sdg-choice__tag">Other</div>
                <div class="sdg-choice__text">Specify your own direction</div>
              </div>
            </button>
          </div>
          <textarea
            class="sdg-input"
            id="sdg-input"
            placeholder="Describe your custom decision for this checkpoint…"
            rows="3"
            style="display:none; margin-top:8px;"
          ></textarea>
        </div>

        <div class="sdg-actions">
          <button class="sdg-confirm-btn" id="sdg-confirm" disabled>Confirm decision →</button>
        </div>
      `;

      gateEl.style.display = 'flex';
      feedEl.style.display = 'none';

      // Detail modal handlers
      function openDetailModal(type) {
        const total = leader?.total ?? 0;
        let bodyHTML = '';
        let titleText = '';

        if (type === 'agent') {
          titleText = planStep ? `Agent opinions · Step ${planStep.n}` : `Agent opinions`;
          bodyHTML = dp.agentOpinions.map(op => {
            const opt = dp.options.find(o => o.id === op.stance);
            const isConsensus = op.stance === consensus?.optionId;
            return `
              <div class="sdg-detail-agent${isConsensus ? ' sdg-detail-agent--consensus' : ''}">
                <span class="sdg-detail-agent__avatar">${op.agent.slice(0,2).toUpperCase()}</span>
                <div class="sdg-detail-agent__body">
                  <div class="sdg-detail-agent__name">${op.agent}
                    <span class="sdg-detail-agent__stance">${isConsensus ? '✓ consensus' : op.stance}</span>
                  </div>
                  <div class="sdg-detail-agent__option">${opt?.label ?? op.stance}</div>
                  <div class="sdg-detail-agent__reasoning">"${op.reasoning}"</div>
                </div>
              </div>`;
          }).join('');
        } else {
          titleText = planStep
            ? `Community votes · Step ${planStep.n} · ${total} total`
            : `Community votes · ${total} total`;
          bodyHTML = [...dp.options]
            .sort((a,b) => (dp.communityVotes[b.id]||0) - (dp.communityVotes[a.id]||0))
            .map(o => {
              const votes = dp.communityVotes[o.id] || 0;
              const pct   = total ? Math.round((votes / total) * 100) : 0;
              const isTop = o.id === leader?.optionId;
              return `
                <div class="sdg-detail-vote-row${isTop ? ' sdg-detail-vote-row--top' : ''}">
                  <span class="sdg-detail-vote-id">${o.id}</span>
                  <div class="sdg-detail-vote-info">
                    <div class="sdg-detail-vote-label">${o.label}</div>
                    <div class="sdg-detail-vote-bar-wrap">
                      <div class="sdg-detail-vote-bar" style="width:${pct}%"></div>
                    </div>
                  </div>
                  <div class="sdg-detail-vote-nums">
                    <span class="sdg-detail-vote-pct">${pct}%</span>
                    <span class="sdg-detail-vote-count">${votes} votes</span>
                  </div>
                </div>`;
            }).join('') + `
            <a class="sdg-detail-link" href="#" target="_blank" rel="noopener">
              <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>
              View original community vote thread
            </a>`;
        }

        const overlay = document.createElement('div');
        overlay.className = 'sdg-modal-overlay';
        overlay.innerHTML = `
          <div class="sdg-modal-card">
            <div class="sdg-modal-head">
              <div class="sdg-modal-title">${titleText}</div>
              <button class="sdg-modal-close" aria-label="Close">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
              </button>
            </div>
            <div class="sdg-modal-body">${bodyHTML}</div>
          </div>`;

        document.body.appendChild(overlay);
        requestAnimationFrame(() => overlay.classList.add('visible'));

        const closeModal = () => {
          overlay.classList.remove('visible');
          overlay.addEventListener('transitionend', () => overlay.remove(), { once: true });
        };
        overlay.addEventListener('click', e => { if (e.target === overlay) closeModal(); });
        overlay.querySelector('.sdg-modal-close').addEventListener('click', closeModal);
      }

      gateEl.querySelectorAll('.sdg-view-btn').forEach(btn => {
        btn.addEventListener('click', () => openDetailModal(btn.dataset.modal));
      });

      const textarea   = gateEl.querySelector('#sdg-input');
      const confirmBtn = gateEl.querySelector('#sdg-confirm');
      let selectedChoice = null;

      gateEl.querySelectorAll('.sdg-choice').forEach(btn => {
        btn.addEventListener('click', () => {
          gateEl.querySelectorAll('.sdg-choice').forEach(b => b.classList.remove('selected'));
          btn.classList.add('selected');
          selectedChoice = btn.dataset.choice;

          if (selectedChoice === 'other') {
            textarea.style.display = 'block';
            textarea.focus();
            confirmBtn.disabled = textarea.value.trim().length === 0;
          } else {
            textarea.style.display = 'none';
            confirmBtn.disabled = false;
          }
        });
      });

      textarea.addEventListener('input', () => {
        if (selectedChoice === 'other') {
          confirmBtn.disabled = textarea.value.trim().length === 0;
        }
      });

      confirmBtn.addEventListener('click', () => {
        let decisionText, decisionSource;
        if (selectedChoice === 'agent') {
          decisionText = agentOption.label + ' — ' + agentOption.summary;
          decisionSource = 'Agents';
        } else if (selectedChoice === 'community') {
          decisionText = communityOpt.label + ' — ' + communityOpt.summary;
          decisionSource = 'Community';
        } else {
          decisionText = textarea.value.trim();
          decisionSource = 'Custom';
        }

        gateEl.style.display = 'none';
        feedEl.style.display = '';

        const card = document.createElement('div');
        card.className = 'sim-post sim-post--user-decision';
        card.innerHTML = `
          <div class="sim-post__avatar sim-post__avatar--decision">✓</div>
          <div class="sim-post__content">
            <div class="sim-post__header">
              <span class="sim-post__handle" style="color:#60A5FA;">Your decision</span>
              <span class="sim-post__meta">${planStep ? `Step ${planStep.n}` : 'Checkpoint'} · via ${decisionSource}</span>
            </div>
            <div class="sim-post__text">${decisionText}</div>
            <div class="sim-post__footer">
              <span class="sim-post__sentiment" style="background:rgba(96,165,250,0.15);color:#60A5FA;">applied</span>
            </div>
          </div>
        `;
        feedEl.appendChild(card);
        feedEl.scrollTop = feedEl.scrollHeight;
        card.style.opacity = '0';
        requestAnimationFrame(() => {
          card.style.transition = 'opacity 0.3s ease';
          card.style.opacity = '1';
        });

        resolve({ choice: selectedChoice, text: decisionText });
      });
    });
  }

  // ── Community vote card ──────────────────────────────────────────────────
  function injectCommunityVoteCard(feedEl, dp, { ordinal, totalCheckpoints, planStep } = {}) {
    const leader = computeCommunityLeader(dp);
    const total = Object.values(dp.communityVotes).reduce((a, b) => a + b, 0);
    const stepLabel = planStep ? `Step ${planStep.n} · ${planStep.title}` : dp.stageName;
    const ordLabel = (ordinal && totalCheckpoints)
      ? `${ordinal} of ${totalCheckpoints}`
      : '';

    const card = document.createElement('div');
    card.className = 'sim-post sim-post--community-vote';
    card.style.opacity = '0';
    card.style.transform = 'translateY(10px)';
    card.innerHTML = `
      <div class="spcv-header">
        <span class="spcv-badge">Community vote ${ordLabel ? `· ${ordLabel}` : ''}</span>
        <span class="spcv-stage">${stepLabel}</span>
      </div>
      <div class="spcv-title">${dp.title}</div>
      <div class="spcv-bars">
        ${dp.options.map(o => {
          const votes = dp.communityVotes[o.id] || 0;
          const pct = total ? Math.round((votes / total) * 100) : 0;
          const isWinner = o.id === leader?.optionId;
          return `
            <div class="spcv-bar-row${isWinner ? ' winner' : ''}">
              <span class="spcv-bar-id">${o.id}</span>
              <div class="spcv-bar-track">
                <div class="spcv-bar-fill" style="width:${pct}%"></div>
              </div>
              <span class="spcv-bar-pct">${pct}%</span>
              <span class="spcv-bar-label">${o.label}</span>
            </div>
          `;
        }).join('')}
      </div>
      <div class="spcv-result">
        Applied option ${leader?.optionId}: "${leader?.option?.label}"
      </div>
    `;
    feedEl.appendChild(card);
    feedEl.scrollTop = feedEl.scrollHeight;
    requestAnimationFrame(() => {
      card.style.transition = 'opacity 0.4s ease, transform 0.4s ease';
      card.style.opacity = '1';
      card.style.transform = 'translateY(0)';
    });
  }

  // ── Phase transition: World Build → Simulation ──────────────────────
  el._runSimulation = async () => {
    const liveRoot = el.querySelector('#live-timeline');
    const phaseSim = el.querySelector('#phase-sim');
    if (!phaseSim) return;

    if (liveRoot) {
      liveRoot.style.transition = 'opacity 0.35s ease, transform 0.35s ease';
      liveRoot.style.opacity = '0';
      liveRoot.style.transform = 'translateX(20px)';
      await delay(360);
      liveTimeline.hide();
      liveRoot.style.opacity = '';
      liveRoot.style.transform = '';
      liveRoot.style.transition = '';
    }

    // Slide in simulation panel
    phaseSim.style.display = 'block';
    phaseSim.style.opacity = '0';
    phaseSim.style.transform = 'translateX(-20px)';
    phaseSim.style.transition = 'opacity 0.35s ease, transform 0.35s ease';
    await delay(20);
    phaseSim.style.opacity = '1';
    phaseSim.style.transform = 'translateX(0)';

    // Update header chrome to reflect phase 2
    const phaseTag  = el.querySelector('#sim-phase-tag');
    const panelTitle = el.querySelector('#sim-panel-title');
    const panelSub   = el.querySelector('#sim-panel-sub');
    const progFill   = el.querySelector('#sim-progress-fill');
    const progLbl    = el.querySelector('#sim-progress-label');
    const progPct    = el.querySelector('#sim-progress-pct');
    if (phaseTag)   phaseTag.textContent  = 'Phase 2 — Multi-agent simulation';
    if (panelTitle) panelTitle.innerHTML  = 'Running <em>simulation</em>';
    if (panelSub)   panelSub.textContent  = 'Agents interact across 120 rounds. Behaviours feed Input-Output, CGE & Monte Carlo aggregation in real time.';
    if (progFill)   progFill.style.width  = '0%';
    if (progLbl)    progLbl.textContent   = 'Round 0 of 120';
    if (progPct)    progPct.textContent   = '0%';

    // Show speed + skip controls; hide launch
    const skipBtn   = el.querySelector('#btn-skip-sim');
    const speedWrap = el.querySelector('#sim-speed-wrap');
    const startBtn  = el.querySelector('#btn-start-sim');
    if (skipBtn)   skipBtn.style.display   = '';
    if (speedWrap) speedWrap.style.display = '';
    if (startBtn)  startBtn.style.display  = 'none';

    await delay(400);

    // Run simulation
    const feedEl   = el.querySelector('#sim-feed');
    const roundEl  = el.querySelector('#round-counter');
    const speedSlider = el.querySelector('#speed-slider');

    feedEl.innerHTML = '';
    await delay(400);

    // ── Participation config & plan-aware checkpoint schedule ──
    //
    // Decision gates only fire inside the Simulation sub-stage of the
    // plan (steps 5 & 6 in our standard 8-step template — Profiles and
    // Simulation). Between gates the sim keeps running so the user sees
    // posts flow past. Each triggered gate pauses the feed; once
    // confirmed, the feed resumes until the next gate (or end).
    const cfg = getConfig();
    const plan = getCurrentPlan();
    const dpCtx = buildDpContext(plan);

    const triggeredDPs = new Set();

    // Which DP-ids need a gate?
    //   - user      → plan-step ticks translated to DP ids
    //   - community → every DP goes to the crowd
    //   - sandbox   → none
    const scheduledDpIds = cfg.mode === PARTICIPATION_MODES.USER
      ? new Set(planStepsToDecisionPointIds(cfg.selectedPlanSteps || []))
      : cfg.mode === PARTICIPATION_MODES.COMMUNITY
        ? new Set(DECISION_POINTS.map(d => d.id))
        : new Set();

    // Stage boundaries — which stage (1–5) is active at a given pct.
    //   1 Ontology   (0   – 20%)
    //   2 Graph      (20  – 40%)
    //   3 Profiles   (40  – 60%)
    //   4 Simulation (60  – 80%)
    //   5 Report     (80  – 100%)
    const STAGE_BOUNDARIES = [0.20, 0.40, 0.60, 0.80, 1.00];

    // Anchor each DP to the END of its owning plan step, then map that
    // plan-step end to a pct inside the Simulation sub-stage (60–95%).
    // This spreads gates across the sim feed instead of firing them all
    // at the 60% boundary. Plan steps without a DP are skipped.
    const STEP_COUNT = plan?.steps?.length || 8;
    const GATE_WINDOW_START = 0.62;
    const GATE_WINDOW_END   = 0.95;
    function pctForStepEnd(stepN) {
      const t = stepN / STEP_COUNT; // 0..1 across plan
      return GATE_WINDOW_START + t * (GATE_WINDOW_END - GATE_WINDOW_START);
    }

    // Build the ordered checkpoint queue (DP objects the user / community
    // must see, in canonical order, each tagged with its firing pct).
    const canonicalDps = DECISION_POINTS.filter(dp => scheduledDpIds.has(dp.id));
    const checkpointQueue = canonicalDps.map((dp, i) => {
      const stepN = Object.entries(PLAN_STEP_TO_DP_IDS)
        .find(([, ids]) => ids.includes(dp.id))?.[0];
      const stepEnd = stepN ? pctForStepEnd(Number(stepN)) : 0.75;
      return {
        dp,
        pct: stepEnd,
        ordinal: i + 1,
        planStep: dpCtx[dp.id]?.planStep,
      };
    });
    const totalCheckpoints = checkpointQueue.length;
    let nextCheckpointIdx = 0;

    // Initialise stage tracker
    updateStageTracker(1);

    for (let i = 0; i < simulationPosts.length; i++) {
      const post     = simulationPosts[i];
      const roundNum = Math.round(((i + 1) / simulationPosts.length) * 120);
      roundEl.textContent = roundNum;
      // Sync the editorial progress bar in the header.
      const _pf = el.querySelector('#sim-progress-fill');
      const _pl = el.querySelector('#sim-progress-label');
      const _pp = el.querySelector('#sim-progress-pct');
      const _frac = roundNum / 120;
      if (_pf) _pf.style.width = (_frac * 100).toFixed(1) + '%';
      if (_pl) _pl.textContent = `Round ${roundNum} of 120`;
      if (_pp) _pp.textContent = Math.round(_frac * 100) + '%';

      // ── Stage tracker update ──
      const pct = (i + 1) / simulationPosts.length;
      const stageIdx = STAGE_BOUNDARIES.findIndex(b => pct <= b);
      updateStageTracker(stageIdx >= 0 ? stageIdx + 1 : 5);

      // ── Fire any checkpoints whose trigger pct has been reached ──
      while (
        nextCheckpointIdx < checkpointQueue.length &&
        pct >= checkpointQueue[nextCheckpointIdx].pct
      ) {
        const { dp, ordinal, planStep } = checkpointQueue[nextCheckpointIdx];
        nextCheckpointIdx += 1;
        if (triggeredDPs.has(dp.id)) continue;
        triggeredDPs.add(dp.id);

        if (cfg.mode === PARTICIPATION_MODES.USER) {
          await showUserDecisionGate(dp, { ordinal, totalCheckpoints, planStep });
        } else if (cfg.mode === PARTICIPATION_MODES.COMMUNITY) {
          injectCommunityVoteCard(feedEl, dp, { ordinal, totalCheckpoints, planStep });
          await delay(600);
        }
      }

      // ── Decision gates are handled above (distributed across the run) ──

      const metricIdx = Math.min(Math.floor((i / simulationPosts.length) * metricsTimeline.length), metricsTimeline.length - 1);
      const m = metricsTimeline[metricIdx];
      el.querySelector('#metric-gdp').textContent        = `S$${m.gdp[0]}–${m.gdp[1]}M`;
      el.querySelector('#metric-gdp-delta').textContent  = `80% CI range`;
      el.querySelector('#metric-jobs').textContent       = `${m.jobs[0].toLocaleString()}–${m.jobs[1].toLocaleString()}`;
      el.querySelector('#metric-jobs-delta').textContent = `projected range`;
      el.querySelector('#metric-occupancy').textContent  = `${m.occupancy[0]}–${m.occupancy[1]}%`;
      el.querySelector('#metric-occ-delta').textContent  = `+${m.occupancy[0] - metricsBaseline.occupancy}–${m.occupancy[1] - metricsBaseline.occupancy}pp vs baseline`;
      const fLowK  = Math.round(m.flights[0] / 1000);
      const fHighK = Math.round(m.flights[1] / 1000);
      el.querySelector('#metric-flights').textContent = `${fLowK}–${fHighK}K`;
      const fLow  = Math.round(((m.flights[0] - metricsBaseline.flights) / metricsBaseline.flights) * 100);
      const fHigh = Math.round(((m.flights[1] - metricsBaseline.flights) / metricsBaseline.flights) * 100);
      el.querySelector('#metric-flights-delta').textContent = `+${fLow}–${fHigh}% vs normal`;

      // Render post card
      const postEl = document.createElement('div');
      postEl.className = 'sim-post';
      postEl.style.opacity = '0';
      postEl.style.transform = 'translateY(10px)';
      const avatarContent = post.avatar.startsWith('http')
        ? `<img src="${post.avatar}" alt="${post.handle}" style="width:100%;height:100%;border-radius:50%;" />`
        : post.avatar;
      postEl.innerHTML = `
        <div class="sim-post__avatar">${avatarContent}</div>
        <div class="sim-post__content">
          <div class="sim-post__header">
            <span class="sim-post__handle">${post.handle}</span>
            <span class="sim-post__meta">@${post.username} · ${post.time}</span>
          </div>
          <div class="sim-post__text">${post.text}</div>
          <div class="sim-post__footer">
            <span class="sim-post__stat sim-post__stat--up">↑ ${post.likes.toLocaleString()}</span>
            <span class="sim-post__stat">↻ ${post.reposts.toLocaleString()}</span>
            <span class="sim-post__sentiment sim-post__sentiment--${post.sentiment}">${post.sentiment}</span>
          </div>
        </div>
      `;
      feedEl.appendChild(postEl);
      feedEl.scrollTop = feedEl.scrollHeight;

      // Animate in
      requestAnimationFrame(() => {
        postEl.style.transition = 'opacity 0.4s ease, transform 0.4s ease';
        postEl.style.opacity = '1';
        postEl.style.transform = 'translateY(0)';
      });

      // Speed-aware delay (speed 1 = 3000ms, speed 10 = 300ms)
      const speed = parseInt(speedSlider.value) || 5;
      const pauseMs = Math.round(3200 / speed);
      await delay(pauseMs);
    }

    // Flush any checkpoints whose pct slipped past the final iteration
    // (defensive — normally the in-loop trigger covers everything).
    while (nextCheckpointIdx < checkpointQueue.length) {
      const { dp, ordinal, planStep } = checkpointQueue[nextCheckpointIdx];
      nextCheckpointIdx += 1;
      if (triggeredDPs.has(dp.id)) continue;
      triggeredDPs.add(dp.id);
      if (cfg.mode === PARTICIPATION_MODES.USER) {
        await showUserDecisionGate(dp, { ordinal, totalCheckpoints, planStep });
      } else if (cfg.mode === PARTICIPATION_MODES.COMMUNITY) {
        injectCommunityVoteCard(feedEl, dp, { ordinal, totalCheckpoints, planStep });
        await delay(600);
      }
    }

    roundEl.textContent = '120';
    await delay(600);

    // Completion card
    const completeEl = document.createElement('div');
    completeEl.className = 'sim-post sim-post--complete';
    completeEl.innerHTML = `
      <div class="sim-post__avatar sim-post__avatar--done">✓</div>
      <div class="sim-post__content">
        <div class="sim-post__handle" style="color:#34D399;">Loka Engine</div>
        <div class="sim-post__text" style="color:#F1F5F9;">
          Simulation complete. 120 rounds processed across 2,000 agents. Ready to generate the research report.
        </div>
        <div style="margin-top:12px;">
          <button class="btn btn--primary btn--sm" id="btn-view-analytics">View Report →</button>
        </div>
      </div>
    `;
    feedEl.appendChild(completeEl);
    feedEl.scrollTop = feedEl.scrollHeight;
    completeEl.querySelector('#btn-view-analytics').addEventListener('click', onComplete);
  };

  let _lastStatusMsg = '';
  // The active run_id is captured from loka:run-started so the Cancel
  // button knows which run to target. Cleared in completed/failed/cancelled.
  let _activeRunId = null;

  function _setCancelBtnVisible(visible, { label, busy } = {}) {
    const btn = el.querySelector('#sim-cancel-btn');
    if (!btn) return;
    btn.style.display = visible ? 'inline-flex' : 'none';
    btn.disabled = !!busy;
    const lbl = el.querySelector('#sim-cancel-label');
    if (lbl && label) lbl.textContent = label;
  }

  // Wire the click handler exactly once. Idempotent — agents.js render
  // can run more than once if the screen remounts.
  const _cancelBtn = el.querySelector('#sim-cancel-btn');
  if (_cancelBtn && !_cancelBtn._wired) {
    _cancelBtn._wired = true;
    _cancelBtn.addEventListener('click', async () => {
      if (!_activeRunId) return;
      const confirmed = await showConfirmModal({
        title: 'Cancel this simulation?',
        body:
          'The backend will stop at its next checkpoint — typically ' +
          'within a minute, since an in-flight LLM call has to finish ' +
          'first.\n\nThe partial run will be marked as cancelled in ' +
          'your Workbench.',
        confirmText: 'Cancel run',
        cancelText: 'Keep running',
        tone: 'danger',
        footnote: 'Run ID: ' + _activeRunId,
      });
      if (!confirmed) return;
      _setCancelBtnVisible(true, { label: 'Cancelling…', busy: true });
      try {
        await cancelWorkflowRun(_activeRunId);
        // Status poll will pick up status=cancelled and fire
        // loka:run-cancelled, which flips the button off.
      } catch (err) {
        console.warn('cancel failed:', err);
        _setCancelBtnVisible(true, { label: 'Cancel failed — retry', busy: false });
      }
    });
  }

  // ── Planning-phase sparkles ambience ───────────────────────────────────
  // A tsparticles field shown over the (empty) KG canvas while main.js plans
  // the run. Lazy-imported so tsparticles isn't in the initial bundle.
  let _sparkles = null;
  let _sparklesPending = false;
  function _showPlanningSparkles(rootEl) {
    if (_sparkles || _sparklesPending) return;
    const wrap = rootEl.querySelector('.sandbox-kg-wrap') || rootEl.querySelector('#kg-canvas');
    if (!wrap) return;
    _sparklesPending = true;
    import('../components/sparkles.js')
      .then(({ mountSparkles }) => mountSparkles(wrap, {
        color: '#E7C878',
        density: 220,           // denser band reads better once masked to the centre
        speed: 3,
        title: 'Building LokaWorld',
        subtitle: 'Compiling world model',
      }))
      .then((handle) => {
        _sparklesPending = false;
        // If planning already ended while we were loading, don't show it.
        if (!planningActive && !progressiveRunActive) { handle.destroy(); return; }
        _sparkles = handle;
      })
      .catch((err) => { _sparklesPending = false; console.warn('sparkles mount failed:', err); });
  }
  function _hidePlanningSparkles() {
    _sparklesPending = false;
    if (_sparkles) { _sparkles.fadeOut(700); _sparkles = null; }
  }

  // External listener: when a real run starts, flag progressiveRunActive
  // so the next _runAnimation call skips the mock and shows live state.
  // Planning phase (fired by main.js startNewRun before a run_id exists):
  // the Plan screen is gone, so this is where the user first sees that work
  // has begun. Show the live panel + a "compiling" line instead of the idle
  // "no simulation running" empty state.
  window.addEventListener('loka:run-planning', (e) => {
    planningActive = true;
    // Brand-new run is being planned: drop ALL prior-run residual state NOW
    // (this fires before the Simulation screen's _runAnimation/produceData
    // runs), so the "Forming world model…" phase starts from a truly empty
    // canvas instead of flashing the previous run's nodes. Must reset THREE
    // things or the sparkles+stale-nodes overlap bug returns:
    //   • customGraphData  — a loaded project's cached graph
    //   • _liveAcc         — the previous run's accumulated live nodes
    //   • _liveGrowStarted — the one-shot grow-in flag; if it stays true (a
    //       cancelled/failed run leaves it set), the next run's first real
    //       node never fires the sparkles fade-out, so the sparkles and the
    //       new nodes render on top of each other. This is the reported bug.
    customGraphData = null;
    _loadedCounts = null;
    resetLiveAcc();
    _liveGrowStarted = false;
    if (el._cosmosRebuild) { try { el._cosmosRebuild(); } catch (_) {} }
    const _emptyP = el.querySelector('#sim-empty');
    if (_emptyP) _emptyP.style.display = 'none';
    liveTimeline.show();
    const tag = el.querySelector('#sim-phase-tag');
    const title = el.querySelector('#sim-panel-title');
    const sub = el.querySelector('#sim-panel-sub');
    if (tag) tag.textContent = 'Planning';
    if (title) title.innerHTML = 'Compiling <em>the plan</em>';
    if (sub) sub.textContent = 'The Manager Agent is decomposing your scenario into a workflow…';
    // Ambience for the ~10-60s planning wait: a tsparticles sparkles field
    // (docs/新特效参考.md) layered over the empty graph canvas, so the frame
    // shimmers instead of sitting black. Faded out once the real run starts.
    _showPlanningSparkles(el);
    const kgPhase = el.querySelector('#sim-kg-phase');
    if (kgPhase) kgPhase.innerHTML = `Forming world model<span style="opacity:0.5">…</span>`;
    const msg = (e && e.detail && e.detail.message) || 'Compiling plan…';
    if (msg !== _lastStatusMsg) {
      _lastStatusMsg = msg;
      liveTimeline.appendNarrative(msg, { muted: true });
    }
  });
  window.addEventListener('loka:run-started', (e) => {
    progressiveRunActive = true;
    planningActive = false;
    // Re-arm the one-shot grow-in for this run: schedCanvasRebuild plays the
    // batched reveal the first time this run's live data lands, and retires the
    // sparkles at that same moment (no empty gap, no all-at-once pop-in).
    _liveGrowStarted = false;
    // NOTE: sparkles are NOT hidden here — run-started fires before any node
    // exists. schedCanvasRebuild hides them on the first render with data.
    _lastStatusMsg = '';
    _activeRunId = (e && e.detail && e.detail.runId) || null;
    // Clear any PRIOR project's graph so a brand-new run doesn't flash the
    // previous report's nodes (and trip the "Sandbox ready" fast-path, which
    // would strand the planning sparkles over a stale graph). The live
    // accumulator below becomes the sole data source for this run.
    customGraphData = null;
    _loadedCounts = null;
    resetLiveAcc();
    _resetRightPanelToLive(el);
    liveTimeline.reset();
    liveTimeline.show();
    // Force the progress bar back to 0% for the new run. We can't rely on
    // _resetRightPanelToLive to do it — that function guards its progress
    // reset behind `if (!progressiveRunActive)`, and we just set the flag
    // to true above, so its reset branch is skipped. Without this explicit
    // zero the bar keeps the PREVIOUS run's percent (e.g. 98%), then the
    // new run's status events (e.g. 11%) fight it → the jumping bar bug.
    const _pfStart = el.querySelector('#sim-progress-fill');
    const _plStart = el.querySelector('#sim-progress-label');
    const _ppStart = el.querySelector('#sim-progress-pct');
    if (_pfStart) _pfStart.style.width = '0%';
    if (_plStart) _plStart.textContent = 'Build progress';
    if (_ppStart) _ppStart.textContent = '0%';
    // A real run just started — dismiss any "No simulation running"
    // empty-state overlay so the live KG + timeline are visible.
    const _emptyA = el.querySelector('#sim-empty');
    if (_emptyA) _emptyA.style.display = 'none';
    const tag = el.querySelector('#sim-phase-tag');
    const title = el.querySelector('#sim-panel-title');
    const sub = el.querySelector('#sim-panel-sub');
    if (tag) tag.textContent = 'Live run';
    if (title) title.innerHTML = 'Workflow <em>in progress</em>';
    if (sub) sub.textContent = 'Streaming backend activity — grouped by workflow step.';
    _setCancelBtnVisible(true, { label: 'Cancel run', busy: false });
  });
  window.addEventListener('loka:run-completed', (e) => {
    progressiveRunActive = false;
    planningActive = false;
    // The user just WATCHED this run live — mark its project as already
    // "replayed" so the _loadProject that main.js fires right after
    // completion doesn't wipe the live timeline and replay the story they
    // just saw. (run-completed dispatches synchronously BEFORE
    // navigate-to-report → loadProjectIntoAllScreens → _loadProject.)
    const _donePid = e && e.detail && e.detail.status && e.detail.status.project_id;
    if (_donePid) _lastReplayedProject = _donePid;
    _liveGrowStarted = false;   // re-arm grow-in so the NEXT run fades sparkles
    _hidePlanningSparkles();
    _activeRunId = null;
    _setCancelBtnVisible(false);
    if (liveAcc) {
      const acc = el.querySelector('#stat-accuracy');
      if (acc) {
        acc.textContent = '0.92';
        acc.style.color = '#34D399';
      }
    }
    liveTimeline.complete(true, 'Workflow complete — opening report.');
    const tag = el.querySelector('#sim-phase-tag');
    const title = el.querySelector('#sim-panel-title');
    const sub = el.querySelector('#sim-panel-sub');
    if (tag) tag.textContent = 'Complete';
    if (title) title.innerHTML = 'Workflow <em>complete</em>';
    if (sub) sub.textContent = 'Report will open when ready — or start a new run from the Scenario page.';
    // Keep Kimi timeline + completion card visible — do not swap back to the legacy 3-step panel.
  });
  window.addEventListener('loka:run-failed', (e) => {
    progressiveRunActive = false;
    planningActive = false;
    _liveGrowStarted = false;   // re-arm grow-in so the NEXT run fades sparkles
    _hidePlanningSparkles();
    _activeRunId = null;
    _setCancelBtnVisible(false);
    liveTimeline.complete(false, (e.detail || {}).error || 'unknown');
    const tagF = el.querySelector('#sim-phase-tag');
    const titleF = el.querySelector('#sim-panel-title');
    const subF = el.querySelector('#sim-panel-sub');
    if (tagF) tagF.textContent = 'Failed';
    if (titleF) titleF.innerHTML = 'Workflow <em>stopped</em>';
    if (subF) subF.textContent = 'Fix the issue and start a new run from the Scenario page when ready.';
  });
  // User-initiated cancel terminal event — fired by plan.js when the
  // status poll observes status=cancelled. Distinct copy from "failed"
  // so the user sees their intent reflected.
  window.addEventListener('loka:run-cancelled', () => {
    progressiveRunActive = false;
    planningActive = false;
    _liveGrowStarted = false;   // re-arm grow-in so the NEXT run fades sparkles
    _hidePlanningSparkles();
    _activeRunId = null;
    _setCancelBtnVisible(false);
    liveTimeline.complete(false, 'Cancelled by you');
    const tagC = el.querySelector('#sim-phase-tag');
    const titleC = el.querySelector('#sim-panel-title');
    const subC = el.querySelector('#sim-panel-sub');
    if (tagC) tagC.textContent = 'Cancelled';
    if (titleC) titleC.innerHTML = 'Workflow <em>cancelled</em>';
    if (subC) subC.textContent = 'You stopped this run. Start a new one from Scenario whenever you\'re ready.';
  });

  // Status poll firehose — fired every 2.5s by plan.js / main.js's
  // pollRun callback. Drives the right-panel progress bar smoothly
  // (using current_node_pct) and dribbles the backend's status message
  // into the log so the panel never goes silent during long LLM steps
  // where no semantic timeline events are emitted.
  window.addEventListener('loka:run-status', (e) => {
    if (!progressiveRunActive) return;
    const status = e.detail && e.detail.status;
    if (!status) return;
    const overall = typeof status.progress === 'number' ? status.progress : null;
    const fill = el.querySelector('#sim-progress-fill');
    const pct  = el.querySelector('#sim-progress-pct');
    if (fill && overall != null) fill.style.width = overall + '%';
    if (pct && overall != null) pct.textContent = overall + '%';
    // Within-step pulse: append the backend message when it changes
    // (avoid spamming with duplicates from sub-second polls).
    const msg = status.message || '';
    if (msg && msg !== _lastStatusMsg) {
      _lastStatusMsg = msg;
      liveTimeline.appendNarrative(msg, { muted: true });
    }
  });

  // ── Timeline event sink ─────────────────────────────────────────────
  // Backend events (paced through event_pacer) populate `liveAcc`, sync
  // hidden #stat-* + canvas pills, sim-feed actions, and the Kimi timeline.
  // Many agent_spawned events in a burst shouldn't trash the d3 simulation
  // 50× per frame — rAF coalesces canvas rebuilds.
  let _canvasRebuildPending = false;
  let _liveGrowStarted = false;   // first live render plays the grow-in once
  function schedCanvasRebuild() {
    if (_canvasRebuildPending) return;
    _canvasRebuildPending = true;
    requestAnimationFrame(() => {
      _canvasRebuildPending = false;
      // Does the (densified) live graph have anything to show yet?
      const hasNodes = !!(_liveAccToGraphData().nodes || []).length;
      if (hasNodes && !_liveGrowStarted) {
        // First time real data arrives: retire the planning ambience and play
        // the batched grow-in ONCE, so the densified graph reveals gradually
        // instead of the whole ~460-node set popping in at once.
        _liveGrowStarted = true;
        _hidePlanningSparkles();
        if (el._startKgGrowth) el._startKgGrowth(4000);
        else if (el._cosmosRebuild) el._cosmosRebuild();
      } else {
        // Subsequent live updates: graph is already visible — plain refresh.
        if (el._cosmosRebuild) el._cosmosRebuild();
      }
    });
  }

  window.addEventListener('loka:run-event', (e) => {
    if (!progressiveRunActive) return;
    if (!liveAcc) resetLiveAcc();
    const evt = (e.detail || {}).event;
    if (!evt) return;
    liveTimeline.consumeEvent(evt);
    const d = evt.data || {};
    const feedEl = el.querySelector('#sim-feed');
    // Hidden legacy stats containers (still written for compatibility)
    const statN  = el.querySelector('#stat-nodes');
    const statE  = el.querySelector('#stat-edges');
    const statA  = el.querySelector('#stat-agents');
    // Visible stats pills in the canvas top-right. Live events used to
    // only update the hidden statN/E/A; the visible kg-* counts only
    // refreshed during the cosmos growth animation, so they stayed at 0
    // throughout a real run. Keep both in sync now.
    const kgN    = el.querySelector('#kg-node-count');
    const kgE    = el.querySelector('#kg-edge-count');
    const kgA    = el.querySelector('#kg-agent-count');
    const _setBoth = (hidden, visible, val) => {
      const s = (val || 0).toLocaleString();
      if (hidden) hidden.textContent = s;
      if (visible) visible.textContent = s;
    };
    let canvasDirty = false;

    switch (evt.type) {
      case 'stakeholder_added': {
        liveAcc.stakeholders.push({ name: d.name, summary: d.summary });
        const total = liveAcc.stakeholders.length + liveAcc.ontologyTypes.size;
        _setBoth(statN, kgN, total);
        canvasDirty = true;
        break;
      }
      case 'ontology_entity_type': {
        if (d.name && !liveAcc.ontologyTypes.has(d.name)) {
          liveAcc.ontologyTypes.set(d.name, d);
          const total = liveAcc.stakeholders.length + liveAcc.ontologyTypes.size;
          _setBoth(statN, kgN, total);
          canvasDirty = true;
        }
        break;
      }
      case 'ontology_relation_type':
        if (d.from && d.to) {
          liveAcc.ontologyEdges.push(d);
          _setBoth(statE, kgE, liveAcc.ontologyEdges.length);
          canvasDirty = true;
        }
        break;
      case 'agents_total':
        liveAcc.agentsActualTotal = d.actual || 0;
        liveAcc.agentsTargetTotal = d.target || d.actual || 0;
        _setBoth(statA, kgA, liveAcc.agentsTargetTotal);
        break;
      case 'agent_spawned':
        if (d.id && !liveAcc.agentIds.has(String(d.id))) {
          liveAcc.agentIds.add(String(d.id));
          const aname = d.name || d.id;
          liveAcc.agents.push({
            id: d.id, name: aname,
            type: d.type || 'Agent', summary: d.summary || '',
            // Real profile attributes — used to weave affinity edges between
            // related agents (same type/profession/country/interests) so the
            // graph reads as a network. Nodes stay 100% real; only the edges
            // are inferred from these attributes.
            country: d.country || '',
            profession: d.profession || '',
            department: d.department || '',
            node_id: d.node_id || '',
            interests: Array.isArray(d.interests) ? d.interests : [],
          });
          // Index by name so round_action's target_name can be resolved to a
          // node uuid (interactions reference the target by name, not id).
          liveAcc.agentByName.set(aname, `agent:${d.id}`);
          const total = liveAcc.agentsTargetTotal || liveAcc.agents.length;
          _setBoth(statA, kgA, total);
          if (liveAcc.agents.length % 5 === 1) {
            // Refresh legend each time we cross a 5-agent boundary so
            // new entity types get added without spamming on every event.
            const types = new Set();
            for (const a of liveAcc.agents) {
              if (a.type && !['Entity', 'Agent', 'Stakeholder', 'Role', 'Node'].includes(a.type)) {
                types.add(a.type);
              }
            }
            // Also pick up types from ontology (entity types live there too)
            for (const tname of liveAcc.ontologyTypes.keys()) types.add(tname);
            _renderLegend(el, [...types]);
          }
          canvasDirty = true;
        }
        break;
      case 'topic_classified':
        // Confirmed decision-core hierarchy — remember its unit/dept names so
        // agents spawned into those departments get the orange core highlight.
        _absorbCoreStructure(d.structure);
        break;
      case 'world_built':
        // The influence graph becomes THE knowledge graph on the canvas.
        liveAcc.world = { nodes: d.nodes || [], edges: d.edges || [] };
        canvasDirty = true;
        break;
      case 'round_progress':
        liveAcc.rounds = d.round || 0;
        // Also bump the round counter in zizi's sim phase header if present
        const rc = el.querySelector('#round-counter');
        if (rc) rc.textContent = String(liveAcc.rounds);
        break;
      case 'round_action': {
        liveAcc.actions += 1;
        _appendSimFeedAction(feedEl, d);
        // Turn a REAL interaction (agent d.agent_id acted on d.target_name)
        // into a real agent↔agent edge. This is what grows the live graph
        // into an organic network — active agents accrue edges and become
        // hubs, densely-interacting agents cluster — all from actual sim
        // behaviour, no synthetic padding. Only edges whose target resolves
        // to a spawned node are kept (targets beyond SHOW_CAP are dropped).
        const src = d.agent_id ? `agent:${d.agent_id}` : null;
        const tgt = d.target_name ? liveAcc.agentByName.get(d.target_name) : null;
        if (src && tgt && src !== tgt) {
          const key = src < tgt ? `${src}|${tgt}` : `${tgt}|${src}`;
          if (!liveAcc.agentEdgeKeys.has(key)) {
            liveAcc.agentEdgeKeys.add(key);
            liveAcc.agentEdges.push({
              from: src, to: tgt,
              relation: ACTION_LABELS[d.action_type] || 'interacted with',
            });
            // Edge pill is set from the RENDERED total (real + affinity) by
            // _cosmosRebuild, which this canvasDirty flag triggers — don't set
            // it here or it'd flash the smaller interaction-only count.
            canvasDirty = true;
          }
        }
        break;
      }
      case 'interaction_edges': {
        // Batches of REAL interactions streamed every poll during the run
        // (A follows/likes/comments on B). Both ends are agent NAMES; resolve
        // to uuids via agentByName and dedup unordered pairs so repeat
        // interactions between the same two agents don't stack thousands of
        // parallel edges. This densifies the live graph round-by-round.
        const incoming = Array.isArray(d.edges) ? d.edges : [];
        let added = 0;
        for (const e of incoming) {
          if (!e || !e.from_name || !e.to_name) continue;
          const s = liveAcc.agentByName.get(e.from_name);
          const t = liveAcc.agentByName.get(e.to_name);
          if (!s || !t || s === t) continue;
          const key = s < t ? `${s}|${t}` : `${t}|${s}`;
          if (liveAcc.agentEdgeKeys.has(key)) continue;
          liveAcc.agentEdgeKeys.add(key);
          liveAcc.agentEdges.push({
            from: s, to: t,
            relation: ACTION_LABELS[e.relation] || 'interacted with',
          });
          added++;
        }
        if (added) {
          // Edge pill set from RENDERED total by _cosmosRebuild (canvasDirty).
          canvasDirty = true;
        }
        break;
      }
      case 'log':
        break;
      case 'report_section_start': {
        // Kimi-style streaming: announce a section, then chunks will
        // append into the report stream host under the live timeline.
        const title = d.title || d.section_file || 'Section';
        _ensureReportStream(el);
        const stream = el.querySelector('#report-stream');
        if (stream) {
          // Mark previous section as complete (no longer "current") and
          // start a new active block.
          stream.querySelectorAll('.report-stream-block.is-active').forEach(b => {
            b.classList.remove('is-active');
          });
          const block = document.createElement('div');
          block.className = 'report-stream-block is-active';
          block.dataset.sectionFile = d.section_file || '';
          block.innerHTML = `
            <div class="report-stream-block__head">
              <span class="report-stream-block__pulse"></span>
              <span class="report-stream-block__title">${_escHtml(title)}</span>
              <span class="report-stream-block__caret">▍</span>
            </div>
            <div class="report-stream-block__body"></div>
          `;
          stream.appendChild(block);
          stream.scrollTop = stream.scrollHeight;
        }
        break;
      }
      case 'report_chunk': {
        // Append text to the currently-active block, simulating the
        // token-by-token output Kimi-style.
        const text = d.text || '';
        if (!text) break;
        _ensureReportStream(el);
        const stream = el.querySelector('#report-stream');
        if (stream) {
          const active = stream.querySelector('.report-stream-block.is-active .report-stream-block__body');
          if (active) {
            active.textContent += text;
            stream.scrollTop = stream.scrollHeight;
          }
        }
        break;
      }
      case 'report_section_end': {
        const stream = el.querySelector('#report-stream');
        if (stream) {
          stream.querySelectorAll('.report-stream-block.is-active').forEach(b => {
            b.classList.remove('is-active');
            const caret = b.querySelector('.report-stream-block__caret');
            if (caret) caret.remove();
            const pulse = b.querySelector('.report-stream-block__pulse');
            if (pulse) pulse.style.animation = 'none';
          });
        }
        break;
      }
      default:
        break;
    }

    // demo=kimi is a pure right-panel preview — keep the procedural
    // 300-node mock on the canvas instead of letting the live accumulator
    // (3 stakeholders + 3 ontology + ~8 agents = ~14 nodes) overwrite it.
    // We still want the timeline events to flow into liveTimeline above,
    // we just don't want the canvas to rebuild from sparse demo data.
    if (canvasDirty && !_agentsKimiDemoFromHash()) schedCanvasRebuild();
  });

  // ── Right-panel history restore ───────────────────────────────────────
  // Re-render a FINISHED run's saved timeline into the RIGHT PANEL ONLY —
  // the Kimi timeline (workflow steps) via liveTimeline.consumeEvent, and the
  // report stream via the same #report-stream DOM ops the live handler uses.
  //
  // Rendering is INSTANT, like opening a chat's message history: all events
  // paint synchronously in one pass (no per-event pacing, no fake "AI is
  // thinking" pulse) and the timeline ends on the same "Run complete" banner
  // the user saw when the run actually finished. History should read as a
  // record, not as a re-enactment.
  //
  // IMPORTANT: this deliberately does NOT go through the `loka:run-event`
  // handler and NEVER sets canvasDirty / calls schedCanvasRebuild / touches
  // produceData. The knowledge graph keeps rendering the already-loaded
  // customGraphData, completely unaffected. (An earlier version fed graph
  // events back through the live path and the force layout collapsed into a
  // ball — this one only replays right-panel events and ignores the rest.)
  async function _replayRightPanelHistory(runId) {
    const myToken = ++_replayToken;
    let events = [];
    try {
      const payload = await fetchRunTimeline(runId, 0);
      events = (payload && payload.events) || [];
    } catch (e) {
      console.warn('right-panel replay: fetchRunTimeline failed, skipping:', e);
      return false;
    }
    // A newer load started while we were fetching — abandon this replay.
    if (myToken !== _replayToken) return false;
    if (!events.length) return false;

    // Only these event types render into the right panel. Everything else
    // (agent_spawned, stakeholder_added, ontology_*, round_action, …) is a
    // GRAPH/feed event and is intentionally skipped here.
    const RIGHT_PANEL_TYPES = new Set([
      'node_started', 'node_completed', 'node_failed', 'log',
      'report_section_start', 'report_chunk', 'report_section_end',
    ]);

    // Synchronous render — the whole history paints in a single frame, so
    // the intermediate "thinking" indicator states consumeEvent bumps are
    // never visible; complete() below stops the indicator before paint.
    for (const evt of events) {
      const type = evt && evt.type;
      if (!RIGHT_PANEL_TYPES.has(type)) continue;
      const d = (evt && evt.data) || {};

      // Kimi timeline (workflow-step cards) — pure right-panel renderer,
      // contains no graph code.
      try { liveTimeline.consumeEvent(evt); } catch (_) { /* noop */ }

      // Report stream blocks — same DOM ops as the live handler's
      // report_section_* cases, inlined so we don't route through the
      // graph-touching handler.
      if (type === 'report_section_start') {
        const title = d.title || d.section_file || 'Section';
        _ensureReportStream(el);
        const stream = el.querySelector('#report-stream');
        if (stream) {
          stream.querySelectorAll('.report-stream-block.is-active').forEach(b => {
            b.classList.remove('is-active');
          });
          const block = document.createElement('div');
          block.className = 'report-stream-block is-active';
          block.dataset.sectionFile = d.section_file || '';
          block.innerHTML = `
            <div class="report-stream-block__head">
              <span class="report-stream-block__pulse"></span>
              <span class="report-stream-block__title">${_escHtml(title)}</span>
              <span class="report-stream-block__caret">▍</span>
            </div>
            <div class="report-stream-block__body"></div>
          `;
          stream.appendChild(block);
          stream.scrollTop = stream.scrollHeight;
        }
      } else if (type === 'report_chunk') {
        const text = d.text || '';
        if (text) {
          _ensureReportStream(el);
          const stream = el.querySelector('#report-stream');
          const active = stream && stream.querySelector('.report-stream-block.is-active .report-stream-block__body');
          if (active) {
            active.textContent += text;
            stream.scrollTop = stream.scrollHeight;
          }
        }
      } else if (type === 'report_section_end') {
        const stream = el.querySelector('#report-stream');
        if (stream) {
          stream.querySelectorAll('.report-stream-block.is-active').forEach(b => {
            b.classList.remove('is-active');
            const caret = b.querySelector('.report-stream-block__caret');
            if (caret) caret.remove();
            const pulse = b.querySelector('.report-stream-block__pulse');
            if (pulse) pulse.style.animation = 'none';
          });
        }
      }

    }

    // Terminal state: stop the thinking indicator, drop the "Connected ·
    // streaming" hint, and pin the same completion banner the live run
    // ended on — so the panel reads as settled history, not activity.
    try { liveTimeline.complete(true, 'Workflow complete.'); } catch (_) { /* noop */ }
    return true;
  }

  // ── Animation runner (Phase 1 — World Build) ──────────────────────────
  el._runAnimation = async () => {
    // Local preview of the live timeline (mock CustomEvents only).
    if (_agentsKimiDemoFromHash()) {
      const { rebuildKG } = await setupKG(el, modal);
      el._rebuildKG = rebuildKG;
      window.dispatchEvent(new CustomEvent('loka:run-started', {
        detail: { runId: 'demo-kimi', dag: null },
      }));
      await runKimiTimelineDemo({ stepMs: 400 });
      window.dispatchEvent(new CustomEvent('loka:run-completed', {
        detail: { runId: 'demo-kimi', status: { project_id: null } },
      }));
      return;
    }

    const { rebuildKG, nodeCount, edgeCount } = await setupKG(el, modal);
    el._rebuildKG = rebuildKG;

    // Real run in flight: skip the mock build animation; show an empty
    // timeline shell fed by backend events.
    if (progressiveRunActive) {
      _resetRightPanelToLive(el);
      liveTimeline.reset();
      liveTimeline.show();
      return;
    }

    // Loaded project (#agents?project=...): graph already hydrated — timeline
    // summary + enable launch; do not run the Taylor demo narrative.
    // `customGraphData` holds the stored bundle, BUT when a live-run timeline
    // was replayed into the canvas _loadProject sets customGraphData=null (the
    // accumulator drives the canvas instead). In that case a re-entry must
    // STILL take this ready branch — key off _loadedProjectId so a replayed
    // project doesn't fall through to the "No simulation running" empty state
    // on the second visit. Node/edge counts fall back to the header pills.
    const _hasStoredGraph = customGraphData && Array.isArray(customGraphData.nodes) && customGraphData.nodes.length;
    const _hasLoadedProject = !!_loadedProjectId;
    if (_hasStoredGraph || _hasLoadedProject) {
      // A real graph is on screen — the planning sparkles must not linger.
      // This path (loaded/prior project) bypasses schedCanvasRebuild, which is
      // where the sparkles normally retire, so clear them explicitly. Without
      // this, starting a NEW run after finishing one leaves the LokaWorld
      // ambience stuck over the already-built graph.
      planningActive = false;
      _hidePlanningSparkles();
      // reset() BEFORE show() — reset() ends by removing `is-visible` (it
      // hides the timeline root), so the old show-then-reset order rendered
      // everything appended below into an invisible container.
      liveTimeline.reset();
      liveTimeline.show();
      // Counts for the "Project loaded" line. customGraphData may be null
      // (timeline was replayed into the canvas), so prefer the reliable numbers
      // _loadProject stashed; then the stored graph; then the header pills.
      const _pillCount = (sel) => {
        const t = el.querySelector(sel)?.textContent || '';
        const n = parseInt(t.replace(/[^0-9]/g, ''), 10);
        return Number.isFinite(n) ? n : 0;
      };
      const rn = (_loadedCounts && _loadedCounts.nodes)
        || (_hasStoredGraph ? customGraphData.nodes.length : _pillCount('#kg-node-count'));
      const re = (_loadedCounts && _loadedCounts.edges)
        || (_hasStoredGraph && Array.isArray(customGraphData.edges)
              ? customGraphData.edges.length : _pillCount('#kg-edge-count'));
      let ra = (_loadedCounts && _loadedCounts.agents)
        || agentCategories.reduce((sum, c) => sum + (c.count || 0), 0);
      if (!ra) ra = _hasStoredGraph ? rn : (_pillCount('#kg-agent-count') || rn);
      liveTimeline.appendNarrative(
        `**Project loaded** — ${rn.toLocaleString()} nodes, ${re.toLocaleString()} edges, ~${ra.toLocaleString()} agents.`,
      );
      const fill = el.querySelector('#sim-progress-fill');
      const lbl = el.querySelector('#sim-progress-label');
      const pct = el.querySelector('#sim-progress-pct');
      if (fill) fill.style.width = '100%';
      if (lbl) lbl.textContent = 'Build complete';
      if (pct) pct.textContent = '100%';
      const phaseTagP = el.querySelector('#sim-phase-tag');
      const panelTitleP = el.querySelector('#sim-panel-title');
      const panelSubP = el.querySelector('#sim-panel-sub');
      if (phaseTagP) phaseTagP.textContent = 'Phase 1 — Ready';
      if (panelTitleP) panelTitleP.innerHTML = '<em>Sandbox</em> ready';
      if (panelSubP) panelSubP.textContent = 'World model loaded. Launch to open the simulation feed.';
      const btnP = el.querySelector('#btn-start-sim');
      if (btnP) {
        btnP.disabled = false;
        btnP.style.opacity = '1';
        btnP.style.pointerEvents = 'auto';
        btnP.classList.add('is-ready');
      }

      // Replay this project's saved generation history into the RIGHT PANEL
      // (report sections + workflow steps) if we have its run_id and haven't
      // already replayed it. Fire-and-forget: it runs alongside the panel
      // above and NEVER touches the graph. Skips silently on no run_id / no
      // saved history (old projects, share-link viewers).
      if (_loadedRunId && _loadedProjectId && _lastReplayedProject !== _loadedProjectId) {
        _lastReplayedProject = _loadedProjectId;
        _replayRightPanelHistory(_loadedRunId);
      }
      return;
    }

    // A run is being planned/started (main.js fired run-planning during our
    // await setupKG above): the run-planning handler already put the panel in
    // "Compiling the plan" — do NOT fall through to the empty state, or the
    // user sees "No simulation running" contradicting the live planning panel.
    if (planningActive || progressiveRunActive) {
      liveTimeline.show();
      const _emptyR = el.querySelector('#sim-empty');
      if (_emptyR) _emptyR.style.display = 'none';
      // setupKG just finished — if we're still planning, ensure the sparkles
      // ambience is up (covers the race where run-planning fired before the
      // KG wrapper existed and the earlier mount attempt no-op'd).
      if (planningActive && !progressiveRunActive) _showPlanningSparkles(el);
      return;
    }

    // No active run, no loaded project, no demo flag → render empty state.
    // The Taylor-Swift Singapore mock that used to play here (300+ nodes,
    // simulated build animation, fake stats) misled the user into thinking
    // the page had real content. Show a clear "No simulation running"
    // overlay with CTAs back to Scenario / Workbench instead.
    const emptyEl = el.querySelector('#sim-empty');
    if (emptyEl) {
      emptyEl.style.display = 'flex';
      const goNew = emptyEl.querySelector('#btn-sim-empty-new');
      const goWb = emptyEl.querySelector('#btn-sim-empty-wb');
      if (goNew && !goNew._wired) {
        goNew._wired = true;
        goNew.addEventListener('click', () => {
          window.dispatchEvent(new CustomEvent('loka:goto-scenario'));
        });
      }
      if (goWb && !goWb._wired) {
        goWb._wired = true;
        goWb.addEventListener('click', () => {
          window.dispatchEvent(new CustomEvent('loka:goto-dashboard'));
        });
      }
    }
    // Hide the right-panel timeline + clear the canvas-area counters
    // so the empty state isn't surrounded by stale "Build complete 100%"
    // labels from the mock template.
    liveTimeline.hide();
    ['#kg-node-count', '#kg-edge-count', '#kg-agent-count'].forEach(s => {
      const e = el.querySelector(s);
      if (e) e.textContent = '0';
    });
    const phaseEmpty = el.querySelector('#sim-kg-phase');
    if (phaseEmpty) phaseEmpty.textContent = 'No active run';
    const btnEmpty = el.querySelector('#btn-start-sim');
    if (btnEmpty) {
      btnEmpty.disabled = true;
      btnEmpty.style.opacity = '0.5';
      btnEmpty.style.pointerEvents = 'none';
    }
    return;
  };

  // Called by main.js EVERY time the Simulation screen is shown (unlike
  // _runAnimation, which only fires once, gated on _animated). This is the
  // choke-point that stops a PREVIOUS run's leftovers from lingering when the
  // user re-enters #agents with no live run — e.g. after cancelling a run and
  // navigating back, which used to show "World model assembled / 222 nodes"
  // and a stale LIVE-RUN timeline (the module-level liveAcc / timeline / DOM
  // were never cleared because _runAnimation was already spent).
  el._onActivate = () => {
    // The URL is the source of truth for whether there's anything live:
    //   #agents?project=<id> → a loaded project; _loadProject (+ main.js
    //     auto-hydrate) owns the graph, don't touch it.
    //   ?run=<id>           → a live-run context; the reattach path owns it.
    // A bare #agents with neither means "no active run".
    const hash = window.location.hash || '';
    let hasRunParam = false;
    try { hasRunParam = !!new URL(window.location.href).searchParams.get('run'); } catch (_) {}
    const urlHasContext = /[?&]project=/.test(hash) || hasRunParam;

    // If the URL says there IS a run/project, defer to the owning path
    // (live streaming or project load). BUT: on a REPEAT visit to an
    // already-loaded project (Report → Simulation → Report → Simulation),
    // goToScreen's auto-hydrate skips _loadProject (its _lastLoadedProjectId
    // dedupe guard fires) and _runAnimation won't re-run (_animated guard),
    // so nobody re-hides the "No simulation running" overlay that a prior
    // load-race left showing. Result: the empty state sits ON TOP of a
    // fully-loaded "Sandbox ready" panel (right panel says 122 nodes, centre
    // says "no run"). So when the URL's project is one we've ALREADY loaded,
    // reconcile the UI here instead of blindly returning.
    if (urlHasContext) {
      const pm = hash.match(/project=([^&]+)/);
      const urlPid = pm && pm[1] ? decodeURIComponent(pm[1]) : null;
      const alreadyLoaded = urlPid && _loadedProjectId === urlPid
        && !progressiveRunActive && !planningActive;
      if (alreadyLoaded) {
        // A real project is loaded — the empty overlay must not linger.
        const _emptyR = el.querySelector('#sim-empty');
        if (_emptyR) _emptyR.style.display = 'none';
        // Re-assert the "Sandbox ready" panel + graph. _runAnimation is
        // idempotent for a loaded project (its ready-branch just repaints the
        // panel and replays history once), and it re-hides the overlay too.
        if (el._runAnimation) { try { el._runAnimation(); } catch (_) {} }
      }
      return;
    }

    // URL is bare. If the module flags still say "live", that's a STALE
    // residue — a real live run always carries ?run= in the URL. So a bare
    // #agents + progressiveRunActive=true is contradictory and means a prior
    // run's state was never torn down (e.g. a cancelled/finished run whose
    // terminal event we missed). Fall through and scrub, rather than trust
    // the flag and return. (Without this, the "LIVE RUN / 222 nodes" ghost
    // survives because the early return protected it.)
    progressiveRunActive = false;
    planningActive = false;
    _activeRunId = null;

    // Wipe the previous run's residue so it doesn't masquerade as a
    // current world model.
    customGraphData = null;
    _loadedCounts = null;
    _loadedProjectId = null;
    resetLiveAcc();
    _hidePlanningSparkles();
    liveTimeline.reset();
    liveTimeline.hide();
    if (el._cosmosRebuild) { try { el._cosmosRebuild(); } catch (_) {} }

    // Reset the KG header + counters + right panel to the "no run" look.
    const phase = el.querySelector('#sim-kg-phase');
    if (phase) phase.textContent = 'No active run';
    ['#kg-node-count', '#kg-edge-count', '#kg-agent-count'].forEach(s => {
      const c = el.querySelector(s);
      if (c) c.textContent = '0';
    });
    const tag = el.querySelector('#sim-phase-tag');
    const title = el.querySelector('#sim-panel-title');
    const sub = el.querySelector('#sim-panel-sub');
    if (tag) tag.textContent = 'Idle';
    if (title) title.innerHTML = 'No simulation <em>running</em>';
    if (sub) sub.textContent = 'Start a run from the Scenario page to see the live world model here.';
    _setCancelBtnVisible(false);

    // Show the empty-state overlay + wire its CTAs (idempotent).
    const emptyEl = el.querySelector('#sim-empty');
    if (emptyEl) {
      emptyEl.style.display = 'flex';
      const goNew = emptyEl.querySelector('#btn-sim-empty-new');
      const goWb = emptyEl.querySelector('#btn-sim-empty-wb');
      if (goNew && !goNew._wired) {
        goNew._wired = true;
        goNew.addEventListener('click', () =>
          window.dispatchEvent(new CustomEvent('loka:goto-scenario')));
      }
      if (goWb && !goWb._wired) {
        goWb._wired = true;
        goWb.addEventListener('click', () =>
          window.dispatchEvent(new CustomEvent('loka:goto-dashboard')));
      }
    }
  };

  // Marker: the original mock-build animation that used to play here is
  // dead code now (gated above to never run without a real run). Keep
  // it commented-out below for reference; safe to delete in a cleanup
  // pass once we've shipped a couple of times without anyone missing it.
  el._runMockBuildAnimation_disabled = async () => {

    liveTimeline.show();
    liveTimeline.reset();

    const tag0 = el.querySelector('#sim-phase-tag');
    const title0 = el.querySelector('#sim-panel-title');
    const sub0 = el.querySelector('#sim-panel-sub');
    if (tag0) tag0.textContent = 'Phase 1 — World construction';
    if (title0) title0.innerHTML = 'Building <em>digital sandbox</em>';
    if (sub0) sub0.textContent = 'Demo scenario: the graph grows while steps stream here.';

    const animateStat = (statEl, target, suffix = '') => {
      if (!statEl) return;
      let v = 0;
      const step = Math.ceil(target / 40);
      const id = setInterval(() => {
        v = Math.min(v + step, target);
        statEl.textContent = v.toLocaleString() + suffix;
        if (v >= target) clearInterval(id);
      }, 40);
    };
    animateStat(el.querySelector('#stat-nodes'), nodeCount);
    animateStat(el.querySelector('#stat-edges'), edgeCount);

    for (const msg of kgLogMessages) {
      liveTimeline.appendNarrative(msg, { muted: true });
      await delay(160);
    }

    liveTimeline.consumeEvent({
      type: 'node_started',
      node_id: 'graph_construction',
      data: { name: 'Knowledge graph', tool: 'Zep (demo)' },
    });
    await delay(400);
    liveTimeline.consumeEvent({
      type: 'node_completed',
      node_id: 'graph_construction',
      data: { name: 'Knowledge graph' },
    });
    await delay(350);

    liveTimeline.appendNarrative(
      `**Agent population** — generating **${totalAgents.toLocaleString()}** synthetic profiles for the demo…`,
    );
    await delay(500);

    liveTimeline.consumeEvent({
      type: 'agents_total',
      node_id: 'profile_generation',
      data: { target: totalAgents, actual: totalAgents, shown: 300 },
    });
    await delay(300);

    const demoNames = ['Rachel Lim', 'Kevin Ng', 'Sarah Chen'];
    for (let i = 0; i < demoNames.length; i++) {
      liveTimeline.consumeEvent({
        type: 'agent_spawned',
        node_id: 'profile_generation',
        data: {
          id: `demo-${i}`,
          name: demoNames[i],
          type: i === 2 ? 'Tourist' : 'LocalFan',
          summary: 'Demo persona for UI preview.',
        },
      });
      await delay(120);
    }
    await delay(400);

    liveTimeline.appendNarrative('**Behaviour chain** — economic spillovers mapped (demo values).', { muted: true });
    for (const node of behaviorChain.slice(0, 6)) {
      liveTimeline.appendNarrative(`· ${node.icon} **${node.label}** — ${node.value}`, { muted: true });
      await delay(140);
    }

    await delay(400);
    animateStat(el.querySelector('#stat-agents'), totalAgents);

    const accEl = el.querySelector('#stat-accuracy');
    if (accEl) accEl.textContent = '0.94';

    const btn = el.querySelector('#btn-start-sim');
    if (btn) {
      btn.disabled = false;
      btn.style.opacity = '1';
      btn.style.pointerEvents = 'auto';
      btn.classList.add('is-ready');
    }
    // Real project graph is loaded — retire any planning ambience.
    planningActive = false;
    _hidePlanningSparkles();
    const phaseTag2 = el.querySelector('#sim-phase-tag');
    const panelTitle2 = el.querySelector('#sim-panel-title');
    const panelSub2 = el.querySelector('#sim-panel-sub');
    const fill2 = el.querySelector('#sim-progress-fill');
    const lbl2 = el.querySelector('#sim-progress-label');
    const pct2 = el.querySelector('#sim-progress-pct');
    if (phaseTag2) phaseTag2.textContent = 'Phase 1 — Ready';
    if (panelTitle2) panelTitle2.innerHTML = '<em>Sandbox</em> ready';
    if (panelSub2) panelSub2.textContent = 'World model assembled. Launch to begin the multi-agent simulation.';
    if (fill2) fill2.style.width = '100%';
    if (lbl2) lbl2.textContent = 'Build complete';
    if (pct2) pct2.textContent = '100%';
  };

  /**
   * Real-mode hook — fetch /api/project/<id>/data, swap the mutable agent
   * + simulation refs to the backend payload, and re-render the screen.
   *
   * Because peter-jim's agents.js uses its DOM template literal once at
   * mount time, we don't easily rebuild cards in place here — instead we
   * mark the screen unanimated and let _runAnimation play again with the
   * new data when the user next navigates to this screen. The KG canvas
   * auto-uses customGraphData via rebuildGraph().
   */
  // Rebuild the live-run graph by replaying the persisted timeline. The
  // stored a.graphData bundle only carries the Zep entity layer; the graph
  // the user watched during the run also had stakeholder roles, ontology
  // types, every agent, and real interaction edges — all preserved in the
  // run's timeline file. Feeding the same accumulator the live path uses
  // makes the reloaded canvas match what the run looked like.
  async function _replayTimelineIntoKg(runId) {
    if (!runId) return false;
    const { fetchRunTimeline } = await import('../lib/workflow_client.js');
    const tl = await fetchRunTimeline(runId, 0);
    const evs = (tl && tl.events) || [];
    if (!evs.some(ev => ev && ev.type === 'agent_spawned')) return false;
    resetLiveAcc();
    for (const ev of evs) {
      const d = (ev && ev.data) || {};
      switch (ev.type) {
        case 'stakeholder_added':
          liveAcc.stakeholders.push({ name: d.name, summary: d.summary });
          break;
        case 'ontology_entity_type':
          if (d.name && !liveAcc.ontologyTypes.has(d.name)) liveAcc.ontologyTypes.set(d.name, d);
          break;
        case 'ontology_relation_type':
          if (d.from && d.to) liveAcc.ontologyEdges.push(d);
          break;
        case 'topic_classified':
          // Same core-highlight path as the live run, so a replayed graph
          // keeps its orange decision-core cluster.
          _absorbCoreStructure(d.structure);
          break;
        case 'world_built':
          liveAcc.world = { nodes: d.nodes || [], edges: d.edges || [] };
          break;
        case 'agent_spawned':
          // Same id-dedup as the live handler: archived timelines can carry
          // the same agent twice (double backend emission), and replay must
          // not draw duplicates either.
          if (d.id && !liveAcc.agentIds.has(String(d.id))) {
            liveAcc.agentIds.add(String(d.id));
            const aname = d.name || d.id;
            liveAcc.agents.push({
              id: d.id, name: aname, type: d.type || 'Agent', summary: d.summary || '',
              country: d.country || '', profession: d.profession || '',
              department: d.department || '',
              node_id: d.node_id || '',
              interests: Array.isArray(d.interests) ? d.interests : [],
            });
            liveAcc.agentByName.set(aname, `agent:${d.id}`);
          }
          break;
        case 'round_action': {
          const src = d.agent_id ? `agent:${d.agent_id}` : null;
          const tgt = d.target_name ? liveAcc.agentByName.get(d.target_name) : null;
          if (src && tgt && src !== tgt) {
            const key = src < tgt ? `${src}|${tgt}` : `${tgt}|${src}`;
            if (!liveAcc.agentEdgeKeys.has(key)) {
              liveAcc.agentEdgeKeys.add(key);
              liveAcc.agentEdges.push({
                from: src, to: tgt,
                relation: ACTION_LABELS[d.action_type] || 'interacted with',
              });
            }
          }
          break;
        }
        default:
          break;
      }
    }
    return true;
  }

  el._loadProject = async (projectId) => {
    if (!projectId) return;
    // Hide the "No simulation running" empty-state overlay — we're
    // about to load a real project's data over it.
    const _emptyL = el.querySelector('#sim-empty');
    if (_emptyL) _emptyL.style.display = 'none';
    try {
      const data = await fetchProjectData(projectId);
      // Stash run_id + project id so _runAnimation's loaded-project branch
      // can replay this run's saved history into the RIGHT PANEL. run_id is
      // null for projects predating run_id tracking → replay simply skips.
      _loadedRunId = data.run_id || null;
      _loadedProjectId = projectId;
      const a = data.agents || {};
      const s = data.simulation || {};

      if (Array.isArray(a.agentCategories) && a.agentCategories.length) {
        agentCategories = a.agentCategories;
      }
      if (Array.isArray(a.behaviorChain) && a.behaviorChain.length) {
        behaviorChain = a.behaviorChain;
      }
      if (Array.isArray(a.kgLogMessages) && a.kgLogMessages.length) {
        kgLogMessages = a.kgLogMessages;
      }
      if (a.graphData && Array.isArray(a.graphData.nodes) && a.graphData.nodes.length) {
        customGraphData = a.graphData;
      }
      // Prefer the FULL live-run graph (timeline replay) over the sparse
      // stored bundle whenever the run's timeline is still on disk.
      try {
        const replayRunId = data.run_id
          || new URLSearchParams(window.location.search).get('run');
        if (await _replayTimelineIntoKg(replayRunId)) {
          customGraphData = null;   // canvas renders from the replayed accumulator
        } else {
          // no timeline for THIS project — clear any stale accumulator from a
          // previous run so the canvas falls back to this project's stored graph
          resetLiveAcc();
        }
      } catch (err) {
        console.warn('timeline replay skipped (using stored graph):', err);
        resetLiveAcc();
      }

      if (Array.isArray(s.simulationPosts) && s.simulationPosts.length) {
        simulationPosts = s.simulationPosts;
      }
      if (Array.isArray(s.metricsTimeline) && s.metricsTimeline.length) {
        metricsTimeline = s.metricsTimeline;
      }
      if (s.metricsBaseline && typeof s.metricsBaseline === 'object') {
        metricsBaseline = s.metricsBaseline;
      }

      // ── Hydrate header stats from real data ─────────────────────────
      // Without this the static demo path would leave "0 edges / 0 agents"
      // (or the Taylor mock counts of 1012/1241/202) on screen even when
      // a real project was loaded.
      const realNodes = a.graphData?.nodes?.length || 0;
      const realEdges = a.graphData?.edges?.length || 0;
      // Agent count: prefer the explicit count from agentCategories, then
      // fall back to summing per-category counts, simulation/profile counts,
      // and finally to graphData node count (lite path doesn't ship
      // agentCategories so this is what saves real-project displays from
      // showing "0 agents").
      let realAgents = 0;
      if (Array.isArray(a.agentCategories) && a.agentCategories.length) {
        realAgents = a.agentCategories.reduce(
          (n, c) => n + (c.count || (Array.isArray(c.agents) ? c.agents.length : 0)),
          0
        );
      }
      if (!realAgents && typeof data.simulation?.agentCount === 'number') {
        realAgents = data.simulation.agentCount;
      }
      if (!realAgents && typeof data.profileCount === 'number') {
        realAgents = data.profileCount;
      }
      // Last resort: the lite-path synthesized graphData has one node per
      // visible agent. Better than displaying 0.
      if (!realAgents && realNodes) {
        realAgents = realNodes;
      }

      // Stash reliable counts for _runAnimation's "Project loaded" narrative —
      // it can't trust customGraphData (nulled after timeline replay) or the
      // pills (may not be repainted yet on a re-entry).
      _loadedCounts = { nodes: realNodes, edges: realEdges, agents: realAgents };

      const setStat = (sel, n) => {
        const e = el.querySelector(sel);
        if (e) e.textContent = (n || 0).toLocaleString();
      };
      setStat('#stat-nodes', realNodes);
      setStat('#stat-edges', realEdges);
      setStat('#stat-agents', realAgents);

      // Re-render the bottom-left legend so it only shows entity types
      // actually present in this project's KG (not the static 5 default
      // types or all 17 keys from DARK_ENTITY_COLORS).
      try {
        const presentTypes = new Set();
        const GENERIC = new Set(['Entity', 'Agent', 'Stakeholder', 'Role', 'Node']);
        for (const n of (a.graphData?.nodes || [])) {
          const labels = n.labels || n.label_list || [];
          // Prefer specific labels
          const specific = labels.find(l => !GENERIC.has(l));
          if (specific) {
            presentTypes.add(specific);
          } else {
            // Try to derive from node name like "MediaOutlet #1"
            const name = n.name || '';
            if (name.includes(' #')) {
              const head = name.split(' #', 1)[0].trim();
              if (head) presentTypes.add(head);
            } else if (labels[0]) {
              presentTypes.add(labels[0]);
            }
          }
        }
        _renderLegend(el, [...presentTypes]);
      } catch (e) {
        console.warn('legend render failed:', e);
      }

      // Round counter — show final round count instead of "0/120"
      const roundCounter = el.querySelector('#round-counter');
      const totalRounds = (s.metricsTimeline || []).length;
      if (roundCounter && totalRounds > 0) {
        roundCounter.textContent = String(totalRounds);
      }

      // Force the KG canvas to rebuild with the new customGraphData.
      // The ResizeObserver already calls rebuildGraph on size change;
      // we trigger a manual rebuild via a fake size tick.
      const wrap = el.querySelector('#kg-wrap');
      if (wrap) {
        wrap.style.transition = 'none';
        // nudge a reflow
        wrap.offsetHeight;
      }
      if (el._cosmosRebuild) el._cosmosRebuild();
      // Mark screen unanimated so main.js replays _runAnimation on next nav
      el._animated = false;

      // ── Right-panel history replay (RIGHT PANEL ONLY) ────────────────
      // Fire directly from here rather than relying on _runAnimation's
      // loaded-project branch: that branch runs 300ms after navigation,
      // BEFORE this async fetch resolves, so on a fresh page load
      // _loadedRunId was still null there and the replay never started.
      // Guards:
      //   - not during a live run (progressiveRunActive)
      //   - not for the run the user just watched live (run-completed
      //     listener pre-marks that project in _lastReplayedProject)
      //   - once per project per session (same dedupe the branch uses)
      if (_loadedRunId && !progressiveRunActive && _lastReplayedProject !== projectId) {
        _lastReplayedProject = projectId;
        // On a fresh page load, _runAnimation's empty-state branch ran at
        // +300ms (before this fetch resolved) and left "No simulation
        // running" chrome behind: the #sim-empty overlay, zeroed kg pills,
        // "No active run" header, hidden timeline. Undo all of it now that
        // we know this URL points at a real completed project.
        const emptyOv = el.querySelector('#sim-empty');
        if (emptyOv) emptyOv.style.display = 'none';
        const kgPhaseR = el.querySelector('#sim-kg-phase');
        if (kgPhaseR) kgPhaseR.textContent = 'World model assembled';
        const _pill = (sel, v) => {
          const p = el.querySelector(sel);
          if (p) p.textContent = (v || 0).toLocaleString();
        };
        _pill('#kg-node-count', realNodes);
        _pill('#kg-edge-count', realEdges);
        _pill('#kg-agent-count', realAgents);
        // ORDER MATTERS: reset() ends with `root.classList.remove('is-visible')`
        // (it hides the timeline), so show() must come AFTER reset — the
        // reverse order renders the whole replay into a hidden container.
        liveTimeline.reset();
        liveTimeline.show();
        // Panel chrome mirrors the loaded-project branch's "ready" state so
        // the header reads settled while the timeline below tells the story.
        const fillR = el.querySelector('#sim-progress-fill');
        const lblR = el.querySelector('#sim-progress-label');
        const pctR = el.querySelector('#sim-progress-pct');
        if (fillR) fillR.style.width = '100%';
        if (lblR) lblR.textContent = 'Build complete';
        if (pctR) pctR.textContent = '100%';
        const tagR = el.querySelector('#sim-phase-tag');
        const titleR = el.querySelector('#sim-panel-title');
        const subR = el.querySelector('#sim-panel-sub');
        if (tagR) tagR.textContent = 'Phase 1 — Ready';
        if (titleR) titleR.innerHTML = '<em>Sandbox</em> ready';
        if (subR) subR.textContent = 'World model loaded. Launch to open the simulation feed.';
        const btnR = el.querySelector('#btn-start-sim');
        if (btnR) {
          btnR.disabled = false;
          btnR.style.opacity = '1';
          btnR.style.pointerEvents = 'auto';
          btnR.classList.add('is-ready');
        }
        _replayRightPanelHistory(_loadedRunId);
      }
    } catch (err) {
      console.warn('agents._loadProject failed:', err);
    }
  };

  // Themed demo KG — drives the knowledge graph from a per-use-case dataset
  // (src/data/use_case_demos.js) so the graph shows THIS case's entities
  // instead of the Taylor Swift snapshot. Sets customGraphData + stats and
  // forces a rebuild, mirroring the tail of _loadProject.
  el._loadDemoKG = (kg) => {
    if (!kg || !Array.isArray(kg.nodes)) return;
    customGraphData = { nodes: kg.nodes, edges: Array.isArray(kg.edges) ? kg.edges : [] };
    const nodeCount = customGraphData.nodes.length;
    const edgeCount = customGraphData.edges.length;
    const setStat = (sel, v) => { const x = el.querySelector(sel); if (x) x.textContent = String(v); };
    setStat('#stat-nodes', nodeCount);
    setStat('#stat-edges', edgeCount);
    setStat('#stat-agents', nodeCount);
    const wrap = el.querySelector('#kg-wrap');
    if (wrap) { wrap.style.transition = 'none'; wrap.offsetHeight; }
    if (el._cosmosRebuild) el._cosmosRebuild();
    el._animated = false;
  };

  return el;
}

// ─── KG Canvas Setup ─────────────────────────────────────────────────────
async function setupKG(el, modal) {
  const wrapper = el.querySelector('.sandbox-kg-wrap');
  const canvas  = el.querySelector('#kg-canvas');
  // 3d-force-graph manages its own renderer/canvas, so swap the legacy
  // <canvas> for an empty <div> host with the same id.
  const host = document.createElement('div');
  host.id = 'kg-canvas';
  host.style.cssText = 'position:absolute;inset:0;width:100%;height:100%';
  if (canvas) canvas.replaceWith(host); else wrapper.appendChild(host);

  const { mount3DGraph } = await import('./kg-3d.js');

  // Data producer — Cosmograph asks for it on every rebuild.
  // Priority:
  //   1. progressiveRunActive: ALWAYS use the live accumulator (real
  //      stakeholders / types / agents from timeline events). Empty
  //      stub at start; grows as events flow in. NEVER mock.
  //   2. customGraphData (real Zep payload from a loaded project)
  //   3. demo=kimi URL flag: explicit demo / preview mode
  //   4. otherwise: empty (an empty-state overlay sits on top — see
  //      _ensureSimulationEmptyState elsewhere in this module). The
  //      Taylor Swift `generateDenseKG()` mock is now gated behind the
  //      demo flag only; navigating to /#agents without a run no longer
  //      shows fake 300-node Singapore data.
  function produceData() {
    const W = wrapper.clientWidth || 800;
    const H = wrapper.clientHeight || 600;
    if (progressiveRunActive) {
      // REAL data only — no densify/padding. The graph fills up honestly as
      // the run generates agents. The backend draws one node per generated
      // agent (Agent population, 5–10000), clamped to 2400 for render
      // performance — matched by the maxNodes: 2400 below.
      const live = _liveAccToGraphData();
      const adapted = buildKgFromCustomGraph(live, W, H, { maxNodes: 2400 });
      return adapted && adapted.nodes.length
        ? { nodes: adapted.nodes, edges: adapted.edges }
        : { nodes: [], edges: [] };
    }
    // Planning phase: the 3D graph stays empty (dark) — a tsparticles sparkles
    // field is layered ON TOP as the "world model forming" ambience instead
    // (see the loka:run-planning handler). Keeps the two effects decoupled.
    // Do NOT fall through to customGraphData here: while planning a brand-new
    // run, customGraphData may still hold a previously-loaded project's graph,
    // which would flash the old nodes under the sparkles.
    if (planningActive) {
      return { nodes: [], edges: [] };
    }
    // Not planning, not running: this is a loaded, completed project. Prefer
    // the replayed live-run accumulator (full graph: stakeholders + types +
    // agents + interactions) over the sparse stored Zep bundle.
    const replayed = _liveAccToGraphData();
    if (replayed.nodes.length) {
      const adaptedReplay = buildKgFromCustomGraph(replayed, W, H, { maxNodes: 2400 });
      if (adaptedReplay && adaptedReplay.nodes.length) {
        return { nodes: adaptedReplay.nodes, edges: adaptedReplay.edges };
      }
    }
    const fromCustom = customGraphData ? buildKgFromCustomGraph(customGraphData, W, H) : null;
    if (fromCustom && fromCustom.nodes.length) {
      return { nodes: fromCustom.nodes, edges: fromCustom.edges };
    }
    if (_agentsKimiDemoFromHash()) {
      const data = generateDenseKG(W, H);
      return { nodes: data.nodes, edges: data.edges };
    }
    // No run, no project, no demo flag — render empty graph. An overlay
    // shown by _ensureSimulationEmptyState gives the user a clear "no
    // run" message + CTAs back to Scenario or Workbench.
    return { nodes: [], edges: [] };
  }

  // theme:'sim' → case-hero layout/framing (fitCore centre-dense view, tiered
  // labels, hover focus) while keeping the per-entity-type node colours.
  const cosmos = mount3DGraph(host, modal, produceData, { theme: 'sim' });
  el._cosmosRebuild = () => {
    cosmos.rebuild();
    // Real data now (no padding) → the graph's own counts are honest, so keep
    // the pills in sync with what's actually on the canvas.
    const data = produceData();
    if (progressiveRunActive && data.nodes.length) {
      const nc = el.querySelector('#kg-node-count');
      const ec = el.querySelector('#kg-edge-count');
      if (nc) nc.textContent = data.nodes.length.toLocaleString();
      if (ec) ec.textContent = data.edges.length.toLocaleString();
    }
  };

  // Live counts that follow the growth animation (not the final dataset).
  let liveNodeCount = 0;
  let liveEdgeCount = 0;
  function paintStats() {
    const nc = el.querySelector('#kg-node-count');
    const ec = el.querySelector('#kg-edge-count');
    const ac = el.querySelector('#kg-agent-count');
    // Planning phase: the dust field is ambience, NOT data. Show a dash so the
    // pills never claim "34 agents" before the run has actually produced any.
    if (planningActive && !progressiveRunActive) {
      if (nc) nc.textContent = '—';
      if (ec) ec.textContent = '—';
      if (ac) ac.textContent = '—';
      return;
    }
    if (nc) nc.textContent = liveNodeCount;
    if (ec) ec.textContent = liveEdgeCount;
    // Agent count: prefer the legacy hidden #stat-agents value (set by
    // _loadProject from the real profileCount), fall back to total node
    // count. The previous logic counted only nodes typed 'Person', which
    // produced surprising numbers like "5" when the simulation actually
    // had 200 agents across many entity types.
    if (ac) {
      const stat = el.querySelector('#stat-agents');
      const fromStat = stat ? parseInt((stat.textContent || '').replace(/\D/g, ''), 10) : 0;
      const data = produceData();
      ac.textContent = (fromStat && !Number.isNaN(fromStat)) ? fromStat : data.nodes.length;
    }
  }
  paintStats();

  // Panel / window resize — 3D host has its own observer, but the outer
  // .sandbox-kg-wrap also changes (splitter drag). Keep graph dimensions in sync.
  function syncCanvasSize() {
    if (cosmos && typeof cosmos.resize === 'function') cosmos.resize();
  }

  // Kick off the growth animation. Stats + KG phase chip update live.
  function startGrowth(durationMs) {
    cosmos.grow({
      totalDurationMs: durationMs ?? 9000,
      seedCount: 8,
      batchInterval: 200,
      onProgress: (p, nShown, eShown) => {
        liveNodeCount = nShown;
        liveEdgeCount = eShown;
        paintStats();
        const phaseEl = el.querySelector('#sim-kg-phase');
        if (phaseEl) {
          if (p < 1) {
            phaseEl.innerHTML = `Building world model<span style="opacity:0.5">…</span>`;
          } else {
            phaseEl.textContent = 'World model assembled';
          }
        }
      },
    });
  }
  el._startKgGrowth = startGrowth;
  // Auto-grow at mount ONLY when there's already data to reveal (loaded
  // project / demo). For a fresh live run the graph is still empty here —
  // schedCanvasRebuild fires the grow-in when the run's first data lands, so
  // growing now would just animate an empty set (and cause a later pop-in).
  if (produceData().nodes.length) startGrowth();

  // Public rebuild fn — used by the Refresh button and by the
  // _loadProject hook to swap in a real graph once it's fetched.
  // Re-runs the growth animation from scratch on the new data.
  function rebuildKG() {
    syncCanvasSize();
    liveNodeCount = 0;
    liveEdgeCount = 0;
    paintStats();
    startGrowth();
  }

  // Resize tracking — Cosmograph handles its own canvas sizing once
  // mounted, but we still want to refit when the panel is collapsed /
  // expanded.
  const ro = new ResizeObserver(() => { syncCanvasSize(); });
  ro.observe(wrapper);

  // Expose programmatic zoom for the +/- buttons in the chrome.
  el._zoomKG  = (factor) => cosmos.zoom(factor);
  el._resetKG = () => cosmos.reset();
  // Slow orbit — used to animate the planning-phase ambient cloud.
  el._startKgAutoRotate = () => {
    try { if (cosmos.startAutoRotate) cosmos.startAutoRotate(60); } catch {}
  };

  return { rebuildKG, nodeCount: produceData().nodes.length, edgeCount: produceData().edges.length };
}
