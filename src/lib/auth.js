// auth.js — Privy email-OTP login + token management.
//
// Why direct REST instead of @privy-io/react-auth: that SDK is React-
// only. @privy-io/js-sdk-core works in vanilla but is awkwardly low-level
// (it's primarily for embedded-wallet use cases). Privy's passwordless
// REST API is small enough to call directly.
//
// Two-step flow:
//   1. POST /passwordless/init {email, app_id}        → sends 6-digit code
//   2. POST /passwordless/authenticate {email, code}  → returns tokens
// Successful auth returns:
//   { user: {...}, token: <accessToken>, identity_token: <jwt> }
// We store `token` in localStorage as `loka:auth:v1`. Backend verifies
// via the Privy JWKS endpoint (no shared secret with backend needed).

const STORAGE_KEY = 'loka:auth:v1';
const PRIVY_API_BASE = 'https://auth.privy.io/api/v1';

// App ID injected at build time via Vite (VITE_PRIVY_APP_ID env var).
// import.meta.env.* is statically replaced by Vite, so this evaluates
// to a literal string at bundle time.
export const PRIVY_APP_ID = (import.meta.env.VITE_PRIVY_APP_ID || '').trim();

function _privyHeaders() {
  if (!PRIVY_APP_ID) {
    throw new Error('VITE_PRIVY_APP_ID not set — login disabled');
  }
  return {
    'Content-Type': 'application/json',
    'privy-app-id': PRIVY_APP_ID,
    'privy-client': 'loka-vanilla-1.0',
  };
}

export function isLoginConfigured() {
  return Boolean(PRIVY_APP_ID);
}

/**
 * Step 1: Ask Privy to send an OTP to the given email.
 * Returns true on success; throws on network / API error.
 */
export async function requestEmailCode(email) {
  if (!email || !email.includes('@')) {
    throw new Error('Please enter a valid email address.');
  }
  const res = await fetch(`${PRIVY_API_BASE}/passwordless/init`, {
    method: 'POST',
    headers: _privyHeaders(),
    body: JSON.stringify({ email: email.trim().toLowerCase(), app_id: PRIVY_APP_ID }),
  });
  if (!res.ok) {
    const body = await res.text().catch(() => '');
    throw new Error(`Privy init failed (${res.status}): ${body.slice(0, 200)}`);
  }
  return true;
}

/**
 * Step 2: Verify the OTP. On success, store the access token and return
 * the user object. Backend now accepts our Bearer header.
 */
export async function verifyEmailCode(email, code) {
  if (!code || code.length < 4) {
    throw new Error('Please enter the verification code.');
  }
  const res = await fetch(`${PRIVY_API_BASE}/passwordless/authenticate`, {
    method: 'POST',
    headers: _privyHeaders(),
    body: JSON.stringify({
      email: email.trim().toLowerCase(),
      code: code.trim(),
      app_id: PRIVY_APP_ID,
    }),
  });
  if (!res.ok) {
    const body = await res.text().catch(() => '');
    throw new Error(`Privy auth failed (${res.status}): ${body.slice(0, 200)}`);
  }
  const data = await res.json();
  // Privy returns { token, identity_token, refresh_token, user, ... }.
  // We store the access token (used for /api/* Authorization headers)
  // and minimal user info for the nav bar.
  const payload = {
    token: data.token || data.identity_token,
    refresh_token: data.refresh_token || null,
    user: {
      id: data.user?.id || data.user?.did,
      email: email.trim().toLowerCase(),
    },
    saved_at: Date.now(),
  };
  if (!payload.token) {
    throw new Error('Privy did not return an access token.');
  }
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
  } catch {}
  return payload.user;
}

/**
 * Silently refresh the access token. Implemented to match the protocol
 * used by the official `@privy-io/js-sdk-core` (whose source we read to
 * extract the exact endpoint, headers, body, and response handling),
 * minus the wallet/embedded plumbing we don't need for email-only auth.
 *
 * Endpoint: POST https://auth.privy.io/api/v1/sessions
 *   Headers:
 *     privy-app-id, privy-client, Content-Type, Accept
 *     Authorization: Bearer <current access token>   (if any)
 *   Body: { refresh_token }
 *
 * Response includes `session_update_action`:
 *   "set"    → real new tokens; persist them
 *   "clear"  → refresh_token is dead; caller should log out
 *   "ignore" → partial update (e.g. fresh identity_token only)
 *
 * Returns:
 *   { ok: true, payload }            success
 *   { ok: false, kind: 'rejected' }  session_update_action === "clear"
 *                                     OR explicit 4xx — caller should log out
 *   { ok: false, kind: 'transient' } network / 5xx / parse failures —
 *                                     caller should keep credentials and
 *                                     let the user retry the next action
 */
export async function refreshSession() {
  const a = getAuth();
  if (!a || !a.refresh_token) return { ok: false, kind: 'transient' };
  if (!PRIVY_APP_ID) return { ok: false, kind: 'transient' };

  // Build headers matching what the SDK sends. The Bearer header carries
  // the current (possibly expired) access token — Privy uses it as part
  // of session lookup and not strictly for auth, so an expired one is
  // still valuable to include.
  const headers = {
    'privy-app-id': PRIVY_APP_ID,
    'privy-client': 'loka-vanilla-1.0',
    'Content-Type': 'application/json',
    'Accept': 'application/json',
  };
  if (a.token) headers['Authorization'] = `Bearer ${a.token}`;

  let res;
  try {
    res = await fetch(`${PRIVY_API_BASE}/sessions`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ refresh_token: a.refresh_token }),
      credentials: 'include',
    });
  } catch {
    return { ok: false, kind: 'transient' };
  }

  if (res.status >= 500) {
    return { ok: false, kind: 'transient' };
  }
  if (res.status >= 400 && res.status < 500) {
    // Hard reject (e.g. 401 on dead refresh_token, 400 malformed).
    return { ok: false, kind: 'rejected' };
  }

  let data;
  try { data = await res.json(); } catch { return { ok: false, kind: 'transient' }; }

  const action = data.session_update_action;
  if (action === 'clear') {
    return { ok: false, kind: 'rejected' };
  }

  // Both "set" and "ignore" mean "session is alive". Use whatever new
  // tokens are present and fall back to old ones for missing fields.
  const newToken = data.token || data.privy_access_token || a.token;
  if (!newToken) return { ok: false, kind: 'transient' };

  const payload = {
    token: newToken,
    refresh_token: data.refresh_token || a.refresh_token,
    identity_token: data.identity_token || a.identity_token || null,
    user: data.user
      ? {
          id: data.user.id || data.user.did || a.user?.id,
          email: a.user?.email
            || (Array.isArray(data.user.linked_accounts)
                ? (data.user.linked_accounts.find(
                    (la) => la && la.type === 'email')?.address || '')
                : ''),
        }
      : a.user,
    saved_at: Date.now(),
  };
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
  } catch {}
  return { ok: true, payload };
}

/** Read the stored token + user. Returns null if not logged in. */
export function getAuth() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

/** Convenience getters used by the API wrapper / nav bar. */
export function getToken() {
  const a = getAuth();
  return a ? a.token : null;
}

export function getUser() {
  const a = getAuth();
  return a ? a.user : null;
}

export function isLoggedIn() {
  return Boolean(getToken());
}

/** Wipe credentials and notify any listeners (e.g. main.js to redirect). */
export function logout() {
  try { localStorage.removeItem(STORAGE_KEY); } catch {}
  window.dispatchEvent(new CustomEvent('loka:auth-changed', {
    detail: { loggedIn: false },
  }));
}

/** Push the locally-known email up to the backend so the User row has
 *  it for completion notifications. Privy's access token JWT doesn't
 *  carry email, so the only way to get it server-side without calling
 *  Privy's user API is for the client to forward it on login.
 *
 *  Safe to call multiple times — backend just re-writes the column.
 *  Failures are swallowed; emails are nice-to-have, never block UX. */
export async function syncEmailToBackend() {
  const u = getUser();
  if (!u || !u.email || !u.id) return;
  try {
    const { authFetch } = await import('./api.js');
    await authFetch('/api/auth/sync_email', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: u.email }),
    });
  } catch (e) {
    console.warn('sync_email failed:', e);
  }
}

/** Mark login complete — fired by the login screen so main.js can route. */
export function notifyLoggedIn(user) {
  window.dispatchEvent(new CustomEvent('loka:auth-changed', {
    detail: { loggedIn: true, user },
  }));
  // Push the email to the backend so completion emails work. Fire-and-
  // forget — main.js's auth-changed listener doesn't need the result.
  syncEmailToBackend();
}
