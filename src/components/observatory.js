// Observatory — the run as an assembly pipeline you can open at any point.
//
// LAYOUT
// ------
// Header (question + run KPIs) / pipeline band (five stations) / a focus
// strip for the selected stage's data contract / three columns: the
// workstream, the world slice that stage wrote, the selected event.
//
// The workstream is the part that earns the screen. Earlier versions listed
// what a step produced — a stage's output is a result, and a result cannot
// show method. The workstream says what the step DID, in order: framed the
// scope, assembled the graph, narrowed the candidates, filled a gap it found,
// committed the set. That narrative is what a buyer is actually evaluating.
//
// WHAT IS DELIBERATELY ABSENT
// ---------------------------
// The reference design this follows carried things we cannot honestly print:
//
//   confidence 0.92    we compute no per-call confidence
//   run health / Stable / running 68%   this demo is a finished run
//   a validation loop  the workflow DAG is acyclic
//   a third-party model name    this engine is DeepSeek-only
//   "pause / re-run stage"     the backend cannot pause or re-run a stage
//
// Every figure in the workstream is derived from an artefact the run wrote.
// Where a step's internals were never recorded — which is most of them until
// the instrumentation in docs/OBSERVATORY_PLAN.md lands — the workstream is
// SHORTER rather than padded.

import '../styles/observatory.css';

const esc = (s) => String(s == null ? '' : s)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const num = (v) => Number(v || 0).toLocaleString('en-US');

function dur(ms) {
  if (ms == null) return '';
  if (ms < 1000) return `${Math.round(ms)}ms`;
  if (ms < 60000) return `${(ms / 1000).toFixed(1)}s`;
  return `${Math.floor(ms / 60000)}m ${String(Math.round((ms % 60000) / 1000)).padStart(2, '0')}s`;
}
const stamp = (sec) => {
  const s = Math.max(0, sec || 0);
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${(s % 60).toFixed(3).padStart(6, '0')}`;
};

// Project names in the demo bundle are truncated at ~64 chars ("… conc").
// Restore the obvious last word so the hero matches the run, not the filename.
function questionTitle(meta) {
  const q = String((meta && meta.question) || 'Run').trim();
  return / conc$/i.test(q) ? `${q}ert` : q;
}

const JOIN = '<span class="ob-join" aria-hidden="true">'
  + '<svg viewBox="0 0 22 10" fill="none"><path d="M1 5h16M13.5 1.5 19 5l-5.5 3.5" '
  + 'stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/></svg>'
  + '</span>';

const motionOk = () => typeof window === 'undefined'
  || !window.matchMedia
  || !window.matchMedia('(prefers-reduced-motion: reduce)').matches;

function provSplit(prov = {}) {
  const est = prov.llm || 0;
  const trace = (prov.observed || 0) + (prov.from_graph || 0) + (prov.rule || 0);
  const total = est + trace || 1;
  return { est, trace, tracePct: trace / total * 100, estPct: est / total * 100 };
}

// The reference's event vocabulary, kept because it is a real taxonomy rather
// than a palette: each kind says something different about what happened.
const KIND = {
  reason: { label: 'reason', hint: 'The model was asked to judge something' },
  tool: { label: 'tool', hint: 'A method or lookup ran' },
  selected: { label: 'selected', hint: 'Candidates were narrowed to a kept set' },
  recovered: { label: 'recovered', hint: 'A gap was found, filled and tagged' },
  state: { label: 'state', hint: 'An artefact was committed to the run folder' },
};

const SRC_CHIP = {
  observed: 'ob-chip--obs', from_graph: 'ob-chip--graph',
  rule: 'ob-chip--rule', llm: 'ob-chip--est',
};

// ── Deepest layer: one agent decision ──────────────────────────────────────
function attrTable(node, labels) {
  const read = (node.d && node.d.attrs_read) || [];
  const missing = (node.kids || []).filter((k) => k.k === 'fallback');
  const rows = [
    ...read.map((a) => ({
      k: a.k, v: a.v, src: a.src,
      status: a.src === 'llm' ? 'Estimated' : 'Read',
      cls: a.src === 'llm' ? 'ob-chip--est' : 'ob-chip--ok',
    })),
    ...missing.map((m) => ({
      k: (m.d && m.d.want) || m.n, v: '—', src: 'llm',
      status: 'Missing → Fallback', cls: 'ob-chip--miss',
    })),
  ];
  const trace = rows.filter((r) => r.src !== 'llm').length;
  return {
    pct: rows.length ? trace / rows.length * 100 : 0,
    html: `<table class="ob-tbl">
      <colgroup><col class="c1"><col class="c2"><col class="c3"><col class="c4"></colgroup>
      <thead><tr><th>Attribute</th><th>Value</th><th>Origin</th><th>Status</th></tr></thead>
      <tbody>${rows.map((r) => `
        <tr${r.status.indexOf('Missing') === 0 ? ' class="is-miss"' : ''}>
          <td>${esc(r.k)}</td>
          <td class="ob-val" title="${esc(r.v)}">${esc(r.v)}</td>
          <td><span class="ob-chip ${SRC_CHIP[r.src] || ''}">${esc(labels[r.src] || r.src)}</span></td>
          <td><span class="ob-chip ${r.cls}">${esc(r.status)}</span></td>
        </tr>`).join('')}
      </tbody></table>`,
  };
}

function decisionPane(node, meta) {
  const d = node.d || {};
  const at = attrTable(node, (meta && meta.provLabels) || {});
  const call = (node.kids || []).find((k) => k.k === 'llm');
  return `
    <button class="ob-back" data-back>← Back</button>
    <div class="ob-sel__k">Agent decision</div>
    <h4 class="ob-sel__t">${esc(node.ag || node.n)}</h4>
    <p class="ob-sel__d">${esc(d.verb || node.n)}${d.excerpt ? ` — “${esc(d.excerpt)}”` : ''}</p>
    <div class="ob-sel__k">What it consulted</div>
    ${at.html}
    <div class="ob-sel__k">Traceable on this decision</div>
    <div class="ob-sel__big">${at.pct.toFixed(0)}<small>%</small></div>
    ${call ? `
      <div class="ob-sel__k">Method input</div>
      <pre>${esc(JSON.stringify(call.d.input, null, 1))}</pre>
      <div class="ob-sel__k">Returned</div>
      <pre class="ob-out">${esc(JSON.stringify(call.d.output, null, 1))}</pre>
      <div class="ob-sel__cells">
        <div><i>Latency</i>${dur(call.ms)}</div>
        <div><i>Tokens</i>${num(call.d.tin)} → ${num(call.d.tout)}</div>
        <div><i>Model</i>${esc(call.d.model)}</div>
      </div>` : ''}`;
}

// ── The pipeline band ──────────────────────────────────────────────────────
const TAG = {
  reason: { label: 'reason', cls: 'is-reason' },
  tool: { label: 'tool', cls: 'is-tool' },
  selected: { label: 'kept', cls: 'is-kept' },
  recovered: { label: 'recovered', cls: 'is-recovered' },
  state: { label: 'written', cls: 'is-written' },
};

const CHECK = '<svg class="ob-check" viewBox="0 0 16 16" fill="none" aria-hidden="true">'
  + '<path d="M3.2 8.2 6.4 11.2 12.8 4.6" stroke="currentColor" stroke-width="1.8" '
  + 'stroke-linecap="round" stroke-linejoin="round"/></svg>';

function chainFor(st, w) {
  const a = (st.inputs && st.inputs[0]) || 'question';
  const b = (w && w.title) || st.name;
  const c = ((st.outputs || [])[0] || {}).f || 'artefact';
  return [a, b, c].map((x) => String(x).replace(/\.\w+$/, '')).slice(0, 3);
}

function countBits(blocks) {
  return (blocks || []).slice(0, 3).map((b) => {
    const k = String(b.k || 'items').split(/[—–]/)[0].trim().toLowerCase()
      .replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '').slice(0, 22) || 'items';
    return `${k}[${(b.v || []).length}]`;
  }).join(' + ') || '—';
}

function ioLine(st, meta, stages) {
  const prev = (stages || []).find((s) => s.i === st.i - 1);
  return {
    from: prev ? `Input from stage ${prev.i}` : 'Raw input',
    input: prev ? countBits(prev.content) : `question[${meta.questionChars || 0} chars]`,
    output: countBits(st.content),
  };
}

function worldBlocks(st) {
  return (st.content || []).map((b) => ({
    k: b.k,
    n: (b.v || []).length,
    items: (b.v || []).slice(0, 6).map((x) => (typeof x === 'string' ? x : x.n)),
    extra: (b.v || []).length > 6 ? (b.v || []).length - 6 : 0,
  }));
}

function worldNote(st, meta) {
  if (st.slug === 'populate') {
    return `${num(meta.agents)} institutions written. Each has an objective, a constraint and an information boundary.`;
  }
  if (st.slug === 'simulate') {
    return `${num(meta.actions)} decisions recorded · ${num(meta.fallbacks)} recovered gaps tagged LLM_ESTIMATED.`;
  }
  if (st.slug === 'distill') {
    return `Report assembled from the action log · ${num(meta.reportSections)} sections.`;
  }
  return null;
}

function methodBlock(st, w) {
  const writes = ((st.outputs || [])[0] || {}).f || null;
  return `${st.slug || 'stage'}(\n  kind: ${JSON.stringify(w.kind || '')},\n  takes: ${JSON.stringify((st.inputs || [])[0] || null)},\n  writes: ${JSON.stringify(writes)}\n)`;
}

function kindStatus(kind) {
  if (kind === 'state') return { cls: 'is-ok', text: 'Written · artefact committed' };
  if (kind === 'recovered') return { cls: 'is-warn', text: 'Recovered · gap filled and tagged' };
  if (kind === 'selected') return { cls: 'is-ok', text: 'Kept · candidates narrowed' };
  if (kind === 'tool') return { cls: 'is-run', text: 'Ran · method completed' };
  return { cls: 'is-run', text: 'Reasoned · model asked to judge' };
}

// ── The pipeline band ──────────────────────────────────────────────────────
function bandHtml(meta, stage, view) {
  const qChars = num(meta.questionChars || 0);
  const stages = meta.stages || [];
  const peakMs = Math.max(1, ...stages.map((s) => s.ms || 0));
  if (view === 'cost') {
    return `
      <div class="ob-band">
        ${bandHd(view)}
        <div class="ob-cost">${stages.map((st) => `
          <div class="ob-cost__row">
            <span>${esc(st.name)}</span>
            <i><b style="width:${((st.ms || 0) / peakMs * 100).toFixed(0)}%"></b></i>
            <em>${dur(st.ms)}</em>
          </div>`).join('')}
        </div>
        ${focusHtml(meta, stage)}
      </div>`;
  }
  if (view === 'deps') {
    return `
      <div class="ob-band">
        ${bandHd(view)}
        <div class="ob-deps">${stages.map((st) => `
          <div class="ob-deps__row">
            <code>${esc((st.inputs || [])[0] || 'question')}</code>
            <span>→</span>
            <b>${esc(st.name)}</b>
            <span>→</span>
            <code>${esc(((st.outputs || [])[0] || {}).f || '—')}</code>
          </div>`).join('')}
        </div>
        ${focusHtml(meta, stage)}
      </div>`;
  }
  return `
    <div class="ob-band">
      ${bandHd(view)}
      <div class="ob-band__track">
        <div class="ob-raw">
          <span class="ob-raw__k">Raw input</span>
          <span class="ob-raw__v">The question as written</span>
          <span class="ob-raw__m">1 scenario · ${qChars} chars</span>
        </div>
        ${stages.map((st) => {
          const c = st.calls || {};
          const on = st.i === stage;
          const out = ((st.outputs || [])[0] || {}).f || '';
          return `
            ${JOIN}
            <div class="ob-stwrap">
              <button class="ob-card${on ? ' is-on' : ''}" data-stage="${st.i}">
                <span class="ob-card__top">
                  <span class="ob-card__st${on ? ' is-on' : ''}">${on ? 'viewing' : `${CHECK} complete`}</span>
                </span>
                <span class="ob-card__t">${esc(st.name)}</span>
                <span class="ob-card__d">${esc(st.out)}</span>
                <span class="ob-card__bar"><i style="width:100%"></i></span>
                <span class="ob-card__f">
                  <span>${num(c.llm)} calls</span><span>${dur(st.ms)}</span>
                </span>
              </button>
              <span class="ob-card__out">outputs <b>${esc(out.replace(/\.\w+$/, '') || '—')}</b></span>
            </div>`;
        }).join('')}
      </div>
      ${focusHtml(meta, stage)}
    </div>`;
}

function focusHtml(meta, stage) {
  const stages = meta.stages || [];
  const st = stages.find((s) => s.i === stage) || {};
  const io = ioLine(st, meta, stages);
  return `
    <div class="ob-focus">
      <div class="ob-focus__l">
        <span class="ob-badge">Stage ${st.i} · complete</span>
        <b>${esc(st.name)}</b>
        <em>${num(meta.agents)} institutions assembled</em>
      </div>
      <div class="ob-focus__c" data-contract>
        <div><i>${esc(io.from)}</i><b>${esc(io.input)}</b></div>
        <div><i>Recorded output</i><b>${esc(io.output)}</b></div>
      </div>
      <div class="ob-focus__a">
        <button type="button" class="ob-btn" data-jump-contract>View contract</button>
        <button type="button" class="ob-btn" disabled title="This run is already complete">Pause stage</button>
      </div>
    </div>`;
}

function bandHd(view) {
  const btn = (k, lab) =>
    `<button type="button" class="ob-view${view === k ? ' is-on' : ''}" data-view="${k}">${lab}</button>`;
  return `<div class="ob-band__hd">
    <div>
      <h3>World assembly pipeline</h3>
      <span>Data contracts make every handoff inspectable</span>
    </div>
    <div class="ob-views">${btn('pipeline', 'Pipeline')}${btn('deps', 'Dependencies')}${btn('cost', 'Cost map')}</div>
  </div>`;
}

export function observatoryHtml(trace) {
  const { meta = {} } = trace || {};
  const p = provSplit(meta.prov);
  const stages = meta.stages || [];
  const pct = Math.round(p.tracePct);
  return `
    <div class="ob">
      <div class="ob-top">
        <div class="ob-brand">Loka World</div>
        <div class="ob-crumb">
          <span>Simulations</span><em>/</em><b>Agent pipeline</b><em>/</em>
          <code>${esc(meta.project || 'run')}</code>
        </div>
        <div class="ob-top__acts">
          <button type="button" class="ob-btn" data-compare disabled title="Needs a second run">Compare run</button>
          <button type="button" class="ob-btn" data-export>Export trace</button>
          <button type="button" class="ob-btn ob-btn--fill" data-here aria-current="page">Open observatory</button>
        </div>
      </div>

      <div class="ob-hero">
        <div class="ob-hero__l">
          <h2>${esc(questionTitle(meta))}</h2>
          <div class="ob-hero__m">${num(meta.agents)} institutions · ${num(meta.llmCalls)} reasoning calls ·
            ${num(meta.fallbacks)} recovered gaps · ${dur(meta.durationMs)} · $${(meta.cost || 0).toFixed(4)}</div>
          <div class="ob-now" data-now></div>
        </div>
        <div class="ob-kpis">
          <div class="ob-kpi">
            <i>Attributes traceable</i>
            <span class="ob-kpi__v">
              <span class="ob-donut" style="--p:${pct}"><b>${pct}%</b></span>
            </span>
          </div>
          <div class="ob-kpi"><i>Pipeline</i><span class="ob-kpi__v" data-kpi-pipe>${Math.min(3, stages.length)} / ${stages.length}</span></div>
          <div class="ob-kpi"><i>Active agents</i><span class="ob-kpi__v">${num(meta.agents)}</span></div>
          <div class="ob-kpi"><i>Run health</i><span class="ob-kpi__v ob-kpi__v--ok">Complete</span></div>
        </div>
      </div>

      <div data-band></div>

      <div class="ob-cols">
        <div class="ob-stream" data-main></div>
        <div class="ob-world" data-world></div>
        <div class="ob-sel" data-sel></div>
      </div>
      <div class="ob-play" data-play></div>
    </div>`;
}

export function bindObservatory(root, trace) {
  const { meta = {}, events = [] } = trace || {};
  const bandEl = root.querySelector('[data-band]');
  const mainEl = root.querySelector('[data-main]');
  const worldEl = root.querySelector('[data-world]');
  const selEl = root.querySelector('[data-sel]');
  const playEl = root.querySelector('[data-play]');
  const nowEl = root.querySelector('[data-now]');
  const pipeEl = root.querySelector('[data-kpi-pipe]');
  if (!mainEl || !selEl) return;

  const byId = new Map(events.map((e) => [e.id, { ...e, kids: [] }]));
  byId.forEach((n) => { const p = n.p && byId.get(n.p); if (p) p.kids.push(n); });
  const steps = [...byId.values()].filter((e) => e.k === 'agent_step');
  const stages = meta.stages || [];

  const populate = stages.find((s) => s.slug === 'populate');
  let stage = populate ? populate.i : (stages[0] ? stages[0].i : 1);
  let evIdx = 0;
  let round = null;
  let who = null;
  let view = 'pipeline';
  let playing = false;
  let playTimer = null;
  const stageOf = () => stages.find((s) => s.i === stage) || {};
  const absSec = (st, w) => {
    let t = 0;
    for (const s of stages) {
      if (s.i === st.i) return t + ((w && w.t) || 0);
      t += (s.ms || 0) / 1000;
    }
    return (w && w.t) || 0;
  };
  const flatRows = () => {
    const rows = [];
    stages.forEach((st) => (st.workstream || []).forEach((_, i) => rows.push({ si: st.i, ei: i })));
    return rows;
  };
  const playIndex = () => {
    const j = flatRows().findIndex((r) => r.si === stage && r.ei === evIdx);
    return j < 0 ? 0 : j;
  };

  root.querySelector('[data-export]')?.addEventListener('click', () => {
    const blob = new Blob([JSON.stringify({ meta, events }, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `${meta.project || 'run'}-trace.json`;
    a.click();
    URL.revokeObjectURL(a.href);
  });

  root.querySelector('[data-here]')?.addEventListener('click', (e) => e.preventDefault());

  function stopPlay() {
    playing = false;
    if (playTimer) { clearInterval(playTimer); playTimer = null; }
  }

  function paintBand() {
    if (!bandEl) return;
    bandEl.innerHTML = bandHtml(meta, stage, view);
    bandEl.querySelectorAll('[data-view]').forEach((b) =>
      b.addEventListener('click', () => { view = b.dataset.view; paintBand(); }));
    bandEl.querySelectorAll('[data-stage]').forEach((b) =>
      b.addEventListener('click', () => selectStage(Number(b.dataset.stage))));
    bandEl.querySelector('[data-jump-contract]')?.addEventListener('click', () => {
      const box = bandEl.querySelector('.ob-focus');
      if (!box) return;
      box.classList.remove('is-flash');
      void box.offsetWidth;
      box.classList.add('is-flash');
      box.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    });
  }

  function paintNow() {
    const st = stageOf();
    if (nowEl) {
      nowEl.innerHTML = `Now viewing <b>${esc(st.name)}</b> · ${num(meta.agents)} institutions assembled`;
    }
    if (pipeEl) pipeEl.textContent = `${stage} / ${stages.length}`;
  }

  function paintMain() {
    const st = stageOf();
    const ws = st.workstream || [];
    mainEl.innerHTML = `
      <div class="ob-ws__hd">Live decision stream
        <span>${ws.length} recorded events · ${num((st.calls || {}).llm)} reasoning calls</span></div>
      ${ws.length ? ws.map((w, i) => {
        const tag = TAG[w.kind] || TAG.reason;
        const on = i === evIdx;
        const ch = on ? chainFor(st, w) : null;
        return `
        <button class="ob-wse${on ? ' is-on' : ''}" data-ev-i="${i}">
          <span class="ob-wse__t">${stamp(absSec(st, w))}</span>
          <span class="ob-wse__spine"><span class="ob-wse__no">${i + 1}</span></span>
          <span class="ob-wse__b">
            <span class="ob-wse__n">${esc(w.title)}</span>
            <span class="ob-wse__d">${esc(w.detail)}</span>
            ${ch ? `<span class="ob-mini">${ch.map((x) => `<i>${esc(x)}</i>`).join('<span>→</span>')}</span>` : ''}
          </span>
              <span class="ob-tag ${on ? 'is-inspecting' : tag.cls}">${on ? 'inspecting' : esc(tag.label)}</span>
        </button>`;
      }).join('')
      : `<p class="ob-note">No per-event record for this stage yet — the instrumentation that
          captures it is the first phase of the observatory plan. Nothing is shown here rather
          than something invented.</p>`}`;
  }

  function paintWorld() {
    if (!worldEl) return;
    const st = stageOf();
    const world = worldBlocks(st);
    const note = worldNote(st, meta);
    worldEl.innerHTML = `
      <div class="ob-world__hd">Live world state
        <span>${num(meta.agents)} institutions · schema from artefacts</span></div>
      ${world.length ? world.map((b) => `
        <div class="ob-world__b">
          <div class="ob-world__k">${esc(b.k)}</div>
          <div class="ob-world__m">${b.n} recorded</div>
          <ul>${b.items.map((n) => `<li>${esc(n)}</li>`).join('')}
            ${b.extra ? `<li class="is-more">+${b.extra} more</li>` : ''}</ul>
        </div>`).join('')
        : `<p class="ob-note">No world slice recorded for this stage.</p>`}
      ${note ? `<div class="ob-world__ok">${esc(note)}</div>` : ''}`;
  }

  function paintSel() {
    const st = stageOf();
    const ws = st.workstream || [];
    const w = ws[evIdx];
    if (!w) { selEl.innerHTML = '<div class="ob-empty">Select an event.</div>'; return; }
    const kd = KIND[w.kind] || {};
    const tag = TAG[w.kind] || TAG.reason;
    const ch = chainFor(st, w);
    const prevT = evIdx > 0 ? (ws[evIdx - 1].t || 0) : 0;
    const lag = Math.max(0, ((w.t || 0) - prevT) * 1000);
    const live = kindStatus(w.kind);
    selEl.innerHTML = `
      <div class="ob-sel__hd">Decision inspector<code>stage ${st.i} · event ${evIdx + 1}</code></div>
      <div class="ob-sel__live ${live.cls}">${esc(live.text)}</div>
      <h4 class="ob-sel__t">${esc(w.title)}</h4>
      <p class="ob-sel__d">${esc(w.detail)}</p>
      <div class="ob-sel__k">Agent / model</div>
      <div class="ob-sel__v">${esc(st.name)} · recorded trace</div>
      <div class="ob-sel__k">Method input</div>
      <pre>${esc(methodBlock(st, w))}</pre>
      <div class="ob-sel__k">Why this decision</div>
      <p class="ob-sel__d">${esc(kd.hint || '')} Station ${st.i}, ${esc(st.name)}.</p>
      <div class="ob-sel__k">Evidence chain</div>
      <div class="ob-chain">${ch.map((x) => `<i>${esc(x)}</i>`).join('<span></span>')}</div>
      ${(st.outputs || []).length ? `
        <div class="ob-sel__k">Downstream impact</div>
        ${(st.outputs || []).map((o) => `<div class="ob-sel__f"><b>${esc(o.f)}</b>
          <span>${esc(o.d)}</span>${o.kb != null ? `<em>${o.kb} KB</em>` : ''}</div>`).join('')}` : ''}
      <div class="ob-sel__cells">
        <div><i>Latency</i>${dur(lag)}</div>
        <div><i>Stage</i>${dur(st.ms)}</div>
        <div><i>Kind</i><span class="ob-tag ${tag.cls}">${esc(tag.label)}</span></div>
      </div>
      <button class="ob-drill" data-drill>Trace downstream</button>`;
  }

  function seekFlat(j) {
    const rows = flatRows();
    const r = rows[Math.max(0, Math.min(j, rows.length - 1))];
    if (!r) return;
    stage = r.si;
    evIdx = r.ei;
    round = null;
    who = null;
    paintNow(); paintBand(); paintMain(); paintWorld(); paintSel(); bindPanes();
  }

  function paintPlay() {
    if (!playEl) return;
    const rows = flatRows();
    const max = Math.max(0, rows.length - 1);
    const cur = playIndex();
    const st = stageOf();
    const w = (st.workstream || [])[evIdx] || {};
    playEl.innerHTML = `
      <button type="button" class="ob-play__btn${playing ? ' is-on' : ''}" data-play-toggle aria-label="${playing ? 'Pause' : 'Play'}">${playing ? '❚❚' : '▶'}</button>
      <button type="button" class="ob-play__btn" data-step-back aria-label="Previous">‹</button>
      <button type="button" class="ob-play__btn" data-step-fwd aria-label="Next">›</button>
      <input type="range" class="ob-play__bar" min="0" max="${max}" value="${cur}" data-scrub>
      <span class="ob-play__t">Stage ${st.i} · event ${cur + 1} / ${rows.length} · ${stamp(absSec(st, w))}</span>`;
    playEl.querySelector('[data-play-toggle]')?.addEventListener('click', () => {
      if (playing) { stopPlay(); paintPlay(); return; }
      if (!motionOk()) return;
      playing = true;
      paintPlay();
      playTimer = setInterval(() => {
        if (!root.isConnected) { stopPlay(); return; }
        const list = flatRows();
        const j = playIndex();
        if (j >= list.length - 1) { stopPlay(); paintPlay(); return; }
        seekFlat(j + 1);
        paintPlay();
      }, 900);
    });
    playEl.querySelector('[data-step-back]')?.addEventListener('click', () => {
      stopPlay();
      seekFlat(cur - 1);
      paintPlay();
    });
    playEl.querySelector('[data-step-fwd]')?.addEventListener('click', () => {
      stopPlay();
      seekFlat(cur + 1);
      paintPlay();
    });
    playEl.querySelector('[data-scrub]')?.addEventListener('input', (e) => {
      stopPlay();
      seekFlat(Number(e.target.value) || 0);
      paintPlay();
    });
  }

  function paintAll() {
    paintNow();
    paintBand();
    paintMain();
    paintWorld();
    paintSel();
    paintPlay();
    bindPanes();
  }

  function bindPanes() {
    mainEl.querySelectorAll('[data-ev-i]').forEach((b) =>
      b.addEventListener('click', () => {
        stopPlay();
        evIdx = Number(b.dataset.evI);
        paintMain(); paintSel(); bindPanes(); paintPlay();
      }));
    const drill = selEl.querySelector('[data-drill]');
    if (drill) drill.addEventListener('click', showRounds);
    selEl.querySelectorAll('[data-round]').forEach((b) =>
      b.addEventListener('click', () => { round = Number(b.dataset.round); showRound(); }));
    selEl.querySelectorAll('[data-who-name]').forEach((b) =>
      b.addEventListener('click', () => showWho(b.dataset.whoName)));
    selEl.querySelectorAll('[data-ev]').forEach((b) =>
      b.addEventListener('click', () => showDecision(b.dataset.ev)));
    const back = selEl.querySelector('[data-back]');
    if (back) {
      back.addEventListener('click', () => {
        if (who) { who = null; return showRound(); }
        if (round != null) { round = null; return showRounds(); }
        paintSel(); bindPanes();
      });
    }
  }

  function selectStage(i) {
    stopPlay();
    stage = i; evIdx = 0; round = null; who = null;
    paintAll();
  }

  function showRounds() {
    const rounds = meta.rounds || [];
    const peak = Math.max(1, ...rounds.map((r) => r.acts));
    selEl.innerHTML = `<button class="ob-back" data-back>← Back</button>
      <div class="ob-sel__k">Rounds</div>
      <p class="ob-sel__d">Each round is one pass in which every active institution decides what to do next.</p>
      ${rounds.map((r) => `<button class="ob-row2" data-round="${r.r}">
        <span class="ob-row2__k">R${r.r}</span>
        <span class="ob-row2__b"><span>${r.acts} decisions · ${r.agents} institutions</span>
          <span class="ob-row2__bar"><i style="width:${(r.acts / peak * 100).toFixed(0)}%"></i></span></span>
        ${r.gaps ? `<span class="ob-chip ob-chip--miss">${r.gaps}</span>` : ''}
      </button>`).join('')}`;
    bindPanes();
  }
  function showRound() {
    const mine = steps.filter((s) => s.r === round);
    const by = new Map();
    mine.forEach((s) => {
      const b = by.get(s.ag) || { n: s.ag, acts: 0, gaps: 0 };
      b.acts += 1; b.gaps += s.kids.filter((k) => k.k === 'fallback').length;
      by.set(s.ag, b);
    });
    const list = [...by.values()].sort((a, b) => b.acts - a.acts);
    selEl.innerHTML = `<button class="ob-back" data-back>← All rounds</button>
      <div class="ob-sel__k">Round ${round}</div>
      <p class="ob-sel__d">${mine.length} decisions across ${list.length} institutions.</p>
      ${list.map((x) => `<button class="ob-row2" data-who-name="${esc(x.n)}">
        <span class="ob-row2__b"><span>${esc(x.n)}</span></span>
        <span class="ob-row2__c">${x.acts}${x.gaps ? ` · ${x.gaps}` : ''}</span>
      </button>`).join('')}`;
    bindPanes();
  }
  function showWho(name) {
    who = name;
    const mine = steps.filter((s) => s.ag === name && (round == null || s.r === round));
    selEl.innerHTML = `<button class="ob-back" data-back>← Back</button>
      <div class="ob-sel__k">${esc(name)}</div>
      ${mine.map((s) => {
        const m = s.kids.filter((k) => k.k === 'fallback').length;
        return `<button class="ob-row2" data-ev="${s.id}">
          <span class="ob-row2__k">R${s.r}</span>
          <span class="ob-row2__b"><span>${esc(s.d.verb || s.n)}</span>
            ${s.d.excerpt ? `<span class="ob-row2__x">“${esc(s.d.excerpt)}”</span>` : ''}</span>
          ${m ? `<span class="ob-chip ob-chip--miss">${m}</span>` : ''}
        </button>`;
      }).join('')}`;
    bindPanes();
  }
  function showDecision(id) {
    const n = byId.get(id);
    if (n) { selEl.innerHTML = decisionPane(n, meta); bindPanes(); }
  }

  paintAll();
}
