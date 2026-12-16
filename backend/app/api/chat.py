"""
Chat API — proxies frontend chat panels to the configured LLM.

Frontend POSTs the full conversation history each turn (stateless server),
plus an optional `context` blob that gets folded into the system prompt.
This keeps the server simple and lets each panel decide its own context.
"""

import json

from flask import Response, current_app, jsonify, request, stream_with_context

from . import chat_bp
from ..utils.auth import (
    _verify_or_401,
    is_admin_request,
    is_internal_request,
    require_invite_or_403,
)
from ..utils.llm_client import LLMClient
from ..utils.locale import get_locale
from ..utils.logger import get_logger
from ..utils.rate_limit import enforce_rate_limit

logger = get_logger('mirofish.chat')

_MAX_CHAT_MESSAGES = 60
_MAX_CONTEXT_CHARS = 100_000
_MAX_SYSTEM_CHARS = 16_000
_MAX_MESSAGE_CHARS = 24_000


@chat_bp.before_request
def _require_chat_auth():
    """Require authenticated + invite-approved user (or internal/admin)
    plus per-user rate limiting for /api/chat/*."""
    if request.method == 'OPTIONS':
        return None
    if is_internal_request() or is_admin_request():
        return None
    guard = _verify_or_401()
    if guard is not None:
        return guard
    inv_guard = require_invite_or_403()
    if inv_guard is not None:
        return inv_guard
    return enforce_rate_limit(
        "chat",
        limit=20,
        window_sec=60,
        by="user_and_ip",
        message="Too many chat requests. Please wait a moment.",
    )


def _build_messages(data):
    """Validate payload + build the full message list (system + history).

    Returns (messages, error_response_tuple_or_None).
    """
    messages = data.get('messages') or []
    context = (data.get('context') or '').strip()[:_MAX_CONTEXT_CHARS]
    system_override = (data.get('system') or '').strip()[:_MAX_SYSTEM_CHARS]

    if not isinstance(messages, list) or not messages:
        return None, (jsonify({
            "success": False,
            "error": "messages must be a non-empty list"
        }), 400)

    cleaned = []
    for m in messages[-_MAX_CHAT_MESSAGES:]:
        if not isinstance(m, dict):
            continue
        role = m.get('role')
        content = m.get('content')
        if role in ('user', 'assistant') and isinstance(content, str) and content.strip():
            cleaned.append({"role": role, "content": content[:_MAX_MESSAGE_CHARS]})
    if not cleaned:
        return None, (jsonify({
            "success": False,
            "error": "no valid messages after cleaning"
        }), 400)

    system_prompt = system_override or DEFAULT_SYSTEM_PROMPT

    # Force the response language to match the request locale. The
    # report markdown (folded into context below) is often Chinese
    # because the LLM generates it that way, and without an explicit
    # instruction the assistant mirrors the language of its context —
    # producing Chinese replies in an otherwise English UI. The
    # frontend sends Accept-Language: en for the English UI; we honour
    # that here with a hard directive at the top of the system prompt.
    locale = get_locale()
    if locale.startswith('en'):
        lang_directive = (
            "ALWAYS respond in English. Translate any quoted Chinese "
            "snippets from the context into English when citing them. "
            "Do not switch to Chinese even if the source material is in Chinese."
        )
    else:
        lang_directive = "请使用中文回答。"
    system_prompt = f"{lang_directive}\n\n{system_prompt}"

    if context:
        system_prompt = (
            f"{system_prompt}\n\n"
            f"--- CONTEXT START ---\n{context}\n--- CONTEXT END ---"
        )

    return [{"role": "system", "content": system_prompt}] + cleaned, None


DEFAULT_SYSTEM_PROMPT = (
    "You are Loka AI, an analyst assistant embedded in the Loka research platform. "
    "You answer questions grounded in the context provided to you. "
    "Be concise, factual, and reference specific numbers from the context when relevant. "
    "If the context does not contain the answer, say so plainly instead of guessing."
)


@chat_bp.route('', methods=['POST'])
def chat():
    """
    Request:
        {
            "messages": [
                {"role": "user", "content": "..."},
                {"role": "assistant", "content": "..."},
                {"role": "user", "content": "..."}
            ],
            "context": "optional string folded into the system prompt",
            "system": "optional override for the default system prompt"
        }

    Response:
        {
            "success": true,
            "data": { "message": "assistant reply text" }
        }
    """
    try:
        data = request.get_json() or {}
        full_messages, err = _build_messages(data)
        if err is not None:
            return err

        client = LLMClient()
        reply = client.chat(messages=full_messages, temperature=0.5, max_tokens=1024)

        return jsonify({
            "success": True,
            "data": {"message": reply}
        })

    except Exception as e:
        logger.error(f"chat endpoint failed: {e}", exc_info=True)
        return jsonify({
            "success": False,
            "error": str(e) if current_app.debug else "Internal server error"
        }), 500


@chat_bp.route('/stream', methods=['POST'])
def chat_stream():
    """
    Same payload as POST /api/chat, but streams the LLM response as SSE.

    Each event line is `data: <json>` where json is one of:
        {"delta": "text fragment"}   — partial token text
        {"done": true}               — final marker
        {"error": "msg"}             — fatal error mid-stream

    The stream ends with the [DONE] sentinel. Frontend should keep reading
    until done==true OR connection closes.
    """
    try:
        data = request.get_json() or {}
    except Exception as e:
        return jsonify({"success": False, "error": f"bad json: {e}"}), 400

    full_messages, err = _build_messages(data)
    if err is not None:
        return err

    def event_stream():
        try:
            client = LLMClient()
            for delta in client.chat_stream(
                messages=full_messages, temperature=0.5, max_tokens=1024
            ):
                if delta:
                    yield f"data: {json.dumps({'delta': delta}, ensure_ascii=False)}\n\n"
            yield f"data: {json.dumps({'done': True})}\n\n"
        except Exception as e:
            logger.error(f"chat stream failed: {e}", exc_info=True)
            err_msg = str(e) if current_app.debug else "Chat generation failed"
            yield f"data: {json.dumps({'error': err_msg})}\n\n"

    headers = {
        'Content-Type': 'text/event-stream',
        'Cache-Control': 'no-cache',
        'X-Accel-Buffering': 'no',  # disable nginx buffering if proxied
        'Connection': 'keep-alive',
    }
    return Response(stream_with_context(event_stream()), headers=headers)
