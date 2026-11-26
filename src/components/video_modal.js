// Explainer-video modal for the Report header.
//
// Behaviour:
//   - On open, GET /api/project/<id>/report/video/status.
//   - If already rendered ("done") → fetch MP4 blob and play inline with Download + Regenerate.
//   - If "idle" (owner) → immediately POST /api/project/<id>/report/video and poll status
//     every 2s with a live progress bar + stage label until "done" or "error".

import { authFetch } from '../lib/api.js';
import { withShareToken } from '../lib/share_mode.js';

const NS = 'loka-video-modal';

function _esc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function _injectStyles() {
  if (document.getElementById(NS + '-style')) return;
  const style = document.createElement('style');
  style.id = NS + '-style';
  style.textContent = `
    @keyframes ${NS}-fade { from { opacity:0; } to { opacity:1; } }
    @keyframes ${NS}-pop {
      from { opacity:0; transform: translateY(10px) scale(0.985); }
      to   { opacity:1; transform: translateY(0) scale(1); }
    }
    .${NS} {
      position: fixed; inset: 0; z-index: 9999;
      display: flex; align-items: center; justify-content: center;
      padding: 20px;
      background: rgba(12, 17, 29, 0.56);
      backdrop-filter: blur(6px);
      animation: ${NS}-fade 160ms ease-out;
    }
    .${NS}__card {
      width: 100%; max-width: 720px;
      background: #FAF9F6; color: #111827;
      border-radius: 18px;
      border: 1px solid rgba(15, 23, 42, 0.10);
      box-shadow: 0 24px 64px rgba(15, 23, 42, 0.28);
      padding: 24px 26px;
      animation: ${NS}-pop 190ms cubic-bezier(.2,.8,.2,1);
      font-family: "Inter Tight", "Inter", -apple-system, BlinkMacSystemFont, sans-serif;
    }
    .${NS}__head {
      display: flex; align-items: flex-start; justify-content: space-between;
      gap: 12px; margin-bottom: 16px;
    }
    .${NS}__title {
      margin: 0; font-size: 20px; font-weight: 700; color: #0F172A;
    }
    .${NS}__sub {
      margin: 4px 0 0; font-size: 13px; color: #64748B;
    }
    .${NS}__close {
      border: none; background: transparent; cursor: pointer;
      width: 32px; height: 32px; border-radius: 999px;
      display: inline-flex; align-items: center; justify-content: center;
      color: #64748B; font-size: 20px; line-height: 1;
    }
    .${NS}__close:hover { background: rgba(15, 23, 42, 0.06); color: #0F172A; }
    .${NS}__stage {
      background: #0B1120; color: #E2E8F0;
      border-radius: 12px; padding: 28px 24px;
      text-align: center;
    }
    .${NS}__bar {
      width: 100%; height: 8px; border-radius: 999px;
      background: rgba(148, 163, 184, 0.22);
      overflow: hidden; margin: 16px 0 10px;
    }
    .${NS}__fill {
      height: 100%; width: 0%;
      background: linear-gradient(90deg, #2563EB, #38BDF8, #10B981);
      transition: width 320ms ease;
    }
    .${NS}__meta {
      font-size: 13px; color: #94A3B8;
    }
    .${NS}__video {
      width: 100%; aspect-ratio: 16 / 9;
      border-radius: 12px; background: #000;
      display: block;
    }
    .${NS}__err {
      background: #FEF2F2; color: #B91C1C;
      border: 1px solid #FECACA;
      border-radius: 12px; padding: 14px 16px;
      font-size: 13.5px; line-height: 1.5;
    }
    .${NS}__foot {
      display: flex; align-items: center; justify-content: space-between;
      gap: 10px; margin-top: 16px; flex-wrap: wrap;
    }
    .${NS}__btns { display: flex; gap: 10px; flex-wrap: wrap; }
    .${NS}__btn {
      border: 1px solid rgba(15, 23, 42, 0.14);
      background: #FFFFFF; color: #0F172A;
      border-radius: 999px; padding: 8px 16px;
      font-size: 13.5px; font-weight: 600; cursor: pointer;
      display: inline-flex; align-items: center; gap: 6px;
    }
    .${NS}__btn:hover { background: #F1F5F9; }
    .${NS}__btn--primary {
      background: #1D4ED8; border-color: #1D4ED8; color: #FFFFFF;
    }
    .${NS}__btn--primary:hover { background: #1E40AF; }
    .${NS}__btn:disabled { opacity: 0.55; cursor: not-allowed; }
  `;
  document.head.appendChild(style);
}

export function openVideoModal({ projectId, projectTitle = '', readonly = false }) {
  _injectStyles();
  const prev = document.querySelector(`.${NS}`);
  if (prev) prev.remove();

  let closed = false;
  let pollTimer = null;
  let blobUrl = '';

  const overlay = document.createElement('div');
  overlay.className = NS;
  overlay.setAttribute('role', 'dialog');
  overlay.setAttribute('aria-modal', 'true');
  overlay.innerHTML = `
    <div class="${NS}__card">
      <div class="${NS}__head">
        <div>
          <h2 class="${NS}__title">Report Explainer Video</h2>
          <p class="${NS}__sub">${_esc(projectTitle || 'Narrated data summary (edge-tts + animated scenes)')}</p>
        </div>
        <button type="button" class="${NS}__close" aria-label="Close">&times;</button>
      </div>
      <div class="${NS}__body"></div>
      <div class="${NS}__foot">
        <span class="${NS}__meta" data-role="foot-meta"></span>
        <div class="${NS}__btns" data-role="foot-btns"></div>
      </div>
    </div>
  `;
  document.body.appendChild(overlay);

  const bodyEl = overlay.querySelector(`.${NS}__body`);
  const footMeta = overlay.querySelector('[data-role="foot-meta"]');
  const footBtns = overlay.querySelector('[data-role="foot-btns"]');

  function close() {
    closed = true;
    if (pollTimer) clearTimeout(pollTimer);
    if (blobUrl) URL.revokeObjectURL(blobUrl);
    overlay.remove();
    document.removeEventListener('keydown', onKey);
  }
  function onKey(e) { if (e.key === 'Escape') close(); }
  document.addEventListener('keydown', onKey);
  overlay.querySelector(`.${NS}__close`).addEventListener('click', close);
  overlay.addEventListener('click', (e) => { if (e.target === overlay) close(); });

  const req = (path, opts) => (readonly
    ? fetch(withShareToken(path), opts)
    : authFetch(path, opts));

  function renderProgress(pct, stage) {
    bodyEl.innerHTML = `
      <div class="${NS}__stage">
        <div style="font-size:15px;font-weight:600;">${_esc(stage || 'Preparing video...')}</div>
        <div class="${NS}__bar"><div class="${NS}__fill" style="width:${Math.max(4, Math.min(100, pct || 5))}%"></div></div>
        <div class="${NS}__meta">${Math.round(pct || 0)}% · Voiceover-synced 720p MP4 (typically 30–60s)</div>
      </div>
    `;
    footMeta.textContent = 'You can close this window — rendering continues in the background.';
    footBtns.innerHTML = '';
  }

  function renderError(msg) {
    bodyEl.innerHTML = `<div class="${NS}__err">${_esc(msg || 'Video generation failed.')}</div>`;
    footMeta.textContent = '';
    footBtns.innerHTML = readonly ? '' : `
      <button type="button" class="${NS}__btn ${NS}__btn--primary" data-act="retry">Retry</button>
    `;
    const retry = footBtns.querySelector('[data-act="retry"]');
    if (retry) retry.addEventListener('click', () => kickOff(true));
  }

  async function renderDone(meta) {
    renderProgress(98, 'Loading video...');
    try {
      const res = await req(`/api/project/${encodeURIComponent(projectId)}/report.mp4`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blob = await res.blob();
      if (closed) return;
      if (blobUrl) URL.revokeObjectURL(blobUrl);
      blobUrl = URL.createObjectURL(blob);
      bodyEl.innerHTML = `<video class="${NS}__video" controls playsinline src="${blobUrl}"></video>`;
      const dur = meta?.duration_s ? `${Math.round(meta.duration_s)}s` : '';
      const mb = meta?.size_bytes ? `${(meta.size_bytes / 1048576).toFixed(1)} MB` : '';
      footMeta.textContent = [dur, mb, meta?.scenes ? `${meta.scenes} scenes` : ''].filter(Boolean).join(' · ');
      footBtns.innerHTML = `
        ${readonly ? '' : `<button type="button" class="${NS}__btn" data-act="regen">Regenerate</button>`}
        <button type="button" class="${NS}__btn ${NS}__btn--primary" data-act="dl">Download MP4</button>
      `;
      footBtns.querySelector('[data-act="dl"]').addEventListener('click', () => {
        const a = document.createElement('a');
        a.href = blobUrl;
        a.download = `${(projectTitle.replace(/[\\/:*?"<>|]+/g, '').slice(0, 80)) || 'Loka Report'}.mp4`;
        document.body.appendChild(a);
        a.click();
        a.remove();
      });
      const regen = footBtns.querySelector('[data-act="regen"]');
      if (regen) regen.addEventListener('click', () => kickOff(true));
    } catch (e) {
      if (!closed) renderError(`Could not load video file: ${e.message || e}`);
    }
  }

  async function poll() {
    if (closed) return;
    try {
      const res = await req(`/api/project/${encodeURIComponent(projectId)}/report/video/status`);
      const json = await res.json().catch(() => ({}));
      const data = json?.data || {};
      if (closed) return;
      if (data.status === 'done') {
        await renderDone(data);
        return;
      }
      if (data.status === 'error') {
        renderError(data.error || json.error || 'Video rendering failed.');
        return;
      }
      if (data.status === 'queued' || data.status === 'running') {
        renderProgress(data.progress || 8, data.stage || 'Rendering video...');
        pollTimer = setTimeout(poll, 2000);
        return;
      }
      // idle
      if (readonly) {
        renderError('No video has been generated for this shared report yet.');
      } else {
        await kickOff(false);
      }
    } catch (e) {
      if (!closed) renderError(`Status check failed: ${e.message || e}`);
    }
  }

  async function kickOff(force) {
    if (closed) return;
    renderProgress(5, 'Starting video pipeline...');
    try {
      const res = await authFetch(`/api/project/${encodeURIComponent(projectId)}/report/video`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ force: !!force }),
      });
      const json = await res.json().catch(() => ({}));
      if (!res.ok || !json.success) {
        renderError(json.error || `Failed to start video job (HTTP ${res.status})`);
        return;
      }
      const data = json.data || {};
      if (data.status === 'done') {
        await renderDone(data);
        return;
      }
      renderProgress(data.progress || 6, data.stage || 'Queued...');
      pollTimer = setTimeout(poll, 1800);
    } catch (e) {
      if (!closed) renderError(`Could not start video generation: ${e.message || e}`);
    }
  }

  if (!projectId) {
    renderError('Video generation requires a saved simulation project.');
    return;
  }
  renderProgress(4, 'Checking video status...');
  poll();
}
