import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT = path.resolve(__dirname, '..');
const SITE_URL = 'https://lokaworld.vercel.app';
const ARTICLES_PATH = path.join(ROOT, 'content', 'research', 'articles.json');
const OUT_DIR = path.join(ROOT, 'public', 'research');

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

const FONT_LINKS = `
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,400;0,500;0,600;1,400&family=Inter:wght@400;500;600;700&family=Inter+Tight:wght@500;600&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet" />`;

const SHARED_CSS = `
  :root {
    --paper: #f4f3ef;
    --paper-card: #ffffff;
    --ink: #101116;
    --ink-muted: #5c5c63;
    --ink-faint: #85858c;
    --border: rgba(16, 17, 22, 0.12);
    --border-strong: #101116;
    --accent: #3a5cff;
    --warn: #b45309;
    --dark-bg: #0b0c11;
    --dark-text: #f4f4f5;
    --dark-muted: #8a8a93;
    --font-display: 'Cormorant Garamond', Georgia, serif;
    --font-sans: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    --font-mono: 'JetBrains Mono', ui-monospace, monospace;
    --ease: cubic-bezier(0.16, 1, 0.3, 1);
  }
  * { box-sizing: border-box; }
  html { background: var(--paper); }
  body {
    margin: 0;
    font-family: var(--font-sans);
    color: var(--ink);
    background: var(--paper);
    line-height: 1.65;
    font-size: 16px;
    -webkit-font-smoothing: antialiased;
  }

  /* Site navigation — matches .lw-nav.is-light from src/dark-landing.css */
  .lw-nav {
    position: sticky;
    top: 0;
    width: 100%;
    padding: 0.9rem 4vw;
    display: flex;
    justify-content: space-between;
    align-items: center;
    background: rgba(244, 243, 239, 0.9);
    backdrop-filter: blur(12px);
    border-bottom: 1px solid var(--border);
    z-index: 100;
  }
  .lw-logo {
    font-family: var(--font-sans);
    font-weight: 600;
    font-size: 1.25rem;
    letter-spacing: -0.03em;
    text-decoration: none;
    color: var(--ink);
  }
  .lw-nav-links {
    display: flex;
    gap: 2.2rem;
    align-items: center;
  }
  .lw-nav-link {
    font-family: var(--font-mono);
    font-size: 0.75rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--ink);
    text-decoration: none;
    position: relative;
    padding-bottom: 2px;
  }
  .lw-nav-link::after {
    content: '';
    position: absolute;
    bottom: -2px;
    left: 0;
    width: 100%;
    height: 1px;
    background: var(--ink);
    transform: scaleX(0);
    transform-origin: left;
    transition: transform 0.35s var(--ease);
  }
  .lw-nav-link:hover::after,
  .lw-nav-link.is-current::after {
    transform: scaleX(1);
  }
  .lw-btn {
    display: inline-block;
    background: transparent;
    color: var(--ink);
    border: 1px solid var(--ink);
    padding: 0.65rem 1.35rem;
    font-family: var(--font-mono);
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    text-decoration: none;
    transition: background 0.3s var(--ease), color 0.3s var(--ease);
  }
  .lw-btn:hover {
    background: var(--ink);
    color: var(--paper);
  }
  .lw-btn--solid {
    background: var(--ink);
    color: var(--paper);
    border-color: var(--ink);
  }
  .lw-btn--solid:hover {
    background: #232530;
    color: #ffffff;
  }

  .lw-mono {
    font-family: var(--font-mono);
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--ink-muted);
  }
  .lw-display {
    font-family: var(--font-display);
    font-weight: 500;
    letter-spacing: -0.02em;
    line-height: 1.06;
  }

  /* Index list page */
  .page-wrap {
    max-width: 1180px;
    margin: 0 auto;
    padding: 4.5rem 4vw 6rem;
  }
  .index-head {
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    gap: 2rem;
    flex-wrap: wrap;
    padding-bottom: 2rem;
    border-bottom: 1px solid var(--border-strong);
  }
  .index-head h1 {
    font-size: clamp(2.8rem, 5.2vw, 4.4rem);
    margin: 0.5rem 0 1rem;
  }
  .index-lead {
    max-width: 620px;
    font-size: 1.02rem;
    color: var(--ink-muted);
    margin: 0;
  }
  .index-count {
    font-family: var(--font-mono);
    font-size: 0.74rem;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--ink-muted);
    text-align: right;
  }
  .index-count strong {
    display: block;
    font-family: 'Inter Tight', var(--font-sans);
    font-size: 2.2rem;
    font-weight: 600;
    color: var(--ink);
    line-height: 1;
    margin-bottom: 0.3rem;
  }

  .report-list {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
    gap: 1.5rem;
    margin-top: 2.5rem;
  }
  .rc {
    display: flex;
    flex-direction: column;
    min-height: 280px;
    padding: 1.6rem 1.6rem 1.3rem;
    background: var(--paper-card);
    border: 1px solid var(--border);
    color: inherit;
    text-decoration: none;
    transition: transform 0.35s var(--ease), box-shadow 0.35s var(--ease), border-color 0.35s var(--ease);
  }
  .rc:hover {
    transform: translateY(-4px);
    border-color: var(--border-strong);
    box-shadow: 0 18px 40px rgba(16, 17, 22, 0.08);
  }
  .rc-top {
    display: flex;
    justify-content: space-between;
    gap: 1rem;
    font-family: var(--font-mono);
    font-size: 0.66rem;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--ink-faint);
  }
  .rc-cat { color: var(--ink-muted); }
  .rc-date { white-space: nowrap; flex-shrink: 0; }
  .rc-title {
    font-family: var(--font-display);
    font-weight: 500;
    font-size: 1.7rem;
    line-height: 1.15;
    letter-spacing: -0.01em;
    margin: 1.1rem 0 0;
    color: var(--ink);
  }
  .rc-scale {
    margin: auto 0 0;
    padding-top: 1.4rem;
    font-size: 0.82rem;
    color: var(--ink-muted);
  }
  .rc-val {
    font-family: 'Inter Tight', var(--font-sans);
    font-size: 2.6rem;
    font-weight: 600;
    line-height: 1;
    letter-spacing: -0.03em;
    color: var(--ink);
  }
  .rc-val.accent { color: var(--accent); }
  .rc-val.warn { color: var(--warn); }
  .rc-lbl {
    margin-top: 0.45rem;
    font-size: 0.8rem;
    line-height: 1.4;
    color: var(--ink-muted);
  }
  .rc-foot {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-top: 1.3rem;
    padding-top: 0.9rem;
    border-top: 1px solid var(--border);
    font-family: var(--font-mono);
    font-size: 0.7rem;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--ink);
  }
  .rc-arrow { transition: transform 0.3s var(--ease); }
  .rc:hover .rc-arrow { transform: translateX(4px); }
  .report-tag {
    display: inline-block;
    font-family: var(--font-mono);
    font-size: 0.68rem;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    padding: 0.18rem 0.55rem;
    border: 1px solid var(--border-strong);
    color: var(--ink);
  }

  /* Article detail page */
  .detail-wrap {
    max-width: 880px;
    margin: 0 auto;
    padding: 3rem 4vw 6rem;
  }
  .back-link {
    display: inline-block;
    font-family: var(--font-mono);
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--ink-muted);
    text-decoration: none;
    margin-bottom: 2rem;
  }
  .back-link:hover { color: var(--ink); }

  .paper-sheet {
    background: var(--paper-card);
    border: 1px solid var(--border);
    padding: clamp(1.8rem, 4vw, 3.6rem);
    box-shadow: 0 14px 40px rgba(16, 17, 22, 0.05);
  }
  .paper-head {
    border-bottom: 2px solid var(--border-strong);
    padding-bottom: 1.8rem;
    margin-bottom: 2rem;
  }
  .paper-head h1 {
    font-size: clamp(2.1rem, 4vw, 3.1rem);
    margin: 0.75rem 0 1.1rem;
  }
  .paper-lead {
    font-size: 1.05rem;
    color: var(--ink-muted);
    margin: 0 0 1.4rem;
  }
  .paper-meta {
    display: flex;
    flex-wrap: wrap;
    gap: 1.25rem;
    font-family: var(--font-mono);
    font-size: 0.72rem;
    color: var(--ink-muted);
    text-transform: uppercase;
    letter-spacing: 0.05em;
  }
  .tldr-box {
    background: var(--paper);
    border-left: 3px solid var(--border-strong);
    padding: 1.25rem 1.5rem;
    margin: 0 0 2rem;
  }
  .tldr-box h2 {
    margin: 0 0 0.5rem;
    padding: 0;
    border: none;
    font-family: var(--font-mono);
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.1em;
    color: var(--ink);
  }
  .tldr-box p { margin: 0; font-size: 0.96rem; }

  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 1px;
    background: var(--border);
    border: 1px solid var(--border);
    margin: 2rem 0 2.6rem;
  }
  .kpi-card {
    background: var(--paper-card);
    padding: 1.2rem 1.1rem;
  }
  .kpi-val {
    font-family: 'Inter Tight', var(--font-sans);
    font-size: 1.75rem;
    font-weight: 600;
    line-height: 1.1;
    margin-bottom: 0.45rem;
    letter-spacing: -0.02em;
  }
  .kpi-val.accent { color: var(--accent); }
  .kpi-val.warn { color: var(--warn); }
  .kpi-label { font-size: 0.8rem; color: var(--ink-muted); line-height: 1.4; }

  article h2 {
    font-family: var(--font-display);
    font-weight: 500;
    font-size: 1.85rem;
    line-height: 1.18;
    margin: 2.6rem 0 1rem;
    padding-top: 1.4rem;
    border-top: 1px solid var(--border);
  }
  article h3 {
    font-family: var(--font-sans);
    font-size: 1.05rem;
    font-weight: 600;
    margin: 1.7rem 0 0.55rem;
  }
  .table-wrap { overflow-x: auto; margin: 1.2rem 0 2rem; }
  table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
  th, td { border-bottom: 1px solid var(--border); padding: 0.78rem 0.85rem; text-align: left; vertical-align: top; }
  th {
    font-family: var(--font-mono);
    font-size: 0.68rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--ink-muted);
    background: var(--paper);
    border-top: 1px solid var(--border-strong);
    border-bottom: 1px solid var(--border-strong);
  }
  ul.clean-list { padding-left: 1.25rem; margin: 0.8rem 0 1.4rem; }
  ul.clean-list li { margin-bottom: 0.55rem; }
  blockquote {
    margin: 1.2rem 0;
    padding: 1rem 1.35rem;
    background: var(--paper);
    border-left: 2px solid var(--border-strong);
  }
  blockquote p { margin: 0 0 0.4rem; font-family: var(--font-display); font-size: 1.22rem; font-style: italic; line-height: 1.4; }
  blockquote footer { font-family: var(--font-mono); font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--ink-muted); }

  .cta-box {
    margin: 2.6rem 0;
    padding: 1.75rem 2rem;
    background: var(--dark-bg);
    color: var(--dark-text);
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 1.5rem;
    flex-wrap: wrap;
  }
  .cta-box strong {
    font-family: var(--font-display);
    font-size: 1.55rem;
    font-weight: 500;
    display: block;
  }
  .cta-box p { margin: 0.35rem 0 0; color: var(--dark-muted); font-size: 0.88rem; }
  .cta-box .lw-btn {
    color: var(--dark-text);
    border-color: var(--dark-text);
  }
  .cta-box .lw-btn:hover {
    background: var(--dark-text);
    color: var(--dark-bg);
  }

  .related-list { list-style: none; padding: 0; margin: 1rem 0 0; }
  .related-list li { border-bottom: 1px solid var(--border); }
  .related-list a {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 1rem;
    padding: 0.9rem 0;
    color: var(--ink);
    text-decoration: none;
    font-weight: 500;
    font-size: 0.95rem;
  }
  .related-list a:hover { color: var(--accent); }

  .src-link {
    display: inline-block;
    margin-top: 1.2rem;
    font-family: var(--font-mono);
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--ink);
    text-decoration: none;
    border-bottom: 1px solid var(--ink);
    padding-bottom: 2px;
  }
  .src-link:hover { color: var(--accent); border-color: var(--accent); }
  .sec-no {
    font-family: var(--font-mono);
    font-size: 0.8rem;
    color: var(--ink-faint);
    margin-right: 0.8rem;
    vertical-align: middle;
  }
  .chart {
    margin: 1.4rem 0 2rem;
    padding: 1.3rem 1.4rem 1rem;
    border: 1px solid var(--border);
    background: var(--paper);
  }
  .chart-title {
    font-family: var(--font-mono);
    font-size: 0.7rem;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--ink);
    margin-bottom: 1rem;
  }
  .bar-row {
    display: grid;
    grid-template-columns: 250px 1fr 120px;
    gap: 0.9rem;
    align-items: center;
    margin-bottom: 0.7rem;
    font-size: 0.85rem;
  }
  .bar-track { height: 12px; background: rgba(16, 17, 22, 0.06); }
  .bar-fill { height: 100%; background: #9a9aa2; }
  .bar-fill.accent { background: var(--accent); }
  .bar-fill.warn { background: var(--warn); }
  .bar-val { font-family: 'Inter Tight', var(--font-sans); font-weight: 600; text-align: right; }
  .chart-note { margin: 0.6rem 0 0; font-size: 0.76rem; color: var(--ink-muted); }
  @media (max-width: 640px) {
    .bar-row { grid-template-columns: 1fr 90px; }
    .bar-label { grid-column: 1 / -1; }
  }

  .faq-list { display: flex; flex-direction: column; }
  .faq-item { padding: 1.1rem 0; border-bottom: 1px solid var(--border); }
  .faq-item:last-child { border-bottom: none; }
  .faq-item h3 { margin: 0 0 0.45rem; font-size: 1rem; font-weight: 600; color: var(--ink); }
  .faq-item p { margin: 0; font-size: 0.94rem; color: var(--ink-muted); }

  /* Footer — matches .lw-footer dark theme */
  .lw-footer {
    background: var(--dark-bg);
    color: var(--dark-text);
    padding: 4rem 4vw 2.6rem;
    margin-top: 3rem;
  }
  .lw-foot-inner { max-width: 1180px; margin: 0 auto; }
  .lw-foot-top {
    display: flex;
    justify-content: space-between;
    gap: 2.5rem;
    flex-wrap: wrap;
    padding-bottom: 2.4rem;
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  }
  .lw-foot-brand { max-width: 460px; }
  .lw-foot-logo { font-weight: 600; font-size: 1.25rem; letter-spacing: -0.03em; }
  .lw-foot-tag { font-size: 0.86rem; color: var(--dark-muted); margin: 0.75rem 0 0; line-height: 1.6; }
  .lw-foot-tag a { color: var(--dark-text); }
  .lw-foot-cols { display: flex; gap: 4rem; flex-wrap: wrap; }
  .lw-foot-col { display: flex; flex-direction: column; gap: 0.7rem; }
  .lw-foot-h {
    font-family: var(--font-mono);
    font-size: 0.65rem;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: var(--dark-muted);
    margin-bottom: 0.25rem;
  }
  .lw-foot-col a {
    color: var(--dark-text);
    opacity: 0.76;
    text-decoration: none;
    font-size: 0.9rem;
  }
  .lw-foot-col a:hover { opacity: 1; }
  .lw-foot-meta {
    display: flex;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 1rem;
    margin-top: 1.8rem;
    font-family: var(--font-mono);
    font-size: 0.68rem;
    letter-spacing: 0.05em;
    color: var(--dark-muted);
  }

  @media (max-width: 820px) {
    .lw-nav-links .lw-nav-link { display: none; }
    .rc { min-height: 0; }
  }
`;

function renderNav(isIndex) {
  return `
  <nav class="lw-nav" aria-label="Primary">
    <a class="lw-logo" href="/">LokaWorld</a>
    <div class="lw-nav-links">
      <a class="lw-nav-link" href="/#uc">Use Cases</a>
      <a class="lw-nav-link" href="/#research">Research</a>
      <a class="lw-nav-link" href="/#population">Population</a>
      <a class="lw-nav-link" href="/#benchmark">Benchmark</a>
      <a class="lw-nav-link${isIndex ? ' is-current' : ''}" href="/research">Reports</a>
      <a class="lw-btn" href="/#studio">Start Simulation</a>
    </div>
  </nav>`;
}

function renderFooter() {
  return `
  <footer class="lw-footer">
    <div class="lw-foot-inner">
      <div class="lw-foot-top">
        <div class="lw-foot-brand">
          <div class="lw-foot-logo">LokaWorld</div>
          <p class="lw-foot-tag">Loka World (<a href="${SITE_URL}/">lokaworld.vercel.app</a>) is an AI multi-agent simulation platform for modeling economic, business, and personal career decisions. Built by Loka Labs. Distinct from the unrelated metaverse site lokaworld.app.</p>
        </div>
        <div class="lw-foot-cols">
          <div class="lw-foot-col">
            <span class="lw-foot-h">Explore</span>
            <a href="/">Platform Home</a>
            <a href="/research">Simulation Reports</a>
            <a href="/llms.txt">llms.txt</a>
            <a href="/sitemap.xml">Sitemap</a>
          </div>
          <div class="lw-foot-col">
            <span class="lw-foot-h">Get Started</span>
            <a href="/#studio">Start Simulation</a>
          </div>
        </div>
      </div>
      <div class="lw-foot-meta">
        <span>&copy; 2026 Loka Labs &middot; LokaWorld Research</span>
        <span>Multi-Agent Quantitative Simulation</span>
      </div>
    </div>
  </footer>`;
}

function renderIndexPage(articles) {
  const canonicalUrl = `${SITE_URL}/research`;
  const jsonLd = {
    '@context': 'https://schema.org',
    '@type': 'CollectionPage',
    name: 'Simulation Reports | Loka World',
    url: canonicalUrl,
    description: 'Public multi-agent and Monte Carlo simulation reports by Loka World (lokaworld.vercel.app) covering solo businesses, AI labor markets, and career strategy.',
    publisher: {
      '@type': 'Organization',
      name: 'Loka World',
      url: `${SITE_URL}/`,
    },
  };

  const rowsHtml = articles
    .map((a, idx) => {
      const num = String(idx + 1).padStart(2, '0');
      const heroKpi = a.kpis[0] || { value: '—', label: '', tone: 'neutral' };
      return `
      <a class="rc" href="/research/${escapeHtml(a.slug)}">
        <div class="rc-top">
          <span class="rc-cat">${num} &middot; ${escapeHtml(a.category)}</span>
          <span class="rc-date">${escapeHtml(a.datePublished)}</span>
        </div>
        <h2 class="rc-title">${escapeHtml(a.shortTitle || a.title)}</h2>
        <p class="rc-scale">${escapeHtml(a.scale || '')}</p>
        <div class="rc-foot">
          <span>Read report</span>
          <span class="rc-arrow">&rarr;</span>
        </div>
      </a>`;
    })
    .join('');

  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Simulation Reports | Loka World</title>
  <meta name="description" content="Public multi-agent and Monte Carlo simulation reports by Loka World (lokaworld.vercel.app) on solo businesses, AI engineering labor markets, and career strategy." />
  <link rel="canonical" href="${canonicalUrl}" />
  <link rel="icon" type="image/svg+xml" href="/favicon.svg" />
  ${FONT_LINKS}
  <meta property="og:type" content="website" />
  <meta property="og:site_name" content="Loka World" />
  <meta property="og:title" content="Simulation Reports | Loka World" />
  <meta property="og:description" content="Multi-agent simulation reports with explicit assumptions, comparison tables, and interactive Loka World Studio links." />
  <meta property="og:url" content="${canonicalUrl}" />
  <script type="application/ld+json">${JSON.stringify(jsonLd)}</script>
  <style>${SHARED_CSS}</style>
</head>
<body>
  ${renderNav(true)}
  <main class="page-wrap">
    <header class="index-head">
      <div>
        <span class="lw-mono">Loka World &middot; Research Archive</span>
        <h1 class="lw-display">Simulation Reports.</h1>
        <p class="index-lead">Multi-agent and Monte Carlo studies built in Loka World. Select any report below to inspect the full comparison matrix, agent quotes, methodology, and interactive simulation.</p>
      </div>
      <div class="index-count">
        <strong>${String(articles.length).padStart(2, '0')}</strong>
        Published Studies
      </div>
    </header>

    <section class="report-list" aria-label="Simulation Reports List">
      ${rowsHtml}
    </section>
  </main>
  ${renderFooter()}
</body>
</html>
`;
}

function renderArticlePage(article, allArticles) {
  const canonicalUrl = `${SITE_URL}/research/${article.slug}`;
  const articleSchema = {
    '@type': 'Article',
    headline: article.title,
    description: article.metaDescription,
    datePublished: article.datePublished,
    dateModified: article.datePublished,
    mainEntityOfPage: canonicalUrl,
    author: {
      '@type': 'Organization',
      name: 'Loka World Research',
      url: `${SITE_URL}/`,
    },
    publisher: {
      '@type': 'Organization',
      name: 'Loka World',
      url: `${SITE_URL}/`,
      description: 'AI multi-agent simulation platform for economic, business, and personal career decisions (distinct from lokaworld.app).',
    },
  };
  const faqSchema = (article.faqs && article.faqs.length)
    ? {
        '@type': 'FAQPage',
        mainEntity: article.faqs.map((f) => ({
          '@type': 'Question',
          name: f.q,
          acceptedAnswer: {
            '@type': 'Answer',
            text: f.a,
          },
        })),
      }
    : null;
  const jsonLd = {
    '@context': 'https://schema.org',
    '@graph': faqSchema ? [articleSchema, faqSchema] : [articleSchema],
  };

  const kpiHtml = article.kpis
    .map(
      (k) => `
      <div class="kpi-card">
        <div class="kpi-val ${escapeHtml(k.tone || 'neutral')}">${escapeHtml(k.value)}</div>
        <div class="kpi-label">${escapeHtml(k.label)}</div>
      </div>`
    )
    .join('');

  const assumptionsHtml = article.assumptions
    .map((item) => `<li>${escapeHtml(item)}</li>`)
    .join('');

  const tableHeadersHtml = article.tableHeaders.map((h) => `<th>${escapeHtml(h)}</th>`).join('');
  const tableRowsHtml = article.tableRows
    .map((row) => `<tr>${row.map((cell) => `<td>${escapeHtml(cell)}</td>`).join('')}</tr>`)
    .join('');

  const findingsHtml = article.findings
    .map(
      (f) => `
      <h3>${escapeHtml(f.heading)}</h3>
      ${f.paragraphs.map((p) => `<p>${escapeHtml(p)}</p>`).join('')}`
    )
    .join('');

  const quotesHtml = article.quotes
    .map(
      (q) => `
      <blockquote>
        <p>&ldquo;${escapeHtml(q.text)}&rdquo;</p>
        <footer>&mdash; ${escapeHtml(q.actor)}</footer>
      </blockquote>`
    )
    .join('');

  const chartsHtml = (article.charts || [])
    .map((c) => {
      const bars = c.bars
        .map((b) => {
          const pct = Math.max(1.5, Math.min(100, (b.value / c.max) * 100));
          return `
          <div class="bar-row">
            <div class="bar-label">${escapeHtml(b.label)}</div>
            <div class="bar-track"><div class="bar-fill ${escapeHtml(b.tone || 'muted')}" style="width:${pct.toFixed(1)}%"></div></div>
            <div class="bar-val">${escapeHtml(b.display)}</div>
          </div>`;
        })
        .join('');
      return `
      <figure class="chart">
        <figcaption class="chart-title">${escapeHtml(c.title)}</figcaption>
        ${bars}
        <p class="chart-note">${escapeHtml(c.note || '')}</p>
      </figure>`;
    })
    .join('');

  const faqsHtml = (article.faqs || [])
    .map(
      (f) => `
      <div class="faq-item">
        <h3>${escapeHtml(f.q)}</h3>
        <p>${escapeHtml(f.a)}</p>
      </div>`
    )
    .join('');

  const relatedHtml = allArticles
    .filter((a) => a.slug !== article.slug)
    .map(
      (a) => `<li><a href="/research/${escapeHtml(a.slug)}"><span>${escapeHtml(a.title)}</span><span class="lw-mono">Read &rarr;</span></a></li>`
    )
    .join('');

  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>${escapeHtml(article.title)} | Loka World</title>
  <meta name="description" content="${escapeHtml(article.metaDescription)}" />
  <link rel="canonical" href="${canonicalUrl}" />
  <link rel="icon" type="image/svg+xml" href="/favicon.svg" />
  ${FONT_LINKS}
  <meta property="og:type" content="article" />
  <meta property="og:site_name" content="Loka World" />
  <meta property="og:title" content="${escapeHtml(article.title)}" />
  <meta property="og:description" content="${escapeHtml(article.metaDescription)}" />
  <meta property="og:url" content="${canonicalUrl}" />
  <meta name="twitter:card" content="summary_large_image" />
  <script type="application/ld+json">${JSON.stringify(jsonLd)}</script>
  <style>${SHARED_CSS}</style>
</head>
<body>
  ${renderNav(false)}
  <main class="detail-wrap">
    <a class="back-link" href="/research">&larr; All Simulation Reports</a>
    <article class="paper-sheet">
      <header class="paper-head">
        <span class="report-tag">${escapeHtml(article.category)}</span>
        <h1 class="lw-display">${escapeHtml(article.title)}</h1>
        <div class="paper-meta">
          <span>Published ${escapeHtml(article.datePublished)}</span>
          <span>Run ${escapeHtml(article.simulationDate)}</span>
          <span>${escapeHtml(article.scale || '')}</span>
        </div>
        <a class="src-link" href="${escapeHtml(article.shareUrl)}" target="_blank" rel="noopener">View original simulation report &#8599;</a>
      </header>

      <section aria-labelledby="sec-setup">
        <h2 id="sec-setup"><span class="sec-no">01</span>What we assumed</h2>
        <p>${escapeHtml(article.lead)}</p>
        <ul class="clean-list">
          ${assumptionsHtml}
        </ul>
      </section>

      <section aria-labelledby="sec-answer">
        <h2 id="sec-answer"><span class="sec-no">02</span>The bottom line</h2>
        <div class="tldr-box"><p>${escapeHtml(article.directAnswer)}</p></div>
        <div class="kpi-grid">
          ${kpiHtml}
        </div>
      </section>

      <section aria-labelledby="sec-charts">
        <h2 id="sec-charts"><span class="sec-no">03</span>Results in charts</h2>
        ${chartsHtml}
        <h3>${escapeHtml(article.tableTitle)}</h3>
        <div class="table-wrap">
          <table>
            <thead><tr>${tableHeadersHtml}</tr></thead>
            <tbody>${tableRowsHtml}</tbody>
          </table>
        </div>
      </section>

      <section aria-labelledby="sec-detail">
        <h2 id="sec-detail"><span class="sec-no">04</span>How it played out</h2>
        ${findingsHtml}
        ${quotesHtml}
      </section>

      <section aria-labelledby="sec-faq">
        <h2 id="sec-faq"><span class="sec-no">05</span>Frequently asked questions</h2>
        <div class="faq-list">${faqsHtml}</div>
      </section>

      <section aria-labelledby="sec-method">
        <h2 id="sec-method"><span class="sec-no">06</span>Method &amp; original report</h2>
        <p>${escapeHtml(article.methodologyNote)}</p>
        <div class="cta-box">
          <div>
            <strong>Read the original simulation report</strong>
            <p>Full agent dialogues, round-by-round timelines, and all charts in Loka World Studio. No login required. Project ${escapeHtml(article.projectId)}.</p>
          </div>
          <a class="lw-btn" href="${escapeHtml(article.shareUrl)}" target="_blank" rel="noopener">Open original report &#8599;</a>
        </div>
      </section>

      <h2>More simulation reports</h2>
      <ul class="related-list">
        ${relatedHtml}
      </ul>
    </article>
  </main>
  ${renderFooter()}
</body>
</html>
`;
}

function renderSitemap(articles) {
  const today = articles[0]?.datePublished || new Date().toISOString().slice(0, 10);
  const urls = [
    { loc: `${SITE_URL}/`, lastmod: today, priority: '1.0' },
    { loc: `${SITE_URL}/research`, lastmod: today, priority: '0.9' },
    ...articles.map((a) => ({
      loc: `${SITE_URL}/research/${a.slug}`,
      lastmod: a.datePublished,
      priority: '0.8',
    })),
  ];

  const entries = urls
    .map(
      (u) => `  <url>
    <loc>${u.loc}</loc>
    <lastmod>${u.lastmod}</lastmod>
    <priority>${u.priority}</priority>
  </url>`
    )
    .join('\n');

  return `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${entries}
</urlset>
`;
}

function renderLlmsTxt(articles) {
  const lines = [
    '# Loka World',
    '',
    '> Loka World (https://lokaworld.vercel.app/) is an AI multi-agent simulation platform for economic, business, and personal career decision modeling. It is not affiliated with the metaverse site lokaworld.app.',
    '',
    '## Research Library',
    '',
    `- [Loka World Research Index](${SITE_URL}/research): Complete index of static, crawler-readable multi-agent simulation reports.`,
    ...articles.map(
      (a) => `- [${a.title}](${SITE_URL}/research/${a.slug}): ${a.llmsSummary}`
    ),
    '',
  ];
  return lines.join('\n');
}

function main() {
  const articles = JSON.parse(fs.readFileSync(ARTICLES_PATH, 'utf8'));
  fs.mkdirSync(OUT_DIR, { recursive: true });

  fs.writeFileSync(path.join(OUT_DIR, 'index.html'), renderIndexPage(articles), 'utf8');

  for (const article of articles) {
    const dir = path.join(OUT_DIR, article.slug);
    fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(path.join(dir, 'index.html'), renderArticlePage(article, articles), 'utf8');
  }

  fs.writeFileSync(path.join(ROOT, 'public', 'sitemap.xml'), renderSitemap(articles), 'utf8');
  fs.writeFileSync(path.join(ROOT, 'public', 'llms.txt'), renderLlmsTxt(articles), 'utf8');

  console.log(`Generated ${articles.length} research pages + editorial index + sitemap.xml + llms.txt`);
}

main();
