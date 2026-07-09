// api.js — auth-aware fetch wrapper.
//
// All app-internal callers should use `authFetch(url, options)` instead
// of raw `fetch(...)`. It:
//   - Injects `Authorization: Bearer <token>` from auth.js's storage
//   - On 401, fires `loka:auth-expired` so main.js can redirect to login
//
// Existing modules (workflow_client.js, project_client.js, ...) all
// hit /api/* with raw fetch. We patch them by exporting `authFetch`
// and updating each fetch call site. Or we can monkey-patch the
// global fetch — simpler but more invasive. Going with explicit
// imports for clarity.

import { getToken, logout, refreshSession, DEV_BYPASS_TOKEN } from './auth.js';

let _authExpiredFired = false;
// Single in-flight refresh so a burst of 401s (dashboard polling, KG
// stream, agent list, ...) all wait on the same refresh attempt instead
// of stampeding Privy with N parallel refresh calls.
let _refreshInFlight = null;

// Base URL of the Flask backend. In dev (Vite proxy) we leave this
// empty so /api/* stays a relative path the proxy intercepts. In
// production (Vercel for the frontend, separate backend host) build
// with VITE_API_URL=https://api.yourdomain.com — every /api/* call
// then becomes an absolute cross-origin request the backend's CORS
// already allows (origins:* in app/__init__.py).
const API_BASE = (import.meta.env.VITE_API_URL || '').replace(/\/+$/, '');

function _resolveUrl(input) {
  // Already absolute (Privy or other 3rd-party endpoints) — pass through.
  if (typeof input !== 'string') return input;
  if (/^https?:\/\//i.test(input)) return input;
  // Only prefix /api/* with the backend base. Other relative paths
  // (rare; mostly assets) keep their natural same-origin behaviour.
  if (API_BASE && input.startsWith('/api/')) return `${API_BASE}${input}`;
  return input;
}

function _attachAuth(headers) {
  const token = getToken();
  // Dev bypass token is local-only — never send it to the backend, which
  // would reject it as "invalid token". Omitting it lets the backend's
  // ALLOW_ANON path handle the request.
  if (token && token !== DEV_BYPASS_TOKEN && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  // Tell the backend's i18n layer (utils/locale.py) which language to
  // emit status messages in. Without this header it falls back to 'zh',
  // which is why "[2/4] 生成Agent人设..." showed up in the otherwise
  // English UI. Hard-coded to 'en' for now since the UI ships in
  // English only — change to a user preference if we ever add a Chinese
  // mode.
  if (!headers.has('Accept-Language')) {
    headers.set('Accept-Language', 'en');
  }
  // Attach the invite code to every authenticated request. Backend's
  // gated endpoints (/api/workflow/plan + /api/workflow/run) read it
  // from this header and reject 403 if it's missing or invalid. Sending
  // it even on un-gated endpoints is harmless — they ignore it.
  try {
    const code = (localStorage.getItem('loka:invite-code') || '').trim();
    if (code && !headers.has('X-Loka-Invite')) {
      headers.set('X-Loka-Invite', code);
    }
  } catch {}
  return headers;
}

export async function authFetch(input, init = {}) {
  const url = _resolveUrl(input);
  let headers = _attachAuth(new Headers(init.headers || {}));
  let res;
  try {
    res = await fetch(url, { ...init, headers });
  } catch (e) {
    // Network error reaching our backend — re-throw, don't touch auth
    // state. Common during laptop sleep/wake transitions.
    throw e;
  }

  // Access token likely expired — try a silent refresh once before
  // giving up. If refresh succeeds, replay the request with the new
  // bearer; user never sees the bump.
  let refreshOutcome = null;
  if (res.status === 401) {
    if (!_refreshInFlight) {
      _refreshInFlight = refreshSession().finally(() => {
        // Clear after a tick so concurrent callers reuse the result
        // but the *next* 401 (much later) starts a fresh attempt.
        setTimeout(() => { _refreshInFlight = null; }, 0);
      });
    }
    refreshOutcome = await _refreshInFlight;
    if (refreshOutcome && refreshOutcome.ok && refreshOutcome.payload) {
      headers = _attachAuth(new Headers(init.headers || {}));
      try {
        res = await fetch(url, { ...init, headers });
      } catch (e) {
        // Network died between refresh success and replay. Keep state,
        // let caller see the failure.
        throw e;
      }
    }
  }

  // Auto-logout ONLY on explicit Privy rejection (refresh_token truly
  // dead — kind === 'rejected'). Transient failures (network down,
  // backend restarting, Privy 5xx) leave credentials intact — the next
  // user action retries with the cached token. With the SDK-aligned
  // refreshSession we can now trust this signal: 'rejected' means
  // session_update_action === 'clear' or a real 4xx from /sessions.
  if (res.status === 401
      && refreshOutcome
      && refreshOutcome.kind === 'rejected'
      && !_authExpiredFired) {
    _authExpiredFired = true;
    setTimeout(() => { _authExpiredFired = false; }, 5000);
    logout();
    window.dispatchEvent(new CustomEvent('loka:auth-expired'));
  }
  return res;
}

// Convenience for callers that just want JSON
export async function authFetchJson(input, init = {}) {
  const res = await authFetch(input, init);
  if (!res.ok) {
    throw new Error(`${res.status} ${res.statusText}`);
  }
  return res.json();
}

// Proactive refresh on tab wake-up. After laptop sleep / long tab-hide,
// the access token is almost certainly expired; refresh BEFORE the user
// triggers any /api/* call so the first request after wake-up succeeds
// without a 401 round-trip. Only acts if there's a stored auth blob.
let _wakeupArmed = false;
function _onVisibility() {
  if (document.visibilityState !== 'visible') return;
  if (!getToken()) return;          // not logged in, nothing to refresh
  if (_refreshInFlight) return;     // already refreshing
  _refreshInFlight = refreshSession().finally(() => {
    setTimeout(() => { _refreshInFlight = null; }, 0);
  });
}
if (typeof document !== 'undefined' && !_wakeupArmed) {
  _wakeupArmed = true;
  document.addEventListener('visibilitychange', _onVisibility);
}
