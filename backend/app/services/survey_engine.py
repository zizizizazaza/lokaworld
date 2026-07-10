"""
Survey Engine (Phase 1) — parallel one-shot "AI interview" over a population.

The Aaru-style fast path: instead of a multi-round social simulation, send a
questionnaire to every persona and collect one structured answer per question
in a single hop. Fan-out over a thread pool; the LLM call is injected so the
core (prompting, parsing, sampling, concurrency) is testable without a real
model. Aggregation lives in survey_aggregator (next module).

See plan-lokaworld.md §6 and docs/AARU_LIKE_POPULATION_SIMULATION.md §3.2.
"""

from __future__ import annotations

import json
import random
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

try:
    from .population_models import SyntheticPersona
except ImportError:  # standalone (tests)
    from population_models import SyntheticPersona

# (system_prompt, user_prompt) -> raw model text
LLMCall = Callable[[str, str], str]

QType = Literal["single_choice", "multi_choice", "likert", "numeric", "open", "ranking"]


# ─────────────────────────────────────────────
# Models
# ─────────────────────────────────────────────

class SurveyQuestion(BaseModel):
    qid: str
    type: QType
    text: str
    options: Optional[List[str]] = None
    context: Optional[str] = None       # background injected to respondents


class Survey(BaseModel):
    survey_id: str
    population_id: str
    questions: List[SurveyQuestion]
    sample_size: Optional[int] = None            # None = whole population
    conditions: Optional[List[str]] = None       # A/B: one context variant each


class Answer(BaseModel):
    qid: str
    choice: Optional[str] = None
    choices: Optional[List[str]] = None
    value: Optional[float] = None
    text: Optional[str] = None
    sentiment: Optional[float] = None
    reason: str = ""


class SurveyResponse(BaseModel):
    persona_id: str
    weight: float = 1.0
    condition: Optional[str] = None
    geo_id: Optional[str] = None
    answers: List[Answer] = Field(default_factory=list)


# ─────────────────────────────────────────────
# Prompting
# ─────────────────────────────────────────────

def _system_prompt(p: SyntheticPersona) -> str:
    d = p.demographics
    bio = p.narrative or "（无小传）"
    facts = "、".join(filter(None, [
        f"年龄段{d.age_band}", f"性别{d.gender}",
        f"地区{d.region}" if d.region else "",
        f"党派/群体{d.party_or_seg}" if d.party_or_seg else "",   # decisive for elections — must surface
        f"族裔{d.ethnicity}" if d.ethnicity else "",
        f"教育{d.education}" if d.education else "",
        f"收入{d.income_band}" if d.income_band else "",
        f"职业{d.occupation}" if d.occupation else "",
    ]))
    attitude = ""
    if getattr(p, "attitude", None):
        parts = [f"{t}: 立场{v.get('stance')}（{v.get('reason','')}）"
                 for t, v in p.attitude.items() if isinstance(v, dict)]
        if parts:
            attitude = "\n【近期态度】" + "；".join(parts)
    return (
        "你就是下面这个人，请始终以其身份、价值观和处境回答，不要跳出角色。\n"
        f"【小传】{bio}\n【背景】{facts}{attitude}\n"
        "你正在接受一次匿名调研。只输出 JSON，不要任何多余文字。"
    )


def _user_prompt(q: SurveyQuestion, context: Optional[str]) -> str:
    ctx = (context or q.context or "").strip()
    head = (ctx + "\n\n") if ctx else ""
    if q.type in ("single_choice", "multi_choice"):
        opts = "\n".join(f"- {o}" for o in (q.options or []))
        multi = q.type == "multi_choice"
        key = '"choices": ["<原文>", ...]' if multi else '"choice": "<选项原文>"'
        return (f"{head}问题：{q.text}\n选项：\n{opts}\n"
                f'输出 JSON：{{{key}, "reason": "<不超过30字>"}}')
    if q.type == "likert":
        return (f"{head}问题：{q.text}\n"
                '用 1-5 表态（1=非常不同意，5=非常同意）。'
                '输出 JSON：{"value": <1-5>, "reason": "<不超过30字>"}')
    if q.type == "numeric":
        return (f"{head}问题：{q.text}\n"
                '输出 JSON：{"value": <数字>, "reason": "<不超过30字>"}')
    # open
    return (f"{head}问题：{q.text}\n"
            '输出 JSON：{"text": "<你的回答>", "sentiment": <-1到1>, "reason": ""}')


# ─────────────────────────────────────────────
# Parsing (defensive)
# ─────────────────────────────────────────────

_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def _parse_answer(q: SurveyQuestion, raw: str) -> Answer:
    obj: Dict = {}
    m = _JSON_RE.search(raw or "")
    if m:
        try:
            obj = json.loads(m.group(0))
        except (ValueError, TypeError):
            obj = {}
    a = Answer(qid=q.qid, reason=str(obj.get("reason", ""))[:200])

    if q.type in ("single_choice", "multi_choice"):
        opts = q.options or []
        def _match(v):
            if v is None:
                return None
            s = str(v).strip()
            if not s:
                return None
            for o in opts:
                if s.lower() == o.lower():
                    return o
            if s.isdigit() and 1 <= int(s) <= len(opts):   # 1-based (human) first
                return opts[int(s) - 1]
            if s.isdigit() and 0 <= int(s) < len(opts):    # then 0-based
                return opts[int(s)]
            return s
        if q.type == "single_choice":
            a.choice = _match(obj.get("choice"))
        else:
            a.choices = [_match(x) for x in (obj.get("choices") or [])]
    elif q.type in ("likert", "numeric"):
        try:
            a.value = float(obj.get("value"))
        except (TypeError, ValueError):
            a.value = None
    else:  # open
        a.text = obj.get("text") or (raw or "").strip()[:1000]
        try:
            a.sentiment = float(obj.get("sentiment"))
        except (TypeError, ValueError):
            a.sentiment = None
    return a


# ─────────────────────────────────────────────
# Run
# ─────────────────────────────────────────────

def _survey_one(persona: SyntheticPersona, condition: Optional[str],
                survey: Survey, llm_call: LLMCall) -> SurveyResponse:
    system = _system_prompt(persona)   # reused across questions → prompt-cache friendly
    answers: List[Answer] = []
    for q in survey.questions:
        try:
            raw = llm_call(system, _user_prompt(q, condition))
        except Exception:  # a single failed call → blank answer, never abort the run
            raw = ""
        answers.append(_parse_answer(q, raw))
    return SurveyResponse(
        persona_id=persona.persona_id, weight=persona.weight,
        condition=condition, geo_id=persona.geo_id, answers=answers,
    )


def run_survey(
    survey: Survey,
    personas: List[SyntheticPersona],
    llm_call: LLMCall,
    *,
    max_workers: int = 8,
    rng_seed: int = 0,
    progress_cb=None,
) -> List[SurveyResponse]:
    """
    Run `survey` over `personas`. If `sample_size` is set and smaller than the
    population, draw an unbiased random subset (weights are carried through to
    the aggregator). Each condition produces a separate response per persona.
    `progress_cb({"done","total"})` fires as interviews complete (for streaming).
    """
    pool_personas = personas
    if survey.sample_size and survey.sample_size < len(personas):
        rng = random.Random(rng_seed)
        pool_personas = rng.sample(personas, survey.sample_size)

    conditions: List[Optional[str]] = survey.conditions or [None]
    tasks = [(p, c) for p in pool_personas for c in conditions]
    total = len(tasks) or 1

    if progress_cb is None:   # fast path: ordered map
        with ThreadPoolExecutor(max_workers=max(1, min(max_workers, total))) as pool:
            return list(pool.map(lambda t: _survey_one(t[0], t[1], survey, llm_call), tasks))

    responses: List[SurveyResponse] = []
    step = max(1, total // 20)
    with ThreadPoolExecutor(max_workers=max(1, min(max_workers, total))) as pool:
        futs = [pool.submit(_survey_one, p, c, survey, llm_call) for (p, c) in tasks]
        done = 0
        for fut in as_completed(futs):
            responses.append(fut.result())
            done += 1
            if done % step == 0 or done == total:
                progress_cb({"done": done, "total": total})
    return responses
