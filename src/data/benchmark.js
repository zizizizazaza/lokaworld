// Benchmark dataset — real historical cases where Loka is asked the question
// *as of a date before the outcome was known*, then scored against what
// actually happened. Selected to span angles: government (mega-event, climate
// policy), population/market (insurance), and sovereign fund (IPO).
//
// IMPORTANT: `prediction` values are MOCK_DEMO placeholders pending live
// simulation runs — the page labels this clearly. The `actual` outcomes and
// their sources are real historical record. Figures marked ≈ are approximate
// and to be verified against the cited source before a client-facing demo.

export const BENCHMARK = [
  {
    id: 'WC-QATAR-2022', entity: 'Qatar · FIFA World Cup 2022', tag: 'Mega-event · government', horizon: '~6 mo', asOf: '2022-06-01',
    question: 'How many international visitors will Qatar draw during the 2022 World Cup tournament window?',
    prediction: {
      headline: '≈ 1.3M visitors', ci: '80% CI  1.1M–1.7M', confidence: 0.78,
      narrative: 'Top-tier event + regional hub + eased visas push tournament-window international arrivals into the low millions; hospitality capacity is the ceiling.',
    },
    actual: {
      headline: '≈ 1.4M visitors', detail: 'Qatar reported more than 1.4M international visitors over the Nov 20–Dec 18 tournament; ~US$200B+ spent on a decade of infrastructure; migrant-labour scrutiny alongside a soft-power lift.', source: 'Qatar GCO / Supreme Committee',
    },
    verdict: { direction: true, valueErr: '7%', withinCI: true },
    viz: { type: 'range', min: 0, max: 2000, ci: [1100, 1700], pred: 1300, act: 1400, predLabel: '1.3M', actLabel: '≈1.4M', axis: ['0', '2M visitors · tournament'], curve: { y0: 0, min: 0, max: 1800, u: 'k', what: 'Tournament visitors' } },
  },
  {
    id: 'CLIM-BC-CTAX-2008', entity: 'British Columbia · Carbon Tax (2008)', tag: 'Climate policy · government', horizon: '~5 yr', asOf: '2008-07-01',
    question: 'After BC introduces a revenue-neutral carbon tax, how does per-capita fuel use move — and does the economy take a hit?',
    prediction: {
      headline: 'Fuel use down · ≈ −10%', ci: '80% CI  −20% to −5%', confidence: 0.76,
      narrative: 'A price signal curbs fuel demand; recycling the revenue as tax cuts offsets the drag, so GDP tracks the rest of the country.',
    },
    actual: {
      headline: '≈ −16% per-capita fuel use', detail: 'Per-capita petroleum fuel use fell ~16% (2008–2013) vs the rest of Canada while provincial GDP kept pace; the tax was revenue-neutral.', source: 'Elgie & McClay (2013) / academic reviews',
    },
    verdict: { direction: true, valueErr: '37%', withinCI: true },
    viz: { type: 'range', min: -30, max: 10, ci: [-20, -5], pred: -10, act: -16, predLabel: '−10%', actLabel: '≈−16%', axis: ['−30%', '+10% · fuel use vs ROC'], curve: { y0: 0, min: -30, max: 12, u: '%', what: 'Per-capita fuel use vs rest of Canada' } },
  },
  {
    id: 'INS-CA-CLIMATE-2023', entity: 'California · Home-Insurance Market', tag: 'Insurance · market reaction', horizon: '~24 mo', asOf: '2022-06-01',
    question: 'As wildfire / climate losses mount, will major home insurers retreat from the California market — or does it stay stable?',
    prediction: {
      headline: 'Insurers retreat', ci: 'Categorical · confidence 0.80', confidence: 0.80,
      narrative: 'Rising wildfire losses and reinsurance costs make underwriting unprofitable under rate caps; large carriers pull back new business first.',
    },
    actual: {
      headline: 'Insurers retreated', detail: 'State Farm & Allstate stopped writing new CA home policies (2022–23) citing wildfire exposure; the state FAIR Plan (last resort) swelled and premiums jumped; mirrored by Florida’s property-insurance crisis.', source: 'CA Dept. of Insurance / press',
    },
    verdict: { direction: true, valueErr: null, withinCI: null },
    viz: { type: 'match', pred: 'Insurers retreat', alt: 'Market stays stable', conf: 0.80, act: 'Retreated · State Farm/Allstate halted new CA policies (2023)' },
  },
  {
    id: 'AD-INV-004', entity: 'ADNOC Distribution IPO', tag: 'Sovereign fund · IPO', horizon: '12 mo', asOf: '2017-12-13',
    question: 'The state oil-distribution subsidiary IPOs at AED 2.50 — which way does the share price go over the next 3–12 months?',
    prediction: {
      headline: 'Up · ≈ +12%', ci: '80% CI  −5% to +30%', confidence: 0.73,
      narrative: 'Stable cash flow plus a clear high-dividend policy attract yield-seeking capital; a steady post-listing rise.',
    },
    actual: {
      headline: 'Up', detail: 'Traded above the AED 2.50 offer price within the first year.', source: 'Abu Dhabi Securities Exchange (ADX)',
    },
    verdict: { direction: true, valueErr: null, withinCI: true },
    viz: { type: 'range', min: -20, max: 40, ci: [-5, 30], pred: 12, act: null, zone: [0, 40], zoneLabel: 'closed above offer', zero: 0, predLabel: '+12%', actLabel: 'Above offer ↑', axis: ['−20%', '+40% · 12mo return'] },
  },
];

// Headline scoring, computed from the cases above.
export const BENCHMARK_SUMMARY = (() => {
  const total = BENCHMARK.length;
  const dirCorrect = BENCHMARK.filter(c => c.verdict.direction).length;
  const ciCases = BENCHMARK.filter(c => c.verdict.withinCI !== null);
  const ciHit = ciCases.filter(c => c.verdict.withinCI).length;
  // median absolute point-estimate error, over cases with a % error score
  const errs = BENCHMARK.map(c => c.verdict.valueErr)
    .filter(e => e && e.endsWith('%'))
    .map(parseFloat)
    .sort((a, b) => a - b);
  const medianErr = errs.length
    ? (errs.length % 2 ? errs[(errs.length - 1) / 2] : (errs[errs.length / 2 - 1] + errs[errs.length / 2]) / 2)
    : null;
  return {
    total, dirCorrect, ciHit, ciTotal: ciCases.length,
    dirPct: Math.round((dirCorrect / total) * 100),
    ciPct: Math.round((ciHit / ciCases.length) * 100),
    medianErr,
  };
})();
