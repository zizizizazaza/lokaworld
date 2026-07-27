// Share-link modal for the Report page.
//
// Behaviour:
//   - On first open, GET /api/project/<id>/share to see whether the
//     project already has a token. If yes → show that URL.
//     If no    → POST /api/project/<id>/share to mint one and show it.
//   - Copy button writes the URL to the clipboard (with fallback for
//     execCommand on insecure contexts).
//   - "Revoke" button DELETE /api/project/<id>/share and switches the
//     modal back to a "no link yet" state with a "Create link" button.
//
// Visual language: matches confirm_modal — cream surface, Source Serif
// headline, Inter Tight body, pill buttons. No emojis.

import { authFetch } from '../lib/api.js';

const NS = 'loka-share-modal';

function _esc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

async function _copyToClipboard(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    // Insecure context fallback — execCommand was deprecated but it's
    // the only way clipboard writes work over plain http://.
    try {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.cssText = 'position:fixed;left:-9999px;top:-9999px;';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      ta.remove();
      return true;
    } catch {
      return false;
    }
  }
}

function _injectStyles() {
  if (document.getElementById(NS + '-style')) return;
  const style = document.createElement('style');
  style.id = NS + '-style';
  style.textContent = `
    @keyframes ${NS}-fade { from { opacity:0; } to { opacity:1; } }
    @keyframes ${NS}-pop {
      from { opacity:0; transform: translateY(8px) scale(0.985); }
      to   { opacity:1; transform: translateY(0) scale(1); }
    }
    .${NS} {
      position: fixed; inset: 0; z-index: 9999;
      background: rgba(15,23,42,0.55); backdrop-filter: blur(4px);
      display: flex; align-items: center; justify-content: center;
      padding: 24px;
      animation: ${NS}-fade 0.18s ease;
      font-family: 'Inter Tight', system-ui, -apple-system, sans-serif;
    }
    .${NS}__card {
      background: #fefcf7;
      width: 100%; max-width: 520px;
      border-radius: 16px;
      border: 1px solid rgba(15,23,42,0.07);
      box-shadow: 0 24px 60px rgba(15,23,42,0.18),
                  0 1px 0 rgba(255,255,255,0.7) inset;
      animation: ${NS}-pop 0.24s cubic-bezier(0.22,1,0.36,1);
      overflow: hidden;
    }
    .${NS}__head {
      display: flex; align-items: flex-start; gap: 14px;
      padding: 22px 24px 4px;
    }
    .${NS}__glyph {
      flex-shrink: 0; width: 36px; height: 36px;
      border-radius: 50%; display: grid; place-items: center;
      background: rgba(251,124,77,0.10); color: #fb7c4d;
    }
    .${NS}__title {
      font-family: 'Source Serif 4', Georgia, serif;
      font-weight: 500; font-size: 1.25rem;
      line-height: 1.3; letter-spacing: -0.005em;
      color: #0f172a; margin: 4px 0 0;
    }
    .${NS}__body {
      padding: 10px 24px 8px 74px;
      font-size: 0.92rem; line-height: 1.55;
      color: rgba(15,23,42,0.72);
    }
    .${NS}__urlRow {
      display: flex; gap: 8px; align-items: stretch;
      margin: 12px 24px 4px;
    }
    .${NS}__urlInput {
      flex: 1; min-width: 0;
      padding: 10px 14px;
      border-radius: 10px;
      border: 1px solid rgba(15,23,42,0.14);
      background: #ffffff;
      font-family: 'JetBrains Mono', ui-monospace, monospace;
      font-size: 12px; color: #0f172a;
      letter-spacing: 0.005em;
    }
    .${NS}__urlInput:focus {
      outline: 2px solid rgba(251,124,77,0.45);
      outline-offset: 1px;
      border-color: rgba(251,124,77,0.6);
    }
    .${NS}__copyBtn {
      padding: 0 16px;
      border-radius: 10px;
      border: none;
      background: #fb7c4d;
      color: #ffffff;
      font-weight: 600; font-size: 0.85rem;
      letter-spacing: 0.01em;
      cursor: pointer;
      transition: filter 0.15s ease, transform 0.12s ease,
                  box-shadow 0.15s ease;
      box-shadow: 0 4px 12px rgba(251,124,77,0.25);
    }
    .${NS}__copyBtn:hover { filter: brightness(0.96); }
    .${NS}__copyBtn:active { transform: translateY(1px); }
    .${NS}__hint {
      padding: 2px 24px 0 24px;
      font-size: 12px; color: rgba(15,23,42,0.5);
      line-height: 1.5;
    }
    .${NS}__actions {
      display: flex; justify-content: space-between;
      align-items: center; gap: 10px;
      padding: 18px 24px 22px;
      margin-top: 12px;
      border-top: 1px solid rgba(15,23,42,0.06);
    }
    .${NS}__btn {
      padding: 9px 18px;
      border-radius: 999px;
      font-family: 'Inter Tight', system-ui, sans-serif;
      font-size: 0.88rem; font-weight: 500;
      cursor: pointer;
      border: 1px solid transparent;
      transition: color 0.15s ease, border-color 0.15s ease,
                  background-color 0.15s ease, transform 0.12s ease;
    }
    .${NS}__btn:active:not(:disabled) { transform: translateY(1px); }
    .${NS}__btn--ghost {
      color: rgba(15,23,42,0.65); background: transparent;
      border-color: rgba(15,23,42,0.14);
    }
    .${NS}__btn--ghost:hover:not(:disabled) {
      color: #0f172a;
      border-color: rgba(15,23,42,0.30);
      background: rgba(15,23,42,0.04);
    }
    .${NS}__btn--danger {
      color: #dc2626; background: rgba(220,38,38,0.06);
      border-color: rgba(220,38,38,0.30);
    }
    .${NS}__btn--danger:hover:not(:disabled) {
      color: #ffffff; background: #dc2626; border-color: #dc2626;
    }
    .${NS}__btn:disabled { opacity: 0.55; cursor: progress; }
    .${NS}__emptyMint {
      display: flex; justify-content: center;
      padding: 16px 24px 4px;
    }
    .${NS}__mintBtn {
      padding: 10px 22px;
      border-radius: 999px;
      background: #fb7c4d; color: #ffffff;
      border: none; font-weight: 600;
      font-family: 'Inter Tight', system-ui, sans-serif;
      font-size: 0.92rem;
      cursor: pointer;
      box-shadow: 0 6px 16px rgba(251,124,77,0.25);
      transition: filter 0.15s ease, transform 0.12s ease;
    }
    .${NS}__mintBtn:hover { filter: brightness(0.95); }
    .${NS}__mintBtn:active { transform: translateY(1px); }
    .${NS}__mintBtn:disabled { opacity: 0.6; cursor: progress; }
    .${NS}__pdfRow {
      display: flex; align-items: center; justify-content: space-between;
      gap: 12px; margin: 12px 24px 4px; padding: 12px 14px;
      border: 1px solid rgba(15,23,42,0.10); border-radius: 12px;
      background: #ffffff;
    }
    .${NS}__pdfTitle { font-weight: 600; font-size: 0.9rem; color: #0f172a; }
    .${NS}__pdfSub { font-size: 12px; color: rgba(15,23,42,0.5); margin-top: 1px; }
    .${NS}__pdfBtn {
      flex: none; padding: 9px 16px; border-radius: 999px;
      border: 1px solid rgba(15,23,42,0.16); background: transparent;
      color: #0f172a; font-family: 'Inter Tight', system-ui, sans-serif;
      font-weight: 500; font-size: 0.85rem; cursor: pointer;
      transition: color 0.15s, border-color 0.15s, background-color 0.15s;
    }
    .${NS}__pdfBtn:hover:not(:disabled) {
      border-color: rgba(251,124,77,0.6); color: #fb7c4d;
      background: rgba(251,124,77,0.06);
    }
    .${NS}__pdfBtn:disabled { opacity: 0.6; cursor: progress; }
  `;
  document.head.appendChild(style);
}

/**
 * Open the Share modal for a project.
 * @param {object} opts
 * @param {string} opts.projectId        The project to share (empty when there's
 *                                        no saved backend project, e.g. demo replay).
 * @param {string} [opts.projectTitle]   Shown in the modal header for context.
 * @param {Function} [opts.onDownloadPdf] If given, a "Download PDF" action is
 *                                        shown; called (async) when clicked.
 * @param {boolean} [opts.readonly]      Read-only viewer (share mode): skip the
 *                                        owner-only mint/probe and just show
 *                                        `shareUrl` to copy.
 * @param {string} [opts.shareUrl]       The link to show when `readonly`.
 */
export function openShareModal({ projectId, projectTitle = '', onDownloadPdf = null, readonly = false, shareUrl = '' }) {
  _injectStyles();

  document.querySelectorAll('.' + NS).forEach(n => n.remove());

  const overlay = document.createElement('div');
  overlay.className = NS;
  overlay.innerHTML = `
    <div class="${NS}__card" role="dialog" aria-modal="true"
         aria-labelledby="${NS}-title">
      <div class="${NS}__head">
        <div class="${NS}__glyph" aria-hidden="true">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none"
               stroke="currentColor" stroke-width="2"
               stroke-linecap="round" stroke-linejoin="round">
            <circle cx="18" cy="5" r="3"/>
            <circle cx="6" cy="12" r="3"/>
            <circle cx="18" cy="19" r="3"/>
            <line x1="8.59" y1="13.51" x2="15.42" y2="17.49"/>
            <line x1="15.41" y1="6.51" x2="8.59" y2="10.49"/>
          </svg>
        </div>
        <div style="flex:1;min-width:0;">
          <h2 class="${NS}__title" id="${NS}-title">Share this report</h2>
          <div style="font-size:12.5px;color:rgba(15,23,42,0.5);
                      margin-top:2px;white-space:nowrap;overflow:hidden;
                      text-overflow:ellipsis;font-family:'Source Serif 4',serif;
                      font-style:italic;">
            ${_esc(projectTitle || projectId)}
          </div>
        </div>
        <button type="button" data-action="close"
                style="background:none;border:none;font-size:22px;
                       color:#94a3b8;cursor:pointer;padding:4px 10px;
                       line-height:1;">&times;</button>
      </div>
      <div class="${NS}__body">
        ${readonly
          ? `You're viewing a shared read-only report. Copy the link to pass it on${onDownloadPdf ? ', or download a PDF copy below' : ''}.`
          : `Anyone with the link below can read this report — no login required. They can't see your chat, your other projects, or start a simulation.`}
      </div>
      ${onDownloadPdf ? `
      <div class="${NS}__pdfRow">
        <div class="${NS}__pdfInfo">
          <div class="${NS}__pdfTitle">Download PDF</div>
          <div class="${NS}__pdfSub">A formatted, print-ready copy of this report.</div>
        </div>
        <button type="button" class="${NS}__pdfBtn" data-action="pdf">Download</button>
      </div>` : ''}
      <div id="${NS}-content"></div>
    </div>
  `;
  document.body.appendChild(overlay);

  const close = () => {
    overlay.style.animation = `${NS}-fade 0.16s ease reverse`;
    setTimeout(() => overlay.remove(), 140);
    document.removeEventListener('keydown', onKey, true);
  };
  function onKey(e) {
    if (e.key === 'Escape') { e.preventDefault(); close(); }
  }
  overlay.querySelector('[data-action="close"]').addEventListener('click', close);
  overlay.addEventListener('click', (e) => { if (e.target === overlay) close(); });
  document.addEventListener('keydown', onKey, true);

  const content = overlay.querySelector(`#${NS}-content`);

  function renderEmpty(errMsg) {
    content.innerHTML = `
      ${errMsg ? `<div style="padding:0 24px 4px;color:#dc2626;
                              font-size:12.5px;font-family:'JetBrains Mono',monospace;">
        ${_esc(errMsg)}
      </div>` : ''}
      <div class="${NS}__hint">
        No share link exists yet. Create one to copy a read-only URL
        you can send anywhere.
      </div>
      <div class="${NS}__emptyMint">
        <button type="button" class="${NS}__mintBtn" data-action="mint">
          Create share link
        </button>
      </div>
      <div class="${NS}__actions">
        <span></span>
        <button type="button" class="${NS}__btn ${NS}__btn--ghost"
                data-action="close">Close</button>
      </div>
    `;
    content.querySelector('[data-action="close"]').addEventListener('click', close);
    content.querySelector('[data-action="mint"]').addEventListener('click', mint);
  }

  function renderShared(url) {
    content.innerHTML = `
      <div class="${NS}__urlRow">
        <input type="text" readonly class="${NS}__urlInput"
               value="${_esc(url)}" id="${NS}-url" />
        <button type="button" class="${NS}__copyBtn" data-action="copy">
          Copy
        </button>
      </div>
      <div class="${NS}__hint">
        Tip: the link contains a long random token — only people you
        send it to can open the report. Revoke any time and a fresh
        token will be needed to share again.
      </div>
      <div class="${NS}__actions">
        <button type="button" class="${NS}__btn ${NS}__btn--danger"
                data-action="revoke">Revoke link</button>
        <button type="button" class="${NS}__btn ${NS}__btn--ghost"
                data-action="close">Done</button>
      </div>
    `;
    const copyBtn = content.querySelector('[data-action="copy"]');
    copyBtn.addEventListener('click', async () => {
      const input = content.querySelector(`#${NS}-url`);
      if (input) { input.select(); input.setSelectionRange(0, 999); }
      const ok = await _copyToClipboard(url);
      copyBtn.textContent = ok ? 'Copied' : 'Copy manually';
      setTimeout(() => { copyBtn.textContent = 'Copy'; }, 1600);
    });
    content.querySelector('[data-action="revoke"]').addEventListener('click', revoke);
    content.querySelector('[data-action="close"]').addEventListener('click', close);
    // Pre-select the URL so user can ctrl+c immediately if copy button fails
    requestAnimationFrame(() => {
      const input = content.querySelector(`#${NS}-url`);
      if (input) { input.focus(); input.select(); }
    });
  }

  function renderLoading() {
    content.innerHTML = `
      <div style="padding:18px 24px 28px;font-size:13px;
                  color:rgba(15,23,42,0.5);text-align:center;">
        Loading share state…
      </div>
    `;
  }

  async function mint() {
    renderLoading();
    try {
      const res = await authFetch(`/api/project/${projectId}/share`, {
        method: 'POST',
      });
      const body = await res.json();
      if (!res.ok || !body.success) {
        throw new Error(body.error || `share mint ${res.status}`);
      }
      renderShared(body.data.url);
    } catch (e) {
      console.warn('share mint failed:', e);
      renderEmpty(e.message || 'Could not create link');
    }
  }

  async function revoke() {
    renderLoading();
    try {
      const res = await authFetch(`/api/project/${projectId}/share`, {
        method: 'DELETE',
      });
      const body = await res.json();
      if (!res.ok || !body.success) {
        throw new Error(body.error || `share revoke ${res.status}`);
      }
      renderEmpty();
    } catch (e) {
      console.warn('share revoke failed:', e);
      renderEmpty(e.message || 'Could not revoke link');
    }
  }

  // Read-only viewer (share mode): can't mint/revoke (owner-only), so just
  // show the link they're already on to copy onward.
  function renderReadonly(url) {
    content.innerHTML = `
      <div class="${NS}__urlRow">
        <input type="text" readonly class="${NS}__urlInput"
               value="${_esc(url)}" id="${NS}-url" />
        <button type="button" class="${NS}__copyBtn" data-action="copy">Copy</button>
      </div>
      <div class="${NS}__hint">
        This is a read-only report link — anyone you send it to can open it,
        no login required.
      </div>
      <div class="${NS}__actions">
        <span></span>
        <button type="button" class="${NS}__btn ${NS}__btn--ghost"
                data-action="close">Done</button>
      </div>
    `;
    const copyBtn = content.querySelector('[data-action="copy"]');
    copyBtn.addEventListener('click', async () => {
      const input = content.querySelector(`#${NS}-url`);
      if (input) { input.select(); input.setSelectionRange(0, 999); }
      const ok = await _copyToClipboard(url);
      copyBtn.textContent = ok ? 'Copied' : 'Copy manually';
      setTimeout(() => { copyBtn.textContent = 'Copy'; }, 1600);
    });
    content.querySelector('[data-action="close"]').addEventListener('click', close);
    requestAnimationFrame(() => {
      const input = content.querySelector(`#${NS}-url`);
      if (input) { input.focus(); input.select(); }
    });
  }

  // No saved backend project (e.g. demo replay): link-sharing isn't possible,
  // but PDF download (shown above) still is.
  function renderNoProject() {
    content.innerHTML = `
      <div class="${NS}__hint">
        A shareable link isn't available for this demo replay — but you can
        still download the report as a PDF above.
      </div>
      <div class="${NS}__actions">
        <span></span>
        <button type="button" class="${NS}__btn ${NS}__btn--ghost"
                data-action="close">Close</button>
      </div>
    `;
    content.querySelector('[data-action="close"]').addEventListener('click', close);
  }

  async function init() {
    // Auto-mint flow: probe whether a token already exists, and if not,
    // create one immediately. The user clicked Share — they want a link,
    // not a "Create link" button to click again. We also copy to
    // clipboard right away so the common case (paste straight into a
    // message) is one click instead of two.
    renderLoading();
    try {
      const res = await authFetch(`/api/project/${projectId}/share`);
      const body = await res.json();
      if (!res.ok || !body.success) {
        throw new Error(body.error || `share probe ${res.status}`);
      }
      let url;
      if (body.data.shared) {
        url = body.data.url;
      } else {
        const mintRes = await authFetch(
          `/api/project/${projectId}/share`,
          { method: 'POST' },
        );
        const mintBody = await mintRes.json();
        if (!mintRes.ok || !mintBody.success) {
          throw new Error(mintBody.error || `share mint ${mintRes.status}`);
        }
        url = mintBody.data.url;
      }
      renderShared(url);
      // Fire-and-forget clipboard copy on first display. The button still
      // works for users who want to copy again after the first attempt
      // (some browsers block silent clipboard writes from non-gesture
      // contexts — in that case the user clicks Copy explicitly).
      _copyToClipboard(url).then(ok => {
        if (!ok) return;
        const copyBtn = content.querySelector('[data-action="copy"]');
        if (!copyBtn) return;
        copyBtn.textContent = 'Copied';
        setTimeout(() => { copyBtn.textContent = 'Copy'; }, 1600);
      });
    } catch (e) {
      console.warn('share auto-mint failed:', e);
      renderEmpty(e.message || 'Could not create share link');
    }
  }

  // Download-PDF action (lives outside #content so it's available in every
  // link state). The modal manages the button's transient label; the actual
  // export work is the caller's onDownloadPdf.
  const pdfBtn = overlay.querySelector('[data-action="pdf"]');
  if (pdfBtn && onDownloadPdf) {
    pdfBtn.addEventListener('click', async () => {
      pdfBtn.disabled = true;
      const orig = pdfBtn.textContent;
      pdfBtn.textContent = 'Preparing…';
      try {
        await onDownloadPdf();
        pdfBtn.textContent = 'Downloaded';
      } catch (e) {
        console.warn('share-modal pdf download failed:', e);
        pdfBtn.textContent = 'Failed — retry';
      } finally {
        setTimeout(() => { pdfBtn.textContent = orig; pdfBtn.disabled = false; }, 1600);
      }
    });
  }

  // Link section: read-only viewer copies the current link; no project means
  // no link (PDF only); otherwise the owner mint/copy flow.
  if (readonly) renderReadonly(shareUrl);
  else if (!projectId) renderNoProject();
  else init();
}
