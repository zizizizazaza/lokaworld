"""Pure-Python Multi-Agent Simulation Engine for Loka World 2.0 (sim_kind='v2').

Zero OASIS dependency, zero external numeric pip dependencies.
Implements the 3 core simulation stages preceding verdict synthesis:
  1. build_v2_world          -> 00_world.json (world_spec)
  2. run_v2_quant_stage      -> 04b_econ_quant.json (IO / CGE / MC + 5-level grid)
  3. run_v2_agent_simulation -> 03d_profiles.json, 04e_actions.jsonl, 04c_v2_trajectory.json
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..utils.logger import get_logger
from . import econ_models
from .horizon_utils import parse_horizon

logger = get_logger("mirofish.v2_engine")

LlmFn = Callable[[str, str], str]
EmitCb = Callable[[str, Dict[str, Any]], None]
CancelCheck = Callable[[], None]


# ---------------------------------------------------------------------------
# LLM & JSON Parsing Utilities
# ---------------------------------------------------------------------------

def make_default_llm_fn(
    *,
    temperature: float = 0.35,
    max_tokens: int = 2400,
) -> Optional[LlmFn]:
    """Return a (system, user) -> str callable backed by llm_adapter or LLMClient.
    Returns None if no LLM API key is configured."""
    try:
        from ..config import Config
        if not (getattr(Config, "LLM_API_KEY", None) or "").strip():
            return None
    except Exception:
        return None

    def _call(system: str, user: str) -> str:
        try:
            from .llm_adapter import complete as adapter_complete
            return adapter_complete(
                system, user, temperature=temperature, max_tokens=max_tokens
            )
        except Exception as e_adapter:
            logger.debug(f"v2_engine llm_adapter fallback to LLMClient: {e_adapter}")
            from ..utils.llm_client import LLMClient
            client = LLMClient()
            return client.chat(
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=temperature,
                max_tokens=max_tokens,
            )

    return _call


def _extract_json_payload(raw: str) -> Optional[Any]:
    """Cleanly extract a JSON object or array from raw LLM text."""
    if not raw or not isinstance(raw, str):
        return None
    text = re.sub(r"<think>[\s\S]*?</think>", "", raw).strip()
    text = re.sub(r"^```(?:json)?\s*\n?", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\n?```\s*$", "", text).strip()
    try:
        return json.loads(text)
    except Exception:
        pass

    # Search for outermost {...} or [...]
    for open_ch, close_ch in (("{", "}"), ("[", "]")):
        start = text.find(open_ch)
        end = text.rfind(close_ch)
        if start != -1 and end > start:
            candidate = text[start : end + 1]
            try:
                return json.loads(candidate)
            except Exception:
                continue

    # Last resort: salvage truncated JSON via llm_client helper if available
    try:
        from ..utils.llm_client import _salvage_truncated_json
        start = text.find("{")
        if start != -1:
            return _salvage_truncated_json(text[start:])
    except Exception:
        pass
    return None


def _stable_seed(question: str) -> int:
    h = hashlib.sha256((question or "loka-v2").encode("utf-8")).hexdigest()
    return int(h[:8], 16) % 100_000 + 1


def _compute_due_date(time_horizon: str) -> str:
    """Derive a concrete ISO settlement / verification date from time_horizon."""
    info = parse_horizon(time_horizon or "12w", default="12w")
    days = max(7, int(round(float(info.get("weeks", 12.0)) * 7.0)))
    target = datetime.utcnow() + timedelta(days=days)
    return target.strftime("%Y-%m-%d")


def _detect_category(question: str, scope: str, slots: Optional[Dict[str, Any]] = None) -> str:
    blob = " ".join([
        question or "",
        scope or "",
        json.dumps(slots or {}, ensure_ascii=False),
    ]).lower()
    if any(k in blob for k in ("polymarket", "赔率", "盘口", "prediction market", "election", "选情")):
        return "polymarket"
    if any(k in blob for k in ("btc", "bitcoin", "stock", "s&p", "nasdaq", "定投", "投资", "仓位", "股票", "比特币", "债", "降息", "fed")):
        return "invest"
    if any(k in blob for k in ("kol", "付费墙", "创作者", "小红书", "youtube", "newsletter", "substack", "粉丝", "短视频", "博主")):
        return "kol"
    if any(k in blob for k in ("现金流", "副业", "cashflow", "runway", "saas", "毛利", "定价", "客单", "营收", "净利")):
        return "cashflow"
    if scope == "org":
        return "org"
    if scope == "personal":
        return "personal"
    return "world"


def _extract_plans_from_slots(
    question: str,
    scope: str,
    slots: Optional[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Extract candidate plans from slots (org Plan A/B/C/D or multi-option personal)."""
    s = slots if isinstance(slots, dict) else {}
    labels: List[str] = []

    for key in ("planA", "plan_a", "optionA", "option_a"):
        val = str(s.get(key) or "").strip()
        if val:
            labels.append(val)
            break
    for key in ("planB", "plan_b", "optionB", "option_b"):
        val = str(s.get(key) or "").strip()
        if val:
            labels.append(val)
            break

    extra = s.get("extraPlans") or s.get("extra_plans") or s.get("plans") or []
    if isinstance(extra, list):
        for item in extra:
            if isinstance(item, dict):
                v = str(item.get("label") or item.get("value") or item.get("name") or "").strip()
            else:
                v = str(item or "").strip()
            if v and v not in labels:
                labels.append(v)

    # Also detect "A vs B" / "方案A...方案B" in question for org/personal
    if len(labels) < 2 and scope in ("org", "personal"):
        m_vs = re.split(r"\s+(?:vs\.?|VS\.?|还是|对比)\s+", question or "")
        if len(m_vs) >= 2:
            for part in m_vs[:4]:
                clean = part.strip(" ？?，,。.")[-40:]
                if clean and clean not in labels:
                    labels.append(clean)

    if scope == "org" and len(labels) < 2:
        labels = ["方案 A（保守稳健路径）", "方案 B（激进扩张路径）"]

    if len(labels) < 2:
        return []

    plans: List[Dict[str, Any]] = []
    for idx, lbl in enumerate(labels[:4]):
        plans.append({
            "id": f"plan_{chr(97 + idx)}",
            "label": lbl[:60],
            "base_return": round(115.0 - idx * 9.0, 1),
            "cost": round(38.0 + idx * 6.0, 1),
            "risk": round(0.24 + idx * 0.07, 2),
            "conversion": round(0.64 - idx * 0.05, 2),
        })
    return plans


# ---------------------------------------------------------------------------
# Stage 1: Build V2 World Specification
# ---------------------------------------------------------------------------

_WORLD_SYS = (
    "You are Loka World 2.0's economic & social systems architect. "
    "Given a user scenario question, optional structured slots, and optional source documents, "
    "output a SINGLE valid JSON object specifying the causal world model.\n"
    "Rules:\n"
    "- Be concrete, domain-authentic, and avoid generic boilerplate.\n"
    "- Provide 3-4 core institutions (`insts`) and 3-4 affected cohorts (`cohorts`).\n"
    "- Provide realistic numeric parameters for quantitative IO/CGE/Monte Carlo modeling.\n"
    "- If the scenario compares plans/options (e.g. scope='org' or Plan A vs Plan B), "
    "populate `plans` with realistic base_return, cost, risk (0.05..0.85), conversion (0.05..0.95).\n"
    "- Keep bilingual metric labels (`primary_metric_zh`, `primary_metric_en`).\n"
    "- Output STRICT JSON only, no markdown fences, no commentary."
)


def _deterministic_world_fallback(
    question: str,
    scope: str,
    slots: Optional[Dict[str, Any]],
    seed_label: str,
    doc_text: Optional[str],
    topic_analysis: Optional[Dict[str, Any]],
    time_horizon: str,
) -> Dict[str, Any]:
    """Rich domain-grounded fallback world specification if LLM is unavailable."""
    s = slots if isinstance(slots, dict) else {}
    cat = _detect_category(question, scope, s)
    due = _compute_due_date(time_horizon)
    plans = _extract_plans_from_slots(question, scope, s)

    target_hint = str(s.get("target") or s.get("audience") or "").strip()
    event_hint = str(s.get("event") or s.get("change") or question or "").strip()[:80]
    metric_hint = str(s.get("metric") or "").strip()

    # Use topic_analysis structure if user confirmed institutions upstream
    ta_struct = (topic_analysis or {}).get("structure") if isinstance(topic_analysis, dict) else None
    insts: List[Dict[str, Any]] = []
    if isinstance(ta_struct, list) and ta_struct:
        for idx, item in enumerate(ta_struct[:4]):
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or f"核心机构 {idx + 1}")[:40]
            mandate = str(item.get("mandate") or "制定规则与资源分配")[:80]
            insts.append({
                "name": name,
                "name_en": name,
                "w": f"{38 - idx * 7}% 权重",
                "w_en": f"{38 - idx * 7}% weight",
                "d": mandate,
                "d_en": mandate,
                "p": [["杠杆", "定价/配额"], ["立场", "博弈应对" if idx % 2 else "主动推进"], ["约束", "合规与现金流"]],
                "p_en": [["Lever", "Pricing/Quota"], ["Stance", "Reactive" if idx % 2 else "Proactive"], ["Constraint", "Compliance & Cashflow"]],
                "weight": round(0.32 - idx * 0.05, 2),
                "exposure": 0.55 if idx == 0 else -0.32,
                "elasticity": round(0.85 + idx * 0.12, 2),
                "adaptation_speed": round(0.58 - idx * 0.08, 2),
            })

    if len(insts) < 3:
        if scope == "org" or plans:
            insts = [
                {
                    "name": "增长与商业化团队", "name_en": "Growth & Monetization Team",
                    "w": "核心执行", "w_en": "Core execution",
                    "d": "主导方案落地节奏、获客漏斗与定价实验", "d_en": "Drives rollout cadence, acquisition funnel, and pricing tests",
                    "p": [["目标", "ROI / 转化率"], ["工具", "定价与渠道"], ["立场", "追求效率"]],
                    "p_en": [["Goal", "ROI / Conversion"], ["Lever", "Pricing & Channels"], ["Stance", "Efficiency-first"]],
                    "weight": 0.34, "exposure": 0.62, "elasticity": 0.95, "adaptation_speed": 0.72,
                },
                {
                    "name": "竞品与替代供给方", "name_en": "Incumbent Competitors",
                    "w": "价格反制", "w_en": "Price retaliation",
                    "d": "在 2–4 周内跟进补贴或推出免费替代功能", "d_en": "Matches discounts or launches free substitutes within 2-4 weeks",
                    "p": [["响应", "2–4 周"], ["工具", "捆绑补贴"], ["立场", "防守份额"]],
                    "p_en": [["Lag", "2-4 weeks"], ["Lever", "Bundled rebates"], ["Stance", "Defend share"]],
                    "weight": 0.30, "exposure": -0.45, "elasticity": 1.15, "adaptation_speed": 0.65,
                },
                {
                    "name": "渠道与生态平台", "name_en": "Distribution Platforms",
                    "w": "流量分配", "w_en": "Traffic allocation",
                    "d": "按点击转化与留存信号动态调整曝光权重", "d_en": "Dynamically reweights reach based on conversion and retention",
                    "p": [["抽佣", "15–30%"], ["规则", "留存加权"], ["立场", "中性套利"]],
                    "p_en": [["Take rate", "15-30%"], ["Rule", "Retention weighted"], ["Stance", "Neutral"]],
                    "weight": 0.24, "exposure": 0.35, "elasticity": 0.80, "adaptation_speed": 0.50,
                },
            ]
        elif scope == "personal":
            insts = [
                {
                    "name": "招聘与甲方预算方", "name_en": "Hiring & Client Budget Holders",
                    "w": "需求闸门", "w_en": "Demand gatekeeper",
                    "d": "按确定性交付与成本回报筛选候选方案", "d_en": "Filters options by delivery certainty and payback period",
                    "p": [["周期", "4–8 周"], ["偏好", "可验证案例"], ["立场", "规避风险"]],
                    "p_en": [["Cycle", "4-8 weeks"], ["Bias", "Verified proof"], ["Stance", "Risk-averse"]],
                    "weight": 0.35, "exposure": 0.45, "elasticity": 0.90, "adaptation_speed": 0.55,
                },
                {
                    "name": "行业平台与算法分发", "name_en": "Platform & Algorithm Distribution",
                    "w": "获客杠杆", "w_en": "Distribution lever",
                    "d": "放大头部转化内容，同时抬高冷启动边际获客成本", "d_en": "Amplifies top converters while raising cold-start CAC",
                    "p": [["波动", "高"], ["门槛", "冷启动 60 天"], ["立场", "马太效应"]],
                    "p_en": [["Volatility", "High"], ["Barrier", "60d cold start"], ["Stance", "Winner-take-most"]],
                    "weight": 0.30, "exposure": -0.35, "elasticity": 1.20, "adaptation_speed": 0.68,
                },
                {
                    "name": "宏观利率与行业周期", "name_en": "Macro & Sector Cycle",
                    "w": "外部约束", "w_en": "Macro constraint",
                    "d": "决定现金流折现与试错窗口的安全边际", "d_en": "Sets cashflow runway safety margin and trial window",
                    "p": [["现金垫", "6–12 月"], ["风险", "尾部回撤"], ["立场", "硬约束"]],
                    "p_en": [["Runway", "6-12 mos"], ["Risk", "Tail drawdown"], ["Stance", "Hard constraint"]],
                    "weight": 0.25, "exposure": -0.50, "elasticity": 0.85, "adaptation_speed": 0.42,
                },
            ]
        else:
            insts = [
                {
                    "name": "头部技术与资本推动方", "name_en": "Lead Tech & Capital Operators",
                    "w": "核心供给", "w_en": "Primary supply",
                    "d": "以规模化降本抢占市场份额，引发结构性替代", "d_en": "Scales cost reductions rapidly, triggering structural substitution",
                    "p": [["策略", "激进渗透"], ["杠杆", "边际成本"], ["立场", "坚定扩张"]],
                    "p_en": [["Strategy", "Aggressive"], ["Lever", "Marginal cost"], ["Stance", "Expansionist"]],
                    "weight": 0.34, "exposure": 0.62, "elasticity": 0.78, "adaptation_speed": 0.62,
                },
                {
                    "name": "监管与政策制定机构", "name_en": "Regulatory Authorities",
                    "w": "关键阈值", "w_en": "Policy threshold",
                    "d": "在市场失衡与社会反馈突破红线后介入设定缓冲机制", "d_en": "Intervenes with guardrails once displacement crosses redlines",
                    "p": [["工具", "配额/过渡税"], ["滞后", "2–3 轮"], ["立场", "审慎平衡"]],
                    "p_en": [["Tool", "Quota/Levy"], ["Lag", "2-3 rounds"], ["Stance", "Prudent"]],
                    "weight": 0.28, "exposure": -0.25, "elasticity": 0.65, "adaptation_speed": 0.35,
                },
                {
                    "name": "下游平台与中介网络", "name_en": "Downstream Platforms & Intermediaries",
                    "w": "溢出承接", "w_en": "Spillover absorber",
                    "d": "承接跨行业供给涌入并自动重新定价，放大二阶传导", "d_en": "Absorbs cross-sector supply inflows and reprices dynamically",
                    "p": [["弹性", "极高"], ["机制", "动态调价"], ["立场", "顺势压价"]],
                    "p_en": [["Elasticity", "Very high"], ["Mechanism", "Dynamic pricing"], ["Stance", "Opportunistic"]],
                    "weight": 0.28, "exposure": 0.40, "elasticity": 1.18, "adaptation_speed": 0.74,
                },
            ]

    primary_target = target_hint or ("核心受冲击群体" if scope == "world" else ("核心决策用户群" if scope == "org" else "个人决策主体"))
    cohorts: List[Dict[str, Any]] = [
        {
            "name": primary_target[:28], "name_en": primary_target[:28] if primary_target.isascii() else "Primary Affected Cohort",
            "w": "38%", "w_en": "38%",
            "d": "直面第一轮冲击，现金流与议价权承压最直接", "d_en": "Faces direct first-order shock with immediate cashflow pressure",
            "p": [["现金垫", "2.2 月"], ["切换成本", "中低"], ["敏感度", "极高"]],
            "p_en": [["Runway", "2.2 mos"], ["Switch cost", "Low-Med"], ["Sensitivity", "Very High"]],
            "weight": 0.38, "exposure": -0.92, "elasticity": 1.28, "switching_friction": 0.26,
        },
        {
            "name": "相邻溢出承接群体", "name_en": "Adjacent Spillover Pool",
            "w": "34%", "w_en": "34%",
            "d": "原本不在冲击中心，但承接跨界涌入供给导致单价被砸穿", "d_en": "Indirectly hit as displaced supply floods into their pool",
            "p": [["供给变动", "+34%"], ["议价权", "快速下滑"], ["敏感度", "极高"]],
            "p_en": [["Supply shift", "+34%"], ["Pricing power", "Eroding"], ["Sensitivity", "Very High"]],
            "weight": 0.34, "exposure": -0.84, "elasticity": 1.42, "switching_friction": 0.22,
        },
        {
            "name": "头部适应与受益群体", "name_en": "Adaptive Beneficiaries",
            "w": "28%", "w_en": "28%",
            "d": "利用新工具或低价红利压缩成本、扩大净收益", "d_en": "Captures cost arbitrage and efficiency gains from the shift",
            "p": [["转化率", "高"], ["切换成本", "低"], ["敏感度", "中等"]],
            "p_en": [["Adoption", "High"], ["Switch cost", "Low"], ["Sensitivity", "Moderate"]],
            "weight": 0.28, "exposure": 0.54, "elasticity": 0.88, "switching_friction": 0.45,
        },
    ]

    shock_mag = 0.24 if (plans or scope == "org") else -0.26
    pm_zh = metric_hint or ("最优方案胜率" if plans else "核心群体净收益变化")
    pm_en = metric_hint if (metric_hint and metric_hint.isascii()) else ("Winning Plan Probability" if plans else "Primary Cohort Net Income Shift")

    return {
        "question": question,
        "scope": scope or "world",
        "category": cat,
        "seed_label": seed_label or (f"已上传参考材料（{len(doc_text)} 字符）" if doc_text else "多智能体结构化基准锚点"),
        "seed_label_en": seed_label if (seed_label and seed_label.isascii()) else (f"Grounded in uploaded context ({len(doc_text)} chars)" if doc_text else "Multi-agent structural baseline anchor"),
        "due_date": due,
        "time_horizon": time_horizon or "12w",
        "shock_magnitude": shock_mag,
        "shock_unit": "%",
        "primary_metric_zh": pm_zh,
        "primary_metric_en": pm_en,
        "primary_metric_label": pm_zh,
        "summary_zh": f"围绕「{event_hint}」构建 {len(insts)} 个核心机构与 {len(cohorts)} 类关键群体的二阶传导模型。",
        "summary_en": f"Causal spillover model linking {len(insts)} core institutions and {len(cohorts)} stakeholder cohorts over {time_horizon or '12w'}.",
        "insts": insts,
        "cohorts": cohorts,
        "plans": plans,
        "has_doc_grounding": bool(doc_text and doc_text.strip()),
    }


def _smart_clip(text: Any, max_len: int) -> str:
    """Trim text cleanly without cutting an ASCII word in half."""
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    if max_len <= 0 or len(s) <= max_len:
        return s
    cut = s[:max_len]
    # If cutting inside an ASCII word, backtrack to last whitespace/punctuation boundary
    if len(s) > max_len and s[max_len - 1].isascii() and s[max_len - 1].isalnum() and s[max_len].isascii() and s[max_len].isalnum():
        sp = cut.rfind(" ")
        if sp >= int(max_len * 0.55):
            cut = cut[:sp]
    return cut.rstrip(" ,;:-/")


def _normalize_world_spec(
    raw: Dict[str, Any],
    fallback: Dict[str, Any],
    question: str,
    scope: str,
    time_horizon: str,
    custom_cohorts: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Merge LLM output onto fallback defaults with strict type & bounds validation."""
    out = dict(fallback)
    if not isinstance(raw, dict):
        raw = {}

    if raw.get("category") in ("personal", "org", "world", "polymarket", "invest", "cashflow", "kol"):
        out["category"] = raw["category"]

    for key in ("primary_metric_zh", "primary_metric_en", "summary_zh", "summary_en", "seed_label", "seed_label_en"):
        val = str(raw.get(key) or "").strip()
        if val:
            out[key] = val[:160]
    out["primary_metric_label"] = out["primary_metric_zh"]

    try:
        sm = float(raw.get("shock_magnitude"))
        if not math.isnan(sm) and not math.isinf(sm):
            if abs(sm) > 1.5 and str(raw.get("shock_unit") or "%") == "%":
                sm = sm / 100.0
            out["shock_magnitude"] = max(-0.80, min(0.80, sm))
    except (TypeError, ValueError):
        pass

    su = str(raw.get("shock_unit") or "").strip()
    if su in ("%", "$", "x", "×", "pt"):
        out["shock_unit"] = su

    # Always honor horizon-derived due_date unless LLM gave a valid future YYYY-MM-DD
    raw_due = str(raw.get("due_date") or "").strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", raw_due):
        out["due_date"] = raw_due
    else:
        out["due_date"] = _compute_due_date(time_horizon)

    def _clean_pairs(pairs: Any, default_pairs: List[List[str]]) -> List[List[str]]:
        if not isinstance(pairs, list):
            return default_pairs
        cleaned: List[List[str]] = []
        for item in pairs[:3]:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                k = _smart_clip(item[0], 36)
                v = _smart_clip(item[1], 48)
                if k and v:
                    cleaned.append([k, v])
        return cleaned if len(cleaned) >= 2 else default_pairs

    raw_insts = raw.get("insts")
    if isinstance(raw_insts, list) and len(raw_insts) >= 2:
        norm_insts: List[Dict[str, Any]] = []
        for idx, ins in enumerate(raw_insts[:4]):
            if not isinstance(ins, dict):
                continue
            name = _smart_clip(ins.get("name"), 56)
            if not name:
                continue
            name_en = _smart_clip(ins.get("name_en") or name, 64)
            w_zh = _smart_clip(ins.get("w") or f"{35 - idx * 6}% 权重", 28)
            w_en = _smart_clip(ins.get("w_en") or w_zh, 32)
            d_zh = _smart_clip(ins.get("d"), 180)
            d_en = _smart_clip(ins.get("d_en") or d_zh, 220)
            p_zh = _clean_pairs(ins.get("p"), [["杠杆", "定价/政策"], ["立场", "主动应对"]])
            p_en = _clean_pairs(ins.get("p_en"), p_zh)
            try:
                exp = max(-1.4, min(1.4, float(ins.get("exposure", 0.5 if idx == 0 else -0.3))))
            except (TypeError, ValueError):
                exp = 0.5 if idx == 0 else -0.3
            try:
                elas = max(0.3, min(2.2, float(ins.get("elasticity", 0.9))))
            except (TypeError, ValueError):
                elas = 0.9
            norm_insts.append({
                "name": name, "name_en": name_en,
                "w": w_zh, "w_en": w_en,
                "d": d_zh or "核心机构参与方", "d_en": d_en or "Core institutional actor",
                "p": p_zh, "p_en": p_en,
                "weight": round(max(0.12, min(0.50, float(ins.get("weight") or (0.34 - idx * 0.05)))), 2),
                "exposure": round(exp, 3),
                "elasticity": round(elas, 3),
                "adaptation_speed": round(max(0.15, min(0.90, float(ins.get("adaptation_speed") or 0.55))), 3),
            })
        if len(norm_insts) >= 2:
            out["insts"] = norm_insts

    raw_cohorts = raw.get("cohorts")
    if isinstance(raw_cohorts, list) and len(raw_cohorts) >= 2:
        norm_cohorts: List[Dict[str, Any]] = []
        for idx, c in enumerate(raw_cohorts[:4]):
            if not isinstance(c, dict):
                continue
            name = _smart_clip(c.get("name"), 56)
            if not name:
                continue
            name_en = _smart_clip(c.get("name_en") or name, 64)
            try:
                wt = max(0.10, min(0.65, float(c.get("weight", 0.33))))
            except (TypeError, ValueError):
                wt = 0.33
            w_zh = _smart_clip(c.get("w") or f"{int(round(wt * 100))}%", 24)
            w_en = _smart_clip(c.get("w_en") or w_zh, 28)
            d_zh = _smart_clip(c.get("d"), 180)
            d_en = _smart_clip(c.get("d_en") or d_zh, 220)
            p_zh = _clean_pairs(c.get("p"), [["缓冲垫", "2–3 月"], ["敏感度", "高"]])
            p_en = _clean_pairs(c.get("p_en"), p_zh)
            try:
                exp = max(-1.4, min(1.4, float(c.get("exposure", -0.85 if idx < 2 else 0.45))))
            except (TypeError, ValueError):
                exp = -0.85 if idx < 2 else 0.45
            try:
                fric = max(0.08, min(0.90, float(c.get("switching_friction", 0.32))))
            except (TypeError, ValueError):
                fric = 0.32
            try:
                elas = max(0.35, min(2.2, float(c.get("elasticity", 1.15))))
            except (TypeError, ValueError):
                elas = 1.15
            norm_cohorts.append({
                "name": name, "name_en": name_en,
                "w": w_zh, "w_en": w_en,
                "d": d_zh or "关键受影响群体", "d_en": d_en or "Key affected cohort",
                "p": p_zh, "p_en": p_en,
                "weight": round(wt, 3),
                "exposure": round(exp, 3),
                "elasticity": round(elas, 3),
                "switching_friction": round(fric, 3),
            })
        if len(norm_cohorts) >= 2:
            out["cohorts"] = norm_cohorts

    # Guarantee every user-added custom cohort is tracked in `out["cohorts"]`
    clean_custom = [str(x).strip()[:40] for x in (custom_cohorts or []) if str(x or "").strip()]
    if clean_custom:
        cohorts_list = list(out.get("cohorts") or [])
        existing_lower = {str(c.get("name") or "").strip().lower() for c in cohorts_list}
        for cname in clean_custom[:3]:
            if cname.lower() in existing_lower:
                continue
            new_coh = {
                "name": cname,
                "name_en": cname,
                "w": "20%",
                "w_en": "20%",
                "d": "用户指定独立追踪的受影响观察群体",
                "d_en": "User-specified custom cohort tracked independently",
                "p": [["来源", "用户追加"], ["敏感度", "高"]],
                "p_en": [["Source", "Custom"], ["Sensitivity", "High"]],
                "weight": 0.22,
                "exposure": -0.65,
                "elasticity": 1.15,
                "switching_friction": 0.35,
                "is_custom": True,
            }
            if len(cohorts_list) >= 4:
                # Replace the last non-custom cohort so custom cohorts never get dropped
                replaced = False
                for ridx in range(len(cohorts_list) - 1, -1, -1):
                    if not cohorts_list[ridx].get("is_custom"):
                        cohorts_list[ridx] = new_coh
                        replaced = True
                        break
                if not replaced:
                    cohorts_list.append(new_coh)
            else:
                cohorts_list.append(new_coh)
            existing_lower.add(cname.lower())
        out["cohorts"] = cohorts_list

    # Normalize cohort weights so they always sum cleanly to 1.0 (100%)
    cohs = out.get("cohorts") or []
    if cohs:
        total_w = sum(max(0.05, float(c.get("weight") or 0.25)) for c in cohs) or 1.0
        running = 0
        for idx, c in enumerate(cohs):
            norm_w = max(0.05, float(c.get("weight") or 0.25)) / total_w
            if idx == len(cohs) - 1:
                pct_int = max(5, 100 - running)
            else:
                pct_int = max(5, int(round(norm_w * 100)))
                running += pct_int
            c["weight"] = round(pct_int / 100.0, 3)
            c["w"] = f"{pct_int}%"
            c["w_en"] = f"{pct_int}%"

    raw_plans = raw.get("plans")
    if isinstance(raw_plans, list) and len(raw_plans) >= 2:
        norm_plans: List[Dict[str, Any]] = []
        for idx, pl in enumerate(raw_plans[:6]):
            if not isinstance(pl, dict):
                continue
            lbl = str(pl.get("label") or pl.get("name") or f"Plan {chr(65 + idx)}").strip()[:60]
            norm_plans.append({
                "id": f"plan_{chr(97 + idx)}",
                "label": lbl,
                "base_return": round(float(pl.get("base_return") or (110.0 - idx * 10.0)), 2),
                "cost": round(max(0.0, float(pl.get("cost") or (35.0 + idx * 5.0))), 2),
                "risk": round(max(0.05, min(0.88, float(pl.get("risk") or (0.25 + idx * 0.06)))), 3),
                "conversion": round(max(0.05, min(0.96, float(pl.get("conversion") or (0.62 - idx * 0.04)))), 3),
            })
        if len(norm_plans) >= 2:
            out["plans"] = norm_plans

    # Build backward-compatible `nodes` list for 00_world.json consumers
    nodes: List[Dict[str, Any]] = []
    for idx, ins in enumerate(out["insts"]):
        nodes.append({
            "id": f"inst_{idx + 1}",
            "name": ins["name"],
            "kind": "institution",
            "category": out["category"],
            "role": ins["d"],
            "authority": max(2, 5 - idx),
            "influence": max(3, 5 - idx),
            "seats": [ins["w"]],
        })
    for idx, coh in enumerate(out["cohorts"]):
        nodes.append({
            "id": f"cohort_{idx + 1}",
            "name": coh["name"],
            "kind": "group",
            "category": out["category"],
            "role": coh["d"],
            "authority": 2,
            "influence": 4 - min(idx, 2),
            "seats": [coh["w"]],
        })
    out["nodes"] = nodes
    out["summary"] = out["summary_zh"]
    out["domains"] = [out["category"], scope or "world"]
    out["question"] = question
    out["scope"] = scope or "world"
    return out


def build_v2_world(
    question: str,
    scope: str = "world",
    slots: Optional[Dict[str, Any]] = None,
    seed_label: str = "",
    doc_text: Optional[str] = None,
    topic_analysis: Optional[Dict[str, Any]] = None,
    economic_models: Optional[List[str]] = None,
    agent_count: int = 100,
    max_rounds: int = 6,
    time_horizon: str = "12w",
    llm_fn: Optional[LlmFn] = None,
) -> Dict[str, Any]:
    """Stage 1: Build the structured V2 world specification via 1 structured LLM call
    with rich deterministic fallback."""
    fallback = _deterministic_world_fallback(
        question=question,
        scope=scope or "world",
        slots=slots,
        seed_label=seed_label or "",
        doc_text=doc_text,
        topic_analysis=topic_analysis,
        time_horizon=time_horizon or "12w",
    )

    custom_cohorts_req: List[str] = []
    if isinstance(topic_analysis, dict):
        raw_cc = topic_analysis.get("custom_cohorts")
        if isinstance(raw_cc, list):
            custom_cohorts_req = [str(x).strip()[:40] for x in raw_cc if str(x or "").strip()]

    caller = llm_fn if llm_fn is not None else make_default_llm_fn(temperature=0.3, max_tokens=2200)
    if caller is None:
        return _normalize_world_spec({}, fallback, question, scope, time_horizon, custom_cohorts=custom_cohorts_req)

    doc_excerpt = (doc_text or "").strip()[:5000]
    slots_json = json.dumps(slots or {}, ensure_ascii=False)[:1200]
    plans_hint = json.dumps(fallback.get("plans") or [], ensure_ascii=False)
    due_date = _compute_due_date(time_horizon or "12w")

    user_prompt = (
        f"Scenario Question: {question}\n"
        f"Scope: {scope or 'world'} (personal | org | world)\n"
        f"Time Horizon: {time_horizon or '12w'} (derived due_date: {due_date})\n"
        f"Requested Economic Models: {economic_models or ['io', 'cge']}\n"
        f"Agent Count: {agent_count}, Rounds: {max_rounds}\n"
        f"Seed Anchor Label: {seed_label or '(derive from question/context)'}\n"
        f"Structured Slots: {slots_json}\n"
        f"Initial Plan Candidates (if any): {plans_hint}\n"
    )
    if custom_cohorts_req:
        user_prompt += (
            f"MANDATORY User-Added Cohorts (MUST appear verbatim in cohorts[]): "
            f"{json.dumps(custom_cohorts_req, ensure_ascii=False)}\n"
        )
    if doc_excerpt:
        user_prompt += f"\n--- Grounding Context (Uploaded Docs / Extracted URL / Project Notes) ---\n{doc_excerpt}\n---\n"

    user_prompt += (
        "\nReturn STRICT JSON with this exact schema:\n"
        "{\n"
        '  "category": "personal|org|world|polymarket|invest|cashflow|kol",\n'
        '  "seed_label": "<short Chinese reality anchor>",\n'
        '  "seed_label_en": "<short English reality anchor>",\n'
        '  "due_date": "' + due_date + '",\n'
        '  "shock_magnitude": -0.28,\n'
        '  "shock_unit": "%",\n'
        '  "primary_metric_zh": "<Chinese primary KPI label>",\n'
        '  "primary_metric_en": "<English primary KPI label>",\n'
        '  "summary_zh": "<1 sentence Chinese world summary>",\n'
        '  "summary_en": "<1 sentence English world summary>",\n'
        '  "insts": [\n'
        '    {"name":"<zh>","name_en":"<en>","w":"<zh weight/role>","w_en":"<en>",'
        '"d":"<zh 1-line behavior>","d_en":"<en>",'
        '"p":[["<zh k>","<zh v>"],["<zh k>","<zh v>"],["<zh k>","<zh v>"]],'
        '"p_en":[["<en k>","<en v>"],["<en k>","<en v>"],["<en k>","<en v>"]],'
        '"weight":0.32,"exposure":0.55,"elasticity":0.85,"adaptation_speed":0.60}\n'
        "  ],\n"
        '  "cohorts": [\n'
        '    {"name":"<zh>","name_en":"<en>","w":"38%","w_en":"38%",'
        '"d":"<zh 1-line impact>","d_en":"<en>",'
        '"p":[["<zh k>","<zh v>"],["<zh k>","<zh v>"],["<zh k>","<zh v>"]],'
        '"p_en":[["<en k>","<en v>"],["<en k>","<en v>"],["<en k>","<en v>"]],'
        '"weight":0.38,"exposure":-0.90,"elasticity":1.30,"switching_friction":0.25}\n'
        "  ],\n"
        '  "plans": [\n'
        '    {"label":"<Plan A name>","base_return":120,"cost":35,"risk":0.25,"conversion":0.65}\n'
        "  ]\n"
        "}\n"
        "Note: include `plans` with 2-4 entries ONLY when scope=='org' or comparing multiple explicit options; otherwise return `[]`."
    )

    try:
        raw_text = caller(_WORLD_SYS, user_prompt)
        parsed = _extract_json_payload(raw_text)
        if isinstance(parsed, dict):
            return _normalize_world_spec(
                parsed, fallback, question, scope, time_horizon,
                custom_cohorts=custom_cohorts_req,
            )
    except Exception as e:
        logger.warning(f"build_v2_world LLM failed, using deterministic fallback: {e}")

    return _normalize_world_spec(
        {}, fallback, question, scope, time_horizon,
        custom_cohorts=custom_cohorts_req,
    )


# ---------------------------------------------------------------------------
# Stage 2: Quantitative Economic Modeling
# ---------------------------------------------------------------------------

def run_v2_quant_stage(
    world_spec: Dict[str, Any],
    economic_models: Optional[List[str]] = None,
    max_rounds: int = 6,
) -> Dict[str, Any]:
    """Stage 2: Execute real numerical IO / CGE / Monte Carlo solvers + 5-point sensitivity."""
    seed = _stable_seed(str(world_spec.get("question") or "loka-v2"))
    models = list(economic_models or [])
    if not models:
        models = ["io", "cge", "mc"] if world_spec.get("plans") else ["io", "cge"]
    return econ_models.run_economic_models(
        world_spec=world_spec,
        models=models,
        rounds=max(2, int(max_rounds or 6)),
        seed=seed,
    )


# ---------------------------------------------------------------------------
# Stage 3: Pure-Python Multi-Agent Simulation Sandbox
# ---------------------------------------------------------------------------

_CN_SURNAMES = [
    "陈", "林", "周", "张", "王", "李", "赵", "黄", "吴", "徐",
    "孙", "胡", "朱", "高", "何", "郭", "马", "罗", "梁", "宋",
]
_CN_SURNAMES_EN = [
    "Chen", "Lin", "Zhou", "Zhang", "Wang", "Li", "Zhao", "Huang", "Wu", "Xu",
    "Sun", "Hu", "Zhu", "Gao", "He", "Guo", "Ma", "Luo", "Liang", "Song",
]
_CN_GIVEN = [
    "阿杰", "明轩", "思雨", "伟强", "嘉禾", "宇航", "晓东", "静怡",
    "浩然", "子墨", "志远", "欣妍", "俊杰", "文博", "建国", "晓敏",
]
_CN_GIVEN_EN = [
    "Ajie", "Mingxuan", "Siyu", "Weiqiang", "Jiahe", "Yuhang", "Xiaodong", "Jingyi",
    "Haoran", "Zimo", "Zhiyuan", "Xinyan", "Junjie", "Wenbo", "Jianguo", "Xiaomin",
]
_CN_GIVEN_FIRST_EN = [
    "Ajie", "Ming", "Si", "Wei", "Jia", "Yu", "Xiao", "Jing",
    "Hao", "Zi", "Zhi", "Xin", "Jun", "Wen", "Jian", "Xiao",
]
_EN_FIRST = [
    "Alex", "Maya", "Devon", "Elena", "Marcus", "Priya", "Liam", "Nora",
    "Kenji", "Sofia", "David", "Chloe", "Omar", "Hannah", "Lucas", "Aria",
]
_EN_LAST = [
    "Chen", "Lin", "Patel", "Kowalski", "Rivera", "Park", "Sato", "Brooks",
    "Vance", "Morris", "Gomez", "Rossi", "Wu", "Alvarez", "Kim", "Bennett",
]


def _generate_agent_profiles(
    world_spec: Dict[str, Any],
    agent_count: int,
    seed: int,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Generate `agent_count` profiles distributed across cohorts & institutions,
    plus select 10-16 representative vocal agents."""
    rng = random.Random(seed + 7)
    n_agents = max(10, min(500, int(agent_count or 100)))
    insts = world_spec.get("insts") or []
    cohorts = world_spec.get("cohorts") or []

    groups: List[Dict[str, Any]] = []
    # Institutions get ~28% of population; cohorts get ~72%
    inst_share = 0.28 if cohorts else 1.0
    coh_share = 1.0 - inst_share

    inst_w_sum = sum(float(i.get("weight") or 0.25) for i in insts) or 1.0
    for ins in insts:
        w = float(ins.get("weight") or 0.25) / inst_w_sum
        exp = float(ins.get("exposure") or 0.0)
        groups.append({
            "name": str(ins.get("name") or "机构"),
            "name_en": str(ins.get("name_en") or ins.get("name") or "Institution"),
            "entity_type": "institution",
            "desc": str(ins.get("d") or ""),
            "desc_en": str(ins.get("d_en") or ins.get("d") or ""),
            "role_hint": str(ins.get("w") or "机构负责人"),
            "share": w * inst_share,
            "base_stance": "bull" if exp > 0.15 else ("bear" if exp < -0.15 else "neutral"),
        })

    coh_w_sum = sum(float(c.get("weight") or 0.30) for c in cohorts) or 1.0
    for coh in cohorts:
        w = float(coh.get("weight") or 0.30) / coh_w_sum
        exp = float(coh.get("exposure") or -0.5)
        groups.append({
            "name": str(coh.get("name") or "群体"),
            "name_en": str(coh.get("name_en") or coh.get("name") or "Cohort"),
            "entity_type": "cohort",
            "desc": str(coh.get("d") or ""),
            "desc_en": str(coh.get("d_en") or coh.get("d") or ""),
            "role_hint": str(coh.get("w") or "一线参与者"),
            "share": w * coh_share,
            "base_stance": "bull" if exp > 0.15 else ("bear" if exp < -0.15 else "neutral"),
        })

    if not groups:
        groups = [{
            "name": "市场参与者", "name_en": "Market Participant",
            "entity_type": "cohort", "desc": "关注核心变量变化", "desc_en": "Tracks primary variable shift",
            "role_hint": "参与者", "share": 1.0, "base_stance": "neutral",
        }]

    # Allocate exact counts per group summing to n_agents
    counts = [max(1, int(round(g["share"] * n_agents))) for g in groups]
    diff = n_agents - sum(counts)
    idx_adj = 0
    while diff != 0:
        target_i = idx_adj % len(counts)
        if diff > 0:
            counts[target_i] += 1
            diff -= 1
        elif counts[target_i] > 1:
            counts[target_i] -= 1
            diff += 1
        idx_adj += 1

    profiles: List[Dict[str, Any]] = []
    vocal_agents: List[Dict[str, Any]] = []
    vocal_target = max(10, min(16, len(groups) * 2 + 2))
    vocal_per_group = max(2, math.ceil(vocal_target / max(1, len(groups))))

    aid = 0
    for g_idx, (grp, cnt) in enumerate(zip(groups, counts)):
        for local_i in range(cnt):
            # Generate natural-sounding bilingual persona names
            if local_i % 3 == 0:
                short_name = f"{_EN_FIRST[(aid + g_idx) % len(_EN_FIRST)]} {_EN_LAST[(aid * 3 + g_idx) % len(_EN_LAST)]}"
                short_name_en = short_name
            else:
                s_idx = (aid * 5 + g_idx) % len(_CN_SURNAMES)
                g_idx_n = (aid * 3 + g_idx * 2) % len(_CN_GIVEN)
                sn = _CN_SURNAMES[s_idx]
                gn = _CN_GIVEN[g_idx_n]
                if local_i == 0 and g_idx % 2 == 1:
                    short_name = gn
                    short_name_en = _CN_GIVEN_EN[g_idx_n]
                else:
                    short_name = f"{sn}{gn[0]}"
                    short_name_en = f"{_CN_SURNAMES_EN[s_idx]} {_CN_GIVEN_FIRST_EN[g_idx_n]}"

            # Diversify initial stance slightly around group tendency
            r_val = rng.random()
            base_s = grp["base_stance"]
            if r_val < 0.68:
                stance = base_s
            elif r_val < 0.86:
                stance = "neutral"
            else:
                stance = "bear" if base_s == "bull" else "bull"

            role_titles = (
                ["负责人", "策略总监", "风控分析师", "合规顾问"]
                if grp["entity_type"] == "institution"
                else ["资深从业者", "一线老兵", "新晋参与者", "独立观察员"]
            )
            role_titles_en = (
                ["Director", "Strategy Lead", "Risk Analyst", "Compliance Advisor"]
                if grp["entity_type"] == "institution"
                else ["Veteran Operator", "Frontline Veteran", "New Entrant", "Independent Observer"]
            )
            prof_title = role_titles[local_i % len(role_titles)]
            prof_title_en = role_titles_en[local_i % len(role_titles_en)]
            full_name = f"{grp['name']}·{short_name}"
            role_en = f"{grp['name_en']} · {prof_title_en}" if grp.get("name_en") else prof_title_en
            username = f"agent_{aid}_{grp['entity_type'][:4]}"
            bio = f"{grp['name']}{prof_title}：{grp['desc']}" if grp["desc"] else f"{grp['name']} · {prof_title}"

            profile = {
                "agent_id": aid,
                "user_id": aid,
                "username": username,
                "name": full_name,
                "short_name": short_name,
                "name_en": short_name_en,
                "profession": prof_title,
                "profession_en": prof_title_en,
                "role_en": role_en,
                "department": grp["name"],
                "cohort": grp["name"],
                "cohort_en": grp["name_en"],
                "entity_type": grp["entity_type"],
                "source_entity_type": grp["entity_type"],
                "bio": bio[:180],
                "persona": bio[:220],
                "initial_stance": stance,
                "is_vocal": local_i < vocal_per_group,
            }
            profiles.append(profile)
            if local_i < vocal_per_group and len(vocal_agents) < vocal_target:
                vocal_agents.append(profile)
            aid += 1

    return profiles, vocal_agents


_BATCH_SYS = (
    "You are simulating a panel of distinct real-world stakeholders in Loka World 2.0.\n"
    "For each agent in the batch, write ONE sharp, grounded, first-person reaction to the "
    "CURRENT round's quantitative state and peers' previous statements.\n"
    "Rules:\n"
    "- Quote concrete numbers from the CURRENT round's KPI (never echo an outdated earlier round's KPI).\n"
    "- NEVER repeat an agent's own phrasing from an earlier round — advance the argument as pressure evolves.\n"
    "- When replying to a peer, set `reply_to` to their exact human name (NEVER a numeric ID like '1' or '3').\n"
    "- Provide BOTH natural Simplified Chinese (`content_zh`, 25-65 Chinese chars) and 100% PURE English "
    "(`content_en`, 15-38 words — ZERO Chinese characters inside `content_en`).\n"
    "- `stance` MUST be one of: \"bull\", \"neutral\", \"bear\".\n"
    "- Output STRICT JSON: {\"actions\": [{agent_id, name, role, stance, reply_to, action_type, content_zh, content_en}]}."
)


def _fallback_batch_actions(
    batch: List[Dict[str, Any]],
    round_num: int,
    round_kpi: Dict[str, Any],
    world_spec: Dict[str, Any],
    prev_statements: List[Dict[str, Any]],
    seed: int,
) -> List[Dict[str, Any]]:
    """Deterministic bilingual agent responses when LLM is unavailable."""
    rng = random.Random(seed + round_num * 97)
    metric_zh = world_spec.get("primary_metric_zh") or "核心指标"
    metric_en = world_spec.get("primary_metric_en") or "primary KPI"
    kpi_val = round_kpi.get("formatted_val") or "0%"
    is_turn = bool(round_kpi.get("turning_point"))
    peer = prev_statements[0] if prev_statements else None

    out: List[Dict[str, Any]] = []
    for idx, ag in enumerate(batch):
        stance = ag.get("initial_stance") or "neutral"
        # Mild stance drift after turning point
        if is_turn and stance == "neutral" and rng.random() < 0.5:
            stance = "bear" if str(kpi_val).startswith("-") else "bull"

        short_name = ag.get("short_name") or ag.get("name")
        short_name_en = ag.get("name_en") or short_name
        role_zh = f"{ag.get('cohort')}·{ag.get('profession')}"
        role_en = ag.get("role_en") or f"{ag.get('cohort_en') or ag.get('cohort')} · {ag.get('profession_en') or 'Participant'}"
        reply_to = peer["name"] if (peer and round_num > 1 and idx % 2 == 1) else ""
        reply_to_en = (peer.get("name_en") or peer["name"]) if (peer and round_num > 1 and idx % 2 == 1) else ""
        atype = "CREATE_COMMENT" if reply_to else "CREATE_POST"

        if stance == "bear":
            zh = (
                f"第 {round_num} 轮 {metric_zh} 已走到 {kpi_val}，我们一线现金垫快扛不住了，"
                + (f"回应{reply_to}：别只算账面效率，跨界溢出正在压垮真实收入。" if reply_to else "如果还没有过渡缓冲机制，退出潮会立刻加速。")
            )
            en = (
                f"By Round {round_num}, {metric_en} hit {kpi_val} and our buffer is thinning fast. "
                + (f"Replying to {reply_to_en}: headline efficiency hides severe second-order compression." if reply_to_en else "Without transition guardrails, exits will accelerate.")
            )
        elif stance == "bull":
            zh = (
                f"第 {round_num} 轮数据显示 {metric_zh} 达到 {kpi_val}，边际成本和履约效率的红利已经跑出来，"
                + (f"回复{reply_to}：短期阵痛不可避免，但新稳态效率更高。" if reply_to else "我们会继续按既定节奏扩张并锁定领先优势。")
            )
            en = (
                f"Round {round_num} puts {metric_en} at {kpi_val}, proving the unit-economics upside. "
                + (f"To {reply_to_en}: short-term friction is real, yet the new equilibrium is far more productive." if reply_to_en else "We are keeping our expansion cadence on track.")
            )
        else:
            zh = (
                f"观察到第 {round_num} 轮 {metric_zh} 为 {kpi_val}，"
                + ("当前正处于关键拐点，需要尽快评估定向缓冲与配额工具。" if is_turn else "各方分化还在扩大，先看下一轮供给与政策响应再决定动作。")
            )
            en = (
                f"At Round {round_num} with {metric_en} at {kpi_val}, "
                + ("we are hitting the inflection point where targeted transition policy becomes decisive." if is_turn else "divergence is widening; we are monitoring supply elasticity before committing.")
            )

        out.append({
            "agent_id": ag["agent_id"],
            "name": short_name,
            "name_en": short_name_en,
            "full_name": ag["name"],
            "role": role_zh,
            "role_en": role_en,
            "stance": stance,
            "reply_to": reply_to,
            "reply_to_en": reply_to_en,
            "action_type": atype,
            "content_zh": zh,
            "content_en": en,
        })
    return out


def _run_agent_batch_llm(
    batch: List[Dict[str, Any]],
    round_num: int,
    total_rounds: int,
    round_kpi: Dict[str, Any],
    world_spec: Dict[str, Any],
    prev_statements: List[Dict[str, Any]],
    caller: Optional[LlmFn],
    seed: int,
) -> List[Dict[str, Any]]:
    fallback = _fallback_batch_actions(batch, round_num, round_kpi, world_spec, prev_statements, seed)
    if caller is None:
        return fallback

    agents_brief = [
        {
            "agent_id": a["agent_id"],
            "name": a["short_name"],
            "cohort": a["cohort"],
            "role": a["profession"],
            "bio": a["bio"],
            "initial_stance": a["initial_stance"],
        }
        for a in batch
    ]
    peers_brief = [
        {"name": p["name"], "role": p["role"], "stance": p["stance"], "text": p["content_zh"][:100]}
        for p in prev_statements[:5]
    ]

    user_prompt = (
        f"Scenario: {world_spec.get('question')}\n"
        f"Round: {round_num}/{total_rounds} ({'TURNING POINT' if round_kpi.get('turning_point') else 'Progression'})\n"
        f"Current Quantitative KPI ({world_spec.get('primary_metric_zh')} / {world_spec.get('primary_metric_en')}): "
        f"{round_kpi.get('formatted_val')} (pressure index {round_kpi.get('pressure_index')}/100)\n"
        f"Previous Round Top Peer Statements: {json.dumps(peers_brief, ensure_ascii=False)}\n"
        f"Agents to speak in this batch: {json.dumps(agents_brief, ensure_ascii=False)}\n\n"
        "Return STRICT JSON {\"actions\": [...]}"
    )

    try:
        raw = caller(_BATCH_SYS, user_prompt)
        parsed = _extract_json_payload(raw)
        raw_actions = parsed.get("actions") if isinstance(parsed, dict) else (parsed if isinstance(parsed, list) else None)
        if not isinstance(raw_actions, list) or not raw_actions:
            return fallback

        by_id = {a["agent_id"]: a for a in batch}
        by_fallback = {f["agent_id"]: f for f in fallback}
        peer_name_to_en: Dict[str, str] = {}
        peer_id_to_names: Dict[str, Tuple[str, str]] = {}
        for p in prev_statements:
            pn = str(p.get("name") or "").strip()
            pne = str(p.get("name_en") or pn).strip()
            if pn:
                peer_name_to_en[pn.lower()] = pne
            if p.get("agent_id") is not None:
                peer_id_to_names[str(p.get("agent_id"))] = (pn, pne)
        for a in batch:
            an = str(a.get("short_name") or "").strip()
            ane = str(a.get("name_en") or an).strip()
            if an:
                peer_name_to_en[an.lower()] = ane
            peer_id_to_names[str(a["agent_id"])] = (an, ane)

        cleaned: List[Dict[str, Any]] = []
        seen_ids: set[int] = set()

        for item in raw_actions:
            if not isinstance(item, dict):
                continue
            try:
                aid = int(item.get("agent_id"))
            except (TypeError, ValueError):
                continue
            if aid not in by_id or aid in seen_ids:
                continue
            seen_ids.add(aid)
            ag = by_id[aid]
            fb = by_fallback[aid]
            stance = str(item.get("stance") or ag.get("initial_stance") or "neutral").lower().strip()
            if stance not in ("bull", "neutral", "bear"):
                stance = "bear" if stance in ("oppose", "negative") else ("bull" if stance in ("support", "positive") else "neutral")
            czh = str(item.get("content_zh") or "").strip()
            cen = str(item.get("content_en") or "").strip()
            # Reject mixed CJK leaks inside English dialogue
            if len(cen) < 12 or re.search(r"[\u4e00-\u9fff]", cen):
                cen = fb["content_en"]
            if len(czh) < 12:
                czh = fb["content_zh"]
            raw_reply = str(item.get("reply_to") or "").strip().lstrip("@")
            reply_to = ""
            reply_to_en = ""
            if raw_reply:
                m_num = re.match(r"^(?:agent[_\s-]?)?(\d+)$", raw_reply, re.I)
                if m_num:
                    resolved = peer_id_to_names.get(m_num.group(1))
                    if resolved:
                        reply_to, reply_to_en = resolved
                else:
                    reply_to = _smart_clip(raw_reply, 40)
                    reply_to_en = peer_name_to_en.get(reply_to.lower(), "")
                    if not reply_to_en:
                        reply_to_en = "" if re.search(r"[\u4e00-\u9fff]", reply_to) else reply_to
            atype = str(item.get("action_type") or ("CREATE_COMMENT" if reply_to else "CREATE_POST")).upper()
            if atype not in ("CREATE_POST", "CREATE_COMMENT"):
                atype = "CREATE_COMMENT" if reply_to else "CREATE_POST"
            cleaned.append({
                "agent_id": aid,
                "name": ag["short_name"],
                "name_en": ag.get("name_en") or ag["short_name"],
                "full_name": ag["name"],
                "role": f"{ag['cohort']}·{ag['profession']}",
                "role_en": ag.get("role_en") or f"{ag.get('cohort_en') or ag['cohort']} · {ag.get('profession_en') or 'Participant'}",
                "stance": stance,
                "reply_to": reply_to,
                "reply_to_en": reply_to_en,
                "action_type": atype,
                "content_zh": _smart_clip(czh, 240),
                "content_en": _smart_clip(cen, 280),
            })

        # Fill any missing agents from batch with deterministic fallback
        for ag in batch:
            if ag["agent_id"] not in seen_ids:
                cleaned.append(by_fallback[ag["agent_id"]])
        return cleaned
    except Exception as e:
        logger.warning(f"v2 agent batch R{round_num} LLM failed, using fallback: {e}")
        return fallback


def _compute_sentiment_pct(stances: List[str]) -> List[int]:
    """Return [bullPct, neutralPct, bearPct] integers summing to 100."""
    if not stances:
        return [33, 34, 33]
    total = len(stances)
    bull = sum(1 for s in stances if s == "bull")
    bear = sum(1 for s in stances if s == "bear")
    neu = total - bull - bear
    b_pct = int(round(bull * 100.0 / total))
    r_pct = int(round(bear * 100.0 / total))
    n_pct = max(0, 100 - b_pct - r_pct)
    # Re-balance if rounding pushed n_pct negative
    if b_pct + n_pct + r_pct != 100:
        r_pct = max(0, 100 - b_pct - n_pct)
    return [b_pct, n_pct, r_pct]


def run_v2_agent_simulation(
    run_dir: Path,
    question: str,
    scope: str,
    world_spec: Dict[str, Any],
    quant_result: Dict[str, Any],
    agent_count: int = 100,
    max_rounds: int = 6,
    emit_cb: Optional[EmitCb] = None,
    cancel_check: Optional[CancelCheck] = None,
    llm_fn: Optional[LlmFn] = None,
) -> Dict[str, Any]:
    """Stage 3: Pure-Python multi-round agent sandbox writing:
      - 03d_profiles.json
      - 04e_actions.jsonl
      - 04c_v2_trajectory.json
    """
    rdir = Path(run_dir)
    rdir.mkdir(parents=True, exist_ok=True)
    seed = _stable_seed(question)
    n_rounds = max(2, min(24, int(max_rounds or 6)))

    def _emit(event_type: str, data: Dict[str, Any]) -> None:
        if emit_cb is not None:
            try:
                emit_cb(event_type, data)
            except Exception:
                pass

    if cancel_check:
        cancel_check()

    _emit("progress", {"pct": 10, "message": f"Spawning {agent_count} agents across stakeholder cohorts..."})
    profiles, vocal_agents = _generate_agent_profiles(world_spec, agent_count, seed)

    profiles_payload = {
        "count": len(profiles),
        "vocal_count": len(vocal_agents),
        "profiles": profiles,
    }
    (rdir / "03d_profiles.json").write_text(
        json.dumps(profiles_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    _emit("agents_ready", {"count": len(profiles), "vocal_count": len(vocal_agents)})

    caller = llm_fn if llm_fn is not None else make_default_llm_fn(temperature=0.55, max_tokens=1200)
    quant_traj = quant_result.get("round_trajectory") or []

    all_actions: List[Dict[str, Any]] = []
    trajectory_rounds: List[Dict[str, Any]] = []
    prev_statements: List[Dict[str, Any]] = []
    post_id_seq = 1
    actions_path = rdir / "04e_actions.jsonl"
    # Fresh file
    actions_path.write_text("", encoding="utf-8")

    # Split vocal agents into batches of 3-4 so 1 round = 2-4 concurrent LLM calls
    batch_size = 4 if len(vocal_agents) >= 12 else 3
    rng_round = random.Random(seed + 101)

    for r in range(1, n_rounds + 1):
        if cancel_check:
            cancel_check()

        # Select 8-12 active vocal agents for this round (always diverse across groups)
        if len(vocal_agents) > 10:
            active_this_round = vocal_agents[:6] + rng_round.sample(vocal_agents[6:], min(4, len(vocal_agents) - 6))
        else:
            active_this_round = list(vocal_agents)

        round_kpi = (
            quant_traj[r - 1]
            if r - 1 < len(quant_traj)
            else {
                "round": r,
                "label": f"R{r}",
                "metric_num": quant_result.get("headline_num", 0.0),
                "formatted_val": quant_result.get("headline_formatted", "0%"),
                "pressure_index": int(20 + 75 * r / n_rounds),
                "turning_point": r == max(2, n_rounds // 2),
            }
        )

        batches = [
            active_this_round[i : i + batch_size]
            for i in range(0, len(active_this_round), batch_size)
        ]

        round_outputs: List[Dict[str, Any]] = []
        if len(batches) > 1 and caller is not None:
            with ThreadPoolExecutor(max_workers=min(4, len(batches))) as pool:
                futs = [
                    pool.submit(
                        _run_agent_batch_llm,
                        b, r, n_rounds, round_kpi, world_spec, prev_statements, caller, seed + b_i * 13,
                    )
                    for b_i, b in enumerate(batches)
                ]
                for fut in as_completed(futs):
                    round_outputs.extend(fut.result())
        else:
            for b_i, b in enumerate(batches):
                round_outputs.extend(
                    _run_agent_batch_llm(
                        b, r, n_rounds, round_kpi, world_spec, prev_statements, caller, seed + b_i * 13,
                    )
                )

        # Deterministic ordering by agent_id within each round
        round_outputs.sort(key=lambda x: int(x.get("agent_id", 0)))

        round_stances: List[str] = []
        round_lines: List[str] = []
        for act in round_outputs:
            stance = act["stance"]
            round_stances.append(stance)
            record = {
                "action_type": act["action_type"],
                "agent_id": act["agent_id"],
                "agent_name": act.get("full_name") or act["name"],
                "agent_name_en": act.get("name_en") or act["name"],
                "round_num": r,
                "role": act["role"],
                "role_en": act.get("role_en") or act["role"],
                "stance": stance,
                "reply_to": act.get("reply_to") or "",
                "reply_to_en": act.get("reply_to_en") or "",
                "content_zh": act["content_zh"],
                "content_en": act["content_en"],
                "likes": max(1, (len(round_outputs) - (act["agent_id"] % 5)) + (3 if round_kpi.get("turning_point") else 0)),
                "action_args": {
                    "post_id": post_id_seq,
                    "content": act["content_zh"],
                },
            }
            post_id_seq += 1
            all_actions.append(record)
            round_lines.append(json.dumps(record, ensure_ascii=False))

        with open(actions_path, "a", encoding="utf-8") as af:
            af.write("\n".join(round_lines) + "\n")

        sent_pct = _compute_sentiment_pct(round_stances)
        catalyst = round_outputs[0] if round_outputs else None
        trajectory_rounds.append({
            "round": r,
            "label": f"R{r}",
            "metric_num": round_kpi.get("metric_num", 0.0),
            "formatted_val": round_kpi.get("formatted_val", "0%"),
            "pressure_index": round_kpi.get("pressure_index", 50),
            "turning_point": bool(round_kpi.get("turning_point")),
            "sentiment": {
                "bull": sent_pct[0],
                "neutral": sent_pct[1],
                "bear": sent_pct[2],
            },
            "catalyst_zh": catalyst["content_zh"] if catalyst else "",
            "catalyst_en": catalyst["content_en"] if catalyst else "",
            "catalyst_agent": catalyst["name"] if catalyst else "",
            "action_count": len(round_outputs),
        })

        # Keep top statements from this round as context for the next round
        prev_statements = round_outputs[:6]

        pct = 15 + int(80 * r / n_rounds)
        _emit("round_progress", {
            "round": r,
            "total": n_rounds,
            "pct": pct,
            "kpi": round_kpi.get("formatted_val"),
            "sentiment": sent_pct,
            "message": f"Round {r}/{n_rounds} · KPI {round_kpi.get('formatted_val')} · {len(round_outputs)} agent exchanges",
        })
        if catalyst:
            _emit("round_action", {
                "round": r,
                "agent": catalyst["name"],
                "role": catalyst["role"],
                "stance": catalyst["stance"],
                "text": catalyst["content_zh"],
                "text_en": catalyst["content_en"],
            })

    overall_stances = [a.get("stance") or "neutral" for a in all_actions]
    overall_sent = _compute_sentiment_pct(overall_stances)

    trajectory_payload = {
        "question": question,
        "scope": scope or "world",
        "agent_count": len(profiles),
        "rounds": n_rounds,
        "total_actions": len(all_actions),
        "overall_sentiment": overall_sent,
        "trajectory": trajectory_rounds,
    }
    (rdir / "04c_v2_trajectory.json").write_text(
        json.dumps(trajectory_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    _emit("progress", {"pct": 95, "message": f"Simulation complete · {len(all_actions)} grounded exchanges"})
    return trajectory_payload
