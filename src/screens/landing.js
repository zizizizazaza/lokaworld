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
import { BENCHMARK_SUMMARY } from '../data/benchmark.js';

// ── real content ─────────────────────────────────────────────────────────
// Every card is a FORWARD-LOOKING simulation, not a backtest. The overlay tag
// carries the case's DOMAIN (distinct per card, so it's information not a
// repeated decoration); the single meta chip states the forward-projection
// horizon. `horizon` mirrors use_case_demos.js timeHorizon.
const USE_CASES = [
  { i: 6, type: 'Predict a real event', title: 'Digital Assets & Fintech', scenario: 'HK Stablecoins Ordinance + Cyberport hub', output: '8–12 issuers · +15–25% fintech jobs', horizon: '3 years', img: '/case-media/case-6-place.jpg' },
  { i: 7, type: 'Explore a what-if', title: 'Sovereign Tech & AI', scenario: "An emirate's $25B AI buildout", output: '18.4GW · digital economy 11.7→18%', horizon: '7 years', img: '/case-media/case-7-place.jpg' },
  { i: 8, type: 'Simulate a policy', title: 'Payments & Remittances', scenario: "Honduras's $9B remittances, 6%→<1% fees", output: '$450–540M/yr retained by households', horizon: '3 years', img: '/case-media/case-8-place.jpg' },
  { i: 9, type: 'Stress-test a shock', title: 'The White-Collar Shock', scenario: 'AI automates 30% of white-collar work; US·CN·SG·UAE', output: '2.2–5.0% GDP growth gap, driven by policy', horizon: '5 years', img: '/case-media/case-9-place.jpg' },
  { i: 10, type: 'Compare options', title: 'Cushioning the Fallout', scenario: 'Retraining · AI-dividend · wage insurance · reallocation', output: '$18–28K fiscal cost per job protected', horizon: '10 years', img: '/case-media/case-10-place.jpg' },
  { i: 0, type: 'Simulate a policy', title: 'Gulf Diversification', scenario: '$20B non-oil program', output: '+6.8pp GDP · 140K jobs', horizon: '5 years', img: '/case-media/case-0-place.jpg' },
  { i: 1, type: 'Simulate a policy', title: 'Water & Sanitation', scenario: 'Access for 2M people', output: '3.6× 10-year return', horizon: '10 years', img: '/case-media/case-1-place.jpg' },
  { i: 2, type: 'Predict a real event', title: 'Cultural Exposition', scenario: 'Year-long world expo', output: '+1.9% GDP · net-new visitors', horizon: '12 months', img: 'https://images.unsplash.com/photo-1470004914212-05527e49370b?q=80&w=1600&auto=format&fit=crop' },
  { i: 3, type: 'Simulate a policy', title: "Women's Microfinance", scenario: '100K women entrepreneurs', output: '+34% household income', horizon: '5 years', img: '/case-media/case-3-place.jpg' },
  { i: 4, type: 'Simulate a policy', title: 'Skilled-Residency Visa', scenario: '10-year skilled visa', output: '+85K inflow/yr · unlocks FDI', horizon: '5 years', img: 'https://images.unsplash.com/photo-1512453979798-5ea266f8880c?q=80&w=1600&auto=format&fit=crop' },
  { i: 5, type: 'Stress-test a shock', title: 'Coastal Adaptation', scenario: '$3B climate infrastructure', output: '$11B losses avoided by 2040', horizon: '15 years', img: '/case-media/case-5-place.jpg' },
];

const PAPERS = [
  { date: 'OSDI ’16', pill: 'Published', featured: true, title: 'NOPaxos: Replacing Consensus with Network Ordering', abstract: 'Co-designs state-machine replication with the datacenter network — an Ordered Unreliable Multicast primitive lets the network order requests, reaching strong consistency without replica coordination.', url: 'https://www.comp.nus.edu.sg/~lijl/papers/nopaxos-osdi16.pdf' },
  { date: 'SIGCOMM ’23', pill: 'Published', featured: true, title: 'NeoBFT: Authenticated In-Network Ordering', abstract: 'An authenticated ordered multicast primitive on programmable switches gives transferable authentication and non-equivocation, so correct replicas deliver in the same order even under Byzantine faults.', url: 'https://dl.acm.org/doi/pdf/10.1145/3603269.3604874' },
  { date: 'USENIX ATC ’25', pill: 'Published', title: 'Resource Multiplexing in Tuning & Serving LLMs', abstract: 'LLMStation spatially and temporally multiplexes concurrent fine-tuning and inference, delivering 1.38×–14.77× the throughput of prior systems while holding inference latency SLOs.', url: 'https://www.usenix.org/system/files/atc25-he-yongjun.pdf' },
  { date: 'arXiv', pill: 'Preprint', title: 'Chrono: A P2P Network with Verifiable Causality', abstract: 'The Decaying Onion Bloom Clock scales independently of network size; incrementally verifiable computation proves each clock’s construction — verifiable causal ordering in a permissionless network.', url: 'https://arxiv.org/pdf/2310.08373' },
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
        <h1 class="lw-display">Simulate the<br>Economy.</h1>
        <p class="lw-hero-desc">Run thousands of autonomous agents to see how a policy, tariff, or shock plays out — before you commit. Predicted before. Proven after.</p>
        <div class="lw-hero-ctas">
          <button class="lw-btn" data-act="start">Start Simulation</button>
          <button class="lw-btn lw-btn--ghost" data-act="benchmark">See the benchmark <span aria-hidden="true">→</span></button>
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

    <section class="lw-story lw-story--split" data-story>
      <div class="lw-sticky">
        <div class="lw-split lw-container">

          <!-- LEFT · heading + steps with a horizontal progress divider each -->
          <div class="lw-split-left">
            <div class="lw-split-head">
              <h2 class="lw-split-title lw-display">Test any decision<br>before you make it.</h2>
              <p class="lw-split-lead">From the first question to a decision-ready report — no consultants, no months of waiting.</p>
            </div>
            <div class="lw-vsteps">
              ${[
                ['Ask the question', 'Frame any decision as a question — a real event, a what-if, a policy, or a shock.'],
                ['Build the knowledge graph', 'The question becomes a knowledge graph — the institutions it touches, and the individual agents inside each.'],
                ['Run the model', 'Thousands of autonomous agents simulate the economy across a live knowledge graph.'],
                ['Get the report', 'A quantified forecast with confidence bands — ready to act on.'],
              ].map(([t, d], i) => `<div class="lw-vstep" data-vstep="${i}"><span class="lw-vbar"><span class="lw-vbar-fill"></span></span><div class="lw-vstep-row"><h3>${t}</h3><span class="lw-vstep-num">0${i + 1}</span></div><p class="lw-vstep-desc">${d}</p></div>`).join('')}
            </div>
          </div>

          <!-- RIGHT · dark stage, visuals crossfade with the active step -->
          <div class="lw-split-right">
            <div class="lw-stage">

              <!-- visual 0 · the question -->
              <div class="lw-visual" data-visual="0">
                <div class="lw-ask">
                  <div class="lw-ask-field">
                    <span class="lw-ask-q">If a Gulf economy stakes <em>$20B</em> on life after oil, does diversification actually work?</span>
                    <span class="lw-ask-caret"></span>
                    <button class="lw-ask-send" aria-label="Run simulation"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14M13 6l6 6-6 6"/></svg></button>
                  </div>
                </div>
                <div class="lw-qchips">
                  ${[
                    ['Predict a real event', '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="12" cy="12" r="8.2"/><circle cx="12" cy="12" r="3.2"/><circle cx="12" cy="12" r="0.5" fill="currentColor"/></svg>'],
                    ['Explore a what-if', '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><path d="M12 4v5"/><path d="M12 9c0 3.2-4.5 4-4.5 8"/><path d="M12 9c0 3.2 4.5 4 4.5 8"/></svg>'],
                    ['Simulate a policy', '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><rect x="6" y="4" width="12" height="16" rx="1.6"/><path d="M9 9h6M9 12.5h6M9 16h4"/></svg>'],
                    ['Stress-test a shock', '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><path d="M13 3 5 13h6l-1 8 8-11h-6z"/></svg>'],
                    ['Compare options', '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><path d="M7 20v-9M12 20V4M17 20v-6"/></svg>'],
                  ].map(([t, ic]) => `<span class="lw-qchip"><span class="lw-qchip-ic">${ic}</span>${t}</span>`).join('')}
                </div>
              </div>

              <!-- visual 1 · decompose the task: institutions → scrolling agent profiles -->
              <div class="lw-visual" data-visual="1">
                <div class="lw-decomp">
                  <div class="lw-decomp-kicker">One question → 7 institutions → 2,000 agents</div>
                  <div class="lw-decomp-config">${['4-week horizon', '12 rounds', 'hourly ticks'].map(t => `<span>${t}</span>`).join('')}</div>
                  <div class="lw-decomp-groups">
                    ${[
                      ['Ministry of Finance', 386, '#2547f4', '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M3 21h18M5 21V10m4.5 11V10m5 11V10M19 21V10M3 10l9-6 9 6z"/></svg>'],
                      ['Central Bank', 208, '#0e9f6e', '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="8.5"/><path d="M12 7v10M9 9.5c0-1.4 1.3-2 3-2s3 .8 3 2-1.5 1.8-3 2.2-3 .9-3 2.3 1.3 2 3 2 3-.7 3-2"/></svg>'],
                      ['Ministry of Economy', 332, '#d97706', '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="3" width="14" height="18" rx="1.3"/><path d="M9 7h2M13 7h2M9 11h2M13 11h2M9 15h2M13 15h2"/></svg>'],
                      ['Sovereign Fund', 176, '#7c3aed', '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/></svg>'],
                      ['Tourism Authority', 274, '#0891b2', '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12 21s7-5.7 7-11a7 7 0 1 0-14 0c0 5.3 7 11 7 11z"/><circle cx="12" cy="10" r="2.5"/></svg>'],
                      ['Ministry of Trade', 308, '#db2777', '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8h13l-3-3M20 16H7l3 3"/></svg>'],
                      ['Ministry of Labour', 316, '#4f46e5', '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><circle cx="9" cy="8" r="3"/><path d="M3.5 20c0-3 2.5-5 5.5-5s5.5 2 5.5 5"/><path d="M16 5.5a3 3 0 0 1 0 6M20.5 20c0-2.6-1.4-4.3-3.5-4.8"/></svg>'],
                    ].map(([n, c, col, ic]) => `<div class="lw-decomp-group"><span class="lw-decomp-gic" style="background:color-mix(in srgb, ${col} 14%, transparent);color:${col}">${ic}</span><h5>${n}</h5><span class="lw-decomp-gcount">${c} agents</span></div>`).join('')}
                  </div>
                  <div class="lw-decomp-agents">
                    ${(() => {
                      const people = [
                        ['Fatima', 'Fatima Al-Sayed', 'Policy Analyst', 'Finance', '#2547f4'],
                        ['Omar', 'Omar Hassan', 'Budget Director', 'Finance', '#2547f4'],
                        ['Layla', 'Layla Ahmadi', 'Trade Economist', 'Trade', '#db2777'],
                        ['Yusuf', 'Yusuf Rahman', 'Rates Advisor', 'Central Bank', '#0e9f6e'],
                        ['Noor', 'Noor Khalid', 'Investment Officer', 'Sov. Fund', '#7c3aed'],
                        ['Sami', 'Sami Mansour', 'Tourism Strategist', 'Tourism', '#0891b2'],
                        ['Huda', 'Huda Aziz', 'Labour Economist', 'Labour', '#4f46e5'],
                        ['Tariq', 'Tariq Farouk', 'Fiscal Planner', 'Finance', '#2547f4'],
                        ['Mariam', 'Mariam Rashid', 'FDI Specialist', 'Economy', '#d97706'],
                        ['Khalid', 'Khalid Zayed', 'Sector Lead', 'Economy', '#d97706'],
                        ['Aisha', 'Aisha Nazari', 'Data Scientist', 'Economy', '#d97706'],
                        ['Rami', 'Rami Suleiman', 'Trade Negotiator', 'Trade', '#db2777'],
                        ['Salma', 'Salma Idris', 'Monetary Analyst', 'Central Bank', '#0e9f6e'],
                        ['Faisal', 'Faisal Otaibi', 'Planning Officer', 'Sov. Fund', '#7c3aed'],
                        ['Dana', 'Dana Habib', 'Market Researcher', 'Tourism', '#0891b2'],
                      ];
                      const card = ([seed, n, r, inst, col]) => `<div class="lw-agent"><img class="lw-agent-av" style="box-shadow:0 0 0 2px ${col}" src="https://api.dicebear.com/7.x/notionists/svg?seed=${seed}&backgroundColor=eef1fb" alt="" loading="lazy"><div class="lw-agent-txt"><b>${n}</b><span>${r} · <i style="color:${col}">${inst}</i></span></div></div>`;
                      return [['a', 0], ['b', 5], ['c', 10]].map(([row, s]) => {
                        const seq = [...people.slice(s), ...people.slice(0, s)];
                        const cards = seq.map(card).join('');
                        return `<div class="lw-decomp-marq"><div class="lw-decomp-track lw-decomp-track--${row}">${cards}${cards}</div></div>`;
                      }).join('');
                    })()}
                  </div>
                </div>
              </div>

              <!-- visual 2 · run the model -->
              <div class="lw-visual" data-visual="2">
                <div class="lw-kg-host" data-kg-host aria-hidden="true"></div>
                <div class="lw-run-panel">
                  <div class="lw-run-stat"><b data-kg-nodes>0</b><span>entities mapped</span></div>
                  <div class="lw-run-stat"><b data-kg-edges>0</b><span>relationships</span></div>
                  <div class="lw-run-stat"><b>2,000</b><span>autonomous agents</span></div>
                </div>
              </div>

              <!-- visual 3 · the report -->
              <div class="lw-visual" data-visual="3">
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
                </div>
              </div>

            </div>
          </div>

        </div>
      </div>
    </section>

    <section class="lw-compare-sec" data-sec="compare">
      <div class="lw-container">
        <div class="lw-compare-head lw-reveal">
          <span class="lw-mono lw-muted">The comparison</span>
          <h2 class="lw-display lw-sechead">Traditional <span class="lw-vs">vs.</span> LokaWorld.</h2>
        </div>
        <div class="lw-compare-viz lw-reveal">
          <div class="lw-cmp-table">
            <div class="lw-cmp-trow lw-cmp-thead">
              <span class="lw-cmp-dim"></span>
              <span class="lw-cmp-trad">Traditional</span>
              <span class="lw-cmp-loka lw-cmp-loka--head">LokaWorld</span>
            </div>
            ${[
              ['Timeline', 'Weeks to months per study', 'Minutes'],
              ['Method', 'Human analysts & consultants', 'Thousands of agents across diverse model bases, reacting to each other'],
              ['Accuracy', 'Rarely backtested against reality', `Backtested on real outcomes · ~${BENCHMARK_SUMMARY.medianErr}% median error`],
              ['Scenarios', 'One assumption at a time', 'Unlimited, side by side'],
              ['Cost', 'Six-figure per study', 'Run as many as you need'],
              ['Output', 'A static report', 'A live model you can interrogate'],
            ].map(([dim, trad, loka]) => `<div class="lw-cmp-trow"><span class="lw-cmp-dim">${dim}</span><span class="lw-cmp-trad">${trad}</span><span class="lw-cmp-loka"><span class="lw-cmp-arrow" aria-hidden="true">→</span>${loka}</span></div>`).join('')}
          </div>
        </div>
      </div>
    </section>

    <section class="lw-proof" data-sec="proof">
      <div class="lw-container">
        <div class="lw-proof-head lw-reveal">
          <span class="lw-mono lw-muted">Benchmark</span>
          <h2 class="lw-display lw-sechead">Predicted before.<br>Proven after.</h2>
          <p class="lw-proof-lead">We ran LokaWorld on real historical decisions using only the data available beforehand — then checked the forecast against what actually happened.</p>
        </div>
        <div class="lw-proof-metrics lw-reveal">
          <div class="lw-proof-metric">
            <span class="lw-proof-num">${BENCHMARK_SUMMARY.dirPct}%</span>
            <span class="lw-proof-label">Directional accuracy</span>
            <span class="lw-proof-sub">${BENCHMARK_SUMMARY.dirCorrect} / ${BENCHMARK_SUMMARY.total} cases called the right way</span>
          </div>
          <div class="lw-proof-metric">
            <span class="lw-proof-num">${BENCHMARK_SUMMARY.medianErr}%</span>
            <span class="lw-proof-label">Median error</span>
            <span class="lw-proof-sub">Typical gap between forecast and reality</span>
          </div>
          <div class="lw-proof-metric">
            <span class="lw-proof-num">${BENCHMARK_SUMMARY.ciHit} / ${BENCHMARK_SUMMARY.ciTotal}</span>
            <span class="lw-proof-label">Within confidence band</span>
            <span class="lw-proof-sub">Outcomes landed inside the predicted range</span>
          </div>
        </div>
        <div class="lw-proof-cta lw-reveal">
          <button class="lw-btn" data-act="benchmark">See all ${BENCHMARK_SUMMARY.total} cases <span aria-hidden="true">→</span></button>
        </div>
      </div>
    </section>

    <section class="lw-usecases" data-sec="uc">
      <div class="lw-container">
        <span class="lw-mono lw-muted lw-reveal" style="display:block;margin-bottom:1.4rem">Use Cases</span>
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
                  <span class="lw-uc-chip"><span class="lw-uc-chip__dot"></span>${c.type}</span>
                  <span class="lw-uc-chip lw-uc-chip--ghost">Horizon · ${c.horizon}</span>
                </div>
              </div>
            </button>`).join('')}
        </div>
      </div>
    </section>

    <section class="lw-research" data-sec="research">
      <div class="lw-container">
        <div class="lw-research-top">
          <div class="lw-research-head">
            <span class="lw-mono lw-muted">Research</span>
            <h2 class="lw-display lw-sechead lw-reveal">Grounded in<br>peer-reviewed science.</h2>
            <p class="lw-research-lead lw-reveal">Not a black box. The team is drawn from the labs that defined modern distributed systems and formal verification — the work behind LokaWorld is published, reviewed and cited, and open for you to read.</p>
          </div>
          <div class="lw-affil lw-reveal">
            <span class="lw-affil-cap">Built by pioneers in formal verification, distributed systems, and economic modelling.</span>
            <div class="lw-affil-grid">
              ${[
                ['A.M.', 'Turing Award'],
                ['USENIX · OSDI', 'Best Paper'],
                ['Cambridge, MA', 'Harvard'],
                ['Cambridge, MA', 'MIT'],
                ['Singapore', 'NUS'],
              ].map(([k, n]) => `<div class="lw-affil-item"><span class="lw-affil-k">${k}</span><span class="lw-affil-n">${n}</span></div>`).join('')}
            </div>
          </div>
        </div>
        <div class="lw-paperlist" data-prlist>
          ${PAPERS.map((p, i) => {
            const accents = ['#e5484d', '#c8e64a', '#2547f4', '#12a594', '#8e4ec6', '#f76b15'];
            const acc = accents[i % accents.length];
            return `
            <a class="lw-pr" data-pr href="${p.url}" target="_blank" rel="noopener noreferrer" style="--acc:${acc}">
              <span class="lw-pr-tag"><i></i>${p.date}${p.featured ? ' · Flagship' : ''}</span>
              <div class="lw-pr-main">
                <h3 class="lw-pr-title">${p.title}</h3>
                <p class="lw-pr-abstract">${p.abstract}</p>
              </div>
              <span class="lw-pr-cta">Read paper <span aria-hidden="true">→</span></span>
            </a>`;
          }).join('')}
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
  const vsteps = el.querySelectorAll('.lw-vstep');
  const visuals = el.querySelectorAll('.lw-visual');
  const kgHost = el.querySelector('[data-kg-host]');
  const kgNodesOut = el.querySelector('[data-kg-nodes]');
  const kgEdgesOut = el.querySelector('[data-kg-edges]');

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
    // crossfade the four right-stage visuals as the playhead advances
    const op = [
      mapRange(p, 0.22, 0.27, 1, 0),
      mapRange(p, 0.23, 0.28, 0, 1) * mapRange(p, 0.47, 0.52, 1, 0),
      mapRange(p, 0.48, 0.53, 0, 1) * mapRange(p, 0.72, 0.77, 1, 0),
      mapRange(p, 0.73, 0.78, 0, 1),
    ];
    visuals.forEach((v, i) => { v.style.opacity = String(op[i]); v.style.pointerEvents = op[i] > 0.5 ? 'auto' : 'none'; });
    // knowledge graph: kick off the real 3D graph's grow() once step 3 (run) opens
    if (p > 0.50 && p < 0.78) startKG();

    // left rail: each step's horizontal divider fills as the playhead crosses it
    const seg = 1 / 4;
    const cur = p < 0.25 ? 0 : p < 0.5 ? 1 : p < 0.75 ? 2 : 3;
    // decompose visual replays its staged entrance each time step 2 is active
    visuals[1].classList.toggle('is-live', cur === 1);
    vsteps.forEach((d, i) => {
      const local = clamp01((p - i * seg) / seg);
      const fill = d.querySelector('.lw-vbar-fill');
      if (fill) fill.style.width = `${local * 100}%`;
      d.classList.toggle('is-active', i === cur);
      d.classList.toggle('is-done', i < cur);
    });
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

  // clicking a step jumps the playhead to the middle of that step's segment
  vsteps.forEach((step, i) => {
    step.addEventListener('click', () => {
      const p = (i + 0.5) / vsteps.length;
      const target = story.offsetTop + p * (story.offsetHeight - window.innerHeight);
      window.scrollTo({ top: target, behavior: 'smooth' });
    });
  });

  // settle-on-rest: if scrolling stops inside a crossfade zone (near a step
  // boundary), nudge to the nearest step centre so we never rest on a half-
  // faded frame. Holds and the section edges are left alone so entering/
  // leaving the story stays free.
  let settleTimer = null;
  const settle = () => {
    if (!running) return;
    const p = progress();
    const nearBoundary = Math.min(Math.abs(p - 0.25), Math.abs(p - 0.5), Math.abs(p - 0.75));
    if (nearBoundary >= 0.06) return; // on a step hold or at the edges — leave it
    const i = Math.min(3, Math.max(0, Math.round(p * 4 - 0.5)));
    const centre = (i + 0.5) / 4;
    const target = story.offsetTop + centre * (story.offsetHeight - window.innerHeight);
    if (Math.abs(window.scrollY - target) > 6) window.scrollTo({ top: target, behavior: 'smooth' });
  };
  window.addEventListener('scroll', () => {
    if (!running) return;
    clearTimeout(settleTimer);
    settleTimer = setTimeout(settle, 160);
  }, { passive: true });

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

  // research focus list — the paper row nearest the viewport centre is sharp,
  // the rest blur back (Aaru-style). Recomputed on scroll (rAF-throttled).
  const prRows = [...el.querySelectorAll('[data-pr]')];
  let prRaf = 0;
  const updatePrFocus = () => {
    prRaf = 0;
    const mid = window.innerHeight / 2;
    let best = null, bestDist = Infinity;
    for (const r of prRows) {
      const rect = r.getBoundingClientRect();
      if (rect.bottom < 0 || rect.top > window.innerHeight) continue;
      const dist = Math.abs(rect.top + rect.height / 2 - mid);
      if (dist < bestDist) { bestDist = dist; best = r; }
    }
    prRows.forEach(r => r.classList.toggle('is-focus', r === best));
  };
  window.addEventListener('scroll', () => { if (!prRaf) prRaf = requestAnimationFrame(updatePrFocus); }, { passive: true });
  window.addEventListener('resize', updatePrFocus);

  // adaptive nav tone — light bar over light sections, dark over dark ones
  const navEl = el.querySelector('.lw-nav');
  const navTones = [['.lw-hero', 'light'], ['.lw-story', 'light'], ['.lw-compare-sec', 'light'], ['.lw-proof', 'dark'], ['.lw-usecases', 'light'], ['.lw-research', 'dark'], ['.lw-pipeline', 'light'], ['.lw-footer', 'dark']]
    .map(([sel, t]) => [el.querySelector(sel), t]).filter(([n]) => n);
  let navRaf = 0;
  const updateNavTone = () => {
    navRaf = 0;
    let tone = 'light';
    for (const [sec, t] of navTones) { const r = sec.getBoundingClientRect(); if (r.top <= 34 && r.bottom > 34) { tone = t; break; } }
    navEl.classList.toggle('is-dark', tone === 'dark');
    navEl.classList.toggle('is-light', tone === 'light');
  };
  updateNavTone();
  window.addEventListener('scroll', () => { if (!navRaf) navRaf = requestAnimationFrame(updateNavTone); }, { passive: true });
  window.addEventListener('resize', updateNavTone);

  // kick once mounted
  el._onActivate = () => { running = true; kick(); onPipe(); updatePrFocus(); updateNavTone(); renderAuth(); heroGlobe.start(); };

  el._destroy = () => {
    window.removeEventListener('scroll', onPipe);
    window.removeEventListener('loka:auth-changed', renderAuth);
    running = false; if (raf) cancelAnimationFrame(raf);
    io.disconnect(); storyIO.disconnect();
  };

  return el;
}
