// Normalises the two report shapes the engine-benchmark page can show into one
// structure the viewer renders:  { title, subtitle, meta, sections:[{num,title,body}] }
//
//  · 'inline' — the LokaWorld report already bundled with the app
//               (src/data/reports/*.js: sections[].body is HTML)
//  · 'md'     — a MiroFish report fetched from public/reports/ at open time
//
// Keeping the MiroFish reports as static assets rather than bundled modules
// means adding a run is a file copy, and 70KB of report prose stays out of the
// main chunk.

import worldCup2026Report from '../data/reports/world-cup-2026.js';

const INLINE = { 'loka-worldcup': worldCup2026Report };

const esc = (s) => String(s == null ? '' : s)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

// Deliberately small markdown subset — the MiroFish reports only use headings,
// blockquotes, bold, lists and paragraphs. A general parser would be a bigger
// dependency than the content justifies.
function inlineMd(s) {
  return esc(s)
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[\s(])\*([^*\n]+)\*/g, '$1<em>$2</em>');
}

function mdToSections(md) {
  const lines = md.replace(/\r\n/g, '\n').split('\n');
  const out = [];
  let docTitle = '';
  let docSub = '';
  let cur = null;
  let buf = [];
  let inList = false;

  const closeList = () => { if (inList) { buf.push('</ul>'); inList = false; } };
  const flush = () => {
    closeList();
    if (cur) { cur.body = buf.join('\n'); out.push(cur); }
    buf = [];
  };

  for (const raw of lines) {
    const line = raw.trimEnd();

    if (/^#\s+/.test(line)) {                        // document title
      docTitle = line.replace(/^#\s+/, '').trim();
      continue;
    }
    if (/^##\s+/.test(line)) {                       // section
      flush();
      cur = { num: String(out.length + 1), title: line.replace(/^##\s+/, '').trim(), body: '' };
      continue;
    }
    if (/^---+$/.test(line)) { continue; }

    if (!cur) {                                      // pre-section lede
      if (/^>\s?/.test(line)) docSub = docSub || line.replace(/^>\s?/, '').trim();
      continue;
    }

    if (/^>\s?/.test(line)) {
      closeList();
      buf.push(`<blockquote>${inlineMd(line.replace(/^>\s?/, ''))}</blockquote>`);
    } else if (/^[-*]\s+/.test(line)) {
      if (!inList) { buf.push('<ul>'); inList = true; }
      buf.push(`<li>${inlineMd(line.replace(/^[-*]\s+/, ''))}</li>`);
    } else if (!line.trim()) {
      closeList();
    } else {
      closeList();
      buf.push(`<p>${inlineMd(line)}</p>`);
    }
  }
  flush();
  return { docTitle, docSub, sections: out };
}

const cache = new Map();

export async function loadEngineReport(entry) {
  if (cache.has(entry.id)) return cache.get(entry.id);

  let doc;
  if (entry.src === 'inline') {
    const r = INLINE[entry.id];
    if (!r) throw new Error(`No inline report registered for ${entry.id}`);
    doc = {
      title: r.title || entry.label,
      subtitle: r.subtitle || '',
      meta: [r.date, r.model].filter(Boolean).join(' · '),
      sections: (r.sections || []).map(s => ({ num: s.num, title: s.title, body: s.body })),
    };
  } else {
    // Vite serves public/ from the base URL; import.meta.env.BASE_URL keeps a
    // sub-path deployment working.
    const base = (import.meta.env && import.meta.env.BASE_URL) || '/';
    const res = await fetch(`${base}${entry.path}`.replace(/([^:])\/\//g, '$1/'));
    if (!res.ok) throw new Error(`Could not load ${entry.path} (${res.status})`);
    const md = await res.text();
    const parsed = mdToSections(md);
    // These reports emit their title and headings in Chinese. The page is
    // English throughout, and a stray Chinese heading reads as a rendering
    // fault rather than as a property of the source — so headings are
    // presented in English and the substitution is stated in the viewer note.
    const en = entry.enSections || [];
    doc = {
      title: entry.enTitle || parsed.docTitle || entry.label,
      subtitle: entry.enSubtitle || parsed.docSub || '',
      meta: entry.meta || '',
      sections: parsed.sections.map((s, i) => ({ ...s, title: en[i] || s.title })),
    };
  }
  doc.note = entry.viewerNote || '';

  cache.set(entry.id, doc);
  return doc;
}
