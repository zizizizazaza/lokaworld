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
import { getDemoForIndex } from '../data/use_case_demos.js';
import { mountDotGlobe } from '../components/dot-globe.js';

// ── real content ─────────────────────────────────────────────────────────
const USE_CASES = [
  { i: 6, title: 'Digital Assets & Fintech', scenario: 'HK Stablecoins Ordinance + Cyberport hub', output: '8–12 issuers · +15–25% fintech jobs', img: '/case-media/case-6-place.jpg' },
  { i: 7, title: 'Sovereign Tech & AI', scenario: "An emirate's $25B AI buildout", output: '18.4GW · digital economy 11.7→18%', img: '/case-media/case-7-place.jpg' },
  { i: 8, title: 'Payments & Remittances', scenario: "Honduras's $9B remittances, 6%→<1% fees", output: '$450–540M/yr retained by households', img: '/case-media/case-8-place.jpg' },
  { i: 0, title: 'Gulf Diversification', scenario: '$20B non-oil program', output: '+6.8pp GDP · 140K jobs', img: 'https://images.unsplash.com/photo-1512453979798-5ea266f8880c?q=80&w=1600&auto=format&fit=crop' },
  { i: 1, title: 'Water & Sanitation', scenario: 'Access for 2M people', output: '3.6× 10-year return', img: 'https://images.unsplash.com/photo-1509391366360-2e959784a276?q=80&w=1600&auto=format&fit=crop' },
  { i: 2, title: 'Cultural Exposition', scenario: 'Year-long world expo', output: '+1.9% GDP · net-new visitors', img: 'https://images.unsplash.com/photo-1470004914212-05527e49370b?q=80&w=1600&auto=format&fit=crop' },
  { i: 3, title: "Women's Microfinance", scenario: '100K women entrepreneurs', output: '+34% household income', img: 'https://images.unsplash.com/photo-1488521787991-ed7bbaae773c?q=80&w=1600&auto=format&fit=crop' },
  { i: 4, title: 'Skilled-Residency Visa', scenario: '10-year skilled visa', output: '+85K inflow/yr · unlocks FDI', img: 'https://images.unsplash.com/photo-1512453979798-5ea266f8880c?q=80&w=1600&auto=format&fit=crop' },
  { i: 5, title: 'Coastal Adaptation', scenario: '$3B climate infrastructure', output: '$11B losses avoided by 2040', img: 'https://images.unsplash.com/photo-1502920917128-1aa500764cbd?q=80&w=1600&auto=format&fit=crop' },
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

// Event organizers, sports federations, governments and concert promoters —
// the kinds of authorities whose decisions Loka can simulate the impact of.
// Ported from the dev-branch landing ticker (icons are inline stroke SVGs).
const TICKER_ICONS = {
  FIFA:                    `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="12" cy="12" r="9"/><path d="M12 3v18M3 12h18M6 6l12 12M18 6L6 18"/></svg>`,
  'Formula 1':             `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M3 17h7l4-4h7M3 17l3-3h6"/><circle cx="6" cy="19" r="1.4" fill="currentColor"/><circle cx="18" cy="19" r="1.4" fill="currentColor"/></svg>`,
  IOC:                     `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="6" cy="10" r="3"/><circle cx="12" cy="10" r="3"/><circle cx="18" cy="10" r="3"/><circle cx="9" cy="15" r="3"/><circle cx="15" cy="15" r="3"/></svg>`,
  UEFA:                    `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="12" cy="12" r="9"/><path d="M5 8l7 4 7-4M5 16l7-4 7 4"/></svg>`,
  NBA:                     `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="12" cy="12" r="9"/><path d="M3 12c3 0 6 3 9 3s6-3 9-3M12 3c0 3 3 6 3 9s-3 6-3 9M12 3c0 3-3 6-3 9s3 6 3 9"/></svg>`,
  'Live Nation':           `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M9 18V6l11 6-11 6z"/><path d="M4 5v14"/></svg>`,
  AEG:                     `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M4 19L12 4l8 15"/><path d="M7 14h10"/></svg>`,
  Ticketmaster:            `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M3 8a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v2a2 2 0 0 0 0 4v2a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-2a2 2 0 0 0 0-4V8z"/><path d="M11 7v10"/></svg>`,
  'Red Bull':              `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M5 13c0-4 3-7 7-7s7 3 7 7-3 6-7 6-7-2-7-6z"/><path d="M9 11l3 5 3-5"/></svg>`,
  'Singapore Tourism Board': `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M4 20c2-6 6-9 8-9s6 3 8 9"/><circle cx="12" cy="6" r="2.5"/><path d="M4 20h16"/></svg>`,
  'Monetary Authority of Singapore': `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M3 10l9-6 9 6"/><path d="M5 10v9M19 10v9M9 10v9M15 10v9M3 19h18"/></svg>`,
  'Marina Bay Sands':      `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M5 18V8M12 18V6M19 18V8"/><path d="M3 18h18"/><path d="M3 8c4-1 14-1 18 0"/></svg>`,
  Coachella:               `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M3 19l9-14 9 14"/><path d="M7 19v-4M17 19v-4"/></svg>`,
  Glastonbury:             `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M4 20l8-12 8 12"/><path d="M9 20v-5h6v5"/></svg>`,
  'Universal Music':       `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="12" cy="12" r="9"/><path d="M9 8v6a2 2 0 0 0 4 0V8M13 8v6a2 2 0 0 0 4 0V8"/></svg>`,
  'NFL':                   `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6"><ellipse cx="12" cy="12" rx="9" ry="5" transform="rotate(-20 12 12)"/><path d="M9 11l6 2M10 9l4 6"/></svg>`,
  'Olympic Games':         `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M5 7l7-4 7 4-7 4-7-4z"/><path d="M5 7v6l7 4 7-4V7"/></svg>`,
  'World Expo':            `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="12" cy="12" r="9"/><path d="M3 12c3-3 15-3 18 0M3 12c3 3 15 3 18 0M12 3v18"/></svg>`,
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
        <button class="lw-nav-link" data-act="benchmark">Benchmark</button>
        <button class="lw-nav-link" data-scroll="research">Research</button>
        <button class="lw-btn" data-act="start">Start Simulation</button>
        <button class="lw-nav-link lw-signin" data-act="signin"></button>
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
      <div class="lw-ticker" aria-hidden="true"><div class="lw-ticker__track" data-ticker></div></div>
    </section>

    <section class="lw-story" data-story>
      <div class="lw-sticky">
        <div class="lw-grain"></div>
        <canvas class="lw-globe-cv" data-globe></canvas>
        <div class="lw-vignette"></div>

        <nav class="lw-steps" data-steps>
          ${['The question', 'Run the model', 'The report'].map((t, i) => `<div class="lw-step-dot"><i></i><span>0${i + 1}</span>${t}</div>`).join('')}
        </nav>

        <!-- 01 · The question -->
        <div class="lw-layer lw-act" data-layer="q">
          <div class="lw-act-inner">
            <div class="lw-act-kicker">National strategy · the decision</div>
            <h2 class="lw-act-q">A Gulf economy stakes <em>$20B</em><br>on life after oil.</h2>
            <p class="lw-act-sub">Diversify the economy, or stay hostage to the barrel? In reality a bet this size runs once. Here, it runs first.</p>
          </div>
        </div>

        <!-- 02 · Run the model -->
        <div class="lw-layer lw-act" data-layer="run">
          <div class="lw-run">
            <div class="lw-run-head">
              <span class="lw-run-live">SIMULATING</span>
              <span class="lw-mono lw-muted">2,000 agents · 60 rounds · input-output × CGE × Monte-Carlo</span>
            </div>
            <div class="lw-run-kpis">
              <div class="lw-run-kpi"><span class="lw-kpi-num" data-kpi-gdp>0.0</span><span class="lw-kpi-lbl">pp · non-oil GDP share</span></div>
              <div class="lw-run-kpi"><span class="lw-kpi-num" data-kpi-jobs>0</span><span class="lw-kpi-lbl">k · net private jobs</span></div>
              <div class="lw-run-kpi"><span class="lw-kpi-num" data-kpi-fdi>0.0</span><span class="lw-kpi-lbl">$B · annual FDI</span></div>
            </div>
            <div class="lw-run-feed">
              ${[['@freezone_jobs', 'New logistics hub is hiring hard — pay ~18% above my last role.'], ['@institutional', 'Holding our HQ decision until 100% foreign ownership is locked.'], ['@sme_voice', 'Anchor contracts still go to the big players — the benefit isn\'t reaching SMEs.']].map(([h, t], i) => `<div class="lw-feed-line lw-fl-${i + 1}"><span>${h}</span>${t}</div>`).join('')}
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
              <div class="lw-uc-thumb"><img src="${c.img}" alt="" loading="lazy" onerror="this.style.display='none'"></div>
              <div>
                <h3 class="lw-uc-title">${c.title}</h3>
                <div class="lw-uc-row" style="margin:1.4rem 0 0.5rem"><span>SCENARIO</span><span class="lw-uc-val">${c.scenario}</span></div>
                <div class="lw-uc-row"><span>OUTPUT</span><span class="lw-uc-val">${c.output}</span></div>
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
  const feedLines = el.querySelectorAll('.lw-feed-line');
  const kpiGDP = el.querySelector('[data-kpi-gdp]');
  const kpiJobs = el.querySelector('[data-kpi-jobs]');
  const kpiFDI = el.querySelector('[data-kpi-fdi]');
  const reportDoc = el.querySelector('.lw-paper');
  const globeCv = el.querySelector('[data-globe]');
  const gctx = globeCv.getContext('2d');

  // hero dot-globe (2D ring point-cloud earth): slow horizontal spin +
  // per-ring twinkle. Charcoal gray on the light hero; auto-starts via RO.
  const heroGlobe = mountDotGlobe(el.querySelector('[data-hero-globe]'), { color: '#141519' });

  function sizeGlobe() {
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    globeCv.width = Math.max(1, globeCv.clientWidth * dpr);
    globeCv.height = Math.max(1, globeCv.clientHeight * dpr);
  }
  function drawGlobe(p, time) {
    const w = globeCv.width, h = globeCv.height;
    gctx.clearRect(0, 0, w, h);
    if (p > 0.72) return;
    // fade out into the report act; brighten + grow as the model "runs"
    const fade = mapRange(p, 0.6, 0.72, 1, 0);
    const cx = w / 2, cy = h / 2;
    const R = Math.min(w, h) * 0.32 * mapRange(p, 0, 0.6, 1, 1.5);
    const rot = time * 0.00006, tilt = 0.42;
    const cr = Math.cos(rot), sr = Math.sin(rot), ct = Math.cos(tilt), st = Math.sin(tilt);
    for (const pt of GLOBE_PTS) {
      const X = pt.x * cr + pt.z * sr;
      const Z = -pt.x * sr + pt.z * cr;
      const Y2 = pt.y * ct - Z * st, Z2 = pt.y * st + Z * ct;
      const depth = (Z2 + 1) / 2;
      const sx = cx + X * R, sy = cy - Y2 * R;
      const tw = 0.6 + 0.4 * Math.sin(time * 0.002 + pt.ph);
      gctx.fillStyle = `rgba(244,244,245,${((0.09 + 0.66 * depth) * tw * fade).toFixed(3)})`;
      const s = (pt.hub ? 1.9 : 0.85) * (0.5 + depth);
      gctx.fillRect(sx - s, sy - 0.6, s * 2.8, 1.2);
      if (pt.hub && depth > 0.55) { gctx.fillStyle = `rgba(244,244,245,${(0.5 * tw * fade).toFixed(3)})`; gctx.fillRect(sx - 1, sy - 1, 2, 2); }
    }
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
    // counters climb to the report's headline figures as the model runs
    const rp = clamp01(mapRange(p, 0.38, 0.58, 0, 1));
    kpiGDP.textContent = `+${(rp * 6.8).toFixed(1)}`;
    kpiJobs.textContent = String(Math.round(rp * 140));
    kpiFDI.textContent = `+${(rp * 4.2).toFixed(1)}`;
    feedLines.forEach((f, i) => f.classList.toggle('is-in', p > 0.42 + i * 0.045));

    // ── Act 03 · the report ──
    const rOp = mapRange(p, 0.68, 0.80, 0, 1);
    layers.report.style.opacity = String(rOp);
    reportDoc.style.transform = `translateY(${mapRange(p, 0.68, 0.86, 60, 0)}px)`;
    reportDoc.style.pointerEvents = rOp > 0.5 ? 'auto' : 'none';

    // 3-dot progress: highlight the current act
    const cur = p < 0.32 ? 0 : p < 0.66 ? 1 : 2;
    stepDots.forEach((d, i) => d.classList.toggle('is-on', i === cur));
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
    drawGlobe(p, time);
    raf = requestAnimationFrame(loop);
  }
  const kick = () => { if (!raf && running) raf = requestAnimationFrame(loop); };
  const storyIO = new IntersectionObserver((entries) => {
    entries.forEach(e => { running = e.isIntersecting; if (running) { sizeGlobe(); kick(); } else if (raf) { cancelAnimationFrame(raf); raf = null; } });
  }, { rootMargin: '200px 0px' });
  storyIO.observe(story);
  window.addEventListener('resize', () => { sizeGlobe(); if (running) renderStory(progress()); });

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
  el._onActivate = () => { sizeGlobe(); running = true; kick(); onPipe(); renderAuth(); heroGlobe.start(); };

  el._destroy = () => {
    window.removeEventListener('scroll', onPipe);
    window.removeEventListener('loka:auth-changed', renderAuth);
    running = false; if (raf) cancelAnimationFrame(raf);
    io.disconnect(); storyIO.disconnect();
  };

  return el;
}
