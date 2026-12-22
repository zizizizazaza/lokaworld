"""Pure-Python Multi-Agent Simulation Engine for Loka World 2.0 (sim_kind='v2').

Zero OASIS dependency, zero external numeric pip dependencies.
Implements the 3 core simulation stages preceding verdict synthesis:
  1. build_v2_world          -> 00_world.json (world_spec)
  2. run_v2_quant_stage      -> 04b_econ_quant.json (metric-aware calculation and optional sensitivity)
  3. run_v2_agent_simulation -> 03d_profiles.json, 04e_actions.jsonl, 04c_v2_trajectory.json
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..utils.logger import get_logger
from . import econ_models, v2_metrics, v2_evidence
from .horizon_utils import parse_horizon
from .v2_usage import Meter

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
    meter: Optional[Meter] = None,
) -> Optional[LlmFn]:
    """Single-attempt pooled requests. Stage fallbacks handle provider errors."""
    try:
        from ..config import Config
        if not (getattr(Config, "LLM_API_KEY", None) or "").strip():
            return None
    except Exception:
        return None

    def _call(system: str, user: str) -> str:
        from ..utils.llm_pool import get_pool
        ep = get_pool().next()
        response = None
        try:
            with ep.create_client() as client:
                response = client.with_options(max_retries=0).chat.completions.create(
                    model=ep.model, temperature=temperature, max_tokens=max_tokens,
                    messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                    extra_body=ep.extra_body)
            return response.choices[0].message.content or ""
        finally:
            if meter is not None:
                meter.record(ep.model, response)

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
    return v2_metrics.extract_plans(question, scope, slots)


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
    "- Institutions must be actual types of organizations with staff, never constraints, mechanisms, pressures or costs.\n"
    "- Keep descriptions and profile pairs qualitative. Give concrete actions, constraints and observable signals. "
    "Omit unknown fields. No numeric claims or placeholders in descriptions or pairs.\n"
    "- Describe the mechanisms and uncertainty, never pre-write results in behavior or constraint fields.\n"
    "- Copy decision options exactly as given into plans, for all scopes. Never include external factors, "
    "institutions or affected groups in the alternatives. Do not invent financial assumptions.\n"
    "- Weights describe relative simulation sampling only, never outcome probabilities.\n"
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
    # A list of monthly measurements separated by Chinese commas is not a list of competing plans.
    if (not any(s.get(k) for k in ("target","plans","planA","planB","plan_a","plan_b","extra_plans"))
            and any(re.fullmatch(pattern,str(s.get("metric") or ""),re.I)
                    for _,_,pattern in v2_metrics.COUNT_METRICS.values())
            and re.search(r"\d\s*、\s*\d",question)):
        plans = []

    target_hint = str(s.get("target") or s.get("audience") or "").strip()
    event_hint = str(s.get("event") or s.get("change") or question or "").strip()[:80]
    metric_hint = str(s.get("metric") or "").strip()

    # Keep the fallback qualitative. No made-up prices, quotas or shocks.
    ta = topic_analysis if isinstance(topic_analysis, dict) else {}
    insts = []
    for item in (ta.get("structure") or [])[:4]:
        if isinstance(item, dict) and item.get("name"):
            name = str(item["name"]).strip()
            mandate = str(item.get("mandate") or "")
            insts.append({"name": name, "name_en": name, "w": "参与方", "w_en": "Participant",
                          "d": mandate, "d_en": mandate, "p": [], "p_en": [],
                          "weight": 1, "exposure": 0})
    if not insts:
        insts.append({"name": "决策者", "name_en": "Decision maker", "w": "执行", "w_en": "Execution",
                      "d": "核对可用资源和限制条件", "d_en": "Check available resources and constraints.",
                      "weight": 1, "exposure": 0, "p": [], "p_en": []})
    cohorts = []
    for name, name_en, d, d_en in (
        ("直接参与者", "Direct participants", "确认结果如何衡量", "Define how to measure the outcome."),
        ("受影响者", "Affected parties", "核对执行过程的额外成本", "Check for additional costs during implementation."),
        ("独立观察者", "Observers", "寻找会改变结论的证据", "Identify evidence that could change the conclusion."),
    ):
        cohorts.append({"name": name, "name_en": name_en, "w": "观察视角", "w_en": "Perspective",
                        "d": d, "d_en": d_en, "weight": 1, "exposure": 0, "p": [], "p_en": []})

    constraints = v2_metrics.constraints(question, s, time_horizon)
    inputs = {"requested_metric": metric_hint, "target": target_hint, "event": event_hint, "constraints": constraints,
              "plans": plans, "time_horizon": time_horizon, "question": question, "scope": scope}
    metric = v2_metrics.metric_for(inputs)
    for key in ("shock_magnitude", "shock_unit", "sectors", "active_riders", "active_workers", "daily_orders"):
        if key in s:
            inputs[key] = s[key]
    for key, fields in (("cohort", ("metric", "horizon", "successes", "trials")),
                        ("history", ("metric", "frequency", "unit", "values"))):
        if key in s:
            data = s[key] if isinstance(s[key], dict) else {}
            inputs[key] = {k: data[k] for k in fields if k in data}
    return {
        "category": cat,
        "seed_label": seed_label or (f"已上传参考材料（{len(doc_text)} 字符）" if doc_text else "用户设定的情景"),
        "seed_label_en": seed_label if (seed_label and seed_label.isascii()) else (f"Grounded in uploaded context ({len(doc_text)} chars)" if doc_text else "User-defined scenario"),
        "due_date": due,
        **inputs,
        "metric": metric,
        "primary_metric_zh": metric["label_zh"],
        "primary_metric_en": metric["label_en"],
        "primary_metric_label": metric["label_zh"],
        "summary_zh": f"围绕「{event_hint}」比较可行条件与尚待验证的假设。",
        "summary_en": "Compare the conditions for each outcome and identify assumptions to verify.",
        "insts": insts,
        "cohorts": cohorts,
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

    for key in ("summary_zh", "summary_en"):
        if raw.get(key):
            out[key] = str(raw[key]).strip()

    def _clean_pairs(pairs: Any, default_pairs: List[List[str]]) -> List[List[str]]:
        if not isinstance(pairs, list):
            return default_pairs
        cleaned: List[List[str]] = []
        for item in pairs[:3]:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                k = str(item[0]).strip()
                v = str(item[1]).strip()
                if k and v:
                    cleaned.append([k, v])
        return cleaned or default_pairs

    raw_insts = raw.get("insts")
    if isinstance(raw_insts, list) and len(raw_insts) >= 2:
        norm_insts: List[Dict[str, Any]] = []
        for ins in raw_insts:
            if not isinstance(ins, dict):
                continue
            name = str(ins.get("name") or "").strip()
            if not name:
                continue
            name_en = str(ins.get("name_en") or name).strip()
            w_zh = str(ins.get("w") or "参与方").strip()
            w_en = str(ins.get("w_en") or w_zh).strip()
            d_zh = str(ins.get("d") or "").strip()
            d_en = str(ins.get("d_en") or d_zh).strip()
            p_zh = _clean_pairs(ins.get("p"), [])
            p_en = _clean_pairs(ins.get("p_en"), p_zh)
            try:
                exp = max(-1.4, min(1.4, float(ins.get("exposure", 0))))
            except (TypeError, ValueError):
                exp = 0.0
            try:
                elas = max(0.3, min(2.2, float(ins.get("elasticity", 0.9))))
            except (TypeError, ValueError):
                elas = 0.9
            norm_insts.append({
                "name": name, "name_en": name_en,
                "w": w_zh, "w_en": w_en,
                "d": d_zh or "核心机构参与方", "d_en": d_en or "Core institutional actor",
                "p": p_zh, "p_en": p_en,
                "weight": round(max(0.12, min(0.50, float(ins.get("weight") or 0.25))), 2),
                "exposure": round(exp, 3),
                "elasticity": round(elas, 3),
                "adaptation_speed": round(max(0.15, min(0.90, float(ins.get("adaptation_speed") or 0.55))), 3),
            })
        if len(norm_insts) >= 2:
            out["insts"] = norm_insts

    raw_cohorts = raw.get("cohorts")
    if isinstance(raw_cohorts, list) and len(raw_cohorts) >= 2:
        norm_cohorts: List[Dict[str, Any]] = []
        for c in raw_cohorts:
            if not isinstance(c, dict):
                continue
            name = str(c.get("name") or "").strip()
            if not name:
                continue
            name_en = str(c.get("name_en") or name).strip()
            wt = max(0, v2_metrics.number(c.get("weight", 1)) or 0)
            w_zh = str(c.get("w") or f"{int(round(wt * 100))}%").strip()
            w_en = str(c.get("w_en") or w_zh).strip()
            d_zh = str(c.get("d") or "").strip()
            d_en = str(c.get("d_en") or d_zh).strip()
            p_zh = _clean_pairs(c.get("p"), [])
            p_en = _clean_pairs(c.get("p_en"), p_zh)
            try:
                exp = max(-1.4, min(1.4, float(c.get("exposure", 0))))
            except (TypeError, ValueError):
                exp = 0.0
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
                "d": "用户指定独立追踪的受影响观察群体",
                "d_en": "User-specified custom cohort tracked independently",
                "p": [["来源", "用户追加"]],
                "p_en": [["Source", "Custom"]],
                "weight": sum(c["weight"] for c in cohorts_list) / max(1, len(cohorts_list)),
                "exposure": 0,
                "is_custom": True,
            }
            cohorts_list.append(new_coh)
            existing_lower.add(cname.lower())
        out["cohorts"] = cohorts_list

    # Largest remainders avoid over-allocation and preserve all visible groups.
    cohorts = out.get("cohorts") or []
    if cohorts:
        weights = [max(0, v2_metrics.number(c.get("weight")) or 0) for c in cohorts]
        if not sum(weights):
            weights = [1] * len(cohorts)
        scaled = [100 * w / sum(weights) for w in weights]
        shares = [int(w) for w in scaled]
        remainder_order = sorted(range(len(shares)), key=lambda i: (shares[i] - scaled[i], cohorts[i]["name"]))
        for i in remainder_order[:100 - sum(shares)]:
            shares[i] += 1
        for c, share in zip(cohorts, shares):
            c.update(weight=share / 100, w=f"{share}%", w_en=f"{share}%")

    # Ignore proposed financial inputs. Validate additional labels against the question.
    if not out.get("plans") and isinstance(raw.get("plans"), list):
        source = " ".join((question, str(out.get("target") or ""))).casefold()
        found = v2_metrics.options([p.get("label") for p in raw["plans"] if isinstance(p, dict)])
        if len(found) >= 2 and all(p["label"].casefold() in source for p in found):
            out["plans"] = found

    from .v2_scenarios import localize_options
    translations = raw.get("plans")
    if isinstance(translations, list):
        for plan in out.get("plans") or []:
            match = next((p for p in translations if isinstance(p, dict) and p.get("label") == plan["label"]), {})
            for key in ("label_zh", "label_en"):
                label = v2_evidence._label(match.get(key))
                if label and not re.search(r"[%$¥\n]", label):
                    plan.setdefault(key, label)
    localize_options(out.get("plans") or [])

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
    time_horizon: Optional[str] = None,
    llm_fn: Optional[LlmFn] = None,
    search_fn: Optional[Callable] = None,
    countries: Optional[List[str]] = None,
    cancel_check: Optional[CancelCheck] = None,
    public_get: Optional[Callable] = None,
) -> Dict[str, Any]:
    """Retrieve public observations before world generation. Injected callers stay offline by default."""
    from . import v2_discovery
    slots, time_horizon, inferred = v2_discovery.parse(question, slots, time_horizon, not doc_text)
    fallback = _deterministic_world_fallback(
        question=question,
        scope=scope or "world",
        slots=slots,
        seed_label=seed_label or "",
        doc_text=doc_text,
        topic_analysis=topic_analysis,
        time_horizon=time_horizon or "12w",
    )

    if doc_text:
        fallback["document_hash"] = hashlib.sha256(doc_text.encode()).hexdigest()
    if countries:
        fallback["explicit_countries"] = list(countries)
    custom_cohorts_req: List[str] = []
    if isinstance(topic_analysis, dict):
        raw_cc = topic_analysis.get("custom_cohorts")
        if isinstance(raw_cc, list):
            custom_cohorts_req = [str(x).strip()[:40] for x in raw_cc if str(x or "").strip()]

    if (not fallback.get("plans") and fallback["metric"]["target"]=="payback"
            and not doc_text and fallback.get("shock_magnitude") is None and scope in ("org","personal")):
        explicit = v2_discovery.costs(question, slots)
        if explicit:
            fallback["explicit_costs"] = explicit
    fallback["parameter_plan"] = dict(v2_discovery.plan(fallback), inferred=inferred)
    modeling, retrieval_meter = Meter(), Meter()
    caller = llm_fn if llm_fn is not None else make_default_llm_fn(temperature=0.3, max_tokens=4200, meter=modeling)
    from .baseline_rag import build_pre_sim_baseline
    enabled = caller and (llm_fn is None or search_fn is not None)
    from .v2_public_data import retrieve, merge
    from .v2_evidence import network_disabled
    public = None
    preview = run_v2_quant_stage(fallback, economic_models, max_rounds, preview=True)
    if (preview["metric"]["tier"] == "direct" or preview.get("scenario_type") == "sales_envelope"
            or fallback.get("explicit_costs")
            or preview.get("scenario_type") == "capacity" and fallback.get("daily_orders")
            and (fallback.get("active_workers") or fallback.get("active_riders"))
            and fallback["metric"]["target"] != "survival"):
        fallback["baseline_anchors"] = dict(status="skipped", reason="local_inputs", anchors=[],
                                            queries=[], web_hits_count=0, calls={"search": 0, "llm": 0})
    elif (llm_fn is None or public_get is not None) and not network_disabled():
        from .v2_commerce import attach
        if attach(fallback, public_get, cancel_check):
            fallback["baseline_anchors"] = dict(status="skipped", anchors=[], calls={"search": 0, "llm": 0})
        else:
            public = retrieve(fallback, public_get, cancel_check)
        if public:
            fallback["baseline_anchors"] = merge(public)
            # A named official series cannot be replaced by approximate search snippets.
    if "baseline_anchors" not in fallback:
        retrieval = caller if llm_fn is not None else (
            make_default_llm_fn(temperature=0, max_tokens=2500, meter=retrieval_meter) if enabled else None)
        fallback["baseline_anchors"] = build_pre_sim_baseline(
            question, countries=countries, time_horizon=time_horizon, v2_spec=fallback,
            llm_fn=retrieval if enabled else None, search_fn=search_fn, cancel_check=cancel_check,
        )
        if public:
            fallback["baseline_anchors"] = merge(public, fallback["baseline_anchors"])
    fallback["usage"] = dict(baseline=retrieval_meter.snapshot(), world=modeling.snapshot())
    if caller is None:
        return _normalize_world_spec({}, fallback, question, scope, time_horizon, custom_cohorts=custom_cohorts_req)

    doc_excerpt = (doc_text or "").strip()[:5000]
    slots_json = json.dumps(slots or {}, ensure_ascii=False)[:1200]
    plans_hint = json.dumps(fallback.get("plans") or [], ensure_ascii=False)
    due_date = _compute_due_date(time_horizon or "12w")

    perspective = ("Focus on controllable choices, opportunity costs, a reversible test and exit criteria."
                   if scope == "personal" else
                   "Distinguish the initial event, indirect effects, affected groups and alternative explanations.")
    user_prompt = (
        f"Scenario Question: {question}\n"
        f"Scope: {scope or 'world'} (personal | org | world)\n"
        f"{perspective}\n"
        f"Time Horizon: {time_horizon or '12w'} (derived due_date: {due_date})\n"
        f"Requested Economic Models: {economic_models or ['io', 'cge']}\n"
        f"Agent Count: {agent_count}, Rounds: {max_rounds}\n"
        f"Seed Anchor Label: {seed_label or '(derive from question/context)'}\n"
        f"Structured Slots: {slots_json}\n"
        f"Initial Plan Candidates (if any): {plans_hint}\n"
        "Preserve the exact scenario scope, timing and extent. Keep participants within the stated "
        "activity. For historical rates group the original population by observable stages of that "
        "event only. Do not invent institutions, adjacent markets, or downstream outcomes.\n"
        f"Evidence task: {fallback['parameter_plan']['mode']}. Required measures: "
        f"{', '.join(dict.fromkeys(a['name'] for a in fallback['parameter_plan']['parameters']))}. "
        "Treat unobserved inputs as unknown. Do not invent supply, conversions, prices or probabilities.\n"
        f"Public observations: {json.dumps(v2_evidence.for_model(fallback), ensure_ascii=False)}\n"
        "These are context only. Never equate a sample with an outcome, a shock or a probability.\n"
    )
    if custom_cohorts_req:
        user_prompt += (
            f"MANDATORY User-Added Cohorts (MUST appear verbatim in cohorts[]): "
            f"{json.dumps(custom_cohorts_req, ensure_ascii=False)}\n"
        )
    if doc_excerpt:
        user_prompt += f"\n--- Grounding Context (Uploaded Docs / Extracted URL / Project Notes) ---\n{doc_excerpt}\n---\n"

    user_prompt += (
        "\nUse qualitative role names for w. In d and p describe concrete observable behavior and constraints "
        "without numbers, placeholders, unknowns or invented facts. Keep the same meaning in both languages.\n"
        "Return STRICT JSON with this exact schema:\n"
        "{\n"
        '  "category": "personal|org|world|polymarket|invest|cashflow|kol",\n'
        '  "seed_label": "<short Chinese reality anchor>",\n'
        '  "seed_label_en": "<short English reality anchor>",\n'
        '  "due_date": "' + due_date + '",\n'
        '  "summary_zh": "<1 sentence Chinese world summary>",\n'
        '  "summary_en": "<1 sentence English world summary>",\n'
        '  "insts": [\n'
        '    {"name":"<zh>","name_en":"<en>","w":"<zh weight/role>","w_en":"<en>",'
        '"d":"<zh 1-line behavior>","d_en":"<en>",'
        '"p":[["<zh k>","<zh v>"],["<zh k>","<zh v>"],["<zh k>","<zh v>"]],'
        '"p_en":[["<en k>","<en v>"],["<en k>","<en v>"],["<en k>","<en v>"]],'
        '"weight":1}\n'
        "  ],\n"
        '  "cohorts": [\n'
        '    {"name":"<zh>","name_en":"<en>",'
        '"d":"<zh 1-line impact>","d_en":"<en>",'
        '"p":[["<zh k>","<zh v>"],["<zh k>","<zh v>"],["<zh k>","<zh v>"]],'
        '"p_en":[["<en k>","<en v>"],["<en k>","<en v>"],["<en k>","<en v>"]],'
        '"weight":1}\n'
        "  ],\n"
        '  "plans": [\n'
        '    {"label":"<exact option name if comparing, otherwise return an empty list>",'
        '"label_zh":"<Chinese name>", "label_en":"<translate into English, no Chinese characters>"}\n'
        "  ]\n"
        "}\n"
    )

    try:
        raw_text = caller(_WORLD_SYS, user_prompt)
        fallback["usage"]["world"] = modeling.snapshot()
        parsed = _extract_json_payload(raw_text)
        if isinstance(parsed, dict):
            return _normalize_world_spec(
                parsed, fallback, question, scope, time_horizon,
                custom_cohorts=custom_cohorts_req,
            )
    except Exception as e:
        fallback["usage"]["world"] = modeling.snapshot()
        logger.warning("build_v2_world fallback: %s", type(e).__name__)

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
    *, preview: bool = False,
) -> Dict[str, Any]:
    """Stage 2: Route only to solvers compatible with the question and available inputs."""
    # Keep common random numbers across changes in question wording and plan order.
    seed = 42
    models = list(economic_models or [])
    if not models:
        models = ["io", "cge", "mc"] if world_spec.get("plans") else ["io", "cge"]
    result = econ_models.run_economic_models(
        world_spec=world_spec,
        models=models,
        rounds=max(2, int(max_rounds or 6)),
        seed=seed,
    )
    if not preview:
        from .v2_decisions import stress_test
        stress_test(world_spec, result)
        from .v2_discovery import audit
        audit(world_spec, result)
    return result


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

    coh_w_sum = sum(float(c.get("weight", 0.30)) for c in cohorts) or 1.0
    for coh in cohorts:
        w = float(coh.get("weight", 0.30)) / coh_w_sum
        exp = float(coh.get("exposure") or 0)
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
    minimum = 1 if len(groups) <= n_agents else 0
    counts = [max(minimum, int(round(g["share"] * n_agents))) for g in groups]
    diff = n_agents - sum(counts)
    idx_adj = 0
    while diff != 0:
        target_i = idx_adj % len(counts)
        if diff > 0:
            counts[target_i] += 1
            diff -= 1
        elif counts[target_i] > minimum:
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
    "same fixed calculation and peers' previous statements. Rounds represent discussion, not elapsed time.\n"
    "Rules:\n"
    "- Challenge one assumption or propose a check. Distinguish conditional results from observations.\n"
    "- Use qualitative reasoning only. Never add digits, percentages, dates, prices or invented estimates. "
    "Do not claim an option won or failed if results are insufficient. No made-up round scores.\n"
    "- When replying to a peer, set `reply_to` to their exact human name (NEVER a numeric ID like '1' or '3').\n"
    "- Provide BOTH natural Simplified Chinese (`content_zh`, 25-65 Chinese chars) and 100% PURE English "
    "(`content_en`, 15-38 words — ZERO Chinese characters inside `content_en`).\n"
    "- `stance` MUST be one of: \"bull\", \"neutral\", \"bear\".\n"
    "- Output STRICT JSON: {\"actions\": [{agent_id, stance, reply_to, content_zh, content_en}]}."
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
    metric_zh = world_spec.get("primary_metric_zh") or "结果"
    metric_en = world_spec.get("primary_metric_en") or "the outcome"
    focus = [p["label"] for p in world_spec.get("plans", [])]
    peer = prev_statements[0] if prev_statements else None

    out: List[Dict[str, Any]] = []
    for idx, ag in enumerate(batch):
        stance = ag.get("initial_stance") or "neutral"
        short_name = ag.get("short_name") or ag.get("name")
        short_name_en = ag.get("name_en") or short_name
        role_zh = f"{ag.get('cohort')}·{ag.get('profession')}"
        role_en = ag.get("role_en") or f"{ag.get('cohort_en') or ag.get('cohort')} · {ag.get('profession_en') or 'Participant'}"
        reply_to = peer["name"] if (peer and round_num > 1 and idx % 2 == 1) else ""
        reply_to_en = (peer.get("name_en") or peer["name"]) if (peer and round_num > 1 and idx % 2 == 1) else ""
        atype = "CREATE_COMMENT" if reply_to else "CREATE_POST"

        index = ag["agent_id"] + round_num - 1
        subject = focus[index % len(focus)] if focus else ag.get("cohort") or "参与者"
        subject_en = subject if subject.isascii() else ag.get("cohort_en") or "participants"
        if not subject_en.isascii():
            subject_en = "participants"
        turns = [
            (f"讨论{subject}时，先用相同观察期记录{metric_zh}，否则比较会偏向先起步的一方。",
             f"For {subject_en}, I would measure {metric_en} over the same window to avoid favoring an earlier start."),
            (f"我担心{subject}的样本漏掉了中途退出的人。把退出原因也记录下来，再看结论是否变化。",
             f"I worry that the sample for {subject_en} misses early exits. Track why they dropped out before drawing conclusions."),
            (f"我会给{subject}留一个小范围试验的机会，先约定什么证据能支持继续投入。",
             f"I would run a small pilot for {subject_en} and agree in advance what evidence would justify continuing."),
            (f"关于{subject}，我想先比较维持现状的结果，把本来就会出现的变化单独列出来。",
             f"For {subject_en}, I would first estimate what would happen without a change and separate that from any new effect."),
            (f"我想知道{subject}最难满足的条件。先验证这个条件，能更早发现计划是否可行。",
             f"Which constraint is hardest to meet for {subject_en}? Testing it first could expose a feasibility problem early."),
            (f"请把{subject}需要付出的时间和直接支出分开。资源有限时，两者可能指向不同的选择。",
             f"For {subject_en}, I would track time separately from direct costs. The tighter limit could change the choice."),
        ]
        zh, en = turns[(index + idx) % len(turns)]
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
            "fallback": True,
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
        f"Discussion round: {round_num}/{total_rounds}\n"
        f"Fixed decision evidence: {json.dumps(round_kpi.get('evidence'), ensure_ascii=False, separators=(',', ':'))}\n"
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
            if len(cen) < 12 or len(cen) > 280 or re.search(r"[\d%％\u4e00-\u9fff]", cen):
                cen = fb["content_en"]
            if len(czh) < 12 or len(czh) > 240 or re.search(r"[\d%％]", czh):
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
                "fallback": czh == fb["content_zh"] or cen == fb["content_en"],
                "content_zh": _smart_clip(czh, 240),
                "content_en": _smart_clip(cen, 280),
            })

        # Fill any missing agents from batch with deterministic fallback
        for ag in batch:
            if ag["agent_id"] not in seen_ids:
                cleaned.append(by_fallback[ag["agent_id"]])
        return cleaned
    except Exception as e:
        logger.warning(f"v2 agent batch R{round_num} LLM failed, using fallback: {type(e).__name__}")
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

    panel_meter = Meter()
    caller = llm_fn if llm_fn is not None else make_default_llm_fn(temperature=0.55, max_tokens=3400, meter=panel_meter)
    used_ids = quant_result.get("used_anchor_ids", [])
    observations = v2_evidence.for_model(world_spec)
    # Each active panel sees the same facts many times. Prefer actual inputs
    # and at most two background observations, never repeat whole series.
    evidence = {
        "metric": {k: value for k, value in (quant_result.get("metric") or {}).items()
                   if not k.startswith("reason_")},
        "constraints": world_spec.get("constraints"),
        "plan_inputs": [{k: v for k, v in p.items() if k not in ("monthly_cashflows", "cohort")}
                        for p in world_spec.get("plans") or []],
        "results": quant_result.get("bars_numeric"),
        "assumptions": quant_result.get("plan_comparison"),
        "observations_context_only": [row for row in observations if row["id"] in used_ids] +
                                     [row for row in observations if row["id"] not in used_ids][:2],
        "used_anchor_ids": used_ids,
        "statistical_estimate": (quant_result.get("statistics") or {}).get("zh"),
        "statistical_headline": quant_result.get("headline_formatted"),
    }
    if quant_result.get("scenario"):
        # Discussion shares the same proxy and bounds as the published report.
        case = quant_result["scenario"]["zh"]
        evidence["conditional_only"] = {k: case[k] for k in ("summary", "action", "stop") if case.get(k)}
        if not case.get("action"):
            evidence["conditional_only"]["cases"] = case["cases"]

    all_actions: List[Dict[str, Any]] = []
    trajectory_rounds: List[Dict[str, Any]] = []
    prev_statements: List[Dict[str, Any]] = []
    post_id_seq = 1
    actions_path = rdir / "04e_actions.jsonl"
    # Fresh file
    actions_path.write_text("", encoding="utf-8")

    rng_round = random.Random(seed + 101)

    for r in range(1, n_rounds + 1):
        if cancel_check:
            cancel_check()

        # Select 8-12 active vocal agents for this round (always diverse across groups)
        if len(vocal_agents) > 10:
            active_this_round = vocal_agents[:6] + rng_round.sample(vocal_agents[6:], min(4, len(vocal_agents) - 6))
        else:
            active_this_round = list(vocal_agents)

        round_kpi = {"round": r, "evidence": evidence}

        # The same evidence and peer context serve all speakers (at most ten).
        # Never retry an incomplete panel. Fill only missing/invalid turns locally.
        round_outputs = _run_agent_batch_llm(
            active_this_round, r, n_rounds, round_kpi, world_spec, prev_statements, caller, seed,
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
                "fallback": act.get("fallback", False),
                "content_zh": act["content_zh"],
                "content_en": act["content_en"],
                "likes": 0,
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
            "metric_num": None,
            "formatted_val": "",
            "turning_point": False,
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
            "message": f"Round {r}/{n_rounds} · {len(round_outputs)} agent exchanges",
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
        "usage": panel_meter.snapshot(),
        "fallback_actions": sum(bool(a.get("fallback")) for a in all_actions),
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
