// Converts the design-canvas LokaWorld prototypes (*.dc.html) into pages that
// run under Vite at /prototypes/lokaworld*/.
//
//   node scripts/convert_dc_prototypes.mjs v5          # one set
//   node scripts/convert_dc_prototypes.mjs v1 v2 v4 v5  # several
//
// The .dc.html files expect the canvas runtime (support.js) which isn't
// shipped with them; prototypes/lokaworld/support.js is our stand-in. For each
// page this script:
//   - swaps the runtime <script> for ours (as a module) and hides <x-dc> until boot;
//   - links world-fixes.css (+ any per-set extras) on world pages;
//   - parks SVG geometry bound to {{...}} under dc-attr-* (the browser would
//     reject "{{l.d}}" as a path before the runtime renders it);
//   - renames table tags inside the template to dc-* (a real <table> makes the
//     HTML parser hoist <sc-for> out of <tbody>, leaving its rows empty);
//   - rewrites every Xxx.dc.html page name (hrefs and script strings) to the
//     converted file names, keeping #hash suffixes; unknown names fail loudly.
//
// Sources live in lokaworld-prototype*/ at the repo root; run from the repo root.
// After converting v5, rebuild the plain-language variant:
//   node prototypes/lokaworld-v5-lite/build.mjs

import fs from 'node:fs';
import path from 'node:path';

const SETS = {
  v1: {
    src: 'lokaworld-prototype/lokaworld-prototype/pages',
    dst: 'prototypes/lokaworld',
    runtime: './support.js',
    pages: {
      '01B-world-iceblue.dc.html': 'world.html',
      '02-org-archive.dc.html': 'org.html',
      '03-create.dc.html': 'create.html',
      '04-share-poster.dc.html': 'poster.html',
      '05-exchange.dc.html': 'exchange.html',
    },
  },
  v2: {
    src: 'lokaworld-prototype-v2/lokaworld-prototype-v2/pages',
    dst: 'prototypes/lokaworld-v2',
    runtime: '../lokaworld/support.js',
    pages: {
      '01-world.dc.html': 'world.html',
      '02-exchange.dc.html': 'exchange.html',
      '03-org-archive.dc.html': 'org.html',
      '04-create.dc.html': 'create.html',
      '05-share-poster.dc.html': 'poster.html',
    },
  },
  v4: {
    src: 'lokaworld-prototype-v4/lokaworld-prototype-v4/pages',
    dst: 'prototypes/lokaworld-v4',
    runtime: '../lokaworld/support.js',
    // v4's bottom tray flickers on hover; tray-hover.js debounces it (v5 fixed it upstream)
    extras: { 'world.html': ['./tray-hover.js'] },
    pages: {
      '01-world.dc.html': 'world.html',
      '02-exchange.dc.html': 'exchange.html',
      '03-org-archive.dc.html': 'org.html',
      '04-create.dc.html': 'create.html',
      '05-share-poster.dc.html': 'poster.html',
    },
  },
  v5: {
    src: 'lokaworld-prototype-v5/lokaworld-prototype-v5/pages',
    dst: 'prototypes/lokaworld-v5',
    runtime: '../lokaworld/support.js',
    pages: {
      '01-world-ai-economy.dc.html': 'world.html',
      '02-exchange.dc.html': 'exchange.html',
      '03-org-archive.dc.html': 'org.html',
      '04-me.dc.html': 'me.html',
      '05-share-poster.dc.html': 'poster.html',
    },
  },
};

// Page names the prototypes link to, across versions.
const LINKS = {
  'MainAI.dc.html': 'world.html',
  'MainLoop.dc.html': 'world.html',
  'MainClean.dc.html': 'world.html',
  'MainNTE.dc.html': 'world.html',
  'Me.dc.html': 'me.html',
  'Exchange.dc.html': 'exchange.html',
  'Org.dc.html': 'org.html',
  'Designer.dc.html': 'create.html',
};

const TABLE_TAGS = /<(\/?)(table|caption|colgroup|col|thead|tbody|tfoot|tr|th|td)(?=[\s>/])/g;

function convert(html, set, src, dst) {
  const before = html;
  html = html.replace(
    '<script src="./support.js"></script>',
    `<style>x-dc{display:none}</style>\n<script type="module" src="${set.runtime}"></script>`,
  );
  if (html === before) throw new Error('support.js tag not found in ' + src);

  const extras = [...((set.extras || {})[dst] || [])];
  if (dst === 'world.html') extras.unshift(set.runtime.replace('support.js', 'world-fixes.css'));
  for (const extra of extras.reverse()) {
    const tag = extra.endsWith('.css') ? `<link rel="stylesheet" href="${extra}">` : `<script type="module" src="${extra}"></script>`;
    html = html.replace('</script>', `</script>\n${tag}`);
  }

  html = html.replace(/ (d|points|viewBox|cx|cy|r|x|y|x1|y1|x2|y2|width|height|transform)="(\{\{[^"]*)"/g, ' dc-attr-$1="$2"');

  // only inside the template; nothing outside <x-dc> uses tables
  html = html.replace(/(<x-dc>)([\s\S]*?)(<\/x-dc>)/, (m, open, body, close) => open + body.replace(TABLE_TAGS, '<$1dc-$2') + close);

  html = html.replace(/\b(\w+)\.dc\.html/g, (m) => {
    const to = LINKS[m];
    if (!to) throw new Error(`unmapped page link in ${src}: ${m}`);
    return to;
  });
  return html;
}

const names = process.argv.slice(2);
if (!names.length || names.some((n) => !SETS[n])) {
  console.error('usage: node scripts/convert_dc_prototypes.mjs <' + Object.keys(SETS).join('|') + '> ...');
  process.exit(1);
}
for (const name of names) {
  const set = SETS[name];
  fs.mkdirSync(set.dst, { recursive: true });
  for (const [src, dst] of Object.entries(set.pages)) {
    const html = convert(fs.readFileSync(path.join(set.src, src), 'utf8'), set, src, dst);
    fs.writeFileSync(path.join(set.dst, dst), html);
    console.log(src, '->', path.join(set.dst, dst));
  }
}
