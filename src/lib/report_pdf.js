// Page-sliced PDF export of a report DOM node — adapted from the #report
// page's inline exporter. html2pdf-style single-canvas rendering breaks on
// long reports (the whole document rasterized at scale 2 exceeds the
// browser's max canvas size → every page comes out blank), so this renders
// page-by-page: pick block-boundary cut lines, one html2canvas pass per page,
// assemble with jsPDF.

let _busy = false;

/**
 * @param {HTMLElement} sourceEl  the report document node to export
 * @param {string} title          report title → PDF filename
 * @param {string[]} stripSelectors  on-screen-only chrome to remove from the print clone
 * @param {HTMLElement|null} labelEl  button label to narrate progress into
 * @param {string} restoreLabel   label text to restore after success
 */
export async function downloadElementAsPdf({
  sourceEl, title, stripSelectors = [], labelEl = null, restoreLabel = 'Download PDF',
}) {
  // Re-entrancy guard — `disabled` stops user clicks but not programmatic
  // events, and a second call would start a whole parallel render.
  if (_busy || !sourceEl) return false;
  _busy = true;
  const prevLabel = labelEl ? labelEl.textContent : null;
  if (labelEl) labelEl.textContent = 'Generating PDF…';
  // Hidden clone so we can strip on-screen-only chrome without disturbing
  // the live document the user is reading.
  const clone = sourceEl.cloneNode(true);
  clone.querySelectorAll('details.report-appendix').forEach(appendix => { appendix.open = true; });
  if (stripSelectors.length) {
    clone.querySelectorAll(stripSelectors.join(',')).forEach((n) => n.remove());
  }
  // Cross-origin source favicons (Google/gstatic) can't load under CORS
  // during capture — they only taint the canvas and spam the console.
  clone.querySelectorAll('img').forEach((img) => {
    const src = img.getAttribute('src') || '';
    if (/google\.com\/s2\/favicons|gstatic\.com\/faviconV2/.test(src)) img.remove();
  });
  // Inline charts draw onto a <canvas> (or an ECharts <canvas>/<svg>) at
  // runtime. cloneNode copies the element but NOT the bitmap, so a cloned chart
  // rasterizes blank — and the previous fix for that was to DELETE every chart
  // before capture, which is why exported PDFs contained no figures at all
  // while the on-screen report showed them.
  //
  // The bitmap does exist: it is on the live node the user is looking at. So
  // walk the live charts and the cloned charts in parallel (cloneNode preserves
  // document order, so index i matches) and swap each clone for a flat <img> of
  // its live pixels. Anything that cannot be snapshotted still gets removed
  // rather than left as an empty box.
  // BOTH container classes, in one selector so the live/clone index pairing
  // stays aligned. report.js hydrates two different kinds of figure:
  //   .inline-chart   — [[chart:xxx]] placeholders, canvas renderers
  //   .inline-exhibit — data-exhibit JSON, mounted by renderExhibit() as an
  //                     ECharts canvas nested in a .inline-chart__ec div
  // The first version of this fix matched only .inline-chart, so exhibits — the
  // titled, legended, multi-series figures that carry most of a report's real
  // charts — were still deleted, and the PDF still came out with none.
  const FIG = '.inline-chart, .inline-exhibit';
  const liveCharts = sourceEl.querySelectorAll(FIG);
  const cloneCharts = clone.querySelectorAll(FIG);
  // Instrumented on purpose. Two rounds of this fix looked correct and still
  // shipped a figureless PDF, so the export now says out loud what it found:
  // read `window.__lokaPdfFigures` (or the console) after a download to see how
  // many figures were located, how many were snapshotted, and why any failed.
  const figLog = { found: cloneCharts.length, live: liveCharts.length, ok: 0, failed: [] };
  clone.querySelectorAll(FIG).forEach((chartEl, i) => {
    const live = liveCharts[i];
    let dataUrl = '';
    let w = 0;
    let h = 0;
    let why = '';
    try {
      const canvas = live && live.querySelector('canvas');
      if (!live) why = 'no matching live element at this index';
      else if (!canvas) why = `live has no <canvas> (children: ${[...live.children].map(n => n.className || n.tagName).join('|') || 'none'})`;
      else if (!canvas.width || !canvas.height) why = `canvas is ${canvas.width}x${canvas.height}`;
      if (canvas && canvas.width && canvas.height) {
        dataUrl = canvas.toDataURL('image/png');
        // CSS box, not the backing store: echarts renders at devicePixelRatio,
        // so canvas.width can be 2x the laid-out width and the image would
        // print at double size.
        const r = canvas.getBoundingClientRect();
        w = Math.round(r.width) || canvas.width;
        h = Math.round(r.height) || canvas.height;
      } else if (live) {
        // SVG renderer path: serialise the vector and hand it over as a data
        // URI. html2canvas rasterises an <img> with an SVG source fine, where a
        // cloned live <svg> can lose its computed styles.
        const svg = live.querySelector('svg');
        if (svg) {
          const r = svg.getBoundingClientRect();
          w = Math.round(r.width);
          h = Math.round(r.height);
          const xml = new XMLSerializer().serializeToString(svg);
          dataUrl = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(xml)}`;
        }
      }
    } catch (err) {
      // A tainted canvas (cross-origin pixels) throws on toDataURL. Fall
      // through to removal — one missing figure beats a failed export.
      dataUrl = '';
      why = `threw: ${err && err.name}: ${err && err.message}`;
    }

    if (!dataUrl) {
      figLog.failed.push({
        i,
        cls: chartEl.className,
        why: why || 'no canvas and no svg found',
      });
      const next = chartEl.nextElementSibling;
      if (next && next.tagName === 'P' && (next.textContent || '').trim().startsWith('*')) {
        next.remove();
      }
      chartEl.remove();
      return;
    }

    const img = document.createElement('img');
    img.src = dataUrl;
    img.style.cssText = `display:block;width:100%;max-width:${w}px;height:auto;`;
    if (w) img.setAttribute('width', String(w));
    if (h) img.setAttribute('height', String(h));

    // Replace ONLY the drawing surface, never the whole container. An exhibit's
    // title and subtitle are DOM siblings of the canvas — report.js sets
    // host.innerHTML to .inline-chart__caption + .inline-chart__sub and THEN
    // appends the .inline-chart__ec div that echarts draws into. Calling
    // replaceChildren() on the container would have printed the figure and
    // silently dropped its title.
    const surface = chartEl.querySelector('.inline-chart__ec, canvas, svg');
    if (surface && surface.parentNode) surface.parentNode.replaceChild(img, surface);
    else chartEl.appendChild(img);
    figLog.ok += 1;
  });
  try {
    console.info(`[pdf-figures] found ${figLog.found} (live ${figLog.live}) · snapshotted ${figLog.ok} · failed ${figLog.failed.length}`);
    figLog.failed.forEach(f => console.warn(`[pdf-figures] #${f.i} ${f.cls} — ${f.why}`));
    if (typeof window !== 'undefined') window.__lokaPdfFigures = figLog;
  } catch { /* console unavailable */ }

  // Clean white print surface — tinted panel backgrounds rasterize muddy.
  clone.style.background = '#ffffff';
  clone.style.padding = '24px';
  clone.style.margin = '0';
  clone.style.maxWidth = '100%';
  clone.style.maxHeight = 'none';
  clone.style.overflow = 'visible';
  clone.style.boxShadow = 'none';
  clone.style.border = 'none';
  // Off-screen mount so html2canvas can measure real layout. Kept on-screen
  // (left:0, opacity:0) — elements parked at large negative offsets can
  // produce a blank raster.
  const CONTENT_W = 794; // ~A4 width at 96dpi
  const stage = document.createElement('div');
  stage.style.cssText =
    `position:fixed;left:0;top:0;width:${CONTENT_W}px;`
    + 'background:#ffffff;z-index:-1;opacity:0;pointer-events:none;';
  stage.appendChild(clone);
  document.body.appendChild(stage);
  try {
    // The chart snapshots above are data URIs, and html2canvas reads the DOM
    // synchronously — an <img> that has not decoded yet captures as blank, which
    // would reproduce the original bug by a different route. Wait for every
    // image in the clone to settle (resolve on error too, so one bad figure
    // cannot hang the export), with a ceiling in case a decode never fires.
    await Promise.race([
      Promise.all([...clone.querySelectorAll('img')].map((img) => (
        img.complete && img.naturalWidth
          ? Promise.resolve()
          : new Promise((res) => {
              img.addEventListener('load', res, { once: true });
              img.addEventListener('error', res, { once: true });
            })
      ))),
      new Promise((res) => setTimeout(res, 4000)),
    ]);

    const { default: html2canvas } = await import('html2canvas');
    const { jsPDF } = await import('jspdf');
    const filename = ((title || 'Loka Report')
      .replace(/[\\/:*?"<>|]+/g, '').slice(0, 80) || 'Loka Report') + '.pdf';

    const pdf = new jsPDF({ unit: 'pt', format: 'a4', compress: true });
    const pageW = pdf.internal.pageSize.getWidth();
    const pageH = pdf.internal.pageSize.getHeight();
    const MARGIN = 28; // ~10mm
    const usableW = pageW - MARGIN * 2;
    const usableH = pageH - MARGIN * 2;
    const pxPerPt = CONTENT_W / usableW;
    const maxSliceHpx = Math.floor(usableH * pxPerPt);
    const fullH = clone.scrollHeight;

    // Candidate cut lines = bottom edge of each block, so a page break falls
    // between blocks — never through a text line or a table row.
    const cloneTop = clone.getBoundingClientRect().top;
    const breaks = new Set([fullH]);
    clone.querySelectorAll(
      'p, li, h1, h2, h3, h4, tr, blockquote, figure, table, section, div',
    ).forEach((nd) => {
      if (nd.getClientRects().length === 0) return; // not rendered
      const b = Math.round(nd.getBoundingClientRect().bottom - cloneTop);
      if (b > 0 && b <= fullH) breaks.add(b);
    });
    const sortedBreaks = [...breaks].sort((a, b) => a - b);

    // Walk down the document: from y, take the LAST break that still fits in
    // a page; a block taller than a page gets hard-cut at the page limit.
    const slices = [];
    let y = 0; let guard = 0;
    while (y < fullH - 1 && guard++ < 2000) {
      const limit = y + maxSliceHpx;
      let cut = -1;
      for (const b of sortedBreaks) { if (b > y && b <= limit) cut = b; }
      if (cut < 0) cut = Math.min(limit, fullH);
      slices.push([y, cut - y]);
      y = cut;
    }

    // One html2canvas pass per page (~1s each) dominates total time — narrate
    // progress so the wait reads as work, and yield a frame before each
    // blocking capture so the label actually repaints.
    const total = slices.length;
    for (let i = 0; i < total; i++) {
      const [sy, hpx] = slices[i];
      if (hpx <= 0) continue;
      if (labelEl) {
        labelEl.textContent = `Rendering ${i + 1}/${total}…`;
        await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
      }
      const canvas = await html2canvas(clone, {
        scale: 2,
        useCORS: true,
        backgroundColor: '#ffffff',
        windowWidth: CONTENT_W,
        width: CONTENT_W,
        height: hpx,
        y: sy,
        scrollY: -sy,
      });
      const img = canvas.toDataURL('image/jpeg', 0.92);
      if (i > 0) pdf.addPage();
      pdf.addImage(img, 'JPEG', MARGIN, MARGIN, usableW, hpx / pxPerPt);
    }
    if (labelEl) labelEl.textContent = 'Saving…';
    pdf.save(filename);
    if (labelEl) {
      labelEl.textContent = 'Downloaded';
      setTimeout(() => { labelEl.textContent = prevLabel || restoreLabel; }, 1400);
    }
    return true;
  } catch (err) {
    console.error('[report_pdf] pdf generation failed', err);
    if (labelEl) labelEl.textContent = 'PDF failed — retry?';
    return false;
  } finally {
    stage.remove();
    _busy = false;
  }
}
