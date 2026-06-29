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
      { num: '+<em>6.8</em>pp', label: 'Non-oil share of GDP<br><span>five-year horizon, baseline scenario</span>' },
      { num: '+<em>140</em>K', label: 'Net new private-sector jobs<br><span>weighted to logistics, tourism, advanced manufacturing</span>' },
      { num: '+$<em>4.2</em>B', label: 'Incremental annual FDI<br><span>by year 5, concentrated in free-zone entities</span>' },
    ],
    report: {
      title: 'Economic Diversification of a Gulf Petro-Economy: A Multi-Agent World Simulation',
      subtitle: 'Case study — $20B five-year non-oil acceleration program',
      classification: 'CONFIDENTIAL',
      date: 'Strategy brief',
      model: 'Multi-agent swarm × CGE × input-output',
      abstract: 'We simulate a $20B, five-year program to grow non-oil sectors in a Gulf economy by instantiating 2,000 demographically-grounded agents — resident and expatriate workers, domestic and foreign firms, sovereign-fund allocators, institutional investors, and regulators — across an OASIS multi-agent interaction engine, then aggregating their behaviour through input-output, computable general-equilibrium (CGE), and Monte-Carlo (n=10,000) layers. Under the baseline scenario the program lifts the non-oil share of GDP by <strong>6.8 percentage points</strong> over the horizon, creates approximately <strong>140,000</strong> net private-sector jobs, and attracts <strong>$4.2B</strong> in incremental annual FDI by year five. The gains are structurally additive rather than substitutive, and concentrate in logistics, advanced manufacturing, and tourism. The decisive constraint is not capital but the supply of skilled labour and the credibility and sequencing of regulatory liberalisation.',
      sections: [
        { num: '1', title: 'Executive Summary: a structurally additive, talent-gated program', body: `<p>The $20B program reads, in simulation, as one of the cleanest forms of economic stimulus available to a petro-economy: capital flowing into tradable non-oil sectors creates new value rather than redistributing existing hydrocarbon rents. Under the baseline scenario, the non-oil share of GDP rises <strong>6.8 percentage points</strong>, with roughly two-thirds of that lift arriving in years 3–5 as anchor investments move from construction into operating scale.</p>
<p>The labour market is the primary transmission channel and the primary bottleneck. The program generates ~<strong>140,000</strong> net private-sector roles, but the agent simulation shows that close to <strong>45%</strong> of those roles demand skills not currently abundant in the resident workforce. Capital deploys faster than talent can be sourced or trained, so the program's realised return is gated by talent policy — not by the headline budget.</p>
<h4>Headline findings</h4>
<ul>
<li>Non-oil GDP share <strong>+6.8pp</strong> (baseline); ~two-thirds back-loaded to years 3–5.</li>
<li>~<strong>140K</strong> net private-sector jobs, weighted to logistics, advanced manufacturing, and tourism.</li>
<li>Incremental FDI <strong>+$4.2B/yr</strong> by year five, with a non-linear step change tied to ownership/licensing reform.</li>
<li>Binding constraint: skilled-labour supply, not capital availability.</li>
</ul>` },
        { num: '2', title: 'Situation Assessment: a two-speed transition', body: `<p>Agent behaviour reveals a two-speed economy. Free-zone entities and sovereign-fund-anchored projects move quickly — they have the capital, the mandate, and the regulatory latitude to execute. Legacy domestic SMEs adapt slowly, lack access to the same financing, and in the baseline run capture a minority of the program's spillover. Left unaddressed, this divergence concentrates the benefits in a handful of zones and firms.</p>
<p>Foreign-investor agents consistently price regulatory predictability above headline incentives. Institutional allocators in the simulation delay capital commitment until ownership caps, repatriation rules, and licensing timelines are credibly fixed — and they treat a single reversal as evidence of higher forward risk, repricing the whole opportunity.</p>
<blockquote>Modelled institutional allocator: "We don't underwrite the subsidy; we underwrite the rulebook. Show us irreversible 100% ownership and a clean licensing path, and the capital follows."<cite>Synthesised from foreign-investor agent cohort (n=180)</cite></blockquote>` },
        { num: '3', title: 'Core Findings: where the multiplier lands', body: `<p>Sectoral multipliers diverge sharply, and the program's design should follow them. Logistics and advanced manufacturing return the most per dollar of anchored capital; financial services and tourism follow. Critically, the multiplier is <strong>spatially concentrated</strong>: clusters inside designated economic zones capture most of the indirect effect, while diffusion to the broader domestic SME base stays below 1.1 unless deliberate linkage mandates are imposed.</p>
<div class="report-data-table"><table>
<thead><tr><th>Sector</th><th>Direct → indirect multiplier</th><th>Share of new jobs</th><th>Talent intensity</th></tr></thead>
<tbody>
<tr><td>Logistics &amp; trade</td><td>1.5 – 1.7</td><td>31%</td><td>Medium</td></tr>
<tr><td>Advanced manufacturing</td><td>1.4 – 1.6</td><td>24%</td><td>High</td></tr>
<tr><td>Tourism &amp; hospitality</td><td>1.3 – 1.5</td><td>22%</td><td>Low–medium</td></tr>
<tr><td>Financial services</td><td>1.2 – 1.4</td><td>14%</td><td>High</td></tr>
<tr><td>Renewables &amp; cleantech</td><td>1.2 – 1.4</td><td>9%</td><td>High</td></tr>
</tbody></table></div>
<p>FDI responds <strong>non-linearly</strong> to liberalisation. Rather than a smooth response to subsidy size, the model shows a step change once 100% foreign ownership and streamlined licensing are simultaneously in force — the point at which institutional capital reclassifies the jurisdiction from "incentive play" to "structural allocation."</p>` },
        { num: '4', title: 'Scenario Analysis: reform speed is the swing variable', body: `<p>Across 10,000 Monte-Carlo paths, the distribution of outcomes is driven less by how much is spent than by how fast and how credibly the rulebook changes and how much skilled talent can be attracted.</p>
<h4>Optimistic (+9–11pp non-oil share)</h4>
<p>Fast, irreversible regulatory reform paired with an aggressive skilled-residency program. Anchor tenants commit early, clusters reach critical mass by year three, and FDI overshoots the baseline by ~40%.</p>
<h4>Baseline (+6.8pp)</h4>
<p>Phased reform and moderate skilled migration. Capital deploys on schedule but talent sourcing lags, capping the realised multiplier in high-skill sectors.</p>
<h4>Pessimistic (&lt;+3pp)</h4>
<p>Capital deploys but labour and licensing bottlenecks throttle execution, and a meaningful share of mobile investment leaks to neighbouring hubs competing for the same anchor tenants.</p>` },
        { num: '5', title: 'Risk Register', body: `<ul>
<li><strong>Skilled-labour shortfall</strong> — likelihood high, impact high. ~45% of new roles need imported or retrained talent; absent a residency/skills pipeline, high-multiplier projects stall mid-build and the realised return collapses toward the pessimistic case.</li>
<li><strong>Regional substitution</strong> — likelihood medium, impact high. Neighbouring free zones compete for the same anchor tenants; without a differentiated value proposition, headline FDI is partly diverted rather than net-new.</li>
<li><strong>Dutch-disease drag</strong> — likelihood medium, impact medium. If hydrocarbon revenue stays dominant, real-exchange-rate pressure blunts non-oil competitiveness exactly where the program is trying to build it.</li>
<li><strong>Concentration risk</strong> — likelihood high, impact medium. Benefits pool in a few zones/firms; the domestic SME base is left behind unless linkage is mandated.</li>
</ul>` },
        { num: '6', title: 'Recommendations', body: `<ol>
<li><strong>Front-load talent policy.</strong> A long-horizon skilled-residency track is the single highest-ROI lever in the model — it relaxes the binding constraint and unlocks the high-multiplier sectors.</li>
<li><strong>Sequence reform before spend.</strong> Establish credible, irreversible 100% ownership and streamlined licensing <em>before</em> deploying subsidy capital; certainty is what triggers the FDI step change.</li>
<li><strong>Mandate SME linkage.</strong> Build local-content and supplier-development obligations into anchor deals so the multiplier diffuses beyond the zone boundary.</li>
<li><strong>Differentiate, don't discount.</strong> Compete with neighbouring hubs on talent depth, regulatory quality, and cluster density rather than on incentive size, which invites a margin-eroding race to the bottom.</li>
</ol>` },
      ],
    },
    chat: [
      { re: /summary|key|finding|核心|总结/i, a: 'Headline: the $20B program lifts non-oil GDP share +6.8pp over 5 years, ~140K net private-sector jobs, +$4.2B annual FDI by year 5. Gains concentrate in logistics, advanced manufacturing, and tourism; skilled-labour supply is the binding constraint.' },
      { re: /risk|风险|downside/i, a: 'Top risks: (1) skilled-labour shortfall — ~45% of new roles need imported/retrained talent; (2) regional substitution as neighbouring free zones compete for the same anchors; (3) Dutch-disease real-exchange drag if hydrocarbon revenue stays dominant. See the Risk Register.' },
      { re: /fdi|invest|外资/i, a: 'FDI responds non-linearly: the model shows a step change once 100% foreign ownership and streamlined licensing are credible — not a smooth response to subsidy size. Baseline reaches +$4.2B incremental annual FDI by year 5.' },
    ],
    kg: {
      nodes: [
        n('gov', 'National Government', 'GovAgency', 'Sets the diversification mandate and budget'),
        n('moe', 'Ministry of Economy', 'GovAgency', 'Regulatory liberalisation & licensing'),
        n('swf', 'Sovereign Wealth Fund', 'Fund', 'Anchors investment into non-oil sectors'),
        n('holdco', 'State Holding Company', 'Fund', 'Operates strategic non-oil ventures'),
        n('oilco', 'National Oil Company', 'Company', 'Hydrocarbon revenue base being diversified from'),
        n('fz', 'Free Zone Authority', 'GovAgency', '100% foreign ownership, fast licensing'),
        n('s_log', 'Logistics & Trade', 'Sector', 'Highest multiplier sector (1.5–1.7)'),
        n('s_mfg', 'Advanced Manufacturing', 'Sector', 'Capital-intensive, skilled-labour heavy'),
        n('s_tour', 'Tourism & Hospitality', 'Sector', 'Fast to scale, labour-intensive'),
        n('s_fin', 'Financial Services', 'Sector', 'Anchored by the financial free zone'),
        n('s_ren', 'Renewables & Cleantech', 'Sector', 'Energy-transition aligned'),
        n('fdi', 'Foreign Investors', 'Stakeholder', 'Institutional allocators; price regulatory certainty'),
        n('talent', 'Skilled Talent Pool', 'Stakeholder', 'Binding constraint; ~45% of new roles'),
        n('sme', 'Domestic SMEs', 'Stakeholder', 'Slow adapters; capture minority of spillover'),
        n('visa', 'Long-term Residency Policy', 'Policy', 'Highest-ROI lever in the simulation'),
        n('jobs', '+140K Private Jobs', 'Metric', 'Net new private-sector employment'),
        n('gdp', '+6.8pp Non-oil GDP', 'Metric', 'Share-of-GDP lift over 5 years'),
      ],
      edges: [
        e('gov', 'moe', 'DIRECTS'), e('gov', 'swf', 'MANDATES'), e('gov', 'fz', 'ESTABLISHES'),
        e('swf', 'holdco', 'FUNDS'), e('swf', 's_mfg', 'ANCHORS'), e('swf', 's_log', 'ANCHORS'),
        e('holdco', 's_tour', 'OPERATES'), e('holdco', 's_ren', 'OPERATES'),
        e('oilco', 'swf', 'FUNDS'), e('moe', 'visa', 'ENACTS'), e('fz', 's_fin', 'HOSTS'),
        e('fz', 'fdi', 'ATTRACTS'), e('fdi', 's_mfg', 'INVESTS_IN'), e('fdi', 's_log', 'INVESTS_IN'),
        e('visa', 'talent', 'ENABLES'), e('talent', 's_mfg', 'STAFFS'), e('talent', 's_fin', 'STAFFS'),
        e('s_log', 'jobs', 'CREATES'), e('s_tour', 'jobs', 'CREATES'), e('s_mfg', 'gdp', 'LIFTS'),
        e('s_log', 'gdp', 'LIFTS'), e('sme', 'jobs', 'CREATES'), e('fdi', 'gdp', 'LIFTS'),
      ],
    },
  },

  // ── 1 · Public health — clean water & sanitation ──────────────────────
  {
    id: 'clean-water',
    scenario: 'A national program expands clean water and sanitation to 2 million people. Model the 10-year economic return, the health burden averted, and the productivity gained.',
    params: { timeHorizon: '10y', agentCount: 2000 },
    hero: [
      { num: '<em>3.6</em>×', label: 'Economic return over 10 years<br><span>benefit-cost ratio, baseline</span>' },
      { num: '−<em>24</em>%', label: 'Waterborne disease burden<br><span>across the covered population</span>' },
      { num: '+<em>14</em>M', label: 'Work-days gained per year<br><span>fewer sick days, less time hauling water</span>' },
    ],
    report: {
      title: 'Clean Water & Sanitation Access: Economic Impact of a 2-Million-Person Program',
      subtitle: 'Case study — national WASH expansion, 10-year horizon',
      classification: 'CONFIDENTIAL', date: 'Development brief', model: 'Multi-agent swarm × health-economic modelling',
      abstract: 'We model a national clean-water and sanitation (WASH) expansion reaching 2 million people. Agent-level simulation of households, clinics, employers, and local firms — aggregated through a health-economic layer — yields a <strong>3.6× benefit-cost ratio</strong> over ten years, a <strong>24% reduction</strong> in waterborne-disease burden, and <strong>+14 million work-days</strong> recovered annually. Returns are dominated by productivity (fewer sick days, less time spent collecting water, especially among women and girls) rather than by direct healthcare savings.',
      sections: [
        { num: '1', title: 'Executive Summary: a return dominated by recovered time', body: `<p>The intervention is economically self-justifying well within the ten-year horizon: every $1 invested returns approximately <strong>$3.60</strong> in avoided costs and recovered productivity. Critically, the return is <em>not</em> dominated by direct healthcare savings — it is dominated by <strong>time</strong>. Households, disproportionately women and girls, reclaim hours previously spent collecting and treating water, and the model reallocates that time to paid work, schooling, and care.</p>
<p>Because the beneficiary population is concentrated among lower-income households that spend locally, the recovered income recirculates inside the community rather than leaking out — amplifying the headline return through a local multiplier.</p>
<h4>Headline findings</h4>
<ul>
<li>Benefit–cost ratio <strong>3.6×</strong> over 10 years (baseline).</li>
<li>Waterborne-disease burden <strong>−24%</strong> across the covered population.</li>
<li><strong>+14M</strong> work-days recovered per year from fewer sick days and less water-hauling.</li>
</ul>` },
        { num: '2', title: 'Situation Assessment: access is necessary but not sufficient', body: `<p>Agent simulation of households, clinics, employers, and local suppliers shows that the economic benefit accrues only where access converts into <strong>sustained usage</strong>. Infrastructure that is built but intermittently maintained delivers a fraction of the modelled return, because households revert to unsafe sources the moment service becomes unreliable.</p>
<blockquote>Modelled district health officer: "The pipes are the easy part. What moves the disease curve is whether the system still works in year four — and whether families trust it enough to stop walking to the river."<cite>Synthesised from clinic + household agent cohorts</cite></blockquote>` },
        { num: '3', title: 'Core Findings: where the value comes from', body: `<p>Waterborne-disease incidence falls <strong>24%</strong>, cutting both out-of-pocket health spending and lost labour. But the larger economic channels are indirect: healthier workers, higher school attendance (a leading indicator of future earnings), and new local demand for maintenance and supply jobs.</p>
<div class="report-data-table"><table>
<thead><tr><th>Channel</th><th>Share of 10-yr benefit</th><th>Primary beneficiary</th></tr></thead>
<tbody>
<tr><td>Recovered productive time</td><td>46%</td><td>Women &amp; girls</td></tr>
<tr><td>Avoided healthcare cost</td><td>22%</td><td>Households &amp; clinics</td></tr>
<tr><td>School attendance → earnings</td><td>19%</td><td>Children</td></tr>
<tr><td>Local jobs (O&amp;M, supply)</td><td>13%</td><td>Community</td></tr>
</tbody></table></div>` },
        { num: '4', title: 'Scenario Analysis', body: `<p><strong>Optimistic (4.5×):</strong> paired with hygiene education and a funded maintenance regime, usage stays high and the disease curve bends faster. <strong>Baseline (3.6×):</strong> standard rollout with adequate but not exceptional maintenance. <strong>Pessimistic (&lt;2×):</strong> infrastructure is built but operations-and-maintenance is underfunded, so a share of systems degrade within 3–4 years and households revert.</p>` },
        { num: '5', title: 'Risk Register', body: `<ul>
<li><strong>Maintenance underfunding</strong> — likelihood high, impact high. The dominant failure mode: capital without a ring-fenced O&amp;M budget erodes the entire return within a few years.</li>
<li><strong>Behavioural adoption</strong> — likelihood medium, impact medium. Benefits require sustained usage and hygiene practice, not merely physical access.</li>
<li><strong>Targeting drift</strong> — likelihood medium, impact medium. If rollout favours easier-to-reach communities over highest-burden ones, payback slows.</li>
</ul>` },
        { num: '6', title: 'Recommendations', body: `<ol>
<li><strong>Ring-fence O&amp;M from day one.</strong> Maintenance funding protects the whole return; it is the single most important design choice.</li>
<li><strong>Bundle hygiene education</strong> with the build to capture the optimistic-scenario upside.</li>
<li><strong>Sequence by disease burden.</strong> Prioritise the highest-baseline-burden communities for the fastest payback and the largest health dividend.</li>
</ol>` },
      ],
    },
    kg: {
      nodes: [
        n('gov', 'Government / Funder', 'GovAgency', 'Finances the WASH expansion'),
        n('util', 'Water Utility', 'Company', 'Builds & operates infrastructure'),
        n('infra', 'Water & Sanitation Infrastructure', 'Asset', 'Pipes, treatment, latrines'),
        n('om', 'O&M Funding', 'Policy', 'Operations & maintenance — the critical lever'),
        n('hh', 'Households (2M people)', 'Stakeholder', 'Primary beneficiaries'),
        n('women', 'Women & Girls', 'Stakeholder', 'Reclaim water-collection time'),
        n('clinic', 'Local Clinics', 'Stakeholder', 'See reduced disease load'),
        n('emp', 'Employers', 'Stakeholder', 'Benefit from fewer sick days'),
        n('school', 'Schools', 'Stakeholder', 'Higher attendance'),
        n('disease', '−24% Disease Burden', 'Metric', 'Waterborne illness reduction'),
        n('prod', '+14M Work-days / yr', 'Metric', 'Recovered productivity'),
        n('roi', '3.6× Return', 'Metric', 'Benefit-cost ratio over 10y'),
      ],
      edges: [
        e('gov', 'util', 'FUNDS'), e('gov', 'om', 'SHOULD_FUND'), e('util', 'infra', 'BUILDS'),
        e('om', 'infra', 'SUSTAINS'), e('infra', 'hh', 'SERVES'), e('hh', 'women', 'INCLUDES'),
        e('women', 'prod', 'DRIVES'), e('infra', 'disease', 'REDUCES'), e('disease', 'clinic', 'RELIEVES'),
        e('disease', 'prod', 'ENABLES'), e('prod', 'emp', 'BENEFITS'), e('hh', 'school', 'SENDS_CHILDREN'),
        e('school', 'roi', 'CONTRIBUTES'), e('prod', 'roi', 'DRIVES'), e('disease', 'roi', 'DRIVES'),
      ],
    },
  },

  // ── 2 · Major events — cultural exposition ────────────────────────────
  {
    id: 'cultural-expo',
    scenario: 'A capital city hosts a year-long international cultural exposition. Model the GDP impact, visitor volume, and effect on hospitality and aviation over the 12-month event.',
    params: { timeHorizon: '12mo', agentCount: 2000 },
    hero: [
      { num: '+<em>1.9</em>%', label: 'GDP impact over 12 months<br><span>baseline, net of substitution</span>' },
      { num: '<em>6.4</em>M', label: 'Incremental visitors<br><span>international + domestic, event-attributed</span>' },
      { num: '+<em>28</em>%', label: 'Hospitality ADR<br><span>core-district average daily rate</span>' },
    ],
    report: {
      title: 'Economic Impact of a Year-Long International Cultural Exposition',
      subtitle: 'Case study — capital-city mega-event, 12-month horizon',
      classification: 'CONFIDENTIAL', date: 'Event brief', model: 'Multi-agent swarm × tourism input-output',
      abstract: 'A 12-month international exposition draws <strong>6.4M incremental visitors</strong> and contributes <strong>+1.9% to GDP</strong> over the event window, net of substitution. Hospitality is the primary beneficiary (core-district ADR +28%, high occupancy), followed by aviation and F&B. The effect is spatially concentrated and time-bounded; the strategic question is how much converts into durable post-event tourism demand.',
      sections: [
        { num: '1', title: 'Executive Summary: a concentrated, time-bounded demand pulse', body: `<p>A 12-month international exposition delivers a sharp, concentrated demand pulse: <strong>+1.9%</strong> of GDP over the event window, net of substitution, drawing <strong>6.4M</strong> incremental visitors. Hospitality and aviation capture most of the direct value, with food &amp; beverage and retail benefiting through the spillover.</p>
<p>The strategic question the model surfaces is not the size of the pulse but its <strong>durability</strong>: the difference between a good outcome and a transformative one is how much of the first-time visitation converts into repeat demand after the event closes.</p>
<h4>Headline findings</h4>
<ul>
<li>GDP impact <strong>+1.9%</strong> over 12 months (baseline, net of substitution).</li>
<li><strong>6.4M</strong> incremental visitors; core-district hotel ADR <strong>+28%</strong>.</li>
<li>Effect is spatially concentrated in the event corridor and fades quickly outside it.</li>
</ul>` },
        { num: '2', title: 'Situation Assessment: capacity and corridor effects', body: `<p>The host city's accommodation and transport capacity is the gating factor on throughput. In the baseline run, core-district hotels operate near capacity for extended stretches, pushing average daily rate up <strong>28%</strong> — a revenue win for operators but a constraint on how many additional visitors the city can actually absorb.</p>
<blockquote>Modelled hospitality operator: "We sold out the corridor in week three. After that, every additional visitor is either staying further out or not coming at all — the ceiling is rooms, not demand."<cite>Synthesised from hospitality + aviation agent cohorts</cite></blockquote>` },
        { num: '3', title: 'Core Findings: multipliers and spatial decay', body: `<p>Sector multipliers are healthy but decay sharply with distance from the event corridor. The benefit is real and large where it lands, and thin a few kilometres away.</p>
<div class="report-data-table"><table>
<thead><tr><th>Sector</th><th>Direct → indirect multiplier</th><th>Corridor concentration</th></tr></thead>
<tbody>
<tr><td>Hospitality</td><td>1.4 – 1.6</td><td>Very high</td></tr>
<tr><td>Aviation</td><td>1.2 – 1.4</td><td>Hub-level</td></tr>
<tr><td>Food &amp; beverage</td><td>1.1 – 1.3</td><td>High</td></tr>
<tr><td>Retail</td><td>1.0 – 1.2</td><td>Medium</td></tr>
</tbody></table></div>
<p>Net-new international visitors drive disproportionate value because they stay longer and spend across more sectors than regional day-trippers — making visitor <em>mix</em>, not just visitor count, the key variable.</p>` },
        { num: '4', title: 'Scenario Analysis', body: `<p><strong>Optimistic (+2.6%):</strong> a strong long-haul visitor mix plus cultural programming that extends average stay. <strong>Baseline (+1.9%):</strong> regional short-haul demand dominates. <strong>Pessimistic (&lt;+1%):</strong> substitution from existing tourism combines with operational strain to cap the net gain.</p>` },
        { num: '5', title: 'Risk Register', body: `<ul>
<li><strong>Substitution</strong> — likelihood high, impact high. Regional visitors reallocate existing travel budgets rather than create net-new demand; the gross number flatters the net.</li>
<li><strong>Capacity strain</strong> — likelihood medium, impact medium. Transport and accommodation bottlenecks degrade experience and cap throughput at the corridor ceiling.</li>
<li><strong>Post-event cliff</strong> — likelihood medium, impact medium. Without a conversion plan, demand reverts sharply once the event closes.</li>
</ul>` },
        { num: '6', title: 'Recommendations', body: `<ol>
<li><strong>Market for long-haul.</strong> Net-new international visitors drive the optimistic case; regional substitution does not.</li>
<li><strong>Build the conversion campaign before the close.</strong> Capture first-time visitors into repeat demand while intent is highest.</li>
<li><strong>Pre-clear capacity.</strong> Expand transport and accommodation runway ahead of peak to lift the throughput ceiling.</li>
</ol>` },
      ],
    },
    kg: {
      nodes: [
        n('gov', 'City Government', 'GovAgency', 'Hosts & funds the exposition'),
        n('org', 'Expo Organising Body', 'GovAgency', 'Runs programming & operations'),
        n('venue', 'Exposition Grounds', 'Venue', 'Primary visitor destination'),
        n('air', 'International Airport', 'Company', 'Aviation gateway, +arrivals'),
        n('hotels', 'Hospitality Sector', 'Sector', 'ADR +28%, near capacity'),
        n('fnb', 'Food & Beverage', 'Sector', 'Event-corridor demand'),
        n('retail', 'Retail', 'Sector', 'Spillover spending'),
        n('intl', 'International Visitors', 'Stakeholder', 'Net-new demand driver'),
        n('regional', 'Regional Visitors', 'Stakeholder', 'Substitution risk'),
        n('transport', 'Urban Transport', 'Asset', 'Capacity constraint'),
        n('gdp', '+1.9% GDP', 'Metric', '12-month event contribution'),
        n('vis', '6.4M Visitors', 'Metric', 'Incremental, event-attributed'),
      ],
      edges: [
        e('gov', 'org', 'DIRECTS'), e('org', 'venue', 'OPERATES'), e('venue', 'intl', 'ATTRACTS'),
        e('venue', 'regional', 'ATTRACTS'), e('air', 'intl', 'CARRIES'), e('intl', 'hotels', 'FILLS'),
        e('regional', 'hotels', 'FILLS'), e('hotels', 'gdp', 'DRIVES'), e('intl', 'fnb', 'SPENDS_AT'),
        e('fnb', 'retail', 'LINKS'), e('transport', 'venue', 'SERVES'), e('intl', 'vis', 'COUNTS'),
        e('regional', 'vis', 'COUNTS'), e('vis', 'gdp', 'DRIVES'), e('air', 'gdp', 'DRIVES'),
      ],
    },
  },

  // ── 3 · Economic inclusion — microfinance for women ───────────────────
  {
    id: 'microfinance',
    scenario: 'A microfinance and skills program reaches 100,000 women entrepreneurs. Model the effect on household income, the local economic multiplier, and new business formation.',
    params: { timeHorizon: '5y', agentCount: 2000 },
    hero: [
      { num: '+<em>34</em>%', label: 'Household income<br><span>participating households, baseline</span>' },
      { num: '<em>1.7</em>×', label: 'Local economic multiplier<br><span>spending recirculated in-community</span>' },
      { num: '+<em>58</em>K', label: 'New microbusinesses<br><span>formed over the program horizon</span>' },
    ],
    report: {
      title: 'Women\'s Economic Inclusion: A 100,000-Entrepreneur Microfinance & Skills Program',
      subtitle: 'Case study — grassroots economic development',
      classification: 'CONFIDENTIAL', date: 'Development brief', model: 'Multi-agent swarm × local-economy modelling',
      abstract: 'A combined microfinance-and-skills program reaching 100,000 women entrepreneurs raises participating household income by <strong>34%</strong>, generates a <strong>1.7× local multiplier</strong> as earnings recirculate in-community, and seeds <strong>58,000 new microbusinesses</strong>. The skills component is decisive — capital alone underperforms; pairing credit with training roughly doubles survival rates of new ventures in the simulation.',
      sections: [
        { num: '1', title: 'Executive Summary: credit plus skills, not credit alone', body: `<p>Income gains are large and broadly distributed: participating households see income rise <strong>34%</strong>. Because low-income households spend locally, a <strong>1.7×</strong> local multiplier keeps most of that gain inside the community — lifting non-participant neighbours through demand for goods and services, not just the borrowers themselves.</p>
<p>The single most important finding is that the <strong>skills component is decisive</strong>. Credit disbursed without training underperforms by a wide margin in the simulation; pairing capital with practical business training roughly doubles the 24-month survival rate of new ventures.</p>
<h4>Headline findings</h4>
<ul>
<li>Household income <strong>+34%</strong> for participants (baseline).</li>
<li>Local economic multiplier <strong>1.7×</strong> as earnings recirculate in-community.</li>
<li><strong>+58,000</strong> new microbusinesses formed over the program horizon.</li>
</ul>` },
        { num: '2', title: 'Situation Assessment: the training gap', body: `<p>Agent simulation of 100,000 women entrepreneurs, lenders, and local markets shows two distinct populations: trained borrowers who build durable micro-enterprises, and untrained borrowers who are markedly more likely to default or fold within two years. The program's realised return is therefore highly sensitive to follow-through on the skills curriculum, not to loan volume.</p>
<blockquote>Modelled program officer: "The loan opens the door. The training is what keeps the business alive past month eighteen — and it's where the income gain actually comes from."<cite>Synthesised from entrepreneur + lender agent cohorts</cite></blockquote>` },
        { num: '3', title: 'Core Findings: durability and reinvestment', body: `<p>Credit-plus-skills outperforms credit-only across every metric the model tracks, and women's control over the resulting earnings correlates with higher reinvestment in children's schooling and nutrition — a forward driver of future household productivity.</p>
<div class="report-data-table"><table>
<thead><tr><th>Metric</th><th>Credit only</th><th>Credit + skills</th></tr></thead>
<tbody>
<tr><td>24-month business survival</td><td>41%</td><td>78%</td></tr>
<tr><td>Household income gain</td><td>+12%</td><td>+34%</td></tr>
<tr><td>Default / distress rate</td><td>High</td><td>Low</td></tr>
</tbody></table></div>` },
        { num: '4', title: 'Scenario Analysis', body: `<p><strong>Optimistic (+45% income):</strong> a strong skills curriculum paired with market-linkage support that lets new businesses reach demand beyond their immediate locality. <strong>Baseline (+34%).</strong> <strong>Pessimistic (&lt;+18%):</strong> credit-only delivery with weak follow-through, producing higher default and venture failure.</p>` },
        { num: '5', title: 'Risk Register', body: `<ul>
<li><strong>Over-indebtedness</strong> — likelihood medium, impact high. Credit without training raises default and household-distress risk; loan sizing must track repayment capacity.</li>
<li><strong>Market saturation</strong> — likelihood medium, impact medium. Too many similar microbusinesses in one locality compress margins and erode the income gain.</li>
<li><strong>Skills drop-off</strong> — likelihood medium, impact high. If the training component is under-resourced, the program collapses toward the credit-only (pessimistic) case.</li>
</ul>` },
        { num: '6', title: 'Recommendations', body: `<ol>
<li><strong>Never disburse credit without skills.</strong> The training component is the difference-maker between the baseline and pessimistic outcomes.</li>
<li><strong>Add market-linkage support</strong> so new businesses reach demand beyond their immediate locality and avoid saturation.</li>
<li><strong>Sequence loan sizes</strong> to demonstrated track record to contain over-indebtedness.</li>
</ol>` },
      ],
    },
    kg: {
      nodes: [
        n('found', 'Program Funder', 'Fund', 'Capitalises the facility'),
        n('mfi', 'Microfinance Institution', 'Company', 'Disburses & services loans'),
        n('skills', 'Skills & Training Provider', 'GovAgency', 'The decisive component'),
        n('women', '100K Women Entrepreneurs', 'Stakeholder', 'Primary participants'),
        n('hh', 'Participating Households', 'Stakeholder', '+34% income'),
        n('biz', 'New Microbusinesses', 'Sector', '58K formed'),
        n('market', 'Local Markets', 'Sector', 'Where earnings recirculate'),
        n('children', 'Children / Schooling', 'Stakeholder', 'Reinvestment target'),
        n('mult', '1.7× Multiplier', 'Metric', 'Local recirculation'),
        n('income', '+34% Income', 'Metric', 'Household income lift'),
      ],
      edges: [
        e('found', 'mfi', 'FUNDS'), e('found', 'skills', 'FUNDS'), e('mfi', 'women', 'LENDS_TO'),
        e('skills', 'women', 'TRAINS'), e('women', 'biz', 'STARTS'), e('biz', 'market', 'SELLS_IN'),
        e('women', 'hh', 'SUPPORTS'), e('hh', 'income', 'GAINS'), e('hh', 'children', 'REINVESTS_IN'),
        e('market', 'mult', 'DRIVES'), e('biz', 'mult', 'DRIVES'), e('income', 'mult', 'FEEDS'),
      ],
    },
  },

  // ── 4 · Public policy — skilled residency visa ────────────────────────
  {
    id: 'residency-visa',
    scenario: 'A nation introduces a 10-year residency visa for skilled professionals. Model the net skilled inflow, the effect on FDI, and pressure on housing demand.',
    params: { timeHorizon: '5y', agentCount: 2000 },
    hero: [
      { num: '+<em>85</em>K', label: 'Net skilled inflow / year<br><span>steady state, baseline</span>' },
      { num: '+<em>1.3</em>%', label: 'FDI as share of GDP<br><span>talent-linked investment</span>' },
      { num: '+<em>4.6</em>%', label: 'Housing demand<br><span>in primary metro areas</span>' },
    ],
    report: {
      title: 'A 10-Year Skilled-Residency Visa: Labour-Market and Investment Effects',
      subtitle: 'Case study — talent-attraction policy simulation',
      classification: 'CONFIDENTIAL', date: 'Policy brief', model: 'Multi-agent swarm × labour-market modelling',
      abstract: 'A long-horizon residency visa for skilled professionals produces a net skilled inflow of <strong>~85,000 per year</strong> at steady state, lifts FDI by <strong>1.3% of GDP</strong> as firms co-locate with talent, and raises primary-metro housing demand by <strong>4.6%</strong>. The policy is a force multiplier on other investment programs — talent availability is repeatedly the binding constraint they hit — but it transmits directly into housing-cost pressure that must be managed in parallel.',
      sections: [
        { num: '1', title: 'Executive Summary: a force multiplier on every other program', body: `<p>The visa works by shifting the migration decision for skilled workers from temporary to long-term. That single change materially increases both the <strong>inflow</strong> of talent and the <strong>local investment</strong> those workers make — home purchase, business formation, long-horizon commitment. Net skilled inflow reaches <strong>~85,000/year</strong> at steady state, and FDI rises <strong>1.3% of GDP</strong> as firms co-locate with the talent pool.</p>
<p>The policy's strategic value is that it relaxes the constraint that other investment programs repeatedly hit — talent availability. But it transmits directly into housing-cost pressure that must be managed in parallel, or the political backlash caps the inflow.</p>
<h4>Headline findings</h4>
<ul>
<li>Net skilled inflow <strong>+85K/year</strong> at steady state (baseline).</li>
<li>FDI <strong>+1.3% of GDP</strong> from talent-linked co-location.</li>
<li>Primary-metro housing demand <strong>+4.6%</strong>, with rent pressure preceding new supply.</li>
</ul>` },
        { num: '2', title: 'Situation Assessment: talent and capital are complements', body: `<p>Firm agents in the simulation consistently rank talent availability among their top location factors — above headline incentives. The visa therefore unlocks investment that subsidies alone could not, because it changes what firms can actually staff. The cost shows up downstream in the housing market, where demand moves faster than supply can respond.</p>
<blockquote>Modelled employer: "We'll put the regional headquarters wherever we can hire and retain the team. A ten-year visa is what lets us promise a candidate a life here, not just a posting."<cite>Synthesised from employer + skilled-worker agent cohorts</cite></blockquote>` },
        { num: '3', title: 'Core Findings: the housing transmission', body: `<p>The benefit (talent, investment, jobs) and the cost (housing pressure) are tightly coupled. The model shows rent pressure emerging in primary metros within the first 18 months — ahead of any new supply — which is the policy's main source of political risk.</p>
<div class="report-data-table"><table>
<thead><tr><th>Indicator</th><th>Year 1</th><th>Year 3</th><th>Year 5 (steady state)</th></tr></thead>
<tbody>
<tr><td>Net skilled inflow / yr</td><td>+48K</td><td>+72K</td><td>+85K</td></tr>
<tr><td>FDI (% of GDP)</td><td>+0.4%</td><td>+0.9%</td><td>+1.3%</td></tr>
<tr><td>Primary-metro housing demand</td><td>+1.8%</td><td>+3.5%</td><td>+4.6%</td></tr>
</tbody></table></div>` },
        { num: '4', title: 'Scenario Analysis', body: `<p><strong>Optimistic (+120K/yr):</strong> family-inclusive terms and fast processing make the destination materially more attractive. <strong>Baseline (+85K/yr).</strong> <strong>Pessimistic (&lt;+40K/yr):</strong> slow processing combined with a housing-cost backlash dampens the draw and triggers political pressure to tighten the program.</p>` },
        { num: '5', title: 'Risk Register', body: `<ul>
<li><strong>Housing affordability</strong> — likelihood high, impact high. Demand outpaces supply, creating cost-of-living and political pressure that can force the program to be curtailed.</li>
<li><strong>Wage-displacement perception</strong> — likelihood medium, impact medium. Resident-worker sentiment turns negative if the benefits are not visibly shared.</li>
<li><strong>Processing friction</strong> — likelihood medium, impact medium. Slow or opaque processing erodes the destination's competitive edge against rival talent hubs.</li>
</ul>` },
        { num: '6', title: 'Recommendations', body: `<ol>
<li><strong>Pair the visa with a housing-supply program.</strong> Affordability is the policy's main failure mode; supply must lead, not lag.</li>
<li><strong>Offer family-inclusive terms and fast processing</strong> to capture the optimistic inflow.</li>
<li><strong>Communicate net job-creation</strong> visibly to manage resident-worker sentiment and sustain political support.</li>
</ol>` },
      ],
    },
    kg: {
      nodes: [
        n('gov', 'National Government', 'GovAgency', 'Issues the visa policy'),
        n('imm', 'Immigration Authority', 'GovAgency', 'Processing speed matters'),
        n('visa', '10-Year Residency Visa', 'Policy', 'The intervention'),
        n('talent', 'Skilled Professionals', 'Stakeholder', '+85K net inflow / yr'),
        n('firms', 'Employers / Firms', 'Stakeholder', 'Co-locate with talent'),
        n('fdi', 'Foreign Direct Investment', 'Sector', '+1.3% of GDP'),
        n('housing', 'Housing Market', 'Sector', '+4.6% demand, cost pressure'),
        n('residents', 'Resident Workers', 'Stakeholder', 'Sentiment risk'),
        n('inflow', '+85K Inflow / yr', 'Metric', 'Net skilled migration'),
        n('rent', 'Rent Pressure', 'Metric', 'Precedes new supply'),
      ],
      edges: [
        e('gov', 'visa', 'ENACTS'), e('gov', 'imm', 'DIRECTS'), e('imm', 'visa', 'PROCESSES'),
        e('visa', 'talent', 'ATTRACTS'), e('talent', 'firms', 'EMPLOYED_BY'), e('firms', 'fdi', 'DRIVES'),
        e('talent', 'inflow', 'COUNTS'), e('talent', 'housing', 'DEMANDS'), e('housing', 'rent', 'CAUSES'),
        e('fdi', 'firms', 'EXPANDS'), e('housing', 'residents', 'AFFECTS'), e('inflow', 'fdi', 'ENABLES'),
      ],
    },
  },

  // ── 5 · Climate & resilience — coastal adaptation ─────────────────────
  {
    id: 'climate-adaptation',
    scenario: 'A coastal region invests $3B in climate-adaptation infrastructure. Model the losses avoided by 2040, the GDP protected, and the resilient jobs created.',
    params: { timeHorizon: '15y', agentCount: 2000 },
    hero: [
      { num: '$<em>11</em>B', label: 'Losses avoided by 2040<br><span>flood & storm damage, baseline</span>' },
      { num: '+<em>2.1</em>%', label: 'Regional GDP protected<br><span>vs. no-adaptation counterfactual</span>' },
      { num: '+<em>40</em>K', label: 'Resilient jobs<br><span>construction, operations, green infrastructure</span>' },
    ],
    report: {
      title: 'Coastal Climate Adaptation: Economic Value of a $3B Resilience Program',
      subtitle: 'Case study — long-range adaptation investment',
      classification: 'CONFIDENTIAL', date: 'Resilience brief', model: 'Multi-agent swarm × climate-risk modelling',
      abstract: 'A $3B coastal-adaptation program — sea defences, drainage, nature-based buffers — avoids an estimated <strong>$11B in flood and storm losses by 2040</strong>, protects <strong>2.1% of regional GDP</strong> against the no-adaptation counterfactual, and supports <strong>~40,000 resilient jobs</strong>. The return is dominated by avoided catastrophic tail events; under a high-emissions climate path the benefit-cost ratio rises further, making the investment a hedge whose value increases with climate risk.',
      sections: [
        { num: '1', title: 'Executive Summary: a hedge whose value rises with risk', body: `<p>A $3B coastal-adaptation program — sea defences, drainage, and nature-based buffers — avoids an estimated <strong>$11B</strong> in flood and storm losses by 2040 and shields <strong>2.1%</strong> of regional GDP against the no-adaptation counterfactual. The return is dominated not by preventing routine flooding but by preventing <strong>low-probability, high-severity</strong> events — which is why the investment behaves like a hedge whose payoff increases as climate risk rises.</p>
<p>It also creates roughly <strong>40,000</strong> resilient jobs, concentrated in construction early and shifting to operations and maintenance over time.</p>
<h4>Headline findings</h4>
<ul>
<li><strong>$11B</strong> in flood/storm losses avoided by 2040 (baseline).</li>
<li><strong>+2.1%</strong> of regional GDP protected vs. no-adaptation.</li>
<li><strong>+40K</strong> resilient jobs across construction → operations.</li>
</ul>` },
        { num: '2', title: 'Situation Assessment: the tail dominates', body: `<p>Across 10,000 hazard paths, most of the modelled value comes from a small number of severe events. Routine nuisance flooding is cheap to absorb; it is the catastrophic, low-frequency storm — the one that takes a port or an industrial zone offline — that drives the loss distribution. Adaptation that protects those critical assets captures most of the benefit.</p>
<blockquote>Modelled port authority: "We don't lose money on the storms we plan for. We lose it on the one we didn't — and that single event is most of the case for the sea wall."<cite>Synthesised from port + community agent cohorts</cite></blockquote>` },
        { num: '3', title: 'Core Findings: grey, green, and co-benefits', body: `<p>Nature-based buffers (mangroves, wetlands) deliver co-benefits — fisheries, tourism, amenity — that pure grey infrastructure does not, while grey defences deliver harder protection for critical assets. A hybrid design captures both, and protecting ports and industrial zones drives the bulk of the GDP-protection figure.</p>
<div class="report-data-table"><table>
<thead><tr><th>Asset protected</th><th>Share of GDP-protection value</th><th>Best-fit defence</th></tr></thead>
<tbody>
<tr><td>Ports &amp; logistics</td><td>38%</td><td>Grey (hard)</td></tr>
<tr><td>Industrial zones</td><td>29%</td><td>Grey + drainage</td></tr>
<tr><td>Coastal communities</td><td>21%</td><td>Hybrid grey-green</td></tr>
<tr><td>Fisheries &amp; tourism</td><td>12%</td><td>Nature-based</td></tr>
</tbody></table></div>` },
        { num: '4', title: 'Scenario Analysis', body: `<p><strong>High-emissions path (BCR &gt; 5):</strong> adaptation value rises sharply as hazard frequency and severity increase — the hedge pays off most exactly when it is most needed. <strong>Baseline ($11B avoided).</strong> <strong>Low-risk path (BCR ~2):</strong> still net-positive, but the hedge pays off less.</p>` },
        { num: '5', title: 'Risk Register', body: `<ul>
<li><strong>Maladaptation / lock-in</strong> — likelihood medium, impact medium. Hard defences can shift risk down-coast or create a false sense of security that encourages over-development behind the wall.</li>
<li><strong>Maintenance decay</strong> — likelihood medium, impact high. Unmaintained defences fail precisely when they are needed; upkeep is not optional.</li>
<li><strong>Mispriced tail</strong> — likelihood medium, impact high. If the hazard model understates severe-event frequency, the program is under-built relative to true risk.</li>
</ul>` },
        { num: '6', title: 'Recommendations', body: `<ol>
<li><strong>Protect ports and industrial zones first.</strong> They carry most of the GDP-protection value per dollar.</li>
<li><strong>Favour hybrid grey-green design</strong> to capture co-benefits and avoid the lock-in risk of pure hard infrastructure.</li>
<li><strong>Fund long-term maintenance explicitly.</strong> A defence is only as good as its upkeep — budget it as a recurring line, not a one-off.</li>
</ol>` },
      ],
    },
    kg: {
      nodes: [
        n('gov', 'Regional Government', 'GovAgency', 'Funds the adaptation program'),
        n('agency', 'Coastal Resilience Agency', 'GovAgency', 'Plans & operates defences'),
        n('grey', 'Sea Defences & Drainage', 'Asset', 'Grey infrastructure'),
        n('green', 'Nature-based Buffers', 'Asset', 'Mangroves, wetlands — co-benefits'),
        n('port', 'Ports & Industrial Zones', 'Sector', 'Highest-value assets protected'),
        n('comm', 'Coastal Communities', 'Stakeholder', 'Beneficiaries'),
        n('fish', 'Fisheries & Tourism', 'Sector', 'Green-infrastructure co-benefit'),
        n('jobs', '+40K Resilient Jobs', 'Metric', 'Construction → operations'),
        n('avoided', '$11B Losses Avoided', 'Metric', 'By 2040'),
        n('gdp', '+2.1% GDP Protected', 'Metric', 'vs. no-adaptation'),
      ],
      edges: [
        e('gov', 'agency', 'DIRECTS'), e('agency', 'grey', 'BUILDS'), e('agency', 'green', 'BUILDS'),
        e('grey', 'port', 'PROTECTS'), e('green', 'comm', 'PROTECTS'), e('green', 'fish', 'SUPPORTS'),
        e('grey', 'avoided', 'DRIVES'), e('port', 'gdp', 'ANCHORS'), e('grey', 'jobs', 'CREATES'),
        e('green', 'jobs', 'CREATES'), e('avoided', 'gdp', 'PROTECTS'), e('comm', 'avoided', 'BENEFITS'),
      ],
    },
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
  const AMP = ['Sector', 'Stakeholder', 'Fund', 'Company', 'Asset', 'GovAgency', 'Policy'];
  const anchors = nodes.filter(x => AMP.includes(x.type));
  if (!anchors.length) return { nodes, edges };
  const per = Math.max(8, Math.ceil((target - nodes.length) / anchors.length));
  const satType = (t) => t === 'Stakeholder' ? 'Agent' : t === 'Sector' ? 'Firm' : t === 'Fund' ? 'Allocation' : 'Node';
  let k = 0;
  anchors.forEach((anchor) => {
    const st = satType(anchor.type);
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
