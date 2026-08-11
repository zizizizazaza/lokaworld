"""
LLM adapter (Phase 1.5) — camel-free bridge from the population/survey subsystem
to Loka's LLMPool.

LLMPool imports only `openai` (no camel/Zep), so this whole subsystem runs on
Python 3.13 with just: openai + flask + pydantic + pyyaml + python-dotenv.
Set LLM_API_KEY / LLM_BASE_URL / LLM_MODEL_NAME (reuse the AegeanBench key).

Every function takes an injectable `complete_fn` so parsing/assembly is unit-
testable without a real model; the default hits LLMPool.
"""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Dict, List, Optional

try:
    from .population_models import BehaviorProfile, Demographics, Psychographics
except ImportError:  # standalone (tests)
    from population_models import BehaviorProfile, Demographics, Psychographics

CompleteFn = Callable[[str, str], str]   # (system, user) -> text
_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def _extra_body(base_url: Optional[str] = None) -> Dict:
    """Provider-specific request body (the DeepSeek thinking flag). {} when
    running standalone without the app package, or when the endpoint doesn't
    understand it."""
    try:
        from ..config import llm_extra_body
    except ImportError:  # standalone (tests)
        return {}
    return llm_extra_body(base_url)


def _with_transient_retry(fn, what: str):
    """Long-backoff retry on 429/5xx/timeouts (retry-after aware) — one
    gateway hiccup must not kill a whole panel/arena run. Passthrough when
    running standalone without the utils package."""
    try:
        from ..utils.llm_client import call_with_transient_retry
    except ImportError:  # standalone (tests)
        return fn()
    return call_with_transient_retry(fn, what=what)


def complete(system: str, user: str, *, temperature: float = 0.3,
             max_tokens: int = 800) -> str:
    """One chat completion via the next LLMPool endpoint (round-robin)."""
    try:
        from ..utils.llm_pool import get_pool
    except ImportError:  # standalone
        from llm_pool import get_pool  # type: ignore
    ep = get_pool().next()
    client = ep.create_client()
    resp = _with_transient_retry(
        lambda: client.chat.completions.create(
            model=ep.model,
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": user}],
            temperature=temperature, max_tokens=max_tokens,
            extra_body=ep.extra_body,
        ),
        what="adapter.complete",
    )
    return resp.choices[0].message.content or ""


def survey_llm_call(system: str, user: str) -> str:
    """The (system,user)->str callable Survey Engine expects."""
    return complete(system, user, temperature=0.2, max_tokens=400)


def _pool_client():
    try:
        from ..utils.llm_pool import get_pool
    except ImportError:  # standalone
        from llm_pool import get_pool  # type: ignore
    return get_pool().next().create_client()


def complete_for(model_id: str, *, client_factory=None,
                 temperature: float = 0.3, max_tokens: int = 800) -> CompleteFn:
    """
    Return a (system,user)->str completion fn bound to a SPECIFIC model, via the
    same key/base_url as the pool (only the model name changes).

    DEPRECATED: this backs the multi-model arena comparison, which assumed a
    gateway serving many vendors' models. Now that everything runs on DeepSeek
    directly, the only reachable models are deepseek-v4-flash/-pro, so there is
    nothing meaningful to compare. Kept for the /panel model override.
    `client_factory` is injectable for tests.
    """
    def _fn(system: str, user: str) -> str:
        client = client_factory() if client_factory else _pool_client()
        resp = _with_transient_retry(
            lambda: client.chat.completions.create(
                model=model_id,
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": user}],
                temperature=temperature, max_tokens=max_tokens,
                extra_body=_extra_body(),
            ),
            what=f"adapter.complete_for[{model_id}]",
        )
        return resp.choices[0].message.content or ""
    return _fn


# ── persona upper-layer generation (L2/L3/L4) ─────────────────

_PERSONA_SYS = (
    "你是人口合成助手。给定一个人的硬人口学画像，生成其心理/行为画像与一段小传，"
    "要与人口学一致、真实可信。只输出 JSON，不要多余文字。\n"
    "LANGUAGE: every output STRING VALUE (values, life_goals, info_sources, "
    "purchase_frequency, decision_style, narrative, ...) MUST be written in "
    "ENGLISH — the product's output language. Translate any local terms."
)


def _persona_user(d: Demographics) -> str:
    facts = f"年龄段{d.age_band}、性别{d.gender}"
    for label, val in (("地区", d.region), ("收入", d.income_band),
                       ("教育", d.education), ("职业", d.occupation)):
        if val:
            facts += f"、{label}{val}"
    return (
        f"此人：{facts}。\n输出 JSON（数值 0-1，与人口学一致）：\n"
        "{\n"
        '  "big_five": {"openness":0-1,"conscientiousness":0-1,"extraversion":0-1,'
        '"agreeableness":0-1,"neuroticism":0-1},\n'
        '  "values": ["<2-4个价值观关键词>"],\n'
        '  "life_goals": ["<1-3个人生目标>"],\n'
        '  "political_lean": "left|center|right",\n'
        '  "institutional_trust": 0-1, "social_trust": 0-1, "openness_to_change": 0-1,\n'
        '  "media_diet": {"<渠道>": <每日小时数>},\n'
        '  "info_sources": ["<主要信息来源>"],\n'
        '  "price_sensitivity": 0-1, "brand_loyalty": 0-1,\n'
        '  "tech_adoption": "early|mainstream|late", "purchase_frequency": "<一句话>",\n'
        '  "decision_style": "<一句话>",\n'
        '  "narrative": "<150-300字第一人称小传>"\n'
        "}"
    )


def _parse_upper(raw: str) -> Dict:
    m = _JSON_RE.search(raw or "")
    obj: Dict = {}
    if m:
        try:
            obj = json.loads(m.group(0))
        except (ValueError, TypeError):
            obj = {}
    def _num(key):
        v = obj.get(key)
        return float(v) if _is_num(v) else None

    psy = Psychographics(
        big_five={k: float(v) for k, v in (obj.get("big_five") or {}).items()
                  if _is_num(v)},
        values=list(obj.get("values") or []),
        life_goals=list(obj.get("life_goals") or []),
        political_lean=obj.get("political_lean"),
        institutional_trust=_num("institutional_trust"),
        social_trust=_num("social_trust"),
        openness_to_change=_num("openness_to_change"),
    )
    beh = BehaviorProfile(
        media_diet={k: float(v) for k, v in (obj.get("media_diet") or {}).items()
                    if _is_num(v)},
        info_sources=list(obj.get("info_sources") or []),
        decision_style=obj.get("decision_style"),
        price_sensitivity=_num("price_sensitivity"),
        brand_loyalty=_num("brand_loyalty"),
        tech_adoption=obj.get("tech_adoption"),
        purchase_frequency=obj.get("purchase_frequency"),
    )
    return {"psychographics": psy, "behavior": beh,
            "narrative": str(obj.get("narrative") or "")}


def _is_num(v) -> bool:
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


def generate_persona_uppers(
    demographics: List[Demographics], *,
    complete_fn: Optional[CompleteFn] = None,
    max_workers: int = 8,
) -> List[Dict]:
    """
    Fill L2/L3/L4 for a batch of L1 demographics. Returns one dict per input
    (aligned) with keys {psychographics, behavior, narrative} suitable as
    build_population's `upper_layer_fn` output. A per-persona failure yields
    empty L2/L3 rather than aborting the batch.
    """
    fn = complete_fn or complete

    def _one(d: Demographics) -> Dict:
        try:
            return _parse_upper(fn(_PERSONA_SYS, _persona_user(d)))
        except Exception:
            return {"psychographics": Psychographics(), "behavior": BehaviorProfile(),
                    "narrative": ""}

    with ThreadPoolExecutor(max_workers=max(1, min(max_workers, len(demographics) or 1))) as pool:
        return list(pool.map(_one, demographics))
