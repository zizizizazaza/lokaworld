// Login modal — popup sign-in with Google, X (Twitter), and email OTP.
// Replaces the full-screen login (screen 5) as the primary auth surface.
//
// Social buttons hand off to Privy's OAuth redirect flow (loginWithOAuth);
// the page navigates away and completeOAuthRedirect() finishes on return.
// Email is the existing two-step passwordless OTP. Singleton overlay,
// closes on backdrop / X / Escape. Self-injects its styles.

import {
  loginWithOAuth, requestEmailCode, verifyEmailCode,
  notifyLoggedIn, isLoginConfigured,
} from '../lib/auth.js';

const NS = 'loka-login-modal';

function _esc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

const GOOGLE_SVG = `<svg viewBox="0 0 18 18" width="18" height="18" aria-hidden="true"><path fill="#4285F4" d="M17.64 9.2c0-.64-.06-1.25-.16-1.84H9v3.48h4.84a4.14 4.14 0 0 1-1.8 2.72v2.26h2.92c1.71-1.57 2.68-3.89 2.68-6.62z"/><path fill="#34A853" d="M9 18c2.43 0 4.47-.8 5.96-2.18l-2.92-2.26c-.8.54-1.84.86-3.04.86-2.34 0-4.32-1.58-5.03-3.7H.96v2.33A9 9 0 0 0 9 18z"/><path fill="#FBBC05" d="M3.97 10.72a5.4 5.4 0 0 1 0-3.44V4.95H.96a9 9 0 0 0 0 8.1l3.01-2.33z"/><path fill="#EA4335" d="M9 3.58c1.32 0 2.5.45 3.44 1.35l2.58-2.58A9 9 0 0 0 .96 4.95l3.01 2.33C4.68 5.16 6.66 3.58 9 3.58z"/></svg>`;
const X_SVG = `<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path fill="currentColor" d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24h-6.66l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231 5.45-6.231zm-1.16 17.52h1.833L7.084 4.126H5.117L17.083 19.77z"/></svg>`;
const MAIL_SVG = `<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="1.6" d="M3 6.5h18v11H3z"/><path fill="none" stroke="currentColor" stroke-width="1.6" d="m3.5 7 8.5 6 8.5-6"/></svg>`;

let _open = false;

function _injectStyles() {
  if (document.getElementById(NS + '-style')) return;
  const style = document.createElement('style');
  style.id = NS + '-style';
  style.textContent = `
    @keyframes ${NS}-fade { from { opacity:0; } to { opacity:1; } }
    @keyframes ${NS}-pop {
      from { opacity:0; transform: translateY(10px) scale(0.98); }
      to   { opacity:1; transform: translateY(0) scale(1); }
    }
    .${NS} {
      position: fixed; inset: 0; z-index: 10000;
      background: rgba(20,18,14,0.45); backdrop-filter: blur(6px);
      display: flex; align-items: center; justify-content: center; padding: 24px;
      animation: ${NS}-fade 0.18s ease;
      font-family: 'Inter Tight', system-ui, -apple-system, sans-serif;
    }
    .${NS}__card {
      width: 100%; max-width: 420px; background: #fff; border-radius: 22px;
      box-shadow: 0 30px 80px rgba(0,0,0,0.22); padding: 40px 36px 28px;
      animation: ${NS}-pop 0.22s cubic-bezier(0.2,0.7,0.2,1); position: relative;
    }
    .${NS}__close {
      position: absolute; top: 16px; right: 16px; width: 32px; height: 32px;
      border-radius: 8px; background: transparent; color: rgba(0,0,0,0.4);
      font-size: 20px; line-height: 1; cursor: pointer; transition: background .15s, color .15s;
    }
    .${NS}__close:hover { background: rgba(0,0,0,0.05); color: rgba(0,0,0,0.7); }
    .${NS}__logo {
      width: 56px; height: 56px; border-radius: 16px; background: #18120b; color: #fff;
      display: flex; align-items: center; justify-content: center; margin: 0 auto 18px;
      font-family: 'Source Serif 4', Georgia, serif; font-size: 28px; font-style: italic;
    }
    .${NS}__title { text-align: center; font-size: 1.7rem; font-weight: 700; letter-spacing: -0.02em; color: #15110c; }
    .${NS}__sub { text-align: center; color: rgba(0,0,0,0.5); font-size: 1rem; margin-top: 6px; margin-bottom: 26px; }
    .${NS}__btn {
      width: 100%; display: flex; align-items: center; justify-content: center; gap: 12px;
      padding: 15px 18px; border-radius: 14px; border: 1px solid rgba(0,0,0,0.12);
      background: #fafafa; color: #15110c; font-size: 1rem; font-weight: 600; cursor: pointer;
      font-family: inherit; transition: border-color .15s, background .15s, transform .1s; margin-bottom: 12px;
    }
    .${NS}__btn:hover { background: #fff; border-color: rgba(0,0,0,0.28); }
    .${NS}__btn:active { transform: scale(0.99); }
    .${NS}__btn:disabled { opacity: 0.55; cursor: default; }
    .${NS}__divider { display: flex; align-items: center; gap: 12px; margin: 16px 0; color: rgba(0,0,0,0.35); font-size: 0.72rem; letter-spacing: 0.18em; font-weight: 600; }
    .${NS}__divider::before, .${NS}__divider::after { content: ''; flex: 1; height: 1px; background: rgba(0,0,0,0.1); }
    .${NS}__field { display: flex; align-items: center; gap: 10px; padding: 14px 16px; border: 1px solid rgba(0,0,0,0.14); border-radius: 14px; color: rgba(0,0,0,0.4); transition: border-color .15s, box-shadow .15s; }
    .${NS}__field:focus-within { border-color: #d97706; box-shadow: 0 0 0 3px rgba(217,119,6,0.14); color: #d97706; }
    .${NS}__field input { flex: 1; border: none; outline: none; background: transparent; font-family: inherit; font-size: 1rem; color: #15110c; }
    .${NS}__field input::placeholder { color: rgba(0,0,0,0.4); }
    .${NS}__submit {
      width: 100%; margin-top: 12px; padding: 15px; border-radius: 14px; border: none;
      background: #d97706; color: #fff; font-size: 1rem; font-weight: 600; cursor: pointer;
      font-family: inherit; transition: background .15s; }
    .${NS}__submit:hover { background: #b86405; }
    .${NS}__submit:disabled { opacity: 0.6; cursor: default; }
    .${NS}__err { color: #c0392b; font-size: 0.85rem; margin-top: 12px; text-align: center; min-height: 1.1em; }
    .${NS}__foot { text-align: center; color: rgba(0,0,0,0.4); font-size: 0.78rem; line-height: 1.5; margin-top: 22px; }
    .${NS}__back { background: none; border: none; color: rgba(0,0,0,0.5); font-family: inherit; font-size: 0.85rem; cursor: pointer; margin-top: 14px; display: block; margin-left: auto; margin-right: auto; }
    .${NS}__back:hover { color: #15110c; }
    .${NS}--disabled-note { text-align:center; color:#c0392b; font-size:0.85rem; background:#fdf0ee; border:1px solid #f5d0cb; border-radius:10px; padding:10px 12px; margin-bottom:18px; }
  `;
  document.head.appendChild(style);
}

export function closeLoginModal() {
  document.querySelectorAll('.' + NS).forEach(n => n.remove());
  _open = false;
}

export function openLoginModal() {
  if (_open) return;
  _injectStyles();
  closeLoginModal();
  _open = true;

  const configured = isLoginConfigured();

  const overlay = document.createElement('div');
  overlay.className = NS;
  overlay.innerHTML = `
    <div class="${NS}__card" role="dialog" aria-modal="true" aria-label="Sign in">
      <button class="${NS}__close" aria-label="Close">×</button>
      <div class="${NS}__logo">L</div>
      <div class="${NS}__title">Sign In</div>
      <div class="${NS}__sub">Continue to your LokaWorld workbench.</div>

      ${configured ? '' : `<div class="${NS}--disabled-note">VITE_PRIVY_APP_ID not set — login disabled.</div>`}

      <div data-step="choose">
        <button class="${NS}__btn" data-oauth="google" ${configured ? '' : 'disabled'}>${GOOGLE_SVG}<span>Continue with Google</span></button>
        <button class="${NS}__btn" data-oauth="twitter" ${configured ? '' : 'disabled'}>${X_SVG}<span>Continue with X</span></button>
        <div class="${NS}__divider">OR</div>
        <div class="${NS}__field">${MAIL_SVG}<input type="email" inputmode="email" autocomplete="email" placeholder="Enter your email address" data-email ${configured ? '' : 'disabled'}/></div>
        <button class="${NS}__submit" data-send ${configured ? '' : 'disabled'}>Send code →</button>
      </div>

      <div data-step="code" style="display:none;">
        <div class="${NS}__sub" style="margin-top:-10px;">We sent a 6-digit code to <b data-email-echo></b>.</div>
        <div class="${NS}__field"><input type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="6-digit code" data-code/></div>
        <button class="${NS}__submit" data-verify>Verify & sign in →</button>
        <button class="${NS}__back" data-back>← Use a different email</button>
      </div>

      <div class="${NS}__err" data-err></div>
      <div class="${NS}__foot">By continuing you agree to use Loka responsibly.</div>
    </div>
  `;

  document.body.appendChild(overlay);

  const card = overlay.querySelector('.' + NS + '__card');
  const errEl = overlay.querySelector('[data-err]');
  const stepChoose = overlay.querySelector('[data-step="choose"]');
  const stepCode = overlay.querySelector('[data-step="code"]');
  const emailInput = overlay.querySelector('[data-email]');
  const codeInput = overlay.querySelector('[data-code]');
  const sendBtn = overlay.querySelector('[data-send]');
  const verifyBtn = overlay.querySelector('[data-verify]');

  const setErr = (msg) => { errEl.textContent = msg || ''; };
  const busy = (btn, on, label) => {
    if (!btn) return;
    btn.disabled = on;
    if (on) { btn._label = btn.textContent; btn.textContent = label || 'Working…'; }
    else if (btn._label) { btn.textContent = btn._label; }
  };

  // ── close handlers ──
  const close = () => { document.removeEventListener('keydown', onKey); closeLoginModal(); };
  overlay.querySelector('.' + NS + '__close').addEventListener('click', close);
  overlay.addEventListener('click', (e) => { if (e.target === overlay) close(); });
  const onKey = (e) => { if (e.key === 'Escape') close(); };
  document.addEventListener('keydown', onKey);

  // ── OAuth (Google / X) ──
  overlay.querySelectorAll('[data-oauth]').forEach(btn => {
    btn.addEventListener('click', async () => {
      setErr('');
      const provider = btn.dataset.oauth;
      busy(btn, true, 'Redirecting…');
      // OAuth navigates away and reloads on return, so `currentScreen` is lost.
      // Remember where login was initiated (e.g. #studio) in sessionStorage so
      // the post-redirect handler can keep the user there instead of forcing
      // the dashboard. Survives the full-page reload; cleared after it's read.
      try { sessionStorage.setItem('loka:login-origin', window.location.hash || ''); } catch (_) {}
      try {
        await loginWithOAuth(provider); // navigates away on success
      } catch (e) {
        busy(btn, false);
        setErr(e.message || 'Could not start sign-in.');
      }
    });
  });

  // ── Email step 1: send code ──
  let pendingEmail = '';
  const doSend = async () => {
    setErr('');
    const email = (emailInput.value || '').trim();
    if (!email || !email.includes('@')) { setErr('Please enter a valid email address.'); return; }
    busy(sendBtn, true, 'Sending…');
    try {
      await requestEmailCode(email);
      pendingEmail = email;
      overlay.querySelector('[data-email-echo]').textContent = email;
      stepChoose.style.display = 'none';
      stepCode.style.display = '';
      setTimeout(() => codeInput.focus(), 50);
    } catch (e) {
      setErr(e.message || 'Could not send the code.');
    } finally {
      busy(sendBtn, false);
    }
  };
  sendBtn.addEventListener('click', doSend);
  emailInput.addEventListener('keydown', (e) => { if (e.key === 'Enter') doSend(); });

  // ── Email step 2: verify ──
  const doVerify = async () => {
    setErr('');
    const code = (codeInput.value || '').trim();
    if (code.length < 4) { setErr('Enter the 6-digit code.'); return; }
    busy(verifyBtn, true, 'Verifying…');
    try {
      const user = await verifyEmailCode(pendingEmail, code);
      notifyLoggedIn(user);   // main.js routes to dashboard
      close();
    } catch (e) {
      setErr(e.message || 'Verification failed.');
    } finally {
      busy(verifyBtn, false);
    }
  };
  verifyBtn.addEventListener('click', doVerify);
  codeInput.addEventListener('keydown', (e) => { if (e.key === 'Enter') doVerify(); });

  // ── back to email entry ──
  overlay.querySelector('[data-back]').addEventListener('click', () => {
    setErr('');
    stepCode.style.display = 'none';
    stepChoose.style.display = '';
    emailInput.focus();
  });

  if (configured) setTimeout(() => emailInput.focus(), 60);
}
