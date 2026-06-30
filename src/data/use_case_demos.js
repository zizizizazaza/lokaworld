// Per-use-case demo datasets. One entry per card in src/components/use-cases.js
// (same order). Each drives an auto-running themed walkthrough: the scenario
// text (input), a knowledge graph (KG screen), and a full report. Numbers are
// illustrative — representative of a Loka report, not forecasts.
//
// Shape:
//   {
//     id, scenario, params:{timeHorizon, agentCount},
//     hero: [{num,label}]              // 3 headline metrics
//     report: { title, subtitle, classification, date, model, abstract,
//               sections:[{num,title,body(HTML)}] },
//     chat: [{re, a}]                  // optional Q&A heuristics for the panel
//     kg: { nodes:[{id,name,type,summary?}], edges:[{from,to,label?}] }
//   }

// Real generated reports (markdown → sections HTML + real knowledge graph)
// extracted from actual Loka runs via scripts/extract_demo_report.py. These
// three cases below pull their `report` + `kg` from these modules instead of
// the hand-authored placeholders, so the demo shows true generated output.
import diversificationReport from './reports/diversification.js';
import cleanWaterReport from './reports/clean-water.js';
import culturalExpoReport from './reports/cultural-expo.js';
import microfinanceReport from './reports/microfinance.js';
import residencyVisaReport from './reports/residency-visa.js';
import climateAdaptationReport from './reports/climate-adaptation.js';

// Small helper so KG authoring stays terse.
const n = (id, name, type, summary) => ({ id, name, type, summary });
const e = (from, to, label) => ({ from, to, label });

export const USE_CASE_DEMOS = [
  // ── 0 · National strategy — Gulf diversification ──────────────────────
  {
    id: 'diversification',
    scenario: 'A Gulf economy commits $20B to accelerate non-oil sectors over five years. Model the impact on GDP composition, private-sector employment, and foreign direct investment.',
    params: { timeHorizon: '5y', agentCount: 2000 },
    hero: [
      { num: '<em>58–62</em>%', label: 'Non-oil share of GDP<br><span>by year 5, base case</span>' },
      { num: '<em>1.7–1.8</em>×', label: 'Employment multiplier<br><span>jobs created per direct role</span>' },
      { num: '+<em>6.5–8.2</em>%', label: 'Non-oil sector growth<br><span>annual, base case</span>' },
    ],
    report: diversificationReport, // real generated report (./reports/diversification.js)
    chat: [
      { re: /summary|key|finding|核心|总结/i, a: 'Headline: the $20B program lifts non-oil GDP share +6.8pp over 5 years, ~140K net private-sector jobs, +$4.2B annual FDI by year 5. Gains concentrate in logistics, advanced manufacturing, and tourism; skilled-labour supply is the binding constraint.' },
      { re: /risk|风险|downside/i, a: 'Top risks: (1) skilled-labour shortfall — ~45% of new roles need imported/retrained talent; (2) regional substitution as neighbouring free zones compete for the same anchors; (3) Dutch-disease real-exchange drag if hydrocarbon revenue stays dominant. See the Risk Register.' },
      { re: /fdi|invest|外资/i, a: 'FDI responds non-linearly: the model shows a step change once 100% foreign ownership and streamlined licensing are credible — not a smooth response to subsidy size. Baseline reaches +$4.2B incremental annual FDI by year 5.' },
    ],
    kg: diversificationReport.kg,
  },

  // ── 1 · Public health — clean water & sanitation ──────────────────────
  {
    id: 'clean-water',
    scenario: 'A national program expands clean water and sanitation to 2 million people. Model the 10-year economic return, the health burden averted, and the productivity gained.',
    params: { timeHorizon: '10y', agentCount: 2000 },
    hero: [
      { num: '<em>3</em>×', label: '10-year economic return<br><span>benefit-cost ratio, base case</span>' },
      { num: '<em>300</em>K', label: 'Cumulative DALYs averted<br><span>over the 10-year program horizon</span>' },
      { num: '$<em>9.2</em>B', label: 'Avoided cost per year<br><span>healthcare + productivity, at scale</span>' },
    ],
    report: cleanWaterReport, // real generated report (./reports/clean-water.js)
    kg: cleanWaterReport.kg,
  },

  // ── 2 · Major events — cultural exposition ────────────────────────────
  {
    id: 'cultural-expo',
    scenario: 'A capital city hosts a year-long international cultural exposition. Model the GDP impact, visitor volume, and effect on hospitality and aviation over the 12-month event.',
    params: { timeHorizon: '12mo', agentCount: 2000 },
    hero: [
      { num: '<em>8–12</em>M', label: 'Visitor volume<br><span>over the 12-month exposition</span>' },
      { num: '$<em>2.8–4.2</em>B', label: 'GDP contribution<br><span>direct + indirect, base corridor</span>' },
      { num: '<em>82–88</em>%', label: 'Peak hotel occupancy<br><span>core-district hotels during the event</span>' },
    ],
    report: culturalExpoReport, // real generated report (./reports/cultural-expo.js)
    kg: culturalExpoReport.kg,
  },

  // ── 3 · Economic inclusion — microfinance for women ───────────────────
  {
    id: 'microfinance',
    scenario: 'A microfinance and skills program reaches 100,000 women entrepreneurs. Model the effect on household income, the local economic multiplier, and new business formation.',
    params: { timeHorizon: '5y', agentCount: 2000 },
    hero: [
      { num: '<em>2.2–2.8</em>×', label: 'Local economic multiplier<br><span>spending recirculated in-community</span>' },
      { num: '$<em>240–500</em>M', label: 'Aggregate household income boost<br><span>across participating households</span>' },
      { num: '+<em>120–200</em>K', label: 'New jobs created<br><span>over the program horizon</span>' },
    ],
    report: microfinanceReport, // real generated report (./reports/microfinance.js)
    kg: microfinanceReport.kg,
  },

  // ── 4 · Public policy — skilled residency visa ────────────────────────
  {
    id: 'residency-visa',
    scenario: 'A nation introduces a 10-year residency visa for skilled professionals. Model the net skilled inflow, the effect on FDI, and pressure on housing demand.',
    params: { timeHorizon: '5y', agentCount: 2000 },
    hero: [
      { num: '+<em>15–25</em>%', label: 'FDI acceleration<br><span>in high-value sectors, base case</span>' },
      { num: '$<em>4–6</em>B', label: 'Cumulative greenfield FDI<br><span>visa-linked, base case</span>' },
      { num: '+<em>3.8–4.2</em>%', label: 'Gateway-city housing prices<br><span>cumulative appreciation pressure</span>' },
    ],
    report: residencyVisaReport, // real generated report (./reports/residency-visa.js)
    kg: residencyVisaReport.kg,
  },

  // ── 5 · Climate & resilience — coastal adaptation ─────────────────────
  {
    id: 'climate-adaptation',
    scenario: 'A coastal region invests $3B in climate-adaptation infrastructure. Model the losses avoided by 2040, the GDP protected, and the resilient jobs created.',
    params: { timeHorizon: '15y', agentCount: 2000 },
    hero: [
      { num: '$<em>12.5</em>B', label: 'Losses avoided by 2040<br><span>vs. no-adaptation baseline</span>' },
      { num: '$<em>47</em>B', label: 'GDP protected<br><span>cumulative, through 2040</span>' },
      { num: '<em>18.5</em>K', label: 'Resilient jobs created<br><span>multiple sectors, mixed skill levels</span>' },
    ],
    report: climateAdaptationReport, // real generated report (./reports/climate-adaptation.js)
    kg: climateAdaptationReport.kg,
  },

  // ── 6 · Major events — Taylor Swift Eras Tour (Singapore) ─────────────
  {
    id: 'taylor-swift',
    scenario: "Predict the economic impact of Taylor Swift's Eras Tour concert series in Singapore. Analyze the effects on tourism, hospitality, aviation, local businesses, and overall GDP contribution. Consider both direct and indirect economic multiplier effects across all relevant industries.",
    params: { timeHorizon: '12w', agentCount: 2000 },
    hero: [
      { num: 'S$<em>350–450</em>M', label: 'Tourism receipts<br><span>direct + indirect, event quarter</span>' },
      { num: '<em>92.7</em>%', label: 'Peak hotel occupancy<br><span>core districts, concert weekends</span>' },
      { num: '+<em>0.25</em>pp', label: 'Q1 real GDP contribution<br><span>concentrated, time-bounded pulse</span>' },
    ],
    report: {
      title: 'Economic Impact of Taylor Swift\'s Eras Tour — Singapore',
      subtitle: 'Case study — six-night exclusive Southeast Asia engagement',
      classification: 'CONFIDENTIAL', date: 'Event brief', model: 'Multi-agent swarm × tourism input-output',
      abstract: 'Taylor Swift\'s six-night Eras Tour engagement in Singapore is a textbook case of entertainment-driven tourism. Simulating fans, hotels, airlines, F&B and retail operators, and the tourism board across the OASIS engine and aggregating through input-output and Monte-Carlo layers, we project <strong>S$350–450M</strong> in tourism receipts, peak core-district hotel occupancy of <strong>92.7%</strong>, and a contribution of roughly <strong>0.25 percentage points</strong> to Q1 real GDP. The effect is a concentrated, time-bounded pulse: hospitality and aviation capture the bulk of the value, with a measurable post-event "halo" in accommodation demand.',
      sections: [
        { num: '1', title: 'Executive Summary: a concert as macro event', body: `<p>The engagement behaves less like a concert and more like a short, intense tourism shock. Singapore's regional exclusivity — the only Southeast Asia stop — converts the shows into a magnet that pulls visitors from across the region, lengthening stays and lifting spend well beyond the ticket.</p>
<p>The headline contribution is <strong>S$350–450M</strong> in tourism receipts and ~<strong>0.25pp</strong> of Q1 real GDP. The value is highly concentrated in hospitality and aviation, and highly time-bounded around the six show nights.</p>
<h4>Headline findings</h4>
<ul>
<li>Tourism receipts <strong>S$350–450M</strong> (direct + indirect).</li>
<li>Peak hotel occupancy <strong>92.7%</strong> in core districts; ADR up sharply.</li>
<li>Changi international arrivals elevated through the concert weekends.</li>
</ul>` },
        { num: '2', title: 'Situation Assessment: regional exclusivity is the lever', body: `<p>Agent simulation shows the regional-exclusivity decision is what makes the economics work. Fans from Indonesia, Malaysia, the Philippines, and Australia travel in, and because they fly in anyway, they extend the trip — driving spend across hotels, F&B, retail, and attractions rather than just the venue.</p>
<blockquote>Modelled hotel revenue manager: "We ran dynamic pricing across the concert weekends and still cleared the building. The Swift demand wasn't a room sale — it was a three-night package."<cite>Synthesised from hospitality + fan agent cohorts</cite></blockquote>` },
        { num: '3', title: 'Core Findings: where the receipts land', body: `<p>Hospitality and aviation absorb most of the direct value; F&B and retail benefit through spillover. International fans out-spend domestic attendees because they stay longer and consume across more categories.</p>
<div class="report-data-table"><table>
<thead><tr><th>Channel</th><th>Share of receipts</th><th>Multiplier</th></tr></thead>
<tbody>
<tr><td>Accommodation</td><td>34%</td><td>1.4 – 1.6</td></tr>
<tr><td>Aviation &amp; transport</td><td>26%</td><td>1.2 – 1.4</td></tr>
<tr><td>Food &amp; beverage</td><td>21%</td><td>1.1 – 1.3</td></tr>
<tr><td>Retail &amp; attractions</td><td>19%</td><td>1.0 – 1.2</td></tr>
</tbody></table></div>
<p>A measurable post-event "halo" persists in accommodation demand for several weeks as social-media amplification sustains destination interest.</p>` },
        { num: '4', title: 'Scenario Analysis', body: `<p><strong>Optimistic (~S$450M):</strong> strong long-haul mix and high extend-the-stay conversion. <strong>Baseline (~S$350–400M):</strong> regional short-haul dominates. <strong>Pessimistic (&lt;S$300M):</strong> substitution from existing regional travel plus capacity strain caps the net gain.</p>` },
        { num: '5', title: 'Risk Register', body: `<ul>
<li><strong>Substitution</strong> — likelihood medium, impact high. Some regional visitors reallocate existing travel budgets rather than create net-new demand.</li>
<li><strong>Capacity strain</strong> — likelihood medium, impact medium. Hotel and transport ceilings cap how much demand the city can absorb.</li>
<li><strong>One-off effect</strong> — likelihood high, impact low. The pulse is time-bounded; durable benefit depends on converting first-time visitors.</li>
</ul>` },
        { num: '6', title: 'Recommendations', body: `<ol>
<li><strong>Pursue regional exclusivity</strong> for marquee events — it is the single biggest driver of net-new visitation.</li>
<li><strong>Bundle the stay.</strong> Package concert + hotel + attractions to capture the extend-the-trip upside.</li>
<li><strong>Capture the halo.</strong> Run a post-event conversion campaign while destination interest is elevated.</li>
</ol>` },
      ],
    },
    chat: [
      { re: /summary|key|finding|核心|总结/i, a: 'Headline: S$350–450M in tourism receipts, ~0.25pp of Q1 real GDP, peak hotel occupancy 92.7%. Value is concentrated in hospitality and aviation and time-bounded around the six show nights; regional exclusivity is the key driver.' },
      { re: /risk|风险|substitut|替代/i, a: 'Main risks: substitution (some regional visitors reallocate existing travel budgets), capacity strain (hotel/transport ceilings), and the one-off nature of the pulse. Durable benefit depends on converting first-time visitors.' },
      { re: /hotel|hospitality|酒店/i, a: 'Accommodation is the largest channel (~34% of receipts), with peak core-district occupancy of 92.7% and a multiplier of 1.4–1.6. International fans book multi-night packages rather than single rooms.' },
    ],
    kg: {
      nodes: [
        n('artist', 'Taylor Swift / Eras Tour', 'Stakeholder', 'The event drawing regional demand'),
        n('stb', 'Tourism Board', 'GovAgency', 'Secured regional exclusivity'),
        n('venue', 'National Stadium', 'Venue', 'Six-night engagement'),
        n('changi', 'Changi Airport', 'Company', 'International arrivals gateway'),
        n('s_hotel', 'Hospitality', 'Sector', 'Largest beneficiary, ADR +sharp'),
        n('s_air', 'Aviation & Transport', 'Sector', 'Regional inbound flights'),
        n('s_fnb', 'Food & Beverage', 'Sector', 'Event-corridor spend'),
        n('s_retail', 'Retail & Attractions', 'Sector', 'Spillover demand'),
        n('fans_intl', 'International Fans', 'Stakeholder', 'Indonesia, Malaysia, PH, Australia'),
        n('fans_local', 'Domestic Fans', 'Stakeholder', 'Lower per-capita spend'),
        n('halo', 'Post-event Halo', 'Metric', 'Sustained accommodation demand'),
        n('gdp', '+0.25pp Q1 GDP', 'Metric', 'Concentrated, time-bounded'),
        n('receipts', 'S$350–450M Receipts', 'Metric', 'Direct + indirect'),
      ],
      edges: [
        e('artist', 'venue', 'PERFORMS_AT'), e('stb', 'artist', 'SECURED'), e('venue', 'fans_intl', 'DRAWS'),
        e('venue', 'fans_local', 'DRAWS'), e('changi', 'fans_intl', 'CARRIES'), e('fans_intl', 's_hotel', 'FILLS'),
        e('fans_intl', 's_air', 'USES'), e('fans_intl', 's_fnb', 'SPENDS_AT'), e('fans_local', 's_fnb', 'SPENDS_AT'),
        e('s_fnb', 's_retail', 'LINKS'), e('s_hotel', 'receipts', 'DRIVES'), e('s_air', 'receipts', 'DRIVES'),
        e('s_hotel', 'halo', 'SUSTAINS'), e('receipts', 'gdp', 'CONTRIBUTES'), e('fans_intl', 'receipts', 'DRIVES'),
      ],
    },
  },
];

export function getDemoForIndex(i) {
  return USE_CASE_DEMOS[i] || null;
}

// ── Densify a curated KG into an agent-swarm-scale graph ─────────────────
// The hand-authored `kg` holds ~15 semantic anchor entities. Real Loka runs
// surface hundreds of agent/firm nodes clustered around those anchors. This
// amplifies each anchor with a procedural cluster so the Simulation screen
// looks like a real swarm while staying themed. Deterministic-ish (uses a
// seeded counter; jitter via index, not Math.random in hot paths).
export function densifyKG(kg, target = 480) {
  if (!kg || !Array.isArray(kg.nodes)) return kg;
  const nodes = kg.nodes.map(x => ({ ...x }));
  const edges = (kg.edges || []).map(x => ({ ...x }));
  // Anchors are the seed entities we amplify into clusters. The original
  // hand-authored cases tag nodes with these coarse buckets; real ontology
  // graphs tag nodes with their specific entity type (e.g.
  // "WaterInfrastructureCompany"). Treat ANY node with a non-empty type as an
  // anchor so real graphs amplify too — fall back to labels[0] when `type`
  // isn't present (the KG canvas stores the type there).
  const typeOf = (x) => x.type || (Array.isArray(x.labels) ? x.labels[0] : '') || '';
  const anchors = nodes.filter(x => typeOf(x));
  if (!anchors.length) return { nodes, edges };
  const per = Math.max(8, Math.ceil((target - nodes.length) / anchors.length));
  const satType = (t) => t === 'Stakeholder' ? 'Agent' : t === 'Sector' ? 'Firm' : t === 'Fund' ? 'Allocation' : 'Node';
  let k = 0;
  anchors.forEach((anchor) => {
    const st = satType(typeOf(anchor));
    const stub = (anchor.name.split(/[\s/]+/)[0] || 'Node');
    const cluster = [];
    for (let i = 0; i < per; i++) {
      const id = `g${k++}`;
      nodes.push({ id, name: `${stub} ${st} ${i + 1}`, type: st });
      edges.push({ from: id, to: anchor.id });
      cluster.push(id);
      // weave some intra-cluster links for visual density (every 3rd node)
      if (i % 3 === 0 && cluster.length > 1) {
        edges.push({ from: id, to: cluster[(i * 7) % (cluster.length - 1)] });
      }
    }
    // a few cross-anchor bridges so clusters aren't isolated islands
    if (anchors.length > 1) {
      const other = anchors[(k + 3) % anchors.length];
      if (other && other.id !== anchor.id) edges.push({ from: anchor.id, to: other.id, label: 'LINKS' });
    }
  });
  return { nodes, edges };
}

// ── Lengthen a report with shared, lightly-themed analytical sections ────
// The hand-authored report carries the case-specific narrative; this bolts
// on the methodology + limitations sections every Loka report shares, so
// the demo reads as substantial as a real run rather than a stub.
export function enrichReport(demo) {
  if (!demo || !demo.report) return demo && demo.report;
  const r = demo.report;
  const agents = (demo.params && demo.params.agentCount) || 2000;
  const horizon = (demo.params && demo.params.timeHorizon) || 'the modelled horizon';
  const sections = (r.sections || []).slice();

  // Insert Methodology right after the Executive Summary (index 1).
  const methodology = {
    num: 'M',
    title: 'Methodology',
    body: `<p>This analysis was produced by the Loka world-model engine, not by closed-form econometrics alone. We instantiate <strong>${agents.toLocaleString()} autonomous agents</strong> sampled from real demographic and firm-level distributions for the relevant economy, each carrying occupation, income band, balance-sheet posture, and a behavioural profile. Agents interact over the OASIS multi-agent engine across a dual-scenario run, forming and revising expectations as the policy or event unfolds.</p>
<p>Agent-level behaviour is then aggregated and passed through three quantitative layers: an input-output model (sectoral linkages and multipliers), a computable general-equilibrium (CGE) layer (price and factor-market feedback), and a Monte-Carlo pass (n=10,000) that propagates uncertainty into the confidence intervals reported here. Outputs are reconciled against historical analogues where available, which is what lets us separate net-new value from substitution and report figures over ${horizon}.</p>` ,
  };

  // Append a Confidence & Limitations appendix at the end.
  const limits = {
    num: 'L',
    title: 'Confidence & Limitations',
    body: `<p>Figures are central estimates with model-derived confidence intervals; they are scenario projections, not guarantees. The dominant sources of uncertainty are behavioural (how agents actually respond at scale), structural (the speed and credibility of the modelled intervention), and external (shocks outside the scenario boundary). Sensitivity analysis shows the headline result is most responsive to the levers named in the Risk Register.</p>
<p>This is a representative demonstration of Loka's output format. A commissioned run is calibrated to client-supplied data, jurisdiction-specific parameters, and a defined evidence base, with full methodology and source appendices.</p>`,
  };

  const out = sections.slice();
  out.splice(1, 0, methodology); // after Executive Summary
  out.push(limits);
  return { ...r, sections: out };
}
