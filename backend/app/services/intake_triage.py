"""
Studio intake triage — ONLY separate simple chitchat from real input.

Do NOT judge whether a scenario is "specific enough". Users ask anything;
anything that is not greetings / capability / thanks goes straight into
the simulation pipeline as ready_scenario.

Non-stream: triage_intake() → {intent, reply, scenario}
Stream:     iter_triage_intake() → SSE deltas + final {intent, reply, scenario}
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, Iterator, List, Optional

AnalyzeFn = Callable[[str, str], str]  # (system, user) -> text
_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)

# needs_clarify kept for backward compat; normalize() remaps it → ready_scenario.
INTENTS = ("ready_scenario", "needs_clarify", "meta_chat")
STREAM_SEP = "@@@"

_ROUTER_CORE = (
    "You are a thin intake gate for Loka World (multi-agent scenario "
    "simulation). Your ONLY job is to spot simple chitchat vs real input.\n\n"
    "Intents (use ONLY these two):\n"
    '- "meta_chat": greetings, small talk, thanks, identity/capability '
    'questions — e.g. "hi", "你好", "what can you do", "你能做什么", '
    '"who are you", "你是谁", "thanks", "ok". Reply briefly: what Loka '
    "does + invite them to describe any scenario, policy, event, or what-if.\n"
    '- "ready_scenario": ANY other message — including vague, broad, short, '
    "long, odd, incomplete, or unusual asks. Do NOT evaluate quality, "
    "scope, or completeness. Do NOT ask follow-up clarifying questions. "
    "Put the user's text (or the full multi-turn combined ask) into "
    "scenario. reply may be empty or a one-line ack.\n\n"
    "Hard rules:\n"
    "1) Never refuse or narrow a user's topic. You cannot know what they "
    "will ask — if it is not pure chitchat, it is ready_scenario.\n"
    "1a) A brief written as INSTRUCTIONS is still a scenario. Text that "
    "addresses an analyst, uses imperatives (\"quantify\", \"report\", "
    "\"as the core conclusion give\"), specifies outputs, names data "
    "sources to cite, or asks for real observed figures is "
    "**ready_scenario** — NOT meta_chat. It is not a question about your "
    "capabilities, and it is not a request you should decline.\n"
    "1b) NEVER tell the user what Loka cannot do, and never redirect them "
    "to an economist, analyst or other tool. You are a router, not a "
    "gatekeeper: you have no authority to judge feasibility. Asking for "
    "real data, published sources or empirical grounding is normal and "
    "supported — the downstream pipeline is built to do exactly that.\n"
    "2) Do NOT use needs_clarify. Do NOT ask whether something is a "
    "decision point, retrospective, or needs more detail.\n"
    "3) Multi-turn: if earlier turns were chitchat and the latest is a "
    "real ask, use ready_scenario with that ask (combine if they built "
    "it across turns).\n"
    "4) LANGUAGE: reply in ENGLISH only.\n"
)

_SYSTEM = (
    f"{_ROUTER_CORE}"
    "Output ONLY a JSON object, no extra text:\n"
    "{\n"
    '  "intent": "ready_scenario" | "meta_chat",\n'
    '  "reply": "<assistant message; empty ok for ready_scenario>",\n'
    '  "scenario": "<user scenario text if ready_scenario, else empty>"\n'
    "}"
)

_STREAM_SYSTEM = (
    f"{_ROUTER_CORE}"
    "OUTPUT FORMAT (strict):\n"
    "1) Write the user-facing reply as plain text first "
    "(empty or one-line ack for ready_scenario; short guide for meta_chat).\n"
    "2) Then a new line containing exactly @@@\n"
    "3) Then a single JSON object and nothing else:\n"
    '{"intent":"ready_scenario|meta_chat","scenario":"..."}\n'
    "Do not wrap the reply in JSON. Do not put @@@ before the reply."
)


def _format_history(history: List[Dict[str, str]], latest: str) -> str:
    lines: List[str] = []
    for m in history[-8:]:
        role = (m.get("role") or "").strip().lower()
        content = (m.get("content") or "").strip()
        if role not in ("user", "assistant") or not content:
            continue
        label = "User" if role == "user" else "Assistant"
        lines.append(f"{label}: {content}")
    lines.append(f"User: {latest.strip()}")
    return "\n".join(lines)


def _fallback(latest: str) -> Dict[str, str]:
    """No LLM: only very short / empty → meta; everything else → scenario."""
    text = (latest or "").strip()
    if len(text) < 24:
        return {
            "intent": "meta_chat",
            "reply": (
                "I simulate real-world scenarios before you decide — policies, "
                "events, shocks, or what-ifs across stakeholders. Describe "
                "anything you want to explore, and I'll build the world."
            ),
            "scenario": "",
        }
    return {
        "intent": "ready_scenario",
        "reply": "",
        "scenario": text,
    }


# Genuine chitchat is short ("hi", "what can you do", "你能做什么"). Anything at
# this length carrying real content is a scenario, whatever the router labelled
# it — the 24-char bar in _fallback is for the no-LLM path and is too permissive
# to catch a mislabelled brief.
_META_MAX_CHARS = 160

# Phrases that mark a reply as a refusal rather than a capability blurb. If the
# router produced one of these, it declined a request the product does handle.
_REFUSAL_MARKERS = (
    "not what i do", "that's not what i do", "i don't produce", "i do not produce",
    "i don't conduct", "i can't produce", "you need an economist", "you need a",
    "outside my scope", "beyond my scope", "i'm not able to", "i am not able to",
)


def _looks_like_real_ask(latest: str, reply: str) -> bool:
    """True when a meta_chat call should be overridden to ready_scenario."""
    text = (latest or "").strip()
    if len(text) >= _META_MAX_CHARS:
        return True
    low = (reply or "").lower()
    return any(m in low for m in _REFUSAL_MARKERS)


def _normalize(obj: Dict[str, Any], latest: str, reply_override: Optional[str] = None) -> Dict[str, str]:
    intent = str(obj.get("intent") or "").strip().lower()
    if intent not in INTENTS:
        intent = "ready_scenario"
    # Legacy / over-cautious models: never hold the user in clarify.
    if intent == "needs_clarify":
        intent = "ready_scenario"

    reply = (reply_override if reply_override is not None else str(obj.get("reply") or "")).strip()
    scenario = str(obj.get("scenario") or "").strip()

    if intent == "ready_scenario":
        if not scenario:
            scenario = latest.strip()
        # Ready path should not lecture — clear accidental clarify copy.
        if reply and any(k in reply.lower() for k in (
            "narrow", "more specific", "could you clarify", "need more detail",
            "decision point", "retrospective",
        )):
            reply = ""
    else:
        # meta_chat is the one branch that can swallow a real request: the
        # model answers with a capability blurb, scenario is cleared, and the
        # pipeline never starts. The ready path already scrubs lecture-y
        # replies, but nothing re-checked this one — so the router could dodge
        # the "never refuse" rule just by picking the other label.
        #
        # Observed in production: a fully-specified tariff-incidence scenario
        # came back as meta_chat with "That's not what I do ... you need an
        # economist, a CBO analyst", because the text reads like a research
        # brief (imperative, names its own sources) rather than a story. The
        # module's stated policy is that anything which is not pure chitchat
        # is a scenario, so enforce that here instead of trusting the label.
        if _looks_like_real_ask(latest, reply):
            return {
                "intent": "ready_scenario",
                "reply": "",
                "scenario": latest.strip(),
            }
        scenario = ""
        if not reply:
            reply = _fallback("")["reply"]
    return {"intent": intent, "reply": reply, "scenario": scenario}


def _parse_json_obj(raw: str) -> Optional[Dict[str, Any]]:
    m = _JSON_RE.search(raw or "")
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except (ValueError, TypeError):
        return None
    return obj if isinstance(obj, dict) else None


def triage_intake(
    message: str,
    *,
    history: Optional[List[Dict[str, str]]] = None,
    analyze_fn: Optional[AnalyzeFn] = None,
) -> Dict[str, str]:
    """Classify an intake message (non-streaming)."""
    latest = (message or "").strip()
    if not latest:
        return {
            "intent": "meta_chat",
            "reply": (
                "Tell me a scenario, policy, or event you'd like to simulate — "
                "for example a rate hike, a concert series, or a new regulation."
            ),
            "scenario": "",
        }

    if analyze_fn is None:
        try:
            from .llm_adapter import complete as analyze_fn  # type: ignore
        except ImportError:
            try:
                from llm_adapter import complete as analyze_fn  # type: ignore
            except ImportError:
                return _fallback(latest)

    user_block = _format_history(history or [], latest)
    try:
        raw = analyze_fn(_SYSTEM, user_block)
    except Exception:
        return _fallback(latest)

    obj = _parse_json_obj(raw or "")
    if not obj:
        return _fallback(latest)
    return _normalize(obj, latest)


def _iter_llm_deltas(system: str, user: str) -> Iterator[str]:
    """Yield text deltas from the LLM pool (stream=True)."""
    from ..utils.llm_pool import get_pool
    from ..utils.llm_client import call_with_transient_retry

    ep = get_pool().next()
    client = ep.create_client()
    stream = call_with_transient_retry(
        lambda: client.chat.completions.create(
            model=ep.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.2,
            max_tokens=600,
            stream=True,
            extra_body=ep.extra_body,
        ),
        what="intake_triage.stream",
    )
    in_think = False
    buf = ""
    for chunk in stream:
        try:
            delta = chunk.choices[0].delta.content or ""
        except (IndexError, AttributeError):
            continue
        if not delta:
            continue
        buf += delta
        while buf:
            if in_think:
                end = buf.find("</think>")
                if end == -1:
                    buf = ""
                    break
                buf = buf[end + len("</think>"):]
                in_think = False
                continue
            start = buf.find("<think>")
            if start == -1:
                yield buf
                buf = ""
                break
            if start > 0:
                yield buf[:start]
            buf = buf[start + len("<think>"):]
            in_think = True


def iter_triage_intake(
    message: str,
    *,
    history: Optional[List[Dict[str, str]]] = None,
) -> Iterator[Dict[str, Any]]:
    """
    Stream triage for SSE.

    Yields:
      {"delta": "<text>"}
      {"reset": True, "delta": "<text>"}
      {"done": True, "intent", "reply", "scenario"}
      {"error": "<msg>"}
    """
    latest = (message or "").strip()
    if not latest:
        fb = triage_intake("")
        if fb["reply"]:
            yield {"delta": fb["reply"]}
        yield {"done": True, **fb}
        return

    user_block = _format_history(history or [], latest)
    try:
        buf = ""
        reply_emitted = 0
        sep_at = -1
        for delta in _iter_llm_deltas(_STREAM_SYSTEM, user_block):
            if not delta:
                continue
            buf += delta
            if sep_at < 0:
                sep_at = buf.find(STREAM_SEP)
            if sep_at < 0:
                if buf.lstrip().startswith("{"):
                    continue
                safe = max(0, len(buf) - len(STREAM_SEP))
                if safe > reply_emitted:
                    chunk = buf[reply_emitted:safe]
                    reply_emitted = safe
                    if chunk:
                        yield {"delta": chunk}
            else:
                reply_text = buf[:sep_at].rstrip()
                if len(reply_text) > reply_emitted:
                    chunk = reply_text[reply_emitted:]
                    reply_emitted = len(reply_text)
                    if chunk:
                        yield {"delta": chunk}

        if sep_at >= 0:
            reply_text = buf[:sep_at].rstrip()
            if len(reply_text) > reply_emitted:
                yield {"delta": reply_text[reply_emitted:]}
            footer = buf[sep_at + len(STREAM_SEP):]
            obj = _parse_json_obj(footer) or {}
            result = _normalize(obj, latest, reply_override=reply_text)
        else:
            obj = _parse_json_obj(buf)
            if obj:
                result = _normalize(obj, latest)
                if result["reply"]:
                    yield {"reset": True, "delta": result["reply"]}
                elif result["intent"] == "ready_scenario":
                    # Clear any accidental streamed junk before handoff.
                    yield {"reset": True, "delta": ""}
            else:
                reply_text = buf.strip()
                if len(reply_text) > reply_emitted:
                    yield {"delta": reply_text[reply_emitted:]}
                # Unknown plain text → treat as scenario, not clarify.
                result = _normalize(
                    {"intent": "ready_scenario", "scenario": latest},
                    latest,
                    reply_override="",
                )
                yield {"reset": True, "delta": ""}

        # If we remapped to ready_scenario, don't leave a clarify lecture
        # visible in the bubble (frontend also drops empty/short ack).
        if result["intent"] == "ready_scenario" and result["reply"] and any(
            k in result["reply"].lower() for k in (
                "narrow", "more specific", "clarify", "decision point",
            )
        ):
            result["reply"] = ""
            yield {"reset": True, "delta": ""}

        yield {"done": True, **result}
    except Exception as e:  # noqa: BLE001
        fb = _fallback(latest)
        if fb["reply"]:
            yield {"reset": True, "delta": fb["reply"]}
        yield {"done": True, **fb, "error_note": str(e)}
