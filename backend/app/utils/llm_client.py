"""
LLM客户端封装
统一使用OpenAI格式调用
"""

import json
import re
import time
from typing import Optional, Dict, Any, List, Iterator
from openai import OpenAI

from ..config import Config
from .logger import get_logger

logger = get_logger('mirofish.llm_client')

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
        
        if response_format:
            kwargs["response_format"] = response_format

        response = call_with_transient_retry(
            lambda: self.client.chat.completions.create(**kwargs),
            what="chat",
        )
        content = response.choices[0].message.content
        # 部分模型（如MiniMax M2.5）会在content中包含<think>思考内容，需要移除
        content = re.sub(r'<think>[\s\S]*?</think>', '', content).strip()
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
            raise ValueError(f"LLM返回的JSON格式无效: {cleaned_response}")

