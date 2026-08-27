"""The completion email's link has to open on a phone.

The link the email shipped for months was `/#studio?project=<id>`, which
requires a Privy sign-in — and that sign-in cannot complete inside a mail
client's in-app browser. The PKCE verifier is held in sessionStorage, which
does not survive the hand-off from the webview to the system browser, so the
callback throws "Sign-in session expired" and the app re-opens the login
modal. Reported from a phone as "I clicked the link, logged in, and there is
still no report".

These tests pin the two properties that make the link work anywhere: the
button carries a share token, and it carries it as a QUERY param (before the
'#'), because a fragment never reaches the app after an OAuth round-trip and
share_mode.js reads the token from location.search.
"""
import re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


# app/__init__ pulls in the LLM clients, which are not installed for tests.
# Same stub the other service tests use.
class _AutoStub(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return type(name, (Exception,), {})


for _name in ("openai", "zep_cloud", "zep_cloud.client",
              "zep_cloud.external_clients",
              "zep_cloud.external_clients.ontology",
              "zep_cloud.core", "zep_cloud.core.api_error"):
    sys.modules.setdefault(_name, _AutoStub(_name))

from app.services import email_notify as en  # noqa: E402

PROJECT = "proj_af9a9b5cfa47"
TOKEN = "tok_abc123"


@pytest.fixture()
def sent(monkeypatch):
    """Capture the rendered HTML instead of posting it to Resend."""
    box = {}

    def _fake(*, to, subject, html, **kw):
        box.update(to=to, subject=subject, html=html)
        return True

    monkeypatch.setattr(en, "_send_via_resend", _fake)
    monkeypatch.setenv("APP_BASE_URL", "https://world.loka.inc")
    return box


def _button_href(html: str) -> str:
    """The first <a href> in the body is the primary button."""
    m = re.search(r'<a href="([^"]+)"', html)
    assert m, "no link found in the email"
    return m.group(1)


class TestTheButtonOpensWithoutLogin:
    def test_it_carries_the_share_token(self, sent):
        en.send_run_completed_email(
            user_email="x@example.com", project_title="T",
            project_id=PROJECT, started_at=None, finished_at=None,
            share_token=TOKEN,
        )
        href = _button_href(sent["html"])
        assert f"share={TOKEN}" in href, href
        # config.py calls load_dotenv(override=True), so a stale .env on a
        # host would silently win over the real environment and mail out
        # localhost links. Pin that the configured base is what ships.
        assert href.startswith("https://world.loka.inc/"), href

    def test_the_token_is_in_the_query_not_the_fragment(self, sent):
        # An OAuth provider drops everything after '#', and share_mode.js
        # reads location.search. A token behind the '#' would be invisible
        # to both — the failure this whole change exists to remove.
        en.send_run_completed_email(
            user_email="x@example.com", project_title="T",
            project_id=PROJECT, started_at=None, finished_at=None,
            share_token=TOKEN,
        )
        href = _button_href(sent["html"])
        query, _, fragment = href.partition("#")
        assert f"share={TOKEN}" in query, f"token not in query: {href}"
        assert "share=" not in fragment, f"token behind the hash: {href}"

    def test_the_project_still_rides_in_the_hash(self, sent):
        # Studio resolves the project from the hash; losing it is the other
        # half of the same bug report (logged in, but an empty Studio).
        en.send_run_completed_email(
            user_email="x@example.com", project_title="T",
            project_id=PROJECT, started_at=None, finished_at=None,
            share_token=TOKEN,
        )
        _, _, fragment = _button_href(sent["html"]).partition("#")
        assert f"project={PROJECT}" in fragment


class TestWithoutAToken:
    def test_it_falls_back_to_the_login_link(self, sent):
        # Not every caller has a token. The fallback must still be a valid
        # deep link rather than a half-built '?share=None' URL.
        en.send_run_completed_email(
            user_email="x@example.com", project_title="T",
            project_id=PROJECT, started_at=None, finished_at=None,
        )
        href = _button_href(sent["html"])
        assert "share=" not in href, href
        assert f"#studio?project={PROJECT}" in href, href

    def test_no_email_without_an_address(self, sent):
        assert en.send_run_completed_email(
            user_email="", project_title="T", project_id=PROJECT,
            started_at=None, finished_at=None,
        ) is False
        assert "html" not in sent
