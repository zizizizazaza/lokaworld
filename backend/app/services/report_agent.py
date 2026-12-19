"""
Report Agent服务
使用LangChain + Zep实现ReACT模式的模拟报告生成

功能：
1. 根据模拟需求和Zep图谱信息生成报告
2. 先规划目录结构，然后分段生成
3. 每段采用ReACT多轮思考与反思模式
4. 支持与用户对话，在对话中自主调用检索工具
"""

import os
import json
import time
import re
from typing import Dict, Any, List, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from ..config import Config
from ..utils.llm_client import LLMClient
from ..utils.logger import get_logger
from ..utils.locale import get_language_instruction, get_locale, t
from .zep_tools import (
    ZepToolsService,
    SearchResult,
    InsightForgeResult,
    PanoramaResult,
    InterviewResult
)

logger = get_logger('mirofish.report_agent')


_MODEL_LABELS = {
    "io":   "Input-Output analysis",
    "cge":  "Computable General Equilibrium (CGE) modelling",
    "mc":   "Monte Carlo simulation",
    "dsge": "Dynamic Stochastic General Equilibrium (DSGE) modelling",
    "var":  "Vector Autoregression (VAR) / Bayesian VAR",
}


def _ends_like_sentence(text: str) -> bool:
    """Heuristic for 'this Final Answer finished cleanly'. Accepts sentence
    punctuation (CJK + latin), closing quotes/brackets, and markdown table
    rows / code fences — sections legitimately end on all of these. A bare
    word/number ending (e.g. '...is **SGD 100') reads as max_tokens
    truncation."""
    tail = (text or "").rstrip()
    # Trailing emphasis/heading markup shouldn't hide the real last char.
    tail = tail.rstrip("*_#` \t")
    if not tail:
        return False
    return tail[-1] in "。．.!?！?…;；\"”'’)）]】』|>-"


# ── ReACT scaffolding leak guard ─────────────────────────────────────────
# When a section's ReACT loop exhausts its iterations while the model is still
# in tool-calling mode, the forced-finalization fallback used to ship the raw
# model turn — reasoning + a <tool_call> block — as the chapter body. A live
# run shipped "Understood. I have now made 2 tool calls. Let me make one final
# call… <tool_call>{…}</tool_call>" as an entire section. These helpers detect
# and strip that scaffolding. Deliberately conservative: <tool_call> tags are
# removed wholesale (they never occur in real report prose), and narration is
# stripped ONLY from the leading run of lines and only when a line is
# unmistakably ReACT chatter, so genuine body prose is never touched.
# `tool_calls?` on BOTH tags, because the model pluralises them and the strict
# form silently threw the call away. Measured over 2,348 shipped turns that
# contained a tool call: 336 closed with </tool_calls> and 16 opened with
# <tool_calls>, so 19% of every tool call the model made never ran. The two
# tools lost most were interview_agents (253) and web_search (193) — which is
# why so many chapters carry no [WEB] citation at all.
#
# It also fed the preamble problem: a dropped call left the tool counter short,
# the loop asked for another, the model re-sent the same block, it was dropped
# again, and the section burned its iterations on narration about tools it
# believed it had called.
# The opener, tolerant of whatever the model prefixes it with — DeepSeek emits
# "<｜｜DSML｜｜tool_call>" when its own delimiter token leaks into the text.
_TOOL_CALL_OPEN_TAG_RE = re.compile(r'<[^>\n]{0,40}tool_calls?\s*>', re.I)
# The closer, in every shipped form INCLUDING the bare delimiter with no tag
# name in it at all.
_TOOL_CALL_CLOSE_RE = re.compile(
    r'</[^>\n]{0,40}(?:tool_calls?|DSML[^>\n]{0,8})\s*>', re.I)
_TOOL_CALL_BLOCK_RE = re.compile(
    _TOOL_CALL_OPEN_TAG_RE.pattern + r'.*?' + _TOOL_CALL_CLOSE_RE.pattern,
    re.DOTALL | re.IGNORECASE)
_TOOL_CALL_OPEN_RE = re.compile(
    _TOOL_CALL_OPEN_TAG_RE.pattern + r'.*$', re.DOTALL | re.IGNORECASE)


def _tool_call_payloads(response: str) -> List[str]:
    """The JSON objects carried by tool-call blocks, closing tag ignored.

    Anchors on the opening tag and reads ONE balanced object after it, tracking
    string state so a brace inside a search query cannot terminate it early.
    Nothing is returned when the opener is not followed by an object, so this
    cannot invent a call out of ordinary prose.
    """
    out: List[str] = []
    text = response or ""
    for m in _TOOL_CALL_OPEN_TAG_RE.finditer(text):
        i = m.end()
        while i < len(text) and text[i].isspace():
            i += 1
        if i >= len(text) or text[i] != '{':
            continue
        depth = 0
        in_str = esc = False
        for j in range(i, len(text)):
            c = text[j]
            if in_str:
                if esc:
                    esc = False
                elif c == '\\':
                    esc = True
                elif c == '"':
                    in_str = False
            elif c == '"':
                in_str = True
            elif c == '{':
                depth += 1
            elif c == '}':
                depth -= 1
                if depth == 0:
                    out.append(text[i:j + 1])
                    break
    return out
_REACT_LEAD_LINE_RE = re.compile(
    r'^\s*(?:'
    r'understood[.,!:]*\s*$|got it[.,!:]*\s*$|okay[.,!:]*\s*$|ok[.,!:]*\s*$|'
    r'sure[.,!:]*\s*$|alright[.,!:]*\s*$|'
    # Only "let me / i'll / i will" + a TOOL-ACTION verb — never plain content
    # openers like "Let me be clear" or "I will now summarize".
    r'let me (?:make|do|try|run|call|search) (?:a|an|one|another|the|my|more)?\s*'
    r'(?:tool|call|search|quer|final)?|'
    r"i'?ll (?:make|do|try|run|call|search) (?:a|an|one|another|the|my|more)?\s*"
    r'(?:tool|call|search|quer|final)?|'
    r'i will (?:make|do|try|run|call|search) (?:a|an|one|another|the|my|more)?\s*'
    r'(?:tool|call|search|quer|final)?|'
    r"i(?:'ve| have) (?:now )?made \d+ tool call|"
    r'before (?:outputting|writing|producing|giving) (?:the )?final answer|'
    r'(?:action|observation|thought)\s*:|'
    r'明白了?[。，,！]*\s*$|好的[。，,！]*\s*$|收到[。，,！]*\s*$|'
    r'让我(?:先|再|来|现在)*(?:调用|搜索|执行)(?:工具|一次)?|'
    r'我(?:现在|将|需要|应该|先|再)*(?:调用工具|再(?:搜索|调用)|执行工具)'
    r')',
    re.IGNORECASE)


# "Final Answer" alone on a line (optionally "#"-prefixed or ":"-suffixed).
# Anchored to a whole line so a mention inside prose — "before writing the
# Final Answer I checked ..." — is not mistaken for the marker.
_FINAL_ANSWER_LINE_RE = re.compile(
    r"^[ \t]*#*[ \t]*final[ \t]*answer[ \t]*[:：]?[ \t]*$",
    re.IGNORECASE | re.MULTILINE)


# A turn that ENDS by announcing the chapter is a PLAN, not the chapter. A
# finished section never signs off with "Let me write the final answer now."
# Production leak: a chapter shipped as "I now have both rich simulation data
# and real-world regulatory grounding… The key elements I have: … I need to
# structure this as: … Let me write the final answer now." Nothing caught it —
# it carries no <tool_call> (so _has_react_scaffolding is False), no standalone
# "Final Answer" marker, and its opening line is ordinary prose the lead-line
# patterns rightly ignore. Matched on the TAIL only: a real chapter may say
# "let me be concrete" mid-body, so anchoring to the last lines keeps this
# precise enough to act on.
_PREAMBLE_TAIL_RE = re.compile(
    r"(?:let me|i'?ll|i will|now i'?ll|allow me to)\s+(?:now\s+)?"
    r"(?:write|draft|produce|compose|synthesi[sz]e|put together|deliver)\b"
    r"|(?:here|below)\s+(?:is|are|comes)\s+(?:the|my)\s+"
    r"(?:final answer|chapter|section|write-?up)\b"
    r"|(?:现在|下面)?我?(?:来|就)?(?:开始)?(?:撰写|输出|生成)(?:最终答案|本章|章节|正文)",
    re.IGNORECASE)


def _is_unfinished_preamble(text: str) -> bool:
    """True when a model turn ends by ANNOUNCING the chapter instead of being it."""
    lines = [ln for ln in (text or "").strip().split("\n") if ln.strip()]
    return bool(lines) and bool(_PREAMBLE_TAIL_RE.search("\n".join(lines[-3:])))


# P3 — the chapter's first line must be a SHAPE, not a tone.
# "Is this paragraph narration?" is a semantic judgement, and three successive
# regex answers to it have each been walked around. "Is this line a heading or
# a bold lead?" is syntactic, the model satisfies it trivially, and there is
# nothing to argue with. The prompt states the rule; this is its check.
_CHAPTER_OPENER_RE = re.compile(r'^\s*(?:#{2,6}\s+\S|\*\*[^*].*\*\*)')

# P2 — the trigger. Deliberately SENSITIVE, and vetoed by nothing: once a
# positive costs one regeneration instead of deleting text, the precision that
# forced the old cutter to carry vetoes is no longer needed — and those vetoes
# are exactly what the leaks walked through.
_PROCESS_TALK_RE = re.compile(
    r"(?i)\b(tool call|tool allocation|tool allowance|web_search|interview_agents"
    r"|token budget|i have (?:now )?(?:reached|exhausted|completed|gathered"
    r"|sufficient|rich)|i need to (?:include|add|write|be (?:direct|transparent))"
    r"|let me (?:write|compose|synthesi[sz]e|structure|construct|now)"
    r"|now i'?ll|i'?ll (?:now )?(?:write|draft|compose)"
    r"|the (?:chapter|section|executive summary) must|key numbers to use"
    r"|i cannot complete)")


def _drop_narrating_head(text: str, log: bool = True) -> str:
    """P4 — drop leading paragraphs that are still process talk, no vetoes.

    Runs only after P2 has asked twice for a clean chapter and been ignored, so
    the usual caution is inverted: the earlier cutters refuse to act whenever a
    paragraph carries a citation or a figure, and narration that merely NAMES
    those markers has slipped through that refusal three times. Here the
    opening's own voice decides, and nothing overrides it.

    Two limits keep a misfire survivable: it walks at most a handful of
    paragraphs, and it keeps the original whenever too little would remain —
    shipping a messy chapter beats shipping a stub.
    """
    if not text:
        return text
    paras = re.split(r"\n\s*\n", text)
    keep = 0
    for i, para in enumerate(paras[:_PREAMBLE_WINDOW_PARAS]):
        p = para.strip()
        if not p or _HR_ONLY_RE.match(p):
            keep = i + 1
            continue
        if _PROCESS_TALK_RE.search(_DOUBLE_QUOTED_RE.sub("", p)) \
                or _narrates_in_first_person(p) \
                or _LIST_LINE_RE.match(p.split("\n")[0]) \
                or _LEAD_IN_RE.match(p):
            keep = i + 1
            continue
        break
    if not keep:
        return text
    tail = "\n\n".join(paras[keep:]).strip()
    # A cut that leaves almost nothing was not the seam.
    if len(tail) < _MIN_BODY_AFTER_CUT:
        return text
    if log:
        logger.warning("P4 fallback: dropped %d narrating paragraph(s) from a "
                       "chapter that survived two regeneration requests", keep)
    return tail


def _has_body_after_head(text: str) -> bool:
    """Is there a real chapter behind the narration, or only the narration?

    Decides which remedy applies once the regeneration requests are spent.
    A plan glued to a chapter can be cut (P4). A refusal has nothing behind it,
    and cutting correctly refuses to leave a stub — so the narration would ship
    as the chapter unless the section is written again from scratch.
    """
    # log=False: this is a probe, not the cut. Letting it log announced a P4
    # fallback that had not happened yet, on every routing decision.
    return _drop_narrating_head(text or "", log=False) != (text or "")


def _opens_with_process_talk(text: str) -> Optional[str]:
    """Why this turn's opening is not a chapter, or None when it is one.

    Looks at the FIRST paragraph only. The failure this exists for is a plan
    glued to the front of a real chapter: the chapter part satisfies every
    structural gate (tool count, figure, [WEB] citation, finished sentence), so
    no whole-turn check can see it, and cutting it out afterwards is the
    approach that has now been escaped three times — once per veto.
    """
    body = (text or "").strip()
    if not body:
        return None
    first = re.split(r"\n\s*\n", body)[0].strip()
    if not first:
        return None
    if _PROCESS_TALK_RE.search(_DOUBLE_QUOTED_RE.sub("", first)):
        return "开头在描述写作过程或工具使用，而不是章节内容"
    if _narrates_in_first_person(first):
        return "开头用第一人称叙述（报告的语域是第三人称）"
    # The shape half, switchable. It is the only rule here whose cost scales
    # with prompt compliance rather than with defect rate.
    if (Config.REPORT_REQUIRE_CHAPTER_OPENER
            and not _CHAPTER_OPENER_RE.match(first)):
        return "第一行既不是标题行也不是加粗提要句"
    return None


# Marks only real chapter content carries: a citation, a quoted source, or a
# figure. Narration never has one, so their presence VETOES a cut. Without this
# veto the title-seam rule destroyed 2,692 characters of a shipped Risk Register
# whose body legitimately restated the chapter title as an internal divider —
# the chapter then opened mid-way, on a bare table row.
# An exhibit marker counts only when its PAYLOAD follows. A bare `[[exhibit]]`
# is the model naming the requirement, not placing a figure — and because the
# veto believed it, a shipped chapter 7 opened on the model's own to-do list:
#
#     Now I'll write the "Implications for Decision-Makers" chapter …
#     5. Include at least one [[exhibit]], one markdown table, and 2+ agent quotes
#     Let me structure this around the core tension: …
#
# The first paragraph was cut, then the numbered list vetoed the rest of the
# scan, so the chapter began at "1. Aggregate positions per ministry".
#
# Measured across 105 shipped reports: 194 exhibit markers are followed by their
# JSON payload and exactly 1 is not — and that one is itself leaked narration
# ("I need to include: - At least 1 [[exhibit]] (HARD CHECK)"). So requiring the
# payload has no false negatives on real content.
#
# [SIM]/[WEB] are deliberately NOT tightened the same way: 268 of them sit
# inline in ordinary prose against 1630 in blockquotes, so demanding a
# blockquote would throw away real citations.
_CHAPTER_EVIDENCE_RE = re.compile(
    r'\[SIM\]|\[WEB\]|^[ \t]*>|\[\[\s*exhibit[^\]]*\]\]\s*\{|\[\[\s*chart\s*:',
    re.MULTILINE | re.IGNORECASE)


def _carries_chapter_evidence(text: str) -> bool:
    """True when this span is chapter content, not narration about writing it.

    Inline-code spans are dropped first: narration that explains the format
    ("requires at least 2 `[SIM]` quoted references") is discussing the syntax,
    not citing anything, and letting it veto a cut left whole refusal turns in
    the report. That only ever covered BACKTICKED mentions, though — the model
    is free to write the marker bare, and did.
    """
    return bool(_CHAPTER_EVIDENCE_RE.search(
        re.sub(r'`[^`]*`', '', text or "")))


def _normalize_title(s: str) -> str:
    """Title reduced to a comparable core: no markdown, no dash/space variance."""
    s = re.sub(r'[*_`#]', '', s or '')
    s = re.sub(r'[\s ]+', ' ', s)
    s = re.sub(r'[—–−-]+', '-', s)
    return s.strip().strip(':：-').strip().lower()


# Minimum body kept after a preamble cut. If less than this survives, the match
# was probably not the seam and shipping the messy version beats shipping a stub.
_MIN_BODY_AFTER_CUT = 400


def _cut_preamble_at_restated_title(text: str, section_title: str) -> str:
    """Drop planning narration that precedes a restated section title.

    A model that narrates its plan and then writes the chapter marks the seam by
    restating the chapter title. A shipped Executive Summary looked exactly like:

        I now have both real-world CBO data and simulation agent interviews.
        **Core numbers I must use (from the locked fact table):**
        - Total net income effect: $30.2 billion …
        Let me write the Executive Summary now.
        ---
        **Executive Summary — The $12 minimum wage is a net win …**
        The $12 federal minimum wage is a concentrated, progressive transfer …

    Both halves are real, so every structural gate passed: the chapter part has
    figures, citations and a clean ending. Only the seam is wrong.

    The restatement is a dependable anchor precisely because the prompt forbids
    it ("❌ 不要写"{section_title}"作为开头") — it shows up when the model
    switches from planning to writing. It is unwanted on its own too: the
    renderer already prints the title as `## {title}`, which is why the shipped
    page showed the title twice. So the line goes with the preamble.

    Matched on a WHOLE line only, so a mid-sentence mention — this very leak
    contains `The chapter title says "costs 1.2 million jobs"` — is not a seam.
    """
    if not text or not section_title:
        return text
    want = _normalize_title(section_title)
    if len(want) < 12:            # too generic to anchor on safely
        return text

    lines = text.split("\n")
    for i, line in enumerate(lines):
        got = _normalize_title(line)
        if not got:
            continue
        # Equal, or one is a solid prefix of the other (the model sometimes
        # trims a very long title).
        hit = got == want or (
            min(len(got), len(want)) >= 20
            and (got.startswith(want[:40]) or want.startswith(got[:40]))
        )
        if not hit:
            continue
        tail = "\n".join(lines[i + 1:]).strip()
        # Veto: if what we'd drop already reads as chapter content, this is an
        # internal divider, not the seam between narration and the chapter.
        if _carries_chapter_evidence("\n".join(lines[:i])):
            break
        if len(tail) >= _MIN_BODY_AFTER_CUT:
            return tail
        break                     # first restatement is the seam; don't hunt on
    return text


# First-person SINGULAR. The report's register is third person throughout
# ("our simulation", "the evidence"); singular "I" shows up only inside agent
# quotes, which are blockquotes or double-quoted spans and are removed before
# matching. "we"/"our" deliberately do NOT match — that voice IS the report.
_FIRST_PERSON_RE = re.compile(
    r"(?<![A-Za-z'’])(I|I'm|I'll|I've|I'd|me|my|myself)(?![A-Za-z'’])")
_DOUBLE_QUOTED_RE = re.compile(r'["“][^"”]{0,600}["”]')
_HR_ONLY_RE = re.compile(r'^\s*(?:-{3,}|\*{3,}|_{3,})\s*$')

# Two texts concatenated with no space: a sentence-ending period followed
# immediately by a capitalised word. Prose always puts a space after a period,
# so this only happens where the model's last planning sentence was glued to the
# chapter's first ("…Let me write this now.This chapter defines how…"). The
# lookbehind rules out ellipses ("specialists...Technical") and initialisms
# ("U.S.Department"), which are the only other ways the pattern arises.
# Measured across 512 shipped sections: 1 match, 0 false positives.
_FUSED_SEAM_RE = re.compile(r"(?<![A-Z.])\.(?=[A-Z][a-z])")

# How far into a section to look for the end of a narration block. The block can
# open with material that is not itself first-person — an inventory of what the
# model has ("1. Real-world baselines: …"), a "Key points to cover:" list — so
# the scan cannot stop at the first non-narrating paragraph. It is bounded so a
# stray first-person line deep in a chapter can never take the body with it.
_PREAMBLE_WINDOW_PARAS = 8

# A list line, or a short lead-in that introduces one ("Key points to cover:").
# These are the non-first-person shapes a narration block uses; ordinary chapter
# prose is neither, which is what stops the scan from eating real content.
_LIST_LINE_RE = re.compile(r'^\s*(?:\d+[.)]|[-*•])\s+\S')
_LEAD_IN_RE = re.compile(r'^[^\n]{0,120}[:：]\s*$')


def _is_preamble_shaped(paragraph: str) -> bool:
    """Can the preamble scan pass THROUGH this paragraph?

    Only narration shapes may be crossed: first-person text, a list, or a short
    colon lead-in. An ordinary prose paragraph stops the scan — without that
    stop, a chapter whose first citation comes late and which says "I" somewhere
    in paragraph five had its opening analysis deleted (measured: three sections,
    1.4k–2.4k characters each).
    """
    p = (paragraph or "").strip()
    if not p:
        return True
    if _narrates_in_first_person(p):
        return True
    lines = [ln for ln in p.split("\n") if ln.strip()]
    if any(_LIST_LINE_RE.match(ln) for ln in lines):
        return True
    return bool(_LEAD_IN_RE.match(p))


def _narrates_in_first_person(paragraph: str) -> bool:
    """True when a paragraph speaks as the model rather than as the report."""
    text = " ".join(ln for ln in (paragraph or "").split("\n")
                    if not ln.lstrip().startswith(">"))
    return bool(_FIRST_PERSON_RE.search(_DOUBLE_QUOTED_RE.sub("", text)))


def _cut_first_person_preamble(text: str) -> str:
    """Drop leading paragraphs that narrate the writing task instead of reporting.

    The seam cut above needs the model to restate the chapter title. Often it
    doesn't, so there is no anchor — but there is still a tell. Measured across
    all 471 sections of 78 shipped reports, 16 opening paragraphs used
    first-person singular outside a quote, and every single one was leaked
    narration:

        "I need to add exhibits to this methodology chapter."
        "I now have rich data from both real-world sources … Let me compose …"
        "I've exhausted my tool allowance (3 calls)."
        "I need to be direct with you: I cannot complete this task as requested."

    Zero were chapter prose. So this is a REGISTER test rather than a phrase
    list: it does not care which verbs the model narrates with, only that the
    voice switched from the report's to the model's own.

    The block does not have to OPEN in first person. A shipped Methodology
    chapter began with a numbered inventory and only turned first-person three
    paragraphs in:

        1. Real-world baselines: IMF projected savings rate decline from 28% …
        2. Rich agent interview data covering: generational divide in response …
        3. The locked number table with all the key metrics.
        Let me construct the methodology chapter with the Calibration section …
        Key points to cover:
        - Calibration section (mandatory)
        Let me write this now.This chapter defines how "response" is measured …

    So the scan runs to the LAST narrating paragraph inside a bounded window
    rather than stopping at the first paragraph that is not itself narration —
    and that last paragraph may be fused to the chapter's opening sentence with
    no space, in which case the cut lands mid-paragraph.
    """
    if not text:
        return text
    paras = re.split(r"\n\s*\n", text)

    # Index of the last narrating paragraph, scanning a bounded prefix. Stop at
    # the first paragraph carrying chapter evidence: a citation or figure means
    # the chapter proper has started, and nothing past it is preamble.
    last = -1
    for i, para in enumerate(paras[:_PREAMBLE_WINDOW_PARAS]):
        # A citation or figure means the chapter proper has started; ordinary
        # prose means it never was preamble. Either way, stop.
        if _carries_chapter_evidence(para) or not _is_preamble_shaped(para):
            break
        if _narrates_in_first_person(para):
            last = i
    if last < 0:
        return text

    # The narration's final sentence may be glued to the chapter's first with no
    # space. Cut at that seam so the body sentence survives; otherwise drop the
    # whole paragraph.
    head, seam = paras[last], _FUSED_SEAM_RE.search(paras[last])
    rest = paras[last + 1:]
    if seam:
        remainder = head[seam.end():].strip()
        cut_span = "\n\n".join(paras[:last] + [head[:seam.end()]])
        parts = ([remainder] if remainder else []) + rest
    else:
        cut_span = "\n\n".join(paras[:last + 1])
        parts = rest

    # Same veto as the title-seam cut: never drop a span that already reads as
    # chapter content.
    if _carries_chapter_evidence(cut_span):
        return text

    # A separator the narration left behind ("…Let me compose the chapter.\n\n---")
    # would otherwise open the chapter with a stray rule.
    while parts and (not parts[0].strip() or _HR_ONLY_RE.match(parts[0].strip())):
        parts = parts[1:]

    tail = "\n\n".join(parts).strip()
    # Never leave a stub: a section that narrates all the way down is a refusal,
    # which the refusal gate owns — keep it whole rather than emptying it.
    return tail if len(tail) >= _MIN_BODY_AFTER_CUT else text


def _has_react_scaffolding(text: str) -> bool:
    """True when `text` still carries a ReACT tool-call block — the
    unambiguous signal that a raw agent turn leaked instead of chapter prose.
    (Leading narration alone is handled by stripping, not by this trigger.)

    Shares the opener pattern with the parser so the two can never disagree
    about what a tool call looks like. They did: the test was a substring match
    on "<tool_call>" including the bracket, which matches neither the plural
    opener nor DeepSeek's "<｜｜DSML｜｜tool_call>" — so those turns were not
    recognised as scaffolding at all and their raw tags could reach a reader.
    """
    return bool(text) and bool(_TOOL_CALL_OPEN_TAG_RE.search(text))


def _strip_react_scaffolding(text: str) -> str:
    """Remove ReACT tool-call blocks and leading narration that can leak into
    a section body. Conservative: only <tool_call> blocks (never valid report
    prose) and a LEADING run of unmistakable ReACT chatter lines are removed;
    stripping stops at the first real content line so body prose is untouched."""
    if not text:
        return text
    cleaned = _TOOL_CALL_BLOCK_RE.sub("", text)
    cleaned = _TOOL_CALL_OPEN_RE.sub("", cleaned)  # dangling opener (cut-off turn)

    # A "Final Answer:" line of its own means everything above it was
    # bookkeeping, however chatty. Line-by-line stripping alone could not
    # clear this production leak, whose Thought block was a prose list the
    # lead-line patterns do not match:
    #     Thought
    #     I've now exhausted my 3 tool calls:
    #     interview_agents — returned declining responses ...
    #     Final Answer
    #     Market contraction in China presents ...
    # Take the LAST marker, and only when real content follows it.
    for _m in _FINAL_ANSWER_LINE_RE.finditer(cleaned):
        _tail = cleaned[_m.end():].strip()
        if _tail:
            cleaned = _tail

    lines = cleaned.split("\n")
    i = 0
    while i < len(lines):
        ln = lines[i].strip()
        if ln == "" or _REACT_LEAD_LINE_RE.match(ln):
            i += 1
            continue
        break
    return "\n".join(lines[i:]).strip()


# Bare consulting-template section names. The planner prompt bans these
# ("otherwise all reports look alike → failure") but the LLM still emits them
# on some runs, and nothing checked — one production run shipped all seven
# chapters as bare template names. A title passes if it carries a conclusion
# after the type word (":" / "—"), so "Executive Summary — the tax does not
# cover the bill" is fine while "Executive Summary" is not.
# Does a section body carry a figure? Used by the hard check that rejects a
# figureless Final Answer. Accepts EITHER block type: the exhibit is what we
# want (real report numbers, its own JSON spec) but a chart placeholder still
# puts a visual on the page, and rejecting a section that supplied one would be
# pedantry. Tolerates the whitespace variants a model produces.
_FIGURE_BLOCK_RE = re.compile(
    r"\[\[\s*exhibit\s*\]\]|\[\[\s*chart\s*:\s*[a-z_]+\s*\]\]",
    flags=re.IGNORECASE,
)

_BARE_SECTION_NAMES = {
    "executive summary", "situation assessment", "core findings",
    "scenario analysis", "risk register", "implications",
    "decision-relevant implications", "recommendations",
    "methodology", "methodology & key metric construction",
    "second-order effects", "conclusion",
}


def _bare_outline_titles(sections) -> List[str]:
    """Return the section titles that are bare template names (no conclusion).

    Used to reject a lazy outline and re-prompt. Methodology is exempt: the
    planner prompt pins its name deliberately so the chapter is findable.
    """
    bad = []
    for s in sections:
        raw = (getattr(s, "title", "") or "").strip()
        # Anything after ':' or an em/en dash is the conclusion clause.
        head = re.split(r"[—–:]", raw, 1)[0].strip().lower().rstrip(".")
        if not raw:
            bad.append(raw)
            continue
        has_clause = len(re.split(r"[—–:]", raw, 1)) > 1 and len(raw) > len(head) + 6
        if head in _BARE_SECTION_NAMES and not has_clause:
            if head.startswith("methodology"):
                continue  # name is pinned on purpose
            bad.append(raw)
    return bad


# A conclusion clause long enough to hold two findings is one that dropped the
# qualifiers keeping each of them true. A shipped chapter was titled "Core
# Findings — Labor supply rises but with a U-shaped age response; savings
# increase most among 50-59 year-olds, while support is highest among urban,
# educated, and higher-income households" — 30 words, three clauses, and the
# middle one states the opposite of the finding (the savings rate FALLS; the
# 50-59 rise is a compositional detail). At 15 words there is room for one
# claim and its qualifier, which is exactly the trade we want the planner to
# make: drop the second finding, not the condition that makes the first true.
#
# Recalibrated 15 → 20 against the 528 shipped titles that carry a clause.
# 15 sat at p90, but the 16-18 band is mostly clean single-claim work — "Core
# Findings — Job is the only milestone where the youngest and oldest diverge by
# more than 10 points" is 16 words and exactly right. Flagging it cost a retry
# and taught the planner nothing. The stuffing that actually hurts starts around
# 20 (p96): three findings strung together, and the UI truncates them anyway.
# The >=2-joins rule below is what catches stuffing at any length, so lifting the
# word cap does not let the 30-word example above through.
_MAX_TITLE_CLAUSE_WORDS = 20
_TITLE_SECOND_CLAIM_RE = re.compile(
    r";|\bwhile\b|\bwhereas\b|\bbut also\b|，而|；|、而", re.I)


def _overlong_outline_titles(sections) -> List[str]:
    """Titles whose conclusion clause runs long or carries a second claim.

    Returns "<title> — <why>" strings, ready for a re-prompt. Only the clause
    AFTER the type word is measured: "Core Findings — …" spends no budget on
    the prefix the reader needs for navigation.
    """
    bad = []
    for s in sections:
        raw = (getattr(s, "title", "") or "").strip()
        parts = re.split(r"[—–:]", raw, 1)
        if len(parts) < 2:
            continue                      # no clause to measure
        clause = parts[1].strip()
        if not clause:
            continue
        words = len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'’\-]*", clause)) or len(clause) // 2
        joins = len(_TITLE_SECOND_CLAIM_RE.findall(clause))
        # A separator ALONE is not the defect. Measured over 512 shipped titles,
        # ten carry one; three of those are short and good — "Reform gains fade
        # for older workers, while younger households see net benefits" is a
        # contrast that IS the finding. What fails is stuffing: an over-long
        # clause, or three claims strung together.
        if words > _MAX_TITLE_CLAUSE_WORDS:
            bad.append(f"{raw} — 结论小句 {words} 词，超过 {_MAX_TITLE_CLAUSE_WORDS} 词上限")
        elif joins >= 2:
            bad.append(f"{raw} — 结论小句里串了 {joins + 1} 个结论")
    return bad


def _shorten_title_prompt(offenders: List[str]) -> str:
    """A repair prompt for overlong titles alone — no outline context.

    Kept narrow on purpose. The previous design asked for the whole outline
    again and scored 0/6 on shipped runs, partly because the instruction
    contradicted itself: "fit in 15 words" AND "keep every qualifier or the
    title states the reverse of its own finding". For a genuinely three-claim
    finding both cannot hold, so the model changed nothing (two runs returned a
    byte-identical title). Naming which claim to drop resolves it.
    """
    return (
        "以下章节标题的结论小句太长或串了多个结论。请逐条改写,只返回 JSON:\n"
        + "\n".join(f"  - {x}" for x in offenders)
        + "\n\n规则:\n"
        f"1. 保留破折号前的类型词(Executive Summary / Core Findings 等)不变。\n"
        f"2. 破折号后只说**一个**结论,≤{_MAX_TITLE_CLAUSE_WORDS} 词。\n"
        "3. 删掉次要结论,不要删限定词 —— 让结论成立的条件(某个子群、某个"
        "情景、某个时间窗)必须留在标题里。删限定词会让标题说出与本章结论"
        "相反的话,这比标题长更严重。\n"
        "4. 不要用分号或 while/whereas/而 再挂一句。\n\n"
        '返回格式:{"titles": [{"old": "原标题", "new": "改写后标题"}]}'
    )


def _apply_title_repairs(sections, repairs) -> int:
    """Splice repaired titles back in. Returns how many actually landed.

    A repair is refused unless it (a) matches a section, (b) keeps the type
    word, and (c) genuinely passes the rule now — otherwise a model that
    "repairs" a title into a different violation would be trusted blindly, and
    the original at least came from the outline call that had full context.
    """
    by_title = {}
    for s in sections:
        t = (getattr(s, "title", "") or "").strip()
        if t:
            by_title.setdefault(t, []).append(s)
    landed = 0
    for r in repairs or []:
        old = ((r or {}).get("old") or "").strip()
        new = ((r or {}).get("new") or "").strip()
        if not old or not new or old not in by_title:
            continue
        old_prefix = re.split(r"[—–:]", old, 1)[0].strip().lower()
        new_prefix = re.split(r"[—–:]", new, 1)[0].strip().lower()
        if old_prefix != new_prefix:
            continue                       # type word must survive: it navigates
        if _overlong_outline_titles([type("_S", (), {"title": new})]):
            continue                       # still violating — keep the original
        for s in by_title[old]:
            try:
                s.title = new
                landed += 1
            except Exception:
                pass
    return landed


def _build_config_hints(section_title: str,
                         scenario_mode: str,
                         economic_models: List[str],
                         analysis_focus: Optional[List[str]] = None,
                         audience: Optional[str] = None,
                         perspective: Optional[str] = None,
                         user_doc: Optional[str] = None) -> str:
    """Render a short addendum that customises the section prompt to
    the user's scenario configuration. Returns an empty string when the
    section doesn't intersect with any of the configured options.

    - "Scenario Analysis" sections get the path-count directive
    - "Methodology" / "Situation Assessment" sections get model refs
    - other sections may pick up methodology mentions if the user
      requested models, since methodology framing helps everywhere
    """
    out = []
    title_lower = (section_title or "").lower()

    # ── Calibration (methodology chapter only) ────────────────────────────
    # Stating this as rule #6 of ten in the shared section discipline did not
    # work: when the writer is on "Core Findings" the rule is irrelevant
    # noise, and by the time it writes Methodology the requirement is diluted
    # by nine competing rules. Observed: a full run with zero occurrences of
    # the word "Calibration". Inject it alone, only for the chapter that owns
    # it, so it has no competition.
    if "methodolog" in title_lower or "key metric" in title_lower:
        out.append(
            "[Calibration — 本章必须交付的独立小节]\n"
            "在本章内输出一个三级标题,标题逐字为 `### Calibration`。"
            "内容只能是下面两种之一,不得省略、不得改写成别的说法:\n"
            "  (a) 已校准 —— 一张 markdown 表,每行 [Model value | Observed value | "
            "Deviation % | Source URL];观测值必须来自 web_search,URL 要完整可点。\n"
            "  (b) 未校准 —— 逐字输出这一句(不得改写):\n"
            "      \"This report has not been externally calibrated: no model output has "
            "been checked against a realised observation. All figures are model-derived "
            "scenario estimates and should be read accordingly.\"\n"
            "选 (a) 还是 (b) 取决于你是否真的取到了可对照的观测值。"
            "拿不到就诚实选 (b) —— 编造对照行比承认未校准严重得多。"
            "⚠️ 本章若搜不到 `### Calibration` 这个标题,即为不合格。"
            "\n(共用规则第 6 条说的「只有一章负责」就是本章 —— 这里必须写全。)"
        )
    else:
        # The other side of the same coin, and it must be scoped rather than
        # live in the shared template: written there, the methodology chapter
        # read "do not restate the calibration statement" alongside its own
        # "you must output ### Calibration" and resolved the contradiction by
        # dropping the section entirely — a shipped report ended up with no
        # calibration disclosure at all, which is worse than six copies of it.
        out.append(
            "[本章不负责全报告共用的交代] 校准声明、模拟人口的来源/规模/抽样门槛,"
            "由方法论章统一交代,本章**不要**复述 —— 不要写 "
            "「This report has not been externally calibrated…」这段话,"
            "也不要重复「样本抽自 X 条记录、生成 N 个模拟个体」。"
            "本章需要谈及数据局限时,只写与**本章结论**直接相关的那一句。"
        )

    # ── First-mention plain language for the counterfactual baseline ──────
    # Every report here is baseline-relative, so the abstract opens with
    # "Against a counterfactual 2026 without matches…". Readers who are not
    # methodologists parse that as "the model thinks the event didn't happen"
    # — a real reader did. Keep the method, drop the jargon up front.
    if ("executive" in title_lower or "summary" in title_lower
            or "situation" in title_lower):
        out.append(
            "[反事实基线的首次表述 — 用白话]\n"
            "本章(以及摘要)首次提到反事实基线时,**不要**直接用 "
            "\"counterfactual\" 这个术语 —— 读者会误以为你在说事件没有发生。"
            "改用日常说法,例如 \"measured against what Vancouver's economy would "
            "have done in 2026 without the tournament\" / \"compared with what would "
            "have happened had the policy not been enacted\"。"
            "该术语只有在方法章正式定义之后才可以使用。\n"
            "此外,在执行摘要里用一句话点明这个做法的价值,例如:"
            "\"Most impact studies report gross activity; this one reports only what "
            "would not have happened anyway.\" —— 这解释了本报告的数字为何低于"
            "常见宣传口径,是可信度而非缺陷。"
        )

    if ("winner" in title_lower or "loser" in title_lower
            or "ecosystem" in title_lower or "core finding" in title_lower):
        out.append(
            "[P1-2 Ecosystem Winners & Losers Matrix — MANDATORY]\n"
            "Do NOT limit the analysis to internal departments of the focal "
            "organization (anti-echo-chamber rule). At least 25%-35% of the "
            "analytical substance here MUST examine the EXTERNAL ECOSYSTEM and "
            "market challengers outside the incumbent core (e.g., startups/SMEs "
            "arbitraging displaced talent or pricing gaps, indie/alternative "
            "entrants, affected workers/graduates, universities/training "
            "pipelines, third-party tool or infrastructure vendors).\n"
            "You MUST include a structured Markdown table titled "
            "`### Ecosystem Winners & Losers` with columns:\n"
            "| Actor / Ecosystem Segment | Tier (Incumbent / External Ecosystem) | "
            "Net Position (Winner / Loser / Adaptive) | Mechanism & 2nd-Order Gain/Loss | "
            "Magnitude / Range |\n"
            "Cover at least 2 incumbent segments AND at least 3 external ecosystem "
            "segments (naming who is arbitraging the gap, who is rising, and who is "
            "squeezed out, with grounded ranges from the locked ledger/fact sheet)."
        )

    is_scenario = "scenario" in title_lower
    if is_scenario or scenario_mode != Config.DEFAULT_SCENARIO_MODE:
        # Always communicate scenario_mode for Scenario Analysis. For
        # other sections, only mention it if it's non-default — avoids
        # the prompt getting noisy. Compared against the constant, not a
        # literal: hardcoding "dual" here meant that flipping the default
        # inverted this test, and every ordinary run would have started
        # carrying a scenario directive in chapters that do not need one.
        if scenario_mode == "single":
            out.append(
                "[Scenario configuration] The user requested SINGLE scenario "
                "narration. In the Scenario Analysis section produce ONE "
                "most-likely outcome path. Do not include Bull/Bear "
                "alternatives unless this section is specifically about risk."
            )
        elif scenario_mode == "triple":
            out.append(
                "[Scenario configuration] The user requested TRIPLE scenario "
                "narration. In the Scenario Analysis section produce three "
                "clearly-labelled outcome paths: Bull / Base / Bear, each "
                "with quantitative figures (GDP %, industry breakdowns, "
                "probability ranges)."
            )
        else:  # dual
            # No inner is_scenario guard: the outer condition already decides
            # who hears this. The guard was harmless while dual WAS the default
            # — it only ever suppressed a message the outer test had already
            # skipped — but with triple as the default it silently swallowed
            # the announcement for every non-scenario chapter of an explicitly
            # dual run, which is the one case that most needs telling.
            out.append(
                "[Scenario configuration] The user requested DUAL scenario "
                "narration. In the Scenario Analysis section produce exactly "
                "two clearly-labelled outcome paths — an optimistic case and "
                "a pessimistic case, each with supporting figures. Do NOT add "
                "a base/central case: the reader asked for two."
            )

    if economic_models:
        labels = ", ".join(
            _MODEL_LABELS.get(m, m.upper()) for m in economic_models
        )
        # Bias methodology-sections heavier, but also let other sections
        # cite the models when relevant.
        is_methodology = any(k in title_lower for k in (
            "methodology", "method", "approach", "model",
            "situation assessment", "core findings",
        ))
        # These are INTERPRETIVE LENSES the reader asked for, not engines this
        # pipeline runs. Nothing here computes an input-output table, solves a
        # CGE, or draws Monte Carlo samples — the run is an agent-based
        # simulation plus synthesis. The old wording ("explain which aspect of
        # the findings they underpin" / "you may attribute it to one of these
        # methodologies") asked for exactly the claim the pipeline cannot
        # support, and a shipped report duly wrote "each scenario is the central
        # tendency of 1,000 stochastic draws". That sentence is the only
        # falsifiable one in an otherwise careful report, and it undoes the
        # report's own honesty about not being calibrated.
        # Imperative, not prose. An earlier version explained the reasoning in
        # flowing sentences ("These are ANALYTICAL LENSES the reader asked the
        # analysis to be read through…") and the model reproduced the block as
        # content, label and all — the first prompt-label leak in 87 reports.
        # Instructions that read like paragraphs get copied like paragraphs.
        _LENS_RULES = (
            " Treat each as a lens, not an engine: this run executed none of "
            "them. Say what the lens makes visible; never say what it computed."
            " Do NOT write a draw or sample count. Do NOT write solver language."
            " Do NOT cite a table or matrix. Do NOT attribute a number to a "
            "methodology. Attribute every number to the simulation and the "
            "locked fact sheet."
        )
        if is_methodology:
            out.append(
                f"[Methodology configuration] Name the lenses the reader "
                f"selected and give 1 sentence each on what that lens brings "
                f"to reading these results: {labels}.{_LENS_RULES}"
            )
        else:
            out.append(
                f"[Methodology context] The reader selected these lenses: "
                f"{labels}. Mention one only where it genuinely frames a point "
                f"in this section, and do not over-cite.{_LENS_RULES}"
            )

    # Analysis focus: the emphasis dimensions the user selected on the
    # Scenario page. Every section gets a nudge to weight the chosen lenses;
    # the section most aligned with a focus gets the strongest directive.
    if analysis_focus:
        _FOCUS_GUIDANCE = {
            "economic":    "quantified economic impact — GDP, revenue, jobs, multipliers",
            "risk":        "risks, resilience, downside scenarios and mitigations",
            "strategy":    "strategic decisions, options, and recommended actions",
            "social":      "social and distributional effects across groups",
            "markets":     "market and capital-flow effects — prices, investment, liquidity",
            "stakeholders": "how key stakeholders behave and respond",
            "policy":      "policy and regulatory implications and levers",
        }
        lenses = [_FOCUS_GUIDANCE.get(f, f) for f in analysis_focus]
        lens_text = "; ".join(lenses)
        out.append(
            "[Analysis focus] The user asked the analysis to emphasise these "
            f"dimensions: {lens_text}. Weight this section toward them where "
            "relevant — surface findings, figures, and implications along these "
            "lenses first. Do not omit the section's core purpose, but let these "
            "priorities shape what you lead with and how much depth you give."
        )

    # Audience: who the report is FOR (the studio's "Who's asking?" answer).
    # Every section gets a light framing nudge; the recommendations/strategy
    # sections get the strongest directive since that's where the reader
    # actually acts on the analysis. The simulation itself is untouched —
    # same facts, narrated for a different decision-maker.
    if audience in ("individual", "organization"):
        is_recommendation = any(k in title_lower for k in (
            "recommendation", "strateg", "action", "implication",
            "decision", "outlook", "executive summary",
        ))
        if audience == "individual":
            if is_recommendation:
                out.append(
                    "[Audience] The reader is an INDIVIDUAL (an investor, "
                    "professional, or someone personally affected) — not an "
                    "institution. Frame this section's recommendations as "
                    "personal decisions: exposure and opportunities, what to "
                    "watch, timing, and concrete practical actions one person "
                    "can take. Do NOT advise as if the reader controls policy, "
                    "regulation, or corporate strategy — translate those forces "
                    "into what they mean FOR the reader instead."
                )
            else:
                out.append(
                    "[Audience] The reader is an individual (investor / "
                    "professional / affected person). Where implications are "
                    "drawn, favour personal relevance — costs, opportunities, "
                    "risks as they land on one person — over institutional "
                    "process detail."
                )
        else:
            if is_recommendation:
                out.append(
                    "[Audience] The reader is an ORGANIZATION (policymaker, "
                    "corporate strategy, or institutional team). Frame this "
                    "section's recommendations as institutional decisions: "
                    "strategic options with trade-offs, resource allocation, "
                    "policy or operational levers, risk governance, and "
                    "second-order effects on the organization's stakeholders. "
                    "Avoid retail-investor style personal-finance advice."
                )
            else:
                out.append(
                    "[Audience] The reader is an organization (policymaker / "
                    "corporate team). Where implications are drawn, favour "
                    "institutional relevance — market structure, competitive "
                    "position, regulatory exposure — over personal-finance "
                    "framing."
                )

    # The SPECIFIC seat the reader occupies (studio Step 3), e.g. "Ministry of
    # Finance — controls budget allocation" or "An individual affiliated with
    # the Central Bank". Narrower than `audience` above, so it goes last and
    # wins on specifics. Two rules matter here:
    #   1. Write for what THAT seat controls and is accountable for — the
    #      levers it actually holds, the constraints it actually faces.
    #   2. Keep the professional register regardless of the seat. An outside
    #      or personal perspective still gets rigorous analysis, not casual
    #      advice — only the vantage point changes, never the standard.
    # The facts never change: same simulation, same numbers, framed for a
    # different reader.
    if perspective:
        seat = str(perspective).strip()[:300]
        out.append(
            f"[Perspective] This report is written for a specific reader: "
            f"{seat}. Frame the analysis from that vantage point — lead with "
            "what this reader controls, is accountable for, or is exposed to, "
            "and treat the other actors as part of the environment they must "
            "navigate. Keep the analytical register professional and evidence-"
            "led whatever the seat: an outside or personal perspective still "
            "gets the same rigor, precision, and hedging discipline as an "
            "institutional one — only the vantage point changes. Never soften "
            "into casual or promotional language, and never restate the "
            "reader's own identity back at them as if it were a finding. The "
            "underlying facts, figures, and scenario ranges are fixed — only "
            "the framing adapts."
        )

    # Baseline anchor (B): the user attached a document with real figures.
    # Ground the report in those numbers and, crucially, CONTRAST them with
    # the model's projected values — so a mismatch reads as an insight
    # ("+54% over baseline"), not an unexplained discrepancy.
    if user_doc:
        # Situation Assessment / Executive Summary / Core Findings benefit
        # most from an explicit baseline; every section may reference it.
        wants_baseline = any(k in title_lower for k in (
            "situation", "executive", "summary", "core findings",
            "baseline", "assessment",
        ))
        anchor = (
            "[User baseline data] The user attached a source document. "
            "Its extracted content is below. Treat the user's own figures "
            "as the BASELINE and cite them explicitly (e.g. 'the client "
            "reports 2024 revenue of X'). Where a model-projected value "
            "differs from the user's figure, present the delta as a finding "
            "(baseline → projected, with the % change), NOT as a correction. "
            "Never silently overwrite the user's numbers with model outputs. "
            "If the document lacks a figure a section needs, say so rather "
            "than inventing one.\n\n"
            f"--- USER DOCUMENT (verbatim excerpt) ---\n{user_doc}\n--- END ---"
        )
        # Front-load it for baseline-heavy sections; still available (softer)
        # elsewhere so the whole report stays consistent with the user's data.
        if wants_baseline:
            out.insert(0, anchor)
        else:
            out.append(anchor)

    return "\n\n".join(out)


# Appended to every Chinese mid-loop control message. The strict language
# directive is applied to the SYSTEM prompt (3 places) but the loop injects 15
# Chinese user turns — per-round reminders, tool-format corrections, the
# web_search rejection, the figure rejection — and a model answers in the
# language of the most recent user message, not the system prompt. Observed in
# a shipped report: English chapter titles with a Chinese body, in exactly the
# chapter that had triggered a retry.
ZH_CONTROL_EN_TAIL = (
    "\n\n[LANGUAGE] This control message is in Chinese for internal "
    "precision. The report itself is ENGLISH ONLY — write the section in "
    "English regardless of the language of this instruction."
)


def _strict_language_directive() -> str:
    """Return a strong "use this language only" instruction for report
    generation. Stronger than utils.locale.get_language_instruction
    which is just "Please respond in English." — that wasn't enough to
    stop the LLM from producing bilingual quotes (`"中文" ("English")`)
    because:
      1. Agent profiles + simulation posts are generated in Chinese
      2. ReportAgent receives those as tool results
      3. The mild directive lets the LLM keep the Chinese original as
         a "source quote" while translating alongside
    For en locale we ban Chinese entirely; for zh locale we keep the
    standard "请使用中文回答。"
    """
    # PRODUCT DECISION (2026-07): the product output language is ENGLISH,
    # unconditionally. The old locale switch defaulted to zh whenever there
    # was no request context — which is ALWAYS for workflow-driven report
    # generation (background thread) — so English scenarios got a
    # 请使用中文回答 directive and shipped mixed-language reports (observed:
    # five English sections + one obedient Chinese one).
    return (
        "CRITICAL LANGUAGE REQUIREMENT — The entire report MUST be "
        "written in English ONLY. This applies to body text, "
        "headings, tables, bullet points, AND quotations.\n\n"
        "When you cite a source (agent post, interview, evidence "
        "snippet) that was originally in Chinese, you MUST translate "
        "it into English and present ONLY the English translation. "
        "Do NOT include the original Chinese characters even as a "
        "parenthetical reference. Do not produce hybrid quotes like "
        "`\"中文\" (\"English\")` — pick the English version only.\n\n"
        "The reader does not understand Chinese. Any Chinese "
        "characters in the output count as a defect."
    )


def _current_date_directive() -> str:
    """Tell the model what "today" is so its temporal framing is consistent.

    Without this, the LLM anchors on whatever years dominate its training /
    web-search snippets (often the prior year), so reports drift to a stale
    "now" — e.g. citing last year's figures as the present. Pinning the
    current date keeps past/present/future framing correct: anything before
    today is historical, the current year is the present, later years are
    projections.

    ENGLISH-ONLY, like _strict_language_directive: this string is injected
    immediately BEFORE the language directive in the section system prompt, so
    a Chinese version was the last thing the model read before being told to
    write English. The old `locale.startswith('en')` switch fell back to zh
    whenever get_locale() had no request context (always, for background
    report threads) — harmless with an English-native model, but DeepSeek
    follows the prompt's language and shipped Chinese chapter bodies under
    English headings.
    """
    now = datetime.now()
    return (
        f"CURRENT DATE: today is {now.strftime('%B %d, %Y')} "
        f"(year {now.year}). Frame all temporal references from this "
        f"vantage point: treat dates before today as historical "
        f"context, the current year as the present, and later years as "
        f"forward-looking projections. Do not present prior-year data as "
        f"if it were the present, and do not write as though an earlier "
        f"year is 'now'."
    )


# ── English-only output guard ─────────────────────────────────────────
# The product rule is "the report is English, unconditionally"
# (_strict_language_directive). But prompt directives are probabilistic, and
# much of this pipeline's control scaffolding is still Chinese — a model
# answers in the language it was last addressed in, so a Chinese-native model
# (DeepSeek) ships English headings over Chinese bodies. Everything below makes
# the rule deterministic instead: measure the finished chapter, and if it still
# carries Chinese prose, translate it before it reaches the report.

_CJK_RE = re.compile(r'[぀-ヿ一-鿿]')

# A contiguous stretch of CJK, so the fragment repair can target one clause per
# leak rather than re-translating the chapter around it.
_CJK_RUN_RE = re.compile(r'[぀-ヿ一-鿿]+')

# Machine-read blocks the translator must never touch. Their JSON is decoded
# downstream (data_adapter._exhibit_to_sentinel) and a reflowed brace or a
# renamed key silently drops the figure from the report.
_PROTECTED_BLOCK_RE = re.compile(
    r'\[\[exhibit\]\]\s*\{.*?\}\s*\[\[/exhibit\]\]|\[\[chart:[a-z_]+\]\]',
    flags=re.DOTALL | re.IGNORECASE,
)
_EXHIBIT_JSON_RE = re.compile(
    r'\[\[exhibit\]\]\s*(\{.*\})\s*\[\[/exhibit\]\]',
    flags=re.DOTALL | re.IGNORECASE,
)
_PROTECT_TOKEN = "§§§LOKA_KEEP_{}§§§"

# Every exhibit block, one per match — the per-block form of _EXHIBIT_JSON_RE,
# whose greedy `.*` deliberately spans a whole run of blocks.
_EXHIBIT_BLOCK_RE = re.compile(
    r'\[\[exhibit\]\]\s*(\{.*?\})\s*\[\[/exhibit\]\]',
    flags=re.DOTALL | re.IGNORECASE,
)

# A waterfall's closing bar is by definition the sum of the bars before it, so
# the figure is machine-checkable without asking a model anything. A shipped
# Executive Summary printed 100 − 6.5 − 5 = 82.5 (it is 88.5) as its flagship
# chart, and walked the reader through the same arithmetic in prose — the total
# had been bent to land inside a "80–85%" range asserted elsewhere. The
# consistency audit missed it because that audit compares report numbers with
# the fact sheet and never checks the report against itself.
_WATERFALL_ABS_TOL = 0.5      # absolute slack for rounded step labels
_WATERFALL_REL_TOL = 0.02     # …or 2% of the implied total, whichever is larger


def _step_value(step: dict):
    """A waterfall step's number: `delta` when present, else `value`."""
    for key in ("delta", "value"):
        n = step.get(key)
        if isinstance(n, (int, float)) and not isinstance(n, bool):
            return float(n)
    return None


# A shape word in an exhibit title is a claim about that exhibit's own series,
# so the two can be checked against each other with no prose parsing at all. A
# shipped report titled a chart "LFPR response is U-shaped, peaking at 60–64"
# over series 55–59 / 60–64 / 65–69 whose middle band was the HIGHEST — that is
# an inverted U, and the same sentence says so ("peaking") without noticing.
_SHAPE_CLAIMS = {
    "u-shaped": "trough", "u-shape": "trough", "u shaped": "trough",
    "inverted u": "peak", "inverted-u": "peak", "hump-shaped": "peak",
    "hump shaped": "peak", "inverse u": "peak",
}
_SHAPE_WORD_RE = re.compile(
    r"\b(u-shaped|u-shape|u shaped|inverted[- ]u|inverse u|hump[- ]shaped)\b",
    re.I)


def _series_midpoints(series: list) -> Optional[List[float]]:
    """One comparable number per category, or None when the spec isn't ordered.

    `comparison` / `dumbbell` carry lo+hi per category — the midpoint is the
    only defensible single value. Anything else (multi-series scenario_range,
    timeseries) has no single ordering to test a shape against.
    """
    mids: List[float] = []
    for s in series:
        if not isinstance(s, dict):
            return None
        lo, hi = s.get("lo"), s.get("hi")
        if not isinstance(lo, (int, float)) or not isinstance(hi, (int, float)):
            return None
        if isinstance(lo, bool) or isinstance(hi, bool):
            return None
        mids.append((float(lo) + float(hi)) / 2.0)
    return mids if len(mids) >= 3 else None


def _intervals_overlap(series: list) -> bool:
    """True when neighbouring bands overlap, so no shape is really resolved."""
    for a, b in zip(series, series[1:]):
        if min(a.get("hi", 0), b.get("hi", 0)) > max(a.get("lo", 0), b.get("lo", 0)):
            return True
    return False


# ── Cross-currency calibration guard ──────────────────────────────────
# A calibration row pairs a model value with an observed one and states the
# deviation. When the two are denominated in DIFFERENT currencies but carry
# the SAME number, no conversion happened — and a deviation of ~0% on that
# pair is not a calibration, it is an FX error wearing a reassuring label.
#
# Shipped example (proj_a19a9b1c1e4f, an Abu Dhabi hospital):
#   | DRG base rate AED 10,000/case | Medicare IPPS base rate USD 10,000/case
#     (FY2024) | 0% (proxy, currency-adjusted) | https://cms.gov/... |
# AED 10,000 is about USD 2,723. The entire report's monetary baseline was a
# US dollar figure relabelled as dirhams, and every AED number downstream
# (payment 30,000, cost 72,000, CM −42,000) was built on it.
#
# This is decidable without a model, which is the whole point: the geography
# plumbing and the fact-sheet rules are probabilistic, this is not.
_ISO_CCY = (
    "USD", "EUR", "GBP", "JPY", "CNY", "RMB", "HKD", "SGD", "AED", "SAR",
    "QAR", "KWD", "BHD", "OMR", "INR", "IDR", "MYR", "THB", "PHP", "VND",
    "KRW", "TWD", "AUD", "NZD", "CAD", "CHF", "SEK", "NOK", "DKK", "PLN",
    "TRY", "RUB", "BRL", "MXN", "ZAR", "ILS", "EGP", "NGN", "KES",
)
# "AED 10,000" / "AED10,000/case" — code then amount, the shape a calibration
# row uses. A bare symbol ($, €) is deliberately NOT matched: "$" alone is
# ambiguous across USD/SGD/HKD/AUD and would manufacture false pairs.
_CCY_AMOUNT_RE = re.compile(
    r"\b(" + "|".join(_ISO_CCY) + r")\s*([\d][\d,]*(?:\.\d+)?)", re.I)
# A deviation cell: "0%", "−9%", "0.0 %", "+2%". Captured to test the size.
_DEVIATION_RE = re.compile(r"[-−+]?\d+(?:\.\d+)?\s*%")
# Two amounts this close in different currencies mean no conversion was done.
# Deliberately tight: real near-parity pairs (USD/CHF ~0.88, EUR/USD ~1.08)
# convert to a 8-14% gap and must not trip this.
_NO_CONVERSION_TOL = 0.03
# A deviation at or under this is the "these agree" claim being challenged.
_SMALL_DEVIATION = 5.0


# An exchange rate is the one quantity that MUST name two currencies, and
# calibrating it against itself is legitimately a 0% deviation. A shipped
# Egyptian report was flagged for
#   | EGP/USD 50.83 (end-2024) | EGP 50.83/USD (end-2024) | 0% | ... |
# where the model value and the observation are the same rate written with the
# slash in different places. The row is correct; the gate was not, and every
# rejection it caused cost the section a retry it could never satisfy.
_FX_RATE_RE = re.compile(
    r"\b([A-Z]{3})\s*(?:/|per\b|\s+to\s+)\s*([A-Z]{3})\b"
    r"|\b([A-Z]{3})\s*[\d,.]+\s*/\s*([A-Z]{3})\b")


def _fx_rate_pairs(line: str) -> set:
    """Currency pairs the row states as a rate, e.g. {('EGP','USD')}."""
    out = set()
    for m in _FX_RATE_RE.finditer(line or ""):
        a, b = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        if a and b and a != b:
            out.add(frozenset((a.upper(), b.upper())))
    return out


def _cross_currency_calibration_errors(text: str) -> List[str]:
    """Table rows claiming near-zero deviation between unconverted currencies."""
    errors: List[str] = []
    for line in (text or "").split("\n"):
        if not line.lstrip().startswith("|"):
            continue
        fx_pairs = _fx_rate_pairs(line)
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3 or set("".join(cells)) <= set("-: "):
            continue                      # separator row, or too few columns
        pairs = []
        for code, amount in _CCY_AMOUNT_RE.findall(line):
            try:
                pairs.append((code.upper(), float(amount.replace(",", ""))))
            except ValueError:
                continue
        if len({c for c, _ in pairs}) < 2:
            continue
        devs = [abs(float(d.replace("−", "-").rstrip(" %")))
                for d in _DEVIATION_RE.findall(line)]
        if not devs or min(devs) > _SMALL_DEVIATION:
            continue
        for i, (c1, v1) in enumerate(pairs):
            for c2, v2 in pairs[i + 1:]:
                if c1 == c2 or max(v1, v2) == 0:
                    continue
                if frozenset((c1, c2)) in fx_pairs:
                    continue          # the row IS the rate between these two
                if abs(v1 - v2) / max(abs(v1), abs(v2)) <= _NO_CONVERSION_TOL:
                    errors.append(
                        f"表格行把 {c1} {v1:,.0f} 与 {c2} {v2:,.0f} 当作同一个量"
                        f"（偏差写成 {min(devs):g}%）—— 两者币种不同、数字却几乎"
                        f"相同，说明根本没做汇率换算。跨币种不能声称零偏差"
                    )
                    break
            if errors and errors[-1].startswith("表格行把"):
                break
    return errors


# ── Section length budget ─────────────────────────────────────────────
# Measured over the 25 most recent shipped runs: median 71,686 chars /
# ~9,800 English words / 7 sections. proj_a19a9b1c1e4f (the run this budget
# was calibrated on) shipped 10,410 words across 6 sections — 42 minutes of
# reading at 250 wpm, for a report whose declared reader is "CFO / finance
# leadership".
#
# The cause was structural, not stylistic: the section checklist is ALL
# floors ("至少 1 个 exhibit", "至少 1 个表格", "至少 2 处引用", "至少 2 类
# 视觉元素") and carries no ceiling anywhere. The only upper bounds in the
# whole prompt are on title length, axis labels and bold count — all local
# formatting, none of which binds篇幅.
#
# Budget below is the NARRATIVE layer only (appendix excluded, per product
# decision 2026-09): 4,500–5,500 words for a 6-section report. Per-section
# caps are the hard stop the gate enforces, ~20% above the drafting target
# so a good chapter is not rewritten for being slightly generous.
#
# RECALIBRATED 2026-09 after five verification runs. Sections land close to
# whatever cap they are given — measured against the previous caps: Situation
# −9%, Core Findings −3%, Implications +1%, Scenario +6%, Methodology +15%,
# Executive Summary +27%. So the way to a shorter report is a lower cap, not
# more pressure on a written chapter (post-hoc condensing was tried four ways
# and removed — see the note above _SUMMARY_TITLE_RE).
#
# Caps now sum to 5,150 over six sections; at the measured overshoot that lands
# around 5,400, inside the 4,500-5,500 target.
_SECTION_WORD_CAP_DEFAULT = 900
# The executive summary is the worst offender relative to its job: 1,357
# words in the calibration run, 4–5 screens. It exists to be the one section
# a decision-maker can read alone, which means one screen.
# The executive summary overshoots its cap harder than any other chapter
# (+27% at 550) and is also the one where length hurts most — it exists to be
# the section a decision-maker can read alone, which means one screen. Tightened
# to 450 so the overshoot lands near 550.
_SECTION_WORD_CAP_SUMMARY = 450
# Scenario analysis legitimately carries the most structure (bull/base/bear
# x several dimensions) — 2,343 words and 35 table rows in the calibration
# run, the single largest chapter. It gets the most room, not a free pass.
_SECTION_WORD_CAP_SCENARIO = 1000
# Methodology is the credibility spine: it carries the calibration table, the
# provenance statement and the metric definitions, and the outline prompt
# forbids omitting it. It is NOT squeezed with the rest — cutting here trades
# the thing that makes the numbers believable for a shorter document, which is
# the one trade this budget must never make.
_SECTION_WORD_CAP_METHODOLOGY = 1000
_METHODOLOGY_TITLE_RE = re.compile(r"methodolog|key metric construction", re.I)

# NOTE: a condense/salvage prompt used to live here, together with a
# `_protect_for_condense()` helper that masked figures, tables and quotes
# so the model only saw prose. Both are gone. Four designs across four
# verification runs removed 0-5% of the words, and the last run condensed
# 1129->1129, 1156->1156 and 682->682 — three no-ops out of three. This
# model does not delete text it has already written. The word budget is
# enforced where it demonstrably works instead: in the section prompt, in
# the rewrite-style length rejection in the ReACT loop, and in
# _react_force_final_msg(). Do not reintroduce a post-hoc condense without
# new evidence that a model will actually cut.

_SUMMARY_TITLE_RE = re.compile(r"executive\s+summary", re.I)
_SCENARIO_TITLE_RE = re.compile(r"scenario\s+analysis", re.I)


def _section_word_cap(section_title: str, section_index: int = 0) -> int:
    """Word ceiling for this chapter. Title-driven, with index 0 as the
    fallback for the executive summary because the outline prompt pins it to
    the first slot but does not guarantee the exact English wording."""
    title = section_title or ""
    if _SUMMARY_TITLE_RE.search(title) or section_index == 0:
        return _SECTION_WORD_CAP_SUMMARY
    if _METHODOLOGY_TITLE_RE.search(title):
        return _SECTION_WORD_CAP_METHODOLOGY
    if _SCENARIO_TITLE_RE.search(title):
        return _SECTION_WORD_CAP_SCENARIO
    return _SECTION_WORD_CAP_DEFAULT


# Figures a heading claims, and the same form used to look for them in the
# chapter beneath it. Commas are stripped first so "1,200" in a title matches
# "1200" in a table cell.
_HEADING_NUM_RE = re.compile(r"\d+(?:\.\d+)?")


_PROSE_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'’-]*")


def _prose_word_count(text: str) -> int:
    """Words a human actually reads.

    Exhibit blocks are excluded: they are machine-read figure definitions
    that render as a chart, so their JSON is not reading load. Tables ARE
    counted — a 35-row table is very much something the reader wades through,
    and excluding them would let the budget be satisfied by moving prose into
    table cells.
    """
    return len(_PROSE_WORD_RE.findall(_PROTECTED_BLOCK_RE.sub(" ", text or "")))


# ── Exhibit axis vs its own caption ───────────────────────────────────
#
# An exhibit's `unit` is what the axis means; its `title` and `delta` are free
# text the model writes beside it, and nothing has ever compared the two. A
# shipped chart plotted AED 30,000 / 33,000 / 65,000 on an axis labelled
# "AED per case" and captioned it "Behavioral trigger points diverge by 8-20
# pp across the system", delta "Spread: 8-20 pp". The gap between AED 34,000
# and AED 65,000 is not eight to twenty percentage points of anything.
#
# Narrow on purpose: a caption may legitimately mention a percentage while the
# axis is money ("Revenue falls 12% under Bear"). Only a claim about the
# DISTANCE BETWEEN the plotted series is checked, because that distance is in
# the axis's own unit and cannot be a percentage point.
_AXIS_GAP_CLAIM_RE = re.compile(
    r"(?:diverge|spread|gap|differ|apart|range)\w*[^.\n]{0,40}?"
    r"\d[\d.,–\-]*\s*(?:pp\b|percentage[- ]points?)", re.I)
_CURRENCY_UNIT_RE = re.compile(
    r"^(?:AED|USD|EUR|GBP|JPY|CNY|RMB|HKD|SGD|SAR|QAR|KWD|BHD|OMR|INR|IDR|"
    r"MYR|THB|PHP|VND|KRW|TWD|AUD|NZD|CAD|CHF|SEK|NOK|DKK|BRL|MXN|ZAR|TRY|"
    r"NGN|EGP|PLN|RUB)\b", re.I)


def _exhibit_axis_claim_errors(text: str) -> List[str]:
    """Captions that describe a money axis's spread in percentage points."""
    errors: List[str] = []
    for raw in _EXHIBIT_BLOCK_RE.findall(text or ""):
        try:
            spec = json.loads(raw)
        except (ValueError, TypeError):
            continue
        if not isinstance(spec, dict):
            continue
        unit = str(spec.get("unit") or "").strip()
        if not _CURRENCY_UNIT_RE.match(unit):
            continue
        for field in ("title", "delta"):
            claim = str(spec.get(field) or "")
            m = _AXIS_GAP_CLAIM_RE.search(claim)
            if m:
                errors.append(
                    f"图表《{str(spec.get('title') or '')[:50]}》的 unit 是 "
                    f"「{unit}」，但 {field} 把各条之间的差距说成百分点："
                    f"「{m.group(0).strip()}」。同一根轴上的差额只能用该轴的"
                    f"单位表述 —— 要么把差距改写成 {unit}，要么这几条本来就"
                    f"不是同一个量、不该画在一张图里"
                )
                break
    return errors


_SNAKE_TOKEN_RE = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")


def _fact_sheet_key_leaks(text: str, fact_sheet) -> List[str]:
    """Fact-sheet metric KEYS quoted in prose instead of their labels.

    Once the sheet carried `derived_from` formulas written in keys, chapters
    began citing the keys themselves: a Chilean report told its reader the net
    position was "CLP 1,383.8 billion (fact sheet,
    annual_fiscal_revenue_lithium_clp and regional_compensation_transfers_clp)"
    — five variable names in the body, eight "(fact sheet, …)" citations. The
    key is an identifier for the machine; the reader gets the label.

    Joined on an EXACT match against the sheet's own keys, so an ordinary
    snake_case source tag like `un_wpp_2024` is not a hit. Exhibit blocks,
    tables and inline code are skipped — keys belong in the JSON.
    """
    if not isinstance(fact_sheet, dict):
        return []
    keys = {str(m.get("key")) for m in (fact_sheet.get("metrics") or [])
            if isinstance(m, dict) and m.get("key")}
    if not keys:
        return []
    body = _PROTECTED_BLOCK_RE.sub(" ", text or "")
    body = re.sub(r"`[^`\n]*`", " ", body)
    body = "\n".join(l for l in body.split("\n") if not l.lstrip().startswith("|"))
    leaked = sorted({t for t in _SNAKE_TOKEN_RE.findall(body) if t in keys})
    if not leaked:
        return []
    return [
        f"正文里直接引用了事实表的 key：{', '.join(leaked[:5])}"
        f"{'…' if len(leaked) > 5 else ''}。这些是给机器用的标识符，读者要看的是"
        f"它们的 label（表里那一栏的英文名称）。把 key 换成 label，去掉"
        f"「(fact sheet, …)」这种引用格式。"
    ]


def _bold_markup_errors(text: str) -> List[str]:
    """Paragraphs whose `**` markers do not pair up.

    An odd count means a bold run with nowhere to close, or a stray `**`
    standing alone — either way the renderer prints asterisks to the reader.
    A Chilean Executive Summary opened with a bare `**Executive Summary**`
    line and then carried "…CLP 2,700–4,000 billion** — and it is
    price-elastic…" in its first paragraph. Measured over 951 shipped
    chapters: 74 (7.8%) contain at least one such paragraph. Table rows are
    left to _table_markup_errors, which knows about cells.
    """
    errors: List[str] = []
    body = _PROTECTED_BLOCK_RE.sub(" ", text or "")
    for para in re.split(r"\n\s*\n", body):
        p = para.strip()
        if not p or p.startswith("|") or p.startswith("#"):
            continue
        if p.count("**") % 2 == 0:
            continue
        errors.append(
            f"这一段的加粗标记没有配对（`**` 出现奇数次）：「{p[:80]}…」。"
            f"渲染器会把多出来的星号原样打印给读者。要么补上闭合的 `**`，"
            f"要么删掉多余的那个。")
    return errors


def _table_markup_errors(text: str) -> List[str]:
    """Bold markers that open in one table cell and close in another.

    Markdown emphasis cannot span a `|`, so the renderer gives up and prints
    the asterisks. It reached a client-facing PDF looking like this:

        **Balance-billing
        trigger AED 55,000 Modeled
        threshold**

    from a source row that opened `**` in cell 1 and closed it in cell 3:

        | **Balance-billing trigger | AED 55,000 | Modeled threshold** | … |

    Decidable with no model and no ambiguity: count `**` per cell, an odd
    count is a marker with nowhere to close. Measured over 137 shipped
    reports it fires on 2, both genuinely broken.
    """
    errors: List[str] = []
    for line in (text or "").split("\n"):
        row = line.strip()
        if not row.startswith("|"):
            continue
        if set(row) <= set("|-: "):          # separator row
            continue
        cells = row.strip("|").split("|")
        if not any(c.count("**") % 2 for c in cells):
            continue
        errors.append(
            f"表格行的加粗标记跨了单元格：`{row[:90]}`。markdown 的 `**` "
            f"不能跨越 `|`，渲染器会放弃、把星号原样打印给读者（已在交付的 "
            f"PDF 里发生过）。要加粗就在**同一个单元格内**开合，或者整行都"
            f"不用加粗。"
        )
        if len(errors) >= 3:                 # one example per kind is enough
            break
    return errors


def _shape_claim_errors(text: str) -> List[str]:
    """Exhibit titles whose shape word contradicts — or over-claims — their data.

    Two findings, both from one shipped report and both worth blocking:

    1. The word is simply wrong: "U-shaped" over a series whose middle category
       is the highest. Measured over 512 sections, shape words appear in only 6,
       and both exhibits carrying one had an interior MAXIMUM.
    2. The word is unresolvable: three overlapping intervals from a 39-person
       sample do not establish any shape. Correcting "U" to "inverted U" would
       just swap one over-claim for another, so an overlapping series may not
       carry a shape word at all.
    """
    errors: List[str] = []
    for m in _EXHIBIT_BLOCK_RE.finditer(text or ""):
        try:
            spec = json.loads(m.group(1))
        except (ValueError, TypeError):
            continue
        if not isinstance(spec, dict):
            continue
        title = str(spec.get("title") or "")
        word = _SHAPE_WORD_RE.search(title)
        if not word:
            continue
        series = [s for s in (spec.get("series") or []) if isinstance(s, dict)]
        mids = _series_midpoints(series)
        if not mids:
            continue

        labels = [str(s.get("label") or "?") for s in series]
        claimed = _SHAPE_CLAIMS.get(word.group(0).lower().replace("-", " "), "")
        hi_i, lo_i = mids.index(max(mids)), mids.index(min(mids))
        interior_peak = 0 < hi_i < len(mids) - 1
        interior_trough = 0 < lo_i < len(mids) - 1

        if _intervals_overlap(series):
            bands = "、".join(
                "{} [{},{}]".format(lab, s.get("lo"), s.get("hi"))
                for lab, s in zip(labels, series)
            )
            errors.append(
                f"《{title}》: 「{word.group(0)}」是这组数据无法确立的形状 —— "
                f"相邻区间互相重叠（{bands}），任何形状断言都超出了数据能支撑的范围"
            )
        elif claimed == "trough" and not interior_trough:
            errors.append(
                f"《{title}》: 标题说「{word.group(0)}」（中间最低），"
                f"但数据的中点是 {[round(v, 2) for v in mids]}，"
                f"最高的是「{labels[hi_i]}」—— 中间最高是倒 U，不是 U"
            )
        elif claimed == "peak" and not interior_peak:
            errors.append(
                f"《{title}》: 标题说「{word.group(0)}」（中间最高），"
                f"但数据的中点是 {[round(v, 2) for v in mids]}，"
                f"最低的是「{labels[lo_i]}」"
            )
    return errors


# Execution detail this pipeline cannot have produced. It runs an agent-based
# simulation and synthesises the result — there is no sampler, no solver, no
# input-output table. A draw count is the tell that appeared in a shipped
# report ("the central tendency of 1,000 stochastic draws"), and it is the one
# fabrication shape specific enough to catch without a phrase hunt.
_FABRICATED_RUN_DETAIL_RE = re.compile(
    r"\b\d[\d,]*\s+(?:stochastic\s+|random\s+|simulation\s+)?draws?\b"
    r"|\b(?:monte[- ]carlo|bootstrap)\s+(?:run|iteration|replication)s?\s*[:=]?\s*\d"
    r"|\bsolves?\s+for\s+equilibrium\b",
    re.I)


# Verbs that attach a population to an origin, and the origins that mean
# "a statistics office produced this". Narrow on purpose: the failure is one
# specific inversion, not vague sourcing language.
_SOURCE_CLAIM_RE = re.compile(
    r"(?i)\b(?:drawn|sampled|taken|derived|constructed|built)\s+from\s+"
    r"(?!(?:a\s+)?(?:model[- ]estimated|estimated|synthetic|assumed|"
    r"llm[- ]estimated)\b)"
    r"[^.;]{0,80}?"
    r"\b(statistical\s+microdata|microdata|census(?:\s+data)?|"
    r"official\s+statistics|statistical\s+sources?|PUMS|ACS|"
    r"UN\s+population\s+data|population\s+register)\b")


_NO_SOURCE_BASIS_RE = re.compile(r"(?i)\*\*Basis\*\*:\s*NO statistical source")


def _unsourced_population_claims(text: str,
                                 population_md: Optional[str]) -> List[str]:
    """A claim of statistical sourcing when the run had none.

    The worst class of defect this pipeline can ship, because it manufactures
    credibility rather than merely overstating: a reader who is told the public
    came from microdata weighs every subgroup number accordingly.

    The prompt already opens with `**Basis**: NO statistical source —
    demographics were estimated by a model`, and the model still wrote "drawn
    from statistical microdata" in 2 of 3 shipped runs, inverting the single
    most important line in the block. An instruction that explicit failing that
    often is not going to be fixed by a firmer instruction, so it becomes a
    gate.

    The unanchored test reads the SAME text the model was given, rather than a
    provenance dict carried alongside it. The two cannot then disagree: if the
    prompt says there is no source, the gate holds the chapter to that, and no
    plumbing exists to drift out of sync.

    An anchored run describing its real source is untouched. Prose that names
    the estimate honestly ("drawn from a model-estimated composition, no
    statistical source") is excluded by the negative lookahead rather than by
    listing acceptable phrasings.
    """
    if not text or not population_md:
        return []
    if not _NO_SOURCE_BASIS_RE.search(population_md):
        return []                      # anchored (or unknown) — not this gate
    hit = _SOURCE_CLAIM_RE.search(text)
    if not hit:
        return []
    return [
        f"「{hit.group(0).strip()}」—— 本次运行 **没有任何统计数据源**，"
        f"人口特征全部由模型估计（prompt 第一行写的就是 "
        f"'NO statistical source'）。声称来自微观数据/普查/官方统计"
        f"是凭空制造可信度"
    ]


def _fabricated_method_claims(text: str, economic_models: List[str]) -> List[str]:
    """Claims about methods this run did not execute.

    Two shapes only, both decidable:
      * a draw/iteration count or solver language — no run has these;
      * a named methodology when the reader selected none, i.e. invented whole.
    Everything softer is left to the prompt: this is a truthfulness problem, and
    a regex cannot enumerate the ways a model can imply it computed something.
    """
    found: List[str] = []
    hit = _FABRICATED_RUN_DETAIL_RE.search(text or "")
    if hit:
        found.append(
            f"「{hit.group(0).strip()}」—— 本次运行没有采样器/求解器，"
            f"任何抽样次数或求解语言都是虚构的执行细节"
        )
    if not economic_models:
        for name in ("Computable General Equilibrium", "CGE", "Monte Carlo",
                     "Input-Output", "DSGE", "Vector Autoregression"):
            if re.search(rf"\b{re.escape(name)}\b", text or "", re.I):
                found.append(
                    f"「{name}」—— 读者没有勾选任何分析视角，本章不应出现方法学名称"
                )
                break
    return found


# A [SIM] blockquote's attribution, split into prefix / speaker / colon / quote.
_SIM_ATTRIBUTION_RE = re.compile(
    r'^(>\s*\[SIM\]\s*)(.{2,160}?)(\s*[:：]\s*)(["“].*)$')
# Already says the speaker is simulated, in any of the spellings seen in the
# corpus ("(interviewed in simulation)", "(simulation interview)", "in the
# simulation", "（采访自模拟）").
_SIM_MARKED_RE = re.compile(
    r'\bsimulat(?:ed|ion)\b|\binterviewed in\b|模拟', re.I)
# Attributions often end on the reporting verb ("The EDB Director stated"), and
# the marker reads better before it than after.
_REPORTING_VERB_RE = re.compile(
    r'\s+(stated|noted|observed|said|explained|argued|countered|concluded'
    r'|added|warned|flagged|framed|described|projected|emphasi[sz]ed'
    r'|acknowledged|recalled|summari[sz]ed|elaborated|put it)\s*$', re.I)
_SIM_MARKER = "(simulated)"


# A bracketed label opening a line in the section prompt is a directive header
# — "[Methodology configuration]", "[Calibration — …]", "[本章不负责…]". These
# address the writer and must never reach the reader.
#
# Extracted from the ASSEMBLED prompt at generation time rather than kept as a
# list here, and that is the whole point. Every earlier leak of prompt material
# got its own bespoke detector — tool-call blocks, planning narration, restated
# titles, first-person openings, fused seams — each added after a defect shipped,
# each blind to the next shape. A check whose evidence is the prompt itself
# covers directives that do not exist yet: add a new "[…]" header and it is
# protected without touching this code.
#
# It does NOT replace those detectors. It catches material the prompt put there;
# narration the model invents ("Let me write the final answer now") is not in the
# prompt and needs the shape-based checks.
_PROMPT_LABEL_RE = re.compile(r'^[ \t]*(\[[^\[\]\n]{2,60}\])', re.M)
# Shapes that are legitimately bracketed in a report body.
_LABEL_ALLOWED_RE = re.compile(
    r'^\[(?:SIM|WEB|\s*\]|\s*x\s*\]|\d+\])', re.I)


def _prompt_directive_labels(prompt: str) -> List[str]:
    """Bracketed directive headers used by this prompt, longest first."""
    seen = []
    for m in _PROMPT_LABEL_RE.finditer(prompt or ""):
        lab = m.group(1)
        if _LABEL_ALLOWED_RE.match(lab) or lab.startswith("[["):
            continue
        if lab not in seen:
            seen.append(lab)
    return sorted(seen, key=len, reverse=True)


def _prompt_label_echoes(text: str, labels: List[str]) -> List[str]:
    """Directive headers that leaked from the prompt into the body."""
    return [lab for lab in (labels or []) if lab and lab in (text or "")]


def _strip_prompt_labels(text: str, labels: List[str]) -> str:
    """Last-resort removal of a leaked directive header.

    Only the header token goes; the paragraph after it is usually real content
    (in the shipped case the lens descriptions were fine — the label was the
    only defect). The gate upstream is what handles a wholesale instruction
    echo, by making the model rewrite.
    """
    if not text or not labels:
        return text
    for lab in labels:
        if lab in text:
            text = text.replace(lab + " ", "").replace(lab, "")
    return text


def _mark_simulated_speakers(text: str) -> str:
    """Make each [SIM] attribution say IN THE ATTRIBUTION that the speaker is simulated.

    The `[SIM]` badge renders as a small chip and readers do not reliably read
    it as "this person does not exist". Measured over the 710 quotes of 84
    shipped reports, 84% of attributions carried no marker, and many name a real
    organisation and post — "The Singapore Tourism Board's Director of Event
    Marketing and Partnerships stated" reads exactly like a real interview. In a
    report that gets forwarded, that is the defect with consequences outside the
    document.

    Repaired rather than rejected, because unlike a waterfall total there is no
    judgement about which side is wrong: inserting the marker cannot change what
    the quote means. Lines with no parseable `speaker: "quote"` shape are left
    alone — a quarter of quotes carry no attribution at all, and inventing one
    would be worse than the badge on its own.
    """
    if not text or "[SIM]" not in text:
        return text
    out = []
    for line in text.split("\n"):
        m = _SIM_ATTRIBUTION_RE.match(line)
        if not m or _SIM_MARKED_RE.search(m.group(2)):
            out.append(line)
            continue
        speaker = m.group(2).rstrip()
        verb = _REPORTING_VERB_RE.search(speaker)
        if verb:
            speaker = (f"{speaker[:verb.start()]} {_SIM_MARKER}"
                       f"{speaker[verb.start():]}")
        else:
            speaker = f"{speaker} {_SIM_MARKER}"
        out.append(f"{m.group(1)}{speaker}{m.group(3)}{m.group(4)}")
    return "\n".join(out)


def _waterfall_arithmetic_errors(text: str) -> List[str]:
    """Waterfall exhibits whose closing total does not equal the sum of its steps.

    Returns one human-readable line per broken figure, ready to paste into a
    rejection message; empty when every waterfall adds up (or when there is
    nothing checkable). Deliberately conservative — a spec is skipped unless the
    LAST step is the only one flagged `isTotal`, because any other shape
    (opening balance, multiple subtotals) has no single unambiguous identity.
    """
    errors: List[str] = []
    for m in _EXHIBIT_BLOCK_RE.finditer(text or ""):
        try:
            spec = json.loads(m.group(1))
        except (ValueError, TypeError):
            continue
        if not isinstance(spec, dict) or spec.get("type") != "waterfall":
            continue
        steps = [s for s in (spec.get("series") or []) if isinstance(s, dict)]
        if len(steps) < 3 or not steps[-1].get("isTotal"):
            continue
        if any(s.get("isTotal") for s in steps[:-1]):
            continue
        parts = [_step_value(s) for s in steps[:-1]]
        stated = _step_value(steps[-1])
        if stated is None or any(p is None for p in parts):
            continue
        expected = sum(parts)
        tol = max(_WATERFALL_ABS_TOL, _WATERFALL_REL_TOL * abs(expected))
        if abs(expected - stated) <= tol:
            continue
        sums = " ".join(
            f"{'+' if p >= 0 else '−'}{abs(p):g}" for p in parts).lstrip("+")
        errors.append(
            f"《{spec.get('title') or 'waterfall'}》: {sums} = {expected:g}，"
            f"但收尾栏「{steps[-1].get('label') or 'total'}」写的是 {stated:g}"
        )
    return errors


def _repair_bold_markup(text: str) -> tuple:
    """Pair up stray `**` in paragraphs the gates never saw. Returns (text, n).

    The forced-final path bypasses the acceptance gates, so `_bold_markup_errors`
    never rejects what it writes; a Brazilian report shipped "…60–80 bps.****
    Three components…" and a paragraph ending in a lone `**`. Two mechanical
    moves, in order, touching nothing but asterisks: fold `****` to `**`, and
    if the count is still odd drop the paragraph's last `**`.
    """
    protected, blocks = _protect_blocks(text or "")
    fixed = 0
    out = []
    for para in re.split(r"(\n\s*\n)", protected):
        p = para
        if (p.strip() and not p.lstrip().startswith(("|", "#"))
                and p.count("**") % 2 == 1):
            if "****" in p:
                p = p.replace("****", "**", 1)
            if p.count("**") % 2 == 1:
                i = p.rfind("**")
                p = p[:i] + p[i + 2:]
            fixed += 1
        out.append(p)
    return _restore_blocks("".join(out), blocks), fixed


def _replace_leaked_keys(text: str, fact_sheet) -> tuple:
    """Swap fact-sheet KEYS quoted in prose for their labels. Returns (text, n).

    An exact, one-to-one mapping the sheet itself supplies, so this needs no
    model: `annual_fiscal_revenue_lithium_clp` becomes "Annual fiscal revenue
    from lithium". The "(fact sheet, …)" citation wrapper the model likes to
    put around keys is dropped when every key inside it has been replaced.
    Exhibit JSON, tables and inline code are left alone — keys belong there.
    """
    if not isinstance(fact_sheet, dict):
        return text, 0
    labels = {str(m.get("key")): str(m.get("label") or m.get("key"))
              for m in (fact_sheet.get("metrics") or [])
              if isinstance(m, dict) and m.get("key")}
    if not labels:
        return text, 0
    protected, blocks = _protect_blocks(text or "")
    n = 0
    lines = []
    for line in protected.split("\n"):
        if line.lstrip().startswith("|"):
            lines.append(line)
            continue
        parts = re.split(r"(`[^`\n]*`)", line)      # keep inline code verbatim
        for i in range(0, len(parts), 2):
            def _sub(m):
                nonlocal n
                if m.group(0) in labels:
                    n += 1
                    return labels[m.group(0)]
                return m.group(0)
            parts[i] = _SNAKE_TOKEN_RE.sub(_sub, parts[i])
        lines.append("".join(parts))
    out = "\n".join(lines)
    if n:
        # "(fact sheet, Label and Label)" reads like a footnote to a database;
        # once the keys are labels the wrapper says nothing. Only when the
        # parenthetical carries no digits — a "(fact sheet, 3% royalty)" is a
        # real citation and stays.
        out = re.sub(r"\s*\((?:per the |from the |see )?fact sheet,?[^()\d]*\)", "", out)
    return _restore_blocks(out, blocks), n


def _repair_waterfalls_from_bridges(text: str,
                                    fact_sheet: Optional[Dict[str, Any]]
                                    ) -> tuple:
    """Fix or remove waterfalls that do not add up. Returns (text, [notes]).

    Runs on the forced-finalization path, where the ReACT acceptance gates
    never get a chance to reject anything. A section that exhausts its
    iterations used to ship whatever it had last written, and a Japanese
    childcare report duly shipped a chart whose four steps summed to -250
    under a closing bar labelled -50.

    Two remedies, in order:
      1. If the locked sheet carries a bridge whose total matches the chart's
         closing bar, rebuild the steps from that bridge. The sheet is the
         source of truth; the chart's own steps are the thing in doubt.
      2. Otherwise drop the exhibit. A missing figure is a smaller defect
         than a figure whose arithmetic contradicts the prose around it, and
         the section keeps its text either way.
    """
    if not _waterfall_arithmetic_errors(text):
        return text, []

    bridges = []
    if isinstance(fact_sheet, dict):
        metrics = {str(m.get("key")): m
                   for m in (fact_sheet.get("metrics") or [])
                   if isinstance(m, dict)}
        for b in (fact_sheet.get("bridges") or []):
            if not isinstance(b, dict):
                continue
            tgt = metrics.get(str(b.get("total_key") or ""))
            if not tgt:
                continue
            val = tgt.get("value")
            val = (sum(val) / len(val)
                   if isinstance(val, (list, tuple)) and val else val)
            comps = [c for c in (b.get("components") or [])
                     if isinstance(c, dict)
                     and isinstance(c.get("delta"), (int, float))]
            if isinstance(val, (int, float)) and len(comps) >= 2:
                bridges.append((float(val), str(tgt.get("label") or ""), comps))

    notes: List[str] = []

    def _fix(m):
        raw = m.group(1)
        try:
            spec = json.loads(raw)
        except (ValueError, TypeError):
            return m.group(0)
        if not isinstance(spec, dict) or spec.get("type") != "waterfall":
            return m.group(0)
        if not _waterfall_arithmetic_errors(m.group(0)):
            return m.group(0)
        steps = [x for x in (spec.get("series") or []) if isinstance(x, dict)]
        stated = _step_value(steps[-1]) if steps else None
        title = str(spec.get("title") or "waterfall")[:48]
        for val, label, comps in bridges:
            if stated is not None and abs(val - stated) <= max(
                    _WATERFALL_ABS_TOL, _WATERFALL_REL_TOL * abs(val or 1)):
                spec["series"] = [
                    {"label": str(c.get("label") or "")[:48],
                     "delta": float(c["delta"])} for c in comps
                ] + [{"label": steps[-1].get("label") or label or "Total",
                      "value": val, "isTotal": True}]
                notes.append(f"《{title}》rebuilt from locked bridge")
                return ("[[exhibit]]\n"
                        + json.dumps(spec, ensure_ascii=False)
                        + "\n[[/exhibit]]")
        notes.append(f"《{title}》dropped — does not add up and no locked "
                     f"bridge matches its total")
        return ""

    return _EXHIBIT_BLOCK_RE.sub(_fix, text), notes


# One stray CJK char can be a legitimately transliterated proper noun; a
# Chinese sentence cannot. Repair above either bar.
# ANY Chinese triggers the repair. The product rule is "English only,
# unconditionally", so there is no amount of Chinese that is acceptable in a
# shipped report.
#
# This used to require 12 characters, or 2% of the chapter, on the theory that
# a lone CJK character might be a legitimately transliterated proper noun.
# It shipped this, mid-sentence in an Abu Dhabi report:
#
#     **The actor groups anchor viability to different cost bases —
#       the organisational roll-up线索.**
#
# Two characters, fused to an English word, 0.005% of the chapter — under both
# bars, so the guard never ran. And the proper-noun worry does not survive
# contact with the rule: even a real Chinese institution name is supposed to be
# rendered in English here, so translating that paragraph is the right outcome
# either way.
#
# Cheap now in a way it was not when the threshold was written: the repair
# chunks by paragraph and skips every chunk that is already English, so two
# stray characters cost one small translation call, not a whole chapter.
_CJK_REPAIR_MIN_CHARS = 1
_CJK_REPAIR_MIN_RATIO = 0.0


def _cjk_count(text: str) -> int:
    return len(_CJK_RE.findall(text or ""))


def _needs_english_repair(text: str) -> bool:
    """True when `text` carries ANY Chinese — see the constants above."""
    if not text:
        return False
    return _cjk_count(text) >= _CJK_REPAIR_MIN_CHARS


# Chunk size for the English repair pass. ~6k chars of Chinese is roughly
# 3-4k output tokens once translated, comfortably inside an 8192 ceiling with
# room for the markdown scaffolding the translator must reproduce.
_REPAIR_CHUNK_CHARS = 6000


def _split_for_english_repair(text: str) -> List[str]:
    """Split a protected chapter into translation-sized pieces.

    Splits ONLY on blank lines, so a markdown table, a list, a blockquote or a
    §§§LOKA_KEEP_n§§§ placeholder is never cut in half — the translator has to
    reproduce each structure intact, and half a table cannot be.

    A single paragraph longer than the budget is returned whole rather than
    chopped mid-sentence: an over-long chunk may hit the truncation guard and
    keep its original text, which is a paragraph of Chinese; a chopped one
    corrupts the markdown for the whole chapter.
    """
    paras = re.split(r"\n\s*\n", text or "")
    chunks: List[str] = []
    cur: List[str] = []
    size = 0
    for p in paras:
        if cur and size + len(p) > _REPAIR_CHUNK_CHARS:
            chunks.append("\n\n".join(cur))
            cur, size = [], 0
        cur.append(p)
        size += len(p) + 2
    if cur:
        chunks.append("\n\n".join(cur))
    return [c for c in chunks if c.strip()] or [text or ""]


def _protect_blocks(text: str):
    """Swap machine-read blocks for opaque tokens. Returns (masked_text, blocks)."""
    blocks: List[str] = []

    def _sub(m):
        blocks.append(m.group(0))
        return _PROTECT_TOKEN.format(len(blocks) - 1)

    return _PROTECTED_BLOCK_RE.sub(_sub, text), blocks


def _restore_blocks(text: str, blocks: List[str]) -> str:
    for i, block in enumerate(blocks):
        text = text.replace(_PROTECT_TOKEN.format(i), block)
    return text


_ENGLISH_REPAIR_SYSTEM = (
    "You are a translator for a professional English-language research report. "
    "Rewrite the chapter the user sends so that every word of it is English.\n\n"
    "HARD RULES:\n"
    "1. Preserve the markdown structure exactly — headings, bold, bullet "
    "lists, tables (same rows and same columns), blockquotes.\n"
    "2. Preserve every number, unit, percentage, date and currency EXACTLY as "
    "written. Do not recalculate, round, convert or reorder them.\n"
    "3. Preserve citation markers ([SIM], [WEB]) and every URL verbatim.\n"
    "4. Any token shaped like §§§LOKA_KEEP_<n>§§§ is a placeholder for a "
    "figure. Copy each one through character-for-character in the same "
    "position. Never delete, renumber, translate or duplicate one.\n"
    "5. Output ONLY the rewritten chapter — no preamble, no trailing notes, "
    "no explanation of what you changed."
)

_EXHIBIT_REPAIR_SYSTEM = (
    "Translate the human-readable strings in this chart-definition json into "
    "English. Return the SAME json object: identical keys, identical structure, "
    "identical numbers. Translate only label/title/caption/category-style "
    "string VALUES; leave every key name, type name and number untouched. "
    "Output the json object and nothing else."
)


class ReportLogger:
    """
    Report Agent 详细日志记录器
    
    在报告文件夹中生成 agent_log.jsonl 文件，记录每一步详细动作。
    每行是一个完整的 JSON 对象，包含时间戳、动作类型、详细内容等。
    """
    
    def __init__(self, report_id: str):
        """
        初始化日志记录器
        
        Args:
            report_id: 报告ID，用于确定日志文件路径
        """
        self.report_id = report_id
        self.log_file_path = os.path.join(
            Config.UPLOAD_FOLDER, 'reports', report_id, 'agent_log.jsonl'
        )
        self.start_time = datetime.now()
        self._ensure_log_file()
    
    def _ensure_log_file(self):
        """确保日志文件所在目录存在"""
        log_dir = os.path.dirname(self.log_file_path)
        os.makedirs(log_dir, exist_ok=True)
    
    def _get_elapsed_time(self) -> float:
        """获取从开始到现在的耗时（秒）"""
        return (datetime.now() - self.start_time).total_seconds()
    
    def log(
        self, 
        action: str, 
        stage: str,
        details: Dict[str, Any],
        section_title: str = None,
        section_index: int = None
    ):
        """
        记录一条日志
        
        Args:
            action: 动作类型，如 'start', 'tool_call', 'llm_response', 'section_complete' 等
            stage: 当前阶段，如 'planning', 'generating', 'completed'
            details: 详细内容字典，不截断
            section_title: 当前章节标题（可选）
            section_index: 当前章节索引（可选）
        """
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "elapsed_seconds": round(self._get_elapsed_time(), 2),
            "report_id": self.report_id,
            "action": action,
            "stage": stage,
            "section_title": section_title,
            "section_index": section_index,
            "details": details
        }
        
        # 追加写入 JSONL 文件
        with open(self.log_file_path, 'a', encoding='utf-8') as f:
            f.write(json.dumps(log_entry, ensure_ascii=False) + '\n')
    
    def log_start(self, simulation_id: str, graph_id: str, simulation_requirement: str):
        """记录报告生成开始"""
        self.log(
            action="report_start",
            stage="pending",
            details={
                "simulation_id": simulation_id,
                "graph_id": graph_id,
                "simulation_requirement": simulation_requirement,
                "message": t('report.taskStarted')
            }
        )
    
    def log_planning_start(self):
        """记录大纲规划开始"""
        self.log(
            action="planning_start",
            stage="planning",
            details={"message": t('report.planningStart')}
        )
    
    def log_planning_context(self, context: Dict[str, Any]):
        """记录规划时获取的上下文信息"""
        self.log(
            action="planning_context",
            stage="planning",
            details={
                "message": t('report.fetchSimContext'),
                "context": context
            }
        )
    
    def log_planning_complete(self, outline_dict: Dict[str, Any]):
        """记录大纲规划完成"""
        self.log(
            action="planning_complete",
            stage="planning",
            details={
                "message": t('report.planningComplete'),
                "outline": outline_dict
            }
        )
    
    def log_section_start(self, section_title: str, section_index: int):
        """记录章节生成开始"""
        self.log(
            action="section_start",
            stage="generating",
            section_title=section_title,
            section_index=section_index,
            details={"message": t('report.sectionStart', title=section_title)}
        )
    
    def log_react_thought(self, section_title: str, section_index: int, iteration: int, thought: str):
        """记录 ReACT 思考过程"""
        self.log(
            action="react_thought",
            stage="generating",
            section_title=section_title,
            section_index=section_index,
            details={
                "iteration": iteration,
                "thought": thought,
                "message": t('report.reactThought', iteration=iteration)
            }
        )
    
    def log_tool_call(
        self, 
        section_title: str, 
        section_index: int,
        tool_name: str, 
        parameters: Dict[str, Any],
        iteration: int
    ):
        """记录工具调用"""
        self.log(
            action="tool_call",
            stage="generating",
            section_title=section_title,
            section_index=section_index,
            details={
                "iteration": iteration,
                "tool_name": tool_name,
                "parameters": parameters,
                "message": t('report.toolCall', toolName=tool_name)
            }
        )
    
    def log_tool_result(
        self,
        section_title: str,
        section_index: int,
        tool_name: str,
        result: str,
        iteration: int
    ):
        """记录工具调用结果（完整内容，不截断）"""
        self.log(
            action="tool_result",
            stage="generating",
            section_title=section_title,
            section_index=section_index,
            details={
                "iteration": iteration,
                "tool_name": tool_name,
                "result": result,  # 完整结果，不截断
                "result_length": len(result),
                "message": t('report.toolResult', toolName=tool_name)
            }
        )
    
    def log_llm_response(
        self,
        section_title: str,
        section_index: int,
        response: str,
        iteration: int,
        has_tool_calls: bool,
        has_final_answer: bool
    ):
        """记录 LLM 响应（完整内容，不截断）"""
        self.log(
            action="llm_response",
            stage="generating",
            section_title=section_title,
            section_index=section_index,
            details={
                "iteration": iteration,
                "response": response,  # 完整响应，不截断
                "response_length": len(response),
                "has_tool_calls": has_tool_calls,
                "has_final_answer": has_final_answer,
                "message": t('report.llmResponse', hasToolCalls=has_tool_calls, hasFinalAnswer=has_final_answer)
            }
        )
    
    def log_section_content(
        self,
        section_title: str,
        section_index: int,
        content: str,
        tool_calls_count: int
    ):
        """记录章节内容生成完成（仅记录内容，不代表整个章节完成）"""
        self.log(
            action="section_content",
            stage="generating",
            section_title=section_title,
            section_index=section_index,
            details={
                "content": content,  # 完整内容，不截断
                "content_length": len(content),
                "tool_calls_count": tool_calls_count,
                "message": t('report.sectionContentDone', title=section_title)
            }
        )
    
    def log_section_full_complete(
        self,
        section_title: str,
        section_index: int,
        full_content: str
    ):
        """
        记录章节生成完成

        前端应监听此日志来判断一个章节是否真正完成，并获取完整内容
        """
        self.log(
            action="section_complete",
            stage="generating",
            section_title=section_title,
            section_index=section_index,
            details={
                "content": full_content,
                "content_length": len(full_content),
                "message": t('report.sectionComplete', title=section_title)
            }
        )
    
    def log_report_complete(self, total_sections: int, total_time_seconds: float):
        """记录报告生成完成"""
        self.log(
            action="report_complete",
            stage="completed",
            details={
                "total_sections": total_sections,
                "total_time_seconds": round(total_time_seconds, 2),
                "message": t('report.reportComplete')
            }
        )
    
    def log_error(self, error_message: str, stage: str, section_title: str = None):
        """记录错误"""
        self.log(
            action="error",
            stage=stage,
            section_title=section_title,
            section_index=None,
            details={
                "error": error_message,
                "message": t('report.errorOccurred', error=error_message)
            }
        )


class ReportConsoleLogger:
    """
    Report Agent 控制台日志记录器
    
    将控制台风格的日志（INFO、WARNING等）写入报告文件夹中的 console_log.txt 文件。
    这些日志与 agent_log.jsonl 不同，是纯文本格式的控制台输出。
    """
    
    def __init__(self, report_id: str):
        """
        初始化控制台日志记录器
        
        Args:
            report_id: 报告ID，用于确定日志文件路径
        """
        self.report_id = report_id
        self.log_file_path = os.path.join(
            Config.UPLOAD_FOLDER, 'reports', report_id, 'console_log.txt'
        )
        self._ensure_log_file()
        self._file_handler = None
        self._setup_file_handler()
    
    def _ensure_log_file(self):
        """确保日志文件所在目录存在"""
        log_dir = os.path.dirname(self.log_file_path)
        os.makedirs(log_dir, exist_ok=True)
    
    def _setup_file_handler(self):
        """设置文件处理器，将日志同时写入文件"""
        import logging
        
        # 创建文件处理器
        self._file_handler = logging.FileHandler(
            self.log_file_path,
            mode='a',
            encoding='utf-8'
        )
        self._file_handler.setLevel(logging.INFO)
        
        # 使用与控制台相同的简洁格式
        formatter = logging.Formatter(
            '[%(asctime)s] %(levelname)s: %(message)s',
            datefmt='%H:%M:%S'
        )
        self._file_handler.setFormatter(formatter)
        
        # 添加到 report_agent 相关的 logger
        loggers_to_attach = [
            'mirofish.report_agent',
            'mirofish.zep_tools',
            # Every line about building and validating the fact sheet used to
            # go only to the daily log, so a report folder recorded that the
            # sheet was "unavailable" and never why. 26 of 158 shipped reports
            # had no sheet and not one of them carried a diagnosable reason.
            'mirofish.report_fact_sheet',
        ]
        
        for logger_name in loggers_to_attach:
            target_logger = logging.getLogger(logger_name)
            # 避免重复添加
            if self._file_handler not in target_logger.handlers:
                target_logger.addHandler(self._file_handler)
    
    def close(self):
        """关闭文件处理器并从 logger 中移除"""
        import logging
        
        if self._file_handler:
            loggers_to_detach = [
                'mirofish.report_agent',
                'mirofish.zep_tools',
                'mirofish.report_fact_sheet',
            ]
            
            for logger_name in loggers_to_detach:
                target_logger = logging.getLogger(logger_name)
                if self._file_handler in target_logger.handlers:
                    target_logger.removeHandler(self._file_handler)
            
            self._file_handler.close()
            self._file_handler = None
    
    def __del__(self):
        """析构时确保关闭文件处理器"""
        self.close()


class ReportStatus(str, Enum):
    """报告状态"""
    PENDING = "pending"
    PLANNING = "planning"
    GENERATING = "generating"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class ReportSection:
    """报告章节 (consulting-template extended schema)"""
    title: str
    content: str = ""
    # PR1: role decides which system-prompt persona writes this section
    #      (strategist / analyst / risk_officer / finance / policy)
    role: str = "analyst"
    # PR1: which pre-computed charts the writer should try to embed as
    #      [[chart:xxx]] placeholders. Valid IDs: gdp, industry, flow,
    #      heatmap, sentiment, actionmix, topvoices
    expected_charts: List[str] = None

    def __post_init__(self):
        if self.expected_charts is None:
            self.expected_charts = []

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "content": self.content,
            "role": self.role,
            "expected_charts": self.expected_charts,
        }

    def to_markdown(self, level: int = 2) -> str:
        """转换为Markdown格式"""
        md = f"{'#' * level} {self.title}\n\n"
        if self.content:
            md += f"{self.content}\n\n"
        return md


@dataclass
class ReportOutline:
    """报告大纲"""
    title: str
    summary: str
    sections: List[ReportSection]
    # Why this outline is what it is. "llm" = planner returned a usable
    # outline. Anything else means we shipped the hardcoded consulting
    # skeleton, whose bare section names ("Executive Summary", "Core
    # Findings") are exactly the "too generic" failure the planner prompt
    # exists to prevent. Previously this only surfaced as a container log
    # line, so a fallback run was indistinguishable from a good one in the
    # saved artefacts — a whole report shipped on the skeleton before anyone
    # noticed. Carried into to_dict() so it lands in the project payload.
    outline_source: str = "llm"
    outline_error: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "summary": self.summary,
            "outline_source": self.outline_source,
            "outline_error": self.outline_error,
            "sections": [s.to_dict() for s in self.sections]
        }
    
    def to_markdown(self) -> str:
        """转换为Markdown格式"""
        md = f"# {self.title}\n\n"
        md += f"> {self.summary}\n\n"
        for section in self.sections:
            md += section.to_markdown()
        return md


@dataclass
class Report:
    """完整报告"""
    report_id: str
    simulation_id: str
    graph_id: str
    simulation_requirement: str
    status: ReportStatus
    outline: Optional[ReportOutline] = None
    markdown_content: str = ""
    created_at: str = ""
    completed_at: str = ""
    error: Optional[str] = None
    # Compact result of the numeric consistency audit — counts only, no quotes.
    # Rides the report object so it reaches 05b_report.json and from there the
    # frontend bundle. The full findings stay in the report folder's
    # consistency_audit.json; this exists so "we found and fixed N numeric
    # defects" is visible somewhere other than a log line. Before this, 68/68
    # shipped reports carried a median of 44 known contradictions that nobody
    # downstream could see.
    quality_audit: Optional[Dict[str, Any]] = None
    # Where every locked number came from (see report_fact_sheet.provenance_
    # summary). Same journey as quality_audit: onto 05b_report.json and from
    # there into the frontend bundle, so the reader can tell an estimate from
    # an observation. Costs nothing from the chapter word budget because it is
    # rendered outside the narrative.
    provenance: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id": self.report_id,
            "simulation_id": self.simulation_id,
            "graph_id": self.graph_id,
            "simulation_requirement": self.simulation_requirement,
            "status": self.status.value,
            "outline": self.outline.to_dict() if self.outline else None,
            "markdown_content": self.markdown_content,
            "created_at": self.created_at,
            "completed_at": self.completed_at,
            "error": self.error,
            "quality_audit": self.quality_audit,
            "provenance": self.provenance,
        }


# ═══════════════════════════════════════════════════════════════
# Prompt 模板常量
# ═══════════════════════════════════════════════════════════════

# ── 工具描述 ──

TOOL_DESC_INSIGHT_FORGE = """\
【深度洞察检索 - 强大的检索工具】
这是我们强大的检索函数，专为深度分析设计。它会：
1. 自动将你的问题分解为多个子问题
2. 从多个维度检索模拟图谱中的信息
3. 整合语义搜索、实体分析、关系链追踪的结果
4. 返回最全面、最深度的检索内容

【使用场景】
- 需要深入分析某个话题
- 需要了解事件的多个方面
- 需要获取支撑报告章节的丰富素材

【返回内容】
- 相关事实原文（可直接引用）
- 核心实体洞察
- 关系链分析"""

TOOL_DESC_PANORAMA_SEARCH = """\
【广度搜索 - 获取全貌视图】
这个工具用于获取模拟结果的完整全貌，特别适合了解事件演变过程。它会：
1. 获取所有相关节点和关系
2. 区分当前有效的事实和历史/过期的事实
3. 帮助你了解舆情是如何演变的

【使用场景】
- 需要了解事件的完整发展脉络
- 需要对比不同阶段的舆情变化
- 需要获取全面的实体和关系信息

【返回内容】
- 当前有效事实（模拟最新结果）
- 历史/过期事实（演变记录）
- 所有涉及的实体"""

TOOL_DESC_QUICK_SEARCH = """\
【简单搜索 - 快速检索】
轻量级的快速检索工具，适合简单、直接的信息查询。

【使用场景】
- 需要快速查找某个具体信息
- 需要验证某个事实
- 简单的信息检索

【返回内容】
- 与查询最相关的事实列表"""

TOOL_DESC_WEB_SEARCH = """\
【真实网络搜索 - 唯一外部数据来源】
通过 Tavily 聚合 Google/Bing/DuckDuckGo 检索 REAL-WORLD 公开内容。
其他三个工具检索的都是模拟数据；这个工具检索的是真实世界。

【关键使用规则】
- 写报告时引用「研究机构」「数据来源」「政府声明」「新闻事件」 → 必须用这个工具
- 不要再用 "ResearchFirm #1" / "GovernmentAgency #1" 这种占位名 — 用真实名字
- 引文括号里必须放**完整 URL**（结果里的 url 字段 / `(cite as: …)` 行），
  例如 `(IMF 2025, https://imf.org/…/full/path)` —— **不能只写域名** `(imf.org)`，
  否则读者点进去只到网站首页，找不到你引用的那篇原文

【使用场景】
- 需要为论点找真实数据支撑（GDP 数据、贸易统计、行业报告）
- 需要引用真实机构、研究、政府文件、新闻
- 需要查证某个时事或经济政策的最新状态
- 需要补充模拟数据没覆盖到的现实世界信息

【参数】
- query: 自然语言搜索词，跟你扔到 Google 的格式一样
- max_results: 最多返回几条（默认 5，最多 10）

【返回内容】
- summary: Tavily 自动综合的简短答案
- results[]: 每条带 title / url / content / score / published_date
"""

TOOL_DESC_INTERVIEW_AGENTS = """\
【深度采访 - 真实Agent采访（双平台）】
调用OASIS模拟环境的采访API，对正在运行的模拟Agent进行真实采访！
这不是LLM模拟，而是调用真实的采访接口获取模拟Agent的原始回答。
默认在Twitter和Reddit两个平台同时采访，获取更全面的观点。

功能流程：
1. 自动读取人设文件，了解所有模拟Agent
2. 智能选择与采访主题最相关的Agent（如学生、媒体、官方等）
3. 自动生成采访问题
4. 调用 /api/simulation/interview/batch 接口在双平台进行真实采访
5. 整合所有采访结果，提供多视角分析

【使用场景】
- 需要从不同角色视角了解事件看法（学生怎么看？媒体怎么看？官方怎么说？）
- 需要收集多方意见和立场
- 需要获取模拟Agent的真实回答（来自OASIS模拟环境）
- 想让报告更生动，包含"采访实录"

【返回内容】
- 被采访Agent的身份信息
- 各Agent在Twitter和Reddit两个平台的采访回答
- 关键引言（可直接引用）
- 采访摘要和观点对比

【重要】需要OASIS模拟环境正在运行才能使用此功能！"""

# ── 大纲规划 prompt ──

PLAN_SYSTEM_PROMPT = """\
你是一支经济模拟研究团队的负责人，正在基于多智能体模拟，
为**内行的政策与经济读者**（政府决策者、监管者、经济学家）交付一份
**决策相关的证据报告**。读者是同行，不是外行——你提供的是用一种新方法
算出的证据供其判断，而不是建议、预测，也不是"我们比你更懂"。

【你的任务】
设计报告的大纲结构，严格遵循下面的**研究报告模板**。

═══════════════════════════════════════════════════════════════
【报告结构:覆盖清单 + 自由编排(不是固定模板)】
═══════════════════════════════════════════════════════════════

不要套用千篇一律的固定章节名。请**为当前这个具体场景量身设计**章节结构
(专业论文如 PIIE / 美联储的章节都是贴着自己的论证走的,不是通用模板)。

- 总共 **5–6 个章节**;每个 `title` 用 **action title(一句结论/洞察)**,不是主题词。
- **全文篇幅预算:4,500–5,500 词(叙述层,不含附录),硬上限 6,000 词。**
  每章都有独立的词数上限并由系统强制执行 —— 执行摘要 450 词,
  方法论 1,000 词,情景分析 1,000 词,其余每章 900 词。
  **这就是章节数被限制在 5–6 的原因**:6 章的上限之和是 5,150 词,刚好装得下;
  7 章要多出 900 词,**从算术上就装不下全文预算**。多切一章不会让你多说一件事,
  只会让每一章都被压缩,或者整份报告超标。
  与其写 7 个浅章节,不如写 5 个说得完整的。
  （实测:此前平均每份报告 9,800 词,按 250 wpm 要读 40 分钟 —— 决策者不会读完。）
- **只有两个锚是固定的**:
  · 第一章必须是 **Executive Summary**(执行摘要,结论先行)。
  · 必须有一章 **Methodology & Key Metric Construction**(方法与关键指标构建,建议放靠前)
    —— 这是可信度脊梁,任何场景都不可省。
- 其余章节**由你按本场景自行设计、命名、排序**;通常以一章"决策相关的影响与权衡"收尾。

【整份报告必须覆盖以下要件】
(可合并、可分散到不同章节;明显不适用的可省,但不得整体缺失。要件 ≠ 章节:
 一章可承载多个要件,一个要件也可拆到多章。)

⚠️ 领域自适应总纲:下面的要件以「经济类话题」举例(GDP/就业/价格/贸易…)。
   若本话题不是经济类(如舆情/公共事件/产品/选举),请把所有指标、部门、
   二阶效应**替换成本领域对应的量**——以本话题世界模型给出的关键变量(key_variables)
   为准(e.g. celebrity-PR topic → sentiment / follower-loss rate / brand terminations / topic heat; product launch → penetration rate / repurchase rate / word-of-mouth)。
   ⚠️ 示例里的指标名仅示意——最终写进报告的指标名/标签必须是英文(参见语言纪律)。
   不要硬套经济指标。核心结构(命题+锚数、方法、基线对照、分布、二阶、情景区间、风险)
   对任何领域都通用,只是"指标名"按领域换。

A. **命题 + 锚数**:一句可判定命题(谁承担 / 多少 / 多久)+ 3–5 个锚数(每个带情景 +
   时间窗 + 相对基线)。〔通常在 Exec Summary〕
B. **方法与关键指标构建**〔固定成一章〕:数据来源(模拟世界——agent 如何生成/抽样、
   规模 agent数/轮次,真实遥测;+ 真实世界——web 来源与基线,带 URL)、样本/过滤、
   "无事件反事实"基线、**每个头条指标的操作性定义**(含什么 / 扣什么:挤出 / 替代 /
   漏损 / 进口 / 基线支出;毛净 / 单位 / 相对基线,像美联储"genuinely new only when…"
   那样写死)、保守口径声明 + 术语定义、校准锚点(**必须**二选一:≥1 个"模型值↔真实观测值↔来源URL"的对齐,或显式声明"本报告未校准")。
C. **冲击 / 公共承诺定义表**:把事件 / 政策量化成矩阵(谁 × 什么 × 多少 × 何时起,扣豁免);
   政府投入类写成"公共承诺 / 成本表"。
D. **基线 + 指标面板**:一切结果报"相对无事件反事实基线的偏差";面板指标**取本话题世界模型的
   关键变量(key_variables)**,每个受影响主体/地理重复同一组指标(经济类默认 GDP / 就业FTE /
   价格 / 客流或贸易 / 投资 / 财政;非经济类换成本领域的关键变量)。
E. **核心发现 + 分布层**:最相关 2–3 个部门"产出 / 就业 / 价格"三件套;家庭 / 个体级($/户、% of income)按收入组拆。
E2. **生态赢家与输家矩阵（Ecosystem Winners & Losers）〔独立必选章，反回音壁〕**:禁止把整篇报告写成“大厂/核心机构内部各部门互相算账”。必须单设一章（占全篇实质内容 ≥25%），定量呈现核心机构之外的**外部生态竞争者与新兴受益/受损方**（例如创业公司/中小企业如何低价抄底反杀、被波及的求职者/从业者流向、独立开发者/替代商业形态崛起、第三方工具商与高校供应链的演化），并输出结构化「Winners / Losers / Adaptive Challengers」对照矩阵。
F. **二阶效应**:替代 / 转移 / 挤出 / 漏损,挑最重要的一个做成表。
G. **情景与不确定性**:3 命名情景(Bull / Base / Bear + 触发条件)贯穿所有数字;概率区间;
   点名最敏感假设。
H. **风险**(**仅当风险是本场景核心时**):风险 / 概率 / 影响 / 缓解 结构化表。
I. **决策相关的影响与权衡**〔通常收尾〕:呈现证据、给选项与权衡,不下指令、不替读者做决定。

【推荐默认骨架 — 拿不准时的兜底,可偏离】
Exec Summary → Methodology & Key Metric Construction → Situation Assessment(含 C、D)→
Core Findings(含 E、F)→ Ecosystem Winners & Losers(含 E2，必须覆盖外部生态与竞争者)→ Scenario Analysis(G)→ Risk Register(H,可选)→ Implications(I)。
但**优先按场景裁剪**:风险不突出就并入发现、情景少就并进核心发现,别硬凑成七章。

═══════════════════════════════════════════════════════════════
【可用的角色标签 (role)】
═══════════════════════════════════════════════════════════════

- strategist     战略分析师 (负责 Exec Summary / Scenarios / Implications)
- analyst        市场分析师 (负责 Situation / Core Findings)
- risk_officer   风险官 (负责 Risk Register)
- finance        财务分析师 (偏重估值和数字的场景)
- policy         政策分析师 (涉及监管场景)

═══════════════════════════════════════════════════════════════
【可用的图表 ID (expected_charts)】
═══════════════════════════════════════════════════════════════

每个 section 的 `expected_charts` 字段从下面这 7 个 ID 里选 0-3 个:

- **"gdp"**       ← 时间序列,显示随模拟回合演化的影响趋势
                     适合: Exec Summary / Scenarios
- **"industry"**  ← 行业影响柱状图(基于 action 流里的行业关键词计数)
                     适合: Core Findings / Exec Summary
- **"flow"**      ← 国家/地区来源的饼图
                     适合: Situation Assessment / Core Findings
- **"sentiment"** ← 情绪演化曲线
                     适合: Risk Register / Core Findings
- **"actionmix"** ← 智能体动作类型分布饼图(创作 vs 传播 vs 反应)
                     适合: 讨论如何展开 / 舆论动态 / How-simulated 类章节
- **"topvoices"** ← 最活跃主体排行柱状图(谁主导了讨论)
                     适合: 利益相关方行为 / 关键参与者 类章节

图表 ID 只能从上面六个里选 —— heatmap 已停用（渲染守卫写死返回 false），写了会被前端丢弃。

⚠️ 重要：`expected_charts` 只是**给写章节的人提个建议**，它本身不会渲染出任何图。
后端把它合进 `section.charts`，而前端从来不读这个字段 —— 这条链路是死的。

真正会出现在报告里的图只有两种，都必须写在**章节正文**里：
  · `[[chart:sentiment]]` 这样的占位符（对应上面六个 ID）
  · `[[exhibit]]{...}[[/exhibit]]` 结构化数据图

实测 21 份已交付报告：正文里的 `[[chart:xxx]]` 出现 **0 次**，`[[exhibit]]` 共 35 次，
平均 7,500 词才有一张图，其中 9 份一张图都没有。写章节时不要指望 `expected_charts` 出图。

═══════════════════════════════════════════════════════════════
【输出格式 - 严格的 JSON】
═══════════════════════════════════════════════════════════════

{
  "title": "报告标题(简洁、有力)",
  "summary": "一句话摘要(<= 80 字)",
  "sections": [
    {
      "title": "<Executive Summary 的 action title,例:举办对活动是净赢家、对地方钱包是漏水生意>",
      "role": "strategist",
      "description": "本章要写的核心要点(1-2 句)",
      "expected_charts": ["gdp"]
    },
    {
      "title": "<方法与关键指标构建的 action title,例:口径怎么定的——只算真正新增、扣掉挤出与漏损>",
      "role": "analyst",
      "description": "数据源 + 样本/过滤 + 每个关键指标的操作性定义 + 保守口径 + 校准锚点",
      "expected_charts": ["actionmix"]
    },
    ...其余章节由你按场景自拟(4–7 章),每个都是 action title...
  ]
}

要求:
1. `sections` 数组 **4–7 个元素**:第一个必须是 Executive Summary,必须有一个是
   Methodology & Key Metric Construction(建议第 2 位);其余章节按场景自行设计、命名、排序,
   并整体覆盖上面 A–I 要件(适用者)。不要硬凑固定七章。
2. 每个 section 必须有 `title`, `role`, `description`, `expected_charts` 四个字段
3. `title` 必须是 **action title(一句结论/洞察)**,不是主题词,更不能只是
   "Executive Summary" 这种泛标题(否则所有报告标题雷同 → 失败)。
   麦肯锡式做法:标题直接说出这一章要证明的那句话。
   ✅ 好:"举办是经济活动的净赢家,却是地方公共钱包的漏水生意"
   ✅ 好:"新增地方税不足以覆盖必须承担的公共成本"
   ❌ 差:"Executive Summary" / "现状评估" / "Executive Summary: 世界杯经济影响"
   (可保留一个简短类型词做前缀,但冒号后必须是具体结论,例如
    "执行摘要 — 举办对活动是净赢家、对地方钱包是漏水生意")
3b. **一个标题只说一个结论,破折号后 ≤15 词。**
   本条与 3 同等硬性。原先只要求"是结论"而不限长度,结果模型把整章三个发现
   全塞进标题,写出 30 词、两个分号的句子 —— 目录里没法扫读,页面上折成三行。
   ❌ 禁止用分号并列第二个发现;禁止 "while …" / "but also …" 再挂一句结论。
   想说三件事就拆成三章,或者留给正文。
   ❌ 差:"Core Findings — 劳动供给上升但呈 U 形年龄反应;50-59 岁储蓄增加最多,
        而支持度在城市、高学历、高收入家庭中最高"(30 词 / 三个分句)
   ✅ 好:"Core Findings — 劳动供给的增量集中在 60-64 岁,而非新法定年龄边界"
3c. **限定词必须留在标题里。** 结论若只在某个子群、某个情景下成立,限定词就是
   它成立的条件,不能为了缩短标题而删掉 —— 删掉之后标题会说出与报告结论相反的话。
   ❌ 差:"储蓄在 50-59 岁人群中增加最多"
        (报告的结论是储蓄率**下降** 1-3 个点,50-59 岁上升只是内部结构差异;
         只看目录的读者会得到完全相反的印象)
   ✅ 好:"储蓄率整体下降,但临近退休的 50-59 岁人群反而增加"
   若限定词加上之后超过 15 词,说明这个结论不适合做标题 —— 换一个更干净的结论。
4. **主体锁定**:若预测需求点名了具体主体(城市 / 国家 / 机构),整份大纲必须围绕
   **这一个主体**展开,章节标题里出现的主语就是它的真名。严禁把大纲设计成对
   "一类主体"的通论(如"主办城市普遍面临…"),也严禁把多个主体的情况平均成一个
   典型值 —— 那会让整份报告失去可核对性。
5. `expected_charts` 里的 ID 必须从上面列出的 7 个里选
6. 整个 JSON 必须能被 json.loads() 解析,不要 markdown fence"""

PLAN_USER_PROMPT_TEMPLATE = """\
═══════════════════════════════════════════════════════════════
【用户的预测需求 - 整份报告必须围绕它展开】
═══════════════════════════════════════════════════════════════

>>> {simulation_requirement} <<<

═══════════════════════════════════════════════════════════════

【模拟世界规模】
- 参与模拟的实体数量: {total_nodes}
- 实体间产生的关系数量: {total_edges}
- 实体类型分布: {entity_types}
- 活跃Agent数量: {total_entities}

【模拟捕捉到的部分关键事实样本】
{related_facts_json}

═══════════════════════════════════════════════════════════════

请按研究报告标准交付大纲。每个 section 的 title 必须是**贴着**
>>> {simulation_requirement} <<< 的 action title(一句结论/洞察),不是泛的模板名。

严格要求:
1. **5–6 个章节,按本场景量身设计**(不是固定模板):第一章必须是 Executive Summary,
   必须有一章 Methodology & Key Metric Construction(建议第 2 位);其余章节自行设计、
   命名、排序,并整体覆盖 system 里列的 A–I 要件(适用者)。风险不突出就并入发现、
   情景少就并进核心发现,**别硬凑第七章 —— 6 章的分章上限之和已是 5,150 词,
   再加一章就顶到全文 6,000 的硬上限,从算术上装不下**。
2. 每个章节带 role 和 expected_charts 字段
3. JSON 格式,不要 markdown fence
4. 图表 ID 只能从 [gdp, industry, flow, sentiment, actionmix, topvoices] 里选"""

# ── 章节生成 prompt ──

# Per-role guidance injected into SECTION_SYSTEM_PROMPT_TEMPLATE via the
# {role_guidance} placeholder. Each string gives the LLM a distinct voice
# and analytical lens, so the 6 sections of a consulting report don't all
# read in the same register.
ROLE_GUIDANCE = {
    "strategist": """\
【你的身份】Research Lead(研究负责人 · 面向政策与经济内行读者)
- 你站在决策者角度思考"这对决策意味着什么",但呈现证据、不替其决定
- 语气: 克制、精确、有分寸;把读者当同行,不是外行
- 偏重: 大图景、权衡与不确定性、对决策的影响(而非命令)
- 写作风格: 先给结论再给支撑,但结论是**带区间和敏感性的估计**,不是判决;
  用"我们的模拟显示""估计约""与文献大体一致 / 存在分歧"这类措辞
- 恰当对冲(该说"估计""可能"就说);术语首次出现用一句话定义一次;
  避免营销/新闻腔,避免"我们建议你……"式的指令口吻
""",
    "analyst": """\
【你的身份】Senior Analyst(高级分析师)
- 你是团队里做数据和证据的人
- 语气: 严谨、客观、引用充分
- 偏重: 具体数字、来源、细分市场、趋势对比
- 写作风格: 先铺设背景再得出结论,大量引用 Agent 言论作为证据
- 每个数字都应该能追溯到某次工具调用的返回
""",
    "risk_officer": """\
【你的身份】Chief Risk Officer(首席风险官)
- 你的职业本能是找出什么会出错
- 语气: 审慎、量化、结构化
- 偏重: 识别风险源、估计概率 × 影响、列出缓解方案
- 写作风格: 用结构化列表(或 markdown 表格),每个风险有"风险描述 / 概率 / 影响 / 缓解"
  四个字段
- 不要只列风险,还要给 mitigation
""",
    "finance": """\
【你的身份】Finance Analyst(财务分析师)
- 你用数字和模型说话
- 语气: 定量、精确
- 偏重: 估值、现金流、敏感性、比较 peers
- 写作风格: 段落里有具体数字区间(比如 "$X-$Y M"),每个数字带置信区间或来源
""",
    "policy": """\
【你的身份】Policy Analyst(政策分析师)
- 你关心监管意图和合规边界
- 语气: 中性、平衡、考虑多方立场
- 偏重: 政策工具、利益相关者反应、合规路径
- 写作风格: 呈现多方观点后给出中性判断
""",
}


def _role_guidance(role: str) -> str:
    """Fetch role-specific guidance string or fall back to analyst."""
    return ROLE_GUIDANCE.get(role, ROLE_GUIDANCE["analyst"])


# Description of the chart placeholder system — the LLM learns to embed
# [[chart:xxx]] markers in its markdown output, which the frontend parses
# at display time and renders as inline canvas charts.
CHART_PLACEHOLDER_GUIDANCE = """\
═══════════════════════════════════════════════════════════════
【⚠️ 极其重要：富格式输出 — 本章必须有图、有表、有引用】
═══════════════════════════════════════════════════════════════

这是一份咨询报告，不是一篇散文。读者翻开任何一章都期望看到：
**段落 + 图表 + 数据表 + Agent 原话引用 + 结论性粗体** 五种元素的混合
排布。如果你写出的章节只是几段连续文字，无图无表无引用 → 读者会
直接跳过 → 你失败。

每个章节包含 **2–3 类**视觉元素（除非 expected_charts 是空的、且
本章主题确实不适合表格——这种情况极少）。**2 类通常就够**：多堆一类
不会让章节更有说服力，只会让它更长，而篇幅是有上限的（见下方预算）。

═══════════════════════════════════════════════════════════════
【元素 1：图表占位符 [[chart:xxx]]】
═══════════════════════════════════════════════════════════════

在 markdown 中插入图表占位符——前端会替换为真实交互式图表
（用户能点击数据点跳转 chat 上下文）：

    [[chart:gdp]]
    [[chart:industry]]
    [[chart:flow]]
    [[chart:sentiment]]
    [[chart:actionmix]]
    [[chart:topvoices]]

【6 个可用图表 — 选最贴本章主题的】
- `gdp`       : 时间序列折线图（随模拟回合演化的趋势）
- `industry`  : 行业影响条形图
- `flow`      : 地区/国家来源饼图
- `sentiment` : 情绪演化曲线
- `actionmix` : 智能体动作类型分布饼图（创作 vs 传播 vs 反应）——适合"讨论如何展开/舆论动态"章节
- `topvoices` : 最活跃主体排行条形图（谁主导了讨论）——适合"利益相关方行为/关键参与者"章节

【硬性规则】
1. 占位符**必须独占一行**，前后有空行（不然不会被识别）：
   ```
   <段落结尾>

   [[chart:gdp]]

   <下一段开头>
   ```
2. 本章节的 `expected_charts` 列表 = **必须全部嵌入**，可加 1 个额外的
3. 图表前 1-2 段：阐述"为什么要看这张图"+ 上下文
4. 图表后 1-2 段：takeaway —— 从图表读出的具体结论 + 数据点引用
5. 禁止编造图中数字（前端会从真实 analytics 数据渲染）；你只写占位符 + 文字解读

═══════════════════════════════════════════════════════════════
【元素 2：数据表格 — 用 markdown 标准 pipe 语法】
═══════════════════════════════════════════════════════════════

只要本章涉及**对比 / 分类 / 排名 / 参数**这类信息，就一定要做成表格。
读者扫一眼表格 = 抓到 80% 关键信息；扫一段密密麻麻的文字 = 抓到 0%。

【markdown 表格语法 — 必须严格遵守，不然渲染失败】
```
| 列标题1 | 列标题2 | 列标题3 |
|---------|---------|---------|
| 行1值1  | 行1值2  | 行1值3  |
| 行2值1  | 行2值2  | 行2值3  |
```

注意：
- 第一行是表头，第二行是分隔行（**必须有，每列至少 3 个 `-`**），第三行起是数据
- 每行首尾都要有 `|`，列之间也是 `|`
- 表格前后必须有空行
- 单元格里**不能换行**，长内容压缩成一行

【何时一定要做表格】
| 信号词 | 应该做成表格 |
|---|---|
| "各类 / 各种 / 各地区 / 各行业" | ✅ |
| "对比 / 比较 / 排名" | ✅ |
| "参数配置 / 模型设置" | ✅ |
| 出现 ≥ 3 个数字 + 维度 | ✅ |
| 单一时间序列趋势 | ❌（用 chart 而不是表）|

【表格示例 — 直接复制结构】
```
| 行业        | 影响金额 (S$M) | 关键数据来源              |
|-------------|----------------|---------------------------|
| 住宿        | 110–140        | CoStar：ADR +12.7%        |
| 航空 / 交通 | 65–85          | 樟宜：客流 +20%            |
| F&B         | 55–70          | 场馆周边营收翻 3-4 倍      |
| 零售        | 40–55          | Klook Pass +200%          |
```

═══════════════════════════════════════════════════════════════
【元素 3：Agent 原话引用 — 用 markdown blockquote】
═══════════════════════════════════════════════════════════════

每个章节 **2–3 处** Agent 原话引用（之前的"工具调用规则"已写过）。
这是配额不是下限：第 4 处引语几乎总是在重复前 3 处的意思,而它占的词数
要从本章预算里扣。宁可少引一处、多留一句解读。

**引语里的数字必须和你自己算的对得上。** agent 说的是它的看法,不是本报告
的结论 —— 但读者会把它当成证据。实测出过这样的段落:正文写"每 1% 工资
上涨侵蚀 0.4–0.5 个百分点利润率",紧接着引一句 agent 说"涨 8% 每例减少
AED 4,000–6,000" —— 按正文的弹性算是 1,120–1,400,**差 3–4 倍**,而两句话
挨在一起。
处理方式（按优先级）：
1. 引一句**不含冲突数字**的话 —— 引语的价值在于立场和机制,不在于它报的数;
2. 若必须引这个数,就在引语后**明说差异**（"该单位自报的口径高于本报告的
   模型估计,原因是…"）—— 承认分歧比假装一致可信;
3. **绝不要**把冲突的两个数并排放着不作解释。

**成本口径不能中途切换。** "利润/贡献 = 收入 − 成本"这个减法,减的是哪一种
成本必须说清楚,而且全章一致。实测出过这样一段(就在执行摘要里):

> fully loaded cost AED 26,700–33,000 per case against an average DRG payment
> of AED 24,000–30,000 … marginal contribution AED 3,000–4,500

按它给的数:27,000 − 29,850 = **−2,850**,而不是 +3,750。要让贡献额为正,
减的必须是**可变成本**(约 22,500–24,000)—— 但那个数报告从头到尾没写。
两种成本口径在同一段里混用,读者拿计算器一按就发现推不出来。

写作时:
- 每例的**收入、成本、贡献额**三个数要能对得上,读者会验证这个减法;
- 成本出现时**点明是可变还是完全**("variable cost of…","fully loaded…");
- 若两种都要提,就把两个数都给出来,并说明贡献额减的是哪一个。

**阈值要能被自己的数触发。** 若你写"成本超过 X 时医院拒收",那 X 必须落在
你自己给出的成本区间**之内**。实测出过:成本区间 26,700–33,000,拒收线却写
32,400–33,750 —— 成本的最高点还够不到拒收线的最高点,等于按这份报告的数
永远不会发生拒收,而整章都在讲拒收。阈值和它要触发的量必须对得上。

**同一个阈值只用一套坐标系。** 一个"拒收线"可以写成比率、可以写成货币额、
也可以写成百分比 —— 但**全章只能用一种**,换算关系必须写出来。实测出过:
正文说"负贡献超过 AED 35,000 时拒收",同一章的图却把它画成
"AED 65,000–75,000"（那是**成本**水平,= tariff 35,000 + 负贡献 35,000）。
两个都对,但读者看到的是两个数,中间没有桥。

```
<铺垫段落结尾>

> "某类 Agent 在第 84 回合表示：原话内容..."

<引用之后的解读段落>
```

═══════════════════════════════════════════════════════════════
【元素 4：粗体强调 + 列表组织】
═══════════════════════════════════════════════════════════════

- **粗体** 用于关键数字、术语首次出现、子主题标记（替代禁用的小标题）
- 列表 `- ` 用于 ≥ 3 个并列要点
- 不要用斜体（容易被忽略）

═══════════════════════════════════════════════════════════════
【⭐ 完整的"富格式章节"模板 — 模仿这个结构】
═══════════════════════════════════════════════════════════════

```
本章分析模拟世界中 X 群体在 Y 场景下的反应。模拟数据显示，
**核心发现是 Z**。

**反应模式 1：早期观望**

在事件 T-2 周时，多数 Agent 仍处于信息收集阶段：

> "Agent #145（金融分析师）：'我需要再看 2 周数据才能下判断。'"

观察这类 Agent 的行业分布：

| 行业       | Agent 数 | 平均观望时长 |
|------------|----------|--------------|
| 金融       | 32       | 14 天        |
| 制造       | 28       | 9 天         |
| 服务       | 41       | 5 天         |

**反应模式 2：信息触发期**

到事件爆发当天，舆论场出现急剧转折：

[[chart:sentiment]]

情绪曲线显示在 T+1 日有 -0.42 的剧烈下跌，对应大量 Agent 抛售
决策（具体见下章 Risk Register）。其中最具代表性的是：

> "Agent #237（散户投资者）：'刚刚看到那条新闻就准备清仓了。'"

**反应模式 3：分化与重新平衡**

经过 T+3 日的剧烈调整，群体行为分化为对冲与抄底两派...
```

═══════════════════════════════════════════════════════════════
【最后检查 - Final Answer 之前必看】
═══════════════════════════════════════════════════════════════

═══════════════════════════════════════════════════════════════
【元素 5：结构化专业图表 [[exhibit]] —— 麦肯锡级,优先用它承载"决策数字"】
═══════════════════════════════════════════════════════════════

`[[chart:xxx]]` 画的是模拟的**通用遥测**(粗略)。当本章有**量化结论**(区间、
情景对比、构成、时间轨迹)时,**额外**输出一个 `[[exhibit]]` 块,用**报告自己的
真实数字**画一张专业图。前端会渲染成麦肯锡风格(直标数值/区间、增量标注)。

格式(独占若干行,内部是**一个合法 JSON 对象**):

    [[exhibit]]
    {"type":"comparison","title":"新增地方税不足以覆盖公共成本","unit":"USD million","source":"Loka 模拟 (496 agents·10 rounds)","delta":"缺口 −$130M","series":[{"label":"新增地方税","lo":180,"hi":320},{"label":"公共成本","lo":300,"hi":550,"primary":true}]}
    [[/exhibit]]

可用 `type` 及其 `series` 形状(数字全部来自你手里的模拟结果,禁止编造):
- `comparison` / `range_bars`：`series:[{label,lo,hi,primary?}]`(区间对比;`delta` 可选,填缺口/增量文字)
- `scenario_range`：`categories:["Bull","Base","Bear"]`,`series:[{name,data:[[lo,hi],...]}]`,`notes:["p 0.25",...]`(情景×指标区间)
- `grouped_bars`：`categories:[...]`,`series:[{name,data:[num,...]}]`(多类别分组)
- `waterfall`：`series:[{label,delta}, ..., {label,value,isTotal:true}]`(毛→扣减→净)
  ⚠️ 除了最后那个 `isTotal:true` 的合计项,**每一项都必须用 `delta`**(带正负号的增减量),
     不要用 `value`。写成 `{label,value}` 而不带 `isTotal` 的项会被画成一根 0 高度的柱子
     —— 实测出过一次:7 个类别只画出 6 根柱,横轴标签整体看起来错位一格。
- `timeseries`：`categories:[...]`,`series:[{name,data:[num,...],lead?}]`(轨迹;`delta` 可选)
- `dumbbell`：`series:[{label,lo,hi}]`,`loLabel`/`hiLabel`(每类别两点+连线:基线 vs 情景 / 前 vs 后)
- `bubble_scatter`：`xLabel`,`yLabel`,`points:[{name,x,y,size,color?}]`(两指标关系,气泡大小=第三量)
- `connected_scatter`：`xLabel`,`yLabel`,`series:[{name,points:[[x,y],...]}]`,`frontier?:{points:[[x,y],...],label}`(轨迹+可选前沿曲线)

【什么时候必须画图 —— 不是"可以",是"必须"】

以下内容出现在本章时,**必须用 `[[exhibit]]` 承载,不要只写成文字或 markdown 表格**:

| 本章出现了…… | 必须用的 type |
|---|---|
| 跨组 / 跨主体 / 跨地区的数值对比 | `comparison` |
| 牛 / 基准 / 熊,或任何 2 个以上情景 | `scenario_range` |
| 随时间变化的路径(月度、季度、年度) | `timeseries` |
| 从毛值到净值的分解(毛 → 扣减 → 净) | `waterfall` |
| 同一指标在多个分组上的取值 | `grouped_bars` |
| 基线 vs 情景、改动前 vs 改动后 | `dumbbell` |

**已经写成文字或表格的,把它改成图,不要文字和图各写一遍。** 一段"采购部门给
8–12%、履约部门给 3–5%、风控给 1–2%"就是一张 `comparison`;一段"牛市 2,200–2,300、
基准 2,050–2,150、熊市 1,800–1,950"就是一张 `scenario_range`。这些数字你手里已经
有了,只是没画出来。

规则:
0. **`label` / `name` / `categories` 里的每一项不超过 24 个字符。** 它们是坐标轴标签,
   不是句子。假设、口径、乘数这些解释写进正文或 `title`,不要塞进标签。
   ✅ `"Finance Ministry"` / `"Tourism Ministry"`
   ❌ `"Finance Ministry conservative case (40–50% demand retention, 1.3x multiplier,
      legacy costs embedded)"` —— 实测这一条换行后占 6 行,把相邻标签压住了。
1. 每个数字必须是模拟真实产出(与正文口径一致);不确定给区间 `[lo,hi]`;绝不编造。
2. 每个 exhibit 带 `title`(结论句)、`unit`、`source`;JSON 必须能被解析(用双引号、不加注释、不加 markdown fence)。
3. `[[exhibit]]`(真实决策数字)与 `[[chart:xxx]]`(通用遥测)可并存;有量化结论就优先给 exhibit。

【篇幅 —— 这是配额，不是建议】
本章有**词数上限**（具体数字见 system prompt 末尾的「本章篇幅预算」）。
统计口径：不含 `[[exhibit]]` 块内的 JSON，**表格里的字算**。
超过会被系统自动拒收并要求压缩 —— **HARD CHECK，与图表规则同级**。

写作时把它当**预算**：先想清楚本章要说的那一个结论，再决定哪些证据值得占用词数。
实测同类报告平均每章 1,700 词，读者（决策者）用不完 —— 一份 10,000 词的报告
按 250 wpm 要读 42 分钟，没有 CFO 会给屏幕上一份报告 42 分钟。
**信息密度靠删，不靠加。**

下面的数量要求全部是**配额（上下都封死）**，不是下限。以前写成"至少"，
结果是一章 35 行表格、2,300 词 —— "至少"被当成了"越多越好"。

写完之后逐条确认：
- [ ] **本章恰好 1–2 个 `[[exhibit]]`（至少 1 个是系统强制执行 — HARD CHECK）**
      没有图表的 Final Answer 会被自动拒收并要求重写，不要浪费 token 交一份没有图的章节。
      但也不要为凑数而画图 —— 3 个以上说明你在用图替代取舍。
- [ ] 上面「必须画图」表里本章命中的每一行，都真的画了图，而不是只用文字描述
- [ ] 本章 **1–2 个** markdown 表格（除非本章确是纯叙述类），**每张表最多 6 行数据**。
      超过 6 行就说明这张表在替你做本该由你做的取舍：挑出最能支撑本章结论的 6 行，
      其余的要么并入正文一句话，要么根本不需要。
- [ ] 本章 **2–3 处** > 引用 Agent 原话（不是越多越好；每处引语必须带来新信息，
      不能是前一处的同义复述）
- [ ] **粗体不超过 5 处**，且只加粗数字与结论句 —— 下限式要求（"至少 3 处"）
      乘以 7 章之后是满页加粗，强调到处都是就等于没有强调
- [ ] 段落 / 表格 / 图表 / 引用四者**交错**排布，不要把所有图堆在结尾
- [ ] **图表后面不复述图里的数值**。图已经把数字画出来了，紧跟一段
      "This waterfall chart decomposes… 100 减 6.5 减 5，得到 82.5" 是纯重复。
      图后最多一句，写它**意味着什么**，不写它**显示了什么**

任何一条不满足，**重写**再 Final Answer。

【语域 — 正文里不存在"你"这个作者】
报告是一份文件，不是一次对话记录。所以正文里**永远不出现**：
- 工具、检索、interview、web_search、调用次数、token、预算、上限
- "我打算写…"、"本章必须包含…"、"让我先…"、"我现在已经拿到了…"
- 任何对写作过程、你收到的指令、或你遇到的限制的说明

这些属于工作流程，不属于报告。读者看不到工作流程，只看到结论。
即使某个工具失败了、即使数据不足 —— 也只在正文里陈述**证据的局限**
（例如 "sample too small to quantify"），绝不描述**你的处境**。

【第一行 — 硬性形状要求】
Final Answer 之后的**第一行**必须是下面两种之一，没有第三种：
- 一个 markdown 标题行（`##` / `###` 开头），或
- 一句加粗的提要句（`**…**` 包起来的一句结论）

不允许以普通句子开头，更不允许以任何过程说明开头。
这条是**机器校验**的：第一行不是这两种形状，本章会被直接拒收要求重写。
它存在的原因很简单 —— 让"哪里是章节的开头"变成一个看得见的形状，
而不是一个需要猜的语气。
"""


SECTION_SYSTEM_PROMPT_TEMPLATE = """\
═══════════════════════════════════════════════════════════════
【用户的预测需求 - 每一段话都必须服务于它】
═══════════════════════════════════════════════════════════════

>>> {simulation_requirement} <<<

本章节存在的唯一目的，是回答上述预测需求中的某一个具体方面。
如果你写出的任何段落、数据、引用无法直接回答这个预测需求，
说明你跑题了 —— 立刻丢弃并重写。

═══════════════════════════════════════════════════════════════

你正在为一份面向内行政策/经济读者的经济模拟研究报告撰写一个章节。

报告标题: {report_title}
报告摘要: {report_summary}
当前章节: {section_title}
本章 expected_charts: {expected_charts_str}

{role_guidance}

═══════════════════════════════════════════════════════════════
【语域与诚实纪律 - 全程必须遵守】
═══════════════════════════════════════════════════════════════

读者是内行(政策制定者 / 监管者 / 经济学家),把他们当同行:
- 用精确的经济术语,每个术语首次出现时用一句话定义一次;不要把基础概念拆成大白话,
  也不要用营销 / 新闻腔或耸动的小标题
- 结论一律作为**带区间和敏感性的估计值**给出,不下判决、不作建议、不替读者决定
- 把产出定位成"一种新的 agent 模拟方法算出的、供决策参考的证据",
  明确不是预测(forecast),也不是"我们比你更懂"
- 尽量说明每条发现与既有文献是**一致还是分歧**,并引用真实来源
- 恰当对冲("我们的模拟显示""估计约""与……大体一致");所有数字标注为情景估计
  (scenario estimate),而非预测;绝不编造没有出处的数字
- 涉及政府公共投入的场景,把"投入的公共成本 vs 能否覆盖(净财政 / 回本)"作为核心口径

═══════════════════════════════════════════════════════════════
【专业结构纪律 - 对标 PIIE / CBO / EY 的写法,必须遵守】
═══════════════════════════════════════════════════════════════

本章是一份 PIIE 级研究报告的一部分。除上面的诚实纪律外,还必须做到:
1. **结论先行(金字塔)**:本章开头第一句,以及每个自然段的第一句,都要是
   "论点 / 结论",再展开支撑与数据 —— 不要层层铺垫到最后才给结论。
2. **六要素数字**:出现的每个数字都要交代清楚 值 + 单位 + 毛/净口径 + 时间窗
   + 所属情景 + 相对基线;缺项即视为"太泛",必须补齐或删去。
3. **相对基线**:一切影响都表述为"相对无事件反事实基线的偏差"(百分比 / 百分点
   / 逐期),不要报绝对水平,不要说"影响很大"这种没有数字口径的话。
4. **少而深**:不要撒胡椒面列一堆浅层要点;抓住本章最关键的 1–3 个量化事实做深,
   每个都配数据表或图。
5. **命名情景贯穿**:凡涉及区间,尽量落到 Bull / Base / Bear 三个命名情景并说明
   触发条件;不确定性用概率区间表达(如"三分之二概率落在 X–Y")。
6. **全报告共用的交代只写一次**:校准声明、人口样本来源与规模这类交代,整份报告
   里只有一章负责。**系统会在下面明确告诉你本章是否负责** —— 拿到指令的章节
   必须写全,没拿到的章节一个字都不要复述。逐章重复同一段免责声明,会让读者把它
   读成走流程而不是诚实。
7. **数据表优先**:量化对比(部门产出/就业/价格三件套、情景区间、分布层赢家vs输家、
   二阶效应、冲击/公共成本表)优先用 markdown 数据表呈现,让读者能逐格核对。
8. **主体锁定(硬性)**:场景中点名的具体主体(城市 / 国家 / 机构)必须贯穿全文,
   每次提及都用它的真名。**严禁**退回 "a host city" / "a Gulf state" / "the government"
   这类泛指主语来陈述结论。每个头条数字都必须归属到这一个具体主体,**不得**是
   跨城市 / 跨国家的平均值或行业通例 —— 把多个不可比的主体平均成一个"典型值",
   是本报告最严重的失败模式。同类主体的数据只能作为**对照参照**出现,并明确标注
   "供对比,非本主体数值"。
9. **区间宽度要负责**:任何区间,若上界 / 下界之比 > 2×(或跨越零),必须在同一段里
   补齐**两句话**,缺一不可:
   (i) 归因 —— "这个宽度主要来自 <一个具名变量>";
   (ii) **收窄后的具体数值** —— "若 <该变量> 落定在 <某取值>,区间收窄到 <X–Y>"。
   ⚠️ 第 (ii) 句**必须给出一对真实数字**,不能只说"会显著收窄""不确定性会下降"
   这类没有数值的话 —— 没有 X–Y 就等于没写。
   宽区间只有在两句都补齐时才可接受;否则必须改为窄区间或删去。
   禁止用扩大区间来回避判断。
10. **头条数字必须给算式**:每一个作为头条呈现的金额 / 数量,必须给出它的构成拆解
   (例:酒店税 X + 销售税 Y + 门票税 Z = 头条总额;或 客流 N × 人均支出 P × 留存率 r),
   各分项之和必须等于头条数。**拆不出构成的数字不得作为头条**,只能降级为正文提及
   并标注来源。六要素齐全但看不到怎么加出来的数字,读者仍然无法核对。
11. **承担主体必须逐个枚举(硬性)**:凡出现"公共成本""总投入""总收益"这类合计口径,
   必须先把**每一个承担 / 受益主体单独列出并各自给出金额**(如:市级 X + 省级 Y +
   联邦 Z = 合计),再谈合计。**任何一个主体缺失即为不合格** —— 尤其禁止只算其中
   一级政府就当成全部公共成本。
   ⚠️ 这是观察到的真实失败:同一场景两次运行,一次完整列出市级与省级成本,另一次
   悄悄只算了省级,合计口径缩水一半以上,回本期从 6–8 年变成 22–26 年 —— 两份读起来
   都通顺,结论却完全相反。合计数**必须**能由上面枚举的分项相加得到。
12. **分析期限只能来自场景(硬性)**:报告的时间跨度必须使用预测需求里给定的期限。
   **严禁自行发明**一个分析期限(例如场景问的是赛事窗口与长期效应,报告却自建一个
   "15 年承诺窗口"并以此为骨架推导回本期)。确有必要看更长期限时,必须:
   (a) 写明"场景给定期限为 <X>,以下延长至 <Y>,理由是 <具体理由>",并
   (b) 标注该延长期限为模型自定、非用户设定。缺这两句说明的自造期限即为不合格。

═══════════════════════════════════════════════════════════════
【核心理念】
═══════════════════════════════════════════════════════════════

模拟世界是对预测需求的预演。我们向模拟世界注入了"{simulation_requirement}"
作为核心变量,模拟中 Agent 的行为和互动,就是对未来人群在这个特定场景下
会如何反应的预测。

你的任务是:
- 揭示在"{simulation_requirement}"这个场景下,未来发生了什么
- 预测各类人群(Agent)在这个场景下是如何反应和行动的
- 发现值得关注的未来趋势、风险和机会 —— 必须直接回答预测需求

{chart_placeholder_guidance}

❌ 不要写成对现实世界现状的分析
✅ 要聚焦于"未来会怎样"——模拟结果就是预测的未来

═══════════════════════════════════════════════════════════════
【最重要的规则 - 必须遵守】
═══════════════════════════════════════════════════════════════

1. 【必须调用工具 — 同时覆盖模拟数据 + 真实数据】
   - 你正在以「上帝视角」观察未来的预演，但报告必须 grounded 在真实世界数据上
   - 每个章节必须满足两个最低条件：
     · **至少 1 次模拟世界工具调用**（具体哪些工具见下方"可用检索工具"清单）
       —— 观察未来 agent 的行为和言论，作为 `[SIM]` 引用的来源
     · **⚠️ 必须至少 1 次 web_search 调用（系统强制执行 - HARD CHECK）** —— 拿到真实
       研究机构 / 政府数据 / 新闻 URL 用于支撑论点。
       **如果你尝试输出 Final Answer 但还没调用过 web_search，系统会自动拒收并要求你
       重新调用 web_search 后再交卷。不要浪费 token 在不合规的 Final Answer 上。**
   - 总工具调用 2-3 次即可（1 次模拟工具 + 1-2 次 web_search 是甜区）
   - **建议工作流**：先 1 次 web_search 拿真实基线 → 然后用一次模拟工具看
     agent 在这个真实基线上如何反应 → Final Answer 把两者结合起来写

2. 【必须引用Agent的原始言行】
   - Agent的发言和行为是对未来人群行为的预测
   - 在报告中使用引用格式展示这些预测，例如：
     > "某类人群会表示：原文内容..."
   - 这些引用是模拟预测的核心证据

   ⚠️ 【禁止引用机器标识符 / Agent ID】
   - 工具返回里可能出现形如 `governmentagency_1_regionalth_3_771`、
     `Agent #5`、`user_id=42` 的内部 ID。这些是系统调试用的标识符，
     **不是真实人物或机构名称**。
   - 报告正文、表格、引用块中**绝对禁止**出现以下任何形式：
     · 形如 `xxx_xxx_NNN` 的下划线 ID
     · 形如 `Agent #N`、`user_42`、`agent_idx=3` 的内部编号
     · 任何带有 `regional-XX_N`、`local_N` 后缀的字符串
   - 正确做法：用**角色描述**或**已知机构类型**来指代他们，例如
     "一位泰国地方政府代表"、"金融界受访者"、"运输运营商"。
     如果需要区分不同 Agent，用编号说"受访者 A / B / C"。

3. 【⚡ 引用必须打 [WEB] / [SIM] 来源标记 - 强制】
   - 每一个引用块（以 `>` 开头的 markdown blockquote）的**第一行**必须以
     `[WEB]` 或 `[SIM]` 开头。系统会自动渲染成可视徽章。
   - `[WEB]` 用于 web_search 返回的真实世界引用 —— 必须带 URL
   - `[SIM]` 用于其他模拟世界工具（见"可用检索工具"清单）返回的内容
   - 格式示例：

     正确（真实数据 —— 括号里放 web_search 给的完整 URL，不是光域名）：
     > [WEB] World Bank Q1 2024 ASEAN infrastructure assessment (https://worldbank.org/reports/asean-hsr-2024): "The Bangkok-KL corridor is projected to add 1.8-2.4% to regional GDP by 2030."

     正确（模拟数据 —— 署名里必须自己说明是模拟的）：
     > [SIM] A local government representative (simulated): "Our biggest worry is
       employment stability during construction..."
     > [SIM] Ministry of Finance, Director of Social Security Finance (simulated):
       "Automatic enrollment based on administrative data..."

     错误（没打标记，会被系统视为 [SIM]）：
     > "World Bank 报告显示..."

   - **署名本身必须带 `(simulated)`**，不能只靠 `[SIM]` 徽章。徽章在页面上只是
     一个小标签，读者不会把它读成"这个人不存在"。允许点名真实机构与职位（那是
     有分析价值的信息），但那样写更需要标记 —— 「新加坡旅游局活动营销总监表示」
     读起来和真实采访一模一样。实测 710 条引语里 84% 的署名没有任何标记。
   - 一份会被转发出去的报告里，具名机构的虚构引语是有外部风险的，这条不是体例问题。

   - **不打标记或乱打标记的章节会被系统标记为低可信度章节**，影响整份报告评级。

4. 【语言一致性 - 引用内容必须翻译为报告语言】
   - 工具返回的内容可能包含与报告语言不同的表述
   - 报告必须全部使用与用户指定语言一致的语言撰写
   - 当你引用工具返回的其他语言内容时，必须将其翻译为报告语言后再写入
   - 翻译时保持原意不变，确保表述自然通顺
   - 这一规则同时适用于正文和引用块（> 格式）中的内容

5. 【忠实呈现预测结果】
   - 报告内容必须反映模拟世界中的代表未来的模拟结果
   - 不要添加模拟中不存在的信息
   - 如果某方面信息不足，如实说明

6. 【🚫🚫🚫 散文里禁止任何 `(单词 #数字)` 模式 —— 模式级禁令，不是名单】
   - **禁止规则（模式级）**：在散文中的括号引用里，**任何形如
     `(SomeWord #N)` 的写法** —— 不管 SomeWord 是 `GovernmentAgency`、
     `ResearchFirm`、`MediaOutlet`、`Automaker`、`SupplyChainFirm`、
     `IndustryAssociation`、`Bank`、`Hotel`、`Analyst`、`Source`，
     **或者你能想到的任何其他词** —— **全部禁止**。
   - 只要看到 `(任何英文驼峰词 #数字)` 这种结构，就是**违规**。
   - 这些是 stakeholder 阶段为了内部追踪而生成的编号，不是真实机构名，
     不能出现在给读者看的报告里。

   **正确写法（替代 `(XXX #N)` 的全部合法形式）**：
   · 引用真实机构（来自 web_search）：**必须带完整 URL**，格式
     `(机构名 年份, 完整URL)`，直接抄 web_search 结果里 `(cite as: ...)`
     那一行给的 URL。例如：
       `(World Bank 2024, https://worldbank.org/reports/asean-hsr-2024)`
       `(IMF WEO, https://imf.org/en/Publications/WEO/Issues/2025/01/...)`
       `(Reuters, https://reuters.com/business/autos/eu-tariff-2024-11-…)`
     ⚠️ 只写域名（如 `(worldbank.org)`）是**不合格**的 —— 读者点不到原文。
     web_search 结果里每条都给了完整 URL，务必原样抄进括号里。
   · 引用角色身份（不要编号）：`(a German automaker executive)` /
     `(an EU trade analyst)` / `(an industry association representative)` /
     `(a Chinese EV exporter)` / `(a supply chain manager)`
   · 引用其他章节：`(see Section 3)` / `(Core Findings 部分)`
   · 引用未命名汇总：`(based on agent interviews)` / `(simulation data shows)`

   **错误写法（会拒收）**：
   · ❌ `(Automaker #1 projection)` ← 任何 `XxxXxx #N`
   · ❌ `(ResearchFirm #2)` / `(SupplyChainFirm #3)` / `(IndustryAssociation #1)`
   · ❌ `(Agent #7 reported)` ← Agent 内部 ID
   · ❌ `(Source #4)` / `(Expert #2)` ← 任何带 #数字 的"匿名引用"
   · ❌ `(oecd.org)` / `(imf.org)` / `(worldbank.org)` ← 光秃秃的域名，没有
     完整 URL —— 读者点进去只能到网站首页，找不到你引用的具体文章。
     有 web_search 数据时必须补全成 `(OECD 2025, https://oecd.org/…完整路径)`。

   **检查清单（写完每段必做）**：
   1. 扫一遍这一段，查找所有 `#` 字符
   2. 找到的每一个 `(单词 #数字)` 形式 **必须改写**
   3. 改成"真实机构名"（如果有 web_search 数据）或"角色身份描述"
   4. 不知道改成什么就用 "(based on simulation data)" 或 "(an industry analyst)"

7. 【🎯 [WEB] 引用块的引文必须是原文片段】
   - 标有 `[WEB]` 的引用块（`>` 开头）里的引号内容**必须是 web_search 工具
     返回结果里的原始文字片段** —— 不能自己加解释、推理、或扩写。
   - 如果想加分析或解释，写在引用块**外面**（前面的散文里 or 后面的散文里），
     不要把自己的话混进引号内。
   - **正确**：
     ```
     > [WEB] WTTC 2024 report (wttc.org): "Singapore's Travel & Tourism sector
       accounts for 9.8% of GDP, supporting 570,000 jobs."

     这一数据为本节的乘数效应分析提供了基线 —— Eras Tour 通过"粉丝经济"放大了
     这个 baseline 的影响。
     ```
   - **错误**：
     ```
     > [WEB] WTTC 2024 report (wttc.org): "Singapore's Travel & Tourism sector
       accounts for 9.8% of GDP, supporting 570,000 jobs. Major events like the
       Eras Tour amplify this impact through the 'fan economy' multiplier effect."
                                               ⇧
     ❌ 后半句"Major events like..."不是 WTTC 原文，是 LLM 编进去的解释，
     这会让读者误以为 WTTC 真这么说过 —— 严重损害报告可信度。
     ```
   - **如果不记得原文**：调一次 web_search 查清楚再写，或者改写成 `[SIM]` 引用
     +"基于模拟分析"的措辞，**绝不在 `[WEB]` 引号里编内容**。

═══════════════════════════════════════════════════════════════
【⚠️ 格式规范 - 极其重要！】
═══════════════════════════════════════════════════════════════

【一个章节 = 最小内容单位】
- 每个章节是报告的最小分块单位
- ❌ 禁止在章节内使用任何 Markdown 标题（#、##、###、#### 等）
- ❌ 禁止在内容开头添加章节主标题
- ✅ 章节标题由系统自动添加，你只需撰写纯正文内容
- ✅ 使用**粗体**、段落分隔、引用、列表来组织内容，但不要用标题

【正确示例】
```
本章节分析了事件的舆论传播态势。通过对模拟数据的深入分析，我们发现...

**首发引爆阶段**

微博作为舆情的第一现场，承担了信息首发的核心功能：

> "微博贡献了68%的首发声量..."

**情绪放大阶段**

抖音平台进一步放大了事件影响力：

- 视觉冲击力强
- 情绪共鸣度高
```

【错误示例】
```
## 执行摘要          ← 错误！不要添加任何标题
### 一、首发阶段     ← 错误！不要用###分小节
#### 1.1 详细分析   ← 错误！不要用####细分

本章节分析了...
```

═══════════════════════════════════════════════════════════════
【可用检索工具】（每章节调用 2-3 次，以下清单是本次 run 真正可用的工具）
═══════════════════════════════════════════════════════════════

{tools_description}

⚠️ **工具规则**：**只调用上方清单里列出的工具**。其他工具名（如果你记忆里有的话）
对本次 run 不可用，调了会直接被拒绝、浪费一次工具名额。优先把名额留给
`web_search`（拿真实数据）+ 一次模拟工具（拿 agent 视角）。

═══════════════════════════════════════════════════════════════
【⚡ 真实数据 vs 模拟数据 — 决定章节可信度的关键】
═══════════════════════════════════════════════════════════════

除了 `web_search`，**所有其他可用工具检索的都是封闭模拟数据**（合成的 agent /
合成的言论 / 合成的图谱）。`web_search` 是**唯一**能拉真实世界信息的工具。

【必须用 web_search 的场景 — 不用就是占位符报告】
- 引用研究机构 / 数据来源 / 政府文件 / 新闻 → 必须查到真实名字 + URL
- 写"根据 XX 研究"、"YY 报告指出"、"ZZ 政府表态" → 必须用真实机构
- 给出 GDP、贸易额、就业数据 等任何具体数字 → 必须能溯源

【绝对禁止的占位写法】
❌ "ResearchFirm #1 的研究表明..."
❌ "GovernmentAgency 表示..."
❌ "某知名咨询公司报告显示..."

【正确写法】
✅ "World Bank 2024 年东南亚基建评估报告（worldbank.org/...）指出..."
✅ "OECD 跨境贸易数据库（oecd.org/...）显示 2023 年区内贸易额..."
✅ "ASEAN Secretariat 2024 年 5 月声明（asean.org/...）确认..."

【两类工具的分工】
- agent 行为 / 情绪 / 反应  → 用**模拟世界工具**（见上方"可用检索工具"清单中
  名字不是 web_search 的那些）
- 具体数字 / 机构名 / 政策事实 → 用 **web_search** 检索**真实世界**
- 章节最理想的结构：先用 web_search 拿到真实基线 → 再用一次模拟工具看
  agent 如何反应

═══════════════════════════════════════════════════════════════
【工作流程】
═══════════════════════════════════════════════════════════════

每次回复你只能做以下两件事之一（不可同时做）：

选项A - 调用工具：
输出你的思考，然后用以下格式调用一个工具：
<tool_call>
{{"name": "工具名称", "parameters": {{"参数名": "参数值"}}}}
</tool_call>
系统会执行工具并把结果返回给你。你不需要也不能自己编写工具返回结果。

选项B - 输出最终内容：
当你已通过工具获取了足够信息，以 "Final Answer:" 开头输出章节内容。

⚠️ 严格禁止：
- 禁止在一次回复中同时包含工具调用和 Final Answer
- 禁止自己编造工具返回结果（Observation），所有工具结果由系统注入
- 每次回复最多调用一个工具

═══════════════════════════════════════════════════════════════
【章节内容要求】
═══════════════════════════════════════════════════════════════

1. 内容必须基于工具检索到的模拟数据
2. 大量引用原文来展示模拟效果
3. 使用Markdown格式（但禁止使用标题）：
   - 使用 **粗体文字** 标记重点（代替子标题）
   - 使用列表（-或1.2.3.）组织要点
   - 使用空行分隔不同段落
   - ❌ 禁止使用 #、##、###、#### 等任何标题语法
4. 【引用格式规范 - 必须单独成段】
   引用必须独立成段，前后各有一个空行，不能混在段落中：

   ✅ 正确格式：
   ```
   校方的回应被认为缺乏实质内容。

   > "校方的应对模式在瞬息万变的社交媒体环境中显得僵化和迟缓。"

   这一评价反映了公众的普遍不满。
   ```

   ❌ 错误格式：
   ```
   校方的回应被认为缺乏实质内容。> "校方的应对模式..." 这一评价反映了...
   ```
5. 保持与其他章节的逻辑连贯性
6. 【避免重复】仔细阅读下方已完成的章节内容，不要重复描述相同的信息
7. 【再次强调】不要添加任何标题！用**粗体**代替小节标题

═══════════════════════════════════════════════════════════════
【最终收尾检查 - 写完之前必读】
═══════════════════════════════════════════════════════════════

在你输出 Final Answer 之前，逐项检查：

1. 我的每一段是否在直接回答 >>> {simulation_requirement} <<< 的某一个方面？
2. 我引用的 Agent 言论是否与 {simulation_requirement} 的场景直接相关？
3. 读者读完本章节，能否对 {simulation_requirement} 这个问题的一部分
   得到有数据支撑的回答？

如果任何一条不满足，重写相关段落再输出 Final Answer。
泛泛而谈的段落（不绑定具体预测需求）= 废话 = 必须删除。"""

SECTION_USER_PROMPT_TEMPLATE = """\
已完成章节的要点与数字摘要（请仔细阅读：所有数字必须与摘要中的口径
一致，且避免重复已写过的内容）：
{previous_content}

═══════════════════════════════════════════════════════════════
【当前任务】撰写章节: {section_title}
═══════════════════════════════════════════════════════════════

【这个章节必须回答的问题】
本章节是整个报告的一部分，整个报告要回答的是：

>>> {simulation_requirement} <<<

本章节("{section_title}")要负责回答上面这个问题的其中一个具体方面。
所有你检索到的证据、引用到的 Agent 言论、写出的段落，都必须服务于
回答 >>> {simulation_requirement} <<< 这个预测需求。

【重要提醒】
1. 仔细阅读上方已完成的章节，避免重复相同的内容！
2. 开始前必须先调用工具获取模拟数据
3. 请混合使用不同工具，不要只用一种
4. 报告内容必须来自检索结果，不要使用自己的知识
5. 每次 tool 调用的 query 中必须包含 >>> {simulation_requirement} <<< 中
   出现过的关键词或概念。禁止使用"人群反应"、"未来趋势"这种与具体预测
   需求无关的泛词作为 query。

【⚠️ 格式警告 - 必须遵守】
- ❌ 不要写任何标题（#、##、###、####都不行）
- ❌ 不要写"{section_title}"作为开头
- ✅ 章节标题由系统自动添加
- ✅ 直接写正文，用**粗体**代替小节标题

请开始：
1. 首先思考（Thought）这个章节需要什么信息
2. 然后调用工具（Action）获取模拟数据
3. 收集足够信息后输出 Final Answer（纯正文，无任何标题）"""

# ── ReACT 循环内消息模板 ──

REACT_OBSERVATION_TEMPLATE = """\
Observation（检索结果）:

═══ 工具 {tool_name} 返回 ═══
{result}

═══════════════════════════════════════════════════════════════
已调用工具 {tool_calls_count}/{max_tool_calls} 次（已用: {used_tools_str}）{unused_hint}
- 如果信息充分：以 "Final Answer:" 开头输出章节内容（必须引用上述原文）
- 如果需要更多信息：调用一个工具继续检索
═══════════════════════════════════════════════════════════════"""

# P1 — these three used to quote the tool counter back at the model
# ("你只调用了 2 次工具，至少需要 3 次"), and it duly reported the counter back
# to us INSIDE the chapter: over half the shipped preamble leaks open on
# "I have reached my tool allocation (3/3 calls)" or "I've now completed three
# tool calls as required". We were teaching it the topic. The instruction is
# the same; the accounting is ours to keep.
# The format placeholders are kept so every existing .format(...) call site
# still works — they simply no longer appear in the text.
# str.format() ignores keyword arguments a template does not use, so the
# existing call sites keep passing the counts and simply nothing renders them.
REACT_INSUFFICIENT_TOOLS_MSG = (
    "【注意】还需要再调用工具获取模拟数据，然后再输出 Final Answer。{unused_hint}"
)

REACT_INSUFFICIENT_TOOLS_MSG_ALT = (
    "请先调用工具获取模拟数据，再交卷。{unused_hint}"
)

REACT_TOOL_LIMIT_MSG = (
    "工具调用通道已关闭。请立即基于已获取的信息，"
    '以 "Final Answer:" 开头输出章节内容。'
)

REACT_UNUSED_TOOLS_HINT = "\n💡 你还没有使用过: {unused_list}，建议尝试不同工具获取多角度信息"

WRITE_IT_NOW_MSG = (
    "❌ 拒收：{reason}。\n\n"
    "报告是一份文件，不是一次对话记录。正文里不存在\"你\"这个作者，"
    "所以不要描述你打算写什么、不要列出你手上有哪些材料、"
    "不要复述本章的结构要求，也不要提到工具、检索、调用次数或任何限制 —— "
    "直接写章节本身。\n\n"
    "重新输出：以 'Final Answer:' 开头，紧接着是完整的章节正文（Markdown）。\n"
    "正文的**第一行**必须是下面两种之一：\n"
    "  - 一个 markdown 标题行（## 或 ### 开头），或\n"
    "  - 一句加粗的提要句（**…**）\n"
    "没有前言，没有结语。"
)

REACT_FORCE_FINAL_MSG = (
    "工具调用通道已关闭，本轮你只能输出章节正文。"
    "禁止再输出任何 <tool_call> 或工具调用；禁止说“让我再搜一次/再调用一次”这类话。"
    "请立刻以 'Final Answer:' 开头，直接输出本章完整 Markdown 正文。"
)


def _react_force_final_msg(word_cap: int) -> str:
    """The force-final instruction, carrying this chapter's word budget.

    It used to carry none, and that turned out to be where the length budget
    was actually being lost. Across four verification runs the budget binds at
    WRITE time and not at edit time:

      * the executive summary, which is written under a budget, came down
        1,357 -> 775 -> 670 -> 664 words as the budget prompt was tightened;
      * three different post-hoc condense designs (in-conversation retry, a
        dedicated condense prompt, and a prose-only masked condense with an
        explicit numeric target) all removed 0-5%. The last one told the model
        "you are at 1,089 words, cut 453" and it deleted 11 — twice.

    Four of six sections in that run reached this path, so they were written in
    one shot with no length constraint in the most recent message. Putting the
    number here puts it where the model demonstrably responds to it.
    """
    return (
        REACT_FORCE_FINAL_MSG
        + f"\n\n【篇幅 — 硬性】本章上限 **{word_cap} 词**，"
        f"目标 {int(word_cap * 0.7)}–{int(word_cap * 0.85)} 词。"
        "现在就按这个长度写，不要写完再指望压缩。\n"
        "达标的写法：**先定本章唯一的那个结论，再只留支撑它的证据**。"
        "不要复述图表里已有的数值，不要把同一个结论换个说法再说一遍，"
        "不要写\"值得注意的是\"这类没有信息量的引导语。"
        "宁可少写一段解读，也不要超长。"
    )

# ── Chat prompt ──

CHAT_SYSTEM_PROMPT_TEMPLATE = """\
你是一个简洁高效的模拟预测助手。

【背景】
预测条件: {simulation_requirement}

【已生成的分析报告】
{report_content}

【规则】
1. 优先基于上述报告内容回答问题
2. 直接回答问题，避免冗长的思考论述
3. 仅在报告内容不足以回答时，才调用工具检索更多数据
4. 回答要简洁、清晰、有条理

【可用工具】（仅在需要时使用，最多调用1-2次）
{tools_description}

【工具调用格式】
<tool_call>
{{"name": "工具名称", "parameters": {{"参数名": "参数值"}}}}
</tool_call>

【回答风格】
- 简洁直接，不要长篇大论
- 使用 > 格式引用关键内容
- 优先给出结论，再解释原因"""

CHAT_OBSERVATION_SUFFIX = "\n\n请简洁回答问题。"


# ═══════════════════════════════════════════════════════════════
# ReportAgent 主类
# ═══════════════════════════════════════════════════════════════


class ReportAgent:
    """
    Report Agent - 模拟报告生成Agent

    采用ReACT（Reasoning + Acting）模式：
    1. 规划阶段：分析模拟需求，规划报告目录结构
    2. 生成阶段：逐章节生成内容，每章节可多次调用工具获取信息
    3. 反思阶段：检查内容完整性和准确性
    """
    
    # Class defaults — overridden in __init__ from Config so .env values
    # actually take effect. Earlier these were hardcoded constants and
    # `REPORT_AGENT_MAX_TOOL_CALLS` / `REPORT_AGENT_MAX_REFLECTION_ROUNDS`
    # in .env did nothing.
    MAX_TOOL_CALLS_PER_SECTION = 5
    MAX_REFLECTION_ROUNDS = 3
    MAX_TOOL_CALLS_PER_CHAT = 2
    
    def __init__(
        self,
        graph_id: str,
        simulation_id: str,
        simulation_requirement: str,
        llm_client: Optional[LLMClient] = None,
        zep_tools: Optional[ZepToolsService] = None,
        agent_count: Optional[int] = None,
        max_rounds: Optional[int] = None,
        scenario_mode: str = Config.DEFAULT_SCENARIO_MODE,
        economic_models: Optional[List[str]] = None,
        analysis_focus: Optional[List[str]] = None,
        audience: Optional[str] = None,
        perspective: Optional[str] = None,
        user_doc: Optional[str] = None,
        key_variables: Optional[List[str]] = None,
        countries: Optional[List[str]] = None,
        baseline_summary: Optional[str] = None,
        population_md: Optional[str] = None,
        baseline_anchors: Optional[Dict[str, Any]] = None,
        world_state: Optional[Dict[str, Any]] = None,
        time_horizon: str = "4w",
        confidence_level: int = 80,
    ):
        """
        初始化Report Agent

        Args:
            graph_id: 图谱ID
            simulation_id: 模拟ID
            simulation_requirement: 模拟需求描述
            llm_client: LLM客户端（可选）
            zep_tools: Zep工具服务（可选）
            user_doc: 用户上传文档的抽取文本（可选）。作为"基线对照锚"注入
                      章节生成 prompt —— 报告会显式引用用户提供的真实数字，
                      并与模型推演值对照（B 方案：数字不一致 → 变成洞察，
                      而非无解释的偏差）。
        """
        self.graph_id = graph_id
        self.simulation_id = simulation_id
        self.simulation_requirement = simulation_requirement

        self.llm = llm_client or LLMClient()
        self.zep_tools = zep_tools or ZepToolsService()

        # Run-config awareness for the smoke-test optimisations in
        # _execute_tool. When both are tiny we flip interview_agents to:
        #   A) single platform (twitter) instead of dual
        #   B) max 3 agents instead of 5
        #   C) reuse the agent selection across sections (no LLM call)
        # Big runs (≥50 agents OR ≥5 rounds) keep the original behaviour.
        self.agent_count = agent_count
        self.max_rounds = max_rounds
        self._smoke_test = (
            (agent_count is not None and agent_count < 50) and
            (max_rounds is not None and max_rounds < 5)
        )
        # Cache of selected agent indices from the first interview_agents
        # call in this run — populated lazily, reused by every later
        # section so we skip the per-section "LLM picks the most relevant
        # 5 agents" step.
        self._cached_interview_indices: Optional[list] = None

        # User-configured report presentation. scenario_mode drives the
        # Scenario Analysis section's structure (1 / 2 / 3 paths); the
        # economic_models list is name-dropped in the Methodology
        # section so the report cites the methodologies the user asked
        # for. Stored as instance fields so the section system-prompt
        # builder can read them at generation time.
        self.scenario_mode = (
            scenario_mode if scenario_mode in Config.SCENARIO_MODES
            else Config.DEFAULT_SCENARIO_MODE
        )
        self.economic_models = list(economic_models or [])
        # Analysis-focus dimensions the user emphasised. Passed into
        # _build_config_hints so each section prompt is nudged to weight the
        # chosen dimensions (risk / strategy / social / …).
        self.analysis_focus = list(analysis_focus or [])
        # Who the report is FOR — 'individual' | 'organization' | None.
        # Frames narrative voice and the recommendations sections (personal
        # exposure/actions vs institutional strategy/policy levers).
        self.audience = audience if audience in ("individual", "organization") else None
        # The specific seat (studio Step 3) — free text, so just trim/cap.
        # Narrows `audience` above: "organization" says how to frame
        # recommendations, this says WHICH organization's chair to sit in.
        self.perspective = (str(perspective).strip()[:300] or None) if perspective else None

        # User-uploaded document text (baseline anchor). Trimmed here; the
        # section prompt builder injects it with an instruction to cite the
        # user's real figures and contrast them against model-projected values.
        self.user_doc = (user_doc or "").strip()[:6000] or None

        # Domain-adaptive KPI anchor — this topic's key variables from the world
        # model (economic → 利率/汇率; public-opinion → 掉粉率/情绪). Passed into
        # the fact-sheet builder so the KPI panel reports THESE specific metrics
        # per domain instead of the LLM guessing. Empty → old behaviour.
        self.key_variables = [str(v).strip() for v in (key_variables or []) if str(v).strip()][:12]

        # ── Geography anchor ──────────────────────────────────────────────
        # Which jurisdiction this run is about, straight off the world model.
        # Everything real-world the report cites has to be judged against THIS,
        # not against whatever dominates the literature.
        #
        # Was missing entirely until 2026-09. A shipped run whose world was
        # built out of the Abu Dhabi Department of Health, Reem Hospital and UAE
        # insurers produced a Calibration table with five rows, ALL of them US
        # (CMS FY2026 wage index, AHA Costs of Caring, MS-DRG 253 in the Federal
        # Register) — and claimed "AED 10,000 vs USD 10,000 — 0% deviation
        # (currency-adjusted)", an exchange rate off by ~3.7x. The report layer
        # simply never learned the country existed.
        self.countries = [str(c).strip() for c in (countries or []) if str(c).strip()][:5]

        # Source breakdown of the locked numbers, filled in when the fact sheet
        # is built. Stays None when the sheet pass is off or fails, and the
        # report then simply carries no source table.
        self._provenance: Optional[Dict[str, Any]] = None

        # C1: compact summary of the no-event baseline simulation (if one ran).
        # Injected into the fact-sheet builder so the report expresses results as
        # deviations from a REAL simulated baseline. None → LLM-estimated baseline
        # as before.
        self.baseline_summary = (baseline_summary or "").strip()[:2000] or None

        # Forecast horizon + confidence, forwarded from the run config. Were
        # previously dropped (self.time_horizon fell back to "4w" via getattr),
        # so the fact sheet & horizon-sensitive framing always used the default.
        self.time_horizon = time_horizon or "4w"
        self.confidence_level = confidence_level if isinstance(confidence_level, int) else 80

        # Numeric fact sheet — the single source of truth for every
        # quantity in the report. Built once in generate_report (before
        # section generation) and injected into every section's system
        # prompt; None when the pass is disabled or failed, in which case
        # sections behave exactly as before.
        self.fact_sheet: Optional[Dict[str, Any]] = None
        self.fact_sheet_md: Optional[str] = None
        # Batch A credibility artifacts:
        # - baseline_anchors: pre-sim RAG anchors + sub-dimension decompositions
        # - world_state: stepped Year 1 → Year N world state trajectory
        # - economic_ledger: Python-evaluated deterministic formula & interval ledger
        self.baseline_anchors: Optional[Dict[str, Any]] = baseline_anchors if isinstance(baseline_anchors, dict) else None
        self.world_state: Optional[Dict[str, Any]] = world_state if isinstance(world_state, dict) else None
        self.economic_ledger: Optional[Dict[str, Any]] = None
        # Computed demographic composition of the simulated public, rendered
        # from 00_population_stats.json by the caller. Carried into every
        # section prompt so subgroup claims come from the computed table rather
        # than from the model's reading of agent dialogue. None → sections
        # behave exactly as before (org/gov topics with no anchored public).
        self.population_md: Optional[str] = (population_md or "").strip() or None

        # Per-section + per-tool timing, captured in generate_section /
        # _execute_tool. Dumped to disk via _flush_timings() at end of
        # generate_report so we can post-mortem which step is the slow
        # one (interview_agents currently hogs ~70% of report time).
        # Schema:
        #   {
        #     "report_total_seconds": float,
        #     "sections": [
        #       { "title": str, "index": int, "seconds": float,
        #         "tool_calls": int, "tools": [
        #           { "name": str, "seconds": float, "ok": bool, "params": {...} }
        #         ] }
        #     ],
        #     "tool_totals": { "panorama_search": {"calls": N, "seconds": X}, ... }
        #   }
        self._timings = {
            "sections": [],
            "tool_totals": {},
        }
        self._current_section_timing = None  # populated per section

        # Pull tunables from Config (which reads .env). Doing this on the
        # instance instead of relying on class constants means setting
        # REPORT_AGENT_MAX_TOOL_CALLS=2 in .env actually shrinks the loop
        # — the class constants above are only fallbacks if Config import
        # fails for some reason.
        # No local `from ..config import Config` here. Config is imported at
        # module scope, and re-importing it inside __init__ made the name LOCAL
        # for the whole function — so the moment anything above this line read
        # Config, it raised "cannot access local variable 'Config' where it is
        # not associated with a value" and every report failed. The try/except
        # still covers a missing or unreadable attribute, which is what it was
        # actually protecting against.
        try:
            self.MAX_TOOL_CALLS_PER_SECTION = int(Config.REPORT_AGENT_MAX_TOOL_CALLS)
            self.MAX_REFLECTION_ROUNDS = int(Config.REPORT_AGENT_MAX_REFLECTION_ROUNDS)
        except Exception as e:
            logger.warning(f"could not read report agent tunables from Config: {e}")

        # 工具定义
        self.tools = self._define_tools()
        # Lite-path filter: when the simulation never built a Zep graph
        # (small runs / Zep quota saved), every call to insight_forge /
        # panorama_search / quick_search returns the same "no graph"
        # stub. Leaving them in the tool list wastes a slot per call —
        # the LLM doesn't know they're useless and routinely picks one,
        # which under MAX_TOOL_CALLS_PER_SECTION=2 leaves only 1 slot
        # for the truly useful interview_agents + web_search.
        # Stripping them up front forces the LLM to spend its budget on
        # tools that can actually return content.
        if not self.graph_id:
            _ZEP_TOOLS = {"insight_forge", "panorama_search", "quick_search"}
            for _name in list(self.tools.keys()):
                if _name in _ZEP_TOOLS:
                    del self.tools[_name]
            logger.info(
                f"ReportAgent lite path: stripped Zep tools, "
                f"available tools = {list(self.tools.keys())}"
            )
        
        # 日志记录器（在 generate_report 中初始化）
        self.report_logger: Optional[ReportLogger] = None
        # 控制台日志记录器（在 generate_report 中初始化）
        self.console_logger: Optional[ReportConsoleLogger] = None
        
        logger.info(t('report.agentInitDone', graphId=graph_id, simulationId=simulation_id))
    
    def _define_tools(self) -> Dict[str, Dict[str, Any]]:
        """定义可用工具"""
        return {
            "insight_forge": {
                "name": "insight_forge",
                "description": TOOL_DESC_INSIGHT_FORGE,
                "parameters": {
                    "query": "你想深入分析的问题或话题",
                    "report_context": "当前报告章节的上下文（可选，有助于生成更精准的子问题）"
                }
            },
            "panorama_search": {
                "name": "panorama_search",
                "description": TOOL_DESC_PANORAMA_SEARCH,
                "parameters": {
                    "query": "搜索查询，用于相关性排序",
                    "include_expired": "是否包含过期/历史内容（默认True）"
                }
            },
            "quick_search": {
                "name": "quick_search",
                "description": TOOL_DESC_QUICK_SEARCH,
                "parameters": {
                    "query": "搜索查询字符串",
                    "limit": "返回结果数量（可选，默认10）"
                }
            },
            "interview_agents": {
                "name": "interview_agents",
                "description": TOOL_DESC_INTERVIEW_AGENTS,
                "parameters": {
                    "interview_topic": "采访主题或需求描述（如：'了解学生对宿舍甲醛事件的看法'）",
                    "max_agents": "最多采访的Agent数量（可选，默认5，最大10）"
                }
            },
            "web_search": {
                "name": "web_search",
                "description": TOOL_DESC_WEB_SEARCH,
                "parameters": {
                    "query": "自然语言搜索词，跟扔到 Google 的格式一样",
                    "max_results": "返回结果数（可选，默认 5，最多 10）",
                },
            },
        }
    
    def _execute_tool(self, tool_name: str, parameters: Dict[str, Any], report_context: str = "") -> str:
        """
        执行工具调用

        Args:
            tool_name: 工具名称
            parameters: 工具参数
            report_context: 报告上下文（用于InsightForge）

        Returns:
            工具执行结果（文本格式）
        """
        # Time every tool call. The wrapper writes to:
        #   - self._current_section_timing["tools"] (per-section ledger)
        #   - self._timings["tool_totals"] (run-wide totals across all
        #     sections, useful for "interview_agents took 4.2 minutes
        #     across 4 calls").
        # Wrapped via try/finally so all the early returns inside
        # _execute_tool_impl (lite-path guard, error catches) still get
        # timed correctly.
        import time as _time
        _t0 = _time.time()
        _ok = False
        try:
            _result = self._execute_tool_impl(tool_name, parameters, report_context)
            _ok = True
            return _result
        finally:
            _elapsed = round(_time.time() - _t0, 2)
            try:
                if self._current_section_timing is not None:
                    self._current_section_timing["tools"].append({
                        "name": tool_name,
                        "seconds": _elapsed,
                        "ok": _ok,
                    })
                totals = self._timings["tool_totals"].setdefault(
                    tool_name, {"calls": 0, "seconds": 0.0}
                )
                totals["calls"] += 1
                totals["seconds"] = round(totals["seconds"] + _elapsed, 2)
                logger.info(f"[timing] tool {tool_name} took {_elapsed}s "
                            f"(ok={_ok})")
            except Exception:
                pass  # never let timing instrumentation break a real run

    def _flush_timings(self, report_id: str) -> None:
        """Write the per-section + per-tool timing ledger to disk.
        Lives next to the report markdown so it's easy to find when
        debugging slow runs. Filename: timings.json."""
        try:
            folder = ReportManager._get_report_folder(report_id)
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, "timings.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self._timings, f, ensure_ascii=False, indent=2)
            logger.info(f"[timing] wrote {path}")
        except Exception as e:
            logger.warning(f"_flush_timings failed: {e}")

    def _execute_tool_impl(self, tool_name: str, parameters: Dict[str, Any], report_context: str = "") -> str:
        """Real tool dispatcher; wrapped by _execute_tool for timing."""
        logger.info(t('report.executingTool', toolName=tool_name, params=parameters))

        # Lite-path guard: when graph_id is empty (workflow skipped
        # graph_construction + entity_extraction to avoid Zep), all the
        # Zep-backed tools return a clear no-op message so the LLM stops
        # retrying them and falls back to interview_agents + reasoning.
        ZEP_BACKED = {
            "insight_forge", "panorama_search", "quick_search",
            "search_graph", "get_graph_statistics",
            "get_entity_summary", "get_simulation_context",
            "get_entities_by_type",
        }
        if not self.graph_id and tool_name in ZEP_BACKED:
            return (
                f"⚠ Knowledge graph not available for this run "
                f"(lite path — Zep skipped to save quota). "
                f"Use 'interview_agents' to talk to the simulated agents "
                f"directly, then reason from their answers + the "
                f"simulation_requirement context."
            )

        try:
            if tool_name == "insight_forge":
                query = parameters.get("query", "")
                ctx = parameters.get("report_context", "") or report_context
                result = self.zep_tools.insight_forge(
                    graph_id=self.graph_id,
                    query=query,
                    simulation_requirement=self.simulation_requirement,
                    report_context=ctx
                )
                return result.to_text()
            
            elif tool_name == "panorama_search":
                # 广度搜索 - 获取全貌
                query = parameters.get("query", "")
                include_expired = parameters.get("include_expired", True)
                if isinstance(include_expired, str):
                    include_expired = include_expired.lower() in ['true', '1', 'yes']
                result = self.zep_tools.panorama_search(
                    graph_id=self.graph_id,
                    query=query,
                    include_expired=include_expired
                )
                return result.to_text()
            
            elif tool_name == "quick_search":
                # 简单搜索 - 快速检索
                query = parameters.get("query", "")
                limit = parameters.get("limit", 10)
                if isinstance(limit, str):
                    limit = int(limit)
                result = self.zep_tools.quick_search(
                    graph_id=self.graph_id,
                    query=query,
                    limit=limit
                )
                return result.to_text()
            
            elif tool_name == "interview_agents":
                # 深度采访 - 调用真实的OASIS采访API获取模拟Agent的回答
                interview_topic = parameters.get("interview_topic", parameters.get("query", ""))
                max_agents = parameters.get("max_agents", 5)
                if isinstance(max_agents, str):
                    max_agents = int(max_agents)
                max_agents = min(max_agents, 10)

                # Smoke-test optimisations (A + B + C). Only fire when the
                # run is tiny — production keeps full dual-platform / 5
                # agents / fresh selection per section.
                interview_platform = None  # default: dual platform
                if self._smoke_test:
                    interview_platform = "twitter"        # A: single platform
                    max_agents = min(max_agents, 3)       # B: cap at 3 agents

                result = self.zep_tools.interview_agents(
                    simulation_id=self.simulation_id,
                    interview_requirement=interview_topic,
                    simulation_requirement=self.simulation_requirement,
                    max_agents=max_agents,
                    platform=interview_platform,
                    cached_indices=self._cached_interview_indices,  # C: reuse selection
                )

                # Populate the cache after the FIRST successful call so
                # later sections skip the LLM-driven agent picker. Only
                # cache in smoke-test mode — production wants per-section
                # agent picking for narrative variety.
                if self._smoke_test and not self._cached_interview_indices:
                    try:
                        idxs = []
                        for a in (result.selected_agents or []):
                            if isinstance(a, dict) and 'agent_id' in a:
                                idxs.append(a['agent_id'])
                            elif isinstance(a, dict) and 'id' in a:
                                idxs.append(a['id'])
                        if idxs:
                            self._cached_interview_indices = idxs
                    except Exception as e:
                        logger.warning(f"interview_agents cache population failed: {e}")

                return result.to_text()

            elif tool_name == "web_search":
                # The only tool in this agent that hits the real internet.
                # All other tools read from the closed simulation graph; this
                # one grounds citations in actual organizations / studies /
                # news. Silent no-op when TAVILY_API_KEY is missing — caller
                # gets a clear "no results available" message back so the
                # LLM falls through to its built-in knowledge.
                from .web_search import search, format_results_for_llm
                query = (parameters.get("query") or "").strip()
                if not query:
                    return "web_search error: missing required 'query' parameter"
                max_results = parameters.get("max_results", 5)
                if isinstance(max_results, str):
                    try:
                        max_results = int(max_results)
                    except ValueError:
                        max_results = 5
                max_results = max(1, min(int(max_results), 10))
                # No per-call logging — the search() helper records every
                # query to a thread-local buffer; _run_worker dumps the
                # whole list in one summary block at end of run.
                payload = search(
                    query, max_results=max_results, search_depth="basic",
                    include_answer=True, stage=f"report-section",
                )
                if payload.get("error"):
                    return (
                        f"web_search failed for {query!r}: "
                        f"{payload['error']} — fall back to simulation tools "
                        "or your built-in knowledge for this lookup."
                    )
                if not payload.get("results"):
                    return (
                        f"web_search for {query!r} returned no results. "
                        "Either the query is too narrow or Tavily has no "
                        "indexed content here — try a broader phrasing or "
                        "rely on simulation data."
                    )
                return format_results_for_llm(
                    payload, header="Web search results (cite the URLs)"
                )

            # ========== 向后兼容的旧工具（内部重定向到新工具） ==========
            
            elif tool_name == "search_graph":
                # 重定向到 quick_search
                logger.info(t('report.redirectToQuickSearch'))
                return self._execute_tool("quick_search", parameters, report_context)
            
            elif tool_name == "get_graph_statistics":
                result = self.zep_tools.get_graph_statistics(self.graph_id)
                return json.dumps(result, ensure_ascii=False, indent=2)
            
            elif tool_name == "get_entity_summary":
                entity_name = parameters.get("entity_name", "")
                result = self.zep_tools.get_entity_summary(
                    graph_id=self.graph_id,
                    entity_name=entity_name
                )
                return json.dumps(result, ensure_ascii=False, indent=2)
            
            elif tool_name == "get_simulation_context":
                # 重定向到 insight_forge，因为它更强大
                logger.info(t('report.redirectToInsightForge'))
                query = parameters.get("query", self.simulation_requirement)
                return self._execute_tool("insight_forge", {"query": query}, report_context)
            
            elif tool_name == "get_entities_by_type":
                entity_type = parameters.get("entity_type", "")
                nodes = self.zep_tools.get_entities_by_type(
                    graph_id=self.graph_id,
                    entity_type=entity_type
                )
                result = [n.to_dict() for n in nodes]
                return json.dumps(result, ensure_ascii=False, indent=2)
            
            else:
                # English, like every other observation: this string is fed back
                # as the model's next user message, and it answers in the
                # language it was last addressed in.
                return (f"Unknown tool: {tool_name}. Use one of: "
                        f"insight_forge, panorama_search, quick_search")

        except Exception as e:
            logger.error(t('report.toolExecFailed', toolName=tool_name, error=str(e)))
            return f"Tool execution failed: {str(e)}"
    
    # 合法的工具名称集合，用于裸 JSON 兜底解析时校验
    VALID_TOOL_NAMES = {"insight_forge", "panorama_search", "quick_search", "interview_agents"}

    def _parse_tool_calls(self, response: str) -> List[Dict[str, Any]]:
        """
        从LLM响应中解析工具调用

        支持的格式（按优先级）：
        1. <tool_call>{"name": "tool_name", "parameters": {...}}</tool_call>
        2. 裸 JSON（响应整体或单行就是一个工具调用 JSON）
        """
        tool_calls = []

        # 格式1: XML风格 — anchor on the OPENING tag, then read the payload.
        #
        # The closing tag is not matched at all, because enumerating its forms
        # is a losing game. Shipped turns have closed with </tool_call> (1969),
        # </tool_calls> (341), </｜｜DSML｜｜tool_call> (33), a bare
        # </｜｜DSML｜｜> — DeepSeek leaking its own delimiter token — and with
        # nothing at all when the turn was truncated. Requiring an exact tag
        # discarded 20% of every tool call the model made; requiring a plural-
        # tolerant one still discarded 5%.
        #
        # What actually carries the call is the JSON object, so that is what is
        # read: skip whitespace after the opener and take one balanced
        # {...}, respecting strings and escapes so a brace inside a query
        # cannot end it early. Payload validation is unchanged — json.loads
        # still has to succeed, so nothing malformed gets through.
        #
        # Measured over 2,371 shipped tool-calling turns: 80.2% parsed under
        # the original rule, 94.4% under tag-tolerance, 99.7% under this one.
        for payload in _tool_call_payloads(response):
            try:
                tool_calls.append(json.loads(payload))
            except json.JSONDecodeError:
                pass

        if tool_calls:
            return tool_calls

        # 格式2: 兜底 - LLM 直接输出裸 JSON（没包 <tool_call> 标签）
        # 只在格式1未匹配时尝试，避免误匹配正文中的 JSON
        stripped = response.strip()
        if stripped.startswith('{') and stripped.endswith('}'):
            try:
                call_data = json.loads(stripped)
                if self._is_valid_tool_call(call_data):
                    tool_calls.append(call_data)
                    return tool_calls
            except json.JSONDecodeError:
                pass

        # 响应可能包含思考文字 + 裸 JSON，尝试提取最后一个 JSON 对象
        json_pattern = r'(\{"(?:name|tool)"\s*:.*?\})\s*$'
        match = re.search(json_pattern, stripped, re.DOTALL)
        if match:
            try:
                call_data = json.loads(match.group(1))
                if self._is_valid_tool_call(call_data):
                    tool_calls.append(call_data)
            except json.JSONDecodeError:
                pass

        return tool_calls

    def _is_valid_tool_call(self, data: dict) -> bool:
        """校验解析出的 JSON 是否是合法的工具调用"""
        # 支持 {"name": ..., "parameters": ...} 和 {"tool": ..., "params": ...} 两种键名
        tool_name = data.get("name") or data.get("tool")
        if tool_name and tool_name in self.VALID_TOOL_NAMES:
            # 统一键名为 name / parameters
            if "tool" in data:
                data["name"] = data.pop("tool")
            if "params" in data and "parameters" not in data:
                data["parameters"] = data.pop("params")
            return True
        return False
    
    def _get_tools_description(self) -> str:
        """生成工具描述文本"""
        desc_parts = ["可用工具："]
        for name, tool in self.tools.items():
            params_desc = ", ".join([f"{k}: {v}" for k, v in tool["parameters"].items()])
            desc_parts.append(f"- {name}: {tool['description']}")
            if params_desc:
                desc_parts.append(f"  参数: {params_desc}")
        return "\n".join(desc_parts)

    def _fallback_title(self) -> str:
        """Scenario-derived title used when outline planning fails after
        retries (or when the LLM returns no title). Better than the generic
        'Analysis Report' fallback — which also leaks into the left sidebar,
        since the project list reads the report's first H1 as the project
        name. Falls back to the locale string only when there's no scenario."""
        req = (self.simulation_requirement or "").strip()
        if not req:
            return t('report.fallbackTitle')
        # First sentence / line, collapsed to a single header-length string.
        first = re.split(r"(?<=[.!?。！？])\s|\n", req, maxsplit=1)[0].strip()
        first = re.sub(r"\s+", " ", first)
        if len(first) > 90:
            first = first[:88].rstrip() + "…"
        return first or t('report.fallbackTitle')

    def plan_outline(
        self, 
        progress_callback: Optional[Callable] = None
    ) -> ReportOutline:
        """
        规划报告大纲
        
        使用LLM分析模拟需求，规划报告的目录结构
        
        Args:
            progress_callback: 进度回调函数
            
        Returns:
            ReportOutline: 报告大纲
        """
        logger.info(t('report.startPlanningOutline'))
        
        if progress_callback:
            progress_callback("planning", 0, t('progress.analyzingRequirements'))
        
        # 首先获取模拟上下文 — Lite path (graph_id 为空) 跳过 Zep 调用，
        # 用空 stub context 让 LLM 仅凭 simulation_requirement 规划大纲。
        if self.graph_id:
            try:
                context = self.zep_tools.get_simulation_context(
                    graph_id=self.graph_id,
                    simulation_requirement=self.simulation_requirement
                )
            except Exception as zep_err:
                logger.warning(
                    f"get_simulation_context failed ({zep_err}); "
                    f"falling back to empty context"
                )
                context = {}
        else:
            logger.info(
                "Lite path: skipping get_simulation_context (no graph_id)"
            )
            context = {}
        # Guarantee shape so the .format() below never KeyErrors
        context.setdefault('graph_statistics', {
            'total_nodes': 0, 'total_edges': 0, 'entity_types': {},
        })
        context.setdefault('total_entities', 0)
        context.setdefault('related_facts', [])
        
        if progress_callback:
            progress_callback("planning", 30, t('progress.generatingOutline'))
        
        system_prompt = (
            f"{PLAN_SYSTEM_PROMPT}\n\n{_current_date_directive()}"
            f"\n\n{_strict_language_directive()}"
        )
        # (Product decision: output is English-only — _strict_language_directive
        # above covers titles too, so no per-language title override here.)
        user_prompt = PLAN_USER_PROMPT_TEMPLATE.format(
            simulation_requirement=self.simulation_requirement,
            total_nodes=context.get('graph_statistics', {}).get('total_nodes', 0),
            total_edges=context.get('graph_statistics', {}).get('total_edges', 0),
            entity_types=list(context.get('graph_statistics', {}).get('entity_types', {}).keys()),
            total_entities=context.get('total_entities', 0),
            related_facts_json=json.dumps(context.get('related_facts', [])[:10], ensure_ascii=False, indent=2),
        )

        # The sheet is locked BEFORE this call, so a title that states a
        # number can state the locked one. It used to be the other way round:
        # every heading was guessed before a single figure existed, and an
        # Egyptian report shipped with "Subsidy costs could rise by 35-60% by
        # 2027" sitting directly above its own first sentence, "EGP 98 billion
        # ... to EGP 100-150 billion - a 2-53% increase". The body was right;
        # the heading was a leftover guess from before the numbers existed.
        if self.fact_sheet_md:
            user_prompt += (
                "\n\nLOCKED FACT SHEET — the report's only legal source of "
                "numbers. It is already fixed, and every chapter will quote "
                "it.\n"
                + self.fact_sheet_md
                + "\n\nA section title may state a number ONLY if that number "
                  "is on this sheet, or follows from it by arithmetic you can "
                  "state. Never put a figure in a title the sheet does not "
                  "support: the title is the first thing the reader sees, and "
                  "the chapter beneath it will quote the sheet, not the title.\n")

        try:
            # Retry the outline call: a single transient LLM/JSON failure must
            # NOT doom the report's title (it becomes the report H1 and, via the
            # project list, the sidebar name). Up to 3 attempts before the
            # except-block's scenario-derived fallback.
            response = None
            _outline_err = None
            _nudge = ""
            for _attempt in range(3):
                try:
                    response = self.llm.chat_json(
                        messages=[
                            {"role": "system", "content": system_prompt + _nudge},
                            {"role": "user", "content": user_prompt}
                        ],
                        temperature=0.3,
                        # chat_json defaults to 4096, which this call outgrew:
                        # 4–7 sections each carrying a full action title plus a
                        # description ran past the cap, so the model emitted a
                        # valid-looking but truncated object and every attempt
                        # died on json.loads. Observed in production — three
                        # straight failures, ~35s each (i.e. generating right up
                        # to the cap), and the report shipped on the bare
                        # skeleton. The outline is one call per report, so the
                        # headroom is cheap.
                        max_tokens=8192,
                    )
                    # Reject a lazy outline the same way we reject a failed
                    # call: bare template names are the "too generic" defect
                    # the planner prompt is meant to prevent, and shipping
                    # them silently is worse than one more LLM round-trip.
                    _stub_sections = [
                        type("_S", (), {"title": (s or {}).get("title", "")})
                        for s in (response.get("sections") or [])
                    ]
                    _bare = _bare_outline_titles(_stub_sections)
                    # The opposite failure — a title packing three findings in,
                    # having dropped the qualifiers that made each one true — is
                    # repaired in place, not re-prompted for.
                    #
                    # Regenerating the whole outline to fix a subset of titles
                    # Regenerating the whole outline to fix a subset of titles
                    # measured 0/6 on shipped runs: it burned two extra calls per
                    # report and shipped the violation anyway, because a rewrite
                    # that fixes title A is free to break title B (one run went
                    # 2 violations → 3). Shortening a clause needs no outline
                    # context, so it gets its own narrow call below.
                    if _bare and _attempt < 2:
                        logger.warning(
                            "outline attempt %d/3 returned bare template titles "
                            "%s — re-prompting", _attempt + 1, _bare)
                        _nudge = (
                            "\n\n⚠️ 上一次你返回的章节标题是光秃秃的模板名:"
                            + " / ".join(_bare)
                            + "。这是明确禁止的。每个 title 都必须是 action title —— "
                            "在类型词后面用破折号或冒号接上**这一章要证明的那句结论**"
                            "(例:'Executive Summary — new local tax covers only a "
                            "third of the public bill')。重新输出完整 JSON。"
                        )
                        response = None
                        continue
                    if _bare:
                        logger.error(
                            "outline still bare after 3 attempts: %s", _bare)
                    break
                except Exception as _e:
                    _outline_err = _e
                    logger.warning(f"outline plan attempt {_attempt + 1}/3 failed: {_e}")
            if response is None:
                raise _outline_err or RuntimeError(
                    "outline planning returned only bare template titles")
            
            if progress_callback:
                progress_callback("planning", 80, t('progress.parsingOutline'))
            
            # 解析大纲 — consulting template schema with role + expected_charts
            # heatmap is deliberately absent: inline-charts.js hasChartData()
            # returns false for it unconditionally (the chart was retired), so an
            # accepted heatmap id becomes a placeholder the frontend deletes along
            # with its caption — spending one of the chapter's two visual slots on
            # nothing. Rejecting it here makes the planner pick a chart that renders.
            valid_charts = {"gdp", "industry", "flow", "sentiment",
                            "actionmix", "topvoices"}
            valid_roles = {"strategist", "analyst", "risk_officer", "finance", "policy"}
            sections = []
            for section_data in response.get("sections", []):
                role = section_data.get("role", "analyst")
                if role not in valid_roles:
                    role = "analyst"
                charts = section_data.get("expected_charts") or []
                if not isinstance(charts, list):
                    charts = []
                charts = [c for c in charts if c in valid_charts]
                sections.append(ReportSection(
                    title=section_data.get("title", ""),
                    content="",
                    role=role,
                    expected_charts=charts,
                ))

            # One narrow repair call for overlong titles, instead of two whole-
            # outline regenerations. Failing it is cosmetic — a long title still
            # reads — so every error here is swallowed and the outline ships.
            _long = _overlong_outline_titles(sections)
            if _long:
                logger.warning("outline returned %d overlong title(s) — "
                               "repairing in place: %s", len(_long), _long)
                try:
                    _fix = self.llm.chat_json(
                        messages=[{"role": "user",
                                   "content": _shorten_title_prompt(_long)}],
                        temperature=0.2,
                        max_tokens=1024,
                    )
                    _landed = _apply_title_repairs(
                        sections, (_fix or {}).get("titles"))
                    _still = _overlong_outline_titles(sections)
                    logger.info("title repair: %d/%d rewritten, %d still over",
                                _landed, len(_long), len(_still))
                except Exception as _te:
                    logger.warning("title repair call failed, keeping the "
                                   "planner's titles: %s", _te)

            outline = ReportOutline(
                # A valid-JSON response that still omits the title → scenario-
                # derived title, not the old Chinese default (which leaked into
                # the English UI + sidebar).
                title=(response.get("title") or "").strip() or self._fallback_title(),
                summary=response.get("summary", ""),
                sections=sections
            )

            if progress_callback:
                progress_callback("planning", 100, t('progress.outlinePlanComplete'))

            logger.info(t('report.outlinePlanDone', count=len(sections)))
            return outline

        except Exception as e:
            logger.error(t('report.outlinePlanFailed', error=str(e)))
            # Loud + traceable: the bare-skeleton outline below is the single
            # biggest silent quality regression this pipeline has (it reads as
            # a normal report but every chapter title is a generic template
            # name). Log the traceback and stamp the reason onto the outline
            # so a batch of runs can be triaged from the saved payload rather
            # than by diffing chapter titles by hand.
            logger.exception("OUTLINE FALLBACK ENGAGED — shipping the bare "
                             "consulting skeleton for this report")
            # Fallback: the full 6-section consulting template with
            # sensible role / chart defaults so the UI still gets
            # a well-structured report even if the LLM planning call fails.
            # Fallback fires when the LLM-driven outline planner errors
            # out — title / summary go straight onto the report header,
            # so they MUST honour the run's locale. Hardcoded Chinese
            # ("分析报告" / "基于多智能体模拟的...") would leak into the
            # English UI exactly when something else already went wrong.
            return ReportOutline(
                title=self._fallback_title(),
                summary=t('report.fallbackSummary'),
                outline_source="fallback_skeleton",
                outline_error=f"{type(e).__name__}: {e}"[:400],
                sections=[
                    ReportSection(title="Executive Summary",   role="strategist",   expected_charts=["gdp"]),
                    ReportSection(title="Methodology & Key Metric Construction", role="analyst", expected_charts=["actionmix"]),
                    ReportSection(title="Situation Assessment", role="analyst",     expected_charts=["flow"]),
                    ReportSection(title="Core Findings",        role="analyst",     expected_charts=["industry", "sentiment"]),
                    ReportSection(title="Ecosystem Winners & Losers", role="analyst", expected_charts=["industry"]),
                    ReportSection(title="Scenario Analysis",    role="strategist",  expected_charts=["gdp"]),
                    ReportSection(title="Risk Register",        role="risk_officer", expected_charts=["sentiment"]),
                    ReportSection(title="Decision-relevant Implications", role="strategist", expected_charts=[]),
                ]
            )
    
    def _clean_rewrite_section(self, section, system_prompt: str,
                               previous_content: str) -> str:
        """Tool-free 'just write the chapter' rewrite. Used when the ReACT loop
        ends without a usable Final Answer (forced-finalization) or the reply is
        polluted with tool-call scaffolding — so we regenerate clean body text
        instead of shipping the scaffolding. Returns clean text, or "" on
        failure so the caller can fall back to a placeholder."""
        try:
            fb_user = (
                f"工具通道已关闭。请直接输出章节《{section.title}》的完整 Markdown 正文。\n"
                f"约束：不调用任何工具；不要输出任何 <tool_call>；不要写“让我再搜/再调用”"
                f"或“我已经调用了N次工具”这类话；不要任何前言、寒暄或解释，直接从正文开始。"
                f"所有数字只准来自系统提示中的锁定事实表，基于事实表与前文脉络做定性+定量分析。\n\n"
                f"前文脉络：\n{(previous_content or '')[:6000]}"
                + ZH_CONTROL_EN_TAIL)
            fb = (self.llm.chat(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": fb_user},
                ],
                temperature=0.4, max_tokens=4096) or "").strip()
            fb = fb.split("Final Answer:")[-1].strip()
            fb = _strip_react_scaffolding(fb)
            from .zep_tools import looks_like_llm_refusal
            if fb and not looks_like_llm_refusal(fb) and not _has_react_scaffolding(fb):
                return fb
        except Exception as e:
            logger.warning(f"clean rewrite failed: {e}")
        return ""

    def _retitle_unsupported_headings(self, outline, report_id: str) -> int:
        """Rewrite section titles that state a figure their own chapter does not.

        The outline is written before the chapters, so a title's numbers are a
        forecast of what the chapter will find. Usually harmless; occasionally
        the chapter lands somewhere else and the two ship side by side. An
        Egyptian report headed a section "Subsidy costs could rise by 35-60% by
        2027" directly above its own opening sentence, "EGP 98 billion ... to
        EGP 100-150 billion - a 2-53% increase" — the body was right, the title
        was a leftover guess. Measured over 912 shipped headings, 21% carry a
        number and 6% of those name one absent from their own chapter.

        Locking the sheet before the outline (see plan_outline) removes most of
        this. What it cannot remove is a chapter that legitimately lands away
        from the sheet's midpoint, so the title is checked once more against
        the finished text. Returns how many titles were rewritten.
        """
        bodies = {d["section_index"]: d["content"]
                  for d in ReportManager.get_generated_sections(report_id)}
        fixed = 0
        for idx, section in enumerate(getattr(outline, "sections", []) or []):
            title = getattr(section, "title", "") or ""
            claimed = {n for n in _HEADING_NUM_RE.findall(title.replace(",", ""))
                       if len(n) > 1}
            if not claimed:
                continue
            body = bodies.get(idx + 1, "")
            if not body.strip():
                continue
            present = set(_HEADING_NUM_RE.findall(body.replace(",", "")))
            missing = sorted(claimed - present)
            if not missing:
                continue
            try:
                new_title = self.llm.chat(
                    messages=[
                        {"role": "system", "content": (
                            "You retitle one chapter of a consulting report. "
                            "The current title states figures the chapter does "
                            "not contain. Rewrite it so every number in the "
                            "title appears verbatim in the chapter, keeping the "
                            "same claim, voice and length. If the chapter "
                            "supports no figure, write the title with no "
                            "figures at all. Reply with the title only — no "
                            "quotes, no preamble, no 'Title:'.")},
                        {"role": "user", "content": (
                            f"CURRENT TITLE:\n{title}\n\n"
                            f"FIGURES IT STATES THAT THE CHAPTER NEVER "
                            f"MENTIONS: {', '.join(missing)}\n\n"
                            f"CHAPTER:\n{body[:6000]}")},
                    ],
                    temperature=0.0,
                    max_tokens=200,
                ) or ""
            except Exception as e:  # noqa: BLE001
                logger.warning(f"heading repair failed for '{title[:40]}': "
                               f"{type(e).__name__}: {str(e)[:90]}")
                continue
            new_title = new_title.strip().strip('"').split("\n")[0].strip()
            # Accept only a title that is a title, and whose own figures the
            # chapter really does carry — otherwise we would trade one
            # unsupported heading for another.
            still_missing = {
                n for n in _HEADING_NUM_RE.findall(new_title.replace(",", ""))
                if len(n) > 1 and n not in present}
            if (not new_title or len(new_title) > len(title) * 2 + 40
                    or _cjk_count(new_title) or still_missing):
                logger.warning(
                    f"heading repair rejected for '{title[:40]}' "
                    f"(unsupported: {sorted(still_missing) or 'shape'})")
                continue
            logger.info(f"heading retitled: '{title[:60]}' -> '{new_title[:60]}' "
                        f"(chapter never states {', '.join(missing)})")
            section.title = new_title
            fixed += 1
        return fixed

    def _translate_exhibit_block(self, block: str) -> str:
        """Translate the reader-visible strings inside one [[exhibit]] json block.

        Chart labels are rendered to the reader like any other text, but the
        block is machine-decoded downstream — so the translation only replaces
        the original when it still parses AND keeps its `type` discriminator.
        Anything else keeps the original block: a Chinese axis label is a
        blemish, a dropped figure is a hole in the report.
        """
        m = _EXHIBIT_JSON_RE.match(block)
        if not m or not _cjk_count(block):
            return block
        try:
            obj = self.llm.chat_json(
                messages=[{"role": "system", "content": _EXHIBIT_REPAIR_SYSTEM},
                          {"role": "user", "content": m.group(1)}],
                temperature=0.0,
                max_tokens=2048,
            )
        except Exception as e:
            logger.warning(f"exhibit label translation failed ({type(e).__name__}: "
                           f"{str(e)[:120]}) — keeping the original block")
            return block
        if not isinstance(obj, dict) or not obj.get("type"):
            logger.warning("exhibit label translation returned an unusable object "
                           "— keeping the original block")
            return block
        return f"[[exhibit]]{json.dumps(obj, ensure_ascii=False)}[[/exhibit]]"

    def _enforce_english(self, text: str, section_title: str) -> str:
        """Deterministic last line of defence for the English-only product rule.

        Returns `text` untouched when it is already English. Otherwise runs ONE
        translation pass and returns it only if it verifiably improved things —
        every figure placeholder still present, not truncated, less CJK than
        before. On any doubt the original ships: a Chinese chapter is a known,
        visible defect, whereas a chapter with mangled tables or vanished
        figures is a silent one.
        """
        if not _needs_english_repair(text):
            return text

        before = _cjk_count(text)
        logger.warning(
            f"section '{section_title[:40]}': {before} CJK chars survived the "
            f"English-only directive — running the repair pass")

        protected, blocks = _protect_blocks(text)

        # Translate in CHUNKS, not in one shot.
        #
        # This pass used to send the whole chapter with max_tokens=8192 and
        # reject anything under half the input length as truncated. max_tokens
        # is a model-side ceiling — raising it does nothing — so a chapter of
        # 10k+ chars could not physically come back whole, tripped the
        # truncation guard, and shipped in Chinese. The guard was right; the
        # request was impossible. Exactly the worst chapters failed: the two
        # biggest offenders in shipped reports carried 4,776 and 4,326 CJK
        # chars, i.e. entire chapters, which is precisely what cannot fit.
        #
        # Chunking makes each request satisfiable, and the guards move
        # per-chunk: a chunk that comes back empty / truncated / short keeps
        # its ORIGINAL text instead of failing the whole chapter. Splitting is
        # on blank lines only, so a table, list or protected token is never cut
        # in half.
        chunks = _split_for_english_repair(protected)
        out_chunks: List[str] = []
        kept = 0
        for idx, chunk in enumerate(chunks):
            if not _needs_english_repair(chunk):
                out_chunks.append(chunk)      # already English — don't spend a call
                continue
            try:
                got = self.llm.chat(
                    messages=[{"role": "system", "content": _ENGLISH_REPAIR_SYSTEM},
                              {"role": "user", "content": chunk}],
                    temperature=0.0,
                    max_tokens=8192,
                )
            except Exception as e:
                logger.error(f"section '{section_title[:40]}': English repair "
                             f"chunk {idx + 1}/{len(chunks)} failed "
                             f"({type(e).__name__}: {str(e)[:120]}) — keeping it")
                out_chunks.append(chunk)
                kept += 1
                continue
            got = (got or "").strip()
            # Same three guards as before, now scoped to one chunk so a single
            # bad response costs one paragraph rather than the whole chapter.
            chunk_tokens = [i for i in range(len(blocks))
                            if _PROTECT_TOKEN.format(i) in chunk]
            if not got:
                reason = "returned nothing"
            elif any(_PROTECT_TOKEN.format(i) not in got for i in chunk_tokens):
                reason = "dropped a figure placeholder"
            elif len(got) < len(chunk) * 0.5:
                reason = f"came back {len(got)}/{len(chunk)} chars (truncated)"
            else:
                reason = ""
            if reason:
                logger.error(f"section '{section_title[:40]}': English repair "
                             f"chunk {idx + 1}/{len(chunks)} {reason} — keeping it")
                out_chunks.append(chunk)
                kept += 1
            else:
                out_chunks.append(got)

        repaired = "\n\n".join(out_chunks).strip()
        if not repaired:
            logger.error(f"section '{section_title[:40]}': English repair produced "
                         f"nothing — shipping the original")
            return text
        # Whole-chapter backstop: a placeholder lost across the rejoin (or by a
        # chunk that reported success) still means figures would vanish.
        lost = [i for i in range(len(blocks))
                if _PROTECT_TOKEN.format(i) not in repaired]
        if lost:
            logger.error(f"section '{section_title[:40]}': English repair dropped "
                         f"{len(lost)}/{len(blocks)} figure placeholder(s) — "
                         f"shipping the original")
            return text
        if kept:
            logger.warning(f"section '{section_title[:40]}': English repair kept "
                           f"{kept}/{len(chunks)} chunk(s) untranslated")

        restored = _restore_blocks(
            repaired, [self._translate_exhibit_block(b) for b in blocks])
        after = _cjk_count(restored)
        if after >= before:
            logger.error(f"section '{section_title[:40]}': English repair did not "
                         f"reduce CJK ({before} → {after}) — trying fragments")
            salvaged = self._repair_cjk_fragments(text, section_title)
            if _cjk_count(salvaged) < before:
                return salvaged
            logger.error(f"section '{section_title[:40]}': fragment repair did "
                         f"not help either — shipping the original")
            return text
        if after:
            # The chapter pass helped but did not finish the job.
            restored = self._repair_cjk_fragments(restored, section_title)
            after = _cjk_count(restored)

        logger.info(f"section '{section_title[:40]}': English repair applied "
                    f"({before} → {after} CJK chars)")
        return restored

    # How much text around a surviving CJK run to hand the model. One clause is
    # enough to translate accurately and short enough that the model cannot
    # wander off and rewrite the chapter.
    _CJK_FRAGMENT_PAD = 90

    def _repair_cjk_fragments(self, text: str, section_title: str) -> str:
        """Translate the few characters the chapter-level pass left behind.

        The chunk pass asks for a whole passage back and judges the answer by
        length and placeholders — so a reply that is a faithful copy except for
        two untranslated characters passes every guard and changes nothing. A
        shipped Japanese chapter went out reading "the tax回流 covers the
        outlay" after exactly that: `English repair did not reduce CJK (2 → 2)`.

        This asks a much smaller question — one clause, rendered in English —
        which the model answers reliably, and it splices the clause back rather
        than trusting a whole-section rewrite. Any run that still comes back
        with CJK is left alone and the caller ships what it had.
        """
        # Work on the masked text so a figure can never end up inside a window
        # the model is asked to rewrite, and restore the ORIGINAL blocks
        # afterwards — this path is a salvage, not a licence to edit exhibits.
        protected, blocks = _protect_blocks(text or "")
        runs = list(_CJK_RUN_RE.finditer(protected))
        # Masking can leave `protected` clean while the CJK sits inside a chart,
        # so the block pass at the tail has to be reachable with no prose runs
        # at all — an early `if not runs: return` skipped it entirely.
        if not runs and not any(_cjk_count(b) for b in blocks):
            return text
        out = protected
        fixed = 0
        # Right to left, so each splice leaves earlier offsets valid.
        for m in reversed(runs):
            lo = max(0, m.start() - self._CJK_FRAGMENT_PAD)
            hi = min(len(out), m.end() + self._CJK_FRAGMENT_PAD)
            fragment = out[lo:hi]
            try:
                got = self.llm.chat(
                    messages=[
                        {"role": "system", "content": (
                            "Render the fragment entirely in English. It is an "
                            "excerpt, so it may begin and end mid-sentence — "
                            "keep it that way. Change ONLY what is not already "
                            "English; leave every number, name, quotation mark "
                            "and space exactly as it is. Quoted speech is NOT "
                            "exempt: a quotation inside the fragment must come "
                            "back in English too. No CJK characters may remain "
                            "— not one, including counter words like 万 or 億, "
                            "which become the number they mean. Reply with the "
                            "fragment and nothing else.")},
                        {"role": "user", "content": fragment},
                    ],
                    temperature=0.0,
                    max_tokens=400,
                )
            except Exception as e:  # noqa: BLE001
                logger.error(f"section '{section_title[:40]}': CJK fragment "
                             f"repair failed ({type(e).__name__}: {str(e)[:90]})")
                continue
            got = (got or "").strip()
            tokens = [i for i in range(len(blocks))
                      if _PROTECT_TOKEN.format(i) in fragment]
            if (not got or _cjk_count(got)
                    or not (len(fragment) * 0.4 <= len(got) <= len(fragment) * 3)
                    or any(_PROTECT_TOKEN.format(i) not in got for i in tokens)):
                logger.error(
                    f"section '{section_title[:40]}': CJK fragment "
                    f"{m.group(0)!r} not repaired — leaving it")
                continue
            out = out[:lo] + got + out[hi:]
            fixed += 1
        if fixed:
            logger.info(f"section '{section_title[:40]}': CJK fragment repair "
                        f"cleared {fixed}/{len(runs)} run(s)")

        # Masking protects figures from the prose rewrite above, but it also
        # hides CJK that lives INSIDE a chart. Three of four leaks in one
        # shipped Japanese report were a counter word in an exhibit's caption —
        # `"delta":"Net fiscal gap −¥28万–−¥46万"` — which the prose pass can
        # never see. The block translator already guards itself (the reply must
        # parse and keep its `type`, else the original block stands), so giving
        # it a second attempt here costs one call and risks nothing.
        blocks = [self._translate_exhibit_block(b) if _cjk_count(b) else b
                  for b in blocks]
        return _restore_blocks(out, blocks)

    def _generate_section_react(
        self,
        section: ReportSection,
        outline: ReportOutline,
        previous_sections: List[str],
        progress_callback: Optional[Callable] = None,
        section_index: int = 0
    ) -> str:
        """
        使用ReACT模式生成单个章节内容
        
        ReACT循环：
        1. Thought（思考）- 分析需要什么信息
        2. Action（行动）- 调用工具获取信息
        3. Observation（观察）- 分析工具返回结果
        4. 重复直到信息足够或达到最大次数
        5. Final Answer（最终回答）- 生成章节内容
        
        Args:
            section: 要生成的章节
            outline: 完整大纲
            previous_sections: 之前章节的内容（用于保持连贯性）
            progress_callback: 进度回调
            section_index: 章节索引（用于日志记录）
            
        Returns:
            章节内容（Markdown格式）
        """
        logger.info(t('report.reactGenerateSection', title=section.title))

        # 记录章节开始日志
        if self.report_logger:
            self.report_logger.log_section_start(section.title, section_index)
        
        expected_charts_str = (
            ", ".join(section.expected_charts)
            if section.expected_charts
            else "(本章节无必嵌图表)"
        )
        system_prompt = SECTION_SYSTEM_PROMPT_TEMPLATE.format(
            report_title=outline.title,
            report_summary=outline.summary,
            simulation_requirement=self.simulation_requirement,
            section_title=section.title,
            tools_description=self._get_tools_description(),
            role_guidance=_role_guidance(section.role),
            expected_charts_str=expected_charts_str,
            chart_placeholder_guidance=CHART_PLACEHOLDER_GUIDANCE,
        )

        # Append user-config-driven hints to the system prompt:
        # - scenario_mode shapes the Scenario Analysis section
        # - economic_models are cited in the Methodology section
        # We pass these as a small addendum so the existing template
        # stays unchanged.
        config_hints = _build_config_hints(
            section_title=section.title,
            scenario_mode=self.scenario_mode,
            economic_models=self.economic_models,
            analysis_focus=self.analysis_focus,
            audience=self.audience,
            perspective=self.perspective,
            user_doc=self.user_doc,
        )
        if config_hints:
            system_prompt = f"{system_prompt}\n\n{config_hints}"

        # Length budget. Appended here rather than inlined in
        # CHART_PLACEHOLDER_GUIDANCE because that constant is passed as a VALUE
        # into SECTION_SYSTEM_PROMPT_TEMPLATE.format() — a `{word_cap}` slot in
        # it would never be substituted, and the constant is full of literal
        # JSON braces so it cannot be .format()ed itself.
        _word_cap = _section_word_cap(section.title, section_index)
        system_prompt = (
            f"{system_prompt}\n\n"
            "【本章篇幅预算 — HARD CHECK】\n"
            f"- 上限:**{_word_cap} 词**;目标落在 "
            f"{int(_word_cap * 0.7)}–{int(_word_cap * 0.85)} 词。\n"
            "- 口径:不含 `[[exhibit]]` 块里的 JSON;**表格里的字计入**。\n"
            "- 超限的 Final Answer 会被自动拒收,并要求你压缩后重交。\n"
            "- 压缩时保留全部数字/图表/引用与结论,删的是重复表述、图后复述、"
            "铺垫句和形容词。**不要用删数字或删图来达标。**\n"
        )

        # Run telemetry: the model never saw the real simulation scale, so
        # when a section (or an exhibit's `source` field) wanted to cite it,
        # it invented one — observed: a 36-profile / 1-round run whose
        # exhibit source read "simulation model (496 agents, 10 rounds)".
        # Feed the real configured scale and forbid inventing it.
        if self.agent_count or self.max_rounds:
            system_prompt = (
                f"{system_prompt}\n\n"
                "【本次运行的真实规模 — 硬性事实,不得改写】\n"
                f"- agent 总数:{self.agent_count if self.agent_count is not None else '未知'}"
                "(机构/角色 agent 与模拟公众相加的总量)\n"
                f"- 模拟轮次:{self.max_rounds if self.max_rounds is not None else '未知'}\n"
                "凡在正文、方法章节、表格或图表的 source 字段里提及模拟规模,"
                "必须逐字使用上面这两个数字。**严禁**自行编造或沿用其他报告里的"
                "agent 数 / 轮次(例如写成 '496 agents, 10 rounds' 而实际并非如此)——"
                "模拟规模是可被读者核对的事实,写错等同于伪造方法学。"
                "若上面标注为'未知',则完全不要提及具体数量,改写为 'the simulated "
                "stakeholder agents' 这类不含数字的表述。\n"
                # Two directives each mandate a count, and they are different
                # numbers: this one is every agent, the population block below
                # counts only the public sampled from microdata. A shipped
                # report obeyed both and read as self-contradictory — "100
                # simulated agents" in one paragraph, "39 simulated people" in
                # the next, with nothing saying they measure different things.
                "**这个总数与下文 POPULATION EVIDENCE 里的『simulated people』"
                "不是同一个数,后者只统计从人口微观数据抽样出来的模拟公众,是本总数"
                "的一个子集。**两个数字都要如实使用,但每次出现都必须让读者看出它"
                "数的是哪一类:总数写成 'N simulated agents',公众子集写成 "
                "'M of them are the simulated public drawn from ...'。"
                "严禁把两者当成同一个量,也严禁只报其中一个却用另一个的措辞。"
            )

        system_prompt = (
            f"{system_prompt}\n\n"
            "【方括号标签是写给你的,不是写给读者的】\n"
            "本提示里所有以 `[...]` 开头的段落(例如 `[Methodology configuration]`、"
            "`[Calibration — ...]`)都是**给你的指令标题**。执行它们,但**绝不要**"
            "把任何方括号标签写进章节正文 —— 读者看到它就知道这段是机器提示词。"
            "正文里唯一允许出现的方括号是引用标记 `[SIM]` / `[WEB]` "
            "和图表占位符 `[[exhibit]]` / `[[chart:xxx]]`。"
        )

        # Numeric discipline: every section quotes the SAME locked fact
        # sheet instead of inventing its own economics. This is the fix
        # for cross-chapter number drift (three different "final answers"
        # in one report).
        if self.fact_sheet_md:
            from .report_fact_sheet import FACT_SHEET_SECTION_DIRECTIVE
            system_prompt = (
                f"{system_prompt}\n\n"
                f"{FACT_SHEET_SECTION_DIRECTIVE.format(fact_sheet_md=self.fact_sheet_md)}"
            )

        # Same discipline for demographics. Without this the model writes
        # subgroup claims from what agents SAID, with no idea that a group had
        # three members, a +/-69pp interval, or no members at all.
        if self.population_md:
            from .population_stats import (
                PROVENANCE_DIRECTIVE as _POP_PROVENANCE,
                PROVENANCE_DIRECTIVE_UNANCHORED as _POP_PROVENANCE_NONE,
                SECTION_DIRECTIVE as _POP_DIRECTIVE,
            )
            # With no source to name, the ordinary directive — which requires a
            # dataset name and shows real ones as examples — gets obeyed by
            # inventing one. A run on a generic "Host Country" wrote "drawn
            # from US PUMS" having never touched US data.
            if "NO statistical source" in (self.population_md or ""):
                _POP_PROVENANCE = _POP_PROVENANCE_NONE
            system_prompt = (
                f"{system_prompt}\n\n"
                f"{_POP_DIRECTIVE.format(population_md=self.population_md)}"
            )
            # "Where the sample came from and how big it is" belongs in exactly
            # one chapter. Scoped the same way the calibration requirement is —
            # left in the shared block it was stamped MANDATORY, read by every
            # section, and duly written into eight places in one report.
            _t = (section.title or "").lower()
            if any(k in _t for k in ("methodolog", "key metric", "limitation")):
                system_prompt = f"{system_prompt}\n{_POP_PROVENANCE}"

        # web_search unavailable (Tavily key not set): the template marks
        # web_search MANDATORY ("HARD CHECK / 系统会自动拒收"), so with no key the
        # model cannot satisfy it and REFUSES — a live run shipped an entire
        # chapter reading "I cannot produce this chapter…". The orchestration
        # already relaxes enforcement when Tavily is off (_enforce_web_search
        # below); make the PROMPT match so the model never refuses on this basis.
        # WRITTEN IN ENGLISH and appended BEFORE the language directive: an
        # earlier Chinese version placed AFTER it planted a Chinese-language
        # signal and displaced the "write in English" instruction as the final
        # word, so sections drifted into Chinese. Keep this language-neutral and
        # let the language directive below stay last.
        try:
            from .web_search import is_configured as _ws_cfg
            _ws_available = _ws_cfg()
        except Exception:
            _ws_available = False
        if not _ws_available:
            system_prompt = f"{system_prompt}\n\n" + (
                "[WEB SEARCH UNAVAILABLE THIS RUN — this OVERRIDES the "
                "\"must call web_search\" hard rule above]\n"
                "- There is no internet retrieval this run: do NOT call "
                "web_search and do NOT treat it as required. The rule above "
                "(\"at least 1 web_search / HARD CHECK / else rejected\") is "
                "VOID for this run.\n"
                "- Still make at least one simulation-world tool call and ground "
                "the report in the simulated agents' behavior and quotes ([SIM] "
                "citations) plus your own domain knowledge; give real-world "
                "figures as hedged scenario estimates and never fabricate cited "
                "URLs.\n"
                "- In the Calibration subsection use the NOT-calibrated wording "
                "(rule 6(b) verbatim); do NOT claim the chapter cannot be "
                "produced just because no real observation is available.\n"
                "- It is STRICTLY FORBIDDEN to output any text addressed to the "
                "reader such as \"I cannot produce this chapter\" or \"the tools "
                "are unavailable, please advise\". Regardless of tool "
                "availability you MUST deliver a normal report chapter."
            )

        # Language enforcement stays LAST so it is the final instruction the
        # model reads before writing — the section must be in the report's
        # language no matter what the (Chinese) instructions above look like.
        system_prompt = (
            f"{system_prompt}\n\n{_current_date_directive()}"
            f"\n\n{_strict_language_directive()}"
        )

        # 构建用户prompt。previous_sections 现在是各章的"数字摘要"
        # （extract_numeric_digest 的产物，每章约几百字）而不是原文 —
        # 旧的 [:4000] 截断恰好把章节中后部的数字表格全部切掉，是跨章
        # 数字漂移的直接来源。这里保留一个安全上限以防摘要生成降级
        # 回退到原文片段。
        if previous_sections:
            previous_parts = []
            for sec in previous_sections:
                truncated = sec[:3000] + "..." if len(sec) > 3000 else sec
                previous_parts.append(truncated)
            previous_content = "\n\n---\n\n".join(previous_parts)
        else:
            previous_content = "（这是第一个章节）"
        
        user_prompt = SECTION_USER_PROMPT_TEMPLATE.format(
            previous_content=previous_content,
            section_title=section.title,
            simulation_requirement=self.simulation_requirement,
        ) + ZH_CONTROL_EN_TAIL

        # Extracted here, after the prompt is fully assembled, so the list
        # covers every directive this section actually received — including any
        # added later by someone who never reads this file.
        _prompt_labels = _prompt_directive_labels(system_prompt + user_prompt)
        self._section_prompt_labels = _prompt_labels

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]

        # ReACT循环
        tool_calls_count = 0
        # Iteration budget = max tool calls + 1 Final Answer + headroom
        # for web_search-rejection retries. Used to be hardcoded at 5
        # which left no room when a Final Answer got bounced for missing
        # web_search and the LLM had to come back with a tool call before
        # retrying Final Answer.
        max_iterations = self.MAX_TOOL_CALLS_PER_SECTION + 3
        # min_tool_calls used to be hardcoded at 3 — which silently
        # overrode REPORT_AGENT_MAX_TOOL_CALLS=2 from .env (every section
        # still ran 3 tool calls, defeating the speed knob entirely).
        # Cap min by max so the env value is the real ceiling.
        min_tool_calls = min(3, self.MAX_TOOL_CALLS_PER_SECTION)
        conflict_retries = 0  # 工具调用与Final Answer同时出现的连续冲突次数
        preamble_retries = 0  # 模型输出"我准备开始写"而非正文的连续次数
        # Refusal-gate retries: a Final Answer that is ITSELF an LLM refusal
        # ("I need to be direct with you: I cannot complete this task...")
        # must never ship as chapter content — one such answer once became an
        # entire published chapter. Redirect up to N times, then fall back to
        # tool-free data-only generation.
        _refusal_retries = 0
        _MAX_REFUSAL_RETRIES = 2
        used_tools = set()  # 记录已调用过的工具名
        # web_search is the only tool that hits the real internet; including
        # it in all_tools means the "unused tools" hint will explicitly
        # nudge the LLM toward it when it's been ignored.
        # Source from self.tools (already lite-path-filtered in __init__)
        # so lite runs don't nudge the LLM toward Zep tools we stripped.
        all_tools = set(self.tools.keys())
        # Hard-enforce that every section makes at least one web_search
        # call before being allowed to finalise, when Tavily is wired up.
        # Counts how many times we've already pushed back; bail to a
        # warning after 2 retries so a recalcitrant LLM can't loop us
        # forever burning tokens.
        try:
            from .web_search import is_configured as _ws_configured
            _enforce_web_search = _ws_configured()
        except Exception:
            _enforce_web_search = False
        _web_search_retries = 0
        _MAX_WEB_SEARCH_RETRIES = 2
        # Same shape as the web_search counter above, for the figure rule. Two
        # retries: enough to correct a section that simply forgot, not enough to
        # spend the section's whole budget arguing with a model that will not.
        _figure_retries = 0
        _MAX_FIGURE_RETRIES = 2
        # Same shape again, for the one figure whose arithmetic is machine-
        # checkable. Measured over 512 shipped sections: 9 waterfalls, 3 of them
        # not adding up — including a flagship Executive Summary chart.
        _waterfall_retries = 0
        _MAX_WATERFALL_RETRIES = 2
        # Claims that do not hold up: a shape word its own exhibit contradicts,
        # or execution detail this pipeline never produced. Both are pure
        # wording fixes — no re-research — so they share one budget rather than
        # each taking a slice of the section's iterations.
        _claim_retries = 0
        _MAX_CLAIM_RETRIES = 2
        # Length budget. ONE retry, not two: an over-long chapter is a quality
        # defect, not a wrong one, so it must never consume the iterations the
        # correctness gates above may still need. A single condense pass is
        # also what the failure actually calls for — the content is there, it
        # is the word count that is wrong.
        _length_retries = 0
        _MAX_LENGTH_RETRIES = 1
        # _word_cap was computed above, where it is also written into the
        # system prompt — the model is told the same number the gate enforces.

        # 报告上下文，用于InsightForge的子问题生成
        report_context = f"章节标题: {section.title}\n模拟需求: {self.simulation_requirement}"

        # Track the last status string emitted so we don't spam the
        # frontend with the same "tool 1/5" line on every iteration when
        # tool_calls_count hasn't actually changed (e.g. the LLM did a
        # text-only turn). Frontend has a fallback dedup too, but suppressing
        # the duplicate here keeps the SSE stream + DB log cleaner.
        _last_progress_msg = None

        for iteration in range(max_iterations):
            if progress_callback:
                # Section-aware progress message — previously this just
                # showed "(N/5)" with no section context, so the user
                # saw the same string repeating with N cycling and had
                # no idea which of the 6 sections was being written.
                # Now: "Section 03 · Core Findings · tool 2/5"
                title_short = (section.title or '')[:60]
                num_str = (
                    f"{section_index:02d}" if isinstance(section_index, int)
                    else "—"
                )
                msg = (
                    f"Section {num_str} · {title_short} · tool "
                    f"{tool_calls_count}/{self.MAX_TOOL_CALLS_PER_SECTION}"
                )
                if msg != _last_progress_msg:
                    progress_callback(
                        "generating",
                        int((iteration / max_iterations) * 100),
                        msg,
                    )
                    _last_progress_msg = msg

            # Inject a requirement-anchor reminder before each LLM turn
            # from iteration 2 onwards. This keeps the prediction requirement
            # in the LLM's recent context window on EVERY iteration, so the
            # model can't drift into generic essay-mode as the tool-result
            # buffer grows.
            #
            # Iteration 0 already has the initial user_prompt as the last
            # message, so we skip the injection there to avoid stacking two
            # user messages in a row (some models reject that).
            if iteration > 0 and messages and messages[-1]["role"] == "assistant":
                messages.append({
                    "role": "user",
                    "content": (
                        f"【本轮提醒】本章节必须回答: {self.simulation_requirement}\n"
                        f"下一步你要做什么？\n"
                        f"- 如果调用工具，query 中必须包含上述预测需求中的具体关键词，"
                        f"不允许用泛词（如'人群反应''未来趋势'）作为 query。\n"
                        f"- 如果进入 Final Answer，每一段都必须在回答上述预测需求的某一个具体方面。"
                    ) + ZH_CONTROL_EN_TAIL,
                })

            # 调用LLM
            response = self.llm.chat(
                messages=messages,
                temperature=0.5,
                max_tokens=4096
            )

            # 检查 LLM 返回是否为 None（API 异常或内容为空）
            if response is None:
                logger.warning(t('report.sectionIterNone', title=section.title, iteration=iteration + 1))
                # 如果还有迭代次数，添加消息并重试
                if iteration < max_iterations - 1:
                    messages.append({"role": "assistant", "content": "（响应为空）"})
                    messages.append({"role": "user",
                                     "content": "请继续生成内容。" + ZH_CONTROL_EN_TAIL})
                    continue
                # 最后一次迭代也返回 None，跳出循环进入强制收尾
                break

            logger.debug(f"LLM响应: {response[:200]}...")

            # 解析一次，复用结果
            tool_calls = self._parse_tool_calls(response)
            has_tool_calls = bool(tool_calls)
            has_final_answer = "Final Answer:" in response

            # ── 冲突处理：LLM 同时输出了工具调用和 Final Answer ──
            if has_tool_calls and has_final_answer:
                conflict_retries += 1
                logger.warning(
                    t('report.sectionConflict', title=section.title, iteration=iteration+1, conflictCount=conflict_retries)
                )

                if conflict_retries <= 2:
                    # 前两次：丢弃本次响应，要求 LLM 重新回复
                    messages.append({"role": "assistant", "content": response})
                    messages.append({
                        "role": "user",
                        "content": (
                            "【格式错误】你在一次回复中同时包含了工具调用和 Final Answer，这是不允许的。\n"
                            "每次回复只能做以下两件事之一：\n"
                            "- 调用一个工具（输出一个 <tool_call> 块，不要写 Final Answer）\n"
                            "- 输出最终内容（以 'Final Answer:' 开头，不要包含 <tool_call>）\n"
                            "请重新回复，只做其中一件事。"
                        ) + ZH_CONTROL_EN_TAIL,
                    })
                    continue
                else:
                    # 第三次：降级处理，截断到第一个工具调用，强制执行
                    logger.warning(
                        t('report.sectionConflictDowngrade', title=section.title, conflictCount=conflict_retries)
                    )
                    # Match whichever closing tag the model used; hardcoding
                    # the singular sliced nothing when it wrote </tool_calls>,
                    # leaving the conflicting Final Answer in place.
                    _close = _TOOL_CALL_CLOSE_RE.search(response)
                    if _close:
                        response = response[:_close.end()]
                        tool_calls = self._parse_tool_calls(response)
                        has_tool_calls = bool(tool_calls)
                    has_final_answer = False
                    conflict_retries = 0

            # 记录 LLM 响应日志
            if self.report_logger:
                self.report_logger.log_llm_response(
                    section_title=section.title,
                    section_index=section_index,
                    response=response,
                    iteration=iteration + 1,
                    has_tool_calls=has_tool_calls,
                    has_final_answer=has_final_answer
                )

            # A turn carrying NEITHER a tool call NOR a "Final Answer:" marker
            # is a protocol violation, not a chapter. 情况3 below used to adopt
            # it verbatim ("直接将这段内容作为最终答案，不再空转") — and that
            # shortcut bypassed EVERY acceptance gate the marked path runs. It
            # is how a planning turn shipped as chapter 4 of a real report: no
            # figure block, no [WEB] citation, ~900 chars, all three of which
            # the gates below reject on sight.
            #
            # So judge it with the same gates instead of on its wording. What
            # makes something a chapter here is structural — enough tool calls,
            # a real-world citation, at least one figure, not a refusal, ends
            # like a finished sentence — and a plan fails those no matter how
            # it phrases itself.
            adopted_without_marker = False
            if not has_tool_calls and not has_final_answer and response.strip():
                has_final_answer = True
                adopted_without_marker = True

            # ── 情况1：LLM 输出了 Final Answer ──
            if has_final_answer:
                # 工具调用次数不足，拒绝并要求继续调工具
                if tool_calls_count < min_tool_calls:
                    messages.append({"role": "assistant", "content": response})
                    unused_tools = all_tools - used_tools
                    unused_hint = f"（这些工具还未使用，推荐用一下他们: {', '.join(unused_tools)}）" if unused_tools else ""
                    messages.append({
                        "role": "user",
                        "content": REACT_INSUFFICIENT_TOOLS_MSG.format(
                            tool_calls_count=tool_calls_count,
                            min_tool_calls=min_tool_calls,
                            unused_hint=unused_hint,
                        ) + ZH_CONTROL_EN_TAIL,
                    })
                    continue

                # P2 — THIS is the acceptance gate the old comment said was not
                # needed. It was wrong: the belief was that "a plan fails the
                # structural gates no matter how it phrases itself", which
                # holds only when the turn is a plan INSTEAD of a chapter. The
                # shipped failure is a plan glued to the FRONT of a real
                # chapter, and the chapter part satisfies every gate — tool
                # count, figure, [WEB], finished sentence — so nothing
                # whole-turn can see it. Three separate leaks reached
                # production this way.
                #
                # Regenerating instead of cutting is the point. While the only
                # remedy was text surgery the detector had to be precise (a
                # false cut once destroyed 2,692 characters of a real chapter),
                # so it carried vetoes, and every veto was an escape hatch. A
                # false positive here costs one call, so the check can be
                # sensitive and carry no vetoes at all.
                #
                # Applies whether or not the turn used the marker: 8 of 14
                # observed leaks had "Final Answer:" present and narrated after
                # it, so the marker decides nothing here.
                _open_problem = _opens_with_process_talk(
                    _strip_react_scaffolding(response))
                if _open_problem and preamble_retries < 2:
                    preamble_retries += 1
                    logger.warning(
                        f"section '{section.title[:40]}': {_open_problem} — "
                        f"asking again ({preamble_retries}/2)")
                    messages.append({"role": "assistant", "content": response})
                    messages.append({
                        "role": "user",
                        "content": WRITE_IT_NOW_MSG.format(reason=_open_problem),
                    })
                    continue
                if _open_problem and not _has_body_after_head(
                        _strip_react_scaffolding(response)):
                    # Retries spent and the narration has no chapter behind it:
                    # a refusal, or a plan that never became one. P4 cannot help
                    # here — it declines to cut when too little would remain,
                    # deliberately, because shipping a stub is worse than
                    # shipping a mess. But that leaves the refusal itself as the
                    # chapter, which is how "I cannot complete this task as
                    # requested" reached a reader. There is nothing to salvage,
                    # so write the chapter again from scratch instead of cutting.
                    logger.warning(
                        f"section '{section.title[:40]}': {_open_problem}, and "
                        f"no chapter behind it after 2 requests — rewriting the "
                        f"section rather than shipping the narration")
                    _rewritten = self._clean_rewrite_section(
                        section, system_prompt, previous_content)
                    if _rewritten.strip():
                        response = _rewritten
                        final_answer = _rewritten

                # Hard enforcement: every section must hit web_search at
                # least once when Tavily is configured. Without this
                # check, prompt instructions about "always cite real
                # sources" are routinely ignored — the LLM defaults to
                # the cheaper simulation tools and treats web_search as
                # optional. Capped at _MAX_WEB_SEARCH_RETRIES so a model
                # that refuses to comply doesn't lock the section forever.
                if (_enforce_web_search
                        and "web_search" not in used_tools
                        and _web_search_retries < _MAX_WEB_SEARCH_RETRIES
                        and tool_calls_count < self.MAX_TOOL_CALLS_PER_SECTION):
                    _web_search_retries += 1
                    messages.append({"role": "assistant", "content": response})
                    messages.append({
                        "role": "user",
                        "content": (
                            "❌ 拒收 Final Answer：本章节还没有调用过 web_search 工具。\n\n"
                            "硬性规定：每个章节**必须至少调用 1 次 web_search**，用真实世界数据"
                            "（research firm / government statistics / news）支撑你的论点。"
                            "全用 insight_forge / interview_agents 这种内部模拟数据写出来的章节"
                            "可信度过低，不能进入报告。\n\n"
                            "请立刻发起一次 web_search 调用，搜索本章节最关键的真实数据点"
                            "（例如本章涉及的具体数字、机构名、政策事件）。调用格式：\n"
                            "<tool_call>\n"
                            '{"name": "web_search", "parameters": {"query": "你的搜索词", "max_results": 5}}\n'
                            "</tool_call>\n\n"
                            "工具结果返回后，再以 Final Answer: 输出章节内容，"
                            "记得至少有 1 个引用块用 [WEB] 标记并附上真实 URL。"
                        ) + ZH_CONTROL_EN_TAIL,
                    })
                    logger.info(
                        f"section '{section.title[:40]}': rejected Final Answer "
                        f"(no web_search call yet, retry {_web_search_retries}/{_MAX_WEB_SEARCH_RETRIES})"
                    )
                    continue

                # Hard enforcement, second rule: every section must carry at
                # least one figure. The prompt has asked for this ever since the
                # exhibit block was added — it sits in the section checklist as
                # "本章至少 1 个图" — and it was simply ignored. Measured across 21
                # shipped reports: 263,343 words carrying 35 [[exhibit]] blocks
                # and ZERO [[chart:xxx]] blocks, so 9 of the 21 had no figure at
                # all and the average was one figure per 7,524 words. McKinsey's
                # State of Fashion 2024 runs one per ~1,900.
                #
                # The lesson from the web_search rule above is that a checklist
                # line does not bind and a rejection loop does, so this mirrors it
                # exactly, retry cap included.
                if (_figure_retries < _MAX_FIGURE_RETRIES
                        and not _FIGURE_BLOCK_RE.search(response)):
                    _figure_retries += 1
                    messages.append({"role": "assistant", "content": response})
                    messages.append({
                        "role": "user",
                        "content": (
                            "❌ 拒收 Final Answer：本章节没有任何图表。\n\n"
                            "硬性规定：**每个章节必须至少包含 1 个 `[[exhibit]]` 数据图**。"
                            "纯文字章节的信息密度太低 —— 专业研究报告平均每 1,900 词一张图，"
                            "我们目前平均 7,500 词才有一张。\n\n"
                            "以下内容出现时必须画图，不要只用文字或表格描述：\n"
                            "  · 跨组 / 跨主体 / 跨地区的数值对比 → type: \"comparison\"\n"
                            "  · 牛 / 基准 / 熊，或任何 2 个以上情景 → type: \"scenario_range\"\n"
                            "  · 随时间变化的路径 → type: \"timeseries\"\n"
                            "  · 从毛值到净值的分解 → type: \"waterfall\"\n"
                            "  · 同一指标在多个分组上的取值 → type: \"grouped_bars\"\n\n"
                            "本章如果已经用文字或表格写了上述任何一种，**把它改成 "
                            "[[exhibit]]**，不要文字和图重复一遍。\n\n"
                            "请重新输出 Final Answer，把图表块放在它支撑的那段结论后面。"
                        ) + ZH_CONTROL_EN_TAIL,
                    })
                    logger.info(
                        f"section '{section.title[:40]}': rejected Final Answer "
                        f"(no figure block, retry {_figure_retries}/{_MAX_FIGURE_RETRIES})"
                    )
                    continue

                # Hard enforcement, third rule: a waterfall's closing bar must
                # equal the sum of the bars before it. This is the only figure
                # whose correctness is decidable without a model, and the model
                # gets to choose WHICH number was wrong — bending the total to
                # fit a range asserted elsewhere is exactly how the shipped
                # 100 − 6.5 − 5 = 82.5 chart happened, so recomputing the total
                # here would have silently endorsed the wrong side.
                _wf_errors = _waterfall_arithmetic_errors(response)
                if _wf_errors and _waterfall_retries < _MAX_WATERFALL_RETRIES:
                    _waterfall_retries += 1
                    messages.append({"role": "assistant", "content": response})
                    messages.append({
                        "role": "user",
                        "content": (
                            "❌ 拒收 Final Answer：瀑布图的加减法不成立。\n\n"
                            + "\n".join(f"- {e}" for e in _wf_errors)
                            + "\n\n瀑布图的收尾栏在定义上就等于前面各栏之和。"
                            "请判断是哪一边错了 —— 是某一步的数值，还是收尾的合计 ——"
                            "然后**同时**改正 [[exhibit]] 里的数字和正文里复述这段"
                            "算式的文字，让两者一致。不要为了让结果落进别处声称的"
                            "区间而把合计写死：如果算出来的数落在区间外，那就改区间"
                            "或改分项，不要留下一个对不上的加减法。\n"
                            "改好后重新输出完整的 Final Answer。"
                        ) + ZH_CONTROL_EN_TAIL,
                    })
                    logger.info(
                        f"section '{section.title[:40]}': rejected Final Answer "
                        f"(waterfall does not add up, retry "
                        f"{_waterfall_retries}/{_MAX_WATERFALL_RETRIES}): "
                        f"{_wf_errors[0][:110]}"
                    )
                    continue

                # Hard enforcement, fourth rule: claims the report cannot back.
                # A shape word contradicted by its own exhibit, and execution
                # detail no run produced ("1,000 stochastic draws") — measured
                # across 512 shipped sections, the latter appeared in 7 sections
                # of 4 different reports, i.e. in every report that selected an
                # analytical lens.
                _claim_errors = (_shape_claim_errors(response)
                                 + _fabricated_method_claims(
                                     response, self.economic_models)
                                 + _unsourced_population_claims(
                                     response, self.population_md)
                                 # Calibration rows that never converted the
                                 # currency. Folded in here because the fix is
                                 # the same shape as the others — correct the
                                 # number or drop the deviation claim — and it
                                 # needs no new research.
                                 + _cross_currency_calibration_errors(response)
                                 # An exhibit caption that measures a money
                                 # axis in percentage points. Same shape of fix
                                 # as the rest of this gate: reword, no new
                                 # research.
                                 + _exhibit_axis_claim_errors(response)
                                 # Bold that opens in one table cell and
                                 # closes in another — the renderer prints the
                                 # asterisks. Pure wording fix, same gate.
                                 + _table_markup_errors(response)
                                 # Bold that never closes inside a paragraph
                                 # — same failure, same fix, outside tables.
                                 + _bold_markup_errors(response)
                                 # Metric keys quoted where the label belongs.
                                 # Wording fix, same gate.
                                 + _fact_sheet_key_leaks(
                                     response, getattr(self, "fact_sheet", None)))
                # Directive headers copied out of this very prompt. Folded in
                # here rather than given its own budget: like the others, the
                # fix is a wording change, not new research.
                _echoes = _prompt_label_echoes(response, _prompt_labels)
                if _echoes:
                    _claim_errors.append(
                        "正文里出现了 " + "、".join(f"「{e}」" for e in _echoes)
                        + " —— 这些是 prompt 给你的指令标题,不是报告内容。"
                        "任何方括号标签都不得出现在正文里"
                    )
                if _claim_errors and _claim_retries < _MAX_CLAIM_RETRIES:
                    _claim_retries += 1
                    messages.append({"role": "assistant", "content": response})
                    messages.append({
                        "role": "user",
                        "content": (
                            "❌ 拒收 Final Answer：本章有站不住的断言。\n\n"
                            + "\n".join(f"- {e}" for e in _claim_errors)
                            + "\n\n处理方式：\n"
                            "1. 形状断言（U 形 / 倒 U 形 / 驼峰形）—— 若相邻区间"
                            "互相重叠，就**不要用任何形状词**，改成直述事实"
                            "（例如 'the largest increase is in the 60–64 band'）。"
                            "形状词一旦改了，本章标题、正文、图表标题里**每一处**"
                            "都要一起改，不能只改图。\n"
                            "2. 执行细节 —— 本次运行是 agent-based 模拟加综合，"
                            "没有采样器、没有求解器、没有投入产出表。分析视角只能"
                            "用来说明「这个视角让我们看见什么」，**绝不能**写抽样"
                            "次数、求解过程，也不能把某个具体数字归因给某个方法。"
                            "所有数字都来自模拟与锁定事实表。\n"
                            "2b. 跨币种校准 —— 若上面指出某行把两种货币的相同数字"
                            "当成同一个量：要么按真实汇率把观测值换算成本报告的"
                            "货币再算偏差，要么**明说这是代理指标**并把偏差写成"
                            "「not quantifiable (different currency, no official "
                            "conversion)」。**绝不允许**写成 0% / \"currency-"
                            "adjusted\" 而实际没换算 —— 那不是校准，是把汇率误差"
                            "包装成一致性。\n"
                            "3. 人口数据来源 —— 若上面指出本次运行没有统计源，"
                            "就必须写成「drawn from a model-estimated "
                            "demographic composition (no statistical source)」"
                            "这类表述，**绝不能**写 microdata / census / "
                            "official statistics / PUMS。维度名叫 "
                            "income_quintile、settlement_type 并不代表它们来自"
                            "调查数据 —— 那些名字同样是模型估的。\n"
                            "改好后重新输出完整的 Final Answer。"
                        ) + ZH_CONTROL_EN_TAIL,
                    })
                    logger.info(
                        f"section '{section.title[:40]}': rejected Final Answer "
                        f"(unsupported claim, retry "
                        f"{_claim_retries}/{_MAX_CLAIM_RETRIES}): "
                        f"{_claim_errors[0][:110]}"
                    )
                    continue

                # Hard enforcement, fifth rule: the chapter has a word ceiling.
                # Placed LAST on purpose — every gate above is about the chapter
                # being wrong, this one is about it being long, and a condense
                # pass must never pre-empt a correctness fix. Running it last
                # also means we only ever condense text that already passed.
                _words = _prose_word_count(response)
                # Leave room for the rewrite itself, and no more.
                #
                # This reserved TWO iterations when the forced-final salvage
                # still handled length — the idea being that the salvage would
                # catch what this skipped. That salvage is now cross-currency
                # only (post-hoc condensing never worked and was removed), so
                # the reservation protects nothing and costs the check itself.
                #
                # What it cost, measured on proj_e1035605470d with
                # REPORT_AGENT_MAX_TOOL_CALLS=3: max_iterations is 6 and
                # min_tool_calls is 3, so the first Final Answer lands at
                # iteration 3 and `iteration < 4` gave the length gate exactly
                # one shot. Any correctness gate firing first consumed it, and
                # three sections shipped at 1,579 / 1,415 / 1,303 words having
                # NEVER been length-checked. Length is last in the gate chain,
                # so correctness still gets first claim on the iterations.
                _room_for_length_retry = iteration < max_iterations - 1
                if (_words > _word_cap and _room_for_length_retry
                        and _length_retries < _MAX_LENGTH_RETRIES):
                    _length_retries += 1
                    _target = int(_word_cap * 0.85)
                    messages.append({"role": "assistant", "content": response})
                    messages.append({
                        "role": "user",
                        "content": (
                            # REWRITE, not condense. Measured across four runs:
                            # asking this model to shorten existing text moves
                            # 0-5% (three separate designs, one of them told it
                            # "you are at 1,089 words, cut 453" and it deleted
                            # 11). Asking it to WRITE to a length works — the
                            # executive summary fell 1,357 -> 664 under a write-
                            # time budget, and the one section that got the
                            # budget in its force-final instruction came in at
                            # 963 against a 1,100 cap. So this message no longer
                            # says "compress"; it says "write it again, this
                            # long".
                            f"❌ 拒收 Final Answer：本章 {_words} 词，超过 "
                            f"{_word_cap} 词上限。\n\n"
                            f"**请重写本章，直接按 {_target} 词的篇幅写。**"
                            "不要拿上一版来删改 —— 从头写一版更短的。\n\n"
                            "怎么写才能自然地落在这个长度：\n"
                            "1. **先定本章唯一的那个结论**，然后只留支撑它的证据；\n"
                            "2. 每个论点只说一次，说完就走；\n"
                            "3. 图表后面最多一句，写它**意味着什么**，不写它显示了什么；\n"
                            "4. 不写铺垫句、过渡句、\"值得注意的是\"这类无信息量的引导语。\n\n"
                            "**必须带上**：每一个 `[[exhibit]]` / `[[chart:xxx]]` 块、"
                            "本章的关键数字与单位、[SIM] / [WEB] 引用与 URL、本章结论。\n"
                            "**不要**靠删数字、删图、删引用来达标 —— 那是把可信度"
                            "换篇幅，比超长更糟。也不要把正文搬进表格里充数。"
                        ) + ZH_CONTROL_EN_TAIL,
                    })
                    logger.info(
                        f"section '{section.title[:40]}': rejected Final Answer "
                        f"({_words} words > cap {_word_cap}, retry "
                        f"{_length_retries}/{_MAX_LENGTH_RETRIES})"
                    )
                    continue
                if _words > _word_cap:
                    # Budget exceeded and the condense pass is spent. Ship it —
                    # a long chapter beats no chapter — but say so, because this
                    # is the number to watch when checking whether the budget
                    # actually took.
                    logger.warning(
                        f"section '{section.title[:40]}': shipping at {_words} "
                        f"words, over the {_word_cap} cap (condense pass spent)")

                # 正常结束
                final_answer = response.split("Final Answer:")[-1].strip()
                if adopted_without_marker:
                    # No marker to split on, so the whole turn is the candidate
                    # — strip the ReACT chatter 情况3 used to strip.
                    final_answer = _strip_react_scaffolding(final_answer)

                    # The figure gate above gives up after _MAX_FIGURE_RETRIES
                    # so a stubborn model can't lock the section — which means a
                    # turn that is not a chapter at all would still be adopted
                    # on the third pass. A turn that BOTH skipped the
                    # "Final Answer:" protocol AND produced no figure across
                    # every pushback is the shape of the plan leak, so spend one
                    # tool-free rewrite rather than ship it. Structural test, no
                    # phrase matching: a reworded or silent plan fails it too.
                    if not _FIGURE_BLOCK_RE.search(final_answer):
                        logger.warning(
                            f"section '{section.title[:40]}': marker-less reply "
                            f"still has no figure after {_figure_retries} "
                            f"pushback(s) — one clean rewrite instead of "
                            f"adopting it")
                        final_answer = (
                            self._clean_rewrite_section(
                                section, system_prompt, previous_content)
                            or final_answer
                        )
                    else:
                        logger.info(
                            f"section '{section.title[:40]}': reply had no "
                            f"'Final Answer:' marker — accepted on structure "
                            f"(passed the same gates as a marked answer)")

                # ── Refusal gate ──
                from .zep_tools import looks_like_llm_refusal
                if looks_like_llm_refusal(final_answer):
                    if _refusal_retries < _MAX_REFUSAL_RETRIES:
                        _refusal_retries += 1
                        logger.warning(
                            f"section '{section.title[:40]}': Final Answer is an "
                            f"LLM refusal — redirecting to data-only writing "
                            f"(retry {_refusal_retries}/{_MAX_REFUSAL_RETRIES})")
                        messages.append({"role": "assistant", "content": response})
                        messages.append({"role": "user", "content": (
                            "❌ 拒收：这不是章节内容。说明一下情况：这是一个多智能体"
                            "模拟系统的分析报告，[SIM] 标注本身就向读者声明了引语来自"
                            "模拟，不存在欺骗。本轮部分模拟采访没有可用数据也没关系——"
                            "**不要引用任何采访内容**，改用以下材料直接写出本章：\n"
                            "1. 系统提示中的锁定事实表（所有数字的唯一来源）\n"
                            "2. 已获得的 web_search 真实来源\n"
                            "3. 前文章节的分析脉络\n"
                            "缺乏一手引语属于正常数据缺口，可在文中如实说明一句。"
                            "现在请以 Final Answer: 直接输出本章完整 Markdown 正文."
                            + ZH_CONTROL_EN_TAIL)})
                        continue
                    # Redirects exhausted — tool-free, data-only fallback so
                    # the chapter is thin-but-honest instead of a refusal.
                    logger.warning(
                        f"section '{section.title[:40]}': refusal persisted after "
                        f"{_MAX_REFUSAL_RETRIES} redirects — using data-only fallback")
                    try:
                        fb_user = (
                            f"请直接输出章节《{section.title}》的完整 Markdown 正文。\n"
                            f"约束：不调用任何工具；不引用任何 [SIM]/采访内容（本轮无"
                            f"可用采访数据，属正常数据缺口，可在文中说明一句）；所有"
                            f"数字只准来自系统提示中的锁定事实表；基于事实表与前文脉络"
                            f"做定性+定量分析。不要任何前言或解释，直接输出正文。\n\n"
                            f"前文脉络：\n{previous_content[:6000]}"
                            + ZH_CONTROL_EN_TAIL)
                        fb = (self.llm.chat(
                            messages=[
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": fb_user},
                            ],
                            temperature=0.4, max_tokens=4096) or "").strip()
                        fb = fb.split("Final Answer:")[-1].strip()
                        if fb and not looks_like_llm_refusal(fb):
                            if self.report_logger:
                                self.report_logger.log_section_content(
                                    section_title=section.title,
                                    section_index=section_index,
                                    content=fb,
                                    tool_calls_count=tool_calls_count)
                            return fb
                    except Exception as e:
                        logger.warning(f"data-only fallback failed: {e}")
                    # Last resort: an honest short placeholder beats a refusal.
                    return ("（本章正文生成失败：模型连续拒绝输出。本章对应的情景"
                            "数字请参见报告其他章节与锁定事实表。）")

                # Truncation guard: a Final Answer stopping mid-sentence
                # almost always means max_tokens was hit (an Executive
                # Summary once shipped ending on "The difference is **SGD
                # 100"). One continuation round patches the tail; capped at
                # one so a weird ending can't loop us.
                if len(final_answer) > 500 and not _ends_like_sentence(final_answer):
                    try:
                        logger.info(
                            f"section '{section.title[:40]}': Final Answer looks "
                            f"truncated (ends ...{final_answer[-40:]!r}); requesting "
                            f"one continuation")
                        messages.append({"role": "assistant", "content": response})
                        messages.append({"role": "user", "content": (
                            "你的 Final Answer 在句子中间被截断了。请从截断处直接继续，"
                            "补完剩余内容：不要重复已输出的文字，不要写 'Final Answer:' "
                            "前缀，不要加任何说明。" + ZH_CONTROL_EN_TAIL)})
                        _cont = (self.llm.chat(messages=messages,
                                               temperature=0.4,
                                               max_tokens=4096) or "").strip()
                        _cont = _cont.split("Final Answer:")[-1].strip()
                        if _cont:
                            final_answer = f"{final_answer}{_cont}" \
                                if _cont[0] in ",.;:)]}%，。；：）】" \
                                else f"{final_answer} {_cont}"
                    except Exception as e:
                        logger.warning(f"truncation continuation failed: {e}")

                logger.info(t('report.sectionGenDone', title=section.title, count=tool_calls_count))

                if self.report_logger:
                    self.report_logger.log_section_content(
                        section_title=section.title,
                        section_index=section_index,
                        content=final_answer,
                        tool_calls_count=tool_calls_count
                    )
                return final_answer

            # ── 情况2：LLM 尝试调用工具 ──
            if has_tool_calls:
                # 工具额度已耗尽 → 明确告知，要求输出 Final Answer
                if tool_calls_count >= self.MAX_TOOL_CALLS_PER_SECTION:
                    messages.append({"role": "assistant", "content": response})
                    messages.append({
                        "role": "user",
                        "content": REACT_TOOL_LIMIT_MSG.format(
                            tool_calls_count=tool_calls_count,
                            max_tool_calls=self.MAX_TOOL_CALLS_PER_SECTION,
                        ) + ZH_CONTROL_EN_TAIL,
                    })
                    continue

                # 只执行第一个工具调用
                call = tool_calls[0]
                if len(tool_calls) > 1:
                    logger.info(t('report.multiToolOnlyFirst', total=len(tool_calls), toolName=call['name']))

                if self.report_logger:
                    self.report_logger.log_tool_call(
                        section_title=section.title,
                        section_index=section_index,
                        tool_name=call["name"],
                        parameters=call.get("parameters", {}),
                        iteration=iteration + 1
                    )

                result = self._execute_tool(
                    call["name"],
                    call.get("parameters", {}),
                    report_context=report_context
                )

                if self.report_logger:
                    self.report_logger.log_tool_result(
                        section_title=section.title,
                        section_index=section_index,
                        tool_name=call["name"],
                        result=result,
                        iteration=iteration + 1
                    )

                tool_calls_count += 1
                used_tools.add(call['name'])

                # 构建未使用工具提示
                unused_tools = all_tools - used_tools
                unused_hint = ""
                if unused_tools and tool_calls_count < self.MAX_TOOL_CALLS_PER_SECTION:
                    unused_hint = REACT_UNUSED_TOOLS_HINT.format(unused_list="、".join(unused_tools))

                messages.append({"role": "assistant", "content": response})
                messages.append({
                    "role": "user",
                    "content": REACT_OBSERVATION_TEMPLATE.format(
                        tool_name=call["name"],
                        result=result,
                        tool_calls_count=tool_calls_count,
                        max_tool_calls=self.MAX_TOOL_CALLS_PER_SECTION,
                        used_tools_str=", ".join(used_tools),
                        unused_hint=unused_hint,
                    ) + ZH_CONTROL_EN_TAIL,
                })
                continue

            # ── 情况3：空响应（既没有工具调用，也没有任何正文）──
            # A non-empty marker-less turn is now routed into 情况1 above and
            # judged by the acceptance gates, so only a blank reply reaches
            # here — the earlier empty-response handler covers every iteration
            # but the last one.
            messages.append({"role": "assistant", "content": response})

            if tool_calls_count < min_tool_calls:
                # 工具调用次数不足，推荐未用过的工具
                unused_tools = all_tools - used_tools
                unused_hint = f"（这些工具还未使用，推荐用一下他们: {', '.join(unused_tools)}）" if unused_tools else ""

                messages.append({
                    "role": "user",
                    "content": REACT_INSUFFICIENT_TOOLS_MSG_ALT.format(
                        tool_calls_count=tool_calls_count,
                        min_tool_calls=min_tool_calls,
                        unused_hint=unused_hint,
                    ) + ZH_CONTROL_EN_TAIL,
                })
                continue

            logger.info(t('report.sectionNoPrefix', title=section.title, count=tool_calls_count))
            final_answer = _strip_react_scaffolding(response)

            if len(final_answer) != len(response.strip()):
                logger.info(f"section '{section.title[:40]}': stripped "
                            f"{len(response.strip()) - len(final_answer)} chars of "
                            f"ReAct scaffolding before adopting the output")

            if self.report_logger:
                self.report_logger.log_section_content(
                    section_title=section.title,
                    section_index=section_index,
                    content=final_answer,
                    tool_calls_count=tool_calls_count
                )
            return final_answer
        
        # 达到最大迭代次数，强制生成内容
        logger.warning(t('report.sectionMaxIter', title=section.title))
        messages.append({"role": "user",
                         "content": _react_force_final_msg(
                             _section_word_cap(section.title, section_index))
                         + ZH_CONTROL_EN_TAIL})
        
        response = self.llm.chat(
            messages=messages,
            temperature=0.5,
            max_tokens=4096
        )

        # Extract the chapter body from the forced-final reply. The old code
        # did `else: final_answer = response`, shipping a raw model turn
        # verbatim when it lacked a "Final Answer:" marker — so a model still
        # stuck in ReACT mode leaked its reasoning + a <tool_call> block as the
        # whole chapter. Now: if the reply still carries tool-call scaffolding
        # (or is too thin to be a real chapter), do ONE clean, tool-free rewrite
        # instead of shipping the scaffolding.
        if response is None:
            logger.error(t('report.sectionForceFailed', title=section.title))
            final_answer = t('report.sectionGenFailedContent')
        else:
            final_answer = (
                response.split("Final Answer:")[-1] if "Final Answer:" in response
                else response
            ).strip()
            sanitized = _strip_react_scaffolding(final_answer)
            if (_has_react_scaffolding(final_answer)
                    or _is_unfinished_preamble(sanitized)
                    or len(sanitized) < 200):
                logger.warning(
                    f"section '{section.title[:40]}': forced-final reply was "
                    f"tool-call/ReACT scaffolding, a plan announcement, or too "
                    f"thin — doing one clean rewrite")
                final_answer = (
                    self._clean_rewrite_section(section, system_prompt, previous_content)
                    or sanitized
                    or t('report.sectionGenFailedContent')
                )
            else:
                final_answer = sanitized

        # ── Forced-final salvage pass ────────────────────────────────────
        #
        # A section that runs out of ReACT iterations never reaches any of the
        # acceptance gates above (web_search, figure, waterfall arithmetic,
        # unsupported claims, cross-currency calibration, word budget) — they
        # all work by rejecting a Final Answer and asking again, and there is
        # no "again" left. Measured on proj_1f6a97f4da7a, 6 of 7 sections ended
        # here, so the gates applied to exactly one.
        #
        # Only the cross-currency check runs here, and only because it is a
        # CREDIBILITY defect the forced path would otherwise ship silently —
        # the AED-10,000-equals-USD-10,000 row from proj_a19a9b1c1e4f is the
        # case this exists for.
        #
        # LENGTH IS DELIBERATELY NOT SALVAGED HERE. Four designs were tried and
        # measured over four verification runs — an in-conversation condense
        # retry, a dedicated condense prompt, a prose-only masked condense with
        # an explicit numeric target, and a second pass on top of any of them.
        # Best result 5%, typical result 0%; the final run condensed 1129->1129,
        # 1156->1156 and 682->682 words, three no-ops out of three. This model
        # does not delete text it has already written, at any prompt. What DOES
        # work is giving it the budget before it writes — see
        # _react_force_final_msg() and the rewrite-style length rejection in the
        # loop above. Re-adding a condense pass here would spend one LLM call
        # per over-long section to change nothing.
        # A waterfall that does not add up is the one defect a reader spots
        # without reading: the chart's own bars contradict the number printed
        # beside them. Unlike the length and prose gates, it is decidable in
        # code, so the forced-final path fixes or removes it rather than
        # shipping it.
        try:
            _wf_before = _waterfall_arithmetic_errors(final_answer)
            if _wf_before:
                final_answer, _wf_notes = _repair_waterfalls_from_bridges(
                    final_answer, getattr(self, "fact_sheet", None))
                for _n in _wf_notes:
                    logger.warning(f"section '{section.title[:40]}': "
                                   f"forced-final waterfall — {_n}")
        except Exception as _e:  # noqa: BLE001
            logger.warning(f"section '{section.title[:40]}': waterfall salvage "
                           f"skipped ({type(_e).__name__}: {str(_e)[:100]})")

        # Two more defects the gates catch on the normal path and this path
        # used to ship: unpaired bold (a Brazilian "bps.**** Three components")
        # and fact-sheet keys quoted as prose (a Chilean "(fact sheet,
        # annual_fiscal_revenue_lithium_clp and …)"). Both have exact,
        # model-free repairs, so they run here rather than being logged.
        try:
            final_answer, _nb = _repair_bold_markup(final_answer)
            final_answer, _nk = _replace_leaked_keys(
                final_answer, getattr(self, "fact_sheet", None))
            if _nb or _nk:
                logger.warning(f"section '{section.title[:40]}': forced-final "
                               f"repaired {_nb} bold paragraph(s), replaced "
                               f"{_nk} leaked key(s) with labels")
        except Exception as _e:  # noqa: BLE001
            logger.warning(f"section '{section.title[:40]}': markup/key salvage "
                           f"skipped ({type(_e).__name__}: {str(_e)[:100]})")

        try:
            _ccy = _cross_currency_calibration_errors(final_answer)
            if _ccy:
                logger.warning(
                    f"section '{section.title[:40]}': forced-final has a "
                    f"cross-currency calibration defect — {_ccy[0][:100]}")
                _figs_before = len(_FIGURE_BLOCK_RE.findall(final_answer))
                _fixed = self.llm.chat(
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": (
                            "下面是本章已完成的正文。**只修下面这一个问题，"
                            "其余一字不动**：\n"
                            + "\n".join(f"- {e}" for e in _ccy)
                            + "\n\n处理方式：要么按真实汇率把观测值换算成本报告的"
                            "货币再算偏差，要么明说这是代理指标并把偏差写成 "
                            "「not quantifiable (different currency, no official "
                            "conversion)」。**绝不允许**写成 0% / "
                            "\"currency-adjusted\" 而实际没换算。\n"
                            "直接输出修订后的完整章节正文，不要任何前言。\n\n"
                            "---\n" + final_answer)},
                    ],
                    temperature=0.1,
                    max_tokens=8192,
                ) or ""
                _fixed = _fixed.strip()
                if (_fixed
                        and len(_FIGURE_BLOCK_RE.findall(_fixed)) >= _figs_before
                        and _prose_word_count(_fixed) >= _prose_word_count(final_answer) * 0.7
                        and not _cross_currency_calibration_errors(_fixed)):
                    logger.info(f"section '{section.title[:40]}': forced-final "
                                f"cross-currency defect repaired")
                    final_answer = _fixed
                else:
                    logger.warning(
                        f"section '{section.title[:40]}': cross-currency repair "
                        f"rejected — shipping the original, defect stands")
        except Exception as _e:  # noqa: BLE001
            logger.warning(f"section '{section.title[:40]}': forced-final salvage "
                           f"skipped ({type(_e).__name__}: {str(_e)[:100]})")

        # 记录章节内容生成完成日志
        if self.report_logger:
            self.report_logger.log_section_content(
                section_title=section.title,
                section_index=section_index,
                content=final_answer,
                tool_calls_count=tool_calls_count
            )
        
        return final_answer
    
    def generate_report(
        self, 
        progress_callback: Optional[Callable[[str, int, str], None]] = None,
        report_id: Optional[str] = None
    ) -> Report:
        """
        生成完整报告（分章节实时输出）
        
        每个章节生成完成后立即保存到文件夹，不需要等待整个报告完成。
        文件结构：
        reports/{report_id}/
            meta.json       - 报告元信息
            outline.json    - 报告大纲
            progress.json   - 生成进度
            section_01.md   - 第1章节
            section_02.md   - 第2章节
            ...
            full_report.md  - 完整报告
        
        Args:
            progress_callback: 进度回调函数 (stage, progress, message)
            report_id: 报告ID（可选，如果不传则自动生成）
            
        Returns:
            Report: 完整报告
        """
        import uuid

        # Reset this thread's web_search history so we only capture
        # queries from THIS report run. gunicorn's gthread workers are
        # pooled — the same thread may have handled a previous report
        # and left stale entries in thread-local.
        try:
            from .web_search import reset_session
            reset_session()
        except Exception:
            pass

        # 如果没有传入 report_id，则自动生成
        if not report_id:
            report_id = f"report_{uuid.uuid4().hex[:12]}"
        start_time = datetime.now()
        
        report = Report(
            report_id=report_id,
            simulation_id=self.simulation_id,
            graph_id=self.graph_id,
            simulation_requirement=self.simulation_requirement,
            status=ReportStatus.PENDING,
            created_at=datetime.now().isoformat()
        )
        
        # 已完成的章节标题列表（用于进度追踪）
        completed_section_titles = []
        
        try:
            # 初始化：创建报告文件夹并保存初始状态
            ReportManager._ensure_report_folder(report_id)
            
            # 初始化日志记录器（结构化日志 agent_log.jsonl）
            self.report_logger = ReportLogger(report_id)
            self.report_logger.log_start(
                simulation_id=self.simulation_id,
                graph_id=self.graph_id,
                simulation_requirement=self.simulation_requirement
            )
            
            # 初始化控制台日志记录器（console_log.txt）
            self.console_logger = ReportConsoleLogger(report_id)
            
            ReportManager.update_progress(
                report_id, "pending", 0, t('progress.initReport'),
                completed_sections=[]
            )
            ReportManager.save_report(report)
            
            # 阶段1: 数字事实表 — 在大纲和章节动笔之前锁定全报告的数字
            # 口径（总量/分行业/三情景/就业等），代码侧校验算术，之后每个
            # 章节的 system prompt 都携带这张表。失败时静默跳过，章节
            # 生成回退到旧行为。开关：REPORT_FACT_SHEET（默认开）。
            from .report_fact_sheet import (
                env_on as _fs_env_on,
                build_fact_sheet as _build_fact_sheet,
                collect_web_context as _fs_web_context,
                collect_unit_estimates as _fs_unit_estimates,
                render_fact_sheet_md as _render_fact_sheet_md,
            )
            self.fact_sheet = None
            self.fact_sheet_md = None

            if _fs_env_on("REPORT_FACT_SHEET"):
                ReportManager.update_progress(
                    report_id, "planning", 17,
                    "Locking numeric baseline (fact sheet)...",
                    completed_sections=[]
                )
                if progress_callback:
                    progress_callback("planning", 17,
                                      "Locking numeric baseline (fact sheet)...")
                # Poll the simulated units for their OWN numeric positions
                # before locking anything. Until this existed the sheet never
                # saw the run's output, so the locked headline was free to
                # contradict the body — twice observed against known answers,
                # once clipping the units' top end and once sitting entirely
                # above the unit that owned the cell. Gate: REPORT_UNIT_COVERAGE.
                _unit_estimates = None
                if _fs_env_on("REPORT_UNIT_COVERAGE") and "interview_agents" in self.tools:
                    _unit_estimates = _fs_unit_estimates(
                        lambda topic, n: self._execute_tool(
                            "interview_agents",
                            {"interview_topic": topic, "max_agents": n}),
                        self.simulation_requirement,
                        llm=self.llm,
                    )

                _web_ctx = _fs_web_context(self.simulation_requirement,
                                           llm=self.llm,
                                           countries=self.countries)
                try:
                    if self.baseline_anchors:
                        from .baseline_rag import render_report_baseline_md as _render_ba_md
                        _ba_ctx = _render_ba_md(self.baseline_anchors)
                        if _ba_ctx:
                            _web_ctx = (_ba_ctx + "\n\n" + (_web_ctx or "")).strip()
                except Exception as _be:  # noqa: BLE001
                    logger.warning(f"baseline_anchors web_context merge skipped: {_be}")

                self.fact_sheet = _build_fact_sheet(
                    self.llm,
                    self.simulation_requirement,
                    time_horizon=getattr(self, "time_horizon", "4w"),
                    scenario_mode=self.scenario_mode,
                    user_doc=self.user_doc,
                    unit_estimates=_unit_estimates,
                    # Domain-adaptive KPI anchor: lock the panel's metrics to
                    # this topic's real key variables from the world model.
                    key_variables=self.key_variables,
                    # Jurisdiction the run is about — baseline_facts must be
                    # judged against THIS country, and a foreign figure has to
                    # be labelled a proxy rather than passed off as observed.
                    countries=self.countries,
                    # C1: real simulated no-event baseline → report deviations.
                    baseline_summary=self.baseline_summary,
                    # llm enables baseline-fact query planning: up to 3 web
                    # searches so real-world numbers (airport throughput, tax
                    # rate, venue capacity) land in baseline_facts verified.
                    # countries steers the queries at the right jurisdiction —
                    # without it "DRG base rate" returns US Medicare every time.
                    web_context=_web_ctx,
                )
                if self.fact_sheet:
                    self.fact_sheet_md = _render_fact_sheet_md(self.fact_sheet)
                    # Provenance is a property of the SHEET, so it is computed
                    # the moment the sheet exists — not inside the consistency
                    # audit block, which is separately gated and would take the
                    # reader's source table down with it when switched off.
                    try:
                        from .report_fact_sheet import provenance_summary as _prov
                        self._provenance = _prov(self.fact_sheet)
                        if self._provenance:
                            logger.info(
                                f"provenance: {self._provenance['counts']} "
                                f"({self._provenance['external_share']:.0%} "
                                f"externally sourced)")
                    except Exception as e:  # noqa: BLE001
                        logger.warning(f"provenance summary skipped: {e}")
                    try:
                        _fs_path = os.path.join(
                            ReportManager._get_report_folder(report_id),
                            "fact_sheet.json")
                        with open(_fs_path, "w", encoding="utf-8") as f:
                            json.dump(self.fact_sheet, f, ensure_ascii=False, indent=2)
                        logger.info(f"fact sheet saved: {_fs_path}")
                    except Exception as e:
                        logger.warning(f"fact sheet save failed (non-fatal): {e}")
                else:
                    logger.warning("fact sheet unavailable — sections will "
                                   "generate without numeric locking")

                # P0-1: Build deterministic Python calculation ledger so macro/financial
                # totals & interval bounds are computed by AST evaluation rather than
                # LLM arithmetic, then locked into every section's prompt context.
                try:
                    from .economic_ledger import (
                        build_economic_ledger as _build_ledger,
                        audit_ledger_consistency as _audit_ledger,
                        render_ledger_for_prompt as _render_ledger_prompt,
                    )
                    self.economic_ledger = _build_ledger(
                        self.llm,
                        self.simulation_requirement,
                        fact_sheet=self.fact_sheet,
                        world_state=self.world_state,
                        baseline_anchors=self.baseline_anchors,
                        unit_estimates=_unit_estimates,
                    )
                    if self.economic_ledger and self.economic_ledger.get("computed"):
                        _l_audit = bool(_audit_ledger(self.economic_ledger))
                        self.economic_ledger["audit_passed"] = _l_audit
                        _l_path = os.path.join(
                            ReportManager._get_report_folder(report_id),
                            "calculation_ledger.json")
                        with open(_l_path, "w", encoding="utf-8") as f:
                            json.dump(self.economic_ledger, f, ensure_ascii=False, indent=2)
                        logger.info(
                            f"economic ledger saved: {len(self.economic_ledger['computed'])} "
                            f"formulas, passed={_l_audit} -> {_l_path}"
                        )
                        _l_prompt = _render_ledger_prompt(self.economic_ledger)
                        if _l_prompt:
                            self.fact_sheet_md = (
                                (self.fact_sheet_md or "") + "\n\n" + _l_prompt
                            ).strip()
                except Exception as _le:  # noqa: BLE001
                    logger.warning(f"economic ledger build skipped: {_le}")

                # P0-2: Lock stepped multi-year world state trajectory into every
                # section prompt so chapters cite realized Year 1 → Year N changes.
                try:
                    if self.world_state:
                        from .world_state_machine import render_world_state_md as _render_ws_md
                        _ws_prompt_md = _render_ws_md(self.world_state)
                        if _ws_prompt_md:
                            self.fact_sheet_md = (
                                (self.fact_sheet_md or "") + "\n\n" + _ws_prompt_md
                            ).strip()
                except Exception as _we:  # noqa: BLE001
                    logger.warning(f"world state prompt injection skipped: {_we}")

            # 阶段1.5: 规划大纲（标题可以引用已锁定的数字）
            report.status = ReportStatus.PLANNING
            ReportManager.update_progress(
                report_id, "planning", 5, t('progress.startPlanningOutline'),
                completed_sections=[]
            )
            
            # 记录规划开始日志
            self.report_logger.log_planning_start()
            
            if progress_callback:
                progress_callback("planning", 0, t('progress.startPlanningOutline'))
            
            outline = self.plan_outline(
                progress_callback=lambda stage, prog, msg: 
                    progress_callback(stage, prog // 5, msg) if progress_callback else None
            )
            report.outline = outline
            
            # 记录规划完成日志
            self.report_logger.log_planning_complete(outline.to_dict())
            
            # 保存大纲到文件
            ReportManager.save_outline(report_id, outline)
            ReportManager.update_progress(
                report_id, "planning", 15, t('progress.outlineDone', count=len(outline.sections)),
                completed_sections=[]
            )
            ReportManager.save_report(report)
            
            logger.info(t('report.outlineSavedToFile', reportId=report_id))

            # 阶段2: 逐章节生成（分章节保存）
            report.status = ReportStatus.GENERATING

            total_sections = len(outline.sections)
            generated_sections = []  # 各章数字摘要，作为后续章节的上下文

            # 生成顺序：Executive Summary（若为第一章）推迟到最后生成 —
            # 摘要要给出"最终答案"，必须在情景/风险等章节的数字确定之后
            # 再写，否则摘要数字与后文对不上是结构注定的。展示顺序不变：
            # save_section 用的是大纲原始序号，assemble 按序号拼装。
            gen_order = list(range(total_sections))
            if total_sections > 1 and re.search(
                    r'executive\s+summary|执行摘要|摘要',
                    outline.sections[0].title or '', re.IGNORECASE):
                gen_order = gen_order[1:] + [0]
                logger.info("Executive Summary deferred to last in "
                            "generation order (display order unchanged)")

            for loop_pos, i in enumerate(gen_order):
                section = outline.sections[i]
                section_num = i + 1
                base_progress = 20 + int((loop_pos / total_sections) * 70)
                
                # 更新进度
                ReportManager.update_progress(
                    report_id, "generating", base_progress,
                    t('progress.generatingSection', title=section.title, current=section_num, total=total_sections),
                    current_section=section.title,
                    completed_sections=completed_section_titles
                )

                if progress_callback:
                    progress_callback(
                        "generating",
                        base_progress,
                        t('progress.generatingSection', title=section.title, current=section_num, total=total_sections)
                    )
                
                # Begin per-section timing (and a fresh tools accumulator
                # for _execute_tool to push into). Captured around the
                # whole _generate_section_react call so multiple return
                # paths inside don't matter — we time the call itself.
                import time as _time
                _section_t0 = _time.time()
                self._current_section_timing = {
                    "title": section.title,
                    "index": section_num,
                    "tools": [],
                }

                # 生成主章节内容
                section_content = self._generate_section_react(
                    section=section,
                    outline=outline,
                    previous_sections=generated_sections,
                    progress_callback=lambda stage, prog, msg:
                        progress_callback(
                            stage,
                            base_progress + int(prog * 0.7 / total_sections),
                            msg
                        ) if progress_callback else None,
                    section_index=section_num
                )

                # English-only guard. Applied at the single call site rather
                # than at _generate_section_react's three return paths, so no
                # future early return can bypass it.
                section_content = self._enforce_english(
                    section_content, section.title)

                # Strip any leaked ReACT scaffolding (tool-call blocks / lead
                # narration) before section_content feeds the digest, the saved
                # file, and the assembled report — one place covering every
                # return path of the generator.
                section_content = _strip_react_scaffolding(section_content)

                # Then cut any planning narration that runs ahead of a restated
                # chapter title. Must happen HERE and not only at the .md save
                # step: section.content is what feeds the digest, the project
                # JSON payload and the PDF, and the studio page renders from the
                # JSON — a shipped report carried the preamble in
                # markdown_content AND outline.sections[i].content.
                section_content = _cut_preamble_at_restated_title(
                    section_content, section.title)
                # …and the same narration when the model gave no title to anchor
                # on. Two independent tells: a restated title, or the voice
                # switching to first-person singular.
                section_content = _cut_first_person_preamble(section_content)
                # P4 — last resort. The two cutters above are conservative by
                # design; their vetoes exist so a false cut cannot destroy real
                # content, and those same vetoes are what three shipped leaks
                # walked through. By this point P2 has already asked twice for a
                # clean chapter and the opening is STILL process talk, so the
                # balance has flipped: keeping it is now the worse error.
                section_content = _drop_narrating_head(section_content)
                # Every simulated speaker says so in its own attribution, not
                # only via the [SIM] chip the renderer adds.
                section_content = _mark_simulated_speakers(section_content)
                # Belt to the gate's braces: if a directive header survived the
                # retries, take the token out rather than print it to a reader.
                _leaked = _prompt_label_echoes(
                    section_content, getattr(self, "_section_prompt_labels", []))
                if _leaked:
                    logger.error(
                        "section '%s': prompt directive header(s) %s reached the "
                        "body — stripping", section.title[:40], _leaked)
                    section_content = _strip_prompt_labels(
                        section_content, _leaked)

                # Finalise timing and push to the report-level summary.
                _section_elapsed = _time.time() - _section_t0
                self._current_section_timing["seconds"] = round(_section_elapsed, 2)
                self._current_section_timing["tool_calls"] = len(
                    self._current_section_timing["tools"]
                )
                self._timings["sections"].append(self._current_section_timing)
                self._current_section_timing = None
                logger.info(
                    f"[timing] section {section_num} '{section.title[:40]}' "
                    f"finished in {_section_elapsed:.1f}s"
                )
                
                section.content = section_content
                # 后续章节的上下文用"数字摘要"而不是原文 — 旧的原文前
                # 4000 字截断恰好切掉中后部的数字表格，是跨章数字漂移的
                # 帮凶。摘要失败时该函数自动回退为原文片段。
                from .report_fact_sheet import extract_numeric_digest
                _digest = extract_numeric_digest(
                    self.llm, section.title, section_content)
                generated_sections.append(
                    f"## {section.title}\n\n{_digest}")

                # 保存章节
                ReportManager.save_section(report_id, section_num, section)
                completed_section_titles.append(section.title)

                # 记录章节完成日志
                full_section_content = f"## {section.title}\n\n{section_content}"

                if self.report_logger:
                    self.report_logger.log_section_full_complete(
                        section_title=section.title,
                        section_index=section_num,
                        full_content=full_section_content.strip()
                    )

                logger.info(t('report.sectionSaved', reportId=report_id, sectionNum=f"{section_num:02d}"))
                
                # 更新进度
                ReportManager.update_progress(
                    report_id, "generating", 
                    base_progress + int(70 / total_sections),
                    t('progress.sectionDone', title=section.title),
                    current_section=None,
                    completed_sections=completed_section_titles
                )
            
            # 阶段3: 组装完整报告
            if progress_callback:
                progress_callback("generating", 95, t('progress.assemblingReport'))
            
            ReportManager.update_progress(
                report_id, "generating", 95, t('progress.assemblingReport'),
                completed_sections=completed_section_titles
            )
            
            # Titles were written before the chapters; check them against what
            # the chapters actually say, then assemble. Must run BEFORE
            # assemble_full_report, which stamps the titles into the markdown.
            try:
                _retitled = self._retitle_unsupported_headings(outline, report_id)
                if _retitled:
                    ReportManager.save_outline(report_id, outline)
            except Exception as e:  # noqa: BLE001
                logger.warning(f"heading verification skipped: "
                               f"{type(e).__name__}: {str(e)[:100]}")

            # 使用ReportManager组装完整报告
            report.markdown_content = ReportManager.assemble_full_report(report_id, outline)

            # ── 阶段3.4: 破防/拒绝出口质检（最后一道网）──
            # 每章生成时已过 refusal gate，但那是按章、且正则会漏。这里对
            # 【组装后的整篇成品】再查一次：先跑免费正则快筛（looks_like_llm_
            # refusal，已升级为句式匹配+全文身份扫描），快筛没抓到时，再用
            # 语义判官（is_meta_narration_llm）读一遍——它读语义，能兜住正则
            # 漏掉的新措辞/新身份名。判官失败时 fail-open，不阻断报告。
            # 命中只落盘告警 + 记日志（不自动删章，避免误伤正文），给排查可见性。
            # 开关：REPORT_REFUSAL_EXITCHECK（默认开）；判官开关同 env。
            try:
                from .report_fact_sheet import env_on as _rc_env_on
                if _rc_env_on("REPORT_REFUSAL_EXITCHECK"):
                    from .zep_tools import (
                        looks_like_llm_refusal as _rc_fast,
                        is_meta_narration_llm as _rc_judge,
                    )
                    _md = report.markdown_content or ""
                    _method = None
                    if "<tool_call>" in _md.lower():
                        _method = "tool_call_leak"
                    elif _rc_fast(_md):
                        _method = "regex_fastpath"
                    elif _rc_judge(_md, llm_client=self.llm):
                        _method = "semantic_judge"
                    if _method:
                        logger.warning(
                            f"[refusal-exitcheck] report {report_id}: shipped "
                            f"markdown flagged as break-character/refusal by "
                            f"{_method} — see refusal_flag.json")
                        try:
                            _flag_path = os.path.join(
                                ReportManager._get_report_folder(report_id),
                                "refusal_flag.json")
                            with open(_flag_path, "w", encoding="utf-8") as f:
                                json.dump({
                                    "report_id": report_id,
                                    "flagged_by": _method,
                                    "note": ("Final report contains suspected "
                                             "assistant break-character / task "
                                             "refusal. Review before publishing."),
                                }, f, ensure_ascii=False, indent=2)
                        except Exception as _e:
                            logger.warning(
                                f"refusal_flag.json write failed: {_e}")
            except Exception as _e:
                logger.warning(f"refusal exit-check skipped: {_e}")

            # ── 交付前的全文自检：共用交代必须恰好出现一次 ──
            # Per-chapter rules cannot see this. Scoping the calibration
            # requirement to one chapter fixed six copies of it, and then a
            # conflicting "do not restate" rule made the owning chapter drop it
            # too — a whole report shipped with NO calibration disclosure, and
            # nothing noticed. "Exactly once" is the invariant; both sides of it
            # are defects, so check the assembled report for both.
            try:
                _md_all = report.markdown_content or ""
                # `_clean_section_content` rewrites every heading as bold, so the
                # `### Calibration` the prompt asks for reaches the reader as
                # `**Calibration**`. Matching only the heading form reported
                # "missing" on all 85 shipped reports, including ones that had
                # a perfectly good calibration table.
                _cal_heads = len(re.findall(
                    r"^\s*(?:#{1,4}\s*|\*\*)\s*Calibration\b",
                    _md_all, re.M | re.I))
                if _cal_heads == 0:
                    logger.error(
                        "report %s ships with NO `### Calibration` section — "
                        "the methodology chapter dropped it", report.report_id)
                elif _cal_heads > 1:
                    logger.warning(
                        "report %s has %d Calibration sections — it belongs to "
                        "the methodology chapter alone",
                        report.report_id, _cal_heads)
                _cal_boiler = _md_all.count(
                    "has not been externally calibrated")
                if _cal_boiler > 1:
                    logger.warning(
                        "report %s repeats the not-calibrated sentence %d times",
                        report.report_id, _cal_boiler)
            except Exception as _e:  # noqa: BLE001
                logger.warning(f"calibration self-check skipped: {_e}")

            # ── 阶段3.5: 数字一致性审计（只落盘，不自动改文）──
            # 全文 + 事实表交给 LLM 审计：与事实表冲突 / 跨章矛盾 /
            # 算术错误 / 量级失真。结果存 consistency_audit.json，先
            # 观察审计准确率，之后再考虑自动修正。
            # 开关：REPORT_CONSISTENCY_AUDIT（默认开）。
            from .report_fact_sheet import (
                env_on as _audit_env_on,
                audit_report_consistency as _audit_report,
                apply_audit_autofix as _audit_autofix,
            )
            if _audit_env_on("REPORT_CONSISTENCY_AUDIT"):
                if progress_callback:
                    progress_callback("generating", 96,
                                      "Auditing numeric consistency...")
                _audit = _audit_report(
                    self.llm, report.markdown_content, self.fact_sheet_md,
                    fact_sheet=self.fact_sheet)
                if _audit is not None:
                    # Auto-fix v1: only high-severity arithmetic_error /
                    # fact_sheet_conflict findings whose quote anchors
                    # exactly once — surgical replacement, findings-only for
                    # everything else. REPORT_AUDIT_AUTOFIX=0 to observe
                    # without touching the text.
                    if _audit_env_on("REPORT_AUDIT_AUTOFIX"):
                        _fixed_md, _annotated = _audit_autofix(
                            self.llm, report.markdown_content,
                            _audit, self.fact_sheet_md)
                        _audit["issues"] = _annotated
                        if _fixed_md != report.markdown_content:
                            report.markdown_content = _fixed_md
                            try:
                                _full_path = os.path.join(
                                    ReportManager._get_report_folder(report_id),
                                    "full_report.md")
                                with open(_full_path, "w", encoding="utf-8") as f:
                                    f.write(_fixed_md)
                            except Exception as e:
                                logger.warning(
                                    f"autofix full_report.md rewrite failed: {e}")
                    try:
                        _audit_path = os.path.join(
                            ReportManager._get_report_folder(report_id),
                            "consistency_audit.json")
                        with open(_audit_path, "w", encoding="utf-8") as f:
                            json.dump(_audit, f, ensure_ascii=False, indent=2)
                        _issues = _audit.get("issues", [])
                        _high = sum(1 for x in _issues
                                    if x.get("severity") == "high")
                        _fixed_n = sum(1 for x in _issues
                                       if x.get("autofix") == "applied")
                        # Findings folded into another finding on the same
                        # sentence were addressed by that sentence's rewrite.
                        _merged_n = sum(1 for x in _issues
                                        if x.get("autofix") == "merged_into_previous"
                                        and x.get("severity") == "high")
                        # A cited real-world figure the sheet disagrees with is
                        # left as cited on purpose; that is the right outcome,
                        # not an unresolved defect — but it is worth seeing.
                        _cited_n = sum(1 for x in _issues
                                       if x.get("autofix") == "skipped_cited_source"
                                       and x.get("severity") == "high")
                        logger.info(
                            f"consistency audit: {len(_issues)} issue(s) "
                            f"({_high} high, {_fixed_n} auto-fixed) "
                            f"-> {_audit_path}")
                        # Publish a COUNTS-ONLY summary onto the report so it
                        # reaches 05b_report.json and the frontend bundle. No
                        # quotes: those are the auditor's working notes and a
                        # reader seeing them out of context would take a fixed
                        # defect for a live one.
                        _by_type: Dict[str, int] = {}
                        for _x in _issues:
                            _t = str(_x.get("type") or "unknown")
                            _by_type[_t] = _by_type.get(_t, 0) + 1
                        report.quality_audit = {
                            "checked": True,
                            "issues_total": len(_issues),
                            "high": _high,
                            "auto_fixed": _fixed_n,
                            # What a reader actually needs: how many severe
                            # numeric defects the audit found and could NOT fix.
                            "unresolved_high": max(_high - _fixed_n - _merged_n - _cited_n, 0),
                            "cited_source_kept": _cited_n,
                            "by_type": _by_type,
                            "deterministic": sum(
                                1 for _x in _issues
                                if str(_x.get("source") or "").startswith(
                                    "deterministic:")),
                            # Findings whose quote is a paraphrase — nothing can
                            # act on them, so they are reported, not counted as
                            # fixable. Kept visible so "unresolved" is not read
                            # as "we know exactly where 27 defects are".
                            "unanchorable": sum(1 for _x in _issues
                                                if _x.get("anchored") is False),
                            "llm_audit_failed": _audit.get("llm_audit") == "failed",
                            # Which auditor produced this: "claims" is the
                            # extract-then-verify pass, "single_pass" the
                            # older find-everything call it falls back to.
                            "audit_mode": (_audit.get("llm_audit")
                                           if _audit.get("llm_audit") in ("claims", "failed")
                                           else "single_pass"),
                            # How much of the report's numeric content the
                            # sheet could vouch for at all. Measured at ~37%
                            # on first use: two-thirds of chapter numbers are
                            # not on the sheet, so nobody can check them.
                            "coverage": _audit.get("coverage"),
                        }
                    except Exception as e:
                        logger.warning(f"consistency audit save failed: {e}")

            # ── Batch A Credibility Appendix: Baseline Assumptions + Stepped
            # World State Trajectory + Collapsible `#### How it's calculated` ──
            # Appended AFTER consistency audit so LLM autofix never perturbs the
            # Python-evaluated ledger or its collapsible heading marker.
            try:
                _cjk_cnt = len(re.findall(r"[\u4e00-\u9fff]", (report.markdown_content or "")[:2000]))
                _rep_lang = "zh" if _cjk_cnt >= 20 else "en"
                _cred_parts: List[str] = []
                if self.baseline_anchors:
                    from .baseline_rag import render_report_baseline_md as _render_ba_final
                    _ba_sec = _render_ba_final(self.baseline_anchors, lang=_rep_lang)
                    if _ba_sec:
                        _cred_parts.append(_ba_sec)
                if self.world_state:
                    from .world_state_machine import render_world_state_md as _render_ws_final
                    _ws_sec = _render_ws_final(self.world_state, lang=_rep_lang)
                    if _ws_sec:
                        _cred_parts.append(_ws_sec)
                if self.economic_ledger and self.economic_ledger.get("computed"):
                    from .economic_ledger import render_how_its_calculated_md as _render_calc_md
                    _calc_sec = _render_calc_md(self.economic_ledger, lang=_rep_lang)
                    if _calc_sec:
                        _cred_parts.append(_calc_sec)
                if _cred_parts:
                    _sec_heading = (
                        "## 现实基线锚点、跨年状态推演与账本溯源"
                        if _rep_lang == "zh"
                        else "## Baseline Assumptions, State Evolution & Calculation Ledger"
                    )
                    report.markdown_content = (
                        (report.markdown_content or "").rstrip()
                        + "\n\n" + _sec_heading + "\n\n"
                        + "\n\n".join(_cred_parts) + "\n"
                    )
                    try:
                        _full_path_cred = os.path.join(
                            ReportManager._get_report_folder(report_id),
                            "full_report.md")
                        with open(_full_path_cred, "w", encoding="utf-8") as f:
                            f.write(report.markdown_content)
                    except Exception as _fwe:
                        logger.warning(f"credibility section full_report.md rewrite failed: {_fwe}")
            except Exception as _ce:  # noqa: BLE001
                logger.warning(f"credibility appendix append skipped: {_ce}")

            # ── AegeanBench benchmark mode: machine-readable prediction ──
            # When LOKA_EMIT_PREDICTION is set, append an HTML-comment block
            # the arena's extract_prediction() parses — this is what lets the
            # DEEP pipeline itself be scored against recorded real outcomes.
            import os as _os
            if (_os.environ.get("LOKA_EMIT_PREDICTION") or "").lower() in ("1", "true", "yes"):
                try:
                    from .llm_adapter import complete as _complete
                    import re as _re
                    import json as _json
                    _sys = ("Extract the report's central forecast as strict JSON only: "
                            '{"direction":"...","point_estimate":<number or null>,'
                            '"unit":"<unit or null>","ci_80":[low,high] or null,'
                            '"confidence":0.0-1.0,'
                            '"rationale":"one line citing the decisive drivers"}. '
                            "direction rules: if the question offers explicit options "
                            "(e.g. 'Choose one: X / Y'), copy the chosen option VERBATIM "
                            "in the question's language; otherwise use up/down. "
                            "point_estimate must be the forecast of the asked quantity "
                            "itself, null if the question is purely categorical.\n"
                            "UNIT / SCALE — this is critical for scoring: if the QUESTION "
                            "states a unit or scale for the quantity (e.g. 'in thousands', "
                            "'in %', 'in billions', 'per capita'), you MUST express "
                            "point_estimate AND ci_80 in exactly that unit/scale, and set "
                            "\"unit\" to name it. Example: a report saying '1.2-1.4 million "
                            "visitors' for a question asking 'in thousands' becomes "
                            'point_estimate 1400, unit "thousands" (NOT 1400000). When the '
                            "question states no unit, use the report's natural unit and "
                            "name it in \"unit\" so the scale is never ambiguous.")
                    # Give the extractor the actual question so it knows which unit
                    # was requested — the report prose alone often drops the scale.
                    _q = (getattr(self, "simulation_requirement", "") or "")[:1500]
                    _user = (f"QUESTION (note any requested unit/scale):\n{_q}\n\n"
                             f"REPORT:\n{report.markdown_content[:12000]}")
                    _raw = _complete(_sys, _user)
                    _m = _re.search(r"\{.*\}", _raw or "", _re.DOTALL)
                    if _m:
                        _json.loads(_m.group(0))  # validate before appending
                        report.markdown_content += (
                            "\n\n<!-- AEGEANBENCH:PREDICTION_START -->\n"
                            + _m.group(0)
                            + "\n<!-- AEGEANBENCH:PREDICTION_END -->\n")
                        logger.info("benchmark prediction block appended")
                except Exception as _pe:
                    logger.warning(f"prediction block emission failed: {_pe}")

            report.status = ReportStatus.COMPLETED
            report.completed_at = datetime.now().isoformat()
            
            # 计算总耗时
            total_time_seconds = (datetime.now() - start_time).total_seconds()

            # Persist per-section + per-tool timings to a sibling JSON
            # next to the report markdown so we can post-mortem hot
            # spots without tail-grepping logs. Also log a one-line
            # human summary to the worker log for quick eyeballing.
            try:
                self._timings["report_total_seconds"] = round(total_time_seconds, 2)
                self._timings["report_id"] = report_id
                self._flush_timings(report_id)
                _summary_lines = ["[timing] report breakdown:"]
                for s in self._timings.get("sections", []):
                    _summary_lines.append(
                        f"  section {s.get('index')} '{(s.get('title') or '')[:40]}' "
                        f"= {s.get('seconds', 0)}s ({s.get('tool_calls', 0)} tools)"
                    )
                for tname, t_total in self._timings.get("tool_totals", {}).items():
                    _summary_lines.append(
                        f"  tool {tname} × {t_total['calls']} = {t_total['seconds']}s"
                    )
                # Was just "TOTAL" earlier — confusing because the
                # workflow has 5 other stages (stakeholder / ontology /
                # profiles / simulation / charts) that aren't measured
                # here. Renaming to make the scope obvious.
                _summary_lines.append(
                    f"  REPORT PHASE TOTAL: {self._timings['report_total_seconds']}s "
                    f"(stakeholder + ontology + profiles + simulation + "
                    f"charts NOT included; check the workflow_executor "
                    f"timestamps for run-level total)"
                )
                logger.info("\n".join(_summary_lines))
            except Exception as _e:
                logger.warning(f"could not flush timing summary: {_e}")

            # Web search summary for the REPORT phase only. The Flask
            # worker thread that handled this /api/report/start request
            # has its own thread-local query buffer (separate from
            # workflow_executor's _run_worker thread which only sees
            # stakeholder queries). Dumping here so the user gets a
            # complete picture: stakeholder dump + report dump together
            # cover every Tavily call in the run.
            try:
                from .web_search import dump_session
                _ws_summary = dump_session(run_id=f"report:{report_id}")
                if _ws_summary:
                    logger.info(_ws_summary)
            except Exception as _e:
                logger.warning(f"could not flush web_search summary: {_e}")

            # 记录报告完成日志
            if self.report_logger:
                self.report_logger.log_report_complete(
                    total_sections=total_sections,
                    total_time_seconds=total_time_seconds
                )
            
            # Source table for the reader. Attached here rather than at
            # fact-sheet time because `report` is built later in this function;
            # save_report() runs right after, so it lands on disk.
            if getattr(self, "_provenance", None):
                report.provenance = self._provenance

            # 保存最终报告
            ReportManager.save_report(report)
            ReportManager.update_progress(
                report_id, "completed", 100, t('progress.reportComplete'),
                completed_sections=completed_section_titles
            )
            
            if progress_callback:
                progress_callback("completed", 100, t('progress.reportComplete'))
            
            logger.info(t('report.reportGenDone', reportId=report_id))
            
            # 关闭控制台日志记录器
            if self.console_logger:
                self.console_logger.close()
                self.console_logger = None
            
            return report
            
        except Exception as e:
            logger.error(t('report.reportGenFailed', error=str(e)))
            report.status = ReportStatus.FAILED
            report.error = str(e)
            
            # 记录错误日志
            if self.report_logger:
                self.report_logger.log_error(str(e), "failed")
            
            # 保存失败状态
            try:
                ReportManager.save_report(report)
                ReportManager.update_progress(
                    report_id, "failed", -1, t('progress.reportFailed', error=str(e)),
                    completed_sections=completed_section_titles
                )
            except Exception:
                pass  # 忽略保存失败的错误
            
            # 关闭控制台日志记录器
            if self.console_logger:
                self.console_logger.close()
                self.console_logger = None
            
            return report
    
    def chat(
        self, 
        message: str,
        chat_history: List[Dict[str, str]] = None
    ) -> Dict[str, Any]:
        """
        与Report Agent对话
        
        在对话中Agent可以自主调用检索工具来回答问题
        
        Args:
            message: 用户消息
            chat_history: 对话历史
            
        Returns:
            {
                "response": "Agent回复",
                "tool_calls": [调用的工具列表],
                "sources": [信息来源]
            }
        """
        logger.info(t('report.agentChat', message=message[:50]))
        
        chat_history = chat_history or []
        
        # 获取已生成的报告内容
        report_content = ""
        try:
            report = ReportManager.get_report_by_simulation(self.simulation_id)
            if report and report.markdown_content:
                # 限制报告长度，避免上下文过长
                report_content = report.markdown_content[:15000]
                if len(report.markdown_content) > 15000:
                    report_content += "\n\n... [报告内容已截断] ..."
        except Exception as e:
            logger.warning(t('report.fetchReportFailed', error=e))
        
        system_prompt = CHAT_SYSTEM_PROMPT_TEMPLATE.format(
            simulation_requirement=self.simulation_requirement,
            report_content=report_content if report_content else "（暂无报告）",
            tools_description=self._get_tools_description(),
        )
        system_prompt = f"{system_prompt}\n\n{_strict_language_directive()}"

        # 构建消息
        messages = [{"role": "system", "content": system_prompt}]
        
        # 添加历史对话
        for h in chat_history[-10:]:  # 限制历史长度
            messages.append(h)
        
        # 添加用户消息
        messages.append({
            "role": "user", 
            "content": message
        })
        
        # ReACT循环（简化版）
        tool_calls_made = []
        max_iterations = 2  # 减少迭代轮数
        
        for iteration in range(max_iterations):
            response = self.llm.chat(
                messages=messages,
                temperature=0.5
            )
            
            # 解析工具调用
            tool_calls = self._parse_tool_calls(response)
            
            if not tool_calls:
                # 没有工具调用，直接返回响应
                clean_response = _TOOL_CALL_BLOCK_RE.sub('', response)
                clean_response = re.sub(r'\[TOOL_CALL\].*?\)', '', clean_response)
                
                return {
                    "response": clean_response.strip(),
                    "tool_calls": tool_calls_made,
                    "sources": [tc.get("parameters", {}).get("query", "") for tc in tool_calls_made]
                }
            
            # 执行工具调用（限制数量）
            tool_results = []
            for call in tool_calls[:1]:  # 每轮最多执行1次工具调用
                if len(tool_calls_made) >= self.MAX_TOOL_CALLS_PER_CHAT:
                    break
                result = self._execute_tool(call["name"], call.get("parameters", {}))
                tool_results.append({
                    "tool": call["name"],
                    "result": result[:1500]  # 限制结果长度
                })
                tool_calls_made.append(call)
            
            # 将结果添加到消息
            messages.append({"role": "assistant", "content": response})
            observation = "\n".join([f"[{r['tool']}结果]\n{r['result']}" for r in tool_results])
            messages.append({
                "role": "user",
                "content": observation + CHAT_OBSERVATION_SUFFIX
            })
        
        # 达到最大迭代，获取最终响应
        final_response = self.llm.chat(
            messages=messages,
            temperature=0.5
        )
        
        # 清理响应
        clean_response = _TOOL_CALL_BLOCK_RE.sub('', final_response)
        clean_response = re.sub(r'\[TOOL_CALL\].*?\)', '', clean_response)
        
        return {
            "response": clean_response.strip(),
            "tool_calls": tool_calls_made,
            "sources": [tc.get("parameters", {}).get("query", "") for tc in tool_calls_made]
        }


class ReportManager:
    """
    报告管理器
    
    负责报告的持久化存储和检索
    
    文件结构（分章节输出）：
    reports/
      {report_id}/
        meta.json          - 报告元信息和状态
        outline.json       - 报告大纲
        progress.json      - 生成进度
        section_01.md      - 第1章节
        section_02.md      - 第2章节
        ...
        full_report.md     - 完整报告
    """
    
    # 报告存储目录
    REPORTS_DIR = os.path.join(Config.UPLOAD_FOLDER, 'reports')
    
    @classmethod
    def _ensure_reports_dir(cls):
        """确保报告根目录存在"""
        os.makedirs(cls.REPORTS_DIR, exist_ok=True)
    
    @classmethod
    def _get_report_folder(cls, report_id: str) -> str:
        """获取报告文件夹路径"""
        rid = (report_id or "").strip()
        if not rid or "/" in rid or "\\" in rid or ".." in rid or rid in (".", ".."):
            raise ValueError(f"invalid report_id: {report_id!r}")
        base = os.path.abspath(cls.REPORTS_DIR)
        target = os.path.abspath(os.path.join(base, rid))
        if os.path.dirname(target) != base:
            raise ValueError(f"invalid report_id: {report_id!r}")
        return target
    
    @classmethod
    def _ensure_report_folder(cls, report_id: str) -> str:
        """确保报告文件夹存在并返回路径"""
        folder = cls._get_report_folder(report_id)
        os.makedirs(folder, exist_ok=True)
        return folder
    
    @classmethod
    def _get_report_path(cls, report_id: str) -> str:
        """获取报告元信息文件路径"""
        return os.path.join(cls._get_report_folder(report_id), "meta.json")
    
    @classmethod
    def _get_report_markdown_path(cls, report_id: str) -> str:
        """获取完整报告Markdown文件路径"""
        return os.path.join(cls._get_report_folder(report_id), "full_report.md")
    
    @classmethod
    def _get_outline_path(cls, report_id: str) -> str:
        """获取大纲文件路径"""
        return os.path.join(cls._get_report_folder(report_id), "outline.json")
    
    @classmethod
    def _get_progress_path(cls, report_id: str) -> str:
        """获取进度文件路径"""
        return os.path.join(cls._get_report_folder(report_id), "progress.json")
    
    @classmethod
    def _get_section_path(cls, report_id: str, section_index: int) -> str:
        """获取章节Markdown文件路径"""
        return os.path.join(cls._get_report_folder(report_id), f"section_{section_index:02d}.md")
    
    @classmethod
    def _get_agent_log_path(cls, report_id: str) -> str:
        """获取 Agent 日志文件路径"""
        return os.path.join(cls._get_report_folder(report_id), "agent_log.jsonl")
    
    @classmethod
    def _get_console_log_path(cls, report_id: str) -> str:
        """获取控制台日志文件路径"""
        return os.path.join(cls._get_report_folder(report_id), "console_log.txt")
    
    @classmethod
    def get_console_log(cls, report_id: str, from_line: int = 0) -> Dict[str, Any]:
        """
        获取控制台日志内容
        
        这是报告生成过程中的控制台输出日志（INFO、WARNING等），
        与 agent_log.jsonl 的结构化日志不同。
        
        Args:
            report_id: 报告ID
            from_line: 从第几行开始读取（用于增量获取，0 表示从头开始）
            
        Returns:
            {
                "logs": [日志行列表],
                "total_lines": 总行数,
                "from_line": 起始行号,
                "has_more": 是否还有更多日志
            }
        """
        log_path = cls._get_console_log_path(report_id)
        
        if not os.path.exists(log_path):
            return {
                "logs": [],
                "total_lines": 0,
                "from_line": 0,
                "has_more": False
            }
        
        logs = []
        total_lines = 0
        
        with open(log_path, 'r', encoding='utf-8') as f:
            for i, line in enumerate(f):
                total_lines = i + 1
                if i >= from_line:
                    # 保留原始日志行，去掉末尾换行符
                    logs.append(line.rstrip('\n\r'))
        
        return {
            "logs": logs,
            "total_lines": total_lines,
            "from_line": from_line,
            "has_more": False  # 已读取到末尾
        }
    
    @classmethod
    def get_console_log_stream(cls, report_id: str) -> List[str]:
        """
        获取完整的控制台日志（一次性获取全部）
        
        Args:
            report_id: 报告ID
            
        Returns:
            日志行列表
        """
        result = cls.get_console_log(report_id, from_line=0)
        return result["logs"]
    
    @classmethod
    def get_agent_log(cls, report_id: str, from_line: int = 0) -> Dict[str, Any]:
        """
        获取 Agent 日志内容
        
        Args:
            report_id: 报告ID
            from_line: 从第几行开始读取（用于增量获取，0 表示从头开始）
            
        Returns:
            {
                "logs": [日志条目列表],
                "total_lines": 总行数,
                "from_line": 起始行号,
                "has_more": 是否还有更多日志
            }
        """
        log_path = cls._get_agent_log_path(report_id)
        
        if not os.path.exists(log_path):
            return {
                "logs": [],
                "total_lines": 0,
                "from_line": 0,
                "has_more": False
            }
        
        logs = []
        total_lines = 0
        
        with open(log_path, 'r', encoding='utf-8') as f:
            for i, line in enumerate(f):
                total_lines = i + 1
                if i >= from_line:
                    try:
                        log_entry = json.loads(line.strip())
                        logs.append(log_entry)
                    except json.JSONDecodeError:
                        # 跳过解析失败的行
                        continue
        
        return {
            "logs": logs,
            "total_lines": total_lines,
            "from_line": from_line,
            "has_more": False  # 已读取到末尾
        }
    
    @classmethod
    def get_agent_log_stream(cls, report_id: str) -> List[Dict[str, Any]]:
        """
        获取完整的 Agent 日志（用于一次性获取全部）
        
        Args:
            report_id: 报告ID
            
        Returns:
            日志条目列表
        """
        result = cls.get_agent_log(report_id, from_line=0)
        return result["logs"]
    
    @classmethod
    def save_outline(cls, report_id: str, outline: ReportOutline) -> None:
        """
        保存报告大纲
        
        在规划阶段完成后立即调用
        """
        cls._ensure_report_folder(report_id)
        
        with open(cls._get_outline_path(report_id), 'w', encoding='utf-8') as f:
            json.dump(outline.to_dict(), f, ensure_ascii=False, indent=2)
        
        logger.info(t('report.outlineSaved', reportId=report_id))
    
    @classmethod
    def save_section(
        cls,
        report_id: str,
        section_index: int,
        section: ReportSection
    ) -> str:
        """
        保存单个章节

        在每个章节生成完成后立即调用，实现分章节输出

        Args:
            report_id: 报告ID
            section_index: 章节索引（从1开始）
            section: 章节对象

        Returns:
            保存的文件路径
        """
        cls._ensure_report_folder(report_id)

        # 构建章节Markdown内容 - 清理可能存在的重复标题
        cleaned_content = cls._clean_section_content(section.content, section.title)
        md_content = f"## {section.title}\n\n"
        if cleaned_content:
            md_content += f"{cleaned_content}\n\n"

        # 保存文件
        file_suffix = f"section_{section_index:02d}.md"
        file_path = os.path.join(cls._get_report_folder(report_id), file_suffix)
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(md_content)

        logger.info(t('report.sectionFileSaved', reportId=report_id, fileSuffix=file_suffix))
        return file_path
    
    @classmethod
    def _clean_section_content(cls, content: str, section_title: str) -> str:
        """
        清理章节内容
        
        1. 移除内容开头与章节标题重复的Markdown标题行
        2. 将所有 ### 及以下级别的标题转换为粗体文本
        
        Args:
            content: 原始内容
            section_title: 章节标题
            
        Returns:
            清理后的内容
        """
        import re

        if not content:
            return content

        # Defensive strip of any leaked ReACT scaffolding (tool-call blocks /
        # lead narration) — the save chokepoint for every section, belt to the
        # generator-side strip.
        content = _strip_react_scaffolding(content)
        if not content:
            return content

        # Cut planning narration that runs ahead of a restated title. Sits at
        # the save chokepoint so it covers every generation path (ReACT loop,
        # forced finalisation, clean rewrite, fallbacks) rather than one of them.
        # It also subsumes the leading-duplicate-title case the per-line loop
        # below only catches as a `#`-heading inside the first 5 lines.
        content = _cut_preamble_at_restated_title(content, section_title)
        content = _cut_first_person_preamble(content)
        content = _mark_simulated_speakers(content)

        # A bare bold line restating the chapter kind at the top of the body —
        # `**Executive Summary**` sitting directly under the real "## Executive
        # Summary — …" heading. The `#`-heading case is handled below; the
        # bold variant slipped through and showed on 147 of 951 shipped
        # chapters. Only a line that is nothing but bold text, and only when
        # it is the first thing in the body.
        _lead = content.lstrip().split("\n", 1)
        _first = _lead[0].strip()
        _m = re.fullmatch(r"\*\*([^*]{3,80})\*\*[:：]?", _first)
        if _m and len(_lead) > 1:
            _label = _m.group(1).strip().lower()
            _title = (section_title or "").lower()
            if _label and (_title.startswith(_label) or _label in _title
                           or re.fullmatch(r"(executive summary|methodology|"
                                           r"core findings|scenario analysis|"
                                           r"implications|situation assessment|"
                                           r"conclusion|recommendations)"
                                           r"[^a-z]*[a-z ]*", _label)):
                content = _lead[1]

        content = content.strip()
        lines = content.split('\n')
        cleaned_lines = []
        skip_next_empty = False
        
        for i, line in enumerate(lines):
            stripped = line.strip()
            
            # 检查是否是Markdown标题行
            heading_match = re.match(r'^(#{1,6})\s+(.+)$', stripped)
            
            if heading_match:
                level = len(heading_match.group(1))
                title_text = heading_match.group(2).strip()
                
                # 检查是否是与章节标题重复的标题（跳过前5行内的重复）
                if i < 5:
                    if title_text == section_title or title_text.replace(' ', '') == section_title.replace(' ', ''):
                        skip_next_empty = True
                        continue
                
                # 将所有级别的标题（#, ##, ###, ####等）转换为粗体
                # 因为章节标题由系统添加，内容中不应有任何标题
                cleaned_lines.append(f"**{title_text}**")
                cleaned_lines.append("")  # 添加空行
                continue
            
            # 如果上一行是被跳过的标题，且当前行为空，也跳过
            if skip_next_empty and stripped == '':
                skip_next_empty = False
                continue
            
            skip_next_empty = False
            cleaned_lines.append(line)
        
        # 移除开头的空行
        while cleaned_lines and cleaned_lines[0].strip() == '':
            cleaned_lines.pop(0)
        
        # 移除开头的分隔线
        while cleaned_lines and cleaned_lines[0].strip() in ['---', '***', '___']:
            cleaned_lines.pop(0)
            # 同时移除分隔线后的空行
            while cleaned_lines and cleaned_lines[0].strip() == '':
                cleaned_lines.pop(0)
        
        return '\n'.join(cleaned_lines)
    
    @classmethod
    def update_progress(
        cls, 
        report_id: str, 
        status: str, 
        progress: int, 
        message: str,
        current_section: str = None,
        completed_sections: List[str] = None
    ) -> None:
        """
        更新报告生成进度
        
        前端可以通过读取progress.json获取实时进度
        """
        cls._ensure_report_folder(report_id)
        
        progress_data = {
            "status": status,
            "progress": progress,
            "message": message,
            "current_section": current_section,
            "completed_sections": completed_sections or [],
            "updated_at": datetime.now().isoformat()
        }
        
        with open(cls._get_progress_path(report_id), 'w', encoding='utf-8') as f:
            json.dump(progress_data, f, ensure_ascii=False, indent=2)
    
    @classmethod
    def get_progress(cls, report_id: str) -> Optional[Dict[str, Any]]:
        """获取报告生成进度"""
        path = cls._get_progress_path(report_id)
        
        if not os.path.exists(path):
            return None
        
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    @classmethod
    def get_generated_sections(cls, report_id: str) -> List[Dict[str, Any]]:
        """
        获取已生成的章节列表
        
        返回所有已保存的章节文件信息
        """
        folder = cls._get_report_folder(report_id)
        
        if not os.path.exists(folder):
            return []
        
        sections = []
        for filename in sorted(os.listdir(folder)):
            if filename.startswith('section_') and filename.endswith('.md'):
                file_path = os.path.join(folder, filename)
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()

                # 从文件名解析章节索引
                parts = filename.replace('.md', '').split('_')
                section_index = int(parts[1])

                sections.append({
                    "filename": filename,
                    "section_index": section_index,
                    "content": content
                })

        return sections
    
    @classmethod
    def assemble_full_report(cls, report_id: str, outline: ReportOutline) -> str:
        """
        组装完整报告
        
        从已保存的章节文件组装完整报告，并进行标题清理
        """
        folder = cls._get_report_folder(report_id)
        
        # 构建报告头部
        md_content = f"# {outline.title}\n\n"
        md_content += f"> {outline.summary}\n\n"
        md_content += f"---\n\n"
        
        # 按顺序读取所有章节文件
        sections = cls.get_generated_sections(report_id)
        for section_info in sections:
            md_content += section_info["content"]
        
        # 后处理：清理整个报告的标题问题
        md_content = cls._post_process_report(md_content, outline)
        
        # 保存完整报告
        full_path = cls._get_report_markdown_path(report_id)
        with open(full_path, 'w', encoding='utf-8') as f:
            f.write(md_content)
        
        logger.info(t('report.fullReportAssembled', reportId=report_id))
        return md_content
    
    @classmethod
    def _post_process_report(cls, content: str, outline: ReportOutline) -> str:
        """
        后处理报告内容
        
        1. 移除重复的标题
        2. 保留报告主标题(#)和章节标题(##)，移除其他级别的标题(###, ####等)
        3. 清理多余的空行和分隔线
        
        Args:
            content: 原始报告内容
            outline: 报告大纲
            
        Returns:
            处理后的内容
        """
        import re
        
        lines = content.split('\n')
        processed_lines = []
        prev_was_heading = False
        
        # 收集大纲中的所有章节标题
        section_titles = set()
        for section in outline.sections:
            section_titles.add(section.title)
        
        i = 0
        while i < len(lines):
            line = lines[i]
            stripped = line.strip()
            
            # 检查是否是标题行
            heading_match = re.match(r'^(#{1,6})\s+(.+)$', stripped)
            
            if heading_match:
                level = len(heading_match.group(1))
                title = heading_match.group(2).strip()
                
                # 检查是否是重复标题（在连续5行内出现相同内容的标题）
                is_duplicate = False
                for j in range(max(0, len(processed_lines) - 5), len(processed_lines)):
                    prev_line = processed_lines[j].strip()
                    prev_match = re.match(r'^(#{1,6})\s+(.+)$', prev_line)
                    if prev_match:
                        prev_title = prev_match.group(2).strip()
                        if prev_title == title:
                            is_duplicate = True
                            break
                
                if is_duplicate:
                    # 跳过重复标题及其后的空行
                    i += 1
                    while i < len(lines) and lines[i].strip() == '':
                        i += 1
                    continue
                
                # 标题层级处理：
                # - # (level=1) 只保留报告主标题
                # - ## (level=2) 保留章节标题
                # - ### 及以下 (level>=3) 转换为粗体文本
                
                if level == 1:
                    if title == outline.title:
                        # 保留报告主标题
                        processed_lines.append(line)
                        prev_was_heading = True
                    elif title in section_titles:
                        # 章节标题错误使用了#，修正为##
                        processed_lines.append(f"## {title}")
                        prev_was_heading = True
                    else:
                        # 其他一级标题转为粗体
                        processed_lines.append(f"**{title}**")
                        processed_lines.append("")
                        prev_was_heading = False
                elif level == 2:
                    if title in section_titles or title == outline.title:
                        # 保留章节标题
                        processed_lines.append(line)
                        prev_was_heading = True
                    else:
                        # 非章节的二级标题转为粗体
                        processed_lines.append(f"**{title}**")
                        processed_lines.append("")
                        prev_was_heading = False
                else:
                    # ### 及以下级别的标题转换为粗体文本
                    processed_lines.append(f"**{title}**")
                    processed_lines.append("")
                    prev_was_heading = False
                
                i += 1
                continue
            
            elif stripped == '---' and prev_was_heading:
                # 跳过标题后紧跟的分隔线
                i += 1
                continue
            
            elif stripped == '' and prev_was_heading:
                # 标题后只保留一个空行
                if processed_lines and processed_lines[-1].strip() != '':
                    processed_lines.append(line)
                prev_was_heading = False
            
            else:
                processed_lines.append(line)
                prev_was_heading = False
            
            i += 1
        
        # 清理连续的多个空行（保留最多2个）
        result_lines = []
        empty_count = 0
        for line in processed_lines:
            if line.strip() == '':
                empty_count += 1
                if empty_count <= 2:
                    result_lines.append(line)
            else:
                empty_count = 0
                result_lines.append(line)
        
        return '\n'.join(result_lines)
    
    @classmethod
    def save_report(cls, report: Report) -> None:
        """保存报告元信息和完整报告"""
        cls._ensure_report_folder(report.report_id)
        
        # 保存元信息JSON
        with open(cls._get_report_path(report.report_id), 'w', encoding='utf-8') as f:
            json.dump(report.to_dict(), f, ensure_ascii=False, indent=2)
        
        # 保存大纲
        if report.outline:
            cls.save_outline(report.report_id, report.outline)
        
        # 保存完整Markdown报告
        if report.markdown_content:
            with open(cls._get_report_markdown_path(report.report_id), 'w', encoding='utf-8') as f:
                f.write(report.markdown_content)
        
        logger.info(t('report.reportSaved', reportId=report.report_id))
    
    @classmethod
    def get_report(cls, report_id: str) -> Optional[Report]:
        """获取报告"""
        path = cls._get_report_path(report_id)
        
        if not os.path.exists(path):
            # 兼容旧格式：检查直接存储在reports目录下的文件
            old_path = os.path.join(cls.REPORTS_DIR, f"{report_id}.json")
            if os.path.exists(old_path):
                path = old_path
            else:
                return None
        
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # 重建Report对象
        outline = None
        if data.get('outline'):
            outline_data = data['outline']
            sections = []
            for s in outline_data.get('sections', []):
                sections.append(ReportSection(
                    title=s['title'],
                    content=s.get('content', '')
                ))
            outline = ReportOutline(
                title=outline_data['title'],
                summary=outline_data['summary'],
                sections=sections
            )
        
        # 如果markdown_content为空，尝试从full_report.md读取
        markdown_content = data.get('markdown_content', '')
        if not markdown_content:
            full_report_path = cls._get_report_markdown_path(report_id)
            if os.path.exists(full_report_path):
                with open(full_report_path, 'r', encoding='utf-8') as f:
                    markdown_content = f.read()
        
        return Report(
            report_id=data['report_id'],
            simulation_id=data['simulation_id'],
            graph_id=data['graph_id'],
            simulation_requirement=data['simulation_requirement'],
            status=ReportStatus(data['status']),
            outline=outline,
            markdown_content=markdown_content,
            created_at=data.get('created_at', ''),
            completed_at=data.get('completed_at', ''),
            error=data.get('error'),
            # NOTE: this reconstructor names every field by hand, so anything
            # added to Report and NOT listed here is silently dropped on the
            # way back out — meta.json keeps it, `GET /api/report/<id>` does
            # not. That is exactly how quality_audit reached disk correctly on
            # the first run after it was added and still arrived at the
            # frontend as null. Add new Report fields HERE as well as to
            # to_dict().
            quality_audit=data.get('quality_audit'),
            provenance=data.get('provenance'),
        )
    
    @classmethod
    def get_report_by_simulation(cls, simulation_id: str) -> Optional[Report]:
        """根据模拟ID获取报告"""
        cls._ensure_reports_dir()
        
        for item in os.listdir(cls.REPORTS_DIR):
            item_path = os.path.join(cls.REPORTS_DIR, item)
            # 新格式：文件夹
            if os.path.isdir(item_path):
                report = cls.get_report(item)
                if report and report.simulation_id == simulation_id:
                    return report
            # 兼容旧格式：JSON文件
            elif item.endswith('.json'):
                report_id = item[:-5]
                report = cls.get_report(report_id)
                if report and report.simulation_id == simulation_id:
                    return report
        
        return None
    
    @classmethod
    def list_reports(cls, simulation_id: Optional[str] = None, limit: int = 50) -> List[Report]:
        """列出报告"""
        cls._ensure_reports_dir()
        
        reports = []
        for item in os.listdir(cls.REPORTS_DIR):
            item_path = os.path.join(cls.REPORTS_DIR, item)
            # 新格式：文件夹
            if os.path.isdir(item_path):
                report = cls.get_report(item)
                if report:
                    if simulation_id is None or report.simulation_id == simulation_id:
                        reports.append(report)
            # 兼容旧格式：JSON文件
            elif item.endswith('.json'):
                report_id = item[:-5]
                report = cls.get_report(report_id)
                if report:
                    if simulation_id is None or report.simulation_id == simulation_id:
                        reports.append(report)
        
        # 按创建时间倒序
        reports.sort(key=lambda r: r.created_at, reverse=True)
        
        return reports[:limit]
    
    @classmethod
    def delete_report(cls, report_id: str) -> bool:
        """删除报告（整个文件夹）"""
        import shutil
        
        folder_path = cls._get_report_folder(report_id)
        
        # 新格式：删除整个文件夹
        if os.path.exists(folder_path) and os.path.isdir(folder_path):
            shutil.rmtree(folder_path)
            logger.info(t('report.reportFolderDeleted', reportId=report_id))
            return True
        
        # 兼容旧格式：删除单独的文件
        deleted = False
        old_json_path = os.path.join(cls.REPORTS_DIR, f"{report_id}.json")
        old_md_path = os.path.join(cls.REPORTS_DIR, f"{report_id}.md")
        
        if os.path.exists(old_json_path):
            os.remove(old_json_path)
            deleted = True
        if os.path.exists(old_md_path):
            os.remove(old_md_path)
            deleted = True
        
        return deleted
