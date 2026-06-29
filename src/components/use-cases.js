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
    metrics: [
      { label: 'Non-oil GDP share', value: '+6.8pp' },
      { label: 'Private-sector jobs', value: '+140K' },
      { label: 'Annual FDI', value: '+$4.2B' },
    ],
    meta: '5-year horizon · diversification',
  },
  {
    tag: 'Public health',
    scenario: 'A national program expands clean water and sanitation to 2 million people.',
    metrics: [
      { label: 'Economic return', value: '3.6× / 10y' },
      { label: 'Waterborne disease', value: '−24%' },
      { label: 'Work-days gained', value: '+14M / yr' },
    ],
    meta: '10-year horizon · development outcomes',
  },
  {
    tag: 'Major events',
    scenario: 'A capital city hosts a year-long international cultural exposition.',
    metrics: [
      { label: 'GDP impact (12mo)', value: '+1.9%' },
      { label: 'Visitors', value: '6.4M' },
      { label: 'Hospitality ADR', value: '+28%' },
    ],
    meta: '12-month horizon · tourism & hospitality',
  },
  {
    tag: 'Economic inclusion',
    scenario: 'A microfinance and skills program reaches 100K women entrepreneurs.',
    metrics: [
      { label: 'Household income', value: '+34%' },
      { label: 'Local multiplier', value: '1.7×' },
      { label: 'New microbusinesses', value: '+58K' },
    ],
    meta: 'Regional · grassroots economy',
  },
  {
    tag: 'Public policy',
    scenario: 'A nation introduces a 10-year residency visa for skilled professionals.',
    metrics: [
      { label: 'Net skilled inflow', value: '+85K/yr' },
      { label: 'FDI', value: '+1.3% GDP' },
      { label: 'Housing demand', value: '+4.6%' },
    ],
    meta: 'Policy simulation · labor market',
  },
  {
    tag: 'Climate & resilience',
    scenario: 'A coastal region invests $3B in climate-adaptation infrastructure.',
    metrics: [
      { label: 'Avoided losses by 2040', value: '$11B' },
      { label: 'GDP protected', value: '+2.1%' },
      { label: 'Resilient jobs', value: '+40K' },
    ],
    meta: 'Long-range · climate economics',
  },
];

export function createUseCases({ onStart } = {}) {
  const el = document.createElement('section');
  el.className = 'lv3-section lv3-section--usecase';
  el.id = 'use-cases';

  const cards = CASES.map((c, i) => `
    <button class="lv3-uc-card" data-uc="${i}" type="button" style="--i:${i}">
      <div class="lv3-uc-card__top">
        <div class="lv3-uc-card__lead">
          <span class="lv3-uc-card__icon">${ICONS[i] || ''}</span>
          <span class="lv3-uc-card__idx">${String(i + 1).padStart(2, '0')}</span>
        </div>
        <span class="lv3-uc-card__tag">${c.tag}</span>
      </div>
      <p class="lv3-uc-card__scenario">${c.scenario}</p>
      <div class="lv3-uc-card__metrics">
        ${c.metrics.map(m => `
          <div class="lv3-uc-metric">
            <span class="lv3-uc-metric__label">${m.label}</span>
            <span class="lv3-uc-metric__val">${m.value}</span>
          </div>
        `).join('')}
      </div>
      <div class="lv3-uc-card__foot">
        <span class="lv3-uc-card__meta">${c.meta}</span>
        <span class="lv3-uc-card__go">Explore →</span>
      </div>
    </button>
  `).join('');

  el.innerHTML = `
    <div class="lv3-uc-head">
      <div class="lv3-uc-head__left">
        <span class="lv3-section__label">Use cases</span>
        <h2 class="lv3-section__title">One engine,<br>many decisions.</h2>
      </div>
      <p class="lv3-uc-head__desc">The same world model answers questions across public strategy, development, and resilience — wherever the question is "what happens to the economy if…". Below: representative scenarios and the structured outcomes Loka returns for each.</p>
    </div>

    <div class="lv3-uc-grid">${cards}</div>

    <p class="lv3-uc-note">Illustrative scenarios — representative of Loka report output, not forecasts.</p>
  `;

  // A card click drops the visitor into the simulation flow. (Pre-filling
  // the scenario text is a follow-up; for now any card starts a run.)
  el.querySelectorAll('.lv3-uc-card').forEach(card => {
    card.addEventListener('click', () => {
      if (onStart) onStart();
      else openPilotForm();
    });
  });

  return el;
}
