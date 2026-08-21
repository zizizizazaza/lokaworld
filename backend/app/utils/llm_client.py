"""
LLM客户端封装
统一使用OpenAI格式调用
"""

import json
import os
import re
import sys
import time
from typing import Optional, Dict, Any, List, Iterator
from openai import OpenAI

from ..config import Config, llm_extra_body
from .logger import get_logger
from . import trace as _trace   # utils, not services: services/__init__ pulls in
                                #   modules that import THIS file, so importing
                                #   trace from there is a cycle. trace has no
                                #   dependencies of its own by design.

logger = get_logger('mirofish.llm_client')


def _salvage_truncated_json(text: str) -> Optional[Any]:
    """Recover the complete prefix of a JSON document cut off mid-write.

    A max_tokens truncation leaves well-formed JSON followed by a partial
    token, so walking the string with a bracket/quote scanner and closing
    whatever is still open yields every element that finished. Returns None
    when the text isn't recoverable (not JSON at all, or nothing complete
    inside it) — callers should treat that as a genuine parse failure.
    """
    if not text or text[0] not in "{[":
        return None
    stack, in_str, escaped = [], False, False
    # Longest prefix that ends on a completed element, plus the closers it needs.
    cut = None
    for i, ch in enumerate(text):
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in "{[":
            stack.append("}" if ch == "{" else "]")
        elif ch in "}]":
            if stack:
                stack.pop()
            cut = i + 1
        elif ch == "," and stack:
            # A comma at depth means the element before it closed cleanly.
            cut = i
    if cut is None:
        return None
    for candidate in (text, text[:cut]):
        head = candidate.rstrip().rstrip(",")
        depth, s, esc = [], False, False
        for ch in head:
            if s:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    s = False
                continue
            if ch == '"':
                s = True
            elif ch in "{[":
                depth.append("}" if ch == "{" else "]")
            elif ch in "}]" and depth:
                depth.pop()
        if s:  # cut inside a string literal — that element is unusable
            continue
        try:
            return json.loads(head + "".join(reversed(depth)))
        except json.JSONDecodeError:
            continue
    return None

# HTTP statuses worth a LONG retry: rate limits and gateway/origin failures.
# Cloudflare 502s from the LLM gateway explicitly say "back off at least 60
# seconds" — the SDK's built-in retries all fire within ~10s and can't
# outlast that, so one gateway hiccup used to kill a whole report run.
_TRANSIENT_STATUSES = {408, 409, 429, 500, 502, 503, 504}

# Injectable for tests.
_sleep = time.sleep


def _is_transient_llm_error(e: Exception) -> bool:
    """Retryable = HTTP status says so, or it's a connection/timeout error."""
    status = getattr(e, "status_code", None)
    if status in _TRANSIENT_STATUSES:
        return True
    try:
        from openai import APIConnectionError, APITimeoutError
        if isinstance(e, (APIConnectionError, APITimeoutError)):
            return True
    except ImportError:
        pass
    return False


def _retry_wait_seconds(e: Exception, attempt: int) -> float:
    """Honour the server's retry-after header when present; otherwise back
    off linearly (base * attempt). Clamped to [1, 300]s."""
    wait = Config.LLM_TRANSIENT_BACKOFF * attempt
    try:
        headers = getattr(getattr(e, "response", None), "headers", None)
        ra = headers.get("retry-after") if headers is not None else None
        if ra:
            wait = float(ra)
    except (TypeError, ValueError, AttributeError):
        pass
    return min(max(wait, 1.0), 300.0)


def call_with_transient_retry(fn, what: str = "llm call"):
    """Run fn(); on a transient LLM error wait (retry-after aware) and try
    again, up to LLM_TRANSIENT_RETRIES extra attempts. Non-transient errors
    and exhausted retries re-raise unchanged."""
    extra = max(0, Config.LLM_TRANSIENT_RETRIES)
    for attempt in range(1, extra + 2):
        try:
            return fn()
        except Exception as e:
            if attempt > extra or not _is_transient_llm_error(e):
                raise
            wait = _retry_wait_seconds(e, attempt)
            logger.warning(
                f"{what}: transient LLM error "
                f"({e.__class__.__name__}: {str(e)[:200]}) — "
                f"retry {attempt}/{extra} in {wait:.0f}s"
            )
            _sleep(wait)



# ── Observability ──────────────────────────────────────────────────────────
# Every LLM call in the system funnels through this class — sixteen modules
# import it — so instrumenting here is the whole of the reasoning layer for one
# file's worth of change. See docs/OBSERVATORY_PLAN.md.
#
# _traced() wraps a completion call: it times it, records the request the way
# the observatory renders it (a structured object, not a prose blob), and pulls
# real token counts off the response rather than estimating them.
#
# It must never be able to fail a run. trace.emit already swallows its own
# errors; the try/except here covers the usage-extraction, because provider
# response shapes vary and a missing attribute must not take down a call that
# actually succeeded.
def _usage(resp):
    try:
        u = getattr(resp, "usage", None)
        if not u:
            return {}
        return {"tin": getattr(u, "prompt_tokens", None),
                "tout": getattr(u, "completion_tokens", None)}
    except Exception:                                   # noqa: BLE001
        return {}


def _caller():
    """Which service asked, and from which line.

    Without this the observatory showed 83 rows in one stage that all read the
    same thing, because the only name a call had was "chat". The boss's actual
    question about this screen was "调用了哪些方法" — which methods got called —
    so the method is what gets recorded. Walking the stack rather than adding a
    label at each of the ~16 call sites keeps the callers untouched, and it
    cannot drift out of date the way a hand-written label can.
    """
    try:
        here = os.path.abspath(__file__)
        f = sys._getframe(1)
        while f is not None and os.path.abspath(f.f_code.co_filename) == here:
            f = f.f_back
        if f is None:
            return {}
        mod = os.path.splitext(os.path.basename(f.f_code.co_filename))[0]
        return {"by": f"{mod}.{f.f_code.co_name}", "at": f.f_lineno}
    except Exception:                                   # noqa: BLE001
        return {}


def _req_shape(kwargs, messages):
    """The request as the observatory shows it: system prompt, the last user
    turn, and the knobs. Full message history goes to the blob via trace."""
    sys_msg = next((m.get("content") for m in messages if m.get("role") == "system"), "")
    last = next((m.get("content") for m in reversed(messages) if m.get("role") == "user"), "")
    return {
        "system": sys_msg,
        "prompt": last,
        "turns": len(messages),
        "temperature": kwargs.get("temperature"),
        "max_tokens": kwargs.get("max_tokens"),
        "model": kwargs.get("model"),
        "json_mode": bool(kwargs.get("response_format")),
    }


class LLMClient:
    """LLM客户端"""
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None
    ):
        self.api_key = api_key or Config.LLM_API_KEY
        self.base_url = base_url or Config.LLM_BASE_URL
        self.model = model or Config.LLM_MODEL_NAME
        
        if not self.api_key:
            raise ValueError("LLM_API_KEY 未配置")
        
        # Explicit timeout + retries. Without these the SDK waits up to its
        # 600s default per request, so one slow response hangs the whole
        # report_generation node for ~10 min before erroring ("Request timed
        # out."). A shorter per-request timeout + a few retries fails fast and
        # recovers from transient endpoint slowness instead of killing the run.
        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=Config.LLM_TIMEOUT,
            max_retries=Config.LLM_MAX_RETRIES,
        )
    
    def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 4096,
        response_format: Optional[Dict] = None
    ) -> str:
        """
        发送聊天请求
        
        Args:
            messages: 消息列表
            temperature: 温度参数
            max_tokens: 最大token数
            response_format: 响应格式（如JSON模式）
            
        Returns:
            模型响应文本
        """
        kwargs = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        # Turns OFF DeepSeek's default chain-of-thought pass, which would
        # otherwise void `temperature` and eat `max_tokens` before any answer
        # text. No-op on providers that don't know the flag.
        extra_body = llm_extra_body(self.base_url)
        if extra_body:
            kwargs["extra_body"] = extra_body

        if response_format:
            kwargs["response_format"] = response_format

        _t0 = time.time()
        response = call_with_transient_retry(
            lambda: self.client.chat.completions.create(**kwargs),
            what="chat",
        )
        content = response.choices[0].message.content
        # 部分模型（如MiniMax M2.5）会在content中包含<think>思考内容，需要移除
        content = re.sub(r'<think>[\s\S]*?</think>', '', content).strip()
        _trace.emit("llm", "chat", ms=(time.time() - _t0) * 1000.0,
                    data={**_caller(),
                          "input": _req_shape(kwargs, messages),
                          "output": {"content": content},
                          "model": self.model, **_usage(response)})
        return content

    def chat_stream(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> Iterator[str]:
        """
        Stream chat completions token-by-token.

        Yields each text delta as it arrives. <think>...</think> content
        (from reasoning models like MiniMax M2.5) is filtered out, so only
        user-facing text is yielded.
        """
        # Retry only covers ESTABLISHING the stream — once tokens are
        # flowing, a mid-stream failure can't be transparently retried
        # (we'd re-emit already-yielded text).
        stream = call_with_transient_retry(
            lambda: self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                stream=True,
                extra_body=llm_extra_body(self.base_url),
            ),
            what="chat_stream",
        )

        in_think = False
        buffer = ""
        for chunk in stream:
            try:
                delta = chunk.choices[0].delta.content or ""
            except (IndexError, AttributeError):
                continue
            if not delta:
                continue

            buffer += delta
            # Scan the buffer for <think>/</think> tags. We yield any text
            # outside think blocks and hold the rest until we have enough
            # to decide. The buffer rarely grows beyond a few tokens.
            while True:
                if in_think:
                    end = buffer.find('</think>')
                    if end == -1:
                        buffer = ""  # still inside think, drop buffer
                        break
                    buffer = buffer[end + len('</think>'):]
                    in_think = False
                else:
                    start = buffer.find('<think>')
                    if start == -1:
                        # Might be a partial "<thi..." at the end — keep last
                        # few chars in case the tag straddles chunks.
                        if len(buffer) > 7 and '<' in buffer[-7:]:
                            cut = buffer.rfind('<')
                            if cut >= 0:
                                yield buffer[:cut]
                                buffer = buffer[cut:]
                            else:
                                yield buffer
                                buffer = ""
                        else:
                            yield buffer
                            buffer = ""
                        break
                    if start > 0:
                        yield buffer[:start]
                    buffer = buffer[start + len('<think>'):]
                    in_think = True

        # Flush any trailing text
        if buffer and not in_think:
            yield buffer

    def chat_json(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.3,
        max_tokens: int = 4096
    ) -> Dict[str, Any]:
        """
        发送聊天请求并返回JSON
        
        Args:
            messages: 消息列表
            temperature: 温度参数
            max_tokens: 最大token数
            
        Returns:
            解析后的JSON对象
        """
        # DeepSeek's JSON mode requires the literal word "json" somewhere in the
        # prompt — without it the model is documented to sometimes return an
        # EMPTY content string rather than an object, which surfaces here as a
        # bare parse failure. Nearly every call site already spells out a JSON
        # schema; this only backstops the ones that don't. Copies the dicts so a
        # caller's message list is never mutated.
        if messages and not any(
            'json' in (m.get('content') or '').lower() for m in messages
        ):
            messages = [dict(m) for m in messages]
            messages[-1]['content'] = (
                (messages[-1].get('content') or '')
                + "\n\nRespond with a single valid json object and nothing else."
            )

        response = self.chat(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format={"type": "json_object"}
        )
        # 清理markdown代码块标记
        cleaned_response = response.strip()
        cleaned_response = re.sub(r'^```(?:json)?\s*\n?', '', cleaned_response, flags=re.IGNORECASE)
        cleaned_response = re.sub(r'\n?```\s*$', '', cleaned_response)
        cleaned_response = cleaned_response.strip()

        try:
            return json.loads(cleaned_response)
        except json.JSONDecodeError:
            pass

        # Truncation salvage. When a response hits max_tokens the model stops
        # mid-object, so the text is valid JSON right up to the cut — dropping
        # the incomplete tail and closing the open brackets recovers every
        # complete element. Worth doing because the alternative is a total
        # failure: production lost a whole report outline this way (three
        # attempts, each truncated, then the bare-skeleton fallback).
        salvaged = _salvage_truncated_json(cleaned_response)
        if salvaged is not None:
            logger.warning(
                "chat_json: response was truncated (likely hit max_tokens=%s); "
                "salvaged the complete prefix", max_tokens)
            return salvaged

        # Keep the raw text in the message — it is the only way to tell a
        # truncation apart from a refusal or a wrapped-in-prose reply.
        raise ValueError(f"LLM返回的JSON格式无效: {cleaned_response}")

