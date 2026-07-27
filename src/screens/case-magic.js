// Case page scroll narrative — reveal + count-up (kept), plus a bottom reading
// progress bar and a right-rail TOC scroll-spy. Editorial long-form layout (no
// hero parallax, no floating pill nav). Everything guarded by
// prefers-reduced-motion. Export mountCaseMagic returning { destroy() }.

import { gsap } from 'gsap';

function prefersReducedMotion() {
  return matchMedia('(prefers-reduced-motion: reduce)').matches;
}

/* ── Scroll reveal (.reveal → .in) ───────────────────────────────────────── */
function initReveal(root) {
  const els = root.querySelectorAll('.reveal');
  if (!els.length) return () => {};

  if (prefersReducedMotion()) {
    els.forEach((el) => el.classList.add('in'));
    return () => {};
  }

  // threshold 0 (fire as soon as any pixel enters), NOT a fraction: a fraction
  // can never be satisfied by an element taller than the viewport (e.g. the
  // full-report stack is ~23,000px → 0.14 of it never fits on screen, so it
  // would stay opacity:0 forever). The bottom rootMargin still delays the
  // trigger until the element is a little way into view.
  const io = new IntersectionObserver((entries) => {
    entries.forEach((e) => {
      if (e.isIntersecting) {
        e.target.classList.add('in');
        io.unobserve(e.target);
      }
    });
  }, { threshold: 0, rootMargin: '0px 0px -8% 0px' });

  els.forEach((el) => io.observe(el));

  // Scroll fallback: TOC anchor jumps (and any instant scroll) can land the
  // user PAST an element before its intersection ever fires, leaving it stuck
  // at opacity:0 — the "two blank cards" bug on Confidence. Any .reveal whose
  // box is at/above the viewport bottom gets settled in.
  const pending = new Set(els);
  let ticking = false;
  function onScroll() {
    if (ticking || !pending.size) return;
    ticking = true;
    requestAnimationFrame(() => {
      pending.forEach((el) => {
        if (!el.isConnected) { pending.delete(el); return; }
        if (el.classList.contains('in')) { pending.delete(el); return; }
        if (el.getBoundingClientRect().top < window.innerHeight * 0.96) {
          el.classList.add('in');
          io.unobserve(el);
          pending.delete(el);
        }
      });
      ticking = false;
    });
  }
  window.addEventListener('scroll', onScroll, { passive: true });
  return () => { io.disconnect(); window.removeEventListener('scroll', onScroll); };
}

/* ── Count-up ([data-count]) ─────────────────────────────────────────────── */
// Longer-tailed ease so the value decelerates hard into place — reads as an
// "arrival" rather than a linear tick.
function easeOutExpo(t) { return t === 1 ? 1 : 1 - Math.pow(2, -10 * t); }

function animateCount(el) {
  if (el.dataset.counted) return; // guard against observer + scroll double-fire
  el.dataset.counted = '1';
  const target = parseFloat(el.getAttribute('data-count'));
  if (!Number.isFinite(target)) {
    const finalTxt = el.getAttribute('data-final');
    if (finalTxt != null) el.textContent = finalTxt;
    return;
  }
  const grouped = el.getAttribute('data-format') === '1';
  const finalTxt = el.getAttribute('data-final'); // full original string (ranges/units)
  // Match the number of decimals the target shows (e.g. 1.7 → 1 decimal).
  const decimals = (String(target).split('.')[1] || '').length;
  // Longer, dramatic ease so the number "arrives" (paired with a CSS rise/blur
  // driven by .is-counting on the element).
  const dur = 2000;
  el.classList.add('is-counting');
  let start = null;

  function render(val) {
    if (grouped) return Math.floor(val).toLocaleString('en-US');
    return decimals ? val.toFixed(decimals) : String(Math.round(val));
  }

  function step(ts) {
    if (!start) start = ts;
    const p = Math.min((ts - start) / dur, 1);
    el.textContent = render(target * easeOutExpo(p));
    if (p < 1) {
      requestAnimationFrame(step);
    } else {
      // Landed: drop the rise/blur, then set the exact final string.
      el.classList.remove('is-counting');
      if (finalTxt != null) {
        // Swap to the full original string so ranges/units render correctly.
        el.textContent = finalTxt;
      } else {
        el.textContent = grouped ? target.toLocaleString('en-US') : render(target);
      }
    }
  }
  requestAnimationFrame(step);
}

// Snap a counter straight to its final value (no animation) — used as a
// fallback so a stat can never be left stuck at "0".
function settleCount(el) {
  const finalTxt = el.getAttribute('data-final');
  if (finalTxt != null) { el.textContent = finalTxt; return; }
  const target = parseFloat(el.getAttribute('data-count'));
  el.textContent = Number.isFinite(target)
    ? (el.getAttribute('data-format') === '1' ? target.toLocaleString('en-US') : String(target))
    : el.getAttribute('data-count');
}

function initCountUp(root) {
  const els = root.querySelectorAll('[data-count]');
  if (!els.length) return () => {};

  if (prefersReducedMotion()) {
    els.forEach(settleCount);
    return () => {};
  }

  // Threshold 0.35 (not 0.6) + a bottom margin so it fires reliably even when a
  // stat block is taller than a short viewport. A scroll fallback settles any
  // counter the user jumps past (anchor nav) before it ever intersected.
  const io = new IntersectionObserver((entries) => {
    entries.forEach((e) => {
      if (e.isIntersecting) { animateCount(e.target); io.unobserve(e.target); }
    });
  }, { threshold: 0.35, rootMargin: '0px 0px -8% 0px' });
  els.forEach((el) => io.observe(el));

  let ticking = false;
  function onScroll() {
    if (ticking) return;
    ticking = true;
    requestAnimationFrame(() => {
      els.forEach((el) => {
        // Fully scrolled above the viewport but never animated → snap to final.
        if (el.isConnected && el.getBoundingClientRect().bottom < 0) {
          animateCount(el);
          io.unobserve(el);
        }
      });
      ticking = false;
    });
  }
  window.addEventListener('scroll', onScroll, { passive: true });

  return () => { io.disconnect(); window.removeEventListener('scroll', onScroll); };
}

/* ── Text scrubbing — words brighten one-by-one as you scroll through them ─ */
// For each [data-scrub] block, map scroll progress (block rising from lower
// viewport → upper) onto per-word opacity, so the sentence "reads itself" as the
// user scrolls. Reduced-motion: all words shown at full opacity.
function initTextScrub(main, screen) {
  const blocks = Array.from(main.querySelectorAll('[data-scrub]'));
  if (!blocks.length) return () => {};

  const reduce = prefersReducedMotion();
  const entries = blocks.map((el) => ({ el, words: Array.from(el.querySelectorAll('.cd-scrub-word')) }));

  if (reduce) {
    entries.forEach(({ words }) => words.forEach((w) => { w.style.opacity = '1'; }));
    return () => {};
  }

  let ticking = false;
  const DIM = 0.18; // resting opacity of an un-read word

  function compute() {
    const vh = window.innerHeight;
    entries.forEach(({ el, words }) => {
      const r = el.getBoundingClientRect();
      // progress 0→1 over a wide window (block top travels from 92%→22% of the
      // viewport) so the words light one-by-one over real scroll distance rather
      // than all at once.
      const startY = vh * 0.92;
      const endY = vh * 0.22;
      const p = Math.min(1, Math.max(0, (startY - r.top) / (startY - endY)));
      const n = words.length;
      words.forEach((w, i) => {
        // each word lights over its own slice of the progress, with a little overlap
        const ws = i / n;
        const we = (i + 1.4) / n;
        const wp = Math.min(1, Math.max(0, (p - ws) / (we - ws)));
        w.style.opacity = (DIM + (1 - DIM) * wp).toFixed(3);
      });
    });
  }

  function onScroll() {
    if (ticking || !screen.classList.contains('active')) return;
    ticking = true;
    requestAnimationFrame(() => { compute(); ticking = false; });
  }

  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll, { passive: true });
  requestAnimationFrame(() => requestAnimationFrame(compute));
  return () => {
    window.removeEventListener('scroll', onScroll);
    window.removeEventListener('resize', onScroll);
  };
}

/* ── Bottom reading progress bar ─────────────────────────────────────────── */
// % = how far the article region (hero bottom → document bottom) is scrolled.
// The bar shows once the user is past the hero and hides again at the top.
function initReadingProgress(main, screen) {
  const bar = main.querySelector('.cd-progress');
  const fill = main.querySelector('.cd-progress__fill');
  const pct = main.querySelector('.cd-progress__pct');
  const hero = main.querySelector('.cd-hero');
  if (!bar || !fill || !pct) return () => {};

  const reduce = prefersReducedMotion();
  let ticking = false;

  function scrollY() { return window.scrollY || document.documentElement.scrollTop || 0; }

  function compute() {
    // Article region begins at the hero's bottom edge.
    const heroBottom = hero ? hero.offsetTop + hero.offsetHeight : 0;
    const doc = document.documentElement;
    const docH = Math.max(doc.scrollHeight, document.body.scrollHeight);
    const vh = window.innerHeight;
    const y = scrollY();
    const startAt = Math.max(0, heroBottom - vh * 0.35);
    const total = Math.max(1, docH - vh - startAt);
    const p = Math.min(1, Math.max(0, (y - startAt) / total));
    const pctVal = Math.round(p * 100);
    fill.style.width = `${pctVal}%`;
    pct.textContent = `${pctVal}%`;
    // Show once we're a little past the hero; hide back near the very top.
    bar.classList.toggle('is-visible', y > heroBottom * 0.5 && y > 80);
  }

  function onScroll() {
    if (ticking || !screen.classList.contains('active')) return;
    ticking = true;
    if (reduce) { compute(); ticking = false; return; }
    requestAnimationFrame(() => { compute(); ticking = false; });
  }

  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll, { passive: true });
  compute();
  return () => {
    window.removeEventListener('scroll', onScroll);
    window.removeEventListener('resize', onScroll);
  };
}

/* ── Right-rail TOC scroll-spy + smooth scroll ───────────────────────────── */
function initTocSpy(main, screen) {
  const toc = main.querySelector('.cd-toc');
  if (!toc) return () => {};
  const rows = Array.from(toc.querySelectorAll('.cd-toc__row'));
  // Chapters carry data-chapter on light .cd-chapter sections AND on full-bleed
  // dark .cd-band sections; match both so scroll-spy tracks the whole flow.
  const chapters = Array.from(main.querySelectorAll('[data-chapter]'));
  if (!rows.length || !chapters.length) return () => {};

  const rowById = new Map(rows.map((r) => [r.getAttribute('data-toc'), r]));

  function setActive(id) {
    rows.forEach((r) => r.classList.toggle('is-active', r.getAttribute('data-toc') === id));
  }

  // Track which chapters are currently near the top of the viewport; the
  // topmost visible one is the active row.
  const visible = new Set();
  const io = new IntersectionObserver((entries) => {
    entries.forEach((e) => {
      const id = e.target.getAttribute('data-chapter');
      if (e.isIntersecting) visible.add(id); else visible.delete(id);
    });
    // Pick the first chapter (DOM order) that's currently intersecting.
    const active = chapters.find((c) => visible.has(c.getAttribute('data-chapter')));
    if (active) setActive(active.getAttribute('data-chapter'));
  }, { threshold: 0, rootMargin: '-12% 0px -70% 0px' });
  chapters.forEach((c) => io.observe(c));

  // Archive sub-spy: the Full-report chapter nests numbered section rows
  // (data-toc-sub="cd-sec-N" ↔ anchor ids on each .cd-report-section h2).
  // Same topmost-visible rule, scoped to the archive's own anchors.
  const subRows = Array.from(toc.querySelectorAll('[data-toc-sub]'));
  const subAnchors = subRows
    .map((rw) => main.querySelector(`#${rw.getAttribute('data-toc-sub')}`))
    .filter(Boolean);
  let subIO = null;
  if (subRows.length && subAnchors.length) {
    const subVisible = new Set();
    // Sections are long — spy on the SECTION (h2's parent), not the h2 line,
    // so the active sub-row tracks the section you're reading, not just its
    // heading's brief pass through the trigger band.
    const secOf = (h) => h.closest('.cd-report-section') || h;
    const secs = subAnchors.map(secOf);
    const idOfSec = new Map(secs.map((s, i) => [s, subAnchors[i].id]));
    subIO = new IntersectionObserver((entries) => {
      entries.forEach((e) => {
        if (e.isIntersecting) subVisible.add(e.target); else subVisible.delete(e.target);
      });
      const activeSec = secs.find((s) => subVisible.has(s));
      subRows.forEach((rw) => rw.classList.toggle(
        'is-active',
        !!activeSec && rw.getAttribute('data-toc-sub') === idOfSec.get(activeSec),
      ));
    }, { threshold: 0, rootMargin: '-12% 0px -70% 0px' });
    secs.forEach((s) => subIO.observe(s));
  }

  // Smooth-scroll on TOC click (auto under reduced-motion).
  const onClick = (ev) => {
    const a = ev.target.closest('a[href^="#"]');
    if (!a || !toc.contains(a)) return;
    const id = a.getAttribute('href').slice(1);
    const t = document.getElementById(id);
    if (t) {
      ev.preventDefault();
      t.scrollIntoView({ behavior: prefersReducedMotion() ? 'auto' : 'smooth', block: 'start' });
      setActive(id);
    }
  };
  toc.addEventListener('click', onClick);

  return () => {
    io.disconnect();
    if (subIO) subIO.disconnect();
    toc.removeEventListener('click', onClick);
  };
}

/* ── Report timeline — one gold line threading chapters 01→07 ────────────── */
// Renders a single absolute overlay in .cd-main (already in the DOM). We MEASURE
// the first chapter number and chapter 07's number (ch-reco) to position/size
// the line, grow it on scroll, and light each number as the grow tip passes it.
// Chapters 08/09 + hero/glance/closing are deliberately excluded (analytical arc).
function initReportTimeline(main, screen) {
  const tl = main.querySelector('[data-report-timeline]');
  const grow = main.querySelector('[data-tl-grow]');
  if (!tl || !grow) return () => {};

  // Threaded span = chapter 01 → chapter 07 (ch-reco). Collect their numbers in
  // document order; each .cd-chapter__num lives at the left of a chapter head.
  const THREAD_IDS = ['ch-question', 'ch-method', 'ch-evidence', 'ch-scenario', 'ch-report'];
  const nodes = THREAD_IDS
    .map((id) => {
      const sec = main.querySelector(`[data-chapter="${id}"]`);
      const num = sec && sec.querySelector('.cd-chapter__num');
      const head = sec && (sec.querySelector('.cd-chapter__head') || sec);
      return num ? { sec, num, head } : null;
    })
    .filter(Boolean);
  if (nodes.length < 2) return () => {};

  const first = nodes[0];
  const last = nodes[nodes.length - 1];
  const reduce = prefersReducedMotion();

  let spanTop = 0;   // grow origin: center-Y of first num (rel. to main)
  let spanH = 1;     // distance to center-Y of last num
  const centersY = []; // center-Y of each num (rel. to main) for light-up

  // The full-bleed dark bands are re-centered on the viewport by a CSS var set
  // here (measured, so it's correct at any width / token value): the distance
  // from the viewport left edge to a chapter's content-left. CSS then pulls the
  // 100vw band back by exactly that. Runs even when the timeline is hidden.
  function measureBandOffset() {
    const ch = main.querySelector('.cd-chapter--dark');
    if (!ch) return;
    // Chapter content-left in viewport coords (chapters have no h-padding, so the
    // box left IS the content left). This is the offset to pull the band back by.
    const x = Math.max(0, Math.round(ch.getBoundingClientRect().left));
    main.style.setProperty('--cd-band-x', `${x}px`);
  }

  // Viewport x of a chapter number's VISUAL centreline. For a two-digit number
  // (01, 02…) that's the gap BETWEEN the digits — measured as the midpoint of
  // the first digit's right edge and the second digit's left edge — so the bar
  // threads the "0 2" gap, not the box's geometric centre (which for a serif
  // pair sits off the gap). Single digit / no digit spans → box centre.
  function numMidViewportX(numEl) {
    const digits = numEl.querySelectorAll('.cd-chapter__num-d');
    if (digits.length >= 2) {
      const a = digits[0].getBoundingClientRect();
      const b = digits[1].getBoundingClientRect();
      return (a.right + b.left) / 2;
    }
    const r = numEl.getBoundingClientRect();
    return r.left + r.width / 2;
  }

  function measure() {
    measureBandOffset();
    // getComputedStyle guards the hidden (<760px) state — skip work if hidden.
    if (getComputedStyle(tl).display === 'none') return false;
    const mRect = main.getBoundingClientRect();
    const fr = first.num.getBoundingClientRect();
    const lr = last.num.getBoundingClientRect();
    // Center-Y of first/last number, relative to main's top (page-independent).
    const topY = (fr.top - mRect.top) + fr.height / 2;
    const botY = (lr.top - mRect.top) + lr.height / 2;
    spanTop = topY;
    spanH = Math.max(1, botY - topY);
    // Left: thread the bar through the number's VISUAL centreline (the inter-digit
    // gap for a two-digit number), minus half the 3px bar width.
    const leftX = (numMidViewportX(first.num) - mRect.left) - 1.5;
    tl.style.top = `${topY}px`;
    tl.style.height = `${spanH}px`;
    tl.style.left = `${Math.max(0, leftX)}px`;
    // Cache each number's center-Y for the light-up comparison.
    centersY.length = 0;
    nodes.forEach((n) => {
      const r = n.num.getBoundingClientRect();
      centersY.push((r.top - mRect.top) + r.height / 2);
    });
    return true;
  }

  function scrollY() { return window.scrollY || document.documentElement.scrollTop || 0; }

  // Index of the climax chapter (05 Three Futures) within `nodes`, so the guide
  // line can swell as the story reaches its peak.
  const climaxIdx = THREAD_IDS.indexOf('ch-scenario');

  function update() {
    // Progress: fill to ~viewport-center as the user scrolls through the span.
    // p = (scrollY + vh*0.5 − spanTop) / spanH, clamped 0..1. spanTop/centersY
    // are measured relative to main, so add main.offsetTop to compare to scrollY.
    const vh = window.innerHeight;
    const originPage = spanTop + main.offsetTop;
    const p = Math.min(1, Math.max(0, (scrollY() + vh * 0.5 - originPage) / spanH));
    grow.style.transform = `scaleY(${p})`;
    // Light up each number the grow tip has reached (tip page-Y = origin + p*spanH).
    const tipY = spanTop + p * spanH; // rel. to main
    nodes.forEach((n, i) => {
      n.sec.classList.toggle('is-reached', centersY[i] <= tipY + 1);
    });
    // Climax: when the grow tip is inside the 05 chapter's vertical span, mark the
    // timeline so the gold line intensifies (the guide "swells" at the peak).
    if (climaxIdx >= 0) {
      const sec = nodes[climaxIdx].sec;
      const sr = sec.getBoundingClientRect();
      const mTop = main.getBoundingClientRect().top;
      const secTop = sr.top - mTop;
      const secBot = secTop + sr.height;
      tl.classList.toggle('is-climax', tipY >= secTop && tipY <= secBot);
    }
  }

  // Reduced motion: show fully grown + all reached immediately, no scroll anim.
  function settleReduced() {
    if (!measure()) return;
    grow.style.transform = 'scaleY(1)';
    nodes.forEach((n) => n.sec.classList.add('is-reached'));
  }

  let ticking = false;
  function onScroll() {
    if (ticking || !screen.classList.contains('active')) return;
    ticking = true;
    requestAnimationFrame(() => { update(); ticking = false; });
  }

  function relayout() {
    if (reduce) { settleReduced(); return; }
    if (measure()) update();
  }

  if (reduce) {
    // Measure after layout settles, then freeze fully grown.
    requestAnimationFrame(() => requestAnimationFrame(settleReduced));
    setTimeout(settleReduced, 400);
    window.addEventListener('resize', relayout, { passive: true });
    return () => window.removeEventListener('resize', relayout);
  }

  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', relayout, { passive: true });
  // Measure after layout/paint settles (rAF x2 + a short timeout); re-measure
  // once web fonts load, since the big serif numbers change height/metrics.
  requestAnimationFrame(() => requestAnimationFrame(relayout));
  setTimeout(relayout, 400);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(relayout).catch(() => {});

  // The timeline's left is measured from the CENTER of the big serif chapter
  // number, so anything that changes that number's box width leaves the line
  // stale. The nastiest case is a WEB-FONT SWAP: on a cold load the serif "02"
  // first lays out in a fallback face, then reflows narrower/wider when Source
  // Serif 4 arrives — but the number sits in a fixed-width gutter, so .cd-main's
  // overall box may NOT change, and a ResizeObserver on main never fires. This
  // was the Mac/Retina "line floats left of the number" bug: fonts.ready had
  // already resolved (page switched in, not first load) so its one-shot
  // re-measure missed the reflow.
  //
  // Fix: observe the actual measured elements — the first chapter number (its
  // width IS the timeline's x anchor) AND .cd-main (catches grid/media reflow).
  // Any box change on either → re-measure. Belt-and-suspenders with a few late
  // timeouts so a slow font on a switched-in page still lands correctly.
  let ro = null;
  if (typeof ResizeObserver !== 'undefined') {
    let roQueued = false;
    ro = new ResizeObserver(() => {
      if (roQueued) return;
      roQueued = true;
      requestAnimationFrame(() => { roQueued = false; relayout(); });
    });
    ro.observe(main);
    if (first && first.num) ro.observe(first.num);
  }
  // Late fallbacks: a serif web font can arrive well after fonts.ready resolved
  // on a page that was switched in (font already cached ≠ this DOM measured).
  const lateTimers = [700, 1200, 2000].map((ms) => setTimeout(relayout, ms));

  return () => {
    window.removeEventListener('scroll', onScroll);
    window.removeEventListener('resize', relayout);
    if (ro) ro.disconnect();
    lateTimers.forEach(clearTimeout);
  };
}

/* ── Hero container-scroll (the tilting "world model" screen) ────────────── */
// As the user scrolls through the tall hero, the KG "screen" rotates from tilted
// (rotateX 20°) up to flat (0°) and settles to scale 1 — a container-scroll /
// device-mockup reveal. Progress p = how far the hero has scrolled past the top,
// 0..1. We only write CSS custom props + a transform (transform/opacity only →
// GPU, no layout). Under reduced-motion we snap to the upright resting state.
function initHeroScroll(main, screen) {
  const hero = main.querySelector('.cd-hero');
  const scr = main.querySelector('[data-hero-screen]');
  if (!hero || !scr) return () => {};

  const reduce = prefersReducedMotion();
  if (reduce) {
    scr.style.setProperty('--tiltX', '0deg');
    scr.style.setProperty('--scale', '1');
    return () => {};
  }

  const lerp = (a, b, t) => a + (b - a) * t;
  const easeOut = (t) => 1 - Math.pow(1 - t, 3); // cubic ease-out
  let ticking = false;

  function compute() {
    const rect = hero.getBoundingClientRect();
    const vh = window.innerHeight;
    // Runway = hero height minus one viewport (the sticky inner holds a screen).
    const runway = Math.max(1, rect.height - vh);
    // p: 0 when hero top at viewport top, 1 when we've scrolled the full runway.
    const p = Math.min(1, Math.max(0, -rect.top / runway));
    const e = easeOut(p);
    // Tilt 28°→0°, scale 1.06→1, small lift so it "rises" into place.
    scr.style.setProperty('--tiltX', `${lerp(28, 0, e).toFixed(2)}deg`);
    scr.style.setProperty('--scale', lerp(1.06, 1, e).toFixed(3));
    scr.style.setProperty('--ty', `${lerp(0, -28, e).toFixed(1)}px`);
  }

  function onScroll() {
    if (ticking || !screen.classList.contains('active')) return;
    ticking = true;
    requestAnimationFrame(() => { compute(); ticking = false; });
  }

  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll, { passive: true });
  compute();
  return () => {
    window.removeEventListener('scroll', onScroll);
    window.removeEventListener('resize', onScroll);
  };
}

/* ── Method panel "power-on" (GSAP) ──────────────────────────────────────── */
// Each instrument panel BOOTS when its card scrolls in: strokes draw, blocks
// and nodes pop, micro-copy types up — the instrument assembles in front of
// the reader (same vocabulary as the growing hero graph / the 05 chart draw).
// One-shot per card; cards already on screen at init are left assembled.
// Element selection is generic over the generated SVG, so the six panels (and
// any future ones) need no per-panel choreography code.
function initMethodBoot(main, screen) {
  const cards = Array.from(main.querySelectorAll('.cd-mcard'));
  if (!cards.length || prefersReducedMotion()) return () => {};

  const timelines = [];

  function boot(card) {
    const svg = card.querySelector('.cd-mcard__viz svg');
    if (!svg) return;
    const texts = svg.querySelectorAll('text');
    const pulses = svg.querySelectorAll('.apulse');
    const dashesFlow = svg.querySelectorAll('.adash');
    const circles = Array.from(svg.querySelectorAll('circle'))
      .filter((c) => !c.classList.contains('apulse'));
    // Pop only the motif rects — the full-bleed chrome/backdrop rect stays put.
    const rects = Array.from(svg.querySelectorAll('rect'))
      .filter((r) => (parseFloat(r.getAttribute('width')) || 0) < 600);
    // Stroke-draw solid strokes; already-dashed strokes (reference lines) and
    // the flowing .adash connectors just fade — drawing them would fight their
    // dash patterns.
    const drawable = [];
    const dashedAttr = [];
    svg.querySelectorAll('path, line, polyline').forEach((el) => {
      if (el.classList.contains('adash')) return;
      if (!el.getAttribute('stroke')) return;
      if (el.hasAttribute('stroke-dasharray')) { dashedAttr.push(el); return; }
      drawable.push(el);
    });

    const tl = gsap.timeline({ defaults: { ease: 'power2.out' } });
    drawable.forEach((el, i) => {
      let len = 0;
      try { len = el.getTotalLength(); } catch (e) { return; }
      if (!len || !Number.isFinite(len)) return;
      tl.fromTo(el,
        { strokeDasharray: len, strokeDashoffset: len },
        {
          strokeDashoffset: 0,
          duration: Math.min(0.85, 0.22 + len / 1100),
          clearProps: 'strokeDasharray,strokeDashoffset',
        },
        0.05 + Math.min(i * 0.018, 0.55));
    });
    if (rects.length) tl.from(rects, { autoAlpha: 0, scale: 0.72, transformOrigin: '50% 50%', duration: 0.5, stagger: 0.05 }, 0.18);
    if (circles.length) tl.from(circles, { autoAlpha: 0, scale: 0, transformOrigin: '50% 50%', duration: 0.45, stagger: 0.012 }, 0.32);
    if (dashedAttr.length) tl.from(dashedAttr, { autoAlpha: 0, duration: 0.45 }, 0.5);
    if (dashesFlow.length) tl.from(dashesFlow, { autoAlpha: 0, duration: 0.5 }, 0.78);
    if (pulses.length) tl.from(pulses, { autoAlpha: 0, duration: 0.4 }, 0.85);
    if (texts.length) tl.from(texts, { autoAlpha: 0, y: 8, duration: 0.4, stagger: 0.035 }, 0.6);
    timelines.push(tl);
  }

  const booted = new WeakSet();
  const io = new IntersectionObserver((entries) => {
    entries.forEach((e) => {
      if (!e.isIntersecting || booted.has(e.target)) return;
      booted.add(e.target);
      boot(e.target);
      io.unobserve(e.target);
    });
  }, { threshold: 0.4 });

  // Arm AFTER layout + the page's own scrollTo(0,0) settle (cards measured
  // post-layout): cards already in view boot instantly-invisible = stay
  // assembled; below-fold cards animate when reached.
  requestAnimationFrame(() => requestAnimationFrame(() => {
    cards.forEach((c) => {
      const r = c.getBoundingClientRect();
      if (r.top < window.innerHeight * 0.92 && r.bottom > 0) { booted.add(c); return; }
      io.observe(c);
    });
  }));

  return () => {
    io.disconnect();
    timelines.forEach((t) => { try { t.kill(); } catch { /* noop */ } });
  };
}

/* ── 02 Method stepper ───────────────────────────────────────────────────── */
// Vanilla-JS rewrite of the React-Bits Stepper: click a dot (or Back/Next) to
// move between the 5 modelling stages, one panel shown at a time. Updates dot
// states (active / complete), fills the connector line up to the current step,
// slides the active panel in, and toggles the nav buttons. Markup renders step 1
// active on its own, so if this never runs the section is still readable.
function initMethodStepper(main) {
  const stepper = main.querySelector('[data-method-stepper]');
  if (!stepper) return () => {};
  const total = parseInt(stepper.getAttribute('data-total'), 10) || 0;
  const dots = Array.from(stepper.querySelectorAll('[data-step-dot]'));
  const panels = Array.from(stepper.querySelectorAll('[data-step-panel]'));
  const conns = Array.from(stepper.querySelectorAll('[data-conn]'));
  const backBtn = stepper.querySelector('[data-step-back]');
  const nextBtn = stepper.querySelector('[data-step-next]');
  const currentOut = stepper.querySelector('[data-step-current]');
  if (!total || !dots.length) return () => {};

  let current = 0; // 0-based index of the shown step

  function render() {
    dots.forEach((dot, i) => {
      dot.classList.toggle('is-active', i === current);
      dot.classList.toggle('is-complete', i < current);
    });
    // A connector [data-conn="i"] sits BEFORE dot i; fill it once we've passed i.
    conns.forEach((conn) => {
      const i = parseInt(conn.getAttribute('data-conn'), 10);
      conn.classList.toggle('is-filled', i <= current);
    });
    panels.forEach((panel, i) => {
      const on = i === current;
      panel.hidden = !on;
      panel.classList.toggle('is-active', on);
    });
    if (backBtn) backBtn.disabled = current === 0;
    if (nextBtn) nextBtn.textContent = current === total - 1 ? 'Restart' : 'Next';
    if (currentOut) currentOut.textContent = String(current + 1);
  }

  function go(next) {
    current = ((next % total) + total) % total; // wrap (Restart → 0)
    render();
  }

  const onBack = () => { if (current > 0) go(current - 1); };
  const onNext = () => go(current + 1); // wraps from last → first (Restart)
  const dotHandlers = dots.map((dot, i) => {
    const h = () => go(i);
    dot.addEventListener('click', h);
    return h;
  });
  if (backBtn) backBtn.addEventListener('click', onBack);
  if (nextBtn) nextBtn.addEventListener('click', onNext);

  render();

  return () => {
    if (backBtn) backBtn.removeEventListener('click', onBack);
    if (nextBtn) nextBtn.removeEventListener('click', onNext);
    dots.forEach((dot, i) => dot.removeEventListener('click', dotHandlers[i]));
  };
}

/* ── Rail-over-dark legibility ───────────────────────────────────────────── */
// The sticky rail has no frosted panel; instead we toggle .is-on-dark on it when
// a full-bleed dark chapter is scrolled behind it, so CSS can lift the TOC text
// colour. "Behind it" = the rail's sticky anchor line (top:96px + a little)
// falls inside a dark chapter's box. Colour-only, so it's safe & cheap.
function initRailOnDark(main, screen) {
  const rail = main.querySelector('.cd-rail');
  const darks = Array.from(main.querySelectorAll('.cd-chapter--dark'));
  const rows = Array.from(main.querySelectorAll('.cd-toc__row, .cd-toc__subrow'));
  // Label + Highlights sit at the rail top and read the rail-level band.
  const railGroup = [main.querySelector('.cd-toc__label'), main.querySelector('.cd-highlights')].filter(Boolean);
  if (!rail) return () => {};

  let ticking = false;

  // Is screen-Y `y` currently over a dark full-bleed band?
  function overDark(y) {
    return darks.some((d) => {
      const r = d.getBoundingClientRect();
      return r.top <= y && r.bottom >= y;
    });
  }

  function midOverDark(el) {
    const r = el.getBoundingClientRect();
    return overDark(r.top + r.height / 2);
  }

  function compute() {
    // PER-ROW check: each TOC row is coloured by the band painting behind IT
    // specifically — so at a dark→light seam the rows above stay light-on-dark
    // while the ones below flip to dark-on-light. (The old whole-rail toggle
    // mis-coloured rows that had already crossed the seam.)
    rows.forEach((el) => el.classList.toggle('is-on-dark', midOverDark(el)));
    railGroup.forEach((el) => el.classList.toggle('is-on-dark', midOverDark(el)));
  }

  function onScroll() {
    if (ticking || !screen.classList.contains('active')) return;
    ticking = true;
    requestAnimationFrame(() => { compute(); ticking = false; });
  }

  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll, { passive: true });
  compute();
  return () => {
    window.removeEventListener('scroll', onScroll);
    window.removeEventListener('resize', onScroll);
  };
}

/* ── Orchestrator ────────────────────────────────────────────────────────── */
/* ── Full report archive polish (Tier-1 data bars + Tier-2 lede) ─────────── */
// Turns the long-form report from a grey text scroll into a designed document,
// using ONLY structure the report already emits. Two passes, both scoped to
// #ch-report so no other chapter is touched.
// Build the ECharts option for a data-viz line/bar figure in the archive's
// editorial gold language: lead series = bold gold line with an end-value
// label; context series = thin grey. Bars = gold, horizontal, value labels at
// the tail. Frameless, mono axis labels, faint gridlines — matches the tables.
function _dvChartOption(echarts, spec, reduce) {
  const GOLD = '#2a5bd7';
  const INK = '#7a8494';
  const GRID = 'rgba(28,37,48,0.10)';
  const GREY = '#9aa0a8';
  const base = {
    backgroundColor: 'transparent',
    animation: !reduce,
    animationDuration: reduce ? 0 : 900,
    animationEasing: 'cubicOut',
    textStyle: { fontFamily: 'Inter, system-ui, sans-serif' },
    tooltip: {
      trigger: spec.type === 'bar' ? 'item' : 'axis',
      backgroundColor: 'rgba(255,255,255,0.96)',
      borderColor: 'rgba(42,91,215,0.35)',
      borderWidth: 1,
      textStyle: { color: '#1c2530', fontSize: 12 },
      extraCssText: 'box-shadow:0 8px 24px rgba(20,30,45,.12);border-radius:8px;',
    },
  };

  if (spec.type === 'bar') {
    const bars = (spec.bars || []).filter((b) => Number.isFinite(b.value));
    const cats = bars.map((b) => b.label);
    const vals = bars.map((b) => b.value);
    const disp = bars.map((b) => (b.display != null ? b.display : String(b.value)));
    return {
      ...base,
      grid: { left: 4, right: 56, top: 6, bottom: 4, containLabel: true },
      xAxis: { type: 'value', show: false },
      yAxis: {
        type: 'category', data: cats, inverse: true,
        axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: '#14202e', fontSize: 12, fontWeight: 600 },
      },
      series: [{
        type: 'bar', data: vals, barWidth: '52%',
        itemStyle: { color: GOLD, opacity: 0.85, borderRadius: [0, 2, 2, 0] },
        emphasis: { itemStyle: { color: GOLD, opacity: 1 } },
        label: {
          show: true, position: 'right',
          formatter: (p) => disp[p.dataIndex],
          fontFamily: 'JetBrains Mono, monospace', fontSize: 11, color: '#2a5bd7',
        },
      }],
    };
  }

  if (spec.type === 'pie') {
    // Donut composition chart. Slices are real shares (see CASE_DATAVIZ). Gold
    // ramp for the palette so it reads as part of the archive's editorial voice,
    // lead slice (first, or the one flagged) in the boldest gold. `display`
    // overrides the tooltip/label text (keeps the source range string intact).
    const slices = (spec.slices || []).filter((s) => Number.isFinite(s.value));
    // Warmest → faintest gold ramp; enough steps for up to 6 slices.
    const RAMP = ['#2a5bd7', '#5b83e3', '#8fb0ef', '#9aa0a8', '#b9cdf6', '#3f6fd8'];
    const data = slices.map((s, i) => ({
      name: s.label,
      value: s.value,
      itemStyle: { color: RAMP[i % RAMP.length] },
      _disp: s.display != null ? s.display : `${s.value}%`,
    }));
    // Side figures sit in a narrow (~300px) column, so a donut-left + legend-
    // right split reads cramped and off-centre. Stack instead: the ring centred
    // in the upper area, a horizontal wrapped legend pinned to the bottom.
    const side = spec.place !== 'full-after';
    return {
      ...base,
      tooltip: {
        ...base.tooltip, trigger: 'item',
        formatter: (p) => `${p.name}<br/><b>${p.data._disp}</b> · ${p.percent}%`,
      },
      legend: side
        ? {
          orient: 'horizontal', bottom: 0, left: 'center',
          textStyle: { color: INK, fontSize: 10.5, fontFamily: 'Inter, system-ui, sans-serif' },
          itemWidth: 11, itemHeight: 11, itemGap: 10,
        }
        : {
          orient: 'vertical', right: '4%', top: 'middle',
          textStyle: { color: INK, fontSize: 12, fontFamily: 'Inter, system-ui, sans-serif' },
          itemWidth: 12, itemHeight: 12, itemGap: 10,
        },
      series: [{
        type: 'pie',
        radius: side ? ['42%', '64%'] : ['46%', '72%'],
        // Side: centred horizontally, lifted above the bottom legend. Full: ring
        // on the left half, vertical legend on the right.
        center: side ? ['50%', '42%'] : ['30%', '50%'],
        avoidLabelOverlap: true, data,
        label: { show: false },
        labelLine: { show: false },
        itemStyle: { borderColor: '#ffffff', borderWidth: 2 },
        emphasis: { scale: true, scaleSize: 4, itemStyle: { shadowBlur: 10, shadowColor: 'rgba(20,30,45,.18)' } },
      }],
    };
  }

  // line
  const xs = spec.x || [];
  const series = (spec.series || []).filter((s) => Array.isArray(s.values) && s.values.length);
  return {
    ...base,
    grid: { left: 6, right: 40, top: 12, bottom: 22, containLabel: true },
    legend: series.length > 1 ? {
      data: series.map((s) => s.name), right: 0, top: 0,
      textStyle: { color: INK, fontSize: 10, fontFamily: 'JetBrains Mono, monospace' },
      itemWidth: 14, itemHeight: 8,
    } : undefined,
    xAxis: {
      type: 'category', data: xs, boundaryGap: false,
      axisLine: { lineStyle: { color: GRID } }, axisTick: { show: false },
      axisLabel: { color: INK, fontSize: 10, fontFamily: 'JetBrains Mono, monospace' },
    },
    yAxis: {
      type: 'value', scale: true,
      splitLine: { lineStyle: { color: GRID } },
      axisLabel: { color: INK, fontSize: 10 },
      axisLine: { show: false }, axisTick: { show: false },
    },
    series: series.map((s) => {
      const lead = !!s.lead;
      return {
        name: s.name, type: 'line', data: s.values, smooth: 0.35,
        showSymbol: false,
        lineStyle: { color: lead ? GOLD : GREY, width: lead ? 2.8 : 1.6 },
        z: lead ? 3 : 1,
        emphasis: { focus: 'series' },
        endLabel: {
          show: true,
          formatter: () => (s.endLabel != null ? s.endLabel : String(s.values[s.values.length - 1])),
          color: lead ? '#14202e' : INK,
          fontFamily: lead ? 'Georgia, serif' : 'JetBrains Mono, monospace',
          fontWeight: lead ? 700 : 400,
          fontSize: lead ? 14 : 10,
        },
      };
    }),
  };
}

// Wrap the first sentence of a paragraph in <strong class="cd-lede-sentence">
// (the MGI bold "lede"). Preserves inline markup by moving whole child nodes
// into the wrapper and splitting only the text node that straddles the sentence
// boundary. No-ops (returns false) when there's no clean boundary, when the
// lede would be the whole paragraph, or when it's already applied.
function boldFirstSentence(p) {
  if (!p || p.querySelector('.cd-lede-sentence')) return false;
  const full = p.textContent || '';
  const m = full.match(/^\s*[\s\S]*?[.!?](?=\s)/);
  if (!m) return false;
  const sentence = m[0];
  const len = sentence.length;
  if (sentence.trim().length < 30) return false;   // likely an abbreviation fragment
  if (len > 240) return false;                      // too long to read as a lede
  if (full.length - len < 30) return false;         // basically the whole paragraph
  const strong = document.createElement('strong');
  strong.className = 'cd-lede-sentence';
  let consumed = 0;
  while (p.firstChild) {
    const node = p.firstChild;
    const nodeLen = (node.textContent || '').length;
    if (consumed + nodeLen <= len) {
      strong.appendChild(node);                     // whole node fits in the lede
      consumed += nodeLen;
    } else {
      if (node.nodeType === 3) {                    // split the straddling text node
        const take = len - consumed;
        strong.appendChild(document.createTextNode(node.nodeValue.slice(0, take)));
        node.nodeValue = node.nodeValue.slice(take);
      } else {
        strong.appendChild(node);                   // rare: move a straddling element whole
      }
      break;
    }
  }
  p.insertBefore(strong, p.firstChild);
  return true;
}

function initReportArchive(main) {
  const report = main.querySelector('#ch-report');
  if (!report) return () => {};
  const reduce = prefersReducedMotion();
  // ECharts instances mounted asynchronously (line/bar data-viz charts); tracked
  // so the returned cleanup can dispose them and drop the resize listener.
  const chartInstances = [];
  let resizeHandler = null;
  let disposed = false;

  const isDoc = main.classList.contains('cd-doc');

  // ── Section opener: first paragraph becomes a stand-first lede + drop cap ──
  report.querySelectorAll('.cd-report-section__body').forEach((body) => {
    // First direct-child <p> with real prose (skip empty / chart wrappers).
    const p = [...body.children].find(
      (el) => el.tagName === 'P' && (el.textContent || '').trim().length > 40,
    );
    if (!p) return;
    p.classList.add('cd-lede-para');
    // Drop cap only when the paragraph actually starts with a letter (::first-
    // letter would land on a digit/quote otherwise, which reads as a typo).
    // Not in the doc (MGI) archive — the bold lede sentence carries the opener.
    if (!isDoc && /^[A-Za-z]/.test((p.textContent || '').trimStart())) {
      p.classList.add('cd-dropcap');
    }
  });

  // ── MGI skim-layer: bold the opening sentence of every few paragraphs (the
  // section opener, then a cadence) — enough that a reader scanning the page
  // always finds a key point, but not so much that the page turns into a sea of
  // bold. One bold lede roughly every third substantial paragraph. Doc only. ──
  if (isDoc) {
    report.querySelectorAll('.cd-report-section__body').forEach((body) => {
      const paras = [...body.children].filter(
        (el) => el.tagName === 'P' && (el.textContent || '').trim().length >= 90,
      );
      paras.forEach((p, i) => { if (i % 3 === 0) boldFirstSentence(p); });
    });
  }

  // ── First section only: hand-authored KPI headline band ────────────────────
  // Report tables are too heterogeneous to auto-extract a clean "key metric"
  // set, so the KPI band is hand-curated per case and injected once, above the
  // opening section's body. Data lives on #ch-report[data-kpi] as JSON:
  //   [{ v: "+8–12", l: "New licensed issuers", s: "Months 1–12" }, ...]
  // Absent attribute → no band (every other case keeps the plain opener).
  const firstBody = report.querySelector('.cd-report-section .cd-report-section__body');
  const kpiRaw = report.getAttribute('data-kpi');
  if (firstBody && kpiRaw && !report.querySelector('.cd-report-kpi')) {
    let kpis = null;
    try { kpis = JSON.parse(decodeURIComponent(kpiRaw)); } catch { kpis = null; }
    if (Array.isArray(kpis) && kpis.length) {
      const band = document.createElement('div');
      band.className = 'cd-report-kpi';
      band.innerHTML = kpis.slice(0, 3).map((k) => (
        `<div class="cd-report-kpi__item">`
        + `<div class="cd-report-kpi__v">${k.v ?? ''}</div>`
        + `<div class="cd-report-kpi__l">${k.l ?? ''}</div>`
        + (k.s ? `<div class="cd-report-kpi__s">${k.s}</div>` : '')
        + `</div>`
      )).join('');
      // After the lede paragraph if present, else at the top of the body.
      const lede = firstBody.querySelector('p.cd-lede-para');
      if (lede && lede.nextSibling) firstBody.insertBefore(band, lede.nextSibling);
      else firstBody.insertBefore(band, firstBody.firstChild);
    }
  }

  // ── Editorial data-viz figures — hand-curated real-data figures paired with
  // prose ("图文配套"). Spec lives on #ch-report[data-viz] as JSON (see
  // CASE_DATAVIZ in use_case_demos.js). Each figure names an `anchor` substring;
  // it's placed relative to the first paragraph containing it, so if a report
  // regeneration rewords the prose the figure quietly drops rather than landing
  // in the wrong place. Built with textContent (data is trusted + in-repo). ──
  const vizRaw = report.getAttribute('data-viz');
  if (vizRaw && !report.querySelector('.cd-dv')) {
    let figs = null;
    try { figs = JSON.parse(decodeURIComponent(vizRaw)); } catch { figs = null; }
    const paras = [...report.querySelectorAll('.cd-report-section__body > p')];
    const el = (tag, cls, text) => {
      const n = document.createElement(tag);
      if (cls) n.className = cls;
      if (text != null) n.textContent = text;
      return n;
    };
    // line/bar figures render via ECharts, mounted asynchronously after the
    // synchronous DOM build (so anchor placement is unaffected). buildFig just
    // drops a host <div> and registers it here.
    const chartHosts = [];
    const buildFig = (f) => {
      const side = f.place !== 'full-after';
      const fig = el('figure', `cd-dv${side ? ' cd-dv--side' : ''}`);
      if (f.type === 'big') {
        fig.classList.add('cd-dv-big');
        fig.append(el('div', 'cd-dv-big__v', f.v));
        if (f.l) fig.append(el('div', 'cd-dv-big__l', f.l));
        if (f.s) fig.append(el('figcaption', 'cd-dv-big__s', f.s));
      } else if (f.type === 'timeline') {
        fig.classList.add('cd-dv-tl');
        if (f.cap) fig.append(el('figcaption', 'cd-dv-tl__cap', f.cap));
        (f.rows || []).forEach((row) => {
          const r = el('div', 'cd-dv-tl__row');
          r.append(el('div', 'cd-dv-tl__t', row.t), el('div', 'cd-dv-tl__d', row.d));
          fig.append(r);
        });
      } else if (f.type === 'matrix') {
        fig.classList.add('cd-dv-mx');
        if (f.cap) fig.append(el('figcaption', 'cd-dv-mx__cap', f.cap));
        (f.rows || []).forEach((row) => {
          const r = el('div', 'cd-dv-mx__row');
          r.append(el('span', `cd-dv-mx__name${row.lead ? ' is-lead' : ''}`, row.name));
          const dots = el('span', 'cd-dv-mx__dots');
          for (let i = 0; i < 3; i++) dots.append(el('span', `cd-dv-mx__dot${i < (row.level || 0) ? ' is-on' : ''}`));
          r.append(dots);
          fig.append(r);
        });
      } else if (f.type === 'line') {
        // Multi-series line chart. The `lead` series is the gold hero line with
        // end-value labels; the rest are thin grey context lines. Real values
        // only — see CASE_DATAVIZ. Rendered by ECharts (mounted async below).
        fig.classList.add('cd-dv-chart');
        if (f.cap) fig.append(el('figcaption', 'cd-dv-chart__cap', f.cap));
        const host = el('div', 'cd-dv-chart__ec');
        host._ecSpec = f;
        fig.append(host);
        chartHosts.push(host);
      } else if (f.type === 'bar') {
        // Horizontal bar chart — ECharts (mounted async below). Real values only.
        fig.classList.add('cd-dv-chart', 'cd-dv-chart--bar');
        if (f.cap) fig.append(el('figcaption', 'cd-dv-chart__cap', f.cap));
        const host = el('div', 'cd-dv-chart__ec');
        host._ecSpec = f;
        fig.append(host);
        chartHosts.push(host);
      } else if (f.type === 'pie') {
        // Donut/pie composition chart — ECharts (mounted async below). Real
        // shares only (see CASE_DATAVIZ). Same host pattern as line/bar.
        fig.classList.add('cd-dv-chart', 'cd-dv-chart--pie');
        if (f.cap) fig.append(el('figcaption', 'cd-dv-chart__cap', f.cap));
        const host = el('div', 'cd-dv-chart__ec');
        host._ecSpec = f;
        fig.append(host);
        chartHosts.push(host);
      } else {
        return null;
      }
      return fig;
    };
    // Resolve an anchor to a body-level block to place the figure against.
    // Prefer a direct-child <p>; else fall back to ANY descendant containing the
    // anchor and climb to its top-level child of the section body (so anchors
    // that live in a <strong> lead-in, a list, or a table still place). Tracks
    // already-used targets so two figures with overlapping anchors don't stack
    // on the same block. Returns null if the anchor isn't in the prose at all.
    const used = new Set();
    const bodies = [...report.querySelectorAll('.cd-report-section__body')];
    // Resolve an anchor to a body-level block. First pass prefers an UNUSED block
    // (so distinct figures spread out); if every match is already used, fall back
    // to reusing it (allowUsed) — two figures sharing an anchor should STACK on
    // that paragraph, not silently vanish. Returns null only if the anchor is
    // absent from the prose entirely.
    const resolveTarget = (anchor, allowUsed) => {
      const direct = paras.find((p) => (allowUsed || !used.has(p)) && (p.textContent || '').includes(anchor));
      if (direct) return direct;
      for (const body of bodies) {
        if (!(body.textContent || '').includes(anchor)) continue;
        let hit = [...body.querySelectorAll('*')].find((n) => (n.textContent || '').includes(anchor)) || body;
        while (hit.parentNode && hit.parentNode !== body) hit = hit.parentNode;
        if (hit && hit.parentNode === body && (allowUsed || !used.has(hit))) return hit;
      }
      return null;
    };
    if (Array.isArray(figs)) {
      figs.forEach((f) => {
        if (!f || !f.anchor) return;
        const p = resolveTarget(f.anchor, false) || resolveTarget(f.anchor, true);
        if (!p) return; // prose reworded → skip quietly
        used.add(p);
        const fig = buildFig(f);
        if (!fig) return;
        // Layout (MGI editorial): full-after = full-width block under the anchor
        // paragraph. side = a two-column row — anchor paragraph on the LEFT, the
        // figure as a large panel on the RIGHT (no more scattered 300px right-
        // floats). Non-paragraph anchors (tables/lists) fall back to a full block.
        if (f.place === 'full-after') {
          p.parentNode.insertBefore(fig, p.nextSibling);
        } else if (p.tagName === 'P') {
          const split = document.createElement('div');
          split.className = 'cd-dv-split';
          p.parentNode.insertBefore(split, p);
          fig.classList.remove('cd-dv--side');
          split.appendChild(p);   // left: text
          split.appendChild(fig); // right: chart panel
        } else {
          fig.classList.remove('cd-dv--side');
          p.parentNode.insertBefore(fig, p.nextSibling); // full-width block
        }
      });
    }

    // ── Async ECharts render for line/bar chart hosts ────────────────────────
    // Dynamic import (case-page only; same pattern as _mountScenarioChart).
    // A load failure just leaves the host empty — the surrounding prose stands
    // on its own. Instances are disposed in the cleanup returned below.
    if (chartHosts.length) {
      import('echarts').then((mod) => {
        if (disposed) return;
        const echarts = mod.default || mod;
        if (!echarts || !echarts.init) return;
        chartHosts.forEach((host) => {
          if (disposed || !host.isConnected) return;
          const spec = host._ecSpec;
          // Height must be an explicit px BEFORE init (a CSS-class height isn't
          // laid out yet → 0-height canvas). Charts are now large panels (either
          // full-width or the right half of a two-column split), so give them
          // proper room; pie/donut needs a touch more for the ring + legend.
          host.style.height = spec.type === 'pie' ? '280px' : '240px';
          const chart = echarts.init(host, null, { renderer: 'canvas' });
          chart.setOption(_dvChartOption(echarts, spec, reduce));
          chartInstances.push(chart);
        });
      }).catch(() => { /* echarts unavailable → hosts stay empty, prose carries */ });

      const onResize = () => chartInstances.forEach((c) => { try { c.resize(); } catch { /* noop */ } });
      window.addEventListener('resize', onResize, { passive: true });
      resizeHandler = onResize;
    }
  }

  // ── Qualitative tables → editorial entry list ──────────────────────────────
  // Reports emit two table kinds: DATA tables (short figure cells — issuer
  // counts, %, $) and QUALITATIVE matrices (condition → action → impact, every
  // cell a sentence). A grid of prose cells reads as a heavy "spec sheet"; the
  // data tables stay as tables (and some become charts), but the prose matrices
  // are re-set as a de-carded entry list: row-1 cell = the entry title, the
  // remaining columns = labelled sub-rows under it. No fabricated data — same
  // words, better-suited layout. Detection = MOST body cells are long prose.
  report.querySelectorAll('.cd-report-section__body table').forEach((table) => {
    if (table.dataset.qualDone) return;
    const headCells = [...table.querySelectorAll('thead th')].map((th) => (th.textContent || '').trim());
    const bodyRows = [...table.querySelectorAll('tbody tr')];
    if (bodyRows.length < 2 || headCells.length < 2) return;
    // A cell is "prose" if it's long and not figure-dense (inverse of isDataCell).
    const isProse = (txt) => {
      const t = (txt || '').trim();
      const digits = (t.match(/\d/g) || []).length;
      return t.length > 40 && digits / Math.max(1, t.length) < 0.12;
    };
    const allCells = bodyRows.flatMap((tr) => [...tr.children].slice(1).map((td) => td.textContent));
    const proseShare = allCells.filter(isProse).length / Math.max(1, allCells.length);
    if (proseShare < 0.6) return; // genuine data table → leave as-is

    const list = document.createElement('div');
    list.className = 'cd-qual';
    bodyRows.forEach((tr) => {
      const cells = [...tr.children];
      if (!cells.length) return;
      const entry = document.createElement('div');
      entry.className = 'cd-qual__entry';
      const title = document.createElement('div');
      title.className = 'cd-qual__title';
      title.textContent = (cells[0].textContent || '').trim();
      entry.appendChild(title);
      cells.slice(1).forEach((td, i) => {
        const field = document.createElement('div');
        field.className = 'cd-qual__field';
        const label = headCells[i + 1] || '';
        if (label) {
          const lab = document.createElement('span');
          lab.className = 'cd-qual__lbl';
          lab.textContent = label;
          field.appendChild(lab);
        }
        const val = document.createElement('span');
        val.className = 'cd-qual__val';
        val.textContent = (td.textContent || '').trim();
        field.appendChild(val);
        entry.appendChild(field);
      });
      list.appendChild(entry);
    });
    table.dataset.qualDone = '1';
    // Replace the table (and its .report-data-table wrapper, if any) with the list.
    const wrap = table.closest('.report-data-table');
    (wrap || table).replaceWith(list);
  });

  // ── Editorial number highlight (replaces the old value-bar treatment) ──
  // Wrap standalone data figures inside table cells in <span class="cd-num">
  // so money / percentages / ranges / multipliers read in mono accent ink —
  // the figures pop the way a well-set financial table reads, without bars or
  // fills (which looked like half-loaded blocks on text-heavy tables).
  // Matches: $28B · 58–62% · 1.7× · +6.5pp · 120–160M · 2,000 · 3.6x
  const NUM_RE = /(?<![A-Za-z])(?:[$£€]\s?)?[+-]?\d[\d,]*(?:\.\d+)?(?:\s?[–-]\s?[+-]?\d[\d,]*(?:\.\d+)?)?\s?(?:%|pp|bn|B|M|K|GW|×|x)?\b/g;
  const skip = new Set(['TD-DONE']);
  report.querySelectorAll('.cd-report-section__body td').forEach((td) => {
    // Only touch leaf cells with no child elements (avoid double-wrapping /
    // clobbering links). One text pass, replace bare figures with spans.
    if (td.children.length || td.dataset.numDone) return;
    const raw = td.textContent;
    if (!raw || !/\d/.test(raw)) return;
    // Require the cell to be data-like: short-ish and figure-dense. Long prose
    // cells ("80–85% of displaced workers re-employed within 18 months…") are
    // left as plain text — highlighting every number there would be noise.
    const digits = (raw.match(/\d/g) || []).length;
    const isDataCell = raw.length <= 32 || digits / raw.length > 0.18;
    if (!isDataCell) return;
    td.dataset.numDone = '1';
    td.innerHTML = raw.replace(NUM_RE, (m) => (/\d/.test(m) ? `<span class="cd-num">${m}</span>` : m));
  });

  // Table figures are shown STATICALLY — no count-up. The animation left most
  // numeric columns sitting in a greyed "not yet arrived" state on load, which
  // read as "the data failed to load" rather than a flourish. The .cd-num gold
  // mono highlight is enough emphasis on its own.

  return () => {
    disposed = true;
    if (resizeHandler) window.removeEventListener('resize', resizeHandler);
    chartInstances.forEach((c) => { try { c.dispose(); } catch { /* noop */ } });
    chartInstances.length = 0;
  };
}

export function mountCaseMagic({ screen, main }) {
  const cleanups = [];
  cleanups.push(initReveal(main));
  cleanups.push(initReportArchive(main));
  cleanups.push(initCountUp(main));
  cleanups.push(initTextScrub(main, screen));
  cleanups.push(initReadingProgress(main, screen));
  cleanups.push(initTocSpy(main, screen));
  cleanups.push(initReportTimeline(main, screen));
  cleanups.push(initRailOnDark(main, screen));
  cleanups.push(initHeroScroll(main, screen));
  cleanups.push(initMethodBoot(main, screen));
  cleanups.push(initMethodStepper(main));

  return {
    destroy() {
      cleanups.forEach((fn) => { try { fn(); } catch { /* noop */ } });
    },
  };
}
