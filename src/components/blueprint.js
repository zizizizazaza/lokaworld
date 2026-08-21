// Observatory · blueprint canvas — the run as the node graph it actually is.
//
// WHY A GRAPH AND NOT FIVE STATIONS
// ---------------------------------
// The previous screen folded every run into five hardcoded stations keyed on
// `tool`. That threw away the thing the engine is most worth showing: the DAG
// is composed by the Manager Agent per run, so a run has 7-10 nodes with names
// it chose, and a dual-scenario run genuinely forks (simulation_optimistic /
// simulation_pessimistic run as separate nodes). Five fixed boxes cannot say
// any of that. One card per real node can.
//
// WHAT IS REAL TODAY
// -----------------
// The backend emits four event kinds (`run_start`, `stage_start`, `stage_end`,
// `llm`), so everything below is derived from those:
//
//   card              stage_start.n / d.node_id / d.tool / d.desc
//   ports             stage_start.d.inputs / d.produces
//   status            stage_start -> stage_end.ok, read through a time cursor
//   duration          stage_end.ms, or counted up from stage_start.t while live
//   what it wrote     stage_end.d.content, filled by trace_summary.summarize()
//
// and in the DRAWER only, because they are engine knobs rather than an answer
// to what a step did — a card carrying three of them, times eight cards, was
// what the canvas ended up being made of:
//
//   calls / tokens    `llm` events attributed to the open node
//   params            llm.d.input.temperature / max_tokens / model  (real fields)
//   prompt / response llm.d.input.system + .prompt, llm.d.output.content
//   method            llm.d.by + d.at, from _caller() walking the stack
//
// WHAT IS NOT INSTRUMENTED YET
// ---------------------------
// `agent_step` / `fallback` do not exist yet (P2/P3 of the observatory plan),
// so per-decision counts, the observed/estimated split and the attribute
// provenance table have no data. Those places say so. They do NOT print 0 —
// "0 decisions" is a claim about the run, and the true statement is a claim
// about our instrumentation.

import '../styles/blueprint.css';
import { fetchTraceBlob } from '../lib/trace_client.js';

const esc = (s) => String(s == null ? '' : s)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const num = (n) => Number(n || 0).toLocaleString('en-US');
const clamp = (v, a, b) => (v < a ? a : (v > b ? b : v));

function dur(ms) {
  if (ms == null) return '—';
  if (ms < 1000) return `${Math.round(ms)}ms`;
  if (ms < 60000) return `${(ms / 1000).toFixed(1)}s`;
  return `${Math.floor(ms / 60000)}m ${String(Math.round((ms % 60000) / 1000)).padStart(2, '0')}s`;
}
const kTok = (n) => (n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n || 0));

// Per-cell delays for the 3x3 pixel-grid loader, straight off the formula in
// docs/loading.md: (col + |row - 1|) * 90ms over a 650ms cycle. The result is a
// chevron wavefront driving rightward, with two fronts in flight at once
// because the cycle is shorter than the sweep.
const CHEVRON = Array.from({ length: 9 }, (_, i) =>
  ((i % 3) + Math.abs(Math.floor(i / 3) - 1)) * 90);

// A long string in an event is stored as { _: preview, ref: {off,len} } — the
// trace writer moves anything over 220 chars to the blob so the tail stays
// cheap to poll. Both shapes have to render.
const textOf = (v) => (v == null ? '' : (typeof v === 'string' ? v : (v._ || '')));
const refOf = (v) => (v && typeof v === 'object' ? v.ref : null);

// Artefact name -> port colour. The names are written by the Manager Agent, so
// this is a guess by shape; an unrecognised artefact gets the neutral json dot
// rather than no dot.
function portKind(name) {
  const s = String(name || '').toLowerCase();
  if (/question|scenario as written|user/.test(s)) return 'q';
  if (/report|\.md$/.test(s)) return 'rep';
  if (/action|\.jsonl$/.test(s)) return 'log';
  if (/chart|figure|plot/.test(s)) return 'chart';
  if (/population|persona|profile|world|agent/.test(s)) return 'pop';
  return 'json';
}

/* ══════════════════════════════════════════════════════════════════════════
   Fold the event stream into nodes + edges
   ══════════════════════════════════════════════════════════════════════════ */
export function blueprintFromEvents(events = [], info = {}) {
  const order = [];
  const byId = new Map();
  let open = null;
  let plannedTotal = 0;

  const run = events.find((e) => e.k === 'run_start') || {};

  events.forEach((e) => {
    if (e.k === 'run_start') return;

    if (e.k === 'stage_start') {
      const d = e.d || {};
      const id = d.node_id || `n${order.length}`;
      const n = {
        id,
        name: e.n || id,
        tool: d.tool || '',
        desc: d.desc || '',
        inputs: (d.inputs || []).slice(),
        produces: (d.produces || []).slice(),
        t0: e.t, t1: null, ms: null, ok: null,
        llm: 0, tin: 0, tout: 0, steps: 0, gaps: 0, toolCalls: 0,
        call: null, content: [], toolNames: [],
      };
      byId.set(id, n);
      order.push(n);
      open = n;
      return;
    }

    if (e.k === 'stage_end') {
      const d = e.d || {};
      const n = byId.get(d.node_id) || open;
      if (n) {
        n.t1 = e.t;
        n.ms = e.ms != null ? e.ms : (e.t - n.t0) * 1000;
        n.ok = e.ok !== false;
        n.error = d.error || null;
        n.cancelled = !!d.cancelled;
        n.content = d.content || [];
        if ((d.produces || []).length) n.produces = d.produces.slice();
      }
      open = null;
      return;
    }

    // Everything else belongs to whichever node is open. Live `llm` events
    // carry no parent id — llm_client cannot know the node — so the open
    // stage_start/stage_end interval is what attributes them.
    if (!open) return;
    if (e.k === 'llm') {
      const d = e.d || {};
      open.llm += 1;
      open.tin += d.tin || 0;
      open.tout += d.tout || 0;
      // Keep the LATEST call: on a node mid-flight that is the one just made,
      // which is what someone watching wants to see.
      open.call = { ...d, ms: e.ms, t: e.t, n: e.n };
    } else if (e.k === 'agent_step') {
      open.steps += 1;
    } else if (e.k === 'fallback') {
      open.gaps += 1;
    } else if (e.k === 'tool') {
      open.toolCalls += 1;
      if (e.n && open.toolNames.indexOf(e.n) < 0) open.toolNames.push(e.n);
    }
  });

  // ── The nodes that have not started yet ────────────────────────────────
  //
  // The trace only reports a node once it OPENS, so a fold of the events alone
  // can only ever describe the past: two cards out of eight, and no way to see
  // what the run is about to do. `info.plan` is the planned DAG's node list
  // (studio holds it from /workflow/plan), which is what lets the canvas open
  // with the whole pipeline and light it up as the run walks through it.
  //
  // Planned order is authoritative for placement; a node the trace has seen
  // keeps its live data and a node it has not becomes `pending`.
  if (info.plan && info.plan.length) {
    const seen = new Set(order.map((n) => n.id));
    const merged = [];
    info.plan.forEach((p) => {
      if (seen.has(p.id)) { merged.push(byId.get(p.id)); return; }
      const n = {
        id: p.id, name: p.name || p.id, tool: p.tool || '',
        desc: p.description || '',
        inputs: (p.inputs || []).slice(), produces: (p.produces || []).slice(),
        t0: null, t1: null, ms: null, ok: null, pending: true,
        estMinutes: p.est_minutes || null,
        llm: 0, tin: 0, tout: 0, steps: 0, gaps: 0, toolCalls: 0,
        call: null, content: [], toolNames: [],
      };
      byId.set(n.id, n);
      merged.push(n);
    });
    // A node the executor ran but the plan does not contain (the Manager Agent
    // can re-plan mid-run) still belongs on the canvas — appended, not dropped.
    order.forEach((n) => { if (!merged.includes(n)) merged.push(n); });

    // ONE step ahead, not seven. Drawing every remaining node turned the canvas
    // into a field of dashed boxes that pushed the one card actually doing
    // something off to a corner — and six of those boxes were answering a
    // question nobody had yet. The plan's total still shows in the HUD, so
    // nothing is hidden about how far there is to go; what is dropped is the
    // clutter of naming all of it at once.
    const firstPending = merged.findIndex((n) => n.pending);
    const kept = firstPending < 0 ? merged
      : merged.filter((n, i) => !n.pending || i === firstPending);

    order.length = 0;
    order.push(...kept);
    // The full plan length, so "3 / 8 nodes" and the HUD's segment bar stay
    // honest while only three cards are on the canvas.
    plannedTotal = info.plan.length;
  }

  // Edges. The DAG's real `edges` are the only correct source: a node's
  // `inputs` are prose the Manager Agent wrote ("The scenario as written by
  // the user"), not artefact names, so matching produces->inputs by string
  // does not connect anything. Without them, fall back to the execution order
  // — honest, because the executor runs nodes serially in exactly that order.
  let edges;
  const declared = info.dagEdges || (run.d || {}).edges;
  if (declared && declared.length) {
    edges = declared
      .filter(([a, b]) => byId.has(a) && byId.has(b))
      .map(([a, b]) => ({ from: a, to: b, chained: false }));
  } else {
    edges = order.slice(1).map((n, i) => ({ from: order[i].id, to: n.id, chained: true }));
  }

  const llm = events.filter((e) => e.k === 'llm');
  const last = events.length ? events[events.length - 1] : null;

  return {
    meta: {
      project: info.project || '',
      runId: info.runId || '',
      question: run.n || '',
      live: !info.done,
      t0: run.t || (order[0] ? order[0].t : null),
      tEnd: last ? last.t : null,
      agents: (run.d || {}).agents || 0,
      rounds: (run.d || {}).rounds || 0,
      mode: (run.d || {}).mode || '',
      nodesPlanned: plannedTotal || (run.d || {}).nodes || order.length,
      llmCalls: llm.length,
      tokensIn: llm.reduce((s, e) => s + ((e.d || {}).tin || 0), 0),
      tokensOut: llm.reduce((s, e) => s + ((e.d || {}).tout || 0), 0),
      // Zero until the instrumentation lands. Kept separate from "the run did
      // none" by the flag below, which is what the UI branches on.
      instrumentedDecisions: events.some((e) => e.k === 'agent_step'),
      decisions: events.filter((e) => e.k === 'agent_step').length,
      gaps: events.filter((e) => e.k === 'fallback').length,
      chainedEdges: !(declared && declared.length),
    },
    nodes: order,
    edges,
  };
}

/* ── layered layout ───────────────────────────────────────────────────────── */
// Cards are a uniform width so the wrapped grid stays regular. The wide
// variant (for cards carrying a preview) is gone: it made the column pitch
// have to clear 268px, which cost a whole column of wrapping on a 1000px pane
// for a panel that reads fine at 212px.
const COL_W = 284;          // card 224 + 60 for the wire
const ROW_GAP = 26;         // between nodes stacked at the same depth (a fork)
const BAND_GAP = 64;        // between wrapped rows — the wire gutter lives here
const PAD = 56;
const TOP_Y = 40;

// Longest-path layering. With chained edges every node lands in its own column,
// which is the truth for a serial executor; with real deps the forks spread.
function columns(nodes, edges) {
  const depth = new Map(nodes.map((n) => [n.id, 0]));
  const incoming = new Map(nodes.map((n) => [n.id, []]));
  edges.forEach((e) => {
    const list = incoming.get(e.to);
    if (list) list.push(e.from);
  });
  // Nodes are already in execution order, so one forward pass settles depths.
  nodes.forEach((n) => {
    const ins = incoming.get(n.id) || [];
    let d = 0;
    ins.forEach((from) => { d = Math.max(d, (depth.get(from) || 0) + 1); });
    depth.set(n.id, d);
  });
  const cols = new Map();
  nodes.forEach((n) => {
    const d = depth.get(n.id) || 0;
    if (!cols.has(d)) cols.set(d, []);
    cols.get(d).push(n);
  });
  return cols;
}

/* ══════════════════════════════════════════════════════════════════════════
   Markup
   ══════════════════════════════════════════════════════════════════════════ */
export function blueprintHtml() {
  return `
    <div class="bp" data-bp>
      <div class="bp-stage" data-stage>
        <div class="bp-dots" data-dots></div>
        <div class="bp-world" data-world><svg class="bp-wires" data-wires></svg></div>
      </div>
      <div class="bp-now" data-now></div>
      <div class="bp-bar" data-bar></div>
      <aside class="bp-dr" data-dr></aside>
    </div>`;
}

/* ══════════════════════════════════════════════════════════════════════════
   Bind
   ══════════════════════════════════════════════════════════════════════════ */
export function bindBlueprint(root, data, opts = {}) {
  // The only thing this component asks of its host: switch studio to another
  // tab. Used by the Population link — the observatory proves the population
  // was built, and Population is where you browse it. Rebuilding that browser
  // inside a 24rem drawer would be two implementations of one screen.
  const onNavigate = typeof opts.onNavigate === 'function' ? opts.onNavigate : null;
  const bp = root.querySelector('[data-bp]');
  if (!bp) return { update() {}, destroy() {} };

  const stageEl = bp.querySelector('[data-stage]');
  const worldEl = bp.querySelector('[data-world]');
  const dotsEl = bp.querySelector('[data-dots]');
  const svg = bp.querySelector('[data-wires]');
  const nowEl = bp.querySelector('[data-now]');
  const barEl = bp.querySelector('[data-bar]');
  const drEl = bp.querySelector('[data-dr]');

  let meta = (data && data.meta) || {};
  let nodes = (data && data.nodes) || [];
  let edges = (data && data.edges) || [];

  const cards = new Map();          // node id -> element
  const pos = new Map();            // node id -> {x,y}, survives every update
  const moved = new Set();          // ids the reader dragged — never re-placed
  let selId = null;
  let ox = 60; let oy = 40; let sc = .92;
  let userMoved = false;
  let cursor = null;                // null = follow "now"
  let playing = false;

  try {
    const t = localStorage.getItem('loka:bp-theme');
    if (t === 'dark') bp.setAttribute('data-theme', 'dark');
  } catch (e) { /* private windows throw on access */ }

  const nowSec = () => Date.now() / 1000;
  // A live run's default position is now; a finished run's is its end. Without
  // the second half this read the wall clock, so a replay of an 18-minute run
  // opened three hours later reported "143m 05s / 18m 24s".
  const cursorAt = () => {
    if (cursor != null) return cursor;
    return meta.live ? nowSec() : (meta.tEnd || nowSec());
  };

  function stateAt(n, cur) {
    if (n.t0 == null) return 'queued';
    if (cur < n.t0) return 'queued';
    if (n.t1 == null) return 'run';
    if (cur < n.t1) return 'run';
    return n.ok === false ? 'failed' : 'done';
  }
  const ST_LABEL = { queued: 'queued', run: 'running', done: 'done', failed: 'failed' };

  /* ── render one card ──────────────────────────────────────────────────── */
  function portsHtml(n) {
    const ins = n.inputs.map((a) =>
      `<div class="bp-p is-in" data-port="${esc(a)}">`
      + `<b class="bp-pk--${portKind(a)}"></b><span>${esc(a)}</span></div>`).join('');
    const outs = n.produces.map((a) =>
      `<div class="bp-p is-out" data-port="${esc(a)}">`
      + `<span>${esc(a)}</span><b class="bp-pk--${portKind(a)}"></b></div>`).join('');
    return ins + outs;
  }
  // NO model / temperature / max-output rows, and NO call or token counts.
  //
  // They were on the card to prove the request was real, but they are engine
  // knobs, not the answer to what this step did — and three pills of jargon per
  // card, times eight cards, is what the canvas ended up being MADE of. The
  // proof still exists: the drawer carries the whole request body, the counts
  // and the tokens in -> out. The card is for the question a reader actually
  // arrives with, which is "what is this step and what did it produce".
  // What the step wrote, inline — off stage_end, which the executor fills by
  // reading the artefact the node has just written.
  //
  // The other two states matter just as much and used to render NOTHING, which
  // is what made a running node unreadable: the card counted up and the bar
  // flashed, but it never said what was being worked on, and then the content
  // appeared out of nowhere the moment the node closed. A running node now
  // names the artefact it is writing and skeletons the shape of it; a node that
  // has not started says what it will take and write.
  function previewHtml(n, st) {
    const b = (n.content || [])[0];
    const items = b ? (b.v || []).slice(0, 5) : [];
    if (items.length) {
      // `is-new` + --i drive the reveal: the panel cross-fades in and the rows
      // unroll one after another. The content lands the instant stage_end
      // arrives, which without this reads as a flash — a block of text that was
      // not there in the previous frame and is fully there in this one.
      return `<div class="bp-pv is-new">
        <div class="bp-pv__t">${esc(b.k)}</div>
        <div class="bp-pv__l">${items.map((x, i) =>
          `<div style="--i:${i}"><i>${i + 1}</i><span>${
            esc(typeof x === 'string' ? x : (x.n || ''))}</span></div>`).join('')}
          ${/* --i past the last row, so the tail lands after the list and not
                with the first item. */''}
          ${(b.v || []).length > 5
            ? `<div class="bp-pv__more" style="--i:${items.length}">+${
              (b.v || []).length - 5} more</div>` : ''}
        </div></div>${(n.content || []).length > 1
          ? `<div class="bp-pv__rest">+${n.content.length - 1} more ${
            n.content.length === 2 ? 'section' : 'sections'} — open the node</div>` : ''}`;
    }
    const out = n.produces[0];
    if (st === 'run') {
      return `<div class="bp-pv is-wip">
        <div class="bp-load">
          <span class="bp-load__g" aria-hidden="true">${CHEVRON.map((d) =>
            `<i style="animation-delay:${d}ms"></i>`).join('')}</span>
          <span class="bp-load__l">Writing${out ? ` ${esc(out)}` : ''}</span>
        </div>
      </div>`;
    }
    if (st === 'queued') {
      return `<div class="bp-pv is-todo">
        <div class="bp-pv__t">Will write</div>
        <div class="bp-pv__l"><div><i>out</i><span>${esc(out || '—')}</span></div></div>
      </div>`;
    }
    return '';
  }
  // Time, and nothing else. It is the one figure that answers a question the
  // reader has while looking at the canvas — how long did this take, how long
  // has it been going — rather than a fact about how the engine is configured.
  function footHtml(n, st, cur) {
    if (!n.tool) return '';
    if (st === 'queued') {
      return `<div class="bp-n__f"><span>waiting</span>
        <span>${n.estMinutes ? `<b>~${n.estMinutes}m</b> est` : ''}</span></div>`;
    }
    const elapsed = st === 'run' && n.t0 != null ? (cur - n.t0) * 1000 : n.ms;
    return `<div class="bp-n__f"><span>${
      st === 'run' ? 'running for' : (st === 'failed' ? 'failed after' : 'took')
    }</span><span><b>${dur(elapsed)}</b></span></div>`;
  }

  function cardHtml(n, cur) {
    const st = stateAt(n, cur);
    return `<div class="bp-n is-${st}"
        data-node="${esc(n.id)}" style="left:0px;top:0px">
      <div class="bp-n__h" data-grab>
        <span class="bp-n__dot"></span>
        <span class="bp-n__t" title="${esc(n.name)}">${esc(n.name)}</span>
        <span class="bp-n__s" data-st>${ST_LABEL[st]}</span>
      </div>
      <div class="bp-n__b">
        ${n.tool ? `<span class="bp-n__tool">${esc(n.tool)}()</span>` : ''}
        ${portsHtml(n)}
        <span data-pv>${previewHtml(n, st)}</span>
        ${n.ok === false && n.error
          ? `<div class="bp-n__note">Failed: ${esc(String(n.error).slice(0, 90))}</div>` : ''}
        ${/* No indeterminate sweep bar any more: the pixel grid in the
              preview panel is the "this is working" signal, and the footer
              already counts the elapsed time. Three things saying the same
              thing was two too many. */''}
        <span data-foot>${footHtml(n, st, cur)}</span>
      </div>
    </div>`;
  }

  /* ── build / patch the world ───────────────────────────────────────────── */
  function build() {
    const cur = cursorAt();
    // Keep the svg, replace the cards.
    [...worldEl.querySelectorAll('.bp-n')].forEach((el) => el.remove());
    cards.clear();
    worldEl.insertAdjacentHTML('beforeend', nodes.map((n) => cardHtml(n, cur)).join(''));
    nodes.forEach((n) => {
      const el = worldEl.querySelector(`[data-node="${cssEsc(n.id)}"]`);
      if (!el) return;
      cards.set(n.id, el);
      el.querySelector('[data-grab]').addEventListener('mousedown', (e) => {
        e.stopPropagation();
        drag = { id: n.id, ox: pos.get(n.id).x, oy: pos.get(n.id).y, mx: e.clientX, my: e.clientY };
      });
      el.addEventListener('click', (e) => {
        e.stopPropagation();
        if (dragged) return;
        if (selId === n.id) closeDrawer(); else openDrawer(n.id);
      });
    });
    place();
  }

  // Columns are data; y is a common top baseline every column stacks from.
  //
  // Centring each column on its own middle is what a layout engine usually
  // does, and here it produced a staircase: a card carrying a preview panel is
  // twice the height of one without, so centring put every column's top at a
  // different height and the row read as a diagonal drift rather than a
  // pipeline. A shared top edge is what makes it scan left-to-right. Vertical
  // centring of the whole graph is the camera's job, not the layout's.
  // band index per node, and the y of each band's top. paintWires needs both:
  // a wire inside a band is a short hop, a wire across bands has to be routed.
  const band = new Map();
  const bandTop = new Map();
  let perRow = 3;

  const cardH = (n) => {
    const el = cards.get(n.id);
    return el ? el.offsetHeight : 200;
  };
  // Compact cards are narrower, so more of them fit per row. 218 is what turns
  // 3-per-row into 4 on a ~1000px pane, and 4 gets an 8-node run down to two
  // rows — the point of the mode.
  const colW = () => (bp.classList.contains('is-compact') ? 218 : COL_W);

  // WHY THIS WRAPS
  // --------------
  // A run is a near-linear chain of 8-10 nodes. Laid out in one row that is
  // ~2600px of content in a ~1000px pane, so fit-to-view lands at 37% and the
  // cards are unreadable; at a readable zoom only three nodes are on screen.
  // The content's aspect ratio simply does not match the pane's.
  //
  // So the chain wraps, like text. Rows stay left-to-right (no serpentine —
  // ports are fixed left-in / right-out, and a right-to-left row would make
  // every wire in it loop backwards); the one wire per row boundary is routed
  // through the gutter below the row instead.
  function place() {
    const cols = columns(nodes, edges);
    const depths = [...cols.keys()].sort((a, b) => a - b);
    const paneW = bp.clientWidth - (drEl.classList.contains('is-on') ? drEl.offsetWidth : 0);
    const cw = colW();
    perRow = clamp(Math.floor((paneW - PAD * 2) / cw), 2, 8);

    band.clear();
    bandTop.clear();
    const hOf = new Map();       // band -> tallest stack in it
    depths.forEach((d, i) => {
      const b = Math.floor(i / perRow);
      cols.get(d).forEach((n) => band.set(n.id, b));
      let h = -ROW_GAP;
      cols.get(d).forEach((n) => { h += cardH(n) + ROW_GAP; });
      hOf.set(b, Math.max(hOf.get(b) || 0, h));
    });
    let y = TOP_Y;
    [...hOf.keys()].sort((a, b) => a - b).forEach((b) => {
      bandTop.set(b, y);
      y += hOf.get(b) + BAND_GAP;
    });

    depths.forEach((d, i) => {
      const b = Math.floor(i / perRow);
      const slot = i % perRow;
      let yy = bandTop.get(b);
      cols.get(d).forEach((n) => {
        // OVERWRITE, except where the reader dragged.
        //
        // This used to be `if (!pos.has(n.id))`, which fixed a card at whatever
        // position was correct the first time it appeared — and during a run the
        // graph GROWS, so that position goes stale. A node placed while only
        // four cards existed kept its column after two more nodes shifted the
        // depths, and the result was cards landing on top of each other
        // mid-run. The layout is derived from the graph; when the graph changes
        // the layout has to follow it.
        if (!moved.has(n.id)) pos.set(n.id, { x: PAD + slot * cw, y: yy });
        else if (!pos.has(n.id)) pos.set(n.id, { x: PAD + slot * cw, y: yy });
        yy += cardH(n) + ROW_GAP;
      });
    });

    nodes.forEach((n) => {
      const el = cards.get(n.id);
      const p = pos.get(n.id);
      if (el && p) { el.style.left = `${p.x}px`; el.style.top = `${p.y}px`; }
    });
    paintWires();
  }

  // Re-flow. Positions the reader dragged by hand are kept; everything else is
  // re-placed, which is what makes the layout follow a pane resize or the
  // compact toggle instead of staying at whatever width it was first built at.
  function relayout() {
    [...pos.keys()].forEach((k) => { if (!moved.has(k)) pos.delete(k); });
    place();
  }

  const cssEsc = (s) => String(s).replace(/["\\]/g, '\\$&');

  function portPos(id, name, dir) {
    const el = cards.get(id);
    const p = pos.get(id);
    if (!el || !p) return { x: 0, y: 0 };
    const sel = `.bp-p.is-${dir}[data-port="${cssEsc(name)}"]`;
    const port = el.querySelector(sel);
    const x = p.x + (dir === 'out' ? el.offsetWidth : 0);
    if (!port) return { x, y: p.y + 26 };
    return { x, y: p.y + port.offsetTop + port.offsetHeight / 2 };
  }

  // Inside a row: the ordinary left-to-right bezier.
  function hopPath(p1, p2) {
    const dx = Math.max(46, Math.abs(p2.x - p1.x) * .5);
    return `M${p1.x},${p1.y} C${p1.x + dx},${p1.y} ${p2.x - dx},${p2.y} ${p2.x},${p2.y}`;
  }

  // Across a row boundary: a carriage return. Out of the right edge, down into
  // the gutter, back along it, then up/down into the next row's first card.
  // Drawn orthogonally with rounded corners rather than as one bezier — a
  // bezier between two points that far apart in x and close in y renders as a
  // giant loop across the whole canvas, and this reads like a board trace,
  // which is the language the rest of the screen is already speaking.
  function wrapPath(p1, p2, gy) {
    const gx = p1.x + 30;
    const hx = Math.max(PAD * .4, p2.x - 30);
    const r = 12;
    const down1 = gy > p1.y ? 1 : -1;
    const down2 = p2.y > gy ? 1 : -1;
    return [
      `M${p1.x},${p1.y}`,
      `L${gx - r},${p1.y}`,
      `Q${gx},${p1.y} ${gx},${p1.y + r * down1}`,
      `L${gx},${gy - r * down1}`,
      `Q${gx},${gy} ${gx - r},${gy}`,
      `L${hx + r},${gy}`,
      `Q${hx},${gy} ${hx},${gy + r * down2}`,
      `L${hx},${p2.y - r * down2}`,
      `Q${hx},${p2.y} ${hx + r},${p2.y}`,
      `L${p2.x},${p2.y}`,
    ].join(' ');
  }

  function paintWires() {
    const cur = cursorAt();
    let d = '';
    let mx = 0; let my = 0;
    pos.forEach((p, id) => {
      const el = cards.get(id);
      mx = Math.max(mx, p.x + (el ? el.offsetWidth : 220));
      my = Math.max(my, p.y + (el ? el.offsetHeight : 200));
    });
    edges.forEach((e) => {
      const a = nodes.find((n) => n.id === e.from);
      const b = nodes.find((n) => n.id === e.to);
      if (!a || !b) return;
      const from = a.produces[0] || '';
      const to = b.inputs[0] || '';
      const p1 = portPos(a.id, from, 'out');
      const p2 = portPos(b.id, to, 'in');
      const sa = stateAt(a, cur);
      const sb = stateAt(b, cur);
      // A wire is live only when the upstream has finished and the downstream
      // is going — that is the moment data is actually crossing it.
      const cls = (sa === 'done' && sb === 'run') ? 'bp-w is-on is-flow'
        : (sa === 'done' ? 'bp-w is-done' : 'bp-w');
      const ba = band.get(a.id) || 0;
      const bb = band.get(b.id) || 0;
      d += `<path class="${cls}" d="${
        bb > ba ? wrapPath(p1, p2, bandTop.get(bb) - BAND_GAP / 2) : hopPath(p1, p2)
      }"/>`;
    });
    svg.innerHTML = d;
    svg.setAttribute('width', String(mx + 80));
    svg.setAttribute('height', String(my + 80));
  }

  // Only the mutable bits. Rebuilding every card each second would kill a
  // hover, cancel a drag mid-gesture and reset the drawer's scroll.
  function patch() {
    const cur = cursorAt();
    nodes.forEach((n) => {
      const el = cards.get(n.id);
      if (!el) return;
      const st = stateAt(n, cur);
      ['queued', 'run', 'done', 'failed'].forEach((k) =>
        el.classList.toggle(`is-${k}`, k === st));
      el.classList.toggle('is-sel', n.id === selId);
      const lab = el.querySelector('[data-st]');
      if (lab) lab.textContent = ST_LABEL[st];
      const foot = el.querySelector('[data-foot]');
      if (foot) foot.innerHTML = footHtml(n, st, cur);
      const pv = el.querySelector('[data-pv]');
      if (pv) {
        const next = previewHtml(n, st);
        if (pv.innerHTML !== next) { pv.innerHTML = next; }
      }
    });
    paintWires();
    paintNow();
    paintBar();
  }

  /* ── "where are we now" ───────────────────────────────────────────────── */
  function paintNow() {
    const cur = cursorAt();
    const states = nodes.map((n) => stateAt(n, cur));
    const i = states.indexOf('run');
    const failed = states.indexOf('failed');
    const done = states.filter((s) => s === 'done').length;
    const focus = i >= 0 ? nodes[i] : (failed >= 0 ? nodes[failed] : nodes[nodes.length - 1]);
    // What comes next. Only meaningful while something IS running: between
    // nodes (or before the first one) `focus` falls back to the last card, and
    // slicing from 0 then found that same card — the panel printed the same
    // name twice, once as "now" and once as "next".
    const next = i >= 0
      ? nodes.slice(i + 1).find((n) => stateAt(n, cur) === 'queued')
      : null;
    if (!focus) {
      nowEl.innerHTML = '<span class="bp-now__k">Where the run is now</span>'
        + '<div class="bp-now__sub">Waiting for the first node.</div>';
      return;
    }
    const st = stateAt(focus, cur);
    const total = Math.max(nodes.length, meta.nodesPlanned || 0);
    // Node progress, and the run's own output when there is any. No call count
    // and no token total: they are the same engine bookkeeping that came off
    // the cards, and they belong in the drawer with the rest of it.
    const bits = [`${done} / ${total} nodes`];
    if (meta.instrumentedDecisions) bits.push(`${num(meta.decisions)} decisions`);
    if (meta.gaps) bits.push(`${num(meta.gaps)} gaps recovered`);
    nowEl.innerHTML = `
      <span class="bp-now__k">Where the run is now<i class="bp-now__x">${
        nowEl.classList.contains('is-min') ? '＋' : '－'}</i></span>
      <div class="bp-now__h is-${st}">${st === 'run' || st === 'done' || st === 'failed'
        ? '<s></s>' : ''}<span title="${esc(focus.name)}">${esc(focus.name)}</span></div>
      <div class="bp-now__sub">${focus.tool ? `<code>${esc(focus.tool)}()</code><br>` : ''}
        ${esc(String(focus.desc || '').slice(0, 96))}</div>
      ${next ? `<div class="bp-now__next">Next
        <b>${esc(next.name)}</b>${next.produces[0]
          ? ` <span>→ ${esc(next.produces[0])}</span>` : ''}</div>` : ''}
      ${/* One segment per PLANNED node. Only a few cards are drawn now, so
            without the padding this bar would shrink to three segments and
            report a run that is nearly over. */''}
      <div class="bp-now__ln">${nodes.map((n) =>
        `<i class="is-${stateAt(n, cur)}"></i>`).join('')
        + '<i></i>'.repeat(Math.max(0, total - nodes.length))}</div>
      <div class="bp-now__mt">${bits.join(' · ')}</div>`;
  }

  /* ── toolbar ──────────────────────────────────────────────────────────── */
  function paintBar() {
    const cur = cursorAt();
    const compact = bp.classList.contains('is-compact');
    const zoom = `
      <span class="bp-bar__sep"></span>
      <button data-zo title="Zoom out">−</button>
      <span class="bp-bar__z">${Math.round(sc * 100)}%</span>
      <button data-zi title="Zoom in">+</button>
      <button data-fit title="Fit to view">⤢</button>
      <button class="${compact ? 'is-on' : ''}" data-compact
        title="${compact ? 'Expand nodes' : 'Collapse to overview'}">${compact ? '⊞' : '⊟'}</button>
      <button data-theme-btn title="Toggle light / dark">${bp.getAttribute('data-theme') === 'dark' ? '☀' : '◐'}</button>`;

    if (meta.live) {
      // A live run has one honest position on its own timeline: now. There is
      // nothing to scrub toward, so no slider is offered.
      const el = meta.t0 ? (nowSec() - meta.t0) * 1000 : null;
      barEl.innerHTML = `
        <button class="is-on" data-live title="Follow the run">●</button>
        <span class="bp-bar__t">Running · <b data-el>${dur(el)}</b> elapsed</span>${zoom}`;
    } else {
      const span = Math.max(1, (meta.tEnd || 0) - (meta.t0 || 0));
      const at = clamp(((cursor != null ? cursor : meta.tEnd) - meta.t0) / span, 0, 1);
      barEl.innerHTML = `
        <button class="${playing ? 'is-on' : ''}" data-play title="Play / pause">${playing ? '❚❚' : '▶'}</button>
        <button data-rew title="Back to start">↺</button>
        <input type="range" min="0" max="1000" value="${Math.round(at * 1000)}" data-scrub>
        <span class="bp-bar__t"><b>${dur((cursorAt() - meta.t0) * 1000)}</b> / ${dur(span * 1000)}</span>${zoom}`;
    }
    wireBar();
  }

  function wireBar() {
    const q = (s) => barEl.querySelector(s);
    q('[data-zi]')?.addEventListener('click', () => { setScale(sc * 1.2); });
    q('[data-zo]')?.addEventListener('click', () => { setScale(sc / 1.2); });
    q('[data-fit]')?.addEventListener('click', fit);
    q('[data-compact]')?.addEventListener('click', () => {
      bp.classList.toggle('is-compact');
      // Card widths and heights both changed, so hand-dragged positions no
      // longer mean what they meant. A view-mode switch resets the layout.
      moved.clear();
      pos.clear();
      place();
      userMoved = false;
      follow(true);
      paintBar();
    });
    q('[data-theme-btn]')?.addEventListener('click', () => {
      const dark = bp.getAttribute('data-theme') === 'dark';
      if (dark) bp.removeAttribute('data-theme');
      else bp.setAttribute('data-theme', 'dark');
      try { localStorage.setItem('loka:bp-theme', dark ? 'light' : 'dark'); } catch (e) { /* noop */ }
      paintBar();
    });
    q('[data-live]')?.addEventListener('click', () => { userMoved = false; follow(true); });
    q('[data-play]')?.addEventListener('click', () => {
      if (cursor == null || cursor >= meta.tEnd) cursor = meta.t0;
      playing = !playing;
      paintBar();
    });
    q('[data-rew]')?.addEventListener('click', () => {
      cursor = meta.t0; playing = false; patch();
    });
    q('[data-scrub]')?.addEventListener('input', (e) => {
      playing = false;
      const span = Math.max(1, (meta.tEnd || 0) - (meta.t0 || 0));
      cursor = meta.t0 + (Number(e.target.value) / 1000) * span;
      patch();
    });
  }

  /* ── evidence drawer ──────────────────────────────────────────────────── */
  function blobBtn(v, label) {
    const ref = refOf(v);
    if (!ref) return '';
    return `<button class="bp-full" data-blob="${ref.off}:${ref.len}">Load full ${label} · ${num(ref.len)}B</button>`;
  }
  // One extracted block: its heading, then every row with whatever fields the
  // extractor put on it —
  //   n  the thing itself (a persona's role, an agent name, a section title)
  //   s  a qualifier (its institution, "quote post · round 3")
  //   d  the substance (the objective, the post text, the section's opening)
  //   c  chips (authority 5, influence 4)
  // Dropping `s` and `c` is what turned a fully specified persona into a bare
  // name, and dropping every block after the first is what hid the action mix
  // and the report's own summary.
  // A distribution block: label, bar, count. Bars are relative to the biggest
  // row, not to a total — the question these answer is "where does the weight
  // sit", and a 3% slice of a total is unreadable at this width.
  function distHtml(b) {
    const rows = (b.v || []).slice(0, 12);
    if (!rows.length) return '';
    const max = Math.max(1, ...rows.map((r) => r.q || 0));
    return `<div class="bp-dk">${esc(b.k)}</div>
      ${b.note ? `<div class="bp-note">${esc(b.note)}</div>` : ''}
      <div class="bp-dist">${rows.map((r) => `
        <div class="bp-dist__r" title="${esc(r.n)} — ${num(r.q)}">
          <span class="bp-dist__l">${esc(r.n)}</span>
          <span class="bp-dist__b"><i style="width:${(r.q / max * 100).toFixed(1)}%"></i></span>
          <span class="bp-dist__q">${num(r.q)}</span>
        </div>`).join('')}
        ${(b.v || []).length > 12
          ? `<div class="bp-more">+${(b.v || []).length - 12} more</div>` : ''}
      </div>`;
  }

  // ── Activity over time ──────────────────────────────────────────────────
  //
  // A LINE, not the bars this used to be. Round number is time, and bars say
  // "these are unordered categories" while a line says "this changed" — which
  // is the whole question about a debate: did it build, hold, or die out.
  //
  // Marks per the house spec: 2px stroke, round caps, hairline solid baseline
  // (never dashed), a single filled area beneath at low alpha, and only the
  // peak and the endpoint labelled — a number on every point goes unread.
  function areaHtml(b) {
    const rows = b.v || [];
    if (rows.length < 2) {
      // Two points is not a trend. One round of activity is a number.
      return rows.length ? distHtml({ ...b, t: 'dist' }) : '';
    }
    const W = 300;
    const H = 64;
    const PADX = 4;
    const max = Math.max(1, ...rows.map((r) => r.q || 0));
    const x = (i) => PADX + (i / (rows.length - 1)) * (W - PADX * 2);
    const y = (v) => H - 6 - ((v || 0) / max) * (H - 16);
    const line = rows.map((r, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(r.q).toFixed(1)}`).join(' ');
    const area = `${line} L${x(rows.length - 1).toFixed(1)},${H - 6} L${x(0).toFixed(1)},${H - 6} Z`;
    const peak = rows.reduce((a, r, i) => (r.q > rows[a].q ? i : a), 0);
    const marks = [peak, rows.length - 1].filter((v, i, arr) => arr.indexOf(v) === i);
    return `<div class="bp-dk">${esc(b.k)}</div>
      ${b.note ? `<div class="bp-note">${esc(b.note)}</div>` : ''}
      <div class="bp-chart">
        <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" class="bp-area" role="img"
             aria-label="${esc(b.k)}">
          <path class="bp-area__f" d="${area}"/>
          <path class="bp-area__l" d="${line}"/>
          <line class="bp-ax" x1="0" y1="${H - 6}" x2="${W}" y2="${H - 6}"/>
          ${rows.map((r, i) => `<circle class="bp-area__d${marks.includes(i) ? ' is-on' : ''}"
            cx="${x(i).toFixed(1)}" cy="${y(r.q).toFixed(1)}" r="${marks.includes(i) ? 4 : 2.5}"
            ><title>round ${esc(r.n)} — ${num(r.q)}</title></circle>`).join('')}
        </svg>
        <div class="bp-chart__ax">
          <span>round ${esc(rows[0].n)}</span>
          <span>peak ${num(rows[peak].q)}</span>
          <span>round ${esc(rows[rows.length - 1].n)}</span>
        </div>
      </div>`;
  }

  // ── Two measures per item ───────────────────────────────────────────────
  //
  // The one shape a bar cannot carry: authority AND influence together. Ranking
  // either alone cannot answer "is the power concentrated or spread", which is
  // the question the plot exists for.
  //
  // One series, one hue — so no categorical palette and nothing to validate.
  // Dots are 9px with a 2px surface ring so overlapping institutions stay
  // countable, and only the extreme corner is labelled.
  function xyHtml(b) {
    const rows = b.v || [];
    if (!rows.length) return '';
    const ax = b.ax || {};
    const W = 300;
    const H = 150;
    const P = 22;
    const xm = Math.max(1, ax.xmax || Math.max(...rows.map((r) => r.x)));
    const ym = Math.max(1, ax.ymax || Math.max(...rows.map((r) => r.y)));
    const px = (v) => P + (v / xm) * (W - P - 8);
    const py = (v) => H - P - (v / ym) * (H - P - 8);
    // The institution furthest from the origin — the one that both decides and
    // is listened to. Direct-labelled; everything else lives in the tooltip.
    const lead = rows.reduce((a, r) => ((r.x * r.x + r.y * r.y) > (a.x * a.x + a.y * a.y) ? r : a), rows[0]);
    const ticks = [0, xm / 2, xm];
    return `<div class="bp-dk">${esc(b.k)}</div>
      ${b.note ? `<div class="bp-note">${esc(b.note)}</div>` : ''}
      <div class="bp-chart">
        <svg viewBox="0 0 ${W} ${H}" class="bp-xy" role="img" aria-label="${esc(b.k)}">
          ${ticks.map((t) => `<line class="bp-grid" x1="${px(t).toFixed(1)}" y1="8"
            x2="${px(t).toFixed(1)}" y2="${H - P}"/>`).join('')}
          ${[0, ym / 2, ym].map((t) => `<line class="bp-grid" x1="${P}" y1="${py(t).toFixed(1)}"
            x2="${W - 4}" y2="${py(t).toFixed(1)}"/>`).join('')}
          <line class="bp-ax" x1="${P}" y1="${H - P}" x2="${W - 4}" y2="${H - P}"/>
          <line class="bp-ax" x1="${P}" y1="8" x2="${P}" y2="${H - P}"/>
          ${rows.map((r) => `<circle class="bp-xy__d${r === lead ? ' is-on' : ''}"
            cx="${px(r.x).toFixed(1)}" cy="${py(r.y).toFixed(1)}" r="4.5"
            ><title>${esc(r.n)} — ${esc(ax.x || 'x')} ${r.x}, ${esc(ax.y || 'y')} ${r.y}</title></circle>`).join('')}
          ${ticks.map((t) => `<text class="bp-tick" x="${px(t).toFixed(1)}" y="${H - P + 11}"
            text-anchor="middle">${t}</text>`).join('')}
          ${[0, ym].map((t) => `<text class="bp-tick" x="${P - 5}" y="${(py(t) + 3).toFixed(1)}"
            text-anchor="end">${t}</text>`).join('')}
        </svg>
        <div class="bp-chart__ax">
          <span>${esc(ax.x || 'x')} →</span>
          <span>↑ ${esc(ax.y || 'y')}</span>
          <span>${esc(lead.n)}</span>
        </div>
      </div>`;
  }

  const MAX_ROWS = 14;
  const CHIP_MAX = 46;               // longest label that still reads as a tag

  // FOUR FORMS, chosen from the DATA rather than from which stage produced it.
  //
  // Everything used to render as a full-width row with a hairline under it. That
  // is right for a record — an institution with a mandate, an authority score
  // and a category — and wrong for a bare label: six one-word domains became
  // six rows and 200px of drawer, reading as a stack of headings rather than as
  // a set of six things. So:
  //
  //   one bare label, short   ->  inline beside the heading (it is a fact)
  //   one bare label, long    ->  a paragraph (it is prose)
  //   many bare labels, short ->  chips (it is a set)
  //   anything with substance ->  rows (it is a record)
  //
  // The rule is on the shape of the row: does it carry a qualifier, a
  // description or chips of its own? If not, it is a label.
  function blockHtml(b) {
    if (b && b.t === 'dist') return distHtml(b);
    if (b && b.t === 'area') return areaHtml(b);
    if (b && b.t === 'xy') return xyHtml(b);
    const rows = (b.v || []);
    if (!rows.length) return '';

    const label = (x) => String(typeof x === 'string' ? x : ((x && x.n) || ''));
    const bare = rows.every((x) => typeof x === 'string'
      || (x && !x.s && !x.d && !(x.c && x.c.length)));
    const longest = rows.reduce((m, x) => Math.max(m, label(x).length), 0);
    const head = `<div class="bp-dk">${esc(b.k)}</div>`;
    const note = b.note ? `<div class="bp-note">${esc(b.note)}</div>` : '';

    if (bare && rows.length === 1) {
      const v = label(rows[0]);
      // A count of one is not a list. Short values sit on the heading's line;
      // long ones are prose and get the room prose needs.
      return longest <= CHIP_MAX
        ? `<div class="bp-kv"><i>${esc(b.k)}</i><b>${esc(v)}</b></div>${note}`
        : `${head}${note}<div class="bp-dv bp-dv--lead">${esc(v)}</div>`;
    }

    if (bare && longest <= CHIP_MAX) {
      const show = rows.slice(0, 24);
      return `${head}${note}
        <div class="bp-chips">${show.map((x, i) =>
          `<span style="--i:${i}">${esc(label(x))}</span>`).join('')}
          ${rows.length > show.length
            ? `<em>+${rows.length - show.length} more</em>` : ''}
        </div>`;
    }

    return `${head}${note}
      <ul class="bp-li bp-li--rich">${rows.slice(0, MAX_ROWS).map((x, i) => {
        if (typeof x === 'string') return `<li style="--i:${i}"><span>${esc(x)}</span></li>`;
        const chips = (x.c || []).filter(Boolean);
        return `<li style="--i:${i}"><span>
          <b>${esc(x.n || '')}</b>
          ${x.s ? `<i class="bp-q">${esc(x.s)}</i>` : ''}
          ${x.d ? `<s>${esc(x.d)}</s>` : ''}
          ${chips.length ? `<em>${chips.map((c) =>
            `<code>${esc(c)}</code>`).join('')}</em>` : ''}
        </span></li>`;
      }).join('')}
        ${rows.length > MAX_ROWS
          ? `<li><span class="bp-more">+${rows.length - MAX_ROWS} more in ${
            esc((b.k || '').toLowerCase())}</span></li>` : ''}
      </ul>`;
  }

  // THREE PANES, not one scroll.
  //
  // The old drawer stacked identity, the call mechanics and the output in that
  // order, so opening "Stakeholder expansion" to see its ten organizations
  // meant scrolling past three screens of raw request JSON to reach them — the
  // thing you came for was last, behind the thing you cared least about. And
  // the raw model response duplicated, in unreadable form, exactly what the
  // extracted blocks show below it.
  //
  // Output is the default because it is the answer. Call is the receipt. About
  // is the contract, which you read once.
  const DR_TABS = [
    ['out', 'Output'],
    ['call', 'Call'],
    ['about', 'About'],
  ];
  let drTab = 'out';

  function drawerHtml(n) {
    const cur = cursorAt();
    const st = stateAt(n, cur);
    const c = n.call || {};
    const inp = c.input || {};
    const out = textOf((c.output || {}).content);
    const req = {
      node_id: n.id, tool: n.tool || null,
      model: inp.model || c.model || null,
      temperature: inp.temperature, max_tokens: inp.max_tokens,
      turns: inp.turns, json_mode: inp.json_mode,
    };
    const isSim = /simulation/.test(n.tool || '');
    // The Population tab browses the personas this step wrote; the node proves
    // they exist and shows their shape.
    // `institution` alone matched the simulation node too — its block is headed
    // "What the institutions said" — and offering to browse the population from
    // a node that did not build it points the reader at the wrong screen.
    const hasPersonas = /profile_generation|world_building/.test(n.tool || '')
      || (n.content || []).some((b) => /persona|institutions placed/i.test(b.k || ''));

    const paneOut = `
      ${(n.content || []).length ? n.content.map(blockHtml).join('')
        : `<div class="bp-dk">What it wrote</div><div class="bp-todo">${
          st === 'done' ? 'The summariser read nothing from this step\u2019s artefact — there is no extractor for it yet.'
            : st === 'run' ? 'Being written now — the artefact lands when the step ends.'
            : st === 'failed' ? 'This step failed before it wrote its artefact.'
            : 'This step has not started.'}</div>`}

      ${hasPersonas && onNavigate ? `<button class="bp-jump" data-goto="population">
        Browse every persona in Population →</button>` : ''}

      ${isSim && !meta.instrumentedDecisions ? `
        <div class="bp-dk">Attributes read · what happens when one is missing</div>
        <div class="bp-todo">Not instrumented yet. <code>agent_step</code> and
          <code>fallback</code> events are P2/P3 of the observatory plan; once they land,
          this shows which attributes each decision consulted and which were estimated by
          the model and tagged <code>LLM_ESTIMATED</code>.<br>
          No zero is printed here — <b>&ldquo;0 decisions&rdquo;</b> would be a claim about this
          run, and the true statement is a claim about our instrumentation.</div>` : ''}`;

    const paneCall = `
      ${n.llm ? `<div class="bp-dk">Request parameters (as sent)</div>
        <pre>${esc(JSON.stringify(req, null, 1))}</pre>` : ''}
      ${/* No prompt text. The system prompt went first (boilerplate, long, and
            the part a competitor would most want); the last user turn follows it
            for the same reason — what a reader needs from this pane is that the
            request was real and what came back, and the parameters above plus
            the response below carry both. */''}
      ${out ? `<div class="bp-dk">Model response</div><pre class="bp-out">${esc(out)}</pre>
        ${blobBtn((c.output || {}).content, 'response')}` : ''}
      <div class="bp-cells">
        <div><i>Duration</i>${st === 'run' && n.t0 ? dur((cur - n.t0) * 1000) : dur(n.ms)}</div>
        <div><i>Calls</i>${n.llm}</div>
        <div title="${num(n.tin)} in → ${num(n.tout)} out"><i>Tokens in → out</i>${
          n.tin ? `${kTok(n.tin)} → ${kTok(n.tout)}` : '—'}</div>
      </div>
      ${n.toolNames.length ? `<div class="bp-dk">Methods it called</div><ul class="bp-li">${
        n.toolNames.map((x) => `<li><i>tool</i><span>${esc(x)}()</span></li>`).join('')}</ul>` : ''}
      ${!n.llm ? `<div class="bp-todo">No traced model call on this step.${
        isSim ? ' The simulation runs in a subprocess that calls the model through'
          + ' camel-ai directly, so its calls never pass the traced client.' : ''}</div>` : ''}`;

    const paneAbout = `
      ${n.desc ? `<div class="bp-dk">What this step is asked to do</div>
        <div class="bp-dv">${esc(n.desc)}</div>` : ''}
      ${n.inputs.length ? `<div class="bp-dk">Takes</div><ul class="bp-li">${
        n.inputs.map((a) => `<li><i>in</i><span>${esc(a)}</span></li>`).join('')}</ul>` : ''}
      ${n.produces.length ? `<div class="bp-dk">Produces</div><ul class="bp-li">${
        n.produces.map((a) => `<li><i>out</i><span>${esc(a)}</span></li>`).join('')}</ul>` : ''}
      ${c.by ? `<div class="bp-dk">Called by</div>
        <div class="bp-dv"><code>${esc(c.by)}()</code>${c.at ? ` · line ${c.at}` : ''}</div>` : ''}
      ${n.note ? `<div class="bp-dk">Note</div><div class="bp-dv">${esc(n.note)}</div>` : ''}
      ${meta.chainedEdges ? `<div class="bp-dk">About the wires</div>
        <div class="bp-todo">Wires currently follow <b>execution order</b>. That is true —
          the executor runs nodes serially — but the real DAG\u2019s forks (optimistic vs
          pessimistic simulation, say) are not drawn yet. That needs
          <code>stage_start</code> to carry its deps.</div>` : ''}
      <div class="bp-hint">Drag a node to move it, drag the canvas to pan, scroll to zoom.
        Click the background to close.</div>`;

    const panes = { out: paneOut, call: paneCall, about: paneAbout };
    return `
      <div class="bp-dr__h">
        <b>${esc(n.name)}<code>${esc(n.tool ? `${n.tool}() · ${n.id}` : n.id)}</code></b>
        <button class="bp-dr__x" data-x>✕</button>
      </div>
      <div class="bp-dr__tabs">${DR_TABS.map(([k, label]) =>
        `<button class="${k === drTab ? 'is-on' : ''}" data-drtab="${k}">${label}</button>`).join('')}
      </div>
      <div class="bp-dr__body">${panes[drTab] || paneOut}</div>`;
  }

  function openDrawer(id) {
    const n = nodes.find((x) => x.id === id);
    if (!n) return;
    if (selId !== id) drTab = 'out';
    selId = id;
    cards.forEach((el, k) => el.classList.toggle('is-sel', k === id));
    drEl.innerHTML = drawerHtml(n);
    drEl.classList.add('is-on');
    drEl.querySelector('[data-x]')?.addEventListener('click', closeDrawer);
    drEl.querySelectorAll('[data-drtab]').forEach((b) =>
      b.addEventListener('click', () => { drTab = b.dataset.drtab; openDrawer(id); }));
    drEl.querySelector('[data-goto]')?.addEventListener('click', () => {
      if (onNavigate) onNavigate(drEl.querySelector('[data-goto]').dataset.goto);
    });
    drEl.querySelectorAll('[data-blob]').forEach((b) =>
      b.addEventListener('click', async () => {
        const [off, len] = b.dataset.blob.split(':').map(Number);
        b.textContent = 'Loading…';
        const text = await fetchTraceBlob(
          { runId: meta.runId, projectId: meta.project }, { off, len });
        const pre = b.previousElementSibling;
        if (pre && pre.tagName === 'PRE') pre.textContent = text || '(empty)';
        b.remove();
      }));
  }
  function closeDrawer() {
    drEl.classList.remove('is-on');
    selId = null;
    cards.forEach((el) => el.classList.remove('is-sel'));
  }

  /* ── camera ───────────────────────────────────────────────────────────── */
  // Snap the pan to whole pixels. A fractional translate puts every glyph edge
  // on a half pixel, which reads as a second layer of blur on top of whatever
  // the scale is already doing.
  let lastView = '';
  function applyView() {
    const t = `translate(${Math.round(ox)}px,${Math.round(oy)}px) scale(${sc})`;
    // Skip a no-op write. `follow()` eases the camera every tick, and once it
    // has converged the rounded values stop changing — re-assigning the same
    // transform would make the layer re-rasterise for nothing.
    if (t === lastView) return;
    lastView = t;
    worldEl.style.transform = t;
    dotsEl.style.backgroundPosition = `${Math.round(ox)}px ${Math.round(oy)}px`;
    dotsEl.style.backgroundSize = `${26 * sc}px ${26 * sc}px`;
    const z = barEl.querySelector('.bp-bar__z');
    if (z) z.textContent = `${Math.round(sc * 100)}%`;
  }

  // The compositing hint lives only for the length of a gesture. Kept on, the
  // layer never re-rasterises and the text stays soft at any scale but 1.
  let settle = null;
  function moving() {
    worldEl.classList.add('is-moving');
    if (settle) clearTimeout(settle);
    settle = setTimeout(() => {
      settle = null;
      worldEl.classList.remove('is-moving');
    }, 180);
  }

  // Zoom in fixed steps, rounded to whole percents. Arbitrary values like
  // 1.1737 give the rasteriser nothing to align glyph stems to.
  function setScale(v) {
    sc = Math.round(clamp(v, .24, 2.2) * 100) / 100;
    userMoved = true;
    moving();
    applyView();
  }

  function bounds() {
    let x1 = 0; let y0 = Infinity; let y1 = -Infinity;
    pos.forEach((p, id) => {
      const el = cards.get(id);
      x1 = Math.max(x1, p.x + (el ? el.offsetWidth : 220));
      y0 = Math.min(y0, p.y);
      y1 = Math.max(y1, p.y + (el ? el.offsetHeight : 200));
    });
    return { x1, y0: y0 === Infinity ? 0 : y0, y1: y1 === -Infinity ? 0 : y1 };
  }
  function fit() {
    userMoved = true;
    const b = bounds();
    const w = bp.clientWidth - (drEl.classList.contains('is-on') ? drEl.offsetWidth : 0);
    const h = bp.clientHeight;
    sc = Math.round(clamp(Math.min((w - 120) / Math.max(1, b.x1),
      (h - 150) / Math.max(1, b.y1 - b.y0)), .24, 1.4) * 100) / 100;
    ox = (w - b.x1 * sc) / 2;
    oy = (h - (b.y1 - b.y0) * sc) / 2 - b.y0 * sc;
    applyView();
  }
  // Horizontal follow only — chasing the node's y as well leaves the top half
  // of the pane permanently empty, because the camera would be tracking a
  // point when what the reader is looking at is a graph.
  //
  // And when the whole graph already fits, there is nothing to follow: an
  // early run has three nodes, and "keep the running one at 36% of the width"
  // pushed the first node off the left edge to honour a rule that only matters
  // once the graph is wider than the pane.
  function follow(immediate) {
    if (userMoved || !nodes.length) return;
    const cur = cursorAt();
    const n = nodes.find((x) => stateAt(x, cur) === 'run') || nodes[nodes.length - 1];
    const el = cards.get(n.id);
    const p = pos.get(n.id);
    if (!el || !p) return;
    const w = bp.clientWidth - (drEl.classList.contains('is-on') ? drEl.offsetWidth : 0);
    const h = bp.clientHeight;
    const b = bounds();
    // Now that the graph wraps, it is roughly pane-width and grows DOWNWARD.
    // So x centres on the whole graph and y is what follows the run — the
    // opposite of the single-row version, where x followed and y was fixed.
    const fitsX = b.x1 * sc <= w - 40;
    const fitsY = (b.y1 - b.y0) * sc <= h - 120;
    const tx = fitsX
      ? (w - b.x1 * sc) / 2
      : clamp(w * .5 - (p.x + el.offsetWidth / 2) * sc, w - b.x1 * sc - 40, 40);
    // Clamped to the content, so following the last row scrolls the rows above
    // into view instead of parking one card in the middle of an empty pane.
    const ty = fitsY
      ? h / 2 - ((b.y0 + b.y1) / 2) * sc
      : clamp(h * .45 - (p.y + el.offsetHeight / 2) * sc,
        h - b.y1 * sc - 40, 40 - b.y0 * sc + 40);
    const k = immediate ? 1 : .1;
    ox += (tx - ox) * k;
    oy += (ty - oy) * k;
    applyView();
  }

  /* ── input ────────────────────────────────────────────────────────────── */
  let pan = null;
  let drag = null;
  let dragged = false;

  const onDown = (e) => {
    if (e.target.closest('.bp-n') || e.target.closest('.bp-bar')
      || e.target.closest('.bp-dr') || e.target.closest('.bp-now')) return;
    pan = { x: e.clientX - ox, y: e.clientY - oy };
    userMoved = true;
    stageEl.classList.add('is-drag');
  };
  const onMove = (e) => {
    if (pan) { ox = e.clientX - pan.x; oy = e.clientY - pan.y; moving(); applyView(); }
    if (drag) {
      dragged = true;
      moved.add(drag.id);
      const p = pos.get(drag.id);
      p.x = Math.round(drag.ox + (e.clientX - drag.mx) / sc);
      p.y = Math.round(drag.oy + (e.clientY - drag.my) / sc);
      const el = cards.get(drag.id);
      if (el) { el.style.left = `${p.x}px`; el.style.top = `${p.y}px`; }
      paintWires();
    }
  };
  const onUp = () => {
    pan = null; drag = null;
    stageEl.classList.remove('is-drag');
    // Cleared on the next tick so the click that ends a drag does not also
    // open the drawer.
    setTimeout(() => { dragged = false; }, 0);
  };
  const onWheel = (e) => {
    e.preventDefault();
    userMoved = true;
    const r = bp.getBoundingClientRect();
    const mx = e.clientX - r.left;
    const my = e.clientY - r.top;
    // Rounded to whole percents, same reason as setScale: an arbitrary scale
    // like 1.1737 gives the rasteriser no pixel grid to align glyph stems to.
    const ns = Math.round(clamp(sc * Math.exp(-e.deltaY * .0014), .24, 2.2) * 100) / 100;
    if (ns === sc) return;
    ox = mx - (mx - ox) * (ns / sc);
    oy = my - (my - oy) * (ns / sc);
    sc = ns;
    moving();
    applyView();
  };
  const onStageClick = (e) => {
    if (!e.target.closest('.bp-n') && !e.target.closest('.bp-dr')
      && !e.target.closest('.bp-bar')) closeDrawer();
  };

  // The HUD floats over the top-left of the canvas, so on a wrapped graph it
  // can sit on the first card. Collapsing it to one line is a smaller change
  // than moving it — top-left is where "where are we" belongs — and it leaves
  // the choice with whoever is reading.
  nowEl.addEventListener('click', () => {
    nowEl.classList.toggle('is-min');
    paintNow();
  });

  stageEl.addEventListener('mousedown', onDown);
  window.addEventListener('mousemove', onMove);
  window.addEventListener('mouseup', onUp);
  stageEl.addEventListener('wheel', onWheel, { passive: false });
  stageEl.addEventListener('click', onStageClick);

  /* ── clock ────────────────────────────────────────────────────────────── */
  let tick = null;
  function startTick() {
    stopTick();
    tick = setInterval(() => {
      if (!bp.isConnected) { stopTick(); return; }
      if (playing && meta.tEnd) {
        cursor = (cursor == null ? meta.t0 : cursor) + 1;
        if (cursor >= meta.tEnd) { cursor = meta.tEnd; playing = false; }
        patch();
      } else if (meta.live) {
        // Only the cheap bits: the elapsed counters and any state that flipped.
        const el = barEl.querySelector('[data-el]');
        if (el && meta.t0) el.textContent = dur((nowSec() - meta.t0) * 1000);
        patch();
      }
      follow(false);
    }, 1000);
  }
  function stopTick() { if (tick) { clearInterval(tick); tick = null; } }

  /* ── public ───────────────────────────────────────────────────────────── */
  function update(next) {
    const prevIds = nodes.map((n) => n.id).join('|');
    meta = (next && next.meta) || {};
    nodes = (next && next.nodes) || [];
    edges = (next && next.edges) || [];
    // Drop remembered positions for nodes that no longer exist, so a project
    // switch cannot leave a stale card floating in the layout.
    const live = new Set(nodes.map((n) => n.id));
    [...pos.keys()].forEach((k) => { if (!live.has(k)) pos.delete(k); });
    if (nodes.map((n) => n.id).join('|') !== prevIds) build();
    patch();
    if (selId && nodes.some((n) => n.id === selId)) openDrawer(selId);
    startTick();
  }
  function destroy() {
    stopTick();
    if (settle) { clearTimeout(settle); settle = null; }
    try { ro.disconnect(); } catch (e) { /* noop */ }
    window.removeEventListener('mousemove', onMove);
    window.removeEventListener('mouseup', onUp);
  }

  // The wrap width is a function of the pane, so a pane that changes size has
  // to re-flow. Without this the graph keeps whatever row length it was first
  // built at — including the very first build, which can happen before the tab
  // has been laid out and therefore at the wrong width.
  let lastPerRow = 0;
  const ro = new ResizeObserver(() => {
    const cw = colW();
    const paneW = bp.clientWidth - (drEl.classList.contains('is-on') ? drEl.offsetWidth : 0);
    const next = clamp(Math.floor((paneW - PAD * 2) / cw), 2, 8);
    if (next !== lastPerRow) { lastPerRow = next; relayout(); follow(true); }
    else applyView();
  });
  ro.observe(bp);

  build();
  lastPerRow = perRow;
  paintNow();
  paintBar();
  follow(true);
  startTick();
  return { update, destroy };
}
