"""
Chart data aggregator — turns raw OASIS action streams into the 7 chart
datasets that the Loka analytics screen expects.

This is a pure-function port of scripts/aggregate_stage4.py so the same
logic can be reused at request time inside /api/project/<id>/data without
shelling out to the standalone CLI.

The aggregations are heuristic and grounded in real action content
(keyword counts) — they're not a substitute for a proper economic model,
but they give every chart a number that comes from the actual simulation.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Dict, Iterable, List, Optional

from ..config import Config


# ---------------------------------------------------------------------------
# Keyword dictionaries — same as aggregate_stage4.py
# ---------------------------------------------------------------------------

DISTRICTS = [
    {"id": "marina_bay",   "label": "Marina Bay",       "keywords": ["marina bay", "marina-bay", "mbs", "marina bay sands", "esplanade"], "x": 0.35, "y": 0.42},
    {"id": "orchard",      "label": "Orchard Road",     "keywords": ["orchard", "ion orchard", "wisma", "paragon", "scotts road"],         "x": 0.28, "y": 0.35},
    {"id": "changi",       "label": "Changi Airport",   "keywords": ["changi", "airport", "jewel changi", "terminal"],                     "x": 0.52, "y": 0.28},
    {"id": "clarke_quay",  "label": "Clarke Quay",      "keywords": ["clarke quay", "boat quay", "robertson quay", "river"],               "x": 0.33, "y": 0.53},
    {"id": "sentosa",      "label": "Sentosa/USS",      "keywords": ["sentosa", "uss", "universal studios", "rwss", "harbourfront"],       "x": 0.22, "y": 0.58},
    {"id": "stadium",      "label": "Nat. Stadium",     "keywords": ["national stadium", "kallang", "sports hub", "stadium", "indoor stadium"], "x": 0.42, "y": 0.48},
    {"id": "harbourfront", "label": "Harbourfront",     "keywords": ["vivocity", "harbourfront", "telok blangah"],                         "x": 0.30, "y": 0.65},
    {"id": "gardens",      "label": "Gardens by Bay",   "keywords": ["gardens by the bay", "gardens by bay", "supertree", "flower dome"],  "x": 0.40, "y": 0.32},
]

INDUSTRIES = [
    {"label": "Accommodation", "color": "#0F7B6C", "keywords": ["hotel", "room", "occupancy", "accommodation", "stay", "booking", "marriott", "hilton", "shangri", "mbs", "marina bay sands", "airbnb", "hostel", "adr", "revpar", "suite"]},
    {"label": "Aviation",      "color": "#2383E2", "keywords": ["flight", "fly", "flying", "airline", "airport", "changi", "sia", "singapore airlines", "airasia", "scoot", "boeing", "airbus", "pax", "passenger"]},
    {"label": "F&B",           "color": "#D9730D", "keywords": ["food", "restaurant", "cafe", "bar", "menu", "dining", "hawker", "chef", "meal", "lunch", "dinner", "breakfast", "drink", "cocktail", "coffee"]},
    {"label": "Attractions",   "color": "#6940A5", "keywords": ["uss", "universal studios", "tourist", "attraction", "museum", "zoo", "garden", "sentosa", "ride", "park", "ticket"]},
    {"label": "Transport",     "color": "#2383E2", "keywords": ["mrt", "grab", "taxi", "bus", "ride", "shuttle", "transport", "smrt", "uber"]},
    {"label": "Retail",        "color": "#E03E3E", "keywords": ["shop", "store", "buy", "purchase", "merch", "merchandise", "mall", "retail", "boutique", "klook", "souvenir"]},
    {"label": "Media/Content", "color": "#AD1A72", "keywords": ["post", "video", "vlog", "tiktok", "instagram", "twitter", "youtube", "stream", "content", "viewer", "view", "follower", "media", "press"]},
]

COUNTRIES = [
    {"label": "China",       "color": "#6940A5", "keywords": ["china", "chinese", "beijing", "shanghai", "shenzhen", "guangzhou", "mainland", "rmb", "yuan", "wechat", "weibo"]},
    {"label": "Indonesia",   "color": "#0F7B6C", "keywords": ["indonesia", "indonesian", "jakarta", "bali", "surabaya", "rupiah", "idr"]},
    {"label": "Malaysia",    "color": "#2383E2", "keywords": ["malaysia", "malaysian", "kl", "kuala lumpur", "penang", "johor", "myr", "ringgit"]},
    {"label": "Australia",   "color": "#DFAB01", "keywords": ["australia", "australian", "sydney", "melbourne", "perth", "aud", "aussie"]},
    {"label": "India",       "color": "#D9730D", "keywords": ["india", "indian", "mumbai", "delhi", "bangalore", "chennai", "inr", "rupee"]},
    {"label": "Japan",       "color": "#E03E3E", "keywords": ["japan", "japanese", "tokyo", "osaka", "kyoto", "yen", "jpy"]},
    {"label": "Thailand",    "color": "#AD1A72", "keywords": ["thailand", "thai", "bangkok", "phuket", "chiang mai", "thb", "baht"]},
    {"label": "Philippines", "color": "#9B6E2E", "keywords": ["philippines", "filipino", "manila", "cebu", "php", "peso"]},
    {"label": "Vietnam",     "color": "#D44A4A", "keywords": ["vietnam", "vietnamese", "hanoi", "ho chi minh", "saigon", "vnd", "dong"]},
    {"label": "Korea",       "color": "#1F8FFF", "keywords": ["korea", "korean", "seoul", "busan", "krw", "won", "k-pop"]},
]

POSITIVE_WORDS = {
    # English
    "amazing", "incredible", "love", "great", "best", "wonderful", "excellent",
    "fantastic", "awesome", "beautiful", "happy", "excited", "thrilled", "perfect",
    "joy", "fun", "epic", "magical", "stunning", "favourite", "favorite", "win",
    "success", "boom", "surge", "spike", "breakthrough", "record", "first",
    "celebrate", "festive", "vibrant", "thriving", "wow", "blessed", "lucky",
    "growth", "growing", "gain", "improve", "boost", "opportunity", "promising",
    "optimistic", "innovative", "efficient", "support", "favorable", "beneficial",
    # Chinese — OASIS agents post in zh, the English-only word list missed
    # virtually every action. These cover sentiment without trying to be
    # exhaustive (a future LLM-based scorer would be more robust).
    "看好", "支持", "成功", "突破", "增长", "提升", "繁荣", "积极", "乐观",
    "受益", "机遇", "良好", "良性", "强劲", "有效", "高效", "改善", "进步",
    "推动", "促进", "鼓励", "赞同", "认可", "赞", "好评", "兴奋", "希望",
    "潜力", "前景", "可观", "出色", "卓越", "优秀", "稳健", "蓬勃", "崛起",
    "受欢迎", "满意", "正面",
}

NEGATIVE_WORDS = {
    # English
    "bad", "terrible", "awful", "worst", "hate", "disappointing", "scam",
    "expensive", "overpriced", "crowded", "annoying", "broken", "delay",
    "cancel", "fail", "ruin", "rip-off", "ripoff", "queue", "wait", "stuck",
    "lost", "stolen", "complain", "noise", "traffic", "jam", "frustrated",
    "exhausted", "tired", "miss", "missed", "sold out", "regret", "scalper",
    "decline", "decrease", "drop", "fall", "loss", "risk", "concern", "worry",
    "uncertain", "weak", "stagnant", "crisis", "threat", "challenge", "pressure",
    # Chinese
    "担忧", "担心", "下降", "下滑", "下跌", "衰退", "停滞", "冲击", "失败",
    "亏损", "损失", "风险", "危机", "压力", "挑战", "困难", "瓶颈", "威胁",
    "反对", "抗议", "批评", "谴责", "不满", "悲观", "消极", "负面", "糟糕",
    "差评", "失望", "受损", "削弱", "拖累", "波动", "下修", "缩减", "萎缩",
    "贸易战", "冲突", "动荡", "不确定",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def action_text(a: Dict) -> str:
    args = a.get("action_args") or a.get("args") or {}
    if isinstance(args, dict):
        for key in ("content", "text", "post_content", "message", "body"):
            if key in args and args[key]:
                return str(args[key])
    if isinstance(args, str):
        return args
    return a.get("content", "") or a.get("text", "") or ""


def action_round(a: Dict) -> int:
    return int(a.get("round_num") or a.get("round") or 0)


def keyword_count(text: str, keywords: Iterable[str]) -> int:
    text_lower = text.lower()
    return sum(text_lower.count(k.lower()) for k in keywords)


# ---------------------------------------------------------------------------
# Aggregations
# ---------------------------------------------------------------------------

def aggregate_heatmap(actions: List[Dict]) -> Dict:
    counts: Counter = Counter()
    for a in actions:
        text = action_text(a)
        for d in DISTRICTS:
            n = keyword_count(text, d["keywords"])
            if n > 0:
                counts[d["id"]] += n

    if not counts:
        hotspots = []
    else:
        max_count = max(counts.values()) or 1
        scale = 95.0
        hotspots = []
        for d in DISTRICTS:
            n = counts.get(d["id"], 0)
            intensity = round(n / max_count, 3) if n else 0.0
            value_m = round(intensity * scale, 1)
            hotspots.append({
                "x": d["x"], "y": d["y"],
                "label": d["label"],
                "value": f"S${value_m:.0f}M" if value_m else "—",
                "intensity": max(intensity, 0.05) if n else 0.0,
                "mention_count": n,
            })
    return {"hotspots": hotspots, "total_mentions": int(sum(counts.values()))}


def _horizon_to_unit(time_horizon: str) -> tuple:
    """Map "Nw" code to (unit_label, unit_total).

    `unit_total` is how many of that unit the horizon spans, used to label
    chart x-axes. e.g. "12w" → ("week", 12) → labels Week 1..Week 9 across
    9 buckets. "1w" gets day-resolution; "52w" gets month-resolution.
    """
    if time_horizon == "1w":
        return ("Day", 7)
    if time_horizon == "2w":
        return ("Day", 14)
    if time_horizon == "4w":
        return ("Week", 4)
    if time_horizon == "12w":
        return ("Week", 12)
    if time_horizon == "52w":
        return ("Month", 12)
    return ("Round", 9)


# Confidence level → CI half-width multiplier. 80% is the baseline. Higher
# confidence = wider band (more hedging). Approximated from normal-z but
# kept as a simple lookup so tweaks are obvious.
_CONFIDENCE_WIDTH = {
    50: 0.55,
    80: 1.00,
    90: 1.45,
    95: 1.85,
    99: 2.35,
}


def _ci_multiplier(confidence_level: int) -> float:
    """Return a multiplier ≥1 for widening intervals. Defaults to 1.0
    when the level isn't in the lookup so callers never get a divide-by-
    zero or a weirdly narrow band on unknown inputs."""
    return _CONFIDENCE_WIDTH.get(int(confidence_level), 1.0)


def aggregate_gdp(actions: List[Dict],
                   time_horizon: str = "4w",
                   confidence_level: int = 80,
                   scenario_mode: str = Config.DEFAULT_SCENARIO_MODE) -> Dict:
    if not actions:
        return {"labels": [], "baseline": [], "withConcert": []}

    # Previously filtered round > 0 to skip OASIS "initial seed posts"
    # (round 0 = system-generated kickoff posts before agents run). But
    # for short smoke-test sims (max_rounds=1) the real agent rounds may
    # not produce many actions and round 0 is all we have. Include round
    # 0 only when there's nothing else, to avoid empty charts.
    rounds_pos = sorted({action_round(a) for a in actions if action_round(a) > 0})
    rounds = rounds_pos if rounds_pos else sorted({action_round(a) for a in actions if action_round(a) >= 0})
    if not rounds:
        return {"labels": [], "baseline": [], "withConcert": []}

    n_buckets = 9
    bucket_size = max(1, len(rounds) / n_buckets)
    buckets: List[List[int]] = [[] for _ in range(n_buckets)]
    for i, r in enumerate(rounds):
        idx = min(int(i / bucket_size), n_buckets - 1)
        buckets[idx].append(r)

    counts_per_bucket = []
    for bucket in buckets:
        c = sum(1 for a in actions if action_round(a) in bucket) if bucket else 0
        counts_per_bucket.append(c)

    if not any(counts_per_bucket):
        return {"labels": [], "baseline": [], "withConcert": []}

    # CI width multiplier from confidence_level (80%→1.0, 99%→2.35).
    ci_mult = _ci_multiplier(confidence_level)

    # Horizon-aware labels. Previously hardcoded as Taylor-Swift-style
    # "W-4 ... Concert ... W+4" → now mapped to a real unit (Day for ≤2w,
    # Week for 4-12w, Month for 52w).
    unit_label, unit_total = _horizon_to_unit(time_horizon)
    labels = []
    for i in range(n_buckets):
        mid = (i * unit_total) // (n_buckets - 1) + 1 if n_buckets > 1 else 1
        labels.append(f"{unit_label} {mid}")

    # ── Generic GDP trajectory ──────────────────────────────────────────
    # Old formula: `100 + (count - baseline) * scale * 0.55` produced a
    # spike-and-decay shape — fine for "concert weekend" but misleading
    # for infrastructure / macro scenarios where impact accumulates over
    # time. We replace it with a **cumulative growth** model:
    #   - integrate normalized activity → monotonically non-decreasing
    #   - baseline grows at a slow steady rate (no event)
    #   - withConcert = baseline + cumulative scenario contribution
    # The slope and max contribution are bounded so charts stay readable.
    total_count = sum(counts_per_bucket) or 1
    # Activity share per bucket (sums to 1.0)
    share = [c / total_count for c in counts_per_bucket]
    # Max GDP delta we'll show, in index points (100 = baseline). Tighter
    # for short horizons (less time to accumulate), wider for annual.
    max_delta_pts = {
        "1w":  3.0, "2w":  5.0, "4w":  8.0,
        "12w": 15.0, "52w": 25.0,
    }.get(time_horizon, 8.0) * ci_mult

    # Cumulative weighted contribution → base path
    cum = 0.0
    base_path = []
    for s in share:
        cum += s * max_delta_pts
        base_path.append(round(100 + cum, 1))

    # Baseline (no-scenario): gentle linear growth, reaches ~max_delta/3 at end
    baseline_end_delta = max_delta_pts / 3.0
    baseline = [
        round(100 + (i / max(1, n_buckets - 1)) * baseline_end_delta, 1)
        for i in range(n_buckets)
    ]

    # Generate optimistic / pessimistic variants by scaling the cumulative
    # contribution above/below the base path. The spread between them
    # reflects the user's confidence_level — higher confidence = wider
    # band, mirroring the same scaling we already use for industry
    # ranges. Single mode returns just the base path; dual returns
    # optimistic + pessimistic (skips the base line for visual clarity);
    # triple returns all three.
    spread_pct = 0.22 * ci_mult  # ±22% at 80% CI, ±51% at 99% CI
    optimistic = []
    pessimistic = []
    for i, v in enumerate(base_path):
        delta_from_baseline = v - baseline[i]
        optimistic.append(round(baseline[i] + delta_from_baseline * (1 + spread_pct), 1))
        pessimistic.append(round(baseline[i] + delta_from_baseline * max(0, 1 - spread_pct), 1))

    mode = (scenario_mode if scenario_mode in Config.SCENARIO_MODES
            else Config.DEFAULT_SCENARIO_MODE)

    result = {
        "labels": labels,
        "baseline": baseline,
        "raw_counts_per_bucket": counts_per_bucket,
        "scenario_mode": mode,
    }
    if mode == "single":
        # withConcert kept for backwards compatibility with the existing
        # single-line chart renderer.
        result["withConcert"] = base_path
        result["series"] = [
            {"name": "Base", "values": base_path, "color": "#2383E2"},
        ]
    elif mode == "triple":
        result["withConcert"] = base_path
        result["series"] = [
            {"name": "Bull",  "values": optimistic, "color": "#16a34a"},
            {"name": "Base",  "values": base_path,  "color": "#2383E2"},
            {"name": "Bear",  "values": pessimistic, "color": "#dc2626"},
        ]
    else:  # dual
        # No middle base line — clearer optimistic vs pessimistic
        # comparison. Keep withConcert pointing at optimistic so old
        # single-line renderers still draw a sensible value.
        result["withConcert"] = optimistic
        result["series"] = [
            {"name": "Optimistic",  "values": optimistic,  "color": "#16a34a"},
            {"name": "Pessimistic", "values": pessimistic, "color": "#dc2626"},
        ]
    return result


def aggregate_industry(actions: List[Dict]) -> List[Dict]:
    counts: Counter = Counter()
    for a in actions:
        text = action_text(a)
        for ind in INDUSTRIES:
            n = keyword_count(text, ind["keywords"])
            if n > 0:
                counts[ind["label"]] += n

    if not counts:
        return [{"label": ind["label"], "color": ind["color"], "value": 0,
                 "growth": "—", "raw_count": 0} for ind in INDUSTRIES]

    max_count = max(counts.values()) or 1
    scale = 125.0 / max_count

    out = []
    for ind in INDUSTRIES:
        c = counts.get(ind["label"], 0)
        value = round(c * scale, 1)
        out.append({
            "label": ind["label"],
            "color": ind["color"],
            "value": value,
            "growth": f"+{round(value / 8, 1)}%" if value > 0 else "—",
            "raw_count": c,
        })
    return out


def aggregate_flow(actions: List[Dict]) -> Dict:
    counts: Counter = Counter()
    for a in actions:
        text = action_text(a)
        for c in COUNTRIES:
            n = keyword_count(text, c["keywords"])
            if n > 0:
                counts[c["label"]] += n

    sources = []
    total = sum(counts.values())
    for c in COUNTRIES:
        n = counts.get(c["label"], 0)
        if n > 0:
            sources.append({
                "label": c["label"],
                "value": n,
                "color": c["color"],
                "raw_count": n,
            })
    sources.sort(key=lambda x: x["value"], reverse=True)

    if not sources:
        return {"totalVisitors": 0, "sources": []}

    return {"totalVisitors": total, "sources": sources}


def aggregate_sentiment(actions: List[Dict]) -> Dict:
    by_round: Dict[int, Dict[str, int]] = defaultdict(
        lambda: {"pos": 0, "neg": 0, "total_actions": 0}
    )
    # Same logic as aggregate_gdp: prefer round > 0 (real agent rounds);
    # fall back to round 0 (initial seed posts) when that's all we have,
    # so smoke-test sims (max_rounds=1) still produce sentiment data.
    has_pos_rounds = any(action_round(a) > 0 for a in actions)
    min_round = 1 if has_pos_rounds else 0
    for a in actions:
        r = action_round(a)
        if r < min_round:
            continue
        text = action_text(a).lower()
        if not text:
            continue
        by_round[r]["total_actions"] += 1
        for w in POSITIVE_WORDS:
            if w in text:
                by_round[r]["pos"] += 1
                break
        for w in NEGATIVE_WORDS:
            if w in text:
                by_round[r]["neg"] += 1
                break

    rounds_sorted = sorted(by_round.keys())
    timeline = []
    for r in rounds_sorted:
        d = by_round[r]
        denom = max(d["pos"] + d["neg"], 1)
        pos_ratio = d["pos"] / denom
        score = round(30 + pos_ratio * 65, 1)
        timeline.append({
            "round": r,
            "score": score,
            "pos": d["pos"],
            "neg": d["neg"],
            "total": d["total_actions"],
        })
    return {"timeline": timeline}


# Warm palette for per-department series lines (orange-led to echo the
# decision-core accent used on the confirm card + KG highlight).
_DEPT_COLORS = ["#fb7c4d", "#2383E2", "#0F7B6C", "#a9853f", "#8b5cf6",
                "#e11d48", "#0891b2", "#65a30d"]


def _profiles_as_list(profiles: Any) -> List[Dict]:
    """Normalize the several shapes 03d_profiles.json can take into a flat list."""
    if not profiles:
        return []
    if isinstance(profiles, list):
        return profiles
    if isinstance(profiles, dict):
        for k in ("profiles", "agents", "data"):
            v = profiles.get(k)
            if isinstance(v, list):
                return v
    return []


def _dept_by_actor(profiles: Any) -> Dict[str, str]:
    """Map an actor key (name / id / uuid, stringified) → its department.

    Actions only carry agent_name / agent_id, so the department the agent
    belongs to (its ministry / business unit) lives on the profile. This join
    is what lets us roll actions up to the decision-core units.
    """
    idx: Dict[str, str] = {}
    for p in _profiles_as_list(profiles):
        if not isinstance(p, dict):
            continue
        dept = str(p.get("department") or "").strip()
        if not dept:
            continue
        for key in ("name", "user_id", "id", "uuid"):
            v = p.get(key)
            if v:
                idx[str(v)] = dept
    return idx


def _stance_for(pos: int, neg: int) -> str:
    """Turn a department's positive/negative action tally into a plain-language
    stance label for the report table."""
    denom = pos + neg
    if denom == 0:
        return "Neutral"
    ratio = pos / denom
    if ratio >= 0.6:
        return "Supportive"
    if ratio <= 0.4:
        return "Opposed"
    return "Mixed"


def aggregate_department_positions(
    actions: List[Dict],
    profiles: Any = None,
    core_depts: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Roll the action log up by the actor's DEPARTMENT.

    Produces the data behind the report's "Decision core positions" section:
      • rows     — one per department: stance × supporting-action count, so a
                   reader sees *which unit* pushed the outcome which way.
      • timeline — per-round sentiment score per department, for the
                   "core department attitude evolution" line chart.

    When `core_depts` is supplied (the user-confirmed decision core), only
    those departments are returned; otherwise every department that acted is
    included (top by activity). Returns empty structures when the run has no
    department signal (person-level simulations), so callers can cleanly skip
    the section.
    """
    dept_by_actor = _dept_by_actor(profiles)
    if not dept_by_actor:
        return {"rows": [], "timeline": {"rounds": [], "series": []},
                "core_depts": [], "has_data": False}

    core_norm = {str(c).strip().lower() for c in (core_depts or []) if str(c).strip()}

    def actor_dept(a: Dict) -> str:
        for k in (a.get("agent_name"), a.get("agent_id")):
            if k is None:
                continue
            d = dept_by_actor.get(str(k))
            if d:
                return d
        return ""

    # Per-department totals and per-(department, round) sentiment counts.
    totals: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"pos": 0, "neg": 0, "total": 0})
    by_dr: Dict[str, Dict[int, Dict[str, int]]] = defaultdict(
        lambda: defaultdict(lambda: {"pos": 0, "neg": 0}))

    has_pos_rounds = any(action_round(a) > 0 for a in actions)
    min_round = 1 if has_pos_rounds else 0

    for a in actions:
        dept = actor_dept(a)
        if not dept:
            continue
        r = action_round(a)
        if r < min_round:
            continue
        text = action_text(a).lower()
        totals[dept]["total"] += 1
        is_pos = any(w in text for w in POSITIVE_WORDS)
        is_neg = any(w in text for w in NEGATIVE_WORDS)
        if is_pos:
            totals[dept]["pos"] += 1
            by_dr[dept][r]["pos"] += 1
        if is_neg:
            totals[dept]["neg"] += 1
            by_dr[dept][r]["neg"] += 1

    if not totals:
        return {"rows": [], "timeline": {"rounds": [], "series": []},
                "core_depts": sorted(core_norm), "has_data": False}

    # Restrict to the confirmed decision core when we know it; else keep all.
    depts = [d for d in totals
             if (not core_norm) or d.strip().lower() in core_norm]
    depts.sort(key=lambda d: totals[d]["total"], reverse=True)

    rows = []
    for d in depts:
        t = totals[d]
        denom = max(t["pos"] + t["neg"], 1)
        score = round(30 + (t["pos"] / denom) * 65, 1)
        rows.append({
            "department": d,
            "stance": _stance_for(t["pos"], t["neg"]),
            "pos": t["pos"],
            "neg": t["neg"],
            "total_actions": t["total"],
            "score": score,
        })

    # Timeline: align every series to the union of rounds seen, cap the number
    # of series so a 20-department run doesn't produce an unreadable spaghetti
    # chart (top 6 by activity).
    all_rounds = sorted({r for d in depts for r in by_dr[d].keys()})
    series = []
    for i, d in enumerate(depts[:6]):
        pts = []
        for r in all_rounds:
            cell = by_dr[d].get(r)
            if not cell or (cell["pos"] + cell["neg"]) == 0:
                pts.append(None)
            else:
                dd = cell["pos"] + cell["neg"]
                pts.append(round(30 + (cell["pos"] / dd) * 65, 1))
        series.append({
            "department": d,
            "color": _DEPT_COLORS[i % len(_DEPT_COLORS)],
            "points": pts,
        })

    return {
        "rows": rows,
        "timeline": {"rounds": all_rounds, "series": series},
        "core_depts": sorted(core_norm),
        "has_data": True,
    }


# Friendly labels + display order for OASIS action types. Grouped intent:
# CREATE_* = original voice, REPOST/QUOTE = amplification, LIKE/DISLIKE = react.
_ACTION_LABELS = {
    "CREATE_POST":    "Posts",
    "CREATE_COMMENT": "Comments",
    "QUOTE_POST":     "Quotes",
    "REPOST":         "Reposts",
    "LIKE_POST":      "Likes",
    "LIKE_COMMENT":   "Comment likes",
    "DISLIKE_POST":   "Dislikes",
    "DISLIKE_COMMENT": "Comment dislikes",
    "FOLLOW":         "Follows",
    "SEARCH_POSTS":   "Searches",
    "TREND":          "Trend checks",
}
# Warm palette echoing the report's gold system (matches inline-charts _GOLD_RAMP).
_ACTION_COLORS = ["#a9853f", "#c2a15a", "#8c6e38", "#d4b872", "#7a5f28", "#e7c878"]


def aggregate_action_mix(actions: List[Dict]) -> List[Dict]:
    """
    Count how many of each action type occurred → "is the crowd CREATING
    opinion (posts/comments) or SPREADING it (reposts/likes)?". A slice per
    action type, sorted by count. Skips DO_NOTHING / REFRESH (non-signal).
    """
    counts: Dict[str, int] = defaultdict(int)
    skip = {"DO_NOTHING", "REFRESH", "SIGN_UP"}
    for a in actions:
        t = str(a.get("action_type") or a.get("type") or "").upper()
        if not t or t in skip:
            continue
        counts[t] += 1
    rows = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)
    out = []
    for i, (t, n) in enumerate(rows):
        out.append({
            "label": _ACTION_LABELS.get(t, t.replace("_", " ").title()),
            "value": n,
            "color": _ACTION_COLORS[i % len(_ACTION_COLORS)],
        })
    return out


def aggregate_top_voices(actions: List[Dict], top_n: int = 10) -> List[Dict]:
    """
    Rank agents by how many actions they took → "who drove this conversation".
    agent_name carries the entity type ("MediaOutlet #5"), so the ranking also
    shows WHICH KIND of actor dominated. Returns Top-N by action count.
    """
    counts: Dict[str, int] = defaultdict(int)
    for a in actions:
        name = a.get("agent_name") or (
            f"Agent {a.get('agent_id')}" if a.get("agent_id") is not None else None
        )
        if not name:
            continue
        counts[str(name)] += 1
    rows = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:top_n]
    return [{"label": name, "value": n} for name, n in rows]


def aggregate_all(
    actions: List[Dict],
    custom_keywords: Dict[str, Any] = None,
    *,
    time_horizon: str = "4w",
    confidence_level: int = 80,
    scenario_mode: str = Config.DEFAULT_SCENARIO_MODE,
    profiles: Any = None,
    core_depts: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Run all 5 aggregations and return them keyed by chart name.

    If `custom_keywords` is provided (from the scenario-specific LLM
    extraction in keyword_extractor.py), those dictionaries override the
    baked Singapore/Taylor defaults. Any category the custom dict leaves
    empty or absent falls back to the module-level defaults.

    `time_horizon` and `confidence_level` come from the user's Scenario
    page selections and currently affect the GDP chart only (axis
    labels and CI band width). The other charts could plug in later.
    """
    ck = custom_keywords or {}

    districts = ck.get("districts") or DISTRICTS
    industries = ck.get("industries") or INDUSTRIES
    countries = ck.get("countries") or COUNTRIES

    return {
        "heatmap": _aggregate_heatmap_with(actions, districts),
        "gdp": aggregate_gdp(actions,
                             time_horizon=time_horizon,
                             confidence_level=confidence_level,
                             scenario_mode=scenario_mode),
        "industry": _aggregate_industry_with(actions, industries),
        "flow": _aggregate_flow_with(actions, countries),
        "sentiment": aggregate_sentiment(actions),
        # New: derived purely from action metadata (type + agent), no keywords.
        "actionmix": aggregate_action_mix(actions),
        "topvoices": aggregate_top_voices(actions),
        # Decision-core roll-up: action log joined to profile departments,
        # restricted to the confirmed core units. Empty on person-level runs.
        "department_positions": aggregate_department_positions(
            actions, profiles=profiles, core_depts=core_depts),
    }


# ---------------------------------------------------------------------------
# Parameterized variants — accept an external keyword dict so analytics
# charts can reflect the current scenario rather than the baked defaults.
# ---------------------------------------------------------------------------

def _aggregate_heatmap_with(actions: List[Dict], districts: List[Dict]) -> Dict:
    if not districts:
        # Scenario has no geographic dimension (e.g., macro finance) —
        # return an empty heatmap so the UI shows a clean empty state
        # rather than a Taylor-Swift-shaped Singapore map.
        return {"hotspots": [], "total_mentions": 0}

    counts: Counter = Counter()
    for a in actions:
        text = action_text(a)
        for d in districts:
            n = keyword_count(text, d.get("keywords") or [])
            if n > 0:
                counts[d["id"]] += n

    if not counts:
        hotspots = []
    else:
        max_count = max(counts.values()) or 1
        scale = 95.0
        hotspots = []
        for d in districts:
            n = counts.get(d["id"], 0)
            intensity = round(n / max_count, 3) if n else 0.0
            value_m = round(intensity * scale, 1)
            hotspots.append({
                "x": d.get("x", 0.5),
                "y": d.get("y", 0.5),
                "label": d["label"],
                "value": f"S${value_m:.0f}M" if value_m else "—",
                "intensity": max(intensity, 0.05) if n else 0.0,
                "mention_count": n,
            })
    return {"hotspots": hotspots, "total_mentions": int(sum(counts.values()))}


def _aggregate_industry_with(actions: List[Dict], industries: List[Dict]) -> List[Dict]:
    if not industries:
        return []

    counts: Counter = Counter()
    for a in actions:
        text = action_text(a)
        for ind in industries:
            n = keyword_count(text, ind.get("keywords") or [])
            if n > 0:
                counts[ind["label"]] += n

    if not counts:
        return [{"label": ind["label"], "color": ind.get("color", "#2383E2"),
                 "value": 0, "growth": "—", "raw_count": 0} for ind in industries]

    max_count = max(counts.values()) or 1
    scale = 125.0 / max_count

    out = []
    for ind in industries:
        c = counts.get(ind["label"], 0)
        value = round(c * scale, 1)
        out.append({
            "label": ind["label"],
            "color": ind.get("color", "#2383E2"),
            "value": value,
            "growth": f"+{round(value / 8, 1)}%" if value > 0 else "—",
            "raw_count": c,
        })
    return out


def _aggregate_flow_with(actions: List[Dict], countries: List[Dict]) -> Dict:
    if not countries:
        return {"totalVisitors": 0, "sources": []}

    counts: Counter = Counter()
    for a in actions:
        text = action_text(a)
        for c in countries:
            n = keyword_count(text, c.get("keywords") or [])
            if n > 0:
                counts[c["label"]] += n

    sources = []
    total = sum(counts.values())
    for c in countries:
        n = counts.get(c["label"], 0)
        if n > 0:
            sources.append({
                "label": c["label"],
                "value": n,
                "color": c.get("color", "#0F7B6C"),
                "raw_count": n,
            })
    sources.sort(key=lambda x: x["value"], reverse=True)

    if not sources:
        return {"totalVisitors": 0, "sources": []}

    return {"totalVisitors": total, "sources": sources}
