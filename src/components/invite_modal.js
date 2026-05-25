// Invite-code gate modal. Shown when a user clicks "Generate plan"
// without a valid invite code stored locally. Backend's INVITE_CODES
// env list is the source of truth — this modal sends the entered code
// to /api/auth/check-invite for validation before storing it.
//
// Returns a Promise<string|null> — the redeemed code on success, null
// if the user cancelled. Caller is expected to halt the plan flow when
// it gets null.

import { authFetch } from '../lib/api.js';
import { setInviteCode } from '../lib/invite.js';

const NS = 'loka-invite-modal';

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
      width: 100%; max-width: 460px;
      border-radius: 16px;
      border: 1px solid rgba(15,23,42,0.07);
      box-shadow: 0 24px 60px rgba(15,23,42,0.18),
                  0 1px 0 rgba(255,255,255,0.7) inset;
      animation: ${NS}-pop 0.24s cubic-bezier(0.22,1,0.36,1);
      overflow: hidden;
    }
    .${NS}__head { padding: 24px 26px 8px; }
    .${NS}__title {
      font-family: 'Source Serif 4', Georgia, serif;
      font-weight: 500; font-size: 1.4rem;
      line-height: 1.25; letter-spacing: -0.005em;
      color: #0f172a; margin: 0;
    }
    .${NS}__body {
      padding: 8px 26px 0;
      font-size: 0.93rem; line-height: 1.55;
      color: rgba(15,23,42,0.65);
    }
    .${NS}__form { padding: 18px 26px 4px; }
    .${NS}__input {
      width: 100%;
      padding: 13px 16px;
      border-radius: 10px;
      border: 1px solid rgba(15,23,42,0.16);
      background: #ffffff;
      font-family: 'Inter Tight', system-ui, sans-serif;
      font-size: 0.95rem;
      color: #0f172a;
      letter-spacing: 0.01em;
      box-sizing: border-box;
      transition: border-color 0.15s ease, box-shadow 0.15s ease;
    }
    .${NS}__input:focus {
      outline: none;
      border-color: rgba(251,124,77,0.7);
      box-shadow: 0 0 0 3px rgba(251,124,77,0.15);
    }
    .${NS}__input::placeholder {
      color: rgba(15,23,42,0.30);
      letter-spacing: 0.02em;
    }
    .${NS}__error {
      margin: 10px 0 0;
      padding: 9px 12px;
      border-radius: 8px;
      background: rgba(220,38,38,0.08);
      border: 1px solid rgba(220,38,38,0.25);
      color: #b91c1c;
      font-size: 0.86rem;
      line-height: 1.45;
      display: none;
    }
    .${NS}__error.is-visible { display: block; }
    .${NS}__actions {
      display: flex; justify-content: flex-end; gap: 10px;
      padding: 22px 26px;
    }
    .${NS}__btn {
      padding: 10px 22px;
      border-radius: 999px;
      font-family: 'Inter Tight', system-ui, sans-serif;
      font-size: 0.92rem; font-weight: 500;
      cursor: pointer;
      border: 1px solid transparent;
      transition: transform 0.12s ease, background-color 0.15s ease,
                  border-color 0.15s ease, color 0.15s ease,
                  box-shadow 0.15s ease;
    }
    .${NS}__btn:active:not(:disabled) { transform: translateY(1px); }
    .${NS}__btn--ghost {
      color: rgba(15,23,42,0.65);
      background: transparent;
      border-color: rgba(15,23,42,0.14);
    }
    .${NS}__btn--ghost:hover { color: #0f172a; border-color: rgba(15,23,42,0.30); }
    .${NS}__btn--primary {
      color: #fff;
      background: #fb7c4d;
      box-shadow: 0 6px 16px rgba(251,124,77,0.25);
    }
    .${NS}__btn--primary:hover { filter: brightness(0.96); }
    .${NS}__btn--primary:disabled {
      opacity: 0.55; cursor: progress;
      box-shadow: none;
    }
    .${NS}__hint {
      padding: 0 26px 22px;
      font-size: 12px;
      color: rgba(15,23,42,0.48);
      line-height: 1.5;
    }
  `;
  document.head.appendChild(style);
}

/**
 * Show the invite-code modal. Resolves with:
 *   - the redeemed code (string) on success
 *   - null if the user cancelled (Esc / clicked outside / Cancel button)
 */
export function openInviteModal() {
  _injectStyles();
  return new Promise((resolve) => {
    document.querySelectorAll('.' + NS).forEach(n => n.remove());

    const overlay = document.createElement('div');
    overlay.className = NS;
    overlay.innerHTML = `
      <div class="${NS}__card" role="dialog" aria-modal="true"
           aria-labelledby="${NS}-title">
        <div class="${NS}__head">
          <h2 class="${NS}__title" id="${NS}-title">Enter your invite code</h2>
        </div>
        <div class="${NS}__body">
          LokaWorld is currently in private beta. Enter the access code your
          team shared with you to run a simulation.
        </div>
        <form class="${NS}__form" novalidate>
          <input type="text" class="${NS}__input" id="${NS}-input"
                 placeholder="LOKA-XXXX-XXXX"
                 autocomplete="off" autocapitalize="characters" spellcheck="false" />
          <div class="${NS}__error" id="${NS}-error"></div>
        </form>
        <div class="${NS}__hint">
          Don't have one? Reach out to your contact at LokaWorld.
        </div>
        <div class="${NS}__actions">
          <button type="button" class="${NS}__btn ${NS}__btn--ghost"
                  data-action="cancel">Cancel</button>
          <button type="button" class="${NS}__btn ${NS}__btn--primary"
                  data-action="submit">Unlock</button>
        </div>
      </div>
    `;
    document.body.appendChild(overlay);

    const inputEl = overlay.querySelector(`#${NS}-input`);
    const errorEl = overlay.querySelector(`#${NS}-error`);
    const submitBtn = overlay.querySelector('[data-action="submit"]');
    const cancelBtn = overlay.querySelector('[data-action="cancel"]');

    let settled = false;
    function finish(value) {
      if (settled) return;
      settled = true;
      document.removeEventListener('keydown', onKey, true);
      overlay.style.animation = `${NS}-fade 0.16s ease reverse`;
      setTimeout(() => overlay.remove(), 140);
      resolve(value);
    }

    function showError(msg) {
      errorEl.textContent = msg;
      errorEl.classList.add('is-visible');
    }
    function clearError() {
      errorEl.classList.remove('is-visible');
      errorEl.textContent = '';
    }

    async function trySubmit() {
      const code = (inputEl.value || '').trim();
      if (!code) { showError('Please enter an invite code.'); return; }
      submitBtn.disabled = true;
      submitBtn.textContent = 'Checking…';
      clearError();
      try {
        const res = await authFetch('/api/auth/check-invite', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ code }),
        });
        const body = await res.json().catch(() => ({}));
        if (res.ok && body && body.success && body.data && body.data.valid) {
          setInviteCode(code);
          finish(code);
          return;
        }
        // Backend either returned 200 with valid=false, or a 4xx error
        showError(
          (body && body.error) ||
          'That code didn\'t work. Check the spelling or ask your contact.'
        );
      } catch (e) {
        showError('Could not reach the server. Check your connection and try again.');
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = 'Unlock';
      }
    }

    submitBtn.addEventListener('click', trySubmit);
    cancelBtn.addEventListener('click', () => finish(null));
    overlay.addEventListener('click', (e) => {
      if (e.target === overlay) finish(null);
    });
    inputEl.addEventListener('input', clearError);
    overlay.querySelector('form').addEventListener('submit', (e) => {
      e.preventDefault();
      trySubmit();
    });

    function onKey(e) {
      if (e.key === 'Escape') { e.preventDefault(); finish(null); }
      if (e.key === 'Enter' && document.activeElement === inputEl) {
        e.preventDefault();
        trySubmit();
      }
    }
    document.addEventListener('keydown', onKey, true);

    requestAnimationFrame(() => inputEl.focus());
  });
}
