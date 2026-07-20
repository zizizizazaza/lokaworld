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

// DEV-ONLY login bypass. On by default on the dev server (never in a
// production `vite build`, where import.meta.env.DEV is false): the app
// treats you as logged in with a fake local session so you can skip Privy
// while its dashboard origin whitelist is being sorted out.
// To force REAL login even on the dev server, set VITE_DEV_BYPASS_AUTH=false
// in .env (must be VITE_-prefixed to reach the client) and RESTART the dev
// server (Vite only reads .env at startup). A production build disables it
// unconditionally.
const DEV_BYPASS_AUTH = import.meta.env.DEV
  && String(import.meta.env.VITE_DEV_BYPASS_AUTH).toLowerCase() !== 'false';
// Sentinel token value. api.js recognises it and does NOT send it to the
// backend as a Bearer header — the backend rejects unknown tokens with
// "invalid token" (401), whereas with NO token it falls back to its
// ALLOW_ANON path. So the UI sees "logged in" locally while backend calls
// go through anonymously.
export const DEV_BYPASS_TOKEN = 'dev-bypass-token';
const DEV_FAKE_AUTH = {
  token: DEV_BYPASS_TOKEN,
  identity_token: DEV_BYPASS_TOKEN,
  user: {
    id: 'dev-local-user',
    email: 'dev@lokaworld.local',
    handle: null,
    displayName: 'dev@lokaworld.local',
    loginMethod: 'email',
  },
};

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
    'Accept': 'application/json',
    'privy-app-id': PRIVY_APP_ID,
    // Privy's OAuth endpoints validate `privy-client` against the format
    // "<sdk-name>:<version>" that its official SDKs send (e.g.
    // "react-auth:3.29.2", "js-sdk-core:0.67.0"). An arbitrary string here
    // is rejected by /oauth/authenticate with 401 invalid_credentials
    // ("Please specify authorization_code and state_code"), even though
    // the body is correct — which is why email OTP (whose /passwordless/*
    // endpoints don't enforce this) worked while Google/X did not. We
    // impersonate the official react-auth client string so OAuth passes.
    'privy-client': 'react-auth:3.29.2',
  };
}

export function isLoginConfigured() {
  return Boolean(PRIVY_APP_ID);
}

/** Pull display fields from Privy's user.linked_accounts (Google email,
 *  Twitter @handle, email OTP address). */
function _profileFromPrivyUser(privyUser) {
  if (!privyUser) return null;
  const id = privyUser.id || privyUser.did;
  const linked = Array.isArray(privyUser.linked_accounts) ? privyUser.linked_accounts : [];

  let email = null;
  let handle = null;
  let loginMethod = null;
  let displayName = null;

  const emailAcc = linked.find((la) => la && la.type === 'email');
  if (emailAcc?.address) email = emailAcc.address;

  const googleAcc = linked.find((la) => la && la.type === 'google_oauth');
  if (googleAcc?.email) {
    email = email || googleAcc.email;
    loginMethod = 'google';
    displayName = googleAcc.email;
  }

  const twitterAcc = linked.find((la) => la && la.type === 'twitter_oauth');
  if (twitterAcc?.username) {
    handle = twitterAcc.username;
    if (!loginMethod) loginMethod = 'twitter';
    if (!displayName) displayName = `@${twitterAcc.username}`;
  }

  const topEmail = privyUser.email?.address || privyUser.email;
  if (topEmail && typeof topEmail === 'string') {
    email = email || topEmail;
    displayName = displayName || topEmail;
  }

  if (email && !displayName) {
    loginMethod = loginMethod || 'email';
    displayName = email;
  }

  return { id, email, handle, displayName, loginMethod };
}

/** Nav pill label + tooltip from stored user object. */
export function getUserDisplay(u) {
  if (!u) return { label: 'user', title: '', avatarChar: 'U' };
  const raw = u.displayName || u.email || (u.handle ? `@${u.handle}` : '') || 'user';
  let label = raw;
  if (raw.includes('@') && raw.includes('.')) {
    label = raw.split('@')[0];
  } else if (raw.startsWith('@')) {
    label = raw.slice(1);
  }
  if (label.length > 16) label = label.slice(0, 15) + '…';
  const avatarChar = (raw.replace(/^@/, '')[0] || 'u').toUpperCase();
  return { label, title: raw, avatarChar };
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
  const profile = _profileFromPrivyUser(data.user) || {};
  const payload = {
    token: data.token || data.identity_token,
    refresh_token: data.refresh_token || null,
    user: {
      id: profile.id || data.user?.id || data.user?.did,
      email: email.trim().toLowerCase(),
      handle: profile.handle || null,
      displayName: email.trim().toLowerCase(),
      loginMethod: 'email',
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
      ? { ...a.user, ..._profileFromPrivyUser(data.user) }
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
    if (!raw) return DEV_BYPASS_AUTH ? DEV_FAKE_AUTH : null;
    return JSON.parse(raw);
  } catch {
    return DEV_BYPASS_AUTH ? DEV_FAKE_AUTH : null;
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

/** Push profile (email / OAuth handle) to backend User row. */
export async function syncProfileToBackend() {
  const u = getUser();
  if (!u || !u.id) return;
  if (!u.email && !u.handle && !u.displayName) return;
  try {
    const { authFetch } = await import('./api.js');
    await authFetch('/api/auth/sync_profile', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        email: u.email || undefined,
        display_name: u.displayName || undefined,
        login_method: u.loginMethod || undefined,
        handle: u.handle || undefined,
      }),
    });
  } catch (e) {
    console.warn('sync_profile failed:', e);
  }
}

/** @deprecated alias — calls syncProfileToBackend */
export async function syncEmailToBackend() {
  return syncProfileToBackend();
}

/** Mark login complete — fired by the login screen so main.js can route. */
export function notifyLoggedIn(user) {
  window.dispatchEvent(new CustomEvent('loka:auth-changed', {
    detail: { loggedIn: true, user },
  }));
  // Push the email to the backend so completion emails work. Fire-and-
  // forget — main.js's auth-changed listener doesn't need the result.
  syncProfileToBackend();
}

// ────────────────────────────────────────────────────────────────────
// OAuth login (Google / Twitter-X) — PKCE redirect flow.
//
// Privy doesn't publish a REST spec for OAuth; their SDKs wrap it. We
// replicate the same two-call flow the SDK uses, verified against the
// live API (oauth/init requires state + code_challenge with PKCE):
//   1. loginWithOAuth(provider)
//        POST /oauth/init { provider, redirect_to, state, code_challenge,
//                           code_challenge_method:'S256' }   → { url }
//        Stash {verifier, state} in sessionStorage, then redirect to url.
//   2. completeOAuthRedirect()   ← called on app boot
//        Reads ?privy_oauth_code & ?privy_oauth_state from the return URL,
//        POST /oauth/authenticate { authorization_code, state_code,
//           code_verifier, provider, mode:'login-or-sign-up' }
//        → same token payload as email auth. Persist + return user.
//
// Requires the provider to be enabled in the Privy dashboard, with this
// origin whitelisted as an allowed OAuth redirect URL.
// ────────────────────────────────────────────────────────────────────

const OAUTH_PKCE_KEY = 'loka:oauth:pkce:v1';
export const OAUTH_PROVIDERS = { google: 'google', twitter: 'twitter' };

function _b64url(buf) {
  let s = '';
  const bytes = new Uint8Array(buf);
  for (let i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i]);
  return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

function _randomString(byteLen = 48) {
  const a = new Uint8Array(byteLen);
  crypto.getRandomValues(a);
  return _b64url(a.buffer);
}

async function _pkceChallenge(verifier) {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier));
  return _b64url(digest);
}

// Where Privy should send the user back after the provider login. We keep
// it on the same origin+path so the SPA boots and completeOAuthRedirect()
// can finish the handshake. Hash/query are dropped from the redirect target
// (Privy appends its own query params on return).
function _oauthRedirectTarget() {
  return window.location.origin + window.location.pathname;
}

/**
 * Kick off an OAuth login. Redirects the browser to the provider — the
 * promise only rejects on a setup error (it never resolves on success,
 * because navigation happens first).
 */
export async function loginWithOAuth(provider) {
  if (!PRIVY_APP_ID) {
    throw new Error('VITE_PRIVY_APP_ID not set — login disabled');
  }
  if (!OAUTH_PROVIDERS[provider]) {
    throw new Error(`Unsupported OAuth provider: ${provider}`);
  }
  // Field names + PKCE shape verified against @privy-io/js-sdk-core's
  // OAuthApi.generateURL: body is { redirect_to, provider, code_challenge,
  // state_code } — the state field is `state_code`, and no explicit
  // code_challenge_method (S256 is implied). Verifier/state are base64url
  // of 36 random bytes, matching the SDK's createCodeVerifier/createStateCode.
  const verifier = _randomString(36);
  const state_code = _randomString(36);
  const code_challenge = await _pkceChallenge(verifier);
  const redirect_to = _oauthRedirectTarget();

  try {
    sessionStorage.setItem(OAUTH_PKCE_KEY, JSON.stringify({ verifier, state_code, provider }));
  } catch {}

  const res = await fetch(`${PRIVY_API_BASE}/oauth/init`, {
    method: 'POST',
    headers: _privyHeaders(),
    body: JSON.stringify({
      redirect_to,
      provider,
      code_challenge,
      state_code,
    }),
    credentials: 'include',
  });
  if (!res.ok) {
    const body = await res.text().catch(() => '');
    throw new Error(`Sign-in with ${provider} is unavailable right now (${res.status}). ${body.slice(0, 160)}`);
  }
  const data = await res.json().catch(() => ({}));
  const url = data.url || data.authorization_url || data.redirect_url;
  if (!url) {
    throw new Error('Privy did not return an OAuth URL.');
  }
  window.location.href = url;
}

/** True when the current URL carries an OAuth return code. */
export function hasPendingOAuthRedirect() {
  return new URLSearchParams(window.location.search).has('privy_oauth_code');
}

/**
 * Finish an OAuth login if the page was loaded as a provider redirect.
 * Returns the logged-in user on success, or null when there's nothing to
 * do. Throws on a genuine auth failure. Always strips the OAuth query
 * params from the URL afterward so a refresh doesn't re-trigger it.
 */
export async function completeOAuthRedirect() {
  // Read the callback params exactly the way Privy's official SDK does:
  // `new URLSearchParams(window.location.search).get('privy_oauth_code')`.
  // Privy URL-encodes the callback with application/x-www-form-urlencoded,
  // where a literal '+' in the query string represents a SPACE — so
  // URLSearchParams' '+'→space decoding reproduces the ORIGINAL code Privy
  // issued. (An earlier attempt to "preserve" the '+' actually corrupted
  // the code and must not be reintroduced.)
  const params = new URLSearchParams(window.location.search);
  const code = params.get('privy_oauth_code');
  if (!code) return null;
  const stateRet = params.get('privy_oauth_state');
  const providerRet = params.get('privy_oauth_provider');

  let saved = null;
  try { saved = JSON.parse(sessionStorage.getItem(OAUTH_PKCE_KEY) || 'null'); } catch {}

  const cleanUrl = () => {
    try { sessionStorage.removeItem(OAUTH_PKCE_KEY); } catch {}
    const u = new URL(window.location.href);
    ['privy_oauth_code', 'privy_oauth_state', 'privy_oauth_provider', 'privy_oauth_code_type'].forEach(k => u.searchParams.delete(k));
    try { history.replaceState({}, '', u.pathname + u.search + u.hash); } catch {}
  };

  if (!saved || !saved.verifier) {
    cleanUrl();
    throw new Error('Sign-in session expired. Please try again.');
  }
  if (stateRet && saved.state_code && stateRet !== saved.state_code) {
    cleanUrl();
    throw new Error('Sign-in could not be verified (state mismatch). Please try again.');
  }

  try {
    // Body shape verified against @privy-io/react-auth OAuthFlow.authenticate
    // (not js-sdk-core's OAuthApi, which omits `provider`). Web OAuth sends:
    // { authorization_code, state_code, code_verifier, provider,
    //   mode: 'login-or-sign-up' | 'no-signup' } — no code_type.
    const provider = providerRet || saved.provider;
    if (!provider) {
      throw new Error('Sign-in could not be verified (missing provider). Please try again.');
    }
    const authBody = {
      authorization_code: code,
      state_code: saved.state_code,
      code_verifier: saved.verifier,
      provider,
      mode: 'login-or-sign-up',
    };
    const res = await fetch(`${PRIVY_API_BASE}/oauth/authenticate`, {
      method: 'POST',
      headers: _privyHeaders(),
      body: JSON.stringify(authBody),
      credentials: 'include',
    });
    if (!res.ok) {
      const body = await res.text().catch(() => '');
      // First-run diagnostic: if the contract differs, this prints exactly
      // what Privy sent back so the authenticate body can be reconciled.
      console.error('[oauth] authenticate failed', res.status, body,
        'callback params:', Object.fromEntries(params.entries()));
      throw new Error(`Sign-in failed (${res.status}). ${body.slice(0, 160)}`);
    }
    const data = await res.json();
    const profile = _profileFromPrivyUser(data.user) || {};
    const payload = {
      token: data.token || data.identity_token,
      refresh_token: data.refresh_token || null,
      user: {
        id: profile.id || data.user?.id || data.user?.did,
        email: profile.email || null,
        handle: profile.handle || null,
        displayName: profile.displayName || null,
        loginMethod: profile.loginMethod || providerRet || saved.provider || null,
      },
      saved_at: Date.now(),
    };
    if (!payload.token) {
      throw new Error('Privy did not return an access token.');
    }
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(payload)); } catch {}
    return payload.user;
  } finally {
    cleanUrl();
  }
}
