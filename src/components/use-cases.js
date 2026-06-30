// Use cases — a gallery of representative scenarios shown on the landing
// page (Fig. 04). Each card frames an input scenario (the kind of question
// a decision-maker brings to Loka) and the structured outcomes the engine
// projects for it.
//
// The set is deliberately broad — national strategy, public health, major
// events, economic inclusion, policy, climate — so it reads as a general
// capability showcase rather than a pitch tailored to any one audience.
// Clicking a card routes into the simulation flow (onStart).

import { openPilotForm } from './pilot-form.js';
import { getDemoForIndex } from '../data/use_case_demos.js';

// Full prompt text used when a card is picked to pre-fill the Scenario input.
const PROMPT_FOR = (i) => (getDemoForIndex(i)?.scenario) || '';

// A Taylor Swift starter card — shown on the Scenario page picker (not the
// landing gallery). Mirrors the original demo scenario.
const TAYLOR_CARD = {
  tag: 'Entertainment',
  scenario: 'Predict the economic impact of Taylor Swift\'s Eras Tour in Singapore.',
  chart: { type: 'compare', data: [[100, 118, 142, 168], [100, 102, 104, 106]], labels: ['with tour', 'baseline'], caption: 'Tourism receipts — with tour vs baseline' },
  headline: { value: 'S$350M', label: 'GDP contribution' },
  meta: '12-month horizon · concert tourism',
  prompt: "Predict the economic impact of Taylor Swift's Eras Tour concert series in Singapore. Analyze the effects on tourism, hospitality, aviation, local businesses, and overall GDP contribution. Consider both direct and indirect economic multiplier effects across all relevant industries.",
};

// Monochrome line glyphs (one per case, same order as CASES). Kept as
// stroke-only SVGs so they inherit currentColor and sit cleanly in the
// black/white editorial system — no photos, no fills.
const ICONS = [
  // National strategy — rising bars
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3.5 20.5h17"/><path d="M6.5 20.5v-6"/><path d="M12 20.5v-10"/><path d="M17.5 20.5v-14"/></svg>`,
  // Public health — water drop
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3.2s6.5 6.8 6.5 11.3a6.5 6.5 0 1 1-13 0C5.5 10 12 3.2 12 3.2Z"/><path d="M9.4 14.8a2.6 2.6 0 0 0 2.6 2.6"/></svg>`,
  // Major events — ticket
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7.5h16v3.1a1.9 1.9 0 0 0 0 3.8v3.1H4v-3.1a1.9 1.9 0 0 0 0-3.8V7.5Z"/><path d="M14.5 7.5v10"/></svg>`,
  // Economic inclusion — two figures
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><circle cx="9" cy="8" r="3"/><path d="M3.5 19.5a5.5 5.5 0 0 1 11 0"/><path d="M16 6.3a3 3 0 0 1 0 5.4"/><path d="M17.8 19.5a5.5 5.5 0 0 0-3-4.8"/></svg>`,
  // Public policy — document
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="5.5" y="3.5" width="13" height="17" rx="2"/><circle cx="12" cy="9.5" r="2.3"/><path d="M9 15.5h6"/></svg>`,
  // Climate & resilience — waves
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 8.5c2-2 4-2 6 0s4 2 6 0 4-2 6 0"/><path d="M3 13c2-2 4-2 6 0s4 2 6 0 4-2 6 0"/><path d="M3 17.5c2-2 4-2 6 0s4 2 6 0 4-2 6 0"/></svg>`,
];

// Each case: a neutral domain tag, the scenario sentence, 3 headline
// outcomes (label + value), and a meta line (horizon / lens). Numbers are
// illustrative — representative of the shape of a Loka report, not claims.
const CASES = [
  {
    tag: 'National strategy',
    scenario: 'A Gulf economy commits $20B to accelerate non-oil sectors over five years.',
    chart: { type: 'radar', data: [0.92, 0.74, 0.6, 0.5, 0.68], axes: ['Logistics', 'Mfg', 'Tourism', 'Fintech', 'Energy'], caption: 'Sector lift profile, 5-year' },
    headline: { value: '58–62%', label: 'non-oil GDP by yr 5' },
    meta: '5-year horizon · diversification',
  },
  {
    tag: 'Public health',
    scenario: 'A national program expands clean water and sanitation to 2 million people.',
    chart: { type: 'compare', data: [[100, 94, 88, 82, 76], [100, 101, 103, 104, 105]], labels: ['with program', 'without'], caption: 'Disease burden — with program vs without' },
    headline: { value: '3×', label: '10-year return' },
    meta: '10-year horizon · development outcomes',
  },
  {
    tag: 'Major events',
    scenario: 'A capital city hosts a year-long international cultural exposition.',
    chart: { type: 'compare', data: [[100, 108, 122, 131], [100, 101, 102, 103]], labels: ['with event', 'baseline'], caption: 'GDP — with event vs. baseline (12mo)' },
    headline: { value: '$2.8–4.2B', label: 'GDP contribution' },
    meta: '12-month horizon · tourism & hospitality',
  },
  {
    tag: 'Economic inclusion',
    scenario: 'A microfinance and skills program reaches 100K women entrepreneurs.',
    chart: { type: 'compare', data: [[100, 116, 126, 134], [100, 103, 105, 107]], labels: ['with program', 'without'], caption: 'Household income — with program vs without' },
    headline: { value: '2.2–2.8×', label: 'local multiplier' },
    meta: 'Regional · grassroots economy',
  },
  {
    tag: 'Public policy',
    scenario: 'A nation introduces a 10-year residency visa for skilled professionals.',
    chart: { type: 'compare', data: [[40, 58, 70, 80, 85], [38, 40, 41, 42, 43]], labels: ['with visa', 'without'], caption: 'Net skilled inflow / yr — with visa vs without' },
    headline: { value: '+15–25%', label: 'FDI acceleration' },
    meta: 'Policy simulation · labor market',
  },
  {
    tag: 'Climate & resilience',
    scenario: 'A coastal region invests $3B in climate-adaptation infrastructure.',
    chart: { type: 'compare', data: [[1.5, 4, 7, 10.5, 15], [2, 6, 12, 20, 31]], labels: ['with adaptation', 'no adaptation'], caption: 'Cumulative storm losses — gap = avoided' },
    headline: { value: '$12.5B', label: 'losses avoided by 2040' },
    meta: 'Long-range · climate economics',
  },
];

// Which cases are ready to show on the gallery. Indices map 1:1 into both
// CASES (above) and USE_CASE_DEMOS (data/use_case_demos.js), so a card's
// click still resolves the correct demo via getDemoForIndex(index).
//
// All six cases are now backed by a real generated report:
//   0 = diversification, 1 = clean-water, 2 = cultural-expo,
//   3 = microfinance, 4 = residency-visa, 5 = climate-adaptation.
// (Index 6 = Taylor stays hand-authored and is surfaced separately via the
// includeTaylor option, not this list.) Remove an index here to hide a card.
const VISIBLE_CASE_INDICES = [0, 1, 2, 3, 4, 5];

// ── Mini-chart SVG generators ───────────────────────────────────────────
// Monochrome, crafted, varied. INK = charcoal, baseline = muted dashed.
const CW = 252, CH = 116, CP = 10;
// Softened from near-black so the lines read as refined, not heavy.
const INK = 'rgba(24,18,11,0.62)';
const FAINT = 'rgba(24,18,11,0.12)';
const num = (n) => Number(n).toFixed(1);
function _svg(inner, extra = '') { return `<svg viewBox="0 0 ${CW} ${CH}" ${extra} aria-hidden="true">${inner}</svg>`; }

// Faint horizontal gridlines for line/area/compare so they read as a chart.
function _grid(top, bottom) {
  const rows = 3, lines = [];
  for (let i = 0; i <= rows; i++) {
    const y = top + (bottom - top) * (i / rows);
    lines.push(`<line x1="${CP}" y1="${num(y)}" x2="${CW - CP}" y2="${num(y)}" stroke="${FAINT}" stroke-width="1"/>`);
  }
  return lines.join('');
}
function _scaleY(data, top, bottom) {
  const max = Math.max(...data), min = Math.min(...data), rng = (max - min) || 1;
  return (v) => bottom - ((v - min) / rng) * (bottom - top);
}
function _line(data, sy) {
  const step = (CW - CP * 2) / (data.length - 1);
  return data.map((v, i) => [CP + i * step, sy(v)]);
}
function _d(pts) { return pts.map((p, i) => `${i ? 'L' : 'M'}${num(p[0])} ${num(p[1])}`).join(' '); }
function _dots(pts, r = 1.8) { return pts.map(p => `<circle cx="${num(p[0])}" cy="${num(p[1])}" r="${r}" fill="${INK}"/>`).join(''); }

function chartLine(data, { area = false } = {}) {
  const top = 12, bottom = CH - 12;
  const sy = _scaleY(data, top, bottom);
  const pts = _line(data, sy);
  const fill = area ? `<path d="${_d(pts)} L${num(pts[pts.length - 1][0])} ${bottom} L${num(pts[0][0])} ${bottom} Z" fill="rgba(24,18,11,0.08)"/>` : '';
  return _svg(`${_grid(top, bottom)}${fill}<path d="${_d(pts)}" fill="none" stroke="${INK}" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/>${_dots(pts)}`);
}

// Two series — "with project" (solid) vs "without / baseline" (dashed),
// the gap between them shaded to read as the project's impact. Tiny legend.
function chartCompare(series, { labels = ['with', 'without'] } = {}) {
  const top = 26, bottom = CH - 12;
  const all = series[0].concat(series[1]);
  const sy = _scaleY(all, top, bottom);
  const a = _line(series[0], sy), b = _line(series[1], sy);
  const gap = `M${a.map(p => `${num(p[0])} ${num(p[1])}`).join(' L')} L${b.slice().reverse().map(p => `${num(p[0])} ${num(p[1])}`).join(' L')} Z`;
  // Second legend item starts clear of the first label (≈5px per glyph).
  const x2 = CP + 18 + Math.round((labels[0] || '').length * 5.2);
  const legend = `
    <g font-family="JetBrains Mono, monospace" font-size="8.5" fill="rgba(24,18,11,0.6)">
      <circle cx="${CP + 3}" cy="10" r="3" fill="${INK}"/><text x="${CP + 11}" y="13">${labels[0]}</text>
      <line x1="${x2}" y1="10" x2="${x2 + 12}" y2="10" stroke="rgba(24,18,11,0.4)" stroke-width="1.5" stroke-dasharray="3 3"/><text x="${x2 + 18}" y="13">${labels[1]}</text>
    </g>`;
  return _svg(
    `${_grid(top, bottom)}`
    + `<path d="${gap}" fill="rgba(24,18,11,0.10)"/>`
    + `<path d="${_d(b)}" fill="none" stroke="rgba(24,18,11,0.42)" stroke-width="1.6" stroke-dasharray="4 4"/>`
    + `<path d="${_d(a)}" fill="none" stroke="${INK}" stroke-width="1.5" stroke-linejoin="round"/>`
    + `${_dots(a)}`
    + legend
  );
}

// Radar — multi-axis profile (e.g. lift across sectors).
function chartRadar(values, { axes = [] } = {}) {
  const cx = CW / 2, cy = CH / 2 + 2, R = Math.min(cy - 14, 44), N = values.length;
  const ang = (i) => (-Math.PI / 2) + (i * 2 * Math.PI / N);
  const at = (i, r) => [cx + Math.cos(ang(i)) * R * r, cy + Math.sin(ang(i)) * R * r];
  const ring = (r) => `<polygon points="${values.map((_, i) => at(i, r).map(num).join(',')).join(' ')}" fill="none" stroke="${FAINT}" stroke-width="1"/>`;
  const spokes = values.map((_, i) => { const q = at(i, 1); return `<line x1="${cx}" y1="${cy}" x2="${num(q[0])}" y2="${num(q[1])}" stroke="${FAINT}" stroke-width="1"/>`; }).join('');
  const poly = values.map((v, i) => at(i, Math.max(0.08, v)));
  const labelTxt = axes.length ? `<g font-family="JetBrains Mono, monospace" font-size="7.5" fill="rgba(24,18,11,0.5)" text-anchor="middle">${axes.map((ax, i) => { const q = at(i, 1.22); return `<text x="${num(q[0])}" y="${num(q[1] + 2)}">${ax}</text>`; }).join('')}</g>` : '';
  return _svg(`${ring(0.5)}${ring(1)}${spokes}<polygon points="${poly.map(q => q.map(num).join(',')).join(' ')}" fill="rgba(24,18,11,0.12)" stroke="${INK}" stroke-width="1.5"/>${poly.map(q => `<circle cx="${num(q[0])}" cy="${num(q[1])}" r="2" fill="${INK}"/>`).join('')}${labelTxt}`);
}

// Bubble — scatter where size encodes a third dimension (e.g. cohort size).
function chartBubble(items) {
  const top = 12, bottom = CH - 12, maxr = 18;
  const c = items.map((b, i) => {
    const x = CP + b.x * (CW - CP * 2);
    const y = bottom - b.y * (bottom - top);
    const r = 4 + b.r * maxr;
    const last = i === items.length - 1;
    return `<circle cx="${num(x)}" cy="${num(y)}" r="${num(r)}" fill="${last ? 'rgba(24,18,11,0.85)' : 'rgba(24,18,11,0.10)'}" stroke="${INK}" stroke-width="1.3"/>`;
  }).join('');
  // faint trend line through the bubble centres
  const path = items.map((b, i) => {
    const x = CP + b.x * (CW - CP * 2), y = bottom - b.y * (bottom - top);
    return `${i ? 'L' : 'M'}${num(x)} ${num(y)}`;
  }).join(' ');
  return _svg(`<path d="${path}" fill="none" stroke="${FAINT}" stroke-width="1.4" stroke-dasharray="3 4"/>${c}`);
}

function renderChart(chart) {
  if (!chart) return '';
  if (chart.type === 'radar') return chartRadar(chart.data, { axes: chart.axes });
  if (chart.type === 'bubble') return chartBubble(chart.data);
  if (chart.type === 'compare') return chartCompare(chart.data, { labels: chart.labels });
  return chartLine(chart.data, { area: chart.type === 'area' });
}

// Render one card. `uc` is the demo index (into USE_CASE_DEMOS).
function _card(c, uc, cta = 'Explore →') {
  return `
    <button class="lv3-uc-card" data-uc="${uc}" type="button" style="--i:${uc}">
      <div class="lv3-uc-card__top">
        <span class="lv3-uc-card__tag">${c.tag}</span>
      </div>
      <p class="lv3-uc-card__scenario">${c.scenario}</p>
      <div class="lv3-uc-card__viz">
        <div class="lv3-uc-card__chart">${renderChart(c.chart)}</div>
        <div class="lv3-uc-card__readout">
          <span class="lv3-uc-card__hval">${c.headline.value}</span>
          <span class="lv3-uc-card__hlbl">${c.headline.label}</span>
        </div>
        <div class="lv3-uc-card__cap">${c.chart && c.chart.caption ? c.chart.caption : ''}</div>
      </div>
      <div class="lv3-uc-card__foot">
        <span class="lv3-uc-card__meta">${c.meta}</span>
        <span class="lv3-uc-card__go">${cta}</span>
      </div>
    </button>
  `;
}

/**
 * A card click always fires the themed auto-demo walkthrough (Scenario →
 * Simulation → Report) via loka:start-usecase-demo.
 * @param {object} opts
 *  - includeTaylor  prepend a Taylor Swift card (demo index 6).
 *  - bare           render only the cards grid (no section header / note).
 *  - cta            footer affordance label (default "Explore →").
 */
export function createUseCases({ includeTaylor = false, bare = false, cta = 'Explore →' } = {}) {
  const list = [];
  if (includeTaylor) list.push({ card: TAYLOR_CARD, uc: 6 }); // Taylor = USE_CASE_DEMOS[6]
  // Only render whitelisted cases; `uc` keeps the original CASES/USE_CASE_DEMOS
  // index so the click → getDemoForIndex(uc) mapping stays correct even though
  // some cards are hidden.
  CASES.forEach((c, i) => {
    if (VISIBLE_CASE_INDICES.includes(i)) list.push({ card: c, uc: i });
  });

  const cardsHtml = list.map(item => _card(item.card, item.uc, cta)).join('');

  const el = document.createElement(bare ? 'div' : 'section');
  if (bare) {
    el.className = 'lv3-uc-grid';
    el.innerHTML = cardsHtml;
  } else {
    el.className = 'lv3-section lv3-section--usecase';
    el.id = 'use-cases';
    el.innerHTML = `
      <div class="lv3-uc-head">
        <div class="lv3-uc-head__left">
          <span class="lv3-section__label">Use cases</span>
          <h2 class="lv3-section__title">One engine,<br>many decisions.</h2>
        </div>
        <p class="lv3-uc-head__desc">The same world model answers questions across public strategy, development, and resilience — wherever the question is "what happens to the economy if…". Below: representative scenarios and the structured outcomes Loka returns for each.</p>
      </div>
      <div class="lv3-uc-grid">${cardsHtml}</div>
      <p class="lv3-uc-note">Illustrative scenarios — representative of Loka report output, not forecasts.</p>
    `;
  }

  el.querySelectorAll('.lv3-uc-card').forEach(card => {
    card.addEventListener('click', () => {
      const index = parseInt(card.dataset.uc, 10) || 0;
      window.dispatchEvent(new CustomEvent('loka:start-usecase-demo', { detail: { index } }));
    });
  });

  return el;
}
