// Two-step explainer-video modal for the Report header.
//
// Step 1 (Script):
//   - Owner opens modal when idle → POST /api/project/<id>/report/video/script (~3-5s)
//   - Renders an editable scene-by-scene storyboard (~1:30 target) where the user can
//     tweak chapter labels, scene types, on-screen headlines/numbers, and narration.
// Step 2 (Render & Play):
//   - Click "Generate Video →" → POST /api/project/<id>/report/video with the edited
//     storyboard JSON, polls /report/video/status every 2s, and plays/downloads MP4.
//   - Closing the modal while rendering continues in the background and keeps the
//     report header button updated with live percentage + ready toast.

import { authFetch } from '../lib/api.js';
import { withShareToken } from '../lib/share_mode.js';

const NS = 'loka-video-modal';

const SCENE_TYPE_LABELS = {
  arrow: 'Arrow (因果箭头)',
  hero_stat: 'Hero Stat (巨型数字)',
  compare: 'Compare (双方案对比)',
  icon_card: 'Icon Card (信息横卡)',
  quote: 'Quote (两行金句)',
  outro: 'Outro (品牌收尾)',
};

function _esc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function _estSceneSec(narration, lang) {
  const txt = String(narration || '').trim();
  if (!txt) return 3.5;
  if (lang === 'zh') {
    const chars = txt.replace(/\s+/g, '').length;
    return Math.max(3.5, chars / 4.35 + 0.6);
  }
  const words = txt.split(/\s+/).filter(Boolean).length;
  return Math.max(3.5, words / 2.55 + 0.6);
}

function _fmtMinSec(sec) {
  const s = Math.max(0, Math.round(sec || 0));
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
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
      padding: 18px;
      background: rgba(12, 17, 29, 0.58);
      backdrop-filter: blur(6px);
      animation: ${NS}-fade 160ms ease-out;
    }
    .${NS}__card {
      width: 100%; max-width: 780px; max-height: 90vh;
      display: flex; flex-direction: column;
      background: #FAF9F6; color: #111827;
      border-radius: 18px;
      border: 1px solid rgba(15, 23, 42, 0.10);
      box-shadow: 0 24px 64px rgba(15, 23, 42, 0.28);
      padding: 22px 24px;
      animation: ${NS}-pop 190ms cubic-bezier(.2,.8,.2,1);
      font-family: "Inter Tight", "Inter", -apple-system, BlinkMacSystemFont, sans-serif;
    }
    .${NS}__head {
      display: flex; align-items: flex-start; justify-content: space-between;
      gap: 12px; margin-bottom: 14px; flex: none;
    }
    .${NS}__title { margin: 0; font-size: 19px; font-weight: 700; color: #0F172A; }
    .${NS}__sub { margin: 3px 0 0; font-size: 12.5px; color: #64748B; }
    .${NS}__close {
      border: none; background: transparent; cursor: pointer;
      width: 32px; height: 32px; border-radius: 999px;
      display: inline-flex; align-items: center; justify-content: center;
      color: #64748B; font-size: 20px; line-height: 1;
    }
    .${NS}__close:hover { background: rgba(15, 23, 42, 0.06); color: #0F172A; }
    .${NS}__body { overflow-y: auto; flex: 1; min-height: 0; padding-right: 2px; }
    .${NS}__stage {
      background: #0B0A09; color: #F5F2EB;
      border-radius: 12px; padding: 30px 24px; text-align: center;
      border: 1px solid rgba(245, 176, 65, 0.24);
    }
    .${NS}__bar {
      width: 100%; height: 7px; border-radius: 999px;
      background: rgba(255, 255, 255, 0.14);
      overflow: hidden; margin: 16px 0 10px;
    }
    .${NS}__fill {
      height: 100%; width: 0%;
      background: linear-gradient(90deg, #D98E26, #F5B041, #FDE3A7);
      transition: width 320ms ease;
    }
    .${NS}__meta { font-size: 12.5px; color: #64748B; }
    .${NS}__stage .${NS}__meta { color: #CBD5E1; }
    .${NS}__video {
      width: 100%; aspect-ratio: 16 / 9;
      border-radius: 12px; background: #000; display: block;
    }
    .${NS}__err {
      background: #FEF2F2; color: #B91C1C;
      border: 1px solid #FECACA;
      border-radius: 12px; padding: 14px 16px;
      font-size: 13.5px; line-height: 1.5;
    }
    .${NS}__toolbar {
      display: flex; align-items: center; justify-content: space-between;
      gap: 10px; margin-bottom: 12px; flex-wrap: wrap;
      padding: 10px 14px; border-radius: 12px;
      background: #F1EFEA; border: 1px solid rgba(15, 23, 42, 0.07);
    }
    .${NS}__dur { font-size: 13px; font-weight: 600; color: #0F172A; }
    .${NS}__dur small { font-weight: 500; color: #64748B; margin-left: 6px; }
    .${NS}__scenes { display: flex; flex-direction: column; gap: 10px; }
    .${NS}__sc {
      background: #FFFFFF; border: 1px solid rgba(15, 23, 42, 0.10);
      border-radius: 12px; padding: 12px 14px;
    }
    .${NS}__sc-top {
      display: flex; align-items: center; gap: 8px; margin-bottom: 8px; flex-wrap: wrap;
    }
    .${NS}__sc-num {
      font-size: 11px; font-weight: 700; color: #B45309;
      background: #FEF3C7; padding: 2px 8px; border-radius: 999px;
    }
    .${NS}__inp, .${NS}__sel, .${NS}__ta {
      font: inherit; font-size: 13px; color: #0F172A;
      background: #FAF9F6; border: 1px solid rgba(15, 23, 42, 0.14);
      border-radius: 8px; padding: 6px 9px;
    }
    .${NS}__inp:focus, .${NS}__sel:focus, .${NS}__ta:focus {
      outline: none; border-color: #1D4ED8; background: #FFFFFF;
    }
    .${NS}__ta {
      width: 100%; resize: vertical; min-height: 54px; line-height: 1.45;
      margin-top: 6px;
    }
    .${NS}__sc-grid {
      display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 4px;
    }
    .${NS}__sc-del {
      margin-left: auto; border: none; background: transparent;
      color: #94A3B8; font-size: 12px; cursor: pointer; padding: 2px 6px;
    }
    .${NS}__sc-del:hover { color: #DC2626; }
    .${NS}__sc-foot {
      display: flex; justify-content: space-between; margin-top: 4px;
      font-size: 11.5px; color: #64748B;
    }
    .${NS}__foot {
      display: flex; align-items: center; justify-content: space-between;
      gap: 10px; margin-top: 14px; padding-top: 12px;
      border-top: 1px solid rgba(15, 23, 42, 0.08);
      flex-wrap: wrap; flex: none;
    }
    .${NS}__btns { display: flex; gap: 9px; flex-wrap: wrap; }
    .${NS}__btn {
      border: 1px solid rgba(15, 23, 42, 0.14);
      background: #FFFFFF; color: #0F172A;
      border-radius: 999px; padding: 8px 16px;
      font-size: 13.5px; font-weight: 600; cursor: pointer;
      display: inline-flex; align-items: center; gap: 6px;
    }
    .${NS}__btn:hover { background: #F1F5F9; }
    .${NS}__btn--primary { background: #1D4ED8; border-color: #1D4ED8; color: #FFFFFF; }
    .${NS}__btn--primary:hover { background: #1E40AF; }
    .${NS}__btn:disabled { opacity: 0.55; cursor: not-allowed; }
    .${NS}-toast {
      position: fixed; right: 22px; bottom: 22px; z-index: 9998;
      display: flex; align-items: center; gap: 10px;
      background: #0F172A; color: #F8FAFC;
      border: 1px solid rgba(52, 211, 153, 0.45);
      border-radius: 999px; padding: 10px 18px;
      font-family: "Inter Tight", "Inter", -apple-system, sans-serif;
      font-size: 13.5px; font-weight: 600; cursor: pointer;
      box-shadow: 0 14px 36px rgba(15, 23, 42, 0.35);
      animation: ${NS}-pop 200ms cubic-bezier(.2,.8,.2,1);
    }
    .${NS}-toast:hover { background: #1E293B; }
    .${NS}-toast-dot {
      width: 9px; height: 9px; border-radius: 50%;
      background: #10B981; box-shadow: 0 0 10px rgba(16, 185, 129, 0.9);
    }
  `;
  document.head.appendChild(style);
}

const _ICON_VIDEO = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="23 7 16 12 23 17 23 7"/><rect x="1" y="5" width="15" height="14" rx="2" ry="2"/></svg>';
const _ICON_SPIN = '<svg class="st-spin" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M21 12a9 9 0 1 1-6.22-8.56"/></svg>';
const _ICON_PLAY = '<svg viewBox="0 0 24 24" fill="currentColor"><polygon points="6 4 20 12 6 20 6 4"/></svg>';

export function applyVideoButtonState(btn, data) {
  if (!btn || !btn.isConnected) return;
  const st = data?.status || 'idle';
  btn.classList.remove('is-running', 'is-ready', 'is-error');
  if (st === 'queued' || st === 'running') {
    const pct = Math.max(1, Math.min(99, Math.round(data?.progress || 5)));
    btn.classList.add('is-running');
    btn.innerHTML = `${_ICON_SPIN}<span>Video · ${pct}%</span>`;
    btn.title = data?.stage || 'Rendering explainer video in background...';
  } else if (st === 'done') {
    btn.classList.add('is-ready');
    btn.innerHTML = `${_ICON_PLAY}<span>Watch Video</span>`;
    btn.title = 'Explainer video ready — click to watch or edit script';
  } else if (st === 'error') {
    btn.classList.add('is-error');
    btn.innerHTML = `${_ICON_VIDEO}<span>Video · Retry</span>`;
    btn.title = data?.error || 'Video generation failed — click to retry';
  } else {
    btn.innerHTML = `${_ICON_VIDEO}<span>Video</span>`;
    btn.title = 'Generate an editable script & narrated explainer video';
  }
}

function _showReadyToast(onClick) {
  _injectStyles();
  const prev = document.querySelector(`.${NS}-toast`);
  if (prev) prev.remove();
  const t = document.createElement('button');
  t.type = 'button';
  t.className = `${NS}-toast`;
  t.innerHTML = `<span class="${NS}-toast-dot"></span><span>Explainer video ready — Click to watch</span>`;
  t.addEventListener('click', () => { t.remove(); if (onClick) onClick(); });
  document.body.appendChild(t);
  setTimeout(() => { if (t.isConnected) t.remove(); }, 10000);
}

export function watchVideoButton({ btn, projectId, projectTitle = '', readonly = false }) {
  if (!btn || !projectId) return { triggerPoll: () => {} };
  let timer = null;
  let wasRunning = false;
  const req = (path) => (readonly ? fetch(withShareToken(path)) : authFetch(path));

  async function check() {
    if (!btn.isConnected) return;
    try {
      const res = await req(`/api/project/${encodeURIComponent(projectId)}/report/video/status`);
      const json = await res.json().catch(() => ({}));
      const data = json?.data || {};
      if (!btn.isConnected) return;
      applyVideoButtonState(btn, data);
      if (data.status === 'queued' || data.status === 'running') {
        wasRunning = true;
        timer = setTimeout(check, 2500);
      } else if (data.status === 'done' && wasRunning) {
        wasRunning = false;
        if (!document.querySelector(`.${NS}`)) {
          _showReadyToast(() => openVideoModal({
            projectId,
            projectTitle,
            readonly,
            onStatusChange: (d) => applyVideoButtonState(btn, d),
            onCloseWhileRunning: () => { wasRunning = true; check(); },
          }));
        }
      }
    } catch (_) { /* silent background poll */ }
  }

  check();
  return {
    triggerPoll: () => {
      if (timer) clearTimeout(timer);
      wasRunning = true;
      check();
    },
  };
}

function _sceneVisualInputs(sc) {
  const t = sc.type || 'quote';
  if (t === 'arrow') {
    return `
      <div class="${NS}__sc-grid">
        <input class="${NS}__inp" data-k="left" value="${_esc(sc.left)}" placeholder="Left box (e.g. 坚持)" />
        <input class="${NS}__inp" data-k="right" value="${_esc(sc.right)}" placeholder="Right box (e.g. 有钱)" />
      </div>
      <input class="${NS}__inp" style="width:100%" data-k="sub" value="${_esc(sc.sub)}" placeholder="Subtitle below arrow" />`;
  }
  if (t === 'hero_stat') {
    return `
      <div class="${NS}__sc-grid">
        <input class="${NS}__inp" data-k="kicker" value="${_esc(sc.kicker)}" placeholder="Top italic kicker" />
        <input class="${NS}__inp" data-k="stat" value="${_esc(sc.stat)}" placeholder="Giant stat (e.g. 43.2万)" />
      </div>
      <input class="${NS}__inp" style="width:100%" data-k="sub" value="${_esc(sc.sub)}" placeholder="One-line explanation" />`;
  }
  if (t === 'compare') {
    const L = sc.left || {}, R = sc.right || {};
    return `
      <input class="${NS}__inp" style="width:100%;margin-bottom:6px" data-k="title" value="${_esc(sc.title)}" placeholder="Comparison headline" />
      <div class="${NS}__sc-grid">
        <input class="${NS}__inp" data-k="left.label" value="${_esc(L.label)}" placeholder="Option A label" />
        <input class="${NS}__inp" data-k="left.value" value="${_esc(L.value)}" placeholder="Option A value" />
        <input class="${NS}__inp" data-k="right.label" value="${_esc(R.label)}" placeholder="Option B label" />
        <input class="${NS}__inp" data-k="right.value" value="${_esc(R.value)}" placeholder="Option B value" />
      </div>`;
  }
  if (t === 'icon_card') {
    return `
      <div class="${NS}__sc-grid">
        <input class="${NS}__inp" data-k="title" value="${_esc(sc.title)}" placeholder="Card title" />
        <input class="${NS}__inp" data-k="keyword" value="${_esc(sc.keyword)}" placeholder="Right gold keyword" />
      </div>
      <input class="${NS}__inp" style="width:100%" data-k="sub" value="${_esc(sc.sub)}" placeholder="Card subtitle" />`;
  }
  if (t === 'outro') {
    return `
      <div class="${NS}__sc-grid">
        <input class="${NS}__inp" data-k="brand" value="${_esc(sc.brand)}" placeholder="Brand name" />
        <input class="${NS}__inp" data-k="slogan" value="${_esc(sc.slogan)}" placeholder="Gold slogan" />
      </div>`;
  }
  return `
    <div class="${NS}__sc-grid">
      <input class="${NS}__inp" data-k="line1" value="${_esc(sc.line1)}" placeholder="Headline line 1" />
      <input class="${NS}__inp" data-k="line2" value="${_esc(sc.line2)}" placeholder="Headline line 2" />
    </div>
    <input class="${NS}__inp" style="width:100%" data-k="highlight" value="${_esc(sc.highlight)}" placeholder="Gold highlight phrase in line 2" />`;
}

export function openVideoModal({ projectId, projectTitle = '', readonly = false, onStatusChange = null, onCloseWhileRunning = null }) {
  _injectStyles();
  const prev = document.querySelector(`.${NS}`);
  if (prev) prev.remove();

  let closed = false;
  let pollTimer = null;
  let blobUrl = '';
  let lastStatus = 'idle';
  let currentScript = null;

  const overlay = document.createElement('div');
  overlay.className = NS;
  overlay.setAttribute('role', 'dialog');
  overlay.setAttribute('aria-modal', 'true');
  overlay.innerHTML = `
    <div class="${NS}__card">
      <div class="${NS}__head">
        <div>
          <h2 class="${NS}__title">Report Explainer Video</h2>
          <p class="${NS}__sub">${_esc(projectTitle || '16:9 black-gold editorial video · ~1:30 fixed voice')}</p>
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
    if ((lastStatus === 'queued' || lastStatus === 'running') && onCloseWhileRunning) {
      onCloseWhileRunning();
    }
  }
  function onKey(e) { if (e.key === 'Escape') close(); }
  document.addEventListener('keydown', onKey);
  overlay.querySelector(`.${NS}__close`).addEventListener('click', close);
  overlay.addEventListener('click', (e) => { if (e.target === overlay) close(); });

  const req = (path, opts) => (readonly
    ? fetch(withShareToken(path), opts)
    : authFetch(path, opts));

  function renderProgress(pct, stage, note) {
    bodyEl.innerHTML = `
      <div class="${NS}__stage">
        <div style="font-size:15px;font-weight:600;">${_esc(stage || 'Preparing...')}</div>
        <div class="${NS}__bar"><div class="${NS}__fill" style="width:${Math.max(4, Math.min(100, pct || 5))}%"></div></div>
        <div class="${NS}__meta">${Math.round(pct || 0)}% · ${_esc(note || '16:9 black-gold 720p MP4 (~1:30)')}</div>
      </div>
    `;
    footMeta.textContent = 'You can close this window — rendering continues in the background.';
    footBtns.innerHTML = '';
  }

  function renderError(msg, retryFn) {
    bodyEl.innerHTML = `<div class="${NS}__err">${_esc(msg || 'Video generation failed.')}</div>`;
    footMeta.textContent = '';
    footBtns.innerHTML = readonly ? '' : `
      <button type="button" class="${NS}__btn ${NS}__btn--primary" data-act="retry">Retry</button>
    `;
    const retry = footBtns.querySelector('[data-act="retry"]');
    if (retry) retry.addEventListener('click', () => (retryFn ? retryFn() : loadScript(false)));
  }

  function updateDurationBanner() {
    if (!currentScript) return;
    const lang = currentScript.lang || 'zh';
    const total = (currentScript.scenes || []).reduce((sum, sc) => sum + _estSceneSec(sc.narration, lang), 0);
    const el = bodyEl.querySelector('[data-role="dur-banner"]');
    if (el) {
      el.innerHTML = `${currentScript.scenes.length} scenes · Est. ${_fmtMinSec(total)} <small>(Target ~01:30 · fixed voice)</small>`;
    }
  }

  function renderScriptEditor(sb) {
    currentScript = JSON.parse(JSON.stringify(sb));
    const lang = currentScript.lang || 'zh';

    const draw = () => {
      const cardsHtml = currentScript.scenes.map((sc, i) => {
        const opts = Object.entries(SCENE_TYPE_LABELS)
          .map(([k, lbl]) => `<option value="${k}" ${sc.type === k ? 'selected' : ''}>${_esc(lbl)}</option>`)
          .join('');
        const sec = Math.round(_estSceneSec(sc.narration, lang));
        return `
          <div class="${NS}__sc" data-idx="${i}">
            <div class="${NS}__sc-top">
              <span class="${NS}__sc-num">Scene ${i + 1}</span>
              <input class="${NS}__inp" style="width:130px" data-k="chapter" value="${_esc(sc.chapter)}" placeholder="Chapter tab" />
              <select class="${NS}__sel" data-k="type">${opts}</select>
              <input class="${NS}__inp" style="width:110px" data-k="badge" value="${_esc(sc.badge)}" placeholder="Badge" />
              ${currentScript.scenes.length > 2 ? `<button type="button" class="${NS}__sc-del" data-del="${i}">Remove</button>` : ''}
            </div>
            ${_sceneVisualInputs(sc)}
            <textarea class="${NS}__ta" data-k="narration" placeholder="Voiceover script...">${_esc(sc.narration)}</textarea>
            <div class="${NS}__sc-foot">
              <span>Voiceover narration</span>
              <span data-role="sc-sec">~${sec}s</span>
            </div>
          </div>`;
      }).join('');

      bodyEl.innerHTML = `
        <div class="${NS}__toolbar">
          <div class="${NS}__dur" data-role="dur-banner"></div>
          <button type="button" class="${NS}__btn" style="padding:5px 12px;font-size:12px" data-act="add-scene">+ Add Scene</button>
        </div>
        <div class="${NS}__scenes">${cardsHtml}</div>
      `;
      updateDurationBanner();

      bodyEl.querySelector('[data-act="add-scene"]').addEventListener('click', () => {
        const insertAt = Math.max(0, currentScript.scenes.length - 1);
        currentScript.scenes.splice(insertAt, 0, {
          chapter: lang === 'zh' ? '补充要点' : 'Key Point',
          type: 'quote',
          badge: lang === 'zh' ? '模型模拟' : 'Simulation',
          line1: lang === 'zh' ? '在这里写主标题' : 'Main takeaway line',
          line2: lang === 'zh' ? '在这里写高亮关键词' : 'Key supporting insight',
          highlight: '',
          narration: lang === 'zh' ? '请输入这一幕的口播配音文案。' : 'Enter the narration for this scene.',
        });
        draw();
      });

      bodyEl.querySelectorAll(`.${NS}__sc`).forEach((card) => {
        const idx = Number(card.dataset.idx);
        card.addEventListener('input', (e) => {
          const k = e.target.dataset.k;
          if (!k) return;
          const val = e.target.value;
          const sc = currentScript.scenes[idx];
          if (k.includes('.')) {
            const [p, c] = k.split('.');
            sc[p] = { ...(sc[p] || {}), [c]: val };
          } else {
            sc[k] = val;
          }
          if (k === 'narration') {
            const secEl = card.querySelector('[data-role="sc-sec"]');
            if (secEl) secEl.textContent = `~${Math.round(_estSceneSec(val, lang))}s`;
            updateDurationBanner();
          }
        });
        card.addEventListener('change', (e) => {
          if (e.target.dataset.k === 'type') {
            currentScript.scenes[idx].type = e.target.value;
            draw();
          }
        });
        const del = card.querySelector('[data-del]');
        if (del) {
          del.addEventListener('click', () => {
            currentScript.scenes.splice(idx, 1);
            draw();
          });
        }
      });
    };

    draw();
    footMeta.textContent = 'Step 1 of 2 · Review or edit the script, then render video.';
    footBtns.innerHTML = `
      <button type="button" class="${NS}__btn" data-act="regen-script">Regenerate Script</button>
      <button type="button" class="${NS}__btn ${NS}__btn--primary" data-act="render">Generate Video &rarr;</button>
    `;
    footBtns.querySelector('[data-act="regen-script"]').addEventListener('click', () => loadScript(true));
    footBtns.querySelector('[data-act="render"]').addEventListener('click', () => kickOffRender(currentScript));
  }

  async function loadScript(force) {
    if (closed) return;
    renderProgress(18, force ? 'Regenerating video script (~1:30)...' : 'Generating editable video script...', 'Typically takes 3–6 seconds');
    try {
      const res = await authFetch(`/api/project/${encodeURIComponent(projectId)}/report/video/script`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ force: !!force }),
      });
      const json = await res.json().catch(() => ({}));
      if (closed) return;
      if (!res.ok || !json.success || !json.data) {
        renderError(json.error || `Failed to generate script (HTTP ${res.status})`, () => loadScript(force));
        return;
      }
      renderScriptEditor(json.data);
    } catch (e) {
      if (!closed) renderError(`Could not generate script: ${e.message || e}`, () => loadScript(force));
    }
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
      const dur = meta?.duration_s ? _fmtMinSec(meta.duration_s) : '';
      const mb = meta?.size_bytes ? `${(meta.size_bytes / 1048576).toFixed(1)} MB` : '';
      footMeta.textContent = [dur, mb, meta?.scenes ? `${meta.scenes} scenes` : ''].filter(Boolean).join(' · ');
      footBtns.innerHTML = `
        ${readonly ? '' : `<button type="button" class="${NS}__btn" data-act="edit-script">Edit Script</button>`}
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
      const editBtn = footBtns.querySelector('[data-act="edit-script"]');
      if (editBtn) editBtn.addEventListener('click', () => loadScript(false));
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
      lastStatus = data.status || 'idle';
      if (onStatusChange) onStatusChange(data);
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
      if (readonly) {
        renderError('No video has been generated for this shared report yet.');
      } else {
        await loadScript(false);
      }
    } catch (e) {
      if (!closed) renderError(`Status check failed: ${e.message || e}`);
    }
  }

  async function kickOffRender(storyboard) {
    if (closed) return;
    renderProgress(5, 'Saving script & starting render...');
    try {
      const res = await authFetch(`/api/project/${encodeURIComponent(projectId)}/report/video`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ force: true, storyboard }),
      });
      const json = await res.json().catch(() => ({}));
      if (!res.ok || !json.success) {
        renderError(json.error || `Failed to start video job (HTTP ${res.status})`, () => kickOffRender(storyboard));
        return;
      }
      const data = json.data || {};
      lastStatus = data.status || 'queued';
      if (onStatusChange) onStatusChange(data);
      if (data.status === 'done') {
        await renderDone(data);
        return;
      }
      renderProgress(data.progress || 6, data.stage || 'Queued...');
      pollTimer = setTimeout(poll, 1800);
    } catch (e) {
      if (!closed) renderError(`Could not start video generation: ${e.message || e}`, () => kickOffRender(storyboard));
    }
  }

  if (!projectId) {
    renderError('Video generation requires a saved simulation project.');
    return;
  }
  renderProgress(4, 'Checking video status...');
  poll();
}
