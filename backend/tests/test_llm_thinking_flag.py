"""Unit tests for the DeepSeek thinking/CoT flag and the JSON-mode backstop.

Both exist because DeepSeek V4 defaults to thinking=enabled, and in that mode it
silently ignores `temperature` and spends `max_tokens` on reasoning before
writing any answer — which would quietly wreck the small-budget calls all over
this codebase. The flag has to ride in `extra_body` (it is not an OpenAI SDK
keyword), and it must NOT be sent to providers that reject unknown body fields.
"""

import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Stub openai for hosts without it installed (mirrors test_llm_transient_retry).
class _AutoStub(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return type(name, (Exception,), {})

sys.modules.setdefault("openai", _AutoStub("openai"))

from app.utils import llm_client as lc          # noqa: E402
from app.config import Config, llm_extra_body   # noqa: E402

DISABLED = {"thinking": {"type": "disabled"}}


# ── llm_extra_body: which endpoints get the flag ──────────────────

@pytest.fixture(autouse=True)
def _default_mode(monkeypatch):
    monkeypatch.setattr(Config, "LLM_THINKING", "auto")
    monkeypatch.setattr(Config, "LLM_REASONING_EFFORT", "")


class TestExtraBody:
    def test_auto_disables_on_deepseek(self):
        assert llm_extra_body("https://api.deepseek.com") == DISABLED

    @pytest.mark.parametrize("url", [
        "https://api.openai.com/v1",              # 400s on unknown body fields
        "https://openclaw-api.com/v1",
        "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "", None,
    ])
    def test_auto_sends_nothing_elsewhere(self, url, monkeypatch):
        monkeypatch.setattr(Config, "LLM_BASE_URL", "https://api.openai.com/v1")
        assert llm_extra_body(url) == {}

    def test_explicit_enabled_carries_effort(self, monkeypatch):
        monkeypatch.setattr(Config, "LLM_THINKING", "enabled")
        monkeypatch.setattr(Config, "LLM_REASONING_EFFORT", "max")
        assert llm_extra_body("https://api.deepseek.com") == {
            "thinking": {"type": "enabled", "reasoning_effort": "max"}}

    def test_off_never_sends_the_flag(self, monkeypatch):
        monkeypatch.setattr(Config, "LLM_THINKING", "off")
        assert llm_extra_body("https://api.deepseek.com") == {}

    def test_garbage_mode_sends_nothing(self, monkeypatch):
        monkeypatch.setattr(Config, "LLM_THINKING", "yes-please")
        assert llm_extra_body("https://api.deepseek.com") == {}

    def test_unknown_effort_is_dropped(self, monkeypatch):
        monkeypatch.setattr(Config, "LLM_THINKING", "enabled")
        monkeypatch.setattr(Config, "LLM_REASONING_EFFORT", "turbo")
        assert llm_extra_body("https://api.deepseek.com") == {
            "thinking": {"type": "enabled"}}


# ── LLMClient: the flag reaches the request ───────────────────────

def _client(monkeypatch, base_url, reply="ok"):
    """LLMClient wired to a fake SDK client that records create() kwargs."""
    calls = []

    class _Completions:
        def create(self, **kw):
            calls.append(kw)
            if kw.get("stream"):
                return iter([types.SimpleNamespace(choices=[types.SimpleNamespace(
                    delta=types.SimpleNamespace(content=reply))])])
            return types.SimpleNamespace(choices=[types.SimpleNamespace(
                message=types.SimpleNamespace(content=reply))])

    monkeypatch.setattr(lc, "OpenAI", lambda **kw: types.SimpleNamespace(
        chat=types.SimpleNamespace(completions=_Completions())))
    client = lc.LLMClient(api_key="k", base_url=base_url, model="deepseek-v4-flash")
    return client, calls


class TestClientThreadsFlag:
    def test_chat_sends_disabled_to_deepseek(self, monkeypatch):
        client, calls = _client(monkeypatch, "https://api.deepseek.com")
        client.chat([{"role": "user", "content": "hi"}])
        assert calls[0]["extra_body"] == DISABLED

    def test_chat_omits_key_for_other_providers(self, monkeypatch):
        client, calls = _client(monkeypatch, "https://api.openai.com/v1")
        client.chat([{"role": "user", "content": "hi"}])
        assert "extra_body" not in calls[0]

    def test_chat_stream_sends_the_flag(self, monkeypatch):
        client, calls = _client(monkeypatch, "https://api.deepseek.com")
        assert "".join(client.chat_stream([{"role": "user", "content": "hi"}])) == "ok"
        assert calls[0]["extra_body"] == DISABLED and calls[0]["stream"] is True


# ── chat_json: DeepSeek requires "json" in the prompt ─────────────

class TestJsonModeBackstop:
    def test_appends_instruction_when_json_absent(self, monkeypatch):
        client, calls = _client(monkeypatch, "https://api.deepseek.com", reply="{}")
        client.chat_json([{"role": "user", "content": "list the risks"}])
        sent = calls[0]["messages"][-1]["content"]
        assert "json" in sent.lower() and sent.startswith("list the risks")

    def test_leaves_prompt_alone_when_json_present(self, monkeypatch):
        client, calls = _client(monkeypatch, "https://api.deepseek.com", reply="{}")
        original = [{"role": "system", "content": "return valid JSON"},
                    {"role": "user", "content": "go"}]
        client.chat_json([dict(m) for m in original])
        assert calls[0]["messages"] == original

    def test_does_not_mutate_the_callers_list(self, monkeypatch):
        client, _ = _client(monkeypatch, "https://api.deepseek.com", reply="{}")
        messages = [{"role": "user", "content": "no keyword here"}]
        client.chat_json(messages)
        assert messages == [{"role": "user", "content": "no keyword here"}]

    def test_json_mode_still_requested(self, monkeypatch):
        client, calls = _client(monkeypatch, "https://api.deepseek.com", reply="{}")
        client.chat_json([{"role": "user", "content": "emit json"}])
        assert calls[0]["response_format"] == {"type": "json_object"}
