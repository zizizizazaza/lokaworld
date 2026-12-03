"""
survey_engine.py — Synthetic Audience Survey & Willingness-to-Pay (WTP) Engine.

Handles market research, concept testing, and pricing elasticity questions such as:
  - "按一线城市人口结构生成 500 个虚拟用户，测他们对一款 299 元 AI 硬件的购买意愿、最高愿付价格和最大顾虑"
  - "Survey 300 US remote workers on a $29/mo AI meeting assistant: purchase intent, WTP, and top objections"

Pipeline stages (matching pipeline_v2):
  1. analyze_survey()         -> intake card (template="survey", editable sample_size / base_price)
  2. build_survey_plan()      -> stratified synthetic respondent pool + evaluation batches
  3. run_survey_respondents() -> parallel batched LLM persona responses (with calibrated fallback)
  4. aggregate_survey()       -> exact Python statistics: overall intent, segment cross-tabs,
                                 price-elasticity / revenue curve, concerns & appeals, verbatim quotes
  5. build_survey_report()    -> Loka-style Markdown report with [[exhibit]] charts + full Appendix
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import logging
import math
import random
import re
from collections import Counter
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

CompleteFn = Callable[[str, str], str]

try:
    from . import person_profile as pf
    from .scenario_record import ScenarioRecord, fmt_metric, interval, report_section
except ImportError:  # standalone
    import person_profile as pf  # type: ignore
    from scenario_record import ScenarioRecord, fmt_metric, interval, report_section  # type: ignore


# ────────────────────────────────────────── helpers ──

def _parse_json(raw: str) -> Optional[Any]:
    if not raw:
        return None
    s = raw.strip()
    m = re.search(r"```(?:json)?\s*([\{\[].*?[\}\]])\s*```", s, re.DOTALL)
    if m:
        s = m.group(1)
    else:
        a = min([i for i in (s.find("{"), s.find("[")) if i != -1], default=-1)
        b = max(s.rfind("}"), s.rfind("]"))
        if a != -1 and b > a:
            s = s[a:b + 1]
    try:
        return json.loads(s)
    except Exception:  # noqa: BLE001
        return None


def _seed_from(text: str) -> int:
    return int(hashlib.sha256((text or "survey").encode("utf-8")).hexdigest()[:8], 16)


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _currency_symbol(cur: str) -> str:
    return {"CNY": "¥", "RMB": "¥", "USD": "$", "EUR": "€", "GBP": "£", "HKD": "HK$", "JPY": "JP¥"}.get(
        (cur or "CNY").upper(), f"{cur} "
    )


def _fmt_price(val: Optional[float], cur: str) -> str:
    if val is None or not math.isfinite(val):
        return "—"
    sym = _currency_symbol(cur)
    if abs(val) >= 1000:
        return f"{sym}{val:,.0f}"
    if abs(val - round(val)) < 0.05:
        return f"{sym}{val:.0f}"
    return f"{sym}{val:.1f}"


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def _exhibit(spec: Dict[str, Any]) -> str:
    return "[[exhibit]]" + json.dumps(spec, ensure_ascii=False) + "[[/exhibit]]"


# ────────────────────────────────────────── intake & normalization ──

_SURVEY_SPEC_SYS = """You are a quantitative market research designer. Convert the user's question into a clean synthetic audience survey specification in JSON.

Rules:
- Language: match the user's language (Chinese if Chinese, English if English).
- sample_size: integer between 20 and 1000 (respect the user's requested number clamped to [20, 1000]; default 300).
- currency: ISO code like "CNY" or "USD".
- base_price: number if a product/subscription price is mentioned or implied, else null.
- comparison_price: the other specific price the user wants to compare with base_price, if stated; otherwise null.
- price_points: 4 to 6 ascending test price points around base_price for demand/revenue elasticity (e.g. [0.6x, 0.8x, 1.0x, 1.3x, 1.6x] rounded cleanly), or [] if pricing is completely irrelevant to the question.
- segments: 4 to 5 realistic population segments whose `share` sums to 1.0. Each segment has:
  {"id": "seg1", "label": "...", "share": 0.25, "age_band": "22-30", "income_band": "...", "trait": "short behavioral profile", "price_sensitivity": 0.2 to 0.9}
- concerns_catalog: 5 realistic potential objections/concerns for this product/topic.
- appeals_catalog: 4 realistic key selling points / value drivers.
- target_population: concise description of the sampling frame (e.g. "一线城市 18-55 岁常住成年消费者").

Return ONLY valid JSON:
{
  "title": "...",
  "summary": "1-2 sentence summary of the survey objective",
  "product_or_topic": "...",
  "target_population": "...",
  "currency": "CNY",
  "sample_size": 300,
  "base_price": 299,
  "comparison_price": null,
  "price_points": [149, 199, 299, 399, 499],
  "segments": [...],
  "concerns_catalog": [...],
  "appeals_catalog": [...],
  "limitations": ["...", "..."]
}"""


def _extract_first_int(text: str, patterns: List[str], default: int, lo: int, hi: int) -> int:
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            try:
                val = int(m.group(1))
                return int(_clamp(val, lo, hi))
            except (ValueError, IndexError):
                pass
    return default


def _extract_prices(text: str) -> Tuple[List[float], str]:
    number = r"(\d+(?:\.\d+)?)"
    patterns = [
        ("CNY", rf"[¥￥]\s*{number}|(?<!美){number}\s*(?:元|块|rmb|cny)"),
        ("USD", rf"\$\s*{number}|{number}\s*(?:美元|usd)"),
    ]
    for currency, pattern in patterns:
        values = [float(m[0] or m[1]) for m in re.findall(pattern, text, re.IGNORECASE)]
        prices = list(dict.fromkeys(v for v in values if math.isfinite(v) and v > 0))
        if prices:
            return prices, currency
    cur = "CNY" if pf.detect_lang(text) == "zh" else "USD"
    return [], cur


def _default_price_points(base_price: Optional[float]) -> List[float]:
    if base_price is None or base_price <= 0:
        return []
    mults = (0.55, 0.75, 1.0, 1.25, 1.55)
    pts = []
    for mu in mults:
        raw = base_price * mu
        if raw >= 1000:
            v = round(raw / 50.0) * 50.0
        elif raw >= 100:
            v = round(raw / 10.0) * 10.0 - (1.0 if int(base_price) % 10 == 9 else 0.0)
        elif raw >= 10:
            v = round(raw)
        else:
            v = round(raw, 1)
        v = max(1.0, v)
        if v not in pts:
            pts.append(v)
    if base_price not in pts:
        pts.append(base_price)
    return sorted(pts)[:6]


def _default_survey_spec(question: str, lang: str) -> Dict[str, Any]:
    zh = lang == "zh"
    n = _extract_first_int(
        question,
        [r"(\d+)\s*(?:个|名|位)?(?:虚拟)?(?:用户|消费者|受众|人群|居民|受访者|顾客|样本|买家)",
         r"(\d+)\s*(?:synthetic\s+)?(?:users?|consumers?|respondents?|customers?|people|participants?)"],
        default=300, lo=20, hi=1000,
    )
    prices, cur = _extract_prices(question)
    base_price = prices[0] if prices else None
    pts = _default_price_points(base_price)
    if zh:
        segs = [
            {"id": "early_adopter", "label": "科技尝鲜族", "share": 0.20, "age_band": "22-32",
             "income_band": "月入 1.5万-3万", "trait": "热衷新品与效率工具，愿意为创新体验溢价买单", "price_sensitivity": 0.30},
            {"id": "pragmatic_value", "label": "性价比实用派", "share": 0.35, "age_band": "25-38",
             "income_band": "月入 1万-2万", "trait": "重视高频刚需与投入产出比，会仔细对比平替方案", "price_sensitivity": 0.65},
            {"id": "affluent_quality", "label": "高净值品质派", "share": 0.20, "age_band": "32-48",
             "income_band": "月入 3万以上", "trait": "时间敏感、看重品牌口碑与省心体验，对价格不敏感", "price_sensitivity": 0.22},
            {"id": "cautious_wait", "label": "观望保守派", "share": 0.25, "age_band": "35-55",
             "income_band": "月入 0.8万-1.5万", "trait": "对新概念持怀疑态度，担心吃灰与学习成本", "price_sensitivity": 0.82},
        ]
        concerns = ["担心买完吃灰/使用频率低", "定价偏高/性价比不足", "担心隐私安全或数据泄露", "现有手机/免费工具可替代", "学习成本高或售后服务不明确"]
        appeals = ["显著节省时间/提升效率", "新奇智能体验与情绪价值", "设计便携与日常高频场景契合", "相比同类高端产品性价比突出"]
        pop = "目标城市成年消费人群（按消费态度与收入分层抽样）"
        lims = [
            "虚拟受访者反映的是基于人口画像与消费偏好的陈述偏好（Stated Preference），真实下单转化通常存在 20%–40% 的意愿折损。",
            "未包含线下体验、KOL 种草与促销满减等营销触点对实际转化的拉动效应。",
        ]
    else:
        segs = [
            {"id": "early_adopter", "label": "Tech Early Adopters", "share": 0.20, "age_band": "22-34",
             "income_band": "$80k-$150k", "trait": "Eager to try new tools and willing to pay for novel capabilities", "price_sensitivity": 0.30},
            {"id": "pragmatic_value", "label": "Pragmatic Value Seekers", "share": 0.35, "age_band": "26-40",
             "income_band": "$55k-$100k", "trait": "ROI-focused, compares against free or existing alternatives", "price_sensitivity": 0.65},
            {"id": "affluent_quality", "label": "Affluent Time-Savers", "share": 0.20, "age_band": "34-52",
             "income_band": "$150k+", "trait": "Values reliability and time savings over low price", "price_sensitivity": 0.22},
            {"id": "cautious_wait", "label": "Skeptical Wait-and-See", "share": 0.25, "age_band": "36-58",
             "income_band": "$40k-$75k", "trait": "Cautious about hype, worries about low actual usage", "price_sensitivity": 0.82},
        ]
        concerns = ["Low repeat usage / shelfware risk", "Price feels too high for the value", "Privacy & data security concerns", "Existing free/built-in tools are good enough", "Onboarding friction or lock-in"]
        appeals = ["Clear time savings & productivity boost", "Novel AI capability", "Seamless daily workflow fit", "Strong value vs premium competitors"]
        pop = "Target adult consumer population (stratified by segment & income)"
        lims = [
            "Synthetic respondents reflect stated preference; real-world checkout conversion typically exhibits a 20%–40% intent-to-action gap.",
            "Does not model social proof, hands-on demos, or promotional discounting.",
        ]
    return {
        "title": (question[:38] + ("…" if len(question) > 38 else "")),
        "summary": question[:240],
        "product_or_topic": question[:120],
        "target_population": pop,
        "currency": cur,
        "sample_size": n,
        "base_price": base_price,
        "comparison_price": prices[1] if len(prices) > 1 else None,
        "price_points": pts,
        "segments": segs,
        "concerns_catalog": concerns,
        "appeals_catalog": appeals,
        "limitations": lims,
    }


def _clean_survey_spec(raw: Optional[Dict[str, Any]], question: str, lang: str) -> Dict[str, Any]:
    fb = _default_survey_spec(question, lang)
    if not isinstance(raw, dict):
        return fb
    spec = dict(fb)
    for k in ("title", "summary", "product_or_topic", "target_population", "currency"):
        if isinstance(raw.get(k), str) and raw[k].strip():
            spec[k] = raw[k].strip()[:240]
    try:
        n = int(round(float(raw.get("sample_size", fb["sample_size"]))))
        spec["sample_size"] = int(_clamp(n, 20, 1000))
    except (TypeError, ValueError):
        pass
    if raw.get("base_price") is not None:
        try:
            bp = float(raw["base_price"])
            if math.isfinite(bp) and bp > 0:
                spec["base_price"] = bp
        except (TypeError, ValueError):
            pass
    if raw.get("comparison_price") is not None:
        try:
            other = float(raw["comparison_price"])
            if math.isfinite(other) and other > 0:
                spec["comparison_price"] = other
        except (TypeError, ValueError):
            pass
    if isinstance(raw.get("price_points"), list):
        pts = []
        for x in raw["price_points"]:
            try:
                v = float(x)
                if math.isfinite(v) and v > 0:
                    pts.append(round(v, 2))
            except (TypeError, ValueError):
                pass
        pts = sorted(set(pts))[:6]
        if pts:
            spec["price_points"] = pts
        elif spec.get("base_price"):
            spec["price_points"] = _default_price_points(spec["base_price"])
    if isinstance(raw.get("segments"), list) and len(raw["segments"]) >= 2:
        segs = []
        for i, s in enumerate(raw["segments"][:6]):
            if not isinstance(s, dict) or not str(s.get("label") or "").strip():
                continue
            try:
                sh = max(0.05, float(s.get("share", 0.25)))
            except (TypeError, ValueError):
                sh = 0.25
            try:
                ps = _clamp(float(s.get("price_sensitivity", 0.5)), 0.1, 0.95)
            except (TypeError, ValueError):
                ps = 0.5
            segs.append({
                "id": str(s.get("id") or f"seg{i + 1}").strip()[:24],
                "label": str(s["label"]).strip()[:36],
                "share": sh,
                "age_band": str(s.get("age_band") or "25-45").strip()[:20],
                "income_band": str(s.get("income_band") or "—").strip()[:30],
                "trait": str(s.get("trait") or "").strip()[:120],
                "price_sensitivity": round(ps, 2),
            })
        if len(segs) >= 2:
            tot_sh = sum(s["share"] for s in segs)
            for s in segs:
                s["share"] = round(s["share"] / tot_sh, 4)
            spec["segments"] = segs
    for k in ("concerns_catalog", "appeals_catalog", "limitations"):
        if isinstance(raw.get(k), list):
            cleaned = [str(x).strip()[:160] for x in raw[k] if str(x).strip()][:6]
            if cleaned:
                spec[k] = cleaned
    return spec


def _comparison_price(spec):
    price = spec.get("base_price")
    if not price:
        return None
    explicit = spec.get("comparison_price")
    if explicit and explicit != price:
        return explicit
    return min((p for p in spec.get("price_points", []) if p != price),
               key=lambda p: (abs(p - price), p), default=None)


def _survey_card_from_spec(spec: Dict[str, Any], lang: str, router_meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    zh = lang == "zh"
    inputs: List[Dict[str, Any]] = [
        {"id": "sample_size", "label": "虚拟受访样本数" if zh else "Synthetic sample size",
         "value": spec["sample_size"], "unit": "count", "stated": True},
    ]
    if spec.get("base_price") is not None:
        inputs.append({
            "id": "base_price", "label": "基准测试定价" if zh else "Baseline price",
            "value": spec["base_price"], "unit": "money", "stated": True,
        })
        alternate = _comparison_price(spec)
        if alternate is not None:
            inputs.append({
                "id": "comparison_price", "label": "对比情景定价" if zh else "Comparison price",
                "value": alternate, "unit": "money", "stated": True,
            })
    opts = [{"id": s["id"], "label": f"{s['label']} ({int(round(s['share'] * 100))}%)"} for s in spec["segments"][:4]]
    return {
        "kind": "decision",
        "template": "survey",
        "lang": lang,
        "summary": spec["summary"],
        "currency": spec["currency"],
        "horizon_years": None,
        "options": opts,
        "inputs": inputs,
        "dimensions": [
            {"id": "intent", "label": "购买/支持意愿率" if zh else "Purchase / support intent", "kind": "measure", "weight": 5, "better": "higher"},
            {"id": "wtp", "label": "最高愿付价格 (WTP)" if zh else "Willingness to pay (WTP)", "kind": "money", "weight": 4, "better": "higher"},
        ],
        "variants": [],
        "missing": [],
        "thin": False,
        "weights_confirmed": True,
        "survey": spec,
        "router_meta": router_meta or {"mode": "survey", "submode": None, "confidence": 0.9, "source": "router"},
        "sim": {"agents": spec["sample_size"], "rounds": 1, "storylines": 2 if _comparison_price(spec) is not None else 1, "models": 1},
    }


def analyze_survey(
    question: str,
    complete_fn: Optional[CompleteFn] = None,
    router_meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    lang = pf.detect_lang(question)
    raw = None
    if complete_fn is not None:
        try:
            raw = _parse_json(complete_fn(_SURVEY_SPEC_SYS, f"Question:\n{question}\n\nDesign the survey JSON."))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"survey_engine.analyze_survey LLM failed: {e}")
    spec = _clean_survey_spec(raw, question, lang)
    return _survey_card_from_spec(spec, lang, router_meta=router_meta)


def normalize_survey_card(card: Dict[str, Any], question: str) -> Dict[str, Any]:
    lang = card.get("lang") or pf.detect_lang(question)
    spec = _clean_survey_spec(card.get("survey"), question, lang)
    # Apply editable inputs from the card
    comparison = None
    for inp in card.get("inputs") or []:
        iid = inp.get("id")
        val = inp.get("value")
        if val is None or val == "":
            continue
        try:
            fv = float(val)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(fv):
            continue
        if iid == "sample_size" and fv >= 20:
            spec["sample_size"] = int(_clamp(round(fv), 20, 1000))
        elif iid == "base_price" and fv > 0:
            if abs(fv - (spec.get("base_price") or 0)) > 1e-6:
                spec["base_price"] = fv
                spec["price_points"] = _default_price_points(fv)
        elif iid == "comparison_price" and fv > 0:
            comparison = round(fv, 2)
    if comparison is not None and spec.get("base_price") and comparison != spec["base_price"]:
        spec["comparison_price"] = comparison
        spec["price_points"] = sorted({*spec.get("price_points", []), spec["base_price"], comparison})
    return _survey_card_from_spec(spec, lang, router_meta=card.get("router_meta"))


# ────────────────────────────────────────── synthetic respondent pool ──

_ZH_SURNAMES = list("陈林黄张李王吴刘蔡杨许郑谢郭洪邱曾廖赖徐周叶苏庄吕江何萧罗高潘简朱钟彭游詹胡施沈")
_ZH_GIVEN = ["明", "浩", "婷", "宇", "佳", "欣", "杰", "静", "磊", "芳", "洋", "敏", "俊", "晨", "怡", "凯", "琪", "航", "琳", "哲"]
_EN_FIRST = ["Alex", "Jordan", "Maya", "Liam", "Sofia", "Noah", "Chloe", "Ethan", "Priya", "Marcus", "Hannah", "Lucas", "Elena", "David", "Nora", "Sam"]
_EN_LAST = ["Chen", "Patel", "Miller", "Garcia", "Kim", "Johnson", "Brown", "Davis", "Wilson", "Taylor", "Anderson", "Thomas", "Moore", "Martin"]


def build_survey_plan(question: str, intake: Dict[str, Any], world: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    lang = intake.get("lang") or pf.detect_lang(question)
    zh = lang == "zh"
    spec = intake["survey"]
    seed = _seed_from(question + "|" + str(spec["sample_size"]))
    rng = random.Random(seed)

    total_n = int(spec["sample_size"])
    segs = spec["segments"]
    # Exact quota allocation summing to total_n
    counts = [max(1, int(round(total_n * s["share"]))) for s in segs]
    diff = total_n - sum(counts)
    idx = 0
    while diff != 0:
        if diff > 0:
            counts[idx % len(counts)] += 1
            diff -= 1
        else:
            if counts[idx % len(counts)] > 1:
                counts[idx % len(counts)] -= 1
                diff += 1
        idx += 1

    respondents: List[Dict[str, Any]] = []
    rid = 1
    for seg, cnt in zip(segs, counts):
        for _ in range(cnt):
            if zh:
                name = rng.choice(_ZH_SURNAMES) + rng.choice(_ZH_GIVEN) + (rng.choice(_ZH_GIVEN) if rng.random() < 0.45 else "")
                card_line = f"{name} · {seg['label']} · {seg['age_band']}岁 · {seg['income_band']} · {seg['trait']}"
            else:
                name = f"{rng.choice(_EN_FIRST)} {rng.choice(_EN_LAST)}"
                card_line = f"{name} · {seg['label']} · age {seg['age_band']} · {seg['income_band']} · {seg['trait']}"
            # Individual heterogeneity jitter around segment price sensitivity
            ps = round(_clamp(seg["price_sensitivity"] + rng.uniform(-0.14, 0.14), 0.08, 0.96), 2)
            respondents.append({
                "id": rid,
                "name": name,
                "segment_id": seg["id"],
                "segment_label": seg["label"],
                "age_band": seg["age_band"],
                "income_band": seg["income_band"],
                "trait": seg["trait"],
                "price_sensitivity": ps,
                "card_line": card_line,
            })
            rid += 1

    rng.shuffle(respondents)

    # Batch into ~16–29 batches for fast parallel LLM execution (scales cleanly up to 1,000 respondents)
    batch_size = max(10, min(35, math.ceil(len(respondents) / 16)))
    batches = [respondents[i:i + batch_size] for i in range(0, len(respondents), batch_size)]

    return {
        "seed": seed,
        "lang": lang,
        "spec": spec,
        "respondents": respondents,
        "batches": batches,
        "n_batches": len(batches),
    }


# ────────────────────────────────────────── parallel respondent evaluation ──

def _batch_sys_prompt(spec: Dict[str, Any], lang: str) -> str:
    zh = lang == "zh"
    has_price = spec.get("base_price") is not None
    concerns_str = " / ".join(spec["concerns_catalog"])
    appeals_str = " / ".join(spec["appeals_catalog"])
    if zh:
        price_hint = (
            f"- 本题展示的定价为 {_fmt_price(spec['base_price'], spec['currency'])}，intent 必须针对这个价格。"
            f"另给出合理的最高愿付价 wtp（纯数字，币种 {spec['currency']}，若完全不想买可填 0）。\n"
            if has_price else "- 若不涉及具体定价，wtp 填 null。\n"
        )
        return (
            "你是一个严谨的合成受众调研模拟器。下面会提供一批带有明确人口画像与价格敏感度的虚拟受访者。\n"
            "请严格站在每个受访者各自的人设、收入与消费习惯立场上独立作答——不要让所有人都给高分，观望派和价格敏感群体应真实表达犹豫或拒绝。\n"
            f"- 常见顾虑参考（可从中选最贴合的，或写更具体的短语）：{concerns_str}\n"
            f"- 常见卖点参考：{appeals_str}\n"
            f"{price_hint}"
            "请仅返回 JSON 数组，每个元素对应一位受访者：\n"
            '[{"id": 1, "intent": 1到5整数(1=绝不考虑,2=不太可能,3=中立观望,4=比较愿意,5=非常愿意), '
            '"wtp": 数字或null, "concern": "最核心顾虑(15字内)", "appeal": "最吸引点(15字内)", '
            '"quote": "一句真实的口语化原声反馈(25字内)"}]'
        )
    price_hint = (
        f"- Shown price is {_fmt_price(spec['base_price'], spec['currency'])}. Rate intent at this exact price. "
        f"Also give the maximum willingness-to-pay `wtp` (number in {spec['currency']}, 0 if unwilling).\n"
        if has_price else "- Set `wtp` to null if pricing is not applicable.\n"
    )
    return (
        "You are a rigorous synthetic audience survey panel simulator. Play each listed respondent authentically based on their segment, income, and price sensitivity. "
        "Maintain realistic variance — skeptical and price-sensitive respondents should frequently score 1–3.\n"
        f"- Common concerns: {concerns_str}\n"
        f"- Common appeals: {appeals_str}\n"
        f"{price_hint}"
        "Return ONLY a JSON array, one object per respondent:\n"
        '[{"id": 1, "intent": 1..5, "wtp": number_or_null, "concern": "short phrase", "appeal": "short phrase", "quote": "one short natural quote"}]'
    )


def _fallback_respondent_answer(r: Dict[str, Any], spec: Dict[str, Any], rng: random.Random, zh: bool) -> Dict[str, Any]:
    """Calibrated persona-conditioned fallback when an LLM batch fails or is disabled."""
    ps = float(r.get("price_sensitivity", 0.5))
    # Lower price sensitivity -> higher baseline intent
    bp = spec.get("base_price")
    reference = spec.get("reference_price") or bp
    base_intent = 4.3 - 2.3 * ps + rng.gauss(0.0, 0.75)
    price_effect = (math.log2(bp) - math.log2(reference)) * (1 + ps) if bp and reference else 0
    intent = int(_clamp(round(base_intent - price_effect), 1, 5))
    wtp = None
    if bp is not None and bp > 0:
        mult = _clamp(1.45 - 0.95 * ps + rng.gauss(0.0, 0.22), 0.15, 2.0)
        if round(base_intent) <= 1:
            mult *= 0.4
        wtp = round(reference * mult, 1)
    concerns = spec.get("concerns_catalog") or (["性价比与实用性"] if zh else ["Value for money"])
    appeals = spec.get("appeals_catalog") or (["效率提升"] if zh else ["Efficiency"])
    concern = concerns[int(_clamp(ps * len(concerns) + rng.uniform(-1, 1), 0, len(concerns) - 1))]
    appeal = rng.choice(appeals)
    if zh:
        quote = (
            f"如果能稳定解决日常刚需，{_fmt_price(wtp, spec['currency']) if wtp else '这个方案'}我会考虑入手。"
            if intent >= 4 else f"主要还是担心{concern}，先观望看看真实口碑再说。"
        )
    else:
        quote = (
            f"Looks genuinely useful — I'd consider it around {_fmt_price(wtp, spec['currency']) if wtp else 'this offer'}."
            if intent >= 4 else f"I'm hesitant mostly due to {concern}; I'd wait for reviews."
        )
    return {
        "id": r["id"],
        "intent": intent,
        "wtp": wtp,
        "concern": concern,
        "appeal": appeal,
        "quote": quote,
        "llm_ok": False,
    }


def run_survey_respondents(
    question: str,
    intake: Dict[str, Any],
    plan: Dict[str, Any],
    complete_fn: Optional[CompleteFn] = None,
    *,
    emit=None,
    cancel_check=None,
) -> Dict[str, Any]:
    spec = plan["spec"]
    lang = plan["lang"]
    zh = lang == "zh"
    batches = plan["batches"]
    sys_p = _batch_sys_prompt(spec, lang)

    def _run_one_batch(b_idx: int, batch: List[Dict[str, Any]]) -> Tuple[int, List[Dict[str, Any]], bool]:
        if cancel_check:
            cancel_check()
        rng = random.Random(plan["seed"] + b_idx * 997)
        seeds = {r["id"]: rng.getrandbits(64) for r in batch}

        def fallback(r):
            return _fallback_respondent_answer(r, spec, random.Random(seeds[r["id"]]), zh)

        if complete_fn is None:
            return b_idx, [fallback(r) for r in batch], False

        lines = [f"Survey Topic: {spec['product_or_topic']}"]
        if spec.get("base_price") is not None:
            lines.append(f"Baseline Price: {_fmt_price(spec['base_price'], spec['currency'])}")
        lines.append("\nRespondents:")
        for r in batch:
            lines.append(f"- #{r['id']} | {r['card_line']} | price_sensitivity={r['price_sensitivity']}")
        user_p = "\n".join(lines)

        parsed = None
        try:
            raw = complete_fn(sys_p, user_p)
            parsed = _parse_json(raw)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"survey batch {b_idx + 1} LLM failed: {e}")

        by_id: Dict[int, Dict[str, Any]] = {}
        if isinstance(parsed, list):
            for item in parsed:
                if not isinstance(item, dict):
                    continue
                try:
                    rid = int(item.get("id"))
                    intent = int(_clamp(round(float(item.get("intent", 3))), 1, 5))
                except (TypeError, ValueError):
                    continue
                wtp = None
                if spec.get("base_price") is not None and item.get("wtp") is not None:
                    try:
                        w = float(item["wtp"])
                        if math.isfinite(w) and w >= 0:
                            wtp = round(w, 2)
                    except (TypeError, ValueError):
                        pass
                by_id[rid] = {
                    "id": rid,
                    "intent": intent,
                    "wtp": wtp,
                    "concern": str(item.get("concern") or "").strip()[:48] or (spec["concerns_catalog"][0] if spec["concerns_catalog"] else "—"),
                    "appeal": str(item.get("appeal") or "").strip()[:48] or (spec["appeals_catalog"][0] if spec["appeals_catalog"] else "—"),
                    "quote": str(item.get("quote") or "").strip()[:120],
                    "llm_ok": True,
                }

        out = []
        ok_count = 0
        for r in batch:
            if r["id"] in by_id:
                out.append(by_id[r["id"]])
                ok_count += 1
            else:
                out.append(fallback(r))
        return b_idx, out, ok_count >= max(1, len(batch) // 2)

    all_responses: List[Dict[str, Any]] = []
    done = 0
    llm_ok_batches = 0
    max_workers = min(8, max(1, len(batches)))
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = [pool.submit(_run_one_batch, i, b) for i, b in enumerate(batches)]
        for fut in concurrent.futures.as_completed(futs):
            if cancel_check:
                cancel_check()
            _, res_list, batch_ok = fut.result()
            all_responses.extend(res_list)
            if batch_ok:
                llm_ok_batches += 1
            done += 1
            if emit:
                emit("round_progress", {"round": done, "total": len(batches)})

    all_responses.sort(key=lambda x: x["id"])
    llm_ok_resp = sum(1 for x in all_responses if x.get("llm_ok"))

    return {
        "template": "survey",
        "roster": [{"id": s["id"], "name": s["label"], "role": s["trait"]} for s in spec["segments"]],
        "responses": all_responses,
        "stats": {
            "calls": len(batches),
            "failed": len(batches) - llm_ok_batches,
            "llm_ok": llm_ok_resp,
            "total_respondents": len(all_responses),
        },
    }


# ────────────────────────────────────────── exact aggregation ──

def run_survey_scenarios(question, intake, plan, complete_fn=None, *, emit=None, cancel_check=None):
    spec, lang = plan["spec"], plan["lang"]
    baseline = spec.get("base_price")
    comparison = _comparison_price(spec)
    branches = [("baseline", baseline)]
    if comparison is not None:
        branches.append(("comparison", comparison))
    record = ScenarioRecord()
    base_run = None
    alternatives = {}
    debrief = []
    total_batches = len(branches) * len(plan["batches"])

    for index, (key, price) in enumerate(branches):
        offset = index * len(plan["batches"])

        def progress(kind, data):
            emit(kind, {**data, "round": offset + data["round"], "total": total_batches})

        scenario_spec = {**spec, "base_price": price, "reference_price": baseline}
        result = run_survey_respondents(question, intake, {**plan, "spec": scenario_spec}, complete_fn,
                                        emit=progress if emit else None, cancel_check=cancel_check)
        if key == "baseline":
            base_run = result
            by_id = {answer["id"]: answer for answer in result["responses"]}
            for profile in plan["respondents"]:
                rid = profile["id"]
                answer = by_id[rid]
                tags = [f"Intent {answer['intent']}/5"]
                if answer.get("wtp") is not None:
                    tags.append(f"Willing to pay {_fmt_price(answer['wtp'], spec['currency'])}")
                detail = tags + [f"Main concern · {answer['concern']}", f"Main appeal · {answer['appeal']}"]
                if not answer["llm_ok"]:
                    detail.append("Rule-based answer")
                record.participant(f"survey:{rid}", profile["name"], "Virtual respondent", profile["trait"],
                                   group=profile["segment_label"], profile={
                                       "tags": tags, "fields": [["Age band", profile["age_band"]],
                                                                ["Income band", profile["income_band"]]],
                                       "detailTitle": "Baseline survey response", "quote": answer["quote"],
                                       "detail": " · ".join(detail),
                                   })
        else:
            alternatives[key] = result["responses"]
        label = _fmt_price(price, spec["currency"]) if price is not None else ("基准问卷" if lang == "zh" else "Baseline survey")
        record.storyline(key, label, price=price, **({"parent": "baseline"} if index else {}))
        posts = [
            record.post(key, 1, f"survey:{answer['id']}", answer["quote"] or answer["concern"],
                        "ai" if answer["llm_ok"] else "rule", reference={"respondent_id": answer["id"]},
                        summary=f"{answer['intent']}/5")
            for answer in result["responses"]
        ]
        # Stratified first responses provide a small debrief, after both panels have locked their answers.
        by_id = {p["reference"]["respondent_id"]: p for p in posts if p["source"] == "ai"}
        by_segment = {}
        for respondent in plan["respondents"]:
            if respondent["id"] in by_id:
                by_segment.setdefault(respondent["segment_id"], by_id[respondent["id"]])
        debrief.extend(by_segment.values())
    record.debrief(debrief, complete_fn, lang, cancel_check=cancel_check)
    return {**base_run, **record.payload(), "scenario_responses": alternatives}


def _survey_scenario_results(plan, eval_rec, *, cancel_check=None):
    if eval_rec.get("record_version") not in (1, 2):
        return {}
    lang = plan["lang"]
    zh = lang == "zh"
    profiles = plan["respondents"]
    by_segment = {}
    for respondent in profiles:
        by_segment.setdefault(respondent["segment_id"], []).append(respondent["id"])
    summaries = []
    outcomes = []
    for story in eval_rec["storylines"]:
        key = story["key"]
        responses = eval_rec["responses"] if key == "baseline" else eval_rec["scenario_responses"][key]
        intents = {a["id"]: a["intent"] >= 4 for a in responses}
        outcomes.append(intents)
        summaries.append({"key": key, "label": story["label"], "metrics": [
            {"label": "明确意愿率" if zh else "Positive intent", "value": sum(intents.values()) / len(intents), "unit": "ratio"},
            {"label": "AI 作答数" if zh else "AI answers", "value": sum(a["llm_ok"] for a in responses), "unit": "count"},
        ]})
    count, seed = 200, plan["seed"] + 733
    rng = random.Random(seed)
    rates = [[] for _ in outcomes]
    for _ in range(count):
        if cancel_check:
            cancel_check()
        panel = [rid for ids in by_segment.values() for rid in rng.choices(ids, k=len(ids))]
        for values, intents in zip(rates, outcomes):
            values.append(sum(intents[rid] for rid in panel) / len(panel))
    for index, (summary, values) in enumerate(zip(summaries, rates)):
        summary["metrics"][0]["range"] = interval(values)
        if index:
            summary["metrics"].append({
                "label": "较基准意愿率差" if zh else "Intent change vs baseline",
                "value": summary["metrics"][0]["value"] - summaries[0]["metrics"][0]["value"],
                "unit": "pp", "range": interval([changed - base for changed, base in zip(values, rates[0])]),
            })
    return {"scenarios": summaries, "repetitions": {
        "count": count, "seed": seed, "unit": "paired_panels",
        "method": "按原分层配额重抽同一批虚拟受访者，复用各自已记录的答卷，估计模拟样本内的波动。"
        if zh else "Resamples respondents within strata using their recorded answers across scenarios. This measures variation within the synthetic panel.",
    }}

def _median(vals: List[float]) -> Optional[float]:
    if not vals:
        return None
    s = sorted(vals)
    m = len(s)
    return s[m // 2] if m % 2 == 1 else (s[m // 2 - 1] + s[m // 2]) / 2.0


def aggregate_survey(intake: Dict[str, Any], plan: Dict[str, Any], eval_rec: Dict[str, Any], *,
                     cancel_check=None) -> Dict[str, Any]:
    spec = plan["spec"]
    lang = plan["lang"]
    resp_map = {r["id"]: r for r in (eval_rec.get("responses") or [])}
    respondents = plan["respondents"]

    merged: List[Dict[str, Any]] = []
    for p in respondents:
        ans = resp_map.get(p["id"])
        if not ans:
            continue
        merged.append({**p, **ans})

    n = max(1, len(merged))
    intents = [m["intent"] for m in merged]
    willing = [m for m in merged if m["intent"] >= 4]
    strong = [m for m in merged if m["intent"] == 5]
    wtps = [float(m["wtp"]) for m in merged if m.get("wtp") is not None]

    overall = {
        "n": len(merged),
        "llm_ok": sum(1 for m in merged if m.get("llm_ok")),
        "intent_rate": len(willing) / n,
        "strong_intent_rate": len(strong) / n,
        "mean_score": sum(intents) / n,
        "median_wtp": _median(wtps),
        "mean_wtp": (sum(wtps) / len(wtps)) if wtps else None,
        "intent_dist": {str(k): sum(1 for x in intents if x == k) for k in range(1, 6)},
    }

    # Segment breakdown
    seg_rows: List[Dict[str, Any]] = []
    for seg in spec["segments"]:
        sub = [m for m in merged if m["segment_id"] == seg["id"]]
        sn = max(1, len(sub))
        sub_w = [float(m["wtp"]) for m in sub if m.get("wtp") is not None]
        top_c = Counter(m["concern"] for m in sub if m.get("concern")).most_common(1)
        seg_rows.append({
            "segment_id": seg["id"],
            "label": seg["label"],
            "n": len(sub),
            "share": len(sub) / n,
            "intent_rate": sum(1 for m in sub if m["intent"] >= 4) / sn,
            "mean_score": sum(m["intent"] for m in sub) / sn,
            "median_wtp": _median(sub_w),
            "top_concern": top_c[0][0] if top_c else "—",
        })
    seg_rows.sort(key=lambda r: r["intent_rate"], reverse=True)

    # Price elasticity & expected revenue per 100 users
    price_curve: List[Dict[str, Any]] = []
    optimal_price = None
    if spec.get("price_points") and wtps:
        best_rev = -1.0
        for p in spec["price_points"]:
            buyers = sum(1 for m in merged if m.get("wtp") is not None and float(m["wtp"]) >= p and m["intent"] >= 3)
            rate = buyers / n
            rev_per_100 = round(p * rate * 100.0, 1)
            row = {"price": p, "demand_rate": rate, "buyers": buyers, "rev_per_100": rev_per_100}
            price_curve.append(row)
            if rev_per_100 > best_rev:
                best_rev = rev_per_100
                optimal_price = row

    # Concerns & appeals
    concerns_top = [
        {"label": k, "count": v, "share": v / n}
        for k, v in Counter(m["concern"] for m in merged if m.get("concern")).most_common(6)
    ]
    appeals_top = [
        {"label": k, "count": v, "share": v / n}
        for k, v in Counter(m["appeal"] for m in merged if m.get("appeal")).most_common(5)
    ]

    # Representative quotes (mix of positive and skeptical across segments)
    quotes: List[Dict[str, Any]] = []
    seen_segs = set()
    for m in merged:
        if m.get("quote") and (m["segment_id"], m["intent"] >= 4) not in seen_segs:
            seen_segs.add((m["segment_id"], m["intent"] >= 4))
            quotes.append({
                "id": m["id"], "name": m["name"], "segment": m["segment_label"],
                "intent": m["intent"], "wtp": m.get("wtp"), "quote": m["quote"],
            })
        if len(quotes) >= 8:
            break

    return {
        "template": "survey",
        "lang": lang,
        "spec": spec,
        "overall": overall,
        "segments": seg_rows,
        "price_curve": price_curve,
        "optimal_price": optimal_price,
        "concerns": concerns_top,
        "appeals": appeals_top,
        "quotes": quotes,
        "sample_logs": merged[:20],
        **_survey_scenario_results(plan, eval_rec, cancel_check=cancel_check),
    }


# ────────────────────────────────────────── markdown report ──

def build_survey_report(
    question: str,
    intake: Dict[str, Any],
    world: Optional[Dict[str, Any]],
    plan: Dict[str, Any],
    eval_rec: Optional[Dict[str, Any]],
    results: Dict[str, Any],
    complete_fn: Optional[CompleteFn] = None,
) -> Dict[str, Any]:
    lang = results.get("lang") or intake.get("lang") or "zh"
    zh = lang == "zh"
    spec = results["spec"]
    ov = results["overall"]
    cur = spec["currency"]
    segs = results.get("segments") or []
    pcurve = results.get("price_curve") or []
    opt_p = results.get("optimal_price")

    title = (
        f"个人决策推演：{spec['title']}"
        if zh else f"Personal decision: {spec['title']}"
    )

    try:
        from . import narrative_writer as _nw
    except ImportError:
        import narrative_writer as _nw  # type: ignore
    narr = _nw.synthesize_narrative(
        "survey",
        question,
        {
            "product_or_topic": spec["product_or_topic"], "target_population": spec["target_population"],
            "currency": cur, "base_price": spec.get("base_price"),
            "overall": {
                "n": ov["n"], "llm_ok": ov["llm_ok"],
                "intent_rate_pct": round(ov["intent_rate"] * 100, 1),
                "strong_intent_rate_pct": round(ov["strong_intent_rate"] * 100, 1),
                "mean_score": round(ov["mean_score"], 2),
                "median_wtp": ov.get("median_wtp"), "mean_wtp": round(ov["mean_wtp"], 1) if ov.get("mean_wtp") is not None else None,
            },
            "segments": [
                {"label": s["label"], "n": s["n"], "intent_rate_pct": round(s["intent_rate"] * 100, 1),
                 "mean_score": round(s["mean_score"], 2), "median_wtp": s.get("median_wtp"), "top_concern": s["top_concern"]}
                for s in segs
            ],
            "price_curve": [{"price": p["price"], "demand_rate_pct": round(p["demand_rate"] * 100, 1), "rev_per_100": p["rev_per_100"]} for p in pcurve],
            "optimal_price": opt_p,
            "top_concerns": [{"label": c["label"], "share_pct": round(c["share"] * 100, 1)} for c in (results.get("concerns") or [])[:5]],
            "top_appeals": [{"label": a["label"], "share_pct": round(a["share"] * 100, 1)} for a in (results.get("appeals") or [])[:4]],
            "sample_quotes": [{"segment": q["segment"], "intent": q["intent"], "wtp": q.get("wtp"), "quote": q["quote"]} for q in (results.get("quotes") or [])[:6]],
        },
        complete_fn,
        lang=lang,
    )

    lines: List[str] = [f"# {title}", ""]

    # ── 1. 结论 (matches Personal Decision Section 1 — never place content before ## 1.) ──
    best_seg = segs[0] if segs else None
    worst_seg = segs[-1] if len(segs) > 1 else None
    top_concern = (results.get("concerns") or [None])[0]
    lines.append("## 1. 结论" if zh else "## 1. Verdict")
    lines.append("")
    if zh:
        verdict = (
            f"本次按目标人群配额分层抽样 **{ov['n']:,} 名**虚拟受访者"
            f"（其中 **{ov['llm_ok']}/{ov['n']}** 人由独立 AI 画像实时作答），总体明确购买/支持意愿（4–5分）为 **{_pct(ov['intent_rate'])}**"
            f"（综合均分 **{ov['mean_score']:.2f}/5.0**）。以下所有统计均由虚拟样本回复直接计算，未做编造。"
        )
    else:
        verdict = (
            f"Across **{ov['n']:,} stratified synthetic respondents** (**{ov['llm_ok']}/{ov['n']}** live AI persona responses), "
            f"overall positive purchase/support intent (4–5/5) is **{_pct(ov['intent_rate'])}** (mean **{ov['mean_score']:.2f}/5.0**)."
        )
    lines.append(verdict)
    lines.append("")

    if zh:
        if ov.get("median_wtp") is not None:
            wtp_line = f"- **愿付价格与最优定价**：样本中位最高愿付价（WTP）为 **{_fmt_price(ov['median_wtp'], cur)}**（均值 {_fmt_price(ov['mean_wtp'], cur)}）"
            if opt_p:
                wtp_line += f"。按基准答卷的愿付价和意愿评分估算，测试价位中 **{_fmt_price(opt_p['price'], cur)}** 的每百人预期营收最高（{_fmt_price(opt_p['rev_per_100'], cur)}，估算需求比例 {_pct(opt_p['demand_rate'])}）。"
            else:
                wtp_line += "。"
            lines.append(wtp_line)
        if best_seg and worst_seg and best_seg['intent_rate'] > worst_seg['intent_rate']:
            lines.append(
                f"- **人群分化**：**{best_seg['label']}**意愿最高（{_pct(best_seg['intent_rate'])}，均分 {best_seg['mean_score']:.2f}），"
                f"**{worst_seg['label']}**最低（{_pct(worst_seg['intent_rate'])}，均分 {worst_seg['mean_score']:.2f}）。"
            )
        if top_concern:
            lines.append(f"- **最大阻力**：排在第一位的顾虑是「**{top_concern['label']}**」（占全部受访者的 {_pct(top_concern['share'])}）。")
    else:
        if ov.get("median_wtp") is not None:
            wtp_line = f"- **Pricing & WTP**: Median WTP is **{_fmt_price(ov['median_wtp'], cur)}** (mean {_fmt_price(ov['mean_wtp'], cur)})"
            if opt_p:
                wtp_line += f". Using baseline WTP and intent, **{_fmt_price(opt_p['price'], cur)}** has the highest estimated revenue among the modeled prices ({_pct(opt_p['demand_rate'])} estimated demand)."
            else:
                wtp_line += "."
            lines.append(wtp_line)
        if best_seg and worst_seg and best_seg['intent_rate'] > worst_seg['intent_rate']:
            lines.append(f"- **Segment spread**: **{best_seg['label']}** leads ({_pct(best_seg['intent_rate'])}) vs **{worst_seg['label']}** ({_pct(worst_seg['intent_rate'])}).")
        if top_concern:
            lines.append(f"- **Top objection**: **{top_concern['label']}** ({_pct(top_concern['share'])} of respondents).")
    lines.append("")
    if narr.get("sec1_prose"):
        lines.append(narr["sec1_prose"])
        lines.append("")
    lines.extend(report_section(results, lambda v, unit: fmt_metric(v, unit, lambda x: _fmt_price(x, cur)),
                                question=question, complete_fn=complete_fn))

    # ── 2. 各维度差在哪 (matches Personal Decision Section 2) ──
    lines.append("## 2. 各人群差在哪" if zh else "## 2. How audience segments compare")
    lines.append("")
    if narr.get("sec2_prose"):
        lines.append(narr["sec2_prose"])
        lines.append("")
    if zh:
        lines.append("| 人群细分 | 样本数 | 购买/支持意愿率 | 意愿均分 | 中位愿付价 (WTP) | 首要顾虑 |")
        lines.append("|---|---:|---:|---:|---:|---|")
        for s in segs:
            lines.append(
                f"| {s['label']} | {s['n']} | {_pct(s['intent_rate'])} | {s['mean_score']:.2f} | "
                f"{_fmt_price(s['median_wtp'], cur)} | {s['top_concern']} |"
            )
    else:
        lines.append("| Segment | N | Positive Intent | Mean Score | Median WTP | Top Concern |")
        lines.append("|---|---:|---:|---:|---:|---|")
        for s in segs:
            lines.append(
                f"| {s['label']} | {s['n']} | {_pct(s['intent_rate'])} | {s['mean_score']:.2f} | "
                f"{_fmt_price(s['median_wtp'], cur)} | {s['top_concern']} |"
            )
    lines.append("")
    if segs:
        lines.append(_exhibit({
            "type": "grouped_bars",
            "title": "各细分人群明确意愿率对比（%）" if zh else "Positive Intent Rate by Segment (%)",
            "unit": "%",
            "categories": [s["label"] for s in segs],
            "series": [{"name": "意愿率 (4–5分)" if zh else "Positive intent", "data": [round(s["intent_rate"] * 100, 1) for s in segs]}],
        }))
        lines.append("")

    # ── 3. 什么定价最划算 / 意愿分布 (matches Personal Decision Section 3) ──
    if pcurve:
        lines.append("## 3. 什么定价最划算（价格弹性）" if zh else "## 3. Where pricing clears (Price Elasticity)")
        lines.append("")
        if narr.get("sec3_prose"):
            lines.append(narr["sec3_prose"])
            lines.append("")
        if zh:
            lines.append("| 测试定价 | 愿意购买人数 | 需求转化率 | 每百人预期营收 |")
            lines.append("|---:|---:|---:|---:|")
            for p in pcurve:
                mark = " ★" if opt_p and p["price"] == opt_p["price"] else ""
                lines.append(f"| {_fmt_price(p['price'], cur)}{mark} | {p['buyers']} | {_pct(p['demand_rate'])} | {_fmt_price(p['rev_per_100'], cur)} |")
        else:
            lines.append("| Price Point | Willing Buyers | Demand Rate | Expected Revenue / 100 |")
            lines.append("|---:|---:|---:|---:|")
            for p in pcurve:
                mark = " ★" if opt_p and p["price"] == opt_p["price"] else ""
                lines.append(f"| {_fmt_price(p['price'], cur)}{mark} | {p['buyers']} | {_pct(p['demand_rate'])} | {_fmt_price(p['rev_per_100'], cur)} |")
        lines.append("")
        lines.append(_exhibit({
            "type": "timeseries",
            "title": "价格弹性：不同定价下的需求转化率（%）" if zh else "Price Elasticity: Demand Rate Across Price Points (%)",
            "unit": "%",
            "categories": [_fmt_price(p["price"], cur) for p in pcurve],
            "series": [{"name": "需求转化率" if zh else "Demand %", "data": [round(p["demand_rate"] * 100, 1) for p in pcurve], "lead": True}],
        }))
        lines.append("")
    else:
        lines.append("## 3. 评分分布明细" if zh else "## 3. Likert Score Distribution")
        lines.append("")
        dist = ov["intent_dist"]
        lines.append(_exhibit({
            "type": "grouped_bars",
            "title": "意愿打分人数分布（1–5分）" if zh else "Respondent Count by Intent Score (1–5)",
            "unit": "人" if zh else "",
            "categories": [f"{k}分" if zh else f"Score {k}" for k in range(1, 6)],
            "series": [{"name": "人数" if zh else "Respondents", "data": [dist.get(str(k), 0) for k in range(1, 6)]}],
        }))
        lines.append("")

    # ── 4. 现实里的摩擦与受访者原声 (matches Personal Decision Section 4) ──
    lines.append("## 4. 现实里的摩擦与受访者原声" if zh else "## 4. Real-world friction & respondent quotes")
    lines.append("")
    if narr.get("sec4_prose"):
        lines.append(narr["sec4_prose"])
        lines.append("")
    concerns = results.get("concerns") or []
    appeals = results.get("appeals") or []
    if concerns:
        lines.append("### 最大顾虑排行" if zh else "### Top Objections")
        lines.append("")
        lines.append(_exhibit({
            "type": "grouped_bars",
            "title": "受访者首要顾虑占比（%）" if zh else "Primary Objections Share (%)",
            "unit": "%",
            "categories": [c["label"] for c in concerns[:5]],
            "series": [{"name": "占比" if zh else "Share", "data": [round(c["share"] * 100, 1) for c in concerns[:5]]}],
        }))
        lines.append("")
    if appeals:
        app_str = "、".join(f"**{a['label']}**（{_pct(a['share'])}）" for a in appeals[:4]) if zh else ", ".join(
            f"**{a['label']}** ({_pct(a['share'])})" for a in appeals[:4]
        )
        lines.append(f"- **核心吸引力排序**：{app_str}" if zh else f"- **Top value drivers**: {app_str}")
        lines.append("")
    if results.get("quotes"):
        lines.append("### 典型受访者原声摘录" if zh else "### Representative Verbatim Quotes")
        lines.append("")
        for q in results["quotes"][:6]:
            wtp_s = f" · WTP {_fmt_price(q['wtp'], cur)}" if q.get("wtp") is not None else ""
            lines.append(f"- **`#{q['id']}` {q['name']}（{q['segment']} · {q['intent']}/5分{wtp_s}）**：\"{q['quote']}\"")
        lines.append("")

    # ── 5. 做决定前，先核实什么 (matches Personal Decision Section 5) ──
    lines.append("## 5. 做决定前，先核实什么" if zh else "## 5. Before you decide")
    lines.append("")
    if narr.get("sec5_prose"):
        lines.append(narr["sec5_prose"])
        lines.append("")
    if best_seg:
        lines.append(
            f"- **首发种子人群**：优先瞄准 **{best_seg['label']}**（意愿 {_pct(best_seg['intent_rate'])}），重点放大「{appeals[0]['label'] if appeals else '核心价值'}」。"
            if zh else f"- **Beachhead segment**: Target **{best_seg['label']}** ({_pct(best_seg['intent_rate'])} intent) first."
        )
    if concerns:
        lines.append(
            f"- **转化破冰重点**：排名前两位的顾虑合计占 **{_pct(sum(c['share'] for c in concerns[:2]))}**（{concerns[0]['label']}），建议用试用期/退款保障或实测对比直接打消疑虑。"
            if zh else f"- **Friction removal**: Top 2 objections account for **{_pct(sum(c['share'] for c in concerns[:2]))}** ({concerns[0]['label']}); address them directly on the landing page."
        )
    for lim in spec.get("limitations") or []:
        lines.append(f"- **边界说明**：{lim}" if zh else f"- **Limitation**: {lim}")
    lines.append("")

    # ── Appendix (full 5-block audit trail matching Personal Decision & Experiment depth) ──
    lines.append("## 附录" if zh else "## Appendix")
    lines.append("")

    # A1. Protocol & sampling parameters
    lines.append("### 调研设计与抽样口径" if zh else "### Survey Design & Sampling Protocol")
    lines.append("")
    if zh:
        lines.append(f"- **目标抽样框**：{spec['target_population']}")
        lines.append(
            f"- **样本规模与完成度**：按细分人群配额分层生成 **{ov['n']:,} 名**虚拟受访者，"
            f"分 `{plan.get('n_batches', 1)}` 个独立批次并行作答，其中 **{ov['llm_ok']}/{ov['n']}** 人由独立 AI 画像实时回复。"
        )
        lines.append(
            f"- **指标口径**：明确意愿率定义为 Likert 4–5 分占比；"
            + (f"基准测试定价 `{_fmt_price(spec['base_price'], cur)}`，需求转化率统计 `WTP ≥ 测试价位且意愿 ≥ 3 分` 的受访者占比。" if spec.get("base_price") is not None else "本次调研不涉及具体定价弹性。")
        )
        lines.append(f"- **随机种子**：`{plan.get('seed')}`（用于样本画像分配与顺序打乱，保证可复现）")
        lines.append("- **隐私与合规**：全部虚拟受访者姓名与背景均为程序合成，不涉及任何真实个人隐私数据。")
    else:
        lines.append(f"- **Sampling frame**: {spec['target_population']}")
        lines.append(f"- **Completion**: **{ov['llm_ok']}/{ov['n']}** live AI persona responses across `{plan.get('n_batches', 1)}` batches.")
        lines.append(f"- **Seed**: `{plan.get('seed')}`")
        lines.append("- **Synthetic only**: All respondent names and profiles are synthetic.")
    lines.append("")

    # A2. Segment quotas
    lines.append("### 人群配额与画像设定" if zh else "### Segment Quotas & Persona Definitions")
    lines.append("")
    lines.append("| 细分人群 | 配额占比 | 年龄段 | 收入特征 | 价格敏感度 | 行为画像 |" if zh else "| Segment | Quota | Age | Income | Price Sens. | Profile |")
    lines.append("|---|---:|---|---|---:|---|")
    for s in spec["segments"]:
        lines.append(f"| {s['label']} | {_pct(s['share'])} | {s['age_band']} | {s['income_band']} | {s['price_sensitivity']:.2f} | {s['trait']} |")
    lines.append("")

    # A3. Full Likert 1-5 & objections/appeals frequency table
    lines.append("### 完整意愿评分分布与顾虑/卖点频次" if zh else "### Complete Likert Distribution & Objection Frequencies")
    lines.append("")
    dist = ov.get("intent_dist") or {}
    lines.append("| 意愿评分 | 受访人数 | 占比 |" if zh else "| Intent Score | Count | Share |")
    lines.append("|---|---:|---:|")
    score_labels_zh = {"1": "1分（绝不考虑）", "2": "2分（不太可能）", "3": "3分（中立观望）", "4": "4分（比较愿意）", "5": "5分（非常愿意）"}
    for k in ("5", "4", "3", "2", "1"):
        cnt = int(dist.get(k, 0))
        lbl = score_labels_zh[k] if zh else f"Score {k}"
        lines.append(f"| {lbl} | {cnt} | {_pct(cnt / max(1, ov['n']))} |")
    lines.append("")
    if concerns:
        lines.append("| 核心顾虑 | 提及人数 | 占比 |" if zh else "| Primary Objection | Count | Share |")
        lines.append("|---|---:|---:|")
        for c in concerns:
            lines.append(f"| {c['label']} | {c['count']} | {_pct(c['share'])} |")
        lines.append("")

    # A4. Sample synthetic respondent persona cards
    resps = plan.get("respondents") or []
    if resps:
        step = max(1, len(resps) // 6)
        samples = resps[::step][:6]
        lines.append("### 虚拟受访者画像卡片抽样" if zh else "### Sample Synthetic Respondent Cards")
        lines.append("")
        for r in samples:
            lines.append(f"- `#{r['id']}` {r['card_line']}（价格敏感度 `{r['price_sensitivity']}`）" if zh else f"- `#{r['id']}` {r['card_line']} (price_sensitivity=`{r['price_sensitivity']}`)")
        lines.append("")

    # A5. Sample respondent logs
    logs = results.get("sample_logs") or []
    if logs:
        lines.append(f"### 虚拟受访者作答日志抽样（前 {min(15, len(logs))} / {ov['n']} 人）" if zh else f"### Sample Respondent Logs (First {min(15, len(logs))} / {ov['n']})")
        lines.append("")
        lines.append("| 编号 | 姓名 | 人群细分 | 意愿分 | WTP | 首要顾虑 | 原声反馈 |" if zh else "| ID | Name | Segment | Intent | WTP | Concern | Quote |")
        lines.append("|---:|---|---|---:|---:|---|---|")
        for m in logs[:15]:
            q_txt = (m.get("quote") or "—").replace("|", "/")
            c_txt = (m.get("concern") or "—").replace("|", "/")
            lines.append(f"| #{m['id']} | {m['name']} | {m['segment_label']} | {m['intent']}/5 | {_fmt_price(m.get('wtp'), cur)} | {c_txt} | {q_txt} |")
        lines.append("")

    md = "\n".join(lines).strip() + "\n"
    return {
        "title": title,
        "summary": spec["summary"],
        "markdown": md,
        "narrative_audit": {"template": "survey", "llm_ok": ov["llm_ok"], "total_respondents": ov["n"]},
    }
