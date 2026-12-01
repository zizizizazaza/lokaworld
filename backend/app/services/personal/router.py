"""
router.py — Unified semantic router for all simulation requests entering the
Personal Decision studio.

Classifies any free-text question into one of four orthogonal simulation modes:
  - "personal"   : Single-actor multi-option decision / life ledger (generic_engine / repeat_attempt)
  - "experiment" : Controlled factorial experiment / blind audit (experiment_engine)
  - "survey"     : Synthetic audience survey / market research / WTP pricing (survey_engine)
  - "sandbox"    : Multi-round interactive simulation (sandbox_engine), with submodes:
                   * "game"    (dynamic game theory, price war, negotiation)
                   * "market"  (scarce resource auction, matching, queueing)
                   * "network" (social network diffusion, viral spread, PR crisis)

Design:
  1. Explicit `force_mode` always wins (used when the user switches engine on the intake card).
  2. Fast rule hints catch clear deterministic cases and serve as an offline/failure fallback.
  3. A lightweight, low-temperature LLM semantic classifier handles natural-language prompts
     with clear priority rules for hybrid questions:
       sandbox (interactive rounds/scarcity/network) > experiment (controlled factorial audit)
       > survey (synthetic audience sampling / WTP) > personal (single-actor decision).
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, Optional, Tuple

CompleteFn = Callable[[str, str], str]

VALID_MODES = ("personal", "experiment", "survey", "sandbox")
VALID_SANDBOX_SUBMODES = ("game", "market", "network")

MODE_LABELS: Dict[str, Dict[str, str]] = {
    "personal":   {"zh": "单人多方案决策", "en": "Personal decision"},
    "experiment": {"zh": "受控对照实验",   "en": "Controlled experiment"},
    "survey":     {"zh": "合成受众调研",   "en": "Synthetic audience survey"},
    "sandbox":    {"zh": "多轮交互沙盘",   "en": "Multi-round sandbox"},
}

SUBMODE_LABELS: Dict[str, Dict[str, str]] = {
    "game":    {"zh": "动态博弈 / 价格战 / 谈判", "en": "Dynamic game / negotiation"},
    "market":  {"zh": "稀缺撮合 / 拍卖 / 排队",   "en": "Market clearing / auction / queue"},
    "network": {"zh": "社交网络传播 / 舆论扩散",  "en": "Social network diffusion"},
}


# ────────────────────────────────────────── heuristic signals ──

_SURVEY_RX = [
    r"(?:生成|模拟|抽样|招募|调研|调查)\s*\d+\s*(?:个|名|位)?(?:虚拟)?(?:用户|消费者|受众|人群|居民|受访者|顾客|样本|买家)",
    r"(?:问卷|调研|市场调查|消费者调查|受众调研|用户调研|民意调查)",
    r"(?:购买意愿|付费意愿|支付意愿|愿付价格|最高愿付|价格弹性|定价测试|定价策略|WTP|willingness\s+to\s+pay)",
    r"(?:synthetic\s+(?:survey|audience|respondents?|consumers?)|market\s+research|pricing\s+survey|demand\s+curve)",
    r"(?:按.{0,12}(?:人口|城市|年龄|收入)结构).{0,24}(?:用户|消费者|人群|受访者)",
]

_SANDBOX_GAME_RX = [
    r"(?:价格战|补贴战|商战|军备竞赛|寡头竞争|双寡头|多方博弈|动态博弈|重复博弈|纳什均衡|博弈论)",
    r"(?:劳资谈判|薪资谈判|买卖谈判|多轮谈判|多轮议价|讨价还价|报价|还价|拉锯战)",
    r"(?:两家|三家|多家).{0,16}(?:平台|公司|企业|品牌|对手).{0,24}(?:降价|补贴|观望|出招|应对|份额|利润)",
    r"(?:price\s+war|subsidy\s+war|game\s+theory|nash\s+equilibrium|multi-?round\s+(?:game|negotiation|bargaining))",
]

_SANDBOX_MARKET_RX = [
    r"(?:拍卖|竞拍|竞价|出价|荷兰式|英式拍卖|密封投标|招投标|抢购|秒杀|限量发售)",
    r"(?:供需撮合|动态加价|网约车.{0,12}乘客|司机.{0,12}乘客|房源.{0,12}买家|套房.{0,12}买家|床位|号源)",
    r"(?:排队|拥堵|拥塞|等待队列|高峰期.{0,16}(?:车|乘客|排队|调度)|市场出清|稀缺资源)",
    r"(?:auction|bidding\s+war|market\s+clearing|matching\s+market|surge\s+pricing|queueing|congestion)",
]

_SANDBOX_NETWORK_RX = [
    r"(?:社交网络|关系网络|传播网络|信息茧房|口碑裂变|病毒式传播|裂变传播|转发|扩散|引爆)",
    r"(?:公关危机|舆情危机|辟谣|谣言传播|热搜|舆论扩散|KOL|意见领袖|大V|网红).{0,24}(?:天|轮|小时|传播|转发|情绪|触达)",
    r"(?:social\s+network|viral\s+(?:spread|diffusion|marketing)|information\s+cascade|pr\s+crisis|epidemic\s+spread|kol\s+network)",
]

_ROUND_HINT_RX = r"(?:\d+\s*(?:轮|天|周|回合|期|rounds?|turns?|days?))"


def _count_hits(text: str, patterns: list[str]) -> int:
    return sum(1 for p in patterns if re.search(p, text, re.IGNORECASE))


def _heuristic_route(question: str) -> Dict[str, Any]:
    """Conservative rule-based fallback classifier."""
    q = (question or "").strip()
    if not q:
        return {"mode": "personal", "submode": None, "confidence": 0.5, "reason": "Empty question", "source": "heuristic"}

    # Check sandbox submodes first (interactive mechanics have highest priority)
    g_hits = _count_hits(q, _SANDBOX_GAME_RX)
    m_hits = _count_hits(q, _SANDBOX_MARKET_RX)
    n_hits = _count_hits(q, _SANDBOX_NETWORK_RX)
    has_rounds = bool(re.search(_ROUND_HINT_RX, q, re.IGNORECASE))

    sandbox_scores = {"game": g_hits, "market": m_hits, "network": n_hits}
    best_sub = max(sandbox_scores, key=lambda k: sandbox_scores[k])
    if sandbox_scores[best_sub] >= 2 or (sandbox_scores[best_sub] >= 1 and has_rounds):
        return {
            "mode": "sandbox",
            "submode": best_sub,
            "confidence": 0.85 if sandbox_scores[best_sub] >= 2 else 0.72,
            "reason": f"Matched multi-round {best_sub} interaction signals",
            "source": "heuristic",
        }

    # Check controlled factorial experiment
    try:
        from . import experiment_engine as _ee
    except ImportError:
        import experiment_engine as _ee  # type: ignore
    if _ee.is_experiment_question(q):
        return {
            "mode": "experiment",
            "submode": None,
            "confidence": 0.9,
            "reason": "Matched controlled factorial experiment structure",
            "source": "heuristic",
        }

    # Check synthetic audience survey / WTP
    s_hits = _count_hits(q, _SURVEY_RX)
    if s_hits >= 1:
        return {
            "mode": "survey",
            "submode": None,
            "confidence": 0.84 if s_hits >= 2 else 0.72,
            "reason": "Matched synthetic audience survey / willingness-to-pay signals",
            "source": "heuristic",
        }

    # Single-hit sandbox without explicit rounds still counts if clearly interactive
    if sandbox_scores[best_sub] >= 1:
        return {
            "mode": "sandbox",
            "submode": best_sub,
            "confidence": 0.68,
            "reason": f"Matched interactive {best_sub} simulation signal",
            "source": "heuristic",
        }

    return {
        "mode": "personal",
        "submode": None,
        "confidence": 0.75,
        "reason": "Single-actor decision / comparison",
        "source": "heuristic",
    }


# ────────────────────────────────────────── LLM semantic classifier ──

_ROUTER_SYS = """You are a simulation architecture router. Classify the user's question into the single best underlying simulation engine.

Engines (in priority order when a question mixes elements):
1. "sandbox": Multi-round interactive simulation where outcomes depend on actors reacting to each other across rounds, scarce-resource competition, or network topology.
   Must also pick `submode`:
   - "game": Dynamic game theory, price/subsidy war, oligopoly competition, multi-round negotiation/bargaining.
   - "market": Scarce resource matching, auction/bidding, surge pricing, queueing/congestion where taking a unit removes it for others.
   - "network": Social network diffusion, viral marketing, PR crisis spread, rumor/sentiment propagation across KOLs and followers.
2. "experiment": Controlled factorial / A/B / blind audit experiment with manipulated variables (e.g., 3x3x3 resume audit, ad copy A/B test) where fictional subjects are evaluated blindly to measure causal/relative preference differences across controlled factors.
3. "survey": Synthetic audience survey, market research, product concept test, or willingness-to-pay (WTP) / pricing elasticity study across a population of virtual consumers/segments (independent respondents, no cross-round competition or factorial blinding).
4. "personal": Single-actor life/career/financial/business decision comparing 2–4 concrete options for one person or household (e.g., startup vs job, MBA vs stay, buy vs rent, relocate vs stay).

Return ONLY a valid JSON object:
{
  "mode": "personal" | "experiment" | "survey" | "sandbox",
  "submode": "game" | "market" | "network" | null,
  "confidence": 0.0 to 1.0,
  "reason": "one short sentence in the user's language explaining why"
}"""


def _parse_json(raw: str) -> Optional[Dict[str, Any]]:
    if not raw:
        return None
    s = raw.strip()
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", s, re.DOTALL)
    if m:
        s = m.group(1)
    else:
        i, j = s.find("{"), s.rfind("}")
        if i != -1 and j > i:
            s = s[i:j + 1]
    try:
        obj = json.loads(s)
        return obj if isinstance(obj, dict) else None
    except Exception:  # noqa: BLE001
        return None


def route_question(
    question: str,
    complete_fn: Optional[CompleteFn] = None,
    *,
    force_mode: Optional[str] = None,
    force_submode: Optional[str] = None,
) -> Dict[str, Any]:
    """Classify a question into one of the four simulation engines.

    Always returns a valid dict:
      {mode, submode, confidence, reason, source}
    """
    q = (question or "").strip()

    # 1. Explicit user override on the intake card
    if force_mode and str(force_mode).strip().lower() in VALID_MODES:
        fm = str(force_mode).strip().lower()
        sub = None
        if fm == "sandbox":
            if force_submode and str(force_submode).strip().lower() in VALID_SANDBOX_SUBMODES:
                sub = str(force_submode).strip().lower()
            else:
                h = _heuristic_route(q)
                sub = h["submode"] if h["submode"] in VALID_SANDBOX_SUBMODES else "game"
        return {
            "mode": fm,
            "submode": sub,
            "confidence": 1.0,
            "reason": "User selected simulation engine",
            "source": "forced",
        }

    heur = _heuristic_route(q)

    # 2. If we have an LLM, run semantic classification
    if complete_fn is not None and q:
        try:
            raw = complete_fn(_ROUTER_SYS, f"Question:\n{q}\n\nClassify into JSON.")
            obj = _parse_json(raw)
            if obj:
                mode = str(obj.get("mode") or "").strip().lower()
                if mode in VALID_MODES:
                    sub = str(obj.get("submode") or "").strip().lower() or None
                    if mode == "sandbox":
                        if sub not in VALID_SANDBOX_SUBMODES:
                            sub = heur["submode"] if heur["submode"] in VALID_SANDBOX_SUBMODES else "game"
                    else:
                        sub = None
                    try:
                        conf = max(0.0, min(1.0, float(obj.get("confidence", 0.8))))
                    except (TypeError, ValueError):
                        conf = 0.8
                    reason = str(obj.get("reason") or "").strip()[:200] or heur["reason"]
                    return {
                        "mode": mode,
                        "submode": sub,
                        "confidence": round(conf, 2),
                        "reason": reason,
                        "source": "llm",
                    }
        except Exception:  # noqa: BLE001
            pass

    return heur
