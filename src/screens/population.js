// POPULATION — the coverage page.
//
// A globe pinned to the viewport that re-frames itself as the reader scrolls,
// one claim per screen. Both the interaction AND the globe are ported 1:1 from
// the reference in docs/worldpage.md — a circular div with an equirectangular
// Earth scrolled horizontally behind it, shaded by inset shadows. The copy is
// ours and is the part that carries the argument; the reference's is
// placeholder ("Journey through an immersive experience").
//
// The globe is SCENERY. An earlier build drew the 237 countries as a WebGL
// point cloud instead, on the theory that continents would emerge from real
// centroids — they do not at one dot per country, and it read as confetti on a
// wire cage. That renderer is in git history (components/globe-3d.js) if the
// data layer is ever wanted back on top of this. Until then, nothing on the
// globe encodes anything, so no copy may claim that it does.
//
// THE ARGUMENT THIS PAGE MAKES
// ----------------------------
// Not "we have data on 237 countries" — every vendor says that. The claim is
// the asymmetry: 237 countries are anchored to observed UN counts on exactly
// two dimensions, and precisely ONE has an individual-record pool that carries
// the joint distribution. One gold point, 236 blue. Saying so out loud is the
// credibility argument, and it is also what the pack's own MANIFEST demands
// ("Marginals cannot substitute for microdata"). Do not soften it to make the
// globe look busier.
//
// Every number in the copy below comes from ATLAS_META, which is generated from
// the pack by backend/scripts/build_population_atlas.py. If a figure here is
// hardcoded, it is because it reads better inline — but it must match the pack,
// so the numbers are pulled from the meta wherever the sentence allows.

import '../dark-landing.css';   // .lw tokens + .lw-nav/.lw-btn, reused verbatim
import '../styles/population.css';
import { COUNTRIES, ATLAS_META as M } from '../data/population_atlas.js';

const num = (v) => Number(v || 0).toLocaleString('en-US');

// Every country figure on this page is ADULTS, because that is what the pack
// can actually simulate: the structural layer starts at the UN's 20-24 band, so
// the ~2.7bn people under 20 in the all-ages totals could never be drawn. The
// atlas generator applies that cut, and the totals come from it rather than
// being summed here — a hand-rolled sum would keep reporting the old number if
// the pack's age scope ever moved.
const ADULTS = M.adultsRepresented;
const TINY = COUNTRIES.filter((c) => c.p < 1e6).length;
const SMALLEST = COUNTRIES[COUNTRIES.length - 1];
const BILLIONS = (ADULTS / 1e9).toFixed(1);

// Globe framings, in the reference's own units: xPct/yPct are read as vw/vh and
// scale multiplies the 250px ball.
const SECTIONS = [
  {
    id: 'coverage',
    badge: 'Coverage',
    kicker: `UN WPP ${M.referenceYear} · pack ${M.packVersion}`,
    title: `${BILLIONS} billion adults,<br>country by country.`,
    body: `<p>Our population pack covers ${M.countries} countries — every state and territory the UN
      publishes, from India's 1.0 billion adults down to the Holy See's ${num(SMALLEST.p)}.</p>
      <p>Adults, not headcount: the pack starts at the UN's 20-24 band, so the under-20s in the
      published totals are counted by the source but are never simulated. Each country is anchored to
      a published count rather than a modelled guess. What that anchoring does and does not buy you
      is the rest of this page.</p>`,
    stats: [
      ['Countries', num(M.countries)],
      ['Adults represented', num(ADULTS)],
      ['Source', 'UN World Population Prospects'],
    ],
    align: 'left',
    // 74 clipped the last ~34px of the text column at 1280px wide; 79 clears it
    // at every width the layout supports.
    globe: { xPct: 79, yPct: 50, scale: 1.35 },
  },
  {
    id: 'anchored',
    badge: 'Anchored',
    kicker: 'Observed, not estimated',
    title: 'Every country is a published count.',
    body: `<p>For all ${M.countries} countries the age&nbsp;×&nbsp;sex cross-tab is a real figure from the
      UN's ${M.referenceYear} revision. When a simulation needs a 34-year-old woman in Uruguay, the share
      she represents is read out of that table — not sampled from a model's impression of Uruguay.</p>
      <p>${TINY} of these countries have fewer than a million adults. The smallest,
      ${SMALLEST.n}, has ${num(SMALLEST.p)}. They are all in the pack. Dropping them would have been a
      modelling decision, and we did not make it.</p>`,
    align: 'center',
    globe: { xPct: 50, yPct: 20, scale: 0.82 },
  },
  {
    id: 'asymmetry',
    badge: 'The asymmetry',
    kicker: 'Where the honesty is',
    title: 'One country has the people.<br>We don\'t pretend the other 236 do.',
    body: `<p>Anchoring a distribution is not the same as holding it. A cross-tab gives you two
      dimensions — age and sex. It cannot tell you whether that 34-year-old woman also finished
      college, is uninsured, or works part-time, because a marginal table does not carry the joint
      distribution. No amount of modelling recovers what the table never had.</p>
      <p>Individual records that may lawfully be redistributed exist for essentially one country. The
      US Census Bureau's ACS PUMS gives us <strong>${num(M.deepPoolSize)} records</strong>, filtered from
      ${num(M.deepRowsRead)} rows, standing in for ${num(M.deepPopulationRepresented)} people across
      <strong>${M.deepDims.length} observed dimensions</strong>. The pool's worst per-dimension
      divergence from the published source is ${(M.deepMaxTvd * 100).toFixed(3)}%.</p>
      <p>That is one country out of ${M.countries}. For the other ${M.countries - M.deepCount} we know two
      things — and we say two.</p>
      <p class="pop-note">Scope differs by tier because the sources do: the deep pool is
      ${M.deepScope}; the structural layer is ${M.structuralScope}. Neither is rounded to make the
      other look tidier.</p>`,
    compare: true,
    align: 'left',
    // Right of the text column, not left of it. At 1.95 the ball is ~487px
    // wide, so at x=31 it sat squarely on top of a left-aligned column and the
    // whole section became unreadable. Kept large and pushed past the right
    // edge instead — the reference does the same thing on its third section
    // (left: 90%, scale: 2), where bleeding off-screen is the intent.
    globe: { xPct: 86, yPct: 50, scale: 1.95 },
  },
  {
    id: 'principles',
    badge: 'Constraints',
    kicker: 'From the pack manifest, verbatim',
    title: 'Missing values stay missing.',
    body: `<p>These are not aspirations in a blog post. They are the rules the pack builder enforces,
      copied out of its manifest:</p>`,
    principles: M.principles,
    align: 'center',
    dimGlobe: true,
    globe: { xPct: 50, yPct: 50, scale: 2.35 },
  },
  {
    id: 'run',
    badge: 'Next',
    kicker: '',
    title: 'Now run something on top of it.',
    body: `<p>A population you can point at is the floor, not the product. The simulation puts agents on
      these distributions and lets a policy play out against them — and every figure it reports stays
      traceable back to whichever tier it came from.</p>`,
    actions: true,
    align: 'center',
    globe: { xPct: 50, yPct: 62, scale: 1.15 },
  },
];

export function createPopulation({ onHome, onStart, onBenchmark } = {}) {

  const reduced = (() => {
    try { return window.matchMedia('(prefers-reduced-motion: reduce)').matches; }
    catch { return false; }
  })();

  const el = document.createElement('div');
  el.className = 'screen lw pop';
  el.id = 'screen-population';

  const secHtml = SECTIONS.map((s, i) => `
    <section class="pop-sec" data-align="${s.align}" data-idx="${i}" id="pop-${s.id}">
      <div class="pop-inner">
        ${s.kicker ? `<div class="pop-kicker">${s.kicker}</div>` : ''}
        <h2 class="pop-title">${s.title}</h2>
        <div class="pop-body">${s.body}</div>
        ${s.stats ? `<div class="pop-stats">${s.stats.map(([k, v]) => `
          <div class="pop-stat"><span class="pop-stat__k">${k}</span><span class="pop-stat__v">${v}</span></div>
        `).join('')}</div>` : ''}
        ${s.compare ? `
          <div class="pop-compare">
            <div class="pop-col">
              <div class="pop-col__t"><span class="pop-col__dot" style="background:#a9853f"></span>Individual records</div>
              <div class="pop-col__n">${M.deepDims.length}</div>
              <div class="pop-col__u">observed dimensions · ${M.deepCount} country</div>
              <ul class="pop-col__l">${M.deepDims.map((d) => `<li>${d.replace(/_/g, ' ')}</li>`).join('')}</ul>
            </div>
            <div class="pop-col">
              <div class="pop-col__t"><span class="pop-col__dot" style="background:#2f4f8f"></span>Cross-tab only</div>
              <div class="pop-col__n">${M.structuralDims.length}</div>
              <div class="pop-col__u">observed dimensions · ${M.countries - M.deepCount} countries</div>
              <ul class="pop-col__l">${M.structuralDims.map((d) => `<li>${d}</li>`).join('')}
                <li style="opacity:.45">everything else — estimated,<br>and tagged as such</li></ul>
            </div>
          </div>` : ''}
        ${s.principles ? `<ol class="pop-principles">${s.principles.map((p) => `<li>${p}</li>`).join('')}</ol>` : ''}
        ${s.actions ? `
          <div class="pop-actions">
            <button class="lw-btn" data-act="start">Start Simulation</button>
            <button class="lw-btn" data-act="benchmark">See a benchmark</button>
          </div>
          <div class="pop-src">
            ${M.sources.map((x) => `<div>${x.id} · <a href="${x.url}" target="_blank" rel="noopener">source</a></div>`).join('')}
            <div>pack ${M.packVersion} · generated ${M.generatedAt}</div>
          </div>` : ''}
      </div>
    </section>`).join('');

  el.innerHTML = `
    <!-- is-light is pinned rather than scroll-driven: unlike the landing, every
         section of this page sits on the same cream ground, so there is no dark
         band for the nav to flip back over. -->
    <nav class="lw-nav is-light">
      <button class="lw-logo" data-act="home">LokaWorld</button>
      <div class="lw-nav-links">
        <button class="lw-nav-link" data-act="home">Use Cases</button>
        <button class="lw-nav-link" data-act="home">Research</button>
        <button class="lw-nav-link is-on" aria-current="page">Population</button>
        <button class="lw-nav-link" data-act="benchmark">Benchmark</button>
        <button class="lw-btn" data-act="start">Start Simulation</button>
      </div>
    </nav>
    <div class="pop-progress"><div class="pop-progress__bar"></div></div>
    <div class="pop-globe" data-globe aria-hidden="true">
      <div class="pop-globe__ball">
        ${/* The reference's seven stars, at its offsets and timings. They sit
              inside the clipped circle, so most are only visible as they drift
              past its edge — which is what gives the rim its flicker. */''}
        ${[[-20, 0, 3], [-40, 30, 2], [350, 90, 4], [200, 290, 3],
           [50, 270, 1.5], [250, -50, 4], [290, 60, 2]].map(([l, t, d]) =>
          `<span class="pop-star" style="left:${l}px;top:${t}px;animation:pop-twinkle ${d}s infinite"></span>`).join('')}
      </div>
    </div>
    <div class="pop-rail">${SECTIONS.map((s, i) =>
      `<button data-go="${i}" aria-label="${s.badge}"></button>`).join('')}</div>
    <div class="pop-sections">${secHtml}</div>
  `;

  el.querySelectorAll('[data-act="start"]').forEach((b) =>
    b.addEventListener('click', () => onStart && onStart()));
  el.querySelectorAll('[data-act="home"]').forEach((b) =>
    b.addEventListener('click', () => onHome && onHome()));
  el.querySelectorAll('[data-act="benchmark"]').forEach((b) =>
    b.addEventListener('click', () => onBenchmark && onBenchmark()));

  const globeWrap = el.querySelector('[data-globe]');
  const bar = el.querySelector('.pop-progress__bar');
  const dots = [...el.querySelectorAll('.pop-rail button')];
  const secs = [...el.querySelectorAll('.pop-sec')];

  dots.forEach((d, i) => d.addEventListener('click', () =>
    secs[i].scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'center' })));

  let active = -1;
  let io = null;
  let onScroll = null;

  // The reference's framing transform, verbatim: move to the section's point in
  // viewport units, pull back by half the element, then scale. The two
  // translate3d calls are kept separate (rather than folded into one) because
  // the second is a self-centring offset in % of the element, which cannot be
  // expressed in the same call as the vw/vh one.
  function frame(g) {
    return `translate3d(${g.xPct}vw, ${g.yPct}vh, 0) translate3d(-50%, -50%, 0)`
      + ` scale3d(${g.scale}, ${g.scale}, 1)`;
  }

  function setActive(i) {
    if (i === active || i < 0) return;
    active = i;
    dots.forEach((d, k) => d.classList.toggle('is-on', k === i));
    const s = SECTIONS[i];
    globeWrap.classList.toggle('is-dim', !!s.dimGlobe);
    globeWrap.style.transform = frame(s.globe);
  }

  el._onActivate = () => {
    el._onDeactivate();               // re-entrant: never stack observers

    // Section detection by intersection with a band across the middle of the
    // viewport, rather than per-frame geometry maths on every section.
    io = new IntersectionObserver((entries) => {
      entries.forEach((e) => {
        if (e.isIntersecting) setActive(Number(e.target.dataset.idx));
      });
    }, { rootMargin: '-45% 0px -45% 0px', threshold: 0 });
    secs.forEach((s) => io.observe(s));

    let ticking = false;
    onScroll = () => {
      if (ticking) return;
      ticking = true;
      requestAnimationFrame(() => {
        const max = document.documentElement.scrollHeight - window.innerHeight;
        const p = max > 0 ? Math.min(Math.max(window.pageYOffset / max, 0), 1) : 0;
        bar.style.transform = `scaleX(${p})`;
        ticking = false;
      });
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();
    setActive(0);
  };

  el._onDeactivate = () => {
    if (io) { io.disconnect(); io = null; }
    if (onScroll) window.removeEventListener('scroll', onScroll);
    onScroll = null;
    active = -1;
  };

  return el;
}
