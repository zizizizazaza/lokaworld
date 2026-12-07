"""
sandbox_engine.py — General Multi-Round Interactive Sandbox Engine.

Covers the three interactive simulation archetypes under one unified round-based loop:
  1. submode="game"    : Dynamic game theory, price/subsidy wars, oligopoly, multi-round negotiation
  2. submode="market"  : Scarce resource matching, auctions/bidding, surge pricing, queueing/congestion
  3. submode="network" : Social network diffusion, viral marketing, PR crisis & KOL sentiment spread

Core principle:
  - LLM plays the strategic actors each round given the exact observed state from round t-1.
  - Strict deterministic Python transition mechanics compute the resulting market shares, profits,
    clearing prices, queue lengths, or graph reach/sentiment. Zero hallucinated statistics.

Pipeline stages (matching pipeline_v2):
  1. analyze_sandbox()      -> intake card (template="sandbox", editable rounds / scale)
  2. build_sandbox_plan()   -> initializes actors, market supply/demand agents, or social graph
  3. run_sandbox_rounds()   -> executes rounds 1..T sequentially with live round_progress emits
  4. aggregate_sandbox()    -> computes final scorecard, trajectories, peaks & turning points
  5. build_sandbox_report() -> Loka-style Markdown report with [[exhibit]] charts + full Appendix
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import random
import re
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
    return int(hashlib.sha256((text or "sandbox").encode("utf-8")).hexdigest()[:8], 16)


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def _exhibit(spec: Dict[str, Any]) -> str:
    return "[[exhibit]]" + json.dumps(spec, ensure_ascii=False) + "[[/exhibit]]"


def _cur_sym(cur: str) -> str:
    return {"CNY": "¥", "RMB": "¥", "USD": "$", "EUR": "€", "GBP": "£"}.get((cur or "CNY").upper(), f"{cur} ")


def _fmt_num(v: float, cur: str = "", money: bool = False) -> str:
    if not math.isfinite(v):
        return "—"
    prefix = _cur_sym(cur) if money else ""
    av = abs(v)
    sign = "-" if v < 0 else ""
    if av >= 1e8:
        return f"{sign}{prefix}{av / 1e8:.2f}亿" if cur in ("CNY", "RMB") else f"{sign}{prefix}{av / 1e6:.1f}M"
    if av >= 1e4:
        return f"{sign}{prefix}{av / 1e4:.1f}万" if cur in ("CNY", "RMB") else f"{sign}{prefix}{av / 1e3:.1f}k"
    if abs(av - round(av)) < 0.05:
        return f"{sign}{prefix}{av:,.0f}"
    return f"{sign}{prefix}{av:,.1f}"


def _extract_int(text: str, patterns: List[str], default: int, lo: int, hi: int) -> int:
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            try:
                return int(_clamp(int(m.group(1)), lo, hi))
            except (ValueError, IndexError):
                pass
    return default


# ────────────────────────────────────────── intake & spec ──

_SANDBOX_SPEC_SYS = """You are a multi-agent simulation architect. Convert the user's question into a clean multi-round interactive sandbox specification in JSON.

Choose the best `submode` (respecting any hint unless clearly wrong):
- "game": Dynamic game theory, price/subsidy war, oligopoly competition, multi-round negotiation.
- "market": Scarce resource matching, auction/bidding, surge pricing, queueing/congestion.
- "network": Social network diffusion, viral marketing, PR crisis & KOL sentiment spread.

Language: match the user's language (Chinese if Chinese, English if English).
`rounds`: integer between 5 and 16 (respect user's requested rounds/days; default 10 for game, 8 for market, 7 for network).

Return ONLY valid JSON:
{
  "submode": "game" | "market" | "network",
  "title": "...",
  "summary": "1-2 sentence objective summary",
  "rounds": 10,
  "round_unit": "轮" | "天" | "Round" | "Day",
  "currency": "CNY" | "USD",
  "actors": [
    {"id": "a1", "name": "...", "role": "...", "strategy_bias": "aggressive|balanced|defensive",
     "initial_price": 30, "unit_cost": 18, "initial_share": 0.55, "cash_reserve": 500000}
  ],
  "subsidy_scenario": {"actor_id": "a2", "round": 3, "subsidy_per_order": 0},
  "market_params": {
    "supply_units": 100,
    "demand_agents": 300,
    "base_price": 100,
    "item_label": "套房/网约车/商品"
  },
  "network_params": {
    "population": 1000,
    "kol_count": 15,
    "initial_exposed": 25,
    "initial_sentiment": -0.45,
    "topic_virality": 0.32
  },
  "limitations": ["...", "..."]
}
For a game, use subsidy_scenario for the user's requested subsidy what-if. If unspecified,
compare the original strategy with the challenger setting subsidy to zero from round 3.
Omit subsidy_scenario for market and network modes."""


def _default_sandbox_spec(question: str, lang: str, submode: str) -> Dict[str, Any]:
    zh = lang == "zh"
    sub = submode if submode in ("game", "market", "network") else "game"
    cur = "CNY" if zh else "USD"
    rounds = _extract_int(
        question,
        [r"(\d+)\s*(?:轮|回合|期|rounds?|turns?)", r"(\d+)\s*(?:天|日|days?)"],
        default=10 if sub == "game" else (8 if sub == "market" else 7),
        lo=3, hi=16,
    )
    round_unit = ("天" if ("天" in question or sub == "network") else "轮") if zh else ("Day" if ("day" in question.lower() or sub == "network") else "Round")

    if sub == "game":
        actors = (
            [
                {"id": "a1", "name": "头部平台 A", "role": "市场领先者，现金储备充足，防守核心份额", "strategy_bias": "balanced",
                 "initial_price": 28.0, "unit_cost": 18.0, "initial_share": 0.58, "cash_reserve": 800000.0},
                {"id": "a2", "name": "挑战平台 B", "role": "激进追赶者，倾向补贴换份额", "strategy_bias": "aggressive",
                 "initial_price": 26.0, "unit_cost": 19.0, "initial_share": 0.42, "cash_reserve": 500000.0},
            ] if zh else [
                {"id": "a1", "name": "Incumbent A", "role": "Market leader defending core share", "strategy_bias": "balanced",
                 "initial_price": 28.0, "unit_cost": 18.0, "initial_share": 0.58, "cash_reserve": 800000.0},
                {"id": "a2", "name": "Challenger B", "role": "Aggressive challenger subsidizing growth", "strategy_bias": "aggressive",
                 "initial_price": 26.0, "unit_cost": 19.0, "initial_share": 0.42, "cash_reserve": 500000.0},
            ]
        )
    elif sub == "market":
        actors = (
            [
                {"id": "m1", "name": "平台定价与调度方", "role": "每轮调整基准价/动态加价倍数以平衡供需与成交率", "strategy_bias": "balanced",
                 "initial_price": 100.0, "unit_cost": 50.0, "initial_share": 0.5, "cash_reserve": 100000.0},
                {"id": "m2", "name": "高紧迫度买家群", "role": "支付意愿高、对稀缺涨价容忍度强", "strategy_bias": "aggressive",
                 "initial_price": 135.0, "unit_cost": 0.0, "initial_share": 0.3, "cash_reserve": 100000.0},
                {"id": "m3", "name": "价格敏感买家群", "role": "超预算即退出排队或转向替代品", "strategy_bias": "defensive",
                 "initial_price": 85.0, "unit_cost": 0.0, "initial_share": 0.7, "cash_reserve": 100000.0},
            ] if zh else [
                {"id": "m1", "name": "Market Operator", "role": "Sets reserve price / surge multiplier each round", "strategy_bias": "balanced",
                 "initial_price": 100.0, "unit_cost": 50.0, "initial_share": 0.5, "cash_reserve": 100000.0},
                {"id": "m2", "name": "High-Urgency Bidders", "role": "High WTP, competes aggressively for scarce supply", "strategy_bias": "aggressive",
                 "initial_price": 135.0, "unit_cost": 0.0, "initial_share": 0.3, "cash_reserve": 100000.0},
                {"id": "m3", "name": "Price-Sensitive Bidders", "role": "Drops out when clearing price exceeds budget", "strategy_bias": "defensive",
                 "initial_price": 85.0, "unit_cost": 0.0, "initial_share": 0.7, "cash_reserve": 100000.0},
            ]
        )
    else:
        actors = (
            [
                {"id": "n1", "name": "当事品牌/公关团队", "role": "决定每轮采取沉默、诚恳致歉、数据澄清或补偿方案", "strategy_bias": "balanced",
                 "initial_price": 0.0, "unit_cost": 0.0, "initial_share": 0.0, "cash_reserve": 100000.0},
                {"id": "n2", "name": "核心 KOL / 大V 群体", "role": "高粉丝杠杆节点，决定是否二次放大或转向缓和", "strategy_bias": "aggressive",
                 "initial_price": 0.0, "unit_cost": 0.0, "initial_share": 0.0, "cash_reserve": 0.0},
            ] if zh else [
                {"id": "n1", "name": "Brand / PR Team", "role": "Decides each round whether to stay silent, clarify, apologize, or compensate", "strategy_bias": "balanced",
                 "initial_price": 0.0, "unit_cost": 0.0, "initial_share": 0.0, "cash_reserve": 100000.0},
                {"id": "n2", "name": "Core KOL Amplifiers", "role": "High-degree hub nodes amplifying or cooling the narrative", "strategy_bias": "aggressive",
                 "initial_price": 0.0, "unit_cost": 0.0, "initial_share": 0.0, "cash_reserve": 0.0},
            ]
        )

    supply_n = _extract_int(question, [r"(\d+)\s*(?:套|辆|个|张|份)?(?:房|房源|网约车|车|票|席位|名额|units?|cars?|homes?)"], 100, 10, 5000)
    demand_n = _extract_int(question, [r"(\d+)\s*(?:名|个|位)?(?:买家|乘客|用户|竞拍者|顾客|buyers?|riders?|bidders?)"], 300, 20, 10000)
    pop_n = _extract_int(question, [r"(\d+)\s*(?:人|名|个)?(?:社交网络|网友|受众|用户|nodes?|users?)"], 1000, 100, 5000)
    neg_hint = any(w in question.lower() for w in ("危机", "负面", "辟谣", "谣言", "差评", "翻车", "crisis", "rumor", "backlash"))

    return {
        "submode": sub,
        "title": question[:38] + ("…" if len(question) > 38 else ""),
        "summary": question[:240],
        "rounds": rounds,
        "round_unit": round_unit,
        "currency": cur,
        "actors": actors,
        "market_params": {
            "supply_units": supply_n,
            "demand_agents": max(demand_n, supply_n + 20),
            "base_price": 100.0,
            "item_label": "稀缺单位" if zh else "Scarce unit",
        },
        "network_params": {
            "population": pop_n,
            "kol_count": max(5, min(30, pop_n // 50)),
            "initial_exposed": max(10, pop_n // 40),
            "initial_sentiment": -0.55 if neg_hint else 0.45,
            "topic_virality": 0.34,
        },
        "limitations": [
            "多轮沙盘基于离散回合与显式结算规则运行，反映关键激励机制下的演化方向，不等同于真实市场精确点预测。"
            if zh else "Discrete-round sandbox captures directional dynamics under explicit clearing/diffusion rules rather than exact point forecasts.",
            "参与方决策依赖每轮公开状态，未纳入突发监管叫停或外部资本注入等黑天鹅事件。"
            if zh else "Actor decisions react to observable round state and exclude exogenous regulatory or macro shocks.",
        ],
    }


def _clean_sandbox_spec(raw: Optional[Dict[str, Any]], question: str, lang: str, submode_hint: Optional[str]) -> Dict[str, Any]:
    hint = submode_hint if submode_hint in ("game", "market", "network") else "game"
    if isinstance(raw, dict) and str(raw.get("submode") or "").lower() in ("game", "market", "network"):
        hint = str(raw["submode"]).lower()
    fb = _default_sandbox_spec(question, lang, hint)
    if not isinstance(raw, dict):
        return fb
    spec = dict(fb)
    spec["submode"] = hint
    for k in ("title", "summary", "round_unit", "currency"):
        if isinstance(raw.get(k), str) and raw[k].strip():
            spec[k] = raw[k].strip()[:240]
    try:
        spec["rounds"] = int(_clamp(round(float(raw.get("rounds", fb["rounds"]))), 3, 16))
    except (TypeError, ValueError):
        pass
    if isinstance(raw.get("actors"), list) and len(raw["actors"]) >= 2:
        cleaned_actors = []
        actor_ids = set()
        for i, a in enumerate(raw["actors"][:4]):
            if not isinstance(a, dict) or not str(a.get("name") or "").strip():
                continue
            def _f(k: str, d: float) -> float:
                try:
                    v = float(a.get(k, d))
                    return v if math.isfinite(v) else d
                except (TypeError, ValueError):
                    return d
            bias = str(a.get("strategy_bias") or "balanced").lower()
            if bias not in ("aggressive", "balanced", "defensive"):
                bias = "balanced"
            actor_id = str(a.get("id") or f"a{i + 1}").strip()[:16] or f"a{i + 1}"
            if actor_id in actor_ids:
                actor_id = f"{actor_id[:12]}_{i + 1}"
                while actor_id in actor_ids:
                    actor_id = f"_{actor_id}"
            actor_ids.add(actor_id)
            cleaned_actors.append({
                "id": actor_id,
                "name": str(a["name"]).strip()[:30],
                "role": str(a.get("role") or "").strip()[:120],
                "strategy_bias": bias,
                "initial_price": max(1.0, _f("initial_price", 28.0)),
                "unit_cost": max(0.0, _f("unit_cost", 18.0)),
                "initial_share": _clamp(_f("initial_share", 1.0 / max(2, len(raw["actors"]))), 0.05, 0.90),
                "cash_reserve": max(1000.0, _f("cash_reserve", 500000.0)),
            })
        if len(cleaned_actors) >= 2:
            if spec["submode"] == "game":
                tot_s = sum(x["initial_share"] for x in cleaned_actors)
                for x in cleaned_actors:
                    x["initial_share"] = round(x["initial_share"] / tot_s, 4)
            spec["actors"] = cleaned_actors
    if isinstance(raw.get("market_params"), dict):
        mp = dict(fb["market_params"])
        rmp = raw["market_params"]
        for k, lo, hi in (("supply_units", 10, 5000), ("demand_agents", 20, 10000)):
            try:
                mp[k] = int(_clamp(round(float(rmp.get(k, mp[k]))), lo, hi))
            except (TypeError, ValueError):
                pass
        try:
            bp = float(rmp.get("base_price", mp["base_price"]))
            if bp > 0:
                mp["base_price"] = bp
        except (TypeError, ValueError):
            pass
        if isinstance(rmp.get("item_label"), str) and rmp["item_label"].strip():
            mp["item_label"] = rmp["item_label"].strip()[:32]
        spec["market_params"] = mp
    if isinstance(raw.get("network_params"), dict):
        np_ = dict(fb["network_params"])
        rnp = raw["network_params"]
        for k, lo, hi in (("population", 100, 5000), ("kol_count", 3, 50), ("initial_exposed", 5, 500)):
            try:
                np_[k] = int(_clamp(round(float(rnp.get(k, np_[k]))), lo, hi))
            except (TypeError, ValueError):
                pass
        try:
            np_["initial_sentiment"] = round(_clamp(float(rnp.get("initial_sentiment", np_["initial_sentiment"])), -1.0, 1.0), 2)
        except (TypeError, ValueError):
            pass
        try:
            np_["topic_virality"] = round(_clamp(float(rnp.get("topic_virality", np_["topic_virality"])), 0.10, 0.75), 2)
        except (TypeError, ValueError):
            pass
        spec["network_params"] = np_
    if isinstance(raw.get("limitations"), list):
        lims = [str(x).strip()[:180] for x in raw["limitations"] if str(x).strip()][:4]
        if lims:
            spec["limitations"] = lims
    return spec


def _subsidy_scenario(spec, raw, question):
    raw = raw if isinstance(raw, dict) else {}
    actors = spec["actors"]
    default_actor = min(actors, key=lambda a: (a["strategy_bias"] != "aggressive", a["initial_share"]))
    requested_actor = next((a for a in actors if a["id"] == raw.get("actor_id")), default_actor)
    default_round = _extract_int(question, [r"第\s*(\d+)\s*轮", r"\bround\s+(\d+)"], 3, 1, spec["rounds"])
    try:
        fork_round = int(_clamp(round(float(raw.get("round", default_round))), 1, spec["rounds"]))
        subsidy = float(raw.get("subsidy_per_order", 0))
        subsidy = round(_clamp(subsidy, 0, 10000), 2) if math.isfinite(subsidy) else 0.0
    except (ValueError, TypeError, OverflowError):
        fork_round, subsidy = default_round, 0.0
    return {"actor_id": requested_actor["id"], "round": fork_round, "subsidy_per_order": subsidy}


def _sandbox_card_from_spec(spec: Dict[str, Any], lang: str, router_meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    zh = lang == "zh"
    sub = spec["submode"]
    inputs: List[Dict[str, Any]] = [
        {"id": "rounds", "label": f"推演总{spec['round_unit']}数" if zh else f"Total {spec['round_unit']}s",
         "value": spec["rounds"], "unit": "count", "stated": True},
    ]
    if sub == "game":
        scenario = spec.get("subsidy_scenario")
        if scenario:
            actor = next(a["name"] for a in spec["actors"] if a["id"] == scenario["actor_id"])
            inputs += [
                {"id": "scenario_round", "label": "补贴分支起始轮" if zh else "Subsidy scenario starts at round",
                 "value": scenario["round"], "unit": "count", "stated": True},
                {"id": "scenario_subsidy", "label": f"{actor} 分支单笔补贴" if zh else f"{actor} scenario subsidy per order",
                 "value": scenario["subsidy_per_order"], "unit": "money", "stated": True},
            ]
    elif sub == "market":
        mp = spec["market_params"]
        inputs.append({"id": "supply_units", "label": "供给总量" if zh else "Supply units", "value": mp["supply_units"], "unit": "count", "stated": True})
        inputs.append({"id": "demand_agents", "label": "需求方人数" if zh else "Demand agents", "value": mp["demand_agents"], "unit": "count", "stated": True})
    elif sub == "network":
        np_ = spec["network_params"]
        inputs.append({"id": "population", "label": "网络节点总数" if zh else "Network population", "value": np_["population"], "unit": "count", "stated": True})
        inputs.append({"id": "kol_count", "label": "核心 KOL 节点数" if zh else "Core KOL hubs", "value": np_["kol_count"], "unit": "count", "stated": True})

    opts = [{"id": a["id"], "label": a["name"]} for a in spec["actors"][:4]]
    return {
        "kind": "decision",
        "template": "sandbox",
        "lang": lang,
        "summary": spec["summary"],
        "currency": spec["currency"],
        "horizon_years": None,
        "options": opts,
        "inputs": inputs,
        "dimensions": [
            {"id": "equilibrium", "label": "最终均衡与格局" if zh else "Final equilibrium", "kind": "measure", "weight": 5, "better": "higher"},
        ],
        "variants": [],
        "missing": [],
        "thin": False,
        "weights_confirmed": True,
        "sandbox": spec,
        "router_meta": router_meta or {"mode": "sandbox", "submode": sub, "confidence": 0.9, "source": "router"},
        "sim": {"agents": len(spec["actors"]), "rounds": spec["rounds"],
                "storylines": 2 if spec.get("subsidy_scenario") else 1, "models": 1},
    }


def analyze_sandbox(
    question: str,
    complete_fn: Optional[CompleteFn] = None,
    *,
    submode_hint: Optional[str] = None,
    router_meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    lang = pf.detect_lang(question)
    raw = None
    if complete_fn is not None:
        try:
            hint_txt = f"\nSuggested submode: {submode_hint}" if submode_hint else ""
            raw = _parse_json(complete_fn(_SANDBOX_SPEC_SYS, f"Question:\n{question}{hint_txt}\n\nDesign the sandbox JSON."))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"sandbox_engine.analyze_sandbox LLM failed: {e}")
    spec = _clean_sandbox_spec(raw, question, lang, submode_hint)
    if spec["submode"] == "game":
        scenario = raw.get("subsidy_scenario") if isinstance(raw, dict) else None
        spec["subsidy_scenario"] = _subsidy_scenario(spec, scenario, question)
    rm = dict(router_meta or {"mode": "sandbox", "confidence": 0.9, "source": "router"})
    rm["submode"] = spec["submode"]
    return _sandbox_card_from_spec(spec, lang, router_meta=rm)


def normalize_sandbox_card(card: Dict[str, Any], question: str) -> Dict[str, Any]:
    lang = card.get("lang") or pf.detect_lang(question)
    rm = card.get("router_meta") or {}
    raw = card.get("sandbox") or {}
    spec = _clean_sandbox_spec(raw, question, lang, rm.get("submode"))
    scenario = dict(raw.get("subsidy_scenario") or {}) if isinstance(raw, dict) and isinstance(raw.get("subsidy_scenario"), dict) else {}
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
        if iid == "rounds":
            spec["rounds"] = int(_clamp(round(fv), 5, 16))
        elif iid == "scenario_round":
            scenario["round"] = fv
        elif iid == "scenario_subsidy":
            scenario["subsidy_per_order"] = fv
        elif iid == "supply_units":
            spec["market_params"]["supply_units"] = int(_clamp(round(fv), 10, 5000))
        elif iid == "demand_agents":
            spec["market_params"]["demand_agents"] = int(_clamp(round(fv), 20, 10000))
        elif iid == "population":
            spec["network_params"]["population"] = int(_clamp(round(fv), 100, 5000))
        elif iid == "kol_count":
            spec["network_params"]["kol_count"] = int(_clamp(round(fv), 3, 50))
    if spec["submode"] == "game":
        spec["subsidy_scenario"] = _subsidy_scenario(spec, scenario, question)
    return _sandbox_card_from_spec(spec, lang, router_meta=rm)


# ────────────────────────────────────────── world initialization ──

def build_sandbox_plan(question: str, intake: Dict[str, Any], world: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    lang = intake.get("lang") or pf.detect_lang(question)
    spec = intake["sandbox"]
    sub = spec["submode"]
    if sub == "game" and not spec.get("subsidy_scenario"):
        spec = {**spec, "subsidy_scenario": _subsidy_scenario(spec, None, question)}
    seed = _seed_from(question + "|" + sub + "|" + str(spec["rounds"]))
    rng = random.Random(seed)

    world_init: Dict[str, Any] = {"submode": sub, "seed": seed}
    if sub == "game":
        # Total demand volume per round scaled so profit numbers are intuitive
        market_volume = 10000.0
        actors_state = []
        for a in spec["actors"]:
            actors_state.append({
                "id": a["id"],
                "name": a["name"],
                "role": a["role"],
                "strategy_bias": a["strategy_bias"],
                "price": float(a["initial_price"]),
                "subsidy": 0.0,
                "unit_cost": float(a["unit_cost"]),
                "share": float(a["initial_share"]),
                "cash_reserve": float(a["cash_reserve"]),
                "cumulative_profit": 0.0,
            })
        world_init["market_volume"] = market_volume
        world_init["actors_state"] = actors_state

    elif sub == "market":
        mp = spec["market_params"]
        supply = int(mp["supply_units"])
        demand_n = int(mp["demand_agents"])
        bp = float(mp["base_price"])
        # Generate heterogeneous demand reservation prices (log-normal-ish around base_price)
        buyers = []
        for i in range(demand_n):
            high_urg = rng.random() < 0.30
            wtp = bp * (rng.uniform(1.15, 1.75) if high_urg else rng.uniform(0.60, 1.20))
            buyers.append({"id": i + 1, "wtp": round(wtp, 2), "urgent": high_urg})
        world_init["supply_units"] = supply
        world_init["demand_agents"] = buyers
        world_init["base_price"] = bp

    else:  # network
        np_ = spec["network_params"]
        pop = int(np_["population"])
        kols = int(np_["kol_count"])
        init_exp = min(pop, int(np_["initial_exposed"]))
        # Degree/influence weights for KOLs vs regular nodes
        world_init["population"] = pop
        world_init["kol_count"] = kols
        world_init["initial_exposed"] = init_exp
        world_init["initial_sentiment"] = float(np_["initial_sentiment"])
        world_init["topic_virality"] = float(np_["topic_virality"])

    return {
        "seed": seed,
        "lang": lang,
        "spec": spec,
        "world_init": world_init,
    }


# ────────────────────────────────────────── round-by-round execution ──

def _llm_round_decisions(
    sub: str,
    r_idx: int,
    total_r: int,
    state_summary: str,
    actors: List[Dict[str, Any]],
    complete_fn: Optional[CompleteFn],
    lang: str,
) -> Tuple[Dict[str, Dict[str, Any]], bool]:
    """Ask LLM for concrete strategic moves for this round; return (decisions_by_actor_id, llm_ok)."""
    if complete_fn is None:
        return {}, False
    zh = lang == "zh"
    if sub == "game":
        schema = (
            '{"moves": [{"id": "a1", "action": "cut_price|subsidize|hold|raise_price", '
            '"price_delta_pct": 0, "subsidy_per_order": 0, "rationale": "reason", '
            '"reply_to_actor_id": "optional prior-round opponent id", "reply": "optional response to their move"}]}'
        )
    elif sub == "market":
        schema = (
            '{"moves": [{"id": "m1", "action": "raise_price|hold|discount|expand_supply|bid_up|wait", '
            '"price_multiplier": 0.80到1.60, "rationale": "一句简短理由", '
            '"reply_to_actor_id": "可选：回应上一轮另一参与方id", "reply": "可选：对其动作的回应"}]}'
        )
    else:
        schema = (
            '{"moves": [{"id": "n1", "action": "silent|apologize|clarify|compensate|boost_positive|amplify|skeptical", '
            '"sentiment_shift": -0.25到+0.30, "virality_mult": 0.60到1.50, "rationale": "一句简短理由", '
            '"reply_to_actor_id": "可选：回应上一轮另一参与方id", "reply": "可选：对其表态的回应"}]}'
        )
    sys_p = (
        f"你是多轮交互沙盘模拟器的决策引擎（第 {r_idx}/{total_r} 回合）。"
        "请严格根据上一回合的真实局势、各自现金流/份额/出价/舆情压力，为**每一个列出的参与方**各自做出有策略逻辑的下一步行动。"
        f"只返回 JSON：{schema}"
        if zh else
        f"You are a multi-round sandbox decision engine (Round {r_idx}/{total_r}). "
        "Choose realistic strategic moves for EVERY listed actor based on the observed prior round state. "
        f"Return ONLY JSON: {schema}"
    )
    actors_txt = "\n".join(f"- {a['id']} ({a['name']}): {a['role']} [bias={a.get('strategy_bias', 'balanced')}]" for a in actors)
    user_p = f"Current State:\n{state_summary}\n\nActors:\n{actors_txt}\n\nOutput round {r_idx} moves JSON for ALL actors."
    if r_idx > 1:
        user_p += " When an actor reacts to another actor's previous-round move, include `reply_to_actor_id` and a concise `reply`."
    try:
        parsed = _parse_json(complete_fn(sys_p, user_p))
        if isinstance(parsed, dict) and isinstance(parsed.get("moves"), list):
            out = {}
            for m in parsed["moves"]:
                if isinstance(m, dict) and m.get("id"):
                    out[str(m["id"])] = m
            if out:
                return out, True
    except Exception as e:  # noqa: BLE001
        logger.warning(f"sandbox round {r_idx} LLM failed: {e}")
    return {}, False


def _game_snapshot(actors, round_profit):
    return {
        a["id"]: {"name": a["name"], "price": a["price"], "subsidy": a["subsidy"],
                  "share": a["share"], "round_profit": round_profit.get(a["id"], 0.0),
                  "cum_profit": a["cumulative_profit"], "cash": a["cash_reserve"]}
        for a in actors
    }


def _settle_game_round(actors, moves, volume):
    for actor, move in zip(actors, moves):
        actor["price"], actor["subsidy"] = move["price"], move["subsidy"]
    prices = [a["price"] - a["subsidy"] for a in actors]
    # Center at the lowest effective price to keep exp bounded for large prices.
    min_price = min(prices)
    utilities = [math.exp(-0.18 * (price - min_price)) * (0.7 + 0.6 * a["share"])
                 for price, a in zip(prices, actors)]
    total = sum(utilities)
    profit = {}
    for actor, price, utility in zip(actors, prices, utilities):
        actor["share"] = round(0.45 * actor["share"] + 0.55 * utility / total, 4)
        earned = round(volume * actor["share"] * (price - actor["unit_cost"]), 1)
        actor["cumulative_profit"] = round(actor["cumulative_profit"] + earned, 1)
        actor["cash_reserve"] = round(actor["cash_reserve"] + earned, 1)
        profit[actor["id"]] = earned
    return _game_snapshot(actors, profit)


def _fallback_game_move(actor, r, total_r, zh):
    if actor["cash_reserve"] < 150000:
        return "raise_price", 0.05, 0.0, "现金流承压，停止补贴并回调定价" if zh else "Cash pressure: stop subsidies and raise price"
    if actor["strategy_bias"] == "aggressive" and r <= total_r // 2:
        return "subsidize", -0.04, 2.5, "前期加大补贴抢占市场份额" if zh else "Early-round subsidy push to gain share"
    if actor["share"] < 0.45:
        return "cut_price", -0.03, 1.0, "份额偏低，小幅降价防守" if zh else "Defend share with mild price cut"
    return "hold", 0.01, 0.5, "维持价格带，注重单均利润" if zh else "Hold price band to protect margin"


def _game_move(actor, model_move, previous, intervention, r, total_r, zh):
    dp = subsidy = None
    if model_move:
        try:
            dp = float(model_move.get("price_delta_pct") or 0)
            subsidy = float(model_move.get("subsidy_per_order") or 0)
        except (TypeError, ValueError):
            pass
    if dp is not None and subsidy is not None and math.isfinite(dp) and math.isfinite(subsidy):
        action = str(model_move.get("action") or "hold").strip()[:32]
        rationale = str(model_move.get("rationale") or action).strip()[:200]
        source = "ai"
    else:
        action, dp, subsidy, rationale = _fallback_game_move(actor, r, total_r, zh)
        source = "rule"

    reply_to = model_move.get("reply_to_actor_id") if source == "ai" else None
    reply = model_move.get("reply") if source == "ai" else None
    price = max(actor["unit_cost"] * 0.6, round(actor["price"] * (1 + _clamp(dp, -0.15, 0.12)), 2))
    subsidy = round(_clamp(subsidy, 0, actor["price"] * 0.35), 2)
    move = {"id": actor["id"], "name": actor["name"], "action": action, "price": price,
            "subsidy": subsidy, "rationale": rationale, "source": source}
    if intervention and actor["id"] == intervention["actor_id"]:
        move.update(action="set_subsidy", subsidy=intervention["subsidy_per_order"], source="scenario",
                    rationale="此分支按设定执行单笔补贴。" if zh else "This scenario sets the subsidy per order.")
    elif isinstance(reply_to, str) and reply_to != actor["id"] and reply_to in previous and isinstance(reply, str) and reply.strip():
        move.update(reply_to_actor_id=reply_to, reply=reply.strip()[:300])
    return move


def _run_game_path(plan, complete_fn, *, prefix=(), intervention=None, progress=None, cancel_check=None):
    spec, lang = plan["spec"], plan["lang"]
    wi = plan["world_init"]
    actors = [dict(a) for a in wi["actors_state"]]
    history = list(prefix) or [{"round": 0, "metrics": _game_snapshot(actors, {}), "moves": []}]
    if prefix:
        for actor in actors:
            saved = history[-1]["metrics"][actor["id"]]
            actor.update(price=saved["price"], subsidy=saved["subsidy"], share=saved["share"],
                         cash_reserve=saved["cash"], cumulative_profit=saved["cum_profit"])
    for r in range(history[-1]["round"] + 1, spec["rounds"] + 1):
        if cancel_check:
            cancel_check()
        previous = {move["id"]: move for move in history[-1]["moves"]}
        lines = []
        for actor in actors:
            last = previous.get(actor["id"])
            lines.append(f"{actor['id']} ({actor['name']}): price={actor['price']:.2f}, subsidy={actor['subsidy']:.2f}, "
                         f"share={_pct(actor['share'])}, cash={actor['cash_reserve']:.1f}, "
                         f"previous action={last['action'] if last else 'none'}")
        if intervention:
            lines.append(f"Scenario condition: from round {intervention['round']}, "
                         f"{intervention['actor_id']} must use subsidy {intervention['subsidy_per_order']} per order.")
        proposals, _ = _llm_round_decisions("game", r, spec["rounds"], "\n".join(lines), actors, complete_fn, lang)
        moves = [_game_move(a, proposals.get(a["id"]), previous, intervention, r, spec["rounds"], lang == "zh")
                 for a in actors]
        history.append({"round": r, "metrics": _settle_game_round(actors, moves, wi["market_volume"]), "moves": moves})
        if progress:
            progress(history[-1])
    return history


_KOL_ARCHETYPES_ZH = (
    ("消费评测大V", "垂直品类深度测评博主，擅长拆解产品原料与品控细节"),
    ("行业财经评论员", "聚焦消费品牌商业模式与公关应对的专栏作者"),
    ("维权曝光博主", "高互动消费者权益监督账号，对售后与致歉诚意极度敏感"),
    ("热点追踪自媒体", "泛娱乐与社会热点快讯大号，擅长二次剪辑与话题放大"),
    ("生活方式达人", "中产家庭生活与好物分享博主，粉丝粘性高、口碑转化强"),
    ("品质成分党KOL", "专注检测报告与成分科普的技术流博主，观点具强背书力"),
    ("渠道供应链观察员", "熟悉线下经销与电商渠道动态的行业内部观察账号"),
    ("社群团购主理人", "覆盖多个高活跃消费社群的团长型节点，直接影响复购"),
    ("职场与商业观察者", "关注企业治理与危机公关复盘的知乎/公众号长文作者"),
    ("短视频剧情博主", "以情景吐槽见长的泛流量创作者，易触发下沉市场二次裂变"),
)

_KOL_ARCHETYPES_EN = (
    ("Consumer Reviewer", "Deep-dive product tester scrutinizing quality and supply-chain claims"),
    ("Industry Columnist", "Covers brand strategy, crisis playbook execution, and market trust"),
    ("Watchdog Creator", "High-engagement consumer advocate focused on accountability and remedies"),
    ("Viral News Curator", "Fast-moving social aggregator driving cross-platform repost waves"),
    ("Lifestyle Creator", "High-trust everyday creator whose audience responds to peer sentiment"),
    ("Technical Analyst", "Fact-checks test reports and official statements with high credibility"),
    ("Channel Insider", "Tracks retail, distributor, and marketplace reactions on the ground"),
    ("Community Organizer", "Leads high-intent buyer groups where churn spreads rapidly"),
    ("Brand Strategist", "Dissects corporate apologies and reputation recovery timelines"),
    ("Short-Form Commentator", "Turns breaking brand news into high-share commentary clips"),
)

_USER_PERSONAS_ZH = (
    ("高频社交活跃用户", "习惯第一时间转发热点并在评论区表态的活跃节点"),
    ("品牌历史复购老客", "曾多次购买该品牌产品，对官方后续补偿方案高度关注"),
    ("理性核实型读者", "会对比多方信源与官方公告，待事实明朗后再决定立场"),
    ("价格敏感观望客", "更关注竞品替代与性价比，负面舆情易触发转向竞品"),
    ("社群讨论转发者", "常把热门话题转发至微信群/朋友圈，推动圈层二次扩散"),
    ("泛流量围观路人", "受头部 KOL 推送触达，情绪易随主流舆论风向波动"),
)

_USER_PERSONAS_EN = (
    ("High-Frequency Sharer", "Quickly amplifies trending posts and shapes comment-section tone"),
    ("Repeat Brand Customer", "Existing buyer watching official remedies and apology sincerity"),
    ("Fact-Checking Reader", "Cross-checks official statements before committing to a stance"),
    ("Price-Sensitive Switcher", "Open to switching to rivals if trust erodes further"),
    ("Private-Group Forwarder", "Shares viral threads into peer chats, fueling second-wave reach"),
    ("Casual Feed Bystander", "Exposed via KOL feeds; sentiment tracks prevailing consensus"),
)

_GAME_COHORTS_ZH = (
    ("价格敏感型客群", "对补贴和券后价高度敏感，哪家到手价低即立刻切换平台", "高弹性 · 占比 ~28%"),
    ("高频刚需通勤/上班族", "工作日稳定下单，看重配送履约时效与基础价格带平衡", "中弹性 · 占比 ~24%"),
    ("平台会员忠诚老客", "已购年卡/省钱包，存在一定迁移门槛，除非价差持续扩大", "低弹性 · 占比 ~18%"),
    ("补贴驱动薅羊毛群体", "仅在大幅补贴期活跃下单，停补后迅速流失回流", "极高弹性 · 占比 ~14%"),
    ("品质与服务优先客群", "关注商家供给质量与售后体验，对小幅涨价容忍度较高", "低弹性 · 占比 ~10%"),
    ("多平台比价摇摆客", "下单前必比价，对每轮调价与限时券动作反应最迅速", "高弹性 · 占比 ~6%"),
)

_GAME_COHORTS_EN = (
    ("Price-Sensitive Switchers", "Immediately migrates to whichever competitor offers the lowest net price", "High elasticity · ~28%"),
    ("High-Frequency Commuters", "Orders reliably each cycle; balances fulfillment speed with fair pricing", "Medium elasticity · ~24%"),
    ("Loyalty-Pass Subscribers", "Anchored by existing memberships unless price gap persists across rounds", "Low elasticity · ~18%"),
    ("Subsidy-Driven Hunters", "Spikes order volume during heavy promos and churns once subsidies end", "Very high elasticity · ~14%"),
    ("Quality-First Customers", "Prioritizes selection and reliability; tolerates modest price increases", "Low elasticity · ~10%"),
    ("Multi-App Comparison Shoppers", "Compares net checkout price every round and reacts fastest to cuts", "High elasticity · ~6%"),
)


def _fmt_reach_compact(n: int, zh: bool) -> str:
    if zh:
        return f"{n / 10000:.1f}万粉丝" if n >= 10000 else f"{n:,}粉丝"
    return f"{n / 1000:.1f}K reach" if n >= 1000 else f"{n:,} reach"


def _sandbox_record(spec, world_init=None, lang: str = "zh", history=None):
    zh = lang == "zh"
    record = ScenarioRecord()
    cur = spec["currency"]
    sub = spec["submode"]
    wi = world_init or {}
    hist = history or []
    final_metrics = (hist[-1].get("metrics") if hist else None) or {}
    seed = int(wi.get("seed") or _seed_from(f"{spec.get('title', '')}|{sub}|{spec.get('rounds', 6)}"))
    rng = random.Random(seed + 907)

    core_group = ("核心博弈方" if sub == "game" else "核心策略阵营") if zh else (
        "Strategic Competitors" if sub == "game" else "Strategic Factions"
    )
    for idx, actor in enumerate(spec["actors"]):
        fields = []
        tags = []
        if sub == "game":
            money = lambda v: _fmt_num(v, cur, True)
            fields = [
                ["起始定价" if zh else "Starting price", money(actor["initial_price"])],
                ["初始份额" if zh else "Initial share", _pct(actor["initial_share"])],
                ["现金储备" if zh else "Cash reserve", money(actor["cash_reserve"])],
            ]
            tags = [f"{label} {value}" for label, value in fields]
            actor_type = "战略竞争方" if zh else "Strategic Competitor"
        elif sub == "network":
            pop = int(wi.get("population") or spec.get("network_params", {}).get("population", 0))
            kols = int(wi.get("kol_count") or spec.get("network_params", {}).get("kol_count", 0))
            if idx == 0:
                scope_val = "官方应对中枢" if zh else "Official response hub"
            elif idx == 1 and kols > 0:
                scope_val = f"代表 {kols} 个核心 KOL" if zh else f"Represents {kols} KOL hubs"
            else:
                scope_val = f"覆盖 {pop:,} 人网络" if (zh and pop) else (f"Covers {pop:,} nodes" if pop else ("决策阵营" if zh else "Faction"))
            fields = [
                ["阵营定位" if zh else "Faction scope", scope_val],
                ["策略倾向" if zh else "Strategy bias", str(actor.get("strategy_bias") or "balanced")],
            ]
            tags = [scope_val, "AI 实时决策" if zh else "Live AI actor"]
            actor_type = "核心决策方" if zh else "Strategic Actor"
        else:  # market
            supply = int(wi.get("supply_units") or spec.get("market_params", {}).get("supply_units", 0))
            demand = int(wi.get("demand_agents") and len(wi["demand_agents"]) or spec.get("market_params", {}).get("demand_agents", 0))
            is_supply_actor = bool(re.search(r"(供给|卖方|开发商|平台|调度|主办|房东|运营商|supply|seller|platform|operator|host)", f"{actor.get('name', '')} {actor.get('role', '')}", re.I))
            scope_val = (
                (f"供给池 {supply:,} 单位" if is_supply_actor else f"需求池 {demand:,} 买家")
                if zh else (f"Supply {supply:,} units" if is_supply_actor else f"Demand {demand:,} buyers")
            )
            fields = [
                ["市场角色" if zh else "Market scope", scope_val],
                ["策略倾向" if zh else "Strategy bias", str(actor.get("strategy_bias") or "balanced")],
            ]
            tags = [scope_val, "AI 实时决策" if zh else "Live AI actor"]
            actor_type = "核心决策方" if zh else "Strategic Actor"

        record.participant(
            f"sandbox:{actor['id']}",
            actor["name"],
            actor_type,
            actor["role"],
            group=core_group,
            profile={
                "is_core": True,
                "fields": fields,
                "tags": tags,
                "bioTitle": "场景策略角色" if zh else "Scenario role",
            },
        )

    if sub == "game":
        cohorts = _GAME_COHORTS_ZH if zh else _GAME_COHORTS_EN
        cohort_group = "市场消费分层" if zh else "Demand Cohorts"
        vol = int(wi.get("market_volume") or 10000)
        for i, (cname, cbio, celast) in enumerate(cohorts, start=1):
            record.participant(
                f"cohort:{i}",
                cname,
                "消费客群" if zh else "Demand Cohort",
                cbio,
                group=cohort_group,
                profile={
                    "fields": [
                        ["价格弹性与占比" if zh else "Elasticity & weight", celast],
                        ["所属需求池" if zh else "Demand pool", f"{vol:,}"],
                    ],
                    "tags": [celast, "需求响应层" if zh else "Demand response"],
                    "bioTitle": "消费分层画像" if zh else "Demand cohort",
                },
            )

    elif sub == "market":
        buyers = wi.get("demand_agents") or []
        final_clear = float(final_metrics.get("clearing_price") or wi.get("base_price") or spec.get("market_params", {}).get("base_price", 0))
        shown = buyers[:1000]
        for b in shown:
            urg = bool(b.get("urgent"))
            wtp = float(b.get("wtp", 0))
            matched = final_clear > 0 and wtp >= final_clear
            tier = ("高紧迫度买家" if urg else "价格敏感买家") if zh else ("High-urgency bidder" if urg else "Price-sensitive bidder")
            status_tag = ("已出清成交" if matched else "高于预算观望") if zh else ("Cleared / Matched" if matched else "Priced out / Waiting")
            wtp_s = _fmt_num(wtp, cur, True)
            name = f"{'高急迫买家' if urg else '理性竞价买家'} #{b['id']:03d}" if zh else f"{'Urgent' if urg else 'Value'} Bidder #{b['id']:03d}"
            bio = (
                f"{tier}，最高心理保留价 {wtp_s}；面对末轮出清价 {_fmt_num(final_clear, cur, True)} 处于「{status_tag}」状态。"
                if zh else
                f"{tier} with reservation price {wtp_s}; {status_tag.lower()} at final clearing price {_fmt_num(final_clear, cur, True)}."
            )
            fields = [
                ["心理保留价 (WTP)" if zh else "Reservation price", wtp_s],
                ["买家梯队" if zh else "Bidder tier", tier],
                ["末轮撮合状态" if zh else "Final status", status_tag],
            ]
            record.participant(
                f"buyer:{b['id']}",
                name,
                "虚拟买家" if zh else "Virtual Bidder",
                bio,
                group=tier,
                profile={
                    "fields": fields,
                    "tags": [f"保留价 {wtp_s}" if zh else f"WTP {wtp_s}", status_tag],
                    "bioTitle": "虚拟买家画像" if zh else "Bidder profile",
                },
            )

    elif sub == "network":
        pop = int(wi.get("population") or spec.get("network_params", {}).get("population", 0))
        kols = int(wi.get("kol_count") or spec.get("network_params", {}).get("kol_count", 0))
        init_exp = int(wi.get("initial_exposed") or spec.get("network_params", {}).get("initial_exposed", 0))
        final_sent = float(final_metrics.get("sentiment", wi.get("initial_sentiment", -0.2)))
        final_reach = float(final_metrics.get("reach_rate", 0.75))

        kol_pool = _KOL_ARCHETYPES_ZH if zh else _KOL_ARCHETYPES_EN
        kol_group = "核心 KOL 节点" if zh else "Core KOL Hubs"
        for i in range(1, min(kols, 30) + 1):
            arch_name, arch_desc = kol_pool[(i - 1) % len(kol_pool)]
            # Power-law simulated follower/degree weight proportional to network scale
            base_fans = int(round((380000 / (i ** 0.62)) * max(0.4, min(2.5, pop / 1000.0)) * rng.uniform(0.85, 1.18)))
            reach_lbl = _fmt_reach_compact(max(5000, base_fans), zh)
            tier_lbl = (
                ("头部枢纽" if i <= max(3, kols // 5) else ("腰部放大节点" if i <= max(8, (kols * 3) // 5) else "垂类意见节点"))
                if zh else
                ("Top Hub" if i <= max(3, kols // 5) else ("Mid-Tier Amplifier" if i <= max(8, (kols * 3) // 5) else "Niche Voice"))
            )
            r_stance = rng.random()
            if final_sent < -0.15:
                stance = (
                    ("质疑转发" if r_stance < 0.55 else ("要求官方整改" if r_stance < 0.85 else "理性观望"))
                    if zh else
                    ("Critical amplification" if r_stance < 0.55 else ("Demanding remedy" if r_stance < 0.85 else "Cautious watch"))
                )
            elif final_sent < 0.10:
                stance = (
                    ("审慎评估" if r_stance < 0.50 else ("追问细节" if r_stance < 0.80 else "认可诚意"))
                    if zh else
                    ("Cautious review" if r_stance < 0.50 else ("Probing details" if r_stance < 0.80 else "Accepting apology"))
                )
            else:
                stance = (
                    ("正向背书" if r_stance < 0.60 else ("二次口碑扩散" if r_stance < 0.88 else "理性点评"))
                    if zh else
                    ("Positive endorsement" if r_stance < 0.60 else ("Organic boost" if r_stance < 0.88 else "Balanced take"))
                )
            name = f"{arch_name} #{i:02d}"
            bio = f"{arch_desc}（{tier_lbl}，影响半径约 {reach_lbl}）。" if zh else f"{arch_desc} ({tier_lbl}, ~{reach_lbl})."
            record.participant(
                f"kol:{i}",
                name,
                "核心 KOL" if zh else "KOL Hub",
                bio,
                group=kol_group,
                profile={
                    "fields": [
                        ["枢纽层级" if zh else "Hub tier", tier_lbl],
                        ["估算触达半径" if zh else "Estimated reach", reach_lbl],
                        ["末轮舆论倾向" if zh else "Final stance", stance],
                    ],
                    "tags": [tier_lbl, reach_lbl, stance],
                    "bioTitle": "核心 KOL 节点画像" if zh else "KOL hub profile",
                },
            )

        sample_users = min(max(0, pop - kols), 80)
        user_pool = _USER_PERSONAS_ZH if zh else _USER_PERSONAS_EN
        seed_sample = min(sample_users, max(3, int(round(sample_users * min(0.30, max(0.05, init_exp / max(1, pop)))))))
        reached_sample = min(sample_users, max(seed_sample, int(round(sample_users * max(0.25, min(0.95, final_reach))))))
        for i in range(1, sample_users + 1):
            pname, pdesc = user_pool[(i - 1) % len(user_pool)]
            if i <= seed_sample:
                wave_group = "首批触达节点" if zh else "Seed Exposed"
                wave_tag = "第 1 波触达" if zh else "Wave 1 · Seed"
            elif i <= reached_sample:
                wave_group = "二次扩散受众" if zh else "Secondary Reach"
                wave_tag = "KOL 联动触达" if zh else "KOL-driven reach"
            else:
                wave_group = "潜伏观望节点" if zh else "Unexposed / Quiet"
                wave_tag = "未触达/静默" if zh else "Quiet / Unexposed"
            name = f"{pname} #{i:03d}"
            bio = f"{pdesc}；在 {pop:,} 人社交网络中属于「{wave_group}」。" if zh else f"{pdesc}; classified under {wave_group} in the {pop:,}-node graph."
            record.participant(
                f"node:{i}",
                name,
                "网络节点" if zh else "Network Node",
                bio,
                group=wave_group,
                profile={
                    "fields": [
                        ["传播波次" if zh else "Diffusion wave", wave_group],
                        ["触达标签" if zh else "Exposure state", wave_tag],
                    ],
                    "tags": [wave_tag, pname],
                    "bioTitle": "社交网络受众节点" if zh else "Network audience node",
                },
            )
    return record


def _record_sandbox_path(record, scenario_id, history):
    previous_posts = {}
    for step in history[1:]:
        posted = {}
        for move in step["moves"]:
            actor_id = move["id"]
            ref = {"round": step["round"], "actor_id": actor_id}
            posted[actor_id] = record.post(
                scenario_id, step["round"], f"sandbox:{actor_id}", move["rationale"], move["source"],
                reference=ref,
            )
            target = previous_posts.get(move.get("reply_to_actor_id"))
            if target and move.get("reply"):
                record.reply(target, step["round"], f"sandbox:{actor_id}", move["reply"], move["source"],
                             reference=ref)
        previous_posts = posted


def _run_game_scenarios(plan, complete_fn, *, emit, cancel_check):
    spec = plan["spec"]
    zh = plan["lang"] == "zh"
    intervention = spec["subsidy_scenario"]
    first = intervention["round"]
    count = spec["rounds"] * 2 - first + 1
    completed = 0

    def progress(step):
        nonlocal completed
        completed += 1
        if emit:
            emit("round_progress", {"round": completed, "total": count, "scenario_round": step["round"]})

    history = _run_game_path(plan, complete_fn, progress=progress, cancel_check=cancel_check)
    alternate = _run_game_path(plan, complete_fn, prefix=history[:first], intervention=intervention,
                               progress=progress, cancel_check=cancel_check)
    name = next(a["name"] for a in spec["actors"] if a["id"] == intervention["actor_id"])
    subsidy = _fmt_num(intervention["subsidy_per_order"], spec["currency"], True)
    label = (f"第 {first} 轮起 {name} 单笔补贴 {subsidy}" if zh
             else f"{name} subsidy {subsidy} from round {first}")
    record = _sandbox_record(spec, world_init=plan.get("world_init"), lang=plan["lang"], history=history)
    record.storyline("baseline", "原策略" if zh else "Original strategy")
    record.storyline("subsidy", label, parent="baseline", fork_round=first, change=intervention)
    _record_sandbox_path(record, "baseline", history)
    _record_sandbox_path(record, "subsidy", alternate)
    ai_rounds = sum(any(m["source"] == "ai" for m in step["moves"]) for step in history[1:])
    return {"history": history, "scenario_histories": {"subsidy": alternate},
            "stats": {"calls": count if complete_fn else 0, "rounds": spec["rounds"],
                      "failed": sum(not any(m["source"] == "ai" for m in step["moves"])
                                    for step in history[1:] + alternate[first:]) if complete_fn else 0,
                      "llm_ok": ai_rounds},
            **record.payload()}


_KOL_BIASES = (
    "critical", "analytical", "watchdog", "viral", "balanced",
    "analytical", "insider", "community", "balanced", "viral",
)


def _build_network_abm(
    pop: int,
    kol_count: int,
    init_exp: int,
    init_sent: float,
    seed: int,
    zh: bool,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], float]:
    """Build a real N-node power-law + small-world social graph for agent-based diffusion."""
    rng = random.Random(seed + 409)
    sim_n = min(max(pop, 20), 5000)
    scale = pop / float(sim_n)
    k_cnt = min(max(1, kol_count), max(1, sim_n - 5))
    u_cnt = sim_n - k_cnt
    kol_pool = _KOL_ARCHETYPES_ZH if zh else _KOL_ARCHETYPES_EN
    user_pool = _USER_PERSONAS_ZH if zh else _USER_PERSONAS_EN

    kols: List[Dict[str, Any]] = []
    weights: List[float] = []
    seed_kols = min(k_cnt, max(2, min(init_exp, max(2, k_cnt // 4))))
    for i in range(1, k_cnt + 1):
        arch_name, arch_desc = kol_pool[(i - 1) % len(kol_pool)]
        bias = _KOL_BIASES[(i - 1) % len(_KOL_BIASES)]
        w = 1.0 / (i ** 0.62)
        weights.append(w)
        est_ext_fans = max(5000, int(round((380000 * w) * max(0.4, min(2.5, pop / 1000.0)) * rng.uniform(0.86, 1.16))))
        is_seed = i <= seed_kols
        k_sent = _clamp(init_sent + rng.uniform(-0.22, 0.18) + (-0.10 if bias in ("watchdog", "critical") else 0.05), -0.95, 0.95)
        kols.append({
            "idx": i - 1,
            "id": f"kol:{i}",
            "name": f"{arch_name} #{i:02d}",
            "archetype": arch_name,
            "desc": arch_desc,
            "bias": bias,
            "credibility": round(rng.uniform(0.58, 0.94), 2),
            "ext_fans": est_ext_fans,
            "followers": [],
            "exposed_round": 0 if is_seed else None,
            "exposed_by": "seed" if is_seed else "",
            "exposed_by_name": ("首发信源" if zh else "Initial seed") if is_seed else "",
            "sentiment": round(k_sent, 3),
            "last_action": "seed_post" if is_seed else "unexposed",
            "last_rationale": "",
            "direct_exposures_caused": 0,
            "shared_round": 0 if is_seed else None,
        })

    # Precompute cumulative distribution for fast weighted KOL sampling
    total_w = sum(weights)
    cdf: List[float] = []
    acc = 0.0
    for w in weights:
        acc += w / total_w
        cdf.append(acc)

    def _pick_kol_idx() -> int:
        x = rng.random()
        lo, hi = 0, len(cdf) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if cdf[mid] < x:
                lo = mid + 1
            else:
                hi = mid
        return lo

    sim_init_exp = max(seed_kols, min(sim_n, int(round(init_exp / scale))))
    seed_users = max(0, sim_init_exp - seed_kols)
    users: List[Dict[str, Any]] = []
    for u in range(u_cnt):
        pname, pdesc = user_pool[u % len(user_pool)]
        is_seed = u < seed_users
        # Each user follows 1-3 concrete KOL hubs (power-law preferential attachment)
        n_follow = 1 + (1 if rng.random() < 0.68 else 0) + (1 if rng.random() < 0.28 else 0)
        followed: List[int] = []
        for _ in range(min(n_follow, k_cnt)):
            ki = _pick_kol_idx()
            if ki not in followed:
                followed.append(ki)
                kols[ki]["followers"].append(u)
        u_sent = _clamp((init_sent * 0.72 if is_seed else init_sent * 0.35) + rng.uniform(-0.36, 0.44), -0.95, 0.95)
        users.append({
            "idx": u,
            "id": f"node:{u + 1}",
            "name": f"{pname} #{u + 1:03d}",
            "persona": pname,
            "desc": pdesc,
            "follows_kols": followed,
            "neighbors": [],
            "sensitivity": round(rng.uniform(0.55, 1.30), 2),
            "share_threshold": round(rng.uniform(0.28, 0.92), 2),
            "exposed_round": 0 if is_seed else None,
            "exposed_by": "seed" if is_seed else "",
            "exposed_by_name": ("首发信源" if zh else "Initial seed") if is_seed else "",
            "sentiment": round(u_sent, 3),
            "shared_round": None,
            "direct_exposures_caused": 0,
        })

    # Small-world peer network (local ring k=4 + 1-2 random long-range shortcuts)
    if u_cnt > 4:
        for u in range(u_cnt):
            nbs = users[u]["neighbors"]
            for step in (1, 2):
                v = (u + step) % u_cnt
                nbs.append(v)
                users[v]["neighbors"].append(u)
            if rng.random() < 0.75:
                v = rng.randrange(u_cnt)
                if v != u and v not in nbs:
                    nbs.append(v)
                    users[v]["neighbors"].append(u)

    return kols, users, scale


def _llm_network_abm_decisions(
    r_idx: int,
    total_r: int,
    state_summary: str,
    brand_actor: Dict[str, Any],
    kols: List[Dict[str, Any]],
    complete_fn: Optional[CompleteFn],
    lang: str,
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Dict[str, Any]], bool]:
    """Single batched LLM call per round driving Brand Official + up to 20 individual KOL agents."""
    if complete_fn is None:
        return None, {}, False
    zh = lang == "zh"
    llm_kols = kols[:20]
    schema = (
        '{"brand": {"action": "apologize|clarify|compensate|silent|boost_positive", '
        '"sentiment_shift": -0.25到0.30, "virality_mult": 0.55到1.50, "rationale": "一句简短应对动作"}, '
        '"kols": [{"id": "kol:1", "action": "amplify_negative|demand_remedy|clarify|neutral_watch|endorse_apology", '
        '"sentiment_delta": -0.35到0.35, "amplify_strength": 0.4到1.5, '
        '"rationale": "一句符合人设的独立点评", "reply_to_brand": "可选：针对官方表态的短评"}]}'
    )
    sys_p = (
        f"你是 1,000 节点社交网络多主体沙盘引擎（第 {r_idx}/{total_r} 回合）。"
        "请基于当前真实图谱统计，先为品牌官方制定本轮应对，再为**每一个列出的独立 KOL 节点**按各自人设与立场输出不同动作和短评。"
        f"只返回合法 JSON：{schema}"
        if zh else
        f"You are a 1,000-node social network ABM decision engine (Round {r_idx}/{total_r}). "
        "Decide the brand response and distinct persona-grounded actions for EVERY listed KOL hub. "
        f"Return ONLY valid JSON: {schema}"
    )
    kol_lines = "\n".join(
        f"- {k['id']} ({k['name']}): {k['archetype']}, bias={k['bias']}, graph_followers={len(k['followers'])}, sentiment={k['sentiment']:+.2f}, prev={k['last_action']}"
        for k in llm_kols
    )
    user_p = (
        f"Graph State:\n{state_summary}\n\n"
        f"Brand Official: {brand_actor['name']} ({brand_actor['role']})\n\n"
        f"KOL Hubs ({len(llm_kols)}):\n{kol_lines}\n\n"
        f"Return Round {r_idx} JSON with `brand` and `kols` array."
    )
    try:
        parsed = _parse_json(complete_fn(sys_p, user_p))
        if isinstance(parsed, dict):
            brand_mv = parsed.get("brand") if isinstance(parsed.get("brand"), dict) else None
            kol_map: Dict[str, Dict[str, Any]] = {}
            for km in (parsed.get("kols") or []):
                if isinstance(km, dict) and km.get("id"):
                    kol_map[str(km["id"])] = km
            if brand_mv or kol_map:
                return brand_mv, kol_map, True
    except Exception as e:  # noqa: BLE001
        logger.warning(f"network ABM round {r_idx} LLM failed: {e}")
    return None, {}, False


def _fallback_kol_move(
    kol: Dict[str, Any],
    brand_action: str,
    graph_sent: float,
    reach_rate: float,
    r: int,
    rng: random.Random,
    zh: bool,
) -> Dict[str, Any]:
    bias = kol["bias"]
    cur_s = kol["sentiment"]
    if brand_action in ("apologize", "compensate") and r >= 2:
        if bias in ("watchdog", "critical") and cur_s < -0.25:
            return {
                "action": "demand_remedy",
                "sentiment_delta": rng.uniform(0.02, 0.10),
                "amplify_strength": rng.uniform(0.85, 1.25),
                "rationale": (f"致歉声明看到了，但针对 {len(kol['followers'])} 位关注粉丝关心的赔偿与溯源细节仍需明确落地时间表。"
                              if zh else f"Noted the response, but my {len(kol['followers'])} followers need concrete remedy timelines."),
                "reply_to_brand": "光发声明不够，请公开具体赔付细则与第三方检测时间。" if zh else "Publish concrete refund steps and third-party audit dates.",
            }
        if bias in ("analytical", "balanced", "insider"):
            return {
                "action": "clarify" if cur_s < 0.05 else "endorse_apology",
                "sentiment_delta": rng.uniform(0.10, 0.22),
                "amplify_strength": rng.uniform(0.65, 1.00),
                "rationale": (f"官方已启动{('补偿' if brand_action == 'compensate' else '致歉')}机制，当前触达 {_pct(reach_rate)}，倾向引导粉丝理性观察落地效果。"
                              if zh else f"Official {brand_action} move addresses core friction at {_pct(reach_rate)} reach; advising measured follow-up."),
                "reply_to_brand": "这次回应节奏比预期快，关键看接下来 48 小时执行。" if zh else "Faster turnaround than expected; execution over the next 48h matters.",
            }
    if cur_s < -0.20 or bias in ("watchdog", "critical", "viral"):
        return {
            "action": "amplify_negative" if (graph_sent < -0.15 and r <= 3) else "demand_remedy",
            "sentiment_delta": rng.uniform(-0.14, 0.04),
            "amplify_strength": rng.uniform(0.95, 1.42),
            "rationale": (f"结合当前全网情绪 {graph_sent:+.2f}，从{kol['archetype']}视角拆解争议焦点并向粉丝圈层同步进展。"
                          if zh else f"Tracking sentiment at {graph_sent:+.2f}; breaking down key controversy points for followers."),
            "reply_to_brand": "用户核心痛点尚未正面回应，评论区质疑仍在升温。" if zh else "Core customer pain points remain unaddressed as comments heat up.",
        }
    if graph_sent >= 0.05:
        return {
            "action": "endorse_apology",
            "sentiment_delta": rng.uniform(0.06, 0.16),
            "amplify_strength": rng.uniform(0.70, 1.10),
            "rationale": (f"口碑已出现企稳信号（情绪 {graph_sent:+.2f}），结合实测体验向受众做正向客观补充。"
                          if zh else f"Sentiment stabilizing ({graph_sent:+.2f}); sharing balanced update with audience."),
            "reply_to_brand": "整改方向清晰，愿意同步给社群老客参考。" if zh else "Clear remediation plan; sharing update with repeat buyers.",
        }
    return {
        "action": "neutral_watch",
        "sentiment_delta": rng.uniform(-0.04, 0.08),
        "amplify_strength": rng.uniform(0.55, 0.90),
        "rationale": (f"当前累计触达 {_pct(reach_rate)}，暂保持审慎观察，等待官方进一步实证披露。"
                      if zh else f"At {_pct(reach_rate)} reach; holding neutral pending hard evidence."),
        "reply_to_brand": "",
    }


def _run_network_abm(
    spec: Dict[str, Any],
    wi: Dict[str, Any],
    plan_seed: int,
    lang: str,
    complete_fn: Optional[CompleteFn],
    emit=None,
    cancel_check=None,
) -> Dict[str, Any]:
    """Run true N-node social graph ABM with batched live LLM decisions for Brand + all KOL hubs."""
    zh = lang == "zh"
    ru = spec.get("round_unit") or ("天" if zh else "day")
    total_r = int(spec["rounds"])
    pop = int(wi["population"])
    kol_cnt = int(wi["kol_count"])
    init_exp = int(wi["initial_exposed"])
    init_sent = float(wi["initial_sentiment"])
    virality = float(wi["topic_virality"])
    rng = random.Random(plan_seed + 619)

    kols, users, scale = _build_network_abm(pop, kol_cnt, init_exp, init_sent, plan_seed, zh)
    sim_n = len(kols) + len(users)
    # Pick a genuine brand/official actor if intake extracted one; otherwise synthesize a dedicated
    # official actor so "核心KOL群体" or "普通用户" is never mislabeled as Brand Official!
    _official_re = re.compile(r"(品牌|官方|企业|公关|涉事|主办|平台方|brand|official|company|pr\b)", re.I)
    _crowd_re = re.compile(r"(kol|意见领袖|大v|普通用户|受众|网民|群体|audience|crowd|users?)", re.I)
    brand_actor = next(
        (a for a in spec["actors"] if _official_re.search(f"{a.get('name', '')} {a.get('role', '')}") and not _crowd_re.search(a.get("name", ""))),
        None,
    )
    if brand_actor is None:
        brand_actor = {
            "id": "official",
            "name": "涉事品牌官方" if zh else "Brand Official",
            "role": "涉事品牌危机公关与官方应对中枢，负责声明、澄清与补偿落地" if zh else "Official brand PR hub managing statements, clarifications, and remedies",
            "strategy_bias": "defensive",
        }
    brand_id = f"sandbox:{brand_actor['id']}"

    def _agg_graph(r_now: int, reshares_now: int) -> Dict[str, Any]:
        all_nodes = kols + users
        exp_nodes = [n for n in all_nodes if n["exposed_round"] is not None]
        new_nodes = [n for n in all_nodes if n["exposed_round"] == r_now]
        exp_cnt = min(pop, int(round(len(exp_nodes) * scale)))
        new_cnt = min(pop, int(round(len(new_nodes) * scale)))
        reach_rate = round(len(exp_nodes) / max(1, sim_n), 4)
        avg_sent = round(sum(n["sentiment"] for n in exp_nodes) / max(1, len(exp_nodes)), 3)
        neg_cnt = sum(1 for n in exp_nodes if n["sentiment"] < -0.05)
        neg_share = round(neg_cnt / max(1, len(exp_nodes)), 4)
        return {
            "exposed": exp_cnt,
            "reach_rate": reach_rate,
            "new_exposed": new_cnt,
            "sentiment": avg_sent,
            "negative_share": neg_share,
            "reshares": int(round(reshares_now * scale)),
            "active_kols": sum(1 for k in kols if k["exposed_round"] is not None),
        }

    history: List[Dict[str, Any]] = [{"round": 0, "metrics": _agg_graph(0, 0), "moves": []}]
    llm_ok_rounds = 0
    round_posts_log: List[Dict[str, Any]] = []

    for r in range(1, total_r + 1):
        if cancel_check:
            cancel_check()
        prev = history[-1]["metrics"]
        state_txt = (
            f"Population={pop} (simulated graph nodes={sim_n}, KOL hubs={len(kols)}), "
            f"Cumulative Reach={prev['exposed']} ({_pct(prev['reach_rate'])}), "
            f"New Last Round={prev['new_exposed']}, Reshares={prev.get('reshares', 0)}, "
            f"Sentiment={prev['sentiment']:+.2f}, Negative Share={_pct(prev['negative_share'])}"
        )
        brand_mv, kol_llm_map, ok = _llm_network_abm_decisions(
            r, total_r, state_txt, brand_actor, kols, complete_fn, lang,
        )
        if ok:
            llm_ok_rounds += 1

        if brand_mv:
            b_act = str(brand_mv.get("action") or "clarify")
            b_shift = _clamp(float(brand_mv.get("sentiment_shift", 0.0) or 0.0), -0.25, 0.30)
            b_vmult = _clamp(float(brand_mv.get("virality_mult", 1.0) or 1.0), 0.55, 1.50)
            b_rat = str(brand_mv.get("rationale") or b_act).strip()[:120]
            b_src = "ai"
        else:
            if prev["sentiment"] < -0.25 and r <= 3:
                b_act, b_shift, b_vmult = "apologize", 0.14, 0.85
                b_rat = "快速发布诚恳致歉与整改方案，降低负面转发烈度" if zh else "Fast transparent apology to cool negative amplification"
            elif prev["sentiment"] < 0:
                b_act, b_shift, b_vmult = "compensate", 0.11, 0.78
                b_rat = "推出用户补偿与核心 KOL 沟通，修复口碑" if zh else "Offer user compensation & engage KOLs"
            else:
                b_act, b_shift, b_vmult = "boost_positive", 0.05, 1.10
                b_rat = "联动头部 KOL 放大正向口碑裂变" if zh else "Partner with KOLs to sustain positive viral loop"
            b_src = "rule"

        # 1. Brand broadcasts to currently exposed KOLs & audience nodes
        for k in kols:
            if k["exposed_round"] is not None:
                k["sentiment"] = round(_clamp(k["sentiment"] + b_shift * 0.42 + rng.uniform(-0.03, 0.03), -0.98, 0.98), 3)
        for u in users:
            if u["exposed_round"] is not None:
                u["sentiment"] = round(_clamp(u["sentiment"] + b_shift * u["sensitivity"] * 0.38, -0.98, 0.98), 3)

        # 2. KOL Hub activation & individual KOL decisions + follower-edge propagation
        decay = math.exp(-0.15 * (r - 1))
        kol_round_records: List[Dict[str, Any]] = []
        for k in kols:
            # Unexposed KOLs activate progressively as story reaches their circle
            if k["exposed_round"] is None:
                act_p = _clamp(0.32 + 0.55 * prev["reach_rate"] + 0.18 * virality, 0.25, 0.92)
                if rng.random() < act_p or r >= 2:
                    k["exposed_round"] = r
                    k["exposed_by"] = kols[0]["id"]
                    k["exposed_by_name"] = kols[0]["name"]
                    k["shared_round"] = r
            if k["exposed_round"] is None:
                continue

            km = kol_llm_map.get(k["id"])
            if km:
                k_act = str(km.get("action") or "neutral_watch")
                k_delta = _clamp(float(km.get("sentiment_delta", 0.0) or 0.0), -0.35, 0.35)
                k_amp = _clamp(float(km.get("amplify_strength", 1.0) or 1.0), 0.40, 1.50)
                k_rat = str(km.get("rationale") or k_act).strip()[:130]
                k_reply = str(km.get("reply_to_brand") or "").strip()[:130]
                k_src = "ai"
            else:
                fb = _fallback_kol_move(k, b_act, prev["sentiment"], prev["reach_rate"], r, rng, zh)
                k_act = fb["action"]
                k_delta = fb["sentiment_delta"]
                k_amp = fb["amplify_strength"]
                k_rat = fb["rationale"]
                k_reply = fb["reply_to_brand"]
                k_src = "rule"

            k["sentiment"] = round(_clamp(k["sentiment"] + k_delta * 0.55, -0.98, 0.98), 3)
            k["last_action"] = k_act
            k["last_rationale"] = k_rat

            # Real edge propagation from KOL to each concrete follower in the graph
            p_follow = _clamp(virality * k_amp * b_vmult * decay * (0.20 + 0.22 * abs(k["sentiment"])), 0.04, 0.68)
            newly_hit: List[int] = []
            for u_idx in k["followers"]:
                u = users[u_idx]
                if u["exposed_round"] is None:
                    if rng.random() < p_follow:
                        u["exposed_round"] = r
                        u["exposed_by"] = k["id"]
                        u["exposed_by_name"] = k["name"]
                        u["sentiment"] = round(
                            _clamp(0.42 * u["sentiment"] + 0.58 * k["sentiment"] * u["sensitivity"] + rng.uniform(-0.08, 0.08), -0.98, 0.98),
                            3,
                        )
                        k["direct_exposures_caused"] += 1
                        newly_hit.append(u_idx)
                else:
                    # Subtle reinforcement from followed KOL
                    u["sentiment"] = round(
                        _clamp(u["sentiment"] + 0.14 * (k["sentiment"] - u["sentiment"]) * decay, -0.98, 0.98),
                        3,
                    )

            kol_round_records.append({
                "kol": k, "action": k_act, "rationale": k_rat, "reply_to_brand": k_reply,
                "source": k_src, "newly_hit": newly_hit,
            })

        # 3. True peer-to-peer viral resharing along real small-world neighbor edges
        reshares_now = 0
        candidates = [u for u in users if u["exposed_round"] is not None and u["exposed_round"] < r and u["shared_round"] is None]
        for u in candidates:
            arousal = (0.42 + 0.78 * abs(u["sentiment"])) * (0.62 + 0.85 * virality) * b_vmult * decay
            if arousal >= u["share_threshold"]:
                u["shared_round"] = r
                reshares_now += 1
                p_peer = _clamp(0.22 * arousal, 0.06, 0.48)
                for nb_idx in u["neighbors"]:
                    nb = users[nb_idx]
                    if nb["exposed_round"] is None and rng.random() < p_peer:
                        nb["exposed_round"] = r
                        nb["exposed_by"] = u["id"]
                        nb["exposed_by_name"] = u["name"]
                        nb["sentiment"] = round(
                            _clamp(0.55 * nb["sentiment"] + 0.45 * u["sentiment"] * nb["sensitivity"] + rng.uniform(-0.10, 0.10), -0.98, 0.98),
                            3,
                        )
                        u["direct_exposures_caused"] += 1

        # 4. Exact bottom-up aggregation from ALL simulated nodes
        round_metrics = _agg_graph(r, reshares_now)

        # Keep top impactful moves in history[r]["moves"] (Brand + top 4 active KOLs)
        kol_round_records.sort(key=lambda item: (len(item["newly_hit"]), len(item["kol"]["followers"])), reverse=True)
        round_moves = [{
            "id": brand_actor["id"],
            "name": brand_actor["name"],
            "action": b_act,
            "sentiment": round_metrics["sentiment"],
            "rationale": b_rat,
            "source": b_src,
        }]
        for kr in kol_round_records[:4]:
            k = kr["kol"]
            round_moves.append({
                "id": k["id"],
                "name": k["name"],
                "action": kr["action"],
                "sentiment": k["sentiment"],
                "rationale": kr["rationale"],
                "source": kr["source"],
            })

        history.append({
            "round": r,
            "metrics": round_metrics,
            "moves": round_moves,
        })
        round_posts_log.append({
            "round": r,
            "brand": {"action": b_act, "rationale": b_rat, "source": b_src, "metrics": round_metrics},
            "kols": kol_round_records[:6],
        })
        if emit:
            emit("round_progress", {"round": r, "total": total_r})

    # ── Build full ScenarioRecord with ALL simulated nodes (up to 1,000) & rich Discussion ──
    record = ScenarioRecord()
    record.storyline("baseline", "基准轨迹" if zh else "Baseline trajectory")

    # 1. Brand Official (CORE)
    brand_group = "品牌与官方应对" if zh else "Brand & Official"
    record.participant(
        brand_id,
        brand_actor["name"],
        "核心决策方" if zh else "Strategic Actor",
        brand_actor["role"],
        group=brand_group,
        profile={
            "is_core": True,
            "fields": [
                ["阵营定位" if zh else "Role scope", "官方应对中枢" if zh else "Official response hub"],
                ["模拟网络规模" if zh else "Network scale", f"{pop:,}"],
            ],
            "tags": ["官方应对中枢" if zh else "Official hub", "AI 实时决策" if zh else "Live AI actor"],
            "bioTitle": "场景策略角色" if zh else "Scenario role",
        },
    )

    # 2. All concrete KOL Hub agents with REAL simulated graph outcomes
    kol_group = "核心 KOL 节点" if zh else "Core KOL Hubs"
    for i, k in enumerate(kols, start=1):
        reach_lbl = _fmt_reach_compact(k["ext_fans"], zh)
        tier_lbl = (
            ("头部枢纽" if i <= max(3, len(kols) // 5) else ("腰部放大节点" if i <= max(8, (len(kols) * 3) // 5) else "垂类意见节点"))
            if zh else
            ("Top Hub" if i <= max(3, len(kols) // 5) else ("Mid-Tier Amplifier" if i <= max(8, (len(kols) * 3) // 5) else "Niche Voice"))
        )
        direct_hit = int(round(k["direct_exposures_caused"] * scale))
        f_cnt = int(round(len(k["followers"]) * scale))
        sent_lbl = f"{'情绪' if zh else 'Sent.'} {k['sentiment']:+.2f}"
        hit_lbl = f"直接触达 {direct_hit} 人" if zh else f"Exposed {direct_hit}"
        bio = (
            f"{k['desc']}；图谱内直连 {f_cnt} 位关注者，本轮推演实际触发 {direct_hit} 人首次触达，末轮情绪 {k['sentiment']:+.2f}。"
            if zh else
            f"{k['desc']}; {f_cnt} graph followers, directly exposed {direct_hit} nodes, final sentiment {k['sentiment']:+.2f}."
        )
        record.participant(
            k["id"],
            k["name"],
            "核心 KOL" if zh else "KOL Hub",
            bio,
            group=kol_group,
            profile={
                "fields": [
                    ["枢纽层级" if zh else "Hub tier", tier_lbl],
                    ["图谱关注者 / 外部粉丝" if zh else "Graph followers / Reach", f"{f_cnt} / {reach_lbl}"],
                    ["实测直接触达" if zh else "Direct exposures", str(direct_hit)],
                    ["末轮情绪与动作" if zh else "Final sentiment / action", f"{k['sentiment']:+.2f} · {k['last_action']}"],
                ],
                "tags": [tier_lbl, hit_lbl, sent_lbl],
                "bioTitle": "核心 KOL 节点实测档案" if zh else "Simulated KOL hub profile",
                "detailTitle": "末轮独立点评" if zh else "Latest KOL stance",
                "quote": k["last_rationale"] or None,
            },
        )

    # 3. All simulated Audience Nodes (persist up to 1000 - len(kols) so pop=1000 persists ALL 1,000 nodes!)
    roster_user_cap = max(0, 1000 - len(kols))
    persisted_users = users[:roster_user_cap]
    persisted_user_ids = {u["id"] for u in persisted_users}
    for u in persisted_users:
        exp_r = u["exposed_round"]
        if exp_r == 0:
            wave_group = "首批触达节点" if zh else "Seed Exposed"
            wave_tag = "第 0 轮种子" if zh else "Seed (R0)"
        elif exp_r is not None:
            wave_group = "二次扩散受众" if zh else "Reached Audience"
            wave_tag = f"第 {exp_r} {ru}触达" if zh else f"Reached R{exp_r}"
        else:
            wave_group = "未触达静默节点" if zh else "Unexposed Nodes"
            wave_tag = "未触达" if zh else "Unexposed"

        src_name = u["exposed_by_name"] or ("未触达" if zh else "None")
        reshare_lbl = (
            (f"第 {u['shared_round']} {ru}转发" if u["shared_round"] is not None else "仅围观")
            if zh else
            (f"Reshared R{u['shared_round']}" if u["shared_round"] is not None else "Observed")
        )
        sent_lbl = f"{'情绪' if zh else 'Sent.'} {u['sentiment']:+.2f}"
        if exp_r is not None:
            bio = (
                f"{u['desc']}；第 {exp_r} {ru}经由「{src_name}」触达，末轮情绪 {u['sentiment']:+.2f}（{reshare_lbl}）。"
                if zh else
                f"{u['desc']}; exposed in round {exp_r} via {src_name}, final sentiment {u['sentiment']:+.2f} ({reshare_lbl})."
            )
        else:
            bio = (
                f"{u['desc']}；全周期未被触达，保持初始潜在情绪 {u['sentiment']:+.2f}。"
                if zh else
                f"{u['desc']}; remained unexposed throughout with latent sentiment {u['sentiment']:+.2f}."
            )
        record.participant(
            u["id"],
            u["name"],
            "网络节点" if zh else "Network Node",
            bio,
            group=wave_group,
            profile={
                "fields": [
                    ["触达轮次" if zh else "Exposed round", wave_tag],
                    ["上游传播源" if zh else "Exposed via", src_name],
                    ["末轮情绪值" if zh else "Final sentiment", f"{u['sentiment']:+.2f}"],
                    ["转发行为" if zh else "Reshare status", reshare_lbl],
                ],
                "tags": [wave_tag, sent_lbl, reshare_lbl if u["shared_round"] is not None else (f"来源: {src_name}" if exp_r is not None else ("未触达" if zh else "Quiet"))],
                "bioTitle": "1,000 节点图谱个体实测状态" if zh else "Simulated network agent state",
            },
        )

    # 4. Record authentic multi-actor Discussion posts & replies (Brand + KOLs + exposed regular users)
    prev_brand_post = None
    for rp in round_posts_log:
        r = rp["round"]
        bm = rp["brand"]
        b_summary = (
            f"行动: {bm['action']} · 累计触达 {_pct(bm['metrics']['reach_rate'])} · 情绪 {bm['metrics']['sentiment']:+.2f}"
            if zh else
            f"Action: {bm['action']} · Reach {_pct(bm['metrics']['reach_rate'])} · Sentiment {bm['metrics']['sentiment']:+.2f}"
        )
        brand_post = record.post(
            "baseline", r, brand_id, bm["rationale"], bm["source"],
            summary=b_summary, reference={"round": r, "actor_id": brand_actor["id"]},
        )
        for kr in rp["kols"]:
            k = kr["kol"]
            hit_n = int(round(len(kr["newly_hit"]) * scale))
            k_summary = (
                f"{kr['action']} · 本轮触达 {hit_n} 位粉丝 · 情绪 {k['sentiment']:+.2f}"
                if zh else
                f"{kr['action']} · Exposed {hit_n} followers · Sentiment {k['sentiment']:+.2f}"
            )
            kol_post = record.post(
                "baseline", r, k["id"], kr["rationale"], kr["source"],
                summary=k_summary, reference={"round": r, "actor_id": k["id"]},
            )
            if prev_brand_post and kr["reply_to_brand"]:
                record.reply(
                    prev_brand_post, r, k["id"], kr["reply_to_brand"], kr["source"],
                    reference={"round": r, "actor_id": k["id"]},
                )
            # Up to 2 real audience nodes exposed by THIS KOL in THIS round reply directly to this KOL!
            replied = 0
            for u_idx in kr["newly_hit"]:
                u = users[u_idx]
                if u["id"] not in persisted_user_ids:
                    continue
                sent_val = u["sentiment"]
                did_share = u["shared_round"] == r
                if zh:
                    if did_share and sent_val < -0.25:
                        u_comment = f"刚看到{k['name']}的爆料，太离谱了！已转发到微信群提醒身边人避雷（情绪 {sent_val:+.2f}）。"
                    elif did_share:
                        u_comment = f"转发了{k['name']}这条进度，看看官方后续到底怎么兑现承诺（情绪 {sent_val:+.2f}）。"
                    elif sent_val < -0.45:
                        prefix = "本来还是老客，" if "老客" in u["persona"] else "一直关注这个品牌，"
                        u_comment = f"{prefix}看到{k['name']}拆解的细节后彻底失望，准备换竞品了（情绪 {sent_val:+.2f}）。"
                    elif sent_val < -0.15:
                        u_comment = f"从{k['name']}这儿才刷到这事，官方不拿出第三方检测和明确赔付，很难服众（情绪 {sent_val:+.2f}）。"
                    elif sent_val < 0.10:
                        u_comment = f"先蹲一下后续，对照{k['name']}的说法和官方公告再判断，不急着站队（情绪 {sent_val:+.2f}）。"
                    else:
                        u_comment = f"看了{k['name']}的解读觉得还算客观，愿意给品牌一次整改机会（情绪 {sent_val:+.2f}）。"
                else:
                    if did_share and sent_val < -0.25:
                        u_comment = f"Just saw {k['name']}'s breakdown — resharing with friends to warn them (sentiment {sent_val:+.2f})."
                    elif did_share:
                        u_comment = f"Sharing {k['name']}'s update with my group to track how the brand responds (sentiment {sent_val:+.2f})."
                    elif sent_val < -0.40:
                        u_comment = f"After reading {k['name']}'s details, I'm seriously considering switching to a rival (sentiment {sent_val:+.2f})."
                    elif sent_val < -0.10:
                        u_comment = f"Need concrete remedies and third-party verification before trusting this brand again (sentiment {sent_val:+.2f})."
                    else:
                        u_comment = f"Holding off judgment after {k['name']}'s post — watching how execution plays out (sentiment {sent_val:+.2f})."
                record.reply(kol_post, r, u["id"], u_comment, "rule", reference={"round": r, "actor_id": u["id"]})
                replied += 1
                if replied >= 2:
                    break
        prev_brand_post = brand_post

    # Top KOL contribution leaderboard for report Section 3
    kol_board = sorted(
        [
            {
                "id": k["id"],
                "name": k["name"],
                "followers": int(round(len(k["followers"]) * scale)),
                "direct_exposures": int(round(k["direct_exposures_caused"] * scale)),
                "final_sentiment": k["sentiment"],
                "last_action": k["last_action"],
            }
            for k in kols
        ],
        key=lambda x: (x["direct_exposures"], x["followers"]),
        reverse=True,
    )[:10]

    return {
        "template": "sandbox",
        "submode": "network",
        "history": history,
        "kol_leaderboard": kol_board,
        "graph_meta": {
            "simulated_nodes": sim_n,
            "kol_nodes": len(kols),
            "user_nodes": len(users),
            "total_edges": sum(len(k["followers"]) for k in kols) + sum(len(u["neighbors"]) for u in users) // 2,
            "total_reshares": int(round(sum(1 for u in users if u["shared_round"] is not None) * scale)),
        },
        "stats": {"calls": total_r, "failed": total_r - llm_ok_rounds, "llm_ok": llm_ok_rounds, "rounds": total_r},
        **record.payload(),
    }


def run_sandbox_rounds(
    question: str,
    intake: Dict[str, Any],
    plan: Dict[str, Any],
    complete_fn: Optional[CompleteFn] = None,
    *,
    emit=None,
    cancel_check=None,
) -> Dict[str, Any]:
    spec = plan["spec"]
    sub = spec["submode"]
    lang = plan["lang"]
    zh = lang == "zh"
    cur = spec["currency"]
    total_r = int(spec["rounds"])
    rng = random.Random(plan["seed"] + 313)
    wi = plan["world_init"]

    history: List[Dict[str, Any]] = []
    llm_ok_rounds = 0

    if sub == "game":
        run = _run_game_scenarios(plan, complete_fn, emit=emit, cancel_check=cancel_check)
        return {"template": "sandbox", "submode": sub, **run}

    if sub == "market":
        supply = int(wi["supply_units"])
        buyers = wi["demand_agents"]
        base_p = float(wi["base_price"])
        cur_mult = 1.0
        history.append({
            "round": 0,
            "metrics": {"clearing_price": round(base_p, 2), "multiplier": 1.0, "matched": 0,
                        "unmet_demand": len(buyers), "fill_rate": 0.0, "revenue": 0.0},
            "moves": [],
        })
        for r in range(1, total_r + 1):
            if cancel_check:
                cancel_check()
            prev = history[-1]["metrics"]
            state_txt = (
                f"Supply={supply}, Total Demand={len(buyers)}, Prev Clearing Price={prev['clearing_price']}, "
                f"Prev Fill Rate={_pct(prev['fill_rate'])}, Prev Unmet Demand={prev['unmet_demand']}"
            )
            llm_moves, ok = _llm_round_decisions(sub, r, total_r, state_txt, spec["actors"], complete_fn, lang)
            if ok:
                llm_ok_rounds += 1
            op_id = spec["actors"][0]["id"]
            mv = llm_moves.get(op_id)
            if mv:
                action = str(mv.get("action") or "hold")
                cur_mult = _clamp(float(mv.get("price_multiplier", cur_mult) or cur_mult), 0.75, 1.85)
                rat = str(mv.get("rationale") or action).strip()[:100]
            else:
                # Tatonnement / surge-pricing equilibrium discovery
                if prev["unmet_demand"] > supply * 0.4 and r > 1:
                    cur_mult = _clamp(cur_mult * 1.08, 0.75, 1.85)
                    action = "raise_price"
                    rat = "供不应求，小幅上调动态定价以出清排队" if zh else "Excess demand: nudge surge price upward"
                elif prev["fill_rate"] < 0.85 and r > 1:
                    cur_mult = _clamp(cur_mult * 0.93, 0.75, 1.85)
                    action = "discount"
                    rat = "成交率偏低，回调价格吸引边缘需求" if zh else "Under-utilized supply: lower price to clear"
                else:
                    cur_mult = _clamp(cur_mult * (1.0 + rng.uniform(-0.02, 0.03)), 0.75, 1.85)
                    action = "hold"
                    rat = "接近供需均衡区间，微调稳态定价" if zh else "Near market clearing equilibrium"

            # Exact auction / matching clearing
            ask_price = round(base_p * cur_mult, 2)
            # Small round demand wave (e.g. peak then taper)
            wave = 1.0 + 0.12 * math.sin(math.pi * r / max(2, total_r))
            eligible = [b for b in buyers if b["wtp"] * wave >= ask_price]
            eligible.sort(key=lambda b: b["wtp"], reverse=True)
            matched = min(supply, len(eligible))
            unmet = max(0, len(eligible) - supply)
            # Clearing price = marginal winning bidder's WTP if oversubscribed, else ask_price
            clearing_p = round(eligible[matched - 1]["wtp"] * wave, 2) if (matched == supply and len(eligible) > supply) else ask_price
            fill_rate = round(matched / max(1, supply), 4)
            revenue = round(matched * clearing_p, 1)
            round_moves = []
            for idx_a, act in enumerate(spec["actors"]):
                aid = act["id"]
                amv = llm_moves.get(aid)
                if idx_a == 0:
                    m_act, m_rat, m_src = action, rat, ("ai" if amv else "rule")
                elif amv:
                    m_act = str(amv.get("action") or "hold")
                    m_rat = str(amv.get("rationale") or m_act).strip()[:120]
                    m_src = "ai"
                else:
                    if act.get("strategy_bias") == "aggressive":
                        m_act = "bid_up"
                        m_rat = (f"面对 {unmet} 人排队缺口，愿意在 {_fmt_num(clearing_p, cur, True)} 附近加价抢占优先成交。"
                                 if zh else f"Bidding aggressively around {_fmt_num(clearing_p, cur, True)} amid {unmet} unmet bidders.")
                    elif act.get("strategy_bias") == "defensive":
                        m_act = "wait"
                        m_rat = (f"当前出清价 {_fmt_num(clearing_p, cur, True)} 接近预算上限，保持观望等待回落。"
                                 if zh else f"Clearing price {_fmt_num(clearing_p, cur, True)} nears budget cap; waiting on sidelines.")
                    else:
                        m_act = "hold"
                        m_rat = (f"成交率 {_pct(fill_rate)}，在当前价位谨慎评估性价比后择机跟进。"
                                 if zh else f"Fill rate {_pct(fill_rate)}; selectively matching at current clearing level.")
                    m_src = "rule"
                entry = {"id": aid, "name": act["name"], "action": m_act, "price": clearing_p, "rationale": m_rat, "source": m_src}
                if r > 1 and amv and amv.get("reply") and amv.get("reply_to_actor_id") in {x["id"] for x in spec["actors"] if x["id"] != aid}:
                    entry["reply_to_actor_id"] = str(amv["reply_to_actor_id"])
                    entry["reply"] = str(amv["reply"]).strip()[:140]
                elif r > 1 and idx_a > 0:
                    entry["reply_to_actor_id"] = spec["actors"][0]["id"]
                    entry["reply"] = (
                        f"看到{spec['actors'][0]['name']}本轮维持高位出价，我们按当前 {_fmt_num(clearing_p, cur, True)} 价位调整报价策略。"
                        if zh else f"Reacting to {spec['actors'][0]['name']}'s move at clearing price {_fmt_num(clearing_p, cur, True)}."
                    )
                round_moves.append(entry)
            history.append({
                "round": r,
                "metrics": {
                    "clearing_price": clearing_p, "ask_price": ask_price, "multiplier": round(cur_mult, 2),
                    "eligible_demand": len(eligible), "matched": matched, "unmet_demand": unmet,
                    "fill_rate": fill_rate, "revenue": revenue,
                },
                "moves": round_moves,
            })
            if emit:
                emit("round_progress", {"round": r, "total": total_r})

    if sub == "network":
        return _run_network_abm(
            spec, wi, int(plan["seed"]), lang, complete_fn,
            emit=emit, cancel_check=cancel_check,
        )

    record = _sandbox_record(spec, world_init=wi, lang=lang, history=history)
    record.storyline("baseline", "基准轨迹" if zh else "Baseline trajectory")
    _record_sandbox_path(record, "baseline", history)
    return {
        "template": "sandbox",
        "submode": sub,
        "history": history,
        "stats": {"calls": total_r, "failed": total_r - llm_ok_rounds, "llm_ok": llm_ok_rounds, "rounds": total_r},
        **record.payload(),
    }


# ────────────────────────────────────────── aggregation ──

def _game_scenario_results(plan, eval_rec, *, cancel_check=None):
    alternate = eval_rec.get("scenario_histories") or {}
    if not alternate:
        return {}
    wi = plan["world_init"]
    zh = plan["lang"] == "zh"
    seed, count = plan["seed"] + 521, 200
    rng = random.Random(seed)
    volumes = [[wi["market_volume"] * rng.uniform(0.85, 1.15) for _ in range(plan["spec"]["rounds"])]
               for _ in range(count)]
    results = []
    for story in eval_rec["storylines"]:
        key = story["key"]
        history = eval_rec["history"] if key == "baseline" else alternate[key]
        profits = {a["id"]: [] for a in wi["actors_state"]}
        for demand in volumes:
            if cancel_check:
                cancel_check()
            actors = [dict(a) for a in wi["actors_state"]]
            for step, volume in zip(history[1:], demand):
                _settle_game_round(actors, step["moves"], volume)
            for actor in actors:
                profits[actor["id"]].append(actor["cumulative_profit"])
        final = history[-1]["metrics"]
        metrics = []
        for actor_id, a in final.items():
            metrics += [
                {"label": f"{a['name']} · {'末轮份额' if zh else 'Final share'}", "value": a["share"], "unit": "ratio"},
                {"label": f"{a['name']} · {'累计利润' if zh else 'Cumulative profit'}", "value": a["cum_profit"],
                 "unit": "money", "range": interval(profits[actor_id])},
                {"label": f"{a['name']} · {'期末现金' if zh else 'Final cash'}", "value": a["cash"], "unit": "money"},
            ]
        results.append({"key": key, "label": story["label"], "metrics": metrics})
    return {
        "scenarios": results,
        "repetitions": {
            "count": count, "seed": seed, "unit": "per_scenario",
            "method": "固定各分支已记录动作，同一组需求扰动用于各分支（每轮基础需求的 85%–115%）。" if zh
            else "Each scenario replays its recorded moves against the same demand draws (85–115% of base demand per round).",
        },
    }


def aggregate_sandbox(intake: Dict[str, Any], plan: Dict[str, Any], eval_rec: Dict[str, Any], *,
                      cancel_check=None) -> Dict[str, Any]:
    spec = plan["spec"]
    sub = spec["submode"]
    lang = plan["lang"]
    history = eval_rec.get("history") or []
    final = history[-1] if history else {"round": 0, "metrics": {}}
    stats = eval_rec.get("stats") or {"calls": spec["rounds"], "llm_ok": 0}

    summary_kpis: Dict[str, Any] = {"rounds": spec["rounds"], "llm_ok_rounds": stats.get("llm_ok", 0)}
    scorecard: List[Dict[str, Any]] = []

    if sub == "game":
        fm = final.get("metrics") or {}
        im = (history[0].get("metrics") or {}) if history else {}
        for a in spec["actors"]:
            aid = a["id"]
            f = fm.get(aid) or {}
            i0 = im.get(aid) or {}
            scorecard.append({
                "id": aid, "name": a["name"],
                "initial_share": i0.get("share", a["initial_share"]),
                "final_share": f.get("share", a["initial_share"]),
                "share_delta": round(f.get("share", 0) - i0.get("share", 0), 4),
                "final_price": f.get("price", a["initial_price"]),
                "cum_profit": f.get("cum_profit", 0.0),
                "final_cash": f.get("cash", a["cash_reserve"]),
            })
        scorecard.sort(key=lambda x: x["final_share"], reverse=True)
        summary_kpis["leader"] = scorecard[0]["name"] if scorecard else "—"
        summary_kpis["leader_share"] = scorecard[0]["final_share"] if scorecard else 0.0
        summary_kpis["total_industry_profit"] = round(sum(x["cum_profit"] for x in scorecard), 1)

    elif sub == "market":
        rounds_only = [h["metrics"] for h in history[1:]] or [final["metrics"]]
        prices = [m["clearing_price"] for m in rounds_only]
        fills = [m["fill_rate"] for m in rounds_only]
        summary_kpis["supply_units"] = int(spec.get("market_params", {}).get("supply_units", 0))
        summary_kpis["demand_agents"] = int(spec.get("market_params", {}).get("demand_agents", 0))
        summary_kpis["final_clearing_price"] = prices[-1]
        summary_kpis["peak_clearing_price"] = max(prices)
        summary_kpis["avg_fill_rate"] = sum(fills) / len(fills)
        summary_kpis["total_revenue"] = round(sum(m.get("revenue", 0) for m in rounds_only), 1)
        summary_kpis["final_unmet"] = rounds_only[-1].get("unmet_demand", 0)

    else:  # network
        rounds_only = [h["metrics"] for h in history[1:]] or [final["metrics"]]
        peak_new = max(rounds_only, key=lambda m: m.get("new_exposed", 0))
        peak_r = next((h["round"] for h in history[1:] if h["metrics"] is peak_new), 1)
        gmeta = eval_rec.get("graph_meta") or {}
        summary_kpis["population"] = int(spec.get("network_params", {}).get("population", 0))
        summary_kpis["kol_count"] = int(spec.get("network_params", {}).get("kol_count", 0))
        summary_kpis["final_reach"] = final["metrics"].get("exposed", 0)
        summary_kpis["final_reach_rate"] = final["metrics"].get("reach_rate", 0.0)
        summary_kpis["final_sentiment"] = final["metrics"].get("sentiment", 0.0)
        summary_kpis["final_negative_share"] = final["metrics"].get("negative_share", 0.0)
        summary_kpis["peak_round"] = peak_r
        summary_kpis["peak_new_exposed"] = peak_new.get("new_exposed", 0)
        if gmeta:
            summary_kpis["simulated_nodes"] = gmeta.get("simulated_nodes", summary_kpis["population"])
            summary_kpis["total_edges"] = gmeta.get("total_edges", 0)
            summary_kpis["total_reshares"] = gmeta.get("total_reshares", 0)

    return {
        "template": "sandbox",
        "submode": sub,
        "lang": lang,
        "spec": spec,
        "kpis": summary_kpis,
        "scorecard": scorecard,
        "history": history,
        **({"kol_leaderboard": eval_rec.get("kol_leaderboard") or [], "graph_meta": eval_rec.get("graph_meta") or {}} if sub == "network" else {}),
        **(_game_scenario_results(plan, eval_rec, cancel_check=cancel_check) if sub == "game" else {}),
    }


# ────────────────────────────────────────── markdown report ──

def build_sandbox_report(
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
    sub = spec["submode"]
    cur = spec["currency"]
    ru = spec["round_unit"]
    kpis = results["kpis"]
    history = results.get("history") or []
    scorecard = results.get("scorecard") or []

    title = (
        f"多轮博弈推演：{spec['title']}"
        if zh else f"Multi-round sandbox: {spec['title']}"
    )

    try:
        from . import narrative_writer as _nw
    except ImportError:
        import narrative_writer as _nw  # type: ignore
    narr = _nw.synthesize_narrative(
        "sandbox",
        question,
        {
            "submode": sub, "rounds": spec["rounds"], "round_unit": ru, "currency": cur,
            "kpis": kpis, "scorecard": scorecard,
            "round_snapshots": [
                {"round": h["round"], "metrics": h["metrics"],
                 "moves": [{"name": m["name"], "action": m["action"], "rationale": m["rationale"]} for m in (h.get("moves") or [])]}
                for h in history
            ],
            "limitations": spec.get("limitations") or [],
        },
        complete_fn,
        lang=lang,
    )

    lines: List[str] = [f"# {title}", ""]

    # ── 1. 结论 (matches Personal Decision Section 1 — never place content before ## 1.) ──
    lines.append("## 1. 结论" if zh else "## 1. Verdict")
    lines.append("")
    if sub == "game" and scorecard:
        lead = scorecard[0]
        trail = scorecard[-1] if len(scorecard) > 1 else None
        if zh:
            lines.append(
                f"经过 **{spec['rounds']} {ru}**多方动态出招与 Python 严格结算"
                f"（其中 AI 实时决策 **{kpis['llm_ok_rounds']}/{spec['rounds']}** {ru}），**{lead['name']}** 最终以 **{_pct(lead['final_share'])}** "
                f"的市场份额领先（较初始 {'+' if lead['share_delta'] >= 0 else ''}{lead['share_delta'] * 100:.1f}pp），"
                f"累计利润 **{_fmt_num(lead['cum_profit'], cur, True)}**；全行业累计利润为 **{_fmt_num(kpis['total_industry_profit'], cur, True)}**。"
            )
            lines.append("")
            lines.append(f"- **份额领先者**：**{lead['name']}** 末轮份额 **{_pct(lead['final_share'])}**，末轮定价 {_fmt_num(lead['final_price'], cur, True)}，累计利润 **{_fmt_num(lead['cum_profit'], cur, True)}**。")
            if trail and trail["id"] != lead["id"]:
                lines.append(f"- **主要对手表现**：**{trail['name']}** 末轮份额 **{_pct(trail['final_share'])}**，累计利润 **{_fmt_num(trail['cum_profit'], cur, True)}**，剩余现金流 {_fmt_num(trail['final_cash'], cur, True)}。")
            most_prof = max(scorecard, key=lambda x: x["cum_profit"])
            if most_prof["id"] != lead["id"]:
                lines.append(f"- **份额与利润** · 末轮份额最高的是 **{lead['name']}**，累计利润最高的是 **{most_prof['name']}**（**{_fmt_num(most_prof['cum_profit'], cur, True)}**）。")
        else:
            lines.append(
                f"After **{spec['rounds']} {ru}s** (**{kpis['llm_ok_rounds']}/{spec['rounds']}** live AI rounds), "
                f"**{lead['name']}** finishes ahead with **{_pct(lead['final_share'])}** share and **{_fmt_num(lead['cum_profit'], cur, True)}** cumulative profit."
            )
    elif sub == "market":
        if zh:
            lines.append(
                f"经过 **{spec['rounds']} {ru}**供需撮合与出清结算"
                f"（供给 {spec['market_params']['supply_units']} 单位 × 需求 {spec['market_params']['demand_agents']} 人），"
                f"最终成交均价收敛至 **{_fmt_num(kpis['final_clearing_price'], cur, True)}**（峰值 {_fmt_num(kpis['peak_clearing_price'], cur, True)}），"
                f"平均供给成交率 **{_pct(kpis['avg_fill_rate'])}**，末轮未满足排队需求 **{kpis['final_unmet']}** 人。"
            )
            lines.append("")
            lines.append(f"- **价格出清区间**：最终出清价 **{_fmt_num(kpis['final_clearing_price'], cur, True)}**，峰值触及 **{_fmt_num(kpis['peak_clearing_price'], cur, True)}**。")
            lines.append(f"- **拥堵与满足度**：平均供给成交率 **{_pct(kpis['avg_fill_rate'])}**，全周期总成交额 **{_fmt_num(kpis['total_revenue'], cur, True)}**。")
        else:
            lines.append(
                f"Over **{spec['rounds']} {ru}s** of scarce-resource clearing, final clearing price settled at **{_fmt_num(kpis['final_clearing_price'], cur, True)}** "
                f"(peak {_fmt_num(kpis['peak_clearing_price'], cur, True)}), averaging **{_pct(kpis['avg_fill_rate'])}** fill rate."
            )
    else:
        if zh:
            lines.append(
                f"在 **{spec['network_params']['population']:,} 节点**"
                f"（含 {spec['network_params']['kol_count']} 个核心 KOL）社交网络中推演 **{spec['rounds']} {ru}**，"
                f"累计触达 **{kpis['final_reach']:,} 人（{_pct(kpis['final_reach_rate'])}）**，扩散峰值出现在第 **{kpis['peak_round']} {ru}**（单{ru}新增 {kpis['peak_new_exposed']} 人），"
                f"末期整体情绪指数 **{kpis['final_sentiment']:+.2f}**（负面情绪占比 {_pct(kpis['final_negative_share'])}）。"
            )
            lines.append("")
            lines.append(f"- **触达与峰值**：第 **{kpis['peak_round']} {ru}** 达到传播峰值，累计覆盖 **{_pct(kpis['final_reach_rate'])}** 网络节点。")
            lines.append(f"- **情绪演变**：末期情绪指数收敛至 **{kpis['final_sentiment']:+.2f}**，负面情绪占比 **{_pct(kpis['final_negative_share'])}**。")
        else:
            lines.append(
                f"Across **{spec['network_params']['population']:,} nodes** over **{spec['rounds']} {ru}s**, cumulative reach hit **{kpis['final_reach']:,} ({_pct(kpis['final_reach_rate'])})**, "
                f"peaking on {ru} **{kpis['peak_round']}** with final sentiment **{kpis['final_sentiment']:+.2f}**."
            )
    lines.append("")
    if narr.get("sec1_prose"):
        lines.append(narr["sec1_prose"])
        lines.append("")
    lines.extend(report_section(results, lambda v, unit: fmt_metric(v, unit, lambda x: _fmt_num(x, cur, True)),
                                question=question, complete_fn=complete_fn))

    # ── 2. 逐轮怎么演变 (matches Personal Decision Section 2) ──
    cats = [f"{ru}{h['round']}" if zh else f"{ru[0]}{h['round']}" for h in history]
    lines.append("## 2. 逐轮怎么演变" if zh else "## 2. How it evolves round by round")
    lines.append("")
    if narr.get("sec2_prose"):
        lines.append(narr["sec2_prose"])
        lines.append("")

    if sub == "game":
        share_series = [
            {"name": a["name"], "data": [round((h["metrics"].get(a["id"]) or {}).get("share", 0) * 100, 1) for h in history], "lead": idx == 0}
            for idx, a in enumerate(spec["actors"])
        ]
        lines.append(_exhibit({
            "type": "timeseries",
            "title": "各参与方市场份额逐轮演化（%）" if zh else "Market Share Trajectory (%)",
            "unit": "%",
            "categories": cats,
            "series": share_series,
        }))
        lines.append("")
        profit_series = [
            {"name": a["name"], "data": [round((h["metrics"].get(a["id"]) or {}).get("cum_profit", 0), 0) for h in history], "lead": idx == 0}
            for idx, a in enumerate(spec["actors"])
        ]
        lines.append(_exhibit({
            "type": "timeseries",
            "title": f"各参与方累计利润走势（{cur}）" if zh else f"Cumulative Profit Trajectory ({cur})",
            "unit": _cur_sym(cur),
            "categories": cats,
            "series": profit_series,
        }))
        lines.append("")

        lines.append("## 3. 最终格局差在哪" if zh else "## 3. Final Actor Scorecard")
        lines.append("")
        if narr.get("sec3_prose"):
            lines.append(narr["sec3_prose"])
            lines.append("")
        if zh:
            lines.append("| 参与方 | 初始份额 | 最终份额 | 份额变化 | 末轮定价 | 累计利润 | 剩余现金流 |")
            lines.append("|---|---:|---:|---:|---:|---:|---:|")
            for s in scorecard:
                lines.append(
                    f"| {s['name']} | {_pct(s['initial_share'])} | {_pct(s['final_share'])} | "
                    f"{'+' if s['share_delta'] >= 0 else ''}{s['share_delta'] * 100:.1f}pp | "
                    f"{_fmt_num(s['final_price'], cur, True)} | {_fmt_num(s['cum_profit'], cur, True)} | {_fmt_num(s['final_cash'], cur, True)} |"
                )
        else:
            lines.append("| Actor | Initial Share | Final Share | Delta | Final Price | Cum. Profit | Final Cash |")
            lines.append("|---|---:|---:|---:|---:|---:|---:|")
            for s in scorecard:
                lines.append(
                    f"| {s['name']} | {_pct(s['initial_share'])} | {_pct(s['final_share'])} | "
                    f"{'+' if s['share_delta'] >= 0 else ''}{s['share_delta'] * 100:.1f}pp | "
                    f"{_fmt_num(s['final_price'], cur, True)} | {_fmt_num(s['cum_profit'], cur, True)} | {_fmt_num(s['final_cash'], cur, True)} |"
                )
        lines.append("")

    elif sub == "market":
        r_hist = history[1:]
        r_cats = [f"{ru}{h['round']}" if zh else f"R{h['round']}" for h in r_hist]
        lines.append(_exhibit({
            "type": "timeseries",
            "title": f"逐轮成交出清价走势（{cur}）" if zh else f"Clearing Price by Round ({cur})",
            "unit": _cur_sym(cur),
            "categories": r_cats,
            "series": [{"name": "出清价" if zh else "Clearing Price",
                        "data": [h["metrics"]["clearing_price"] for h in r_hist], "lead": True}],
        }))
        lines.append("")
        lines.append(_exhibit({
            "type": "grouped_bars",
            "title": "逐轮成交率与未满足排队需求" if zh else "Fill Rate (%) by Round",
            "unit": "%",
            "categories": r_cats,
            "series": [{"name": "供给成交率" if zh else "Fill Rate %",
                        "data": [round(h["metrics"]["fill_rate"] * 100, 1) for h in r_hist]}],
        }))
        lines.append("")

        lines.append("## 3. 最终格局差在哪（供需出清汇总）" if zh else "## 3. Market Clearing Summary")
        lines.append("")
        if narr.get("sec3_prose"):
            lines.append(narr["sec3_prose"])
            lines.append("")
        lines.append("| 指标 | 数值 |" if zh else "| Metric | Value |")
        lines.append("|---|---:|")
        lines.append(f"| {'最终出清价' if zh else 'Final clearing price'} | {_fmt_num(kpis['final_clearing_price'], cur, True)} |")
        lines.append(f"| {'峰值出清价' if zh else 'Peak clearing price'} | {_fmt_num(kpis['peak_clearing_price'], cur, True)} |")
        lines.append(f"| {'平均供给成交率' if zh else 'Avg fill rate'} | {_pct(kpis['avg_fill_rate'])} |")
        lines.append(f"| {'全周期总成交额' if zh else 'Total gross volume'} | {_fmt_num(kpis['total_revenue'], cur, True)} |")
        lines.append(f"| {'末轮未满足排队需求' if zh else 'Final unmet demand'} | {kpis['final_unmet']} |")
        lines.append("")

    else:  # network
        lines.append(_exhibit({
            "type": "timeseries",
            "title": "累计触达率与负面情绪占比走势（%）" if zh else "Cumulative Reach & Negative Sentiment (%)",
            "unit": "%",
            "categories": cats,
            "series": [
                {"name": "累计触达率" if zh else "Reach %", "data": [round(h["metrics"]["reach_rate"] * 100, 1) for h in history], "lead": True},
                {"name": "负面情绪占比" if zh else "Negative %", "data": [round(h["metrics"]["negative_share"] * 100, 1) for h in history], "lead": False},
            ],
        }))
        lines.append("")
        lines.append(_exhibit({
            "type": "grouped_bars",
            "title": f"每{ru}新增触达人数" if zh else f"New Reach per {ru}",
            "unit": "人" if zh else "",
            "categories": cats[1:],
            "series": [{"name": "新增触达" if zh else "New Exposed", "data": [h["metrics"]["new_exposed"] for h in history[1:]]}],
        }))
        lines.append("")

        lines.append("## 3. 最终格局差在哪（传播扩散汇总）" if zh else "## 3. Diffusion Summary")
        lines.append("")
        if narr.get("sec3_prose"):
            lines.append(narr["sec3_prose"])
            lines.append("")
        lines.append("| 指标 | 数值 |" if zh else "| Metric | Value |")
        lines.append("|---|---:|")
        lines.append(f"| {'网络总节点数' if zh else 'Population'} | {spec['network_params']['population']:,} |")
        if kpis.get("total_edges"):
            lines.append(f"| {'实测图谱社交连边' if zh else 'Simulated social edges'} | {kpis['total_edges']:,} |")
        lines.append(f"| {'最终累计触达' if zh else 'Final reach'} | {kpis['final_reach']:,} ({_pct(kpis['final_reach_rate'])}) |")
        if kpis.get("total_reshares"):
            lines.append(f"| {'受众二次转发人次' if zh else 'Audience reshares'} | {kpis['total_reshares']:,} |")
        lines.append(f"| {'扩散峰值回合' if zh else 'Peak wave'} | 第 {kpis['peak_round']} {ru}（新增 {kpis['peak_new_exposed']}） |")
        lines.append(f"| {'末期情绪指数' if zh else 'Final sentiment'} | {kpis['final_sentiment']:+.2f} |")
        lines.append("")
        kol_board = results.get("kol_leaderboard") or []
        if kol_board:
            lines.append("### 核心 KOL 节点实测扩散贡献（Top 5）" if zh else "### Top KOL Hub Diffusion Impact")
            lines.append("")
            lines.append("| 核心 KOL 节点 | 图谱关注粉丝 | 直接首次触达 | 末轮情绪 | 末轮策略动作 |" if zh else "| KOL Hub | Graph Followers | Direct Exposures | Final Sentiment | Final Action |")
            lines.append("|---|---:|---:|---:|---|")
            for kb in kol_board[:5]:
                lines.append(f"| {kb['name']} | {kb['followers']:,} | {kb['direct_exposures']:,} | {kb['final_sentiment']:+.2f} | `{kb['last_action']}` |")
            lines.append("")

    # ── 4. 现实里的摩擦与关键回合复盘 (matches Personal Decision Section 4) ──
    lines.append("## 4. 现实里的摩擦与关键回合复盘" if zh else "## 4. Real-world friction & turning points")
    lines.append("")
    if narr.get("sec4_prose"):
        lines.append(narr["sec4_prose"])
        lines.append("")
    if eval_rec and eval_rec.get("scenario_histories"):
        lines.extend([
            "以下摘录为原策略情景中记录的角色出招理由。对照分支的结算结果见第一章。"
            if zh else "These are the actors’ recorded reasons in the baseline. See section 1 for the alternate settlement.",
            "",
        ])
    shown = 0
    for h in history[1:]:
        mvs = h.get("moves") or []
        if not mvs:
            continue
        if h["round"] in (1, 2, max(2, spec["rounds"] // 2), spec["rounds"]) or shown < 4:
            parts = [f"**{m['name']}**（`{m['action']}`）：{m['rationale']}" for m in mvs]
            lines.append(f"- **第 {h['round']} {ru}**：" + "；".join(parts) if zh else f"- **{ru} {h['round']}**: " + "; ".join(parts))
            shown += 1
    lines.append("")

    # ── 5. 做决定前，先核实什么 (matches Personal Decision Section 5) ──
    lines.append("## 5. 做决定前，先核实什么" if zh else "## 5. Before you decide")
    lines.append("")
    if narr.get("sec5_prose"):
        lines.append(narr["sec5_prose"])
        lines.append("")
    for lim in spec.get("limitations") or []:
        lines.append(f"- {lim}")
    lines.append("")

    # ── Appendix (full 5-block audit trail matching Personal Decision & Experiment depth) ──
    lines.append("## 附录" if zh else "## Appendix")
    lines.append("")

    # A1. Protocol & parameters
    lines.append("### 沙盘设计与参数口径" if zh else "### Sandbox Design & Parameters")
    lines.append("")
    sub_name_zh = {"game": "多方动态博弈 / 价格战", "market": "稀缺资源撮合 / 竞价出清", "network": "社交网络传播 / 舆情扩散"}[sub]
    if zh:
        lines.append(f"- **沙盘类型与周期**：`{sub_name_zh}`（`{sub}`），共推演 **{spec['rounds']} {ru}**，参与核心主体 **{len(spec['actors'])}** 方。")
        lines.append(f"- **AI 实时决策完成度**：**{kpis['llm_ok_rounds']}/{spec['rounds']}** {ru}由独立 AI 角色依据上一{ru}真实结算状态实时出招，数值由 Python 结算引擎严格计算，未做编造。")
        if sub == "game":
            lines.append(f"- **基准市场规模**：每{ru}总需求池 `{int(plan['world_init'].get('market_volume', 10000)):,}` 单，币种 `{cur}`。")
        elif sub == "market":
            mp = spec["market_params"]
            lines.append(f"- **供需规模**：每{ru}固定供给 `{mp['supply_units']:,}` 单位（{mp['item_label']}），需求池 `{mp['demand_agents']:,}` 名异质买家，基准价 `{_fmt_num(mp['base_price'], cur, True)}`。")
        else:
            np_ = spec["network_params"]
            lines.append(f"- **网络拓扑规模**：总节点 `{np_['population']:,}` 人，其中高杠杆 KOL 节点 `{np_['kol_count']}` 个，初始触达 `{np_['initial_exposed']}` 人，初始情绪 `{np_['initial_sentiment']:+.2f}`。")
        lines.append(f"- **随机种子**：`{plan.get('seed')}`（用于初始化分布与扰动，保证可复现）")
        lines.append("- **合规说明**：本沙盘结果反映设定激励与结算规则下的动态演化趋势，不构成真实商业承诺或投资建议。")
    else:
        lines.append(f"- **Sandbox mode**: `{sub}` over **{spec['rounds']} {ru}s** with **{len(spec['actors'])}** active actors.")
        lines.append(f"- **Live AI completion**: **{kpis['llm_ok_rounds']}/{spec['rounds']}** rounds driven by live AI decisions; all numbers computed strictly in Python.")
        lines.append(f"- **Seed**: `{plan.get('seed')}`")
    lines.append("")

    # A2. Actors initial profile table
    lines.append("### 参与方初始档案与激励设定" if zh else "### Actor Initial Profiles & Incentives")
    lines.append("")
    if sub == "game":
        lines.append("| 参与方 | 角色与策略定位 | 策略倾向 | 初始定价 | 单位成本 | 初始份额 | 初始现金储备 |" if zh else "| Actor | Role | Bias | Init Price | Unit Cost | Init Share | Cash Reserve |")
        lines.append("|---|---|---|---:|---:|---:|---:|")
        for a in spec["actors"]:
            lines.append(
                f"| {a['name']} | {a['role']} | `{a['strategy_bias']}` | "
                f"{_fmt_num(a['initial_price'], cur, True)} | {_fmt_num(a['unit_cost'], cur, True)} | "
                f"{_pct(a['initial_share'])} | {_fmt_num(a['cash_reserve'], cur, True)} |"
            )
    else:
        lines.append("| 参与方 | 角色与核心激励 | 策略倾向 |" if zh else "| Actor | Role & Incentives | Bias |")
        lines.append("|---|---|---|")
        for a in spec["actors"]:
            lines.append(f"| {a['name']} | {a['role']} | `{a['strategy_bias']}` |")
    lines.append("")

    # A3. Python deterministic transition rules
    lines.append("### Python 严格结算机制说明" if zh else "### Deterministic Python Transition Mechanics")
    lines.append("")
    if sub == "game":
        if zh:
            lines.append("- **有效消费者价格**：每轮 `有效价 = 挂牌定价 - 单单补贴`，用户需求按 Logit 价格弹性（`β = 0.18`）与存量份额惯性（45% 粘性 + 55% 当期迁移）重新分配市场份额。")
            lines.append("- **利润与现金流核算**：每轮 `当轮利润 = (总需求池 × 本轮份额) × (定价 - 补贴 - 单位成本)`，严格累加至累计利润并实时扣减/增厚现金储备。")
        else:
            lines.append("- **Market share**: Logit choice on effective price (`price - subsidy`, `beta=0.18`) blended 55/45 with prior-round share inertia.")
            lines.append("- **Profit & cash**: `round_profit = volume * share * (price - subsidy - unit_cost)`, accumulated into cumulative profit and cash reserve.")
    elif sub == "market":
        if zh:
            lines.append("- **异质保留价分布**：需求方按高紧迫度（30%，保留价 1.15–1.75× 基准价）与价格敏感型（70%，0.60–1.20× 基准价）分层生成。")
            lines.append("- **边际出清价**：每轮筛选保留价高于挂牌价的有效需求；若超额认购，按最高支付意愿优先撮合至供给上限，成交出清价取最后一位中标者的边际保留价，其余计入未满足排队需求。")
        else:
            lines.append("- **Demand heterogeneity**: 30% high-urgency (1.15–1.75× base) and 70% price-sensitive (0.60–1.20× base) reservation prices.")
            lines.append("- **Clearing rule**: Highest-WTP eligible bidders fill scarce supply; clearing price equals marginal winning WTP when oversubscribed.")
    else:
        if zh:
            lines.append("- **千人社交图谱 ABM 建模**：在 Python 中真实构建含幂律 KOL 关注边与小世界好友邻接边的个体网络（每节点独立持有情绪值、敏感度与转发阈值），逐轮沿真实连边结算触达、情绪偏移与二次转发。")
            lines.append("- **分层混合 AI 决策**：每轮由品牌官方与全部核心 KOL 枢纽节点各自依据当前图谱统计实时决策并输出独立点评，最终触达率、负面占比与扩散峰值均由全部个体节点状态自下而上实时汇总。")
        else:
            lines.append("- **Graph-based ABM diffusion**: Builds an explicit N-node social graph (power-law KOL follow edges + small-world peer edges) where each node carries individual sentiment, sensitivity, and reshare thresholds.")
            lines.append("- **Hybrid AI decisions**: Each round drives the brand actor and concrete KOL hubs via batched live LLM decisions, aggregating reach, sentiment, and reshares bottom-up across all simulated nodes.")
    lines.append("")

    # A4. Full round-by-round table
    lines.append("### 逐轮完整数值记录" if zh else "### Complete Round-by-Round Table")
    lines.append("")
    if sub == "game":
        hdr = [f"{ru}"] + [f"{a['name']}（定价/补贴/份额/当轮利润/累计利润）" if zh else f"{a['name']} (Price/Sub/Share/Profit/Cum)" for a in spec["actors"]]
        lines.append("| " + " | ".join(hdr) + " |")
        lines.append("|---:|" + "---:|" * len(spec["actors"]))
        for h in history:
            cells = [str(h["round"])]
            for a in spec["actors"]:
                m = (h["metrics"].get(a["id"]) or {})
                cells.append(
                    f"{_fmt_num(m.get('price', 0), cur, True)} / {_fmt_num(m.get('subsidy', 0), cur, True)} / "
                    f"{_pct(m.get('share', 0))} / {_fmt_num(m.get('round_profit', 0), cur, True)} / {_fmt_num(m.get('cum_profit', 0), cur, True)}"
                )
            lines.append("| " + " | ".join(cells) + " |")
    elif sub == "market":
        lines.append(f"| {ru} | 挂牌价 | 出清价 | 成交量 | 成交率 | 未满足需求 | 本轮成交额 |" if zh else f"| {ru} | Ask | Clearing | Matched | Fill Rate | Unmet | Revenue |")
        lines.append("|---:|---:|---:|---:|---:|---:|---:|")
        for h in history[1:]:
            m = h["metrics"]
            lines.append(
                f"| {h['round']} | {_fmt_num(m.get('ask_price', 0), cur, True)} | {_fmt_num(m['clearing_price'], cur, True)} | "
                f"{m['matched']} | {_pct(m['fill_rate'])} | {m['unmet_demand']} | {_fmt_num(m['revenue'], cur, True)} |"
            )
    else:
        lines.append(f"| {ru} | 累计触达 | 触达率 | 本轮新增 | 情绪指数 | 负面占比 |" if zh else f"| {ru} | Reach | Reach % | New | Sentiment | Negative % |")
        lines.append("|---:|---:|---:|---:|---:|---:|")
        for h in history:
            m = h["metrics"]
            lines.append(
                f"| {h['round']} | {m['exposed']:,} | {_pct(m['reach_rate'])} | {m['new_exposed']:,} | {m['sentiment']:+.2f} | {_pct(m['negative_share'])} |"
            )
    lines.append("")

    # A5. Full actor decision log
    lines.append("### 逐轮参与方出招完整日志" if zh else "### Round-by-Round Actor Decision Log")
    lines.append("")
    lines.append(f"| {ru} | 参与方 | 行动 | 决策理由 |" if zh else f"| {ru} | Actor | Action | Rationale |")
    lines.append("|---:|---|---|---|")
    for h in history[1:]:
        for m in h.get("moves") or []:
            rat = (m.get("rationale") or "—").replace("|", "/")
            lines.append(f"| {h['round']} | {m['name']} | `{m['action']}` | {rat} |")
    lines.append("")

    md = "\n".join(lines).strip() + "\n"
    return {
        "title": title,
        "summary": spec["summary"],
        "markdown": md,
        "narrative_audit": {"template": "sandbox", "submode": sub, "llm_ok": kpis["llm_ok_rounds"], "rounds": spec["rounds"]},
    }
