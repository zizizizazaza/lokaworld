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
  if (stripSelectors.length) {
    clone.querySelectorAll(stripSelectors.join(',')).forEach((n) => n.remove());
  }
  // Cross-origin source favicons (Google/gstatic) can't load under CORS
  // during capture — they only taint the canvas and spam the console.
  clone.querySelectorAll('img').forEach((img) => {
    const src = img.getAttribute('src') || '';
    if (/google\.com\/s2\/favicons|gstatic\.com\/faviconV2/.test(src)) img.remove();
  });
  // Inline charts draw onto a <canvas> at runtime; cloneNode copies the
  // element but NOT its bitmap, so the clone's charts are always blank.
  // Remove them plus any trailing italic "*caption" paragraph.
  clone.querySelectorAll('.inline-chart').forEach((chart) => {
    const next = chart.nextElementSibling;
    if (next && next.tagName === 'P' && (next.textContent || '').trim().startsWith('*')) {
      next.remove();
    }
    chart.remove();
  });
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
