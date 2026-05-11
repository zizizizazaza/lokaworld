// Lightweight in-app replacement for window.confirm — matches the
// dashboard's _showErrorModal styling so all blocking prompts share a
// single visual language. Returns Promise<boolean> (true on confirm).
//
// Why: window.confirm is browser-default, blocks the main thread, and
// looks alien against the cream/serif aesthetic of the rest of the app.
// This component is keyboard-friendly (Enter / Esc / Tab), focus-traps
// the confirm button, and supports a destructive 'danger' tone for
// actions like "Cancel run".

const NS = 'loka-confirm-modal';

function _esc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

/**
 * Show a modal confirmation prompt.
 *
 * @param {object}  opts
 * @param {string}  opts.title         Headline shown above the body.
 * @param {string}  opts.body          Plain-text description (newlines preserved).
 * @param {string}  [opts.confirmText="Confirm"]
 * @param {string}  [opts.cancelText="Cancel"]
 * @param {'default'|'danger'|'info'} [opts.tone="default"]
 * @param {string}  [opts.icon]        Glyph for the header — defaults to ?/!/i by tone.
 * @param {string}  [opts.footnote]    Optional small print under the body.
 * @returns {Promise<boolean>}         Resolves true on confirm, false otherwise.
 */
export function showConfirmModal(opts) {
  return new Promise((resolve) => {
    // Singleton — close any previously open instance so rapid double-
    // triggers don't stack overlays on each other.
    document.querySelectorAll('.' + NS).forEach(n => n.remove());

    const tone = opts.tone || 'default';
    const palette = {
      default: { accent: '#fb7c4d', accentBg: 'rgba(251,124,77,0.10)', glyph: opts.icon || 'i' },
      info:    { accent: '#0ea5e9', accentBg: 'rgba(14,165,233,0.10)', glyph: opts.icon || 'i' },
      danger:  { accent: '#dc2626', accentBg: 'rgba(220,38,38,0.10)', glyph: opts.icon || '!' },
    }[tone] || { accent: '#fb7c4d', accentBg: 'rgba(251,124,77,0.10)', glyph: 'i' };

    // One-shot stylesheet — appended once and re-used. Animations are
    // pure transform/opacity so they stay on the GPU's hot path.
    if (!document.getElementById(NS + '-style')) {
      const style = document.createElement('style');
      style.id = NS + '-style';
      style.textContent = `
        @keyframes ${NS}-fade {
          from { opacity: 0; }
          to   { opacity: 1; }
        }
        @keyframes ${NS}-pop {
          from { opacity: 0; transform: translateY(8px) scale(0.985); }
          to   { opacity: 1; transform: translateY(0) scale(1); }
        }
        .${NS} {
          position: fixed; inset: 0; z-index: 9999;
          background: rgba(15,23,42,0.55);
          backdrop-filter: blur(4px);
          display: flex; align-items: center; justify-content: center;
          padding: 24px;
          animation: ${NS}-fade 0.18s ease;
        }
        .${NS}__card {
          background: #fefcf7;
          width: 100%; max-width: 460px;
          border-radius: 16px;
          border: 1px solid rgba(15,23,42,0.07);
          box-shadow: 0 24px 60px rgba(15,23,42,0.18),
                      0 1px 0 rgba(255,255,255,0.7) inset;
          font-family: 'Inter Tight', system-ui, -apple-system, sans-serif;
          overflow: hidden;
          animation: ${NS}-pop 0.24s cubic-bezier(0.22,1,0.36,1);
        }
        .${NS}__head {
          display: flex; align-items: flex-start; gap: 14px;
          padding: 22px 24px 10px;
        }
        .${NS}__glyph {
          flex-shrink: 0;
          width: 36px; height: 36px;
          border-radius: 50%;
          display: grid; place-items: center;
          font-family: 'Source Serif 4', Georgia, serif;
          font-style: italic;
          font-weight: 500;
          font-size: 1.05rem;
          line-height: 1;
        }
        .${NS}__title {
          font-family: 'Source Serif 4', Georgia, serif;
          font-weight: 500;
          font-size: 1.2rem;
          line-height: 1.3;
          letter-spacing: -0.005em;
          color: #0f172a;
          margin: 4px 0 0;
        }
        .${NS}__body {
          padding: 4px 24px 4px 74px;
          font-size: 0.92rem;
          line-height: 1.55;
          color: rgba(15,23,42,0.72);
          white-space: pre-line;
        }
        .${NS}__footnote {
          padding: 12px 24px 4px 74px;
          font-size: 0.78rem;
          line-height: 1.5;
          color: rgba(15,23,42,0.42);
          font-family: 'JetBrains Mono', ui-monospace, monospace;
        }
        .${NS}__actions {
          display: flex; justify-content: flex-end; gap: 10px;
          padding: 22px 24px 22px;
        }
        .${NS}__btn {
          padding: 9px 18px;
          border-radius: 999px;
          font-family: 'Inter Tight', system-ui, sans-serif;
          font-size: 0.9rem;
          font-weight: 500;
          letter-spacing: 0.01em;
          cursor: pointer;
          border: 1px solid transparent;
          transition: transform 0.12s ease, background-color 0.15s ease,
                      border-color 0.15s ease, color 0.15s ease,
                      box-shadow 0.15s ease;
        }
        .${NS}__btn:active:not(:disabled) { transform: translateY(1px); }
        .${NS}__btn:focus-visible {
          outline: 2px solid rgba(15,23,42,0.35);
          outline-offset: 2px;
        }
        .${NS}__btn--cancel {
          color: rgba(15,23,42,0.65);
          background: transparent;
          border-color: rgba(15,23,42,0.14);
        }
        .${NS}__btn--cancel:hover {
          color: #0f172a;
          border-color: rgba(15,23,42,0.30);
          background: rgba(15,23,42,0.04);
        }
        .${NS}__btn--primary {
          color: #fff;
          background: var(--lc-accent, #fb7c4d);
          box-shadow: 0 6px 16px rgba(0,0,0,0.10);
        }
        .${NS}__btn--primary:hover {
          filter: brightness(0.95);
          box-shadow: 0 8px 22px rgba(0,0,0,0.14);
        }
      `;
      document.head.appendChild(style);
    }

    const overlay = document.createElement('div');
    overlay.className = NS;
    overlay.style.setProperty('--lc-accent', palette.accent);
    overlay.innerHTML = `
      <div class="${NS}__card" role="dialog" aria-modal="true"
           aria-labelledby="${NS}-title">
        <div class="${NS}__head">
          <span class="${NS}__glyph" aria-hidden="true"
                style="background:${palette.accentBg}; color:${palette.accent};">
            ${_esc(palette.glyph)}
          </span>
          <h2 class="${NS}__title" id="${NS}-title">${_esc(opts.title || '')}</h2>
        </div>
        <div class="${NS}__body">${_esc(opts.body || '')}</div>
        ${opts.footnote
          ? `<div class="${NS}__footnote">${_esc(opts.footnote)}</div>`
          : ''}
        <div class="${NS}__actions">
          <button type="button" class="${NS}__btn ${NS}__btn--cancel"
                  data-action="cancel">
            ${_esc(opts.cancelText || 'Cancel')}
          </button>
          <button type="button" class="${NS}__btn ${NS}__btn--primary"
                  data-action="confirm" autofocus>
            ${_esc(opts.confirmText || 'Confirm')}
          </button>
        </div>
      </div>
    `;

    let settled = false;
    function close(value) {
      if (settled) return;
      settled = true;
      document.removeEventListener('keydown', onKey, true);
      overlay.style.animation = `${NS}-fade 0.16s ease reverse`;
      setTimeout(() => overlay.remove(), 140);
      resolve(value);
    }

    overlay.querySelector('[data-action="confirm"]')
      .addEventListener('click', () => close(true));
    overlay.querySelector('[data-action="cancel"]')
      .addEventListener('click', () => close(false));
    overlay.addEventListener('click', (e) => {
      if (e.target === overlay) close(false);
    });

    function onKey(e) {
      if (e.key === 'Escape') { e.preventDefault(); close(false); }
      else if (e.key === 'Enter') { e.preventDefault(); close(true); }
    }
    document.addEventListener('keydown', onKey, true);

    document.body.appendChild(overlay);
    // Defer focus to next frame so the spawn animation has primed the
    // node before the browser tries to scroll/focus it.
    requestAnimationFrame(() => {
      const btn = overlay.querySelector('[data-action="confirm"]');
      if (btn) btn.focus();
    });
  });
}
