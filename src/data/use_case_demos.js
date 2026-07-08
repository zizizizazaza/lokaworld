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
import taylorSwiftReport from './reports/taylor-swift.js';
import cyberportStablecoinReport from './reports/cyberport-stablecoin.js';
import sovereignAiReport from './reports/sovereign-ai.js';
import hondurasRemittanceReport from './reports/honduras-remittance.js';
import aiWhitecollarReport from './reports/ai-whitecollar.js';
import aiLaborBuffersReport from './reports/ai-labor-buffers.js';
import sovereignAiFundsReport from './reports/sovereign-ai-funds.js';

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
    feed: [
      { name: 'Layla Haddad', handle: '@freezone_jobs', round: 14, text: 'Started at the new logistics hub in the free zone today — pay is ~18% above my last role and they\'re still hiring hard. The non-oil push is real on the ground.', up: 1840, repost: 420, sentiment: 'POSITIVE' },
      { name: 'Gulf Capital Partners', handle: '@institutional', round: 31, text: 'Holding our regional-HQ decision until 100% foreign ownership is locked. Credible, irreversible reform beats any subsidy — then the capital follows.', up: 2960, repost: 1100, sentiment: 'NEUTRAL' },
      { name: 'Omar Farouk', handle: '@sme_voice', round: 47, text: 'Every anchor contract still goes to the big players. Without a local-content mandate, SMEs like mine never get into the supply chain. The benefit isn\'t reaching us.', up: 1310, repost: 540, sentiment: 'NEGATIVE' },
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
    feed: [
      { name: 'Amina Okonkwo', handle: '@rural_water', round: 9, text: 'We got a piped connection at the house this month — no more 5am walks to the borehole. My daughters are actually making it to school on time now. #WASH', up: 1620, repost: 380, sentiment: 'POSITIVE' },
      { name: 'WASH Policy Institute', handle: '@wash_watch', round: 28, text: 'The 3.6× return holds only if O&M funding is ring-fenced. Utilities that build pipes but skip maintenance see systems degrade within 3–4 years and households revert to unsafe sources.', up: 2140, repost: 890, sentiment: 'NEUTRAL' },
      { name: 'Joseph Mwangi', handle: '@village_voice', round: 44, text: 'New tariff landed and half our village still can\'t afford the connection fee. If the water utility only wires up the households that can pay, the poorest are left exactly where they were.', up: 1180, repost: 610, sentiment: 'NEGATIVE' },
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
    feed: [
      { name: 'Priya Menon', handle: '@corridor_cafe', round: 11, text: 'Expo opened three weeks ago and our little F&B spot near the grounds is doing double the covers. Booked solid through the weekend — this is the best season we\'ve ever had. #ExpoCity', up: 1490, repost: 340, sentiment: 'POSITIVE' },
      { name: 'Tourism Board Analytics', handle: '@tourism_io', round: 30, text: 'Core-district ADR up 28% and hotels near capacity. The open question isn\'t the pulse — it\'s conversion: how much of the 6.4M first-time visitation becomes repeat demand once the expo closes.', up: 2680, repost: 970, sentiment: 'NEUTRAL' },
      { name: 'Daniel Ferreira', handle: '@offcorridor', round: 49, text: 'Everyone talks about the +1.9% GDP but my shop is 4km from the venue and I\'ve seen zero uplift — just clogged transport and pricier staff. The multiplier dies a few blocks out.', up: 1250, repost: 480, sentiment: 'NEGATIVE' },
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
    feed: [
      { name: 'Fatou Diallo', handle: '@market_mama', round: 8, text: 'Took the loan AND the bookkeeping course, and my tailoring stall is now hiring two neighbours. Household income up by a third and I\'m putting it straight into my kids\' school fees. #WomenWhoBuild', up: 1980, repost: 520, sentiment: 'POSITIVE' },
      { name: 'Grameen Development Fund', handle: '@microfin_data', round: 26, text: 'Credit-plus-skills clears credit-only on every metric we track. The 1.7× multiplier is real, but it hinges on training follow-through — untrained borrowers default or fold within two years.', up: 2260, repost: 840, sentiment: 'NEUTRAL' },
      { name: 'Ravi Sharma', handle: '@lender_view', round: 41, text: 'On the ground the skills curriculum barely showed up in half our branches — just loans pushed out to hit volume. Without training, this is debt, not empowerment, and default is climbing.', up: 940, repost: 430, sentiment: 'NEGATIVE' },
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
    feed: [
      { name: 'Dr. Elena Popov', handle: '@relocated_eng', round: 12, text: 'Just moved my whole family over on the new 10-year visa. The long horizon is what tipped it — we bought a home instead of renting short-term. Finally planning past a two-year contract.', up: 1760, repost: 460, sentiment: 'POSITIVE' },
      { name: 'Sovereign Advisory Group', handle: '@fdi_desk', round: 33, text: 'Firms rank talent availability above headline incentives, so the visa unlocks FDI subsidies alone couldn\'t. +85K/yr inflow and +1.3% GDP in FDI — but processing speed is the real throttle.', up: 2540, repost: 1010, sentiment: 'NEUTRAL' },
      { name: 'Sami Al-Rashid', handle: '@renter_metro', round: 50, text: 'Great, more skilled arrivals — and my rent in the metro just jumped again, months before any new units get built. The talent inflow is outrunning housing supply and locals are eating the cost.', up: 1420, repost: 690, sentiment: 'NEGATIVE' },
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
    feed: [
      { name: 'Marisol Reyes', handle: '@shoreline_life', round: 10, text: 'The new mangrove buffer along our stretch of coast held through last week\'s storm surge — first year in memory the fishing docks didn\'t flood. And it\'s bringing the crabs back. #Resilience', up: 1540, repost: 400, sentiment: 'POSITIVE' },
      { name: 'Coastal Risk Analytics', handle: '@resilience_lab', round: 29, text: 'Across 10,000 hazard paths, most of the $11B avoided comes from a handful of tail events. Routine flooding is cheap; it\'s the storm that takes a port offline that a hybrid grey-green design must catch.', up: 2380, repost: 920, sentiment: 'NEUTRAL' },
      { name: 'Tom Whitfield', handle: '@dockside_skeptic', round: 46, text: '$3B and the sea walls all went up around the ports and industrial zones. My neighbourhood is still on the wrong side of the drainage line — we\'re protecting cargo, not people.', up: 1090, repost: 570, sentiment: 'NEGATIVE' },
    ],
    report: climateAdaptationReport, // real generated report (./reports/climate-adaptation.js)
    kg: climateAdaptationReport.kg,
  },

  // ── 6 · Digital assets / fintech policy — HK Cyberport stablecoin hub ──
  {
    id: 'cyberport-stablecoin',
    scenario: "Hong Kong's Stablecoins Ordinance takes effect, and Cyberport is designated the anchor hub for licensed issuers and their service ecosystem. Model the impact on licensed-issuer formation, fintech employment in the cluster, and Hong Kong-settled stablecoin transaction volume over three years.",
    params: { timeHorizon: '3y', agentCount: 2000 },
    hero: [
      { num: '<em>8–12</em>', label: 'Licensed issuers<br><span>projected by end of 2027</span>' },
      { num: '+<em>15–25</em>%', label: 'Fintech employment growth<br><span>stablecoin-adjacent roles in the cluster</span>' },
      { num: '<em>12–15</em>%', label: 'Regional market share<br><span>HK-settled stablecoin volume, base case</span>' },
    ],
    feed: [
      { name: 'Cyberport Ventures', handle: '@cyberport_hub', round: 12, text: 'Two more issuers just co-located their compliance + treasury teams on-site this quarter. The anchor-hub effect is real — legal, custody and audit partners are clustering around them fast. #FintechHK', up: 1720, repost: 460, sentiment: 'POSITIVE' },
      { name: 'HK Markets Desk', handle: '@hkma_watch', round: 30, text: 'The 100% reserve backing + AML regime is what unlocks institutional flow — but the binding constraint is HKMA licensing throughput. 8–12 issuers by 2027 assumes the approval pipeline clears, not just applications piling up.', up: 2540, repost: 1010, sentiment: 'NEUTRAL' },
      { name: 'Ken Lau', handle: '@sme_fintech', round: 47, text: 'Great for the big licensed issuers in Cyberport, but the compliance bar prices out smaller fintech shops entirely. The ecosystem is consolidating around a handful of anchors — not the open cluster that was pitched.', up: 1180, repost: 520, sentiment: 'NEGATIVE' },
    ],
    report: cyberportStablecoinReport, // real generated report (./reports/cyberport-stablecoin.js)
    kg: cyberportStablecoinReport.kg,
  },

  // ── 7 · Sovereign tech / AI — Abu Dhabi $25B AI infrastructure ────────
  {
    id: 'sovereign-ai',
    scenario: 'An emirate commits $25B over seven years to build sovereign AI infrastructure — hyperscale data centers, subsidized compute for startups, and a national AI investment fund. Model the impact on data-center capacity, high-skill employment, and the digital economy\'s share of non-oil GDP.',
    params: { timeHorizon: '7y', agentCount: 2000 },
    hero: [
      { num: '<em>18.4</em>GW', label: 'AI data-center capacity<br><span>projected by 2035</span>' },
      { num: '+<em>16.6–33.3</em>K', label: 'Total jobs created<br><span>direct, indirect and induced</span>' },
      { num: '<em>11.7→18</em>%', label: 'Digital economy share<br><span>of non-oil GDP, base case</span>' },
    ],
    feed: [
      { name: 'Sara Al-Mansoori', handle: '@compute_founder', round: 13, text: 'Got our startup onto the subsidized compute tier this month — training runs that were impossible on our budget are suddenly viable. This is the single biggest unlock for local AI builders. #SovereignAI', up: 1880, repost: 510, sentiment: 'POSITIVE' },
      { name: 'Gulf Tech Capital', handle: '@gcc_vc', round: 31, text: 'The $25B is real, but the binding constraint is talent, not silicon. 18.4GW of capacity means nothing without the researchers to fill it — and every global hub is bidding for the same people. The AI fund has to buy talent density, not just data centers.', up: 2720, repost: 1080, sentiment: 'NEUTRAL' },
      { name: 'Omar Reagan', handle: '@power_grid_watch', round: 48, text: 'Nobody\'s talking about the power bill. Hyperscale AI at this scale draws gigawatts — either it crowds out the grid or we\'re quietly subsidizing energy for foreign cloud tenants. Diversification for whom?', up: 1240, repost: 590, sentiment: 'NEGATIVE' },
    ],
    report: sovereignAiReport, // real generated report (./reports/sovereign-ai.js)
    kg: sovereignAiReport.kg,
  },

  // ── 8 · Digital payments — Honduras stablecoin remittance corridors ───
  {
    id: 'honduras-remittance',
    scenario: "Stablecoin rails cut the cost of Honduras's $9B annual remittance inflows from roughly 6% to under 1%. Model the impact on household disposable income, remittance-corridor volume shifting onto stablecoin rails, and the knock-on effect on GDP.",
    params: { timeHorizon: '3y', agentCount: 2000 },
    hero: [
      { num: '<em>6→&lt;1</em>%', label: 'Remittance transfer cost<br><span>via stablecoin rails vs. incumbents</span>' },
      { num: '$<em>450–540</em>M', label: 'Retained by households / yr<br><span>fees no longer lost to intermediaries</span>' },
      { num: '<em>52–62</em>%', label: 'Corridor volume on stablecoin rails<br><span>share migrated, base case</span>' },
    ],
    feed: [
      { name: 'Doña Yolanda', handle: '@teguci_familia', round: 11, text: 'My son sends money from Houston every month — used to lose almost $40 in fees each time. Last transfer cost us under $2 and landed in minutes. That\'s a week of groceries back in our pocket. #Remesas', up: 1690, repost: 430, sentiment: 'POSITIVE' },
      { name: 'CABEI Research', handle: '@remit_econ', round: 30, text: 'On a $9B base, cutting fees from 6% to <1% retains $450–540M/yr in Honduran households — but the GDP lift only materializes if that money is spent locally, not re-dollarized into savings offshore. Local absorption is the swing variable.', up: 2410, repost: 900, sentiment: 'NEUTRAL' },
      { name: 'Marco Discua', handle: '@cash_agent_hn', round: 46, text: 'Everyone celebrates the cheap transfers, but half my village has no smartphone and the nearest cash-out point is two hours away. If stablecoin rails skip the unbanked, the savings never reach the people who need them most.', up: 1220, repost: 560, sentiment: 'NEGATIVE' },
    ],
    report: hondurasRemittanceReport, // real generated report (./reports/honduras-remittance.js)
    kg: hondurasRemittanceReport.kg,
  },

  // ── 9 · Labor & AI — white-collar automation, 4-nation policy compare ──
  {
    id: 'ai-whitecollar',
    scenario: 'AI automates 30% of white-collar work across advanced economies within five years. Model how the differing policy mixes of the United States, the United Arab Emirates, Singapore, and China shape their outcomes on GDP growth, unemployment, income inequality, and fiscal balance.',
    params: { timeHorizon: '5y', agentCount: 2000 },
    hero: [
      { num: '<em>30</em>%', label: 'White-collar work automated<br><span>across advanced economies by 2031</span>' },
      { num: '<em>4</em>', label: 'National policy paths compared<br><span>US · China · Singapore · UAE</span>' },
      { num: '<em>2.2–5.0</em>%', label: 'Divergent 2031 GDP growth<br><span>gap driven by policy mix, not tech</span>' },
    ],
    feed: [
      { name: 'Grace Tan', handle: '@sg_reskill', round: 12, text: "Singapore's SkillsFuture top-up landed — my whole team got AI-augmentation credits before the layoffs even started. Feels like the state is racing the disruption instead of cleaning up after it. #FutureOfWork", up: 1720, repost: 460, sentiment: 'POSITIVE' },
      { name: 'BrookingsLabor', handle: '@labor_econ', round: 30, text: 'The 30% automation shock is the same everywhere — what differs is absorption. UAE/Singapore front-load reskilling + fiscal space; the US leans on the market and takes a sharper inequality hit. Same technology, four very different Gini outcomes.', up: 2610, repost: 1010, sentiment: 'NEUTRAL' },
      { name: 'Marcus Reed', handle: '@midcareer_us', round: 47, text: '18 years in corporate finance and a model does my forecasting now. No national retraining scheme, COBRA runs out in months. "Productivity is up" means nothing when the gains skip the people who got displaced.', up: 1540, repost: 720, sentiment: 'NEGATIVE' },
    ],
    report: aiWhitecollarReport, // real generated report (./reports/ai-whitecollar.js)
    kg: aiWhitecollarReport.kg,
  },

  // ── 10 · Labor & AI — government buffer strategies, 4-nation compare ───
  {
    id: 'ai-labor-buffers',
    scenario: 'As AI displaces routine labor, four governments choose different buffer strategies — the United States leans on market retraining, the UAE on a sovereign AI-dividend, Singapore on wage insurance and skills subsidies, and China on state-directed reallocation. Model each approach\'s effect on structural unemployment, household income stability, and the fiscal cost per job protected over a ten-year transition.',
    params: { timeHorizon: '10y', agentCount: 2000 },
    hero: [
      { num: '<em>4</em>', label: 'Buffer strategies compared<br><span>retraining · AI-dividend · wage insurance · reallocation</span>' },
      { num: '$<em>18–28</em>K', label: 'Fiscal cost per job protected<br><span>range across the four regimes</span>' },
      { num: '<em>10</em>-yr', label: 'Transition window modelled<br><span>structural unemployment + income stability</span>' },
    ],
    feed: [
      { name: 'Wei Chen', handle: '@reallocated', round: 14, text: 'State reassigned me from back-office processing to a green-manufacturing line — no gap in pay, mandatory 3-month retrain. Blunt, but I never hit unemployment. The buffer works if you accept the state picking your next job.', up: 1610, repost: 470, sentiment: 'POSITIVE' },
      { name: 'OECD Employment', handle: '@oecd_jobs', round: 31, text: 'The four buffers trade the same coin differently: Singapore\'s wage insurance is cheapest per job protected (~$18K) but needs deep fiscal space; US market-retraining is politically easy but leaves a structural-unemployment tail. No free lunch — someone bears the transition cost.', up: 2480, repost: 960, sentiment: 'NEUTRAL' },
      { name: 'Dana Ellsworth', handle: '@retrain_gap', round: 46, text: 'The "market will retrain you" line is a fantasy at 45. Voucher covered a coding bootcamp I couldn\'t finish while working two gig jobs. A buffer that assumes you have time and savings isn\'t a buffer for the people who need it.', up: 1330, repost: 640, sentiment: 'NEGATIVE' },
    ],
    report: aiLaborBuffersReport, // real generated report (./reports/ai-labor-buffers.js)
    kg: aiLaborBuffersReport.kg,
  },

  // ── 11 · Sovereign tech / AI — $300B SWF AI allocation, 3-nation ──────
  {
    id: 'sovereign-ai-funds',
    scenario: 'Three sovereign wealth funds each commit $100B to AI over ten years — the UAE prioritizing infrastructure and energy, Singapore prioritizing talent and research, and Saudi Arabia prioritizing domestic startups and semiconductors. Model how each allocation shapes total factor productivity, high-skill employment, technology exports, and strategic autonomy over a fifteen-year horizon.',
    params: { timeHorizon: '15y', agentCount: 2000 },
    hero: [
      { num: '$<em>300</em>B', label: 'Combined SWF commitment<br><span>three funds, $100B each over 10 years</span>' },
      { num: '<em>3</em>', label: 'Allocation strategies compared<br><span>infrastructure · talent · semiconductors</span>' },
      { num: '<em>15</em>-yr', label: 'Impact horizon modelled<br><span>TFP, high-skill jobs, tech exports, autonomy</span>' },
    ],
    feed: [
      { name: 'Aisha Nakamura', handle: '@compute_uae', round: 12, text: 'UAE went all-in on data centers and cheap energy — my model-training costs here are a third of what they\'d be in Singapore. Infrastructure-first is a real moat if you have the power to spare.', up: 1720, repost: 480, sentiment: 'POSITIVE' },
      { name: 'ASEAN Macro Desk', handle: '@asean_macro', round: 30, text: 'Three $100B bets, three different theories of victory: UAE buys compute, Singapore buys brains, Saudi buys a supply chain. On a 15-yr view the talent play compounds hardest on TFP — but semiconductors are the only one that buys strategic autonomy. You can\'t have both cheaply.', up: 2610, repost: 1040, sentiment: 'NEUTRAL' },
      { name: 'Raj Menon', handle: '@fab_reality', round: 47, text: "Saudi's semiconductor push assumes you can buy a fab ecosystem with capital. You can't — TSMC took 30 years and a talent pipeline no cheque replaces. $100B risks a stranded fab and no exports if the engineers never come.", up: 1290, repost: 620, sentiment: 'NEGATIVE' },
    ],
    report: sovereignAiFundsReport, // real generated report (./reports/sovereign-ai-funds.js)
    kg: sovereignAiFundsReport.kg,
  },

  // ── 12 · Major events — Taylor Swift Eras Tour (Singapore) ────────────
  {
    id: 'taylor-swift',
    scenario: "Predict the economic impact of Taylor Swift's Eras Tour concert series in Singapore. Analyze the effects on tourism, hospitality, aviation, local businesses, and overall GDP contribution. Consider both direct and indirect economic multiplier effects across all relevant industries.",
    params: { timeHorizon: '12w', agentCount: 2000 },
    hero: [
      { num: 'S$<em>720M–1.3</em>B', label: 'GDP impact<br><span>direct + indirect, base case</span>' },
      { num: '<em>1.8–2.2</em>×', label: 'Economic multiplier<br><span>spending recirculated locally</span>' },
      { num: '+<em>1.3–2.4</em>%', label: 'Annual GDP boost<br><span>quarter of the concert series</span>' },
    ],
    report: taylorSwiftReport, // real generated report (./reports/taylor-swift.js)
    chat: [
      { re: /summary|key|finding|核心|总结/i, a: 'Headline: S$350–450M in tourism receipts, ~0.25pp of Q1 real GDP, peak hotel occupancy 92.7%. Value is concentrated in hospitality and aviation and time-bounded around the six show nights; regional exclusivity is the key driver.' },
      { re: /risk|风险|substitut|替代/i, a: 'Main risks: substitution (some regional visitors reallocate existing travel budgets), capacity strain (hotel/transport ceilings), and the one-off nature of the pulse. Durable benefit depends on converting first-time visitors.' },
      { re: /hotel|hospitality|酒店/i, a: 'Accommodation is the largest channel (~34% of receipts), with peak core-district occupancy of 92.7% and a multiplier of 1.4–1.6. International fans book multi-night packages rather than single rooms.' },
    ],
    kg: taylorSwiftReport.kg,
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
// Realistic member-name pools per anchor entity type — so amplified clusters
// read like a real world model ("Regional Development Bank", "State Broadcaster")
// instead of "FinancialInstitution Node 1". Keyed by the ontology `type`; a
// generic pool + the type name cover anything not listed.
const KG_MEMBERS = {
  GovernmentAgency: ['Ministry of Finance', 'Central Planning Authority', 'Trade & Investment Board', 'Regulatory Commission', 'Statistics Bureau', 'Customs Authority', 'Labour Ministry', 'Economic Council', 'Municipal Authority', 'Tax Authority', 'Development Fund Office', 'Industrial Zone Authority'],
  SovereignWealthFund: ['Strategic Reserve Fund', 'Infrastructure Allocation', 'Private Equity Desk', 'Public Markets Book', 'Direct Investments Unit', 'Real Assets Portfolio', 'Venture Arm', 'Co-Investment Vehicle', 'Domestic Holdings', 'Foreign Holdings'],
  FinancialInstitution: ['Central Bank', 'Regional Development Bank', 'Commercial Bank', 'Pension Fund', 'Insurance Group', 'Islamic Finance House', 'Asset Manager', 'Clearing House', 'Microfinance Lender', 'Export Credit Agency', 'Private Bank', 'Fintech Lender'],
  MediaOutlet: ['State Broadcaster', 'Financial Daily', 'Business Weekly', 'Wire Service', 'Digital News Portal', 'Trade Journal', 'Regional Newspaper', 'Public Radio', 'Analyst Newsletter', 'Sector Podcast'],
  PrivateCorporation: ['Holding Company', 'Manufacturing Group', 'Logistics Operator', 'Energy Subsidiary', 'Real Estate Developer', 'Retail Group', 'Construction Firm', 'Technology Venture', 'Trading House', 'Family Conglomerate', 'Industrial Supplier'],
  ResearchAndAdvisoryFirm: ['Economic Institute', 'Policy Think Tank', 'Ratings Agency', 'Management Consultancy', 'Market Research Group', 'University Centre', 'Data Analytics Firm', 'Strategy Advisory', 'Sector Specialist', 'Forecasting Unit'],
  MultilateralOrganization: ['Development Bank', 'Regional Cooperation Council', 'Trade Bloc Secretariat', 'UN Agency', 'Standards Body', 'Monetary Fund Mission', 'Climate Facility', 'Investment Forum'],
  TravelAndBookingPlatform: ['Booking Aggregator', 'Airline Partner', 'Hotel Group', 'Tour Operator', 'Ride-Hailing App', 'Payments Gateway', 'Loyalty Program', 'Destination Marketing Org'],
  Person: ['Policy Advisor', 'Fund Manager', 'Entrepreneur', 'Economist', 'Sector Analyst', 'Regulator', 'Investor', 'Executive', 'Researcher', 'Consultant', 'Founder', 'Board Member'],
  Organization: ['Industry Association', 'Chamber of Commerce', 'Labour Union', 'Professional Body', 'Standards Group', 'Cooperative', 'Advocacy Coalition', 'Business Network', 'Trade Guild'],
};
const KG_MEMBERS_GENERIC = ['Working Group', 'Regional Office', 'Local Chapter', 'Task Force', 'Subsidiary', 'Partner Node', 'Field Unit', 'Advisory Panel'];

// "SovereignWealthFund" → "Sovereign Wealth Fund" (spaced), for deriving readable
// fallback names when a type isn't in the pool above.
function _spaceType(t) {
  return String(t || 'Entity').replace(/([a-z\d])([A-Z])/g, '$1 $2').replace(/([A-Z]+)([A-Z][a-z])/g, '$1 $2');
}

export function densifyKG(kg, target = 480) {
  if (!kg || !Array.isArray(kg.nodes)) return kg;
  const nodes = kg.nodes.map(x => ({ ...x }));
  const edges = (kg.edges || []).map(x => ({ ...x }));
  const typeOf = (x) => x.type || (Array.isArray(x.labels) ? x.labels[0] : '') || '';
  const anchors = nodes.filter(x => typeOf(x));
  if (!anchors.length) return { nodes, edges };

  // Deterministic pseudo-random from an integer seed — keeps the graph stable
  // across renders (same case → same layout) while looking organic.
  const rand = (s) => { const x = Math.sin(s * 12.9898) * 43758.5453; return x - Math.floor(x); };

  const budget = Math.max(0, target - nodes.length);
  // Weight cluster size by the anchor's real degree — well-connected anchors
  // (hubs) grow bigger clusters, isolated ones stay small → organic sizes.
  const baseDeg = {};
  edges.forEach(e => { baseDeg[e.from] = (baseDeg[e.from] || 0) + 1; baseDeg[e.to] = (baseDeg[e.to] || 0) + 1; });
  const weight = anchors.map(a => 1 + (baseDeg[a.id] || 0));
  const wSum = weight.reduce((s, w) => s + w, 0) || 1;

  let k = 0;
  anchors.forEach((anchor, ai) => {
    const t = typeOf(anchor);
    const pool = KG_MEMBERS[t] || KG_MEMBERS_GENERIC;
    const typeLabel = _spaceType(t);
    // This anchor's share of the node budget (organic, degree-weighted).
    const per = Math.max(6, Math.round(budget * (weight[ai] / wSum)));

    const tier1 = []; // direct members off the anchor
    const tier2 = []; // second-level members hanging off tier-1 sub-hubs
    for (let i = 0; i < per; i++) {
      const id = `g${k++}`;
      // Name: cycle the real pool, appending a qualifier only when we exhaust it
      // (so the first N are clean real names, e.g. "Central Bank", "Pension Fund").
      const base = pool[i % pool.length];
      const round = Math.floor(i / pool.length);
      const name = round === 0 ? base : `${base} ${['(Regional)', '(Branch)', 'II', 'III', '(East)', '(West)'][round % 6]}`;

      // ~28% of members become second-level (attach to an existing tier-1 member
      // instead of the anchor) → a layered, branching structure, not a flat star.
      const asTier2 = tier1.length > 2 && rand(k * 3 + ai) < 0.28;
      if (asTier2) {
        const parent = tier1[Math.floor(rand(k * 7) * tier1.length)];
        nodes.push({ id, name, type: typeLabel });
        edges.push({ from: id, to: parent });
        tier2.push(id);
      } else {
        nodes.push({ id, name, type: typeLabel });
        edges.push({ from: id, to: anchor.id });
        tier1.push(id);
        // sparse intra-tier weaving for real "mesh" density (not every node)
        if (tier1.length > 3 && rand(k * 11) < 0.18) {
          edges.push({ from: id, to: tier1[Math.floor(rand(k * 13) * (tier1.length - 1))] });
        }
      }
    }
  });

  // Cross-cluster bridges between REAL anchors (labelled), scaled to graph size —
  // a handful of long-range links so clusters read as one connected world, with
  // varied endpoints rather than a single mechanical ring.
  const bridges = Math.min(anchors.length, Math.max(3, Math.round(anchors.length * 0.8)));
  for (let b = 0; b < bridges; b++) {
    const a = anchors[b % anchors.length];
    const other = anchors[Math.floor(rand(b * 17 + 1) * anchors.length)];
    if (a && other && a.id !== other.id) edges.push({ from: a.id, to: other.id, label: 'LINKS' });
  }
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
