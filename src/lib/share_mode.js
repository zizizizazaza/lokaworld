// Share-mode utilities.
//
// A "shared" report is loaded via `?share=<token>` in the URL — that
// makes the app skip login, hide chat/sidebar/navbar chrome, and forward
// the token to the project data endpoint instead of an Authorization
// header. The token is cached once at boot so links keep working even
// after we strip the query string from the URL for cleanliness.

let _token = null;
let _resolved = false;

/** Read `?share=<token>` from the current URL exactly once. Returns
 *  the trimmed token string, or null if not present.
 */
export function getShareToken() {
  if (_resolved) return _token;
  _resolved = true;
  try {
    const url = new URL(window.location.href);
    const t = (url.searchParams.get('share') || '').trim();
    _token = t && t.length >= 12 && t.length <= 80 ? t : null;
  } catch {
    _token = null;
  }
  return _token;
}

/** True if the page is being viewed via a share link. Caches the
 *  initial decision — calling this after stripping the URL still
 *  returns true.
 */
export function isShareMode() {
  return !!getShareToken();
}

/** Append `?share=<token>` to a URL string when share mode is active.
 *  Used by the project data fetch so anonymous readers can hit the
 *  same endpoint that authenticated owners do. Leaves the URL alone
 *  when no token is present. */
export function withShareToken(url) {
  const tok = getShareToken();
  if (!tok) return url;
  const sep = url.includes('?') ? '&' : '?';
  return `${url}${sep}share=${encodeURIComponent(tok)}`;
}
