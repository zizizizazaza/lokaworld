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

const SHARED_CSS = `
  :root {
    --bg: #ffffff;
    --surface: #f8fafc;
    --border: #e2e8f0;
    --text: #0f172a;
    --muted: #475569;
    --accent: #1d4ed8;
    --accent-soft: #eff6ff;
    --warn: #b45309;
    --warn-soft: #fffbeb;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    color: var(--text);
    background: var(--bg);
    line-height: 1.72;
    font-size: 16px;
  }
  header.site-bar {
    border-bottom: 1px solid var(--border);
    padding: 14px 24px;
    background: #ffffff;
  }
  .site-bar-inner {
    max-width: 860px;
    margin: 0 auto;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 16px;
    flex-wrap: wrap;
    font-size: 14px;
  }
  .brand { font-weight: 700; color: var(--text); text-decoration: none; letter-spacing: -0.01em; }
  .nav-links { display: flex; gap: 18px; }
  .nav-links a { color: var(--muted); text-decoration: none; font-weight: 500; }
  .nav-links a:hover { color: var(--accent); }
  main { max-width: 860px; margin: 0 auto; padding: 40px 24px 72px; }
  .eyebrow {
    font-size: 12px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--accent);
    margin: 0 0 10px;
  }
  h1 { font-size: 32px; line-height: 1.24; letter-spacing: -0.02em; margin: 0 0 16px; }
  .lead { font-size: 18px; color: var(--muted); margin: 0 0 24px; }
  .meta {
    display: flex;
    flex-wrap: wrap;
    gap: 14px;
    font-size: 13px;
    color: var(--muted);
    padding-bottom: 20px;
    border-bottom: 1px solid var(--border);
    margin-bottom: 28px;
  }
  .tldr {
    background: var(--accent-soft);
    border-left: 4px solid var(--accent);
    padding: 18px 20px;
    border-radius: 0 8px 8px 0;
    margin: 24px 0 32px;
  }
  .tldr h2 { margin: 0 0 8px; font-size: 15px; color: var(--accent); text-transform: uppercase; letter-spacing: 0.04em; border: none; padding: 0; }
  .tldr p { margin: 0; }
  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 14px;
    margin: 24px 0 32px;
  }
  .kpi-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 16px;
  }
  .kpi-val { font-size: 24px; font-weight: 800; line-height: 1.2; margin-bottom: 6px; }
  .kpi-val.accent { color: var(--accent); }
  .kpi-val.warn { color: var(--warn); }
  .kpi-label { font-size: 13px; color: var(--muted); line-height: 1.45; }
  h2 {
    font-size: 22px;
    margin: 38px 0 14px;
    padding-top: 10px;
    border-top: 1px solid var(--border);
    letter-spacing: -0.01em;
  }
  h3 { font-size: 18px; margin: 24px 0 8px; }
  .table-wrap { overflow-x: auto; margin: 18px 0 28px; }
  table { width: 100%; border-collapse: collapse; font-size: 14px; }
  th, td { border: 1px solid var(--border); padding: 10px 12px; text-align: left; vertical-align: top; }
  th { background: var(--surface); font-weight: 700; }
  ul.clean-list { padding-left: 20px; margin: 12px 0 20px; }
  ul.clean-list li { margin-bottom: 8px; }
  blockquote {
    margin: 16px 0;
    padding: 14px 18px;
    background: var(--surface);
    border-left: 3px solid #94a3b8;
    border-radius: 0 8px 8px 0;
  }
  blockquote p { margin: 0 0 6px; font-style: italic; }
  blockquote footer { font-size: 13px; color: var(--muted); }
  .cta-box {
    margin: 36px 0;
    padding: 22px 24px;
    background: #0f172a;
    color: #f8fafc;
    border-radius: 12px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 18px;
    flex-wrap: wrap;
  }
  .cta-box p { margin: 4px 0 0; color: #cbd5e1; font-size: 14px; }
  .cta-btn {
    display: inline-block;
    background: #3b82f6;
    color: #ffffff;
    text-decoration: none;
    font-weight: 600;
    padding: 10px 18px;
    border-radius: 8px;
    font-size: 14px;
    white-space: nowrap;
  }
  .cta-btn:hover { background: #2563eb; }
  .card-list { display: grid; gap: 20px; margin-top: 28px; }
  .research-card {
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 22px 24px;
    background: #ffffff;
  }
  .research-card h2 { margin: 6px 0 10px; padding: 0; border: none; font-size: 20px; }
  .research-card h2 a { color: var(--text); text-decoration: none; }
  .research-card h2 a:hover { color: var(--accent); }
  .card-meta { font-size: 13px; color: var(--muted); margin-bottom: 10px; }
  .related-links { display: grid; gap: 10px; padding-left: 0; list-style: none; }
  .related-links a { color: var(--accent); text-decoration: none; font-weight: 600; }
  .related-links a:hover { text-decoration: underline; }
  footer.page-footer {
    margin-top: 48px;
    padding-top: 22px;
    border-top: 1px solid var(--border);
    font-size: 13px;
    color: var(--muted);
  }
  @media (max-width: 640px) {
    h1 { font-size: 25px; }
    main { padding: 28px 16px 56px; }
  }
`;

function renderHeader() {
  return `
  <header class="site-bar">
    <div class="site-bar-inner">
      <a class="brand" href="/">Loka World</a>
      <nav class="nav-links" aria-label="Primary">
        <a href="/">Platform</a>
        <a href="/research">Research Library</a>
      </nav>
    </div>
  </header>`;
}

function renderFooter() {
  return `
  <footer class="page-footer">
    <p><strong>About Loka World:</strong> Loka World (<a href="${SITE_URL}/">lokaworld.vercel.app</a>) is an AI multi-agent simulation platform for modeling economic, business, and personal career decisions. It is an independent research and simulation platform and is not affiliated with the metaverse site lokaworld.app.</p>
    <p>&copy; 2026 Loka World Research &middot; <a href="/research">All Simulation Reports</a> &middot; <a href="/llms.txt">llms.txt</a></p>
  </footer>`;
}

function renderArticlePage(article, allArticles) {
  const canonicalUrl = `${SITE_URL}/research/${article.slug}`;
  const jsonLd = {
    '@context': 'https://schema.org',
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

  const relatedHtml = allArticles
    .filter((a) => a.slug !== article.slug)
    .map(
      (a) => `<li><a href="/research/${escapeHtml(a.slug)}">${escapeHtml(a.title)}</a></li>`
    )
    .join('');

  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>${escapeHtml(article.title)} | Loka World Research</title>
  <meta name="description" content="${escapeHtml(article.metaDescription)}" />
  <link rel="canonical" href="${canonicalUrl}" />
  <link rel="icon" type="image/svg+xml" href="/favicon.svg" />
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
  ${renderHeader()}
  <main>
    <article>
      <p class="eyebrow">Loka World Research &middot; ${escapeHtml(article.category)}</p>
      <h1>${escapeHtml(article.title)}</h1>
      <p class="lead">${escapeHtml(article.lead)}</p>
      <div class="meta">
        <span><strong>Published:</strong> ${escapeHtml(article.datePublished)}</span>
        <span><strong>Simulation Run:</strong> ${escapeHtml(article.simulationDate)}</span>
        <span><strong>Project ID:</strong> <code>${escapeHtml(article.projectId)}</code></span>
      </div>

      <section class="tldr" aria-label="Direct Answer">
        <h2>Key Takeaway</h2>
        <p>${escapeHtml(article.directAnswer)}</p>
      </section>

      <section class="kpi-grid" aria-label="Headline Metrics">
        ${kpiHtml}
      </section>

      <h2>${escapeHtml(article.tableTitle)}</h2>
      <div class="table-wrap">
        <table>
          <thead><tr>${tableHeadersHtml}</tr></thead>
          <tbody>${tableRowsHtml}</tbody>
        </table>
      </div>

      <h2>Simulation Setup &amp; Explicit Boundaries</h2>
      <ul class="clean-list">
        ${assumptionsHtml}
      </ul>

      <h2>Key Mechanisms &amp; Findings</h2>
      ${findingsHtml}

      <h2>Representative Voices from the Multi-Agent Simulation</h2>
      ${quotesHtml}

      <section class="cta-box" aria-label="Interactive Report">
        <div>
          <strong>Explore the Full Interactive Simulation</strong>
          <p>Inspect agent dialogues, timeline charts, and assumptions inside Loka World Studio (no login required).</p>
        </div>
        <a class="cta-btn" href="${escapeHtml(article.shareUrl)}" target="_blank" rel="noopener">Open Interactive Report &rarr;</a>
      </section>

      <h2>Methodology &amp; Scope Disclosure</h2>
      <p>${escapeHtml(article.methodologyNote)}</p>

      <h2>More Research from Loka World</h2>
      <ul class="related-links">
        ${relatedHtml}
      </ul>
    </article>
    ${renderFooter()}
  </main>
</body>
</html>
`;
}

function renderIndexPage(articles) {
  const canonicalUrl = `${SITE_URL}/research`;
  const jsonLd = {
    '@context': 'https://schema.org',
    '@type': 'CollectionPage',
    name: 'Loka World Research — Multi-Agent Simulation Reports',
    url: canonicalUrl,
    description: 'Public multi-agent and Monte Carlo simulation studies by Loka World (lokaworld.vercel.app) covering solo businesses, AI labor markets, and career strategy.',
    publisher: {
      '@type': 'Organization',
      name: 'Loka World',
      url: `${SITE_URL}/`,
    },
  };

  const cardsHtml = articles
    .map(
      (a) => `
      <article class="research-card">
        <p class="eyebrow">${escapeHtml(a.category)}</p>
        <h2><a href="/research/${escapeHtml(a.slug)}">${escapeHtml(a.title)}</a></h2>
        <div class="card-meta">Published ${escapeHtml(a.datePublished)} &middot; Project <code>${escapeHtml(a.projectId)}</code></div>
        <p>${escapeHtml(a.directAnswer)}</p>
        <p><a href="/research/${escapeHtml(a.slug)}" style="color:var(--accent);font-weight:600;text-decoration:none;">Read full study &rarr;</a></p>
      </article>`
    )
    .join('');

  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Research Library | Loka World — Multi-Agent Simulation Studies</title>
  <meta name="description" content="Public multi-agent and Monte Carlo simulation reports by Loka World (lokaworld.vercel.app) on solo digital businesses, AI engineering labor markets, and career resilience." />
  <link rel="canonical" href="${canonicalUrl}" />
  <link rel="icon" type="image/svg+xml" href="/favicon.svg" />
  <meta property="og:type" content="website" />
  <meta property="og:site_name" content="Loka World" />
  <meta property="og:title" content="Loka World Research Library" />
  <meta property="og:description" content="Multi-agent simulation reports with explicit assumptions, outcome tables, and interactive Loka World Studio links." />
  <meta property="og:url" content="${canonicalUrl}" />
  <script type="application/ld+json">${JSON.stringify(jsonLd)}</script>
  <style>${SHARED_CSS}</style>
</head>
<body>
  ${renderHeader()}
  <main>
    <p class="eyebrow">Loka World Research</p>
    <h1>Multi-Agent Simulation Research Library</h1>
    <p class="lead">Transparent, quantitative simulation studies built in Loka World (<code>lokaworld.vercel.app</code>) using hundreds of autonomous market actors and thousands of Monte Carlo trajectories. Every report discloses its starting assumptions, comparison tables, and a direct link to the interactive simulation.</p>
    <section class="card-list" aria-label="Published Studies">
      ${cardsHtml}
    </section>
    ${renderFooter()}
  </main>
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

  console.log(`Generated ${articles.length} research pages + index + sitemap.xml + llms.txt`);
}

main();
