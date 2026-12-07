// kg-3d.js — 3D force-directed knowledge graph (text-node style).
//
// Mirrors the public API of mountCosmosGraph in kg-cosmos.js so agents.js
// can swap the renderer without touching the surrounding chrome.
//
// Visual: each node is a SpriteText (label + per-type color). Edges are
// thin grey lines. Camera uses the default orbit controls; click a node
// to open the existing showNodeDetail modal.

// IMPORTANT: 3d-force-graph (via three-render-objects' UMD bundle that Vite
// optimizeDeps picks) uses `window.THREE` as a hardcoded fallback that *omits*
// `Timer` (added in r170). Without exposing the real three on window first,
// `new three$1.Timer()` throws on init. We do the assignment in three-shim.js,
// which is imported BEFORE 3d-force-graph below — ES module evaluation
// guarantees its body runs before the next import is resolved, so by the time
// 3d-force-graph reads `window.THREE`, the full namespace is already there.
import './three-shim.js';
import ForceGraph3D from '3d-force-graph';
import SpriteText from 'three-spritetext';
import { showNodeDetail } from '../components/agent-modal.js';

// Catppuccin Mocha — perceptually balanced pastel palette, designed
// specifically for dark backgrounds. Same lightness across hues so no
// single color screams; harmonious as a set.
// https://catppuccin.com/palette
const ENTITY_COLORS = {
  Person:      '#F38BA8', // pink — warm coral
  Company:     '#89B4FA', // blue — clear sapphire
  Entity:      '#A6E3A1', // green — mint
  GovAgency:   '#CBA6F7', // mauve — refined purple
  MediaOutlet: '#F9E2AF', // yellow — soft gold
  Venue:       '#94E2D5', // teal — for venues, distinct from entity-green
  Sector:      '#74C7EC', // sapphire
  Event:       '#B4BEFE', // lavender
  Policy:      '#FAB387', // peach
  Asset:       '#F9E2AF',
  LocalFan:    '#FACC15',
  Tourist:     '#FB923C',
  HospitalityAsset: '#FAB387',
};
const FALLBACK_COLOR = '#A6ADC8'; // Catppuccin Subtext0 — neutral grey-blue

function colorOf(node) {
  if (node.color && /^#[0-9a-f]{3,8}$/i.test(node.color)) return node.color;
  return ENTITY_COLORS[node.type] || FALLBACK_COLOR;
}

// ── Gold "brand" theme (used by the Hero graph via opts.theme = 'gold') ──────
// A warm gold→bronze ramp keyed off node degree so hubs read as bright gold and
// leaves as dim bronze — cohesive with the page's gold basis, no rainbow types.
const GOLD_TIERS = ['#F4E2B0', '#E7C878', '#D4B872', '#C2A15A', '#A9853F', '#8C6E38'];
function goldColorOf(node) {
  const d = node._deg || 0;
  // more connections → brighter/higher tier
  const t = d >= 12 ? 0 : d >= 8 ? 1 : d >= 5 ? 2 : d >= 3 ? 3 : d >= 1 ? 4 : 5;
  return GOLD_TIERS[t];
}
const THEMES = {
  gold: {
    background: '#0B111C',
    colorOf: goldColorOf,
    // Ambient edges kept faint (Obsidian-style restraint) — brightness is
    // reserved for the hover/selection highlight moment.
    linkDim: 'rgba(194,161,90,0.15)',
    linkCore: 'rgba(212,184,114,0.6)',
    linkSel: 'rgba(244,226,176,0.95)',
    linkFar: 'rgba(140,110,56,0.05)',
    particle: 'rgba(255,240,205,1)',
    nodeDim: '#39404f', // non-neighbour spheres while a node is focused
    // Fit padding for the framed Hero screen. Was 20, which zoomed the camera
    // INSIDE the cluster once the graph grew past its first-batch bounding box
    // (giant out-of-focus spheres + one label filling the frame). 70 keeps the
    // whole grown graph inside the frustum with a little air.
    fitPad: 70,
  },
  // Simulation theme — inherits ALL of gold's LAYOUT/FRAMING/interaction wins
  // (fitCore camera on the dense core instead of the flat ring, tiered labels
  // so only hubs are labelled, neighbourhood focus on hover, degree-scaled
  // hubs) but KEEPS the multicolour per-entity-type node colours (colorOf),
  // not the gold ramp. So the simulation graph reads like the case hero —
  // centre-dense, radiating — while its Person/Gov/Media/… colours stay.
  sim: {
    background: '#14161D',
    colorOf,                                   // per-type multicolour, unchanged
    // Cool neutral links to match the multicolour palette (gold would clash).
    linkDim: 'rgba(186,194,222,0.16)',
    linkCore: 'rgba(186,194,222,0.42)',
    linkSel: 'rgba(230,236,255,0.9)',
    linkFar: 'rgba(186,194,222,0.05)',
    particle: 'rgba(230,236,255,0.95)',
    nodeDim: '#3a3f4a',
    fitPad: 70,
  },
};

// densifyKG pads the graph with clone nodes ("Ministry of Finance II", "…III").
// They should render as anonymous spheres — a labelled clone reads as a data bug.
const CLONE_NAME_RE = /\s(?:II|III|IV|V|VI)$/;

/**
 * Mount a 3d-force-graph instance inside a container <div>.
 * @param {HTMLElement} container  Empty div the canvas will fill.
 * @param {HTMLElement} modal      Pre-built agent-detail overlay.
 * @param {() => {nodes:Array, edges:Array}} getData
 */
export function mount3DGraph(container, modal, getData, opts = {}) {
  // Optional theme (default = the shared multi-colour Catppuccin look, so Live
  // Demo / agents pages are unchanged). Hero passes theme:'gold'.
  const theme = THEMES[opts.theme] || null;
  const nodeColor = theme ? theme.colorOf : colorOf;
  let lastNodes = [];
  let lastLinks = [];
  // ID of the currently-clicked node — drives link highlighting + dimming.
  // Cleared on background click. Read by the linkColor / linkWidth / particle
  // callbacks below, so a single Graph.refresh() repaints the whole network.
  let selectedId = null;
  // Hovered node — same highlight pipeline as click, but transient (Obsidian-
  // style neighbourhood highlight). Hover wins over selection while active.
  let hoverId = null;
  let lastHoverNode = null; // for restoring its label's tier visibility
  // id → Set(neighbour ids), rebuilt whenever the data is adapted.
  let nbrMap = new Map();

  // Whether a node shows its text label by default in tiered (theme) mode.
  // Ordinary Members (showLabel: false, or unlabelled Member dots) stay clean
  // spheres until hovered so dense crowd clusters never plaster "#360" IDs
  // across the nebula; real hubs (core: true or high-degree orgs/groups) stay
  // labelled at rest and remain labelled after hover-out.
  const isDefaultLabeled = (n) => {
    if (!n) return false;
    if (n.showLabel === false) return false;
    if (n.core) return true;
    if (n.type === 'Member' && !n.label) return false;
    return (n._deg || 0) >= 8;
  };

  // The id whose neighbourhood is currently focused (hover beats selection),
  // and whether a node is inside that neighbourhood.
  const focusId = () => hoverId || selectedId;
  const inFocus = (id) => {
    const f = focusId();
    if (!f) return true;
    if (id === f) return true;
    const s = nbrMap.get(f);
    return !!(s && s.has(id));
  };

  // Adapt our { nodes, edges } shape to ForceGraph3D's { nodes, links }.
  function adapt(nodes, edges) {
    const idSet = new Set(nodes.map(n => n.id));
    const links = edges
      .filter(e => idSet.has(e.from) && idSet.has(e.to))
      .map(e => ({ source: e.from, target: e.to, label: e.label }));
    const deg = {};
    nbrMap = new Map();
    links.forEach(l => {
      deg[l.source] = (deg[l.source] || 0) + 1;
      deg[l.target] = (deg[l.target] || 0) + 1;
      if (!nbrMap.has(l.source)) nbrMap.set(l.source, new Set());
      if (!nbrMap.has(l.target)) nbrMap.set(l.target, new Set());
      nbrMap.get(l.source).add(l.target);
      nbrMap.get(l.target).add(l.source);
    });
    // Carry over the LIVE positions of nodes ForceGraph is already
    // displaying. Incremental updates (agent_spawned streaming) call
    // adapt()+graphData() repeatedly; if we hand back fresh position-less
    // node objects each time, ForceGraph resets every existing node to the
    // origin and re-lays-out the WHOLE graph — the "regenerates on every new
    // node" flicker. By copying x/y/z (+ velocities) from the current graph
    // onto same-id nodes, existing nodes stay put and only genuinely-new
    // nodes fall in from the origin.
    const prevPos = new Map();
    try {
      const cur = Graph && Graph.graphData ? Graph.graphData() : null;
      for (const pn of (cur && cur.nodes) || []) {
        if (pn && pn.id != null && pn.x != null) prevPos.set(pn.id, pn);
      }
    } catch (_) {}
    const ggNodes = nodes.map(n => {
      // Drop any incoming layout fields (the live accumulator's objects have
      // none anyway) then re-apply the previous frame's resolved position.
      const { x, y, z, vx, vy, vz, fx, fy, fz, ...rest } = n;
      const out = { ...rest, _deg: deg[n.id] || 0 };
      const prev = prevPos.get(n.id);
      if (prev) {
        out.x = prev.x; out.y = prev.y; out.z = prev.z;
        out.vx = prev.vx; out.vy = prev.vy; out.vz = prev.vz;
      }
      return out;
    });
    return { nodes: ggNodes, links };
  }

  const Graph = ForceGraph3D()(container)
    // Tinted dark slate — slight cool cast keeps it from looking like a
    // black hole, still neutral enough that node colors stay accurate.
    .backgroundColor(opts.background || (theme ? theme.background : '#14161D'))
    .showNavInfo(false)
    // Disable per-node drag — text sprites have wide invisible hitboxes that
    // hijacked empty-space drags and stopped camera rotation. Click still
    // works (it opens the detail modal); drag is now camera-only.
    .enableNodeDrag(false)
    .nodeRelSize(3)
    .nodeOpacity(0.95)
    .nodeResolution(10)
    // Neighbourhood focus: while a node is hovered/selected, everything outside
    // its 1-hop neighbourhood drops to a dim slate so the local structure pops.
    .nodeColor((n) => (inFocus(n.id) ? nodeColor(n) : (theme ? theme.nodeDim : '#3a3f4a')))
    // Scale the default sphere by degree — hubs become visibly bigger dots.
    .nodeVal((n) => 1 + (n._deg || 0) * 0.6)
    // Keep the default sphere AND layer our text label on top.
    .nodeThreeObjectExtend(true)
    .nodeThreeObject((node) => {
      const text = node.label || node.name || node.id || '';
      // Clone nodes (densifyKG padding) stay label-less — sphere only.
      if (CLONE_NAME_RE.test(text)) return undefined;
      // "SovereignWealthFund" → "Sovereign Wealth Fund" (display only).
      const spaced = text
        .replace(/[_-]+/g, ' ')
        .replace(/([a-z\d])([A-Z])/g, '$1 $2')
        .replace(/([A-Z]+)([A-Z][a-z])/g, '$1 $2');
      const display = spaced.length > 26 ? spaced.slice(0, 25) + '…' : spaced;
      const deg = node._deg || 0;
      const isHub = isDefaultLabeled(node);
      const sprite = new SpriteText(display);
      sprite.color = nodeColor(node);
      sprite.fontFace = 'Inter Tight, system-ui, sans-serif';
      // High canvas resolution → sharp text after the sprite is scaled up
      // in world space. Anything below ~120 looked blurry on retina.
      sprite.fontSize = 160;
      sprite.fontWeight = isHub ? '700' : '500';
      // No background chip — the previous near-opaque slab got upscaled
      // along with the canvas and showed as black rectangles around hubs.
      sprite.backgroundColor = false;
      // Tight padding in world units so the canvas hugs the glyphs.
      sprite.padding = 0.3;
      sprite.borderRadius = 0;
      sprite.material.transparent = true;
      sprite.material.depthWrite = false;
      sprite.renderOrder = 10;
      // Keep perspective attenuation for everyone — sharper, no fixed-screen
      // upscale that turned hubs into pixel mush. Hubs just get a bigger
      // world-unit textHeight so they still read as cluster anchors.
      const sphereRadius = 3 * Math.cbrt(1 + deg * 0.6);
      // Refined hub label scale so small graphs stay delicate (no giant text)
      // while dense 100+ node hubs still read clearly as cluster anchors.
      sprite.textHeight = isHub
        ? Math.max(4.4, Math.min(8.2, 4.4 + Math.sqrt(deg) * 0.55))
        : Math.max(2, Math.min(4.2, 2 + Math.sqrt(deg) * 0.32));
      sprite.position.set(0, sphereRadius + sprite.textHeight * 0.6 + 1.0, 0);
      // Tiered labels (gold/sim theme): only hub labels show by default; the
      // rest appear on hover (Obsidian-style progressive disclosure). Sprite
      // ref kept on the node so hover can flip visibility without re-raster.
      if (theme) sprite.visible = isHub;
      node.__label = sprite;
      return sprite;
    })
    // Warm-white hairlines on the charcoal bg — visible enough to trace
    // structure without competing with the colored nodes.
    .linkColor((l) => {
      // Edge palette: theme overrides (gold) else Catppuccin (Subtext1 ambient,
      // Peach for selection/core). Hover focus uses the same pipeline as click.
      const f = focusId();
      if (f) {
        const sId = l.source?.id ?? l.source;
        const tId = l.target?.id ?? l.target;
        if (sId === f || tId === f) return theme ? theme.linkSel : 'rgba(250,179,135,0.95)';
        return theme ? theme.linkFar : 'rgba(186,194,222,0.06)';
      }
      if (l.coreLink) return theme ? theme.linkCore : 'rgba(250,179,135,0.7)';
      return theme ? theme.linkDim : 'rgba(186,194,222,0.26)';
    })
    .linkWidth((l) => {
      const f = focusId();
      if (f) {
        const sId = l.source?.id ?? l.source;
        const tId = l.target?.id ?? l.target;
        return (sId === f || tId === f) ? 1.6 : 0.3;
      }
      return l.coreLink ? 1.0 : 0.4;
    })
    .linkOpacity(0.85)
    .linkDirectionalParticles((l) => {
      const f = focusId();
      if (f) {
        const sId = l.source?.id ?? l.source;
        const tId = l.target?.id ?? l.target;
        return (sId === f || tId === f) ? 2 : 0;
      }
      return l.coreLink ? 2 : 0;
    })
    .linkDirectionalParticleWidth(1.6)
    .linkDirectionalParticleSpeed((l) => l.coreLink && !selectedId ? 0.004 : 0.01)
    .linkDirectionalParticleColor(() => theme ? theme.particle : 'rgba(252,217,180,1)')
    .onNodeClick((node) => {
      const original = lastNodes.find(n => n.id === node.id);
      if (original) showNodeDetail(modal, original, lastLinks, lastNodes);
      // Highlight the selected node's connections; clears on background click.
      selectedId = node.id;
      Graph.refresh();
      // The fly-to below moves the camera; pause the orbit through the flight
      // and resync afterward so it continues from the new vantage, no snap.
      pauseAutoRotate(2500);
      // Move the camera *toward* the clicked node but stop well before it —
      // 320 world units leaves enough room to see its neighbours. Going
      // closer (the old 90) glued the camera to the sphere.
      const distance = 320;
      const len = Math.hypot(node.x || 1, node.y || 1, node.z || 1);
      const distRatio = 1 + distance / len;
      Graph.cameraPosition(
        { x: (node.x || 0) * distRatio, y: (node.y || 0) * distRatio, z: (node.z || 0) * distRatio },
        node,
        900,
      );
    })
    .onNodeHover((node) => {
      container.style.cursor = node ? 'pointer' : 'default';
      // Hovering a node holds the orbit still so it can be inspected; the orbit
      // resumes a beat after the pointer leaves (and resyncs its angle to the
      // current camera, so there's no jump-back).
      if (node) pauseAutoRotate(1400);
      const id = node ? node.id : null;
      if (id === hoverId) return;
      // Reveal the hovered node's label (tiered mode hides non-hub labels);
      // restore the previous one to its tier default on leave.
      if (theme) {
        const prev = lastHoverNode;
        if (prev && prev.__label) prev.__label.visible = isDefaultLabeled(prev);
        if (node && node.__label) node.__label.visible = true;
      }
      lastHoverNode = node || null;
      hoverId = id;
      // Cheap repaint: re-setting the accessors re-evaluates colours/widths
      // without rebuilding node objects (no SpriteText re-raster).
      Graph.nodeColor(Graph.nodeColor());
      Graph.linkColor(Graph.linkColor());
      Graph.linkWidth(Graph.linkWidth());
      Graph.linkDirectionalParticles(Graph.linkDirectionalParticles());
    })
    .onBackgroundClick(() => {
      // Clicking empty space clears the highlight so all edges return to
      // their default dim grey.
      if (!selectedId) return;
      selectedId = null;
      Graph.refresh();
    });

  // Wheel-over-canvas zooms the camera (the library default). Product call:
  // pointer inside the graph = you're steering the world model, pointer
  // outside = the page scrolls. Touch swipe still scrolls the page — the case
  // hero disables canvas pointer-events on coarse pointers in CSS.

  // Hero: start the camera CLOSE (inside-the-world framing) so even the first
  // settling frames read immersive — fitCore() then fine-tunes to the dense
  // core once positions exist. Without this the lib's distant default camera
  // shows a tiny far-away cluster for the first second.
  if (theme) {
    try { Graph.cameraPosition({ x: 0, y: 0, z: 420 }, { x: 0, y: 0, z: 0 }, 0); } catch (_) { /* noop */ }
  }

  // Cap WebGLRenderer pixelRatio so the drawing buffer + render targets stay
  // well under the 16384 GPU texture limit on high-DPR / zoomed displays.
  // Without this, large containers × devicePixelRatio overflow and the
  // context drops, leaving a blank canvas.
  try {
    const renderer = Graph.renderer && Graph.renderer();
    if (renderer && renderer.setPixelRatio) {
      // Honour retina (cap at 2). Earlier the texture-overflow crash was
      // misdiagnosed as a framebuffer issue and pixelRatio was clamped to
      // 1 — that made everything render at half-res on retina and looked
      // fuzzy. Real cause was SpriteText hub label canvas size; that's
      // fixed elsewhere, so it's safe to render crisp again.
      renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
      const w = container.clientWidth || 800;
      const h = container.clientHeight || 600;
      Graph.width(w);
      Graph.height(h);
    }
    // Recover from any later context loss (e.g. another tab steals the GPU).
    const dom = renderer && renderer.domElement;
    if (dom) {
      dom.addEventListener('webglcontextlost', (e) => {
        e.preventDefault();
      }, false);
      dom.addEventListener('webglcontextrestored', () => {
        try { Graph.refresh(); } catch (_) {}
      }, false);
    }
  } catch (_) {}

  // Organic network layout. The live graph's structure comes from REAL agent
  // interactions (round_action edges), so the forces just need to let that
  // structure express itself: active agents accrue edges and settle as hubs,
  // densely-interacting agents cluster. Gentle repulsion (-140) keeps clusters
  // readable without flinging isolated nodes to the rim; longer link distance
  // gives each cluster room. (-200 was too strong — it pushed nodes into an
  // even circle.)
  Graph.d3Force('charge').strength(-140).distanceMax(500);
  Graph.d3Force('link').distance(40);

  // Custom radial bound: a soft outer limit so the graph can't stretch into an
  // infinite ribbon, but roomy enough that clusters aren't crushed into a
  // ball. 420 with a gentle pull leaves the network room to spread while
  // keeping it framed. Pull ramps with how far past the boundary a node drifts.
  const BOUND_R = 420;
  function radialBound() {
    let nodes;
    const force = (alpha) => {
      for (const n of nodes) {
        const x = n.x || 0, y = n.y || 0, z = n.z || 0;
        const d = Math.hypot(x, y, z);
        if (d <= BOUND_R || d === 0) continue;
        const overshoot = (d - BOUND_R) / BOUND_R;
        const k = Math.min(0.18, overshoot * 0.12) * alpha;
        n.vx = (n.vx || 0) - x * k / d * BOUND_R;
        n.vy = (n.vy || 0) - y * k / d * BOUND_R;
        n.vz = (n.vz || 0) - z * k / d * BOUND_R;
      }
    };
    force.initialize = (n) => { nodes = n; };
    return force;
  }
  Graph.d3Force('bound', radialBound());
  // Fit the view ONCE on first engine stop AFTER the graph has nodes.
  // Empty seed data also fires onEngineStop, so guard on length too —
  // otherwise the flag is consumed by the empty seed and the real
  // post-growth cool-down fit never happens.
  let didInitialFit = false;
  Graph.onEngineStop(() => {
    if (opts.noAutoFit) return;   // caller controls framing (e.g. fit once after grow)
    if (didInitialFit) return;
    const d = Graph.graphData();
    if (!d || !d.nodes || !d.nodes.length) return;
    didInitialFit = true;
    // Hero (gold theme): frame the dense core — the immersive close-up is the
    // DEFAULT view, never the far bbox fit. Other pages keep the overview fit.
    try {
      if (theme) fitCore(800);
      else Graph.zoomToFit(800, 80);
    } catch (_) {}
  });

  let rebuildZoomTimer = null;
  let _prevNodeCount = 0;
  // Cancels an in-flight grow() animation. A rebuild during growth used to
  // lose silently: grow kept re-flushing its captured (pre-rebuild) node
  // snapshot every frame, wiping whatever rebuild had just added — on the
  // studio's compressed demo replay the agent waves all landed inside the
  // grow window, leaving a hubs-only graph forever.
  let growCancel = null;
  function rebuild() {
    if (growCancel) growCancel();
    const data = getData();
    // Empty data → actually CLEAR the scene (don't early-return). The old
    // `return` left the previous run's nodes on screen: after cancelling a run
    // and starting a new one, resetLiveAcc() emptied the data but the canvas
    // kept the stale nodes — which then overlapped the planning sparkles. Wipe
    // the graph and reset the incremental counter so the next real data draws
    // as a fresh build.
    if (!data || !data.nodes || !data.nodes.length) {
      try { Graph.graphData({ nodes: [], links: [] }); } catch (_) {}
      lastNodes = []; lastLinks = [];
      _prevNodeCount = 0;
      return;
    }
    lastNodes = data.nodes;
    lastLinks = data.edges;
    const adapted = adapt(data.nodes, data.edges);

    // Is this an incremental update (nodes were added to an already-drawn
    // graph) or a full (re)build? Incremental updates get gentle handling so
    // existing nodes don't shake and the camera doesn't re-fit on every wave.
    const isIncremental = _prevNodeCount > 0
      && adapted.nodes.length >= _prevNodeCount;
    _prevNodeCount = adapted.nodes.length;

    // Damp the simulation kick that graphData() triggers. A full graphData()
    // reheats d3 to alpha=1, which flings already-placed nodes around. Bump
    // alpha/velocity decay so existing nodes settle almost immediately while
    // the newcomers still find a spot — the same trick grow() uses.
    const prevAlphaDecay = Graph.d3AlphaDecay && Graph.d3AlphaDecay();
    const prevVelDecay   = Graph.d3VelocityDecay && Graph.d3VelocityDecay();
    if (isIncremental) {
      try {
        Graph.d3AlphaDecay && Graph.d3AlphaDecay(0.15);
        Graph.d3VelocityDecay && Graph.d3VelocityDecay(0.7);
      } catch (_) {}
    }

    Graph.graphData(adapted);

    if (isIncremental) {
      // Only a small warm nudge so newcomers ease in, not a full reheat.
      try { Graph.d3ReheatSimulation && Graph.d3ReheatSimulation(); } catch (_) {}
      // Restore the normal decay after the newcomers have found their place,
      // so a later full rebuild / user interaction still animates normally.
      setTimeout(() => {
        try {
          if (prevAlphaDecay !== undefined) Graph.d3AlphaDecay(prevAlphaDecay);
          if (prevVelDecay   !== undefined) Graph.d3VelocityDecay(prevVelDecay);
        } catch (_) {}
      }, 1200);
      // Don't re-fit the camera on every incremental wave — that's the other
      // half of the "whole view regenerates" feeling. Fit once, lazily, well
      // after the stream is likely done.
      if (rebuildZoomTimer) clearTimeout(rebuildZoomTimer);
      rebuildZoomTimer = setTimeout(() => {
        rebuildZoomTimer = null;
        try { if (theme) fitCore(720); else Graph.zoomToFit(720, 110); } catch (_) {}
      }, 1500);
      return;
    }

    // Full (re)build: fit the camera as before.
    if (rebuildZoomTimer) clearTimeout(rebuildZoomTimer);
    rebuildZoomTimer = setTimeout(() => {
      rebuildZoomTimer = null;
      try {
        if (theme) fitCore(720);
        else Graph.zoomToFit(720, 110);
      } catch (_) {}
    }, 400);
  }

  // Seed with empty data so the first paint is dark + ready.
  Graph.graphData({ nodes: [], links: [] });

  // Optional: disable wheel-zoom so the graph can sit inside a scrolling page
  // (drag-to-rotate still works; the mouse wheel scrolls the page as normal).
  if (opts.noZoom) {
    try {
      const ctrls = Graph.controls();
      if (ctrls) { ctrls.enableZoom = false; ctrls.noZoom = true; }
    } catch (_) {}
  }
  // Park the camera far back during growth so the graph never balloons while
  // it's small; the caller fits once growth completes.
  if (opts.initialCameraZ) {
    try { Graph.cameraPosition({ x: 0, y: 0, z: opts.initialCameraZ }); } catch (_) {}
  }

  function grow(gopts = {}) {
    const totalDuration = gopts.totalDurationMs ?? 9000;

    const data = getData();
    if (!data || !data.nodes || !data.nodes.length) return;
    lastNodes = data.nodes;
    lastLinks = data.edges;

    // Pre-adapt + sort by degree so hubs appear first — looks more
    // organic than a random sprinkle.
    const adapted = adapt(data.nodes, data.edges);
    const allNodes = adapted.nodes.slice()
      .sort((a, b) => (b._deg || 0) - (a._deg || 0));
    const allLinks = adapted.links;

    // Each link has a "visible-at" index = the later of its two endpoints'
    // ordering positions. The link can be drawn once we've added enough
    // nodes to cover both ends.
    const orderIdx = new Map(allNodes.map((n, i) => [n.id, i]));
    const linkVisibleAt = allLinks.map(l => {
      const sId = l.source?.id ?? l.source;
      const tId = l.target?.id ?? l.target;
      return Math.max(orderIdx.get(sId) ?? 0, orderIdx.get(tId) ?? 0);
    });

    const totalN = allNodes.length;
    // Reset the canvas before growth so a refresh re-runs the animation.
    Graph.graphData({ nodes: [], links: [] });

    // Batch — feeding graphData every frame thrashes the d3 simulation;
    // ~60 batches across the duration is plenty smooth.
    const minBatch = Math.max(6, Math.floor(totalN / 60));
    const start = performance.now();
    let lastVisibleN = 0;
    let frameId = 0;

    // Damp existing-node motion during growth: every graphData() flush
    // reheats the d3 simulation to alpha=1, which is what makes the
    // already-placed nodes shake. Higher alphaDecay calms each kick
    // faster; higher velocityDecay adds friction so existing nodes barely
    // move while new nodes still find their place.
    const prevAlphaDecay = Graph.d3AlphaDecay && Graph.d3AlphaDecay();
    const prevVelDecay   = Graph.d3VelocityDecay && Graph.d3VelocityDecay();
    try {
      Graph.d3AlphaDecay && Graph.d3AlphaDecay(0.12);
      Graph.d3VelocityDecay && Graph.d3VelocityDecay(0.65);
    } catch (_) {}
    growCancel = () => {
      cancelAnimationFrame(frameId);
      try {
        if (prevAlphaDecay !== undefined) Graph.d3AlphaDecay(prevAlphaDecay);
        if (prevVelDecay   !== undefined) Graph.d3VelocityDecay(prevVelDecay);
      } catch (_) {}
      growCancel = null;
    };

    function tick() {
      const elapsed = performance.now() - start;
      const p = Math.min(1, elapsed / totalDuration);
      const eased = 1 - Math.pow(1 - p, 3);
      const target = Math.min(totalN, Math.ceil(totalN * eased));

      const shouldFlush = (target - lastVisibleN >= minBatch) ||
                          (p >= 1 && lastVisibleN < totalN);
      if (shouldFlush) {
        lastVisibleN = target;
        const visibleNodes = allNodes.slice(0, target);
        const maxIdx = target - 1;
        const visibleLinks = allLinks.filter((_, i) => linkVisibleAt[i] <= maxIdx);
        Graph.graphData({ nodes: visibleNodes, links: visibleLinks });
        if (gopts.onProgress) gopts.onProgress(p, target, visibleLinks.length);
      } else if (gopts.onProgress) {
        const cap = lastVisibleN - 1;
        const visEdges = allLinks.filter((_, i) => linkVisibleAt[i] <= cap).length;
        gopts.onProgress(p, lastVisibleN, visEdges);
      }

      if (p < 1) {
        frameId = requestAnimationFrame(tick);
      } else {
        // Growth done — restore default decay so the post-growth layout
        // can relax + flag the hub-to-hub edges as "core" so the idle
        // pulse / brighter line treatment kicks in.
        growCancel = null;
        setTimeout(() => {
          try {
            if (prevAlphaDecay !== undefined) Graph.d3AlphaDecay(prevAlphaDecay);
            if (prevVelDecay   !== undefined) Graph.d3VelocityDecay(prevVelDecay);
            // Mark hub-to-hub edges. After graphData() resolves, link
            // source/target are full node refs carrying _deg / core.
            for (const l of allLinks) {
              const sNode = (l.source && typeof l.source === 'object') ? l.source : null;
              const tNode = (l.target && typeof l.target === 'object') ? l.target : null;
              const sCore = Boolean(sNode && (sNode.core || (sNode._deg || 0) >= 8));
              const tCore = Boolean(tNode && (tNode.core || (tNode._deg || 0) >= 8));
              l.coreLink = sCore && tCore;
            }
            // Re-set the particle accessor so ForceGraph rebuilds the
            // particle objects on edges that just got promoted.
            Graph.linkDirectionalParticles(Graph.linkDirectionalParticles());
            Graph.refresh && Graph.refresh();
            Graph.d3ReheatSimulation && Graph.d3ReheatSimulation();
          } catch (_) {}
        }, 600);
      }
    }
    frameId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frameId);
  }

  // Frame the dense CORE of the graph rather than its bounding box: a handful
  // of stray satellites inflate the bbox, so zoomToFit leaves the core floating
  // small in a wide frame (and any fixed "zoom in X%" compensation over- or
  // under-shoots with the frame's aspect). Distance is computed from the
  // percentile radius around the centroid + the camera's own fov/aspect, so it
  // lands correctly at any container shape.
  function fitCore(ms = 700, margin = 1.12, pct = 0.85) {
    const { nodes } = Graph.graphData();
    if (!nodes || !nodes.length) return;
    let cx = 0, cy = 0, cz = 0;
    nodes.forEach((n) => { cx += n.x || 0; cy += n.y || 0; cz += n.z || 0; });
    cx /= nodes.length; cy /= nodes.length; cz /= nodes.length;
    const ds = nodes
      .map((n) => Math.hypot((n.x || 0) - cx, (n.y || 0) - cy, (n.z || 0) - cz))
      .sort((a, b) => a - b);
    const minR = nodes.length <= 45 ? 118 : 80;
    const effMargin = nodes.length <= 45 ? Math.max(margin, 1.32) : margin;
    const r = Math.max(minR, (ds[Math.min(ds.length - 1, Math.floor(ds.length * pct))] || 100)) * effMargin;
    const cam = Graph.camera();
    const vfov = ((cam && cam.fov) || 50) * Math.PI / 180;
    const aspect = (cam && cam.aspect) || 1;
    const hfov = 2 * Math.atan(Math.tan(vfov / 2) * aspect);
    const dist = r / Math.tan(Math.min(vfov, hfov) / 2);
    const cur = Graph.cameraPosition();
    const dir = { x: cur.x - cx, y: cur.y - cy, z: cur.z - cz };
    const len = Math.hypot(dir.x, dir.y, dir.z) || 1;
    Graph.cameraPosition(
      { x: cx + (dir.x / len) * dist, y: cy + (dir.y / len) * dist, z: cz + (dir.z / len) * dist },
      { x: cx, y: cy, z: cz },
      ms,
    );
  }

  function resize() {
    const w = container.clientWidth || 800;
    const h = container.clientHeight || 600;
    Graph.width(w);
    Graph.height(h);
  }
  resize();
  const ro = new ResizeObserver(resize);
  ro.observe(container);

  // ── Auto-rotate: the camera slowly orbits the graph so it always looks
  // "alive", even when the user isn't interacting. Pauses while the user
  // drags/scrolls the canvas and resumes a moment after they stop. ────────────
  let orbitId = 0;
  let orbitPaused = false;
  let resumeTimer = null;
  // Re-derive the orbit angle from the live camera on the next active frame.
  // Set whenever something OTHER than the orbit moved the camera (hover pause,
  // node-click fly-to, zoom) so resuming never snaps from a stale cached angle.
  let orbitResync = true;
  const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;

  // Pause the orbit and schedule a resume `delay` ms after the last call. Also
  // flags a resync so the angle is recomputed from wherever the camera ended up.
  function pauseAutoRotate(delay = 2500) {
    orbitPaused = true;
    orbitResync = true;
    if (resumeTimer) clearTimeout(resumeTimer);
    resumeTimer = setTimeout(() => { orbitPaused = false; }, delay);
  }

  function startAutoRotate(secondsPerTurn = 48) {
    if (reduceMotion) return;
    const speed = (Math.PI * 2) / (secondsPerTurn * 1000); // rad/ms
    let last = null;
    let angle = 0;
    function frame(ts) {
      if (last == null) last = ts;
      const dt = ts - last;
      last = ts;
      if (!orbitPaused) {
        const cam = Graph.cameraPosition();
        const radius = Math.hypot(cam.x, cam.z) || 300;
        // After any external camera move, snap our tracked angle to the
        // camera's ACTUAL heading before advancing — otherwise the first
        // active frame teleports the camera to the stale cached angle.
        if (orbitResync) { angle = Math.atan2(cam.z, cam.x); orbitResync = false; }
        angle += speed * dt;
        Graph.cameraPosition({ x: Math.cos(angle) * radius, z: Math.sin(angle) * radius }, undefined, 0);
      } else {
        last = ts; // don't accumulate while paused
      }
      orbitId = requestAnimationFrame(frame);
    }
    orbitId = requestAnimationFrame(frame);
    // Pause on user interaction with the canvas; resume ~2.5s after they stop.
    const dom = Graph.renderer && Graph.renderer().domElement;
    if (dom) {
      ['pointerdown', 'wheel', 'touchstart'].forEach((ev) =>
        dom.addEventListener(ev, () => pauseAutoRotate(2500), { passive: true }));
    }
  }
  function stopAutoRotate() {
    if (orbitId) cancelAnimationFrame(orbitId);
    orbitId = 0;
    if (resumeTimer) clearTimeout(resumeTimer);
  }

  return {
    rebuild,
    resize,
    grow,
    fitCore,
    startAutoRotate,
    stopAutoRotate,
    // Freeze/thaw the render loop entirely — freeing the main thread when the
    // graph is on screen but not the focus (e.g. while other work animates).
    pause: () => { try { stopAutoRotate(); } catch (_) {} try { Graph.pauseAnimation(); } catch (_) {} },
    resume: () => { try { Graph.resumeAnimation(); } catch (_) {} },
    startPulse: () => {},
    stopPulse:  () => {},
    zoom: (factor) => {
      const cam = Graph.cameraPosition();
      const len = Math.hypot(cam.x, cam.y, cam.z) || 200;
      const next = Math.max(40, Math.min(2000, len / factor));
      const k = next / len;
      Graph.cameraPosition({ x: cam.x * k, y: cam.y * k, z: cam.z * k }, undefined, 250);
      orbitResync = true; // radius changed — recompute angle on next orbit frame
    },
    reset: () => {
      try { Graph.zoomToFit(600, 60); } catch (_) {}
    },
    destroy: () => {
      try { stopAutoRotate(); } catch (_) {}
      try { ro.disconnect(); } catch (_) {}
      try { Graph._destructor && Graph._destructor(); } catch (_) {}
      container.innerHTML = '';
    },
  };
}
