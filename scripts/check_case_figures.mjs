// Cross-check every hand-curated figure on a case page against that case's
// generated report body. Catches the failure mode that bit us repeatedly: a
// report gets rebuilt from a new run, but the curated hero/KPI/OUTPUT text
// still quotes the previous run's numbers, so the page contradicts the report
// a reader can open one scroll further down.
//
//   node scripts/check_case_figures.mjs
//
// Exit code 1 if any visible case has a curated figure absent from its report.
// See docs/case_production.md step 6.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const REPO = path.dirname(path.dirname(fileURLToPath(import.meta.url)));

// Figures are written for humans and generated for machines, so the same value
// appears as "2.3–3.1pp" in a KPI and "2.3-3.1 percentage points" in prose.
// Normalise both sides before comparing or every case reports false positives.
const norm = (t) => String(t ?? '')
  .replace(/<[^>]+>/g, ' ')
  .replace(/,/g, '')
  .replace(/[–—]/g, '-')
  .replace(/\bbillion\b/gi, 'B')
  .replace(/\bmillion\b/gi, 'M')
  .replace(/\btrillion\b/gi, 'T')
  .replace(/percentage points?/gi, 'pp')
  .replace(/per cent|percent/gi, '%')
  .replace(/[¥$]/g, '')
  .replace(/\s+/g, '')
  // A KPI reads "187-234K" where the report prose spells out "187,000-234,000".
  // Same value, so expand the K-suffixed range rather than reporting a mismatch.
  // No \b after the K — whitespace is already stripped, so the next character is
  // usually a letter and a word boundary would never match.
  .replace(/(\d+)-(\d+)K/g, (_m, a, b) => `${a}000-${b}000`);

// Ranges only. Single values ("61%", "USD 264B") match too loosely to be a
// useful signal — a bare "61" appears in dates, counts and citations.
const RANGE_RE = /[\d][\d.]*-[\d][\d.]*(?:%|pp|B|M|K|GW|TWh|T)?/g;

// Tokens that legitimately differ from the report body: quarter/year fragments
// the tokeniser mistakes for ranges ("Q3-2023" → "3-2023").
const IGNORE = new Set(['4-2021', '3-2023', '2022-2026']);

const landing = fs.readFileSync(path.join(REPO, 'src/screens/landing.js'), 'utf8');
const cards = eval(
  '[' + landing.match(/export const USE_CASES = \[([\s\S]*?)\n\];/)[1] + ']'
);

const demosUrl = new URL('../src/data/use_case_demos.js', import.meta.url);
const mod = await import(demosUrl);
const demos = mod.USE_CASE_DEMOS || mod.default;

let failed = 0;
for (const card of cards.filter((c) => !c.hidden)) {
  const demo = demos[card.i];
  if (!demo) continue;
  const o = demo.outcome || {};
  const dist = o.distribution || {};
  const report = norm((demo.report?.sections || []).map((s) => s.body).join(' '));
  const curated = [
    card.output, card.scenario, demo.heroFinding,
    o.conclusion, o.headline, o.exhibitNote,
    ...(o.kpis || []).flatMap((k) => [k.value, k.sub]),
    ...(o.details || []),
    ...(o.findings || []).map((f) => f.body),
    ...(dist.winners || []), ...(dist.losers || []),
    ...(demo.hero || []).map((h) => h.num),
  ].join(' # ');

  const tokens = [...new Set(norm(curated).match(RANGE_RE) || [])];
  const missing = tokens.filter((t) => !IGNORE.has(t) && !report.includes(t));
  if (missing.length) failed++;
  const mark = missing.length ? 'FAIL' : ' ok ';
  console.log(
    `[${mark}] i:${String(card.i).padStart(2)} ${(demo.id || '').padEnd(22)}`
    + (missing.length ? `missing from report: ${missing.join(', ')}` : '')
  );
}

console.log(
  failed
    ? `\n${failed} case(s) quote figures their report does not contain.`
    : '\nAll visible cases consistent with their reports.'
);
process.exit(failed ? 1 : 0);
