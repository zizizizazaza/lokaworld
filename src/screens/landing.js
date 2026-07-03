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
const hash = i => { const x = Math.sin(i * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
const lerp = (a, b, t) => a + (b - a) * t;

// ── data-organism "tree" ──────────────────────────────────────────────
// A glowing particle sculpture (à la Kutsuwada / the reference data-trees):
// a recursive branch skeleton + roots, sampled into thousands of particles.
// Coordinates are normalized to a ~[-1,1] box around a base pivot at (0, 1)
// (bottom-center); the renderer maps them to canvas space. Each particle
// carries a growth order t0 (0 at roots → 1 at the highest tip) so the tree
// can grow from the ground up, and a palette index for additive glow.
const TREE_PALETTE = ['#8fe9c8', '#8fe9c8', '#6fb7ff', '#bfe4ff', '#ff7d6b', '#ffd27a']; // teal-dominant + blue/red/amber flecks
const TREE_PTS = [];
(function buildTree() {
  let maxLen = 0;
  // recursive branch: emit particles along a segment, then split
  function branch(x, y, ang, len, wid, depth, grown) {
    const steps = Math.max(6, Math.round(len * 46));
    const ex = x + Math.cos(ang) * len, ey = y + Math.sin(ang) * len;
    for (let s = 0; s < steps; s++) {
      const f = s / steps;
      const px = x + (ex - x) * f, py = y + (ey - y) * f;
      const spread = wid * (0.5 + f * 0.9) * (1 + (5 - depth) * 0.25);
      const n = 3 + Math.round(wid * 54);
      for (let k = 0; k < n; k++) {
        const jx = (hash(px * 91.7 + py * 13.3 + k * 7.1 + depth) - 0.5) * spread;
        const jy = (hash(px * 27.1 + py * 61.9 + k * 3.7 + depth) - 0.5) * spread;
        const pi = hash(px * 5 + k) > 0.9 ? (2 + Math.floor(hash(k * 9 + px) * 4)) : 0;
        TREE_PTS.push({ x: px + jx, y: py + jy, t0: grown + f * len, ci: Math.min(pi, TREE_PALETTE.length - 1), ph: hash(k * 3 + px) * 6.283, r: 0.6 + hash(px + k) * (depth > 3 ? 0.8 : 1.8) });
      }
    }
    maxLen = Math.max(maxLen, grown + len);
    if (depth <= 0) return;
    const kids = depth > 3 ? 2 : (hash(x * 3 + y) > 0.4 ? 3 : 2);
    for (let c = 0; c < kids; c++) {
      const spreadA = (0.5 + hash(depth * 7 + c + x) * 0.7);
      const da = (c - (kids - 1) / 2) * spreadA + (hash(x + y + c) - 0.5) * 0.3;
      branch(ex, ey, ang + da, len * (0.62 + hash(c + depth) * 0.16), wid * 0.62, depth - 1, grown + len);
    }
  }
  // roots — chaotic downward strands from the base
  function root(x, y, ang, len, depth, grown) {
    const steps = Math.round(len * 40);
    const ex = x + Math.cos(ang) * len, ey = y + Math.sin(ang) * len;
    for (let s = 0; s < steps; s++) {
      const f = s / steps, px = x + (ex - x) * f, py = y + (ey - y) * f;
      for (let k = 0; k < 3; k++) {
        const j = (hash(px * 31 + py * 17 + k) - 0.5) * 0.05 * (1 + f);
        TREE_PTS.push({ x: px + j, y: py + j * 0.5, t0: -0.15 * (1 - f), ci: 0, ph: hash(px + k) * 6.283, r: 0.5 + hash(px * 2 + k) });
      }
    }
    if (depth <= 0) return;
    for (let c = 0; c < 2; c++) root(ex, ey, ang + (c - 0.5) * 0.9 + (hash(x + c) - 0.5) * 0.5, len * 0.7, depth - 1, grown + len);
  }
  branch(0, 1, -Math.PI / 2, 0.42, 0.09, 6, 0);
  for (let r = 0; r < 5; r++) root(0, 1, Math.PI / 2 + (r - 2) * 0.45, 0.16, 3, 0);
  // normalize growth order 0..1 by max cumulative length
  for (const p of TREE_PTS) p.t0 = Math.max(0, p.t0) / maxLen;
})();

// dense flow-network map (SVG): continent scatter + nodes + curved routes
function buildMap() {
  let s = '';
  for (let i = 0; i < 260; i++) {
    const x = hash(i * 2) * 1000, y = hash(i * 3 + 1) * 1000;
    s += `<circle class="lw-mdot" cx="${x.toFixed(0)}" cy="${y.toFixed(0)}" r="${(0.6 + hash(i * 5) * 1.3).toFixed(1)}"/>`;
  }
  const nodes = [];
  for (let i = 0; i < 30; i++) nodes.push([120 + hash(i * 7) * 760, 120 + hash(i * 11) * 760]);
  nodes.forEach(([x, y]) => { s += `<circle class="lw-mnode" cx="${x.toFixed(0)}" cy="${y.toFixed(0)}" r="2.6"/>`; });
  for (let i = 0; i < 16; i++) {
    const a = nodes[Math.floor(hash(i * 13) * nodes.length)];
    const b = nodes[Math.floor(hash(i * 17 + 3) * nodes.length)];
    if (!a || !b || a === b) continue;
    const mx = (a[0] + b[0]) / 2 + (hash(i * 19) - 0.5) * 220;
    const my = (a[1] + b[1]) / 2 + (hash(i * 23) - 0.5) * 220;
    s += `<path class="lw-route" d="M ${a[0].toFixed(0)},${a[1].toFixed(0)} Q ${mx.toFixed(0)},${my.toFixed(0)} ${b[0].toFixed(0)},${b[1].toFixed(0)}"/>`;
  }
  return s;
}

// dense skyline (SVG): ~40 towers, each with a lit-window grid
function buildCity() {
  let s = '', x = 16; const W = 1200, ground = 690; let bi = 0;
  while (x < W) {
    const bw = 20 + Math.round(hash(x + 1) * 44);
    const bh = 130 + Math.round(hash(x * 3 + 2) * 500);
    const y = ground - bh;
    s += `<rect x="${x}" y="${y}" width="${bw}" height="${bh}"></rect>`;
    for (let cx = x + 4; cx < x + bw - 3; cx += 9) {
      for (let cy = y + 6; cy < ground - 6; cy += 15) {
        if (hash(cx * 7.3 + cy * 3.1 + bi) > 0.66) {
          s += `<rect class="lw-win" x="${cx.toFixed(0)}" y="${cy.toFixed(0)}" width="3" height="4"></rect>`;
        }
      }
    }
    x += bw + 5 + Math.round(hash(x * 5 + 3) * 9); bi++;
  }
  return s;
}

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
        <div class="lw-grain"></div>
        <div class="lw-layer" data-layer="globe"><canvas class="lw-globe-cv" data-globe></canvas><div class="lw-stagecue">ACT 01 · THE WORLD</div></div>

        <div class="lw-layer" data-layer="map">
          <div class="lw-mapgrid"></div>
          <div class="lw-maproutes"><svg viewBox="0 0 1000 1000" preserveAspectRatio="none">${buildMap()}</svg></div>
        </div>

        <div class="lw-layer" data-layer="city">
          <svg class="lw-citysvg" viewBox="0 0 1200 800" preserveAspectRatio="xMidYMid slice" xmlns="http://www.w3.org/2000/svg">
            <defs><pattern id="lwCGrid" width="60" height="60" patternUnits="userSpaceOnUse"><path d="M 60 0 L 0 0 0 60" fill="none" stroke="rgba(244,244,245,0.06)" stroke-width="0.5"></path></pattern></defs>
            <rect width="1200" height="800" fill="url(#lwCGrid)"></rect>
            <g stroke="rgba(244,244,245,0.22)" stroke-width="0.8" fill="none">${buildCity()}</g>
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
  const globeCv = el.querySelector('[data-globe]');
  const gctx = globeCv.getContext('2d');

  // pre-rendered soft-dot sprites (one per palette colour) for cheap additive glow
  const SPRITES = TREE_PALETTE.map(col => {
    const c = document.createElement('canvas'); c.width = c.height = 32;
    const x = c.getContext('2d');
    const g = x.createRadialGradient(16, 16, 0, 16, 16, 16);
    g.addColorStop(0, col); g.addColorStop(0.35, col.replace(')', '')); g.addColorStop(1, 'rgba(0,0,0,0)');
    // colour + alpha falloff via globalAlpha at draw time; sprite is just soft white-of-colour
    x.fillStyle = g; x.fillRect(0, 0, 32, 32);
    return c;
  });
  let treeStart = 0;
  let mx = 0, my = 0, tmx = 0, tmy = 0;

  function sizeGlobe() {
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    globeCv.width = Math.max(1, globeCv.clientWidth * dpr);
    globeCv.height = Math.max(1, globeCv.clientHeight * dpr);
  }
  // draws the glowing data-tree; `p` fades/zooms it out as ACT 01 ends
  function drawGlobe(p, time) {
    const w = globeCv.width, h = globeCv.height;
    gctx.globalCompositeOperation = 'source-over';
    gctx.clearRect(0, 0, w, h);
    if (p > 0.26) return;
    if (!treeStart) treeStart = time;
    const grow = clamp01((time - treeStart) / 2400);         // grow-in over 2.4s
    const growE = grow * grow * (3 - 2 * grow);
    // place base bottom-centre-ish; scale to viewport; zoom slightly as p rises
    tmx = lerp(tmx, mx, 0.05); tmy = lerp(tmy, my, 0.05);
    const scale = Math.min(w, h) * (0.62 + p * 0.5);
    const baseX = w * 0.5 + tmx * 26, baseY = h * 0.96;
    const sway = Math.sin(time * 0.0004) * 0.05 + tmx * 0.06;
    const cs = Math.cos(sway), sn = Math.sin(sway);
    gctx.globalCompositeOperation = 'lighter';
    for (const pt of TREE_PTS) {
      if (pt.t0 > growE + 0.02) continue;
      // local (x up-normalized): rotate around base by sway
      const lx = pt.x, ly = pt.y - 1;              // shift so base at origin
      const rx = lx * cs - ly * sn, ry = lx * sn + ly * cs;
      const sx = baseX + rx * scale, sy = baseY + ry * scale;
      const appear = clamp01((growE - pt.t0) * 6);
      const tw = 0.55 + 0.45 * Math.sin(time * 0.0022 + pt.ph);
      gctx.globalAlpha = appear * tw * 0.62;
      const s = pt.r * 4 + 1.3;
      gctx.drawImage(SPRITES[pt.ci], sx - s, sy - s, s * 2, s * 2);
    }
    gctx.globalAlpha = 1;
    gctx.globalCompositeOperation = 'source-over';
  }

  function renderStory(p) {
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
  const onMouse = (e) => { mx = (e.clientX / window.innerWidth - 0.5) * 2; my = (e.clientY / window.innerHeight - 0.5) * 2; };
  window.addEventListener('mousemove', onMouse, { passive: true });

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
  el._onActivate = () => { sizeGlobe(); running = true; kick(); onPipe(); renderAuth(); };

  el._destroy = () => {
    window.removeEventListener('scroll', onPipe);
    window.removeEventListener('loka:auth-changed', renderAuth);
    running = false; if (raf) cancelAnimationFrame(raf);
    io.disconnect(); storyIO.disconnect();
  };

  return el;
}
