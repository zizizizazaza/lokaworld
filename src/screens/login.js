// Login screen — Privy email + OTP, two-step.
// Editorial design matching LokaWorld's serif/orange palette.
// Step 1: enter email → click "Send code" → OTP sent.
// Step 2: enter 6-digit code → click "Sign in" → tokens saved.

import {
  requestEmailCode, verifyEmailCode, notifyLoggedIn, isLoginConfigured,
} from '../lib/auth.js';

export function createLogin() {
  const el = document.createElement('div');
  el.className = 'screen flow-screen flow-screen--login';
  el.id = 'screen-login';
  el.style.cssText = `
    display: none;
    background: #faf8f4;
    min-height: 100vh;
    width: 100%;
    position: relative;
    overflow: hidden;
  `;

  el.innerHTML = `
    <!-- Decorative background — one quiet warmth, no layered noise -->
    <div aria-hidden="true" style="position:absolute; inset:0; overflow:hidden;
                                    pointer-events:none; z-index:0;">
      <div class="login-bg-glow"
           style="position:absolute; top:-180px; right:-160px;
                  width:560px; height:560px; border-radius:50%;
                  background:radial-gradient(closest-side,
                              rgba(251,124,77,0.10),
                              rgba(251,124,77,0) 72%);
                  will-change:transform;"></div>
      <!-- horizon hairline anchoring the editorial composition -->
      <div class="login-horizon"
           style="position:absolute; left:0; right:0; top:88px; height:1px;
                  background:linear-gradient(90deg,
                              rgba(15,23,42,0) 0%,
                              rgba(15,23,42,0.07) 18%,
                              rgba(15,23,42,0.07) 82%,
                              rgba(15,23,42,0) 100%);
                  transform-origin:center; transform:scaleX(0);"></div>
    </div>

    <!-- Top brand bar (minimal — no nav) -->
    <header style="position:relative; z-index:2; padding:28px 40px;
                   display:flex; align-items:center; justify-content:space-between;
                   font-family:'Inter Tight', system-ui, sans-serif;">
      <div style="display:flex; align-items:center; gap:10px;">
        <span style="display:inline-block; width:8px; height:8px; border-radius:50%;
                     background:#fb7c4d;
                     box-shadow:0 0 0 4px rgba(251,124,77,0.14);"></span>
        <span style="font-family:'Source Serif 4', Georgia, serif; font-weight:500;
                     font-size:18px; letter-spacing:-0.015em; color:#0f172a;">LokaWorld</span>
        <span title="LokaWorld is in beta — features and accuracy are still evolving."
              style="display:inline-flex; align-items:center; padding:2px 8px;
                     border-radius:999px; background:rgba(251,124,77,0.10);
                     color:#c2410c; border:1px solid rgba(251,124,77,0.35);
                     font-family:'Inter Tight',system-ui,sans-serif;
                     font-size:10px; font-weight:700; letter-spacing:0.10em;
                     line-height:1.4; cursor:help; user-select:none;">
          BETA
        </span>
      </div>
      <button type="button" id="login-back-home"
              style="background:none; border:none; cursor:pointer;
                     font-family:inherit; font-size:13px; color:#64748b;
                     padding:6px 10px; border-radius:6px;">
        ← back to home
      </button>
    </header>

    <!-- Two-column layout: hero copy (left) + auth card (right) -->
    <main style="position:relative; z-index:2; max-width:1100px; margin:0 auto;
                 padding:48px 40px 80px;
                 display:grid; grid-template-columns: 1.1fr 0.9fr;
                 gap:64px; align-items:center;
                 font-family:'Inter Tight', system-ui, sans-serif;">

      <!-- Left: editorial hero copy -->
      <section class="login-left">
        <div style="display:inline-flex; align-items:center; gap:9px;
                    padding:5px 12px 5px 10px;
                    background:rgba(251,124,77,0.08);
                    border-radius:999px;
                    font-family:'JetBrains Mono', monospace; font-size:10.5px;
                    color:#c25a32; font-weight:600; letter-spacing:0.14em;
                    text-transform:uppercase; margin-bottom:26px;">
          <span style="display:inline-block; width:5px; height:5px;
                       border-radius:50%; background:#fb7c4d;
                       box-shadow:0 0 0 3px rgba(251,124,77,0.18);"></span>
          Sign in
        </div>
        <h1 class="login-h1"
            style="font-family:'Source Serif 4', Georgia, serif;
                   font-weight:400; font-size:clamp(2.4rem, 4.5vw, 3.8rem);
                   line-height:1.1; letter-spacing:-0.02em; color:#0f172a;
                   margin:0 0 20px;">
          <span class="word" style="--i:0">Welcome</span>
          <span class="word" style="--i:1">back</span>
          <span class="word" style="--i:2">to</span>
          <span class="word" style="--i:3">the</span>
          <em style="font-style:italic; color:#fb7c4d;">
            <span class="word" style="--i:4">simulation</span>
            <span class="word" style="--i:5">lab.</span>
          </em>
        </h1>
        <p class="login-anim" style="--anim-d:520ms;
                  font-family:'Source Serif 4', Georgia, serif;
                  font-size:18px; line-height:1.65; color:#475569;
                  margin:0 0 32px; max-width:480px;">
          Spin up thousands of autonomous agents, watch them debate,
          and read the report they wrote — all signed to your account
          so every run is one click away tomorrow.
        </p>

        <!-- Three quick value props — editorial serif numerals over hairline rules -->
        <ul class="login-props login-anim" style="--anim-d:620ms">
          <li>
            <span class="login-props__num">01</span>
            <div>
              <div class="login-props__title">Your runs, saved</div>
              <div class="login-props__body">
                Every plan and report stays on your dashboard, ready to revisit.
              </div>
            </div>
          </li>
          <li>
            <span class="login-props__num">02</span>
            <div>
              <div class="login-props__title">Resume anywhere</div>
              <div class="login-props__body">
                Pick up running simulations from another tab or device.
              </div>
            </div>
          </li>
          <li>
            <span class="login-props__num">03</span>
            <div>
              <div class="login-props__title">No password to forget</div>
              <div class="login-props__body">
                We email you a 6-digit code. That's it.
              </div>
            </div>
          </li>
        </ul>
      </section>

      <!-- Right: the auth card -->
      <section class="login-right">
        <div id="login-misconfig" style="display:none; padding:14px 16px;
             background:#fef3c7; border:1px solid #fbbf24; border-radius:8px;
             font-size:13px; color:#92400e; margin-bottom:20px;
             font-family:inherit; align-items:flex-start; gap:10px;">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true" style="flex-shrink:0;margin-top:1px;">
            <path stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z"/>
          </svg>
          <span><code style="font-family:'JetBrains Mono', monospace;">VITE_PRIVY_APP_ID</code>
          not set. Add it to <code style="font-family:'JetBrains Mono', monospace;">.env</code>
          and restart the frontend container.</span>
        </div>

        <form id="login-form"
              style="background:#fff; padding:36px 34px;
                     border-radius:18px; border:1px solid rgba(15,23,42,0.06);
                     box-shadow:
                       inset 0 1px 0 rgba(255,255,255,0.7),
                       0 1px 2px rgba(15,23,42,0.03),
                       0 4px 12px rgba(15,23,42,0.03),
                       0 18px 44px -8px rgba(15,23,42,0.07);
                     transition: box-shadow 0.25s ease;">

          <!-- Step 1: email -->
          <div id="login-step-email">
            <div style="margin-bottom:22px;">
              <h2 style="font-family:'Source Serif 4', Georgia, serif;
                         font-size:22px; font-weight:500; line-height:1.3;
                         color:#0f172a; margin:0 0 6px;">
                Sign in <em style="font-style:italic; color:#fb7c4d;">with email</em>
              </h2>
              <p style="font-size:13px; color:#64748b; margin:0; line-height:1.55;">
                We'll send a 6-digit code to confirm it's you.
              </p>
            </div>

            <label for="login-email" style="display:block; font-size:12px; font-weight:600;
                         color:#475569; margin-bottom:8px; letter-spacing:0.02em;">
              Email address
            </label>
            <input type="email" id="login-email" required autocomplete="email"
                   placeholder="you@example.com"
                   style="width:100%; box-sizing:border-box; padding:14px 15px;
                          font-size:14.5px; border:1px solid rgba(15,23,42,0.12);
                          border-radius:10px; outline:none;
                          font-family:inherit; color:#0f172a;
                          transition:border-color 0.18s, box-shadow 0.18s, background 0.18s;
                          background:#fafaf8;" />

            <button type="button" id="login-send-code"
                    style="width:100%; margin-top:18px; padding:13px;
                           background:#ea6a3c;
                           color:#fff; border:none;
                           border-radius:10px; font-size:14px; font-weight:600;
                           cursor:pointer; font-family:inherit;
                           letter-spacing:0.005em;
                           box-shadow:
                             inset 0 1px 0 rgba(255,255,255,0.18),
                             inset 0 -1px 0 rgba(0,0,0,0.08),
                             0 1px 2px rgba(15,23,42,0.06);
                           transition:transform 0.12s cubic-bezier(0.16,1,0.3,1),
                                      box-shadow 0.18s ease,
                                      background 0.18s ease;">
              Send code →
            </button>
          </div>

          <!-- Step 2: code -->
          <div id="login-step-code" style="display:none;">
            <div style="margin-bottom:22px;">
              <h2 style="font-family:'Source Serif 4', Georgia, serif;
                         font-size:22px; font-weight:500; line-height:1.3;
                         color:#0f172a; margin:0 0 6px;">
                Check your <em style="font-style:italic; color:#fb7c4d;">inbox</em>
              </h2>
              <p style="font-size:13px; color:#64748b; margin:0; line-height:1.55;">
                We sent a code to <b id="login-email-echo" style="color:#0f172a;"></b>.
                <button type="button" id="login-back"
                        style="background:none;border:none;color:#fb7c4d;
                               cursor:pointer;padding:0;font:inherit;
                               text-decoration:underline; margin-left:4px;">
                  change
                </button>
              </p>
            </div>

            <label for="login-code" style="display:block; font-size:12px; font-weight:600;
                         color:#475569; margin-bottom:8px; letter-spacing:0.02em;">
              Verification code
            </label>
            <input type="text" id="login-code" name="code" required autocomplete="one-time-code"
                   inputmode="numeric" pattern="[0-9]{6}"
                   placeholder="000000" maxlength="6"
                   style="width:100%; box-sizing:border-box; padding:16px 14px;
                          font-size:24px; letter-spacing:0.55em; text-align:center;
                          border:1px solid rgba(15,23,42,0.12); border-radius:10px;
                          outline:none; color:#0f172a;
                          font-family:'JetBrains Mono', monospace;
                          font-feature-settings:'tnum' 1, 'lnum' 1;
                          background:#fafaf8;
                          transition:border-color 0.18s, box-shadow 0.18s, background 0.18s;" />

            <button type="submit" id="login-submit"
                    style="width:100%; margin-top:18px; padding:13px;
                           background:#ea6a3c;
                           color:#fff; border:none;
                           border-radius:10px; font-size:14px; font-weight:600;
                           cursor:pointer; font-family:inherit;
                           letter-spacing:0.005em;
                           box-shadow:
                             inset 0 1px 0 rgba(255,255,255,0.18),
                             inset 0 -1px 0 rgba(0,0,0,0.08),
                             0 1px 2px rgba(15,23,42,0.06);
                           transition:transform 0.12s cubic-bezier(0.16,1,0.3,1),
                                      box-shadow 0.18s ease,
                                      background 0.18s ease;">
              Sign in
            </button>
          </div>

          <div id="login-error" role="alert" aria-live="polite" style="display:none; margin-top:16px;
               padding:11px 13px; background:#fef2f2; border:1px solid #fecaca;
               color:#b91c1c; border-radius:8px; font-size:13px; line-height:1.5;
               font-family:inherit;"></div>
        </form>

        <p style="margin:20px 4px 0; font-size:12px; color:#64748b;
                  text-align:center; line-height:1.55;
                  font-family:inherit;">
          By signing in you agree to use Loka responsibly.
        </p>
      </section>
    </main>

    <!-- Login screen styles -->
    <style>
      /* Editorial value-prop list — serif numerals over hairlines */
      #screen-login .login-props {
        list-style:none; padding:0; margin:0;
        max-width:460px;
        border-top:1px solid rgba(15,23,42,0.08);
      }
      #screen-login .login-props li {
        display:flex; gap:22px; align-items:flex-start;
        padding:18px 0;
        border-bottom:1px solid rgba(15,23,42,0.08);
      }
      #screen-login .login-props__num {
        flex-shrink:0; min-width:28px;
        font-family:'Source Serif 4', Georgia, serif;
        font-style:italic; font-weight:400;
        font-size:15px; color:#fb7c4d;
        letter-spacing:0.01em;
        padding-top:1px;
        font-feature-settings:'lnum' 1;
      }
      #screen-login .login-props__title {
        font-weight:600; font-size:14px; color:#0f172a;
        letter-spacing:-0.005em; margin-bottom:3px;
      }
      #screen-login .login-props__body {
        font-size:13px; color:#64748b; line-height:1.55;
      }

      @media (max-width: 860px) {
        #screen-login main {
          grid-template-columns: 1fr !important;
          gap: 36px !important;
          padding: 24px !important;
        }
        #screen-login main h1 {
          font-size: 32px !important;
        }
      }
      #screen-login input:focus {
        border-color: #fb7c4d !important;
        box-shadow: 0 0 0 4px rgba(251,124,77,0.12) !important;
        background: #fff !important;
      }
      #screen-login form:focus-within {
        box-shadow:
          inset 0 1px 0 rgba(255,255,255,0.7),
          0 1px 2px rgba(15,23,42,0.03),
          0 6px 16px rgba(15,23,42,0.04),
          0 22px 56px -10px rgba(15,23,42,0.10) !important;
      }
      #screen-login button:hover:not(:disabled) {
        transform: translateY(-1px);
        background: #fb7c4d !important;
        box-shadow:
          inset 0 1px 0 rgba(255,255,255,0.22),
          inset 0 -1px 0 rgba(0,0,0,0.08),
          0 6px 16px rgba(234,106,60,0.22) !important;
      }
      #screen-login button:active:not(:disabled) {
        transform: translateY(0) scale(0.985);
      }
      #screen-login #login-send-code:focus-visible,
      #screen-login #login-submit:focus-visible {
        outline: 2px solid #fb7c4d;
        outline-offset: 3px;
      }
      #screen-login #login-back:focus-visible {
        outline: 2px solid #fb7c4d;
        outline-offset: 2px;
        border-radius: 2px;
      }
      #login-back-home:focus-visible {
        outline: 2px solid #fb7c4d;
        outline-offset: 2px;
      }
      #login-back-home:hover {
        background: rgba(0,0,0,0.04) !important;
        color: #0f172a !important;
      }
      /* ═══ MOTION LAYER ═══ */

      /* Hero word-by-word reveal */
      #screen-login .login-h1 .word {
        display:inline-block;
        opacity:0;
        transform:translateY(22px);
        transition:opacity 0.7s cubic-bezier(0.16,1,0.3,1),
                   transform 0.85s cubic-bezier(0.16,1,0.3,1);
        transition-delay:calc(var(--i, 0) * 70ms + 120ms);
        will-change:transform, opacity;
      }
      #screen-login[data-mounted] .login-h1 .word {
        opacity:1; transform:translateY(0);
      }

      /* Generic mount fade-up — for paragraph + value-prop list */
      #screen-login .login-anim {
        opacity:0;
        transform:translateY(14px);
        transition:opacity 0.75s cubic-bezier(0.16,1,0.3,1),
                   transform 0.8s cubic-bezier(0.16,1,0.3,1);
        transition-delay:var(--anim-d, 0ms);
      }
      #screen-login[data-mounted] .login-anim {
        opacity:1; transform:translateY(0);
      }

      /* Value-prop rows cascade after the list itself fades in */
      #screen-login .login-props li {
        opacity:0;
        transform:translateY(8px);
        transition:opacity 0.55s cubic-bezier(0.16,1,0.3,1),
                   transform 0.6s cubic-bezier(0.16,1,0.3,1);
      }
      #screen-login[data-mounted] .login-props li {
        opacity:1; transform:translateY(0);
      }
      #screen-login[data-mounted] .login-props li:nth-child(1) { transition-delay:780ms; }
      #screen-login[data-mounted] .login-props li:nth-child(2) { transition-delay:860ms; }
      #screen-login[data-mounted] .login-props li:nth-child(3) { transition-delay:940ms; }

      /* Right column form card — slide in from right with spring-ish curve */
      #screen-login .login-right {
        opacity:0;
        transform:translateX(28px);
        transition:opacity 0.85s cubic-bezier(0.16,1,0.3,1),
                   transform 0.9s cubic-bezier(0.16,1,0.3,1);
        transition-delay:340ms;
      }
      #screen-login[data-mounted] .login-right {
        opacity:1; transform:translateX(0);
      }

      /* Horizon hairline draws across after mount */
      #screen-login .login-horizon {
        transition:transform 1.2s cubic-bezier(0.16,1,0.3,1) 200ms;
      }
      #screen-login[data-mounted] .login-horizon {
        transform:scaleX(1);
      }

      /* Background glow — slow perpetual breathing drift */
      #screen-login .login-bg-glow {
        animation: loginBgDrift 24s ease-in-out infinite;
      }
      @keyframes loginBgDrift {
        0%, 100% { transform: translate(0, 0) scale(1); opacity:1; }
        50%      { transform: translate(-22px, 16px) scale(1.06); opacity:0.92; }
      }

      /* Step transition — email → code (and back) */
      #screen-login .login-step--exit {
        animation: loginStepOut 0.22s cubic-bezier(0.4,0,1,1) forwards;
      }
      #screen-login .login-step--enter {
        animation: loginStepIn 0.42s cubic-bezier(0.16,1,0.3,1);
      }
      @keyframes loginStepOut {
        from { opacity:1; transform:translateY(0); }
        to   { opacity:0; transform:translateY(-8px); }
      }
      @keyframes loginStepIn {
        from { opacity:0; transform:translateY(10px); }
        to   { opacity:1; transform:translateY(0); }
      }

      /* Loading button shimmer — tasteful sheen sweeping across */
      #screen-login button {
        position:relative;
        overflow:hidden;
      }
      #screen-login button[data-loading="true"]::after {
        content:''; position:absolute; inset:0;
        background:linear-gradient(110deg,
                    transparent 0%,
                    rgba(255,255,255,0.30) 50%,
                    transparent 100%);
        transform:translateX(-100%);
        animation: loginBtnSheen 1.4s cubic-bezier(0.4,0,0.2,1) infinite;
        pointer-events:none;
      }
      @keyframes loginBtnSheen {
        0%   { transform:translateX(-100%); }
        100% { transform:translateX(100%); }
      }

      /* OTP code input — gentle pulse on each keystroke */
      #screen-login #login-code.is-tick {
        animation: loginCodeTick 0.32s cubic-bezier(0.16,1,0.3,1);
      }
      @keyframes loginCodeTick {
        0%   { transform:scale(1); }
        45%  { transform:scale(1.012); }
        100% { transform:scale(1); }
      }

      /* Error toast slide-in */
      #screen-login #login-error[style*="display: block"],
      #screen-login #login-error:not([style*="display: none"]):not([style*="display:none"]) {
        animation: loginErrSlide 0.35s cubic-bezier(0.16,1,0.3,1);
      }
      @keyframes loginErrSlide {
        from { opacity:0; transform:translateY(-6px); }
        to   { opacity:1; transform:translateY(0); }
      }

      @media (prefers-reduced-motion: reduce) {
        #screen-login button:hover:not(:disabled) {
          transform: none !important;
        }
        #screen-login .login-h1 .word,
        #screen-login .login-anim,
        #screen-login .login-props li,
        #screen-login .login-right,
        #screen-login .login-horizon {
          opacity:1 !important;
          transform:none !important;
          transition:none !important;
        }
        #screen-login .login-horizon { transform:scaleX(1) !important; }
        #screen-login .login-bg-glow,
        #screen-login button[data-loading="true"]::after,
        #screen-login #login-code.is-tick,
        #screen-login #login-error {
          animation:none !important;
        }
      }
    </style>
  `;

  const formEl     = el.querySelector('#login-form');
  const stepEmail  = el.querySelector('#login-step-email');
  const stepCode   = el.querySelector('#login-step-code');
  const emailInput = el.querySelector('#login-email');
  const codeInput  = el.querySelector('#login-code');
  const sendBtn    = el.querySelector('#login-send-code');
  const submitBtn  = el.querySelector('#login-submit');
  const errorEl    = el.querySelector('#login-error');
  const echoEl     = el.querySelector('#login-email-echo');
  const backBtn    = el.querySelector('#login-back');
  const homeBtn    = el.querySelector('#login-back-home');

  if (!isLoginConfigured()) {
    const mc = el.querySelector('#login-misconfig');
    mc.style.display = 'flex';
  }

  function showError(msg) {
    errorEl.textContent = msg;
    errorEl.style.display = 'block';
  }
  function clearError() {
    errorEl.textContent = '';
    errorEl.style.display = 'none';
  }

  homeBtn.addEventListener('click', () => {
    // Bounce back to landing without dispatching auth events.
    window.dispatchEvent(new CustomEvent('loka:goto-home'));
  });

  // Animated swap between the two form steps (email ↔ code).
  // Plays an exit animation on the outgoing step, swaps display, then
  // plays an entry animation on the incoming step.
  function _swapStep(outEl, inEl, onDone) {
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduced) {
      outEl.style.display = 'none';
      inEl.style.display = '';
      if (onDone) onDone();
      return;
    }
    outEl.classList.add('login-step--exit');
    setTimeout(() => {
      outEl.style.display = 'none';
      outEl.classList.remove('login-step--exit');
      inEl.style.display = '';
      inEl.classList.add('login-step--enter');
      setTimeout(() => inEl.classList.remove('login-step--enter'), 460);
      if (onDone) onDone();
    }, 220);
  }

  function _setLoading(btn, on, label) {
    if (on) {
      btn.dataset.originalLabel = btn.textContent;
      btn.setAttribute('data-loading', 'true');
      btn.disabled = true;
      btn.textContent = label;
    } else {
      btn.removeAttribute('data-loading');
      btn.disabled = false;
      btn.textContent = btn.dataset.originalLabel || label;
      delete btn.dataset.originalLabel;
    }
  }

  sendBtn.addEventListener('click', async () => {
    clearError();
    const email = (emailInput.value || '').trim();
    if (!email || !email.includes('@')) {
      showError('Please enter a valid email address.');
      emailInput.focus();
      return;
    }
    _setLoading(sendBtn, true, 'Sending');
    try {
      await requestEmailCode(email);
      echoEl.textContent = email;
      _swapStep(stepEmail, stepCode, () => codeInput.focus());
    } catch (err) {
      showError(err.message || 'Failed to send code.');
    } finally {
      _setLoading(sendBtn, false, 'Send code →');
    }
  });

  backBtn.addEventListener('click', () => {
    clearError();
    _swapStep(stepCode, stepEmail, () => {
      codeInput.value = '';
      emailInput.focus();
    });
  });

  // Code input — gentle scale pulse on each keystroke for tactile feel
  codeInput.addEventListener('input', () => {
    codeInput.classList.remove('is-tick');
    void codeInput.offsetWidth;
    codeInput.classList.add('is-tick');
  });

  formEl.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (stepCode.style.display === 'none') return; // still on email step
    clearError();
    const email = (emailInput.value || '').trim();
    const code  = (codeInput.value  || '').trim();
    _setLoading(submitBtn, true, 'Verifying');
    try {
      const user = await verifyEmailCode(email, code);
      notifyLoggedIn(user);
    } catch (err) {
      showError(err.message || 'Verification failed.');
    } finally {
      _setLoading(submitBtn, false, 'Sign in');
    }
  });

  // Mount animation trigger — main.js calls _onActivate when this screen
  // becomes active. We wipe the data-mounted attribute then re-set it on
  // the next paint so the staggered intro replays each entry.
  el._onActivate = () => {
    el.removeAttribute('data-mounted');
    requestAnimationFrame(() => requestAnimationFrame(() => {
      el.setAttribute('data-mounted', '');
    }));
  };

  return el;
}
