"""Unit tests for the long-backoff transient-retry layer in llm_client.
The OpenAI SDK's built-in retries all fire within ~10s; this layer is what
survives a 60s+ gateway outage (Cloudflare 502 with retry-after)."""

import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Stub openai for hosts without it installed.
class _AutoStub(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return type(name, (Exception,), {})

sys.modules.setdefault("openai", _AutoStub("openai"))

from app.utils import llm_client as lc  # noqa: E402
from app.config import Config  # noqa: E402


class _FakeHTTPError(Exception):
    """Mimics openai.APIStatusError: carries status_code + response.headers."""

    def __init__(self, status_code, retry_after=None):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code
        if retry_after is not None:
            self.response = types.SimpleNamespace(
                headers={"retry-after": str(retry_after)})


@pytest.fixture
def sleeps(monkeypatch):
    """Capture waits instead of actually sleeping."""
    recorded = []
    monkeypatch.setattr(lc, "_sleep", recorded.append)
    monkeypatch.setattr(Config, "LLM_TRANSIENT_RETRIES", 2)
    monkeypatch.setattr(Config, "LLM_TRANSIENT_BACKOFF", 60.0)
    return recorded


def _flaky(failures, exc_factory):
    """A callable failing `failures` times, then returning 'ok'."""
    state = {"n": 0}

    def fn():
        if state["n"] < failures:
            state["n"] += 1
            raise exc_factory()
        return "ok"

    return fn


class TestCallWithTransientRetry:
    def test_retries_502_then_succeeds(self, sleeps):
        fn = _flaky(1, lambda: _FakeHTTPError(502))
        assert lc.call_with_transient_retry(fn) == "ok"
        assert sleeps == [60.0]  # base backoff * attempt 1

    def test_linear_backoff_across_attempts(self, sleeps):
        fn = _flaky(2, lambda: _FakeHTTPError(503))
        assert lc.call_with_transient_retry(fn) == "ok"
        assert sleeps == [60.0, 120.0]

    def test_honours_retry_after_header(self, sleeps):
        fn = _flaky(1, lambda: _FakeHTTPError(429, retry_after=17))
        assert lc.call_with_transient_retry(fn) == "ok"
        assert sleeps == [17.0]

    def test_retry_after_clamped_to_300s(self, sleeps):
        fn = _flaky(1, lambda: _FakeHTTPError(429, retry_after=9999))
        assert lc.call_with_transient_retry(fn) == "ok"
        assert sleeps == [300.0]

    def test_exhausted_retries_reraise(self, sleeps):
        fn = _flaky(5, lambda: _FakeHTTPError(502))
        with pytest.raises(_FakeHTTPError):
            lc.call_with_transient_retry(fn)
        assert len(sleeps) == 2  # LLM_TRANSIENT_RETRIES=2 waits, then raise

    def test_non_transient_status_not_retried(self, sleeps):
        fn = _flaky(1, lambda: _FakeHTTPError(400))
        with pytest.raises(_FakeHTTPError):
            lc.call_with_transient_retry(fn)
        assert sleeps == []

    def test_plain_exception_not_retried(self, sleeps):
        def fn():
            raise ValueError("bad json")
        with pytest.raises(ValueError):
            lc.call_with_transient_retry(fn)
        assert sleeps == []

    def test_zero_retries_disables_layer(self, sleeps, monkeypatch):
        monkeypatch.setattr(Config, "LLM_TRANSIENT_RETRIES", 0)
        fn = _flaky(1, lambda: _FakeHTTPError(502))
        with pytest.raises(_FakeHTTPError):
            lc.call_with_transient_retry(fn)
        assert sleeps == []

    def test_success_needs_no_sleep(self, sleeps):
        assert lc.call_with_transient_retry(lambda: "ok") == "ok"
        assert sleeps == []
