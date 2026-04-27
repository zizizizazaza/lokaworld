// Agents screen — MiroFish-style Split Layout
// Left: Full-height live knowledge graph | Right: Build steps → Simulation feed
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
import { createAgentModal, showAgentDetail, showNodeDetail } from '../components/agent-modal.js';
import { delay, staggerReveal, formatNumber } from '../utils/animation.js';
import { fetchProjectData } from '../lib/project_client.js';
import { ensureDirectorPanel } from '../components/director-panel.js';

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

// ─── Progressive simulation render (timeline-driven) ─────────────────
// When a workflow run is active, we accumulate timeline events into a
// running graph instead of falling back to the Taylor-Swift mock. Layers:
//   L1 roles      ← stakeholder_added
//   L1 types      ← ontology_entity_type
//   L1 type-edges ← ontology_relation_type
//   L2 agents     ← agent_spawned (one edge to each agent's type)
// The agents.js setupKG closure listens for `loka:run-event` and rebuilds
// the canvas via _rebuildKG({preserveVisibleCount: true}) on each event.
let liveAcc = null;          // accumulator (null = mock allowed)
let progressiveRunActive = false;

function _resetLiveAcc() {
  liveAcc = {
    roles: [], types: new Map(), agents: [], edges: [],
    agentsActualTotal: 0,
    agentsTargetTotal: 0,
    agentsShownCap: 0,
  };
}

// Synthesize anonymous filler agents up to target so the canvas
// renders the FULL crowd (e.g. 2000 dots) instead of just the 120
// named ones. Anonymous agents have empty names, no summary, and
// the _anonymous flag — buildKgFromCustomGraph draws them small +
// labelless, draw loop skips glow + hover card.
function _accSynthesizeAnonymousAgents(targetTotal) {
  if (!liveAcc) return;
  const typeKeys = Array.from(liveAcc.types.keys());
  const fallbackTypes = typeKeys.length > 0 ? typeKeys : ['Person'];

  // Drop existing anonymous; keep all named ones
  liveAcc.agents = liveAcc.agents.filter(a => !a._anonymous);
  const namedCount = liveAcc.agents.length;
  const need = Math.max(0, targetTotal - namedCount);
  if (need === 0) return;

  // Distribute roughly evenly across known types
  for (let i = 0; i < need; i++) {
    const t = fallbackTypes[i % fallbackTypes.length];
    liveAcc.agents.push({
      id: `_anon_${i}`,
      name: '',
      type: t,
      summary: '',
      _anonymous: true,
    });
  }
}

function _liveAccToCustomData() {
  if (!liveAcc) return null;

  // Build color + angle maps so each type forms a visual cluster, with
  // its agents inheriting the type's color and angle (jittered).
  const typeKeys = Array.from(liveAcc.types.keys());
  const typeColor = {};
  const typeAngle = {};
  typeKeys.forEach((k, i) => {
    const t = liveAcc.types.get(k);
    typeColor[k] = t.color || '#34D399';
    typeAngle[k] = (i / Math.max(typeKeys.length, 1)) * Math.PI * 2;
  });

  const nodes = [];
  // L1a — roles on inner ring (warm rosy color so they read as 'who')
  liveAcc.roles.forEach((r, i) => {
    nodes.push({
      uuid: `role:${r.name}`,
      name: r.name,
      labels: ['Role', 'Stakeholder'],
      summary: r.summary || '',
      _color: '#FCA5A5',
      _ring: 'core',
      _clusterAngle: (i / Math.max(liveAcc.roles.length, 1)) * Math.PI * 2,
    });
  });
  // L1b — type nodes on middle ring, evenly distributed
  typeKeys.forEach((k) => {
    const t = liveAcc.types.get(k);
    nodes.push({
      uuid: `type:${k}`,
      name: k,
      labels: ['EntityType'],
      summary: t.description || '',
      _color: typeColor[k],
      _ring: 'mid',
      _clusterAngle: typeAngle[k],
    });
  });
  // L2 — agents on outer ring, clustered around their type's angle.
  // Named agents go on the inner outer-ring at fixed angle slots;
  // anonymous fillers go further out with random jitter so they read
  // as a 'crowd' around each type cluster (mirrors the mock's vibe).
  liveAcc.agents.forEach((a, i) => {
    const baseAngle = typeAngle[a.type];
    if (a._anonymous) {
      // Anonymous: scatter in a ring further out, no edges to type
      // (we skip edges to keep the graph readable when N=2000)
      const jitter = ((i * 1597) % 1000) / 1000 * 0.95 - 0.475;
      const radiusOffset = ((i * 419) % 1000) / 1000 * 0.18;
      nodes.push({
        uuid: `agent:_a${i}`,
        name: '',
        labels: [a.type || 'Agent', 'Agent'],
        summary: '',
        _color: typeColor[a.type] || '#94A3B8',
        _ring: 'crowd',
        _clusterAngle: (baseAngle != null) ? baseAngle + jitter : (i / liveAcc.agents.length) * Math.PI * 2,
        _radiusOffset: radiusOffset,
        _anonymous: true,
      });
    } else {
      // Named: tighter cluster + edge to type
      const jitter = ((i % 13) / 13 - 0.5) * 0.7;
      nodes.push({
        uuid: `agent:${a.id}`,
        name: a.name,
        labels: [a.type || 'Agent', 'Agent'],
        summary: a.summary || '',
        _color: typeColor[a.type] || '#94A3B8',
        _ring: 'outer',
        _clusterAngle: (baseAngle != null) ? baseAngle + jitter : null,
      });
    }
  });
  return { nodes, edges: liveAcc.edges.slice() };
}

function _ingestRunEvent(evt) {
  if (!evt || !liveAcc) return false;
  const d = evt.data || {};
  let touched = false;
  switch (evt.type) {
    case 'stakeholder_added': {
      if (d.name && !liveAcc.roles.find(r => r.name === d.name)) {
        liveAcc.roles.push({ name: d.name, summary: d.summary || '' });
        touched = true;
      }
      break;
    }
    case 'ontology_entity_type': {
      if (d.name && !liveAcc.types.has(d.name)) {
        liveAcc.types.set(d.name, { name: d.name, color: d.color, description: d.description });
        touched = true;
      }
      break;
    }
    case 'ontology_relation_type': {
      if (d.from && d.to) {
        liveAcc.edges.push({
          source: `type:${d.from}`,
          target: `type:${d.to}`,
          relation: d.label || 'RELATES_TO',
        });
        touched = true;
      }
      break;
    }
    case 'agents_total': {
      const target = d.target || d.actual || 0;
      liveAcc.agentsActualTotal = d.actual || 0;
      liveAcc.agentsTargetTotal = target;
      liveAcc.agentsShownCap = d.shown || 0;
      _accSynthesizeAnonymousAgents(target);
      touched = true;
      break;
    }
    case 'agent_spawned': {
      if (d.id) {
        // If we have anonymous filler of the same type, swap one out
        // so total count stays at target (e.g. 2000) instead of growing.
        if (liveAcc.agentsTargetTotal > 0) {
          const idx = liveAcc.agents.findIndex(
            a => a._anonymous && a.type === (d.type || 'Agent'),
          );
          if (idx >= 0) liveAcc.agents.splice(idx, 1);
          else {
            // No matching-type anonymous left; pop ANY anonymous
            const anyIdx = liveAcc.agents.findIndex(a => a._anonymous);
            if (anyIdx >= 0) liveAcc.agents.splice(anyIdx, 1);
          }
        }
        liveAcc.agents.push({
          id: d.id,
          name: d.name || d.id,
          type: d.type || 'Agent',
          summary: d.summary || '',
        });
        // Connect agent to its type if that type exists
        if (d.type && liveAcc.types.has(d.type)) {
          liveAcc.edges.push({
            source: `agent:${d.id}`,
            target: `type:${d.type}`,
            relation: 'INSTANCE_OF',
          });
        }
        touched = true;
      }
      break;
    }
    default:
      break;
  }
  return touched;
}

/**
 * Convert a raw Zep graph_data payload into the shape the KG canvas loop
 * expects. Edges use the new {from, to, label} format. Positions are seeded
 * by hashing node names so layout is stable across reloads.
 */
function buildKgFromCustomGraph(graph, w, h) {
  const rawNodes = graph?.nodes || [];
  const rawEdges = graph?.edges || [];
  if (!rawNodes.length) return null;

  const pickColor = (labels) => {
    for (const l of labels || []) {
      if (DARK_ENTITY_COLORS[l]) return DARK_ENTITY_COLORS[l];
      if (entityTypes && entityTypes[l]) return entityTypes[l];
    }
    return DARK_ENTITY_COLORS.Entity || '#34D399';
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
    // Named nodes first (anonymous crowd at the end). Within each
    // group sort by edge degree.
    const aAnon = a._anonymous ? 1 : 0;
    const bAnon = b._anonymous ? 1 : 0;
    if (aAnon !== bAnon) return aAnon - bAnon;
    const da = degree.get(a.uuid) || 0;
    const db = degree.get(b.uuid) || 0;
    return db - da;
  });
  // Allow up to 2500 nodes — enough for the 2000-agent default crowd
  // plus role + type + named agents. The reveal animation gates how
  // many actually paint per frame.
  const kept = sortedNodes.slice(0, 2500);
  const keptIds = new Set(kept.map(n => n.uuid));

  const nodes = kept.map((n, i) => {
    const deg = degree.get(n.uuid) || 0;
    const isCore = i < 10;

    // Progressive-mode hints: _ring + _clusterAngle force a clean layered
    // layout (roles inner, types middle, agents outer-clustered) so the
    // canvas reads as semantic groups instead of a hash-based blob.
    let x, y, size;
    if (n._ring === 'core') {
      const angle = (n._clusterAngle != null) ? n._clusterAngle
        : (i / 10) * Math.PI * 2;
      x = w * 0.5 + Math.cos(angle) * w * 0.16;
      y = h * 0.5 + Math.sin(angle) * h * 0.20;
      size = 14;
    } else if (n._ring === 'mid') {
      const angle = (n._clusterAngle != null) ? n._clusterAngle : 0;
      x = w * 0.5 + Math.cos(angle) * w * 0.30;
      y = h * 0.5 + Math.sin(angle) * h * 0.34;
      size = 10;
    } else if (n._ring === 'outer') {
      const angle = (n._clusterAngle != null) ? n._clusterAngle
        : seeded(n.uuid, 1) * Math.PI * 2;
      const radius = 0.40 + (seeded(n.uuid, 2) - 0.5) * 0.10;
      x = w * 0.5 + Math.cos(angle) * w * radius;
      y = h * 0.5 + Math.sin(angle) * h * radius;
      size = 5;
    } else if (n._ring === 'crowd') {
      // Anonymous crowd: scattered ring further out, tiny dots.
      // Use _radiusOffset for organic spread between r=0.42 and ~0.60.
      const angle = (n._clusterAngle != null) ? n._clusterAngle
        : seeded(n.uuid, 1) * Math.PI * 2;
      const baseR = 0.42;
      const radius = baseR + (n._radiusOffset || 0) + seeded(n.uuid, 3) * 0.08;
      x = w * 0.5 + Math.cos(angle) * w * radius;
      y = h * 0.5 + Math.sin(angle) * h * radius;
      size = 2.2 + seeded(n.uuid, 4) * 1.1;
    } else if (isCore) {
      const angle = (i / 10) * Math.PI * 2;
      x = w * 0.5 + Math.cos(angle) * w * 0.18;
      y = h * 0.5 + Math.sin(angle) * h * 0.22;
      size = 18 - i * 0.6;
    } else {
      const angle = seeded(n.uuid, 1) * Math.PI * 2;
      const r = 0.25 + seeded(n.uuid, 2) * 0.35;
      x = w * 0.5 + Math.cos(angle) * w * r;
      y = h * 0.5 + Math.sin(angle) * h * r;
      size = Math.max(4, Math.min(10, 4 + deg * 0.7));
    }
    return {
      id: n.uuid,
      label: (n.name || '').slice(0, 18),
      size,
      color: n._color || pickColor(n.labels || n.label_list),
      type: (n.labels || [])[0] || 'Entity',
      ring: n._ring || (isCore ? 'core' : 'satellite'),
      anonymous: !!n._anonymous,
      x: Math.max(14, Math.min(w - 14, x)),
      y: Math.max(14, Math.min(h - 14, y)),
      vx: 0, vy: 0,
      summary: n.summary || '',
      realEntity: true,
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
const DARK_ENTITY_COLORS = {
  Person:      '#F87171',
  Company:     '#60A5FA',
  Entity:      '#34D399',
  GovAgency:   '#A78BFA',
  MediaOutlet: '#FBBF24',
};

function generateDenseKG(w, h) {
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

  const types  = Object.keys(DARK_ENTITY_COLORS);
  const colors = Object.values(DARK_ENTITY_COLORS);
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

  for (let i = 0; i < 1000; i++) {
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
  el.className = 'screen sandbox-screen';
  el.id = 'screen-agents';

  const totalAgents = agentCategories.reduce((sum, c) => sum + c.count, 0);
  const modal = createAgentModal();

  el.innerHTML = `
    <!-- LEFT: Knowledge Graph (always visible) -->
    <div class="sandbox-left" id="sandbox-left">
      <div class="sandbox-kg-header">
        <div class="sandbox-kg-title">
          <span class="sandbox-kg-dot"></span>
          Graph Relationship Visualization
        </div>
        <div class="sandbox-kg-controls">
          <button class="sandbox-ctrl-btn" id="kg-refresh-btn" title="Refresh Layout">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 .49-3.51"/></svg>
            Refresh
          </button>
        </div>
      </div>

      <div class="sandbox-kg-wrap" id="kg-wrap">
        <canvas id="kg-canvas"></canvas>

        <!-- Legend bottom-left -->
        <div class="sandbox-kg-legend" id="kg-legend">
          ${Object.entries(DARK_ENTITY_COLORS).map(([t,c]) => `
            <span class="sandbox-legend-item">
              <span class="sandbox-legend-dot" style="background:${c}"></span>${t}
            </span>
          `).join('')}
        </div>

        <!-- Stats top-right -->
        <div class="sandbox-kg-stats" id="kg-stats">
          <span id="kg-node-count">0 nodes</span>
          <span class="sandbox-stats-sep">·</span>
          <span id="kg-edge-count">0 edges</span>
        </div>

        <!-- Hint -->
        <div class="sandbox-kg-hint">Click &amp; drag nodes · Scroll to zoom · Click node for details</div>
      </div>
    </div>

    <!-- RIGHT: Phase 1 — Build Panel -->
    <div class="sandbox-right" id="sandbox-right">

      <!-- ══ PHASE 1: WORLD BUILD ══ -->
      <div id="phase-build" class="sandbox-phase">
        <!-- Header -->
        <div class="sbp-header">
          <div class="badge badge--blue" style="margin-bottom:8px; font-size:10px;">Phase 1 — World Construction</div>
          <div class="sbp-title">Building Digital Sandbox</div>
          <div class="sbp-subtitle">Extracting entities, populating agent demographics, mapping behavior chains</div>
        </div>

        <!-- Build Steps -->
        <div class="sbp-steps" id="sbp-steps">

          <!-- Step 1 -->
          <div class="sbp-step" id="step-1" data-step="1">
            <div class="sbp-step-header" id="step-1-hdr">
              <div class="sbp-step-num active" id="step-1-num">1</div>
              <div class="sbp-step-info">
                <div class="sbp-step-name">Knowledge Graph Construction</div>
                <div class="sbp-step-status" id="step-1-status">Initializing...</div>
              </div>
              <div class="sbp-step-badge" id="step-1-badge"></div>
              <span class="sbp-step-chevron">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="6 9 12 15 18 9"/></svg>
              </span>
            </div>
            <div class="sbp-step-body" id="step-1-body">
              <div class="sbp-log" id="kg-log"></div>
            </div>
          </div>

          <!-- Step 2 -->
          <div class="sbp-step sbp-step--locked" id="step-2" data-step="2">
            <div class="sbp-step-header" id="step-2-hdr">
              <div class="sbp-step-num" id="step-2-num">2</div>
              <div class="sbp-step-info">
                <div class="sbp-step-name">Agent Population Generation</div>
                <div class="sbp-step-status" id="step-2-status">Waiting...</div>
              </div>
              <div class="sbp-step-badge" id="step-2-badge"></div>
              <span class="sbp-step-chevron">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="6 9 12 15 18 9"/></svg>
              </span>
            </div>
            <div class="sbp-step-body sbp-step-body--collapsed" id="step-2-body">
              <div class="sbp-counter" id="agent-counter">Preparing agent profiles...</div>
              <div class="sbp-agent-list" id="agent-list"></div>
            </div>
          </div>

          <!-- Step 3 -->
          <div class="sbp-step sbp-step--locked" id="step-3" data-step="3">
            <div class="sbp-step-header" id="step-3-hdr">
              <div class="sbp-step-num" id="step-3-num">3</div>
              <div class="sbp-step-info">
                <div class="sbp-step-name">Economic Behavior Chain Mapping</div>
                <div class="sbp-step-status" id="step-3-status">Waiting...</div>
              </div>
              <div class="sbp-step-badge" id="step-3-badge"></div>
              <span class="sbp-step-chevron">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="6 9 12 15 18 9"/></svg>
              </span>
            </div>
            <div class="sbp-step-body sbp-step-body--collapsed" id="step-3-body">
              <div class="sbp-chain" id="behavior-chain"></div>
            </div>
          </div>

        </div>

        <!-- Live Stats Bar -->
        <div class="sbp-stats-bar" id="sbp-stats-bar">
          <div class="sbp-stat">
            <div class="sbp-stat-val" id="stat-nodes">0</div>
            <div class="sbp-stat-key">KG Nodes</div>
          </div>
          <div class="sbp-stat">
            <div class="sbp-stat-val" id="stat-edges">0</div>
            <div class="sbp-stat-key">Edges</div>
          </div>
          <div class="sbp-stat">
            <div class="sbp-stat-val" id="stat-agents">0</div>
            <div class="sbp-stat-key">Agents</div>
          </div>
          <div class="sbp-stat">
            <div class="sbp-stat-val" id="stat-accuracy">—</div>
            <div class="sbp-stat-key">Confidence</div>
          </div>
        </div>

        <!-- CTA -->
        <div class="sbp-cta" id="sbp-cta" style="opacity:0;pointer-events:none;">
          <button class="btn btn--primary btn--lg sbp-launch-btn" id="btn-start-sim">
            Launch Simulation →
          </button>
        </div>
      </div>

      <!-- ══ PHASE 2: SIMULATION FEED ══ -->
      <div id="phase-sim" class="sandbox-phase" style="display:none;">
        <!-- Top bar -->
        <div class="sim-topbar">
          <div class="sim-topbar__left">
            <div class="sim-topbar__badge">Phase 2 — Simulation</div>
            <div class="sim-topbar__round">
              Round <span id="round-counter">0</span> / 120
            </div>
          </div>
          <div class="sim-topbar__controls">
            <span class="sim-topbar__speed-label">Speed:</span>
            <input type="range" min="1" max="10" value="5" id="speed-slider" class="sim-speed-slider" />
            <span id="speed-label" class="sim-topbar__speed-val">5×</span>
          </div>
          <button class="btn btn--sm btn--secondary sim-skip-btn" id="btn-skip-sim">Skip →</button>
        </div>

        <!-- Event feed -->
        <div class="sim-feed" id="sim-feed">
          <div class="sim-feed__init">
            <div class="sim-feed__init-dot"></div>
            <span>Initializing world simulation...</span>
          </div>
        </div>

        <!-- Metrics bar -->
        <div class="sim-metrics">
          <div class="sim-metric">
            <div class="sim-metric__label">TOURISM RECEIPTS</div>
            <div class="sim-metric__value" style="color:#60A5FA;" id="metric-gdp">S$0M</div>
            <div class="sim-metric__delta" id="metric-gdp-delta">Calculating...</div>
          </div>
          <div class="sim-metric">
            <div class="sim-metric__label">TEMP. JOBS</div>
            <div class="sim-metric__value" style="color:#FBBF24;" id="metric-jobs">0</div>
            <div class="sim-metric__delta" id="metric-jobs-delta">Ramping up</div>
          </div>
          <div class="sim-metric">
            <div class="sim-metric__label">HOTEL OCCUPANCY</div>
            <div class="sim-metric__value" style="color:#F1F5F9;" id="metric-occupancy">75%</div>
            <div class="sim-metric__delta" id="metric-occ-delta">Baseline</div>
          </div>
          <div class="sim-metric">
            <div class="sim-metric__label">CHANGI PAX (WK)</div>
            <div class="sim-metric__value" style="color:#F1F5F9;" id="metric-flights">175K</div>
            <div class="sim-metric__delta" id="metric-flights-delta">Monitoring</div>
          </div>
        </div>
      </div>

    </div>
  `;

  // ── Build agent rows ──────────────────────────────────────────────────
  const agentListEl = el.querySelector('#agent-list');
  agentCategories.forEach(cat => {
    cat.agents.forEach(agent => {
      const row = document.createElement('div');
      row.className = 'sbp-agent-row';
      row.style.opacity = '0';
      row.style.transform = 'translateX(12px)';
      const avatarContent = agent.avatar.startsWith('http')
        ? `<img src="${agent.avatar}" alt="${agent.name}" style="width:100%;height:100%;border-radius:inherit;" />`
        : agent.avatar;
      row.innerHTML = `
        <div class="sbp-agent-avatar" style="background:${cat.bgColor}">${avatarContent}</div>
        <div class="sbp-agent-info">
          <div class="sbp-agent-name">${agent.name}</div>
          <div class="sbp-agent-role">${agent.role}</div>
        </div>
        <div class="sbp-agent-weight">
          <div class="sbp-agent-bar-wrap">
            <div class="sbp-agent-bar" data-width="${agent.influence * 100}" style="background:${cat.color};width:0%"></div>
          </div>
          <div class="sbp-agent-pct" style="color:${cat.color}">${(agent.influence * 100).toFixed(0)}%</div>
        </div>
      `;
      row.addEventListener('click', () => showAgentDetail(modal, agent, cat));
      agentListEl.appendChild(row);
    });
  });

  // ── Build behavior chain ──────────────────────────────────────────────
  const chainEl = el.querySelector('#behavior-chain');
  behaviorChain.forEach((node, i) => {
    if (i > 0) {
      const arr = document.createElement('span');
      arr.className = 'sbp-chain-arrow';
      arr.textContent = '→';
      chainEl.appendChild(arr);
    }
    const nd = document.createElement('div');
    nd.className = 'sbp-chain-node';
    nd.innerHTML = `
      <div class="sbp-chain-label">${node.label}</div>
      <div class="sbp-chain-val">${node.value}</div>
    `;
    chainEl.appendChild(nd);
  });

  // ── Speed slider ──────────────────────────────────────────────────────
  el.querySelector('#speed-slider').addEventListener('input', (e) => {
    el.querySelector('#speed-label').textContent = e.target.value + '×';
  });

  // ── Skip simulation ───────────────────────────────────────────────────
  el.querySelector('#btn-skip-sim').addEventListener('click', onComplete);

  // ── Launch Simulation button → switch to Phase 2 ─────────────────────
  el.querySelector('#btn-start-sim').addEventListener('click', () => {
    el._runSimulation();
  });

  // ── Refresh KG button ─────────────────────────────────────────────────
  el.querySelector('#kg-refresh-btn').addEventListener('click', () => {
    if (el._rebuildKG) el._rebuildKG();
  });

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

  // ── Step collapse / expand on header click ─────────────────────────────
  [1, 2, 3].forEach(n => {
    const hdr  = el.querySelector(`#step-${n}-hdr`);
    const body = el.querySelector(`#step-${n}-body`);
    const step = el.querySelector(`#step-${n}`);
    if (!hdr || !body) return;
    hdr.addEventListener('click', () => {
      const collapsed = body.classList.toggle('sbp-step-body--collapsed');
      step.classList.toggle('sbp-step--collapsed', collapsed);
    });
  });

  // ── Phase transition: World Build → Simulation ──────────────────────
  el._runSimulation = async () => {
    const phaseBuild = el.querySelector('#phase-build');
    const phaseSim   = el.querySelector('#phase-sim');

    // Slide out build panel
    phaseBuild.style.transition = 'opacity 0.35s ease, transform 0.35s ease';
    phaseBuild.style.opacity = '0';
    phaseBuild.style.transform = 'translateX(20px)';

    await delay(360);
    phaseBuild.style.display = 'none';

    // Slide in simulation panel
    phaseSim.style.display = 'flex';
    phaseSim.style.opacity = '0';
    phaseSim.style.transform = 'translateX(-20px)';
    phaseSim.style.transition = 'opacity 0.35s ease, transform 0.35s ease';
    await delay(20);
    phaseSim.style.opacity = '1';
    phaseSim.style.transform = 'translateX(0)';

    await delay(400);

    // Run simulation
    const feedEl   = el.querySelector('#sim-feed');
    const roundEl  = el.querySelector('#round-counter');
    const speedSlider = el.querySelector('#speed-slider');

    feedEl.innerHTML = '';
    await delay(400);

    for (let i = 0; i < simulationPosts.length; i++) {
      const post     = simulationPosts[i];
      const roundNum = Math.round(((i + 1) / simulationPosts.length) * 120);
      roundEl.textContent = roundNum;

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
          Simulation complete. 120 rounds processed across 2,000 agents. Ready to generate analytics and report.
        </div>
        <div style="margin-top:12px;">
          <button class="btn btn--primary btn--sm" id="btn-view-analytics">View Analytics →</button>
        </div>
      </div>
    `;
    feedEl.appendChild(completeEl);
    feedEl.scrollTop = feedEl.scrollHeight;
    completeEl.querySelector('#btn-view-analytics').addEventListener('click', onComplete);
  };

  // ── Animation runner (Phase 1 — World Build) ──────────────────────────
  el._runAnimation = async () => {
    const { rebuildKG, nodeCount, edgeCount } = await setupKG(el, modal);
    el._rebuildKG = rebuildKG;

    // Progressive mode: skip the entire mock animation. The right
    // panels are reset + driven by loka:run-event handlers below.
    if (progressiveRunActive) {
      _resetRightPanels(el);
      // Mark all 3 build steps as locked-but-pending so the user sees
      // the structure; events will mark them complete as they fire.
      _appendKgLog(el.querySelector('#kg-log'),
                   '▶ Workflow run started — awaiting events…',
                   '#93c5fd');
      return;
    }

    const animateStat = (statEl, target, suffix = '') => {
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

    // Step 1 — log messages
    const logEl = el.querySelector('#kg-log');
    for (const msg of kgLogMessages) {
      const line = document.createElement('div');
      line.className = 'sbp-log-line';
      line.textContent = msg;
      logEl.appendChild(line);
      logEl.scrollTop = logEl.scrollHeight;
      await delay(160);
    }
    completeStep(el, 1, '✓ Complete');
    await delay(300);

    // Step 2 — agents
    unlockStep(el, 2);
    let count = 0;
    const counterEl = el.querySelector('#agent-counter');
    const counterInterval = setInterval(() => {
      count += Math.floor(Math.random() * 300) + 100;
      if (count > totalAgents) count = totalAgents;
      counterEl.textContent = `Generating ${count.toLocaleString()} / ${totalAgents.toLocaleString()} agent profiles...`;
      if (count >= totalAgents) {
        clearInterval(counterInterval);
        counterEl.textContent = `✓ ${totalAgents.toLocaleString()} agent profiles generated`;
        counterEl.style.color = '#34D399';
      }
    }, 100);

    const rows = el.querySelectorAll('.sbp-agent-row');
    rows.forEach((row, i) => {
      setTimeout(() => {
        row.style.transition = 'opacity 0.3s ease, transform 0.3s ease';
        row.style.opacity = '1';
        row.style.transform = 'translateX(0)';
      }, i * 55);
    });
    setTimeout(() => {
      el.querySelectorAll('.sbp-agent-bar').forEach(b => {
        b.style.transition = 'width 0.7s ease';
        b.style.width = b.dataset.width + '%';
      });
    }, 200);

    await delay(1200);
    animateStat(el.querySelector('#stat-agents'), totalAgents);
    completeStep(el, 2, '✓ Complete');
    await delay(300);

    // Step 3 — behavior chain
    unlockStep(el, 3);
    const chainNodes  = el.querySelectorAll('.sbp-chain-node');
    const chainArrows = el.querySelectorAll('.sbp-chain-arrow');
    chainNodes.forEach((n, i)  => setTimeout(() => n.classList.add('visible'), i * 90));
    chainArrows.forEach((a, i) => setTimeout(() => a.classList.add('visible'), i * 90 + 45));

    await delay(1200);
    el.querySelector('#stat-accuracy').textContent = '0.94';
    completeStep(el, 3, '✓ Complete');
    await delay(300);

    // Show CTA
    const cta = el.querySelector('#sbp-cta');
    cta.style.transition = 'opacity 0.4s ease';
    cta.style.opacity = '1';
    cta.style.pointerEvents = 'auto';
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
  el._loadProject = async (projectId) => {
    if (!projectId) return;
    try {
      const data = await fetchProjectData(projectId);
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

      if (Array.isArray(s.simulationPosts) && s.simulationPosts.length) {
        simulationPosts = s.simulationPosts;
      }
      if (Array.isArray(s.metricsTimeline) && s.metricsTimeline.length) {
        metricsTimeline = s.metricsTimeline;
      }
      if (s.metricsBaseline && typeof s.metricsBaseline === 'object') {
        metricsBaseline = s.metricsBaseline;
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
      // Mark screen unanimated so main.js replays _runAnimation on next nav
      el._animated = false;
    } catch (err) {
      console.warn('agents._loadProject failed:', err);
    }
  };

  // ─── Live workflow run panel ────────────────────────────────────────────
  // Floating top-right panel that appears when user starts a run from plan.
  // Mirrors plan.js's polling status so the user can watch the workflow
  // progress while sitting on the agents (simulation) screen.
  //
  // Driven by window events:
  //   loka:run-started   → setActiveRun(runId, dag) + show panel
  //   loka:run-progress  → update node statuses + progress bar + message
  //   loka:run-completed → mark complete; auto-hide after 4s
  //   loka:run-failed    → mark failed; keep visible
  let activeDag = null;
  let runPanel = null;

  function ensureRunPanel() {
    if (runPanel) return runPanel;
    runPanel = document.createElement('div');
    runPanel.id = 'agents-run-panel';
    runPanel.style.cssText = `
      position: fixed; top: 80px; right: 20px;
      width: 360px; max-height: 75vh;
      background: var(--bg-primary, #fff);
      border: 1px solid var(--border, #e5e7eb);
      border-radius: 12px;
      box-shadow: 0 10px 30px rgba(0,0,0,0.12);
      z-index: 900;
      display: none; flex-direction: column;
      font-family: var(--font-sans, -apple-system, sans-serif);
      overflow: hidden;
    `;
    runPanel.innerHTML = `
      <div style="padding:14px 16px;border-bottom:1px solid var(--border);background:var(--bg-secondary, #f9fafb);">
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px;">
          <div style="font-size:11px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:var(--blue, #2563eb);">
            ● Live · Workflow
          </div>
          <div class="mono" id="arp-pct" style="font-size:13px;font-weight:600;color:var(--blue, #2563eb);">0%</div>
        </div>
        <div style="height:4px;background:var(--border, #e5e7eb);border-radius:2px;overflow:hidden;">
          <div id="arp-bar" style="height:100%;width:0%;background:linear-gradient(90deg,var(--blue, #2563eb),#60a5fa);transition:width 400ms ease;"></div>
        </div>
        <div id="arp-msg" style="margin-top:8px;font-size:11px;color:var(--text-secondary, #6b7280);font-family:var(--font-mono, monospace);min-height:14px;">Starting…</div>
      </div>
      <ul id="arp-nodes" style="list-style:none;padding:8px 0;margin:0;overflow-y:auto;flex:1;"></ul>
    `;
    document.body.appendChild(runPanel);
    return runPanel;
  }

  function renderRunNodes(status) {
    if (!activeDag) return;
    const ul = runPanel.querySelector('#arp-nodes');
    const done = new Set(status.nodes_done || []);
    const failed = new Set(status.nodes_failed || []);
    const current = status.current_node_id;
    const isAwaiting = status.status === 'awaiting_decision' || status.status === 'awaiting_community';

    ul.innerHTML = activeDag.nodes.map((n, i) => {
      let icon = String(i + 1);
      let color = 'var(--text-muted, #9ca3af)';
      let bg = 'transparent';
      if (done.has(n.id)) { icon = '✓'; color = 'var(--green, #10b981)'; }
      else if (failed.has(n.id)) { icon = '✗'; color = '#dc2626'; }
      else if (n.id === current) {
        if (isAwaiting) { icon = '?'; color = 'var(--orange, #f59e0b)'; bg = 'rgba(245,158,11,0.06)'; }
        else { icon = '●'; color = 'var(--blue, #2563eb)'; bg = 'rgba(37,99,235,0.04)'; }
      }
      const isCurrent = n.id === current;
      return `
        <li style="display:flex;align-items:center;gap:10px;padding:8px 16px;background:${bg};${isCurrent ? 'border-left:3px solid ' + color + ';' : 'border-left:3px solid transparent;'}">
          <span style="display:inline-flex;width:22px;height:22px;border-radius:50%;background:rgba(0,0,0,0.04);color:${color};align-items:center;justify-content:center;font-size:11px;font-weight:700;font-family:var(--font-mono, monospace);flex-shrink:0;">${icon}</span>
          <div style="flex:1;min-width:0;">
            <div style="font-size:12px;font-weight:${isCurrent ? '600' : '500'};color:var(--text-primary);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${n.name}</div>
            ${isCurrent && status.message ? `<div style="font-size:10px;color:var(--text-muted);margin-top:2px;font-family:var(--font-mono, monospace);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${status.message}</div>` : ''}
          </div>
          <span class="mono" style="font-size:10px;color:var(--text-muted);flex-shrink:0;">~${n.est_minutes || '?'}m</span>
        </li>
      `;
    }).join('');
  }

  el._setActiveRun = (runId, dag) => {
    activeDag = dag;
    // Progressive mode: hide the white floating runPanel — its info now
    // lives inline in the dark right side as expandable DAG node rows.
    const panel = ensureRunPanel();
    panel.style.display = 'none';

    // Switch the KG canvas into progressive (timeline-driven) mode.
    // Reset accumulator, mount director panel, swap canvas to empty,
    // and clear the right-side mock panels so they fill from events.
    progressiveRunActive = true;
    _liveGraphLastNodeCount = 0;
    _resetLiveAcc();
    customGraphData = _liveAccToCustomData();   // empty {nodes:[],edges:[]}
    if (el._rebuildKG) el._rebuildKG({ preserveVisibleCount: false });
    _resetRightPanels(el);
    // Replace the 3 mock build steps with real DAG node rows
    if (dag) _renderProgressiveDagSteps(el, dag);
    ensureDirectorPanel();
  };

  // ─── Right-panel timeline event sink ─────────────────────────────────
  // Mirrors the canvas accumulator but updates the kg-log, agent-list,
  // sim-feed, and stat counters. Only fires when progressiveRunActive.
  window.addEventListener('loka:run-event', (e) => {
    if (!progressiveRunActive) return;
    const evt = (e.detail || {}).event;
    if (!evt) return;
    const d = evt.data || {};

    const logEl = el.querySelector('#kg-log');
    const feedEl = el.querySelector('#sim-feed');
    const roundEl = el.querySelector('#round-counter');
    const statAgents = el.querySelector('#stat-agents');
    const statNodes = el.querySelector('#stat-nodes');
    const statEdges = el.querySelector('#stat-edges');

    // Find the matching DAG node row to push intermediate events into
    const targetNodeId = evt.node_id;
    const dagRow = targetNodeId
      ? el.querySelector(`.prog-node[data-node-id="${targetNodeId}"]`)
      : null;

    // Per-node cursor labels — what the user sees pulsing in the body
    const CURSOR_LABEL = {
      stakeholder_expansion: 'identifying stakeholders…',
      ontology_generation:   'extracting entity & relation types…',
      profile_generation:    'spawning agent personas…',
      simulation_run:        'simulating round…',
      chart_aggregation:     'aggregating metrics…',
      report_generation:     'writing report…',
    };

    switch (evt.type) {
      case 'node_started':
        _setProgNodeStatus(el, targetNodeId, 'running');
        _setProgNodeMeta(dagRow, 'running…');
        if (dagRow) _showProgCursor(dagRow, CURSOR_LABEL[targetNodeId] || 'generating…');
        _appendKgLog(logEl, `▶ ${d.name || targetNodeId}`, '#93c5fd');
        break;
      case 'node_completed':
        if (dagRow) _hideProgCursor(dagRow);
        _setProgNodeStatus(el, targetNodeId, 'done');
        _appendKgLog(logEl, `✓ ${d.name || targetNodeId} complete`, '#34D399');
        break;
      case 'node_failed':
        if (dagRow) _hideProgCursor(dagRow);
        _setProgNodeStatus(el, targetNodeId, 'failed', d.error);
        _appendKgLog(logEl, `✗ ${d.name || targetNodeId}: ${d.error || 'failed'}`, '#F87171');
        break;
      case 'stakeholder_added':
        if (dagRow) {
          _appendProgNodeEvent(dagRow, '+', d.name, d.summary ? d.summary.slice(0, 40) : null);
          _updateProgCursorLabel(dagRow, `+ stakeholder · ${d.name.slice(0, 24)}`);
        }
        _appendKgLog(logEl, `+ stakeholder · ${d.name}`);
        break;
      case 'ontology_entity_type':
        if (dagRow) {
          _appendProgNodeEvent(dagRow, '▸ type', d.name, null);
          _updateProgCursorLabel(dagRow, `▸ type · ${d.name.slice(0, 24)}`);
        }
        _appendKgLog(logEl, `+ entity type · ${d.name}`);
        break;
      case 'ontology_relation_type':
        if (d.from && d.to) {
          if (dagRow) {
            _appendProgNodeEvent(dagRow, '↔', `${d.from} —[${d.label || 'rel'}]→ ${d.to}`);
            _updateProgCursorLabel(dagRow, `↔ ${d.from} → ${d.to}`);
          }
          _appendKgLog(logEl, `↔ ${d.from} —[${d.label || 'rel'}]→ ${d.to}`);
        }
        break;
      case 'agents_total':
        // Backend tells us the real headcount up-front so we don't
        // pretend 60 = total. Stash on liveAcc so subsequent renders
        // can show 'X of Y agents'.
        if (liveAcc) {
          liveAcc.agentsActualTotal = d.actual || 0;
          liveAcc.agentsTargetTotal = d.target || d.actual || 0;
          liveAcc.agentsShownCap = d.shown || 0;
        }
        if (statAgents) statAgents.textContent = (d.target || d.actual || 0).toLocaleString();
        if (dagRow) {
          _setProgNodeMeta(dagRow, `0 / ${d.target || d.actual || '?'}`);
          _updateProgCursorLabel(dagRow,
            `spawning ${d.shown} of ${d.target || d.actual} agents…`);
        }
        _appendKgLog(logEl,
          `target ${d.target || d.actual} agents · visualizing ${d.shown}`,
          '#93c5fd');
        break;
      case 'agent_spawned': {
        _renderProgressiveAgentList(el);
        const total = (liveAcc && liveAcc.agentsTargetTotal) || (d.of_total || liveAcc.agents.length);
        if (statAgents) statAgents.textContent = total.toLocaleString();
        if (dagRow && liveAcc) {
          // 'shown / target' so user sees both numbers
          _setProgNodeMeta(dagRow,
            `${liveAcc.agents.length} / ${total} agents`);
          // Append every 4th agent to keep list scannable
          if (liveAcc.agents.length % 4 === 1) {
            _appendProgNodeEvent(dagRow, '+ agent', d.name, d.type);
          }
          _updateProgCursorLabel(dagRow, `+ ${d.name} (${d.type || 'Agent'})`);
        }
        if (liveAcc && liveAcc.agents.length % 5 === 1) {
          _appendKgLog(logEl, `+ agent · ${d.name} (${d.type || 'Agent'})`);
        }
        break;
      }
      case 'round_progress':
        _switchToSimPhase(el);
        if (roundEl) roundEl.textContent = String(d.round || 0);
        if (dagRow) {
          _setProgNodeMeta(dagRow, `round ${d.round || 0}/${d.total || '?'}`);
          _updateProgCursorLabel(dagRow, `round ${d.round || 0} of ${d.total || '?'}…`);
        }
        break;
      case 'round_action': {
        _appendSimFeedAction(feedEl, d);
        if (dagRow) {
          const verb = ACTION_LABELS[d.action_type] || d.action_type || 'acted';
          const target = d.target_name ? ` ▸ ${d.target_name}` : '';
          // Include content snippet (truncated) so the per-node event
          // list also reads as a real conversation log
          const snippet = d.content
            ? `: "${String(d.content).slice(0, 60)}${d.content.length > 60 ? '…' : ''}"`
            : '';
          _appendProgNodeEvent(
            dagRow, '·',
            `${d.agent_name || ('agent#' + d.agent_id)} ${verb}${target}${snippet}`,
            `R${d.round != null ? d.round : '?'}`,
          );
          _updateProgCursorLabel(dagRow,
            `${(d.agent_name || 'agent').slice(0, 18)} ${verb}…`);
        }
        break;
      }
      case 'log':
        if (d.message) {
          if (dagRow) _appendProgNodeEvent(dagRow, '·', d.message);
          _appendKgLog(logEl, d.message);
        }
        break;
      default:
        break;
    }

    // Refresh per-node pct meta from latest run-progress (handled in
    // separate listener below — kept here as a fallback for current pct)
    if (dagRow && evt.type === 'node_started') _setProgNodeMeta(dagRow, '0%');

    // Refresh stat counters from canvas state
    if (statNodes && customGraphData && customGraphData.nodes) {
      statNodes.textContent = customGraphData.nodes.length.toLocaleString();
    }
    if (statEdges && customGraphData && customGraphData.edges) {
      statEdges.textContent = customGraphData.edges.length.toLocaleString();
    }
  });

  // Pipe executor's current_node_pct (0..100) into the running prog-node's
  // meta pill so users see fine-grained progress between timeline events.
  window.addEventListener('loka:run-progress', (e) => {
    if (!progressiveRunActive) return;
    const status = (e.detail || {}).status;
    if (!status || !status.current_node_id) return;
    const row = el.querySelector(`.prog-node[data-node-id="${status.current_node_id}"]`);
    if (!row || row.dataset.status !== 'running') return;
    // Don't overwrite a more-informative meta (e.g. 'round 3/15')
    const meta = row.querySelector('.prog-node-meta');
    if (meta && !meta.hidden) {
      const t = meta.textContent || '';
      if (t.endsWith('%') || t === 'running…' || t === '0%') {
        const pct = typeof status.current_node_pct === 'number'
          ? status.current_node_pct : 0;
        meta.textContent = `${pct}%`;
      }
    }
  });

  // Mark confidence stat when run completes
  window.addEventListener('loka:run-completed', () => {
    if (!progressiveRunActive) return;
    const acc = el.querySelector('#stat-accuracy');
    if (acc) {
      acc.textContent = '0.92';
      acc.style.color = '#34D399';
    }
    _appendKgLog(el.querySelector('#kg-log'),
                 '✓ Workflow complete — opening report', '#34D399');
  });
  window.addEventListener('loka:run-failed', (e) => {
    if (!progressiveRunActive) return;
    _appendKgLog(el.querySelector('#kg-log'),
                 `✗ Run failed: ${(e.detail || {}).error || 'unknown'}`,
                 '#F87171');
  });

  window.addEventListener('loka:run-progress', (e) => {
    const { status, dag } = e.detail || {};
    if (dag) activeDag = dag;
    if (!runPanel || !status) return;
    runPanel.querySelector('#arp-pct').textContent = `${status.progress || 0}%`;
    runPanel.querySelector('#arp-bar').style.width = `${status.progress || 0}%`;
    runPanel.querySelector('#arp-msg').textContent = status.message || '';
    renderRunNodes(status);
  });

  window.addEventListener('loka:run-completed', () => {
    if (!runPanel) return;
    runPanel.querySelector('#arp-msg').textContent = '✓ Complete — opening report…';
    runPanel.querySelector('#arp-bar').style.width = '100%';
    runPanel.querySelector('#arp-pct').textContent = '100%';
    setTimeout(() => { if (runPanel) runPanel.style.display = 'none'; }, 4000);
  });

  window.addEventListener('loka:run-failed', (e) => {
    if (!runPanel) return;
    runPanel.querySelector('#arp-msg').textContent = `✗ ${(e.detail || {}).error || 'Run failed'}`;
    runPanel.querySelector('#arp-msg').style.color = '#dc2626';
  });

  // ─── Live graph swap (增量) ────────────────────────────────────────────
  // plan.js 在 entity_extraction 期间 + 完成后会反复广播此事件。
  // 我们做"增量更新"：
  //   1. 节点数 == 上次 → 不重建（避免无意义闪烁）
  //   2. 节点数变多 → 重建，但 visibleCount 不归零，让已可见的节点
  //      停在原地，新节点从下一帧开始浮现
  //   3. 第一次 swap (从 mock 切真实) → 完整重建 + 重启 reveal 动画
  let _liveGraphLastNodeCount = 0;

  // ─── Timeline event ingest (progressive render) ──────────────────────
  // Each backend timeline event extends `liveAcc` (module-scope) and
  // triggers an incremental rebuild. Throttled to ~6fps on bursts so
  // 60+ agent_spawned events don't melt the canvas.
  let _liveRebuildPending = false;
  function _schedLiveRebuild() {
    if (_liveRebuildPending) return;
    _liveRebuildPending = true;
    requestAnimationFrame(() => {
      _liveRebuildPending = false;
      customGraphData = _liveAccToCustomData();
      if (el._rebuildKG) el._rebuildKG({ preserveVisibleCount: true });
    });
  }

  window.addEventListener('loka:run-event', (e) => {
    if (!progressiveRunActive) return;
    const evt = (e.detail || {}).event;
    if (!evt) return;
    // node_failed → stop progressive mode but leave canvas as-is
    if (evt.type === 'node_failed') return;
    if (_ingestRunEvent(evt)) _schedLiveRebuild();
  });

  window.addEventListener('loka:run-completed', () => {
    // Once the run is done, allow loka:run-graph-ready (real Zep graph)
    // to take over if it arrives later. Don't reset accumulator — the
    // last frame stays on screen as the "final" state until /graph
    // overrides it or the user navigates to report.
    progressiveRunActive = false;
  });

  window.addEventListener('loka:run-graph-ready', (e) => {
    const graph = (e.detail || {}).graph;
    if (!graph || !Array.isArray(graph.nodes) || graph.nodes.length === 0) return;

    const newCount = graph.nodes.length;
    const isFirstSwap = _liveGraphLastNodeCount === 0;
    const grew = newCount > _liveGraphLastNodeCount;

    if (!grew && !isFirstSwap) {
      // 节点数没变，不必重建
      return;
    }

    customGraphData = graph;

    // 保留当前 visibleCount —— rebuildKG 会重置为 0，我们之后强行抬上来
    // 让已经可见的节点不消失，让下一帧从新位置开始 reveal
    if (el._rebuildKG) {
      el._rebuildKG({ preserveVisibleCount: !isFirstSwap });
    }

    _liveGraphLastNodeCount = newCount;

    if (runPanel) {
      const msgEl = runPanel.querySelector('#arp-msg');
      if (msgEl) {
        msgEl.textContent = isFirstSwap
          ? `Live graph: ${newCount} entities so far…`
          : `+${newCount - (_liveGraphLastNodeCount - (newCount - _liveGraphLastNodeCount))} new entities (${newCount} total)`;
        // 实际上面那行算式有点绕，简化一下
        msgEl.textContent = isFirstSwap
          ? `Live graph: ${newCount} entities`
          : `Graph grew to ${newCount} entities`;
        msgEl.style.color = 'var(--green, #10b981)';
        setTimeout(() => { msgEl.style.color = ''; }, 2000);
      }
    }
  });

  return el;
}

// ─── Step helpers ─────────────────────────────────────────────────────────
function unlockStep(el, n) {
  const step = el.querySelector(`#step-${n}`);
  const body = el.querySelector(`#step-${n}-body`);
  const num  = el.querySelector(`#step-${n}-num`);
  const stat = el.querySelector(`#step-${n}-status`);
  step.classList.remove('sbp-step--locked');
  body.classList.remove('sbp-step-body--collapsed');
  num.classList.add('active');
  stat.textContent = 'Building...';
  stat.style.color = '#FBBF24';
}

function completeStep(el, n, label) {
  const stat  = el.querySelector(`#step-${n}-status`);
  const badge = el.querySelector(`#step-${n}-badge`);
  const num   = el.querySelector(`#step-${n}-num`);
  stat.textContent = '';
  num.classList.remove('active');
  num.classList.add('done');
  badge.innerHTML = `<span class="sbp-complete-badge">✓ Complete</span>`;
}

// ─── Progressive DAG node rows (replaces hardcoded build steps) ─────────
// In progressive mode we throw out the 3 mock build steps (KG / Agent /
// Behavior chain) and render the actual DAG nodes inline. Each node:
//   - header: status dot + name + meta pill + chevron
//   - body: scrolling list of intermediate events (stakeholder_added,
//     ontology_entity_type, agent_spawned, round_action, ...) tagged
//     with this node_id

function _injectProgressiveNodeStyles() {
  if (document.getElementById('loka-prog-node-styles')) return;
  const style = document.createElement('style');
  style.id = 'loka-prog-node-styles';
  style.textContent = `
    .prog-node {
      border: 1px solid rgba(96,165,250,0.14);
      background: rgba(10,18,35,0.45);
      border-radius: 12px;
      margin-bottom: 10px;
      overflow: hidden;
      transition: border-color .25s ease;
    }
    .prog-node[data-status="running"] {
      border-color: rgba(96,165,250,0.55);
      box-shadow: 0 0 0 1px rgba(96,165,250,0.15) inset, 0 6px 20px rgba(37,99,235,0.18);
    }
    .prog-node[data-status="done"] {
      border-color: rgba(52,211,153,0.30);
    }
    .prog-node[data-status="failed"] {
      border-color: rgba(248,113,113,0.55);
    }
    .prog-node-hdr {
      display: flex; align-items: center; gap: 10px;
      padding: 11px 14px;
      cursor: pointer;
      user-select: none;
    }
    .prog-node-hdr:hover { background: rgba(96,165,250,0.06); }
    .prog-node-icon {
      flex: 0 0 24px; width: 24px; height: 24px; border-radius: 50%;
      display: inline-flex; align-items: center; justify-content: center;
      font-size: 11px; font-weight: 700;
      background: rgba(148,163,184,0.10); color: #94a3b8;
      transition: background .25s ease, color .25s ease;
    }
    .prog-node[data-status="running"] .prog-node-icon {
      background: #2563eb; color: #fff;
      box-shadow: 0 0 0 4px rgba(37,99,235,0.20);
      animation: progPulse 1.4s ease-in-out infinite;
    }
    .prog-node[data-status="done"] .prog-node-icon {
      background: #10b981; color: #fff;
    }
    .prog-node[data-status="failed"] .prog-node-icon {
      background: #dc2626; color: #fff;
    }
    @keyframes progPulse {
      0%,100% { box-shadow: 0 0 0 4px rgba(37,99,235,0.20); }
      50%     { box-shadow: 0 0 0 8px rgba(37,99,235,0.06); }
    }
    .prog-node-name {
      flex: 1; min-width: 0;
      color: #e2e8f0;
      font-size: 13px; font-weight: 600;
      overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    }
    .prog-node-meta {
      flex: 0 0 auto;
      font-family: var(--font-mono, "JetBrains Mono", ui-monospace, monospace);
      font-size: 10px; color: #93c5fd;
      background: rgba(96,165,250,0.10);
      padding: 3px 8px; border-radius: 999px;
      white-space: nowrap;
    }
    .prog-node-chevron {
      color: #475569; font-size: 11px;
      transition: transform .2s ease;
    }
    .prog-node.expanded .prog-node-chevron { transform: rotate(180deg); }
    .prog-node-body {
      max-height: 0;
      overflow: hidden;
      transition: max-height .35s ease;
      border-top: 1px solid rgba(96,165,250,0.08);
    }
    .prog-node.expanded .prog-node-body { max-height: 220px; }
    .prog-node-events {
      list-style: none; padding: 6px 14px 10px 14px; margin: 0;
      max-height: 200px; overflow-y: auto;
      font-size: 11px; line-height: 1.55;
    }
    .prog-node-events li {
      color: #94a3b8;
      padding: 2px 0;
      opacity: 0; transform: translateX(-4px);
      animation: progFade .28s ease forwards;
    }
    .prog-node-events li .ev-tag {
      color: #60A5FA; font-weight: 600; margin-right: 6px;
    }
    .prog-node-events li .ev-meta {
      color: #64748b; margin-left: 6px;
      font-family: var(--font-mono, "JetBrains Mono", monospace);
      font-size: 10px;
    }
    .prog-node-events li.ev-success .ev-tag { color: #34D399; }
    .prog-node-events li.ev-warn .ev-tag    { color: #FBBF24; }
    .prog-node-events li.ev-error .ev-tag   { color: #F87171; }
    .prog-node-empty {
      color: #475569; font-size: 11px; padding: 14px; text-align: center;
      font-style: italic;
    }
    /* Blinking generation cursor — visible while node is running so the
       user sees 'something is being generated here' even between events. */
    .prog-node-events .ev-cursor {
      color: #93c5fd;
      padding: 4px 0 2px 0;
      font-size: 11px;
      opacity: 1;
      animation: none;
      transform: none;
      list-style: none;
      display: flex; align-items: center; gap: 6px;
    }
    .prog-node-events .ev-cursor .cur-bar {
      display: inline-block;
      width: 8px; height: 14px;
      background: #60A5FA;
      animation: progCursorBlink 1s steps(2) infinite;
      vertical-align: middle;
      box-shadow: 0 0 8px rgba(96,165,250,0.6);
    }
    .prog-node-events .ev-cursor .cur-text {
      color: #94a3b8; font-style: italic;
    }
    @keyframes progCursorBlink {
      0%,49%   { opacity: 1; transform: scaleY(1); }
      50%,100% { opacity: 0.15; transform: scaleY(0.85); }
    }
    @keyframes progFade {
      to { opacity: 1; transform: translateX(0); }
    }
  `;
  document.head.appendChild(style);
}

const NODE_LABEL = {
  stakeholder_expansion: 'Stakeholder map',
  ontology_generation:   'Ontology schema',
  graph_construction:    'Knowledge graph',
  entity_extraction:     'Entity extraction',
  profile_generation:    'Agent personas',
  simulation_run:        'Run simulation',
  chart_aggregation:     'Aggregate charts',
  report_generation:     'Final report',
};

function _renderProgressiveDagSteps(el, dag) {
  _injectProgressiveNodeStyles();
  const stepsEl = el.querySelector('#sbp-steps');
  if (!stepsEl || !dag || !Array.isArray(dag.nodes)) return;
  stepsEl.innerHTML = dag.nodes.map((node, i) => `
    <div class="prog-node" data-node-id="${node.id}" data-status="queued">
      <div class="prog-node-hdr">
        <span class="prog-node-icon">${i + 1}</span>
        <span class="prog-node-name" title="${node.description || ''}">
          ${NODE_LABEL[node.tool] || node.name}
        </span>
        <span class="prog-node-meta" hidden></span>
        <span class="prog-node-chevron">▾</span>
      </div>
      <div class="prog-node-body">
        <ul class="prog-node-events">
          <li class="prog-node-empty">queued · awaiting upstream nodes</li>
        </ul>
      </div>
    </div>
  `).join('');

  stepsEl.querySelectorAll('.prog-node-hdr').forEach(hdr => {
    hdr.addEventListener('click', () => {
      hdr.parentElement.classList.toggle('expanded');
    });
  });
}

function _setProgNodeStatus(el, nodeId, status, errMsg) {
  const row = el.querySelector(`.prog-node[data-node-id="${nodeId}"]`);
  if (!row) return;
  row.dataset.status = status;
  if (status === 'running') {
    row.classList.add('expanded');
    // Clear "queued" placeholder
    const empty = row.querySelector('.prog-node-empty');
    if (empty) empty.remove();
  }
  if (status === 'done') {
    // auto-collapse after a small delay
    setTimeout(() => row.classList.remove('expanded'), 1200);
    _setProgNodeMeta(row, '✓');
  }
  if (status === 'failed') {
    row.classList.add('expanded');
    _setProgNodeMeta(row, errMsg ? `✗ ${String(errMsg).slice(0, 40)}` : '✗');
    _appendProgNodeEvent(row, 'error', errMsg || 'failed', null, 'ev-error');
  }
}

function _setProgNodeMeta(row, text) {
  const meta = row.querySelector('.prog-node-meta');
  if (!meta) return;
  if (text == null || text === '') {
    meta.hidden = true;
    meta.textContent = '';
  } else {
    meta.hidden = false;
    meta.textContent = text;
  }
}

function _appendProgNodeEvent(row, tag, body, meta, cls) {
  const ul = row.querySelector('.prog-node-events');
  if (!ul) return;
  const empty = ul.querySelector('.prog-node-empty');
  if (empty) empty.remove();
  const li = document.createElement('li');
  if (cls) li.className = cls;
  const safeBody = typeof body === 'string' ? body : String(body ?? '');
  const safeMeta = meta ? `<span class="ev-meta">· ${meta}</span>` : '';
  const safeTag = tag ? `<span class="ev-tag">${tag}</span>` : '';
  li.innerHTML = `${safeTag}${safeBody}${safeMeta}`;
  // Insert BEFORE the cursor so the cursor stays at the bottom
  const cursor = ul.querySelector('.ev-cursor');
  if (cursor) ul.insertBefore(li, cursor);
  else ul.appendChild(li);
  // Cap rows (preserve the cursor)
  while (ul.children.length > 61) {
    const first = ul.firstChild;
    if (first && first.classList && first.classList.contains('ev-cursor')) break;
    ul.removeChild(first);
  }
  ul.scrollTop = ul.scrollHeight;
}

function _showProgCursor(row, label) {
  const ul = row.querySelector('.prog-node-events');
  if (!ul) return;
  const empty = ul.querySelector('.prog-node-empty');
  if (empty) empty.remove();
  let cursor = ul.querySelector('.ev-cursor');
  if (!cursor) {
    cursor = document.createElement('li');
    cursor.className = 'ev-cursor';
    cursor.innerHTML = `<span class="cur-bar"></span><span class="cur-text"></span>`;
    ul.appendChild(cursor);
  }
  const txtEl = cursor.querySelector('.cur-text');
  if (txtEl) txtEl.textContent = label || 'generating…';
  ul.scrollTop = ul.scrollHeight;
}

function _updateProgCursorLabel(row, label) {
  const cursor = row.querySelector('.ev-cursor .cur-text');
  if (cursor && label) cursor.textContent = label;
}

function _hideProgCursor(row) {
  const cursor = row.querySelector('.ev-cursor');
  if (cursor) cursor.remove();
}

// ─── Progressive right-panel helpers ────────────────────────────────────
// Replace mock kg-log / agent-list / sim-feed content with real data
// driven by timeline events. Used only when progressiveRunActive=true.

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
const ACTION_COLOR_HEX = {
  CREATE_POST: '#34D399', CREATE_COMMENT: '#34D399', QUOTE_POST: '#34D399',
  REPOST: '#60A5FA', LIKE_POST: '#60A5FA', LIKE_COMMENT: '#60A5FA',
  FOLLOW: '#A78BFA',
  DISLIKE_POST: '#F87171', DISLIKE_COMMENT: '#F87171',
  MUTE: '#94A3B8',
};

function _resetRightPanels(el) {
  const logEl = el.querySelector('#kg-log');
  if (logEl) logEl.innerHTML = '';
  const agentListEl = el.querySelector('#agent-list');
  if (agentListEl) agentListEl.innerHTML = '';
  const counterEl = el.querySelector('#agent-counter');
  if (counterEl) {
    counterEl.textContent = 'Awaiting agent generation…';
    counterEl.style.color = '';
  }
  const feedEl = el.querySelector('#sim-feed');
  if (feedEl) feedEl.innerHTML = `
    <div class="sim-feed__init">
      <div class="sim-feed__init-dot"></div>
      <span>Simulation will begin once agents are ready…</span>
    </div>
  `;
  // Reset stats
  ['#stat-nodes', '#stat-edges', '#stat-agents'].forEach(s => {
    const e = el.querySelector(s);
    if (e) e.textContent = '0';
  });
  const acc = el.querySelector('#stat-accuracy');
  if (acc) acc.textContent = '—';
  // Replace behavior chain (Step 3) with a placeholder — no real data
  // for it during a workflow run; full chain lives in the final report.
  const chainEl = el.querySelector('#behavior-chain');
  if (chainEl && !chainEl.dataset.progressivePlaceholder) {
    chainEl.dataset.progressivePlaceholder = '1';
    chainEl.innerHTML = `
      <div style="padding:18px 14px; text-align:center; color:#64748b;
                  font-size:11px; line-height:1.55;">
        Behavior chain analysis will be detailed in the
        <strong style="color:#93c5fd;">final report</strong> after the
        simulation completes.
      </div>
    `;
  }
}

function _appendKgLog(logEl, text, color) {
  if (!logEl) return;
  const line = document.createElement('div');
  line.className = 'sbp-log-line';
  if (color) line.style.color = color;
  const ts = new Date().toLocaleTimeString('en-US', {
    hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit',
  });
  line.textContent = `[${ts}] ${text}`;
  logEl.appendChild(line);
  while (logEl.children.length > 250) logEl.removeChild(logEl.firstChild);
  logEl.scrollTop = logEl.scrollHeight;
}

function _renderProgressiveAgentList(el) {
  if (!liveAcc) return;
  const agentListEl = el.querySelector('#agent-list');
  if (!agentListEl) return;
  agentListEl.innerHTML = '';

  // Group agents by type
  const byType = new Map();
  for (const a of liveAcc.agents) {
    if (!byType.has(a.type)) byType.set(a.type, []);
    byType.get(a.type).push(a);
  }

  for (const [type, agents] of byType) {
    const hdr = document.createElement('div');
    hdr.style.cssText = `
      font-size:10px; color:#94a3b8; padding:10px 4px 6px 4px;
      font-weight:700; text-transform:uppercase; letter-spacing:0.08em;
      border-top:1px solid rgba(148,163,184,0.06);
    `;
    hdr.innerHTML = `${type} <span style="color:#64748b; font-weight:500;">· ${agents.length}</span>`;
    agentListEl.appendChild(hdr);
    // Cap rows shown per type to 30 to keep list scrollable
    for (const a of agents.slice(0, 30)) {
      const row = document.createElement('div');
      row.className = 'sbp-agent-row';
      row.style.cssText = 'opacity:0; transform:translateX(8px); transition: opacity .25s ease, transform .25s ease;';
      const initial = (a.name || '?').slice(0, 2).toUpperCase();
      const summary = (a.summary || type || 'Agent').slice(0, 60);
      row.innerHTML = `
        <div class="sbp-agent-avatar" style="background:#1e293b;color:#e2e8f0;font-size:11px;font-weight:600;">${initial}</div>
        <div class="sbp-agent-info">
          <div class="sbp-agent-name">${a.name}</div>
          <div class="sbp-agent-role">${summary}</div>
        </div>
      `;
      agentListEl.appendChild(row);
      requestAnimationFrame(() => {
        row.style.opacity = '1';
        row.style.transform = 'translateX(0)';
      });
    }
    if (agents.length > 30) {
      const more = document.createElement('div');
      more.style.cssText = 'font-size:10px; color:#64748b; padding:4px 0 8px 8px;';
      more.textContent = `+${agents.length - 30} more in this group`;
      agentListEl.appendChild(more);
    }
  }

  const counterEl = el.querySelector('#agent-counter');
  if (counterEl) {
    const target = liveAcc.agentsTargetTotal || liveAcc.agents.length;
    if (target > liveAcc.agents.length) {
      counterEl.innerHTML = `
        <span style="color:#34D399;">${liveAcc.agents.length}</span>
        <span style="color:#94a3b8;">visualized · ${target.toLocaleString()} simulated</span>
      `;
    } else {
      counterEl.textContent = `${liveAcc.agents.length} agent profiles generated`;
      counterEl.style.color = liveAcc.agents.length > 0 ? '#34D399' : '';
    }
  }
}

function _switchToSimPhase(el) {
  const phaseBuild = el.querySelector('#phase-build');
  const phaseSim = el.querySelector('#phase-sim');
  if (!phaseBuild || !phaseSim) return;
  if (phaseSim.style.display !== 'none') return;
  phaseBuild.style.display = 'none';
  phaseSim.style.display = '';
}

function _appendSimFeedAction(feedEl, action) {
  if (!feedEl) return;
  const init = feedEl.querySelector('.sim-feed__init');
  if (init) init.remove();

  const verb = ACTION_LABELS[action.action_type] || action.action_type || 'acted';
  const verbColor = ACTION_COLOR_HEX[action.action_type] || '#FBBF24';
  const target = action.target_name
    ? ` <span style="color:#cbd5e1;">▸</span> <span style="color:#93c5fd;">${action.target_name}</span>`
    : '';

  // Sanitize content so a stray < or > doesn't break the HTML
  const escapeHtml = (s) => String(s || '')
    .replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const rawContent = action.content || '';
  const contentHtml = rawContent
    ? `
      <div style="margin:6px 0 0 0; padding:8px 10px;
                  border-left:2px solid ${verbColor};
                  background:rgba(148,163,184,0.05);
                  border-radius:0 6px 6px 0;
                  color:#cbd5e1; font-size:12px; line-height:1.5;
                  font-style: italic;">
        ${escapeHtml(rawContent)}
      </div>` : '';

  const card = document.createElement('div');
  card.className = 'sim-feed__post';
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

// ─── Hover card (name + type + wrapped summary) ─────────────────────────
function _drawHoverCard(ctx, n, r) {
  const PAD = 8;
  const MAX_W = 220;
  const TITLE_FONT = '600 12px Inter,sans-serif';
  const META_FONT  = '500 10px "JetBrains Mono", monospace';
  const BODY_FONT  = '400 10.5px Inter,sans-serif';

  // Wrap summary text
  function wrap(text, maxW, font) {
    if (!text) return [];
    ctx.font = font;
    const words = String(text).split(/\s+/);
    const lines = [];
    let line = '';
    for (const w of words) {
      const probe = line ? line + ' ' + w : w;
      if (ctx.measureText(probe).width > maxW) {
        if (line) lines.push(line);
        line = w;
      } else {
        line = probe;
      }
      if (lines.length >= 4) break; // cap at 4 lines
    }
    if (line && lines.length < 5) lines.push(line);
    return lines;
  }

  const title = n.label || 'Unknown';
  const meta = (n.type && n.type !== 'Entity' && n.type !== 'Agent')
    ? n.type.toUpperCase() : '';
  const summaryLines = wrap(n.summary || '', MAX_W - PAD * 2, BODY_FONT);

  // Measure
  ctx.font = TITLE_FONT;
  const tw = Math.min(MAX_W - PAD * 2, ctx.measureText(title).width);
  ctx.font = META_FONT;
  const mw = ctx.measureText(meta).width;
  let bw = 0;
  ctx.font = BODY_FONT;
  for (const l of summaryLines) bw = Math.max(bw, ctx.measureText(l).width);
  const cardW = Math.min(MAX_W, Math.max(tw, mw, bw) + PAD * 2);

  const titleH = 14;
  const metaH = meta ? 12 : 0;
  const bodyH = summaryLines.length * 13;
  const cardH = PAD * 2 + titleH + (meta ? metaH + 2 : 0) + (summaryLines.length ? bodyH + 4 : 0);

  // Position above node
  const cx = n.x;
  const cy = n.y - r - cardH / 2 - 8;
  const x0 = cx - cardW / 2;
  const y0 = cy - cardH / 2;

  // Card bg
  ctx.fillStyle = 'rgba(8,14,26,0.94)';
  ctx.strokeStyle = (n.color || '#60A5FA') + '88';
  ctx.lineWidth = 1;
  const rr = 8;
  ctx.beginPath();
  ctx.moveTo(x0 + rr, y0);
  ctx.lineTo(x0 + cardW - rr, y0);
  ctx.arcTo(x0 + cardW, y0, x0 + cardW, y0 + rr, rr);
  ctx.lineTo(x0 + cardW, y0 + cardH - rr);
  ctx.arcTo(x0 + cardW, y0 + cardH, x0 + cardW - rr, y0 + cardH, rr);
  ctx.lineTo(x0 + rr, y0 + cardH);
  ctx.arcTo(x0, y0 + cardH, x0, y0 + cardH - rr, rr);
  ctx.lineTo(x0, y0 + rr);
  ctx.arcTo(x0, y0, x0 + rr, y0, rr);
  ctx.closePath();
  ctx.fill();
  ctx.stroke();

  // Title
  ctx.font = TITLE_FONT;
  ctx.textAlign = 'left';
  ctx.textBaseline = 'top';
  ctx.fillStyle = '#e2e8f0';
  ctx.fillText(title, x0 + PAD, y0 + PAD);
  let yCur = y0 + PAD + titleH + 2;
  // Meta (type)
  if (meta) {
    ctx.font = META_FONT;
    ctx.fillStyle = (n.color || '#60A5FA');
    ctx.fillText(meta, x0 + PAD, yCur);
    yCur += metaH;
  }
  // Body
  if (summaryLines.length) {
    yCur += 2;
    ctx.font = BODY_FONT;
    ctx.fillStyle = 'rgba(148,163,184,0.92)';
    for (const l of summaryLines) {
      ctx.fillText(l, x0 + PAD, yCur);
      yCur += 13;
    }
  }
  ctx.textBaseline = 'alphabetic';
  ctx.textAlign = 'left';
}

// ─── Empty-state placeholder (radar scan) ───────────────────────────────
// Drawn while a workflow run is active but liveAcc has no nodes yet
// (typically the first 3-6 seconds while stakeholder_expansion is
// thinking). Animates an expanding scan ring + soft text so the canvas
// doesn't look broken. Cheap — single radial gradient + arc per frame.
function _drawEmptyPlaceholder(ctx, W, H) {
  const t = performance.now() / 1000;
  // Background veil
  ctx.fillStyle = 'rgba(8,12,22,0.4)';
  ctx.fillRect(0, 0, W, H);

  const cx = W / 2, cy = H / 2;
  const maxR = Math.min(W, H) * 0.42;

  // Three staggered scan rings
  for (let i = 0; i < 3; i++) {
    const phase = (t * 0.35 + i * 0.33) % 1;
    const r = maxR * phase;
    const alpha = (1 - phase) * 0.55;
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.strokeStyle = `rgba(96,165,250,${alpha.toFixed(3)})`;
    ctx.lineWidth = 1.2;
    ctx.stroke();
  }
  // Center pulse dot
  const dotPulse = 1 + Math.sin(t * 2.4) * 0.25;
  const dotR = 5 * dotPulse;
  const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, dotR * 4);
  g.addColorStop(0, 'rgba(96,165,250,0.85)');
  g.addColorStop(1, 'transparent');
  ctx.beginPath();
  ctx.arc(cx, cy, dotR * 4, 0, Math.PI * 2);
  ctx.fillStyle = g;
  ctx.fill();
  ctx.beginPath();
  ctx.arc(cx, cy, dotR, 0, Math.PI * 2);
  ctx.fillStyle = '#93c5fd';
  ctx.fill();

  // Text
  ctx.fillStyle = 'rgba(148,163,184,0.92)';
  ctx.font = '600 13px Inter, sans-serif';
  ctx.textAlign = 'center';
  ctx.fillText('Manager Agent is planning the scenario…', cx, cy + maxR * 0.55);
  ctx.fillStyle = 'rgba(100,116,139,0.65)';
  ctx.font = '500 11px Inter, sans-serif';
  ctx.fillText('Stakeholders, ontology, and agents will appear here as they emerge',
               cx, cy + maxR * 0.55 + 18);
  ctx.textAlign = 'left';
}

// ─── KG Canvas Setup ─────────────────────────────────────────────────────
async function setupKG(el, modal) {
  const canvas  = el.querySelector('#kg-canvas');
  const wrapper = el.querySelector('.sandbox-kg-wrap');

  await delay(80);

  const dpr = Math.min(devicePixelRatio, 2);
  const ctx = canvas.getContext('2d');
  let W = 800, H = 600;

  function sizeCanvas() {
    W = wrapper.clientWidth  || 800;
    H = wrapper.clientHeight || 600;
    canvas.width  = Math.round(W * dpr);
    canvas.height = Math.round(H * dpr);
  }
  sizeCanvas();

  let nodes = [], edges = [], nodeMap = {};
  let visibleCount = 0;

  function rebuildGraph(opts = {}) {
    const { preserveVisibleCount = false } = opts;
    // Prefer the real Zep graph if a project has been loaded; otherwise
    // fall back to the procedural mock so demo mode still looks alive.
    // EXCEPTION: when progressiveRunActive is true (a workflow run is in
    // flight and we're driving the canvas from timeline events), keep
    // the canvas tied strictly to liveAcc — even an empty canvas is
    // better than a Taylor Swift mock for an unrelated scenario.
    const fromCustom = customGraphData ? buildKgFromCustomGraph(customGraphData, W, H) : null;
    let data;
    if (progressiveRunActive) {
      data = fromCustom || { nodes: [], edges: [] };
    } else {
      data = (fromCustom && fromCustom.nodes.length)
        ? fromCustom
        : generateDenseKG(W, H);
    }

    // 增量更新模式：保留之前已经"显形"的节点数，让 reveal 动画从那里继续
    // 这样已经看到的节点不会闪、新节点从下一帧开始浮现
    const prevVisible = visibleCount;

    nodes = data.nodes;
    edges = data.edges;
    nodeMap = {};
    nodes.forEach(n => nodeMap[n.id] = n);

    if (preserveVisibleCount) {
      visibleCount = Math.min(prevVisible, nodes.length);
    } else {
      visibleCount = 0;
    }

    const nc = el.querySelector('#kg-node-count');
    const ec = el.querySelector('#kg-edge-count');
    if (nc) nc.textContent = nodes.length + ' nodes';
    if (ec) ec.textContent = edges.length + ' edges';
  }
  rebuildGraph();

  const ro = new ResizeObserver(() => { sizeCanvas(); rebuildGraph(); });
  ro.observe(wrapper);

  // ── Interaction ──
  let dragging = null, offsetX = 0, offsetY = 0;
  let zoom = 1, panX = 0, panY = 0;
  let hoveredNode = null, lastDownNode = null;

  function getCssPt(e) {
    const r = canvas.getBoundingClientRect();
    return { cx: e.clientX - r.left, cy: e.clientY - r.top };
  }
  function cssToWorld(cx, cy) {
    return { x: (cx - panX) / zoom, y: (cy - panY) / zoom };
  }
  function findNode(wx, wy) {
    for (let i = 0; i < Math.min(12, nodes.length); i++) {
      const n = nodes[i];
      if ((wx-n.x)**2 + (wy-n.y)**2 < (n.size+8)**2) return n;
    }
    for (let i = 12; i < nodes.length; i++) {
      const n = nodes[i];
      // Skip anonymous crowd — they're decorative; clicking should
      // pass through (and hover-card on empty-name agent looks broken)
      if (n.anonymous) continue;
      if ((wx-n.x)**2 + (wy-n.y)**2 < (n.size+5)**2) return n;
    }
    return null;
  }

  canvas.addEventListener('mousedown', e => {
    const {cx,cy} = getCssPt(e);
    const {x,y}   = cssToWorld(cx,cy);
    const node    = findNode(x,y);
    lastDownNode  = node;
    if (node) { dragging=node; offsetX=x-node.x; offsetY=y-node.y; canvas.style.cursor='grabbing'; }
  });
  canvas.addEventListener('mousemove', e => {
    const {cx,cy} = getCssPt(e);
    const {x,y}   = cssToWorld(cx,cy);
    if (dragging) { dragging.x=x-offsetX; dragging.y=y-offsetY; }
    else { hoveredNode=findNode(x,y); canvas.style.cursor=hoveredNode?'pointer':'default'; }
  });
  canvas.addEventListener('mouseup', e => {
    if (dragging) {
      const {cx,cy}=getCssPt(e); const {x,y}=cssToWorld(cx,cy);
      const dx=x-(dragging.x+offsetX), dy=y-(dragging.y+offsetY);
      if (Math.abs(dx)<4&&Math.abs(dy)<4&&lastDownNode===dragging)
        showNodeDetail(modal,dragging,edges,nodes);
      dragging=null; canvas.style.cursor='default';
    }
  });
  canvas.addEventListener('wheel', e => {
    e.preventDefault();
    const {cx,cy}=getCssPt(e);
    const f=e.deltaY>0?0.92:1.08;
    const nz=Math.max(0.2,Math.min(5,zoom*f));
    panX=cx-(cx-panX)*(nz/zoom); panY=cy-(cy-panY)*(nz/zoom); zoom=nz;
  }, {passive:false});

  // ── Signal pulses — use the real core edges for animation ──
  const CORE_PULSE_PAIRS = [
    ['ts','venue'],['ts','fans'],['ts','changi'],['ts','bloomberg'],
    ['fans','mbs'],['fans','grab'],['fans','airlines'],['fans','sg'],
    ['airlines','changi'],['stb','mti'],['stb','sg'],
    ['dbs','mbs'],['changi','sg'],['venue','stb'],
  ];
  const pulses = [];
  let lastPulseSpawn = 0;
  // L3 activity: simulationActive turns true at first round_progress;
  // real round_action events drive the visible pulses (with sentiment
  // colors). When no real actions arrive for a while we fall back to
  // ambient random pulses so the screen still feels alive.
  let simulationActive = false;
  let lastAgentPulse = 0;
  let lastRealAction = 0;

  // Sentiment color per action type (positive interactions green, hostile
  // red, follow/observation blue, default yellow).
  const ACTION_COLOR = {
    CREATE_POST: '#34D399', CREATE_COMMENT: '#34D399', QUOTE_POST: '#34D399',
    REPOST: '#60A5FA', LIKE_POST: '#60A5FA', LIKE_COMMENT: '#60A5FA',
    FOLLOW: '#A78BFA',
    DISLIKE_POST: '#F87171', DISLIKE_COMMENT: '#F87171',
    MUTE: '#94A3B8',
  };

  window.addEventListener('loka:run-event', (e) => {
    const evt = (e.detail || {}).event;
    if (!evt) return;
    if (evt.type === 'round_progress') simulationActive = true;
    if (evt.type === 'node_completed' && evt.node_id === 'simulation_run') {
      simulationActive = false;
    }
    if (evt.type === 'round_action') {
      const d = evt.data || {};
      lastRealAction = performance.now() / 1000;
      const fromN = nodeMap[`agent:${d.agent_id}`]
                    || nodes.find(n => n.label === d.agent_name);
      if (!fromN) return;
      const color = ACTION_COLOR[d.action_type] || '#FBBF24';
      // Find target by name if available
      const toN = d.target_name
        ? nodes.find(n => n.label === d.target_name && n !== fromN)
        : null;
      if (toN) {
        // Edge pulse from fromN → toN
        pulses.push({
          fromId: fromN.id, toId: toN.id,
          t: 0, speed: 0.014 + Math.random() * 0.008,
          color, size: 2.6, real: true,
        });
      } else {
        // Radial pulse on the source node only
        pulses.push({
          radial: true, atId: fromN.id,
          t: 0, speed: 0.025,
          color, size: 3.2, real: true,
        });
      }
    }
  });
  window.addEventListener('loka:run-completed', () => { simulationActive = false; });
  window.addEventListener('loka:run-failed', () => { simulationActive = false; });

  // ── Draw loop ──
  // Pop animation: when a node first becomes visible (visibleCount catches
  // up to its index), stamp its `_bornAt` so the next ~500ms scales it
  // from 1.6× → 1.0× with a quick glow (cf. _drawPopGlow).
  function draw() {
    ctx.setTransform(dpr,0,0,dpr,0,0);
    ctx.clearRect(0,0,W,H);

    // Empty-state placeholder (progressive run, no nodes yet)
    if (progressiveRunActive && nodes.length === 0) {
      _drawEmptyPlaceholder(ctx, W, H);
      requestAnimationFrame(draw);
      return;
    }

    ctx.save();
    ctx.translate(panX,panY);
    ctx.scale(zoom,zoom);

    const showN = Math.min(visibleCount,nodes.length);
    // Reveal speed scales with node count so a 2000-node crowd
    // doesn't take 70 frames to fully appear (was visibleCount += 28
    // → ~1.2s for 2000; new formula keeps reveal under ~1s regardless).
    if (visibleCount<nodes.length) {
      const revealStep = Math.max(28, Math.ceil(nodes.length / 32));
      visibleCount += revealStep;
    }
    const time = performance.now()/1000;

    // Stamp birth time on newly-revealed nodes for pop animation
    for (let i=0;i<showN;i++) {
      if (nodes[i]._bornAt == null) nodes[i]._bornAt = time;
    }

    // L3 activity: real round_action events drive most pulses; ambient
    // random pulses only fire if no real action has arrived in 4s
    // (e.g. backend hasn't sampled yet, or simulation is between rounds).
    const noRealActions = (time - lastRealAction) > 4;
    if (simulationActive && noRealActions
        && time - lastAgentPulse > 0.30 && pulses.length < 18) {
      lastAgentPulse = time;
      const agents = nodes.filter(n => n.ring === 'outer');
      if (agents.length >= 2) {
        const a = agents[Math.floor(Math.random() * agents.length)];
        let b = agents[Math.floor(Math.random() * agents.length)];
        if (b === a) b = agents[(agents.indexOf(a) + 1) % agents.length];
        pulses.push({
          fromId: a.id, toId: b.id,
          t: 0, speed: 0.010 + Math.random() * 0.010,
          color: 'rgba(148,163,184,0.65)', size: 1.6,
          ambient: true,
        });
      }
    }

    // Animate non-core node drift (skip anonymous & nodes lacking
    // mock-only drift seeds — they stay put, which is fine + cheap).
    for (let i=12; i<showN; i++) {
      const n = nodes[i];
      if (n === dragging || n.anonymous || n.baseX == null) continue;
      n.x = n.baseX + Math.sin(time * n.driftFreqX + n.driftPhaseX) * n.driftAmp;
      n.y = n.baseY + Math.cos(time * n.driftFreqY + n.driftPhaseY) * n.driftAmp;
    }
    // Core nodes: subtle micro-drift
    for (let i=0; i<Math.min(12,showN); i++) {
      const n = nodes[i];
      if (n === dragging) continue;
      if (!n.baseX) { n.baseX = n.x; n.baseY = n.y; }
      n.x = n.baseX + Math.sin(time * 0.18 + i * 0.9) * 2.5;
      n.y = n.baseY + Math.cos(time * 0.14 + i * 0.7) * 2.5;
    }

    // Spawn signal pulses along core relationship edges
    if (time - lastPulseSpawn > 0.12 && pulses.length < 40) {
      lastPulseSpawn = time;
      const e = CORE_PULSE_PAIRS[Math.floor(Math.random() * CORE_PULSE_PAIRS.length)];
      const from = nodeMap[e[0]], to = nodeMap[e[1]];
      if (from && to) {
        pulses.push({
          fromId: e[0], toId: e[1],
          t: 0,
          speed: 0.006 + Math.random() * 0.009,
          color: from.color,
          size:  2.5 + Math.random() * 2,
        });
      }
    }

    // Anonymous → type tether lines. The 1880 anonymous filler agents
    // would otherwise float as disconnected dots. We draw a sampled
    // subset (every 3rd) of very faint hairline tethers from each
    // anonymous to its type node so each cluster reads as a flower /
    // anemone shape — the named agents become bright nuclei surrounded
    // by a halo of attached crowd. Batched into ONE path call so 600+
    // lines cost ~the same as one.
    if (showN > 0) {
      // Pass A: dim default tethers (skipped if connected to hovered)
      ctx.beginPath();
      ctx.strokeStyle = 'rgba(96,165,250,0.07)';
      ctx.lineWidth = 0.4;
      let drewAnyTether = false;
      for (let i = 0; i < showN; i++) {
        const n = nodes[i];
        if (!n.anonymous) continue;
        if ((i % 3) !== 0) continue;  // sample 1/3 to keep visual density
        const tid = n.type ? `type:${n.type}` : null;
        const t = tid && nodeMap[tid];
        if (!t) continue;
        // Skip if either endpoint is the hovered node — those get
        // re-drawn brighter in pass B
        if (hoveredNode && (n === hoveredNode || t === hoveredNode)) continue;
        ctx.moveTo(n.x, n.y);
        ctx.lineTo(t.x, t.y);
        drewAnyTether = true;
      }
      if (drewAnyTether) ctx.stroke();

      // Pass B: highlight tethers attached to the hovered node. Brighter
      // color + wider line so the user can see the entire crowd belonging
      // to a hovered type at a glance. Skips sampling (show ALL tethers
      // for the hovered type, not just 1/3).
      if (hoveredNode) {
        ctx.beginPath();
        ctx.strokeStyle = (hoveredNode.color || '#60A5FA') + 'AA';
        ctx.lineWidth = 0.9;
        let drewAnyHighlight = false;
        for (let i = 0; i < showN; i++) {
          const n = nodes[i];
          if (!n.anonymous) continue;
          const tid = n.type ? `type:${n.type}` : null;
          const t = tid && nodeMap[tid];
          if (!t) continue;
          if (n !== hoveredNode && t !== hoveredNode) continue;
          ctx.moveTo(n.x, n.y);
          ctx.lineTo(t.x, t.y);
          drewAnyHighlight = true;
        }
        if (drewAnyHighlight) ctx.stroke();
      }
    }

    // Edges (with birth animation: line extends from source on first reveal)
    for (let i=0;i<edges.length;i++) {
      const edge = edges[i];
      const a=nodeMap[edge.from],b=nodeMap[edge.to];
      if (!a||!b) continue;
      const ai=nodes.indexOf(a),bi=nodes.indexOf(b);
      if (ai>=showN||bi>=showN) continue;
      const bothCore = ai<12 && bi<12;
      const core = ai<12 || bi<12;
      // Birth animation: 350ms after both endpoints visible, draw the
      // line growing from a→b instead of pop-in. Use the later of the
      // two endpoint birth times.
      const birth = Math.max(a._bornAt || 0, b._bornAt || 0);
      const edgeAge = birth ? (time - birth) : 999;
      const edgeT = Math.max(0, Math.min(1, edgeAge / 0.35));
      const ex = a.x + (b.x - a.x) * edgeT;
      const ey = a.y + (b.y - a.y) * edgeT;
      // Named-agent INSTANCE_OF tethers (agent → type) read brighter
      // than the anon hairlines so the named "nucleus" pops vs the
      // crowd halo. Detect by inspecting the rendered node id prefix.
      const isInstanceOf = (a.id && a.id.startsWith('agent:'))
                        && (b.id && b.id.startsWith('type:'));
      // Hover highlight: if either endpoint is the hovered node, draw
      // this edge in a brighter, wider stroke so the user sees the
      // node's full neighbourhood at a glance.
      const isHoveredEdge = hoveredNode && (a === hoveredNode || b === hoveredNode);
      ctx.beginPath(); ctx.moveTo(a.x,a.y); ctx.lineTo(ex,ey);
      if (isHoveredEdge) {
        ctx.strokeStyle = (hoveredNode.color || '#FBBF24') + 'EE';
        ctx.lineWidth = bothCore ? 2.4 : 1.6;
        // Subtle glow for the highlighted edge
        ctx.shadowColor = hoveredNode.color || '#FBBF24';
        ctx.shadowBlur = 6;
        ctx.stroke();
        ctx.shadowBlur = 0;
      } else if (bothCore) {
        ctx.strokeStyle = 'rgba(96,165,250,0.42)';
        ctx.lineWidth = 1.5;
        ctx.stroke();
      } else if (isInstanceOf) {
        ctx.strokeStyle = (a.color || '#60A5FA') + '66';  // ~40% alpha hex
        ctx.lineWidth = 0.85;
        ctx.stroke();
      } else if (core) {
        ctx.strokeStyle = 'rgba(96,165,250,0.16)';
        ctx.lineWidth = 0.8;
        ctx.stroke();
      } else {
        ctx.strokeStyle = 'rgba(148,163,184,0.055)';
        ctx.lineWidth = 0.4;
        ctx.stroke();
      }
      // Brief moving spark while the edge is being drawn
      if (edgeT < 1 && edgeT > 0.05) {
        ctx.beginPath(); ctx.arc(ex, ey, 2.2, 0, Math.PI*2);
        ctx.fillStyle = (a.color || '#60A5FA') + 'AA';
        ctx.fill();
      }

      // Relationship label pill — only on core-to-core edges, zoom-aware
      if (bothCore && edge.label && zoom > 0.55) {
        const mx = (a.x + b.x) / 2;
        const my = (a.y + b.y) / 2;
        ctx.font = '500 8px Inter, sans-serif';
        ctx.textAlign  = 'center';
        ctx.textBaseline = 'middle';
        const tw = ctx.measureText(edge.label).width;
        const pad = 4;
        ctx.fillStyle = 'rgba(10,18,35,0.84)';
        const rr = 4;
        const px = mx - tw/2 - pad, py = my - 7, pw = tw + pad*2, ph = 14;
        ctx.beginPath();
        ctx.moveTo(px+rr,py); ctx.lineTo(px+pw-rr,py);
        ctx.arcTo(px+pw,py,px+pw,py+rr,rr);
        ctx.lineTo(px+pw,py+ph-rr);
        ctx.arcTo(px+pw,py+ph,px+pw-rr,py+ph,rr);
        ctx.lineTo(px+rr,py+ph);
        ctx.arcTo(px,py+ph,px,py+ph-rr,rr);
        ctx.lineTo(px,py+rr);
        ctx.arcTo(px,py,px+rr,py,rr);
        ctx.closePath();
        ctx.fill();
        ctx.fillStyle = 'rgba(148,163,184,0.90)';
        ctx.fillText(edge.label, mx, my);
        ctx.textBaseline = 'alphabetic';
      }
    }

    // Signal pulses (edge-traversing OR radial)
    for (let i = pulses.length - 1; i >= 0; i--) {
      const p = pulses[i];
      p.t += p.speed;
      if (p.t >= 1) { pulses.splice(i, 1); continue; }

      if (p.radial) {
        // Radial pulse: expanding ring centered on a node
        const at = nodeMap[p.atId];
        if (!at) { pulses.splice(i, 1); continue; }
        const radius = p.size + p.t * 24;
        const alpha = (1 - p.t) * 0.85;
        ctx.beginPath();
        ctx.arc(at.x, at.y, radius, 0, Math.PI*2);
        ctx.strokeStyle = p.color;
        ctx.lineWidth = 1.6;
        ctx.globalAlpha = alpha;
        ctx.stroke();
        // Filled core that fades
        if (p.t < 0.5) {
          ctx.beginPath();
          ctx.arc(at.x, at.y, p.size * (1.2 - p.t), 0, Math.PI*2);
          ctx.fillStyle = p.color;
          ctx.globalAlpha = (0.6 - p.t * 1.0);
          ctx.fill();
        }
        ctx.globalAlpha = 1;
        continue;
      }

      const from = nodeMap[p.fromId], to = nodeMap[p.toId];
      if (!from || !to) { pulses.splice(i, 1); continue; }
      const px = from.x + (to.x - from.x) * p.t;
      const py = from.y + (to.y - from.y) * p.t;
      const alpha = Math.sin(p.t * Math.PI);
      const g = ctx.createRadialGradient(px,py,0,px,py,p.size*2.5);
      g.addColorStop(0, p.color + (p.real === false || p.ambient ? '88' : 'FF'));
      g.addColorStop(0.4, p.color + (p.ambient ? '44' : '99'));
      g.addColorStop(1, 'transparent');
      ctx.beginPath();
      ctx.arc(px,py,p.size*2.5,0,Math.PI*2);
      ctx.fillStyle = g;
      ctx.globalAlpha = alpha;
      ctx.fill();
      ctx.globalAlpha = 1;
      // Bright core only on real (non-ambient) pulses
      if (!p.ambient) {
        ctx.beginPath();
        ctx.arc(px,py,p.size*0.6,0,Math.PI*2);
        ctx.fillStyle = '#FFFFFF';
        ctx.globalAlpha = alpha * 0.9;
        ctx.fill();
        ctx.globalAlpha = 1;
      }
    }

    // Nodes
    for (let i=0;i<showN;i++) {
      const n=nodes[i];
      const isAnon = n.anonymous;
      const isCore=i<12, isHov=(n===hoveredNode && !isAnon), isDrag=(n===dragging && !isAnon);

      // Anonymous crowd: tight render path. No pop, no glow, no label,
      // no hover card. Single fillRect-cheap circle. This keeps 2000
      // nodes at 60fps.
      if (isAnon) {
        if (n._bornAt == null) n._bornAt = time;
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.size, 0, Math.PI*2);
        ctx.fillStyle = (n.color || '#60A5FA') + '88';
        ctx.fill();
        continue;
      }

      const pulse=isCore?Math.sin(time*1.35+i*0.65)*0.9:0;
      // Pop animation: scale 1.6×→1.0× over 500ms after node birth
      const age = (n._bornAt != null) ? (time - n._bornAt) : 999;
      const popT = Math.max(0, Math.min(1, 1 - age / 0.5));
      const popScale = 1 + popT * 0.7;
      const r=(n.size+pulse+(isHov&&!isDrag?3:0)) * popScale;
      // Pop glow ring fades out with the scale
      if (popT > 0) {
        ctx.beginPath();
        ctx.arc(n.x, n.y, r * (1.6 + popT * 1.5), 0, Math.PI*2);
        ctx.fillStyle = (n.color || '#60A5FA') + '00';
        const popG = ctx.createRadialGradient(n.x, n.y, r * 0.5, n.x, n.y, r * (1.6 + popT * 1.5));
        popG.addColorStop(0, (n.color || '#60A5FA') + Math.floor(popT * 0xAA).toString(16).padStart(2,'0'));
        popG.addColorStop(1, 'transparent');
        ctx.fillStyle = popG;
        ctx.fill();
      }

      if (isCore) {
        const g=ctx.createRadialGradient(n.x,n.y,0,n.x,n.y,r*3.5);
        g.addColorStop(0,n.color+'55'); g.addColorStop(1,'transparent');
        ctx.beginPath(); ctx.arc(n.x,n.y,r*3.5,0,Math.PI*2);
        ctx.fillStyle=g; ctx.fill();
      }

      ctx.beginPath(); ctx.arc(n.x,n.y,r,0,Math.PI*2);
      ctx.fillStyle=isCore?n.color+'EE':n.color+(isHov?'CC':'55');
      ctx.fill();

      if (isHov||isDrag) {
        ctx.beginPath(); ctx.arc(n.x,n.y,r+3.5,0,Math.PI*2);
        ctx.strokeStyle=n.color+'BB'; ctx.lineWidth=1.8; ctx.stroke();
      }

      // Node labels: always for core; for satellite show on hover
      if (isCore) {
        ctx.font='600 10px Inter,sans-serif';
        ctx.fillStyle='rgba(226,232,240,0.90)';
        ctx.textAlign='center';
        ctx.textBaseline='alphabetic';
        ctx.fillText(n.label,n.x,n.y+r+13);
      } else if (isHov) {
        // Satellite hover tooltip — name + type + summary (wrapped)
        _drawHoverCard(ctx, n, r);
      }
    }
    ctx.restore();
    requestAnimationFrame(draw);
  }
  draw();

  return { rebuildKG: rebuildGraph, nodeCount: nodes.length, edgeCount: edges.length };
}
