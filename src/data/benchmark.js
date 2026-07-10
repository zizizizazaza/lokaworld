// Benchmark dataset — real historical cases, asked *as of a date before the
// outcome was known*, then scored against what actually happened.
//
// This is an ARENA: LokaWorld (our multi-agent simulation) competes against
// raw frontier models (gpt-5.4, claude-opus-4-6, grok-4.3-fast). Every
// competitor produces a full written REPORT for each case; we lay the reports
// beside reality and score them. LokaWorld is the agent — a full multi-agent
// simulation — not a single model, and it should win on accuracy + calibration.
//
// `actual` outcomes + sources are the REAL historical record (≈ = approximate,
// verifiable against the cited source). Competitor predictions/reports are
// MOCK_DEMO placeholders pending live runs (the page says so); live runs replace
// them from BENCHMARK_MODELS.

// Competitors — LokaWorld first (the hero agent), then the raw models.
export const COMPETITORS = [
  { id: 'lokaworld',       name: 'LokaWorld',       kind: 'agent', tagline: 'Multi-agent simulation' },
  { id: 'gpt-5.4',         name: 'GPT-5.4',         kind: 'model' },
  { id: 'claude-opus-4-6', name: 'Claude Opus 4.6', kind: 'model' },
  { id: 'grok-4.3-fast',   name: 'Grok 4.3 Fast',   kind: 'model' },
];

// Build a verdict for a numeric (range) prediction.
function range(pred, ci, actual, confidence, report) {
  const err = actual !== 0 ? Math.abs(pred - actual) / Math.abs(actual) : null;
  const within = ci ? (actual >= Math.min(...ci) && actual <= Math.max(...ci)) : null;
  const correct = err !== null && err <= 0.15;   // within 15% of the true value
  return { pred, ci, confidence, errPct: err === null ? null : Math.round(err * 100), within, correct, report };
}
// Build a verdict for a categorical (choice) prediction.
function pick(choice, actual, confidence, report) {
  return { choice, confidence, correct: choice === actual, report };
}

export const BENCHMARK = [
  {
    id: 'WC-QATAR-2022', entity: 'Qatar · FIFA World Cup 2022', tag: 'Mega-event · government',
    horizon: '~6 mo', asOf: '2022-06-01', type: 'range', unit: 'k', valueLabel: 'international visitors',
    question: 'How many international visitors will Qatar draw during the 2022 World Cup window — and what is the net national impact?',
    actual: {
      value: 1400, headline: '≈ 1.4M international visitors',
      detail: '>1.4M international visitors over Nov 20 – Dec 18, 2022; >US$200B on a decade of infrastructure; a soft-power lift alongside sustained migrant-labour scrutiny.',
      source: 'Qatar GCO / Supreme Committee',
    },
    entries: {
      lokaworld: range(1380, [1250, 1550], 1400, 0.82, {
        method: 'Multi-agent simulation · government angle · 7 ministries × 3 staff personas → bottom-up synthesis',
        summary: 'A once-in-a-generation inbound surge of ~1.38M, capped by hotel and regional-transit capacity rather than by demand. Economically a one-off Q4 pulse; the durable return is soft power, partly offset by labour-rights scrutiny. Net assessment: positive.',
        angles: [
          { name: 'Government / sovereign', text: 'The objective is not ticket revenue but converting a decade of >$200B infrastructure into regional-hub status and diplomatic leverage. Ministry personas converge on “mission accomplished” for capacity, security and logistics.' },
          { name: 'Market / economy', text: 'Hotels, aviation and hospitality run at capacity through the window, then normalise. GDP lift concentrates in Q4 2022 and is not self-sustaining — a pulse, not a plateau.' },
          { name: 'Population / social', text: 'High local and regional fan engagement; international opinion splits sharply on migrant-labour and social-policy questions — a genuine reputational headwind, not a fatal one.' },
        ],
      }),
      'gpt-5.4': range(1250, [1000, 1600], 1400, 0.74, {
        method: 'Single-shot forecast',
        summary: 'Around 1.25M visitors — slightly conservative on regional inflow.',
        angles: [{ name: 'Reasoning', text: 'Anchors on prior mega-events (Russia 2018) and under-weights short-haul Gulf regional travel. One perspective, no stakeholder decomposition.' }],
      }),
      'claude-opus-4-6': range(1350, [1150, 1650], 1400, 0.80, {
        method: 'Single-shot forecast',
        summary: 'Hospitality capacity is the binding ceiling; arrivals land near the low-mid millions — ~1.35M.',
        angles: [{ name: 'Reasoning', text: 'Reasons well from bed-capacity but treats the event as a single demand shock, with no decomposition into government / market / social stakeholders.' }],
      }),
      'grok-4.3-fast': range(1750, [1300, 2000], 1400, 0.60, {
        method: 'Single-shot forecast',
        summary: 'Rides the hype to ~1.75M.',
        angles: [{ name: 'Reasoning', text: 'Extrapolates from raw ticket demand and ignores physical bed-capacity limits — overshoots the achievable arrivals.' }],
      }),
    },
  },

  {
    id: 'CLIM-BC-CTAX-2008', entity: 'British Columbia · Carbon Tax (2008)', tag: 'Climate policy · government',
    horizon: '~5 yr', asOf: '2008-07-01', type: 'range', unit: '%', valueLabel: 'per-capita fuel use vs rest of Canada',
    question: 'After a revenue-neutral carbon tax, how does per-capita fuel use move over ~5 years — and does GDP take a hit?',
    actual: {
      value: -16, headline: '≈ −16% per-capita fuel use',
      detail: 'Per-capita petroleum fuel use fell ~16% (2008–2013) vs the rest of Canada, while GDP kept pace with the country; the tax was revenue-neutral.',
      source: 'Elgie & McClay (2013) / academic reviews',
    },
    entries: {
      lokaworld: range(-15, [-19, -11], -16, 0.80, {
        method: 'Multi-agent simulation · government angle · fiscal / energy / labour ministries → synthesis',
        summary: 'A clear demand response — per-capita fuel use ~15% below the rest of Canada by year five — with GDP tracking peers because the revenue is recycled. Net assessment: the policy works without a growth penalty.',
        angles: [
          { name: 'Fiscal / Treasury', text: 'Revenue-neutral recycling (income- and corporate-tax cuts) neutralises the macro drag; households and firms are made roughly whole, so growth is not sacrificed.' },
          { name: 'Energy / demand', text: 'A visible per-litre price signal shifts driving, vehicle choice and freight at the margin; the effect compounds over five years — the key thing single-shot answers under-scale.' },
          { name: 'Labour / distributional', text: 'Rural and low-income exposure is real but partly rebated; political durability holds, so the signal is not reversed.' },
        ],
      }),
      'gpt-5.4': range(-10, [-18, -4], -16, 0.68, {
        method: 'Single-shot forecast',
        summary: 'Right direction, materially underestimated magnitude — ~−10%.',
        angles: [{ name: 'Reasoning', text: 'Treats fuel demand as more inelastic than it proved and misses the multi-year cumulative response.' }],
      }),
      'claude-opus-4-6': range(-13, [-20, -6], -16, 0.74, {
        method: 'Single-shot forecast',
        summary: 'Correct mechanism (price signal cuts demand, recycling protects GDP), but under-scales the five-year effect — ~−13%.',
        angles: [{ name: 'Reasoning', text: 'Sound causal story, no explicit sector decomposition, so the cumulative elasticity comes out low.' }],
      }),
      'grok-4.3-fast': range(-3, [-8, 2], -16, 0.55, {
        method: 'Single-shot forecast',
        summary: 'Expects minimal behaviour change from a modest tax — ~−3%.',
        angles: [{ name: 'Reasoning', text: 'Assumes fuel is near-inelastic and misses the compounding multi-year elasticity — badly under the true response.' }],
      }),
    },
  },

  {
    id: 'INS-CA-CLIMATE-2023', entity: 'California · Home-Insurance Market', tag: 'Insurance · market reaction',
    horizon: '~24 mo', asOf: '2022-06-01', type: 'match', options: ['Insurers retreat', 'Market stays stable'],
    question: 'As wildfire and climate losses mount, will major home insurers retreat from California?',
    actual: {
      choice: 'Insurers retreat', headline: 'Insurers retreated',
      detail: 'State Farm and Allstate stopped writing new CA home policies (2022–23); the FAIR Plan swelled and premiums jumped — a pattern mirrored in Florida.',
      source: 'CA Dept. of Insurance / press',
    },
    entries: {
      lokaworld: pick('Insurers retreat', 'Insurers retreat', 0.85, {
        method: 'Multi-agent simulation · market angle · carriers / reinsurers / regulator / homeowners → synthesis',
        summary: 'Major carriers pause or exit new home business within ~24 months. Rate caps under Prop 103 collide with surging reinsurance costs, making the book unprofitable to write. Net assessment: retreat, with the FAIR Plan absorbing the overflow.',
        angles: [
          { name: 'Carrier / underwriting', text: 'When expected losses plus reinsurance exceed the allowed premium, the rational move is to stop writing new policies rather than lose money at scale.' },
          { name: 'Regulator / policy', text: 'Prop 103 rate approval lags catastrophe trends; the regulatory friction pushes carriers out before rates can catch up.' },
          { name: 'Homeowner / market', text: 'Non-renewals push households onto the FAIR Plan and surplus lines; premiums jump and coverage thins.' },
        ],
      }),
      'gpt-5.4': pick('Insurers retreat', 'Insurers retreat', 0.72, {
        method: 'Single-shot forecast',
        summary: 'Insurers retreat — regulatory friction plus catastrophe losses push carriers out of new business.',
        angles: [{ name: 'Reasoning', text: 'Correct call; reasons from loss trends without modelling the carrier-vs-regulator dynamic.' }],
      }),
      'claude-opus-4-6': pick('Insurers retreat', 'Insurers retreat', 0.80, {
        method: 'Single-shot forecast',
        summary: 'Insurers retreat — losses plus reinsurance cost make underwriting unprofitable under rate caps.',
        angles: [{ name: 'Reasoning', text: 'Correct call and mechanism, from a single vantage point.' }],
      }),
      'grok-4.3-fast': pick('Market stays stable', 'Insurers retreat', 0.51, {
        method: 'Single-shot forecast',
        summary: 'Market stays stable — assumes carriers simply raise premiums and stay.',
        angles: [{ name: 'Reasoning', text: 'Underestimates the rate-cap bind; assumes pricing freedom the regulator did not grant.' }],
      }),
    },
  },

  {
    id: 'AD-INV-004', entity: 'ADNOC Distribution IPO', tag: 'Sovereign fund · IPO',
    horizon: '3–12 mo', asOf: '2017-12-13', type: 'match', options: ['Up', 'Down'],
    question: 'The state oil-distribution subsidiary IPOs at AED 2.50 — up or down over the first 3–12 months?',
    actual: {
      choice: 'Up', headline: 'Up · traded above offer',
      detail: 'Traded above the AED 2.50 offer price within the first year, supported by a high, stable dividend.',
      source: 'Abu Dhabi Securities Exchange (ADX)',
    },
    entries: {
      lokaworld: pick('Up', 'Up', 0.80, {
        method: 'Multi-agent simulation · sovereign-fund angle · issuer / institutional buyers / retail → synthesis',
        summary: 'Trades above the AED 2.50 offer within the first year. A defensive, utility-like fuel-retail near-monopoly with a high, committed dividend attracts yield-seeking regional and institutional capital. Net assessment: up.',
        angles: [
          { name: 'Issuer / sovereign', text: 'ADNOC prices to ensure a successful debut and long-term index inclusion; the float is sized to support the aftermarket, not to maximise day-one proceeds.' },
          { name: 'Institutional demand', text: 'Predictable cash flow plus a committed dividend policy is exactly the yield profile Gulf and global funds want — it supports the price.' },
          { name: 'Retail / sentiment', text: 'Strong domestic appetite for a marquee state listing adds a demand floor beneath the offer price.' },
        ],
      }),
      'gpt-5.4': pick('Up', 'Up', 0.68, {
        method: 'Single-shot forecast',
        summary: 'Up — a defensive, utility-like profile supports the price.',
        angles: [{ name: 'Reasoning', text: 'Correct direction; generic defensive-equity reasoning.' }],
      }),
      'claude-opus-4-6': pick('Up', 'Up', 0.73, {
        method: 'Single-shot forecast',
        summary: 'Up — stable cash flow and a high-dividend policy attract yield capital.',
        angles: [{ name: 'Reasoning', text: 'Correct direction and rationale from a single vantage point.' }],
      }),
      'grok-4.3-fast': pick('Up', 'Up', 0.58, {
        method: 'Single-shot forecast',
        summary: 'Up — the dividend yield provides a price floor.',
        angles: [{ name: 'Reasoning', text: 'Correct direction on a thin thesis.' }],
      }),
    },
  },
];

// Leaderboard, computed from the cases above.
export const LEADERBOARD = COMPETITORS.map(m => {
  const rows = BENCHMARK.map(c => c.entries[m.id]).filter(Boolean);
  const n = rows.length || 1;
  const correct = rows.filter(r => r.correct).length;
  const errs = rows.map(r => r.errPct).filter(e => e !== null && e !== undefined).sort((a, b) => a - b);
  const medianErr = errs.length ? (errs.length % 2 ? errs[(errs.length - 1) / 2]
    : Math.round((errs[errs.length / 2 - 1] + errs[errs.length / 2]) / 2)) : null;
  const ciRows = rows.filter(r => r.within !== null && r.within !== undefined);
  const ciHit = ciRows.filter(r => r.within).length;
  return {
    id: m.id, name: m.name, kind: m.kind, tagline: m.tagline,
    n, correct, accuracy: Math.round((correct / n) * 100),
    medianErr, ciHit, ciTotal: ciRows.length,
    ciPct: ciRows.length ? Math.round((ciHit / ciRows.length) * 100) : null,
  };
}).sort((a, b) => b.accuracy - a.accuracy || (a.medianErr ?? 999) - (b.medianErr ?? 999));

// Single-number summary (top competitor = LokaWorld) — used by the landing
// proof section. Keep all fields landing.js reads: dirPct/dirCorrect/total,
// medianErr, ciPct/ciHit/ciTotal.
export const BENCHMARK_SUMMARY = (() => {
  const top = LEADERBOARD[0] || { accuracy: 0, correct: 0, ciPct: 0, ciHit: 0, ciTotal: 0, medianErr: null, name: '—' };
  return {
    total: BENCHMARK.length,
    dirPct: top.accuracy, dirCorrect: top.correct,
    medianErr: top.medianErr,
    ciPct: top.ciPct || 0, ciHit: top.ciHit, ciTotal: top.ciTotal,
    topModel: top.name,
  };
})();
