/**
 * The one site navigation bar.
 *
 * There were three hand-maintained copies — landing.js, benchmark.js and
 * population.js — and they had already drifted: the benchmark page's nav was
 * written before the Population page existed and never gained the link, so the
 * item appeared and vanished depending on which page you were standing on.
 *
 * Markup and wiring live here so adding the next destination is one edit, not
 * three plus whichever copy someone forgets.
 *
 * The pages genuinely differ in two ways, and both are parameters rather than
 * separate copies:
 *   - "Use Cases" / "Research" are sections OF the landing page. On landing
 *     they scroll; anywhere else they have to navigate home first, which is
 *     what the `loka:go-section` event does.
 *   - The logo returns home, except on the landing page where home is already
 *     underfoot and it scrolls to the top instead.
 */

// Order is the reading order of the site: what it does, what backs it, who it
// models, how it scores. `key` is the page identity passed as `current`.
const ITEMS = [
  { key: 'uc', label: 'Use Cases', section: 'uc' },
  { key: 'research', label: 'Research', section: 'research' },
  { key: 'population', label: 'Population', event: 'loka:open-population' },
  { key: 'benchmark', label: 'Benchmark', event: 'loka:open-benchmark' },
  { key: 'reports', label: 'Reports', href: '/research' },
];

/**
 * @param {object}  opts
 * @param {string}  opts.current  page identity — 'home' | 'population' |
 *                                'benchmark'. Marks that item and makes it
 *                                inert; an unknown value simply marks nothing.
 * @param {string}  opts.navClass extra classes for the <nav> ('lw-nav--solid',
 *                                'is-light', …).
 * @returns {string} nav markup.
 */
export function siteNavHtml({ current = '', navClass = '' } = {}) {
  const links = ITEMS.map((it) => {
    const isCurrent = it.key === current;
    if (isCurrent) {
      // No handler and no target: the current page is not a destination.
      return `<button class="lw-nav-link is-on is-current" aria-current="page">${it.label}</button>`;
    }
    if (it.href) {
      return `<a class="lw-nav-link" href="${it.href}">${it.label}</a>`;
    }
    return `<button class="lw-nav-link" data-nav="${it.key}">${it.label}</button>`;
  }).join('\n        ');

  // On the landing page the logo scrolls; everywhere else it goes home.
  const logoAttr = current === 'home' ? 'data-nav="top"' : 'data-nav="home"';

  return `
    <nav class="lw-nav${navClass ? ` ${navClass}` : ''}">
      <button class="lw-logo" ${logoAttr}>LokaWorld</button>
      <div class="lw-nav-links">
        ${links}
        <button class="lw-btn" data-nav="start">Start Simulation</button>
      </div>
    </nav>`;
}

/**
 * Wire a rendered nav. Safe to call when the nav is absent.
 *
 * @param {HTMLElement} el       container holding the nav.
 * @param {object}      handlers
 * @param {Function}    handlers.onStart  Start Simulation.
 * @param {Function}    handlers.onHome   logo, off the landing page.
 */
export function bindSiteNav(el, { onStart, onHome } = {}) {
  if (!el) return;
  const fire = (name, detail) =>
    window.dispatchEvent(new CustomEvent(name, detail ? { detail } : undefined));

  el.querySelectorAll('[data-nav]').forEach((btn) => {
    const key = btn.dataset.nav;
    btn.addEventListener('click', () => {
      if (key === 'start') return onStart && onStart();
      if (key === 'home') return onHome && onHome();
      if (key === 'top') return window.scrollTo({ top: 0, behavior: 'smooth' });

      const item = ITEMS.find((i) => i.key === key);
      if (!item) return;
      if (item.event) return fire(item.event);
      if (item.section) {
        // Present in this document → scroll to it (landing). Otherwise ask the
        // router to go home and land on that section.
        const target = el.querySelector(`[data-sec="${item.section}"]`);
        if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        else fire('loka:go-section', { section: item.section });
      }
    });
  });
}

export default { siteNavHtml, bindSiteNav };
