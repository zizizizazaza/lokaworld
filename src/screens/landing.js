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

// ── real content ─────────────────────────────────────────────────────────
const USE_CASES = [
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

const AGENTS = [
  { id: 'AGENT_0942', tag: '[EXPAT_WORKER]', text: '"Signed at the new free-zone logistics hub. Wages +18% over my previous role, and they\'re still hiring hard. Non-oil labour demand is real on the ground."' },
  { id: 'AGENT_8811', tag: '[INSTITUTIONAL]', text: '"Holding our regional-HQ allocation until 100% foreign ownership is locked. Credible, irreversible reform beats any subsidy — then the capital follows."' },
  { id: 'AGENT_0034', tag: '[SME_OWNER]', text: '"Anchor contracts still route to incumbents. Without a local-content mandate, SME nodes never enter the supply chain. Benefit propagation: LOW."' },
];

const PIPELINE = [
  ['01 // INGESTION', 'Scenario Definition', 'A natural-language scenario — a policy change, shock or structural shift — is parsed by an LLM into structured entities, parameters and relationships.'],
  ['02 // INITIALIZATION', 'Agent Instantiation', 'Thousands of agents are sampled from real demographic and firm-level distributions, each carrying occupation, income band, balance sheet and behavioural profile.'],
  ['03 // EXECUTION', 'Temporal Simulation', 'Agents interact over the OASIS engine across many rounds, forming and revising expectations. Market dynamics emerge — no top-down hardcoded rules.'],
  ['04 // EXTRACTION', 'Quantitative Synthesis', 'Micro-behaviour is aggregated through input-output, CGE and Monte-Carlo (n=10,000) layers into macro-metrics with confidence intervals.'],
];

const clamp01 = v => Math.max(0, Math.min(v, 1));
const mapRange = (v, a, b, o1, o2) => { const t = clamp01((v - a) / (b - a)); return o1 + (o2 - o1) * t; };

// small SVG helpers reused across layers
const GLOBE_SVG = `
  <svg class="lw-globe-svg" viewBox="0 0 400 400" xmlns="http://www.w3.org/2000/svg">
    <defs><radialGradient id="lwGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="rgba(244,244,245,0.06)"></stop><stop offset="100%" stop-color="transparent"></stop>
    </radialGradient></defs>
    <circle cx="200" cy="200" r="150" fill="url(#lwGlow)"></circle>
    <g class="lw-ring-a">
      <ellipse cx="200" cy="200" rx="150" ry="45" fill="none" stroke="rgba(244,244,245,0.2)" stroke-width="0.5"></ellipse>
      <ellipse cx="200" cy="200" rx="150" ry="45" fill="none" stroke="rgba(244,244,245,0.08)" stroke-width="0.5" transform="rotate(60,200,200)"></ellipse>
      <ellipse cx="200" cy="200" rx="150" ry="45" fill="none" stroke="rgba(244,244,245,0.08)" stroke-width="0.5" transform="rotate(120,200,200)"></ellipse>
    </g>
    <g class="lw-ring-b">
      <ellipse cx="200" cy="200" rx="45" ry="150" fill="none" stroke="rgba(244,244,245,0.15)" stroke-width="0.5"></ellipse>
      <ellipse cx="200" cy="200" rx="45" ry="150" fill="none" stroke="rgba(244,244,245,0.06)" stroke-width="0.5" transform="rotate(60,200,200)"></ellipse>
    </g>
    <g class="lw-ring-c">
      <circle cx="200" cy="200" r="150" fill="none" stroke="rgba(244,244,245,0.25)" stroke-width="0.5"></circle>
      <circle cx="200" cy="200" r="110" fill="none" stroke="rgba(244,244,245,0.12)" stroke-width="0.5" stroke-dasharray="4 4"></circle>
      <circle cx="200" cy="200" r="70" fill="none" stroke="rgba(244,244,245,0.08)" stroke-width="0.5"></circle>
    </g>
    <g class="lw-node">
      <circle cx="200" cy="50" r="2"></circle><circle cx="200" cy="350" r="2"></circle>
      <circle cx="50" cy="200" r="2"></circle><circle cx="350" cy="200" r="2"></circle>
      <circle cx="125" cy="125" r="1.5" opacity="0.6"></circle><circle cx="275" cy="125" r="1.5" opacity="0.6"></circle>
      <circle cx="125" cy="275" r="1.5" opacity="0.6"></circle><circle cx="275" cy="275" r="1.5" opacity="0.6"></circle>
      <circle cx="200" cy="200" r="2.5"></circle>
    </g>
  </svg>`;

const CITY_RECTS = [[80,400,50,400],[150,350,40,450],[210,280,70,520],[300,320,35,480],[360,200,90,600],[470,260,60,540],[550,180,80,620],[650,300,55,500],[720,220,75,580],[820,350,45,450],[890,280,65,520],[980,240,50,560],[1050,380,80,420],[1150,310,40,490]]
  .map(([x, y, w, h]) => `<rect x="${x}" y="${y}" width="${w}" height="${h}"></rect>`).join('');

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
        <button class="lw-btn" data-act="start">Start Simulation</button>
        <button class="lw-nav-link lw-signin" data-act="signin"></button>
      </div>
    </nav>

    <section class="lw-hero">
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
    </section>

    <section class="lw-story" data-story>
      <div class="lw-sticky">
        <div class="lw-layer" data-layer="globe">${GLOBE_SVG}<div class="lw-stagecue">ACT 01 · THE WORLD</div></div>

        <div class="lw-layer" data-layer="map">
          <div class="lw-mapgrid"></div>
          <div class="lw-maproutes"><svg viewBox="0 0 1000 1000" preserveAspectRatio="none">
            <path class="lw-route" d="M 200,800 Q 400,300 800,200"></path>
            <path class="lw-route" d="M 300,900 Q 600,600 900,400"></path>
            <path class="lw-route" d="M 100,500 Q 500,400 700,800"></path>
          </svg></div>
        </div>

        <div class="lw-layer" data-layer="city">
          <svg class="lw-citysvg" viewBox="0 0 1200 800" preserveAspectRatio="xMidYMid slice" xmlns="http://www.w3.org/2000/svg">
            <defs><pattern id="lwCGrid" width="60" height="60" patternUnits="userSpaceOnUse"><path d="M 60 0 L 0 0 0 60" fill="none" stroke="rgba(244,244,245,0.06)" stroke-width="0.5"></path></pattern></defs>
            <rect width="1200" height="800" fill="url(#lwCGrid)"></rect>
            <g stroke="rgba(244,244,245,0.25)" stroke-width="0.8" fill="none">${CITY_RECTS}</g>
            <line x1="0" y1="680" x2="1200" y2="680" stroke="rgba(244,244,245,0.3)" stroke-width="1"></line>
            <line x1="0" y1="700" x2="1200" y2="700" stroke="rgba(244,244,245,0.15)" stroke-width="0.5"></line>
          </svg>
          <div class="lw-anno lw-anno-1"><span>[FREE_ZONE_04]</span><span>FLOW +18%</span></div>
          <div class="lw-anno lw-anno-2"><span>POP_DENS: HIGH</span></div>
          <div class="lw-anno lw-anno-3"><span>ZONE_ALPHA · NON-OIL</span></div>
        </div>

        <div class="lw-layer" data-layer="agents">
          <div class="lw-agents-wrap">
            ${AGENTS.map((a, i) => `<div class="lw-agent lw-ac-${i + 1}"><div class="lw-agent-head"><span>${a.id}</span><span>${a.tag}</span></div>${a.text}</div>`).join('')}
          </div>
        </div>

        <div class="lw-layer" data-layer="kpis">
          <div class="lw-kpi-row"><span class="lw-kpi-num" data-kpi-gdp>0.0</span><span class="lw-kpi-lbl">pp Non-oil GDP</span></div>
          <div class="lw-kpi-row"><span class="lw-kpi-num" data-kpi-jobs>0</span><span class="lw-kpi-lbl">k Net jobs</span></div>
        </div>

        <div class="lw-layer" data-layer="report">
          <div class="lw-paper">
            <div class="lw-paper-head">
              <div class="lw-paper-meta"><span>LOKA_SIM_REPORT</span><span>HORIZON: 5Y</span></div>
              <h2 class="lw-paper-title">Economic Diversification of a Gulf Petro-Economy</h2>
            </div>
            <div class="lw-paper-body">
              <p>Simulating 2,000 demographically-grounded agents — workers, firms, sovereign allocators and regulators — across a $20B five-year non-oil program, aggregated through input-output, CGE and Monte-Carlo layers.</p>
              <br>
              <p>Baseline lifts the non-oil share of GDP by 6.8pp, creates ~140,000 net private-sector jobs and attracts $4.2B in incremental annual FDI. The decisive constraint is skilled labour, not capital.</p>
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
  const routes = el.querySelectorAll('.lw-route');
  const annos = el.querySelectorAll('.lw-anno');
  const agentCards = el.querySelectorAll('.lw-agent');
  const kpiGDP = el.querySelector('[data-kpi-gdp]');
  const kpiJobs = el.querySelector('[data-kpi-jobs]');
  const reportDoc = el.querySelector('.lw-paper');
  let raf = null;

  function renderStory() {
    raf = null;
    const top = story.offsetTop;
    const range = story.offsetHeight - window.innerHeight;
    const p = clamp01((window.scrollY - top) / Math.max(1, range));

    layers.globe.style.transform = `scale(${mapRange(p, 0, 0.25, 1, 3.5)})`;
    layers.globe.style.opacity = String(mapRange(p, 0.15, 0.25, 1, 0));

    layers.map.style.opacity = String(mapRange(p, 0.15, 0.25, 0, 1) * mapRange(p, 0.35, 0.45, 1, 0));
    layers.map.style.transform = `scale(${mapRange(p, 0.15, 0.45, 0.8, 1.2)})`;
    const dash = mapRange(p, 0.2, 0.35, 1000, 0);
    routes.forEach(r => { r.style.strokeDashoffset = String(dash); });

    layers.city.style.opacity = String(mapRange(p, 0.35, 0.45, 0, 1) * mapRange(p, 0.85, 0.95, 1, 0));
    layers.city.style.transform = `scale(${mapRange(p, 0.35, 0.9, 1.2, 1)})`;
    annos.forEach((a, i) => {
      const on = p > 0.4 + i * 0.05;
      a.style.opacity = on ? '1' : '0';
      a.style.transform = on ? 'translateY(0)' : 'translateY(10px)';
    });

    layers.agents.style.opacity = String(mapRange(p, 0.5, 0.55, 0, 1) * mapRange(p, 0.7, 0.75, 1, 0));
    agentCards.forEach((c, i) => { c.style.transform = `translateY(${mapRange(p, 0.5 + i * 0.02, 0.65, 50, 0)}px)`; });

    layers.kpis.style.opacity = String(mapRange(p, 0.7, 0.75, 0, 1) * mapRange(p, 0.85, 0.9, 1, 0));
    layers.kpis.style.transform = `scale(${mapRange(p, 0.7, 0.9, 0.9, 1.1)})`;
    if (p > 0.68 && p < 0.92) {
      kpiGDP.textContent = `+${mapRange(p, 0.7, 0.8, 0, 6.8).toFixed(1)}`;
      kpiJobs.textContent = String(Math.floor(mapRange(p, 0.72, 0.82, 0, 140)));
    }

    const rOp = mapRange(p, 0.85, 0.95, 0, 1);
    layers.report.style.opacity = String(rOp);
    reportDoc.style.transform = `translateY(${mapRange(p, 0.85, 1, 100, 0)}px)`;
    reportDoc.style.pointerEvents = rOp > 0.5 ? 'auto' : 'none';
  }
  const onScroll = () => { if (!raf) raf = requestAnimationFrame(renderStory); };
  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll);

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
  el._onActivate = () => { requestAnimationFrame(renderStory); onPipe(); renderAuth(); };
  requestAnimationFrame(renderStory);

  el._destroy = () => {
    window.removeEventListener('scroll', onScroll);
    window.removeEventListener('resize', onScroll);
    window.removeEventListener('scroll', onPipe);
    window.removeEventListener('loka:auth-changed', renderAuth);
    io.disconnect();
  };

  return el;
}
