"""
Email notification helper — sends users a one-shot email when their
long-running simulation completes (or fails).

Why a separate module: keeps SMTP/Resend concerns out of the workflow
executor, and lets us add cancel/error templates later without touching
the worker. Failures are swallowed with a warning — emails are a nice-
to-have, never block the run.

Provider: Resend (https://resend.com). Single HTTPS POST with an API
key. The user picked email-first; swapping to SES/SMTP later is a
matter of replacing _send_via_resend() with _send_via_ses() and
keeping the public interface intact.

Configuration (env vars):
  RESEND_API_KEY   — required for any email to be sent. When missing,
                     send_run_completed_email logs a one-line warning
                     and returns silently (dev/local mode).
  FROM_EMAIL       — sender, e.g. "Loka Research <noreply@yourdomain.com>".
                     Defaults to "Loka Research <onboarding@resend.dev>"
                     which Resend allows for their sandbox/free tier.
  APP_BASE_URL     — used to build the report link in the email body.
                     Defaults to the dev Vite URL so we don't email a
                     dead link in production by accident.
"""
from __future__ import annotations

import os
from datetime import datetime
from typing import Optional

import requests

from ..utils.logger import get_logger

logger = get_logger("mirofish.email_notify")

RESEND_ENDPOINT = "https://api.resend.com/emails"
DEFAULT_FROM = "Loka Research <onboarding@resend.dev>"
DEFAULT_APP_BASE = "http://localhost:5173"


def _send_via_resend(*, to: str, subject: str, html: str,
                     reply_to: Optional[str] = None) -> bool:
    """POST one email to the Resend API. Returns True on 2xx.

    Resend rejects unverified domains in production; for V1 we accept
    the default `onboarding@resend.dev` sender which works without
    domain setup. Once the user owns a domain, set FROM_EMAIL to a
    verified address on it.
    """
    api_key = os.environ.get("RESEND_API_KEY", "").strip()
    if not api_key:
        logger.info(
            "email skipped: RESEND_API_KEY not set "
            "(this is fine in dev — set it to enable real sends)"
        )
        return False
    sender = os.environ.get("FROM_EMAIL", "").strip() or DEFAULT_FROM
    payload = {
        "from": sender,
        "to": [to],
        "subject": subject,
        "html": html,
    }
    if reply_to:
        payload["reply_to"] = reply_to
    try:
        r = requests.post(
            RESEND_ENDPOINT,
            json=payload,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            timeout=10,
        )
        if r.status_code >= 200 and r.status_code < 300:
            logger.info(f"email sent to {to} (subject={subject!r})")
            return True
        logger.warning(
            f"resend rejected email to {to}: "
            f"{r.status_code} {r.text[:300]}"
        )
        return False
    except Exception as e:
        logger.warning(f"resend request failed for {to}: {e}")
        return False


def _app_base_url() -> str:
    raw = os.environ.get("APP_BASE_URL", "").strip()
    return (raw or DEFAULT_APP_BASE).rstrip("/")


def _format_dur(started_at: Optional[datetime],
                finished_at: Optional[datetime]) -> str:
    if not started_at or not finished_at:
        return ""
    try:
        seconds = int((finished_at - started_at).total_seconds())
    except Exception:
        return ""
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        m, s = divmod(seconds, 60)
        return f"{m}m {s}s"
    h, rem = divmod(seconds, 3600)
    m, _ = divmod(rem, 60)
    return f"{h}h {m}m"


def send_run_completed_email(*, user_email: str,
                             project_title: str,
                             project_id: str,
                             started_at: Optional[datetime] = None,
                             finished_at: Optional[datetime] = None,
                             share_token: Optional[str] = None) -> bool:
    """Notify the user that their simulation finished. Includes a deep
    link to the report. If a share token is supplied, also surfaces the
    public read-only link so the user can forward it without re-opening
    the app to mint one.

    Returns True if the provider accepted the email, False on any
    error (missing key, network failure, rejection). Never raises.
    """
    if not user_email:
        logger.info("email skipped: no user email on record")
        return False

    base = _app_base_url()
    # The button's destination.
    #
    # `/#studio?project=<id>` requires a Privy session, and that sign-in cannot
    # complete inside a mail client's in-app browser: the PKCE verifier is kept
    # in sessionStorage, which does not survive the hand-off to the system
    # browser, so the callback throws "Sign-in session expired" and the app
    # re-opens the login modal. On a phone that reads as "I clicked the link,
    # logged in, and there is still no report" — which is exactly how it was
    # reported.
    #
    # `?share=<token>` bypasses auth entirely (src/lib/share_mode.js reads it at
    # boot and routes straight into Studio), so it opens anywhere. Prefer it
    # whenever a token exists; workflow_executor now mints one before sending,
    # so in practice it always does. The login link stays as the fallback for
    # any caller that passes no token.
    # SHAPE MATTERS AS MUCH AS THE TOKEN.
    #
    # The old link put the project inside the fragment —
    # '/#studio?project=<id>' — a '?' nested in a '#'. That is legal per
    # RFC 3986 and defeats most mail clients' link rewriters anyway: QQ Mail
    # wraps outbound links through xmsafejump, fails to parse this one, and
    # answers "Invalid url" without ever forwarding the reader. So the
    # parameters move to the query, where every rewriter, scanner and
    # chat-app unfurler already knows how to handle them:
    #
    #     /?project=<id>&share=<token>#studio
    #
    # main.js reads the project from either place (_urlProjectId), so links
    # already sitting in inboxes keep working.
    params = f"project={project_id}"
    if share_token:
        params += f"&share={share_token}"
    report_url = f"{base}/?{params}#studio"
    duration = _format_dur(started_at, finished_at)
    safe_title = (project_title or "Your analysis").strip()
    # Keep the share row out of the email entirely when no token exists
    # so the recipient never sees a half-built "share link: " line.
    share_block = ""
    if share_token:
        share_url = report_url
        share_block = (
            f'<tr><td style="padding-top:16px;font-size:13px;'
            f'color:#6b7280;line-height:1.55;">'
            f'This is the same read-only link the button above opens — '
            f'anyone you forward it to can read the report without an '
            f'account:</td></tr>'
            f'<tr><td style="padding-top:6px;font-size:13px;'
            f'font-family:Menlo,Consolas,monospace;color:#0f172a;'
            f'word-break:break-all;">'
            f'<a href="{share_url}" style="color:#fb7c4d;'
            f'text-decoration:none;">{share_url}</a></td></tr>'
        )

    html = f"""
    <!doctype html><html><body style="margin:0;background:#faf8f4;
        font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;
        color:#0f172a;">
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0"
             style="background:#faf8f4;padding:32px 16px;">
        <tr><td align="center">
          <table role="presentation" width="560" cellspacing="0" cellpadding="0"
                 style="background:#ffffff;border-radius:14px;
                        border:1px solid rgba(15,23,42,0.06);
                        box-shadow:0 12px 40px rgba(15,23,42,0.06);
                        overflow:hidden;">
            <tr><td style="padding:28px 32px 18px;">
              <div style="font-size:12px;letter-spacing:0.14em;
                          color:#fb7c4d;font-weight:600;
                          text-transform:uppercase;">
                LokaWorld &middot; Analysis complete
              </div>
              <h1 style="margin:14px 0 6px;font-family:'Source Serif 4',
                         Georgia,serif;font-weight:500;font-size:22px;
                         line-height:1.3;letter-spacing:-0.005em;
                         color:#0f172a;">
                {safe_title}
              </h1>
              <div style="color:#6b7280;font-size:13px;line-height:1.55;">
                Your multi-agent simulation just finished
                {f"in <b>{duration}</b>" if duration else ""}.
                The full report is ready to read.
              </div>
            </td></tr>
            <tr><td style="padding:8px 32px 28px;">
              <a href="{report_url}" style="display:inline-block;
                  background:#fb7c4d;color:#ffffff;text-decoration:none;
                  padding:12px 22px;border-radius:999px;font-size:14px;
                  font-weight:600;box-shadow:0 6px 16px rgba(251,124,77,0.25);">
                Open report &rarr;
              </a>
              <div style="margin-top:14px;font-size:12px;color:#94a3b8;
                          font-family:Menlo,Consolas,monospace;">
                Project ID: {project_id}
              </div>
              <table role="presentation" width="100%" cellspacing="0"
                     cellpadding="0">
                {share_block}
              </table>
            </td></tr>
            <tr><td style="padding:16px 32px 24px;border-top:1px solid
                           rgba(15,23,42,0.06);font-size:11px;color:#94a3b8;
                           line-height:1.55;">
              You're receiving this because you started a simulation on
              LokaWorld. Disable run notifications in Settings (coming
              soon) or reply to this email if something looks off.
            </td></tr>
          </table>
        </td></tr>
      </table>
    </body></html>
    """

    subject = f"Your simulation is complete — {safe_title[:60]}"
    return _send_via_resend(to=user_email, subject=subject, html=html)
