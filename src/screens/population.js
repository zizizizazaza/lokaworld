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
import { siteNavHtml, bindSiteNav } from '../components/site-nav.js';

const num = (v) => Number(v || 0).toLocaleString('en-US');

// Digit-column odometer for the display figures only (hero 237 / 100%,
// third-screen 236). Body copy, the nine-row inventory, and the colophon
// stay static — sliding those reads as a dashboard, not a page.
function slideNum(str) {
  let reduced = false;
  try { reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches; }
  catch { /* keep false */ }
  if (reduced) return String(str);
  let i = 0;
  return [...String(str)].map((ch) => {
    if (!/\d/.test(ch)) return `<span class="pop-slide__ch">${ch}</span>`;
    const d = Number(ch);
    const delay = i++ * 75;
    const stack = '0123456789'.split('').map((n) => `<span>${n}</span>`).join('');
    return `<span class="pop-slide" style="--d:${d};--delay:${delay}ms" aria-hidden="true"><span class="pop-slide__track">${stack}</span></span>`;
  }).join('');
}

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

// The hero leads with what the pack HOLDS, not with what it covers. Both are
// true and both were already on the page, but 5.5bn set in the largest type
// with the record count tucked into a colophon ranked them the flattering way
// round — the coverage figure is a property of published UN tables, the
// records are the thing we actually built. Leading with the smaller, harder
// number is the same discipline the rest of the page argues for.
const RECORDS = M.recordsHeld;
const MILLIONS = (RECORDS / 1e6).toFixed(1).replace(/\.0$/, '');

// Globe framings, in the reference's own units: xPct/yPct are read as vw/vh and
// scale multiplies the 250px ball. One shared globe for every screen — the
// hero leaves an empty slot in the center so the ball can sit there, then
// re-frame to the next section on scroll.
const SECTIONS = [
  {
    id: 'coverage',
    layout: 'hero',
    title: `${MILLIONS} million people, on the record.`,
    body: 'The population your simulated agents are drawn from — one row per real '
      + 'survey respondent, not a persona a model invented.',
    flanks: {
      left: {
        // Per RECORD, and a RANGE. Two traps sit here, both of which this page
        // would be caught by first: the union across pools (M.attributesUnion)
        // describes no record at all, because no respondent answered both the
        // Census and the GSS questionnaire; and the larger of the two pools'
        // figures, printed beside "10.2 million", claims eighteen answers from
        // ten million people who gave twelve.
        v: M.attributesPerRecordMin === M.attributesPerRecord
          ? num(M.attributesPerRecord)
          : `${M.attributesPerRecordMin}–${M.attributesPerRecord}`,
        k: 'Attributes per record',
        s: 'Observed, never imputed.',
      },
      right: {
        // Coverage keeps its place, one rank below the holdings figure it used
        // to outrank. Stated as adults reached rather than as "100%", which
        // read as completeness and the next screen then contradicted.
        k: 'Adults reached, in 237 countries',
        v: `${BILLIONS}bn`,
        s: 'Two attributes everywhere, more where the records go.',
      },
    },
    align: 'center',
    globe: { xPct: 50, yPct: 58, scale: 1.36 },
  },
  {
    id: 'anchored',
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
    layout: 'split',
    align: 'left',
    // Right of the two copy columns. At 1.95 the ball is ~487px wide; bleeding
    // off the right edge is the intent (the reference does the same at left:
    // 90%, scale: 2). The split layout leaves an empty third track so 236
    // does not sit under the sphere.
    // Pushed past the right edge. The chip columns are wider than the old
    // dotted list, and at x=86 the thin column's chips ran 109px into the
    // sphere — unreadable against the terrain, on the one screen whose whole
    // job is the side-by-side comparison. Bleeding off-screen is the intent
    // here (the reference does the same at left: 90%).
    globe: { xPct: 99, yPct: 50, scale: 1.95 },
  },
];

// Card blocks closing the page — the layout from docs/card.md, which is a 2-up
// grid of image tiles whose heading rolls letter-by-letter on hover.
//
// Ported without its dependencies. The reference needs framer-motion for the
// letter roll and react-icons for the arrow; neither is in this project, and
// neither is necessary: the roll is a fixed-height box holding two stacked
// copies of the letter, moved by a CSS transform with a per-letter
// transition-delay for the stagger, and the arrow is one inline SVG. The
// desaturate-until-hover treatment is the landing's own (.lw-uc-thumb), so the
// tiles read as part of the site rather than as an imported widget.
//
// This closes the page with the CTA that used to be a full scroll section
// ("Now run something on top of it"). It reads better as four tiles than as one
// more pinned-globe screen, which is why the section was dropped.
//
// Per card: `href` opens an external URL, `act` fires one of the screen's
// callbacks.

// Short headings on purpose — the roll animates per letter, and a long heading
// turns a 175ms stagger into a wave that is still travelling after the pointer
// has left.
const CARD_BLOCKS = [
  {
    id: 'pop-next',
    kicker: 'Next',
    title: 'Run something on top of it.',
    cards: [
      {
        heading: 'Simulate',
        desc: 'Put agents on these distributions and let a policy play out against them.',
        img: '/paper-bg/city.jpg',
        act: 'start',
      },
      {
        heading: 'Benchmark',
        desc: 'The same task run against a competing engine, scored on one identical brief.',
        img: '/paper-bg/office.jpg',
        act: 'benchmark',
      },
      {
        heading: 'Use cases',
        desc: 'Finished studies — the question asked, the world built, the report it produced.',
        img: '/paper-bg/arch-orange.jpg',
        act: 'home',
      },
      {
        heading: 'Research',
        desc: 'The papers and methods the simulation engine is built on.',
        img: '/paper-bg/grad-teal.jpg',
        act: 'home',
      },
    ],
  },
];

// Two stacked copies of each letter inside a clipped box; the hover transform
// slides the second into place. The delay is what staggers it across the word
// (the reference does the same with framer-motion's staggerChildren: 0.035).
const rollLetters = (text) => [...text].map((ch, i) => {
  const c = ch === ' ' ? '&nbsp;' : ch;
  return `<span class="pop-ltr" style="transition-delay:${i * 35}ms"><span>${c}</span><span>${c}</span></span>`;
}).join('');

const ARROW = '<svg class="pop-card__arrow" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
  + 'stroke-width="1.5" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>';

function cardHtml(c) {
  // A card with nowhere to go is a <div>: making it a button would put a
  // keyboard stop on something that does not respond, and the arrow would
  // promise a destination that is not there.
  const interactive = !!(c.href || c.act);
  const tag = c.href ? 'a' : (interactive ? 'button' : 'div');
  let attrs = '';
  if (c.href) attrs = `href="${c.href}" target="_blank" rel="noopener"`;
  else if (c.act) attrs = `type="button" data-act="${c.act}"`;
  return `<${tag} class="pop-card${interactive ? '' : ' is-static'}" ${attrs}>
      <span class="pop-card__img" style="background-image:url('${c.img}')"></span>
      <span class="pop-card__body">
        ${interactive ? ARROW : ''}
        <span class="pop-card__txt">
          <span class="pop-card__h">${rollLetters(c.heading)}</span>
          <span class="pop-card__p">${c.desc}</span>
        </span>
      </span>
    </${tag}>`;
}

function cardBlocksHtml() {
  return CARD_BLOCKS.map((b) => `
    <section class="pop-outro" id="${b.id}">
      <div class="pop-outro__head">
        <div class="pop-kicker">${b.kicker}</div>
        <h2 class="pop-outro__h">${b.title}</h2>
      </div>
      <div class="pop-cards">${b.cards.map(cardHtml).join('')}</div>
    </section>`).join('');
}


// Both columns speak the same visual language — a row per attribute, a chip per
// category — because the argument IS the difference in mass. The old version
// printed "Age … 8" against a lone "236", which asked the reader to take the
// asymmetry on trust and left the 8 unexplained (8 what?). Spelling the
// categories out answers that and makes the contrast something you see before
// you read: nine rows of chips beside two.
const TITLE_CASE = (k) => k.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase());

// Spelled-out counts for the prose. These used to be typed into the copy —
// "Nine attributes", "the other seven" — and both went stale the moment the
// pool gained columns, on a page whose whole argument is that its numbers can
// be checked. Anything the reader can count on screen is now counted here.
const WORDS = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven',
               'eight', 'nine', 'ten', 'eleven', 'twelve', 'thirteen',
               'fourteen', 'fifteen', 'sixteen', 'seventeen', 'eighteen',
               'nineteen', 'twenty'];
const WORD = (n) => WORDS[n] || num(n);
const WORD_CAP = (n) => WORD(n).replace(/^\w/, (c) => c.toUpperCase());

// Display-only abbreviations for labels too long to sit inside their segment.
// The qualifier is kept wherever it changes the meaning — "White NH" not
// "White", because non-Hispanic white is a different group from white — and
// the untouched label is always on the segment's tooltip.
const SHORT_LABEL = {
  'Less than high school': 'No diploma',
  'White (non-Hispanic)': 'White NH',
  'Black (non-Hispanic)': 'Black NH',
  'Asian (non-Hispanic)': 'Asian NH',
  'American Indian / Alaska Native': 'Native',
  'Pacific Islander': 'Pacific Is.',
  'Two or more races': 'Two+ races',
  'No income / loss': 'No income',
  'Not in labor force': 'Not in labour force',
};

// One attribute = one band, divided into its categories at their REAL
// population shares. Two earlier passes rendered this as a list — first boxed
// chips (read as form inputs), then serif text with middots (read as a spec
// sheet). Both asked the reader to count words to feel the difference. A band
// is read before it is read: nine filled bands beside two is the argument,
// and because the widths are the pack's own audited shares, the picture is
// the data rather than an illustration of it.
//
// Segment labels are printed inside any segment wide enough to hold one and
// carried in the title attribute otherwise — the detail stays reachable
// without turning the band back into a list.
function attrRow(key, cats, covers) {
  if (!cats.length) {
    return `<div class="pop-band is-empty">
      <span class="pop-band__name">${TITLE_CASE(key)}</span>
      <span class="pop-band__track"><span class="pop-band__none"></span></span>
    </div>`;
  }
  // The ramp spans a fixed lightness range and divides it by the number of
  // categories, rather than stepping a fixed amount per category. A fixed step
  // was tuned for the eight-band attributes and broke the moment `state`
  // arrived with 51: 76% − 50 × 4.4% clamps to black, so half the row rendered
  // as one dark mass and the distribution inside it was invisible.
  const step = 32 / Math.max(1, cats.length - 1);
  const segs = cats.map((c, i) => {
    const pct = (c.s * 100);
    const short = SHORT_LABEL[c.v] || c.v;
    // Print the label only where the segment can actually hold it. A flat
    // percentage cut-off does not work — a 10% segment fits "18-24" and not
    // "Less than high school" — so the test is against the label's own length,
    // in monospace characters. The full text stays on the title attribute.
    const fits = pct >= short.length * 0.78 + 1.4;
    // data-* rather than title: the native tooltip waits about a second, cannot
    // be styled, and never appears on a touch screen — and the segments that
    // need it most are the narrow ones, which carry no label at all. The
    // readout under the bands reads these attributes instead.
    return `<span class="pop-seg" style="--w:${pct.toFixed(3)}%;--l:${(76 - i * step).toFixed(2)}%"
      data-a="${TITLE_CASE(key)}" data-v="${c.v}" data-p="${pct.toFixed(pct < 1 ? 2 : 1)}">
      <span class="pop-seg__t">${fits ? short : ''}</span>
    </span>`;
  }).join('');
  // The coverage figure is stated once per GROUP, not once per row. Printing
  // it on every line repeated 258,753,076 ten times down the page: an entire
  // column that changed twice and read as noise, while the thing it was there
  // to show — that these attributes split into two coverage tiers — had to be
  // reconstructed by comparing twelve numbers. It is now the group's heading.
  // The category count, stated on the row. Without it an unlabelled block is
  // indistinguishable from a broken one: a reader looking at 49 blank segments
  // in `state` has no way to know that 51 is the number they SHOULD see, so
  // the row reads as unfinished rather than as fine-grained. It is also the
  // thing the deep tier is selling — 51 states where the old pool had 4
  // regions — and the page was not saying it anywhere.
  const wide = covers >= M.coversAll;
  return `<div class="pop-band${wide ? ' is-universal' : ''}">
    <span class="pop-band__name">${TITLE_CASE(key)}<em>${cats.length}</em></span>
    <span class="pop-band__track">${segs}</span>
  </div>`;
}

// Where the individual records are from, said in the colophon rather than as a
// label on the screen.
//
// Not optional and not a matter of taste: the deep tier draws `state` and
// `region` bands whose categories are California, Texas, the Midwest. A reader
// is shown one country's internal geography and, without this, is never told
// which country's — so the natural reading is that ten million records are
// spread across the 237 the screen above just counted.
//
// Written from the pack, so the day a second pool lands the sentence stops
// saying "the United States" by itself. Hardcoding it is how a page ends up
// claiming last quarter's coverage.
function deepWhere() {
  const names = (M.deepNames || []).map((n) =>
    n.replace(/^United States of America$/, 'the United States'));
  if (!names.length) return '';
  if (names.length === 1) return `today all of them from ${names[0]}`;
  if (names.length === 2) return `from ${names[0]} and ${names[1]}`;
  return `from ${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
}

// One coverage tier: its heading, then its attributes.
//
// The heading carries NO population figure. It briefly carried two — 5.5bn
// against the universal tier, 258.7m against the deep one — and they were
// removed because the page states a third number, 10.2 million, in type twice
// this size on the first screen. All three are true and all three count
// different things: records held, adults the published tables describe, adults
// this pool's weights expand to. A reader does not perform that reconciliation
// and should not be asked to; they see one page contradicting itself about its
// own size, on a page whose only argument is that its numbers hold up. The
// relationship is stated once, in prose, in the colophon below the bands —
// which is the one place there is room to say which is which.
function tierHtml(label, rows) {
  if (!rows) return '';
  return `<div class="pop-tier">
    <div class="pop-tier__head">
      <span class="pop-tier__label">${label}</span>
      <span class="pop-tier__rule" aria-hidden="true"></span>
    </div>
    <div class="pop-bands">${rows}</div>
  </div>`;
}

// "Deal a record" — the page's one interactive control.
//
// Every claim above it is a distribution, and a distribution is something a
// reader has to take on faith. Dealing one record makes it checkable in a
// click: this is a person the Census Bureau interviewed, with the answers they
// gave, and nothing filled in where they did not answer. The competing
// explorers sample a generated persona; the difference is the whole argument
// of the page and it survives no amount of prose, so it is shown instead.
function recordHtml(row, id) {
  const S = M.sampleRecords || {};
  const vals = M.deepValues || {};
  // One line, not a grid of labelled cells. Five earlier passes all kept that
  // grid and only restyled the box around it — white panel, no panel, manila
  // punched card, ink plate, light sheet — and every one of them read as a
  // spreadsheet row given a new skin, because that is what it was. The field
  // names are already down the left of the bands above; repeating them beside
  // each value was the clutter, and dropping them leaves a person described
  // rather than a record tabulated.
  const cells = (S.fields || []).map((f, i) => {
    const idx = row[i];
    const cat = idx >= 0 ? (vals[f] || [])[idx] : null;
    return `<span class="pop-rec__v${cat ? '' : ' is-blank'}" data-k="${f}"
      title="${TITLE_CASE(f)}">${cat ? cat.v : 'not answered'}</span>`;
  }).join('<span class="pop-rec__sep" aria-hidden="true">·</span>');
  // The person leads, at display size. Set at body size it read as a caption
  // under the bands — the block had no weight at all, which is what a box was
  // being asked to supply in five earlier versions. Scale supplies it without
  // drawing one.
  //
  // The identity and the control follow, because the sentence is the subject
  // and the number is its footnote. A record you can point at is checkable in
  // a way a well-formed paragraph is not.
  return `<p class="pop-rec__line">${cells}</p>
    <div class="pop-rec__meta">
      <button class="pop-rec__btn" type="button" data-deal-btn>
        <span>Deal another</span>
        <svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true">
          <path d="M2 8h11M9 4l4 4-4 4" fill="none" stroke="currentColor"
            stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
      </button>
      <span class="pop-rec__no">Record ${num(id)} of ${num(S.of || 0)}</span>
    </div>`;
}


function dealerHtml() {
  const S = M.sampleRecords || {};
  if (!(S.rows || []).length) return '';
  return `<section class="pop-rec pop-tier" data-deal>
    <header class="pop-tier__head">
      <span class="pop-tier__label">One record <span>·</span> dealt from the pool</span>
      <span class="pop-tier__rule" aria-hidden="true"></span>
    </header>
    <div class="pop-rec__body" data-deal-body>${recordHtml(S.rows[0], (S.ids || [])[0])}</div>
    <p class="pop-rec__foot">One respondent from the Census Bureau's public-use
      microdata. The ${WORD((S.fields || []).length)} values were recorded on the same
      person — which is the part a model cannot invent.</p>
  </section>`;
}

function splitHtml(s, i) {
  const others = M.countries - M.deepCount;
  const vals = M.deepValues || {};
  const shown = M.deepVars.filter((k) => (vals[k] || []).length);
  const world = M.worldValues || {};
  // Counted, not typed: how many bands are drawn, and how many of those the
  // UN covers for every adult rather than the deep pool covering for one
  // country. The heading is an assertion about what is on screen below it.
  const universal = shown.filter((k) => world[k] && world[k].length).length;
  const deepOnly = shown.length - universal;
  // Age and sex are drawn at WORLD shares, because those are the two the page
  // claims for every adult; the other seven at the deep pool's shares, which
  // is the population they are actually observed in. Using one country's age
  // curve under a global coverage figure would be the substitution this page
  // exists to argue against — the world skews younger than the US does.
  const isWorld = (k) => !!(world[k] && world[k].length);
  // Universal first, then the deep tier. Alphabetical order interleaved them —
  // age 1st, sex 10th — so the two tiers could not be seen as tiers at all.
  const worldRows = shown.filter(isWorld)
    .map((k) => attrRow(k, world[k], M.coversAll)).join('');
  const deepRows = shown.filter((k) => !isWorld(k))
    .map((k) => attrRow(k, vals[k], M.coversDeep)).join('');
  // One column only. The structural side used to be drawn beside this one —
  // the same nine rows with seven blank — and the contrast carried the
  // heading. It was cut deliberately; the heading now has to carry it alone,
  // so the bands get the full width instead of half of it.
  return `<section class="pop-sec pop-sec--split" data-align="left" data-idx="${i}" id="pop-${s.id}">
    <div class="pop-split">
      <header class="pop-split__head">
        <h2 class="pop-split__title">${WORD_CAP(shown.length)} attributes.<br>${WORD_CAP(universal)} of them, <em>everywhere</em>.</h2>
        <p class="pop-split__sub">One population at two depths. Every band is a real
          distribution — the widths are published shares, not an illustration of them.</p>
      </header>
      <div class="pop-split__us">
        ${tierHtml(`${WORD_CAP(universal)} attributes <span>·</span> every adult on earth`,
                   worldRows)}
        ${tierHtml(`${WORD_CAP(deepOnly)} more <span>·</span> wherever individual records exist`,
                   deepRows)}
        <div class="pop-tip" data-tip aria-hidden="true"></div>
        <p class="pop-readout">Point at any band for the category and its exact share</p>
        <p class="pop-split__colophon">Age and sex come from the UN and cover every adult;
          the other ${WORD(deepOnly)} from ${num(M.deepPoolSize)} individual records inside
          that same population, ${deepWhere()} <span>·</span>
          ${(M.deepMaxTvd * 100).toFixed(3)}% divergence from the published source</p>
        ${dealerHtml()}
      </div>
      <div class="pop-split__void" aria-hidden="true"></div>
    </div>
  </section>`;
}

function heroFlank(side, f) {
  return `<aside class="pop-hero__flank is-${side}">
    <span class="pop-hero__fn pop-slide-wrap" aria-label="${f.v}">${slideNum(f.v)}</span>
    <span class="pop-hero__fk">${f.k}</span>
    <span class="pop-hero__fs">${f.s}</span>
  </aside>`;
}

function heroHtml(s, i) {
  const { left, right } = s.flanks;
  return `<section class="pop-sec pop-sec--hero" data-align="center" data-idx="${i}" id="pop-${s.id}">
    <div class="pop-hero">
      <header class="pop-hero__copy">
        <h2 class="pop-hero__title">${s.title}</h2>
        <p class="pop-hero__lede">${s.body}</p>
      </header>
      ${heroFlank('left', left)}
      <div class="pop-hero__slot" aria-hidden="true"></div>
      ${heroFlank('right', right)}
    </div>
  </section>`;
}

export function createPopulation({ onHome, onStart, onBenchmark } = {}) {

  const reduced = (() => {
    try { return window.matchMedia('(prefers-reduced-motion: reduce)').matches; }
    catch { return false; }
  })();

  const el = document.createElement('div');
  el.className = 'screen lw pop';
  el.id = 'screen-population';

  const secHtml = SECTIONS.map((s, i) => {
    if (s.layout === 'hero') return heroHtml(s, i);
    if (s.layout === 'split') return splitHtml(s, i);
    return `
    <section class="pop-sec" data-align="${s.align}" data-idx="${i}" id="pop-${s.id}">
      <div class="pop-inner">
        ${s.kicker ? `<div class="pop-kicker">${s.kicker}</div>` : ''}
        <h2 class="pop-title">${s.title}</h2>
        <div class="pop-body">${s.body}</div>
      </div>
    </section>`;
  }).join('');

  el.innerHTML = `
    <!-- is-light is pinned, not scroll-driven. The landing flips its nav
         because its sections carry their own grounds. The globe sits between
         each section's ground and its copy, so screens can change tone without
         painting over the ball. -->
    ${siteNavHtml({ current: 'population', navClass: 'is-light' })}
    <div class="pop-progress"><div class="pop-progress__bar"></div></div>
    <div class="pop-globe" data-globe aria-hidden="true">
      <div class="pop-globe__ball">
        ${/* The spin layers live inside a dedicated clip element rather than
              relying on the ball's own rounded overflow. See .pop-globe__clip
              — the ball keeps the outer shadows, which a clip would eat. */''}
        <div class="pop-globe__clip">
          <div class="pop-globe__spin pop-globe__spin--day"></div>
          <div class="pop-globe__spin pop-globe__spin--clouds"></div>
        </div>
      </div>
    </div>
    <div class="pop-sections">${secHtml}${cardBlocksHtml()}</div>
  `;

  bindSiteNav(el, { onStart, onHome });
  el.querySelectorAll('[data-act="start"]').forEach((b) =>
    b.addEventListener('click', () => onStart && onStart()));
  el.querySelectorAll('[data-act="home"]').forEach((b) =>
    b.addEventListener('click', () => onHome && onHome()));
  el.querySelectorAll('[data-act="benchmark"]').forEach((b) =>
    b.addEventListener('click', () => onBenchmark && onBenchmark()));

  // Band readout, anchored to the segment under the pointer.
  //
  // This began as a line of type below the bands, which was the wrong place:
  // pointing at the eleventh row put the feedback some 400px from where the
  // eye was, well outside the range peripheral vision reports a change in, so
  // the interaction went unnoticed unless someone said it was there. Feedback
  // has to appear where the attention already is.
  const tip = el.querySelector('[data-tip]');
  const bandArea = el.querySelector('.pop-split__us');
  if (tip && bandArea) {
    const place = (seg) => {
      const box = bandArea.getBoundingClientRect();
      const r = seg.getBoundingClientRect();
      // Label over value, the same idiom the record card uses further down the
      // screen — a tooltip in the page's own voice rather than a component
      // library's. The attribute is named because in a 51-category band the
      // row's own label is a long way left of where the pointer is.
      tip.innerHTML = `<span class="pop-tip__a">${seg.dataset.a}</span>`
        + `<span class="pop-tip__row"><span class="pop-tip__v">${seg.dataset.v}</span>`
        + `<span class="pop-tip__p">${seg.dataset.p}%</span></span>`;
      tip.classList.add('is-on');
      // Centred on the segment, then clamped so a category at either end of a
      // band does not push the card outside the column it belongs to.
      // Fractional width, not offsetWidth: the integer rounding left the last
      // category in a band a fraction of a pixel outside the column.
      const half = tip.getBoundingClientRect().width / 2;
      const x = (r.left - box.left) + r.width / 2;
      const left = Math.max(half, Math.min(x, box.width - half));
      tip.style.left = `${left}px`;
      tip.style.top = `${r.top - box.top}px`;
      // The card is clamped but the leader is not: it stays over the segment
      // it describes. Without this the line drifts with the card at either end
      // of a band and points at a neighbour — worst exactly where the segments
      // are thinnest and the reader most needs to know which one is meant.
      tip.style.setProperty('--stem', `${x - left}px`);
    };
    bandArea.addEventListener('pointerover', (e) => {
      const seg = e.target.closest('.pop-seg');
      if (seg) place(seg);
    });
    // Hidden from the section, not from each band: clearing per band fired
    // between two adjacent rows and the card flickered on every row crossed.
    bandArea.addEventListener('pointerleave', () => tip.classList.remove('is-on'));
  }

  // Deal a record. Walks the shipped sample in a shuffled order rather than
  // picking at random each press, so repeated clicks cannot hand out the same
  // person twice in a row — which reads as a broken button, not as chance.
  //
  // Delegated from the section, not bound to the button. The button now sits
  // beside the record number, which puts it INSIDE the element this handler
  // replaces by innerHTML — a direct listener would have died with the first
  // record it dealt, leaving a button that worked exactly once.
  const dealArea = el.querySelector('[data-deal]');
  const dealBody = el.querySelector('[data-deal-body]');
  if (dealArea && dealBody) {
    const rows = (M.sampleRecords || {}).rows || [];
    const ids = (M.sampleRecords || {}).ids || [];
    const order = rows.map((_, i) => i);
    for (let i = order.length - 1; i > 0; i -= 1) {
      const j = Math.floor(Math.random() * (i + 1));
      [order[i], order[j]] = [order[j], order[i]];
    }
    let at = 0;
    dealArea.addEventListener('click', (e) => {
      if (!e.target.closest('[data-deal-btn]')) return;
      at = (at + 1) % order.length;
      dealBody.innerHTML = recordHtml(rows[order[at]], ids[order[at]]);
      dealBody.classList.remove('is-dealt');
      // Reflow between removing and adding, or the class never changes value
      // and the animation does not replay on the second press.
      void dealBody.offsetWidth;
      dealBody.classList.add('is-dealt');
    });
  }

  const globeWrap = el.querySelector('[data-globe]');
  const bar = el.querySelector('.pop-progress__bar');
  const secs = [...el.querySelectorAll('.pop-sec')];

  let active = -1;
  let io = null;
  let slideIo = null;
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

  // Tracks which section is in view so the globe can re-frame to it. It used
  // to drive a dot rail on the right as well; the dots were removed, the
  // framing is the whole job now.
  function setActive(i) {
    if (i === active || i < 0) return;
    active = i;
    globeWrap.style.transform = frame(SECTIONS[i].globe);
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

    if (!reduced) {
      slideIo = new IntersectionObserver((entries) => {
        entries.forEach((e) => {
          if (!e.isIntersecting) return;
          requestAnimationFrame(() => {
            e.target.querySelectorAll('.pop-slide').forEach((n) => n.classList.add('is-on'));
          });
          slideIo.unobserve(e.target);
        });
      }, { threshold: 0.4 });
      el.querySelectorAll('.pop-slide-wrap').forEach((n) => slideIo.observe(n));
    }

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
    if (slideIo) { slideIo.disconnect(); slideIo = null; }
    if (onScroll) window.removeEventListener('scroll', onScroll);
    onScroll = null;
    active = -1;
  };

  return el;
}
