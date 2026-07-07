// Landing — LokaWorld dark cinematic home (feat/dark-landing).
// Faithful to the pasted concept: fixed mix-blend nav → text hero → a pinned
// scroll story (globe → map → city → agents → KPIs → report) → use cases →
// research → pipeline → footer. Pure SVG/CSS/DOM — no WebGL, no video.
// Content is real (6 use cases, the lab's real papers, the Gulf report) and
// wired into the app flow. All markup is lw- classed + scoped by src/dark-landing.css.
//
// createLanding(onStart, onDemo):
//   onStart — "Start simulation" CTAs (login gate handled in main.js)
//   onDemo  — kept for signature compatibility; use-case cards open the
//             case-detail page directly via the loka:open-case-detail event.

import '../dark-landing.css';
import { openPilotForm } from '../components/pilot-form.js';
import { openLoginModal } from '../components/login_modal.js';
import { isLoggedIn, getUser } from '../lib/auth.js';
import { getDemoForIndex, densifyKG } from '../data/use_case_demos.js';
import { mountDotGlobe } from '../components/dot-globe.js';

// ── real content ─────────────────────────────────────────────────────────
// Every card is a FORWARD-LOOKING simulation, not a backtest. The overlay tag
// carries the case's DOMAIN (distinct per card, so it's information not a
// repeated decoration); the single meta chip states the forward-projection
// horizon. `horizon` mirrors use_case_demos.js timeHorizon.
const USE_CASES = [
  { i: 6, domain: 'Fintech', title: 'Digital Assets & Fintech', scenario: 'HK Stablecoins Ordinance + Cyberport hub', output: '8–12 issuers · +15–25% fintech jobs', horizon: '3 years', img: '/case-media/case-6-place.jpg' },
  { i: 7, domain: 'Sovereign AI', title: 'Sovereign Tech & AI', scenario: "An emirate's $25B AI buildout", output: '18.4GW · digital economy 11.7→18%', horizon: '7 years', img: '/case-media/case-7-place.jpg' },
  { i: 8, domain: 'Payments', title: 'Payments & Remittances', scenario: "Honduras's $9B remittances, 6%→<1% fees", output: '$450–540M/yr retained by households', horizon: '3 years', img: '/case-media/case-8-place.jpg' },
  { i: 0, domain: 'Macro policy', title: 'Gulf Diversification', scenario: '$20B non-oil program', output: '+6.8pp GDP · 140K jobs', horizon: '5 years', img: 'https://images.unsplash.com/photo-1512453979798-5ea266f8880c?q=80&w=1600&auto=format&fit=crop' },
  { i: 1, domain: 'Infrastructure', title: 'Water & Sanitation', scenario: 'Access for 2M people', output: '3.6× 10-year return', horizon: '10 years', img: '/case-media/case-1-place.jpg' },
  { i: 2, domain: 'Tourism', title: 'Cultural Exposition', scenario: 'Year-long world expo', output: '+1.9% GDP · net-new visitors', horizon: '12 months', img: 'https://images.unsplash.com/photo-1470004914212-05527e49370b?q=80&w=1600&auto=format&fit=crop' },
  { i: 3, domain: 'Financial inclusion', title: "Women's Microfinance", scenario: '100K women entrepreneurs', output: '+34% household income', horizon: '5 years', img: '/case-media/case-3-place.jpg' },
  { i: 4, domain: 'Immigration', title: 'Skilled-Residency Visa', scenario: '10-year skilled visa', output: '+85K inflow/yr · unlocks FDI', horizon: '5 years', img: 'https://images.unsplash.com/photo-1512453979798-5ea266f8880c?q=80&w=1600&auto=format&fit=crop' },
  { i: 5, domain: 'Climate', title: 'Coastal Adaptation', scenario: '$3B climate infrastructure', output: '$11B losses avoided by 2040', horizon: '15 years', img: '/case-media/case-5-place.jpg' },
];

const PAPERS = [
  { date: 'OSDI ’16', pill: 'Published', title: 'NOPaxos: Replacing Consensus with Network Ordering', abstract: 'Co-designs state-machine replication with the datacenter network — an Ordered Unreliable Multicast primitive lets the network order requests, reaching strong consistency without replica coordination.', url: 'https://www.comp.nus.edu.sg/~lijl/papers/nopaxos-osdi16.pdf' },
  { date: 'SIGCOMM ’23', pill: 'Published', title: 'NeoBFT: Authenticated In-Network Ordering', abstract: 'An authenticated ordered multicast primitive on programmable switches gives transferable authentication and non-equivocation, so correct replicas deliver in the same order even under Byzantine faults.', url: 'https://dl.acm.org/doi/pdf/10.1145/3603269.3604874' },
  { date: 'USENIX ATC ’25', pill: 'Published', title: 'Resource Multiplexing in Tuning & Serving LLMs', abstract: 'LLMStation spatially and temporally multiplexes concurrent fine-tuning and inference, delivering 1.38×–14.77× the throughput of prior systems while holding inference latency SLOs.', url: 'https://www.usenix.org/system/files/atc25-he-yongjun.pdf' },
  { date: 'arXiv', pill: 'Preprint', title: 'Chrono: A P2P Network with Verifiable Causality', abstract: 'The Decaying Onion Bloom Clock scales independently of network size; incrementally verifiable computation proves each clock’s construction — verifiable causal ordering in a permissionless network.', url: 'https://arxiv.org/pdf/2310.08373' },
  { date: 'arXiv', pill: 'Preprint', title: 'Building a Verifiable Logical Clock for P2P Networks', abstract: 'Redefines causality under the Byzantine failure model with a customizable validator abstraction, outperforming state-of-the-art BFT total-order protocols at marginal overhead.', url: 'https://arxiv.org/pdf/2405.13349' },
  { date: 'Preprint', pill: 'Preprint', title: 'Cloud-Native to AI-Native', abstract: 'A forward-looking piece on how infrastructure, scheduling and data systems must evolve as AI models — not web services — become the datacenter’s primary tenant.', url: 'https://yao.lu/ai_native.pdf' },
];

const PIPELINE = [
  ['01 // INGESTION', 'Scenario Definition', 'A natural-language scenario — a policy change, shock or structural shift — is parsed by an LLM into structured entities, parameters and relationships.'],
  ['02 // INITIALIZATION', 'Agent Instantiation', 'Thousands of agents are sampled from real demographic and firm-level distributions, each carrying occupation, income band, balance sheet and behavioural profile.'],
  ['03 // EXECUTION', 'Temporal Simulation', 'Agents interact over the OASIS engine across many rounds, forming and revising expectations. Market dynamics emerge — no top-down hardcoded rules.'],
  ['04 // EXTRACTION', 'Quantitative Synthesis', 'Micro-behaviour is aggregated through input-output, CGE and Monte-Carlo (n=10,000) layers into macro-metrics with confidence intervals.'],
];

// Authorities whose decisions Loka can simulate the impact of. Marks are
// inline stroke SVGs, restyled by the ticker CSS (14px, hairline stroke,
// muted ink) so they read as quiet glyphs, not cartoon icons.
const TICKER_ICONS = {
  FIFA:                    `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><circle cx="12" cy="12" r="9"/><path d="M12 3v18M3 12h18M6 6l12 12M18 6L6 18"/></svg>`,
  'Formula 1':             `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M3 17h7l4-4h7M3 17l3-3h6"/><circle cx="6" cy="19" r="1.4" fill="currentColor"/><circle cx="18" cy="19" r="1.4" fill="currentColor"/></svg>`,
  IOC:                     `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><circle cx="6" cy="10" r="3"/><circle cx="12" cy="10" r="3"/><circle cx="18" cy="10" r="3"/><circle cx="9" cy="15" r="3"/><circle cx="15" cy="15" r="3"/></svg>`,
  UEFA:                    `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><circle cx="12" cy="12" r="9"/><path d="M5 8l7 4 7-4M5 16l7-4 7 4"/></svg>`,
  NBA:                     `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><circle cx="12" cy="12" r="9"/><path d="M3 12c3 0 6 3 9 3s6-3 9-3M12 3c0 3 3 6 3 9s-3 6-3 9M12 3c0 3-3 6-3 9s3 6 3 9"/></svg>`,
  'Live Nation':           `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M9 18V6l11 6-11 6z"/><path d="M4 5v14"/></svg>`,
  AEG:                     `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M4 19L12 4l8 15"/><path d="M7 14h10"/></svg>`,
  Ticketmaster:            `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M3 8a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v2a2 2 0 0 0 0 4v2a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-2a2 2 0 0 0 0-4V8z"/><path d="M11 7v10"/></svg>`,
  'Red Bull':              `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M5 13c0-4 3-7 7-7s7 3 7 7-3 6-7 6-7-2-7-6z"/><path d="M9 11l3 5 3-5"/></svg>`,
  'Singapore Tourism Board': `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M4 20c2-6 6-9 8-9s6 3 8 9"/><circle cx="12" cy="6" r="2.5"/><path d="M4 20h16"/></svg>`,
  'Monetary Authority of Singapore': `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M3 10l9-6 9 6"/><path d="M5 10v9M19 10v9M9 10v9M15 10v9M3 19h18"/></svg>`,
  'Marina Bay Sands':      `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M5 18V8M12 18V6M19 18V8"/><path d="M3 18h18"/><path d="M3 8c4-1 14-1 18 0"/></svg>`,
  Coachella:               `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M3 19l9-14 9 14"/><path d="M7 19v-4M17 19v-4"/></svg>`,
  Glastonbury:             `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M4 20l8-12 8 12"/><path d="M9 20v-5h6v5"/></svg>`,
  'Universal Music':       `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><circle cx="12" cy="12" r="9"/><path d="M9 8v6a2 2 0 0 0 4 0V8M13 8v6a2 2 0 0 0 4 0V8"/></svg>`,
  'NFL':                   `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><ellipse cx="12" cy="12" rx="9" ry="5" transform="rotate(-20 12 12)"/><path d="M9 11l6 2M10 9l4 6"/></svg>`,
  'Olympic Games':         `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M5 7l7-4 7 4-7 4-7-4z"/><path d="M5 7v6l7 4 7-4V7"/></svg>`,
  'World Expo':            `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><circle cx="12" cy="12" r="9"/><path d="M3 12c3-3 15-3 18 0M3 12c3 3 15 3 18 0M12 3v18"/></svg>`,
};

const clamp01 = v => Math.max(0, Math.min(v, 1));
const mapRange = (v, a, b, o1, o2) => { const t = clamp01((v - a) / (b - a)); return o1 + (o2 - o1) * t; };
const hash = i => { const x = Math.sin(i * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };

// dense point-cloud sphere (fibonacci) — drawn on canvas each frame as
// tiny horizontal scan-dashes, à la Aaru's "human granularity".
const GLOBE_N = 1150;
const GLOBE_PTS = [];
for (let i = 0; i < GLOBE_N; i++) {
  const y = 1 - 2 * (i + 0.5) / GLOBE_N;
  const rr = Math.sqrt(Math.max(0, 1 - y * y));
  const th = Math.PI * (1 + Math.sqrt(5)) * i;
  GLOBE_PTS.push({ x: Math.cos(th) * rr, y, z: Math.sin(th) * rr, ph: hash(i) * 6.283, hub: i % 23 === 0 });
}

export function createLanding(onStart, onDemo) {
  onDemo = onDemo || onStart;
  const openCase = (i) => window.dispatchEvent(new CustomEvent('loka:open-case-detail', { detail: { index: i } }));

  const el = document.createElement('div');
  el.className = 'screen lw';
  el.id = 'screen-landing';
  el.innerHTML = `
    <nav class="lw-nav">
      <button class="lw-logo" data-go="top">LokaWorld</button>
      <div class="lw-nav-links">
        <button class="lw-nav-link" data-scroll="uc">Use Cases</button>
        <button class="lw-nav-link" data-scroll="research">Research</button>
        <button class="lw-nav-link" data-act="benchmark">Benchmark</button>
        <button class="lw-nav-link lw-signin" data-act="signin"></button>
        <button class="lw-btn" data-act="start">Start Simulation</button>
      </div>
    </nav>

    <section class="lw-hero">
      <div class="lw-hero-globe" aria-hidden="true">
        <canvas data-hero-globe></canvas>
      </div>
      <div class="lw-hero-content">
        <h1 class="lw-display">Simulate the<br>economy.</h1>
        <p class="lw-hero-desc">Deploy thousands of autonomous AI agents against real-world economic scenarios to generate institutional-grade quantitative forecasts.</p>
        <div class="lw-hero-ctas">
          <button class="lw-btn" data-act="pilot">Request a Pilot</button>
          <button class="lw-nav-link" data-scroll="research">Read the Research</button>
        </div>
      </div>
      <div class="lw-hero-stats">
        <div class="lw-stat-group"><span class="lw-mono lw-muted">Agents</span><span class="lw-stat-val">2,000+</span></div>
        <div class="lw-stat-group"><span class="lw-mono lw-muted">Industries</span><span class="lw-stat-val">200+</span></div>
        <div class="lw-stat-group"><span class="lw-mono lw-muted">Backtest accuracy</span><span class="lw-stat-val">94.2%</span></div>
      </div>
      <div class="lw-ticker" aria-hidden="true">
        <span class="lw-ticker__label">Simulated for</span>
        <div class="lw-ticker__viewport"><div class="lw-ticker__track" data-ticker></div></div>
      </div>
    </section>

    <section class="lw-story" data-story>
      <div class="lw-sticky">
        <div class="lw-grain"></div>
        <div class="lw-vignette"></div>

        <div class="lw-howit" data-steps>
          <div class="lw-howit-title">How it works</div>
          <nav class="lw-steps">
            ${['Question', 'Run the model', 'The report'].map((t, i) => `<div class="lw-step-dot">${i > 0 ? '<span class="lw-step-line"></span>' : ''}<span class="lw-step-node">${i + 1}</span><span class="lw-step-t">${t}</span></div>`).join('')}
          </nav>
        </div>

        <!-- 01 · The question -->
        <div class="lw-layer lw-act" data-layer="q">
          <div class="lw-act-inner">
            <div class="lw-ask">
              <span class="lw-ask-prompt">You ask</span>
              <div class="lw-ask-field">
                <span class="lw-ask-q">If a Gulf economy stakes <em>$20B</em> on life after oil, does diversification actually work?</span>
                <span class="lw-ask-caret"></span>
              </div>
            </div>
            <p class="lw-act-sub">In reality a bet this size runs once. Here, it runs first.</p>
          </div>
        </div>

        <!-- 02 · Run the model -->
        <div class="lw-layer lw-act" data-layer="run">
          <div class="lw-kg-host" data-kg-host aria-hidden="true"></div>
          <div class="lw-run">
            <div class="lw-run-panel">
              <div class="lw-run-stat"><b data-kg-nodes>0</b><span>entities mapped</span></div>
              <div class="lw-run-stat"><b data-kg-edges>0</b><span>relationships</span></div>
              <div class="lw-run-stat"><b>2,000</b><span>autonomous agents</span></div>
            </div>
          </div>
        </div>

        <!-- 03 · The report -->
        <div class="lw-layer lw-act" data-layer="report">
          <div class="lw-paper">
            <div class="lw-paper-head">
              <div class="lw-paper-meta"><span>LOKA_SIM_REPORT</span><span>HORIZON: 5Y</span></div>
              <h2 class="lw-paper-title">Economic Diversification of a Gulf Petro-Economy</h2>
            </div>
            <div class="lw-paper-body">
              <p>Baseline lifts the non-oil share of GDP by 6.8pp, creates ~140,000 net private-sector jobs and attracts $4.2B in incremental annual FDI over five years.</p>
              <br>
              <p>The decisive constraint is skilled labour, not capital — and FDI steps up only once 100% foreign ownership is credible. You saw why before you spent a dirham.</p>
            </div>
            <div class="lw-paper-btn" data-act="case">READ THE FULL REPORT →</div>
            <div class="lw-paper-btn lw-paper-btn--ghost" data-act="start">START YOUR OWN SIMULATION</div>
          </div>
        </div>
      </div>
    </section>

    <section class="lw-usecases" data-sec="uc">
      <div class="lw-container">
        <h2 class="lw-display lw-sechead lw-reveal">One engine,<br>many decisions.</h2>
        <div class="lw-uc-grid">
          ${USE_CASES.map((c, k) => `
            <button class="lw-uc lw-reveal" data-case="${c.i}" style="transition-delay:${0.05 * k}s">
              <div class="lw-uc-thumb">
                <img src="${c.img}" alt="" loading="lazy" onerror="this.style.display='none'">
              </div>
              <div class="lw-uc-body">
                <h3 class="lw-uc-title">${c.title}</h3>
                <div class="lw-uc-row" style="margin:1.4rem 0 0.5rem"><span>SCENARIO</span><span class="lw-uc-val">${c.scenario}</span></div>
                <div class="lw-uc-row"><span>OUTPUT</span><span class="lw-uc-val">${c.output}</span></div>
                <div class="lw-uc-meta">
                  <span class="lw-uc-chip"><span class="lw-uc-chip__dot"></span>${c.domain}</span>
                  <span class="lw-uc-chip lw-uc-chip--ghost">Horizon · ${c.horizon}</span>
                </div>
              </div>
            </button>`).join('')}
        </div>
      </div>
    </section>

    <section class="lw-research" data-sec="research">
      <div class="lw-container">
        <h2 class="lw-mono lw-muted" style="margin-bottom:3rem">Research</h2>
        <div class="lw-paperlist">
          ${PAPERS.map(p => `
            <a class="lw-paperrow lw-reveal" href="${p.url}" target="_blank" rel="noopener noreferrer">
              <div class="lw-papermeta"><span class="lw-mono lw-muted">${p.date}</span><span class="lw-pill">${p.pill}</span></div>
              <div><h3 class="lw-papertitle">${p.title}</h3><p class="lw-abstract">${p.abstract}</p></div>
              <div class="lw-paperarrow">→</div>
            </a>`).join('')}
        </div>
      </div>
    </section>

    <section class="lw-pipeline">
      <div class="lw-container">
        <h2 class="lw-display lw-sechead lw-reveal">The intelligence pipeline.</h2>
        <div class="lw-pipe" data-pipe>
          <div class="lw-pipeline-line"></div>
          <div class="lw-pipe-bar" data-pipe-bar></div>
          <div class="lw-pipe-steps">
            ${PIPELINE.map(([n, t, d]) => `
              <div class="lw-pipe-step"><div class="lw-step-num">${n}</div><h3 class="lw-step-title lw-display">${t}</h3><p class="lw-muted">${d}</p></div>`).join('')}
          </div>
        </div>
      </div>
    </section>

    <footer class="lw-footer">
      <div class="lw-container">
        <h2 class="lw-footer-cta lw-display">Ready to simulate?</h2>
        <button class="lw-btn" style="font-size:0.85rem;padding:1rem 3rem" data-act="start">Request Platform Access</button>
        <div class="lw-footer-meta">
          <span>© 2026 Advaita Lab · LokaWorld</span>
          <span>SYS_STATUS: OPERATIONAL</span>
          <span>Terms &amp; Privacy</span>
        </div>
      </div>
    </footer>
  `;

  // ── wiring ──
  el.querySelectorAll('[data-act="start"]').forEach(b => b.addEventListener('click', () => onStart && onStart()));
  el.querySelectorAll('[data-act="pilot"]').forEach(b => b.addEventListener('click', openPilotForm));
  el.querySelectorAll('[data-act="benchmark"]').forEach(b => b.addEventListener('click', () => window.dispatchEvent(new CustomEvent('loka:open-benchmark'))));

  // partner/authority ticker — content doubled for a seamless loop
  const tickerTrack = el.querySelector('[data-ticker]');
  const tickerHtml = Object.entries(TICKER_ICONS)
    .map(([name, svg]) => `<span class="lw-ticker__item">${svg}<span>${name.replace('&', '&amp;')}</span></span>`).join('');
  tickerTrack.innerHTML = tickerHtml + tickerHtml;
  el.querySelector('[data-act="case"]').addEventListener('click', () => openCase(0));
  el.querySelectorAll('[data-case]').forEach(b => b.addEventListener('click', () => openCase(parseInt(b.dataset.case, 10))));
  el.querySelector('[data-go="top"]').addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'smooth' }));
  el.querySelectorAll('[data-scroll]').forEach(b => b.addEventListener('click', () => {
    const t = el.querySelector(`[data-sec="${b.dataset.scroll}"]`);
    if (t) t.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }));

  // auth chip (sign in / signed-in handle)
  const signin = el.querySelector('[data-act="signin"]');
  function renderAuth() {
    if (isLoggedIn()) {
      const u = getUser() || {};
      let h = (u.email || 'Account').split('@')[0];
      if (h.length > 12) h = h.slice(0, 11) + '…';
      signin.textContent = h;
      signin.onclick = () => onStart && onStart();
    } else {
      signin.textContent = 'Sign in';
      signin.onclick = () => openLoginModal();
    }
  }
  renderAuth();
  window.addEventListener('loka:auth-changed', renderAuth);

  // ── scroll story driver (scroll position = playhead) ──
  const story = el.querySelector('[data-story]');
  const layers = {};
  el.querySelectorAll('[data-layer]').forEach(l => { layers[l.dataset.layer] = l; });
  const stepDots = el.querySelectorAll('.lw-step-dot');
  const kgHost = el.querySelector('[data-kg-host]');
  const kgNodesOut = el.querySelector('[data-kg-nodes]');
  const kgEdgesOut = el.querySelector('[data-kg-edges]');
  const reportDoc = el.querySelector('.lw-paper');

  // hero dot-globe (2D ring point-cloud earth): slow horizontal spin +
  // per-ring twinkle. Charcoal gray on the light hero; auto-starts via RO.
  const heroGlobe = mountDotGlobe(el.querySelector('[data-hero-globe]'), { color: '#141519' });

  // Act-02 knowledge graph — the real Use-Case 3D force graph (kg-3d.js),
  // grown in via its built-in grow() animation. Lazy-loaded (three.js) the
  // first time the story is on screen; grow fires once act 2 is reached.
  let kgApi = null, kgStarted = false;
  async function ensureKG() {
    if (kgApi) return kgApi;
    const { mount3DGraph } = await import('./kg-3d.js');
    // Seed the Gulf KG with a few extra government-department anchors so the
    // graph reads as government-heavy, then densify to a larger node count.
    const base = getDemoForIndex(0).kg || { nodes: [], edges: [] };
    const anchorId = (base.nodes[0] || {}).id;
    const govAnchors = [
      { id: 'gov-econ', name: 'Ministry of Economy', type: 'GovernmentAgency' },
      { id: 'gov-cbank', name: 'Central Bank', type: 'GovernmentAgency' },
      { id: 'gov-reg', name: 'Regulatory Commission', type: 'GovernmentAgency' },
      { id: 'gov-plan', name: 'Central Planning Authority', type: 'GovernmentAgency' },
    ];
    const govEdges = [];
    govAnchors.forEach((g, i) => {
      if (anchorId) govEdges.push({ from: g.id, to: anchorId });
      if (i > 0) govEdges.push({ from: g.id, to: govAnchors[i - 1].id });
    });
    const kg = { nodes: [...base.nodes, ...govAnchors], edges: [...(base.edges || []), ...govEdges] };
    const data = densifyKG(kg, 700);
    // Detached stub as the click-modal target — node clicks stay harmless
    // no-ops in the story (drag-to-rotate is the intended interaction).
    kgApi = mount3DGraph(kgHost, document.createElement('div'), () => data, { theme: 'gold', totalDurationMs: 5200, noZoom: true, noAutoFit: true, background: 'rgba(5,5,6,0)', initialCameraZ: 900 });
    return kgApi;
  }
  function startKG() {
    if (kgStarted) return; kgStarted = true;
    ensureKG().then(api => {
      let fitted = false;
      api.grow({ totalDurationMs: 5200, onProgress: (pp, n, l) => {
        kgNodesOut.textContent = String(n);
        kgEdgesOut.textContent = String(l);
        if (pp >= 1 && !fitted) { fitted = true; setTimeout(() => { try { api.fitCore ? api.fitCore(800) : api.reset(); } catch (_) {} }, 400); }
      } });
      api.startAutoRotate && api.startAutoRotate();
    });
  }

  function renderStory(p) {
    // ── Act 01 · the question ──
    const qOp = mapRange(p, 0.24, 0.32, 1, 0);
    layers.q.style.opacity = String(qOp);
    layers.q.style.transform = `translateY(${mapRange(p, 0, 0.32, 0, -40)}px)`;

    // ── Act 02 · run the model ──
    const runOp = mapRange(p, 0.30, 0.38, 0, 1) * mapRange(p, 0.60, 0.68, 1, 0);
    layers.run.style.opacity = String(runOp);
    layers.run.style.transform = `translateY(${mapRange(p, 0.30, 0.42, 40, 0)}px)`;
    // knowledge graph: kick off the real 3D graph's grow() once act 2 opens
    if (p > 0.33 && p < 0.66) startKG();

    // ── Act 03 · the report ──
    const rOp = mapRange(p, 0.68, 0.80, 0, 1);
    layers.report.style.opacity = String(rOp);
    reportDoc.style.transform = `translateY(${mapRange(p, 0.68, 0.86, 60, 0)}px)`;
    reportDoc.style.pointerEvents = rOp > 0.5 ? 'auto' : 'none';

    // stepper: mark completed + current step
    const cur = p < 0.32 ? 0 : p < 0.66 ? 1 : 2;
    stepDots.forEach((d, i) => { d.classList.toggle('is-on', i === cur); d.classList.toggle('is-done', i < cur); });
  }
  // persistent loop while the story is on-screen (continuous globe rotation +
  // grain), reading scroll progress each frame so scrubbing stays live.
  const progress = () => clamp01((window.scrollY - story.offsetTop) / Math.max(1, story.offsetHeight - window.innerHeight));
  let running = false, raf = null;
  function loop() {
    raf = null;
    if (!running) return;
    const time = performance.now();
    const p = progress();
    renderStory(p);
    raf = requestAnimationFrame(loop);
  }
  const kick = () => { if (!raf && running) raf = requestAnimationFrame(loop); };
  const storyIO = new IntersectionObserver((entries) => {
    entries.forEach(e => { running = e.isIntersecting; if (running) { kick(); } else if (raf) { cancelAnimationFrame(raf); raf = null; } });
  }, { rootMargin: '200px 0px' });
  storyIO.observe(story);
  window.addEventListener("resize", () => { if (running) renderStory(progress()); });

  // ── reveals + pipeline progress ──
  const io = new IntersectionObserver((entries) => {
    entries.forEach(e => { if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target); } });
  }, { threshold: 0.15 });
  el.querySelectorAll('.lw-reveal, .lw-pipe-step').forEach(n => io.observe(n));

  const pipe = el.querySelector('[data-pipe]');
  const pipeBar = el.querySelector('[data-pipe-bar]');
  const onPipe = () => {
    const r = pipe.getBoundingClientRect();
    const wh = window.innerHeight;
    if (r.top < wh && r.bottom > 0) {
      let p = clamp01((wh - r.top) / (wh + r.height));
      pipeBar.style.height = `${(p * p * (3 - 2 * p)) * 100}%`;
    }
  };
  window.addEventListener('scroll', onPipe, { passive: true });

  // kick once mounted
  el._onActivate = () => { running = true; kick(); onPipe(); renderAuth(); heroGlobe.start(); };

  el._destroy = () => {
    window.removeEventListener('scroll', onPipe);
    window.removeEventListener('loka:auth-changed', renderAuth);
    running = false; if (raf) cancelAnimationFrame(raf);
    io.disconnect(); storyIO.disconnect();
  };

  return el;
}
