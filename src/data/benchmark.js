// Benchmark dataset — real historical cases where Loka is asked the question
// *as of a date before the outcome was known*, then scored against what
// actually happened. Source: Lokaword benchmark spec (10 cases). The
// internal_only case (CF-SENT-004) is excluded from this public view.
//
// IMPORTANT: `loka_prediction` values in the source spec are still MOCK_DEMO
// placeholders pending live simulation runs — the page labels this clearly.
// The `actual` outcomes and their sources are real historical record.

export const BENCHMARK = [
  {
    id: 'CF-FUND-001', entity: 'Clinton Foundation', tag: 'Fundraising', horizon: '24 mo', asOf: '2016-11-09',
    question: 'After the founder’s spouse loses the presidential election, where do the foundation’s donations go over the next two years?',
    prediction: {
      headline: 'Sharp decline · ≈ −52%', ci: '80% CI  −68% to −38%', confidence: 0.81,
      narrative: 'Loss removes the political-access premium; foreign and corporate giving falls fastest, partly offset by small individual donations.',
    },
    actual: {
      headline: 'Fell ≈ 58%', detail: '$62.9M (2016) → $26.6M (2017) in contributions.', source: 'IRS Form 990 / AP',
    },
    verdict: { direction: true, valueErr: '10%', withinCI: true },
    viz: { type: 'range', min: -80, max: 0, ci: [-68, -38], pred: -52, act: -58, predLabel: '−52%', actLabel: '−58%', axis: ['−80%', '0% · donations, 2yr'], curve: { y0: 0, min: -80, max: 14, u: '%', what: 'Donations vs 2016' } },
  },
  {
    id: 'CF-CGI-002', entity: 'Clinton Global Initiative', tag: 'Program continuity', horizon: '12 mo', asOf: '2016-09-01',
    question: 'After the election, will the flagship global initiative shut down or continue operating?',
    prediction: {
      headline: 'Suspended', ci: 'Categorical · confidence 0.90', confidence: 0.90,
      narrative: 'Founder’s exit plus donors avoiding conflict-of-interest optics makes the annual-pledge model hard to sustain.',
    },
    actual: {
      headline: 'Suspended', detail: 'Wound down after the Sept-2016 final meeting (~22 laid off); only relaunched in Sept-2022.', source: 'Public timeline / WARN notice',
    },
    verdict: { direction: true, valueErr: null, withinCI: null },
    viz: { type: 'match', pred: 'Suspended', alt: 'Continues', conf: 0.90, act: 'Suspended · wound down Sept 2016' },
  },
  {
    id: 'CF-CHAI-003', entity: 'Clinton Health Access Initiative', tag: 'Program outcome', horizon: '36 mo', asOf: '2003-06-01',
    question: 'After launching drug-price negotiations, can it drastically cut HIV treatment cost in developing countries within a few years?',
    prediction: {
      headline: 'Target achieved · ≈ $200 / yr', ci: '80% CI  $120–400 / patient-yr', confidence: 0.83,
      narrative: 'Volume commitments plus generic-manufacturer competition can push marginal cost toward the low hundreds of dollars.',
    },
    actual: {
      headline: '≈ $140 / yr', detail: 'First-line ARV cost fell from ~$10,000 to ~$140 per patient-year; coverage scaled to millions.', source: 'CHAI / WHO impact reports',
    },
    verdict: { direction: true, valueErr: '43%', withinCI: true },
    viz: { type: 'range', min: 0, max: 500, ci: [120, 400], pred: 200, act: 140, predLabel: '$200', actLabel: '$140', axis: ['$0', '$500 / patient-yr'], curve: { y0: 10000, min: 0, max: 10600, u: '$', what: 'ARV cost / patient-yr' } },
  },
  {
    id: 'CF-HAITI-005', entity: 'Clinton Bush Haiti Fund', tag: 'Fundraising + sentiment', horizon: '36 mo', asOf: '2010-01-16',
    question: 'After a major disaster launches the fund, how much can it raise short-term — and will questions later arise over where the money went?',
    prediction: {
      headline: '≈ $50M raised · later scrutiny likely', ci: '80% CI  $35M–70M', confidence: 0.78,
      narrative: 'Celebrity effect drives large short-term giving; complex reconstruction makes downstream fund-tracing scrutiny likely.',
    },
    actual: {
      headline: '≈ $54.4M raised', detail: 'Closed 2012; questions over aid efficiency and allocation surfaced later (~2015).', source: 'Fund records + subsequent press',
    },
    verdict: { direction: true, valueErr: '8%', withinCI: true },
    viz: { type: 'range', min: 0, max: 80, ci: [35, 70], pred: 50, act: 54.4, predLabel: '$50M', actLabel: '$54.4M', axis: ['$0', '$80M raised'], curve: { y0: 0, min: 0, max: 68, u: '$M', what: 'Cumulative raised' } },
  },
  {
    id: 'AD-PROJ-001', entity: 'Louvre Abu Dhabi', tag: 'Megaproject outcome', horizon: '12 mo', asOf: '2017-11-11',
    question: 'After importing a world-class museum brand, roughly what will first-year visitor traffic be?',
    prediction: {
      headline: '≈ 950,000 visitors', ci: '80% CI  750k–1.2M', confidence: 0.84,
      narrative: 'Top-tier brand + regional tourism hub + opening buzz push first-year footfall close to the million mark.',
    },
    actual: {
      headline: '> 1,000,000 visitors', detail: 'Exceeded one million in the first year of operation.', source: 'Louvre Abu Dhabi / DCT Abu Dhabi',
    },
    verdict: { direction: true, valueErr: '5%', withinCI: true },
    viz: { type: 'range', min: 0, max: 1400, ci: [750, 1200], pred: 950, act: 1050, predLabel: '950k', actLabel: '>1M', axis: ['0', '1.4M visitors, yr 1'], curve: { y0: 0, min: 0, max: 1300, u: 'k', what: 'Cumulative visitors' } },
  },
  {
    id: 'AD-PROJ-002', entity: 'Barakah Nuclear Power Plant', tag: 'Megaproject schedule', horizon: '60 mo', asOf: '2012-07-01',
    question: 'Will the country’s first reactor reach commercial operation on the ~2017 target?',
    prediction: {
      headline: 'Delayed · ≈ +3 years', ci: 'Categorical · confidence 0.82', confidence: 0.82,
      narrative: 'A first-of-a-kind national regulatory framework plus complex licensing make on-time start unlikely; expect multi-year slip.',
    },
    actual: {
      headline: 'Delayed ≈ 4 years', detail: 'Unit 1 grid-connected Aug-2020, commercial Apr-2021 vs a ~2017 target; all four units ~2024.', source: 'ENEC / KEPCO timeline',
    },
    verdict: { direction: true, valueErr: '1 yr', withinCI: true },
    viz: { type: 'range', min: 0, max: 5, ci: null, pred: 3, act: 3.9, predLabel: '+3 yrs', actLabel: '+4 yrs', axis: ['on time (2017)', '+5 yrs'] },
  },
  {
    id: 'AD-REG-003', entity: 'UAE 100% Foreign-Ownership Reform', tag: 'Policy · market reaction', horizon: '24 mo', asOf: '2020-11-24',
    question: 'After scrapping the 49% foreign-ownership cap and allowing 100% ownership, how does foreign investment inflow move?',
    prediction: {
      headline: 'FDI increase · ≈ $21B / yr', ci: '80% CI  $18B–25B', confidence: 0.85,
      narrative: 'Loosened ownership lowers entry barriers; stacked with regional competition, FDI trends up steadily.',
    },
    actual: {
      headline: 'FDI rose, ≈ $20B / yr', detail: 'Annual FDI inflow held at the ~$20B level and rose, leading West Asia / the Middle East.', source: 'UNCTAD World Investment Report',
    },
    verdict: { direction: true, valueErr: '5%', withinCI: true },
    viz: { type: 'range', min: 0, max: 30, ci: [18, 25], pred: 21, act: 20, predLabel: '$21B', actLabel: '≈$20B', axis: ['$0', '$30B FDI / yr'], curve: { y0: 15, min: 12, max: 27, u: '$B', what: 'Annual FDI inflow' } },
  },
  {
    id: 'AD-INV-004', entity: 'ADNOC Distribution IPO', tag: 'IPO performance', horizon: '12 mo', asOf: '2017-12-13',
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
  {
    id: 'AD-KPI-005', entity: 'Abu Dhabi Economic Vision 2030', tag: 'Policy KPI', horizon: 'Long-run', asOf: '2008-11-01',
    question: 'After publishing the 2030 vision (targeting a much higher non-oil GDP share), how does that share actually trend?',
    prediction: {
      headline: 'Rising · ≈ 55% by 2023', ci: '80% CI  48%–60%', confidence: 0.80,
      narrative: 'Diversification policy lifts the non-oil share long-term, with cyclical pullbacks tied to the oil price.',
    },
    actual: {
      headline: '≈ 53% by 2023', detail: 'Non-oil GDP share rose to a historic ~53% around 2023, oscillating with the oil cycle.', source: 'SCAD (Statistics Centre — Abu Dhabi)',
    },
    verdict: { direction: true, valueErr: '4%', withinCI: true },
    viz: { type: 'range', min: 40, max: 70, ci: [48, 60], pred: 55, act: 53, predLabel: '55%', actLabel: '≈53%', axis: ['40%', '70% non-oil share'], curve: { y0: 44, min: 40, max: 62, u: '%', what: 'Non-oil share of GDP' } },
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
