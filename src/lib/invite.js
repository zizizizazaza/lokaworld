// Invite-code gate helper. We do NOT trust the client — every gated
// backend endpoint (currently /api/workflow/plan and /api/workflow/run)
// validates the code on its own against the INVITE_CODES env list.
// localStorage here is purely a UX cache so the user doesn't have to
// re-type the code on every page load.

const KEY = 'loka:invite-code';

// True only when the app runs on a local dev host (localhost / 127.0.0.1 /
// ::1). Gates local-dev-only shortcuts (e.g. studio's "Dev preview (sample
// data)" button) so they NEVER render on a deployed origin. Matches the
// hostname check used elsewhere (studio.js). SSR-safe via the window guard.
export const IS_LOCAL_DEV = typeof window !== 'undefined'
  && /^(localhost|127\.0\.0\.1|\[::1\])$/.test(window.location.hostname || '');

export function getInviteCode() {
  try {
    return (localStorage.getItem(KEY) || '').trim();
  } catch {
    return '';
  }
}

export function setInviteCode(code) {
  try {
    if (code && code.trim()) localStorage.setItem(KEY, code.trim());
  } catch {}
}

export function clearInviteCode() {
  try { localStorage.removeItem(KEY); } catch {}
}

/** True if the user has stored a code locally. NOT a guarantee the
 *  code is still valid on the server — the backend re-validates on
 *  every gated request. */
export function hasStoredInviteCode() {
  return !!getInviteCode();
}
