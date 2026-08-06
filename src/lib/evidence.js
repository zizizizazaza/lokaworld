// Evidence highlighting + aggregation for the report screen.
//
// The reports Loka generates are dense with citations — but they arrive as
// plain parenthetical text inside <p> paragraphs, e.g. "(McKinsey,
// mckinsey.com)" or "(cnbc.com/2025/10/22)". Rendered raw they're invisible:
// grey small print in a grey serif column. A reader (or a boss) skimming the
// page can't tell the report is actually grounded in ~40 real sources.
//
// This module makes the grounding VISIBLE and COUNTABLE:
//   A. enhanceInlineCitations(root) — turns every "(...domain...)" citation
//      into a clickable orange/blue pill with a 🔗 glyph.
//   B. annotateSectionEvidence(root) — stamps a small "N real sources · M
//      simulation" bar under each section heading.
//   C. buildEvidenceSummary(root)   — de-dupes every source across the whole
//      report into a References-style list for a dedicated Evidence view.
//
// All three operate on the SAME already-rendered DOM the demo and backend
// paths produce, so they compose and are shared by both render paths in
// report.js. They are idempotent — re-running on an already-enhanced tree is
// a no-op (guarded by data-ev-* markers).

// Matches a parenthetical citation that contains at least one bare domain
// token (foo.com, foo.org, foo.gov, spglobal.com, cnbc.com/2025/10/22, ...).
// The domain may be preceded by a source name ("McKinsey, mckinsey.com") and
// may carry a path/date tail. We keep it deliberately conservative: the
// parenthetical must END in a domain-ish token so we don't grab ordinary
// prose parentheses.
// The tail after the domain tolerates ONE level of nested parentheses, because
// real source URLs contain them and the original `[^()]*?` tail made the whole
// match fail when they did. Observed in a shipped report: the citation
//   (OCBC, https://www.ocbc.com/…/ASEAN-5%20Key%20themes%20for%202026%20(13Jan26).pdf)
// was left as raw text mid-sentence — a 130-character URL with no pill — purely
// because of the `(13Jan26)` in the filename. One level is deliberate: allowing
// arbitrary nesting would let a runaway match swallow following prose.
const CITATION_RE =
  /\(([^()]*?\b[a-z0-9][a-z0-9-]*\.(?:com|org|gov|edu|net|io|ai|co)\b(?:[^()]|\([^()]*\))*?)\)/gi;

// Pull the first domain out of a citation body so we can build an href and a
// short display label. "McKinsey, mckinsey.com" -> "mckinsey.com".
const DOMAIN_RE =
  /\b([a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.(?:com|org|gov|edu|net|io|ai|co))\b(\/[^\s)]*)?/i;

// A fully-qualified URL embedded in the citation text (backfilled deep link).
// e.g. "(OECD 2025 — https://oecd.org/economic-outlook/2025/...)". When present
// we link straight to it instead of synthesizing a home-page URL from the bare
// domain.
const FULL_URL_RE = /https?:\/\/[^\s)]+/i;

function extractDomain(text) {
  const m = DOMAIN_RE.exec(text);
  if (!m) return null;
  return { domain: m[1].toLowerCase(), path: m[2] || '' };
}

// Best href + a flag for whether it's a real deep link (has a path) vs just a
// publisher home page. Prefers an explicit full URL in the text; falls back to
// "https://<domain><path>" from the first bare domain.
function citationHref(text) {
  const full = FULL_URL_RE.exec(text);
  if (full) {
    const url = full[0].replace(/[.,;]+$/, ''); // trim trailing punctuation
    const hasPath = /^https?:\/\/[^/]+\/.+/.test(url);
    return { href: url, deep: hasPath };
  }
  const d = extractDomain(text);
  if (!d) return null;
  return { href: `https://${d.domain}${d.path}`, deep: !!d.path };
}

// Human label for a domain: strip a leading "www.", drop the TLD noise for
// the well-known publishers so the pill reads as a name not a URL when the
// citation didn't already spell the name out.
function domainLabel(domain) {
  const bare = domain.replace(/^www\./, '');
  return bare;
}

// Walk text nodes only (never inside an existing pill / tag) and wrap each
// citation match in an <a class="ev-cite">. Returns the count wrapped.
function wrapCitationsInTextNode(textNode) {
  const text = textNode.nodeValue;
  CITATION_RE.lastIndex = 0;
  if (!CITATION_RE.test(text)) return 0;

  CITATION_RE.lastIndex = 0;
  const frag = document.createDocumentFragment();
  let last = 0;
  let count = 0;
  let m;
  while ((m = CITATION_RE.exec(text)) !== null) {
    const [full, inner] = m;
    const start = m.index;
    if (start > last) frag.appendChild(document.createTextNode(text.slice(last, start)));

    const d = extractDomain(inner);
    const link = citationHref(inner);
    if (!d || !link) {
      // No parseable domain after all — leave the raw text untouched.
      frag.appendChild(document.createTextNode(full));
      last = start + full.length;
      continue;
    }

    // Display label: strip any embedded full URL (backfilled deep link) so the
    // pill stays short — "OECD 2025" not "OECD 2025 — https://oecd.org/…".
    let label = inner.trim()
      .replace(FULL_URL_RE, '')
      .replace(/[\s—–-]+$/, '')
      .trim();
    if (!label) label = d.domain;

    const a = document.createElement('a');
    a.className = 'ev-cite' + (link.deep ? ' ev-cite--deep' : '');
    a.href = link.href;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    a.dataset.evDomain = d.domain;
    if (link.deep) a.dataset.evDeep = '1';
    a.title = link.deep
      ? `Source: ${label} — ${link.href}`
      : `Source: ${label} (publisher home page)`;
    a.innerHTML =
      `<span class="ev-cite__ico" aria-hidden="true">🔗</span>` +
      `<span class="ev-cite__txt">${escapeHtml(label)}</span>`;
    frag.appendChild(a);
    count += 1;
    last = start + full.length;
  }
  if (last < text.length) frag.appendChild(document.createTextNode(text.slice(last)));
  textNode.parentNode.replaceChild(frag, textNode);
  return count;
}

function escapeHtml(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

// Escape a value destined for an HTML ATTRIBUTE (href/src). escapeHtml does NOT
// escape quotes, so a value containing a `"` could break out of the attribute
// and inject markup — the citation href/domain come from regex-extracted text
// in LLM-generated report bodies, so they are untrusted. Also quote the & so a
// literal &sz= etc. stays intact.
function escapeAttr(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

// Attribute-safe URL for href: only http(s)/mailto/anchors/relative pass; any
// other scheme (javascript:, data:, …) is dropped to '#'. Then attribute-escape
// so an embedded quote can't break out. Belt-and-suspenders against XSS via a
// crafted citation URL in a report body.
function safeUrl(u) {
  const raw = String(u == null ? '' : u).trim();
  if (!/^(https?:|mailto:|#|\/)/i.test(raw)) return '#';
  return escapeAttr(raw);
}

// Recursively collect text nodes under `root`, skipping nodes that are
// already inside a pill, a link, a script/style, or a table header (we don't
// pill-ify citations inside <th> — they're column labels, not prose).
function collectTextNodes(root) {
  const out = [];
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      if (!node.nodeValue || !node.nodeValue.trim()) return NodeFilter.FILTER_REJECT;
      let p = node.parentElement;
      while (p && p !== root) {
        const tag = p.tagName;
        if (tag === 'A' || tag === 'SCRIPT' || tag === 'STYLE'
            || tag === 'CODE' || tag === 'CANVAS') return NodeFilter.FILTER_REJECT;
        if (p.classList && p.classList.contains('ev-cite')) return NodeFilter.FILTER_REJECT;
        p = p.parentElement;
      }
      return NodeFilter.FILTER_ACCEPT;
    },
  });
  let n;
  while ((n = walker.nextNode())) out.push(n);
  return out;
}

// ── A. Inline citation pills ────────────────────────────────────────────
// Enhance every citation inside `root` (a section body or the whole doc).
// Returns the number of inline citations wrapped.
export function enhanceInlineCitations(root) {
  if (!root || root.dataset.evInline === '1') return 0;
  const nodes = collectTextNodes(root);
  let total = 0;
  for (const node of nodes) {
    // node may be detached mid-loop if a previous replace touched its parent;
    // guard with isConnected.
    if (!node.isConnected) continue;
    total += wrapCitationsInTextNode(node);
  }
  root.dataset.evInline = '1';
  return total;
}

// ── B. Per-section evidence bar ─────────────────────────────────────────
// Count evidence signals within one section element and inject a compact
// bar right after its <h2>. Signals:
//   • inline .ev-cite pills            -> real-world sources
//   • blockquote[data-source="web"]    -> real-world sources
//   • blockquote[data-source="sim"]    -> simulation-derived
// Call AFTER enhanceInlineCitations so the pills exist to be counted.
export function annotateSectionEvidence(sectionEl) {
  if (!sectionEl || sectionEl.dataset.evBar === '1') return;
  const body = sectionEl.querySelector('.report-section__body') || sectionEl;

  const inlineDomains = new Set();
  body.querySelectorAll('.ev-cite[data-ev-domain]').forEach(a =>
    inlineDomains.add(a.dataset.evDomain));
  const webQuotes = body.querySelectorAll('blockquote[data-source="web"]').length;
  const simQuotes = body.querySelectorAll('blockquote[data-source="sim"]').length;

  const realCount = inlineDomains.size + webQuotes;
  const simCount = simQuotes;
  if (realCount === 0 && simCount === 0) return; // nothing to show

  // Rendered as one quiet editorial credit line, not a labelled widget. The
  // count is the only emphasised token (gold); the words around it are plain
  // small prose — a journal-style "Sourced from N references · M simulation
  // citations". `n()` wraps just the figure so CSS can weight it alone.
  const bar = document.createElement('div');
  bar.className = 'ev-bar';
  const n = (v) => `<b class="ev-bar__n">${v}</b>`;
  const clauses = [];
  if (realCount > 0) {
    clauses.push(`${n(realCount)} real-world reference${realCount > 1 ? 's' : ''}`);
  }
  if (simCount > 0) {
    clauses.push(`${n(simCount)} simulation citation${simCount > 1 ? 's' : ''}`);
  }
  // "Sourced from 6 real-world references" / "... · 2 simulation citations".
  bar.innerHTML = `<span class="ev-bar__text">Sourced from ${clauses.join(' · ')}</span>`;

  const h2 = sectionEl.querySelector('.report-section__h')
    || sectionEl.querySelector('.cd-report-section__h')
    || sectionEl.querySelector('.st-rr-sec-hd')   // studio Report tab header row
    || sectionEl.querySelector('h2');
  if (h2 && h2.parentNode) {
    h2.parentNode.insertBefore(bar, h2.nextSibling);
  } else {
    sectionEl.insertBefore(bar, sectionEl.firstChild);
  }
  sectionEl.dataset.evBar = '1';
}

// ── C. Whole-document evidence summary ──────────────────────────────────
// Walk the whole rendered doc, de-dupe every source, and return a data
// structure the report screen can render into a dedicated "Evidence" view.
//   { real: [{domain, label, count, href}], sim: [{text, section}], totals }
export function collectEvidence(docEl) {
  const realMap = new Map(); // domain -> {domain, label, count, href}
  docEl.querySelectorAll('.ev-cite[data-ev-domain]').forEach(a => {
    const domain = a.dataset.evDomain;
    const existing = realMap.get(domain);
    if (existing) { existing.count += 1; return; }
    realMap.set(domain, {
      domain,
      label: domainLabel(domain),
      count: 1,
      href: a.getAttribute('href'),
    });
  });
  // Also fold in blockquote[data-source="web"] whose text names a domain.
  docEl.querySelectorAll('blockquote[data-source="web"]').forEach(bq => {
    const txt = bq.textContent || '';
    const d = extractDomain(txt);
    if (!d) return;
    const existing = realMap.get(d.domain);
    if (existing) { existing.count += 1; return; }
    const link = citationHref(txt);
    realMap.set(d.domain, {
      domain: d.domain,
      label: domainLabel(d.domain),
      count: 1,
      href: link ? link.href : `https://${d.domain}${d.path}`,
    });
  });

  const sim = [];
  docEl.querySelectorAll('blockquote[data-source="sim"]').forEach(bq => {
    const sectionEl = bq.closest('.report-section, .cd-report-section');
    const secTitle = sectionEl
      ? ((sectionEl.querySelector('.report-section__h')
          || sectionEl.querySelector('.cd-report-section__h'))?.textContent || '').trim()
          // Strip the leading chapter numeral (e.g. "04Scenario…" → "Scenario…"),
          // which lives in a <span> inside the heading and glues onto textContent.
          .replace(/^\d{1,2}(?=[A-Z])/, '')
      : '';
    // An empty [SIM] blockquote is not evidence, and collecting it produced a
    // row rendering as a bare “” in the Evidence summary — several per report.
    // Two causes seen in shipped output: the model emitted the quote markers
    // with nothing between them, and a quote whose entire content was itself a
    // pair of quote characters, which the renderer's quote-stripping then
    // reduced to nothing. Drop anything that has no word characters left after
    // the same stripping the renderer applies, so the two stay in agreement.
    const raw = (bq.textContent || '').trim();
    const stripped = raw.replace(/^["'“”«»]+/, '').replace(/["'“”«»]+$/, '').trim();
    if (!stripped || !/[\p{L}\p{N}]/u.test(stripped)) return;
    sim.push({ text: raw, section: secTitle });
  });

  const real = Array.from(realMap.values()).sort((a, b) => b.count - a.count);
  const totalReal = real.reduce((s, r) => s + r.count, 0);
  return {
    real,
    sim,
    totals: {
      uniqueSources: real.length,
      totalCitations: totalReal,
      simCitations: sim.length,
    },
  };
}

// Render the evidence summary object into an HTML string for the Evidence
// panel. Kept here so both render paths share one markup contract.
export function renderEvidenceSummaryHtml(ev) {
  const t = ev.totals;
  const statCard = (num, label) =>
    `<div class="ev-sum__stat"><div class="ev-sum__stat-num">${num}</div>` +
    `<div class="ev-sum__stat-lbl">${label}</div></div>`;

  const realRows = ev.real.map(r => {
    // Attribute-escape the domain — it lands inside the favicon src's query
    // string, so a `"` in it would otherwise break out of the attribute.
    const dom = escapeAttr(r.domain || '');
    // Favicon via Google's service. onerror hides the <img> so the row degrades
    // to text-only when a domain has no icon / the service is unreachable.
    const fav = dom
      ? `<img class="ev-sum__fav" src="https://www.google.com/s2/favicons?domain=${dom}&sz=64" alt="" loading="lazy" onerror="this.remove()">`
      : '';
    return `
    <li class="ev-sum__row">
      <a class="ev-sum__link" href="${safeUrl(r.href)}" target="_blank" rel="noopener noreferrer">${fav}<span class="ev-sum__dom">${escapeHtml(r.label)}</span></a>
      <span class="ev-sum__count">${r.count}×</span>
    </li>`;
  }).join('');

  // Second guard, deliberately duplicating the collector's: this function is
  // exported and can be handed a `sim` array built elsewhere, so it cannot
  // assume the entries were filtered. An empty quote renders as “” and reads as
  // a defect in the report rather than in the summary.
  const simUsable = (ev.sim || []).map(s => {
    // Some quotes already begin/end with a quote character (the backend stored
    // the speaker's words already quoted); we wrap every quote in “ ” below, so
    // without stripping we'd render a doubled quote (““…”). Trim any leading/
    // trailing straight or curly quotes first, then apply the one wrapper.
    const clean = String(s.text || '').trim().replace(/^["'“”«»]+/, '').replace(/["'“”«»]+$/, '').trim();
    return { ...s, clean };
  }).filter(s => s.clean && /[\p{L}\p{N}]/u.test(s.clean));

  const simRows = simUsable.length ? simUsable.map(s => {
    const clean = s.clean;
    const shown = clean.slice(0, 260);
    return `
    <li class="ev-sum__simrow">
      <div class="ev-sum__simtext">“${escapeHtml(shown)}${clean.length > 260 ? '…' : ''}”</div>
      ${s.section ? `<div class="ev-sum__simsec">${escapeHtml(s.section)}</div>` : ''}
    </li>`;
  }).join('') : '';

  return `
    <div class="ev-sum">
      <div class="ev-sum__stats">
        ${statCard(t.uniqueSources, 'unique real-world sources')}
        ${statCard(t.totalCitations, 'total citations in report')}
        ${statCard(t.simCitations, 'simulation-grounded quotes')}
      </div>
      <div class="ev-sum__group">
        <h3 class="ev-sum__gh">Real-world sources</h3>
        <ol class="ev-sum__list">${realRows || '<li class="ev-sum__empty">No external sources detected.</li>'}</ol>
      </div>
      ${simRows ? `
      <div class="ev-sum__group">
        <h3 class="ev-sum__gh">Simulation-grounded evidence</h3>
        <ul class="ev-sum__list ev-sum__list--sim">${simRows}</ul>
      </div>` : ''}
    </div>`;
}

// ── Orchestrator ─────────────────────────────────────────────────────────
// One call that both render paths use: enhance inline citations across the
// whole doc, then annotate each section's evidence bar, then build + return
// the evidence summary object so the caller can wire up the Evidence view.
// opts.sectionSelector — the report screen uses ".report-section"; the case
// detail screen renders the same bodies inside ".cd-report-section". Pass the
// matching selector so the per-section bar lands on the right container.
// opts.abstractSelector — optional extra block to pill-ify.
export function applyEvidence(docEl, opts = {}) {
  if (!docEl) return null;
  const sectionSelector = opts.sectionSelector || '.report-section';
  const abstractSelector = opts.abstractSelector || '.report-doc__abstract';

  docEl.querySelectorAll(sectionSelector).forEach(sec => {
    const body = sec.querySelector('.report-section__body') || sec;
    enhanceInlineCitations(body);
    annotateSectionEvidence(sec);
  });
  // Abstract block sits outside the section elements — enhance it too.
  const abstract = docEl.querySelector(abstractSelector);
  if (abstract) enhanceInlineCitations(abstract);

  return collectEvidence(docEl);
}
