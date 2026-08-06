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
import brexitProductivityReport from './reports/brexit-productivity.js';
import glp1EconomyReport from './reports/glp1-economy.js';
import aiDatacenterPowerReport from './reports/ai-datacenter-power.js';
import worldCup2026Report from './reports/world-cup-2026.js';
import usMacro2024Report from './reports/us-macro-2024.js';
import gold2024Report from './reports/gold-2024.js';
import wtoTrade2019Report from './reports/wto-trade-2019.js';
import tariffsIncidenceReport from './reports/tariffs-incidence.js';

// Small helper so KG authoring stays terse.
const n = (id, name, type, summary) => ({ id, name, type, summary });
const e = (from, to, label) => ({ from, to, label });

export const USE_CASE_DEMOS = [
  // ── 0 · National strategy — Gulf diversification ──────────────────────
  {
    id: 'diversification',
    heroFinding: 'Not on its own, and only at even odds. The programme moves the non-oil share of GDP <b>2.3–3.1 percentage points</b> beyond a baseline that was already growing <b>3.2%</b> a year without it, and the probability it reaches the published Vision 2030 target within five years is <b>52–71%</b> — base case <b>61%</b>. It creates <b>300,000–365,000</b> private-sector jobs, <b>68–75%</b> of them going to Saudi nationals, at <b>USD 52,000–72,000</b> of budget per job. The decisive driver is the private-sector capital response, which accounts for <b>70%</b> of outcome variance — not the size of the subsidy. Figures are scenario estimates, not forecasts.',
    methodHeadline: 'We rebuild the <b>$20B</b> programme as a live <b>500-agent</b> world model, run over <b>10 rounds</b> against a Saudi economy where the same capital stays in the sovereign portfolio.',
    methodNarrative: 'Finance and planning ministries, sector regulators, private-sector firms, investors and workers each form and revise positions as the $20B commitment unfolds. The non-oil GDP share, private-sector employment, foreign direct investment and non-oil sector growth are read off the agents\' aggregated behaviour; figures are scenario estimates grounded in the public sources cited throughout.',
    method: [
      { key: 'engine', title: 'Multi-agent simulation', status: 'active', detail: 'A LokaWorld multi-agent world model — 2,000 agents. Stakeholder agents (finance & planning ministries, sector regulators, firms, investors and workers) take positions, and the economy-wide response is rolled up from their actions. Treated as scenario evidence, not a forecast.' },
      { key: 'baseline', title: 'Counterfactual (baseline vs. program)', status: 'active', detail: 'A dual-scenario run — a no-program baseline (the economy\'s existing diversification path) and the $20B program scenario; every figure is the deviation between them.' },
      { key: 'sources', title: 'Data sources', status: 'active', detail: 'Public sovereign-diversification, FDI and labour-market sources cited in the report; IO / CGE framework.' },
    ],
    research: {
      decision: 'A Gulf government weighing a $20B, five-year program to accelerate non-oil sectors — whether the spend measurably shifts the economy off oil and pays back in jobs and investment.',
      question: 'Not how to allocate the $20B across sectors, but what the program actually moves versus not running it: how far the non-oil share of GDP shifts, how many private-sector jobs form, and how much FDI it crowds in.',
      shock: 'A $20B sovereign commitment deployed over five years to accelerate non-oil sectors.',
      baseline: 'Counterfactual = no program (the economy continues its existing diversification path). Every figure is a deviation from that baseline, not a level.',
      outcomeVars: 'Non-oil share of GDP · private-sector employment & jobs multiplier · foreign direct investment · non-oil sector growth.',
      horizonLabel: 'Over 5 years',
    },
    scenario: 'A Gulf economy commits $20B to accelerate non-oil sectors over five years. Model the impact on GDP composition, private-sector employment, and foreign direct investment.',
    params: { timeHorizon: '5y', agentCount: 500 },
    run: { agents: 500, rounds: 10 }, // real telemetry from proj_ef252ee2c063 (triple-scenario, 500 profiles)
    hero: [
      { num: '<em>61</em>%', label: 'Odds of hitting the Vision 2030 target<br><span>range 52–71% across scenarios</span>' },
      { num: '+<em>2.3–3.1</em>pp', label: 'Marginal lift to non-oil GDP share<br><span>over a baseline already growing 3.2%/yr</span>' },
      { num: '<em>68–75</em>%', label: 'New jobs going to Saudi nationals<br><span>187–234K of 300–365K total</span>' },
    ],
    feed: [
      { name: 'Layla Haddad', handle: '@freezone_jobs', round: 14, text: 'Started at the new logistics hub in the free zone today — pay is ~18% above my last role and they\'re still hiring hard. The non-oil push is real on the ground.', up: 1840, repost: 420, sentiment: 'POSITIVE' },
      { name: 'Gulf Capital Partners', handle: '@institutional', round: 31, text: 'Holding our regional-HQ decision until 100% foreign ownership is locked. Credible, irreversible reform beats any subsidy — then the capital follows.', up: 2960, repost: 1100, sentiment: 'NEUTRAL' },
      { name: 'Omar Farouk', handle: '@sme_voice', round: 47, text: 'Every anchor contract still goes to the big players. Without a local-content mandate, SMEs like mine never get into the supply chain. The benefit isn\'t reaching us.', up: 1310, repost: 540, sentiment: 'NEGATIVE' },
    ],
    outcome: {
      // The programme's MARGINAL contribution, separated from the Vision 2030
      // baseline trend — non-oil employment grows 3.2% a year without it, and
      // crediting that trend to the $20B is the easiest way to overstate it.
      metric: 'Jobs the programme creates, Saudi nationals vs expatriates',
      horizon: '5-year programme window, marginal over the Vision 2030 baseline',
      axisLabel: 'Private-sector jobs created by the programme (thousands)',
      headline: 'The programme moves the non-oil share of GDP <b>2.3–3.1 percentage points</b> beyond the trend that was already running — and it hits Vision 2030\'s target on a coin flip: <b>61%</b>.',
      headlineLabel: 'marginal effect, over 5 years',
      unit: 'k',
      unitSuffix: 'K',
      signed: false,
      barsFromZero: true,
      estimates: [
        { name: 'Jobs for Saudi nationals', lo: 187, hi: 234, primary: true },
        { name: 'Jobs for expatriates', lo: 120, hi: 145 },
      ],
      conclusion: 'The $20B programme adds <b>2.3–3.1 percentage points</b> to the non-oil share of GDP over five years — measured against a baseline in which non-oil employment was already growing <b>3.2%</b> a year without it. It creates <b>300,000–365,000</b> private-sector jobs in total, of which <b>187,000–234,000</b> (<b>68–75%</b>) go to Saudi nationals and <b>120,000–145,000</b> to expatriates, at a budget cost of <b>USD 52,000–72,000</b> per job. The probability it reaches Vision 2030\'s published non-oil target within five years is <b>52–71%</b>, base case <b>61%</b>.',
      kpis: [
        { value: '61%', label: 'Probability of hitting the Vision 2030 target', sub: 'range 52–71% across scenarios', foot: 'within 5 years · vs. published target', primary: true },
        { value: '+2.3–3.1pp', label: 'Marginal lift to non-oil GDP share', sub: 'over and above the 3.2%/yr baseline trend', foot: 'net · 5 years · vs. no-programme baseline' },
        { value: '68–75%', label: 'Share of new jobs going to Saudi nationals', sub: '187–234K of 300–365K total; expatriates take 120–145K', foot: 'the test Vision 2030 actually set' },
      ],
      details: [
        'Marginal contribution to the non-oil GDP share: <b>+2.3–3.1 percentage points</b> over five years, isolated from a baseline already growing <b>3.2%</b> annually.',
        'Total programme employment <b>300,000–365,000</b>: Saudi nationals <b>187,000–234,000</b> (<b>68–75%</b>), expatriates <b>120,000–145,000</b> (<b>25–32%</b>), at <b>USD 52,000–72,000</b> of budget per job.',
        'Probability of reaching the published Vision 2030 non-oil target within five years: <b>52–71%</b>, base case <b>61%</b>.',
        'The decisive driver is private-sector capital expenditure response, which accounts for <b>70%</b> of outcome variance — not the size of the subsidy.',
      ],
    },
    report: diversificationReport, // real generated report (./reports/diversification.js)
    chat: [
      { re: /summary|key|finding|核心|总结/i, a: 'Headline: the $20B programme moves the non-oil share of GDP 2.3–3.1 percentage points beyond a baseline that was already growing 3.2% a year without it, and the probability it reaches the published Vision 2030 target within five years is 52–71% (base case 61%). It creates 300,000–365,000 private-sector jobs, of which 187,000–234,000 (68–75%) go to Saudi nationals, at USD 52,000–72,000 of budget per job.' },
      { re: /risk|风险|downside/i, a: 'The decisive risk is the private-sector capital response, which accounts for 70% of outcome variance — more than any policy lever. Beyond that: absorption capacity in the private sector, and the fact that the baseline diversification trend continues regardless, so attributing that trend to the programme would overstate it by design.' },
      { re: /job|employment|就业|nationals/i, a: 'Total programme employment is 300,000–365,000 positions: 187,000–234,000 for Saudi nationals (68–75%, base-case midpoint 210,500) and 120,000–145,000 for expatriates (25–32%). Budget cost is USD 52,000–72,000 per job once wage subsidies and training are counted. The national-vs-expatriate split is the test Vision 2030 actually set.' },
      { re: /probability|odds|概率|target/i, a: 'Probability of reaching the published Vision 2030 non-oil target within five years: 52–71%, base case 61%. That band is driven almost entirely by how private capital responds — 70% of outcome variance — not by the size of the $20B itself.' },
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
    heroFinding: 'Only if the site earns after the gates close. The event window itself throws off <b>¥40–62B</b> in gate and prefectural tax on <b>28.2 million</b> visitors, <b>62%</b> of them from overseas — a near-term surplus. But the commitment runs a decade, and once the Expo closes the overseas share of visitors falls to <b>20–25%</b>, leaving the legacy site to generate <b>¥3–4B</b> a year to justify it. Departments inside the Prefecture disagree on whether it can: the ROI floor under debate moves from <b>1.8×</b> down to <b>1.2×</b>. Figures are scenario estimates, not forecasts.',
    methodHeadline: 'We rebuild the Expo bill as a live <b>500-agent</b> world model, run over <b>10 rounds</b> against a Kansai in 2025 with no Expo.',
    methodNarrative: 'City tourism and finance officials, hotels and airlines, F&B and transport operators, visitors and residents each form and revise positions as the year-long expo unfolds. Visitor volume, direct and indirect GDP, peak hotel occupancy and hospitality and aviation demand are read off the agents\' aggregated behaviour; figures are scenario estimates grounded in the public sources cited throughout.',
    method: [
      { key: 'engine', title: 'Multi-agent simulation', status: 'active', detail: 'A LokaWorld multi-agent world model — 2,000 agents. Stakeholder agents (city tourism & finance officials, hotels, airlines, F&B, visitors and residents) take positions, and the citywide response is rolled up from their actions. Treated as scenario evidence, not a forecast.' },
      { key: 'baseline', title: 'Counterfactual (baseline vs. expo)', status: 'active', detail: 'A dual-scenario run — a no-expo baseline (normal tourism and hospitality demand) and the year-long exposition scenario; every figure is the deviation between them.' },
      { key: 'sources', title: 'Data sources', status: 'active', detail: 'Public event-impact, tourism and hospitality-sector statistics cited in the report.' },
    ],
    research: {
      decision: 'A capital-city government weighing a year-long international cultural exposition — the visitors, activity and hospitality demand it brings, and how much is genuinely new.',
      question: 'Not how to program the expo, but what hosting it actually adds versus not hosting: visitor volume, direct + indirect GDP contribution, and the peak load it puts on hotels and aviation.',
      shock: 'A capital city hosts a year-long international cultural exposition.',
      baseline: 'Counterfactual = no expo (normal tourism and hospitality demand). Every figure is a deviation from that baseline, not a level.',
      outcomeVars: 'Visitor volume · direct + indirect GDP contribution · peak hotel occupancy · hospitality and aviation demand.',
      horizonLabel: 'Over the 12-month event',
    },
    scenario: 'A capital city hosts a year-long international cultural exposition. Model the GDP impact, visitor volume, and effect on hospitality and aviation over the 12-month event.',
    params: { timeHorizon: '12mo', agentCount: 500 },
    run: { agents: 500, rounds: 10 }, // real telemetry from proj_aef9bc9653ea (triple-scenario, 500 profiles)
    hero: [
      { num: '¥<em>40–62</em>B', label: 'Event-window tax revenue<br><span>gate + prefectural, Apr–Oct 2025</span>' },
      { num: '<em>62</em>% → <em>20–25</em>%', label: 'Overseas share of visitors<br><span>event phase vs after closure</span>' },
      { num: '¥<em>3–4</em>B/yr', label: 'What the legacy site must earn<br><span>to justify a decade-long commitment</span>' },
    ],
    feed: [
      { name: 'Priya Menon', handle: '@corridor_cafe', round: 11, text: 'Expo opened three weeks ago and our little F&B spot near the grounds is doing double the covers. Booked solid through the weekend — this is the best season we\'ve ever had. #ExpoCity', up: 1490, repost: 340, sentiment: 'POSITIVE' },
      { name: 'Tourism Board Analytics', handle: '@tourism_io', round: 30, text: 'Core-district ADR up 28% and hotels near capacity. The open question isn\'t the pulse — it\'s conversion: how much of the 6.4M first-time visitation becomes repeat demand once the expo closes.', up: 2680, repost: 970, sentiment: 'NEUTRAL' },
      { name: 'Daniel Ferreira', handle: '@offcorridor', round: 49, text: 'Everyone talks about the +1.9% GDP but my shop is 4km from the venue and I\'ve seen zero uplift — just clogged transport and pricier staff. The multiplier dies a few blocks out.', up: 1250, repost: 480, sentiment: 'NEGATIVE' },
    ],
    outcome: {
      metric: 'Where the visitor spending comes from — only non-Kansai arrivals are net-new',
      horizon: 'over the 12-month event',
      axisLabel: 'Share of visitors by origin (%) — event phase vs after closure',
      headline: 'A large demand pulse, narrowly captured — the expo\'s visitor and GDP surge concentrates in hospitality and aviation.',
      headlineLabel: 'base case',
      unit: 'pct',
      signed: false,
      barsFromZero: true,
      estimates: [
        { name: 'Overseas share, event phase', lo: 62, hi: 62, primary: true },
        { name: 'Overseas share, after closure', lo: 20, hi: 25 },
      ],
      conclusion: 'The event window returned <b>¥40–62B</b> in gate and prefectural tax on <b>28.2 million</b> visitors, <b>62%</b> of them from overseas. After closure that overseas share falls to <b>20–25%</b>, leaving the Yumeshima site to earn <b>¥3–4B</b> a year to justify a decade-long commitment — and the internal ROI floor has already been renegotiated from <b>1.8×</b> toward <b>1.2×</b>. A near-term surplus concentrated in hospitality and aviation.',
      kpis: [
        { value: '¥40–62B', label: 'Event-window tax revenue', sub: 'gate and prefectural tax, April–October 2025', foot: 'gross · event phase · vs. no-Expo baseline', primary: true },
        { value: '62% → 20–25%', label: 'Overseas share of visitors, event vs after closure', sub: 'only non-Kansai arrivals are net-new to the region', foot: 'the variable the legacy case rests on' },
        { value: '¥3–4B / yr', label: 'What the legacy site must earn', sub: 'ROI floor under debate: 1.8× down to 1.2×', foot: 'over a 10-year horizon' },
      ],
      details: [
        'Event-window tax revenue <b>¥40–62B</b> (gate plus prefectural) on <b>28.2 million</b> visitors, April–October 2025.',
        'Overseas share of visitors <b>62%</b> during the event, falling to <b>20–25%</b> after closure — only non-Kansai arrivals are net-new to the region.',
        'The Yumeshima legacy site must generate <b>¥3–4B</b> a year in ancillary revenue to justify the decade-long commitment.',
        'Internal ROI floor under debate has moved from <b>1.8×</b> to a proposed <b>1.2×</b> — the Prefecture is already renegotiating its own test.',
      ],
    },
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
    heroFinding: 'It bought the talent, and the residents already there paid part of the bill. Skilled inflow ran <b>2.8×</b> the baseline rate, adding <b>40,000–60,000</b> professionals a year beyond a counterfactual growing <b>2–3%</b> annually, and the visa cohort put <b>USD 18.2B</b> into property. Over the same window prime Dubai rents rose <b>34%</b> from their Q4-2021 base and Abu Dhabi <b>19%</b> — a cost carried by expatriate residents without the visa. Federal talent targets and emirate affordability constraints remain unreconciled. Figures are scenario estimates, not forecasts.',
    methodHeadline: 'We rebuild the 2022 expansion as a live <b>496-agent</b> world model, run over <b>10 rounds</b> against a UAE where only the pre-2022 regime existed.',
    methodNarrative: 'Immigration and investment authorities, employers and multinational firms, skilled migrants, investors and gateway-city residents each form and revise positions as the visa is introduced. Net skilled inflow, foreign direct investment and gateway-city housing prices are read off the agents\' aggregated behaviour; figures are scenario estimates grounded in the public sources cited throughout.',
    method: [
      { key: 'engine', title: 'Multi-agent simulation', status: 'active', detail: 'A LokaWorld multi-agent world model — 2,000 agents. Stakeholder agents (immigration & investment authorities, employers, skilled migrants, investors and residents) take positions, and the economy-wide response is rolled up from their actions. Treated as scenario evidence, not a forecast.' },
      { key: 'baseline', title: 'Counterfactual (baseline vs. visa)', status: 'active', detail: 'A dual-scenario run — a no-visa baseline (existing migration and investment paths) and the 10-year residency-visa scenario; every figure is the deviation between them.' },
      { key: 'sources', title: 'Data sources', status: 'active', detail: 'Public skilled-migration, FDI and gateway-city housing statistics cited in the report.' },
    ],
    research: {
      decision: 'A national government weighing a 10-year residency visa for skilled professionals — the talent and investment it draws, and the housing pressure it creates.',
      question: 'Not how to design the visa tiers, but what introducing it actually changes versus not: net skilled inflow, the FDI it accelerates, and the pressure it puts on gateway-city housing.',
      shock: 'A nation introduces a 10-year residency visa for skilled professionals.',
      baseline: 'Counterfactual = no long-term skilled-residency visa (existing migration and investment paths). Every figure is a deviation from that baseline, not a level.',
      outcomeVars: 'Net skilled inflow · foreign direct investment · greenfield FDI · gateway-city housing prices.',
      horizonLabel: 'Over 5 years',
    },
    scenario: 'A nation introduces a 10-year residency visa for skilled professionals. Model the net skilled inflow, the effect on FDI, and pressure on housing demand.',
    params: { timeHorizon: '5y', agentCount: 500 },
    run: { agents: 496, rounds: 10 }, // real telemetry from proj_53992ed44646 (triple-scenario, 496 profiles from a 500 target)
    hero: [
      { num: '<em>2.8</em>×', label: 'Skilled inflow vs baseline<br><span>+40,000–60,000 a year over a 2–3% base</span>' },
      { num: '+<em>34</em>% / +<em>19</em>%', label: 'Prime rents, Dubai / Abu Dhabi<br><span>from the Q4-2021 base</span>' },
      { num: 'USD <em>18.2</em>B', label: 'Property bought by the visa cohort<br><span>capital the expansion anchored</span>' },
    ],
    feed: [
      { name: 'Dr. Elena Popov', handle: '@relocated_eng', round: 12, text: 'Just moved my whole family over on the new 10-year visa. The long horizon is what tipped it — we bought a home instead of renting short-term. Finally planning past a two-year contract.', up: 1760, repost: 460, sentiment: 'POSITIVE' },
      { name: 'Sovereign Advisory Group', handle: '@fdi_desk', round: 33, text: 'Firms rank talent availability above headline incentives, so the visa unlocks FDI subsidies alone couldn\'t. +85K/yr inflow and +1.3% GDP in FDI — but processing speed is the real throttle.', up: 2540, repost: 1010, sentiment: 'NEUTRAL' },
      { name: 'Sami Al-Rashid', handle: '@renter_metro', round: 50, text: 'Great, more skilled arrivals — and my rent in the metro just jumped again, months before any new units get built. The talent inflow is outrunning housing supply and locals are eating the cost.', up: 1420, repost: 690, sentiment: 'NEGATIVE' },
    ],
    outcome: {
      metric: 'What the visa bought vs what it cost the residents already there',
      horizon: 'cumulative · 5–10 years',
      axisLabel: 'Rent increase from the Q4-2021 base (%), by emirate',
      headline: 'Talent and capital come in, higher rents follow — the visa accelerates FDI but adds real pressure on gateway-city housing.',
      headlineLabel: 'greenfield FDI, base case',
      unit: 'pct',
      signed: false,
      barsFromZero: true,
      estimates: [
        { name: 'Prime Dubai rents', lo: 34, hi: 34, primary: true },
        { name: 'Abu Dhabi rents', lo: 19, hi: 19 },
      ],
      conclusion: 'The expansion drew skilled inflow at <b>2.8×</b> the baseline rate — <b>+40,000–60,000</b> professionals a year over a counterfactual already growing <b>2–3%</b> annually — and anchored <b>USD 18.2B</b> of property purchases by the visa cohort. The cost lands on residents without the visa: prime rents rose <b>34%</b> in Dubai and <b>19%</b> in Abu Dhabi from the Q4-2021 base. Pressure on gateway-city housing.',
      kpis: [
        { value: '2.8×', label: 'Skilled inflow vs the baseline rate', sub: '+40,000–60,000 professionals a year over a 2–3% baseline', foot: 'net-new · annual · vs. pre-2022 regime', primary: true },
        { value: '+34% / +19%', label: 'Prime rents, Dubai / Abu Dhabi', sub: 'from the Q4-2021 base, borne by residents without the visa', foot: 'cumulative · vs. Q4-2021' },
        { value: 'USD 18.2B', label: 'Property bought by the visa cohort', sub: 'the capital the expansion anchored', foot: 'cumulative · vs. baseline' },
      ],
      details: [
        'Skilled inflow <b>2.8×</b> the baseline rate: <b>+40,000–60,000</b> professionals a year over a counterfactual already growing <b>2–3%</b> annually; annual flow <b>60,000–90,000</b> in the base case.',
        'Prime rents rose <b>34%</b> in Dubai and <b>19%</b> in Abu Dhabi from the Q4-2021 base — reported by emirate, never as a single national average.',
        'Visa cohort property deployment <b>USD 18.2B</b>; skilled professionals were <b>40–50%</b> of total Golden Visa issuances.',
        'Rent effects attributable to visa demand are separated from the wider 2022–2026 Dubai property cycle, which was rising for its own reasons.',
      ],
    },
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
    methodHeadline: 'We rebuild the hub decision as a live <b>495-agent</b> world model, run over <b>10 rounds</b> against a no-hub / status-quo counterfactual.',
    scenario: 'For the Hong Kong government: what building Cyberport into a regulated stablecoin & fintech hub actually brings the city — firms, revenue, talent, jobs and settlement — versus a no-hub / status-quo counterfactual',
    params: { timeHorizon: '3y', agentCount: 500 },
    run: { agents: 504, rounds: 10 }, // real telemetry from proj_a857ade6e0a7 (triple-scenario, 504 profiles from a 500 target)
    // ── Government-lens run (proj_91041a83a29d) — real figures below ──
    heroFinding: 'On current evidence, probably not — <b>35–60%</b> by August 2028. The report sets its own bar rather than leaving \"cluster\" undefined: at least <b>5</b> licensed issuers, about <b>120</b> local full-time staff across issuer compliance and the law, audit and custody firms around them, and <b>HKD 30–143M</b> a year in combined licence fees and profits tax. Against that bar the observed record is thin — <b>2</b> licensed issuers as of April 2026 and a <b>5.6%</b> approval rate across 36 formal applications. What decides it is whether issuers put real operations in Hong Kong or merely book regional business through it. Figures are scenario estimates, not forecasts.',
    research: {
      decision: 'The Hong Kong government, weighing public support and regulatory access for a Cyberport stablecoin/fintech hub — what the development brings the city, and on what conditions.',
      question: 'Not how to design the licensing regime, but what building the hub actually adds versus not building it: how many firms locate real functions here, how much revenue and taxable activity, how much talent and settlement — and does it reach a self-sustaining cluster?',
      shock: 'Cyberport designated a regulated stablecoin & fintech hub under the Stablecoins Ordinance (in force 1 Aug 2025), on a base of ~2,200 Cyberport community companies and 400+ start-ups.',
      baseline: 'Counterfactual = no-hub / status quo (the ordinance and Cyberport exist, but without the dedicated hub build-out). Every figure is a deviation from that baseline, not a level.',
      outcomeVars: 'Firms formed vs relocated with local functions · gross activity & GDP contribution · specialist talent inflow · net FTE jobs · HK-settled stablecoin volume & regional share · odds of a self-sustaining cluster.',
      horizonLabel: 'To 2027 + long-run cluster effect',
    },
    methodNarrative: 'We instantiate a <b>495-agent</b> world model of the actors in this decision — HKMA and Hong Kong government bodies, Cyberport and Invest Hong Kong, licensed issuers, professional-service firms and talent — and run it over <b>10 rounds</b> against a no-hub / status-quo counterfactual, letting each agent form and revise positions as the hub build-out unfolds. Firm formation, taxable activity, talent, jobs and settlement volume are read off the agents\' aggregated behaviour; figures are scenario estimates grounded in the public sources cited throughout.',
    method: [
      { key: 'engine', title: 'Engine', status: 'active', detail: 'Multi-agent world model — 504 autonomous agents over 10 rounds, forward projection.' },
      { key: 'baseline', title: 'Baseline vs. hub', status: 'active', detail: 'Dual-scenario run — a no-hub / status-quo counterfactual and the hub scenario; every figure is the deviation between them.' },
      { key: 'sources', title: 'Data sources', status: 'active', detail: 'HKMA stablecoin-issuer regulatory regime; Cyberport 2024/25 Annual Report and CEO report; public fintech-cluster evidence cited in the report.' },
    ],
    hero: [
      { num: '<em>35–60</em>%', label: 'Odds the hub becomes self-sustaining<br><span>by August 2028</span>' },
      { num: '<em>5</em> issuers · <em>120</em> staff', label: 'The bar the report sets itself<br><span>plus HKD 30–143M a year in fees and tax</span>' },
      { num: '<em>2</em> · <em>5.6</em>%', label: 'Licensed so far, and the approval rate<br><span>observed as of April 2026 — real data</span>' },
    ],
    feed: [
      { name: 'Cyberport Ventures', handle: '@cyberport_hub', round: 12, text: 'Two more issuers just co-located their compliance + treasury teams on-site this quarter. The anchor-hub effect is real — legal, custody and audit partners are clustering around them fast. #FintechHK', up: 1720, repost: 460, sentiment: 'POSITIVE' },
      { name: 'HK Markets Desk', handle: '@hkma_watch', round: 30, text: 'The 100% reserve backing + AML regime is what unlocks institutional flow — but the binding constraint is HKMA licensing throughput. 8–12 issuers by 2027 assumes the approval pipeline clears, not just applications piling up.', up: 2540, repost: 1010, sentiment: 'NEUTRAL' },
      { name: 'Ken Lau', handle: '@sme_fintech', round: 47, text: 'Great for the big licensed issuers in Cyberport, but the compliance bar prices out smaller fintech shops entirely. The ecosystem is consolidating around a handful of anchors — not the open cluster that was pitched.', up: 1180, repost: 520, sentiment: 'NEGATIVE' },
    ],
    outcome: {
      metric: 'The self-sustaining bar vs what has actually been licensed',
      headline: 'Real local jobs and activity — but the hub pays off only if it reaches a self-sustaining cluster, which is far from certain.',
      horizon: 'within 36 months, vs licensing without a dedicated Cyberport hub',
      axisLabel: 'Licensed issuers — the bar required vs the number actually licensed',
      unit: 'other',
      unitSuffix: ' issuers',
      barsFromZero: true,
      light: true, // cd-doc light panel — use the light chart palette
      estimates: [
        { name: 'Licensed issuers required to self-sustain', lo: 5, hi: 5, primary: true },
        { name: 'Licensed as of April 2026 (observed)', lo: 2, hi: 2 },
      ],
      conclusion: 'The hub crosses its self-sustaining threshold with <b>35–60%</b> probability by August 2028. The threshold is stated rather than left vague: at least <b>5</b> licensed issuers, roughly <b>120</b> local full-time staff spread across issuer compliance teams and the law, audit and custody firms around them, and combined annual licence fees and profits tax of <b>HKD 30–143M</b>. Measured against that bar, the observed record is thin — <b>2</b> licensed issuers as of April 2026, from 36 formal applications at a <b>5.6%</b> approval rate. The decisive variable is whether issuers place genuine operations in Hong Kong or merely book regional business through a Hong Kong entity; <b>30–40%</b> are expected to take the booking route first. Figures are scenario estimates, not forecasts.',
      kpis: [
        { value: '35–60%', label: 'Probability the hub becomes self-sustaining', sub: 'by August 2028, against the bar the report defines below', foot: 'net · 36 months · vs. licensing without a hub', primary: true },
        { value: '5 issuers · 120 staff', label: 'The self-sustaining bar', sub: 'plus HKD 30–143M a year in licence fees and profits tax', foot: 'the threshold being tested, stated not assumed' },
        { value: '2 licensed · 5.6%', label: 'Observed record as of April 2026', sub: '2 issuers licensed; 5.6% approved across 36 formal applications', foot: 'real data, not simulated' },
      ],
      findings: [
        { n: '01', title: 'The bar is stated, not assumed', body: 'Rather than leaving cluster formation undefined, the run fixes a testable threshold: <b>5</b> licensed issuers, about <b>120</b> local full-time staff, and <b>HKD 30–143M</b> a year in licence fees plus profits tax. That is the point at which ecosystem employment stabilises, Cyberport leasing becomes recurrent, and tax contribution justifies the regulatory investment.' },
        { n: '02', title: 'Licensing velocity is far below the bar', body: 'As of April 2026 Hong Kong had <b>2</b> licensed issuers — 2 in the nine months since the Ordinance took effect — against 36 formal applications approved at a <b>5.6%</b> rate. Reaching 5 issuers by August 2028 requires the pace to change, which is why the probability sits at <b>35–60%</b> rather than higher.' },
        { n: '03', title: 'Local operations versus regional booking decides it', body: 'The pivot is whether issuers staff real functions in Hong Kong or route regional business through a Hong Kong entity for regulatory convenience. An estimated <b>30–40%</b> take the booking route first. Registrations and settlement volume can both rise without the local substance the threshold measures.' },
      ],
      distribution: {
        winLabel: 'Counts as a genuine gain',
        loseLabel: 'Does not, by itself, prove it',
        winners: [
          'Local operating functions — treasury, compliance, engineering, custody, risk',
          'Net-new jobs and taxable profits booked in Hong Kong',
          'Hong Kong-linked settlement infrastructure with persistent demand',
        ],
        losers: [
          'Company registrations or licences on their own',
          'Gross token transfer volume (routing / booking without local substance)',
          'Relocation announcements without local functions actually placed',
        ],
      },
      details: [
        'Self-sustaining threshold: at least <b>5</b> licensed issuers, about <b>120</b> local full-time staff, and <b>HKD 30–143M</b> a year in combined licence fees and profits tax.',
        'Probability of crossing that threshold by August 2028: <b>35–60%</b>, driven by HKMA enforcement credibility and Cyberport hub commitment.',
        'Observed baseline: <b>2</b> licensed issuers as of April 2026, from 36 formal applications at a <b>5.6%</b> approval rate — 2 issuers in the 9 months since the Ordinance took effect.',
        'An estimated <b>30–40%</b> of issuers book regional business through Hong Kong before placing local operations; only the latter counts toward the threshold.',
      ],
    },
    report: cyberportStablecoinReport, // real generated report (./reports/cyberport-stablecoin.js)
    kg: cyberportStablecoinReport.kg,
  },

  // ── 7 · Sovereign tech / AI — Abu Dhabi $25B AI infrastructure ────────
  {
    id: 'sovereign-ai',
    methodHeadline: 'We rebuild the <b>$25B</b> funding decision as a live <b>481-agent</b> world model, run over <b>10 rounds</b> against a no-program counterfactual.',
    scenario: 'For a national government weighing whether to commit $25B of sovereign capital to an AI buildout — data centers, subsidized compute, a national AI fund — the gross activity it generates, and whether the public return covers the commitment by 2031',
    params: { timeHorizon: '7y', agentCount: 500 },
    run: { agents: 481, rounds: 10 }, // real telemetry from proj_e8300ebb0a37 (dual-scenario, 481 profiles from a 480 target)
    heroFinding: 'No — not on its own books. Coverage comes in at <b>0.62–0.71</b> by 2031, and it only approaches break-even when value captured offshore is counted as a return. Of the incremental activity the commitment generates, <b>USD 9.8–11.4B</b> stays inside Abu Dhabi while <b>USD 5.7–6.8B</b> accrues offshore. Split into three pools that must not be blended: portfolio gains <b>USD 15.8–19.2B</b> held by the investment vehicle, fiscal receipts <b>USD 5.2–7.1B</b> available to the emirate budget, and the remainder captured by foreign partners and chip vendors. Figures are scenario estimates, not forecasts.',
    research: {
      decision: 'A national government deciding whether to commit $25B of sovereign capital — plus recurring compute subsidies — to an AI buildout (hyperscale data centers, subsidized compute, a national AI fund), before fiscal coverage, talent and power capacity are demonstrated.',
      question: 'For that decision: how much gross activity, GDP and jobs does the program add, and does the public return cover the $25B commitment and its subsidies by 2031?',
      shock: '$25B sovereign-capital commitment plus recurring compute subsidies over the buildout, toward a 2031 horizon.',
      baseline: 'Counterfactual = no program. Every figure — including the fiscal test — is a deviation from that baseline, and the capital commitment and recurring subsidy are counted as fiscal costs.',
      outcomeVars: 'Gross incremental activity (direct + indirect) · GDP contribution · net fiscal position & coverage ratio · payback period · binding constraints (talent, power).',
      horizonLabel: 'Through 2031 + long-run structural effect',
    },
    methodNarrative: 'We instantiate a <b>481-agent</b> world model of the actors in this decision — finance, energy, labor, education, industry and regulatory bodies, plus firms and talent — and run it over <b>10 rounds</b> against a no-program counterfactual, with the capital commitment and recurring subsidy counted in the fiscal test. Activity, GDP, jobs and the fiscal position are read off the agents\' aggregated behaviour; figures are scenario estimates grounded in the public sources cited throughout.',
    method: [
      { key: 'engine', title: 'Engine', status: 'active', detail: 'Multi-agent world model — 481 autonomous agents over 10 rounds, forward projection.' },
      { key: 'baseline', title: 'Baseline vs. program', status: 'active', detail: 'Dual-scenario run — a no-program counterfactual and the $25B program; every figure is the deviation, with the commitment and subsidy counted as fiscal costs.' },
      { key: 'sources', title: 'Data sources', status: 'active', detail: 'Public sovereign-AI, fiscal and energy-capacity sources cited in the report; IO / CGE / Monte-Carlo framework.' },
    ],
    hero: [
      { num: '<em>0.62–0.71</em>', label: 'Coverage ratio by 2031<br><span>counting only returns that stay in the emirate</span>' },
      { num: 'USD <em>9.8–11.4</em>B', label: 'Activity that stays inside Abu Dhabi<br><span>against USD 5.7–6.8B accruing offshore</span>' },
      { num: '<em>8–15</em>GW', label: 'Installed compute by 2031<br><span>70–130 TWh a year — the payback linchpin</span>' },
    ],
    feed: [
      { name: 'Sara Al-Mansoori', handle: '@compute_founder', round: 13, text: 'Got our startup onto the subsidized compute tier this month — training runs that were impossible on our budget are suddenly viable. This is the single biggest unlock for local AI builders. #SovereignAI', up: 1880, repost: 510, sentiment: 'POSITIVE' },
      { name: 'Gulf Tech Capital', handle: '@gcc_vc', round: 31, text: 'The $25B is real, but the binding constraint is talent, not silicon. 18.4GW of capacity means nothing without the researchers to fill it — and every global hub is bidding for the same people. The AI fund has to buy talent density, not just data centers.', up: 2720, repost: 1080, sentiment: 'NEUTRAL' },
      { name: 'Omar Reagan', handle: '@power_grid_watch', round: 48, text: 'Nobody\'s talking about the power bill. Hyperscale AI at this scale draws gigawatts — either it crowds out the grid or we\'re quietly subsidizing energy for foreign cloud tenants. Diversification for whom?', up: 1240, repost: 590, sentiment: 'NEGATIVE' },
    ],
    outcome: {
      metric: 'What lands inside Abu Dhabi vs what accrues offshore, through 2031',
      headline: 'Plenty of gross activity, but no clear fiscal payback — the <b>$25B</b> buildout doesn\'t demonstrably cover its cost within the decade.',
      horizon: 'through 2031, vs a no-program counterfactual',
      axisLabel: 'Incremental activity by where it lands, USD (through 2031) — scenario estimate, not a forecast',
      unit: 'usdM',
      signed: false,
      barsFromZero: true,
      light: true,
      exhibitLabel: 'Exhibit 1',
      exhibitNote: 'Of the incremental activity, <b>USD 9.8–11.4B</b> lands inside the emirate against <b>USD 5.7–6.8B</b> offshore. Counting only what stays, coverage of the <b>USD 25B</b> commitment is <b>0.62–0.71</b> by 2031 — the ratio reaches break-even only if offshore capture is credited as a return.',
      exhibitSource: 'Source · Loka multi-agent simulation (proj_e830 · 481 agents / 10 rounds) · IO + CGE + Monte-Carlo · three-pool accounting',
      estimates: [
        { name: 'Stays inside the emirate', lo: 9800, hi: 11400, primary: true },
        { name: 'Accrues offshore', lo: 5700, hi: 6800 },
      ],
      conclusion: 'The commitment does not cover itself on its own books by 2031: coverage is <b>0.62–0.71</b>, reaching break-even only when offshore value capture is counted. The three return pools stay separate by design — portfolio gains <b>USD 15.8–19.2B</b>, fiscal receipts <b>USD 5.2–7.1B</b>, and value captured by foreign partners and chip vendors — because blending them is what turns a shortfall into an apparent break-even. Installed compute reaches <b>8–15 GW</b> by 2031, drawing <b>70–130 TWh</b> a year, and electricity cost is the binding constraint on payback timing alongside high-skill employment density. Figures are scenario estimates, not forecasts.',
      kpis: [
        { value: '0.62–0.71', label: 'Coverage ratio by 2031', sub: 'counting only returns that stay inside the emirate', foot: 'net · through 2031 · vs. portfolio counterfactual', primary: true },
        { value: 'USD 9.8–11.4B', label: 'Incremental activity that stays in Abu Dhabi', sub: 'against USD 5.7–6.8B that accrues offshore', foot: 'gross · through 2031 · vs. baseline' },
        { value: '8–15 GW', label: 'Installed compute by 2031', sub: '70–130 TWh a year; electricity cost is the binding constraint', foot: 'the linchpin on payback timing' },
      ],
      findings: [
        { n: '01', title: 'Coverage falls short on the emirate own books', body: 'Counting only returns that stay in Abu Dhabi, coverage of the <b>USD 25B</b> commitment reaches <b>0.62–0.71</b> by 2031. The ratio approaches break-even only when value captured by foreign partners and chip vendors is credited as a return — a different question from whether the emirate got its money back.' },
        { n: '02', title: 'Three pools, kept apart on purpose', body: 'Portfolio gains of <b>USD 15.8–19.2B</b> sit with the investment vehicle; fiscal receipts of <b>USD 5.2–7.1B</b> are what actually reaches the emirate budget; the remainder is captured offshore. Of the incremental activity generated, <b>USD 9.8–11.4B</b> stays inside Abu Dhabi against <b>USD 5.7–6.8B</b> that accrues elsewhere.' },
        { n: '03', title: 'Electricity is the binding constraint on payback', body: 'Installed compute reaches <b>8–15 GW</b> by 2031, drawing <b>70–130 TWh</b> a year. Power cost, together with high-skill employment density and data-centre lease revenue, governs payback timing — not the headline size of the commitment.' },
      ],
      distribution: {
        winLabel: 'Where the upside shows',
        loseLabel: 'What is not established',
        winners: [
          'Activity retained inside the emirate — <b>USD 9.8–11.4B</b> through 2031',
          'Portfolio gains held by the investment vehicle — <b>USD 15.8–19.2B</b>',
          'Jobs, FDI and productivity gains from the buildout',
        ],
        losers: [
          'Coverage on the emirate own books — only <b>0.62–0.71</b> by 2031',
          'Payback — <b>8–15 years</b>, beyond 2031 in part of the range',
          'Binding constraints — talent formation and power capacity, not capital',
        ],
      },
      details: [
        'Coverage of the <b>USD 25B</b> commitment: <b>0.62–0.71</b> by 2031 counting only returns retained in the emirate; break-even only if offshore capture is credited.',
        'Three return pools kept separate: portfolio gains <b>USD 15.8–19.2B</b>, fiscal receipts to the emirate budget <b>USD 5.2–7.1B</b>, remainder to foreign partners and chip vendors.',
        'Incremental activity splits <b>USD 9.8–11.4B</b> inside Abu Dhabi against <b>USD 5.7–6.8B</b> offshore.',
        'Installed compute <b>8–15 GW</b> by 2031 at <b>70–130 TWh</b> a year; electricity cost and high-skill employment density are the binding constraints on payback.',
      ],
    },
    report: sovereignAiReport, // real generated report (./reports/sovereign-ai.js)
    kg: sovereignAiReport.kg,
  },

  // ── 8 · Digital payments — Honduras stablecoin remittance corridors ───
  {
    id: 'honduras-remittance',
    methodHeadline: 'We rebuild the corridor shift as a <b>2,000-agent</b> world model, run against the incumbent <b>~6%</b>-cost corridor as counterfactual.',
    methodNarrative: 'Central-bank and finance policymakers, remittance-sending households, incumbent money-transfer operators, stablecoin providers and cash-out agents each form and revise positions as the rails shift. Household disposable income retained, the corridor volume migrated onto stablecoin rails and the GDP knock-on are read off the agents\' aggregated behaviour; figures are scenario estimates grounded in the public sources cited throughout.',
    method: [
      { key: 'engine', title: 'Multi-agent simulation', status: 'active', detail: 'A LokaWorld multi-agent world model — 2,000 agents. Stakeholder agents (policymakers, remittance-sending households, incumbent operators, stablecoin providers and cash-out agents) take positions, and the corridor-wide response is rolled up from their actions. Treated as scenario evidence, not a forecast.' },
      { key: 'baseline', title: 'Counterfactual (baseline vs. stablecoin rails)', status: 'active', detail: 'A dual-scenario run — an incumbent-corridor baseline (~6% transfer cost) and the sub-1% stablecoin-rails scenario; every figure is the deviation between them.' },
      { key: 'sources', title: 'Data sources', status: 'active', detail: 'Public remittance-cost and corridor-volume data (e.g. World Bank Remittance Prices Worldwide) cited in the report.' },
    ],
    research: {
      decision: 'A policymaker weighing stablecoin rails for Honduras\'s $9B in annual remittances — what households keep when transfer cost falls from ~6% to under 1%, and the wider effect.',
      question: 'Not how to build the rails, but what moving remittances onto them actually changes versus the incumbent corridor: household income retained, how much volume migrates, and the knock-on GDP effect.',
      shock: 'Stablecoin rails cut the cost of Honduras\'s $9B annual remittance inflows from roughly 6% to under 1%.',
      baseline: 'Counterfactual = incumbent remittance corridor at ~6% cost. Every figure is a deviation from that baseline, not a level.',
      outcomeVars: 'Household disposable income retained · transfer cost · corridor volume migrated to stablecoin rails · GDP knock-on.',
      horizonLabel: 'Over 3 years',
    },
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
    outcome: {
      metric: 'Remittance transfer cost — before vs. after',
      horizon: 'at scale · 3-year adoption',
      axisLabel: 'Cost of sending remittances, % of amount sent',
      headline: 'A direct income win for households — cheaper rails keep hundreds of millions a year at home and pull most of the corridor onto stablecoin rails.',
      headlineLabel: 'stablecoin rails vs. incumbents',
      unit: 'pct',
      signed: false,
      barsFromZero: true,
      estimates: [
        { name: 'Incumbent rails', lo: 6, hi: 6, primary: true },
        { name: 'Stablecoin rails', lo: 0.9, hi: 0.9 },
      ],
      conclusion: 'Cutting transfer cost from <b>~6% to under 1%</b> keeps <b>$450–540M/yr</b> in Honduran households (up to $1.08B in the bull case) and migrates 52–62% of the corridor onto stablecoin rails.',
      kpis: [
        { value: '6→<1%', label: 'Transfer cost', sub: 'stablecoin vs. incumbent rails', primary: true },
        { value: '$450–540M/yr', label: 'Retained by households', sub: 'up to $1.08B (bull case)' },
        { value: '52–62%', label: 'Corridor migrated', sub: 'onto stablecoin rails' },
      ],
      details: [
        'On <b>$9B</b> of annual inflows (25.7% of GDP), the fee cut retains <b>$450–540M/yr</b> for households (up to $1.08B in the bull case).',
        'The GDP lift only materialises if funds are spent locally rather than re-dollarised offshore — local absorption is the swing variable.',
        'The unbanked last mile caps how far the savings reach; cash-out access is the binding constraint.',
      ],
    },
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

  // ── 12 · Major events — Taylor Swift Eras Tour (host cities, backtested) ─
  {
    id: 'taylor-swift',
    methodHeadline: 'We rebuild the bid decision as a live <b>502-agent</b> world model, run over <b>10 rounds</b> against a no-concert counterfactual.',
    scenario: 'For a host-city government / tourism board weighing whether to compete for and support a Taylor Swift Eras Tour stop — the net-new spending and tax it generates, the public cost it must carry, and whether it pays for itself',
    params: { timeHorizon: '4w', agentCount: 500 },
    run: { agents: 501, rounds: 10 }, // real telemetry from proj_34d368d6fa32 (triple-scenario, 501 profiles from a 500 target)
    heroFinding: 'Up to <b>SGD 47–58M</b> — that is the largest grant the six shows could have repaid out of twelve months of genuinely new government revenue, and the repayment probability is <b>62%</b>. Regional Southeast Asian arrivals did the work: they drove <b>68%</b> of the new government revenue, which is what the exclusivity was bought for. Keep the pools apart — promoters, airlines and venue operators captured <b>SGD 156–189M</b>, none of which reaches the public purse. Figures are scenario estimates, not forecasts.',
    research: {
      decision: 'A host-city government / tourism board deciding whether to compete for and support a Taylor Swift Eras Tour stop — incentives, policing, transit — and on what fiscal terms.',
      question: 'For that decision: how much genuinely new spending and tax does a stop bring the city, what public support does it require, and does the tax it generates cover that cost?',
      shock: 'A multi-night Eras Tour stop, four-week event window, backtested against observed host-city data (e.g. the LA six-night ~$320M GDP benchmark).',
      baseline: 'Counterfactual = the same host city and period with no concert. Every figure is a deviation from that baseline, not a level.',
      outcomeVars: 'Net-new visitor spending (after diverted local leisure) · incremental tax receipts · public support cost · net fiscal position & coverage ratio · where the spend lands.',
      horizonLabel: 'Four-week event window',
    },
    methodNarrative: 'We instantiate a <b>502-agent</b> world model of the actors in this decision — municipal finance and tourism officials, venues, hotels and F&B, transport, visitors and residents — and run it over <b>10 rounds</b> against a no-concert counterfactual, backtested against observed Eras Tour data. Net-new spending, tax and public cost are read off the agents\' aggregated behaviour; figures are scenario estimates grounded in the public sources cited throughout.',
    method: [
      { key: 'engine', title: 'Engine', status: 'active', detail: 'Multi-agent world model — 502 autonomous agents over 10 rounds, forward projection.' },
      { key: 'baseline', title: 'Baseline vs. concert', status: 'active', detail: 'Dual-scenario run — a no-concert counterfactual and the concert scenario; every figure is the deviation, net of diverted local leisure.' },
      { key: 'sources', title: 'Data sources', status: 'active', detail: 'Observed Eras Tour host-city data incl. the California Center for Jobs & the Economy LA impact benchmark; public fiscal sources cited in the report.' },
    ],
    outcome: {
      metric: 'The break-even grant vs what the private side captured',
      horizon: 'four-week event window, vs a no-concert counterfactual',
      axisLabel: 'Deviation from no-concert baseline (USD millions) — scenario estimate, not a forecast',
      unit: 'sgdM',
      signed: false,
      barsFromZero: true,
      light: true,
      exhibitLabel: 'Exhibit 1',
      exhibitNote: 'The largest grant twelve months of new government revenue could repay is <b>SGD 47–58M</b>; the six shows in fact recovered <b>60–75%</b> of their cost. Set against that, promoters, airlines and venue operators captured <b>SGD 156–189M</b> — a separate pool that never reaches the public purse, and the reason a single \"economic impact\" figure flatters the decision.',
      exhibitSource: 'Source · Loka multi-agent simulation (proj_34d3 · 501 agents / 10 rounds) · IO + CGE + Monte-Carlo · out-of-country spend only',
      estimates: [
        { name: 'Break-even grant (what public revenue could repay)', lo: 47, hi: 58, primary: true },
        { name: 'Captured by promoters, airlines and venues', lo: 156, hi: 189 },
      ],
      conclusion: 'Six shows could have repaid a grant of at most <b>SGD 47–58M</b> out of twelve months of genuinely new government revenue, and on the base case they recovered <b>60–75%</b> of what was spent — repayment probability <b>62%</b>. The exclusivity did what it was bought to do: regional Southeast Asian arrivals from Malaysia, Indonesia, Thailand and the Philippines produced <b>68%</b> of the new government revenue, while long-haul markets underperformed at <b>38%</b> of incremental visitation against a <b>55%</b> forecast. Promoters, airlines and venue operators captured <b>SGD 156–189M</b> in a pool that is not government revenue and must not be added to it. Figures are scenario estimates, not forecasts.',
      kpis: [
        { value: 'SGD 47–58M', label: 'Largest grant the new revenue could repay', sub: 'repayment probability 62%; the six shows recovered 60–75% of cost', foot: 'net · 12 months · vs. no-Eras-stop baseline', primary: true },
        { value: '68%', label: 'Share of new government revenue from regional arrivals', sub: 'Malaysia, Indonesia, Thailand and the Philippines — what exclusivity bought', foot: 'net-new · out-of-country only' },
        { value: 'SGD 156–189M', label: 'Captured by promoters, airlines and venue operators', sub: 'a separate pool — none of it reaches the public purse', foot: 'gross · not government revenue' },
      ],
      findings: [
        { n: '01', title: 'Solve for the grant, do not assume it', body: 'The grant Singapore paid was never officially confirmed, so the useful output is the ceiling: <b>SGD 47–58M</b> is the largest grant twelve months of new government revenue could have repaid. On the base case the six shows recovered <b>60–75%</b> of their cost, with a repayment probability of <b>62%</b>.' },
        { n: '02', title: 'Regional exclusivity is what produced the revenue', body: 'Arrivals from Malaysia, Indonesia, Thailand and the Philippines generated <b>68%</b> of the new government revenue — precisely the diversion the exclusivity was bought to create. Long-haul markets underperformed, contributing <b>38%</b> of incremental visitation against a <b>55%</b> forecast.' },
        { n: '03', title: 'The private pool is not the public pool', body: 'Promoters, airlines and venue operators captured <b>SGD 156–189M</b>. It is real economic activity and it is not government revenue; adding the two into one \"economic impact\" number is what makes a break-even call look like a windfall.' },
      ],
      distribution: {
        winLabel: 'Who captures the upside',
        loseLabel: 'What it cost, and what does not count',
        winners: [
          'Promoters, airlines and venue operators — <b>SGD 156–189M</b>, none of it public revenue',
          'Accommodation, F&amp;B and transport around the National Stadium — the concentrated six-night pulse',
          'Regional fans who avoided long-haul travel to see the tour',
        ],
        losers: [
          'The public purse — recovered only <b>60–75%</b> of the grant within twelve months',
          'Competing regional stops — Malaysia, Indonesia, Thailand and the Philippines gave up the arrivals',
          'Long-haul forecast — <b>38%</b> of incremental visitation against a <b>55%</b> assumption',
        ],
      },
      details: [
        'Break-even grant <b>SGD 47–58M</b> — the largest a twelve-month window of new government revenue could repay; observed recovery <b>60–75%</b> of cost, repayment probability <b>62%</b>.',
        'Regional Southeast Asian arrivals produced <b>68%</b> of new government revenue; long-haul delivered <b>38%</b> of incremental visitation against a <b>55%</b> forecast.',
        'Promoters, airlines and venue operators captured <b>SGD 156–189M</b> — tracked as a separate pool, never added to government revenue.',
        'Only out-of-country spending on accommodation, F&amp;B and entry counts as net-new; resident spending is treated as diverted, not additional.',
      ],
    },
    hero: [
      { num: 'SGD <em>47–58</em>M', label: 'Largest grant the new revenue could repay<br><span>repayment probability 62%</span>' },
      { num: '<em>68</em>%', label: 'New government revenue from regional arrivals<br><span>what the exclusivity was bought for</span>' },
      { num: 'SGD <em>156–189</em>M', label: 'Captured by promoters, airlines and venues<br><span>a separate pool from the public purse</span>' },
    ],
    report: taylorSwiftReport, // real generated report (./reports/taylor-swift.js)
    chat: [
      { re: /summary|key|finding|核心|总结/i, a: 'Headline: SGD 47–58M is the largest grant that twelve months of genuinely new government revenue could have repaid, and the six shows recovered 60–75% of their cost (repayment probability 62%). Regional Southeast Asian arrivals drove 68% of the new government revenue — the exclusivity worked as intended. Promoters, airlines and venue operators captured a separate SGD 156–189M that never reaches the public purse.' },
      { re: /risk|风险|substitut|替代/i, a: 'Main risks: long-haul underperformance (38% of incremental visitation against a 55% forecast), resident spending being counted as net-new when it is diverted from other local leisure, and the grant figure itself never having been officially confirmed — which is why the model solves for the break-even ceiling instead of assuming an amount.' },
      { re: /grant|break-?even|补贴/i, a: 'The break-even grant is SGD 47–58M. Above that ceiling, twelve months of new government revenue cannot repay the outlay. Note this counts only revenue reaching the Singapore government — the SGD 156–189M captured by promoters, airlines and venues is a separate pool and is deliberately excluded.' },
    ],
    kg: taylorSwiftReport.kg,
  },

  // ── 13 · Trade policy — UK–EU post-Brexit productivity (TCA) ───────────
  {
    id: 'brexit-productivity',
    scenario: 'Model the long-run effect of the UK–EU post-Brexit trade regime (TCA) relative to remaining in the EU, following the OBR methodology. Report long-run productivity/GDP, import and export volumes, business investment, and the fiscal impact — benchmarked against NIESR, Goldman Sachs, and NBER estimates.',
    params: { timeHorizon: '15y', agentCount: 2000 },
    run: { agents: 200, rounds: 10 }, // real telemetry from proj_ec5d3b442a60
    outcome: {
      metric: 'Long-run productivity loss by scenario',
      horizon: 'long-run · 15-year horizon',
      axisLabel: 'UK productivity vs. remaining in the EU (%)',
      headline: 'A win for local activity, a wash for the public purse — the tax a stop raises barely covers its public cost.',
      headlineLabel: 'base case (status quo)',
      unit: 'pct',
      estimates: [
        { name: 'Bull — deal deepens', lo: -2, hi: -2 },
        { name: 'Base — status quo', lo: -4, hi: -4, primary: true },
        { name: 'Bear — divergence', lo: -6, hi: -6 },
      ],
      conclusion: 'Leaving the EU costs the UK about <b>−4% of long-run productivity</b> — permanently smaller output — driven by non-tariff barriers, not tariffs.',
      kpis: [
        { value: '−4%', label: 'Long-run productivity', sub: 'bull −2% · bear −6%', primary: true },
        { value: '−15%', label: 'UK–EU trade volume', sub: 'imports & exports' },
        { value: '−12–18%', label: 'Business investment', sub: 'vs. staying in the EU' },
      ],
      details: [
        'Productivity loss by scenario: bull (deal deepens) <b>−2%</b>, base (status quo) <b>−4%</b>, bear (divergence) <b>−6%</b>.',
        'The mechanism is <b>non-tariff barriers</b>, not tariffs — UK–EU imports and exports each fall ~15%.',
        'Business investment runs 12–18% below the remain counterfactual; the drag compounds over the 15-year horizon.',
      ],
    },
    hero: [
      { num: '−<em>4</em>%', label: 'Long-run productivity<br><span>vs. EU-membership counterfactual (OBR)</span>' },
      { num: '−<em>15</em>%', label: 'UK–EU trade volume<br><span>imports & exports, long-run</span>' },
      { num: '<em>15</em>-yr', label: 'Impact horizon modelled<br><span>productivity, trade & fiscal to 2041</span>' },
    ],
    feed: [
      { name: 'UK Manufacturing Forum', handle: '@mfg_floor', round: 12, text: 'Plant closures aren\'t theoretical any more — they\'re happening on our lines now. The OBR\'s −4% productivity call matches what customs friction and lost EU supply chains cost us every week.', up: 1680, repost: 470, sentiment: 'NEGATIVE' },
      { name: 'Trade Economics Desk', handle: '@tca_watch', round: 30, text: 'The −4% central estimate is the average of 13 studies; NIESR says 5–6%, Goldman 8%, NBER 6–8%. The mechanism is the same everywhere: non-tariff barriers, not tariffs, are what raise trade costs.', up: 2510, repost: 990, sentiment: 'NEUTRAL' },
      { name: 'Sofia Marchetti', handle: '@eu_mkt_access', round: 46, text: 'As someone whose career depends on EU market access, the visa and cabotage friction is a daily tax. The macro number is −4%; on the ground it\'s cancelled contracts and slower everything.', up: 1240, repost: 560, sentiment: 'NEGATIVE' },
    ],
    report: brexitProductivityReport, // real generated report (./reports/brexit-productivity.js)
    kg: brexitProductivityReport.kg,
  },

  // ── 14 · Health & consumer economy — GLP-1 mass adoption ───────────────
  {
    id: 'glp1-economy',
    scenario: 'Model the economic impact of mass GLP-1 weight-loss-drug adoption — the effect on grocery and food-system spending and on U.S. GDP, across the 6-month adoption shock, a 5-year at-scale phase, and the long-run productivity horizon.',
    params: { timeHorizon: '5y', agentCount: 2000 },
    run: { agents: 500, rounds: 10 }, // real telemetry from proj_d709808734f9
    outcome: {
      metric: 'GLP-1 adoption by 2031',
      horizon: '5-year horizon · by 2031',
      axisLabel: 'Share of U.S. adult population on GLP-1 by 2031 (%)',
      headline: '16–20%',
      headlineLabel: 'Base case (50% probability)',
      unit: 'pct',
      signed: false,
      estimates: [
        { name: 'Bear (25%)', lo: 10, hi: 14 },
        { name: 'Base (50%)', lo: 16, hi: 20, primary: true },
        { name: 'Bull (25%)', lo: 22, hi: 26 },
      ],
      conclusion: 'Mass GLP-1 adoption trims grocery spending <b>5.3–6%</b> yet lifts long-run U.S. GDP about <b>+0.4%</b> — a food-system headwind that nets out as a productivity gain.',
      kpis: [
        { value: '12.4%', label: 'U.S. adults on GLP-1 (2026)', sub: '→ 16–20% by 2031 (base)', primary: true },
        { value: '−5.3–6%', label: 'Grocery spend, first 6 months', sub: '−8.6% for high-income households' },
        { value: '+0.4%', label: 'Long-run U.S. GDP uplift', sub: 'productivity + healthcare savings' },
      ],
      details: [
        'Food-system revenue faces a <b>$28–29B</b> reallocation away from food (a <b>$12–18B</b> hit to affected categories); processed, calorie-dense snacks bear the steepest cuts.',
        'Healthcare savings reach <b>~$65.9B</b>, against drug costs of ~$7.5B — the GDP uplift runs through recovered productivity plus lower obesity costs (obesity drags GDP ~4.4% today).',
        'The cut is uneven: high-income households cut grocery <b>8.6%</b> vs 5.3–6% for middle-income; spend reallocates toward fresh and services rather than disappearing.',
        'Adoption speed is the swing factor — gated by Medicare/Medicaid coverage and oral formulations; the base case reaches 16–20% of U.S. adults by 2031 (bull 22–26%, bear 10–14%).',
      ],
    },
    hero: [
      { num: '−<em>5.3–6</em>%', label: 'Grocery spend cut<br><span>within 6 months of GLP-1 start</span>' },
      { num: '+<em>0.4</em>%', label: 'Long-run U.S. GDP uplift<br><span>productivity + healthcare savings</span>' },
      { num: '<em>12.4</em>%', label: 'U.S. population on GLP-1<br><span>by 2026, up from 5.8% in 2024</span>' },
    ],
    feed: [
      { name: 'Grocery & CPG Desk', handle: '@shelf_watch', round: 11, text: 'The −5.3 to −6% grocery cut in the first six months is landing hardest on processed, calorie-dense categories — some seeing double-digit contraction. Portfolio pivot toward fresh and premium is no longer optional.', up: 1720, repost: 480, sentiment: 'NEGATIVE' },
      { name: 'Health Economics Desk', handle: '@glp1_econ', round: 30, text: 'Gross food-system headwind is real, but net the story is a ~0.4% GDP uplift: recovered productivity plus healthcare savings against obesity\'s 4.4% drag and $173B annual burden. The swing variable is coverage.', up: 2480, repost: 960, sentiment: 'NEUTRAL' },
      { name: 'Marcus Bell', handle: '@midincome_user', round: 45, text: 'Middle-income GLP-1 user here: my food costs dropped (great) but the equity gap is real — high-income households cut 8.6% while lower-income access is gated by price and insurance. Not everyone gets the same deal.', up: 1310, repost: 590, sentiment: 'NEUTRAL' },
    ],
    report: glp1EconomyReport, // real generated report (./reports/glp1-economy.js)
    kg: glp1EconomyReport.kg,
  },

  // ── 15 · Tech infrastructure — AI data-center buildout & the grid ──────
  {
    id: 'ai-datacenter-power',
    scenario: 'Model the 2026–2031 global AI data-center buildout — the cumulative capex bill and the power-demand load it places on the grid, across capex, power demand (GW), grid share, and household electricity-cost effects.',
    params: { timeHorizon: '5y', agentCount: 2000 },
    run: { agents: 500, rounds: 10 }, // real telemetry from proj_04b157e6e775
    outcome: {
      metric: 'Global data-center power demand by 2030',
      horizon: 'by 2030 · from ~280 GW today',
      axisLabel: 'Installed data-center power demand by 2030 (GW), from ~280 GW today',
      headline: '550–600 GW',
      headlineLabel: 'Base case, by 2030',
      unit: 'gw',
      unitSuffix: ' GW',
      signed: false,
      estimates: [
        { name: 'Bear', lo: 420, hi: 480 },
        { name: 'Base', lo: 550, hi: 600, primary: true },
        { name: 'Bull', lo: 620, hi: 680 },
      ],
      conclusion: 'The AI buildout\'s real bottleneck is the grid: power demand more than doubles to <b>620–680 GW</b> by 2030, hitting <b>15–20% of peak demand</b> — capital is easy, electricity isn\'t.',
      kpis: [
        { value: '$7.6–8.1T', label: 'Cumulative AI capex', sub: 'through 2030', primary: true },
        { value: '280→620–680GW', label: 'Data-center power demand', sub: '2023 → 2030' },
        { value: '15–20%', label: 'Share of peak grid', sub: 'leading jurisdictions' },
      ],
      details: [
        'Power demand by 2030: bear <b>420–480 GW</b>, base <b>550–600 GW</b>, bull <b>620–680 GW</b> (from ~280 GW today).',
        '<b>$602B</b> in hyperscaler capex in 2026 alone; the marginal dollar increasingly funds power and transmission, not just chips.',
        'The binding constraint shifts from capital to the grid; household electricity costs rise where load outpaces new supply.',
      ],
    },
    hero: [
      { num: '$<em>7.6–8.1</em>T', label: 'Cumulative AI data-center capex<br><span>through 2030, global sector</span>' },
      { num: '<em>280→620–680</em>', label: 'Data-center power demand (GW)<br><span>2023 → 2030, baseline forecast</span>' },
      { num: '<em>15–20</em>%', label: 'Share of peak grid demand<br><span>by 2030, leading jurisdictions</span>' },
    ],
    feed: [
      { name: 'Grid Strategy Desk', handle: '@grid_watch', round: 12, text: 'Global data-center load roughly doubles to 620–680 GW by 2030 and hits 15–20% of peak grid demand in leading markets. The binding constraint has shifted from capital to interconnection — you can finance a campus faster than you can power it.', up: 1780, repost: 500, sentiment: 'NEUTRAL' },
      { name: 'Utility Equity Analyst', handle: '@ratepayer_view', round: 31, text: 'The equity issue is being overlooked in the AI enthusiasm. Where load outpaces new supply, households eat the electricity-cost pass-through while the tax breaks flow to hyperscalers. Grid-cost allocation is the real fight.', up: 1420, repost: 640, sentiment: 'NEGATIVE' },
      { name: 'Infra Capital Desk', handle: '@supercycle', round: 45, text: '$7.6–8.1T of capex through 2030 — $600B+ in 2026 alone. This is a financing transition as much as a compute race; the marginal dollar increasingly funds power and transmission, not just chips.', up: 2360, repost: 910, sentiment: 'NEUTRAL' },
    ],
    report: aiDatacenterPowerReport, // real generated report (./reports/ai-datacenter-power.js)
    kg: aiDatacenterPowerReport.kg,
  },

  // ── 16 · Major events — FIFA World Cup 2026 (US · Canada · Mexico) ─────
  {
    id: 'world-cup-2026',
    scenario: 'Vancouver has hosted its seven FIFA World Cup 2026 matches at BC Place, a stadium that already existed — so the public bill is operations, security and transport rather than venue construction. For the City of Vancouver and the Province of British Columbia: how much genuinely new tax revenue the matches generate, how that compares with the public cost each level committed, and how much of any gain outlasts the tournament',
    params: { timeHorizon: '52w', agentCount: 500 },
    run: { agents: 501, rounds: 10 }, // real telemetry from proj_c5b241517004 (dual-scenario; 501 profiles instantiated from a 500 target)
    // ── Vancouver municipal-finance run (proj_8c3bb67ac758) — real figures ──
    // The finding that carries the page: the official coverage ratio is a
    // blended provincial+municipal number, and blending is what hides the
    // municipal hole. Kept in the hero because it is the answer to the card's
    // question ("does the tax cover the bill?") — no, and less than advertised.
    heroFinding: 'No — and not close. Accommodation tax (the 2.5% Major Events MRDT), property tax and business-licence fees are the three instruments the City can actually levy, and together they recover an estimated <b>CAD 75–130M</b> of the <b>CAD 320–338M</b> committed — a coverage ratio of <b>23–32%</b> over the 36-month window, leaving a structural gap of <b>CAD 216–260M</b>. How wide that gap really is turns on one contested number: departments inside City Hall assume displacement anywhere from <b>8–12%</b> to <b>35–45%</b>. Figures are scenario estimates, not forecasts.',
    // 01 · Research question & approach — frames the decision question, the
    // shock, the counterfactual baseline, and the NARROW outcome variables.
    research: {
      decision: 'The City of Vancouver and the Province of British Columbia accounting for what they committed to host seven matches — and what they can tell taxpayers came back.',
      question: 'Does the genuinely new tax revenue the matches generate cover the public cost each level of government committed — and does any gain outlast the tournament?',
      shock: 'Seven FIFA World Cup 2026 fixtures at BC Place, Vancouver · tournament window June–July 2026 · stadium already built, so the public bill is operations, security and transport rather than venue construction.',
      baseline: 'Measured against what Vancouver\'s economy would have done in 2026 without the matches. Every figure below is a deviation from that, not a level.',
      outcomeVars: 'Public cost committed, by level of government · genuinely new tax receipts, municipal vs provincial vs federal · activity retained after displacement and leakage · durable vs temporary jobs · coverage ratio and payback period · who captures the gain.',
      horizonLabel: 'Tournament window + 36-month revenue realisation',
    },
    // 02 · Method — a one-line conclusion headline + a quieter description
    // (MGI/OWID "title + note" structure). Honest: only what the run did.
    methodHeadline: 'We rebuild Vancouver\'s hosting bill as a live <b>501-agent</b> world model, run over <b>10 rounds</b> against a 2026 Vancouver without the matches.',
    methodNarrative: 'City of Vancouver finance, engineering, police and parks departments, the BC Ministry of Finance, PavCo as stadium operator, hoteliers and residents each form and revise positions as the accounting unfolds. Tax additionality, retained activity and the coverage ratio are read off the agents\' aggregated behaviour — scenario estimates grounded in the public sources cited throughout, not forecasts.',
    // 02 · Method — only what this run actually did (status:'active').
    method: [
      { key: 'engine', title: 'Multi-agent simulation', status: 'active', detail: 'A LokaWorld multi-agent world model — 500 agents over 10 rounds. Stakeholder agents (City finance and line departments, BC Ministry of Finance, PavCo, hoteliers, residents) take positions, and the government-wide stance is rolled up from their actions. Treated as scenario evidence, not a forecast.' },
      { key: 'baseline', title: 'Counterfactual (no-matches Vancouver)', status: 'active', detail: 'A triple-scenario run against a 2026 Vancouver with no matches; every figure is the deviation, after stripping spending that would have occurred anyway. Because BC Place already existed, venue construction is excluded from the public bill by construction.' },
      { key: 'io', title: 'Input–Output analysis', status: 'active', detail: 'Traces direct tournament demand through local supplier and sector linkages to separate direct from indirect activity — while, on its own, not eliminating crowd-out.' },
      { key: 'cge', title: 'CGE modelling', status: 'active', detail: 'A computable general-equilibrium layer captures price, wage, labour, capital and inter-regional substitution — underpinning the retained-activity estimate rather than a simple multiplier.' },
      { key: 'mc', title: 'Monte Carlo uncertainty', status: 'active', detail: 'Propagates uncertainty in attendance, visitor origin, substitution, displacement, leakage and public costs into the bull / base / bear ranges and the coverage-ratio range.' },
      { key: 'sources', title: 'Data sources', status: 'active', detail: 'Parliamentary Budget Officer filings on federal support, BC government cost-projection releases, City of Vancouver fiscal reporting, and CBC / Business in Vancouver coverage — all cited inline in the report.' },
    ],
    outcome: {
      metric: 'Do new provincial + municipal tax receipts cover what the two governments committed?',
      horizon: '36-month revenue realisation, vs a 2026 Vancouver without the matches',
      axisLabel: 'Deviation from a no-matches Vancouver 2026 (CAD millions) — scenario estimate, not a forecast',
      unit: 'cadM',
      signed: false,
      barsFromZero: true,
      light: true, // paper-themed case page — use the light chart palette
      exhibitLabel: 'Exhibit 1',
      exhibitNote: 'The three municipal instruments recover <b>23–32%</b> of what the City committed, leaving a structural gap of <b>CAD 216–260M</b>. Accommodation tax is the largest of the three and also the most exposed to displacement — the assumption the City\'s own units disagree on most.',
      exhibitSource: 'Source · Loka multi-agent simulation (proj_c5b2 · 500 agents / 10 rounds) · IO + CGE + Monte-Carlo',
      estimates: [
        { name: 'Municipal tax revenue (accommodation + property + licence)', lo: 75, hi: 130 },
        { name: "City of Vancouver's committed cost", lo: 320, hi: 338, primary: true },
      ],
      headline: 'Three municipal tax instruments cover <b>23–32%</b> of the <b>CAD 320–338M</b> the City committed — a structural gap of <b>CAD 216–260M</b> over 36 months.',
      conclusion: 'Municipal tax revenue of an estimated <b>CAD 75–130M</b> over the 36-month window stands against the <b>CAD 320–338M</b> the City of Vancouver committed — a coverage ratio of <b>23–32%</b>, leaving <b>CAD 216–260M</b> that accommodation, property and business-licence taxes cannot close. The width of that estimate is driven by one contested assumption: displacement, which the City\'s Finance Department puts at <b>8–12%</b>, Audit &amp; Risk Management at <b>18–22%</b>, and Revenue Projections at <b>35–45%</b>. Figures are scenario estimates, not forecasts.',
      // Six-requirement KPIs — each foot carries net · timeframe · vs-baseline.
      kpis: [
        { value: '23–32%', label: 'Municipal coverage ratio (tax revenue ÷ committed cost)', sub: 'accommodation + property + business licence, against CAD 320–338M', foot: 'net · 36 months · vs. no-matches baseline', primary: true },
        { value: 'CAD 216–260M', label: 'Structural funding gap', sub: 'what the three municipal instruments cannot close', foot: 'net · 36 months · vs. baseline' },
        { value: '8–12% vs 35–45%', label: 'Displacement assumption, Finance vs Revenue Projections', sub: 'Audit &amp; Risk sits between them at 18–22%', foot: 'the widest single driver of the coverage range' },
      ],
      // Three numbered findings — analyst register: each = a number + the mechanism.
      findings: [
        { n: '01', title: 'Three instruments cannot close a CAD 320–338M commitment', body: 'Accommodation tax (the 2.5% Major Events MRDT), property tax and business-licence revenue together recover an estimated <b>CAD 75–130M</b> over 36 months against the City\'s <b>CAD 320–338M</b> commitment — a coverage ratio of <b>23–32%</b> and a structural gap of <b>CAD 216–260M</b>. The gap is not a timing problem the three instruments eventually solve; it is a capacity ceiling.' },
        { n: '02', title: 'The City disagrees with itself about displacement by a factor of four', body: 'Finance assumes displacement of <b>8–12%</b>, Audit &amp; Risk Management <b>18–22%</b>, and Revenue Projections <b>35–45%</b> — "for every CAD 100M in potential accommodation tax growth, approximately CAD 35–45M flows elsewhere." That single unresolved assumption, not model noise, is what makes the coverage estimate a range instead of a number.' },
        { n: '03', title: 'The most exposed instrument is also the largest', body: 'Accommodation tax is the biggest of the three revenue streams and the one most sensitive to displacement and leakage. Observed pressure is already visible: hotel bookings during the tournament period ran <b>20%</b> below the prior year, against a revenue model that assumed an event-driven uplift.' },
      ],
      // Distribution layer — who captures the upside vs who carries the public cost.
      distribution: {
        winLabel: 'Who captures the upside',
        loseLabel: 'Who carries the public cost',
        winners: [
          'Downtown Vancouver hospitality and retail — incremental spending concentrates in the core',
          'Senior governments — provincial and federal tax bases are broader and less exposed to displacement',
          'FIFA and commercial rights-holders — tournament revenue, with FIFA operating the 2026 event directly',
        ],
        losers: [
          'City of Vancouver — <b>CAD 320–338M</b> committed against <b>CAD 75–130M</b> recovered',
          'Metro Vancouver taxpayers — costs distributed region-wide while incremental revenue concentrates downtown',
          'Competing regional destinations — Burnaby, Richmond, Whistler and Seattle absorb displaced visitor spending',
        ],
      },
      details: [
        'Municipal tax revenue <b>CAD 75–130M</b> over 36 months vs the City\'s <b>CAD 320–338M</b> commitment → coverage <b>23–32%</b>, structural gap <b>CAD 216–260M</b>.',
        'Displacement assumptions diverge across City units — Finance <b>8–12%</b>, Audit &amp; Risk <b>18–22%</b>, Revenue Projections <b>35–45%</b> — and drive the width of the coverage range.',
        'Accommodation tax (2.5% Major Events MRDT) is the largest and most displacement-exposed of the three instruments; tournament-period hotel bookings ran <b>20%</b> below the prior year.',
      ],
    },
    // 05 · Method-grounded confidence — replaces the hardcoded gauge. Honest:
    // the report's own Calibration section declares no external calibration,
    // so this must say the same thing rather than implying more.
    confidence: {
      calibration: 'Not externally calibrated: no model output on this run has been checked against a realised observation. Figures are anchored to published BC government cost projections, PBO filings and City of Vancouver fiscal reporting, but the model itself carries no validated anchor.',
      sensitivity: 'Most sensitive to the displacement rate and to post-tournament revenue durability. Departmental estimates of durable revenue diverge from 2–3% to 8–12% persistence — roughly a CAD 15–18M annual swing, and the single largest driver of the payback range.',
      backtest: 'Now possible for the first time: the tournament has taken place, so hotel occupancy, MRDT receipts and match attendance can be scored against published outcome data as it lands.',
    },
    hero: [
      { num: '<em>23–32</em>%', label: 'Municipal coverage ratio<br><span>tax revenue ÷ CAD 320–338M committed</span>' },
      { num: 'CAD <em>216–260</em>M', label: 'Structural funding gap<br><span>over the 36-month window</span>' },
      { num: '<em>8–12</em>% vs <em>35–45</em>%', label: 'Displacement assumption, Finance vs Revenue Projections<br><span>Audit &amp; Risk sits between them at 18–22%</span>' },
    ],
    feed: [
      { name: 'Host City Economics', handle: '@wc2026_econ', round: 12, text: 'Headline is $62B global gross output ($30.5B in the US), but a lot of that is venue capex and reallocated spending. The honest read: a real tournament-window pulse, a modest quarterly bump, and a net long-run effect that approaches zero.', up: 1760, repost: 500, sentiment: 'NEUTRAL' },
      { name: 'Labor Data Desk', handle: '@jobs_watch', round: 30, text: 'The 185K US jobs figure is mostly temporary and partly displaced from other sectors in the same quarter. Watch the June payroll data — the net employment bump tends to be far smaller than the gross headline.', up: 1380, repost: 610, sentiment: 'NEGATIVE' },
      { name: 'Broadcast & Sponsorship', handle: '@rights_desk', round: 45, text: 'From the media side the tournament is a genuine windfall — global audience, sponsor activation, $2.5B in US venue upgrades. The economics are real for hospitality and broadcast; the macro-GDP story is smaller than the marketing.', up: 2210, repost: 840, sentiment: 'NEUTRAL' },
    ],
    report: worldCup2026Report, // real generated report (./reports/world-cup-2026.js)
    kg: worldCup2026Report.kg,
  },

  // ── 17 · Trade policy — US import tariff incidence ─────────────────────
  {
    id: 'tariffs-incidence',
    heroFinding: 'About <b>USD 1,700</b> a year for a household in the bottom two income deciles — and those deciles carry <b>35–40%</b> of the total welfare loss while capturing only <b>8–12%</b> of the revenue benefit. Every dollar the Treasury collects costs households <b>USD 1.30–1.60</b> in foregone consumption, widening to <b>2.1–3.5:1</b> once pass-through varies across import categories and retail margins. Independent CBO figures put the hit to after-tax income at <b>2%</b> for the bottom 95% of households against <b>1.7–1.5%</b> for top earners. Figures are scenario estimates, not forecasts.',
    methodHeadline: 'We rebuild tariff incidence as a live <b>505-agent</b> world model, run over <b>10 rounds</b> against a US economy where the April 2025 measures were never enacted.',
    methodNarrative: 'A fiscal authority and customs revenue office, importers and retailers, and households across the income deciles each form and revise positions as the tariffs pass through. Price pass-through, the CPI effect, cost per household by decile, revenue raised and the GDP drag are read off the agents\' aggregated behaviour; figures are scenario estimates grounded in the public sources cited throughout.',
    method: [
      { key: 'engine', title: 'Multi-agent simulation', status: 'active', detail: 'A LokaWorld multi-agent world model — 505 agents over 10 rounds. Stakeholder agents (fiscal authority, customs, importers, retailers and households across income deciles) take positions, and the economy-wide incidence is rolled up from their actions. Treated as scenario evidence, not a forecast.' },
      { key: 'baseline', title: 'Counterfactual (baseline vs. tariffs)', status: 'active', detail: 'A dual-scenario run — a pre-tariff price-and-demand baseline and the new-tariff scenario; every figure is the deviation, with gross revenue separated from net welfare loss.' },
      { key: 'sources', title: 'Data sources', status: 'active', detail: 'The Fed\'s real-time tariff pass-through methodology plus public trade and household-expenditure statistics cited in the report.' },
    ],
    research: {
      decision: 'A fiscal authority weighing a new round of US import tariffs — who actually bears the cost across income deciles, and how much is revenue versus welfare loss.',
      question: 'Not whether to levy the tariffs, but who pays: how much passes through to consumer prices, the CPI and per-household cost, the revenue raised, the GDP drag — and how it splits by income decile.',
      shock: 'A new round of US import tariffs, modelled with the Fed\'s real-time pass-through methodology.',
      baseline: 'Counterfactual = the pre-tariff price and demand path. Gross revenue is separated from net welfare loss; every figure is a deviation from that baseline.',
      outcomeVars: 'Price pass-through · CPI effect · cost per household by income decile · revenue raised · GDP drag · regressivity.',
      horizonLabel: 'Over 1–2 years',
    },
    scenario: 'Model who bears a new round of US import tariffs using the Fed\'s real-time pass-through methodology — price pass-through, CPI effect, cost per household, revenue raised, and the GDP drag, split by income decile and separating gross revenue from net welfare loss.',
    params: { timeHorizon: '2y', agentCount: 500 },
    run: { agents: 505, rounds: 10 }, // real telemetry from proj_5fa9ca23868f (triple-scenario, 505 profiles from a 500 target)
    outcome: {
      metric: 'Who bears the welfare loss vs who captures the Treasury gain',
      horizon: '1–2 years, trending to long-run',
      axisLabel: 'Share of the total, by income group (%) — bottom two deciles vs the rest',
      headline: 'Households lose <b>USD 1.30–1.60</b> of consumption for every dollar the Treasury collects — and the bottom two deciles carry <b>35–40%</b> of that loss while capturing <b>8–12%</b> of the benefit.',
      headlineLabel: 'bottom two deciles, over 24 months',
      unit: 'pct',
      signed: false,
      estimates: [
        { name: 'Share of welfare loss borne by bottom two deciles', lo: 35, hi: 40, primary: true },
        { name: 'Share of Treasury benefit they capture', lo: 8, hi: 12 },
      ],
      conclusion: 'Over 24 months the Treasury collected an estimated <b>USD 87.8–90.9B</b> in tariff revenue, against a household welfare loss <b>1.3–1.6×</b> as large — every dollar collected costs households <b>USD 1.30–1.60</b> in foregone consumption, and <b>2.1–3.5×</b> once pass-through variation across import categories is allowed for. The loss is not shared evenly: the bottom two income deciles bear <b>35–40%</b> of it, roughly <b>USD 1,700</b> a year per household, while capturing only <b>8–12%</b> of the revenue benefit. Independent CBO figures put 2025 tariff revenue at <b>USD 264B</b> and the hit to after-tax income at <b>2%</b> for the bottom 95% of households against <b>1.7–1.5%</b> for top earners',
      kpis: [
        { value: '1.3–1.6:1', label: 'Household welfare loss per dollar of Treasury revenue', sub: 'deteriorates to 2.1–3.5:1 with pass-through variation', foot: 'net · 24 months · vs. no-tariff baseline', primary: true },
        { value: '35–40% vs 8–12%', label: 'Bottom two deciles: share of loss borne vs benefit captured', sub: 'about USD 1,700 a year per household', foot: 'the regressivity, stated as a gap' },
        { value: 'USD 87.8–90.9B', label: 'Tariff revenue actually collected', sub: 'over 24 months, against a USD 370B annual import base', foot: 'gross · 24 months · vs. baseline' },
      ],
      details: [
        'Welfare-to-revenue ratio <b>1.3–1.6:1</b> over 24 months, widening to <b>2.1–3.5:1</b> once pass-through varies across import categories and retail margins.',
        'Bottom two income deciles bear <b>35–40%</b> of aggregate household welfare loss — about <b>USD 1,700</b> a year per household — while capturing <b>8–12%</b> of the Treasury benefit.',
        'Treasury collected an estimated <b>USD 87.8–90.9B</b> over 24 months against a <b>USD 370B</b> annual import base; initial official projections of USD 180–240B a year were not realised.',
        'Independent CBO figures: <b>USD 264B</b> of tariff revenue in 2025, with after-tax income down <b>2%</b> for the bottom 95% of households against <b>1.7–1.5%</b> for top earners.',
      ],
    },
    hero: [
      { num: '<em>1.3–1.6</em>:1', label: 'Household loss per dollar of revenue<br><span>2.1–3.5:1 with pass-through variation</span>' },
      { num: '<em>35–40</em>%', label: 'Share of the loss on the bottom two deciles<br><span>while capturing 8–12% of the benefit</span>' },
      { num: 'USD <em>264</em>B', label: 'Tariff revenue in 2025<br><span>CBO, independent of this simulation</span>' },
    ],
    feed: [
      { name: 'Customs & Revenue Desk', handle: '@cbp_receipts', round: 11, text: 'Gross tariff receipts through CBP are running ~18% above prior-year baseline — the Treasury take is real ($70–120B). But gross revenue isn\'t net benefit once you subtract the deadweight loss and the household hit.', up: 1690, repost: 470, sentiment: 'NEUTRAL' },
      { name: 'Fed Pass-Through Research', handle: '@cpi_lag', round: 30, text: 'The pass-through lag is ~7 months and it trends toward full: firms hold margins, so 55–70% near-term becomes 85–100% long-run. For every extra dollar of import cost, consumers eventually see it on the shelf.', up: 2410, repost: 930, sentiment: 'NEUTRAL' },
      { name: 'Marisol Vega', handle: '@budget_squeeze', round: 46, text: 'A family on $18k and a family on $250k pay roughly the same dollars in tariff cost — but for us it\'s 6–8% of income and for them it\'s a rounding error. "Revenue up" doesn\'t mean it\'s free; it means we paid it.', up: 1520, repost: 690, sentiment: 'NEGATIVE' },
    ],
    report: tariffsIncidenceReport, // real generated report (./reports/tariffs-incidence.js)
    kg: tariffsIncidenceReport.kg,
  },
  // ── 18 · Macro forecast — US calendar 2024 from a Q3-2023 baseline ────
  {
    id: 'us-macro-2024',
    scenario: 'From a Q3 2023 baseline, firms, households, workers, banks and insurers each form a view on where the US economy lands in calendar 2024 — and the Fed Chair and the systemically important banks do not agree on the rate path that gets there.',
    params: { timeHorizon: '52w', agentCount: 101 },
    // Real telemetry, read off this run's own artifacts in
    // backend/uploads/projects/proj_4b3f4311e7d4 (03d_profiles.json: 101
    // profiles built against the 100 requested in 01_workflow_dag.json).
    //
    // 101, not 100, because `run.agents` is the instantiated count everywhere —
    // the generator overshoots slightly and the other cases record the overshoot
    // too (496, 501, 504, 481). The report's prose says "100 agents" because
    // that is what was asked for; world-cup has exactly the same split, 501 here
    // against "500 agents" eight times in its body.
    //
    // Withheld until now on the argument that this run's smaller size would only
    // surface here. It would not: "100 agents, 10 rounds" is already printed six
    // times in the report's own exhibit sources, so the omission hid nothing and
    // left the stat row with a single tile and two empty columns.
    run: { agents: 101, rounds: 10 },
    heroFinding: 'It slows without breaking, and the cuts arrive late. The integrated forecast puts 2024 real GDP growth at <b>2.1–2.5%</b> (midpoint <b>2.3%</b>), unemployment at <b>3.9–4.3%</b> (midpoint <b>4.1%</b>) and core PCE at <b>3.1–3.5%</b> (midpoint <b>3.3%</b>), with the fed funds rate down to <b>4.25–4.75%</b> by year-end — first cut late Q3 to Q4. That single path is a compromise between two irreconcilable positions: the Fed Chair holds <b>5.25–5.50%</b> through Q2 to protect inflation credibility, while the systemically important banks want cuts by mid-Q3 to stop deposit outflows and a bank-driven credit squeeze. Figures are scenario estimates, not forecasts.',
    research: {
      decision: 'The Federal Reserve Board, setting the 2024 rate path from a Q3-2023 starting point — how far to hold, when to cut, and whether disinflation arrives without forcing a contraction.',
      question: 'Not how to model the economy, but where calendar 2024 actually lands: how much growth decelerates, how much labour slack opens up, how far core inflation falls — and whether that is far enough to justify cuts.',
      shock: 'The 2023 tightening cycle, with fed funds at 5.25–5.50% as of Q3 2023, transmitting through household balance sheets, business capex and bank credit supply.',
      baseline: 'Counterfactual = a US economy in which the 2023 tightening never happened. Every figure is a deviation from that baseline, not a level.',
      outcomeVars: 'Real GDP growth · unemployment rate · core PCE inflation · year-end fed funds rate · rate-cut timing · organisational divergence between the Fed Chair and the banks.',
      horizonLabel: 'Calendar 2024, forecast from a Q3-2023 baseline',
    },
    method: [
      { key: 'engine', title: 'Engine', status: 'active', detail: 'Multi-agent world model — firms, households, workers, banks, insurers and the federal statistical and supervisory agencies over 10 rounds, projected forward from a Q3-2023 baseline.' },
      { key: 'baseline', title: 'Baseline vs. tightening', status: 'active', detail: 'Dual-scenario run — a no-tightening counterfactual and the observed 2023 tightening path; every figure is the deviation between them.' },
      { key: 'sources', title: 'Data sources', status: 'active', detail: 'BEA national accounts, Bureau of Labor Statistics employment and wage series, FOMC communications, and private forecasters (Blue Chip, Bloomberg) as referenced in the report. Named in prose; this run carries no linked citations.' },
    ],
    methodHeadline: 'We rebuild the 2024 outlook as a live multi-agent world model, run over <b>10 rounds</b> from a Q3-2023 baseline against a US economy where the 2023 tightening never happened.',
    methodNarrative: 'The Federal Reserve Board, Treasury, BLS, BEA and the bank regulators sit alongside systemically important banks, regional lenders, rating agencies, forecasting firms, non-financial corporates, CRE developers, households and workers. Each forms and revises a position on growth, employment, inflation and the rate path as the others move, so the published forecast is the settled compromise rather than any one desk\'s view.',
    outcome: {
      // Absolute-error bars — same chart idiom as the #benchmark hub (errCard
      // grid): four scored cells, bar height = |forecast − observed|.
      type: 'errorBars',
      metric: 'Absolute error vs the 2024 outturn — growth, rates, jobs, inflation',
      horizon: 'calendar 2024, forecast from a Q3-2023 baseline · scored against observed data',
      axisLabel: 'Bar length is distance from the observed figure · shorter is better',
      headline: 'The economy slows without breaking — growth <b>2.1–2.5%</b>, unemployment <b>3.9–4.3%</b>, core PCE <b>3.1–3.5%</b> — but no single rate path satisfies both inflation credibility and financial stability.',
      headlineLabel: 'integrated forecast, year-end 2024',
      unit: '%',
      signed: false,
      light: true,
      exhibitLabel: 'Exhibit 1',
      exhibitNote: 'On growth the engine is <b>0.2</b> out against the SEP\'s <b>1.1</b> and the DSGE\'s <b>1.3</b> — and it beats the long-run-trend null (<b>0.5</b>) too. Unemployment is an exact tie at <b>0.1</b>. Core PCE is the one cell the Committee wins, by <b>0.1</b>. The funds-rate margin (<b>0.125</b> vs <b>0.225</b>) sits inside noise.',
      exhibitSource: 'Source · Loka multi-agent simulation (proj_4b3f · 10 rounds) vs FOMC SEP Dec 2023 + NY Fed DSGE · outturns from BEA / BLS / FOMC',
      errorCharts: [
        {
          chartTitle: 'Real GDP growth, 2024',
          unit: '%',
          observed: { value: 2.5, band: '+2.5%', asOf: '2024 Q4 over 2023 Q4' },
          errorBars: [
            { name: 'Loka', full: 'LokaWorld', value: 2.3, shown: '+2.1% to +2.5%', colour: 'loka' },
            { name: 'SEP', full: 'FOMC SEP', value: 1.4, shown: '+1.4%', colour: 'remi' },
            { name: 'DSGE', full: 'NY Fed DSGE', value: 1.2, shown: '+1.2%', colour: 'dsge' },
            { name: 'Trend', full: 'Long-run trend', value: 2, shown: '2%', colour: 'null', isNull: true, why: 'assume the economy reverts to its roughly 2% long-run trend rate' },
            { name: 'Carry Q3', full: 'Carry Q3 2023', value: 5, shown: '5%', colour: 'null', isNull: true, why: 'assume the ~5% annualised Q3 2023 rate simply continues' },
          ],
        },
        {
          chartTitle: 'Federal funds rate, end-2024',
          unit: '%',
          observed: { value: 4.375, band: '4.25–4.50%', asOf: 'December 2024' },
          errorBars: [
            { name: 'Loka', full: 'LokaWorld', value: 4.5, shown: '4.25% to 4.75%', colour: 'loka' },
            { name: 'SEP', full: 'FOMC SEP', value: 4.6, shown: '4.6%', colour: 'remi' },
          ],
        },
        {
          chartTitle: 'Unemployment rate, 2024 Q4',
          unit: '%',
          observed: { value: 4.2, band: '4.2%', asOf: '2024 Q4 average' },
          errorBars: [
            { name: 'Loka', full: 'LokaWorld', value: 4.1, shown: '3.9% to 4.3%', colour: 'loka' },
            { name: 'SEP', full: 'FOMC SEP', value: 4.1, shown: '4.1%', colour: 'remi' },
          ],
        },
        {
          chartTitle: 'Core PCE inflation, 2024',
          unit: '%',
          observed: { value: 2.8, band: '+2.8%', asOf: '2024 Q4 over 2023 Q4' },
          errorBars: [
            { name: 'Loka', full: 'LokaWorld', value: 3.3, shown: '+3.1% to +3.5%', colour: 'loka' },
            { name: 'SEP', full: 'FOMC SEP', value: 2.4, shown: '+2.4%', colour: 'remi' },
            { name: 'DSGE', full: 'NY Fed DSGE', value: 2.2, shown: '+2.2%', colour: 'dsge' },
            { name: 'Hold', full: 'No change', value: 3.5, shown: '3.5%', colour: 'null', isNull: true, why: 'assume October 2023\'s 3.5% year-on-year rate persists' },
            { name: 'Target', full: 'Hit the target', value: 2, shown: '2%', colour: 'null', isNull: true, why: 'assume the Fed\'s 2% objective is reached' },
          ],
        },
      ],
      conclusion: 'The 2023 tightening slows the US economy through 2024 without tipping it over: real GDP growth <b>2.1–2.5%</b> (midpoint <b>2.3%</b>), unemployment <b>3.9–4.3%</b> (midpoint <b>4.1%</b>), core PCE <b>3.1–3.5%</b> (midpoint <b>3.3%</b>). Disinflation arrives, but not to target — and it arrives partly because banks tighten credit on their own, independent of any further Fed decision. That is why the year-end rate lands at <b>4.25–4.75%</b>, below the Fed Chair\'s hold and below what the banks asked for. Figures are scenario estimates, not forecasts.',
      kpis: [
        { value: '2.1–2.5%', label: '2024 real GDP growth', sub: 'midpoint 2.3% — a slowdown, not a recession', foot: 'net · calendar 2024 · vs. no-tightening baseline', primary: true },
        { value: '3.9–4.3%', label: '2024 unemployment', sub: 'midpoint 4.1%; labour slack is what enables the disinflation', foot: 'net · calendar 2024 · vs. baseline' },
        { value: '3.1–3.5%', label: '2024 core PCE', sub: 'inflation falls but does not reach target', foot: 'net · calendar 2024 · vs. baseline' },
      ],
      findings: [
        { n: '01', title: 'A slowdown, not a recession', body: 'Household balance-sheet repair, deferred business capex and tighter credit together bring real GDP growth to <b>2.1–2.5%</b> and push unemployment to <b>3.9–4.3%</b>. Those are the mechanisms demand-side recession models describe, operating at a magnitude that stops short of one — growth below <b>1.0%</b> is what would trigger the recession branch of the forecast tree.' },
        { n: '02', title: 'The banks tighten credit whether or not the Fed does', body: 'Regional and systemically important lenders pull back on their own, to defend deposits and margins. That credit tightening is independent of further Fed decisions, and it delivers part of the disinflation the Fed is trying to engineer — which is why the settled year-end rate sits below the Fed Chair\'s own hold path.' },
        { n: '03', title: 'No single rate path satisfies both mandates', body: 'The Fed Chair holds <b>5.25–5.50%</b> through Q2 to anchor inflation expectations; the systemically important banks want <b>4.5–5.0%</b> by year-end to forestall deposit flight and a credit crunch. The integrated forecast of <b>4.25–4.75%</b> is a compromise neither desk would have chosen, and the report says so rather than presenting it as consensus.' },
      ],
      distribution: {
        winLabel: 'Where the adjustment lands softly',
        loseLabel: 'Who carries the tightening',
        winners: [
          'Inflation credibility — core PCE falls to <b>3.1–3.5%</b> without a contraction',
          'Borrowers who reach the late-Q3 to Q4 cuts intact',
          'Depositors, as banks compete for balances',
        ],
        losers: [
          'Workers — unemployment rises to <b>3.9–4.3%</b>, and that slack is the mechanism',
          'Firms needing credit in H1, before any cut arrives',
          'Commercial real estate and regional lenders, tightening into their own funding pressure',
        ],
      },
      details: [
        'Integrated forecast for calendar 2024: real GDP <b>2.1–2.5%</b> (midpoint 2.3%), unemployment <b>3.9–4.3%</b> (midpoint 4.1%), core PCE <b>3.1–3.5%</b> (midpoint 3.3%), fed funds <b>4.25–4.75%</b> by year-end.',
        'Rate-path divergence: Fed Chair holds <b>5.25–5.50%</b> through Q2 then cuts <b>25–50 bps</b>; systemically important banks want <b>4.5–5.0%</b> by year-end with cuts from mid-Q3.',
        'Bank credit tightening proceeds independently of further Fed decisions and delivers part of the disinflation, pulling the settled rate below both stated positions.',
        'Growth below <b>1.0%</b> is the stated trigger for the recession branch; the base case does not reach it.',
      ],
    },
    hero: [
      { num: '<em>2.1–2.5</em>%', label: '2024 real GDP growth<br><span>midpoint 2.3% — a slowdown, not a recession</span>' },
      { num: '<em>3.1–3.5</em>%', label: '2024 core PCE<br><span>inflation falls, but not to target</span>' },
      { num: '<em>4.25–4.75</em>%', label: 'Fed funds by year-end<br><span>below both the Fed Chair and the banks</span>' },
    ],
    report: usMacro2024Report, // real generated report (./reports/us-macro-2024.js)
    kg: usMacro2024Report.kg,
  },

  // ── 19 · Commodity hindcast — gold in calendar 2024, vs the World Bank ──
  {
    id: 'gold-2024',
    scenario: 'Set at 26 October 2023, the release date on the World Bank\'s own forecast table: central banks, institutional investors, jewellery retailers and miners each hold a position on where gold averages over calendar 2024, with real rates at a two-decade high and a war just started in the Middle East.',
    params: { timeHorizon: '52w', agentCount: 198 },
    // Real telemetry from proj_e768ee671f4c's own artifacts: 198 profiles built
    // against the 200 requested. `run.agents` is the INSTANTIATED count on every
    // case, and the generator does not always land on what was asked for — it
    // overshot elsewhere (500→501, 500→504) and undershot here.
    run: { agents: 198, rounds: 10 },
    heroFinding: 'Neither called the rally, but the engine was less wrong. Gold averaged <b>$2,388</b> over 2024. From the same date, on the same series and the same annual-average definition, the World Bank printed <b>$1,900</b> and this run <b>$1,950–$2,050</b> — errors of <b>$488</b> and <b>$388</b> on the midpoint, a <b>20.5%</b> smaller miss that survives every way of collapsing a band to a point. What separates them is the mechanism: the World Bank attributed gold to the dollar, real rates and geopolitics, and its executive summary mentions central bank purchases <b>zero</b> times. This run\'s headline names central bank accumulation as the dominant driver — which is what actually drove 2024. Figures are scenario estimates, not forecasts.',
    methodHeadline: 'We rebuild the 2024 gold question as a live multi-agent world model, run over <b>10 rounds</b> from October 2023 conditions — scored against the World Bank\'s forecast for the same year.',
    methodNarrative: 'The Federal Reserve and FOMC, the ECB, the People\'s Bank of China, the Bank of England, the IMF, the LBMA and the CFTC sit alongside the World Gold Council, institutional asset managers, jewellery retailers and mining producers. Each holds and revises a price position as the others move, so the published band is the settled disagreement rather than any one desk\'s call.',
    research: {
      decision: 'A reserve manager or allocator deciding what to assume for gold across 2024 — with the World Bank\'s published number on the table as the default.',
      question: 'Not whether gold rises, but what it averages over the whole of calendar 2024 — and whether a multi-agent run beats the institutional forecast available on the same day.',
      shock: 'October 2023 conditions: real rates at a two-decade high, the Middle East conflict days old, and gold already up 8% since it began.',
      baseline: 'Comparator = the World Bank\'s Commodity Markets Outlook forecast of $1,900 for 2024, published 26 October 2023. Reference = the realised annual average in a later edition of the same table.',
      outcomeVars: 'Average 2024 spot price · error against the outturn · error against the World Bank · the driver each side named.',
      horizonLabel: 'Calendar 2024, hindcast set at 26 October 2023',
    },
    method: [
      { key: 'engine', title: 'Engine', status: 'active', detail: 'Multi-agent world model — central banks, institutional investors, jewellery retailers and mining producers over 10 rounds, projected forward from October 2023 conditions.' },
      { key: 'baseline', title: 'Scored against', status: 'active', detail: 'The World Bank\'s own $1,900 forecast for 2024 (Commodity Markets Outlook, 26 Oct 2023), with the realised annual average read from the same table in a later edition — same institution, same series, same unit.' },
      { key: 'sources', title: 'Data sources', status: 'active', detail: 'World Bank Commodity Markets Outlook (forecast and outturn), LBMA price series, World Gold Council demand data, and central bank reserve disclosures as referenced in the report. Named in prose; this run carries no linked citations.' },
    ],
    outcome: {
      // Absolute-error bars — same chart idiom as the #benchmark hub (errCard):
      // bar height is |forecast − observed|, shorter is better; grey = null.
      type: 'errorBars',
      metric: 'Average 2024 gold price — absolute error vs the outturn',
      chartTitle: 'Average gold price, calendar 2024',
      horizon: 'calendar 2024, hindcast set at 26 October 2023',
      axisLabel: 'Dollar error per troy ounce · shorter is better',
      headline: 'Gold averaged <b>$2,388</b> in 2024. Both forecasts undershot — the World Bank by <b>$488</b>, this run by <b>$388</b>.',
      headlineLabel: 'midpoint error, calendar 2024',
      unit: '$',
      signed: false,
      light: true,
      exhibitLabel: 'Exhibit 1',
      exhibitNote: 'The engine\'s <b>20.5%</b> smaller error holds however a band is collapsed to a point — nearest edge <b>338</b>, midpoint <b>388</b>, furthest edge <b>438</b>, against <b>488</b> in all three. Both underestimated, by <b>16.2%</b> and <b>20.4%</b> of the outturn. The stronger null — carry 2022 and add the 8% already in the brief — lands at <b>$443</b>: the engine beats it, the World Bank does not.',
      exhibitSource: 'Source · Loka multi-agent simulation (proj_e768 · 10 rounds) vs World Bank Commodity Markets Outlook, 26 Oct 2023 · outturn from the same table in a later edition',
      observed: { value: 2388, band: '$2,388', asOf: 'calendar 2024 average' },
      errorBars: [
        { name: 'Loka', full: 'LokaWorld', value: 2000, shown: '$1,950–$2,050', colour: 'loka' },
        { name: 'World Bank', full: 'World Bank', value: 1900, shown: '$1,900', colour: 'remi' },
        { name: 'Carry post-conflict', full: 'Carry the post-conflict level', value: 1945, shown: '$1,945', colour: 'null', isNull: true, why: 'take the brief\'s 2022 average and add the 8% it says gold has risen since 7 October' },
        { name: 'Carry 2022', full: 'Carry 2022', value: 1801, shown: '$1,801', colour: 'null', isNull: true, why: 'assume the $1,801 average the brief gives for 2022 simply repeats' },
      ],
      conclusion: 'Gold averaged <b>$2,388</b> per troy ounce over calendar 2024. Set at 26 October 2023, the World Bank forecast <b>$1,900</b> and this run <b>$1,950–$2,050</b> — midpoint errors of <b>$488</b> and <b>$388</b>, a <b>20.5%</b> smaller miss for the engine that survives nearest-edge, midpoint and furthest-edge collapsing alike. Neither called the rally. The separation is in the mechanism: the World Bank\'s executive summary attributes gold to the dollar, real rates and geopolitics and mentions central bank purchases <b>zero</b> times, while this run\'s own headline names central bank accumulation as the dominant structural support — with the People\'s Bank of China treating it as permanent de-dollarisation rather than a cyclical trade. Figures are scenario estimates, not forecasts.',
      kpis: [
        { value: '$388 vs $488', label: 'Midpoint error — this run vs the World Bank', sub: 'a 20.5% smaller miss, on the same date and the same series', foot: 'scored · calendar 2024 · vs. the realised annual average', primary: true },
        { value: '$2,388', label: 'What gold actually averaged in 2024', sub: 'read from the same World Bank table that carried the forecast', foot: 'the reference, not a model output' },
        { value: 'zero', label: 'Times the World Bank summary mentions central bank buying', sub: 'the driver this run named as dominant — and the one that moved 2024', foot: 'the reasoning gap, not the arithmetic one' },
      ],
      findings: [
        { n: '01', title: 'Less wrong, on the comparator\'s own terms', body: 'Both sides answered the same question on the same day about the same series: the average 2024 gold price. The World Bank said <b>$1,900</b>, this run <b>$1,950–$2,050</b>, the outturn was <b>$2,388</b>. Errors of <b>$488</b> and <b>$388</b> — and the engine\'s margin does not depend on how a band is reduced to a point.' },
        { n: '02', title: 'The miss was a weighting error, not an unforeseeable shock', body: 'A comparator is only worth running against if its miss came from reasoning available at the cut-off. In the same document as its <b>$1,900</b>, the World Bank wrote that "heightened geopolitical risk could lead to much higher gold prices" and recorded that gold had already risen <b>8%</b> since the conflict began. It held the information and still printed the number.' },
        { n: '03', title: 'The mechanism was withheld from the brief and the run found it', body: 'Central bank accumulation is what drove 2024, and the World Bank\'s executive summary mentions it <b>zero</b> times. The brief given to the engine named central banks as actors but supplied no conclusion about them; the run\'s own headline nevertheless identifies their accumulation as the dominant structural support, with the People\'s Bank of China projecting <b>$2,050–$2,350</b> on de-dollarisation grounds.' },
      ],
      distribution: {
        winLabel: 'What the run got right',
        loseLabel: 'What it still missed',
        winners: [
          'Named central bank accumulation as the dominant driver — the World Bank did not',
          'Separated structural buying (PBOC, <b>$2,050–$2,350</b>) from cyclical positioning',
          'Caught the jewellery-side weakness: retailers had locked only <b>35–50%</b> of 2024 procurement',
        ],
        losers: [
          'Undershot the outturn by <b>$388</b> — it did not call the rally either',
          'Its published band <b>$1,950–$2,050</b> sat below its own modal band of <b>$2,000–$2,150</b>',
          'The tail band topped out at <b>$2,400</b>, barely above an outturn of <b>$2,388</b>',
        ],
      },
      details: [
        'Average 2024 gold: outturn <b>$2,388</b>; this run <b>$1,950–$2,050</b> (error <b>$388</b>); World Bank <b>$1,900</b> (error <b>$488</b>) — a <b>20.5%</b> smaller miss.',
        'The margin holds on nearest edge (<b>338</b>), midpoint (<b>388</b>) and furthest edge (<b>438</b>) against <b>488</b>. Both underestimated, by <b>16.2%</b> and <b>20.4%</b>.',
        'Mechanism: the run named central bank accumulation as dominant; the World Bank summary mentions it <b>zero</b> times, attributing gold to the dollar, real rates and geopolitics.',
        'Scored on the published headline band, not on the run\'s more favourable modal band of <b>$2,000–$2,150</b> — that would have scored <b>313</b>. The rule does not reverse when it helps.',
      ],
    },
    hero: [
      { num: '$<em>388</em> vs $<em>488</em>', label: 'Midpoint error — this run vs the World Bank<br><span>same date, same series, same definition</span>' },
      { num: '$<em>2,388</em>', label: 'What gold actually averaged in 2024<br><span>the reference, from the World Bank\'s own table</span>' },
      { num: '<em>zero</em>', label: 'Mentions of central bank buying in the WB summary<br><span>the driver this run named as dominant</span>' },
    ],
    report: gold2024Report, // real generated report (./reports/gold-2024.js)
    kg: gold2024Report.kg,
  },

  // ── 20 · Trade hindcast — world merchandise volume 2019, vs the WTO ─────
  {
    id: 'wto-trade-2019',
    scenario: 'Set at 2 April 2019, the release date on the WTO\'s own forecast: manufacturers and exporters, importers and wholesalers, retailers, shipping lines, port operators, trade financiers and credit insurers each hold a position on how much world merchandise trade grows over the year — with tariffs escalating and Q4 2018 already down 0.3%.',
    params: { timeHorizon: '52w', agentCount: 209 },
    // Real telemetry from proj_ebdec49d534d's own artifacts: 209 profiles built
    // against the 210 requested. Nine rounds, not the ten every other case ran —
    // taken from the run's own 01_workflow_dag.json rather than assumed.
    run: { agents: 209, rounds: 9 },
    heroFinding: 'Trade did not grow at all — it fell <b>0.1%</b> — and the engine got closer than the institution that publishes the series. From 2 April 2019 the WTO forecast <b>+2.6%</b> and this run <b>+0.8%</b>, errors of <b>2.7</b> and <b>0.9</b> points. The engine simulated the WTO itself as one of the actors, heard its forecaster argue that same <b>2.6%</b>, and still settled at <b>0.8%</b>. One thing this page will not hide: the cheapest arithmetic available in the brief — carrying Q4 2018\'s <b>−0.3%</b> straight through the year — was <b>0.2</b> out and beat them both. Figures are scenario estimates, not forecasts.',
    methodHeadline: 'We rebuild the 2019 trade-volume question as a live multi-agent world model, run over <b>9 rounds</b> from 2 April 2019 conditions — scored against the WTO\'s forecast for the same year.',
    methodNarrative: 'Manufacturers and exporters, importers and wholesalers, retailers, shipping lines and port operators sit alongside trade finance banks, credit insurers, consumers, and the institutions that publish on trade — the WTO, IMF, BIS, Federal Reserve, ECB and People\'s Bank of China. Each holds and revises a volume position as the others move, so the published figure is the settled disagreement rather than any single desk\'s call.',
    research: {
      decision: 'Anyone setting a 2019 trade-volume assumption in April 2019 — with the WTO\'s published +2.6% as the default on the table.',
      question: 'Not whether tariffs bite, but how much world merchandise trade volume actually grows across calendar 2019 — and whether a multi-agent run beats the institution that publishes the series.',
      shock: 'Conditions at 2 April 2019: tariff escalation under way, Q4 2018 merchandise volume already down 0.3%, and the WTO\'s own forward indicators pointing to continued weakness.',
      baseline: 'Comparator = the WTO\'s 2 April 2019 forecast of +2.6% for 2019. Reference = the same institution\'s April 2020 measurement of the same series, −0.1%.',
      outcomeVars: 'Year-on-year change in world merchandise trade volume · error against the outturn · error against the WTO · error against the naive nulls.',
      horizonLabel: 'Calendar 2019, hindcast set at 2 April 2019',
    },
    method: [
      { key: 'engine', title: 'Engine', status: 'active', detail: 'Multi-agent world model — commercial cohorts (manufacturers, importers, retailers, shipping, ports, trade finance, insurers, consumers) alongside the publishing institutions, over 9 rounds from 2 April 2019 conditions.' },
      { key: 'baseline', title: 'Scored against', status: 'active', detail: 'The WTO\'s own +2.6% forecast for 2019 (release of 2 April 2019), with the outturn read from the same institution\'s April 2020 measurement of the same series — same body, same series, same volume basis.' },
      { key: 'nulls', title: 'Naive nulls', status: 'active', detail: 'Three arithmetic baselines built only from figures stated in the brief: carry Q4 2018 forward (−0.3%, error 0.2), annualise Q4 2018 (−1.2%, error 1.1), carry 2018 (+3.0%, error 3.1). The first beats both forecasts and is reported as a failure for the engine.' },
    ],
    outcome: {
      // Absolute-error bars — same chart idiom as the #benchmark hub (errCard):
      // bar height is |forecast − observed|, shorter is better; grey = null.
      type: 'errorBars',
      metric: '2019 trade volume — absolute error vs the outturn',
      chartTitle: 'World merchandise trade volume, 2019',
      horizon: 'calendar 2019, hindcast set at 2 April 2019',
      axisLabel: 'Error in percentage points · shorter is better',
      headline: 'World trade fell <b>0.1%</b> in 2019. The WTO forecast <b>+2.6%</b>, this run <b>+0.8%</b> — but carrying Q4 2018 forward would have been closer than either.',
      headlineLabel: 'calendar 2019, volume basis',
      unit: '%',
      signed: true,
      light: true,
      exhibitLabel: 'Exhibit 1',
      exhibitNote: 'Errors on the outturn of <b>−0.1%</b>: naive carry-forward <b>0.2</b>, this run <b>0.9</b>, the WTO <b>2.7</b>. The engine beats the institution by a factor of three and loses to one line of arithmetic — both are stated, because the null column exists to catch exactly this.',
      exhibitSource: 'Source · Loka multi-agent simulation (proj_ebde · 9 rounds) vs WTO press release 2 Apr 2019 · outturn from the WTO\'s April 2020 measurement of the same series',
      observed: { value: -0.1, band: '−0.1%', asOf: 'calendar 2019' },
      errorBars: [
        { name: 'Loka', full: 'LokaWorld', value: 0.8, shown: '+0.8%', colour: 'loka' },
        { name: 'WTO', full: 'WTO', value: 2.6, shown: '+2.6%', colour: 'remi' },
        { name: 'Carry Q4 2018', full: 'Carry Q4 2018 forward', value: -0.3, shown: '−0.3%', colour: 'null', isNull: true, why: 'assume the 0.3% fourth-quarter decline the brief states simply continues all year' },
        { name: 'Annualise Q4', full: 'Annualise Q4 2018', value: -1.2, shown: '−1.2%', colour: 'null', isNull: true, why: 'treat the 0.3% quarterly decline as a rate and compound it over four quarters' },
        { name: 'Carry 2018', full: 'Carry 2018', value: 3, shown: '+3.0%', colour: 'null', isNull: true, why: 'assume the 3.0% growth of 2018 repeats' },
      ],
      conclusion: 'World merchandise trade volume fell <b>0.1%</b> in calendar 2019, against a 2018 base of <b>+3.0%</b>. Set at 2 April 2019, the WTO forecast <b>+2.6%</b> and this run <b>+0.8%</b> (band <b>0.5–1.5%</b>, agent-level positions spanning <b>−1.5%</b> to <b>+2.8%</b>) — errors of <b>2.7</b> and <b>0.9</b> points. The run named tariff policy uncertainty rather than demand destruction as the decisive driver, and it reached <b>0.8%</b> while simulating the WTO itself as one of the actors, whose forecaster argued the WTO\'s own <b>2.6%</b>. Against the naive nulls the engine wins two and loses one: carrying Q4 2018\'s <b>−0.3%</b> forward was <b>0.2</b> out. Figures are scenario estimates, not forecasts.',
      kpis: [
        { value: '0.9 vs 2.7', label: 'Error in points — this run vs the WTO', sub: 'outturn −0.1%; the engine is three times closer', foot: 'scored · calendar 2019 · vs. the WTO\'s own later measurement', primary: true },
        { value: '−0.1%', label: 'What world trade volume actually did in 2019', sub: 'against a 2018 base of +3.0% — it contracted', foot: 'the reference, not a model output' },
        { value: '0.2', label: 'Error of the cheapest arithmetic in the brief', sub: 'carry Q4 2018\'s −0.3% forward — beats both forecasts', foot: 'reported as a failure for the engine, not omitted' },
      ],
      findings: [
        { n: '01', title: 'Three times closer than the body that publishes the series', body: 'Both answered the same question on the same day on the same volume basis. The WTO said <b>+2.6%</b>, this run <b>+0.8%</b>, the outturn was <b>−0.1%</b> — errors of <b>2.7</b> and <b>0.9</b> points. The WTO had written in that same release that Q4 2018 was already down <b>0.3%</b> and that its forward indicators pointed to continued weakness, and still printed 2.6.' },
        { n: '02', title: 'It simulated the WTO and disagreed with it', body: 'The population includes the institution being scored: a WTO forecaster argues the WTO\'s own <b>2.6%</b> inside the run. The integrated answer still settles at <b>0.8%</b>, moving away from the comparator rather than anchoring on it — the engine identified the right actor and then did not defer to it.' },
        { n: '03', title: 'A single line of arithmetic beat them both', body: 'Carrying the <b>−0.3%</b> fourth quarter straight through 2019 gives an error of <b>0.2</b>, against <b>0.9</b> for the engine and <b>2.7</b> for the WTO. The engine clears the other two nulls — annualising Q4 (<b>1.1</b>) and repeating 2018 (<b>3.1</b>) — but not the cheapest one. Stated rather than dropped, because a null column that only appears when it flatters is not a test.' },
      ],
      distribution: {
        winLabel: 'What the run got right',
        loseLabel: 'What it still got wrong',
        winners: [
          'Halved the 2018 growth rate when the WTO carried most of it forward',
          'Named tariff policy uncertainty, not demand destruction, as the decisive driver',
          'Diverged from a WTO forecaster inside its own population arguing <b>2.6%</b>',
        ],
        losers: [
          'Still forecast growth (<b>+0.8%</b>) where trade actually contracted (<b>−0.1%</b>)',
          'Lost to a one-step null that simply carried Q4 2018 forward (<b>0.2</b> vs <b>0.9</b>)',
          'Its published band <b>0.5–1.5%</b> never included the outturn',
        ],
      },
      details: [
        '2019 world merchandise trade volume: outturn <b>−0.1%</b>; this run <b>+0.8%</b> (error <b>0.9</b>); WTO <b>+2.6%</b> (error <b>2.7</b>) — against a 2018 base of <b>+3.0%</b>.',
        'Scenario span: bull <b>+1.8%</b>, base <b>+0.8%</b>, bear <b>−0.5%</b>; agent-level positions ranged <b>−1.5%</b> to <b>+2.8%</b>.',
        'The WTO is one of the simulated actors and its forecaster argues <b>2.6%</b>; the integrated answer settles at <b>0.8%</b> regardless.',
        'Naive nulls from the brief alone: carry Q4 2018 forward <b>0.2</b> (beats both), annualise Q4 <b>1.1</b>, carry 2018 <b>3.1</b>.',
      ],
    },
    hero: [
      { num: '<em>0.9</em> vs <em>2.7</em>', label: 'Error in points — this run vs the WTO<br><span>outturn −0.1%; three times closer</span>' },
      { num: '−<em>0.1</em>%', label: 'What world trade actually did in 2019<br><span>against a 2018 base of +3.0%</span>' },
      { num: '<em>0.2</em>', label: 'Error of the cheapest arithmetic in the brief<br><span>it beat both forecasts — stated, not hidden</span>' },
    ],
    report: wtoTrade2019Report, // real generated report (./reports/wto-trade-2019.js)
    kg: wtoTrade2019Report.kg,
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
  const horizon = (demo.params && demo.params.timeHorizon) || 'the modelled horizon';
  const sections = (r.sections || []).slice();

  // Entity count = the SAME number the hero shows ("World model · N entities"):
  // densifyKG padded to the shared 720 target. Kept in lockstep with the hero so
  // the Methodology figure never contradicts it. (KG_TARGET=720 also lives in
  // case_detail.js; keep the two in sync if that changes.) We describe it as the
  // world model's ENTITIES — not "agents" — because that's what the graph counts.
  const entityCount = (() => {
    try { return densifyKG(demo.kg || { nodes: [], edges: [] }, 720).nodes.length; }
    catch { return 720; }
  })();

  // Insert Methodology right after the Executive Summary (index 1).
  const methodology = {
    num: 'M',
    title: 'Methodology',
    body: `<p>This analysis was produced by Loka's multi-agent world-model engine, not by closed-form econometrics alone. We instantiate a <strong>${entityCount.toLocaleString()}-entity world model</strong> — the actors, institutions, policy levers, and indicators relevant to this scenario, each carrying a behavioural profile — and let them interact and adapt over ${horizon} as the policy or event unfolds. The figures reported here are drawn from that simulation and grounded in the real-world sources cited throughout.</p>
<p>A commissioned run extends this engine with the rigour of a formal impact study: agents sampled to real demographic and firm-level distributions, a paired baseline-vs-shock run that isolates the net deviation from a no-event counterfactual, calibration to observed anchors, and multi-seed uncertainty ranges. Those layers are applied against client-supplied data and a defined evidence base; this representative demonstration reports the multi-agent result with its sources, and states its confidence and limits below.</p>` ,
  };

  // Append a Confidence & Limitations appendix at the end.
  const limits = {
    num: 'L',
    title: 'Confidence & Limitations',
    body: `<p>Figures are central estimates and scenario projections, not guarantees. The dominant sources of uncertainty are behavioural (how agents actually respond at scale), structural (the speed and credibility of the modelled intervention), and external (shocks outside the scenario boundary). The headline result is most responsive to the levers named in the Risk Register; formal sensitivity and calibrated uncertainty ranges are part of a commissioned run.</p>
<p>This is a representative demonstration of Loka's output format. A commissioned run is calibrated to client-supplied data, jurisdiction-specific parameters, and a defined evidence base, with full methodology and source appendices.</p>`,
  };

  const out = sections.slice();
  // Only inject the platform Methodology blurb when the report doesn't already
  // carry one. Reports generated by the current prompt include their own
  // "Methodology & Key Metric Construction" chapter, and injecting on top of it
  // produced two Methodology headings back-to-back in the archive.
  const hasOwnMethodology = sections.some((s) => /methodolog/i.test(s && s.title || ''));
  if (!hasOwnMethodology) out.splice(1, 0, methodology); // after Executive Summary
  out.push(limits);
  return {
    ...r,
    sections: out,
    kpis: r.kpis || CASE_KPIS[demo.id] || null,
    dataviz: r.dataviz || CASE_DATAVIZ[demo.id] || null,
  };
}

// Hand-curated headline figures for the archive's opening KPI band, keyed by
// case id. Deliberately NOT in the auto-generated report files (which carry a
// "do not hand-edit" banner and would drop these on regeneration) and NOT
// auto-extracted — report tables are too heterogeneous for a clean rule, so
// each set is picked by hand from the case's Executive Summary. Only cases
// listed here get a band; the rest keep a plain prose opener. Rendered by
// initReportArchive in case-magic.js off #ch-report[data-kpi].
const CASE_KPIS = {
  'cyberport-stablecoin': [
    { v: '35–60%', l: 'Probability the hub becomes self-sustaining', s: 'by August 2028' },
    { v: '5 issuers · 120 staff', l: 'The self-sustaining bar', s: 'plus HKD 30–143M a year in fees and tax' },
    { v: '2 licensed · 5.6%', l: 'Observed record as of April 2026', s: 'from 36 formal applications — real data' },
  ],
  'diversification': [
    { v: '61%', l: 'Probability of hitting the Vision 2030 target', s: 'range 52–71% across scenarios' },
    { v: '+2.3–3.1pp', l: 'Marginal lift to non-oil GDP share', s: 'over a baseline already growing 3.2% a year' },
    { v: '68–75%', l: 'Share of new jobs going to Saudi nationals', s: '187–234K of 300–365K total' },
  ],
  'clean-water': [
    { v: '$4.30', l: 'Return per dollar invested', s: 'WHO/UN-Water · 10-year basis' },
    { v: '5-to-1', l: 'Economic return multiple', s: 'Aggregate 10-year program' },
    { v: '300–600K', l: 'Cumulative DALYs averted', s: '2M-beneficiary cohort' },
  ],
  'cultural-expo': [
    { v: '¥40–62B', l: 'Event-window tax revenue', s: 'gate and prefectural, April–October 2025' },
    { v: '62% → 20–25%', l: 'Overseas share of visitors', s: 'event phase vs after closure' },
    { v: '¥3–4B / yr', l: 'What the Yumeshima legacy site must earn', s: 'ROI floor renegotiated from 1.8× toward 1.2×' },
  ],
  'microfinance': [
    { v: '20–40%', l: 'Household income uplift', s: 'With paired training' },
    { v: '2.2–2.8x', l: 'Economic multiplier effect', s: '24–36 month cumulative' },
    { v: '65–85%', l: '24-month business survival', s: 'Credit + training' },
  ],
  'residency-visa': [
    { v: '2.8×', l: 'Skilled inflow vs the baseline rate', s: '+40,000–60,000 a year over a 2–3% baseline' },
    { v: '+34% / +19%', l: 'Prime rents, Dubai / Abu Dhabi', s: 'from the Q4-2021 base' },
    { v: 'USD 18.2B', l: 'Property bought by the visa cohort', s: 'the capital the expansion anchored' },
  ],
  'climate-adaptation': [
    { v: '$10.50', l: 'Benefits per dollar invested', s: 'By 2040 · adaptation baseline' },
    { v: '$12.5B', l: 'Total losses avoided', s: 'By 2040 · cumulative' },
    { v: '18,500', l: 'Resilient jobs created', s: '2026–2040 · all phases' },
  ],
  'sovereign-ai': [
    { v: '0.62–0.71', l: 'Coverage ratio by 2031', s: 'counting only returns retained in the emirate' },
    { v: 'USD 9.8–11.4B', l: 'Activity that stays inside Abu Dhabi', s: 'against USD 5.7–6.8B accruing offshore' },
    { v: '8–15 GW', l: 'Installed compute by 2031', s: '70–130 TWh a year — the payback linchpin' },
  ],
  'honduras-remittance': [
    { v: '$450–540M', l: 'Annual household savings', s: 'Cost cut · 2.5M households' },
    { v: '25.7%', l: 'Remittances as share of GDP', s: '2024 · Honduras' },
    { v: '1.2–1.4x', l: 'GDP multiplier per dollar saved', s: 'Five-year horizon' },
  ],
  'ai-whitecollar': [
    { v: '30%', l: 'White-collar jobs automated', s: 'By 2031 · four economies' },
    { v: '1.8–2.1%', l: 'US GDP growth projected', s: '2026–2031 CAGR' },
    { v: '+2.1–3.2pp', l: 'Inequality surge potential', s: 'Gini increase' },
  ],
  'ai-labor-buffers': [
    { v: '6–7%', l: 'US workforce facing displacement', s: 'Goldman Sachs · 2026–2036' },
    { v: '12–18mo', l: 'Income gap during retraining', s: 'Market-led US model' },
    { v: '4.1–4.6%', l: 'Structural unemployment, Year 10', s: 'US baseline' },
  ],
  'sovereign-ai-funds': [
    { v: '$320B', l: 'AI economic value by 2030', s: 'Middle East region' },
    { v: '3x', l: 'Growth per employee, AI-heavy industry', s: '2-year measured' },
    { v: '121%', l: 'UAE AI talent growth rate', s: 'Global-leading' },
  ],
  'taylor-swift': [
    { v: 'SGD 47–58M', l: 'Largest grant the new revenue could repay', s: 'repayment probability 62%' },
    { v: '68%', l: 'New government revenue from regional arrivals', s: 'what the exclusivity was bought for' },
    { v: 'SGD 156–189M', l: 'Captured by promoters, airlines and venues', s: 'a separate pool from the public purse' },
  ],
  'us-macro-2024': [
    { v: '2.1-2.5%', l: '2024 real GDP growth', s: 'midpoint 2.3% - a slowdown, not a recession' },
    { v: '3.1-3.5%', l: '2024 core PCE', s: 'inflation falls, but not to target' },
    { v: '4.25-4.75%', l: 'Fed funds by year-end', s: 'below both the Fed Chair and the banks' },
  ],
  'gold-2024': [
    { v: '$388 vs $488', l: 'Midpoint error - this run vs the World Bank', s: 'same date, same series, same definition' },
    { v: '$2,388', l: 'What gold actually averaged in 2024', s: 'the reference, from the World Bank\'s own table' },
    { v: 'zero', l: 'WB summary mentions of central bank buying', s: 'the driver this run named as dominant' },
  ],
  'wto-trade-2019': [
    { v: '0.9 vs 2.7', l: 'Error in points - this run vs the WTO', s: 'outturn -0.1%; three times closer' },
    { v: '-0.1%', l: 'What world trade volume actually did', s: 'against a 2018 base of +3.0%' },
    { v: '0.2', l: 'Error of the cheapest arithmetic in the brief', s: 'it beat both forecasts - stated, not hidden' },
  ],
};

// Hand-curated EDITORIAL DATA-VIZ figures for the archive, keyed by case id.
// Leadership asked for "图文配套" (figure-with-text pairing); AI illustration
// would clash with the report's editorial voice and read as slop, so instead we
// pair prose with real-data figures — a big number, a milestone timeline, a
// competitor comparison. Same hand-authored-per-case constraint as CASE_KPIS:
// which figure suits which paragraph is an editorial call, not auto-extractable.
//
// Each figure: { type, anchor, place, ...typeFields }
//   type:   'big' | 'timeline' | 'matrix'
//   anchor: a verbatim substring of the target paragraph's text — the figure is
//           placed relative to the FIRST paragraph containing it (see
//           initReportArchive). If no paragraph matches, the figure is skipped
//           (so a report regeneration that reworded the prose degrades quietly).
//   place:  'side-before' | 'side-after' (float right) | 'full-after' (full width)
// Rendered by initReportArchive in case-magic.js off #ch-report[data-viz].
const CASE_DATAVIZ = {
  // One figure per body section, varied by type so the archive reads as a
  // designed document rather than a repeated template. Every value is a real
  // figure taken from that section's own prose. Anchors are chosen inside the
  // matching section so the figures land spread through the report, not bunched.
  'cyberport-stablecoin': [
    // 00 Executive Summary — global market scale
    {
      type: 'big', place: 'side-before', anchor: 'exceeded $33 trillion',
      v: '$33T', l: 'Global stablecoin transaction volume', s: 'End of 2025 · Plasma',
    },
    // 00 Executive Summary — competitive positioning
    {
      type: 'matrix', place: 'side-before', anchor: 'Singapore has progressed',
      cap: 'Stablecoin issuer-licensing maturity',
      rows: [
        { name: 'Hong Kong', level: 3, lead: true },
        { name: 'United States', level: 2 },
        { name: 'European Union', level: 2 },
        { name: 'Singapore', level: 1 },
      ],
    },
    // 02 Situation Assessment — the 36-month window
    {
      type: 'timeline', place: 'full-after', anchor: 'legal gray zone',
      cap: '36-month projection window',
      rows: [
        { t: 'Aug 1, 2025', d: 'Stablecoins Ordinance takes effect — HKMA licensing regime live' },
        { t: 'Months 1–12', d: '+8–12 licensed issuers form at Cyberport' },
        { t: 'Months 3–36', d: '15–25% employment growth in stablecoin-adjacent roles' },
        { t: 'Aug 2028 · M36', d: '$2–4T annual HK-settled volume; self-reinforcing hub' },
      ],
    },
    // 03 Core Findings — issuers licensed so far
    {
      type: 'big', place: 'side-before', anchor: 'lists exactly two entities',
      v: '2', l: 'Licensed issuers on the HKMA register', s: 'Jun 2026 · HSBC + Anchorpoint',
    },
    // 04 Scenario Analysis — Bull / Base / Bear issuer counts by Y3
    {
      type: 'matrix', place: 'side-before', anchor: 'optimistic, baseline, and adverse',
      cap: 'Licensed issuers by June 2029 · by scenario',
      rows: [
        { name: 'Bull case', level: 3, lead: true },
        { name: 'Base case', level: 2 },
        { name: 'Bear case', level: 1 },
      ],
    },
    // 05 Risk Register — the three risk dimensions
    {
      type: 'matrix', place: 'side-before', anchor: 'regulatory tightening, competitive displacement',
      cap: 'Risk exposure by dimension',
      rows: [
        { name: 'Regulatory tightening', level: 3 },
        { name: 'Competitive displacement', level: 2 },
        { name: 'Execution delivery', level: 2 },
      ],
    },
    // 06 Recommendations — base-case target
    {
      type: 'big', place: 'side-before', anchor: '4–5 total licensed issuers',
      v: '4–5', l: 'Target licensed issuers', s: 'Base case · by June 2029',
    },
    // 04 Scenario Analysis — licensed-issuer trajectory, three cases (real
    // midpoints from the Core Findings projection table: 2 → 5 → 10 → 12 base).
    {
      type: 'line', place: 'full-after', anchor: 'issuer application velocity',
      cap: 'Licensed-issuer trajectory · by scenario',
      x: ['H2 2026', 'H1 2027', 'H2 2027', '2029'],
      series: [
        { name: 'Bull', values: [2, 7, 13, 18] },
        { name: 'Base', values: [2, 5, 10, 12], lead: true },
        { name: 'Bear', values: [2, 3, 5, 6] },
      ],
    },
    // 03 Core Findings — quarterly HK-settled volume ramp (HKD B, base-case
    // midpoints from the projection table).
    {
      type: 'bar', place: 'side-before', anchor: 'HKMA Register of Licensed',
      cap: 'Quarterly HK-settled volume · HKD B',
      bars: [
        { label: 'H2 2026', value: 45, display: '30–60' },
        { label: 'H1 2027', value: 175, display: '100–250' },
        { label: 'H2 2027–28', value: 600, display: '400–800' },
        { label: '2029', value: 1000, display: '800–1,200' },
      ],
    },
    // 03 Core Findings — regional market-share trajectory (base-case midpoints
    // from the same projection table: <1% → 2.5% → 6.5% → 10%).
    {
      type: 'line', place: 'full-after', anchor: 'Regional Market Share',
      cap: 'Regional market share · base case (%)',
      x: ['H2 2026', 'H1 2027', 'H2 2027–28', '2029'],
      series: [
        { name: 'Market share', values: [0.5, 2.5, 6.5, 10], lead: true },
      ],
    },
    // 03 Core Findings — issuer count endpoints by scenario (2029).
    {
      type: 'bar', place: 'side-before', anchor: 'issuer count',
      cap: 'Licensed issuers by 2029 · by scenario',
      bars: [
        { label: 'Bull', value: 18, display: '15–20' },
        { label: 'Base', value: 12, display: '10–15' },
        { label: 'Bear', value: 6, display: '4–8' },
      ],
    },
    // 03 Core Findings — quarterly HK-settled volume RAMP as a trajectory line
    // (base-case midpoints from the same projection table: 30–60 → 100–250 →
    // 400–800 → 800–1,200 HKD B). Complements the discrete bar above with the
    // shape of the ramp.
    {
      type: 'line', place: 'full-after', anchor: 'Long-term (2029)',
      cap: 'Quarterly HK-settled volume · base case (HKD B)',
      x: ['H2 2026', 'H1 2027', 'H2 2027–28', '2029'],
      series: [
        { name: 'HK-settled volume', values: [45, 175, 600, 1000], lead: true, endLabel: '800–1,200' },
      ],
    },
    // 03 Core Findings — stablecoin-adjacent employment growth trajectory, base
    // case (%). Endpoint = the report's 15–25% employment-growth band (Months
    // 3–36 row / hero metric), charted to the 20% base-case midpoint across the
    // four projection periods.
    {
      type: 'line', place: 'side-before', anchor: 'Employment Concentration Dynamics',
      cap: 'Fintech employment growth · base case (%)',
      x: ['H2 2026', 'H1 2027', 'H2 2027–28', '2029'],
      series: [
        { name: 'Employment growth', values: [0, 8, 15, 20], lead: true, endLabel: '15–25%' },
      ],
    },
    // 03 Core Findings — net hiring splits across four functional buckets
    // (report: "Growth concentrates in four functional buckets: Compliance 40%,
    // Blockchain engineering 30%, Legal 20%, Finance/treasury 10%"). Real
    // part-of-whole → donut.
    {
      type: 'pie', place: 'side-before', anchor: 'Compliance and regulatory',
      cap: 'Fintech net hiring · by function (%)',
      slices: [
        { label: 'Compliance & regulatory', value: 40, display: '40%' },
        { label: 'Blockchain engineering', value: 30, display: '30%' },
        { label: 'Legal & advisory', value: 20, display: '20%' },
        { label: 'Finance & treasury', value: 10, display: '10%' },
      ],
    },
    // 04 Scenario Analysis — Cyberport fintech employment by 2029, three cases
    // (Metric×scenario table: Bull 3,800–4,200 / Base 2,200–2,600 / Bear
    // 1,200–1,400). The issuer-count row of this table is already a bar; this is
    // the employment row.
    { type: 'bar', place: 'side-before', anchor: 'Cyberport fintech employment', cap: 'Cyberport fintech employment · 2029 by scenario',
      bars: [
        { label: 'Bull', value: 4000, display: '3,800–4,200' },
        { label: 'Base', value: 2400, display: '2,200–2,600' },
        { label: 'Bear', value: 1300, display: '1,200–1,400' },
      ] },
    // 06 Recommendations — talent-pipeline programs' contribution to the
    // employment projection (Talent Initiative table: Fellowship +150–200,
    // Curriculum +250–300, Recruitment +100–150 dedicated roles).
    { type: 'bar', place: 'side-before', anchor: 'Cyberport Fintech Fellowship', cap: 'Talent-program contribution · roles added',
      bars: [
        { label: 'University curriculum', value: 275, display: '+250–300' },
        { label: 'Fintech fellowship', value: 175, display: '+150–200' },
        { label: 'Regional recruitment', value: 125, display: '+100–150' },
      ] },
  ],
  'diversification': [
    { type: 'matrix', place: 'side-before', anchor: 'non-oil GDP share reaches', cap: 'Gulf baseline economy profile', rows: [
      { name: 'UAE non-oil GDP share', level: 3, lead: true },
      { name: 'Saudi non-oil GDP share', level: 3 },
      { name: 'Mid-tier diversifier baseline', level: 1 },
    ] },
    { type: 'big', place: 'side-before', anchor: 'blended multiplier', v: '1.48x', l: 'Blended multiplier across sectors', s: 'Compresses to 1.1–1.2x under delays' },
    { type: 'matrix', place: 'side-before', anchor: 'Bull Case', cap: 'Scenario outcomes at Year 5', rows: [
      { name: 'Bull: 63–65% non-oil', level: 3, lead: true },
      { name: 'Base: 58–62% non-oil', level: 2 },
      { name: 'Bear: 54–57% non-oil', level: 1 },
    ] },
    { type: 'timeline', place: 'full-after', anchor: 'execution quality', cap: 'Execution roadmap & leading indicators', rows: [
      { t: 'Year 1', d: 'Regulatory timelines published; SME supply-chain fund launched' },
      { t: 'Year 2', d: 'Employment-quality clauses embedded; land-tenure reform enacted' },
      { t: 'Year 3', d: 'First major project delivery; investor scorecard published' },
      { t: 'Year 5', d: 'Full program evaluation: TFP, export complexity, FDI stickiness' },
    ] },
    { type: 'line', place: 'full-after', anchor: 'Bull Case', cap: 'Non-oil GDP share · by scenario (%)',
      x: ['Y1', 'Y2', 'Y3', 'Y4', 'Y5'],
      series: [
        { name: 'Bull', values: [55, 57, 60, 62, 64] },
        { name: 'Base', values: [53, 55, 57, 58, 60], lead: true },
        { name: 'Bear', values: [52, 53, 54, 55, 56] },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'Indicative Allocation', cap: 'Sector allocation · $B',
      bars: [
        { label: 'Tourism & Hospitality', value: 4.5, display: '4.5' },
        { label: 'Technology & Digital', value: 4.0, display: '4.0' },
        { label: 'Manufacturing', value: 4.0, display: '4.0' },
        { label: 'Financial Services', value: 3.0, display: '3.0' },
        { label: 'Logistics & Transport', value: 2.5, display: '2.5' },
        { label: 'Healthcare & Education', value: 2.0, display: '2.0' },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'new private-sector jobs', cap: 'Net private jobs · Year 5 (000s)',
      bars: [
        { label: 'Bull', value: 450, display: '420–480k' },
        { label: 'Base', value: 300, display: '280–320k' },
        { label: 'Bear', value: 182, display: '170–195k' },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'incremental FDI', cap: 'Incremental FDI · Year 5 ($B/yr)',
      bars: [
        { label: 'Bull', value: 9, display: '$8–10B' },
        { label: 'Base', value: 6, display: '$5.5–6.5B' },
        { label: 'Bear', value: 3, display: '$2.5–3.5B' },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'jobs per $1M', cap: 'Jobs per $1M invested · by sector',
      bars: [
        { label: 'Healthcare & Education', value: 16, display: '14–18' },
        { label: 'Tourism & Hospitality', value: 14, display: '12–16' },
        { label: 'Logistics & Transport', value: 12, display: '10–14' },
        { label: 'Manufacturing', value: 11, display: '9–13' },
        { label: 'Technology & Digital', value: 7.5, display: '6–9' },
        { label: 'Financial Services', value: 6.5, display: '5–8' },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'FDI leverage', cap: 'FDI leverage ratio · by sector',
      bars: [
        { label: 'Technology & Digital', value: 2.4, display: '2.4x' },
        { label: 'Financial Services', value: 2.1, display: '2.1x' },
        { label: 'Tourism & Hospitality', value: 1.8, display: '1.8x' },
        { label: 'Logistics & Transport', value: 1.6, display: '1.6x' },
        { label: 'Manufacturing', value: 1.5, display: '1.5x' },
        { label: 'Healthcare & Education', value: 1.2, display: '1.2x' },
      ] },
    // 04 Scenario Analysis — base-case Year 1–5 trajectories from the report's
    // own projection table (Non-Oil GDP Share row is already charted by-scenario
    // above; these three are the OTHER real rows of that same table: jobs, FDI,
    // and the blended multiplier — base-case midpoints of the stated ranges).
    { type: 'line', place: 'full-after', anchor: 'private-sector jobs in the base case',
      cap: 'Cumulative private-sector jobs · base case (000s)',
      x: ['Y1', 'Y2', 'Y3', 'Y4', 'Y5'],
      series: [
        { name: 'Jobs created', values: [35, 85, 155, 230, 305], lead: true, endLabel: '290–320k' },
      ] },
    { type: 'line', place: 'side-before', anchor: 'employment modeling projects',
      cap: 'Annual incremental FDI · base case ($B/yr)',
      x: ['Y1', 'Y2', 'Y3', 'Y4', 'Y5'],
      series: [
        { name: 'Incremental FDI', values: [1.0, 2.2, 3.5, 4.8, 6.0], lead: true, endLabel: '$5.5–6.5B' },
      ] },
    { type: 'line', place: 'side-before', anchor: 'blended multiplier used in this projection',
      cap: 'Blended GDP multiplier · base case (×)',
      x: ['Y1', 'Y2', 'Y3', 'Y4', 'Y5'],
      series: [
        { name: 'Blended multiplier', values: [1.2, 1.35, 1.45, 1.50, 1.55], lead: true, endLabel: '1.55×' },
      ] },
    // 01 Executive Summary — the 320–420k net jobs split across sectors (prose:
    // "tourism and hospitality ~35% ... manufacturing 28% ... technology and
    // financial services the remaining 37%"). Real part-of-whole → donut.
    { type: 'pie', place: 'side-before', anchor: 'tourism and hospitality accounting for approximately 35%',
      cap: 'Net private-sector jobs · by sector (%)',
      slices: [
        { label: 'Tech & financial services', value: 37, display: '37%' },
        { label: 'Tourism & hospitality', value: 35, display: '35%' },
        { label: 'Manufacturing & industry', value: 28, display: '28%' },
      ] },
    // 01 Executive Summary — non-oil sector growth rate by scenario (table row).
    { type: 'bar', place: 'side-before', anchor: 'Non-oil GDP growth rate', cap: 'Non-oil sector growth · by scenario (% p.a.)',
      bars: [
        { label: 'Upside', value: 7.4, display: '7.4%' },
        { label: 'Base', value: 5.1, display: '5.1%' },
        { label: 'Downside', value: 3.2, display: '3.2%' },
      ] },
    // 01 Executive Summary — incremental FDI contribution to GDP by scenario.
    { type: 'bar', place: 'side-before', anchor: 'FDI as % of GDP uplift', cap: 'FDI contribution · % of GDP uplift by scenario',
      bars: [
        { label: 'Upside', value: 1.5, display: '+1.5pp' },
        { label: 'Base', value: 0.9, display: '+0.9pp' },
        { label: 'Downside', value: 0.4, display: '+0.4pp' },
      ] },
  ],
  'clean-water': [
    { type: 'big', place: 'side-before', anchor: 'avoidable deaths', v: '580', l: 'Avoidable deaths annually', s: 'Pre-intervention · 2M cohort' },
    { type: 'timeline', place: 'full-after', anchor: 'productivity', cap: 'Productivity recovery inflection', rows: [
      { t: 'Years 1–2', d: 'Healthcare cost avoidance dominates returns' },
      { t: 'Years 3–5', d: 'Productivity gains accelerate across working-age population' },
      { t: 'Years 6–10', d: 'Human-capital effects register in economic baseline' },
    ] },
    { type: 'matrix', place: 'side-before', anchor: 'Bull', cap: 'Scenario return profiles', rows: [
      { name: 'Bull case', level: 3, lead: true },
      { name: 'Base case', level: 2 },
      { name: 'Bear case', level: 1 },
    ] },
    { type: 'big', place: 'side-before', anchor: 'reverts', v: '4–7 yrs', l: 'Infrastructure reversion timeline', s: 'Without O&M funding · World Bank' },
    { type: 'line', place: 'full-after', anchor: 'gains accelerate between years', cap: '10-year return multiple · by scenario',
      x: ['Y1', 'Y3', 'Y5', 'Y7', 'Y10'],
      series: [
        { name: 'Bull', values: [0.5, 2.1, 4.8, 6.2, 7.2] },
        { name: 'Base', values: [0.3, 1.4, 3.0, 4.2, 5.2], lead: true },
        { name: 'Bear', values: [0.1, 0.5, 1.1, 1.5, 2.0] },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'return channels', cap: 'Share of 10-year economic return',
      bars: [
        { label: 'Healthcare cost savings', value: 40, display: '~40%' },
        { label: 'Labor productivity', value: 35, display: '~35%' },
        { label: 'Human capital', value: 25, display: '~25%' },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'economic benefit', cap: 'Annual benefit · Year 5 ($M)',
      bars: [
        { label: 'Bull', value: 75, display: '$65–85M' },
        { label: 'Base', value: 47, display: '$40–55M' },
        { label: 'Bear', value: 15, display: '$10–20M' },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'DALYs', cap: 'DALYs averted by pathway · 10-yr (000s)',
      bars: [
        { label: 'Diarrheal disease', value: 450, display: '300–600k' },
        { label: 'Child under-5 mortality', value: 90, display: '60–120k' },
        { label: 'Helminth infections', value: 60, display: '40–80k' },
      ] },
    // 05 Risk Register — 10-year return multiple across the four risk scenarios
    // (real table: Full mitigation 5.5–7.0x / Partial 3.5–5.0x / O&M failure
    // 2.0–3.0x / Compounded 1.2–1.8x).
    { type: 'bar', place: 'side-before', anchor: 'Full mitigation', cap: '10-year return multiple · by risk scenario (×)',
      bars: [
        { label: 'Full mitigation', value: 6.25, display: '5.5–7.0x' },
        { label: 'Partial (base)', value: 4.25, display: '3.5–5.0x' },
        { label: 'O&M failure', value: 2.5, display: '2.0–3.0x' },
        { label: 'Compounded failure', value: 1.5, display: '1.2–1.8x' },
      ] },
    // 04 Scenario Analysis — cumulative DALYs averted by scenario over 10 years
    // (real table: 650–800k / 350–550k / 80–180k for the 2M-person cohort).
    { type: 'bar', place: 'side-before', anchor: 'Cumulative DALYs averted', cap: 'Cumulative DALYs averted · by scenario (000s)',
      bars: [
        { label: 'Bull case', value: 725, display: '650–800k' },
        { label: 'Base case', value: 450, display: '350–550k' },
        { label: 'Bear case', value: 130, display: '80–180k' },
      ] },
  ],
  'cultural-expo': [
    { type: 'matrix', place: 'side-before', anchor: 'Hospitality', cap: 'Sectoral GDP impact', rows: [
      { name: 'Lodging (hotels)', level: 3, lead: true },
      { name: 'Food & beverage', level: 2 },
      { name: 'Aviation', level: 2 },
      { name: 'Retail & transport', level: 1 },
    ] },
    { type: 'timeline', place: 'full-after', anchor: 'visitor volume', cap: 'Visitor volume by quarter', rows: [
      { t: 'Q1 (Jan–Mar)', d: 'Baseline-plus demand; occupancy 76–80%' },
      { t: 'Q2–Q3 (Apr–Sep)', d: 'Peak programming; occupancy 84–92%' },
      { t: 'Q4 (Oct–Dec)', d: 'Year-end holidays; occupancy 82–88%' },
    ] },
    { type: 'matrix', place: 'side-before', anchor: 'Bull', cap: 'Scenario visitor outcomes', rows: [
      { name: 'Bull: 12M visitors', level: 3, lead: true },
      { name: 'Base: 9M visitors', level: 2 },
      { name: 'Bear: 6.5M visitors', level: 1 },
    ] },
    { type: 'big', place: 'side-before', anchor: 'Airline capacity', v: '90–120K', l: 'Annual air-movement capacity lift', s: '4–6 weekly widebody rotations' },
    { type: 'line', place: 'full-after', anchor: 'occupancy', cap: 'Hotel occupancy by quarter · % (midpoints)',
      x: ['Q1', 'Q2', 'Q3', 'Q4'],
      series: [
        { name: 'Occupancy', values: [78, 88, 88, 85], lead: true },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'Sectoral', cap: 'Incremental GDP by sector · $M (base)',
      bars: [
        { label: 'Hospitality', value: 2040, display: '$2.04B' },
        { label: 'Aviation', value: 580, display: '$580M' },
        { label: 'Retail & Transport', value: 485, display: '$485M' },
        { label: 'Venue Operations', value: 308, display: '$308M' },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'Total Incremental GDP', cap: 'Total GDP impact · by scenario ($B)',
      bars: [
        { label: 'Bull', value: 7.15, display: '$5.9–8.4B' },
        { label: 'Base', value: 4.9, display: '$4.3–5.5B' },
        { label: 'Bear', value: 2.5, display: '$2.1–2.9B' },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'visitor', cap: 'Visitor composition · by segment (%)',
      bars: [
        { label: 'Festival / performance', value: 38, display: '38%' },
        { label: 'Heritage / museum', value: 33, display: '33%' },
        { label: 'Culinary / wellness', value: 18, display: '18%' },
        { label: 'Educational / group', value: 13, display: '13%' },
      ] },
    // 03 Core Findings — incremental room revenue is unevenly distributed: the
    // report states 4–5 star hotels capture 55–65%, 3-star + budget 25–35%.
    { type: 'bar', place: 'side-before', anchor: 'star hotels capture', cap: 'Incremental room revenue · by hotel class (%)',
      bars: [
        { label: 'Luxury (4–5 star)', value: 60, display: '55–65%' },
        { label: '3-star + budget', value: 30, display: '25–35%' },
      ] },
  ],
  'microfinance': [
    { type: 'matrix', place: 'side-before', anchor: 'credit amount', cap: 'Drivers of economic empowerment', rows: [
      { name: 'Credit amount received', level: 3, lead: true },
      { name: 'Number of training sessions', level: 3 },
      { name: 'Age & education level', level: 2 },
      { name: 'Prior business experience', level: 1 },
    ] },
    { type: 'timeline', place: 'full-after', anchor: 'baseline monthly household income', cap: 'Business formation across 36 months', rows: [
      { t: 'Months 1–6', d: 'Entry: loan disbursement + business registration' },
      { t: 'Months 6–18', d: 'Stabilization: first revenue cycle, debt servicing' },
      { t: 'Months 18–36', d: 'Scaling: hiring, input expansion, market reach' },
    ] },
    { type: 'big', place: 'side-before', anchor: 'business profit', v: '45–75%', l: 'Business profit increase', s: 'World Bank Zambia RCT' },
    { type: 'matrix', place: 'side-before', anchor: 'scenario', cap: 'Scenario income outcomes', rows: [
      { name: 'Optimistic: $180/mo gain', level: 3, lead: true },
      { name: 'Base: $115/mo gain', level: 2 },
      { name: 'Conservative: $65/mo gain', level: 1 },
    ] },
    { type: 'line', place: 'full-after', anchor: 'multiplier', cap: 'Economic multiplier · by scenario',
      x: ['M6', 'M18', 'M36'],
      series: [
        { name: 'Optimistic', values: [1.6, 2.1, 2.55] },
        { name: 'Base', values: [1.4, 1.8, 2.08], lead: true },
        { name: 'Conservative', values: [1.2, 1.4, 1.65] },
      ] },
    { type: 'line', place: 'full-after', anchor: 'survival', cap: 'Business survival · by scenario (%)',
      x: ['M12', 'M24', 'M36'],
      series: [
        { name: 'Market-integrated', values: [94, 88, 82] },
        { name: 'Credit + training', values: [92, 84, 76], lead: true },
        { name: 'Credit only', values: [90, 76, 68] },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'business profit', cap: 'Income gains · World Bank RCT (%)',
      bars: [
        { label: 'Business profit', value: 52, display: '35–75%' },
        { label: 'Household income', value: 40, display: '25–56%' },
      ] },
    { type: 'line', place: 'full-after', anchor: '310.10 billion', cap: 'Global microfinance market · $B',
      x: ['2025', '2030', '2035'],
      series: [
        { name: 'Market size', values: [310, 593, 876], lead: true },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'business formation', cap: 'New business registrations · by scenario (24mo)',
      bars: [
        { label: 'Optimistic', value: 19200, display: '19,200' },
        { label: 'Base', value: 13800, display: '13,800' },
        { label: 'Conservative', value: 8500, display: '8,500' },
      ] },
  ],
  'residency-visa': [
    { type: 'big', place: 'side-before', anchor: 'net skilled inflow', v: '0.8–1.2%', l: 'Year 1–2 skilled inflow rate', s: 'Of working-age population' },
    { type: 'matrix', place: 'side-before', anchor: 'Housing demand pressure', cap: 'Gateway-city housing impact', rows: [
      { name: 'Prime gateway (CBD/tech hub)', level: 3, lead: true },
      { name: 'Secondary ring (6–10km)', level: 2 },
      { name: 'Peripheral (15km+)', level: 1 },
    ] },
    { type: 'timeline', place: 'full-after', anchor: 'Bull Case', cap: 'Scenario outcomes by Year 5', rows: [
      { t: 'Bull case', d: '3.8–4.2% inflow; $18–24B greenfield FDI' },
      { t: 'Base case', d: '2.1–2.8% inflow; $10–14B greenfield FDI' },
      { t: 'Bear case', d: '0.9–1.3% inflow; $4–6B greenfield FDI' },
    ] },
    { type: 'big', place: 'side-before', anchor: 'vulnerabilities', v: '65–75%', l: 'Sectoral-concentration risk probability', s: 'Tech, finance, healthcare' },
    { type: 'line', place: 'full-after', anchor: 'Bull Case', cap: 'Skilled inflow trajectory · % of workforce',
      x: ['Y1', 'Y3', 'Y5', 'Y10'],
      series: [
        { name: 'Bull', values: [1.2, 2.8, 4.0, 4.2] },
        { name: 'Base', values: [1.0, 2.45, 2.8, 3.5], lead: true },
        { name: 'Bear', values: [0.8, 1.1, 1.1, 1.2] },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'Technology and finance', cap: 'Sectoral mix of Year 1–2 inflow',
      bars: [
        { label: 'Technology', value: 42, display: '42%' },
        { label: 'Finance', value: 38, display: '38%' },
        { label: 'Healthcare', value: 12, display: '12%' },
        { label: 'Other', value: 8, display: '8%' },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'Housing demand pressure', cap: 'Housing price rise · Year 1–10 (%)',
      bars: [
        { label: 'Prime gateway', value: 42, display: '35–50%' },
        { label: 'Secondary ring', value: 23, display: '18–28%' },
        { label: 'Peripheral', value: 8, display: '5–12%' },
      ] },
    { type: 'line', place: 'full-after', anchor: 'Geographic origin', cap: 'Inflow source mix over time · %',
      x: ['Year 1–2', 'Year 3–5', 'Year 6–10'],
      series: [
        { name: 'Tier-1 developed', values: [65, 55, 45], lead: true },
        { name: 'Tier-2 emerging', values: [20, 35, 45] },
      ] },
    // Base-case trajectory table — housing affordability index (100 = baseline)
    // erodes over the program: Y1–2 92–96, Y3–5 65–75, Y6–7 58–68. Real 3-point
    // series, midpoints charted.
    { type: 'line', place: 'side-before', anchor: 'Affordability Index (100 = baseline)',
      cap: 'Housing affordability index · base case (100 = baseline)',
      x: ['Year 1–2', 'Year 3–5', 'Year 6–7'],
      series: [
        { name: 'Affordability index', values: [94, 70, 63], lead: true, endLabel: '58–68' },
      ] },
  ],
  'climate-adaptation': [
    { type: 'big', place: 'side-before', anchor: 'coastal port infrastructure', v: '40–60%', l: 'Port infrastructure at risk', s: 'By 2035–2040 · chronic flooding' },
    { type: 'matrix', place: 'side-before', anchor: 'Bull Case', cap: 'Three scenarios: outcomes by 2040', rows: [
      { name: 'Bull case', level: 3, lead: true },
      { name: 'Base case', level: 2 },
      { name: 'Bear case', level: 1 },
    ] },
    { type: 'timeline', place: 'full-after', anchor: 'Phase 1', cap: 'Deployment roadmap through 2040', rows: [
      { t: 'Years 1–3', d: 'Port surge barriers, mangrove pilots, early-warning systems' },
      { t: 'Years 4–7', d: 'Property elevation, freshwater storage, energy hardening' },
      { t: 'Years 8–14', d: 'Coverage completed; 6,500–8,200 permanent maintenance roles' },
    ] },
    { type: 'big', place: 'side-before', anchor: 'mangrove restoration projects fail', v: '70%', l: 'Global restoration project failures', s: 'Without sustained funding' },
    { type: 'line', place: 'full-after', anchor: 'Bull Case', cap: 'Avoided losses · $B by scenario',
      x: ['2028', '2032', '2036', '2040'],
      series: [
        { name: 'Bull', values: [2.4, 8.5, 14.8, 17.4] },
        { name: 'Base', values: [1.8, 5.9, 11.2, 13.1], lead: true },
        { name: 'Bear', values: [0.9, 3.2, 5.9, 7.2] },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'jobs', cap: 'Resilient jobs by category (base)',
      bars: [
        { label: 'Construction delivery', value: 14750, display: '14.8k' },
        { label: 'Operations & maintenance', value: 3925, display: '3.9k' },
        { label: 'Green economy', value: 2975, display: '3.0k' },
      ] },
    { type: 'line', place: 'full-after', anchor: 'GDP Protected', cap: 'GDP protected · $B by scenario',
      x: ['2028', '2032', '2036', '2040'],
      series: [
        { name: 'Bull', values: [3.2, 16.8, 39.2, 57.5] },
        { name: 'Base', values: [2.1, 12.6, 29.4, 48.5], lead: true },
        { name: 'Bear', values: [0.9, 6.3, 17.6, 33.0] },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'avoided loss', cap: 'Avoided loss by measure · % property value',
      bars: [
        { label: 'Seawalls & surge barriers', value: 34, display: '28–40%' },
        { label: 'Structural elevation', value: 30, display: '25–35%' },
        { label: 'Green-gray integrated', value: 26, display: '20–32%' },
        { label: 'Mangrove & wetlands', value: 18, display: '15–22%' },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'Phase 1', cap: 'Phase 1 capital · by infrastructure ($M)',
      bars: [
        { label: 'Port surge barriers', value: 875, display: '$875M' },
        { label: 'Mangrove restoration', value: 450, display: '$450M' },
        { label: 'Stormwater systems', value: 350, display: '$350M' },
        { label: 'Workforce development', value: 175, display: '$175M' },
      ] },
  ],
  'sovereign-ai': [
    { type: 'big', place: 'side-before', anchor: 'non-oil GDP', v: '$408B', l: 'Non-oil GDP (2025 baseline)', s: 'Current size to diversify' },
    { type: 'timeline', place: 'full-after', anchor: '$25B', cap: 'Infrastructure rollout timeline', rows: [
      { t: 'Q2 2027', d: 'Phase 1 operational: 200,000 TFLOPS compute' },
      { t: 'Q4 2028', d: 'Phase 2 launch: 500,000 TFLOPS; firm relocation begins' },
      { t: 'End 2030', d: 'Phase 3: 800,000–1.2M TFLOPS full capacity' },
      { t: '2033', d: '40–60 global AI firms; digital economy at 18%+' },
    ] },
    { type: 'matrix', place: 'side-before', anchor: 'execution pathways', cap: 'Scenario outcomes by 2033', rows: [
      { name: 'Bull case', level: 3, lead: true },
      { name: 'Base case', level: 2 },
      { name: 'Bear case', level: 1 },
    ] },
    { type: 'big', place: 'side-before', anchor: 'AI/ML engineers', v: '400–500K', l: 'Global AI/ML engineers', s: 'Acute supply constraint · 2026' },
    { type: 'line', place: 'full-after', anchor: '8% to 18%', cap: 'Digital economy share · % of non-oil GDP',
      x: ['2026', '2028', '2030', '2033'],
      series: [
        { name: 'Bull', values: [8, 14.5, 16.8, 20] },
        { name: 'Base', values: [8, 12.8, 14.0, 15], lead: true },
        { name: 'Bear', values: [8, 11.2, 11.5, 11] },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'global AI firms', cap: 'Global AI firms relocating · by 2033',
      bars: [
        { label: 'Bull', value: 55, display: '50–60' },
        { label: 'Base', value: 45, display: '40–50' },
        { label: 'Bear', value: 30, display: '25–35' },
      ] },
    { type: 'line', place: 'full-after', anchor: 'high-skill', cap: 'Cumulative high-skill jobs · by scenario',
      x: ['2027', '2029', '2031', '2033'],
      series: [
        { name: 'Bull', values: [3700, 12500, 24500, 37700] },
        { name: 'Base', values: [3500, 10550, 18900, 25750], lead: true },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'compute', cap: 'Data-center capacity · TFLOPS by phase',
      bars: [
        { label: 'Phase 1 (2027)', value: 200000, display: '200K' },
        { label: 'Phase 2 (2030)', value: 500000, display: '500K' },
        { label: 'Phase 3 (2033)', value: 1100000, display: '1.1M' },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'startups', cap: 'Local startups scaling to Series B+ · by scenario',
      bars: [
        { label: 'Bull', value: 350, display: '300–400' },
        { label: 'Base', value: 225, display: '200–250' },
        { label: 'Bear', value: 100, display: '80–120' },
      ] },
    // 03 Core Findings — the 12,000+ cumulative high-skill jobs break down by
    // source (report: direct infra 3,000 + venture-backed 4,500 + inbound 2,500
    // + supporting services 2,000 = 12,000). Real part-of-whole → donut.
    { type: 'pie', place: 'side-before', anchor: 'lower-middle scenario', cap: 'High-skill jobs · by source (of 12,000+)',
      slices: [
        { label: 'Venture-backed firms', value: 4500, display: '4,500' },
        { label: 'Direct infrastructure', value: 3000, display: '3,000' },
        { label: 'Inbound firm expansion', value: 2500, display: '2,500' },
        { label: 'Supporting services', value: 2000, display: '2,000' },
      ] },
  ],
  'honduras-remittance': [
    { type: 'big', place: 'side-before', anchor: '25.7%', v: '$9B', l: 'Annual remittance inflows', s: '2024 baseline · Honduras' },
    // 02 Situation — current remittance flow splits formal vs informal (report:
    // "65–70% through formal channels ... 30–35% through informal channels").
    // Real part-of-whole → donut.
    { type: 'pie', place: 'side-before', anchor: 'through formal channels', cap: 'Remittance flow · by channel today (%)',
      slices: [
        { label: 'Formal (banks, MTOs)', value: 67.5, display: '65–70%' },
        { label: 'Informal (coyotes, networks)', value: 32.5, display: '30–35%' },
      ] },
    { type: 'timeline', place: 'full-after', anchor: 'three channels', cap: 'Multiplier transmission · 5-year', rows: [
      { t: 'Year 1–2', d: 'Household income rises as fees fall; consumption increases' },
      { t: 'Year 2–3', d: 'Formal adoption lifts loan origination; deposits expand lending' },
      { t: 'Year 3–5', d: 'Microfinance borrowers hire, invest, drive retail activity' },
    ] },
    { type: 'matrix', place: 'side-before', anchor: 'adoption trajectories', cap: 'Year-5 stablecoin penetration', rows: [
      { name: 'Bull case', level: 3, lead: true },
      { name: 'Base case', level: 2 },
      { name: 'Bear case', level: 1 },
    ] },
    { type: 'big', place: 'side-before', anchor: 'risk clusters', v: '55–65%', l: 'Probability a major risk materializes', s: 'Monte Carlo simulation' },
    { type: 'line', place: 'full-after', anchor: 'multiplier', cap: 'Household income retained · $M by scenario',
      x: ['Y1', 'Y3', 'Y5'],
      series: [
        { name: 'Bull', values: [315, 810, 1140], lead: true },
        { name: 'Base', values: [180, 375, 525] },
        { name: 'Bear', values: [52, 92, 127] },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'fee', cap: 'Year-5 fees preserved · $M by scenario',
      bars: [
        { label: 'Bull case', value: 1140, display: '$1.08–1.2B' },
        { label: 'Base case', value: 525, display: '$450–600M' },
        { label: 'Bear case', value: 127, display: '$75–180M' },
      ] },
    { type: 'line', place: 'full-after', anchor: 'stablecoin rails', cap: 'Remittances via stablecoin · % by scenario',
      x: ['Y1', 'Y3', 'Y5'],
      series: [
        { name: 'Bull', values: [10, 31, 57], lead: true },
        { name: 'Base', values: [4, 15, 28] },
        { name: 'Bear', values: [1, 2, 3] },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'Formal account', cap: 'Formal accounts · Year 5 by scenario',
      bars: [
        { label: 'Bull', value: 2.15, display: '2.15M' },
        { label: 'Base', value: 0.98, display: '975K' },
        { label: 'Bear', value: 0.23, display: '225K' },
      ] },
    { type: 'line', place: 'full-after', anchor: 'Cumulative GDP', cap: 'Cumulative GDP lift · $M (bull)',
      x: ['2026', '2027', '2028', '2029', '2030'],
      series: [
        { name: 'Cumulative lift', values: [180, 520, 980, 1540, 2180], lead: true },
      ] },
    // 01 Executive Summary — the OTHER real column of the same five-year table:
    // the annual stablecoin multiplier effect on GDP growth (%), 2026–2030.
    { type: 'line', place: 'side-before', anchor: 'The Five-Year Consumption Multiplier',
      cap: 'Stablecoin multiplier effect on GDP growth (%)',
      x: ['2026', '2027', '2028', '2029', '2030'],
      series: [
        { name: 'Multiplier effect', values: [0.3, 1.1, 1.6, 1.8, 1.9], lead: true, endLabel: '+1.9%' },
      ] },
  ],
  'ai-whitecollar': [
    { type: 'timeline', place: 'full-after', anchor: 'white-collar displacement', cap: 'Automation wave timeline', rows: [
      { t: '2026–2027', d: 'Finance, legal, admin face 25–35% automation probability' },
      { t: '2027–2028', d: 'Mid-career professionals face delayed but significant displacement' },
      { t: '2028–2030', d: 'Retraining bottleneck peaks; unemployment spikes' },
      { t: '2029–2031', d: 'Paths diverge by policy: stabilization vs. demand collapse' },
    ] },
    { type: 'big', place: 'side-before', anchor: 'economic trajectories', v: '0.5–1.5pp', l: 'GDP growth swing by policy', s: 'Vs. market-only path' },
    { type: 'matrix', place: 'side-before', anchor: 'Unemployment', cap: 'Pessimistic-scenario unemployment', rows: [
      { name: 'United States', level: 3, lead: true },
      { name: 'China (urban)', level: 3 },
      { name: 'Singapore', level: 2 },
      { name: 'UAE (citizens)', level: 1 },
    ] },
    { type: 'big', place: 'side-before', anchor: 'fiscal', v: '0.3–0.8%', l: 'Annual retraining cost required', s: '% of GDP · prevents cascade' },
    { type: 'line', place: 'full-after', anchor: 'GDP growth', cap: 'US GDP growth · by policy path (%)',
      x: ['2026', '2027', '2029', '2031'],
      series: [
        { name: 'Optimistic', values: [2.5, 2.4, 2.4, 2.4] },
        { name: 'Base', values: [2.2, 2.1, 2.0, 1.9], lead: true },
        { name: 'Pessimistic', values: [2.2, 1.9, 1.7, 1.6] },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'Unemployment', cap: 'Pessimistic-case unemployment · 2031',
      bars: [
        { label: 'United States', value: 9, display: '~9%' },
        { label: 'China (urban)', value: 8, display: '~8%' },
        { label: 'Singapore', value: 5, display: '~5%' },
        { label: 'UAE (citizens)', value: 3, display: '~3%' },
      ] },
    { type: 'line', place: 'full-after', anchor: 'Unemployment remains anchored', cap: 'Unemployment · base case (%)',
      x: ['2026', '2027', '2028', '2029', '2031'],
      series: [
        { name: 'United States', values: [4.1, 4.8, 5.3, 5.7, 5.85], lead: true },
        { name: 'China', values: [5.1, 5.3, 5.4, 5.5, 5.95] },
        { name: 'Singapore', values: [2.4, 2.7, 2.95, 3.2, 3.3] },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'automation probability', cap: 'Task automation exposure · by sector (%)',
      bars: [
        { label: 'Administrative/HR', value: 32, display: '32%' },
        { label: 'Finance & accounting', value: 30, display: '30%' },
        { label: 'Legal services', value: 28, display: '28%' },
        { label: 'Sales/service', value: 22, display: '22%' },
      ] },
    { type: 'line', place: 'full-after', anchor: 'Income inequality', cap: 'Gini coefficient · base case by economy',
      x: ['2026', '2028', '2029', '2031'],
      series: [
        { name: 'China', values: [0.47, 0.48, 0.495, 0.51] },
        { name: 'United States', values: [0.42, 0.44, 0.455, 0.47], lead: true },
        { name: 'Singapore', values: [0.43, 0.44, 0.445, 0.465] },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'fiscal balance', cap: '2031 fiscal balance · % of GDP',
      bars: [
        { label: 'UAE', value: 2.45, display: '+2.5%' },
        { label: 'China', value: 1.3, display: '+1.3%' },
        { label: 'Singapore', value: 0.5, display: '+0.5%' },
        { label: 'United States', value: -5.0, display: '−5.0%' },
      ] },
  ],
  'ai-labor-buffers': [
    { type: 'big', place: 'side-before', anchor: 'automation exposure', v: '20%', l: 'US employment, high automation', s: '50%+ task displacement' },
    { type: 'matrix', place: 'side-before', anchor: 'retraining', cap: 'Buffer regimes by outcome', rows: [
      { name: 'Singapore (wage insurance)', level: 1, lead: true },
      { name: 'China (state reallocation)', level: 1 },
      { name: 'US (market retraining)', level: 2 },
      { name: 'UAE (sovereign dividend)', level: 3 },
    ] },
    { type: 'timeline', place: 'full-after', anchor: 'trigger', cap: 'Sequential trigger activation', rows: [
      { t: 'Year 1–2 (early)', d: 'Unemployment +0.5pp; retraining grants, wage-insurance pilots' },
      { t: 'Year 3–5 (moderate)', d: 'Unemployment +1.0–1.5pp; full retraining, dividend scaling' },
      { t: 'Year 6–10 (acute)', d: 'Structural unemployment >5.5%; emergency income support' },
    ] },
    { type: 'line', place: 'full-after', anchor: 'unemployment', cap: '10-year unemployment · by buffer regime (%)',
      x: ['Y1', 'Y3', 'Y5', 'Y10'],
      series: [
        { name: 'US market retraining', values: [4.2, 5.5, 4.8, 4.35], lead: true },
        { name: 'Singapore wage insurance', values: [2.3, 4.5, 3.8, 3.3] },
        { name: 'China state reallocation', values: [5.8, 2.9, 2.7, 3.0] },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'fiscal cost per job', cap: 'Fiscal cost per job protected · $K',
      bars: [
        { label: 'China', value: 18, display: '$16–20K' },
        { label: 'US', value: 20, display: '$18–22K' },
        { label: 'Singapore', value: 26, display: '$24–28K' },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'income recovery', cap: 'Months to 80% income recovery',
      bars: [
        { label: 'Singapore', value: 13, display: '12–15mo' },
        { label: 'US', value: 21, display: '18–24mo' },
        { label: 'China', value: 30, display: '24–36mo' },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'automation', cap: 'Automation exposure · by occupation (%)',
      bars: [
        { label: 'Routine manufacturing', value: 70, display: '60–80%' },
        { label: 'Data entry / admin', value: 65, display: '55–75%' },
        { label: 'Transport / logistics', value: 60, display: '50–70%' },
        { label: 'Customer service', value: 55, display: '45–65%' },
        { label: 'Sales / relationship', value: 40, display: '30–50%' },
      ] },
    // Income-Recovery-Pathways table: two more real regime comparisons not yet
    // charted — permanent wage scarring and Year-5 household consumption vs
    // baseline, across the four policy regimes (US / UAE / Singapore / China).
    { type: 'bar', place: 'side-before', anchor: 'Permanent wage scarring', cap: 'Permanent wage scarring post-recovery (%)',
      bars: [
        { label: 'China reallocation', value: 15, display: '12–18%' },
        { label: 'US market retraining', value: 10, display: '8–12%' },
        { label: 'Singapore wage insurance', value: 3, display: '2–4%' },
        { label: 'UAE dividend', value: 0, display: 'None' },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'fiscal-stability frontier', cap: 'Year-5 household consumption vs baseline (%)',
      bars: [
        { label: 'UAE dividend', value: 100, display: '98–102%' },
        { label: 'Singapore wage insurance', value: 96.5, display: '95–98%' },
        { label: 'US market retraining', value: 90, display: '88–92%' },
        { label: 'China reallocation', value: 85, display: '82–88%' },
      ] },
  ],
  'sovereign-ai-funds': [
    { type: 'matrix', place: 'side-before', anchor: 'sovereign wealth funds', cap: 'Capital-allocation philosophies', rows: [
      { name: 'UAE infrastructure', level: 2, lead: true },
      { name: 'Singapore research', level: 3 },
      { name: 'Saudi startup', level: 2 },
    ] },
    { type: 'big', place: 'side-before', anchor: 'technology companies are reporting', v: '20%', l: 'UAE tech job growth', s: '2025–2026 · build + ops roles' },
    { type: 'timeline', place: 'full-after', anchor: 'bifurcate', cap: 'Scenario divergence: Year 5–7', rows: [
      { t: 'Year 1–3', d: 'Infrastructure deployment; talent recruitment; startups launch' },
      { t: 'Year 4–5', d: 'First research cohorts graduate; compute platforms operational' },
      { t: 'Year 5–7', d: 'Bifurcation point: Bull / Base / Bear trajectories solidify' },
      { t: 'Year 8–10', d: 'Infrastructure maturity; ecosystem effects compound' },
    ] },
    { type: 'matrix', place: 'side-before', anchor: 'Risk', cap: 'Risk severity by pathway', rows: [
      { name: 'UAE infrastructure', level: 3, lead: true },
      { name: 'Singapore research', level: 2 },
      { name: 'Saudi startup', level: 3 },
    ] },
    { type: 'line', place: 'full-after', anchor: 'TFP', cap: 'Total factor productivity · 15-yr scenarios (%)',
      x: ['Y1', 'Y5', 'Y10', 'Y15'],
      series: [
        { name: 'Bull', values: [0.8, 2.1, 2.9, 3.2] },
        { name: 'Base', values: [0.5, 1.5, 2.0, 2.1], lead: true },
        { name: 'Bear', values: [0.2, 0.8, 1.1, 1.3] },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'sovereign wealth funds', cap: 'AI capital allocation · $B by fund',
      bars: [
        { label: 'UAE infrastructure', value: 100, display: '$100B' },
        { label: 'Singapore research', value: 100, display: '$100B' },
        { label: 'Saudi startup', value: 100, display: '$100B' },
      ] },
    // 15-year scenario table — three more real fund-specific outcomes not yet
    // charted: UAE compute-export revenue, Singapore researcher retention, and
    // Saudi startup-exit rate (Bull vs Base columns from the same table).
    { type: 'bar', place: 'side-before', anchor: 'compute export', cap: 'UAE compute-export revenue · Yr 15 ($B)',
      bars: [
        { label: 'Bull case', value: 10, display: '$8–12B' },
        { label: 'Base case', value: 5, display: '$4–6B' },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'Researcher retention', cap: 'Singapore researcher retention (%)',
      bars: [
        { label: 'Bull case', value: 75, display: '75%' },
        { label: 'Base case', value: 57.5, display: '55–60%' },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'Startup exit rate', cap: 'Saudi startup-exit rate · 15-yr (%)',
      bars: [
        { label: 'Bull case', value: 50, display: '50%+' },
        { label: 'Base case', value: 35, display: '30–40%' },
      ] },
  ],
  'taylor-swift': [
    { type: 'matrix', place: 'side-before', anchor: 'constrained supply', cap: 'Tourism capacity entering 2026', rows: [
      { name: 'Changi Airport', level: 3, lead: true },
      { name: 'Hotel inventory', level: 3 },
      { name: 'National Stadium', level: 2 },
      { name: 'Ground transport', level: 2 },
    ] },
    { type: 'timeline', place: 'full-after', anchor: 'multiplier', cap: 'Economic transmission across rounds', rows: [
      { t: 'Round 1', d: 'Fans spend S$500M: accommodation, F&B, retail, aviation' },
      { t: 'Round 2', d: 'Businesses buy from domestic suppliers: S$180–220M secondary' },
      { t: 'Round 3', d: 'Employees spend wages: S$140–180M tertiary' },
      { t: 'Net impact', d: 'GDP contribution reaches S$900M–1.1B after leakage' },
    ] },
    { type: 'matrix', place: 'side-before', anchor: 'three distinct scenarios', cap: 'Bull · Base · Bear outcomes', rows: [
      { name: 'Bull: S$650–750M', level: 3, lead: true },
      { name: 'Base: S$450–550M', level: 2 },
      { name: 'Bear: S$300–400M', level: 1 },
    ] },
    { type: 'big', place: 'side-before', anchor: 'three channels', v: 'S$630–950M', l: 'Residual impact with mitigation', s: '80% successful risk management' },
    // Bear/Base/Bull are SCENARIOS, not time — a line falsely implies a smooth
    // progression between them. Rendered as a bar (categorical comparison). The
    // GDP-impact figure is the headline; direct-spending shown via `display`.
    { type: 'bar', place: 'full-after', anchor: 'multiplier', cap: 'GDP contribution · S$M by scenario',
      bars: [
        { label: 'Bull', value: 1655, display: 'S$1,655M' },
        { label: 'Base', value: 1000, display: 'S$1,000M' },
        { label: 'Bear', value: 585, display: 'S$585M' },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'F&B', cap: 'F&B revenue by channel · S$M',
      bars: [
        { label: 'Venue catering', value: 102.5, display: 'S$102.5M' },
        { label: 'Hotel F&B', value: 42.5, display: 'S$42.5M' },
        { label: 'Independent rest.', value: 36.5, display: 'S$36.5M' },
        { label: 'Hawker centers', value: 23, display: 'S$23M' },
        { label: 'Beverage & nightlife', value: 20, display: 'S$20M' },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'direct spending', cap: 'Direct spending by channel · S$M',
      bars: [
        { label: 'Accommodation', value: 175, display: '35–40%' },
        { label: 'Retail & entertainment', value: 137, display: '25–30%' },
        { label: 'Induced spending', value: 112, display: '20–25%' },
        { label: 'Aviation & transport', value: 87, display: '15–20%' },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'multiplier', cap: 'GDP multiplier · by sector',
      bars: [
        { label: 'Accommodation', value: 2.1, display: '1.9–2.3x' },
        { label: 'Overall tour', value: 2.0, display: '1.8–2.2x' },
        { label: 'Aviation', value: 1.6, display: '1.5–1.7x' },
        { label: 'F&B & retail', value: 1.35, display: '1.2–1.6x' },
      ] },
    { type: 'bar', place: 'side-before', anchor: 'occupancy', cap: 'Hotel occupancy · by scenario (%)',
      bars: [
        { label: 'Bull', value: 96.5, display: '~96%' },
        { label: 'Base', value: 94, display: '92–96%' },
        { label: 'Bear', value: 88.5, display: '85–92%' },
      ] },
    // Accommodation multiplier — a S$150 nightly room rate cascades into local
    // supplier spend (report: laundry S$45–60, food S$35–45, maintenance
    // S$20–25, wages S$30–40 → midpoints sum to S$150). Real part-of-whole.
    { type: 'pie', place: 'side-before', anchor: 'hotel remits', cap: 'How a S$150 room rate cascades (S$)',
      slices: [
        { label: 'Laundry services', value: 52.5, display: 'S$45–60' },
        { label: 'Food suppliers', value: 40, display: 'S$35–45' },
        { label: 'Direct wages', value: 35, display: 'S$30–40' },
        { label: 'Maintenance', value: 22.5, display: 'S$20–25' },
      ] },
  ],
  'us-macro-2024': [
    { type: 'bar', place: 'full-after', anchor: 'These dynamics move the Federal Reserve toward monetary', cap: '2024 core PCE — each desk, and the number they settled on', bars: [{ label: 'Fed Chair', value: 2.75, display: '2.5-3.0%' }, { label: 'SIB executive', value: 3.0, display: '2.8-3.2%' }, { label: 'Integrated forecast', value: 3.3, display: '3.1-3.5%' }] },
    { type: 'big', place: 'side-before', anchor: 'Parameterization of Agent Classes and Operational Decision', v: '5% to 2.3%', l: 'Q3 2023 annualised growth to the 2024 forecast', s: 'The deceleration the whole run is built to measure' },
    { type: 'bar', place: 'full-after', anchor: 'As simulated unemployment rises from', cap: 'Unemployment by scenario, midpoint', bars: [{ label: 'Bull, 25%', value: 3.65, display: '3.5-3.8%' }, { label: 'Base, 50%', value: 4.1, display: '3.9-4.3%' }, { label: 'Bear, 25%', value: 4.85, display: '4.5-5.2%' }] },
    { type: 'matrix', place: 'side-before', anchor: 'The simulation reveals that the', cap: 'When the first cut lands', rows: [{ name: 'SIB executive: mid-to-late Q3', level: 3, lead: true }, { name: 'Fed Chair: late Q3 to Q4', level: 2 }, { name: 'Integrated: late Q3 to Q4', level: 2 }] },
    { type: 'bar', place: 'full-after', anchor: 'GDP growth moderating to', cap: 'The integrated 2024 forecast, midpoints', bars: [{ label: 'Real GDP growth', value: 2.3, display: '2.3%' }, { label: 'Unemployment', value: 4.1, display: '4.1%' }, { label: 'Core PCE', value: 3.3, display: '3.3%' }, { label: 'Fed funds, year-end', value: 4.5, display: '4.5%' }] },
    { type: 'matrix', place: 'side-before', anchor: 'The Federal Reserve and systemically important banks', cap: 'Year-end rate path - who wants what', rows: [{ name: 'Fed Chair: hold 5.25-5.50% through Q2', level: 3, lead: true }, { name: 'Systemically important banks: 4.5-5.0%', level: 2 }, { name: 'Integrated forecast: 4.25-4.75%', level: 1 }] },
    { type: 'bar', place: 'full-after', anchor: 'Core Scenario Framework', cap: 'Real GDP growth by scenario, midpoint (probability in label)', bars: [{ label: 'Bull, 25%', value: 3.05, display: '2.8-3.3%' }, { label: 'Base, 50%', value: 2.6, display: '2.3-2.9%' }, { label: 'Bear, 25%', value: 1.55, display: '1.1-2.0%' }] },
    { type: 'big', place: 'side-before', anchor: 'Labor market slack emerging across', v: '3.9-4.3%', l: 'Unemployment, 2024', s: 'The slack is the mechanism that delivers the disinflation' },
    { type: 'timeline', place: 'full-after', anchor: 'Three Distinct Paths for', cap: 'Rate-path sequencing in the base case', rows: [{ t: 'Q1-Q2', d: 'Hold at 5.25-5.50% - inflation credibility prioritised' }, { t: 'Late Q3', d: 'First cut, 25-50 bps, as labour slack becomes visible' }, { t: 'Q4', d: 'Second cut; year-end lands at 4.25-4.75%' }] },
    { type: 'matrix', place: 'side-before', anchor: 'While the integrated forecast spans real GDP growth', cap: 'Bear-case triggers, any one sufficient', rows: [{ name: 'Unemployment above 4.5%', level: 3, lead: true }, { name: 'Core PCE stalled above 3.2% through Q3', level: 2 }, { name: 'Commercial real-estate defaults accelerate', level: 2 }] },
  ],
  'gold-2024': [
    { type: 'matrix', place: 'side-before', anchor: 'Demand Aggregation Framework and October', cap: 'The four constituencies aggregated', rows: [{ name: 'Central banks - reserve accumulation', level: 3, lead: true }, { name: 'Institutional investors - allocation', level: 2 }, { name: 'Jewellery retailers - procurement', level: 2 }, { name: 'Mining producers - supply response', level: 1 }] },
    { type: 'big', place: 'side-before', anchor: 'Central Banks Driving Structural Accumulation', v: '$1,800-2,400', l: 'The full tail band the run allowed', s: 'The outturn of $2,388 sat inside the tail but above the headline' },
    { type: 'big', place: 'side-before', anchor: 'Jewellery Demand Forms Soft Floor but Lacks Conviction', v: '35-50%', l: '2024 procurement locked by October 2023', s: 'Below the historical norm - the floor was softer than usual' },
    { type: 'bar', place: 'full-after', anchor: 'Central bank gold accumulation emerges as the dominant', cap: 'Average 2024 gold price - forecasts against the outturn', bars: [{ label: 'Outturn (World Bank)', value: 2388, display: '$2,388' }, { label: 'This run (midpoint)', value: 2000, display: '$1,950-2,050' }, { label: 'World Bank forecast', value: 1900, display: '$1,900' }] },
    { type: 'big', place: 'side-before', anchor: 'Central banks operationalized', v: '$2,050-2,350', l: 'The PBOC\'s own valuation band', s: 'Framed as permanent de-dollarisation, not a cyclical trade' },
    { type: 'matrix', place: 'side-before', anchor: 'Structural Shift from Cyclical Reserve Asset to Permanent', cap: 'Conviction by constituency', rows: [{ name: 'Central banks - structural accumulation', level: 3, lead: true }, { name: 'Institutional investors - conditional on real rates', level: 2 }, { name: 'Jewellery retailers - soft floor, low conviction', level: 1 }] },
    { type: 'bar', place: 'full-after', anchor: 'Rather than converging on a single forecast', cap: 'The run\'s own scenario bands, with stated probabilities', bars: [{ label: 'Bull, 25%', value: 2275, display: '$2,150-2,400+' }, { label: 'Base, 60%', value: 2075, display: '$2,000-2,150' }, { label: 'Bear, 15%', value: 1875, display: '$1,800-1,950' }] },
    { type: 'timeline', place: 'full-after', anchor: 'Fed Policy Reversal as First-Order Price Drivers', cap: 'Risk register - first-order price drivers', rows: [{ t: 'Geopolitical shock', d: 'Escalation lifts the safe-haven bid beyond the modelled band' }, { t: 'EM currency crisis', d: 'Reserve diversification accelerates; central bank buying deepens' }, { t: 'Fed policy reversal', d: 'Real-rate compression removes the principal cap on price' }] },
    { type: 'big', place: 'side-before', anchor: 'The consensus forecast for', v: '$388 vs $488', l: 'Midpoint error - this run vs the World Bank', s: 'A 20.5% smaller miss; neither called the rally' },
  ],
  'wto-trade-2019': [
    { type: 'bar', place: 'full-after', anchor: 'The Policy Uncertainty Premium', cap: 'Aggregate volume signal by tariff effective rate, midpoint', bars: [{ label: 'Tariffs 5-10%', value: 1.15, display: '+0.8 to +1.5%' }, { label: 'Tariffs 15-20%', value: 0.1, display: '-0.3 to +0.5%' }, { label: 'Tariffs 25%+', value: -1.0, display: '-1.5 to -0.5%' }] },
    { type: 'bar', place: 'full-after', anchor: 'This disagreement amplifies volume downside risk through', cap: 'Tail risks, points off the 0.8% base (midpoint)', bars: [{ label: 'Apparel spike to 25-35%', value: -1.0, display: '-0.8 to -1.2pp' }, { label: 'EU auto/electronics retaliation', value: -0.45, display: '-0.3 to -0.6pp' }, { label: 'Capital hold extends into H2', value: -0.35, display: '-0.2 to -0.5pp' }] },
    { type: 'big', place: 'side-before', anchor: 'This distinction between volume and value is', v: 'Volume, not value', l: 'The basis both sides answered on', s: 'Quantity of goods traded, with price changes stripped out' },
    { type: 'bar', place: 'full-after', anchor: 'World merchandise trade volume is estimated to grow', cap: '2019 trade volume - forecasts, outturn, and the cheapest null', bars: [{ label: 'WTO forecast (2 Apr 2019)', value: 2.6, display: '+2.6%' }, { label: 'This run', value: 0.8, display: '+0.8%' }, { label: 'Naive: carry Q4 2018 forward', value: -0.3, display: '-0.3%' }, { label: 'Outturn (WTO, Apr 2020)', value: -0.1, display: '-0.1%' }] },
    { type: 'big', place: 'side-before', anchor: 'This projection reflects a simulated cohort of', v: '3.0% to -0.1%', l: 'From the 2018 base to the 2019 outturn', s: 'The run halved the base; the WTO carried most of it forward' },
    { type: 'matrix', place: 'side-before', anchor: 'Order commitment reductions across early', cap: 'Who pulled back hardest', rows: [{ name: 'Exporters and manufacturers - inventory cut 15-20%', level: 3, lead: true }, { name: 'Shipping lines - sailing frequency cut 10-15%', level: 2 }, { name: 'Capacity utilisation fell from 95%+ to 85-90%', level: 2 }] },
    { type: 'bar', place: 'full-after', anchor: 'Three contingent scenarios structure the', cap: 'Trade volume growth by scenario', bars: [{ label: 'Bull', value: 1.8, display: '+1.8%' }, { label: 'Base', value: 0.8, display: '+0.8%' }, { label: 'Bear', value: -0.5, display: '-0.5%' }] },
    { type: 'timeline', place: 'full-after', anchor: 'Order timing compression and deliberate inventory', cap: 'Second-order mechanics', rows: [{ t: 'Order timing', d: 'Commitments compressed as forward visibility shortened' }, { t: 'Inventory', d: 'Deliberate liquidation rather than restocking' }, { t: 'If tariffs hit 25%', d: 'Capacity cuts of 20-25%; sailings down a further 20-35%' }] },
    { type: 'matrix', place: 'side-before', anchor: 'This functional divergence reflects asymmetric exposure to', cap: 'Error against the outturn, in points', rows: [{ name: 'Naive carry-forward: 0.2', level: 1, lead: true }, { name: 'This run: 0.9', level: 2 }, { name: 'WTO: 2.7', level: 3 }] },
  ],
};
