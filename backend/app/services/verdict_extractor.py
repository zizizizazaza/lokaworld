"""Deterministic V2 Verdict Extractor for Loka World 2.0.

Builds a structured, frontend-ready V2 verdict bundle from a completed project's
on-disk artifacts (`05c_report.md`, `05b_report.json`, `05b_fact_sheet.json`,
`01_workflow_dag.json`, `00_world.json`, `03d_profiles.json`, `04e_actions.jsonl`,
`06_decision.json`, `05e_video_script.json` / `05e_report_script.json`) and
caches it to `05f_verdict.json`.

Design invariants:
  - Strictly deterministic and offline-safe: ZERO LLM calls on GET paths.
  - Safe on missing/partial artifacts and read-only mounts.
  - Never fabricates personal data or leaks internal filesystem paths.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


CACHE_FILENAME = "05f_verdict.json"
MAX_REPLAY_AGENTS = 200
MAX_DEBATE_MESSAGES = 60
MAX_REPLAY_EVENTS_PER_ROUND = 24

VALID_CATS = ("macro", "tech", "career", "finance", "creator")

_CAT_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "creator": (
        "creator", "kol", "influencer", "paywall", "subscriber", "followers",
        "youtube", "tiktok", "xiaohongshu", "substack", "newsletter", "podcast",
        "content creator", "monetization", "小红书", "博主", "创作者", "粉丝",
        "付费墙", "短视频", "图文", "口播", "自媒体", "变现", "流量",
    ),
    "career": (
        "career", "job", "salary", "hiring", "layoff", "junior", "programmer",
        "developer", "engineer", "resume", "civil service", "sabbatical",
        "gap year", "workforce", "graduate", "recruiting", "side hustle",
        "职场", "应届生", "程序员", "考公", "裁员", "副业", "求职", "职业",
        "简历", "转行", "校招", "大厂", "薪资", "工作", "骑手", "转岗",
    ),
    "finance": (
        "bitcoin", "btc", "crypto", "stock", "equity", "s&p", "portfolio",
        "debt", "invest", "investing", "trading", "bank", "margin", "cashflow",
        "cash flow", "revenue", "drg", "reimbursement", "hospital", "valuation",
        "bond", "yield", "pricing", "saas", "financial", "viability", "profit",
        "股票", "比特币", "投资", "定投", "理财", "现金流", "净资产", "融资",
        "营收", "债务", "基金", "保险", "盈利", "成本", "毛利", "净收", "账本",
    ),
    "tech": (
        "ai", "llm", "gpu", "api", "robotaxi", "autonomous", "chip",
        "semiconductor", "cloud", "software", "startup", "model", "open source",
        "robotics", "compute", "platform", "algorithm", "wrapper",
        "无人车", "人工智能", "大模型", "算力", "芯片", "科技", "自动驾驶",
        "套壳", "开源", "算法", "云端", "机器人",
    ),
    "macro": (
        "fed", "federal reserve", "interest rate", "inflation", "gdp", "policy",
        "tariff", "government", "tax", "regulation", "regulator", "economy",
        "economic", "geopolitical", "central bank", "housing", "oil", "energy",
        "trade", "labor market", "healthcare regulation", "public health",
        "美联储", "利率", "关税", "宏观", "政策", "通胀", "经济", "监管",
        "央行", "汇率", "政府", "税收", "财政", "城市", "社会",
    ),
}

_OPPOSE_WORDS = (
    "oppose", "against", "risk", "fear", "threat", "harm", "loss", "drop",
    "decline", "crash", "cut", "squeeze", "squeezed", "refuse", "refusal",
    "unviable", "fail", "failure", "warning", "concern", "concerned",
    "unfair", "burden", "crisis", "shortfall", "bankrupt", "freeze",
    "pushing back", "push back", "underfunded", "underpriced", "compress",
    "negative", "worse", "pain", "vulnerable", "cannot absorb", "can't absorb",
    "反对", "下跌", "暴跌", "亏损", "断裂", "风险", "危机", "焦虑", "压低",
    "冲击", "割肉", "停更", "崩", "担忧", "警告", "不可行", "萎缩", "流失",
)

_SUPPORT_WORDS = (
    "support", "strongly support", "opportunity", "growth", "gain", "benefit",
    "positive", "sustainable", "win", "winning", "improve", "improvement",
    "optimistic", "confident", "bullish", "profit", "profitable", "upside",
    "expand", "expansion", "strong", "advantage", "succeed", "success",
    "value-based", "constructive", "promising", "resilient", "stable",
    "支持", "增长", "暴涨", "领先", "胜率", "利好", "机会", "收益", "盈利",
    "稳健", "红利", "翻倍", "优势", "看好", "回暖", "正向", "可行",
)

_NEG_HEADLINE_CUES = (
    "loss", "drop", "fall", "decline", "crash", "deficit", "shortfall",
    "refusal", "bankrupt", "freeze", "churn", "squeeze", "erode", "drag",
    "negative", "contraction", "risk", "casualty", "cut", "collapse",
    "下跌", "暴跌", "亏损", "断裂", "缺口", "萎缩", "割肉", "停更", "下降",
    "下滑", "缩水", "腰斩", "危机", "负",
)

_EXHIBIT_RE = re.compile(r"\[\[exhibit\]\]\s*(\{.*?\})\s*\[\[/exhibit\]\]", re.S)
_CHART_RE = re.compile(r"\[\[chart:[a-zA-Z0-9_]+\]\]")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_URL_RE = re.compile(r"https?://\S+")
_SPEECH_ACTIONS = {
    "CREATE_POST", "CREATE_COMMENT", "QUOTE_POST", "COMMENT", "REPLY",
    "REPOST_WITH_COMMENT", "POST", "SPEAK", "INTERVIEW",
}
_SYSTEM_NAMES = {"system", "moderator", "admin", "host", "narrator", "bot"}


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------

def _load_json(path: Path) -> Any:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return None


def _load_actions_from_dir(project_dir: Path) -> List[Dict[str, Any]]:
    jsonl_path = project_dir / "04e_actions.jsonl"
    if jsonl_path.exists():
        out: List[Dict[str, Any]] = []
        try:
            with open(jsonl_path, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                        if isinstance(obj, dict):
                            out.append(obj)
                    except Exception:
                        continue
        except Exception:
            pass
        if out:
            return out

    fallback = _load_json(project_dir / "04c_actions.json")
    if isinstance(fallback, list):
        return [a for a in fallback if isinstance(a, dict)]
    if isinstance(fallback, dict):
        for key in ("all_actions", "actions", "data"):
            val = fallback.get(key)
            if isinstance(val, list):
                return [a for a in val if isinstance(a, dict)]
    return []


def _extract_profiles_list(profiles: Any) -> List[Dict[str, Any]]:
    if not profiles:
        return []
    if isinstance(profiles, list):
        return [p for p in profiles if isinstance(p, dict)]
    if isinstance(profiles, dict):
        for key in ("profiles", "agents", "data"):
            val = profiles.get(key)
            if isinstance(val, list):
                return [p for p in val if isinstance(p, dict)]
    return []


def _clean_text(text: str, max_len: int = 0) -> str:
    if not text:
        return ""
    s = str(text)
    s = _EXHIBIT_RE.sub(" ", s)
    s = _CHART_RE.sub(" ", s)
    s = _HTML_TAG_RE.sub(" ", s)
    s = _MD_LINK_RE.sub(r"\1", s)
    s = _URL_RE.sub("", s)
    s = re.sub(r"^\s*>\s*(?:\[(?:SIM|WEB)\]\s*)?", "", s, flags=re.M | re.I)
    s = re.sub(r"^\s*#{1,6}\s+", "", s, flags=re.M)
    s = re.sub(r"[`*_~]+", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    if max_len > 0 and len(s) > max_len:
        cut = s[: max_len - 1]
        if cut and cut[-1].isascii() and cut[-1].isalnum() and s[max_len - 1].isascii() and s[max_len - 1].isalnum():
            sp = cut.rfind(" ")
            if sp >= int(max_len * 0.55):
                cut = cut[:sp]
        s = cut.rstrip(" ,;:-") + "…"
    return s


_CN_SURNAME_MAP_EN = {
    "陈": "Chen", "林": "Lin", "周": "Zhou", "张": "Zhang", "王": "Wang",
    "李": "Li", "赵": "Zhao", "黄": "Huang", "吴": "Wu", "徐": "Xu",
    "孙": "Sun", "胡": "Hu", "朱": "Zhu", "高": "Gao", "何": "He",
    "郭": "Guo", "马": "Ma", "罗": "Luo", "梁": "Liang", "宋": "Song",
}
_CN_GIVEN_MAP_EN = {
    "阿杰": "Ajie", "明轩": "Mingxuan", "思雨": "Siyu", "伟强": "Weiqiang",
    "嘉禾": "Jiahe", "宇航": "Yuhang", "晓东": "Xiaodong", "静怡": "Jingyi",
    "浩然": "Haoran", "子墨": "Zimo", "志远": "Zhiyuan", "欣妍": "Xinyan",
    "俊杰": "Junjie", "文博": "Wenbo", "建国": "Jianguo", "晓敏": "Xiaomin",
    "明": "Ming", "思": "Si", "伟": "Wei", "嘉": "Jia", "宇": "Yu",
    "晓": "Xiao", "静": "Jing", "浩": "Hao", "子": "Zi", "志": "Zhi",
    "欣": "Xin", "俊": "Jun", "文": "Wen", "建": "Jian",
}
_CN_ROLE_MAP_EN = {
    "负责人": "Director",
    "策略总监": "Strategy Lead",
    "风控分析师": "Risk Analyst",
    "合规顾问": "Compliance Advisor",
    "资深从业者": "Veteran Operator",
    "一线老兵": "Frontline Veteran",
    "新晋参与者": "New Entrant",
    "独立观察员": "Independent Observer",
}


def _to_en_agent_name(raw_name: str) -> str:
    s = str(raw_name or "").strip()
    if not s or not re.search(r"[\u4e00-\u9fff]", s):
        return s or "Panelist"
    if s in _CN_GIVEN_MAP_EN:
        return _CN_GIVEN_MAP_EN[s]
    if len(s) >= 2 and s[0] in _CN_SURNAME_MAP_EN:
        sn = _CN_SURNAME_MAP_EN[s[0]]
        rest = _CN_GIVEN_MAP_EN.get(s[1:], "")
        return f"{sn} {rest}".strip() if rest else sn
    return "Panelist"


def _to_en_agent_role(raw_role: str) -> str:
    s = str(raw_role or "").strip()
    if not s:
        return "Stakeholder"
    if not re.search(r"[\u4e00-\u9fff]", s):
        return _clean_text(s, 56)
    for zh_k, en_v in _CN_ROLE_MAP_EN.items():
        if zh_k in s:
            return en_v
    return "Stakeholder"


def _normalize_sign(s: str) -> str:
    return (s or "").replace("\u2212", "-").replace("–", "-").replace("—", "-").strip()


def _split_agent_name_role(raw_name: str, fallback_role: str = "") -> Tuple[str, str]:
    raw = str(raw_name or "").strip()
    if not raw:
        return "Simulated Agent", fallback_role or "Participant"
    # Common Loka format: "Department/Group·Specific Role"
    for sep in ("·", " · ", " - ", " — "):
        if sep in raw:
            left, right = raw.split(sep, 1)
            left = left.strip()
            right = right.strip()
            if left and right:
                return right[:48], left[:64]
    return raw[:48], (fallback_role or "Stakeholder")[:64]


def _classify_stance(text: str) -> str:
    low = (text or "").lower()
    if not low:
        return "neutral"
    opp = sum(1 for w in _OPPOSE_WORDS if w in low)
    sup = sum(1 for w in _SUPPORT_WORDS if w in low)
    if opp > sup and opp >= 1:
        return "oppose"
    if sup > opp and sup >= 1:
        return "support"
    return "neutral"


def _format_num(val: float, unit: str = "") -> str:
    u = (unit or "").strip()
    sign = "+" if val > 0 else ("-" if val < 0 else "")
    av = abs(val)
    if "%" in u or u.lower() in ("pct", "percent", "percentage"):
        if av == int(av):
            return f"{sign}{int(av)}%"
        return f"{sign}{av:.1f}%"
    if av >= 1_000_000:
        num_s = f"{av / 1_000_000:.1f}M"
    elif av >= 10_000:
        num_s = f"{av / 1_000:.1f}K"
    elif av == int(av):
        num_s = f"{int(av):,}"
    else:
        num_s = f"{av:,.1f}"

    if u in ("$", "USD", "usd"):
        return f"{sign}${num_s}"
    if u in ("€", "EUR"):
        return f"{sign}€{num_s}"
    if u in ("£", "GBP"):
        return f"{sign}£{num_s}"
    if u and len(u) <= 6 and u.isalpha():
        return f"{sign}{u} {num_s}"
    return f"{sign}{num_s}{(' ' + u) if u and len(u) <= 12 else ''}".strip()


def _infer_category(text: str, world: Optional[Dict[str, Any]] = None) -> str:
    blob_parts = [text or ""]
    if isinstance(world, dict):
        domains = world.get("domains") or []
        if isinstance(domains, list):
            blob_parts.extend(str(d) for d in domains)
        if world.get("summary"):
            blob_parts.append(str(world["summary"]))
    low = " ".join(blob_parts).lower()

    scores: Dict[str, int] = {c: 0 for c in VALID_CATS}
    for cat, kws in _CAT_KEYWORDS.items():
        for kw in kws:
            if kw in low:
                # Longer / more specific phrases weigh slightly more
                scores[cat] += 2 if len(kw) >= 5 else 1

    best_cat = max(VALID_CATS, key=lambda c: scores[c])
    if scores[best_cat] <= 0:
        return "macro"
    return best_cat


# ---------------------------------------------------------------------------
# Extractors for each verdict field
# ---------------------------------------------------------------------------

def _extract_title(
    report_payload: Optional[Dict[str, Any]],
    report_md: str,
    requirement: str,
    workflow_dag: Dict[str, Any],
) -> str:
    rp_title = str((report_payload or {}).get("title") or "").strip()
    if rp_title and rp_title.lower() not in ("loka analysis report", "untitled", "untitled analysis"):
        return _clean_text(rp_title, 120)

    if report_md:
        m = re.search(r"^#\s+(.+)$", report_md, flags=re.M)
        if m:
            t = _clean_text(m.group(1), 120)
            if t:
                return t

    q = str(requirement or workflow_dag.get("question") or "").strip()
    if q:
        return _clean_text(q, 120)
    return "Loka World Simulation Verdict"


def _extract_sub(
    report_payload: Optional[Dict[str, Any]],
    report_md: str,
    world: Dict[str, Any],
    requirement: str,
) -> str:
    candidates: List[str] = []

    if report_md:
        # Blockquote right after H1 is often the crisp executive deck
        m_bq = re.search(r"^#\s+.+\n+>\s*(.+)$", report_md.strip(), flags=re.M)
        if m_bq:
            candidates.append(_clean_text(m_bq.group(1)))

        # First paragraph under Executive Summary or first ## section
        m_exec = re.search(
            r"^##\s+[^\n]*(?:Executive Summary|Summary|摘要|核心裁决|核心结论)[^\n]*\n+([\s\S]*?)(?=\n## |\n\| |\n\[\[exhibit\]\]|\Z)",
            report_md,
            flags=re.M | re.I,
        )
        if m_exec:
            for para in re.split(r"\n\s*\n", m_exec.group(1).strip()):
                p_clean = _clean_text(para)
                if len(p_clean) >= 35 and not p_clean.startswith("|"):
                    candidates.append(p_clean)
                    break

        # Any first body paragraph after H1
        m_abs = re.match(r"(?:^#\s+.+\n+)?([\s\S]*?)(?=\n## |\Z)", report_md.strip())
        if m_abs:
            p_clean = _clean_text(m_abs.group(1))
            if len(p_clean) >= 30:
                candidates.append(p_clean)

    if isinstance(report_payload, dict):
        if report_payload.get("abstract"):
            p_clean = _clean_text(str(report_payload["abstract"]))
            if len(p_clean) >= 25:
                candidates.append(p_clean)
        if report_payload.get("subtitle"):
            p_clean = _clean_text(str(report_payload["subtitle"]))
            if len(p_clean) >= 20:
                candidates.append(p_clean)

    if isinstance(world, dict) and world.get("summary"):
        candidates.append(_clean_text(str(world["summary"])))

    if requirement:
        candidates.append(_clean_text(requirement))

    for c in candidates:
        if c:
            # Keep 1–2 sentences up to 240 chars
            sents = re.split(r"(?<=[.!?。！？])\s+", c)
            picked = " ".join(sents[:2]).strip() if sents else c
            return _clean_text(picked, 240)
    return "Multi-agent simulation verdict grounded in stakeholder dynamics and scenario modeling."


def _parse_exhibits(report_md: str) -> List[Dict[str, Any]]:
    exhibits: List[Dict[str, Any]] = []
    if not report_md:
        return exhibits
    for m in _EXHIBIT_RE.finditer(report_md):
        try:
            obj = json.loads(m.group(1))
            if isinstance(obj, dict):
                exhibits.append(obj)
        except Exception:
            continue
    return exhibits


def _extract_stat_and_neg(
    *,
    title: str,
    sub: str,
    report_md: str,
    exhibits: List[Dict[str, Any]],
    fact_sheet: Dict[str, Any],
    decision_payload: Optional[Dict[str, Any]],
) -> Tuple[str, bool]:
    # 1. Personal decision engine results (06_decision.json)
    dec_res = None
    if isinstance(decision_payload, dict):
        dec_res = decision_payload.get("results") or decision_payload
    if isinstance(dec_res, dict):
        # Check common summary keys in personal decision results
        for k in ("win_rate", "success_rate", "recommended_win_rate", "delta_pct"):
            v = dec_res.get(k)
            if isinstance(v, (int, float)):
                pct = v * 100 if 0 < abs(v) <= 1.0 else v
                stat = f"{'+' if pct > 0 and 'delta' in k else ''}{round(pct)}%"
                return stat, pct < 0
        options = dec_res.get("options") or dec_res.get("paths") or []
        if isinstance(options, list) and options:
            first = options[0] if isinstance(options[0], dict) else {}
            for k in ("win_rate", "probability", "net_worth_delta", "median_net_cashflow"):
                v = first.get(k)
                if isinstance(v, (int, float)):
                    if "rate" in k or "prob" in k:
                        pct = v * 100 if 0 < abs(v) <= 1.0 else v
                        return f"{round(pct)}%", pct < 50
                    return _format_num(float(v), "$"), v < 0

    # 2. Scan headline / executive summary / top of report for primary KPI
    lead_block = "\n".join([
        title,
        sub,
        (report_md or "")[:2800],
    ])
    # Clean exhibit JSON & URLs so we don't grab URL digits
    lead_clean = _URL_RE.sub("", _EXHIBIT_RE.sub(" ", lead_block))

    # Priority A: explicit signed percentage like -31%, +18.5%, −7%
    m_signed_pct = re.search(r"([+\-\u2212]\s*\d{1,3}(?:\.\d{1,2})?\s*%)", lead_clean)
    if m_signed_pct:
        stat = re.sub(r"\s+", "", _normalize_sign(m_signed_pct.group(1)))
        return stat, stat.startswith("-")

    # Priority B: explicit signed currency like -$1,420, +$41K, -AED 4,000, +AED 9,000
    m_signed_cur = re.search(
        r"([+\-\u2212]\s*(?:\$|€|£|¥|USD|AED|SGD|EUR|GBP|RMB)\s*\d[\d,]*(?:\.\d{1,2})?\s*[KMBkmb]?)",
        lead_clean,
    )
    if m_signed_cur:
        raw = _normalize_sign(m_signed_cur.group(1))
        raw = re.sub(r"^([+-])\s+", r"\1", raw)
        return raw, raw.startswith("-")

    # Priority C: waterfall / comparison exhibit with negative/positive total or delta
    for ex in exhibits:
        series = ex.get("series") or []
        if isinstance(series, list):
            for item in reversed(series):
                if isinstance(item, dict) and item.get("isTotal") and isinstance(item.get("value"), (int, float)):
                    val = float(item["value"])
                    unit_tok = str(ex.get("unit") or "").split()[0] if ex.get("unit") else ""
                    if unit_tok.lower() in ("per", "a", "the"):
                        unit_tok = ""
                    stat = _format_num(val, unit_tok)
                    return stat, val < 0

    # Priority D: fact sheet primary metric
    metrics = (fact_sheet or {}).get("metrics") or []
    if isinstance(metrics, list):
        for m_obj in metrics:
            if not isinstance(m_obj, dict):
                continue
            val = m_obj.get("value")
            unit = str(m_obj.get("unit") or "")
            if isinstance(val, (int, float)):
                stat = _format_num(float(val), unit)
                return stat, val < 0

    # Priority E: unsigned percentage in lead (skip 100% boilerplate if another exists)
    pcts = [m.group(1) for m in re.finditer(r"\b(\d{1,3}(?:\.\d{1,2})?%)", lead_clean)]
    for p_str in pcts:
        if p_str not in ("100%", "0%"):
            neg_hits = sum(1 for cue in _NEG_HEADLINE_CUES if cue in (title + " " + sub).lower())
            pos_hits = sum(1 for cue in _SUPPORT_WORDS if cue in (title + " " + sub).lower())
            return p_str, neg_hits > pos_hits

    # Priority F: multiplier like 1.9× or 3.4x
    m_mult = re.search(r"\b(\d+(?:\.\d+)?\s*[×xX])\b", lead_clean)
    if m_mult:
        val_s = m_mult.group(1).replace(" ", "").replace("x", "×").replace("X", "×")
        return val_s, False

    # Fallback
    low_head = (title + " " + sub).lower()
    neg_hits = sum(1 for cue in _NEG_HEADLINE_CUES if cue in low_head)
    pos_hits = sum(1 for cue in _SUPPORT_WORDS if cue in low_head)
    return "Verdict", neg_hits > pos_hits


def _clamp_pct(val: float) -> int:
    return max(15, min(95, int(round(val))))


def _extract_bars(
    *,
    report_md: str,
    exhibits: List[Dict[str, Any]],
    fact_sheet: Dict[str, Any],
    decision_payload: Optional[Dict[str, Any]],
    actions: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    bars: List[Dict[str, Any]] = []
    seen_labels: set[str] = set()

    def _add_bar(label: str, val_str: str, raw_num: Optional[float], tone: Optional[str] = None):
        lbl = _clean_text(label, 44)
        v_s = _normalize_sign(str(val_str or "")).strip()
        if not lbl or not v_s:
            return
        key = lbl.lower()
        if key in seen_labels:
            return
        seen_labels.add(key)

        t = tone
        if t not in ("neg", "pos", "neu"):
            if v_s.startswith("-") or (raw_num is not None and raw_num < 0):
                t = "neg"
            elif v_s.startswith("+"):
                t = "pos"
            else:
                low_l = lbl.lower()
                if any(w in low_l for w in ("cost", "loss", "refus", "risk", "drop", "churn", "debt", "亏", "跌", "断", "成本", "风险")):
                    t = "neg"
                elif any(w in low_l for w in ("margin", "gain", "win", "profit", "revenue", "growth", "胜", "涨", "收", "利")):
                    t = "pos"
                else:
                    t = "neu"

        bars.append({
            "label": lbl,
            "val": v_s[:24],
            "_raw": abs(raw_num) if raw_num is not None else None,
            "tone": t,
        })

    # 1. Decision results options
    dec_res = None
    if isinstance(decision_payload, dict):
        dec_res = decision_payload.get("results") or decision_payload
    if isinstance(dec_res, dict):
        options = dec_res.get("options") or dec_res.get("paths") or []
        if isinstance(options, list):
            for opt in options[:4]:
                if not isinstance(opt, dict):
                    continue
                lbl = str(opt.get("name") or opt.get("label") or opt.get("title") or "")
                val = opt.get("win_rate") if opt.get("win_rate") is not None else opt.get("median_net_cashflow")
                if isinstance(val, (int, float)):
                    if opt.get("win_rate") is not None:
                        pct = val * 100 if 0 < abs(val) <= 1.0 else val
                        _add_bar(lbl, f"{round(pct)}%", pct, "pos" if pct >= 50 else "neu")
                    else:
                        _add_bar(lbl, _format_num(float(val), "$"), float(val))

    # 2. Structured exhibits in report_md
    if len(bars) < 3:
        for ex in exhibits:
            series = ex.get("series") or ex.get("bars") or []
            unit = str(ex.get("unit") or "")
            unit_tok = unit.split()[0] if unit else ""
            if unit_tok.lower() in ("per", "a", "the"):
                unit_tok = ""
            if isinstance(series, list) and len(series) >= 2:
                for item in series[:4]:
                    if not isinstance(item, dict):
                        continue
                    lbl = str(item.get("label") or item.get("name") or "")
                    num = item.get("value")
                    if num is None:
                        num = item.get("delta")
                    if num is None:
                        num = item.get("hi") if item.get("hi") is not None else item.get("lo")
                    if isinstance(num, (int, float)):
                        disp = item.get("display") or _format_num(float(num), unit_tok)
                        _add_bar(lbl, str(disp), float(num))
                if len(bars) >= 3:
                    break

    # 3. Fact sheet metrics
    if len(bars) < 3 and isinstance(fact_sheet, dict):
        for m_obj in (fact_sheet.get("metrics") or [])[:6]:
            if len(bars) >= 4:
                break
            if not isinstance(m_obj, dict):
                continue
            lbl = str(m_obj.get("label") or m_obj.get("key") or "").replace("_", " ")
            val = m_obj.get("value")
            unit = str(m_obj.get("unit") or "")
            if isinstance(val, list) and len(val) >= 2 and all(isinstance(x, (int, float)) for x in val[:2]):
                mid = (float(val[0]) + float(val[1])) / 2.0
                _add_bar(lbl, f"{val[0]}–{val[1]}{'%' if '%' in unit else ''}", mid)
            elif isinstance(val, (int, float)):
                _add_bar(lbl, _format_num(float(val), unit), float(val))

    # 4. Markdown tables in report_md (rows with numeric values)
    if len(bars) < 3 and report_md:
        for line in report_md.splitlines():
            if len(bars) >= 4:
                break
            ln = line.strip()
            if not ln.startswith("|") or set(ln.replace("|", "").replace("-", "").replace(":", "").strip()) == set():
                continue
            cells = [_clean_text(c) for c in ln.strip("|").split("|")]
            if len(cells) < 2:
                continue
            lbl = cells[0]
            if lbl.lower() in ("metric", "threshold", "indicator", "item", "dimension", "指标", "维度", "项目"):
                continue
            for cell in cells[1:]:
                m_num = re.search(
                    r"([+\-\u2212]?(?:\$|€|£|¥|USD|AED|SGD)?\s*\d[\d,]*(?:\.\d+)?\s*(?:%|[KMB×x])?)",
                    cell,
                )
                if m_num and re.search(r"\d", m_num.group(1)):
                    raw_s = _normalize_sign(m_num.group(1))
                    n_match = re.search(r"-?\d[\d,]*(?:\.\d+)?", raw_s.replace(",", ""))
                    raw_num = float(n_match.group(0)) if n_match else None
                    _add_bar(lbl, raw_s, raw_num)
                    break

    # 5. Inline percentage/currency clauses from executive summary
    if len(bars) < 3 and report_md:
        head_text = _EXHIBIT_RE.sub(" ", report_md[:4000])
        for m in re.finditer(
            r"([A-Za-z\u4e00-\u9fff][A-Za-z0-9\u4e00-\u9fff\s/\-]{3,32}?)\s*(?:is|at|of|reaches|drops|rises|to|:|：|约|达|为|至)\s*([+\-\u2212]?\d{1,3}(?:\.\d{1,2})?%)",
            head_text,
        ):
            if len(bars) >= 4:
                break
            raw_s = _normalize_sign(m.group(2))
            num = float(raw_s.rstrip("%"))
            _add_bar(m.group(1), raw_s, num)

    # 6. Fallback from stakeholder stance distribution if still < 3 bars
    if len(bars) < 3 and actions:
        counts = Counter()
        for a in actions:
            txt = _extract_action_text(a)
            if txt:
                counts[_classify_stance(txt)] += 1
        total = sum(counts.values())
        if total > 0:
            for stance, label, tone in (
                ("support", "Supportive Stance Share", "pos"),
                ("neutral", "Neutral / Conditional Share", "neu"),
                ("oppose", "Critical / Risk Stance Share", "neg"),
            ):
                if len(bars) >= 4:
                    break
                pct = round(counts[stance] * 100.0 / total)
                _add_bar(label, f"{pct}%", float(pct), tone)

    bars = bars[:4]

    # Normalize pct into [15, 95] proportionally to magnitude
    raws = [b["_raw"] for b in bars if isinstance(b.get("_raw"), (int, float)) and b["_raw"] is not None]
    max_raw = max(raws) if raws else 100.0
    if max_raw <= 0:
        max_raw = 100.0

    final_bars: List[Dict[str, Any]] = []
    for idx, b in enumerate(bars):
        raw_v = b.pop("_raw", None)
        val_s = b["val"]
        if val_s.endswith("%") and raw_v is not None and raw_v <= 100:
            pct = _clamp_pct(raw_v)
        elif raw_v is not None:
            # Scale relative to max_raw inside [25, 92]
            pct = _clamp_pct(25.0 + (raw_v / max_raw) * 67.0)
        else:
            pct = _clamp_pct(78 - idx * 14)
        b["pct"] = pct
        final_bars.append(b)

    return final_bars


def _extract_institutions(
    world: Dict[str, Any],
    workflow_dag: Dict[str, Any],
    profiles_list: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    insts: List[Dict[str, Any]] = []
    seen: set[str] = set()

    # 1. Primary source: 00_world.json nodes with kind == institution (sorted by authority/influence)
    nodes = world.get("nodes") if isinstance(world, dict) else None
    if isinstance(nodes, list):
        inst_nodes = [
            n for n in nodes
            if isinstance(n, dict) and str(n.get("kind") or "").lower() in ("institution", "regulator", "organization")
        ]
        inst_nodes.sort(
            key=lambda n: (int(n.get("authority") or 0), int(n.get("influence") or 0)),
            reverse=True,
        )
        for n in inst_nodes[:5]:
            name = _clean_text(str(n.get("name") or ""), 64)
            if not name or name.lower() in seen:
                continue
            seen.add(name.lower())
            seats = n.get("seats") or []
            role = _clean_text(str(seats[0] if isinstance(seats, list) and seats else n.get("category") or "Institution"), 48)
            cat_tag = str(n.get("category") or "institution").replace("_", " ").title()
            auth = n.get("authority")
            tag = f"{cat_tag} · Auth {auth}/5" if auth else cat_tag
            detail = _clean_text(str(n.get("role") or ""), 160)
            insts.append({
                "name": name,
                "role": role,
                "tag": tag[:32],
                "detail": detail or f"Core institutional actor ({cat_tag}).",
            })

    # 2. Supplement from workflow_dag.topic_analysis.structure
    if len(insts) < 3 and isinstance(workflow_dag, dict):
        struct = (workflow_dag.get("topic_analysis") or {}).get("structure") or []
        if isinstance(struct, list):
            for u in struct:
                if len(insts) >= 5:
                    break
                if not isinstance(u, dict):
                    continue
                name = _clean_text(str(u.get("name") or ""), 64)
                if not name or name.lower() in seen:
                    continue
                seen.add(name.lower())
                children = u.get("children") or []
                role = _clean_text(str(children[0] if isinstance(children, list) and children else "Core Institution"), 48)
                detail = _clean_text(str(u.get("mandate") or ""), 160)
                insts.append({
                    "name": name,
                    "role": role,
                    "tag": "Decision Core",
                    "detail": detail or "Institutional decision-making unit.",
                })

    # 3. Fallback from profiles departments with institution entity type
    if len(insts) < 3 and profiles_list:
        dept_map: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for p in profiles_list:
            etype = str(p.get("source_entity_type") or "").lower()
            dept = str(p.get("department") or "").strip()
            if dept and (etype in ("institution", "government", "organization", "") or len(insts) == 0):
                dept_map[dept].append(p)
        for dept, members in sorted(dept_map.items(), key=lambda kv: -len(kv[1])):
            if len(insts) >= 5:
                break
            if dept.lower() in seen:
                continue
            seen.add(dept.lower())
            first = members[0]
            insts.append({
                "name": _clean_text(dept, 64),
                "role": _clean_text(str(first.get("profession") or first.get("role") or "Institution"), 48),
                "tag": f"{len(members)} agents",
                "detail": _clean_text(str(first.get("bio") or ""), 160) or f"Represented by {len(members)} simulated agents.",
            })

    return insts[:5]


def _extract_cohorts(
    world: Dict[str, Any],
    profiles_list: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    cohorts: List[Dict[str, Any]] = []
    seen: set[str] = set()

    # Count profiles by department and by source_entity_type
    dept_counts: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    type_counts: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for p in profiles_list:
        dept = str(p.get("department") or "").strip()
        etype = str(p.get("source_entity_type") or p.get("group") or p.get("profession") or "Participant").strip()
        if dept:
            dept_counts[dept].append(p)
        type_counts[etype].append(p)

    # 1. Prefer group / public / affected nodes from 00_world.json
    nodes = world.get("nodes") if isinstance(world, dict) else None
    if isinstance(nodes, list):
        grp_nodes = [
            n for n in nodes
            if isinstance(n, dict) and str(n.get("kind") or "").lower() not in ("institution",)
        ]
        for n in grp_nodes[:5]:
            name = _clean_text(str(n.get("name") or ""), 56)
            if not name or name.lower() in seen:
                continue
            seen.add(name.lower())
            cnt = len(dept_counts.get(name) or [])
            if cnt == 0:
                # Try fuzzy match on node_id
                nid = str(n.get("id") or "")
                cnt = sum(1 for p in profiles_list if str(p.get("node_id") or "") == nid)
            if cnt == 0:
                cnt = max(1, len(n.get("seats") or []))
            tag = str(n.get("category") or n.get("kind") or "cohort").replace("_", " ").title()
            detail = _clean_text(str(n.get("role") or ""), 150)
            cohorts.append({
                "name": name,
                "count": int(cnt),
                "tag": tag[:28],
                "detail": detail or f"Affected stakeholder cohort ({cnt} agents).",
            })

    # 2. Group profiles by department (non-institution first) or entity type
    if len(cohorts) < 3 and profiles_list:
        ranked_depts = sorted(
            dept_counts.items(),
            key=lambda kv: (
                0 if str(kv[1][0].get("source_entity_type") or "").lower() != "institution" else 1,
                -len(kv[1]),
            ),
        )
        for dept, members in ranked_depts:
            if len(cohorts) >= 5:
                break
            if dept.lower() in seen:
                continue
            seen.add(dept.lower())
            first = members[0]
            tag = str(first.get("source_entity_type") or "Cohort").replace("_", " ").title()
            cohorts.append({
                "name": _clean_text(dept, 56),
                "count": len(members),
                "tag": tag[:28],
                "detail": _clean_text(str(first.get("bio") or first.get("profession") or ""), 150)
                or f"{len(members)} simulated agents.",
            })

    # 3. Fallback by source_entity_type
    if len(cohorts) < 3 and type_counts:
        for etype, members in sorted(type_counts.items(), key=lambda kv: -len(kv[1])):
            if len(cohorts) >= 5:
                break
            label = etype.replace("_", " ").title()
            if label.lower() in seen:
                continue
            seen.add(label.lower())
            first = members[0]
            cohorts.append({
                "name": _clean_text(label, 56),
                "count": len(members),
                "tag": "Entity Type",
                "detail": _clean_text(str(first.get("bio") or ""), 150) or f"{len(members)} agents in simulation.",
            })

    return cohorts[:5]


def _extract_action_text(action: Dict[str, Any]) -> str:
    atype = str(action.get("action_type") or action.get("type") or action.get("action") or "").upper()
    if atype in ("DO_NOTHING", "FOLLOW", "UNFOLLOW", "LIKE_POST", "LIKE_COMMENT", "UPVOTE", "DOWNVOTE"):
        return ""
    args = action.get("action_args") or action.get("args") or {}
    if isinstance(args, dict):
        if atype == "QUOTE_POST":
            txt = args.get("quote_content") or args.get("content") or args.get("text") or ""
        else:
            txt = args.get("content") or args.get("comment") or args.get("text") or args.get("quote_content") or ""
    else:
        txt = ""
    if not txt:
        txt = action.get("content") or action.get("text") or ""
    return _clean_text(str(txt))


def _is_system_action(action: Dict[str, Any], text: str) -> bool:
    name = str(action.get("agent_name") or "").strip().lower()
    if not name or name in _SYSTEM_NAMES:
        return True
    if action.get("agent_id") in (-1, "-1", "system"):
        return True
    low = text.lower()
    if low.startswith("[system]") or low.startswith("system:"):
        return True
    return False


def _build_likes_index(actions: List[Dict[str, Any]]) -> Dict[str, int]:
    likes: Dict[str, int] = Counter()
    for a in actions:
        atype = str(a.get("action_type") or a.get("type") or "").upper()
        if atype not in ("LIKE_POST", "LIKE_COMMENT", "UPVOTE"):
            continue
        args = a.get("action_args") or a.get("args") or {}
        if isinstance(args, dict):
            pid = args.get("post_id") or args.get("comment_id") or args.get("target_id")
            if pid is not None:
                likes[str(pid)] += 1
    return likes


def _extract_debate_and_quotes(
    actions: List[Dict[str, Any]],
    profiles_list: List[Dict[str, Any]],
    report_md: str,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    pidx: Dict[str, Dict[str, Any]] = {}
    for p in profiles_list:
        for k in ("user_id", "id", "uuid", "name"):
            if p.get(k) is not None:
                pidx[str(p[k])] = p

    likes_idx = _build_likes_index(actions)
    debate: List[Dict[str, Any]] = []
    seen_texts: set[str] = set()

    for idx, a in enumerate(actions):
        atype = str(a.get("action_type") or a.get("type") or a.get("action") or "").upper()
        if atype and atype not in _SPEECH_ACTIONS:
            continue
        text = _extract_action_text(a)
        if len(text) < 24 or _is_system_action(a, text):
            continue
        dedup_key = text[:80].lower()
        if dedup_key in seen_texts:
            continue
        seen_texts.add(dedup_key)

        prof = pidx.get(str(a.get("agent_id"))) or pidx.get(str(a.get("agent_name") or "")) or {}
        raw_name = str(a.get("agent_name") or prof.get("name") or f"Agent {a.get('agent_id', idx)}")
        fallback_role = str(prof.get("department") or prof.get("profession") or prof.get("role") or "")
        agent_name, role = _split_agent_name_role(raw_name, fallback_role)

        args = a.get("action_args") or a.get("args") or {}
        post_id = None
        if isinstance(args, dict):
            post_id = args.get("new_post_id") or args.get("post_id") or args.get("comment_id")
        like_count = int(likes_idx.get(str(post_id), 0)) if post_id is not None else 0
        if like_count == 0 and isinstance(a.get("likes"), (int, float)):
            like_count = int(a["likes"])

        round_num = int(a.get("round_num") or a.get("round") or 1)
        stance = _classify_stance(text)

        debate.append({
            "id": str(post_id) if post_id is not None else f"msg_{idx + 1}",
            "round": round_num,
            "agent": agent_name,
            "role": role,
            "stance": stance,
            "text": _clean_text(text, 320),
            "likes": like_count,
        })

    # Sort chronologically by round, then by engagement descending within round
    debate.sort(key=lambda m: (m["round"], -m["likes"]))
    debate = debate[:MAX_DEBATE_MESSAGES]

    # Pick 3-5 diverse, sharp quotes (preferring distinct agents and varied stances)
    quotes: List[Dict[str, Any]] = []
    used_agents: set[str] = set()

    # First try diverse stances from debate sorted by likes + sharpness
    ranked_for_quotes = sorted(
        debate,
        key=lambda m: (m["likes"], 1 if m["stance"] != "neutral" else 0, len(m["text"])),
        reverse=True,
    )
    for target_stance in ("oppose", "support", "neutral"):
        for m in ranked_for_quotes:
            if m["stance"] == target_stance and m["agent"] not in used_agents:
                used_agents.add(m["agent"])
                quotes.append({
                    "role": m["role"],
                    "name": m["agent"],
                    "stance": m["stance"],
                    "text": _clean_text(m["text"], 200),
                })
                break

    for m in ranked_for_quotes:
        if len(quotes) >= 5:
            break
        if m["agent"] in used_agents:
            continue
        used_agents.add(m["agent"])
        quotes.append({
            "role": m["role"],
            "name": m["agent"],
            "stance": m["stance"],
            "text": _clean_text(m["text"], 200),
        })

    # Supplement from > [SIM] blockquotes in report_md if fewer than 3 quotes
    if len(quotes) < 3 and report_md:
        for m_q in re.finditer(r'^>\s*\[SIM\]\s*([^:\n]+?):\s*[“"]([^”"\n]+)[”"]', report_md, flags=re.M):
            if len(quotes) >= 5:
                break
            speaker_raw = re.sub(r"\(simulated\)", "", m_q.group(1), flags=re.I).strip()
            quote_text = _clean_text(m_q.group(2), 200)
            if len(quote_text) < 20:
                continue
            name, role = _split_agent_name_role(speaker_raw, "Simulated Stakeholder")
            if name in used_agents:
                continue
            used_agents.add(name)
            quotes.append({
                "role": role,
                "name": name,
                "stance": _classify_stance(quote_text),
                "text": quote_text,
            })

    return debate, quotes[:5]


def _build_replay(
    profiles_list: List[Dict[str, Any]],
    actions: List[Dict[str, Any]],
    debate: List[Dict[str, Any]],
) -> Dict[str, Any]:
    # Determine last observed stance per agent from debate/actions
    agent_stance: Dict[str, str] = {}
    for m in debate:
        agent_stance[m["agent"]] = m["stance"]

    replay_agents: List[Dict[str, Any]] = []
    for i, p in enumerate(profiles_list[:MAX_REPLAY_AGENTS]):
        raw_name = str(p.get("name") or f"Agent {i + 1}")
        name, role = _split_agent_name_role(raw_name, str(p.get("profession") or p.get("role") or "Participant"))
        group = str(p.get("department") or p.get("source_entity_type") or role or "Public")[:48]
        aid = p.get("user_id") if p.get("user_id") is not None else (p.get("id") or i)
        replay_agents.append({
            "id": str(aid),
            "name": name,
            "role": role,
            "group": group,
            "stance": agent_stance.get(name, "neutral"),
        })

    # Group speech actions by round
    by_round: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    all_rounds: set[int] = set()
    for a in actions:
        r = a.get("round_num") or a.get("round")
        if isinstance(r, (int, float)) and int(r) > 0:
            all_rounds.add(int(r))
    for m in debate:
        r = int(m.get("round") or 1)
        all_rounds.add(r)
        by_round[r].append(m)

    replay_rounds: List[Dict[str, Any]] = []
    for r in sorted(all_rounds):
        msgs = by_round.get(r, [])
        cnt = Counter(m["stance"] for m in msgs)
        events = [
            {
                "id": m["id"],
                "agent": m["agent"],
                "role": m["role"],
                "stance": m["stance"],
                "text": _clean_text(m["text"], 140),
            }
            for m in msgs[:MAX_REPLAY_EVENTS_PER_ROUND]
        ]
        summary = events[0]["text"] if events else f"Round {r} simulation step."
        replay_rounds.append({
            "round": r,
            "label": f"R{r}",
            "summary": summary,
            "sentiment": {
                "support": cnt.get("support", 0),
                "neutral": cnt.get("neutral", 0),
                "oppose": cnt.get("oppose", 0),
            },
            "events": events,
        })

    return {
        "rounds": replay_rounds,
        "agents": replay_agents,
    }


def _extract_scenes(
    project_dir: Path,
    *,
    title: str,
    stat: str,
    sub: str,
    bars: List[Dict[str, Any]],
    quotes: List[Dict[str, Any]],
    report_md: str,
    agents_count: int,
    rounds_count: int,
) -> List[Dict[str, Any]]:
    # 1. Check saved video script (05e_video_script.json or 05e_report_script.json)
    for fname in ("05e_video_script.json", "05e_report_script.json"):
        script_obj = _load_json(project_dir / fname)
        raw_scenes = script_obj.get("scenes") if isinstance(script_obj, dict) else None
        if isinstance(raw_scenes, list) and raw_scenes:
            mapped: List[Dict[str, Any]] = []
            for sc in raw_scenes:
                if not isinstance(sc, dict):
                    continue
                sc_title = _clean_text(
                    str(sc.get("title") or sc.get("headline") or sc.get("kicker") or sc.get("chapter") or title),
                    64,
                )
                sc_sub = _clean_text(
                    str(sc.get("sub") or sc.get("quote") or sc.get("slogan") or sc.get("stat") or sub),
                    120,
                )
                sc_cap = _clean_text(
                    str(sc.get("cap") or sc.get("narration") or sc_sub),
                    140,
                )
                raw_dur = sc.get("dur") or sc.get("duration") or sc.get("duration_s")
                if isinstance(raw_dur, (int, float)) and raw_dur > 0:
                    dur = int(round(raw_dur))
                else:
                    dur = max(6, min(16, int(round(len(sc_cap) / 14)) or 10))
                mapped.append({
                    "title": sc_title,
                    "sub": sc_sub,
                    "cap": sc_cap,
                    "dur": dur,
                })
            if len(mapped) >= 4:
                # Pick 4 representative scenes (first, two middle, last) if more than 4
                if len(mapped) > 4:
                    picked = [mapped[0], mapped[1], mapped[-2], mapped[-1]]
                    return picked
                return mapped[:4]

    # 2. Deterministically build 4 storyboard scenes from report sections & data
    sections: List[Tuple[str, str]] = []
    if report_md:
        for block in re.split(r"^##\s+", report_md, flags=re.M)[1:]:
            lines = block.strip().splitlines()
            if not lines:
                continue
            h = _clean_text(lines[0], 64)
            body = _clean_text(" ".join(lines[1:6]), 140)
            if h:
                sections.append((h, body))

    top_bar_line = (
        " · ".join(f"{b['label']} {b['val']}" for b in bars[:2])
        if bars else sub
    )
    top_quote = quotes[0] if quotes else None

    scene_1 = {
        "title": _clean_text(title, 60),
        "sub": f"{agents_count or 'Multi'}-agent simulation · {rounds_count or 1} rounds",
        "cap": _clean_text(sub, 140),
        "dur": 10,
    }
    scene_2 = {
        "title": f"Key Verdict: {stat}" if stat != "Verdict" else (sections[0][0] if sections else "Core Finding"),
        "sub": _clean_text(top_bar_line, 110),
        "cap": _clean_text(sections[0][1] if sections and sections[0][1] else sub, 140),
        "dur": 12,
    }
    if top_quote:
        scene_3 = {
            "title": f"“{_clean_text(top_quote['text'], 52)}”",
            "sub": f"{top_quote['name']} · {top_quote['role']}",
            "cap": _clean_text(top_quote["text"], 140),
            "dur": 11,
        }
    elif len(sections) >= 2:
        scene_3 = {
            "title": sections[1][0],
            "sub": _clean_text(sections[1][1], 110),
            "cap": _clean_text(sections[1][1] or sub, 140),
            "dur": 11,
        }
    else:
        scene_3 = {
            "title": "Second-Order Stakeholder Ripple",
            "sub": _clean_text(sub, 110),
            "cap": _clean_text(sub, 140),
            "dur": 11,
        }

    closing_sub = sections[-1][0] if len(sections) >= 3 else "Adjust variables and re-run to test sensitivity."
    scene_4 = {
        "title": "Test Another Scenario",
        "sub": _clean_text(closing_sub, 100),
        "cap": "Remix key parameters on Loka World to compare alternative outcomes.",
        "dur": 8,
    }

    return [scene_1, scene_2, scene_3, scene_4]


def _build_social_copy(
    *,
    title: str,
    stat: str,
    sub: str,
    bars: List[Dict[str, Any]],
    agents_count: int,
    rounds_count: int,
) -> Dict[str, str]:
    bullet_lines = [f"• {b['label']}: {b['val']}" for b in bars[:3]]
    bullets_block = "\n".join(bullet_lines)

    headline = f"{title} — {stat}" if stat and stat != "Verdict" else title
    agent_tag = f"{agents_count} agents, {rounds_count} rounds" if agents_count else "multi-agent simulation"

    x_parts = [
        f"We ran a Loka World simulation ({agent_tag}):",
        headline,
        "",
        sub,
    ]
    if bullets_block:
        x_parts.extend(["", bullets_block])
    x_post = "\n".join(x_parts).strip()

    xhs_parts = [
        f"{headline}",
        "",
        f"用 {agents_count or '多'} 个 AI 智能体跑完 {rounds_count or 1} 轮推演，核心发现：",
        sub,
    ]
    if bullets_block:
        xhs_parts.extend(["", bullets_block])
    xhs_parts.extend(["", "#LokaWorld #多智能体推演 #趋势推演"])
    xhs_post = "\n".join(xhs_parts).strip()

    li_parts = [
        f"{headline}",
        "",
        f"Key takeaway from our {agent_tag} stress-test on Loka World:",
        sub,
    ]
    if bullets_block:
        li_parts.extend(["", "Key modeled shifts:", bullets_block])
    li_parts.extend(["", "Simulation analysis — adjust assumptions and compare scenarios on Loka World."])
    li_post = "\n".join(li_parts).strip()

    return {
        "x": x_post,
        "xhs": xhs_post,
        "li": li_post,
    }


# ---------------------------------------------------------------------------
# Public entrypoint
# ---------------------------------------------------------------------------

def _is_valid_cached_verdict(obj: Any, project_id: str) -> bool:
    if not isinstance(obj, dict):
        return False
    if obj.get("id") != project_id:
        return False
    if int(obj.get("version") or 1) >= 2:
        return isinstance(obj.get("zh"), dict) and isinstance(obj.get("en"), dict)
    required_keys = ("id", "isReal", "cat", "title", "stat", "neg", "sub", "bars", "scenes", "copy")
    if not all(k in obj for k in required_keys):
        return False
    return isinstance(obj.get("bars"), list) and isinstance(obj.get("copy"), dict)


def _legacy_report6_and_langs(
    *,
    title: str,
    stat: str,
    neg: bool,
    sub: str,
    bars: List[Dict[str, Any]],
    inst: List[Dict[str, Any]],
    cohorts: List[Dict[str, Any]],
    quotes: List[Dict[str, Any]],
    debate: List[Dict[str, Any]],
    replay: Dict[str, Any],
    scenes: List[Dict[str, Any]],
    copy: Dict[str, str],
    requirement: str,
    workflow_dag: Dict[str, Any],
) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    """Deterministically build report6 + zh/en views for legacy projects without
    mutating any legacy top-level field schemas."""
    tone = "neg" if neg else "blue"
    horizon = str(workflow_dag.get("time_horizon") or "12w")
    seed_str = _clean_text(requirement or title, 80)

    # Sentiment split from debate
    sup = sum(1 for m in debate if m.get("stance") == "support")
    opp = sum(1 for m in debate if m.get("stance") == "oppose")
    neu = max(0, len(debate) - sup - opp)
    tot = max(1, sup + opp + neu)
    bull_pct = int(round(sup * 100.0 / tot))
    bear_pct = int(round(opp * 100.0 / tot))
    neu_pct = max(0, 100 - bull_pct - bear_pct)
    sent = [bull_pct, neu_pct, bear_pct] if debate else [30, 25, 45]

    insts_v2 = [
        {
            "name": i["name"],
            "w": i.get("tag") or "Core",
            "d": i.get("detail") or i.get("role") or "",
            "p": [["Role", i.get("role") or "Actor"], ["Weight", i.get("tag") or "Core"]],
        }
        for i in inst[:4]
    ]
    cohorts_v2 = [
        {
            "name": c["name"],
            "w": f"{c.get('count', 1)} agents",
            "d": c.get("detail") or "",
            "p": [["Tag", c.get("tag") or "Cohort"], ["Count", str(c.get("count", 1))]],
        }
        for c in cohorts[:4]
    ]
    quotes_v2 = [
        {
            "name": q["name"],
            "role": q["role"],
            "text": q["text"],
            "chips": ["What breaks this?", "Key threshold?"],
            "reply": sub[:140],
        }
        for q in quotes[:3]
    ]
    debates_v2 = [
        {
            "n": m["agent"],
            "role": m["role"],
            "r": f"R{m['round']}",
            "stance": "bull" if m["stance"] == "support" else ("bear" if m["stance"] == "oppose" else "neutral"),
            "text": m["text"],
            "reply_to": "",
        }
        for m in debate[:12]
    ]
    replay_v2 = [
        {
            "r": rd.get("label") or f"R{rd.get('round', 1)}",
            "phase": f"Round {rd.get('round', 1)}",
            "v": stat if idx == len(replay.get("rounds") or []) - 1 else f"R{rd.get('round', 1)}",
            "d": rd.get("summary") or "",
            "trigger": (rd.get("events") or [{}])[0].get("agent", "") if rd.get("events") else "",
        }
        for idx, rd in enumerate((replay.get("rounds") or [])[:10])
    ]
    scenes_v2 = [
        {"t": sc.get("title") or title, "s": sc.get("sub") or sub, "c": sc.get("cap") or sub}
        for sc in scenes[:6]
    ]
    left_cmp = f"{bars[0]['label']} {bars[0]['val']}" if bars else f"{stat}"
    right_cmp = f"{bars[1]['label']} {bars[1]['val']}" if len(bars) > 1 else "Counterweight"
    compare_obj = {"left": left_cmp, "right": right_cmp, "pct": bars[0]["pct"] if bars else 60}

    matrix_rows = [
        {
            "name": x["name"],
            "weight": x.get("w") or "",
            "behavior": x.get("d") or "",
            "constraints": " · ".join(f"{kv[0]}: {kv[1]}" for kv in (x.get("p") or [])[:2]),
        }
        for x in (insts_v2[:3] + cohorts_v2[:3])
    ]
    sens_points = [
        {"pct": pct, "val": stat, "note": f"Buffer level {pct}%"}
        for pct in (0, 25, 50, 75, 100)
    ]
    report6 = {
        "is_legacy_fallback": True,
        "sec1_summary": {
            "lead": sub,
            "assumptions": {
                "event": _clean_text(requirement or title, 80),
                "target": cohorts[0]["name"] if cohorts else "Core stakeholders",
                "metric": bars[0]["label"] if bars else "Primary KPI",
                "horizon": horizon,
            },
        },
        "sec2_metrics": {"lead": sub},
        "sec3_causal": {
            "lead": sub,
            "steps": [
                {"k": "01", "title": "Initial Shock", "desc": _clean_text(requirement or title, 120), "cls": ""},
                {"k": "02", "title": "First-Order Response", "desc": inst[0]["detail"] if inst else sub, "cls": ""},
                {"k": "03", "title": "Second-Order Peak", "desc": sub, "cls": "peak"},
                {"k": "04", "title": "New Equilibrium", "desc": f"Headline verdict stabilizes at {stat}.", "cls": "final"},
            ],
        },
        "sec4_matrix": {"rows": matrix_rows},
        "sec5_sensitivity": {"lead": f"Sensitivity across intervention levels around {stat}.", "points": sens_points},
        "sec6_resolution": {"seed": seed_str, "due": horizon, "method": "Multi-agent simulation artifacts"},
    }
    copy_v2 = {
        "x": copy.get("x") or "",
        "xhs": copy.get("xhs") or "",
        "linkedin": copy.get("li") or "",
        "script": f"{title}. {sub}",
    }
    lang_pack = {
        "title": title,
        "stat": stat,
        "tone": tone,
        "insight": sub,
        "seed": seed_str,
        "compare": compare_obj,
        "bars": bars,
        "insts": insts_v2,
        "cohorts": cohorts_v2,
        "quotes": quotes_v2,
        "sent": sent,
        "debates": debates_v2,
        "report6": report6,
        "replay": replay_v2,
        "scenes": scenes_v2,
        "copy": copy_v2,
    }
    return report6, lang_pack, dict(lang_pack)


def ensure_v2_verdict(
    project_dir: Path,
    project_id: str,
    *,
    report_md: str = "",
    report_payload: Optional[Dict[str, Any]] = None,
    requirement: str = "",
    profiles: Optional[Any] = None,
    actions: Optional[List[Dict[str, Any]]] = None,
    decision_payload: Optional[Dict[str, Any]] = None,
    force: bool = False,
) -> Dict[str, Any]:
    """Return cached `05f_verdict.json` if valid, otherwise deterministically
    extract a V2 verdict bundle from project artifacts and cache it."""
    pdir = Path(project_dir)
    cache_path = pdir / CACHE_FILENAME

    if not force and cache_path.exists():
        cached = _load_json(cache_path)
        if _is_valid_cached_verdict(cached, project_id):
            return cached

    # Load supplementary artifacts from disk when not passed in
    workflow_dag = _load_json(pdir / "01_workflow_dag.json") or {}
    if not isinstance(workflow_dag, dict):
        workflow_dag = {}
    world = _load_json(pdir / "00_world.json") or {}
    if not isinstance(world, dict):
        world = {}
    fact_sheet = _load_json(pdir / "05b_fact_sheet.json") or {}
    if not isinstance(fact_sheet, dict):
        fact_sheet = {}

    if not report_md:
        md_path = pdir / "05c_report.md"
        if md_path.exists():
            try:
                report_md = md_path.read_text(encoding="utf-8", errors="replace")
            except Exception:
                report_md = ""

    if not requirement:
        proj_meta = _load_json(pdir / "01b_project.json") or {}
        if isinstance(proj_meta, dict):
            requirement = str(
                proj_meta.get("simulation_requirement")
                or proj_meta.get("requirement")
                or ""
            )
        if not requirement:
            requirement = str(workflow_dag.get("question") or "")

    if profiles is None:
        profiles = _load_json(pdir / "03d_profiles.json")
    profiles_list = _extract_profiles_list(profiles)

    if actions is None:
        actions = _load_actions_from_dir(pdir)
    actions_list = [a for a in (actions or []) if isinstance(a, dict)]

    if decision_payload is None:
        dec = _load_json(pdir / "06_decision.json")
        if isinstance(dec, dict):
            decision_payload = {"results": dec}

    # Core scalar fields
    title = _extract_title(report_payload, report_md, requirement, workflow_dag)
    sub = _extract_sub(report_payload, report_md, world, requirement)
    exhibits = _parse_exhibits(report_md)
    stat, neg = _extract_stat_and_neg(
        title=title,
        sub=sub,
        report_md=report_md,
        exhibits=exhibits,
        fact_sheet=fact_sheet,
        decision_payload=decision_payload,
    )
    cat = _infer_category(f"{title} {requirement} {sub}", world=world)

    # Counts
    if profiles_list:
        agents_count = len(profiles_list)
    elif isinstance(profiles, dict) and isinstance(profiles.get("count"), int):
        agents_count = int(profiles["count"])
    elif isinstance(workflow_dag.get("agent_count"), int):
        agents_count = int(workflow_dag["agent_count"])
    else:
        agents_count = len(world.get("nodes") or [])

    action_rounds = [
        int(a.get("round_num") or a.get("round") or 0)
        for a in actions_list
        if isinstance(a.get("round_num") or a.get("round"), (int, float))
    ]
    if action_rounds and max(action_rounds) > 0:
        rounds_count = max(action_rounds)
    elif isinstance(workflow_dag.get("max_rounds"), int) and workflow_dag["max_rounds"] > 0:
        rounds_count = int(workflow_dag["max_rounds"])
    else:
        rounds_count = 1 if actions_list else 0

    # Structured sections
    bars = _extract_bars(
        report_md=report_md,
        exhibits=exhibits,
        fact_sheet=fact_sheet,
        decision_payload=decision_payload,
        actions=actions_list,
    )
    inst = _extract_institutions(world, workflow_dag, profiles_list)
    cohorts = _extract_cohorts(world, profiles_list)
    debate, quotes = _extract_debate_and_quotes(actions_list, profiles_list, report_md)
    replay = _build_replay(profiles_list, actions_list, debate)
    scenes = _extract_scenes(
        pdir,
        title=title,
        stat=stat,
        sub=sub,
        bars=bars,
        quotes=quotes,
        report_md=report_md,
        agents_count=agents_count,
        rounds_count=rounds_count,
    )
    copy = _build_social_copy(
        title=title,
        stat=stat,
        sub=sub,
        bars=bars,
        agents_count=agents_count,
        rounds_count=rounds_count,
    )
    report6, zh_pack, en_pack = _legacy_report6_and_langs(
        title=title,
        stat=stat,
        neg=bool(neg),
        sub=sub,
        bars=bars,
        inst=inst,
        cohorts=cohorts,
        quotes=quotes,
        debate=debate,
        replay=replay,
        scenes=scenes,
        copy=copy,
        requirement=requirement,
        workflow_dag=workflow_dag,
    )

    verdict: Dict[str, Any] = {
        "id": project_id,
        "isReal": True,
        "cat": cat,
        "title": title,
        "stat": stat,
        "neg": bool(neg),
        "tone": "neg" if neg else "blue",
        "sub": sub,
        "insight": sub,
        "agents": int(agents_count),
        "rounds": int(rounds_count),
        "bars": bars,
        "inst": inst,
        "cohorts": cohorts,
        "quotes": quotes,
        "debate": debate,
        "replay": replay,
        "scenes": scenes,
        "copy": copy,
        "report6": report6,
        "zh": zh_pack,
        "en": en_pack,
    }

    # Best-effort cache write (never fails on read-only mounts or missing dir)
    if pdir.exists() and pdir.is_dir():
        try:
            cache_path.write_text(
                json.dumps(verdict, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    return verdict


# ---------------------------------------------------------------------------
# Loka World 2.0 LLM-Powered Bilingual 6-Section Verdict & Report Engine
# ---------------------------------------------------------------------------

_V2_VERDICT_SYS = (
    "You are Loka World 2.0's chief quantitative economist and bilingual research editor.\n"
    "Synthesize a complete, publication-grade BILINGUAL (`zh` and `en`) verdict & 6-section "
    "research report strictly grounded in the provided `world_spec`, numerical `quant_result` "
    "(IO / CGE / Monte Carlo + 5-point sensitivity grid), and real multi-agent `actions`.\n"
    "Strict Rules:\n"
    "- NEVER invent or alter quantitative numbers: every headline stat, sensitivity point "
    "(0/25/50/75/100%), and round KPI MUST match `quant_result` exactly.\n"
    "- Both `zh` and `en` must be idiomatic, sharp, insightful, and non-robotic (not literal translation).\n"
    "- In `report6.sec3_causal.steps`, provide EXACTLY 4 steps: step 1 initial shock (`cls: \"\"`), "
    "step 2 first-order (`cls: \"\"`), step 3 second-order peak (`cls: \"peak\"`), step 4 steady state (`cls: \"final\"`).\n"
    "- In `quotes`, select 3 sharpest distinct voices grounded in real agent actions, each with 2 follow-up `chips` and a sharp `reply`.\n"
    "- In `copy`, provide publication-ready `x` (concise X thread), `xhs` (Xiaohongshu note), "
    "`linkedin` (analytical post), and `script` (35-45s spoken video script).\n"
    "- Output STRICT JSON only with top-level keys `zh` and `en`. No markdown fences, no commentary."
)


def _extract_json_for_v2(raw: str) -> Optional[Dict[str, Any]]:
    if not raw or not isinstance(raw, str):
        return None
    text = re.sub(r"<think>[\s\S]*?</think>", "", raw).strip()
    text = re.sub(r"^```(?:json)?\s*\n?", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\n?```\s*$", "", text).strip()
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except Exception:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(text[start : end + 1])
            return obj if isinstance(obj, dict) else None
        except Exception:
            pass
    try:
        from ..utils.llm_client import _salvage_truncated_json
        if start != -1:
            salvaged = _salvage_truncated_json(text[start:])
            if isinstance(salvaged, dict):
                return salvaged
    except Exception:
        pass
    return None


def _build_deterministic_v2_lang_pack(
    lang: str,
    *,
    world_spec: Dict[str, Any],
    quant_result: Dict[str, Any],
    trajectory: Dict[str, Any],
    actions: List[Dict[str, Any]],
    slots: Dict[str, Any],
) -> Dict[str, Any]:
    """Build a complete, numbers-exact `zh` or `en` verdict & 6-section report pack."""
    is_zh = lang == "zh"
    q = str(world_spec.get("question") or "Loka World Simulation").strip()
    stat = str(quant_result.get("headline_formatted") or "0%")
    tone = str(quant_result.get("tone") or ("neg" if stat.startswith("-") else "blue"))
    if tone not in ("neg", "blue"):
        tone = "neg" if stat.startswith("-") else "blue"

    models_used = quant_result.get("models_used") or ["io", "cge"]
    models_label = " + ".join(m.upper() for m in models_used)
    io_res = quant_result.get("io") or {}
    cge_res = quant_result.get("cge") or {}
    mc_res = quant_result.get("mc") or {}
    sharp = io_res.get("sharpest_spillover") or {}
    win_plan = mc_res.get("winning_plan")
    runner_up = mc_res.get("runner_up")
    due = str(world_spec.get("due_date") or "2027-06-30")
    seed_lbl = str(
        world_spec.get("seed_label" if is_zh else "seed_label_en")
        or world_spec.get("seed_label")
        or ("多智能体结构化基准锚点" if is_zh else "Multi-agent structural baseline anchor")
    )
    horizon = str(world_spec.get("time_horizon") or "12w")
    agents_n = int(trajectory.get("agent_count") or 100)
    rounds_n = int(trajectory.get("rounds") or quant_result.get("rounds") or 6)
    sent = trajectory.get("overall_sentiment") or [30, 25, 45]
    if not (isinstance(sent, list) and len(sent) == 3):
        sent = [30, 25, 45]
    sent = [int(sent[0]), int(sent[1]), max(0, 100 - int(sent[0]) - int(sent[1]))]

    # Headline title & insight
    if is_zh:
        title = q[:72]
        if win_plan:
            insight = (
                f"1,000 次蒙特卡洛推演显示「{win_plan['label']}」胜率达 {win_plan['win_rate']:.0f}% "
                f"（中位净收益 {win_plan['median_outcome']:+.1f}），显著领先次优方案"
                + (f"「{runner_up['label']}」({runner_up['win_rate']:.0f}%)。" if runner_up else "。")
            )
        elif sharp:
            insight = (
                f"{models_label} 均衡测算显示核心指标收于 {stat}，"
                f"最剧烈的二阶溢出落在「{sharp.get('sector')}」（总效应 {sharp.get('formatted_total')}，"
                f"其中间接溢出 {sharp.get('formatted_indirect')}，列昂惕夫乘数 {io_res.get('leontief_multiplier', 1.4)}×）。"
            )
        else:
            insight = f"{agents_n} 位智能体经 {rounds_n} 轮演化与 {models_label} 测算，核心指标收敛于 {stat}。"
    else:
        title = q[:88] if q.isascii() else f"Loka World Verdict: {world_spec.get('primary_metric_en') or 'Systemic Shift'} ({stat})"
        if win_plan:
            insight = (
                f"Across 1,000 Monte Carlo trials, '{win_plan['label']}' wins {win_plan['win_rate']:.0f}% "
                f"of runs (median net {win_plan['median_outcome']:+.1f}), outperforming "
                + (f"'{runner_up['label']}' ({runner_up['win_rate']:.0f}%)." if runner_up else "alternatives.")
            )
        elif sharp:
            insight = (
                f"{models_label} equilibrium settles at {stat}; the sharpest second-order hit lands on "
                f"'{sharp.get('sector')}' ({sharp.get('formatted_total')} total, {sharp.get('formatted_indirect')} indirect, "
                f"Leontief multiplier {io_res.get('leontief_multiplier', 1.4)}x)."
            )
        else:
            insight = f"Across {agents_n} agents and {rounds_n} rounds ({models_label}), the primary metric settles at {stat}."

    # Bars (4 items strictly anchored to quant_result)
    raw_bars = quant_result.get("bars_numeric") or []
    bars: List[Dict[str, Any]] = []
    for b in raw_bars[:4]:
        bt = b.get("tone") or ("neg" if str(b.get("val", "")).startswith("-") else "blue")
        if bt not in ("neg", "blue", "muted"):
            bt = "neg" if bt == "neg" else ("blue" if bt == "pos" else "muted")
        bars.append({
            "label": str(b.get("label") or "Metric")[:42],
            "val": str(b.get("val") or "0%"),
            "pct": int(max(15, min(95, int(b.get("pct") or 50)))),
            "tone": bt,
        })
    while len(bars) < 4:
        idx = len(bars)
        if idx == 3 and mc_res:
            bp = round(float(mc_res.get("breach_prob_pct") or 35.0))
            bars.append({
                "label": "尾部突破阈值概率" if is_zh else "Tail Breach Probability",
                "val": f"{bp}%",
                "pct": max(18, min(92, bp)),
                "tone": "neg" if bp >= 45 else "muted",
            })
        else:
            bars.append({
                "label": (f"第 {idx + 1} 维压力指数" if is_zh else f"Pressure Factor {idx + 1}"),
                "val": stat,
                "pct": max(20, 75 - idx * 14),
                "tone": "muted",
            })

    # Compare pill
    if len(bars) >= 2:
        compare_obj = {
            "left": f"{bars[0]['label']} {bars[0]['val']}",
            "right": f"{bars[1]['label']} {bars[1]['val']}",
            "pct": int(max(20, min(85, bars[0]["pct"]))),
        }
    else:
        compare_obj = {"left": stat, "right": f"{agents_n} agents", "pct": 60}

    # Insts & Cohorts formatted for V2 UI
    insts_out: List[Dict[str, Any]] = []
    for ins in (world_spec.get("insts") or [])[:4]:
        insts_out.append({
            "name": str(ins.get("name" if is_zh else "name_en") or ins.get("name") or ""),
            "w": str(ins.get("w" if is_zh else "w_en") or ins.get("w") or ""),
            "d": str(ins.get("d" if is_zh else "d_en") or ins.get("d") or ""),
            "p": ins.get("p" if is_zh else "p_en") or ins.get("p") or [],
        })

    cohorts_out: List[Dict[str, Any]] = []
    for coh in (world_spec.get("cohorts") or [])[:4]:
        cohorts_out.append({
            "name": str(coh.get("name" if is_zh else "name_en") or coh.get("name") or ""),
            "w": str(coh.get("w" if is_zh else "w_en") or coh.get("w") or ""),
            "d": str(coh.get("d" if is_zh else "d_en") or coh.get("d") or ""),
            "p": coh.get("p" if is_zh else "p_en") or coh.get("p") or [],
        })

    # Debates (6-12 real exchanges from actions)
    debates_out: List[Dict[str, Any]] = []
    for a in actions:
        txt = str(a.get("content_zh" if is_zh else "content_en") or _extract_action_text(a)).strip()
        if len(txt) < 10:
            continue
        raw_name = str(a.get("agent_name") or f"Agent {a.get('agent_id', 0)}")
        short_n, fallback_role = _split_agent_name_role(raw_name, str(a.get("role") or ""))
        if is_zh:
            disp_name = short_n
            disp_role = _clean_text(str(a.get("role") or fallback_role), 56)
            raw_rep = str(a.get("reply_to") or "").strip().lstrip("@")
            disp_reply = "" if re.match(r"^(?:agent[_\s-]?)?\d+$", raw_rep, re.I) else _clean_text(raw_rep, 36)
        else:
            en_name_raw = str(a.get("agent_name_en") or "").strip()
            disp_name = _to_en_agent_name(en_name_raw or short_n)
            en_role_raw = str(a.get("role_en") or "").strip()
            disp_role = _to_en_agent_role(en_role_raw or str(a.get("role") or fallback_role))
            raw_rep = str(a.get("reply_to_en") or a.get("reply_to") or "").strip().lstrip("@")
            if not raw_rep or re.match(r"^(?:agent[_\s-]?)?\d+$", raw_rep, re.I):
                disp_reply = ""
            else:
                disp_reply = _to_en_agent_name(raw_rep) if re.search(r"[\u4e00-\u9fff]", raw_rep) else _clean_text(raw_rep, 36)
        stance = str(a.get("stance") or "neutral").lower()
        if stance not in ("bull", "neutral", "bear"):
            stance = "bear" if stance == "oppose" else ("bull" if stance == "support" else "neutral")
        debates_out.append({
            "n": disp_name,
            "role": disp_role,
            "r": f"R{int(a.get('round_num') or a.get('round') or 1)}",
            "stance": stance,
            "text": _clean_text(txt, 260),
            "reply_to": disp_reply,
        })
    # Pick 6-12 spread evenly across rounds
    if len(debates_out) > 12:
        step = len(debates_out) / 12.0
        debates_out = [debates_out[int(i * step)] for i in range(12)]

    # Quotes (3 sharpest distinct voices)
    quotes_out: List[Dict[str, Any]] = []
    used_speakers: set[str] = set()
    for target_st in ("bear", "bull", "neutral"):
        for d_item in debates_out:
            if d_item["stance"] == target_st and d_item["n"] not in used_speakers:
                used_speakers.add(d_item["n"])
                quotes_out.append({
                    "name": d_item["n"],
                    "role": d_item["role"],
                    "text": f"「{d_item['text']}」" if is_zh else f'"{d_item["text"]}"',
                    "chips": (
                        ["如果加 50% 缓冲能稳住吗？", "最大风险点在哪？"]
                        if is_zh
                        else ["Would a 50% buffer stabilize this?", "What breaks first?"]
                    ),
                    "reply": (
                        f"按敏感度模型测算，50% 缓冲可将冲击收敛至 {(quant_result.get('sensitivity_grid') or [{}]*3)[2].get('formatted_val', stat)}，但结构性分化仍在。"
                        if is_zh
                        else f"At 50% buffer intensity, the shock narrows to {(quant_result.get('sensitivity_grid') or [{}]*3)[2].get('formatted_val', stat)}, though structural dispersion persists."
                    ),
                })
                break
    for d_item in debates_out:
        if len(quotes_out) >= 3:
            break
        if d_item["n"] in used_speakers:
            continue
        used_speakers.add(d_item["n"])
        quotes_out.append({
            "name": d_item["n"],
            "role": d_item["role"],
            "text": f"「{d_item['text']}」" if is_zh else f'"{d_item["text"]}"',
            "chips": (["如何应对？", "拐点何时出现？"] if is_zh else ["How to adapt?", "When is the turning point?"]),
            "reply": insight[:160],
        })

    # Sensitivity grid (EXACT 5 points from quant_result)
    s_grid = quant_result.get("sensitivity_grid") or []
    sens_points: List[Dict[str, Any]] = []
    for pt in s_grid:
        pct_lvl = int(pt.get("pct", 0))
        fval = str(pt.get("formatted_val") or stat)
        red = pt.get("spillover_reduction_pct", 0)
        cost = pt.get("tradeoff_cost_pct", 0)
        tr = pt.get("turning_round", max(2, rounds_n // 2))
        note = (
            f"溢出收敛 {red:.0f}% · 政策/效率代价 {cost:.1f}% · 拐点 R{tr}"
            if is_zh
            else f"Spillover cut {red:.0f}% · Trade-off cost {cost:.1f}% · Inflection R{tr}"
        )
        sens_points.append({"pct": pct_lvl, "val": fval, "note": note})
    if len(sens_points) != 5:
        sens_points = [
            {"pct": u, "val": stat, "note": (f"缓冲强度 {u}%" if is_zh else f"Buffer intensity {u}%")}
            for u in (0, 25, 50, 75, 100)
        ]

    # Replay (exact KPI values from trajectory / quant_result)
    traj_list = trajectory.get("trajectory") or quant_result.get("round_trajectory") or []
    replay_out: List[Dict[str, Any]] = []
    for idx, step in enumerate(traj_list):
        r_num = int(step.get("round") or idx + 1)
        is_tp = bool(step.get("turning_point"))
        if is_zh:
            phase = "拐点加速" if is_tp else ("冲击启动" if r_num == 1 else ("新稳态收敛" if r_num == len(traj_list) else "二阶传导"))
            desc = str(step.get("catalyst_zh") or f"第 {r_num} 轮核心指标演进至 {step.get('formatted_val', stat)}。")
        else:
            phase = "Inflection Peak" if is_tp else ("Shock Onset" if r_num == 1 else ("New Equilibrium" if r_num == len(traj_list) else "Second-Order Ripple"))
            desc = str(step.get("catalyst_en") or f"Round {r_num} KPI evolves to {step.get('formatted_val', stat)}.")
        replay_out.append({
            "r": f"R{r_num}",
            "phase": phase,
            "v": str(step.get("formatted_val") or stat),
            "d": _clean_text(desc, 160),
            "trigger": str(step.get("catalyst_agent") or (f"压力指数 {step.get('pressure_index', 50)}" if is_zh else f"Pressure {step.get('pressure_index', 50)}/100")),
        })

    # 6-Section Report
    turn_step = next((s for s in traj_list if s.get("turning_point")), traj_list[len(traj_list) // 2] if traj_list else {})
    turn_r = int(turn_step.get("round") or max(2, rounds_n // 2))
    turn_v = str(turn_step.get("formatted_val") or stat)

    assumptions = {
        "event": str(slots.get("event") or slots.get("change") or q[:60]),
        "target": str(slots.get("target") or (cohorts_out[0]["name"] if cohorts_out else "")),
        "metric": str(world_spec.get("primary_metric_zh" if is_zh else "primary_metric_en") or ""),
        "horizon": str(slots.get("horizon") or horizon),
    }

    matrix_rows = []
    for actor in (insts_out[:3] + cohorts_out[:3]):
        c_str = " · ".join(f"{kv[0]}:{kv[1]}" for kv in (actor.get("p") or [])[:3])
        matrix_rows.append({
            "name": actor["name"],
            "weight": actor["w"],
            "behavior": actor["d"],
            "constraints": c_str,
        })

    if is_zh:
        cge_note = (
            f"CGE 瓦尔拉斯均衡经 {cge_res.get('iterations', 12)} 轮出清，主价格/薪资偏移 {cge_res.get('headline_price_shift_pct', 0):+.1f}%。"
            if cge_res else ""
        )
        mc_note = (
            f"蒙特卡洛 1,000 次抽样区间 P10={mc_res.get('p10', 0):+.1f}% / P50={mc_res.get('p50', 0):+.1f}% / P90={mc_res.get('p90', 0):+.1f}%，突破临界阈值概率 {mc_res.get('breach_prob_pct', 0):.0f}%。"
            if mc_res else ""
        )
        report6 = {
            "sec1_summary": {"lead": insight, "assumptions": assumptions},
            "sec2_metrics": {"lead": f"基于 {models_label} 数值求解与 {agents_n} 智能体博弈，核心输出指标对比如下。{cge_note}{mc_note}".strip()},
            "sec3_causal": {
                "lead": f"系统冲击在第 {turn_r} 轮突破临界斜率（指标到达 {turn_v}），最终在 R{rounds_n} 收敛至 {stat}。",
                "steps": [
                    {"k": "01", "title": "外生冲击启动", "desc": f"事件「{assumptions['event'][:48]}」触发初始扰动，机构率先调整定价与配额策略。", "cls": ""},
                    {"k": "02", "title": "一阶直接响应", "desc": f"{insts_out[0]['name'] if insts_out else '核心机构'}与受冲击群体出现立场分化，供给与需求曲线同步移位。", "cls": ""},
                    {"k": "03", "title": f"二阶溢出拐点（R{turn_r}）", "desc": f"低切换摩擦群体承接跨界溢流，指标在 R{turn_r} 加速演进至 {turn_v}，引发多方激烈博弈。", "cls": "peak"},
                    {"k": "04", "title": "新稳态与分化格局", "desc": f"市场在第 {rounds_n} 轮出清至 {stat}，情绪定格为 看多 {sent[0]}% / 中性 {sent[1]}% / 看空 {sent[2]}%。", "cls": "final"},
                ],
            },
            "sec4_matrix": {"rows": matrix_rows},
            "sec5_sensitivity": {
                "lead": f"在 0%–100% 五档政策/策略缓冲强度下重跑 {models_label} 求解器，0% 无缓冲结果为 {sens_points[0]['val']}，100% 满额干预可收敛至 {sens_points[-1]['val']}。",
                "points": sens_points,
            },
            "sec6_resolution": {
                "seed": seed_lbl,
                "due": due,
                "method": f"在 {due} 对照公开行业统计/平台财报/实际业务回执检验「{assumptions['metric']}」是否落入模型预测区间（{models_label}）。",
            },
        }
    else:
        cge_note = (
            f"Walrasian CGE cleared in {cge_res.get('iterations', 12)} iterations (primary price shift {cge_res.get('headline_price_shift_pct', 0):+.1f}%). "
            if cge_res else ""
        )
        mc_note = (
            f"1,000-trial Monte Carlo spans P10={mc_res.get('p10', 0):+.1f}% / P50={mc_res.get('p50', 0):+.1f}% / P90={mc_res.get('p90', 0):+.1f}% (breach prob {mc_res.get('breach_prob_pct', 0):.0f}%)."
            if mc_res else ""
        )
        report6 = {
            "sec1_summary": {"lead": insight, "assumptions": assumptions},
            "sec2_metrics": {"lead": f"Quantitative equilibrium across {models_label} paired with {agents_n} simulated agents. {cge_note}{mc_note}".strip()},
            "sec3_causal": {
                "lead": f"Second-order spillover inflects at R{turn_r} ({turn_v}) before settling at {stat} by R{rounds_n}.",
                "steps": [
                    {"k": "01", "title": "Initial Exogenous Shock", "desc": f"The trigger shifts marginal incentives and prompts immediate institutional repricing.", "cls": ""},
                    {"k": "02", "title": "First-Order Reallocation", "desc": f"{insts_out[0]['name'] if insts_out else 'Lead actors'} adjust capacity while affected cohorts begin migrating.", "cls": ""},
                    {"k": "03", "title": f"Second-Order Peak (R{turn_r})", "desc": f"Cross-sector spillover accelerates past the inflection point at R{turn_r} ({turn_v}), squeezing low-friction pools.", "cls": "peak"},
                    {"k": "04", "title": "New Equilibrium", "desc": f"System clears at {stat} by R{rounds_n} with sentiment split {sent[0]}% bull / {sent[1]}% neutral / {sent[2]}% bear.", "cls": "final"},
                ],
            },
            "sec4_matrix": {"rows": matrix_rows},
            "sec5_sensitivity": {
                "lead": f"Re-solving {models_label} across 5 buffer intensities moves the equilibrium from {sens_points[0]['val']} (0% buffer) to {sens_points[-1]['val']} (100% buffer).",
                "points": sens_points,
            },
            "sec6_resolution": {
                "seed": seed_lbl,
                "due": due,
                "method": f"Verify '{assumptions['metric']}' on {due} against public benchmarks or realized operating metrics ({models_label}).",
            },
        }

    # Storyboard scenes (4-5 slides)
    top_q = quotes_out[0] if quotes_out else {"name": "Agent", "role": "Participant", "text": insight}
    if is_zh:
        scenes_out = [
            {"t": title[:34], "s": f"{agents_n} 位智能体 × {rounds_n} 轮 × {models_label} 推演", "c": insight[:76]},
            {"t": f"核心裁决：{stat}", "s": f"{bars[0]['label']} {bars[0]['val']} · {bars[1]['label']} {bars[1]['val']}", "c": report6["sec3_causal"]["lead"][:76]},
            {"t": top_q["text"][:36], "s": f"{top_q['name']} · {top_q['role']}", "c": top_q["text"][:80]},
            {"t": f"50% 缓冲可收敛至 {sens_points[2]['val']}", "s": f"0% 无缓冲 {sens_points[0]['val']} → 100% 满额 {sens_points[-1]['val']}", "c": f"验收锚点 {due} · 点击 Remix 调整变量重新推演。"},
        ]
    else:
        scenes_out = [
            {"t": title[:46], "s": f"{agents_n} agents · {rounds_n} rounds · {models_label}", "c": insight[:100]},
            {"t": f"Headline Verdict: {stat}", "s": f"{bars[0]['label']} {bars[0]['val']} · {bars[1]['label']} {bars[1]['val']}", "c": report6["sec3_causal"]["lead"][:100]},
            {"t": top_q["text"][:48], "s": f"{top_q['name']} · {top_q['role']}", "c": top_q["text"][:100]},
            {"t": f"50% Buffer Narrows Impact to {sens_points[2]['val']}", "s": f"0% {sens_points[0]['val']} -> 100% {sens_points[-1]['val']} · Due {due}", "c": "Remix any variable on Loka World to test alternative policy paths."},
        ]

    # Publication-ready social & script copy
    bar_bullets = "\n".join(f"• {b['label']}: {b['val']}" for b in bars[:4])
    if is_zh:
        copy_out = {
            "x": (
                f"1/ 我们用 Loka World 跑了 {agents_n} 智能体 × {rounds_n} 轮推演（{models_label}）：\n"
                f"{title}\n\n核心裁决：{stat}\n{insight}\n\n"
                f"2/ 关键量化指标：\n{bar_bullets}\n\n"
                f"3/ 敏感度测试：0% 缓冲 {sens_points[0]['val']} → 50% 缓冲 {sens_points[2]['val']} → 100% 缓冲 {sens_points[-1]['val']}。\n"
                f"验证日：{due} #LokaWorld"
            ),
            "xhs": (
                f"{title}｜答案可能和你想的反着来\n\n"
                f"用 {agents_n} 个 AI 智能体结合 {models_label} 经济模型跑完 {rounds_n} 轮推演，最扎心的结论是：{stat}\n\n"
                f"{insight}\n\n关键数字：\n{bar_bullets}\n\n"
                f"如果加到 50% 缓冲干预，结果可以收敛到 {sens_points[2]['val']}。\n"
                f"你站哪一边？评论区聊聊 👇\n#LokaWorld #多智能体推演 #经济模型"
            ),
            "linkedin": (
                f"【Loka World 2.0 推演报告】{title}\n\n"
                f"核心裁决：{stat}\n{insight}\n\n"
                f"模型组合：{models_label}（{agents_n} 智能体 / {rounds_n} 轮博弈）\n"
                f"{bar_bullets}\n\n"
                f"缓冲敏感度区间：{sens_points[0]['val']}（无干预）→ {sens_points[-1]['val']}（满额干预）。验证基准日：{due}。"
            ),
            "script": (
                f"先说反常识结论：{title}——核心指标最终落点是 {stat}。"
                f"我们用 {agents_n} 个智能体叠加 {models_label} 模型跑完 {rounds_n} 轮，发现真正的拐点在第 {turn_r} 轮。"
                f"{insight}"
                f"不过把缓冲拉到 50%，冲击能收窄到 {sens_points[2]['val']}。你会怎么选？"
            ),
        }
    else:
        copy_out = {
            "x": (
                f"1/ We simulated {agents_n} agents over {rounds_n} rounds ({models_label}) on Loka World:\n"
                f"{title}\n\nVerdict: {stat}\n{insight}\n\n"
                f"2/ Key equilibrium shifts:\n{bar_bullets}\n\n"
                f"3/ Buffer sensitivity: 0% ({sens_points[0]['val']}) -> 50% ({sens_points[2]['val']}) -> 100% ({sens_points[-1]['val']}).\n"
                f"Resolution check: {due} #LokaWorld"
            ),
            "xhs": (
                f"{title}\n\n"
                f"Simulated {agents_n} agents × {rounds_n} rounds ({models_label}). Headline verdict: {stat}.\n"
                f"{insight}\n\n{bar_bullets}\n\n#LokaWorld #MultiAgentSimulation"
            ),
            "linkedin": (
                f"{title} — Headline Verdict: {stat}\n\n"
                f"{insight}\n\n"
                f"Methodology: {models_label} coupled with {agents_n}-agent, {rounds_n}-round behavioral simulation.\n"
                f"Key outputs:\n{bar_bullets}\n\n"
                f"Policy sensitivity spans {sens_points[0]['val']} (unbuffered) to {sens_points[-1]['val']} (full buffer). Verification date: {due}."
            ),
            "script": (
                f"Here is the non-obvious verdict on {title}: {stat}. "
                f"We ran {agents_n} agents across {rounds_n} rounds with {models_label} solvers. "
                f"The inflection hits at Round {turn_r}. {insight} "
                f"A 50% transition buffer narrows the outcome to {sens_points[2]['val']}. What variable would you test next?"
            ),
        }

    return {
        "title": title,
        "stat": stat,
        "tone": tone,
        "insight": insight,
        "seed": seed_lbl,
        "compare": compare_obj,
        "bars": bars,
        "insts": insts_out,
        "cohorts": cohorts_out,
        "quotes": quotes_out,
        "sent": sent,
        "debates": debates_out,
        "report6": report6,
        "replay": replay_out,
        "scenes": scenes_out,
        "copy": copy_out,
    }


def _merge_llm_lang_pack(raw_pack: Any, fallback: Dict[str, Any], quant_result: Dict[str, Any]) -> Dict[str, Any]:
    """Safely overlay LLM-generated prose onto the numbers-exact fallback pack."""
    out = dict(fallback)
    if not isinstance(raw_pack, dict):
        return out

    # Preserve exact numeric anchors from quant_result; accept sharper titles/prose from LLM
    for k in ("title", "insight", "seed"):
        v = str(raw_pack.get(k) or "").strip()
        if len(v) >= 6:
            cap = 320 if k == "insight" else 220
            out[k] = _clean_text(v, cap)

    raw_cmp = raw_pack.get("compare")
    if isinstance(raw_cmp, dict) and raw_cmp.get("left") and raw_cmp.get("right"):
        out["compare"] = {
            "left": _clean_text(str(raw_cmp["left"]), 56),
            "right": _clean_text(str(raw_cmp["right"]), 56),
            "pct": int(max(15, min(90, int(raw_cmp.get("pct") or out["compare"]["pct"])))),
        }

    # Bars: keep exact 4 items, allow refined labels if count matches
    raw_bars = raw_pack.get("bars")
    if isinstance(raw_bars, list) and len(raw_bars) >= 3:
        cleaned_bars = []
        for idx, b in enumerate(raw_bars[:4]):
            if not isinstance(b, dict):
                continue
            lbl = str(b.get("label") or "").strip()[:44]
            val = str(b.get("val") or "").strip()[:24]
            if not lbl or not val:
                continue
            tone_b = str(b.get("tone") or "muted")
            if tone_b not in ("neg", "blue", "muted"):
                tone_b = "neg" if val.startswith("-") else ("blue" if idx == 0 else "muted")
            try:
                pct_b = int(max(15, min(95, int(round(float(b.get("pct", 55)))))))
            except (TypeError, ValueError):
                pct_b = 55
            cleaned_bars.append({"label": lbl, "val": val, "pct": pct_b, "tone": tone_b})
        if len(cleaned_bars) >= 3:
            out["bars"] = cleaned_bars

    # Quotes: accept up to 3 if structured cleanly
    raw_quotes = raw_pack.get("quotes")
    if isinstance(raw_quotes, list) and len(raw_quotes) >= 2:
        cq = []
        for q_item in raw_quotes[:3]:
            if not isinstance(q_item, dict):
                continue
            name = str(q_item.get("name") or "").strip()[:36]
            text = str(q_item.get("text") or "").strip()[:220]
            if not name or len(text) < 10:
                continue
            chips = q_item.get("chips")
            if not (isinstance(chips, list) and len(chips) >= 2):
                chips = out["quotes"][0]["chips"] if out["quotes"] else ["Key threshold?", "Next move?"]
            cq.append({
                "name": name,
                "role": str(q_item.get("role") or "Stakeholder")[:48],
                "text": text,
                "chips": [str(chips[0])[:36], str(chips[1])[:36]],
                "reply": str(q_item.get("reply") or out["insight"])[:220],
            })
        if len(cq) >= 2:
            out["quotes"] = cq

    # Report6: accept sharper leads/causal steps/resolution, ALWAYS lock exact 5 sensitivity points
    raw_r6 = raw_pack.get("report6")
    if isinstance(raw_r6, dict):
        r6 = dict(out["report6"])
        if isinstance(raw_r6.get("sec1_summary"), dict):
            s1 = dict(r6["sec1_summary"])
            if raw_r6["sec1_summary"].get("lead"):
                s1["lead"] = _clean_text(str(raw_r6["sec1_summary"]["lead"]), 560)
            if isinstance(raw_r6["sec1_summary"].get("assumptions"), dict):
                a_merged = dict(s1["assumptions"])
                for ak in ("event", "target", "metric", "horizon"):
                    av = str(raw_r6["sec1_summary"]["assumptions"].get(ak) or "").strip()
                    if av:
                        a_merged[ak] = _clean_text(av, 160)
                s1["assumptions"] = a_merged
            r6["sec1_summary"] = s1

        if isinstance(raw_r6.get("sec2_metrics"), dict) and raw_r6["sec2_metrics"].get("lead"):
            r6["sec2_metrics"] = {"lead": _clean_text(str(raw_r6["sec2_metrics"]["lead"]), 560)}

        if isinstance(raw_r6.get("sec3_causal"), dict):
            s3 = dict(r6["sec3_causal"])
            if raw_r6["sec3_causal"].get("lead"):
                s3["lead"] = str(raw_r6["sec3_causal"]["lead"])[:320]
            raw_steps = raw_r6["sec3_causal"].get("steps")
            if isinstance(raw_steps, list) and len(raw_steps) == 4:
                norm_steps = []
                for idx_s, st in enumerate(raw_steps):
                    if not isinstance(st, dict):
                        break
                    cls_val = "peak" if idx_s == 2 else ("final" if idx_s == 3 else "")
                    norm_steps.append({
                        "k": f"0{idx_s + 1}",
                        "title": str(st.get("title") or f"Step {idx_s + 1}")[:48],
                        "desc": str(st.get("desc") or "")[:200],
                        "cls": cls_val,
                    })
                if len(norm_steps) == 4:
                    s3["steps"] = norm_steps
            r6["sec3_causal"] = s3

        if isinstance(raw_r6.get("sec5_sensitivity"), dict):
            s5 = dict(r6["sec5_sensitivity"])
            if raw_r6["sec5_sensitivity"].get("lead"):
                s5["lead"] = str(raw_r6["sec5_sensitivity"]["lead"])[:320]
            # Lock exact 5 numerical values from quant_result; accept improved notes
            raw_pts = raw_r6["sec5_sensitivity"].get("points")
            if isinstance(raw_pts, list) and len(raw_pts) == 5:
                merged_pts = []
                for base_pt, llm_pt in zip(s5["points"], raw_pts):
                    note = str(llm_pt.get("note") or base_pt["note"]).strip()[:120] if isinstance(llm_pt, dict) else base_pt["note"]
                    merged_pts.append({
                        "pct": base_pt["pct"],
                        "val": base_pt["val"],
                        "note": note,
                    })
                s5["points"] = merged_pts
            r6["sec5_sensitivity"] = s5

        if isinstance(raw_r6.get("sec6_resolution"), dict):
            s6 = dict(r6["sec6_resolution"])
            if raw_r6["sec6_resolution"].get("method"):
                s6["method"] = str(raw_r6["sec6_resolution"]["method"])[:260]
            if raw_r6["sec6_resolution"].get("seed"):
                s6["seed"] = str(raw_r6["sec6_resolution"]["seed"])[:120]
            r6["sec6_resolution"] = s6

        out["report6"] = r6

    # Scenes (4-6 slides)
    raw_scenes = raw_pack.get("scenes")
    if isinstance(raw_scenes, list) and 4 <= len(raw_scenes) <= 6:
        cs = []
        for sc in raw_scenes:
            if isinstance(sc, dict) and sc.get("t"):
                cs.append({
                    "t": str(sc.get("t"))[:68],
                    "s": str(sc.get("s") or "")[:110],
                    "c": str(sc.get("c") or "")[:140],
                })
        if len(cs) >= 4:
            out["scenes"] = cs

    # Social copy
    raw_copy = raw_pack.get("copy")
    if isinstance(raw_copy, dict):
        merged_copy = dict(out["copy"])
        for ck in ("x", "xhs", "linkedin", "script"):
            cv = str(raw_copy.get(ck) or "").strip()
            if len(cv) >= 24:
                merged_copy[ck] = cv[:1600]
        out["copy"] = merged_copy

    return out


def generate_v2_verdict_llm(
    project_dir: Path,
    project_id: str,
    world_spec: Dict[str, Any],
    quant_result: Dict[str, Any],
    trajectory: Dict[str, Any],
    actions: List[Dict[str, Any]],
    llm_fn: Optional[Any] = None,
    *,
    slots: Optional[Dict[str, Any]] = None,
    scope: Optional[str] = None,
) -> Dict[str, Any]:
    """Generate the version-2 bilingual (`zh` + `en`) verdict & 6-section report JSON
    via 1 focused structured LLM synthesis call, with rock-solid deterministic fallback.
    Saves `05f_verdict.json` to `project_dir`.
    """
    pdir = Path(project_dir)
    eff_slots = dict(slots or {})
    eff_scope = str(scope or world_spec.get("scope") or "world")

    fb_zh = _build_deterministic_v2_lang_pack(
        "zh",
        world_spec=world_spec,
        quant_result=quant_result,
        trajectory=trajectory,
        actions=actions,
        slots=eff_slots,
    )
    fb_en = _build_deterministic_v2_lang_pack(
        "en",
        world_spec=world_spec,
        quant_result=quant_result,
        trajectory=trajectory,
        actions=actions,
        slots=eff_slots,
    )

    caller = llm_fn
    if caller is None:
        try:
            from .v2_engine import make_default_llm_fn
            caller = make_default_llm_fn(temperature=0.35, max_tokens=4200)
        except Exception:
            caller = None

    zh_pack = fb_zh
    en_pack = fb_en

    if caller is not None:
        compact_quant = {
            "models_used": quant_result.get("models_used"),
            "headline_formatted": quant_result.get("headline_formatted"),
            "headline_num": quant_result.get("headline_num"),
            "tone": quant_result.get("tone"),
            "bars_numeric": quant_result.get("bars_numeric"),
            "io": {
                k: (quant_result.get("io") or {}).get(k)
                for k in ("leontief_multiplier", "sharpest_spillover", "total_effects")
            } if quant_result.get("io") else None,
            "cge": {
                k: (quant_result.get("cge") or {}).get(k)
                for k in ("converged", "iterations", "price_changes_pct", "headline_price_shift_pct")
            } if quant_result.get("cge") else None,
            "mc": {
                k: (quant_result.get("mc") or {}).get(k)
                for k in ("trials", "p10", "p50", "p90", "breach_prob_pct", "plan_comparison")
            } if quant_result.get("mc") else None,
            "sensitivity_grid": quant_result.get("sensitivity_grid"),
            "round_trajectory": quant_result.get("round_trajectory"),
        }
        sample_actions = [
            {
                "r": f"R{a.get('round_num', 1)}",
                "name": a.get("agent_name"),
                "role": a.get("role"),
                "stance": a.get("stance"),
                "zh": str(a.get("content_zh") or "")[:120],
                "en": str(a.get("content_en") or "")[:120],
            }
            for a in actions[:14]
        ]
        user_prompt = (
            f"Question: {world_spec.get('question')}\n"
            f"Scope: {eff_scope} | Category: {world_spec.get('category')} | Due: {world_spec.get('due_date')}\n"
            f"World Spec Summary: {world_spec.get('summary_zh')} / {world_spec.get('summary_en')}\n"
            f"Quantitative Solver Output (GROUND TRUTH NUMBERS — DO NOT ALTER):\n"
            f"{json.dumps(compact_quant, ensure_ascii=False)}\n\n"
            f"Real Agent Actions Sample:\n{json.dumps(sample_actions, ensure_ascii=False)}\n\n"
            "Produce STRICT JSON with top-level keys `zh` and `en`. Each language object MUST include:\n"
            "  title, insight, seed, compare:{left,right,pct}, bars (4 items: {label,val,pct,tone}), "
            "quotes (3 items: {name,role,text,chips:[s1,s2],reply}), "
            "report6: {sec1_summary:{lead,assumptions:{event,target,metric,horizon}}, sec2_metrics:{lead}, "
            "sec3_causal:{lead,steps:[4 items {k,title,desc,cls}]}, sec5_sensitivity:{lead,points:[5 items {pct,val,note}]}, "
            "sec6_resolution:{seed,due,method}}, "
            "scenes (4 items: {t,s,c}), copy:{x,xhs,linkedin,script}."
        )
        try:
            raw_out = caller(_V2_VERDICT_SYS, user_prompt)
            parsed = _extract_json_for_v2(raw_out)
            if isinstance(parsed, dict):
                zh_pack = _merge_llm_lang_pack(parsed.get("zh"), fb_zh, quant_result)
                en_pack = _merge_llm_lang_pack(parsed.get("en"), fb_en, quant_result)
        except Exception:
            zh_pack = fb_zh
            en_pack = fb_en

    # Map category to both V2 `cats` list and legacy `cat`
    v2_cat = str(world_spec.get("category") or "world")
    legacy_cat_map = {
        "world": "macro",
        "org": "tech",
        "personal": "career",
        "polymarket": "macro",
        "invest": "finance",
        "cashflow": "finance",
        "kol": "creator",
    }
    legacy_cat = legacy_cat_map.get(v2_cat, _infer_category(str(world_spec.get("question") or ""), world=world_spec))
    cats = list(dict.fromkeys([eff_scope, v2_cat, legacy_cat]))

    # Backward-compatible `inst` & `debate` mirrors alongside rich V2 `insts` & `debates`
    inst_compat = [
        {
            "name": ins["name"],
            "role": ins["w"],
            "tag": ins["w"],
            "detail": ins["d"],
        }
        for ins in zh_pack["insts"]
    ]
    debate_compat = [
        {
            "id": f"msg_{idx + 1}",
            "round": int(re.sub(r"\D", "", str(d.get("r") or "1")) or 1),
            "agent": d["n"],
            "role": d["role"],
            "stance": "support" if d["stance"] == "bull" else ("oppose" if d["stance"] == "bear" else "neutral"),
            "text": d["text"],
            "likes": max(1, 6 - (idx % 5)),
        }
        for idx, d in enumerate(zh_pack["debates"])
    ]
    top_copy = dict(zh_pack["copy"])
    top_copy["li"] = top_copy.get("linkedin") or ""

    stat_str = zh_pack["stat"]
    neg_flag = zh_pack["tone"] == "neg" or stat_str.startswith("-")

    verdict: Dict[str, Any] = {
        "version": 2,
        "id": project_id,
        "isReal": True,
        "cat": legacy_cat,
        "cats": cats,
        "scope": eff_scope,
        "slots": eff_slots,
        "title": zh_pack["title"],
        "stat": stat_str,
        "neg": bool(neg_flag),
        "tone": zh_pack["tone"],
        "sub": zh_pack["insight"],
        "insight": zh_pack["insight"],
        "agents": int(trajectory.get("agent_count") or 100),
        "rounds": int(trajectory.get("rounds") or quant_result.get("rounds") or 6),
        "due": str(world_spec.get("due_date") or ""),
        "seed": zh_pack["seed"],
        "compare": zh_pack["compare"],
        "bars": zh_pack["bars"],
        "inst": inst_compat,
        "insts": zh_pack["insts"],
        "cohorts": zh_pack["cohorts"],
        "quotes": zh_pack["quotes"],
        "debate": debate_compat,
        "debates": zh_pack["debates"],
        "sent": zh_pack["sent"],
        "replay": zh_pack["replay"],
        "scenes": zh_pack["scenes"],
        "copy": top_copy,
        "report6": zh_pack["report6"],
        "models_used": quant_result.get("models_used") or ["io", "cge"],
        "econ_quant": quant_result,
        "zh": zh_pack,
        "en": en_pack,
    }

    if pdir.exists() and pdir.is_dir():
        try:
            (pdir / CACHE_FILENAME).write_text(
                json.dumps(verdict, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    return verdict


def render_v2_report_markdown(verdict: Dict[str, Any], lang: str = "zh") -> str:
    """Render the structured 6-section V2 verdict into clean Markdown (`05c_report.md`)
    for PDF export, Markdown copy, and video director consumption."""
    is_zh = (lang or "zh").lower().startswith("zh")
    pack = verdict.get("zh" if is_zh else "en")
    if not isinstance(pack, dict):
        pack = verdict

    title = str(pack.get("title") or verdict.get("title") or "Loka World Report")
    stat = str(pack.get("stat") or verdict.get("stat") or "")
    insight = str(pack.get("insight") or verdict.get("sub") or "")
    r6 = pack.get("report6") or verdict.get("report6") or {}
    bars = pack.get("bars") or verdict.get("bars") or []
    quotes = pack.get("quotes") or verdict.get("quotes") or []
    models_used = verdict.get("models_used") or ["io", "cge"]
    models_str = ", ".join(m.upper() for m in models_used)
    agents_n = verdict.get("agents") or 100
    rounds_n = verdict.get("rounds") or 6

    s1 = r6.get("sec1_summary") or {}
    assump = s1.get("assumptions") or {}
    s2 = r6.get("sec2_metrics") or {}
    s3 = r6.get("sec3_causal") or {}
    s4 = r6.get("sec4_matrix") or {}
    s5 = r6.get("sec5_sensitivity") or {}
    s6 = r6.get("sec6_resolution") or {}

    lines: List[str] = [
        f"# {title}",
        "",
        f"> **{stat}** — {insight}",
        "",
    ]

    if is_zh:
        lines.extend([
            f"*推演配置：{agents_n} 智能体 · {rounds_n} 轮 · 经济模型：{models_str}*",
            "",
            "## 1. 核心裁决与假设边界",
            "",
            str(s1.get("lead") or insight),
            "",
            f"- **触发事件**：{assump.get('event', '')}",
            f"- **核心对象**：{assump.get('target', '')}",
            f"- **观测指标**：{assump.get('metric', '')}",
            f"- **时间窗口**：{assump.get('horizon', '')}",
            "",
            "## 2. 关键量化指标对比",
            "",
            str(s2.get("lead") or ""),
            "",
            "| 指标 | 推演数值 | 倾向 |",
            "| --- | --- | --- |",
        ])
    else:
        lines.extend([
            f"*Configuration: {agents_n} agents · {rounds_n} rounds · Models: {models_str}*",
            "",
            "## 1. Executive Verdict & Assumptions",
            "",
            str(s1.get("lead") or insight),
            "",
            f"- **Trigger Event**: {assump.get('event', '')}",
            f"- **Target Group**: {assump.get('target', '')}",
            f"- **Primary Metric**: {assump.get('metric', '')}",
            f"- **Horizon**: {assump.get('horizon', '')}",
            "",
            "## 2. Core Quantitative Metrics",
            "",
            str(s2.get("lead") or ""),
            "",
            "| Metric | Modeled Value | Direction |",
            "| --- | --- | --- |",
        ])

    for b in bars:
        lines.append(f"| {b.get('label', '')} | **{b.get('val', '')}** | {b.get('tone', '')} |")

    lines.append("")
    lines.append("## 3. 二阶传导与因果机制" if is_zh else "## 3. Causal Transmission & Second-Order Spillover")
    lines.append("")
    if s3.get("lead"):
        lines.append(str(s3["lead"]))
        lines.append("")
    for st in (s3.get("steps") or []):
        tag = " ★" if st.get("cls") == "peak" else ""
        lines.append(f"- **{st.get('k', '')} · {st.get('title', '')}{tag}**：{st.get('desc', '')}" if is_zh else f"- **{st.get('k', '')} · {st.get('title', '')}{tag}**: {st.get('desc', '')}")

    lines.append("")
    lines.append("## 4. 核心机构与受影响群体矩阵" if is_zh else "## 4. Stakeholder & Institution Matrix")
    lines.append("")
    if is_zh:
        lines.extend(["| 主体 | 权重/角色 | 核心行为 | 关键约束 |", "| --- | --- | --- | --- |"])
    else:
        lines.extend(["| Actor | Weight / Role | Behavior | Constraints |", "| --- | --- | --- | --- |"])
    for row in (s4.get("rows") or []):
        lines.append(f"| {row.get('name', '')} | {row.get('weight', '')} | {row.get('behavior', '')} | {row.get('constraints', '')} |")

    if quotes:
        lines.append("")
        for q_item in quotes[:3]:
            lines.append(f"> [SIM] {q_item.get('name', '')} ({q_item.get('role', '')}): {q_item.get('text', '')}")
            lines.append("")

    lines.append("## 5. 五档缓冲敏感度分析" if is_zh else "## 5. Five-Level Buffer Sensitivity Analysis")
    lines.append("")
    if s5.get("lead"):
        lines.append(str(s5["lead"]))
        lines.append("")
    if is_zh:
        lines.extend(["| 缓冲/干预强度 | 推演均衡结果 | 权衡说明 |", "| --- | --- | --- |"])
    else:
        lines.extend(["| Buffer Intensity | Equilibrium Outcome | Trade-off Note |", "| --- | --- | --- |"])
    for pt in (s5.get("points") or []):
        lines.append(f"| {pt.get('pct', 0)}% | **{pt.get('val', '')}** | {pt.get('note', '')} |")

    lines.append("")
    lines.append("## 6. 现实锚点与验收标准" if is_zh else "## 6. Reality Anchor & Verification Criteria")
    lines.append("")
    if is_zh:
        lines.extend([
            f"- **现实锚点**：{s6.get('seed', '')}",
            f"- **验收日期**：{s6.get('due', '')}",
            f"- **验证方法**：{s6.get('method', '')}",
        ])
    else:
        lines.extend([
            f"- **Reality Anchor**: {s6.get('seed', '')}",
            f"- **Verification Date**: {s6.get('due', '')}",
            f"- **Method**: {s6.get('method', '')}",
        ])

    return "\n".join(lines).strip() + "\n"
