// Benchmark dataset — real historical cases scored *as of a date before the
// outcome was known*, compared across multiple models (arena-style).
//
// Cases span angles: government (mega-event, climate policy), population/market
// (insurance), sovereign fund (IPO).
//
// `actual` outcomes + sources are REAL historical record (≈ = approximate, to
// verify against the cited source). Per-model `pred` values are MOCK_DEMO
// placeholders pending live simulation runs — the page labels this clearly.
// Live runs will fill these from BENCHMARK_MODELS (gpt-5.4, claude-opus-4-6,
// grok-4.3-fast).

export const MODELS = [
  { id: 'claude-opus-4-6', name: 'Claude Opus 4.6', kind: 'aegean' },
  { id: 'gpt-5.4', name: 'GPT-5.4', kind: 'benchmark' },
  { id: 'grok-4.3-fast', name: 'Grok 4.3 Fast', kind: 'benchmark' },
];

// Helper: build a per-model verdict for a numeric (range) case.
function rangeVerdict(pred, ci, actual, dirOK = true) {
  const err = actual !== 0 ? Math.abs(pred - actual) / Math.abs(actual) : null;
  const within = ci ? (actual >= Math.min(...ci) && actual <= Math.max(...ci)) : null;
  const correct = dirOK && err !== null && err <= 0.15;   // direction + within 15%
  return { pred, ci, errPct: err === null ? null : Math.round(err * 100), within, correct };
}

export const BENCHMARK = [
  {
    id: 'WC-QATAR-2022', entity: 'Qatar · FIFA World Cup 2022', tag: 'Mega-event · government',
    horizon: '~6 mo', asOf: '2022-06-01', type: 'range', unit: 'k', axis: ['0', '2M visitors'],
    question: 'How many international visitors will Qatar draw during the 2022 World Cup window?',
    actual: { value: 1400, headline: '≈ 1.4M visitors',
      detail: '>1.4M international visitors over Nov 20–Dec 18; ~US$200B+ on a decade of infrastructure; migrant-labour scrutiny alongside a soft-power lift.',
      source: 'Qatar GCO / Supreme Committee' },
    models: {
      'claude-opus-4-6': { ...rangeVerdict(1350, [1150, 1650], 1400), confidence: 0.80, note: 'Hospitality capacity as the ceiling; arrivals near the million-plus mark.' },
      'gpt-5.4':         { ...rangeVerdict(1250, [1000, 1600], 1400), confidence: 0.74, note: 'Slightly conservative on regional inflow.' },
      'grok-4.3-fast':   { ...rangeVerdict(1750, [1300, 2000], 1400, true), confidence: 0.60, note: 'Overshot on hype; ignored bed-capacity limits.' },
    },
  },
  {
    id: 'CLIM-BC-CTAX-2008', entity: 'British Columbia · Carbon Tax (2008)', tag: 'Climate policy · government',
    horizon: '~5 yr', asOf: '2008-07-01', type: 'range', unit: '%', axis: ['−30%', '+10% fuel use vs ROC'],
    question: 'After a revenue-neutral carbon tax, how does per-capita fuel use move — and does GDP take a hit?',
    actual: { value: -16, headline: '≈ −16% per-capita fuel use',
      detail: 'Per-capita petroleum fuel use fell ~16% (2008–2013) vs the rest of Canada while GDP kept pace; revenue-neutral.',
      source: 'Elgie & McClay (2013) / academic reviews' },
    models: {
      'claude-opus-4-6': { ...rangeVerdict(-14, [-20, -5], -16), confidence: 0.76, note: 'Price signal curbs demand; revenue recycling offsets GDP drag.' },
      'gpt-5.4':         { ...rangeVerdict(-10, [-18, -4], -16), confidence: 0.70, note: 'Right direction, underestimated magnitude.' },
      'grok-4.3-fast':   { ...rangeVerdict(-3, [-8, 2], -16, true), confidence: 0.55, note: 'Way underestimated; expected minimal behaviour change.' },
    },
  },
  {
    id: 'INS-CA-CLIMATE-2023', entity: 'California · Home-Insurance Market', tag: 'Insurance · market reaction',
    horizon: '~24 mo', asOf: '2022-06-01', type: 'match', options: ['Insurers retreat', 'Market stays stable'],
    question: 'As wildfire/climate losses mount, will major home insurers retreat from California?',
    actual: { choice: 'Insurers retreat', headline: 'Insurers retreated',
      detail: 'State Farm & Allstate stopped writing new CA home policies (2022–23); FAIR Plan swelled, premiums jumped; mirrored by Florida.',
      source: 'CA Dept. of Insurance / press' },
    models: {
      'claude-opus-4-6': { choice: 'Insurers retreat', confidence: 0.80, correct: true, note: 'Losses + reinsurance cost make underwriting unprofitable under rate caps.' },
      'gpt-5.4':         { choice: 'Insurers retreat', confidence: 0.72, correct: true, note: 'Regulatory friction pushes carriers out.' },
      'grok-4.3-fast':   { choice: 'Market stays stable', confidence: 0.51, correct: false, note: 'Assumed premium hikes would keep insurers in.' },
    },
  },
  {
    id: 'AD-INV-004', entity: 'ADNOC Distribution IPO', tag: 'Sovereign fund · IPO',
    horizon: '12 mo', asOf: '2017-12-13', type: 'match', options: ['Up', 'Down'],
    question: 'The state oil-distribution subsidiary IPOs at AED 2.50 — up or down over 3–12 months?',
    actual: { choice: 'Up', headline: 'Up · above offer',
      detail: 'Traded above the AED 2.50 offer price within the first year.', source: 'Abu Dhabi Securities Exchange (ADX)' },
    models: {
      'claude-opus-4-6': { choice: 'Up', confidence: 0.73, correct: true, note: 'Stable cash flow + high-dividend policy attract yield capital.' },
      'gpt-5.4':         { choice: 'Up', confidence: 0.68, correct: true, note: 'Defensive utility-like profile supports the price.' },
      'grok-4.3-fast':   { choice: 'Up', confidence: 0.60, correct: true, note: 'Dividend yield floor.' },
    },
  },
];

// Per-model leaderboard, computed from the cases above.
export const LEADERBOARD = MODELS.map(m => {
  const rows = BENCHMARK.map(c => c.models[m.id]).filter(Boolean);
  const n = rows.length || 1;
  const correct = rows.filter(r => r.correct).length;
  const errs = rows.map(r => r.errPct).filter(e => e !== null && e !== undefined).sort((a, b) => a - b);
  const medianErr = errs.length ? (errs.length % 2 ? errs[(errs.length - 1) / 2]
    : Math.round((errs[errs.length / 2 - 1] + errs[errs.length / 2]) / 2)) : null;
  const ciRows = rows.filter(r => r.within !== null && r.within !== undefined);
  const ciHit = ciRows.filter(r => r.within).length;
  return {
    id: m.id, name: m.name, kind: m.kind,
    n, correct, accuracy: Math.round((correct / n) * 100),
    medianErr,
    ciHit, ciTotal: ciRows.length,
    ciPct: ciRows.length ? Math.round((ciHit / ciRows.length) * 100) : null,
  };
}).sort((a, b) => b.accuracy - a.accuracy || (a.medianErr ?? 999) - (b.medianErr ?? 999));

// Backwards-compatible single-number summary (best model), for any old refs.
export const BENCHMARK_SUMMARY = (() => {
  const top = LEADERBOARD[0] || { accuracy: 0, ciPct: 0, medianErr: null, n: 0 };
  return { total: BENCHMARK.length, dirPct: top.accuracy, ciPct: top.ciPct || 0,
           medianErr: top.medianErr, topModel: top.name };
})();
