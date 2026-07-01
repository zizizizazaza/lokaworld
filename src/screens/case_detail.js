// Case detail — a fish.dog-style case-study page for one use case.
// Clicking a use-case card lands here (instead of the auto walkthrough):
//   1. Hero — the question + an "at a glance" stat row + CTAs
//   2. The question / why it's a simulation problem
//   3. How Loka simulated it — the pipeline, agents, knowledge graph, models
//   4. The report — the full structured findings
// Data-driven from USE_CASE_DEMOS, so every case gets a detail page.

import { getDemoForIndex, densifyKG, enrichReport } from '../data/use_case_demos.js';

// A static, dark "snapshot" of the simulated knowledge graph, drawn from the
// case's anchor entities (deterministic layout — no WebGL, no randomness).
const KG_COLORS = ['#fb7c4d', '#4ade80', '#60a5fa', '#f472b6', '#fbbf24', '#a78bfa', '#34d399'];
function _kgSnapshot(demo) {
  const W = 760, H = 380, cx = W / 2, cy = H / 2;
  const anchors = (demo.kg && demo.kg.nodes ? demo.kg.nodes : []).filter(n => n.type !== 'Metric');
  const N = Math.max(anchors.length, 1);
  const aPos = anchors.map((a, i) => {
    const ang = (i / N) * Math.PI * 2 - Math.PI / 2;
    const jitter = 0.62 + 0.34 * (((i * 7) % 5) / 5);
    return { ...a, x: cx + Math.cos(ang) * W * 0.30 * jitter, y: cy + Math.sin(ang) * H * 0.32 * jitter };
  });
  const sats = [], edges = [];
  aPos.forEach((a, ai) => {
    const count = 12 + ((ai * 5) % 9);
    for (let k = 0; k < count; k++) {
      const ang = k * 2.399963; // golden angle
      const rad = 16 + (k % 6) * 8;
      sats.push({ x: a.x + Math.cos(ang) * rad, y: a.y + Math.sin(ang) * rad, r: 1.4 + (k % 3) * 0.6 });
      edges.push([a.x, a.y, a.x + Math.cos(ang) * rad, a.y + Math.sin(ang) * rad]);
    }
  });
  aPos.forEach((a, i) => { const b = aPos[(i + 1) % aPos.length]; edges.push([a.x, a.y, b.x, b.y]); });
  const E = edges.map(([x1, y1, x2, y2]) => `<line x1="${x1.toFixed(0)}" y1="${y1.toFixed(0)}" x2="${x2.toFixed(0)}" y2="${y2.toFixed(0)}" stroke="rgba(255,255,255,0.07)" stroke-width="0.7"/>`).join('');
  const S = sats.map(s => `<circle cx="${s.x.toFixed(0)}" cy="${s.y.toFixed(0)}" r="${s.r.toFixed(1)}" fill="rgba(255,255,255,0.32)"/>`).join('');
  const A = aPos.map((a, i) => {
    const right = a.x > cx;
    const lx = right ? a.x - 9 : a.x + 9;
    return `<circle cx="${a.x.toFixed(0)}" cy="${a.y.toFixed(0)}" r="6" fill="${KG_COLORS[i % KG_COLORS.length]}"/>`
      + `<text x="${lx.toFixed(0)}" y="${(a.y + 3).toFixed(0)}" text-anchor="${right ? 'end' : 'start'}" fill="rgba(255,255,255,0.82)" font-family="Inter Tight, sans-serif" font-size="10.5">${a.name}</text>`;
  }).join('');
  return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet" aria-hidden="true">${E}${S}${A}</svg>`;
}

const AVA = ['#fb7c4d', '#4ade80', '#60a5fa', '#f472b6', '#a78bfa'];
function _esc(s) { return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }

// A compact "node detail" card for the most-connected entity in the graph.
function _profileCard(demo, kg) {
  const anchors = (demo.kg && demo.kg.nodes ? demo.kg.nodes : []).filter(n => n.type !== 'Metric');
  if (!anchors.length) return '';
  const deg = {};
  (kg.edges || []).forEach(e => { deg[e.from] = (deg[e.from] || 0) + 1; deg[e.to] = (deg[e.to] || 0) + 1; });
  const top = anchors.slice().sort((a, b) => (deg[b.id] || 0) - (deg[a.id] || 0))[0];
  const connections = deg[top.id] || 0;
  const linked = anchors.filter(a => a.id !== top.id && (kg.edges || []).some(e => (e.from === top.id && e.to === a.id) || (e.to === top.id && e.from === a.id))).slice(0, 4).map(a => a.name);
  const chips = linked.map(n => `<span class="cd-prof__chip">${_esc(n)}</span>`).join('');
  return `
    <div class="cd-prof">
      <div class="cd-prof__head">
        <div class="cd-prof__av">${_esc((top.name || '?')[0])}</div>
        <div>
          <div class="cd-prof__name">${_esc(top.name)}</div>
          <div class="cd-prof__type">${_esc(top.type)} · core node</div>
        </div>
        <div class="cd-prof__stat"><span>${connections}</span><small>connections</small></div>
      </div>
      <p class="cd-prof__role">${_esc(top.summary || 'A key node in the simulated world — behaviour ripples through its connections.')}</p>
      ${chips ? `<div class="cd-prof__chips"><span class="cd-prof__chips-l">Connected</span>${chips}</div>` : ''}
    </div>`;
}

// The agent activity feed (OASIS-style posts) for this scenario.
function _feed(demo) {
  if (!demo.feed || !demo.feed.length) return '';
  const tone = { POSITIVE: 'pos', NEUTRAL: 'neu', NEGATIVE: 'neg' };
  return demo.feed.map((p, i) => `
    <div class="cd-post">
      <div class="cd-post__av" style="background:${AVA[i % AVA.length]}">${_esc((p.name || '?')[0])}</div>
      <div class="cd-post__body">
        <div class="cd-post__meta"><span class="cd-post__name">${_esc(p.name)}</span><span class="cd-post__handle">${_esc(p.handle)}</span><span class="cd-post__round">· Round ${p.round}</span></div>
        <p class="cd-post__text">${_esc(p.text)}</p>
        <div class="cd-post__foot"><span>↑ ${(p.up || 0).toLocaleString()}</span><span>↻ ${(p.repost || 0).toLocaleString()}</span><span class="cd-post__sent cd-post__sent--${tone[p.sentiment] || 'neu'}">${_esc(p.sentiment || 'NEUTRAL')}</span></div>
      </div>
    </div>`).join('');
}

const STAGES = [
  ['Ontology', 'An LLM reads the scenario and extracts the entity types and relationships that matter.'],
  ['Knowledge graph', 'A Zep-backed graph is built from those entities — the "world" the agents live in.'],
  ['Agent profiles', 'Agents are sampled from real demographic and firm-level distributions, each with goals and constraints.'],
  ['OASIS simulation', 'Agents interact over many rounds, forming and revising expectations as the scenario unfolds.'],
  ['Report', 'A ReACT report agent aggregates behaviour through IO + CGE + Monte-Carlo layers into the findings below.'],
];

export function createCaseDetail() {
  const el = document.createElement('div');
  el.className = 'screen flow-screen flow-screen--case';
  el.id = 'screen-case-detail';
  el.innerHTML = `<div class="cd-shell"></div>`;
  const shell = el.querySelector('.cd-shell');

  // ── interactive knowledge graph (3d-force-graph, lazy-mounted) ──
  // Same renderer as the Live Demo / Simulation modules. Mounted only once
  // the graph scrolls into view (heavy WebGL), and torn down when the screen
  // is left so we don't leak a GPU context per visit.
  let kgApi = null, kgModal = null, currentDemo = null;
  function _teardownKG() {
    if (kgApi && kgApi.destroy) { try { kgApi.destroy(); } catch (e) { /* noop */ } }
    kgApi = null;
    if (kgModal && kgModal.parentNode) kgModal.parentNode.removeChild(kgModal);
    kgModal = null;
  }
  async function _mountKG(host, demo) {
    if (kgApi) return;
    try {
      const [{ mount3DGraph }, { createAgentModal }] = await Promise.all([
        import('./kg-3d.js'),
        import('../components/agent-modal.js'),
      ]);
      if (!host.isConnected || kgApi) return;
      const data = densifyKG(demo.kg || { nodes: [], edges: [] });
      kgModal = createAgentModal();
      document.body.appendChild(kgModal);
      kgApi = mount3DGraph(host, kgModal, () => data);
      // mount3DGraph seeds with EMPTY data — populate + fit the view now.
      if (kgApi && kgApi.rebuild) kgApi.rebuild();
    } catch (e) {
      console.warn('[case-detail] KG mount failed — falling back to static snapshot', e);
      host.innerHTML = _kgSnapshot(demo);
    }
  }
  // Router hooks (goToScreen in main.js). Mount the graph only once the screen
  // is active + sized; tear the WebGL context down when we leave.
  el._onActivate = () => {
    const host = shell.querySelector('[data-kg-host]');
    if (kgApi || !currentDemo) return;
    // setTimeout (not rAF) — rAF is paused when the tab isn't visible, which
    // would leave the graph unmounted in background/headless contexts.
    if (host) setTimeout(() => { if (!kgApi) _mountKG(host, currentDemo); }, 0);
  };
  el._onDeactivate = () => _teardownKG();

  el._loadCase = (index) => {
    _teardownKG();
    const demo = getDemoForIndex(index);
    if (!demo) return;
    currentDemo = demo;
    el._caseIndex = index;
    const r = enrichReport(demo);
    const kg = densifyKG(demo.kg || { nodes: [], edges: [] });
    const agents = (demo.params && demo.params.agentCount) || 2000;
    const horizon = (demo.params && demo.params.timeHorizon) || '—';
    const anchors = (demo.kg && demo.kg.nodes ? demo.kg.nodes : [])
      .filter(n => n.type && !['Metric'].includes(n.type)).slice(0, 8).map(n => n.name);

    const heroStats = (demo.hero || []).map(h =>
      `<div class="cd-stat"><div class="cd-stat__num">${h.num}</div><div class="cd-stat__lbl">${(h.label || '').split('<br>')[0]}</div></div>`
    ).join('');

    const glance = [
      ['Agents', agents.toLocaleString()],
      ['Graph entities', kg.nodes.length.toLocaleString()],
      ['Horizon', horizon],
      ['Report sections', String((r.sections || []).length)],
    ].map(([k, v]) => `<div class="cd-glance__item"><span class="cd-glance__v">${v}</span><span class="cd-glance__k">${k}</span></div>`).join('');

    // Visuals live UNDER their corresponding stage: the knowledge-graph
    // snapshot + node detail belong to stage 2 (Knowledge graph); the agent
    // activity feed belongs to stage 3 (Agent profiles). Each slot prefers a
    // real screenshot dropped into /public/case-media/case-<index>-<key>.png;
    // if that file is absent the generated fallback renders instead.
    const shot = (key, alt, fallback) => `
      <figure class="cd-shot" data-shot>
        <img class="cd-shot__img" src="/case-media/case-${index}-${key}.png" alt="${alt}"
             onload="this.closest('[data-shot]').classList.add('cd-shot--ok')"
             onerror="this.remove()">
        <div class="cd-shot__fallback">${fallback}</div>
      </figure>`;
    // The interactive knowledge graph is pulled OUT of the numbered steps and
    // shown as its own large feature block below the stage list (see below).
    const stageVisual = (i) => {
      if (i === 2 && demo.feed && demo.feed.length) return `
        <div class="cd-stage-vis">
          <div class="cd-feed__head">Sampled agent activity</div>
          ${shot('feed', 'Agent activity feed for this scenario', `<div class="cd-feed cd-feed--panel">${_feed(demo)}</div>`)}
        </div>`;
      return '';
    };
    const stageHtml = STAGES.map(([t, d], i) => `
      <div class="cd-stageblock">
        <div class="cd-stage">
          <span class="cd-stage__n">${i + 1}</span>
          <div class="cd-stage__txt"><div class="cd-stage__t">${t}</div><div class="cd-stage__d">${d}</div></div>
        </div>
        ${stageVisual(i)}
      </div>`).join('');

    const SECTION_STYLE = 'padding:30px 0;border-top:1px solid #e2e8f0;opacity:1;transform:none;';
    const H2_STYLE = "font-family:'Source Serif 4',serif;font-size:23px;margin:0 0 16px;color:#0f172a;font-weight:600;";
    const NUM_STYLE = "font-family:'JetBrains Mono',monospace;font-size:13px;color:#fb7c4d;margin-right:12px;";
    const reportHtml = (r.sections || []).map(s => `
      <section class="report-section" style="${SECTION_STYLE}">
        <h2 style="${H2_STYLE}">${s.num ? `<span style="${NUM_STYLE}">${/^\d$/.test(s.num) ? '0' + s.num : s.num}</span>` : ''}${s.title || ''}</h2>
        <div class="report-section__body">${s.body || ''}</div>
      </section>`).join('');

    shell.innerHTML = `
      <button type="button" class="cd-back" data-act="back">← All use cases</button>

      <header class="cd-hero">
        <span class="cd-eyebrow">${demo.report ? demo.report.subtitle || 'Use case' : 'Use case'}</span>
        <h1 class="cd-title">${(demo.report && demo.report.title) || ''}</h1>
        ${demo.report && demo.report.abstract ? `<p class="cd-lede">${demo.report.abstract}</p>` : ''}
        <div class="cd-hero__stats">${heroStats}</div>
        <div class="cd-cta-row">
          <button type="button" class="cd-btn cd-btn--primary" data-act="run">Watch the live simulation →</button>
          <button type="button" class="cd-btn" data-act="own">Run your own scenario</button>
        </div>
      </header>

      <section class="cd-block">
        <div class="cd-glance">${glance}</div>
      </section>

      <section class="cd-block">
        <h2 class="cd-h2">The question</h2>
        <p class="cd-p cd-p--muted">The exact scenario put to Loka's agents:</p>
        <blockquote class="cd-question">${demo.scenario || ''}</blockquote>
      </section>

      <section class="cd-block">
        <h2 class="cd-h2">How Loka simulated this</h2>
        <p class="cd-p">Loka deploys <strong>${agents.toLocaleString()} autonomous agents</strong> against this question over a <strong>${horizon}</strong> horizon, then turns their collective behaviour into the quantitative findings below. The run moves through five stages; the interactive knowledge graph and sampled agent activity come straight from the actual run:</p>
        <div class="cd-stagelist">${stageHtml}</div>

        <figure class="cd-kg cd-kg--feature">
          <div class="cd-kg__label">The knowledge graph · ${kg.nodes.length.toLocaleString()} entities</div>
          <div class="cd-kg-host" data-kg-host></div>
          <figcaption class="cd-kg__cap">The world Loka's agents inhabit — anchors like ${anchors.slice(0, 4).map(a => `<strong>${a}</strong>`).join(', ')}… drive the behaviour that becomes the findings below.<span class="cd-kg__hint">Drag to rotate · scroll to zoom · click a node for detail</span></figcaption>
        </figure>
      </section>

      <section class="cd-block cd-report">
        <h2 class="cd-h2">The report</h2>
        ${reportHtml}
      </section>

      <div class="cd-foot-cta">
        <button type="button" class="cd-btn cd-btn--primary" data-act="run">Watch the live simulation →</button>
      </div>
    `;

    // wire actions
    shell.querySelectorAll('[data-act="back"]').forEach(b => b.addEventListener('click', () => {
      window.dispatchEvent(new CustomEvent('loka:case-detail-back'));
    }));
    shell.querySelectorAll('[data-act="run"]').forEach(b => b.addEventListener('click', () => {
      window.dispatchEvent(new CustomEvent('loka:start-usecase-demo', { detail: { index } }));
    }));
    shell.querySelectorAll('[data-act="own"]').forEach(b => b.addEventListener('click', () => {
      window.dispatchEvent(new CustomEvent('loka:case-detail-own'));
    }));

    _buildToc();

    // The interactive KG mounts from el._onActivate (once the screen is
    // active + sized). If we are ALREADY on the case-detail screen (re-loading
    // a different case without a screen change), mount now.
    if (el.classList.contains('active')) el._onActivate();

    shell.scrollTop = 0;
    el.scrollTop = 0;
  };

  // Build a fixed "on this page" rail from the rendered headings, with
  // smooth-scroll on click and IntersectionObserver scroll-spy. Top-level
  // entries come from each section's <h2>; the report's sub-sections nest.
  function _buildToc() {
    el.querySelector('.cd-toc')?.remove();
    if (el._tocObs) { el._tocObs.disconnect(); el._tocObs = null; }

    let uid = 0;
    const anchor = (h) => { const id = `cd-sec-${uid++}`; h.id = id; h.classList.add('cd-anchor'); return id; };
    const items = [];
    shell.querySelectorAll('.cd-block > .cd-h2').forEach(h => {
      const item = { id: anchor(h), label: h.textContent.trim(), children: [] };
      const block = h.closest('.cd-block');
      if (block && block.classList.contains('cd-report')) {
        block.querySelectorAll('.report-section h2').forEach(sh => {
          const numEl = sh.querySelector('span');
          const num = numEl ? numEl.textContent.trim() : '';
          const full = (numEl ? sh.textContent.replace(numEl.textContent, '') : sh.textContent).trim();
          // TOC shows a short label: the part before the first colon (e.g.
          // "Executive Summary: Income Growth and …" → "Executive Summary"),
          // truncated as a fallback. The section heading itself stays full.
          let label = full.split(':')[0].trim();
          if (label.length > 34) label = label.slice(0, 33).trim() + '…';
          item.children.push({ id: anchor(sh), label, num });
        });
      }
      items.push(item);
    });
    if (!items.length) return;

    const nav = document.createElement('nav');
    nav.className = 'cd-toc';
    nav.setAttribute('aria-label', 'On this page');
    nav.innerHTML = `
      <div class="cd-toc__title">On this page</div>
      <ul class="cd-toc__list">
        ${items.map(it => `
          <li>
            <a href="#" data-target="${it.id}">${it.label}</a>
            ${it.children.length ? `<ul class="cd-toc__sub">${it.children.map(c => `<li><a href="#" data-target="${c.id}"><span class="cd-toc__num">${c.num}</span><span>${c.label}</span></a></li>`).join('')}</ul>` : ''}
          </li>`).join('')}
      </ul>`;
    el.appendChild(nav);

    const linkById = {};
    nav.querySelectorAll('a[data-target]').forEach(a => {
      linkById[a.dataset.target] = a;
      a.addEventListener('click', (ev) => {
        ev.preventDefault();
        const t = document.getElementById(a.dataset.target);
        if (t) t.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
    });

    const anchors = [...shell.querySelectorAll('.cd-anchor')];
    const visible = new Set();
    const obs = new IntersectionObserver((entries) => {
      entries.forEach(e => { if (e.isIntersecting) visible.add(e.target); else visible.delete(e.target); });
      const current = anchors.find(a => visible.has(a)) || null;
      if (!current) return;
      nav.querySelectorAll('a.is-active').forEach(a => a.classList.remove('is-active'));
      const a = linkById[current.id];
      if (a) a.classList.add('is-active');
    }, { rootMargin: '-100px 0px -70% 0px', threshold: 0 });
    anchors.forEach(a => obs.observe(a));
    el._tocObs = obs;
  };

  return el;
}
