// Scoping Lab — the population/organization simulation front door, styled to
// the dark-landing (.lw) system (same visual world as the Benchmark page).
//
// Flow: topic → analyze → confirm the frame (angle / marginals / org tree) →
// run. Two engines behind one surface:
//   organization angles → /api/panel/simulate/stream (SSE, live process,
//                         shared fact base + cross-department hearing on)
//   population angle    → /api/survey/stream (SSE, build population → interview)
//
// Talks to the camel-free backend: /api/scoping, /api/panel, /api/survey.

import '../dark-landing.css';
import { authFetchJson } from '../lib/api.js';
import { panelReportCard } from './report-view.js';

const esc = (s) => String(s == null ? '' : s)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

// Neutral, country-agnostic placeholder. The real, topic-appropriate marginals
// (US regions/party for a US election, etc.) come from /api/scoping/analyze —
// never hard-code one country's demographics for every topic.
const SAMPLE_MARGINALS = {
  age: { '18-24': 0.12, '25-34': 0.18, '35-49': 0.25, '50-64': 0.25, '65+': 0.20 },
  gender: { male: 0.49, female: 0.51 },
};

const ANGLES = [
  ['population', 'Population', 'voters / consumers / the public'],
  ['government', 'Government', 'ministry & agency hierarchy'],
  ['company', 'Company', 'corporate departments'],
  ['institution', 'Institution', 'NGO / foundation / alliance'],
  ['market', 'Market', 'investors: IC / research / trading'],
];

const NET_DOT = { positive: '#34d399', negative: '#f87171', mixed: '#e9c46a' };

export function createScoping() {
  const el = document.createElement('section');
  el.className = 'screen lw lw-sc-screen';
  el.id = 'screen-scoping';
  el.innerHTML = `
    <style>
      .lw-sc-screen { background: var(--bg-base); color: var(--text-main); min-height: 100vh; }
      .lw-sc-page { padding: 16vh 0 12vh; }
      .lw-sc-narrow { max-width: 880px; margin: 0 auto; padding: 0 4vw; }

      .lw-sch .lw-mono { display: block; color: var(--text-muted); margin-bottom: 1.4rem; }
      .lw-sch-title { font-size: clamp(2.4rem, 5.5vw, 4rem); letter-spacing: -0.02em; margin: 0 0 1.4rem; }
      .lw-sch-title em { font-style: italic; color: #2547f4; }
      .lw-sch-sub { color: var(--text-muted); font-size: 1.02rem; line-height: 1.7; max-width: 620px; }

      .lw-sc-step { margin: 4.5rem 0 0; padding-top: 2.2rem; border-top: 1px solid var(--border-light); }
      .lw-sc-step > .lw-mono { display: block; color: #2547f4; margin-bottom: 1.1rem; }

      .lw-sc-ta {
        width: 100%; background: var(--bg-surface); color: var(--text-main);
        border: 1px solid var(--border-med); padding: 0.9rem 1rem;
        font-family: var(--font-sans); font-size: 0.95rem; line-height: 1.6;
        resize: vertical; transition: border-color 0.2s ease-out;
      }
      .lw-sc-ta:focus { outline: none; border-color: #2547f4; }
      .lw-sc-ta--mono { font-family: var(--font-mono); font-size: 0.78rem; }

      .lw-sc-btn {
        font-family: var(--font-mono); font-size: 0.66rem; letter-spacing: 0.08em; text-transform: uppercase;
        background: none; border: 1px solid var(--border-med); color: var(--text-main);
        padding: 0.7rem 1.3rem; cursor: pointer; transition: all 0.25s var(--ease-out-expo, ease-out);
      }
      .lw-sc-btn:hover { border-color: rgba(255,255,255,0.45); }
      .lw-sc-btn--primary { background: #2547f4; border-color: #2547f4; color: #fff; }
      .lw-sc-btn--primary:hover { background: #1d3ad0; border-color: #1d3ad0; }
      .lw-sc-btn[disabled] { opacity: 0.4; cursor: default; }

      .lw-sc-actions { display: flex; gap: 0.6rem; flex-wrap: wrap; margin-top: 1rem; align-items: center; }
      .lw-sc-status { font-family: var(--font-mono); font-size: 0.66rem; letter-spacing: 0.04em; color: var(--text-muted); }

      .lw-sc-analysis { margin-top: 1.4rem; padding-left: 1.2rem; border-left: 2px solid #2547f4; display: none; }
      .lw-sc-analysis .lw-mono { display: block; color: var(--text-muted); margin-bottom: 0.5rem; }
      .lw-sc-analysis p { margin: 0.3rem 0; color: #c9c9d0; font-size: 0.92rem; line-height: 1.6; }
      .lw-sc-analysis b { color: var(--text-main); }

      .lw-sc-chips { display: flex; flex-wrap: wrap; gap: 0.55rem; margin: 0.6rem 0 1.4rem; }
      .lw-sc-chip {
        background: var(--bg-surface); border: 1px solid var(--border-med); color: #c9c9d0;
        padding: 0.6rem 0.9rem; cursor: pointer; text-align: left;
        transition: all 0.2s ease-out; min-width: 10.5rem;
      }
      .lw-sc-chip b { display: block; font-size: 0.88rem; color: var(--text-main); font-weight: 600; }
      .lw-sc-chip i { font-style: normal; font-family: var(--font-mono); font-size: 0.6rem; letter-spacing: 0.04em; text-transform: uppercase; color: var(--text-muted); }
      .lw-sc-chip.is-on { border-color: #2547f4; box-shadow: inset 2px 0 0 #2547f4; }

      .lw-sc-lbl { display: block; font-family: var(--font-mono); font-size: 0.64rem; letter-spacing: 0.07em; text-transform: uppercase; color: var(--text-muted); margin: 1.4rem 0 0.45rem; }

      .lw-sc-org { margin-top: 0.4rem; }
      .lw-sc-org-chip {
        display: inline-flex; align-items: center; gap: 0.45rem;
        background: var(--bg-surface); border: 1px solid var(--border-light);
        padding: 0.35rem 0.6rem; margin: 0.2rem 0.25rem 0.2rem 0;
        font-size: 0.8rem; color: #c9c9d0;
      }
      .lw-sc-org-chip .is-user { color: #7d96ff; font-family: var(--font-mono); font-size: 0.58rem; text-transform: uppercase; }
      .lw-sc-org-chip button { background: none; border: none; color: #f4776b; cursor: pointer; font-size: 0.9rem; line-height: 1; padding: 0; }
      .lw-sc-org-add { display: flex; gap: 0.5rem; margin-top: 0.7rem; }
      .lw-sc-org-add input {
        background: var(--bg-surface); border: 1px solid var(--border-med); color: var(--text-main);
        padding: 0.5rem 0.7rem; font-size: 0.8rem; width: 15rem;
      }
      .lw-sc-org-add input:focus { outline: none; border-color: #2547f4; }

      /* live process log — same visual grammar as the benchmark process replay */
      .lw-sc-stream { margin-top: 1.6rem; border: 1px solid var(--border-light); background: var(--bg-surface); padding: 1.4rem 1.6rem; display: none; }
      .lw-sc-stream .lw-mono { display: block; color: var(--text-muted); margin-bottom: 0.9rem; }
      .lw-sc-log { display: grid; gap: 0.5rem; max-height: 340px; overflow-y: auto; }
      .lw-sc-log-line {
        display: grid; grid-template-columns: 6.5rem 1fr; gap: 0.9rem; align-items: baseline;
        opacity: 0; transform: translateY(6px); animation: lwScIn 0.4s cubic-bezier(0.16,1,0.3,1) forwards;
      }
      @keyframes lwScIn { to { opacity: 1; transform: none; } }
      .lw-sc-log-k { font-family: var(--font-mono); font-size: 0.6rem; font-weight: 600; letter-spacing: 0.07em; text-transform: uppercase; color: var(--text-muted); display: inline-flex; align-items: center; gap: 0.35rem; }
      .lw-sc-log-k i { width: 6px; height: 6px; border-radius: 50%; display: inline-block; }
      .lw-sc-log-b { font-size: 0.84rem; color: #c9c9d0; line-height: 1.55; border-left: 1px solid var(--border-light); padding-left: 0.8rem; min-width: 0; }
      .lw-sc-log-b b { color: var(--text-main); }
      .lw-sc-final { margin-top: 1.4rem; }

      /* survey result bars */
      .lw-sc-poll { border: 1px solid var(--border-light); background: var(--bg-surface); padding: 1.4rem 1.6rem; }
      .lw-sc-poll-q { font-size: 0.98rem; color: var(--text-main); margin: 0 0 1rem; }
      .lw-sc-bar { display: flex; align-items: center; gap: 0.8rem; margin: 0.5rem 0; }
      .lw-sc-bar span:first-child { width: 11rem; color: #c9c9d0; font-size: 0.82rem; }
      .lw-sc-bar-track { flex: 1; height: 8px; background: rgba(255,255,255,0.06); overflow: hidden; }
      .lw-sc-bar-track i { display: block; height: 100%; background: #2547f4; }
      .lw-sc-bar b { width: 3rem; text-align: right; font-size: 0.82rem; font-feature-settings: 'tnum' 1; color: var(--text-main); }
      .lw-sc-poll-n { font-family: var(--font-mono); font-size: 0.62rem; letter-spacing: 0.05em; color: var(--text-muted); margin-top: 0.9rem; text-transform: uppercase; }

      .lw-sc-err { color: #f4776b; font-size: 0.85rem; }
      .lw-sc-warn { color: #e9c46a; font-size: 0.85rem; }

      @media (max-width: 640px) {
        .lw-sc-log-line { grid-template-columns: 1fr; gap: 0.15rem; }
      }
    </style>

    <nav class="lw-nav lw-nav--dark">
      <button class="lw-logo" data-go="home">LokaWorld</button>
      <div class="lw-nav-links">
        <button class="lw-nav-link" data-go="benchmark">Benchmark</button>
        <button class="lw-nav-link is-current">Scoping Lab</button>
      </div>
    </nav>

    <main class="lw-sc-page">
      <div class="lw-sc-narrow">
        <header class="lw-sch">
          <span class="lw-mono">Scoping Lab · frame it before you simulate</span>
          <h1 class="lw-sch-title lw-display">Scope the world.<br><em>Then</em> run it.</h1>
          <p class="lw-sch-sub">Type a topic. The system decides who actually determines the outcome — a population, a government, a company, an investor market — draws the boundary, and simulates only inside it. Every agent is framed by a mandate; nobody free-associates.</p>
        </header>

        <section class="lw-sc-step">
          <span class="lw-mono">01 · Topic</span>
          <textarea id="sc-topic" class="lw-sc-ta" rows="2"
            placeholder="e.g. US 2028 election outlook / impact of a national carbon tax / market acceptance of a $25 price point"></textarea>
          <div class="lw-sc-actions">
            <button id="sc-analyze" class="lw-sc-btn lw-sc-btn--primary">Analyze topic</button>
            <span id="sc-status" class="lw-sc-status"></span>
          </div>
          <div id="sc-analysis" class="lw-sc-analysis"></div>
        </section>

        <section class="lw-sc-step" id="sc-scope-box" style="display:none;">
          <span class="lw-mono">02 · Frame</span>
          <span class="lw-sc-lbl" style="margin-top:0;">Angle — who decides the outcome</span>
          <div id="sc-angles" class="lw-sc-chips"></div>

          <div id="sc-org-wrap">
            <span class="lw-sc-lbl">Organization structure — edit before running</span>
            <div id="sc-org-edit" class="lw-sc-org"></div>
          </div>

          <div id="sc-marg-wrap">
            <span class="lw-sc-lbl">Population marginals (population angle · editable JSON)</span>
            <textarea id="sc-marginals" class="lw-sc-ta lw-sc-ta--mono" rows="6"></textarea>
          </div>

          <div class="lw-sc-actions">
            <button id="sc-build" class="lw-sc-btn">Draft scope</button>
            <button id="sc-sim-stream" class="lw-sc-btn lw-sc-btn--primary">Run simulation ▸ watch live</button>
            <button id="sc-panel" class="lw-sc-btn">Quick report (no stream)</button>
            <button id="sc-run" class="lw-sc-btn">Build population &amp; survey</button>
          </div>
          <div id="sc-scope" style="margin-top:0.9rem;"></div>

          <div id="sc-stream" class="lw-sc-stream">
            <span class="lw-mono" id="sc-stream-title">Simulation process · live</span>
            <div id="sc-stream-log" class="lw-sc-log"></div>
            <div id="sc-stream-final" class="lw-sc-final"></div>
          </div>
        </section>

        <section class="lw-sc-step" id="sc-results-box" style="display:none;">
          <span class="lw-mono">03 · Survey result</span>
          <div id="sc-results"></div>
        </section>
      </div>
    </main>
  `;

  const $ = (id) => el.querySelector(id);
  const topicEl = $('#sc-topic');
  const marginalsEl = $('#sc-marginals');
  marginalsEl.value = JSON.stringify(SAMPLE_MARGINALS, null, 2);
  let angle = 'population';
  let poll = null;          // topic-appropriate {question, options} from analyze
  let orgTree = null;
  const orgEdits = { remove: [], add: [] };   // user edits to the org tree

  // nav
  el.querySelector('[data-go="home"]').addEventListener('click', () =>
    window.dispatchEvent(new CustomEvent('loka:go-home')));
  el.querySelector('[data-go="benchmark"]').addEventListener('click', () =>
    window.dispatchEvent(new CustomEvent('loka:open-benchmark')));

  // angle chips
  const anglesWrap = $('#sc-angles');
  ANGLES.forEach(([val, label, hint]) => {
    const b = document.createElement('button');
    b.className = 'lw-sc-chip';
    b.dataset.angle = val;
    b.innerHTML = `<b>${label}</b><i>${hint}</i>`;
    b.addEventListener('click', () => { angle = val; syncAngleUI(); });
    anglesWrap.appendChild(b);
  });
  function syncAngleUI() {
    anglesWrap.querySelectorAll('.lw-sc-chip').forEach(x =>
      x.classList.toggle('is-on', x.dataset.angle === angle));
    const isOrg = angle !== 'population';
    $('#sc-org-wrap').style.display = isOrg ? '' : 'none';
    $('#sc-marg-wrap').style.display = isOrg ? 'none' : '';
    $('#sc-sim-stream').disabled = !isOrg;
    $('#sc-panel').disabled = !isOrg;
    $('#sc-run').disabled = isOrg;
  }
  syncAngleUI();

  const status = (msg) => { $('#sc-status').textContent = msg || ''; };
  const err = (target, msg) => { target.innerHTML = `<span class="lw-sc-err">${esc(msg)}</span>`; };

  // ① analyze — the SINGLE source of the population's marginals + poll question.
  async function runAnalyze() {
    const topic = topicEl.value.trim();
    if (!topic) throw new Error('empty topic');
    const r = await authFetchJson('/api/scoping/analyze', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ topic }),
    });
    const a = r.data || {};
    angle = a.suggested_angle || 'population';
    if (a.marginals && Object.keys(a.marginals).length) {
      marginalsEl.value = JSON.stringify(a.marginals, null, 2);
    }
    poll = (a.poll && Array.isArray(a.poll.options) && a.poll.options.length >= 2) ? a.poll : null;
    const box = $('#sc-analysis');
    box.style.display = 'block';
    box.innerHTML = `
      <span class="lw-mono">Analysis</span>
      <p>Suggested angle — <b>${esc(angle)}</b> · scale ${esc(a.scale || '—')} · ${esc((a.domains || []).join(', ') || '—')}</p>
      ${a.summary ? `<p>${esc(a.summary)}</p>` : ''}
      ${poll ? `<p>Poll — <b>${esc(poll.question)}</b> · ${poll.options.map(esc).join(' / ')}</p>` : ''}`;
    $('#sc-scope-box').style.display = 'block';
    syncAngleUI();
    return a;
  }

  $('#sc-analyze').addEventListener('click', async () => {
    if (!topicEl.value.trim()) { topicEl.focus(); return; }
    $('#sc-analyze').textContent = 'Analyzing…';
    status('');
    try { await runAnalyze(); }
    catch (e) { $('#sc-analysis').style.display = 'block'; err($('#sc-analysis'), `Analysis failed: ${e}`); }
    finally { $('#sc-analyze').textContent = 'Analyze topic'; }
  });

  // ② draft scope (angle + org tree preview)
  $('#sc-build').addEventListener('click', async () => {
    status('Drafting scope…');
    try {
      const r = await authFetchJson('/api/scoping/build', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ topic: topicEl.value.trim(), angle }),
      });
      const s = r.data || {};
      orgTree = s.org_tree || null;
      orgEdits.remove = []; orgEdits.add = [];
      $('#sc-scope').innerHTML =
        `<span class="lw-sc-status">angle ${esc(s.angle)} · engine ${esc(s.engine)} · attach population ${esc(String(s.attach_population))}</span>`;
      renderOrgEditor();
      status('');
    } catch (e) { err($('#sc-scope'), `Draft failed: ${e}`); status(''); }
  });

  function currentDepts() {
    if (!orgTree) return [];
    const removed = new Set(orgEdits.remove);
    const root = orgTree.nodes.find(n => n.kind === 'angle_root');
    const base = orgTree.nodes.filter(n => root ? n.parent_id === root.node_id : n.level === 1);
    return base.filter(n => !removed.has(n.node_id)).concat(orgEdits.add);
  }

  function renderOrgEditor() {
    const box = $('#sc-org-edit');
    if (!orgTree) { box.innerHTML = '<span class="lw-sc-status">draft the scope first — the department tree appears here</span>'; return; }
    const chips = currentDepts().map(n =>
      `<span class="lw-sc-org-chip">${esc(n.name)}${n.source === 'user' ? ' <span class="is-user">added</span>' : ''}
         <button data-remove="${esc(n.node_id)}" title="remove">×</button></span>`).join('');
    box.innerHTML = `
      <div>${chips}</div>
      <div class="lw-sc-org-add">
        <input id="sc-org-add" placeholder="Add a department, e.g. Ministry of Tourism">
        <button id="sc-org-add-btn" class="lw-sc-btn">Add</button>
      </div>`;
    box.querySelectorAll('[data-remove]').forEach(b => b.addEventListener('click', () => {
      const id = b.dataset.remove;
      const ai = orgEdits.add.findIndex(x => x.node_id === id);
      if (ai >= 0) orgEdits.add.splice(ai, 1);
      else if (!orgEdits.remove.includes(id)) orgEdits.remove.push(id);
      renderOrgEditor();
    }));
    $('#sc-org-add-btn').addEventListener('click', () => {
      const inp = $('#sc-org-add'); const name = (inp.value || '').trim();
      if (!name) return;
      const root = orgTree.nodes.find(n => n.kind === 'angle_root');
      orgEdits.add.push({ node_id: 'u_' + Date.now(), name, level: 1, kind: 'department',
                          parent_id: root ? root.node_id : 'root', source: 'user' });
      inp.value = ''; renderOrgEditor();
    });
  }
  renderOrgEditor();

  function hasOrgEdits() { return orgEdits.remove.length || orgEdits.add.length; }

  // ②b quick report (non-streaming) — same engine, no live process
  $('#sc-panel').addEventListener('click', async () => {
    if (angle === 'population') return;
    status('Running departments (one LLM call each)…');
    showStream('Report · quick run');
    try {
      const r = await authFetchJson('/api/panel/run', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ topic: topicEl.value.trim(), angle,
                               facts: true, hearing: true,
                               org_user_edits: hasOrgEdits() ? orgEdits : undefined }),
      });
      $('#sc-stream-final').innerHTML = panelReportCard(r.data || {}, { title: 'LokaWorld' });
      status('');
    } catch (e) {
      err($('#sc-stream-final'), `Run failed: ${e} (backend needs LLM_API_KEY)`);
      status('');
    }
  });

  // ②c the hero action: streaming simulation — shared fact base, per-department
  // analysis, cross-department hearing, synthesis. Every step lands as a log line.
  let logIdx = 0;
  function showStream(title) {
    $('#sc-stream').style.display = 'block';
    $('#sc-stream-title').textContent = title;
    $('#sc-stream-log').innerHTML = '';
    $('#sc-stream-final').innerHTML = '';
    logIdx = 0;
  }
  function logLine(k, body, dot) {
    const log = $('#sc-stream-log');
    const div = document.createElement('div');
    div.className = 'lw-sc-log-line';
    div.style.animationDelay = `${Math.min(logIdx * 40, 400)}ms`;
    div.innerHTML = `<span class="lw-sc-log-k">${k}${dot ? ` <i style="background:${dot}"></i>` : ''}</span>
                     <span class="lw-sc-log-b">${body}</span>`;
    log.appendChild(div);
    log.scrollTop = log.scrollHeight;
    logIdx++;
  }

  $('#sc-sim-stream').addEventListener('click', () => {
    if (angle === 'population') return;
    const topic = topicEl.value.trim();
    if (!topic) { topicEl.focus(); return; }
    const params = new URLSearchParams({ topic, angle, n: '3', facts: '1', hearing: '1' });
    if (hasOrgEdits()) params.set('org_user_edits', JSON.stringify(orgEdits));
    showStream('Simulation process · live');
    status('Simulation running…');
    let analystNo = 0;
    const es = new EventSource('/api/panel/simulate/stream?' + params.toString());
    es.onmessage = (e) => {
      let ev; try { ev = JSON.parse(e.data); } catch { return; }
      if (ev.type === 'start') {
        logLine('DISPATCH', `<b>${ev.departments}</b> departments briefed — each constrained to its own mandate, analysing in parallel.`);
      } else if (ev.type === 'facts') {
        logLine('FACTS', 'Shared fact base compiled — every department anchors on the same numbers.');
      } else if (ev.type === 'analysis') {
        analystNo++;
        const dot = NET_DOT[ev.net] || NET_DOT.mixed;
        logLine(`ANALYST ${String(analystNo).padStart(2, '0')}`,
                `<b>${esc(ev.department)}</b>${ev.perspective ? ' — ' + esc(ev.perspective) : ''}`, dot);
      } else if (ev.type === 'hearing') {
        logLine('HEARING',
                `<b>${esc(ev.department)}</b> ${ev.revised ? 'revised its position' : 'holds its position'}${ev.note ? ' — ' + esc(ev.note) : ''}`,
                ev.revised ? '#e9c46a' : '#8a8a93');
      } else if (ev.type === 'synthesis') {
        logLine('SYNTHESIS', 'Chief analyst weighing the departments…');
      } else if (ev.type === 'done') {
        logLine('DONE', 'Report ready.');
        status('');
        es.close();
        $('#sc-stream-final').innerHTML = panelReportCard(ev.report, { title: 'LokaWorld' });
      } else if (ev.type === 'error') {
        logLine('ERROR', `<span class="lw-sc-err">${esc(ev.error)} (backend needs LLM_API_KEY)</span>`);
        status(''); es.close();
      }
    };
    es.onerror = () => {
      logLine('ERROR', '<span class="lw-sc-err">connection dropped — check the backend / EventSource support</span>');
      status(''); es.close();
    };
  });

  // ③ population path: build population + run survey — STREAMING.
  // The poll question/options are ALWAYS topic-derived (from analyze).
  $('#sc-run').addEventListener('click', async () => {
    const topic = topicEl.value.trim();
    if (!topic) { topicEl.focus(); return; }
    if (!poll) {
      status('Analyzing topic first (for population + poll)…');
      try { await runAnalyze(); } catch (e) { status(`Analysis failed: ${e}`); return; }
    }
    if (!poll) { status('No poll derived from the topic — retry Analyze.'); return; }
    let marginals;
    try { marginals = JSON.parse(marginalsEl.value); }
    catch { status('Marginals JSON is invalid'); return; }

    const params = new URLSearchParams({
      topic, marginals: JSON.stringify(marginals),
      question: poll.question, options: JSON.stringify(poll.options), size: '300',
    });
    showStream('Population survey · live');
    status('Survey running…');
    const es = new EventSource('/api/survey/stream?' + params.toString());
    es.onmessage = (e) => {
      let ev; try { ev = JSON.parse(e.data); } catch { return; }
      if (ev.type === 'start') logLine('BUILD', `Sampling a synthetic population of <b>${ev.size}</b>…`);
      else if (ev.type === 'built') logLine('READY', `Population ready — <b>${ev.n}</b> personas · axes: ${(ev.axes || []).map(esc).join(' / ')}`);
      else if (ev.type === 'progress') logLine('INTERVIEW', `${ev.done}/${ev.total} respondents interviewed`);
      else if (ev.type === 'done') {
        logLine('DONE', 'Aggregating weighted results.');
        status(''); es.close();
        $('#sc-results-box').style.display = 'block';
        renderPollResult(ev, $('#sc-results'));
        $('#sc-results-box').scrollIntoView({ behavior: 'smooth', block: 'start' });
      } else if (ev.type === 'error') {
        logLine('ERROR', `<span class="lw-sc-err">${esc(ev.error)} (backend needs LLM_API_KEY)</span>`);
        status(''); es.close();
      }
    };
    es.onerror = () => {
      logLine('ERROR', '<span class="lw-sc-err">connection dropped — check the backend / EventSource support</span>');
      status(''); es.close();
    };
  });

  // Entry-convergence hook: the Scenario screen's "Fast" engine hands its
  // topic here (loka:open-scoping detail) and we auto-start the analysis.
  el._prefill = (topic, { autorun = false } = {}) => {
    if (!topic) return;
    topicEl.value = topic;
    if (autorun) $('#sc-analyze').click();
  };

  function renderPollResult(ev, target) {
    const qq = ((ev.summary || {}).questions || {}).q1 || {};
    const dist = qq.distribution || {};
    const entries = Object.entries(dist).sort((a, b) => b[1] - a[1]);
    const rows = entries.map(([opt, p]) => {
      const pct = Math.round(p * 100);
      return `<div class="lw-sc-bar">
        <span>${esc(opt)}</span>
        <span class="lw-sc-bar-track"><i style="width:${pct}%"></i></span>
        <b>${pct}%</b>
      </div>`;
    }).join('');
    target.innerHTML = `
      <div class="lw-sc-poll">
        <p class="lw-sc-poll-q">${esc(ev.question)}</p>
        ${rows || '<span class="lw-sc-status">no results</span>'}
        <div class="lw-sc-poll-n">n = ${ev.n} · weighted distribution over the synthetic population</div>
      </div>`;
  }

  return el;
}
